# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# bot author: Claude (Anthropic)
import os, sys, socket, heapq, time, random

def read_lines(sock):
    buf = bytearray()
    while True:
        while b'\n' in buf:
            idx = buf.index(b'\n')
            line = bytes(buf[:idx]).decode('ascii', errors='replace')
            del buf[:idx+1]
            yield line
        try:
            data = sock.recv(65536)
        except Exception:
            return
        if not data:
            return
        buf.extend(data)

def solve(W, H, P, depot, streets, time_budget):
    start_time = time.time()
    adj = {}
    street_map = {}
    for idx, (x1,y1,x2,y2,L,req) in enumerate(streets):
        n1, n2 = (x1,y1), (x2,y2)
        adj.setdefault(n1, []).append((n2, L))
        adj.setdefault(n2, []).append((n1, L))
        street_map[(n1, n2)] = (idx, L, req)
        street_map[(n2, n1)] = (idx, L, req)

    if depot not in adj:
        adj[depot] = []
    nodes = list(adj.keys())

    INF = 1 << 62

    def dijkstra(src):
        dist = {src: 0}
        prev = {src: None}
        pq = [(0, src)]
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist[u]:
                continue
            for v, L in adj.get(u, ()):
                nd = d + L
                if nd < dist.get(v, INF):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq, (nd, v))
        return dist, prev

    all_dist = {}
    all_prev = {}
    for n in nodes:
        d, p = dijkstra(n)
        all_dist[n] = d
        all_prev[n] = p

    def reconstruct(src, dst):
        if src == dst:
            return [src]
        prev = all_prev.get(src)
        if prev is None or dst not in prev:
            return None
        path = [dst]
        cur = dst
        while cur != src:
            cur = prev.get(cur)
            if cur is None:
                return None
            path.append(cur)
        path.reverse()
        return path

    def dir_char(n1, n2):
        dx = n2[0]-n1[0]; dy = n2[1]-n1[1]
        if dx == 1: return 'E'
        if dx == -1: return 'W'
        if dy == 1: return 'N'
        return 'S'

    required_ids = [i for i, s in enumerate(streets) if s[5] == 1]
    total_required = len(required_ids)

    def traverse_path(path, plowed_set, opportunistic):
        moves = []
        cost = 0
        for i in range(len(path)-1):
            n1, n2 = path[i], path[i+1]
            info = street_map.get((n1, n2))
            if info is None:
                return None, None
            idx, L, req = info
            c = dir_char(n1, n2)
            if opportunistic and req and idx not in plowed_set:
                moves.append(c)
                cost += 2*L
                plowed_set.add(idx)
            else:
                moves.append(c.lower())
                cost += L
        return ''.join(moves), cost

    def run_greedy(rnd=None, opportunistic=True, bias_depot=0.0):
        plows = [{'pos': depot, 'moves': [], 'cost': 0} for _ in range(P)]
        plowed = set()
        depot_dist = all_dist.get(depot, {})

        while len(plowed) < total_required:
            min_cost = min(p['cost'] for p in plows)
            candidates = [i for i, p in enumerate(plows) if p['cost'] == min_cost]
            if rnd is not None and len(candidates) > 1:
                pi = rnd.choice(candidates)
            else:
                pi = candidates[0]
            plow = plows[pi]
            pos = plow['pos']
            cur_dist = all_dist.get(pos, {})

            best_key = None
            best_list = []
            for ei in required_ids:
                if ei in plowed:
                    continue
                s = streets[ei]
                e1 = (s[0], s[1]); e2 = (s[2], s[3])
                d1 = cur_dist.get(e1, INF)
                d2 = cur_dist.get(e2, INF)
                if d1 <= d2:
                    approach = d1; entry, exit_n = e1, e2
                else:
                    approach = d2; entry, exit_n = e2, e1
                if approach >= INF:
                    continue
                key = approach + bias_depot * depot_dist.get(exit_n, 0)
                if best_key is None or key < best_key:
                    best_key = key
                    best_list = [(ei, entry, exit_n)]
                elif key == best_key:
                    best_list.append((ei, entry, exit_n))

            if not best_list:
                break
            if rnd is not None and len(best_list) > 1:
                ei, entry, exit_n = rnd.choice(best_list)
            else:
                ei, entry, exit_n = best_list[0]

            path = reconstruct(pos, entry)
            if path is None:
                plowed.add(ei)
                continue
            if len(path) > 1:
                dm, dc = traverse_path(path, plowed, opportunistic)
                if dm is None:
                    plowed.add(ei)
                    continue
                if dm:
                    plow['moves'].append(dm)
                    plow['cost'] += dc
            plow['pos'] = entry

            if ei not in plowed:
                L = streets[ei][4]
                c = dir_char(entry, exit_n)
                plow['moves'].append(c)
                plow['cost'] += 2*L
                plowed.add(ei)
                plow['pos'] = exit_n

        # Return to depot
        for plow in plows:
            if plow['pos'] != depot:
                path = reconstruct(plow['pos'], depot)
                if path is not None and len(path) > 1:
                    dm, dc = traverse_path(path, plowed, opportunistic)
                    if dm is not None and dm:
                        plow['moves'].append(dm)
                        plow['cost'] += dc
                plow['pos'] = depot

        makespan = max(p['cost'] for p in plows) if plows else 0
        routes = []
        for plow in plows:
            m = ''.join(plow['moves'])
            routes.append(m if m else '.')
        return makespan, routes

    best_makespan, best_routes = run_greedy(None, True, 0.0)
    m2, r2 = run_greedy(None, False, 0.0)
    if m2 < best_makespan:
        best_makespan, best_routes = m2, r2
    m3, r3 = run_greedy(None, True, 0.5)
    if m3 < best_makespan:
        best_makespan, best_routes = m3, r3

    trial = 0
    max_trials = 2000
    while trial < max_trials and (time.time() - start_time) < time_budget:
        trial += 1
        rnd = random.Random(trial * 2654435761 & 0xffffffff)
        opp = rnd.random() < 0.7
        bias = rnd.choice([0.0, 0.2, 0.5, 1.0])
        try:
            m, r = run_greedy(rnd, opp, bias)
            if m < best_makespan:
                best_makespan = m
                best_routes = r
        except Exception:
            continue

    return best_routes

