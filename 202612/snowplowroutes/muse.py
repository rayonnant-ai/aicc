# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
import time
import math
import heapq
import random

INF = 10 ** 18
DIR_LOWER = {(0, 1): 'n', (1, 0): 'e', (0, -1): 's', (-1, 0): 'w'}
DIR_UPPER = {(0, 1): 'N', (1, 0): 'E', (0, -1): 'S', (-1, 0): 'W'}


class Solver:
    def __init__(self, W, H, P, depot_x, depot_y, streets, deadline):
        self.W = W
        self.H = H
        self.P = P
        self.depot_x = depot_x
        self.depot_y = depot_y
        self.depot_node = depot_y * W + depot_x
        self.deadline = deadline
        self.N = W * H
        adj = [[] for _ in range(self.N)]
        self.streets = streets
        # required edge arrays, indexed by required-id 0..R-1
        self.ru = []
        self.rv = []
        self.rl = []
        self.rx1 = []
        self.ry1 = []
        self.rx2 = []
        self.ry2 = []
        self.mx = []
        self.my = []
        for (x1, y1, x2, y2, ln, req) in streets:
            u = y1 * W + x1
            v = y2 * W + x2
            dx = x2 - x1
            dy = y2 - y1
            ch = DIR_LOWER[(dx, dy)]
            rch = DIR_LOWER[(-dx, -dy)]
            adj[u].append((v, ln, ch))
            adj[v].append((u, ln, rch))
            if req:
                self.ru.append(u)
                self.rv.append(v)
                self.rl.append(ln)
                self.rx1.append(x1)
                self.ry1.append(y1)
                self.rx2.append(x2)
                self.ry2.append(y2)
                self.mx.append((x1 + x2) * 0.5)
                self.my.append((y1 + y2) * 0.5)
        self.adj = adj
        self.R = len(self.ru)
        # relevant nodes: depot first, then required endpoints
        src_nodes = [self.depot_node]
        seen = {self.depot_node}
        for i in range(self.R):
            for nd in (self.ru[i], self.rv[i]):
                if nd not in seen:
                    seen.add(nd)
                    src_nodes.append(nd)
        self.src_nodes = src_nodes
        self.node_to_s = {nd: i for i, nd in enumerate(src_nodes)}
        self.depot_s = 0
        self.rus = [self.node_to_s[self.ru[i]] for i in range(self.R)]
        self.rvs = [self.node_to_s[self.rv[i]] for i in range(self.R)]
        M = len(src_nodes)
        self.M = M
        D = [[0] * M for _ in range(M)]
        self.prev_node = []
        self.prev_char = []
        # Dijkstra from every relevant node
        for si, src in enumerate(src_nodes):
            dist = [INF] * self.N
            prev = [-1] * self.N
            pch = [''] * self.N
            dist[src] = 0
            heap = [(0, src)]
            while heap:
                d, u = heapq.heappop(heap)
                if d != dist[u]:
                    continue
                for (v, w, ch) in adj[u]:
                    nd = d + w
                    if nd < dist[v]:
                        dist[v] = nd
                        prev[v] = u
                        pch[v] = ch
                        heapq.heappush(heap, (nd, v))
            row = D[si]
            for sj, nd in enumerate(src_nodes):
                row[sj] = dist[nd]
            self.prev_node.append(prev)
            self.prev_char.append(pch)
        self.D = D
        self.rng = random.Random(1234567 + self.R * 131 + P * 17 + W)

    # ---------- basic tour helpers ----------
    def ent_ext(self, e, flipped):
        if flipped:
            return self.rvs[e], self.rus[e]
        return self.rus[e], self.rvs[e]

    def tour_cost(self, order, orient):
        D = self.D
        total = 0
        cur = self.depot_s
        for e, fl in zip(order, orient):
            ent, ext = self.ent_ext(e, fl)
            total += D[cur][ent] + 2 * self.rl[e]
            cur = ext
        total += D[cur][self.depot_s]
        return total

    def make_ent_ext(self, order, orient):
        ent = [0] * len(order)
        ext = [0] * len(order)
        for i, (e, fl) in enumerate(zip(order, orient)):
            a, b = self.ent_ext(e, fl)
            ent[i] = a
            ext[i] = b
        return ent, ext

    def best_insertion(self, order, orient, e):
        D = self.D
        ln = 2 * self.rl[e]
        if not order:
            delta = D[self.depot_s][self.rus[e]] + D[self.rvs[e]][self.depot_s] + ln
            return delta, 0, False
        ent, ext = self.make_ent_ext(order, orient)
        n = len(order)
        best_delta = INF
        best_pos = 0
        best_fl = False
        eu = self.rus[e]
        ev = self.rvs[e]
        for pos in range(n + 1):
            prev = self.depot_s if pos == 0 else ext[pos - 1]
            nxt = self.depot_s if pos == n else ent[pos]
            bridge = D[prev][nxt]
            # orientation eu -> ev
            d1 = -bridge + D[prev][eu] + D[ev][nxt] + ln
            if d1 < best_delta:
                best_delta = d1
                best_pos = pos
                best_fl = False
            d2 = -bridge + D[prev][ev] + D[eu][nxt] + ln
            if d2 < best_delta:
                best_delta = d2
                best_pos = pos
                best_fl = True
        return best_delta, best_pos, best_fl

    def removal_delta(self, order, orient, pos):
        D = self.D
        ent, ext = self.make_ent_ext(order, orient)
        e = order[pos]
        prev = self.depot_s if pos == 0 else ext[pos - 1]
        nxt = self.depot_s if pos == len(order) - 1 else ent[pos + 1]
        return -2 * self.rl[e] - D[prev][ent[pos]] - D[ext[pos]][nxt] + D[prev][nxt]

    # ---------- local search ----------
    def _find_best_relocate(self, order, orient, ent, ext):
        D = self.D
        n = len(order)
        best_delta = -1
        best = None
        for i in range(n):
            e = order[i]
            ln = self.rl[e]
            prev = self.depot_s if i == 0 else ext[i - 1]
            nxt = self.depot_s if i == n - 1 else ent[i + 1]
            rem = -2 * ln - D[prev][ent[i]] - D[ext[i]][nxt] + D[prev][nxt]
            ent_s = ent[:i] + ent[i + 1:]
            ext_s = ext[:i] + ext[i + 1:]
            m = len(ent_s)
            ei = ent[i]
            xi = ext[i]
            for k in range(n):
                if k == i:
                    continue
                p2 = self.depot_s if k == 0 else ext_s[k - 1]
                n2 = self.depot_s if k == m else ent_s[k]
                bridge = D[p2][n2]
                d1 = rem - bridge + D[p2][ei] + D[xi][n2] + 2 * ln
                if d1 < best_delta:
                    best_delta = d1
                    best = (i, k, False)
                d2 = rem - bridge + D[p2][xi] + D[ei][n2] + 2 * ln
                if d2 < best_delta:
                    best_delta = d2
                    best = (i, k, True)
        if best is None:
            return None
        return (best_delta, best[0], best[1], best[2])

    def local_search(self, order, orient, max_passes=25):
        n = len(order)
        if n <= 1:
            return self.tour_cost(order, orient)
        D = self.D
        cost = self.tour_cost(order, orient)
        ent, ext = self.make_ent_ext(order, orient)
        depot = self.depot_s
        for _pass in range(max_passes):
            improved = False
            # single flips
            for i in range(n):
                prev = depot if i == 0 else ext[i - 1]
                nxt = depot if i == n - 1 else ent[i + 1]
                old = D[prev][ent[i]] + D[ext[i]][nxt]
                new = D[prev][ext[i]] + D[ent[i]][nxt]
                if new < old:
                    orient[i] = not orient[i]
                    ent[i], ext[i] = ext[i], ent[i]
                    cost += new - old
                    improved = True
            # 2-opt (reversing a segment flips its edges; internal links unchanged)
            for i in range(n - 1):
                prev = depot if i == 0 else ext[i - 1]
                for j in range(i + 1, n):
                    if i == 0 and j == n - 1:
                        continue
                    nxt = depot if j == n - 1 else ent[j + 1]
                    old = D[prev][ent[i]] + D[ext[j]][nxt]
                    new = D[prev][ext[j]] + D[ent[i]][nxt]
                    if new < old:
                        seg_o = order[i:j + 1]
                        seg_f = orient[i:j + 1]
                        order[i:j + 1] = seg_o[::-1]
                        orient[i:j + 1] = [not x for x in seg_f[::-1]]
                        for k in range(i, j + 1):
                            a, b = self.ent_ext(order[k], orient[k])
                            ent[k] = a
                            ext[k] = b
                        cost += new - old
                        improved = True
            # relocate single edges (best improvement, repeated)
            for _ in range(25):
                mv = self._find_best_relocate(order, orient, ent, ext)
                if mv is None:
                    break
                delta, i, k, fl = mv
                e = order.pop(i)
                ofl = orient.pop(i)
                # fl True means flipped relative to current orientation
                nf = (not ofl) if fl else ofl
                order.insert(k, e)
                orient.insert(k, nf)
                ent, ext = self.make_ent_ext(order, orient)
                cost += delta
                improved = True
            if not improved:
                break
        return self.tour_cost(order, orient)

    def nn_order(self, edge_ids, randomized=False):
        D = self.D
        remaining = list(edge_ids)
        order = []
        orient = []
        cur = self.depot_s
        while remaining:
            if not randomized:
                bi = 0
                bd = None
                for idx, e in enumerate(remaining):
                    d = D[cur][self.rus[e]]
                    d2 = D[cur][self.rvs[e]]
                    if d2 < d:
                        d = d2
                    if bd is None or d < bd:
                        bd = d
                        bi = idx
                e = remaining.pop(bi)
            else:
                scored = []
                for idx, e in enumerate(remaining):
                    d = D[cur][self.rus[e]]
                    d2 = D[cur][self.rvs[e]]
                    scored.append((d if d < d2 else d2, idx))
                scored.sort()
                top = scored[:3]
                _, bi = top[self.rng.randrange(len(top))]
                e = remaining.pop(bi)
            fl = D[cur][self.rvs[e]] < D[cur][self.rus[e]]
            order.append(e)
            orient.append(fl)
            cur = self.rvs[e] if not fl else self.rus[e]
        return order, orient

    def solve_partition(self, groups):
        orders = []
        orients = []
        costs = []
        for g in groups:
            if not g:
                orders.append([])
                orients.append([])
                costs.append(0)
            else:
                o, f = self.nn_order(g)
                c = self.local_search(o, f)
                orders.append(o)
                orients.append(f)
                costs.append(c)
        return [orders, orients, costs]

    # ---------- initial constructions ----------
    def greedy_build(self, edge_order):
        P = self.P
        orders = [[] for _ in range(P)]
        orients = [[] for _ in range(P)]
        costs = [0] * P
        for e in edge_order:
            sum_costs = sum(costs)
            best = None
            best_score = None
            for p in range(P):
                delta, pos, fl = self.best_insertion(orders[p], orients[p], e)
                new_cost = costs[p] + delta
                others = 0
                for q in range(P):
                    if q != p and costs[q] > others:
                        others = costs[q]
                new_max = others if others > new_cost else new_cost
                score = (new_max, sum_costs + delta, new_cost)
                if best_score is None or score < best_score:
                    best_score = score
                    best = (p, delta, pos, fl)
            p, delta, pos, fl = best
            orders[p].insert(pos, e)
            orients[p].insert(pos, fl)
            costs[p] += delta
        for p in range(P):
            if len(orders[p]) > 1:
                costs[p] = self.local_search(orders[p], orients[p])
            elif orders[p]:
                costs[p] = self.tour_cost(orders[p], orients[p])
        return [orders, orients, costs]

    def bisect_groups(self):
        ids = list(range(self.R))

        def rec(group, k):
            if k == 1:
                return [group]
            if not group:
                return [[] for _ in range(k)]
            if len(group) <= 1:
                out = [group]
                while len(out) < k:
                    out.append([])
                return out
            xs = [self.mx[e] for e in group]
            ys = [self.my[e] for e in group]
            spreadx = max(xs) - min(xs)
            spready = max(ys) - min(ys)
            if spreadx >= spready:
                group = sorted(group, key=lambda e: (self.mx[e], self.my[e]))
            else:
                group = sorted(group, key=lambda e: (self.my[e], self.mx[e]))
            k1 = k // 2
            total = sum(2 * self.rl[e] for e in group)
            target = total * k1 / k
            acc = 0
            cut = 1
            for i, e in enumerate(group):
                acc += 2 * self.rl[e]
                if acc >= target:
                    cut = i + 1
                    break
            if cut < 1:
                cut = 1
            if cut > len(group) - 1:
                cut = len(group) - 1
            return rec(group[:cut], k1) + rec(group[cut:], k - k1)

        return rec(ids, self.P)

    def sweep_groups(self):
        cx = self.depot_x
        cy = self.depot_y
        ids = list(range(self.R))
        ids.sort(key=lambda e: math.atan2(self.my[e] - cy, self.mx[e] - cx))
        total = sum(2 * self.rl[e] for e in ids)
        target = total / self.P if self.P else total
        groups = []
        cur = []
        acc = 0
        for e in ids:
            cur.append(e)
            acc += 2 * self.rl[e]
            if acc >= target and len(groups) < self.P - 1:
                groups.append(cur)
                cur = []
                acc = 0
        groups.append(cur)
        while len(groups) < self.P:
            groups.append([])
        return groups

    @staticmethod
    def state_score(state):
        costs = state[2]
        return (max(costs) if costs else 0, sum(costs))

    @staticmethod
    def copy_state(state):
        return [[list(x) for x in state[0]], [list(x) for x in state[1]], list(state[2])]

    # ---------- inter-cluster improvement ----------
    def try_swaps(self, b, orders, orients, costs):
        maxcost = max(costs)
        sumcost = sum(costs)
        others = sorted([q for q in range(self.P) if q != b], key=lambda q: -costs[q])[:3]
        pairs = []
        for q in others:
            for e1 in orders[b]:
                x1 = self.mx[e1]
                y1 = self.my[e1]
                for e2 in orders[q]:
                    dx = x1 - self.mx[e2]
                    dy = y1 - self.my[e2]
                    pairs.append((dx * dx + dy * dy, q, e1, e2))
        pairs.sort(key=lambda t: t[0])
        best = None
        best_score = (maxcost, sumcost)
        seen = set()
        cnt = 0
        for _, q, e1, e2 in pairs:
            if (q, e1, e2) in seen:
                continue
            seen.add((q, e1, e2))
            cnt += 1
            if cnt > 12:
                break
            if time.monotonic() > self.deadline:
                break
            # build b without e1, insert e2
            bo = list(orders[b])
            bf = list(orients[b])
            idx = bo.index(e1)
            bo.pop(idx)
            bf.pop(idx)
            d, pos, fl = self.best_insertion(bo, bf, e2)
            bo.insert(pos, e2)
            bf.insert(pos, fl)
            cb = self.local_search(bo, bf) if len(bo) > 1 else self.tour_cost(bo, bf)
            qo = list(orders[q])
            qf = list(orients[q])
            idx = qo.index(e2)
            qo.pop(idx)
            qf.pop(idx)
            d, pos, fl = self.best_insertion(qo, qf, e1)
            qo.insert(pos, e1)
            qf.insert(pos, fl)
            cq = self.local_search(qo, qf) if len(qo) > 1 else self.tour_cost(qo, qf)
            new_costs = list(costs)
            new_costs[b] = cb
            new_costs[q] = cq
            score = (max(new_costs), sum(new_costs))
            if score < best_score:
                best_score = score
                best = (b, bo, bf, cb, q, qo, qf, cq)
        return best

    def improve(self, state):
        orders, orients, costs = state
        it = 0
        while it < 200:
            it += 1
            if time.monotonic() > self.deadline:
                break
            maxcost = max(costs) if costs else 0
            sumcost = sum(costs)
            if maxcost == 0:
                break
            b = costs.index(maxcost)
            # generate relocate candidates (approx)
            cands = []
            bo = orders[b]
            if bo:
                for pos in range(len(bo)):
                    e = bo[pos]
                    rem = self.removal_delta(bo, orients[b], pos)
                    new_b_approx = costs[b] + rem
                    for q in range(self.P):
                        if q == b:
                            continue
                        delta, ipos, ifl = self.best_insertion(orders[q], orients[q], e)
                        new_q = costs[q] + delta
                        omax = 0
                        for t in range(self.P):
                            if t != b and t != q and costs[t] > omax:
                                omax = costs[t]
                        nm = new_b_approx
                        if new_q > nm:
                            nm = new_q
                        if omax > nm:
                            nm = omax
                        score = (nm, sumcost + rem + delta)
                        cands.append((score, pos, e, q, ipos, ifl))
            cands.sort(key=lambda t: t[0])
            best = None
            best_score = (maxcost, sumcost)
            for cand in cands[:10]:
                if time.monotonic() > self.deadline:
                    break
                _, pos, e, q, ipos, ifl = cand
                nbo = list(orders[b])
                nbf = list(orients[b])
                nbo.pop(pos)
                nbf.pop(pos)
                cb = self.local_search(nbo, nbf) if len(nbo) > 1 else self.tour_cost(nbo, nbf)
                nqo = list(orders[q])
                nqf = list(orients[q])
                d, p2, f2 = self.best_insertion(nqo, nqf, e)
                nqo.insert(p2, e)
                nqf.insert(p2, f2)
                cq = self.local_search(nqo, nqf) if len(nqo) > 1 else self.tour_cost(nqo, nqf)
                new_costs = list(costs)
                new_costs[b] = cb
                new_costs[q] = cq
                score = (max(new_costs), sum(new_costs))
                if score < best_score:
                    best_score = score
                    best = (b, nbo, nbf, cb, q, nqo, nqf, cq)
            if best is not None:
                _, nbo, nbf, cb, q, nqo, nqf, cq = best
                orders[b] = nbo
                orients[b] = nbf
                costs[b] = cb
                orders[q] = nqo
                orients[q] = nqf
                costs[q] = cq
                continue
            # swaps
            sw = self.try_swaps(b, orders, orients, costs)
            if sw is not None:
                _, nbo, nbf, cb, q, nqo, nqf, cq = sw
                orders[b] = nbo
                orients[b] = nbf
                costs[b] = cb
                orders[q] = nqo
                orients[q] = nqf
                costs[q] = cq
                continue
            # randomized restart of bottleneck cluster
            done = False
            if len(orders[b]) > 2 and time.monotonic() < self.deadline:
                for _ in range(3):
                    o, f = self.nn_order(orders[b], randomized=True)
                    c = self.local_search(o, f)
                    if c < costs[b]:
                        orders[b] = o
                        orients[b] = f
                        costs[b] = c
                        done = True
                        break
            if not done:
                break
        return state

    # ---------- expansion ----------
    def path_moves(self, src_s, target_node):
        if self.src_nodes[src_s] == target_node:
            return ''
        prev = self.prev_node[src_s]
        pch = self.prev_char[src_s]
        chars = []
        cur = target_node
        src_node = self.src_nodes[src_s]
        guard = 0
        while cur != src_node and cur != -1 and guard <= self.N + 5:
            chars.append(pch[cur])
            cur = prev[cur]
            guard += 1
        chars.reverse()
        return ''.join(chars)

    def expand(self, state):
        orders, orients, costs = state
        routes = []
        for p in range(self.P):
            if not orders[p]:
                routes.append('.')
                continue
            parts = []
            cur_node = self.depot_node
            cur_s = self.depot_s
            for e, fl in zip(orders[p], orients[p]):
                if fl:
                    entry = self.rv[e]
                    exitn = self.ru[e]
                    ex1, ey1 = self.rx2[e], self.ry2[e]
                    ex2, ey2 = self.rx1[e], self.ry1[e]
                else:
                    entry = self.ru[e]
                    exitn = self.rv[e]
                    ex1, ey1 = self.rx1[e], self.ry1[e]
                    ex2, ey2 = self.rx2[e], self.ry2[e]
                parts.append(self.path_moves(cur_s, entry))
                parts.append(DIR_UPPER[(ex2 - ex1, ey2 - ey1)])
                cur_node = exitn
                cur_s = self.node_to_s[exitn]
            parts.append(self.path_moves(cur_s, self.depot_node))
            s = ''.join(parts)
            routes.append(s if s else '.')
        return routes

    def solve(self):
        if self.R == 0:
            return ['.'] * self.P
        all_ids = list(range(self.R))
        best = None
        best_score = None

        def consider(st):
            nonlocal best, best_score
            sc = self.state_score(st)
            if best_score is None or sc < best_score:
                best_score = sc
                best = self.copy_state(st)

        # greedy variants
        D = self.D
        depot = self.depot_s
        order_far = sorted(all_ids, key=lambda e: -min(D[depot][self.rus[e]], D[depot][self.rvs[e]]))
        consider(self.greedy_build(order_far))
        if time.monotonic() < self.deadline:
            order_len = sorted(all_ids, key=lambda e: -self.rl[e])
            consider(self.greedy_build(order_len))
        if time.monotonic() < self.deadline:
            rnd = list(all_ids)
            self.rng.shuffle(rnd)
            consider(self.greedy_build(rnd))
        if time.monotonic() < self.deadline:
            try:
                consider(self.solve_partition(self.sweep_groups()))
            except Exception:
                pass
        if time.monotonic() < self.deadline:
            try:
                consider(self.solve_partition(self.bisect_groups()))
            except Exception:
                pass
        if best is None:
            o, f = self.nn_order(all_ids)
            st = [[o] + [[] for _ in range(self.P - 1)],
                  [f] + [[] for _ in range(self.P - 1)],
                  [self.tour_cost(o, f)] + [0] * (self.P - 1)]
            best = st
        # improvement phase
        try:
            best = self.improve(best)
        except Exception:
            pass
        return self.expand(best)


