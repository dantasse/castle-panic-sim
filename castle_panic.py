#!/usr/bin/env python3
"""My First Castle Panic simulator: write a strategy as a function, see how often it wins.

    python castle_panic.py                                # compare the built-in strategies
    python castle_panic.py --players 2 --games 20000
    python castle_panic.py --file my_strategies.py        # add your own @strategy functions
    python castle_panic.py --only thrifty,use_the_wall
    python castle_panic.py --watch thrifty --seed 7       # print one game turn by turn

WRITING A STRATEGY
    from castle_panic import strategy

    @strategy
    def my_idea(state, moves):
        return min(moves, key=lambda m: (-m.pos, m.card.reach))

`moves` lists every legal play, from your own hand or by asking another player for help.
It is never empty. Return one of them, or None to play nothing.

A move has:
    m.card     the card. m.card.reach is how many spaces it can hit (1 or 3)
    m.player   whose hand it comes from (m.player == state.current means yours)
    m.pos      space it hits, 0 = START ... 8 = last space (-1 for the Wall card)
    m.kind     "catch", "boot" or "wall"

The state has (hands are open in this game, so all of this is public information):
    state.monsters         {space: monster type}
    state.wall             True if the wall is standing
    state.hands            list of hands, one list of cards per player
    state.current          index of the player whose turn it is
    state.pile_size        monsters still to come
    state.unseen_monsters  the monsters in the pile, in no useful order
    state.unseen_cards     the cards in the draw pile, in no useful order
    state.steps_to_hit(p)  monster moves until space p reaches the wall (or castle, if no wall)
"""
import argparse
import importlib.util
import math
import random
import sys
import time
from collections import namedtuple

# ---------------------------------------------------------------- game data
# Path from START to the last space before the wall, as (color, shape).
BOARD = [
    ("red", "triangle"), ("green", "circle"), ("blue", "square"),
    ("green", "triangle"), ("blue", "circle"), ("red", "square"),
    ("blue", "triangle"), ("red", "circle"), ("green", "square"),
]
# The 13 monsters in the pile. The other 3 goblins (starred) begin on the board.
PILE = {"goblin": 7, "shover": 2, "runner": 2, "marcher": 2}
COPIES_PER_SPACE_CARD = 2   # cards for one exact color + shape
COPIES_PER_HERO = 1         # one color, any shape
COPIES_PER_ANY_COLOR = 1    # one shape, any color
WALL_CARDS = 1
BOOT_CARDS = 1
# --------------------------------------------------------------------------

COLORS = ("red", "green", "blue")
SHAPES = ("circle", "square", "triangle")
Move = namedtuple("Move", "kind player card pos")


class Card:
    __slots__ = ("name", "kind", "hits", "reach")

    def __init__(self, name, kind, hits=()):
        self.name, self.kind, self.hits, self.reach = name, kind, frozenset(hits), len(hits)

    def __repr__(self):
        return self.name


def build_deck():
    def where(test):
        return [i for i, (c, s) in enumerate(BOARD) if test(c, s)]
    deck = []
    for c in COLORS:
        for s in SHAPES:
            card = Card(f"{c} {s}", "catch", where(lambda a, b: (a, b) == (c, s)))
            deck += [card] * COPIES_PER_SPACE_CARD
    for c in COLORS:
        deck += [Card(f"{c} hero", "catch", where(lambda a, b: a == c))] * COPIES_PER_HERO
    for s in SHAPES:
        deck += [Card(f"any-color {s}", "catch", where(lambda a, b: b == s))] * COPIES_PER_ANY_COLOR
    deck += [Card("WALL", "wall")] * WALL_CARDS
    deck += [Card("BOOT", "boot")] * BOOT_CARDS
    return deck


