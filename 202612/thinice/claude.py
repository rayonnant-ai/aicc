# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import time
import random
import threading
import gc

WIN = 1000000
MT = 900000
INF = 10 ** 9


class Timeout(Exception):
    pass


class Game:
    def __init__(self, W, H, side, rows):
        self.W = W
        self.H = H
        SW = W + 2
        self.SW = SW
        size = SW * (H + 2)
        self.size = size
        dur = [0] * size
        pa = pb = -1
        for r in range(H):
            row = rows[r] if r < len(rows) else ''
            base = (r + 1) * SW + 1
            for c in range(W):
                ch = row[c] if c < len(row) else '#'
                idx = base + c
                if ch == 'A':
                    pa = idx
                    dur[idx] = 4
                elif ch == 'B':
                    pb = idx
                    dur[idx] = 4
                elif ch in '1234':
                    dur[idx] = int(ch)
        self.dur = dur
        self.pos = [pa, pb]
        self.me = 0 if side == 'A' else 1
        rnd = random.Random(987654321 + W * 131 + H)
        self.R = [rnd.getrandbits(62) for _ in range(size)]
        self.RM = [rnd.getrandbits(62) for _ in range(size)]
        self.RO = [rnd.getrandbits(62) for _ in range(size)]
        self.BIT = [1 << i for i in range(size)]
        self.DIRS = (-SW, 1, SW, -1)
        self.DNAME = {-SW: 'N', 1: 'E', SW: 'S', -1: 'W'}
        self.DOF = {'N': -SW, 'E': 1, 'S': SW, 'W': -1}
        self.tt = {}
        self.memo = {}
        self.sep = False
        self.line = []
        self.solved = False
        self.solo_cells = None
        self.rng = random.Random(4242)

    # ------------------------------------------------------------ basics
    def legal(self, player):
        p = self.pos[player]
        o = self.pos[1 - player]
        dur = self.dur
        return [d for d in self.DIRS if dur[p + d] and p + d != o]

    def apply_move(self, player, d):
        p = self.pos[player]
        o = self.pos[1 - player]
        dur = self.dur
        n = p + d
        if n < 0 or n >= self.size or not dur[n] or n == o:
            return False
        c = p
        while True:
            dur[c] -= 1
            c = n
            n += d
            if not dur[n] or n == o:
                break
        self.pos[player] = c
        return True

    def ice_mask(self):
        ice = 0
        BIT = self.BIT
        for i, v in enumerate(self.dur):
            if v:
                ice |= BIT[i]
        return ice

    def flood(self, start, ice):
        SW = self.SW
        a = 1 << start
        while True:
            na = (a | a << 1 | a >> 1 | a << SW | a >> SW) & ice
            if na == a:
                return a
            a = na

    def check_line(self, p, line):
        d2 = self.dur[:]
        c = p
        for d in line:
            n = c + d
            if not d2[n]:
                return False
            while True:
                d2[c] -= 1
                c = n
                n += d
                if not d2[n]:
                    break
        return True

    def after_move(self, d):
        if self.sep and self.line and self.line[0] == d:
            self.line = self.line[1:]
        else:
            self.line = []
            self.solved = False

    # ------------------------------------------------------------ choose
    def choose(self, ms_left, t0):
        me = self.me
        legal = self.legal(me)
        if not legal:
            return self.DIRS[0]
        if len(legal) == 1:
            return legal[0]
        saved = self.dur[:]
        d = legal[0]
        try:
            if not self.sep:
                ice = self.ice_mask()
                reg = self.flood(self.pos[me], ice)
                if not (reg >> self.pos[1 - me]) & 1:
                    self.sep = True
            if self.sep:
                d = self.think_solo(legal, ms_left, t0)
            else:
                d = self.think_ab(legal, ms_left, t0)
        except Exception:
            d = legal[0]
        finally:
            self.dur[:] = saved
        if d not in legal:
            d = legal[0]
        return d

    # ------------------------------------------------------------ alpha-beta
    def think_ab(self, legal, ms_left, t0):
        dur = self.dur
        SW = self.SW
        nSW = -SW
        BIT = self.BIT
        R = self.R
        RM = self.RM
        RO = self.RO
        tt = self.tt
        if len(tt) > 400000:
            tt.clear()
        tt_get = tt.get
        M = [0] * 5
        h = 0
        total = 0
        for i, v in enumerate(dur):
            if v:
                total += v
                h += v * R[i]
                b = BIT[i]
                M[1] |= b
                if v > 1:
                    M[2] |= b
                    if v > 2:
                        M[3] |= b
                        if v > 3:
                            M[4] |= b
        est = total / 6.0
        if est < 10.0:
            est = 10.0
        elif est > 45.0:
            est = 45.0
        if ms_left < 700:
            budget = max(0.008, ms_left / 40000.0)
        else:
            budget = min(1.5, (ms_left - 500) / 1000.0 / est)
        perf = time.perf_counter
        deadline = t0 + budget
        nodes = 0
        maxply = 9
        MOB = (-70, -22, 0, 8, 12)
        TW = 1
        SEPW = 4

        def evaluate(p, o, m1):
            m2 = 0
            q = o - SW
            if dur[q] and q != p:
                m2 += 1
            q = o + 1
            if dur[q] and q != p:
                m2 += 1
            q = o + SW
            if dur[q] and q != p:
                m2 += 1
            q = o - 1
            if dur[q] and q != p:
                m2 += 1
            if m2 == 0:
                df = p - o
                if (df != 1 and df != -1 and df != SW and df != nSW) or dur[p] == 1:
                    return WIN - 1
            bp = BIT[p]
            bo = BIT[o]
            free = M[1] ^ bp ^ bo
            a = fa = bp
            b = fb = bo
            while True:
                fa = (fa << 1 | fa >> 1 | fa << SW | fa >> SW) & free
                free ^= fa
                a |= fa
                fb = (fb << 1 | fb >> 1 | fb << SW | fb >> SW) & free
                if fb:
                    free ^= fb
                    b |= fb
                elif not fa:
                    break
            m2m = M[2]
            m3m = M[3]
            m4m = M[4]
            ta = a.bit_count() + (a & m2m).bit_count() + (a & m3m).bit_count() + (a & m4m).bit_count()
            tb = b.bit_count() + (b & m2m).bit_count() + (b & m3m).bit_count() + (b & m4m).bit_count()
            if (a << 1 | a >> 1 | a << SW | a >> SW) & b:
                return TW * (ta - tb) + MOB[m1] - MOB[m2]
            return SEPW * (ta - tb) - 2

        def search(p, o, h, depth, alpha, beta, ply):
            nonlocal nodes
            nodes += 1
            if not (nodes & 127):
                if perf() > deadline:
                    raise Timeout
            key = h + RM[p] + RO[o]
            e = tt_get(key)
            tm = 0
            if e is not None:
                if e[0] >= depth:
                    v = e[2]
                    f = e[1]
                    if f == 0:
                        return v
                    if f == 1:
                        if v >= beta:
                            return v
                    elif v <= alpha:
                        return v
                tm = e[3]
            ms = []
            q = p - SW
            if dur[q] and q != o:
                ms.append(nSW)
            q = p + 1
            if dur[q] and q != o:
                ms.append(1)
            q = p + SW
            if dur[q] and q != o:
                ms.append(SW)
            q = p - 1
            if dur[q] and q != o:
                ms.append(-1)
            n = len(ms)
            if n == 0:
                return -WIN
            if n == 1 and ply < maxply:
                nd = depth
            elif depth <= 0:
                v = evaluate(p, o, n)
                tt[key] = (0, 0, v, 0)
                return v
            else:
                nd = depth - 1
                if tm and ms[0] != tm and tm in ms:
                    ms.remove(tm)
                    ms.insert(0, tm)
            a0 = alpha
            best = -INF
            bm = ms[0]
            if beta > MT:
                cb = beta + 1
            elif beta < -MT:
                cb = beta - 1
            else:
                cb = beta
            ncb = -cb
            for d in ms:
                c = p
                nx = p + d
                h2 = h
                while True:
                    v = dur[c] - 1
                    dur[c] = v
                    M[v + 1] ^= BIT[c]
                    h2 -= R[c]
                    c = nx
                    nx += d
                    if not dur[nx] or nx == o:
                        break
                if alpha > MT:
                    cal = alpha + 1
                elif alpha < -MT:
                    cal = alpha - 1
                else:
                    cal = alpha
                val = -search(o, c, h2, nd, ncb, -cal, ply + 1)
                while c != p:
                    c -= d
                    v = dur[c] + 1
                    dur[c] = v
                    M[v] ^= BIT[c]
                if val > MT:
                    val -= 1
                elif val < -MT:
                    val += 1
                if val > best:
                    best = val
                    bm = d
                    if val > alpha:
                        alpha = val
                        if alpha >= beta:
                            break
            if best <= a0:
                f = 2
            elif best >= beta:
                f = 1
            else:
                f = 0
            tt[key] = (depth, f, best, bm)
            return best

        me = self.me
        p = self.pos[me]
        o = self.pos[1 - me]
        order = legal[:]
        rkey = h + RM[p] + RO[o]
        e = tt_get(rkey)
        if e is not None and e[3] in order:
            order.remove(e[3])
            order.insert(0, e[3])
        best_move = order[0]
        try:
            D = 1
            while D <= 120:
                maxply = D + 8
                alpha = -INF
                cur_val = -INF
                cur_best = order[0]
                for d in order:
                    c = p
                    nx = p + d
                    h2 = h
                    while True:
                        v = dur[c] - 1
                        dur[c] = v
                        M[v + 1] ^= BIT[c]
                        h2 -= R[c]
                        c = nx
                        nx += d
                        if not dur[nx] or nx == o:
                            break
                    if alpha > MT:
                        cal = alpha + 1
                    elif alpha < -MT:
                        cal = alpha - 1
                    else:
                        cal = alpha
                    val = -search(o, c, h2, D - 1, -INF - 1, -cal, 1)
                    while c != p:
                        c -= d
                        v = dur[c] + 1
                        dur[c] = v
                        M[v] ^= BIT[c]
                    if val > MT:
                        val -= 1
                    elif val < -MT:
                        val += 1
                    if val > cur_val:
                        cur_val = val
                        cur_best = d
                        best_move = d
                    if val > alpha:
                        alpha = val
                order.remove(cur_best)
                order.insert(0, cur_best)
                tt[rkey] = (D, 0, cur_val, cur_best)
                if cur_val > MT or cur_val < -MT:
                    break
                if perf() - t0 > budget * 0.5:
                    break
                D += 1
        except Timeout:
            pass
        return best_move

    # ------------------------------------------------------------ solo phase
    def think_solo(self, legal, ms_left, t0):
        me = self.me
        p = self.pos[me]
        o = self.pos[1 - me]
        dur = self.dur
        size = self.size
        R = self.R
        RM = self.RM
        DIRS = self.DIRS
        ice = self.ice_mask()
        if self.solo_cells is None:
            reg = self.flood(p, ice)
            self.solo_cells = [i for i in range(size) if (reg >> i) & 1]
        cells = self.solo_cells
        oreg = self.flood(o, ice)
        oppsum = 0
        for i in range(size):
            if (oreg >> i) & 1:
                oppsum += dur[i]
        line = self.line
        if line and not self.check_line(p, line):
            line = []
            self.solved = False
        if not line:
            self.solved = False
        if line and (self.solved or len(line) >= oppsum):
            self.line = line
            return line[0]
        mysum = 0
        h = 0
        for i in cells:
            v = dur[i]
            if v:
                mysum += v
                h += v * R[i]
        remaining = len(line) if line else max(4, mysum // 3)
        if ms_left < 600:
            budget = max(0.005, ms_left / 60000.0)
        else:
            budget = min(2.5, (ms_left - 450) / 1000.0 / (remaining + 2))
        perf = time.perf_counter
        deadline = t0 + budget
        memo = self.memo
        if len(memo) > 1500000:
            memo.clear()
        memo_get = memo.get
        best_line = line[:]
        best_len = len(line)
        rnd = self.rng.random

        def rollout(greedy):
            d2 = dur[:]
            c = p
            ln = []
            while True:
                mv = []
                for d in DIRS:
                    n = c + d
                    if d2[n]:
                        L = 1
                        n += d
                        while d2[n]:
                            L += 1
                            n += d
                        mv.append((L, d))
                if not mv:
                    break
                if len(mv) == 1:
                    L, d = mv[0]
                elif greedy:
                    L, d = min(mv)
                elif rnd() < 0.8:
                    mL = min(mv)[0]
                    cands = [m for m in mv if m[0] == mL]
                    L, d = cands[int(rnd() * len(cands))]
                else:
                    L, d = mv[int(rnd() * len(mv))]
                for _ in range(L):
                    d2[c] -= 1
                    c += d
                ln.append(d)
            return ln

        rdead = t0 + budget * (0.15 if line else 0.4)
        cnt = 0
        while cnt < 400:
            ln = rollout(cnt == 0)
            cnt += 1
            if len(ln) > best_len:
                best_len = len(ln)
                best_line = ln
            if perf() > rdead:
                break

        nodes = 0
        path = []

        def dfs(p, h, depth):
            nonlocal nodes, best_len, best_line
            key = h + RM[p]
            v = memo_get(key)
            if v is not None and depth + v <= best_len:
                return v
            nodes += 1
            if not (nodes & 255):
                if perf() > deadline:
                    raise Timeout
            mv = []
            for d in DIRS:
                n = p + d
                if dur[n]:
                    L = 1
                    n += d
                    while dur[n]:
                        L += 1
                        n += d
                    mv.append((L, d))
            if not mv:
                if depth > best_len:
                    best_len = depth
                    best_line = path[:]
                memo[key] = 0
                return 0
            if len(mv) > 1:
                mv.sort()
            best = 0
            for L, d in mv:
                c = p
                h2 = h
                for _ in range(L):
                    dur[c] -= 1
                    h2 -= R[c]
                    c += d
                path.append(d)
                r = 1 + dfs(c, h2, depth + 1)
                path.pop()
                for _ in range(L):
                    c -= d
                    dur[c] += 1
                if r > best:
                    best = r
            memo[key] = best
            return best

        try:
            if perf() < deadline:
                dfs(p, h, 0)
                self.solved = True
        except Timeout:
            pass
        self.line = best_line
        if best_line:
            return best_line[0]
        return legal[0]


def run(name):
    sock = None
    start = time.time()
    while sock is None:
        try:
            sock = socket.create_connection(('localhost', 7474))
        except OSError:
            sock = None
            if time.time() - start > 9.0:
                return
            time.sleep(0.1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    sock.sendall((name + '\n').encode('ascii'))
    f = sock.makefile('rb')
    game = None
    while True:
        try:
            line = f.readline()
        except OSError:
            break
        if not line:
            break
        s = line.decode('ascii', 'replace').strip()
        if not s:
            continue
        parts = s.split()
        cmd = parts[0]
        if cmd == 'GAME':
            try:
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
            except (IndexError, ValueError):
                continue
            rows = []
            ok = True
            while len(rows) < H:
                l = f.readline()
                if not l:
                    ok = False
                    break
                ls = l.decode('ascii', 'replace').strip()
                if ls.startswith('ROW'):
                    rp = ls.split(' ', 1)
                    rows.append(rp[1].strip() if len(rp) > 1 else '')
            if not ok:
                break
            game = None
            try:
                gc.collect()
            except Exception:
                pass
            try:
                game = Game(W, H, side, rows)
            except Exception:
                game = None
        elif cmd == 'TURN':
            t0 = time.perf_counter()
            if game is None:
                try:
                    sock.sendall(b'MOVE N\n')
                except OSError:
                    break
                continue
            om = parts[1] if len(parts) > 1 else '-'
            try:
                ms = int(parts[2]) if len(parts) > 2 else 1000
            except ValueError:
                ms = 1000
            name_out = 'N'
            try:
                if om in game.DOF:
                    game.apply_move(1 - game.me, game.DOF[om])
                try:
                    d = game.choose(ms, t0)
                except Exception:
                    lg = game.legal(game.me)
                    d = lg[0] if lg else game.DIRS[0]
                game.apply_move(game.me, d)
                game.after_move(d)
                name_out = game.DNAME.get(d, 'N')
            except Exception:
                name_out = 'N'
            try:
                sock.sendall(('MOVE %s\n' % name_out).encode('ascii'))
            except OSError:
                break
        elif cmd == 'RESULT':
            pass
        elif cmd == 'TOURNAMENT_END':
            break
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    bot_name = os.environ.get('BOTNAME', '')
    if not bot_name:
        sys.exit(1)
    try:
        gc.disable()
    except Exception:
        pass
    sys.setrecursionlimit(100000)
    try:
        threading.stack_size(128 * 1024 * 1024)
    except (ValueError, RuntimeError):
        pass
    th = threading.Thread(target=run, args=(bot_name,))
    th.start()
    th.join()
