# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI ChatGPT

import os
import sys
import socket
import time
import random

DIR_CHARS = "NESW"
DIR_INDEX = {"N": 0, "E": 1, "S": 2, "W": 3}
DR = (-1, 0, 1, 0)
DC = (0, 1, 0, -1)

WIN_SCORE = 1_000_000_000
INF = 2_000_000_000
TT_LIMIT = 500_000


class SearchTimeout(Exception):
    pass


class GameState:
    __slots__ = (
        "w", "h", "n", "side", "my_side", "dur", "pos", "to_move", "next_cells",
        "neighbors", "cell_z", "pos_z", "side_z", "zkey", "power", "tt", "nodes"
    )

    def __init__(self, w, h, rows, side_char):
        self.w = w
        self.h = h
        self.n = w * h
        self.side = side_char
        self.my_side = 0 if side_char == "A" else 1
        self.dur = [0] * self.n
        self.pos = [-1, -1]
        self.to_move = 0
        self.power = 0
        for r, row in enumerate(rows):
            base = r * w
            for c, ch in enumerate(row):
                i = base + c
                if ch == "#":
                    self.dur[i] = -1
                elif ch == "A":
                    self.dur[i] = 4
                    self.pos[0] = i
                    self.power += 4
                elif ch == "B":
                    self.dur[i] = 4
                    self.pos[1] = i
                    self.power += 4
                else:
                    d = ord(ch) - 48
                    self.dur[i] = d
                    self.power += d

        nxt = []
        neigh = []
        for r in range(h):
            for c in range(w):
                arr = []
                ns = []
                for d in range(4):
                    rr = r + DR[d]
                    cc = c + DC[d]
                    if 0 <= rr < h and 0 <= cc < w:
                        j = rr * w + cc
                        arr.append(j)
                        ns.append(j)
                    else:
                        arr.append(-1)
                nxt.append(tuple(arr))
                neigh.append(tuple(ns))
        self.next_cells = nxt
        self.neighbors = neigh

        rnd = random.Random(0x51CED1CE ^ (w << 20) ^ (h << 12) ^ self.n)
        self.cell_z = [[rnd.getrandbits(64) for _ in range(6)] for _ in range(self.n)]
        self.pos_z = [[rnd.getrandbits(64) for _ in range(self.n)] for _ in range(2)]
        self.side_z = rnd.getrandbits(64)

        z = 0
        for i, d in enumerate(self.dur):
            z ^= self.cell_z[i][5 if d < 0 else d]
        z ^= self.pos_z[0][self.pos[0]]
        z ^= self.pos_z[1][self.pos[1]]
        self.zkey = z

        self.tt = {}
        self.nodes = 0

    def force_turn(self, player):
        if self.to_move != player:
            self.zkey ^= self.side_z
            self.to_move = player
            self.tt.clear()

    def _build_move(self, player, d):
        start = self.pos[player]
        opp = self.pos[1 - player]
        nxt = self.next_cells
        dur = self.dur
        n = nxt[start][d]
        if n < 0 or n == opp or dur[n] <= 0:
            return None
        worn = [start]
        cur = n
        dist = 1
        while True:
            nn = nxt[cur][d]
            if nn < 0 or nn == opp or dur[nn] <= 0:
                return (d, start, cur, tuple(worn), dist)
            worn.append(cur)
            cur = nn
            dist += 1

    def move_in_dir(self, d):
        return self._build_move(self.to_move, d)

    def legal_moves(self, player=None):
        if player is None:
            player = self.to_move
        start = self.pos[player]
        opp = self.pos[1 - player]
        nxt = self.next_cells
        dur = self.dur
        moves = []
        for d in range(4):
            n = nxt[start][d]
            if n < 0 or n == opp or dur[n] <= 0:
                continue
            worn = [start]
            cur = n
            dist = 1
            while True:
                nn = nxt[cur][d]
                if nn < 0 or nn == opp or dur[nn] <= 0:
                    moves.append((d, start, cur, tuple(worn), dist))
                    break
                worn.append(cur)
                cur = nn
                dist += 1
        return moves

    def legal_count(self, player):
        start = self.pos[player]
        opp = self.pos[1 - player]
        nxt = self.next_cells[start]
        dur = self.dur
        cnt = 0
        for d in range(4):
            n = nxt[d]
            if n >= 0 and n != opp and dur[n] > 0:
                cnt += 1
        return cnt

    def mobility_stats(self, player):
        start = self.pos[player]
        opp = self.pos[1 - player]
        nxt = self.next_cells
        dur = self.dur
        cnt = 0
        total_dist = 0
        stop_dur = 0
        for d in range(4):
            n = nxt[start][d]
            if n < 0 or n == opp or dur[n] <= 0:
                continue
            cnt += 1
            cur = n
            dist = 1
            while True:
                nn = nxt[cur][d]
                if nn < 0 or nn == opp or dur[nn] <= 0:
                    total_dist += dist
                    stop_dur += dur[cur]
                    break
                cur = nn
                dist += 1
        return cnt, total_dist, stop_dur

    def apply_move(self, m):
        p = self.to_move
        start = m[1]
        stop = m[2]
        worn = m[3]

        self.zkey ^= self.pos_z[p][start]
        self.zkey ^= self.pos_z[p][stop]
        self.pos[p] = stop

        dur = self.dur
        cell_z = self.cell_z
        for c in worn:
            old = dur[c]
            new = old - 1
            self.zkey ^= cell_z[c][old]
            self.zkey ^= cell_z[c][new]
            dur[c] = new

        self.power -= len(worn)
        self.to_move ^= 1
        self.zkey ^= self.side_z

    def undo_move(self, m):
        self.to_move ^= 1
        self.zkey ^= self.side_z
        p = self.to_move
        start = m[1]
        stop = m[2]
        worn = m[3]

        self.zkey ^= self.pos_z[p][stop]
        self.zkey ^= self.pos_z[p][start]
        self.pos[p] = start

        dur = self.dur
        cell_z = self.cell_z
        for c in worn:
            old = dur[c]
            new = old + 1
            self.zkey ^= cell_z[c][old]
            self.zkey ^= cell_z[c][new]
            dur[c] = new

        self.power += len(worn)

    def apply_direction(self, d):
        m = self.move_in_dir(d)
        if m is None:
            return False
        self.apply_move(m)
        return True

    def bfs_dist(self, start):
        dur = self.dur
        dist = [-1] * self.n
        dist[start] = 0
        q = [start]
        head = 0
        neigh = self.neighbors
        while head < len(q):
            x = q[head]
            head += 1
            nd = dist[x] + 1
            for y in neigh[x]:
                if dist[y] < 0 and dur[y] > 0:
                    dist[y] = nd
                    q.append(y)
        return dist

    def evaluate(self):
        count_a, ray_a, stop_a = self.mobility_stats(0)
        count_b, ray_b, stop_b = self.mobility_stats(1)

        dist_a = self.bfs_dist(self.pos[0])
        dist_b = self.bfs_dist(self.pos[1])
        dur = self.dur

        if dist_a[self.pos[1]] < 0:
            weight_a = 0
            weight_b = 0
            for i, d in enumerate(dur):
                if d > 0:
                    w = d * 10 + 1
                    if dist_a[i] >= 0:
                        weight_a += w
                    elif dist_b[i] >= 0:
                        weight_b += w
            life_a = weight_a + 35 * count_a + 3 * ray_a + 2 * stop_a
            life_b = weight_b + 35 * count_b + 3 * ray_b + 2 * stop_b
            raw = (life_a - life_b) * 4
            raw += -40 if self.to_move == 0 else 40
        else:
            terr = 0
            for i, d in enumerate(dur):
                if d <= 0:
                    continue
                da = dist_a[i]
                db = dist_b[i]
                if da < 0 or db < 0:
                    continue
                w = d * 8 + 2
                if da < db:
                    terr += w
                elif db < da:
                    terr -= w

            raw = terr
            raw += 55 * (count_a - count_b)
            raw += 5 * (ray_a - ray_b)
            raw += 3 * (stop_a - stop_b)
            raw += 6 * (dur[self.pos[0]] - dur[self.pos[1]])
            if count_b == 0:
                raw += 5000
            if count_a == 0:
                raw -= 5000

        return raw if self.to_move == 0 else -raw

    def order_moves(self, moves, preferred_dir=None):
        if len(moves) <= 1:
            return moves
        scored = []
        for m in moves:
            score = 0
            if preferred_dir is not None and m[0] == preferred_dir:
                score += 100000
            self.apply_move(m)
            opp_moves = self.legal_count(self.to_move)
            mover = 1 - self.to_move
            my_moves = self.legal_count(mover)
            if opp_moves == 0:
                score += 50000
            score += (4 - opp_moves) * 1000
            score += my_moves * 120
            score += self.dur[self.pos[mover]] * 5
            score += m[4]
            self.undo_move(m)
            scored.append((score, m))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [m for _, m in scored]

    def negamax(self, depth, alpha, beta, deadline):
        self.nodes += 1
        if (self.nodes & 1023) == 0 and time.monotonic() >= deadline:
            raise SearchTimeout

        if depth <= 0:
            if self.legal_count(self.to_move) == 0:
                return -WIN_SCORE
            return self.evaluate()

        key = self.zkey
        entry = self.tt.get(key)
        tt_dir = None
        orig_alpha = alpha
        orig_beta = beta
        if entry is not None:
            e_depth, e_flag, e_score, e_dir = entry
            tt_dir = e_dir
            if e_depth >= depth:
                if e_flag == 0:
                    return e_score
                if e_flag > 0:
                    if e_score > alpha:
                        alpha = e_score
                else:
                    if e_score < beta:
                        beta = e_score
                if alpha >= beta:
                    return e_score

        moves = self.legal_moves()
        if not moves:
            return -WIN_SCORE

        moves = self.order_moves(moves, tt_dir)
        best_score = -INF
        best_dir = moves[0][0]

        for m in moves:
            self.apply_move(m)
            score = -self.negamax(depth - 1, -beta, -alpha, deadline)
            self.undo_move(m)

            if score > best_score:
                best_score = score
                best_dir = m[0]
            if score > alpha:
                alpha = score
            if alpha >= beta or best_score >= WIN_SCORE:
                break

        if len(self.tt) > TT_LIMIT:
            self.tt.clear()

        if best_score <= orig_alpha:
            flag = -1
        elif best_score >= orig_beta:
            flag = 1
        else:
            flag = 0
        self.tt[key] = (depth, flag, best_score, best_dir)
        return best_score

    def search_root(self, depth, deadline, preferred_dir=None):
        moves = self.legal_moves()
        if not moves:
            return -WIN_SCORE, None
        moves = self.order_moves(moves, preferred_dir)

        best = moves[0]
        best_score = -INF
        alpha = -INF
        beta = INF

        for m in moves:
            if time.monotonic() >= deadline:
                raise SearchTimeout
            self.apply_move(m)
            score = -self.negamax(depth - 1, -beta, -alpha, deadline)
            self.undo_move(m)

            if score > best_score:
                best_score = score
                best = m
            if score > alpha:
                alpha = score
            if best_score >= WIN_SCORE:
                break

        return best_score, best

    def time_budget(self, ms_left, move_count):
        reserve = 0.08 if ms_left > 1000 else 0.03
        remaining = ms_left / 1000.0 - reserve
        if remaining <= 0.0:
            return 0.0

        est_turns = max(14, min(180, self.power // 4))
        budget = remaining / est_turns * 1.25 + 0.004

        if move_count <= 2:
            budget *= 1.25
        if self.power < 120:
            budget *= 1.45

        cap = 0.22
        if self.power < 120:
            cap = 0.50
        if ms_left < 10000:
            cap = min(cap, 0.22)
        if ms_left < 5000:
            cap = min(cap, 0.12)
        if ms_left < 2000:
            cap = min(cap, 0.04)
        if ms_left < 600:
            cap = min(cap, 0.015)

        return max(0.005, min(cap, budget, remaining * 0.60))

    def choose_move(self, ms_left):
        self.force_turn(self.my_side)
        moves = self.legal_moves()
        if not moves:
            return None
        if len(moves) == 1:
            return moves[0]

        fallback = self.order_moves(moves, None)[0]
        budget = self.time_budget(ms_left, len(moves))
        if budget <= 0.006:
            return fallback

        deadline = time.monotonic() + budget
        best = fallback
        preferred = fallback[0]
        self.nodes = 0

        depth = 1
        while depth <= 200:
            if time.monotonic() >= deadline:
                break
            try:
                score, move = self.search_root(depth, deadline, preferred)
            except SearchTimeout:
                break
            if move is not None:
                best = move
                preferred = move[0]
            if score >= WIN_SCORE or score <= -WIN_SCORE:
                break
            depth += 1

        return best


def read_line(file_obj):
    data = file_obj.readline()
    if not data:
        return None
    if data.endswith(b"\n"):
        data = data[:-1]
    return data.decode("ascii", "strict")


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)

    try:
        name_bytes = (name + "\n").encode("ascii")
    except Exception:
        sys.exit(1)

    try:
        sock = socket.create_connection(("localhost", 7474))
    except Exception:
        sys.exit(1)

    try:
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass

        sock.sendall(name_bytes)
        f = sock.makefile("rb")
        state = None

        while True:
            line = read_line(f)
            if line is None:
                break

            if line.startswith("GAME "):
                parts = line.split()
                if len(parts) < 5:
                    state = None
                    continue
                w = int(parts[2])
                h = int(parts[3])
                side = parts[4]
                rows = []
                ok = True
                for _ in range(h):
                    row_line = read_line(f)
                    if row_line is None:
                        return
                    if not row_line.startswith("ROW "):
                        ok = False
                        rows.append("")
                    else:
                        rows.append(row_line[4:])
                if ok:
                    state = GameState(w, h, rows, side)
                else:
                    state = None

            elif line.startswith("TURN "):
                if state is None:
                    continue
                parts = line.split()
                if len(parts) < 3:
                    continue
                opp_move = parts[1]
                try:
                    ms_left = int(parts[2])
                except Exception:
                    ms_left = 100

                if opp_move != "-":
                    d = DIR_INDEX.get(opp_move)
                    if d is not None:
                        state.apply_direction(d)

                state.force_turn(state.my_side)
                move = state.choose_move(ms_left)
                if move is None:
                    sock.sendall(b"MOVE N\n")
                else:
                    state.apply_move(move)
                    out = ("MOVE " + DIR_CHARS[move[0]] + "\n").encode("ascii")
                    sock.sendall(out)

            elif line.startswith("RESULT "):
                state = None

            elif line == "TOURNAMENT_END":
                break

    except Exception:
        pass
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    main()
