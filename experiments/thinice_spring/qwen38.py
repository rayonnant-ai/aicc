# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: OpenAI GPT-5.4
import os
import re
import socket
import sys
import time

sys.setrecursionlimit(10000)

MATE = 1_000_000
INF = 1_000_000_000

DIR_CHARS = ("N", "E", "S", "W")
DIR_INDEX = {"N": 0, "E": 1, "S": 2, "W": 3}


class SearchTimeout(Exception):
    pass


class Engine:
    def __init__(self, W, H, rows, side_char):
        self.W = W
        self.H = H
        self.N = W * H
        self.my_side = 0 if side_char == "A" else 1

        self.grid = [0] * self.N
        self.pos = [-1, -1]

        self.bits = [1 << i for i in range(self.N)]
        self.board_mask = (1 << self.N) - 1

        east_mask = 0
        west_mask = 0
        for r in range(H):
            west_mask |= self.bits[r * W]
            east_mask |= self.bits[r * W + W - 1]

        self.not_east_mask = self.board_mask & ~east_mask
        self.not_west_mask = self.board_mask & ~west_mask

        self.nexts = [[-1] * self.N for _ in range(4)]
        for r in range(H):
            for c in range(W):
                i = r * W + c
                if r > 0:
                    self.nexts[0][i] = (r - 1) * W + c
                if c + 1 < W:
                    self.nexts[1][i] = r * W + (c + 1)
                if r + 1 < H:
                    self.nexts[2][i] = (r + 1) * W + c
                if c > 0:
                    self.nexts[3][i] = r * W + (c - 1)

        self.dur_masks = [0] * 5
        self.ice_mask = 0
        total_dur = 0

        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                i = r * W + c
                bit = self.bits[i]

                if ch == "#":
                    self.grid[i] = -1
                elif ch == "A":
                    self.pos[0] = i
                    self.grid[i] = 4
                    self.ice_mask |= bit
                    self.dur_masks[4] |= bit
                    total_dur += 4
                elif ch == "B":
                    self.pos[1] = i
                    self.grid[i] = 4
                    self.ice_mask |= bit
                    self.dur_masks[4] |= bit
                    total_dur += 4
                elif ch.isdigit():
                    v = ord(ch) - 48
                    self.grid[i] = v
                    if v > 0:
                        self.ice_mask |= bit
                        self.dur_masks[v] |= bit
                        total_dur += v
                else:
                    self.grid[i] = 0

        self.total_dur = total_dur

        self.nodes = 0
        self.deadline = 0.0
        self.extend_ply = 40
        self.use_flood = True

    def liberty_count(self, p):
        start = self.pos[p]
        opp = self.pos[1 - p]
        grid = self.grid
        nexts = self.nexts
        cnt = 0

        for d in range(4):
            nb = nexts[d][start]
            if nb != -1 and nb != opp and grid[nb] > 0:
                cnt += 1

        return cnt

    def generate_moves(self, p):
        start = self.pos[p]
        opp = self.pos[1 - p]
        grid = self.grid
        nexts = self.nexts
        moves = []

        for d in range(4):
            nxt = nexts[d][start]
            if nxt == -1 or nxt == opp or grid[nxt] <= 0:
                continue

            worn = [start]
            cur = nxt

            while True:
                nn = nexts[d][cur]
                if nn == -1 or nn == opp or grid[nn] <= 0:
                    stop = cur
                    break
                worn.append(cur)
                cur = nn

            moves.append((d, stop, tuple(worn)))

        return moves

    def move_from_dir(self, p, dchar):
        d = DIR_INDEX.get(dchar)
        if d is None:
            return None

        start = self.pos[p]
        opp = self.pos[1 - p]
        grid = self.grid
        nexts = self.nexts

        nxt = nexts[d][start]
        if nxt == -1 or nxt == opp or grid[nxt] <= 0:
            return None

        worn = [start]
        cur = nxt

        while True:
            nn = nexts[d][cur]
            if nn == -1 or nn == opp or grid[nn] <= 0:
                stop = cur
                break
            worn.append(cur)
            cur = nn

        return (d, stop, tuple(worn))

    def apply_move(self, p, move):
        _, stop, worn = move
        changes = []

        grid = self.grid
        dur_masks = self.dur_masks
        bits = self.bits
        ice_mask = self.ice_mask

        for idx in worn:
            old = grid[idx]
            new = old - 1
            bit = bits[idx]

            changes.append((idx, old))

            dur_masks[old] &= ~bit
            if new == 0:
                ice_mask &= ~bit
            else:
                dur_masks[new] |= bit

            grid[idx] = new

        self.ice_mask = ice_mask

        oldpos = self.pos[p]
        self.pos[p] = stop
        self.total_dur -= len(worn)

        return (p, oldpos, changes)

    def undo_move(self, info):
        p, oldpos, changes = info
        self.pos[p] = oldpos

        grid = self.grid
        dur_masks = self.dur_masks
        bits = self.bits
        ice_mask = self.ice_mask

        for idx, old in reversed(changes):
            cur = grid[idx]
            bit = bits[idx]

            if cur > 0:
                dur_masks[cur] &= ~bit
            else:
                ice_mask &= ~bit

            grid[idx] = old
            dur_masks[old] |= bit
            ice_mask |= bit

        self.ice_mask = ice_mask
        self.total_dur += len(changes)

    def flood_info(self, start, skip=-1, target=-1):
        ice = self.ice_mask
        if skip != -1:
            ice &= ~self.bits[skip]

        comp = self.bits[start]
        frontier = comp

        board_mask = self.board_mask
        not_east = self.not_east_mask
        not_west = self.not_west_mask
        W = self.W

        while frontier:
            n = frontier >> W
            s = (frontier << W) & board_mask
            w = (frontier >> 1) & not_east
            e = (frontier << 1) & not_west

            frontier = (n | s | w | e) & ice & ~comp
            comp |= frontier

        total = 0
        dm = self.dur_masks
        for v in (1, 2, 3, 4):
            total += v * ((dm[v] & comp).bit_count())

        cnt = comp.bit_count()
        seen = target != -1 and ((comp >> target) & 1) != 0

        return total, cnt, seen

    def evaluate(self, p, my_lib=None):
        opp = 1 - p

        if my_lib is None:
            my_lib = self.liberty_count(p)
        opp_lib = self.liberty_count(opp)

        if my_lib == 0:
            return -MATE
        if opp_lib == 0:
            return MATE

        score = 1700 * (my_lib - opp_lib)

        if my_lib == 1:
            score -= 3000
        elif my_lib == 2:
            score -= 400

        if opp_lib == 1:
            score += 3000
        elif opp_lib == 2:
            score += 400

        score += 60 * (self.grid[self.pos[p]] - self.grid[self.pos[opp]])

        if not self.use_flood:
            return score

        my_pos = self.pos[p]
        opp_pos = self.pos[opp]

        total_my, cnt_my, same = self.flood_info(my_pos, -1, opp_pos)

        if not same:
            total_opp, cnt_opp, _ = self.flood_info(opp_pos, -1, -1)
            diff = total_my - total_opp
            score += 45 * diff + 12 * (cnt_my - cnt_opp)
            if diff == 0:
                score -= 250
        else:
            total_my_ex, cnt_my_ex, _ = self.flood_info(my_pos, opp_pos, -1)
            total_opp_ex, cnt_opp_ex, _ = self.flood_info(opp_pos, my_pos, -1)
            score += 10 * (total_my_ex - total_opp_ex)
            score += 4 * (cnt_my_ex - cnt_opp_ex)

        return score

    def order_moves_simple(self, p, moves):
        if len(moves) <= 1:
            return moves

        opp = 1 - p
        scored = []

        for mv in moves:
            undo = self.apply_move(p, mv)
            try:
                opp_lib = self.liberty_count(opp)
                my_lib = self.liberty_count(p)

                if opp_lib == 0:
                    sc = 1_000_000_000
                else:
                    sc = -opp_lib * 1000 + my_lib * 100 - len(mv[2]) * 5
            finally:
                self.undo_move(undo)

            scored.append((sc, mv))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [mv for _, mv in scored]

    def quick_move_score(self, p, mv):
        opp = 1 - p

        undo = self.apply_move(p, mv)
        try:
            opp_lib = self.liberty_count(opp)
            if opp_lib == 0:
                return 1_000_000_000

            my_lib = self.liberty_count(p)
            opp_moves = self.generate_moves(opp)

            min_my_lib = 99
            immediate_loss = False

            for om in opp_moves:
                undo2 = self.apply_move(opp, om)
                try:
                    ml = self.liberty_count(p)
                finally:
                    self.undo_move(undo2)

                if ml == 0:
                    immediate_loss = True
                    break

                if ml < min_my_lib:
                    min_my_lib = ml

            if immediate_loss:
                return -1_000_000_000 + opp_lib

            if min_my_lib == 99:
                min_my_lib = my_lib

            return -opp_lib * 10000 + min_my_lib * 500 + my_lib * 200 - len(mv[2]) * 20
        finally:
            self.undo_move(undo)

    def compute_budget_ms(self, ms_left):
        if ms_left <= 300:
            return 20.0
        if ms_left <= 800:
            return 40.0

        if ms_left > 2000:
            reserve = 220
        elif ms_left > 1000:
            reserve = 120
        else:
            reserve = 60

        avail = ms_left - reserve
        if avail <= 0:
            return 20.0

        td = self.total_dur
        if td > 400:
            divisor = 45
        elif td > 250:
            divisor = 32
        elif td > 120:
            divisor = 20
        else:
            divisor = 12

        budget = avail / divisor
        if budget < 25.0:
            budget = 25.0
        if budget > 900.0:
            budget = 900.0
        if budget > avail:
            budget = avail

        return budget

    def negamax(self, depth, alpha, beta, p, ply):
        self.nodes += 1
        if (self.nodes & 1023) == 0 and time.perf_counter() >= self.deadline:
            raise SearchTimeout

        opp = 1 - p
        lib = self.liberty_count(p)

        if lib == 0:
            return -MATE + ply

        if depth <= 0:
            if ply < self.extend_ply and lib == 1:
                moves = self.generate_moves(p)
                if len(moves) == 1:
                    undo = self.apply_move(p, moves[0])
                    try:
                        return -self.negamax(0, -beta, -alpha, opp, ply + 1)
                    finally:
                        self.undo_move(undo)

            return self.evaluate(p, lib)

        if ply < self.extend_ply and lib == 1 and depth < 12:
            depth += 1

        moves = self.generate_moves(p)
        if not moves:
            return -MATE + ply

        if depth >= 2:
            moves = self.order_moves_simple(p, moves)

        best = -INF

        for mv in moves:
            undo = self.apply_move(p, mv)
            try:
                val = -self.negamax(depth - 1, -beta, -alpha, opp, ply + 1)
            finally:
                self.undo_move(undo)

            if val > best:
                best = val
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break

        return best

    def choose_move(self, ms_left):
        start = time.perf_counter()
        budget_ms = self.compute_budget_ms(ms_left)

        self.deadline = start + budget_ms / 1000.0
        self.nodes = 0

        if budget_ms > 350.0:
            self.extend_ply = 80
        elif budget_ms > 150.0:
            self.extend_ply = 40
        else:
            self.extend_ply = 16

        self.use_flood = budget_ms > 70.0 or self.total_dur < 250

        p = self.my_side
        moves = self.generate_moves(p)

        if not moves:
            return (0, self.pos[p], ())

        if len(moves) == 1:
            return moves[0]

        scored = []
        for mv in moves:
            try:
                sc = self.quick_move_score(p, mv)
            except Exception:
                sc = 0
            scored.append((sc, mv))

        scored.sort(key=lambda x: x[0], reverse=True)
        ordered = [mv for _, mv in scored]
        best_move = ordered[0]

        if scored[0][0] >= 500_000_000:
            return best_move

        if budget_ms < 45.0:
            return best_move

        max_depth = 28

        for depth in range(1, max_depth + 1):
            moves_this = [best_move] + [m for m in ordered if m[0] != best_move[0]]

            new_best = None
            best_val = -INF
            alpha = -INF

            try:
                for mv in moves_this:
                    if time.perf_counter() >= self.deadline - 0.01:
                        raise SearchTimeout

                    undo = self.apply_move(p, mv)
                    try:
                        val = -self.negamax(depth - 1, -INF, -alpha, 1 - p, 1)
                    finally:
                        self.undo_move(undo)

                    if val > best_val:
                        best_val = val
                        new_best = mv

                    if val > alpha:
                        alpha = val

                if new_best is not None:
                    best_move = new_best
                    if best_val > MATE - 2000 or best_val < -MATE + 2000:
                        break

                if time.perf_counter() >= self.deadline - 0.02:
                    break

            except SearchTimeout:
                break
            except Exception:
                break

        return best_move


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", name):
        sys.exit(1)

    try:
        sock = socket.create_connection(("localhost", 7474), timeout=5)
        sock.settimeout(None)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
    except Exception:
        sys.exit(1)

    try:
        sock.sendall((name + "\n").encode("ascii"))
    except Exception:
        sys.exit(1)

    rf = sock.makefile("rb")
    game = None

    while True:
        try:
            raw = rf.readline()
        except Exception:
            break

        if not raw:
            break

        raw = raw.strip()
        if not raw:
            continue

        try:
            line = raw.decode("ascii")
        except UnicodeDecodeError:
            continue

        parts = line.split()
        if not parts:
            continue

        cmd = parts[0]

        try:
            if cmd == "GAME":
                if len(parts) < 5:
                    continue

                g = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]

                rows = []
                for _ in range(H):
                    row_raw = rf.readline()
                    if not row_raw:
                        break
                    rows.append(row_raw.strip().decode("ascii", "replace"))

                if len(rows) == H:
                    game = Engine(W, H, rows, side)

            elif cmd == "TURN":
                if game is None or len(parts) < 3:
                    continue

                opp_move = parts[1]
                ms_left = int(parts[2])

                if opp_move != "-":
                    opp_idx = 1 - game.my_side
                    mv = game.move_from_dir(opp_idx, opp_move)
                    if mv is not None:
                        game.apply_move(opp_idx, mv)

                try:
                    mv = game.choose_move(ms_left)
                except Exception:
                    try:
                        mv = game.generate_moves(game.my_side)[0]
                    except Exception:
                        mv = (0, game.pos[game.my_side], ())

                try:
                    dchar = DIR_CHARS[mv[0]]
                    sock.sendall(("MOVE " + dchar + "\n").encode("ascii"))
                except Exception:
                    pass

                try:
                    game.apply_move(game.my_side, mv)
                except Exception:
                    pass

            elif cmd == "RESULT":
                game = None

            elif cmd == "TOURNAMENT_END":
                break

        except Exception:
            continue

    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
