# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: grok-4
# Job-shop bot: dispatch rules, beam search, critical-path tabu, machine reopt.
import gc
import heapq
import os
import random
import socket
import sys
import time

INF = 10 ** 18
BUDGET = 28.3


def schrage(ops):
    n = len(ops)
    by_r = sorted(ops, key=lambda t: (t[1], -t[3], t[0]))
    seq = []
    heap = []
    t = 0
    i = 0
    while len(seq) < n:
        while i < n and by_r[i][1] <= t:
            job, r, p, q = by_r[i]
            heapq.heappush(heap, (-q, job, p))
            i += 1
        if not heap:
            t = by_r[i][1]
            continue
        negq, job, p = heapq.heappop(heap)
        seq.append(job)
        t += p
    return seq


def copy_order(order):
    return [seq[:] for seq in order]


def fallback(jobs):
    mcount = 0
    for route in jobs:
        for m, _p in route:
            if m + 1 > mcount:
                mcount = m + 1
    mach_free = [0] * mcount
    starts = []
    for route in jobs:
        t = 0
        st = []
        for m, p in route:
            s = mach_free[m] if mach_free[m] > t else t
            st.append(s)
            t = s + p
            mach_free[m] = t
        starts.append(st)
    return starts


def trivial(jobs):
    t = 0
    starts = []
    for route in jobs:
        st = []
        for _m, p in route:
            st.append(t)
            t += p
        starts.append(st)
    return starts


def validate(jobs, starts):
    if not jobs or not starts or len(starts) != len(jobs):
        return False
    J = len(jobs)
    M = len(jobs[0])
    by_m = {}
    for j in range(J):
        if len(jobs[j]) != M or len(starts[j]) != M:
            return False
        t = 0
        for k in range(M):
            m, p = jobs[j][k]
            s = starts[j][k]
            if s < t or s > 10000000:
                return False
            t = s + p
            bucket = by_m.get(m)
            if bucket is None:
                bucket = []
                by_m[m] = bucket
            bucket.append((s, t))
    for ivs in by_m.values():
        ivs.sort()
        for a in range(len(ivs) - 1):
            if ivs[a + 1][0] < ivs[a][1]:
                return False
    return True


class LineReader:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def readline(self):
        buf = self.buf
        while b"\n" not in buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                self.buf = b""
                if buf:
                    return buf.decode("ascii", "replace").rstrip("\r")
                return None
            buf += chunk
        line, buf = buf.split(b"\n", 1)
        self.buf = buf
        return line.decode("ascii", "replace").rstrip("\r")


