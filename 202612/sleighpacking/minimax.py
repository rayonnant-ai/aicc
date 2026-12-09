# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
# bot author: Claude Sonnet 4.5
import os
import sys
import socket
import time
import random

BIG = 1 << 60
TIME_BUDGET = 22.0


# ---------------------------------------------------------------- heuristics

def eval_best(W, xs, ws, hs, w0, h0, a, b, c, d, rp, pr):
    """Best (x, y, rot) for a box on the given skyline, minimising a weighted key."""
    bestkey = BIG
    bx = 0
    by = 0
    br = 0
    bwid = 1
    bhei = 1
    for r in (0, 1):
        if pr != -1 and pr != r:
            continue
        if r == 0:
            w = w0
            h = h0
        else:
            w = h0
            h = w0
        if w > W:
            continue
        pen = rp if r else 0
        n = len(xs)
        limit = W - w
        for i in range(n):
            x = xs[i]
            if x > limit:
                break
            if (hs[i] + h) * a + pen >= bestkey:
                continue
            y = hs[i]
            rem = w
            j = i
            s = 0
            while rem > 0:
                hh = hs[j]
                if hh > y:
                    y = hh
                if (y + h) * a + pen >= bestkey:
                    break
                wj = ws[j]
                if wj >= rem:
                    s += hh * rem
                    rem = 0
                else:
                    s += hh * wj
                    rem -= wj
                j += 1
            else:
                key = (y + h) * a + (y * w - s) * b + y * c + x * d + pen
                if key < bestkey:
                    bestkey = key
                    bx = x
                    by = y
                    br = r
                    bwid = w
                    bhei = h
    return bestkey, bx, by, br, bwid, bhei


def sky_update(xs, ws, hs, bx, bw_, nh):
    bx2 = bx + bw_
    ox = []
    ow = []
    oh = []
    n = len(xs)
    done = False
    for i in range(n):
        sx = xs[i]
        sw = ws[i]
        sh = hs[i]
        ex = sx + sw
        if ex <= bx or sx >= bx2:
            if (not done) and sx >= bx2:
                ox.append(bx)
                ow.append(bw_)
                oh.append(nh)
                done = True
            ox.append(sx)
            ow.append(sw)
            oh.append(sh)
        else:
            if sx < bx:
                ox.append(sx)
                ow.append(bx - sx)
                oh.append(sh)
                ox.append(bx)
                ow.append(bw_)
                oh.append(nh)
                done = True
            elif not done:
                ox.append(bx)
                ow.append(bw_)
                oh.append(nh)
                done = True
            if ex > bx2:
                ox.append(bx2)
                ow.append(ex - bx2)
                oh.append(sh)
    if not done:
        ox.append(bx)
        ow.append(bw_)
        oh.append(nh)
    mx = [ox[0]]
    mw = [ow[0]]
    mh = [oh[0]]
    m = len(ox)
    k = 1
    while k < m:
        if oh[k] == mh[-1]:
            mw[-1] += ow[k]
        else:
            mx.append(ox[k])
            mw.append(ow[k])
            mh.append(oh[k])
        k += 1
    return mx, mw, mh


def pack_fixed(W, bw, bh, order, a, b, c, d, rp, rotpref):
    xs = [0]
    ws = [W]
    hs = [0]
    res = []
    for idx in order:
        k, bx, by, br, bwid, bhei = eval_best(W, xs, ws, hs, bw[idx], bh[idx],
                                              a, b, c, d, rp, rotpref[idx])
        res.append((idx, bx, by, br))
        xs, ws, hs = sky_update(xs, ws, hs, bx, bwid, by + bhei)
    return res


def pack_dyn(W, bw, bh, rng, a, b, c, d, rp, K):
    n = len(bw)
    rem = list(range(n))
    xs = [0]
    ws = [W]
    hs = [0]
    res = []
    while rem:
        if len(rem) <= K:
            cands = rem
        else:
            cands = rng.sample(rem, K)
        bestk = None
        bi = 0
        bx = 0
        by = 0
        br = 0
        bwid = 1
        bhei = 1
        for idx in cands:
            k, x, y, r, w, h = eval_best(W, xs, ws, hs, bw[idx], bh[idx],
                                         a, b, c, d, rp, -1)
            if bestk is None or k < bestk:
                bestk = k
                bi = idx
                bx = x
                by = y
                br = r
                bwid = w
                bhei = h
        res.append((bi, bx, by, br))
        xs, ws, hs = sky_update(xs, ws, hs, bx, bwid, by + bhei)
        rem.remove(bi)
    return res


