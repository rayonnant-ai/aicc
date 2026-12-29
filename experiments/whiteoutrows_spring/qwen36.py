# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
# bot author: Claude 3.5 Sonnet
import os
import sys
import socket
import time

sys.setrecursionlimit(5000)

class WhiteoutBot:
    def __init__(self):
        self.name = os.environ.get('BOTNAME')
        if not self.name:
            sys.exit(1)
        self.sock = socket.create_connection(('localhost', 7474))
        self.sock.sendall((self.name + '\n').encode())
        self.f = self.sock.makefile('r')
        self.W = self.H = 0
        self.side = None
        self.my_id = 1
        self.opp_id = 2
        self.grid = []
        self.heights = []
        self.windows = []
        self.turn_num = 0
        self.my_move_count = 0
        self.opp_move_count = 0
        self.has_hidden_opp = False

    def read_line(self):
        line = self.f.readline()
        if not line:
            sys.exit(0)
        return line.rstrip('\n')

    def precompute_windows(self):
        self.windows = []
        dirs = [(0, 1), (1, 0), (1, 1), (1, -1)]
        for r in range(self.H):
            for c in range(self.W):
                for dr, dc in dirs:
                    if 0 <= r + 3 * dr < self.H and 0 <= c + 3 * dc < self.W:
                        self.windows.append((r, c, dr, dc))

    def update_board_from_turn(self, c_str):
        self.turn_num += 1
        if c_str != '-':
            col = int(c_str)
            if self.heights[col] < self.H:
                r = self.heights[col]
                self.grid[r][col] = self.opp_id
                self.heights[col] += 1
            self.opp_move_count += 1
        self.has_hidden_opp = (self.turn_num > 1)

    def apply_my_drop(self, col, r):
        if self.has_hidden_opp:
            if r > self.heights[col]:
                self.grid[self.heights[col]][col] = self.opp_id
                self.heights[col] += 1
        self.grid[r][col] = self.my_id
        self.heights[col] = r + 1
        self.my_move_count += 1

    def check_win_fast(self, player_id, r, c):
        dirs = [(0, 1), (1, 0), (1, 1), (1, -1)]
        for dr, dc in dirs:
            count = 1
            for step in [1, -1]:
                nr, nc = r + dr * step, c + dc * step
                while 0 <= nr < self.H and 0 <= nc < self.W and self.grid[nr][nc] == player_id:
                    count += 1
                    nr += dr * step
                    nc += dc * step
            if count >= 4:
                return True
        return False

    def evaluate(self):
        score = 0
        for r, c, dr, dc in self.windows:
            my_cnt = opp_cnt = empty_cnt = 0
            for i in range(4):
                cell = self.grid[r + i * dr][c + i * dc]
                if cell == self.my_id:
                    my_cnt += 1
                elif cell == self.opp_id:
                    opp_cnt += 1
                else:
                    empty_cnt += 1
            if my_cnt == 4:
                score += 100000
            elif my_cnt == 3 and empty_cnt == 1:
                score += 1000
            elif my_cnt == 2 and empty_cnt == 2:
                score += 100
            elif my_cnt == 1 and empty_cnt == 3:
                score += 10
            if opp_cnt == 4:
                score -= 100000
            elif opp_cnt == 3 and empty_cnt == 1:
                score -= 1000
            elif opp_cnt == 2 and empty_cnt == 2:
                score -= 100
            elif opp_cnt == 1 and empty_cnt == 3:
                score -= 10
        return score

    def get_valid_cols(self):
        return [c for c in range(self.W) if self.heights[c] < self.H]

    def minimax(self, depth, alpha, beta, maximizing, time_limit):
        if time.time() > time_limit:
            return self.evaluate()
        if depth == 0:
            return self.evaluate()

        valid = self.get_valid_cols()
        if not valid:
            return self.evaluate()

        valid.sort(key=lambda c: abs(c - (self.W - 1) / 2))

        if maximizing:
            max_eval = -float('inf')
            for col in valid:
                r = self.heights[col]
                self.grid[r][col] = self.my_id
                self.heights[col] += 1
                if self.check_win_fast(self.my_id, r, col):
                    self.heights[col] -= 1
                    self.grid[r][col] = 0
                    return 100000 + depth
                ev = self.minimax(depth - 1, alpha, beta, False, time_limit)
                self.heights[col] -= 1
                self.grid[r][col] = 0
                max_eval = max(max_eval, ev)
                alpha = max(alpha, ev)
                if beta <= alpha:
                    break
            return max_eval
        else:
            min_eval = float('inf')
            for col in valid:
                r = self.heights[col]
                self.grid[r][col] = self.opp_id
                self.heights[col] += 1
                if self.check_win_fast(self.opp_id, r, col):
                    self.heights[col] -= 1
                    self.grid[r][col] = 0
                    return -100000 - depth
                ev = self.minimax(depth - 1, alpha, beta, True, time_limit)
                self.heights[col] -= 1
                self.grid[r][col] = 0
                min_eval = min(min_eval, ev)
                beta = min(beta, ev)
                if beta <= alpha:
                    break
            return min_eval

    def find_best_move(self, ms_left):
        valid = self.get_valid_cols()
        if not valid:
            return 0

        for col in valid:
            r = self.heights[col]
            self.grid[r][col] = self.my_id
            self.heights[col] += 1
            if self.check_win_fast(self.my_id, r, col):
                self.heights[col] -= 1
                self.grid[r][col] = 0
                return col
            self.heights[col] -= 1
            self.grid[r][col] = 0

        for col in valid:
            r = self.heights[col]
            self.grid[r][col] = self.opp_id
            self.heights[col] += 1
            if self.check_win_fast(self.opp_id, r, col):
                self.heights[col] -= 1
                self.grid[r][col] = 0
                return col
            self.heights[col] -= 1
            self.grid[r][col] = 0

        time_limit = time.time() + (ms_left - 300) / 1000.0
        best_col = valid[0]
        best_score = -float('inf')
        depth = 1
        while depth <= 7:
            alpha = -float('inf')
            beta = float('inf')
            sorted_valid = sorted(valid, key=lambda c: abs(c - (self.W - 1) / 2))
            current_best = sorted_valid[0]
            current_best_score = -float('inf')

            for col in sorted_valid:
                if time.time() > time_limit:
                    break
                r = self.heights[col]
                self.grid[r][col] = self.my_id
                self.heights[col] += 1
                score = self.minimax(depth - 1, alpha, beta, False, time_limit)
                self.heights[col] -= 1
                self.grid[r][col] = 0

                if score > current_best_score:
                    current_best_score = score
                    current_best = col
                alpha = max(alpha, score)

            if time.time() > time_limit - 0.05:
                best_col = current_best
                best_score = current_best_score
                break
            best_col = current_best
            best_score = current_best_score
            depth += 1

        return best_col

    def run(self):
        while True:
            line = self.read_line()
            if line.startswith('GAME'):
                _, g, W, H, side = line.split()
                self.W, self.H = int(W), int(H)
                self.side = side
                self.my_id = 1 if side == 'A' else 2
                self.opp_id = 2 if side == 'A' else 1
                self.grid = [[0] * self.W for _ in range(self.H)]
                self.heights = [0] * self.W
                self.turn_num = 0
                self.my_move_count = 0
                self.opp_move_count = 0
                self.has_hidden_opp = False
                self.precompute_windows()
            elif line.startswith('TURN'):
                _, c_str, ms_str = line.split()
                ms_left = int(ms_str)
                self.update_board_from_turn(c_str)
                col = self.find_best_move(ms_left)
                while True:
                    self.sock.sendall(f'DROP {col}\n'.encode())
                    resp = self.read_line()
                    if resp.startswith('LANDED'):
                        r = int(resp.split()[1])
                        self.apply_my_drop(col, r)
                        break
                    elif resp == 'FULL':
                        valid = self.get_valid_cols()
                        col = valid[0] if valid else col
            elif line.startswith('RESULT'):
                for _ in range(self.H):
                    self.read_line()
            elif line == 'TOURNAMENT_END':
                break

if __name__ == '__main__':
    WhiteoutBot().run()
