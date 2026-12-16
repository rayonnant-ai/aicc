# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Grok 4
import heapq
import itertools
import math
import os
import random
import socket
import sys
import time

INF = 10 ** 15
OPP = {
    'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E',
    'n': 's', 's': 'n', 'e': 'w', 'w': 'e',
}


def fallback_moves(W, H, P, dx, dy, streets):
    try:
        if P <= 0 or W <= 0 or H <= 0:
            return ['.'] * max(P, 0)
        if not (0 <= dx < W and 0 <= dy < H):
            return ['.'] * P
        N = W * H
        depot = dy * W + dx
        adj = [[] for _ in range(N)]
        eu = []
        ev = []
        length = []
        required = []
        MOVE = {}
        for x1, y1, x2, y2, L, req in streets:
            if not (0 <= x1 < W and 0 <= y1 < H and 0 <= x2 < W and 0 <= y2 < H):
                continue
            u = y1 * W + x1
            v = y2 * W + x2
            eu.append(u)
            ev.append(v)
            length.append(L)
            required.append(req == 1)
            adj[u].append((v, L))
            adj[v].append((u, L))
            ddx, ddy = x2 - x1, y2 - y1
            ch = {(1, 0): 'E', (-1, 0): 'W', (0, 1): 'N', (0, -1): 'S'}.get((ddx, ddy))
            if ch is None:
                continue
            MOVE[(u, v)] = ch
            MOVE[(v, u)] = OPP[ch]
        dist = [INF] * N
        parent = [-1] * N
        dist[depot] = 0
        parent[depot] = depot
        heap = [(0, depot)]
        while heap:
            d, u = heapq.heappop(heap)
            if d != dist[u]:
                continue
            for v, w in adj[u]:
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    parent[v] = u
                    heapq.heappush(heap, (nd, v))

        def path_from_depot(t):
            path = [t]
            seen = 0
            while path[-1] != depot and seen <= N:
                p = parent[path[-1]]
                if p < 0:
                    return None
                path.append(p)
                seen += 1
            if path[-1] != depot:
                return None
            path.reverse()
            return path

        reqs = [i for i in range(len(eu)) if required[i]]
        solos = []
        for eid in reqs:
            u, v = eu[eid], ev[eid]
            if dist[u] >= INF or dist[v] >= INF:
                return ['.'] * P
            solos.append((dist[u] + dist[v] + 2 * length[eid], eid))
        solos.sort(reverse=True)
        buckets = [[] for _ in range(P)]
        loads = [0] * P
        for solo, eid in solos:
            k = 0
            bk = loads[0]
            for i in range(1, P):
                if loads[i] < bk:
                    bk = loads[i]
                    k = i
            buckets[k].append(eid)
            loads[k] += solo
        moves = []
        for k in range(P):
            if not buckets[k]:
                moves.append('.')
                continue
            mv = []
            ok = True
            for eid in buckets[k]:
                u, v = eu[eid], ev[eid]
                pu = path_from_depot(u)
                pv = path_from_depot(v)
                if pu is None or pv is None:
                    ok = False
                    break
                for a, b in zip(pu, pu[1:]):
                    ch = MOVE.get((a, b))
                    if not ch:
                        ok = False
                        break
                    mv.append(ch.lower())
                if not ok:
                    break
                ch = MOVE.get((u, v))
                if not ch:
                    ok = False
                    break
                mv.append(ch)
                back = []
                for a, b in zip(pv, pv[1:]):
                    ch = MOVE.get((a, b))
                    if not ch:
                        ok = False
                        break
                    back.append(ch)
                if not ok:
                    break
                for ch in reversed(back):
                    mv.append(OPP[ch].lower())
            if not ok:
                return ['.'] * P
            moves.append(''.join(mv) if mv else '.')
        return moves
    except Exception:
        return ['.'] * max(P, 1)


