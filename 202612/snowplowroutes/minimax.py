# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
# bot author: GPT-5.1
import os
import sys
import socket
import heapq
import random
import time

INF = 10 ** 18


class Solver:
    def __init__(self, W, H, P, dx, dy, streets):
        self.W = W
        self.H = H
        self.P = P
        self.N = W * H
        self.depot = dy * W + dx
        eu = []
        ev = []
        el = []
        er = []
        adj = [[] for _ in range(self.N)]
        emat = {}
        for (x1, y1, x2, y2, L, req) in streets:
            u = y1 * W + x1
            v = y2 * W + x2
            if u > v:
                u, v = v, u
            eid = len(eu)
            eu.append(u)
            ev.append(v)
            el.append(L)
            er.append(req)
            adj[u].append((v, eid))
            adj[v].append((u, eid))
            emat[(u, v)] = eid
        self.eu = eu
        self.ev = ev
        self.el = el
        self.er = er
        self.adj = adj
        self.emat = emat
        self.req = [i for i in range(len(eu)) if er[i]]
        self.cache = {}
        self.D = None
        self.par = None

    # ---------------- shortest paths ----------------
    def dijkstra(self, src):
        N = self.N
        adj = self.adj
        el = self.el
        dist = [INF] * N
        par = [-1] * N
        dist[src] = 0
        heap = [(0, src)]
        pop = heapq.heappop
        push = heapq.heappush
        while heap:
            d, u = pop(heap)
            if d > dist[u]:
                continue
            for v, e in adj[u]:
                nd = d + el[e]
                if nd < dist[v]:
                    dist[v] = nd
                    par[v] = u
                    push(heap, (nd, v))
        return dist, par

    def build_apsp(self):
        self.D = []
        self.par = []
        for s in range(self.N):
            d, p = self.dijkstra(s)
            self.D.append(d)
            self.par.append(p)

    def path_edges(self, s, t):
        if s == t:
            return []
        par = self.par[s]
        emat = self.emat
        out = []
        cur = t
        guard = 0
        while cur != s:
            p = par[cur]
            if p < 0:
                return None
            out.append(emat[(p, cur) if p < cur else (cur, p)])
            cur = p
            guard += 1
            if guard > self.N + 5:
                return None
        out.reverse()
        return out

    # ---------------- single vehicle rural postman heuristic ----------------
    def build_multi(self, S):
        """Return (inst_e, inst_p): multigraph instances covering required set S."""
        if not S:
            return [], []
        N = self.N
        el = self.el
        eu = self.eu
        ev = self.ev
        adj = self.adj
        emat = self.emat
        inst_e = []
        inst_p = []
        deg = [0] * N

        uf = list(range(N))

        def find(x):
            while uf[x] != x:
                uf[x] = uf[uf[x]]
                x = uf[x]
            return x

        for e in S:
            inst_e.append(e)
            inst_p.append(1)
            a = eu[e]
            b = ev[e]
            deg[a] += 1
            deg[b] += 1
            ra = find(a)
            rb = find(b)
            if ra != rb:
                uf[ra] = rb

        comp_nodes = {}
        for e in S:
            r = find(eu[e])
            lst = comp_nodes.get(r)
            if lst is None:
                comp_nodes[r] = [eu[e], ev[e]]
            else:
                lst.append(eu[e])
                lst.append(ev[e])
        dr = find(self.depot)
        lst = comp_nodes.get(dr)
        if lst is None:
            comp_nodes[dr] = [self.depot]
        else:
            lst.append(self.depot)
        ncomp = len(comp_nodes)

        def add_dead(e):
            inst_e.append(e)
            inst_p.append(0)
            deg[eu[e]] += 1
            deg[ev[e]] += 1

        # connect all components to the depot component (Prim over contracted graph)
        merged = {dr}
        dist = [INF] * N
        par = [-1] * N
        heap = []
        push = heapq.heappush
        pop = heapq.heappop
        for u in comp_nodes[dr]:
            dist[u] = 0
            push(heap, (0, u))
        while heap and len(merged) < ncomp:
            d, u = pop(heap)
            if d > dist[u]:
                continue
            c = find(u)
            if c not in merged:
                merged.add(c)
                cur = u
                while True:
                    p = par[cur]
                    if p < 0:
                        break
                    if find(p) != find(cur):
                        add_dead(emat[(p, cur) if p < cur else (cur, p)])
                    cur = p
                for w in comp_nodes[c]:
                    dist[w] = 0
                    par[w] = -1
                    push(heap, (0, w))
            du = dist[u]
            for v, e in adj[u]:
                nd = du + el[e]
                if nd < dist[v]:
                    dist[v] = nd
                    par[v] = u
                    push(heap, (nd, v))

        if len(merged) < ncomp:
            for c, lst in comp_nodes.items():
                if c not in merged:
                    merged.add(c)
                    pe = self.path_edges(self.depot, lst[0])
                    if pe:
                        for x in pe:
                            add_dead(x)

        # parity fixing
        odd = [v for v in range(N) if deg[v] & 1]
        k = len(odd)
        if k:
            D = self.D
            if k > 2:
                W = self.W
                if k <= 60:
                    odd.sort(key=lambda v: (v % W, v // W))
                    pairs = []
                    for i in range(k):
                        Di = D[odd[i]]
                        for j in range(i + 1, k):
                            pairs.append((Di[odd[j]], i, j))
                else:
                    odd.sort(key=lambda v: (v % W // 3, v // W // 3, v % W, v // W))
                    pairs = []
                    win = 18
                    for i in range(k):
                        Di = D[odd[i]]
                        hi = i + win
                        if hi > k:
                            hi = k
                        for j in range(i + 1, hi):
                            pairs.append((Di[odd[j]], i, j))
                pairs.sort()
                matched = [False] * k
                for d, i, j in pairs:
                    if not matched[i] and not matched[j]:
                        matched[i] = True
                        matched[j] = True
                        pe = self.path_edges(odd[i], odd[j])
                        if pe:
                            for x in pe:
                                add_dead(x)
                rem = [odd[i] for i in range(k) if not matched[i]]
            else:
                rem = odd[:]
            while len(rem) >= 2:
                a = rem[0]
                Da = D[a]
                bi = 1
                bd = Da[rem[1]]
                for i in range(2, len(rem)):
                    d = Da[rem[i]]
                    if d < bd:
                        bd = d
                        bi = i
                b = rem.pop(bi)
                rem.pop(0)
                pe = self.path_edges(a, b)
                if pe:
                    for x in pe:
                        add_dead(x)

        return inst_e, inst_p

    def multi_cost(self, inst_e, inst_p):
        el = self.el
        c = 0
        for i in range(len(inst_e)):
            c += el[inst_e[i]] * (2 if inst_p[i] else 1)
        return c

    def cost_of(self, S):
        if not S:
            return 0
        key = frozenset(S)
        c = self.cache.get(key)
        if c is not None:
            return c
        ie, ip = self.build_multi(S)
        c = self.multi_cost(ie, ip)
        if len(self.cache) > 40000:
            self.cache.clear()
        self.cache[key] = c
        return c

    def euler(self, inst_e, inst_p, rng, shuffle):
        N = self.N
        eu = self.eu
        ev = self.ev
        m = len(inst_e)
        inc = [[] for _ in range(N)]
        for i in range(m):
            e = inst_e[i]
            inc[eu[e]].append(i)
            inc[ev[e]].append(i)
        if shuffle and rng is not None:
            for lst in inc:
                if len(lst) > 1:
                    rng.shuffle(lst)
        used = [False] * m
        ptr = [0] * N
        stack = [(self.depot, -1)]
        circuit = []
        while stack:
            u, ei = stack[-1]
            lst = inc[u]
            p = ptr[u]
            ln = len(lst)
            while p < ln and used[lst[p]]:
                p += 1
            ptr[u] = p
            if p < ln:
                i = lst[p]
                used[i] = True
                ptr[u] = p + 1
                e = inst_e[i]
                v = ev[e] if eu[e] == u else eu[e]
                stack.append((v, i))
            else:
                circuit.append(stack.pop())
        circuit.reverse()
        walk = []
        for idx in range(1, len(circuit)):
            i = circuit[idx][1]
            if i < 0:
                return None
            walk.append((inst_e[i], inst_p[i]))
        if len(walk) != m:
            return None
        return walk

    # ---------------- splitting a giant tour ----------------
    def split_tour(self, walk, P):
        eu = self.eu
        ev = self.ev
        el = self.el
        dep = self.depot
        Ddep = self.D[dep]
        B = []
        A = []
        CB = []
        CA = []
        PE = []
        node = dep
        cum = 0
        for e, p in walk:
            nxt = ev[e] if eu[e] == node else eu[e]
            c = el[e] * (2 if p else 1)
            if p:
                B.append(node)
                A.append(nxt)
                CB.append(cum)
                CA.append(cum + c)
                PE.append(e)
            cum += c
            node = nxt
        n = len(PE)
        if n == 0:
            return [[] for _ in range(P)]
        MAXBP = 150
        if n <= MAXBP:
            cand = list(range(n + 1))
        else:
            total = CA[-1]
            step = total / (MAXBP - 1)
            cand = [0]
            j = 0
            for k in range(1, MAXBP - 1):
                th = step * k
                while j < n and CA[j] < th:
                    j += 1
                if j >= n:
                    break
                if j > cand[-1]:
                    cand.append(j)
            if cand[-1] != n:
                cand.append(n)
            cand = sorted(set(cand))
        m = len(cand)
        cm = [[0] * m for _ in range(m)]
        for p in range(m):
            i = cand[p]
            dbi = Ddep[B[i]]
            cbi = CB[i]
            row = cm[p]
            for q in range(p + 1, m):
                j = cand[q] - 1
                row[q] = dbi + CA[j] - cbi + Ddep[A[j]]
        f = [[INF] * m for _ in range(P + 1)]
        pr = [[-1] * m for _ in range(P + 1)]
        f[0][0] = 0
        for k in range(1, P + 1):
            prev = f[k - 1]
            cur = f[k]
            pcur = pr[k]
            for p in range(m):
                best = INF
                bq = -1
                for q in range(p + 1):
                    v = prev[q]
                    if v >= best:
                        continue
                    c = cm[q][p]
                    val = v if v > c else c
                    if val < best:
                        best = val
                        bq = q
                cur[p] = best
                pcur[p] = bq
        segs = []
        p = m - 1
        for k in range(P, 0, -1):
            q = pr[k][p]
            if q < 0:
                q = p
            segs.append(PE[cand[q]:cand[p]])
            p = q
        segs.reverse()
        return segs

    # ---------------- search ----------------
    def make_key(self, costs):
        return (max(costs), tuple(sorted(costs, reverse=True)))

    def lower_bound(self):
        dep = self.depot
        Ddep = self.D[dep]
        el = self.el
        lb = 0
        for e in self.req:
            a = self.eu[e]
            b = self.ev[e]
            v1 = Ddep[a] + 2 * el[e] + Ddep[b]
            v2 = Ddep[b] + 2 * el[e] + Ddep[a]
            v = v1 if v1 < v2 else v2
            if v > lb:
                lb = v
        ie, ip = self.build_multi(self.req)
        tot = self.multi_cost(ie, ip)
        t = (tot + self.P - 1) // self.P
        return lb if lb > t else t

    def try_moves(self, assign, costs, deadline):
        P = self.P
        if P < 2:
            return False
        any_improve = False
        el = self.el
        while time.time() < deadline:
            A = 0
            cA = costs[0]
            for i in range(1, P):
                if costs[i] > cA:
                    cA = costs[i]
                    A = i
            if not assign[A]:
                return any_improve
            cand = sorted(assign[A], key=lambda e: -el[e])
            if len(cand) > 30:
                cand = cand[:30]
            found = False
            oldkey = self.make_key(costs)
            for e in cand:
                if time.time() >= deadline:
                    return any_improve
                A2 = [x for x in assign[A] if x != e]
                cA2 = self.cost_of(A2)
                if cA2 >= cA:
                    continue
                order = sorted((i for i in range(P) if i != A), key=lambda i: costs[i])
                for B in order:
                    cB2 = self.cost_of(assign[B] + [e])
                    if cB2 >= cA:
                        continue
                    nc = list(costs)
                    nc[A] = cA2
                    nc[B] = cB2
                    if self.make_key(nc) < oldkey:
                        assign[A] = A2
                        assign[B] = assign[B] + [e]
                        costs[A] = cA2
                        costs[B] = cB2
                        found = True
                        any_improve = True
                        break
                if found:
                    break
            if not found:
                return any_improve
        return any_improve

    def try_pairs(self, assign, costs, deadline, rng):
        P = self.P
        if P < 2:
            return False
        idx = sorted(range(P), key=lambda i: -costs[i])
        pairs = []
        for i in range(P):
            for j in range(i + 1, P):
                pairs.append((idx[i], idx[j]))
        rng.shuffle(pairs)
        for (A, B) in pairs:
            if time.time() >= deadline:
                return False
            if not assign[A] and not assign[B]:
                continue
            U = assign[A] + assign[B]
            ie, ip = self.build_multi(U)
            walk = self.euler(ie, ip, rng, True)
            if walk is None:
                continue
            segs = self.split_tour(walk, 2)
            c1 = self.cost_of(segs[0])
            c2 = self.cost_of(segs[1])
            nc = list(costs)
            nc[A] = c1
            nc[B] = c2
            if self.make_key(nc) < self.make_key(costs):
                assign[A] = segs[0]
                assign[B] = segs[1]
                costs[A] = c1
                costs[B] = c2
                return True
        return False

    def perturb(self, assign, costs, rng):
        P = self.P
        if P < 2:
            return
        A = 0
        cA = costs[0]
        for i in range(1, P):
            if costs[i] > cA:
                cA = costs[i]
                A = i
        if not assign[A]:
            return
        k = max(1, min(len(assign[A]), max(2, len(assign[A]) // 8)))
        idxs = list(range(len(assign[A])))
        rng.shuffle(idxs)
        mv = set(assign[A][i] for i in idxs[:k])
        assign[A] = [e for e in assign[A] if e not in mv]
        for e in mv:
            B = rng.randrange(P)
            while B == A:
                B = rng.randrange(P)
            assign[B].append(e)
        for i in range(P):
            costs[i] = self.cost_of(assign[i])

    def solve(self, deadline):
        rng = random.Random(987654321)
        self.build_apsp()
        P = self.P
        req = self.req
        best = None
        trials = 1 if P == 1 else 3
        for _ in range(trials):
            ie, ip = self.build_multi(req)
            walk = self.euler(ie, ip, rng, True)
            if walk is None:
                continue
            assign = self.split_tour(walk, P)
            costs = [self.cost_of(a) for a in assign]
            key = self.make_key(costs)
            if best is None or key < best[0]:
                best = (key, assign, costs)
        if best is None:
            return [list(req)] + [[] for _ in range(P - 1)]
        bestkey, bestassign, bestcosts = best
        if P > 1:
            lb = self.lower_bound()
            cur_assign = [list(a) for a in bestassign]
            cur_costs = list(bestcosts)
            noimp = 0
            while time.time() < deadline and bestkey[0] > lb and noimp < 14:
                improved = False
                if self.try_moves(cur_assign, cur_costs, deadline):
                    improved = True
                elif self.try_pairs(cur_assign, cur_costs, deadline, rng):
                    improved = True
                if improved:
                    k = self.make_key(cur_costs)
                    if k < bestkey:
                        bestkey = k
                        bestassign = [list(a) for a in cur_assign]
                        bestcosts = list(cur_costs)
                        noimp = 0
                    else:
                        noimp += 1
                else:
                    cur_assign = [list(a) for a in bestassign]
                    cur_costs = list(bestcosts)
                    self.perturb(cur_assign, cur_costs, rng)
                    noimp += 1
        return bestassign

    # ---------------- output ----------------
    def routes(self, assign):
        out = []
        for S in assign:
            if not S:
                out.append([])
                continue
            ie, ip = self.build_multi(S)
            walk = self.euler(ie, ip, None, False)
            if walk is None:
                return None
            out.append(walk)
        return out

    def validate(self, walks):
        eu = self.eu
        ev = self.ev
        plowed = set()
        for walk in walks:
            node = self.depot
            for e, p in walk:
                a = eu[e]
                b = ev[e]
                if node == a:
                    node = b
                elif node == b:
                    node = a
                else:
                    return False
                if p:
                    plowed.add(e)
            if node != self.depot:
                return False
        for e in self.req:
            if e not in plowed:
                return False
        return True

    def safe_routes(self):
        if self.D is None:
            self.build_apsp()
        walk = []
        node = self.depot
        for e in self.req:
            a = self.eu[e]
            b = self.ev[e]
            pe = self.path_edges(node, a)
            if pe is None:
                pe = []
            for x in pe:
                walk.append((x, 0))
            walk.append((e, 1))
            node = b
        pe = self.path_edges(node, self.depot)
        if pe is None:
            pe = []
        for x in pe:
            walk.append((x, 0))
        return [walk] + [[] for _ in range(self.P - 1)]

    def walk_to_moves(self, walk):
        W = self.W
        node = self.depot
        out = []
        for e, p in walk:
            a = self.eu[e]
            b = self.ev[e]
            if node == a:
                nxt = b
            elif node == b:
                nxt = a
            else:
                return None
            ax = node % W
            ay = node // W
            bx = nxt % W
            by = nxt // W
            if bx == ax + 1:
                c = 'E'
            elif bx == ax - 1:
                c = 'W'
            elif by == ay + 1:
                c = 'N'
            elif by == ay - 1:
                c = 'S'
            else:
                return None
            out.append(c if p else c.lower())
            node = nxt
        return ''.join(out)


def solve_round(W, H, P, dx, dy, streets, t0):
    sv = Solver(W, H, P, dx, dy, streets)
    deadline = t0 + 11.5
    walks = None
    try:
        assign = sv.solve(deadline)
        walks = sv.routes(assign)
        if walks is not None and not sv.validate(walks):
            walks = None
    except Exception:
        walks = None
    if walks is None:
        try:
            walks = sv.safe_routes()
            if not sv.validate(walks):
                walks = None
        except Exception:
            walks = None
    if walks is None:
        return ['.' for _ in range(P)]
    res = []
    for w in walks:
        m = None
        try:
            m = sv.walk_to_moves(w)
        except Exception:
            m = None
        if not m:
            m = '.'
        res.append(m)
    while len(res) < P:
        res.append('.')
    return res[:P]


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474), timeout=8.0)
    except Exception:
        sys.exit(1)
    sock.settimeout(None)
    try:
        sock.sendall((name + '\n').encode('ascii'))
    except Exception:
        sys.exit(1)
    f = sock.makefile('rb')
    while True:
        try:
            line = f.readline()
        except Exception:
            break
        if not line:
            break
        try:
            s = line.decode('ascii')
        except Exception:
            continue
        if s.endswith('\n'):
            s = s[:-1]
        if not s.startswith('ROUND '):
            if s.strip() == 'TOURNAMENT_END':
                break
            continue
        t0 = time.time()
        try:
            parts = s.split()
            rnum = int(parts[1])
            W = int(parts[2])
            H = int(parts[3])
            P = int(parts[4])
            dx = int(parts[5])
            dy = int(parts[6])
            S = int(parts[7])
        except Exception:
            continue
        streets = []
        ok = True
        for _ in range(S):
            try:
                l = f.readline()
            except Exception:
                ok = False
                break
            if not l:
                ok = False
                break
            pp = l.split()
            try:
                streets.append((int(pp[1]), int(pp[2]), int(pp[3]), int(pp[4]),
                                int(pp[5]), int(pp[6])))
            except Exception:
                ok = False
                break
        if not ok:
            continue
        try:
            moves = solve_round(W, H, P, dx, dy, streets, t0)
        except Exception:
            moves = ['.' for _ in range(P)]
        out = []
        for k in range(P):
            m = moves[k] if k < len(moves) else '.'
            if not m:
                m = '.'
            out.append('ROUTE %d %d %s\n' % (rnum, k, m))
        try:
            sock.sendall(''.join(out).encode('ascii'))
        except Exception:
            break
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
