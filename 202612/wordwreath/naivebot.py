# Baseline: greedy walk. From each joint, keep taking the longest word to an
# unvisited joint; whenever a word leads back into the walk, the loop it
# closes is a candidate. Best candidate within 3 s.
import os
import socket
import sys
import time


def solve(words, k, budget=3.0):
    t_end = time.monotonic() + budget
    out = {}
    for w in words:
        u, v = w[:k], w[-k:]
        if v not in out.setdefault(u, {}) or len(w) > len(out[u][v]):
            out[u][v] = w
    best, best_val = [], 0
    for w in words:
        if w[:k] == w[-k:] and len(w) > best_val:
            best, best_val = [w], len(w)
    for s in out:
        if time.monotonic() > t_end:
            break
        pos = {s: 0}
        path = [s]
        used = []
        u = s
        while True:
            nxt = sorted(out.get(u, {}).items(), key=lambda kv: -len(kv[1]))
            # a word back into the walk closes a loop
            for v, w in nxt:
                if v in pos:
                    loop = used[pos[v]:] + [w]
                    val = sum(len(x) for x in loop)
                    if val > best_val:
                        best, best_val = loop, val
            step = next(((v, w) for v, w in nxt if v not in pos), None)
            if step is None:
                break
            v, w = step
            pos[v] = len(path)
            path.append(v)
            used.append(w)
            u = v
    return best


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
        wreath = solve(words, k)
        sock.sendall((''.join(w + '\n' for w in wreath) + 'END\n').encode())
        print(f.readline().strip(), flush=True)
        f.readline()


if __name__ == '__main__':
    main()
