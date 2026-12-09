# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
import time
import math
import random


def pack_skyline_fixed(W, boxes, order, rot, mode=0):
    n = len(boxes)
    placements = [None] * n
    segs = [[0, 0, W]]
    L = 0
    S = 0
    for idx in order:
        w0, h0 = boxes[idx]
        if rot[idx]:
            w = h0
            h = w0
        else:
            w = w0
            h = h0
        best_y = 10 ** 18
        best_x = 0
        best_waste = 10 ** 18
        # find best segment start
        for i in range(len(segs)):
            sx, sy, sw = segs[i]
            if sx + w > W:
                continue
            y = sy
            covered = sw
            waste = 0
            j = i + 1
            # first segment waste contribution computed later if needed
            while covered < w:
                syj, swj = segs[j][1], segs[j][2]
                if syj > y:
                    y = syj
                covered += swj
                j += 1
            if mode == 2:
                # compute waste under y
                waste = 0
                covered2 = 0
                k = i
                while covered2 < w:
                    segw = segs[k][2]
                    take = segw if covered2 + segw <= w else w - covered2
                    waste += (y - segs[k][1]) * take
                    covered2 += take
                    k += 1
                if waste < best_waste or (waste == best_waste and y < best_y):
                    best_waste = waste
                    best_y = y
                    best_x = sx
            else:
                if y < best_y or (y == best_y and sx < best_x):
                    best_y = y
                    best_x = sx
                    if best_y == 0 and best_x == 0:
                        pass
        bx = best_x
        by = best_y
        top = by + h
        placements[idx] = (bx, by, rot[idx])
        if top > L:
            L = top
        S += top
        endx = bx + w
        new_segs = []
        for sx, sy, sw in segs:
            ex = sx + sw
            if ex <= bx or sx >= endx:
                new_segs.append([sx, sy, sw])
            else:
                if sx < bx:
                    new_segs.append([sx, sy, bx - sx])
                if ex > endx:
                    new_segs.append([endx, sy, ex - endx])
        new_segs.append([bx, top, w])
        new_segs.sort(key=lambda s: s[0])
        merged = []
        for s in new_segs:
            if merged and merged[-1][1] == s[1] and merged[-1][0] + merged[-1][2] == s[0]:
                merged[-1][2] += s[2]
            else:
                merged.append(s)
        segs = merged
    return placements, L, S


def pack_skyline_dynamic(W, boxes, order, mode=0):
    n = len(boxes)
    placements = [None] * n
    rot_out = [0] * n
    segs = [[0, 0, W]]
    L = 0
    S = 0
    for idx in order:
        w0, h0 = boxes[idx]
        best_choice = None  # (key, bx, by, w, h, rot)
        for r in (0, 1):
            if r:
                w, h = h0, w0
            else:
                w, h = w0, h0
            for i in range(len(segs)):
                sx, sy, sw = segs[i]
                if sx + w > W:
                    continue
                y = sy
                covered = sw
                j = i + 1
                while covered < w:
                    if segs[j][1] > y:
                        y = segs[j][1]
                    covered += segs[j][2]
                    j += 1
                waste = 0
                covered2 = 0
                k = i
                while covered2 < w:
                    segw = segs[k][2]
                    take = segw if covered2 + segw <= w else w - covered2
                    waste += (y - segs[k][1]) * take
                    covered2 += take
                    k += 1
                top = y + h
                if mode == 0:
                    key = (top, waste, sx)
                elif mode == 1:
                    key = (top, sx, waste)
                else:
                    key = (waste, top, sx)
                if best_choice is None or key < best_choice[0]:
                    best_choice = (key, sx, y, w, h, r)
        _, bx, by, w, h, r = best_choice
        top = by + h
        placements[idx] = (bx, by, r)
        rot_out[idx] = r
        if top > L:
            L = top
        S += top
        endx = bx + w
        new_segs = []
        for sx, sy, sw in segs:
            ex = sx + sw
            if ex <= bx or sx >= endx:
                new_segs.append([sx, sy, sw])
            else:
                if sx < bx:
                    new_segs.append([sx, sy, bx - sx])
                if ex > endx:
                    new_segs.append([endx, sy, ex - endx])
        new_segs.append([bx, top, w])
        new_segs.sort(key=lambda s: s[0])
        merged = []
        for s in new_segs:
            if merged and merged[-1][1] == s[1] and merged[-1][0] + merged[-1][2] == s[0]:
                merged[-1][2] += s[2]
            else:
                merged.append(s)
        segs = merged
    return placements, L, S, rot_out