class Game:
    def __init__(self, players=2, rng=None, log=None, start_cards=None):
        self.rng = rng or random.Random()
        self.log = log
        self.players = players
        self.solo = players == 1
        self.deck = build_deck()
        self.rng.shuffle(self.deck)
        self.discard = []
        self.pile = [m for m, n in PILE.items() for _ in range(n)]
        self.rng.shuffle(self.pile)
        self.monsters = {0: "goblin", 1: "goblin", 2: "goblin"}
        self.wall = True
        self.lost = False
        self.current = 0
        self.turns = 0
        # Rules: 1 card each, or 2 for a solo player. start_cards overrides the total, for experiments.
        self.hands = [[] for _ in range(players)]
        for i in range(start_cards if start_cards is not None else max(players, 2)):
            self.hands[i % players].append(self.deck.pop())

    # ---- what strategies can look at
    @property
    def pile_size(self):
        return len(self.pile)

    @property
    def unseen_monsters(self):
        return sorted(self.pile)

    @property
    def unseen_cards(self):
        return sorted(self.deck, key=lambda c: c.name)

    def steps_to_hit(self, pos):
        return len(BOARD) - pos

    def legal_moves(self):
        moves, seen = [], set()
        for p, hand in enumerate(self.hands):
            for card in hand:
                if (p, card.name) in seen:
                    continue
                seen.add((p, card.name))
                if card.kind == "catch":
                    moves += [Move("catch", p, card, x) for x in card.hits if x in self.monsters]
                elif card.kind == "boot":
                    moves += [Move("boot", p, card, x) for x in self.monsters]
                elif not self.wall:
                    moves.append(Move("wall", p, card, -1))
        return moves

    # ---- rules
    def over(self):
        return self.lost or not (self.monsters or self.pile)

    def say(self, text):
        if self.log:
            self.log(text)

    def play(self, m):
        self.hands[m.player].remove(m.card)
        self.discard.append(m.card)
        if m.kind == "wall":
            self.wall = True
        else:
            monster = self.monsters.pop(m.pos)
            if m.kind == "boot":
                self.pile.insert(self.rng.randint(0, len(self.pile)), monster)
        if self.log:
            who = "" if m.player == self.current else f" (help from player {m.player + 1})"
            self.say(f"  plays {m.card}{who}" + (f" -> space {m.pos}" if m.pos >= 0 else ""))

    def hit(self, monster):
        """A monster steps past the last space: it meets the wall, or else the castle."""
        if self.wall:
            self.wall = False
            self.say(f"  {monster} knocks down the wall")
        else:
            self.lost = True
            self.say(f"  {monster} knocks down the CASTLE")

    def advance(self):
        front = self.monsters.pop(len(BOARD) - 1, None)
        self.monsters = {p + 1: m for p, m in self.monsters.items()}
        if front:
            self.hit(front)

    def spawn(self):
        while self.pile and not self.lost:
            m = self.pile.pop()
            self.say(f"  new monster: {m}")
            if m == "runner" and self.monsters:
                pos = max(self.monsters) + 1
                if pos == len(BOARD):
                    self.hit(m)
                else:
                    self.monsters[pos] = m
                return
            # Rulebook doesn't cover a runner on an empty board; it goes on START here.
            self.monsters[0] = m
            if m in ("shover", "marcher"):
                self.advance()
            if m != "marcher":
                return

    def draw(self):
        if not self.deck:
            self.deck, self.discard = self.discard, []
            self.rng.shuffle(self.deck)
        if self.deck:
            self.hands[self.current].append(self.deck.pop())

    def turn(self, strat):
        self.turns += 1
        self.draw()
        if self.log:
            row = " ".join(self.monsters.get(i, ".")[0].upper() for i in range(len(BOARD)))
            self.say(f"Turn {self.turns}, player {self.current + 1}: [{row}] "
                     f"{'wall' if self.wall else 'NO WALL'}, {len(self.pile)} to come, hands {self.hands}")
        while True:
            moves = self.legal_moves()
            move = strat(self, moves) if moves else None
            if move is None:
                break
            if move not in moves:
                raise ValueError(f"{strat.__name__} returned an illegal move: {move}")
            self.play(move)
            if not self.solo:       # solo rules allow any number of cards per turn
                break
        self.finish_turn()

    def finish_turn(self):
        if not self.over():
            self.advance()
        if not self.lost:
            self.spawn()
        self.current = (self.current + 1) % self.players

    def run(self, strat):
        while not self.over():
            self.turn(strat)
        return not self.lost

    def imagine(self, rng):
        """A copy with the hidden cards and monsters reshuffled, for strategies that look ahead."""
        g = object.__new__(Game)
        g.__dict__.update(self.__dict__)
        g.rng, g.log = rng, None
        g.deck, g.pile = self.unseen_cards, self.unseen_monsters
        rng.shuffle(g.deck)
        rng.shuffle(g.pile)
        g.discard, g.monsters = self.discard[:], dict(self.monsters)
        g.hands = [h[:] for h in self.hands]
        return g


