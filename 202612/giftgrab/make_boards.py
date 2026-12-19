"""Generate the GiftGrab boards (run once; the output is pasted into server.py).

Walls are placed in 180-degree-symmetric pairs, so the board looks the same
from both starting corners. Every floor cell must be reachable from every
other, and the two starting corners and their neighbours stay open.
"""
import random
import sys
from collections import deque


def make(W, H, density, seed):
    rnd = random.Random(seed)
    while True:
        g = [['.'] * W for _ in range(H)]
        cells = [(x, y) for y in range(H) for x in range(W)]
        rnd.shuffle(cells)
        target = int(W * H * density)
        n = 0
        for x, y in cells:
            if n >= target:
                break
            mx, my = W - 1 - x, H - 1 - y
            if (x, y) == (mx, my) or max(x, y) <= 1 or max(mx, my) <= 1:
                continue
            if g[y][x] == '#':
                continue
            # short wall segments read better than scattered dots
            dx, dy = rnd.choice(((1, 0), (0, 1)))
            seg = [(x + k * dx, y + k * dy) for k in range(rnd.choice((1, 2, 2, 3)))]
            for sx, sy in seg:
                if 0 <= sx < W and 0 <= sy < H:
                    tx, ty = W - 1 - sx, H - 1 - sy
                    if max(sx, sy) <= 1 or max(tx, ty) <= 1 or (sx, sy) == (tx, ty):
                        continue
                    if g[sy][sx] == '.':
                        g[sy][sx] = g[ty][tx] = '#'
                        n += 2
        floor = [(x, y) for y in range(H) for x in range(W) if g[y][x] == '.']
        seen = {floor[0]}
        q = deque([floor[0]])
        while q:
            x, y = q.popleft()
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < W and 0 <= ny < H and g[ny][nx] == '.' and (nx, ny) not in seen:
                    seen.add((nx, ny))
                    q.append((nx, ny))
        if len(seen) == len(floor):
            return [''.join(r) for r in g]


for name, (W, H, d, s) in {'B1': (15, 11, 0.14, 1812), 'B2': (19, 13, 0.18, 1813), 'B3': (23, 15, 0.20, 1814)}.items():
    rows = make(W, H, d, s)
    print(f"    '{name}': [")
    for r in rows:
        print(f"        '{r}',")
    print("    ],")
