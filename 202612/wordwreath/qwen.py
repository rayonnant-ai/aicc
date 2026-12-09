# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude Opus 4.5
# WordWreath tournament bot.
#
# Model: words are edges of a digraph on k-grams (first(w) -> last(w)).
# Because joints must be distinct, a wreath is exactly a *simple directed cycle*
# in that graph (parallel edges collapse to the longest word).
# Strategy: max-weight node-disjoint cycle cover (auction assignment with
# epsilon-scaling + 2-swap polish) -> patch subtours into one cycle with
# minimum-loss 2-swaps (bucketed by integer loss) -> contracted-graph cycle
# splices when no direct swap exists -> gain insertions / relocations / swaps.
# Randomized restarts keep the best cycle found inside the time budget.

import os
import sys
import socket
import time
import random
from collections import deque

BUDGET = 16.0


def build_graph(k, words):
    nid = {}
    adj = []
    for idx in range(len(words)):
        w = words[idx]
        a = w[:k]
        b = w[-k:]
        ia = nid.get(a, -1)
        if ia < 0:
            ia = len(adj)
            nid[a] = ia
            adj.append({})
        ib = nid.get(b, -1)
        if ib < 0:
            ib = len(adj)
            nid[b] = ib
            adj.append({})
        d = adj[ia]
        L = len(w)
        cur = d.get(ib)
        if cur is None or cur[0] < L:
            d[ib] = (L, idx)
    return adj


def any_cycle(adj):
    n = len(adj)
    color = bytearray(n)
    for s in range(n):
        if color[s]:
            continue
        color[s] = 1
        stack = [(s, iter(adj[s]))]
        path = [s]
        while stack:
            u, it = stack[-1]
            adv = False
            for v in it:
                cv = color[v]
                if cv == 1:
                    i = path.index(v)
                    return path[i:]
                if cv == 0:
                    color[v] = 1
                    stack.append((v, iter(adj[v])))
                    path.append(v)
                    adv = True
                    break
            if not adv:
                color[u] = 2
                stack.pop()
                path.pop()
    return None


def scc(adj):
    n = len(adj)
    radj = [[] for _ in range(n)]
    for u in range(n):
        for v in adj[u]:
            radj[v].append(u)
    seen = bytearray(n)
    order = []
    for s in range(n):
        if seen[s]:
            continue
        seen[s] = 1
        stack = [(s, iter(adj[s]))]
        while stack:
            u, it = stack[-1]
            adv = False
            for v in it:
                if not seen[v]:
                    seen[v] = 1
                    stack.append((v, iter(adj[v])))
                    adv = True
                    break
            if not adv:
                order.append(u)
                stack.pop()
    comp = [-1] * n
    comps = []
    for s in reversed(order):
        if comp[s] >= 0:
            continue
        cid = len(comps)
        comp[s] = cid
        st = [s]
        lst = []
        while st:
            u = st.pop()
            lst.append(u)
            for v in radj[u]:
                if comp[v] < 0:
                    comp[v] = cid
                    st.append(v)
        comps.append(lst)
    return comps, comp


