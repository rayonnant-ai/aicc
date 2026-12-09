"""Solvability check for the ThinIce tournament boards (run before freezing
prompt.md). Exhaustive memoised negamax from each board's start position,
capped at NODE_CAP positions. A board that solves well inside one bot's
20 s game clock can't separate strong bots."""
import sys
import time

import server

NODE_CAP = 3_000_000
sys.setrecursionlimit(100000)


class Cap(Exception):
    pass


def solve(grid, a, b):
    H, W = len(grid), len(grid[0])
    flat0 = tuple(max(v, 0) for row in grid for v in row)   # rock -> 0, like water
    nodes = 0
    memo = {}

    def win(me, opp, cells):
        nonlocal nodes
        nodes += 1
        if nodes > NODE_CAP:
            raise Cap
        key = (me, opp, cells)
        if key in memo:
            return memo[key]
        res = False
        for dr, dc in ((-1, 0), (0, 1), (1, 0), (0, -1)):
            r, c = me
            worn = []
            while True:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < H and 0 <= nc < W) or cells[nr * W + nc] == 0 or (nr, nc) == opp:
                    break
                worn.append(r * W + c)
                r, c = nr, nc
            if worn:
                nxt = list(cells)
                for i in worn:
                    nxt[i] -= 1
                if not win(opp, (r, c), tuple(nxt)):
                    res = True
                    break
        memo[key] = res
        return res

    t = time.monotonic()
    try:
        a_wins = win(a, b, flat0)
        return f"SOLVED ({'A' if a_wins else 'B'} wins) in {nodes:,} positions, {time.monotonic() - t:.1f}s"
    except Cap:
        return f"unsolved after {NODE_CAP:,} positions ({time.monotonic() - t:.0f}s)"


if __name__ == '__main__':
    boards, sd_board = server.tournament_boards()
    boards.append(sd_board)
    only = sys.argv[1:]          # e.g. B2 to re-check one board
    for k, (grid, a, b) in enumerate(boards, 1):
        label = f"B{k}" if k <= len(server.BOARD_SIZES) else "SD"
        if only and label not in only:
            continue
        print(f"{label} {len(grid[0])}x{len(grid)}: {solve(grid, a, b)}", flush=True)
        for row in server.board_rows(grid, a, b):
            print("   ", row)
