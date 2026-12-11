# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
# bot author: GPT-5.1
import os
import random
import socket
import sys
import time

HOST = "localhost"
PORT = 7474
ROUND_BUDGET = 14.0
INIT_BUDGET = 1.0


def solve(J, M, routes, durs, t0):
    N = J * M
    mac = [0] * N
    dur = [0] * N
    jp = [-1] * N
    js = [-1] * N
    for j in range(J):
        b = j * M
        r = routes[j]
        d = durs[j]
        for k in range(M):
            x = b + k
            mac[x] = r[k]
            dur[x] = d[k]
            if k > 0:
                jp[x] = x - 1
            if k < M - 1:
                js[x] = x + 1
    base_ind = [0] * N
    for x in range(N):
        if jp[x] >= 0:
            base_ind[x] = 1
    job_tot = [sum(d) for d in durs]
    mach_tot = [0] * M
    for x in range(N):
        mach_tot[mac[x]] += dur[x]
    LB = max(max(job_tot), max(mach_tot))
    rnd = random.Random(20240607 ^ (J * 131 + M))
    INF = float("inf")
    rand = rnd.random

    # ---------------- Giffler-Thompson style dispatching ----------------
    def dispatch(w1, w2, w3, noise):
        nxt = [0] * J
        jready = [0] * J
        mfree = [0] * M
        remw = job_tot[:]
        remo = [M] * J
        mseq = [[] for _ in range(M)]
        starts = [0] * N
        active = list(range(J))
        cmax = 0
        while active:
            beste = INF
            bj = -1
            est = [0] * J
            for j in active:
                x = j * M + nxt[j]
                m = mac[x]
                e = mfree[m]
                if jready[j] > e:
                    e = jready[j]
                est[j] = e
                if e < beste:
                    beste = e
                    bj = j
            xs = bj * M + nxt[bj]
            m = mac[xs]
            lim = beste + dur[xs]
            bp = -INF
            ch = -1
            for j in active:
                x = j * M + nxt[j]
                if mac[x] == m and est[j] <= lim:
                    p = w1 * remw[j] + w2 * remo[j] + w3 * dur[x]
                    if noise:
                        p += noise * rand()
                    if p > bp:
                        bp = p
                        ch = j
            x = ch * M + nxt[ch]
            st = est[ch]
            starts[x] = st
            e = st + dur[x]
            if e > cmax:
                cmax = e
            mseq[m].append(x)
            mfree[m] = e
            jready[ch] = e
            remw[ch] -= dur[x]
            remo[ch] -= 1
            nxt[ch] += 1
            if nxt[ch] == M:
                active.remove(ch)
        return cmax, mseq, starts

    best_c = None
    best_seq = None
    best_starts = None
    configs = [
        (1.0, 0.0, 0.0, 0.0),
        (1.0, 0.0, 0.0, 15.0),
        (1.0, 0.0, 0.5, 8.0),
        (1.0, 0.0, -0.5, 8.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, -1.0, 0.0),
        (0.0, 1.0, 0.0, 0.0),
        (0.5, 1.0, 0.5, 20.0),
        (1.0, 30.0, 0.0, 40.0),
        (0.2, 0.0, 1.0, 30.0),
    ]
    for cfg in configs:
        c, msq, st = dispatch(*cfg)
        if best_c is None or c < best_c:
            best_c, best_seq, best_starts = c, msq, st
    while time.perf_counter() < t0 + INIT_BUDGET:
        w1 = rnd.uniform(0.0, 1.5)
        w2 = rnd.uniform(0.0, 120.0)
        w3 = rnd.uniform(-60.0, 60.0)
        noise = rnd.uniform(0.0, 300.0)
        c, msq, st = dispatch(w1, w2, w3, noise)
        if c < best_c:
            best_c, best_seq, best_starts = c, msq, st

    if best_c <= LB:
        return best_starts

    deadline = t0 + ROUND_BUDGET

    # ---------------- Tabu search on the disjunctive graph ----------------
    def tabu_search(mseq0):
        mseq = [s[:] for s in mseq0]
        mp = [-1] * N
        ms = [-1] * N
        mpos = [0] * N
        indeg = base_ind[:]

        def rebuild():
            for x in range(N):
                mp[x] = -1
                ms[x] = -1
                indeg[x] = base_ind[x]
            for m in range(M):
                seq = mseq[m]
                for i in range(J):
                    x = seq[i]
                    mpos[x] = i
                    if i:
                        p = seq[i - 1]
                        mp[x] = p
                        ms[p] = x
                        indeg[x] += 1

        def evaluate():
            head = [0] * N
            order = [0] * N
            cnt = 0
            stack = []
            for x in range(N):
                if indeg[x] == 0:
                    stack.append(x)
            cm = 0
            while stack:
                x = stack.pop()
                order[cnt] = x
                cnt += 1
                e = head[x] + dur[x]
                if e > cm:
                    cm = e
                s = js[x]
                if s >= 0:
                    if e > head[s]:
                        head[s] = e
                    c = indeg[s] - 1
                    indeg[s] = c
                    if c == 0:
                        stack.append(s)
                s = ms[x]
                if s >= 0:
                    if e > head[s]:
                        head[s] = e
                    c = indeg[s] - 1
                    indeg[s] = c
                    if c == 0:
                        stack.append(s)
            if cnt < N:
                return None
            tail = [0] * N
            for i in range(cnt - 1, -1, -1):
                x = order[i]
                t = 0
                s = js[x]
                if s >= 0:
                    t = dur[s] + tail[s]
                s = ms[x]
                if s >= 0:
                    v = dur[s] + tail[s]
                    if v > t:
                        t = v
                tail[x] = t
            return head, tail, cm

        def apply(u, v):
            m = mac[u]
            seq = mseq[m]
            i = mpos[u]
            seq[i] = v
            seq[i + 1] = u
            mpos[u] = i + 1
            mpos[v] = i
            a = mp[u]
            b = ms[v]
            ms[u] = b
            mp[u] = v
            mp[v] = a
            ms[v] = u
            if a >= 0:
                ms[a] = v
            if b >= 0:
                mp[b] = u
            indeg[u] = base_ind[u] + 1
            indeg[v] = base_ind[v] + (1 if a >= 0 else 0)

        def revert(u, v):
            m = mac[u]
            seq = mseq[m]
            i = mpos[v]
            seq[i] = u
            seq[i + 1] = v
            mpos[u] = i
            mpos[v] = i + 1
            a = mp[v]
            b = ms[u]
            mp[u] = a
            ms[u] = v
            mp[v] = u
            ms[v] = b
            if a >= 0:
                ms[a] = u
            if b >= 0:
                mp[b] = v
            indeg[u] = base_ind[u] + (1 if a >= 0 else 0)
            indeg[v] = base_ind[v] + 1

        def crit_pairs(head, tail, cm):
            out = []
            for x in range(N):
                if head[x] + dur[x] + tail[x] == cm:
                    v = ms[x]
                    if v >= 0 and head[v] + dur[v] + tail[v] == cm:
                        out.append((x, v))
            return out

        rebuild()
        res = evaluate()
        if res is None:
            return None
        head, tail, cmax = res
        best_cmax = cmax
        best_seq = [s[:] for s in mseq]
        tabu = {}
        tget = tabu.get
        it = 0
        stag = 0
        best_it = 0
        stag_limit = 600 + N // 2
        hard_stag = 9000 + 12 * N
        while True:
            if (it & 7) == 0 and time.perf_counter() > deadline:
                break
            it += 1
            cands = []
            for x in range(N):
                if head[x] + dur[x] + tail[x] == cmax:
                    v = ms[x]
                    if v >= 0 and head[v] + dur[v] + tail[v] == cmax:
                        a = mp[x]
                        b = ms[v]
                        rv = 0
                        p = jp[v]
                        if p >= 0:
                            rv = head[p] + dur[p]
                        if a >= 0:
                            t = head[a] + dur[a]
                            if t > rv:
                                rv = t
                        ev = rv + dur[v]
                        ru = ev
                        p = jp[x]
                        if p >= 0:
                            t = head[p] + dur[p]
                            if t > ru:
                                ru = t
                        eu = ru + dur[x]
                        qu = 0
                        s = js[x]
                        if s >= 0:
                            qu = dur[s] + tail[s]
                        if b >= 0:
                            t = dur[b] + tail[b]
                            if t > qu:
                                qu = t
                        qv = qu + dur[x]
                        s = js[v]
                        if s >= 0:
                            t = dur[s] + tail[s]
                            if t > qv:
                                qv = t
                        est = ev + qv
                        t = eu + qu
                        if t > est:
                            est = t
                        cands.append((est, x, v))
            if not cands:
                break
            sel = None
            selest = INF
            for est, x, v in cands:
                if tget(x * N + v, 0) > it and est >= best_cmax:
                    continue
                val = est + rand() * 0.5
                if val < selest:
                    selest = val
                    sel = (x, v)
            if sel is None:
                sel = (cands[rnd.randrange(len(cands))][1], cands[0][2])
                sel = None
                for est, x, v in cands:
                    if sel is None:
                        sel = (x, v)
                        break
            u, v = sel
            apply(u, v)
            res = evaluate()
            if res is None:
                revert(u, v)
                tabu[u * N + v] = it + 60
                continue
            head, tail, cmax = res
            tabu[v * N + u] = it + rnd.randint(7, 16)
            if cmax < best_cmax:
                best_cmax = cmax
                best_seq = [s[:] for s in mseq]
                stag = 0
                best_it = it
                if best_cmax <= LB:
                    break
            else:
                stag += 1
                if it - best_it > hard_stag:
                    break
            if stag >= stag_limit:
                stag = 0
                for m in range(M):
                    src = best_seq[m]
                    dst = mseq[m]
                    for i in range(J):
                        dst[i] = src[i]
                rebuild()
                res = evaluate()
                if res is None:
                    break
                head, tail, cmax = res
                for _ in range(rnd.randint(3, 7)):
                    pairs = crit_pairs(head, tail, cmax)
                    if not pairs:
                        break
                    u, v = pairs[rnd.randrange(len(pairs))]
                    apply(u, v)
                    res = evaluate()
                    if res is None:
                        revert(u, v)
                    else:
                        head, tail, cmax = res
                tabu.clear()
        return best_cmax, best_seq

    def heads_of(mseq):
        mp = [-1] * N
        ms = [-1] * N
        for m in range(M):
            seq = mseq[m]
            for i in range(1, J):
                x = seq[i]
                p = seq[i - 1]
                mp[x] = p
                ms[p] = x
        indeg = base_ind[:]
        for x in range(N):
            if mp[x] >= 0:
                indeg[x] += 1
        head = [0] * N
        stack = [x for x in range(N) if indeg[x] == 0]
        cnt = 0
        while stack:
            x = stack.pop()
            cnt += 1
            e = head[x] + dur[x]
            s = js[x]
            if s >= 0:
                if e > head[s]:
                    head[s] = e
                c = indeg[s] - 1
                indeg[s] = c
                if c == 0:
                    stack.append(s)
            s = ms[x]
            if s >= 0:
                if e > head[s]:
                    head[s] = e
                c = indeg[s] - 1
                indeg[s] = c
                if c == 0:
                    stack.append(s)
        if cnt < N:
            return None
        return head

    res = tabu_search(best_seq)
    if res is not None:
        bc, bseq = res
        if bc < best_c:
            hd = heads_of(bseq)
            if hd is not None:
                return hd
    return best_starts


