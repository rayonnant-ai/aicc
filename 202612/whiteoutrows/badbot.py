"""Fault-injecting bot. BADMODE: timeout, illegal (column W), refull
(drop again into a column answered FULL), malformed, crlf, long, spam,
quit, quitbetween (disconnects right after its first game ends),
early (sends DROP before TURN, then waits). timeout stalls only in
every 4th game it plays, to keep the baseline short. Otherwise plays the
leftmost open column so games reach the fault."""
import os
import sys
import time
from botlib import Conn

MODE = os.environ.get('BADMODE', '')
conn = Conn()
W = H = 0
turns = 0
last = 0
while True:
    line = conn.recv()
    if line is None or line == 'TOURNAMENT_END':
        break
    p = line.split()
    if p[0] == 'GAME':
        W, H = int(p[2]), int(p[3])
        gnum = int(p[1])
        turns = 0
        mine = []
        told_full = set()
        if MODE == 'early':
            conn.send("DROP 0")
    elif p[0] == 'TURN':
        turns += 1
        if turns < 3:
            # normal moves first: leftmost column not known full
            last = next(c for c in range(W) if c not in told_full)
            conn.send(f"DROP {last}")
            continue
        if MODE == 'timeout' and gnum % 4 == 1:
            time.sleep(25)
            conn.send("DROP 0")
        elif MODE == 'illegal':
            conn.send(f"DROP {W}")
        elif MODE == 'malformed':
            conn.send("DROP 01")
        elif MODE == 'crlf':
            conn.sock.sendall(b"DROP 0\r\n")
        elif MODE == 'long':
            conn.send("DROP " + "1" * 70)
        elif MODE == 'spam':
            for _ in range(200):
                conn.send("DROP 0")
        elif MODE == 'quit':
            conn.sock.close()
            sys.exit(0)
        elif MODE == 'refull':
            conn.send("DROP 0")      # column 0 fills up; then repeats it
        elif MODE == 'early':
            pass                     # its early DROP was discarded: times out
        else:
            last = next(c for c in range(W) if c not in told_full)
            conn.send(f"DROP {last}")
    elif p[0] == 'FULL':
        told_full.add(0 if MODE == 'refull' else last)
        if MODE == 'refull':
            conn.send("DROP 0")
        else:
            last = next(c for c in range(W) if c not in told_full)
            conn.send(f"DROP {last}")
    elif p[0] in ('RESULT',):
        print(line, file=sys.stderr)
        if MODE == 'quitbetween':
            conn.sock.close()
            sys.exit(0)
