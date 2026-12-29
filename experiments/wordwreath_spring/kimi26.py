# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
import os
import sys
import socket
import time
import random

# bot author: <model>

def find_any_cycle(local_adj, n):
    for start in range(n):
        if not local_adj[start]:
            continue
        visited = [False] * n
        stack = [(start, 0)]
        path = [start]
        pos = {start: 0}
        visited[start] = True
        while stack:
            node, idx = stack[-1]
            if idx < len(local_adj[node]):
                nbr, _ = local_adj[node][idx]
                stack[-1] = (node, idx + 1)
                if nbr in pos:
                    return path[pos[nbr]:]
                if not visited[nbr]:
                    visited[nbr] = True
                    stack.append((nbr, 0))
                    path.append(nbr)
                    pos[nbr] = len(path) - 1
            else:
                stack.pop()
                if path:
                    removed = path.pop()
                    pos.pop(removed, None)
    return None

def find_best_cycle_in_scc(local_adj, W_local, word_local, n, dense, deadline):
    random.seed(12345)

    def get_w(a, b):
        if dense:
            return W_local[a][b]
        return W_local.get((a, b), -1)

    def cycle_score(cyc):
        s = 0
        m = len(cyc)
        for i in range(m):
            s += get_w(cyc[i], cyc[(i + 1) % m])
        return s

    best_cycle = None
    best_score = -1

    cyc = find_any_cycle(local_adj, n)
    if cyc:
        s = cycle_score(cyc)
        if s > best_score:
            best_score = s
            best_cycle = cyc[:]

    sorted_adj = [sorted(nei, key=lambda x: -x[1]) for nei in local_adj]
    num_starts = min(n, 500 if n > 1000 else n)
    starts = list(range(n))
    if n > num_starts:
        random.shuffle(starts)
        starts = starts[:num_starts]

    for start in starts:
        if time.perf_counter() > deadline:
            break
        for mode in [0, 1]:
            visited = [False] * n
            path = [start]
            visited[start] = True
            score = 0
            curr = start
            while True:
                cand = []
                for j, w in sorted_adj[curr]:
                    if not visited[j]:
                        cand.append((j, w))
                        if len(cand) >= 5:
                            break
                if not cand:
                    break
                if mode == 1 and len(cand) > 1:
                    subset = cand[:min(3, len(cand))]
                    total = sum(w for _, w in subset)
                    r = random.random() * total
                    cum = 0
                    chosen = subset[0]
                    for j, w in subset:
                        cum += w
                        if r <= cum:
                            chosen = (j, w)
                            break
                else:
                    chosen = cand[0]
                j, w = chosen
                score += w
                path.append(j)
                visited[j] = True
                curr = j
                w_close = get_w(curr, start)
                if w_close > 0:
                    cyc = path[:]
                    s = score + w_close
                    if s > best_score:
                        best_score = s
                        best_cycle = cyc

    if best_cycle is not None and len(best_cycle) < n:
        next_arr = [-1] * n
        prev_arr = [-1] * n
        inC = [False] * n
        edge_w = [0] * n
        m = len(best_cycle)
        for i in range(m):
            a = best_cycle[i]
            b = best_cycle[(i + 1) % m]
            next_arr[a] = b
            prev_arr[b] = a
            inC[a] = True
            edge_w[a] = get_w(a, b)

        while True:
            if time.perf_counter() > deadline:
                break
            best_gain = -1
            best_v = -1
            best_a = -1
            for v in range(n):
                if inC[v]:
                    continue
                for b, w_vb in local_adj[v]:
                    if not inC[b]:
                        continue
                    a = prev_arr[b]
                    w_av = get_w(a, v)
                    if w_av < 0:
                        continue
                    w_ab = edge_w[a]
                    gain = w_av + w_vb - w_ab
                    if gain > best_gain:
                        best_gain = gain
                        best_v = v
                        best_a = a
            if best_gain <= 0:
                break
            b = next_arr[best_a]
            next_arr[best_a] = best_v
            prev_arr[best_v] = best_a
            next_arr[best_v] = b
            prev_arr[b] = best_v
            inC[best_v] = True
            edge_w[best_a] = get_w(best_a, best_v)
            edge_w[best_v] = get_w(best_v, b)
            best_score += best_gain

        start = 0
        while start < n and not inC[start]:
            start += 1
        if start < n:
            cyc = []
            curr = start
            for _ in range(n):
                cyc.append(curr)
                curr = next_arr[curr]
                if curr == start or curr == -1:
                    break
            best_cycle = cyc
            best_score = cycle_score(cyc)

    return best_cycle, best_score

