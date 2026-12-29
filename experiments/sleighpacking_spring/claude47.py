# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# bot author: claude
import os, sys, socket, time, random

def pack_skyline(boxes, W, order):
    skyline = [[0, 0, W]]
    N = len(boxes)
    placements = [None] * N
    max_y = 0
    sum_y = 0

    for idx in order:
        w, h = boxes[idx]
        best = None
        for bw, bh, rot in ((w, h, 0), (h, w, 1)):
            if bw > W:
                continue
            nseg = len(skyline)
            for si in range(nseg):
                sx = skyline[si][0]
                if sx + bw > W:
                    continue
                y = 0
                limit = sx + bw
                for sj in range(si, nseg):
                    seg = skyline[sj]
                    if seg[0] >= limit:
                        break
                    if seg[1] > y:
                        y = seg[1]
                top = y + bh
                if best is None or top < best[0] or (top == best[0] and sx < best[1]):
                    best = (top, sx, bw, bh, rot)

        if best is None:
            return None
        top, sx, bw, bh, rot = best
        y_pos = top - bh
        placements[idx] = (sx, y_pos, rot)
        if top > max_y:
            max_y = top
        sum_y += top

        new_sky = []
        added = False
        end = sx + bw
        for seg in skyline:
            x0, sy, sw = seg
            x1 = x0 + sw
            if x1 <= sx:
                new_sky.append([x0, sy, sw])
            elif x0 >= end:
                if not added:
                    new_sky.append([sx, top, bw])
                    added = True
                new_sky.append([x0, sy, sw])
            else:
                if x0 < sx:
                    new_sky.append([x0, sy, sx - x0])
                if not added:
                    new_sky.append([sx, top, bw])
                    added = True
                if x1 > end:
                    new_sky.append([end, sy, x1 - end])
        if not added:
            new_sky.append([sx, top, bw])

        merged = []
        for seg in new_sky:
            if merged and merged[-1][1] == seg[1] and merged[-1][0] + merged[-1][2] == seg[0]:
                merged[-1][2] += seg[2]
            else:
                merged.append(seg)
        skyline = merged

    return (max_y, sum_y, placements)


def solve(W, boxes, deadline):
    N = len(boxes)

    orderings = []
    orderings.append(sorted(range(N), key=lambda i: (-max(boxes[i]), -min(boxes[i]))))
    orderings.append(sorted(range(N), key=lambda i: (-min(boxes[i]), -max(boxes[i]))))
    orderings.append(sorted(range(N), key=lambda i: -boxes[i][0] * boxes[i][1]))
    orderings.append(sorted(range(N), key=lambda i: -boxes[i][1]))
    orderings.append(sorted(range(N), key=lambda i: -boxes[i][0]))
    orderings.append(sorted(range(N), key=lambda i: -(boxes[i][0] + boxes[i][1])))
    orderings.append(sorted(range(N), key=lambda i: (-max(boxes[i]), -boxes[i][0] * boxes[i][1])))

    best = None
    best_order = None
    for order in orderings:
        if time.time() >= deadline:
            break
        r = pack_skyline(boxes, W, order)
        if r is not None:
            if best is None or (r[0], r[1]) < (best[0], best[1]):
                best = r
                best_order = order

    while time.time() < deadline:
        if best_order is None:
            order = list(range(N))
            random.shuffle(order)
        else:
            order = best_order[:]
            k = random.randint(2, max(2, N // 6))
            for _ in range(k):
                i = random.randrange(N)
                j = random.randrange(N)
                order[i], order[j] = order[j], order[i]
        r = pack_skyline(boxes, W, order)
        if r is not None and (best is None or (r[0], r[1]) < (best[0], best[1])):
            best = r
            best_order = order

    return best


def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))

    buf = bytearray()

    def readline():
        while True:
            idx = buf.find(b'\n')
            if idx >= 0:
                line = bytes(buf[:idx]).decode('ascii')
                del buf[:idx + 1]
                return line
            data = sock.recv(8192)
            if not data:
                return None
            buf.extend(data)

    while True:
        line = readline()
        if line is None:
            break
        if line == 'TOURNAMENT_END':
            break
        if not line.startswith('ROUND'):
            continue
        parts = line.split()
        W = int(parts[2])
        N = int(parts[3])
        boxes = []
        for _ in range(N):
            bl = readline().split()
            boxes.append((int(bl[2]), int(bl[3])))

        start = time.time()
        deadline = start + 27.0
        result = solve(W, boxes, deadline)
        if result is None:
            y = 0
            placements = []
            for w, h in boxes:
                placements.append((0, y, 0))
                y += h
        else:
            _, _, placements = result

        out = []
        for i, p in enumerate(placements):
            x, y, rot = p
            out.append(f'PLACE {i} {x} {y} {rot}')
        out.append('END')
        sock.sendall(('\n'.join(out) + '\n').encode('ascii'))

        readline()
        readline()

    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
