# castle-panic-sim

A simulator for the board game My First Castle Panic. Write a strategy as a Python function and see
how often it wins, or ask for the best move in a real position. Python 3.8+. `castle_panic.py` needs
nothing else; the learned player and the advisor need numpy.

    python castle_panic.py                              # compare every built-in strategy
    python castle_panic.py --players 3 --games 20000
    python castle_panic.py --file my_strategies.py      # add your own
    python castle_panic.py --watch rules_2 --seed 7  # print one game turn by turn
    python castle_panic.py --file model.py --only rules_2,learned
    python advise.py --board "G..S.GMGR" --hands "wall, green triangle" "green square, red square" \
                     --turn 2 --pile G                  # rate every move in a position

Win rates over 40,000 games or more:

| Player | 2 players | 3 players | 4 players |
|---|---|---|---|
| `basic_4` | 55.8% | 79.8% | 92.6% |
| `rules_1` | 57.4% | 81.2% | 93.2% |
| `rules_2` | 59.4% | 82.5% | 93.7% |
| `learned` | 67.0% | 88.2% | 96.6% |
| `learned_lookahead` | about 69% | | |

`learned_lookahead` was measured with the fast engine on 15,000 games. In Python it takes about 0.1 seconds
a game, over 100 times as long as `learned`, so use a smaller `--games`.

- `castle_panic.py`: rules, built-in strategies and the comparison tool. The docstring at the top
  explains what a strategy receives and returns.
- `my_strategies.py`: a starter file for new strategies.
- `model.py`, `model.npz`: the learned player. `python model.py train` trains a small network from scratch
  in about 6 minutes. The saved one is larger and was trained further with `fast/train.py`.
- `advise.py`: rates every move in a position.
- `find_disagreements.py`: finds turns where a strategy's choice is clearly worse than another play.
- `experiment_player_count.py`: shows that extra players only help by adding a starting card each.

## Fast engine (`fast/`, C++, 2 players)

- `core.h`: the game, the network and exact one-turn look-ahead.
- `lib.cpp`, `cp.py`: play games and generate training data from Python.
- `train.py`: fits the network to its own look-ahead values, over and over (value iteration).
- `rules.cpp`: searches for the best rule list of each length. `./rules 3 7 110 1`
- `bound.cpp`: a ceiling on how often perfect play could win.

Build with `make` in `fast/`.

One assumption: the rulebook doesn't say where a Runner goes on an empty board, so it goes on START.
