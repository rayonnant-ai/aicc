# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Grok 4 (xAI)
import gc
import os
import random
import re
import socket
import sys
import time

PLACE_RE = re.compile(
    r"^PLACE (0|[1-9][0-9]{0,6}) (0|[1-9][0-9]{0,6}) (0|[1-9][0-9]{0,6}) ([01])$"
)
HOLE_CAP_DEFAULT = 180
FREE_CAP = 130
N_MODES = 8


class LineReader:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def readline(self):
        buf = self.buf
        while b"\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                self.buf = b""
                return buf.decode("ascii", "replace")
            buf += chunk
        i = buf.find(b"\n")
        line = buf[:i]
        self.buf = buf[i + 1 :]
        return line.decode("ascii", "replace")


def lower_bound(boxes, W):
    area = 0
    lb = 0
    stack = 0
    half = W // 2
    for w, h in boxes:
        area += w * h
        m = w if w < h else h
        if m > lb:
            lb = m
        if m > half:
            stack += m
    area_lb = (area + W - 1) // W
    if area_lb > lb:
        lb = area_lb
    if stack > lb:
        lb = stack
    return lb, area


def row_pack(boxes, W):
    places = []
    y = 0
    for w, h in boxes:
        if w <= W:
            places.append((0, y, 0))
            y += h
        else:
            places.append((0, y, 1))
            y += w
    return places


def metrics(places, boxes):
    L = 0
    S = 0
    for i, (x, y, rot) in enumerate(places):
        w, h = boxes[i]
        if rot:
            h = w
        top = y + h
        S += top
        if top > L:
            L = top
    return L, S


def valid(places, boxes, W):
    n = len(boxes)
    if not places or len(places) != n:
        return False
    rects = []
    for i, p in enumerate(places):
        if not p or len(p) != 3:
            return False
        x, y, rot = p
        if type(x) is not int or type(y) is not int or type(rot) is not int:
            return False
        if rot not in (0, 1) or x < 0 or y < 0 or x > 9999999 or y > 9999999:
            return False
        bw, bh = boxes[i]
        if rot:
            bw, bh = bh, bw
        if bw <= 0 or bh <= 0 or x + bw > W:
            return False
        rects.append((x, y, x + bw, y + bh))
    for i in range(n):
        x1, y1, x2, y2 = rects[i]
        for j in range(i + 1, n):
            a1, b1, a2, b2 = rects[j]
            if x1 < a2 and a1 < x2 and y1 < b2 and b1 < y2:
                return False
    return True


def get_rots(w, h, policy):
    if policy == 1:
        if w >= h:
            return ((0, w, h),)
        return ((1, h, w),)
    if policy == 2:
        if h >= w:
            return ((0, w, h),)
        return ((1, h, w),)
    if policy == 3:
        return ((0, w, h),)
    if policy == 4:
        return ((1, h, w),)
    return ((0, w, h), (1, h, w))


def placement_score(mode, y, x, waste, new_max, h):
    top = y + h
    if mode == 0:
        return (y, x, waste, h)
    if mode == 1:
        return (y, waste, x, h)
    if mode == 2:
        return (new_max, y, x, waste, h)
    if mode == 3:
        return (new_max, y, waste, x, h)
    if mode == 4:
        return (new_max, waste, y, x, h)
    if mode == 5:
        return (new_max, top, waste, x, h)
    if mode == 6:
        return (new_max, y, -x, waste, h)
    return (top, y, waste, x, h)


def prune_contained(rects):
    n = len(rects)
    if n <= 1:
        return rects
    keep = [1] * n
    for i in range(n):
        if not keep[i]:
            continue
        ax, ay, aw, ah = rects[i]
        ar = ax + aw
        at = ay + ah
        for j in range(n):
            if i == j or not keep[j]:
                continue
            bx, by, bw, bh = rects[j]
            if ax <= bx and ay <= by and ar >= bx + bw and at >= by + bh:
                keep[j] = 0
    return [rects[i] for i in range(n) if keep[i]]


def consume(rects, x, y, w, h):
    new = []
    x2 = x + w
    y2 = y + h
    for hx, hy, hw, hh in rects:
        fx2 = hx + hw
        fy2 = hy + hh
        if x >= fx2 or x2 <= hx or y >= fy2 or y2 <= hy:
            if hw > 0 and hh > 0:
                new.append((hx, hy, hw, hh))
            continue
        if x > hx:
            rw = x - hx
            if rw > 0 and hh > 0:
                new.append((hx, hy, rw, hh))
        if x2 < fx2:
            rw = fx2 - x2
            if rw > 0 and hh > 0:
                new.append((x2, hy, rw, hh))
        if y > hy:
            rh = y - hy
            if rh > 0 and hw > 0:
                new.append((hx, hy, hw, rh))
        if y2 < fy2:
            rh = fy2 - y2
            if rh > 0 and hw > 0:
                new.append((hx, y2, hw, rh))
    return new


