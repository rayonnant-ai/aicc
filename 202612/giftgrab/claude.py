# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import time
import random
import select
import gc
from collections import deque

INF = 700
HZ = 50          # simulation horizon (turns)
PH = 25          # how far ahead learned spawns are used as targets
GAMMA = 0.98
WO = 0.8         # weight of opponent gains in evaluation
GAM = [GAMMA ** k for k in range(260)]
MODELS = [(1.0, False), (2.0, False), (8.0, False), (1.0, True), (2.0, True), (8.0, True)]
NM = len(MODELS)
INVT = {}
for _p in (1.0, 2.0, 8.0):
    INVT[_p] = [1000.0] + [1.0 / (float(_d) ** _p) for _d in range(1, INF + 1)]


class TimeUp(Exception):
    pass


class Conn:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b''
        self.lines = deque()
        self.eof = False

    def _feed(self, data):
        self.buf += data
        if b'\n' in self.buf:
            parts = self.buf.split(b'\n')
            self.buf = parts.pop()
            for p in parts:
                self.lines.append(p.decode('ascii', 'replace').rstrip('\r'))

    def readline(self):
        while not self.lines:
            if self.eof:
                return None
            try:
                data = self.sock.recv(65536)
            except InterruptedError:
                continue
            except OSError:
                data = b''
            if not data:
                self.eof = True
                return None
            self._feed(data)
        return self.lines.popleft()

    def poll(self):
        while not self.eof:
            try:
                r, _, _ = select.select([self.sock], [], [], 0)
            except (OSError, ValueError):
                break
            if not r:
                break
            try:
                data = self.sock.recv(65536)
            except InterruptedError:
                continue
            except OSError:
                data = b''
            if not data:
                self.eof = True
                break
            self._feed(data)


