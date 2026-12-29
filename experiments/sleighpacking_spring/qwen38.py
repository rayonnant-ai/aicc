# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: OpenAI GPT-5.4
import os
import sys
import socket
import time
import bisect


def pack_exact(W, ws, hs, order, mode=0, fixed_rots=None, deadline=None,
               abort_L=None, seg_masks=None):
    N = len(ws)
    bed_mask = (1 << W) - 1
    if seg_masks is None:
        seg_masks = [(1 << w) - 1 for w in range(W + 1)]

    rows = []
    cand = [0]
    cand_set = {0}

    placements = [None] * N
    tops = [0] * N
    ys = [0] * N
    rots = [0] * N

    current_L = 0
    S = 0

    time_mon = time.monotonic if deadline is not None else None
    insort = bisect.insort
    ws_l = ws
    hs_l = hs
    seg_l = seg_masks

    def find_pos(ww, hh, curL, rows=rows, cand=cand, bed_mask=bed_mask, W=W):
        for y in cand:
            if y > curL:
                break

            stop = y + hh
            if stop > curL:
                stop = curL

            m = 0
            for r in range(y, stop):
                m |= rows[r]
                if m == bed_mask:
                    break

            free = bed_mask & ~m
            if not free:
                continue

            if ww == W:
                if free == bed_mask:
                    return y, 0
                continue

            if free == bed_mask:
                return y, 0

            if free.bit_count() < ww:
                continue

            if ww == 1:
                return y, (free & -free).bit_length() - 1

            avail = free
            need = ww - 1
            while need:
                avail &= avail >> 1
                if not avail:
                    break
                need -= 1

            if avail:
                x = (avail & -avail).bit_length() - 1
                if x + ww <= W:
                    return y, x

        return curL, 0

    for cnt, i in enumerate(order):
        if deadline is not None and (cnt & 15) == 0 and time_mon() > deadline:
            return None

        w0 = ws_l[i]
        h0 = hs_l[i]

        if fixed_rots is not None:
            rot = fixed_rots[i]
            if rot == 0:
                orients = ((w0, h0, 0),)
            else:
                orients = ((h0, w0, 1),)
        elif mode == 3:  # landscape: width >= height
            if w0 >= h0:
                orients = ((w0, h0, 0),)
            else:
                orients = ((h0, w0, 1),)
        elif mode == 4:  # portrait: height >= width
            if h0 >= w0:
                orients = ((w0, h0, 0),)
            else:
                orients = ((h0, w0, 1),)
        elif mode == 5:  # original only
            orients = ((w0, h0, 0),)
        elif mode == 6:  # rotated only
            orients = ((h0, w0, 1),)
        else:            # dynamic
            orients = ((w0, h0, 0), (h0, w0, 1))

        best_score = None
        best_choice = None

        for ww, hh, rot in orients:
            if ww > W:
                continue

            y, x = find_pos(ww, hh, current_L)
            top = y + hh

            if mode == 1:
                score = (top, y, x, -ww)
            elif mode == 2:
                score = (top, y, x, ww)
            elif mode == 7:
                score = (y, top, x)
            else:
                score = (top, y, x)

            if best_score is None or score < best_score:
                best_score = score
                best_choice = (y, x, rot, ww, hh, top)

        if best_choice is None:
            # Should never be needed for valid inputs, but keep a safe fallback.
            if w0 <= W:
                ww, hh, rot = w0, h0, 0
            else:
                ww, hh, rot = h0, w0, 1
            best_choice = (current_L, 0, rot, ww, hh, current_L + hh)

        y, x, rot, ww, hh, top = best_choice

        if top > current_L:
            if abort_L is not None and top > abort_L:
                return None
            rows.extend([0] * (top - current_L))
            current_L = top

        seg = seg_l[ww] << x
        end = y + hh
        for r in range(y, end):
            rows[r] |= seg

        placements[i] = (i, x, y, rot)
        tops[i] = top
        ys[i] = y
        rots[i] = rot
        S += top

        if top not in cand_set:
            cand_set.add(top)
            insort(cand, top)

    return ([p for p in placements], current_L, S, tops, ys, rots, order)


def pack_fallback(W, ws, hs):
    # Conservative heightmap greedy. Always valid, used as a fast safety net.
    N = len(ws)
    heights = [0] * W
    placements = [None] * N
    tops = [0] * N
    ys = [0] * N
    rots = [0] * N
    S = 0
    L = 0
    order = list(range(N))

    for i in order:
        w0 = ws[i]
        h0 = hs[i]
        best = None

        for rot, ww, hh in ((0, w0, h0), (1, h0, w0)):
            if ww <= 0 or ww > W:
                continue
            for x in range(W - ww + 1):
                y = 0
                for xx in range(x, x + ww):
                    v = heights[xx]
                    if v > y:
                        y = v
                top = y + hh
                score = (top, y, x)
                if best is None or score < best[0]:
                    best = (score, x, y, rot, ww, hh)

        if best is None:
            x = 0
            y = L
            if w0 <= W:
                rot, ww, hh = 0, w0, h0
            else:
                rot, ww, hh = 1, h0, w0
            top = y + hh
        else:
            score, x, y, rot, ww, hh = best
            top = y + hh

        for xx in range(x, x + ww):
            heights[xx] = top

        placements[i] = (i, x, y, rot)
        tops[i] = top
        ys[i] = y
        rots[i] = rot
        S += top
        if top > L:
            L = top

    return ([p for p in placements], L, S, tops, ys, rots, order)


