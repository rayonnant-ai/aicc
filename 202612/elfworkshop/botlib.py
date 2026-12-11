"""Shared client loop for the ElfWorkshop test bots (not shown to models).

run(solve) connects, registers with BOTNAME, and for each round calls
solve(jobs, M, deadline) -> starts, where jobs[j] = [(machine, duration), ...]
and starts[j][k] is the start time of job j's k-th step.
"""
import os
import socket
import sys
import time


def run(solve, margin=3.0):
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit("BOTNAME not set")
    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((name + '\n').encode())
    f = sock.makefile('r', encoding='ascii', newline='\n')
    while True:
        line = f.readline()
        if not line:
            return
        parts = line.split()
        if not parts:
            continue
        if parts[0] == 'TOURNAMENT_END':
            return
        if parts[0] != 'ROUND':
            continue
        t0 = time.monotonic()
        J, M = int(parts[2]), int(parts[3])
        jobs = []
        for _ in range(J):
            nums = list(map(int, f.readline().split()[2:]))
            jobs.append([(nums[2 * k], nums[2 * k + 1]) for k in range(M)])
        starts = solve(jobs, M, t0 + 30.0 - margin)
        out = ''.join(f"START {parts[1]} {j} " + ' '.join(map(str, row)) + '\n'
                      for j, row in enumerate(starts))
        sock.sendall(out.encode())


def dispatch(jobs, M, key):
    """Non-delay list scheduling: repeatedly schedule, among each job's next
    step, the one with the earliest possible start; break ties by key(j, k).
    Returns starts."""
    J = len(jobs)
    nxt = [0] * J
    job_free = [0] * J
    mach_free = [0] * M
    starts = [[0] * M for _ in range(J)]
    for _ in range(J * M):
        best = None
        for j in range(J):
            k = nxt[j]
            if k == M:
                continue
            m, p = jobs[j][k]
            s = max(job_free[j], mach_free[m])
            cand = (s, key(j, k), j)
            if best is None or cand < best:
                best = cand
        s, _, j = best
        k = nxt[j]
        m, p = jobs[j][k]
        starts[j][k] = s
        job_free[j] = mach_free[m] = s + p
        nxt[j] += 1
    return starts