# ---------------------------------------------------------------- strategies
STRATEGIES = {}


def strategy(fn):
    STRATEGIES[fn.__name__] = fn
    return fn


_rng = random.Random(0)


def _split(moves):
    return ([m for m in moves if m.kind == "catch"],
            [m for m in moves if m.kind == "boot"],
            [m for m in moves if m.kind == "wall"])


@strategy
def random_play(state, moves):
    """Any legal play, picked at random."""
    return _rng.choice(moves)


@strategy
def no_help(state, moves):
    """Closest monster you can catch from your own hand. Never ask for help."""
    mine = [m for m in moves if m.player == state.current]
    return thrifty(state, mine) if mine else None


@strategy
def newest_first(state, moves):
    """Catch the monster farthest from the castle."""
    catch, boot, wall = _split(moves)
    if catch:
        return min(catch, key=lambda m: (m.pos, m.card.reach))
    return (wall or [max(boot, key=lambda m: m.pos)])[0]


@strategy
def wasteful(state, moves):
    """Closest monster first, using Hero and Any-color cards before exact ones."""
    catch, boot, wall = _split(moves)
    if catch:
        return max(catch, key=lambda m: (m.pos, m.card.reach))
    return (wall or [max(boot, key=lambda m: m.pos)])[0]


@strategy
def thrifty(state, moves):
    """Closest monster first, using an exact card before a Hero or Any-color. Wall, then Boot, if stuck."""
    catch, boot, wall = _split(moves)
    if catch:
        return min(catch, key=lambda m: (-m.pos, m.card.reach))
    if wall:
        return wall[0]
    return max(boot, key=lambda m: m.pos)


@strategy
def save_specials(state, moves):
    """Like thrifty, but keep the Boot for a monster on the last 2 spaces."""
    catch, boot, wall = _split(moves)
    if catch or wall:
        return thrifty(state, catch + wall)
    late = [m for m in boot if state.steps_to_hit(m.pos) <= 2]
    return max(late, key=lambda m: m.pos) if late else None


@strategy
def rebuild_first(state, moves):
    """Play the Wall card the moment the wall is down. Otherwise thrifty."""
    wall = _split(moves)[2]
    return wall[0] if wall else thrifty(state, moves)


@strategy
def save_wilds(state, moves):
    """Like rebuild_first, but only use a Hero or Any-color on the closest monster if it is on the
    last 3 spaces. Farther back than that, use an exact card on the closest monster it can catch."""
    catch, boot, wall = _split(moves)
    if wall:
        return wall[0]
    if catch:
        closest = max(m.pos for m in catch)
        exact = [m for m in catch if m.card.reach == 1]
        if exact and state.steps_to_hit(closest) > 3:
            return max(exact, key=lambda m: m.pos)
    return thrifty(state, moves)