def emergency_from_boxes(boxes, W):
    # Very simple vertical stack; guaranteed valid under the stated bounds.
    y = 0
    res = []
    for idx, w, h in boxes:
        if w <= W:
            res.append((idx, 0, y, 0))
            y += h
        else:
            res.append((idx, 0, y, 1))
            y += w
    return res


def sanitize_placements(placements, boxes, W):
    N = len(boxes)
    if placements is None or len(placements) != N:
        return None

    dims = {}
    for idx, w, h in boxes:
        dims[idx] = (w, h)

    seen = [False] * N
    out = []

    for p in placements:
        try:
            i, x, y, rot = p
        except Exception:
            return None

        if i < 0 or i >= N or seen[i]:
            return None
        if x < 0 or y < 0 or rot not in (0, 1):
            return None

        w, h = dims.get(i, (1, 1))
        if rot == 0:
            ww = w
        else:
            ww = h

        if x + ww > W:
            return None

        seen[i] = True
        out.append((i, x, y, rot))

    if not all(seen):
        return None

    return out


def solve(W, boxes, deadline):
    N = len(boxes)
    ws = [0] * N
    hs = [0] * N

    for idx, w, h in boxes:
        if 0 <= idx < N:
            ws[idx] = w
            hs[idx] = h

    # Defensive fill for impossible malformed input.
    for i in range(N):
        if ws[i] == 0:
            ws[i] = 1
            hs[i] = 1

    ids = list(range(N))
    area = [ws[i] * hs[i] for i in ids]
    long = [ws[i] if ws[i] >= hs[i] else hs[i] for i in ids]
    short = [ws[i] if ws[i] < hs[i] else hs[i] for i in ids]

    seg_masks = [(1 << w) - 1 for w in range(W + 1)]

    best = None
    last_dur = 0.2

    def consider(res):
        nonlocal best
        if res is None:
            return
        pl, L, S, tops, ys, rots, order_used = res
        if best is None or L < best['L'] or (L == best['L'] and S < best['S']):
            best = {
                'L': L,
                'S': S,
                'placements': pl,
                'tops': tops,
                'ys': ys,
                'rots': rots,
                'order': order_used,
            }

    def try_pack(order, mode=0, fixed_rots=None, check=True):
        nonlocal last_dur
        now = time.monotonic()
        if check and now + max(last_dur, 0.05) > deadline - 0.5:
            return False

        abort_L = best['L'] if best is not None else None
        t0 = now
        res = pack_exact(
            W, ws, hs, order,
            mode=mode,
            fixed_rots=fixed_rots,
            deadline=deadline - 0.3,
            abort_L=abort_L,
            seg_masks=seg_masks,
        )
        dur = time.monotonic() - t0
        if dur > 0.0001:
            last_dur = dur

        if res is not None:
            consider(res)
            return True
        return False

    # Fast valid baseline.
    try:
        consider(pack_fallback(W, ws, hs))
    except Exception:
        pass

    def sorted_by(key, reverse=True):
        return sorted(ids, key=key, reverse=reverse)

    orders = {}
    orders['long_short_area'] = sorted_by(lambda i: (long[i], short[i], area[i]))
    orders['long_area_short'] = sorted_by(lambda i: (long[i], area[i], short[i]))
    orders['area_long_short'] = sorted_by(lambda i: (area[i], long[i], short[i]))
    orders['short_long_area'] = sorted_by(lambda i: (short[i], long[i], area[i]))
    orders['area_short_long'] = sorted_by(lambda i: (area[i], short[i], long[i]))
    orders['h_w_area'] = sorted_by(lambda i: (hs[i], ws[i], area[i]))
    orders['w_h_area'] = sorted_by(lambda i: (ws[i], hs[i], area[i]))
    orders['long_skinny'] = sorted_by(lambda i: (long[i], -short[i], area[i]))
    orders['aspect_long'] = sorted_by(lambda i: (long[i] * 100 // short[i], long[i], area[i]))
    orders['perim_area'] = sorted_by(lambda i: (ws[i] + hs[i], area[i]))

    base_keys = [
        'long_short_area',
        'area_long_short',
        'short_long_area',
        'area_short_long',
        'h_w_area',
        'w_h_area',
        'long_skinny',
        'aspect_long',
        'perim_area',
        'long_area_short',
    ]

    tasks = []
    for key in base_keys:
        o = orders[key]
        tasks.append((o, 0, None))   # dynamic
        tasks.append((o, 4, None))   # portrait
        tasks.append((o, 3, None))   # landscape

    for key in base_keys[:5]:
        tasks.append((orders[key], 1, None))  # dynamic, wide tie-break

    for key in base_keys[:3]:
        tasks.append((orders[key], 5, None))  # original
        tasks.append((orders[key], 6, None))  # rotated

    first_order = orders['long_short_area']
    try_pack(first_order, 0, None, check=False)

    for o, mode, fr in tasks:
        if mode == 0 and o is first_order:
            continue
        if time.monotonic() > deadline - 0.5:
            break
        try_pack(o, mode, fr)

    # Iterative reordering based on the current best packing.
    imp_rounds = 0
    while best is not None and imp_rounds < 5:
        now = time.monotonic()
        if now > deadline - max(last_dur, 0.05) - 0.5:
            break

        imp_rounds += 1
        old_L = best['L']
        old_S = best['S']

        tops = best['tops']
        ys = best['ys']
        rots = best['rots']
        base_order = best['order']
        L = best['L']

        cand_orders = []
        cand_orders.append(sorted(ids, key=lambda i: (tops[i], area[i]), reverse=True))
        cand_orders.append(sorted(ids, key=lambda i: (tops[i], long[i]), reverse=True))
        cand_orders.append(sorted(ids, key=lambda i: (ys[i], area[i]), reverse=True))
        cand_orders.append(sorted(ids, key=lambda i: (ys[i], tops[i], area[i])))

        crit = [i for i in base_order if tops[i] == L]
        rest = [i for i in base_order if tops[i] != L]
        cand_orders.append(crit + rest)
        cand_orders.append(sorted(crit, key=lambda i: area[i], reverse=True) + rest)

        for ord in cand_orders:
            if time.monotonic() > deadline - max(last_dur, 0.05) - 0.5:
                break
            try_pack(ord, 0)
            if time.monotonic() > deadline - max(last_dur, 0.05) - 0.5:
                break
            try_pack(ord, 0, fixed_rots=rots)

        if best['L'] == old_L and best['S'] == old_S:
            break

    # Try flipping orientation of important dimension groups.
    if best is not None:
        groups = {}
        for i in ids:
            key = (short[i], long[i])
            if key not in groups:
                groups[key] = []
            groups[key].append(i)

        group_list = sorted(
            groups.values(),
            key=lambda lst: sum(area[i] for i in lst),
            reverse=True,
        )

        for lst in group_list[:12]:
            if best is None:
                break
            if time.monotonic() > deadline - max(last_dur, 0.05) - 0.5:
                break

            base_order = best['order']
            base_rots = best['rots']
            new_rots = base_rots.copy()
            for i in lst:
                new_rots[i] = 1 - new_rots[i]

            try_pack(base_order, 0, fixed_rots=new_rots)
            if time.monotonic() < deadline - max(last_dur, 0.05) - 0.5:
                try_pack(orders['area_long_short'], 0, fixed_rots=new_rots)

    if best is not None:
        return best['placements']

    # Last-resort fallbacks.
    if time.monotonic() < deadline - 0.4:
        try:
            pl, _, _, _, _, _, _ = pack_fallback(W, ws, hs)
            return pl
        except Exception:
            pass

    return emergency_from_boxes(boxes, W)


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)

    sock = None
    connect_deadline = time.monotonic() + 9.0
    while time.monotonic() < connect_deadline:
        try:
            sock = socket.create_connection(('localhost', 7474), timeout=1.0)
            break
        except OSError:
            time.sleep(0.1)

    if sock is None:
        sys.exit(1)

    sock.settimeout(None)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass

    f = sock.makefile('r', encoding='ascii', newline='\n')
    sock.sendall((name + '\n').encode('ascii'))

    while True:
        line = f.readline()
        if not line:
            break

        line = line.strip()
        if not line:
            continue

        if line.startswith('ROUND'):
            parts = line.split()
            if len(parts) < 4:
                break

            try:
                round_num = int(parts[1])
                W = int(parts[2])
                N = int(parts[3])
            except ValueError:
                break

            boxes = []
            ok = True
            for _ in range(N):
                bl = f.readline()
                if not bl:
                    ok = False
                    break
                bp = bl.strip().split()
                if len(bp) >= 4 and bp[0] == 'BOX':
                    try:
                        boxes.append((int(bp[1]), int(bp[2]), int(bp[3])))
                    except ValueError:
                        ok = False
                        break
                else:
                    ok = False
                    break

            if not ok or len(boxes) != N:
                break

            start = time.monotonic()
            round_deadline = start + 27.5

            try:
                placements = solve(W, boxes, round_deadline)
            except Exception:
                placements = emergency_from_boxes(boxes, W)

            placements = sanitize_placements(placements, boxes, W)
            if placements is None:
                placements = emergency_from_boxes(boxes, W)

            out = []
            for i, x, y, rot in placements:
                out.append(f"PLACE {i} {x} {y} {rot}\n")
            out.append("END\n")

            try:
                sock.sendall(''.join(out).encode('ascii'))
            except OSError:
                break

            res1 = f.readline()
            if not res1:
                break
            res2 = f.readline()
            if not res2:
                break

        elif line == 'TOURNAMENT_END':
            break
        else:
            # Unexpected lines are ignored; the protocol should not send any.
            pass

    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
