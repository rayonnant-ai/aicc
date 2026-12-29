# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
# bot author: snowplow_solver_v1
import socket
import os
import sys
import heapq

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)
        
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))
    
    buf = b''
    def read_line():
        nonlocal buf
        while b'\n' not in buf:
            data = sock.recv(4096)
            if not data:
                return None
            buf += data
        line, buf = buf.split(b'\n', 1)
        return line.decode('ascii')
        
    INF = 10**9
    
    while True:
        line = read_line()
        if line is None: break
        if line.startswith('ROUND '):
            parts = line.split()
            round_num = int(parts[1])
            W, H, P = int(parts[2]), int(parts[3]), int(parts[4])
            depot_x, depot_y = int(parts[5]), int(parts[6])
            S = int(parts[7])
            depot = (depot_x, depot_y)
            
            adj = {}
            for x in range(W):
                for y in range(H):
                    adj[(x, y)] = []
                    
            req_edges = []
            for _ in range(S):
                s_line = read_line()
                sp = s_line.split()
                x1, y1 = int(sp[1]), int(sp[2])
                x2, y2 = int(sp[3]), int(sp[4])
                length = int(sp[5])
                required = int(sp[6]) == 1
                
                u, v = (x1, y1), (x2, y2)
                adj[u].append((v, length))
                adj[v].append((u, length))
                if required:
                    req_edges.append((u, v, length))
                    
            nodes = list(adj.keys())
            dist = {u: {v: INF for v in nodes} for u in nodes}
            for start in nodes:
                dist[start][start] = 0
                pq = [(0, start)]
                while pq:
                    d, u = heapq.heappop(pq)
                    if d > dist[start][u]: continue
                    for v, w in adj[u]:
                        if dist[start][v] > d + w:
                            dist[start][v] = d + w
                            heapq.heappush(pq, (dist[start][v], v))
                            
            req_edges.sort(key=lambda e: e[2], reverse=True)
            plow_pos = [depot] * P
            plow_tasks = [[] for _ in range(P)]
            
            for u, v, L in req_edges:
                best_k = -1
                best_inc = INF
                best_end = None
                for k in range(P):
                    d_u = dist[plow_pos[k]][u]
                    d_v = dist[plow_pos[k]][v]
                    inc = min(d_u, d_v) + 2 * L
                    if inc < best_inc:
                        best_inc = inc
                        best_k = k
                        best_end = u if d_u <= d_v else v
                plow_tasks[best_k].append((u, v, L))
                plow_pos[best_k] = best_end
                
            path_cache = {}
            def get_path(start, end):
                if start == end: return [start]
                key = (start, end)
                if key in path_cache: return path_cache[key]
                d = {start: 0}
                parent = {start: None}
                pq = [(0, start)]
                while pq:
                    cd, u = heapq.heappop(pq)
                    if u == end:
                        path = []
                        curr = end
                        while curr is not None:
                            path.append(curr)
                            curr = parent[curr]
                        res = path[::-1]
                        path_cache[key] = res
                        return res
                    if cd > d.get(u, INF): continue
                    for v, w in adj[u]:
                        nd = cd + w
                        if nd < d.get(v, INF):
                            d[v] = nd
                            parent[v] = u
                            heapq.heappush(pq, (nd, v))
                res = [start]
                path_cache[key] = res
                return res
                
            def get_move(a, b, upper):
                dx = b[0] - a[0]
                dy = b[1] - a[1]
                if dx == 1: return 'E' if upper else 'e'
                if dx == -1: return 'W' if upper else 'w'
                if dy == 1: return 'N' if upper else 'n'
                if dy == -1: return 'S' if upper else 's'
                return ''
                
            routes = []
            for k in range(P):
                tasks = plow_tasks[k]
                if not tasks:
                    routes.append('.')
                    continue
                    
                segments = []
                curr = depot
                remaining = list(tasks)
                while remaining:
                    best_idx = -1
                    best_d = INF
                    best_start = None
                    best_end = None
                    for i, (u, v, L) in enumerate(remaining):
                        d_u = dist[curr][u]
                        d_v = dist[curr][v]
                        d = min(d_u, d_v)
                        if d < best_d:
                            best_d = d
                            best_idx = i
                            if d_u <= d_v:
                                best_start, best_end = u, v
                            else:
                                best_start, best_end = v, u
                    remaining.pop(best_idx)
                    segments.append((curr, best_start, False))
                    segments.append((best_start, best_end, True))
                    curr = best_end
                segments.append((curr, depot, False))
                
                moves = []
                for start, end, upper in segments:
                    path = get_path(start, end)
                    for i in range(len(path)-1):
                        moves.append(get_move(path[i], path[i+1], upper))
                route_str = "".join(moves)
                routes.append(route_str if route_str else '.')
                
            for k in range(P):
                sock.sendall(f"ROUTE {round_num} {k} {routes[k]}\n".encode('ascii'))
                
        elif line.startswith('TOURNAMENT_END'):
            break
            
    sock.close()

if __name__ == '__main__':
    main()
