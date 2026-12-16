# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
# bot author: SnowplowBot v1.0
import sys
import os
import socket
import heapq
import random

def solve_round(W, H, P, depot_x, depot_y, streets):
    N = W * H
    def idx(x, y):
        return y * W + x
    def coord(i):
        return (i % W, i // W)
    
    depot = idx(depot_x, depot_y)
    adj = [[] for _ in range(N)]
    required_edges = []  # (u, v, length)
    for x1, y1, x2, y2, length, required in streets:
        u = idx(x1, y1)
        v = idx(x2, y2)
        adj[u].append((v, length))
        adj[v].append((u, length))
        if required == 1:
            required_edges.append((u, v, length))
    
    # All-pairs shortest paths (Dijkstra from each node)
    INF = 10**9
    dist = [[INF] * N for _ in range(N)]
    next_hop = [[-1] * N for _ in range(N)]
    for s in range(N):
        dist_s = dist[s]
        next_s = next_hop[s]
        dist_s[s] = 0
        next_s[s] = s
        pq = [(0, s)]
        while pq:
            d, u = heapq.heappop(pq)
            if d != dist_s[u]:
                continue
            for v, w in adj[u]:
                nd = d + w
                if nd < dist_s[v]:
                    dist_s[v] = nd
                    next_s[v] = next_s[u] if u != s else v
                    heapq.heappush(pq, (nd, v))
    
    def get_path(u, v):
        path = [u]
        while u != v:
            u = next_hop[u][v]
            path.append(u)
        return path
    
    R = len(required_edges)
    if R == 0:
        return ["."] * P
    
    # Assign required edges to plows
    if P >= R:
        plow_edges = [[] for _ in range(P)]
        for i in range(R):
            plow_edges[i].append(i)
    else:
        # K-means on midpoints of required edges
        midpoints = []
        for u, v, _ in required_edges:
            x1, y1 = coord(u)
            x2, y2 = coord(v)
            midpoints.append(((x1 + x2) / 2.0, (y1 + y2) / 2.0))
        centers = random.sample(midpoints, P)
        for _ in range(10):
            clusters = [[] for _ in range(P)]
            for i, mp in enumerate(midpoints):
                best = min(range(P), key=lambda c: (mp[0]-centers[c][0])**2 + (mp[1]-centers[c][1])**2)
                clusters[best].append(i)
            new_centers = []
            for c in range(P):
                if clusters[c]:
                    avg_x = sum(midpoints[i][0] for i in clusters[c]) / len(clusters[c])
                    avg_y = sum(midpoints[i][1] for i in clusters[c]) / len(clusters[c])
                    new_centers.append((avg_x, avg_y))
                else:
                    largest = max(range(P), key=lambda c: len(clusters[c]))
                    if clusters[largest]:
                        new_centers.append(random.choice([midpoints[i] for i in clusters[largest]]))
                    else:
                        new_centers.append((0.0, 0.0))
            centers = new_centers
        plow_edges = [[] for _ in range(P)]
        for i, mp in enumerate(midpoints):
            best = min(range(P), key=lambda c: (mp[0]-centers[c][0])**2 + (mp[1]-centers[c][1])**2)
            plow_edges[best].append(i)
    
    # Build route for each plow
    routes = []
    for k in range(P):
        assigned = plow_edges[k]
        if not assigned:
            routes.append(".")
            continue
        current = depot
        moves = []  # (from, to, is_plow)
        unvisited = set(assigned)
        while unvisited:
            best_idx = None
            best_d = INF
            best_ep = None
            for e_idx in unvisited:
                u, v, _ = required_edges[e_idx]
                d1 = dist[current][u]
                d2 = dist[current][v]
                if d1 < best_d:
                    best_d = d1
                    best_idx = e_idx
                    best_ep = u
                if d2 < best_d:
                    best_d = d2
                    best_idx = e_idx
                    best_ep = v
            # travel to best_ep
            if current != best_ep:
                path = get_path(current, best_ep)
                for i in range(len(path)-1):
                    moves.append((path[i], path[i+1], False))
                current = best_ep
            # plow the required edge
            u, v, _ = required_edges[best_idx]
            other = v if current == u else u
            moves.append((current, other, True))
            current = other
            unvisited.remove(best_idx)
        # return to depot
        if current != depot:
            path = get_path(current, depot)
            for i in range(len(path)-1):
                moves.append((path[i], path[i+1], False))
        # convert to string
        s = []
        for fr, to, plow in moves:
            x1, y1 = coord(fr)
            x2, y2 = coord(to)
            if x2 == x1 + 1:
                ch = 'E'
            elif x2 == x1 - 1:
                ch = 'W'
            elif y2 == y1 + 1:
                ch = 'N'
            elif y2 == y1 - 1:
                ch = 'S'
            else:
                continue
            s.append(ch.upper() if plow else ch.lower())
        routes.append("".join(s) if s else ".")
    return routes

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())
    
    f = sock.makefile('r')
    try:
        while True:
            line = f.readline()
            if not line:
                break
            line = line.strip()
            if line.startswith('ROUND'):
                parts = line.split()
                round_num = int(parts[1])
                W = int(parts[2]); H = int(parts[3]); P = int(parts[4])
                depot_x = int(parts[5]); depot_y = int(parts[6]); S = int(parts[7])
                streets = []
                for _ in range(S):
                    sl = f.readline().strip()
                    sp = sl.split()
                    x1 = int(sp[1]); y1 = int(sp[2]); x2 = int(sp[3]); y2 = int(sp[4])
                    length = int(sp[5]); required = int(sp[6])
                    streets.append((x1, y1, x2, y2, length, required))
                routes = solve_round(W, H, P, depot_x, depot_y, streets)
                for k, route in enumerate(routes):
                    sock.sendall(f"ROUTE {round_num} {k} {route}\n".encode())
            elif line == 'TOURNAMENT_END':
                break
    finally:
        sock.close()

if __name__ == '__main__':
    main()