class Board:
    def __init__(self, W, H, rows):
        self.W = W
        self.H = H
        N = W * H
        self.N = N
        floor = [False] * N
        for y in range(H):
            r = rows[y] if y < len(rows) else ''
            for x in range(W):
                if x < len(r) and r[x] != '#':
                    floor[y * W + x] = True
        nb = [()] * N
        for c in range(N):
            if not floor[c]:
                continue
            x = c % W
            y = c // W
            l = []
            if y > 0 and floor[c - W]:
                l.append(c - W)
            if x < W - 1 and floor[c + 1]:
                l.append(c + 1)
            if y < H - 1 and floor[c + W]:
                l.append(c + W)
            if x > 0 and floor[c - 1]:
                l.append(c - 1)
            nb[c] = tuple(l)
        self.nb = nb
        self.floor = floor
        self.cache = {}
        self.sched = {}
        self.todo = [c for c in range(N) if floor[c]]
        self.frozen = False
        cx = (W - 1) / 2.0
        cy = (H - 1) / 2.0
        best = 0
        bd = 1e18
        for c in range(N):
            if floor[c]:
                dx = (c % W) - cx
                dy = (c // W) - cy
                d = dx * dx + dy * dy
                if d < bd:
                    bd = d
                    best = c
        self.center = best

    def bfs_from(self, src, blocked=()):
        N = self.N
        nb = self.nb
        dist = [INF] * N
        step = [-1] * N
        for b in blocked:
            dist[b] = -1
        dist[src] = 0
        step[src] = src
        q = [src]
        for c in q:
            d = dist[c] + 1
            for n in nb[c]:
                if dist[n] > d:
                    dist[n] = d
                    step[n] = c
                    q.append(n)
        for b in blocked:
            if dist[b] < 0:
                dist[b] = INF
        return dist, step

    def bfs(self, c):
        r = self.cache.get(c)
        if r is None:
            r = self.bfs_from(c)
            self.cache[c] = r
        return r


class Bot:
    def __init__(self, conn):
        self.conn = conn
        self.boards = {}
        self.board = None
        self.g = 0
        self.matchup = -1
        self.msc = [1.0, 0.6, 0.6, 0.8, 0.5, 0.5]
        self.stub = 0
        self.oyield = 0
        self.t0 = 0.0
        self.reset_game()

    def reset_game(self):
        self.prev_t = -5
        self.prev_me = -1
        self.prev_op = -1
        self.prev_gifts = {}
        self.last_q = None
        self.stall_cell = None
        self.stall_cnt = 0
        self.patience = 3
        self.avoid_until = -1
        self.opp_still = 0
        self.ban = {}
        self.last_target = -1
        self.pred = [-1] * NM
        self.jitter = None
        self.future = []
        self.fptr = 0

    def stubborn(self):
        return self.stub - 2 * self.oyield >= 2

    # ------------------------------------------------------------------
    def run(self):
        conn = self.conn
        while True:
            if not conn.lines:
                try:
                    self.idle()
                except Exception:
                    pass
            line = conn.readline()
            if line is None:
                break
            if line.startswith('TURN'):
                self.t0 = time.perf_counter()
                conn.poll()
                stale = False
                for l in conn.lines:
                    if l.startswith('TURN') or l.startswith('RESULT') or l.startswith('GAME'):
                        stale = True
                        break
                try:
                    self.on_turn(line.split(), stale)
                except Exception:
                    pass
            elif line.startswith('GAME'):
                try:
                    ok = self.on_game(line.split())
                except Exception:
                    ok = True
                if not ok:
                    break
            elif line.startswith('RESULT'):
                try:
                    gc.collect()
                except Exception:
                    pass
            elif line.startswith('TOURNAMENT_END'):
                break

    def idle(self):
        conn = self.conn
        gc.collect(1)
        blist = []
        if self.board is not None:
            blist.append(self.board)
        for b in self.boards.values():
            if b is not self.board:
                blist.append(b)
        sock = conn.sock
        for B in blist:
            todo = B.todo
            cache = B.cache
            while todo:
                if conn.lines or conn.eof:
                    return
                r, _, _ = select.select([sock], [], [], 0)
                if r:
                    return
                c = todo.pop()
                if c not in cache:
                    B.bfs(c)
            if not B.frozen:
                B.frozen = True
                gc.collect()
                try:
                    gc.freeze()
                except Exception:
                    pass

    def on_game(self, parts):
        conn = self.conn
        g = int(parts[1])
        W = int(parts[2])
        H = int(parts[3])
        rows = [''] * H
        for i in range(H):
            l = conn.readline()
            if l is None:
                return False
            p = l.split()
            if len(p) >= 3 and p[0] == 'ROW':
                try:
                    idx = int(p[1])
                except ValueError:
                    idx = i
                if 0 <= idx < H:
                    rows[idx] = p[2]
        key = (W, H, tuple(rows))
        B = self.boards.get(key)
        if B is None:
            B = Board(W, H, rows)
            self.boards[key] = B
        self.board = B
        self.g = g
        self.reset_game()
        mu = (g - 1) // 6
        if mu != self.matchup:
            self.matchup = mu
            self.msc = [1.0, 0.6, 0.6, 0.8, 0.5, 0.5]
            self.stub = 0
            self.oyield = 0
        self.future = sorted((ta, c, v) for (ta, c), v in B.sched.items())
        self.fptr = 0
        return True

    # ------------------------------------------------------------------
    def observe(self, t, me, op, cur):
        B = self.board
        self.jitter = None
        if self.prev_t == t - 1:
            pg = self.prev_gifts
            sched = B.sched
            if t >= 2:
                for c, v in cur.items():
                    if c not in pg:
                        sched[(t, c)] = v
            pop = self.prev_op
            if op != pop:
                self.opp_still = 0
                msc = self.msc
                pred = self.pred
                for m in range(NM):
                    pc = pred[m]
                    if pc >= 0:
                        d = B.bfs(pc)[0]
                        msc[m] = msc[m] * 0.93 + (1.0 if d[op] < d[pop] else 0.0)
            else:
                self.opp_still += 1
            q = self.last_q
            if q is not None:
                if me == self.prev_me:
                    if q == pop:
                        self.avoid_until = t + 5
                    elif q in cur:
                        if self.stall_cell == q:
                            self.stall_cnt += 1
                        else:
                            self.stall_cell = q
                            self.stall_cnt = 1
                            self.patience = 1 if self.stubborn() else random.randint(2, 4)
                    else:
                        if random.random() < 0.5:
                            self.jitter = q
                else:
                    if self.stall_cell is not None and self.stall_cell == me:
                        self.oyield += 1
                    self.stall_cell = None
            else:
                self.stall_cell = None
        else:
            self.stall_cell = None
            self.opp_still = 0
        self.prev_t = t
        self.prev_me = me
        self.prev_op = op
        self.prev_gifts = cur
        self.last_q = None

    def on_turn(self, parts, stale):
        B = self.board
        if B is None:
            return
        t = int(parts[1])
        x = int(parts[2])
        y = int(parts[3])
        ox = int(parts[4])
        oy = int(parts[5])
        ms = int(parts[6])
        os_ = int(parts[7])
        n = int(parts[8])
        W = B.W
        me = y * W + x
        op = oy * W + ox
        cur = {}
        k = 9
        for _ in range(n):
            cur[int(parts[k + 1]) * W + int(parts[k])] = int(parts[k + 2])
            k += 3
        try:
            self.observe(t, me, op, cur)
        except Exception:
            self.prev_t = t
            self.prev_me = me
            self.prev_op = op
            self.prev_gifts = cur
            self.last_q = None
        if stale:
            self.pred = [-1] * NM
            return
        q = me
        try:
            q = self.plan(t, me, op, ms, os_, cur)
        except Exception:
            try:
                q = self.simple(me, op, cur)
            except Exception:
                q = me
        if q != me and q not in B.nb[me]:
            q = me
        df = q - me
        if df == 0:
            d = 'STAY'
        elif df == -W:
            d = 'N'
        elif df == W:
            d = 'S'
        elif df == 1:
            d = 'E'
        else:
            d = 'W'
        self.last_q = q if q != me else None
        try:
            self.conn.sock.sendall(('MOVE %d %d %s\n' % (self.g, t, d)).encode('ascii'))
        except OSError:
            self.conn.eof = True

    # ------------------------------------------------------------------
    def simple(self, me, op, cur):
        B = self.board
        best = -1
        bs = 0.0
        for c, v in cur.items():
            d = B.bfs(c)[0][me]
            if 0 < d < INF:
                s = v / float(d)
                if s > bs:
                    bs = s
                    best = c
        if best < 0:
            return me
        q = B.bfs(best)[1][me]
        if q < 0 or q == op:
            return me
        return q

    def idle_step(self, t, me, op):
        B = self.board
        nb = B.nb
        fut = self.future
        k = self.fptr
        nf = len(fut)
        while k < nf and fut[k][0] <= t:
            k += 1
        tgt = -1
        ta = 0
        if k < nf:
            ta = fut[k][0]
            bd = INF
            j = k
            while j < nf and fut[j][0] == ta:
                c = fut[j][1]
                d = B.bfs(c)[0][me]
                if d < bd:
                    bd = d
                    tgt = c
                j += 1
        q = me
        if tgt >= 0:
            d, s = B.bfs(tgt)
            dm = d[me]
            if dm >= 2:
                q = s[me]
            elif dm == 0 and ta - t <= 3:
                for n in nb[me]:
                    if n != op:
                        q = n
                        break
        else:
            d, s = B.bfs(B.center)
            if 1 < d[me] < INF:
                q = s[me]
        if q == op or q < 0:
            q = me
        return q

    # ------------------------------------------------------------------
    def plan(self, t, me, op, ms, os_, cur):
        B = self.board
        N = B.N
        nb = B.nb
        bfs = B.bfs
        Nm1 = N - 1

        # predictions of each opponent model (for model selection next turn)
        pd = [(c, v, bfs(c)[0]) for c, v in cur.items()]
        pred = []
        for (p, aw) in MODELS:
            inv = INVT[p]
            best = -1
            bs = 0.0
            if aw:
                for c, v, d in pd:
                    do = d[op]
                    if do >= INF or d[me] < do:
                        continue
                    s = v * inv[do]
                    if s > bs:
                        bs = s
                        best = c
            if best < 0:
                for c, v, d in pd:
                    do = d[op]
                    if do >= INF:
                        continue
                    s = v * inv[do]
                    if s > bs:
                        bs = s
                        best = c
            pred.append(best)
        self.pred = pred

        # standoff handling
        fallback_hold = -1
        sc = self.stall_cell
        if sc is not None:
            if sc in cur and bfs(sc)[0][me] == 1:
                vs = cur[sc]
                keep = False
                if self.stall_cnt < self.patience:
                    keep = True
                elif ms > os_:
                    keep = True
                    for c, v, d in pd:
                        if c != sc and v > vs and d[me] < d[op]:
                            keep = False
                            break
                if keep:
                    self.last_target = sc
                    return sc
                self.ban[sc] = t + 10
                if ms <= os_:
                    self.stub += 1
                self.stall_cell = None
                fallback_hold = sc
            else:
                self.stall_cell = None

        # gift arrays
        gcl = []
        gv = []
        st0 = []
        ga = []
        for c, v in cur.items():
            gcl.append(c)
            gv.append(v)
            st0.append(1)
            ga.append(0)
        spawns = []
        fut = self.future
        k = self.fptr
        nf = len(fut)
        while k < nf and fut[k][0] <= t:
            k += 1
        self.fptr = k
        lim = t + PH
        seen = set(cur)
        while k < nf:
            ta, c, v = fut[k]
            k += 1
            if ta > lim:
                break
            if c in seen or (Nm1 - c) in cur:
                continue
            seen.add(c)
            spawns.append((ta, len(gcl)))
            gcl.append(c)
            gv.append(v)
            st0.append(2)
            ga.append(ta)
        G = len(gcl)
        if G == 0:
            if fallback_hold >= 0:
                return fallback_hold
            return self.idle_step(t, me, op)
        rng = range(G)
        D = []
        S = []
        for c in gcl:
            d, s = bfs(c)
            D.append(d)
            S.append(s)
        cellgift = [-1] * N
        for i in rng:
            cellgift[gcl[i]] = i
        banned = [False] * G
        banmap = self.ban
        for i in rng:
            if banmap.get(gcl[i], 0) > t:
                banned[i] = True

        blk = []
        if t < self.avoid_until or self.opp_still >= 2:
            blk.append(op)
        jt = self.jitter
        if jt is not None and jt != op and jt != me:
            blk.append(jt)
        bd = None
        bs_ = None
        if blk:
            bd, bs_ = B.bfs_from(me, blk)
            for i in rng:
                if bd[gcl[i]] >= INF:
                    banned[i] = True

        nsp = len(spawns)
        spt = [a for a, i in spawns]
        spi = [i for a, i in spawns]
        tend = min(150, t + HZ - 1)
        gam = GAM
        msc = self.msc
        mi = 0
        for m in range(1, NM):
            if msc[m] > msc[mi]:
                mi = m
        pw, aware = MODELS[mi]
        inv = INVT[pw]
        tie_opp = self.stubborn()
        deadline = self.t0 + 0.045
        perf = time.perf_counter

        def pick_opp(opp, mp, pres):
            best = -1
            bs = 0.0
            if aware:
                for i in rng:
                    if pres[i] == 1:
                        d = D[i][opp]
                        if d >= INF or D[i][mp] < d:
                            continue
                        s = gv[i] * inv[d]
                        if s > bs:
                            bs = s
                            best = i
                if best >= 0:
                    return best
            for i in rng:
                if pres[i] == 1:
                    d = D[i][opp]
                    if d >= INF:
                        continue
                    s = gv[i] * inv[d]
                    if s > bs:
                        bs = s
                        best = i
            return best

        def pick_me(mp, opp, pres, tau, otg):
            best = -1
            bs = 0.0
            rem = 151 - tau
            for i in rng:
                p = pres[i]
                if p == 0 or banned[i]:
                    continue
                d = D[i][mp]
                if p == 2:
                    if d == 0:
                        d = 2
                    w = ga[i] - tau + 1
                    if w > d:
                        d = w
                if d > rem:
                    continue
                if i == otg and D[i][opp] < d:
                    continue
                s = gv[i] / (d + 0.3)
                if s > bs:
                    bs = s
                    best = i
            return best

        def cands(st, K):
            tau = st[0]
            mp = st[1]
            opp = st[2]
            pres = st[3]
            otg = st[8]
            rem = 151 - tau
            lst = []
            for i in rng:
                p = pres[i]
                if p == 0 or banned[i]:
                    continue
                d = D[i][mp]
                if p == 2:
                    if d == 0:
                        d = 2
                    w = ga[i] - tau + 1
                    if w > d:
                        d = w
                if d > rem:
                    continue
                if i == otg and D[i][opp] < d:
                    continue
                lst.append((gv[i] / (d + 0.3), i))
            lst.sort(reverse=True)
            return [i for s, i in lst[:K]]

        def sim(st, tg, plan):
            tau, mp, opp, pres, mD, oD, mR, oR, otg, sp = st
            pres = pres[:]
            done = False
            while tau <= tend:
                if sp < nsp and spt[sp] <= tau:
                    while sp < nsp and spt[sp] <= tau:
                        i = spi[sp]
                        sp += 1
                        if pres[i] == 2:
                            c = gcl[i]
                            mc = Nm1 - c
                            if mp == c or opp == c or mp == mc or opp == mc:
                                pres[i] = 0
                            else:
                                pres[i] = 1
                    otg = -2
                    if not plan:
                        tg = -2
                if otg == -2:
                    otg = pick_opp(opp, mp, pres)
                    if tg == -1:
                        tg = -2
                if plan:
                    if pres[tg] == 0:
                        break
                else:
                    if tg == -2 or (tg >= 0 and pres[tg] == 0):
                        tg = pick_me(mp, opp, pres, tau, otg)
                    if tg < 0 and otg < 0 and sp >= nsp:
                        tau = tend + 1
                        break
                if tg >= 0:
                    if pres[tg] == 1:
                        nm = S[tg][mp]
                    else:
                        d = D[tg][mp]
                        if d > 1:
                            nm = S[tg][mp]
                        elif d == 1:
                            nm = mp
                        else:
                            nm = nb[mp][0]
                else:
                    nm = mp
                if otg >= 0:
                    no = S[otg][opp]
                else:
                    no = opp
                if nm == no:
                    g = cellgift[nm]
                    if g >= 0 and pres[g] == 1:
                        if tie_opp:
                            nm = mp
                        else:
                            pres[g] = 0
                            if otg == g:
                                otg = -2
                            tau += 1
                            continue
                mp = nm
                opp = no
                g = cellgift[mp]
                if g >= 0 and pres[g] == 1:
                    pres[g] = 0
                    v = gv[g]
                    mD += v * gam[tau - t]
                    mR += v
                    if otg == g:
                        otg = -2
                    if plan and g == tg:
                        done = True
                g = cellgift[opp]
                if g >= 0 and pres[g] == 1:
                    pres[g] = 0
                    v = gv[g]
                    oD += v * gam[tau - t]
                    oR += v
                    otg = -2
                tau += 1
                if done:
                    break
            return (tau, mp, opp, pres, mD, oD, mR, oR, otg, sp)

        endgame = (tend >= 150)
        endb = 2.0 + 6.0 * t / 150.0

        def evalst(st):
            v = st[4] - WO * st[5]
            if endgame:
                fd = ms + st[6] - os_ - st[7]
                if fd > 0:
                    v += endb
                elif fd < 0:
                    v -= endb
            return v

        hit = [False]

        def search(st, depth, maxd):
            if perf() > deadline:
                raise TimeUp()
            if st[0] > tend:
                return evalst(st)
            if depth >= maxd:
                hit[0] = True
                return evalst(sim(st, -2, False))
            cl = cands(st, 5)
            if not cl:
                return evalst(sim(st, -2, False))
            best = -1e18
            for i in cl:
                v = search(sim(st, i, True), depth + 1, maxd)
                if v > best:
                    best = v
            return best

        root = (t, me, op, st0, 0.0, 0.0, 0, 0, -2, 0)
        rc = cands(root, 9)
        if not rc:
            if fallback_hold >= 0:
                return fallback_hold
            return self.idle_step(t, me, op)
        best_i = rc[0]
        if len(rc) > 1:
            lastT = self.last_target
            try:
                rootns = [sim(root, i, True) for i in rc]
                for maxd in range(1, 8):
                    hit[0] = False
                    bv = -1e18
                    bi = rc[0]
                    for kk in range(len(rc)):
                        v = search(rootns[kk], 1, maxd)
                        if gcl[rc[kk]] == lastT:
                            v += 0.25
                        if v > bv:
                            bv = v
                            bi = rc[kk]
                    best_i = bi
                    if not hit[0]:
                        break
            except TimeUp:
                pass

        # ---- convert chosen target into an actual step
        tc = gcl[best_i]
        self.last_target = tc
        dT = D[best_i]
        d = dT[me]
        if st0[best_i] == 2:
            if d == 0:
                q = me
                for n in nb[me]:
                    if n != op:
                        q = n
                        break
                return q
            if d == 1:
                return me
        if bd is not None:
            c = tc
            if bd[c] >= INF or c == me:
                return me
            guard = 0
            while bs_[c] != me and guard < N:
                c = bs_[c]
                guard += 1
            if c == op:
                return me
            return c
        opts = [n for n in nb[me] if dT[n] < d and n != op]
        if not opts:
            bd2, bs2 = B.bfs_from(me, (op,))
            if bd2[tc] <= d + 2 and tc != me:
                c = tc
                guard = 0
                while bs2[c] != me and guard < N:
                    c = bs2[c]
                    guard += 1
                return c
            q = S[best_i][me]
            if q < 0:
                q = me
            return q
        if len(opts) == 1:
            return opts[0]
        bq = opts[0]
        bsc = -1.0
        for n in opts:
            scv = 0.0
            for j in rng:
                if j != best_i and st0[j] == 1:
                    scv += gv[j] / (D[j][n] + 1.0)
            if scv > bsc:
                bsc = scv
                bq = n
        return bq


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except OSError:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    sock.settimeout(None)
    try:
        sock.sendall((name + '\n').encode('ascii'))
    except OSError:
        sys.exit(1)
    try:
        gc.disable()
    except Exception:
        pass
    bot = Bot(Conn(sock))
    try:
        bot.run()
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == '__main__':
    main()
