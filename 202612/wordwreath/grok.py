# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Grok 4 (xAI)
import os
import random
import socket
import sys
import time
from collections import deque

BUDGET = 16.6


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(("localhost", 7474))
    except OSError:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode("ascii") + b"\n")
    except (OSError, UnicodeEncodeError):
        try:
            sock.close()
        except OSError:
            pass
        sys.exit(1)
    rfile = sock.makefile("rb")
    try:
        play(sock, rfile)
    finally:
        try:
            rfile.close()
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass


def read_line(rfile):
    line = rfile.readline()
    if not line:
        return None
    if line.endswith(b"\n"):
        line = line[:-1]
    try:
        return line.decode("ascii")
    except UnicodeDecodeError:
        return None


def is_valid(k, wordset, wreath):
    m = len(wreath)
    if m < 1 or len(set(wreath)) != m:
        return False
    joints = []
    prev = None
    for w in wreath:
        if w not in wordset or len(w) <= k:
            return False
        if prev is not None and prev[-k:] != w[:k]:
            return False
        joints.append(w[-k:])
        prev = w
    if wreath[-1][-k:] != wreath[0][:k]:
        return False
    if len(set(joints)) != m:
        return False
    return True


def simple_fallback(k, words):
    id_of = {}

    def gid(s):
        i = id_of.get(s)
        if i is None:
            i = len(id_of)
            id_of[s] = i
        return i

    best_edge = {}
    loops = []
    for word in words:
        if len(word) <= k:
            continue
        u = gid(word[:k])
        v = gid(word[-k:])
        L = len(word)
        if u == v:
            loops.append((L, word))
        else:
            prev = best_edge.get((u, v))
            if prev is None or L > prev[0]:
                best_edge[(u, v)] = (L, word)
    n = len(id_of)
    if n == 0:
        return None
    out = [[] for _ in range(n)]
    inn = [[] for _ in range(n)]
    wdict = {}
    for (u, v), (L, word) in best_edge.items():
        out[u].append((v, L, word))
        inn[v].append((u, L, word))
        wdict[(u, v)] = (L, word)
    for u in range(n):
        out[u].sort(key=lambda t: t[1], reverse=True)
        inn[u].sort(key=lambda t: t[1], reverse=True)

    best_score = -1
    best = None

    def consider(ws, sc):
        nonlocal best_score, best
        if sc > best_score and ws:
            best_score = sc
            best = ws

    for L, word in loops:
        consider([word], L)

    for u in range(n):
        for v, w, word in out[u]:
            rev = wdict.get((v, u))
            if rev and v > u:
                consider([word, rev[1]], w + rev[0])

    def subcycle(path):
        L = len(path)
        if L < 2:
            return
        prefix = [0] * L
        for j in range(1, L):
            e = wdict.get((path[j - 1], path[j]))
            if not e:
                return
            prefix[j] = prefix[j - 1] + e[0]
        pos = {node: i for i, node in enumerate(path)}
        local_best = 0
        local = None
        for j in range(1, L):
            uj = path[j]
            for v, w, word in out[uj]:
                i = pos.get(v)
                if i is None or i >= j:
                    continue
                cw = prefix[j] - prefix[i] + w
                if cw > local_best:
                    local_best = cw
                    local = path[i:j + 1]
        if not local:
            return
        ws = []
        total = 0
        m = len(local)
        for i in range(m):
            e = wdict.get((local[i], local[(i + 1) % m]))
            if not e:
                return
            ws.append(e[1])
            total += e[0]
        consider(ws, total)

    seeds = []
    for u in range(n):
        if out[u]:
            v, w, word = out[u][0]
            seeds.append((w, u, v))
    seeds.sort(reverse=True)
    for _, u, v in seeds[:25]:
        used = {u, v}
        path = deque([u, v])
        cur = v
        guard = 0
        while guard < n:
            guard += 1
            nxt = -1
            bw = 0
            for x, w, word in out[cur]:
                if x not in used and w > bw:
                    bw = w
                    nxt = x
            if nxt < 0:
                break
            path.append(nxt)
            used.add(nxt)
            cur = nxt
        cur = u
        guard = 0
        while guard < n:
            guard += 1
            nxt = -1
            bw = 0
            for x, w, word in inn[cur]:
                if x not in used and w > bw:
                    bw = w
                    nxt = x
            if nxt < 0:
                break
            path.appendleft(nxt)
            used.add(nxt)
            cur = nxt
        subcycle(list(path))

    # any-cycle DFS as last resort
    if best is None:
        color = [0] * n
        parent = [-1] * n
        found = None
        for start in range(n):
            if color[start] or found:
                continue
            stack = [(start, 0)]
            color[start] = 1
            while stack and not found:
                u, ei = stack[-1]
                edges = out[u]
                if ei < len(edges):
                    stack[-1] = (u, ei + 1)
                    v = edges[ei][0]
                    if color[v] == 0:
                        parent[v] = u
                        color[v] = 1
                        stack.append((v, 0))
                    elif color[v] == 1:
                        nodes = [u]
                        cur = u
                        seen = {v}
                        ok = False
                        while cur != v and cur != -1 and cur not in seen:
                            seen.add(cur)
                            cur = parent[cur]
                            nodes.append(cur)
                        if cur == v:
                            nodes.append(v)
                            nodes.reverse()
                            found = nodes
                else:
                    color[u] = 2
                    stack.pop()
        if found and len(found) >= 2:
            ws = []
            total = 0
            m = len(found)
            good = True
            for i in range(m):
                e = wdict.get((found[i], found[(i + 1) % m]))
                if not e:
                    good = False
                    break
                ws.append(e[1])
                total += e[0]
            if good:
                consider(ws, total)
    return best


def solve(k, words, deadline):
    solver = Solver(k, words, deadline)
    return solver.run()


