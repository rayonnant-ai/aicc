# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import time
import heapq
import random
from bisect import bisect_left, bisect_right
from collections import deque

clock = time.monotonic
deadline = 0.0
rng = random.Random(9215729)
INF = 10**14


class OutOfTime(Exception):
    pass


def check():
    if clock() >= deadline:
        raise OutOfTime


class Record:
    def __init__(self):
        self.value = 0
        self.parts = []

    def words(self):
        stack = self.parts[::-1]
        ans = []
        while stack:
            x = stack.pop()
            if isinstance(x, bytes):
                ans.append(x)
            else:
                a, b = x
                stack.append(b)
                stack.append(a)
        return ans


def components(g, rec):
    # Finishing order, with a best fundamental cycle as an immediate incumbent.
    n = len(g)
    seen = bytearray(n)
    parent = [-1] * n
    level = [0] * n
    finish = []
    value = rec.value
    for root in range(n):
        if seen[root]:
            continue
        seen[root] = 1
        stack = [(root, iter(g[root]))]
        while stack:
            u, it = stack[-1]
            v = next(it, None)
            if v is None:
                seen[u] = 2
                finish.append(u)
                stack.pop()
            elif not seen[v]:
                seen[v] = 1
                parent[v] = u
                level[v] = level[u] + g[u][v][0]
                stack.append((v, iter(g[v])))
            elif seen[v] == 1:
                z = level[u] - level[v] + g[u][v][0]
                if z > value:
                    value = z
                    tail, head = u, v
    if value > rec.value:
        path = [g[tail][head][1]]
        while tail != head:
            p = parent[tail]
            path.append(g[p][tail][1])
            tail = p
        rec.parts = path[::-1]
        rec.value = value
    rev = [[] for _ in g]
    for u, row in enumerate(g):
        for v in row:
            rev[v].append(u)
    for root in reversed(finish):
        if not seen[root]:
            continue
        todo = [root]
        seen[root] = 0
        for u in todo:
            for v in rev[u]:
                if seen[v]:
                    seen[v] = 0
                    todo.append(v)
        if len(todo) > 1:
            group = set(todo)
            yield {u: {v: e for v, e in g[u].items() if v in group}
                   for u in todo}


def reduce_graph(g, rec):
    # Contract a forced exit (or entrance). If several parallel arcs result,
    # only their heaviest expansion can be useful in a simple cycle.
    rev = {u: set() for u in g}
    for u, row in g.items():
        for v in row:
            rev[v].add(u)
    q = deque(u for u in g if min(len(rev[u]), len(g[u])) <= 1)
    turns = 0
    while q:
        u = q.popleft()
        if u not in g:
            continue
        out = g[u]
        ins = rev[u]
        if len(out) > 1 and len(ins) > 1:
            continue
        del g[u], rev[u]
        turns += 1
        if not turns % 256:
            check()
        left = [(p, g[p].pop(u)) for p in ins]
        for v in out:
            rev[v].remove(u)
        for p, (lw, lp) in left:
            row = g[p]
            for v, (rw, rp) in out.items():
                z = lw + rw
                if v == p:
                    if z > rec.value:
                        rec.value = z
                        rec.parts = [lp, rp]
                elif v not in row or z > row[v][0]:
                    row[v] = (z, (lp, rp))
                    rev[v].add(p)
        for p in ins:
            if len(g[p]) <= 1:
                q.append(p)
        for v in out:
            if len(rev[v]) <= 1:
                q.append(v)
    return g


