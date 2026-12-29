# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# bot author: Claude (Sonnet 4.5)
import os, sys, socket, time, random


def gt_initial(job_mach, job_dur, J, M, priority, rng):
    rem = [[0] * (M + 1) for _ in range(J)]
    for j in range(J):
        for k in range(M - 1, -1, -1):
            rem[j][k] = rem[j][k + 1] + job_dur[j][k]
    job_next = [0] * J
    job_ready = [0] * J
    mach_ready = [0] * M
    machine_seq = [[] for _ in range(M)]
    for _ in range(J * M):
        best_c = None
        best_m = -1
        for j in range(J):
            k = job_next[j]
            if k < M:
                m = job_mach[j][k]
                d = job_dur[j][k]
                jr = job_ready[j]
                mr = mach_ready[m]
                s = jr if jr > mr else mr
                c = s + d
                if best_c is None or c < best_c:
                    best_c = c
                    best_m = m
        cands = []
        for j in range(J):
            k = job_next[j]
            if k < M:
                m = job_mach[j][k]
                if m == best_m:
                    d = job_dur[j][k]
                    jr = job_ready[j]
                    mr = mach_ready[m]
                    s = jr if jr > mr else mr
                    if s < best_c:
                        if priority == 'mwr':
                            key = -rem[j][k]
                        elif priority == 'spt':
                            key = d
                        elif priority == 'lpt':
                            key = -d
                        elif priority == 'random':
                            key = rng.random()
                        else:
                            key = s
                        cands.append((key, j, k, s, d))
        cands.sort()
        _, j, k, s, d = cands[0]
        end_t = s + d
        mach_ready[best_m] = end_t
        job_ready[j] = end_t
        job_next[j] = k + 1
        machine_seq[best_m].append((j, k))
    return machine_seq


def compute(J, M, job_mach, job_dur, machine_seq):
    end = [[0] * M for _ in range(J)]
    mach_pos = [0] * M
    mach_end = [0] * M
    job_next = [0] * J
    remaining = J * M
    while True:
        did = False
        for m in range(M):
            seq_m = machine_seq[m]
            p = mach_pos[m]
            me = mach_end[m]
            n = len(seq_m)
            while p < n:
                op = seq_m[p]
                j = op[0]
                k = op[1]
                if job_next[j] == k:
                    jp = end[j][k - 1] if k > 0 else 0
                    s = jp if jp > me else me
                    dur = job_dur[j][k]
                    fin = s + dur
                    end[j][k] = fin
                    me = fin
                    p += 1
                    job_next[j] = k + 1
                    remaining -= 1
                    did = True
                else:
                    break
            mach_pos[m] = p
            mach_end[m] = me
        if not did:
            break
    if remaining > 0:
        return None, None
    return max(mach_end), end


def critical_path_and_swaps(J, M, job_mach, job_dur, machine_seq, end):
    makespan = 0
    last = None
    for j in range(J):
        e = end[j][M - 1]
        if e > makespan:
            makespan = e
            last = (j, M - 1)
    if last is None:
        return 0, []
    pos_in_seq = [0] * (J * M)
    for m in range(M):
        for i, op in enumerate(machine_seq[m]):
            pos_in_seq[op[0] * M + op[1]] = i
    path = []
    current = last
    while current is not None:
        path.append(current)
        j, k = current
        m = job_mach[j][k]
        d = job_dur[j][k]
        s = end[j][k] - d
        prev = None
        if k > 0 and end[j][k - 1] == s:
            prev = (j, k - 1)
        else:
            i = pos_in_seq[j * M + k]
            if i > 0:
                prev_op = machine_seq[m][i - 1]
                if end[prev_op[0]][prev_op[1]] == s:
                    prev = prev_op
        current = prev
    path.reverse()
    swaps = []
    seen = set()
    i = 0
    n = len(path)
    while i < n:
        j0, k0 = path[i]
        m0 = job_mach[j0][k0]
        jlen = i
        while jlen + 1 < n:
            j1, k1 = path[jlen + 1]
            if job_mach[j1][k1] == m0:
                jlen += 1
            else:
                break
        if jlen > i:
            j_a, k_a = path[i]
            pa = pos_in_seq[j_a * M + k_a]
            key = (m0, pa)
            if key not in seen:
                seen.add(key)
                swaps.append(key)
            if jlen - i >= 2:
                j_b, k_b = path[jlen - 1]
                pb = pos_in_seq[j_b * M + k_b]
                key = (m0, pb)
                if key not in seen:
                    seen.add(key)
                    swaps.append(key)
        i = jlen + 1
    return makespan, swaps


