#!/usr/bin/env python3
"""Find turns where a strategy's choice is clearly worse than another play.

    python find_disagreements.py --strategy exact_and_tomorrow --players 2 --games 300 --out turns.json

Every legal play (and passing) is tried from the same position, many times, with the hidden cards
and monsters reshuffled. The strategy itself plays out the rest of each game.
"""
import argparse
import json
import random

import castle_panic as c


def value(state, move, strat, n, tag):
    """Win rate if we make `move` now and `strat` plays the rest."""
    wins = 0
    for i in range(n):
        g = state.imagine(random.Random(f"{tag}{i}"))
        if move:
            g.play(move)
        g.finish_turn()
        wins += g.run(strat)
    return wins / n


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--strategy", default="exact_and_tomorrow")
    a.add_argument("--players", type=int, default=2, choices=range(2, 5))
    a.add_argument("--games", type=int, default=300)
    a.add_argument("--gap", type=float, default=0.05, help="smallest win-rate gap worth reporting")
    a.add_argument("--out", default="turns.json")
    args = a.parse_args()
    strat = c.STRATEGIES[args.strategy]
    turns = []

    def spy(state, moves):
        pick = strat(state, moves)
        turns.append((state.imagine(random.Random(0)), moves + [None], pick))
        return pick

    for i in range(args.games):
        c.Game(args.players, random.Random(f"disagree{i}")).run(spy)
    found = []
    for state, moves, pick in turns:
        if len(moves) < 3:
            continue
        rough = {m: value(state, m, strat, 100, "a") for m in moves}
        best = max(rough, key=rough.get)
        if rough[best] - rough[pick] < args.gap:
            continue
        final = {m: value(state, m, strat, 3000, "b") for m in moves}   # fresh shuffles
        best = max(final, key=final.get)
        if final[best] - final[pick] < args.gap:
            continue
        show = lambda m: None if m is None else [m.kind, m.player, m.card.name, m.pos]
        found.append(dict(monsters=state.monsters, wall=state.wall, pile=state.unseen_monsters,
                          hands=[[x.name for x in h] for h in state.hands], current=state.current,
                          pick=show(pick), best=show(best), gap=final[best] - final[pick],
                          options=sorted(([show(m), v] for m, v in final.items()), key=lambda x: -x[1])))
    found.sort(key=lambda t: -t["gap"])
    json.dump(dict(turns=len(turns), found=found), open(args.out, "w"))
    print(f"{len(found)} of {len(turns)} turns have a play at least {args.gap:.0%} better")


if __name__ == "__main__":
    main()
