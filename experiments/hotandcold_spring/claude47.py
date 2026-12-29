# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# HotAndCold bot
import os
import sys
import socket


def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    sock.sendall((botname + '\n').encode('ascii'))
    rfile = sock.makefile('rb')

    def read_line():
        line = rfile.readline()
        if not line:
            return None
        return line.decode('ascii').rstrip('\r\n')

    def send_line(s):
        sock.sendall((s + '\n').encode('ascii'))

    try:
        while True:
            line = read_line()
            if line is None:
                break
            tokens = line.split()
            if not tokens:
                continue
            if tokens[0] == 'TOURNAMENT_END':
                break
            if tokens[0] == 'ROUND':
                try:
                    W = int(tokens[2])
                    H = int(tokens[3])
                    K = int(tokens[4])
                    F = int(tokens[5])
                except (IndexError, ValueError):
                    continue
                play_round(W, H, K, F, read_line, send_line)
    except Exception:
        pass
    finally:
        try:
            sock.close()
        except Exception:
            pass


def play_round(W, H, K, F, read_line, send_line):
    invalid = False
    while True:
        line = read_line()
        if line is None:
            return
        tokens = line.split()
        if not tokens:
            continue
        head = tokens[0]
        if head == 'END_ROUND':
            return
        if head == 'OK':
            continue
        if head == 'INVALID':
            invalid = True
            continue
        if head == 'FIELD':
            if invalid:
                continue
            res = play_field(W, H, K, read_line, send_line)
            if res == 'disconnect':
                return
            if res != 'ok':
                invalid = True


def play_field(W, H, K, read_line, send_line):
    probes = []
    S = {(x, y) for y in range(H) for x in range(W)}
    match_grid = [[0] * W for _ in range(H)]

    def update_after_dist(px, py, d):
        probes.append((px, py, d))
        # Prune cells within manhattan < d from (px, py)
        for dy in range(-(d - 1), d):
            yy = py + dy
            if 0 <= yy < H:
                rem = (d - 1) - abs(dy)
                x0 = px - rem
                if x0 < 0:
                    x0 = 0
                x1 = px + rem
                if x1 >= W:
                    x1 = W - 1
                for xx in range(x0, x1 + 1):
                    S.discard((xx, yy))
        # Match update: cells on diamond (manhattan == d)
        for dy in range(-d, d + 1):
            yy = py + dy
            if 0 <= yy < H:
                rem = d - abs(dy)
                if rem == 0:
                    if 0 <= px < W and (px, yy) in S:
                        match_grid[yy][px] += 1
                elif rem > 0:
                    xx1 = px - rem
                    xx2 = px + rem
                    if 0 <= xx1 < W and (xx1, yy) in S:
                        match_grid[yy][xx1] += 1
                    if 0 <= xx2 < W and (xx2, yy) in S:
                        match_grid[yy][xx2] += 1

    def do_probe(px, py):
        send_line(f'PROBE {px} {py}')
        line = read_line()
        if line is None:
            return 'disconnect'
        tokens = line.split()
        if not tokens:
            return 'error'
        head = tokens[0]
        if head == 'FOUND':
            S.discard((px, py))
            return 'found'
        if head == 'DIST':
            try:
                d = int(tokens[1])
            except (IndexError, ValueError):
                return 'error'
            update_after_dist(px, py, d)
            return 'dist'
        if head == 'INVALID':
            return 'invalid'
        return 'error'

    remaining = K

    # Initial grid probes: 4x3 pattern
    nx, ny = 4, 3
    initial = []
    for iy in range(ny):
        for ix in range(nx):
            px = (ix + 1) * W // (nx + 1)
            py = (iy + 1) * H // (ny + 1)
            initial.append((px, py))

    for (px, py) in initial:
        if remaining <= 0:
            break
        r = do_probe(px, py)
        if r == 'found':
            remaining -= 1
        elif r == 'dist':
            pass
        elif r == 'invalid':
            return 'invalid'
        elif r == 'disconnect':
            return 'disconnect'
        else:
            return 'error'

    # Greedy phase
    while remaining > 0:
        if not S:
            fb = None
            for yy in range(H):
                if fb is not None:
                    break
                for xx in range(W):
                    ok = True
                    for ppx, ppy, pd in probes:
                        if abs(xx - ppx) + abs(yy - ppy) < pd:
                            ok = False
                            break
                    if ok:
                        fb = (xx, yy)
                        break
            if fb is not None:
                S.add(fb)
            else:
                S.add((0, 0))

        # Find max match value in S
        max_m = -1
        for xx, yy in S:
            m = match_grid[yy][xx]
            if m > max_m:
                max_m = m

        # Collect ties
        tied = [(xx, yy) for (xx, yy) in S if match_grid[yy][xx] == max_m]

        if len(tied) == 1:
            best = tied[0]
        else:
            best = tied[0]
            best_s = None
            for xx, yy in tied:
                s = 0
                for ppx, ppy, pd in probes:
                    s += abs(xx - ppx) + abs(yy - ppy) - pd
                if best_s is None or s < best_s:
                    best_s = s
                    best = (xx, yy)

        px, py = best
        r = do_probe(px, py)
        if r == 'found':
            remaining -= 1
        elif r == 'dist':
            pass
        elif r == 'invalid':
            return 'invalid'
        elif r == 'disconnect':
            return 'disconnect'
        else:
            return 'error'

    return 'ok'


if __name__ == '__main__':
    main()
