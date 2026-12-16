# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude (Anthropic) — WhiteoutRows tournament client
import os
import sys
import time
import socket
import select

WIN = 100000
INF = 10 ** 9


class Timeout(Exception):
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
            d = self.sock.recv(65536)
            if not d:
                self.buf = buf
                raise ConnectionError('server closed')
            buf += d

    def pending(self):
        if self.buf:
            return True
        r, _, _ = select.select([self.sock], [], [], 0)
        return bool(r)


def make_engine(W, H):
    S = H + 1
    BOARD = 0
    BOTTOM = 0
    for c in range(W):
        BOARD |= ((1 << H) - 1) << (c * S)
        BOTTOM |= 1 << (c * S)
    COLMASK = [((1 << H) - 1) << (c * S) for c in range(W)]
    COLBIT = [1 << (c * S) for c in range(W)]
    TOP = BOTTOM << (H - 1)
    mid = (W - 1) * 0.5
    ORDER = sorted(range(W), key=lambda c: (abs(c - mid), c))
    COLORDER = [COLMASK[c] for c in ORDER]
    EVEN = 0
    ODD = 0
    for c in range(W):
        for r in range(H):
            if r & 1:
                ODD |= 1 << (c * S + r)
            else:
                EVEN |= 1 << (c * S + r)
    C3 = 0
    C5 = 0
    for c in range(W):
        if abs(c - mid) <= 1.01:
            C3 |= COLMASK[c]
        if abs(c - mid) <= 2.01:
            C5 |= COLMASK[c]
    PAIRS = []
    for dr, dc, d in ((1, 0, 1), (0, 1, S), (1, 1, S + 1), (-1, 1, S - 1)):
        ok = 0
        for c in range(W):
            for r in range(H):
                pts = []
                for k in range(4):
                    rr = r + dr * k
                    cc = c + dc * k
                    if 0 <= rr < H and 0 <= cc < W:
                        pts.append(cc * S + rr)
                    else:
                        break
                if len(pts) == 4:
                    for k in range(3):
                        ok |= 1 << pts[k]
        PAIRS.append((d, ok))
    CENTERW = [1.0 + 0.25 * (1.0 - abs(c - mid) / max(mid, 1.0)) for c in range(W)]

    tt = {}
    nodes = 0
    deadline = 0.0
    pollfn = None

    def winning_spots(pos, mask):
        r = (pos << 1) & (pos << 2) & (pos << 3)
        p = (pos << S) & (pos << (2 * S))
        r |= p & (pos << (3 * S))
        r |= p & (pos >> S)
        p = (pos >> S) & (pos >> (2 * S))
        r |= p & (pos << S)
        r |= p & (pos >> (3 * S))
        d = S - 1
        p = (pos << d) & (pos << (2 * d))
        r |= p & (pos << (3 * d))
        r |= p & (pos >> d)
        p = (pos >> d) & (pos >> (2 * d))
        r |= p & (pos << d)
        r |= p & (pos >> (3 * d))
        d = S + 1
        p = (pos << d) & (pos << (2 * d))
        r |= p & (pos << (3 * d))
        r |= p & (pos >> d)
        p = (pos >> d) & (pos >> (2 * d))
        r |= p & (pos << d)
        r |= p & (pos >> (3 * d))
        return r & (BOARD ^ mask)

    def alignment(pos):
        m = pos & (pos >> 1)
        if m & (m >> 2):
            return True
        m = pos & (pos >> S)
        if m & (m >> (2 * S)):
            return True
        m = pos & (pos >> (S - 1))
        if m & (m >> (2 * (S - 1))):
            return True
        m = pos & (pos >> (S + 1))
        if m & (m >> (2 * (S + 1))):
            return True
        return False

    def evaluate(pos, mask, poss, myw, ow):
        if myw & poss:
            return WIN - 1
        oi = ow & poss
        if oi & (oi - 1):
            return -(WIN - 2)
        opp = pos ^ mask
        s = 0
        if oi:
            s -= 110
        mt = myw & ~poss
        ot = ow & ~poss
        if mask.bit_count() & 1:
            good = ODD
            bad = EVEN
        else:
            good = EVEN
            bad = ODD
        s += 26 * (mt & good).bit_count() + 8 * (mt & bad).bit_count()
        s -= 26 * (ot & bad).bit_count() + 8 * (ot & good).bit_count()
        s += 5 * ((pos & C3).bit_count() - (opp & C3).bit_count())
        s += 2 * ((pos & C5).bit_count() - (opp & C5).bit_count())
        for d, ok in PAIRS:
            s += 3 * ((pos & (pos >> d) & ok).bit_count()
                      - (opp & (opp >> d) & ok).bit_count())
        return s

    def negamax(pos, mask, alpha, beta, depth):
        nonlocal nodes
        nodes += 1
        if (nodes & 511) == 0:
            if time.monotonic() > deadline:
                raise Timeout
            if pollfn is not None and pollfn():
                raise Timeout
        poss = (mask + BOTTOM) & BOARD
        if not poss:
            return 0
        myw = winning_spots(pos, mask)
        if myw & poss:
            return WIN - 1
        opp = pos ^ mask
        ow = winning_spots(opp, mask)
        forced = poss & ow
        if forced:
            if forced & (forced - 1):
                return -(WIN - 2)
            cand = forced
        else:
            cand = poss
        cand &= ~(ow >> 1)
        if not cand:
            return -(WIN - 2)
        if depth <= 0:
            return evaluate(pos, mask, poss, myw, ow)
        key = pos + mask
        e = tt.get(key)
        best = 0
        if e is not None:
            ed, ef, evl, em = e
            if ed >= depth:
                if ef == 0:
                    return evl
                if ef == 1 and evl >= beta:
                    return evl
                if ef == 2 and evl <= alpha:
                    return evl
            best = em
        a0 = alpha
        hi = []
        lo = []
        tm = myw >> 1
        for cm in COLORDER:
            x = cand & cm
            if x and x != best:
                if x & tm:
                    hi.append(x)
                else:
                    lo.append(x)
        if best and (cand & best):
            hi.insert(0, best)
        hi.extend(lo)
        bestv = -INF
        bestm = 0
        for b in hi:
            v = -negamax(opp, mask | b, -beta, -alpha, depth - 1)
            if v > bestv:
                bestv = v
                bestm = b
            if v > alpha:
                alpha = v
            if alpha >= beta:
                break
        if bestv <= a0:
            flag = 2
        elif bestv >= beta:
            flag = 1
        else:
            flag = 0
        if len(tt) > 350000:
            tt.clear()
        tt[key] = (depth, flag, bestv, bestm)
        return bestv

    def root_search(pos, mask, moves, depth, hint):
        res = {}
        opp = pos ^ mask
        if hint:
            moves = sorted(moves, key=lambda b: -hint.get(b, -INF))
        for b in moves:
            if alignment(pos | b):
                v = WIN - 1
            else:
                v = -negamax(opp, mask | b, -INF, INF, depth - 1)
            res[b] = v
        return res

    def set_clock(dl, pf):
        nonlocal deadline, pollfn
        deadline = dl
        pollfn = pf

    class E:
        pass

    e = E()
    e.W = W
    e.H = H
    e.S = S
    e.BOARD = BOARD
    e.BOTTOM = BOTTOM
    e.TOP = TOP
    e.COLMASK = COLMASK
    e.COLBIT = COLBIT
    e.ORDER = ORDER
    e.CENTERW = CENTERW
    e.winning_spots = winning_spots
    e.alignment = alignment
    e.evaluate = evaluate
    e.negamax = negamax
    e.root = root_search
    e.set_clock = set_clock
    e.tt = tt
    return e


