# bot author: Kimi K3 (moonshotai/kimi-k3 via OpenRouter)
# bot author: Claude (Anthropic) — GiftGrab tournament bot
import os
import sys
import socket
from collections import deque

DIRS = (('N', 0, -1), ('E', 1, 0), ('S', 0, 1), ('W', -1, 0))


class Game:
    def __init__(self):
        self.W = 0
        self.H = 0
        self.grid = []
        self.g = 0

    def bfs(self, sx, sy):
        W, H, grid = self.W, self.H, self.grid
        dist = [[-1] * W for _ in range(H)]
        dist[sy][sx] = 0
        dq = deque()
        dq.append((sx, sy))
        while dq:
            x, y = dq.popleft()
            d = dist[y][x] + 1
            if x > 0 and grid[y][x - 1] != '#' and dist[y][x - 1] < 0:
                dist[y][x - 1] = d
                dq.append((x - 1, y))
            if x < W - 1 and grid[y][x + 1] != '#' and dist[y][x + 1] < 0:
                dist[y][x + 1] = d
                dq.append((x + 1, y))
            if y > 0 and grid[y - 1][x] != '#' and dist[y - 1][x] < 0:
                dist[y - 1][x] = d
                dq.append((x, y - 1))
            if y < H - 1 and grid[y + 1][x] != '#' and dist[y + 1][x] < 0:
                dist[y + 1][x] = d
                dq.append((x, y + 1))
        return dist

    def step_toward(self, x, y, ox, oy, tx, ty):
        """Pick a move direction from (x,y) toward (tx,ty), avoiding the
        opponent's current cell where possible."""
        if (x, y) == (tx, ty):
            return 'STAY'
        tdist = self.bfs(tx, ty)
        cur = tdist[y][x]
        if cur < 0:
            return 'STAY'
        cands = []
        for name, dx, dy in DIRS:
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.W and 0 <= ny < self.H and self.grid[ny][nx] != '#':
                d = tdist[ny][nx]
                if d >= 0:
                    cands.append((d, name, nx, ny))
        if not cands:
            return 'STAY'
        cands.sort(key=lambda c: c[0])
        # Prefer a strictly-closer cell that isn't the opponent's current cell.
        for d, name, nx, ny in cands:
            if d < cur and (nx, ny) != (ox, oy):
                return name
        # Otherwise any move that isn't into the opponent's cell.
        for d, name, nx, ny in cands:
            if (nx, ny) != (ox, oy):
                return name
        return 'STAY'

    def choose(self, t, x, y, ox, oy, gifts):
        turns_left = 150 - t
        mydist = self.bfs(x, y)
        oppdist = self.bfs(ox, oy)

        best = None  # (score, value, -dist, gx, gy)
        for gx, gy, gv in gifts:
            dm = mydist[gy][gx]
            if dm < 0 or dm > turns_left:
                continue
            do = oppdist[gy][gx]
            score = gv / (dm + 1.0)
            if do >= 0:
                if do < dm:
                    score *= 0.2          # opponent likely gets there first
                elif do == dm:
                    score *= 0.7          # contested; collision possible
            key = (score, gv, -dm)
            if best is None or key > best[0]:
                best = (key, gx, gy)

        if best is not None:
            _, gx, gy = best
            return self.step_toward(x, y, ox, oy, gx, gy)

        # No worthwhile gift: drift toward the board centre to cover spawns.
        cx, cy = self.W // 2, self.H // 2
        bestcell = None
        for yy in range(self.H):
            row = self.grid[yy]
            for xx in range(self.W):
                if row[xx] != '#' and mydist[yy][xx] >= 0:
                    k = (abs(xx - cx) + abs(yy - cy), mydist[yy][xx])
                    if bestcell is None or k < bestcell[0]:
                        bestcell = (k, xx, yy)
        if bestcell is None:
            return 'STAY'
        _, tx, ty = bestcell
        return self.step_toward(x, y, ox, oy, tx, ty)


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    sock.sendall(name.encode('ascii') + b'\n')
    f = sock.makefile('rb')

    game = Game()

    while True:
        line = f.readline()
        if not line:
            break
        try:
            parts = line.decode('ascii').split()
        except UnicodeDecodeError:
            continue
        if not parts:
            continue
        tag = parts[0]

        if tag == 'GAME':
            game.g = int(parts[1])
            game.W = int(parts[2])
            game.H = int(parts[3])
            game.grid = []
            for _ in range(game.H):
                rl = f.readline().decode('ascii').split()
                game.grid.append(rl[2])

        elif tag == 'TURN':
            t = int(parts[1])
            x = int(parts[2])
            y = int(parts[3])
            ox = int(parts[4])
            oy = int(parts[5])
            n = int(parts[8])
            gifts = []
            idx = 9
            for _ in range(n):
                gx = int(parts[idx])
                gy = int(parts[idx + 1])
                gv = int(parts[idx + 2])
                idx += 3
                gifts.append((gx, gy, gv))
            try:
                mv = game.choose(t, x, y, ox, oy, gifts)
            except Exception:
                mv = 'STAY'
            try:
                sock.sendall(('MOVE %d %d %s\n' % (game.g, t, mv)).encode('ascii'))
            except OSError:
                break

        elif tag == 'TOURNAMENT_END':
            break
        # RESULT and anything else: ignore, keep reading.

    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