def main():
    bot_name = os.environ.get('BOTNAME', '')
    if not bot_name:
        sys.stderr.write("BOTNAME not set\n")
        sys.exit(1)

    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception as e:
        sys.stderr.write(f"Connect failed: {e}\n")
        sys.exit(1)

    try:
        sock.sendall((bot_name + '\n').encode('ascii'))
    except Exception:
        sys.exit(1)

    reader = read_lines(sock)

    def next_line():
        try:
            return next(reader)
        except StopIteration:
            return None

    try:
        while True:
            line = next_line()
            if line is None:
                break
            line = line.strip('\r')
            if line.startswith('TOURNAMENT_END'):
                break
            if line.startswith('ROUND '):
                parts = line.split()
                try:
                    round_num = int(parts[1])
                    W = int(parts[2]); H = int(parts[3])
                    P = int(parts[4])
                    dx = int(parts[5]); dy = int(parts[6])
                    S = int(parts[7])
                except (IndexError, ValueError):
                    continue
                round_start = time.time()
                streets = []
                for _ in range(S):
                    sline = next_line()
                    if sline is None:
                        break
                    sp = sline.split()
                    try:
                        streets.append((int(sp[1]), int(sp[2]), int(sp[3]), int(sp[4]), int(sp[5]), int(sp[6])))
                    except (IndexError, ValueError):
                        pass

                elapsed = time.time() - round_start
                budget = 25.0 - elapsed
                if budget < 0.5:
                    budget = 0.5

                try:
                    routes = solve(W, H, P, (dx, dy), streets, budget)
                except Exception:
                    routes = ['.'] * P

                if len(routes) < P:
                    routes = list(routes) + ['.'] * (P - len(routes))
                elif len(routes) > P:
                    routes = routes[:P]

                out_parts = []
                for k in range(P):
                    r = routes[k] if routes[k] else '.'
                    out_parts.append(f'ROUTE {round_num} {k} {r}\n')
                try:
                    sock.sendall(''.join(out_parts).encode('ascii'))
                except Exception:
                    break
            # other lines (OK/INVALID/END_ROUND) are ignored
    finally:
        try:
            sock.close()
        except Exception:
            pass

if __name__ == '__main__':
    main()
