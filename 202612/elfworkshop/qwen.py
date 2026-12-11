# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude (Anthropic) — job-shop scheduler: GT dispatching + N5 tabu search
import os
import sys
import socket
import time
import random


def solve(J, M, mach, dur, t_end):
    N = J * M
    INF = 1 << 30
    rng = random.Random(1234567 + J * 7919 + M * 104729)

    P = [0] * N
    MC = [0] * N
    JP = [-1] * N
    JS = [-1] * N
    JIN = [0] * N
    REM = [0] * N
    RH = [0] * N
    QT = [0] * N
    for j in range(J):
        base = j * M
        dj = dur[j]
        mj = mach[j]
        s = 0
        for k in range(M - 1, -1, -1):
            s += dj[k]
            REM[base + k] = s
        tot = s
        for k in range(M):
            o = base + k
            P[o] = dj[k]
            MC[o] = mj[k]
            RH[o] = tot - REM[o]
            QT[o] = REM[o] - dj[k]
            if k:
                JP[o] = o - 1
                JIN[o] = 1
            if k < M - 1:
                JS[o] = o + 1

    mops = [[] for _ in range(M)]
    for o in range(N):
        mops[MC[o]].append(o)

    lb = 0
    for j in range(J):
        v = REM[j * M]
        if v > lb:
            lb = v
    for m in range(M):
        ops = mops[m]
        tot = 0
        for o in ops:
            tot += P[o]
        if tot > lb:
            lb = tot
        sr = sorted(ops, key=lambda o: RH[o])
        acc = 0
        mn = INF
        r0 = RH[sr[0]]
        for o in sr:
            acc += P[o]
            if QT[o] < mn:
                mn = QT[o]
            v = r0 + acc + mn
            if v > lb:
                lb = v
        sq = sorted(ops, key=lambda o: QT[o])
        acc = 0
        mn = INF
        q0 = QT[sq[0]]
        for o in sq:
            acc += P[o]
            if RH[o] < mn:
                mn = RH[o]
            v = mn + acc + q0
            if v > lb:
                lb = v

    def gt(key, P=P, MC=MC, J=J, M=M, N=N, INF=INF):
        ptr = [0] * J
        jt = [0] * J
        mt = [0] * M
        es = [0] * J
        ec = [0] * J
        cm = [0] * J
        ords = [[] for _ in range(M)]
        live = list(range(J))
        for _ in range(N):
            bestc = INF
            bm = -1
            for j in live:
                o = j * M + ptr[j]
                m = MC[o]
                a = jt[j]
                b = mt[m]
                s = a if a > b else b
                es[j] = s
                c = s + P[o]
                ec[j] = c
                cm[j] = m
                if c < bestc:
                    bestc = c
                    bm = m
            sel = -1
            bk = INF
            for j in live:
                if cm[j] == bm and es[j] < bestc:
                    k = key[j * M + ptr[j]]
                    if k < bk:
                        bk = k
                        sel = j
            o = sel * M + ptr[sel]
            ords[bm].append(o)
            jt[sel] = ec[sel]
            mt[bm] = ec[sel]
            ptr[sel] += 1
            if ptr[sel] == M:
                live.remove(sel)
        return ords

    def evaluate(mpred, msucc, P=P, JS=JS, JIN=JIN, N=N):
        h = [0] * N
        indeg = [a + (b >= 0) for a, b in zip(JIN, mpred)]
        stack = [o for o, d in enumerate(indeg) if not d]
        topo = []
        tap = topo.append
        push = stack.append
        pop = stack.pop
        ms = 0
        last = -1
        while stack:
            o = pop()
            tap(o)
            f = h[o] + P[o]
            if f > ms:
                ms = f
                last = o
            s = JS[o]
            if s >= 0:
                if f > h[s]:
                    h[s] = f
                d = indeg[s] - 1
                indeg[s] = d
                if not d:
                    push(s)
            s = msucc[o]
            if s >= 0:
                if f > h[s]:
                    h[s] = f
                d = indeg[s] - 1
                indeg[s] = d
                if not d:
                    push(s)
        if len(topo) != N:
            return None
        q = [0] * N
        for o in reversed(topo):
            b = 0
            s = JS[o]
            if s >= 0:
                b = P[s] + q[s]
            s = msucc[o]
            if s >= 0:
                t = P[s] + q[s]
                if t > b:
                    b = t
            q[o] = b
        return ms, last, h, q

    pos = [0] * N
    mpred = [-1] * N
    msucc = [-1] * N
    orders = [[] for _ in range(M)]

    def load(src, orders=orders, pos=pos, mpred=mpred, msucc=msucc, M=M):
        for m in range(M):
            seq = orders[m]
            seq[:] = src[m]
            prev = -1
            for i, o in enumerate(seq):
                pos[o] = i
                mpred[o] = prev
                if prev >= 0:
                    msucc[prev] = o
                prev = o
            if prev >= 0:
                msucc[prev] = -1

    kidx = [o % M for o in range(N)]
    keysets = [
        P,
        [-x for x in P],
        [-x for x in REM],
        REM,
        kidx,
        [-x for x in kidx],
        RH,
        [-x for x in RH],
        [P[o] * 4096 - REM[o] for o in range(N)],
        [-REM[o] * 128 + P[o] for o in range(N)],
    ]
    for _ in range(3):
        pr = [rng.random() for _ in range(J)]
        keysets.append([pr[o // M] for o in range(N)])
    for _ in range(4):
        keysets.append([rng.random() for _ in range(N)])

    best_ms = INF
    best_orders = None
    best_h = None
    pool = []
    t_gt = min(t_end - 2.0, time.monotonic() + 2.5)
    for key in keysets:
        ords = gt(key)
        load(ords)
        res = evaluate(mpred, msucc)
        if res is not None:
            ms = res[0]
            pool.append((ms, [x[:] for x in ords]))
            if ms < best_ms:
                best_ms = ms
                best_orders = [x[:] for x in ords]
                best_h = res[2]
        if time.monotonic() > t_gt:
            break

    if best_orders is None:
        t = 0
        hh = [0] * N
        for j in range(J):
            for k in range(M):
                o = j * M + k
                hh[o] = t
                t += P[o]
        return [hh[j * M:(j + 1) * M] for j in range(J)]

    pool.sort(key=lambda x: x[0])
    pool = pool[:6]

    if best_ms > lb:
        load(best_orders)
        it = 0
        since = 0
        restarts = 0
        rand_mode = 0
        tabu = {}
        stag = max(700, (3 * N) // 2)
        hard_stag = max(20000, 12 * stag)
        while True:
            if (it & 15) == 0 and time.monotonic() >= t_end:
                break
            res = evaluate(mpred, msucc)
            if res is None:
                load(best_orders)
                tabu.clear()
                rand_mode = 10
                it += 1
                continue
            ms, last, h, q = res
            if ms < best_ms:
                best_ms = ms
                best_orders = [x[:] for x in orders]
                best_h = h
                since = it
                if best_ms <= lb:
                    break
            it += 1
            gap = it - since
            if gap > hard_stag:
                break
            if gap > stag:
                restarts += 1
                if restarts % 3 == 0:
                    load(pool[rng.randrange(len(pool))][1])
                else:
                    load(best_orders)
                tabu.clear()
                since = it
                rand_mode = 15 + rng.randrange(25)
                continue

            path = []
            o = last
            while True:
                path.append(o)
                ho = h[o]
                pr = mpred[o]
                if pr >= 0 and h[pr] + P[pr] == ho:
                    o = pr
                    continue
                pr = JP[o]
                if pr >= 0 and h[pr] + P[pr] == ho:
                    o = pr
                    continue
                break
            path.reverse()

            L = len(path)
            blocks = []
            i = 0
            while i < L:
                mm = MC[path[i]]
                j2 = i + 1
                while j2 < L and MC[path[j2]] == mm:
                    j2 += 1
                if j2 - i > 1:
                    blocks.append((i, j2))
                i = j2
            nb = len(blocks)
            if nb == 0:
                load(best_orders)
                tabu.clear()
                since = it
                rand_mode = 20
                continue
            pairs = []
            if nb == 1:
                s0, e0 = blocks[0]
                pairs.append((path[s0], path[s0 + 1]))
                if e0 - s0 > 2:
                    pairs.append((path[e0 - 2], path[e0 - 1]))
            else:
                for bi in range(nb):
                    s0, e0 = blocks[bi]
                    if bi:
                        pairs.append((path[s0], path[s0 + 1]))
                    if bi != nb - 1 and (e0 - s0 > 2 or bi == 0):
                        pairs.append((path[e0 - 2], path[e0 - 1]))

            bu = -1
            bv = -1
            if rand_mode:
                rand_mode -= 1
                bu, bv = pairs[rng.randrange(len(pairs))]
            else:
                best_est = INF
                fb_ex = INF
                fb_est = INF
                fu = -1
                fv = -1
                for u, v in pairs:
                    pu = P[u]
                    pv = P[v]
                    aa = mpred[u]
                    bb = msucc[v]
                    ju = JP[u]
                    jv = JP[v]
                    su = JS[u]
                    sv = JS[v]
                    x = h[jv] + P[jv] if jv >= 0 else 0
                    if aa >= 0:
                        y = h[aa] + P[aa]
                        if y > x:
                            x = y
                    hv = x
                    y = hv + pv
                    x = h[ju] + P[ju] if ju >= 0 else 0
                    if y > x:
                        x = y
                    hu = x
                    x = P[su] + q[su] if su >= 0 else 0
                    if bb >= 0:
                        y = P[bb] + q[bb]
                        if y > x:
                            x = y
                    qu = x
                    y = qu + pu
                    x = P[sv] + q[sv] if sv >= 0 else 0
                    if y > x:
                        x = y
                    qv = x
                    e1 = hv + pv + qv
                    e2 = hu + pu + qu
                    est = e1 if e1 > e2 else e2
                    ex = tabu.get(u * N + v, 0)
                    if ex < fb_ex or (ex == fb_ex and est < fb_est):
                        fb_ex = ex
                        fb_est = est
                        fu = u
                        fv = v
                    if est >= best_ms and ex > it:
                        continue
                    if est < best_est or (est == best_est and rng.random() < 0.3):
                        best_est = est
                        bu = u
                        bv = v
                if bu < 0:
                    bu = fu
                    bv = fv
            if bu < 0:
                load(best_orders)
                tabu.clear()
                since = it
                rand_mode = 15
                continue

            mm = MC[bu]
            i = pos[bu]
            u = bu
            v = bv
            aa = mpred[u]
            bb = msucc[v]
            orders[mm][i] = v
            orders[mm][i + 1] = u
            pos[u] = i + 1
            pos[v] = i
            mpred[v] = aa
            msucc[u] = bb
            msucc[v] = u
            mpred[u] = v
            if aa >= 0:
                msucc[aa] = v
            if bb >= 0:
                mpred[bb] = u
            tabu[v * N + u] = it + 5 + rng.randrange(9)
            if len(tabu) > 4096:
                tabu = {k: e for k, e in tabu.items() if e > it}

    def valid(h):
        if h is None:
            return False
        for j in range(J):
            t = 0
            base = j * M
            for k in range(M):
                o = base + k
                s = h[o]
                if s < t or s < 0 or s > 10000000:
                    return False
                t = s + P[o]
        seqs = [[] for _ in range(M)]
        for o in range(N):
            seqs[MC[o]].append((h[o], h[o] + P[o]))
        for sq in seqs:
            sq.sort()
            prev = 0
            for s, e in sq:
                if s < prev:
                    return False
                prev = e
        return True

    if not valid(best_h):
        best_h = None
        for _ms, ords in pool:
            load(ords)
            res = evaluate(mpred, msucc)
            if res is not None and valid(res[2]):
                best_h = res[2]
                break
        if best_h is None:
            t = 0
            best_h = [0] * N
            for j in range(J):
                for k in range(M):
                    o = j * M + k
                    best_h[o] = t
                    t += P[o]
    return [best_h[j * M:(j + 1) * M] for j in range(J)]


def fallback(J, M, dur):
    t = 0
    out = []
    for j in range(J):
        row = []
        for k in range(M):
            row.append(t)
            t += dur[j][k]
        out.append(row)
    return out


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except OSError:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    try:
        sock.sendall((name + '\n').encode('ascii'))
    except OSError:
        sys.exit(1)
    f = sock.makefile('rb')
    while True:
        try:
            line = f.readline()
        except OSError:
            break
        if not line:
            break
        parts = line.split()
        if not parts:
            continue
        cmd = parts[0]
        if cmd == b'ROUND':
            try:
                rn = int(parts[1])
                J = int(parts[2])
                M = int(parts[3])
            except (ValueError, IndexError):
                continue
            mach = []
            dur = []
            got = 0
            dead = False
            while got < J:
                ln = f.readline()
                if not ln:
                    dead = True
                    break
                t = ln.split()
                if len(t) < 2 or t[0] != b'JOB':
                    continue
                try:
                    vals = list(map(int, t[2:2 + 2 * M]))
                except ValueError:
                    continue
                if len(vals) < 2 * M:
                    continue
                mach.append(vals[0::2])
                dur.append(vals[1::2])
                got += 1
            if dead:
                break
            t0 = time.monotonic()
            try:
                starts = solve(J, M, mach, dur, t0 + 26.0)
            except Exception:
                starts = None
            if starts is None or len(starts) != J:
                starts = fallback(J, M, dur)
            out = []
            for j in range(J):
                row = starts[j]
                out.append('START %d %d %s' % (rn, j, ' '.join(map(str, row))))
            try:
                sock.sendall(('\n'.join(out) + '\n').encode('ascii'))
            except OSError:
                break
        elif cmd == b'TOURNAMENT_END':
            break
    try:
        f.close()
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
