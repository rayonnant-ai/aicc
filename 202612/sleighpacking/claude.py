# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import time
import math
import random
import gc


def make_decoder(W, N, bw, bh):
    md = [min(bw[i], bh[i]) for i in range(N)]
    DS = [[] for _ in range(W + 1)]
    for b in range(N):
        DS[bw[b]].append(b)
        DS[bh[b]].append(b)
    nonempty = [d for d in range(W + 1) if DS[d]]
    EMPTY = [()] * (W + 1)
    CNT = [0] * (W + 2)
    for b in range(N):
        CNT[md[b]] += 1
    CNT[W + 1] = 1
    MIND0 = min(md)
    INF = 1 << 60

    def decode(seq, ori, K, Lcap, Scap):
        rank = [0] * N
        i = 0
        for b in seq:
            rank[b] = i
            i += 1
        rk = rank.__getitem__
        ds = EMPTY[:]
        for d in nonempty:
            ds[d] = set(DS[d])
        cnt = CNT[:]
        mind = MIND0
        rem = seq[:]
        sx = [0, W]
        sy = [0]
        xs = [0] * N
        ys = [0] * N
        rs = [0] * N
        L = 0
        S = 0
        nleft = N
        while nleft:
            y = min(sy)
            i = sy.index(y)
            x = sx[i]
            g = sx[i + 1] - x
            left = sy[i - 1] if i > 0 else INF
            right = sy[i + 1] if i + 1 < len(sy) else INF
            if g < mind:
                # nothing fits: raise niche to lower neighbour
                if left <= right:
                    del sx[i]
                    del sy[i]
                    if left == right:
                        del sx[i]
                        del sy[i]
                else:
                    del sx[i + 1]
                    del sy[i]
                continue
            b = -1
            cand = ds[g]
            if cand:
                b = min(cand, key=rk)
                if K < nleft and rank[b] > rank[rem[K - 1]]:
                    b = -1
            if b < 0:
                for b in rem:
                    if md[b] <= g:
                        break
                w = bw[b]
                h = bh[b]
                if ori[b]:
                    if h <= g:
                        a = h
                        c = w
                        r = 1
                    else:
                        a = w
                        c = h
                        r = 0
                else:
                    if w <= g:
                        a = w
                        c = h
                        r = 0
                    else:
                        a = h
                        c = w
                        r = 1
            else:
                w = bw[b]
                h = bh[b]
                if w == g:
                    a = w
                    c = h
                    r = 0
                else:
                    a = h
                    c = w
                    r = 1
            rem.remove(b)
            ds[w].discard(b)
            ds[h].discard(b)
            m = md[b]
            cnt[m] -= 1
            if m == mind:
                while cnt[mind] == 0:
                    mind += 1
            nleft -= 1
            top = y + c
            if top > Lcap:
                return None
            S += top
            if S > Scap:
                return None
            if top > L:
                L = top
            ys[b] = y
            rs[b] = r
            if a == g:
                xs[b] = x
                if left == top:
                    if right == top:
                        del sx[i:i + 2]
                        del sy[i:i + 2]
                    else:
                        del sx[i]
                        del sy[i]
                elif right == top:
                    del sx[i + 1]
                    del sy[i]
                else:
                    sy[i] = top
            elif left == top:
                xs[b] = x
                sx[i] = x + a
            elif right == top:
                xr = x + g - a
                xs[b] = xr
                sx[i + 1] = xr
            elif left >= right:
                xs[b] = x
                sx.insert(i + 1, x + a)
                sy.insert(i, top)
            else:
                xr = x + g - a
                xs[b] = xr
                sx.insert(i + 1, xr)
                sy.insert(i + 1, top)
        return L, S, sx, sy, xs, ys, rs

    return decode


