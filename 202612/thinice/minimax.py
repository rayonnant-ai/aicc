# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
#!/usr/bin/env python3
# bot author: Claude Sonnet 4.5 (Anthropic)
#
# ThinIce bot.
#
# Strategy:
#   * Exact rule simulation of the rink (durability wear, water, rocks).
#   * Iterative-deepening negamax with alpha-beta, a Zobrist transposition
#     table, killer/history move ordering and a small eval cache.
#   * Evaluation = mobility (own / opponent legal moves) plus the
#     durability-weighted mass of the ice reachable from each skater,
#     combined as a saturating ratio so that "who owns the bigger pocket"
#     dominates once the rink has been cut up.
#   * Pondering: after sending a move the bot searches each of the
#     opponent's possible replies while the opponent is thinking (that time
#     is off our clock), so the reply to a TURN is usually already known.
#   * Clock management: a small decaying fraction of the remaining clock is
#     spent per turn, with a hard safety margin, so we never time out.

import os
import random
import select
import socket
import sys
import time

MATE = 100000
MAXD = 64
FLOOD = 10
MOBV = (0, -70, -15, 40, 60)
W_MASS = 250
TEMPO = 8
PONDER_CAP = 1.5
TURN_FRAC = 0.010
TURN_CAP = 250.0
DIRCH = "NESW"


class Reader:
    """Buffered line reader with a non-blocking pump."""

    def __init__(self, sock):
        self.s = sock
        self.buf = b""
        self.lines = []
        self.eof = False

    def fill(self, timeout):
        if self.eof:
            return
        try:
            r, _, _ = select.select([self.s], [], [], timeout)
        except (OSError, ValueError):
            self.eof = True
            return
        if not r:
            return
        try:
            data = self.s.recv(65536)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            self.eof = True
            return
        if not data:
            self.eof = True
            return
        self.buf += data
        while True:
            i = self.buf.find(b"\n")
            if i < 0:
                break
            self.lines.append(self.buf[:i].decode("ascii", "replace"))
            self.buf = self.buf[i + 1:]

    def get(self):
        if self.lines:
            return self.lines.pop(0)
        return None