def trim_holes(holes, cap):
    if len(holes) <= cap:
        return holes
    recent_n = cap // 3
    if recent_n < 1:
        recent_n = 1
    if recent_n >= len(holes):
        return holes[-cap:]
    recent = holes[-recent_n:]
    older = holes[:-recent_n]
    older.sort(key=lambda r: r[2] * r[3], reverse=True)
    keep = cap - len(recent)
    if keep < 0:
        return recent[-cap:]
    return older[:keep] + recent


def gap_rects(sky, x0, width, top):
    if width <= 0 or top <= 0:
        return []
    rects = []
    i = 0
    while i < width:
        floor = sky[x0 + i]
        if floor >= top:
            i += 1
            continue
        j = i + 1
        while j < width and sky[x0 + j] == floor:
            j += 1
        rh = top - floor
        rw = j - i
        if rw > 0 and rh > 0:
            rects.append((x0 + i, floor, rw, rh))
        i = j
    extra = []
    n = width
    for l in range(n):
        if sky[x0 + l] >= top:
            continue
        max_f = 0
        for r in range(l, n):
            sv = sky[x0 + r]
            if sv > max_f:
                max_f = sv
            if max_f >= top:
                break
            if l > 0 and sky[x0 + l - 1] <= max_f:
                continue
            if r + 1 < n and sky[x0 + r + 1] <= max_f:
                continue
            rw = r - l + 1
            rh = top - max_f
            if rw > 1 and rh > 0:
                extra.append((rw * rh, x0 + l, max_f, rw, rh))
    if not extra:
        return rects
    extra.sort(reverse=True)
    seen = set(rects)
    added = 0
    for _area, rx, ry, rw, rh in extra:
        if added >= 12:
            break
        rec = (rx, ry, rw, rh)
        if rec not in seen:
            rects.append(rec)
            seen.add(rec)
            added += 1
    return rects


def _impossible(boxes, W, target):
    if target is None:
        return False
    if target <= 0:
        return True
    half = W // 2
    stack = 0
    area_sum = 0
    for w, h in boxes:
        area_sum += w * h
        m = w if w < h else h
        if m > target:
            return True
        if m > half:
            stack += m
    if stack > target or area_sum > target * W:
        return True
    return False


def pack_skyline(boxes, W, order, mode, rot_policy, target, use_holes, deadline, areas, window=1, hole_cap=HOLE_CAP_DEFAULT):
    n = len(boxes)
    if len(order) != n:
        return None
    if _impossible(boxes, W, target):
        return None
    sky = [0] * W
    holes = []
    places = [None] * n
    cur_max = [0]
    prefix = [0] * (W + 1)
    score_fn = placement_score

    def choose(idx):
        w0, h0 = boxes[idx]
        rots = get_rots(w0, h0, rot_policy)
        best = None
        cm = cur_max[0]
        tgt = target
        sky_l = sky
        holes_l = holes
        for rot, w, h in rots:
            if w > W:
                continue
            if tgt is not None and h > tgt:
                continue
            acc = 0
            for i in range(W):
                acc += sky_l[i]
                prefix[i + 1] = acc
            limit = W - w + 1
            for x in range(limit):
                yv = sky_l[x]
                end = x + w
                skip = False
                if tgt is not None and yv + h > tgt:
                    skip = True
                else:
                    for t in range(x + 1, end):
                        v = sky_l[t]
                        if v > yv:
                            yv = v
                            if tgt is not None and yv + h > tgt:
                                skip = True
                                break
                if skip:
                    continue
                waste = yv * w - (prefix[end] - prefix[x])
                top = yv + h
                nm = top if top > cm else cm
                sc = score_fn(mode, yv, x, waste, nm, h)
                if best is None or sc < best[0]:
                    best = (sc, x, yv, rot, w, h, 0)
            if use_holes and holes_l:
                for hx, hy, hw, hh in holes_l:
                    if w > hw or h > hh:
                        continue
                    if tgt is not None and hy + h > tgt:
                        continue
                    waste = hw * hh - w * h
                    top = hy + h
                    nm = top if top > cm else cm
                    sc = score_fn(mode, hy, hx, waste, nm, h)
                    if best is None or sc < best[0]:
                        best = (sc, hx, hy, rot, w, h, 1)
                    if hw != w:
                        bx = hx + hw - w
                        sc = score_fn(mode, hy, bx, waste, nm, h)
                        if best is None or sc < best[0]:
                            best = (sc, bx, hy, rot, w, h, 1)
        return best

    def commit(idx, cand):
        _sc, x, y, rot, w, h, kind = cand
        places[idx] = (x, y, rot)
        if kind == 0:
            flat = True
            sky_x = sky[x]
            if sky_x != y:
                flat = False
            else:
                for t in range(x + 1, x + w):
                    if sky[t] != y:
                        flat = False
                        break
            gaps = None
            if use_holes and not flat:
                gaps = gap_rects(sky, x, w, y)
            nh = y + h
            for c in range(x, x + w):
                sky[c] = nh
            if nh > cur_max[0]:
                cur_max[0] = nh
            if use_holes:
                if gaps:
                    holes.extend(gaps)
                new_h = consume(holes, x, y, w, h)
                holes[:] = new_h
                if len(holes) > hole_cap:
                    pruned = prune_contained(holes)
                    if len(pruned) > hole_cap:
                        pruned = trim_holes(pruned, hole_cap)
                    holes[:] = pruned
        else:
            new_h = consume(holes, x, y, w, h)
            holes[:] = new_h
            if len(holes) > hole_cap:
                pruned = prune_contained(holes)
                if len(pruned) > hole_cap:
                    pruned = trim_holes(pruned, hole_cap)
                holes[:] = pruned

    if window <= 1:
        for step, idx in enumerate(order):
            if (step & 7) == 0 and time.perf_counter() >= deadline:
                return None
            cand = choose(idx)
            if cand is None:
                return None
            commit(idx, cand)
    else:
        up = list(order[: min(window, n)])
        nxt = min(window, n)
        placed = 0
        while placed < n:
            if (placed & 3) == 0 and time.perf_counter() >= deadline:
                return None
            best = None
            for ui, idx in enumerate(up):
                cand = choose(idx)
                if cand is None:
                    continue
                sc = cand[0]
                key = (sc[0], sc[1], -areas[idx], cand[1])
                if best is None or key < best[0]:
                    best = (key, cand, ui, idx)
            if best is None:
                return None
            _key, cand, ui, idx = best
            commit(idx, cand)
            up.pop(ui)
            if nxt < n:
                up.append(order[nxt])
                nxt += 1
            placed += 1
    if any(p is None for p in places):
        return None
    return places


