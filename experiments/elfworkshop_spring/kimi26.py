# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
# bot author: GPT-4
import os
import sys
import socket
import time
import random
from collections import deque

def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())

    f = sock.makefile('rb')

    def readline():
        line = f.readline()
        if not line:
            return None
        return line.decode().strip()

    line = readline()
    while line is not None and not line.startswith('ROUND'):
        if line.startswith('TOURNAMENT_END'):
            return
        line = readline()

    if line is None:
        sys.exit(0)

    while True:
        parts = line.split()
        round_num = int(parts[1])
        J = int(parts[2])
        M = int(parts[3])

        jobs = []
        for _ in range(J):
            data = list(map(int, readline().split()))
            stations = []
            durs = []
            for k in range(M):
                stations.append(data[1 + 2 * k])
                durs.append(data[1 + 2 * k + 1)
            jobs.append((stations, durs))

        deadline = time.perf_counter() + 28.0
        start_times = solve(J, M, jobs, deadline)

        for j in range(J):
            parts_out = ['START', str(round_num), str(j)]
            parts_out.extend(str(t) for t in start_times[j])
            sock.sendall((' '.join(parts_out) + '\n').encode())

        line = readline()
        if line is None:
            break
        line = readline()
        if line is None:
            break
        line = readline()
        if line is None or line.startswith('TOURNAMENT_END'):
            break

def solve(J, M, jobs, deadline):
    N = J * M
    station = [jobs[j][0] for j in range(J)]
    dur = [jobs[j][1] for j in range(J)]

    dur_arr = [0] * N
    job_succ = [-1] * N
    base_indeg = [0] * N
    mwkr_suffix = [[0] * (M + 1) for _ in range(J)]

    for j in range(J):
        s = 0
        for k in range(M - 1, -1, -1):
            s += dur[j][k]
            mwkr_suffix[j][k] = s

    for j in range(J):
        for k in range(M):
            u = j * M + k
            dur_arr[u] = dur[j][k]
            if k < M - 1:
                job_succ[u] = u + 1
            if k > 0:
                base_indeg[u] = 1

    def evaluate(machine_seq):
        indeg = base_indeg[:]
        mach_succ = [-1] * N
        for m in range(M):
            seq = machine_seq[m]
            for i in range(len(seq) - 1):
                u = seq[i]
                v = seq[i+1]
                mach_succ[u] = v
                indeg[v] += 1

        q = deque()
        dist = [0] * N
        for u in range(N):
            if indeg[u] == 0:
                q.append(u)

        topo_count = 0
        while q:
            u = q.popleft()
            topo_count += 1
            du = dist[u] + dur_arr[u]
            v = job_succ[u]
            if v != -1:
                if dist[v] < du:
                    dist[v] = du
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)
            v = mach_succ[u]
            if v != -1:
                if dist[v] < du:
                    dist[v] = du
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)

        if topo_count != N:
            return None, None
        makespan = 0
        for u in range(N):
            val = dist[u] + dur_arr[u]
            if val > makespan:
                makespan = val
        return makespan, dist

    def build_schedule(priority_fn, alpha):
        job_step = [0] * J
        machine_time = [0] * M
        job_time = [0] * J
        machine_seq = [[] for _ in range(M)]

        for _ in range(N):
            best_start = 10**9
            best_finish = 10**9
            candidates = []
            for j in range(J):
                k = job_step[j]
                if k >= M:
                    continue
                m = station[j][k]
                p = dur[j][k]
                t = job_time[j]
                if machine_time[m] > t:
                    t = machine_time[m]
                f = t + p
                if t < best_start:
                    best_start = t
                if f < best_finish:
                    best_finish = f
                candidates.append((j, k, m, p, t, f))

            active = [c for c in candidates if c[4] < best_finish]
            if not active:
                active = candidates

            scored = [(priority_fn(c), c) for c in active]
            scored.sort(key=lambda x: x[0])
            k = max(1, int(len(scored) * alpha) + 1)
            if k > len(scored):
                k = len(scored)
            chosen = scored[random.randrange(k)][1]

            j, k, m, p, t, f = chosen
            u = j * M + k
            machine_seq[m].append(u)
            job_time[j] = t + p
            machine_time[m] = t + p
            job_step[j] = k + 1

        return machine_seq

    def prio_mwkr(c):
        return -mwkr_suffix[c[0]][c[1]]
    def prio_spt(c):
        return c[3]
    def prio_lpt(c):
        return -c[3]
    def prio_est(c):
        return c[4]
    def prio_rand(c):
        return random.random()

    priority_fns = [prio_mwkr, prio_spt, prio_lpt, prio_est, prio_rand]

    best_seq = None
    best_ms = 10**18
    best_dist = None

    iteration = 0
    while time.perf_counter() < deadline - 18.0:
        fn = priority_fns[iteration % len(priority_fns)]
        if iteration < 5:
            alpha = 0.0
        elif iteration < 20:
            alpha = 0.2
        else:
            alpha = 0.5
        seq = build_schedule(fn, alpha)
        ms, dist = evaluate(seq)
        if ms is not None and ms < best_ms:
            best_ms = ms
            best_seq = seq
            best_dist = dist
        iteration += 1

    if best_seq is not None:
        cur_seq = [list(s) for s in best_seq]
        cur_ms = best_ms
        cur_dist = best_dist

        while time.perf_counter() < deadline:
            # Hill climbing
            improved = True
            while improved and time.perf_counter() < deadline:
                improved = False
                machines = list(range(M))
                random.shuffle(machines)
                for m in machines:
                    seq = cur_seq[m]
                    L = len(seq)
                    if L < 2:
                        continue
                    start_i = random.randrange(L - 1)
                    for offset in range(L - 1):
                        i = (start_i + offset) % (L - 1)
                        a = seq[i]
                        b = seq[i+1]
                        seq[i] = b
                        seq[i+1] = a
                        ms, dist = evaluate(cur_seq)
                        if ms is not None and ms < cur_ms:
                            cur_ms = ms
                            cur_dist = dist
                            improved = True
                            break
                        seq[i] = a
                        seq[i+1] = b
                    if improved:
                        break

            if cur_ms < best_ms:
                best_ms = cur_ms
                best_dist = cur_dist[:]
                best_seq = [list(s) for s in cur_seq]

            # Perturbation
            perturbed = False
            for _ in range(5):
                m = random.randrange(M)
                seq = cur_seq[m]
                if len(seq) < 2:
                    continue
                i = random.randrange(len(seq) - 1)
                a = seq[i]
                b = seq[i+1]
                seq[i] = b
                seq[i+1] = a
                ms, dist = evaluate(cur_seq)
                if ms is not None:
                    cur_ms = ms
                    cur_dist = dist
                    perturbed = True
                    break
                seq[i] = a
                seq[i+1] = b
            if not perturbed:
                break

    start_times = [[0] * M for _ in range(J)]
    for j in range(J):
        for k in range(M):
            u = j * M + k
            start_times[j][k] = best_dist[u]

    return start_times

if __name__ == '__main__':
    main()