def analyze(eng, me, oppk, maskk, heights, has_hidden, lastbit, deadline,
            pollfn=None, pinned=None, banned=frozenset(), warm=None):
    eng.set_clock(deadline, pollfn)
    W = eng.W
    H = eng.H
    S = eng.S
    BOARD = eng.BOARD
    BOTTOM = eng.BOTTOM
    COLMASK = eng.COLMASK
    COLBIT = eng.COLBIT
    ws = eng.winning_spots
    align = eng.alignment
    ev = eng.evaluate

    hyps = []
    if not has_hidden:
        hyps.append((-1, 0, maskk, oppk, 1.0))
    else:
        raw = []
        for c in range(W):
            hc = heights[c]
            if hc >= H:
                continue
            if pinned is not None and c != pinned:
                continue
            b = 1 << (c * S + hc)
            raw.append((c, b, maskk | b, oppk | b))
        filt = [x for x in raw if (not align(x[3])) and x[2] != BOARD]
        if not filt:
            filt = raw
        if not filt:
            filt = [(-1, 0, maskk, oppk)]
        if lastbit:
            pm = maskk ^ lastbit
            pme = me ^ lastbit
            vis = ws(pme, pm) & ((pm + BOTTOM) & BOARD)
        else:
            vis = 0
        tot = 0.0
        tmp = []
        for (c, b, m2, o2) in filt:
            w = 1.0
            if b & vis:
                w *= 5.0
            p2 = (m2 + BOTTOM) & BOARD
            n = (ws(o2, m2) & p2).bit_count()
            w *= 1.0 + 1.3 * n
            if ws(me, m2) & p2:
                w *= 0.45
            if c >= 0:
                w *= eng.CENTERW[c]
            tot += w
            tmp.append((c, b, m2, o2, w))
        for (c, b, m2, o2, w) in tmp:
            hyps.append((c, b, m2, o2, w / tot))

    nh = len(hyps)
    val = [dict() for _ in range(nh)]
    thr = [dict() for _ in range(nh)]
    miss = [dict() for _ in range(nh)]
    winw = [0.0] * W
    unsafew = [0.0] * W
    fullw = [0.0] * W

    for i in range(nh):
        hc, bh, m2, o2, w = hyps[i]
        poss = (m2 + BOTTOM) & BOARD
        vi = val[i]
        ti = thr[i]
        mi = miss[i]
        for c in range(W):
            if c in banned or heights[c] >= H:
                continue
            mb = poss & COLMASK[c]
            if not mb:
                fullw[c] += w
                continue
            nm = m2 | mb
            if align(me | mb):
                vi[c] = 1.0
                winw[c] += w
                ti[c] = 0
                continue
            op = (nm + BOTTOM) & BOARD
            owf = ws(o2, nm)
            owin = owf & op
            if owin:
                if owin & ~COLMASK[c]:
                    vi[c] = -1.0
                else:
                    vi[c] = -0.78
                    mi[c] = True
                unsafew[c] += w
                continue
            mywf = ws(me | mb, nm)
            t = mywf & op
            ti[c] = t
            if t & (t - 1):
                vi[c] = 0.97
            else:
                sc = -ev(o2, nm, op, owf, mywf)
                if sc > 50000:
                    vi[c] = 0.97
                elif sc < -50000:
                    vi[c] = -0.97
                else:
                    v = sc / 400.0
                    if v > 0.85:
                        v = 0.85
                    elif v < -0.85:
                        v = -0.85
                    vi[c] = v

    def combine():
        cb = {}
        for c in range(W):
            if c in banned or heights[c] >= H:
                continue
            tw = 0.0
            s = 0.0
            for i in range(nh):
                v = val[i].get(c)
                if v is None:
                    continue
                tw += hyps[i][4]
                s += hyps[i][4] * v
            if tw > 1e-9:
                cb[c] = s / tw
        return cb

    comb = combine()
    cols = list(comb.keys())
    if not cols:
        return {}, hyps, []
    if len(cols) == 1:
        return comb, hyps, cols
    for c in cols:
        if winw[c] > 0.999:
            return {c: 2.0}, hyps, [c]

    rank_src = comb
    if warm:
        rank_src = dict(comb)
        for c in cols:
            if c in warm:
                rank_src[c] = 0.5 * comb[c] + 0.5 * warm[c]
    ranked = sorted(cols, key=lambda c: -rank_src[c])
    keep = ranked[:6]
    for c in cols:
        if c in keep:
            continue
        if winw[c] > 0.15 or (winw[c] > 0 and unsafew[c] == 0):
            keep.append(c)

    order_i = sorted(range(nh), key=lambda i: -hyps[i][4])
    stones = maskk.bit_count()
    K = 3
    if stones < 6:
        K = 2
    topk = order_i[:min(K, nh)]

    mbmaps = {}
    for i in topk:
        m2 = hyps[i][2]
        d = {}
        for c in keep:
            b = (m2 + COLBIT[c]) & COLMASK[c]
            if b:
                d[c] = b
        mbmaps[i] = d

    hints = {}
    for i in topk:
        if warm:
            hints[i] = {mbmaps[i][c]: warm[c] for c in mbmaps[i] if c in warm}
        else:
            hints[i] = {}

    deep = {}
    depth = 2
    lastcost = 0.0
    while depth <= 14:
        now = time.monotonic()
        if now >= deadline:
            break
        if depth > 2 and lastcost > 0 and now + lastcost * 2.5 > deadline:
            break
        ok = True
        for i in topk:
            if time.monotonic() >= deadline:
                ok = False
                break
            d = mbmaps[i]
            if not d:
                continue
            try:
                sc = eng.root(me, hyps[i][2], list(d.values()), depth, hints[i])
            except Timeout:
                ok = False
                break
            deep[i] = sc
            hints[i] = sc
        if not ok:
            break
        lastcost = time.monotonic() - now
        depth += 1

    for i, sc in deep.items():
        for c, b in mbmaps[i].items():
            s = sc.get(b)
            if s is None:
                continue
            if s > 50000:
                v = 1.0 - (WIN - s) * 0.0004
            elif s < -50000:
                v = -1.0 + (WIN + s) * 0.0004
            else:
                v = s / 400.0
                if v > 0.85:
                    v = 0.85
                elif v < -0.85:
                    v = -0.85
            if miss[i].get(c) and v < -0.78:
                v = -0.78
            val[i][c] = v

    comb = combine()
    for c in list(comb.keys()):
        if c not in keep:
            continue
        if unsafew[c] > 0:
            continue
        bonus = 0.0
        for i in range(nh):
            t = thr[i].get(c, 0)
            if not t or (t & (t - 1)):
                continue
            nany = 0
            nt = 0
            for c2, t2 in thr[i].items():
                if t2:
                    nany += 1
                    if t2 & t:
                        nt += 1
            if nany == 0:
                continue
            p = nt / nany
            if p < 0.30:
                p = 0.30
            bonus += hyps[i][4] * 0.40 * (1.0 - p)
        comb[c] += bonus
    for c in comb:
        comb[c] -= 0.03 * fullw[c]
        if comb[c] > 0.995:
            comb[c] = 0.995
    return comb, hyps, keep


