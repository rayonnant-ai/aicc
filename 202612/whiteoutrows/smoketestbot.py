"""Minimal protocol bot: drops in the first column it hasn't been told is full."""
from botlib import run


def choose(game, searcher, ms):
    _, hts = game.known_board()
    return next(c for c in range(game.W) if c not in game.full_now)


if __name__ == '__main__':
    run(choose, 'smoke')