def _can_catch_next_turn(state, move):
    """After this move and one monster step, could a card already in someone's hand catch something?"""
    cards = [c for h in state.hands for c in h if c.kind == "catch"]
    if move.kind == "catch":
        cards.remove(move.card)
    return any(p + 1 in c.hits for p in state.monsters if p != move.pos for c in cards)


@strategy
def today_and_tomorrow(state, moves):
    """Dan's idea. Wall first. Catch anything on the last 3 spaces, exact card if possible. Otherwise
    prefer a play that leaves a catch for next turn with no new cards, then exact cards, then closest."""
    catch, boot, wall = _split(moves)
    if wall:
        return wall[0]
    danger = [m for m in catch if state.steps_to_hit(m.pos) <= 3]
    if danger or not catch:
        return thrifty(state, danger or moves)
    return max(catch, key=lambda m: (_can_catch_next_turn(state, m), m.card.reach == 1, m.pos))


def _tomorrow(state, move, arrivals=(0, 1)):
    """Like _can_catch_next_turn, but also counts on a new monster landing on START or the next space."""
    if _can_catch_next_turn(state, move):
        return True
    cards = [c for h in state.hands for c in h if c.kind == "catch"]
    if move.kind == "catch":
        cards.remove(move.card)
    return state.pile_size > 0 and any(p in c.hits for c in cards for p in arrivals)


@strategy
def exact_and_tomorrow(state, moves):
    """Dan's second idea. Wall first, then anything on the last 3 spaces. Otherwise:
    1. an exact card that leaves a likely catch for next turn (counting new arrivals)
    2. any exact card   3. a wild that leaves a catch for next turn   4. any catch, then Boot."""
    catch, boot, wall = _split(moves)
    if wall:
        return wall[0]
    danger = [m for m in catch if state.steps_to_hit(m.pos) <= 3]
    if danger or not catch:
        return thrifty(state, danger or moves)
    return max(catch, key=lambda m: (m.card.reach == 1, _tomorrow(state, m), m.pos))


@strategy
def exact_and_tomorrow_boot(state, moves):
    """exact_and_tomorrow, plus: if the wall is down, a monster is about to hit the castle and nobody
    can catch it, Boot it."""
    lead = max(state.monsters, default=-1)
    if not state.wall and state.steps_to_hit(lead) == 1:
        catch, boot, wall = _split(moves)
        if not wall and not any(m.pos == lead for m in catch):
            for m in boot:
                if m.pos == lead:
                    return m
    return exact_and_tomorrow(state, moves)


@strategy
def wall_takes_it(state, moves):
    """If the wall is up and a monster is on the last space, let the wall take it, as long as you can
    catch something else now and someone has the Wall card or a card for the next monster in line."""
    lead = max(state.monsters, default=-1)
    if state.wall and state.steps_to_hit(lead) == 1:
        def covered(m):
            cards = [c for h in state.hands for c in h if c.kind == "catch"]
            cards.remove(m.card)
            rest = [p for p in state.monsters if p not in (lead, m.pos)]
            return not rest or any(x > max(rest) for c in cards for x in c.hits)
        has_wall_card = any(c.kind == "wall" for h in state.hands for c in h)
        good = [m for m in moves if m.kind == "catch" and m.pos != lead and (has_wall_card or covered(m))]
        if good:
            return exact_and_tomorrow_boot(state, good)
    return exact_and_tomorrow_boot(state, moves)


@strategy
def rules_1(state, moves):
    """Rules 1.0. exact_and_tomorrow_boot, plus two fixes:
    - catch the leader before rebuilding the wall, if you can
    - Boot plain goblins, because a special monster does its trick again when it comes back"""
    catch, boot, wall = _split(moves)
    lead = max(state.monsters, default=-1)
    if wall and any(m.pos == lead for m in catch):
        moves = catch
    move = exact_and_tomorrow_boot(state, moves)
    about_to_lose = not state.wall and state.steps_to_hit(lead) == 1
    if move and move.kind == "boot" and not about_to_lose:
        goblins = [m for m in boot if state.monsters[m.pos] == "goblin"]
        if goblins:
            return max(goblins, key=lambda m: m.pos)
    return move


