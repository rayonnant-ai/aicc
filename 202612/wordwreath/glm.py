# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM
import os
import random
import socket
import sys
import time

HOST = "localhost"
PORT = 7474
COMPUTE_BUDGET = 14.5


def build_graph(words, k):
    best_edge = {}
    for w in words:
        key = (w[:k], w[-k:])
        cur = best_edge.get(key)
        if cur is None or len(w) > cur[0]:
            best_edge[key] = (len(w), w)
    out_adj = {}
    for (u, v), (wt, _word) in best_edge.items():
        out_adj.setdefault(u, []).append((wt, v))
    for lst in out_adj.values():
        lst.sort(reverse=True)
    return best_edge, out_adj


def cycle_score(cycle, best_edge):
    m = len(cycle)
    s = 0
    for i in range(m):
        s += best_edge[(cycle[i], cycle[(i + 1) % m])][0]
    return s


def find_any_cycle(best_edge, out_adj):
    # self loop -> m = 1 wreath
    for (u, v) in best_edge:
        if u == v:
            return [u]
    # BFS from the head of each edge back to its tail
    for (u, v) in list(best_edge.keys()):
        prev = {v: None}
        queue = [v]
        qi = 0
        while qi < len(queue):
            cur = queue[qi]
            qi += 1
            if cur == u:
                break
            for _wt, nxt in out_adj.get(cur, ()):
                if nxt not in prev:
                    prev[nxt] = cur
                    queue.append(nxt)
        if u in prev:
            path = []
            cur = u
            while cur is not None:
                path.append(cur)
                cur = prev[cur]
            path.reverse()  # v ... u
            return [u] + path[:-1]
    return None


def construct(start, out_adj, best_edge, rng, rand_prob):
    visited = {start}
    path = [start]
    cur = start
    while True:
        succ = out_adj.get(cur)
        if not succ:
            break
        if rng.random() < rand_prob:
            cands = [v for _wt, v in succ if v not in visited]
            if not cands:
                break
            nxt = cands[rng.randrange(len(cands))]
        else:
            nxt = None
            for _wt, v in succ:
                if v not in visited:
                    nxt = v
                    break
            if nxt is None:
                break
        visited.add(nxt)
        path.append(nxt)
        cur = nxt
    # try to close: longest suffix that forms a cycle
    for i in range(len(path)):
        if (cur, path[i]) in best_edge:
            return path[i:]
    return None


def improve(cycle, out_adj, best_edge, deadline):
    changed = True
    while changed:
        changed = False
        used = set(cycle)
        i = 0
        while i < len(cycle):
            if time.monotonic() > deadline:
                return
            u = cycle[i]
            v = cycle[(i + 1) % len(cycle)]
            base = best_edge[(u, v)][0]
            best_gain = 0
            best_x = None
            for wt, x in out_adj.get(u, ()):
                if x in used:
                    continue
                e2 = best_edge.get((x, v))
                if e2 is None:
                    continue
                gain = wt + e2[0] - base
                if gain > best_gain:
                    best_gain = gain
                    best_x = x
            if best_x is not None:
                cycle.insert(i + 1, best_x)
                used.add(best_x)
                changed = True
            i += 1


def solve(words, k, t0):
    deadline = t0 + COMPUTE_BUDGET
    best_edge, out_adj = build_graph(words, k)

    best_cycle = None
    best_score = -1

    def consider(cyc, improve_time):
        nonlocal best_cycle, best_score
        if cyc is None:
            return
        improve(cyc, out_adj, best_edge,
                min(deadline, time.monotonic() + improve_time))
        s = cycle_score(cyc, best_edge)
        if s > best_score:
            best_score = s
            best_cycle = cyc

    base = find_any_cycle(best_edge, out_adj)
    if base is not None:
        consider(list(base), 4.0)

    rng = random.Random(0xC0FFEE)
    starts = list(out_adj.keys())
    if starts:
        while time.monotonic() < deadline - 0.3:
            start = starts[rng.randrange(len(starts))]
            rand_prob = 0.1 + 0.5 * rng.random()
            cyc = construct(start, out_adj, best_edge, rng, rand_prob)
            if cyc is None:
                continue
            if cycle_score(cyc, best_edge) * 2 < best_score:
                continue
            consider(cyc, 1.5)

    if best_cycle is None:
        # should not happen (round guaranteed solvable); last-ditch fallback
        return [words[0]]
    m = len(best_cycle)
    return [best_edge[(best_cycle[i], best_cycle[(i + 1) % m])][1]
            for i in range(m)]


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    sock = socket.create_connection((HOST, PORT))
    f = sock.makefile("rb")
    sock.sendall((name + "\n").encode())
    while True:
        line = f.readline()
        if not line:
            return
        line = line.decode("ascii", "replace").strip()
        if line == "TOURNAMENT_END":
            return
        if line.startswith("ROUND"):
            parts = line.split()
            k = int(parts[2])
            n = int(parts[3])
            words = []
            for _ in range(n):
                w = f.readline()
                if not w:
                    return
                words.append(w.decode("ascii", "replace").strip())
            t0 = time.monotonic()
            wreath = solve(words, k, t0)
            payload = "\n".join(wreath) + "\nEND\n"
            sock.sendall(payload.encode("ascii"))
            # read the two result lines
            f.readline()
            f.readline()


if __name__ == "__main__":
    main()