class Comp:
    __slots__ = ('n', 'A', 'WI', 'R', 'ub')

    def __init__(self, members, adj):
        n = len(members)
        loc = {}
        for i, u in enumerate(members):
            loc[u] = i
        A = [None] * n
        WI = [None] * n
        R = [[] for _ in range(n)]
        ub = 0
        for i, u in enumerate(members):
            du = {}
            dw = {}
            mx = 0
            for v, (w, idx) in adj[u].items():
                j = loc.get(v, -1)
                if j >= 0:
                    du[j] = w
                    dw[j] = idx
                    R[j].append(i)
                    if w > mx:
                        mx = w
            A[i] = du
            WI[i] = dw
            ub += mx
        self.n = n
        self.A = A
        self.WI = WI
        self.R = R
        self.ub = ub

    def cover(self, rng, perturb, deadline):
        n = self.n
        A = self.A
        opts = []
        maxw = 1
        for i in range(n):
            d = A[i]
            if perturb:
                o = [(j, w * 8 + rng.randrange(8)) for j, w in d.items()]
            else:
                o = list(d.items())
            if i not in d:
                o.append((i, 0))
            opts.append(o)
            for j, w in o:
                if w > maxw:
                    maxw = w
        price = [0.0] * n
        assign = None
        eps = maxw * 0.5
        while eps > 0.05:
            owner = [-1] * n
            asg = [-1] * n
            stack = list(range(n))
            rng.shuffle(stack)
            cnt = 0
            ok = True
            while stack:
                i = stack.pop()
                bv = -1e18
                bj = -1
                sv = -1e18
                for j, w in opts[i]:
                    val = w - price[j]
                    if val > bv:
                        sv = bv
                        bv = val
                        bj = j
                    elif val > sv:
                        sv = val
                if sv < -1e17:
                    sv = bv
                price[bj] += bv - sv + eps
                k = owner[bj]
                if k >= 0:
                    asg[k] = -1
                    stack.append(k)
                owner[bj] = i
                asg[i] = bj
                cnt += 1
                if not (cnt & 2047) and time.time() > deadline:
                    ok = False
                    break
            if ok:
                assign = asg
            else:
                break
            eps *= 0.25
        return assign

    def polish(self, assign, deadline):
        A = self.A
        n = self.n
        inv = [0] * n
        for i in range(n):
            inv[assign[i]] = i
        for _ in range(3):
            changed = False
            for i in range(n):
                j1 = assign[i]
                w1 = A[i].get(j1, 0)
                for j2, w2 in A[i].items():
                    if j2 == j1:
                        continue
                    i2 = inv[j2]
                    if i2 == i:
                        continue
                    w2cur = A[i2].get(j2, 0)
                    w1b = A[i2].get(j1)
                    if w1b is None:
                        if j1 == i2:
                            w1b = 0
                        else:
                            continue
                    if w2 + w1b > w1 + w2cur:
                        assign[i] = j2
                        assign[i2] = j1
                        inv[j2] = i
                        inv[j1] = i2
                        j1 = j2
                        w1 = w2
                        changed = True
            if not changed or time.time() > deadline:
                break

    def solve(self, assign, rng, deadline):
        n = self.n
        A = self.A
        R = self.R
        succ = assign[:]
        pred = [0] * n
        cw = [0] * n
        for i in range(n):
            j = succ[i]
            pred[j] = i
            if j != i or i in A[i]:
                cw[i] = A[i][j]
        cyc = [-1] * n
        mem = []
        real = []
        for i in range(n):
            if cyc[i] >= 0:
                continue
            c = len(mem)
            lst = []
            j = i
            while cyc[j] < 0:
                cyc[j] = c
                lst.append(j)
                j = succ[j]
            mem.append(lst)
            real.append(1 if cw[i] > 0 else 0)
        nreal = sum(real)
        if nreal == 0:
            return 0, None

        OFF = 40
        NB = 81
        buckets = [[] for _ in range(NB)]

        def merge2(u, v):
            b = succ[u]
            c = pred[v]
            succ[u] = v
            pred[v] = u
            cw[u] = A[u][v]
            succ[c] = b
            pred[b] = c
            cw[c] = A[c][b]
            cu = cyc[u]
            cv = cyc[v]
            if len(mem[cu]) < len(mem[cv]):
                cu, cv = cv, cu
            mc = mem[cv]
            for x in mc:
                cyc[x] = cu
            mem[cu].extend(mc)
            mem[cv] = []
            real[cu] = 1
            real[cv] = 0

        for u in range(n):
            cu = cyc[u]
            if not real[cu]:
                continue
            su = succ[u]
            cwu = cw[u]
            for v, wuv in A[u].items():
                cv = cyc[v]
                if cv == cu or not real[cv]:
                    continue
                c = pred[v]
                wcb = A[c].get(su)
                if wcb is None:
                    continue
                buckets[cwu + cw[c] - wuv - wcb + OFF].append((u, v))

        mi = 0
        while True:
            while mi < NB and not buckets[mi]:
                mi += 1
            if mi >= NB:
                break
            bl = buckets[mi]
            if rng is not None and len(bl) > 1:
                t = rng.randrange(len(bl))
                uv = bl[t]
                bl[t] = bl[-1]
                bl.pop()
            else:
                uv = bl.pop()
            u, v = uv
            cu = cyc[u]
            cv = cyc[v]
            if cu == cv or not real[cu] or not real[cv]:
                continue
            b = succ[u]
            c = pred[v]
            wcb = A[c].get(b)
            if wcb is None:
                continue
            li = cw[u] + cw[c] - A[u][v] - wcb + OFF
            if li != mi:
                buckets[li].append(uv)
                if li < mi:
                    mi = li
                continue
            merge2(u, v)
            nreal -= 1
            for x in (u, c):
                cx = cyc[x]
                sx = succ[x]
                cwx = cw[x]
                for y, wxy in A[x].items():
                    cy = cyc[y]
                    if cy == cx or not real[cy]:
                        continue
                    p = pred[y]
                    wps = A[p].get(sx)
                    if wps is None:
                        continue
                    buckets[cwx + cw[p] - wxy - wps + OFF].append((x, y))
            for x in (b, v):
                cx = cyc[x]
                px = pred[x]
                cwpx = cw[px]
                Apx = A[px]
                for p in R[x]:
                    cp = cyc[p]
                    if cp == cx or not real[cp]:
                        continue
                    sp = succ[p]
                    wpxs = Apx.get(sp)
                    if wpxs is None:
                        continue
                    buckets[cw[p] + cwpx - A[p][x] - wpxs + OFF].append((p, x))
            mi = 0
            if time.time() > deadline:
                break

        while nreal > 1:
            start = -1
            bl = -1
            for c in range(len(mem)):
                if real[c] and len(mem[c]) > bl:
                    bl = len(mem[c])
                    start = c
            if start < 0:
                break
            prev = {start: None}
            dq = deque([start])
            found = None
            while dq and found is None:
                C = dq.popleft()
                for u in mem[C]:
                    for v in A[u]:
                        D = cyc[v]
                        if D == C:
                            continue
                        if D == start:
                            found = (C, u, v)
                            break
                        if D not in prev:
                            prev[D] = (C, u, v)
                            dq.append(D)
                    if found is not None:
                        break
            if found is None:
                break
            edges = [(found[1], found[2])]
            C = found[0]
            while C != start:
                PC, u, v = prev[C]
                edges.append((u, v))
                C = PC
            for u, v in edges:
                succ[u] = v
                pred[v] = u
                cw[u] = A[u][v]
            ids = set(cyc[u] for u, v in edges)
            big = max(ids, key=lambda c: len(mem[c]))
            cr = 0
            for c in ids:
                cr += real[c]
                if c != big:
                    mc = mem[c]
                    for x in mc:
                        cyc[x] = big
                    mem[big].extend(mc)
                    mem[c] = []
                    real[c] = 0
            real[big] = 1
            nreal -= cr - 1
            if time.time() > deadline:
                break

        main = -1
        bl = -1
        for c in range(len(mem)):
            if real[c] and len(mem[c]) > bl:
                bl = len(mem[c])
                main = c
        if main < 0:
            return 0, None
        if nreal > 1:
            for c in range(len(mem)):
                if real[c] and c != main:
                    for x in mem[c]:
                        succ[x] = x
                        pred[x] = x
                        cw[x] = 0
                    real[c] = 0
            nreal = 1

        while time.time() < deadline:
            root = -1
            for i in range(n):
                if cw[i] > 0:
                    root = i
                    break
            if root < 0:
                break
            nodes = []
            u = root
            while True:
                nodes.append(u)
                u = succ[u]
                if u == root:
                    break
            improved = False

            for x in range(n):
                if cw[x] > 0:
                    continue
                Ax = A[x]
                for u in R[x]:
                    if cw[u] == 0:
                        continue
                    b = succ[u]
                    wxb = Ax.get(b)
                    if wxb is None:
                        continue
                    wux = A[u][x]
                    if wux + wxb > cw[u]:
                        succ[u] = x
                        pred[x] = u
                        cw[u] = wux
                        succ[x] = b
                        pred[b] = x
                        cw[x] = wxb
                        nodes.append(x)
                        improved = True
                        break

            for L in (1, 2):
                for x in nodes:
                    if cw[x] == 0:
                        continue
                    z = x
                    ok = True
                    for _ in range(L - 1):
                        z = succ[z]
                        if z == x:
                            ok = False
                            break
                    if not ok:
                        continue
                    a = pred[x]
                    b = succ[z]
                    if a == z or b == x:
                        continue
                    wab = A[a].get(b)
                    if wab is None:
                        continue
                    base = cw[a] + cw[z] - wab
                    Az = A[z]
                    bestg = 0
                    bestc = -1
                    bestd = -1
                    bestwd = 0
                    for c in R[x]:
                        if cw[c] == 0 or c == a or c == x or c == z:
                            continue
                        d = succ[c]
                        if d == x or d == z:
                            continue
                        wzd = Az.get(d)
                        if wzd is None:
                            continue
                        g = A[c][x] + wzd - base - cw[c]
                        if g > bestg:
                            bestg = g
                            bestc = c
                            bestd = d
                            bestwd = wzd
                    if bestg > 0:
                        c = bestc
                        d = bestd
                        wcx = A[c][x]
                        succ[a] = b
                        pred[b] = a
                        cw[a] = wab
                        succ[c] = x
                        pred[x] = c
                        cw[c] = wcx
                        succ[z] = d
                        pred[d] = z
                        cw[z] = bestwd
                        improved = True
                if time.time() > deadline:
                    break

            for y in range(n):
                if cw[y] > 0:
                    continue
                Ay = A[y]
                for a in R[y]:
                    if cw[a] == 0:
                        continue
                    x = succ[a]
                    if x == a:
                        continue
                    b = succ[x]
                    if b == a:
                        continue
                    wyb = Ay.get(b)
                    if wyb is None:
                        continue
                    way = A[a][y]
                    if way + wyb > cw[a] + cw[x]:
                        succ[a] = y
                        pred[y] = a
                        cw[a] = way
                        succ[y] = b
                        pred[b] = y
                        cw[y] = wyb
                        succ[x] = x
                        pred[x] = x
                        cw[x] = 0
                        nodes.append(y)
                        improved = True
                        break

            unc = [x for x in range(n) if cw[x] == 0]
            if 0 < len(unc) <= 250 and time.time() < deadline:
                for x in unc:
                    if cw[x] > 0:
                        continue
                    Ax = A[x]
                    cand = [(y, wxy) for y, wxy in Ax.items()
                            if cw[y] == 0 and y != x]
                    if not cand:
                        continue
                    ins = [u for u in R[x] if cw[u] > 0]
                    if not ins:
                        continue
                    done = False
                    for y, wxy in cand:
                        Ay = A[y]
                        for u in ins:
                            b = succ[u]
                            wyb = Ay.get(b)
                            if wyb is None:
                                continue
                            wux = A[u][x]
                            if wux + wxy + wyb > cw[u]:
                                succ[u] = x
                                pred[x] = u
                                cw[u] = wux
                                succ[x] = y
                                pred[y] = x
                                cw[x] = wxy
                                succ[y] = b
                                pred[b] = y
                                cw[y] = wyb
                                nodes.append(x)
                                nodes.append(y)
                                improved = True
                                done = True
                                break
                        if done:
                            break

            if not improved:
                break

        root = -1
        for i in range(n):
            if cw[i] > 0:
                root = i
                break
        if root < 0:
            return 0, None
        WI = self.WI
        total = 0
        order = []
        u = root
        while True:
            v = succ[u]
            e = WI[u].get(v)
            if e is None:
                return 0, None
            order.append(e)
            total += cw[u]
            u = v
            if u == root:
                break
        return total, order