@strategy
def rules_2(state, moves):
    """Rules 2.0, the best rule list so far. rules_1 plus three exceptions learned from the
    look-ahead player:
    1. Wall up and two or more monsters on the last 3 spaces: catch the second one, not the leader.
       The wall takes the leader.
    2. Pile empty: don't spend a Hero or Any-color on a monster that isn't on the last 3 spaces yet.
    3. Wall down with a monster right behind the leader: before rebuilding, use an exact card if that
       card could catch something else within 3 turns' walk. Not if the leader is on the last space."""
    move = rules_1(state, moves)
    if move is None:
        return None
    catch = _split(moves)[0]
    lead = max(state.monsters)
    if state.wall and move.kind == "catch" and move.pos == lead:
        second = [m for m in catch if m.pos != lead and state.steps_to_hit(m.pos) <= 3]
        if second:
            return min(second, key=lambda m: (m.card.reach > 1, -m.pos))
    if move.kind == "wall" and state.steps_to_hit(lead) > 1 and lead - 1 in state.monsters:
        busy = [m for m in catch if m.card.reach == 1
                and any(0 < q - p <= 3 for q in m.card.hits for p in state.monsters if p != m.pos)]
        if busy:
            return max(busy, key=lambda m: m.pos)
    if not state.pile_size and move.kind == "catch" and move.card.reach > 1 and state.steps_to_hit(move.pos) > 3:
        return None
    return move


@strategy
def basic_4(state, moves):
    """Basic strategy: the best 4-rule list found by fast/rules.cpp. Do the first one you can:
    1. If nobody can catch the leader, rebuild the wall.
    2. Catch the closest monster on the last 3 spaces, with an exact card if possible.
    3. If nobody can catch the leader, Boot the closest Goblin.
    4. Catch a monster with an exact card if you can, otherwise a wild; closest first."""
    catch, boot, wall = _split(moves)
    lead = max(state.monsters, default=-1)
    leader_free = not any(m.pos == lead for m in catch)
    if wall and leader_free:
        return wall[0]
    danger = [m for m in catch if state.steps_to_hit(m.pos) <= 3]
    if danger:
        return min(danger, key=lambda m: (-m.pos, m.card.reach))
    goblins = [m for m in boot if state.monsters[m.pos] == "goblin"]
    if goblins and leader_free:
        return max(goblins, key=lambda m: m.pos)
    if catch:
        return min(catch, key=lambda m: (m.card.reach > 1, -m.pos))
    return None


@strategy
def use_the_wall(state, moves):
    """While the wall stands, let it catch the leader; spend cards on the others."""
    if state.wall and len(state.monsters) > 1:
        lead = max(state.monsters)
        others = [m for m in moves if m.kind == "catch" and m.pos != lead]
        if others:
            return thrifty(state, others)
    return save_specials(state, moves)


@strategy
def boot_early(state, moves):
    """Wall first, then Boot the leader right away, then thrifty."""
    catch, boot, wall = _split(moves)
    if wall:
        return wall[0]
    if boot:
        return max(boot, key=lambda m: m.pos)
    return thrifty(state, catch)


def _later_chances(state, pos, skip):
    """How many cards now in hand (besides `skip`) could still catch this monster farther along."""
    cards = [c for h in state.hands for c in h if c.kind == "catch"]
    if skip in cards:
        cards.remove(skip)
    return sum(any(x > pos for x in c.hits) for c in cards)


@strategy
def now_or_never(state, moves):
    """Wall first. Then catch the monster that the cards in hand have the fewest later chances at."""
    catch, boot, wall = _split(moves)
    if wall:
        return wall[0]
    if catch:
        return min(catch, key=lambda m: (_later_chances(state, m.pos, m.card), -m.pos, m.card.reach))
    return thrifty(state, moves)