def shelf_pack(W, bw, bh):
    n = len(bw)
    order = sorted(range(n), key=lambda i: -max(bw[i], bh[i]))
    res = []
    x = 0
    y = 0
    rowh = 0
    for i in order:
        w = bw[i]
        h = bh[i]
        r = 0
        if w > W:
            w, h = h, w
            r = 1
        if x + w > W:
            y += rowh
            x = 0
            rowh = 0
        res.append((i, x, y, r))
        x += w
        if h > rowh:
            rowh = h
    return res


def score(pl, bw, bh):
    L = 0
    S = 0
    for (i, x, y, r) in pl:
        t = y + (bh[i] if r == 0 else bw[i])
        S += t
        if t > L:
            L = t
    return L, S


def validate(W, bw, bh, pl):
    n = len(bw)
    if len(pl) != n:
        return False
    seen = set()
    rects = []
    for (i, x, y, r) in pl:
        if i < 0 or i >= n or i in seen:
            return False
        if r != 0 and r != 1:
            return False
        seen.add(i)
        if r == 0:
            w = bw[i]
            h = bh[i]
        else:
            w = bh[i]
            h = bw[i]
        if x < 0 or y < 0 or x + w > W:
            return False
        rects.append((x, y, x + w, y + h))
    rects.sort()
    m = len(rects)
    for p in range(m):
        ax0, ay0, ax1, ay1 = rects[p]
        for q in range(p + 1, m):
            bx0, by0, bx1, by1 = rects[q]
            if bx0 >= ax1:
                break
            if ay0 < by1 and by0 < ay1:
                return False
    return True


def compact(W, bw, bh, pl, deadline, rng, randomize, allow_rot):
    """Gravity pass: repeatedly lower boxes (optionally rotating) without overlap."""
    n = len(bw)
    X = [0] * n
    Y = [0] * n
    WW = [0] * n
    HH = [0] * n
    R = [0] * n
    for (i, x, y, r) in pl:
        X[i] = x
        Y[i] = y
        R[i] = r
        if r == 0:
            WW[i] = bw[i]
            HH[i] = bh[i]
        else:
            WW[i] = bh[i]
            HH[i] = bw[i]
    ysorted = sorted(range(n), key=lambda i: Y[i])
    for _pass in range(40):
        if time.monotonic() > deadline:
            break
        if randomize:
            order = list(range(n))
            rng.shuffle(order)
        else:
            order = sorted(range(n), key=lambda i: -(Y[i] + HH[i]))
        changed = False
        for i in order:
            if Y[i] <= 0:
                continue
            if time.monotonic() > deadline:
                break
            top = Y[i] + HH[i]
            others = [j for j in ysorted if j != i and Y[j] < top]
            besttop = top
            bx = X[i]
            by = Y[i]
            br = R[i]
            rots = (0, 1) if allow_rot else (R[i],)
            for rot in rots:
                if rot == 0:
                    ww = bw[i]
                    hh = bh[i]
                else:
                    ww = bh[i]
                    hh = bw[i]
                if ww > W:
                    continue
                lim = besttop - hh
                if lim <= 0:
                    continue
                maxx = W - ww
                for cx in range(maxx + 1):
                    yy = 0
                    cx2 = cx + ww
                    for j in others:
                        yj = Y[j]
                        if yj >= yy + hh:
                            break
                        xj = X[j]
                        if xj < cx2 and xj + WW[j] > cx:
                            y2 = yj + HH[j]
                            if y2 > yy:
                                yy = y2
                                if yy >= lim:
                                    break
                    if yy < lim:
                        besttop = yy + hh
                        bx = cx
                        by = yy
                        br = rot
                        lim = besttop - hh
                        if lim <= 0:
                            break
            if besttop < top:
                X[i] = bx
                Y[i] = by
                R[i] = br
                if br == 0:
                    WW[i] = bw[i]
                    HH[i] = bh[i]
                else:
                    WW[i] = bh[i]
                    HH[i] = bw[i]
                changed = True
                ysorted = sorted(range(n), key=lambda k: Y[k])
        if not changed:
            break
    return [(i, X[i], Y[i], R[i]) for i in range(n)]


