# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude (Anthropic) — SleighPacking tournament client
import os
import sys
import socket
import time
import random
from math import exp

INF = 1 << 60


def pack(order, rot, W, dims, mode, use_waste, out, m0, M0, minarea):
    """Skyline strip packer with optional waste-rectangle recovery.
    Returns (L, S); writes (x, y, rot) per box index into out."""
    sx = [0]
    sy = [0]
    sw = [W]
    fr = []
    L = 0
    S = 0
    for idx in order:
        a, b = dims[idx]
        if rot[idx]:
            w = b
            h = a
        else:
            w = a
            h = b
        # ---- search reserved waste rectangles (holes below the skyline) ----
        hb = -1
        htop = INF
        harea = INF
        if use_waste and fr:
            for k, (fx, fy, fw, fh) in enumerate(fr):
                if fw >= w and fh >= h:
                    t = fy + h
                    if t < htop:
                        htop = t
                        harea = fw * fh
                        hb = k
                    elif t == htop:
                        ar = fw * fh
                        if ar < harea:
                            harea = ar
                            hb = k
        # ---- skyline candidate scan ----
        bi = 0
        bj = 0
        bx = 0
        by = 0
        btop = INF
        bwaste = INF
        if hb < 0 or htop > h:
            n = len(sx)
            i = 0
            while i < n:
                x = sx[i]
                xw = x + w
                if xw > W:
                    break
                y = sy[i]
                j = i
                ar = 0
                while True:
                    e = sx[j] + sw[j]
                    if e >= xw:
                        ar += sy[j] * (xw - sx[j])
                        break
                    ar += sy[j] * sw[j]
                    j += 1
                    v = sy[j]
                    if v > y:
                        y = v
                t = y + h
                if t < btop:
                    btop = t
                    bi = i
                    bj = j
                    bx = x
                    by = y
                    bwaste = y * w - ar
                elif t == btop:
                    if mode == 1:
                        wst = y * w - ar
                        if wst < bwaste:
                            bwaste = wst
                            bi = i
                            bj = j
                            bx = x
                            by = y
                    elif mode == 2:
                        bi = i
                        bj = j
                        bx = x
                        by = y
                i += 1
        if hb >= 0 and htop <= btop:
            fx, fy, fw, fh = fr[hb]
            del fr[hb]
            rw = fw - w
            rh = fh - h
            if rw >= m0 and fh >= m0 and rw * fh >= minarea and (rw if rw > fh else fh) >= M0:
                fr.append((fx + w, fy, rw, fh))
            if rh >= m0 and w >= m0 and w * rh >= minarea and (w if w > rh else rh) >= M0:
                fr.append((fx, fy + h, w, rh))
            out[idx] = (fx, fy, rot[idx])
            t = fy + h
            S += t
            if t > L:
                L = t
            continue
        x = bx
        y = by
        i = bi
        j = bj
        xw = x + w
        ny = y + h
        # ---- record newly created waste as free rectangles ----
        if use_waste and y > 0:
            nr = []
            k = i
            while k <= j:
                cx = sx[k]
                cw = sw[k]
                cy = sy[k]
                lx = cx if cx > x else x
                rx = cx + cw
                if rx > xw:
                    rx = xw
                if cy < y and rx > lx:
                    nr.append([lx, cy, rx - lx, y - cy])
                k += 1
            if nr:
                for q in range(len(nr) - 1):
                    A = nr[q]
                    B = nr[q + 1]
                    if A[1] < B[1] and A[0] + A[2] == B[0]:
                        B[0] = A[0]
                        B[2] += A[2]
                        A[3] = B[1] - A[1]
                for rx0, ry0, rw0, rh0 in nr:
                    if rw0 >= m0 and rh0 >= m0 and rw0 * rh0 >= minarea and (rw0 if rw0 > rh0 else rh0) >= M0:
                        fr.append((rx0, ry0, rw0, rh0))
                if len(fr) > 48:
                    fr.sort(key=lambda r: (r[1], -(r[2] * r[3])))
                    del fr[48:]
        # ---- update skyline ----
        yj = sy[j]
        ej = sx[j] + sw[j]
        sx[i] = x
        sy[i] = ny
        sw[i] = w
        if ej > xw:
            sx[i + 1:j + 1] = [xw]
            sy[i + 1:j + 1] = [yj]
            sw[i + 1:j + 1] = [ej - xw]
        else:
            del sx[i + 1:j + 1]
            del sy[i + 1:j + 1]
            del sw[i + 1:j + 1]
        k = i + 1
        if k < len(sx) and sy[k] == ny:
            sw[i] += sw[k]
            del sx[k]
            del sy[k]
            del sw[k]
        if i > 0 and sy[i - 1] == ny:
            sw[i - 1] += sw[i]
            del sx[i]
            del sy[i]
            del sw[i]
        out[idx] = (x, y, rot[idx])
        S += ny
        if ny > L:
            L = ny
    return L, S