def pack_maxrects(boxes, W, H, order, heuristic, deadline):
    n = len(boxes)
    if H is None or H <= 0 or len(order) != n:
        return None
    if _impossible(boxes, W, H):
        return None
    free = [(0, 0, W, H)]
    places = [None] * n
    for step, idx in enumerate(order):
        if (step & 7) == 0 and time.perf_counter() >= deadline:
            return None
        w0, h0 = boxes[idx]
        best = None
        for rot, w, h in ((0, w0, h0), (1, h0, w0)):
            if w > W or h > H:
                continue
            for fx, fy, fw, fh in free:
                if w <= fw and h <= fh:
                    dw = fw - w
                    dh = fh - h
                    short = dw if dw < dh else dh
                    long_ = dh if dw < dh else dw
                    if heuristic == 1:
                        score_l = (short, long_, fy, fx, h)
                        score_r = (short, long_, fy, fx + dw, h)
                    elif heuristic == 2:
                        waste = fw * fh - w * h
                        score_l = (waste, fy, fx, h)
                        score_r = (waste, fy, fx + dw, h)
                    else:
                        score_l = (fy, fx, short, h)
                        score_r = (fy, fx + dw, short, h)
                    if best is None or score_l < best[0]:
                        best = (score_l, fx, fy, rot, w, h)
                    if dw and (best is None or score_r < best[0]):
                        best = (score_r, fx + dw, fy, rot, w, h)
        if best is None:
            return None
        _sc, x, y, rot, w, h = best
        places[idx] = (x, y, rot)
        free = consume(free, x, y, w, h)
        if len(free) > 36 and (step & 15) == 15:
            free = prune_contained(free)
        if len(free) > FREE_CAP:
            free = prune_contained(free)
            if len(free) > FREE_CAP:
                free.sort(key=lambda r: r[2] * r[3], reverse=True)
                free = free[:FREE_CAP]
        if not free and step + 1 < n:
            return None
    if any(p is None for p in places):
        return None
    return places


def pack_shelf(boxes, W, order, rot_policy):
    n = len(boxes)
    places = [None] * n
    shelves = []
    y_cursor = 0
    for idx in order:
        w0, h0 = boxes[idx]
        rots = get_rots(w0, h0, rot_policy)
        best = None
        for rot, w, h in rots:
            if w > W:
                continue
            for si, (sy, sh, sx) in enumerate(shelves):
                if w <= W - sx and h <= sh:
                    score = (sy, sh - h, sx, h)
                    if best is None or score < best[0]:
                        best = (score, si, rot, w, h)
            score = (y_cursor, 0, 0, h)
            if best is None or score < best[0]:
                best = (score, -1, rot, w, h)
        if best is None:
            return None
        _sc, si, rot, w, h = best
        if si < 0:
            places[idx] = (0, y_cursor, rot)
            shelves.append([y_cursor, h, w])
            y_cursor += h
        else:
            sy, sh, sx = shelves[si]
            places[idx] = (sx, sy, rot)
            shelves[si][2] = sx + w
    return places


