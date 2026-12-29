# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# bot author: Claude
import os, sys, socket, time, random


def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.exit(1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())

    buf = bytearray()

    def readline():
        while b'\n' not in buf:
            try:
                data = sock.recv(65536)
            except Exception:
                return None
            if not data:
                return None
            buf.extend(data)
        idx = buf.index(b'\n')
        line = bytes(buf[:idx]).decode('ascii', errors='ignore')
        del buf[:idx + 1]
        return line

    while True:
        line = readline()
        if line is None:
            return
        if line == 'TOURNAMENT_END':
            return
        if line.startswith('ROUND '):
            parts = line.split()
            try:
                k = int(parts[2])
                N = int(parts[3])
            except Exception:
                return
            words = []
            for _ in range(N):
                w = readline()
                if w is None:
                    return
                words.append(w)
            t0 = time.time()
            try:
                wreath = solve(k, words, t0, 17.0)
            except Exception:
                wreath = fallback(k, words)
            if not wreath:
                wreath = fallback(k, words)
            out = '\n'.join(wreath) + '\nEND\n'
            try:
                sock.sendall(out.encode())
            except Exception:
                return
            readline()
            readline()


def fallback(k, words):
    for w in words:
        if w[:k] == w[-k:]:
            return [w]
    # find two words forming A->B->A
    by_fl = {}
    for w in words:
        by_fl[(w[:k], w[-k:])] = w
    for (A, B), w in by_fl.items():
        if A != B and (B, A) in by_fl:
            return [w, by_fl[(B, A)]]
    return [words[0]]


def solve(k, words, t0, budget):
    best_edge = {}
    for w in words:
        A = w[:k]
        B = w[-k:]
        L = len(w)
        key = (A, B)
        cur = best_edge.get(key)
        if cur is None or cur[0] < L:
            best_edge[key] = (L, w)

    adj_out = {}
    for (A, B), (L, _) in best_edge.items():
        adj_out.setdefault(A, []).append((B, L))
    for A in adj_out:
        adj_out[A].sort(key=lambda x: -x[1])

    adj_in = {}
    for (A, B) in best_edge:
        adj_in.setdefault(B, []).append(A)

    node_set = set(adj_out.keys()) | set(adj_in.keys())
    nodes = list(node_set)

    best_path = None
    best_score = 0
    deadline = t0 + budget

    starts = sorted(adj_out.keys(), key=lambda n: -adj_out[n][0][1])

    tried = 0
    max_sys = 400
    for start in starts:
        if time.time() > deadline - 3.0 or tried >= max_sys:
            break
        tried += 1
        path = greedy_cycle(start, adj_out, best_edge, False)
        if path is None:
            continue
        sc = cycle_score(path, best_edge)
        if sc > best_score:
            best_score = sc
            best_path = path

    if best_path is not None:
        t_end = min(deadline - 2.0, time.time() + 4.0)
        best_path = improve(best_path, adj_in, best_edge, t_end)
        best_score = cycle_score(best_path, best_edge)

    while time.time() < deadline - 2.0:
        start = random.choice(nodes)
        path = greedy_cycle(start, adj_out, best_edge, True)
        if path is None:
            continue
        sc = cycle_score(path, best_edge)
        if sc > best_score * 0.7:
            t_end = min(deadline - 1.0, time.time() + 0.6)
            path = improve(path, adj_in, best_edge, t_end)
            sc = cycle_score(path, best_edge)
            if sc > best_score:
                best_score = sc
                best_path = path

    if best_path is not None and time.time() < deadline - 0.5:
        best_path = improve(best_path, adj_in, best_edge, deadline - 0.3)

    if best_path is None:
        return fallback(k, words)

    result = []
    m = len(best_path)
    for i in range(m):
        A = best_path[i]
        B = best_path[(i + 1) % m]
        result.append(best_edge[(A, B)][1])
    return result


def greedy_cycle(start, adj_out, best_edge, randomize):
    path = [start]
    visited = {start}
    while True:
        cur = path[-1]
        opts = adj_out.get(cur, [])
        nb = None
        if randomize:
            cands = [(b, L) for b, L in opts if b not in visited]
            if not cands:
                break
            top = cands[:5]
            total = 0
            for _, L in top:
                total += L
            if total <= 0:
                nb = top[0][0]
            else:
                r = random.uniform(0, total)
                acc = 0
                nb = top[-1][0]
                for b, L in top:
                    acc += L
                    if r <= acc:
                        nb = b
                        break
        else:
            for b, L in opts:
                if b not in visited:
                    nb = b
                    break
            if nb is None:
                break
        path.append(nb)
        visited.add(nb)

    while True:
        if len(path) >= 2:
            if (path[-1], start) in best_edge:
                return path
        else:
            return path if (start, start) in best_edge else None
        removed = path.pop()
        visited.discard(removed)


def improve(path, adj_in, best_edge, deadline):
    nodes_in_cycle = set(path)
    m = len(path)
    next_in = {}
    for i in range(m):
        next_in[path[i]] = path[(i + 1) % m]

    improved = True
    while improved:
        if time.time() > deadline:
            break
        improved = False
        for V, A_list in adj_in.items():
            if V in nodes_in_cycle:
                continue
            best_gain = 0
            best_A = None
            for A in A_list:
                if A not in nodes_in_cycle:
                    continue
                B = next_in[A]
                vb = best_edge.get((V, B))
                if vb is None:
                    continue
                gain = best_edge[(A, V)][0] + vb[0] - best_edge[(A, B)][0]
                if gain > best_gain:
                    best_gain = gain
                    best_A = A
            if best_A is not None:
                B = next_in[best_A]
                next_in[best_A] = V
                next_in[V] = B
                nodes_in_cycle.add(V)
                improved = True
        if time.time() > deadline:
            break

    start = path[0] if path[0] in nodes_in_cycle else next(iter(nodes_in_cycle))
    new_path = [start]
    cur = next_in[start]
    limit = len(nodes_in_cycle) + 2
    cnt = 0
    while cur != start and cnt < limit:
        new_path.append(cur)
        cur = next_in[cur]
        cnt += 1
    return new_path


def cycle_score(path, best_edge):
    s = 0
    m = len(path)
    for i in range(m):
        s += best_edge[(path[i], path[(i + 1) % m])][0]
    return s


if __name__ == '__main__':
    main()
