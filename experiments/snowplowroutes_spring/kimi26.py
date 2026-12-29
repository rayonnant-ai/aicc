# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
import os, sys, socket, heapq, time

def solve(W, H, P, depot_x, depot_y, streets, deadline):
    n = W * H
    depot = depot_y * W + depot_x
    adj = [[] for _ in range(n)]
    for x1, y1, x2, y2, length, required in streets:
        u = y1 * W + x1
        v = y2 * W + x2
        adj[u].append((v, length))
        adj[v].append((u, length))

    INF = 10 ** 9
    dist = [[INF] * n for _ in range(n)]
    prev = [[-1] * n for _ in range(n)]

    for s in range(n):
        dist[s][s] = 0
        h = [(0, s)]
        seen = [False] * n
        push = heapq.heappush
        pop = heapq.heappop
        ds = dist[s]
        while h:
            d, u = pop(h)
            if seen[u]:
                continue
            seen[u] = True
            for v, w in adj[u]:
                nd = d + w
                if nd < ds[v]:
                    ds[v] = nd
                    prev[s][v] = u
                    push(h, (nd, v))

    req = []
    for x1, y1, x2, y2, length, required in streets:
        if required:
            u = y1 * W + x1
            v = y2 * W + x2
            req.append((u, v, length, x1, y1, x2, y2))
    R = len(req)
    if R == 0:
        return ['.'] * P

    req_u = [r[0] for r in req]
    req_v = [r[1] for r in req]
    req_len = [r[2] for r in req]
    req_x1 = [r[3] for r in req]
    req_y1 = [r[4] for r in req]
    req_x2 = [r[5] for r in req]
    req_y2 = [r[6] for r in req]

    depot_dists = [min(dist[depot][req_u[i]], dist[depot][req_v[i]]) for i in range(R)]

    edge_dists = [[0] * R for _ in range(R)]
    for i in range(R):
        ui, vi = req_u[i], req_v[i]
        di = dist[ui]
        di2 = dist[vi]
        row = edge_dists[i]
        for j in range(R):
            uj, vj = req_u[j], req_v[j]
            d = di[uj]
            t = di[vj]
            if t < d:
                d = t
            t = di2[uj]
            if t < d:
                d = t
            t = di2[vj]
            if t < d:
                d = t
            row[j] = d

    def travel_and_entries(seq):
        if not seq:
            return 0, []
        k = len(seq)
        dp0 = [0] * k
        dp1 = [0] * k
        ch0 = [0] * k
        ch1 = [0] * k
        e0 = seq[0]
        dp0[0] = dist[depot][req_u[e0]]
        dp1[0] = dist[depot][req_v[e0]]
        for i in range(1, k):
            ei = seq[i]
            ui = req_u[ei]
            vi = req_v[ei]
            ep = seq[i - 1]
            pu = req_u[ep]
            pv = req_v[ep]
            c0 = dp0[i - 1] + dist[pv][ui]
            c1 = dp1[i - 1] + dist[pu][ui]
            if c0 <= c1:
                dp0[i] = c0
                ch0[i] = 0
            else:
                dp0[i] = c1
                ch0[i] = 1
            c0 = dp0[i - 1] + dist[pv][vi]
            c1 = dp1[i - 1] + dist[pu][vi]
            if c0 <= c1:
                dp1[i] = c0
                ch1[i] = 0
            else:
                dp1[i] = c1
                ch1[i] = 1
        last = seq[-1]
        u = req_u[last]
        v = req_v[last]
        f0 = dp0[k - 1] + dist[v][depot]
        f1 = dp1[k - 1] + dist[u][depot]
        if f0 <= f1:
            travel = f0
            st = 0
        else:
            travel = f1
            st = 1
        states = [0] * k
        states[k - 1] = st
        for i in range(k - 1, 0, -1):
            if states[i] == 0:
                states[i - 1] = ch0[i]
            else:
                states[i - 1] = ch1[i]
        entries = [req_u[seq[i]] if states[i] == 0 else req_v[seq[i]] for i in range(k)]
        return travel, entries

    def tour_cost(seq):
        tr, _ = travel_and_entries(seq)
        sv = 0
        for eid in seq:
            sv += req_len[eid] * 2
        return tr + sv

    edge_ids = list(range(R))
    edge_ids.sort(key=lambda eid: -depot_dists[eid])

    tours = [[] for _ in range(P)]
    tour_costs_approx = [0] * P

    for eid in edge_ids:
        sv = req_len[eid] * 2
        best_plow = -1
        best_cost = 10 ** 18
        best_pos = 0
        for i in range(P):
            seq = tours[i]
            if not seq:
                delta = 2 * depot_dists[eid]
                pos = 0
            else:
                best_delta = depot_dists[eid] + edge_dists[eid][seq[0]] - depot_dists[seq[0]]
                best_p = 0
                for p in range(1, len(seq)):
                    d = edge_dists[seq[p - 1]][eid] + edge_dists[eid][seq[p]] - edge_dists[seq[p - 1]][seq[p]]
                    if d < best_delta:
                        best_delta = d
                        best_p = p
                d = edge_dists[seq[-1]][eid] + depot_dists[eid] - depot_dists[seq[-1]]
                if d < best_delta:
                    best_delta = d
                    best_p = len(seq)
                delta = best_delta
                pos = best_p
            new_cost = tour_costs_approx[i] + delta + sv
            if new_cost < best_cost:
                best_cost = new_cost
                best_plow = i
                best_pos = pos
        tours[best_plow].insert(best_pos, eid)
        tour_costs_approx[best_plow] = best_cost

    costs = [0] * P
    travels = [0] * P
    entries_list = [[] for _ in range(P)]
    for i in range(P):
        tr, ent = travel_and_entries(tours[i])
        sv = sum(req_len[eid] * 2 for eid in tours[i])
        costs[i] = tr + sv
        travels[i] = tr
        entries_list[i] = ent

    for i in range(P):
        if time.time() > deadline - 1.0:
            break
        seq = tours[i]
        k = len(seq)
        if k < 2:
            continue
        improved = True
        passes = 0
        while improved and passes < 5:
            improved = False
            passes += 1
            cur_tr, _ = travel_and_entries(seq)
            for a in range(k):
                if improved:
                    break
                for b in range(a + 1, k):
                    new_seq = seq[:a] + seq[a:b + 1][::-1] + seq[b + 1:]
                    new_tr, _ = travel_and_entries(new_seq)
                    if new_tr < cur_tr - 1e-9:
                        seq[:] = new_seq
                        cur_tr = new_tr
                        improved = True
                        break
        tr, ent = travel_and_entries(seq)
        sv = sum(req_len[eid] * 2 for eid in seq)
        costs[i] = tr + sv
        travels[i] = tr
        entries_list[i] = ent

    while time.time() < deadline - 0.5:
        max_i = 0
        for i in range(1, P):
            if costs[i] > costs[max_i]:
                max_i = i
        M = costs[max_i]
        improved = False

        for idx in range(len(tours[max_i])):
            if improved:
                break
            eid = tours[max_i][idx]
            new_seq_i = tours[max_i][:idx] + tours[max_i][idx + 1:]
            tr_i, _ = travel_and_entries(new_seq_i)
            sv_i = sum(req_len[e] * 2 for e in new_seq_i)
            cost_i = tr_i + sv_i
            for j in range(P):
                if j == max_i:
                    continue
                if improved:
                    break
                for pos in range(len(tours[j]) + 1):
                    new_seq_j = tours[j][:pos] + [eid] + tours[j][pos:]
                    tr_j, _ = travel_and_entries(new_seq_j)
                    sv_j = sum(req_len[e] * 2 for e in new_seq_j)
                    cost_j = tr_j + sv_j
                    new_max = cost_i
                    if cost_j > new_max:
                        new_max = cost_j
                    for kk in range(P):
                        if kk == max_i or kk == j:
                            continue
                        if costs[kk] > new_max:
                            new_max = costs[kk]
                    if new_max < M - 1e-9:
                        tours[max_i] = new_seq_i
                        tours[j] = new_seq_j
                        costs[max_i] = cost_i
                        costs[j] = cost_j
                        travels[max_i] = tr_i
                        travels[j] = tr_j
                        _, entries_list[max_i] = travel_and_entries(new_seq_i)
                        _, entries_list[j] = travel_and_entries(new_seq_j)
                        improved = True
                        break

        if improved:
            continue

        for idx_i in range(len(tours[max_i])):
            if improved:
                break
            eid_i = tours[max_i][idx_i]
            for j in range(P):
                if j == max_i:
                    continue
                if improved:
                    break
                for idx_j in range(len(tours[j])):
                    eid_j = tours[j][idx_j]
                    new_seq_i = tours[max_i][:idx_i] + [eid_j] + tours[max_i][idx_i + 1:]
                    new_seq_j = tours[j][:idx_j] + [eid_i] + tours[j][idx_j + 1:]
                    tr_i2, _ = travel_and_entries(new_seq_i)
                    tr_j2, _ = travel_and_entries(new_seq_j)
                    sv_i2 = sum(req_len[e] * 2 for e in new_seq_i)
                    sv_j2 = sum(req_len[e] * 2 for e in new_seq_j)
                    cost_i2 = tr_i2 + sv_i2
                    cost_j2 = tr_j2 + sv_j2
                    new_max = cost_i2
                    if cost_j2 > new_max:
                        new_max = cost_j2
                    for kk in range(P):
                        if kk == max_i or kk == j:
                            continue
                        if costs[kk] > new_max:
                            new_max = costs[kk]
                    if new_max < M - 1e-9:
                        tours[max_i] = new_seq_i
                        tours[j] = new_seq_j
                        costs[max_i] = cost_i2
                        costs[j] = cost_j2
                        travels[max_i] = tr_i2
                        travels[j] = tr_j2
                        _, entries_list[max_i] = travel_and_entries(new_seq_i)
                        _, entries_list[j] = travel_and_entries(new_seq_j)
                        improved = True
                        break

        if not improved:
            break

    routes = []
    for i in range(P):
        seq = tours[i]
        if not seq:
            routes.append('.')
            continue
        tr, entries = travel_and_entries(seq)
        moves = []
        cur = depot
        for idx, eid in enumerate(seq):
            entry = entries[idx]
            if cur != entry:
                node = entry
                path_nodes = []
                while node != cur:
                    path_nodes.append(node)
                    node = prev[cur][node]
                path_nodes.append(cur)
                path_nodes.reverse()
                for a in range(len(path_nodes) - 1):
                    u = path_nodes[a]
                    v = path_nodes[a + 1]
                    x1 = u % W
                    y1 = u // W
                    x2 = v % W
                    y2 = v // W
                    if x2 == x1 + 1:
                        moves.append('e')
                    elif x2 == x1 - 1:
                        moves.append('w')
                    elif y2 == y1 + 1:
                        moves.append('n')
                    elif y2 == y1 - 1:
                        moves.append('s')
            if entry == req_u[eid]:
                exit_node = req_v[eid]
                x1 = req_x1[eid]
                y1 = req_y1[eid]
                x2 = req_x2[eid]
                y2 = req_y2[eid]
            else:
                exit_node = req_u[eid]
                x1 = req_x2[eid]
                y1 = req_y2[eid]
                x2 = req_x1[eid]
                y2 = req_y1[eid]
            if x2 == x1 + 1:
                moves.append('E')
            elif x2 == x1 - 1:
                moves.append('W')
            elif y2 == y1 + 1:
                moves.append('N')
            elif y2 == y1 - 1:
                moves.append('S')
            cur = exit_node
        if cur != depot:
            node = depot
            path_nodes = []
            while node != cur:
                path_nodes.append(node)
                node = prev[cur][node]
            path_nodes.append(cur)
            path_nodes.reverse()
            for a in range(len(path_nodes) - 1):
                u = path_nodes[a]
                v = path_nodes[a + 1]
                x1 = u % W
                y1 = u // W
                x2 = v % W
                y2 = v // W
                if x2 == x1 + 1:
                    moves.append('e')
                elif x2 == x1 - 1:
                    moves.append('w')
                elif y2 == y1 + 1:
                    moves.append('n')
                elif y2 == y1 - 1:
                    moves.append('s')
        routes.append(''.join(moves))
    return routes

def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.exit(1)

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(('localhost', 7474))
    s.sendall((botname + '\n').encode())

    f = s.makefile('rb')
    def readline():
        line = f.readline()
        if not line:
            return ''
        return line.decode().strip()

    while True:
        line = readline()
        if not line:
            break
        if line.startswith('ROUND'):
            parts = line.split()
            round_num = int(parts[1])
            W, H, P, depot_x, depot_y, S = map(int, parts[2:8])
            streets = []
            for _ in range(S):
                sl = readline()
                x1, y1, x2, y2, length, required = map(int, sl.split()[1:])
                streets.append((x1, y1, x2, y2, length, required))
            deadline = time.time() + 28
            routes = solve(W, H, P, depot_x, depot_y, streets, deadline)
            for k, route in enumerate(routes):
                s.sendall(f'ROUTE {round_num} {k} {route}\n'.encode())
        elif line.startswith('TOURNAMENT_END'):
            break
    s.close()

if __name__ == '__main__':
    main()
