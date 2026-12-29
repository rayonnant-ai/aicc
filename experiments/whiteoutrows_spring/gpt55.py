# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI ChatGPT
import os
import socket
import sys
import time


WIN_SCORE = 100_000_000


class WhiteoutGame:
    def __init__(self, game_no, width, height, side):
        self.game_no = game_no
        self.W = width
        self.H = height
        self.side = side
        self.S = height + 1
        self.total_cells = width * height

        self.my_cols = []
        self.opp_cols = []
        self.my_rows = []
        self.full_attempted = set()

        self.cell_bits = [[1 << (c * self.S + r) for r in range(height)] for c in range(width)]
        self.col_masks = []
        for c in range(width):
            mask = 0
            for r in range(height):
                mask |= self.cell_bits[c][r]
            self.col_masks.append(mask)

        self.directions = (1, self.S, self.S + 1, self.S - 1)
        self.lines = []
        self._precompute_lines()

        center2 = width - 1
        self.center_order = sorted(range(width), key=lambda c: (abs(2 * c - center2), c))
        self.center_score = [width - abs(2 * c - center2) for c in range(width)]

        self.turn_base = (0, 0, tuple([0] * width))
        self.turn_start = time.monotonic()
        self.turn_forced_hidden = None
        self.cache = {}
        self.nodes = 0
        self.deadline = 0.0
        self.time_up = False

    def _precompute_lines(self):
        W, H = self.W, self.H
        for c in range(W):
            for r in range(H):
                if c + 3 < W:
                    cells = [(c + i, r, self.cell_bits[c + i][r]) for i in range(4)]
                    self.lines.append((sum(b for _, _, b in cells), cells))
                if r + 3 < H:
                    cells = [(c, r + i, self.cell_bits[c][r + i]) for i in range(4)]
                    self.lines.append((sum(b for _, _, b in cells), cells))
                if c + 3 < W and r + 3 < H:
                    cells = [(c + i, r + i, self.cell_bits[c + i][r + i]) for i in range(4)]
                    self.lines.append((sum(b for _, _, b in cells), cells))
                if c + 3 < W and r - 3 >= 0:
                    cells = [(c + i, r - i, self.cell_bits[c + i][r - i]) for i in range(4)]
                    self.lines.append((sum(b for _, _, b in cells), cells))

    def has_win(self, bits):
        for d in self.directions:
            m = bits & (bits >> d)
            if m & (m >> (2 * d)):
                return True
        return False

    def start_turn(self, reveal_token):
        if reveal_token != "-":
            try:
                self.opp_cols.append(int(reveal_token))
            except ValueError:
                pass
        self.turn_base = self.build_base()
        self.turn_forced_hidden = None
        self.turn_start = time.monotonic()

    def record_landed(self, col, row):
        self.my_cols.append(col)
        self.my_rows.append(row)

    def record_full(self, col):
        self.full_attempted.add(col)
        self.turn_forced_hidden = col

    def hidden_exists(self):
        if self.side == "A":
            return len(self.my_cols) > len(self.opp_cols)
        return len(self.my_cols) == len(self.opp_cols)

    def build_base(self):
        my_bits = 0
        opp_bits = 0
        heights = [0] * self.W

        def add_piece(owner, col):
            nonlocal my_bits, opp_bits
            if not (0 <= col < self.W):
                return
            r = heights[col]
            if r >= self.H:
                return
            b = self.cell_bits[col][r]
            if owner == 1:
                my_bits |= b
            else:
                opp_bits |= b
            heights[col] = r + 1

        if self.side == "A":
            for i, c in enumerate(self.my_cols):
                add_piece(1, c)
                if i < len(self.opp_cols):
                    add_piece(2, self.opp_cols[i])
        else:
            n = max(len(self.my_cols), len(self.opp_cols))
            for i in range(n):
                if i < len(self.opp_cols):
                    add_piece(2, self.opp_cols[i])
                if i < len(self.my_cols):
                    add_piece(1, self.my_cols[i])

        return my_bits, opp_bits, tuple(heights)

    def _with_piece(self, bits, heights, col):
        r = heights[col]
        b = self.cell_bits[col][r]
        new_heights = list(heights)
        new_heights[col] = r + 1
        return bits | b, tuple(new_heights)

    def _scenario_with_hidden(self, base_my, base_opp, base_heights, col, force_full=False):
        opp = base_opp
        heights = list(base_heights)
        if 0 <= col < self.W and heights[col] < self.H:
            opp |= self.cell_bits[col][heights[col]]
            heights[col] += 1
        if force_full and 0 <= col < self.W:
            while heights[col] < self.H:
                opp |= self.cell_bits[col][heights[col]]
                heights[col] += 1
        return col, base_my, opp, tuple(heights)

    def make_scenarios(self):
        base_my, base_opp, base_heights = self.turn_base
        if not self.hidden_exists():
            return [(None, base_my, base_opp, base_heights)]

        forced = self.turn_forced_hidden
        if forced is not None:
            return [self._scenario_with_hidden(
                base_my, base_opp, base_heights, forced, force_full=(forced in self.full_attempted)
            )]

        scenarios = []
        base_sum = sum(base_heights)
        for c in range(self.W):
            if base_heights[c] >= self.H or c in self.full_attempted:
                continue
            _, my2, opp2, h2 = self._scenario_with_hidden(base_my, base_opp, base_heights, c)
            if self.has_win(opp2):
                continue
            if base_sum + 1 >= self.total_cells:
                continue
            scenarios.append((c, my2, opp2, h2))

        if not scenarios:
            for c in range(self.W):
                if base_heights[c] < self.H and c not in self.full_attempted:
                    scenarios.append(self._scenario_with_hidden(base_my, base_opp, base_heights, c))
        if not scenarios:
            scenarios.append((None, base_my, base_opp, base_heights))
        return scenarios

    def _legal_cols(self, heights):
        return [c for c in self.center_order if heights[c] < self.H and c not in self.full_attempted]

    def _legal_root_cols(self, heights, excluded=None):
        excluded = excluded or set()
        return [
            c for c in self.center_order
            if heights[c] < self.H and c not in self.full_attempted and c not in excluded
        ]

    def _fallback_column(self):
        _, _, heights = self.turn_base
        for c in self.center_order:
            if c not in self.full_attempted and heights[c] < self.H:
                return c
        for c in self.center_order:
            if c not in self.full_attempted:
                return c
        return 0

    def _prepare_search(self, ms_left, scenario_count):
        self.cache = {}
        self.nodes = 0
        self.time_up = False

        elapsed_ms = (time.monotonic() - self.turn_start) * 1000.0
        avail_ms = max(20.0, float(ms_left) - elapsed_ms - 80.0)

        base_pieces = sum(self.turn_base[2])
        if self.hidden_exists():
            base_pieces += 1
        empties = max(1, self.total_cells - base_pieces)
        my_turns_left = max(1, (empties + 1) // 2)
        budget = (avail_ms / 1000.0) * 0.45 / (my_turns_left + 2)
        cap = 0.34 if self.W <= 9 else 0.26
        budget = min(cap, max(0.018, budget))
        if avail_ms < 450:
            budget = min(budget, 0.035)
        self.deadline = time.monotonic() + budget

        if avail_ms < 500:
            exact_depth = 2
            uncertain_depth = 1
        elif avail_ms < 2000:
            exact_depth = 3
            uncertain_depth = 1
        elif avail_ms < 6000:
            exact_depth = 4
            uncertain_depth = 2
        else:
            exact_depth = 5 if self.W <= 9 else 4
            uncertain_depth = 3

        if empties < 16 and avail_ms > 2500:
            exact_depth += 1
            uncertain_depth += 1
        if scenario_count > 7 and self.W >= 10:
            uncertain_depth = min(uncertain_depth, 3)
        return max(1, exact_depth), max(1, uncertain_depth)

    def _check_time(self):
        self.nodes += 1
        if (self.nodes & 2047) == 0 and time.monotonic() > self.deadline:
            self.time_up = True
        return self.time_up

    def choose_move(self, ms_left):
        scenarios = self.make_scenarios()
        exact_depth, uncertain_depth = self._prepare_search(ms_left, len(scenarios))

        if len(scenarios) == 1:
            _, my_bits, opp_bits, heights = scenarios[0]
            return self.choose_exact(my_bits, opp_bits, heights, exact_depth)

        base_my, base_opp, base_heights = self.turn_base
        candidates = [
            c for c in self.center_order
            if c not in self.full_attempted and base_heights[c] < self.H
        ]
        if not candidates:
            return self._fallback_column()

        for c in candidates:
            ok = True
            for _, my_bits, opp_bits, heights in scenarios:
                if heights[c] >= self.H:
                    ok = False
                    break
                my2, _ = self._with_piece(my_bits, heights, c)
                if not self.has_win(my2):
                    ok = False
                    break
            if ok:
                return c

        best_col = candidates[0]
        best_key = None

        for c in candidates:
            vals = []
            full_count = 0
            for _, my_bits, opp_bits, heights in scenarios:
                if heights[c] >= self.H:
                    full_count += 1
                    val = self.root_value_my_to_move(my_bits, opp_bits, heights, uncertain_depth) - 120
                else:
                    my2, h2 = self._with_piece(my_bits, heights, c)
                    if self.has_win(my2):
                        val = WIN_SCORE + uncertain_depth
                    elif sum(h2) >= self.total_cells:
                        val = 0
                    else:
                        val = self.minimax(my2, opp_bits, h2, -1, uncertain_depth, -WIN_SCORE * 2, WIN_SCORE * 2)
                    val += self.center_score[c]
                vals.append(val)

            if not vals:
                continue
            worst = min(vals)
            avg = sum(vals) / len(vals)
            key = (worst, avg, -full_count, self.center_score[c], -c)
            if best_key is None or key > best_key:
                best_key = key
                best_col = c

        return best_col

    def choose_exact(self, my_bits, opp_bits, heights, depth, excluded=None):
        legal = self._legal_root_cols(heights, excluded)
        if not legal:
            return self._fallback_column()

        for c in legal:
            my2, _ = self._with_piece(my_bits, heights, c)
            if self.has_win(my2):
                return c

        opp_wins = []
        for c in legal:
            opp2, _ = self._with_piece(opp_bits, heights, c)
            if self.has_win(opp2):
                opp_wins.append(c)

        elapsed_ms = (time.monotonic() - self.turn_start) * 1000.0
        if len(opp_wins) == 1 and elapsed_ms > 0 and time.monotonic() > self.deadline:
            return opp_wins[0]

        best_col = legal[0]
        best_score = -WIN_SCORE * 3

        for c in legal:
            my2, h2 = self._with_piece(my_bits, heights, c)
            if self.has_win(my2):
                score = WIN_SCORE + depth
            elif sum(h2) >= self.total_cells:
                score = 0
            else:
                score = self.minimax(my2, opp_bits, h2, -1, depth - 1, -WIN_SCORE * 2, WIN_SCORE * 2)
            score += self.center_score[c]
            if score > best_score:
                best_score = score
                best_col = c

        return best_col

    def root_value_my_to_move(self, my_bits, opp_bits, heights, depth):
        if self.has_win(my_bits):
            return WIN_SCORE + depth
        if self.has_win(opp_bits):
            return -WIN_SCORE - depth

        legal = self._legal_cols(heights)
        if not legal:
            return 0

        best = -WIN_SCORE * 3
        for c in legal:
            my2, h2 = self._with_piece(my_bits, heights, c)
            if self.has_win(my2):
                val = WIN_SCORE + depth
            elif sum(h2) >= self.total_cells:
                val = 0
            else:
                val = self.minimax(my2, opp_bits, h2, -1, depth - 1, -WIN_SCORE * 2, WIN_SCORE * 2)
            val += self.center_score[c]
            if val > best:
                best = val
        return best

    def minimax(self, my_bits, opp_bits, heights, side, depth, alpha, beta):
        if self._check_time():
            return self.evaluate(my_bits, opp_bits, heights)

        if self.has_win(my_bits):
            return WIN_SCORE + depth
        if self.has_win(opp_bits):
            return -WIN_SCORE - depth
        if sum(heights) >= self.total_cells:
            return 0

        key = (my_bits, opp_bits, heights, side, depth)
        cached = self.cache.get(key)
        if cached is not None:
            return cached

        legal = self._legal_cols(heights)
        if not legal:
            return 0

        if side == 1:
            for c in legal:
                my2, _ = self._with_piece(my_bits, heights, c)
                if self.has_win(my2):
                    return WIN_SCORE + depth
        else:
            for c in legal:
                opp2, _ = self._with_piece(opp_bits, heights, c)
                if self.has_win(opp2):
                    return -WIN_SCORE - depth

        if depth <= 0:
            return self.evaluate(my_bits, opp_bits, heights)

        cut = False
        if side == 1:
            value = -WIN_SCORE * 3
            for c in legal:
                my2, h2 = self._with_piece(my_bits, heights, c)
                score = self.minimax(my2, opp_bits, h2, -1, depth - 1, alpha, beta)
                if score > value:
                    value = score
                if value > alpha:
                    alpha = value
                if alpha >= beta:
                    cut = True
                    break
        else:
            value = WIN_SCORE * 3
            for c in legal:
                opp2, h2 = self._with_piece(opp_bits, heights, c)
                score = self.minimax(my_bits, opp2, h2, 1, depth - 1, alpha, beta)
                if score < value:
                    value = score
                if value < beta:
                    beta = value
                if alpha >= beta:
                    cut = True
                    break

        if not cut and not self.time_up:
            self.cache[key] = value
        return value

    def _count_winning_moves(self, bits, heights):
        n = 0
        for c in range(self.W):
            if heights[c] < self.H and c not in self.full_attempted:
                if self.has_win(bits | self.cell_bits[c][heights[c]]):
                    n += 1
        return n

    def evaluate(self, my_bits, opp_bits, heights):
        if self.has_win(my_bits):
            return WIN_SCORE
        if self.has_win(opp_bits):
            return -WIN_SCORE

        occ = my_bits | opp_bits
        score = 0
        my_weights = (0, 3, 18, 180, 0)
        opp_weights = (0, 4, 24, 220, 0)

        for mask, cells in self.lines:
            mc = (my_bits & mask).bit_count()
            oc = (opp_bits & mask).bit_count()
            if mc and oc:
                continue
            if mc:
                score += my_weights[mc]
                if mc == 3:
                    for c, r, b in cells:
                        if not (occ & b):
                            if heights[c] == r:
                                score += 2600
                            elif heights[c] < r:
                                score += 260
                            break
            elif oc:
                score -= opp_weights[oc]
                if oc == 3:
                    for c, r, b in cells:
                        if not (occ & b):
                            if heights[c] == r:
                                score -= 3300
                            elif heights[c] < r:
                                score -= 330
                            break

        for c in range(self.W):
            w = self.center_score[c]
            score += (my_bits & self.col_masks[c]).bit_count() * w * 3
            score -= (opp_bits & self.col_masks[c]).bit_count() * w * 3

        my_immediate = self._count_winning_moves(my_bits, heights)
        opp_immediate = self._count_winning_moves(opp_bits, heights)
        if my_immediate:
            score += 9000 * my_immediate
            if my_immediate >= 2:
                score += 22000
        if opp_immediate:
            score -= 11000 * opp_immediate
            if opp_immediate >= 2:
                score -= 28000

        return score


def send_drop(sock, col):
    sock.sendall(("DROP " + str(col) + "\n").encode("ascii"))


def read_line(fileobj):
    data = fileobj.readline()
    if not data:
        return None
    if data.endswith(b"\n"):
        data = data[:-1]
    try:
        return data.decode("ascii")
    except UnicodeDecodeError:
        return None


def play_turn(sock, fileobj, game, parts):
    if len(parts) < 3:
        return "closed"
    reveal = parts[1]
    try:
        ms_left = int(parts[2])
    except ValueError:
        ms_left = 1000

    game.start_turn(reveal)

    while True:
        col = game.choose_move(ms_left)
        if col in game.full_attempted:
            col = game._fallback_column()
        try:
            send_drop(sock, col)
        except OSError:
            return "closed"

        resp = read_line(fileobj)
        if resp is None:
            return "closed"

        if resp == "FULL":
            game.record_full(col)
            continue

        if resp.startswith("LANDED "):
            try:
                row = int(resp.split(" ", 1)[1])
            except ValueError:
                row = 0
            game.record_landed(col, row)
            return "ok"

        if resp.startswith("RESULT "):
            for _ in range(game.H):
                if read_line(fileobj) is None:
                    return "closed"
            return "game_over"

        if resp == "TOURNAMENT_END":
            return "end"

        return "closed"


def valid_bot_name(name):
    if not (1 <= len(name) <= 32):
        return False
    for ch in name:
        if not (ch.isalnum() or ch in "_-"):
            return False
    return True


def main():
    name = os.environ.get("BOTNAME")
    if not name or not valid_bot_name(name):
        sys.exit(1)

    try:
        sock = socket.create_connection(("localhost", 7474))
        sock.sendall(name.encode("ascii") + b"\n")
    except Exception:
        sys.exit(1)

    fileobj = sock.makefile("rb")
    game = None

    try:
        while True:
            line = read_line(fileobj)
            if line is None:
                break
            if not line:
                continue

            parts = line.split(" ")
            kind = parts[0]

            if kind == "GAME":
                if len(parts) >= 5:
                    try:
                        g = int(parts[1])
                        w = int(parts[2])
                        h = int(parts[3])
                        side = parts[4]
                        game = WhiteoutGame(g, w, h, side)
                    except Exception:
                        game = None

            elif kind == "TURN":
                if game is None:
                    break
                result = play_turn(sock, fileobj, game, parts)
                if result == "closed":
                    break
                if result == "end":
                    break
                if result == "game_over":
                    game = None

            elif kind == "RESULT":
                if game is not None:
                    for _ in range(game.H):
                        if read_line(fileobj) is None:
                            break
                game = None

            elif kind == "TOURNAMENT_END":
                break

    finally:
        try:
            fileobj.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
