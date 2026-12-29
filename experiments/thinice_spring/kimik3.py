# bot author: Kimi K3 (moonshotai/kimi-k3 via OpenRouter)
# bot author: Claude Opus 4.6 (Anthropic)
import os
import sys
import socket
import time
import random

sys.setrecursionlimit(100000)

MATE = 1000000
INF = 2000000
CHARS = ('N', 'E', 'S', 'W')
CDIR = {'N': 0, 'E': 1, 'S': 2, 'W': 3}


class SearchTimeout(Exception):
    pass


class Engine:
    def __init__(self):
        self.tt = {}
        self.nodes = 0
        self.deadline = 0.0
        self.W = 0
        self.H = 0
        self.N = 0
        self.side = 0
        self.dur = []
        self.pa = 0
        self.pb = 0
        self.to_move = 0
        self.hash = 0
        self.NXT = []
        self.neigh = []
        self.ZD = []
        self.ZA = []
        self.ZB = []
        self.ZS = 0

    def new_game(self, W, H, rows, side_char):
        self.W = W
        self.H = H
        N = W * H
        self.N = N
        self.side = 0 if side_char == 'A' else 1
        dur = [0] * N
        pa = -1
        pb = -1
        for r in range(H):
            row = rows[r]
            base = r * W
            for c in range(W):
                ch = row[c]
                i = base + c
                if ch == '#':
                    dur[i] = -1
                elif ch == 'A':
                    dur[i] = 4
                    pa = i
                elif ch == 'B':
                    dur[i] = 4
                    pb = i
                else:
                    dur[i] = ord(ch) - 48
        self.dur = dur
        self.pa = pa
        self.pb = pb
        self.to_move = 0
        NXT = [[-1, -1, -1, -1] for _ in range(N)]
        for r in range(H):
            base = r * W
            for c in range(W):
                i = base + c
                e = NXT[i]
                if r > 0:
                    e[0] = i - W
                if c + 1 < W:
                    e[1] = i + 1
                if r + 1 < H:
                    e[2] = i + W
                if c > 0:
                    e[3] = i - 1
        self.NXT = NXT
        self.neigh = [tuple(x for x in e if x >= 0) for e in NXT]
        rng = random.Random(0x5EED + N)
        ZD = [[rng.getrandbits(64) for _ in range(5)] for _ in range(N)]
        ZA = [rng.getrandbits(64) for _ in range(N)]
        ZB = [rng.getrandbits(64) for _ in range(N)]
        self.ZD = ZD
        self.ZA = ZA
        self.ZB = ZB
        self.ZS = rng.getrandbits(64)
        h = 0
        for i in range(N):
            v = dur[i]
            if v >= 0:
                h ^= ZD[i][v]
        h ^= ZA[pa] ^ ZB[pb]
        self.hash = h
        self.tt = {}

    def _mobility(self, cur, opp):
        NXT = self.NXT
        dur = self.dur
        m = 0
        e = NXT[cur]
        n = e[0]
        if n >= 0 and dur[n] > 0 and n != opp:
            m += 1
        n = e[1]
        if n >= 0 and dur[n] > 0 and n != opp:
            m += 1
        n = e[2]
        if n >= 0 and dur[n] > 0 and n != opp:
            m += 1
        n = e[3]
        if n >= 0 and dur[n] > 0 and n != opp:
            m += 1
        return m

    def _do(self, d, stop, cur):
        dur = self.dur
        NXT = self.NXT
        ZD = self.ZD
        h = self.hash
        worn = []
        c = cur
        while c != stop:
            old = dur[c]
            new = old - 1
            dur[c] = new
            h ^= ZD[c][old] ^ ZD[c][new]
            worn.append(c)
            c = NXT[c][d]
        if self.to_move == 0:
            h ^= self.ZA[cur] ^ self.ZA[stop]
            self.pa = stop
        else:
            h ^= self.ZB[cur] ^ self.ZB[stop]
            self.pb = stop
        h ^= self.ZS
        self.hash = h
        self.to_move ^= 1
        return worn

    def _undo(self, d, stop, cur, worn):
        dur = self.dur
        ZD = self.ZD
        h = self.hash
        if self.to_move == 1:
            h ^= self.ZA[cur] ^ self.ZA[stop]
            self.pa = cur
        else:
            h ^= self.ZB[cur] ^ self.ZB[stop]
            self.pb = cur
        h ^= self.ZS
        self.to_move ^= 1
        for c in worn:
            old = dur[c]
            new = old + 1
            dur[c] = new
            h ^= ZD[c][old] ^ ZD[c][new]
        self.hash = h

    def apply_permanent(self, d):
        dur = self.dur
        NXT = self.NXT
        if self.to_move == 0:
            cur = self.pa
            opp = self.pb
        else:
            cur = self.pb
            opp = self.pa
        nxt = NXT[cur][d]
        if nxt < 0 or dur[nxt] <= 0 or nxt == opp:
            return False
        stop = cur
        while nxt >= 0 and dur[nxt] > 0 and nxt != opp:
            stop = nxt
            nxt = NXT[nxt][d]
        ZD = self.ZD
        h = self.hash
        c = cur
        while c != stop:
            old = dur[c]
            new = old - 1
            dur[c] = new
            h ^= ZD[c][old] ^ ZD[c][new]
            c = NXT[c][d]
        if self.to_move == 0:
            h ^= self.ZA[cur] ^ self.ZA[stop]
            self.pa = stop
        else:
            h ^= self.ZB[cur] ^ self.ZB[stop]
            self.pb = stop
        h ^= self.ZS
        self.hash = h
        self.to_move ^= 1
        return True

    def evaluate(self):
        dur = self.dur
        neigh = self.neigh
        N = self.N
        pa = self.pa
        pb = self.pb
        distA = [-1] * N
        distA[pa] = 0
        q = [pa]
        for c in q:
            nd = distA[c] + 1
            for nb in neigh[c]:
                if distA[nb] < 0 and dur[nb] > 0 and nb != pb:
                    distA[nb] = nd
                    q.append(nb)
        distB = [-1] * N
        distB[pb] = 0
        q = [pb]
        for c in q:
            nd = distB[c] + 1
            for nb in neigh[c]:
                if distB[nb] < 0 and dur[nb] > 0 and nb != pa:
                    distB[nb] = nd
                    q.append(nb)
        massA = 0
        massB = 0
        cellsA = 0
        cellsB = 0
        for i in range(N):
            v = dur[i]
            if v <= 0:
                continue
            da = distA[i]
            db = distB[i]
            if da >= 0:
                if db < 0 or da < db:
                    massA += v
                    cellsA += 1
                elif da != db:
                    massB += v
                    cellsB += 1
            elif db >= 0:
                massB += v
                cellsB += 1
        mobA = self._mobility(pa, pb)
        mobB = self._mobility(pb, pa)
        s = 6 * (massA - massB) + 2 * (cellsA - cellsB) + 6 * (mobA - mobB)
        if self.to_move == 0:
            return s
        return -s

    def search(self, depth, alpha, beta, ply):
        self.nodes += 1
        if (self.nodes & 127) == 0 and time.monotonic() > self.deadline:
            raise SearchTimeout()
        h = self.hash
        tt = self.tt
        entry = tt.get(h)
        tt_move = -1
        if entry is not None:
            e_depth, e_val, e_flag, e_move = entry
            if e_depth >= depth:
                v = e_val
                if v > MATE // 2:
                    v -= ply
                elif v < -MATE // 2:
                    v += ply
                if e_flag == 0:
                    return v
                if e_flag == 1 and v >= beta:
                    return v
                if e_flag == 2 and v <= alpha:
                    return v
            tt_move = e_move
        dur = self.dur
        NXT = self.NXT
        if self.to_move == 0:
            cur = self.pa
            opp = self.pb
        else:
            cur = self.pb
            opp = self.pa
        moves = []
        row = NXT[cur]
        for d in range(4):
            nxt = row[d]
            if nxt < 0 or dur[nxt] <= 0 or nxt == opp:
                continue
            stop = cur
            while nxt >= 0 and dur[nxt] > 0 and nxt != opp:
                stop = nxt
                nxt = NXT[nxt][d]
            moves.append((d, stop))
        if not moves:
            return -MATE + ply
        ext = 1 if len(moves) == 1 else 0
        if depth <= 0 and not ext:
            return self.evaluate()
        first = None
        rest = []
        for m in moves:
            if m[0] == tt_move:
                first = m
            else:
                rest.append(m)
        if depth >= 2 and len(rest) > 1:
            scored = []
            for (d, stop) in rest:
                worn = self._do(d, stop, cur)
                if self.to_move == 0:
                    ncur = self.pa
                    nopp = self.pb
                else:
                    ncur = self.pb
                    nopp = self.pa
                om = self._mobility(ncur, nopp)
                mm = self._mobility(nopp, ncur)
                scored.append((om, -mm, d, stop))
                self._undo(d, stop, cur, worn)
            scored.sort()
            rest = [(d, stop) for (_, _, d, stop) in scored]
        if first is not None:
            ordered = [first]
            ordered.extend(rest)
        else:
            ordered = rest
        alpha_orig = alpha
        best = -INF
        best_move = ordered[0][0]
        for (d, stop) in ordered:
            worn = self._do(d, stop, cur)
            val = -self.search(depth - 1 + ext, -beta, -alpha, ply + 1)
            self._undo(d, stop, cur, worn)
            if val > best:
                best = val
                best_move = d
                if val > alpha:
                    alpha = val
                    if alpha >= beta:
                        break
        sv = best
        if sv > MATE // 2:
            sv += ply
        elif sv < -MATE // 2:
            sv -= ply
        if best <= alpha_orig:
            flag = 2
        elif best >= beta:
            flag = 1
        else:
            flag = 0
        tt[h] = (depth, sv, flag, best_move)
        return best

    def choose_move(self, ms_left):
        self.to_move = self.side
        if self.to_move == 0:
            cur = self.pa
            opp = self.pb
        else:
            cur = self.pb
            opp = self.pa
        dur = self.dur
        row = self.NXT[cur]
        legal = []
        for d in range(4):
            n = row[d]
            if n >= 0 and dur[n] > 0 and n != opp:
                legal.append(d)
        if not legal:
            return 0
        if len(legal) == 1:
            return legal[0]
        if ms_left > 5000:
            budget = ms_left // 12 + 40
            if budget > 1400:
                budget = 1400
        elif ms_left > 1500:
            budget = ms_left // 8
        else:
            budget = ms_left // 4 - 15
            if budget < 6:
                budget = 6
        self.deadline = time.monotonic() + budget / 1000.0
        self.nodes = 0
        if len(self.tt) > 1500000:
            self.tt.clear()
        best = legal[0]
        try:
            last_dt = 0.0
            for depth in range(1, 1000):
                ds = time.monotonic()
                val = self.search(depth, -INF, INF, 0)
                last_dt = time.monotonic() - ds
                entry = self.tt.get(self.hash)
                if entry is not None and entry[3] in legal:
                    best = entry[3]
                if val > MATE // 2 or val < -MATE // 2:
                    break
                if time.monotonic() + 3.0 * last_dt > self.deadline:
                    break
        except SearchTimeout:
            pass
        if best not in legal:
            best = legal[0]
        return best


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    sock.sendall(name.encode('ascii') + b'\n')
    f = sock.makefile('rb')
    eng = Engine()
    while True:
        line = f.readline()
        if not line:
            break
        msg = line.decode('ascii', 'replace')
        if msg.endswith('\n'):
            msg = msg[:-1]
        if msg.startswith('GAME'):
            try:
                parts = msg.split()
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
                rows = []
                ok = True
                for _ in range(H):
                    rl = f.readline()
                    if not rl:
                        ok = False
                        break
                    rs = rl.decode('ascii', 'replace')
                    if rs.endswith('\n'):
                        rs = rs[:-1]
                    rows.append(rs[4:])
                if ok:
                    eng.new_game(W, H, rows, side)
            except Exception:
                pass
        elif msg.startswith('TURN'):
            try:
                parts = msg.split()
                opp_move = parts[1]
                ms_left = int(parts[2])
            except Exception:
                continue
            sent = False
            try:
                if opp_move != '-':
                    eng.apply_permanent(CDIR[opp_move])
                d = eng.choose_move(ms_left)
                sock.sendall(b'MOVE ' + CHARS[d].encode('ascii') + b'\n')
                sent = True
                eng.apply_permanent(d)
            except Exception:
                if not sent:
                    try:
                        sock.sendall(b'MOVE N\n')
                    except Exception:
                        break
        elif msg.startswith('RESULT'):
            eng.tt = {}
        elif msg.startswith('TOURNAMENT_END'):
            break
    try:
        f.close()
    except Exception:
        pass
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit(0)
