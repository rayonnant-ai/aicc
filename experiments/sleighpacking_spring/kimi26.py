# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
# bot author: tournament-bot
import os
import sys
import socket
import time
import random


def pack_order(W, boxes, order):
    profile = [0] * W
    placements = [None] * len(boxes)
    L = 0
    S = 0
    for idx in order:
        w, h, i = boxes[idx]
        best_new_L = 10**9
        best_top = 10**9
        best_base = -1
        best_x = 0
        best_rot = 0

        if w <= W:
            limit = W - w
            p = profile
            hh = h
            curL = L
            for x in range(limit + 1):
                base = max(p[x:x + w])
                top = base + hh
                new_L = top if top > curL else curL
                if (new_L < best_new_L or
                    (new_L == best_new_L and top < best_top) or
                    (new_L == best_new_L and top == best_top and base > best_base)):
                    best_new_L = new_L
                    best_top = top
                    best_base = base
                    best_x = x
                    best_rot = 0

        if h <= W:
            limit = W - h
            p = profile
            ww = w
            curL = L
            for x in range(limit + 1):
                base = max(p[x:x + h])
                top = base + ww
                new_L = top if top > curL else curL
                if (new_L < best_new_L or
                    (new_L == best_new_L and top < best_top) or
                    (new_L == best_new_L and top == best_top and base > best_base)):
                    best_new_L = new_L
                    best_top = top
                    best_base = base
                    best_x = x
                    best_rot = 1

        if best_rot == 0:
            ww, hh = w, h
        else:
            ww, hh = h, w
        top = best_base + hh
        for k in range(best_x, best_x + ww):
            profile[k] = top
        if top > L:
            L = top
        S += top
        placements[i] = (i, best_x, best_base, best_rot)
    return placements, L, S


def solve(W, boxes, deadline):
    N = len(boxes)
    indices = list(range(N))
    total_area = sum(w * h for w, h, _ in boxes)
    max_min_side = max(min(w, h) for w, h, _ in boxes)
    lower_bound = max((total_area + W - 1) // W, max_min_side)

    best_placements = None
    best_L = 10**9
    best_S = 10**9
    best_order = None
    rng = random.Random()

    def evaluate(order):
        nonlocal best_placements, best_L, best_S, best_order
        placements, L, S = pack_order(W, boxes, order)
        if L < best_L or (L == best_L and S < best_S):
            best_L = L
            best_S = S
            best_placements = placements
            best_order = order[:]
            return True
        return False

    deterministic = [
        sorted(indices, key=lambda i: boxes[i][0] * boxes[i][1], reverse=True),
        sorted(indices, key=lambda i: max(boxes[i][0], boxes[i][1]), reverse=True),
        sorted(indices, key=lambda i: min(boxes[i][0], boxes[i][1]), reverse=True),
        sorted(indices, key=lambda i: abs(boxes[i][0] - boxes[i][1]), reverse=True),
        sorted(indices, key=lambda i: boxes[i][0] + boxes[i][1], reverse=True),
        sorted(indices, key=lambda i: boxes[i][0], reverse=True),
        sorted(indices, key=lambda i: boxes[i][1], reverse=True),
        sorted(indices, key=lambda i: (boxes[i][0] * boxes[i][1], max(boxes[i][0], boxes[i][1])), reverse=True),
        sorted(indices, key=lambda i: boxes[i][0] * boxes[i][1]),
        sorted(indices, key=lambda i: max(boxes[i][0], boxes[i][1])),
    ]

    for order in deterministic:
        evaluate(order)
        if best_L == lower_bound or time.perf_counter() > deadline:
            return best_placements, best_L, best_S

    for _ in range(30):
        order = indices[:]
        rng.shuffle(order)
        evaluate(order)
        if best_L == lower_bound or time.perf_counter() > deadline:
            return best_placements, best_L, best_S

    if best_order is None:
        best_order = indices[:]

    current_order = best_order[:]
    no_improve = 0

    while time.perf_counter() < deadline:
        saved = current_order[:]
        move = rng.randint(0, 2)
        if move == 0:
            a, b = rng.sample(range(N), 2)
            current_order[a], current_order[b] = current_order[b], current_order[a]
        elif move == 1:
            a = rng.randint(0, N - 1)
            b = rng.randint(0, N - 1)
            if a != b:
                val = current_order.pop(a)
                if b > a:
                    b -= 1
                current_order.insert(b, val)
        else:
            a, b = sorted(rng.sample(range(N), 2))
            current_order[a:b + 1] = reversed(current_order[a:b + 1])

        if evaluate(current_order):
            no_improve = 0
        else:
            current_order = saved
            no_improve += 1

        if no_improve >= 400:
            order = indices[:]
            rng.shuffle(order)
            evaluate(order)
            if best_order:
                current_order = best_order[:]
                a, b = sorted(rng.sample(range(N), 2))
                sub = current_order[a:b + 1]
                rng.shuffle(sub)
                current_order[a:b + 1] = sub
            else:
                current_order = order
            no_improve = 0

    return best_placements, best_L, best_S


def main():
    BOTNAME = os.environ.get('BOTNAME', '')
    if not BOTNAME:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((BOTNAME + '\n').encode())

    f = sock.makefile('rb')

    def read_line():
        line = f.readline()
        if not line:
            return None
        return line.decode().rstrip('\n')

    while True:
        line = read_line()
        if line is None:
            break
        if line.startswith('ROUND'):
            parts = line.split()
            W = int(parts[2])
            N = int(parts[3])
            boxes = []
            for _ in range(N):
                bline = read_line()
                while bline is None:
                    bline = read_line()
                bp = bline.split()
                idx = int(bp[1])
                w = int(bp[2])
                h = int(bp[3])
                boxes.append((w, h, idx))
            deadline = time.perf_counter() + 29.0
            placements, L, S = solve(W, boxes, deadline)
            out_lines = []
            for p in placements:
                out_lines.append(f"PLACE {p[0]} {p[1]} {p[2]} {p[3]}\n")
            out_lines.append("END\n")
            sock.sendall(''.join(out_lines).encode())
        elif line.startswith('OK'):
            pass
        elif line.startswith('INVALID'):
            pass
        elif line.startswith('END_ROUND'):
            pass
        elif line.startswith('TOURNAMENT_END'):
            break

    sock.close()


if __name__ == '__main__':
    main()
