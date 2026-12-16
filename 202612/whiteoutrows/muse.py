# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
import time
import math

WIN = 1000000
INF = 10 ** 9

class SearchTimeout(Exception):
    pass

class Solver:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.stride = H + 1
        self.shifts = [1, self.stride, self.stride + 1, self.stride - 1]
        mid = (W - 1) / 2.0
        self.col_order = sorted(range(W), key=lambda c: (abs(c - mid), c))
        # windows of 4
        self.windows = []
        dirs = [(1, 0), (0, 1), (1, 1), (1, -1)]
        for c in range(W):
            for r in range(H):
                for dc, dr in dirs:
                    cells = []
                    ok = True
                    for k in range(4):
                        cc = c + dc * k
                        rr = r + dr * k
                        if 0 <= cc < W and 0 <= rr < H:
                            cells.append(cc * self.stride + rr)
                        else:
                            ok = False
                            break
                    if ok:
                        mask = 0
                        for b in cells:
                            mask |= (1 << b)
                        self.windows.append(mask)
        # center mask
        cmask = 0
        center_cols = []
        if W % 2 == 1:
            center_cols = [W // 2]
        else:
            center_cols = [W // 2 - 1, W // 2]
        for c in center_cols:
            for r in range(H):
                cmask |= (1 << (c * self.stride + r))
        self.center_mask = cmask
        self.tt = {}
        self.nodes = 0
        self.deadline = 0.0

    def has_four(self, bb):
        for s in self.shifts:
            m = bb & (bb >> s)
            if m & (m >> (2 * s)):
                return True
        return False

    def evaluate(self, cur, opp, heights):
        # score from cur perspective
        score = 0
        playable = 0
        stride = self.stride
        H = self.H
        for c in range(self.W):
            h = heights[c]
            if h < H:
                playable |= (1 << (c * stride + h))
        for mask in self.windows:
            cm = cur & mask
            if cm:
                if opp & mask:
                    continue
                cnt = cm.bit_count()
                if cnt == 3:
                    score += 150
                    if (mask ^ cm) & playable:
                        score += 650
                elif cnt == 2:
                    score += 18
                elif cnt == 1:
                    score += 2
                elif cnt >= 4:
                    score += WIN
            else:
                om = opp & mask
                if om:
                    cnt = om.bit_count()
                    if cnt == 3:
                        score -= 150
                        if (mask ^ om) & playable:
                            score -= 650
                    elif cnt == 2:
                        score -= 18
                    elif cnt == 1:
                        score -= 2
                    elif cnt >= 4:
                        score -= WIN
        score += (cur & self.center_mask).bit_count() * 7
        score -= (opp & self.center_mask).bit_count() * 7
        return score

    def ordered_moves(self, cur, opp, heights):
        moves = []
        stride = self.stride
        mid = (self.W - 1) / 2.0
        for c in self.col_order:
            h = heights[c]
            if h >= self.H:
                continue
            bit = 1 << (c * stride + h)
            pri = 10.0 - abs(c - mid)
            if self.has_four(cur | bit):
                pri += 1000.0
            elif self.has_four(opp | bit):
                pri += 900.0
            moves.append((-pri, c))
        moves.sort()
        return [c for _, c in moves]

    def search(self, cur, opp, heights, depth, alpha, beta, ply):
        self.nodes += 1
        if (self.nodes & 1023) == 0:
            if time.time() > self.deadline:
                raise SearchTimeout()
        if self.has_four(opp):
            return -WIN + ply
        if self.has_four(cur):
            return WIN - ply
        # full check
        full = True
        for h in heights:
            if h < self.H:
                full = False
                break
        if full:
            return 0
        if depth == 0:
            return self.evaluate(cur, opp, heights)
        key = (cur, opp, depth)
        ent = self.tt.get(key)
        if ent is not None:
            val, flag = ent
            if flag == 0:
                return val
            elif flag == 1:
                if val > alpha:
                    alpha = val
            else:
                if val < beta:
                    beta = val
            if alpha >= beta:
                return val
        alpha_orig = alpha
        best = -INF
        stride = self.stride
        for c in self.ordered_moves(cur, opp, heights):
            h = heights[c]
            bit = 1 << (c * stride + h)
            new_cur = cur | bit
            heights[c] = h + 1
            if self.has_four(new_cur):
                val = WIN - ply - 1
            else:
                val = -self.search(opp, new_cur, heights, depth - 1, -beta, -alpha, ply + 1)
            heights[c] = h
            if val > best:
                best = val
            if val > alpha:
                alpha = val
            if alpha >= beta:
                break
        if len(self.tt) < 400000:
            if best <= alpha_orig:
                flag = 2
            elif best >= beta:
                flag = 1
            else:
                flag = 0
            self.tt[key] = (best, flag)
        return best

    def root_scores(self, my_bb, opp_bb, heights_in, depth):
        scores = {}
        heights = list(heights_in)
        stride = self.stride
        for c in self.col_order:
            h = heights[c]
            if h >= self.H:
                continue
            bit = 1 << (c * stride + h)
            new_my = my_bb | bit
            if self.has_four(new_my):
                scores[c] = WIN - 1
                continue
            heights[c] = h + 1
            is_full = True
            for hh in heights:
                if hh < self.H:
                    is_full = False
                    break
            if is_full:
                scores[c] = 0
            else:
                if depth <= 1:
                    scores[c] = self.evaluate(my_bb | bit, opp_bb, heights) if False else -self.evaluate(opp_bb, new_my, heights)
                else:
                    scores[c] = -self.search(opp_bb, new_my, heights, depth - 1, -INF, INF, 1)
            heights[c] = h
        return scores

class Game:
    def __init__(self, W, H, side):
        self.W = W
        self.H = H
        self.side = side
        self.my_moves = []
        self.opp_revealed = []
        self.full_known = set()
        self.turn_count = 0
        self.ms_left = 20000

def build_base(game, solver):
    W = game.W
    H = game.H
    heights = [0] * W
    my_bb = 0
    opp_bb = 0
    events = []
    if game.side == 'A':
        for k, c in enumerate(game.my_moves):
            events.append((2 * k, 0, c))
        for k, c in enumerate(game.opp_revealed):
            events.append((2 * k + 1, 1, c))
    else:
        for k, c in enumerate(game.opp_revealed):
            events.append((2 * k, 1, c))
        for k, c in enumerate(game.my_moves):
            events.append((2 * k + 1, 0, c))
    events.sort()
    stride = solver.stride
    for _, owner, c in events:
        if c < 0 or c >= W:
            continue
        h = heights[c]
        if h >= H:
            continue
        bit = 1 << (c * stride + h)
        if owner == 0:
            my_bb |= bit
        else:
            opp_bb |= bit
        heights[c] = h + 1
    return my_bb, opp_bb, heights

def choose_move(game, solver, forced_hidden=None):
    W = game.W
    H = game.H
    my_bb_base, opp_bb_base, heights_base = build_base(game, solver)
    # opponent moves made
    if game.side == 'A':
        opp_made = max(0, game.turn_count - 1)
    else:
        opp_made = game.turn_count
    revealed = len(game.opp_revealed)
    has_hidden = opp_made > revealed
    total_pieces_base = sum(heights_base)
    empties_est = W * H - total_pieces_base - (1 if has_hidden else 0)
    if empties_est < 0:
        empties_est = 0

    worlds_all = []  # list of dict
    if not has_hidden:
        worlds_all.append((None, 1.0, my_bb_base, opp_bb_base, list(heights_base)))
    else:
        if forced_hidden is not None:
            cand_cols = [forced_hidden]
        else:
            cand_cols = []
            for c in range(W):
                if heights_base[c] >= H:
                    continue
                bit = 1 << (c * solver.stride + heights_base[c])
                if solver.has_four(opp_bb_base | bit):
                    continue
                cand_cols.append(c)
            if not cand_cols:
                for c in range(W):
                    if heights_base[c] < H:
                        cand_cols.append(c)
        # base winning cols for us (before hidden) for block detection
        my_win_base = set()
        for c in range(W):
            if heights_base[c] < H:
                bit = 1 << (c * solver.stride + heights_base[c])
                if solver.has_four(my_bb_base | bit):
                    my_win_base.add(c)
        raw = []
        for c in cand_cols:
            h = heights_base[c]
            bit = 1 << (c * solver.stride + h)
            opp_bb = opp_bb_base | bit
            heights = list(heights_base)
            heights[c] = h + 1
            # opponent move quality
            sc = solver.evaluate(opp_bb, my_bb_base, heights)
            # we have immediate win?
            we_win = False
            for cc in range(W):
                if heights[cc] < H:
                    b2 = 1 << (cc * solver.stride + heights[cc])
                    if solver.has_four(my_bb_base | b2):
                        we_win = True
                        break
            if we_win:
                sc -= 900
            # opp creates immediate threat?
            opp_threat = False
            for cc in range(W):
                if heights[cc] < H:
                    b2 = 1 << (cc * solver.stride + heights[cc])
                    if solver.has_four(opp_bb | b2):
                        opp_threat = True
                        break
            if opp_threat:
                sc += 900
            if c in my_win_base:
                sc += 350
            wgt = math.exp(max(-6.0, min(6.0, sc / 220.0)))
            raw.append((c, wgt, my_bb_base, opp_bb, heights, opp_threat))
        total_w = sum(x[1] for x in raw) or 1.0
        for c, wgt, mb, ob, ht, threat in raw:
            worlds_all.append((c, wgt / total_w, mb, ob, ht))
        # keep threat flag via separate set
        threat_cols = set(x[0] for x in raw if x[5])

    if not worlds_all:
        # fallback center
        for c in solver.col_order:
            if heights_base[c] < H and c not in game.full_known:
                return c
        return solver.col_order[0]

    # prune worlds for deep search
    if has_hidden and forced_hidden is None and len(worlds_all) > 1:
        sorted_worlds = sorted(worlds_all, key=lambda x: -x[1])
        kept = []
        cum = 0.0
        for w in sorted_worlds:
            kept.append(w)
            cum += w[1]
            if len(kept) >= 5 and cum >= 0.92:
                break
            if len(kept) >= 6:
                break
        # add any world where opp has immediate threat (need to consider blocking)
        kept_cols = set(x[0] for x in kept)
        for w in worlds_all:
            c = w[0]
            if c in kept_cols:
                continue
            # check threat
            _, _, mb, ob, ht = w
            is_threat = False
            for cc in range(W):
                if ht[cc] < H:
                    b2 = 1 << (cc * solver.stride + ht[cc])
                    if solver.has_four(ob | b2):
                        is_threat = True
                        break
            if is_threat and len(kept) < 7:
                kept.append(w)
                kept_cols.add(c)
        worlds = kept
    else:
        worlds = list(worlds_all)
    # renormalize kept weights
    tw = sum(w[1] for w in worlds) or 1.0
    worlds = [(c, wgt / tw, mb, ob, ht) for (c, wgt, mb, ob, ht) in worlds]

    candidates = []
    for c in solver.col_order:
        if heights_base[c] >= H:
            continue
        if c in game.full_known:
            continue
        candidates.append(c)
    if not candidates:
        candidates = [solver.col_order[0]]

    # time budget
    ms_left = game.ms_left if game.ms_left is not None else 20000
    remaining_moves = max(5, empties_est // 2)
    budget_ms = ms_left * 0.85 / remaining_moves
    if budget_ms > 550:
        budget_ms = 550
    if budget_ms < 40:
        budget_ms = 40
    # early game cap a bit
    if total_pieces_base < 8 and budget_ms > 300:
        budget_ms = 300
    budget = budget_ms / 1000.0

    # depth selection
    if empties_est <= 12:
        depth = min(10, max(4, empties_est))
    elif empties_est <= 20:
        depth = 7
    else:
        depth = 6
    if len(worlds) >= 5:
        depth = min(depth, 5)
    elif len(worlds) >= 3:
        depth = min(depth, 6)
    if W >= 11:
        depth = min(depth, 6)

    solver.tt = {}
    solver.nodes = 0
    solver.deadline = time.time() + budget

    completed = []  # list of (weight, scores dict, hidden_col)
    try:
        for (hc, wgt, mb, ob, ht) in worlds:
            scores = solver.root_scores(mb, ob, ht, depth)
            completed.append((wgt, scores, hc))
    except SearchTimeout:
        pass
    except Exception:
        pass

    combined = {}
    if completed:
        twc = sum(w for w, _, _ in completed) or 1.0
        for c in candidates:
            exp_sc = 0.0
            worst = None
            full_prob = 0.0
            have = False
            for (wgt, scores, hc) in completed:
                wn = wgt / twc
                if c not in scores:
                    full_prob += wn
                    sc = -150
                else:
                    sc = scores[c]
                    have = True
                exp_sc += wn * sc
                if worst is None or sc < worst:
                    worst = sc
            if worst is None:
                worst = -150
            val = 0.72 * exp_sc + 0.28 * worst
            val -= full_prob * 80.0
            # tiny center bias
            val += (10.0 - abs(c - (W - 1) / 2.0)) * 0.5
            combined[c] = val
    else:
        # shallow fallback: 1-ply heuristic + tactics
        for c in candidates:
            exp_sc = 0.0
            worst = None
            for (hc, wgt, mb, ob, ht) in worlds:
                if ht[c] >= H:
                    sc = -150
                else:
                    bit = 1 << (c * solver.stride + ht[c])
                    nmb = mb | bit
                    if solver.has_four(nmb):
                        sc = WIN - 1
                    else:
                        ht2 = list(ht)
                        ht2[c] += 1
                        sc = -solver.evaluate(ob, nmb, ht2)
                        # avoid allowing opp immediate win check in fallback penalty below
                    # end
                exp_sc += wgt * sc
                if worst is None or sc < worst:
                    worst = sc
            combined[c] = 0.7 * exp_sc + 0.3 * (worst if worst is not None else exp_sc)

    # tactical overlay over ALL worlds (cheap): immediate win / allowing opp win / full
    for c in candidates:
        win_w = 0.0
        lose_w = 0.0
        full_w = 0.0
        for (hc, wgt, mb, ob, ht) in worlds_all:
            if ht[c] >= H:
                full_w += wgt
                continue
            bit = 1 << (c * solver.stride + ht[c])
            nmb = mb | bit
            if solver.has_four(nmb):
                win_w += wgt
                continue
            ht2 = list(ht)
            ht2[c] += 1
            # opp immediate winning reply?
            opp_can_win = False
            for cc in range(W):
                if ht2[cc] < H:
                    b2 = 1 << (cc * solver.stride + ht2[cc])
                    if solver.has_four(ob | b2):
                        opp_can_win = True
                        break
            if opp_can_win:
                lose_w += wgt
        if c in combined:
            combined[c] += win_w * 200000.0
            combined[c] -= lose_w * 250000.0
            combined[c] -= full_w * 60.0
            if full_w >= 0.999:
                combined[c] -= 500000.0
        else:
            combined[c] = win_w * 200000.0 - lose_w * 250000.0

    best_col = candidates[0]
    best_val = None
    for c in candidates:
        v = combined.get(c, -INF)
        if best_val is None or v > best_val:
            best_val = v
            best_col = c
    return best_col

def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)
    try:
        sock.sendall((name + "\n").encode('ascii'))
    except Exception:
        sys.exit(1)
    f = sock.makefile('rb')
    solvers = {}
    game = None
    solver = None
    try:
        while True:
            raw = f.readline()
            if not raw:
                break
            try:
                line = raw.decode('ascii')
            except Exception:
                line = raw.decode('ascii', 'ignore')
            if line.endswith('\n'):
                line = line[:-1]
            if line.endswith('\r'):
                line = line[:-1]
            if not line:
                continue
            if line == 'TOURNAMENT_END':
                break
            elif line.startswith('GAME '):
                parts = line.split(' ')
                # GAME g W H side
                try:
                    W = int(parts[2]); H = int(parts[3]); side = parts[4]
                except Exception:
                    continue
                game = Game(W, H, side)
                key = (W, H)
                if key not in solvers:
                    solvers[key] = Solver(W, H)
                solver = solvers[key]
            elif line.startswith('TURN '):
                if game is None or solver is None:
                    continue
                parts = line.split(' ')
                c_str = parts[1] if len(parts) > 1 else '-'
                try:
                    ms_left = int(parts[2]) if len(parts) > 2 else 20000
                except Exception:
                    ms_left = 20000
                game.ms_left = ms_left
                game.turn_count += 1
                if c_str != '-':
                    try:
                        game.opp_revealed.append(int(c_str))
                    except Exception:
                        pass
                forced_hidden = None
                # decision loop handling FULL
                while True:
                    try:
                        col = choose_move(game, solver, forced_hidden)
                    except Exception:
                        col = None
                        # fallback center non-full
                        if game is not None:
                            _, _, hb = build_base(game, solver)
                            for cc in solver.col_order:
                                if hb[cc] < game.H and cc not in game.full_known:
                                    col = cc
                                    break
                        if col is None:
                            col = 0
                    # ensure legal candidate
                    if col < 0 or col >= game.W or col in game.full_known:
                        # pick another
                        _, _, hb = build_base(game, solver)
                        found = None
                        for cc in solver.col_order:
                            if hb[cc] < game.H and cc not in game.full_known:
                                found = cc
                                break
                        if found is not None:
                            col = found
                    try:
                        sock.sendall(("DROP %d\n" % col).encode('ascii'))
                    except Exception:
                        return
                    raw2 = f.readline()
                    if not raw2:
                        return
                    line2 = raw2.decode('ascii', 'ignore')
                    if line2.endswith('\n'):
                        line2 = line2[:-1]
                    if line2.endswith('\r'):
                        line2 = line2[:-1]
                    if line2.startswith('LANDED'):
                        try:
                            # r = int(line2.split()[1])
                            pass
                        except Exception:
                            pass
                        game.my_moves.append(col)
                        break
                    elif line2 == 'FULL':
                        game.full_known.add(col)
                        # deduce hidden
                        _, _, hb = build_base(game, solver)
                        if 0 <= col < game.W and hb[col] == game.H - 1:
                            forced_hidden = col
                        elif 0 <= col < game.W and hb[col] >= game.H:
                            forced_hidden = None
                        else:
                            # if hb == H-1 is only plausible, else keep forced as col if possible
                            if forced_hidden is None and 0 <= col < game.W and hb[col] == game.H - 1:
                                forced_hidden = col
                        continue
                    elif line2.startswith('RESULT') or line2.startswith('ROW') or line2 == 'TOURNAMENT_END':
                        # unexpected, treat as end of turn/game handling by outer? push logic: if RESULT, need consume rows in outer loop.
                        # Handle inline: if TOURNAMENT_END exit, else break to outer and let rows be read there.
                        # To avoid losing line, process here:
                        if line2 == 'TOURNAMENT_END':
                            return
                        # RESULT: following ROWs will be read by outer loop
                        break
                    else:
                        # unknown, break
                        break
            elif line.startswith('RESULT '):
                continue
            elif line.startswith('ROW '):
                continue
            else:
                continue
    finally:
        try:
            f.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass

if __name__ == '__main__':
    main()