def post_process(places, boxes, W):
    n = len(boxes)
    xs = [0] * n
    ys = [0] * n
    ws = [0] * n
    hs = [0] * n
    rots = [0] * n
    for i, (x, y, rot) in enumerate(places):
        bw, bh = boxes[i]
        if rot:
            bw, bh = bh, bw
        xs[i] = x
        ys[i] = y
        ws[i] = bw
        hs[i] = bh
        rots[i] = rot

    def overlaps(i, x, y, w, h):
        x2 = x + w
        y2 = y + h
        for j in range(n):
            if j == i:
                continue
            if x < xs[j] + ws[j] and xs[j] < x2 and y < ys[j] + hs[j] and ys[j] < y2:
                return True
        return False

    def gravity():
        moved_any = False
        for _ in range(4):
            moved = False
            order = sorted(range(n), key=lambda i: ys[i])
            for i in order:
                x = xs[i]
                y = ys[i]
                w = ws[i]
                x2 = x + w
                new_y = 0
                for j in range(n):
                    if j == i:
                        continue
                    if x < xs[j] + ws[j] and xs[j] < x2:
                        top = ys[j] + hs[j]
                        if top <= y and top > new_y:
                            new_y = top
                if new_y < y:
                    ys[i] = new_y
                    moved = True
                    moved_any = True
            if not moved:
                break
        return moved_any

    gravity()
    for _ in range(2):
        changed = False
        for i in range(n):
            w = ws[i]
            h = hs[i]
            if h <= w:
                continue
            nw, nh = h, w
            if nw > W:
                continue
            y = ys[i]
            x = xs[i]
            cands = []
            if x + nw <= W:
                cands.append(x)
            cands.append(0)
            cands.append(W - nw)
            seen = set()
            for nx in cands:
                if nx in seen or nx < 0 or nx + nw > W:
                    continue
                seen.add(nx)
                if not overlaps(i, nx, y, nw, nh):
                    xs[i] = nx
                    ws[i] = nw
                    hs[i] = nh
                    rots[i] = 1 - rots[i]
                    changed = True
                    break
        if not changed:
            break
    gravity()
    return [(xs[i], ys[i], rots[i]) for i in range(n)]


def polish(places, boxes, W, deadline, rng, limit_items=None):
    n = len(boxes)
    xs = [0] * n
    ys = [0] * n
    ws = [0] * n
    hs = [0] * n
    rots = [0] * n
    for i, (x, y, rot) in enumerate(places):
        bw, bh = boxes[i]
        if rot:
            bw, bh = bh, bw
        xs[i] = x
        ys[i] = y
        ws[i] = bw
        hs[i] = bh
        rots[i] = rot

    def gap_y(i, x, w, h):
        x2 = x + w
        blockers = []
        for j in range(n):
            if j == i:
                continue
            if x < xs[j] + ws[j] and xs[j] < x2:
                blockers.append((ys[j], ys[j] + hs[j]))
        if not blockers:
            return 0
        blockers.sort()
        y = 0
        for ys_, ye in blockers:
            if y + h <= ys_:
                return y
            if ye > y:
                y = ye
        return y

    def cands_for(i, w):
        limit = W - w
        seen = [False] * (W + 1)
        out = []

        def add(x):
            if 0 <= x <= limit and not seen[x]:
                seen[x] = True
                out.append(x)

        add(0)
        for j in range(n):
            if j == i:
                continue
            add(xs[j] + ws[j])
            add(xs[j] - w)
        return out

    def overlaps_any(i, x, y, w, h):
        x2 = x + w
        y2 = y + h
        for j in range(n):
            if j == i:
                continue
            if x < xs[j] + ws[j] and xs[j] < x2 and y < ys[j] + hs[j] and ys[j] < y2:
                return True
        return False

    passes = 0
    max_passes = 6 if limit_items is None else 2
    while time.perf_counter() < deadline and passes < max_passes:
        passes += 1
        cur_L = 0
        cur_S = 0
        for i in range(n):
            top = ys[i] + hs[i]
            cur_S += top
            if top > cur_L:
                cur_L = top
        items = sorted(range(n), key=lambda i: ys[i] + hs[i], reverse=True)
        if limit_items is not None and limit_items < n:
            top_items = items[:limit_items]
            rest = items[limit_items:]
            if rest and rng is not None:
                extra_n = 3 if len(rest) >= 3 else len(rest)
                top_items = top_items + rng.sample(rest, extra_n)
            items = top_items
        improved = False
        for i in items:
            if time.perf_counter() >= deadline:
                break
            w0, h0 = boxes[i]
            min_h = w0 if w0 < h0 else h0
            if ys[i] == 0 and hs[i] == min_h:
                continue
            Lwo = 0
            Swo = 0
            for j in range(n):
                if j == i:
                    continue
                top = ys[j] + hs[j]
                Swo += top
                if top > Lwo:
                    Lwo = top
            best = None
            best_key = (cur_L, cur_S)
            for rot in (0, 1):
                if rot == 0:
                    w, h = w0, h0
                else:
                    w, h = h0, w0
                if w > W:
                    continue
                best_y = None
                best_x = 0
                for x in cands_for(i, w):
                    y = gap_y(i, x, w, h)
                    if best_y is None or y < best_y or (y == best_y and x < best_x):
                        best_y = y
                        best_x = x
                if best_y is None:
                    continue
                new_top = best_y + h
                new_L = new_top if new_top > Lwo else Lwo
                new_S = Swo + new_top
                key = (new_L, new_S)
                if key < best_key:
                    best_key = key
                    best = (best_x, best_y, rot, w, h)
            if best is not None:
                x, y, rot, w, h = best
                if overlaps_any(i, x, y, w, h):
                    continue
                xs[i] = x
                ys[i] = y
                rots[i] = rot
                ws[i] = w
                hs[i] = h
                cur_L, cur_S = best_key
                improved = True
        if not improved:
            break
    return [(xs[i], ys[i], rots[i]) for i in range(n)]


