# castle-panic-sim

A simulator for the board game My First Castle Panic. Write a strategy as a Python function and see
how often it wins. No dependencies; Python 3.8+.

    python castle_panic.py                              # compare every built-in strategy
    python castle_panic.py --players 3 --games 20000
    python castle_panic.py --file my_strategies.py      # add your own
    python castle_panic.py --watch save_wilds --seed 7  # print one game turn by turn
    python castle_panic.py --lookahead 200              # also run the slow look-ahead player

- `castle_panic.py`: rules, built-in strategies and the comparison tool. The docstring at the top
  explains what a strategy receives and returns.
- `my_strategies.py`: a starter file for new strategies.
- `find_disagreements.py`: finds turns where a strategy's choice is clearly worse than another play.
- `experiment_player_count.py`: separates the effect of player count from the number of starting cards.

One assumption: the rulebook doesn't say where a Runner goes on an empty board, so it goes on START.