def solve(W, N, bw, bh, t0, budget):
    perf = time.perf_counter
    rnd = random.random
    log = math.log
    INF = 1 << 60
    decode = make_decoder(W, N, bw, bh)
    md = [min(bw[i], bh[i]) for i in range(N)]
    mx = [max(bw[i], bh[i]) for i in range(N)]
    area = sum(bw[i] * bh[i] for i in range(N))
    LB = max((area + W - 1) // W, max(md), sum(m for m in md if 2 * m > W))
    Tb = max(3, int(round(sum(md) / float(N))))
    scale = 0.999 / (W * Tb * Tb)

    best = [INF, INF, None, None, N, None, None, None]

    def consider(r, s, o, K):
        L = r[0]
        S = r[1]
        if L < best[0] or (L == best[0] and S < best[1]):
            best[:] = [L, S, s[:], o[:], K, r[4], r[5], r[6]]

    def cost1(L, sx, sy):
        base = L - Tb
        acc = 0
        for k in range(len(sy)):
            d = sy[k] - base
            if d > 0:
                acc += (sx[k + 1] - sx[k]) * d * d
        return L + acc * scale

    seq = list(range(N))
    ori = [0] * N
    Kh = [N]
    Kopts = sorted(set([1, 2, 4, max(1, N // 8), max(1, N // 3), N]))
    nK = len(Kopts)
    span = max(3, N // 10)

    def move():
        r = rnd()
        if r < 0.8:
            i = int(rnd() * N)
            if rnd() < 0.5:
                j = i + int((rnd() * 2.0 - 1.0) * span)
            else:
                j = int(rnd() * N)
            if j < 0:
                j = 0
            elif j >= N:
                j = N - 1
            if j == i:
                j = i + 1 if i + 1 < N else i - 1
            if r < 0.4:
                seq[i], seq[j] = seq[j], seq[i]
                return (0, i, j)
            b = seq.pop(i)
            seq.insert(j, b)
            return (1, i, j)
        elif r < 0.96 or nK < 2:
            b = int(rnd() * N)
            if b >= N:
                b = N - 1
            ori[b] ^= 1
            return (2, b, 0)
        else:
            old = Kh[0]
            k = old
            while k == old:
                k = Kopts[int(rnd() * nK) % nK]
            Kh[0] = k
            return (3, old, 0)

    def undo(mv):
        t, i, j = mv
        if t == 0:
            seq[i], seq[j] = seq[j], seq[i]
        elif t == 1:
            b = seq.pop(j)
            seq.insert(i, b)
        elif t == 2:
            ori[i] ^= 1
        else:
            Kh[0] = i

    def phase1(t_end, heat):
        seq[:] = best[2]
        ori[:] = best[3]
        Kh[0] = best[4]
        r = decode(seq, ori, Kh[0], INF, INF)
        cur = cost1(r[0], r[2], r[3])
        dl = []
        for _ in range(24):
            if perf() >= t_end:
                return
            mv = move()
            r = decode(seq, ori, Kh[0], INF, INF)
            c = cost1(r[0], r[2], r[3])
            consider(r, seq, ori, Kh[0])
            if c != cur:
                dl.append(abs(c - cur))
            undo(mv)
        if best[0] <= LB:
            return
        mean = (sum(dl) / len(dl)) if dl else 1.0
        T0 = max(0.05, 0.15 * mean * heat)
        Tend = max(0.004, T0 * 0.02)
        ts = perf()
        dur = t_end - ts
        if dur <= 0:
            return
        ratio = Tend / T0
        while True:
            now = perf()
            if now >= t_end:
                break
            T = T0 * ratio ** ((now - ts) / dur)
            mv = move()
            thr = cur - T * log(1.0 - rnd())
            r = decode(seq, ori, Kh[0], int(thr), INF)
            if r is None:
                undo(mv)
                continue
            L = r[0]
            c = cost1(L, r[2], r[3])
            if c <= thr:
                cur = c
                if L < best[0] or (L == best[0] and r[1] < best[1]):
                    best[:] = [L, r[1], seq[:], ori[:], Kh[0], r[4], r[5], r[6]]
                    if L <= LB:
                        return
            else:
                undo(mv)

    def phase2(t_end):
        seq[:] = best[2]
        ori[:] = best[3]
        Kh[0] = best[4]
        curS = best[1]
        dl = []
        for _ in range(24):
            if perf() >= t_end:
                return
            mv = move()
            r = decode(seq, ori, Kh[0], best[0], INF)
            if r is not None:
                if r[1] != curS:
                    dl.append(abs(r[1] - curS))
                consider(r, seq, ori, Kh[0])
            undo(mv)
        seq[:] = best[2]
        ori[:] = best[3]
        Kh[0] = best[4]
        curS = best[1]
        mean = (sum(dl) / len(dl)) if dl else 5.0
        T0 = max(0.5, 0.1 * mean)
        Tend = min(T0, max(0.15, T0 * 0.02))
        ts = perf()
        dur = t_end - ts
        if dur <= 0:
            return
        ratio = Tend / T0
        while True:
            now = perf()
            if now >= t_end:
                break
            T = T0 * ratio ** ((now - ts) / dur)
            mv = move()
            Scap = int(curS - T * log(1.0 - rnd()))
            r = decode(seq, ori, Kh[0], best[0], Scap)
            if r is None:
                undo(mv)
                continue
            curS = r[1]
            if r[0] < best[0] or r[1] < best[1]:
                best[:] = [r[0], r[1], seq[:], ori[:], Kh[0], r[4], r[5], r[6]]

    try:
        flat = [1 if bh[b] > bw[b] else 0 for b in range(N)]
        stand = [1 if bw[b] > bh[b] else 0 for b in range(N)]
        keys = [
            lambda b: (-mx[b], -md[b]),
            lambda b: (-md[b], -mx[b]),
            lambda b: (-bw[b] * bh[b], -mx[b]),
            lambda b: (-(bw[b] + bh[b]), -mx[b]),
        ]
        for key in keys:
            s = sorted(range(N), key=key)
            for o in (flat, stand):
                for K in (N, max(1, N // 8), 1):
                    r = decode(s, o, K, INF, INF)
                    consider(r, s, o, K)
        B = budget
        if best[0] > LB:
            phase1(t0 + 0.35 * B, 1.0)
        if best[0] > LB and (best[0] - LB) > max(1.0, 0.012 * LB):
            phase1(t0 + 0.75 * B, 0.4)
        phase2(t0 + B)
    except Exception:
        pass
    return best


def verify(W, N, bw, bh, xs, ys, rs):
    try:
        if len(xs) != N or len(ys) != N or len(rs) != N:
            return False
        rects = []
        for i in range(N):
            if rs[i]:
                w = bh[i]
                h = bw[i]
            else:
                w = bw[i]
                h = bh[i]
            x = xs[i]
            y = ys[i]
            if x < 0 or y < 0 or x + w > W:
                return False
            rects.append((y, y + h, x, x + w))
        rects.sort()
        for i in range(N):
            y0, y1, x0, x1 = rects[i]
            for j in range(i + 1, N):
                b = rects[j]
                if b[0] >= y1:
                    break
                if b[2] < x1 and x0 < b[3]:
                    return False
        return True
    except Exception:
        return False


def fallback(W, N, bw, bh):
    xs = [0] * N
    ys = [0] * N
    rs = [0] * N
    y = 0
    for i in range(N):
        if bh[i] < bw[i]:
            rs[i] = 0
            hh = bh[i]
        else:
            rs[i] = 1
            hh = bw[i]
        ys[i] = y
        y += hh
    return xs, ys, rs


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    sock = None
    start = time.time()
    while True:
        try:
            sock = socket.create_connection(('localhost', 7474))
            break
        except OSError:
            if time.time() - start > 9.0:
                sys.exit(1)
            time.sleep(0.1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    sock.sendall((name + '\n').encode('ascii'))
    try:
        gc.disable()
    except Exception:
        pass
    f = sock.makefile('rb')
    BUDGET = 20.0
    while True:
        line = f.readline()
        if not line:
            break
        parts = line.decode('ascii', 'replace').split()
        if not parts:
            continue
        if parts[0] == 'TOURNAMENT_END':
            break
        if parts[0] != 'ROUND':
            continue
        try:
            W = int(parts[2])
            N = int(parts[3])
        except Exception:
            continue
        bw = [1] * N
        bh = [1] * N
        eof = False
        for _ in range(N):
            l = f.readline()
            if not l:
                eof = True
                break
            p = l.split()
            try:
                idx = int(p[1])
                bw[idx] = int(p[2])
                bh[idx] = int(p[3])
            except Exception:
                pass
        if eof:
            break
        t0 = time.perf_counter()
        sol = None
        try:
            best = solve(W, N, bw, bh, t0, BUDGET)
            if best[5] is not None:
                sol = (best[5], best[6], best[7])
        except Exception:
            sol = None
        if sol is None or not verify(W, N, bw, bh, sol[0], sol[1], sol[2]):
            sol = fallback(W, N, bw, bh)
        xs, ys, rs = sol
        out = []
        for i in range(N):
            out.append('PLACE %d %d %d %d\n' % (i, xs[i], ys[i], rs[i]))
        out.append('END\n')
        try:
            sock.sendall(''.join(out).encode('ascii'))
        except Exception:
            break
        try:
            gc.collect()
        except Exception:
            pass
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
