# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude (Anthropic) — ThinIce tournament client
import os
import sys
import socket
import select
import time
import random
from types import SimpleNamespace

sys.setrecursionlimit(20000)

DIRS = ('N', 'E', 'S', 'W')
DIRIDX = {'N': 0, 'E': 1, 'S': 2, 'W': 3}
DELTA = ((-1, 0), (0, 1), (1, 0), (0, -1))
ALLOWED = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-')

MATE = 100000
MATE_TH = 99000
INF = 1000000
MAXEXT = 28
TT_LIMIT = 400000
# mobility value table, index = number of legal directions
MOBV = (-40, -12, 8, 16, 20)


class TimeUp(Exception):
    pass


class Conn:
    __slots__ = ('sock', 'buf')

    def __init__(self, sock):
        self.sock = sock
        self.buf = b''

    def send(self, s):
        self.sock.sendall(s.encode('ascii') + b'\n')

    def readline(self):
        buf = self.buf
        while True:
            i = buf.find(b'\n')
            if i >= 0:
                self.buf = buf[i + 1:]
                return buf[:i].decode('ascii')
            data = self.sock.recv(8192)
            if not data:
                self.buf = buf
                return None
            buf += data

    def pending(self):
        if b'\n' in self.buf:
            return True
        return bool(select.select([self.sock], [], [], 0)[0])


