# bot author: DeepSeek V4-Pro-0813 (deepseek/deepseek-v4-pro-0813 via OpenRouter)
# bot author: heuristic-max-cycle
import os
import sys
import socket
import time
import random
import sys

sys.setrecursionlimit(1000000)


def build_graph(k, words):
    id_map = {}
    edges = {}

    def get_id(s):
        if s not in id_map:
            id_map[s] = len(id_map)
        return id_map[s]

    for w in words:
        u = get_id(w[:k])
        v = get_id(w[-k:])
        weight = len(w)
        key = (u, v)
        if key not in edges or weight > edges[key][0]:
            edges[key] = (weight, w)

    V = len(id_map)
    adj = [[] for _ in range(V)]
    for (u, v), (weight, w) in edges.items():
        adj[u].append((v, weight, w))
    for lst in adj:
        lst.sort(key=lambda x: -x[1])
    return V, adj, edges


def tarjan_scc(V, adj):
    index = 0
    indices = [-1] * V
    lowlink = [0] * V
    onstack = [False] * V
    stack = []
    sccs = []

    def strongconnect(v):
        nonlocal index
        indices[v] = index
        lowlink[v] = index
        index += 1
        stack.append(v)
        onstack[v] = True
        for w, _, _ in adj[v]:
            if indices[w] == -1:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif onstack[w]:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            scc = []
            while True:
                w = stack.pop()
                onstack[w] = False
                scc.append(w)
                if w == v:
                    break
            sccs.append(scc)

    for v in range(V):
        if indices[v] == -1:
            strongconnect(v)
    return sccs


def solve_scc_exact(scc, adj):
    n = len(scc)
    local_id = {v: i for i, v in enumerate(scc)}
    local_adj = [[] for _ in range(n)]
    local_edge_word = {}
    for u in scc:
        ui = local_id[u]
        for v, w, word in adj[u]:
            if v in local_id:
                vi = local_id[v]
                local_adj[ui].append((vi, w, word))
                local_edge_word[(ui, vi)] = word
    for lst in local_adj:
        lst.sort(key=lambda x: -x[1])

    max_out = [max((w for _, w, _ in lst), default=0) for lst in local_adj]

    reach = [0] * n
    for i in range(n):
        mask = 0
        stack = [i]
        while stack:
            u = stack.pop()
            if mask >> u & 1:
                continue
            mask |= 1 << u
            for v, _, _ in local_adj[u]:
                if not (mask >> v & 1):
                    stack.append(v)
        reach[i] = mask

    best_score = 0
    best_words = []
    path_words = []

    def dfs(u, visited, score, s):
        nonlocal best_score, best_words
        bound = score
        for i in range(s, n):
            if not (visited >> i) & 1:
                bound += max_out[i]
        if bound <= best_score:
            return
        if (reach[u] >> s) & 1 == 0:
            return
        for v, w, word in local_adj[u]:
            if v == s:
                if score + w > best_score:
                    best_score = score + w
                    best_words = path_words + [word]
            elif v >= s and not (visited >> v) & 1 and (reach[v] >> s) & 1:
                path_words.append(word)
                dfs(v, visited | (1 << v), score + w, s)
                path_words.pop()

    for s in range(n):
        path_words = []
        dfs(s, 1 << s, 0, s)
    return best_score, best_words


def greedy_local(adj, edge_weight, edge_word, n, reach):
    start = random.randrange(n)
    visited = 1 << start
    current = start
    path_vertices = [start]
    path_words = []
    score = 0
    while True:
        candidates = []
        for v, w, word in adj[current]:
            if v == start:
                continue
            if visited >> v & 1:
                continue
            if reach is not None and not (reach[v] >> start) & 1:
                continue
            candidates.append((v, w, word))
        if not candidates:
            break
        top = candidates[:5]
        weights = [w + 1 for _, w, _ in top]
        chosen = random.choices(top, weights=weights, k=1)[0]
        v, w, word = chosen
        path_vertices.append(v)
        path_words.append(word)
        score += w
        visited |= 1 << v
        current = v
    w = edge_weight.get((current, start))
    if w is not None:
        score += w
        path_words.append(edge_word[(current, start)])
        return score, path_vertices, path_words
    return 0, [], []