class CycleState:
    __slots__ = (
        "solver", "n", "succ", "pred", "inc", "score", "start", "size",
        "gw", "out_adj", "in_adj", "word_of",
    )

    def __init__(self, solver):
        n = solver.n
        self.solver = solver
        self.n = n
        self.succ = [-1] * n
        self.pred = [-1] * n
        self.inc = [False] * n
        self.score = 0
        self.start = -1
        self.size = 0
        self.gw = solver.gw
        self.out_adj = solver.out_adj
        self.in_adj = solver.in_adj
        self.word_of = solver.word_of

    def snapshot(self):
        return (
            self.succ[:], self.pred[:], self.inc[:],
            self.score, self.start, self.size,
        )

    def restore(self, snap):
        s, p, i, sc, st, sz = snap
        self.succ = s[:]
        self.pred = p[:]
        self.inc = i[:]
        self.score = sc
        self.start = st
        self.size = sz

    def load(self, nodes):
        m = len(nodes)
        if m < 2 or len(set(nodes)) != m:
            return False
        gw = self.gw
        total = 0
        for i in range(m):
            w = gw(nodes[i], nodes[(i + 1) % m])
            if w <= 0:
                return False
            total += w
        succ = self.succ
        pred = self.pred
        inc = self.inc
        n = self.n
        for i in range(n):
            succ[i] = -1
            pred[i] = -1
            inc[i] = False
        for i in range(m):
            u = nodes[i]
            v = nodes[(i + 1) % m]
            succ[u] = v
            pred[v] = u
            inc[u] = True
        self.score = total
        self.start = nodes[0]
        self.size = m
        return True

    def node_list(self):
        if self.start < 0 or self.size < 2:
            return []
        nodes = []
        u = self.start
        succ = self.succ
        for _ in range(self.size):
            if u < 0:
                break
            nodes.append(u)
            u = succ[u]
        return nodes

    def to_words(self):
        if self.size < 2 or self.start < 0:
            return None
        gw = self.gw
        word_of = self.word_of
        succ = self.succ
        words = []
        total = 0
        u = self.start
        seen = set()
        for _ in range(self.size):
            if u in seen or u < 0:
                return None
            seen.add(u)
            v = succ[u]
            if v < 0:
                return None
            w = gw(u, v)
            word = word_of(u, v)
            if w <= 0 or not word:
                return None
            words.append(word)
            total += w
            u = v
        if u != self.start or len(words) != self.size:
            return None
        if len(set(words)) != len(words):
            return None
        return words, total

    def evaluate(self):
        res = self.to_words()
        if not res:
            return 0
        ws, sc = res
        self.solver.consider_words(ws, sc)
        self.score = sc
        return sc

    def batch_insert(self, comp, in_comp):
        succ = self.succ
        pred = self.pred
        inc = self.inc
        gw = self.gw
        in_adj = self.in_adj
        deadline = self.solver.deadline
        improved = False
        passes = 0
        while passes < 400 and time.perf_counter() < deadline:
            passes += 1
            cands = []
            for x in comp:
                if inc[x]:
                    continue
                best_g = 0
                best_u = -1
                for u, w_ux in in_adj[x]:
                    if not inc[u]:
                        continue
                    y = succ[u]
                    w_xy = gw(x, y)
                    if w_xy <= 0:
                        continue
                    g = w_ux + w_xy - gw(u, y)
                    if g > best_g:
                        best_g = g
                        best_u = u
                if best_u >= 0:
                    cands.append((best_g, best_u, x))
            if not cands:
                break
            cands.sort(reverse=True)
            any_ins = False
            for g, u, x in cands:
                if inc[x] or not inc[u]:
                    continue
                y = succ[u]
                w_ux = gw(u, x)
                w_xy = gw(x, y)
                if w_ux <= 0 or w_xy <= 0:
                    continue
                g2 = w_ux + w_xy - gw(u, y)
                if g2 <= 0:
                    continue
                succ[u] = x
                pred[x] = u
                succ[x] = y
                pred[y] = x
                inc[x] = True
                self.size += 1
                self.score += g2
                any_ins = True
                improved = True
            if not any_ins:
                break
        return improved

    def chain_inserts(self, in_comp, rounds, branch=4, max_len=4):
        deadline = self.solver.deadline
        improved = False
        for _ in range(rounds):
            if time.perf_counter() >= deadline or self.start < 0:
                break
            move = self._best_chain(in_comp, branch, max_len)
            if move is None:
                break
            _g, u, chain = move
            if self._splice(u, chain):
                improved = True
            else:
                break
        return improved

    def _best_chain(self, in_comp, branch, max_len):
        succ = self.succ
        inc = self.inc
        gw = self.gw
        out_adj = self.out_adj
        best = None
        u = self.start
        if u < 0:
            return None
        for _ in range(self.size):
            y = succ[u]
            if y < 0:
                break
            w_uy = gw(u, y)
            beam = []
            taken = 0
            for x, w in out_adj[u]:
                if inc[x] or not in_comp[x]:
                    continue
                w_xy = gw(x, y)
                if w_xy:
                    gain = w + w_xy - w_uy
                    if gain > 0 and (best is None or gain > best[0]):
                        best = (gain, u, (x,))
                beam.append((w, (x,), x))
                taken += 1
                if taken >= branch:
                    break
            depth = 1
            while depth < max_len and beam:
                depth += 1
                new_beam = []
                for wt, chain, last in beam:
                    taken = 0
                    chain_set = chain
                    for z, w in out_adj[last]:
                        if inc[z] or not in_comp[z] or z in chain_set:
                            continue
                        nchain = chain + (z,)
                        w_zy = gw(z, y)
                        if w_zy:
                            gain = wt + w + w_zy - w_uy
                            if gain > 0 and (best is None or gain > best[0]):
                                best = (gain, u, nchain)
                        new_beam.append((wt + w, nchain, z))
                        taken += 1
                        if taken >= branch:
                            break
                if not new_beam:
                    break
                new_beam.sort(reverse=True)
                beam = new_beam[:branch]
            u = y
            if u == self.start:
                break
        return best

    def _splice(self, u, chain):
        if not chain or not self.inc[u]:
            return False
        succ = self.succ
        pred = self.pred
        inc = self.inc
        gw = self.gw
        y = succ[u]
        if y < 0:
            return False
        old = gw(u, y)
        prev = u
        add = 0
        for node in chain:
            if inc[node]:
                return False
            w = gw(prev, node)
            if w <= 0:
                return False
            add += w
            prev = node
        w_end = gw(chain[-1], y)
        if w_end <= 0:
            return False
        add += w_end
        gain = add - old
        if gain <= 0:
            return False
        succ[u] = chain[0]
        pred[chain[0]] = u
        for a, b in zip(chain, chain[1:]):
            succ[a] = b
            pred[b] = a
        succ[chain[-1]] = y
        pred[y] = chain[-1]
        for node in chain:
            inc[node] = True
        self.size += len(chain)
        self.score += gain
        return True

    def replace_pass(self, in_comp):
        if self.size < 2 or self.start < 0:
            return False
        succ = self.succ
        pred = self.pred
        inc = self.inc
        gw = self.gw
        out_adj = self.out_adj
        cyc = self.node_list()
        cands = []
        for v in cyc:
            p = pred[v]
            s = succ[v]
            if p < 0 or s < 0:
                continue
            cur = gw(p, v) + gw(v, s)
            best_g = 0
            best_x = -1
            for x, w_px in out_adj[p]:
                if inc[x] or not in_comp[x]:
                    continue
                w_xs = gw(x, s)
                if w_xs <= 0:
                    continue
                g = w_px + w_xs - cur
                if g > best_g:
                    best_g = g
                    best_x = x
            if best_x >= 0:
                cands.append((best_g, v, best_x))
        if not cands:
            return False
        cands.sort(reverse=True)
        affected = [False] * self.n
        improved = False
        for g, v, x in cands:
            if not inc[v] or inc[x]:
                continue
            p = pred[v]
            s = succ[v]
            if p < 0 or s < 0:
                continue
            if affected[v] or affected[p] or affected[s] or affected[x]:
                continue
            w_px = gw(p, x)
            w_xs = gw(x, s)
            if w_px <= 0 or w_xs <= 0:
                continue
            cur = gw(p, v) + gw(v, s)
            g2 = w_px + w_xs - cur
            if g2 <= 0:
                continue
            succ[p] = x
            pred[x] = p
            succ[x] = s
            pred[s] = x
            inc[v] = False
            inc[x] = True
            succ[v] = -1
            pred[v] = -1
            if self.start == v:
                self.start = x
            self.score += g2
            affected[v] = affected[p] = affected[s] = affected[x] = True
            improved = True
        return improved

    def relocate_passes(self, max_passes):
        improved = False
        for _ in range(max_passes):
            if self.solver.time_up() or self.size < 3:
                break
            move = self._best_relocate()
            if move is None:
                break
            gain, v, x = move
            if self._apply_relocate(v, x):
                improved = True
            else:
                break
        return improved

    def _best_relocate(self):
        succ = self.succ
        pred = self.pred
        inc = self.inc
        gw = self.gw
        in_adj = self.in_adj
        best = None
        u = self.start
        for _ in range(self.size):
            v = u
            p = pred[v]
            s = succ[v]
            w_ps = gw(p, s)
            if w_ps > 0 and p != s:
                cur = gw(p, v) + gw(v, s) - w_ps
                for x, w_xv in in_adj[v]:
                    if not inc[x] or x == p or x == v:
                        continue
                    y = succ[x]
                    if y < 0 or y == v:
                        continue
                    w_vy = gw(v, y)
                    if w_vy <= 0:
                        continue
                    alt = w_xv + w_vy - gw(x, y)
                    gain = alt - cur
                    if gain > 0 and (best is None or gain > best[0]):
                        best = (gain, v, x)
            u = succ[u]
            if u == self.start or u < 0:
                break
        return best

    def _apply_relocate(self, v, x):
        succ = self.succ
        pred = self.pred
        gw = self.gw
        if not self.inc[v] or not self.inc[x] or v == x:
            return False
        p = pred[v]
        s = succ[v]
        y = succ[x]
        if p < 0 or s < 0 or y < 0 or x == p or y == v:
            return False
        if gw(p, s) <= 0 or gw(x, v) <= 0 or gw(v, y) <= 0:
            return False
        gain = (gw(p, s) + gw(x, v) + gw(v, y)) - (gw(p, v) + gw(v, s) + gw(x, y))
        if gain <= 0:
            return False
        succ[p] = s
        pred[s] = p
        succ[x] = v
        pred[v] = x
        succ[v] = y
        pred[y] = v
        self.score += gain
        return True

    def prune_passes(self, max_passes):
        improved = False
        gw = self.gw
        for _ in range(max_passes):
            if self.size < 3 or self.start < 0:
                break
            removed = False
            u = self.start
            for _i in range(self.size):
                v = u
                nxt = self.succ[v]
                p = self.pred[v]
                s = nxt
                if p >= 0 and s >= 0 and p != v:
                    w_ps = gw(p, s)
                    if w_ps > 0:
                        gain = w_ps - gw(p, v) - gw(v, s)
                        if gain > 0 and self.size > 2:
                            self.succ[p] = s
                            self.pred[s] = p
                            self.succ[v] = -1
                            self.pred[v] = -1
                            self.inc[v] = False
                            self.size -= 1
                            self.score += gain
                            if self.start == v:
                                self.start = s
                            improved = True
                            removed = True
                            break
                u = nxt
                if u == self.start or u < 0:
                    break
            if not removed:
                break
        return improved

    def grow(self, comp, in_comp, thorough):
        rounds = 5 if thorough else 2
        chain_rounds = 8 if thorough else 3
        rel_passes = 20 if thorough else 6
        for _ in range(rounds):
            if self.solver.time_up():
                break
            changed = False
            changed |= self.batch_insert(comp, in_comp)
            if self.solver.time_up():
                break
            changed |= self.chain_inserts(in_comp, chain_rounds)
            changed |= self.replace_pass(in_comp)
            changed |= self.relocate_passes(rel_passes)
            changed |= self.prune_passes(12)
            if not changed:
                break
        self.evaluate()

    def kick_vertices(self, k, rng):
        if self.size <= 2:
            return 0
        cyc = self.node_list()
        rng.shuffle(cyc)
        gw = self.gw
        removed = 0
        for v in cyc:
            if self.size <= 2 or removed >= k:
                break
            if not self.inc[v]:
                continue
            p = self.pred[v]
            s = self.succ[v]
            if p < 0 or s < 0:
                continue
            w_ps = gw(p, s)
            if w_ps <= 0:
                continue
            gain = w_ps - gw(p, v) - gw(v, s)
            self.succ[p] = s
            self.pred[s] = p
            self.succ[v] = -1
            self.pred[v] = -1
            self.inc[v] = False
            self.size -= 1
            self.score += gain
            if self.start == v:
                self.start = s
            removed += 1
        return removed

    def chord_kick(self, rng):
        cyc = self.node_list()
        L = len(cyc)
        if L < 5:
            return False
        pos = {node: i for i, node in enumerate(cyc)}
        gw = self.gw
        order = list(range(L))
        rng.shuffle(order)
        prefix = [0] * L
        for j in range(1, L):
            prefix[j] = prefix[j - 1] + gw(cyc[j - 1], cyc[j])
        total = prefix[-1] + gw(cyc[-1], cyc[0])
        for i in order[:40]:
            u = cyc[i]
            for v, w in self.out_adj[u]:
                j = pos.get(v)
                if j is None:
                    continue
                dist = (j - i) % L
                if dist < 3 or dist > min(14, L - 2):
                    continue
                # weight of path u -> ... -> v along the cycle
                if j > i:
                    path_w = prefix[j] - prefix[i]
                else:
                    path_w = total - (prefix[i] - prefix[j])
                # accept as perturbation even if worse, but not if it deletes almost everything
                if dist > L - 2:
                    continue
                self._apply_chord(cyc, i, j, path_w, w)
                return True
        return False

    def _apply_chord(self, cyc, i, j, path_w, w_chord):
        L = len(cyc)
        u = cyc[i]
        v = cyc[j]
        # remove nodes strictly between i and j forward
        removed = []
        idx = (i + 1) % L
        while idx != j:
            removed.append(cyc[idx])
            idx = (idx + 1) % L
        succ = self.succ
        pred = self.pred
        inc = self.inc
        for node in removed:
            inc[node] = False
            succ[node] = -1
            pred[node] = -1
        succ[u] = v
        pred[v] = u
        self.size -= len(removed)
        self.score += w_chord - path_w
        if self.start in removed or not self.inc[self.start]:
            self.start = u
        if self.size < 2:
            self.start = -1