@strategy
def plan_ahead(state, moves):
    """Wall first. Then the play that leaves the hands best able to catch what is left in time."""
    catch, boot, wall = _split(moves)
    if wall:
        return wall[0]

    def score(m):
        cards = [c for h in state.hands for c in h if c.kind == "catch"]
        if m.kind == "catch":
            cards.remove(m.card)
        monsters = sorted((p for p in state.monsters if p != m.pos), reverse=True)
        # Turn by turn, greedily play the held cards; count catches, early danger first.
        total, step = 0.0, 1
        while monsters and step <= len(BOARD):
            alive = [p for p in monsters if p + step < len(BOARD)]
            total -= (len(monsters) - len(alive)) * 10 / step   # these got through
            monsters = alive
            options = [(p, -c.reach, i) for p in monsters for i, c in enumerate(cards) if p + step in c.hits]
            if options:
                p, _, i = max(options)
                monsters.remove(p)
                cards.pop(i)
            step += 1
        return total, m.kind == "catch", m.pos, -m.card.reach
    return max(moves, key=score)


def _lookahead(state, moves, rollouts):
    seeds = [_rng.random() for _ in range(rollouts)]
    best, best_wins = None, -1
    for m in moves + [None]:
        wins = 0
        for s in seeds:
            g = state.imagine(random.Random(s))
            if m:
                g.play(m)
            if not g.solo or m is None:
                g.finish_turn()
            wins += g.run(rules_1)
        if wins > best_wins:
            best, best_wins = m, wins
    return best


def lookahead(state, moves):
    """Play out every option 60 times against reshuffled piles, pick the best. Slow; a rough ceiling."""
    return _lookahead(state, moves, 60)


# ---------------------------------------------------------------- comparing
def evaluate(strat, players, games, seed=0):
    """Win/loss list. Game i starts from the same shuffle for every strategy."""
    _rng.seed(seed)
    return [Game(players, random.Random(f"{seed}/{i}")).run(strat) for i in range(games)]


def wilson(wins, n, z=1.96):
    p, d = wins / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return mid - half, mid + half


def compare(strats, players, games, seed=0):
    rows = []
    for name, fn in strats.items():
        r = evaluate(fn, players, games, seed)
        rows.append((sum(r) / games, name, wilson(sum(r), games)))
    rows.sort(reverse=True)
    print(f"\n{players} player(s), {games:,} games each")
    for p, name, (lo, hi) in rows:
        print(f"  {name:<16}{p:7.1%}   (95% range {lo:.1%} to {hi:.1%})")
    return rows


def main():
    a = argparse.ArgumentParser(description="Compare My First Castle Panic strategies.")
    a.add_argument("--players", type=int, default=2, choices=range(1, 5))
    a.add_argument("--games", type=int, default=10000)
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--file", help="Python file with your own @strategy functions")
    a.add_argument("--only", help="comma-separated strategy names")
    a.add_argument("--lookahead", type=int, metavar="GAMES", help="also run the slow look-ahead player")
    a.add_argument("--watch", metavar="STRATEGY", help="print one game")
    args = a.parse_args()
    sys.modules.setdefault("castle_panic", sys.modules[__name__])
    if args.file:
        spec = importlib.util.spec_from_file_location("user_strategies", args.file)
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
    if args.watch:
        fn = {**STRATEGIES, "lookahead": lookahead}[args.watch]
        won = Game(args.players, random.Random(f"{args.seed}/0"), log=print).run(fn)
        print("WON" if won else "LOST")
        return
    chosen = {n: STRATEGIES[n] for n in args.only.split(",")} if args.only else STRATEGIES
    compare(chosen, args.players, args.games, args.seed)
    if args.lookahead:
        compare({"lookahead": lookahead}, args.players, args.lookahead, args.seed)


if __name__ == "__main__":
    main()