def solve_comp(cs, deadline, rng, best_score):
    best = best_score
    border = None
    attempt = 0
    while attempt < 12:
        now = time.time()
        if now >= deadline - 0.3:
            break
        assign = cs.cover(rng, attempt > 0, min(deadline, now + 5.0))
        if assign is None:
            break
        cs.polish(assign, min(deadline, time.time() + 1.0))
        cwt = 0
        A = cs.A
        for i in range(cs.n):
            j = assign[i]
            if j != i or i in A[i]:
                cwt += A[i][j]
        if best >= cwt and attempt >= 2:
            break
        runs = 5 if attempt == 0 else 3
        for r in range(runs):
            now = time.time()
            if now >= deadline - 0.2:
                break
            sub = min(deadline, now + 1.8)
            s, o = cs.solve(assign, None if (attempt == 0 and r == 0) else rng, sub)
            if s > best and o:
                best = s
                border = o
            if best >= cs.ub:
                return best, border
        attempt += 1
    return best, border


def validate(order, words, k):
    if not order:
        return False
    seen = set()
    joints = set()
    first = None
    prev_last = None
    for idx in order:
        if idx in seen:
            return False
        seen.add(idx)
        w = words[idx]
        f = w[:k]
        l = w[-k:]
        if first is None:
            first = f
        elif prev_last != f:
            return False
        if l in joints:
            return False
        joints.add(l)
        prev_last = l
    return prev_last == first


