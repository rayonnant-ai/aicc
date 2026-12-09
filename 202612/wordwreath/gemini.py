# bot author: Gemini 4 Argon (google/gemini-4-argon via OpenRouter)
# bot author: Gemini 2.5 Pro
import gc
import os
import random
import socket
import sys
import time


def verify_wreath(wreath, k, word_set):
    if not wreath:
        return False, 0
    m = len(wreath)
    seen_words = set()
    seen_joints = set()
    total_score = 0
    for i in range(m):
        w = wreath[i]
        if w not in word_set or w in seen_words:
            return False, 0
        seen_words.add(w)
        nxt_w = wreath[(i + 1) % m]
        joint = w[-k:]
        if joint != nxt_w[:k]:
            return False, 0
        if joint in seen_joints:
            return False, 0
        seen_joints.add(joint)
        total_score += len(w)
    return True, total_score


def peel_and_find_sccs(best_word):
    if not best_word:
        return [], []
    kmers = set()
    for u, v in best_word.keys():
        kmers.add(u)
        kmers.add(v)
    id_to_kmer = list(kmers)
    kmer_to_id = {s: i for i, s in enumerate(id_to_kmer)}
    v_count = len(id_to_kmer)

    out_edges = [[] for _ in range(v_count)]
    in_edges = [[] for _ in range(v_count)]
    out_deg = [0] * v_count
    in_deg = [0] * v_count

    for (u_str, v_str) in best_word.keys():
        u = kmer_to_id[u_str]
        v = kmer_to_id[v_str]
        out_edges[u].append(v)
        in_edges[v].append(u)
        out_deg[u] += 1
        in_deg[v] += 1

    alive = [True] * v_count
    q = [u for u in range(v_count) if out_deg[u] == 0 or in_deg[u] == 0]
    for u in q:
        alive[u] = False
    idx = 0
    while idx < len(q):
        u = q[idx]
        idx += 1
        for v in out_edges[u]:
            if alive[v]:
                in_deg[v] -= 1
                if in_deg[v] == 0:
                    alive[v] = False
                    q.append(v)
        for p in in_edges[u]:
            if alive[p]:
                out_deg[p] -= 1
                if out_deg[p] == 0:
                    alive[p] = False
                    q.append(p)

    index = 0
    indices = [-1] * v_count
    lowlink = [-1] * v_count
    on_stack = [False] * v_count
    tarjan_stack = []
    sccs = []

    for start in range(v_count):
        if not alive[start] or indices[start] != -1:
            continue
        call_stack = [(start, 0)]
        indices[start] = lowlink[start] = index
        index += 1
        tarjan_stack.append(start)
        on_stack[start] = True

        while call_stack:
            u, ni = call_stack[-1]
            adj = out_edges[u]
            advanced = False
            while ni < len(adj):
                v = adj[ni]
                ni += 1
                if not alive[v]:
                    continue
                if indices[v] == -1:
                    call_stack[-1] = (u, ni)
                    indices[v] = lowlink[v] = index
                    index += 1
                    tarjan_stack.append(v)
                    on_stack[v] = True
                    call_stack.append((v, 0))
                    advanced = True
                    break
                elif on_stack[v]:
                    if indices[v] < lowlink[u]:
                        lowlink[u] = indices[v]
            if not advanced:
                call_stack.pop()
                if call_stack:
                    parent = call_stack[-1][0]
                    if lowlink[u] < lowlink[parent]:
                        lowlink[parent] = lowlink[u]
                if lowlink[u] == indices[u]:
                    comp = []
                    while True:
                        w_node = tarjan_stack.pop()
                        on_stack[w_node] = False
                        comp.append(w_node)
                        if w_node == u:
                            break
                    if len(comp) >= 2:
                        sccs.append([id_to_kmer[x] for x in comp])

    return sccs


