# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI ChatGPT

import os
import sys
import time
import socket
import random
from collections import deque

sys.setrecursionlimit(100000)


def code_first(word, k):
    if k == 2:
        return (ord(word[0]) - 97) * 26 + (ord(word[1]) - 97)
    return ((ord(word[0]) - 97) * 26 + (ord(word[1]) - 97)) * 26 + (ord(word[2]) - 97)


def code_last(word, k):
    n = len(word)
    if k == 2:
        return (ord(word[n - 2]) - 97) * 26 + (ord(word[n - 1]) - 97)
    return ((ord(word[n - 3]) - 97) * 26 + (ord(word[n - 2]) - 97)) * 26 + (ord(word[n - 1]) - 97)


class RoundSolver:
    def __init__(self, k, input_words, round_num, start_time, deadline):
        self.k = k
        self.round_num = round_num
        self.start_time = start_time
        self.deadline = deadline
        self.V = 26 ** k

        pair_data = {}
        V = self.V
        for word in input_words:
            u = code_first(word, k)
            v = code_last(word, k)
            w = len(word)
            key = u * V + v
            old = pair_data.get(key)
            if old is None or w > old[0]:
                pair_data[key] = (w, word, u, v)

        self.tails = []
        self.heads = []
        self.weights = []
        self.edge_words = []
        self.pair_edge = {}
        self.out = [[] for _ in range(V)]
        self.inn = [[] for _ in range(V)]
        active_flag = bytearray(V)
        self.active = []

        for key, (w, word, u, v) in pair_data.items():
            eid = len(self.tails)
            self.tails.append(u)
            self.heads.append(v)
            self.weights.append(w)
            self.edge_words.append(word)
            self.pair_edge[key] = eid
            self.out[u].append(eid)
            self.inn[v].append(eid)
            if not active_flag[u]:
                active_flag[u] = 1
                self.active.append(u)
            if not active_flag[v]:
                active_flag[v] = 1
                self.active.append(v)

        for u in self.active:
            self.out[u].sort(key=lambda e: self.weights[e], reverse=True)
            self.inn[u].sort(key=lambda e: self.weights[e], reverse=True)

        if self.V <= 1000:
            lookup = [-1] * (self.V * self.V)
            for key, eid in self.pair_edge.items():
                lookup[key] = eid
            self.lookup = lookup
        else:
            self.lookup = None

        self.comp = []
        self.comp_sizes = []
        self.comp_cyclic = []
        self.cyclic_vertices = []
        self.priority_starts = []
        self.compute_scc()

        self.best_score = -1
        self.best_edges = []
        self.candidates = []
        self.max_candidates = 10

        self.walk_mark = [0] * self.V
        self.walk_pos = [-1] * self.V
        self.walk_token = 0
        self.rnd = random.Random(1000003 + round_num * 9176 + len(input_words) * 37 + k)

    def edge_lookup(self, u, v):
        key = u * self.V + v
        if self.lookup is not None:
            return self.lookup[key]
        return self.pair_edge.get(key, -1)

    def compute_scc(self):
        V = self.V
        out = self.out
        inn = self.inn
        heads = self.heads
        tails = self.tails

        visited = bytearray(V)
        order = []

        for s in self.active:
            if visited[s]:
                continue
            visited[s] = 1
            stack = [(s, 0)]
            while stack:
                u, idx = stack[-1]
                if idx < len(out[u]):
                    e = out[u][idx]
                    stack[-1] = (u, idx + 1)
                    v = heads[e]
                    if not visited[v]:
                        visited[v] = 1
                        stack.append((v, 0))
                else:
                    order.append(u)
                    stack.pop()

        comp = [-1] * V
        sizes = []
        cid = 0
        for s in reversed(order):
            if comp[s] >= 0:
                continue
            stack = [s]
            comp[s] = cid
            size = 0
            while stack:
                u = stack.pop()
                size += 1
                for e in inn[u]:
                    v = tails[e]
                    if comp[v] < 0:
                        comp[v] = cid
                        stack.append(v)
            sizes.append(size)
            cid += 1

        cyclic = [sz > 1 for sz in sizes]
        for e, u in enumerate(tails):
            if u == heads[e] and comp[u] >= 0:
                cyclic[comp[u]] = True

        self.comp = comp
        self.comp_sizes = sizes
        self.comp_cyclic = cyclic
        self.cyclic_vertices = [u for u in self.active if comp[u] >= 0 and cyclic[comp[u]]]
        self.priority_starts = sorted(
            self.cyclic_vertices,
            key=lambda u: (sizes[comp[u]], len(out[u]), self.weights[out[u][0]] if out[u] else 0),
            reverse=True,
        )

    def score_edges(self, edges):
        weights = self.weights
        return sum(weights[e] for e in edges)

    def add_candidate(self, score, edges):
        if not edges:
            return
        edge_list = list(edges)
        if score > self.best_score:
            self.best_score = score
            self.best_edges = edge_list
        if len(self.candidates) < self.max_candidates or score > self.candidates[-1][0]:
            self.candidates.append((score, edge_list.copy()))
            self.candidates.sort(key=lambda x: x[0], reverse=True)
            if len(self.candidates) > self.max_candidates:
                del self.candidates[self.max_candidates:]

    def find_initial_cycles(self):
        V = self.V
        tails = self.tails
        heads = self.heads
        weights = self.weights
        lookup = self.lookup
        pair_get = self.pair_edge.get

        for e, u in enumerate(tails):
            v = heads[e]
            if u == v:
                self.add_candidate(weights[e], [e])
            else:
                key = v * V + u
                r = lookup[key] if lookup is not None else pair_get(key, -1)
                if r >= 0 and e < r:
                    self.add_candidate(weights[e] + weights[r], [e, r])

        comp = self.comp
        comp_cyclic = self.comp_cyclic
        if not comp_cyclic:
            return

        rep = [-1] * len(comp_cyclic)
        for e, u in enumerate(tails):
            c = comp[u]
            if c >= 0 and comp_cyclic[c] and comp[heads[e]] == c and rep[c] < 0:
                rep[c] = e

        comps = [c for c in range(len(comp_cyclic)) if comp_cyclic[c] and rep[c] >= 0]
        comps.sort(key=lambda c: self.comp_sizes[c], reverse=True)

        seen = [0] * self.V
        parent = [-1] * self.V
        token = 0
        out = self.out
        dq = deque()

        for c in comps:
            if time.perf_counter() > self.deadline:
                break
            e0 = rep[c]
            u = tails[e0]
            v = heads[e0]
            if u == v:
                self.add_candidate(weights[e0], [e0])
                continue

            token += 1
            dq.clear()
            dq.append(v)
            seen[v] = token
            parent[v] = -2
            found = False

            while dq:
                x = dq.popleft()
                if x == u:
                    found = True
                    break
                for e in out[x]:
                    y = heads[e]
                    if comp[y] == c and seen[y] != token:
                        seen[y] = token
                        parent[y] = e
                        dq.append(y)

            if not found:
                continue

            rev_path = []
            cur = u
            while cur != v:
                pe = parent[cur]
                if pe < 0:
                    rev_path = []
                    break
                rev_path.append(pe)
                cur = tails[pe]
            if rev_path or cur == v:
                path = list(reversed(rev_path))
                cycle = [e0] + path
                self.add_candidate(self.score_edges(cycle), cycle)

    def random_walk_until(self, deadline):
        if not self.cyclic_vertices:
            return

        out = self.out
        heads = self.heads
        weights = self.weights
        comp = self.comp
        comp_cyclic = self.comp_cyclic
        mark = self.walk_mark
        pos = self.walk_pos
        rnd = self.rnd
        priority = self.priority_starts
        vertices = self.cyclic_vertices
        attempt = 0

        while time.perf_counter() < deadline:
            self.walk_token += 1
            token = self.walk_token
            if attempt < len(priority):
                start = priority[attempt]
            else:
                start = vertices[rnd.randrange(len(vertices))]
            attempt += 1

            c = comp[start]
            if c < 0 or not comp_cyclic[c]:
                continue

            path_vertices = [start]
            path_edges = []
            prefix = [0]
            mark[start] = token
            pos[start] = 0
            cur = start
            steps = 0

            while True:
                if (steps & 63) == 0 and time.perf_counter() >= deadline:
                    break
                steps += 1
                unvisited = []
                pref = prefix[-1]

                for e in out[cur]:
                    h = heads[e]
                    if comp[h] != c:
                        continue
                    if mark[h] == token:
                        i = pos[h]
                        sc = pref - prefix[i] + weights[e]
                        threshold = self.candidates[-1][0] if len(self.candidates) >= self.max_candidates else -1
                        if sc > self.best_score or sc > threshold:
                            cyc = path_edges[i:] + [e]
                            self.add_candidate(sc, cyc)
                    else:
                        unvisited.append(e)

                if not unvisited:
                    break

                r = rnd.random()
                if len(unvisited) == 1 or r < 0.65:
                    e = unvisited[0]
                elif r < 0.90:
                    topn = min(8, len(unvisited))
                    e = unvisited[rnd.randrange(topn)]
                else:
                    e = unvisited[rnd.randrange(len(unvisited))]

                nxt = heads[e]
                path_edges.append(e)
                prefix.append(pref + weights[e])
                cur = nxt
                path_vertices.append(cur)
                mark[cur] = token
                pos[cur] = len(path_vertices) - 1

    def expand_single_insert(self, cycle_edges, deadline):
        cycle_edges = list(cycle_edges)
        if not cycle_edges:
            return cycle_edges

        V = self.V
        active = self.active
        inn = self.inn
        heads = self.heads
        tails = self.tails
        weights = self.weights
        lookup = self.lookup
        pair_get = self.pair_edge.get
        passes = 0

        while time.perf_counter() < deadline and passes < 32 and len(cycle_edges) < V:
            m = len(cycle_edges)
            pos = [-1] * V
            for i, e in enumerate(cycle_edges):
                pos[tails[e]] = i

            best_gain = [0] * m
            best_e1 = [-1] * m
            best_e2 = [-1] * m
            any_found = False

            for idx, x in enumerate(active):
                if (idx & 255) == 0 and time.perf_counter() >= deadline:
                    break
                if pos[x] >= 0:
                    continue

                local_gain = 0
                local_i = -1
                local_e1 = -1
                local_e2 = -1

                for e1 in inn[x]:
                    u = tails[e1]
                    i = pos[u]
                    if i < 0:
                        continue
                    v = heads[cycle_edges[i]]
                    key = x * V + v
                    e2 = lookup[key] if lookup is not None else pair_get(key, -1)
                    if e2 < 0:
                        continue
                    gain = weights[e1] + weights[e2] - weights[cycle_edges[i]]
                    if gain > local_gain:
                        local_gain = gain
                        local_i = i
                        local_e1 = e1
                        local_e2 = e2

                if local_gain > 0 and local_gain > best_gain[local_i]:
                    best_gain[local_i] = local_gain
                    best_e1[local_i] = local_e1
                    best_e2[local_i] = local_e2
                    any_found = True

            if not any_found:
                break

            new_edges = []
            inserted = 0
            for i, e in enumerate(cycle_edges):
                if best_gain[i] > 0:
                    new_edges.append(best_e1[i])
                    new_edges.append(best_e2[i])
                    inserted += 1
                else:
                    new_edges.append(e)

            if inserted == 0:
                break
            cycle_edges = new_edges
            passes += 1

        return cycle_edges

    def find_detour(self, u, target, old_edge, in_cycle, deadline, max_depth, beam_width, edge_scan):
        V = self.V
        out = self.out
        heads = self.heads
        weights = self.weights
        lookup = self.lookup
        pair_get = self.pair_edge.get
        old_weight = weights[old_edge]

        best_gain = 0
        best_path = None
        states = [(u, (), 0, ())]

        while states and time.perf_counter() < deadline:
            new_states = []
            for cur, path, score, used in states:
                key = cur * V + target
                close_e = lookup[key] if lookup is not None else pair_get(key, -1)
                if close_e >= 0 and len(path) >= 1:
                    sc = score + weights[close_e]
                    gain = sc - old_weight
                    if gain > best_gain:
                        best_gain = gain
                        best_path = path + (close_e,)

                if len(path) + 1 >= max_depth:
                    continue

                scanned = 0
                for e in out[cur]:
                    h = heads[e]
                    if h == target:
                        continue
                    if in_cycle[h]:
                        continue
                    if h in used:
                        continue
                    new_states.append((h, path + (e,), score + weights[e], used + (h,)))
                    scanned += 1
                    if scanned >= edge_scan:
                        break

            if not new_states:
                break
            if len(new_states) > beam_width:
                new_states.sort(key=lambda s: s[2], reverse=True)
                del new_states[beam_width:]
            states = new_states

        if best_gain > 0:
            return list(best_path), best_gain
        return None, 0

    def expand_detours(self, cycle_edges, deadline):
        cycle_edges = list(cycle_edges)
        if not cycle_edges:
            return cycle_edges

        if self.k == 2:
            max_depth = 4
            beam_width = 14
            edge_scan = 10
        else:
            max_depth = 8
            beam_width = 24
            edge_scan = 20

        V = self.V
        tails = self.tails
        heads = self.heads
        weights = self.weights
        passes = 0

        while time.perf_counter() < deadline and len(cycle_edges) < V and passes < 200:
            m = len(cycle_edges)
            in_cycle = bytearray(V)
            for e in cycle_edges:
                in_cycle[tails[e]] = 1

            order = list(range(m))
            order.sort(key=lambda i: weights[cycle_edges[i]])

            improved = False
            for count, i in enumerate(order):
                if (count & 31) == 0 and time.perf_counter() >= deadline:
                    break
                old_e = cycle_edges[i]
                u = tails[old_e]
                target = heads[old_e]
                path, gain = self.find_detour(
                    u, target, old_e, in_cycle, deadline, max_depth, beam_width, edge_scan
                )
                if path:
                    cycle_edges = cycle_edges[:i] + path + cycle_edges[i + 1:]
                    improved = True
                    passes += 1
                    break

            if not improved:
                break

        return cycle_edges

    def run(self):
        self.find_initial_cycles()

        if not self.best_edges and self.tails:
            for e, u in enumerate(self.tails):
                if u == self.heads[e]:
                    self.add_candidate(self.weights[e], [e])
                    break

        now = time.perf_counter()
        first_walk = min(self.deadline, now + (2.8 if self.k == 2 else 4.2))
        self.random_walk_until(first_walk)

        snapshot = [edges for _, edges in self.candidates[:5]]
        for edges in snapshot:
            if time.perf_counter() >= self.deadline:
                break
            d1 = min(self.deadline, time.perf_counter() + (2.2 if self.k == 2 else 3.0))
            expanded = self.expand_single_insert(edges, d1)
            self.add_candidate(self.score_edges(expanded), expanded)

            if time.perf_counter() >= self.deadline:
                break
            d2 = min(self.deadline, time.perf_counter() + (1.8 if self.k == 2 else 2.8))
            expanded = self.expand_detours(expanded, d2)
            self.add_candidate(self.score_edges(expanded), expanded)

            if time.perf_counter() >= self.deadline:
                break
            d3 = min(self.deadline, time.perf_counter() + 0.8)
            expanded = self.expand_single_insert(expanded, d3)
            self.add_candidate(self.score_edges(expanded), expanded)

        no_improve_since = time.perf_counter()
        while time.perf_counter() < self.deadline:
            before = self.best_score
            self.random_walk_until(min(self.deadline, time.perf_counter() + 0.75))

            if self.best_score > before:
                no_improve_since = time.perf_counter()
                expanded = self.expand_single_insert(
                    self.best_edges, min(self.deadline, time.perf_counter() + 1.0)
                )
                self.add_candidate(self.score_edges(expanded), expanded)
            else:
                expanded = self.expand_detours(
                    self.best_edges, min(self.deadline, time.perf_counter() + 0.75)
                )
                self.add_candidate(self.score_edges(expanded), expanded)
                if self.best_score > before:
                    no_improve_since = time.perf_counter()

            spent = time.perf_counter() - self.start_time
            stall = time.perf_counter() - no_improve_since
            if spent > (7.0 if self.k == 2 else 9.0) and stall > (2.0 if self.k == 2 else 3.0):
                break

        return [self.edge_words[e] for e in self.best_edges]