def build_orders(boxes, W, areas, maxds, minds):
    n = len(boxes)
    idx = list(range(n))
    orders = []

    def add(key, reverse=True):
        o = idx[:]
        o.sort(key=key, reverse=reverse)
        orders.append(o)

    add(lambda i: areas[i])
    add(lambda i: maxds[i])
    add(lambda i: minds[i])
    add(lambda i: maxds[i] + minds[i])
    add(lambda i: maxds[i] - minds[i])
    add(lambda i: boxes[i][0])
    add(lambda i: boxes[i][1])
    add(lambda i: (maxds[i], areas[i]))
    add(lambda i: (areas[i], maxds[i]))
    add(lambda i: (1 if maxds[i] * 2 > W else 0, maxds[i], areas[i]))
    add(lambda i: (minds[i], areas[i]))
    add(lambda i: areas[i], reverse=False)
    area_order = orders[0][:]
    snake = area_order[:]
    flip = False
    i = 0
    group = 4
    while i < n:
        j = i + group
        if j > n:
            j = n
        if flip:
            snake[i:j] = list(reversed(snake[i:j]))
        flip = not flip
        i = j
    orders.append(snake)
    large = orders[0]
    mixed = []
    a = 0
    b = n - 1
    while a <= b:
        mixed.append(large[a])
        if a != b:
            mixed.append(large[b])
        a += 1
        b -= 1
    orders.append(mixed)
    return orders


def mutate(order, rng, k=1):
    o = order[:]
    n = len(o)
    if n < 2:
        return o
    for _ in range(k):
        op = rng.randrange(5)
        if op == 0:
            i = rng.randrange(n - 1)
            o[i], o[i + 1] = o[i + 1], o[i]
        elif op == 1:
            i = rng.randrange(n)
            j = rng.randrange(n)
            o[i], o[j] = o[j], o[i]
        elif op == 2:
            i = rng.randrange(n)
            j = rng.randrange(n)
            if i > j:
                i, j = j, i
            o[i : j + 1] = list(reversed(o[i : j + 1]))
        elif op == 3:
            i = rng.randrange(n)
            j = rng.randrange(n)
            item = o.pop(i)
            o.insert(j, item)
        else:
            i = rng.randrange(n)
            length = rng.randint(2, min(12, n - i))
            seg = o[i : i + length]
            rng.shuffle(seg)
            o[i : i + length] = seg
    return o


def crossover(a, b, rng):
    n = len(a)
    if n < 2:
        return a[:]
    cut = rng.randrange(1, n)
    used = set(a[:cut])
    child = list(a[:cut])
    for x in b:
        if x not in used:
            child.append(x)
            used.add(x)
    if len(child) != n:
        return a[:]
    return child


def random_biased_order(areas, maxds, rng):
    n = len(areas)
    kind = rng.randrange(4)
    if kind == 0:
        beta = rng.choice((0.1, 0.35, 0.7, 1.5, 3.0))
        keys = [-(areas[i] * (1.0 + beta * rng.random())) for i in range(n)]
        return sorted(range(n), key=lambda i: keys[i])
    if kind == 1:
        beta = rng.choice((0.2, 0.5, 1.0, 2.0))
        keys = [-(maxds[i] * (1.0 + beta * rng.random())) for i in range(n)]
        return sorted(range(n), key=lambda i: keys[i])
    if kind == 2:
        beta = rng.choice((0.3, 1.0, 2.0))
        keys = [-(areas[i] * maxds[i] * (1.0 + beta * rng.random())) for i in range(n)]
        return sorted(range(n), key=lambda i: keys[i])
    o = list(range(n))
    rng.shuffle(o)
    return o


