"""Blind stacker: keeps dropping in one column (STACKCOL, default the
centre) until a piece lands on something that isn't its own, then moves
one column right and starts again. Tests that delayed reveals stop it."""
import os
from botlib import run

state = {}


def choose(game, searcher, ms):
    if state.get('game') is not game:
        state['game'] = game
        state['col'] = int(os.environ.get('STACKCOL', game.W // 2)) % game.W
    mine = {(c, r) for c, r in game.my_moves}
    if game.my_moves:
        c, r = game.my_moves[-1]
        if c == state['col'] and r > 0 and (c, r - 1) not in mine:
            state['col'] = (state['col'] + 1) % game.W
    while state['col'] in game.full_now:
        state['col'] = (state['col'] + 1) % game.W
    _, hts = game.known_board()
    for k in range(game.W):
        c = (state['col'] + k) % game.W
        if hts[c] < game.H and c not in game.full_now:
            state['col'] = c
            return c
    return state['col']


if __name__ == '__main__':
    run(choose, 'stacker')
