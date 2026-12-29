# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: OpenAI GPT-5.4
import os
import sys
import socket
import time
import heapq
import math


def dir_char(u, v, W):
    if v == u + 1:
        return 'e'
    if v == u - 1:
        return 'w'
    if v == u + W:
        return 'n'
    if v == u - W:
        return 's'

    ux, uy = divmod(u, W)
    vx, vy = divmod(v, W)
    if vx == ux + 1 and vy == uy:
        return 'e'
    if vx == ux - 1 and vy == uy:
        return 'w'
    if vy == uy + 1 and vx == ux:
        return 'n'
    if vy == uy - 1 and vx == ux:
        return 's'
    return 'e'


def all_pairs_dijkstra(adj, n):
    INF = 10 ** 9
    dist_mat = []
    parent_mat = []
    heappush = heapq.heappush
    heappop = heapq.heappop

    for s in range(n):
        dist = [INF] * n
        hops = [INF] * n
        parent = [-1] * n
        dist[s] = 0
        hops[s] = 0
        parent[s] = s
        heap = [(0, 0, s)]

        while heap:
            d, h, u = heappop(heap)
            if d != dist[u] or h != hops[u]:
                continue
            for v, w in adj[u]:
                nd = d + w
                nh = h + 1
                if nd < dist[v] or (nd == dist[v] and nh < hops[v]):
                    dist[v] = nd
                    hops[v] = nh
                    parent[v] = u
                    heappush(heap, (nd, nh, v))

        dist_mat.append(dist)
        parent_mat.append(parent)

    return dist_mat, parent_mat