def ruin_top(order, places, boxes, rng):
    n = len(order)
    tops = []
    for i in range(n):
        _x, y, rot = places[i]
        w, h = boxes[i]
        if rot:
            h = w
        tops.append((y + h, i))
    tops.sort(reverse=True)
    k_lo = n // 30
    if k_lo < 2:
        k_lo = 2
    k_hi = n // 6
    if k_hi < 4:
        k_hi = 4
    if k_hi > n:
        k_hi = n
    if k_lo > k_hi:
        k_lo = k_hi
    k = rng.randint(k_lo, k_hi)
    remove = set()
    for t in range(k):
        remove.add(tops[t][1])
    extra = k // 2
    for _ in range(extra):
        remove.add(rng.randrange(n))
    kept = [i for i in order if i not in remove]
    removed = [i for i in order if i in remove]
    rng.shuffle(removed)
    if rng.random() < 0.55:
        return removed + kept
    o = kept
    for item in removed:
        o.insert(rng.randrange(len(o) + 1), item)
    return o


def weighted_choice(weights, rng):
    total = 0
    for w in weights:
        total += w
    if total <= 0:
        return 0
    r = rng.randrange(total)
    acc = 0
    for i, w in enumerate(weights):
        acc += w
        if r < acc:
            return i
    return len(weights) - 1


