"""Shared client loop for the SnowCipher test bots (not shown to models).

run(solve) connects, registers with BOTNAME, and for each round calls
solve(mode, cipher, deadline) -> 26-letter key string.
"""
import os
import socket
import sys
import time


def read_round(f, parts):
    r, mode = parts[1], parts[2]
    line = f.readline()
    assert line.startswith('CIPHER '), line[:40]
    return r, mode, line[len('CIPHER '):].rstrip('\n')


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
        r, mode, cipher = read_round(f, parts)
        key = solve(mode, cipher, t0 + 15.0 - margin)
        sock.sendall(f"KEY {r} {key}\n".encode())
