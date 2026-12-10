"""Reference bot for HotAndCold. REFMODE=A (default) picks probes that minimise the
largest group of ring candidates sharing an answer; REFMODE=B maximises the number of
distinct answers. Tracks cells excluded by every answer so far."""
import os
import random

import botlib

MODE = os.environ.get('REFMODE', 'A')


def l1(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def ring(p, d, W, H):
    x0, y0 = p
    out = []
    for dx in range(-d, d + 1):
        r = d - abs(dx)
        for dy in ({r, -r} if r else {0}):
            x, y = x0 + dx, y0 + dy
            if 0 <= x < W and 0 <= y < H:
                out.append((x, y))
    return out


def solve_field(c, W, H, K, rng=random.Random(7)):
    excluded = bytearray(W * H)

    def exclude(p, r):
        x0, y0 = p
        for y in range(max(0, y0 - r), min(H, y0 + r + 1)):
            span = r - abs(y - y0)
            lo, hi = max(0, x0 - span), min(W, x0 + span + 1)
            excluded[y * W + lo:y * W + hi] = b'\x01' * (hi - lo)

    def open_centre():
        pts = [i for i in range(W * H) if not excluded[i]]
        sample = pts if len(pts) <= 2000 else rng.sample(pts, 2000)
        mx = sum(i % W for i in sample) // len(sample)
        my = sum(i // W for i in sample) // len(sample)
        return (mx, my)

    left = K
    p = (W // 2, H // 2)
    d = c.probe(*p)
    while True:
        if d == 0:
            left -= 1
            excluded[p[1] * W + p[0]] = 1
            if left == 0:
                return
            p = open_centre()
            d = c.probe(*p)
            continue
        exclude(p, d - 1)
        R = [g for g in ring(p, d, W, H) if not excluded[g[1] * W + g[0]]]
        while True:
            if len(R) == 1:
                p = R[0]
                d = c.probe(*p)
                break
            cand = set(R)
            for _ in range(300):
                cand.add((rng.randrange(W), rng.randrange(H)))
            best = bq = None
            for q in cand:
                groups = {}
                for g in R:
                    k = l1(q, g)
                    groups[k] = groups.get(k, 0) + 1
                if MODE == 'A':
                    score = (max(groups.values()), -len(groups), q not in R)
                else:
                    score = (-len(groups), max(groups.values()), q not in R)
                if best is None or score < best:
                    best, bq = score, q
            q = bq
            d2 = c.probe(*q)
            if d2 == 0:
                p, d = q, 0
                break
            exclude(q, d2 - 1)
            R2 = [g for g in R if l1(q, g) == d2 and not excluded[g[1] * W + g[0]]]
            if R2:
                R = R2
            else:
                p, d = q, d2      # another gift is nearer to q: chase that one
                break


if __name__ == '__main__':
    botlib.run(solve_field)
