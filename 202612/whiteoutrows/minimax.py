# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
#!/usr/bin/env python3
# bot author: Claude Sonnet 4.5 (Anthropic) -- WhiteoutRows tournament client
import math
import os
import select
import socket
import sys
import time

WIN = 100000
INF = 10 ** 9

# --- static evaluation weights (window scan) ---
W1 = 2
W2 = 6
W3 = 40

# --- root level heuristics (hidden information effects) ---
TB = 70.0       # bonus for creating a threat the opponent may not see
RISK = 300.0    # penalty for allowing an unblockable hidden threat
BLOCKC = 30.0   # penalty for allowing a (blockable) hidden threat

EXT = 3         # quiescence extensions for forced blocks
MAXDEPTH = 14


class Timeout(Exception):
    pass


class Engine:
    """Bitboard engine for the WhiteoutRows board (row 0 = bottom)."""

    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.RW = RW = W + 1          # guard column keeps line checks from wrapping
        self.D = (1, RW, RW + 1, RW - 1)
        self.DIRS = ((1, 0, 1), (RW, 1, 0), (RW + 1, 1, 1), (RW - 1, 1, -1))

        board = 0
        for r in range(H):
            for c in range(W):
                board |= 1 << (r * RW + c)
        self.BOARD = board

        self.COLMASK = []
        for c in range(W):
            m = 0
            for r in range(H):
                m |= 1 << (r * RW + c)
            self.COLMASK.append(m)

        self.DIRBASE = []
        for d, dr, dc in self.DIRS:
            b = 0
            for r in range(H):
                for c in range(W):
                    ok = True
                    for j in range(4):
                        rr = r + j * dr
                        cc = c + j * dc
                        if rr < 0 or rr >= H or cc < 0 or cc >= W:
                            ok = False
                            break
                    if ok:
                        b |= 1 << (r * RW + c)
            self.DIRBASE.append((d, b))

        center = (W - 1) / 2.0
        groups = {}
        for c in range(W):
            w = max(0, 3 - int(abs(c - center)))
            groups[w] = groups.get(w, 0) | self.COLMASK[c]
        self.CENTER = sorted(groups.items())

        self.order = tuple(sorted(range(W), key=lambda c: (abs(c - center), c)))
        self.ckey = [abs(c - center) for c in range(W)]
        self.killer = [[-1, -1] for _ in range(120)]
        self.deadline = 0.0
        self.nodes = 0

    # ------------------------------------------------------------------
    def playable(self, h):
        p = 0
        RW = self.RW
        H = self.H
        for c in range(self.W):
            r = h[c]
            if r < H:
                p |= 1 << (r * RW + c)
        return p

    def nearmask(self, h):
        n = 0
        RW = self.RW
        H = self.H
        for c in range(self.W):
            r = h[c] + 1
            if r < H:
                n |= 1 << (r * RW + c)
        return n

    def win_cells(self, m):
        """Cells where dropping a piece of colour m completes a four."""
        res = 0
        for d in self.D:
            a = m >> d
            b = m >> (2 * d)
            c = m >> (3 * d)
            res |= a & b & c
            res |= (m & b & c) << d
            res |= (m & a & c) << (2 * d)
            res |= (m & a & b) << (3 * d)
        return res

    def has_win(self, m):
        for d in self.D:
            t = m & (m >> d)
            if t & (t >> (2 * d)):
                return True
        return False

    # ------------------------------------------------------------------
    def evaluate(self, m, o, near):
        """Static score from the point of view of the owner of m."""
        sc = 0
        for d, B in self.DIRBASE:
            a1 = m >> d
            a2 = m >> (2 * d)
            a3 = m >> (3 * d)
            b1 = o >> d
            b2 = o >> (2 * d)
            b3 = o >> (3 * d)
            live = B & ~(o | b1 | b2 | b3)
            if live:
                s1 = m ^ a1
                c1 = m & a1
                s2 = a2 ^ a3
                c2 = a2 & a3
                x0 = s1 ^ s2
                cy = s1 & s2
                x1 = c1 ^ c2
                cy2 = c1 & c2
                y1 = x1 ^ cy
                cy3 = x1 & cy
                sc += (W3 * (live & x0 & y1).bit_count()
                       + W2 * (live & y1 & ~x0).bit_count()
                       + W1 * (live & x0 & ~y1).bit_count())
            live2 = B & ~(m | a1 | a2 | a3)
            if live2:
                s1 = o ^ b1
                c1 = o & b1
                s2 = b2 ^ b3
                c2 = b2 & b3
                x0 = s1 ^ s2
                cy = s1 & s2
                x1 = c1 ^ c2
                cy2 = c1 & c2
                y1 = x1 ^ cy
                cy3 = x1 & cy
                sc -= (W3 * (live2 & x0 & y1).bit_count()
                       + W2 * (live2 & y1 & ~x0).bit_count()
                       + W1 * (live2 & x0 & ~y1).bit_count())
        for mask, w in self.CENTER:
            sc += w * ((m & mask).bit_count() - (o & mask).bit_count())
        return sc

    # ------------------------------------------------------------------
    def negamax(self, m, o, h, play, near, depth, alpha, beta, ply, ext):
        self.nodes += 1
        if not (self.nodes & 511) and time.perf_counter() > self.deadline:
            raise Timeout()
        if not play:
            return 0
        D = self.D
        H = self.H
        RW = self.RW

        wc = 0
        for d in D:
            a = m >> d
            b = m >> (2 * d)
            c = m >> (3 * d)
            wc |= a & b & c
            wc |= (m & b & c) << d
            wc |= (m & a & c) << (2 * d)
            wc |= (m & a & b) << (3 * d)
        if wc & play:
            return WIN - ply

        oc = 0
        for d in D:
            a = o >> d
            b = o >> (2 * d)
            c = o >> (3 * d)
            oc |= a & b & c
            oc |= (o & b & c) << d
            oc |= (o & a & c) << (2 * d)
            oc |= (o & a & b) << (3 * d)
        ocp = oc & play
        if ocp & (ocp - 1):
            return -(WIN - ply - 2)

        if depth <= 0:
            if ocp and ext > 0:
                bit = ocp & -ocp
                if wc & bit:
                    return WIN - ply - 1
                c = (bit.bit_length() - 1) % RW
                r = h[c]
                nb = bit << RW
                nplay = (play & ~bit) | (nb if r + 1 < H else 0)
                nnear = (near & ~nb) | ((nb << RW) if r + 2 < H else 0)
                h[c] = r + 1
                val = -self.negamax(o, m | bit, h, nplay, nnear, 0,
                                    -beta, -alpha, ply + 1, ext - 1)
                h[c] = r
                return val
            return self.evaluate(m, o, near)

        if ocp:
            moves = [(ocp & -ocp).bit_length() - 1]
            moves[0] %= RW
        else:
            moves = list(self.order)
            if ply < 120:
                kl = self.killer[ply]
                k1 = kl[0]
                if k1 >= 0:
                    i = moves.index(k1)
                    moves[0], moves[i] = moves[i], moves[0]
                    k2 = kl[1]
                    if k2 >= 0 and k2 != k1:
                        i = moves.index(k2)
                        if i != 1:
                            moves[1], moves[i] = moves[i], moves[1]

        best = -INF
        for c in moves:
            r = h[c]
            if r >= H:
                continue
            bit = 1 << (r * RW + c)
            if wc & bit:
                return WIN - ply - 1
            nb = bit << RW
            nplay = (play & ~bit) | (nb if r + 1 < H else 0)
            nnear = (near & ~nb) | ((nb << RW) if r + 2 < H else 0)
            h[c] = r + 1
            val = -self.negamax(o, m | bit, h, nplay, nnear, depth - 1,
                                -beta, -alpha, ply + 1, ext)
            h[c] = r
            if val > best:
                best = val
                if val > alpha:
                    alpha = val
                    if alpha >= beta:
                        if not ocp and ply < 120:
                            kl = self.killer[ply]
                            if kl[0] != c:
                                kl[1] = kl[0]
                                kl[0] = c
                        break
        return best

    # ------------------------------------------------------------------
    def root_search(self, m, o, h, cands, maxdepth, deadline):
        """Full width root search in one (fully known) world."""
        self.deadline = deadline
        self.nodes = 0
        H = self.H
        RW = self.RW
        for kl in self.killer:
            kl[0] = -1
            kl[1] = -1
        play = self.playable(h)
        near = self.nearmask(h)
        order = sorted(cands, key=lambda c: self.ckey[c])
        vals = {}
        for c in cands:
            vals[c] = self.evaluate(m, o, near)
        depth_done = 0
        for depth in range(1, maxdepth + 1):
            try:
                newvals = {}
                best = -INF
                alpha = -INF
                for c in order:
                    r = h[c]
                    if r >= H:
                        continue
                    bit = 1 << (r * RW + c)
                    if self.has_win(m | bit):
                        newvals[c] = WIN - 1
                        if WIN - 1 > best:
                            best = WIN - 1
                            alpha = WIN - 1
                        continue
                    nb = bit << RW
                    nplay = (play & ~bit) | (nb if r + 1 < H else 0)
                    nnear = (near & ~nb) | ((nb << RW) if r + 2 < H else 0)
                    h[c] = r + 1
                    v = -self.negamax(o, m | bit, h, nplay, nnear, depth - 1,
                                      -INF, -alpha, 1, EXT)
                    h[c] = r
                    newvals[c] = v
                    if v > best:
                        best = v
                        alpha = v
                for c in cands:
                    if c not in newvals:
                        newvals[c] = -INF
                vals = newvals
                depth_done = depth
                order = sorted(cands, key=lambda c: -vals[c])
                if best >= WIN - 200:
                    break
            except Timeout:
                break
        return vals, depth_done

    def move_value(self, m, o, h, c, depth, deadline):
        self.deadline = deadline
        H = self.H
        RW = self.RW
        r = h[c]
        if r >= H:
            return -WIN
        bit = 1 << (r * RW + c)
        if self.has_win(m | bit):
            return WIN - 1
        play = self.playable(h)
        near = self.nearmask(h)
        nb = bit << RW
        nplay = (play & ~bit) | (nb if r + 1 < H else 0)
        nnear = (near & ~nb) | ((nb << RW) if r + 2 < H else 0)
        h[c] = r + 1
        try:
            v = -self.negamax(o, m | bit, h, nplay, nnear, depth - 1,
                              -INF, INF, 1, EXT)
        except Timeout:
            v = None
        h[c] = r
        return v

    # ------------------------------------------------------------------
    def world_prior(self, my, op, k, C):
        """How likely is the opponent to have played each candidate column."""
        if C is None or len(C) <= 1:
            return {}
        RW = self.RW
        sc = {}
        for p in C:
            wop = op | (1 << (k[p] * RW + p))
            wh = list(k)
            wh[p] += 1
            e = self.evaluate(wop, my, self.nearmask(wh))
            t = self.win_cells(wop) & self.playable(wh)
            if t:
                e += 70.0 * t.bit_count()
            sc[p] = e
        mx = max(sc.values())
        return dict((p, math.exp((e - mx) / 35.0)) for p, e in sc.items())

    # ------------------------------------------------------------------
    def decide(self, my, op, k, C, forbidden, budget_ms, deadline=None):
        W = self.W
        H = self.H
        RW = self.RW
        t_start = time.perf_counter()
        if deadline is None:
            deadline = t_start + budget_ms / 1000.0

        if C is None:
            worlds = [(-1, op, list(k))]
        else:
            worlds = []
            for p in C:
                wop = op | (1 << (k[p] * RW + p))
                wh = list(k)
                wh[p] += 1
                worlds.append((p, wop, wh))
        nw = len(worlds)

        cands = [c for c in range(W) if c not in forbidden and k[c] < H]
        if not cands:
            for c in range(W):
                if c not in forbidden:
                    return c
            return 0

        # ---- exact tactical analysis over every possible world ----
        info = {}
        for c in cands:
            winall = True
            unsafe = False
            fullsome = False
            tb = 0.0
            for (p, wop, wh) in worlds:
                r = wh[c]
                if r >= H:
                    fullsome = True
                    winall = False
                    continue
                bit = 1 << (r * RW + c)
                nm = my | bit
                if self.has_win(nm):
                    continue
                winall = False
                h2 = list(wh)
                h2[c] = r + 1
                play2 = self.playable(h2)
                if self.win_cells(wop) & play2:
                    unsafe = True
                elif self.win_cells(nm) & play2:
                    tb += 1.0
            info[c] = (winall, unsafe, fullsome, tb)

        for c in sorted(cands, key=lambda c: self.ckey[c]):
            if info[c][0] and not info[c][2]:
                return c

        safe = [c for c in cands if not info[c][1] and not info[c][2]]
        if not safe:
            safe = [c for c in cands if not info[c][1]]
        if not safe:
            safe = cands

        # ---- weights of the possible worlds ----
        if nw == 1:
            weights = [1.0]
        else:
            pr = self.world_prior(my, op, k, C)
            weights = [pr.get(p, 1.0) for (p, _, _) in worlds]
        wsum = sum(weights) or 1.0

        # ---- hidden-threat danger analysis ----
        danger = dict((c, (0.0, 0.0)) for c in safe)
        if time.perf_counter() < deadline:
            for c in safe:
                risk = 0.0
                blk = 0.0
                for wi in range(nw):
                    p, wop, wh = worlds[wi]
                    r = wh[c]
                    if r >= H:
                        continue
                    bit = 1 << (r * RW + c)
                    nm = my | bit
                    if self.has_win(nm):
                        continue
                    h2 = list(wh)
                    h2[c] = r + 1
                    play2 = self.playable(h2)
                    ocw = self.win_cells(wop)
                    if ocw & play2:
                        continue
                    if self.win_cells(nm) & play2:
                        continue
                    union = 0
                    for q in range(W):
                        rq = h2[q]
                        if rq >= H:
                            continue
                        bq = 1 << (rq * RW + q)
                        if ocw & bq:
                            continue
                        nb = bq << RW
                        play3 = (play2 & ~bq) | (nb if rq + 1 < H else 0)
                        t = self.win_cells(wop | bq) & play3
                        while t:
                            low = t & -t
                            union |= 1 << ((low.bit_length() - 1) % RW)
                            t ^= low
                    ncol = bin(union).count('1')
                    if ncol >= 2:
                        risk += weights[wi]
                    elif ncol == 1:
                        blk += weights[wi]
                danger[c] = (risk / wsum, blk / wsum)

        # ---- search ----
        order_w = sorted(range(nw), key=lambda i: -weights[i])
        now = time.perf_counter()
        rem = deadline - now
        if rem < 0.03:
            res0 = dict((c, 0) for c in safe)
            depth = 0
        else:
            d1 = now + rem * 0.55
            i0 = order_w[0]
            res0, depth = self.root_search(my, worlds[i0][1], worlds[i0][2],
                                           safe, MAXDEPTH, d1)
        per = dict((c, [res0.get(c, 0)] * nw) for c in safe)
        if depth > 0:
            top = sorted(safe, key=lambda c: -res0.get(c, -INF))[:4]
            for j in range(1, min(3, nw)):
                ij = order_w[j]
                for c in top:
                    if time.perf_counter() > deadline:
                        break
                    v = self.move_value(my, worlds[ij][1], worlds[ij][2],
                                        c, depth, deadline)
                    if v is not None:
                        per[c][ij] = v

        best = safe[0]
        bestv = -INF
        for c in safe:
            v = 0.0
            pc = per[c]
            for i in range(nw):
                v += weights[i] * pc[i]
            v /= wsum
            if v < WIN - 500:
                rk, bl = danger[c]
                v += TB * (info[c][3] / nw)
                v -= RISK * rk + BLOCKC * bl
            v -= 0.5 * self.ckey[c]
            if v > bestv:
                bestv = v
                best = c
        return best


