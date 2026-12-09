# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM (thin-ice competitor)

import os
import sys
import socket
import time

WIN = 1000000
INF = 10 ** 9
DIRLIST = (('N', -1, 0), ('E', 0, 1), ('S', 1, 0), ('W', 0, -1))


class Timeout(Exception):
    pass


def slide(grid, W, H, pos, dr, dc, opp):
    # Returns (stop_index, worn_list) or None if the move is illegal.
    r, c = divmod(pos, W)
    worn = []
    cr, cc = r, c
    while True:
        nr = cr + dr
        nc = cc + dc
        if nr < 0 or nr >= H or nc < 0 or nc >= W:
            break
        j = nr * W + nc
        g = grid[j]
        if g == 0 or g == 5 or j == opp:
            break
        worn.append(cr * W + cc)
        cr = nr
        cc = nc
    if not worn:
        return None
    return cr * W + cc, worn


class Game:
    def __init__(self, W, H, side, rows):
        self.W = W
        self.H = H
        self.side = side
        self.opp_side = 'B' if side == 'A' else 'A'
        g = bytearray(W * H)
        posA = posB = -1
        for r in range(H):
            row = rows[r]
            for c in range(W):
                ch = row[c]
                j = r * W + c
                if ch == '#':
                    g[j] = 5
                elif ch == 'A':
                    g[j] = 4
                    posA = j
                elif ch == 'B':
                    g[j] = 4
                    posB = j
                else:
                    g[j] = ord(ch) - 48
        self.grid = g
        self.pos = {'A': posA, 'B': posB}
        self.tt = {}
        self.nodes = 0
        self.deadline = 0.0

    def legal(self, me, opp):
        grid = self.grid
        W = self.W
        H = self.H
        out = []
        for d, dr, dc in DIRLIST:
            s = slide(grid, W, H, me, dr, dc, opp)
            if s:
                out.append((d, s[0], s[1]))
        return out

    def apply(self, who, d):
        me = self.pos[who]
        opp = self.pos['B' if who == 'A' else 'A']
        dr = dc = 0
        for dd, a, b in DIRLIST:
            if dd == d:
                dr, dc = a, b
                break
        s = slide(self.grid, self.W, self.H, me, dr, dc, opp)
        if s is None:
            return
        stop, worn = s
        grid = self.grid
        for j in worn:
            grid[j] -= 1
        self.pos[who] = stop

    def search(self, me, opp, depth, alpha, beta, ply):
        self.nodes += 1
        if not (self.nodes & 255) and time.monotonic() > self.deadline:
            raise Timeout
        grid = self.grid
        W = self.W
        H = self.H
        moves = []
        for d, dr, dc in DIRLIST:
            s = slide(grid, W, H, me, dr, dc, opp)
            if s:
                moves.append((d, s[0], s[1]))
        if not moves:
            return -(WIN - ply)
        if depth <= 0 and len(moves) > 1:
            omoves = []
            for d, dr, dc in DIRLIST:
                s = slide(grid, W, H, opp, dr, dc, me)
                if s:
                    omoves.append(s)
            sc = 100 * (len(moves) - len(omoves))
            sc += sum(grid[m[1]] for m in moves)
            sc -= sum(grid[m[1]] for m in omoves)
            if not omoves:
                sc += 300
            return sc
        ndepth = depth if len(moves) == 1 else depth - 1
        key = (bytes(grid), me, opp)
        tt = self.tt
        e = tt.get(key)
        tmove = None
        if e is not None:
            ed, ev, ef, em = e
            if ed >= depth:
                if ef == 0:
                    return ev
                if ef == 1 and ev >= beta:
                    return ev
                if ef == 2 and ev <= alpha:
                    return ev
            tmove = em
        scored = []
        for m in moves:
            d, stop, worn = m
            pri = -100 if d == tmove else 0
            for j in worn:
                grid[j] -= 1
            cnt = 0
            for _, dr, dc in DIRLIST:
                if slide(grid, W, H, opp, dr, dc, stop):
                    cnt += 1
            for j in worn:
                grid[j] += 1
            scored.append((pri + cnt, m))
        scored.sort(key=lambda x: x[0])
        a0 = alpha
        best = -INF
        bmove = None
        for _, m in scored:
            d, stop, worn = m
            for j in worn:
                grid[j] -= 1
            try:
                v = -self.search(opp, stop, ndepth, -beta, -alpha, ply + 1)
            finally:
                for j in worn:
                    grid[j] += 1
            if v > best:
                best = v
                bmove = d
            if v > alpha:
                alpha = v
                if alpha >= beta:
                    break
        flag = 1 if best >= beta else (2 if best <= a0 else 0)
        if len(tt) > 1200000:
            tt.clear()
        tt[key] = (depth, best, flag, bmove)
        return best

    def choose(self, ms_left):
        me = self.pos[self.side]
        opp = self.pos[self.opp_side]
        moves = self.legal(me, opp)
        if not moves:
            return 'N'
        if len(moves) == 1:
            return moves[0][0]
        b = ms_left * 0.05
        if b > 350.0:
            b = 350.0
        if b < 25.0:
            b = 25.0
        rem = ms_left - 300.0
        if rem < 10.0:
            rem = 10.0
        if b > rem:
            b = rem
        self.deadline = time.monotonic() + b / 1000.0
        self.nodes = 0
        grid = self.grid
        best_d = moves[0][0]
        order = moves[:]
        try:
            for depth in range(1, 64):
                alpha = -INF
                cur = None
                res = []
                for m in order:
                    d, stop, worn = m
                    for j in worn:
                        grid[j] -= 1
                    try:
                        v = -self.search(opp, stop, depth - 1, -INF, -alpha, 1)
                    finally:
                        for j in worn:
                            grid[j] += 1
                    res.append((v, m))
                    if v > alpha:
                        alpha = v
                        cur = m
                if cur is not None:
                    best_d = cur[0]
                res.sort(key=lambda x: -x[0])
                order = [m for _, m in res]
                if alpha >= WIN - 500 or alpha <= -WIN + 500:
                    break
        except Timeout:
            pass
        return best_d


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((name + '\n').encode('ascii'))
    buf = b''

    def readline():
        nonlocal buf
        while b'\n' not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                return None
            buf += chunk
        i = buf.index(b'\n')
        line = buf[:i]
        buf = buf[i + 1:]
        return line.decode('ascii', 'replace')

    game = None
    while True:
        line = readline()
        if line is None:
            break
        if line.startswith('GAME'):
            p = line.split()
            W = int(p[2])
            H = int(p[3])
            side = p[4]
            rows = []
            for _ in range(H):
                rows.append(readline())
            game = Game(W, H, side, rows)
        elif line.startswith('TURN'):
            p = line.split()
            om = p[1]
            ms = int(p[2])
            if om != '-':
                game.apply(game.opp_side, om)
            d = game.choose(ms)
            game.apply(game.side, d)
            sock.sendall(('MOVE ' + d + '\n').encode('ascii'))
        elif line.startswith('TOURNAMENT_END'):
            break
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
