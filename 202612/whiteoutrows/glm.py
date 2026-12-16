# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM-4.6

import os
import sys
import socket
import time

HOST = 'localhost'
PORT = 7474
BIG = 10 ** 8
WSCORES = (0, 2, 12, 64, 0)

_geo = {}


def geometry(W, H):
    g = _geo.get((W, H))
    if g is None:
        masks = set()
        for r in range(H):
            for c in range(W):
                for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                    m = 0
                    ok = True
                    for i in range(4):
                        rr = r + dr * i
                        cc = c + dc * i
                        if 0 <= rr < H and 0 <= cc < W:
                            m |= 1 << (rr * W + cc)
                        else:
                            ok = False
                            break
                    if ok:
                        masks.add(m)
        masks = sorted(masks)
        cell_w = [[] for _ in range(W * H)]
        for m in masks:
            mm = m
            while mm:
                low = mm & -mm
                cell_w[low.bit_length() - 1].append(m)
                mm ^= low
        order = sorted(range(W), key=lambda c: abs(2 * c - (W - 1)))
        g = (masks, cell_w, order)
        _geo[(W, H)] = g
    return g


def wins(bits, idx, W, H):
    for m in geometry(W, H)[1][idx]:
        if bits & m == m:
            return True
    return False


def threat(ob, h, W, H):
    for t in range(W):
        if h[t] < H:
            ti = h[t] * W + t
            if wins(ob | (1 << ti), ti, W, H):
                return True
    return False


class Game:
    __slots__ = ('W', 'H', 'side', 'seq', 'full_cols', 'hidden_cols')

    def __init__(self, W, H, side):
        self.W = W
        self.H = H
        self.side = side
        self.seq = []
        self.full_cols = set()
        self.hidden_cols = None


def replay_seq(seq, W):
    heights = [0] * W
    me = 0
    opp = 0
    for e in seq:
        if e[0] == 'me':
            c, r = e[1], e[2]
            me |= 1 << (r * W + c)
            if heights[c] < r + 1:
                heights[c] = r + 1
        else:
            c = e[1]
            if c is None:
                continue
            r = heights[c]
            opp |= 1 << (r * W + c)
            heights[c] = r + 1
    return me, opp, heights


def replay(g):
    return replay_seq(g.seq, g.W)


def on_turn(g, reveal):
    # fill in the previously hidden opponent move
    if reveal is not None:
        for i in range(len(g.seq) - 1, -1, -1):
            if g.seq[i][0] == 'me':
                if i > 0 and g.seq[i - 1][0] == 'opp' and g.seq[i - 1][1] is None:
                    g.seq[i - 1][1] = reveal
                break
    me_count = sum(1 for e in g.seq if e[0] == 'me')
    opp_count = sum(1 for e in g.seq if e[0] == 'opp')
    expected = me_count + (1 if g.side == 'B' else 0)
    if opp_count < expected:
        g.seq.append(['opp', None])
    me, opp, heights = replay(g)
    if g.seq and g.seq[-1][0] == 'opp' and g.seq[-1][1] is None:
        hc = set()
        for c in range(g.W):
            if heights[c] < g.H:
                idx = heights[c] * g.W + c
                # the hidden move did not end the game, so it made no four
                if not wins(opp | (1 << idx), idx, g.W, g.H):
                    hc.add(c)
        g.hidden_cols = hc if hc else None
    else:
        g.hidden_cols = None


def on_landed(g, c, r):
    g.seq.append(['me', c, r])
    if g.hidden_cols:
        me, opp, heights = replay_seq(g.seq[:-1], g.W)
        h = heights[c]
        if r == h:
            g.hidden_cols.discard(c)
        elif r == h + 1:
            g.hidden_cols = {c}


def on_full(g, c):
    g.full_cols.add(c)
    if g.hidden_cols:
        me, opp, heights = replay(g)
        if heights[c] == g.H - 1:
            g.hidden_cols = {c}


def eval_pos(a, b, masks):
    s = 0
    for m in masks:
        ca = (a & m).bit_count()
        if ca:
            if not (b & m):
                s += WSCORES[ca]
        else:
            cb = (b & m).bit_count()
            if cb:
                s -= WSCORES[cb]
    return s


def negamax(bp, bo, heights, depth, alpha, beta, ply, W, H, cw, masks, order, deadline, flag):
    if time.monotonic() > deadline:
        flag[0] = True
        return 0
    total = 0
    for x in heights:
        total += x
    if total == W * H:
        return 0
    best = -2 * BIG
    for c in order:
        h = heights[c]
        if h >= H:
            continue
        idx = h * W + c
        nb = bp | (1 << idx)
        win = False
        for m in cw[idx]:
            if nb & m == m:
                win = True
                break
        if win:
            return BIG - ply
        heights[c] = h + 1
        if total + 1 == W * H:
            s = 0
        elif depth <= 1:
            s = -eval_pos(bo, nb, masks)
        else:
            s = -negamax(bo, nb, heights, depth - 1, -beta, -alpha, ply + 1,
                         W, H, cw, masks, order, deadline, flag)
        heights[c] = h
        if flag[0]:
            return 0
        if s > best:
            best = s
            if s > alpha:
                alpha = s
                if alpha >= beta:
                    break
    return best