def local_search(J, M, job_mach, job_dur, machine_seq, makespan, end, deadline):
    cur_seq = [list(s) for s in machine_seq]
    cur_ms = makespan
    cur_end = end
    while time.monotonic() < deadline:
        _, swaps = critical_path_and_swaps(J, M, job_mach, job_dur, cur_seq, cur_end)
        if not swaps:
            break
        best_move = None
        best_move_ms = cur_ms
        best_move_end = None
        for m, p in swaps:
            if time.monotonic() >= deadline:
                break
            cur_seq[m][p], cur_seq[m][p + 1] = cur_seq[m][p + 1], cur_seq[m][p]
            ms, e = compute(J, M, job_mach, job_dur, cur_seq)
            cur_seq[m][p], cur_seq[m][p + 1] = cur_seq[m][p + 1], cur_seq[m][p]
            if ms is not None and ms < best_move_ms:
                best_move_ms = ms
                best_move = (m, p)
                best_move_end = e
        if best_move is None:
            break
        m, p = best_move
        cur_seq[m][p], cur_seq[m][p + 1] = cur_seq[m][p + 1], cur_seq[m][p]
        cur_ms = best_move_ms
        cur_end = best_move_end
    return cur_seq, cur_ms, cur_end


def solve(jobs, M, time_limit):
    t0 = time.monotonic()
    J = len(jobs)
    job_mach = [[s for s, d in route] for route in jobs]
    job_dur = [[d for s, d in route] for route in jobs]
    deadline = t0 + time_limit
    rng = random.Random(12345)

    best_ms = None
    best_end = None
    best_seq = None

    for prio in ['mwr', 'lpt', 'spt', 'random', 'random']:
        if time.monotonic() >= deadline:
            break
        seq = gt_initial(job_mach, job_dur, J, M, prio, rng)
        ms, end = compute(J, M, job_mach, job_dur, seq)
        if ms is None:
            continue
        if best_ms is None or ms < best_ms:
            best_ms = ms
            best_end = end
            best_seq = [list(s) for s in seq]
        seq2, ms2, end2 = local_search(J, M, job_mach, job_dur, seq, ms, end, deadline)
        if best_ms is None or ms2 < best_ms:
            best_ms = ms2
            best_end = end2
            best_seq = seq2

    stagnant = 0
    while time.monotonic() < deadline:
        seq = [list(s) for s in best_seq]
        n_perturb = rng.randint(2, 6) + stagnant // 5
        for _ in range(n_perturb):
            m = rng.randrange(M)
            L = len(seq[m])
            if L >= 2:
                p = rng.randrange(L - 1)
                seq[m][p], seq[m][p + 1] = seq[m][p + 1], seq[m][p]
        ms, end = compute(J, M, job_mach, job_dur, seq)
        if ms is None:
            stagnant += 1
            continue
        seq2, ms2, end2 = local_search(J, M, job_mach, job_dur, seq, ms, end, deadline)
        if ms2 < best_ms:
            best_ms = ms2
            best_end = end2
            best_seq = seq2
            stagnant = 0
        else:
            stagnant += 1

    starts = [[best_end[j][k] - job_dur[j][k] for k in range(M)] for j in range(J)]
    return starts


def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.stderr.write('BOTNAME not set\n')
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))

    buf = bytearray()

    def readline():
        while True:
            i = buf.find(b'\n')
            if i >= 0:
                line = bytes(buf[:i]).decode('ascii', errors='replace')
                del buf[:i + 1]
                return line
            try:
                data = sock.recv(65536)
            except OSError:
                return None
            if not data:
                return None
            buf.extend(data)

    while True:
        line = readline()
        if line is None:
            break
        if not line:
            continue
        if line.startswith('ROUND '):
            parts = line.split()
            round_num = int(parts[1])
            J = int(parts[2])
            M = int(parts[3])
            jobs = []
            for _ in range(J):
                jl = readline()
                if jl is None:
                    return
                jp = jl.split()
                steps = []
                for k in range(M):
                    s = int(jp[2 + 2 * k])
                    d = int(jp[3 + 2 * k])
                    steps.append((s, d))
                jobs.append(steps)
            try:
                starts = solve(jobs, M, 27.0)
            except Exception:
                starts = [[0] * M for _ in range(J)]
            out_lines = []
            for j in range(J):
                parts_out = ['START', str(round_num), str(j)]
                parts_out.extend(str(x) for x in starts[j])
                out_lines.append(' '.join(parts_out))
            data = ('\n'.join(out_lines) + '\n').encode('ascii')
            try:
                sock.sendall(data)
            except OSError:
                return
            resp = readline()
            if resp is None:
                return
        elif line.startswith('END_ROUND'):
            continue
        elif line.startswith('TOURNAMENT_END'):
            break
        else:
            continue

    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
