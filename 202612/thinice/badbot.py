"""ThinIce misbehaving test bot. BADMODE selects the fault:
  timeout - in odd games, answers its first turn 21 s late (late line must be
            swallowed, not read as a later move)
  illegal - in odd games, sends a move into a rock/edge/water; otherwise random
  spam    - plays random moves but sends junk lines while waiting
  quit    - disconnects in the middle of its 3rd game
  crlf    - sends MOVE lines ending in \\r\\n (must be illegal)
"""
import os
import random
import socket
import sys
import time

from naivebot import Board

mode = os.environ.get('BADMODE', 'spam')
name = os.environ.get('BOTNAME')
if not name:
    sys.exit(1)
sock = socket.create_connection(('localhost', 7474))
sock.sendall((name + '\n').encode())
f = sock.makefile('r', encoding='ascii', newline='\n')
board = me = None
game = 0
first = True
while True:
    line = f.readline()
    if not line or line == 'TOURNAMENT_END\n':
        break
    parts = line.split()
    if parts[0] == 'GAME':
        game, H, me = int(parts[1]), int(parts[3]), parts[4]
        board = Board([f.readline().split()[1] for _ in range(H)])
        first = True
        if mode == 'spam':
            sock.sendall(b"MOVE N\nhello\n")
    elif parts[0] == 'TURN':
        opp = 'B' if me == 'A' else 'A'
        if parts[1] != '-':
            board.apply(opp, parts[1])
        legal = board.legal(me)
        d = random.choice(legal)
        if mode == 'timeout' and game % 2 and first:
            time.sleep(21)
        if mode == 'illegal' and game % 2:
            bad = [x for x in 'NESW' if x not in legal]
            if bad:
                sock.sendall(f"MOVE {bad[0]}\n".encode())
                continue
        if mode == 'quit' and game == 3:
            sock.close()
            sys.exit(0)
        first = False
        board.apply(me, d)
        end = '\r\n' if mode == 'crlf' else '\n'
        sock.sendall(f"MOVE {d}{end}".encode())
        if mode == 'spam':
            sock.sendall(b"MOVE S\n")
sock.close()