class Solver:
    def __init__(self, W, H, P, dx, dy, streets, t0, rn):
        self.W = W
        self.H = H
        self.P = P
        self.dx = dx
        self.dy = dy
        self.t0 = t0
        self.rn = rn
        self.deadline = t0 + 27.0
        self.raw = streets
        self.N = W * H
        self.depot = dy * W + dx
        self.S = len(streets)
        self.eu = [0] * self.S
        self.ev = [0] * self.S
        self.length = [0] * self.S
        self.L2 = [0] * self.S
        self.required = [False] * self.S
        self.adj = [[] for _ in range(self.N)]
        self.elook = [dict() for _ in range(self.N)]
        self.MOVE = {}
        self.xs = [i % W for i in range(self.N)]
        self.ys = [i // W for i in range(self.N)]
        table = {(1, 0): 'E', (-1, 0): 'W', (0, 1): 'N', (0, -1): 'S'}
        for eid, (x1, y1, x2, y2, L, req) in enumerate(streets):
            u = y1 * W + x1
            v = y2 * W + x2
            self.eu[eid] = u
            self.ev[eid] = v
            self.length[eid] = L
            self.L2[eid] = L * 2
            self.required[eid] = (req == 1)
            self.adj[u].append((v, L))
            self.adj[v].append((u, L))
            self.elook[u][v] = eid
            self.elook[v][u] = eid
            ch = table.get((x2 - x1, y2 - y1))
            if ch:
                self.MOVE[(u, v)] = ch
                self.MOVE[(v, u)] = OPP[ch]
        self.req = [i for i in range(self.S) if self.required[i]]
        self.orients = [((self.eu[i], self.ev[i]), (self.ev[i], self.eu[i])) for i in range(self.S)]
        self.rng = random.Random(rn * 1000003 + 17)
        self.use_delta = True
        self.use_orient = True
        self.dist = None
        self.parent = None
        self.dist_complete = False
        self.best_routes = None
        self.best_ms = INF
        self.best_total = INF
        self.lb = 0
        self.solo = [0] * self.S
        self.sumL2 = 0
        self._brute_hit_time = False

    def time_up(self):
        return time.perf_counter() >= self.deadline

    def remaining(self):
        return self.deadline - time.perf_counter()

    def optimal(self):
        return self.best_ms <= self.lb

    def compute_distances(self):
        N = self.N
        terms = {self.depot}
        for eid in self.req:
            terms.add(self.eu[eid])
            terms.add(self.ev[eid])
        dist = [[INF] * N for _ in range(N)]
        parent = [[-1] * N for _ in range(N)]
        self.dist = dist
        self.parent = parent
        adj = self.adj
        heappush = heapq.heappush
        heappop = heapq.heappop
        sources = list(terms)
        sources.sort(key=lambda s: 0 if s == self.depot else 1)
        for idx, src in enumerate(sources):
            if (idx & 7) == 0 and time.perf_counter() >= self.deadline - 3.0:
                self.dist_complete = False
                return
            drow = dist[src]
            prow = parent[src]
            for i in range(N):
                drow[i] = INF
                prow[i] = -1
            drow[src] = 0
            prow[src] = src
            heap = [(0, src)]
            while heap:
                du, u = heappop(heap)
                if du != drow[u]:
                    continue
                for v, w in adj[u]:
                    nd = du + w
                    if nd < drow[v]:
                        drow[v] = nd
                        prow[v] = u
                        heappush(heap, (nd, v))
        depot = self.depot
        for eid in self.req:
            u = self.eu[eid]
            v = self.ev[eid]
            if dist[depot][u] >= INF or dist[depot][v] >= INF or dist[u][v] > self.length[eid]:
                self.dist_complete = False
                return
        self.dist_complete = True

    def compute_lb(self):
        depot = self.depot
        dist = self.dist
        lb = 0
        sumL2 = 0
        solo = self.solo
        for eid in self.req:
            L2 = self.L2[eid]
            sumL2 += L2
            s = L2 + dist[depot][self.eu[eid]] + dist[depot][self.ev[eid]]
            solo[eid] = s
            if s > lb:
                lb = s
        if self.P > 0:
            avg = (sumL2 + self.P - 1) // self.P
            if avg > lb:
                lb = avg
        self.lb = lb
        self.sumL2 = sumL2

    def route_cost(self, seq):
        if not seq:
            return 0
        dist = self.dist
        depot = self.depot
        orients = self.orients
        L2 = self.L2
        eid, d = seq[0]
        s, e = orients[eid][d]
        cost = L2[eid] + dist[depot][s]
        prev = e
        for k in range(1, len(seq)):
            eid, d = seq[k]
            s, e = orients[eid][d]
            cost += dist[prev][s] + L2[eid]
            prev = e
        cost += dist[prev][depot]
        return cost

    def removal_dh(self, seq, i):
        dist = self.dist
        depot = self.depot
        orients = self.orients
        eid, d = seq[i]
        s, e = orients[eid][d]
        n = len(seq)
        if n == 1:
            return -(dist[depot][s] + dist[e][depot])
        if i == 0:
            s2 = orients[seq[1][0]][seq[1][1]][0]
            return dist[depot][s2] - dist[depot][s] - dist[e][s2]
        if i == n - 1:
            e1 = orients[seq[i - 1][0]][seq[i - 1][1]][1]
            return dist[e1][depot] - dist[e1][s] - dist[e][depot]
        e1 = orients[seq[i - 1][0]][seq[i - 1][1]][1]
        s2 = orients[seq[i + 1][0]][seq[i + 1][1]][0]
        return dist[e1][s2] - dist[e1][s] - dist[e][s2]

    def ins_dh(self, seq, pos, s, e):
        dist = self.dist
        depot = self.depot
        orients = self.orients
        n = len(seq)
        if n == 0:
            return dist[depot][s] + dist[e][depot]
        if pos == 0:
            s2 = orients[seq[0][0]][seq[0][1]][0]
            return dist[depot][s] + dist[e][s2] - dist[depot][s2]
        if pos == n:
            e1 = orients[seq[-1][0]][seq[-1][1]][1]
            return dist[e1][s] + dist[e][depot] - dist[e1][depot]
        e1 = orients[seq[pos - 1][0]][seq[pos - 1][1]][1]
        s2 = orients[seq[pos][0]][seq[pos][1]][0]
        return dist[e1][s] + dist[e][s2] - dist[e1][s2]

    def two_opt_delta(self, starts, ends, i, j):
        n = len(starts)
        dist = self.dist
        depot = self.depot
        prev = depot if i == 0 else ends[i - 1]
        nextn = depot if j == n - 1 else starts[j + 1]
        old = dist[prev][starts[i]] + dist[ends[j]][nextn]
        new = dist[prev][ends[j]] + dist[starts[i]][nextn]
        return new - old

    def _test_deltas(self):
        req = self.req
        if not req:
            return True
        for eid in req[:8]:
            for d in (0, 1):
                if self.route_cost([(eid, d)]) != self.solo[eid]:
                    return False
        if len(req) < 2:
            return True
        sample = list(req[:min(6, len(req))])
        seq = [(e, 0) for e in sample]
        for i in range(len(seq)):
            old = self.route_cost(seq)
            pred = old + self.removal_dh(seq, i) - self.L2[seq[i][0]]
            tmp = seq[:i] + seq[i + 1:]
            if pred != self.route_cost(tmp):
                return False
        eid0 = req[0]
        base = [(req[1], 0)]
        if len(req) > 2:
            base.append((req[2], 1))
        for d in (0, 1):
            s, e = self.orients[eid0][d]
            for pos in range(len(base) + 1):
                old = self.route_cost(base)
                pred = old + self.ins_dh(base, pos, s, e) + self.L2[eid0]
                tmp = base[:pos] + [(eid0, d)] + base[pos:]
                if pred != self.route_cost(tmp):
                    return False
        if len(seq) >= 2:
            starts = []
            ends = []
            for eid, d in seq:
                s, e = self.orients[eid][d]
                starts.append(s)
                ends.append(e)
            for i in range(len(seq)):
                for j in range(i, len(seq)):
                    old = self.route_cost(seq)
                    delta = self.two_opt_delta(starts, ends, i, j)
                    tmp = seq[:]
                    tmp[i:j + 1] = [(tmp[t][0], 1 - tmp[t][1]) for t in range(j, i - 1, -1)]
                    if old + delta != self.route_cost(tmp):
                        return False
        return True

    def _test_orient(self):
        if not self.req:
            return True
        seq = [(self.req[0], 0)]
        if len(self.req) > 1:
            seq.append((self.req[1], 0))
        if len(self.req) > 2:
            seq.append((self.req[2], 1))
        old_eids = [e for e, _d in seq]
        old_c = self.route_cost(seq)
        ns, c_ret = self.orient_opt(seq)
        if [e for e, _d in ns] != old_eids:
            return False
        new_c = self.route_cost(ns)
        if new_c > old_c or c_ret != new_c:
            return False
        return True

    def reconstruct(self, s, t):
        if s == t:
            return [s]
        parent = self.parent[s]
        if parent is None:
            return None
        path = [t]
        seen = 0
        N = self.N
        while path[-1] != s and seen <= N:
            cur = path[-1]
            if cur < 0 or cur >= N:
                return None
            p = parent[cur]
            if p < 0:
                return None
            path.append(p)
            seen += 1
        if path[-1] != s:
            return None
        path.reverse()
        return path

    def two_opt_brute(self, seq, max_passes=2):
        n = len(seq)
        if n < 2 or n > 45:
            return False
        improved = False
        for _ in range(max_passes):
            if self.time_up():
                break
            old = self.route_cost(seq)
            found = False
            for i in range(n):
                for j in range(i, n):
                    tmp = seq[:]
                    tmp[i:j + 1] = [(tmp[t][0], 1 - tmp[t][1]) for t in range(j, i - 1, -1)]
                    if self.route_cost(tmp) < old:
                        seq[:] = tmp
                        improved = True
                        found = True
                        break
                if found:
                    break
            if not found:
                break
        return improved

    def two_opt(self, seq, max_passes=12):
        n = len(seq)
        if n < 2:
            return False
        if not self.use_delta:
            return self.two_opt_brute(seq, max_passes=min(2, max_passes))
        dist = self.dist
        depot = self.depot
        orients = self.orients
        improved = False
        for _pass in range(max_passes):
            if self.time_up():
                break
            starts = [0] * n
            ends = [0] * n
            for i, (eid, d) in enumerate(seq):
                s, e = orients[eid][d]
                starts[i] = s
                ends[i] = e
            old_cost = self.route_cost(seq)
            found = False
            for i in range(n):
                prev = depot if i == 0 else ends[i - 1]
                si = starts[i]
                row_prev = dist[prev]
                row_si = dist[si]
                in_old = row_prev[si]
                for j in range(i, n):
                    nextn = depot if j == n - 1 else starts[j + 1]
                    ej = ends[j]
                    if in_old + dist[ej][nextn] <= row_prev[ej] + row_si[nextn]:
                        continue
                    saved = seq[:]
                    seq[i:j + 1] = [(seq[t][0], 1 - seq[t][1]) for t in range(j, i - 1, -1)]
                    if self.route_cost(seq) < old_cost:
                        improved = True
                        found = True
                        break
                    seq[:] = saved
                if found:
                    break
            if not found:
                break
        return improved

    def orient_opt(self, seq):
        n = len(seq)
        if n == 0:
            return [], 0
        dist = self.dist
        depot = self.depot
        L2 = self.L2
        orients = self.orients
        dp = [[INF, INF] for _ in range(n)]
        prv = [[0, 0] for _ in range(n)]
        eid0 = seq[0][0]
        add0 = L2[eid0]
        for d in (0, 1):
            s, _e = orients[eid0][d]
            dp[0][d] = dist[depot][s] + add0
        for i in range(1, n):
            eid = seq[i][0]
            add = L2[eid]
            for d in (0, 1):
                s, _e = orients[eid][d]
                best = INF
                bestp = 0
                for pd in (0, 1):
                    pe = orients[seq[i - 1][0]][pd][1]
                    c = dp[i - 1][pd] + dist[pe][s] + add
                    if c < best:
                        best = c
                        bestp = pd
                dp[i][d] = best
                prv[i][d] = bestp
        best = INF
        bestd = 0
        eid_last = seq[n - 1][0]
        for d in (0, 1):
            e = orients[eid_last][d][1]
            c = dp[n - 1][d] + dist[e][depot]
            if c < best:
                best = c
                bestd = d
        dirs = [0] * n
        dirs[n - 1] = bestd
        for i in range(n - 1, 0, -1):
            dirs[i - 1] = prv[i][dirs[i]]
        new_seq = [(seq[i][0], dirs[i]) for i in range(n)]
        return new_seq, best

    def orient_opt_inplace(self, seq):
        if not seq or not self.use_orient:
            return False
        old = self.route_cost(seq)
        ns, _c = self.orient_opt(seq)
        if [e for e, _d in ns] != [e for e, _d in seq]:
            return False
        new = self.route_cost(ns)
        if new <= old:
            seq[:] = ns
            return new < old
        return False

    def audit(self, routes):
        if routes is None or len(routes) != self.P:
            return False
        seen = [0] * self.S
        for seq in routes:
            for eid, _d in seq:
                if eid < 0 or eid >= self.S or not self.required[eid]:
                    return False
                seen[eid] += 1
        for eid in self.req:
            if seen[eid] != 1:
                return False
        return True

    def pad(self, routes):
        out = [list(r) for r in routes]
        if len(out) < self.P:
            out.extend([] for _ in range(self.P - len(out)))
        elif len(out) > self.P:
            extra = out[self.P:]
            out = out[:self.P]
            for seq in extra:
                out[-1].extend(seq)
        return out

    def _maybe_save(self, routes):
        if not self.audit(routes):
            return
        ms = 0
        total = 0
        for r in routes:
            c = self.route_cost(r)
            total += c
            if c > ms:
                ms = c
        if self.best_routes is None or ms < self.best_ms or (ms == self.best_ms and total < self.best_total):
            self.best_ms = ms
            self.best_total = total
            self.best_routes = [r[:] for r in routes]

    def consider(self, routes, do_ls=True, ls_budget=1.0):
        if not routes or not self.audit(routes):
            return
        routes = [r[:] for r in routes]
        self._maybe_save(routes)
        if do_ls and not self.time_up() and ls_budget > 0 and not self.optimal():
            costs = [self.route_cost(r) for r in routes]
            end = min(self.deadline, time.perf_counter() + ls_budget)
            self.local_search(routes, costs, end)
            if self.audit(routes):
                self._maybe_save(routes)

    def nn_route(self, eids, start_eid=None):
        rem = list(eids)
        if not rem:
            return []
        dist = self.dist
        depot = self.depot
        if start_eid is None or start_eid not in rem:
            start_eid = rem[0]
            best_far = -1
            for e in rem:
                far = dist[depot][self.eu[e]] + dist[depot][self.ev[e]]
                if far > best_far:
                    best_far = far
                    start_eid = e
        rem.remove(start_eid)
        u, v = self.eu[start_eid], self.ev[start_eid]
        if dist[depot][v] < dist[depot][u]:
            seq = [(start_eid, 1)]
            pos = u
        else:
            seq = [(start_eid, 0)]
            pos = v
        orients = self.orients
        while rem:
            best_i = 0
            best_d = 0
            best_c = INF
            best_end = pos
            for i, eid in enumerate(rem):
                c0 = dist[pos][orients[eid][0][0]]
                if c0 < best_c:
                    best_c = c0
                    best_i = i
                    best_d = 0
                    best_end = orients[eid][0][1]
                c1 = dist[pos][orients[eid][1][0]]
                if c1 < best_c:
                    best_c = c1
                    best_i = i
                    best_d = 1
                    best_end = orients[eid][1][1]
            eid = rem.pop(best_i)
            seq.append((eid, best_d))
            pos = best_end
            if (len(seq) & 63) == 0 and self.time_up():
                for e2 in rem:
                    seq.append((e2, 0))
                break
        return seq

    def orient_along(self, eids):
        seq = []
        pos = self.depot
        dist = self.dist
        orients = self.orients
        for eid in eids:
            c0 = dist[pos][orients[eid][0][0]]
            c1 = dist[pos][orients[eid][1][0]]
            if c1 < c0:
                seq.append((eid, 1))
                pos = orients[eid][1][1]
            else:
                seq.append((eid, 0))
                pos = orients[eid][0][1]
        return seq

    def angular_eids(self, reverse=False):
        dx = float(self.dx)
        dy = float(self.dy)
        xs, ys = self.xs, self.ys
        eu, ev = self.eu, self.ev
        items = []
        for eid in self.req:
            u, v = eu[eid], ev[eid]
            mx = (xs[u] + xs[v]) * 0.5
            my = (ys[u] + ys[v]) * 0.5
            items.append((math.atan2(my - dy, mx - dx), eid))
        items.sort(reverse=reverse)
        return [e for _a, e in items]

    def projection_eids(self, ang):
        ca = math.cos(ang)
        sa = math.sin(ang)
        xs, ys = self.xs, self.ys
        eu, ev = self.eu, self.ev
        items = []
        for eid in self.req:
            u, v = eu[eid], ev[eid]
            mx = (xs[u] + xs[v]) * 0.5
            my = (ys[u] + ys[v]) * 0.5
            items.append((mx * ca + my * sa, eid))
        items.sort()
        return [e for _p, e in items]

    def _balance_once(self, seq, mode):
        R = len(seq)
        P = self.P
        if R == 0:
            return [[] for _ in range(P)], 0
        if mode == 0:
            w = [self.L2[eid] for eid, _d in seq]
        else:
            w = [self.solo[eid] for eid, _d in seq]
        total = 0
        for val in w:
            total += val
        best = None
        best_ms = INF
        step = max(1, R // 18)
        offsets = set(range(0, R, step))
        offsets.add(0)
        if R >= 2:
            clinks = []
            dist = self.dist
            orients = self.orients
            for i in range(R):
                e1 = orients[seq[i][0]][seq[i][1]][1]
                s2 = orients[seq[(i + 1) % R][0]][seq[(i + 1) % R][1]][0]
                clinks.append(dist[e1][s2])
            order = sorted(range(R), key=lambda i: -clinks[i])
            for i in order[:8]:
                offsets.add((i + 1) % R)
        for o in offsets:
            if self.time_up():
                break
            groups = [[] for _ in range(P)]
            g = 0
            cum = 0
            for t in range(R):
                idx = (o + t) % R
                groups[g].append(seq[idx])
                cum += w[idx]
                if g < P - 1:
                    boundary = total * (g + 1) // P
                    remaining = R - t - 1
                    if cum >= boundary and remaining >= (P - g - 1):
                        g += 1
            polished = []
            ms = 0
            for gr in groups:
                gr = list(gr)
                if gr:
                    self.orient_opt_inplace(gr)
                c = self.route_cost(gr)
                if c > ms:
                    ms = c
                polished.append(gr)
            if ms < best_ms:
                best_ms = ms
                best = polished
        if best is None:
            return [list(seq)], self.route_cost(seq)
        return best, best_ms

    def cyclic_balance(self, seq):
        if not seq:
            return [[] for _ in range(self.P)]
        best = None
        best_ms = INF
        for mode in (0, 1):
            if self.time_up():
                break
            groups, ms = self._balance_once(seq, mode)
            if ms < best_ms:
                best_ms = ms
                best = groups
        if best is None:
            best = [list(seq)]
        if not self.time_up():
            for gr in best:
                if gr:
                    self.two_opt(gr, max_passes=4)
                    self.orient_opt_inplace(gr)
        return self.pad(best)

    def safe_sequences(self):
        routes = [[] for _ in range(self.P)]
        loads = [0] * self.P
        order = sorted(self.req, key=lambda e: -self.solo[e])
        for eid in order:
            k = 0
            bk = loads[0]
            for i in range(1, self.P):
                if loads[i] < bk:
                    bk = loads[i]
                    k = i
            routes[k].append(eid)
            loads[k] += self.solo[eid]
        seqs = []
        for bucket in routes:
            if not bucket:
                seqs.append([])
                continue
            seq = self.nn_route(bucket)
            self.two_opt(seq, max_passes=6)
            self.orient_opt_inplace(seq)
            seqs.append(seq)
        return seqs

    def _orient_seq(self, seq, rev):
        if not rev:
            return list(seq)
        return [(eid, 1 - d) for eid, d in reversed(seq)]

    def agglomerative(self):
        req = self.req
        if not req:
            return [[] for _ in range(self.P)]
        dist = self.dist
        depot = self.depot
        rts = []
        for eid in req:
            u, v = self.eu[eid], self.ev[eid]
            if dist[depot][v] < dist[depot][u]:
                seq = [(eid, 1)]
                st, en = v, u
            else:
                seq = [(eid, 0)]
                st, en = u, v
            cost = self.L2[eid] + dist[depot][st] + dist[en][depot]
            rts.append([seq, cost, st, en])
        active = list(range(len(rts)))
        P = self.P
        while len(active) > P and not self.time_up():
            k = active[0]
            bk = rts[k][1]
            for i in active:
                if rts[i][1] < bk:
                    bk = rts[i][1]
                    k = i
            best = None
            best_nc = INF
            rk = rts[k]
            for p in active:
                if p == k:
                    continue
                rp = rts[p]
                for revk in (0, 1):
                    ek = rk[2] if revk else rk[3]
                    sk = rk[3] if revk else rk[2]
                    for revp in (0, 1):
                        sp = rp[3] if revp else rp[2]
                        ep = rp[2] if revp else rp[3]
                        nc = rk[1] + rp[1] - dist[ek][depot] - dist[depot][sp] + dist[ek][sp]
                        if nc < best_nc:
                            best_nc = nc
                            best = (p, revk, revp, nc, sk, ep)
            if best is None:
                break
            p, revk, revp, nc, sk, ep = best
            new_seq = self._orient_seq(rk[0], revk) + self._orient_seq(rts[p][0], revp)
            rts[k] = [new_seq, nc, sk, ep]
            active = [i for i in active if i != p]
        while len(active) > P:
            active.sort(key=lambda i: rts[i][1])
            k = active[0]
            p = active[1]
            rk = rts[k]
            rp = rts[p]
            best_nc = INF
            best_info = None
            for revk in (0, 1):
                ek = rk[2] if revk else rk[3]
                sk = rk[3] if revk else rk[2]
                for revp in (0, 1):
                    sp = rp[3] if revp else rp[2]
                    ep = rp[2] if revp else rp[3]
                    nc = rk[1] + rp[1] - dist[ek][depot] - dist[depot][sp] + dist[ek][sp]
                    if nc < best_nc:
                        best_nc = nc
                        best_info = (revk, revp, nc, sk, ep)
            revk, revp, nc, sk, ep = best_info
            new_seq = self._orient_seq(rk[0], revk) + self._orient_seq(rp[0], revp)
            rts[k] = [new_seq, nc, sk, ep]
            active = [active[0]] + active[2:]
        routes = [rts[i][0] for i in active]
        return self.pad(routes)

    def best_order_small(self, eids, exact_lim=7):
        if not eids:
            return []
        if len(eids) == 1:
            eid = eids[0]
            u, v = self.eu[eid], self.ev[eid]
            if self.dist[self.depot][v] < self.dist[self.depot][u]:
                return [(eid, 1)]
            return [(eid, 0)]
        if len(eids) <= exact_lim:
            best = None
            best_c = INF
            for perm in itertools.permutations(eids):
                seq = [(e, 0) for e in perm]
                ns, _c = self.orient_opt(seq)
                c = self.route_cost(ns)
                if c < best_c:
                    best_c = c
                    best = ns
            if best is not None:
                return best
        seq = self.nn_route(eids)
        self.two_opt(seq, max_passes=8)
        self.orient_opt_inplace(seq)
        return seq

    def brute_partitions(self):
        req = self.req
        R = len(req)
        P = self.P
        if R == 0:
            return
        assign = [0] * R
        load = [0] * P
        self._brute_hit_time = False

        def rec(i, nused):
            if self._brute_hit_time or self.optimal():
                return
            if (i & 3) == 0 and self.time_up():
                self._brute_hit_time = True
                return
            if i == R:
                groups = [[] for _ in range(nused)]
                for j in range(R):
                    groups[assign[j]].append(req[j])
                routes = [self.best_order_small(g, 7) for g in groups]
                routes = self.pad(routes)
                self._maybe_save(routes)
                return
            last = nused + 1 if nused < P else nused
            eid = req[i]
            L2 = self.L2[eid]
            for p in range(last):
                if self.best_ms < INF and load[p] + L2 >= self.best_ms:
                    continue
                assign[i] = p
                load[p] += L2
                rec(i + 1, nused + 1 if p == nused else nused)
                load[p] -= L2
                if self.optimal():
                    return

        assign[0] = 0
        load[0] = self.L2[req[0]]
        if not (self.best_ms < INF and load[0] >= self.best_ms):
            rec(1, 1)

    def brute_p2(self):
        req = self.req
        R = len(req)
        if R == 0 or self.P < 2:
            return
        full = (1 << R) - 1
        mask = 0
        while mask <= full:
            if self.time_up() or self.optimal():
                return
            if (mask & 1) == 0:
                mask += 1
                continue
            g0 = []
            g1 = []
            l0 = 0
            l1 = 0
            for i in range(R):
                eid = req[i]
                if mask & (1 << i):
                    g0.append(eid)
                    l0 += self.L2[eid]
                else:
                    g1.append(eid)
                    l1 += self.L2[eid]
            mask += 1
            if self.best_ms < INF and (l0 >= self.best_ms or l1 >= self.best_ms):
                continue
            routes = [self.best_order_small(g0, 6), self.best_order_small(g1, 6)]
            routes = self.pad(routes)
            self._maybe_save(routes)

    def _append_lightest(self, routes, costs, eid):
        m = 0
        bm = costs[0]
        for i in range(1, self.P):
            if costs[i] < bm:
                bm = costs[i]
                m = i
        seq = routes[m]
        best_d = 0
        best_c = INF
        for d in (0, 1):
            s, e = self.orients[eid][d]
            if self.use_delta:
                c = costs[m] + self.ins_dh(seq, len(seq), s, e) + self.L2[eid]
            else:
                c = self.route_cost(seq + [(eid, d)])
            if c < best_c:
                best_c = c
                best_d = d
        routes[m].append((eid, best_d))
        costs[m] = self.route_cost(routes[m])

    def insert_edge_best(self, routes, costs, eid):
        P = self.P
        if self.time_up() or not self.use_delta:
            self._append_lightest(routes, costs, eid)
            return
        dist = self.dist
        depot = self.depot
        L2 = self.L2[eid]
        o0, o1 = self.orients[eid]
        best_key = (INF, INF)
        best = None
        base_sum = 0
        for c in costs:
            base_sum += c
        for d, (s, e) in ((0, o0), (1, o1)):
            for m in range(P):
                seq = routes[m]
                cm = costs[m]
                other = 0
                for t in range(P):
                    if t != m and costs[t] > other:
                        other = costs[t]
                n = len(seq)
                for pos in range(n + 1):
                    if n == 0:
                        dh = dist[depot][s] + dist[e][depot]
                    else:
                        dh = self.ins_dh(seq, pos, s, e)
                    new_cm = cm + dh + L2
                    new_ms = new_cm if new_cm >= other else other
                    if new_ms > best_key[0]:
                        continue
                    new_total = base_sum - cm + new_cm
                    key = (new_ms, new_total)
                    if key < best_key:
                        best_key = key
                        best = (m, pos, d)
        if best is None:
            self._append_lightest(routes, costs, eid)
            return
        m, pos, d = best
        routes[m].insert(pos, (eid, d))
        costs[m] = self.route_cost(routes[m])

    def try_sequence_seeds(self):
        builders = []
        builders.append(self.angular_eids(False))
        builders.append(self.angular_eids(True))
        if self.remaining() > 6:
            builders.append(self.projection_eids(0.0))
            builders.append(self.projection_eids(math.pi / 2))
        if self.remaining() > 10:
            builders.append(self.projection_eids(math.pi / 4))
            builders.append(self.projection_eids(-math.pi / 4))
        for eids in builders:
            if self.time_up() or self.optimal():
                return
            seq = self.orient_along(eids)
            self.orient_opt_inplace(seq)
            routes = self.cyclic_balance(seq)
            budget = 0.45 if self.remaining() < 10 else 0.9
            self.consider(routes, do_ls=True, ls_budget=budget)
        if self.time_up() or self.optimal():
            return
        seq = self.nn_route(self.req)
        if len(seq) <= 550 and self.remaining() > 4:
            self.two_opt(seq, max_passes=5)
        self.orient_opt_inplace(seq)
        routes = self.cyclic_balance(seq)
        self.consider(routes, do_ls=True, ls_budget=min(1.2, max(0.3, self.remaining() * 0.12)))
        if self.remaining() > 8 and len(self.req) > 1 and not self.optimal():
            start = self.req[len(self.req) // 2]
            seq = self.nn_route(self.req, start_eid=start)
            self.orient_opt_inplace(seq)
            routes = self.cyclic_balance(seq)
            self.consider(routes, do_ls=True, ls_budget=0.6)

    def try_insertions(self):
        if not self.use_delta or self.time_up() or self.optimal():
            return
        orders = [sorted(self.req, key=lambda e: -self.solo[e])]
        if self.remaining() > 8:
            orders.append(sorted(self.req, key=lambda e: -(self.dist[self.depot][self.eu[e]] + self.dist[self.depot][self.ev[e]])))
        if self.remaining() > 14 and len(self.req) <= 650:
            orders.append(self.angular_eids(False))
        for order in orders:
            if self.time_up() or self.optimal():
                return
            routes = [[] for _ in range(self.P)]
            costs = [0] * self.P
            dumped = False
            for ii, eid in enumerate(order):
                if self.time_up():
                    for e2 in order[ii:]:
                        self._append_lightest(routes, costs, e2)
                    dumped = True
                    break
                self.insert_edge_best(routes, costs, eid)
            budget = 0.4 if dumped or self.remaining() < 8 else 1.0
            self.consider(routes, do_ls=True, ls_budget=budget)

    def cut_points(self, seq):
        n = len(seq)
        if n <= 10:
            return list(range(n + 1))
        cuts = {0, n}
        scored = []
        orients = self.orients
        dist = self.dist
        for i in range(1, n):
            e1 = orients[seq[i - 1][0]][seq[i - 1][1]][1]
            s2 = orients[seq[i][0]][seq[i][1]][0]
            scored.append((dist[e1][s2], i))
        scored.sort(reverse=True)
        for _c, i in scored[:8]:
            cuts.add(i)
        step = max(1, n // 5)
        for i in range(0, n + 1, step):
            cuts.add(i)
        return sorted(cuts)

    def try_cross(self, routes, costs):
        P = self.P
        if not costs:
            return False
        ms = max(costs)
        total = sum(costs)
        best_key = (ms, total)
        best = None
        crits = [k for k in range(P) if routes[k] and costs[k] == ms]
        if not crits:
            return False
        for k in crits:
            A = routes[k]
            cutsA = self.cut_points(A)
            for m in range(P):
                if m == k:
                    continue
                B = routes[m]
                cutsB = self.cut_points(B)
                for i in cutsA:
                    preA = A[:i]
                    sufA_base = A[i:]
                    for j in cutsB:
                        preB = B[:j]
                        sufB_base = B[j:]
                        variantsA = (sufA_base, [(e, 1 - d) for e, d in reversed(sufA_base)])
                        variantsB = (sufB_base, [(e, 1 - d) for e, d in reversed(sufB_base)])
                        for sufA in variantsA:
                            for sufB in variantsB:
                                newA = preA + sufB
                                newB = preB + sufA
                                ca = self.route_cost(newA)
                                cb = self.route_cost(newB)
                                new_ms = ca if ca >= cb else cb
                                for t in range(P):
                                    if t != k and t != m and costs[t] > new_ms:
                                        new_ms = costs[t]
                                if new_ms > best_key[0]:
                                    continue
                                new_total = total - costs[k] - costs[m] + ca + cb
                                key = (new_ms, new_total)
                                if key < best_key:
                                    best_key = key
                                    best = (k, m, newA, newB, ca, cb)
                if self.time_up():
                    break
            if self.time_up():
                break
        if best is None:
            return False
        k, m, newA, newB, ca, cb = best
        routes[k] = newA
        routes[m] = newB
        costs[k] = ca
        costs[m] = cb
        return True

    def intra_once(self, seq):
        n = len(seq)
        if n < 2 or n > 180 or not self.use_delta:
            return False
        cost = self.route_cost(seq)
        best = None
        best_c = cost
        L2s = self.L2
        for i in range(n):
            eid = seq[i][0]
            d0 = seq[i][1]
            base = cost + self.removal_dh(seq, i) - L2s[eid]
            tmp = seq[:i] + seq[i + 1:]
            for d in (0, 1):
                s, e = self.orients[eid][d]
                for pos in range(n):
                    if d == d0 and pos == i:
                        continue
                    nc = base + self.ins_dh(tmp, pos, s, e) + L2s[eid]
                    if nc < best_c:
                        best_c = nc
                        best = (i, pos, d)
            if (i & 7) == 0 and self.time_up():
                break
        if best is None:
            return False
        i, pos, d = best
        eid = seq[i][0]
        tmp = seq[:i] + seq[i + 1:]
        tmp.insert(pos, (eid, d))
        if self.route_cost(tmp) < cost:
            seq[:] = tmp
            return True
        return False

    def try_relocate(self, routes, costs):
        if not self.use_delta or not costs:
            return False
        P = self.P
        ms = max(costs)
        total = sum(costs)
        best_key = (ms, total)
        best = None
        crits = [k for k in range(P) if routes[k] and costs[k] == ms]
        dist = self.dist
        depot = self.depot
        for k in crits:
            seqk = routes[k]
            ck = costs[k]
            nk = len(seqk)
            for i in range(nk):
                if (i & 15) == 0 and self.time_up():
                    break
                eid = seqk[i][0]
                L2 = self.L2[eid]
                new_ck = ck + self.removal_dh(seqk, i) - L2
                if new_ck > best_key[0]:
                    continue
                for m in range(P):
                    if m == k:
                        continue
                    seqm = routes[m]
                    cm = costs[m]
                    other = new_ck
                    for t in range(P):
                        if t != k and t != m and costs[t] > other:
                            other = costs[t]
                    if other > best_key[0] and new_ck > best_key[0]:
                        continue
                    nm = len(seqm)
                    for d in (0, 1):
                        s, e = self.orients[eid][d]
                        for pos in range(nm + 1):
                            if nm == 0:
                                dh = dist[depot][s] + dist[e][depot]
                            else:
                                dh = self.ins_dh(seqm, pos, s, e)
                            new_cm = cm + dh + L2
                            new_ms = new_ck if new_ck >= new_cm else new_cm
                            if other > new_ms:
                                new_ms = other
                            if new_ms > best_key[0]:
                                continue
                            new_total = total - ck - cm + new_ck + new_cm
                            key = (new_ms, new_total)
                            if key < best_key:
                                best_key = key
                                best = (k, i, m, pos, d)
            if self.time_up():
                break
        if best is None:
            return False
        k, i, m, pos, d = best
        eid = routes[k][i][0]
        old_k = routes[k][:]
        old_m = routes[m][:]
        old_ck = costs[k]
        old_cm = costs[m]
        routes[k].pop(i)
        routes[m].insert(pos, (eid, d))
        costs[k] = self.route_cost(routes[k])
        costs[m] = self.route_cost(routes[m])
        new_ms = max(costs)
        new_total = sum(costs)
        if (new_ms, new_total) < (ms, total):
            return True
        routes[k] = old_k
        routes[m] = old_m
        costs[k] = old_ck
        costs[m] = old_cm
        return False

    def local_search(self, routes, costs, deadline):
        P = self.P
        outer = 0
        while outer < 6 and time.perf_counter() < deadline and not self.time_up():
            outer += 1
            improved = False
            for k in range(P):
                if not routes[k]:
                    continue
                before = costs[k]
                self.two_opt(routes[k], max_passes=6)
                self.orient_opt_inplace(routes[k])
                costs[k] = self.route_cost(routes[k])
                if costs[k] < before:
                    improved = True
                if time.perf_counter() >= deadline or self.time_up():
                    return
            if costs:
                k = 0
                bk = costs[0]
                for i in range(1, P):
                    if costs[i] > bk:
                        bk = costs[i]
                        k = i
                if routes[k] and self.intra_once(routes[k]):
                    costs[k] = self.route_cost(routes[k])
                    improved = True
            steps = 0
            while steps < 8 and time.perf_counter() < deadline and not self.time_up():
                if not self.try_relocate(routes, costs):
                    break
                steps += 1
                improved = True
            total_e = 0
            for r in routes:
                total_e += len(r)
            if total_e <= 340 and time.perf_counter() < deadline and not self.time_up():
                if self.try_cross(routes, costs):
                    improved = True
            if not improved:
                break

    def lns_worst(self, routes, costs, frac):
        if not self.use_delta:
            return
        scored = []
        for k, seq in enumerate(routes):
            c = costs[k]
            for i in range(len(seq)):
                eid = seq[i][0]
                new_c = c + self.removal_dh(seq, i) - self.L2[eid]
                scored.append((c - new_c, k, i))
        if not scored:
            return
        scored.sort(reverse=True)
        total_e = 0
        for r in routes:
            total_e += len(r)
        nrem = max(1, int(total_e * frac))
        nrem = min(nrem, len(scored))
        by = {}
        for _save, k, i in scored[:nrem]:
            by.setdefault(k, []).append(i)
        removed = []
        for k, idxs in by.items():
            seq = routes[k]
            for i in sorted(set(idxs), reverse=True):
                if 0 <= i < len(seq):
                    removed.append(seq.pop(i)[0])
            costs[k] = self.route_cost(routes[k])
        self.rng.shuffle(removed)
        for ii, eid in enumerate(removed):
            if self.time_up():
                for e2 in removed[ii:]:
                    self._append_lightest(routes, costs, e2)
                return
            self.insert_edge_best(routes, costs, eid)

    def lns_random(self, routes, costs, frac):
        if not self.use_delta:
            return
        removed = []
        for k in range(self.P):
            seq = routes[k]
            if not seq:
                continue
            nrem = int(len(seq) * frac)
            if nrem < 1 and self.rng.random() < frac:
                nrem = 1
            nrem = min(nrem, len(seq))
            if nrem <= 0:
                continue
            idxs = self.rng.sample(range(len(seq)), nrem)
            for i in sorted(idxs, reverse=True):
                removed.append(seq.pop(i)[0])
            costs[k] = self.route_cost(routes[k])
        self.rng.shuffle(removed)
        for ii, eid in enumerate(removed):
            if self.time_up():
                for e2 in removed[ii:]:
                    self._append_lightest(routes, costs, e2)
                return
            self.insert_edge_best(routes, costs, eid)

    def lns_critical(self, routes, costs):
        if not self.use_delta:
            return
        P = self.P
        k = 0
        bk = costs[0]
        for i in range(1, P):
            if costs[i] > bk:
                bk = costs[i]
                k = i
        if not routes[k]:
            return
        edges = [eid for eid, _d in routes[k]]
        routes[k] = []
        costs[k] = 0
        self.rng.shuffle(edges)
        for ii, eid in enumerate(edges):
            if self.time_up():
                for e2 in edges[ii:]:
                    self._append_lightest(routes, costs, e2)
                return
            self.insert_edge_best(routes, costs, eid)

    def split_heavy(self, routes, costs):
        P = self.P
        k = 0
        m = 0
        for i in range(1, P):
            if costs[i] > costs[k]:
                k = i
            if costs[i] < costs[m]:
                m = i
        if k == m or len(routes[k]) < 4:
            return
        seq = routes[k]
        mid = len(seq) // 2
        routes[k] = seq[:mid]
        routes[m] = routes[m] + seq[mid:]
        costs[k] = self.route_cost(routes[k])
        costs[m] = self.route_cost(routes[m])

    def meta_loop(self):
        if self.best_routes is None or self.optimal():
            return
        stag = 0
        mode = 0
        while not self.time_up() and not self.optimal():
            gap = self.best_ms - self.lb
            if gap <= 0:
                return
            limit = 4 if gap <= max(2, self.best_ms // 40) else 12
            if stag >= limit:
                return
            ms_before = self.best_ms
            routes = [r[:] for r in self.best_routes]
            costs = [self.route_cost(r) for r in routes]
            m = mode % 5
            mode += 1
            if m == 0:
                self.lns_worst(routes, costs, 0.1)
            elif m == 1:
                self.lns_random(routes, costs, 0.14)
            elif m == 2:
                self.lns_critical(routes, costs)
            elif m == 3:
                self.split_heavy(routes, costs)
            else:
                self.lns_random(routes, costs, 0.26)
            if self.audit(routes):
                end = min(self.deadline, time.perf_counter() + 1.25)
                self.local_search(routes, costs, end)
                if self.audit(routes):
                    self._maybe_save(routes)
            if self.best_ms < ms_before:
                stag = 0
            else:
                stag += 1

    def emit(self, routes):
        if routes is None or not self.audit(routes):
            return None
        out = []
        depot = self.depot
        MOVE = self.MOVE
        for seq in routes:
            if not seq:
                out.append('.')
                continue
            mv = []
            pos = depot
            ok = True
            for eid, d in seq:
                s, e = self.orients[eid][d]
                if pos != s:
                    path = self.reconstruct(pos, s)
                    if not path:
                        return None
                    for a, b in zip(path, path[1:]):
                        ch = MOVE.get((a, b))
                        if not ch:
                            return None
                        mv.append(ch.lower())
                ch = MOVE.get((s, e))
                if not ch:
                    return None
                mv.append(ch)
                pos = e
            if pos != depot:
                path = self.reconstruct(pos, depot)
                if not path:
                    return None
                for a, b in zip(path, path[1:]):
                    ch = MOVE.get((a, b))
                    if not ch:
                        return None
                    mv.append(ch.lower())
            out.append(''.join(mv) if mv else '.')
        if len(out) != self.P:
            return None
        return out

    def validate_moves(self, moves):
        if not moves or len(moves) != self.P:
            return False
        W = self.W
        H = self.H
        depot = self.depot
        elook = self.elook
        plowed = [False] * self.S
        for ms in moves:
            pos = depot
            if ms == '.':
                continue
            if not ms:
                return False
            for ch in ms:
                x = pos % W
                y = pos // W
                if ch == 'N' or ch == 'n':
                    y += 1
                elif ch == 'S' or ch == 's':
                    y -= 1
                elif ch == 'E' or ch == 'e':
                    x += 1
                elif ch == 'W' or ch == 'w':
                    x -= 1
                else:
                    return False
                if x < 0 or y < 0 or x >= W or y >= H:
                    return False
                npos = y * W + x
                eid = elook[pos].get(npos)
                if eid is None:
                    return False
                if ch.isupper():
                    plowed[eid] = True
                pos = npos
            if pos != depot:
                return False
        for eid in self.req:
            if not plowed[eid]:
                return False
        return True

    def finish(self):
        fb = fallback_moves(self.W, self.H, self.P, self.dx, self.dy, self.raw)
        if self.best_routes is None:
            return fb
        moves = self.emit(self.best_routes)
        if not moves or any(len(m) > 100000 for m in moves) or not self.validate_moves(moves):
            if fb and self._fallback_ok(fb):
                return fb
            return ['.'] * self.P
        return moves

    def _fallback_ok(self, moves):
        try:
            return self.validate_moves(moves)
        except Exception:
            return False

    def solve(self):
        try:
            return self._solve()
        except Exception:
            try:
                return fallback_moves(self.W, self.H, self.P, self.dx, self.dy, self.raw)
            except Exception:
                return ['.'] * self.P

    def _solve(self):
        if not self.req:
            return ['.'] * self.P
        self.compute_distances()
        if not self.dist_complete:
            return fallback_moves(self.W, self.H, self.P, self.dx, self.dy, self.raw)
        self.compute_lb()
        self.use_delta = self._test_deltas()
        self.use_orient = self._test_orient()
        base = self.safe_sequences()
        self.consider(base, do_ls=True, ls_budget=min(1.6, max(0.3, self.remaining() * 0.12)))
        if self.optimal():
            return self.finish()
        R = len(self.req)
        if R <= 7 and not self.time_up():
            self.brute_partitions()
            if not self._brute_hit_time:
                return self.finish()
        if self.P == 2 and 7 < R <= 12 and not self.time_up() and not self.optimal():
            self.brute_p2()
            if self.optimal():
                return self.finish()
        if not self.time_up() and not self.optimal():
            self.try_sequence_seeds()
        if not self.time_up() and not self.optimal() and self.remaining() > 3:
            try:
                routes = self.agglomerative()
                self.consider(routes, do_ls=True, ls_budget=min(1.0, max(0.2, self.remaining() * 0.1)))
            except Exception:
                pass
        if not self.time_up() and not self.optimal():
            self.try_insertions()
        if not self.time_up() and not self.optimal():
            self.meta_loop()
        return self.finish()


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    try:
        infos = socket.getaddrinfo('localhost', 7474, type=socket.SOCK_STREAM)
    except Exception:
        sys.exit(1)
    sock = None
    for fam, typ, proto, _canon, addr in infos:
        s = None
        try:
            s = socket.socket(fam, typ, proto)
            s.settimeout(2.0)
            s.connect(addr)
            s.settimeout(None)
            try:
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except Exception:
                pass
            sock = s
            break
        except Exception:
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
    if sock is None:
        sys.exit(1)
    try:
        sock.sendall((name + '\n').encode('ascii'))
        reader = sock.makefile('r', encoding='ascii', newline='\n')
        while True:
            line = reader.readline()
            if not line:
                break
            if line.endswith('\n'):
                line = line[:-1]
            if line.endswith('\r'):
                line = line[:-1]
            if line == 'TOURNAMENT_END':
                break
            if not line.startswith('ROUND '):
                continue
            t0 = time.perf_counter()
            try:
                parts = line.split()
                rn = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                P = int(parts[4])
                dx = int(parts[5])
                dy = int(parts[6])
                S = int(parts[7])
            except Exception:
                break
            streets = []
            bad = False
            for _ in range(S):
                sl = reader.readline()
                if not sl:
                    bad = True
                    break
                if sl.endswith('\n'):
                    sl = sl[:-1]
                if sl.endswith('\r'):
                    sl = sl[:-1]
                sp = sl.split()
                if len(sp) != 7:
                    bad = True
                    break
                try:
                    streets.append((int(sp[1]), int(sp[2]), int(sp[3]), int(sp[4]), int(sp[5]), int(sp[6])))
                except Exception:
                    bad = True
                    break
            if bad:
                break
            try:
                solver = Solver(W, H, P, dx, dy, streets, t0, rn)
                moves = solver.solve()
            except Exception:
                try:
                    moves = fallback_moves(W, H, P, dx, dy, streets)
                except Exception:
                    moves = ['.'] * P
            if not moves or len(moves) != P:
                moves = ['.'] * P
            out_lines = []
            for k in range(P):
                mv = moves[k] if moves[k] else '.'
                out_lines.append('ROUTE %d %d %s\n' % (rn, k, mv))
            try:
                sock.sendall(''.join(out_lines).encode('ascii'))
            except Exception:
                break
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == '__main__':
    main()
