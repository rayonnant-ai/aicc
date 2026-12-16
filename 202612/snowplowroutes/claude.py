# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import time
import random
import math
from heapq import heappush, heappop

TL = 21.0


class Engine:
    def __init__(self, n, D, TS, TE, TC, dep, NB, NBF, RN):
        self.n = n
        self.D = D
        self.TS = TS
        self.TE = TE
        self.TC = TC
        self.dep = dep
        self.NB = NB
        self.NBF = NBF
        self.RN = RN
        self.pos = [0] * n
        self.wh = [-1] * n
        self.inq = bytearray(n)
        self.mark = bytearray(n)
        self.dirty = set()
        self.routes = []
        self.rc = []
        self.pre = []
        self.suf = []
        self.avgc = (sum(TC) / float(len(TC))) if TC else 100.0

    def set_routes(self, routes):
        nr = len(routes)
        self.routes = [list(r) for r in routes]
        self.rc = [0] * nr
        self.pre = [None] * nr
        self.suf = [None] * nr
        for r in range(nr):
            self.reindex(r)

    def reindex(self, r):
        rt = self.routes[r]
        D = self.D
        TS = self.TS
        TE = self.TE
        TC = self.TC
        pos = self.pos
        wh = self.wh
        dep = self.dep
        m = len(rt)
        p = [0] * (m + 1)
        cur = dep
        acc = 0
        k = 0
        for t in rt:
            e = t >> 1
            wh[e] = r
            pos[e] = k
            acc += D[cur][TS[t]] + TC[t]
            k += 1
            p[k] = acc
            cur = TE[t]
        self.rc[r] = acc + D[cur][dep]
        s = [0] * (m + 1)
        nxt = dep
        acc = 0
        k = m - 1
        while k >= 0:
            t = rt[k]
            acc += TC[t] + D[TE[t]][nxt]
            s[k] = acc
            nxt = TS[t]
            k -= 1
        self.pre[r] = p
        self.suf[r] = s
        self.dirty.add(r)

    def ls(self, init, deadline):
        routes = self.routes
        rc = self.rc
        pos = self.pos
        wh = self.wh
        pre = self.pre
        suf = self.suf
        D = self.D
        TS = self.TS
        TE = self.TE
        TC = self.TC
        dep = self.dep
        NB = self.NB
        reindex = self.reindex
        nr = len(routes)
        inq = self.inq
        stack = []
        for e in init:
            if not inq[e]:
                inq[e] = 1
                stack.append(e)
        now = time.time
        cnt = 0
        Ddep = D[dep]

        def push_idx(rt, k):
            if 0 <= k < len(rt):
                e2 = rt[k] >> 1
                if not inq[e2]:
                    inq[e2] = 1
                    stack.append(e2)

        while stack:
            cnt += 1
            if not (cnt & 15) and now() > deadline:
                for e in stack:
                    inq[e] = 0
                return False
            e = stack.pop()
            inq[e] = 0
            A = wh[e]
            if A < 0:
                continue
            rA = routes[A]
            mA = len(rA)
            i = pos[e]
            cA = rc[A]
            cA2 = cA * cA
            G = max(rc)
            best = 0
            bm = None
            nbs = NB[e]
            empty = -1
            if nr > 1:
                for B in range(nr):
                    if not routes[B]:
                        empty = B
                        break
            pa = TE[rA[i - 1]] if i > 0 else dep
            Dpa = D[pa]
            u = TS[rA[i]]
            Du = D[u]
            internal = 0
            j = i
            cand = nbs
            while True:
                tj = rA[j]
                if j > i:
                    internal += D[TE[rA[j - 1]]][TS[tj]]
                    cand = nbs + NB[tj >> 1]
                internal += TC[tj]
                v = TE[tj]
                Dv = D[v]
                na = TS[rA[j + 1]] if j + 1 < mA else dep
                baseA = Dpa[u] + Dv[na]
                remA = Dpa[na] - baseA - internal
                nA0 = cA + remA
                # in-place reversal of the segment
                d = Dpa[v] + Du[na] - baseA
                if d < 0:
                    g = -d * (cA + cA + d)
                    if g > best:
                        best = g
                        bm = (0, A, i, j)
                # relocation
                for f in cand:
                    B = wh[f]
                    if B < 0:
                        continue
                    q = pos[f]
                    if B == A:
                        if i <= q <= j:
                            continue
                        for gp in (q, q + 1):
                            if i <= gp <= j + 1:
                                continue
                            x = TE[rA[gp - 1]] if gp > 0 else dep
                            y = TS[rA[gp]] if gp < mA else dep
                            Dx = D[x]
                            f1 = Dx[u] + Dv[y]
                            f2 = Dx[v] + Du[y]
                            if f2 < f1:
                                d = remA + f2 - Dx[y] + internal
                                rv = 1
                            else:
                                d = remA + f1 - Dx[y] + internal
                                rv = 0
                            if d < 0:
                                g = -d * (cA + cA + d)
                                if g > best:
                                    best = g
                                    bm = (1, A, i, j, A, gp, rv)
                    else:
                        rB = routes[B]
                        mB = len(rB)
                        cB = rc[B]
                        mo = cA if cA > cB else cB
                        base2 = cA2 + cB * cB
                        for gp in (q, q + 1):
                            x = TE[rB[gp - 1]] if gp > 0 else dep
                            y = TS[rB[gp]] if gp < mB else dep
                            Dx = D[x]
                            f1 = Dx[u] + Dv[y]
                            f2 = Dx[v] + Du[y]
                            if f2 < f1:
                                nB = cB + f2 - Dx[y] + internal
                                rv = 1
                            else:
                                nB = cB + f1 - Dx[y] + internal
                                rv = 0
                            if nB <= mo and nA0 <= mo:
                                g = base2 - nA0 * nA0 - nB * nB
                                if g <= 0 and mo >= G and nA0 < mo and nB < mo:
                                    g = (mo - (nA0 if nA0 > nB else nB)) * 1e-7
                                if g > best:
                                    best = g
                                    bm = (1, A, i, j, B, gp, rv)
                if empty >= 0 and empty != A:
                    nB = Ddep[u] + Dv[dep] + internal
                    mo = cA
                    if nB <= mo and nA0 <= mo:
                        g = cA2 - nA0 * nA0 - nB * nB
                        if g <= 0 and mo >= G and nA0 < mo and nB < mo:
                            g = (mo - (nA0 if nA0 > nB else nB)) * 1e-7
                        if g > best:
                            best = g
                            bm = (1, A, i, j, empty, 0, 0)
                # swap
                if j - i < 2:
                    for f in nbs:
                        B = wh[f]
                        if B < 0:
                            continue
                        p = pos[f]
                        rB = routes[B]
                        mB = len(rB)
                        same = (B == A)
                        cB = rc[B]
                        mo = cA if cA > cB else cB
                        base2 = cA2 + cB * cB
                        for (q, q2) in ((p, p), (p, p + 1), (p - 1, p)):
                            if q < 0 or q2 >= mB:
                                continue
                            if same and not (q2 < i - 1 or q > j + 1):
                                continue
                            pb = TE[rB[q - 1]] if q > 0 else dep
                            nb_ = TS[rB[q2 + 1]] if q2 + 1 < mB else dep
                            t1 = rB[q]
                            u2 = TS[t1]
                            if q2 == q:
                                v2 = TE[t1]
                                int2 = TC[t1]
                            else:
                                t2 = rB[q2]
                                v2 = TE[t2]
                                int2 = TC[t1] + D[TE[t1]][TS[t2]] + TC[t2]
                            Dpb = D[pb]
                            Dv2 = D[v2]
                            Du2 = D[u2]
                            a1 = Dpa[u2] + Dv2[na]
                            a2 = Dpa[v2] + Du2[na]
                            if a2 < a1:
                                dA = a2 - baseA + int2 - internal
                                r2 = 1
                            else:
                                dA = a1 - baseA + int2 - internal
                                r2 = 0
                            baseB = Dpb[u2] + Dv2[nb_]
                            b1 = Dpb[u] + Dv[nb_]
                            b2 = Dpb[v] + Du[nb_]
                            if b2 < b1:
                                dB = b2 - baseB + internal - int2
                                r1 = 1
                            else:
                                dB = b1 - baseB + internal - int2
                                r1 = 0
                            if same:
                                d = dA + dB
                                if d < 0:
                                    g = -d * (cA + cA + d)
                                    if g > best:
                                        best = g
                                        bm = (2, A, i, j, B, q, q2, r1, r2)
                            else:
                                nA = cA + dA
                                nB = cB + dB
                                if nA <= mo and nB <= mo:
                                    g = base2 - nA * nA - nB * nB
                                    if g <= 0 and mo >= G and nA < mo and nB < mo:
                                        g = (mo - (nA if nA > nB else nB)) * 1e-7
                                    if g > best:
                                        best = g
                                        bm = (2, A, i, j, B, q, q2, r1, r2)
                j += 1
                if j >= mA or j - i >= 3:
                    break

            # 2-opt (same route) and 2-opt* (different routes)
            preA = pre[A]
            sufA = suf[A]
            for f in nbs:
                B = wh[f]
                if B < 0:
                    continue
                q = pos[f]
                if B == A:
                    if q > i:
                        lo = i
                        hi = q
                    else:
                        lo = q
                        hi = i
                    if lo >= hi:
                        continue
                    for (a, b) in ((lo + 1, hi), (lo, hi - 1)):
                        pa_ = TE[rA[a - 1]] if a > 0 else dep
                        nb_ = TS[rA[b + 1]] if b + 1 < mA else dep
                        sa = TS[rA[a]]
                        eb = TE[rA[b]]
                        Dp = D[pa_]
                        d = Dp[eb] + D[sa][nb_] - Dp[sa] - D[eb][nb_]
                        if d < 0:
                            g = -d * (cA + cA + d)
                            if g > best:
                                best = g
                                bm = (0, A, a, b)
                else:
                    rB = routes[B]
                    mB = len(rB)
                    cB = rc[B]
                    mo = cA if cA > cB else cB
                    base2 = cA2 + cB * cB
                    preB = pre[B]
                    sufB = suf[B]
                    for kA in (i, i + 1):
                        eA = TE[rA[kA - 1]] if kA > 0 else dep
                        sA = TS[rA[kA]] if kA < mA else dep
                        pA = preA[kA]
                        fA = sufA[kA]
                        DeA = D[eA]
                        DsA = D[sA]
                        for kB in (q, q + 1):
                            eB = TE[rB[kB - 1]] if kB > 0 else dep
                            sB = TS[rB[kB]] if kB < mB else dep
                            pB = preB[kB]
                            fB = sufB[kB]
                            nA = pA + DeA[sB] + fB
                            nB = pB + DsA[eB] + fA
                            if nA <= mo and nB <= mo:
                                g = base2 - nA * nA - nB * nB
                                if g <= 0 and mo >= G and nA < mo and nB < mo:
                                    g = (mo - (nA if nA > nB else nB)) * 1e-7
                                if g > best:
                                    best = g
                                    bm = (3, A, kA, B, kB)
                            nA = pA + DeA[eB] + pB
                            nB = fA + DsA[sB] + fB
                            if nA <= mo and nB <= mo:
                                g = base2 - nA * nA - nB * nB
                                if g <= 0 and mo >= G and nA < mo and nB < mo:
                                    g = (mo - (nA if nA > nB else nB)) * 1e-7
                                if g > best:
                                    best = g
                                    bm = (4, A, kA, B, kB)

            if bm is None:
                continue
            tp = bm[0]
            if tp == 0:
                a = bm[2]
                b = bm[3]
                rt = routes[A]
                push_idx(rt, a - 1)
                push_idx(rt, a)
                push_idx(rt, b)
                push_idx(rt, b + 1)
                seg = rt[a:b + 1]
                seg.reverse()
                rt[a:b + 1] = [t ^ 1 for t in seg]
                reindex(A)
            elif tp == 1:
                i1 = bm[2]
                j1 = bm[3]
                B = bm[4]
                gp = bm[5]
                rv = bm[6]
                rA = routes[A]
                rB = routes[B]
                for k in range(i1 - 1, j1 + 2):
                    push_idx(rA, k)
                push_idx(rB, gp - 1)
                push_idx(rB, gp)
                seg = rA[i1:j1 + 1]
                if rv:
                    seg.reverse()
                    seg = [t ^ 1 for t in seg]
                if A == B:
                    if gp < i1:
                        del rA[i1:j1 + 1]
                        rA[gp:gp] = seg
                    else:
                        rA[gp:gp] = seg
                        del rA[i1:j1 + 1]
                    reindex(A)
                else:
                    del rA[i1:j1 + 1]
                    rB[gp:gp] = seg
                    reindex(A)
                    reindex(B)
            elif tp == 2:
                i1 = bm[2]
                j1 = bm[3]
                B = bm[4]
                q = bm[5]
                q2 = bm[6]
                r1 = bm[7]
                r2 = bm[8]
                rA = routes[A]
                rB = routes[B]
                for k in range(i1 - 1, j1 + 2):
                    push_idx(rA, k)
                for k in range(q - 1, q2 + 2):
                    push_idx(rB, k)
                s1 = rA[i1:j1 + 1]
                s2 = rB[q:q2 + 1]
                if r1:
                    s1.reverse()
                    s1 = [t ^ 1 for t in s1]
                if r2:
                    s2.reverse()
                    s2 = [t ^ 1 for t in s2]
                if A == B:
                    if q > j1:
                        rA[q:q2 + 1] = s1
                        rA[i1:j1 + 1] = s2
                    else:
                        rA[i1:j1 + 1] = s2
                        rA[q:q2 + 1] = s1
                    reindex(A)
                else:
                    rA[i1:j1 + 1] = s2
                    rB[q:q2 + 1] = s1
                    reindex(A)
                    reindex(B)
            else:
                kA = bm[2]
                B = bm[3]
                kB = bm[4]
                rA = routes[A]
                rB = routes[B]
                push_idx(rA, kA - 1)
                push_idx(rA, kA)
                push_idx(rB, kB - 1)
                push_idx(rB, kB)
                if tp == 3:
                    newA = rA[:kA] + rB[kB:]
                    newB = rB[:kB] + rA[kA:]
                else:
                    hb = rB[:kB]
                    hb.reverse()
                    ta = rA[kA:]
                    ta.reverse()
                    newA = rA[:kA] + [t ^ 1 for t in hb]
                    newB = [t ^ 1 for t in ta] + rB[kB:]
                routes[A] = newA
                routes[B] = newB
                reindex(A)
                reindex(B)
        return True

    def ruin(self, k):
        routes = self.routes
        rc = self.rc
        pos = self.pos
        wh = self.wh
        n = self.n
        mark = self.mark
        rnd = random.random
        seed = -1
        if rnd() < 0.5:
            bi = 0
            bv = -1
            for r in range(len(rc)):
                if rc[r] > bv:
                    bv = rc[r]
                    bi = r
            rt = routes[bi]
            if rt:
                seed = rt[random.randrange(len(rt))] >> 1
        if seed < 0:
            seed = random.randrange(n)
        t = 2 * seed + (1 if rnd() < 0.5 else 0)
        node = self.TS[t]
        removed = []
        aff = set()
        lst = self.RN[node]
        if lst is None:
            lst = [seed]
        for f in lst:
            if len(removed) >= k:
                break
            if mark[f]:
                continue
            r = wh[f]
            if r < 0:
                continue
            rt = routes[r]
            m = len(rt)
            p = pos[f]
            l = random.randint(1, 4)
            st = p - random.randrange(l)
            if st < 0:
                st = 0
            en = st + l
            if en > m:
                en = m
            for idx in range(st, en):
                e2 = rt[idx] >> 1
                if not mark[e2]:
                    mark[e2] = 1
                    removed.append(e2)
            aff.add(r)
        for r in aff:
            routes[r] = [t for t in routes[r] if not mark[t >> 1]]
            self.reindex(r)
        for e2 in removed:
            mark[e2] = 0
            wh[e2] = -1
        return removed

    def recreate(self, removed, T):
        routes = self.routes
        rc = self.rc
        pos = self.pos
        wh = self.wh
        D = self.D
        TS = self.TS
        TE = self.TE
        TC = self.TC
        dep = self.dep
        NBF = self.NBF
        nr = len(routes)
        random.shuffle(removed)
        for e in removed:
            t0 = 2 * e
            a = TS[t0]
            b = TE[t0]
            c = TC[t0]
            Da = D[a]
            Db = D[b]
            bestkey = None
            bm = None
            for f in NBF[e]:
                B = wh[f]
                if B < 0:
                    continue
                q = pos[f]
                rB = routes[B]
                mB = len(rB)
                cB = rc[B]
                for gp in (q, q + 1):
                    x = TE[rB[gp - 1]] if gp > 0 else dep
                    y = TS[rB[gp]] if gp < mB else dep
                    Dx = D[x]
                    f1 = Dx[a] + Db[y]
                    f2 = Dx[b] + Da[y]
                    if f2 < f1:
                        ins = f2 - Dx[y] + c
                        tt = t0 + 1
                    else:
                        ins = f1 - Dx[y] + c
                        tt = t0
                    nB = cB + ins
                    key = ins + (2 * (nB - T) if nB > T else 0)
                    if bestkey is None or key < bestkey:
                        bestkey = key
                        bm = (B, gp, tt)
            for B in range(nr):
                if not routes[B]:
                    ins = D[dep][a] + c + Db[dep]
                    key = ins + (2 * (ins - T) if ins > T else 0)
                    if bestkey is None or key < bestkey:
                        bestkey = key
                        bm = (B, 0, t0)
                    break
            if bm is None:
                for B in range(nr):
                    rB = routes[B]
                    mB = len(rB)
                    cB = rc[B]
                    for gp in range(mB + 1):
                        x = TE[rB[gp - 1]] if gp > 0 else dep
                        y = TS[rB[gp]] if gp < mB else dep
                        Dx = D[x]
                        f1 = Dx[a] + Db[y]
                        f2 = Dx[b] + Da[y]
                        if f2 < f1:
                            ins = f2 - Dx[y] + c
                            tt = t0 + 1
                        else:
                            ins = f1 - Dx[y] + c
                            tt = t0
                        nB = cB + ins
                        key = ins + (2 * (nB - T) if nB > T else 0)
                        if bestkey is None or key < bestkey:
                            bestkey = key
                            bm = (B, gp, tt)
            B, gp, tt = bm
            routes[B].insert(gp, tt)
            self.reindex(B)

    def ils(self, deadline, t0):
        routes = self.routes
        rc = self.rc
        nr = len(routes)
        n = self.n
        best_routes = [r[:] for r in routes]
        bestM = max(rc)
        bestS = sum(rc)
        if n < 2:
            return best_routes
        curF = bestM + bestS / float(nr)
        tstart = time.time()
        last_imp = tstart
        span = max(1e-3, deadline - tstart)
        T0 = self.avgc * 0.03
        T1 = self.avgc * 0.003
        kmax = min(14, max(2, n // 2))
        noimp = 0
        while True:
            now = time.time()
            if now >= deadline:
                break
            if now - last_imp > max(3.0, 0.4 * (now - t0)):
                break
            frac = (now - tstart) / span
            if frac > 1.0:
                frac = 1.0
            Temp = T0 * (T1 / T0) ** frac
            saved = [r[:] for r in routes]
            self.dirty.clear()
            curM = max(rc)
            k = random.randint(1, kmax)
            removed = self.ruin(k)
            self.recreate(removed, curM)
            self.ls(removed, deadline)
            newM = max(rc)
            newS = sum(rc)
            newF = newM + newS / float(nr)
            acc = False
            if newF <= curF:
                acc = True
            else:
                try:
                    if random.random() < math.exp((curF - newF) / Temp):
                        acc = True
                except Exception:
                    acc = False
            if acc:
                curF = newF
                if newM < bestM or (newM == bestM and newS < bestS):
                    bestM = newM
                    bestS = newS
                    best_routes = [r[:] for r in routes]
                    last_imp = time.time()
                    noimp = 0
                else:
                    noimp += 1
            else:
                for r in list(self.dirty):
                    routes[r] = saved[r]
                    self.reindex(r)
                noimp += 1
            if noimp >= 200:
                for r in range(nr):
                    routes[r] = best_routes[r][:]
                    self.reindex(r)
                curF = bestM + bestS / float(nr)
                noimp = 0
        return best_routes


def pipeline(P, dep, N, adj, move, EA, EB, EC, ECH, t0, deadline):
    n = len(EA)
    if n == 0:
        return ['.'] * P
    TS = [0] * (2 * n)
    TE = [0] * (2 * n)
    TC = [0] * (2 * n)
    inc = [[] for _ in range(N)]
    for e in range(n):
        a = EA[e]
        b = EB[e]
        TS[2 * e] = a
        TE[2 * e] = b
        TS[2 * e + 1] = b
        TE[2 * e + 1] = a
        TC[2 * e] = EC[e]
        TC[2 * e + 1] = EC[e]
        inc[a].append(e)
        inc[b].append(e)
    needed = set(EA)
    needed.update(EB)
    needed.add(dep)
    INF = 10 ** 9
    D = [None] * N
    for src in needed:
        dist = [INF] * N
        dist[src] = 0
        heap = [(0, src)]
        while heap:
            d, u = heappop(heap)
            if d > dist[u]:
                continue
            for (v, w, ch) in adj[u]:
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    heappush(heap, (nd, v))
        D[src] = dist

    reqnodes = [u for u in range(N) if inc[u]]

    # nearest-neighbour giant tour
    done = bytearray(n)
    cntn = [len(inc[u]) for u in range(N)]
    cur = dep
    tour = []
    remaining = n
    while remaining:
        if cntn[cur] == 0:
            Dc = D[cur]
            bestd = INF * 2
            bw = -1
            for w in reqnodes:
                if cntn[w] and Dc[w] < bestd:
                    bestd = Dc[w]
                    bw = w
            cur = bw
        pick = -1
        for e in inc[cur]:
            if not done[e]:
                other = EB[e] if EA[e] == cur else EA[e]
                if pick < 0:
                    pick = e
                if cntn[other] > 1:
                    pick = e
                    break
        e = pick
        done[e] = 1
        remaining -= 1
        a = EA[e]
        b = EB[e]
        cntn[a] -= 1
        cntn[b] -= 1
        if a == cur:
            tour.append(2 * e)
            cur = b
        else:
            tour.append(2 * e + 1)
            cur = a

    def walk(x, v, parts):
        Dv = D[v]
        while x != v:
            dx_ = Dv[x]
            found = False
            for (w, ln, ch) in adj[x]:
                if Dv[w] + ln == dx_:
                    parts.append(ch)
                    x = w
                    found = True
                    break
            if not found:
                raise RuntimeError('path')

    def to_strings(routes):
        out = []
        for rt in routes:
            if not rt:
                out.append('.')
                continue
            parts = []
            c = dep
            for t in rt:
                s = TS[t]
                if c != s:
                    walk(c, s, parts)
                parts.append(ECH[t >> 1][t & 1])
                c = TE[t]
            if c != dep:
                walk(c, dep, parts)
            out.append(''.join(parts))
        return out

    def validate(strs):
        if len(strs) != P:
            return None
        plowed = bytearray(n)
        mk = 0
        for s in strs:
            if s == '.':
                continue
            if not s or len(s) > 99000:
                return None
            c = dep
            cost = 0
            for ch in s:
                low = ch.lower()
                m = move.get((c, low))
                if m is None:
                    return None
                if ch != low:
                    cost += 2 * m[1]
                    if m[2] >= 0:
                        plowed[m[2]] = 1
                else:
                    cost += m[1]
                c = m[0]
            if c != dep:
                return None
            if cost > mk:
                mk = cost
        for e in range(n):
            if not plowed[e]:
                return None
        return mk

    def split(tr):
        nn = len(tr)
        Dd = D[dep]
        R = min(nn, 24)
        offs = sorted(set(int(nn * k / R) for k in range(R)))
        bestL = None
        bestT = None
        for off in offs:
            if time.time() > deadline:
                break
            t = tr[off:] + tr[:off]
            sd = [Dd[TS[x]] for x in t]
            ed = [Dd[TE[x]] for x in t]
            cc = [TC[x] for x in t]
            lk = [0] * nn
            for k in range(1, nn):
                lk[k] = D[TE[t[k - 1]]][TS[t[k]]]
            lo = 0
            for k in range(nn):
                v = sd[k] + cc[k] + ed[k]
                if v > lo:
                    lo = v
            hi = sd[0] + sum(cc) + sum(lk) + ed[nn - 1]
            if hi < lo:
                hi = lo
            while lo < hi:
                mid = (lo + hi) // 2
                c = 1
                cu = sd[0] + cc[0]
                for k in range(1, nn):
                    ext = cu + lk[k] + cc[k]
                    if ext + ed[k] <= mid:
                        cu = ext
                    else:
                        c += 1
                        if c > P:
                            break
                        cu = sd[k] + cc[k]
                if c <= P:
                    hi = mid
                else:
                    lo = mid + 1
            if bestL is None or lo < bestL:
                bestL = lo
                bestT = t
        if bestT is None:
            bestT = tr[:]
            bestL = 10 ** 12
        t = bestT
        L = bestL
        routes = [[t[0]]]
        cu = Dd[TS[t[0]]] + TC[t[0]]
        for k in range(1, nn):
            x = t[k]
            ext = cu + D[TE[t[k - 1]]][TS[x]] + TC[x]
            if ext + Dd[TE[x]] <= L:
                cu = ext
                routes[-1].append(x)
            else:
                routes.append([x])
                cu = Dd[TS[x]] + TC[x]
        while len(routes) > P:
            last = routes.pop()
            routes[-1].extend(last)
        while len(routes) < P:
            routes.append([])
        return routes

    base = [tour[:]] + [[] for _ in range(P - 1)]
    sol = base
    try:
        NBN = [None] * N
        for u in reqnodes:
            Du = D[u]
            srt = sorted(reqnodes, key=Du.__getitem__)
            lst = []
            seen = set()
            for w in srt:
                for e in inc[w]:
                    if e not in seen:
                        seen.add(e)
                        lst.append(e)
                if len(lst) >= 40:
                    break
            NBN[u] = lst
        KF = 16
        K = 10
        NBF = [None] * n
        NB = [None] * n
        for e in range(n):
            la = NBN[EA[e]]
            lb = NBN[EB[e]]
            seen = {e}
            lst = []
            lla = len(la)
            llb = len(lb)
            for k in range(max(lla, llb)):
                if k < lla:
                    f = la[k]
                    if f not in seen:
                        seen.add(f)
                        lst.append(f)
                if k < llb:
                    f = lb[k]
                    if f not in seen:
                        seen.add(f)
                        lst.append(f)
                if len(lst) >= KF:
                    break
            NBF[e] = lst[:KF]
            NB[e] = lst[:K]

        eng = Engine(n, D, TS, TE, TC, dep, NB, NBF, NBN)
        eng.set_routes([tour])
        order = list(range(n))
        random.shuffle(order)
        eng.ls(order, min(deadline, t0 + 0.3 * TL))
        tour2 = eng.routes[0][:]
        sol = [tour2[:]] + [[] for _ in range(P - 1)]
        routes = split(tour2)
        sol = [r[:] for r in routes]
        eng.set_routes(routes)
        random.shuffle(order)
        eng.ls(order, deadline)
        sol = [r[:] for r in eng.routes]
        best = eng.ils(deadline, t0)
        sol = [r[:] for r in best]
    except Exception:
        pass

    for s in (sol, base):
        try:
            strs = to_strings(s)
            mk = validate(strs)
            if mk is not None:
                return strs
        except Exception:
            pass
    return None


def emergency(P, dep, N, adj, EA, EB, ECH):
    par = [-1] * N
    pch = [''] * N
    seen = bytearray(N)
    seen[dep] = 1
    queue = [dep]
    qi = 0
    while qi < len(queue):
        u = queue[qi]
        qi += 1
        for (w, ln, ch) in adj[u]:
            if not seen[w]:
                seen[w] = 1
                par[w] = u
                pch[w] = ch
                queue.append(w)
    opp = {'n': 's', 's': 'n', 'e': 'w', 'w': 'e'}
    parts = [[] for _ in range(P)]
    for e in range(len(EA)):
        k = e % P
        x = EA[e]
        pt = []
        while x != dep:
            pt.append(pch[x])
            x = par[x]
        pt.reverse()
        back = [opp[c] for c in reversed(pt)]
        parts[k].extend(pt)
        parts[k].append(ECH[e][0])
        parts[k].append(ECH[e][1].lower())
        parts[k].extend(back)
    return [(''.join(p) if p else '.') for p in parts]


def solve(W, H, P, depx, depy, streets, t0):
    deadline = t0 + TL
    N = W * H
    dep = depy * W + depx
    sd = {}
    for (x1, y1, x2, y2, ln, rq) in streets:
        if not (0 <= x1 < W and 0 <= x2 < W and 0 <= y1 < H and 0 <= y2 < H):
            continue
        a = y1 * W + x1
        b = y2 * W + x2
        if a > b:
            a, b = b, a
        if b - a == 1 and y1 == y2:
            pass
        elif b - a == W and x1 == x2:
            pass
        else:
            continue
        key = (a, b)
        if key in sd:
            o = sd[key]
            sd[key] = (min(o[0], ln), 1 if (o[1] or rq) else 0)
        else:
            sd[key] = (ln, 1 if rq else 0)
    adj = [[] for _ in range(N)]
    move = {}
    EA = []
    EB = []
    EC = []
    ECH = []
    for (a, b), (ln, rq) in sd.items():
        if b - a == 1:
            cf = 'e'
            cb = 'w'
        else:
            cf = 'n'
            cb = 's'
        ridx = -1
        if rq:
            ridx = len(EA)
            EA.append(a)
            EB.append(b)
            EC.append(2 * ln)
            ECH.append((cf.upper(), cb.upper()))
        adj[a].append((b, ln, cf))
        adj[b].append((a, ln, cb))
        move[(a, cf)] = (b, ln, ridx)
        move[(b, cb)] = (a, ln, ridx)

    strs = None
    try:
        strs = pipeline(P, dep, N, adj, move, EA, EB, EC, ECH, t0, deadline)
    except Exception:
        strs = None
    if strs is None:
        try:
            strs = emergency(P, dep, N, adj, EA, EB, ECH)
        except Exception:
            strs = ['.'] * P
    return strs


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    sock = None
    tstart = time.time()
    while True:
        try:
            sock = socket.create_connection(('localhost', 7474))
            break
        except OSError:
            if time.time() - tstart > 9.0:
                sys.exit(1)
            time.sleep(0.05)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    sock.sendall((name + '\n').encode('ascii'))
    rf = sock.makefile('rb')
    while True:
        line = rf.readline()
        if not line:
            break
        parts = line.decode('ascii', 'replace').split()
        if not parts:
            continue
        if parts[0] == 'ROUND':
            t0 = time.time()
            try:
                rn = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                P = int(parts[4])
                dx = int(parts[5])
                dy = int(parts[6])
                S = int(parts[7])
            except Exception:
                continue
            streets = []
            eof = False
            for _ in range(S):
                l = rf.readline()
                if not l:
                    eof = True
                    break
                p = l.split()
                if len(p) >= 7 and p[0] == b'STREET':
                    try:
                        streets.append((int(p[1]), int(p[2]), int(p[3]),
                                        int(p[4]), int(p[5]), int(p[6])))
                    except Exception:
                        pass
            if eof:
                break
            try:
                strs = solve(W, H, P, dx, dy, streets, t0)
            except Exception:
                strs = ['.'] * P
            if strs is None or len(strs) != P:
                strs = ['.'] * P
            out = ''.join('ROUTE %d %d %s\n' % (rn, k, strs[k]) for k in range(P))
            try:
                sock.sendall(out.encode('ascii'))
            except Exception:
                break
        elif parts[0] == 'TOURNAMENT_END':
            break
        else:
            continue
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