def improve_cycle(vertices, words, adj, edge_weight, edge_word, deadline):
    m = len(vertices)
    score = sum(edge_weight[(vertices[i], vertices[(i + 1) % m])] for i in range(m))
    in_cycle = set(vertices)
    improved = True
    while improved and time.monotonic() < deadline:
        improved = False
        # insertion
        for x in range(len(adj)):
            if x in in_cycle:
                continue
            for i in range(m):
                a = vertices[i]
                b = vertices[(i + 1) % m]
                w_ab = edge_weight.get((a, b))
                w_ax = edge_weight.get((a, x))
                w_xb = edge_weight.get((x, b))
                if w_ax is not None and w_xb is not None:
                    new_score = score - w_ab + w_ax + w_xb
                    if new_score > score:
                        new_vertices = vertices[:i + 1] + [x] + vertices[i + 1:]
                        new_words = [edge_word[(new_vertices[j], new_vertices[(j + 1) % len(new_vertices)])]
                                     for j in range(len(new_vertices))]
                        vertices = new_vertices
                        words = new_words
                        score = new_score
                        m += 1
                        in_cycle.add(x)
                        improved = True
                        break
            if improved:
                break
        if improved:
            continue
        # replacement
        for i in range(m):
            y = vertices[i]
            prev = vertices[(i - 1) % m]
            nxt = vertices[(i + 1) % m]
            w_prev_y = edge_weight.get((prev, y))
            w_y_nxt = edge_weight.get((y, nxt))
            for x in range(len(adj)):
                if x in in_cycle:
                    continue
                w_prev_x = edge_weight.get((prev, x))
                w_x_nxt = edge_weight.get((x, nxt))
                if w_prev_x is not None and w_x_nxt is not None:
                    new_score = score - w_prev_y - w_y_nxt + w_prev_x + w_x_nxt
                    if new_score > score:
                        new_vertices = vertices[:i] + [x] + vertices[i + 1:]
                        new_words = [edge_word[(new_vertices[j], new_vertices[(j + 1) % len(new_vertices)])]
                                     for j in range(len(new_vertices))]
                        vertices = new_vertices
                        words = new_words
                        score = new_score
                        in_cycle.remove(y)
                        in_cycle.add(x)
                        improved = True
                        break
            if improved:
                break
    return score, vertices, words


def heuristic_scc(scc, adj, time_budget):
    n = len(scc)
    local_id = {v: i for i, v in enumerate(scc)}
    local_adj = [[] for _ in range(n)]
    local_edge_weight = {}
    local_edge_word = {}
    for u in scc:
        ui = local_id[u]
        for v, w, word in adj[u]:
            if v in local_id:
                vi = local_id[v]
                local_adj[ui].append((vi, w, word))
                local_edge_weight[(ui, vi)] = w
                local_edge_word[(ui, vi)] = word
    for lst in local_adj:
        lst.sort(key=lambda x: -x[1])

    reach = None
    if n <= 1000:
        reach = [0] * n
        for i in range(n):
            mask = 0
            stack = [i]
            while stack:
                u = stack.pop()
                if mask >> u & 1:
                    continue
                mask |= 1 << u
                for v, _, _ in local_adj[u]:
                    if not (mask >> v & 1):
                        stack.append(v)
            reach[i] = mask

    best_score = 0
    best_words = []
    best_vertices = []

    # self-loops
    for i in range(n):
        w = local_edge_weight.get((i, i))
        if w:
            if w > best_score:
                best_score = w
                best_words = [local_edge_word[(i, i)]]
                best_vertices = [i]

    deadline = time.monotonic() + time_budget
    while time.monotonic() < deadline:
        score, vertices, words = greedy_local(local_adj, local_edge_weight, local_edge_word, n, reach)
        if score > best_score:
            best_score = score
            best_words = words
            best_vertices = vertices

    if best_vertices and time.monotonic() < deadline:
        best_score, best_vertices, best_words = improve_cycle(
            best_vertices, best_words, local_adj, local_edge_weight, local_edge_word, deadline
        )

    return best_score, best_words


def find_any_cycle(V, adj, edges):
    for start in range(V):
        visited = {start}
        path_words = []

        def dfs(u):
            for v, w, word in adj[u]:
                if v == start:
                    return path_words + [word]
                if v not in visited:
                    visited.add(v)
                    path_words.append(word)
                    res = dfs(v)
                    if res:
                        return res
                    path_words.pop()
                    visited.remove(v)
            return None

        res = dfs(start)
        if res:
            return res
    return []


def solve_round(k, words):
    V, adj, edges = build_graph(k, words)
    sccs = tarjan_scc(V, adj)

    best_score = 0
    best_words = []
    deadline = time.monotonic() + 18

    for scc in sccs:
        if time.monotonic() > deadline:
            break
        n = len(scc)
        if n == 1:
            u = scc[0]
            w = edges.get((u, u))
            if w and w[0] > best_score:
                best_score = w[0]
                best_words = [w[1]]
        elif n <= 20:
            score, words = solve_scc_exact(scc, adj)
            if score > best_score:
                best_score = score
                best_words = words
        else:
            time_budget = min(5, deadline - time.monotonic())
            if time_budget <= 0:
                break
            score, words = heuristic_scc(scc, adj, time_budget)
            if score > best_score:
                best_score = score
                best_words = words

    if not best_words:
        best_words = find_any_cycle(V, adj, edges)
    return best_words


def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))
    rfile = sock.makefile('r', encoding='ascii', newline='\n')

    while True:
        line = rfile.readline()
        if not line:
            break
        line = line.strip()
        if line.startswith('ROUND'):
            parts = line.split()
            round_num = int(parts[1])
            k = int(parts[2])
            N = int(parts[3])
            words = [rfile.readline().strip() for _ in range(N)]

            cycle_words = solve_round(k, words)

            for w in cycle_words:
                sock.sendall((w + '\n').encode('ascii'))
            sock.sendall(b'END\n')

            # read OK/INVALID and END_ROUND
            resp = rfile.readline().strip()
            end_round = rfile.readline().strip()
        elif line == 'TOURNAMENT_END':
            break

    sock.close()


if __name__ == '__main__':
    main()
