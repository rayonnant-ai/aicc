# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI o3

import os
import sys
import socket
import time
import random
import math


def oriented_size(box, rot):
    w, h = box
    if rot:
        return h, w
    return w, h


def score_placements(W, boxes, placements):
    L = 0
    S = 0
    for i, (x, y, rot) in enumerate(placements):
        w, h = oriented_size(boxes[i], rot)
        t = y + h
        if t > L:
            L = t
        S += t
    return L, S


def vertical_stack(W, boxes):
    placements = []
    y = 0
    for w, h in boxes:
        if h <= w:
            rot = 0
            hh = h
        else:
            rot = 1
            hh = w
        placements.append((0, y, rot))
        y += hh
    return placements


def validate(W, boxes, placements):
    n = len(boxes)
    if len(placements) != n:
        return False
    rects = []
    for i, p in enumerate(placements):
        if p is None or len(p) != 3:
            return False
        x, y, rot = p
        if not isinstance(x, int) or not isinstance(y, int) or rot not in (0, 1):
            return False
        if x < 0 or y < 0:
            return False
        w, h = oriented_size(boxes[i], rot)
        if x + w > W:
            return False
        rects.append((x, y, w, h))
    for i in range(n):
        x1, y1, w1, h1 = rects[i]
        for j in range(i + 1, n):
            x2, y2, w2, h2 = rects[j]
            if not (x1 + w1 <= x2 or x2 + w2 <= x1 or y1 + h1 <= y2 or y2 + h2 <= y1):
                return False
    return True


def column_compress(W, boxes, placements):
    n = len(boxes)
    heights = [0] * W
    newp = [None] * n
    order = sorted(range(n), key=lambda i: (placements[i][1], placements[i][0], i))
    for i in order:
        x, _y, rot = placements[i]
        w, h = oriented_size(boxes[i], rot)
        y = 0
        end = x + w
        for xx in range(x, end):
            if heights[xx] > y:
                y = heights[xx]
        top = y + h
        for xx in range(x, end):
            heights[xx] = top
        newp[i] = (x, y, rot)
    return newp, score_placements(W, boxes, newp)


def full_compress(W, boxes, placements, deadline=None):
    n = len(boxes)
    rows = []
    newp = [None] * n
    order = sorted(range(n), key=lambda i: (placements[i][1], placements[i][0], i))
    for pos, i in enumerate(order):
        if deadline is not None and (pos & 7) == 0 and time.monotonic() > deadline:
            return placements, score_placements(W, boxes, placements)
        x, _oldy, rot = placements[i]
        w, h = oriented_size(boxes[i], rot)
        mask = ((1 << w) - 1) << x
        y = 0
        while True:
            occ = 0
            end = y + h
            if end > len(rows):
                end2 = len(rows)
            else:
                end2 = end
            for yy in range(y, end2):
                occ |= rows[yy]
            if (occ & mask) == 0:
                break
            y += 1
        need = y + h
        if need > len(rows):
            rows.extend([0] * (need - len(rows)))
        for yy in range(y, need):
            rows[yy] |= mask
        newp[i] = (x, y, rot)
    return newp, score_placements(W, boxes, newp)


