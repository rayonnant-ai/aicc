# bot author: Kimi K3 (moonshotai/kimi-k3 via OpenRouter)
# bot author: Claude Opus 4.5 (Anthropic)
import os
import sys
import socket
import random
import time

HOST = 'localhost'
PORT = 7474
MAX_PROBES = 400


class LineReader:
    def __init__(self, f):
        self.f = f
        self.stash = []

    def read(self):
        if self.stash:
            return self.stash.pop()
        try:
            line = self.f.readline()
        except OSError:
            return None
        if not line:
            return None
        if line.endswith(b'\n'):
            line = line[:-1]
        return line.decode('ascii', 'replace')

    def push(self, line):
        self.stash.append(line)


class Grid:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.xs = [x for y in range(H) for x in range(W)]
        self.ys = [y for y in range(H) for x in range(W)]
        self.full = set(range(W * H))


class Field:
    def __init__(self, grid, K):
        self.g = grid
        self.left = K
        self.C = set(grid.full)
        self.covers = []  # [px, py, d, active]
        self.probes = []
        self.nprobes = 0

    def apply_dist(self, px, py, d):
        self.covers.append([px, py, d, True])
        xs = self.g.xs
        ys = self.g.ys
        self.C = {c for c in self.C if abs(xs[c] - px) + abs(ys[c] - py) >= d}

    def apply_found(self, fx, fy, left):
        self.left = left
        self.C.discard(fy * self.g.W + fx)
        for cov in self.covers:
            if cov[3] and abs(cov[0] - fx) + abs(cov[1] - fy) == cov[2]:
                cov[3] = False

    def ring_scan(self, px, py, d, cap):
        C = self.C
        xs = self.g.xs
        ys = self.g.ys
        res = []
        if len(C) <= 4 * d:
            for c in C:
                if abs(xs[c] - px) + abs(ys[c] - py) == d:
                    res.append(c)
                    if len(res) >= cap:
                        break
        else:
            W = self.g.W
            H = self.g.H
            for dx in range(-d, d + 1):
                dy = d - (dx if dx >= 0 else -dx)
                x = px + dx
                if 0 <= x < W:
                    y1 = py + dy
                    if 0 <= y1 < H:
                        c = y1 * W + x
                        if c in C:
                            res.append(c)
                    if dy:
                        y2 = py - dy
                        if 0 <= y2 < H:
                            c = y2 * W + x
                            if c in C:
                                res.append(c)
                    if len(res) >= cap:
                        break
        return res

    def choose_probe(self, scale):
        C = self.C
        if not C:
            self.C = set(self.g.full)
            C = self.C
        if not self.probes:
            return 0
        budget = MAX_PROBES - self.nprobes
        if len(C) <= self.left or len(C) <= budget:
            return next(iter(C))
        xs = self.g.xs
        ys = self.g.ys
        active = [cov for cov in self.covers if cov[3]]
        active.sort(key=lambda cov: cov[2])
        max_scan = int(40 * scale) + 10
        max_w = int(50 * scale) + 15
        weights = []
        scanned = 0
        for cov in active:
            if scanned >= max_scan or len(weights) >= max_w:
                break
            px, py, d = cov[0], cov[1], cov[2]
            if len(C) <= 4 * d or 4 * d <= 400:
                S = self.ring_scan(px, py, d, 9)
                scanned += 1
                if len(S) == 1:
                    return S[0]
                if S:
                    weights.append((px, py, d, 1.0 / len(S)))
                else:
                    weights.append((px, py, d, 1.0 / (4.0 * d)))
            else:
                weights.append((px, py, d, 1.0 / (4.0 * d)))
        if self.left == 1 and active:
            res = list(C)
            for cov in active:
                px, py, d = cov[0], cov[1], cov[2]
                res = [c for c in res if abs(xs[c] - px) + abs(ys[c] - py) == d]
                if len(res) <= 1:
                    break
            if res:
                return res[0]
        clist = list(C)
        nsamp = int(180 * scale) + 40
        if len(clist) > nsamp:
            cand = random.sample(clist, nsamp)
        else:
            cand = clist
        recent = self.probes[-25:]
        best = -1
        best_key = None
        for c in cand:
            cx = xs[c]
            cy = ys[c]
            s = 0.0
            for (px, py, d, w) in weights:
                if abs(cx - px) + abs(cy - py) == d:
                    s += w
            md = 0
            if recent:
                md = 1 << 29
                for (px, py) in recent:
                    dd = abs(cx - px) + abs(cy - py)
                    if dd < md:
                        md = dd
            key = (s, md)
            if best_key is None or key > best_key:
                best_key = key
                best = c
        if best < 0:
            best = next(iter(C))
        return best


def play_field(field, lines, sock, round_t0):
    while field.left > 0:
        elapsed = time.time() - round_t0
        if elapsed > 24.0:
            scale = 0.25
        elif elapsed > 18.0:
            scale = 0.5
        else:
            scale = 1.0
        try:
            c = field.choose_probe(scale)
        except Exception:
            c = 0
        x = field.g.xs[c]
        y = field.g.ys[c]
        field.probes.append((x, y))
        field.nprobes += 1
        try:
            sock.sendall(('PROBE %d %d\n' % (x, y)).encode('ascii'))
        except OSError:
            return 'closed'
        line = lines.read()
        if line is None:
            return 'closed'
        parts = line.split()
        t = parts[0]
        try:
            if t == 'DIST':
                field.apply_dist(x, y, int(parts[1]))
            elif t == 'FOUND':
                field.apply_found(x, y, int(parts[1]))
                if field.left == 0:
                    return 'done'
            elif t == 'INVALID':
                return 'invalid'
            else:
                lines.push(line)
                return 'desync'
        except Exception:
            return 'desync'
    return 'done'


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = None
    deadline = time.time() + 9.0
    while True:
        try:
            sock = socket.create_connection((HOST, PORT), timeout=2.0)
            break
        except OSError:
            if time.time() > deadline:
                sys.exit(1)
            time.sleep(0.05)
    sock.settimeout(None)
    try:
        sock.sendall(name.encode('ascii') + b'\n')
    except OSError:
        sys.exit(1)
    lines = LineReader(sock.makefile('rb'))
    grid = None
    K = 0
    round_t0 = time.time()
    while True:
        line = lines.read()
        if line is None:
            break
        parts = line.split()
        if not parts:
            continue
        t = parts[0]
        try:
            if t == 'ROUND':
                W = int(parts[2])
                H = int(parts[3])
                K = int(parts[4])
                grid = Grid(W, H)
                round_t0 = time.time()
            elif t == 'FIELD':
                if grid is None:
                    continue
                field = Field(grid, K)
                status = play_field(field, lines, sock, round_t0)
                if status == 'closed':
                    break
            elif t == 'TOURNAMENT_END':
                break
        except Exception:
            continue
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
