# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: Qwen3.5
import os
import sys
import socket
import time
import random


class LineReader:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def readline(self):
        while True:
            idx = self.buf.find(b"\n")
            if idx != -1:
                line = self.buf[:idx]
                self.buf = self.buf[idx + 1:]
                return line
            chunk = self.sock.recv(65536)
            if not chunk:
                return None
            self.buf += chunk


class WordWreathSolver:
    def __init__(self, k):
        self.k = k
        self.base = 676 if k == 2 else 17576
        self.edge_info = {}
        self.word_set = set()
        self.rng = random.Random(123456789 + k)

        self.adj = []
        self.radj = []
        self.active = []
        self.outdeg = []
        self.vertex_sum = []
        self.all_edges = []
        self.start_order = []
        self.comp = []
        self.comp_size = []
        self.comp_rep = []
        self.comp_order = []

        self.self_loop = None
        self.safe_cycle = None

        self.best_score = -1
        self.best_cycle = None
        self.top_score = []
        self.top_len = []
        self.min_top_len = 50
        self.deadline = 0.0
        self.ear_token = 0

    def add_word(self, w):
        self.word_set.add(w)
        L = len(w)

        if self.k == 2:
            u = (w[0] - 97) * 26 + (w[1] - 97)
            v = (w[-2] - 97) * 26 + (w[-1] - 97)
        else:
            u = (w[0] - 97) * 676 + (w[1] - 97) * 26 + (w[2] - 97)
            v = (w[-3] - 97) * 676 + (w[-2] - 97) * 26 + (w[-1] - 97)

        key = u * self.base + v
        old = self.edge_info.get(key)
        if old is None or L > old[0]:
            self.edge_info[key] = (L, w)

    def solve(self, deadline):
        self.deadline = deadline
        self.best_score = -1
        self.best_cycle = None
        self.top_score = []
        self.top_len = []
        self.min_top_len = 50

        self.build_graph()

        if self.self_loop is not None:
            self.consider([self.self_loop])

        if self.active:
            start = self.start_order[0]
            self.safe_cycle = self.follow_cycle(start)
            if self.safe_cycle:
                self.consider(self.safe_cycle)

            if self.best_cycle is None:
                for s in self.active:
                    cyc = self.follow_cycle(s)
                    if cyc:
                        self.safe_cycle = cyc
                        self.consider(cyc)
                        break

            # Make sure large SCCs get at least one direct candidate.
            for c in self.comp_order[:8]:
                s = self.comp_rep[c]
                if s != -1:
                    cyc = self.follow_cycle(s)
                    if cyc:
                        self.consider(cyc)

        now = time.monotonic()
        if now < deadline - 2.0:
            self.run_follow_cycles(now + 0.4, 80)

        now = time.monotonic()
        if now < deadline - 1.8:
            self.run_dfs_pass(now + 0.5)

        now = time.monotonic()
        if now < deadline - 1.6:
            self.run_matching(now + 1.2)

        now = time.monotonic()
        if now < deadline - 1.3:
            self.run_walks(now + 1.0, 160)

        now = time.monotonic()
        if now < deadline - 1.1:
            self.improve_candidates()

        if self.best_cycle is not None and time.monotonic() < deadline - 0.8:
            improved = self.improve_cycle(self.best_cycle, deadline - 0.6)
            self.consider(improved)

        candidates = []
        if self.best_cycle:
            candidates.append(self.best_cycle)
        if self.safe_cycle:
            candidates.append(self.safe_cycle)
        if self.self_loop:
            candidates.append([self.self_loop])
        for _, edges in self.top_score:
            candidates.append(edges)
        for _, edges in self.top_len:
            candidates.append(edges)

        for cyc in candidates:
            words = [e[3] for e in cyc]
            if self.validate_words(words):
                return words

        # Last-ditch structural fallback.
        for s in self.active:
            cyc = self.follow_cycle(s)
            if cyc:
                words = [e[3] for e in cyc]
                if self.validate_words(words):
                    return words

        return []

    def build_graph(self):
        base = self.base
        edge_info = self.edge_info

        adj_all = [[] for _ in range(base)]
        radj_all = [[] for _ in range(base)]
        self_loop = None

        for key, (w, word) in edge_info.items():
            u = key // base
            v = key % base
            adj_all[u].append((v, w, word))
            radj_all[v].append((u, w, word))
            if u == v and (self_loop is None or w > self_loop[2]):
                self_loop = (u, v, w, word)

        self.self_loop = self_loop

        comp, cid_count = self._scc(adj_all, radj_all)
        self.comp = comp

        adj = [[] for _ in range(base)]
        radj = [[] for _ in range(base)]

        for u in range(base):
            cu = comp[u]
            if cu == -1:
                continue
            for v, w, word in adj_all[u]:
                if comp[v] == cu:
                    adj[u].append((v, w, word))
                    radj[v].append((u, w, word))

        for u in range(base):
            if adj[u]:
                adj[u].sort(key=lambda e: e[1], reverse=True)

        self.adj = adj
        self.radj = radj
        self.active = [u for u in range(base) if adj[u]]

        outdeg = [0] * base
        vertex_sum = [0] * base
        for u in self.active:
            outdeg[u] = len(adj[u])
            s = 0
            for _, w, _ in adj[u]:
                s += w
            vertex_sum[u] = s

        self.outdeg = outdeg
        self.vertex_sum = vertex_sum
        self.start_order = sorted(self.active, key=lambda u: vertex_sum[u], reverse=True)

        all_edges = []
        for u in self.active:
            for v, w, word in adj[u]:
                all_edges.append((w, u, v, word))
        self.all_edges = all_edges

        comp_size = [0] * cid_count
        comp_rep = [-1] * cid_count
        for u in self.active:
            c = comp[u]
            if c >= 0:
                comp_size[c] += 1
                if comp_rep[c] == -1:
                    comp_rep[c] = u

        self.comp_size = comp_size
        self.comp_rep = comp_rep
        self.comp_order = sorted(range(cid_count), key=lambda c: comp_size[c], reverse=True)

    def _scc(self, adj_all, radj_all):
        base = self.base
        vertices = [u for u in range(base) if adj_all[u]]
        visited = bytearray(base)
        order = []

        for s in vertices:
            if visited[s]:
                continue
            visited[s] = 1
            stack = [(s, 0)]
            while stack:
                u, i = stack[-1]
                if i < len(adj_all[u]):
                    v = adj_all[u][i][0]
                    stack[-1] = (u, i + 1)
                    if not visited[v]:
                        visited[v] = 1
                        stack.append((v, 0))
                else:
                    order.append(u)
                    stack.pop()

        comp = [-1] * base
        cid = 0
        for s in reversed(order):
            if comp[s] == -1:
                comp[s] = cid
                stack = [s]
                while stack:
                    u = stack.pop()
                    for p, _, _ in radj_all[u]:
                        if comp[p] == -1:
                            comp[p] = cid
                            stack.append(p)
                cid += 1

        return comp, cid

    def consider(self, edges, score=None):
        if not edges:
            return

        if score is None:
            score = 0
            for e in edges:
                score += e[2]

        if score <= 0:
            return

        if score > self.best_score:
            self.best_score = score
            self.best_cycle = edges.copy()

        if len(self.top_score) < 8 or score > self.top_score[-1][0]:
            self.top_score.append((score, edges.copy()))
            self.top_score.sort(key=lambda x: x[0], reverse=True)
            if len(self.top_score) > 8:
                self.top_score.pop()

        l = len(edges)
        if len(self.top_len) < 4 or l > self.top_len[-1][0]:
            self.top_len.append((l, edges.copy()))
            self.top_len.sort(key=lambda x: x[0], reverse=True)
            if len(self.top_len) > 4:
                self.top_len.pop()

        if len(self.top_len) == 4:
            self.min_top_len = self.top_len[-1][0]
        else:
            self.min_top_len = 50

    def follow_cycle(self, start):
        adj = self.adj
        pos = {}
        path = []
        edges = []
        u = start

        while u not in pos:
            if not adj[u]:
                return None
            pos[u] = len(path)
            path.append(u)
            v, w, word = adj[u][0]
            edges.append((u, v, w, word))
            u = v

        idx = pos[u]
        return edges[idx:]

    def _selected_starts(self, max_starts):
        starts = []
        seen = set()

        for c in self.comp_order[:20]:
            u = self.comp_rep[c]
            if u != -1 and u not in seen:
                seen.add(u)
                starts.append(u)
                if len(starts) >= max_starts:
                    return starts[:max_starts]

        for u in self.start_order:
            if u not in seen:
                seen.add(u)
                starts.append(u)
                if len(starts) >= max_starts:
                    break

        return starts[:max_starts]

    def run_follow_cycles(self, stop_time, max_starts=80):
        for s in self._selected_starts(max_starts):
            if time.monotonic() > stop_time:
                break
            cyc = self.follow_cycle(s)
            if cyc:
                self.consider(cyc)

    def run_dfs_pass(self, stop_time):
        adj = self.adj
        base = self.base
        color = bytearray(base)
        pos = [-1] * base

        for s in self.start_order:
            if time.monotonic() > stop_time:
                break
            if color[s]:
                continue

            color[s] = 1
            pos[s] = 0
            path_vertices = [s]
            path_edges = []
            prefix = [0]
            stack = [(s, 0)]

            while stack:
                if time.monotonic() > stop_time:
                    return

                u, i = stack[-1]
                if i < len(adj[u]):
                    v, w, word = adj[u][i]
                    stack[-1] = (u, i + 1)

                    if color[v] == 0:
                        color[v] = 1
                        pos[v] = len(path_vertices)
                        path_vertices.append(v)
                        path_edges.append((u, v, w, word))
                        prefix.append(prefix[-1] + w)
                        stack.append((v, 0))
                    elif color[v] == 1:
                        idx = pos[v]
                        score = prefix[-1] - prefix[idx] + w
                        if score > self.best_score:
                            cyc = path_edges[idx:] + [(u, v, w, word)]
                            self.consider(cyc, score)
                else:
                    color[u] = 2
                    stack.pop()
                    pos[u] = -1
                    if path_vertices and path_vertices[-1] == u:
                        path_vertices.pop()
                        prefix.pop()
                        if path_edges:
                            path_edges.pop()

    def run_matching(self, stop_time):
        edges = self.all_edges
        if not edges:
            return

        order = sorted(edges, key=lambda e: (-e[0], e[1], e[2]))
        self.matching_variant(order, stop_time)

        if time.monotonic() > stop_time:
            return

        order = edges[:]
        self.rng.shuffle(order)
        order.sort(key=lambda e: -e[0])
        self.matching_variant(order, stop_time)

        if time.monotonic() > stop_time:
            return

        order = sorted(edges, key=lambda e: (-e[0], -self.outdeg[e[1]], -self.outdeg[e[2]]))
        self.matching_variant(order, stop_time)

    def matching_variant(self, order, stop_time):
        if time.monotonic() > stop_time:
            return

        base = self.base
        out = [-1] * base
        inn = [-1] * base
        sel_w = [0] * base
        sel_word = [None] * base

        for w, u, v, word in order:
            if out[u] == -1 and inn[v] == -1:
                out[u] = v
                inn[v] = u
                sel_w[u] = w
                sel_word[u] = word

        state = bytearray(base)

        for s in self.active:
            if time.monotonic() > stop_time:
                break
            if out[s] == -1 or state[s]:
                continue

            cur = s
            path = []
            local = {}

            while cur != -1 and state[cur] == 0 and out[cur] != -1:
                if cur in local:
                    idx = local[cur]
                    cyc = []
                    score = 0
                    for x in path[idx:]:
                        y = out[x]
                        w = sel_w[x]
                        word = sel_word[x]
                        cyc.append((x, y, w, word))
                        score += w
                    self.consider(cyc, score)
                    break

                local[cur] = len(path)
                path.append(cur)
                cur = out[cur]

            for x in path:
                state[x] = 1

    def run_walks(self, stop_time, max_starts=160):
        starts = self._selected_starts(max_starts)

        for start in starts:
            if time.monotonic() > stop_time:
                break

            path_vertices = []
            path_edges = []
            prefix = [0]
            pos = {}
            u = start

            for _ in range(len(self.active) + 1):
                if time.monotonic() > stop_time:
                    break
                if u in pos:
                    break

                pos[u] = len(path_vertices)
                path_vertices.append(u)

                best_next = None
                best_key = (-1, -1)

                for v, w, word in self.adj[u]:
                    if v in pos:
                        idx = pos[v]
                        score = prefix[-1] - prefix[idx] + w
                        cycle_len = len(path_vertices) - idx
                        if score > self.best_score or cycle_len > self.min_top_len:
                            cyc = path_edges[idx:] + [(u, v, w, word)]
                            self.consider(cyc, score)
                    else:
                        key = (w, self.outdeg[v])
                        if key > best_key:
                            best_key = key
                            best_next = (v, w, word)

                if best_next is None:
                    break

                v, w, word = best_next
                path_edges.append((u, v, w, word))
                prefix.append(prefix[-1] + w)
                u = v

    def improve_candidates(self):
        candidates = []

        if self.best_cycle:
            candidates.append((self.best_score, self.best_cycle))

        for score, edges in self.top_score:
            candidates.append((score, edges))

        for _, edges in self.top_len:
            score = 0
            for e in edges:
                score += e[2]
            candidates.append((score, edges))

        candidates.sort(key=lambda x: x[0], reverse=True)

        seen = set()
        uniq = []
        for score, edges in candidates:
            if not edges:
                continue
            sig = (len(edges), edges[0][0], edges[0][1], score)
            if sig in seen:
                continue
            seen.add(sig)
            uniq.append(edges)

        for idx, edges in enumerate(uniq[:5]):
            if time.monotonic() > self.deadline - 1.5:
                break

            if idx == 0:
                alloc = max(3.0, (self.deadline - time.monotonic() - 1.0) * 0.5)
            else:
                alloc = 2.0

            stop = min(self.deadline - 1.0, time.monotonic() + alloc)
            improved = self.improve_cycle(edges, stop)
            self.consider(improved)

    def improve_cycle(self, edges, stop_time):
        if not edges or not self.validate_edges(edges):
            return edges

        verts = [e[0] for e in edges]
        words = [e[3] for e in edges]
        weights = [e[2] for e in edges]

        mark = [0] * self.base
        self.ear_token = 0

        while time.monotonic() < stop_time:
            pos = [-1] * self.base
            for i, v in enumerate(verts):
                pos[v] = i

            ops = self.find_batch_single_insertions(verts, weights, pos, stop_time)
            if ops:
                self.apply_batch_insertions(verts, words, weights, ops)
                continue

            if time.monotonic() >= stop_time - 0.25:
                break

            step_budget = min(100000, max(3000, len(verts) * 5))
            ear, gain = self.greedy_ear_search(verts, weights, pos, stop_time, mark, step_budget)
            if ear:
                verts, words, weights = self.apply_ear(verts, words, weights, pos, ear)
                continue

            break

        m = len(verts)
        return [(verts[i], verts[(i + 1) % m], weights[i], words[i]) for i in range(m)]

    def find_batch_single_insertions(self, verts, weights, pos, stop_time):
        adj = self.adj
        radj = self.radj
        edge_info = self.edge_info
        base = self.base
        m = len(verts)

        candidates = []

        for i, u in enumerate(verts):
            if time.monotonic() > stop_time:
                break

            s = verts[(i + 1) % m]
            cur_w = weights[i]
            local_gain = 0
            local_op = None

            if len(adj[u]) <= len(radj[s]):
                for x, wux, wordux in adj[u]:
                    if pos[x] != -1:
                        continue
                    info = edge_info.get(x * base + s)
                    if info is not None:
                        gain = wux + info[0] - cur_w
                        if gain > local_gain:
                            local_gain = gain
                            local_op = (i, x, wordux, info[1], wux, info[0])
            else:
                for x, wxs, wordxs in radj[s]:
                    if pos[x] != -1:
                        continue
                    info = edge_info.get(u * base + x)
                    if info is not None:
                        gain = info[0] + wxs - cur_w
                        if gain > local_gain:
                            local_gain = gain
                            local_op = (i, x, info[1], wordxs, info[0], wxs)

            if local_op is not None:
                candidates.append((local_gain,) + local_op)

        if not candidates:
            return []

        candidates.sort(key=lambda t: t[0], reverse=True)
        used = set()
        ops = []

        for cand in candidates:
            i = cand[1]
            x = cand[2]
            if x in used:
                continue
            used.add(x)
            ops.append(cand[1:])

        ops.sort(key=lambda op: op[0], reverse=True)
        return ops

    def apply_batch_insertions(self, verts, words, weights, ops):
        for i, x, word1, word2, w1, w2 in ops:
            verts.insert(i + 1, x)
            words[i] = word1
            weights[i] = w1
            words.insert(i + 1, word2)
            weights.insert(i + 1, w2)

    def greedy_ear_search(self, verts, weights, pos, stop_time, mark, step_budget):
        m = len(verts)
        if m == 0:
            return None, 0

        prefix = [0] * (m + 1)
        for i, w in enumerate(weights):
            prefix[i + 1] = prefix[i] + w
        total = prefix[m]

        best_gain = 0
        best_ear = None
        steps_used = 0

        offset = self.rng.randrange(m) if m > 1 else 0

        for count in range(m):
            if time.monotonic() > stop_time or steps_used >= step_budget:
                break

            i = (offset + count) % m
            self.ear_token += 1
            token = self.ear_token

            u = verts[i]
            cur = u
            weight = 0
            outside = []
            pwords = []
            pweights = []

            while steps_used < step_budget and time.monotonic() < stop_time:
                best_next = None
                best_key = (-1, -1)

                for v, w, word in self.adj[cur]:
                    p = pos[v]
                    if p != -1:
                        if p == i:
                            if not outside:
                                continue
                            seg = total
                        else:
                            if i < p:
                                seg = prefix[p] - prefix[i]
                            else:
                                seg = total - (prefix[i] - prefix[p])

                        pw = weight + w
                        gain = pw - seg
                        if gain > best_gain:
                            best_gain = gain
                            best_ear = (i, p, outside.copy(), pwords + [word], pweights + [w])
                    else:
                        if mark[v] == token:
                            continue
                        key = (w, self.outdeg[v])
                        if key > best_key:
                            best_key = key
                            best_next = (v, w, word)

                if best_next is None:
                    break

                v, w, word = best_next
                mark[v] = token
                outside.append(v)
                pwords.append(word)
                pweights.append(w)
                weight += w
                cur = v
                steps_used += 1

        return best_ear, best_gain

    def apply_ear(self, verts, words, weights, pos, ear):
        i, p, outside, path_words, path_weights = ear
        m = len(verts)
        u = verts[i]
        v = verts[p]

        if i == p:
            new_verts = [u] + outside
            new_words = list(path_words)
            new_weights = list(path_weights)
            return new_verts, new_words, new_weights

        new_verts = [u] + outside + [v]
        new_words = list(path_words)
        new_weights = list(path_weights)

        cur = v
        for _ in range(m + 5):
            idx = pos[cur]
            nxt = verts[(idx + 1) % m]
            if nxt == u:
                new_words.append(words[idx])
                new_weights.append(weights[idx])
                break
            new_verts.append(nxt)
            new_words.append(words[idx])
            new_weights.append(weights[idx])
            cur = nxt

        return new_verts, new_words, new_weights

    def validate_edges(self, edges):
        if not edges:
            return False

        seen = set()
        first = edges[0][0]
        prev = None

        for i, (u, v, _, _) in enumerate(edges):
            if u in seen:
                return False
            seen.add(u)
            if i > 0 and prev != u:
                return False
            prev = v

        return prev == first

    def validate_words(self, words):
        if not words:
            return False

        seen_words = set()
        seen_joints = set()
        first_first = words[0][:self.k]
        prev_last = None

        for i, w in enumerate(words):
            if w in seen_words:
                return False
            seen_words.add(w)

            if w not in self.word_set:
                return False

            first = w[:self.k]
            last = w[-self.k:]

            if i > 0 and prev_last != first:
                return False

            if last in seen_joints:
                return False
            seen_joints.add(last)
            prev_last = last

        return prev_last == first_first


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)

    if len(name) > 32:
        sys.exit(1)

    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
    for ch in name:
        if ch not in allowed:
            sys.exit(1)

    try:
        sock = socket.create_connection(("localhost", 7474))
    except OSError:
        sys.exit(1)

    reader = LineReader(sock)

    try:
        sock.sendall(name.encode("ascii") + b"\n")
    except OSError:
        sys.exit(1)

    while True:
        line = reader.readline()
        if line is None:
            break

        if line == b"TOURNAMENT_END":
            break

        if not line.startswith(b"ROUND "):
            continue

        parts = line.split()
        if len(parts) != 4:
            break

        try:
            round_num = int(parts[1])
            k = int(parts[2])
            n = int(parts[3])
        except ValueError:
            break

        solver = WordWreathSolver(k)
        ok = True

        for _ in range(n):
            w = reader.readline()
            if w is None:
                ok = False
                break
            solver.add_word(w)

        if not ok:
            break

        deadline = time.monotonic() + 18.0
        submission = solver.solve(deadline)

        if submission:
            payload = b"\n".join(submission) + b"\nEND\n"
        else:
            payload = b"END\n"

        try:
            sock.sendall(payload)
        except OSError:
            break

        res = reader.readline()
        end_round = reader.readline()
        if res is None or end_round is None:
            break

    try:
        sock.close()
    except OSError:
        pass


if __name__ == "__main__":
    main()
