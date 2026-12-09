# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Cursor Grok 4.6
# ThinIce bot: iterative-deepening PVS, pondering, mobility/territory eval.

import gc
import os
import select
import socket
import sys
import time
from array import array
from random import Random

MATE = 1000000
MATE_TH = 800000
INF = 2000000
TT_BITS = 20
TT_SIZE = 1 << TT_BITS
TT_MASK = TT_SIZE - 1
MAX_PLY = 128
NMAX = 17 * 11
DIR_CH = "NESW"
DCH = {"N": 0, "E": 1, "S": 2, "W": 3}

ZCELL = None
ZPOS = None
ZSTM = 0


def init_tables():
    global ZCELL, ZPOS, ZSTM
    rng = Random(0xC0FFEE)
    ZCELL = [[rng.getrandbits(64) for _ in range(5)] for _ in range(NMAX)]
    ZPOS = [[rng.getrandbits(64) for _ in range(NMAX)] for _ in range(2)]
    ZSTM = rng.getrandbits(64)


def to_tt(score, ply):
    if score > MATE_TH:
        return score + ply
    if score < -MATE_TH:
        return score - ply
    return score


def from_tt(score, ply):
    if score > MATE_TH:
        return score - ply
    if score < -MATE_TH:
        return score + ply
    return score


