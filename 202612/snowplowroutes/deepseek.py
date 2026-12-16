# bot author: DeepSeek V4-Pro-0813 (deepseek/deepseek-v4-pro-0813 via OpenRouter)
# bot author: snowplow_routes_opt
import sys
import os
import socket
import time
import heapq


def solve_round(W, H, P, depot_xy, streets):
    start_time = time.monotonic()
    V = W * H
    dep_x, dep_y = depot_xy
    depot = dep_y * W + dep_x

    eu = []
    ev = []
    elen = []
    adj = [[] for _ in range(V)]
    required_ids = []

    for idx, (x1, y1, x2, y2, length, req) in enumerate(streets):
        u = y1 * W + x1
        v = y2 * W + x2
        eu.append(u)
        ev.append(v)
        elen.append(length)
        adj[u].append((v, length))
        adj[v].append((u, length))
        if req == 1:
            required_ids.append(idx)

    needed_sources = set([depot])
    for eid in required_ids:
        needed_sources.add(eu[eid])
        needed_sources.add(ev[eid])
    needed_sources = list(needed_sources)

    INF = 10**18
    dist_mat = [None] * V
    prev_mat = [None] * V

    # Dijkstra from every vertex that can be used as a route endpoint.
    for s in needed_sources:
        dist = [INF] * V
        hops = [INF] * V
        prev = [-1] * V
        dist[s] = 0
        hops[s] = 0
        heap = [(0, 0, s)]
        while heap:
            d, h, u = heapq.heappop(heap)
            if d != dist[u] or h != hops[u]:
                continue
            for v, w in adj[u]:
                nd = d + w
                nh = h + 1
                if nd < dist[v] or (nd == dist[v] and nh < hops[v]):
                    dist[v] = nd
                    hops[v] = nh
                    prev[v] = u
                    heapq.heappush(heap, (nd, nh, v))
        dist_mat[s] = dist
        prev_mat[s] = prev

    def move_char(a, b):
        ax = a % W
        ay = a // W
        bx = b % W
        by = b // W
        if bx == ax + 1:
            return 'E'
        if bx == ax - 1:
            return 'W'
        if by == ay + 1:
            return 'N'
        if by == ay - 1:
            return 'S'
        raise ValueError("non-adjacent move")

    path_cache = {}

    def path_moves(s, t):
        key = (s, t)
        if key in path_cache:
            return path_cache[key]
        if s == t:
            res = ""
        else:
            prev = prev_mat[s]
            cur = t
            nodes = []
            while cur != s:
                nodes.append(cur)
                nxt = prev[cur]
                if nxt == -1:
                    break
                cur = nxt
            nodes.reverse()
            chars = []
            pnode = s
            for node in nodes:
                chars.append(move_char(pnode, node).lower())
                pnode = node
            res = "".join(chars)
        path_cache[key] = res
        return res

    def route_nearest_neighbor(edge_ids):
        m = len(edge_ids)
        if m == 0:
            return 0, []
        remaining = list(edge_ids)
        current = depot
        travel = 0
        service = 0
        seq = []
        while remaining:
            dcur = dist_mat[current]
            best_idx = -1
            best_t = INF
            best_u = best_v = -1
            best_eid = -1
            for i, eid in enumerate(remaining):
                u = eu[eid]
                v = ev[eid]
                t = dcur[u]
                if t < best_t:
                    best_t = t
                    best_u = u
                    best_v = v
                    best_eid = eid
                    best_idx = i
                t = dcur[v]
                if t < best_t:
                    best_t = t
                    best_u = v
                    best_v = u
                    best_eid = eid
                    best_idx = i
            service += 2 * elen[best_eid]
            travel += best_t
            seq.append((best_eid, best_u, best_v))
            current = best_v
            remaining.pop(best_idx)
        travel += dist_mat[current][depot]
        return service + travel, seq

    # Build a single giant tour over all required edges.
    _, giant_seq = route_nearest_neighbor(required_ids)
    m = len(giant_seq)

    starts = [s for _, s, _ in giant_seq]
    ends = [e for _, _, e in giant_seq]
    services = [2 * elen[eid] for eid, _, _ in giant_seq]

    pref_service = [0] * (m + 1)
    for i in range(m):
        pref_service[i + 1] = pref_service[i] + services[i]

    # Prefix sums of deadhead between consecutive tasks of the giant tour.
    p_int = [0] * m
    for k in range(1, m):
        p_int[k] = p_int[k - 1] + dist_mat[ends[k - 1]][starts[k]]

    def seg_cost(i, j):
        if j <= i:
            return 0
        service = pref_service[j] - pref_service[i]
        internal = p_int[j - 1] - p_int[i]
        dead_start = dist_mat[depot][starts[i]]
        dead_end = dist_mat[ends[j - 1]][depot]
        return service + internal + dead_start + dead_end

    # DP partition of the fixed giant-tour order into P contiguous parts.
    INF_DP = 10**20
    f_prev = [INF_DP] * (m + 1)
    f_prev[0] = 0
    parents = [[-1] * (m + 1) for _ in range(P + 1)]

    for p in range(1, P + 1):
        new = [INF_DP] * (m + 1)
        par = [-1] * (m + 1)

        # Allow an empty segment.
        for i in range(m + 1):
            if f_prev[i] < new[i]:
                new[i] = f_prev[i]
                par[i] = i

        # Non-empty last segment.
        for i in range(1, m + 1):
            best_val = new[i]
            best_j = par[i]
            for j in range(0, i):
                prev_val = f_prev[j]
                if prev_val >= best_val:
                    continue
                sc = seg_cost(j, i)
                mx = prev_val if prev_val >= sc else sc
                if mx < best_val:
                    best_val = mx
                    best_j = j
            new[i] = best_val
            par[i] = best_j

        f_prev = new
        parents[p] = par

    segments_rev = []
    i = m
    for p in range(P, 0, -1):
        j = parents[p][i]
        if j == i:
            segments_rev.append([])
        else:
            segments_rev.append([giant_seq[k][0] for k in range(j, i)])
        i = j

    parts = segments_rev[::-1]

    def local_search(parts, time_limit):
        start_ls = time.monotonic()
        P_local = len(parts)
        costs = [0] * P_local
        seqs = [None] * P_local

        for i, part in enumerate(parts):
            if part:
                costs[i], seqs[i] = route_nearest_neighbor(part)
            else:
                costs[i], seqs[i] = 0, []

        while time.monotonic() - start_ls < time_limit:
            bad = max(range(P_local), key=lambda i: costs[i])
            max_cost = costs[bad]
            if max_cost == 0:
                break

            targets = sorted(
                [i for i in range(P_local) if i != bad],
                key=lambda i: costs[i]
            )
            improved = False

            # Try moving one edge out of the worst plow.
            for eid in parts[bad]:
                if time.monotonic() - start_ls >= time_limit:
                    break
                for tgt in targets:
                    if time.monotonic() - start_ls >= time_limit:
                        break

                    new_bad = parts[bad][:]
                    new_bad.remove(eid)
                    new_tgt = parts[tgt] + [eid]

                    if new_bad:
                        c_bad, s_bad = route_nearest_neighbor(new_bad)
                    else:
                        c_bad, s_bad = 0, []
                    if new_tgt:
                        c_tgt, s_tgt = route_nearest_neighbor(new_tgt)
                    else:
                        c_tgt, s_tgt = 0, []

                    new_costs = costs[:]
                    new_costs[bad] = c_bad
                    new_costs[tgt] = c_tgt
                    new_max = max(new_costs)
                    if new_max < max_cost:
                        parts[bad] = new_bad
                        parts[tgt] = new_tgt
                        costs = new_costs
                        seqs[bad] = s_bad
                        seqs[tgt] = s_tgt
                        improved = True
                        break
                if improved:
                    break

            if improved:
                continue

            # Try swapping an edge between the worst plow and another plow.
            for eid_bad in parts[bad]:
                if time.monotonic() - start_ls >= time_limit:
                    break
                for tgt in targets:
                    if time.monotonic() - start_ls >= time_limit:
                        break
                    if not parts[tgt]:
                        continue

                    for eid_tgt in list(parts[tgt]):
                        if time.monotonic() - start_ls >= time_limit:
                            break

                        new_bad = parts[bad][:]
                        new_bad.remove(eid_bad)
                        new_bad.append(eid_tgt)
                        new_tgt = parts[tgt][:]
                        new_tgt.remove(eid_tgt)
                        new_tgt.append(eid_bad)

                        c_bad, s_bad = (
                            route_nearest_neighbor(new_bad) if new_bad else (0, [])
                        )
                        c_tgt, s_tgt = (
                            route_nearest_neighbor(new_tgt) if new_tgt else (0, [])
                        )

                        new_costs = costs[:]
                        new_costs[bad] = c_bad
                        new_costs[tgt] = c_tgt
                        new_max = max(new_costs)
                        if new_max < max_cost:
                            parts[bad] = new_bad
                            parts[tgt] = new_tgt
                            costs = new_costs
                            seqs[bad] = s_bad
                            seqs[tgt] = s_tgt
                            improved = True
                            break
                    if improved:
                        break
                if improved:
                    break

            if not improved:
                break

        return parts, seqs, costs

    elapsed_initial = time.monotonic() - start_time

    if elapsed_initial < 18.0:
        local_limit = max(0.0, 24.0 - elapsed_initial)
        parts, seqs, _ = local_search(parts, local_limit)
    else:
        seqs = []
        for part in parts:
            if part:
                _, s = route_nearest_neighbor(part)
                seqs.append(s)
            else:
                seqs.append([])

    def build_moves(seq):
        current = depot
        chars = []
        for eid, start, end in seq:
            if current != start:
                chars.append(path_moves(current, start))
            chars.append(move_char(start, end).upper())
            current = end
        if current != depot:
            chars.append(path_moves(current, depot))
        return "".join(chars)

    routes = []
    for seq in seqs:
        if not seq:
            routes.append(".")
        else:
            routes.append(build_moves(seq))

    return routes


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)

    try:
        sock = socket.create_connection(("localhost", 7474))
    except Exception:
        sys.exit(1)

    sock.sendall((name + "\n").encode("ascii"))
    f = sock.makefile("r", encoding="ascii")

    while True:
        line = f.readline()
        if not line:
            break
        line = line.strip()
        if line.startswith("ROUND"):
            parts_line = line.split()
            round_num = int(parts_line[1])
            W = int(parts_line[2])
            H = int(parts_line[3])
            P = int(parts_line[4])
            dep_x = int(parts_line[5])
            dep_y = int(parts_line[6])
            S = int(parts_line[7])

            streets = []
            for _ in range(S):
                sline = f.readline().strip()
                sp = sline.split()
                x1 = int(sp[1])
                y1 = int(sp[2])
                x2 = int(sp[3])
                y2 = int(sp[4])
                length = int(sp[5])
                req = int(sp[6])
                streets.append((x1, y1, x2, y2, length, req))

            routes = solve_round(W, H, P, (dep_x, dep_y), streets)
            for k, moves in enumerate(routes):
                sock.sendall(
                    f"ROUTE {round_num} {k} {moves}\n".encode("ascii")
                )
        elif line.startswith("TOURNAMENT_END"):
            break

    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