class Solver:
    def __init__(self, k, words, deadline):
        self.k = k
        self.deadline = deadline
        self.best_score = 0
        self.best_words = None
        self.rng = random.Random(0xC0FFEE ^ (len(words) * 1315423911) ^ k)
        id_of = {}
        ids = []

        def gid(s):
            i = id_of.get(s)
            if i is None:
                i = len(ids)
                id_of[s] = i
                ids.append(s)
            return i

        best = {}
        loops = {}
        for word in words:
            if len(word) <= k:
                continue
            u = gid(word[:k])
            v = gid(word[-k:])
            L = len(word)
            if u == v:
                prev = loops.get(u)
                if prev is None or L > prev[0]:
                    loops[u] = (L, word)
            else:
                key = (u, v)
                prev = best.get(key)
                if prev is None or L > prev[0]:
                    best[key] = (L, word)
        n = len(ids)
        self.n = n
        self.ids = ids
        self.edge_count = len(best)
        out_adj = [[] for _ in range(n)]
        in_adj = [[] for _ in range(n)]
        wdict = {}
        word_dict = {}
        for (u, v), (L, word) in best.items():
            out_adj[u].append((v, L))
            in_adj[v].append((u, L))
            wdict[(u, v)] = L
            word_dict[(u, v)] = word
        for u in range(n):
            out_adj[u].sort(key=lambda t: t[1], reverse=True)
            in_adj[u].sort(key=lambda t: t[1], reverse=True)
        self.out_adj = out_adj
        self.in_adj = in_adj
        self.wdict = wdict
        self.word_dict = word_dict
        self.loop_len = [0] * n
        self.loop_word = [None] * n
        for u, (L, word) in loops.items():
            self.loop_len[u] = L
            self.loop_word[u] = word
        if n <= 900:
            W = [[0] * n for _ in range(n)]
            for (u, v), L in wdict.items():
                W[u][v] = L
            self.W = W

            def gw(u, v, W=W):
                return W[u][v]
        else:
            self.W = None

            def gw(u, v, wd=wdict):
                return wd.get((u, v), 0)
        self.gw = gw

        def word_of(u, v, d=word_dict):
            return d.get((u, v))
        self.word_of = word_of

    def remaining(self):
        return self.deadline - time.perf_counter()

    def time_up(self):
        return time.perf_counter() >= self.deadline

    def consider_words(self, ws, score):
        if ws and score > self.best_score:
            self.best_score = score
            self.best_words = list(ws)

    def consider_cycle(self, nodes):
        if not nodes or len(nodes) < 2:
            return 0
        if len(set(nodes)) != len(nodes):
            return 0
        gw = self.gw
        word_of = self.word_of
        m = len(nodes)
        total = 0
        ws = []
        for i in range(m):
            u = nodes[i]
            v = nodes[(i + 1) % m]
            w = gw(u, v)
            if w <= 0:
                return 0
            word = word_of(u, v)
            if not word:
                return 0
            total += w
            ws.append(word)
        if len(set(ws)) != m:
            return 0
        self.consider_words(ws, total)
        return total

    def consider_loops(self):
        best = self.best_score
        for u, L in enumerate(self.loop_len):
            if L > best:
                self.best_score = L
                self.best_words = [self.loop_word[u]]
                best = L

    def consider_2cycles(self, in_comp=None):
        gw = self.gw
        word_of = self.word_of
        out_adj = self.out_adj
        n = self.n
        best = self.best_score
        for u in range(n):
            if in_comp is not None and not in_comp[u]:
                continue
            for v, w in out_adj[u]:
                if v <= u:
                    continue
                if in_comp is not None and not in_comp[v]:
                    continue
                w2 = gw(v, u)
                if not w2:
                    continue
                sc = w + w2
                if sc > best:
                    a = word_of(u, v)
                    b = word_of(v, u)
                    if a and b and a != b:
                        self.best_score = sc
                        self.best_words = [a, b]
                        best = sc

    def consider_3cycles(self, in_comp=None):
        if self.time_up():
            return
        gw = self.gw
        word_of = self.word_of
        out_adj = self.out_adj
        best = self.best_score
        n = self.n
        steps = 0
        for u in range(n):
            if in_comp is not None and not in_comp[u]:
                continue
            edges = out_adj[u]
            for v, w_uv in edges:
                if in_comp is not None and not in_comp[v]:
                    continue
                for x, w_vx in out_adj[v]:
                    steps += 1
                    if (steps & 262143) == 0 and self.time_up():
                        return
                    if x == u:
                        continue
                    if in_comp is not None and not in_comp[x]:
                        continue
                    w_xu = gw(x, u)
                    if not w_xu:
                        continue
                    sc = w_uv + w_vx + w_xu
                    if sc > best:
                        a = word_of(u, v)
                        b = word_of(v, x)
                        c = word_of(x, u)
                        if a and b and c and len({a, b, c}) == 3:
                            self.consider_words([a, b, c], sc)
                            best = self.best_score

    def find_sccs(self):
        n = self.n
        out_adj = self.out_adj
        in_adj = self.in_adj
        seen = [False] * n
        order = []
        for s in range(n):
            if seen[s]:
                continue
            stack = [(s, 0)]
            seen[s] = True
            while stack:
                u, i = stack[-1]
                edges = out_adj[u]
                if i < len(edges):
                    stack[-1] = (u, i + 1)
                    v = edges[i][0]
                    if not seen[v]:
                        seen[v] = True
                        stack.append((v, 0))
                else:
                    stack.pop()
                    order.append(u)
        seen = [False] * n
        sccs = []
        for s in reversed(order):
            if seen[s]:
                continue
            comp = []
            stack = [s]
            seen[s] = True
            while stack:
                u = stack.pop()
                comp.append(u)
                for v, _w in in_adj[u]:
                    if not seen[v]:
                        seen[v] = True
                        stack.append(v)
            sccs.append(comp)
        return sccs

    def exact_dp(self, comp):
        n = len(comp)
        if n < 2 or n > 16:
            return None
        if self.time_up():
            return None
        gw = self.gw
        loc = [[0] * n for _ in range(n)]
        for i in range(n):
            ui = comp[i]
            row = loc[i]
            for j in range(n):
                if i != j:
                    row[j] = gw(ui, comp[j])
        N = 1 << n
        dp = [[-1] * n for _ in range(N)]
        parent = [[-1] * n for _ in range(N)]
        for s in range(n):
            dp[1 << s][s] = 0
        for S in range(1, N):
            start = (S & -S).bit_length() - 1
            dpS = dp[S]
            for v in range(n):
                base = dpS[v]
                if base < 0:
                    continue
                row = loc[v]
                for u in range(start + 1, n):
                    if (S >> u) & 1:
                        continue
                    w = row[u]
                    if w:
                        nS = S | (1 << u)
                        val = base + w
                        if val > dp[nS][u]:
                            dp[nS][u] = val
                            parent[nS][u] = v
        best = 0
        best_state = None
        for S in range(1, N):
            if S & (S - 1) == 0:
                continue
            start = (S & -S).bit_length() - 1
            for v in range(start + 1, n):
                base = dp[S][v]
                if base < 0:
                    continue
                w = loc[v][start]
                if w and base + w > best:
                    best = base + w
                    best_state = (S, v, start)
        if not best_state:
            return None
        S, v, start = best_state
        path = [v]
        curS = S
        cur = v
        guard = 0
        while cur != start and guard <= n:
            p = parent[curS][cur]
            if p < 0:
                return None
            path.append(p)
            curS ^= (1 << cur)
            cur = p
            guard += 1
        if cur != start:
            return None
        path.reverse()
        nodes = [comp[i] for i in path]
        self.consider_cycle(nodes)
        return nodes

    def upper_bound(self, comp, in_comp):
        sum_in = 0
        sum_out = 0
        in_adj = self.in_adj
        out_adj = self.out_adj
        for u in comp:
            best = 0
            for v, w in in_adj[u]:
                if in_comp[v] and w > best:
                    best = w
            sum_in += best
            best = 0
            for v, w in out_adj[u]:
                if in_comp[v] and w > best:
                    best = w
            sum_out += best
        return min(sum_in, sum_out)

    def improve_assignment(self, succ, pred, comp, in_comp, passes=18):
        gw = self.gw
        out_adj = self.out_adj
        for _ in range(passes):
            if self.time_up():
                break
            changed = False
            for u in comp:
                cur_v = succ[u]
                cur_w = gw(u, cur_v) if cur_v != -1 else 0
                for v, w in out_adj[u]:
                    if not in_comp[v] or v == cur_v:
                        continue
                    u2 = pred[v]
                    if u2 == -1:
                        if w > cur_w:
                            if cur_v != -1:
                                pred[cur_v] = -1
                            succ[u] = v
                            pred[v] = u
                            cur_v = v
                            cur_w = w
                            changed = True
                    elif u2 != u:
                        w_u2v = gw(u2, v)
                        if cur_v == -1:
                            if w > w_u2v:
                                succ[u2] = -1
                                pred[v] = u
                                succ[u] = v
                                cur_v = v
                                cur_w = w
                                changed = True
                        else:
                            w_u2_cur = gw(u2, cur_v)
                            if w_u2_cur > 0 and w + w_u2_cur > cur_w + w_u2v:
                                succ[u] = v
                                pred[v] = u
                                succ[u2] = cur_v
                                pred[cur_v] = u2
                                cur_v = v
                                cur_w = w
                                changed = True
                            elif w > cur_w + w_u2v:
                                succ[u2] = -1
                                pred[v] = u
                                succ[u] = v
                                pred[cur_v] = -1
                                cur_v = v
                                cur_w = w
                                changed = True
            if not changed:
                break

    def close_paths(self, succ, pred, comp, in_comp):
        gw = self.gw
        n = self.n
        seen = [False] * n
        for i in comp:
            if seen[i] or pred[i] != -1:
                continue
            u = i
            path = []
            while u != -1 and in_comp[u] and not seen[u]:
                seen[u] = True
                path.append(u)
                u = succ[u]
            if len(path) >= 2 and succ[path[-1]] == -1 and pred[path[0]] == -1:
                if gw(path[-1], path[0]) > 0:
                    succ[path[-1]] = path[0]
                    pred[path[0]] = path[-1]

    def extract_cycles(self, succ, comp, in_comp):
        n = self.n
        seen = [False] * n
        cycles = []
        for i in comp:
            if seen[i] or succ[i] == -1:
                continue
            path = []
            pos = {}
            u = i
            while u != -1 and in_comp[u] and u not in pos and not seen[u]:
                pos[u] = len(path)
                path.append(u)
                u = succ[u]
            if u != -1 and u in pos:
                cyc = path[pos[u]:]
                if len(cyc) >= 2:
                    cycles.append(cyc)
            for x in path:
                seen[x] = True
        return cycles

    def patch_cycles(self, cycles, in_comp):
        gw = self.gw
        in_adj = self.in_adj
        weighted = []
        for cyc in cycles:
            wt = self.consider_cycle(cyc)
            if wt > 0:
                weighted.append([wt, cyc])
        if not weighted:
            return None
        weighted.sort(key=lambda t: t[0], reverse=True)
        main_w = weighted[0][0]
        main = weighted[0][1]
        others = weighted[1:]
        guard = 0
        while others and guard < 300 and not self.time_up():
            guard += 1
            succ = {}
            for i, u in enumerate(main):
                succ[u] = main[(i + 1) % len(main)]
            in_main = set(main)
            best_imp = 0
            best_idx = -1
            best_new = None
            for idx, (ow, ocyc) in enumerate(others):
                if self.time_up():
                    break
                imp, new_cyc = self._try_merge(main, succ, in_main, ocyc, ow, gw, in_adj, in_comp)
                if imp > best_imp and new_cyc is not None:
                    best_imp = imp
                    best_idx = idx
                    best_new = new_cyc
            if best_idx < 0 or best_new is None:
                break
            main = best_new
            main_w = main_w + best_imp
            others.pop(best_idx)
            self.consider_cycle(main)
        self.consider_cycle(main)
        return main

    def _try_merge(self, main, succ, in_main, ocyc, ow, gw, in_adj, in_comp):
        m = len(ocyc)
        best_imp = 0
        best = None
        main_len = len(main)
        for i in range(m):
            u = ocyc[i]
            v = ocyc[(i + 1) % m]
            w_uv = gw(u, v)
            if w_uv <= 0:
                continue
            path = ocyc[i + 1:] + ocyc[:i + 1]
            path_w = ow - w_uv
            for x, w_xv in in_adj[v]:
                if x not in in_main:
                    continue
                y = succ.get(x)
                if y is None:
                    continue
                w_uy = gw(u, y)
                if w_uy <= 0:
                    continue
                w_xy = gw(x, y)
                imp = path_w + w_xv + w_uy - w_xy
                if imp > best_imp:
                    best_imp = imp
                    best = (x, y, path)
        if best is None:
            return 0, None
        x, y, path = best
        cyc = [x]
        cyc.extend(path)
        cur = y
        guard = 0
        while cur != x and guard <= main_len + 2:
            cyc.append(cur)
            cur = succ[cur]
            guard += 1
        if cur != x or len(set(cyc)) != len(cyc):
            return 0, None
        return best_imp, cyc

    def greedy_cover(self, comp, in_comp, noise):
        edges = []
        rng = self.rng
        for u in comp:
            for v, w in self.out_adj[u]:
                if in_comp[v]:
                    key = w + (rng.random() * noise if noise else 0.0)
                    edges.append((key, u, v))
        edges.sort(reverse=True)
        n = self.n
        succ = [-1] * n
        pred = [-1] * n
        for _key, u, v in edges:
            if succ[u] == -1 and pred[v] == -1:
                succ[u] = v
                pred[v] = u
        return succ, pred

    def auction(self, comp, in_comp, max_time):
        n = self.n
        SCALE = 16
        price = [0] * n
        out_adj = self.out_adj
        deadline = min(self.deadline, time.perf_counter() + max_time)
        succ = [-1] * n
        pred = [-1] * n
        for eps in (SCALE, max(1, SCALE // 4), 1):
            if time.perf_counter() >= deadline:
                break
            succ = [-1] * n
            pred = [-1] * n
            unassigned = [u for u in comp if out_adj[u]]
            self.rng.shuffle(unassigned)
            bids = 0
            max_bids = 120000
            while unassigned and bids < max_bids and time.perf_counter() < deadline:
                u = unassigned.pop()
                best_val = 0
                second_val = 0
                best_j = -1
                for v, w in out_adj[u]:
                    if not in_comp[v]:
                        continue
                    val = w * SCALE - price[v]
                    if val > best_val:
                        second_val = best_val
                        best_val = val
                        best_j = v
                    elif val > second_val:
                        second_val = val
                if best_j < 0:
                    continue
                increment = best_val - second_val + eps
                if increment < eps:
                    increment = eps
                price[best_j] += increment
                prev = pred[best_j]
                if prev != -1:
                    succ[prev] = -1
                    unassigned.append(prev)
                succ[u] = best_j
                pred[best_j] = u
                bids += 1
        return succ, pred

    def cover_to_cycle(self, succ, pred, comp, in_comp):
        self.improve_assignment(succ, pred, comp, in_comp)
        self.close_paths(succ, pred, comp, in_comp)
        cycles = self.extract_cycles(succ, comp, in_comp)
        if not cycles:
            return None
        return self.patch_cycles(cycles, in_comp)

    def best_subcycle(self, path):
        L = len(path)
        if L < 2:
            return None
        gw = self.gw
        prefix = [0] * L
        ok = True
        for j in range(1, L):
            w = gw(path[j - 1], path[j])
            if w <= 0:
                ok = False
                break
            prefix[j] = prefix[j - 1] + w
        if not ok:
            return None
        pos = {node: i for i, node in enumerate(path)}
        best_w = 0
        best = None
        out_adj = self.out_adj
        for j in range(1, L):
            uj = path[j]
            base = prefix[j]
            for v, w in out_adj[uj]:
                i = pos.get(v)
                if i is None or i >= j:
                    continue
                cw = base - prefix[i] + w
                if cw > best_w:
                    best_w = cw
                    best = path[i:j + 1]
        return best

    def heavy_path_cycle(self, comp, in_comp, noise):
        edges = []
        rng = self.rng
        for u in comp:
            for v, w in self.out_adj[u]:
                if in_comp[v]:
                    key = w + (rng.random() * noise if noise else 0.0)
                    edges.append((key, u, v))
        edges.sort(reverse=True)
        n = self.n
        parent = list(range(n))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        start = list(range(n))
        end = list(range(n))
        succ = [-1] * n
        for _key, u, v in edges:
            if succ[u] != -1:
                continue
            ru = find(u)
            rv = find(v)
            if ru == rv:
                continue
            if end[ru] != u or start[rv] != v:
                continue
            succ[u] = v
            parent[rv] = ru
            end[ru] = end[rv]
        pred = [-1] * n
        for u in comp:
            v = succ[u]
            if v != -1:
                pred[v] = u
        seen = [False] * n
        best = None
        best_w = 0
        for s0 in comp:
            if seen[s0] or pred[s0] != -1:
                continue
            path = []
            u = s0
            while u != -1 and not seen[u]:
                seen[u] = True
                path.append(u)
                u = succ[u]
            cyc = self.best_subcycle(path)
            if cyc:
                sc = self.consider_cycle(cyc)
                if sc > best_w:
                    best_w = sc
                    best = cyc
        return best

    def greedy_grow(self, u, v, in_comp):
        if not in_comp[u] or not in_comp[v] or u == v:
            return None
        used = {u, v}
        path = deque([u, v])
        out_adj = self.out_adj
        in_adj = self.in_adj
        cur = v
        guard = 0
        n = self.n
        while guard < n:
            guard += 1
            nxt = -1
            bw = 0
            for x, w in out_adj[cur]:
                if x not in used and in_comp[x] and w > bw:
                    bw = w
                    nxt = x
            if nxt < 0:
                break
            path.append(nxt)
            used.add(nxt)
            cur = nxt
        cur = u
        guard = 0
        while guard < n:
            guard += 1
            nxt = -1
            bw = 0
            for x, w in in_adj[cur]:
                if x not in used and in_comp[x] and w > bw:
                    bw = w
                    nxt = x
            if nxt < 0:
                break
            path.appendleft(nxt)
            used.add(nxt)
            cur = nxt
        return self.best_subcycle(list(path))

    def limited_dfs(self, comp, in_comp):
        if self.time_up():
            return None
        out_adj = self.out_adj
        gw = self.gw
        best_local = [0, None]
        exp = [0]
        max_exp = 25000
        max_depth = 32
        deadline = self.deadline

        def rec(u, weight, path, used):
            if exp[0] >= max_exp or time.perf_counter() >= deadline:
                return
            exp[0] += 1
            start = path[0]
            if len(path) >= 2:
                wc = gw(u, start)
                if wc:
                    total = weight + wc
                    if total > best_local[0]:
                        best_local[0] = total
                        best_local[1] = list(path)
            if len(path) >= max_depth:
                return
            if weight + (max_depth - len(path)) * 20 <= best_local[0]:
                return
            branched = 0
            for v, w in out_adj[u]:
                if v not in used and in_comp[v]:
                    used.add(v)
                    path.append(v)
                    rec(v, weight + w, path, used)
                    path.pop()
                    used.remove(v)
                    branched += 1
                    if branched >= 2:
                        break
                if exp[0] >= max_exp:
                    break

        seeds = []
        for u in comp:
            if out_adj[u]:
                v, w = out_adj[u][0]
                if in_comp[v]:
                    seeds.append((w, u, v))
        seeds.sort(reverse=True)
        for w, u, v in seeds[:10]:
            if self.time_up() or exp[0] >= max_exp:
                break
            rec(v, w, [u, v], {u, v})
        if best_local[1]:
            self.consider_cycle(best_local[1])
            return best_local[1]
        return None

    def grow_from(self, nodes, comp, in_comp, thorough):
        sc = self.consider_cycle(nodes)
        if sc <= 0:
            return None
        st = CycleState(self)
        if not st.load(nodes):
            return None
        st.grow(comp, in_comp, thorough)
        return st

    def heuristic(self, comp, in_comp):
        if self.best_score >= self.upper_bound(comp, in_comp):
            return
        states = []

        def note(st):
            if st is None:
                return
            sc = st.evaluate()
            if sc <= 0:
                return
            states.append((sc, st.snapshot()))
            if len(states) > 6:
                states.sort(reverse=True)
                del states[4:]

        # seeds: top 2-cycles inside the component
        gw = self.gw
        pairs = []
        out_adj = self.out_adj
        for u in comp:
            for v, w in out_adj[u]:
                if v <= u or not in_comp[v]:
                    continue
                w2 = gw(v, u)
                if w2:
                    pairs.append((w + w2, u, v))
        pairs.sort(reverse=True)
        seed_limit = 4 if len(comp) > 400 else 6
        for _sc, a, b in pairs[:seed_limit]:
            if self.time_up():
                break
            note(self.grow_from([a, b], comp, in_comp, thorough=False))

        if self.time_up():
            return

        # auction cover
        if self.remaining() > 1.2:
            auc_time = min(2.2, max(0.4, self.remaining() * 0.22))
            succ, pred = self.auction(comp, in_comp, auc_time)
            cyc = self.cover_to_cycle(succ, pred, comp, in_comp)
            if cyc:
                note(self.grow_from(cyc, comp, in_comp, thorough=True))

        # greedy covers
        trials = 3 if len(comp) > 800 else 5
        for t in range(trials):
            if self.time_up() or self.remaining() < 0.6:
                break
            noise = 0.0 if t == 0 else 2.5 + t
            succ, pred = self.greedy_cover(comp, in_comp, noise)
            cyc = self.cover_to_cycle(succ, pred, comp, in_comp)
            if cyc:
                note(self.grow_from(cyc, comp, in_comp, thorough=(t < 2)))

        # heavy paths
        for t in range(3):
            if self.time_up() or self.remaining() < 0.5:
                break
            cyc = self.heavy_path_cycle(comp, in_comp, 0.0 if t == 0 else 3.0)
            if cyc:
                note(self.grow_from(cyc, comp, in_comp, thorough=(t == 0)))

        # greedy grow from heaviest edges
        seeds = []
        for u in comp:
            if out_adj[u]:
                v, w = out_adj[u][0]
                if in_comp[v]:
                    seeds.append((w, u, v))
            if len(out_adj[u]) > 1:
                v, w = out_adj[u][1]
                if in_comp[v]:
                    seeds.append((w, u, v))
        seeds.sort(reverse=True)
        grown = 0
        for _w, u, v in seeds:
            if grown >= 8 or self.time_up() or self.remaining() < 0.4:
                break
            cyc = self.greedy_grow(u, v, in_comp)
            if cyc:
                note(self.grow_from(cyc, comp, in_comp, thorough=False))
                grown += 1

        if len(comp) <= 2500 and self.remaining() > 0.8:
            cyc = self.limited_dfs(comp, in_comp)
            if cyc:
                note(self.grow_from(cyc, comp, in_comp, thorough=False))

        if not states or self.time_up():
            return
        states.sort(reverse=True)
        # thorough polish of the best couple of basins, then LNS
        polished = None
        polished_sc = -1
        for sc, snap in states[:2]:
            if self.time_up():
                break
            st = CycleState(self)
            st.restore(snap)
            st.grow(comp, in_comp, thorough=True)
            esc = st.evaluate()
            if esc > polished_sc:
                polished_sc = esc
                polished = st.snapshot()
        if polished is None or self.time_up():
            return
        st = CycleState(self)
        st.restore(polished)
        self.lns(st, comp, in_comp, pairs)

    def lns(self, st, comp, in_comp, pairs):
        best_sc = st.evaluate()
        if best_sc <= 0:
            return
        best_snap = st.snapshot()
        rng = self.rng
        stagnant = time.perf_counter()
        iters = 0
        while not self.time_up():
            if time.perf_counter() - stagnant > 2.8 and iters >= 4:
                break
            iters += 1
            st.restore(best_snap)
            roll = rng.random()
            if roll < 0.18 and pairs:
                # restart from a heavy 2-cycle in a different basin
                pick = pairs[rng.randrange(min(len(pairs), 8))]
                if st.load([pick[1], pick[2]]):
                    st.grow(comp, in_comp, thorough=False)
            elif roll < 0.55:
                k = rng.randint(1, max(2, min(10, st.size // 8 or 1)))
                if st.kick_vertices(k, rng) == 0:
                    st.chord_kick(rng)
                st.grow(comp, in_comp, thorough=False)
            else:
                if not st.chord_kick(rng):
                    st.kick_vertices(rng.randint(1, 4), rng)
                st.grow(comp, in_comp, thorough=False)
            sc = st.evaluate()
            if sc > best_sc:
                best_sc = sc
                best_snap = st.snapshot()
                stagnant = time.perf_counter()

    def run(self):
        if self.n == 0:
            return None
        self.consider_loops()
        self.consider_2cycles()
        try:
            sccs = self.find_sccs()
        except Exception:
            return self.best_words
        max_s = 0
        for c in sccs:
            if len(c) > max_s:
                max_s = len(c)
        dp_max = 16 if max_s <= 16 else 12
        exact_ids = set()
        order = sorted((c for c in sccs if 2 <= len(c) <= dp_max), key=len, reverse=True)
        for comp in order:
            if self.remaining() < 0.7:
                break
            s = len(comp)
            cost = (1 << s) * s * s
            need = cost / 3500000.0
            if s <= 10 or need < self.remaining() - 0.4:
                try:
                    self.exact_dp(comp)
                    exact_ids.add(id(comp))
                except Exception:
                    pass
        if max_s <= 16 and all(len(c) < 2 or id(c) in exact_ids for c in sccs):
            return self.best_words
        if self.time_up():
            return self.best_words
        if max_s > 12 and self.remaining() > 0.8:
            try:
                self.consider_3cycles()
            except Exception:
                pass
        pending = []
        for comp in sccs:
            if len(comp) < 2 or id(comp) in exact_ids:
                continue
            in_comp = [False] * self.n
            for u in comp:
                in_comp[u] = True
            ub = self.upper_bound(comp, in_comp)
            if ub > self.best_score:
                pending.append((ub, comp, in_comp))
        pending.sort(key=lambda t: t[0], reverse=True)
        npend = len(pending)
        for i, (_ub, comp, in_comp) in enumerate(pending):
            if self.remaining() < 0.35:
                break
            old_dl = self.deadline
            if i == 0 and npend > 1:
                self.deadline = min(old_dl, time.perf_counter() + self.remaining() * 0.82)
            try:
                self.heuristic(comp, in_comp)
            except Exception:
                pass
            finally:
                self.deadline = old_dl
        return self.best_words


def play(sock, rfile):
    while True:
        header = read_line(rfile)
        if header is None:
            return
        if header == "TOURNAMENT_END":
            return
        if not header.startswith("ROUND "):
            return
        parts = header.split()
        if len(parts) != 4:
            return
        try:
            k = int(parts[2])
            N = int(parts[3])
        except ValueError:
            return
        t0 = time.perf_counter()
        words = []
        for _ in range(N):
            w = read_line(rfile)
            if w is None:
                return
            words.append(w)
        deadline = t0 + BUDGET
        wreath = None
        try:
            wreath = solve(k, words, deadline)
        except Exception:
            wreath = None
        wordset = set(words)
        if not wreath or not is_valid(k, wordset, wreath):
            try:
                wreath = simple_fallback(k, words)
            except Exception:
                wreath = None
            if wreath and not is_valid(k, wordset, wreath):
                wreath = None
        try:
            if wreath:
                payload = ("\n".join(wreath) + "\nEND\n").encode("ascii")
            else:
                payload = b"END\n"
            sock.sendall(payload)
        except (OSError, UnicodeEncodeError):
            return
        if read_line(rfile) is None:
            return
        if read_line(rfile) is None:
            return


if __name__ == "__main__":
    main()
