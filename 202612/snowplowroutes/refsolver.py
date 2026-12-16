"""Reference heuristic for SnowplowRoutes (not shown to models).

Route-first, cluster-second: a giant tour over the required streets
(nearest-neighbour), split optimally into P routes by DP, then local search
(relocate/swap between routes, 2-opt/or-opt/flip inside routes) with random
restarts of the giant tour until the deadline.

A route is a list of oriented required arcs: arc 2i drives street i from its
first endpoint to its second, arc 2i+1 the other way.
"""
import heapq
import random
import time

DIRS = {(0, 1): 'N', (1, 0): 'E', (0, -1): 'S', (-1, 0): 'W'}


class Instance:
    def __init__(self, W, H, P, depot, streets):
        self.W, self.H, self.P = W, H, P
        nid = lambda x, y: y * W + x
        self.xy = [(i % W, i // W) for i in range(W * H)]
        self.depot = nid(*depot)
        adj = [[] for _ in range(W * H)]
        self.tail, self.head, self.alen = [], [], []
        self.req = []
        for i, (x1, y1, x2, y2, ln, req) in enumerate(streets):
            a, b = nid(x1, y1), nid(x2, y2)
            adj[a].append((b, ln))
            adj[b].append((a, ln))
            if req:
                self.req.append(i)
                self.tail += [a, b]
                self.head += [b, a]
                self.alen += [2 * ln, 2 * ln]
        self.adj = adj
        n = W * H
        self.D, self.par = [], []
        for s in range(n):
            d = [1 << 60] * n
            p = [-1] * n
            d[s] = 0
            pq = [(0, s)]
            while pq:
                du, u = heapq.heappop(pq)
                if du > d[u]:
                    continue
                for v, ln in adj[u]:
                    nd = du + ln
                    if nd < d[v]:
                        d[v] = nd
                        p[v] = u
                        heapq.heappush(pq, (nd, v))
            self.D.append(d)
            self.par.append(p)
        self.nreq = len(self.req)

    def cost(self, route):
        if not route:
            return 0
        D, tl, hd, al = self.D, self.tail, self.head, self.alen
        c = D[self.depot][tl[route[0]]]
        prev = None
        for a in route:
            if prev is not None:
                c += D[hd[prev]][tl[a]]
            c += al[a]
            prev = a
        return c + D[hd[prev]][self.depot]

    def path(self, a, b):
        """Nodes from a to b (exclusive of a) along a shortest path."""
        out = []
        p = self.par[a]
        while b != a:
            out.append(b)
            b = p[b]
        out.reverse()
        return out


def to_moves(inst, route):
    xy = inst.xy
    out = []
    cur = inst.depot

    def drive(to):
        nonlocal cur
        for v in inst.path(cur, to):
            (x0, y0), (x1, y1) = xy[cur], xy[v]
            out.append(DIRS[(x1 - x0, y1 - y0)].lower())
            cur = v

    for a in route:
        drive(inst.tail[a])
        (x0, y0), (x1, y1) = xy[inst.tail[a]], xy[inst.head[a]]
        out.append(DIRS[(x1 - x0, y1 - y0)])
        cur = inst.head[a]
    drive(inst.depot)
    return ''.join(out)


def giant_tour(inst, rng, noise=0.0):
    D, tl, hd = inst.D, inst.tail, inst.head
    left = set(range(inst.nreq))
    cur = inst.depot
    tour = []
    while left:
        best, ba = None, None
        for i in left:
            for a in (2 * i, 2 * i + 1):
                d = D[cur][tl[a]] * (1.0 + noise * rng.random())
                if best is None or d < best:
                    best, ba = d, a
        tour.append(ba)
        left.discard(ba >> 1)
        cur = hd[ba]
    return tour


def split(inst, tour, P):
    """Optimal min-max split of a giant tour into at most P consecutive
    pieces (binary search on the makespan with a greedy feasibility test)."""
    D, tl, hd, al, dep = inst.D, inst.tail, inst.head, inst.alen, inst.depot
    n = len(tour)

    def pieces(limit):
        cuts = []
        i = 0
        while i < n:
            c = D[dep][tl[tour[i]]] + al[tour[i]]
            if c + D[hd[tour[i]]][dep] > limit:
                return None
            j = i + 1
            while j < n:
                nc = c + D[hd[tour[j - 1]]][tl[tour[j]]] + al[tour[j]]
                if nc + D[hd[tour[j]]][dep] > limit:
                    break
                c = nc
                j += 1
            cuts.append((i, j))
            i = j
            if len(cuts) > P:
                return None
        return cuts

    lo, hi = 0, inst.cost(tour)
    best = pieces(hi)
    while lo < hi:
        mid = (lo + hi) // 2
        r = pieces(mid)
        if r is not None:
            hi, best = mid, r
        else:
            lo = mid + 1
    routes = [tour[i:j] for i, j in best]
    while len(routes) < P:
        routes.append([])
    return routes


def best_insert(inst, route, a_street):
    """Cheapest position and orientation to insert street (index into req)."""
    D, tl, hd, al, dep = inst.D, inst.tail, inst.head, inst.alen, inst.depot
    best = None
    n = len(route)
    for a in (2 * a_street, 2 * a_street + 1):
        for pos in range(n + 1):
            u = dep if pos == 0 else hd[route[pos - 1]]
            v = dep if pos == n else tl[route[pos]]
            delta = D[u][tl[a]] + al[a] + D[hd[a]][v] - D[u][v]
            if best is None or delta < best[0]:
                best = (delta, pos, a)
    return best


def improve_route(inst, route, deadline):
    """2-opt (segment reversal with flips) and single-arc flips, first improvement."""
    D, tl, hd, al, dep = inst.D, inst.tail, inst.head, inst.alen, inst.depot
    improved = True
    while improved and time.monotonic() < deadline:
        improved = False
        n = len(route)
        for i in range(n):
            for j in range(i, n):
                u = dep if i == 0 else hd[route[i - 1]]
                v = dep if j == n - 1 else tl[route[j + 1]]
                old = D[u][tl[route[i]]] + D[hd[route[j]]][v]
                inner_old = sum(D[hd[route[k]]][tl[route[k + 1]]] for k in range(i, j))
                rev = [a ^ 1 for a in reversed(route[i:j + 1])]
                new = D[u][tl[rev[0]]] + D[hd[rev[-1]]][v]
                inner_new = sum(D[hd[rev[k]]][tl[rev[k + 1]]] for k in range(len(rev) - 1))
                if new + inner_new < old + inner_old:
                    route[i:j + 1] = rev
                    improved = True
            if time.monotonic() > deadline:
                break
    return route


def local_search(inst, routes, deadline, rng):
    costs = [inst.cost(r) for r in routes]
    while time.monotonic() < deadline:
        order = sorted(range(len(routes)), key=lambda k: -costs[k])
        k = order[0]
        moved = False
        # relocate a street from the longest route to the best other route
        for idx in rng.sample(range(len(routes[k])), len(routes[k])):
            a = routes[k][idx]
            rest = routes[k][:idx] + routes[k][idx + 1:]
            ck = inst.cost(rest)
            for m in order[1:]:
                delta, pos, aa = best_insert(inst, routes[m], a >> 1)
                if max(ck, costs[m] + delta) < costs[k]:
                    routes[k] = rest
                    routes[m] = routes[m][:pos] + [aa] + routes[m][pos:]
                    costs[k], costs[m] = ck, costs[m] + delta
                    moved = True
                    break
            if moved or time.monotonic() > deadline:
                break
        if moved:
            continue
        # reinsert inside the longest route
        for idx in range(len(routes[k])):
            a = routes[k][idx]
            rest = routes[k][:idx] + routes[k][idx + 1:]
            delta, pos, aa = best_insert(inst, rest, a >> 1)
            if inst.cost(rest) + delta < costs[k]:
                routes[k] = rest[:pos] + [aa] + rest[pos:]
                costs[k] = inst.cost(routes[k])
                moved = True
                break
        if moved:
            continue
        before = costs[k]
        routes[k] = improve_route(inst, routes[k], deadline)
        costs[k] = inst.cost(routes[k])
        if costs[k] < before:
            continue
        break
    return routes, costs


def solve(W, H, P, depot, streets, seconds, seed=1):
    t0 = time.monotonic()
    deadline = t0 + seconds
    inst = Instance(W, H, P, depot, streets)
    rng = random.Random(seed)
    best = None
    it = 0
    while time.monotonic() < deadline:
        tour = giant_tour(inst, rng, noise=0.0 if it == 0 else 0.6)
        routes = split(inst, tour, P)
        routes, costs = local_search(inst, routes, deadline, rng)
        if best is None or max(costs) < best[0]:
            best = (max(costs), [r[:] for r in routes])
        it += 1
    return best[0], [to_moves(inst, r) for r in best[1]], it
