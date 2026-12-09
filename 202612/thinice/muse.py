# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
import time
import random
from collections import deque

sys.setrecursionlimit(10000)

DIRS = [(-1, 0), (0, 1), (1, 0), (0, -1)]
DIR_NAMES = ['N', 'E', 'S', 'W']
DIR_INDEX = {'N': 0, 'E': 1, 'S': 2, 'W': 3}
MATE = 1000000
INF = 10 ** 9


class SearchTimeout(Exception):
    pass


class SoloAbort(Exception):
    pass


class Searcher:
    def __init__(self, board, W, H, rays, neighbours):
        self.board = board
        self.W = W
        self.H = H
        self.N = W * H
        self.rays = rays
        self.neighbours = neighbours
        rng = random.Random(987654321 + W * 1000 + H)
        self.zob = [[rng.getrandbits(64) for _ in range(5)] for _ in range(self.N)]
        self.hash = 0
        for i, v in enumerate(board):
            if v > 0:
                self.hash ^= self.zob[i][v]
        self.tt = {}
        self.deadline = 0.0
        self.nodes = 0
        self.solo_memo = {}
        self.solo_nodes = 0
        self.solo_deadline = 0.0
        self.solo_limit = 0

    # ---------- basic mechanics ----------
    def gen_moves(self, pos, opp):
        board = self.board
        rays = self.rays
        moves = []
        for d in range(4):
            dest = pos
            for cell in rays[pos][d]:
                if board[cell] == 0 or cell == opp:
                    break
                dest = cell
            if dest != pos:
                moves.append((d, dest))
        return moves

    def apply(self, pos, d, dest):
        board = self.board
        worn = [pos]
        for cell in self.rays[pos][d]:
            if cell == dest:
                break
            worn.append(cell)
        h = self.hash
        zob = self.zob
        for c in worn:
            v = board[c]
            h ^= zob[c][v] ^ zob[c][v - 1]
            board[c] = v - 1
        self.hash = h
        return worn

    def undo(self, worn):
        board = self.board
        h = self.hash
        zob = self.zob
        for c in worn:
            v = board[c]
            h ^= zob[c][v] ^ zob[c][v + 1]
            board[c] = v + 1
        self.hash = h

    def dist_from(self, pos):
        dist = [-1] * self.N
        board = self.board
        neigh = self.neighbours
        dist[pos] = 0
        dq = deque([pos])
        while dq:
            cur = dq.popleft()
            nd = dist[cur] + 1
            for nb in neigh[cur]:
                if dist[nb] == -1 and board[nb] > 0:
                    dist[nb] = nd
                    dq.append(nb)
        return dist

    # ---------- evaluation ----------
    def evaluate(self, me, opp, moves_me):
        board = self.board
        moves_opp = self.gen_moves(opp, me)
        mob_me = len(moves_me)
        mob_opp = len(moves_opp)
        if mob_opp == 0:
            opp_bonus = 6000
        else:
            opp_bonus = 0
        dm = self.dist_from(me)
        do = self.dist_from(opp)
        separated = dm[opp] == -1
        cnt_me = 0
        cnt_opp = 0
        dur_me = 0
        dur_opp = 0
        comp_me_c = 0
        comp_me_s = 0
        comp_opp_c = 0
        comp_opp_s = 0
        for i in range(self.N):
            v = board[i]
            if v <= 0:
                continue
            if dm[i] != -1:
                comp_me_c += 1
                comp_me_s += v
                if do[i] == -1 or dm[i] < do[i]:
                    cnt_me += 1
                    dur_me += v
                elif do[i] < dm[i]:
                    cnt_opp += 1
                    dur_opp += v
            if do[i] != -1:
                comp_opp_c += 1
                comp_opp_s += v
                if dm[i] == -1:
                    cnt_opp += 1
                    dur_opp += v
        if separated:
            score = (18 * (comp_me_s - comp_opp_s)
                     + 38 * (comp_me_c - comp_opp_c)
                     + 110 * (mob_me - mob_opp)
                     + 4 * (cnt_me - cnt_opp)
                     + 2 * (dur_me - dur_opp)
                     + opp_bonus)
            return score
        score = (120 * (mob_me - mob_opp)
                 + 7 * (cnt_me - cnt_opp)
                 + 3 * (dur_me - dur_opp)
                 + opp_bonus)
        # Slight preference for standing on a cell with onward options:
        # destinations that are not immediate dead ends are already partly
        # captured by mobility, but add durability of my Voronoi frontier.
        return score

    # ---------- move ordering ----------
    def order_moves(self, me, opp, moves, tt_dir=-1):
        scored = []
        for (d, dest) in moves:
            worn = self.apply(me, d, dest)
            opp_mob = len(self.gen_moves(opp, dest))
            my_mob = len(self.gen_moves(dest, opp))
            self.undo(worn)
            s = -35 * opp_mob + 12 * my_mob + len(worn)
            if d == tt_dir:
                s += 10000
            scored.append((s, d, dest))
        scored.sort(reverse=True)
        return [(d, dest) for (_s, d, dest) in scored]

    # ---------- negamax ----------
    def negamax(self, me, opp, depth, alpha, beta, ply):
        self.nodes += 1
        if (self.nodes & 255) == 0:
            if time.monotonic() > self.deadline:
                raise SearchTimeout()
        moves = self.gen_moves(me, opp)
        if not moves:
            return -MATE + ply
        if depth == 0:
            return self.evaluate(me, opp, moves)
        key = (self.hash, me, opp)
        tt_dir = -1
        entry = self.tt.get(key)
        if entry is not None:
            e_depth, e_val, e_flag, e_dir = entry
            tt_dir = e_dir
            if e_depth >= depth:
                if e_flag == 0:
                    return e_val
                elif e_flag == 1:
                    if e_val > alpha:
                        alpha = e_val
                else:
                    if e_val < beta:
                        beta = e_val
                if alpha >= beta:
                    return e_val
        alpha_orig = alpha
        ordered = self.order_moves(me, opp, moves, tt_dir)
        best = -INF
        best_dir = ordered[0][0]
        for (d, dest) in ordered:
            worn = self.apply(me, d, dest)
            try:
                score = -self.negamax(opp, dest, depth - 1, -beta, -alpha, ply + 1)
            finally:
                self.undo(worn)
            if score > best:
                best = score
                best_dir = d
            if score > alpha:
                alpha = score
            if alpha >= beta:
                break
        if best <= alpha_orig:
            flag = 2
        elif best >= beta:
            flag = 1
        else:
            flag = 0
        if len(self.tt) < 400000:
            self.tt[key] = (depth, best, flag, best_dir)
        return best

    def root_search(self, me, opp, depth):
        moves = self.gen_moves(me, opp)
        ordered = self.order_moves(me, opp, moves)
        alpha = -INF
        beta = INF
        best = -INF
        best_dir = ordered[0][0]
        for (d, dest) in ordered:
            worn = self.apply(me, d, dest)
            try:
                if depth == 1:
                    nxt = self.gen_moves(opp, dest)
                    if not nxt:
                        score = MATE - 1
                    else:
                        score = -self.evaluate(opp, dest, nxt)
                else:
                    score = -self.negamax(opp, dest, depth - 1, -beta, -alpha, 1)
            finally:
                self.undo(worn)
            if score > best:
                best = score
                best_dir = d
            if score > alpha:
                alpha = score
        return best_dir, best

    # ---------- exact solo solver for separated endgames ----------
    def solo_value(self, pos, opp):
        self.solo_nodes += 1
        if self.solo_nodes > self.solo_limit:
            raise SoloAbort()
        if (self.solo_nodes & 511) == 0:
            if time.monotonic() > self.solo_deadline:
                raise SoloAbort()
        key = (self.hash, pos)
        memo = self.solo_memo
        if key in memo:
            return memo[key]
        moves = self.gen_moves(pos, opp)
        if not moves:
            memo[key] = 0
            return 0
        # Try longer / more mobile moves first: finds good lines early.
        cand = []
        for (d, dest) in moves:
            worn = self.apply(pos, d, dest)
            m = len(self.gen_moves(dest, opp))
            self.undo(worn)
            cand.append((m + len(worn) * 0.1, d, dest))
        cand.sort(reverse=True)
        best = 0
        for (_s, d, dest) in cand:
            worn = self.apply(pos, d, dest)
            try:
                val = 1 + self.solo_value(dest, opp)
            finally:
                self.undo(worn)
            if val > best:
                best = val
        memo[key] = best
        return best

    def separated_solo_choice(self, me, opp, moves, budget, start):
        dm = self.dist_from(me)
        if dm[opp] != -1:
            return None
        self.solo_memo = {}
        self.solo_nodes = 0
        self.solo_limit = 60000
        self.solo_deadline = start + max(0.02, budget * 0.92)
        best_dir = None
        best_val = -1
        best_tie = -INF
        try:
            for (d, dest) in moves:
                worn = self.apply(me, d, dest)
                try:
                    val = 1 + self.solo_value(dest, opp)
                    tie = len(self.gen_moves(dest, opp)) * 10 + len(worn)
                finally:
                    self.undo(worn)
                if val > best_val or (val == best_val and tie > best_tie):
                    best_val = val
                    best_dir = d
                    best_tie = tie
        except SoloAbort:
            return None
        return best_dir

    # ---------- top level choice ----------
    def choose(self, me, opp, ms_left):
        moves = self.gen_moves(me, opp)
        if not moves:
            return 0
        if len(moves) == 1:
            return moves[0][0]
        if ms_left is None or ms_left <= 0:
            ms_left = 5000
        total_dur = 0
        ice = 0
        for v in self.board:
            if v > 0:
                total_dur += v
                ice += 1
        own_moves_est = max(6, total_dur // 8)
        budget_ms = ms_left * 0.85 / own_moves_est
        if budget_ms < 25:
            budget_ms = 25
        cap = 750.0
        if ice < 45:
            cap = 1200.0
        if ms_left < 3000:
            cap = min(cap, 160.0)
        if budget_ms > cap:
            budget_ms = cap
        if budget_ms > ms_left * 0.25 and ms_left > 400:
            budget_ms = max(20.0, ms_left * 0.25)
        budget = budget_ms / 1000.0
        start = time.monotonic()

        solo_dir = self.separated_solo_choice(me, opp, moves, budget, start)
        if solo_dir is not None:
            return solo_dir

        if ice > 100:
            max_depth = 9
        elif ice > 60:
            max_depth = 11
        elif ice > 35:
            max_depth = 14
        else:
            max_depth = 22

        self.deadline = start + budget
        self.nodes = 0
        # Greedy fallback (depth-1 result will replace this quickly).
        best_dir = self.order_moves(me, opp, moves)[0][0]
        try:
            for depth in range(1, max_depth + 1):
                self.deadline = start + budget
                d_dir, score = self.root_search(me, opp, depth)
                best_dir = d_dir
                if score > MATE - 1000:
                    break
                if time.monotonic() - start > budget * 0.55 and depth >= 5:
                    # Next iteration is unlikely to finish usefully.
                    if depth >= 7:
                        break
        except SearchTimeout:
            pass
        except Exception:
            pass
        return best_dir


def build_rays(board, W, H):
    N = W * H
    rays = [[None, None, None, None] for _ in range(N)]
    neighbours = [[] for _ in range(N)]
    for r in range(H):
        for c in range(W):
            idx = r * W + c
            if board[idx] == -1:
                continue
            for d, (dr, dc) in enumerate(DIRS):
                lst = []
                nr, nc = r + dr, c + dc
                while 0 <= nr < H and 0 <= nc < W and board[nr * W + nc] != -1:
                    lst.append(nr * W + nc)
                    nr += dr
                    nc += dc
                rays[idx][d] = lst
                if lst:
                    neighbours[idx].append(lst[0])
    for i in range(N):
        for d in range(4):
            if rays[i][d] is None:
                rays[i][d] = []
    return rays, neighbours


def slide_dest(board, rays, pos, opp, d):
    dest = pos
    for cell in rays[pos][d]:
        if board[cell] == 0 or cell == opp:
            break
        dest = cell
    return dest


def apply_slide(board, rays, pos, opp, d):
    dest = slide_dest(board, rays, pos, opp, d)
    if dest == pos:
        return dest
    board[pos] -= 1
    for cell in rays[pos][d]:
        if cell == dest:
            break
        board[cell] -= 1
    return dest


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    try:
        sock.sendall((name + '\n').encode('ascii'))
        f = sock.makefile('rb')
        board = None
        W = H = 0
        rays = None
        neighbours = None
        searcher = None
        my_side = 'A'
        pos = {'A': -1, 'B': -1}
        in_game = False
        while True:
            raw = f.readline()
            if not raw:
                break
            try:
                line = raw.decode('ascii')
            except Exception:
                continue
            if line.endswith('\n'):
                line = line[:-1]
            if line.endswith('\r'):
                line = line[:-1]
            if not line:
                continue
            if line == 'TOURNAMENT_END':
                break
            parts = line.split(' ')
            cmd = parts[0]
            if cmd == 'GAME' and len(parts) >= 5:
                try:
                    W = int(parts[2])
                    H = int(parts[3])
                except Exception:
                    continue
                my_side = parts[4]
                rows = []
                ok = True
                for _ in range(H):
                    rraw = f.readline()
                    if not rraw:
                        ok = False
                        break
                    rline = rraw.decode('ascii')
                    if rline.endswith('\n'):
                        rline = rline[:-1]
                    if rline.startswith('ROW '):
                        rline = rline[4:]
                    rows.append(rline)
                if not ok:
                    break
                board = [0] * (W * H)
                pos = {'A': -1, 'B': -1}
                for r in range(H):
                    row = rows[r] if r < len(rows) else ''
                    for c in range(W):
                        ch = row[c] if c < len(row) else '#'
                        idx = r * W + c
                        if ch == '#':
                            board[idx] = -1
                        elif ch == 'A':
                            board[idx] = 4
                            pos['A'] = idx
                        elif ch == 'B':
                            board[idx] = 4
                            pos['B'] = idx
                        elif '1' <= ch <= '4':
                            board[idx] = ord(ch) - 48
                        else:
                            board[idx] = -1
                rays, neighbours = build_rays(board, W, H)
                searcher = Searcher(board, W, H, rays, neighbours)
                in_game = True
            elif cmd == 'TURN' and len(parts) >= 3 and in_game and searcher is not None:
                opp_move = parts[1]
                try:
                    ms_left = int(parts[2])
                except Exception:
                    ms_left = 20000
                opp_side = 'B' if my_side == 'A' else 'A'
                if opp_move != '-' and opp_move in DIR_INDEX:
                    d = DIR_INDEX[opp_move]
                    new_opp = apply_slide(board, rays, pos[opp_side], pos[my_side], d)
                    pos[opp_side] = new_opp
                    # Board changed outside searcher apply/undo: rebuild hash.
                    searcher.hash = 0
                    for i, v in enumerate(board):
                        if v > 0:
                            searcher.hash ^= searcher.zob[i][v]
                    searcher.tt.clear()
                me_pos = pos[my_side]
                opp_pos = pos[opp_side]
                try:
                    d = searcher.choose(me_pos, opp_pos, ms_left)
                except Exception:
                    mv = searcher.gen_moves(me_pos, opp_pos)
                    d = mv[0][0] if mv else 0
                # Validate legality; fall back to any legal move if needed.
                legal = searcher.gen_moves(me_pos, opp_pos)
                legal_dirs = [x[0] for x in legal]
                if d not in legal_dirs:
                    d = legal_dirs[0] if legal_dirs else 0
                if legal:
                    new_me = apply_slide(board, rays, me_pos, opp_pos, d)
                    pos[my_side] = new_me
                    searcher.hash = 0
                    for i, v in enumerate(board):
                        if v > 0:
                            searcher.hash ^= searcher.zob[i][v]
                    searcher.tt.clear()
                try:
                    sock.sendall(('MOVE ' + DIR_NAMES[d] + '\n').encode('ascii'))
                except Exception:
                    break
            elif cmd == 'RESULT':
                in_game = False
                searcher = None
            else:
                continue
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == '__main__':
    main()
