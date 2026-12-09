# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
import time
import random


def find_any_cycle_solver(solver, rng):
    n = solver.n
    color = bytearray(n)
    parent = [-1] * n
    for start in range(n):
        if color[start]:
            continue
        stack = [(start, 0)]
        color[start] = 1
        path = [start]
        pos_in_path = {start: 0}
        while stack:
            node, idx = stack[-1]
            if idx < len(solver.adj[node]):
                stack[-1] = (node, idx + 1)
                nxt = solver.adj[node][idx][0]
                if color[nxt] == 1 and nxt in pos_in_path:
                    return path[pos_in_path[nxt]:]
                if color[nxt] == 0:
                    color[nxt] = 1
                    parent[nxt] = node
                    pos_in_path[nxt] = len(path)
                    path.append(nxt)
                    stack.append((nxt, 0))
            else:
                color[node] = 2
                stack.pop()
                if path and path[-1] == node:
                    path.pop()
                    del pos_in_path[node]
                elif node in pos_in_path:
                    p = pos_in_path.pop(node)
                    if p < len(path):
                        del path[p]
    return None


class CompSolver:
    def __init__(self, adj, adj_dict, max_w, ub):
        self.adj = adj
        self.adj_dict = adj_dict
        self.n = len(adj)
        self.max_w = max_w if max_w else 1
        self.ub = ub
        self.best_cycle = None
        self.best_score = -1

    def cycle_score(self, cyc):
        if not cyc:
            return -1
        s = 0
        m = len(cyc)
        for i in range(m):
            w = self.adj_dict[cyc[i]].get(cyc[(i + 1) % m])
            if w is None:
                return -1
            s += w
        return s

    def random_walk_cycle(self, rng):
        n = self.n
        if n == 0:
            return None
        start = rng.randrange(n)
        path = []
        pos = {}
        cur = start
        while True:
            if cur in pos:
                cyc = path[pos[cur]:]
                if len(cyc) >= 2:
                    return cyc
                return None
            pos[cur] = len(path)
            path.append(cur)
            succ = self.adj[cur]
            if not succ:
                return None
            unvisited = []
            best_uv = None
            best_w = -1
            for (v, w) in succ:
                if v not in pos:
                    unvisited.append((v, w))
                    if w > best_w:
                        best_w = w
                        best_uv = v
            if unvisited:
                if rng.random() < 0.75:
                    cur = unvisited[rng.randrange(len(unvisited))][0]
                else:
                    cur = best_uv
            else:
                cur = succ[rng.randrange(len(succ))][0]
            if len(path) > n + 5:
                return None

    def dfs_cycle_search(self, rng, budget, deadline):
        n = self.n
        if n == 0:
            return None
        s = rng.randrange(n)

        def neigh(node):
            lst = self.adj[node][:]
            rng.shuffle(lst)
            lst.sort(key=lambda t: -t[1])
            return lst

        path = [s]
        visited = set([s])
        score_path = 0
        best_cyc = None
        best_score = -1
        stack = [[s, neigh(s), 0, 0]]
        expansions = 0
        while stack and expansions < budget:
            if (expansions & 1023) == 0 and time.monotonic() > deadline:
                break
            frame = stack[-1]
            node = frame[0]
            if frame[2] == 0 and len(path) >= 2:
                wclose = self.adj_dict[node].get(s)
                if wclose is not None:
                    total = score_path + wclose
                    if total > best_score:
                        best_score = total
                        best_cyc = path[:]
            if frame[2] < len(frame[1]):
                x, w = frame[1][frame[2]]
                frame[2] += 1
                expansions += 1
                if x == s or x in visited:
                    continue
                if best_score >= 0:
                    upper = score_path + w + (n - len(path)) * self.max_w + self.max_w
                    if upper <= best_score:
                        continue
                visited.add(x)
                path.append(x)
                score_path += w
                stack.append([x, neigh(x), 0, w])
            else:
                stack.pop()
                if node != s:
                    visited.discard(node)
                    path.pop()
                    score_path -= frame[3]
        return best_cyc

    def find_path_insertion(self, cyc, in_cycle, rng, deadline):
        m = len(cyc)
        if m == 0:
            return None
        order = list(range(m))
        rng.shuffle(order)
        limit_edges = min(m, 14)
        for ei in order[:limit_edges]:
            if time.monotonic() > deadline:
                return None
            u = cyc[ei]
            v = cyc[(ei + 1) % m]
            wuv = self.adj_dict[u].get(v)
            if wuv is None:
                continue
            best_path = None
            best_gain = 0
            # DFS through unused nodes from u to v
            def neighbors_of(node):
                lst = [(x, w) for (x, w) in self.adj[node] if not in_cycle[x]]
                rng.shuffle(lst)
                lst.sort(key=lambda t: -t[1])
                return lst

            path = []
            visited = set()
            path_weight = 0
            stack = [[u, neighbors_of(u), 0, 0]]
            expansions = 0
            exp_limit = 2500 if self.n > 800 else 5000
            while stack and expansions < exp_limit:
                if (expansions & 511) == 0 and time.monotonic() > deadline:
                    break
                frame = stack[-1]
                node = frame[0]
                if frame[2] == 0 and node != u and len(path) >= 2:
                    wtv = self.adj_dict[node].get(v)
                    if wtv is not None:
                        gain = path_weight + wtv - wuv
                        if gain > best_gain:
                            best_gain = gain
                            best_path = path[:]
                if frame[2] < len(frame[1]):
                    x, w = frame[1][frame[2]]
                    frame[2] += 1
                    expansions += 1
                    if x in visited:
                        continue
                    visited.add(x)
                    path.append(x)
                    path_weight += w
                    stack.append([x, neighbors_of(x), 0, w])
                else:
                    stack.pop()
                    if node != u:
                        visited.discard(node)
                        path.pop()
                        path_weight -= frame[3]
            if best_path is not None and best_gain > 0:
                new_cyc = cyc[:ei + 1] + best_path + cyc[ei + 1:]
                for x in best_path:
                    in_cycle[x] = 1
                return (new_cyc, best_gain)
        return None

    def try_weight_improvement(self, cyc, in_cycle, rng):
        m = len(cyc)
        if m < 2:
            return None
        # replace a cycle node by an unused node
        best_gain = 0
        best = None
        for i, x in enumerate(cyc):
            pred = cyc[i - 1]
            succ = cyc[(i + 1) % m]
            wpx = self.adj_dict[pred].get(x)
            wxs = self.adj_dict[x].get(succ)
            if wpx is None or wxs is None:
                continue
            base = wpx + wxs
            for (y, wpy) in self.adj[pred]:
                if in_cycle[y]:
                    continue
                wys = self.adj_dict[y].get(succ)
                if wys is None:
                    continue
                gain = wpy + wys - base
                if gain > best_gain:
                    best_gain = gain
                    best = (i, y)
        if best is not None:
            i, y = best
            old = cyc[i]
            new_cyc = cyc[:]
            new_cyc[i] = y
            in_cycle[old] = 0
            in_cycle[y] = 1
            return (new_cyc, best_gain)
        # sampled swaps of two positions
        best_gain = 0
        best_pair = None
        trials = 6000
        for _ in range(trials):
            i = rng.randrange(m)
            j = rng.randrange(m)
            if i == j:
                continue
            affected = {(i - 1) % m, i, (j - 1) % m, j}
            old_sum = 0
            new_sum = 0
            ok = True
            for p in affected:
                a_old = cyc[p]
                b_old = cyc[(p + 1) % m]
                w_old = self.adj_dict[a_old].get(b_old)
                if w_old is None:
                    ok = False
                    break
                old_sum += w_old
                a_new = cyc[j] if p == i else (cyc[i] if p == j else cyc[p])
                q = (p + 1) % m
                b_new = cyc[j] if q == i else (cyc[i] if q == j else cyc[q])
                w_new = self.adj_dict[a_new].get(b_new)
                if w_new is None:
                    ok = False
                    break
                new_sum += w_new
            if not ok:
                continue
            gain = new_sum - old_sum
            if gain > best_gain:
                best_gain = gain
                best_pair = (i, j)
        if best_pair is not None:
            i, j = best_pair
            new_cyc = cyc[:]
            new_cyc[i], new_cyc[j] = new_cyc[j], new_cyc[i]
            return (new_cyc, best_gain)
        return None

    def expand(self, cyc, rng, deadline):
        if not cyc or len(cyc) < 2:
            return (cyc, self.cycle_score(cyc) if cyc else -1)
        cur_score = self.cycle_score(cyc)
        if cur_score < 0:
            return (cyc, -1)
        in_cycle = bytearray(self.n)
        for x in cyc:
            in_cycle[x] = 1
        cyc = cyc[:]
        while time.monotonic() < deadline:
            m = len(cyc)
            cand = []
            for i, u in enumerate(cyc):
                v = cyc[i + 1] if i + 1 < m else cyc[0]
                wuv = self.adj_dict[u].get(v)
                if wuv is None:
                    continue
                for (x, wux) in self.adj[u]:
                    if in_cycle[x]:
                        continue
                    wxv = self.adj_dict[x].get(v)
                    if wxv is not None:
                        gain = wux + wxv - wuv
                        if gain > 0:
                            cand.append((gain, i, x))
            if cand:
                cand.sort(key=lambda t: -t[0])
                used_edge = set()
                used_x = set()
                chosen = {}
                total = 0
                for gain, i, x in cand:
                    if i in used_edge or x in used_x:
                        continue
                    used_edge.add(i)
                    used_x.add(x)
                    chosen[i] = x
                    total += gain
                new_cyc = []
                for i, u in enumerate(cyc):
                    new_cyc.append(u)
                    if i in chosen:
                        new_cyc.append(chosen[i])
                        in_cycle[chosen[i]] = 1
                cyc = new_cyc
                cur_score += total
                continue
            found = self.find_path_insertion(cyc, in_cycle, rng, deadline)
            if found is not None:
                cyc, gain = found
                cur_score += gain
                continue
            improved = self.try_weight_improvement(cyc, in_cycle, rng)
            if improved is not None:
                cyc, gain = improved
                cur_score += gain
                continue
            break
        return (cyc, cur_score)

    def search(self, deadline, rng, stagnation):
        last_improve = time.monotonic()
        attempts = 0
        ham_stagnant = 0
        while time.monotonic() < deadline:
            attempts += 1
            if attempts % 3 == 1:
                budget = 9000 if self.n > 500 else 25000
                cyc0 = self.dfs_cycle_search(rng, budget, deadline)
                if not cyc0:
                    cyc0 = self.random_walk_cycle(rng)
            else:
                cyc0 = self.random_walk_cycle(rng)
            if not cyc0 or len(cyc0) < 2:
                if attempts > 20 and self.best_cycle is None:
                    cyc0 = find_any_cycle_solver(self, rng)
                    if not cyc0:
                        break
                else:
                    continue
            sub_deadline = min(deadline, time.monotonic() + (2.0 if self.n > 200 else 1.2))
            cyc, sc = self.expand(cyc0, rng, sub_deadline)
            if sc > self.best_score and cyc and len(cyc) >= 2:
                # verify quickly
                if self.cycle_score(cyc) == sc:
                    self.best_score = sc
                    self.best_cycle = cyc[:]
                    last_improve = time.monotonic()
                    ham_stagnant = 0
                    if self.best_score >= self.ub:
                        break
                else:
                    sc2 = self.cycle_score(cyc)
                    if sc2 > self.best_score:
                        self.best_score = sc2
                        self.best_cycle = cyc[:]
                        last_improve = time.monotonic()
            else:
                if self.best_cycle is not None and len(self.best_cycle) == self.n:
                    ham_stagnant += 1
                    if ham_stagnant >= 6:
                        break
            if time.monotonic() - last_improve > stagnation:
                break
        return self.best_cycle, self.best_score