def emergency_solution(k, input_words):
    V = 26 ** k
    pair_data = {}
    for word in input_words:
        u = code_first(word, k)
        v = code_last(word, k)
        w = len(word)
        key = u * V + v
        old = pair_data.get(key)
        if old is None or w > old[0]:
            pair_data[key] = (w, word, u, v)

    tails = []
    heads = []
    edge_words = []
    out = [[] for _ in range(V)]
    active_flag = bytearray(V)
    active = []

    for w, word, u, v in pair_data.values():
        e = len(tails)
        tails.append(u)
        heads.append(v)
        edge_words.append(word)
        out[u].append(e)
        if not active_flag[u]:
            active_flag[u] = 1
            active.append(u)
        if not active_flag[v]:
            active_flag[v] = 1
            active.append(v)

    color = [0] * V
    pos = [-1] * V
    parent = [-1] * V
    stack_vertices = []

    def dfs(u):
        color[u] = 1
        pos[u] = len(stack_vertices)
        stack_vertices.append(u)
        for e in out[u]:
            v = heads[e]
            if color[v] == 0:
                parent[v] = e
                res = dfs(v)
                if res is not None:
                    return res
            elif color[v] == 1:
                p = pos[v]
                cyc = []
                for idx in range(p + 1, len(stack_vertices)):
                    cyc.append(parent[stack_vertices[idx]])
                cyc.append(e)
                return cyc
        stack_vertices.pop()
        pos[u] = -1
        color[u] = 2
        return None

    for s in active:
        if color[s] == 0:
            res = dfs(s)
            if res:
                return [edge_words[e] for e in res]

    for e, u in enumerate(tails):
        if u == heads[e]:
            return [edge_words[e]]

    return [input_words[0]] if input_words else []