class IceBot:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""
        self.closed = False
        self.gen = 0
        self.history = [0] * 2048
        self.counter = [-1] * 2048
        self.killer = [[-1, -1] for _ in range(MAX_PLY)]
        self.mbuf = [[0] * 4 for _ in range(MAX_PLY)]
        self.sbuf = [0] * 4
        self.undo_i = [[0] * 20 for _ in range(MAX_PLY)]
        self.undo_v = [[0] * 20 for _ in range(MAX_PLY)]
        self.undo_n = [0] * MAX_PLY
        self.undo_from = [0] * MAX_PLY
        self.undo_who = [0] * MAX_PLY
        self.undo_last = [-1] * MAX_PLY
        self.last_mv = -1
        self.nodes = 0
        self.deadline = 0.0
        self.hard_deadline = 0.0
        self.stopped = False
        self.watch_socket = False
        self.W = 0
        self.H = 0
        self.N = 0
        self.g = bytearray()
        self.pos = [0, 0]
        self.stm = 0
        self.me = 0
        self.zob = 0
        self.step = [0, 1, 0, -1]
        self.mat = 0
        self.our_turns = 0
        self.root_qext = 5
        self.ply_cap = 42
        self.dist = [0] * NMAX
        self.own = [0] * NMAX
        self.stamp = [0] * NMAX
        self.stamp_id = 0
        self.qbuf = [0] * NMAX
        self.tt_z = array("Q", [0]) * TT_SIZE
        self.tt_d = array("B", [0]) * TT_SIZE
        self.tt_sc = array("i", [0]) * TT_SIZE
        self.tt_f = array("B", [0]) * TT_SIZE
        self.tt_m = array("i", [-1]) * TT_SIZE
        self.tt_age = array("H", [0]) * TT_SIZE

    def compute_hash(self):
        h = 0
        g = self.g
        zc = ZCELL
        n = self.N
        for i in range(n):
            d = g[i]
            if d:
                h ^= zc[i][d]
        h ^= ZPOS[0][self.pos[0]]
        h ^= ZPOS[1][self.pos[1]]
        if self.stm:
            h ^= ZSTM
        return h

    def gen_moves(self, who, ply):
        W = self.W
        H = self.H
        g = self.g
        p = self.pos[who]
        opp = self.pos[1 - who]
        r = p // W
        c = p - r * W
        buf = self.mbuf[ply]
        n = 0
        if r > 0:
            ni = p - W
            if g[ni] > 0 and ni != opp:
                rr = r - 1
                while rr > 0:
                    ti = ni - W
                    if g[ti] > 0 and ti != opp:
                        ni = ti
                        rr -= 1
                    else:
                        break
                buf[n] = (rr << 2) | (c << 6)
                n += 1
        if c + 1 < W:
            ni = p + 1
            if g[ni] > 0 and ni != opp:
                cc = c + 1
                while cc + 1 < W:
                    ti = ni + 1
                    if g[ti] > 0 and ti != opp:
                        ni = ti
                        cc += 1
                    else:
                        break
                buf[n] = 1 | (r << 2) | (cc << 6)
                n += 1
        if r + 1 < H:
            ni = p + W
            if g[ni] > 0 and ni != opp:
                rr = r + 1
                while rr + 1 < H:
                    ti = ni + W
                    if g[ti] > 0 and ti != opp:
                        ni = ti
                        rr += 1
                    else:
                        break
                buf[n] = 2 | (rr << 2) | (c << 6)
                n += 1
        if c > 0:
            ni = p - 1
            if g[ni] > 0 and ni != opp:
                cc = c - 1
                while cc > 0:
                    ti = ni - 1
                    if g[ti] > 0 and ti != opp:
                        ni = ti
                        cc -= 1
                    else:
                        break
                buf[n] = 3 | (r << 2) | (cc << 6)
                n += 1
        return n

    def count_moves(self, who):
        W = self.W
        H = self.H
        g = self.g
        p = self.pos[who]
        opp = self.pos[1 - who]
        r = p // W
        c = p - r * W
        n = 0
        if r > 0:
            i = p - W
            if g[i] > 0 and i != opp:
                n += 1
        if r + 1 < H:
            i = p + W
            if g[i] > 0 and i != opp:
                n += 1
        if c > 0:
            i = p - 1
            if g[i] > 0 and i != opp:
                n += 1
        if c + 1 < W:
            i = p + 1
            if g[i] > 0 and i != opp:
                n += 1
        return n

    def make(self, who, mv, ply):
        d = mv & 3
        nr = (mv >> 2) & 15
        nc = mv >> 6
        W = self.W
        dest = nr * W + nc
        start = self.pos[who]
        self.undo_last[ply] = self.last_mv
        self.last_mv = mv
        self.undo_from[ply] = start
        self.undo_who[ply] = who
        g = self.g
        z = self.zob
        zc = ZCELL
        undo_i = self.undo_i[ply]
        undo_v = self.undo_v[ply]
        ul = 0
        if dest != start:
            step = self.step[d]
            i = start
            while i != dest:
                old = g[i]
                new = old - 1
                g[i] = new
                z ^= zc[i][old]
                if new:
                    z ^= zc[i][new]
                undo_i[ul] = i
                undo_v[ul] = old
                ul += 1
                i += step
        self.undo_n[ply] = ul
        self.mat -= ul
        z ^= ZPOS[who][start]
        z ^= ZPOS[who][dest]
        self.pos[who] = dest
        self.stm ^= 1
        self.zob = z ^ ZSTM

    def unmake(self, ply):
        who = self.undo_who[ply]
        start = self.undo_from[ply]
        dest = self.pos[who]
        ul = self.undo_n[ply]
        g = self.g
        z = self.zob ^ ZSTM
        self.stm ^= 1
        z ^= ZPOS[who][dest]
        z ^= ZPOS[who][start]
        self.pos[who] = start
        zc = ZCELL
        undo_i = self.undo_i[ply]
        undo_v = self.undo_v[ply]
        for k in range(ul):
            i = undo_i[k]
            old = undo_v[k]
            cur = g[i]
            g[i] = old
            if cur:
                z ^= zc[i][cur]
            z ^= zc[i][old]
        self.mat += ul
        self.zob = z
        self.last_mv = self.undo_last[ply]

    def static_score(self, who, mv):
        W = self.W
        g = self.g
        d = mv & 3
        nr = (mv >> 2) & 15
        nc = mv >> 6
        dest = nr * W + nc
        start = self.pos[who]
        opp = self.pos[1 - who]
        orr = opp // W
        oc = opp - orr * W
        sr = start // W
        sc = start - sr * W
        bonus = 0
        man = abs(nr - orr) + abs(nc - oc)
        if man == 1:
            bonus += 36
        elif man == 2:
            bonus += 12
        step = self.step[d]
        i = start
        worn = 0
        while i != dest:
            r = i // W
            c = i - r * W
            dist = abs(r - orr) + abs(c - oc)
            dur = g[i]
            if dist <= 1:
                bonus += 18 + dur * 4
                if dur == 1:
                    bonus += 12
            elif dist == 2:
                bonus += 6
            if dur == 1:
                bonus += 3
            worn += 1
            i += step
        bonus -= worn * 2
        bonus += g[dest] * 2
        if man < abs(sr - orr) + abs(sc - oc):
            bonus += 8
        bonus -= abs(nr - (self.H // 2)) + abs(nc - (W // 2))
        return bonus

    def lookahead_key(self, mv):
        who = self.stm
        base = self.static_score(who, mv)
        self.make(who, mv, 0)
        try:
            opp_m = self.count_moves(self.stm)
            my_m = self.count_moves(self.stm ^ 1)
        finally:
            self.unmake(0)
        if opp_m == 0:
            return 100000000 + base
        return my_m * 160 - opp_m * 190 + base

    def ordered_root_moves(self):
        n = self.gen_moves(self.stm, 0)
        moves = [self.mbuf[0][i] for i in range(n)]
        if n > 1:
            moves.sort(key=self.lookahead_key, reverse=True)
        idx = self.tt_probe(self.zob)
        if idx >= 0:
            ttm = self.tt_m[idx]
            if ttm in moves:
                moves.remove(ttm)
                moves.insert(0, ttm)
        return moves

    def ray_dur(self, who):
        W = self.W
        H = self.H
        g = self.g
        p = self.pos[who]
        opp = self.pos[1 - who]
        r = p // W
        c = p - r * W
        total = g[p]
        if r > 0:
            ni = p - W
            if g[ni] > 0 and ni != opp:
                rr = r - 1
                total += g[ni]
                while rr > 0:
                    ti = ni - W
                    if g[ti] > 0 and ti != opp:
                        total += g[ti]
                        ni = ti
                        rr -= 1
                    else:
                        break
        if c + 1 < W:
            ni = p + 1
            if g[ni] > 0 and ni != opp:
                cc = c + 1
                total += g[ni]
                while cc + 1 < W:
                    ti = ni + 1
                    if g[ti] > 0 and ti != opp:
                        total += g[ti]
                        ni = ti
                        cc += 1
                    else:
                        break
        if r + 1 < H:
            ni = p + W
            if g[ni] > 0 and ni != opp:
                rr = r + 1
                total += g[ni]
                while rr + 1 < H:
                    ti = ni + W
                    if g[ti] > 0 and ti != opp:
                        total += g[ti]
                        ni = ti
                        rr += 1
                    else:
                        break
        if c > 0:
            ni = p - 1
            if g[ni] > 0 and ni != opp:
                cc = c - 1
                total += g[ni]
                while cc > 0:
                    ti = ni - 1
                    if g[ti] > 0 and ti != opp:
                        total += g[ti]
                        ni = ti
                        cc -= 1
                    else:
                        break
        return total

    def fragile_exits(self, who):
        W = self.W
        H = self.H
        g = self.g
        p = self.pos[who]
        opp = self.pos[1 - who]
        r = p // W
        c = p - r * W
        n = 0
        if r > 0:
            i = p - W
            if g[i] == 1 and i != opp:
                n += 1
        if r + 1 < H:
            i = p + W
            if g[i] == 1 and i != opp:
                n += 1
        if c > 0:
            i = p - 1
            if g[i] == 1 and i != opp:
                n += 1
        if c + 1 < W:
            i = p + 1
            if g[i] == 1 and i != opp:
                n += 1
        return n

    def evaluate(self):
        W = self.W
        H = self.H
        g = self.g
        stm = self.stm
        mi = self.pos[stm]
        oi = self.pos[stm ^ 1]
        my_n = self.count_moves(stm)
        opp_n = self.count_moves(stm ^ 1)
        if my_n == 0:
            return -40000
        score = (my_n - opp_n) * 220
        if my_n == 1:
            score -= 180
        elif my_n == 2:
            score -= 30
        if opp_n == 1:
            score += 180
        elif opp_n == 2:
            score += 30
        if opp_n == 0:
            score += 700
        score += (self.fragile_exits(stm ^ 1) - self.fragile_exits(stm)) * 22
        score += (self.ray_dur(stm) - self.ray_dur(stm ^ 1)) * 5

        self.stamp_id += 1
        sid = self.stamp_id
        if sid > 2000000000:
            self.stamp = [0] * NMAX
            self.stamp_id = 1
            sid = 1
        stamp = self.stamp
        dist = self.dist
        own = self.own
        q = self.qbuf
        stamp[mi] = sid
        dist[mi] = 0
        own[mi] = 1
        q[0] = mi
        qn = 1
        if oi != mi:
            stamp[oi] = sid
            dist[oi] = 0
            own[oi] = -1
            q[1] = oi
            qn = 2
        connected = False
        qh = 0
        while qh < qn:
            i = q[qh]
            qh += 1
            r = i // W
            c = i - r * W
            nd = dist[i] + 1
            ow = own[i]
            if r > 0:
                j = i - W
                if g[j] > 0:
                    if stamp[j] != sid:
                        stamp[j] = sid
                        dist[j] = nd
                        own[j] = ow
                        q[qn] = j
                        qn += 1
                    else:
                        oj = own[j]
                        if oj != ow:
                            connected = True
                            if oj != 0 and dist[j] == nd:
                                own[j] = 0
            if r + 1 < H:
                j = i + W
                if g[j] > 0:
                    if stamp[j] != sid:
                        stamp[j] = sid
                        dist[j] = nd
                        own[j] = ow
                        q[qn] = j
                        qn += 1
                    else:
                        oj = own[j]
                        if oj != ow:
                            connected = True
                            if oj != 0 and dist[j] == nd:
                                own[j] = 0
            if c > 0:
                j = i - 1
                if g[j] > 0:
                    if stamp[j] != sid:
                        stamp[j] = sid
                        dist[j] = nd
                        own[j] = ow
                        q[qn] = j
                        qn += 1
                    else:
                        oj = own[j]
                        if oj != ow:
                            connected = True
                            if oj != 0 and dist[j] == nd:
                                own[j] = 0
            if c + 1 < W:
                j = i + 1
                if g[j] > 0:
                    if stamp[j] != sid:
                        stamp[j] = sid
                        dist[j] = nd
                        own[j] = ow
                        q[qn] = j
                        qn += 1
                    else:
                        oj = own[j]
                        if oj != ow:
                            connected = True
                            if oj != 0 and dist[j] == nd:
                                own[j] = 0
        if connected:
            terr = 0
            for k in range(qn):
                i = q[k]
                dur = g[i]
                if dur <= 0:
                    continue
                o = own[i]
                if o == 0:
                    continue
                di = dist[i]
                w = 6 - di if di < 5 else 1
                if o == 1:
                    terr += dur * w
                else:
                    terr -= dur * w
            score += terr
        else:
            my_comp = 0
            opp_comp = 0
            my_cells = 0
            opp_cells = 0
            for k in range(qn):
                i = q[k]
                dur = g[i]
                if dur <= 0:
                    continue
                o = own[i]
                if o == 1:
                    my_comp += dur
                    my_cells += 1
                elif o == -1:
                    opp_comp += dur
                    opp_cells += 1
            score += (my_comp - opp_comp) * 35
            score += (my_cells - opp_cells) * 8
        mr = mi // W
        mc = mi - mr * W
        orow = oi // W
        oc = oi - orow * W
        if abs(mr - orow) + abs(mc - oc) == 1:
            score += 10
        if score > 50000:
            return 50000
        if score < -50000:
            return -50000
        return score

    def tt_probe(self, z):
        idx = z & TT_MASK
        if self.tt_age[idx] == self.gen and self.tt_z[idx] == z:
            return idx
        return -1

    def tt_store(self, z, depth, score, ply, flag, mv):
        sc = to_tt(score, ply)
        if depth < 0:
            depth = 0
        elif depth > 255:
            depth = 255
        idx = z & TT_MASK
        if self.tt_age[idx] != self.gen or self.tt_d[idx] <= depth:
            self.tt_z[idx] = z
            self.tt_d[idx] = depth
            self.tt_sc[idx] = sc
            self.tt_f[idx] = flag
            self.tt_m[idx] = mv
            self.tt_age[idx] = self.gen

    def order_moves(self, ply, n, tt_move, depth):
        buf = self.mbuf[ply]
        scores = self.sbuf
        hist = self.history
        k0 = self.killer[ply][0]
        k1 = self.killer[ply][1]
        cm = -1
        lm = self.last_mv
        if 0 <= lm < 2048:
            cm = self.counter[lm]
        stm = self.stm
        use_static = depth >= 3
        for i in range(n):
            mv = buf[i]
            if mv == tt_move:
                s = 1000000000
            elif mv == k0:
                s = 100000000
            elif mv == k1:
                s = 99999999
            elif mv == cm:
                s = 50000000 + hist[mv]
            else:
                s = hist[mv]
                if use_static and s < 3000:
                    s += self.static_score(stm, mv)
            scores[i] = s
        for i in range(1, n):
            sm = scores[i]
            mm = buf[i]
            j = i - 1
            while j >= 0 and scores[j] < sm:
                scores[j + 1] = scores[j]
                buf[j + 1] = buf[j]
                j -= 1
            scores[j + 1] = sm
            buf[j + 1] = mm

    def poll(self):
        if time.perf_counter() >= self.deadline:
            self.stopped = True
            return
        if self.watch_socket and self.data_waiting():
            self.stopped = True

    def negamax(self, depth, alpha, beta, ply, qext):
        if self.stopped:
            return 0
        self.nodes += 1
        if (self.nodes & 255) == 0:
            self.poll()
            if self.stopped:
                return 0
        if ply >= self.ply_cap:
            if self.count_moves(self.stm) == 0:
                return -MATE + ply
            return self.evaluate()

        z = self.zob
        tt_idx = self.tt_probe(z)
        tt_move = -1
        if tt_idx >= 0:
            tt_move = self.tt_m[tt_idx]
            if self.tt_d[tt_idx] >= depth:
                sc = from_tt(self.tt_sc[tt_idx], ply)
                flag = self.tt_f[tt_idx]
                if flag == 2:
                    return sc
                if flag == 1:
                    if sc >= beta:
                        return sc
                    if sc > alpha:
                        alpha = sc
                else:
                    if sc <= alpha:
                        return sc
                    if sc < beta:
                        beta = sc

        stm = self.stm
        n = self.gen_moves(stm, ply)
        if n == 0:
            sc = -MATE + ply
            self.tt_store(z, 60, sc, ply, 2, -1)
            return sc

        opp_n = self.count_moves(stm ^ 1)
        self.order_moves(ply, n, tt_move, depth)

        if opp_n <= 1:
            buf = self.mbuf[ply]
            for i in range(n):
                mv = buf[i]
                self.make(stm, mv, ply)
                try:
                    dead = self.count_moves(self.stm) == 0
                finally:
                    self.unmake(ply)
                if dead:
                    sc = MATE - ply - 1
                    self.tt_store(z, 60, sc, ply, 2, mv)
                    hv = self.history[mv] + 20000
                    if hv > 5000000:
                        hv = 5000000
                    self.history[mv] = hv
                    return sc

        if depth <= 0:
            tactical = n <= 1 or opp_n <= 1
            if not (tactical and qext > 0 and ply < self.ply_cap):
                return self.evaluate()
            child_depth = 0
            child_qext = qext - 1
        else:
            if ply < self.ply_cap and (n == 1 or opp_n == 0):
                child_depth = depth
            else:
                child_depth = depth - 1
            child_qext = qext

        alpha_orig = alpha
        best_score = -INF
        best_move = self.mbuf[ply][0]
        buf = self.mbuf[ply]
        for i in range(n):
            if self.stopped:
                return 0
            mv = buf[i]
            self.make(stm, mv, ply)
            try:
                if i == 0:
                    sc = -self.negamax(child_depth, -beta, -alpha, ply + 1, child_qext)
                else:
                    sc = -self.negamax(child_depth, -alpha - 1, -alpha, ply + 1, child_qext)
                    if not self.stopped and alpha < sc < beta:
                        sc = -self.negamax(child_depth, -beta, -alpha, ply + 1, child_qext)
            finally:
                self.unmake(ply)
            if self.stopped:
                return 0
            if sc > best_score:
                best_score = sc
                best_move = mv
            if sc > alpha:
                alpha = sc
            if alpha >= beta:
                if mv != self.killer[ply][0]:
                    self.killer[ply][1] = self.killer[ply][0]
                    self.killer[ply][0] = mv
                add = (depth if depth > 0 else 1)
                hv = self.history[mv] + add * add * 8 + 4
                if hv > 5000000:
                    hv = 5000000
                self.history[mv] = hv
                lm = self.last_mv
                if 0 <= lm < 2048:
                    self.counter[lm] = mv
                break

        if best_score <= alpha_orig:
            flag = 0
        elif best_score >= beta:
            flag = 1
        else:
            flag = 2
        store_d = depth if depth > 0 else 0
        self.tt_store(z, store_d, best_score, ply, flag, best_move)
        return best_score

    def search_root(self, depth, moves):
        alpha = -INF
        beta = INF
        best_score = -INF
        best_move = moves[0]
        stm = self.stm
        qx = self.root_qext
        scored = []
        for i, mv in enumerate(moves):
            if self.stopped or (i > 0 and time.perf_counter() >= self.deadline):
                self.stopped = True
                return best_score, best_move, False
            self.make(stm, mv, 0)
            try:
                if i == 0:
                    sc = -self.negamax(depth - 1, -beta, -alpha, 1, qx)
                else:
                    sc = -self.negamax(depth - 1, -alpha - 1, -alpha, 1, qx)
                    if not self.stopped and alpha < sc < beta:
                        sc = -self.negamax(depth - 1, -beta, -alpha, 1, qx)
            finally:
                self.unmake(0)
            if self.stopped:
                return best_score, best_move, False
            scored.append((sc, mv))
            if sc > best_score:
                best_score = sc
                best_move = mv
            if sc > alpha:
                alpha = sc
        scored.sort(key=lambda x: x[0], reverse=True)
        moves[:] = [m for _, m in scored]
        return best_score, best_move, True

    def prepare_params(self):
        mat = self.mat
        self.root_qext = 8 if mat < 36 else 5
        self.ply_cap = 60 if mat < 40 else 42

    def budget_ms(self, ms_left):
        if ms_left < 90:
            return 0
        reserve = 160 if ms_left > 1000 else 50
        safe = ms_left - reserve
        if safe < 30:
            return 20
        mat = self.mat
        est = mat // 4
        if est < 8:
            est = 8
        elif est > 40:
            est = 40
        budget = safe * 3 // (est * 2)
        my_n = self.count_moves(self.stm)
        opp_n = self.count_moves(self.stm ^ 1)
        if my_n <= 2 or opp_n <= 1:
            budget += safe // 5
        if mat <= 24:
            budget = max(budget, safe * 2 // 5)
        if self.our_turns == 0 and ms_left > 12000:
            budget = max(budget, min(safe // 5, 1600))
        if budget < 35:
            budget = 35
        if budget > safe:
            budget = safe
        if budget > 3500:
            budget = 3500
        return budget

    def choose_move(self, ms_left):
        self.watch_socket = False
        self.stopped = False
        self.nodes = 0
        self.prepare_params()
        idx = self.tt_probe(self.zob)
        if idx >= 0 and self.tt_f[idx] == 2 and self.tt_d[idx] >= 6:
            sc = from_tt(self.tt_sc[idx], 0)
            mv = self.tt_m[idx]
            if abs(sc) > MATE_TH and self._is_legal(mv):
                return mv
        moves = self.ordered_root_moves()
        if not moves:
            return 0
        if len(moves) == 1:
            return moves[0]
        who = self.stm
        for mv in moves:
            self.make(who, mv, 0)
            try:
                dead = self.count_moves(self.stm) == 0
            finally:
                self.unmake(0)
            if dead:
                return mv
        b = self.budget_ms(ms_left)
        if b <= 0:
            return moves[0]
        if self.our_turns > 0:
            hist = self.history
            for i in range(2048):
                hist[i] >>= 1
        now = time.perf_counter()
        reserve = 160 if ms_left > 1000 else 50
        safe = max(20, ms_left - reserve)
        self.hard_deadline = now + safe / 1000.0
        self.deadline = now + b / 1000.0
        if self.deadline > self.hard_deadline:
            self.deadline = self.hard_deadline
        for p in range(MAX_PLY):
            self.killer[p][0] = -1
            self.killer[p][1] = -1
        best = moves[0]
        prev_score = 0
        have_prev = False
        last_elapsed = 0.0
        for depth in range(1, 40):
            if self.stopped:
                break
            now = time.perf_counter()
            if depth > 1 and now >= self.deadline:
                break
            if depth >= 4 and now + last_elapsed * 2.3 > self.deadline:
                break
            t0 = time.perf_counter()
            score, move, ok = self.search_root(depth, moves)
            last_elapsed = time.perf_counter() - t0
            if not ok:
                break
            best = move
            if score > MATE_TH:
                break
            if have_prev and prev_score - score > 280 and self.deadline < self.hard_deadline:
                self.deadline = min(self.hard_deadline, self.deadline + 0.22)
            prev_score = score
            have_prev = True
        return best

    def iterative_deepening(self, max_depth):
        self.prepare_params()
        moves = self.ordered_root_moves()
        if not moves:
            return
        for p in range(64):
            self.killer[p][0] = -1
            self.killer[p][1] = -1
        last_elapsed = 0.0
        for depth in range(1, max_depth + 1):
            if self.stopped:
                return
            if self.watch_socket and self.data_waiting():
                self.stopped = True
                return
            t0 = time.perf_counter()
            score, _, ok = self.search_root(depth, moves)
            last_elapsed = time.perf_counter() - t0
            if not ok or self.stopped:
                return
            if score > MATE_TH or score < -MATE_TH:
                if depth >= 4:
                    return
            if depth >= 6 and last_elapsed > 8.0 and not (self.watch_socket and self.data_waiting()):
                # keep pondering; time is free, but avoid a single depth monopolizing
                # the process if the opponent is idle between games — caller blocks after return
                if depth >= 18:
                    return

    def apply_char(self, ch):
        d = DCH.get(ch)
        if d is None:
            return False
        who = self.stm
        n = self.gen_moves(who, 0)
        buf = self.mbuf[0]
        mv = -1
        for i in range(n):
            if (buf[i] & 3) == d:
                mv = buf[i]
                break
        if mv < 0:
            return False
        self.make(who, mv, 0)
        self.zob = self.compute_hash()
        return True

    def _is_legal(self, mv):
        n = self.gen_moves(self.stm, 0)
        buf = self.mbuf[0]
        for i in range(n):
            if buf[i] == mv:
                return True
        return False

    def on_turn(self, line):
        parts = line.split()
        opp = parts[1]
        ms_left = int(parts[2])
        sent = False
        try:
            if opp != "-":
                self.apply_char(opp)
            mv = self.choose_move(ms_left)
            if not self._is_legal(mv):
                n = self.gen_moves(self.stm, 0)
                if n == 0:
                    self.sock.sendall(b"MOVE N\n")
                    return
                mv = self.mbuf[0][0]
            ch = DIR_CH[mv & 3]
            self.sock.sendall(b"MOVE " + ch.encode("ascii") + b"\n")
            sent = True
            self.apply_char(ch)
            self.our_turns += 1
        except Exception:
            if not sent:
                try:
                    n = self.gen_moves(self.stm, 0)
                    ch = DIR_CH[self.mbuf[0][0] & 3] if n else "N"
                    self.sock.sendall(b"MOVE " + ch.encode("ascii") + b"\n")
                    if n:
                        self.apply_char(ch)
                except Exception:
                    self.closed = True

    def data_waiting(self):
        if self.closed:
            return True
        if b"\n" in self.buf:
            return True
        try:
            r, _, _ = select.select([self.sock], [], [], 0)
        except OSError:
            self.closed = True
            return True
        return bool(r)

    def _recv_available(self):
        while not self.closed:
            try:
                r, _, _ = select.select([self.sock], [], [], 0)
            except OSError:
                self.closed = True
                return
            if not r:
                return
            try:
                data = self.sock.recv(4096)
            except OSError:
                self.closed = True
                return
            if not data:
                self.closed = True
                return
            self.buf += data

    def read_line_blocking(self):
        while b"\n" not in self.buf:
            if self.closed:
                return None
            try:
                data = self.sock.recv(4096)
            except OSError:
                self.closed = True
                return None
            if not data:
                self.closed = True
                return None
            self.buf += data
        i = self.buf.find(b"\n")
        line = self.buf[:i].decode("ascii")
        self.buf = self.buf[i + 1 :]
        return line

    def line_ready(self):
        if b"\n" in self.buf:
            return True
        if self.data_waiting():
            self._recv_available()
            return b"\n" in self.buf or self.closed
        return False

    def think_until_message(self):
        if self.line_ready():
            return self.read_line_blocking()
        self.watch_socket = True
        self.stopped = False
        self.nodes = 0
        self.deadline = time.perf_counter() + 86400.0
        self.hard_deadline = self.deadline
        self.iterative_deepening(32)
        return self.read_line_blocking()

    def setup_board(self, W, H, side, rows):
        self.W = W
        self.H = H
        self.N = W * H
        self.step = [-W, 1, W, -1]
        self.g = bytearray(self.N)
        self.pos = [0, 0]
        self.me = 0 if side == "A" else 1
        self.stm = 0
        self.last_mv = -1
        self.our_turns = 0
        self.mat = 0
        for i in range(2048):
            self.counter[i] = -1
            self.history[i] = 0
        idx = 0
        for r in range(H):
            cells = rows[r]
            for c in range(W):
                ch = cells[c]
                if ch == "#" or ch == ".":
                    self.g[idx] = 0
                elif ch == "A":
                    self.g[idx] = 4
                    self.pos[0] = idx
                elif ch == "B":
                    self.g[idx] = 4
                    self.pos[1] = idx
                else:
                    self.g[idx] = int(ch)
                self.mat += self.g[idx]
                idx += 1
        self.gen = (self.gen + 1) & 0xFFFF
        if self.gen == 0:
            self.gen = 1
        self.zob = self.compute_hash()
        self.stamp_id += 1

    def play_game(self, line):
        parts = line.split()
        W = int(parts[2])
        H = int(parts[3])
        side = parts[4]
        rows = []
        for _ in range(H):
            rl = self.read_line_blocking()
            if rl is None:
                self.closed = True
                return
            rows.append(rl.split(" ", 1)[1])
        self.setup_board(W, H, side, rows)
        while not self.closed:
            msg = self.think_until_message()
            if not msg:
                return
            if msg == "TOURNAMENT_END":
                self.closed = True
                return
            if msg.startswith("RESULT"):
                gc.collect()
                return
            if msg.startswith("TURN"):
                self.on_turn(msg)
            elif msg.startswith("GAME"):
                self.play_game(msg)
                return

    def run(self):
        while not self.closed:
            line = self.read_line_blocking()
            if not line:
                return
            if line == "TOURNAMENT_END":
                return
            if line.startswith("GAME"):
                self.play_game(line)


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.stderr.write("BOTNAME missing\n")
        sys.exit(1)
    sock = None
    for host in ("localhost", "127.0.0.1"):
        try:
            sock = socket.create_connection((host, 7474), timeout=5)
            break
        except OSError:
            sock = None
    if sock is None:
        sys.exit(1)
    try:
        sock.settimeout(None)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    try:
        sock.sendall(name.encode("ascii") + b"\n")
    except OSError:
        sys.exit(1)
    init_tables()
    gc.disable()
    bot = IceBot(sock)
    try:
        bot.run()
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
