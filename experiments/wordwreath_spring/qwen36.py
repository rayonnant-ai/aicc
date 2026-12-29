# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
# bot author: WordWreath Bot v1.0
import os
import sys
import socket
import time

sys.setrecursionlimit(30000)

def solve_round(k, words):
    start_time = time.monotonic()
    timeout = 18.0

    size = 26 ** k
    adj = [[] for _ in range(size)]

    if k == 2:
        for w in words:
            u = (ord(w[0]) - 97) * 26 + (ord(w[1]) - 97)
            v = (ord(w[-2]) - 97) * 26 + (ord(w[-1]) - 97)
            adj[u].append((v, w, len(w)))
    else:
        for w in words:
            u = (ord(w[0]) - 97) * 676 + (ord(w[1]) - 97) * 26 + (ord(w[2]) - 97)
            v = (ord(w[-3]) - 97) * 676 + (ord(w[-2]) - 97) * 26 + (ord(w[-1]) - 97)
            adj[u].append((v, w, len(w)))

    for u in range(size):
        adj[u].sort(key=lambda x: x[2], reverse=True)

    best_wreath = []
    best_score = 0

    # Quick baseline: single-word wreaths
    for w in words:
        if w[:k] == w[-k:]:
            if len(w) > best_score:
                best_score = len(w)
                best_wreath = [w]

    def dfs(u, start, current_score, path, visited):
        nonlocal best_wreath, best_score
        if time.monotonic() - start_time > timeout:
            return True

        for v, w, length in adj[u]:
            if v == start:
                new_score = current_score + length
                if new_score > best_score:
                    best_score = new_score
                    best_wreath = path + [w]
                continue
            if not visited[v]:
                visited[v] = True
                path.append(w)
                if dfs(v, start, current_score + length, path, visited):
                    return True
                path.pop()
                visited[v] = False
        return False

    start_nodes = [u for u in range(size) if adj[u]]
    start_nodes.sort(key=lambda u: adj[u][0][2] if adj[u] else 0, reverse=True)

    for s in start_nodes:
        if time.monotonic() - start_time > timeout:
            break
        visited = [False] * size
        visited[s] = True
        path = []
        if dfs(s, s, 0, path, visited):
            break

    return best_wreath

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))

    f = sock.makefile('r', encoding='ascii')

    try:
        while True:
            line = f.readline()
            if not line:
                break
            line = line.strip()
            if line == 'TOURNAMENT_END':
                break
            if line.startswith('ROUND '):
                parts = line.split()
                round_num = int(parts[1])
                k = int(parts[2])
                N = int(parts[3])

                words = []
                for _ in range(N):
                    words.append(f.readline().strip())

                wreath = solve_round(k, words)

                for w in wreath:
                    sock.sendall((w + '\n').encode('ascii'))
                sock.sendall(b'END\n')

                f.readline()
                f.readline()
    except Exception:
        pass
    finally:
        sock.close()

if __name__ == '__main__':
    main()
