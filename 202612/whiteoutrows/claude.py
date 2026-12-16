# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import time
import random
import math

INF = 10 ** 9
WIN = 100000
WIN_T = WIN - 2000
bc = int.bit_count


class TimeUp(Exception):
    pass


class Engine:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        H1 = H + 1
        BOTTOM = 0
        BOARD = 0
        COL = []
        for c in range(W):
            BOTTOM |= 1 << (c * H1)
            cm = ((1 << H) - 1) << (c * H1)
            COL.append(cm)
            BOARD |= cm
        cnt = {}
        wins = {}
        for c in range(W):
            for r in range(H):
                b = 1 << (c * H1 + r)
                cnt[b] = 0
                wins[b] = []
        for c in range(W):
            for r in range(H):
                for dc, dr in ((1, 0), (0, 1), (1, 1), (1, -1)):
                    ec = c + 3 * dc
                    er = r + 3 * dr
                    if 0 <= ec < W and 0 <= er < H:
                        bits = [1 << ((c + i * dc) * H1 + r + i * dr) for i in range(4)]
                        m = bits[0] | bits[1] | bits[2] | bits[3]
                        for b in bits:
                            cnt[b] += 1
                            wins[b].append(m)
        GA = 0
        GB = 0
        if H % 2 == 0:
            for c in range(W):
                for r in range(H):
                    b = 1 << (c * H1 + r)
                    if r % 2 == 0:
                        GA |= b
                    else:
                        GB |= b
        GOOD = (GA, GB)
        order = sorted(range(W), key=lambda c: (abs(2 * c - (W - 1)), c))
        ORDER = tuple(COL[c] for c in order)
        TAB = cnt

        S1, S2, S3 = H1, 2 * H1, 3 * H1
        D1, D2, D3 = H, 2 * H, 3 * H
        E1, E2, E3 = H + 2, 2 * (H + 2), 3 * (H + 2)

        def winmask(p):
            r = (p << 1) & (p << 2) & (p << 3)
            a = p << S1
            b = p >> S1
            q = a & (p << S2)
            r |= q & (p << S3)
            r |= q & b
            q = b & (p >> S2)
            r |= q & a
            r |= q & (p >> S3)
            a = p << D1
            b = p >> D1
            q = a & (p << D2)
            r |= q & (p << D3)
            r |= q & b
            q = b & (p >> D2)
            r |= q & a
            r |= q & (p >> D3)
            a = p << E1
            b = p >> E1
            q = a & (p << E2)
            r |= q & (p << E3)
            r |= q & b
            q = b & (p >> E2)
            r |= q & a
            r |= q & (p >> E3)
            return r & BOARD

        def has_four(p):
            m = p & (p >> S1)
            if m & (m >> S2):
                return True
            m = p & (p >> D1)
            if m & (m >> D2):
                return True
            m = p & (p >> E1)
            if m & (m >> E2):
                return True
            m = p & (p >> 1)
            if m & (m >> 2):
                return True
            return False

        def psum(p):
            s = 0
            while p:
                b = p & -p
                s += TAB[b]
                p ^= b
            return s

        tt = {}
        ctl = [0, 0.0]
        now = time.perf_counter
        TW, TG, ST, TP = 24, 8, 30, 10

        def negamax(cur, oth, depth, alpha, beta, ps, side):
            n = ctl[0] + 1
            ctl[0] = n
            if not (n & 255) and now() > ctl[1]:
                raise TimeUp()
            occ = cur | oth
            play = (occ + BOTTOM) & BOARD
            if not play:
                return 0
            cw = winmask(cur)
            if cw & play:
                return WIN + depth
            ow = winmask(oth) & ~occ
            f = ow & play
            if f:
                if (f & (f - 1)) or ((f << 1) & ow):
                    return -(WIN + depth - 1)
                return -negamax(oth, cur | f, depth, -beta, -alpha, -(ps + TAB[f]), 1 - side)
            if depth <= 0:
                cwa = cw & ~occ
                up = play << 1
                return (ps + TW * (bc(cwa) - bc(ow))
                        + TG * (bc(cwa & GOOD[side]) - bc(ow & GOOD[1 - side]))
                        + ST * (bc(cwa & (cwa >> 1)) - bc(ow & (ow >> 1)))
                        + TP * (bc(cwa & up) - bc(ow & up)))
            moves = play & ~(ow >> 1)
            if not moves:
                return -(WIN + depth - 2)
            key = (cur, oth)
            ent = tt.get(key)
            if ent is not None and ent[0] == depth:
                fl = ent[1]
                v = ent[2]
                if fl == 0:
                    return v
                if fl == 1:
                    if v > alpha:
                        alpha = v
                else:
                    if v < beta:
                        beta = v
                if alpha >= beta:
                    return v
            a0 = alpha
            best = -INF
            d1 = depth - 1
            s1 = 1 - side
            for cm in ORDER:
                mv = moves & cm
                if mv:
                    v = -negamax(oth, cur | mv, d1, -beta, -alpha, -(ps + TAB[mv]), s1)
                    if v > best:
                        best = v
                        if v > alpha:
                            alpha = v
                            if alpha >= beta:
                                break
            if best >= beta:
                flag = 1
            elif best <= a0:
                flag = 2
            else:
                flag = 0
            tt[key] = (depth, flag, best)
            return best

        self.BOTTOM = BOTTOM
        self.BOARD = BOARD
        self.COL = COL
        self.TAB = TAB
        self.WINDOWS = wins
        self.winmask = winmask
        self.has_four = has_four
        self.psum = psum
        self.negamax = negamax
        self.tt = tt
        self.ctl = ctl