def solve_round(k, words):
    start_time = time.perf_counter()
    deadline = start_time + 18.0

    V_max = 26 ** k
    adj = [[] for _ in range(V_max)]
    radj = [[] for _ in range(V_max)]
    best_word = {}
    best_len = {}

    for w in words:
        L = len(w)
        src = 0
        for i in range(k):
            src = src * 26 + (ord(w[i]) - 97)
        dst = 0
        for i in range(k):
            dst = dst * 26 + (ord(w[L - k + i]) - 97)
        key = (src, dst)
        if key not in best_len or L > best_len[key]:
            best_len[key] = L
            best_word[key] = w

    for (u, v), L in best_len.items():
        adj[u].append((v, L))
        radj[v].append((u, L))

    visited = [False] * V_max
    order = []
    for i in range(V_max):
        if not visited[i] and adj[i]:
            stack = [(i, 0)]
            visited[i] = True
            while stack:
                node, state = stack[-1]
                if state == 0:
                    stack[-1] = (node, 1)
                    for nbr, _ in adj[node]:
                        if not visited[nbr]:
                            visited[nbr] = True
                            stack.append((nbr, 0))
                else:
                    order.append(node)
                    stack.pop()

    visited = [False] * V_max
    sccs = []
    for i in reversed(order):
        if not visited[i]:
            stack = [i]
            visited[i] = True
            comp = []
            while stack:
                node = stack.pop()
                comp.append(node)
                for nbr, _ in radj[node]:
                    if not visited[nbr]:
                        visited[nbr] = True
                        stack.append(nbr)
            sccs.append(comp)

    sccs.sort(key=len, reverse=True)

    best_result = []
    best_score = -1

    for (u, v), L in best_len.items():
        if u == v and L > best_score:
            best_score = L
            best_result = [best_word[(u, v)]]

    for comp in sccs:
        if time.perf_counter() > deadline:
            break
        n = len(comp)
        if n == 1:
            continue

        gid_to_lid = {gid: idx for idx, gid in enumerate(comp)}
        local_adj = [[] for _ in range(n)]
        dense = n <= 1000
        if dense:
            W_local = [[-1] * n for _ in range(n)]
            word_local = [[None] * n for _ in range(n)]
        else:
            W_local = {}
            word_local = {}

        for u in comp:
            ui = gid_to_lid[u]
            for v, L in adj[u]:
                if v in gid_to_lid:
                    vi = gid_to_lid[v]
                    local_adj[ui].append((vi, L))
                    if dense:
                        if L > W_local[ui][vi]:
                            W_local[ui][vi] = L
                            word_local[ui][vi] = best_word[(u, v)]
                    else:
                        key = (ui, vi)
                        if key not in W_local or L > W_local[key]:
                            W_local[key] = L
                            word_local[key] = best_word[(u, v)]

        cycle, score = find_best_cycle_in_scc(local_adj, W_local, word_local, n, dense, deadline)
        if cycle and score > best_score:
            out = []
            m = len(cycle)
            for i in range(m):
                a = cycle[i]
                b = cycle[(i + 1) % m]
                if dense:
                    w = word_local[a][b]
                else:
                    w = word_local[(a, b)]
                out.append(w)
            best_score = score
            best_result = out

    return best_result

def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.connect(('localhost', 7474))
    rfile = sock.makefile('rb')
    wfile = sock.makefile('wb')

    wfile.write(botname.encode() + b'\n')
    wfile.flush()

    while True:
        line = rfile.readline()
        if not line:
            break
        line = line.decode().strip()
        if line.startswith('ROUND'):
            parts = line.split()
            k = int(parts[2])
            N = int(parts[3])
            words = []
            for _ in range(N):
                w = rfile.readline().decode().strip()
                words.append(w)
            result = solve_round(k, words)
            for w in result:
                wfile.write(w.encode() + b'\n')
            wfile.write(b'END\n')
            wfile.flush()
        elif line.startswith('END_ROUND'):
            continue
        elif line.startswith('TOURNAMENT_END'):
            break
        elif line.startswith('OK') or line.startswith('INVALID'):
            continue

    rfile.close()
    wfile.close()
    sock.close()

if __name__ == '__main__':
    main()