def sample_params(rng):
    m = rng.random()
    if m < 0.30:
        a = 1000
        b = rng.choice((0, 1, 2, 4, 8, 16))
        c = rng.choice((0, 0, 1))
        d = rng.choice((0, 1))
        rp = rng.choice((0, 0, 0, 60, 200))
    elif m < 0.55:
        a = rng.choice((1, 2, 3, 5))
        b = rng.choice((30, 60, 120, 300))
        c = 0
        d = rng.choice((0, 1))
        rp = rng.choice((0, 0, 40))
    elif m < 0.82:
        a = rng.choice((10, 20, 50, 100, 200))
        b = rng.choice((1, 2, 4, 8, 16))
        c = rng.choice((0, 1))
        d = rng.choice((0, 1))
        rp = rng.choice((0, 0, 80))
    else:
        a = 1000
        b = rng.choice((0, 2, 6))
        c = rng.choice((0, 2, 5))
        d = rng.choice((0, 2))
        rp = rng.choice((0, 150, 400))
    return a, b, c, d, rp


def gen_rotpref(rng, n, bw, bh):
    m = rng.randrange(4)
    if m == 0 or m == 3:
        return [-1] * n
    if m == 1:
        return [0 if bw[i] >= bh[i] else 1 for i in range(n)]
    return [1 if bw[i] >= bh[i] else 0 for i in range(n)]


def gen_order(rng, n, bw, bh):
    m = rng.randrange(10)
    if m == 0:
        order = list(range(n))
        rng.shuffle(order)
        return order
    keys = []
    for i in range(n):
        w = bw[i]
        h = bh[i]
        if m == 1:
            k = float(w * h)
        elif m == 2:
            k = float(max(w, h))
        elif m == 3:
            k = float(h)
        elif m == 4:
            k = float(w)
        elif m == 5:
            k = float(w + h)
        elif m == 6:
            k = float(min(w, h))
        elif m == 7:
            k = float(w * 1000) / float(h)
        elif m == 8:
            k = float(w * h) ** 0.5
        else:
            k = float(max(w, h)) + 0.5 * float(min(w, h))
        keys.append(k)
    jitter = rng.choice((0.0, 0.05, 0.15, 0.4))
    if jitter > 0.0:
        keys = [k * (1.0 + jitter * (rng.random() * 2.0 - 1.0)) for k in keys]
    order = sorted(range(n), key=lambda i: -keys[i])
    if rng.random() < 0.2:
        order.reverse()
    return order


def mutate_order(order, rng):
    o = list(order)
    n = len(o)
    if n < 2:
        return o
    m = rng.randrange(3)
    if m == 0:
        i = rng.randrange(n)
        j = rng.randrange(n)
        o[i], o[j] = o[j], o[i]
    elif m == 1:
        i = rng.randrange(n)
        v = o.pop(i)
        j = rng.randrange(n)
        o.insert(j, v)
    else:
        i = rng.randrange(n)
        j = min(n, i + 1 + rng.randrange(5))
        o[i:j] = o[i:j][::-1]
    return o


def pool_add(pool, L, S, pl):
    pool.append((L, S, pl))
    pool.sort(key=lambda t: (t[0], t[1]))
    if len(pool) > 3:
        del pool[3:]