class Bot:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b''
        self.eng = None
        self.W = 0
        self.H = 0
        self.side = 'A'
        self.my_moves = []
        self.opp_known = []
        self.forbidden = set()
        self.known_hidden = None
        self.cache = {}

    # ---------------- io ----------------
    def readline(self):
        while True:
            i = self.buf.find(b'\n')
            if i >= 0:
                line = self.buf[:i]
                self.buf = self.buf[i + 1:]
                return line.decode('ascii', 'replace')
            try:
                chunk = self.sock.recv(65536)
            except Exception:
                return None
            if not chunk:
                return None
            self.buf += chunk

    def has_data(self):
        if b'\n' in self.buf:
            return True
        try:
            r, _, _ = select.select([self.sock], [], [], 0)
            return bool(r)
        except Exception:
            return False

    def send(self, s):
        self.sock.sendall((s + '\n').encode('ascii'))

    # ---------------- state ----------------
    def new_game(self, W, H, side):
        self.W = W
        self.H = H
        self.side = side
        self.eng = Engine(W, H)
        self.my_moves = []
        self.opp_known = []
        self.forbidden = set()
        self.known_hidden = None
        self.cache = {}

    def build(self, opp_list, my_moves):
        W = self.W
        RW = W + 1
        my = 0
        op = 0
        h = [0] * W
        mi = 0
        oi = 0
        nm = len(my_moves)
        no = len(opp_list)
        my_first = (self.side == 'A')
        turn = 0
        while True:
            if ((turn % 2 == 0) == my_first):
                if mi >= nm:
                    break
                c, r = my_moves[mi]
                mi += 1
                my |= 1 << (r * RW + c)
                if r + 1 > h[c]:
                    h[c] = r + 1
            else:
                if oi >= no:
                    break
                c = opp_list[oi]
                oi += 1
                r = h[c]
                op |= 1 << (r * RW + c)
                h[c] = r + 1
            turn += 1
        k = [0] * W
        occ = my | op
        for c in range(W):
            k[c] = (occ & self.eng.COLMASK[c]).bit_count()
        return my, op, k

    def candidates(self, my, op, k):
        eng = self.eng
        W = self.W
        H = self.H
        RW = W + 1
        known = (my | op).bit_count()
        C = []
        for c in range(W):
            if k[c] >= H:
                continue
            if known + 1 >= W * H:
                continue
            bit = 1 << (k[c] * RW + c)
            if eng.has_win(op | bit):
                continue
            C.append(c)
        if not C:
            C = [c for c in range(W) if k[c] < H]
        return C

    # ---------------- decision ----------------
    def choose(self, ms_left):
        eng = self.eng
        W = self.W
        H = self.H
        my, op, k = self.build(self.opp_known, self.my_moves)

        if self.known_hidden is not None:
            C = [self.known_hidden]
        else:
            C = self.candidates(my, op, k)

        key = tuple(self.opp_known)
        if self.known_hidden is None and key in self.cache:
            mv = self.cache[key]
            if mv not in self.forbidden and k[mv] < H:
                return mv

        empty = W * H - (my | op).bit_count() - 1
        turns = max(1, (empty + 1) // 2)
        b = ms_left * 0.85 / (turns + 1.0)
        b = max(8.0, min(b, 1200.0))
        b = min(b, max(4.0, ms_left - 130.0))
        try:
            return eng.decide(my, op, k, C, self.forbidden, b)
        except Exception:
            pass
        # emergency fallback
        for c in eng.order:
            if c not in self.forbidden and k[c] < H:
                return c
        for c in range(W):
            if c not in self.forbidden:
                return c
        return 0

    def precompute(self):
        """Use the opponent's thinking time to pre-compute replies."""
        self.cache = {}
        if self.eng is None or not self.my_moves:
            return
        if self.has_data():
            return
        try:
            eng = self.eng
            my, op, k = self.build(self.opp_known, self.my_moves[:-1])
            C = self.candidates(my, op, k)
            c, r = self.my_moves[-1]
            S = []
            for s in C:
                if s == c:
                    if r != k[c] + 1:
                        continue
                else:
                    if r != k[c]:
                        continue
                S.append(s)
            if not S:
                return
            pr = eng.world_prior(my, op, k, C)
            S.sort(key=lambda s: -pr.get(s, 0.0))
            t_end = time.perf_counter() + 1.2
            for s in S:
                if self.has_data():
                    break
                if time.perf_counter() > t_end:
                    break
                ol = self.opp_known + [s]
                my2, op2, k2 = self.build(ol, self.my_moves)
                C2 = self.candidates(my2, op2, k2)
                mv = eng.decide(my2, op2, k2, C2, self.forbidden, 260.0)
                self.cache[tuple(ol)] = mv
        except Exception:
            self.cache = {}

    # ---------------- turn handling ----------------
    def turn(self, reveal, ms):
        t0 = time.perf_counter()
        if reveal != '-':
            try:
                self.opp_known.append(int(reveal))
            except ValueError:
                pass
        self.known_hidden = None
        while True:
            elapsed = (time.perf_counter() - t0) * 1000.0
            left = ms - elapsed
            col = self.choose(left)
            self.send('DROP %d' % col)
            resp = self.readline()
            if resp is None:
                return None
            if resp == 'FULL':
                self.forbidden.add(col)
                try:
                    my, op, k = self.build(self.opp_known, self.my_moves)
                    if k[col] == self.H - 1:
                        self.known_hidden = col
                except Exception:
                    self.known_hidden = None
                continue
            if resp.startswith('LANDED'):
                try:
                    r = int(resp.split(' ')[1])
                except Exception:
                    r = 0
                self.my_moves.append((col, r))
                self.precompute()
                return None
            return resp

    def process(self, line):
        tok = line.split(' ')
        if tok[0] == 'TURN':
            try:
                ms = int(tok[2])
            except Exception:
                ms = 20000
            nxt = self.turn(tok[1], ms)
            if nxt is None:
                return True
            line = nxt
            tok = line.split(' ')
        if tok[0] == 'GAME':
            try:
                W = int(tok[2])
                H = int(tok[3])
                side = tok[4]
            except Exception:
                return True
            self.new_game(W, H, side)
        elif tok[0] == 'RESULT':
            pass
        elif tok[0] == 'ROW':
            pass
        elif tok[0] == 'TOURNAMENT_END':
            return False
        return True

    def run(self):
        while True:
            line = self.readline()
            if line is None:
                return
            if not line:
                continue
            try:
                if not self.process(line):
                    return
            except Exception:
                continue


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    try:
        sock.sendall((name + '\n').encode('ascii'))
    except Exception:
        sys.exit(1)
    bot = Bot(sock)
    try:
        bot.run()
    except Exception:
        pass
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
