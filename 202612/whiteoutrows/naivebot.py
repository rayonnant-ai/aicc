"""Naive bot: ignores the opponent. Completes its own four if it can,
otherwise drops in the most central non-full column that extends its own
lines, with a deterministic tie-break."""
from botlib import run, four_at


def choose(game, searcher, ms):
    grid, hts = game.known_board()
    mid = (game.W - 1) / 2
    best, best_key = None, None
    for c in range(game.W):
        if hts[c] >= game.H or c in game.full_now:
            continue
        r = hts[c]
        grid[r][c] = game.me
        win = four_at(grid, r, c)
        own = sum(1 for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                  if 0 <= r + dr < game.H and 0 <= c + dc < game.W and grid[r + dr][c + dc] == game.me)
        grid[r][c] = 0
        key = (win, own, -abs(c - mid), -c)
        if best_key is None or key > best_key:
            best, best_key = c, key
    return best


if __name__ == '__main__':
    run(choose, 'naive')
