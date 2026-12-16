# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import heapq
import math
import os
import random
import socket
import sys
import time


INF = 10 ** 18


class Solver:
    def __init__(self, width, height, plows, depot, streets, round_start):
        self.w = width
        self.h = height
        self.p = plows
        self.depot = depot
        self.streets = streets
        self.n = width * height
        self.round_start = round_start
        self.hard_deadline = round_start + 23.0
        self.adj = [[] for _ in range(self.n)]
        for u, v, length, required in streets:
            self.adj[u].append((v, length))
            self.adj[v].append((u, length))
        self.dist = []
        self.parents = []
        self.u = []
        self.v = []
        self.service = []
        self.difficulty = []
        self.r = 0
        self.search_end = self.hard_deadline
        self.rng = random.Random(9176 + width * 131 + height * 17 + plows)

    def prepare(self):
        n = self.n
        adj = self.adj
        for source in range(n):
            distances = [INF] * n
            parent = [-1] * n
            distances[source] = 0
            heap = [(0, source)]
            while heap:
                value, node = heapq.heappop(heap)
                if value != distances[node]:
                    continue
                for other, length in adj[node]:
                    candidate = value + length
                    if candidate < distances[other]:
                        distances[other] = candidate
                        parent[other] = node
                        heapq.heappush(heap, (candidate, other))
            self.dist.append(distances)
            self.parents.append(parent)

        for u, v, length, required in self.streets:
            if required:
                self.u.append(u)
                self.v.append(v)
                self.service.append(2 * length)
        self.r = len(self.u)
        d0 = self.dist[self.depot]
        for i in range(self.r):
            u = self.u[i]
            v = self.v[i]
            tour = self.service[i] + min(d0[u] + d0[v], d0[v] + d0[u])
            self.difficulty.append(tour)

        if self.r < 60:
            budget = 5.0
        elif self.r < 220:
            budget = 8.0
        else:
            budget = 12.0
        self.search_end = min(self.hard_deadline, self.round_start + budget)

    def start(self, code):
        task = code >> 1
        return self.u[task] if not (code & 1) else self.v[task]

    def end(self, code):
        task = code >> 1
        return self.v[task] if not (code & 1) else self.u[task]

    def route_cost(self, route):
        if not route:
            return 0
        dist = self.dist
        current = self.depot
        total = 0
        for code in route:
            a = self.start(code)
            total += dist[current][a] + self.service[code >> 1]
            current = self.end(code)
        return total + dist[current][self.depot]

    def costs(self, routes):
        return [self.route_cost(route) for route in routes]

    def key(self, routes):
        costs = self.costs(routes)
        return max(costs, default=0), sum(costs)

    def best_insertion(self, route, task):
        dist = self.dist
        service = self.service[task]
        best = None
        size = len(route)
        for orientation in (0, 1):
            code = 2 * task + orientation
            a = self.start(code)
            b = self.end(code)
            for pos in range(size + 1):
                previous = self.depot if pos == 0 else self.end(route[pos - 1])
                following = self.depot if pos == size else self.start(route[pos])
                delta = (service + dist[previous][a] + dist[b][following]
                         - dist[previous][following])
                candidate = (delta, pos, code)
                if best is None or candidate < best:
                    best = candidate
        return best

    def removal_cost(self, route, pos, old_cost):
        code = route[pos]
        previous = self.depot if pos == 0 else self.end(route[pos - 1])
        following = self.depot if pos + 1 == len(route) else self.start(route[pos + 1])
        a = self.start(code)
        b = self.end(code)
        return (old_cost - self.service[code >> 1]
                - self.dist[previous][a] - self.dist[b][following]
                + self.dist[previous][following])

    def replacement_cost(self, route, pos, new_code, old_cost):
        old_code = route[pos]
        previous = self.depot if pos == 0 else self.end(route[pos - 1])
        following = self.depot if pos + 1 == len(route) else self.start(route[pos + 1])
        old_a = self.start(old_code)
        old_b = self.end(old_code)
        new_a = self.start(new_code)
        new_b = self.end(new_code)
        return (old_cost
                - self.service[old_code >> 1]
                - self.dist[previous][old_a]
                - self.dist[old_b][following]
                + self.service[new_code >> 1]
                + self.dist[previous][new_a]
                + self.dist[new_b][following])

    def parallel_construct(self, order, initial=None):
        if initial is None:
            routes = [[] for _ in range(self.p)]
        else:
            routes = [route[:] for route in initial]
        costs = self.costs(routes)
        total = sum(costs)
        for task in order:
            best = None
            for r in range(self.p):
                delta, pos, code = self.best_insertion(routes[r], task)
                new_cost = costs[r] + delta
                other_max = 0
                for q in range(self.p):
                    if q != r and costs[q] > other_max:
                        other_max = costs[q]
                candidate_key = (max(other_max, new_cost), total + delta,
                                 new_cost, r, pos, code)
                if best is None or candidate_key < best[0]:
                    best = (candidate_key, r, pos, code, delta)
            _, r, pos, code, delta = best
            routes[r].insert(pos, code)
            costs[r] += delta
            total += delta
        return routes

    def single_construct(self, order):
        route = []
        for task in order:
            _, pos, code = self.best_insertion(route, task)
            route.insert(pos, code)
        return route

    def two_opt(self, route, max_passes=30):
        if len(route) < 2:
            if len(route) == 1:
                cost = self.route_cost(route)
                previous = self.depot
                following = self.depot
                code = route[0]
                flipped = code ^ 1
                old = (self.dist[previous][self.start(code)]
                       + self.dist[self.end(code)][following])
                new = (self.dist[previous][self.start(flipped)]
                       + self.dist[self.end(flipped)][following])
                if new < old:
                    route[0] = flipped
                    return cost + new - old
            return self.route_cost(route)

        dist = self.dist
        passes = 0
        while passes < max_passes:
            if time.monotonic() >= self.search_end:
                break
            passes += 1
            improved = False
            size = len(route)
            for i in range(size):
                previous = self.depot if i == 0 else self.end(route[i - 1])
                first_start = self.start(route[i])
                for j in range(i, size):
                    following = self.depot if j + 1 == size else self.start(route[j + 1])
                    last_end = self.end(route[j])
                    old = dist[previous][first_start] + dist[last_end][following]
                    new = dist[previous][last_end] + dist[first_start][following]
                    if new < old:
                        route[i:j + 1] = [code ^ 1 for code in reversed(route[i:j + 1])]
                        improved = True
                        break
                if improved:
                    break
            if not improved:
                break
        return self.route_cost(route)

    def or_opt(self, route, max_moves=25):
        cost = self.route_cost(route)
        moves = 0
        while moves < max_moves and len(route) > 1:
            if time.monotonic() >= self.search_end:
                break
            moves += 1
            changed = False
            for i in range(len(route)):
                code = route[i]
                shortened = route[:i] + route[i + 1:]
                shortened_cost = self.removal_cost(route, i, cost)
                delta, pos, new_code = self.best_insertion(shortened, code >> 1)
                if shortened_cost + delta < cost:
                    shortened.insert(pos, new_code)
                    route = shortened
                    cost += shortened_cost + delta - cost
                    changed = True
                    break
            if not changed:
                break
        return route

    def best_relocation(self, routes, costs):
        source = max(range(self.p), key=lambda r: costs[r])
        current_key = (max(costs), sum(costs))
        total = sum(costs)
        best = None
        for pos in range(len(routes[source])):
            if time.monotonic() >= self.search_end:
                return None
            code = routes[source][pos]
            task = code >> 1
            source_cost = self.removal_cost(routes[source], pos, costs[source])
            for target in range(self.p):
                if target == source:
                    continue
                delta, insert_pos, new_code = self.best_insertion(routes[target], task)
                target_cost = costs[target] + delta
                other_max = 0
                for q in range(self.p):
                    if q != source and q != target and costs[q] > other_max:
                        other_max = costs[q]
                new_max = max(other_max, source_cost, target_cost)
                new_total = total - costs[source] - costs[target] + source_cost + target_cost
                candidate_key = (new_max, new_total)
                if candidate_key < current_key:
                    candidate = (candidate_key, source, pos, target,
                                 insert_pos, new_code)
                    if best is None or candidate < best:
                        best = candidate
        return best

    def best_swap(self, routes, costs):
        source = max(range(self.p), key=lambda r: costs[r])
        current_key = (max(costs), sum(costs))
        total = sum(costs)
        best = None
        for source_pos, source_code in enumerate(routes[source]):
            if time.monotonic() >= self.search_end:
                return None
            source_task = source_code >> 1
            for target in range(self.p):
                if target == source:
                    continue
                for target_pos, target_code in enumerate(routes[target]):
                    target_task = target_code >> 1
                    for source_orientation in (0, 1):
                        new_source_code = 2 * target_task + source_orientation
                        source_cost = self.replacement_cost(
                            routes[source], source_pos, new_source_code, costs[source])
                        for target_orientation in (0, 1):
                            new_target_code = 2 * source_task + target_orientation
                            target_cost = self.replacement_cost(
                                routes[target], target_pos, new_target_code, costs[target])
                            other_max = 0
                            for q in range(self.p):
                                if q != source and q != target and costs[q] > other_max:
                                    other_max = costs[q]
                            new_max = max(other_max, source_cost, target_cost)
                            new_total = (total - costs[source] - costs[target]
                                         + source_cost + target_cost)
                            candidate_key = (new_max, new_total)
                            if candidate_key < current_key:
                                candidate = (candidate_key, source, source_pos,
                                             target, target_pos, new_source_code,
                                             new_target_code)
                                if best is None or candidate < best:
                                    best = candidate
        return best

    def balance(self, routes, max_iterations=20):
        changed = False
        for _ in range(max_iterations):
            if time.monotonic() >= self.search_end:
                break
            costs = self.costs(routes)
            move = self.best_relocation(routes, costs)
            if move is not None:
                _, source, pos, target, insert_pos, new_code = move
                routes[source].pop(pos)
                routes[target].insert(insert_pos, new_code)
                changed = True
                continue
            swap = self.best_swap(routes, costs)
            if swap is None:
                break
            (_, source, source_pos, target, target_pos,
             new_source_code, new_target_code) = swap
            routes[source][source_pos] = new_source_code
            routes[target][target_pos] = new_target_code
            changed = True
        return changed

    def improve(self, routes, rounds=2):
        for cycle in range(rounds):
            if time.monotonic() >= self.search_end:
                break
            for r in range(self.p):
                routes[r] = self.or_opt(routes[r], 12) if len(routes[r]) < 100 else routes[r]
                self.two_opt(routes[r], 18 if cycle == 0 else 8)
            if not self.balance(routes, 12 if cycle == 0 else 6):
                break
        for route in routes:
            self.two_opt(route, 5)
        return routes

    def split_sequence(self, sequence):
        count = len(sequence)
        if count == 0:
            return [[] for _ in range(self.p)]
        dist = self.dist
        segment = []
        for i in range(count):
            row = []
            accumulated = 0
            previous_end = -1
            first_start = self.start(sequence[i])
            for j in range(i, count):
                code = sequence[j]
                if j == i:
                    accumulated = self.service[code >> 1]
                else:
                    accumulated += (dist[previous_end][self.start(code)]
                                    + self.service[code >> 1])
                previous_end = self.end(code)
                row.append(dist[self.depot][first_start] + accumulated
                           + dist[previous_end][self.depot])
            segment.append(row)
            if time.monotonic() >= self.search_end:
                return None

        kmax = min(self.p, count)
        previous_max = [INF] * (count + 1)
        previous_sum = [INF] * (count + 1)
        previous_max[0] = 0
        previous_sum[0] = 0
        parents = [[-1] * (count + 1) for _ in range(kmax + 1)]

        for k in range(1, kmax + 1):
            current_max = [INF] * (count + 1)
            current_sum = [INF] * (count + 1)
            for end_pos in range(k, count + 1):
                best = None
                for begin in range(k - 1, end_pos):
                    if previous_max[begin] >= INF:
                        continue
                    seg_cost = segment[begin][end_pos - begin - 1]
                    candidate = (max(previous_max[begin], seg_cost),
                                 previous_sum[begin] + seg_cost, begin)
                    if best is None or candidate < best:
                        best = candidate
                if best is not None:
                    current_max[end_pos], current_sum[end_pos], parents[k][end_pos] = best
            previous_max = current_max
            previous_sum = current_sum
            if time.monotonic() >= self.search_end:
                return None

        pieces = []
        end_pos = count
        for k in range(kmax, 0, -1):
            begin = parents[k][end_pos]
            if begin < 0:
                return None
            pieces.append(sequence[begin:end_pos])
            end_pos = begin
        pieces.reverse()
        while len(pieces) < self.p:
            pieces.append([])
        return pieces

    def nearest_sequence(self):
        remaining = set(range(self.r))
        sequence = []
        current = self.depot
        while remaining:
            best = None
            for task in remaining:
                for orientation in (0, 1):
                    code = 2 * task + orientation
                    candidate = (self.dist[current][self.start(code)],
                                 -self.difficulty[task], task, code)
                    if best is None or candidate < best:
                        best = candidate
            _, _, task, code = best
            remaining.remove(task)
            sequence.append(code)
            current = self.end(code)
        return sequence

    def exact_routes(self):
        count = self.r
        full = 1 << count
        width = 2 * count
        dp = [[INF] * width for _ in range(full)]
        parent = [[-1] * width for _ in range(full)]
        for task in range(count):
            for orientation in (0, 1):
                code = 2 * task + orientation
                dp[1 << task][code] = (self.dist[self.depot][self.start(code)]
                                       + self.service[task])

        tour_cost = [INF] * full
        tour_last = [-1] * full
        tour_cost[0] = 0
        for mask in range(1, full):
            if (mask & 255) == 0 and time.monotonic() >= self.hard_deadline:
                return None
            best_finish = INF
            best_code = -1
            for last in range(width):
                value = dp[mask][last]
                if value >= INF or not (mask & (1 << (last >> 1))):
                    continue
                finish = value + self.dist[self.end(last)][self.depot]
                if finish < best_finish:
                    best_finish = finish
                    best_code = last
                current = self.end(last)
                for task in range(count):
                    bit = 1 << task
                    if mask & bit:
                        continue
                    new_mask = mask | bit
                    for orientation in (0, 1):
                        code = 2 * task + orientation
                        candidate = (value + self.dist[current][self.start(code)]
                                     + self.service[task])
                        if candidate < dp[new_mask][code]:
                            dp[new_mask][code] = candidate
                            parent[new_mask][code] = last
            tour_cost[mask] = best_finish
            tour_last[mask] = best_code

        kmax = min(self.p, count)
        part_max = [[INF] * full for _ in range(kmax + 1)]
        part_sum = [[INF] * full for _ in range(kmax + 1)]
        part_parent = [[0] * full for _ in range(kmax + 1)]
        part_max[0][0] = 0
        part_sum[0][0] = 0

        for k in range(1, kmax + 1):
            for mask in range(1, full):
                if mask.bit_count() < k:
                    continue
                low = mask & -mask
                rest_bits = mask ^ low
                sub_rest = rest_bits
                best = None
                while True:
                    subset = sub_rest | low
                    remainder = mask ^ subset
                    if (remainder.bit_count() >= k - 1
                            and part_max[k - 1][remainder] < INF):
                        candidate = (max(part_max[k - 1][remainder], tour_cost[subset]),
                                     part_sum[k - 1][remainder] + tour_cost[subset],
                                     subset)
                        if best is None or candidate < best:
                            best = candidate
                    if sub_rest == 0:
                        break
                    sub_rest = (sub_rest - 1) & rest_bits
                if best is not None:
                    part_max[k][mask] = best[0]
                    part_sum[k][mask] = best[1]
                    part_parent[k][mask] = best[2]
            if time.monotonic() >= self.hard_deadline:
                return None

        def reconstruct_tour(mask):
            result = []
            code = tour_last[mask]
            while code >= 0:
                result.append(code)
                previous = parent[mask][code]
                mask ^= 1 << (code >> 1)
                code = previous
            result.reverse()
            return result

        routes = []
        mask = full - 1
        for k in range(kmax, 0, -1):
            subset = part_parent[k][mask]
            routes.append(reconstruct_tour(subset))
            mask ^= subset
        routes.reverse()
        while len(routes) < self.p:
            routes.append([])
        return routes

    def solve(self):
        self.prepare()
        if self.r == 0:
            return ["." for _ in range(self.p)]
        if self.r <= 12:
            exact = self.exact_routes()
            if exact is not None:
                return self.render(exact)

        total_service = sum(self.service)
        lower_bound = max((total_service + self.p - 1) // self.p,
                          max(self.difficulty))
        d0 = self.dist[self.depot]
        angle_order = sorted(
            range(self.r),
            key=lambda i: math.atan2(
                (self.u[i] // self.w + self.v[i] // self.w) * 0.5 - self.depot // self.w,
                (self.u[i] % self.w + self.v[i] % self.w) * 0.5 - self.depot % self.w))
        orders = [
            sorted(range(self.r), key=lambda i: (self.difficulty[i], self.service[i]), reverse=True),
            sorted(range(self.r), key=lambda i: (self.service[i], self.difficulty[i]), reverse=True),
            sorted(range(self.r), key=lambda i: (
                min(d0[self.u[i]], d0[self.v[i]]), self.difficulty[i]), reverse=True),
            angle_order,
        ]
        random_order = list(range(self.r))
        self.rng.shuffle(random_order)
        orders.append(random_order)

        best = None
        best_key = None
        initial_count = 3 if self.r > 500 else len(orders)
        for index, order in enumerate(orders[:initial_count]):
            if index and time.monotonic() >= self.search_end:
                break
            candidate = self.parallel_construct(order)
            candidate = self.improve(candidate, 2 if index else 3)
            candidate_key = self.key(candidate)
            if best is None or candidate_key < best_key:
                best = [route[:] for route in candidate]
                best_key = candidate_key
            if best_key[0] <= lower_bound:
                return self.render(best)

        if time.monotonic() < self.search_end:
            sequence = self.single_construct(orders[0])
            self.two_opt(sequence, 25)
            candidate = self.split_sequence(sequence)
            if candidate is not None:
                candidate = self.improve(candidate, 3)
                candidate_key = self.key(candidate)
                if candidate_key < best_key:
                    best = [route[:] for route in candidate]
                    best_key = candidate_key

        if self.r <= 350 and time.monotonic() < self.search_end and best_key[0] > lower_bound:
            sequence = self.nearest_sequence()
            self.two_opt(sequence, 15)
            candidate = self.split_sequence(sequence)
            if candidate is not None:
                candidate = self.improve(candidate, 2)
                candidate_key = self.key(candidate)
                if candidate_key < best_key:
                    best = [route[:] for route in candidate]
                    best_key = candidate_key

        current = [route[:] for route in best]
        current_key = best_key
        last_improvement = time.monotonic()
        iteration = 0
        while time.monotonic() < self.search_end and best_key[0] > lower_bound:
            iteration += 1
            if iteration > 30 and time.monotonic() - last_improvement > 3.0:
                break
            if iteration % 12 == 0:
                current = [route[:] for route in best]
                current_key = best_key
            candidate = [route[:] for route in current]
            if self.r < 20:
                q = self.rng.randint(1, self.r)
            else:
                q = min(self.r, max(3, min(45, self.r // 18 + self.rng.randint(0, 8))))
            mode = iteration % 3
            if mode == 0:
                removed = set(self.rng.sample(range(self.r), q))
            elif mode == 1:
                candidate_costs = self.costs(candidate)
                source = max(range(self.p), key=lambda r: candidate_costs[r])
                available = [code >> 1 for code in candidate[source]]
                self.rng.shuffle(available)
                removed = set(available[:q])
                if len(removed) < q:
                    for task in self.rng.sample(range(self.r), self.r):
                        removed.add(task)
                        if len(removed) == q:
                            break
            else:
                seed = self.rng.randrange(self.r)
                su = self.u[seed]
                sv = self.v[seed]

                def related_distance(task):
                    return min(
                        self.dist[su][self.u[task]], self.dist[su][self.v[task]],
                        self.dist[sv][self.u[task]], self.dist[sv][self.v[task]])

                removed = set(sorted(range(self.r), key=related_distance)[:q])

            for r in range(self.p):
                candidate[r] = [code for code in candidate[r] if (code >> 1) not in removed]
            repair_order = list(removed)
            if iteration & 1:
                repair_order.sort(key=lambda i: self.difficulty[i], reverse=True)
            else:
                self.rng.shuffle(repair_order)
            candidate = self.parallel_construct(repair_order, candidate)
            for route in candidate:
                self.two_opt(route, 4)
            if iteration % 4 == 0:
                self.balance(candidate, 4)
            candidate_key = self.key(candidate)

            if candidate_key < best_key:
                best = [route[:] for route in candidate]
                best_key = candidate_key
                last_improvement = time.monotonic()
            if candidate_key < current_key:
                current = candidate
                current_key = candidate_key
            else:
                remaining_fraction = max(0.0, min(1.0,
                    (self.search_end - time.monotonic())
                    / max(0.001, self.search_end - self.round_start)))
                temperature = 2.0 + 55.0 * remaining_fraction
                delta = ((candidate_key[0] - current_key[0])
                         + 0.002 * (candidate_key[1] - current_key[1]) / self.p)
                if delta < 250 and self.rng.random() < 0.15 * math.exp(-max(0.0, delta) / temperature):
                    current = candidate
                    current_key = candidate_key

        return self.render(best)

    def move_char(self, a, b, uppercase=False):
        if b == a + 1:
            char = "E"
        elif b == a - 1:
            char = "W"
        elif b == a + self.w:
            char = "N"
        elif b == a - self.w:
            char = "S"
        else:
            raise ValueError("non-neighbouring path nodes")
        return char if uppercase else char.lower()

    def travel(self, source, target):
        if source == target:
            return ""
        parent = self.parents[source]
        path = [target]
        while path[-1] != source:
            previous = parent[path[-1]]
            if previous < 0:
                raise ValueError("unreachable node")
            path.append(previous)
        path.reverse()
        return "".join(self.move_char(path[i], path[i + 1])
                       for i in range(len(path) - 1))

    def render(self, routes):
        rendered = []
        for route in routes:
            pieces = []
            current = self.depot
            for code in route:
                a = self.start(code)
                pieces.append(self.travel(current, a))
                pieces.append(self.move_char(a, self.end(code), True))
                current = self.end(code)
            pieces.append(self.travel(current, self.depot))
            moves = "".join(pieces)
            rendered.append(moves if moves else ".")
        return rendered


def fallback_routes(width, height, plows, depot, streets):
    n = width * height
    adjacency = [[] for _ in range(n)]
    required = {}
    for index, (u, v, length, is_required) in enumerate(streets):
        key = (min(u, v), max(u, v))
        required[key] = is_required
        for copy in (0, 1):
            edge_id = 2 * index + copy
            adjacency[u].append((v, edge_id))
            adjacency[v].append((u, edge_id))

    used = [False] * (2 * len(streets))
    cursors = [0] * n
    stack = [depot]
    path = []
    while stack:
        node = stack[-1]
        while (cursors[node] < len(adjacency[node])
               and used[adjacency[node][cursors[node]][1]]):
            cursors[node] += 1
        if cursors[node] < len(adjacency[node]):
            other, edge_id = adjacency[node][cursors[node]]
            cursors[node] += 1
            if used[edge_id]:
                continue
            used[edge_id] = True
            stack.append(other)
        else:
            path.append(stack.pop())
    path.reverse()

    def char_for(a, b, upper):
        if b == a + 1:
            char = "E"
        elif b == a - 1:
            char = "W"
        elif b == a + width:
            char = "N"
        elif b == a - width:
            char = "S"
        else:
            raise ValueError("bad Euler circuit")
        return char if upper else char.lower()

    plowed = set()
    moves = []
    for i in range(len(path) - 1):
        a = path[i]
        b = path[i + 1]
        key = (min(a, b), max(a, b))
        upper = bool(required.get(key, 0)) and key not in plowed
        if upper:
            plowed.add(key)
        moves.append(char_for(a, b, upper))
    result = ["".join(moves) if moves else "."]
    result.extend("." for _ in range(plows - 1))
    return result


def valid_routes(width, height, plows, depot, streets, routes):
    if len(routes) != plows:
        return False
    edges = {}
    required = set()
    for u, v, length, is_required in streets:
        key = (min(u, v), max(u, v))
        edges[key] = True
        if is_required:
            required.add(key)
    plowed = set()
    for moves in routes:
        if len(moves) > 99000:
            return False
        if moves == ".":
            continue
        if not moves:
            return False
        node = depot
        for char in moves:
            direction = char.upper()
            if direction == "N":
                other = node + width
            elif direction == "S":
                other = node - width
            elif direction == "E":
                other = node + 1
            elif direction == "W":
                other = node - 1
            else:
                return False
            if other < 0 or other >= width * height:
                return False
            if direction == "E" and node % width == width - 1:
                return False
            if direction == "W" and node % width == 0:
                return False
            key = (min(node, other), max(node, other))
            if key not in edges:
                return False
            if char.isupper():
                plowed.add(key)
            node = other
        if node != depot:
            return False
    return required.issubset(plowed)


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 1
    try:
        sock = socket.create_connection(("localhost", 7474))
    except OSError:
        return 1
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode("ascii") + b"\n")
        reader = sock.makefile("rb")
        while True:
            line = reader.readline()
            if not line:
                break
            if line == b"TOURNAMENT_END\n":
                break
            if not line.startswith(b"ROUND "):
                continue
            round_start = time.monotonic()
            parts = line.decode("ascii").split()
            round_number = int(parts[1])
            width = int(parts[2])
            height = int(parts[3])
            plows = int(parts[4])
            depot_x = int(parts[5])
            depot_y = int(parts[6])
            street_count = int(parts[7])
            depot = depot_y * width + depot_x
            streets = []
            for _ in range(street_count):
                street_line = reader.readline()
                if not street_line:
                    return 0
                data = street_line.decode("ascii").split()
                x1 = int(data[1])
                y1 = int(data[2])
                x2 = int(data[3])
                y2 = int(data[4])
                length = int(data[5])
                required = int(data[6])
                streets.append((y1 * width + x1, y2 * width + x2, length, required))
            try:
                solver = Solver(width, height, plows, depot, streets, round_start)
                routes = solver.solve()
                if not valid_routes(width, height, plows, depot, streets, routes):
                    routes = fallback_routes(width, height, plows, depot, streets)
            except Exception:
                routes = fallback_routes(width, height, plows, depot, streets)
            for plow in range(plows):
                answer = f"ROUTE {round_number} {plow} {routes[plow]}\n"
                sock.sendall(answer.encode("ascii"))
        reader.close()
    except (OSError, ValueError):
        return 0
    finally:
        try:
            sock.close()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
