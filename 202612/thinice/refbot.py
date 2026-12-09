"""ThinIce reference bot: iterative-deepening alpha-beta with a slide-territory
evaluation. Not a contestant; a yardstick for the baseline race."""
import time

from naivebot import DIRS, main

INF = 10 ** 6


def moves(g, H, W, me, other):
    out = []
    for d, (dr, dc) in DIRS.items():
        r, c = me
        cracked = []
        while True:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < H and 0 <= nc < W) or g[nr][nc] <= 0 or (nr, nc) == other:
                break
            cracked.append((r, c))
            r, c = nr, nc
        if cracked:
            out.append((d, (r, c), cracked))
    return out


def territory(g, H, W, a, b):
    """BFS by slide moves from both skaters at once; a cell (stop point)
    reached first by one side counts for it. Returns count_a - count_b."""
    dist = {}
    frontier = [(a, 0), (b, 1)]
    owner = {a: 0, b: 1}
    score = [0, 0]
    while frontier:
        nxt = []
        for p, who in frontier:
            other = b if who == 0 else a
            for _, end, _ in moves(g, H, W, p, other):
                if end not in owner:
                    owner[end] = who
                    score[who] += 1
                    nxt.append((end, who))
        frontier = nxt
    return score[0] - score[1]


class Timeout(Exception):
    pass


def search(g, H, W, me, opp, depth, alpha, beta, deadline, counter):
    counter[0] += 1
    if counter[0] & 255 == 0 and time.monotonic() > deadline:
        raise Timeout
    ms = moves(g, H, W, me, opp)
    if not ms:
        return -INF + 1
    if depth == 0:
        return territory(g, H, W, me, opp) * 10 + len(ms)
    best = -INF
    for _, end, cracked in ms:
        for r, c in cracked:
            g[r][c] -= 1
        try:
            v = -search(g, H, W, opp, end, depth - 1, -beta, -alpha, deadline, counter)
        finally:            # a Timeout must not leave the board worn
            for r, c in cracked:
                g[r][c] += 1
        if v > best:
            best = v
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


def choose(board, me, ms_left):
    opp = 'B' if me == 'A' else 'A'
    g, H, W = board.g, board.H, board.W
    budget = min(0.3, ms_left / 1000 / 40)
    deadline = time.monotonic() + budget
    root = moves(g, H, W, board.pos[me], board.pos[opp])
    best = root[0][0]
    depth = 1
    try:
        while depth < 40:
            counter = [0]
            scored = []
            for d, end, cracked in root:
                for r, c in cracked:
                    g[r][c] -= 1
                try:
                    v = -search(g, H, W, board.pos[opp], end, depth - 1, -INF, INF, deadline, counter)
                finally:
                    for r, c in cracked:
                        g[r][c] += 1
                scored.append((v, d))
            scored.sort(reverse=True)
            best = scored[0][1]
            root.sort(key=lambda m: -next(v for v, d in scored if d == m[0]))
            depth += 1
    except Timeout:
        pass
    return best


if __name__ == '__main__':
    main(choose)