def blocks(g):
    # Every simple cycle belongs to one undirected biconnected block.
    und = {u: set(row) for u, row in g.items()}
    for u, row in g.items():
        for v in row:
            und[v].add(u)
    num = {}
    low = {}
    edges = []
    for root in und:
        if root in num:
            continue
        num[root] = low[root] = len(num)
        stack = [(root, -1, iter(und[root]))]
        while stack:
            u, p, it = stack[-1]
            v = next(it, None)
            if v is not None:
                if v not in num:
                    edges.append((u, v))
                    num[v] = low[v] = len(num)
                    stack.append((v, u, iter(und[v])))
                elif v != p and num[v] < num[u]:
                    edges.append((u, v))
                    low[u] = min(low[u], num[v])
                continue
            stack.pop()
            if p != -1:
                low[p] = min(low[p], low[u])
                if low[u] >= num[p]:
                    b = {}
                    while True:
                        x, y = edges.pop()
                        a = b.setdefault(x, {})
                        c = b.setdefault(y, {})
                        if y in g[x]:
                            a[y] = g[x][y]
                        if x in g[y]:
                            c[x] = g[y][x]
                        if x == p and y == u:
                            break
                    yield b


def circuits(s):
    seen = bytearray(len(s))
    res = []
    for i, j in enumerate(s):
        if i == j or seen[i]:
            continue
        cyc = []
        while not seen[i]:
            cyc.append(i)
            seen[i] = 1
            i = s[i]
        res.append(cyc)
    return res


