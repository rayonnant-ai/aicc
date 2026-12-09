# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM 4.6

import os
import socket
import sys
import time
import random


def trivial_pack(boxes):
    """Guaranteed-valid fallback: stack every box in its own row at x=0."""
    placements = []
    y = 0
    for (w, h) in boxes:
        placements.append((0, y, 0))
        y += h
    return placements


def attempt(W, boxes, order):
    """Skyline bottom-left heuristic for one box order. Returns (L, S, placements)."""
    N = len(boxes)
    heights = [0] * W
    placements = [None] * N
    S = 0
    for i in order:
        w, h = boxes[i]
        best = None
        for rot, (bw, bh) in ((0, (w, h)), (1, (h, w))):
            if bw > W:
                continue
            for x in range(W - bw + 1):
                y = max(heights[x:x + bw])
                key = (y + bh, y, x)
                if best is None or key < best[0]:
                    best = (key, x, y, rot, bw, bh)
        _, x, y, rot, bw, bh = best
        top = y + bh
        for xx in range(x, x + bw):
            heights[xx] = top
        placements[i] = (x, y, rot)
        S += top
    L = max(heights)
    return (L, S, placements)


def solve(W, boxes, deadline):
    N = len(boxes)
    best = None
    idx = list(range(N))
    orders = [
        sorted(idx, key=lambda i: -(boxes[i][0] * boxes[i][1])),
        sorted(idx, key=lambda i: -max(boxes[i])),
        sorted(idx, key=lambda i: -boxes[i][0]),
        sorted(idx, key=lambda i: -boxes[i][1]),
        sorted(idx, key=lambda i: -(boxes[i][0] + boxes[i][1])),
        sorted(idx, key=lambda i: -(boxes[i][0] * boxes[i][1] + boxes[i][1])),
    ]
    rng = random.Random(987654321)
    base = sorted(idx, key=lambda i: -(boxes[i][0] * boxes[i][1]))
    n = 0
    while time.time() < deadline and n < 5000:
        if n < len(orders):
            order = orders[n]
        else:
            order = base[:]
            for _ in range(max(2, N // 4)):
                a = rng.randrange(N)
                b = rng.randrange(N)
                order[a], order[b] = order[b], order[a]
        n += 1
        try:
            res = attempt(W, boxes, order)
        except Exception:
            continue
        if best is None or (res[0], res[1]) < (best[0], best[1]):
            best = res
    return best


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    sock = socket.create_connection(("localhost", 7474))
    sock.sendall((name + "\n").encode("ascii"))
    reader = sock.makefile("r", encoding="ascii", newline="\n")

    while True:
        line = reader.readline()
        if not line:
            break
        line = line.rstrip("\n")
        if line == "TOURNAMENT_END":
            break
        if not line.startswith("ROUND"):
            continue
        parts = line.split()
        round_num = int(parts[1])
        W = int(parts[2])
        N = int(parts[3])
        boxes = []
        for _ in range(N):
            bl = reader.readline().rstrip("\n")
            p = bl.split()
            boxes.append((int(p[2]), int(p[3])))

        start = time.time()
        deadline = start + 22.0
        placements = None
        try:
            res = solve(W, boxes, deadline)
            if res is not None:
                placements = res[2]
        except Exception:
            placements = None
        if placements is None or len(placements) != N or any(p is None for p in placements):
            placements = trivial_pack(boxes)

        out = []
        for i in range(N):
            x, y, rot = placements[i]
            out.append("PLACE %d %d %d %d" % (i, x, y, rot))
        out.append("END")
        sock.sendall(("\n".join(out) + "\n").encode("ascii"))

        # Read the two result lines for this round.
        r1 = reader.readline()
        r2 = reader.readline()
        if not r1 or not r2:
            break

    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
