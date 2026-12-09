# Baseline: protocol smoke test. Sends the first short cycle it finds
# (BFS over joints). Always valid, deliberately poor.
import os
import socket
import sys


def first_cycle(words, k):
    out = {}
    for w in words:
        if w[:k] == w[-k:]:
            return [w]
        out.setdefault(w[:k], {}).setdefault(w[-k:], w)
    for s in out:
        prev = {s: None}
        q = [s]
        for u in q:
            for v, w in out.get(u, {}).items():
                if v == s:
                    path, x = [w], u
                    while prev[x] is not None:
                        p = prev[x]
                        path.append(out[p][x])
                        x = p
                    return path[::-1]
                if v not in prev:
                    prev[v] = u
                    q.append(v)
    return []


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
        k, n = int(parts[2]), int(parts[3])
        words = [f.readline()[:-1] for _ in range(n)]
        wreath = first_cycle(words, k)
        sock.sendall((''.join(w + '\n' for w in wreath) + 'END\n').encode())
        print(f.readline().strip(), flush=True)
        f.readline()


if __name__ == '__main__':
    main()
