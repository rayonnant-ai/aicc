"""Shared protocol code for the test bots (not given to the models)."""
import os
import socket
import sys
from collections import deque

DIRS = {'N': (0, -1), 'E': (1, 0), 'S': (0, 1), 'W': (-1, 0)}


class Game:
    def __init__(self, W, H, side, rows):
        self.W, self.H, self.side, self.rows = W, H, side, rows
        self.dist_cache = {}

    def free(self, x, y):
        return 0 <= x < self.W and 0 <= y < self.H and self.rows[y][x] == '.'

    def dist_from(self, src):
        """BFS distances over floor cells (walls only)."""
        d = self.dist_cache.get(src)
        if d is None:
            d = {src: 0}
            q = deque([src])
            while q:
                x, y = q.popleft()
                for dx, dy in DIRS.values():
                    n = (x + dx, y + dy)
                    if n not in d and self.free(*n):
                        d[n] = d[(x, y)] + 1
                        q.append(n)
            self.dist_cache[src] = d
        return d

    def step_towards(self, me, goal, avoid=None):
        """First step of a shortest path from me to goal, avoiding cell `avoid`."""
        dg = self.dist_from(goal)
        best, bd = 'STAY', dg.get(me, 10 ** 9)
        for name, (dx, dy) in DIRS.items():
            n = (me[0] + dx, me[1] + dy)
            if self.free(*n) and n != avoid and dg.get(n, 10 ** 9) < bd:
                best, bd = name, dg[n]
        return best


def run(choose, label='bot'):
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit('BOTNAME not set')
    s = socket.create_connection(('localhost', 7474))
    s.sendall((name + '\n').encode())
    f = s.makefile('r', encoding='ascii', newline='\n')
    game = None
    g = 0
    while True:
        line = f.readline()
        if not line:
            return
        p = line.split()
        if p[0] == 'GAME':
            g, W, H, side = int(p[1]), int(p[2]), int(p[3]), p[4]
            rows = [f.readline().split()[2] for _ in range(H)]
            game = Game(W, H, side, rows)
        elif p[0] == 'TURN':
            t = int(p[1])
            me, op = (int(p[2]), int(p[3])), (int(p[4]), int(p[5]))
            n = int(p[8])
            gifts = {(int(p[9 + 3 * k]), int(p[10 + 3 * k])): int(p[11 + 3 * k]) for k in range(n)}
            mv = choose(game, t, me, op, int(p[6]), int(p[7]), gifts)
            if mv is not None:
                s.sendall(f"MOVE {g} {t} {mv}\n".encode())
        elif p[0] == 'TOURNAMENT_END':
            return
