"""Why do more players win more often? Vary players and starting cards separately."""
import random
import castle_panic as c

N = 20000
strat = c.exact_and_tomorrow_boot
print("rows: players; columns: total cards dealt at the start (one card played per turn)")
print("        " + "".join(f"{k:>8}" for k in (1, 2, 3, 4, 6)))
for players in (1, 2, 3, 4):
    row = []
    for cards in (1, 2, 3, 4, 6):
        wins = 0
        for i in range(N):
            g = c.Game(players, random.Random(f"pc{i}"), start_cards=cards)
            g.solo = False          # one card per turn, even with one player
            wins += g.run(strat)
        row.append(wins / N)
    print(f"{players:>8}" + "".join(f"{w:8.1%}" for w in row))
