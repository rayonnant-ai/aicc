"""Fault-injecting bot. BADMODE selects the fault, applied in every round:
timeout   - probe once, then stall past the 30 s budget
malformed - send 'PROBE 01 2'
oob       - probe x = W
spam      - pipeline 500 probes at (0, 0) without reading, then read replies
quit      - probe once, then close the socket in round 2
crlf      - send probes terminated with CRLF
huge      - send a 200-byte line
"""
import os
import socket
import sys
import time

MODE = os.environ.get('BADMODE', 'timeout')
name = os.environ['BOTNAME']
s = socket.create_connection(('localhost', 7474))
f = s.makefile('r', encoding='ascii', newline='\n')
s.sendall((name + '\n').encode())


def send(line, end='\n'):
    s.sendall((line + end).encode())


while True:
    line = f.readline()
    if not line:
        break
    line = line.rstrip('\n')
    print('<<', line, flush=True)
    if line == 'TOURNAMENT_END':
        break
    if not line.startswith('ROUND '):
        continue
    _, r, W, H, K, F = line.split()
    W = int(W)
    print('<<', f.readline().rstrip(), flush=True)   # FIELD 1
    if MODE == 'timeout':
        send('PROBE 0 0')
        print('<<', f.readline().rstrip(), flush=True)
        time.sleep(31)
    elif MODE == 'malformed':
        send('PROBE 01 2')
    elif MODE == 'oob':
        send(f'PROBE {W} 0')
    elif MODE == 'spam':
        s.sendall(b'PROBE 0 0\n' * 500)
    elif MODE == 'quit':
        send('PROBE 0 0')
        if r == '2':
            s.close()
            sys.exit(0)
    elif MODE == 'crlf':
        send('PROBE 0 0', end='\r\n')
    elif MODE == 'huge':
        send('PROBE ' + '9' * 200 + ' 0')