class Problem:
    def __init__(self, g, rec):
        self.rec = rec
        idx = {u: i for i, u in enumerate(g)}
        n = self.n = len(g)
        self.paths = []
        self.w = []
        self.adj = []
        self.rev = [[] for _ in g]
        for i, row in enumerate(g.values()):
            w = {idx[v]: e[0] for v, e in row.items()}
            self.paths.append({idx[v]: e[1] for v, e in row.items()})
            for j, z in w.items():
                self.rev[j].append((i, z))
            w[i] = 0
            self.w.append(w)
            self.adj.append([(j, z, i*n+j) for j, z in w.items()])
        self.bound = min(sum(max(row.values()) for row in self.w),
                         sum(max((z for _, z in r), default=0) for r in self.rev))
        self.value = 0
        self.best = []
        self.serial = 0
        self.main = None
        self.exhausted = False
        self.spent = 0.0
        self.work = 0

    def offer(self, z, cyc):
        if z > self.value:
            self.value = z
            self.best = cyc[:]
            if z > self.rec.value:
                self.rec.value = z
                self.rec.parts = [self.paths[cyc[i-1]][v] for i, v in enumerate(cyc)]

    def augment(self, u, s, iv, price, lock, ban):
        # One sparse primal-dual shortest augmenting path. Prices make all
        # transitions through the currently matched rows nonnegative.
        n = self.n
        dist = [INF] * n
        prev = [-1] * n
        heap = []
        seq = 0
        for j, w, key in self.adj[u]:
            if lock[j] or key in ban:
                continue
            d = price[j] - w
            dist[j] = d
            prev[j] = u
            seq -= 1
            heap.append((d, -INF if iv[j] < 0 else seq, j))
        heapq.heapify(heap)
        done = []
        while heap:
            d, _, c = heapq.heappop(heap)
            if d != dist[c]:
                continue
            i = iv[c]
            if i < 0:
                for j in done:
                    price[j] += d - dist[j]
                while True:
                    i = prev[c]
                    old = s[i]
                    s[i] = c
                    iv[c] = i
                    if i == u:
                        return True
                    c = old
            done.append(c)
            base = d + self.w[i][c] - price[c]
            for j, w, key in self.adj[i]:
                nd = base + price[j] - w
                if nd < dist[j] and not lock[j] and key not in ban:
                    dist[j] = nd
                    prev[j] = i
                    seq -= 1
                    heapq.heappush(heap, (nd, -INF if iv[j] < 0 else seq, j))
        return False

    def assignment(self, pairs):
        n = self.n
        s = [-1] * n
        iv = s[:]
        lock = bytearray(n)
        for i, j in pairs:
            s[i] = j
            iv[j] = i
            lock[j] = 1
        p = [0] * n
        order = [i for i in range(n) if s[i] < 0]
        rng.shuffle(order)
        for i in order:
            for j, w, _ in self.adj[i]:
                if w > p[j]:
                    p[j] = w
        free = []
        for i in order:
            mx = -INF
            col = -1
            for j, w, _ in self.adj[i]:
                if not lock[j]:
                    z = w - p[j]
                    if z > mx or (z == mx and col < 0):
                        mx = z
                        col = j if iv[j] < 0 else -1
            if col < 0:
                free.append(i)
            else:
                s[i] = col
                iv[col] = i
        ban = set()
        for a, i in enumerate(free):
            if not a % 16:
                check()
            if not self.augment(i, s, iv, p, lock, ban):
                return None
        return s, iv, p, lock, ban

    def splice(self, cs, until):
        # Join cycles using two crossing arcs, optionally dropping a gap
        # from either cycle. Search both ends of each circular gap.
        w = self.w
        def weight(c):
            return sum(w[c[i-1]][v] for i, v in enumerate(c))
        base = max(cs, key=weight)
        others = [c for c in cs if c is not base]
        base = base[:]
        while others and clock() < until:
            pos = {v: i for i, v in enumerate(base)}
            a = [0]
            for i, u in enumerate(base):
                a.append(a[-1] + w[u][base[(i+1) % len(base)]])
            wa = a[-1]
            best = wa
            move = None
            for ix, c in enumerate(others):
                if clock() >= until:
                    break
                b = [0]
                exits = []
                ent = []
                for t, v in enumerate(c):
                    b.append(b[-1] + w[v][c[(t+1) % len(c)]])
                    for j, z, _ in self.adj[v]:
                        if j in pos:
                            exits.append((pos[j], t, z))
                    for u, z in self.rev[v]:
                        if u in pos:
                            ent.append((pos[u], t, z))
                if not exits or not ent or wa+b[-1]+40 <= best:
                    # Contracted arcs may weigh more than 20; only the
                    # missing crossings are conclusive.
                    if not exits or not ent:
                        continue
                exits.sort()
                xs = [e[0] for e in exits]
                byb = sorted(exits, key=lambda e:e[1])
                ys = [e[1] for e in byb]
                wb = b[-1]
                ne = len(xs)
                for count, (i, j, z) in enumerate(ent):
                    if not count % 128 and clock() >= until:
                        break
                    if ne <= 24:
                        cand = exits
                    else:
                        t = bisect_right(xs, i)
                        h = bisect_left(ys, j)
                        cand = ([exits[(t+l) % ne] for l in range(9)] +
                                [byb[(h-l-1) % ne] for l in range(9)])
                    val = wa + wb + z + a[i] - b[j]
                    for m, l, z2 in cand:
                        q = val + z2 - a[m] + b[l]
                        if m <= i:
                            q -= wa
                        if j <= l:
                            q -= wb
                        if q > best:
                            best = q
                            move = (ix, i, j, m, l)
            if move is None:
                break
            ix, i, j, m, l = move
            c = others.pop(ix)
            base = ((base[m:i+1] if m <= i else base[m:]+base[:i+1]) +
                    (c[j:l+1] if j <= l else c[j:]+c[:l+1]))
            self.offer(best, base)
        return base

    def ears(self, base, until):
        # Optimize a cycle against its unoccupied vertices by path replacement.
        n = self.n
        w = self.w
        while len(base) < n and clock() < until:
            m = len(base)
            pos = [-1] * n
            a = [0]
            for i, v in enumerate(base):
                pos[v] = i
                a.append(a[-1] + w[v][base[(i+1) % m]])
            score = a[-1]
            gain = 0
            order = list(range(m))
            rng.shuffle(order)
            for i in order:
                if clock() >= until:
                    break
                root = base[i]
                path = []
                stack = [(root, iter(self.adj[root]), 0)]
                steps = 0
                while stack and steps < 400:
                    v, it, val = stack[-1]
                    edge = next(it, None)
                    if edge is None:
                        stack.pop()
                        if path:
                            path.pop()
                        continue
                    j, z, _ = edge
                    steps += 1
                    t = pos[j]
                    if t >= 0:
                        g = val+z - (a[t]-a[i] + (score if t <= i else 0))
                        if g > gain:
                            gain = g
                            move = (i, t, path[:])
                    elif j != v and j not in path and len(path) < 12:
                        path.append(j)
                        stack.append((j, iter(self.adj[j]), val+z))
            if not gain:
                break
            i, t, path = move
            base = (base[t:i+1] if t <= i else base[t:]+base[:i+1]) + path
            self.offer(score+gain, base)

    def register(self, data, pool, level, rich=False):
        s, iv, price, lock, ban = data
        w = self.w
        cs = circuits(s)
        if not cs:
            return
        vals = [sum(w[i][s[i]] for i in c) for c in cs]
        ub = sum(vals)
        if ub <= self.rec.value:
            return
        if level == 0 and pool is self.main:
            self.bound = ub
        m = max(range(len(cs)), key=vals.__getitem__)
        self.offer(vals[m], cs[m])
        if ub <= self.rec.value:
            return
        if rich:
            until = min(deadline, clock() + (0.09 if level == 0 else 0.018))
            c = self.splice(cs, until)
            if ub > self.rec.value and len(c) < self.n:
                self.ears(c, min(deadline, clock() + (0.032 if level == 0 else 0.009)))
        if ub <= self.rec.value:
            return

        # Free optimal exchanges between two subtours preserve both the
        # relaxation value and the dual certificate.
        n = self.n
        while True:
            cut = min(cs, key=lambda c:sum(not lock[s[i]] for i in c))
            opts = [i for i in cut if not lock[s[i]]]
            if not opts:
                return
            inside = set(cut)
            merged = False
            for i in opts:
                x = s[i]
                wx = w[i][x]
                for y, z, key in self.adj[i]:
                    h = iv[y]
                    if (h in inside or h == y or lock[y] or key in ban or
                            h*n+x in ban):
                        continue
                    zz = w[h].get(x)
                    if zz is not None and z+zz == wx+w[h][y]:
                        s[i], s[h] = y, x
                        iv[y], iv[x] = i, h
                        merged = True
                        break
                if merged:
                    break
            if not merged:
                break
            cs = circuits(s)
            vals = [sum(w[i][s[i]] for i in c) for c in cs]
            m = max(range(len(cs)), key=vals.__getitem__)
            self.offer(vals[m], cs[m])
            if ub <= self.rec.value or len(cs) <= 1:
                return
            check()

        rng.shuffle(opts)
        # Branch on the first omitted edge of a subtour. Use the immediate
        # reduced-cost penalty as a cheap bound for each child.
        branches = []
        for i in opts:
            x = s[i]
            alt = max((z-price[y] for y, z, key in self.adj[i]
                       if y != x and not lock[y] and key not in ban), default=-INF)
            branches.append((w[i][x]-price[x]-alt, i))
        branches.sort(key=lambda v:-v[0])
        missing = ub-max(vals)
        priority = -ub + min(20.0, 0.03*missing) + min(8, len(cs))*0.21
        self.serial += 1
        task = (data, branches, 0, ub, level, priority)
        heapq.heappush(pool, (priority, self.serial, task))

    def step(self, pool):
        _, _, (data, br, t, ub, level, pr) = heapq.heappop(pool)
        if ub <= self.rec.value:
            return
        s, iv, p, lock, ban = data
        while t < len(br):
            pen, i = br[t]
            x = s[i]
            t += 1
            if ub-pen <= self.rec.value:
                lock[x] = 1
                continue
            childlock = lock[:]
            lock[x] = 1
            if t < len(br):
                self.serial += 1
                heapq.heappush(pool, (pr+min(30,t*0.49), self.serial,
                                      (data, br, t, ub, level, pr)))
            s2, iv2, p2 = s[:], iv[:], p[:]
            ban2 = ban.copy()
            ban2.add(i*self.n+x)
            iv2[x] = -1
            if self.augment(i, s2, iv2, p2, childlock, ban2):
                self.work += 1
                self.register((s2, iv2, p2, childlock, ban2), pool, level+1,
                              self.work % 71 == 1)
            return

    def local(self, until):
        if not self.best:
            return
        base = self.best
        m = len(base)
        rate = rng.choice((0.29, 0.48, 0.66, 0.8, 0.9))
        keep = [(base[t-1], v) for t, v in enumerate(base) if rng.random() < rate]
        if len(keep) == m:
            keep.pop()
        data = self.assignment(keep)
        if data is None:
            return
        pool = []
        self.register(data, pool, 0, True)
        while pool and self.rec.value < self.bound and clock() < until:
            self.step(pool)
            if len(pool) > max(30, min(1200, 520000//self.n)):
                break

    def run(self, until):
        if self.main is None:
            self.main = []
            data = self.assignment([])
            self.register(data, self.main, 0, True)
        pool = self.main
        cap = max(40, min(3500, 1250000//self.n))
        while self.rec.value < self.bound and clock() < until:
            if not pool:
                if not self.exhausted:
                    self.bound = 0
                    return
                self.local(min(until, clock()+0.18))
                continue
            if self.work >= 50 and clock() > self.nextlocal:
                self.local(min(until, clock()+0.15))
                self.nextlocal = clock() + rng.uniform(0.22, 0.50)
            else:
                self.step(pool)
            if len(pool) > cap:
                pool[:] = heapq.nsmallest(cap//2, pool)
                heapq.heapify(pool)
                self.exhausted = True
        if not pool and not self.exhausted:
            self.bound = 0


def solve(words, k, end):
    global deadline
    deadline = end
    rec = Record()
    ids = {}
    g = []
    for word in words:
        a = word[:k]
        b = word[-k:]
        i = ids.setdefault(a, len(ids))
        j = ids.setdefault(b, len(ids))
        while len(g) < len(ids):
            g.append({})
        z = len(word)
        if i == j:
            if z > rec.value:
                rec.value = z
                rec.parts = [word]
        else:
            old = g[i].get(j)
            if old is None or old[0] < z:
                g[i][j] = (z, word)
    try:
        pending = []
        for group in components(g, rec):
            check()
            group = reduce_graph(group, rec)
            if group:
                for b in blocks(group):
                    if len(b) != len(group):
                        b = reduce_graph(b, rec)
                    if b:
                        ub = sum(max(e[0] for e in row.values()) for row in b.values())
                        if ub > rec.value:
                            pending.append((ub, b))
        problems = []
        for ub, b in sorted(pending, key=lambda x:-x[0]):
            if ub > rec.value:
                prob = Problem(b, rec)
                prob.nextlocal = clock()+0.35
                problems.append(prob)
        while True:
            check()
            problems = [p for p in problems if p.bound > rec.value]
            if not problems:
                break
            prob = max(problems, key=lambda p:p.bound / (1.0 + 0.055*p.spent))
            t = clock()
            prob.run(deadline if len(problems) == 1 else min(deadline, t+0.65))
            prob.spent += clock()-t
    except OutOfTime:
        pass
    return rec.words()


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        raise SystemExit(1)
    with socket.create_connection(("localhost", 7474)) as sock:
        sock.sendall(name.encode("ascii") + b"\n")
        with sock.makefile("rb", buffering=65536) as inp:
            while True:
                header = inp.readline()
                if not header or header == b"TOURNAMENT_END\n":
                    break
                cmd, _, k, n = header.split()
                if cmd != b"ROUND":
                    return
                words = [inp.readline()[:-1] for _ in range(int(n))]
                if not words[-1]:
                    return
                wreath = solve(words, int(k), clock()+18.65)
                sock.sendall(b"\n".join(wreath) + b"\nEND\n")
                if not inp.readline() or not inp.readline():
                    break


if __name__ == "__main__":
    main()
