# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude (Anthropic) — SnowplowRoutes tournament bot
import os
import sys
import socket
import time
import math
import random
from heapq import heappush, heappop, heapify
from bisect import bisect_right

INF = 1 << 60
FLIP = {'n': 's', 's': 'n', 'e': 'w', 'w': 'e'}


def dchar(a, b, W):
    d = b - a
    if d == 1:
        return 'e'
    if d == -1:
        return 'w'
    if d == W:
        return 'n'
    return 's'


class Problem:
    def __init__(self, W, H, P, dx, dy, streets):
        self.W = W
        self.H = H
        self.P = P
        n = W * H
        self.n = n
        depot = dy * W + dx
        self.depot = depot
        adjw = [[] for _ in range(n)]
        adjf = [[] for _ in range(n)]
        eu = []
        ev = []
        el = []
        req = []
        emap = {}
        for (x1, y1, x2, y2, L, r) in streets:
            u = y1 * W + x1
            v = y2 * W + x2
            eid = len(eu)
            eu.append(u)
            ev.append(v)
            el.append(L)
            adjw[u].append((v, L))
            adjw[v].append((u, L))
            adjf[u].append((v, L, eid))
            adjf[v].append((u, L, eid))
            emap[(u, v)] = (L, eid)
            emap[(v, u)] = (L, eid)
            if r:
                req.append(eid)
        self.adjw = adjw
        self.adjf = adjf
        self.eu = eu
        self.ev = ev
        self.el = el
        self.emap = emap
        self.req = req
        self.reqset = set(req)
        R = len(req)
        self.R = R
        self.ru = [eu[e] for e in req]
        self.rv = [ev[e] for e in req]
        self.rl = [el[e] for e in req]
        vreq = [[] for _ in range(n)]
        for i, e in enumerate(req):
            vreq[eu[e]].append(i)
            vreq[ev[e]].append(i)
        self.vreq = vreq
        self.delta = {'N': W, 'n': W, 'S': -W, 's': -W,
                      'E': 1, 'e': 1, 'W': -1, 'w': -1}
        self.D = {}
        self.dd = None
        self.mcache = {}
        self.rng = random.Random(987654321)

    # ---------------- shortest paths ----------------
    def dijkstra(self, src):
        n = self.n
        adjw = self.adjw
        dist = [INF] * n
        dist[src] = 0
        h = [(0, src)]
        push = heappush
        pop = heappop
        while h:
            d, v = pop(h)
            if d > dist[v]:
                continue
            for u, w in adjw[v]:
                nd = d + w
                if nd < dist[u]:
                    dist[u] = nd
                    push(h, (nd, u))
        return dist

    def path_to_depot(self, v):
        dd = self.dd
        W = self.W
        adjw = self.adjw
        depot = self.depot
        cur = v
        out = []
        guard = 0
        while cur != depot:
            guard += 1
            if guard > self.n + 5:
                break
            dc = dd[cur]
            for (u, w) in adjw[cur]:
                if w + dd[u] == dc:
                    out.append(dchar(cur, u, W))
                    cur = u
                    break
            else:
                break
        return out

    def path_from_depot(self, v):
        p = self.path_to_depot(v)
        return [FLIP[c] for c in reversed(p)]

    def path_between(self, a, b):
        if a == b:
            return []
        Db = self.D.get(b)
        if Db is None:
            return self.path_to_depot(a) + self.path_from_depot(b)
        W = self.W
        adjw = self.adjw
        cur = a
        out = []
        guard = 0
        while cur != b:
            guard += 1
            if guard > self.n + 5:
                break
            dc = Db[cur]
            for (u, w) in adjw[cur]:
                if w + Db[u] == dc:
                    out.append(dchar(cur, u, W))
                    cur = u
                    break
            else:
                break
        return out

    def path_edges(self, a, b):
        if a == b:
            return []
        Db = self.D[b]
        adjf = self.adjf
        cur = a
        out = []
        guard = 0
        while cur != b:
            guard += 1
            if guard > self.n + 5:
                break
            dc = Db[cur]
            for (u, w, eid) in adjf[cur]:
                if w + Db[u] == dc:
                    out.append(eid)
                    cur = u
                    break
            else:
                break
        return out

    # ---------------- connecting components ----------------
    def connect(self, comps):
        n = self.n
        adjf = self.adjf
        eu = self.eu
        ev = self.ev
        el = self.el
        nc = len(comps)
        dm = [INF] * n
        src = [-1] * n
        pv = [-1] * n
        pe = [-1] * n
        h = []
        for ci, comp in enumerate(comps):
            for v in comp:
                dm[v] = 0
                src[v] = ci
                h.append((0, v))
        heapify(h)
        push = heappush
        pop = heappop
        while h:
            d, v = pop(h)
            if d > dm[v]:
                continue
            sv = src[v]
            for u, w, eid in adjf[v]:
                nd = d + w
                if nd < dm[u]:
                    dm[u] = nd
                    src[u] = sv
                    pv[u] = v
                    pe[u] = eid
                    push(h, (nd, u))
        cands = []
        for eid in range(len(eu)):
            a = src[eu[eid]]
            b = src[ev[eid]]
            if a != b and a >= 0 and b >= 0:
                cands.append((dm[eu[eid]] + el[eid] + dm[ev[eid]], a, b, eid))
        cands.sort()
        cp = list(range(nc))

        def find(x):
            while cp[x] != x:
                cp[x] = cp[cp[x]]
                x = cp[x]
            return x

        cost = 0
        eids = []
        used = 0
        for w, a, b, eid in cands:
            ra = find(a)
            rb = find(b)
            if ra == rb:
                continue
            cp[ra] = rb
            used += 1
            cost += w
            eids.append(eid)
            x = eu[eid]
            while pv[x] >= 0:
                eids.append(pe[x])
                x = pv[x]
            x = ev[eid]
            while pv[x] >= 0:
                eids.append(pe[x])
                x = pv[x]
            if used == nc - 1:
                break
        return cost, eids

    # ---------------- matching ----------------
    def _match_once(self, order, npass):
        D = self.D
        rem = list(order)
        pairs = []
        while rem:
            u = rem.pop()
            row = D[u]
            b = min(rem, key=row.__getitem__)
            rem.remove(b)
            pairs.append((u, b))
        mm = len(pairs)
        for _ in range(npass):
            improved = False
            for i in range(mm - 1):
                a, b = pairs[i]
                Da = D[a]
                Db = D[b]
                ab = Da[b]
                for j in range(i + 1, mm):
                    c, d = pairs[j]
                    s = ab + D[c][d]
                    if Da[c] + Db[d] < s:
                        pairs[i] = (a, c)
                        pairs[j] = (b, d)
                        b = c
                        Db = D[b]
                        ab = Da[b]
                        improved = True
                    elif Da[d] + Db[c] < s:
                        pairs[i] = (a, d)
                        pairs[j] = (b, c)
                        b = d
                        Db = D[b]
                        ab = Da[b]
                        improved = True
            if not improved:
                break
        cost = 0
        for a, b in pairs:
            cost += D[a][b]
        return cost, pairs

    def match(self, odd, quality=1):
        if not odd:
            return (0, [], 2)
        key = frozenset(odd)
        r = self.mcache.get(key)
        if r is not None and (quality < 2 or r[2] >= 2):
            return r
        D = self.D
        m = len(odd)
        if m == 2:
            a, b = odd
            res = [D[a][b], [(a, b)], 2]
        else:
            base = sorted(odd)
            npass = 5 if quality < 2 else 14
            cost, pairs = self._match_once(base, npass)
            if quality >= 2 and m >= 6:
                rng = self.rng
                for _ in range(2):
                    o = base[:]
                    rng.shuffle(o)
                    c2, p2 = self._match_once(o, npass)
                    if c2 < cost:
                        cost, pairs = c2, p2
            res = [cost, pairs, quality]
        if len(self.mcache) > 30000:
            self.mcache.clear()
        self.mcache[key] = res
        return res

    # ---------------- rural postman plan for one plow ----------------
    def plan(self, S, want=False, quality=1):
        if not S:
            return (0, []) if want else 0
        ru = self.ru
        rv = self.rv
        rl = self.rl
        deg = {}
        radj = {}
        total = 0
        for i in S:
            u = ru[i]
            v = rv[i]
            total += rl[i] + rl[i]
            deg[u] = deg.get(u, 0) + 1
            deg[v] = deg.get(v, 0) + 1
            if u in radj:
                radj[u].append(v)
            else:
                radj[u] = [v]
            if v in radj:
                radj[v].append(u)
            else:
                radj[v] = [u]
        depot = self.depot
        dh = []
        connected = False
        if depot in deg:
            seen = {depot}
            st = [depot]
            while st:
                x = st.pop()
                for y in radj[x]:
                    if y not in seen:
                        seen.add(y)
                        st.append(y)
            if len(seen) == len(deg):
                connected = True
        if not connected:
            seen = set()
            comps = []
            for v0 in deg:
                if v0 in seen:
                    continue
                seen.add(v0)
                st = [v0]
                comp = []
                while st:
                    x = st.pop()
                    comp.append(x)
                    for y in radj[x]:
                        if y not in seen:
                            seen.add(y)
                            st.append(y)
                comps.append(comp)
            if depot not in deg:
                comps.append([depot])
                deg[depot] = 0
            if len(comps) > 1:
                cc, ce = self.connect(comps)
                total += cc
                dh.extend(ce)
                eu = self.eu
                ev = self.ev
                for eid in ce:
                    a = eu[eid]
                    b = ev[eid]
                    deg[a] = deg.get(a, 0) + 1
                    deg[b] = deg.get(b, 0) + 1
        odd = [v for v in deg if deg[v] & 1]
        res = self.match(odd, quality)
        total += res[0]
        if want:
            for a, b in res[1]:
                dh.extend(self.path_edges(a, b))
            return total, dh
        return total

    # ---------------- euler tour machinery ----------------
    def make_inst(self, S, dh):
        ru = self.ru
        rv = self.rv
        rl = self.rl
        req = self.req
        eu = self.eu
        ev = self.ev
        el = self.el
        inst = []
        for i in sorted(S):
            inst.append((ru[i], rv[i], 2 * rl[i], True, req[i], i))
        for eid in dh:
            inst.append((eu[eid], ev[eid], el[eid], False, eid, -1))
        return inst

    def build_adj(self, inst):
        adj = [[] for _ in range(self.n)]
        for k, t in enumerate(inst):
            adj[t[0]].append(k)
            adj[t[1]].append(k)
        return adj

    def connected_inst(self, inst, removed):
        adj = {}
        for k, t in enumerate(inst):
            if k in removed:
                continue
            u = t[0]
            v = t[1]
            if u in adj:
                adj[u].append(v)
            else:
                adj[u] = [v]
            if v in adj:
                adj[v].append(u)
            else:
                adj[v] = [u]
        if not adj:
            return True
        d = self.depot
        if d not in adj:
            return False
        seen = {d}
        st = [d]
        while st:
            x = st.pop()
            for y in adj[x]:
                if y not in seen:
                    seen.add(y)
                    st.append(y)
        return len(seen) == len(adj)

    def cleanup(self, inst):
        dh = {}
        for k, t in enumerate(inst):
            if not t[3]:
                dh.setdefault(t[4], []).append(k)
        removed = set()
        for eid, ks in dh.items():
            while len(ks) >= 2:
                a = ks.pop()
                b = ks.pop()
                removed.add(a)
                removed.add(b)
                if not self.connected_inst(inst, removed):
                    removed.discard(a)
                    removed.discard(b)
                    ks.append(a)
                    ks.append(b)
                    break
        if removed:
            return [t for k, t in enumerate(inst) if k not in removed]
        return inst

    def euler_order(self, adj, inst, shuffle):
        n = self.n
        if shuffle:
            rng = self.rng
            for a in adj:
                if len(a) > 1:
                    rng.shuffle(a)
        m = len(inst)
        used = bytearray(m)
        ptr = [0] * n
        stack = [(self.depot, -1)]
        out = []
        while stack:
            v, inc = stack[-1]
            av = adj[v]
            p = ptr[v]
            la = len(av)
            nxt = -1
            while p < la:
                k = av[p]
                p += 1
                if not used[k]:
                    used[k] = 1
                    nxt = k
                    break
            ptr[v] = p
            if nxt >= 0:
                t = inst[nxt]
                w = t[1] if t[0] == v else t[0]
                stack.append((w, nxt))
            else:
                stack.pop()
                if inc >= 0:
                    out.append((inc, stack[-1][0], v))
        out.reverse()
        return out

    def moves_of(self, order, inst):
        W = self.W
        out = []
        for k, frm, to in order:
            ch = dchar(frm, to, W)
            if inst[k][3]:
                ch = ch.upper()
            out.append(ch)
        return out

    # ---------------- tour splitting ----------------
    def split_tour(self, order, inst):
        P = self.P
        dd = self.dd
        nv = len(order) + 1
        pref = [0] * nv
        dv = [0] * nv
        verts = [0] * nv
        verts[0] = self.depot
        c = 0
        for idx in range(len(order)):
            k, frm, to = order[idx]
            c += inst[k][2]
            pref[idx + 1] = c
            verts[idx + 1] = to
            dv[idx + 1] = dd[to]
        C = c
        g = [pref[i] + dv[i] for i in range(nv)]
        suf = [0] * nv
        mn = INF
        for i in range(nv - 1, -1, -1):
            if g[i] < mn:
                mn = g[i]
            suf[i] = mn
        lo = C // P
        hi = C
        last = nv - 1
        while lo < hi:
            mid = (lo + hi) // 2
            s = 0
            ok = False
            for _ in range(P):
                thr = mid + pref[s] - dv[s]
                e = bisect_right(suf, thr) - 1
                if e >= last:
                    ok = True
                    break
                if e <= s:
                    break
                s = e
            if ok:
                hi = mid
            else:
                lo = mid + 1
        T = lo
        segs = []
        s = 0
        for _ in range(P):
            if s >= last:
                break
            thr = T + pref[s] - dv[s]
            e = bisect_right(suf, thr) - 1
            if e <= s:
                e = s + 1
            segs.append((s, e))
            s = e
        return T, segs, verts, pref, dv

    def routes_from_split(self, order, inst, segs, verts):
        routes = []
        for (s, e) in segs:
            if e <= s:
                routes.append('.')
                continue
            mv = self.path_from_depot(verts[s])
            mv.extend(self.moves_of(order[s:e], inst))
            mv.extend(self.path_to_depot(verts[e]))
            routes.append(''.join(mv) if mv else '.')
        while len(routes) < self.P:
            routes.append('.')
        return routes[:self.P]

    def routes_from_groups(self, groups, quality=2):
        routes = []
        for g in groups:
            if not g:
                routes.append('.')
                continue
            cost, dh = self.plan(g, True, quality)
            inst = self.make_inst(g, dh)
            inst = self.cleanup(inst)
            adj = self.build_adj(inst)
            order = self.euler_order(adj, inst, False)
            mv = self.moves_of(order, inst)
            routes.append(''.join(mv) if mv else '.')
        return routes

    # ---------------- validation ----------------
    def check(self, routes):
        if routes is None or len(routes) != self.P:
            return None
        emap = self.emap
        depot = self.depot
        delta = self.delta
        plowed = set()
        costs = []
        for mv in routes:
            if len(mv) > 100000:
                return None
            if mv == '.':
                costs.append(0)
                continue
            if not mv:
                return None
            cur = depot
            c = 0
            for ch in mv:
                d = delta.get(ch)
                if d is None:
                    return None
                nxt = cur + d
                e = emap.get((cur, nxt))
                if e is None:
                    return None
                L, eid = e
                if ch in 'NESW':
                    c += 2 * L
                    plowed.add(eid)
                else:
                    c += L
                cur = nxt
            if cur != depot:
                return None
            costs.append(c)
        if not self.reqset.issubset(plowed):
            return None
        return costs

    def naive(self):
        P = self.P
        W = self.W
        parts = [[] for _ in range(P)]
        cur = [self.depot] * P
        for i in range(self.R):
            k = i % P
            u = self.ru[i]
            v = self.rv[i]
            parts[k].extend(self.path_between(cur[k], u))
            parts[k].append(dchar(u, v, W).upper())
            cur[k] = v
        for k in range(P):
            parts[k].extend(self.path_between(cur[k], self.depot))
        return [''.join(p) if p else '.' for p in parts]

    # ---------------- initial partitions ----------------
    def sweep_keys(self):
        W = self.W
        ru = self.ru
        rv = self.rv
        R = self.R
        mx = [((ru[i] % W) + (rv[i] % W)) * 0.5 for i in range(R)]
        my = [((ru[i] // W) + (rv[i] // W)) * 0.5 for i in range(R)]
        dxp = self.depot % W
        dyp = self.depot // W
        ang = [math.atan2(my[i] - dyp, mx[i] - dxp) for i in range(R)]
        keys = []
        keys.append([mx[i] * 100 + my[i] for i in range(R)])
        keys.append([my[i] * 100 + mx[i] for i in range(R)])
        keys.append([(mx[i] + my[i]) * 100 + mx[i] for i in range(R)])
        keys.append([(mx[i] - my[i]) * 100 + mx[i] for i in range(R)])
        for off in (0.0, 1.5708, 3.1416, 4.7124):
            keys.append([(ang[i] + off) % 6.283185307 for i in range(R)])
        return keys

    def sweep(self, keys):
        P = self.P
        R = self.R
        rl = self.rl
        idx = sorted(range(R), key=lambda i: keys[i])
        tot = 0
        for i in idx:
            tot += 2 * rl[i]
        assign = [0] * R
        cum = 0
        k = 0
        for i in idx:
            w = 2 * rl[i]
            mid = cum + w * 0.5
            while k < P - 1 and mid * P > tot * (k + 1):
                k += 1
            assign[i] = k
            cum += w
        return assign

    # ---------------- local search ----------------
    def improve(self, assign, tlimit):
        P = self.P
        rng = self.rng
        ru = self.ru
        rv = self.rv
        vreq = self.vreq
        plan = self.plan
        mono = time.monotonic
        groups = [set() for _ in range(P)]
        for i, j in enumerate(assign):
            groups[j].add(i)
        costs = [plan(g) for g in groups]
        obj = (max(costs), sum(costs))
        best_obj = obj
        best_assign = assign[:]
        stall = 0
        rngp = range(P)
        while mono() < tlimit:
            i = max(rngp, key=lambda k: costs[k])
            if costs[i] == 0:
                break
            gi = groups[i]
            adjc = set()
            for e in gi:
                for v in (ru[e], rv[e]):
                    for f in vreq[v]:
                        j = assign[f]
                        if j != i:
                            adjc.add((e, j))
            cl = list(adjc)
            rng.shuffle(cl)
            cl.sort(key=lambda t: costs[t[1]])
            if len(cl) < 12:
                jmin = min(rngp, key=lambda k: costs[k])
                if jmin != i:
                    extra = [(e, jmin) for e in gi]
                    rng.shuffle(extra)
                    cl.extend(extra[:12])
            found = False
            tried = 0
            for (e, j) in cl:
                if tried >= 45:
                    break
                tried += 1
                gj = groups[j]
                gi.remove(e)
                gj.add(e)
                ci = plan(gi)
                cj = plan(gj)
                mx = 0
                sm = 0
                for k in rngp:
                    c = ci if k == i else (cj if k == j else costs[k])
                    sm += c
                    if c > mx:
                        mx = c
                no = (mx, sm)
                if no < obj:
                    costs[i] = ci
                    costs[j] = cj
                    obj = no
                    assign[e] = j
                    found = True
                    if no < best_obj:
                        best_obj = no
                        best_assign = assign[:]
                        stall = 0
                    break
                gi.add(e)
                gj.remove(e)
            if found:
                continue
            sw = []
            for e in gi:
                for v in (ru[e], rv[e]):
                    for f in vreq[v]:
                        j = assign[f]
                        if j != i:
                            sw.append((e, f, j))
            rng.shuffle(sw)
            tried = 0
            for (e, f, j) in sw:
                if tried >= 30:
                    break
                tried += 1
                gj = groups[j]
                gi.remove(e)
                gj.add(e)
                gj.remove(f)
                gi.add(f)
                ci = plan(gi)
                cj = plan(gj)
                mx = 0
                sm = 0
                for k in rngp:
                    c = ci if k == i else (cj if k == j else costs[k])
                    sm += c
                    if c > mx:
                        mx = c
                no = (mx, sm)
                if no < obj:
                    costs[i] = ci
                    costs[j] = cj
                    obj = no
                    assign[e] = j
                    assign[f] = i
                    found = True
                    if no < best_obj:
                        best_obj = no
                        best_assign = assign[:]
                        stall = 0
                    break
                gi.add(e)
                gj.remove(e)
                gj.add(f)
                gi.remove(f)
            if found:
                continue
            stall += 1
            if stall >= 8:
                assign = best_assign[:]
                groups = [set() for _ in range(P)]
                for a, b in enumerate(assign):
                    groups[b].add(a)
                costs = [plan(g) for g in groups]
                obj = (max(costs), sum(costs))
                stall = 0
            for _ in range(rng.randint(1, 3)):
                ii = rng.randrange(P)
                if not groups[ii]:
                    continue
                lst = sorted(groups[ii])
                e = lst[rng.randrange(len(lst))]
                nbrs = set()
                for v in (ru[e], rv[e]):
                    for f in vreq[v]:
                        if assign[f] != ii:
                            nbrs.add(assign[f])
                if not nbrs:
                    continue
                nl = sorted(nbrs)
                jj = nl[rng.randrange(len(nl))]
                groups[ii].remove(e)
                groups[jj].add(e)
                assign[e] = jj
            costs = [plan(g) for g in groups]
            obj = (max(costs), sum(costs))
            if obj < best_obj:
                best_obj = obj
                best_assign = assign[:]
        return best_obj, best_assign

    # ---------------- driver ----------------
    def run(self, t0):
        P = self.P
        R = self.R
        mono = time.monotonic
        if R == 0:
            return ['.'] * P
        nodes = set(self.ru)
        nodes.update(self.rv)
        nodes.add(self.depot)
        for v in sorted(nodes):
            self.D[v] = self.dijkstra(v)
        self.dd = self.D[self.depot]
        cands = []
        base = self.naive()
        cands.append(base)
        allset = set(range(R))
        C, dh = self.plan(allset, True, 2)
        inst = self.make_inst(allset, dh)
        inst = self.cleanup(inst)
        adj = self.build_adj(inst)
        bestT = INF
        bestorder = None
        bestsegs = None
        bestverts = None
        bestpref = None
        bestdv = None
        tour_end = t0 + 8.5
        stall = 0
        trials = 0
        while trials < 600 and (trials == 0 or mono() < tour_end):
            order = self.euler_order(adj, inst, trials > 0)
            T, segs, verts, pref, dv = self.split_tour(order, inst)
            if T < bestT:
                bestT = T
                bestorder = order
                bestsegs = segs
                bestverts = verts
                bestpref = pref
                bestdv = dv
                stall = 0
            else:
                stall += 1
            trials += 1
            if stall > 220:
                break
        split_routes = self.routes_from_split(bestorder, inst, bestsegs, bestverts)
        cands.append(split_routes)
        groups = [set() for _ in range(P)]
        for k, (s, e) in enumerate(bestsegs):
            for idx in range(s, e):
                t = inst[bestorder[idx][0]]
                if t[3]:
                    groups[k].add(t[5])
        hyb = []
        for k in range(P):
            if not groups[k]:
                hyb.append('.')
                continue
            c2 = self.plan(groups[k])
            s, e = bestsegs[k]
            segc = bestpref[e] - bestpref[s] + bestdv[s] + bestdv[e]
            if c2 < segc:
                hyb.append(self.routes_from_groups([groups[k]], 2)[0])
            else:
                hyb.append(split_routes[k])
        cands.append(hyb)
        starts = []
        a0 = [0] * R
        for k in range(P):
            for i in groups[k]:
                a0[i] = k
        starts.append(a0)
        for key in self.sweep_keys():
            if mono() > t0 + 12.0:
                break
            starts.append(self.sweep(key))
        best_assign = None
        best_obj = None
        for a in starts:
            gs = [set() for _ in range(P)]
            for i, j in enumerate(a):
                gs[j].add(i)
            cs = [self.plan(g) for g in gs]
            o = (max(cs), sum(cs))
            if best_obj is None or o < best_obj:
                best_obj = o
                best_assign = a
        ls_end = t0 + 23.5
        if mono() < ls_end and best_assign is not None:
            bo, ba = self.improve(best_assign[:], ls_end)
            gs = [set() for _ in range(P)]
            for i, j in enumerate(ba):
                gs[j].add(i)
            cands.append(self.routes_from_groups(gs, 2))
        best = None
        bestms = INF
        for r in cands:
            chk = self.check(r)
            if chk is None:
                continue
            m = max(chk)
            if m < bestms:
                bestms = m
                best = r
        if best is None:
            best = base
        return best


def emergency(W, H, P, dx, dy, streets):
    n = W * H
    depot = dy * W + dx
    adj = [[] for _ in range(n)]
    for (x1, y1, x2, y2, L, r) in streets:
        u = y1 * W + x1
        v = y2 * W + x2
        adj[u].append(v)
        adj[v].append(u)
    par = [-1] * n
    par[depot] = depot
    order = [depot]
    head = 0
    while head < len(order):
        x = order[head]
        head += 1
        for y in adj[x]:
            if par[y] < 0:
                par[y] = x
                order.append(y)

    def path(a, b):
        # a -> depot -> b using BFS tree
        up = []
        cur = a
        guard = 0
        while cur != depot and guard < n + 5:
            p = par[cur]
            if p < 0:
                break
            up.append(dchar(cur, p, W))
            cur = p
            guard += 1
        down = []
        cur = b
        guard = 0
        while cur != depot and guard < n + 5:
            p = par[cur]
            if p < 0:
                break
            down.append(dchar(p, cur, W))
            cur = p
            guard += 1
        down.reverse()
        return up + down

    parts = [[] for _ in range(P)]
    cur = [depot] * P
    k = 0
    for (x1, y1, x2, y2, L, r) in streets:
        if not r:
            continue
        u = y1 * W + x1
        v = y2 * W + x2
        idx = k % P
        k += 1
        parts[idx].extend(path(cur[idx], u))
        parts[idx].append(dchar(u, v, W).upper())
        cur[idx] = v
    for i in range(P):
        parts[i].extend(path(cur[i], depot))
    return [''.join(p) if p else '.' for p in parts]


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
    try:
        s.sendall((name + '\n').encode('ascii'))
    except OSError:
        sys.exit(1)
    f = s.makefile('rb')
    while True:
        line = f.readline()
        if not line:
            break
        parts = line.split()
        if not parts:
            continue
        cmd = parts[0]
        if cmd == b'ROUND':
            t0 = time.monotonic()
            try:
                rn = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                P = int(parts[4])
                dx = int(parts[5])
                dy = int(parts[6])
                S = int(parts[7])
            except (IndexError, ValueError):
                continue
            streets = []
            bad = False
            for _ in range(S):
                sl = f.readline()
                if not sl:
                    bad = True
                    break
                sp = sl.split()
                try:
                    streets.append((int(sp[1]), int(sp[2]), int(sp[3]),
                                    int(sp[4]), int(sp[5]), int(sp[6])))
                except (IndexError, ValueError):
                    bad = True
                    break
            if bad:
                break
            routes = None
            try:
                pb = Problem(W, H, P, dx, dy, streets)
                routes = pb.run(t0)
                if pb.check(routes) is None:
                    routes = None
            except Exception:
                routes = None
            if routes is None or len(routes) != P:
                try:
                    routes = emergency(W, H, P, dx, dy, streets)
                except Exception:
                    routes = ['.'] * P
            out = []
            for k in range(P):
                mv = routes[k] if k < len(routes) else '.'
                if not mv:
                    mv = '.'
                out.append('ROUTE %d %d %s\n' % (rn, k, mv))
            try:
                s.sendall(''.join(out).encode('ascii'))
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
