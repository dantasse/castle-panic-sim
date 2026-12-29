"""A learned player: estimates the chance of winning from any position, then picks the best move.

    python model.py train            # learn from self-play and write model.npz (needs numpy)
    python model.py test             # compare with the rule-based strategies

It scores the position right after a play, before the monsters move. Hands are pooled, because who
holds a card makes no difference when you can always ask for help.
"""
import multiprocessing as mp
import os
import random
import sys
import time

import numpy as np

import castle_panic as c

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "model.npz")
N = len(c.BOARD)
CARDS = list({x.name: x for x in c.build_deck()}.values())
INDEX = {x.name: i for i, x in enumerate(CARDS)}
HITS = [x.hits for x in CARDS]
TYPES = ("goblin", "shover", "runner", "marcher")
SIZE = N + N + 1 + 4 + 2 * len(CARDS) + N + (N - 1) + 2


def features(monsters, wall, pile, hand, deck):
    """monsters {pos: type}, wall bool, pile counts by type, hand and deck counts by card."""
    f = [0.0] * SIZE
    for p, m in monsters.items():
        f[p] = 1.0
        if m != "goblin":
            f[N + p] = 1.0
    k = 2 * N
    f[k] = float(wall)
    for i, t in enumerate(TYPES):
        f[k + 1 + i] = pile[i] / 3
    k += 5
    held = []
    for i, n in enumerate(hand):
        if n:
            f[k + i] = float(n)
            if HITS[i]:
                held.append((HITS[i], n))
    k += len(CARDS)
    for i, n in enumerate(deck):
        f[k + i] = float(n)
    k += len(CARDS)
    j = k + N
    for p in monsters:
        for hits, n in held:
            for q in hits:
                if q > p:
                    f[k + p] += n / 2           # chances the held cards still have at this monster
                    f[j + q - p - 1] += n / 2   # catches available that many turns from now
    f[-2] = sum(pile) / 10
    f[-1] = sum(hand) / 5
    return f


def counts(state):
    pile = [state.pile.count(t) for t in TYPES]
    hand, deck = [0] * len(CARDS), [0] * len(CARDS)
    for h in state.hands:
        for x in h:
            hand[INDEX[x.name]] += 1
    for x in state.deck:
        deck[INDEX[x.name]] += 1
    return pile, hand, deck


def after(state, move, cnt=None):
    """Features of the position after `move` (None = pass). Uses only public information."""
    pile, hand, deck = cnt or counts(state)
    monsters, wall = state.monsters, state.wall
    if move:
        hand = hand[:]
        hand[INDEX[move.card.name]] -= 1
        if move.kind == "wall":
            wall = True
        else:
            monsters = {p: m for p, m in monsters.items() if p != move.pos}
            if move.kind == "boot":
                pile = pile[:]
                pile[TYPES.index(state.monsters[move.pos])] += 1
    return features(monsters, wall, pile, hand, deck)


