# Reference solver for testing the challenge (not a contestant): skyline
# bottom-left placement with orientation choice, then randomised restarts and
# order swaps until a time limit. Used to check that the rounds separate a
# search-based solver from greedy ones.
import os
import random
import socket
import sys
import time

TIME_LIMIT = float(os.environ.get('REF_TIME', '20'))


def skyline_pack(W, boxes, order):
    """Place boxes in the given order; each goes where its top is lowest
    (ties: leftmost), trying both orientations. Returns (L, places)."""
    sky = [0] * W
    places = [None] * len(boxes)
    L = 0
    for i in order:
        w0, h0 = boxes[i]
        best = None
        for rot, (bw, bh) in ((0, (w0, h0)), (1, (h0, w0))):
            if bw > W:
                continue
            # sliding-window max over sky
            for x in range(W - bw + 1):
                y = max(sky[x:x + bw])
                key = (y + bh, y, x)
                if best is None or key < best[0]:
                    best = (key, x, y, rot, bw, bh)
        _, x, y, rot, bw, bh = best
        for k in range(x, x + bw):
            sky[k] = y + bh
        places[i] = (i, x, y, rot)
        L = max(L, y + bh)
    return L, places


def solve(W, boxes, deadline):
    n = len(boxes)
    rng = random.Random(1)
    base = sorted(range(n), key=lambda i: -(boxes[i][0] * boxes[i][1]))
    best_L, best_places = skyline_pack(W, boxes, base)
    best_order = base
    area = sum(w * h for w, h in boxes)
    lb = max(-(-area // W), max(min(b) for b in boxes))
    while time.monotonic() < deadline and best_L > lb:
        order = best_order[:]
        for _ in range(rng.randint(1, 3)):
            a, b = rng.randrange(n), rng.randrange(n)
            order[a], order[b] = order[b], order[a]
        L, places = skyline_pack(W, boxes, order)
        if L <= best_L:
            best_L, best_places, best_order = L, places, order
    return best_places


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit("BOTNAME not set")
    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('r', encoding='ascii', newline='\n')
    sock.sendall((name + '\n').encode())
    while True:
        line = f.readline()
        if not line or line == 'TOURNAMENT_END\n':
            return
        parts = line.split()
        if parts[0] != 'ROUND':
            continue
        t0 = time.monotonic()
        W, N = int(parts[2]), int(parts[3])
        boxes = []
        for _ in range(N):
            _, _, w, h = f.readline().split()
            boxes.append((int(w), int(h)))
        places = solve(W, boxes, t0 + TIME_LIMIT)
        out = ''.join(f"PLACE {i} {x} {y} {r}\n" for i, x, y, r in places)
        sock.sendall((out + 'END\n').encode())
        f.readline()
        f.readline()


if __name__ == '__main__':
    main()
