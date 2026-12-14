"""Shared client loop for the SnowflakeDigits test bots (not shown to models).

run(solve) connects, registers with BOTNAME, and for each round calls
solve(d, targets, deadline) -> list of expression strings, one per target.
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
        r, d, n = parts[1], int(parts[2]), int(parts[3])
        targets = [int(f.readline().split()[2]) for _ in range(n)]
        exprs = solve(d, targets, t0 + 30.0 - margin)
        sock.sendall(''.join(f"EXPR {r} {i} {e}\n" for i, e in enumerate(exprs)).encode())


SMALL = {}


def small_table(d):
    """Cheapest known expressions for small integers (table up to 6 digits)."""
    if d not in SMALL:
        from refsolver import build_table
        SMALL[d] = build_table(d, 6)
    return SMALL[d]


def horner10(d, N):
    """Always-valid decimal construction: ((c0*10+c1)*10+c2)... with 10 and
    each decimal digit taken from the small table."""
    T = small_table(d)
    ten = '(' + T[10][1] + ')'
    digits = [int(c) for c in str(N)]
    e = '(' + T[digits[0]][1] + ')'
    for c in digits[1:]:
        e = '(' + e + '*' + ten + ('+(' + T[c][1] + ')' if c else '') + ')'
    return e
