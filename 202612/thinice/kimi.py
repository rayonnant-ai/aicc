# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import os
import random
import socket
import sys
import time

sys.setrecursionlimit(5000)

DIR_CHARS = ("N", "E", "S", "W")
DELTAS = ((-1, 0), (0, 1), (1, 0), (0, -1))
INF = 1000000000
WIN = 1000000
MATE = WIN // 2
EXACT = 0
LOWER = 1
UPPER = 2


class SearchTimeout(Exception):
    pass


class ThinIceGame:
    def __init__(self, width, height, rows, my_side):
        self.w = width
        self.h = height
        self.n = width * height
        self.my_side = my_side
        self.grid = bytearray(self.n)
        self.pos = [0, 0]

        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                i = r * width + c
                if ch == "#":
                    self.grid[i] = 255
                elif ch == "A":
                    self.grid[i] = 4
                    self.pos[0] = i
                elif ch == "B":
                    self.grid[i] = 4
                    self.pos[1] = i
                else:
                    self.grid[i] = ord(ch) - 48

        self.next_dirs = []
        for dr, dc in DELTAS:
            nxt = [-1] * self.n
            for r in range(height):
                for c in range(width):
                    nr = r + dr
                    nc = c + dc
                    if 0 <= nr < height and 0 <= nc < width:
                        nxt[r * width + c] = nr * width + nc
            self.next_dirs.append(nxt)

        rng = random.Random(0x9E3779B97F4A7C15 ^ self.n)
        self.zcell = [
            [0] + [rng.getrandbits(64) for _ in range(4)]
            for _ in range(self.n)
        ]
        self.zpos = [
            [rng.getrandbits(64) for _ in range(self.n)]
            for _ in range(2)
        ]
        self.zturn = rng.getrandbits(64)

        h = 0
        for i, v in enumerate(self.grid):
            if 1 <= v <= 4:
                h ^= self.zcell[i][v]
        h ^= self.zpos[0][self.pos[0]]
        h ^= self.zpos[1][self.pos[1]]
        self.hash = h
        self.turn = 0

        self.tt = {}
        self.history = {}
        self.killers = {}
        self.nodes = 0
        self.deadline = 0.0

    def gen_moves(self, side):
        start = self.pos[side]
        other = self.pos[1 - side]
        g = self.grid
        result = []
        for d in range(4):
            nb = self.next_dirs[d]
            cur = start
            nxt = nb[cur]
            path = []
            while nxt >= 0:
                v = g[nxt]
                if v == 0 or v == 255 or nxt == other:
                    break
                path.append(cur)
                cur = nxt
                nxt = nb[cur]
            if path:
                result.append((d, cur, tuple(path)))
        return result

    def move_for_dir(self, direction):
        for move in self.gen_moves(self.turn):
            if move[0] == direction:
                return move
        return None

    def do(self, move):
        side = self.turn
        start = self.pos[side]
        dest = move[1]
        path = move[2]
        h = self.hash
        h ^= self.zpos[side][start] ^ self.zpos[side][dest]
        g = self.grid
        z = self.zcell
        for cell in path:
            old = g[cell]
            g[cell] = old - 1
            h ^= z[cell][old] ^ z[cell][old - 1]
        self.pos[side] = dest
        self.turn = 1 - side
        self.hash = h ^ self.zturn
        return start

    def undo(self, move, start):
        side = 1 - self.turn
        dest = move[1]
        path = move[2]
        h = self.hash ^ self.zturn
        self.turn = side
        self.pos[side] = start
        h ^= self.zpos[side][dest] ^ self.zpos[side][start]
        g = self.grid
        z = self.zcell
        for cell in path:
            old = g[cell]
            g[cell] = old + 1
            h ^= z[cell][old] ^ z[cell][old + 1]
        self.hash = h

    def profile(self, side, moves):
        if not moves:
            return (0, 0, 0, 0, 0, 0)
        start = self.pos[side]
        g = self.grid
        max_next = 0
        sum_next = 0
        safe = 0
        total_length = 0
        wins = 0

        for move in moves:
            dest = move[1]
            path = move[2]
            total_length += len(path)
            for cell in path:
                g[cell] -= 1
            self.pos[side] = dest
            try:
                if not self.gen_moves(1 - side):
                    wins += 1
                    nm = 0
                else:
                    nm = len(self.gen_moves(side))
            finally:
                self.pos[side] = start
                for cell in path:
                    g[cell] += 1

            if nm > max_next:
                max_next = nm
            sum_next += nm
            if nm:
                safe += 1

        return (len(moves), max_next, sum_next, safe, total_length, wins)

    def voronoi(self, side):
        p = self.pos[side]
        q = self.pos[1 - side]
        n = self.n
        dist = [-1] * n
        owner = bytearray(n)
        dist[p] = 0
        dist[q] = 0
        owner[p] = 1
        owner[q] = 2
        queue = [p, q]
        head = 0
        g = self.grid

        while head < len(queue):
            cur = queue[head]
            head += 1
            nd = dist[cur] + 1
            oc = owner[cur]
            for d in range(4):
                nxt = self.next_dirs[d][cur]
                if nxt < 0:
                    continue
                v = g[nxt]
                if v == 0 or v == 255:
                    continue
                if dist[nxt] < 0:
                    dist[nxt] = nd
                    owner[nxt] = oc
                    queue.append(nxt)
                elif dist[nxt] == nd and owner[nxt] != oc:
                    owner[nxt] = 3

        cells_a = 0
        cells_b = 0
        dur_a = 0
        dur_b = 0
        for cell in queue:
            oc = owner[cell]
            if oc == 1:
                cells_a += 1
                dur_a += g[cell]
            elif oc == 2:
                cells_b += 1
                dur_b += g[cell]
        return cells_a - cells_b, dur_a - dur_b

    def evaluate(self, moves, ply):
        side = self.turn
        other = 1 - side
        cur = self.profile(side, moves)
        if cur[5]:
            return WIN - (ply + 1)

        opp_moves = self.gen_moves(other)
        opp = self.profile(other, opp_moves)

        score = 160 * (cur[0] - opp[0])
        score += 44 * (cur[1] - opp[1])
        score += 14 * (cur[2] - opp[2])
        score += 28 * (cur[3] - opp[3])
        score += 3 * (cur[4] - opp[4])

        if opp[0] == 0:
            score += 450
        elif opp[0] == 1:
            score += 45
        if cur[0] == 1:
            score -= 45
        if opp[5]:
            score -= 140 * min(opp[5], 2)

        cell_diff, dur_diff = self.voronoi(side)
        score += 4 * cell_diff + dur_diff
        return score

    @staticmethod
    def score_to_tt(score, ply):
        if score > MATE:
            return score + ply
        if score < -MATE:
            return score - ply
        return score

    @staticmethod
    def score_from_tt(score, ply):
        if score > MATE:
            return score - ply
        if score < -MATE:
            return score + ply
        return score

    def check_time(self):
        if (self.nodes & 63) == 0 and time.perf_counter() >= self.deadline:
            raise SearchTimeout()

    def ordered_moves(self, moves, ply, tt_dir):
        start = self.pos[self.turn]
        killers = self.killers.get(ply)
        k1 = killers[0] if killers else -1
        k2 = killers[1] if killers else -1
        history = self.history
        g = self.grid

        def key(move):
            code = (start << 2) | move[0]
            if move[0] == tt_dir:
                return (3, 0)
            if code == k1:
                return (2, 0)
            if code == k2:
                return (1, 0)
            return (0, history.get(code, 0) * 8 + len(move[2]) + g[move[1]])

        moves.sort(key=key, reverse=True)
        return moves

    def store_tt(self, depth, score, flag, best_dir, ply):
        if len(self.tt) < 500000 or self.hash in self.tt:
            self.tt[self.hash] = (
                depth,
                self.score_to_tt(score, ply),
                flag,
                best_dir,
            )

    def negamax(self, depth, alpha, beta, ply):
        self.nodes += 1
        self.check_time()
        original_alpha = alpha
        tt_dir = 255

        entry = self.tt.get(self.hash)
        if entry is not None:
            edepth, escore, eflag, edir = entry
            tt_dir = edir
            if edepth >= depth:
                value = self.score_from_tt(escore, ply)
                if eflag == EXACT:
                    return value
                if eflag == LOWER and value >= beta:
                    return value
                if eflag == UPPER and value <= alpha:
                    return value

        moves = self.gen_moves(self.turn)
        if not moves:
            value = -WIN + ply
            self.store_tt(255, value, EXACT, 255, ply)
            return value

        if depth <= 0:
            if len(moves) == 1 and ply < 800:
                move = moves[0]
                start = self.do(move)
                try:
                    return -self.negamax(0, -beta, -alpha, ply + 1)
                finally:
                    self.undo(move, start)
            return self.evaluate(moves, ply)

        self.ordered_moves(moves, ply, tt_dir)
        best = -INF
        best_dir = moves[0][0]
        start_pos = self.pos[self.turn]

        for i, move in enumerate(moves):
            start = self.do(move)
            try:
                if i == 0:
                    value = -self.negamax(
                        depth - 1, -beta, -alpha, ply + 1
                    )
                else:
                    value = -self.negamax(
                        depth - 1, -alpha - 1, -alpha, ply + 1
                    )
                    if alpha < value < beta:
                        value = -self.negamax(
                            depth - 1, -beta, -alpha, ply + 1
                        )
            finally:
                self.undo(move, start)

            if value > best:
                best = value
                best_dir = move[0]
            if value > alpha:
                alpha = value
            if alpha >= beta:
                code = (start_pos << 2) | move[0]
                old = self.killers.get(ply)
                if old is None:
                    self.killers[ply] = [code, -1]
                elif old[0] != code:
                    old[1] = old[0]
                    old[0] = code
                self.history[code] = self.history.get(code, 0) + depth * depth + 1
                break

        if best <= original_alpha:
            flag = UPPER
        elif best >= beta:
            flag = LOWER
        else:
            flag = EXACT
        self.store_tt(depth, best, flag, best_dir, ply)
        return best

    def root_iteration(self, depth, moves, previous_scores, preferred, quick):
        if previous_scores:
            ordered = sorted(
                moves,
                key=lambda m: previous_scores.get(m[0], -INF),
                reverse=True,
            )
        else:
            ordered = sorted(moves, key=lambda m: quick[m[0]], reverse=True)
        for i, move in enumerate(ordered):
            if move[0] == preferred:
                if i:
                    ordered.pop(i)
                    ordered.insert(0, move)
                break

        alpha = -INF
        best_score = -INF
        best_dir = ordered[0][0]
        scores = {}

        for move in ordered:
            if time.perf_counter() >= self.deadline:
                raise SearchTimeout()
            start = self.do(move)
            try:
                value = -self.negamax(depth - 1, -INF, -alpha, 1)
            finally:
                self.undo(move, start)
            scores[move[0]] = value
            if value > best_score or (
                value == best_score
                and quick[move[0]] > quick[best_dir]
            ):
                best_score = value
                best_dir = move[0]
            if value > alpha:
                alpha = value

        return best_dir, best_score, scores

    def choose(self, ms_left):
        moves = self.gen_moves(self.turn)
        if len(moves) == 1:
            return moves[0][0]

        now = time.perf_counter()
        remaining = max(0, ms_left) / 1000.0
        safety = min(0.05, remaining * 0.2)
        usable = max(0.0, remaining - safety)
        ice_count = sum(1 for v in self.grid if 0 < v < 255)
        if ice_count < 55 or len(moves) <= 2:
            factor = 0.09
            cap = 1.35
        else:
            factor = 0.065
            cap = 1.05
        budget = min(cap, usable * factor)
        self.deadline = now + budget

        quick = {}
        for move in moves:
            start = self.do(move)
            try:
                opponent = self.turn
                me = 1 - opponent
                opp_mobility = len(self.gen_moves(opponent))
                own_mobility = len(self.gen_moves(me))
                if opp_mobility == 0:
                    value = WIN + own_mobility
                else:
                    value = 120 * (own_mobility - opp_mobility)
                    value += 4 * len(move[2]) + 2 * self.grid[move[1]]
                    if own_mobility == 0:
                        value -= 250
                    elif own_mobility == 1:
                        value -= 25
                    if opp_mobility == 1:
                        value += 35
                quick[move[0]] = value
            finally:
                self.undo(move, start)

        best_quick = max(moves, key=lambda m: quick[m[0]])[0]
        if quick[best_quick] >= WIN:
            return best_quick
        if budget < 0.012:
            return best_quick

        if len(self.tt) > 300000:
            self.tt.clear()
        self.killers = {}
        self.nodes = 0
        best_dir = best_quick
        preferred = best_quick
        previous_scores = {}

        for depth in range(1, 65):
            if time.perf_counter() >= self.deadline:
                break
            try:
                new_dir, new_score, scores = self.root_iteration(
                    depth, moves, previous_scores, preferred, quick
                )
            except SearchTimeout:
                break
            best_dir = new_dir
            preferred = new_dir
            previous_scores = scores
            self.store_tt(depth, new_score, EXACT, new_dir, 0)
            if new_score > MATE or new_score < -MATE:
                break

        return best_dir


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 1

    try:
        sock = socket.create_connection(("localhost", 7474))
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode("ascii") + b"\n")
    except (OSError, UnicodeError):
        return 1

    reader = sock.makefile("rb", buffering=65536)

    def read_line():
        raw = reader.readline()
        if not raw:
            return None
        if raw.endswith(b"\n"):
            raw = raw[:-1]
        return raw.decode("ascii")

    game = None
    try:
        while True:
            line = read_line()
            if line is None:
                break
            if line == "TOURNAMENT_END":
                break

            parts = line.split()
            if not parts:
                continue

            if parts[0] == "GAME":
                width = int(parts[2])
                height = int(parts[3])
                my_side = 0 if parts[4] == "A" else 1
                rows = []
                for _ in range(height):
                    row_line = read_line()
                    if row_line is None:
                        return 0
                    rows.append(row_line.split()[1])
                game = ThinIceGame(width, height, rows, my_side)

            elif parts[0] == "TURN" and game is not None:
                opp_move = parts[1]
                ms_left = int(parts[2])
                if opp_move != "-":
                    direction = DIR_CHARS.index(opp_move)
                    move = game.move_for_dir(direction)
                    if move is not None:
                        game.do(move)

                try:
                    chosen = game.choose(ms_left)
                except Exception:
                    legal = game.gen_moves(game.turn)
                    chosen = legal[0][0] if legal else 0

                move = game.move_for_dir(chosen)
                if move is None:
                    legal = game.gen_moves(game.turn)
                    move = legal[0]
                    chosen = move[0]
                game.do(move)
                sock.sendall(("MOVE " + DIR_CHARS[chosen] + "\n").encode("ascii"))

            elif parts[0] == "RESULT":
                game = None
    except (OSError, UnicodeError, ValueError, IndexError):
        pass
    finally:
        try:
            reader.close()
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