def search_scores(me, opp, heights, W, H, cands, deadline):
    masks, cw, order = geometry(W, H)
    prev = {c: 0 for c in cands}
    if not cands:
        return prev
    flag = [False]
    seq = sorted(cands, key=order.index)
    maxd = W * H - sum(heights)
    for depth in range(2, maxd + 1):
        flag[0] = False
        cur = {}
        bests = -2 * BIG
        for c in seq:
            h = heights[c]
            idx = h * W + c
            nb = me | (1 << idx)
            win = False
            for m in cw[idx]:
                if nb & m == m:
                    win = True
                    break
            if win:
                s = BIG
            else:
                heights[c] = h + 1
                if sum(heights) == W * H:
                    s = 0
                else:
                    s = -negamax(opp, nb, heights, depth - 1, -2 * BIG, -bests, 1,
                                 W, H, cw, masks, order, deadline, flag)
                heights[c] = h
            if flag[0]:
                break
            cur[c] = s
            if s > bests:
                bests = s
        if flag[0] or not cur:
            break
        prev = cur
        seq = sorted(seq, key=lambda c: -cur[c])
        top = cur[seq[0]]
        if top >= BIG - 1000 or top <= -(BIG - 1000):
            break
        if time.monotonic() > deadline:
            break
    return prev


def choose_move(g, ms_left):
    W, H = g.W, g.H
    me, opp, heights = replay(g)
    # possible placements of the hidden opponent piece
    pls = []
    if g.hidden_cols:
        for c in sorted(g.hidden_cols):
            if heights[c] < H:
                h2 = list(heights)
                h2[c] += 1
                pls.append((c, opp | (1 << (heights[c] * W + c)), h2))
    if not pls:
        pls.append((None, opp, list(heights)))
    order = geometry(W, H)[2]
    legal = [c for c in order if heights[c] < H and c not in g.full_cols]
    # guaranteed immediate win in every consistent placement
    for c in legal:
        ok = True
        for hc, ob, h in pls:
            if h[c] >= H:
                ok = False
                break
            idx = h[c] * W + c
            if not wins(me | (1 << idx), idx, W, H):
                ok = False
                break
        if ok:
            return c
    # rank moves by safety across all placements
    info = {}
    for c in legal:
        unsafe = 0
        winc = 0
        for hc, ob, h in pls:
            if h[c] >= H:
                unsafe += 1
                continue
            idx = h[c] * W + c
            nb = me | (1 << idx)
            if wins(nb, idx, W, H):
                winc += 1
                continue
            h2 = list(h)
            h2[c] += 1
            if threat(ob, h2, W, H):
                unsafe += 1
        info[c] = (winc - unsafe, -unsafe)
    bestv = max(info.values())
    cands = [c for c in legal if info[c] == bestv]
    if len(cands) == 1:
        return cands[0]
    # tie-break with a search on the worst-case placement
    wp = max(pls, key=lambda p: (1 if threat(p[1], p[2], W, H) else 0,
                                 -abs(2 * (p[0] if p[0] is not None else W // 2) - (W - 1))))
    budget = min(0.6, max(0.02, ms_left / 40000.0))
    deadline = time.monotonic() + budget
    sc_cands = [c for c in cands if wp[2][c] < H]
    if sc_cands:
        sc = search_scores(me, wp[1], wp[2], W, H, sc_cands, deadline)
        cands.sort(key=lambda c: -sc.get(c, -BIG))
    return cands[0]


def handle_result(f, g):
    if g is not None:
        for _ in range(g.H):
            if not f.readline():
                return
    return None


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection((HOST, PORT))
    try:
        f = sock.makefile('r', encoding='ascii', errors='replace')
        sock.sendall((name + '\n').encode('ascii'))
        g = None
        while True:
            line = f.readline()
            if not line:
                return
            line = line.rstrip('\n')
            if line == 'TOURNAMENT_END':
                return
            if line.startswith('GAME'):
                p = line.split()
                g = Game(int(p[1]), int(p[2]), p[3])
            elif line.startswith('TURN'):
                if g is None:
                    continue
                p = line.split()
                reveal = None if p[1] == '-' else int(p[1])
                ms = int(p[2])
                on_turn(g, reveal)
                t0 = time.monotonic()
                while True:
                    rem = ms - (time.monotonic() - t0) * 1000.0
                    col = choose_move(g, rem)
                    sock.sendall(('DROP %d\n' % col).encode('ascii'))
                    ans = f.readline()
                    if not ans:
                        return
                    ans = ans.rstrip('\n')
                    if ans.startswith('LANDED'):
                        on_landed(g, col, int(ans.split()[1]))
                        break
                    elif ans == 'FULL':
                        on_full(g, col)
                    elif ans.startswith('RESULT'):
                        g = handle_result(f, g)
                        break
            elif line.startswith('RESULT'):
                g = handle_result(f, g)
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == '__main__':
    main()