def solve(boxes, W, t0, rnd):
    n = len(boxes)
    search_deadline = t0 + 26.4
    hard_deadline = t0 + 27.9
    lb, area = lower_bound(boxes, W)
    areas = [w * h for w, h in boxes]
    maxds = [w if w >= h else h for w, h in boxes]
    minds = [w if w <= h else h for w, h in boxes]
    max_side = 0
    for m in maxds:
        if m > max_side:
            max_side = m
    rng = random.Random((rnd * 1000003 + W * 97 + n * 13 + area) & 0xFFFFFFFF)
    hole_cap = [HOLE_CAP_DEFAULT]

    init_order = sorted(range(n), key=lambda i: areas[i], reverse=True)
    best_places = pack_shelf(boxes, W, init_order, 0)
    if best_places is None or not valid(best_places, boxes, W):
        best_places = row_pack(boxes, W)
    else:
        pp = post_process(best_places, boxes, W)
        if valid(pp, boxes, W):
            if metrics(pp, boxes) <= metrics(best_places, boxes):
                best_places = pp
    best_L, best_S = metrics(best_places, boxes)
    if best_L < lb:
        lb = best_L
    best_order = init_order[:]
    best_mode = 2
    best_rot = 0
    pool = [(best_L, best_S, best_order[:])]
    mode_hits = [2, 2, 6, 5, 4, 5, 3, 3]

    def consider(places, order, mode, rot):
        nonlocal best_L, best_S, best_places, best_order, best_mode, best_rot, lb
        if not places or len(places) != n:
            return False
        if any(p is None for p in places):
            return False
        try:
            L, S = metrics(places, boxes)
        except Exception:
            return False
        if L > best_L + max_side:
            return False
        if not valid(places, boxes, W):
            return False
        use = places
        if time.perf_counter() < hard_deadline:
            try:
                pp = post_process(places, boxes, W)
            except Exception:
                pp = None
            if pp and valid(pp, boxes, W):
                Lp, Sp = metrics(pp, boxes)
                if (Lp, Sp) <= (L, S):
                    use, L, S = pp, Lp, Sp
        if (L, S) < (best_L, best_S):
            best_L, best_S = L, S
            best_places = use
            best_order = order[:]
            best_mode = mode
            best_rot = rot
            if best_L < lb:
                lb = best_L
            pool.append((L, S, order[:]))
            pool.sort()
            del pool[8:]
            if mode_hits[mode] < 40:
                mode_hits[mode] += 4
            return True
        if L <= best_L and len(pool) < 6:
            pool.append((L, S, order[:]))
        return False

    def try_pack(fn):
        try:
            return fn()
        except Exception:
            return None

    orders = build_orders(boxes, W, areas, maxds, minds)

    for order in orders:
        if time.perf_counter() >= search_deadline:
            break
        shelf_p = pack_shelf(boxes, W, order, 0)
        consider(shelf_p, order, 0, 0)

    for order in orders:
        if time.perf_counter() >= search_deadline:
            break
        for mode in (2, 5, 3, 0):
            if time.perf_counter() >= search_deadline:
                break
            places = try_pack(
                lambda order=order, mode=mode: pack_skyline(
                    boxes, W, order, mode, 0, None, False, search_deadline, areas, 1, hole_cap[0]
                )
            )
            consider(places, order, mode, 0)

    for order in orders:
        if time.perf_counter() >= search_deadline:
            break
        tgt = best_L
        for mode in (2, 5, 3, 4, 0, 6):
            if time.perf_counter() >= search_deadline:
                break
            places = try_pack(
                lambda order=order, mode=mode, tgt=tgt: pack_skyline(
                    boxes, W, order, mode, 0, tgt, True, search_deadline, areas, 1, hole_cap[0]
                )
            )
            consider(places, order, mode, 0)

    for rot in (1, 2):
        if time.perf_counter() >= search_deadline:
            break
        places = try_pack(
            lambda rot=rot: pack_skyline(
                boxes,
                W,
                best_order,
                2,
                rot,
                best_L,
                True,
                search_deadline,
                areas,
                1,
                hole_cap[0],
            )
        )
        consider(places, best_order, 2, rot)

    for order in orders[:5]:
        if time.perf_counter() >= search_deadline:
            break
        for heur in (1, 0, 2):
            if time.perf_counter() >= search_deadline:
                break
            places = try_pack(
                lambda order=order, heur=heur: pack_maxrects(
                    boxes, W, best_L, order, heur, search_deadline
                )
            )
            consider(places, order, 0 if heur == 0 else 2, 0)
            if best_L - 1 >= lb:
                places = try_pack(
                    lambda order=order, heur=heur: pack_maxrects(
                        boxes, W, best_L - 1, order, heur, search_deadline
                    )
                )
                consider(places, order, 0 if heur == 0 else 2, 0)

    since = 0
    iters = 0
    while time.perf_counter() < search_deadline and iters < 100000:
        iters += 1
        if iters % 40 == 0:
            for mi in range(N_MODES):
                if mode_hits[mi] > 1:
                    mode_hits[mi] -= 1
        roll = rng.random()
        if roll < 0.52:
            base = best_order
            if len(pool) > 1 and rng.random() < 0.35:
                base = pool[rng.randrange(len(pool))][2]
            k = 1 + min(7, since // 7)
            order = mutate(base, rng, k)
        elif roll < 0.72:
            order = random_biased_order(areas, maxds, rng)
        elif roll < 0.86 and len(pool) >= 2:
            a = pool[rng.randrange(len(pool))][2]
            b = pool[rng.randrange(len(pool))][2]
            order = crossover(a, b, rng)
        else:
            order = ruin_top(best_order, best_places, boxes, rng)

        if best_L <= lb:
            mode = rng.choice((5, 5, 0, 7, 2, 1, 3))
        else:
            mode = weighted_choice(mode_hits, rng)
        if rng.random() < 0.72:
            rot = 0
        else:
            rot = rng.choice((1, 2, 3, 4))

        if best_L <= lb:
            tgt = best_L
        else:
            r2 = rng.random()
            if r2 < 0.42:
                tgt = best_L - 1
            elif r2 < 0.68:
                span = best_L - lb
                tgt = lb + (rng.randrange(span) if span > 0 else 0)
            else:
                tgt = best_L
        if tgt < lb:
            tgt = lb
        if tgt < 1:
            tgt = 1

        dec = rng.random()
        improved = False
        t_pack = time.perf_counter()
        if best_L <= lb and dec < 0.28:
            places = try_pack(
                lambda: pack_maxrects(boxes, W, tgt, order, 0, search_deadline)
            )
            improved = consider(places, order, 0, 0)
        elif dec < 0.46:
            window = 1
            if n <= 50:
                window = 4
            elif n <= 120:
                window = 3
            else:
                window = 2
            places = try_pack(
                lambda: pack_skyline(
                    boxes,
                    W,
                    order,
                    mode,
                    rot,
                    tgt,
                    True,
                    search_deadline,
                    areas,
                    window,
                    hole_cap[0],
                )
            )
            improved = consider(places, order, mode, rot)
        elif dec < 0.64:
            places = try_pack(
                lambda: pack_skyline(
                    boxes,
                    W,
                    order,
                    mode,
                    rot,
                    tgt,
                    False,
                    search_deadline,
                    areas,
                    1,
                    hole_cap[0],
                )
            )
            if places is not None:
                improved = consider(places, order, mode, rot) or improved
                try:
                    Lf, _Sf = metrics(places, boxes)
                except Exception:
                    Lf = 10 ** 9
                if Lf <= tgt and time.perf_counter() < search_deadline:
                    places2 = try_pack(
                        lambda: pack_skyline(
                            boxes,
                            W,
                            order,
                            mode,
                            rot,
                            tgt,
                            True,
                            search_deadline,
                            areas,
                            1,
                            hole_cap[0],
                        )
                    )
                    if places2 is not None:
                        improved = consider(places2, order, mode, rot) or improved
        elif dec < 0.82:
            heur = 1 if rng.random() < 0.65 else 2
            places = try_pack(
                lambda: pack_maxrects(boxes, W, tgt, order, heur, search_deadline)
            )
            improved = consider(places, order, 2, 0)
        else:
            places = try_pack(
                lambda: pack_skyline(
                    boxes,
                    W,
                    order,
                    mode,
                    rot,
                    tgt,
                    True,
                    search_deadline,
                    areas,
                    1,
                    hole_cap[0],
                )
            )
            improved = consider(places, order, mode, rot)

        dt = time.perf_counter() - t_pack
        if dt > 0.22 and hole_cap[0] > 50:
            hole_cap[0] = hole_cap[0] * 2 // 3

        if improved:
            since = 0
            if time.perf_counter() < search_deadline - 0.15:
                sub = time.perf_counter() + 0.22
                if sub > search_deadline:
                    sub = search_deadline
                try:
                    new_p = polish(best_places, boxes, W, sub, rng, limit_items=8)
                except Exception:
                    new_p = None
                if new_p and valid(new_p, boxes, W):
                    Lp, Sp = metrics(new_p, boxes)
                    if (Lp, Sp) < (best_L, best_S):
                        best_L, best_S = Lp, Sp
                        best_places = new_p
                        if best_L < lb:
                            lb = best_L
        else:
            since += 1

        if best_L <= lb and since >= 30 and time.perf_counter() < search_deadline - 0.4:
            sub = time.perf_counter() + 0.35
            if sub > search_deadline:
                sub = search_deadline
            try:
                new_p = polish(best_places, boxes, W, sub, rng, limit_items=16)
            except Exception:
                new_p = None
            if new_p and valid(new_p, boxes, W):
                Lp, Sp = metrics(new_p, boxes)
                if (Lp, Sp) < (best_L, best_S):
                    best_L, best_S = Lp, Sp
                    best_places = new_p
                    since = 0
                else:
                    since = 10

    if time.perf_counter() < hard_deadline:
        try:
            new_p = polish(best_places, boxes, W, hard_deadline, rng, limit_items=None)
        except Exception:
            new_p = None
        if new_p and valid(new_p, boxes, W):
            Lp, Sp = metrics(new_p, boxes)
            if (Lp, Sp) <= (best_L, best_S):
                best_places = new_p
                best_L, best_S = Lp, Sp

    if not valid(best_places, boxes, W):
        best_places = row_pack(boxes, W)
    return best_places


def format_submission(places, boxes, W):
    if not valid(places, boxes, W):
        places = row_pack(boxes, W)
    lines = []
    ok = True
    if len(places) != len(boxes):
        ok = False
    else:
        for i, (x, y, rot) in enumerate(places):
            line = "PLACE %d %d %d" % (i, int(x), int(y), int(rot))
            if PLACE_RE.match(line) is None:
                ok = False
                break
            lines.append(line)
    if not ok:
        places = row_pack(boxes, W)
        lines = []
        y = 0
        for i, (w, h) in enumerate(boxes):
            lines.append("PLACE %d 0 %d 0" % (i, y))
            y += h
    body = "\n".join(lines) + "\nEND\n"
    return body


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)
    try:
        name_bytes = name.encode("ascii") + b"\n"
    except UnicodeEncodeError:
        sys.exit(1)
    sock = None
    last_err = None
    for host in ("127.0.0.1", "localhost"):
        try:
            sock = socket.create_connection((host, 7474), 8)
            break
        except OSError as e:
            last_err = e
            sock = None
    if sock is None:
        sys.exit(1)
    sock.settimeout(None)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    sock.sendall(name_bytes)
    reader = LineReader(sock)
    try:
        while True:
            line = reader.readline()
            if not line or line == "TOURNAMENT_END":
                break
            parts = line.split()
            if not parts:
                break
            if parts[0] != "ROUND":
                if parts[0] == "TOURNAMENT_END":
                    break
                continue
            if len(parts) < 4:
                break
            rnd = int(parts[1])
            W = int(parts[2])
            N = int(parts[3])
            boxes = [None] * N
            bad = False
            for _ in range(N):
                bl = reader.readline()
                if not bl:
                    bad = True
                    break
                bp = bl.split()
                if len(bp) < 4:
                    bad = True
                    break
                bi = int(bp[1])
                if bi < 0 or bi >= N:
                    bad = True
                    break
                boxes[bi] = (int(bp[2]), int(bp[3]))
            if bad or any(b is None for b in boxes):
                break
            t0 = time.perf_counter()
            gc.disable()
            try:
                try:
                    places = solve(boxes, W, t0, rnd)
                except Exception:
                    places = row_pack(boxes, W)
            finally:
                gc.enable()
            try:
                payload = format_submission(places, boxes, W).encode("ascii")
            except Exception:
                payload = format_submission(row_pack(boxes, W), boxes, W).encode("ascii")
            sock.sendall(payload)
            r1 = reader.readline()
            r2 = reader.readline()
            if r1 == "" or r2 == "":
                break
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
