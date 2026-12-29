# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: OpenAI GPT-5.2

import os
import sys
import socket
import time

sys.setrecursionlimit(10000)


class Game:
    WIN = 1_000_000
    INVALID = -900_000
    INF = 1_000_000_000

    def __init__(self, W, H, side):
        self.W = W
        self.H = H
        self.side = side
        self.shift = H + 1

        self.own_mask = 0
        self.opp_mask = 0
        self.heights = [0] * W
        self.full_answered = set()

        self.own_moves_count = 0

        self.pending_hidden_exists = False
        self.pending_unknown = False

        self.hidden_existed_this_turn = False
        self.unknown_hidden = False
        self.hidden_possible = set()

        self.turn_deadline = time.perf_counter()

        self.col_masks = []
        self.board_mask = 0
        bottom = 0
        cell_mask = (1 << H) - 1

        for c in range(W):
            sh = c * self.shift
            cm = cell_mask << sh
            self.col_masks.append(cm)
            self.board_mask |= cm
            bottom |= 1 << sh

        self.bottom_mask_all = bottom

        center = (W - 1) / 2.0
        self.move_order = sorted(range(W), key=lambda c: (abs(c - center), c))

        self.windows = self._make_windows()
        self.score_table = [0, 2, 12, 80, 10000]

    def _make_windows(self):
        wins = []
        dirs = ((1, 0), (0, 1), (1, 1), (1, -1))
        for r in range(self.H):
            for c in range(self.W):
                for dc, dr in dirs:
                    rr = r + 3 * dr
                    cc = c + 3 * dc
                    if 0 <= rr < self.H and 0 <= cc < self.W:
                        m = 0
                        for i in range(4):
                            m |= 1 << ((c + i * dc) * self.shift + (r + i * dr))
                        wins.append(m)
        return tuple(set(wins))

    def _add_known_opponent(self, c):
        if 0 <= c < self.W and self.heights[c] < self.H:
            bit = 1 << (c * self.shift + self.heights[c])
            if not (self.own_mask & bit):
                self.opp_mask |= bit
            self.heights[c] += 1

    def _fill_column_full(self, c):
        if 0 <= c < self.W and self.heights[c] < self.H:
            for r in range(self.heights[c], self.H):
                bit = 1 << (c * self.shift + r)
                if not (self.own_mask & bit):
                    self.opp_mask |= bit
            self.heights[c] = self.H

    def on_turn(self, revealed_col, ms_left):
        now = time.perf_counter()
        ms = max(0, int(ms_left))
        if ms > 3000:
            reserve_ms = 200
        elif ms > 500:
            reserve_ms = 100
        else:
            reserve_ms = 50
        self.turn_deadline = now + max(0.0, (ms - reserve_ms) / 1000.0)

        if revealed_col != "-":
            c = int(revealed_col)
            if self.pending_hidden_exists:
                if self.pending_unknown:
                    self._add_known_opponent(c)
            else:
                self._add_known_opponent(c)

        if self.side == "A":
            new_hidden = self.own_moves_count > 0
        else:
            new_hidden = True

        self.hidden_existed_this_turn = new_hidden

        if new_hidden:
            self.unknown_hidden = True
            self.hidden_possible = {
                c for c in range(self.W)
                if self.heights[c] < self.H and c not in self.full_answered
            }
            if not self.hidden_possible:
                self.unknown_hidden = False
        else:
            self.unknown_hidden = False
            self.hidden_possible = set()

        self.pending_hidden_exists = False
        self.pending_unknown = False

    def on_full(self, c):
        if 0 <= c < self.W:
            self.full_answered.add(c)

        if self.unknown_hidden:
            if self.heights[c] == self.H - 1 and (c in self.hidden_possible or not self.hidden_possible):
                bit = 1 << (c * self.shift + self.heights[c])
                if not (self.own_mask & bit):
                    self.opp_mask |= bit
                self.heights[c] = self.H
                self.unknown_hidden = False
                self.hidden_possible = set()
            else:
                self._fill_column_full(c)
                self.hidden_possible.discard(c)
                if not self.hidden_possible:
                    self.unknown_hidden = False
        else:
            self._fill_column_full(c)

    def on_landed(self, c, r):
        if not (0 <= c < self.W and 0 <= r < self.H):
            return

        if self.unknown_hidden:
            if r == self.heights[c] + 1:
                bit = 1 << (c * self.shift + self.heights[c])
                if not (self.own_mask & bit):
                    self.opp_mask |= bit
                self.heights[c] += 1
                self.unknown_hidden = False
                self.hidden_possible = set()
            elif r == self.heights[c]:
                self.hidden_possible.discard(c)
            elif r > self.heights[c] + 1:
                while self.heights[c] < r:
                    bit = 1 << (c * self.shift + self.heights[c])
                    if not (self.own_mask & bit):
                        self.opp_mask |= bit
                    self.heights[c] += 1
                self.unknown_hidden = False
                self.hidden_possible = set()

        while self.heights[c] < r:
            bit = 1 << (c * self.shift + self.heights[c])
            if not (self.own_mask & bit):
                self.opp_mask |= bit
            self.heights[c] += 1

        own_bit = 1 << (c * self.shift + r)
        self.own_mask |= own_bit
        self.heights[c] = r + 1
        self.own_moves_count += 1

        self.pending_hidden_exists = self.hidden_existed_this_turn
        self.pending_unknown = self.unknown_hidden if self.hidden_existed_this_turn else False

    def emergency_move(self):
        for c in self.move_order:
            if c not in self.full_answered and self.heights[c] < self.H:
                if (not self.unknown_hidden) or self.heights[c] < self.H - 1 or c not in self.hidden_possible:
                    return c

        for c in self.move_order:
            if c not in self.full_answered and self.heights[c] < self.H:
                return c

        for c in self.move_order:
            if c not in self.full_answered:
                return c

        return self.move_order[0]

    def choose_move(self):
        try:
            return self._choose_move()
        except Exception:
            return self.emergency_move()

    def _choose_move(self):
        perf = time.perf_counter
        now = perf()
        remaining = self.turn_deadline - now

        if remaining <= 0.008:
            return self.emergency_move()

        if self.own_moves_count == 0:
            c = self.move_order[0]
            if c not in self.full_answered and self.heights[c] < self.H:
                return c

        pieces = sum(self.heights) + (1 if self.unknown_hidden else 0)
        rem_cells = max(1, self.W * self.H - pieces)
        own_rem = max(1, rem_cells // 2)

        budget = remaining / max(4, own_rem)
        budget = max(0.02, min(budget, 1.0, remaining * 0.85))
        if budget > remaining - 0.01:
            budget = max(0.005, remaining - 0.01)

        if budget < 0.025:
            return self.emergency_move()

        deadline = now + budget

        W = self.W
        H = self.H
        shift = self.shift
        board_mask = self.board_mask
        bottom = self.bottom_mask_all
        col_masks = self.col_masks
        move_order = self.move_order
        windows = self.windows
        score_table = self.score_table
        own_mask = self.own_mask
        heights = self.heights
        full_answered = self.full_answered

        WIN = self.WIN
        INVALID = self.INVALID
        INF = self.INF

        sh_col = H + 1
        sh_diag_up = H + 2
        sh_diag_down = H

        def is_win(mask):
            m = mask & (mask >> 1) & (mask >> 2) & (mask >> 3)
            if m:
                return True

            m = mask & (mask >> sh_col) & (mask >> (2 * sh_col)) & (mask >> (3 * sh_col))
            if m:
                return True

            m = mask & (mask >> sh_diag_up) & (mask >> (2 * sh_diag_up)) & (mask >> (3 * sh_diag_up))
            if m:
                return True

            m = mask & (mask >> sh_diag_down) & (mask >> (2 * sh_diag_down)) & (mask >> (3 * sh_diag_down))
            if m:
                return True

            return False

        worlds = []

        if self.unknown_hidden:
            poss = self.hidden_possible
            if not poss:
                poss = {c for c in range(W) if heights[c] < H and c not in full_answered}

            for hc in sorted(poss):
                if 0 <= hc < W and heights[hc] < H:
                    bit = 1 << (hc * shift + heights[hc])
                    opp_world = self.opp_mask | bit
                    if is_win(opp_world):
                        continue
                    possible_world = ((own_mask | opp_world) + bottom) & board_mask
                    worlds.append((opp_world, hc, possible_world))

            if not worlds:
                for hc in sorted(poss):
                    if 0 <= hc < W and heights[hc] < H:
                        bit = 1 << (hc * shift + heights[hc])
                        opp_world = self.opp_mask | bit
                        possible_world = ((own_mask | opp_world) + bottom) & board_mask
                        worlds.append((opp_world, hc, possible_world))

        if not worlds:
            possible_world = ((own_mask | self.opp_mask) + bottom) & board_mask
            worlds = [(self.opp_mask, -1, possible_world)]

        legal = [c for c in move_order if c not in full_answered and heights[c] < H]
        if not legal:
            legal = [c for c in move_order if c not in full_answered]
        if not legal:
            legal = list(move_order)

        if len(legal) == 1:
            return legal[0]

        bc = int.bit_count

        def evaluate(own, opp):
            score = 0
            for w in windows:
                a = own & w
                if a:
                    if opp & w:
                        continue
                    score += score_table[bc(a)]
                else:
                    b = opp & w
                    if b:
                        score -= score_table[bc(b)]
            return score

        def has_winning_move(own, opp):
            current = own | opp
            possible = (current + bottom) & board_mask
            if not possible:
                return False
            for cc in move_order:
                bit = possible & col_masks[cc]
                if bit and is_win(own | bit):
                    return True
            return False

        def static_value(col, opp2, possible_world):
            bit = possible_world & col_masks[col]
            if not bit:
                return INVALID

            bot2 = own_mask | bit
            if is_win(bot2):
                return WIN - 1

            if has_winning_move(opp2, bot2):
                return -WIN + 1

            return evaluate(bot2, opp2)

        def combine(vals):
            if not vals:
                return -INF
            avg = sum(vals) / len(vals)
            mn = min(vals)
            return 0.62 * avg + 0.38 * mn

        quick = []
        guaranteed_win = None
        center = (W - 1) / 2.0

        for c in legal:
            vals = []
            for opp2, _, possible_world in worlds:
                vals.append(static_value(c, opp2, possible_world))

            mn = min(vals)
            if mn > WIN // 2:
                guaranteed_win = c
                break

            score = combine(vals)
            score += (W - abs(c - center)) * 0.01
            quick.append((score, c, mn))

        if guaranteed_win is not None:
            return guaranteed_win

        quick.sort(key=lambda x: x[0], reverse=True)
        best_col = quick[0][1]

        if perf() >= deadline:
            return best_col

        if budget < 0.12:
            max_cand = 5
        elif budget < 0.30:
            max_cand = 8
        else:
            max_cand = 11

        ordered = [x[1] for x in quick]
        if len(ordered) > max_cand:
            ordered = ordered[:max_cand]

        class SearchTimeout(Exception):
            pass

        nodes = [0]

        def negamax(own, opp, depth, alpha, beta, ply):
            nodes[0] += 1
            if (nodes[0] & 2047) == 0 and perf() > deadline:
                raise SearchTimeout

            current = own | opp
            possible = (current + bottom) & board_mask
            if not possible:
                return 0

            if depth == 0:
                return evaluate(own, opp)

            best = -INF

            for cc in move_order:
                bit = possible & col_masks[cc]
                if not bit:
                    continue

                new_own = own | bit
                if is_win(new_own):
                    return WIN - ply

                val = -negamax(opp, new_own, depth - 1, -beta, -alpha, ply + 1)
                if val > best:
                    best = val
                if val > alpha:
                    alpha = val
                if alpha >= beta:
                    break

            if best == -INF:
                return 0
            return best

        def deep_value(col, opp2, possible_world, search_depth):
            bit = possible_world & col_masks[col]
            if not bit:
                return INVALID

            bot2 = own_mask | bit
            if is_win(bot2):
                return WIN - 1

            if has_winning_move(opp2, bot2):
                return -WIN + 2

            return -negamax(opp2, bot2, search_depth, -INF, INF, 1)

        def score_search(search_depth):
            best = None
            best_score = -INF

            for c in ordered:
                vals = []
                for opp2, _, possible_world in worlds:
                    if perf() > deadline:
                        raise SearchTimeout
                    vals.append(deep_value(c, opp2, possible_world, search_depth))

                score = combine(vals)
                score += (W - abs(c - center)) * 0.01

                if score > best_score:
                    best_score = score
                    best = c

            return best, best_score

        pair_count = len(worlds) * len(ordered)

        if len(worlds) == 1:
            max_sd = 0
            if budget > 0.06:
                max_sd = 1
            if budget > 0.12:
                max_sd = 2
            if budget > 0.25:
                max_sd = 3
            if budget > 0.50:
                max_sd = 4
            if budget > 0.90:
                max_sd = 5
        else:
            max_sd = 0
            if budget > 0.08:
                max_sd = 1
            if budget > 0.22 and pair_count <= 100:
                max_sd = 2
            if budget > 0.50 and pair_count <= 60:
                max_sd = 3
            if budget > 0.85 and pair_count <= 25:
                max_sd = 4

        for sd in range(1, max_sd + 1):
            if perf() > deadline - 0.02:
                break
            try:
                col, _ = score_search(sd)
                if col is not None:
                    best_col = col
            except SearchTimeout:
                break

        return best_col


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)

    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
    if len(name) < 1 or len(name) > 32 or any(ch not in allowed for ch in name):
        sys.exit(1)

    try:
        sock = socket.create_connection(("localhost", 7474))
    except OSError:
        sys.exit(1)

    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass

    sock.sendall(name.encode("ascii") + b"\n")
    f = sock.makefile("rb")

    game = None

    while True:
        raw = f.readline()
        if not raw:
            break

        line = raw.decode("ascii", "replace").strip()
        if not line:
            continue

        if line.startswith("GAME"):
            parts = line.split()
            if len(parts) >= 5:
                game = Game(int(parts[2]), int(parts[3]), parts[4])

        elif line.startswith("TURN"):
            if game is None:
                continue

            parts = line.split()
            if len(parts) < 3:
                continue

            revealed = parts[1]
            ms_left = int(parts[2])

            game.on_turn(revealed, ms_left)

            try:
                col = game.choose_move()
            except Exception:
                col = game.emergency_move()

            sock.sendall(("DROP %d\n" % col).encode("ascii"))

            while True:
                raw2 = f.readline()
                if not raw2:
                    try:
                        sock.close()
                    except OSError:
                        pass
                    return

                line2 = raw2.decode("ascii", "replace").strip()
                if not line2:
                    continue

                if line2.startswith("FULL"):
                    game.on_full(col)
                    try:
                        col = game.choose_move()
                    except Exception:
                        col = game.emergency_move()
                    sock.sendall(("DROP %d\n" % col).encode("ascii"))

                elif line2.startswith("LANDED"):
                    parts2 = line2.split()
                    if len(parts2) >= 2:
                        r = int(parts2[1])
                        game.on_landed(col, r)
                    break

                elif line2.startswith("RESULT"):
                    if game is not None:
                        for _ in range(game.H):
                            raw3 = f.readline()
                            if not raw3:
                                try:
                                    sock.close()
                                except OSError:
                                    pass
                                return
                    break

                elif line2 == "TOURNAMENT_END":
                    try:
                        sock.close()
                    except OSError:
                        pass
                    return

        elif line.startswith("RESULT"):
            if game is not None:
                for _ in range(game.H):
                    raw = f.readline()
                    if not raw:
                        try:
                            sock.close()
                        except OSError:
                            pass
                        return

        elif line == "TOURNAMENT_END":
            break

    try:
        sock.close()
    except OSError:
        pass


if __name__ == "__main__":
    main()
