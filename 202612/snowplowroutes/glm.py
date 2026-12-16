# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM-4.6
import os
import sys
import socket
import heapq
import time
import random

INF = 1 << 60


def dijkstra(s, adj, N):
    dist = [INF] * N
    dist[s] = 0
    h = [(0, s)]
    push = heapq.heappush
    pop = heapq.heappop
    while h:
        d, u = pop(h)
        if d > dist[u]:
            continue
        for v, w, _ in adj[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                push(h, (nd, v))
    return dist


def solve(W, H, P, depot, streets, t0):
    deadline = t0 + 18.0

    def nid(x, y):
        return y * W + x

    N = W * H
    adj = [[] for _ in range(N)]
    edges = []
    req = []
    for (x1, y1, x2, y2, ln, rq) in streets:
        u = nid(x1, y1)
        v = nid(x2, y2)
        eid = len(edges)
        edges.append((u, v, ln, rq))
        adj[u].append((v, ln, eid))
        adj[v].append((u, ln, eid))
        if rq:
            req.append(eid)
    L = [e[2] for e in edges]
    depot_id = nid(depot[0], depot[1])

    sources = set()
    sources.add(depot_id)
    for eid in req:
        sources.add(edges[eid][0])
        sources.add(edges[eid][1])
    D = {}
    for s in sources:
        D[s] = dijkstra(s, adj, N)

    DIRC = {(0, 1): 'n', (0, -1): 's', (1, 0): 'e', (-1, 0): 'w'}
    MOV = {'n': (0, 1), 's': (0, -1), 'e': (1, 0), 'w': (-1, 0)}

    def step_char(u, v):
        return DIRC[(v % W - u % W, v // W - u // W)]

    def path_moves(a, b):
        if a == b:
            return ''
        Db = D[b]
        out = []
        cur = a
        while cur != b:
            dc = Db[cur]
            for v, w, _ in adj[cur]:
                if Db[v] + w == dc:
                    out.append(DIRC[(v % W - cur % W, v // W - cur // W)])
                    cur = v
                    break
            else:
                raise RuntimeError('no path')
        return ''.join(out)

    def route_cost(r):
        if not r:
            return 0
        c = D[depot_id][r[0][0]] + 2 * L[r[0][2]]
        prev = r[0][1]
        for k in range(1, len(r)):
            a, b, e = r[k]
            c += D[prev][a] + 2 * L[e]
            prev = b
        return c + D[prev][depot_id]

    def intra_improve(route):
        n = len(route)
        if n < 2:
            return False
        pe = [0] * (n + 1)
        ns = [0] * (n + 1)
        g = [0] * (n + 1)
        for j in range(n + 1):
            pe[j] = depot_id if j == 0 else route[j - 1][1]
            ns[j] = depot_id if j == n else route[j][0]
            g[j] = D[pe[j]][ns[j]]
        Dpe = [D[x] for x in pe]
        Dns = [D[x] for x in ns]
        for i in range(n):
            if (i & 63) == 0 and time.monotonic() >= deadline:
                return False
            a, b, e = route[i]
            le2 = 2 * L[e]
            Dm = Dpe[i][ns[i + 1]]
            drm = Dm - g[i] - le2 - g[i + 1]
            for j in range(n):
                if j < i:
                    dpe = Dpe[j]
                    dns = Dns[j]
                    gg = g[j]
                elif j == i:
                    dpe = Dpe[i]
                    dns = Dns[i + 1]
                    gg = Dm
                else:
                    dpe = Dpe[j + 1]
                    dns = Dns[j + 1]
                    gg = g[j + 1]
                d = drm + dpe[a] + le2 + dns[b] - gg
                if d < 0:
                    item = route.pop(i)
                    route.insert(j, item)
                    return True
                d = drm + dpe[b] + le2 + dns[a] - gg
                if d < 0:
                    route.pop(i)
                    route.insert(j, (b, a, e))
                    return True
        return False

    def gap_arrays(r):
        m = len(r)
        pe = [0] * (m + 1)
        ns = [0] * (m + 1)
        g = [0] * (m + 1)
        for j in range(m + 1):
            pe[j] = depot_id if j == 0 else r[j - 1][1]
            ns[j] = depot_id if j == m else r[j][0]
            g[j] = D[pe[j]][ns[j]]
        return pe, ns, g

    def try_relocate(routes, costs):
        w = max(range(P), key=lambda p: costs[p])
        rw = routes[w]
        n = len(rw)
        if n == 0:
            return None
        pe, ns, g = gap_arrays(rw)
        cur_max = costs[w]
        best = None
        for q in range(P):
            if q == w:
                continue
            if time.monotonic() >= deadline:
                break
            rq = routes[q]
            mq = len(rq)
            qpe, qns, qg = gap_arrays(rq)
            Dq_pe = [D[x] for x in qpe]
            Dq_ns = [D[x] for x in qns]
            other_max = 0
            for p in range(P):
                if p != w and p != q and costs[p] > other_max:
                    other_max = costs[p]
            base_sum = costs[w] + costs[q]
            for i in range(n):
                if (i & 31) == 0 and time.monotonic() >= deadline:
                    break
                a, b, e = rw[i]
                le2 = 2 * L[e]
                Dm = D[pe[i]][ns[i + 1]]
                drm = Dm - g[i] - le2 - g[i + 1]
                cw = costs[w] + drm
                for j in range(mq + 1):
                    gg = qg[j]
                    dpe = Dq_pe[j]
                    dns = Dq_ns[j]
                    cq = costs[q] + dpe[a] + le2 + dns[b] - gg
                    nm = cw if cw > cq else cq
                    if nm < other_max:
                        nm = other_max
                    if nm < cur_max or (nm == cur_max and cw + cq < base_sum):
                        key = (nm, cw + cq)
                        if best is None or key < best[0]:
                            best = (key, ('s', i, q, j, a, b, e))
                    cq = costs[q] + dpe[b] + le2 + dns[a] - gg
                    nm = cw if cw > cq else cq
                    if nm < other_max:
                        nm = other_max
                    if nm < cur_max or (nm == cur_max and cw + cq < base_sum):
                        key = (nm, cw + cq)
                        if best is None or key < best[0]:
                            best = (key, ('s', i, q, j, b, a, e))
            for i in range(n - 1):
                if (i & 31) == 0 and time.monotonic() >= deadline:
                    break
                a1, b1, e1 = rw[i]
                a2, b2, e2 = rw[i + 1]
                Dm = D[pe[i]][ns[i + 2]]
                drm = Dm - g[i] - 2 * L[e1] - g[i + 1] - 2 * L[e2] - g[i + 2]
                cw = costs[w] + drm
                for j in range(mq + 1):
                    gg = qg[j]
                    dpe = Dq_pe[j]
                    dns = Dq_ns[j]
                    for blk in (((a1, b1, e1), (a2, b2, e2)),
                                ((b2, a2, e2), (b1, a1, e1))):
                        (x1, y1, f1), (x2, y2, f2) = blk
                        cq = costs[q] + dpe[x1] + 2 * L[f1] + D[y1][x2] \
                            + 2 * L[f2] + dns[y2] - gg
                        nm = cw if cw > cq else cq
                        if nm < other_max:
                            nm = other_max
                        if nm < cur_max or (nm == cur_max and cw + cq < base_sum):
                            key = (nm, cw + cq)
                            if best is None or key < best[0]:
                                best = (key, ('p', i, q, j, blk))
        if best is None:
            return None
        mv = best[1]
        q = mv[2]
        if mv[0] == 's':
            _, i, q, j, x, y, e = mv
            routes[w].pop(i)
            routes[q].insert(j, (x, y, e))
        else:
            _, i, q, j, blk = mv
            routes[w].pop(i)
            routes[w].pop(i)
            routes[q][j:j] = list(blk)
        costs[w] = route_cost(routes[w])
        costs[q] = route_cost(routes[q])
        return (w, q)

    def try_swap(routes, costs):
        w = max(range(P), key=lambda p: costs[p])
        rw = routes[w]
        n = len(rw)
        if n == 0:
            return None
        pe, ns, g = gap_arrays(rw)
        cur_max = costs[w]
        for q in range(P):
            if q == w:
                continue
            rq = routes[q]
            mq = len(rq)
            if mq == 0:
                continue
            qpe, qns, qg = gap_arrays(rq)
            other_max = 0
            for p in range(P):
                if p != w and p != q and costs[p] > other_max:
                    other_max = costs[p]
            base_sum = costs[w] + costs[q]
            for i in range(n):
                if (i & 15) == 0 and time.monotonic() >= deadline:
                    return None
                a, b, e = rw[i]
                Dpe = D[pe[i]]
                Dns = D[ns[i + 1]]
                Dm = Dpe[ns[i + 1]]
                drm = Dm - g[i] - 2 * L[e] - g[i + 1]
                for h in range(mq):
                    c, d, f2 = rq[h]
                    Dqpe = D[qpe[h]]
                    Dqns = D[qns[h + 1]]
                    Dmq = Dqpe[qns[h + 1]]
                    drq = Dmq - qg[h] - 2 * L[f2] - qg[h + 1]
                    for (x1, y1) in ((a, b), (b, a)):
                        for (x2, y2) in ((c, d), (d, c)):
                            cw = costs[w] + drm + Dpe[x2] + 2 * L[f2] \
                                + Dns[y2] - Dm
                            cq = costs[q] + drq + Dqpe[x1] + 2 * L[e] \
                                + Dqns[y1] - Dmq
                            nm = cw if cw > cq else cq
                            if nm < other_max:
                                nm = other_max
                            if nm < cur_max or (nm == cur_max
                                                and cw + cq < base_sum):
                                rw[i] = (x2, y2, f2)
                                rq[h] = (x1, y1, e)
                                costs[w] = route_cost(rw)
                                costs[q] = route_cost(rq)
                                return (w, q)
        return None

    def local_search(routes, costs):
        for p in range(P):
            while intra_improve(routes[p]):
                costs[p] = route_cost(routes[p])
                if time.monotonic() >= deadline:
                    return
        while time.monotonic() < deadline:
            ch = try_relocate(routes, costs)
            if ch is None:
                ch = try_swap(routes, costs)
            if ch is None:
                return
            for p in ch:
                while intra_improve(routes[p]):
                    costs[p] = route_cost(routes[p])
                    if time.monotonic() >= deadline:
                        return

    def perturb(routes, costs):
        for _ in range(random.randint(2, 4)):
            nonempty = [p for p in range(P) if routes[p]]
            if not nonempty:
                break
            a = random.choice(nonempty)
            b = random.randrange(P - 1) if P > 1 else 0
            if b >= a:
                b += 1
            i = random.randrange(len(routes[a]))
            x, y, e = routes[a].pop(i)
            if random.random() < 0.5:
                x, y = y, x
            j = random.randrange(len(routes[b]) + 1)
            routes[b].insert(j, (x, y, e))
        for p in range(P):
            costs[p] = route_cost(routes[p])

    def build_strings(routes):
        res = []
        for r in routes:
            parts = []
            cur = depot_id
            for (a, b, e) in r:
                parts.append(path_moves(cur, a))
                parts.append(step_char(a, b).upper())
                cur = b
            parts.append(path_moves(cur, depot_id))
            s = ''.join(parts)
            res.append(s if s else '.')
        return res

    def validate(strs):
        plowed = set()
        for s in strs:
            if s == '.':
                continue
            x, y = depot
            for ch in s:
                dx, dy = MOV[ch.lower()]
                nx, ny = x + dx, y + dy
                if not (0 <= nx < W and 0 <= ny < H):
                    return False
                u = nid(x, y)
                v = nid(nx, ny)
                eid = -1
                for vv, ww, ee in adj[u]:
                    if vv == v:
                        eid = ee
                        break
                if eid < 0:
                    return False
                if ch.isupper():
                    plowed.add(eid)
                x, y = nx, ny
            if (x, y) != depot:
                return False
        for eid in req:
            if eid not in plowed:
                return False
        return True

    def fallback_strings():
        unplowed = set(req)
        route = []
        cur = depot_id
        while unplowed:
            Dc = D[cur]
            best = None
            bd = -1
            for eid in unplowed:
                u, v, ln, _ = edges[eid]
                du = Dc[u]
                dv = Dc[v]
                d = du if du < dv else dv
                if best is None or d < bd:
                    bd = d
                    best = eid
            u, v, ln, _ = edges[best]
            if Dc[u] <= Dc[v]:
                a, b = u, v
            else:
                a, b = v, u
            route.append((a, b, best))
            cur = b
            unplowed.discard(best)
        return build_strings([route] + [[]] * (P - 1))

    # ---- greedy path-scanning construction ----
    routes = [[] for _ in range(P)]
    unplowed = set(req)
    total = 2 * sum(L[e] for e in req)
    LB = total / P
    for p in range(P):
        cur = depot_id
        c = 0
        target = LB if p < P - 1 else float('inf')
        while c < target and unplowed:
            Dc = D[cur]
            best = None
            bd = -1
            for eid in unplowed:
                u, v, ln, _ = edges[eid]
                du = Dc[u]
                dv = Dc[v]
                d = du if du < dv else dv
                if best is None or d < bd:
                    bd = d
                    best = eid
            u, v, ln, _ = edges[best]
            if Dc[u] <= Dc[v]:
                a, b = u, v
            else:
                a, b = v, u
            routes[p].append((a, b, best))
            c += Dc[a] + 2 * ln
            cur = b
            unplowed.discard(best)

    try:
        costs = [route_cost(r) for r in routes]
        local_search(routes, costs)
        best_routes = [r[:] for r in routes]
        best_costs = costs[:]
        best_key = (max(best_costs), sum(best_costs))
        noimp = 0
        while time.monotonic() < deadline - 0.5 and noimp < 400:
            routes = [r[:] for r in best_routes]
            costs = best_costs[:]
            perturb(routes, costs)
            local_search(routes, costs)
            key = (max(costs), sum(costs))
            if key < best_key:
                best_key = key
                best_routes = [r[:] for r in routes]
                best_costs = costs[:]
                noimp = 0
            else:
                noimp += 1
        strs = build_strings(best_routes)
        if not validate(strs):
            raise RuntimeError('bad')
    except Exception:
        try:
            strs = fallback_strings()
            if not validate(strs):
                raise RuntimeError('bad')
        except Exception:
            strs = ['.'] * P
    return strs


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)
    f = sock.makefile('rb')
    sock.sendall((name + '\n').encode('ascii'))
    while True:
        line = f.readline()
        if not line:
            return
        try:
            s = line.decode('ascii').strip()
        except Exception:
            continue
        if not s:
            continue
        if s.startswith('ROUND'):
            parts = s.split()
            rnd = int(parts[1])
            W = int(parts[2])
            H = int(parts[3])
            P = int(parts[4])
            dx = int(parts[5])
            dy = int(parts[6])
            S = int(parts[7])
            t0 = time.monotonic()
            streets = []
            for _ in range(S):
                ln = f.readline().decode('ascii').split()
                streets.append((int(ln[1]), int(ln[2]), int(ln[3]),
                                int(ln[4]), int(ln[5]), int(ln[6])))
            try:
                strs = solve(W, H, P, (dx, dy), streets, t0)
            except Exception:
                strs = ['.'] * P
            out = ''.join('ROUTE %d %d %s\n' % (rnd, k, strs[k])
                          for k in range(P))
            sock.sendall(out.encode('ascii'))
        elif s.startswith('TOURNAMENT_END'):
            return
        # OK / INVALID / END_ROUND: nothing to send


main()
