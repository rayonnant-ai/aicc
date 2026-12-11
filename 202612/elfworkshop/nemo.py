# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
# bot author: GPT-4o
import os
import sys
import socket
import time
import random

def read_line(file_obj):
    line = file_obj.readline()
    if not line:
        return None
    return line.rstrip('\n')

def solve(jobs, J, M, deadline):
    total_time = [sum(dur for _, dur in job) for job in jobs]
    best_makespan = float('inf')
    best_start_times = None

    def evaluate(order):
        nonlocal best_makespan, best_start_times
        machine_available = [0] * M
        job_finish = [0] * J
        start_times = [[0] * M for _ in range(J)]
        for j in order:
            job_finish_time = 0
            for k in range(M):
                station, duration = jobs[j][k]
                earliest = max(job_finish_time, machine_available[station])
                start_times[j][k] = earliest
                job_finish_time = earliest + duration
                machine_available[station] = earliest + duration
            job_finish[j] = job_finish_time
        makespan = max(job_finish)
        if makespan < best_makespan:
            best_makespan = makespan
            best_start_times = start_times

    orders = []
    orders.append(sorted(range(J), key=lambda j: -total_time[j]))  # LPT
    orders.append(sorted(range(J), key=lambda j: total_time[j]))   # SPT
    for _ in range(20):
        order = list(range(J))
        random.shuffle(order)
        orders.append(order)

    for order in orders:
        if time.monotonic() > deadline:
            break
        evaluate(order)

    order = list(range(J))
    while time.monotonic() < deadline:
        random.shuffle(order)
        evaluate(order)

    if best_start_times is None:
        evaluate(list(range(J)))

    return best_start_times

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())

    f = sock.makefile('r', encoding='ascii')

    while True:
        line = read_line(f)
        if line is None:
            break
        if line.startswith('ROUND'):
            parts = line.split()
            round_num = int(parts[1])
            J = int(parts[2])
            M = int(parts[3])
            jobs = []
            for _ in range(J):
                job_line = read_line(f)
                if job_line is None:
                    break
                parts = job_line.split()
                ops = []
                for i in range(2, len(parts), 2):
                    station = int(parts[i])
                    duration = int(parts[i+1])
                    ops.append((station, duration))
                jobs.append(ops)

            deadline = time.monotonic() + 28.0
            start_times = solve(jobs, J, M, deadline)

            for j in range(J):
                line = f"START {round_num} {j} " + " ".join(str(start_times[j][k]) for k in range(M))
                sock.sendall((line + '\n').encode())

            # Read the OK/INVALID reply
            read_line(f)
        elif line.startswith('TOURNAMENT_END'):
            break
        # Ignore END_ROUND, OK, INVALID, etc.

    sock.close()

if __name__ == '__main__':
    main()
