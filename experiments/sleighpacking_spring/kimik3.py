# bot author: Kimi K3 (moonshotai/kimi-k3 via OpenRouter)
# bot author: Claude Opus 4.8 (Anthropic)
import os
import sys
import socket
import time
import random


def pack_into(profile, order, boxes, W, Hlimit, xs, ys, rots):
    # Skyline / bottom-left best-fit on a unit-column height profile.
    # Places each box (both rotations) at the position minimizing its top,
    # tie-breaking by snugness of fit. Returns False if some box cannot be
    # placed within Hlimit.
    for idx in order:
        w, h = boxes[idx]
        btop = 1 << 30
        bx = -1
        brot = 0
        bbw = 0
        by = 0
        bfit = -1
        for bw, bh, rot in ((w, h, 0), (h, w, 1)):
            if bw > W:
                continue
            for x in range(W - bw + 1):
                seg = profile[x:x + bw]
                y = max(seg)
                top = y + bh
                if Hlimit is not None and top > Hlimit:
                    continue
                if top < btop:
                    btop = top
                    bx = x
                    brot = rot
                    bbw = bw
                    by = y
                    bfit = sum(seg)
                elif top == btop:
                    s = sum(seg)
                    if s > bfit:
                        bfit = s
                        bx = x
                        brot = rot
                        bbw = bw
                        by = y
        if bx < 0:
            return False
        xs[idx] = bx
        ys[idx] = by
        rots[idx] = brot
        for x in range(bx, bx + bbw):
            profile[x] = btop
    return True


def pack(order, boxes, W, Hlimit):
    N = len(boxes)
    xs = [0] * N
    ys = [0] * N
    rots = [0] * N
    if pack_into([0] * W, order, boxes, W, Hlimit, xs, ys, rots):
        return (xs, ys, rots)
    return None


def evaluate(boxes, p):
    xs, ys, rots = p
    L = 0
    S = 0
    for i in range(len(boxes)):
        w, h = boxes[i]
        t = ys[i] + (h if rots[i] == 0 else w)
        S += t
        if t > L:
            L = t
    return L, S


def lns(best, boxes, W, Hlimit, rng):
    # Ruin-and-recreate: remove top-region plus random boxes from the best
    # packing, keep the rest fixed, and repack the removed ones.
    xs, ys, rots = best
    N = len(boxes)
    tops = [0] * N
    for i in range(N):
        w, h = boxes[i]
        tops[i] = ys[i] + (h if rots[i] == 0 else w)
    k = max(4, int(N * rng.uniform(0.10, 0.40)))
    mandatory = [i for i in range(N) if tops[i] > Hlimit]
    if len(mandatory) >= k:
        remove = set(rng.sample(mandatory, k))
    else:
        remove = set(mandatory)
        bytop = sorted(range(N), key=lambda i: -tops[i])
        for i in bytop:
            if len(remove) >= k:
                break
            remove.add(i)
        while len(remove) < k:
            remove.add(rng.randrange(N))
    profile = [0] * W
    nxs = list(xs)
    nys = list(ys)
    nrots = list(rots)
    for i in range(N):
        if i in remove:
            continue
        w, h = boxes[i]
        bw = w if nrots[i] == 0 else h
        t = tops[i]
        x0 = nxs[i]
        for x in range(x0, x0 + bw):
            if profile[x] < t:
                profile[x] = t
    rem = [i for i in range(N) if i in remove]
    if rng.random() < 0.5:
        rem.sort(key=lambda i: -(boxes[i][0] * boxes[i][1] * rng.uniform(0.7, 1.4)))
    else:
        rng.shuffle(rem)
    if pack_into(profile, rem, boxes, W, Hlimit, nxs, nys, nrots):
        return (nxs, nys, nrots)
    return None


def solve(W, boxes, deadline):
    N = len(boxes)
    rng = random.Random()
    idxs = list(range(N))
    areas = [boxes[i][0] * boxes[i][1] for i in idxs]
    maxs = [max(boxes[i]) for i in idxs]
    mins = [min(boxes[i]) for i in idxs]
    sums = [boxes[i][0] + boxes[i][1] for i in idxs]
    hs = [boxes[i][1] for i in idxs]
    ws = [boxes[i][0] for i in idxs]

    bestL = None
    bestS = None
    bestP = None
    for key in (maxs, areas, mins, sums, hs, ws):
        o = sorted(idxs, key=lambda i: -key[i])
        p = pack(o, boxes, W, None)
        L, S = evaluate(boxes, p)
        if bestL is None or (L, S) < (bestL, bestS):
            bestL, bestS, bestP = L, S, p

    area = sum(areas)
    LB = (area + W - 1) // W
    m = max(mins)
    if m > LB:
        LB = m

    while time.monotonic() < deadline:
        if bestL > LB and rng.random() < 0.85:
            H = bestL - 1
        else:
            H = bestL
        if rng.random() < 0.55:
            p = lns(bestP, boxes, W, H, rng)
        else:
            r = rng.random()
            if r < 0.30:
                base = areas
            elif r < 0.55:
                base = maxs
            elif r < 0.70:
                base = mins
            elif r < 0.85:
                base = sums
            else:
                base = None
            if base is None:
                o = idxs[:]
                rng.shuffle(o)
            else:
                o = sorted(idxs, key=lambda i: -(base[i] * rng.uniform(0.7, 1.43)))
            p = pack(o, boxes, W, H)
        if p is None:
            continue
        L, S = evaluate(boxes, p)
        if (L, S) < (bestL, bestS):
            bestL, bestS, bestP = L, S, p
    return bestP


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    sock.sendall(name.encode('ascii') + b'\n')
    f = sock.makefile('rb')
    W = 0
    N = 0
    boxes = []
    got = 0
    while True:
        line = f.readline()
        if not line:
            break
        parts = line.split()
        if not parts:
            continue
        tag = parts[0]
        if tag == b'ROUND':
            W = int(parts[2])
            N = int(parts[3])
            boxes = [None] * N
            got = 0
        elif tag == b'BOX':
            boxes[int(parts[1])] = (int(parts[2]), int(parts[3]))
            got += 1
            if got == N:
                t0 = time.monotonic()
                try:
                    p = solve(W, boxes, t0 + 27.0)
                except Exception:
                    p = pack(sorted(range(N),
                                    key=lambda i: -(boxes[i][0] * boxes[i][1])),
                             boxes, W, None)
                xs, ys, rots = p
                out = []
                ap = out.append
                for i in range(N):
                    ap("PLACE %d %d %d %d" % (i, xs[i], ys[i], rots[i]))
                ap("END")
                sock.sendall(("\n".join(out) + "\n").encode('ascii'))
        elif tag == b'TOURNAMENT_END':
            break
        # OK / INVALID / END_ROUND lines are consumed and ignored.
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
