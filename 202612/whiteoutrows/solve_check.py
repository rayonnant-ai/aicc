"""Full-information solve check for WhiteoutRows board sizes.

The whiteout game hides the opponent's latest move, so it is at least as
hard to play perfectly as plain (full-information) four-in-a-row on the
same board. This runs a memoised alpha-beta (bitboards, transposition
table, centre-first ordering, win-in-one checks) on the empty board of each
size with a node cap. If even the full-information game doesn't solve
within the cap, no bot can solve the tournament boards inside a 20 s clock.
A 6x5 and 7x6 run calibrate the solver (7x6 is a known first-player win).
"""
import sys
import time

CAP = int(sys.argv[1]) if len(sys.argv) > 1 else 3_000_000


class Cap(Exception):
    pass


def solve(W, H, cap):
    H1 = H + 1
    bottom = sum(1 << (c * H1) for c in range(W))
    full_mask = bottom * ((1 << H) - 1)
    order = sorted(range(W), key=lambda c: abs(c - (W - 1) / 2))
    col_mask = [((1 << H) - 1) << (c * H1) for c in range(W)]
    bot = [1 << (c * H1) for c in range(W)]
    top = [1 << (c * H1 + H - 1) for c in range(W)]
    tt = {}
    nodes = [0]

    def won(p):
        for s in (1, H1, H1 + 1, H1 - 1):
            m = p & (p >> s)
            if m & (m >> (2 * s)):
                return True
        return False

    def negamax(cur, mask, moves, alpha, beta):
        # cur = pieces of the player to move; returns +1 win, 0 draw, -1 loss
        nodes[0] += 1
        if nodes[0] > cap:
            raise Cap
        if moves == W * H:
            return 0
        for c in order:
            if not mask & top[c]:
                mv = (mask + bot[c]) & col_mask[c]
                if won(cur | mv):
                    return 1
        key = cur + mask
        e = tt.get(key)
        if e is not None:
            lo, hi = e
            if lo >= beta:
                return lo
            if hi <= alpha:
                return hi
            alpha, beta = max(alpha, lo), min(beta, hi)
            if alpha >= beta:
                return alpha
        a0, best = alpha, -1
        opp = cur ^ mask
        for c in order:
            if mask & top[c]:
                continue
            nm = mask | ((mask + bot[c]) & col_mask[c])
            v = -negamax(opp, nm, moves + 1, -beta, -alpha)
            if v > best:
                best = v
            if v > alpha:
                alpha = v
            if alpha >= beta:
                break
        lo, hi = tt.get(key, (-1, 1))
        if best <= a0:
            hi = best
        elif best >= beta:
            lo = best
        else:
            lo = hi = best
        tt[key] = (lo, hi)
        return best

    t0 = time.time()
    try:
        v = negamax(0, 0, 0, -1, 1)
        res = {1: 'first-player win', 0: 'draw', -1: 'second-player win'}[v]
    except Cap:
        res = f'UNSOLVED within {cap:,} nodes'
    return res, nodes[0], time.time() - t0


if __name__ == '__main__':
    print(f"node cap {CAP:,}")
    for W, H in [(5, 4), (6, 5), (7, 6), (8, 6), (9, 7), (11, 8), (10, 7)]:
        res, n, t = solve(W, H, CAP)
        print(f"{W}x{H}: {res}  ({min(n, CAP):,} nodes, {t:.1f} s)", flush=True)
