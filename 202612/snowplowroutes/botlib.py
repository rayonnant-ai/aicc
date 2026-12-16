"""Shared client loop for the SnowplowRoutes test bots (not shown to models).

run(solve) connects, registers with BOTNAME, and for each round calls
solve(W, H, P, depot, streets, deadline) -> list of P move strings
('' for an idle plow).
"""
import os
import socket
import sys
import time


def read_round(f, parts):
    r, W, H, P, dx, dy, S = parts[1], *map(int, parts[2:8])
    streets = []
    for _ in range(S):
        q = f.readline().split()
        streets.append(tuple(int(v) for v in q[1:7]))
    return r, W, H, P, (dx, dy), streets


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
        r, W, H, P, depot, streets = read_round(f, parts)
        routes = solve(W, H, P, depot, streets, t0 + 30.0 - margin)
        sock.sendall(''.join(f"ROUTE {r} {k} {m or '.'}\n" for k, m in enumerate(routes)).encode())
