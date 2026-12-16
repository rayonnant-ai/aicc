# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Grok 4.5
# WhiteoutRows: gravity four-in-a-row with one hidden opponent piece.
# Belief over that piece; expected-value alpha-beta across plausible worlds.

import os
import socket
import sys
import time

MATE = 100_000
MATE_BAND = 1_000
INF = 1_000_000_000
FULL_PENALTY = 400
EXACT, LOWER, UPPER = 0, 1, 2


def make_wins(shift):
    s2 = shift * 2
    s3 = shift * 3
    d1 = shift + 1
    d1b = d1 * 2
    d1c = d1 * 3
    d2 = shift - 1
    d2b = d2 * 2
    d2c = d2 * 3

    def wins(bb):
        if bb & (bb >> 1) & (bb >> 2) & (bb >> 3):
            return True
        if bb & (bb >> shift) & (bb >> s2) & (bb >> s3):
            return True
        if bb & (bb >> d1) & (bb >> d1b) & (bb >> d1c):
            return True
        if bb & (bb >> d2) & (bb >> d2b) & (bb >> d2c):
            return True
        return False

    return wins


def build_windows(W, H, shift):
    windows = []
    for r in range(H):
        for c in range(W - 3):
            m = 0
            for i in range(4):
                m |= 1 << ((c + i) * shift + r)
            windows.append(m)
    for c in range(W):
        for r in range(H - 3):
            m = 0
            for i in range(4):
                m |= 1 << (c * shift + r + i)
            windows.append(m)
    for c in range(W - 3):
        for r in range(H - 3):
            m = 0
            for i in range(4):
                m |= 1 << ((c + i) * shift + r + i)
            windows.append(m)
    for c in range(W - 3):
        for r in range(3, H):
            m = 0
            for i in range(4):
                m |= 1 << ((c + i) * shift + r - i)
            windows.append(m)
    return windows


def make_evaluator(W, H, shift, windows):
    my_s = (0, 1, 8, 36, 400)
    opp_s = (0, 2, 12, 60, 400)
    center = (W - 1) / 2.0
    col_w = [int(round(5 * (W - abs(c - center)))) for c in range(W)]
    col_mask = (1 << H) - 1
    even_mask = 0
    for c in range(W):
        for r in range(0, H, 2):
            even_mask |= 1 << (c * shift + r)
    base = [c * shift for c in range(W)]

    def evaluate(my, opp):
        score = ((my & even_mask).bit_count() - (opp & even_mask).bit_count()) * 2
        for c in range(W):
            sh = base[c]
            score += col_w[c] * (
                ((my >> sh) & col_mask).bit_count()
                - ((opp >> sh) & col_mask).bit_count()
            )
        th_my = 0
        th_opp = 0
        for mask in windows:
            mb = my & mask
            ob = opp & mask
            if mb and ob:
                continue
            if mb:
                k = mb.bit_count()
                score += my_s[k]
                if k == 3:
                    th_my += 1
            elif ob:
                k = ob.bit_count()
                score -= opp_s[k]
                if k == 3:
                    th_opp += 1
        if th_my >= 2:
            score += 22 * (th_my - 1)
        if th_opp >= 2:
            score -= 30 * (th_opp - 1)
        if score > 15000:
            return 15000
        if score < -15000:
            return -15000
        return score

    return evaluate


class World:
    __slots__ = ("my", "opp", "heights", "weight", "n_pieces", "hcol")

    def __init__(self, my, opp, heights, weight, hcol):
        self.my = my
        self.opp = opp
        self.heights = heights
        self.weight = weight
        self.n_pieces = sum(heights)
        self.hcol = hcol


