# Baseline: protocol smoke test. Stacks every box in one column at x = 0.
# Always valid, deliberately poor.
import os
import socket
import sys


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit("BOTNAME not set")
    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('r', encoding='ascii', newline='\n')
    sock.sendall((name + '\n').encode())
    while True:
        line = f.readline()
        if not line or line == 'TOURNAMENT_END\n':
            return
        parts = line.split()
        if parts[0] != 'ROUND':
            continue
        W, N = int(parts[2]), int(parts[3])
        out, y = [], 0
        for _ in range(N):
            _, i, w, h = f.readline().split()
            w, h = int(w), int(h)
            rot = 1 if w < h else 0          # lay the long side along x
            out.append(f"PLACE {i} 0 {y} {rot}\n")
            y += min(w, h)
        sock.sendall((''.join(out) + 'END\n').encode())
        f.readline()                          # OK / INVALID
        f.readline()                          # END_ROUND


if __name__ == '__main__':
    main()