def make_engine(W, H, rows, conn, side):
    N = W * H
    board = [0] * N
    pa = -1
    pb = -1
    for r in range(H):
        row = rows[r]
        base = r * W
        for c in range(W):
            ch = row[c]
            i = base + c
            if ch == '#':
                board[i] = -1
            elif ch == 'A':
                board[i] = 4
                pa = i
            elif ch == 'B':
                board[i] = 4
                pb = i
            else:
                board[i] = ord(ch) - 48
    if pa < 0 or pb < 0:
        pa = max(0, pa)
        pb = max(0, pb)
    myidx = 0 if side == 'A' else 1
    pos = [pa, pb]

    # ---- static geometry (rocks never change) ----
    rays = [()] * (N * 4)
    nbr = [()] * N
    zone = [()] * N
    for r in range(H):
        for c in range(W):
            i = r * W + c
            if board[i] < 0:
                continue
            ns = []
            for d in range(4):
                dr, dc = DELTA[d]
                rr = r + dr
                cc = c + dc
                path = []
                while 0 <= rr < H and 0 <= cc < W:
                    j = rr * W + cc
                    if board[j] < 0:
                        break
                    path.append(j)
                    rr += dr
                    cc += dc
                t = tuple(path)
                rays[i * 4 + d] = t
                if t:
                    ns.append(t[0])
            nbr[i] = tuple(ns)
            zn = []
            for dr in (-2, -1, 0, 1, 2):
                for dc in (-2, -1, 0, 1, 2):
                    ad = abs(dr) + abs(dc)
                    if ad == 0 or ad > 2:
                        continue
                    rr = r + dr
                    cc = c + dc
                    if 0 <= rr < H and 0 <= cc < W:
                        j = rr * W + cc
                        if board[j] >= 0:
                            zn.append(j)
            zone[i] = tuple(zn)

    # ---- zobrist ----
    rng = random.Random(987654321987)
    z = [[0] * 5 for _ in range(N)]
    zd = [[0] * 5 for _ in range(N)]
    for i in range(N):
        if board[i] < 0:
            continue
        zi = z[i]
        for d in range(5):
            zi[d] = rng.getrandbits(64)
        zdi = zd[i]
        for d in range(1, 5):
            zdi[d] = zi[d] ^ zi[d - 1]
    zp = [[rng.getrandbits(64) for _ in range(N)] for _ in range(2)]
    zside = rng.getrandbits(64)

    tt = {}
    killers = [[-1, -1] for _ in range(256)]
    nodes = 0
    deadline = 0.0
    pondering = False

    total_dur = 0
    for v in board:
        if v > 0:
            total_dur += v
    wear_sum = 0
    move_cnt = 0

    def gen(p, other):
        res = []
        base = p * 4
        for d in range(4):
            ray = rays[base + d]
            if not ray:
                continue
            last = p
            worn = []
            for c in ray:
                if board[c] <= 0 or c == other:
                    break
                worn.append(last)
                last = c
            if last != p:
                res.append((d, last, worn))
        return res

    def mob(p, other):
        n = 0
        for c in nbr[p]:
            if board[c] > 0 and c != other:
                n += 1
        return n

    def compute_hash(sd):
        h = 0
        for i in range(N):
            v = board[i]
            if v >= 0:
                h ^= z[i][v]
        h ^= zp[0][pos[0]] ^ zp[1][pos[1]]
        if sd:
            h ^= zside
        return h

    def do_move(d, mover):
        nonlocal total_dur, wear_sum, move_cnt
        me = pos[mover]
        other = pos[1 - mover]
        ray = rays[me * 4 + d]
        last = me
        worn = []
        for c in ray:
            if board[c] <= 0 or c == other:
                break
            worn.append(last)
            last = c
        if last == me:
            return None
        for c in worn:
            board[c] -= 1
        total_dur -= len(worn)
        wear_sum += len(worn)
        move_cnt += 1
        pos[mover] = last
        return (worn, me)

    def negamax(depth, alpha, beta, me, opp, tr, h, ply, ext):
        nonlocal nodes
        nodes += 1
        if nodes & 255 == 0:
            if time.perf_counter() > deadline:
                raise TimeUp
            if pondering and conn.pending():
                raise TimeUp
        nm = 0
        dm = 0
        for c in nbr[me]:
            v = board[c]
            if v > 0 and c != opp:
                nm += 1
                dm += v
        if nm == 0:
            return -MATE + ply
        ent = tt.get(h)
        ttd = -1
        if ent is not None:
            ed, ef, ev, em = ent
            if ed >= depth:
                if ev > MATE_TH:
                    ev -= ply
                elif ev < -MATE_TH:
                    ev += ply
                if ef == 0:
                    return ev
                if ef == 1:
                    if ev >= beta:
                        return ev
                elif ev <= alpha:
                    return ev
            ttd = em
        nd = depth - 1
        if nm == 1 and ext < MAXEXT:
            nd = depth
            ext += 1
        if nd < 0:
            om = 0
            do = 0
            for c in nbr[opp]:
                v = board[c]
                if v > 0 and c != me:
                    om += 1
                    do += v
            zm = 0
            for c in zone[me]:
                v = board[c]
                if v > 0:
                    zm += v
            zo = 0
            for c in zone[opp]:
                v = board[c]
                if v > 0:
                    zo += v
            return (9 * (MOBV[nm] - MOBV[om]) + 4 * (dm - do)
                    + 4 * (zm - zo) + 3 * (board[me] - board[opp]) + 6)

        moves = gen(me, opp)
        kp = killers[ply]
        if len(moves) > 1:
            sc = []
            for mv in moves:
                d, np_, worn = mv
                s = 4 * board[np_] - 6 * len(worn)
                if d == ttd:
                    s += 1000000
                elif d == kp[0]:
                    s += 50000
                elif d == kp[1]:
                    s += 40000
                sc.append((s, d, np_, worn))
            sc.sort(reverse=True)
        else:
            mv = moves[0]
            sc = ((0, mv[0], mv[1], mv[2]),)
        zpt = zp[tr]
        hh0 = h ^ zside ^ zpt[me]
        bestv = -INF
        bestd = moves[0][0]
        oa = alpha
        for s, d, np_, worn in sc:
            hh = hh0 ^ zpt[np_]
            for c in worn:
                v = board[c]
                hh ^= zd[c][v]
                board[c] = v - 1
            v2 = -negamax(nd, -beta, -alpha, opp, np_, tr ^ 1, hh, ply + 1, ext)
            for c in worn:
                board[c] += 1
            if v2 > bestv:
                bestv = v2
                bestd = d
                if v2 > alpha:
                    alpha = v2
                    if alpha >= beta:
                        if kp[0] != d:
                            kp[1] = kp[0]
                            kp[0] = d
                        break
        if bestv > MATE_TH:
            sv = bestv + ply
        elif bestv < -MATE_TH:
            sv = bestv - ply
        else:
            sv = bestv
        if bestv <= oa:
            flag = 2
        elif bestv >= beta:
            flag = 1
        else:
            flag = 0
        if ent is None or ent[0] <= depth:
            tt[h] = (depth, flag, sv, bestd)
            if len(tt) > TT_LIMIT:
                tt.clear()
        return bestv

    def root_search(me, opp, tr, h, budget, maxdepth):
        nonlocal deadline
        snapshot = board[:]
        deadline = time.perf_counter() + budget
        moves = gen(me, opp)
        if not moves:
            return (-1, 0)
        if len(moves) == 1:
            return (moves[0][0], 0)
        zpt = zp[tr]
        hh0 = h ^ zside ^ zpt[me]
        # instant win?
        for d, np_, worn in moves:
            for c in worn:
                board[c] -= 1
            om = 0
            for c in nbr[opp]:
                if board[c] > 0 and c != np_:
                    om += 1
            for c in worn:
                board[c] += 1
            if om == 0:
                return (d, MATE - 1)
        best = moves[0][0]
        bestval = -INF
        scores = {}
        cb = None
        cv = -INF
        try:
            for depth in range(1, maxdepth + 1):
                alpha = -INF
                cb = None
                cv = -INF
                if scores:
                    ordered = sorted(moves, key=lambda m: -scores.get(m[0], -INF))
                else:
                    ordered = moves
                for d, np_, worn in ordered:
                    hh = hh0 ^ zpt[np_]
                    for c in worn:
                        v = board[c]
                        hh ^= zd[c][v]
                        board[c] = v - 1
                    v = -negamax(depth - 1, -INF, -alpha, opp, np_, tr ^ 1, hh, 1, 0)
                    for c in worn:
                        board[c] += 1
                    scores[d] = v
                    if v > cv:
                        cv = v
                        cb = d
                    if v > alpha:
                        alpha = v
                best = cb
                bestval = cv
                if cv >= MATE_TH or cv <= -MATE_TH:
                    break
                if time.perf_counter() > deadline:
                    break
        except TimeUp:
            board[:] = snapshot
            if cb is not None and cb != best and cv > bestval:
                best = cb
                bestval = cv
        except Exception:
            board[:] = snapshot
        return (best, bestval)

    def turn_fn(opp_move, ms_left):
        if opp_move != '-' and opp_move in DIRIDX:
            do_move(DIRIDX[opp_move], 1 - myidx)
        me = pos[myidx]
        opp = pos[1 - myidx]
        moves = gen(me, opp)
        if not moves:
            return 0
        if len(moves) == 1:
            d = moves[0][0]
            do_move(d, myidx)
            return d
        h = compute_hash(myidx)
        avg = (wear_sum / move_cnt) if move_cnt else 3.0
        if avg < 1.2:
            avg = 1.2
        est = total_dur / (2.0 * avg)
        if est < 2.0:
            est = 2.0
        tleft = ms_left / 1000.0
        budget = (tleft - 0.30) / est
        nm = mob(me, opp)
        om = mob(opp, me)
        if nm <= 2 or om <= 2:
            budget *= 1.7
        if budget > 1.5:
            budget = 1.5
        if budget < 0.01:
            budget = 0.01
        cap = tleft - 0.12
        if cap < 0.005:
            cap = 0.005
        if budget > cap:
            budget = cap
        d = -1
        try:
            d, val = root_search(me, opp, myidx, h, budget, 40)
        except Exception:
            d = -1
        legal = [m[0] for m in gen(me, opp)]
        if d not in legal:
            d = legal[0] if legal else 0
        if legal:
            do_move(d, myidx)
        return d

    def ponder_fn():
        nonlocal pondering, total_dur, wear_sum, move_cnt
        oppm = 1 - myidx
        try:
            if conn.pending():
                return
        except Exception:
            return
        moves = gen(pos[oppm], pos[myidx])
        if not moves:
            return
        # order opponent replies: most restrictive for us first
        ranked = []
        me0 = pos[myidx]
        for d, np_, worn in moves:
            for c in worn:
                board[c] -= 1
            mm = mob(me0, np_)
            for c in worn:
                board[c] += 1
            ranked.append((mm, d, np_, worn))
        ranked.sort(key=lambda t: t[0])
        saved = (total_dur, wear_sum, move_cnt)
        pondering = True
        try:
            for mm, d, np_, worn in ranked:
                if conn.pending():
                    break
                old = pos[oppm]
                for c in worn:
                    board[c] -= 1
                pos[oppm] = np_
                total_dur -= len(worn)
                try:
                    hh = compute_hash(myidx)
                    root_search(pos[myidx], pos[oppm], myidx, hh, 0.25, 30)
                except Exception:
                    pass
                finally:
                    for c in worn:
                        board[c] += 1
                    pos[oppm] = old
                    total_dur, wear_sum, move_cnt = saved
                if conn.pending():
                    break
        finally:
            pondering = False

    return SimpleNamespace(turn=turn_fn, ponder=ponder_fn)


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    if len(name) > 32:
        sys.exit(1)
    for ch in name:
        if ch not in ALLOWED:
            sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except OSError:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    conn = Conn(sock)
    try:
        conn.send(name)
    except OSError:
        sys.exit(1)

    eng = None
    while True:
        try:
            line = conn.readline()
        except OSError:
            break
        if line is None:
            break
        if not line:
            continue
        sp = line.split()
        if not sp:
            continue
        tag = sp[0]
        if tag == 'GAME':
            try:
                W = int(sp[2])
                H = int(sp[3])
                side = sp[4]
            except (IndexError, ValueError):
                continue
            rows = []
            ok = True
            for _ in range(H):
                rl = conn.readline()
                if rl is None:
                    ok = False
                    break
                parts = rl.split(' ', 1)
                rows.append(parts[1] if len(parts) > 1 else '')
            if not ok:
                break
            try:
                eng = make_engine(W, H, rows, conn, side)
            except Exception:
                eng = None
        elif tag == 'TURN':
            if eng is None:
                continue
            try:
                ms = int(sp[2])
            except (IndexError, ValueError):
                ms = 1000
            om = sp[1] if len(sp) > 1 else '-'
            try:
                d = eng.turn(om, ms)
            except Exception:
                d = 0
            try:
                conn.send('MOVE ' + DIRS[d])
            except OSError:
                break
            try:
                eng.ponder()
            except Exception:
                pass
        elif tag == 'RESULT':
            eng = None
        elif tag == 'TOURNAMENT_END':
            break
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