class Searcher:
    """Alpha-beta search over the wear-and-slide game."""

    def __init__(self):
        self.b = [9, 9, 9]
        self.mk = [0, 0, 0, 0, 0]
        self.W2 = 3
        self.dirs = (-3, 1, 3, -1)
        self.tt = {}
        self.evc = {}
        self.hist = [0, 0, 0, 0]
        self.killers = []
        self.zh = []
        self.zm = []
        self.zo = []
        self.h = 0
        self.stopped = False
        self.t_end = 0.0
        self.checker = None
        self.make = None
        self.unmake = None
        self._root = None

    def new_game(self, W, H):
        W2 = W + 2
        n = W2 * (H + 2)
        self.W2 = W2
        self.n = n
        self.dirs = (-W2, 1, W2, -1)
        self.b = [9] * n
        self.mk = [0, 0, 0, 0, 0]
        self.tt = {}
        self.evc = {}
        self.hist = [0] * (n * 4)
        self.killers = [[-1, -1] for _ in range(96)]
        rnd = random.Random(0x5eed1234)
        self.zh = [rnd.getrandbits(64) for _ in range(n * 5)]
        self.zm = [rnd.getrandbits(64) for _ in range(n)]
        self.zo = [rnd.getrandbits(64) for _ in range(n)]
        self.h = 0
        self._build()

    def _build(self):
        s = self
        b = self.b
        mk = self.mk
        dirs = self.dirs
        tt = self.tt
        evc = self.evc
        hist = self.hist
        killers = self.killers
        zh = self.zh
        zm = self.zm
        zo = self.zo
        W2 = self.W2
        monotonic = time.monotonic

        def make(pos, other, dest, di):
            h = s.h
            q = pos
            while q != dest:
                old = b[q]
                b[q] = old - 1
                bit = 1 << q
                mk[old] ^= bit
                if old > 1:
                    mk[old - 1] ^= bit
                h ^= zh[q * 5 + old] ^ zh[q * 5 + old - 1]
                q += di
            s.h = h ^ zm[pos] ^ zo[other] ^ zm[other] ^ zo[dest]

        def unmake(pos, other, dest, di):
            h = s.h
            q = pos
            while q != dest:
                old = b[q] + 1
                b[q] = old
                bit = 1 << q
                mk[old] ^= bit
                if old > 1:
                    mk[old - 1] ^= bit
                h ^= zh[q * 5 + old] ^ zh[q * 5 + old - 1]
                q += di
            s.h = h ^ zm[pos] ^ zo[other] ^ zm[other] ^ zo[dest]

        def gen(pos, other):
            ms = []
            for di in dirs:
                p = pos + di
                v = b[p]
                if v <= 0 or v > 4 or p == other:
                    continue
                while True:
                    p2 = p + di
                    v2 = b[p2]
                    if v2 <= 0 or v2 > 4 or p2 == other:
                        break
                    p = p2
                ms.append((di, p))
            return ms

        def ev(pos, other, my_mob):
            om = 0
            for di in dirs:
                p = other + di
                v = b[p]
                if 0 < v < 5 and p != pos:
                    om += 1
            ice = mk[1] | mk[2] | mk[3] | mk[4]
            r1 = 1 << pos
            r2 = 1 << other
            for _ in range(FLOOD):
                n1 = ((r1 << 1) | (r1 >> 1) | (r1 << W2) | (r1 >> W2)) & ice
                n2 = ((r2 << 1) | (r2 >> 1) | (r2 << W2) | (r2 >> W2)) & ice
                if n1 == r1 and n2 == r2:
                    break
                r1 = n1
                r2 = n2
            m1 = ((r1 & mk[1]).bit_count() + 2 * (r1 & mk[2]).bit_count()
                  + 3 * (r1 & mk[3]).bit_count() + 4 * (r1 & mk[4]).bit_count())
            m2 = ((r2 & mk[1]).bit_count() + 2 * (r2 & mk[2]).bit_count()
                  + 3 * (r2 & mk[3]).bit_count() + 4 * (r2 & mk[4]).bit_count())
            return (MOBV[my_mob] - MOBV[om]
                    + (W_MASS * (m1 - m2)) // (m1 + m2 + 12) + TEMPO)

        cnt = [0]

        def rec(pos, other, depth, alpha, beta, ply):
            c = cnt[0] + 1
            cnt[0] = c
            if (c & 63) == 0:
                if s.stopped:
                    return 0
                if monotonic() >= s.t_end:
                    s.stopped = True
                    return 0
                if s.checker is not None and s.checker():
                    s.stopped = True
                    return 0
            ms = []
            for di in dirs:
                p = pos + di
                v = b[p]
                if v <= 0 or v > 4 or p == other:
                    continue
                while True:
                    p2 = p + di
                    v2 = b[p2]
                    if v2 <= 0 or v2 > 4 or p2 == other:
                        break
                    p = p2
                ms.append((di, p))
            if not ms:
                return -MATE + ply
            if depth <= 0:
                if len(ms) == 1 and ply < 24:
                    di, dest = ms[0]
                    make(pos, other, dest, di)
                    sc = -rec(other, dest, 0, -beta, -alpha, ply + 1)
                    unmake(pos, other, dest, di)
                    return sc
                key = s.h
                e = evc.get(key)
                if e is None:
                    e = ev(pos, other, len(ms))
                    if len(evc) > 400000:
                        evc.clear()
                    evc[key] = e
                return e
            key = s.h
            ent = tt.get(key)
            ttm = -1
            if ent is not None:
                d = ent[0]
                sc = ent[1]
                if sc > MATE - 1000:
                    sc -= ply
                elif sc < -MATE + 1000:
                    sc += ply
                if d >= depth:
                    fl = ent[2]
                    if fl == 0:
                        return sc
                    if fl == 1 and sc >= beta:
                        return sc
                    if fl == 2 and sc <= alpha:
                        return sc
                ttm = ent[3]
            a0 = alpha
            n = len(ms)
            if n > 1:
                kl = killers[ply] if ply < 96 else None
                order = []
                for i in range(n):
                    di = ms[i][0]
                    if i == ttm:
                        v = 4000000
                    elif kl is not None and (di == kl[0] or di == kl[1]):
                        v = 2000000
                    else:
                        v = hist[pos * 4 + i]
                    order.append((v, i))
                order.sort(reverse=True)
            else:
                order = ((0, 0),)
            best = -MATE * 2
            bmi = 0
            for _, i in order:
                di, dest = ms[i]
                make(pos, other, dest, di)
                sc = -rec(other, dest, depth - 1, -beta, -alpha, ply + 1)
                unmake(pos, other, dest, di)
                if s.stopped:
                    return 0
                if sc > best:
                    best = sc
                    bmi = i
                    if sc > alpha:
                        alpha = sc
                        if alpha >= beta:
                            if ply < 96:
                                k = killers[ply]
                                if k[0] != di:
                                    k[1] = k[0]
                                    k[0] = di
                            hist[pos * 4 + i] += depth * depth
                            break
            if best > MATE - 1000:
                bsc = best + ply
            elif best < -MATE + 1000:
                bsc = best - ply
            else:
                bsc = best
            if best <= a0:
                fl = 2
            elif best >= beta:
                fl = 1
            else:
                fl = 0
            if len(tt) > 600000:
                tt.clear()
            tt[key] = (depth, bsc, fl, bmi)
            return best

        def root_iter(pos, other, depth, prev):
            ms = []
            for di in dirs:
                p = pos + di
                v = b[p]
                if v <= 0 or v > 4 or p == other:
                    continue
                while True:
                    p2 = p + di
                    v2 = b[p2]
                    if v2 <= 0 or v2 > 4 or p2 == other:
                        break
                    p = p2
                ms.append((di, p))
            if not ms:
                return (-MATE, -1)
            n = len(ms)
            if n > 1:
                ent = tt.get(s.h)
                ttm = ent[3] if ent is not None else -1
                order = []
                for i in range(n):
                    if i == prev:
                        v = 9000000
                    elif i == ttm:
                        v = 8000000
                    else:
                        v = hist[pos * 4 + i]
                    order.append((v, i))
                order.sort(reverse=True)
            else:
                order = ((0, 0),)
            alpha = -MATE * 2
            beta = MATE * 2
            best = -MATE * 2
            bmi = prev if 0 <= prev < n else 0
            for _, i in order:
                di, dest = ms[i]
                make(pos, other, dest, di)
                sc = -rec(other, dest, depth - 1, -beta, -alpha, 1)
                unmake(pos, other, dest, di)
                if s.stopped:
                    return None
                if sc > best:
                    best = sc
                    bmi = i
                    if sc > alpha:
                        alpha = sc
            return (best, bmi)

        self.make = make
        self.unmake = unmake
        self._root = root_iter

    def sync(self, board, pos, other):
        b = self.b
        b[:] = board
        mk = self.mk
        mk[1] = mk[2] = mk[3] = mk[4] = 0
        zh = self.zh
        h = 0
        for i, v in enumerate(b):
            h ^= zh[i * 5 + v]
            if 0 < v < 5:
                mk[v] |= 1 << i
        self.h = h ^ self.zm[pos] ^ self.zo[other]

    def iterative(self, pos, other, budget, checker, prev):
        self.checker = checker
        self.stopped = False
        self.t_end = time.monotonic() + budget
        root = self._root
        tt = self.tt
        best = -MATE * 2
        bmi = prev if prev >= 0 else 0
        bd = 0
        d = 1
        while d <= MAXD:
            out = root(pos, other, d, bmi)
            if out is None:
                break
            sc, mv = out
            if mv >= 0:
                bmi = mv
                best = sc
                bd = d
                tt[self.h] = (d, sc, 0, mv)
            if sc > MATE - 500:
                break
            if time.monotonic() >= self.t_end:
                break
            if checker is not None and checker():
                break
            d += 1
        return bmi, best, bd


class Bot:
    def __init__(self, sock):
        self.sock = sock
        self.rd = Reader(sock)
        self.sr = Searcher()
        self.W = 0
        self.H = 0
        self.side = "A"
        self.rows = []
        self.board = []
        self.dirs = ()
        self.posA = -1
        self.posB = -1
        self.my = -1
        self.op = -1
        self.ponder = {}
        self.ponder_replies = None
        self.done = False

    # ---------------- protocol ----------------

    def send(self, text):
        try:
            self.sock.sendall(text.encode("ascii") + b"\n")
        except OSError:
            self.done = True

    def run(self):
        while not self.done:
            line = self.rd.get()
            if line is None:
                if self.ponder_replies is not None:
                    try:
                        self.do_ponder()
                    except Exception:
                        self.ponder_replies = None
                        self.ponder = {}
                    if self.rd.eof and not self.rd.lines:
                        return
                    continue
                self.rd.fill(0.25)
                if self.rd.eof and not self.rd.lines:
                    return
                continue
            try:
                self.handle(line)
            except Exception:
                pass

    def handle(self, line):
        if not line:
            return
        parts = line.split(" ")
        tag = parts[0]
        if tag == "GAME":
            self.W = int(parts[2])
            self.H = int(parts[3])
            self.side = parts[4]
            self.rows = []
            self.ponder = {}
            self.ponder_replies = None
        elif tag == "ROW":
            self.rows.append(parts[1] if len(parts) > 1 else "")
            if len(self.rows) >= self.H:
                self.build()
        elif tag == "TURN":
            self.on_turn(parts)
        elif tag == "RESULT":
            self.ponder = {}
            self.ponder_replies = None
        elif tag == "TOURNAMENT_END":
            self.done = True

    # ---------------- board tracking ----------------

    def build(self):
        W, H = self.W, self.H
        W2 = W + 2
        n = W2 * (H + 2)
        b = [9] * n
        for r in range(H):
            row = self.rows[r] if r < len(self.rows) else ""
            base = (r + 1) * W2 + 1
            for c in range(min(W, len(row))):
                ch = row[c]
                if ch == "#":
                    continue
                if ch == "A":
                    self.posA = base + c
                    b[base + c] = 4
                elif ch == "B":
                    self.posB = base + c
                    b[base + c] = 4
                elif "1" <= ch <= "4":
                    b[base + c] = ord(ch) - 48
        self.board = b
        self.dirs = (-W2, 1, W2, -1)
        if self.side == "A":
            self.my = self.posA
            self.op = self.posB
        else:
            self.my = self.posB
            self.op = self.posA
        self.sr.new_game(W, H)
        self.sr.sync(self.board, self.my, self.op)

    def slide(self, pos, other, di):
        b = self.board
        p = pos + di
        v = b[p]
        if v <= 0 or v > 4 or p == other:
            return -1
        while True:
            p2 = p + di
            v2 = b[p2]
            if v2 <= 0 or v2 > 4 or p2 == other:
                break
            p = p2
        return p

    def wear(self, pos, dest, di):
        b = self.board
        q = pos
        while q != dest:
            b[q] -= 1
            q += di

    def unwear(self, pos, dest, di):
        b = self.board
        q = pos
        while q != dest:
            b[q] += 1
            q += di

    def gen(self, pos, other):
        b = self.board
        out = []
        dirs = self.dirs
        for i in range(4):
            di = dirs[i]
            p = pos + di
            v = b[p]
            if v <= 0 or v > 4 or p == other:
                continue
            while True:
                p2 = p + di
                v2 = b[p2]
                if v2 <= 0 or v2 > 4 or p2 == other:
                    break
                p = p2
            out.append((i, di, p))
        return out

    def fallback(self, moves):
        best = 0
        bestv = -(10 ** 9)
        for k, (i, di, dest) in enumerate(moves):
            self.wear(self.my, dest, di)
            n = len(self.gen(self.op, dest))
            self.unwear(self.my, dest, di)
            v = -100 * n
            if v > bestv:
                bestv = v
                best = k
        return best

    # ---------------- turn handling ----------------

    def turn_budget(self, ms):
        if ms <= 600:
            return 0.0
        b = ms * TURN_FRAC
        if b > TURN_CAP:
            b = TURN_CAP
        if b > ms - 400:
            b = ms - 400
        if b < 0.0:
            b = 0.0
        return b / 1000.0

    def on_turn(self, parts):
        om = parts[1] if len(parts) > 1 else "-"
        try:
            ms = int(parts[2])
        except (IndexError, ValueError):
            ms = 1000
        if om != "-" and om in DIRCH:
            di = self.dirs[DIRCH.index(om)]
            dest = self.slide(self.op, self.my, di)
            if dest >= 0:
                self.wear(self.op, dest, di)
                self.op = dest
                if self.side == "A":
                    self.posB = dest
                else:
                    self.posA = dest
        moves = self.gen(self.my, self.op)
        if not moves:
            self.send("MOVE " + random.choice(DIRCH))
            self.ponder = {}
            self.ponder_replies = None
            return
        idx = -1
        try:
            self.sr.sync(self.board, self.my, self.op)
            pr = self.ponder.get(om)
            prev = pr[0] if pr is not None else -1
            idx, sc, bd = self.sr.iterative(self.my, self.op,
                                            self.turn_budget(ms), None, prev)
            if bd == 0 or idx < 0 or idx >= len(moves):
                idx = self.fallback(moves)
        except Exception:
            try:
                idx = self.fallback(moves)
            except Exception:
                idx = 0
        i, di, dest = moves[idx]
        self.send("MOVE " + DIRCH[i])
        self.wear(self.my, dest, di)
        self.my = dest
        if self.side == "A":
            self.posA = dest
        else:
            self.posB = dest
        self.ponder = {}
        self.ponder_replies = self.gen(self.op, self.my)

    # ---------------- pondering ----------------

    def ponder_check(self):
        self.rd.fill(0.0)
        return bool(self.rd.lines) or self.rd.eof

    def do_ponder(self):
        reps = self.ponder_replies
        self.ponder_replies = None
        if not reps:
            self.ponder = {}
            return
        t_end = time.monotonic() + PONDER_CAP
        sr = self.sr
        sr.sync(self.board, self.my, self.op)
        sr.checker = self.ponder_check
        sr.stopped = False
        sr.t_end = t_end
        res = {}
        prevs = {}
        d = 1
        while d <= MAXD:
            for (i, di, dest) in reps:
                if self.rd.lines or self.rd.eof:
                    self.ponder = res
                    return
                if time.monotonic() >= t_end:
                    self.ponder = res
                    return
                sr.make(self.op, self.my, dest, di)
                out = sr._root(self.my, dest, d, prevs.get(i, -1))
                sr.unmake(self.op, self.my, dest, di)
                if out is None:
                    self.ponder = res
                    return
                sc, mv = out
                if mv >= 0:
                    res[DIRCH[i]] = (mv, sc, d)
                    prevs[i] = mv
            d += 1
        self.ponder = res


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.stderr.write("BOTNAME is not set\n")
        sys.exit(1)
    sock = None
    err = None
    t0 = time.monotonic()
    while time.monotonic() - t0 < 8.5:
        try:
            sock = socket.create_connection(("localhost", 7474), 5.0)
            break
        except OSError as e:
            err = e
            time.sleep(0.15)
    if sock is None:
        sys.stderr.write("could not connect: %r\n" % (err,))
        sys.exit(2)
    sock.settimeout(None)
    try:
        sock.sendall(name.encode("ascii") + b"\n")
    except (OSError, UnicodeEncodeError):
        sys.exit(2)
    bot = Bot(sock)
    try:
        bot.run()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