def solve_round(k, words, budget):
    start = time.monotonic()
    deadline = start + budget
    rng = random.Random(0x9E3779B9 ^ (k * 1000003) ^ len(words) ^ (len(words[0]) if words else 0))
    gram_to_idx = {}
    nodes = []

    def gidx(g):
        i = gram_to_idx.get(g)
        if i is None:
            i = len(nodes)
            gram_to_idx[g] = i
            nodes.append(g)
        return i

    pair_best = {}
    self_best_word = None
    self_best_len = -1
    for w in words:
        u = gidx(w[:k])
        v = gidx(w[-k:])
        key = (u, v)
        lw = len(w)
        old = pair_best.get(key)
        if old is None or lw > old[0]:
            pair_best[key] = (lw, w)
        if u == v and lw > self_best_len:
            self_best_len = lw
            self_best_word = w
    V = len(nodes)
    adj_dict_g = [dict() for _ in range(V)]
    word_dict_g = [dict() for _ in range(V)]
    for (u, v), (lw, w) in pair_best.items():
        adj_dict_g[u][v] = lw
        word_dict_g[u][v] = w
    best_words = []
    best_score = -1
    if self_best_word is not None:
        best_words = [self_best_word]
        best_score = self_best_len
    # SCC (Kosaraju)
    adj_g = [list(d.keys()) for d in adj_dict_g]
    rev_g = [[] for _ in range(V)]
    for u in range(V):
        for v in adj_g[u]:
            rev_g[v].append(u)
    visited = bytearray(V)
    order = []
    for s in range(V):
        if visited[s]:
            continue
        stack = [(s, False)]
        while stack:
            node, done = stack.pop()
            if done:
                order.append(node)
                continue
            if visited[node]:
                continue
            visited[node] = 1
            stack.append((node, True))
            for nb in adj_g[node]:
                if not visited[nb]:
                    stack.append((nb, False))
    comp_id = [-1] * V
    comps = []
    cid = 0
    for s in reversed(order):
        if comp_id[s] != -1:
            continue
        comp = []
        stack = [s]
        comp_id[s] = cid
        while stack:
            node = stack.pop()
            comp.append(node)
            for nb in rev_g[node]:
                if comp_id[nb] == -1:
                    comp_id[nb] = cid
                    stack.append(nb)
        comps.append(comp)
        cid += 1
    # choose component with highest upper bound
    best_comp = None
    best_ub = -1
    for comp in comps:
        if len(comp) < 2:
            continue
        cset_cid = comp_id[comp[0]]
        ub = 0
        for u in comp:
            mx = 0
            for v, w in adj_dict_g[u].items():
                if comp_id[v] == cset_cid and w > mx:
                    mx = w
            ub += mx
        if ub > best_ub:
            best_ub = ub
            best_comp = comp
    if best_comp is not None and best_ub > best_score:
        local_map = {g: i for i, g in enumerate(best_comp)}
        nloc = len(best_comp)
        adj_loc = [[] for _ in range(nloc)]
        adj_dict_loc = [dict() for _ in range(nloc)]
        max_w = 1
        for gu in best_comp:
            lu = local_map[gu]
            for gv, w in adj_dict_g[gu].items():
                if gv in local_map:
                    lv = local_map[gv]
                    adj_loc[lu].append((lv, w))
                    adj_dict_loc[lu][lv] = w
                    if w > max_w:
                        max_w = w
        for lst in adj_loc:
            lst.sort(key=lambda t: -t[1])
        solver = CompSolver(adj_loc, adj_dict_loc, max_w, best_ub)
        stagnation = 3.0 if k == 2 else 5.0
        cyc_loc, sc = solver.search(deadline, rng, stagnation)
        if cyc_loc and sc > best_score:
            g_cyc = [best_comp[x] for x in cyc_loc]
            out = []
            m = len(g_cyc)
            ok = True
            total = 0
            for i in range(m):
                u = g_cyc[i]
                v = g_cyc[(i + 1) % m]
                w = word_dict_g[u].get(v)
                if w is None:
                    ok = False
                    break
                out.append(w)
                total += len(w)
            if ok and total > best_score:
                best_score = total
                best_words = out
    if not best_words:
        # fallback: any 2-cycle, else any self loop already handled, else brute search pair
        found = None
        for (u, v), (lw, w) in pair_best.items():
            if u == v:
                continue
            back = pair_best.get((v, u))
            if back is not None:
                found = [w, back[1]]
                break
        if found:
            best_words = found
        elif self_best_word is not None:
            best_words = [self_best_word]
        else:
            # last resort: try to find a cycle via simple DFS on global graph using solver machinery on whole graph if small enough
            # As guarantee says a wreath exists, it must be a self-loop handled above or a cycle in an SCC;
            # if we reach here, return a self-loop search again
            for (u, v), (lw, w) in pair_best.items():
                if u == v:
                    best_words = [w]
                    break
    return best_words


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(1)
    sock = socket.create_connection(("localhost", 7474))
    try:
        sock.sendall((botname + "\n").encode("ascii"))
        f = sock.makefile("rb")
        while True:
            raw = f.readline()
            if not raw:
                break
            line = raw.decode("ascii", "replace").rstrip("\n").rstrip("\r")
            if line == "TOURNAMENT_END":
                break
            if not line.startswith("ROUND "):
                continue
            parts = line.split()
            if len(parts) != 4:
                continue
            try:
                round_num = int(parts[1])
                k = int(parts[2])
                n = int(parts[3])
            except ValueError:
                continue
            words = []
            for _ in range(n):
                wraw = f.readline()
                if not wraw:
                    break
                words.append(wraw.decode("ascii", "replace").rstrip("\n").rstrip("\r"))
            if len(words) < n:
                break
            budget = 8.0 if k == 2 else 12.0
            # smaller graphs can finish sooner; solver stagnation will exit early
            try:
                out_words = solve_round(k, words, budget)
            except Exception:
                out_words = []
                # emergency fallback: look for a self-loop word
                try:
                    for w in words:
                        if w[:k] == w[-k:]:
                            out_words = [w]
                            break
                except Exception:
                    out_words = []
            data = "".join(w + "\n" for w in out_words) + "END\n"
            try:
                sock.sendall(data.encode("ascii"))
            except Exception:
                break
            # read OK/INVALID and END_ROUND
            r1 = f.readline()
            if not r1:
                break
            r2 = f.readline()
            if not r2:
                break
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