def compute(k, words, deadline, rng):
    adj = build_graph(k, words)
    best_order = None
    best_score = 0
    fb = any_cycle(adj)
    if fb:
        order = []
        s = 0
        L = len(fb)
        good = True
        for i in range(L):
            u = fb[i]
            v = fb[(i + 1) % L]
            e = adj[u].get(v)
            if e is None:
                good = False
                break
            order.append(e[1])
            s += e[0]
        if good and order:
            best_order = order
            best_score = s
    try:
        comps, comp = scc(adj)
        infos = []
        for cid, mem in enumerate(comps):
            ub = 0
            for u in mem:
                mx = 0
                for v, (w, idx) in adj[u].items():
                    if comp[v] == cid and w > mx:
                        mx = w
                ub += mx
            if ub > 0:
                infos.append((ub, cid, mem))
        infos.sort(key=lambda t: -t[0])
        for t in infos:
            ub, cid, mem = t
            if ub <= best_score:
                break
            if time.time() >= deadline - 0.25:
                break
            cs = Comp(mem, adj)
            s, o = solve_comp(cs, deadline, rng, best_score)
            if s > best_score and o:
                best_score = s
                best_order = o
    except Exception:
        pass
    if best_order is not None and validate(best_order, words, k):
        return best_order
    if fb and best_order is not None:
        pass
    return best_order if best_order is not None else []


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    f = sock.makefile('rb')
    try:
        sock.sendall(name.encode('ascii') + b'\n')
    except Exception:
        sys.exit(1)
    rng = random.Random(987654321)
    readline = f.readline
    while True:
        line = readline()
        if not line:
            break
        line = line.rstrip(b'\n')
        if line == b'TOURNAMENT_END':
            break
        if not line.startswith(b'ROUND'):
            continue
        parts = line.split()
        if len(parts) < 4:
            continue
        k = int(parts[2])
        N = int(parts[3])
        words = []
        ap = words.append
        for _ in range(N):
            w = readline()
            if w.endswith(b'\n'):
                w = w[:-1]
            ap(w)
        t0 = time.time()
        deadline = t0 + BUDGET
        try:
            order = compute(k, words, deadline, rng)
        except Exception:
            order = []
        if not order:
            fb = None
            for w in words:
                if w[:k] == w[-k:]:
                    fb = w
                    break
            if fb is not None:
                payload = fb + b'\nEND\n'
            else:
                payload = b'END\n'
        else:
            payload = b'\n'.join([words[i] for i in order]) + b'\nEND\n'
        try:
            sock.sendall(payload)
        except Exception:
            break
        r1 = readline()
        if not r1:
            break
        r2 = readline()
        if not r2:
            break
    try:
        f.close()
    except Exception:
        pass
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
