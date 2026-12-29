# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
# bot author: Claude 3.5 Sonnet
import os
import sys
import socket
import time
import random

def solve(jobs, J, M, deadline):
    best_starts = None
    best_makespan = float('inf')

    while True:
        if time.time() >= deadline:
            break

        job_next = [0] * J
        job_ready = [0] * J
        machine_free = [0] * M
        starts = [[0] * M for _ in range(J)]
        scheduled = 0
        total_ops = J * M

        while scheduled < total_ops:
            min_es = 10**9
            candidates = []
            for j in range(J):
                k = job_next[j]
                if k == M:
                    continue
                st, dur = jobs[j][k]
                jr = job_ready[j]
                mf = machine_free[st]
                es = jr if jr > mf else mf
                if es < min_es:
                    min_es = es
                    candidates = [(j, k, st, dur)]
                elif es == min_es:
                    candidates.append((j, k, st, dur))

            j, k, st, dur = random.choice(candidates)
            starts[j][k] = min_es
            job_ready[j] = min_es + dur
            machine_free[st] = min_es + dur
            job_next[j] += 1
            scheduled += 1

        # Left-shift to tighten schedule
        ops_order = []
        for j in range(J):
            for k in range(M):
                ops_order.append((starts[j][k], j, k))
        ops_order.sort()

        machine_free = [0] * M
        job_ready = [0] * J
        for _, j, k in ops_order:
            st, dur = jobs[j][k]
            jr = job_ready[j]
            mf = machine_free[st]
            es = jr if jr > mf else mf
            starts[j][k] = es
            job_ready[j] = es + dur
            machine_free[st] = es + dur

        makespan = max(job_ready)
        if makespan < best_makespan:
            best_makespan = makespan
            best_starts = [row[:] for row in starts]

    if best_starts is None:
        best_starts = [[0] * M for _ in range(J)]
    return best_starts

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))

    f = sock.makefile('r', newline='\n')

    while True:
        line = f.readline()
        if not line:
            break
        line = line.strip()
        if line.startswith('ROUND'):
            parts = line.split()
            round_num = int(parts[1])
            J = int(parts[2])
            M = int(parts[3])

            jobs = []
            for _ in range(J):
                job_line = f.readline().strip()
                job_parts = job_line.split()
                ops = []
                for k in range(M):
                    st = int(job_parts[2 + 2*k])
                    dur = int(job_parts[3 + 2*k])
                    ops.append((st, dur))
                jobs.append(ops)

            deadline = time.time() + 28.0
            starts = solve(jobs, J, M, deadline)

            for j in range(J):
                s_str = ' '.join(str(x) for x in starts[j])
                sock.sendall(f'START {round_num} {j} {s_str}\n'.encode('ascii'))

            # Read server response and END_ROUND
            f.readline()
            f.readline()
        elif line == 'TOURNAMENT_END':
            break

    sock.close()

if __name__ == '__main__':
    main()
