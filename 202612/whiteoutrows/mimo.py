# bot author: MiMo V2.6 Pro (xiaomi/mimo-v2.6-pro via OpenRouter)
# bot author: Claude (Anthropic)
#
# WhiteoutRows tournament bot.
#
# Strategy summary:
#   * Exact belief tracking of the single hidden opponent piece (it is always the
#     most recent drop, so every other piece's cell is exactly reconstructible by
#     replaying the move order).  Drops / FULL answers filter the candidate set.
#   * Bitboard alpha-beta negamax with iterative deepening, transposition table,
#     killer moves, incremental window-count evaluation.
#   * The hidden piece is handled maximin-style: a root move's value is the worst
#     (for us) value over all still possible hidden placements, evaluated with the
#     perfect-information search that follows once the drop reveals the truth.

import os
import socket
import sys
import time

HOST = "localhost"
PORT = 7474

WIN_SCORE = 10 ** 7
INF = 10 ** 9
MAX_DEPTH = 40
TT_LIMIT = 400000


class SearchCtx:
    def __init__(self):
        self.tt = {}
        self.killers = [[None, None] for _ in range(90)]
        self.deadline = 0.0
        self.aborted = False
        self.nodes = 0


class Engine:
    def __init__(self, W, H, ctx):
        self.W = W
        self.H = H
        self.step = H + 1
        self.ctx = ctx
        self.col_mask = [((1 << H) - 1) << (c * self.step) for c in range(W)]
        windows = []
        cell_win = [[] for _ in range(W * self.step)]
        for c in range(W):
            for r in range(H):
                for dc, dr in ((0, 1), (1, 0), (1, 1), (1, -1)):
                    cells = []
                    good = True
                    for k in range(4):
                        cc = c + dc * k
                        rr = r + dr * k
                        if 0 <= cc < W and 0 <= rr < H:
                            cells.append(cc * self.step + rr)
                        else:
                            good = False
                            break
                    if good:
                        wid = len(windows)
                        windows.append(cells)
                        for cell in cells:
                            cell_win[cell].append(wid)
        self.windows = windows
        self.cell_win = cell_win
        self.nwin = len(windows)
        ftab = [0] * 25
        for m in range(5):
            for o in range(5):
                if m and o:
                    v = 0
                elif m == 4:
                    v = 100000
                elif o == 4:
                    v = -100000
                elif m == 3:
                    v = 90
                elif o == 3:
                    v = -90
                elif m == 2:
                    v = 14
                elif o == 2:
                    v = -14
                elif m == 1:
                    v = 2
                elif o == 1:
                    v = -2
                else:
                    v = 0
                ftab[5 * m + o] = v
        self.ftab = ftab
        mid = (W - 1) / 2.0
        self.colw = [int(round(3.0 * (1.0 - abs(c - mid) / max(1.0, mid))))
                     for c in range(W)]
        self.order = sorted(range(W), key=lambda c: (abs(c - mid), c))
        self.us = 0
        self.them = 0
        self.heights = [0] * W
        self.us_to_move = True
        self.mcnt = [0] * self.nwin
        self.ocnt = [0] * self.nwin
        self.score = 0

    # ---------- state handling ----------

    def set_state(self, us, them, heights):
        self.us = us
        self.them = them
        self.heights = list(heights)
        self.us_to_move = True
        nwin = self.nwin
        mcnt = [0] * nwin
        ocnt = [0] * nwin
        ftab = self.ftab
        wins = self.windows
        s = 0
        for wid in range(nwin):
            m = 0
            o = 0
            for cell in wins[wid]:
                bit = 1 << cell
                if us & bit:
                    m += 1
                elif them & bit:
                    o += 1
            mcnt[wid] = m
            ocnt[wid] = o
            s += ftab[5 * m + o]
        self.mcnt = mcnt
        self.ocnt = ocnt
        colw = self.colw
        col_mask = self.col_mask
        for c in range(self.W):
            mask = col_mask[c]
            s += colw[c] * ((us & mask).bit_count() - (them & mask).bit_count())
        self.score = s

    def snapshot(self):
        return (self.us, self.them, self.heights[:], self.mcnt[:],
                self.ocnt[:], self.score)

    def restore(self, snap):
        self.us = snap[0]
        self.them = snap[1]
        self.heights = snap[2][:]
        self.mcnt = snap[3][:]
        self.ocnt = snap[4][:]
        self.score = snap[5]
        self.us_to_move = True

    # ---------- incremental evaluation ----------

    def _apply(self, cell, mine):
        bit = 1 << cell
        colw = self.colw[cell // self.step]
        cw = self.cell_win[cell]
        if mine:
            self.us |= bit
            d = 0
            if cw:
                mcnt = self.mcnt
                ocnt = self.ocnt
                ftab = self.ftab
                for w in cw:
                    m = mcnt[w]
                    o = ocnt[w]
                    d += ftab[5 * (m + 1) + o] - ftab[5 * m + o]
                    mcnt[w] = m + 1
            self.score += d + colw
        else:
            self.them |= bit
            d = 0
            if cw:
                mcnt = self.mcnt
                ocnt = self.ocnt
                ftab = self.ftab
                for w in cw:
                    m = mcnt[w]
                    o = ocnt[w]
                    d += ftab[5 * m + o + 1] - ftab[5 * m + o]
                    ocnt[w] = o + 1
            self.score += d - colw

    def _unapply(self, cell, mine):
        bit = 1 << cell
        colw = self.colw[cell // self.step]
        cw = self.cell_win[cell]
        if mine:
            self.us &= ~bit
            d = 0
            if cw:
                mcnt = self.mcnt
                ocnt = self.ocnt
                ftab = self.ftab
                for w in cw:
                    m = mcnt[w]
                    o = ocnt[w]
                    d += ftab[5 * m + o] - ftab[5 * (m - 1) + o]
                    mcnt[w] = m - 1
            self.score -= d + colw
        else:
            self.them &= ~bit
            d = 0
            if cw:
                mcnt = self.mcnt
                ocnt = self.ocnt
                ftab = self.ftab
                for w in cw:
                    m = mcnt[w]
                    o = ocnt[w]
                    d += ftab[5 * m + o] - ftab[5 * m + o - 1]
                    ocnt[w] = o - 1
            self.score -= d - colw

    # ---------- moves ----------

    def make(self, col):
        r = self.heights[col]
        cell = col * self.step + r
        self.heights[col] = r + 1
        mine = self.us_to_move
        self._apply(cell, mine)
        self.us_to_move = not mine
        return cell

    def unmake(self, col, cell):
        mine = not self.us_to_move
        self.us_to_move = mine
        self.heights[col] -= 1
        self._unapply(cell, mine)

    def is_win(self, cell, mine):
        bb = self.us if mine else self.them
        bit = 1 << cell
        step = self.step
        for d in (1, step, step + 1, step - 1):
            cnt = 1
            x = bit << d
            while x & bb:
                cnt += 1
                x <<= d
            x = bit >> d
            while x & bb:
                cnt += 1
                x >>= d
            if cnt >= 4:
                return True
        return False

    # ---------- search ----------

    def negamax(self, depth, alpha, beta, ply):
        ctx = self.ctx
        if ctx.aborted:
            return 0
        ctx.nodes += 1
        if (ctx.nodes & 1023) == 0 and time.time() > ctx.deadline:
            ctx.aborted = True
            return 0
        if depth <= 0:
            return self.score if self.us_to_move else -self.score

        key = (self.us, self.them)
        tt = ctx.tt
        entry = tt.get(key)
        hint = -1
        if entry is not None:
            ed, ev, ef, em = entry
            if em is not None:
                hint = em
            if ed >= depth:
                if ef == 0:
                    return ev
                if ef == 1 and ev >= beta:
                    return ev
                if ef == 2 and ev <= alpha:
                    return ev

        W = self.W
        H = self.H
        heights = self.heights
        order = self.order
        cols = [order[i] for i in range(W) if heights[order[i]] < H]
        if not cols:
            return 0
        if hint >= 0 and hint in cols:
            cols.remove(hint)
            cols.insert(0, hint)
        killers = ctx.killers[ply] if ply < len(ctx.killers) else None
        if killers is not None:
            k1 = killers[1]
            k0 = killers[0]
            if k1 is not None and k1 in cols:
                cols.remove(k1)
                cols.insert(0, k1)
            if k0 is not None and k0 in cols:
                cols.remove(k0)
                cols.insert(0, k0)

        orig_alpha = alpha
        best_val = -INF
        best_move = cols[0]
        for col in cols:
            cell = self.make(col)
            mine = not self.us_to_move
            if self.is_win(cell, mine):
                val = WIN_SCORE - ply
            else:
                val = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            self.unmake(col, cell)
            if ctx.aborted:
                return 0
            if val > best_val:
                best_val = val
                best_move = col
            if val > alpha:
                alpha = val
            if alpha >= beta:
                if killers is not None and killers[0] != col:
                    killers[1] = killers[0]
                    killers[0] = col
                break

        if not ctx.aborted:
            if best_val <= orig_alpha:
                flag = 2
            elif best_val >= beta:
                flag = 1
            else:
                flag = 0
            if len(tt) > TT_LIMIT:
                tt.clear()
            tt[key] = (depth, best_val, flag, best_move)
        return best_val


class Game:
    def __init__(self, W, H, side, ctx):
        self.W = W
        self.H = H
        self.side = side
        self.ctx = ctx
        self.eng = Engine(W, H, ctx)
        self.seq = []            # [player, col, row]; player 0 = me, 1 = opponent
        self.hidden_idx = -1
        self.cand = [None]
        self.full_tried = set()
        self.turn_no = 0

    # ---------- knowledge ----------

    def replay(self, ch):
        """Replay the known move order assuming the hidden piece is in column ch.

        Returns (us_bb, them_bb, heights) or None if inconsistent."""
        W = self.W
        H = self.H
        step = self.eng.step
        heights = [0] * W
        us = 0
        them = 0
        for entry in self.seq:
            player = entry[0]
            col = entry[1]
            row = entry[2]
            if col is None:
                if ch is None:
                    continue
                col = ch
            r = heights[col]
            if r >= H:
                return None
            heights[col] = r + 1
            if row is not None and r != row:
                return None
            bit = 1 << (col * step + r)
            if player == 0:
                us |= bit
            else:
                them |= bit
        return us, them, heights

    def filter_candidates(self):
        if self.hidden_idx < 0:
            self.cand = [None]
            return
        ok = [c for c in self.cand if self.replay(c) is not None]
        if not ok:
            ok = [c for c in range(self.W) if self.replay(c) is not None]
            if not ok:
                ok = list(range(self.W))
        self.cand = ok

    def build_boards(self):
        out = []
        for c in self.cand:
            res = self.replay(c)
            if res is not None:
                out.append(res)
        return out

    def on_turn(self, told):
        if self.turn_no > 0 or self.side == "B":
            if self.hidden_idx >= 0 and told != "-":
                try:
                    self.seq[self.hidden_idx][1] = int(told)
                except ValueError:
                    pass
            self.hidden_idx = -1
            self.seq.append([1, None, None])
            self.hidden_idx = len(self.seq) - 1
            self.cand = list(range(self.W))
            self.filter_candidates()
        else:
            self.cand = [None]
        self.turn_no += 1

    def note_landed(self, col, row):
        self.seq.append([0, col, row])
        self.filter_candidates()

    def note_full(self, col):
        self.full_tried.add(col)
        ok = []
        for c in self.cand:
            res = self.replay(c)
            if res is not None and res[2][col] >= self.H:
                ok.append(c)
        if ok:
            self.cand = ok

    # ---------- move selection ----------

    def fallback_column(self):
        boards = self.build_boards()
        for c in self.eng.order:
            if c in self.full_tried:
                continue
            for res in boards:
                if res[2][c] < self.H:
                    return c
        return self.eng.order[0]

    def select(self, ms_left):
        eng = self.eng
        W = self.W
        H = self.H
        boards = self.build_boards()
        if not boards:
            return self.fallback_column()

        bases = []
        for (us, them, heights) in boards:
            eng.set_state(us, them, heights)
            bases.append(eng.snapshot())
        nb = len(bases)

        legal = []
        for c in range(W):
            if c in self.full_tried:
                continue
            if any(b[2][c] < H for b in bases):
                legal.append(c)
        if not legal:
            return self.fallback_column()

        order_vals = {}
        for c in legal:
            worst = None
            n_legal = 0
            n_win = 0
            for b in bases:
                if b[2][c] >= H:
                    continue
                n_legal += 1
                eng.restore(b)
                cell = eng.make(c)
                if eng.is_win(cell, True):
                    n_win += 1
                    v = WIN_SCORE
                else:
                    v = eng.score
                if worst is None or v < worst:
                    worst = v
            order_vals[c] = -INF if worst is None else worst
            if n_legal > 0 and n_legal == nb and n_win == n_legal:
                return c

        cols_sorted = sorted(legal,
                             key=lambda c: (-order_vals[c],
                                            abs(c - (W - 1) / 2.0)))
        bases.sort(key=lambda b: b[5])   # most damaging hidden piece first

        pieces = len(self.seq)
        est_moves = max(3, (W * H - pieces) // 2 + 2)
        ms = float(ms_left)
        budget_ms = min(1400.0, ms * 0.8 / est_moves)
        budget_ms = min(budget_ms, max(10.0, ms * 0.4))
        budget_ms = max(10.0, budget_ms)

        ctx = self.ctx
        ctx.killers = [[None, None] for _ in range(90)]
        ctx.aborted = False
        ctx.nodes = 0
        ctx.deadline = time.time() + (budget_ms / 1000.0) * 0.9

        best_col = cols_sorted[0]
        for depth in range(1, MAX_DEPTH + 1):
            alpha = -INF
            cur_best = None
            cur_val = -INF
            for c in cols_sorted:
                val = INF
                for b in bases:
                    if b[2][c] >= H:
                        continue
                    eng.restore(b)
                    cell = eng.make(c)
                    if eng.is_win(cell, True):
                        cv = WIN_SCORE - 1
                    else:
                        child = eng.negamax(depth - 1, -INF, -alpha, 1)
                        if ctx.aborted:
                            break
                        cv = -child
                    if cv < val:
                        val = cv
                    if val <= alpha:
                        break
                if ctx.aborted:
                    break
                if val == INF:
                    continue
                if val > cur_val:
                    cur_val = val
                    cur_best = c
                if val > alpha:
                    alpha = val
            if ctx.aborted:
                break
            if cur_best is not None:
                best_col = cur_best
            if cur_val >= WIN_SCORE // 2:
                break
            if cur_val <= -(WIN_SCORE // 2):
                break
            if time.time() > ctx.deadline:
                break
        return best_col


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)

    sock = socket.create_connection((HOST, PORT))
    rfile = sock.makefile("rb")
    wfile = sock.makefile("wb")

    def send(text):
        wfile.write(text.encode("ascii") + b"\n")
        wfile.flush()

    def recv():
        raw = rfile.readline()
        if not raw:
            return None
        return raw.decode("ascii", "replace").rstrip("\r\n")

    send(name)

    ctx = SearchCtx()
    game = None

    while True:
        line = recv()
        if line is None:
            break
        if not line:
            continue
        parts = line.split(" ")
        tag = parts[0]

        if tag == "GAME":
            try:
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
            except (ValueError, IndexError):
                continue
            ctx.tt = {}
            game = Game(W, H, side, ctx)

        elif tag == "TURN":
            if game is None:
                continue
            told = parts[1] if len(parts) > 1 else "-"
            try:
                ms_left = int(parts[2])
            except (ValueError, IndexError):
                ms_left = 1000
            game.on_turn(told)
            while True:
                col = game.select(ms_left)
                send("DROP %d" % col)
                ans = recv()
                if ans is None:
                    return
                if ans == "FULL":
                    game.note_full(col)
                    continue
                if ans.startswith("LANDED"):
                    bits = ans.split(" ")
                    try:
                        row = int(bits[1])
                    except (ValueError, IndexError):
                        row = 0
                    game.note_landed(col, row)
                    break
                break

        elif tag == "RESULT":
            if game is not None:
                for _ in range(game.H):
                    if recv() is None:
                        return

        elif tag == "TOURNAMENT_END":
            break

    try:
        sock.close()
    except OSError:
        pass


if __name__ == "__main__":
    main()