def solve_round(k, words, round_num, start_time):
    deadline = start_time + 18.0
    solver = RoundSolver(k, words, round_num, start_time, deadline)
    result = solver.run()
    if result:
        return result
    return emergency_solution(k, words)


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        raise SystemExit(1)

    sock = socket.create_connection(("localhost", 7474))
    try:
        sock.sendall(botname.encode("ascii") + b"\n")
        rf = sock.makefile("rb")

        while True:
            line_b = rf.readline()
            if not line_b:
                break
            if not line_b.endswith(b"\n"):
                break
            line = line_b[:-1].decode("ascii")

            if line == "TOURNAMENT_END":
                break

            if not line.startswith("ROUND "):
                continue

            parts = line.split()
            if len(parts) != 4:
                break
            round_num = int(parts[1])
            k = int(parts[2])
            n = int(parts[3])

            words = []
            for _ in range(n):
                wb = rf.readline()
                if not wb:
                    return
                words.append(wb[:-1].decode("ascii"))

            start_time = time.perf_counter()
            try:
                wreath = solve_round(k, words, round_num, start_time)
            except Exception:
                wreath = emergency_solution(k, words)

            if not wreath:
                wreath = emergency_solution(k, words)

            data = "".join(w + "\n" for w in wreath) + "END\n"
            sock.sendall(data.encode("ascii"))

            res1 = rf.readline()
            if not res1:
                break
            res2 = rf.readline()
            if not res2:
                break
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
