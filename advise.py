#!/usr/bin/env python3
"""Rate every move in a position from a real game.

    python advise.py --board "G..S.GMGR" --hands "wall, green triangle" "green square, red square" \\
                     --turn 2 --pile G

--board   the 9 spaces from START: G goblin, S shover, M marcher, R runner, . empty
--hands   one quoted, comma-separated list per player: "red circle", "blue hero",
          "any-color square", "wall", "boot"   (use "" for an empty hand)
--pile    monsters still to come, e.g. GGSRM (if left out: everything not on the board, which is
          only right if nothing has been caught yet)
--no-wall the wall is down
--discard cards already played since the last reshuffle (optional; makes it a bit more accurate)
Say the position after the player has drawn. Win rates assume the learned player finishes the game.
"""
import argparse
import random
from collections import Counter

import castle_panic as c
import model

LETTERS = {"G": "goblin", "S": "shover", "R": "runner", "M": "marcher"}


def make_state(board, hands, pile, wall=True, turn=1, discard=(), solo=False):
    by_name = {x.name.lower(): x for x in c.build_deck()}
    g = c.Game(max(len(hands), 1), random.Random(0))
    g.solo = solo
    g.monsters = {i: LETTERS[ch] for i, ch in enumerate(board.upper()) if ch != "."}
    g.pile = [LETTERS[ch] for ch in pile.upper()]
    g.hands = [[by_name[n.strip().lower()] for n in h if n.strip()] for h in hands]
    g.discard = [by_name[n.strip().lower()] for n in discard if n.strip()]
    used = Counter(x.name for x in sum(g.hands, []) + g.discard)
    left = Counter(x.name for x in c.build_deck())
    if used - left:
        raise SystemExit(f"More copies than the deck has: {dict(used - left)}")
    g.deck = [by_name[n.lower()] for n, k in (left - used).items() for _ in range(k)]
    g.wall, g.current, g.lost = wall, turn - 1, False
    return g


def rate(state, strat, n=1000, seed="advise"):
    """[(win rate, move)], best first. Every move faces the same n shuffles of the hidden cards."""
    out = []
    for m in state.legal_moves() + [None]:
        wins = 0
        for i in range(n):
            g = state.imagine(random.Random(f"{seed}{i}"))
            if m:
                g.play(m)
            g.finish_turn()
            wins += g.run(strat)
        out.append((wins / n, m))
    return sorted(out, key=lambda t: -t[0])


def describe(m, state):
    if m is None:
        return "pass"
    who = "" if m.player == state.current else f"player {m.player + 1}'s "
    if m.kind == "wall":
        return f"{who}WALL: rebuild the wall"
    color, shape = c.BOARD[m.pos]
    return f"{who}{m.card}: {m.kind} the {state.monsters[m.pos]} on space {m.pos + 1} ({color} {shape})"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--board", required=True)
    a.add_argument("--hands", nargs="+", required=True)
    a.add_argument("--turn", type=int, default=1)
    a.add_argument("--pile")
    a.add_argument("--no-wall", action="store_true")
    a.add_argument("--discard", default="")
    a.add_argument("--games", type=int, default=1000)
    x = a.parse_args()
    if len(x.board) != len(c.BOARD):
        a.error(f"--board needs {len(c.BOARD)} characters")
    if not 1 <= x.turn <= len(x.hands):
        a.error("--turn must be one of the players in --hands")
    if x.pile is None:
        left = Counter("G" * 10 + "SSRRMM") - Counter(x.board.upper().replace(".", ""))
        x.pile = "".join(left.elements())
    s = make_state(x.board, [h.split(",") for h in x.hands], x.pile, not x.no_wall, x.turn,
                   x.discard.split(","))
    for p, m in rate(s, model.player(model.Net.load()), x.games):
        print(f"{p:6.1%}  {describe(m, s)}")


if __name__ == "__main__":
    main()