def fallback(J, M, durs):
    starts = [0] * (J * M)
    t = 0
    for j in range(J):
        for k in range(M):
            starts[j * M + k] = t
            t += durs[j][k]
    return starts


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)
    sock = socket.create_connection((HOST, PORT))
    sock.sendall((name + "\n").encode("ascii"))
    f = sock.makefile("rb")
    while True:
        raw = f.readline()
        if not raw:
            break
        line = raw.decode("ascii", "replace").strip()
        if not line:
            continue
        if line.startswith("ROUND "):
            t0 = time.perf_counter()
            parts = line.split()
            rnum = int(parts[1])
            J = int(parts[2])
            M = int(parts[3])
            routes = []
            durs = []
            for _ in range(J):
                p = f.readline().decode("ascii", "replace").split()
                vals = [int(v) for v in p[2:]]
                routes.append(vals[0::2])
                durs.append(vals[1::2])
            try:
                starts = solve(J, M, routes, durs, t0)
                if len(starts) != J * M:
                    raise ValueError("bad length")
            except Exception:
                starts = fallback(J, M, durs)
            out = []
            for j in range(J):
                b = j * M
                out.append(
                    "START %d %d %s" % (rnum, j, " ".join(str(v) for v in starts[b:b + M]))
                )
            sock.sendall(("\n".join(out) + "\n").encode("ascii"))
        elif line == "TOURNAMENT_END":
            break
    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