class Game:
    def __init__(self, W, H, side):
        self.W = W
        self.H = H
        self.side = side
        self.other = 'B' if side == 'A' else 'A'
        self.eng = make_engine(W, H)
        self.history = []
        self.full_cols = set()
        self.pinned = None
        self.over = False
        self.ended_guess = False
        self.ponder_cache = {}
        self.last_info = None
        self.has_hidden = False
        self.me = 0
        self.oppk = 0
        self.maskk = 0
        self.heights = [0] * W
        self.lastbit = 0

    def apply_reveal(self, rev):
        self.pinned = None
        if rev != '-':
            try:
                c = int(rev)
            except ValueError:
                return
            if 0 <= c < self.W:
                idx = len(self.history) - 1
                if idx < 0:
                    idx = 0
                self.history.insert(idx, (self.other, c))

    def rebuild(self):
        S = self.eng.S
        heights = [0] * self.W
        me = 0
        op = 0
        last = 0
        hist = self.history
        n = len(hist)
        for i in range(n):
            owner, c = hist[i]
            b = 1 << (c * S + heights[c])
            heights[c] += 1
            if owner == self.side:
                me |= b
            else:
                op |= b
            if i == n - 1 and owner == self.side:
                last = b
        self.me = me
        self.oppk = op
        self.maskk = me | op
        self.heights = heights
        self.lastbit = last
        self.has_hidden = not (self.side == 'A' and n == 0)

    def legal_cols(self):
        return [c for c in self.eng.ORDER
                if self.heights[c] < self.H and c not in self.full_cols]