def solve_round(round_num, W, H, P, depot_x, depot_y, street_data, start_time):
    # Leave a margin before the server's 30-second limit.
    deadline = start_time + 26.0
    heuristic_deadline = deadline - 2.0

    n = W * H
    depot = depot_y * W + depot_x

    adj = [[] for _ in range(n)]
    adj_len = [dict() for _ in range(n)]

    street_u = []
    street_v = []
    street_len = []
    street_req = []

    for x1, y1, x2, y2, length, req in street_data:
        u = y1 * W + x1
        v = y2 * W + x2
        adj[u].append((v, length))
        adj[v].append((u, length))
        adj_len[u][v] = length
        adj_len[v][u] = length

        street_u.append(u)
        street_v.append(v)
        street_len.append(length)
        street_req.append(req)

    def build_full_tour():
        m = len(street_u)
        if m == 0:
            return '', 0

        tour_adj = [[] for _ in range(n)]
        for eid in range(m):
            u = street_u[eid]
            v = street_v[eid]
            tour_adj[u].append((v, eid))
            tour_adj[v].append((u, eid))

        idx = [0] * n
        stack = [depot]
        edge_stack = []
        circuit = []

        while stack:
            u = stack[-1]
            if idx[u] < len(tour_adj[u]):
                v, eid = tour_adj[u][idx[u]]
                idx[u] += 1
                stack.append(v)
                edge_stack.append((u, v, eid))
            else:
                stack.pop()
                if edge_stack:
                    circuit.append(edge_stack.pop())

        circuit.reverse()

        plowed = [False] * m
        chars = []
        cost = 0
        cur = depot

        for u, v, eid in circuit:
            length = street_len[eid]
            if street_req[eid] and not plowed[eid]:
                chars.append(dir_char(u, v, W).upper())
                cost += 2 * length
                plowed[eid] = True
            else:
                chars.append(dir_char(u, v, W))
                cost += length
            cur = v

        return ''.join(chars), cost

    full_moves, full_cost = build_full_tour()

    required_keys = set()
    req_eids = []
    for eid, req in enumerate(street_req):
        if req:
            u = street_u[eid]
            v = street_v[eid]
            req_eids.append(eid)
            required_keys.add((u, v) if u < v else (v, u))

    R = len(req_eids)
    if R == 0:
        return ['.'] * P

    fallback = [full_moves] + ['.'] * (P - 1)

    if time.monotonic() > heuristic_deadline:
        return fallback

    try:
        dist, parent = all_pairs_dijkstra(adj, n)

        task_a = [0] * R
        task_b = [0] * R
        task_len = [0] * R
        task_serv = [0] * R

        for i, eid in enumerate(req_eids):
            u = street_u[eid]
            v = street_v[eid]
            length = street_len[eid]
            task_a[i] = u
            task_b[i] = v
            task_len[i] = length
            task_serv[i] = 2 * length

        mid_x = [0] * R
        mid_y = [0] * R
        task_depot = [0] * R
        indep_cost = [0] * R

        for i in range(R):
            a = task_a[i]
            b = task_b[i]

            x1 = a % W
            y1 = a // W
            x2 = b % W
            y2 = b // W
            mid_x[i] = x1 + x2
            mid_y[i] = y1 + y2

            da = dist[depot][a]
            db = dist[depot][b]
            task_depot[i] = da if da < db else db
            indep_cost[i] = task_serv[i] + min(da + dist[b][depot], db + dist[a][depot])

        total_service = sum(task_serv)
        lower_bound = max((total_service + P - 1) // P, max(indep_cost) if R else 0)

        def recompute_route_cost(route):
            if not route:
                return 0
            cost = 0
            prev = depot
            for t, s, e in route:
                cost += dist[prev][s] + task_serv[t]
                prev = e
            cost += dist[prev][depot]
            return cost

        def best_insert_for_route(route, t):
            ta = task_a[t]
            tb = task_b[t]
            svc = task_serv[t]
            L = len(route)

            best_delta = 10 ** 18
            best_pos = 0
            best_s = ta
            best_e = tb
            prev = depot

            for pos in range(L + 1):
                nxt = depot if pos == L else route[pos][1]
                old = dist[prev][nxt]

                d1 = dist[prev][ta] + svc + dist[tb][nxt] - old
                d2 = dist[prev][tb] + svc + dist[ta][nxt] - old

                if d1 <= d2:
                    delta = d1
                    s = ta
                    e = tb
                else:
                    delta = d2
                    s = tb
                    e = ta

                if delta < best_delta:
                    best_delta = delta
                    best_pos = pos
                    best_s = s
                    best_e = e

                if pos < L:
                    prev = route[pos][2]

            return best_delta, best_pos, best_s, best_e

        def build_insertion(order, balance=True):
            routes = [[] for _ in range(P)]
            costs = [0] * P

            for t in order:
                max1 = max(costs)
                cnt = costs.count(max1)
                max2 = 0
                for c in costs:
                    if c != max1 and c > max2:
                        max2 = c

                best = None

                for r in range(P):
                    delta, pos, s, e = best_insert_for_route(routes[r], t)
                    newcost = costs[r] + delta

                    if balance:
                        max_other = max1 if (costs[r] != max1 or cnt > 1) else max2
                        max_after = newcost if newcost > max_other else max_other
                        score = (max_after, newcost, delta, r)
                    else:
                        score = (delta, newcost, r)

                    if best is None or score < best[0]:
                        best = (score, r, pos, s, e, delta)

                if best is not None:
                    _, r, pos, s, e, delta = best
                    routes[r].insert(pos, (t, s, e))
                    costs[r] += delta

            return routes, costs

        def quick_flip(route, cost, deadline_local, max_passes=2):
            for _ in range(max_passes):
                if time.monotonic() >= deadline_local:
                    break
                changed = False
                L = len(route)
                for i in range(L):
                    prev = depot if i == 0 else route[i - 1][2]
                    nxt = depot if i == L - 1 else route[i + 1][1]
                    t, s, e = route[i]
                    old = dist[prev][s] + dist[e][nxt]
                    new = dist[prev][e] + dist[s][nxt]
                    if new < old:
                        route[i] = (t, e, s)
                        cost += new - old
                        changed = True
                if not changed:
                    break
            return recompute_route_cost(route)

        def optimize_route(route, cost, deadline_local, max_passes=2):
            if len(route) <= 1:
                return recompute_route_cost(route)

            for _ in range(max_passes):
                if time.monotonic() >= deadline_local:
                    break

                changed = False
                L = len(route)

                # Single-task orientation flips.
                for i in range(L):
                    prev = depot if i == 0 else route[i - 1][2]
                    nxt = depot if i == L - 1 else route[i + 1][1]
                    t, s, e = route[i]
                    old = dist[prev][s] + dist[e][nxt]
                    new = dist[prev][e] + dist[s][nxt]
                    if new < old:
                        route[i] = (t, e, s)
                        changed = True

                # Best-improvement 2-opt over edge tasks.
                L = len(route)
                best_delta = 0
                best_i = -1
                best_j = -1

                for i in range(L - 1):
                    if time.monotonic() >= deadline_local:
                        break
                    prev = depot if i == 0 else route[i - 1][2]
                    s_i = route[i][1]
                    d_prev_si = dist[prev][s_i]

                    for j in range(i, L):
                        nxt = depot if j == L - 1 else route[j + 1][1]
                        e_j = route[j][2]
                        delta = (
                            dist[prev][e_j]
                            + dist[s_i][nxt]
                            - d_prev_si
                            - dist[e_j][nxt]
                        )
                        if delta < best_delta:
                            best_delta = delta
                            best_i = i
                            best_j = j

                if best_i >= 0:
                    seg = route[best_i:best_j + 1]
                    route[best_i:best_j + 1] = [
                        (t, e, s) for (t, s, e) in reversed(seg)
                    ]
                    changed = True

                if not changed:
                    break

            return recompute_route_cost(route)

        def try_balance(routes, costs, deadline_local, max_iterations=60):
            if P <= 1:
                for i in range(P):
                    costs[i] = recompute_route_cost(routes[i])
                return costs

            for _ in range(max_iterations):
                if time.monotonic() >= deadline_local:
                    break

                mx = max(costs)
                total = sum(costs)
                cnt_max = sum(1 for c in costs if c == mx)
                current = (mx, cnt_max, total)

                best = None
                source_routes = [i for i, c in enumerate(costs) if c == mx]

                for r in source_routes:
                    if time.monotonic() >= deadline_local:
                        return costs

                    route_r = routes[r]
                    L = len(route_r)
                    if L == 0:
                        continue

                    for idx in range(L):
                        if time.monotonic() >= deadline_local:
                            return costs

                        t, s, e = route_r[idx]
                        prev = depot if idx == 0 else route_r[idx - 1][2]
                        nxt = depot if idx == L - 1 else route_r[idx + 1][1]

                        old = dist[prev][s] + task_serv[t] + dist[e][nxt]
                        new = dist[prev][nxt]
                        rem_delta = old - new
                        new_r_cost = costs[r] - rem_delta

                        for q in range(P):
                            if q == r:
                                continue

                            ins_delta, pos, ins_s, ins_e = best_insert_for_route(routes[q], t)
                            new_q_cost = costs[q] + ins_delta

                            max_other = 0
                            for k in range(P):
                                if k != r and k != q and costs[k] > max_other:
                                    max_other = costs[k]

                            new_mx = new_r_cost if new_r_cost > new_q_cost else new_q_cost
                            if max_other > new_mx:
                                new_mx = max_other

                            new_cnt = 0
                            if new_r_cost == new_mx:
                                new_cnt += 1
                            if new_q_cost == new_mx:
                                new_cnt += 1
                            for k in range(P):
                                if k != r and k != q and costs[k] == new_mx:
                                    new_cnt += 1

                            new_total = total - rem_delta + ins_delta
                            score = (new_mx, new_cnt, new_total)

                            if score < current:
                                if best is None or score < best[0]:
                                    best = (
                                        score,
                                        r,
                                        idx,
                                        q,
                                        ins_delta,
                                        pos,
                                        ins_s,
                                        ins_e,
                                        rem_delta,
                                        t,
                                    )

                if best is None:
                    break

                _, r, idx, q, ins_delta, pos, ins_s, ins_e, rem_delta, t = best

                routes[r].pop(idx)
                costs[r] -= rem_delta

                routes[q].insert(pos, (t, ins_s, ins_e))
                costs[q] += ins_delta

                costs[r] = quick_flip(routes[r], costs[r], deadline_local, max_passes=2)
                costs[q] = quick_flip(routes[q], costs[q], deadline_local, max_passes=2)

            for i in range(P):
                costs[i] = recompute_route_cost(routes[i])
            return costs

        def build_from_assignments(assigns):
            routes = []
            costs = []

            for tasks in assigns:
                route = []
                cost = 0
                for t in tasks:
                    delta, pos, s, e = best_insert_for_route(route, t)
                    route.insert(pos, (t, s, e))
                    cost += delta
                cost = recompute_route_cost(route)
                routes.append(route)
                costs.append(cost)

            while len(routes) < P:
                routes.append([])
                costs.append(0)

            return routes, costs

        def chunk_order(order, parts):
            assigns = [[] for _ in range(parts)]
            if not order:
                return assigns

            total = sum(task_serv[t] for t in order)
            target = total / parts
            idx = 0
            cur = 0

            for t in order:
                if idx < parts - 1 and cur > 0 and cur + task_serv[t] > target:
                    idx += 1
                    cur = 0
                assigns[idx].append(t)
                cur += task_serv[t]

            return assigns

        def lpt_assignment(order, weights):
            assigns = [[] for _ in range(P)]
            loads = [0] * P

            for t in order:
                best_q = 0
                best_load = loads[0]
                for q in range(1, P):
                    if loads[q] < best_load:
                        best_load = loads[q]
                        best_q = q
                assigns[best_q].append(t)
                loads[best_q] += weights[t]

            return assigns

        candidates = []

        def add_candidate(routes, costs):
            if not routes:
                return
            score = max(costs) if costs else 0
            total = sum(costs)
            if score <= full_cost:
                candidates.append((
                    score,
                    total,
                    [list(route) for route in routes],
                    list(costs),
                ))

        base = list(range(R))

        angle_order = sorted(
            base,
            key=lambda i: math.atan2(mid_y[i] - 2 * depot_y, mid_x[i] - 2 * depot_x)
        )

        orders = [
            sorted(base, key=lambda i: -task_serv[i]),
            sorted(base, key=lambda i: task_depot[i]),
            sorted(base, key=lambda i: -task_depot[i]),
            sorted(base, key=lambda i: (mid_x[i], mid_y[i])),
            sorted(base, key=lambda i: (mid_y[i], mid_x[i])),
            sorted(base, key=lambda i: (mid_x[i] + mid_y[i], mid_x[i])),
            angle_order,
            sorted(base, key=lambda i: (-task_serv[i], task_depot[i])),
        ]

        best_score_so_far = full_cost + 1

        for order in orders:
            if time.monotonic() > heuristic_deadline - 3.0:
                break

            routes, costs = build_insertion(order, True)
            for r in range(P):
                costs[r] = optimize_route(routes[r], costs[r], heuristic_deadline, max_passes=2)

            add_candidate(routes, costs)
            score = max(costs)
            if score < best_score_so_far:
                best_score_so_far = score

            if best_score_so_far <= lower_bound:
                break

        if best_score_so_far > lower_bound and time.monotonic() < heuristic_deadline - 3.0:
            x_order = sorted(base, key=lambda i: (mid_x[i], mid_y[i]))
            y_order = sorted(base, key=lambda i: (mid_y[i], mid_x[i]))
            indep_order = sorted(base, key=lambda i: -indep_cost[i])

            assignment_sources = [
                chunk_order(angle_order, P),
                chunk_order(x_order, P),
                chunk_order(y_order, P),
                lpt_assignment(indep_order, indep_cost),
            ]

            for assigns in assignment_sources:
                if time.monotonic() > heuristic_deadline - 3.0:
                    break

                routes, costs = build_from_assignments(assigns)
                for r in range(P):
                    costs[r] = optimize_route(routes[r], costs[r], heuristic_deadline, max_passes=2)

                add_candidate(routes, costs)
                score = max(costs)
                if score < best_score_so_far:
                    best_score_so_far = score

                if best_score_so_far <= lower_bound:
                    break

        candidates.sort(key=lambda x: (x[0], x[1]))

        # Improve a few of the best candidates by moving tasks away from bottleneck routes.
        for cand in candidates[:3]:
            if time.monotonic() > heuristic_deadline - 1.0:
                break

            _, _, routes_copy, costs_copy = cand
            routes = [list(route) for route in routes_copy]
            costs = list(costs_copy)

            try_balance(routes, costs, heuristic_deadline, max_iterations=60)

            for r in range(P):
                costs[r] = optimize_route(routes[r], costs[r], heuristic_deadline, max_passes=3)

            add_candidate(routes, costs)

        candidates.sort(key=lambda x: (x[0], x[1]))

        def path_chars_cost(u, v):
            if u == v:
                return [], 0, True

            row = parent[u]
            cur = v
            edges = []

            while cur != u:
                p = row[cur]
                if p < 0:
                    return None, 0, False
                edges.append((p, cur))
                cur = p

            chars = []
            cost = 0
            for p, q in reversed(edges):
                length = adj_len[p].get(q)
                if length is None:
                    return None, 0, False
                chars.append(dir_char(p, q, W))
                cost += length

            return chars, cost, True

        def routes_to_moves(routes):
            moves_list = []
            actual_costs = []
            move_limit = 99980

            for route in routes:
                if not route:
                    moves_list.append('.')
                    actual_costs.append(0)
                    continue

                chars = []
                cur = depot
                cost = 0

                for t, s, e in route:
                    if cur != s:
                        pc, pcost, ok = path_chars_cost(cur, s)
                        if not ok:
                            return None
                        chars.extend(pc)
                        cost += pcost
                        cur = s
                        if len(chars) > move_limit:
                            return None

                    length = adj_len[s].get(e)
                    if length is None:
                        return None

                    chars.append(dir_char(s, e, W).upper())
                    cost += 2 * length
                    cur = e

                    if len(chars) > move_limit:
                        return None

                if cur != depot:
                    pc, pcost, ok = path_chars_cost(cur, depot)
                    if not ok:
                        return None
                    chars.extend(pc)
                    cost += pcost
                    if len(chars) > move_limit:
                        return None

                moves = ''.join(chars)
                if not moves:
                    return None

                moves_list.append(moves)
                actual_costs.append(cost)

            return moves_list, actual_costs

        def validate_moves(moves_list):
            if len(moves_list) != P:
                return False, 0

            valid_chars = set('NESWnesw')
            plowed = set()
            makespan = 0

            for k, moves in enumerate(moves_list):
                prefix_len = len(f"ROUTE {round_num} {k} ")
                if len(moves) + prefix_len > 100000:
                    return False, 0

                cost = 0
                cur = depot

                if moves == '.':
                    pass
                else:
                    if not moves:
                        return False, 0

                    for c in moves:
                        if c not in valid_chars:
                            return False, 0

                        low = c.lower()
                        if low == 'n':
                            nxt = cur + W
                        elif low == 's':
                            nxt = cur - W
                        elif low == 'e':
                            nxt = cur + 1
                        elif low == 'w':
                            nxt = cur - 1
                        else:
                            return False, 0

                        length = adj_len[cur].get(nxt)
                        if length is None:
                            return False, 0

                        if c.isupper():
                            cost += 2 * length
                            key = (cur, nxt) if cur < nxt else (nxt, cur)
                            if key in required_keys:
                                plowed.add(key)
                        else:
                            cost += length

                        cur = nxt

                if cur != depot:
                    return False, 0

                if cost > makespan:
                    makespan = cost

            if plowed != required_keys:
                return False, 0

            return True, makespan

        for score, total, routes, costs in candidates[:5]:
            if time.monotonic() > deadline - 0.5:
                break

            generated = routes_to_moves(routes)
            if generated is None:
                continue

            moves_list, actual_costs = generated
            ok, makespan = validate_moves(moves_list)
            if ok and makespan <= full_cost:
                return moves_list

        # Safe fallback: one plow traverses an Euler tour of the doubled street graph.
        ok, _ = validate_moves(fallback)
        return fallback

    except Exception:
        return fallback


def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)

    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass

    sock.settimeout(None)
    sock.sendall(botname.encode('ascii') + b'\n')

    f = sock.makefile('r', encoding='ascii', newline='\n')

    while True:
        line = f.readline()
        if not line:
            break

        line = line.strip()
        if not line:
            continue

        parts = line.split()
        if not parts:
            continue

        cmd = parts[0]

        if cmd == 'ROUND':
            round_start = time.monotonic()
            round_num = int(parts[1])
            W = int(parts[2])
            H = int(parts[3])
            P = int(parts[4])
            depot_x = int(parts[5])
            depot_y = int(parts[6])
            S = int(parts[7])

            street_data = []
            for _ in range(S):
                sline = f.readline()
                if not sline:
                    break
                sp = sline.split()
                if len(sp) < 7:
                    continue
                x1 = int(sp[1])
                y1 = int(sp[2])
                x2 = int(sp[3])
                y2 = int(sp[4])
                length = int(sp[5])
                req = int(sp[6])
                street_data.append((x1, y1, x2, y2, length, req))

            try:
                moves_list = solve_round(
                    round_num,
                    W,
                    H,
                    P,
                    depot_x,
                    depot_y,
                    street_data,
                    round_start,
                )
            except Exception:
                moves_list = ['.'] * P

            if not isinstance(moves_list, list) or len(moves_list) != P:
                moves_list = ['.'] * P

            out_lines = []
            for k, moves in enumerate(moves_list):
                if not isinstance(moves, str) or not moves:
                    moves = '.'
                out_lines.append(f"ROUTE {round_num} {k} {moves}\n")

            sock.sendall(''.join(out_lines).encode('ascii'))

        elif cmd == 'TOURNAMENT_END':
            break

        else:
            # OK, INVALID, END_ROUND, or any other control line.
            pass

    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
