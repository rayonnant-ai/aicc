# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude Opus 4.5 (GiftGrab client)
import os
import sys
import socket
import time
import random

ALLOWED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
INF = 1 << 20


class Board:
    __slots__ = ('W', 'H', 'N', 'wall', 'nbr', 'steps', 'mirror', 'cache',
                 'sched', 'hits', 'miss', 'games')

    def __init__(self, W, H, rows):
        self.W = W
        self.H = H
        N = W * H
        self.N = N
        wall = bytearray(N)
        for y in range(H):
            row = rows[y]
            base = y * W
            for x in range(W):
                if row[x] == '#':
                    wall[base + x] = 1
        self.wall = wall
        nbr = [()] * N
        steps = [()] * N
        mirror = [0] * N
        for y in range(H):
            for x in range(W):
                i = y * W + x
                mirror[i] = (H - 1 - y) * W + (W - 1 - x)
                if wall[i]:
                    continue
                ns = []
                ss = []
                if y > 0 and not wall[i - W]:
                    ns.append(i - W); ss.append((i - W, 'N'))
                if x + 1 < W and not wall[i + 1]:
                    ns.append(i + 1); ss.append((i + 1, 'E'))
                if y + 1 < H and not wall[i + W]:
                    ns.append(i + W); ss.append((i + W, 'S'))
                if x > 0 and not wall[i - 1]:
                    ns.append(i - 1); ss.append((i - 1, 'W'))
                nbr[i] = ns
                steps[i] = ss
        self.nbr = nbr
        self.steps = steps
        self.mirror = mirror
        self.cache = {}
        self.sched = {}
        self.hits = 0
        self.miss = 0
        self.games = 0

    def bfs(self, src):
        c = self.cache
        d = c.get(src)
        if d is not None:
            return d
        nbr = self.nbr
        d = [INF] * self.N
        d[src] = 0
        q = [src]
        for u in q:
            du = d[u] + 1
            for v in nbr[u]:
                if d[v] > du:
                    d[v] = du
                    q.append(v)
        c[src] = d
        return d