def measure(pl, dims):
    L = 0
    S = 0
    for i, (x, y, r) in enumerate(pl):
        a, b = dims[i]
        t = y + (a if r else b)
        S += t
        if t > L:
            L = t
    return L, S


def compact(pl, dims, passes):
    """Gravity polish: repeatedly slide boxes down, then left. Never overlaps."""
    N = len(pl)
    xs = [0] * N
    ys = [0] * N
    ws = [0] * N
    hs = [0] * N
    for i, (x, y, r) in enumerate(pl):
        a, b = dims[i]
        if r:
            ws[i] = b
            hs[i] = a
        else:
            ws[i] = a
            hs[i] = b
        xs[i] = x
        ys[i] = y
    rng = range(N)
    for _ in range(passes + 1):
        placed = []
        for i in sorted(rng, key=ys.__getitem__):
            x = xs[i]
            x2 = x + ws[i]
            ny = 0
            for px, px2, pt in placed:
                if px < x2 and x < px2 and pt > ny:
                    ny = pt
            ys[i] = ny
            placed.append((x, x2, ny + hs[i]))
        if _ >= passes:
            break
        placed = []
        for i in sorted(rng, key=xs.__getitem__):
            y = ys[i]
            y2 = y + hs[i]
            nx = 0
            for py, py2, pr in placed:
                if py < y2 and y < py2 and pr > nx:
                    nx = pr
            xs[i] = nx
            placed.append((y, y2, nx + ws[i]))
    return [(xs[i], ys[i], pl[i][2]) for i in rng]


def fallback(dims, W):
    res = []
    y = 0
    for i, (a, b) in enumerate(dims):
        if a <= W:
            res.append((0, y, 0))
            y += b
        else:
            res.append((0, y, 1))
            y += a
    return res


def valid(pl, dims, W):
    if pl is None or len(pl) != len(dims):
        return False
    rects = []
    for i, p in enumerate(pl):
        if p is None:
            return False
        x, y, r = p
        a, b = dims[i]
        w, h = (b, a) if r else (a, b)
        if x < 0 or y < 0 or x + w > W or r not in (0, 1):
            return False
        rects.append((x, y, x + w, y + h))
    rects.sort()
    n = len(rects)
    for i in range(n):
        x1, y1, x2, y2 = rects[i]
        for j in range(i + 1, n):
            a1, b1, a2, b2 = rects[j]
            if a1 >= x2:
                break
            if b1 < y2 and y1 < b2:
                return False
    return True