def pack_shelf(W, boxes, order, rot):
    n = len(boxes)
    placements = [None] * n
    shelves = []  # [y, height, x]
    next_y = 0
    L = 0
    S = 0
    for idx in order:
        w0, h0 = boxes[idx]
        if rot[idx]:
            w, h = h0, w0
        else:
            w, h = w0, h0
        best = -1
        best_key = None
        for si, (sy, sh, sx) in enumerate(shelves):
            if h <= sh and sx + w <= W:
                key = (sh - h, W - (sx + w))
                if best_key is None or key < best_key:
                    best_key = key
                    best = si
        if best >= 0:
            sy, sh, sx = shelves[best]
            bx, by = sx, sy
            shelves[best][2] += w
        else:
            bx, by = 0, next_y
            shelves.append([next_y, h, w])
            next_y += h
        top = by + h
        placements[idx] = (bx, by, rot[idx])
        if top > L:
            L = top
        S += top
    return placements, L, S


def solve(W, boxes):
    n = len(boxes)
    start = time.monotonic()
    time_limit = 5.0
    deadline = start + time_limit

    areas = [w * h for w, h in boxes]
    maxs = [max(w, h) for w, h in boxes]
    mins = [min(w, h) for w, h in boxes]
    perims = [w + h for w, h in boxes]
    total_area = sum(areas)
    lb_area = (total_area + W - 1) // W

    rot_tall = [0 if h >= w else 1 for w, h in boxes]
    rot_wide = [1 - r for r in rot_tall]
    rot_orig = [0] * n

    best_placements = None
    best_score = None

    def consider(placements, L, S):
        nonlocal best_placements, best_score
        sc = (L, S)
        if best_score is None or sc < best_score:
            best_score = sc
            best_placements = list(placements)
            return True
        return False

    # fallback valid packing: stack vertically
    fb = []
    ycur = 0
    for i in range(n):
        r = rot_tall[i]
        h = maxs[i]
        fb.append((0, ycur, r))
        ycur += h
    consider(fb, ycur, sum(p[1] + maxs[i] for i, p in enumerate(fb)))

    idxs = list(range(n))
    key_funcs = [
        lambda i: (maxs[i], areas[i], mins[i]),
        lambda i: (areas[i], maxs[i], mins[i]),
        lambda i: (maxs[i], mins[i], areas[i]),
        lambda i: (mins[i], maxs[i], areas[i]),
        lambda i: (perims[i], areas[i]),
        lambda i: (areas[i] // max(1, mins[i]), areas[i]),
        lambda i: (maxs[i] * mins[i] * 10 // (maxs[i] + 1), maxs[i]),
        lambda i: (mins[i] * mins[i], areas[i]),
    ]
    orders = []
    seen_orders = set()
    for kf in key_funcs:
        o = sorted(idxs, key=kf, reverse=True)
        t = tuple(o)
        if t not in seen_orders:
            seen_orders.add(t)
            orders.append(o)
    # also width-oriented order (wide width = maxs, already covered) and sorted by tall height then width ascending
    orders.append(sorted(idxs, key=lambda i: (maxs[i], -mins[i]), reverse=True))
    orders.append(sorted(idxs, key=lambda i: (areas[i], mins[i]), reverse=True))

    best_sky_order = orders[0]
    best_sky_rot = list(rot_tall)
    best_sky_score = None

    for order in orders:
        for rot, rname in ((rot_tall, 0), (rot_wide, 1), (rot_orig, 2)):
            for mode in (0, 2):
                try:
                    pl, L, S = pack_skyline_fixed(W, boxes, order, rot, mode=mode)
                except Exception:
                    continue
                consider(pl, L, S)
                if best_sky_score is None or (L, S) < best_sky_score:
                    best_sky_score = (L, S)
                    best_sky_order = list(order)
                    best_sky_rot = list(rot)
            try:
                pl, L, S = pack_shelf(W, boxes, order, rot)
                consider(pl, L, S)
            except Exception:
                pass
        # dynamic orientation variants (fewer orders to save time)
        if order is orders[0] or order is orders[1] or order is orders[3]:
            for mode in (0, 1, 2):
                try:
                    pl, L, S, _ro = pack_skyline_dynamic(W, boxes, order, mode=mode)
                    consider(pl, L, S)
                except Exception:
                    pass
        if time.monotonic() > start + 1.5:
            break

    if best_score is not None and best_score[0] == lb_area and time.monotonic() - start < 0.3:
        # optimal length already; still try a bit to improve S below
        pass

    # ---- Stochastic local search using skyline decoder ----
    cur_order = list(best_sky_order)
    cur_rot = list(best_sky_rot)
    try:
        pl, L, S = pack_skyline_fixed(W, boxes, cur_order, cur_rot, mode=0)
        cur_score = (L, S)
        consider(pl, L, S)
    except Exception:
        cur_score = best_sky_score if best_sky_score else (10 ** 9, 10 ** 9)

    sa_best_order = list(cur_order)
    sa_best_rot = list(cur_rot)
    sa_best_score = cur_score

    log_area = [math.log(max(2, a)) for a in areas]
    log_max = [math.log(max(2, m)) for m in maxs]

    def biased_order():
        scale = random.choice((0.25, 0.5, 0.9, 1.4))
        base = log_area if random.random() < 0.5 else log_max
        keys = [base[i] + random.gauss(0.0, scale) for i in range(n)]
        o = sorted(idxs, key=lambda i: keys[i], reverse=True)
        rot = []
        p_tall = random.choice((0.3, 0.5, 0.7, 0.85))
        for i in range(n):
            rot.append(rot_tall[i] if random.random() < p_tall else rot_wide[i])
        return o, rot

    last_global_improve = time.monotonic()
    last_best_seen = best_score
    iters_since_sa_best = 0
    iteration = 0

    while True:
        now = time.monotonic()
        if now >= deadline:
            break
        if now - last_global_improve > 2.2 and now - start > 1.2:
            break
        iteration += 1
        iters_since_sa_best += 1

        if iters_since_sa_best > 700:
            iters_since_sa_best = 0
            if random.random() < 0.35:
                cur_order, cur_rot = biased_order()
            else:
                cur_order = list(sa_best_order)
                cur_rot = list(sa_best_rot)
                for _ in range(random.randint(5, 14)):
                    a = random.randrange(n)
                    b = random.randrange(n)
                    cur_order[a], cur_order[b] = cur_order[b], cur_order[a]
                    if random.random() < 0.3:
                        bx = cur_order[a]
                        cur_rot[bx] ^= 1
            try:
                pl, L, S = pack_skyline_fixed(W, boxes, cur_order, cur_rot, mode=0)
                cur_score = (L, S)
                if cur_score < sa_best_score:
                    sa_best_score = cur_score
                    sa_best_order = list(cur_order)
                    sa_best_rot = list(cur_rot)
                if consider(pl, L, S):
                    last_global_improve = time.monotonic()
            except Exception:
                continue
            continue

        new_order = list(cur_order)
        new_rot = list(cur_rot)
        r = random.random()
        if r < 0.42:
            a = random.randrange(n)
            b = random.randrange(n)
            if a != b:
                new_order[a], new_order[b] = new_order[b], new_order[a]
        elif r < 0.82:
            a = random.randrange(n)
            b = random.randrange(n)
            if a != b:
                v = new_order.pop(a)
                new_order.insert(b, v)
        elif r < 0.94:
            a = random.randrange(n)
            bx = new_order[a]
            new_rot[bx] ^= 1
            if random.random() < 0.25:
                b = random.randrange(n)
                bx2 = new_order[b]
                new_rot[bx2] ^= 1
        else:
            a = random.randrange(max(1, n - 2))
            ln = random.randint(2, min(9, n - a))
            seg = new_order[a:a + ln]
            seg.reverse()
            new_order[a:a + ln] = seg

        try:
            pl, L, S = pack_skyline_fixed(W, boxes, new_order, new_rot, mode=0)
        except Exception:
            continue
        new_score = (L, S)

        if new_score < sa_best_score:
            sa_best_score = new_score
            sa_best_order = list(new_order)
            sa_best_rot = list(new_rot)
            iters_since_sa_best = 0
        if consider(pl, L, S):
            last_global_improve = time.monotonic()

        # acceptance
        accept = False
        if new_score <= cur_score:
            accept = True
        elif new_score[0] == cur_score[0]:
            progress = (now - start) / max(0.001, time_limit)
            temp = max(40.0, 1800.0 * (1.0 - progress) + 40.0)
            delta = new_score[1] - cur_score[1]
            if delta > 0 and random.random() < math.exp(-delta / temp):
                accept = True
        elif new_score[0] == cur_score[0] + 1 and random.random() < 0.003:
            accept = True

        if accept:
            cur_order = new_order
            cur_rot = new_rot
            cur_score = new_score

        if iteration % 256 == 0:
            # occasional check with waste-mode decoder on current best order
            try:
                pl2, L2, S2 = pack_skyline_fixed(W, boxes, sa_best_order, sa_best_rot, mode=2)
                if consider(pl2, L2, S2):
                    last_global_improve = time.monotonic()
            except Exception:
                pass

    return best_placements


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(("localhost", 7474))
    except Exception:
        sys.exit(1)
    try:
        sock.sendall((name + "\n").encode("ascii"))
        f = sock.makefile("rb")
        while True:
            line = f.readline()
            if not line:
                break
            try:
                text = line.decode("ascii").strip()
            except Exception:
                continue
            if text == "TOURNAMENT_END":
                break
            if not text.startswith("ROUND"):
                continue
            parts = text.split()
            if len(parts) != 4:
                continue
            try:
                W = int(parts[2])
                N = int(parts[3])
            except Exception:
                continue
            boxes = [(1, 2)] * N
            ok = True
            for _ in range(N):
                bl = f.readline()
                if not bl:
                    ok = False
                    break
                bp = bl.decode("ascii", "ignore").strip().split()
                if len(bp) == 4 and bp[0] == "BOX":
                    try:
                        bi = int(bp[1])
                        bw = int(bp[2])
                        bh = int(bp[3])
                        if 0 <= bi < N:
                            boxes[bi] = (bw, bh)
                    except Exception:
                        pass
            if not ok:
                break
            placements = None
            try:
                placements = solve(W, boxes)
            except Exception:
                placements = None
            if placements is None or len(placements) != N or any(p is None for p in placements):
                # safe fallback: vertical stack, tall orientation
                placements = []
                ycur = 0
                for i in range(N):
                    w, h = boxes[i]
                    r = 0 if h >= w else 1
                    placements.append((0, ycur, r))
                    ycur += max(w, h)
            out_lines = []
            for i in range(N):
                x, y, r = placements[i]
                out_lines.append(f"PLACE {i} {int(x)} {int(y)} {int(r)}\n")
            out_lines.append("END\n")
            try:
                sock.sendall("".join(out_lines).encode("ascii"))
            except Exception:
                break
            l1 = f.readline()
            if not l1:
                break
            l2 = f.readline()
            if not l2:
                break
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