class Solver:
    def __init__(self, jobs):
        self.J = len(jobs)
        self.M = len(jobs[0])
        J = self.J
        M = self.M
        self.N = J * M
        self.machine = [[0] * M for _ in range(J)]
        self.dur = [[0] * M for _ in range(J)]
        self.som = [[0] * M for _ in range(J)]
        self.dur_flat = [0] * (J * M)
        self.rem = [[0] * (M + 1) for _ in range(J)]
        for j, route in enumerate(jobs):
            for k, (m, p) in enumerate(route):
                self.machine[j][k] = m
                self.dur[j][k] = p
                self.som[j][m] = k
                self.dur_flat[j * M + k] = p
            s = 0
            for k in range(M - 1, -1, -1):
                s += self.dur[j][k]
                self.rem[j][k] = s
            self.rem[j][M] = 0
        N = self.N
        self.ES = [0] * N
        self.indeg = [0] * N
        self.msucc = [-1] * N
        self.qtail = [0] * N
        self.q = [0] * (N + 5)
        self.topo = [0] * (N + 5)
        self.best_ms = INF
        self.best_order = None
        self.best_starts = None
        self.elite = []
        self.last_improve = 0.0
        self.lb = self._calc_lb()

    def _calc_lb(self):
        J = self.J
        M = self.M
        dur = self.dur
        machine = self.machine
        lb = 0
        mach_load = [0] * M
        min_h = [INF] * M
        min_t = [INF] * M
        for j in range(J):
            total = 0
            pref = 0
            for k in range(M):
                p = dur[j][k]
                total += p
                m = machine[j][k]
                mach_load[m] += p
                if pref < min_h[m]:
                    min_h[m] = pref
                pref += p
            if total > lb:
                lb = total
            suff = 0
            for k in range(M - 1, -1, -1):
                m = machine[j][k]
                if suff < min_t[m]:
                    min_t[m] = suff
                suff += dur[j][k]
        for m in range(M):
            if mach_load[m] > lb:
                lb = mach_load[m]
            if min_h[m] < INF and min_t[m] < INF:
                bound = min_h[m] + mach_load[m] + min_t[m]
                if bound > lb:
                    lb = bound
        return lb

    def _snapshot(self):
        M = self.M
        ES = self.ES
        out = []
        for j in range(self.J):
            base = j * M
            out.append(ES[base:base + M])
        return out

    def _remember_elite(self, order, ms):
        for em, _seq in self.elite:
            if em == ms:
                return
        if len(self.elite) >= 6 and ms >= self.elite[-1][0]:
            return
        self.elite.append((ms, copy_order(order)))
        self.elite.sort(key=lambda x: x[0])
        if len(self.elite) > 6:
            del self.elite[-1]

    def _capture(self, order, ms):
        if ms < self.best_ms:
            self.best_ms = ms
            self.best_order = copy_order(order)
            self.best_starts = self._snapshot()
            self.last_improve = time.perf_counter()
            self._remember_elite(order, ms)
            return True
        return False

    def _consider_order(self, order):
        ms = self._schedule(order, -1, False, -1)
        if ms < 0:
            return -1
        self._remember_elite(order, ms)
        if ms < self.best_ms:
            self.best_ms = ms
            self.best_order = copy_order(order)
            self.best_starts = self._snapshot()
            self.last_improve = time.perf_counter()
        return ms

    def _flow(self):
        M = self.M
        last = M - 1
        ES = self.ES
        dur = self.dur_flat
        total = 0
        for j in range(self.J):
            u = j * M + last
            total += ES[u] + dur[u]
        return total

    def _schedule(self, order, skip_m=-1, tails=False, abort_ms=-1):
        J = self.J
        M = self.M
        N = self.N
        dur = self.dur_flat
        som = self.som
        indeg = self.indeg
        ES = self.ES
        msucc = self.msucc
        q = self.q
        topo = self.topo
        M1 = M - 1

        for i in range(N):
            indeg[i] = 0
            ES[i] = 0
            msucc[i] = -1

        for j in range(J):
            base = j * M
            for k in range(1, M):
                indeg[base + k] = 1

        for m in range(M):
            if m == skip_m:
                continue
            seq = order[m]
            prev = -1
            for j in seq:
                k = som[j][m]
                u = j * M + k
                if prev >= 0:
                    indeg[u] += 1
                    msucc[prev] = u
                prev = u

        qt = 0
        for j in range(J):
            u = j * M
            if indeg[u] == 0:
                q[qt] = u
                qt += 1

        qh = 0
        count = 0
        ms = 0
        abort = abort_ms
        while qh < qt:
            u = q[qh]
            qh += 1
            if count >= N:
                return -1
            topo[count] = u
            count += 1
            fin = ES[u] + dur[u]
            if fin > ms:
                ms = fin
                if abort >= 0 and ms >= abort:
                    return abort
            if u % M != M1:
                v = u + 1
                if fin > ES[v]:
                    ES[v] = fin
                iv = indeg[v] - 1
                indeg[v] = iv
                if iv == 0:
                    q[qt] = v
                    qt += 1
            v = msucc[u]
            if v >= 0:
                if fin > ES[v]:
                    ES[v] = fin
                iv = indeg[v] - 1
                indeg[v] = iv
                if iv == 0:
                    q[qt] = v
                    qt += 1

        if count != N:
            return -1

        if tails:
            qtail = self.qtail
            for i in range(N):
                qtail[i] = 0
            t = count - 1
            while t >= 0:
                u = topo[t]
                best = 0
                if u % M != M1:
                    v = u + 1
                    cand = dur[v] + qtail[v]
                    if cand > best:
                        best = cand
                v = msucc[u]
                if v >= 0:
                    cand = dur[v] + qtail[v]
                    if cand > best:
                        best = cand
                qtail[u] = best
                t -= 1
        return ms

    def gt(self, score_fn, rng, eps):
        J = self.J
        M = self.M
        machine = self.machine
        dur = self.dur
        next_k = [0] * J
        job_ready = [0] * J
        mach_free = [0] * M
        rem = [self.rem[j][0] for j in range(J)]
        order = [[] for _ in range(M)]
        remaining = J * M
        while remaining:
            best_c = INF
            best_m = 0
            for j in range(J):
                k = next_k[j]
                if k >= M:
                    continue
                m = machine[j][k]
                est = job_ready[j]
                mf = mach_free[m]
                if mf > est:
                    est = mf
                c = est + dur[j][k]
                if c < best_c:
                    best_c = c
                    best_m = m
            conflict = []
            mf = mach_free[best_m]
            for j in range(J):
                k = next_k[j]
                if k >= M:
                    continue
                if machine[j][k] != best_m:
                    continue
                if job_ready[j] < best_c:
                    conflict.append(j)
            nc = len(conflict)
            if nc == 0:
                for j in range(J):
                    if next_k[j] < M:
                        conflict.append(j)
                        break
                nc = len(conflict)
                if nc == 0:
                    break
            if nc == 1:
                sel = conflict[0]
            elif rng is not None and eps > 0.0 and rng.random() < eps:
                sel = conflict[rng.randrange(nc)]
            else:
                best_s = None
                sel = conflict[0]
                for j in conflict:
                    k = next_k[j]
                    est = job_ready[j]
                    if mf > est:
                        est = mf
                    p = dur[j][k]
                    sc = score_fn(j, k, rem[j], est, p, M - k)
                    if best_s is None or sc < best_s:
                        best_s = sc
                        sel = j
            k = next_k[sel]
            m = machine[sel][k]
            p = dur[sel][k]
            est = job_ready[sel]
            mf2 = mach_free[m]
            if mf2 > est:
                est = mf2
            fin = est + p
            job_ready[sel] = fin
            mach_free[m] = fin
            rem[sel] -= p
            order[m].append(sel)
            next_k[sel] = k + 1
            remaining -= 1
        gms = 0
        for t in job_ready:
            if t > gms:
                gms = t
        return order, gms

    def _maybe_consider(self, order, gms):
        if self.best_ms >= INF or gms <= self.best_ms + max(15, self.best_ms // 12) or len(self.elite) < 6:
            self._consider_order(order)

    def construct(self, rng, deadline):
        rules = (
            lambda j, k, rem, est, p, ol: -rem,
            lambda j, k, rem, est, p, ol: p,
            lambda j, k, rem, est, p, ol: -p,
            lambda j, k, rem, est, p, ol: rem,
            lambda j, k, rem, est, p, ol: -ol,
            lambda j, k, rem, est, p, ol: ol,
            lambda j, k, rem, est, p, ol: est,
            lambda j, k, rem, est, p, ol: est + p,
            lambda j, k, rem, est, p, ol: p * 128 - rem,
            lambda j, k, rem, est, p, ol: -rem * 128 + p,
            lambda j, k, rem, est, p, ol: est * 64 + p,
            lambda j, k, rem, est, p, ol: -ol * 1000 - rem,
            lambda j, k, rem, est, p, ol: p - rem,
            lambda j, k, rem, est, p, ol: est - rem + p,
            lambda j, k, rem, est, p, ol: -rem * 10 + p * ol,
            lambda j, k, rem, est, p, ol: k * 100 + p,
            lambda j, k, rem, est, p, ol: -k * 50 - rem,
            lambda j, k, rem, est, p, ol: ol * 200 + est,
            lambda j, k, rem, est, p, ol: p * ol - rem,
            lambda j, k, rem, est, p, ol: -p * rem,
            lambda j, k, rem, est, p, ol: p * rem + est,
            lambda j, k, rem, est, p, ol: (est + p) * 20 - rem * 3,
            lambda j, k, rem, est, p, ol: -ol * rem + est,
            lambda j, k, rem, est, p, ol: est * 8 + p * 3 - rem,
        )
        first = True
        for rule in rules:
            if not first and time.perf_counter() >= deadline:
                break
            first = False
            order, gms = self.gt(rule, None, 0.0)
            self._maybe_consider(order, gms)
            if self.best_ms <= self.lb:
                return
        while time.perf_counter() < deadline:
            order, gms = self.random_gt_once(rng)
            self._maybe_consider(order, gms)
            if self.best_ms <= self.lb:
                return

    def random_gt_once(self, rng):
        w = [rng.randint(-3, 3) for _ in range(7)]
        if not any(w):
            w[rng.randrange(7)] = rng.choice((-2, -1, 1, 2))
        noise = rng.choice((0, 0, 1, 4, 12, 28))
        eps = rng.choice((0.0, 0.0, 0.08, 0.18, 0.35, 0.7, 1.0))

        def score_fn(j, k, rem, est, p, ol, w=w, noise=noise):
            s = (
                w[0] * p
                + w[1] * rem
                + w[2] * ol
                + w[3] * est
                + w[4] * k
                + w[5] * (est + p)
                + w[6] * (p - rem)
            )
            if noise:
                s += rng.randrange(noise + 1)
            return s

        return self.gt(score_fn, rng, eps)

    def gt_reference(self, rng):
        starts = self.best_starts
        if not starts:
            return self.random_gt_once(rng)
        noise = rng.choice((0, 1, 4, 12, 30, 70))
        mode = rng.randrange(4)

        def score_fn(j, k, rem, est, p, ol, starts=starts, noise=noise, mode=mode):
            base = starts[j][k]
            if mode == 0:
                s = base * 16 + p
            elif mode == 1:
                s = base * 16 - rem
            elif mode == 2:
                s = est * 8 + base
            else:
                s = base * 10 + p - rem // 4
            if noise:
                s += rng.randrange(noise + 1)
            return s

        return self.gt(score_fn, rng, 0.07)

    def redecode(self, starts):
        if not starts:
            return -1

        def score_fn(j, k, rem, est, p, ol, starts=starts):
            return starts[j][k] * 100 + p

        order, _gms = self.gt(score_fn, None, 0.0)
        return self._consider_order(order)

    def order_from_starts(self, starts):
        J = self.J
        M = self.M
        som = self.som
        order = []
        for m in range(M):
            pairs = []
            for j in range(J):
                k = som[j][m]
                pairs.append((starts[j][k], j))
            pairs.sort()
            order.append([j for _s, j in pairs])
        return order

    def import_reversed(self, rev, rev_jobs):
        if not rev.best_starts or rev.best_ms >= INF:
            return
        ms = rev.best_ms
        J = self.J
        M = self.M
        starts = [[0] * M for _ in range(J)]
        for j in range(J):
            rs = rev.best_starts[j]
            route = rev_jobs[j]
            for rk in range(M):
                p = route[rk][1]
                ok = M - 1 - rk
                s = ms - (rs[rk] + p)
                if s < 0:
                    return
                starts[j][ok] = s
        order = self.order_from_starts(starts)
        self._consider_order(order)

    def replay_choices(self, choices):
        J = self.J
        M = self.M
        machine = self.machine
        next_k = [0] * J
        order = [[] for _ in range(M)]
        for j in choices:
            k = next_k[j]
            if k >= M:
                return None
            m = machine[j][k]
            order[m].append(j)
            next_k[j] = k + 1
        for j in range(J):
            if next_k[j] != M:
                return None
        for m in range(M):
            if len(order[m]) != J:
                return None
        return order

    def run_beam(self, rng, deadline, bias):
        if time.perf_counter() + 0.05 >= deadline:
            return
        J = self.J
        M = self.M
        N = self.N
        machine = self.machine
        dur = self.dur
        remain = deadline - time.perf_counter()
        if N >= 900:
            width = 8
        elif N >= 500:
            width = 12
        else:
            width = 18
        if remain < 0.45:
            width = min(width, 8)
        parents = [-1]
        choices = [-1]
        layer = [[0, [0] * J, [0] * J, [0] * M, 0, [self.rem[j][0] for j in range(J)]]]
        step = 0
        while step < N and time.perf_counter() < deadline:
            cands = []
            for li, st in enumerate(layer):
                _nid, next_k, job_ready, mach_free, cur_max, rem = st
                best_c = INF
                best_m = -1
                for j in range(J):
                    k = next_k[j]
                    if k >= M:
                        continue
                    m = machine[j][k]
                    est = job_ready[j]
                    mf = mach_free[m]
                    if mf > est:
                        est = mf
                    c = est + dur[j][k]
                    if c < best_c:
                        best_c = c
                        best_m = m
                if best_m < 0:
                    continue
                mf = mach_free[best_m]
                for j in range(J):
                    k = next_k[j]
                    if k >= M or machine[j][k] != best_m or job_ready[j] >= best_c:
                        continue
                    est = job_ready[j]
                    if mf > est:
                        est = mf
                    p = dur[j][k]
                    fin = est + p
                    partial = cur_max if cur_max > fin else fin
                    if bias == 0:
                        sec = p
                    elif bias == 1:
                        sec = -rem[j]
                    else:
                        sec = est + (p >> 1)
                    cands.append((partial, sec, li, j))
            if not cands:
                break
            cands.sort()
            if len(cands) > width:
                del cands[width:]
            new_layer = []
            for _partial, _sec, li, j in cands:
                node_id, next_k, job_ready, mach_free, cur_max, rem = layer[li]
                k = next_k[j]
                m = machine[j][k]
                p = dur[j][k]
                est = job_ready[j]
                if mach_free[m] > est:
                    est = mach_free[m]
                new_nk = next_k[:]
                new_jr = job_ready[:]
                new_mf = mach_free[:]
                new_rem = rem[:]
                new_nk[j] = k + 1
                fin = est + p
                new_jr[j] = fin
                new_mf[m] = fin
                new_rem[j] = rem[j] - p
                nid = len(parents)
                parents.append(node_id)
                choices.append(j)
                new_max = cur_max if cur_max > fin else fin
                new_layer.append([nid, new_nk, new_jr, new_mf, new_max, new_rem])
            if not new_layer:
                break
            layer = new_layer
            step += 1
        if step != N:
            return
        best_state = None
        best_val = INF
        for st in layer:
            jr = st[2]
            val = 0
            for x in jr:
                if x > val:
                    val = x
            if val < best_val:
                best_val = val
                best_state = st
        if best_state is None:
            return
        nid = best_state[0]
        ch = []
        while nid != 0:
            ch.append(choices[nid])
            nid = parents[nid]
        ch.reverse()
        if len(ch) != N:
            return
        order = self.replay_choices(ch)
        if order is not None:
            self._consider_order(order)

    def adjacent_descent(self, order, deadline):
        ms = self._schedule(order, -1, False, -1)
        if ms < 0:
            return -1
        M = self.M
        passes = 0
        improved = True
        while improved and passes < 6 and time.perf_counter() < deadline:
            passes += 1
            improved = False
            for m in range(M):
                if time.perf_counter() >= deadline:
                    break
                seq = order[m]
                n = len(seq)
                i = 0
                while i < n - 1:
                    if time.perf_counter() >= deadline:
                        break
                    seq[i], seq[i + 1] = seq[i + 1], seq[i]
                    new_ms = self._schedule(order, -1, False, ms)
                    if 0 <= new_ms < ms:
                        ms = new_ms
                        improved = True
                        continue
                    seq[i], seq[i + 1] = seq[i + 1], seq[i]
                    i += 1
        return ms

    def _try_reopt_machine(self, order, m, cur_ms):
        J = self.J
        M = self.M
        som = self.som
        if self._schedule(order, m, True, -1) < 0:
            return cur_ms
        ES = self.ES
        qtail = self.qtail
        dur = self.dur_flat
        ops = []
        for j in range(J):
            k = som[j][m]
            u = j * M + k
            ops.append((j, ES[u], dur[u], qtail[u]))
        r_of = {}
        q_of = {}
        p_of = {}
        for job, r, p, qv in ops:
            r_of[job] = r
            q_of[job] = qv
            p_of[job] = p
        cands = (
            schrage(ops),
            sorted(r_of, key=lambda j: (r_of[j], -q_of[j], j)),
            sorted(r_of, key=lambda j: (r_of[j] + p_of[j], -q_of[j], j)),
            sorted(r_of, key=lambda j: (-q_of[j], r_of[j], j)),
        )
        old = order[m]
        best_seq = None
        best_ms = cur_ms
        for seq in cands:
            if seq == old:
                continue
            order[m] = seq
            new_ms = self._schedule(order, -1, False, best_ms)
            if 0 <= new_ms < best_ms:
                best_ms = new_ms
                best_seq = list(seq)
        if best_seq is not None:
            order[m] = best_seq
            return best_ms
        order[m] = old
        return cur_ms

    def reoptimize_all(self, order, cur_ms, deadline):
        if cur_ms < 0:
            cur_ms = self._schedule(order, -1, False, -1)
            if cur_ms < 0:
                return -1
        M = self.M
        passes = 0
        while passes < 3 and time.perf_counter() < deadline:
            passes += 1
            improved = False
            for i in range(M):
                if time.perf_counter() >= deadline:
                    break
                m = (i + passes) % M
                new_ms = self._try_reopt_machine(order, m, cur_ms)
                if new_ms < cur_ms:
                    cur_ms = new_ms
                    improved = True
            if not improved:
                break
        synced = self._schedule(order, -1, False, -1)
        if synced >= 0:
            return synced
        return cur_ms

    def _crit_list(self, order, ms):
        M = self.M
        som = self.som
        ES = self.ES
        qtail = self.qtail
        dur = self.dur_flat
        res = []
        for m in range(M):
            seq = order[m]
            for i, j in enumerate(seq):
                k = som[j][m]
                u = j * M + k
                if ES[u] + dur[u] + qtail[u] == ms:
                    res.append((m, i))
        return res

    def gen_moves(self, order, ms, rng):
        J = self.J
        M = self.M
        som = self.som
        ES = self.ES
        qtail = self.qtail
        dur = self.dur_flat
        essential = []
        extra = []
        seen = set()

        def add(bucket, m, src, dst, n):
            if src == dst or src < 0 or dst < 0 or src >= n or dst >= n:
                return
            key = (m, src, dst)
            if key in seen:
                return
            seen.add(key)
            bucket.append(key)

        for m in range(M):
            seq = order[m]
            n = len(seq)
            if n < 2:
                continue
            crit = [False] * n
            for i, j in enumerate(seq):
                k = som[j][m]
                u = j * M + k
                if ES[u] + dur[u] + qtail[u] == ms:
                    crit[i] = True
            for i in range(n - 1):
                if not (crit[i] and crit[i + 1]):
                    continue
                j1 = seq[i]
                j2 = seq[i + 1]
                u1 = j1 * M + som[j1][m]
                u2 = j2 * M + som[j2][m]
                if ES[u2] == ES[u1] + dur[u1]:
                    add(essential, m, i, i + 1, n)
            i = 0
            while i < n:
                if not crit[i]:
                    i += 1
                    continue
                b = i
                i += 1
                while i < n and crit[i]:
                    j1 = seq[i - 1]
                    j2 = seq[i]
                    u1 = j1 * M + som[j1][m]
                    u2 = j2 * M + som[j2][m]
                    if ES[u2] == ES[u1] + dur[u1]:
                        i += 1
                    else:
                        break
                end = i
                if end - b < 2:
                    continue
                last = end - 1
                for t in range(b + 2, end):
                    add(extra, m, b, t, n)
                for t in range(b, last - 1):
                    add(extra, m, last, t, n)
                if b > 0:
                    add(extra, m, b, b - 1, n)
                if end < n:
                    add(extra, m, last, end, n)
        if len(extra) > 36:
            rng.shuffle(extra)
            del extra[36:]
        essential.extend(extra)
        return essential

    def pick_move(self, order, moves, tabu_until, iteration, deadline):
        best_adm = None
        best_adm_key = (INF, INF)
        best_any = None
        best_any_key = (INF, INF)
        sched = self._schedule
        global_best = self.best_ms
        checked = 0
        for m, src, dst in moves:
            checked += 1
            if (checked & 15) == 0 and time.perf_counter() >= deadline:
                break
            seq = order[m]
            job = seq[src]
            item = seq.pop(src)
            seq.insert(dst, item)
            new_ms = sched(order, -1, False, -1)
            if new_ms >= 0:
                flow = self._flow()
                key = (new_ms, flow)
                if key < best_any_key:
                    best_any_key = key
                    best_any = (m, src, dst, new_ms)
                is_tabu = tabu_until[m][job] > iteration
                if not (is_tabu and new_ms >= global_best):
                    if key < best_adm_key:
                        best_adm_key = key
                        best_adm = (m, src, dst, new_ms)
            item = seq.pop(dst)
            seq.insert(src, item)
        if best_adm is not None:
            return best_adm
        return best_any

    def broad_improve(self, order, deadline, rng):
        passes = 0
        while passes < 3 and time.perf_counter() < deadline:
            passes += 1
            ms = self._schedule(order, -1, True, -1)
            if ms < 0:
                return -1
            crits = self._crit_list(order, ms)
            if not crits:
                break
            rng.shuffle(crits)
            improved_any = False
            for m, idx in crits:
                if time.perf_counter() >= deadline:
                    break
                seq = order[m]
                n = len(seq)
                if n < 2:
                    continue
                best_dst = -1
                best_ms = ms
                lo = idx - 8
                if lo < 0:
                    lo = 0
                hi = idx + 8
                if hi > n - 1:
                    hi = n - 1
                dests = list(range(lo, hi + 1))
                for _ in range(3):
                    dests.append(rng.randrange(n))
                for dst in dests:
                    if dst == idx:
                        continue
                    item = seq.pop(idx)
                    seq.insert(dst, item)
                    new_ms = self._schedule(order, -1, False, best_ms)
                    seq.pop(dst)
                    seq.insert(idx, item)
                    if 0 <= new_ms < best_ms:
                        best_ms = new_ms
                        best_dst = dst
                if best_dst >= 0:
                    item = seq.pop(idx)
                    seq.insert(best_dst, item)
                    improved_any = True
                    break
            if not improved_any:
                break
        return self._schedule(order, -1, False, -1)

    def _perturb(self, order, rng, kicks):
        J = self.J
        M = self.M
        if J < 2:
            return 0
        done = 0
        attempts = 0
        limit = kicks * 14 + 6
        while done < kicks and attempts < limit:
            attempts += 1
            m = rng.randrange(M)
            seq = order[m]
            n = len(seq)
            if n < 2:
                continue
            src = rng.randrange(n)
            dst = rng.randrange(n - 1)
            if dst >= src:
                dst += 1
            item = seq.pop(src)
            seq.insert(dst, item)
            ms = self._schedule(order, -1, False, -1)
            if ms < 0:
                seq.pop(dst)
                seq.insert(src, item)
            else:
                done += 1
        return done

    def polish(self, rng, deadline):
        if self.best_order is None or time.perf_counter() >= deadline:
            return
        if self.best_starts is not None and time.perf_counter() < deadline:
            self.redecode(self.best_starts)
            if self.best_ms <= self.lb:
                return
        if time.perf_counter() >= deadline:
            return
        order = copy_order(self.best_order)
        self.adjacent_descent(order, min(deadline, time.perf_counter() + 0.32))
        self._consider_order(order)
        if self.best_ms <= self.lb or time.perf_counter() >= deadline:
            return
        order = copy_order(self.best_order)
        self.reoptimize_all(order, -1, min(deadline, time.perf_counter() + 0.28))
        self._consider_order(order)
        if self.best_ms <= self.lb or time.perf_counter() >= deadline:
            return
        order = copy_order(self.best_order)
        self.broad_improve(order, min(deadline, time.perf_counter() + 0.38), rng)
        self._consider_order(order)

    def search(self, rng, deadline):
        if self.best_order is None:
            return
        order = copy_order(self.best_order)
        J = self.J
        M = self.M
        tabu_until = [[0] * J for _ in range(M)]
        iteration = 0
        now0 = time.perf_counter()
        last_improve = now0
        last_div = now0
        strength = 3
        div_count = 0
        errors = 0
        while time.perf_counter() < deadline:
            if self.best_ms <= self.lb:
                return
            now = time.perf_counter()
            if now - last_improve > 2.2 and now - last_div > 2.2:
                last_div = now
                div_count += 1
                try:
                    if div_count % 3 == 0:
                        order, _gms = self.gt_reference(rng)
                    elif div_count % 3 == 1:
                        order, _gms = self.random_gt_once(rng)
                    elif self.elite and rng.random() < 0.4:
                        order = copy_order(self.elite[rng.randrange(len(self.elite))][1])
                    else:
                        order = copy_order(self.best_order)
                    self._consider_order(order)
                    sub = min(deadline, now + 0.62)
                    if time.perf_counter() + 0.08 < sub:
                        self.adjacent_descent(order, min(sub, time.perf_counter() + 0.2))
                        self._consider_order(order)
                    if div_count % 2 == 0 and time.perf_counter() + 0.08 < sub:
                        self.reoptimize_all(order, -1, min(sub, time.perf_counter() + 0.2))
                        self._consider_order(order)
                    if div_count % 3 != 1 and time.perf_counter() + 0.08 < sub:
                        self.broad_improve(order, sub, rng)
                        self._consider_order(order)
                    if self.last_improve > last_improve:
                        last_improve = self.last_improve
                        strength = 3
                    else:
                        strength += 1
                        if strength > 13:
                            strength = 4
                    self._perturb(order, rng, strength)
                    if self._schedule(order, -1, False, -1) < 0:
                        order = copy_order(self.best_order)
                except Exception:
                    order = copy_order(self.best_order)
                tabu_until = [[0] * J for _ in range(M)]
                iteration = 0
                if self.best_ms <= self.lb:
                    return
                continue
            try:
                iteration += 1
                if (iteration & 63) == 0:
                    gc.collect()
                ms = self._schedule(order, -1, True, -1)
                if ms < 0:
                    order = copy_order(self.best_order)
                    tabu_until = [[0] * J for _ in range(M)]
                    iteration = 0
                    continue
                if self._capture(order, ms):
                    last_improve = time.perf_counter()
                    strength = 3
                    if self.best_ms <= self.lb:
                        return
                moves = self.gen_moves(order, ms, rng)
                if not moves:
                    if ms <= self.lb:
                        return
                    self._perturb(order, rng, 3)
                    continue
                pick = self.pick_move(order, moves, tabu_until, iteration, deadline)
                if not pick:
                    self._perturb(order, rng, 3)
                    continue
                m, src, dst, new_ms = pick
                seq = order[m]
                moved = seq[src]
                if src < dst:
                    lo, hi = src, dst
                else:
                    lo, hi = dst, src
                affected = seq[lo:hi + 1]
                item = seq.pop(src)
                seq.insert(dst, item)
                tenure = 5 + ((iteration + src + m) % 8)
                exp = iteration + tenure
                tu = tabu_until[m]
                for jb in affected:
                    if exp > tu[jb]:
                        tu[jb] = exp
                tu[moved] = exp + 3
                if new_ms < self.best_ms:
                    self._consider_order(order)
                    last_improve = self.last_improve
                    strength = 3
                    if self.best_ms <= self.lb:
                        return
                    if (iteration % 4) == 0 and time.perf_counter() + 0.1 < deadline:
                        before = self.best_ms
                        self.reoptimize_all(order, -1, time.perf_counter() + 0.16)
                        self._consider_order(order)
                        if self.best_ms < before:
                            tabu_until = [[0] * J for _ in range(M)]
                            last_improve = self.last_improve
                            if self.best_ms <= self.lb:
                                return
                errors = 0
            except Exception:
                errors += 1
                if errors > 6:
                    return
                if self.best_order is not None:
                    order = copy_order(self.best_order)
                tabu_until = [[0] * J for _ in range(M)]
                iteration = 0


def solve_jobs(jobs, deadline):
    gc.disable()
    try:
        rng = random.Random()
        solver = Solver(jobs)
        try:
            solver.construct(rng, min(deadline, time.perf_counter() + 0.55))
        except Exception:
            pass
        if solver.best_ms <= solver.lb and solver.best_starts is not None:
            return solver.best_starts
        if time.perf_counter() + 0.12 < deadline:
            try:
                rev_jobs = [list(reversed(route)) for route in jobs]
                rev = Solver(rev_jobs)
                rev.construct(rng, min(deadline, time.perf_counter() + 0.38))
                solver.import_reversed(rev, rev_jobs)
            except Exception:
                pass
        if solver.best_ms <= solver.lb and solver.best_starts is not None:
            return solver.best_starts
        if time.perf_counter() + 0.15 < deadline:
            try:
                solver.run_beam(rng, min(deadline, time.perf_counter() + 0.72), 1)
            except Exception:
                pass
        if solver.best_ms <= solver.lb and solver.best_starts is not None:
            return solver.best_starts
        if time.perf_counter() + 0.18 < deadline:
            try:
                solver.run_beam(rng, min(deadline, time.perf_counter() + 0.55), 0)
            except Exception:
                pass
        if solver.best_ms <= solver.lb and solver.best_starts is not None:
            return solver.best_starts
        gc.collect()
        if time.perf_counter() + 0.08 < deadline:
            try:
                solver.polish(rng, min(deadline, time.perf_counter() + 1.15))
            except Exception:
                pass
        if solver.best_ms <= solver.lb and solver.best_starts is not None:
            return solver.best_starts
        if solver.best_order is not None and time.perf_counter() + 0.05 < deadline:
            try:
                solver.search(rng, deadline)
            except Exception:
                pass
        return solver.best_starts
    except Exception:
        return None
    finally:
        gc.enable()


def send_schedule(sock, round_num, starts):
    rn = str(round_num)
    parts = []
    for j, st in enumerate(starts):
        times = " ".join(str(int(s)) for s in st)
        parts.append("START " + rn + " " + str(j) + " " + times + "\n")
    sock.sendall("".join(parts).encode("ascii"))


def main():
    try:
        name = os.environ["BOTNAME"]
    except KeyError:
        sys.exit(1)
    if not name:
        sys.exit(1)
    try:
        hello = (name + "\n").encode("ascii")
    except UnicodeEncodeError:
        sys.exit(1)
    sock = None
    t_try = time.perf_counter()
    while time.perf_counter() - t_try < 9.0:
        try:
            sock = socket.create_connection(("localhost", 7474))
            break
        except OSError:
            time.sleep(0.02)
    if sock is None:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(hello)
        reader = LineReader(sock)
        while True:
            line = reader.readline()
            if line is None or line == "TOURNAMENT_END":
                break
            if not line.startswith("ROUND"):
                continue
            t_recv = time.perf_counter()
            parts = line.split(" ")
            if len(parts) != 4:
                break
            try:
                round_num = int(parts[1])
                J = int(parts[2])
                M = int(parts[3])
            except ValueError:
                break
            jobs = []
            bad = False
            for _ in range(J):
                jline = reader.readline()
                if jline is None or not jline.startswith("JOB "):
                    bad = True
                    break
                jp = jline.split(" ")
                nums = jp[2:]
                if len(nums) != 2 * M:
                    bad = True
                    break
                route = []
                try:
                    for i in range(0, len(nums), 2):
                        route.append((int(nums[i]), int(nums[i + 1])))
                except ValueError:
                    bad = True
                    break
                jobs.append(route)
            if bad or len(jobs) != J:
                break
            deadline = t_recv + BUDGET
            starts = None
            try:
                starts = solve_jobs(jobs, deadline)
            except Exception:
                starts = None
            if not starts or not validate(jobs, starts):
                try:
                    starts = fallback(jobs)
                except Exception:
                    starts = None
            if not starts or not validate(jobs, starts):
                starts = trivial(jobs)
            try:
                send_schedule(sock, round_num, starts)
            except Exception:
                break
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