_ENGINES = {}


def get_engine(W, H):
    k = (W, H)
    e = _ENGINES.get(k)
    if e is None:
        e = Engine(W, H)
        _ENGINES[k] = e
    return e


class GameState:
    def __init__(self, W, H, side):
        self.W = W
        self.H = H
        self.side = side
        self.eng = get_engine(W, H)
        self.my = 0
        self.opp = 0
        self.hs = [0] * W
        self.full = set()
        self.last = 0
        self.turn = 0
        self.discovered = False
        self.attempt = None


def norm(v):
    if v >= WIN_T:
        return 0.95
    if v <= -WIN_T:
        return -0.95
    x = v / 300.0
    if x > 0.8:
        return 0.8
    if x < -0.8:
        return -0.8
    return x


AGG = 0.6
ATT = (0.25, 1.0, 2.5, 6.0, 6.0)
BLK = (0.0, 0.5, 2.0, 5.0, 5.0)
TEMP = 1.3


def ent_value(e):
    if e[0] is not None:
        return e[0]
    pos = e[4]
    if pos <= -0.9:
        rest = pos
    else:
        rest = pos + e[2]
        if rest > 0.95:
            rest = 0.95
        elif rest < -0.9:
            rest = -0.9
        d = AGG * e[3]
        rest -= d * (1.0 + rest)
    pw = e[1]
    return pw + (1.0 - pw) * rest


