# bot author: Gemini 4 Argon (google/gemini-4-argon via OpenRouter)
# bot author: Claude Opus 4.6
import os
import sys
import socket
import time
import math
import random
from heapq import heappush, heappop


def solve_round(round_num, W, H, P, depot_x, depot_y, streets, t_start):
    N = W * H
    depot = depot_y * W + depot_x
    adj = [[] for _ in range(N)]
    g_edges = []
    req_edges = []
    req_deg = [0] * N

    for idx, (x1, y1, x2, y2, length, req) in enumerate(streets):
        u = y1 * W + x1
        v = y2 * W + x2
        if x2 == x1 + 1:
            mv_uv_low, mv_uv_up = 'e', 'E'
            mv_vu_low, mv_vu_up = 'w', 'W'
        elif x1 == x2 + 1:
            mv_uv_low, mv_uv_up = 'w', 'W'
            mv_vu_low, mv_vu_up = 'e', 'E'
        elif y2 == y1 + 1:
            mv_uv_low, mv_uv_up = 'n', 'N'
            mv_vu_low, mv_vu_up = 's', 'S'
        else:
            mv_uv_low, mv_uv_up = 's', 'S'
            mv_vu_low, mv_vu_up = 'n', 'N'

        adj[u].append((v, length, idx, mv_uv_low, mv_uv_up))
        adj[v].append((u, length, idx, mv_vu_low, mv_vu_up))
        g_edges.append((u, v, length, req))
        if req:
            rid = len(req_edges)
            req_edges.append((u, v, length, idx, mv_uv_up, mv_vu_up, (x1 + x2) * 0.5, (y1 + y2) * 0.5))
            req_deg[u] += 1
            req_deg[v] += 1

    M = len(req_edges)
    if M == 0:
        return ["." for _ in range(P)]

    arc_u = [0] * (2 * M)
    arc_v = [0] * (2 * M)
    arc_w2 = [0] * (2 * M)
    arc_move_up = [''] * (2 * M)
    arc_g_idx = [0] * (2 * M)

    for rid, (u, v, length, g_idx, mv_uv_up, mv_vu_up, mx, my) in enumerate(req_edges):
        d0 = 2 * rid
        d1 = d0 + 1
        w2 = 2 * length
        arc_u[d0] = u
        arc_v[d0] = v
        arc_w2[d0] = w2
        arc_move_up[d0] = mv_uv_up
        arc_g_idx[d0] = g_idx

        arc_u[d1] = v
        arc_v[d1] = u
        arc_w2[d1] = w2
        arc_move_up[d1] = mv_vu_up
        arc_g_idx[d1] = g_idx

    # All-Pairs Shortest Paths via Dijkstra
    INF = 10**12
    dist = []
    next_node = []
    next_move = []
    next_g_edge = []

    for s in range(N):
        d = [INF] * N
        nn = [-1] * N
        nm = [''] * N
        ne = [-1] * N
        d[s] = 0
        hq = [(0, s)]
        while hq:
            du, u = heappop(hq)
            if du > d[u]:
                continue
            for v, w, eid, mv_low, mv_up in adj[u]:
                nd = du + w
                if nd < d[v]:
                    d[v] = nd
                    # From v stepping toward s uses the reverse move of u -> v
                    nn[v] = u
                    ne[v] = eid
                    if mv_low == 'e':
                        nm[v] = 'w'
                    elif mv_low == 'w':
                        nm[v] = 'e'
                    elif mv_low == 'n':
                        nm[v] = 's'
                    else:
                        nm[v] = 'n'
                    heappush(hq, (nd, v))
        dist.append(d)
        next_node.append(nn)
        next_move.append(nm)
        next_g_edge.append(ne)

    dist_depot = dist[depot]

    def route_cost(route):
        if not route:
            return 0
        d0 = route[0]
        c = dist_depot[arc_u[d0]] + arc_w2[d0]
        prev_v = arc_v[d0]
        for i in range(1, len(route)):
            d = route[i]
            c += dist[prev_v][arc_u[d]] + arc_w2[d]
            prev_v = arc_v[d]
        c += dist[prev_v][depot]
        return c

    def optimize_orientations(route):
        m = len(route)
        if m == 0:
            return route, 0
        d0 = route[0] & ~1
        d1 = d0 | 1
        c0 = dist_depot[arc_u[d0]] + arc_w2[d0]
        c1 = dist_depot[arc_u[d1]] + arc_w2[d1]
        v0 = arc_v[d0]
        v1 = arc_v[d1]
        back0 = [0] * m
        back1 = [0] * m
        for i in range(1, m):
            d0 = route[i] & ~1
            u0 = arc_u[d0]
            u1 = arc_v[d0]
            w2 = arc_w2[d0]
            dv0 = dist[v0]
            dv1 = dist[v1]

            a0 = c0 + dv0[u0]
            b0 = c1 + dv1[u0]
            if a0 <= b0:
                nc0 = a0 + w2
                back0[i] = 0
            else:
                nc0 = b0 + w2
                back0[i] = 1

            a1 = c0 + dv0[u1]
            b1 = c1 + dv1[u1]
            if a1 <= b1:
                nc1 = a1 + w2
                back1[i] = 0
            else:
                nc1 = b1 + w2
                back1[i] = 1

            c0, c1 = nc0, nc1
            v0, v1 = u1, u0

        tot0 = c0 + dist_depot[v0]
        tot1 = c1 + dist_depot[v1]
        if tot0 <= tot1:
            best_c = tot0
            curr = 0
        else:
            best_c = tot1
            curr = 1
        res = [0] * m
        for i in range(m - 1, -1, -1):
            base = route[i] & ~1
            res[i] = base | curr
            curr = back1[i] if curr else back0[i]
        return res, best_c

    def polish_single_route(route, max_passes=6):
        m = len(route)
        if m <= 1:
            return optimize_orientations(route)
        route, best_c = optimize_orientations(route)

        for _pass in range(max_passes):
            improved = False
            # 2-opt pass with exact zero-gap pruning
            u_prev = [depot] + [arc_v[d] for d in route]
            v_next = [arc_u[d] for d in route] + [depot]
            gaps = [dist[u_prev[idx]][v_next[idx]] for idx in range(m + 1)]
            nz_gaps = [idx for idx in range(m + 1) if gaps[idx] > 0]

            two_opt_hit = False
            for i in range(m):
                gi = gaps[i]
                up = u_prev[i]
                ui = v_next[i]
                d_up = dist[up]
                d_ui = dist[ui]
                candidates = range(i + 1, m + 1) if gi > 0 else nz_gaps
                for j in candidates:
                    if j <= i:
                        continue
                    before = gi + gaps[j]
                    v_jm1 = u_prev[j]
                    if d_up[v_jm1] < before:
                        vn = v_next[j]
                        if d_up[v_jm1] + d_ui[vn] < before:
                            route[i:j] = [d ^ 1 for d in reversed(route[i:j])]
                            two_opt_hit = True
                            improved = True
                            break
                if two_opt_hit:
                    break

            if two_opt_hit:
                route, best_c = optimize_orientations(route)
                u_prev = [depot] + [arc_v[d] for d in route]
                v_next = [arc_u[d] for d in route] + [depot]
                gaps = [dist[u_prev[idx]][v_next[idx]] for idx in range(m + 1)]
                nz_gaps = [idx for idx in range(m + 1) if gaps[idx] > 0]

            # Or-opt pass for block lengths 1, 2, 3
            or_opt_hit = False
            for blk_len in (1, 2, 3):
                if m <= blk_len:
                    continue
                for i in range(m - blk_len + 1):
                    j = i + blk_len
                    up = u_prev[i]
                    vn = v_next[j]
                    first_u = v_next[i]
                    last_v = u_prev[j]
                    rem_gain = gaps[i] + gaps[j] - dist[up][vn]
                    d_first = dist[first_u]
                    d_last = dist[last_v]
                    best_delta = 0
                    best_p = -1
                    best_rev = False

                    p_list = range(m + 1) if rem_gain > 0 else nz_gaps
                    for p in p_list:
                        if i <= p <= j:
                            continue
                        limit = rem_gain + gaps[p]
                        if limit <= 0:
                            continue
                        xp = u_prev[p]
                        yp = v_next[p]
                        c_fwd = d_first[xp] + d_last[yp]
                        c_rev = d_last[xp] + d_first[yp]
                        if c_fwd <= c_rev:
                            if c_fwd - limit < best_delta:
                                best_delta = c_fwd - limit
                                best_p = p
                                best_rev = False
                        else:
                            if c_rev - limit < best_delta:
                                best_delta = c_rev - limit
                                best_p = p
                                best_rev = True

                    if best_p != -1:
                        blk = route[i:j]
                        if best_rev:
                            blk = [d ^ 1 for d in reversed(blk)]
                        if best_p < i:
                            route = route[:best_p] + blk + route[best_p:i] + route[j:]
                        else:
                            route = route[:i] + route[j:best_p] + blk + route[best_p:]
                        or_opt_hit = True
                        improved = True
                        break
                if or_opt_hit:
                    break

            if not improved:
                break
            route, best_c = optimize_orientations(route)

        return route, best_c

    def solve_mwpm(odd_verts):
        k = len(odd_verts)
        if k == 0:
            return []
        if k == 2:
            return [(odd_verts[0], odd_verts[1])]
        if k <= 12:
            # Exact recursive memoized bitmask DP
            memo = {}
            full_mask = (1 << k) - 1
            sub_dist = [[dist[odd_verts[a]][odd_verts[b]] for b in range(k)] for a in range(k)]

            def dp(mask):
                if mask == 0:
                    return 0
                if mask in memo:
                    return memo[mask]
                lowbit = mask & -mask
                i = lowbit.bit_length() - 1
                rem = mask ^ lowbit
                di = sub_dist[i]
                best = INF
                m_iter = rem
                while m_iter:
                    lb = m_iter & -m_iter
                    j = lb.bit_length() - 1
                    m_iter ^= lb
                    val = di[j] + dp(rem ^ lb)
                    if val < best:
                        best = val
                memo[mask] = best
                return best

            dp(full_mask)
            pairs = []
            mask = full_mask
            while mask:
                lowbit = mask & -mask
                i = lowbit.bit_length() - 1
                rem = mask ^ lowbit
                di = sub_dist[i]
                target = memo[mask]
                m_iter = rem
                while m_iter:
                    lb = m_iter & -m_iter
                    j = lb.bit_length() - 1
                    m_iter ^= lb
                    if di[j] + memo.get(rem ^ lb, 0) == target:
                        pairs.append((odd_verts[i], odd_verts[j]))
                        mask = rem ^ lb
                        break
            return pairs

        # Heuristic MWPM: multi-start greedy + 2-opt & 3-opt pair swaps
        all_cand = []
        for a in range(k):
            ua = odd_verts[a]
            da = dist[ua]
            for b in range(a + 1, k):
                all_cand.append((da[odd_verts[b]], a, b))
        all_cand.sort()

        used = [False] * k
        pairs_idx = []
        for w, a, b in all_cand:
            if not used[a] and not used[b]:
                used[a] = True
                used[b] = True
                pairs_idx.append([a, b])
                if len(pairs_idx) * 2 == k:
                    break

        num_p = len(pairs_idx)
        improved = True
        while improved:
            improved = False
            for i in range(num_p):
                a, b = pairs_idx[i]
                ua, ub = odd_verts[a], odd_verts[b]
                da, db = dist[ua], dist[ub]
                cur_ab = da[ub]
                for j in range(i + 1, num_p):
                    c, d = pairs_idx[j]
                    uc, ud = odd_verts[c], odd_verts[d]
                    cur_cost = cur_ab + dist[uc][ud]
                    alt1 = da[uc] + db[ud]
                    alt2 = da[ud] + db[uc]
                    if alt1 < cur_cost or alt2 < cur_cost:
                        if alt1 <= alt2:
                            pairs_idx[i][1] = c
                            pairs_idx[j][0] = b
                        else:
                            pairs_idx[i][1] = d
                            pairs_idx[j][0] = b
                            pairs_idx[j][1] = c
                        a, b = pairs_idx[i]
                        ua, ub = odd_verts[a], odd_verts[b]
                        da, db = dist[ua], dist[ub]
                        cur_ab = da[ub]
                        improved = True

        return [(odd_verts[a], odd_verts[b]) for a, b in pairs_idx]

    def build_eulerian_route(edge_ids):
        if not edge_ids:
            return [], 0
        # 1. Identify connected components of edge_ids + {depot}
        verts_set = {depot}
        local_adj = {depot: []}
        for rid in edge_ids:
            u = arc_u[2 * rid]
            v = arc_v[2 * rid]
            verts_set.add(u)
            verts_set.add(v)
            if u not in local_adj:
                local_adj[u] = []
            if v not in local_adj:
                local_adj[v] = []
            local_adj[u].append(v)
            local_adj[v].append(u)

        comp_id = {}
        comps = []
        for v in verts_set:
            if v not in comp_id:
                cid = len(comps)
                comp_nodes = [v]
                comp_id[v] = cid
                q = [v]
                while q:
                    curr = q.pop()
                    for nxt in local_adj[curr]:
                        if nxt not in comp_id:
                            comp_id[nxt] = cid
                            comp_nodes.append(nxt)
                            q.append(nxt)
                comps.append(comp_nodes)

        mst_connections = []
        C = len(comps)
        if C > 1:
            # Prim's algorithm to connect the C components
            in_mst = [False] * C
            in_mst[0] = True
            best_d = [INF] * C
            best_pair = [(0, 0)] * C
            for c in range(1, C):
                bd = INF
                bp = (0, 0)
                for u in comps[0]:
                    du = dist[u]
                    for v in comps[c]:
                        if du[v] < bd:
                            bd = du[v]
                            bp = (u, v)
                best_d[c] = bd
                best_pair[c] = bp

            for _ in range(C - 1):
                 sel = -1
                 sel_d = INF
                 for c in range(C):
                     if not in_mst[c] and best_d[c] < sel_d:
                         sel_d = best_d[c]
                         sel = c
                 in_mst[sel] = True
                 mst_connections.append(best_pair[sel])
                 for c in range(C):
                     if not in_mst[c]:
                         bd = best_d[c]
                         bp = best_pair[c]
                         for u in comps[sel]:
                             du = dist[u]
                             for v in comps[c]:
                                 if du[v] < bd:
                                     bd = du[v]
                                     bp = (u, v)
                         best_d[c] = bd
                         best_pair[c] = bp

        deg = [0] * N
        for rid in edge_ids:
            deg[arc_u[2 * rid]] += 1
            deg[arc_v[2 * rid]] += 1
        for u, v in mst_connections:
            deg[u] += 1
            deg[v] += 1

        odd_verts = [v for v in range(N) if deg[v] & 1]
        matched_pairs = solve_mwpm(odd_verts)

        # Build Eulerian multigraph
        mult_adj = [[] for _ in range(N)]
        mult_edges = []

        for rid in edge_ids:
            u = arc_u[2 * rid]
            v = arc_v[2 * rid]
            meid = len(mult_edges)
            mult_edges.append((u, v, rid))
            mult_adj[u].append((v, meid))
            mult_adj[v].append((u, meid))

        for u, v in mst_connections + matched_pairs:
            curr = u
            nn_v = next_node[v]
            while curr != v:
                nxt = nn_v[curr]
                meid = len(mult_edges)
                mult_edges.append((curr, nxt, -1))
                mult_adj[curr].append((nxt, meid))
                mult_adj[nxt].append((curr, meid))
                curr = nxt

        # Hierholzer's algorithm from depot
        used_me = [False] * len(mult_edges)
        adj_ptr = [0] * N
        node_stack = [depot]
        edge_stack = []
        tour_rids = []

        while node_stack:
            u = node_stack[-1]
            adj_u = mult_adj[u]
            p = adj_ptr[u]
            while p < len(adj_u) and used_me[adj_u[p][1]]:
                p += 1
            adj_ptr[u] = p
            if p < len(adj_u):
                v, meid = adj_u[p]
                adj_ptr[u] = p + 1
                used_me[meid] = True
                node_stack.append(v)
                edge_stack.append((u, v, mult_edges[meid][2]))
            else:
                node_stack.pop()
                if edge_stack:
                    eu, ev, rid = edge_stack.pop()
                    if rid != -1:
                        if eu == arc_u[2 * rid]:
                            tour_rids.append(2 * rid)
                        else:
                            tour_rids.append(2 * rid + 1)

        tour_rids.reverse()
        if len(tour_rids) < len(edge_ids):
            seen = {d >> 1 for d in tour_rids}
            for rid in edge_ids:
                if rid not in seen:
                    tour_rids.append(2 * rid)

        return polish_single_route(tour_rids)

    # Exact O(P * M) Two-Pointer Ulusoy Tour Splitting DP for Min-Max Makespan
    def ulusoy_split_dp(tour, num_plows):
        m = len(tour)
        if m == 0:
            return [[] for _ in range(num_plows)], [0] * num_plows
        if num_plows == 1:
            return [list(tour)], [route_cost(tour)]

        pref = [0] * (m + 1)
        A = [0] * m
        B = [0] * (m + 1)

        d0 = tour[0]
        pref[1] = dist_depot[arc_u[d0]] + arc_w2[d0]
        A[0] = 0
        B[1] = pref[1] + dist_depot[arc_v[d0]]

        for i in range(1, m):
            d_prev = tour[i - 1]
            d_curr = tour[i]
            step = dist[arc_v[d_prev]][arc_u[d_curr]]
            pref[i + 1] = pref[i] + step + arc_w2[d_curr]
            A[i] = dist_depot[arc_u[d_curr]] - pref[i] - step
            B[i + 1] = pref[i + 1] + dist_depot[arc_v[d_curr]]

        dp_prev = [0] + [B[r] for r in range(1, m + 1)]
        parent = [[0] * (m + 1) for _ in range(num_plows + 1)]

        for k in range(2, num_plows + 1):
            dp_curr = [0] * (m + 1)
            par_k = parent[k]
            opt_l = 0
            for r in range(1, m + 1):
                br = B[r]
                # Empty segment option (l = r)
                best_val = dp_prev[r]
                best_l = r

                while opt_l + 1 < r and dp_prev[opt_l + 1] <= A[opt_l + 1] + br:
                    opt_l += 1

                # Candidate 1: opt_l
                c1 = A[opt_l] + br
                v1 = dp_prev[opt_l] if dp_prev[opt_l] >= c1 else c1
                if v1 < best_val:
                    best_val = v1
                    best_l = opt_l

                # Candidate 2: opt_l + 1
                if opt_l + 1 < r:
                    l2 = opt_l + 1
                    c2 = A[l2] + br
                    v2 = dp_prev[l2] if dp_prev[l2] >= c2 else c2
                    if v2 < best_val:
                        best_val = v2
                        best_l = l2

                dp_curr[r] = best_val
                par_k[r] = best_l
            dp_prev = dp_curr

        routes = []
        costs = []
        curr_r = m
        for k in range(num_plows, 1, -1):
            l = parent[k][curr_r]
            seg = tour[l:curr_r]
            routes.append(seg)
            costs.append(0 if l == curr_r else A[l] + B[curr_r])
            curr_r = l
        seg0 = tour[0:curr_r]
        routes.append(seg0)
        costs.append(0 if curr_r == 0 else B[curr_r])
        routes.reverse()
        costs.reverse()
        return routes, costs

    def build_route_cache(route, c):
        m = len(route)
        u_prev = [depot] + [arc_v[d] for d in route]
        v_next = [arc_u[d] for d in route] + [depot]
        gaps = [dist[u_prev[i]][v_next[i]] for i in range(m + 1)]
        pref = [0] * (m + 1)
        base_int = [0] * m
        suff = [0] * (m + 1)
        if m > 0:
            pref[1] = gaps[0] + arc_w2[route[0]]
            base_int[0] = gaps[0]
            for i in range(1, m):
                pref[i + 1] = pref[i] + gaps[i] + arc_w2[route[i]]
                base_int[i] = pref[i] + gaps[i]
            for i in range(m):
                suff[i] = c - base_int[i]
        nz_gaps = [i for i in range(m + 1) if gaps[i] > 0]
        max_gap = max(gaps) if gaps else 0
        return u_prev, v_next, gaps, pref, base_int, suff, nz_gaps, max_gap

    def multi_plow_vnd(routes, costs, time_limit):
        if P <= 1:
            return routes, costs

        for k in range(P):
            routes[k], costs[k] = polish_single_route(routes[k])

        caches = [build_route_cache(routes[k], costs[k]) for k in range(P)]

        while time.monotonic() < time_limit:
            max_c = max(costs)
            max_count = costs.count(max_c)
            improved = False

            # Order pairs (k1, k2) with costs[k1] >= costs[k2], prioritizing bottleneck k1
            pairs = []
            for k1 in range(P):
                for k2 in range(P):
                    if k1 != k2 and costs[k1] > costs[k2]:
                        is_bot = 1 if costs[k1] == max_c else 0
                        pairs.append((is_bot, costs[k1] - costs[k2], k1, k2))
            pairs.sort(reverse=True)

            # 1. Inter-plow Block Relocate (lengths 1..6)
            for _, _, k1, k2 in pairs:
                r1 = routes[k1]
                m1 = len(r1)
                if m1 == 0:
                    continue
                r2 = routes[k2]
                m2 = len(r2)
                c1 = costs[k1]
                c2 = costs[k2]
                u_prev1, v_next1, gaps1, pref1, base_int1, suff1, nz1, max_g1 = caches[k1]
                u_prev2, v_next2, gaps2, pref2, base_int2, suff2, nz2, max_g2 = caches[k2]
                is_unique_bot = (c1 == max_c and max_count == 1)
                orig_sq = c1 * c1 + c2 * c2

                best_move = None
                best_key = (max(c1, c2), orig_sq)

                max_L = min(6, m1)
                for blk_len in range(1, max_L + 1):
                    for i in range(m1 - blk_len + 1):
                        j = i + blk_len
                        blk_cost = pref1[j] - base_int1[i]
                        up1 = u_prev1[i]
                        vn1 = v_next1[j]
                        c1_new = pref1[i] + dist[up1][vn1] + suff1[j]

                        if is_unique_bot:
                            max_c2 = c1 - 1
                        else:
                            sq_rem = orig_sq - c1_new * c1_new - 1
                            if sq_rem < 0:
                                continue
                            max_c2 = min(c1, math.isqrt(sq_rem))

                        base_lim = max_c2 - c2 - blk_cost
                        if base_lim + max_g2 < 0:
                            continue

                        in_u = v_next1[i]
                        out_v = u_prev1[j]
                        d_in = dist[in_u]
                        d_out = dist[out_v]

                        p_list = range(m2 + 1) if base_lim >= 0 else nz2
                        for p in p_list:
                            lim = base_lim + gaps2[p]
                            if lim < 0:
                                continue
                            xp = u_prev2[p]
                            yp = v_next2[p]
                            cf = d_in[xp] + d_out[yp]
                            cr = d_out[xp] + d_in[yp]
                            if cf <= cr:
                                if cf <= lim:
                                    c2_new = c2 + blk_cost + cf - gaps2[p]
                                    n_max = c1_new if c1_new >= c2_new else c2_new
                                    if not is_unique_bot:
                                        n_max = max_c
                                    key = (n_max, c1_new * c1_new + c2_new * c2_new)
                                    if key < best_key:
                                        best_key = key
                                        best_move = (i, j, p, False)
                            else:
                                if cr <= lim:
                                    c2_new = c2 + blk_cost + cr - gaps2[p]
                                    n_max = c1_new if c1_new >= c2_new else c2_new
                                    if not is_unique_bot:
                                        n_max = max_c
                                    key = (n_max, c1_new * c1_new + c2_new * c2_new)
                                    if key < best_key:
                                        best_key = key
                                        best_move = (i, j, p, True)

                if best_move is not None:
                    i, j, p, rev = best_move
                    blk = r1[i:j]
                    if rev:
                        blk = [d ^ 1 for d in reversed(blk)]
                    routes[k1] = r1[:i] + r1[j:]
                    routes[k2] = r2[:p] + blk + r2[p:]
                    routes[k1], costs[k1] = polish_single_route(routes[k1], max_passes=3)
                    routes[k2], costs[k2] = polish_single_route(routes[k2], max_passes=3)
                    caches[k1] = build_route_cache(routes[k1], costs[k1])
                    caches[k2] = build_route_cache(routes[k2], costs[k2])
                    improved = True
                    break

            if improved:
                continue

            # 2. Inter-plow 2-opt* (Standard and Inverted tail/prefix exchange)
            for _, _, k1, k2 in pairs:
                r1 = routes[k1]
                r2 = routes[k2]
                m1 = len(r1)
                m2 = len(r2)
                if m1 == 0:
                    continue
                c1 = costs[k1]
                c2 = costs[k2]
                u_prev1, v_next1, gaps1, pref1, base_int1, suff1, nz1, max_g1 = caches[k1]
                u_prev2, v_next2, gaps2, pref2, base_int2, suff2, nz2, max_g2 = caches[k2]
                is_unique_bot = (c1 == max_c and max_count == 1)
                orig_sq = c1 * c1 + c2 * c2
                best_key = (max(c1, c2), orig_sq)
                best_swap = None

                for i1 in range(m1 + 1):
                    p1 = pref1[i1]
                    if p1 >= c1:
                        continue
                    s1 = suff1[i1]
                    u1 = u_prev1[i1]
                    v1 = v_next1[i1]
                    du1 = dist[u1]
                    dv1 = dist[v1]

                    for i2 in range(m2 + 1):
                        if (i1 == 0 and i2 == 0) or (i1 == m1 and i2 == m2):
                            continue
                        p2 = pref2[i2]
                        s2 = suff2[i2]
                        u2 = u_prev2[i2]
                        v2 = v_next2[i2]

                        # Standard 2-opt*: Prefix1 + Suffix2, Prefix2 + Suffix1
                        if p1 + s2 < c1 and p2 + s1 < c1:
                            c1_a = p1 + du1[v2] + s2
                            if c1_a <= c1:
                                c2_a = p2 + dist[u2][v1] + s1
                                if c2_a <= c1:
                                    n_max = c1_a if c1_a >= c2_a else c2_a
                                    if not is_unique_bot and n_max < max_c:
                                        n_max = max_c
                                    if n_max < max_c or (n_max == max_c and c1_a * c1_a + c2_a * c2_a < orig_sq):
                                        key = (n_max, c1_a * c1_a + c2_a * c2_a)
                                        if key < best_key:
                                            best_key = key
                                            best_swap = (0, i1, i2)

                        # Inverted 2-opt*: Prefix1 + RevPrefix2, RevSuffix2 + Suffix1
                        if p1 + p2 < c1 and s2 + s1 < c1:
                            c1_b = p1 + du1[u2] + p2
                            if c1_b <= c1:
                                c2_b = s2 + dv1[v2] + s1
                                if c2_b <= c1:
                                    n_max = c1_b if c1_b >= c2_b else c2_b
                                    if not is_unique_bot and n_max < max_c:
                                        n_max = max_c
                                    if n_max < max_c or (n_max == max_c and c1_b * c1_b + c2_b * c2_b < orig_sq):
                                        key = (n_max, c1_b * c1_b + c2_b * c2_b)
                                        if key < best_key:
                                            best_key = key
                                            best_swap = (1, i1, i2)

                if best_swap is not None:
                    mode, i1, i2 = best_swap
                    if mode == 0:
                        nr1 = r1[:i1] + r2[i2:]
                        nr2 = r2[:i2] + r1[i1:]
                    else:
                        nr1 = r1[:i1] + [d ^ 1 for d in reversed(r2[:i2])]
                        nr2 = [d ^ 1 for d in reversed(r2[i2:])] + r1[i1:]
                    routes[k1], costs[k1] = polish_single_route(nr1, max_passes=3)
                    routes[k2], costs[k2] = polish_single_route(nr2, max_passes=3)
                    caches[k1] = build_route_cache(routes[k1], costs[k1])
                    caches[k2] = build_route_cache(routes[k2], costs[k2])
                    improved = True
                    break

            if improved:
                continue

            # 3. Inter-plow Block Swap (Cross-Exchange for lengths 1..3)
            for _, _, k1, k2 in pairs:
                r1 = routes[k1]
                r2 = routes[k2]
                m1 = len(r1)
                m2 = len(r2)
                if m1 == 0 or m2 == 0:
                    continue
                c1 = costs[k1]
                c2 = costs[k2]
                u_prev1, v_next1, gaps1, pref1, base_int1, suff1, nz1, max_g1 = caches[k1]
                u_prev2, v_next2, gaps2, pref2, base_int2, suff2, nz2, max_g2 = caches[k2]
                is_unique_bot = (c1 == max_c and max_count == 1)
                orig_sq = c1 * c1 + c2 * c2
                best_key = (max(c1, c2), orig_sq)
                best_xchg = None

                # Precollect blocks of r2 of length 1..3
                blks2 = []
                for l2 in range(1, min(3, m2) + 1):
                    for i2 in range(m2 - l2 + 1):
                        j2 = i2 + l2
                        bc2 = pref2[j2] - base_int2[i2]
                        base2 = pref2[i2] + suff2[j2]
                        blks2.append((i2, j2, bc2, base2, u_prev2[i2], v_next2[j2], v_next2[i2], u_prev2[j2]))

                for l1 in range(1, min(3, m1) + 1):
                    for i1 in range(m1 - l1 + 1):
                        j1 = i1 + l1
                        bc1 = pref1[j1] - base_int1[i1]
                        base1 = pref1[i1] + suff1[j1]
                        up1 = u_prev1[i1]
                        vn1 = v_next1[j1]
                        in1 = v_next1[i1]
                        out1 = u_prev1[j1]
                        d_up1 = dist[up1]
                        d_vn1 = dist[vn1]
                        d_in1 = dist[in1]
                        d_out1 = dist[out1]

                        for i2, j2, bc2, base2, up2, vn2, in2, out2 in blks2:
                            if base1 + bc2 >= c1 or base2 + bc1 >= c1:
                                continue
                            con1_fwd = d_up1[in2] + d_vn1[out2]
                            con1_rev = d_up1[out2] + d_vn1[in2]
                            if con1_fwd <= con1_rev:
                                c1_new = base1 + bc2 + con1_fwd
                                rev2 = False
                            else:
                                c1_new = base1 + bc2 + con1_rev
                                rev2 = True
                            if c1_new > c1:
                                continue

                            con2_fwd = dist[up2][in1] + dist[vn2][out1]
                            con2_rev = dist[up2][out1] + dist[vn2][in1]
                            if con2_fwd <= con2_rev:
                                c2_new = base2 + bc1 + con2_fwd
                                rev1 = False
                            else:
                                c2_new = base2 + bc1 + con2_rev
                                rev1 = True
                            if c2_new > c1:
                                continue

                            n_max = c1_new if c1_new >= c2_new else c2_new
                            if not is_unique_bot and n_max < max_c:
                                n_max = max_c
                            if n_max < max_c or (n_max == max_c and c1_new * c1_new + c2_new * c2_new < orig_sq):
                                key = (n_max, c1_new * c1_new + c2_new * c2_new)
                                if key < best_key:
                                    best_key = key
                                    best_xchg = (i1, j1, i2, j2, rev1, rev2)

                if best_xchg is not None:
                    i1, j1, i2, j2, rev1, rev2 = best_xchg
                    b1 = r1[i1:j1]
                    b2 = r2[i2:j2]
                    if rev1:
                        b1 = [d ^ 1 for d in reversed(b1)]
                    if rev2:
                        b2 = [d ^ 1 for d in reversed(b2)]
                    routes[k1] = r1[:i1] + b2 + r1[j1:]
                    routes[k2] = r2[:i2] + b1 + r2[j2:]
                    routes[k1], costs[k1] = polish_single_route(routes[k1], max_passes=3)
                    routes[k2], costs[k2] = polish_single_route(routes[k2], max_passes=3)
                    caches[k1] = build_route_cache(routes[k1], costs[k1])
                    caches[k2] = build_route_cache(routes[k2], costs[k2])
                    improved = True
                    break

            if not improved:
                break

        # Final Eulerian check on bottleneck plows
        max_c = max(costs)
        for k in range(P):
            if costs[k] == max_c and len(routes[k]) > 2:
                e_ids = [d >> 1 for d in routes[k]]
                er, ec = build_eulerian_route(e_ids)
                if ec < costs[k]:
                    routes[k] = er
                    costs[k] = ec

        return routes, costs

    # Compute lower bound LB
    lb_single = 0
    total_req_w = 0
    for u, v, length, _, _, _, _, _ in req_edges:
        total_req_w += length
        c_uv = dist_depot[u] + 2 * length + dist_depot[v]
        if c_uv > lb_single:
            lb_single = c_uv

    odd_all = [u for u in range(N) if req_deg[u] & 1]
    if len(odd_all) <= 12:
        pairs_all = solve_mwpm(odd_all)
        mwpm_lb = sum(dist[u][v] for u, v in pairs_all)
    else:
        mwpm_lb = 0
        for u in odd_all:
            mwpm_lb += min(w for _, w, _, _, _ in adj[u])
        mwpm_lb //= 2
    lb_avg = (2 * total_req_w + mwpm_lb + P - 1) // P
    LB = max(lb_single, lb_avg)

    # Time budget scaling based on problem complexity
    if M <= 25:
        max_budget = 1.2
        patience = 0.35
    elif M <= 60:
        max_budget = 3.5
        patience = 0.8
    elif M <= 140:
        max_budget = 8.5
        patience = 1.8
    elif M <= 300:
        max_budget = 15.0
        patience = 3.2
    else:
        max_budget = 22.0
        patience = 4.5

    t_deadline = t_start + max_budget

    # --- INITIAL SOLUTION CONSTRUCTIONS ---
    candidates = []

    # Construction 1: Giant Eulerian Tour + Multi-Rotation Ulusoy Split
    giant_tour, _ = build_eulerian_route(list(range(M)))
    num_rot = min(M, 16)
    step_rot = max(1, M // num_rot)
    split_candidates = []
    for base_t in (giant_tour, [d ^ 1 for d in reversed(giant_tour)]):
        for r_idx in range(0, M, step_rot):
            rot_t = base_t[r_idx:] + base_t[:r_idx]
            s_routes, s_costs = ulusoy_split_dp(rot_t, P)
            split_candidates.append((max(s_costs), sum(c * c for c in s_costs), s_routes, s_costs))

    split_candidates.sort(key=lambda x: (x[0], x[1]))
    for _, _, s_routes, _ in split_candidates[:3]:
        p_routes = []
        p_costs = []
        for k in range(P):
            e_ids = [d >> 1 for d in s_routes[k]]
            r_k, c_k = build_eulerian_route(e_ids)
            r_k2, c_k2 = polish_single_route( list(s_routes[k]) )
            if c_k <= c_k2:
                p_routes.append(r_k)
                p_costs.append(c_k)
            else:
                p_routes.append(r_k2)
                p_costs.append(c_k2)
        candidates.append((p_routes, p_costs))

    # Construction 2: Balanced Connected Region Growing
    if P >= 2 and M >= P and time.monotonic() < t_deadline - 0.5:
        edge_d_depot = [min(dist_depot[u], dist_depot[v]) for u, v, _, _, _, _, _, _ in req_edges]
        # Pick P mutually distant seeds starting with the edge furthest from depot
        seeds = [max(range(M), key=lambda i: edge_d_depot[i])]
        while len(seeds) < P:
            best_e = -1
            best_min_d = -1
            for e in range(M):
                if e in seeds:
                    continue
                u_e = arc_u[2 * e]
                d_min = min(dist[u_e][arc_u[2 * s]] for s in seeds)
                if d_min > best_min_d:
                    best_min_d = d_min
                    best_e = e
            seeds.append(best_e)

        clusters = [[s] for s in seeds]
        assigned = [False] * M
        est_costs = [0] * P
        cluster_verts = [set() for _ in range(P)]
        for k, s in enumerate(seeds):
            assigned[s] = True
            u_s, v_s = arc_u[2 * s], arc_v[2 * s]
            cluster_verts[k].add(u_s)
            cluster_verts[k].add(v_s)
            est_costs[k] = dist_depot[u_s] + arc_w2[2 * s] + dist_depot[v_s]

        unassigned_count = M - P
        while unassigned_count > 0:
            k = min(range(P), key=lambda idx: est_costs[idx])
            cv = cluster_verts[k]
            best_e = -1
            best_score = INF
            for e in range(M):
                if assigned[e]:
                    continue
                u_e = arc_u[2 * e]
                v_e = arc_v[2 * e]
                if u_e in cv or v_e in cv:
                    conn_d = 0
                else:
                    conn_d = min(min(dist[u_e][w], dist[v_e][w]) for w in cv)
                score = conn_d * 4 + arc_w2[2 * e]
                if score < best_score:
                    best_score = score
                    best_e = e
            assigned[best_e] = True
            unassigned_count -= 1
            clusters[k].append(best_e)
            u_e, v_e = arc_u[2 * best_e], arc_v[2 * best_e]
            conn_d = 0 if (u_e in cv or v_e in cv) else min(min(dist[u_e][w], dist[v_e][w]) for w in cv)
            cv.add(u_e)
            cv.add(v_e)
            est_costs[k] += arc_w2[2 * best_e] + 2 * conn_d

        rg_routes = []
        rg_costs = []
        for k in range(P):
            rk, ck = build_eulerian_route(clusters[k])
            rg_routes.append(rk)
            rg_costs.append(ck)
        candidates.append((rg_routes, rg_costs))

    # Construction 3: Angular Sweep from Depot + Load-Balanced Split
    if P >= 2 and M >= P and time.monotonic() < t_deadline - 0.5:
        angles = []
        for rid, (_, _, _, _, _, _, mx, my) in enumerate(req_edges):
            ang = math.atan2(my - depot_y, mx - depot_x)
            angles.append((ang, rid))
        angles.sort()
        ang_order = [rid for _, rid in angles]
        for shift in (0, M // 3, (2 * M) // 3):
            rot_ang = ang_order[shift:] + ang_order[:shift]
            target_w = (2 * total_req_w) / P
            a_routes = []
            a_costs = []
            cur_idx = 0
            for k in range(P):
                if k == P - 1:
                    sub = rot_ang[cur_idx:]
                else:
                    sub = []
                    acc = 0
                    while cur_idx < M - (P - 1 - k) and (not sub or acc + arc_w2[2 * rot_ang[cur_idx]] <= target_w * 1.1):
                        e_id = rot_ang[cur_idx]
                        sub.append(e_id)
                        acc += arc_w2[2 * e_id]
                        cur_idx += 1
                rk, ck = build_eulerian_route(sub)
                a_routes.append(rk)
                a_costs.append(ck)
            candidates.append((a_routes, a_costs))

    # Polish initial candidates with Multi-Plow VND
    best_routes = None
    best_costs = None
    best_key = (INF, INF)
    elites = []

    candidates.sort(key=lambda item: (max(item[1]), sum(c * c for c in item[1])))
    for cand_routes, cand_costs in candidates[:3]:
        r_copy = [list(r) for r in cand_routes]
        c_copy = list(cand_costs)
        r_copy, c_copy = multi_plow_vnd(r_copy, c_copy, min(t_deadline, time.monotonic() + 1.5))
        key = (max(c_copy), sum(c * c for c in c_copy))
        elites.append((key, [list(r) for r in r_copy], list(c_copy)))
        if key < best_key:
            best_key = key
            best_routes = [list(r) for r in r_copy]
            best_costs = list(c_copy)
        if best_key[0] <= LB or time.monotonic() >= t_deadline:
            break

    elites.sort(key=lambda x: x[0])
    elites = elites[:4]

    rng = random.Random(round_num * 1337 + W * 31 + H * 17 + P)
    last_imp_time = time.monotonic()
    iter_num = 0

    # --- MAIN ITERATED LOCAL SEARCH (2-Plow Re-Split + LNS Ruin-and-Recreate) ---
    while best_key[0] > LB:
        now = time.monotonic()
        if now >= t_deadline or (now - last_imp_time) >= patience:
            break

        iter_num += 1
        # Start from best solution 75% of the time, or another elite 25% of the time
        if len(elites) > 1 and rng.random() < 0.25:
            _, cur_routes, cur_costs = elites[rng.randrange(len(elites))]
            cur_routes = [list(r) for r in cur_routes]
            cur_costs = list(cur_costs)
        else:
            cur_routes = [list(r) for r in best_routes]
            cur_costs = list(best_costs)

        if P >= 2 and iter_num % 3 == 1:
            # Focused 2-Plow Merge & Optimal Re-Split between bottleneck and another plow
            k1 = max(range(P), key=lambda k: cur_costs[k])
            other_plows = [k for k in range(P) if k != k1]
            k2 = other_plows[(iter_num // 3) % len(other_plows)]
            comb_eids = [d >> 1 for d in cur_routes[k1]] + [d >> 1 for d in cur_routes[k2]]
            if len(comb_eids) >= 2:
                t12, _ = build_eulerian_route(comb_eids)
                m12 = len(t12)
                best_pair_key = (max(cur_costs[k1], cur_costs[k2]), cur_costs[k1]**2 + cur_costs[k2]**2)
                best_pair_routes = None
                step12 = max(1, m12 // 10)
                for base12 in (t12, [d ^ 1 for d in reversed(t12)]):
                    for rot in range(0, m12, step12):
                        rt = base12[rot:] + base12[:rot]
                        sr, sc = ulusoy_split_dp(rt, 2)
                        pk = (max(sc), sc[0]**2 + sc[1]**2)
                        if pk < best_pair_key:
                            best_pair_key = pk
                            best_pair_routes = sr
                if best_pair_routes is not None:
                    cur_routes[k1], cur_costs[k1] = polish_single_route(best_pair_routes[0])
                    cur_routes[k2], cur_costs[k2] = polish_single_route(best_pair_routes[1])

        # Ruin-and-Recreate (LNS) perturbation
        ruin_min = 3 if M >= 6 else 1
        ruin_max = min(28, max(ruin_min + 1, M // 3))
        ruin_k = rng.randint(ruin_min, ruin_max)

        k_bot = max(range(P), key=lambda k: cur_costs[k])
        removed_eids = set()

        mode = iter_num % 3
        if mode == 0 and cur_routes[k_bot]:
            # Spatial ball ruin centered at a vertex on the bottleneck plow's route
            anchor_arc = rng.choice(cur_routes[k_bot])
            center_v = arc_u[anchor_arc]
            d_center = dist[center_v]
            scored_edges = []
            for k in range(P):
                bonus = -15 if k == k_bot else 0
                for d in cur_routes[k]:
                    rid = d >> 1
                    d_val = min(d_center[arc_u[d]], d_center[arc_v[d]]) + bonus + rng.randint(0, 12)
                    scored_edges.append((d_val, rid))
            scored_edges.sort()
            for _, rid in scored_edges[:ruin_k]:
                removed_eids.add(rid)
        elif mode == 1 and cur_routes[k_bot]:
            # String ruin on bottleneck plow + spatial neighbors on other plows
            r_bot = cur_routes[k_bot]
            seg_len = min(len(r_bot), max(1, (ruin_k * 2) // 3))
            start_i = rng.randint(0, len(r_bot) - seg_len)
            sub_verts = set()
            for d in r_bot[start_i:start_i + seg_len]:
                removed_eids.add(d >> 1)
                sub_verts.add(arc_u[d])
                sub_verts.add(arc_v[d])
            if len(removed_eids) < ruin_k and sub_verts:
                rem_need = ruin_k - len(removed_eids)
                cand_other = []
                for k in range(P):
                    if k == k_bot:
                        continue
                    for d in cur_routes[k]:
                        rid = d >> 1
                        u_d, v_d = arc_u[d], arc_v[d]
                        md = min(min(dist[u_d][sv], dist[v_d][sv]) for sv in sub_verts) + rng.randint(0, 10)
                        cand_other.append((md, rid))
                cand_other.sort()
                for _, rid in cand_other[:rem_need]:
                    removed_eids.add(rid)
        else:
            # High-detour edge ruin biased toward heaviest plows
            cand_detour = []
            for k in range(P):
                rk = cur_routes[k]
                mk = len(rk)
                load_bias = cur_costs[k] // 8
                for i in range(mk):
                    up = depot if i == 0 else arc_v[rk[i - 1]]
                    vn = depot if i + 1 == mk else arc_u[rk[i + 1]]
                    d = rk[i]
                    saving = dist[up][arc_u[d]] + arc_w2[d] + dist[arc_v[d]][vn] - dist[up][vn]
                    cand_detour.append((saving + load_bias + rng.randint(0, 30), d >> 1))
            cand_detour.sort(reverse=True)
            for _, rid in cand_detour[:ruin_k]:
                removed_eids.add(rid)

        # Remove selected edges from routes
        modified_plows = [False] * P
        for k in range(P):
            new_rk = [d for d in cur_routes[k] if (d >> 1) not in removed_eids]
            if len(new_rk) != len(cur_routes[k]):
                cur_routes[k] = new_rk
                cur_costs[k] = route_cost(new_rk)
                modified_plows[k] = True

        # Recreate: reinsert removed edges in farthest-from-depot or random order
        rem_list = list(removed_eids)
        if rng.random() < 0.5:
            rem_list.sort(key=lambda rid: min(dist_depot[arc_u[2 * rid]], dist_depot[arc_v[2 * rid]]) + arc_w2[2 * rid], reverse=True)
        else:
            rng.shuffle(rem_list)

        for rid in rem_list:
            d0 = 2 * rid
            d1 = d0 + 1
            u0 = arc_u[d0]
            v0 = arc_v[d0]
            w2 = arc_w2[d0]
            du0 = dist[u0]
            dv0 = dist[v0]

            cur_max = max(cur_costs)
            best_ins_score = INF
            best_k = 0
            best_p = 0
            best_arc = d0
            best_new_c = INF

            for k in range(P):
                rk = cur_routes[k]
                mk = len(rk)
                ck = cur_costs[k]
                # Find best insertion position p in plow k
                min_delta = INF
                bk_p = 0
                bk_arc = d0
                for p in range(mk + 1):
                    up = depot if p == 0 else arc_v[rk[p - 1]]
                    vn = depot if p == mk else arc_u[rk[p]]
                    base_g = dist[up][vn]
                    cf = du0[up] + dv0[vn] - base_g
                    cr = dv0[up] + du0[vn] - base_g
                    if cf <= cr:
                        if cf < min_delta:
                            min_delta = cf
                            bk_p = p
                            bk_arc = d0
                    else:
                        if cr < min_delta:
                            min_delta = cr
                            bk_p = p
                            bk_arc = d1

                new_ck = ck + w2 + min_delta
                new_max = new_ck if new_ck > cur_max else cur_max
                noise = rng.uniform(0.85, 1.15)
                score = new_max * 1000.0 + (w2 + min_delta) * noise + new_ck * 0.5
                if score < best_ins_score:
                    best_ins_score = score
                    best_k = k
                    best_p = bk_p
                    best_arc = bk_arc
                    best_new_c = new_ck

            cur_routes[best_k].insert(best_p, best_arc)
            cur_costs[best_k] = best_new_c
            modified_plows[best_k] = True

        for k in range(P):
            if modified_plows[k]:
                if rng.random() < 0.25 and len(cur_routes[k]) >= 3:
                    cur_routes[k], cur_costs[k] = build_eulerian_route([d >> 1 for d in cur_routes[k]])
                else:
                    cur_routes[k], cur_costs[k] = polish_single_route(cur_routes[k])

        cur_routes, cur_costs = multi_plow_vnd(cur_routes, cur_costs, min(t_deadline, time.monotonic() + 0.8))
        new_key = (max(cur_costs), sum(c * c for c in cur_costs))

        if new_key < best_key:
            if new_key[0] < best_key[0]:
                last_imp_time = time.monotonic()
            best_key = new_key
            best_routes = [list(r) for r in cur_routes]
            best_costs = list(cur_costs)

        if len(elites) < 4 or new_key < elites[-1][0]:
            if not any(ek == new_key for ek, _, _ in elites):
                elites.append((new_key, [list(r) for r in cur_routes], list(cur_costs)))
                elites.sort(key=lambda x: x[0])
                elites = elites[:4]

    # --- CONVERT BEST ROUTES TO WIRE FORMAT MOVE STRINGS ---
    def build_move_strings(routes):
        out = []
        for k in range(P):
            rk = routes[k]
            if not rk:
                out.append(".")
                continue
            moves = []
            curr = depot
            for d in rk:
                u = arc_u[d]
                v = arc_v[d]
                if curr != u:
                    nn_u = next_node[u]
                    nm_u = next_move[u]
                    while curr != u:
                        moves.append(nm_u[curr])
                        curr = nn_u[curr]
                moves.append(arc_move_up[d])
                curr = v
            if curr != depot:
                nn_d = next_node[depot]
                nm_d = next_move[depot]
                while curr != depot:
                    moves.append(nm_d[curr])
                    curr = nn_d[curr]
            out.append("".join(moves) if moves else ".")
        return out

    return build_move_strings(best_routes)


def main():
    botname = os.environ.get("BOTNAME", "")
    if not botname:
        sys.exit(1)

    sock = socket.create_connection(("localhost", 7474))
    sock.sendall(f"{botname}\n".encode("ascii"))
    reader = sock.makefile("r", encoding="ascii", newline="\n")

    try:
        while True:
            line = reader.readline()
            if not line:
                break
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split()
            cmd = parts[0]
            if cmd == "TOURNAMENT_END":
                break
            elif cmd == "ROUND":
                t_start = time.monotonic()
                round_num = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                P = int(parts[4])
                depot_x = int(parts[5])
                depot_y = int(parts[6])
                S = int(parts[7])

                streets = []
                for _ in range(S):
                    s_line = reader.readline()
                    sp = s_line.split()
                    streets.append((
                        int(sp[1]),
                        int(sp[2]),
                        int(sp[3]),
                        int(sp[4]),
                        int(sp[5]),
                        int(sp[6]),
                    ))

                move_strings = solve_round(round_num, W, H, P, depot_x, depot_y, streets, t_start)
                out_lines = [f"ROUTE {round_num} {k} {move_strings[k]}\n" for k in range(P)]
                sock.sendall("".join(out_lines).encode("ascii"))
            else:
                # Ignore OK, INVALID, END_ROUND and wait for next ROUND or TOURNAMENT_END
                continue
    finally:
        try:
            reader.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
