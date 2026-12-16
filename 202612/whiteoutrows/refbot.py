"""Reference bot: alpha-beta over every possible hidden column, iterative
deepening inside a per-move time budget. REFWORST sets the weight on the
worst world (default 0.5); REFFRAC the share of the clock per move."""
import os
from botlib import run

WORST = float(os.environ.get('REFWORST', '0.5'))
FRAC = float(os.environ.get('REFFRAC', '1.0'))


def choose(game, searcher, ms):
    empties = sum(game.H - h for h in game.known_board()[1])
    my_left = max(4, empties // 2)
    budget = min(1.5, FRAC * ms / 1000.0 / my_left)
    return searcher.choose(game, budget, WORST)


if __name__ == '__main__':
    run(choose, 'ref')