def ponder(game, conn):
    if game.over or game.ended_guess:
        return
    info = game.last_info
    if not info:
        return
    hyps, chosen = info
    if not hyps:
        return
    eng = game.eng
    idx = sorted(range(len(hyps)), key=lambda i: -hyps[i][4])[:2]
    cache = {}
    t_end = time.monotonic() + 2.4
    banned = frozenset(game.full_cols)
    for i in idx:
        if conn.pending():
            break
        now = time.monotonic()
        if now >= t_end:
            break
        hc, bh, m2, o2, w = hyps[i]
        cb = (m2 + eng.COLBIT[chosen]) & eng.COLMASK[chosen]
        if not cb:
            continue
        nme = game.me | cb
        if eng.alignment(nme):
            continue
        nm = m2 | cb
        if nm == eng.BOARD:
            continue
        hh = list(game.heights)
        if hc >= 0:
            hh[hc] += 1
        hh[chosen] += 1
        dl = min(t_end, now + 1.1)
        try:
            comb, _, _ = analyze(eng, nme, o2, nm, hh, True, cb, dl,
                                 conn.pending, None, banned, None)
        except Exception:
            continue
        if hc >= 0 and comb:
            cache[hc] = (nm, nme, o2, comb)
    game.ponder_cache = cache


def handle_turn(game, conn, rev, ms):
    t0 = time.monotonic()
    game.apply_reveal(rev)
    game.rebuild()
    game.ended_guess = False
    eng = game.eng
    W = game.W
    H = game.H
    warm = None
    if rev != '-':
        try:
            rc = int(rev)
        except ValueError:
            rc = -1
        ent = game.ponder_cache.get(rc)
        if ent and ent[0] == game.maskk and ent[1] == game.me and ent[2] == game.oppk:
            warm = ent[3]
    game.ponder_cache = {}

    if not game.history:
        col = eng.ORDER[0]
        if col in game.full_cols or game.heights[col] >= H:
            lc = game.legal_cols()
            col = lc[0] if lc else 0
        hyps = []
    else:
        stones = game.maskk.bit_count()
        empties = W * H - stones - (1 if game.has_hidden else 0)
        if empties < 0:
            empties = 0
        est = max(3.0, empties * 0.30)
        avail = ms - 350.0
        alloc = avail / (est + 2.0)
        if alloc > 1600.0:
            alloc = 1600.0
        if alloc < 30.0:
            alloc = 30.0
        if warm:
            alloc = min(alloc, 420.0)
        hard = t0 + max(0.02, (ms - 220.0) / 1000.0)
        deadline = min(t0 + alloc / 1000.0, hard)
        col = None
        hyps = []
        banned = frozenset(game.full_cols)
        try:
            comb, hyps, keep = analyze(eng, game.me, game.oppk, game.maskk,
                                       game.heights, game.has_hidden,
                                       game.lastbit, deadline, None,
                                       game.pinned, banned, warm)
            if comb:
                col = max(comb, key=comb.get)
        except Exception:
            col = None
        if col is None:
            lc = game.legal_cols()
            if not lc:
                lc = [c for c in range(W) if c not in game.full_cols]
            col = lc[0] if lc else 0
        game._hard = hard

    hard = getattr(game, '_hard', t0 + max(0.02, (ms - 220.0) / 1000.0))
    while True:
        conn.send('DROP %d' % col)
        resp = conn.readline()
        if resp.startswith('LANDED'):
            try:
                r = int(resp.split()[1])
            except Exception:
                r = game.heights[col]
            game.history.append((game.side, col))
            game.last_info = (hyps, col)
            bit = 1 << (col * eng.S + r)
            if eng.alignment(game.me | bit):
                game.ended_guess = True
            total = len(game.history) + (1 if game.has_hidden else 0)
            if total >= W * H:
                game.ended_guess = True
            return
        elif resp == 'FULL':
            game.full_cols.add(col)
            game.pinned = col
            lc = [c for c in game.legal_cols()]
            if not lc:
                lc = [c for c in range(W) if c not in game.full_cols]
            if not lc:
                col = 0
                continue
            nd = min(hard, time.monotonic() + 0.30)
            col2 = None
            try:
                comb, hyps, keep = analyze(eng, game.me, game.oppk, game.maskk,
                                           game.heights, game.has_hidden,
                                           game.lastbit, nd, None,
                                           game.pinned,
                                           frozenset(game.full_cols), None)
                if comb:
                    col2 = max(comb, key=comb.get)
            except Exception:
                col2 = None
            if col2 is None or col2 in game.full_cols:
                col2 = lc[0]
            col = col2
            continue
        elif resp.startswith('RESULT'):
            for _ in range(H):
                conn.readline()
            game.over = True
            return
        else:
            game.over = True
            return


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except OSError:
        sys.exit(2)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    conn = Conn(sock)
    try:
        conn.send(name)
    except OSError:
        sys.exit(3)
    game = None
    while True:
        try:
            line = conn.readline()
        except (ConnectionError, OSError):
            break
        if not line:
            continue
        parts = line.split(' ')
        cmd = parts[0]
        if cmd == 'GAME':
            try:
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
            except Exception:
                continue
            game = Game(W, H, side)
        elif cmd == 'TURN':
            if game is None or game.over:
                continue
            try:
                ms = int(parts[2])
            except Exception:
                ms = 20000
            try:
                handle_turn(game, conn, parts[1], ms)
            except (ConnectionError, OSError):
                break
            except Exception:
                try:
                    lc = game.legal_cols()
                    c = lc[0] if lc else 0
                    conn.send('DROP %d' % c)
                    conn.readline()
                except Exception:
                    break
            try:
                ponder(game, conn)
            except Exception:
                pass
        elif cmd == 'RESULT':
            if game is not None:
                for _ in range(game.H):
                    try:
                        conn.readline()
                    except (ConnectionError, OSError):
                        break
                game.over = True
        elif cmd == 'TOURNAMENT_END':
            break
        elif cmd == 'ROW':
            pass
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