class Net:
    def __init__(self, params):
        self.p = params

    @classmethod
    def new(cls, sizes, rng):
        p = []
        for a, b in zip(sizes, sizes[1:]):
            p += [rng.normal(0, np.sqrt(2 / a), (a, b)).astype(np.float32), np.zeros(b, np.float32)]
        return cls(p)

    @classmethod
    def load(cls, path=PATH):
        d = np.load(path)
        return cls([d[f"arr_{i}"] for i in range(len(d.files))])

    def raw(self, x):
        for i in range(0, len(self.p) - 2, 2):
            x = np.maximum(x @ self.p[i] + self.p[i + 1], 0)
        return (x @ self.p[-2] + self.p[-1])[:, 0]

    def fit(self, X, y, epochs, rng, lr=2e-3, batch=2048):
        m = [np.zeros_like(a) for a in self.p]
        v = [np.zeros_like(a) for a in self.p]
        t, total = 0, epochs * (len(X) // batch)
        for _ in range(epochs):
            order = rng.permutation(len(X))
            for s in range(0, len(X) - batch + 1, batch):
                idx = order[s:s + batch]
                acts, x = [X[idx]], X[idx]
                for i in range(0, len(self.p) - 2, 2):
                    x = np.maximum(x @ self.p[i] + self.p[i + 1], 0)
                    acts.append(x)
                z = (x @ self.p[-2] + self.p[-1])[:, 0]
                g = ((1 / (1 + np.exp(-z)) - y[idx]) / batch)[:, None]
                grads = [None] * len(self.p)
                for i in range(len(self.p) - 2, -1, -2):
                    a = acts[i // 2]
                    grads[i], grads[i + 1] = a.T @ g, g.sum(0)
                    if i:
                        g = (g @ self.p[i].T) * (a > 0)
                t += 1
                rate = lr * 0.5 * (1 + np.cos(np.pi * t / total)) + 1e-5
                for k, gr in enumerate(grads):
                    m[k] = 0.9 * m[k] + 0.1 * gr
                    v[k] = 0.999 * v[k] + 0.001 * gr * gr
                    self.p[k] -= (rate * (m[k] / (1 - 0.9 ** t)) / (np.sqrt(v[k] / (1 - 0.999 ** t)) + 1e-8)).astype(np.float32)


def player(net):
    def learned(state, moves):
        cnt = counts(state)
        options = moves + [None]
        x = np.array([after(state, m, cnt) for m in options], np.float32)
        return options[int(np.argmax(net.raw(x)))]
    return learned


@c.strategy
def learned(state, moves):
    """The trained model. Add it to a comparison with: python castle_panic.py --file model.py"""
    if not hasattr(learned, "play"):
        learned.play = player(Net.load())
    return learned.play(state, moves)


def lookahead_player(net, samples=40, top=4, seed=0):
    """Think one turn further: for the `top` moves the net likes best, deal out `samples` possible
    next turns (new monster, new card), find the best reply in each, and average."""
    rng = random.Random(seed)

    def play(state, moves):
        options = moves + [None]
        cnt = counts(state)
        first = net.raw(np.array([after(state, m, cnt) for m in options], np.float32))
        options = [options[i] for i in np.argsort(-first)[:top]]
        if len(options) == 1:
            return options[0]
        seeds = [rng.random() for _ in range(samples)]      # same futures for every option
        score = np.zeros((len(options), samples))
        rows, slots = [], []
        for a, m in enumerate(options):
            for k, s in enumerate(seeds):
                g = state.imagine(random.Random(s))
                if m:
                    g.play(m)
                g.finish_turn()
                if g.over():
                    score[a, k] = not g.lost
                    continue
                g.draw()
                cnt = counts(g)
                for reply in g.legal_moves() + [None]:
                    rows.append(after(g, reply, cnt))
                    slots.append(a * samples + k)
        if rows:
            best = np.zeros(score.size)
            np.maximum.at(best, slots, 1 / (1 + np.exp(-net.raw(np.array(rows, np.float32)))))
            score += best.reshape(score.shape)
        return options[int(score.mean(1).argmax())]
    return play


@c.strategy
def learned_lookahead(state, moves):
    """The trained model, thinking one turn further ahead. Strongest player here, but slow."""
    if state.solo:                      # solo turns can hold several plays, so this doesn't apply
        return learned(state, moves)
    if not hasattr(learned_lookahead, "play"):
        learned_lookahead.play = lookahead_player(Net.load())
    return learned_lookahead.play(state, moves)


def _collect(job):
    """Self-play positions, labeled with whether that game was won.

    Most games get one random play, so unusual positions get seen. Only positions from that play on
    are kept, because the result says nothing fair about the ones before it. If the game ends before
    the random play comes up, nothing is kept: keeping those games would oversample early losses.
    """
    seed, games, params = job
    rng = random.Random(seed)
    strat = player(Net(params)) if params else c.best_rules
    X, y = [], []
    for i in range(games):
        g = c.Game(2, random.Random(f"train{seed}/{i}"), start_cards=rng.choice((1, 2, 2, 3, 3, 4, 5)))
        deviate = rng.randint(0, 14)        # 0 = no random play, keep the whole game
        rows, keep = [], [deviate == 0]

        def play(state, moves):
            if not keep[0] and state.turns >= deviate:
                keep[0] = True
                m = rng.choice(moves + [None])
            else:
                m = strat(state, moves)
            if keep[0]:
                rows.append(after(state, m))
            return m
        won = g.run(play)
        X += rows
        y += [won] * len(rows)
    return np.array(X, np.float32), np.array(y, np.float32)


def collect(net, games, seed):
    w = mp.cpu_count()
    jobs = [(seed * 1000 + i, games // (4 * w), net.p if net else None) for i in range(4 * w)]
    with mp.Pool(w) as pool:
        parts = pool.map(_collect, jobs, chunksize=1)
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


def _win(job):
    params, players, seed, lo, hi = job
    strat = player(Net(params)) if params else c.best_rules
    return [c.Game(players, random.Random(f"{seed}/{i}")).run(strat) for i in range(lo, hi)]


def win_rate(net, players, games=10000, seed=77):
    w = mp.cpu_count()
    step = games // (4 * w)
    with mp.Pool(w) as pool:
        r = pool.map(_win, [(net.p if net else None, players, seed, i * step, (i + 1) * step) for i in range(4 * w)])
    r = sum(r, [])
    return sum(r) / len(r)


def train(rounds=4, games=140000):
    rng = np.random.default_rng(0)
    net = None
    for r in range(rounds):
        t = time.time()
        X, y = collect(net, games, r + 1)
        new = Net(net.p) if net else Net.new((SIZE, 128, 64, 1), rng)
        new.fit(X, y, 12 if r == 0 else 8, rng, 2e-3 if r == 0 else 1e-3)
        net = new
        np.savez_compressed(PATH, *net.p)
        print(f"round {r + 1}: {len(X):,} positions, wins "
              + ", ".join(f"{p}p {win_rate(net, p):.1%}" for p in (2, 3, 4)) + f"  ({time.time() - t:.0f}s)", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["train"]:
        train()
    else:
        for p in (2, 3, 4):
            print(f"{p} players: best_rules {win_rate(None, p, 20000):.1%}, learned {win_rate(Net.load(), p, 20000):.1%}")