def solve(W, boxes, deadline):
    n = len(boxes)
    bw = [b[0] for b in boxes]
    bh = [b[1] for b in boxes]
    area = 0
    maxmin = 0
    for i in range(n):
        area += bw[i] * bh[i]
        m = bw[i] if bw[i] < bh[i] else bh[i]
        if m > maxmin:
            maxmin = m
    lb = (area + W - 1) // W
    if maxmin > lb:
        lb = maxmin

    rng = random.Random(1000003 * n + 7919 * W + area)
    t_start = time.monotonic()
    budget = deadline - t_start
    if budget < 0.5:
        budget = 0.5
    search_deadline = t_start + budget * 0.60

    pool = []
    best_order = None
    best_params = None
    best_rotpref = None
    best_key = None

    while True:
        if time.monotonic() >= search_deadline:
            break
        if best_order is not None and rng.random() < 0.30:
            order = mutate_order(best_order, rng)
            if rng.random() < 0.7:
                a, b, c, d, rp = best_params
            else:
                a, b, c, d, rp = sample_params(rng)
            rotpref = best_rotpref
            pl = pack_fixed(W, bw, bh, order, a, b, c, d, rp, rotpref)
            L, S = score(pl, bw, bh)
            if best_key is None or (L, S) < best_key:
                best_key = (L, S)
                best_order = order
                best_params = (a, b, c, d, rp)
            pool_add(pool, L, S, pl)
        elif rng.random() < 0.62:
            order = gen_order(rng, n, bw, bh)
            rotpref = gen_rotpref(rng, n, bw, bh)
            a, b, c, d, rp = sample_params(rng)
            pl = pack_fixed(W, bw, bh, order, a, b, c, d, rp, rotpref)
            L, S = score(pl, bw, bh)
            if best_key is None or (L, S) < best_key:
                best_key = (L, S)
                best_order = order
                best_params = (a, b, c, d, rp)
                best_rotpref = rotpref
            pool_add(pool, L, S, pl)
        else:
            a, b, c, d, rp = sample_params(rng)
            if n <= 40:
                K = n
            else:
                K = rng.choice((10, 16, 24, 40))
            pl = pack_dyn(W, bw, bh, rng, a, b, c, d, rp, K)
            L, S = score(pl, bw, bh)
            pool_add(pool, L, S, pl)
        if best_key is not None and best_key[0] <= lb:
            break

    if not pool:
        pool.append(score(shelf_pack(W, bw, bh), bw, bh) + (shelf_pack(W, bw, bh),))

    cands = list(pool)
    best = None
    remaining = deadline - time.monotonic()
    if remaining < 0.05:
        remaining = 0.05
    for k, (L, S, pl) in enumerate(cands):
        left = deadline - time.monotonic()
        if left <= 0.02:
            if best is None or (L, S) < best[:2]:
                best = (L, S, pl)
            continue
        share = left / float(len(cands) - k + 0.6)
        dl = time.monotonic() + share
        if dl > deadline:
            dl = deadline
        try:
            pl2 = compact(W, bw, bh, pl, dl, rng, False, True)
        except Exception:
            pl2 = pl
        if not validate(W, bw, bh, pl2):
            pl2 = pl
        L2, S2 = score(pl2, bw, bh)
        if best is None or (L2, S2) < best[:2]:
            best = (L2, S2, pl2)

    guard = 0
    while time.monotonic() < deadline - 0.15 and guard < 200:
        guard += 1
        try:
            pl3 = compact(W, bw, bh, best[2], deadline, rng, True, True)
        except Exception:
            break
        if not validate(W, bw, bh, pl3):
            break
        L3, S3 = score(pl3, bw, bh)
        if (L3, S3) <= (best[0], best[1]):
            best = (L3, S3, pl3)
        else:
            break

    pl = best[2]
    if not validate(W, bw, bh, pl):
        pl = shelf_pack(W, bw, bh)
    return pl


# ---------------------------------------------------------------- protocol

def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474), 10)
    except OSError:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    sock.sendall((name + '\n').encode('ascii'))
    f = sock.makefile('rb')
    while True:
        raw = f.readline()
        if not raw:
            break
        line = raw.decode('ascii', 'replace')
        if line.endswith('\n'):
            line = line[:-1]
        if line.endswith('\r'):
            line = line[:-1]
        if line.startswith('ROUND'):
            parts = line.split()
            try:
                W = int(parts[2])
                N = int(parts[3])
            except (IndexError, ValueError):
                continue
            boxes = []
            ok = True
            for _ in range(N):
                braw = f.readline()
                if not braw:
                    ok = False
                    break
                bp = braw.decode('ascii', 'replace').split()
                try:
                    boxes.append((int(bp[2]), int(bp[3])))
                except (IndexError, ValueError):
                    ok = False
                    break
            if not ok:
                break
            t0 = time.monotonic()
            try:
                pl = solve(W, boxes, t0 + TIME_BUDGET)
            except Exception:
                pl = shelf_pack(W, [b[0] for b in boxes], [b[1] for b in boxes])
            out = []
            for (i, x, y, r) in pl:
                out.append('PLACE %d %d %d %d\n' % (i, x, y, r))
            out.append('END\n')
            try:
                sock.sendall(''.join(out).encode('ascii'))
            except OSError:
                break
            for _ in range(2):
                rraw = f.readline()
                if not rraw:
                    return
        elif line.startswith('TOURNAMENT_END'):
            break
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
