"""Fault injection. BADMODE selects the fault:
timeout     never answers
malformed   first line has two spaces after ROUTE
emptyroute  first line ends 'ROUTE r 0 ' (empty moves field, trailing space)
wrong_plow  numbers the first line 1 instead of 0
no_street   plow 0 starts by driving off the map
not_closed  plow 0's last move is dropped
unplowed    every move lowercase (drives everything, plows nothing)
partial     sends plow 0's line, then waits past the 30 s
quit        hangs up halfway through the answer
crlf        ends lines with \\r\\n
huge        sends one 200 kB line
spam        answers correctly, then floods 2 MB between rounds
late        answers odd rounds 31 s late (timeout); its late lines must be
            discarded in the next round, which it answers on time
"""
import os
import socket
import time

import botlib
import naivebot

MODE = os.environ.get('BADMODE', 'timeout')


def main():
    name = os.environ['BOTNAME']
    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((name + '\n').encode())
    f = sock.makefile('r', encoding='ascii', newline='\n')
    while True:
        line = f.readline()
        if not line or line.startswith('TOURNAMENT_END'):
            return
        if not line.startswith('ROUND'):
            continue
        r, W, H, P, depot, streets = botlib.read_round(f, line.split())
        routes = naivebot.solve(W, H, P, depot, streets, 0)
        if MODE == 'timeout':
            continue
        if MODE == 'no_street':
            x, y = depot
            off = 'S' if y == 0 else 'W' if x == 0 else 'N' if y == H - 1 else 'E' if x == W - 1 else None
            if off is None:
                # depot is inside the map: find a missing street at the depot
                have = {(s[0], s[1], s[2], s[3]) for s in streets}
                for ch, (dx, dy) in (('N', (0, 1)), ('E', (1, 0)), ('S', (0, -1)), ('W', (-1, 0))):
                    a, b = (x, y), (x + dx, y + dy)
                    key = (min(a, b)[0], min(a, b)[1], max(a, b)[0], max(a, b)[1])
                    if key not in have:
                        off = ch
                        break
            routes[0] = (off or 'N') + routes[0]
        if MODE == 'not_closed':
            routes[0] = routes[0][:-1]
        if MODE == 'unplowed':
            routes = [m.lower() for m in routes]
        rows = [f"ROUTE {r} {k} {m or '.'}" for k, m in enumerate(routes)]
        if MODE == 'malformed':
            rows[0] = f"ROUTE  {r} 0 {routes[0]}"
        elif MODE == 'emptyroute':
            rows[0] = f"ROUTE {r} 0 "
        elif MODE == 'wrong_plow':
            rows[0] = f"ROUTE {r} 1 {routes[0]}"
        elif MODE == 'partial':
            sock.sendall((rows[0] + '\n').encode())
            time.sleep(31)
            continue
        elif MODE == 'quit':
            sock.sendall(('\n'.join(rows[:P // 2]) + '\n' + rows[P // 2][:9]).encode())
            sock.close()
            return
        elif MODE == 'crlf':
            sock.sendall(''.join(x + '\r\n' for x in rows).encode())
            continue
        elif MODE == 'late' and int(r) % 2 == 1:
            time.sleep(31)
        elif MODE == 'huge':
            sock.sendall(f"ROUTE {r} 0 ".encode() + b"Nn" * 100_000 + b"\n")
            continue
        sock.sendall(''.join(x + '\n' for x in rows).encode())
        if MODE == 'spam':
            time.sleep(0.5)
            try:
                sock.sendall(b"junk\n" * 400_000)
            except OSError:
                return


if __name__ == '__main__':
    main()
