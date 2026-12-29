# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
# bot author: ThinIceBot-v1
import os
import sys
import socket
import time


class ThinIceBot:
    DIRS = {'N': (-1, 0), 'E': (0, 1), 'S': (1, 0), 'W': (0, -1)}
    INF = 10 ** 6

    def __init__(self):
        self.sock = None
        self.buf = b''
        self.W = 0
        self.H = 0
        self.board_int = 0
        self.a_pos = 0
        self.b_pos = 0
        self.my_side = ''

    def connect(self):
        botname = os.environ.get('BOTNAME', '')
        if not botname:
            sys.exit(1)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect(('localhost', 7474))
        self.sock.sendall((botname + '\n').encode('ascii'))

    def readline(self):
        while b'\n' not in self.buf:
            data = self.sock.recv(4096)
            if not data:
                return None
            self.buf += data
        idx = self.buf.index(b'\n')
        line = self.buf[:idx]
        self.buf = self.buf[idx + 1:]
        return line.decode('ascii')

    def send(self, msg):
        self.sock.sendall((msg + '\n').encode('ascii'))

    def count_mobility(self, board_int, my_pos, opp_pos):
        r, c = divmod(my_pos, self.W)
        cnt = 0
        if r > 0:
            idx = (r - 1) * self.W + c
            if idx != opp_pos:
                if ((board_int >> (idx * 3)) & 7) > 1:
                    cnt += 1
        if c + 1 < self.W:
            idx = r * self.W + (c + 1)
            if idx != opp_pos:
                if ((board_int >> (idx * 3)) & 7) > 1:
                    cnt += 1
        if r + 1 < self.H:
            idx = (r + 1) * self.W + c
            if idx != opp_pos:
                if ((board_int >> (idx * 3)) & 7) > 1:
                    cnt += 1
        if c > 0:
            idx = r * self.W + (c - 1)
            if idx != opp_pos:
                if ((board_int >> (idx * 3)) & 7) > 1:
                    cnt += 1
        return cnt

    def gen_moves(self, board_int, my_pos, opp_pos):
        moves = []
        r, c = divmod(my_pos, self.W)
        if r > 0:
            idx = (r - 1) * self.W + c
            if idx != opp_pos and ((board_int >> (idx * 3)) & 7) > 1:
                moves.append('N')
        if c + 1 < self.W:
            idx = r * self.W + (c + 1)
            if idx != opp_pos and ((board_int >> (idx * 3)) & 7) > 1:
                moves.append('E')
        if r + 1 < self.H:
            idx = (r + 1) * self.W + c
            if idx != opp_pos and ((board_int >> (idx * 3)) & 7) > 1:
                moves.append('S')
        if c > 0:
            idx = r * self.W + (c - 1)
            if idx != opp_pos and ((board_int >> (idx * 3)) & 7) > 1:
                moves.append('W')
        return moves

    def apply_move(self, board_int, my_pos, opp_pos, move):
        r, c = divmod(my_pos, self.W)
        dr, dc = self.DIRS[move]
        pr, pc = r, c
        W = self.W
        H = self.H
        while True:
            npr, npc = pr + dr, pc + dc
            if npr < 0 or npr >= H or npc < 0 or npc >= W:
                break
            nidx = npr * W + npc
            if nidx == opp_pos:
                break
            if ((board_int >> (nidx * 3)) & 7) <= 1:
                break
            pr, pc = npr, npc
        new_board = board_int
        cr, cc = r, c
        while (cr, cc) != (pr, pc):
            idx = cr * W + cc
            shift = idx * 3
            v = (new_board >> shift) & 7
            new_board = (new_board & ~(7 << shift)) | ((v - 1) << shift)
            cr += dr
            cc += dc
        return new_board, pr * W + pc

    def evaluate(self, board_int, my_pos, opp_pos):
        my_mob = self.count_mobility(board_int, my_pos, opp_pos)
        if my_mob == 0:
            return -self.INF
        opp_mob = self.count_mobility(board_int, opp_pos, my_pos)
        my_dur = ((board_int >> (my_pos * 3)) & 7) - 1
        opp_dur = ((board_int >> (opp_pos * 3)) & 7) - 1
        return (my_mob - opp_mob) * 100 + (my_dur - opp_dur) * 10

    def search(self, board_int, my_pos, opp_pos, ms_left):
        time_limit = max(0.05, min(2.0, ms_left / 20000.0))
        start_time = time.perf_counter()
        nodes = [0]

        gen_moves = self.gen_moves
        apply_move = self.apply_move
        count_mobility = self.count_mobility
        evaluate = self.evaluate
        INF = self.INF

        moves = gen_moves(board_int, my_pos, opp_pos)
        if len(moves) == 1:
            return moves[0]

        scored = []
        for m in moves:
            nb, nmp = apply_move(board_int, my_pos, opp_pos, m)
            opp_m = count_mobility(nb, opp_pos, nmp)
            if opp_m == 0:
                return m
            my_m = count_mobility(nb, nmp, opp_pos)
            scored.append((my_m - opp_m, m))
        scored.sort(reverse=True)
        moves = [m for _, m in scored]
        best_move = moves[0]

        def negamax(bi, mp, op, alpha, beta, depth, max_depth):
            nodes[0] += 1
            if (nodes[0] & 2047) == 0:
                if time.perf_counter() - start_time > time_limit:
                    raise TimeoutError()

            mv = gen_moves(bi, mp, op)
            if not mv:
                return -INF

            if depth == max_depth:
                return evaluate(bi, mp, op)

            if len(mv) > 1:
                mscored = []
                for m in mv:
                    nb, nmp = apply_move(bi, mp, op, m)
                    op_m = count_mobility(nb, op, nmp)
                    if op_m == 0:
                        return INF
                    my_m = count_mobility(nb, nmp, op)
                    mscored.append((my_m - op_m, m))
                mscored.sort(reverse=True)
                mv = [m for _, m in mscored]

            best = -INF
            for m in mv:
                nb, nmp = apply_move(bi, mp, op, m)
                sc = -negamax(nb, op, nmp, -beta, -alpha, depth + 1, max_depth)
                if sc > best:
                    best = sc
                    if best > alpha:
                        alpha = best
                        if alpha >= beta:
                            break
            return best

        try:
            for max_depth in range(1, 100):
                cur_best = None
                cur_score = -INF
                ordered = [best_move] + [m for m in moves if m != best_move]
                for m in ordered:
                    nb, nmp = apply_move(board_int, my_pos, opp_pos, m)
                    sc = -negamax(nb, opp_pos, nmp, -INF, INF, 1, max_depth)
                    if sc > cur_score:
                        cur_score = sc
                        cur_best = m
                    if time.perf_counter() - start_time > time_limit:
                        break
                if time.perf_counter() - start_time > time_limit:
                    break
                best_move = cur_best
                if cur_score >= 900000:
                    break
        except TimeoutError:
            pass
        return best_move

    def run(self):
        self.connect()
        while True:
            line = self.readline()
            if line is None:
                break
            parts = line.split()
            if not parts:
                continue
            cmd = parts[0]
            if cmd == 'GAME':
                self.W = int(parts[2])
                self.H = int(parts[3])
                self.my_side = parts[4]
                self.board_int = 0
                self.a_pos = -1
                self.b_pos = -1
                rows = []
                for _ in range(self.H):
                    rows.append(self.readline())
                for r in range(self.H):
                    row = rows[r]
                    for c in range(self.W):
                        ch = row[c]
                        idx = r * self.W + c
                        if ch == '#':
                            v = 0
                        elif ch == 'A':
                            v = 5
                            self.a_pos = idx
                        elif ch == 'B':
                            v = 5
                            self.b_pos = idx
                        else:
                            v = int(ch) + 1
                        self.board_int |= (v << (idx * 3))
            elif cmd == 'TURN':
                opp_move = parts[1]
                ms_left = int(parts[2])
                if opp_move != '-':
                    if self.my_side == 'A':
                        opp_pos = self.b_pos
                        my_pos = self.a_pos
                    else:
                        opp_pos = self.a_pos
                        my_pos = self.b_pos
                    self.board_int, new_opp_pos = self.apply_move(self.board_int, opp_pos, my_pos, opp_move)
                    if self.my_side == 'A':
                        self.b_pos = new_opp_pos
                    else:
                        self.a_pos = new_opp_pos
                else:
                    if self.my_side == 'A':
                        my_pos = self.a_pos
                        opp_pos = self.b_pos
                    else:
                        my_pos = self.b_pos
                        opp_pos = self.a_pos
                best = self.search(self.board_int, my_pos, opp_pos, ms_left)
                self.board_int, new_my_pos = self.apply_move(self.board_int, my_pos, opp_pos, best)
                if self.my_side == 'A':
                    self.a_pos = new_my_pos
                else:
                    self.b_pos = new_my_pos
                self.send(f'MOVE {best}')
            elif cmd == 'RESULT':
                pass
            elif cmd == 'TOURNAMENT_END':
                break


if __name__ == '__main__':
    bot = ThinIceBot()
    bot.run()
