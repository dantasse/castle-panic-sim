# castle-panic-sim

A simulator for the board game My First Castle Panic. Write a strategy as a Python function and see
how often it wins, or ask for the best move in a real position. Python 3.8+. `castle_panic.py` needs
nothing else; the learned player and the advisor need numpy.

    python castle_panic.py                              # compare every built-in strategy
    python castle_panic.py --players 3 --games 20000
    python castle_panic.py --file my_strategies.py      # add your own
    python castle_panic.py --watch best_rules --seed 7  # print one game turn by turn
    python castle_panic.py --file model.py --only best_rules,learned
    python advise.py --board "G..S.GMGR" --hands "wall, green triangle" "green square, red square" \
                     --turn 2 --pile G                  # rate every move in a position

Win rates over 20,000 games:

| Player | 2 players | 3 players | 4 players |
|---|---|---|---|
| `best_rules` | 56.9% | 81.4% | 93.1% |
| `learned` | 64.1% | 86.3% | 95.6% |

- `castle_panic.py`: rules, built-in strategies and the comparison tool. The docstring at the top
  explains what a strategy receives and returns.
- `my_strategies.py`: a starter file for new strategies.
- `model.py`, `model.npz`: the learned player. `python model.py train` retrains it in about 5 minutes.
- `advise.py`: rates every move in a position.
- `find_disagreements.py`: finds turns where a strategy's choice is clearly worse than another play.
- `experiment_player_count.py`: shows that extra players only help by adding a starting card each.

One assumption: the rulebook doesn't say where a Runner goes on an empty board, so it goes on START.