def solve(W, dims, t0):
    N = len(dims)
    deadline = t0 + 26.0
    rnd = random.Random(99991 + W * 7919 + N * 104729)
    m0 = INF
    M0 = INF
    minarea = INF
    area = 0
    tall = 0
    lb = 0
    for a, b in dims:
        mn = a if a < b else b
        mx = b if a < b else a
        if mn < m0:
            m0 = mn
        if mx < M0:
            M0 = mx
        ar = a * b
        if ar < minarea:
            minarea = ar
        area += ar
        if 2 * mn > W:
            tall += mn
    lb = (area + W - 1) // W
    if m0 > lb:
        lb = m0
    if tall > lb:
        lb = tall

    out = [None] * N
    idxs = list(range(N))
    half = W * 0.5
    rotschemes = [
        [0] * N,
        [1] * N,
        [0 if dims[i][0] >= dims[i][1] else 1 for i in range(N)],
        [0 if dims[i][0] <= dims[i][1] else 1 for i in range(N)],
        [0 if abs(dims[i][0] - half) <= abs(dims[i][1] - half) else 1 for i in range(N)],
    ]
    orderss = []
    for rr in rotschemes:
        eff = [(dims[i][1], dims[i][0]) if rr[i] else dims[i] for i in range(N)]
        keys = [
            lambda i: (-eff[i][1], -eff[i][0]),
            lambda i: (-eff[i][0], -eff[i][1]),
            lambda i: -eff[i][0] * eff[i][1],
            lambda i: (-max(eff[i]), -min(eff[i])),
            lambda i: (-min(eff[i]), -max(eff[i])),
            lambda i: -(eff[i][0] + eff[i][1]),
            lambda i: -eff[i][1] * eff[i][1] * eff[i][0],
            lambda i: -eff[i][1] / eff[i][0],
        ]
        orderss.append([sorted(idxs, key=k) for k in keys])

    bestLS = (INF, INF)
    best_order = None
    best_rot = None
    best_cfg = (1, True)
    elites = []
    phase_end = min(deadline, t0 + 8.0)
    stop = False
    for (md, uw) in ((1, True), (0, True), (1, False), (2, True)):
        for ri in range(len(rotschemes)):
            rr = rotschemes[ri]
            for oo in orderss[ri]:
                L, S = pack(oo, rr, W, dims, md, uw, out, m0, M0, minarea)
                if (L, S) < bestLS:
                    bestLS = (L, S)
                    best_order = oo[:]
                    best_rot = rr[:]
                    best_cfg = (md, uw)
                    elites.append((L, S, out[:]))
                    if len(elites) > 8:
                        elites.pop(0)
                if time.monotonic() > phase_end:
                    stop = True
                    break
            if stop:
                break
        if stop:
            break

    if best_order is None:
        return fallback(dims, W)

    md, uw = best_cfg
    cur_order = best_order[:]
    cur_rot = best_rot[:]
    sc = 1.0 / (4.0 * N)
    curcost = bestLS[0] + bestLS[1] * sc
    cur_out = elites[-1][2]
    best_out = elites[-1][2]
    start = time.monotonic()
    span = deadline - start
    if span < 0.05:
        cp = compact(best_out, dims, 2)
        return cp
    T0 = max(0.4, bestLS[0] * 0.0015)
    ratio = 0.02 / T0
    since = 0
    kick = 0
    lb_time = None
    rr_rand = rnd.random
    rr_range = rnd.randrange

    while True:
        now = time.monotonic()
        if now >= deadline:
            break
        if bestLS[0] <= lb:
            if lb_time is None:
                lb_time = now
            elif now - lb_time > 5.0:
                break
        T = T0 * ratio ** ((now - start) / span)
        oo = cur_order
        rr = cur_rot
        co = False
        cr = False
        q = rr_rand()
        nm = 1 if q < 0.62 else (2 if q < 0.88 else 3 + rr_range(3))
        if kick:
            nm = kick
            kick = 0
        for _ in range(nm):
            m = rr_rand()
            if m < 0.30:
                if not co:
                    oo = oo[:]
                    co = True
                i = rr_range(N)
                j = rr_range(N)
                oo[i], oo[j] = oo[j], oo[i]
            elif m < 0.62:
                if not co:
                    oo = oo[:]
                    co = True
                i = rr_range(N)
                j = rr_range(N)
                v = oo.pop(i)
                oo.insert(j, v)
            elif m < 0.82:
                if not cr:
                    rr = rr[:]
                    cr = True
                k = rr_range(N)
                rr[k] ^= 1
            elif m < 0.97:
                if not co:
                    oo = oo[:]
                    co = True
                ob = cur_out
                p1 = rr_range(N)
                p2 = rr_range(N)
                p3 = rr_range(N)
                pick = p1
                if ob[p2][1] > ob[pick][1]:
                    pick = p2
                if ob[p3][1] > ob[pick][1]:
                    pick = p3
                p = oo.index(pick)
                j = rr_range(N)
                v = oo.pop(p)
                oo.insert(j, v)
            else:
                ob = cur_out
                oo = sorted(idxs, key=lambda i: (ob[i][1], ob[i][0]))
                co = True
        L, S = pack(oo, rr, W, dims, md, uw, out, m0, M0, minarea)
        cost = L + S * sc
        if cost <= curcost or rr_rand() < exp((curcost - cost) / T):
            cur_order = oo
            cur_rot = rr
            curcost = cost
            cur_out = out[:]
        if (L, S) < bestLS:
            bestLS = (L, S)
            best_order = oo[:]
            best_rot = rr[:]
            best_out = out[:]
            elites.append((L, S, best_out))
            if len(elites) > 8:
                elites.pop(0)
            since = 0
        else:
            since += 1
        if since >= 300:
            since = 0
            cur_order = best_order[:]
            cur_rot = best_rot[:]
            curcost = bestLS[0] + bestLS[1] * sc
            cur_out = best_out
            kick = 3 + rr_range(6)

    bestpl = None
    bestkey = (INF, INF)
    for (L, S, pl) in elites:
        if time.monotonic() > t0 + 28.0:
            if bestpl is None:
                bestpl = pl
                bestkey = (L, S)
            break
        cp = compact(pl, dims, 2)
        key = measure(cp, dims)
        if key < bestkey:
            bestkey = key
            bestpl = cp
    if bestpl is None:
        bestpl = fallback(dims, W)
    return bestpl


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    try:
        s = socket.create_connection(('localhost', 7474))
    except OSError:
        sys.exit(1)
    try:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    f = s.makefile('rb')
    try:
        s.sendall(name.encode('ascii') + b'\n')
    except OSError:
        sys.exit(1)

    while True:
        try:
            line = f.readline()
        except OSError:
            break
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        cmd = parts[0]
        if cmd == b'ROUND':
            if len(parts) < 4:
                continue
            W = int(parts[2])
            N = int(parts[3])
            dims = [None] * N
            got = 0
            bad = False
            while got < N:
                bl = f.readline()
                if not bl:
                    bad = True
                    break
                bp = bl.split()
                if len(bp) < 4 or bp[0] != b'BOX':
                    continue
                i = int(bp[1])
                if 0 <= i < N:
                    dims[i] = (int(bp[2]), int(bp[3]))
                    got += 1
            if bad:
                break
            if any(d is None for d in dims):
                for i in range(N):
                    if dims[i] is None:
                        dims[i] = (1, 2)
            t0 = time.monotonic()
            try:
                pl = solve(W, dims, t0)
            except Exception:
                pl = None
            if not valid(pl, dims, W):
                pl = fallback(dims, W)
            buf = []
            for i, (x, y, r) in enumerate(pl):
                buf.append('PLACE %d %d %d %d\n' % (i, x, y, r))
            buf.append('END\n')
            try:
                s.sendall(''.join(buf).encode('ascii'))
            except OSError:
                break
        elif cmd == b'TOURNAMENT_END':
            break
    try:
        f.close()
    except Exception:
        pass
    try:
        s.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
