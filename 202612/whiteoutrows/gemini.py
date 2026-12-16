# bot author: Gemini 4 Argon (google/gemini-4-argon via OpenRouter)
# bot author: Gemini 2.5 Pro
import math
import os
import socket
import sys
import time

WIN_SCORE = 100000
MATE_THRESHOLD = WIN_SCORE - 500
TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2


class TimeOutException(Exception):
    pass


class BoardConfig:
    __slots__ = (
        "W",
        "H",
        "stride",
        "d_horiz",
        "d_diag1",
        "d_diag2",
        "bottom_col",
        "col_mask",
        "top_cell_col",
        "bottom_mask",
        "board_mask",
        "col_order",
        "col_order_masks",
        "pst_mask1",
        "pst_mask2",
        "pst_mask4",
        "even_row_mask",
        "odd_row_mask",
    )

    def __init__(self, W: int, H: int):
        self.W = W
        self.H = H
        stride = H + 3
        self.stride = stride
        self.d_horiz = stride
        self.d_diag1 = stride - 1
        self.d_diag2 = stride + 1

        bottom_col = [1 << (c * stride) for c in range(W)]
        col_mask = [((1 << H) - 1) << (c * stride) for c in range(W)]
        top_cell_col = [1 << (c * stride + H - 1) for c in range(W)]

        self.bottom_col = bottom_col
        self.col_mask = col_mask
        self.top_cell_col = top_cell_col
        self.bottom_mask = sum(bottom_col)
        self.board_mask = sum(col_mask)

        col_order = sorted(range(W), key=lambda c: (abs(2 * c - (W - 1)), c))
        self.col_order = tuple(col_order)
        self.col_order_masks = tuple((c, col_mask[c]) for c in col_order)

        # Compute exact number of 4-in-a-row windows passing through each cell
        counts = [[0] * W for _ in range(H)]
        for r in range(H):
            for c in range(W):
                if c + 3 < W:
                    for k in range(4):
                        counts[r][c + k] += 1
                if r + 3 < H:
                    for k in range(4):
                        counts[r + k][c] += 1
                if c + 3 < W and r + 3 < H:
                    for k in range(4):
                        counts[r + k][c + k] += 1
                if c + 3 < W and r - 3 >= 0:
                    for k in range(4):
                        counts[r - k][c + k] += 1

        pst_mask1 = 0
        pst_mask2 = 0
        pst_mask4 = 0
        even_row_mask = 0
        odd_row_mask = 0
        for c in range(W):
            for r in range(H):
                bit = 1 << (c * stride + r)
                if (r & 1) == 0:
                    even_row_mask |= bit
                else:
                    odd_row_mask |= bit
                w = max(0, min(7, (counts[r][c] - 2) // 2))
                if w & 1:
                    pst_mask1 |= bit
                if w & 2:
                    pst_mask2 |= bit
                if w & 4:
                    pst_mask4 |= bit

        self.pst_mask1 = pst_mask1
        self.pst_mask2 = pst_mask2
        self.pst_mask4 = pst_mask4
        self.even_row_mask = even_row_mask
        self.odd_row_mask = odd_row_mask

    def winning_positions(self, p: int, mask: int) -> int:
        # Vertical
        r = (p << 1) & (p << 2) & (p << 3)

        # Horizontal
        d = self.d_horiz
        s = (p << d) & (p << (2 * d))
        r |= s & ((p << (3 * d)) | (p >> d))
        s2 = s >> (3 * d)
        r |= s2 & ((p >> (3 * d)) | (p << d))

        # Diagonal \
        d = self.d_diag1
        s = (p << d) & (p << (2 * d))
        r |= s & ((p << (3 * d)) | (p >> d))
        s2 = s >> (3 * d)
        r |= s2 & ((p >> (3 * d)) | (p << d))

        # Diagonal /
        d = self.d_diag2
        s = (p << d) & (p << (2 * d))
        r |= s & ((p << (3 * d)) | (p >> d))
        s2 = s >> (3 * d)
        r |= s2 & ((p >> (3 * d)) | (p << d))

        return r & (self.board_mask ^ mask)

    def has_won(self, p: int) -> bool:
        m = p & (p >> 1)
        if m & (m >> 2):
            return True
        d = self.d_horiz
        m = p & (p >> d)
        if m & (m >> (2 * d)):
            return True
        d = self.d_diag1
        m = p & (p >> d)
        if m & (m >> (2 * d)):
            return True
        d = self.d_diag2
        m = p & (p >> d)
        if m & (m >> (2 * d)):
            return True
        return False

    def evaluate(
        self,
        my_bb: int,
        opp_bb: int,
        my_win: int,
        opp_win: int,
        my_fav_mask: int,
        opp_fav_mask: int,
    ) -> int:
        board_mask = self.board_mask

        # Filter out threats directly above the opponent's threat
        eff_my_win = my_win & ~(opp_win << 1)
        eff_opp_win = opp_win & ~(my_win << 1)

        my_threats = eff_my_win.bit_count()
        opp_threats = eff_opp_win.bit_count()

        # Stacked vertical threats (double threats in the same column)
        my_stacked = (eff_my_win & (eff_my_win >> 1)).bit_count()
        opp_stacked = (eff_opp_win & (eff_opp_win >> 1)).bit_count()

        # Parity favored threats
        my_parity = (eff_my_win & my_fav_mask).bit_count()
        opp_parity = (eff_opp_win & opp_fav_mask).bit_count()

        # Open 4-window 2-in-a-row potential
        avail_my = board_mask ^ opp_bb
        avail_opp = board_mask ^ my_bb
        my_ge2 = 0
        opp_ge2 = 0

        for d in (1, self.d_horiz, self.d_diag1, self.d_diag2):
            d2 = 2 * d

            m = avail_my & (avail_my >> d)
            open4 = m & (m >> d2)
            if open4:
                or01 = my_bb | (my_bb >> d)
                and01 = my_bb & (my_bb >> d)
                or23 = or01 >> d2
                and23 = and01 >> d2
                my_ge2 += (open4 & (and01 | and23 | (or01 & or23))).bit_count()

            m = avail_opp & (avail_opp >> d)
            open4 = m & (m >> d2)
            if open4:
                or01 = opp_bb | (opp_bb >> d)
                and01 = opp_bb & (opp_bb >> d)
                or23 = or01 >> d2
                and23 = and01 >> d2
                opp_ge2 += (open4 & (and01 | and23 | (or01 & or23))).bit_count()

        # Piece-square centrality
        pst = (
            (
                (my_bb & self.pst_mask1).bit_count()
                - (opp_bb & self.pst_mask1).bit_count()
            )
            + 2
            * (
                (my_bb & self.pst_mask2).bit_count()
                - (opp_bb & self.pst_mask2).bit_count()
            )
            + 4
            * (
                (my_bb & self.pst_mask4).bit_count()
                - (opp_bb & self.pst_mask4).bit_count()
            )
        )

        return (
            28 * (my_threats - opp_threats)
            + 18 * (my_parity - opp_parity)
            + 95 * (my_stacked - opp_stacked)
            + 7 * (my_ge2 - opp_ge2)
            + 3 * pst
        )


BOARD_CONFIGS: dict[tuple[int, int], BoardConfig] = {}


def get_board_config(W: int, H: int) -> BoardConfig:
    key = (W, H)
    cfg = BOARD_CONFIGS.get(key)
    if cfg is None:
        cfg = BoardConfig(W, H)
        BOARD_CONFIGS[key] = cfg
    return cfg


class SearchEngine:

    def __init__(self, cfg: BoardConfig, side: str):
        self.cfg = cfg
        self.side = side
        self.is_first = side == "A"
        self.tt: dict[int, tuple[int, int, int, int]] = {}
        self.nodes = 0
        self.deadline = 0.0

    def reset_tt_if_large(self):
        if len(self.tt) > 350000:
            self.tt.clear()

    def alphabeta(
        self,
        my_bb: int,
        mask: int,
        my_win: int,
        ply: int,
        depth: int,
        alpha: int,
        beta: int,
        max_ext_ply: int,
        my_is_first: bool,
    ) -> int:
        self.nodes += 1
        if (self.nodes & 511) == 0:
            if time.perf_counter() >= self.deadline:
                raise TimeOutException()

        cfg = self.cfg
        possible = (mask + cfg.bottom_mask) & cfg.board_mask
        if not possible:
            return 0

        opp_bb = mask ^ my_bb
        opp_win = cfg.winning_positions(opp_bb, mask)

        forced = possible & opp_win
        if forced:
            if forced & (forced - 1):
                return -(WIN_SCORE - (ply + 2))
            non_losing = forced & ~(opp_win >> 1)
            if not non_losing:
                return -(WIN_SCORE - (ply + 2))
            # Single forced move
            next_depth = depth if ply < max_ext_ply else depth - 1
            if next_depth < 0:
                next_depth = 0
            child_my_win = opp_win ^ forced
            return -self.alphabeta(
                opp_bb,
                mask | non_losing,
                child_my_win,
                ply + 1,
                next_depth,
                -beta,
                -alpha,
                max_ext_ply,
                not my_is_first,
            )

        non_losing = possible & ~(opp_win >> 1)
        if not non_losing:
            return -(WIN_SCORE - (ply + 2))

        # Mate distance pruning
        max_val = WIN_SCORE - (ply + 3)
        if beta > max_val:
            beta = max_val
            if alpha >= beta:
                return beta
        min_val = -(WIN_SCORE - (ply + 2))
        if alpha < min_val:
            alpha = min_val
            if alpha >= beta:
                return alpha

        if depth <= 0:
            if my_is_first:
                return cfg.evaluate(
                    my_bb,
                    opp_bb,
                    my_win,
                    opp_win,
                    cfg.even_row_mask,
                    cfg.odd_row_mask,
                )
            else:
                return cfg.evaluate(
                    my_bb,
                    opp_bb,
                    my_win,
                    opp_win,
                    cfg.odd_row_mask,
                    cfg.even_row_mask,
                )

        # Single move available
        if (non_losing & (non_losing - 1)) == 0:
            return -self.alphabeta(
                opp_bb,
                mask | non_losing,
                opp_win,
                ply + 1,
                depth - 1,
                -beta,
                -alpha,
                max_ext_ply,
                not my_is_first,
            )

        tt_key = my_bb | (mask + cfg.bottom_mask)
        tt_move = 0
        if depth >= 2:
            entry = self.tt.get(tt_key)
            if entry is not None:
                tt_depth, tt_flag, tt_val, tt_move = entry
                if tt_depth >= depth:
                    if tt_val >= MATE_THRESHOLD:
                        tt_val -= ply
                    elif tt_val <= -MATE_THRESHOLD:
                        tt_val += ply
                    if tt_flag == TT_EXACT:
                        return tt_val
                    elif tt_flag == TT_LOWER:
                        if tt_val > alpha:
                            alpha = tt_val
                    elif tt_flag == TT_UPPER:
                        if tt_val < beta:
                            beta = tt_val
                    if alpha >= beta:
                        return alpha

        orig_alpha = alpha
        best_score = -WIN_SCORE - 100
        best_move = 0
        rem_moves = non_losing
        first_move = True

        if tt_move and (rem_moves & tt_move):
            rem_moves ^= tt_move
            first_move = False
            score = -self.alphabeta(
                opp_bb,
                mask | tt_move,
                opp_win,
                ply + 1,
                depth - 1,
                -beta,
                -alpha,
                max_ext_ply,
                not my_is_first,
            )
            best_score = score
            best_move = tt_move
            if score > alpha:
                alpha = score
            if alpha >= beta:
                if depth >= 2:
                    s_val = (
                        score + ply
                        if score >= MATE_THRESHOLD
                        else (score - ply if score <= -MATE_THRESHOLD else score)
                    )
                    self.tt[tt_key] = (depth, TT_LOWER, s_val, tt_move)
                return score

        for _, cmask in cfg.col_order_masks:
            move_bit = rem_moves & cmask
            if not move_bit:
                continue
            if first_move:
                first_move = False
                score = -self.alphabeta(
                    opp_bb,
                    mask | move_bit,
                    opp_win,
                    ply + 1,
                    depth - 1,
                    -beta,
                    -alpha,
                    max_ext_ply,
                    not my_is_first,
                )
            else:
                score = -self.alphabeta(
                    opp_bb,
                    mask | move_bit,
                    opp_win,
                    ply + 1,
                    depth - 1,
                    -alpha - 1,
                    -alpha,
                    max_ext_ply,
                    not my_is_first,
                )
                if alpha < score < beta:
                    score = -self.alphabeta(
                        opp_bb,
                        mask | move_bit,
                        opp_win,
                        ply + 1,
                        depth - 1,
                        -beta,
                        -alpha,
                        max_ext_ply,
                        not my_is_first,
                    )

            if score > best_score:
                best_score = score
                best_move = move_bit
                if score > alpha:
                    alpha = score
                    if alpha >= beta:
                        break

        if depth >= 2:
            if best_score <= orig_alpha:
                flag = TT_UPPER
            elif best_score >= beta:
                flag = TT_LOWER
            else:
                flag = TT_EXACT
            s_val = (
                best_score + ply
                if best_score >= MATE_THRESHOLD
                else (
                    best_score - ply
                    if best_score <= -MATE_THRESHOLD
                    else best_score
                )
            )
            self.tt[tt_key] = (depth, flag, s_val, best_move)

        return best_score

    def eval_branch(
        self,
        my_bb_Sc: int,
        mask_Sc: int,
        my_win_Sc: int,
        m_col: int,
        depth: int,
        asp_center: int | None,
    ) -> int:
        cfg = self.cfg
        cmask = cfg.col_mask[m_col]
        move_bit = (mask_Sc + cfg.bottom_col[m_col]) & cmask

        # Immediate win for us on this turn
        if move_bit & my_win_Sc:
            return WIN_SCORE - 1

        my_bb_Scm = my_bb_Sc | move_bit
        mask_Scm = mask_Sc | move_bit
        opp_bb_Scm = mask_Scm ^ my_bb_Scm
        possible_Scm = (mask_Scm + cfg.bottom_mask) & cfg.board_mask
        if not possible_Scm:
            return 0

        opp_win_Scm = cfg.winning_positions(opp_bb_Scm, mask_Scm)
        # If opponent wins immediately on their next turn
        if opp_win_Scm & possible_Scm:
            return -(WIN_SCORE - 2)

        # Stealth bonus if our move creates a hidden immediate winning threat
        my_win_Scm = cfg.winning_positions(my_bb_Scm, mask_Scm)
        stealth_bonus = 0
        imm_my_threats = my_win_Scm & possible_Scm
        if imm_my_threats:
            if imm_my_threats & (imm_my_threats - 1):
                return WIN_SCORE - 3
            # Single immediate threat created by our hidden move
            if imm_my_threats & cmask:
                stealth_bonus = 20
            else:
                stealth_bonus = 38

        max_ext_ply = depth + 4
        opp_is_first = not self.is_first

        if asp_center is not None and depth >= 4 and abs(asp_center) < 10000:
            # Target score from our perspective is asp_center - stealth_bonus
            center_raw = asp_center - stealth_bonus
            window = 75
            lo = center_raw - window
            hi = center_raw + window
            val = -self.alphabeta(
                opp_bb_Scm,
                mask_Scm,
                opp_win_Scm,
                1,
                depth - 1,
                -hi,
                -lo,
                max_ext_ply,
                opp_is_first,
            )
            if val <= lo:
                val = -self.alphabeta(
                    opp_bb_Scm,
                    mask_Scm,
                    opp_win_Scm,
                    1,
                    depth - 1,
                    -lo,
                    WIN_SCORE,
                    max_ext_ply,
                    opp_is_first,
                )
            elif val >= hi:
                val = -self.alphabeta(
                    opp_bb_Scm,
                    mask_Scm,
                    opp_win_Scm,
                    1,
                    depth - 1,
                    -WIN_SCORE,
                    -hi,
                    max_ext_ply,
                    opp_is_first,
                )
        else:
            val = -self.alphabeta(
                opp_bb_Scm,
                mask_Scm,
                opp_win_Scm,
                1,
                depth - 1,
                -WIN_SCORE,
                WIN_SCORE,
                max_ext_ply,
                opp_is_first,
            )

        if abs(val) < MATE_THRESHOLD:
            val += stealth_bonus
        return val


class GameState:

    def __init__(self, W: int, H: int, side: str):
        self.W = W
        self.H = H
        self.side = side
        self.cfg = get_board_config(W, H)
        self.engine = SearchEngine(self.cfg, side)
        self.my_moves: list[int] = []
        self.opp_moves: list[int] = []
        self.known_full_cols: set[int] = set()
        self.forced_opp_hidden_col: int | None = None

    def reconstruct_boards(
        self,
    ) -> tuple[int, int, list[int], int, int, list[int], int | None]:
        """Reconstructs S_prev (before our last move) and S (after our last move)."""
        cfg = self.cfg
        my_bb = 0
        mask = 0
        heights = [0] * self.W

        my_prev_bb = 0
        mask_prev = 0
        heights_prev = [0] * self.W
        last_my_move = None

        n_my = len(self.my_moves)
        n_opp = len(self.opp_moves)

        if self.side == "A":
            # Sequence: a_0, b_0, a_1, b_1, ..., b_{n_my-2}, a_{n_my-1}
            for i in range(n_my):
                if i == n_my - 1:
                    my_prev_bb = my_bb
                    mask_prev = mask
                    heights_prev = heights[:]
                    last_my_move = self.my_moves[i]

                c_a = self.my_moves[i]
                bit_a = 1 << (c_a * cfg.stride + heights[c_a])
                my_bb |= bit_a
                mask |= bit_a
                heights[c_a] += 1

                if i < n_opp:
                    c_b = self.opp_moves[i]
                    bit_b = 1 << (c_b * cfg.stride + heights[c_b])
                    mask |= bit_b
                    heights[c_b] += 1
        else:
            # Sequence: a_0, b_0, a_1, b_1, ..., a_{n_my-1}, b_{n_my-1}
            for i in range(n_my):
                c_a = self.opp_moves[i]
                bit_a = 1 << (c_a * cfg.stride + heights[c_a])
                mask |= bit_a
                heights[c_a] += 1

                if i == n_my - 1:
                    my_prev_bb = my_bb
                    mask_prev = mask
                    heights_prev = heights[:]
                    last_my_move = self.my_moves[i]

                c_b = self.my_moves[i]
                bit_b = 1 << (c_b * cfg.stride + heights[c_b])
                my_bb |= bit_b
                mask |= bit_b
                heights[c_b] += 1

        for c in range(self.W):
            if heights[c] >= self.H:
                self.known_full_cols.add(c)

        return (
            my_bb,
            mask,
            heights,
            my_prev_bb,
            mask_prev,
            heights_prev,
            last_my_move,
        )

    def choose_move(self, ms_left: int) -> int:
        cfg = self.cfg
        engine = self.engine
        engine.reset_tt_if_large()

        # First turn of game for A: board is empty, no hidden opponent piece
        if self.side == "A" and len(self.my_moves) == 0:
            return self.W // 2

        (
            my_bb,
            mask,
            heights,
            my_prev_bb,
            mask_prev,
            heights_prev,
            last_my_move,
        ) = self.reconstruct_boards()

        # Candidate moves for us
        valid_my_cols = [
            c
            for c in cfg.col_order
            if heights[c] < self.H and c not in self.known_full_cols
        ]
        if not valid_my_cols:
            valid_my_cols = [
                c for c in cfg.col_order if c not in self.known_full_cols
            ]
        if len(valid_my_cols) == 1:
            return valid_my_cols[0]

        fallback_move = valid_my_cols[0]

        # Time management
        total_pieces = mask.bit_count() + 1
        rem_turns = max(5, (self.W * self.H - total_pieces) // 2)
        safety_ms = min(1000, max(250, int(ms_left * 0.08)))
        avail_ms = max(15, ms_left - safety_ms)
        budget_ms = min(
            avail_ms * 0.35, (avail_ms / min(rem_turns, 16)) * 1.25
        )
        if ms_left < 600:
            budget_ms = max(10.0, ms_left * 0.12)

        start_time = time.perf_counter()
        engine.deadline = start_time + (budget_ms / 1000.0)
        engine.nodes = 0

        # Determine candidate columns U for opponent's hidden move
        opp_bb = mask ^ my_bb
        possible_S = (mask + cfg.bottom_mask) & cfg.board_mask
        opp_win_S = cfg.winning_positions(opp_bb, mask) & possible_S

        if self.forced_opp_hidden_col is not None:
            U = [self.forced_opp_hidden_col]
        else:
            U = [
                c
                for c in cfg.col_order
                if heights[c] < self.H and not (opp_win_S & cfg.col_mask[c])
            ]
            if not U:
                U = [c for c in cfg.col_order if heights[c] < self.H]

        # If we have an immediate winning move on S at height H - 1, probing it is 100% free!
        my_win_S = cfg.winning_positions(my_bb, mask) & possible_S
        if my_win_S and self.forced_opp_hidden_col is None:
            for c in valid_my_cols:
                if (my_win_S & cfg.col_mask[c]) and heights[c] == self.H - 1:
                    return c

        # Preconstruct S(c) for each c in U
        branch_data: dict[int, tuple[int, int, int, int]] = {}
        for c in U:
            opp_move_bit = (mask + cfg.bottom_col[c]) & cfg.col_mask[c]
            mask_Sc = mask | opp_move_bit
            opp_bb_Sc = opp_bb | opp_move_bit
            my_win_Sc = cfg.winning_positions(my_bb, mask_Sc)
            opp_win_Sc = cfg.winning_positions(opp_bb_Sc, mask_Sc)
            branch_data[c] = (my_bb, mask_Sc, my_win_Sc, opp_win_Sc)

        # Compute opponent prior move probabilities P(c) across c in U
        P: dict[int, float] = {}
        if len(U) == 1:
            P[U[0]] = 1.0
        else:
            opp_logits: dict[int, float] = {}
            opp_prev_bb = mask_prev ^ my_prev_bb
            possible_prev = (
                (mask_prev + cfg.bottom_mask) & cfg.board_mask
                if last_my_move is not None
                else 0
            )
            opp_win_prev = (
                cfg.winning_positions(opp_prev_bb, mask_prev) & possible_prev
                if last_my_move is not None
                else 0
            )
            my_win_prev = (
                cfg.winning_positions(my_prev_bb, mask_prev) & possible_prev
                if last_my_move is not None
                else 0
            )

            opp_fav = cfg.odd_row_mask if self.is_first else cfg.even_row_mask
            my_fav = cfg.even_row_mask if self.is_first else cfg.odd_row_mask

            for c in U:
                _, mask_Sc, my_win_Sc, opp_win_Sc = branch_data[c]
                opp_bb_Sc = mask_Sc ^ my_bb
                possible_Sc = (mask_Sc + cfg.bottom_mask) & cfg.board_mask

                # Static evaluation of S(c) for opponent
                sc_eval = cfg.evaluate(
                    opp_bb_Sc, my_bb, opp_win_Sc, my_win_Sc, opp_fav, my_fav
                )
                logit = sc_eval / 35.0

                # Did c create an immediate winning threat for the opponent in S(c)?
                opp_imm = opp_win_Sc & possible_Sc
                if opp_imm:
                    if opp_imm & (opp_imm - 1):
                        logit += 6.0
                    else:
                        logit += 3.5

                # Did c allow us to win immediately right on top of c?
                if (my_win_Sc & possible_Sc) & cfg.col_mask[c]:
                    logit -= 5.0

                # Check S_prev (what the opponent saw before our last move)
                if last_my_move is not None and heights_prev[c] < self.H:
                    if opp_win_prev & cfg.col_mask[c]:
                        # Opponent saw an immediate winning move at c on S_prev!
                        logit += 4.5
                    if my_win_prev & cfg.col_mask[c]:
                        # Opponent saw they needed to block our win at c on S_prev!
                        logit += 4.0

                opp_logits[c] = logit

            max_l = max(opp_logits.values())
            exp_sum = 0.0
            raw_p: dict[int, float] = {}
            for c in U:
                v = math.exp(max(-12.0, min(12.0, opp_logits[c] - max_l)))
                raw_p[c] = v
                exp_sum += v

            unif = 1.0 / len(U)
            for c in U:
                P[c] = 0.78 * (raw_p[c] / exp_sum) + 0.22 * unif

        # Matrix V[c][m] storing evaluation of (c, m)
        V: dict[int, dict[int, int]] = {
            c: {m: 0 for m in valid_my_cols} for c in U
        }
        best_move = fallback_move
        ordered_my_cols = list(valid_my_cols)
        ordered_U = sorted(U, key=lambda c: P[c], reverse=True)

        # Iterative Deepening
        try:
            for depth in range(1, 26):
                # At high depths, focus deeper searches on the most likely/dangerous opponent moves
                if depth <= 5 or len(ordered_U) <= 4:
                    active_U = ordered_U
                elif depth <= 7:
                    active_U = ordered_U[:6]
                else:
                    active_U = ordered_U[:4]

                for c in active_U:
                    my_bb_Sc, mask_Sc, my_win_Sc, _ = branch_data[c]
                    c_ becomes_full = heights[c] == self.H - 1

                    # First evaluate all m != c (and m == c when column c is not full in S(c))
                    for m in ordered_my_cols:
                        if m == c and c_becomes_full:
                            continue
                        prev_val = V[c][m] if depth > 1 else None
                        V[c][m] = engine.eval_branch(
                            my_bb_Sc, mask_Sc, my_win_Sc, m, depth, prev_val
                        )

                    # If c == m and heights[c] == H - 1, server returns FULL and lets us pick best m' != c on S(c)
                    if c_becomes_full and c in V[c]:
                        best_alt = max(
                            (V[c][m] for m in valid_my_cols if m != c),
                            default=0,
                        )
                        V[c][c] = best_alt

                # Update opponent probabilities P(c) at depth 3 using minimax values of S(c)
                if depth == 3 and len(U) > 1:
                    adj_logits: dict[int, float] = {}
                    for c in U:
                        best_our_resp = max(V[c][m] for m in valid_my_cols)
                        opp_minimax = -best_our_resp
                        # Also check if c creates a lethal threat if we don't play the exact block
                        sorted_resps = sorted(
                            (V[c][m] for m in valid_my_cols), reverse=True
                        )
                         creates_threat = (
                            len(sorted_resps) >= 2
                            and sorted_resps[1] <= -MATE_THRESHOLD
                        )
                        adj = max(-250.0, min(250.0, opp_minimax)) / 45.0
                        if creates_threat:
                            adj += 3.2
                        adj_logits[c] = adj

                    max_l = max(adj_logits.values())
                    raw_p2: dict[int, float] = {}
                    s2 = 0.0
                    for c in U:
                        v = math.exp(
                            max(-10.0, min(10.0, adj_logits[c] - max_l))
                        )
                        raw_p2[c] = v
                        s2 += v
                    unif = 1.0 / len(U)
                    for c in U:
                        P[c] = (
                            0.45 * P[c]
                            + 0.40 * (raw_p2[c] / s2)
                            + 0.15 * unif
                        )
                    ordered_U = sorted(U, key=lambda c: P[c], reverse=True)

                # Compute expected score for each candidate move m
                move_scores: dict[int, float] = {}
                for m in valid_my_cols:
                    ev = 0.0
                    worst_v = WIN_SCORE
                    for c in U:
                        v = V[c][m]
                        ev += P[c] * v
                        if v < worst_v:
                            worst_v = v
                    # Slight safety preference against catastrophic worst-case branches
                    if worst_v <= -MATE_THRESHOLD:
                        ev += 0.04 * worst_v
                    move_scores[m] = ev

                ordered_my_cols.sort(key=lambda m: move_scores[m], reverse=True)
                best_move = ordered_my_cols[0]

                # Early exit if best move is a guaranteed win across all branches
                if all(V[c][best_move] >= MATE_THRESHOLD for c in U):
                    break

                # Stop starting a new depth if more than 55% of turn budget is spent
                if (time.perf_counter() - start_time) * 1000.0 >= budget_ms * 0.55:
                    break

        except TimeOutException:
            # Recompute best move from currently updated V matrix
            move_scores = {}
            for m in valid_my_cols:
                ev = 0.0
                worst_v = WIN_SCORE
                for c in U:
                    v = V[c][m]
                    ev += P[c] * v
                    if v < worst_v:
                        worst_v = v
                if worst_v <= -MATE_THRESHOLD:
                    ev += 0.04 * worst_v
                move_scores[m] = ev
            best_move = max(valid_my_cols, key=lambda m: move_scores[m])

        return best_move


def main() -> None:
    botname = os.environ.get("BOTNAME", "")
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(None)
    try:
        sock.connect(("localhost", 7474))
    except OSError:
        sys.exit(1)

    try:
        sock.sendall(f"{botname}\n".encode("ascii"))
        reader = sock.makefile("r", encoding="ascii", newline="\n")

        game: GameState | None = None

        while True:
            line = reader.readline()
            if not line:
                break
            line = line.rstrip("\n")
            if not line:
                continue

            if line == "TOURNAMENT_END":
                break

            parts = line.split()
            cmd = parts[0]

            if cmd == "GAME":
                # GAME <g> <W> <H> <side>
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
                game = GameState(W, H, side)

            elif cmd == "TURN":
                # TURN <c> <ms_left>
                if game is None:
                    continue
                c_str = parts[1]
                ms_left = int(parts[2])
                if c_str != "-":
                    game.opp_moves.append(int(c_str))
                game.forced_opp_hidden_col = None

                turn_start = time.perf_counter()
                while True:
                    elapsed_ms = int((time.perf_counter() - turn_start) * 1000.0)
                    rem_ms = max(20, ms_left - elapsed_ms)
                    chosen_col = game.choose_move(rem_ms)
                    sock.sendall(f"DROP {chosen_col}\n".encode("ascii"))

                    resp = reader.readline()
                    if not resp:
                        return
                    resp = resp.rstrip("\n")
                    if not resp:
                        continue
                    rparts = resp.split()
                    rcmd = rparts[0]

                    if rcmd == "LANDED":
                        game.my_moves.append(chosen_col)
                        break
                    elif rcmd == "FULL":
                        game.known_full_cols.add(chosen_col)
                        game.forced_opp_hidden_col = chosen_col
                    elif rcmd == "TOURNAMENT_END":
                        return
                    elif rcmd == "RESULT":
                        break

            elif cmd == "RESULT" or cmd == "ROW":
                continue

    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
