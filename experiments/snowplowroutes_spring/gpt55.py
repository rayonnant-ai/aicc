# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI ChatGPT
import os
import sys
import socket
import heapq
import time
import math
from array import array

INF = 10 ** 12
MAX_ROUTE_MOVES = 99980

sys.setrecursionlimit(10000)


class RoundSolver:
    def __init__(self, w, h, p, depot_x, depot_y, streets, deadline=None):
        self.W = w
        self.H = h
        self.P = p
        self.N = w * h
        self.depot = depot_y * w + depot_x
        self.deadline = deadline if deadline is not None else time.time() + 25.0

        self.adj = [[] for _ in range(self.N)]
        self.edge_u = []
        self.edge_v = []
        self.edge_len = []
        self.edge_req = []
        self.pair_to_eid = {}

        self.req_edge_ids = []
        self.req_u = []
        self.req_v = []
        self.req_len = []
        self.midx2 = []
        self.midy2 = []

        for x1, y1, x2, y2, length, required in streets:
            u = y1 * w + x1
            v = y2 * w + x2
            eid = len(self.edge_len)
            self.edge_u.append(u)
            self.edge_v.append(v)
            self.edge_len.append(length)
            self.edge_req.append(bool(required))
            self.pair_to_eid[(u, v) if u < v else (v, u)] = eid
            self.adj[u].append((v, length, eid))
            self.adj[v].append((u, length, eid))
            if required:
                tid = len(self.req_edge_ids)
                self.req_edge_ids.append(eid)
                self.req_u.append(u)
                self.req_v.append(v)
                self.req_len.append(length)
                self.midx2.append((u % w) + (v % w))
                self.midy2.append((u // w) + (v // w))

        self.M = len(self.req_edge_ids)
        self.dist, self.prev = self._all_pairs_shortest_paths()
        self.distD = self.dist[self.depot]
        self.depot_path_cache = [None] * self.N
        self.depot_path_cache[self.depot] = []
        self.loop_cost = []
        for tid in range(self.M):
            u = self.req_u[tid]
            v = self.req_v[tid]
            l = self.req_len[tid]
            self.loop_cost.append(min(self.distD[u] + 2 * l + self.distD[v],
                                      self.distD[v] + 2 * l + self.distD[u]))

    def _all_pairs_shortest_paths(self):
        dist_rows = []
        prev_rows = []
        n = self.N
        for s in range(n):
            d = [INF] * n
            pr = [-1] * n
            d[s] = 0
            heap = [(0, s)]
            while heap:
                du, u = heapq.heappop(heap)
                if du != d[u]:
                    continue
                for v, w, _eid in self.adj[u]:
                    nd = du + w
                    if nd < d[v]:
                        d[v] = nd
                        pr[v] = u
                        heapq.heappush(heap, (nd, v))
            dist_rows.append(array('i', d))
            prev_rows.append(array('h', pr))
        return dist_rows, prev_rows

    def move_char(self, a, b):
        if b == a + 1:
            return 'E'
        if b == a - 1:
            return 'W'
        if b == a + self.W:
            return 'N'
        return 'S'

    def start_node(self, tid, orient):
        return self.req_u[tid] if orient == 0 else self.req_v[tid]

    def end_node(self, tid, orient):
        return self.req_v[tid] if orient == 0 else self.req_u[tid]

    def path_moves(self, src, dst):
        if src == dst:
            return ''
        pr = self.prev[src]
        rev = []
        cur = dst
        while cur != src:
            par = pr[cur]
            if par < 0:
                return ''
            rev.append(cur)
            cur = par
        rev.append(src)
        parts = []
        for i in range(len(rev) - 1, 0, -1):
            parts.append(self.move_char(rev[i], rev[i - 1]).lower())
        return ''.join(parts)

    def path_edges_from_depot(self, dst):
        cached = self.depot_path_cache[dst]
        if cached is not None:
            return cached
        pr = self.prev[self.depot]
        edges = []
        cur = dst
        while cur != self.depot:
            par = pr[cur]
            if par < 0:
                break
            key = (par, cur) if par < cur else (cur, par)
            edges.append(self.pair_to_eid[key])
            cur = par
        edges.reverse()
        self.depot_path_cache[dst] = edges
        return edges

    def route_cost(self, route):
        cur = self.depot
        cost = 0
        for tid, orient in route:
            a = self.start_node(tid, orient)
            b = self.end_node(tid, orient)
            cost += self.dist[cur][a] + 2 * self.req_len[tid]
            cur = b
        cost += self.dist[cur][self.depot]
        return cost

    def route_to_moves(self, route):
        if not route:
            return '.'
        cur = self.depot
        parts = []
        for tid, orient in route:
            a = self.start_node(tid, orient)
            b = self.end_node(tid, orient)
            parts.append(self.path_moves(cur, a))
            parts.append(self.move_char(a, b).upper())
            cur = b
        parts.append(self.path_moves(cur, self.depot))
        s = ''.join(parts)
        return s if s else '.'

    def two_opt_route(self, route):
        n = len(route)
        if n == 0:
            return 0
        cost = self.route_cost(route)
        max_passes = 4 if n <= 250 else 2
        dist = self.dist
        depot = self.depot

        for _ in range(max_passes):
            starts = [self.start_node(t, o) for t, o in route]
            ends = [self.end_node(t, o) for t, o in route]
            best_delta = 0
            best_i = -1
            best_j = -1

            for i in range(n):
                prev_node = depot if i == 0 else ends[i - 1]
                si = starts[i]
                d_prev_si = dist[prev_node][si]
                for j in range(i, n):
                    next_node = depot if j == n - 1 else starts[j + 1]
                    delta = dist[prev_node][ends[j]] + dist[si][next_node] - d_prev_si - dist[ends[j]][next_node]
                    if delta < best_delta:
                        best_delta = delta
                        best_i = i
                        best_j = j

            if best_delta >= 0:
                break

            segment = [(t, o ^ 1) for (t, o) in reversed(route[best_i:best_j + 1])]
            route[best_i:best_j + 1] = segment
            cost += best_delta

        return self.route_cost(route)

    def insertion_delta(self, route, pos, tid):
        dist = self.dist
        prev_node = self.depot if pos == 0 else self.end_node(route[pos - 1][0], route[pos - 1][1])
        next_node = self.depot if pos == len(route) else self.start_node(route[pos][0], route[pos][1])
        old = dist[prev_node][next_node]
        u = self.req_u[tid]
        v = self.req_v[tid]
        service = 2 * self.req_len[tid]
        d0 = dist[prev_node][u] + service + dist[v][next_node] - old
        d1 = dist[prev_node][v] + service + dist[u][next_node] - old
        if d0 <= d1:
            return d0, 0
        return d1, 1

    def removal_delta(self, route, pos):
        tid, orient = route[pos]
        dist = self.dist
        prev_node = self.depot if pos == 0 else self.end_node(route[pos - 1][0], route[pos - 1][1])
        next_node = self.depot if pos == len(route) - 1 else self.start_node(route[pos + 1][0], route[pos + 1][1])
        a = self.start_node(tid, orient)
        b = self.end_node(tid, orient)
        old = dist[prev_node][a] + 2 * self.req_len[tid] + dist[b][next_node]
        new = dist[prev_node][next_node]
        return new - old

    def replace_delta(self, route, pos, new_tid):
        old_tid, old_orient = route[pos]
        dist = self.dist
        prev_node = self.depot if pos == 0 else self.end_node(route[pos - 1][0], route[pos - 1][1])
        next_node = self.depot if pos == len(route) - 1 else self.start_node(route[pos + 1][0], route[pos + 1][1])

        old_a = self.start_node(old_tid, old_orient)
        old_b = self.end_node(old_tid, old_orient)
        old_cost = dist[prev_node][old_a] + 2 * self.req_len[old_tid] + dist[old_b][next_node]

        u = self.req_u[new_tid]
        v = self.req_v[new_tid]
        service = 2 * self.req_len[new_tid]
        c0 = dist[prev_node][u] + service + dist[v][next_node]
        c1 = dist[prev_node][v] + service + dist[u][next_node]
        if c0 <= c1:
            return c0 - old_cost, 0
        return c1 - old_cost, 1

    def balance_routes(self, routes, costs, max_iters=35):
        p = self.P
        if self.M <= p:
            return [self.route_cost(r) for r in routes]

        for _ in range(max_iters):
            current_max = max(costs)
            r = costs.index(current_max)
            if not routes[r]:
                break

            best = None
            best_result = current_max

            # Relocate one task from the heaviest route.
            for i in range(len(routes[r])):
                tid, _orient = routes[r][i]
                rem_delta = self.removal_delta(routes[r], i)
                new_r_cost = costs[r] + rem_delta
                for s in range(p):
                    if s == r:
                        continue
                    other_max = 0
                    for q in range(p):
                        if q != r and q != s and costs[q] > other_max:
                            other_max = costs[q]
                    for pos in range(len(routes[s]) + 1):
                        ins_delta, ins_orient = self.insertion_delta(routes[s], pos, tid)
                        new_s_cost = costs[s] + ins_delta
                        result = max(new_r_cost, new_s_cost, other_max)
                        if result < best_result:
                            best_result = result
                            best = ('relocate', i, s, pos, ins_orient, rem_delta, ins_delta)

            if best is not None:
                _, i, s, pos, ins_orient, rem_delta, ins_delta = best
                tid, _ = routes[r].pop(i)
                routes[s].insert(pos, (tid, ins_orient))
                costs[r] += rem_delta
                costs[s] += ins_delta
                continue

            # Swap one task from the heaviest route with another route.
            for i in range(len(routes[r])):
                tid_r, _ = routes[r][i]
                for s in range(p):
                    if s == r or not routes[s]:
                        continue
                    other_max = 0
                    for q in range(p):
                        if q != r and q != s and costs[q] > other_max:
                            other_max = costs[q]
                    for j in range(len(routes[s])):
                        tid_s, _ = routes[s][j]
                        dr, orient_s_in_r = self.replace_delta(routes[r], i, tid_s)
                        ds, orient_r_in_s = self.replace_delta(routes[s], j, tid_r)
                        result = max(costs[r] + dr, costs[s] + ds, other_max)
                        if result < best_result:
                            best_result = result
                            best = ('swap', i, s, j, orient_s_in_r, orient_r_in_s, dr, ds)

            if best is None:
                break

            _, i, s, j, orient_s_in_r, orient_r_in_s, dr, ds = best
            tid_r, _ = routes[r][i]
            tid_s, _ = routes[s][j]
            routes[r][i] = (tid_s, orient_s_in_r)
            routes[s][j] = (tid_r, orient_r_in_s)
            costs[r] += dr
            costs[s] += ds

        return [self.route_cost(r) for r in routes]

    def build_insertion_candidate(self, order, do_balance=True):
        routes = [[] for _ in range(self.P)]
        costs = [0] * self.P
        dist = self.dist

        for tid in order:
            max1 = max(costs)
            max2 = 0
            count1 = 0
            for c in costs:
                if c == max1:
                    count1 += 1
                elif c > max2:
                    max2 = c

            best_score = None
            best_r = 0
            best_pos = 0
            best_orient = 0
            best_delta = 0

            u = self.req_u[tid]
            v = self.req_v[tid]
            service = 2 * self.req_len[tid]

            for r in range(self.P):
                route = routes[r]
                other_max = max2 if (costs[r] == max1 and count1 == 1) else max1
                for pos in range(len(route) + 1):
                    prev_node = self.depot if pos == 0 else self.end_node(route[pos - 1][0], route[pos - 1][1])
                    next_node = self.depot if pos == len(route) else self.start_node(route[pos][0], route[pos][1])
                    old = dist[prev_node][next_node]
                    d0 = dist[prev_node][u] + service + dist[v][next_node] - old
                    new_cost0 = costs[r] + d0
                    score0 = (max(other_max, new_cost0), new_cost0, d0, len(route), r)
                    if best_score is None or score0 < best_score:
                        best_score = score0
                        best_r = r
                        best_pos = pos
                        best_orient = 0
                        best_delta = d0

                    d1 = dist[prev_node][v] + service + dist[u][next_node] - old
                    new_cost1 = costs[r] + d1
                    score1 = (max(other_max, new_cost1), new_cost1, d1, len(route), r)
                    if score1 < best_score:
                        best_score = score1
                        best_r = r
                        best_pos = pos
                        best_orient = 1
                        best_delta = d1

            routes[best_r].insert(best_pos, (tid, best_orient))
            costs[best_r] += best_delta

        for r in range(self.P):
            costs[r] = self.two_opt_route(routes[r])

        if do_balance:
            costs = self.balance_routes(routes, costs, 28)
            for r in range(self.P):
                costs[r] = self.two_opt_route(routes[r])
            costs = [self.route_cost(rt) for rt in routes]

        return routes, costs

    def nearest_neighbor_order(self):
        remaining = [True] * self.M
        order = []
        cur = self.depot
        dist = self.dist
        for _ in range(self.M):
            best = None
            best_tid = -1
            best_end = cur
            for tid in range(self.M):
                if not remaining[tid]:
                    continue
                u = self.req_u[tid]
                v = self.req_v[tid]
                du = dist[cur][u]
                dv = dist[cur][v]
                if du <= dv:
                    val = du
                    end = v
                else:
                    val = dv
                    end = u
                score = (val, self.loop_cost[tid], self.req_len[tid])
                if best is None or score < best:
                    best = score
                    best_tid = tid
                    best_end = end
            remaining[best_tid] = False
            order.append(best_tid)
            cur = best_end
        return order

    def morton_key(self, tid):
        x = self.midx2[tid]
        y = self.midy2[tid]
        z = 0
        for i in range(8):
            z |= ((x >> i) & 1) << (2 * i)
            z |= ((y >> i) & 1) << (2 * i + 1)
        return z

    def make_orders(self):
        ids = list(range(self.M))
        orders = []

        hard = sorted(ids, key=lambda t: (self.loop_cost[t], self.req_len[t]), reverse=True)
        orders.append(('insert_hard', hard, True))

        far = sorted(ids, key=lambda t: (max(self.distD[self.req_u[t]], self.distD[self.req_v[t]]), self.req_len[t]), reverse=True)
        orders.append(('insert_far', far, True))

        long_first = sorted(ids, key=lambda t: (self.req_len[t], self.loop_cost[t]), reverse=True)
        orders.append(('insert_long', long_first, False))

        row = sorted(ids, key=lambda t: (self.midy2[t], self.midx2[t] if ((self.midy2[t] // 2) % 2 == 0) else -self.midx2[t]))
        orders.append(('insert_row', row, False))

        morton = sorted(ids, key=self.morton_key)
        orders.append(('insert_morton', morton, False))

        return orders

    def orient_segment(self, order, left, right):
        if left > right:
            return []
        q = right - left + 1
        tid = order[left]
        c0 = self.distD[self.req_u[tid]] + 2 * self.req_len[tid]
        c1 = self.distD[self.req_v[tid]] + 2 * self.req_len[tid]
        end0 = self.req_v[tid]
        end1 = self.req_u[tid]

        prev0 = [0] * q
        prev1 = [0] * q

        for off in range(1, q):
            tid2 = order[left + off]
            u = self.req_u[tid2]
            v = self.req_v[tid2]
            service = 2 * self.req_len[tid2]

            a0 = c0 + self.dist[end0][u]
            a1 = c1 + self.dist[end1][u]
            if a0 <= a1:
                nc0 = a0 + service
                prev0[off] = 0
            else:
                nc0 = a1 + service
                prev0[off] = 1

            b0 = c0 + self.dist[end0][v]
            b1 = c1 + self.dist[end1][v]
            if b0 <= b1:
                nc1 = b0 + service
                prev1[off] = 0
            else:
                nc1 = b1 + service
                prev1[off] = 1

            c0, c1 = nc0, nc1
            end0, end1 = v, u

        last_tid = order[right]
        final0 = c0 + self.dist[self.req_v[last_tid]][self.depot]
        final1 = c1 + self.dist[self.req_u[last_tid]][self.depot]
        state = 0 if final0 <= final1 else 1

        states = [0] * q
        for off in range(q - 1, -1, -1):
            states[off] = state
            if off > 0:
                state = prev0[off] if state == 0 else prev1[off]

        return [(order[left + i], states[i]) for i in range(q)]

    def build_sequence_candidate(self, order):
        m = len(order)
        if m == 0:
            return [[] for _ in range(self.P)], [0] * self.P

        C = []
        max_single = 0
        dist = self.dist
        depot = self.depot

        for i in range(m):
            row = array('i', [0]) * m
            tid = order[i]
            u = self.req_u[tid]
            v = self.req_v[tid]
            service = 2 * self.req_len[tid]
            c0 = dist[depot][u] + service
            c1 = dist[depot][v] + service
            end0 = v
            end1 = u
            val = min(c0 + dist[end0][depot], c1 + dist[end1][depot])
            row[i] = val
            if val > max_single:
                max_single = val

            for j in range(i + 1, m):
                tid2 = order[j]
                u2 = self.req_u[tid2]
                v2 = self.req_v[tid2]
                service2 = 2 * self.req_len[tid2]
                nc0 = min(c0 + dist[end0][u2], c1 + dist[end1][u2]) + service2
                nc1 = min(c0 + dist[end0][v2], c1 + dist[end1][v2]) + service2
                c0, c1 = nc0, nc1
                end0, end1 = v2, u2
                row[j] = min(c0 + dist[end0][depot], c1 + dist[end1][depot])
            C.append(row)

        def farthest(i, limit):
            row = C[i]
            lo = i
            hi = m - 1
            ans = i - 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if row[mid] <= limit:
                    ans = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            return ans

        def feasible(limit):
            i = 0
            used = 0
            while i < m and used < self.P:
                j = farthest(i, limit)
                if j < i:
                    return False
                i = j + 1
                used += 1
            return i >= m

        lo = max_single
        hi = C[0][m - 1]
        if hi < lo:
            hi = lo
        while lo < hi:
            mid = (lo + hi) // 2
            if feasible(mid):
                hi = mid
            else:
                lo = mid + 1
        limit = lo

        segments = []
        i = 0
        while i < m and len(segments) < self.P:
            j = farthest(i, limit)
            if j < i:
                j = i
            segments.append((i, j))
            i = j + 1

        if i < m and segments:
            old_l, _old_r = segments[-1]
            segments[-1] = (old_l, m - 1)

        routes = []
        for l, r in segments:
            routes.append(self.orient_segment(order, l, r))
        while len(routes) < self.P:
            routes.append([])

        for r in range(self.P):
            self.two_opt_route(routes[r])
        costs = [self.route_cost(rt) for rt in routes]
        return routes, costs

    def build_dfs_routes(self, groups):
        all_moves = []
        all_costs = []

        for group in groups:
            if not group:
                all_moves.append('.')
                all_costs.append(0)
                continue

            assigned = set()
            union_edges = set()
            for tid in group:
                eid = self.req_edge_ids[tid]
                assigned.add(eid)
                union_edges.add(eid)
                u = self.req_u[tid]
                v = self.req_v[tid]
                attach = u if self.distD[u] <= self.distD[v] else v
                for pe in self.path_edges_from_depot(attach):
                    union_edges.add(pe)

            local_adj = [[] for _ in range(self.N)]
            for eid in union_edges:
                u = self.edge_u[eid]
                v = self.edge_v[eid]
                local_adj[u].append((v, eid))
                local_adj[v].append((u, eid))

            visited = set()
            plowed = set()
            parts = []
            cost = 0

            def dfs(u):
                nonlocal cost
                for v, eid in local_adj[u]:
                    if eid in visited:
                        continue
                    visited.add(eid)
                    upper = eid in assigned and eid not in plowed
                    if upper:
                        plowed.add(eid)
                    ch = self.move_char(u, v)
                    if upper:
                        parts.append(ch.upper())
                        cost += 2 * self.edge_len[eid]
                    else:
                        parts.append(ch.lower())
                        cost += self.edge_len[eid]
                    dfs(v)
                    parts.append(self.move_char(v, u).lower())
                    cost += self.edge_len[eid]

            dfs(self.depot)
            s = ''.join(parts)
            all_moves.append(s if s else '.')
            all_costs.append(cost)

        while len(all_moves) < self.P:
            all_moves.append('.')
            all_costs.append(0)
        return all_moves[:self.P], all_costs[:self.P]

    def validate_moves(self, moves):
        plowed = set()
        max_cost = 0
        for route in moves:
            if route == '.':
                cost = 0
                cur = self.depot
            else:
                cost = 0
                cur = self.depot
                for ch in route:
                    x = cur % self.W
                    y = cur // self.W
                    c = ch.lower()
                    if c == 'n':
                        if y + 1 >= self.H:
                            return False, 0
                        nxt = cur + self.W
                    elif c == 's':
                        if y <= 0:
                            return False, 0
                        nxt = cur - self.W
                    elif c == 'e':
                        if x + 1 >= self.W:
                            return False, 0
                        nxt = cur + 1
                    elif c == 'w':
                        if x <= 0:
                            return False, 0
                        nxt = cur - 1
                    else:
                        return False, 0
                    key = (cur, nxt) if cur < nxt else (nxt, cur)
                    eid = self.pair_to_eid.get(key)
                    if eid is None:
                        return False, 0
                    if ch.isupper():
                        cost += 2 * self.edge_len[eid]
                        if self.edge_req[eid]:
                            plowed.add(eid)
                    else:
                        cost += self.edge_len[eid]
                    cur = nxt
            if cur != self.depot:
                return False, 0
            if cost > max_cost:
                max_cost = cost

        for eid in self.req_edge_ids:
            if eid not in plowed:
                return False, 0
        return True, max_cost

    def solve(self):
        candidates = []

        def add_oriented(name, routes, costs):
            candidates.append({
                'type': 'oriented',
                'name': name,
                'routes': routes,
                'costs': costs,
                'max': max(costs) if costs else 0,
            })

        def add_moves(name, moves, costs):
            candidates.append({
                'type': 'moves',
                'name': name,
                'moves': moves,
                'costs': costs,
                'max': max(costs) if costs else 0,
            })

        if self.M == 0:
            return ['.'] * self.P

        orders = self.make_orders()
        first_routes = None

        for idx, (name, order, do_balance) in enumerate(orders):
            if time.time() > self.deadline:
                break
            routes, costs = self.build_insertion_candidate(order, do_balance=do_balance)
            add_oriented(name, routes, costs)
            if idx == 0:
                first_routes = routes
                groups = [[tid for tid, _o in rt] for rt in routes]
                moves, dfs_costs = self.build_dfs_routes(groups)
                add_moves(name + '_dfs', moves, dfs_costs)

        seq_orders = []
        if time.time() < self.deadline:
            nn = self.nearest_neighbor_order()
            seq_orders.append(('seq_nn', nn))
            seq_orders.append(('seq_nn_rev', list(reversed(nn))))

        ids = list(range(self.M))
        depot_x = self.depot % self.W
        depot_y = self.depot // self.W

        row = sorted(ids, key=lambda t: (self.midy2[t], self.midx2[t] if ((self.midy2[t] // 2) % 2 == 0) else -self.midx2[t]))
        col = sorted(ids, key=lambda t: (self.midx2[t], self.midy2[t] if ((self.midx2[t] // 2) % 2 == 0) else -self.midy2[t]))
        morton = sorted(ids, key=self.morton_key)
        angle = sorted(ids, key=lambda t: (math.atan2(self.midy2[t] - 2 * depot_y, self.midx2[t] - 2 * depot_x),
                                           (self.midx2[t] - 2 * depot_x) ** 2 + (self.midy2[t] - 2 * depot_y) ** 2))
        seq_orders.extend([('seq_row', row), ('seq_col', col), ('seq_morton', morton), ('seq_angle', angle)])

        added_seq_dfs = False
        for name, order in seq_orders:
            if time.time() > self.deadline:
                break
            routes, costs = self.build_sequence_candidate(order)
            add_oriented(name, routes, costs)
            if not added_seq_dfs:
                groups = [[tid for tid, _o in rt] for rt in routes]
                moves, dfs_costs = self.build_dfs_routes(groups)
                add_moves(name + '_dfs', moves, dfs_costs)
                added_seq_dfs = True

        if first_routes is None:
            hard = sorted(range(self.M), key=lambda t: (self.loop_cost[t], self.req_len[t]), reverse=True)
            routes, costs = self.build_insertion_candidate(hard, do_balance=False)
            add_oriented('fallback_insert', routes, costs)

        all_group = [list(range(self.M))] + [[] for _ in range(self.P - 1)]
        moves, costs = self.build_dfs_routes(all_group)
        add_moves('emergency_all_dfs', moves, costs)

        candidates.sort(key=lambda c: (c['max'], sum(c['costs'])))

        for cand in candidates:
            if cand['type'] == 'moves':
                moves = cand['moves']
            else:
                moves = [self.route_to_moves(rt) for rt in cand['routes']]

            if any(len(mv) > MAX_ROUTE_MOVES for mv in moves):
                continue
            ok, _score = self.validate_moves(moves)
            if ok:
                return moves

        return moves


def parse_street_line(line):
    parts = line.split()
    return (int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4]), int(parts[5]), int(parts[6]))


def play_round(round_num, w, h, p, depot_x, depot_y, streets):
    deadline = time.time() + 27.0
    solver = RoundSolver(w, h, p, depot_x, depot_y, streets, deadline)
    return solver.solve()


def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    try:
        sock = socket.create_connection(('localhost', 7474))
    except OSError:
        sys.exit(1)

    try:
        sock.sendall(botname.encode('ascii') + b'\n')
    except Exception:
        try:
            sock.close()
        finally:
            sys.exit(1)

    f = sock.makefile('rb')

    while True:
        line_b = f.readline()
        if not line_b:
            break
        if not line_b.endswith(b'\n'):
            break
        try:
            line = line_b[:-1].decode('ascii')
        except UnicodeDecodeError:
            break

        if line.startswith('ROUND '):
            parts = line.split()
            if len(parts) != 8:
                break
            round_num = int(parts[1])
            w = int(parts[2])
            h = int(parts[3])
            p = int(parts[4])
            depot_x = int(parts[5])
            depot_y = int(parts[6])
            s_count = int(parts[7])

            streets = []
            ok = True
            for _ in range(s_count):
                sb = f.readline()
                if not sb or not sb.endswith(b'\n'):
                    ok = False
                    break
                try:
                    sl = sb[:-1].decode('ascii')
                    streets.append(parse_street_line(sl))
                except Exception:
                    ok = False
                    break
            if not ok:
                break

            try:
                routes = play_round(round_num, w, h, p, depot_x, depot_y, streets)
            except Exception:
                try:
                    solver = RoundSolver(w, h, p, depot_x, depot_y, streets, time.time() + 5.0)
                    groups = [list(range(solver.M))] + [[] for _ in range(p - 1)]
                    routes, _costs = solver.build_dfs_routes(groups)
                except Exception:
                    routes = ['.'] * p

            out_lines = []
            for k in range(p):
                mv = routes[k] if k < len(routes) and routes[k] else '.'
                out_lines.append(f'ROUTE {round_num} {k} {mv}')
            try:
                sock.sendall(('\n'.join(out_lines) + '\n').encode('ascii'))
            except Exception:
                break

        elif line == 'TOURNAMENT_END':
            break
        else:
            continue

    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
