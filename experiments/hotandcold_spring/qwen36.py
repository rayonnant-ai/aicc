# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
# bot author: Qwen
import os
import socket
import sys

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))

    buf = b''
    def recv_line():
        nonlocal buf
        while b'\n' not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                return None
            buf += chunk
        line, buf = buf.split(b'\n', 1)
        return line.decode('ascii')

    def send_probe(x, y):
        sock.sendall(f"PROBE {x} {y}\n".encode('ascii'))

    while True:
        line = recv_line()
        if not line:
            break
        if line.startswith('ROUND'):
            parts = line.split()
            W, H, K, F = int(parts[2]), int(parts[3]), int(parts[4]), int(parts[5])
            round_invalid = False
            for f in range(1, F+1):
                line = recv_line() # FIELD f
                candidates = [(x, y) for y in range(H) for x in range(W)]
                found = 0
                while found < K:
                    if not candidates:
                        break
                    
                    min_x = min(c[0] for c in candidates)
                    max_x = max(c[0] for c in candidates)
                    min_y = min(c[1] for c in candidates)
                    max_y = max(c[1] for c in candidates)
                    px = (min_x + max_x) // 2
                    py = (min_y + max_y) // 2
                    
                    if (px, py) not in candidates:
                        px, py = min(candidates, key=lambda c: (c[0]-px)**2 + (c[1]-py)**2)

                    send_probe(px, py)
                    reply = recv_line()
                    
                    if reply.startswith('FOUND'):
                        found += 1
                        candidates = [c for c in candidates if c != (px, py)]
                    elif reply.startswith('DIST'):
                        d = int(reply.split()[1])
                        candidates = [c for c in candidates if abs(c[0]-px) + abs(c[1]-py) >= d]
                    elif reply.startswith('INVALID'):
                        round_invalid = True
                        while True:
                            r = recv_line()
                            if r and (r.startswith('END_ROUND') or r == 'TOURNAMENT_END'):
                                break
                        break
                    elif reply == 'TOURNAMENT_END':
                        return
                if round_invalid:
                    break
        elif line.startswith('OK') or line.startswith('END_ROUND'):
            continue
        elif line == 'TOURNAMENT_END':
            break

if __name__ == '__main__':
    main()
