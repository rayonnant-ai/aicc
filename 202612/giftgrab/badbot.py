"""Fault bots for the baseline race; BADMODE picks the fault. Each otherwise
plays like the greedy reference bot."""
import os
import sys
import time
import refbot
from botlib import run

MODE = os.environ.get('BADMODE', '')
calls = [0]


def choose(g, t, me, op, sc, osc, gifts):
    calls[0] += 1
    mv = refbot.choose(g, t, me, op, sc, osc, gifts)
    if MODE == 'slow':            # every answer 200 ms late: should all count as STAY
        time.sleep(0.2)
    elif MODE == 'sometimesslow' and t % 3 == 0:
        time.sleep(0.2)
    elif MODE == 'malformed':
        return 'go' if t % 2 else mv
    elif MODE == 'quit' and calls[0] == 200:   # disconnects mid-game
        os._exit(0)
    elif MODE == 'silent':
        return None
    return mv



if __name__ == '__main__':
    if MODE in ('crlf', 'wrongturn', 'spam'):
        import socket
        name = os.environ['BOTNAME']
        s = socket.create_connection(('localhost', 7474))
        s.sendall((name + '\n').encode())
        f = s.makefile('r', encoding='ascii', newline='\n')
        g = 0
        while True:
            line = f.readline()
            if not line:
                break
            p = line.split()
            if p[0] == 'GAME':
                g = int(p[1])
            elif p[0] == 'TURN':
                t = int(p[1])
                if MODE == 'crlf':
                    s.sendall(f"MOVE {g} {t} E\r\n".encode())
                elif MODE == 'wrongturn':
                    s.sendall(f"MOVE {g} {t + 1} E\n".encode())
                elif MODE == 'spam':
                    s.sendall((f"MOVE {g} {t} S\n" * 50).encode())
            elif p[0] == 'TOURNAMENT_END':
                break
        sys.exit(0)
    run(choose)