def solve_round(W, H, P, dx, dy, streets, start_time):
    # soft deadline: leave ample safety margin inside 30s
    deadline = start_time + 20.0
    solver = Solver(W, H, P, dx, dy, streets, deadline)
    return solver.solve()


def fallback_routes(W, H, P, dx, dy, streets):
    # Extremely simple valid fallback: one plow does a DFS tour plowing
    # required edges when first traversed appropriately is complex; instead
    # use Solver machinery if possible. This is only used on catastrophic
    # failure before Solver construction, so return staying routes (may be
    # invalid, but nothing better is available in that situation).
    return ['.'] * P


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)
    try:
        sock.sendall((name + '\n').encode('ascii'))
        f = sock.makefile('rb')
        while True:
            raw = f.readline()
            if not raw:
                break
            try:
                line = raw.decode('ascii').rstrip('\n').rstrip('\r')
            except Exception:
                continue
            if line == 'TOURNAMENT_END':
                break
            if line.startswith('ROUND '):
                start = time.monotonic()
                parts = line.split(' ')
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
                ok = True
                for _ in range(S):
                    sraw = f.readline()
                    if not sraw:
                        ok = False
                        break
                    sp = sraw.decode('ascii').strip().split(' ')
                    # STREET x1 y1 x2 y2 len req
                    try:
                        streets.append((int(sp[1]), int(sp[2]), int(sp[3]), int(sp[4]), int(sp[5]), int(sp[6])))
                    except Exception:
                        ok = False
                        break
                if not ok:
                    break
                try:
                    routes = solve_round(W, H, P, dx, dy, streets, start)
                except Exception:
                    try:
                        # retry with a very short solver attempt
                        routes = solve_round(W, H, P, dx, dy, streets, time.monotonic() - 19.0)
                    except Exception:
                        routes = fallback_routes(W, H, P, dx, dy, streets)
                if len(routes) < P:
                    routes = routes + ['.'] * (P - len(routes))
                out = []
                for k in range(P):
                    mv = routes[k] if routes[k] else '.'
                    if len(mv) > 90000:
                        mv = mv[:90000]
                    out.append('ROUTE %d %d %s\n' % (rn, k, mv))
                try:
                    sock.sendall(''.join(out).encode('ascii'))
                except Exception:
                    break
            else:
                # OK / INVALID / END_ROUND : nothing to do
                continue
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == '__main__':
    main()