def lower_bound(W, boxes):
    area = sum(w * h for w, h in boxes)
    lb = (area + W - 1) // W
    if boxes:
        lb = max(lb, max(min(w, h) for w, h in boxes))
    maxk = min(W, 20)
    for k in range(1, maxk + 1):
        s = 0
        for w, h in boxes:
            m = min(w, h)
            if m * (k + 1) > W:
                s += m
        if s:
            lb = max(lb, (s + k - 1) // k)
    return lb


def make_orders(W, boxes):
    n = len(boxes)
    ids = list(range(n))

    def vals(i):
        w, h = boxes[i]
        a = w * h
        mx = max(w, h)
        mn = min(w, h)
        return w, h, a, mx, mn, abs(w - h), w + h

    key_funcs = [
        lambda i: (-vals(i)[2], -vals(i)[3], -vals(i)[4], i),
        lambda i: (-vals(i)[3], -vals(i)[2], -vals(i)[4], i),
        lambda i: (-vals(i)[4], -vals(i)[2], -vals(i)[3], i),
        lambda i: (-vals(i)[6], -vals(i)[2], i),
        lambda i: (-vals(i)[5], -vals(i)[2], i),
        lambda i: (vals(i)[5], -vals(i)[2], i),
        lambda i: (-vals(i)[0], -vals(i)[1], -vals(i)[2], i),
        lambda i: (-vals(i)[1], -vals(i)[0], -vals(i)[2], i),
        lambda i: (-min(vals(i)[0], vals(i)[1]), -max(vals(i)[0], vals(i)[1]), -vals(i)[2], i),
        lambda i: (-max(vals(i)[0], vals(i)[1]) / max(1, min(vals(i)[0], vals(i)[1])), -vals(i)[2], i),
    ]
    seen = set()
    orders = []
    for kf in key_funcs:
        t = tuple(sorted(ids, key=kf))
        if t not in seen:
            seen.add(t)
            orders.append(list(t))
    return orders


def skyline_eval_item(W, boxes, heights, curL, idx, rule, xrev):
    ow, oh = boxes[idx]
    area = ow * oh
    best = None
    orients = ((ow, oh, 0), (oh, ow, 1))
    for bw, bh, rot in orients:
        if bw > W:
            continue
        if xrev:
            xr = range(W - bw, -1, -1)
        else:
            xr = range(0, W - bw + 1)
        for x in xr:
            y = 0
            s = 0
            end = x + bw
            for xx in range(x, end):
                v = heights[xx]
                s += v
                if v > y:
                    y = v
            waste = y * bw - s
            top = y + bh
            newL = curL if curL >= top else top
            contact = 0
            if y == 0:
                contact += bw
            else:
                for xx in range(x, end):
                    if heights[xx] == y:
                        contact += 1
            if x == 0:
                contact += bh
            else:
                lh = heights[x - 1]
                if lh > y:
                    ov = min(top, lh) - y
                    if ov > 0:
                        contact += ov
            if end == W:
                contact += bh
            else:
                rh = heights[end]
                if rh > y:
                    ov = min(top, rh) - y
                    if ov > 0:
                        contact += ov
            xb = -x if xrev else x
            if rule == 0:
                score = (newL, top, waste, -contact, xb)
            elif rule == 1:
                score = (top, waste, newL, -contact, xb)
            elif rule == 2:
                score = (waste, top, newL, -contact, xb)
            elif rule == 3:
                score = (-contact, newL, top, waste, xb)
            elif rule == 4:
                score = (newL, -area, top, waste, xb)
            else:
                center_penalty = abs((2 * x + bw) - W)
                score = (newL, waste, center_penalty, top, xb)
            cand = (score, x, y, rot, bw, bh, top, newL, waste, contact, area)
            if best is None or cand[0] < best[0]:
                best = cand
    return best


def skyline_pack(W, boxes, order, rule=0, pool=1, select_rule=0, xrev=False, deadline=None):
    n = len(boxes)
    heights = [0] * W
    placements = [None] * n
    remaining = list(order)
    curL = 0
    placed = 0
    while remaining:
        if deadline is not None and (placed & 15) == 0 and time.monotonic() > deadline:
            return None
        if pool <= 1:
            idx = remaining.pop(0)
            cand = skyline_eval_item(W, boxes, heights, curL, idx, rule, xrev)
            if cand is None:
                return None
        else:
            upto = min(pool, len(remaining))
            best_all = None
            best_pos = 0
            for p in range(upto):
                idx2 = remaining[p]
                c = skyline_eval_item(W, boxes, heights, curL, idx2, rule, xrev)
                if c is None:
                    continue
                _score, x, y, rot, bw, bh, top, newL, waste, contact, area = c
                if select_rule == 0:
                    s2 = c[0] + (p,)
                elif select_rule == 1:
                    s2 = (newL, waste, -area, top, p)
                elif select_rule == 2:
                    s2 = (top, newL, waste, -area, p)
                elif select_rule == 3:
                    s2 = (waste, newL, top, -area, p)
                elif select_rule == 4:
                    s2 = (-contact, newL, top, -area, p)
                else:
                    s2 = (newL, -area, waste, top, p)
                if best_all is None or s2 < best_all[0]:
                    best_all = (s2, c, idx2)
                    best_pos = p
            if best_all is None:
                return None
            cand = best_all[1]
            idx = best_all[2]
            remaining.pop(best_pos)
        _score, x, y, rot, bw, bh, top, newL, _waste, _contact, _area = cand
        for xx in range(x, x + bw):
            heights[xx] = top
        placements[idx] = (x, y, rot)
        curL = newL
        placed += 1
    return placements


def shelf_pack(W, boxes, order, new_rule=0):
    n = len(boxes)
    placements = [None] * n
    shelves = []
    totalH = 0
    for idx in order:
        ow, oh = boxes[idx]
        best = None
        for si, sh in enumerate(shelves):
            sy, sheight, used = sh
            for bw, bh, rot in ((ow, oh, 0), (oh, ow, 1)):
                if bw <= W - used and bh <= sheight:
                    rem = W - used - bw
                    slack = sheight - bh
                    score = (rem, slack, sy + bh, si)
                    cand = (score, si, used, sy, rot, bw, bh)
                    if best is None or cand[0] < best[0]:
                        best = cand
        if best is not None:
            _score, si, x, y, rot, bw, _bh = best
            placements[idx] = (x, y, rot)
            shelves[si][2] += bw
        else:
            opts = [(ow, oh, 0), (oh, ow, 1)]
            if new_rule == 0:
                bw, bh, rot = min(opts, key=lambda t: (t[1], -t[0]))
            elif new_rule == 1:
                bw, bh, rot = max(opts, key=lambda t: (t[0], -t[1]))
            else:
                bw, bh, rot = max(opts, key=lambda t: (t[1], t[0]))
            placements[idx] = (0, totalH, rot)
            shelves.append([totalH, bh, bw])
            totalH += bh
    return placements


def rects_intersect(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def prune_free(rects):
    rects = [r for r in dict.fromkeys(rects) if r[2] > 0 and r[3] > 0]
    m = len(rects)
    keep = [True] * m
    for i in range(m):
        if not keep[i]:
            continue
        rx, ry, rw, rh = rects[i]
        rr = rx + rw
        rt = ry + rh
        for j in range(m):
            if i == j or not keep[i]:
                continue
            qx, qy, qw, qh = rects[j]
            if rx >= qx and ry >= qy and rr <= qx + qw and rt <= qy + qh:
                keep[i] = False
                break
    out = [rects[i] for i in range(m) if keep[i]]
    if len(out) > 900:
        out.sort(key=lambda r: (r[1], -(r[2] * r[3])))
        out = out[:900]
    return out


def contact_rect(W, placed_rects, x, y, w, h):
    c = 0
    if x == 0:
        c += h
    if x + w == W:
        c += h
    if y == 0:
        c += w
    for ox, oy, ow, oh in placed_rects:
        if x == ox + ow or x + w == ox:
            ov = min(y + h, oy + oh) - max(y, oy)
            if ov > 0:
                c += ov
        if y == oy + oh or y + h == oy:
            ov = min(x + w, ox + ow) - max(x, ox)
            if ov > 0:
                c += ov
    return c


def maxrects_pack(W, boxes, order, H, heuristic=0, deadline=None):
    if H <= 0:
        return None
    n = len(boxes)
    free = [(0, 0, W, H)]
    placements = [None] * n
    placed_rects = []
    curL = 0
    for pos, idx in enumerate(order):
        if deadline is not None and (pos & 7) == 0 and time.monotonic() > deadline:
            return None
        ow, oh = boxes[idx]
        best = None
        for fr in free:
            fx, fy, fw, fh = fr
            for bw, bh, rot in ((ow, oh, 0), (oh, ow, 1)):
                if bw <= fw and bh <= fh:
                    x = fx
                    y = fy
                    lw = fw - bw
                    lh = fh - bh
                    short = lw if lw < lh else lh
                    longv = lh if lw < lh else lw
                    top = y + bh
                    newL = curL if curL >= top else top
                    if heuristic == 0:
                        score = (short, longv, top, y, x)
                    elif heuristic == 1:
                        score = (longv, short, top, y, x)
                    elif heuristic == 2:
                        score = (fw * fh - bw * bh, short, top, y, x)
                    elif heuristic == 3:
                        score = (top, y, x, short)
                    elif heuristic == 4:
                        con = contact_rect(W, placed_rects, x, y, bw, bh)
                        score = (-con, top, fw * fh - bw * bh, x)
                    else:
                        score = (newL, top, short, x)
                    cand = (score, x, y, rot, bw, bh)
                    if best is None or cand[0] < best[0]:
                        best = cand
        if best is None:
            return None
        _score, x, y, rot, bw, bh = best
        placements[idx] = (x, y, rot)
        placed = (x, y, bw, bh)
        placed_rects.append(placed)
        top = y + bh
        if top > curL:
            curL = top
        new_free = []
        px, py, pw, ph = placed
        pr = px + pw
        pt = py + ph
        for fr in free:
            fx, fy, fw, fh = fr
            if not rects_intersect(fr, placed):
                new_free.append(fr)
                continue
            fr_right = fx + fw
            fr_top = fy + fh
            if px > fx:
                new_free.append((fx, fy, px - fx, fh))
            if pr < fr_right:
                new_free.append((pr, fy, fr_right - pr, fh))
            if py > fy:
                new_free.append((fx, fy, fw, py - fy))
            if pt < fr_top:
                new_free.append((fx, pt, fw, fr_top - pt))
        free = prune_free(new_free)
        if not free and pos != len(order) - 1:
            return None
    return placements


def bitmap_contact(rows, W, x, y, w, h, mask):
    c = 0
    if y == 0:
        c += w
    elif y - 1 < len(rows):
        c += (rows[y - 1] & mask).bit_count()
    if x == 0:
        c += h
    if x + w == W:
        c += h
    if x > 0:
        bit = 1 << (x - 1)
        end = min(y + h, len(rows))
        for yy in range(y, end):
            if rows[yy] & bit:
                c += 1
    if x + w < W:
        bit = 1 << (x + w)
        end = min(y + h, len(rows))
        for yy in range(y, end):
            if rows[yy] & bit:
                c += 1
    return c


def bitmap_pack(W, boxes, order, rule=0, deadline=None):
    n = len(boxes)
    rows = []
    placements = [None] * n
    base_masks = [0] + [(1 << w) - 1 for w in range(1, W + 1)]
    for pos, idx in enumerate(order):
        if deadline is not None and (pos & 3) == 0 and time.monotonic() > deadline:
            return None
        curH = len(rows)
        ow, oh = boxes[idx]
        area = ow * oh
        best = None
        for bw, bh, rot in ((ow, oh, 0), (oh, ow, 1)):
            if bw > W:
                continue
            bmask = base_masks[bw]
            for y in range(0, curH + 1):
                if deadline is not None and (y & 127) == 0 and time.monotonic() > deadline:
                    return None
                occ = 0
                endy = y + bh
                end2 = curH if endy > curH else endy
                for yy in range(y, end2):
                    occ |= rows[yy]
                for x in range(0, W - bw + 1):
                    mask = bmask << x
                    if occ & mask:
                        continue
                    top = y + bh
                    newL = curH if curH >= top else top
                    if rule == 0:
                        score = (newL, top, y, x)
                    elif rule == 1:
                        score = (top, y, x)
                    elif rule == 2:
                        con = bitmap_contact(rows, W, x, y, bw, bh, mask)
                        score = (-con, newL, top, y, x)
                    elif rule == 3:
                        con = bitmap_contact(rows, W, x, y, bw, bh, mask)
                        score = (newL, -con, top, y, x)
                    else:
                        score = (newL, top, -area, y, x)
                    cand = (score, x, y, rot, bw, bh, mask)
                    if best is None or cand[0] < best[0]:
                        best = cand
        if best is None:
            return None
        _score, x, y, rot, bw, bh, mask = best
        need = y + bh
        if need > len(rows):
            rows.extend([0] * (need - len(rows)))
        for yy in range(y, need):
            rows[yy] |= mask
        placements[idx] = (x, y, rot)
    return placements


def solve_round(W, boxes):
    start = time.monotonic()
    deadline = start + 27.8
    n = len(boxes)
    lb = lower_bound(W, boxes)
    best = vertical_stack(W, boxes)
    best, (bestL, bestS) = column_compress(W, boxes, best)
    orders = make_orders(W, boxes)
    good_orders = [tuple(o) for o in orders]

    seed = 1469598103934665603 ^ (W << 32) ^ n
    for i, (w, h) in enumerate(boxes):
        seed ^= (w + 257 * h + 65537 * i) & ((1 << 64) - 1)
        seed = (seed * 1099511628211) & ((1 << 64) - 1)
    rng = random.Random(seed)

    def better(L, S):
        return L < bestL or (L == bestL and S < bestS)

    def update(placements, order=None, do_full=False):
        nonlocal best, bestL, bestS, good_orders
        if placements is None:
            return False
        try:
            cp, (L, S) = column_compress(W, boxes, placements)
            if (do_full or L <= bestL + 1) and L <= 9000 and time.monotonic() < deadline - 0.05:
                cp2, (L2, S2) = full_compress(W, boxes, cp, deadline - 0.02)
                if L2 < L or (L2 == L and S2 < S):
                    cp, L, S = cp2, L2, S2
            if better(L, S):
                best, bestL, bestS = cp, L, S
                if order is not None and len(good_orders) < 40:
                    t = tuple(order)
                    if t not in good_orders:
                        good_orders.append(t)
                return True
        except Exception:
            return False
        return False

    for order in orders:
        if time.monotonic() > deadline:
            break
        for nr in (0, 1, 2):
            update(shelf_pack(W, boxes, order, nr), order, do_full=False)

    for oi, order in enumerate(orders):
        if time.monotonic() > deadline:
            break
        for pool in (1, 4, 8, 14):
            for rule in (0, 1, 2, 3, 4, 5):
                if time.monotonic() > deadline:
                    break
                sel = (rule + oi + pool) % 6
                xr = ((oi + rule + pool) & 1) == 1
                update(skyline_pack(W, boxes, order, rule, pool, sel, xr, deadline), order, do_full=(pool <= 4))
                if bestL <= lb and time.monotonic() - start > 2.5:
                    break
            if bestL <= lb and time.monotonic() - start > 2.5:
                break

    if bestL < 10000 and time.monotonic() < deadline:
        for order in orders[:6]:
            for rule in (0, 3, 2):
                if time.monotonic() > deadline:
                    break
                update(bitmap_pack(W, boxes, order, rule, deadline), order, do_full=False)
                if bestL <= lb and time.monotonic() - start > 3.0:
                    break

    for order in orders:
        if time.monotonic() > deadline:
            break
        for heur in (0, 1, 2, 3, 5, 4):
            if time.monotonic() > deadline:
                break
            target = bestL if bestL <= lb else bestL - 1
            if target < lb:
                target = lb
            improved = update(maxrects_pack(W, boxes, order, target, heur, deadline), order, do_full=True)
            repeats = 0
            while improved and bestL > lb and repeats < 2 and time.monotonic() < deadline:
                repeats += 1
                improved = update(maxrects_pack(W, boxes, order, bestL - 1, heur, deadline), order, do_full=True)
            if bestL <= lb and time.monotonic() - start > 3.0:
                break

    features = []
    for kind in range(8):
        arr = []
        for w, h in boxes:
            a = w * h
            mx = max(w, h)
            mn = min(w, h)
            diff = abs(w - h)
            if kind == 0:
                v = a
            elif kind == 1:
                v = mx * 100 + mn
            elif kind == 2:
                v = mn * 100 + mx
            elif kind == 3:
                v = w * 100 + h
            elif kind == 4:
                v = h * 100 + w
            elif kind == 5:
                v = diff * 100 + a
            elif kind == 6:
                v = (w + h) * 100 + a
            else:
                v = (mx / max(1, mn)) * 10000 + a
            arr.append(v)
        features.append(arr)

    ids = list(range(n))

    def random_order():
        if good_orders and rng.random() < 0.35:
            o = list(rng.choice(good_orders))
            moves = 1 + int(rng.random() * max(2, n * rng.uniform(0.02, 0.12)))
            for _ in range(moves):
                if rng.random() < 0.75:
                    a = rng.randrange(n)
                    b = rng.randrange(n)
                    o[a], o[b] = o[b], o[a]
                else:
                    a = rng.randrange(n)
                    b = rng.randrange(n)
                    item = o.pop(a)
                    o.insert(b, item)
            return o
        arr = rng.choice(features)
        lo = min(arr)
        hi = max(arr)
        scale = (hi - lo + 1.0) * rng.uniform(0.03, 0.90)
        if rng.random() < 0.10:
            return rng.sample(ids, n)
        return sorted(ids, key=lambda i: arr[i] + (rng.random() - 0.5) * scale, reverse=True)

    it = 0
    while time.monotonic() < deadline:
        if bestL <= lb and time.monotonic() - start > 3.2:
            break
        order = random_order()
        mode = it % 12
        it += 1
        if mode <= 7:
            pool = rng.choice((1, 1, 3, 5, 8, 12, 18))
            rule = rng.randrange(6)
            sel = rng.randrange(6)
            xr = bool(rng.getrandbits(1))
            update(skyline_pack(W, boxes, order, rule, pool, sel, xr, deadline), order, do_full=False)
        elif mode <= 9:
            heur = rng.randrange(6)
            if bestL <= lb:
                target = bestL
            elif rng.random() < 0.18:
                target = max(lb, (bestL + lb) // 2)
            else:
                target = max(lb, bestL - 1)
            update(maxrects_pack(W, boxes, order, target, heur, deadline), order, do_full=True)
        else:
            if bestL < 9000 and n <= 220:
                update(bitmap_pack(W, boxes, order, rng.choice((0, 0, 3, 4)), deadline), order, do_full=False)
            else:
                update(skyline_pack(W, boxes, order, rng.randrange(6), rng.choice((1, 6, 12)), rng.randrange(6), bool(rng.getrandbits(1)), deadline), order, do_full=False)

    if bestL <= 9000:
        best, (bestL, bestS) = full_compress(W, boxes, best, time.monotonic() + 0.15)
    if not validate(W, boxes, best):
        best = vertical_stack(W, boxes)
        best, _ = column_compress(W, boxes, best)
    return best


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(1)
    try:
        name_bytes = botname.encode("ascii") + b"\n"
    except Exception:
        sys.exit(1)

    try:
        sock = socket.create_connection(("localhost", 7474))
        sock.sendall(name_bytes)
        f = sock.makefile("rb")
        while True:
            line_b = f.readline()
            if not line_b:
                break
            try:
                line = line_b.decode("ascii").rstrip("\n")
            except Exception:
                break
            if line == "TOURNAMENT_END":
                break
            if not line.startswith("ROUND "):
                continue
            parts = line.split()
            if len(parts) < 4:
                break
            W = int(parts[2])
            N = int(parts[3])
            boxes = [None] * N
            ok = True
            for _ in range(N):
                bline = f.readline()
                if not bline:
                    ok = False
                    break
                bp = bline.decode("ascii").strip().split()
                if len(bp) != 4 or bp[0] != "BOX":
                    ok = False
                    break
                idx = int(bp[1])
                if 0 <= idx < N:
                    boxes[idx] = (int(bp[2]), int(bp[3]))
                else:
                    ok = False
                    break
            if not ok or any(b is None for b in boxes):
                break
            try:
                placements = solve_round(W, boxes)
            except Exception:
                placements = vertical_stack(W, boxes)
                placements, _ = column_compress(W, boxes, placements)
            if not validate(W, boxes, placements):
                placements = vertical_stack(W, boxes)
                placements, _ = column_compress(W, boxes, placements)
            out = []
            for i, (x, y, rot) in enumerate(placements):
                out.append(f"PLACE {i} {x} {y} {rot}\n")
            out.append("END\n")
            sock.sendall("".join(out).encode("ascii"))
            r1 = f.readline()
            if not r1:
                break
            r2 = f.readline()
            if not r2:
                break
    except Exception:
        return
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