class Bot:
    def __init__(self, sock):
        self.sock = sock
        self.rf = sock.makefile('rb')
        self.boards = {}
        self.B = None
        self.g = 0
        self.prev_gifts = {}
        self.pending = {}
        self.last_target = -1
        self.rnd = random.Random(12345)

    # ---------------- main loop ----------------
    def run(self):
        rf = self.rf
        while True:
            line = rf.readline()
            if not line:
                break
            parts = line.split()
            if not parts:
                continue
            c = parts[0]
            if c == b'GAME':
                try:
                    g = int(parts[1]); W = int(parts[2]); H = int(parts[3])
                    rows = []
                    for _ in range(H):
                        rp = rf.readline().split()
                        rows.append(rp[2].decode('ascii'))
                    key = (W, H, tuple(rows))
                    B = self.boards.get(key)
                    if B is None:
                        B = Board(W, H, rows)
                        self.boards[key] = B
                    self.B = B
                    self.g = g
                    self.prev_gifts = {}
                    self.pending = {}
                    self.last_target = -1
                except Exception:
                    pass
            elif c == b'TURN':
                self.turn(parts)
            elif c == b'RESULT':
                if self.B is not None:
                    self.B.games += 1
                self.last_target = -1
            elif c == b'TOURNAMENT_END':
                break
        try:
            self.sock.close()
        except Exception:
            pass

    def turn(self, parts):
        t0 = time.perf_counter()
        mv = 'STAY'
        t = 1
        try:
            B = self.B
            W = B.W
            t = int(parts[1]); x = int(parts[2]); y = int(parts[3])
            ox = int(parts[4]); oy = int(parts[5])
            sc = int(parts[6]); osc = int(parts[7]); n = int(parts[8])
            gifts = {}
            j = 9
            for _ in range(n):
                gx = int(parts[j]); gy = int(parts[j + 1]); gv = int(parts[j + 2])
                j += 3
                gifts[gy * W + gx] = gv
            p = y * W + x
            o = oy * W + ox
            newg = {}
            for i, v in gifts.items():
                if i not in self.prev_gifts:
                    newg[i] = v
            if t > 1:
                sm = B.sched.get(t)
                if sm is None:
                    sm = {}
                    B.sched[t] = sm
                sm.update(newg)
                if self.pending:
                    for i in self.pending:
                        if i in newg:
                            B.hits += 1
                        else:
                            B.miss += 1
            self.prev_gifts = gifts
            try:
                mv = self.decide(t, p, o, gifts, sc, osc, t0)
            except Exception:
                mv = 'STAY'
            if mv not in ('N', 'E', 'S', 'W', 'STAY'):
                mv = 'STAY'
            nxt = B.sched.get(t + 1)
            pend = {}
            if nxt and B.games >= 1:
                mir = B.mirror
                for i, v in nxt.items():
                    mi = mir[i]
                    if i in gifts or mi in gifts:
                        continue
                    if i == p or mi == p or i == o or mi == o:
                        continue
                    pend[i] = v
            self.pending = pend
        except Exception:
            pass
        try:
            self.sock.sendall(b'MOVE ' + str(self.g).encode() + b' ' +
                              str(t).encode() + b' ' + mv.encode() + b'\n')
        except Exception:
            pass

    # ---------------- opponent / self greedy model ----------------
    def sim(self, start, other_dm, gifts, horizon, want_first):
        B = self.B
        bfs = B.bfs
        rem = dict(gifts)
        pos = start
        tt = 0
        eta = {}
        tot = 0.0
        first = -1
        while rem and tt < horizon:
            dmap = bfs(pos)
            bi = -1; bs = 0.0; bd = 0; bp = 0.0
            for i, v in rem.items():
                d = dmap[i]
                if d >= INF or d == 0:
                    continue
                arr = tt + d
                if arr > horizon:
                    continue
                od = other_dm[i]
                if arr < od:
                    pw = 0.95
                elif arr == od:
                    pw = 0.45
                else:
                    pw = 0.10
                s = v * pw / (d + 1.0)
                if s > bs:
                    bs = s; bi = i; bd = d; bp = pw
            if bi < 0:
                break
            if want_first and tt == 0:
                dm2 = bfs(bi)
                for n in B.nbr[pos]:
                    if dm2[n] == bd - 1:
                        first = n
                        break
            tt += bd
            eta[bi] = tt
            tot += rem[bi] * bp
            del rem[bi]
            pos = bi
        return eta, tot, first

    # ---------------- planning ----------------
    def decide(self, t, p, o, gifts, score, oscore, t0):
        B = self.B
        W = B.W; H = B.H
        left = 151 - t
        if left <= 0:
            return 'STAY'
        horizon = 20 if left > 20 else left
        bfs = B.bfs
        dm = bfs(p)
        do = bfs(o)
        mirror = B.mirror

        cands = []
        for i, v in gifts.items():
            if dm[i] < INF:
                cands.append((i, v, 0, 1.0))
        spawn_rel = {}
        if B.games >= 1:
            conf = (B.hits + 4.0) / (B.hits + B.miss + 5.0)
            if conf > 0.95:
                conf = 0.95
            if conf < 0.25:
                conf = 0.25
            if conf > 0.35:
                sched = B.sched
                for T in range(t + 1, t + horizon + 1):
                    ev = sched.get(T)
                    if not ev:
                        continue
                    rel = T - t
                    for i, v in ev.items():
                        if i in gifts:
                            continue
                        mi = mirror[i]
                        if mi in gifts:
                            continue
                        if i == o or mi == o:
                            continue
                        if mi == p and rel <= 1:
                            continue
                        if dm[i] >= INF:
                            continue
                        old = spawn_rel.get(i)
                        if old is None or rel < old:
                            spawn_rel[i] = rel
                        cands.append((i, v, rel, conf))

        if not cands:
            return self.idle_step(p, o, gifts, -1, spawn_rel)

        if len(cands) > 26:
            cands.sort(key=lambda c: c[1] * c[3] /
                       (max(dm[c[0]], c[2] + 1, 1) + 1.0), reverse=True)
            cands = cands[:26]

        opp_eta, _ot, opp_next = self.sim(o, dm, gifts, min(horizon, 16), True)
        _oe2, our_tot, _f = self.sim(p, do, gifts, horizon, False)

        endgame = left <= horizon
        if endgame:
            r = 0.0
            lam = 1.0
        else:
            r = our_tot / float(horizon)
            if r < 0.12:
                r = 0.12
            if r > 2.5:
                r = 2.5
            lam = 0.99
        beta = 0.2
        if left <= 25 and score <= oscore:
            beta = 0.55
        tie_pw = 0.45
        if left <= 20 and score > oscore + 5:
            tie_pw = 0.30

        info = []
        for (i, v, rel, cf) in cands:
            dd = do[i]
            if rel == 0:
                oe = opp_eta.get(i, -1)
                if oe < 0:
                    oe = dd + 5 if dd < INF else INF
            else:
                oe = max(rel + 2, dd if dd < INF else INF)
            info.append((i, v, rel, cf, oe))

        pows = [lam ** k for k in range(horizon + 3)]
        nc = len(info)
        nodes = [(0.0, 0, p, 0, ())]
        best = 0.0
        bestpath = ()
        deadline = t0 + 0.085
        lastt = self.last_target
        rnd = self.rnd

        for depth in range(5):
            new = []
            ap = new.append
            for (val, tt, pos, mask, path) in nodes:
                dmap = bfs(pos)
                for k in range(nc):
                    if (mask >> k) & 1:
                        continue
                    i, v, rel, cf, oe = info[k]
                    d = dmap[i]
                    if d >= INF:
                        continue
                    if rel:
                        if d == 0:
                            if tt >= rel:
                                continue
                            arr = rel + 1
                        else:
                            arr = tt + d
                            if arr < rel + 1:
                                arr = rel + 1
                    else:
                        if d == 0:
                            continue
                        arr = tt + d
                    if arr > horizon:
                        continue
                    if arr < oe:
                        pw = 0.95
                    elif arr == oe:
                        pw = tie_pw
                    else:
                        pw = 0.08
                    g = v * cf * pw * pows[arr]
                    if arr < oe and i in opp_eta:
                        g += beta * v * pows[arr]
                    if depth == 0 and i == lastt:
                        g += 0.6
                    ap((val + g, arr, i, mask | (1 << k), path + (k,)))
            if not new:
                break
            new.sort(key=lambda z: z[0] - r * z[1], reverse=True)
            nodes = new[:12]
            top = nodes[0]
            s = top[0] - r * top[1]
            if s > best:
                best = s
                bestpath = top[4]
            if time.perf_counter() > deadline:
                break

        order = list(bestpath)
        seen = set(order)
        rest = sorted(range(nc), key=lambda k: info[k][1] * info[k][3] /
                      (max(dm[info[k][0]], info[k][2] + 1, 1) + 1.0), reverse=True)
        for k in rest:
            if k not in seen:
                order.append(k)
        second = info[bestpath[1]][0] if len(bestpath) > 1 else -1

        for k in order:
            i, v, rel, cf, oe = info[k]
            mv = self.step(p, o, i, rel, gifts, opp_next, second, spawn_rel)
            if mv is not None:
                self.last_target = i
                return mv
        self.last_target = -1
        return self.idle_step(p, o, gifts, opp_next, spawn_rel)

    # ---------------- movement ----------------
    def step(self, p, o, target, rel, gifts, opp_next, second, spawn_rel):
        B = self.B
        if target == p:
            if rel <= 1:
                opts = [(n, d) for (n, d) in B.steps[p]
                        if n != o and (n != opp_next or n in gifts)]
                if not opts:
                    opts = [(n, d) for (n, d) in B.steps[p] if n != o]
                if not opts:
                    return None
                opts.sort(key=lambda nd: (-gifts.get(nd[0], 0),
                                          spawn_rel.get(nd[0], 99)))
                return opts[0][1]
            return 'STAY'
        dmap = B.bfs(target)
        d = dmap[p]
        if d >= INF or d == 0:
            return None
        if rel and d == 1:
            if spawn_rel.get(p, 99) <= 1:
                return self.sidestep(p, o, gifts, opp_next, spawn_rel, dmap)
            return 'STAY'
        opts = [(n, dr) for (n, dr) in B.steps[p] if dmap[n] == d - 1]
        if not opts:
            return None
        safe = [(n, dr) for (n, dr) in opts
                if n != o and (n != opp_next or n in gifts)]
        if not safe:
            return None
        if len(safe) == 1:
            return safe[0][1]
        d2 = B.bfs(second) if second >= 0 else None
        jit = self.rnd.random

        def key(nd):
            n = nd[0]
            s = -float(gifts.get(n, 0))
            if d2 is not None:
                s += 0.25 * d2[n]
            sr = spawn_rel.get(n, 99)
            if sr <= 2:
                s += 1.5
            return s + jit() * 0.05

        safe.sort(key=key)
        return safe[0][1]

    def sidestep(self, p, o, gifts, opp_next, spawn_rel, dmap):
        B = self.B
        opts = [(n, dr) for (n, dr) in B.steps[p]
                if n != o and (n != opp_next or n in gifts) and dmap[n] != 0]
        if not opts:
            return 'STAY'
        opts.sort(key=lambda nd: (0 if dmap[nd[0]] == 1 else 1,
                                  -gifts.get(nd[0], 0),
                                  spawn_rel.get(nd[0], 99)))
        return opts[0][1]

    def idle_step(self, p, o, gifts, opp_next, spawn_rel):
        B = self.B
        W = B.W
        opts = [(n, d) for (n, d) in B.steps[p]
                if n != o and (n != opp_next or n in gifts)]
        if not opts:
            return 'STAY'
        if spawn_rel.get(p, 99) <= 1:
            opts.sort(key=lambda nd: (-gifts.get(nd[0], 0),
                                      spawn_rel.get(nd[0], 99)))
            return opts[0][1]
        cx = (B.W - 1) * 0.5
        cy = (B.H - 1) * 0.5
        px = p % W; py = p // W
        cur = abs(px - cx) + abs(py - cy)

        def key(nd):
            n = nd[0]
            x = n % W; y = n // W
            s = abs(x - cx) + abs(y - cy)
            if spawn_rel.get(n, 99) <= 2:
                s += 3.0
            s -= gifts.get(n, 0) * 0.5
            return s

        opts.sort(key=key)
        n = opts[0][0]
        x = n % W; y = n // W
        if abs(x - cx) + abs(y - cy) < cur:
            return opts[0][1]
        return 'STAY'


def main():
    name = os.environ.get('BOTNAME', '')
    if not name or len(name) > 32:
        sys.exit(1)
    for ch in name:
        if ch not in ALLOWED:
            sys.exit(1)
    try:
        s = socket.create_connection(('localhost', 7474), timeout=8)
    except Exception:
        sys.exit(1)
    try:
        s.settimeout(None)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    try:
        s.sendall(name.encode('ascii') + b'\n')
    except Exception:
        sys.exit(1)
    bot = Bot(s)
    try:
        bot.run()
    except Exception:
        pass
    try:
        s.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
