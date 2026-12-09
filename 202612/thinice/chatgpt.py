# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import time
import math
import gc


class OutOfTime(Exception):
    pass


WIN = 20000
MATE = 18000
DIRS = "NESW"
INF = 30000


class Solo:
    __slots__ = ("s", "lo", "hi", "pot", "vis", "kids", "best")

    def __init__(self, state):
        self.s = state
        a, b, c, d, p = state
        mass = a.bit_count() + b.bit_count() + c.bit_count() + d.bit_count()
        self.lo = 0
        self.hi = mass - 1
        self.pot = 0.40 * mass + 0.12 * b.bit_count()
        self.vis = 0
        self.kids = None
        self.best = -1


class Rink:
    def __init__(self, rows):
        w, h = len(rows[0]), len(rows)
        self.stride = k = w + 2
        n = (h + 2) * k
        self.bits = bits = [1 << i for i in range(n)]
        a = b = c = d = 0
        starts = {}
        for y, row in enumerate(rows, 1):
            for x, ch in enumerate(row, 1):
                if ch == "#":
                    continue
                i = y * k + x
                if ch in "AB":
                    starts[ch] = i
                    v = 4
                else:
                    v = int(ch)
                t = bits[i]
                a |= t
                if v >= 2:
                    b |= t
                if v >= 3:
                    c |= t
                if v >= 4:
                    d |= t
        self.initial = (a, b, c, d)
        self.starts = starts
        self.rays = [[] for _ in range(n)]
        self.near = [0] * n
        for p in range(n):
            if not a & bits[p]:
                continue
            for direction, step in enumerate((-k, 1, k, -1)):
                i = p + step
                if not a & bits[i]:
                    continue
                self.near[p] |= bits[i]
                ray = path = 0
                tab = {}
                while True:
                    ray |= bits[i]
                    if path:
                        tab[i + 1] = (direction, i - step, path)
                    if not a & bits[i]:
                        break
                    path |= bits[i - step]
                    i += step
                self.rays[p].append((ray, step > 0, tab))
        self.tt = {}
        self.old = {}
        self.solo = {}
        self.killers = [-1] * 900
        self.calls = 0
        self.deadline = 0.0
        self.rootpick = -1
        self.keep = None
        self.util = [int(165 * math.log(i + 16)) for i in range(12000)]

    def tick(self):
        self.calls += 1
        if self.calls & 63 == 0 and time.monotonic() >= self.deadline:
            raise OutOfTime

    def moves(self, p, blocked):
        out = []
        for ray, positive, tab in self.rays[p]:
            v = ray & blocked
            if positive:
                v &= -v
            move = tab.get(v.bit_length())
            if move is not None:
                out.append(move)
        return out

    @staticmethod
    def worn(a, b, c, d, m):
        keep = ~m
        return (a & (keep | b), b & (keep | c), c & (keep | d), d & keep)

    def comp(self, a, p):
        k = self.stride
        t = self.bits[p]
        while True:
            u = t | (((t >> 1) | (t << 1) | (t << k) | (t >> k)) & a)
            if t == u:
                return t
            t = u

    def node(self, a, b, c, d, p, region):
        s = (region, b & region, c & region, d & region, p)
        nd = self.solo.get(s)
        if nd is None:
            nd = self.solo[s] = Solo(s)
        return nd

    def expand(self, nd):
        a, b, c, d, p = nd.s
        kids = []
        for i, dest, m in self.moves(p, ~a):
            aa, bb, cc, dd = self.worn(a, b, c, d, m)
            region = aa if aa == a else self.comp(aa, dest)
            child = self.node(aa, bb, cc, dd, dest, region)
            kids.append((i, child))
        nd.kids = kids
        if not kids:
            nd.hi = nd.lo = 0

    @staticmethod
    def backup(nd):
        hi = 0
        for i, ch in nd.kids:
            if ch.lo + 1 > nd.lo or nd.best == -1:
                nd.lo = ch.lo + 1
                nd.best = i
            if ch.hi + 1 > hi:
                hi = ch.hi + 1
        nd.hi = min(nd.hi, hi)

    def probe(self, nd):
        self.tick()
        if nd.hi <= nd.lo:
            return
        if nd.kids is None:
            self.expand(nd)
        self.backup(nd)
        nd.vis += 1
        if nd.hi == nd.lo:
            return
        chosen = None
        high = -1
        explore = nd.vis % 9 == 0
        for i, ch in nd.kids:
            if ch.hi + 1 <= nd.lo or ch.hi == ch.lo:
                continue
            pred = max(ch.lo, 0.48 * ch.lo + 0.52 * ch.pot)
            bonus = (4 + ch.pot * 0.38) / math.sqrt(1 + ch.vis)
            score = min(ch.hi, pred) + bonus
            if explore:
                score = (3 + min(ch.hi, pred)) / math.sqrt(1 + ch.vis)
            if score > high:
                chosen, high = ch, score
        if chosen is not None:
            self.probe(chosen)
            self.backup(nd)

    @staticmethod
    def length(nd):
        return min(nd.hi, max(nd.lo, 0.73 * nd.lo + 0.27 * nd.pot))

    def race(self, a, b, c, d, p, q, pt, qt, ply):
        me = self.node(a, b, c, d, p, pt)
        op = self.node(a, b, c, d, q, qt)
        for nd in ((me, op) if me.hi <= op.hi else (op, me)):
            goal = 5 if nd.hi <= 22 else 1
            if nd.vis < goal and nd.hi > nd.lo:
                self.probe(nd)
            if me.lo > op.hi:
                return WIN - ply - 2 * op.hi - 1
            if op.lo >= me.hi:
                return -WIN + ply + 2 * me.hi
        left, right = self.length(me), self.length(op)
        return int(430 * math.log((left + 2.5) / (right + 3.0)))

    def evaluate(self, a, b, c, d, p, q, ply):
        # Simultaneous geodesic expansion. Equidistant cells propagate for
        # both colours. Record near territory separately from distant space.
        P, Q = self.bits[p], self.bits[q]
        pt = fp = P
        qt = fq = Q
        free = a ^ (P | Q)
        k = self.stride
        for j in range(10):
            fp = free & ((fp << 1) | (fp >> 1) | (fp >> k) | (fp << k))
            fq = free & ((fq << 1) | (fq >> 1) | (fq >> k) | (fq << k))
            pt |= fp
            qt |= fq
            free ^= fp | fq
            if j == 2:
                pc, qc = pt, qt
            if not (fp | fq):
                if j < 2:
                    pc, qc = pt, qt
                break
        if not (fp and fq) and not (
            (pt | (pt >> k) | (pt << k) | (pt << 1) | (pt >> 1)) & qt
        ):
            if fp:
                pt = self.comp(a, p)
            if fq:
                qt = self.comp(a, q)
            return self.race(a, b, c, d, p, q, pt, qt, ply)

        pm = (pt.bit_count() * 4 + (b & pt).bit_count() * 3 +
              (c & pt).bit_count() * 2 + (d & pt).bit_count() +
              pc.bit_count() * 6 + (b & pc).bit_count() * 4)
        qm = (qt.bit_count() * 4 + (b & qt).bit_count() * 3 +
              (c & qt).bit_count() * 2 + (d & qt).bit_count() +
              qc.bit_count() * 6 + (b & qc).bit_count() * 4)
        pn = (self.near[p] & a) & ~Q
        qn = (self.near[q] & a) & ~P
        mob = (0, 0, 19, 28, 35)
        return (self.util[pm] - self.util[qm] + mob[pn.bit_count()] -
                mob[qn.bit_count()] + 3 * ((pn & b).bit_count() - (qn & b).bit_count())
                + (60 if not qn else 0))

    def lookup(self, s):
        entry = self.tt.get(s)
        if entry is None:
            entry = self.old.get(s)
        return entry

    def search(self, s, depth, alpha, beta, ply):
        self.tick()
        a, b, c, d, p, q = s
        P, Q = self.bits[p], self.bits[q]
        space = (self.near[p] & a) & ~Q
        if not space:
            return -WIN + ply
        pref = -1
        e = self.lookup(s)
        if e is not None:
            deep, val, flag, pref = e
            if deep >= depth:
                if val > MATE:
                    val -= ply
                elif val < -MATE:
                    val += ply
                if flag == 0 or (flag == 1 and val >= beta) or (flag == -1 and val <= alpha):
                    if ply == 0 and pref != -1:
                        self.rootpick = pref
                    return val

        if depth <= 0:
            v = self.evaluate(a, b, c, d, p, q, ply)
            if e is None or e[0] == 0:
                self.tt[s] = (0, v + (ply if v > MATE else -ply if v < -MATE else 0), 0, -1)
            return v

        opts = self.moves(p, ~a | Q)
        killer = self.killers[ply]
        children = []
        oq = self.near[q] & a
        for i, dest, m in opts:
            aa, bb, cc, dd = self.worn(a, b, c, d, m)
            child = (aa, bb, cc, dd, q, dest)
            key = 0
            if len(opts) > 1:
                room = self.near[dest] & aa & ~Q
                enemy = oq & aa & ~self.bits[dest]
                key = ((room.bit_count() - enemy.bit_count()) * 12 +
                       (room & bb).bit_count() * 3 - m.bit_count() +
                       (17 if killer == i else 0))
                if not room:
                    key -= 200
                if not enemy:
                    key += 50000
                if depth >= 3:
                    ce = self.lookup(child)
                    if ce is not None:
                        key += 100 - ce[1] * 3
                if i == pref:
                    key += 150000
            children.append((key, i, child))
        if len(children) > 1:
            children.sort(reverse=True)
        nxt = depth - 1
        if len(children) == 1 and depth >= 2 and ply < 55:
            nxt = depth
        val = -INF
        best = -1
        a0 = alpha
        for _, i, child in children:
            v = -self.search(child, nxt, -beta, -alpha, ply + 1)
            if v > val:
                best, val = i, v
                if ply == 0:
                    self.rootpick = i
                if v > alpha:
                    alpha = v
                    if v >= beta:
                        self.killers[ply] = i
                        break
        flag = 1 if val >= beta else -1 if val <= a0 else 0
        store = val + (ply if val > MATE else -ply if val < -MATE else 0)
        if e is None or depth >= e[0] or (flag == 0 and abs(val) > MATE):
            self.tt[s] = (depth, store, flag, best)
        return val

    def choose(self, s, ms, start):
        a, b, c, d, p, q = s
        opts = self.moves(p, ~a | self.bits[q])
        if len(opts) == 1:
            return opts[0][0]
        ans = opts[0][0]
        remaining = max(0.0, ms / 1000.0 - 0.047)
        self.calls = 0
        pt = self.comp(a, p)
        mass = pt.bit_count() + (b & pt).bit_count() + (c & pt).bit_count() + (d & pt).bit_count()
        if not pt & self.bits[q]:
            nd = self.node(a, b, c, d, p, pt)
            self.keep = nd
            enemy = self.node(a, b, c, d, q, self.comp(a, q))
            if nd.best >= 0:
                ans = nd.best
            budget = min(2.4, remaining * 0.34, remaining / (2 + 0.065 * mass))
            self.deadline = start + budget
            try:
                if enemy.hi <= 35 and nd.lo <= enemy.hi:
                    for j in range(15):
                        if enemy.hi <= enemy.lo or time.monotonic() >= self.deadline:
                            break
                        self.probe(enemy)
                while time.monotonic() < self.deadline:
                    if nd.hi <= nd.lo or nd.lo > enemy.hi:
                        break
                    self.probe(nd)
            except OutOfTime:
                pass
            return nd.best if nd.best >= 0 else ans

        budget = remaining / (4.3 + min(41.0, mass * 0.086))
        self.deadline = start + min(2.2, budget)
        entry = self.lookup(s)
        dep = 1
        if entry is not None and entry[3] >= 0:
            ans = entry[3]
            if entry[2] == 0:
                if abs(entry[1]) > MATE:
                    return ans
                dep = max(1, entry[0] + 1)
        self.rootpick = ans
        try:
            while dep <= 64 and time.monotonic() < self.deadline:
                self.rootpick = ans
                v = self.search(s, dep, -INF, INF, 0)
                ans = self.rootpick
                if abs(v) > MATE:
                    break
                dep += 1
        except OutOfTime:
            ans = self.rootpick
        return ans

    def tidy(self):
        if len(self.tt) > 120000:
            self.old, self.tt = self.tt, {}
        if len(self.solo) > 85000:
            # Retain the guaranteed solo continuation while retiring side lines.
            n = self.keep
            retain = {}
            while n is not None:
                retain[n.s] = n
                nxt = None
                if n.kids:
                    for i, child in n.kids:
                        if i == n.best:
                            nxt = child
                            break
                n.kids = None
                n.vis = 0
                n = nxt
            self.solo = retain
        self.keep = None


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        raise SystemExit(1)
    end = time.monotonic() + 9.5
    while True:
        try:
            sock = socket.create_connection(("localhost", 7474))
            break
        except ConnectionRefusedError:
            if time.monotonic() >= end:
                raise
            time.sleep(0.035)
    with sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode("ascii") + b"\n")
        f = sock.makefile("rb")
        gc.disable()
        boards = {}
        rink = None
        while True:
            line = f.readline()
            if not line:
                break
            start = time.monotonic()
            msg = line.split()
            if msg[0] == b"GAME":
                h = int(msg[3])
                side = msg[4].decode("ascii")
                rows = []
                for _ in range(h):
                    row = f.readline()
                    if not row:
                        return
                    rows.append(row.split()[1].decode("ascii"))
                layout = tuple(rows)
                rink = boards.get(layout)
                if rink is None:
                    if len(boards) >= 9:
                        del boards[next(iter(boards))]
                    rink = boards[layout] = Rink(rows)
                board = rink.initial
                p = rink.starts[side]
                q = rink.starts["B" if side == "A" else "A"]
            elif msg[0] == b"TURN":
                if msg[1] != b"-":
                    opp = DIRS.index(msg[1].decode("ascii"))
                    for di, dest, mask in rink.moves(q, ~board[0] | rink.bits[p]):
                        if di == opp:
                            board = rink.worn(*board, mask)
                            q = dest
                            break
                choice = rink.choose((*board, p, q), int(msg[2]), start)
                sock.sendall(b"MOVE " + DIRS[choice].encode("ascii") + b"\n")
                for di, dest, mask in rink.moves(p, ~board[0] | rink.bits[q]):
                    if di == choice:
                        board = rink.worn(*board, mask)
                        p = dest
                        break
                rink.tidy()
            elif msg[0] == b"TOURNAMENT_END":
                break


if __name__ == "__main__":
    main()
