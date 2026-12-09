# bot author: DeepSeek V4-Pro-0813 (deepseek/deepseek-v4-pro-0813 via OpenRouter)
# bot author: heuristic-skyline-v1
import os
import sys
import socket
import random
from collections import namedtuple

Box = namedtuple('Box', ['idx', 'w', 'h'])


def skyline_pack(boxes, W, mode='top'):
    sky = [0] * W
    placements = []
    total_top = 0
    for box in boxes:
        best_score = None
        best_data = None
        for rot in (0, 1):
            w = box.w if rot == 0 else box.h
            h = box.h if rot == 0 else box.w
            if w > W:
                continue
            for x in range(W - w + 1):
                y = 0
                for k in range(x, x + w):
                    if sky[k] > y:
                        y = sky[k]
                top = y + h
                if mode == 'top':
                    score = (top, y, x)
                elif mode == 'bottom':
                    score = (y, top, x)
                elif mode == 'waste':
                    waste = 0
                    for k in range(x, x + w):
                        waste += y - sky[k]
                    score = (top, waste, y, x)
                elif mode == 'left':
                    score = (x, top, y)
                else:
                    score = (top, y, x)
                if best_score is None or score < best_score:
                    best_score = score
                    best_data = (x, y, rot, w, h, top)
        x, y, rot, w, h, top = best_data
        for k in range(x, x + w):
            sky[k] = top
        placements.append((box.idx, x, y, rot))
        total_top += top
    L = max(sky)
    return placements, L, total_top


def generate_orders(boxes):
    orders = []
    # area descending
    orders.append(sorted(boxes, key=lambda b: (b.w * b.h, max(b.w, b.h)), reverse=True))
    # max side descending
    orders.append(sorted(boxes, key=lambda b: (max(b.w, b.h), b.w * b.h), reverse=True))
    # height descending
    orders.append(sorted(boxes, key=lambda b: (b.h, b.w), reverse=True))
    # width descending
    orders.append(sorted(boxes, key=lambda b: (b.w, b.h), reverse=True))
    # min side descending
    orders.append(sorted(boxes, key=lambda b: (min(b.w, b.h), b.w * b.h), reverse=True))
    # perimeter descending
    orders.append(sorted(boxes, key=lambda b: (b.w + b.h, b.w * b.h), reverse=True))
    # diagonal descending
    orders.append(sorted(boxes, key=lambda b: (b.w * b.w + b.h * b.h, b.w * b.h), reverse=True))
    # ratio descending
    orders.append(sorted(boxes, key=lambda b: (b.w / b.h if b.h else 0, b.w * b.h), reverse=True))
    # ratio ascending
    orders.append(sorted(boxes, key=lambda b: (b.w / b.h if b.h else 0, b.w * b.h)))
    # height ascending
    orders.append(sorted(boxes, key=lambda b: (b.h, b.w)))
    # width ascending
    orders.append(sorted(boxes, key=lambda b: (b.w, b.h)))
    # deterministic random shuffles
    rng = random.Random(12345)
    for _ in range(4):
        lst = boxes[:]
        rng.shuffle(lst)
        orders.append(lst)
    return orders


def compute_best(boxes, W):
    best_placements = None
    best_L = float('inf')
    best_S = float('inf')
    orders = generate_orders(boxes)
    modes = ['top', 'bottom']
    for order in orders:
        for mode in modes:
            placements, L, S = skyline_pack(order, W, mode)
            if L < best_L or (L == best_L and S < best_S):
                best_L = L
                best_S = S
                best_placements = placements
    return best_placements, best_L, best_S


def send_submission(sock, placements):
    lines = []
    for idx, x, y, rot in placements:
        lines.append(f"PLACE {idx} {x} {y} {rot}\n".encode('ascii'))
    lines.append(b"END\n")
    sock.sendall(b''.join(lines))


def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    sock.sendall(botname.encode('ascii') + b'\n')
    reader = sock.makefile('rb')

    boxes = []
    W = 0
    N = 0
    expecting_boxes = False

    while True:
        line = reader.readline()
        if not line:
            break
        line = line.decode('ascii').strip()
        if not line:
            continue
        parts = line.split()
        if parts[0] == 'ROUND':
            # ROUND <round_num> <W> <N>
            W = int(parts[2])
            N = int(parts[3])
            boxes = []
            expecting_boxes = True
        elif parts[0] == 'BOX':
            idx = int(parts[1])
            w = int(parts[2])
            h = int(parts[3])
            boxes.append(Box(idx, w, h))
            if len(boxes) == N:
                expecting_boxes = False
                placements, L, S = compute_best(boxes, W)
                send_submission(sock, placements)
        elif parts[0] in ('OK', 'INVALID'):
            # result line, ignore
            pass
        elif parts[0] == 'END_ROUND':
            # round finished, wait for next ROUND or TOURNAMENT_END
            pass
        elif parts[0] == 'TOURNAMENT_END':
            break
        else:
            # ignore unexpected lines
            pass

    sock.close()


if __name__ == '__main__':
    main()
