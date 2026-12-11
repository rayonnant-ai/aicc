# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
import time
import random

INF = 10 ** 18


def fallback_starts(J, M, mach, dur):
    starts = [[0] * M for _ in range(J)]
    job_ready = [0] * J
    mach_ready = [0] * M
    nxt = [0] * J
    rem = [sum(dur[j]) for j in range(J)]
    for _ in range(J * M):
        best_j = -1
        best_key = None
        for j in range(J):
            k = nxt[j]
            if k >= M:
                continue
            key = (rem[j], M - k)
            if best_key is None or key > best_key:
                best_key = key
                best_j = j
        j = best_j
        k = nxt[j]
        m = mach[j][k]
        p = dur[j][k]
        s = job_ready[j] if job_ready[j] > mach_ready[m] else mach_ready[m]
        starts[j][k] = s
        e = s + p
        job_ready[j] = e
        mach_ready[m] = e
        nxt[j] += 1
        rem[j] -= p
    return starts


def solve_instance(J, M, mach_jobs, dur_jobs, deadline):
    N = J * M
    op_job = [0] * N
    op_mach = [0] * N
    op_dur = [0] * N
    job_pred = [-1] * N
    job_succ = [-1] * N
    for j in range(J):
        base = j * M
        for k in range(M):
            op = base + k
            op_job[op] = j
            op_mach[op] = mach_jobs[j][k]
            op_dur[op] = dur_jobs[j][k]
            if k > 0:
                job_pred[op] = op - 1
            if k < M - 1:
                job_succ[op] = op + 1

    # Lower bound: job length, machine load, machine head+load+tail.
    job_tot = [sum(dur_jobs[j]) for j in range(J)]
    lb = max(job_tot) if job_tot else 0
    mach_load = [0] * M
    head = [[0] * M for _ in range(J)]
    tail = [[0] * M for _ in range(J)]
    for j in range(J):
        # position of each machine in this job's route
        pos_of_machine = [0] * M
        for k in range(M):
            pos_of_machine[mach_jobs[j][k]] = k
        pref = 0
        # head for machine visited at step k is pref before it
        heads_j = [0] * M
        tails_j = [0] * M
        for k in range(M):
            m = mach_jobs[j][k]
            heads_j[m] = pref
            pref += dur_jobs[j][k]
        suff = 0
        for k in range(M - 1, -1, -1):
            m = mach_jobs[j][k]
            tails_j[m] = suff
            suff += dur_jobs[j][k]
        head[j] = heads_j
        tail[j] = tails_j
        for k in range(M):
            mach_load[mach_jobs[j][k]] += dur_jobs[j][k]
    for m in range(M):
        cand = mach_load[m]
        if cand > lb:
            lb = cand
        mh = min(head[j][m] for j in range(J))
        mt = min(tail[j][m] for j in range(J))
        cand = mh + mach_load[m] + mt
        if cand > lb:
            lb = cand

    # ---------- evaluation of machine orders ----------
    def evaluate(seq):
        mach_pred = [-1] * N
        mach_succ = [-1] * N
        mach_pos = [0] * N
        for m in range(M):
            prev = -1
            sseq = seq[m]
            for idx, op in enumerate(sseq):
                mach_pos[op] = idx
                mach_pred[op] = prev
                if prev != -1:
                    mach_succ[prev] = op
                prev = op
        indeg = [0] * N
        jp = job_pred
        for op in range(N):
            c = 0
            if jp[op] != -1:
                c += 1
            if mach_pred[op] != -1:
                c += 1
            indeg[op] = c
        stack = [op for op in range(N) if indeg[op] == 0]
        finish = [0] * N
        start = [0] * N
        dur = op_dur
        js = job_succ
        makespan = 0
        last_op = -1
        processed = 0
        while stack:
            op = stack.pop()
            a = jp[op]
            b = mach_pred[op]
            s = 0
            if a != -1:
                fa = finish[a]
                if fa > s:
                    s = fa
            if b != -1:
                fb = finish[b]
                if fb > s:
                    s = fb
            start[op] = s
            e = s + dur[op]
            finish[op] = e
            if e > makespan:
                makespan = e
                last_op = op
            processed += 1
            succ = js[op]
            if succ != -1:
                indeg[succ] -= 1
                if indeg[succ] == 0:
                    stack.append(succ)
            succ2 = mach_succ[op]
            if succ2 != -1:
                indeg[succ2] -= 1
                if indeg[succ2] == 0:
                    stack.append(succ2)
        if processed < N:
            makespan = INF
        return (makespan, start, finish, mach_pred, mach_pos, last_op)

    def gen_candidates(seq, ev):
        makespan, start, finish, mach_pred, mach_pos, last_op = ev
        if last_op == -1 or makespan >= INF:
            return []
        # critical path (prefer machine predecessor on ties to expose blocks)
        path = []
        op = last_op
        while op != -1:
            path.append(op)
            s = start[op]
            nxt = -1
            a = job_pred[op]
            b = mach_pred[op]
            if a != -1 and finish[a] == s:
                nxt = a
            if b != -1 and finish[b] == s:
                nxt = b
            op = nxt
        path.reverse()
        blocks = []
        if path:
            cur = [path[0]]
            for i in range(1, len(path)):
                if mach_pred[path[i]] == path[i - 1]:
                    cur.append(path[i])
                else:
                    if len(cur) > 1:
                        blocks.append(cur)
                    cur = [path[i]]
            if len(cur) > 1:
                blocks.append(cur)
        cands = []
        seen = set()
        for block in blocks:
            m = op_mach[block[0]]
            mseq = seq[m]
            l = mach_pos[block[0]]
            r = mach_pos[block[-1]]
            if l >= r:
                continue
            pairs = {(l, l + 1), (r - 1, r)}
            for (a, b) in pairs:
                if a < 0 or b >= len(mseq) or a >= b:
                    continue
                key = (m, a, b, 0)
                if key in seen:
                    continue
                seen.add(key)
                new = list(mseq)
                new[a], new[b] = new[b], new[a]
                tabu_key = (mseq[a], mseq[b]) if mseq[a] < mseq[b] else (mseq[b], mseq[a])
                cands.append((m, new, tabu_key))
            if len(block) > 2:
                # insertion moves: first of block to end, last to beginning
                new1 = list(mseq)
                moved = new1.pop(l)
                new1.insert(r, moved)
                k1 = (m, l, r, 1)
                if k1 not in seen:
                    seen.add(k1)
                    tk = (block[0], block[-1]) if block[0] < block[-1] else (block[-1], block[0])
                    cands.append((m, new1, tk))
                new2 = list(mseq)
                moved = new2.pop(r)
                new2.insert(l, moved)
                k2 = (m, l, r, 2)
                if k2 not in seen:
                    seen.add(k2)
                    tk = (block[0], block[-1]) if block[0] < block[-1] else (block[-1], block[0])
                    cands.append((m, new2, tk))
        return cands

    # ---------- dispatch constructions ----------
    def dispatch(rule, rng=None):
        nxt = [0] * J
        job_ready = [0] * J
        mach_ready = [0] * M
        rem = list(job_tot)
        seq = [[] for _ in range(M)]
        mode = 0
        if rng is not None:
            mode = rng.randrange(3)
        for _ in range(N):
            chosen = -1
            if rng is None:
                best_key = None
                for j in range(J):
                    k = nxt[j]
                    if k >= M:
                        continue
                    op = j * M + k
                    m = op_mach[op]
                    p = op_dur[op]
                    if rule == 0:
                        key = (rem[j], M - k, p)
                    elif rule == 1:
                        key = (M - k, rem[j], p)
                    elif rule == 2:
                        key = (-p, rem[j])
                    elif rule == 3:
                        key = (p, rem[j])
                    elif rule == 4:
                        ef = job_ready[j] if job_ready[j] > mach_ready[m] else mach_ready[m]
                        key = (-(ef + p), rem[j])
                    elif rule == 5:
                        key = (job_tot[j], rem[j])
                    else:
                        ef = job_ready[j] if job_ready[j] > mach_ready[m] else mach_ready[m]
                        key = (rem[j] - ef, rem[j])
                    if best_key is None or key > best_key:
                        best_key = key
                        chosen = j
            else:
                if rng.random() < 0.04:
                    cand = [j for j in range(J) if nxt[j] < M]
                    chosen = cand[rng.randrange(len(cand))]
                else:
                    best_score = None
                    for j in range(J):
                        k = nxt[j]
                        if k >= M:
                            continue
                        if mode == 0:
                            base = float(rem[j])
                        elif mode == 1:
                            base = float(rem[j] + 25 * (M - k))
                        else:
                            base = float(rem[j] * 0.6 + 40 * (M - k) + op_dur[j * M + k])
                        score = base * rng.uniform(0.72, 1.28) + rng.uniform(0.0, 12.0)
                        if best_score is None or score > best_score:
                            best_score = score
                            chosen = j
            j = chosen
            k = nxt[j]
            op = j * M + k
            m = op_mach[op]
            p = op_dur[op]
            seq[m].append(op)
            s = job_ready[j] if job_ready[j] > mach_ready[m] else mach_ready[m]
            e = s + p
            job_ready[j] = e
            mach_ready[m] = e
            nxt[j] += 1
            rem[j] -= p
        return seq

    # ---------- tabu search on critical neighbourhood ----------
    def tabu_search(start_seq, end_time, rng):
        cur = [list(s) for s in start_seq]
        cur_ev = evaluate(cur)
        cur_ms = cur_ev[0]
        if cur_ms >= INF:
            return cur, cur_ms
        best = [list(s) for s in cur]
        best_ms = cur_ms
        tabu = {}
        tenure = 9 + rng.randrange(12) + (N // 250)
        it = 0
        stall = 0
        max_stall = 130
        while it < 3000 and stall < max_stall:
            if best_ms <= lb:
                break
            if (it & 7) == 0 and time.monotonic() >= end_time:
                break
            cands = gen_candidates(cur, cur_ev)
            if not cands:
                break
            chosen = None
            chosen_ms = None
            chosen_ev = None
            chosen_m = -1
            chosen_new = None
            chosen_key = None
            for (m, new_seq, tkey) in cands:
                old = cur[m]
                cur[m] = new_seq
                ev_c = evaluate(cur)
                cur[m] = old
                ms_c = ev_c[0]
                exp = tabu.get(tkey)
                if exp is not None and exp > it and ms_c >= best_ms:
                    continue
                if chosen_ms is None or ms_c < chosen_ms:
                    chosen_ms = ms_c
                    chosen_ev = ev_c
                    chosen_m = m
                    chosen_new = new_seq
                    chosen_key = tkey
                    chosen = True
            if chosen is None:
                break
            cur[chosen_m] = chosen_new
            cur_ms = chosen_ms
            cur_ev = chosen_ev
            tabu[chosen_key] = it + tenure
            if cur_ms < best_ms:
                best_ms = cur_ms
                best = [list(s) for s in cur]
                stall = 0
            else:
                stall += 1
            it += 1
        return best, best_ms

    def perturb(base, rng, strength):
        seq = [list(s) for s in base]
        for _ in range(strength):
            m = rng.randrange(M)
            s = seq[m]
            if len(s) < 2:
                continue
            if rng.random() < 0.5:
                i = rng.randrange(len(s) - 1)
                s[i], s[i + 1] = s[i + 1], s[i]
            else:
                i = rng.randrange(len(s))
                j = rng.randrange(len(s))
                op = s.pop(i)
                s.insert(j, op)
        return seq

    checksum = 0
    for i, v in enumerate(op_dur):
        checksum = (checksum + (i + 1) * v + op_mach[i] * 7) & 0xFFFFFFFF
    rng = random.Random(987654321 ^ checksum ^ (J << 16) ^ M)

    # deterministic initial solutions
    scored = []
    for rule in range(7):
        if time.monotonic() >= deadline:
            break
        s = dispatch(rule)
        ms = evaluate(s)[0]
        scored.append((ms, s))
    scored.sort(key=lambda x: x[0])
    best_seq = scored[0][1]
    best_ms = scored[0][0]

    if best_ms > lb and time.monotonic() < deadline:
        now = time.monotonic()
        slice_end = min(deadline, now + max(2.0, (deadline - now) * 0.35))
        cand, cms = tabu_search(best_seq, slice_end, rng)
        if cms < best_ms:
            best_ms = cms
            best_seq = cand

    # iterated local search / randomised restarts
    while best_ms > lb:
        now = time.monotonic()
        if now >= deadline:
            break
        r = rng.random()
        if r < 0.45:
            start_seq = dispatch(0, rng)
        elif r < 0.60 and len(scored) > 1:
            start_seq = perturb(scored[rng.randrange(min(3, len(scored)))][1], rng, rng.randint(2, 6))
        else:
            strength = rng.randint(3, max(5, N // 70))
            start_seq = perturb(best_seq, rng, strength)
            # if perturbation created a cycle, tabu_search returns INF; retry check
            if evaluate(start_seq)[0] >= INF:
                start_seq = [list(s) for s in best_seq]
        slice_end = min(deadline, time.monotonic() + 2.8)
        cand, cms = tabu_search(start_seq, slice_end, rng)
        if cms < best_ms:
            best_ms = cms
            best_seq = cand

    ev = evaluate(best_seq)
    if ev[0] >= INF:
        return fallback_starts(J, M, mach_jobs, dur_jobs)
    start = ev[1]
    starts = [[0] * M for _ in range(J)]
    for j in range(J):
        base = j * M
        row = starts[j]
        for k in range(M):
            row[k] = start[base + k]
    return starts


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        return 1
    try:
        sock = socket.create_connection(("localhost", 7474))
    except Exception:
        return 1
    try:
        sock.sendall((botname + "\n").encode("ascii"))
        f = sock.makefile("rb")
        while True:
            raw = f.readline()
            if not raw:
                break
            try:
                line = raw.decode("ascii").strip()
            except Exception:
                continue
            if not line:
                continue
            if line.startswith("ROUND"):
                parts = line.split()
                if len(parts) < 4:
                    continue
                round_num = int(parts[1])
                J = int(parts[2])
                M = int(parts[3])
                mach_jobs = []
                dur_jobs = []
                ok = True
                for _j in range(J):
                    jl = f.readline()
                    if not jl:
                        ok = False
                        break
                    toks = jl.decode("ascii").split()
                    # JOB <j> followed by M pairs
                    vals = list(map(int, toks[2:]))
                    mrow = [vals[i] for i in range(0, len(vals) - 1, 2)]
                    drow = [vals[i] for i in range(1, len(vals), 2)]
                    # pad defensively (should not happen)
                    while len(mrow) < M:
                        mrow.append(0)
                        drow.append(1)
                    mach_jobs.append(mrow[:M])
                    dur_jobs.append(drow[:M])
                if not ok:
                    break
                deadline = time.monotonic() + 25.0
                try:
                    starts = solve_instance(J, M, mach_jobs, dur_jobs, deadline)
                except Exception:
                    try:
                        starts = fallback_starts(J, M, mach_jobs, dur_jobs)
                    except Exception:
                        starts = [[0] * M for _ in range(J)]
                        # last-resort serial schedule by job order is built by fallback;
                        # if even that failed, zeros would be invalid, but nothing else to do.
                out = []
                for j in range(J):
                    out.append("START %d %d %s" % (round_num, j, " ".join(str(int(x)) for x in starts[j])))
                data = ("\n".join(out) + "\n").encode("ascii")
                sock.sendall(data)
            elif line.startswith("TOURNAMENT_END"):
                break
            else:
                continue
    finally:
        try:
            sock.close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
