# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: Qwen
import os
import sys
import socket
import time
import random


def solve_round(round_num, J, M, job_pairs):
    t0 = time.monotonic()
    N = J * M

    mach = [0] * N
    dur = [0] * N
    machine_load = [0] * M
    job_len = [0] * J

    for j, pairs in enumerate(job_pairs):
        base = j * M
        total = 0
        for k in range(M):
            st = pairs[2 * k]
            p = pairs[2 * k + 1]
            op = base + k
            mach[op] = st
            dur[op] = p
            machine_load[st] += p
            total += p
        job_len[j] = total

    rem_flat = [0] * N
    for j in range(J):
        s = 0
        base = j * M
        for k in range(M - 1, -1, -1):
            s += dur[base + k]
            rem_flat[base + k] = s

    lower_bound = max(max(machine_load), max(job_len))

    job_succ = [-1] * N
    base_indeg = [0] * N
    for j in range(J):
        base = j * M
        for k in range(M):
            op = base + k
            if k > 0:
                base_indeg[op] = 1
            if k + 1 < M:
                job_succ[op] = op + 1

    def eval_makespan(seqs):
        indeg = base_indeg[:]
        msucc = [-1] * N

        for seq in seqs:
            prev = -1
            for op in seq:
                if prev != -1:
                    msucc[prev] = op
                    indeg[op] += 1
                prev = op

        start = [0] * N
        q = [i for i in range(N) if indeg[i] == 0]
        head = 0
        makespan = 0
        js = job_succ
        du = dur

        while head < len(q):
            u = q[head]
            head += 1
            finish = start[u] + du[u]
            if finish > makespan:
                makespan = finish

            v = js[u]
            if v != -1:
                if finish > start[v]:
                    start[v] = finish
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)

            v = msucc[u]
            if v != -1:
                if finish > start[v]:
                    start[v] = finish
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)

        if head != N:
            return None
        return makespan

    def eval_full(seqs):
        indeg = base_indeg[:]
        msucc = [-1] * N

        for seq in seqs:
            prev = -1
            for op in seq:
                if prev != -1:
                    msucc[prev] = op
                    indeg[op] += 1
                prev = op

        start = [0] * N
        q = [i for i in range(N) if indeg[i] == 0]
        head = 0
        makespan = 0
        js = job_succ
        du = dur

        while head < len(q):
            u = q[head]
            head += 1
            finish = start[u] + du[u]
            if finish > makespan:
                makespan = finish

            v = js[u]
            if v != -1:
                if finish > start[v]:
                    start[v] = finish
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)

            v = msucc[u]
            if v != -1:
                if finish > start[v]:
                    start[v] = finish
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)

        if head != N:
            return None
        return makespan, start, msucc, q

    def get_candidates(seqs, start, msucc, topo, makespan):
        tail = [0] * N
        js = job_succ
        du = dur

        for u in reversed(topo):
            tu = 0
            finish = start[u] + du[u]

            v = js[u]
            if v != -1 and start[v] == finish:
                val = du[v] + tail[v]
                if val > tu:
                    tu = val

            v = msucc[u]
            if v != -1 and start[v] == finish:
                val = du[v] + tail[v]
                if val > tu:
                    tu = val

            tail[u] = tu

        crit = [False] * N
        for i in range(N):
            if start[i] + du[i] + tail[i] == makespan:
                crit[i] = True

        cands = []
        for m, seq in enumerate(seqs):
            L = len(seq)
            i = 0
            while i < L:
                if not crit[seq[i]]:
                    i += 1
                    continue

                l = i
                while i + 1 < L:
                    u = seq[i]
                    v = seq[i + 1]
                    if crit[v] and start[v] == start[u] + du[u]:
                        i += 1
                    else:
                        break
                r = i

                if r > l:
                    cands.append((m, l))
                    if r - 1 != l:
                        cands.append((m, r - 1))

                i += 1

        return cands

    def build_schedule(rule, rng=None, priority=None):
        next_pos = [0] * J
        job_ready = [0] * J
        machine_time = [0] * M
        seqs = [[] for _ in range(M)]

        ma = mach
        du = dur
        rf = rem_flat
        mm = M
        jj = J
        INF = 10 ** 18

        for _ in range(N):
            min_comp = INF

            for j in range(jj):
                k = next_pos[j]
                if k < mm:
                    op = j * mm + k
                    m = ma[op]
                    jr = job_ready[j]
                    mt = machine_time[m]
                    es = jr if jr > mt else mt
                    c = es + du[op]
                    if c < min_comp:
                        min_comp = c

            chosen_j = -1
            chosen_op = -1
            chosen_m = -1
            chosen_es = 0
            chosen_p = 0
            chosen_k = 0

            if rule < 8:
                best_score = None
                for j in range(jj):
                    k = next_pos[j]
                    if k < mm:
                        op = j * mm + k
                        m = ma[op]
                        p = du[op]
                        jr = job_ready[j]
                        mt = machine_time[m]
                        es = jr if jr > mt else mt

                        if es < min_comp:
                            if rule == 0:
                                score = (p, es, op)
                            elif rule == 1:
                                score = (-p, es, op)
                            elif rule == 2:
                                score = (-rf[op], es, op)
                            elif rule == 3:
                                score = (rf[op], es, op)
                            elif rule == 4:
                                score = (k - mm, es, op)
                            elif rule == 5:
                                score = (mm - k, es, op)
                            elif rule == 6:
                                score = (es, p, op)
                            else:
                                score = (es + p, es, op)

                            if best_score is None or score < best_score:
                                best_score = score
                                chosen_j = j
                                chosen_op = op
                                chosen_m = m
                                chosen_es = es
                                chosen_p = p
                                chosen_k = k

            elif rule == 14:
                best_score = None
                pri = priority
                for j in range(jj):
                    k = next_pos[j]
                    if k < mm:
                        op = j * mm + k
                        m = ma[op]
                        p = du[op]
                        jr = job_ready[j]
                        mt = machine_time[m]
                        es = jr if jr > mt else mt

                        if es < min_comp:
                            score = (pri[j], es, op)
                            if best_score is None or score < best_score:
                                best_score = score
                                chosen_j = j
                                chosen_op = op
                                chosen_m = m
                                chosen_es = es
                                chosen_p = p
                                chosen_k = k

            elif rule == 8:
                count = 0
                for j in range(jj):
                    k = next_pos[j]
                    if k < mm:
                        op = j * mm + k
                        m = ma[op]
                        p = du[op]
                        jr = job_ready[j]
                        mt = machine_time[m]
                        es = jr if jr > mt else mt

                        if es < min_comp:
                            count += 1
                            if rng.randrange(count) == 0:
                                chosen_j = j
                                chosen_op = op
                                chosen_m = m
                                chosen_es = es
                                chosen_p = p
                                chosen_k = k

            else:
                total = 0.0
                for j in range(jj):
                    k = next_pos[j]
                    if k < mm:
                        op = j * mm + k
                        m = ma[op]
                        p = du[op]
                        jr = job_ready[j]
                        mt = machine_time[m]
                        es = jr if jr > mt else mt

                        if es < min_comp:
                            if rule == 9:
                                w = 1.0 / p
                            elif rule == 10:
                                w = float(p)
                            elif rule == 11:
                                w = float(rf[op])
                            elif rule == 12:
                                w = 1.0 / (rf[op] + 1)
                            elif rule == 13:
                                w = 1.0 / (es + 1)
                            else:
                                w = 1.0

                            total += w
                            if rng.random() * total < w:
                                chosen_j = j
                                chosen_op = op
                                chosen_m = m
                                chosen_es = es
                                chosen_p = p
                                chosen_k = k

            if chosen_j < 0:
                break

            seqs[chosen_m].append(chosen_op)
            finish = chosen_es + chosen_p
            job_ready[chosen_j] = finish
            machine_time[chosen_m] = finish
            next_pos[chosen_j] = chosen_k + 1

        return seqs

    def fallback_starts():
        starts = [[0] * M for _ in range(J)]
        t = 0
        for j in range(J):
            cur = t
            base = j * M
            for k in range(M):
                starts[j][k] = cur
                cur += dur[base + k]
            t = cur
        return starts

    def validate_starts(starts):
        intervals = [[] for _ in range(M)]

        for j in range(J):
            prev_end = 0
            base = j * M
            for k in range(M):
                s = starts[j][k]
                if s < 0:
                    return False
                if k > 0 and s < prev_end:
                    return False

                p = dur[base + k]
                f = s + p
                prev_end = f
                intervals[mach[base + k]].append((s, f))

        for ints in intervals:
            ints.sort()
            last = 0
            for s, f in ints:
                if s < last:
                    return False
                last = f

        return True

    initials = []
    K_KEEP = 16

    def consider(seqs):
        make = eval_makespan(seqs)
        if make is None:
            return

        if len(initials) < K_KEEP:
            initials.append((make, seqs))
            initials.sort(key=lambda x: x[0])
        elif make < initials[-1][0]:
            initials[-1] = (make, seqs)
            initials.sort(key=lambda x: x[0])

    # Deterministic dispatching rules.
    for rule in range(8):
        consider(build_schedule(rule))
        if initials and initials[0][0] == lower_bound:
            break

    # Job-priority variants.
    if not (initials and initials[0][0] == lower_bound):
        pri_desc = [-job_len[j] for j in range(J)]
        consider(build_schedule(14, priority=pri_desc))

        pri_asc = [job_len[j] for j in range(J)]
        consider(build_schedule(14, priority=pri_asc))

    seed = (round_num * 1000003 + 987654321) & 0xFFFFFFFF
    rng = random.Random(seed)

    # A short randomized generation phase to obtain diverse starting points.
    gen_deadline = t0 + 1.1
    count = 0
    weight_rules = [8, 9, 10, 11, 12, 13]

    while time.monotonic() < gen_deadline and count < 120:
        if initials and initials[0][0] == lower_bound:
            break

        if count % 7 == 6:
            pri = list(range(J))
            rng.shuffle(pri)
            consider(build_schedule(14, priority=pri))
        else:
            rule = weight_rules[count % len(weight_rules)]
            consider(build_schedule(rule, rng))

        count += 1

    if not initials:
        return fallback_starts()

    initials.sort(key=lambda x: x[0])
    best_make, best_ref = initials[0]
    best_seqs = [list(s) for s in best_ref]

    def hill_climb(seqs, deadline):
        current = [list(s) for s in seqs]
        full = eval_full(current)
        if full is None:
            return current, 10 ** 18

        make, start, msucc, topo = full

        while time.monotonic() < deadline and make > lower_bound:
            cands = get_candidates(current, start, msucc, topo, make)
            if not cands:
                break

            best_cand = None
            best_local = make

            for m, idx in cands:
                if time.monotonic() >= deadline:
                    break

                seq = current[m]
                seq[idx], seq[idx + 1] = seq[idx + 1], seq[idx]
                nm = eval_makespan(current)
                seq[idx], seq[idx + 1] = seq[idx + 1], seq[idx]

                if nm is not None and nm < best_local:
                    best_local = nm
                    best_cand = (m, idx)
                    if nm == lower_bound:
                        break

            if best_cand is None:
                break

            m, idx = best_cand
            seq = current[m]
            seq[idx], seq[idx + 1] = seq[idx + 1], seq[idx]

            full = eval_full(current)
            if full is None:
                seq[idx], seq[idx + 1] = seq[idx + 1], seq[idx]
                break

            make, start, msucc, topo = full

        return current, make

    hard_deadline = t0 + 13.0

    # Improve the best few initial schedules.
    if best_make > lower_bound:
        top_n = min(5, len(initials))
        for i in range(top_n):
            now = time.monotonic()
            if now >= hard_deadline - 1.0:
                break

            slot_len = 3.5 if i == 0 else 1.75
            slot_deadline = min(hard_deadline - 0.7, now + slot_len)

            imp_seqs, imp_make = hill_climb(initials[i][1], slot_deadline)
            if imp_make < best_make:
                best_make = imp_make
                best_seqs = imp_seqs
                if best_make == lower_bound:
                    break

        # If time remains, continue climbing from the current best schedule.
        if best_make > lower_bound:
            now = time.monotonic()
            if now < hard_deadline - 1.0:
                imp_seqs, imp_make = hill_climb(best_seqs, hard_deadline - 0.7)
                if imp_make < best_make:
                    best_make = imp_make
                    best_seqs = imp_seqs

    # Light diversification: perturb the best schedule and re-climb briefly.
    if best_make > lower_bound:
        prng = random.Random(seed ^ 0x55555555)
        fails = 0

        while time.monotonic() < hard_deadline - 2.0 and fails < 3 and best_make > lower_bound:
            pert = [list(s) for s in best_seqs]
            target_swaps = prng.randint(2, 6)
            done = 0
            attempts = 0

            while done < target_swaps and attempts < 25:
                attempts += 1
                m = prng.randrange(M)
                if len(pert[m]) < 2:
                    continue

                idx = prng.randrange(len(pert[m]) - 1)
                seq = pert[m]
                seq[idx], seq[idx + 1] = seq[idx + 1], seq[idx]

                if eval_makespan(pert) is None:
                    seq[idx], seq[idx + 1] = seq[idx + 1], seq[idx]
                else:
                    done += 1

            if done == 0:
                break

            slot = min(time.monotonic() + 2.0, hard_deadline - 0.7)
            imp_seqs, imp_make = hill_climb(pert, slot)

            if imp_make < best_make:
                best_make = imp_make
                best_seqs = imp_seqs
                fails = 0
            else:
                fails += 1

    full = eval_full(best_seqs)
    if full is None:
        return fallback_starts()

    make, start, _, _ = full
    starts = [[0] * M for _ in range(J)]

    for j in range(J):
        base = j * M
        for k in range(M):
            starts[j][k] = int(start[base + k])

    if not validate_starts(starts):
        return fallback_starts()

    return starts


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)

    if len(name) < 1 or len(name) > 32:
        sys.exit(1)

    allowed = set('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-')
    for ch in name:
        if ch not in allowed:
            sys.exit(1)

    sock = None
    end = time.monotonic() + 8.0
    while time.monotonic() < end:
        try:
            sock = socket.create_connection(('127.0.0.1', 7474), timeout=5)
            break
        except OSError:
            time.sleep(0.25)

    if sock is None:
        sys.exit(1)

    sock.settimeout(None)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass

    try:
        sock.sendall((name + '\n').encode('ascii'))
    except OSError:
        sys.exit(1)

    f = sock.makefile('r', encoding='ascii', newline='\n')

    while True:
        line = f.readline()
        if not line:
            break

        line = line.rstrip('\n')
        if not line:
            continue

        parts = line.split()
        if not parts:
            continue

        if parts[0] == 'ROUND':
            if len(parts) != 4:
                continue

            round_num = int(parts[1])
            J = int(parts[2])
            M = int(parts[3])

            job_pairs = []
            ok = True

            for _ in range(J):
                jl = f.readline()
                if not jl:
                    ok = False
                    break

                jp = jl.rstrip('\n').split()
                if len(jp) < 2 + 2 * M:
                    ok = False
                    break

                pairs = list(map(int, jp[2:2 + 2 * M]))
                job_pairs.append(pairs)

            if not ok:
                break

            starts = solve_round(round_num, J, M, job_pairs)

            out_lines = []
            for j in range(J):
                out_lines.append(
                    'START ' + str(round_num) + ' ' + str(j) + ' ' +
                    ' '.join(str(int(x)) for x in starts[j]) + '\n'
                )

            try:
                sock.sendall(''.join(out_lines).encode('ascii'))
            except OSError:
                break

        elif parts[0] == 'TOURNAMENT_END':
            break
        else:
            # OK, INVALID, END_ROUND, or any other control line:
            # send nothing and wait for the next ROUND.
            pass

    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