class Game:
    def __init__(self, W, H, side):
        self.W = W
        self.H = H
        self.side = side
        self.SHIFT = H + 1
        self.total_cells = W * H
        self.my_moves = []
        self.opp_moves = []
        self.full_cols = set()
        self.forced_hidden = None
        self.confused = False
        self.wins = make_wins(self.SHIFT)
        self.windows = build_windows(W, H, self.SHIFT)
        self.evaluate = make_evaluator(W, H, self.SHIFT, self.windows)
        self.center = (W - 1) / 2.0
        self.center_order = sorted(range(W), key=lambda c: (abs(c - self.center), c))
        self.center_index = [0] * W
        for i, c in enumerate(self.center_order):
            self.center_index[c] = i
        self.base = [c * self.SHIFT for c in range(W)]

    def has_hidden(self):
        if self.side == "A":
            return len(self.my_moves) >= 1
        return True

    def rebuild(self):
        W = self.W
        H = self.H
        shift = self.SHIFT
        heights = [0] * W
        my = 0
        opp = 0

        def drop(bb, col, who_mine):
            nonlocal my, opp
            if col < 0 or col >= W:
                self.confused = True
                return bb
            r = heights[col]
            if r >= H:
                self.confused = True
                return bb
            heights[col] = r + 1
            return bb | (1 << (col * shift + r))

        if self.side == "A":
            for i, col in enumerate(self.my_moves):
                my = drop(my, col, True)
                if i < len(self.opp_moves):
                    opp = drop(opp, self.opp_moves[i], False)
        else:
            n = len(self.my_moves)
            # Revealed opponent moves interleave before each of ours.
            # A hidden first move is not in opp_moves yet.
            limit = min(n, len(self.opp_moves))
            for i in range(limit):
                opp = drop(opp, self.opp_moves[i], False)
                my = drop(my, self.my_moves[i], True)
            if len(self.opp_moves) > limit and not self.has_hidden():
                for col in self.opp_moves[limit:]:
                    opp = drop(opp, col, False)
        return my, opp, heights

    def fallback(self, heights=None):
        if heights is None:
            try:
                _, _, heights = self.rebuild()
            except Exception:
                heights = [0] * self.W
        for c in self.center_order:
            if c not in self.full_cols and heights[c] < self.H - 1:
                return c
        for c in self.center_order:
            if c not in self.full_cols and heights[c] < self.H:
                return c
        for c in range(self.W):
            if c not in self.full_cols:
                return c
        return self.center_order[0] if self.center_order else 0

    def sanitize(self, col):
        try:
            _, _, heights = self.rebuild()
        except Exception:
            heights = [0] * self.W
        if (
            isinstance(col, int)
            and 0 <= col < self.W
            and col not in self.full_cols
            and heights[col] < self.H
        ):
            return col
        return self.fallback(heights)

    def on_full(self, col):
        self.full_cols.add(col)
        if self.forced_hidden is not None or not self.has_hidden():
            return
        try:
            _, _, heights = self.rebuild()
        except Exception:
            return
        if heights[col] == self.H - 1:
            self.forced_hidden = col

    def add_my_move(self, col, row):
        try:
            _, _, heights = self.rebuild()
            exp = heights[col]
            if row != exp and row != exp + 1:
                self.confused = True
        except Exception:
            self.confused = True
        self.my_moves.append(col)

    def choose(self, ms_left, t0):
        try:
            return self._choose(ms_left, t0)
        except Exception:
            return self.fallback()

    def _remain_ms(self, ms_left, t0):
        return ms_left - (time.monotonic() - t0) * 1000.0

    def _hidden_columns(self, my, opp, heights):
        W, H, shift = self.W, self.H, self.SHIFT
        wins = self.wins
        if not self.has_hidden():
            return []
        if self.forced_hidden is not None:
            c = self.forced_hidden
            if 0 <= c < W and heights[c] < H:
                return [c]
        total = sum(heights)
        cells = self.total_cells
        cols = []
        for c in range(W):
            if heights[c] >= H:
                continue
            if total + 1 >= cells:
                continue
            bit = 1 << (c * shift + heights[c])
            if wins(opp | bit):
                continue
            cols.append(c)
        if not cols:
            cols = [c for c in range(W) if heights[c] < H]
        return cols

    def _priors(self, my, opp, heights, cols):
        if not cols:
            return {}
        if len(cols) == 1:
            return {cols[0]: 1.0}
        W, H, shift = self.W, self.H, self.SHIFT
        wins = self.wins
        evaluate = self.evaluate
        center = self.center

        # Board before my last move: what the opponent could actually see.
        my_b, opp_b, h_b = my, opp, heights
        if self.my_moves:
            lc = self.my_moves[-1]
            if 0 <= lc < W and heights[lc] > 0:
                r = heights[lc] - 1
                bit = 1 << (lc * shift + r)
                if my & bit:
                    h_b = heights[:]
                    h_b[lc] = r
                    my_b = my ^ bit

        def threats_of(bb, hs):
            out = []
            for c in range(W):
                if hs[c] < H and wins(bb | (1 << (c * shift + hs[c]))):
                    out.append(c)
            return out

        vis_threats = threats_of(my_b, h_b)
        true_threats = threats_of(my, heights)

        scores = {}
        for c in cols:
            bit = 1 << (c * shift + heights[c])
            new_opp = opp | bit
            s = evaluate(new_opp, my)
            s += int(28 * (1.0 - abs(c - center) / max(center, 0.5)))
            # Threats this drop creates for them.
            hs2 = heights[:]
            hs2[c] += 1
            tcount = 0
            for c2 in range(W):
                if hs2[c2] < H and wins(new_opp | (1 << (c2 * shift + hs2[c2]))):
                    tcount += 1
                    if tcount >= 2:
                        break
            if tcount >= 2:
                s += 420
            elif tcount == 1:
                s += 160
            if len(true_threats) == 1 and c == true_threats[0]:
                if c in vis_threats:
                    s += 900
                else:
                    s += 180
            elif c in true_threats:
                s += 80
            scores[c] = s

        m = max(scores.values())
        weights = {}
        for c, s in scores.items():
            diff = (s - m) / 16.0
            if diff < -14:
                weights[c] = 2.0 ** -14
            else:
                weights[c] = 2.0 ** diff
        return weights

    def _choose(self, ms_left, t0):
        W, H = self.W, self.H
        shift = self.SHIFT
        wins = self.wins
        evaluate = self.evaluate
        base = self.base

        if not self.my_moves and not self.confused:
            return W // 2

        remain = self._remain_ms(ms_left, t0)
        my, opp, heights = self.rebuild()

        if self.confused and remain < 800:
            return self.fallback(heights)

        hidden_cols = self._hidden_columns(my, opp, heights)
        if self.has_hidden() and hidden_cols:
            weights = self._priors(my, opp, heights, hidden_cols)
            items = sorted(
                ((weights.get(c, 1.0), c) for c in hidden_cols),
                key=lambda t: -t[0],
            )
            total_w = sum(w for w, _ in items) or 1.0
            kept = []
            cum = 0.0
            for i, (w, c) in enumerate(items):
                frac = w / total_w
                if i < 3 or frac >= 0.055 or cum < 0.94 * total_w:
                    kept.append((w, c))
                    cum += w
                else:
                    break
            kept = kept[:8]
            worlds = []
            for w, c in kept:
                hs = heights[:]
                bit = 1 << (c * shift + hs[c])
                hs[c] += 1
                worlds.append(World(my, opp | bit, hs, w, c))
        else:
            worlds = [World(my, opp, heights[:], 1.0, -1)]

        tw = sum(w.weight for w in worlds) or 1.0
        for w in worlds:
            w.weight /= tw
        worlds.sort(key=lambda w: -w.weight)

        candidates = []
        for c in self.center_order:
            if c in self.full_cols or heights[c] >= H:
                continue
            if any(w.heights[c] < H for w in worlds):
                candidates.append(c)
        if not candidates:
            return self.fallback(heights)

        def fast_pick():
            win_w = [0.0] * W
            block_w = [0.0] * W
            for world in worlds:
                ww = world.weight
                hs = world.heights
                for c in candidates:
                    if hs[c] < H and wins(world.my | (1 << (base[c] + hs[c]))):
                        win_w[c] += ww
                threats = []
                for c in range(W):
                    if hs[c] < H and wins(world.opp | (1 << (base[c] + hs[c]))):
                        threats.append(c)
                if len(threats) == 1 and threats[0] in candidates:
                    # Only count the block if playing it is legal in this world.
                    if hs[threats[0]] < H:
                        block_w[threats[0]] += ww
            best_win = max(candidates, key=lambda c: win_w[c])
            if win_w[best_win] > 0.45:
                return best_win
            best_block = max(candidates, key=lambda c: block_w[c])
            if block_w[best_block] > 0.12:
                return best_block
            return candidates[0]

        if remain < 140:
            return fast_pick()

        check_forks = remain >= 220

        def opponent_can_fork(obb, mbb, hs):
            for c in range(W):
                h = hs[c]
                if h >= H:
                    continue
                bit = 1 << (base[c] + h)
                new_opp = obb | bit
                if wins(new_opp):
                    return True
                hs[c] = h + 1
                threats = 0
                fork = False
                for c2 in range(W):
                    hh = hs[c2]
                    if hh >= H:
                        continue
                    if wins(new_opp | (1 << (base[c2] + hh))):
                        threats += 1
                        if threats >= 2:
                            fork = True
                            break
                hs[c] = h
                if fork:
                    return True
            return False

        def tactical_one(world, col):
            hs = world.heights
            h = hs[col]
            if h >= H:
                return None
            bit = 1 << (base[col] + h)
            new_my = world.my | bit
            if wins(new_my):
                return MATE
            # Local copy so we never corrupt the world.
            local = hs[:]
            local[col] = h + 1
            opp_win = False
            my_threats = 0
            for c2 in range(W):
                hh = local[c2]
                if hh >= H:
                    continue
                b2 = 1 << (base[c2] + hh)
                if wins(world.opp | b2):
                    opp_win = True
                    break
                if wins(new_my | b2):
                    my_threats += 1
            if opp_win:
                return -MATE
            if my_threats >= 2:
                return MATE - 2
            if sum(local) >= self.total_cells:
                return 0
            if check_forks and opponent_can_fork(world.opp, new_my, local):
                return -MATE + 6
            return evaluate(new_my, world.opp)

        details = {}
        evs = {}
        for col in candidates:
            acc = 0.0
            illegal_w = 0.0
            scores = []
            for world in worlds:
                sc = tactical_one(world, col)
                if sc is None:
                    illegal_w += world.weight
                    acc += world.weight * (-FULL_PENALTY)
                    scores.append(-FULL_PENALTY)
                else:
                    acc += world.weight * sc
                    scores.append(sc)
            ev = acc + (W - abs(col - self.center)) * 0.01
            details[col] = scores
            evs[col] = ev

        def guaranteed(col):
            scs = details[col]
            if any(s <= -FULL_PENALTY + 1 and s >= -FULL_PENALTY - 1 for s in scs):
                # illegal in some world — not a placed guaranteed win
                if any(s <= -FULL_PENALTY // 2 and s >= -FULL_PENALTY - 1 for s in scs):
                    return False
            return all(s >= MATE - 10 for s in scs)

        for col in candidates:
            if guaranteed(col):
                return col

        ordered = sorted(candidates, key=lambda c: -evs[c])
        tactical_best = ordered[0]

        # Unique safe answer to an immediate threat: play it, save the clock.
        def imm_loss(col):
            return any(s <= -MATE + 20 for s in details[col])

        safe_moves = [c for c in candidates if not imm_loss(c)]
        if len(safe_moves) == 1 and any(imm_loss(c) for c in candidates):
            # Forced block (or the only non-losing drop). Still take a universal
            # win if one exists — already returned above.
            return safe_moves[0]

        remain = self._remain_ms(ms_left, t0)
        if remain < 520:
            return tactical_best

        filled = len(self.my_moves) + len(self.opp_moves) + (1 if self.has_hidden() else 0)
        empties = max(1, self.total_cells - filled)
        est_moves = max(2, empties // 2)
        usable = remain - 450
        if usable < 50:
            return tactical_best
        budget_ms = usable / est_moves * 1.35
        if empties <= 16:
            budget_ms = max(budget_ms, min(usable * 0.42, 1600))
        budget_ms = max(70.0, min(budget_ms, 1700.0, usable * 0.38))
        deadline = time.monotonic() + budget_ms / 1000.0

        tt = {}
        killer = [-1] * 96
        history = [0] * W
        nodes = [0]
        total_cells = self.total_cells
        move_order_base = self.center_order
        center_index = self.center_index

        def norm_out(val, ply):
            if val > MATE - MATE_BAND:
                return val + ply
            if val < -MATE + MATE_BAND:
                return val - ply
            return val

        def norm_in(val, ply):
            if val > MATE - MATE_BAND:
                return val - ply
            if val < -MATE + MATE_BAND:
                return val + ply
            return val

        def negamax(my_bb, opp_bb, hs, n_pieces, depth, ply, alpha, beta):
            nodes[0] += 1
            if (nodes[0] & 1023) == 0:
                if time.monotonic() >= deadline or nodes[0] > 1_500_000:
                    raise SearchTimeout
                if len(tt) > 350_000:
                    tt.clear()

            key = (my_bb, opp_bb)
            entry = tt.get(key)
            tt_move = entry[3] if entry else -1
            if entry and entry[0] >= depth:
                ed, ev, ef, em = entry
                ev = norm_in(ev, ply)
                if ef == EXACT:
                    return ev
                if ef == LOWER and ev >= beta:
                    return ev
                if ef == UPPER and ev <= alpha:
                    return ev

            alpha_orig = alpha
            legal = []
            opp_threats = []
            for c in move_order_base:
                h = hs[c]
                if h >= H:
                    continue
                bit = 1 << (base[c] + h)
                if wins(my_bb | bit):
                    return MATE - ply
                legal.append(c)
                if wins(opp_bb | bit):
                    opp_threats.append(c)

            if not legal:
                return 0
            if len(opp_threats) >= 2:
                return -MATE + ply + 1

            if depth <= 0:
                if len(opp_threats) == 1:
                    c = opp_threats[0]
                    bit = 1 << (base[c] + hs[c])
                    if n_pieces + 1 >= total_cells:
                        return 0
                    hs[c] += 1
                    try:
                        val = evaluate(my_bb | bit, opp_bb) - 6
                    finally:
                        hs[c] -= 1
                    return val
                return evaluate(my_bb, opp_bb)

            if len(opp_threats) == 1:
                moves = opp_threats
            else:
                kmove = killer[ply] if ply < 96 else -1

                def mkey(c):
                    tier = 2
                    if c == tt_move:
                        tier = 0
                    elif c == kmove:
                        tier = 1
                    return (tier, -history[c], center_index[c])

                moves = sorted(legal, key=mkey)

            best = -INF
            best_move = moves[0]
            for c in moves:
                bit = 1 << (base[c] + hs[c])
                new_my = my_bb | bit
                hs[c] += 1
                try:
                    if n_pieces + 1 >= total_cells:
                        val = 0
                    else:
                        val = -negamax(
                            opp_bb,
                            new_my,
                            hs,
                            n_pieces + 1,
                            depth - 1,
                            ply + 1,
                            -beta,
                            -alpha,
                        )
                finally:
                    hs[c] -= 1
                if val > best:
                    best = val
                    best_move = c
                if val > alpha:
                    alpha = val
                if alpha >= beta:
                    if ply < 96:
                        killer[ply] = c
                    history[c] += depth * depth
                    break

            if best <= alpha_orig:
                flag = UPPER
            elif best >= beta:
                flag = LOWER
            else:
                flag = EXACT
            stored = norm_out(best, ply)
            old = tt.get(key)
            if old is None or old[0] <= depth:
                tt[key] = (depth, stored, flag, best_move)
            return best

        def score_in_world(world, col, depth):
            h = world.heights[col]
            if h >= H:
                return None
            bit = 1 << (base[col] + h)
            new_my = world.my | bit
            if wins(new_my):
                return MATE
            if world.n_pieces + 1 >= total_cells:
                return 0
            hs = world.heights[:]
            hs[col] = h + 1
            return -negamax(
                world.opp,
                new_my,
                hs,
                world.n_pieces + 1,
                depth - 1,
                1,
                -INF,
                INF,
            )

        best_move = tactical_best
        best_ev = evs[tactical_best]
        moves = ordered[:]
        max_depth = min(14, max(3, empties + 1))
        total_weight = 1.0

        try:
            for depth in range(1, max_depth + 1):
                if time.monotonic() >= deadline:
                    break
                # Re-seed TT ordering with previous best by searching it first.
                local_best = None
                local_ev = -INF
                local_evs = {}
                for col in moves:
                    if time.monotonic() >= deadline:
                        raise SearchTimeout
                    wsum = 0.0
                    wseen = 0.0
                    illegal_w = 0.0
                    aborted = False
                    for wi, world in enumerate(worlds):
                        if time.monotonic() >= deadline:
                            raise SearchTimeout
                        if wi < 4 or world.weight >= 0.14:
                            d = depth
                        else:
                            d = depth if depth <= 2 else 2
                        sc = score_in_world(world, col, d)
                        if sc is None:
                            illegal_w += world.weight
                            wsum += world.weight * (-FULL_PENALTY)
                        else:
                            wsum += world.weight * sc
                        wseen += world.weight
                        remain_w = total_weight - wseen
                        upper = wsum + remain_w * (MATE - 1)
                        if local_best is not None and upper < local_ev - 0.5:
                            aborted = True
                            break
                    if aborted:
                        continue
                    ev = wsum + (W - abs(col - self.center)) * 0.01
                    local_evs[col] = ev
                    if ev > local_ev:
                        local_ev = ev
                        local_best = col
                if local_best is None:
                    break
                best_move = local_best
                best_ev = local_ev
                # Order next iteration by this depth's scores; unseen moves last.
                moves.sort(key=lambda c: -local_evs.get(c, -INF))
                if local_ev > MATE - MATE_BAND:
                    break
                if local_ev < -MATE + MATE_BAND and depth >= 2:
                    break
        except SearchTimeout:
            pass

        # Safety: don't trust a search move that immediately loses in many more
        # worlds than the tactical choice, unless the search proved a win.
        def loss_rate(col):
            scs = details.get(col)
            if not scs:
                return 1.0
            bad = sum(1 for s in scs if s <= -MATE + 30)
            return bad / len(scs)

        if best_ev < MATE - MATE_BAND:
            if loss_rate(best_move) > loss_rate(tactical_best) + 0.2 and loss_rate(best_move) >= 0.25:
                return tactical_best
        return best_move


class SearchTimeout(Exception):
    pass


def consume_rows(n, recv):
    for _ in range(n):
        if recv() is None:
            return False
    return True


def play_game(W, H, side, recv, send):
    state = Game(W, H, side)
    while True:
        line = recv()
        if line is None:
            return None
        if line == "TOURNAMENT_END":
            return "END"
        if line.startswith("RESULT"):
            consume_rows(H, recv)
            return None
        if not line.startswith("TURN"):
            continue
        parts = line.split()
        rev = "-"
        ms_left = 20000
        try:
            rev = parts[1]
            ms_left = int(parts[2])
        except Exception:
            pass
        if rev != "-":
            try:
                state.opp_moves.append(int(rev))
            except Exception:
                state.confused = True
        state.forced_hidden = None
        turn_t0 = time.monotonic()
        full_tries = 0
        while True:
            try:
                col = state.choose(ms_left, turn_t0)
            except Exception:
                col = state.fallback()
            try:
                col = state.sanitize(col)
            except Exception:
                col = 0
                for c in range(W):
                    if c not in state.full_cols:
                        col = c
                        break
            send("DROP %d" % col)
            resp = recv()
            if resp is None:
                return None
            if resp == "TOURNAMENT_END":
                return "END"
            if resp == "FULL":
                state.on_full(col)
                full_tries += 1
                if full_tries > W + 1:
                    # Unrecoverable this game; an illegal drop ends it cleanly.
                    send("DROP %d" % col)
                    resp2 = recv()
                    if resp2 is None:
                        return None
                    if resp2.startswith("RESULT"):
                        consume_rows(H, recv)
                        return None
                    return None
                continue
            if resp.startswith("LANDED"):
                try:
                    row = int(resp.split()[1])
                except Exception:
                    row = -1
                state.add_my_move(col, row)
                break
            if resp.startswith("RESULT"):
                consume_rows(H, recv)
                return None
            # Unexpected token: stop this game's turn loop and hope for RESULT.
            if resp.startswith("GAME"):
                return None
    return None


def main():
    try:
        name = os.environ["BOTNAME"]
    except KeyError:
        sys.exit(1)
    if not name:
        sys.exit(1)

    sock = None
    for host in ("127.0.0.1", "localhost"):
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
        sock.sendall(name.encode("ascii") + b"\n")
        reader = sock.makefile("r", encoding="ascii", newline="\n")

        def recv():
            line = reader.readline()
            if not line:
                return None
            return line.rstrip("\r\n")

        def send(s):
            sock.sendall(s.encode("ascii") + b"\n")

        while True:
            line = recv()
            if line is None or line == "TOURNAMENT_END":
                break
            if not line.startswith("GAME"):
                continue
            parts = line.split()
            try:
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
            except Exception:
                break
            if W < 1 or H < 1 or W > 32 or H > 32:
                break
            ret = play_game(W, H, side, recv, send)
            if ret == "END":
                break
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