class SCCSolver:
    def __init__(self, comp_kmers, best_word, rng):
        self.nodes_str = comp_kmers
        self.n = len(comp_kmers)
        self.rng = rng
        n = self.n
        kmer_to_local = {s: i for i, s in enumerate(comp_kmers)}

        self.w_lookup = [{} for _ in range(n)]
        self.word_lookup = [{} for _ in range(n)]
        raw_out = [[] for _ in range(n)]
        raw_in = [[] for _ in range(n)]

        for u, u_str in enumerate(comp_kmers):
            w_lu = self.w_lookup[u]
            wl_u = self.word_lookup[u]
            ro_u = raw_out[u]
            for v, v_str in enumerate(comp_kmers):
                if u == v:
                    continue
                w_str = best_word.get((u_str, v_str))
                if w_str is not None:
                    w_len = len(w_str)
                    w_lu[v] = w_len
                    wl_u[v] = w_str
                    ro_u.append((v, w_len))
                    raw_in[v].append((u, w_len))

        self.out_max = [0] * n
        self.out_sec = [0] * n
        self.in_max = [0] * n
        self.in_sec = [0] * n

        for u in range(n):
            ro_u = raw_out[u]
            ro_u.sort(key=lambda x: x[1], reverse=True)
            if ro_u:
                self.out_max[u] = ro_u[0][1]
                if len(ro_u) > 1:
                    self.out_sec[u] = ro_u[1][1]
            ri_u = raw_in[u]
            ri_u.sort(key=lambda x: x[1], reverse=True)
            if ri_u:
                self.in_max[u] = ri_u[0][1]
                if len(ri_u) > 1:
                    self.in_sec[u] = ri_u[1][1]

        ub_out = sum(self.out_max)
        ub_in = sum(self.in_max)
        ub_avg = (ub_out + ub_in) // 2
        self.ub = min(ub_out, ub_in, ub_avg)

        self.out_adj = [[] for _ in range(n)]
        self.out_adj_prio = [[] for _ in range(n)]
        self.out_adj_warns = [[] for _ in range(n)]
        self.in_adj = [[] for _ in range(n)]
        self.in_adj_prio = [[] for _ in range(n)]

        for u in range(n):
            ro_u = raw_out[u]
            self.out_adj[u] = sorted(
                ro_u, key=lambda vw: (vw[1], self.out_max[vw[0]]), reverse=True
            )

            def prio_key(vw, u_idx=u):
                v, w = vw
                reg_v = w - self.in_sec[v]
                reg_u = w - self.out_sec[u_idx]
                in_d = len(raw_in[v])
                lifeline = 10 if in_d == 1 else (4 if in_d == 2 else 0)
                return (
                    w * 4
                    + reg_v * 2
                    + reg_u
                    + lifeline
                    + (self.out_max[v] >> 1)
                    - (len(raw_out[v]) >> 2)
                )

            def warns_key(vw):
                v, w = vw
                in_d = len(raw_in[v])
                lifeline = 8 if in_d == 1 else 0
                return w * 3 - len(raw_out[v]) + lifeline + (self.out_max[v] >> 2)

            self.out_adj_prio[u] = sorted(ro_u, key=prio_key, reverse=True)
            self.out_adj_warns[u] = sorted(ro_u, key=warns_key, reverse=True)

            ri_u = raw_in[u]
            self.in_adj[u] = sorted(
                ri_u, key=lambda uw: (uw[1], self.in_max[uw[0]]), reverse=True
            )
            self.in_adj_prio[u] = sorted(
                ri_u,
                key=lambda uw: (
                    uw[1] * 4
                    + (uw[1] - self.out_sec[uw[0]]) * 2
                    + (10 if len(raw_out[uw[0]]) == 1 else 0)
                    - (len(raw_in[uw[0]]) >> 2)
                ),
                reverse=True,
            )

        self.target_w = [-1] * n
        self.bubble_mark = [0] * n
        self.reach_mark = [0] * n
        self.dist_to_v = [0] * n
        self.edge_to_v = [0] * n
        self.edge_v_mark = [0] * n
        self.dfs_vis = [0] * n
        self.token = 0
        self.rev_adj = [[] for _ in range(n)]
        self.loc_adj = [[] for _ in range(n)]

    @classmethod
    def build_if_needed(cls, comp_kmers, best_word, rng, current_best_score):
        n = len(comp_kmers)
        if n * 20 <= current_best_score:
            return None
        kmer_set = set(comp_kmers)
        if len(best_word) > n * n // 2:
            solver = cls(comp_kmers, best_word, rng)
            return solver if solver.ub > current_best_score else None
        return cls._build_sparse(comp_kmers, kmer_set, best_word, rng, current_best_score)

    @classmethod
    def _build_sparse(cls, comp_kmers, kmer_set, best_word, rng, current_best_score):
        inst = cls.__new__(cls)
        inst.nodes_str = comp_kmers
        inst.n = len(comp_kmers)
        inst.rng = rng
        n = inst.n
        kmer_to_local = {s: i for i, s in enumerate(comp_kmers)}

        inst.w_lookup = [{} for _ in range(n)]
        inst.word_lookup = [{} for _ in range(n)]
        raw_out = [[] for _ in range(n)]
        raw_in = [[] for _ in range(n)]

        for (u_str, v_str), w_str in best_word.items():
            u = kmer_to_local.get(u_str)
            if u is not None:
                v = kmer_to_local.get(v_str)
                if v is not None and u != v:
                    w_len = len(w_str)
                    inst.w_lookup[u][v] = w_len
                    inst.word_lookup[u][v] = w_str
                    raw_out[u].append((v, w_len))
                    raw_in[v].append((u, w_len))

        inst.out_max = [0] * n
        inst.out_sec = [0] * n
        inst.in_max = [0] * n
        inst.in_sec = [0] * n

        for u in range(n):
            ro_u = raw_out[u]
            ro_u.sort(key=lambda x: x[1], reverse=True)
            if ro_u:
                inst.out_max[u] = ro_u[0][1]
                if len(ro_u) > 1:
                    inst.out_sec[u] = ro_u[1][1]
            ri_u = raw_in[u]
            ri_u.sort(key=lambda x: x[1], reverse=True)
            if ri_u:
                inst.in_max[u] = ri_u[0][1]
                if len(ri_u) > 1:
                    inst.in_sec[u] = ri_u[1][1]

        ub_out = sum(inst.out_max)
        ub_in = sum(inst.in_max)
        ub_avg = (ub_out + ub_in) // 2
        inst.ub = min(ub_out, ub_in, ub_avg)
        if inst.ub <= current_best_score:
            return None

        inst.out_adj = [[] for _ in range(n)]
        inst.out_adj_prio = [[] for _ in range(n)]
        inst.out_adj_warns = [[] for _ in range(n)]
        inst.in_adj = [[] for _ in range(n)]
        inst.in_adj_prio = [[] for _ in range(n)]

        for u in range(n):
            ro_u = raw_out[u]
            inst.out_adj[u] = sorted(
                ro_u, key=lambda vw: (vw[1], inst.out_max[vw[0]]), reverse=True
            )

            def prio_key(vw, u_idx=u):
                v, w = vw
                reg_v = w - inst.in_sec[v]
                reg_u = w - inst.out_sec[u_idx]
                in_d = len(raw_in[v])
                lifeline = 10 if in_d == 1 else (4 if in_d == 2 else 0)
                return (
                    w * 4
                    + reg_v * 2
                    + reg_u
                    + lifeline
                    + (inst.out_max[v] >> 1)
                    - (len(raw_out[v]) >> 2)
                )

            def warns_key(vw):
                v, w = vw
                in_d = len(raw_in[v])
                lifeline = 8 if in_d == 1 else 0
                return w * 3 - len(raw_out[v]) + lifeline + (inst.out_max[v] >> 2)

            inst.out_adj_prio[u] = sorted(ro_u, key=prio_key, reverse=True)
            inst.out_adj_warns[u] = sorted(ro_u, key=warns_key, reverse=True)

            ri_u = raw_in[u]
            inst.in_adj[u] = sorted(
                ri_u, key=lambda uw: (uw[1], inst.in_max[uw[0]]), reverse=True
            )
            inst.in_adj_prio[u] = sorted(
                ri_u,
                key=lambda uw: (
                    uw[1] * 4
                    + (uw[1] - inst.out_sec[uw[0]]) * 2
                    + (10 if len(raw_out[uw[0]]) == 1 else 0)
                    - (len(raw_in[uw[0]]) >> 2)
                ),
                reverse=True,
            )

        inst.target_w = [-1] * n
        inst.bubble_mark = [0] * n
        inst.reach_mark = [0] * n
        inst.dist_to_v = [0] * n
        inst.edge_to_v = [0] * n
        inst.edge_v_mark = [0] * n
        inst.dfs_vis = [0] * n
        inst.token = 0
        inst.rev_adj = [[] for _ in range(n)]
        inst.loc_adj = [[] for _ in range(n)]
        return inst

    def cycle_to_words(self, cycle):
        m = len(cycle)
        wl = self.word_lookup
        return [wl[cycle[i]][cycle[(i + 1) % m]] for i in range(m)]

    def cycle_to_nxt_prv(self, cycle):
        n = self.n
        nxt = [-1] * n
        prv = [-1] * n
        score = 0
        m = len(cycle)
        w_lu = self.w_lookup
        for i in range(m):
            u = cycle[i]
            v = cycle[(i + 1) % m]
            nxt[u] = v
            prv[v] = u
            score += w_lu[u][v]
        return nxt, prv, score, m

    def extract_cycle(self, nxt):
        n = self.n
        start = -1
        for i in range(n):
            if nxt[i] != -1:
                start = i
                break
        if start == -1:
            return None, 0
        cycle = []
        vis = [False] * n
        curr = start
        score = 0
        w_lu = self.w_lookup
        while not vis[curr]:
            vis[curr] = True
            cycle.append(curr)
            nx = nxt[curr]
            if nx == -1:
                return None, 0
            w = w_lu[curr].get(nx, 0)
            if w == 0:
                return None, 0
            score += w
            curr = nx
        if curr != start:
            return None, 0
        return cycle, score

    def exact_small_scc(self, best_score, deadline):
        n = self.n
        best_cyc = None
        w_lu = self.w_lookup
        out_a = self.out_adj_prio
        out_m = self.out_max

        for start in range(n):
            if time.perf_counter() >= deadline:
                break
            rem_ub = sum(out_m[i] for i in range(start, n))
            if rem_ub <= best_score:
                break
            vis = [False] * n
            vis[start] = True
            path = [start]
            idx_stack = [0]
            w_stack = [0]
            rem_stack = [rem_ub - out_m[start]]
            steps = 0
            while path and steps < 40000:
                curr = path[-1]
                adj = out_a[curr]
                i = idx_stack[-1]
                advanced = False
                while i < len(adj):
                    nxt_v, w = adj[i]
                    i += 1
                    if nxt_v == start:
                        tot = w_stack[-1] + w
                        if tot > best_score:
                            best_score = tot
                            best_cyc = path[:]
                    elif nxt_v > start and not vis[nxt_v]:
                        if w_stack[-1] + w + rem_stack[-1] > best_score:
                            idx_stack[-1] = i
                            vis[nxt_v] = True
                            path.append(nxt_v)
                            w_stack.append(w_stack[-1] + w)
                            rem_stack.append(rem_stack[-1] - out_m[nxt_v])
                            idx_stack.append(0)
                            steps += 1
                            advanced = True
                            break
                if not advanced:
                    p = path.pop()
                    vis[p] = False
                    w_stack.pop()
                    rem_stack.pop()
                    idx_stack.pop()
        return best_cyc, best_score

    def construct_cycle(self, seed, adj_out, adj_in, randomize=False):
        n = self.n
        in_path = [False] * n
        in_path[seed] = True
        right_path = [seed]
        rng = self.rng

        curr = seed
        while True:
            adj = adj_out[curr]
            nxt_node = -1
            if not randomize:
                for v, _ in adj:
                    if not in_path[v]:
                        nxt_node = v
                        break
            else:
                cands = []
                for v, _ in adj:
                    if not in_path[v]:
                        cands.append(v)
                        if len(cands) >= 3:
                            break
                if cands:
                    nxt_node = cands[rng.randrange(len(cands))]
            if nxt_node == -1:
                break
            in_path[nxt_node] = True
            right_path.append(nxt_node)
            curr = nxt_node

        left_path = []
        curr = seed
        while True:
            adj = adj_in[curr]
            prv_node = -1
            if not randomize:
                for u, _ in adj:
                    if not in_path[u]:
                        prv_node = u
                        break
            else:
                cands = []
                for u, _ in adj:
                    if not in_path[u]:
                        cands.append(u)
                        if len(cands) >= 3:
                            break
                if cands:
                    prv_node = cands[rng.randrange(len(cands))]
            if prv_node == -1:
                break
            in_path[prv_node] = True
            left_path.append(prv_node)
            curr = prv_node

        if left_path:
            left_path.reverse()
            full_path = left_path + right_path
        else:
            full_path = right_path

        plen = len(full_path)
        pos = [-1] * n
        pref_w = [0] * plen
        w_lu = self.w_lookup
        pos[full_path[0]] = 0
        for i in range(1, plen):
            u = full_path[i - 1]
            v = full_path[i]
            pos[v] = i
            pref_w[i] = pref_w[i - 1] + w_lu[u][v]

        best_c_score = -1
        best_i = 0
        best_j = 0
        start_j = max(1, plen - 60)
        for j in range(start_j, plen):
            vj = full_path[j]
            pw_j = pref_w[j]
            for vi, w_back in adj_out[vj]:
                i = pos[vi]
                if 0 <= i < j:
                    sc = pw_j - pref_w[i] + w_back
                    if sc > best_c_score:
                        best_c_score = sc
                        best_i = i
                        best_j = j

        if best_c_score == -1:
            end_v = full_path[-1]
            for vi, w_back in adj_out[end_v]:
                i = pos[vi]
                if 0 <= i < plen - 1:
                    best_i = i
                    best_j = plen - 1
                    break

        cycle = full_path[best_i : best_j + 1]
        return self.cycle_to_nxt_prv(cycle)

    def try_reinsert_vertex(self, ej, nxt, prv, score, cycle_len):
        best_d = 0
        best_u = -1
        w_lu = self.w_lookup
        w_ej = w_lu[ej]
        for pu, w_pu in self.in_adj[ej]:
            pv = nxt[pu]
            if pv != -1:
                w_ev = w_ej.get(pv, 0)
                if w_ev > 0:
                    d = w_pu + w_ev - w_lu[pu][pv]
                    if d > best_d:
                        best_d = d
                        best_u = pu
        if best_u != -1:
            pv = nxt[best_u]
            nxt[best_u] = ej
            prv[ej] = best_u
            nxt[ej] = pv
            prv[pv] = ej
            score += best_d
            cycle_len += 1
        return score, cycle_len

    def fast_1vertex_insertions_and_swaps(self, nxt, prv, score, cycle_len):
        n = self.n
        w_lu = self.w_lookup
        out_a = self.out_adj
        improved = True
        while improved:
            improved = False
            for u in range(n):
                v = nxt[u]
                if v == -1:
                    continue
                while True:
                    v = nxt[u]
                    w_uv = w_lu[u][v]
                    best_d = 0
                    best_x = -1
                    for x, w_ux in out_a[u]:
                        if w_ux + 20 <= w_uv + best_d:
                            break
                        if nxt[x] == -1:
                            w_xv = w_lu[x].get(v, 0)
                            if w_xv > 0:
                                d = w_ux + w_xv - w_uv
                                if d > best_d:
                                    best_d = d
                                    best_x = x
                    if best_x != -1:
                        nxt[u] = best_x
                        prv[best_x] = u
                        nxt[best_x] = v
                        prv[v] = best_x
                        score += best_d
                        cycle_len += 1
                        improved = True
                    else:
                        break

            for x in range(n):
                v = nxt[x]
                if v == -1:
                    continue
                u = prv[x]
                w_cur = w_lu[u][x] + w_lu[x][v]
                if w_cur >= 40:
                    continue
                best_w = w_cur
                best_y = -1
                for y, w_uy in out_a[u]:
                    if w_uy + 20 <= best_w:
                        break
                    if nxt[y] == -1:
                        w_yv = w_lu[y].get(v, 0)
                        if w_yv > 0 and w_uy + w_yv > best_w:
                            best_w = w_uy + w_yv
                            best_y = y
                if best_y != -1:
                    nxt[x] = -1
                    prv[x] = -1
                    nxt[u] = best_y
                    prv[best_y] = u
                    nxt[best_y] = v
                    prv[v] = best_y
                    score += best_w - w_cur
                    improved = True
                    score, cycle_len = self.try_reinsert_vertex(
                        x, nxt, prv, score, cycle_len
                    )
        return score, cycle_len

    def relocate_cycle_vertices(self, nxt, prv, score, cycle_len):
        if cycle_len < 3:
            return score, cycle_len
        n = self.n
        w_lu = self.w_lookup
        out_a = self.out_adj
        in_a = self.in_adj
        for x in range(n):
            b = nxt[x]
            if b == -1:
                continue
            a = prv[x]
            if a == b:
                continue
            w_ax_xb = w_lu[a][x] + w_lu[x][b]
            best_rem = -1000000
            best_z = -2

            w_ab = w_lu[a].get(b, 0)
            if w_ab > 0:
                best_rem = w_ab - w_ax_xb
                best_z = -1

            for z, w_az in out_a[a]:
                if w_az + 20 - w_ax_xb <= best_rem:
                    break
                if nxt[z] == -1:
                    w_zb = w_lu[z].get(b, 0)
                    if w_zb > 0:
                        rem_z = w_az + w_zb - w_ax_xb
                        if rem_z > best_rem:
                            best_rem = rem_z
                            best_z = z

            if best_z == -2:
                continue

            best_gain = 0
            best_u = -1
            w_x = w_lu[x]
            for u, w_ux in in_a[x]:
                if w_ux + 20 - 3 + best_rem <= best_gain:
                    break
                v = nxt[u]
                if v != -1 and u != a and u != x:
                    w_xv = w_x.get(v, 0)
                    if w_xv > 0:
                        ins_gain = w_ux + w_xv - w_lu[u][v]
                        tot_gain = best_rem + ins_gain
                        if tot_gain > best_gain:
                            best_gain = tot_gain
                            best_u = u

            if best_u != -1:
                if best_z == -1:
                    nxt[a] = b
                    prv[b] = a
                else:
                    nxt[a] = best_z
                    prv[best_z] = a
                    nxt[best_z] = b
                    prv[b] = best_z
                    cycle_len += 1
                v = nxt[best_u]
                nxt[best_u] = x
                prv[x] = best_u
                nxt[x] = v
                prv[v] = x
                score += best_gain
        return score, cycle_len

    def meet_in_the_middle_ear_search(self, nxt, prv, score, cycle_len, max_r=4):
        if cycle_len <= 2:
            return score, cycle_len
        n = self.n
        w_lu = self.w_lookup
        out_p = self.out_adj_prio
        target_w = self.target_w
        c_list = [0] * (max_r + 1)

        for u in range(n):
            if nxt[u] == -1:
                continue
            r_lim = min(max_r, cycle_len - 1)
            curr = u
            cum_w = 0
            actual_r = 0
            for r in range(1, r_lim + 1):
                nx = nxt[curr]
                if nx == -1 or nx == u:
                    break
                cum_w += w_lu[curr][nx]
                c_list[r] = nx
                target_w[nx] = cum_w
                curr = nx
                actual_r = r

            if actual_r == 0:
                continue

            best_delta = 0
            best_path = None
            best_target = -1

            adj_u = out_p[u]
            cnt1 = 0
            for x, w1 in adj_u:
                if nxt[x] != -1:
                    continue
                cnt1 += 1
                if cnt1 > 12:
                    break
                w_x = w_lu[x]
                for r in range(1, actual_r + 1):
                    ck = c_list[r]
                    w_end = w_x.get(ck, 0)
                    if w_end > 0:
                        d = w1 + w_end - target_w[ck]
                        if d > best_delta:
                            best_delta = d
                            best_path = (x,)
                            best_target = r

                cnt2 = 0
                for y, w_xy in out_p[x]:
                    if nxt[y] != -1 or y == x:
                        continue
                    cnt2 += 1
                    if cnt2 > 8:
                        break
                    w2 = w1 + w_xy
                    w_y = w_lu[y]
                    for r in range(1, actual_r + 1):
                        ck = c_list[r]
                        w_end = w_y.get(ck, 0)
                        if w_end > 0:
                            d = w2 + w_end - target_w[ck]
                            if d > best_delta:
                                best_delta = d
                                best_path = (x, y)
                                best_target = r

                    cnt3 = 0
                    for z, w_yz in out_p[y]:
                        if nxt[z] != -1 or z == x or z == y:
                            continue
                        cnt3 += 1
                        if cnt3 > 5:
                            break
                        w3 = w2 + w_yz
                        w_z = w_lu[z]
                        for r in range(1, actual_r + 1):
                            ck = c_list[r]
                            w_end = w_z.get(ck, 0)
                            if w_end > 0:
                                d = w3 + w_end - target_w[ck]
                                if d > best_delta:
                                    best_delta = d
                                    best_path = (x, y, z)
                                    best_target = r

            for r in range(1, actual_r + 1):
                target_w[c_list[r]] = -1

            if best_delta > 0:
                ejected = []
                for r in range(1, best_target):
                    ej = c_list[r]
                    nxt[ej] = -1
                    prv[ej] = -1
                    ejected.append(ej)
                target_node = c_list[best_target]
                prev_node = u
                for p in best_path:
                    nxt[prev_node] = p
                    prv[p] = prev_node
                    prev_node = p
                nxt[prev_node] = target_node
                prv[target_node] = prev_node
                score += best_delta
                cycle_len += len(best_path) - (best_target - 1)
                for ej in ejected:
                    score, cycle_len = self.try_reinsert_vertex(
                        ej, nxt, prv, score, cycle_len
                    )

        return score, cycle_len

    def bubble_lns_step(
        self, u, K, max_bubble, max_steps, adj_choice, nxt, prv, score, cycle_len
    ):
        if nxt[u] == -1 or cycle_len <= 2:
            return score, cycle_len, False
        K = min(K, cycle_len - 1)
        w_lu = self.w_lookup

        c_seg = []
        curr = u
        old_w = 0
        for _ in range(K - 1):
            nx = nxt[curr]
            if nx == -1 or nx == u:
                return score, cycle_len, False
            old_w += w_lu[curr][nx]
            c_seg.append(nx)
            curr = nx
        v = nxt[curr]
        if v == -1 or v == u:
            return score, cycle_len, False
        old_w += w_lu[curr][v]

        self.token += 1
        tok = self.token
        b_mark = self.bubble_mark
        r_mark = self.reach_mark
        dist_v = self.dist_to_v
        edge_v = self.edge_to_v
        ev_mark = self.edge_v_mark
        dfs_v = self.dfs_vis
        rev_a = self.rev_adj
        loc_a = self.loc_adj

        bubble_nodes = list(c_seg)
        for x in bubble_nodes:
            b_mark[x] = tok

        q = [u] + bubble_nodes
        idx = 0
        out_p = self.out_adj_prio
        while idx < len(q) and len(bubble_nodes) < max_bubble:
            c_node = q[idx]
            idx += 1
            for y, _ in out_p[c_node]:
                if nxt[y] == -1 and b_mark[y] != tok:
                    b_mark[y] = tok
                    bubble_nodes.append(y)
                    q.append(y)
                    if len(bubble_nodes) >= max_bubble:
                        break

        if len(bubble_nodes) < max_bubble:
            in_p = self.in_adj_prio
            for c_node in (v, *reversed(c_seg)):
                if len(bubble_nodes) >= max_bubble:
                    break
                for y, _ in in_p[c_node]:
                    if nxt[y] == -1 and b_mark[y] != tok:
                        b_mark[y] = tok
                        bubble_nodes.append(y)
                        if len(bubble_nodes) >= max_bubble:
                            break

        if not bubble_nodes:
            return score, cycle_len, False

        for x in bubble_nodes:
            rev_a[x].clear()
        rev_v = []

        out_a = self.out_adj
        for x in bubble_nodes:
            for y, w in out_a[x]:
                if y == v:
                    ev_mark[x] = tok
                    edge_v[x] = w
                    rev_v.append(x)
                elif b_mark[y] == tok:
                    rev_a[y].append(x)

        u_neighbors = []
        for y, w in adj_choice[u]:
            if b_mark[y] == tok:
                u_neighbors.append((y, w))
                rev_a[y].append(u)

        if not rev_v or not u_neighbors:
            return score, cycle_len, False

        bfs_q = []
        for x in rev_v:
            if r_mark[x] != tok:
                r_mark[x] = tok
                dist_v[x] = 1
                bfs_q.append(x)

        idx = 0
        u_reached = False
        while idx < len(bfs_q):
            c_node = bfs_q[idx]
            idx += 1
            nd = dist_v[c_node] + 1
            for px in rev_a[c_node]:
                if px == u:
                    u_reached = True
                elif r_mark[px] != tok:
                    r_mark[px] = tok
                    dist_v[px] = nd
                    bfs_q.append(px)

        if not u_reached:
            return score, cycle_len, False

        if len(bfs_q) == K - 1:
            tot_e = len(rev_v)
            for x in bfs_q:
                tot_e += len(rev_a[x])
            if tot_e <= K:
                return score, cycle_len, False

        for x in bfs_q:
            loc_a[x] = [(y, w) for y, w in adj_choice[x] if r_mark[y] == tok]
        loc_a[u] = [(y, w) for y, w in u_neighbors if r_mark[y] == tok]

        best_w = old_w
        best_path = None
        dfs_v[u] = tok
        path = [u]
        w_stack = [0]
        idx_stack = [0]
        steps = 0
        consec_bt = 0
        rng = self.rng

        while path and steps < max_steps:
            curr_n = path[-1]
            adj = loc_a[curr_n]
            i = idx_stack[-1]
            advanced = False
            while i < len(adj):
                ny, w = adj[i]
                i += 1
                if dfs_v[ny] != tok:
                    idx_stack[-1] = i
                    dfs_v[ny] = tok
                    nw = w_stack[-1] + w
                    path.append(ny)
                    w_stack.append(nw)
                    idx_stack.append(0)
                    steps += 1
                    consec_bt = 0
                    advanced = True
                    if ev_mark[ny] == tok:
                        tot = nw + edge_v[ny]
                        if tot > best_w:
                            best_w = tot
                            best_path = path[1:]
                    break
            if not advanced:
                popped = path.pop()
                dfs_v[popped] = 0
                w_stack.pop()
                idx_stack.pop()
                consec_bt += 1
                if consec_bt >= 14 and len(path) > 2:
                    t_len = rng.randint(1, len(path) - 1)
                    while len(path) > t_len:
                        p = path.pop()
                        dfs_v[p] = 0
                        w_stack.pop()
                        idx_stack.pop()
                    consec_bt = 0

        for p in path:
            dfs_v[p] = 0

        if best_path is not None:
            for x in c_seg:
                nxt[x] = -1
                prv[x] = -1
            prev_n = u
            for p in best_path:
                nxt[prev_n] = p
                prv[p] = prev_n
                prev_n = p
            nxt[prev_n] = v
            prv[v] = prev_n
            score += best_w - old_w
            cycle_len += len(best_path) - len(c_seg)
            for x in c_seg:
                if nxt[x] == -1:
                    score, cycle_len = self.try_reinsert_vertex(
                        x, nxt, prv, score, cycle_len
                    )
            return score, cycle_len, True

        return score, cycle_len, False

    def apply_ejection_kick(self, nxt, prv, score, cycle_len):
        if cycle_len < 10:
            return score, cycle_len
        n = self.n
        rng = self.rng
        w_lu = self.w_lookup
        out_p = self.out_adj_prio
        c_nodes = [i for i in range(n) if nxt[i] != -1]
        rng.shuffle(c_nodes)

        for u in c_nodes[:25]:
            if nxt[u] == -1:
                continue
            r_lim = min(10, cycle_len - 2)
            c_seg = []
            curr = u
            cum_w = 0
            c_map = {}
            for r in range(1, r_lim + 1):
                nx = nxt[curr]
                if nx == -1 or nx == u:
                    break
                cum_w += w_lu[curr][nx]
                c_seg.append(nx)
                if r >= 3:
                    c_map[nx] = (r, cum_w)
                curr = nx
            if not c_map:
                continue

            for x, w1 in out_p[u]:
                if nxt[x] != -1:
                    continue
                for y, w2 in out_p[x]:
                    if nxt[y] != -1 or y == x:
                        continue
                    for z, w3 in out_p[y]:
                        if z in c_map:
                            r_idx, old_w = c_map[z]
                            new_w = w1 + w2 + w3
                            if new_w >= old_w - 30:
                                ejected = c_seg[: r_idx - 1]
                                for ej in ejected:
                                    nxt[ej] = -1
                                    prv[ej] = -1
                                nxt[u] = x
                                prv[x] = u
                                nxt[x] = y
                                prv[y] = x
                                nxt[y] = z
                                prv[z] = y
                                score += new_w - old_w
                                cycle_len += 2 - len(ejected)
                                rng.shuffle(ejected)
                                for ej in ejected:
                                    score, cycle_len = self.try_reinsert_vertex(
                                        ej, nxt, prv, score, cycle_len
                                    )
                                return score, cycle_len
        return score, cycle_len

    def full_local_polish(self, nxt, prv, score, cycle_len, deadline):
        while time.perf_counter() < deadline:
            old_s = score
            score, cycle_len = self.fast_1vertex_insertions_and_swaps(
                nxt, prv, score, cycle_len
            )
            if time.perf_counter() >= deadline:
                break
            score, cycle_len = self.meet_in_the_middle_ear_search(
                nxt, prv, score, cycle_len, max_r=4
            )
            if time.perf_counter() >= deadline:
                break
            score, cycle_len = self.relocate_cycle_vertices(nxt, prv, score, cycle_len)
            if score > old_s:
                score, cycle_len = self.fast_1vertex_insertions_and_swaps(
                    nxt, prv, score, cycle_len
                )
            else:
                break
        return score, cycle_len

    def solve(self, best_global_score, deadline, quick_only=False):
        n = self.n
        rng = self.rng
        if n <= 22 and not quick_only:
            ex_cyc, ex_score = self.exact_small_scc(best_global_score, deadline)
            if ex_cyc is not None and ex_score > best_global_score:
                best_global_score = ex_score
                if best_global_score >= self.ub or time.perf_counter() >= deadline:
                    return ex_cyc, best_global_score
        else:
            ex_cyc = None

        seeds = list(range(n))
        seeds.sort(
            key=lambda u: self.out_max[u] + self.in_max[u] + len(self.out_adj[u]),
            reverse=True,
        )

        best_nxt = None
        best_prv = None
        best_score = -1
        best_len = 0

        if ex_cyc is not None:
            best_nxt, best_prv, best_score, best_len = self.cycle_to_nxt_prv(ex_cyc)

        adj_pairs = [
            (self.out_adj_prio, self.in_adj_prio, False),
            (self.out_adj_warns, self.in_adj_prio, False),
            (self.out_adj, self.in_adj, False),
            (self.out_adj_prio, self.in_adj_prio, True),
            (self.out_adj_warns, self.in_adj_prio, True),
        ]

        num_starts = 6 if quick_only else min(18, max(8, n // 20))
        candidates = []

        for idx in range(num_starts):
            if time.perf_counter() >= deadline:
                break
            seed = seeds[idx % len(seeds)] if idx < 10 else rng.randrange(n)
            ao, ai, rand_flag = adj_pairs[idx % len(adj_pairs)]
            nxt, prv, sc, clen = self.construct_cycle(seed, ao, ai, randomize=rand_flag)
            sc, clen = self.fast_1vertex_insertions_and_swaps(nxt, prv, sc, clen)
            candidates.append((sc, clen, nxt, prv))
            if sc > best_score:
                best_score = sc
                best_len = clen
                best_nxt = nxt[:]
                best_prv = prv[:]
                if best_score >= self.ub:
                    break

        if best_nxt is None:
            nxt, prv, sc, clen = self.construct_cycle(
                0, self.out_adj_prio, self.in_adj_prio, False
            )
            best_nxt, best_prv, best_score, best_len = nxt, prv, sc, clen

        candidates.sort(key=lambda x: x[0], reverse=True)
        top_k = 1 if quick_only else min(3, len(candidates))

        for i in range(top_k):
            if time.perf_counter() >= deadline or best_score >= self.ub:
                break
            sc, clen, nxt, prv = candidates[i]
            sc, clen = self.full_local_polish(nxt, prv, sc, clen, deadline)
            if sc > best_score:
                best_score = sc
                best_len = clen
                best_nxt = nxt[:]
                best_prv = prv[:]

        if quick_only or best_score >= self.ub or time.perf_counter() >= deadline:
            cyc, final_sc = self.extract_cycle(best_nxt)
            return cyc, final_sc

        nxt = best_nxt[:]
        prv = best_prv[:]
        score = best_score
        cycle_len = best_len

        t_last_improve = time.perf_counter()
        patience = 1.2 if n <= 50 else (2.8 if n <= 150 else 5.5)
        window_configs = [
            (8, 110, 260),
            (16, 140, 320),
            (28, 170, 380),
            (45, 210, 450),
            (65, 250, 520),
        ]
        adj_choices = [self.out_adj_prio, self.out_adj_warns, self.out_adj]
        pass_idx = 0

        while time.perf_counter() < deadline and best_score < self.ub:
            now = time.perf_counter()
            if now - t_last_improve > patience:
                break

            K, max_b, max_st = window_configs[pass_idx % len(window_configs)]
            if pass_idx % 4 == 3:
                adj_c = [
                    sorted(
                        self.out_adj[u],
                        key=lambda vw: vw[1] * 3 + rng.randint(0, 10),
                        reverse=True,
                    )
                    for u in range(n)
                ]
            else:
                adj_c = adj_choices[pass_idx % len(adj_choices)]
            pass_idx += 1

            cur_cyc, _ = self.extract_cycle(nxt)
            if not cur_cyc:
                nxt = best_nxt[:]
                prv = best_prv[:]
                score = best_score
                cycle_len = best_len
                cur_cyc, _ = self.extract_cycle(nxt)
                if not cur_cyc:
                    break

            m = len(cur_cyc)
            stride = max(1, min(K // 3, 8))
            offset = rng.randrange(stride) if stride > 1 else 0
            pass_improved = False

            for idx_c in range(offset, m, stride):
                if time.perf_counter() >= deadline:
                    break
                u = cur_cyc[idx_c]
                if nxt[u] == -1:
                    continue
                score, cycle_len, imp = self.bubble_lns_step(
                    u, K, max_b, max_st, adj_c, nxt, prv, score, cycle_len
                )
                if imp:
                    pass_improved = True
                    score, cycle_len = self.fast_1vertex_insertions_and_swaps(
                        nxt, prv, score, cycle_len
                    )
                    if score > best_score:
                        best_score = score
                        best_len = cycle_len
                        best_nxt = nxt[:]
                        best_prv = prv[:]
                        t_last_improve = time.perf_counter()
                        if best_score >= self.ub:
                            break

            if time.perf_counter() >= deadline or best_score >= self.ub:
                break

            if pass_improved:
                score, cycle_len = self.full_local_polish(
                    nxt, prv, score, cycle_len, deadline
                )
                if score > best_score:
                    best_score = score
                    best_len = cycle_len
                    best_nxt = nxt[:]
                    best_prv = prv[:]
                    t_last_improve = time.perf_counter()
            else:
                if pass_idx % 3 == 0:
                    nxt = best_nxt[:]
                    prv = best_prv[:]
                    score = best_score
                    cycle_len = best_len
                    score, cycle_len = self.apply_ejection_kick(
                        nxt, prv, score, cycle_len
                    )
                    score, cycle_len = self.full_local_polish(
                        nxt, prv, score, cycle_len, deadline
                    )
                    if score > best_score:
                        best_score = score
                        best_len = cycle_len
                        best_nxt = nxt[:]
                        best_prv = prv[:]
                        t_last_improve = time.perf_counter()
                elif pass_idx % 5 == 0:
                    seed = rng.randrange(n)
                    ao, ai, _ = adj_pairs[rng.randrange(len(adj_pairs))]
                    nxt, prv, score, cycle_len = self.construct_cycle(
                        seed, ao, ai, randomize=True
                    )
                    score, cycle_len = self.full_local_polish(
                        nxt, prv, score, cycle_len, deadline
                    )
                    if score > best_score:
                        best_score = score
                        best_len = cycle_len
                        best_nxt = nxt[:]
                        best_prv = prv[:]
                        t_last_improve = time.perf_counter()
                    else:
                        nxt = best_nxt[:]
                        prv = best_prv[:]
                        score = best_score
                        cycle_len = best_len

        cyc, final_sc = self.extract_cycle(best_nxt)
        return cyc, final_sc


def solve_round(k, words, t_start):
    hard_deadline = t_start + 17.2
    rng = random.Random(42 + k * 1000 + len(words))
    word_set = set(words)

    best_word = {}
    best_self_word = ""
    for w in words:
        u = w[:k]
        v = w[-k:]
        if u == v:
            if len(w) > len(best_self_word):
                best_self_word = w
        else:
            pair = (u, v)
            old = best_word.get(pair)
            if old is None or len(w) > len(old):
                best_word[pair] = w

    best_wreath = [best_self_word] if best_self_word else []
    best_score = len(best_self_word) if best_self_word else 0

    sccs = peel_and_find_sccs(best_word)
    if not sccs:
        if not best_wreath:
            for w in words:
                if w[:k] == w[-k:]:
                    return [w]
        return best_wreath

    sccs.sort(key=len, reverse=True)
    solvers = []
    for comp in sccs:
        if time.perf_counter() >= hard_deadline:
            break
        sol = SCCSolver.build_if_needed(comp, best_word, rng, best_score)
        if sol is not None:
            solvers.append(sol)

    solvers.sort(key=lambda s: s.ub, reverse=True)

    for idx, sol in enumerate(solvers):
        now = time.perf_counter()
        if now >= hard_deadline or sol.ub <= best_score:
            continue
        q_deadline = min(hard_deadline, now + (0.25 if idx == 0 else 0.08))
        cyc, sc = sol.solve(best_score, q_deadline, quick_only=True)
        if cyc is not None and sc > best_score:
            cand_wreath = sol.cycle_to_words(cyc)
            ok, v_sc = verify_wreath(cand_wreath, k, word_set)
            if ok and v_sc > best_score:
                best_score = v_sc
                best_wreath = cand_wreath

    active_solvers = [s for s in solvers if s.ub > best_score]
    for idx, sol in enumerate(active_solvers):
        now = time.perf_counter()
        if now >= hard_deadline or sol.ub <= best_score:
            continue
        rem_solvers = sum(1 for s in active_solvers[idx:] if s.ub > best_score)
        scc_deadline = (
            hard_deadline
            if rem_solvers <= 1
            else min(hard_deadline, now + (hard_deadline - now) * 0.75)
        )
        cyc, sc = sol.solve(best_score, scc_deadline, quick_only=False)
        if cyc is not None and sc > best_score:
            cand_wreath = sol.cycle_to_words(cyc)
            ok, v_sc = verify_wreath(cand_wreath, k, word_set)
            if ok and v_sc > best_score:
                best_score = v_sc
                best_wreath = cand_wreath

    return best_wreath


def main():
    botname = os.environ.get("BOTNAME", "")
    if not botname:
        sys.exit(1)

    sock = socket.create_connection(("localhost", 7474))
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass

    sock.sendall(f"{botname}\n".encode("ascii"))
    rfile = sock.makefile("r", encoding="ascii", newline="\n")

    try:
        while True:
            line = rfile.readline()
            if not line:
                break
            line = line.rstrip("\r\n")
            if line == "TOURNAMENT_END":
                break
            if line.startswith("ROUND "):
                parts = line.split()
                k = int(parts[2])
                num_words = int(parts[3])
                words = [rfile.readline().rstrip("\r\n") for _ in range(num_words)]
                t_start = time.perf_counter()

                gc.disable()
                try:
                    wreath = solve_round(k, words, t_start)
                finally:
                    gc.enable()

                payload = "\n".join(wreath) + "\nEND\n"
                sock.sendall(payload.encode("ascii"))

                resp1 = rfile.readline()
                if not resp1:
                    break
                resp2 = rfile.readline()
                if not resp2:
                    break
                gc.collect()
    finally:
        try:
            rfile.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