class Bot:
    def __init__(self):
        self.g = None
        self.init_stats = {'vis': (4.0, 0.6), 'hid': (1.2, 1.2)}
        self.stats = {k: list(v) for k, v in self.init_stats.items()}
        self.rng = random.Random()

    def q(self, typ):
        b, u = self.stats[typ]
        x = b / (b + u)
        if typ == 'vis':
            return min(0.97, max(0.3, x))
        return min(0.9, max(0.08, x))

    def new_game(self, W, H, side):
        for k in self.stats:
            ib, iu = self.init_stats[k]
            s = self.stats[k]
            s[0] = ib + (s[0] - ib) * 0.9
            s[1] = iu + (s[1] - iu) * 0.9
        self.g = GameState(W, H, side)

    # ------------------------------------------------------------ helpers
    def fallback(self):
        g = self.g
        W = g.W
        legal = [c for c in range(W) if g.hs[c] < g.H and c not in g.full]
        if not legal:
            legal = [c for c in range(W) if c not in g.full]
        if not legal:
            return 0
        return min(legal, key=lambda c: (abs(2 * c - (W - 1)), c))

    def quick_move(self):
        g = self.g
        eng = g.eng
        H1 = g.H + 1
        W = g.W
        legal = [c for c in range(W) if g.hs[c] < g.H and c not in g.full]
        if not legal:
            return self.fallback()
        wm = eng.winmask(g.my)
        wo = eng.winmask(g.opp)
        for c in legal:
            if (1 << (c * H1 + g.hs[c])) & wm:
                return c
        for c in legal:
            if (1 << (c * H1 + g.hs[c])) & wo:
                return c
        return min(legal, key=lambda c: (abs(2 * c - (W - 1)), c))

    def note_attempt(self, m, record):
        g = self.g
        g.attempt = None
        if not record:
            return
        try:
            eng = g.eng
            H1 = g.H + 1
            if g.hs[m] >= g.H:
                return
            cellK = 1 << (m * H1 + g.hs[m])
            if cellK & eng.winmask(g.my):
                last = g.last
                myV = g.my & ~last
                visible = bool(cellK & eng.winmask(myV))
                if last and cellK == (last << 1):
                    visible = False
                g.attempt = (m, 'vis' if visible else 'hid', g.hs[m])
        except Exception:
            g.attempt = None

    def landed(self, col, r):
        g = self.g
        H1 = g.H + 1
        if r < 0:
            r = 0
        if r >= g.H:
            r = g.H - 1
        exp = g.hs[col]
        if g.attempt is not None and g.attempt[0] == col:
            st = self.stats[g.attempt[1]]
            if r == g.attempt[2]:
                st[1] += 1.0
            elif r > g.attempt[2]:
                st[0] += 1.0
        g.attempt = None
        if r > exp:
            for rr in range(exp, r):
                g.opp |= 1 << (col * H1 + rr)
            g.discovered = True
        b = 1 << (col * H1 + r)
        g.my |= b
        g.opp &= ~b
        if r + 1 > g.hs[col]:
            g.hs[col] = r + 1
        g.last = b

    def on_full(self, col, hidden_exists):
        g = self.g
        H1 = g.H + 1
        g.full.add(col)
        if g.hs[col] < g.H:
            for rr in range(g.hs[col], g.H):
                g.opp |= 1 << (col * H1 + rr)
            if hidden_exists:
                g.discovered = True
            g.hs[col] = g.H
        g.attempt = None

    # ------------------------------------------------------------ opponent model
    def prior(self, hyps):
        g = self.g
        eng = g.eng
        H1 = g.H + 1
        hs = g.hs
        winmask = eng.winmask
        has_four = eng.has_four
        BOTTOM = eng.BOTTOM
        BOARD = eng.BOARD
        COL = eng.COL
        WINDOWS = eng.WINDOWS
        my = g.my
        opp = g.opp
        last = g.last
        occ = my | opp
        myV = my & ~last
        occV = occ & ~last
        playV = (occV + BOTTOM) & BOARD
        wm_opp = winmask(opp)
        wm_myV = winmask(myV)
        wm_my = winmask(my)
        qv = self.q('vis')
        qh = self.q('hid')
        n = len(hyps)
        sc = [None] * n
        f_att = []
        f_vis = []
        f_hid = []
        f_gap = []
        pre_opp = wm_opp & playV
        for i, h in enumerate(hyps):
            cellK = 1 << (h * H1 + hs[h])
            if has_four(opp | cellK):
                continue
            v = last if (last & COL[h]) else cellK
            s = 0.0
            for wmk in WINDOWS[v]:
                a = wmk & opp
                b = wmk & myV
                if not b:
                    s += ATT[bc(a)]
                if not a:
                    s += BLK[bc(b)]
            o2 = opp | v
            wo2 = winmask(o2)
            nt = wo2 & ((occV | v) + BOTTOM) & ~pre_opp
            if nt:
                s += 3.5
                if (nt & (nt - 1)) or ((nt << 1) & wo2):
                    s += 2.5
            up = (v << 1) & BOARD
            if up & wm_myV:
                s -= 2.0
                f_gap.append(i)
            sc[i] = s
            if v & wm_opp:
                f_att.append(i)
            elif v & wm_myV:
                f_vis.append(i)
            elif cellK & wm_my:
                f_hid.append(i)
        valid = [s for s in sc if s is not None]
        if not valid:
            return [1.0 / n] * n
        mx = max(valid)
        w = [math.exp((s - mx) / TEMP) if s is not None else 0.0 for s in sc]
        tot = sum(w)
        k = len(valid)
        p = [(0.88 * w[i] / tot + 0.12 / k) if sc[i] is not None else 0.0 for i in range(n)]

        def force(i, qq):
            if p[i] < qq:
                r = 1.0 - p[i]
                if r > 1e-12:
                    f = (1.0 - qq) / r
                    for j in range(n):
                        p[j] *= f
                    p[i] = qq

        for i in f_gap:
            force(i, 0.5 * qh / len(f_gap))
        for i in f_hid:
            force(i, qh / len(f_hid))
        for i in f_vis:
            force(i, qv / len(f_vis))
        for i in f_att:
            force(i, 0.92 / len(f_att))
        tot = sum(p)
        if tot <= 0:
            return [1.0 / n] * n
        return [x / tot for x in p]

    # ------------------------------------------------------------ decision
    def decide(self, hidden, budget, record):
        g = self.g
        eng = g.eng
        W = g.W
        H = g.H
        H1 = H + 1
        winmask = eng.winmask
        negamax = eng.negamax
        BOTTOM = eng.BOTTOM
        BOARD = eng.BOARD
        COL = eng.COL
        TAB = eng.TAB
        ctl = eng.ctl
        my = g.my
        opp = g.opp
        occ = my | opp
        hs = g.hs
        legal = [c for c in range(W) if hs[c] < H and c not in g.full]
        if not legal:
            return self.fallback()
        if len(legal) == 1:
            self.note_attempt(legal[0], record)
            return legal[0]
        if g.turn == 1 and occ == 0:
            if W % 2 == 0:
                cands = [W // 2 - 1, W // 2]
            else:
                ctr = W // 2
                cands = [ctr] if g.side == 'A' else [ctr - 1, ctr + 1]
            cands = [c for c in cands if c in legal]
            if cands:
                return self.rng.choice(cands)
        t0 = time.perf_counter()
        if hidden:
            hyps = [c for c in range(W) if hs[c] < H]
            pri = self.prior(hyps)
            hp = [(h, p) for h, p in zip(hyps, pri) if p > 1e-9]
            if not hp:
                hp = [(None, 1.0)]
        else:
            hp = [(None, 1.0)]
        qv = self.q('vis')
        qh = self.q('hid')
        oside = 1 if g.side == 'A' else 0
        eng.tt.clear()
        ctl[1] = t0 + 1e9
        psmy = eng.psum(my)
        rows = []
        for h, p in hp:
            hb = 0 if h is None else (1 << (h * H1 + hs[h]))
            opp_h = opp | hb
            occ_h = occ | hb
            play_h = (occ_h + BOTTOM) & BOARD
            ow_h = winmask(opp_h) & ~occ_h
            mw_h = winmask(my) & ~occ_h
            base_ps = eng.psum(opp_h) - psmy
            myvis = mw_h & play_h
            ents = {}
            fullm = []
            pre = []
            D0 = 0
            nopt0 = 0
            for m in legal:
                cell = play_h & COL[m]
                if not cell:
                    fullm.append(m)
                    continue
                if cell & mw_h:
                    ents[m] = [1.0]
                    continue
                my2 = my | cell
                occ2 = occ_h | cell
                play2 = (occ2 + BOTTOM) & BOARD
                mw2 = winmask(my2) & ~occ2
                mi = mw2 & play2
                vis = mi & myvis
                hid = mi ^ vis
                if hid:
                    if (hid & (hid - 1)) or (hid & (mw2 >> 1)):
                        D0 |= cell
                    else:
                        nopt0 += 1
                pre.append((m, cell, my2, occ2, play2, mw2, mi, vis, hid))
            qh_eff = qh if nopt0 <= 1 else qh * 2.0 / (nopt0 + 1)
            for (m, cell, my2, occ2, play2, mw2, mi, vis, hid) in pre:
                if not mi:
                    pwin = 0.0
                else:
                    cnt_v = bc(vis)
                    cnt_h = bc(hid)
                    unst = mi & (mw2 >> 1)
                    if cnt_v >= 2:
                        pwin = 0.97
                    elif cnt_v == 1:
                        if (vis & unst) or cnt_h >= 1:
                            pwin = 0.93
                        else:
                            pwin = 1.0 - qv
                    elif cnt_h >= 2 or (hid & unst):
                        pwin = 0.95
                    else:
                        pwin = 1.0 - qh_eff
                oi = ow_h & play2
                if oi:
                    if oi & play_h:
                        ents[m] = [-0.97 + 0.02 * pwin]
                    else:
                        ents[m] = [-0.5 + 0.1 * pwin]
                    continue
                danger = 0.0
                if not mi:
                    nthr = 0
                    cov = {}
                    for cm in COL:
                        rc = play2 & cm
                        if rc:
                            s = winmask(opp_h | rc) & ((occ2 | rc) + BOTTOM)
                            if s:
                                if s & (s - 1):
                                    continue
                                nthr += 1
                                cov[s] = cov.get(s, 0) + 1
                    if nthr:
                        danger = 0.2 + 0.8 * (nthr - max(cov.values())) / nthr
                ndn = 0
                ndo = 0
                nopt = 0
                cov = {}
                for cm in COL:
                    c2 = play2 & cm
                    if c2 and not (c2 & mi):
                        w3 = winmask(my2 | c2)
                        s = w3 & ((occ2 | c2) + BOTTOM) & ~mi
                        if s:
                            if (s & (s - 1)) or ((s << 1) & w3):
                                if c2 & D0:
                                    ndo += 1
                                else:
                                    ndn += 1
                            else:
                                nopt += 1
                                cov[s] = cov.get(s, 0) + 1
                potb = 0.0
                if ndn:
                    potb += 0.35 + 0.1 * min(ndn, 3)
                elif ndo:
                    potb += 0.12
                if nopt:
                    potb += 0.2 * (0.25 + 0.75 * (nopt - max(cov.values())) / nopt)
                upc = play2 << 1
                gm = bc(mw2 & upc)
                go = bc(ow_h & upc)
                potb += 0.12 * min(gm, 2) - 0.15 * min(go, 2)
                ps = base_ps - TAB[cell]
                v = -negamax(opp_h, my2, 1, -INF, INF, ps, oside)
                ents[m] = [None, pwin, potb, danger, norm(v), opp_h, my2, ps]
            rows.append((p, ents, fullm))

        def total():
            sc = dict.fromkeys(legal, 0.0)
            for p, ents, fullm in rows:
                best = -2.0
                for m, e in ents.items():
                    x = ent_value(e)
                    sc[m] += p * x
                    if x > best:
                        best = x
                if fullm:
                    if best < -1.5:
                        best = 0.0
                    for m in fullm:
                        sc[m] += p * best
            return sc

        sc = total()
        if budget > 0.03 and max(sc.values()) < 0.93:
            ctl[1] = t0 + budget
            order = sorted(rows, key=lambda r: -r[0])
            empties = W * H - bc(occ)
            maxd = min(empties, 24)
            depth = 2
            try:
                while depth <= maxd:
                    anyopen = False
                    for p, ents, fullm in order:
                        if p < 0.02:
                            continue
                        newv = []
                        for e in ents.values():
                            if e[0] is None:
                                x = norm(-negamax(e[5], e[6], depth, -INF, INF, e[7], oside))
                                newv.append((e, x))
                                if -0.9 < x < 0.9:
                                    anyopen = True
                        for e, x in newv:
                            e[4] = x
                    if not anyopen:
                        break
                    depth += 1
            except TimeUp:
                pass
            sc = total()
        ctr = (W - 1) / 2.0
        bestm = None
        bestv = -1e18
        for m in legal:
            v = sc[m] + 0.004 * (1.0 - abs(m - ctr) / ctr) + self.rng.uniform(0.0, 0.012)
            if v > bestv:
                bestv = v
                bestm = m
        self.note_attempt(bestm, record)
        return bestm

    # ------------------------------------------------------------ protocol turn
    def play_turn(self, cstr, ms_left, sock, rf):
        t_start = time.perf_counter()
        g = self.g
        if g is None:
            return None
        g.turn += 1
        H1 = g.H + 1
        if cstr != '-':
            try:
                c = int(cstr)
            except ValueError:
                c = -1
            if 0 <= c < g.W and not g.discovered:
                if g.hs[c] < g.H:
                    g.opp |= 1 << (c * H1 + g.hs[c])
                    g.hs[c] += 1
        g.discovered = False
        hidden_exists = (g.turn >= 2) if g.side == 'A' else True
        tries = 0
        while True:
            tries += 1
            elapsed = time.perf_counter() - t_start
            left = ms_left / 1000.0 - elapsed
            col = None
            try:
                if left < 0.5:
                    col = self.quick_move()
                    g.attempt = None
                else:
                    empties = g.W * g.H - bc(g.my | g.opp)
                    est = (empties + 1) // 2
                    budget = (left - 1.5) / (0.55 * est + 3.0)
                    if tries > 1:
                        budget *= 0.4
                    if budget > 1.5:
                        budget = 1.5
                    if budget < 0.01:
                        budget = 0.01
                    hid = hidden_exists and not g.discovered
                    col = self.decide(hid, budget, hid)
            except Exception:
                col = None
                g.attempt = None
            if col is None or not (0 <= col < g.W) or col in g.full:
                col = self.fallback()
                g.attempt = None
            try:
                sock.sendall(('DROP %d\n' % col).encode('ascii'))
            except OSError:
                return 'TOURNAMENT_END'
            raw = rf.readline()
            if not raw:
                return 'TOURNAMENT_END'
            line = raw.decode('ascii', 'replace').strip()
            parts = line.split()
            if parts and parts[0] == 'LANDED':
                try:
                    r = int(parts[1])
                except (ValueError, IndexError):
                    r = g.hs[col] if g.hs[col] < g.H else g.H - 1
                self.landed(col, r)
                return None
            elif parts and parts[0] == 'FULL':
                self.on_full(col, hidden_exists)
                continue
            else:
                return line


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
    sock.sendall((name + '\n').encode('ascii'))
    rf = sock.makefile('rb')
    bot = Bot()
    pending = None
    while True:
        if pending is not None:
            line = pending
            pending = None
        else:
            try:
                raw = rf.readline()
            except OSError:
                break
            if not raw:
                break
            line = raw.decode('ascii', 'replace').strip()
        if not line:
            continue
        parts = line.split()
        cmd = parts[0]
        if cmd == 'GAME':
            try:
                bot.new_game(int(parts[2]), int(parts[3]), parts[4])
            except Exception:
                pass
        elif cmd == 'TURN':
            try:
                ms = int(parts[2])
            except (ValueError, IndexError):
                ms = 1000
            pending = bot.play_turn(parts[1] if len(parts) > 1 else '-', ms, sock, rf)
        elif cmd == 'TOURNAMENT_END':
            break
        else:
            # RESULT / ROW lines and anything else: nothing to send
            pass
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
