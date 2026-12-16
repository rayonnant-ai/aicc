# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import time
import math
import random
import heapq
from bisect import bisect_right, bisect_left
from functools import lru_cache


class Finished(Exception):
    pass


class Union:
    def __init__(self, n):
        self.a = list(range(n))

    def root(self, i):
        a = self.a
        while a[i] != i:
            a[i] = a[a[i]]
            i = a[i]
        return i

    def join(self, i, j):
        i = self.root(i)
        j = self.root(j)
        if i == j:
            return False
        self.a[j] = i
        return True


class Solver:
    def __init__(self, W, H, P, depot, streets, start, seed):
        self.W, self.H, self.p, self.d = W, H, P, depot
        self.deadline = start + 27.6
        self.rng = random.Random(seed)
        N = W * H
        self.N = N
        self.adj = adj = [[] for _ in range(N)]
        self.uv = uv = []
        self.w = w = []
        self.xy = xy = []
        self.n = 0
        for u, v, length, req in streets:
            adj[u].append((v, length))
            adj[v].append((u, length))
            if req:
                uv.extend((u, v))
                w.extend((2 * length, 2 * length))
                xy.append(((u % W + v % W) * 0.5, (u // W + v // W) * 0.5))
        self.n = n = len(xy)
        self.z = z = 2 * n
        uv.append(depot)
        w.append(0)
        D = []
        self.prev = prev = []
        for s in range(N):
            ds = [10**9] * N
            pr = [-1] * N
            ds[s] = 0
            h = [(0, s)]
            while h:
                cost, u = heapq.heappop(h)
                if ds[u] != cost:
                    continue
                for v, weight in adj[u]:
                    q = cost + weight
                    if q < ds[v]:
                        ds[v] = q
                        pr[v] = u
                        heapq.heappush(h, (q, v))
            D.append(ds)
            prev.append(pr)
        self.D = D
        rows = [[row[v] for v in uv] for row in D]
        self.c = [rows[uv[t ^ 1]] for t in range(z)] + [rows[depot]]
        self.lower = max((sum(w[::2]) + P - 1) // P,
                         max(self.c[z][t] + w[t] + self.c[t][z]
                             for t in range(0, z, 2)))
        self.best = None
        self.bestkey = None
        self.save(self.split(list(range(0, z, 2)), P))
        self.smallcache = {}

    def clock(self):
        if time.monotonic() > self.deadline:
            raise Finished

    def cost(self, r):
        c, w = self.c, self.w
        a = self.z
        s = 0
        for b in r:
            s += c[a][b] + w[b]
            a = b
        return s + c[a][self.z]

    def key(self, rs):
        return tuple(sorted(map(self.cost, rs), reverse=True))

    def save(self, rs):
        k = self.key(rs)
        if self.best is None or k < self.bestkey:
            self.bestkey = k
            self.best = [r[:] for r in rs]
        return k

    def split(self, seq, k):
        if not seq:
            return [[] for _ in range(k)]
        if k == 1:
            return [seq[:]]
        c, w, z = self.c, self.w, self.z
        off, end = [], []
        a, s = z, 0
        for b in seq:
            s += c[a][b]
            off.append(s - c[z][b])
            s += w[b]
            end.append(s + c[b][z])
            a = b
        n = len(seq)
        lo = max(end[i] - off[i] for i in range(n)) - 1
        hi = end[-1]
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            i = 0
            for _ in range(k):
                i = bisect_right(end, mid + off[i], i, n)
                if i >= n:
                    break
            if i >= n:
                hi = mid
            else:
                lo = mid
        rs = []
        i = 0
        for j in range(k):
            if i == n:
                rs.append([])
                continue
            h = bisect_right(end, hi + off[i], i, n)
            if n - i >= k - j:
                h = min(h, n - (k - j - 1))
            rs.append(seq[i:h])
            i = h
        return rs

    def exact(self):
        n, w, c, z = self.n, self.w, self.c, self.z
        M = 1 << n
        dp = [None] * M
        val = [0] * M
        work = [0] * M
        index = {1 << i: 2 * i for i in range(n)}
        for mask in range(1, M):
            if mask % 128 == 0:
                self.clock()
            a = dp[mask] = [0] * z
            bits = mask
            best = 10**9
            while bits:
                b = bits & -bits
                bits -= b
                i = index[b]
                rem = mask ^ b
                if not rem:
                    v, u = c[z][i], c[z][i + 1]
                else:
                    d = dp[rem]
                    v = u = 10**9
                    bb = rem
                    # By symmetry the incoming columns are reversed outgoing rows.
                    r0, r1 = c[i + 1], c[i]
                    while bb:
                        l = bb & -bb
                        bb -= l
                        j = index[l]
                        x, y = d[j], d[j + 1]
                        v = min(v, x + r0[j + 1], y + r0[j])
                        u = min(u, x + r1[j + 1], y + r1[j])
                a[i] = v + w[i]
                a[i + 1] = u + w[i]
                best = min(best, a[i] + c[i][z], a[i + 1] + c[i + 1][z])
            val[mask] = best
            b = mask & -mask
            work[mask] = work[mask ^ b] + w[index[b]]

        def route(mask):
            order = []
            t = z
            while mask:
                q = min((dp[mask][j] + c[j][t], j) for j in range(z)
                        if mask & (1 << (j >> 1)))[1]
                order.append(q)
                t = q
                mask ^= 1 << (q >> 1)
            return order[::-1]

        lo = max(self.lower, (val[-1] + self.p - 1) // self.p) - 1
        hi = self.bestkey[0]
        while lo + 1 < hi:
            cap = (lo + hi) // 2
            counter = 0

            @lru_cache(None)
            def pack(mask, k):
                nonlocal counter
                if val[mask] <= cap:
                    return (mask,)
                if k == 1 or work[mask] > k * cap:
                    return None
                fixed = mask & -mask
                rest = mask ^ fixed
                sub = rest
                while True:
                    counter += 1
                    if counter & 16383 == 0:
                        self.clock()
                    group = sub | fixed
                    if val[group] <= cap:
                        tail = pack(rest ^ sub, k - 1)
                        if tail is not None:
                            return (group,) + tail
                    if not sub:
                        break
                    sub = (sub - 1) & rest
                return None

            ans = pack(M - 1, self.p)
            pack.cache_clear()
            if ans:
                rs = [route(m) for m in ans]
                rs += [[] for _ in range(self.p - len(rs))]
                self.save(rs)
                hi = self.bestkey[0]
            else:
                lo = cap

    def match(self, odds):
        D, rng = self.D, self.rng
        n = len(odds)
        if n <= 16:
            @lru_cache(None)
            def f(m):
                if not m:
                    return 0, -1
                b = m & -m
                i = b.bit_length() - 1
                rest = m - b
                s = rest
                best = (10**9, -1)
                row = D[odds[i]]
                while s:
                    t = s & -s
                    s -= t
                    j = t.bit_length() - 1
                    pair = row[odds[j]] + f(rest - t)[0], j
                    if pair < best:
                        best = pair
                return best
            m = (1 << n) - 1
            pairs = []
            while m:
                i = (m & -m).bit_length() - 1
                j = f(m)[1]
                pairs.append((odds[i], odds[j]))
                m ^= (1 << i) | (1 << j)
            f.cache_clear()
            return pairs
        edges = [(D[a][b], a, b) for i, a in enumerate(odds) for b in odds[:i]]
        edges.sort()
        used = set()
        pairs = []
        for _, a, b in edges:
            if a not in used and b not in used:
                pairs.append((a, b))
                used.add(a)
                used.add(b)
        for _ in range(8):
            rng.shuffle(pairs)
            improved = False
            for i, (a, b) in enumerate(pairs):
                for j in range(i):
                    e, f = pairs[j]
                    old = D[a][b] + D[e][f]
                    x, y = D[a][e] + D[b][f], D[a][f] + D[b][e]
                    if min(x, y) < old:
                        if x < y:
                            pairs[i], pairs[j] = (a, e), (b, f)
                        else:
                            pairs[i], pairs[j] = (a, f), (b, e)
                        a, b = pairs[i]
                        improved = True
            if not improved:
                break
        return pairs

    def euler(self, tasks, firstmatch=False):
        if not tasks:
            return []
        N, d, uv = self.N, self.d, self.uv
        A = [[] for _ in range(N)]
        ds = Union(N)
        present = {d}
        m = 0

        def edge(u, v, t=-1):
            nonlocal m
            A[u].append((v, t, m))
            A[v].append((u, t ^ 1 if t >= 0 else -1, m))
            m += 1
            ds.join(u, v)
            present.add(u)
            present.add(v)

        def path(u, v):
            pr = self.prev[u]
            while v != u:
                q = pr[v]
                edge(q, v)
                v = q

        def matching():
            odds = [v for v in present if len(A[v]) % 2]
            for u, v in self.match(odds):
                path(u, v)

        for t in tasks:
            edge(uv[t], uv[t ^ 1], t)
        if firstmatch:
            matching()
        comps = {ds.root(v) for v in present}
        if len(comps) > 1:
            # Voronoi fronts provide the edges of a metric MST of the components.
            inf = 10**9
            dis = [inf] * N
            src = [-1] * N
            h = []
            for v in present:
                dis[v] = 0
                src[v] = v
                h.append((0, v))
            heapq.heapify(h)
            while h:
                g, v = heapq.heappop(h)
                if g != dis[v]:
                    continue
                for b, wt in self.adj[v]:
                    ng = g + wt
                    if ng < dis[b]:
                        dis[b] = ng
                        src[b] = src[v]
                        heapq.heappush(h, (ng, b))
            links = []
            root = [ds.root(a) for a in src]
            for v, row in enumerate(self.adj):
                for b, wt in row:
                    if b > v and root[b] != root[v]:
                        links.append((dis[v] + wt + dis[b], src[v], src[b]))
            links.sort()
            for _, a, b in links:
                if ds.root(a) != ds.root(b):
                    path(a, b)
                    if firstmatch:
                        path(a, b)
        if not firstmatch:
            matching()
        seen = bytearray(m)
        st = [(d, -1)]
        rev = []
        shuffle = self.rng.shuffle
        for v in present:
            shuffle(A[v])
        while st:
            v = st[-1][0]
            row = A[v]
            while row and seen[row[-1][2]]:
                row.pop()
            if row:
                v, t, j = row.pop()
                seen[j] = 1
                st.append((v, t))
            else:
                _, t = st.pop()
                if t >= 0:
                    rev.append(t)
        rev.reverse()
        return rev

    def orientation(self, r):
        if not r:
            return []
        c, z = self.c, self.z
        t = r[0]
        x, y = c[z][t], c[z][t ^ 1]
        back = []
        for b in r[1:]:
            a0, a1 = x + c[t][b], y + c[t ^ 1][b]
            b0, b1 = x + c[t][b ^ 1], y + c[t ^ 1][b ^ 1]
            back.append((a1 < a0, b1 < b0))
            x, y = min(a0, a1), min(b0, b1)
            t = b
        s = int(y + c[t ^ 1][z] < x + c[t][z])
        out = r[:]
        for i in range(len(r) - 1, -1, -1):
            out[i] ^= s
            if i:
                s = back[i - 1][s]
        return out

    def polish(self, r, effort=1):
        n = len(r)
        if n <= 1:
            return r[:]
        c, z, rng = self.c, self.z, self.rng
        r = self.orientation(r)
        for _ in range(effort):
            # Symmetric two-opt on oriented service arcs.
            order = list(range(n))
            rng.shuffle(order)
            improved = False
            budget = 14000
            for i in order:
                a, b = (r[i - 1] if i else z), r[i]
                old = c[a][b]
                if not old and n > 40:
                    continue
                row = c[a]
                endrow = c[b ^ 1]
                best, cut = 0, 0
                for j in range(i + 1, n):
                    e = r[j]
                    f = r[j + 1] if j + 1 < n else z
                    gain = old + c[e][f] - row[e ^ 1] - endrow[f]
                    if gain > best:
                        best, cut = gain, j
                budget -= n - i
                if best:
                    r[i:cut + 1] = [t ^ 1 for t in reversed(r[i:cut + 1])]
                    improved = True
                if budget < 0:
                    break
            if not improved:
                break
            r = self.orientation(r)
        return r

    def geographic(self, tasks, k):
        rng, xy = self.rng, self.xy
        mode = rng.random()
        dx, dy = self.d % self.W, self.d // self.W
        if mode < .73:
            if mode > .51:
                dx += rng.uniform(-.35, .35) * self.W
                dy += rng.uniform(-.35, .35) * self.H
            ang = rng.random() * math.tau
            def proj(t):
                x, y = xy[t >> 1]
                return (math.atan2(y - dy, x - dx) - ang) % math.tau
        else:
            ang = rng.uniform(0, math.pi)
            a, b = math.cos(ang), math.sin(ang)
            def proj(t):
                x, y = xy[t >> 1]
                return a * x + b * y
        seq = sorted(tasks, key=proj)
        pref = [0]
        for b in seq:
            pref.append(pref[-1] + self.w[b])
        cuts = [0] + [bisect_left(pref, pref[-1] * j / k) for j in range(1, k)] + [len(seq)]
        return [self.euler(seq[a:b], rng.random() < .25) for a, b in zip(cuts, cuts[1:])]

    def toursplit(self, tasks, k):
        rng = self.rng
        s = self.euler(tasks, rng.random() < .32)
        rs = self.split(s, k)
        best = self.key(rs)
        if len(s) > 1 and k > 1:
            for _ in range(min(len(s), 16)):
                h = rng.randrange(len(s))
                trial = self.split(s[h:] + s[:h], k)
                key = self.key(trial)
                if key < best:
                    rs, best = trial, key
        return rs

    def recreate(self, rs, removed, target):
        rng, c, w, z = self.rng, self.c, self.w, self.z
        costs = list(map(self.cost, rs))
        penalty = rng.uniform(1.7, 9.0)
        rng.shuffle(removed)
        if rng.random() < .55:
            removed.sort(key=lambda b: c[z][b] + w[b] + c[b][z], reverse=True)
        gaps = [[(a, b, c[a][b]) for a, b in zip([z] + r, r + [z])] for r in rs]
        for t in removed:
            u = t ^ 1
            rt, ru = c[t], c[u]
            best = 1e30
            for k, gs in enumerate(gaps):
                mn = 10**9
                for h, (a, b, old) in enumerate(gs):
                    ca = c[a]
                    v = ca[t] + rt[b] - old
                    if v < mn:
                        mn, i, s = v, h, t
                    v = ca[u] + ru[b] - old
                    if v < mn:
                        mn, i, s = v, h, u
                inc = mn + w[t]
                new = costs[k] + inc
                val = inc + penalty * max(new - target, 0) + .025 * new
                if val < best:
                    best = val
                    winner = k, i, s, new
            k, i, s, costs_k = winner
            a, b, _ = gaps[k][i]
            rs[k].insert(i, s)
            gaps[k][i:i + 1] = [(a, s, c[a][s]), (s, b, c[s][b])]
            costs[k] = costs_k

    def ruin(self, rs, target):
        rng, c, z = self.rng, self.c, self.z
        flat = [t for r in rs for t in r]
        critical = max(rs, key=self.cost)
        anchor = rng.choice(critical if rng.random() < .65 else flat)
        num = min(self.n, rng.randint(2, max(4, min(78, self.n // 4))))
        typ = rng.randrange(5)
        if typ < 2:
            ca, cb = c[anchor], c[anchor ^ 1]
            power = rng.uniform(.05, 1.2)
            picked = sorted(flat, key=lambda b: (1 + min(ca[b], ca[b ^ 1], cb[b], cb[b ^ 1]))
                            * (1 + power * rng.random()))[:num]
        elif typ == 2:
            rr = rng.choice([r for r in rs if r])
            i = rng.randrange(len(rr))
            picked = (rr[i:] + rr[:i])[:num]
        elif typ == 3:
            picked = rng.sample(flat, num)
        else:
            damage = []
            for r in rs:
                for a, t, b in zip([z] + r, r, r[1:] + [z]):
                    damage.append(((1 + c[a][t] + c[t][b] - c[a][b]) * rng.random(), t))
            picked = [t for _, t in heapq.nlargest(num, damage)]
        rm = set(picked)
        for k, r in enumerate(rs):
            rs[k] = [t for t in r if t not in rm]
        self.recreate(rs, picked, target)

    def exchange(self, rs, costs, i, j):
        # Swap (possibly empty) chains. Only their boundary connections change.
        A, B = rs[i], rs[j]
        if not A:
            return False
        if costs[j] > costs[i]:
            return self.exchange(rs, costs, j, i)
        rng, c, z, w = self.rng, self.c, self.z, self.w
        n, m = len(A), len(B)
        X, Y = costs[i], costs[j]
        orig = best = (X, X + Y)
        bp = [0]
        for b, t in zip(B, B[1:]):
            bp.append(bp[-1] + w[b] + c[b][t])
        proposals = min(32, 3 * n)
        for _ in range(proposals):
            s = rng.randrange(n)
            L = rng.choice((1, 1, 1, 2, 2, 3, 4, 5, rng.randint(1, max(1, n // 2)))))
            h = min(n, s + L)
            a = A[s - 1] if s else z
            b = A[h] if h < n else z
            f, l = A[s], A[h - 1]
            internal = w[f]
            for v in range(s + 1, h):
                internal += c[A[v - 1]][A[v]] + w[A[v]]
            base = X - c[a][f] - c[l][b] - internal
            slots = range(m + 1) if m <= 32 else rng.sample(range(m + 1), 30)
            for t in slots:
                e = B[t - 1] if t else z
                g = B[t] if t < m else z
                if t < m:
                    ideal = bp[t] + internal - (X - Y) // 2
                    k0 = bisect_left(bp, ideal, t, m)
                    lens = (0, 1, min(2, m - t), min(m - t, max(1, k0 - t)),
                            min(m - t, h - s))
                else:
                    lens = (0,)
                for length in lens:
                    end = t + length
                    q = B[end] if end < m else z
                    by = c[e][f] + c[l][q]
                    revy = c[e][l ^ 1] + c[f ^ 1][q]
                    add = internal + min(by, revy)
                    if not length:
                        yy = Y - c[e][q] + add
                        xx = base + c[a][b]
                        bx = revx = 0
                    else:
                        last = B[end - 1]
                        bi = bp[end - 1] - bp[t] + w[last]
                        yy = Y - c[e][g] - c[last][q] - bi + add
                        bx = c[a][g] + c[last][b]
                        revx = c[a][last ^ 1] + c[g ^ 1][b]
                        xx = base + bi + min(bx, revx)
                    if max(xx, yy) > best[0]:
                        continue
                    key = (max(xx, yy), xx + yy)
                    if key < best:
                        best = key
                        op = s, h, t, end, revx < bx, revy < by, xx, yy
        if best == orig:
            return False
        s, h, t, end, rx, ry, costs[i], costs[j] = op
        seg, other = A[s:h], B[t:end]
        A[s:h] = [x ^ 1 for x in reversed(other)] if rx else other
        B[t:end] = [x ^ 1 for x in reversed(seg)] if ry else seg
        return True

    def search(self):
        rng = self.rng
        tasks = list(range(0, self.z, 2))
        if self.n <= 16:
            self.exact()
            return
        pool = []
        for itr in range(10):
            self.clock()
            rs = self.geographic(tasks, self.p) if itr % 2 else self.toursplit(tasks, self.p)
            rs = [self.polish(r, 2) for r in rs]
            key = self.save(rs)
            pool.append((key, rs))
            if key[0] == self.lower:
                return
        pool.sort(key=lambda x: x[0])
        current = self.best
        ck = self.bestkey
        itr = 0
        while self.bestkey[0] > self.lower:
            self.clock()
            itr += 1
            q = rng.random()
            if q < .32:
                parent, pk = self.best, self.bestkey
            elif q < .60:
                pk, parent = rng.choice(pool)
            else:
                parent, pk = current, ck
            rs = [r[:] for r in parent]
            crit = max(range(self.p), key=lambda i: self.cost(rs[i]))
            typ = rng.random()
            if typ < .17:
                ids = list(range(self.p))
                rng.shuffle(ids)
                if rng.random() < .72:
                    ids.remove(crit)
                    ids.insert(0, crit)
                ids = ids[:rng.choice((2, 2, 2, 3, self.p))]
                sub = [t for i in ids for t in rs[i]]
                rr = (self.geographic(sub, len(ids)) if rng.random() < .48 else
                      self.toursplit(sub, len(ids)))
                for i, r in zip(ids, rr):
                    rs[i] = r
            elif typ < .27:
                # Inherit an entire route; repair the uncovered streets.
                donor = rng.choice(rng.choice(pool)[1])
                ins = {t >> 1 for t in donor}
                if donor:
                    k = max(range(self.p), key=lambda i: sum(t >> 1 in ins for t in rs[i]))
                    missing = [t for t in rs[k] if t >> 1 not in ins]
                    for i in range(self.p):
                        rs[i] = [t for t in rs[i] if t >> 1 not in ins]
                    rs[k] = donor[:]
                    self.recreate(rs, missing, pk[0])
            elif typ < .85:
                self.ruin(rs, pk[0])
            if rng.random() < .52:
                i = crit if rng.random() < .48 else rng.randrange(self.p)
                r = self.euler(rs[i], rng.random() < .31)
                r = self.polish(r, 2)
                if self.cost(r) <= self.cost(rs[i]):
                    rs[i] = r
            rs = [self.polish(r, 2) if r != parent[i] else r for i, r in enumerate(rs)]
            costs = list(map(self.cost, rs))
            for step in range(rng.randint(5, 17)):
                self.clock()
                i = max(range(self.p), key=costs.__getitem__) if rng.random() < .8 else rng.randrange(self.p)
                j = rng.randrange(self.p - 1)
                if j >= i:
                    j += 1
                self.exchange(rs, costs, i, j)
            rs = [self.polish(r) if r != parent[i] else r for i, r in enumerate(rs)]
            key = self.save(rs)
            if key < ck or rng.random() < .20 and key[0] < self.bestkey[0] * 1.055:
                ck, current = key, rs
            if itr % 40 == 0:
                ck, current = rng.choice(pool)
            if not any(k == key for k, _ in pool):
                if len(pool) < 10 or key < pool[-1][0]:
                    pool.append((key, rs))
                    pool.sort(key=lambda x: x[0])
                    if len(pool) > 10:
                        pool.pop()

    def moves(self, r):
        z, uv, d, prev = self.z, self.uv, self.d, self.prev
        moves = []
        dirs = {1: 'e', -1: 'w', self.W: 'n', -self.W: 's'}
        a = d
        for t in r + [z]:
            b = uv[t]
            row = prev[b]
            while a != b:
                h = row[a]
                moves.append(dirs[h - a])
                a = h
            if t != z:
                a = uv[t ^ 1]
                moves.append(dirs[a - b].upper())
        return ''.join(moves) or '.'


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        raise SystemExit(1)
    with socket.create_connection(('localhost', 7474)) as sock:
        sock.sendall(name.encode('ascii') + b'\n')
        with sock.makefile('rb') as f:
            while True:
                line = f.readline()
                if not line or line == b'TOURNAMENT_END\n':
                    break
                if not line.startswith(b'ROUND '):
                    continue
                start = time.monotonic()
                rnd, W, H, p, x, y, S = map(int, line.split()[1:])
                streets = []
                for _ in range(S):
                    x1, y1, x2, y2, length, req = map(int, f.readline().split()[1:])
                    streets.append((y1 * W + x1, y2 * W + x2, length, req))
                solver = Solver(W, H, p, x + W * y, streets, start, 911 * rnd + S)
                try:
                    solver.search()
                except Finished:
                    pass
                answer = ''.join(f'ROUTE {rnd} {k} {solver.moves(r)}\n'
                                 for k, r in enumerate(solver.best))
                sock.sendall(answer.encode('ascii'))
                del solver


if __name__ == '__main__':
    main()
