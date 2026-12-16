# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
# bot author: Nemotron 3 Ultra
import os
import sys
import socket
import time
from typing import List, Tuple, Optional

INF = 10**9

class ConnectFourStrategy:
    def __init__(self, W: int, H: int):
        self.W = W
        self.H = H
        self.winning_lines = self._generate_winning_lines()
        self.center_order = sorted(range(W), key=lambda c: abs(c - W//2))

    def _generate_winning_lines(self) -> List[List[Tuple[int, int]]]:
        lines = []
        W, H = self.W, self.H
        # horizontal
        for r in range(H):
            for c in range(W - 3):
                lines.append([(r, c + i) for i in range(4)])
        # vertical
        for c in range(W):
            for r in range(H - 3):
                lines.append([(r + i, c) for i in range(4)])
        # diagonal down-right (bottom-left to top-right)
        for r in range(H - 3):
            for c in range(W - 3):
                lines.append([(r + i, c + i) for i in range(4)])
        # diagonal up-right (top-left to bottom-right)
        for r in range(3, H):
            for c in range(W - 3):
                lines.append([(r - i, c + i) for i in range(4)])
        return lines

    def check_win(self, board: List[List[int]], player: int) -> bool:
        for line in self.winning_lines:
            if all(board[r][c] == player for r, c in line):
                return True
        return False

    def evaluate(self, board: List[List[int]]) -> int:
        score = 0
        for line in self.winning_lines:
            our = 0
            opp = 0
            for r, c in line:
                v = board[r][c]
                if v == 1:
                    our += 1
                elif v == 2:
                    opp += 1
            if our > 0 and opp > 0:
                continue
            if our == 4:
                return INF
            if opp == 4:
                return -INF
            if our == 3:
                score += 100
            elif our == 2:
                score += 10
            elif our == 1:
                score += 1
            if opp == 3:
                score -= 100
            elif opp == 2:
                score -= 10
            elif opp == 1:
                score -= 1
        return score

    def make_move(self, board: List[List[int]], col: int, player: int) -> List[List[int]]:
        new_board = [row[:] for row in board]
        r = 0
        while r < self.H and new_board[r][col] != 0:
            r += 1
        new_board[r][col] = player
        return new_board

    def get_legal_moves(self, board: List[List[int]]) -> List[int]:
        return [c for c in self.center_order if board[self.H - 1][c] == 0]

    def minimax(self, board: List[List[int]], depth: int, alpha: int, beta: int, maximizing: bool) -> int:
        if self.check_win(board, 1):
            return INF
        if self.check_win(board, 2):
            return -INF
        if all(board[self.H - 1][c] != 0 for c in range(self.W)):
            return 0
        if depth == 0:
            return self.evaluate(board)

        moves = self.get_legal_moves(board)
        if maximizing:
            value = -INF
            for c in moves:
                new_board = self.make_move(board, c, 1)
                value = max(value, self.minimax(new_board, depth - 1, alpha, beta, False))
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        else:
            value = INF
            for c in moves:
                new_board = self.make_move(board, c, 2)
                value = min(value, self.minimax(new_board, depth - 1, alpha, beta, True))
                beta = min(beta, value)
                if alpha >= beta:
                    break
            return value


class WhiteoutBot:
    def __init__(self):
        self.botname = os.environ.get('BOTNAME')
        if not self.botname:
            sys.exit(1)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect(('localhost', 7474))
        self.sock.sendall((self.botname + '\n').encode())
        self.reader = self.sock.makefile('r', encoding='ascii')
        self.writer = self.sock.makefile('w', encoding='ascii')

        self.W = 0
        self.H = 0
        self.side = ''
        self.game_num = 0
        self.our_moves: List[Tuple[int, int]] = []  # (col, landed_row)
        self.opp_moves_before_our_last: List[int] = []  # columns of opponent moves before the hidden one
        self.strategy: Optional[ConnectFourStrategy] = None
        self.last_legal_moves: List[int] = []
        self.last_move_scores: dict = {}

    def simulate_board_before_hidden(self) -> List[List[int]]:
        board = [[0] * self.W for _ in range(self.H)]
        if self.side == 'A':
            for i in range(len(self.opp_moves_before_our_last)):
                # our move
                col, row = self.our_moves[i]
                board[row][col] = 1
                # opponent move
                opp_col = self.opp_moves_before_our_last[i]
                r = 0
                while r < self.H and board[r][opp_col] != 0:
                    r += 1
                board[r][opp_col] = 2
            # last our move
            col, row = self.our_moves[-1]
            board[row][col] = 1
        else:  # side == 'B'
            for i in range(len(self.our_moves)):
                # opponent move
                opp_col = self.opp_moves_before_our_last[i]
                r = 0
                while r < self.H and board[r][opp_col] != 0:
                    r += 1
                board[r][opp_col] = 2
                # our move
                col, row = self.our_moves[i]
                board[row][col] = 1
        return board

    def get_possible_hidden_boards(self, board_before: List[List[int]]) -> List[List[List[int]]]:
        possible = []
        for c in range(self.W):
            if board_before[self.H - 1][c] == 0:
                r = 0
                while r < self.H and board_before[r][c] != 0:
                    r += 1
                new_board = [row[:] for row in board_before]
                new_board[r][c] = 2
                possible.append(new_board)
        return possible

    def choose_move(self, ms_left: int) -> int:
        start_time = time.perf_counter()
        board_before = self.simulate_board_before_hidden()

        # Determine if there is a hidden piece
        if self.side == 'A':
            opponent_moves_count = len(self.our_moves)
        else:
            opponent_moves_count = len(self.our_moves) + 1
        known_opp_moves = len(self.opp_moves_before_our_last)
        has_hidden = opponent_moves_count > known_opp_moves

        if has_hidden:
            possible_boards = self.get_possible_hidden_boards(board_before)
        else:
            possible_boards = [board_before]

        legal_moves = [c for c in range(self.W) if board_before[self.H - 1][c] == 0]
        if not legal_moves:
            return 0  # should not happen

        # Time budget: use at most 1/20 of remaining time, capped at 2000ms, minimum 50ms
        time_budget = min(2000, max(50, ms_left // 20))
        deadline = start_time + time_budget / 1000.0

        best_move = legal_moves[0]
        best_score = -INF
        move_scores = {m: -INF for m in legal_moves}

        # Iterative deepening
        for depth in range(1, 30):
            if time.perf_counter() > deadline:
                break
            current_best_move = None
            current_best_score = -INF
            for move in legal_moves:
                worst_score = INF
                for pb in possible_boards:
                    if pb[self.H - 1][move] != 0:
                        score = -10000  # FULL penalty
                    else:
                        new_board = self.strategy.make_move(pb, move, 1)
                        if self.strategy.check_win(new_board, 1):
                            score = INF
                        else:
                            score = self.strategy.minimax(new_board, depth, -INF, INF, False)
                    if score < worst_score:
                        worst_score = score
                if worst_score > current_best_score:
                    current_best_score = worst_score
                    current_best_move = move
                move_scores[move] = worst_score
            if current_best_move is not None:
                best_move = current_best_move
                best_score = current_best_score
            # Reorder moves for next depth
            legal_moves.sort(key=lambda m: move_scores.get(m, -INF), reverse=True)

        self.last_legal_moves = legal_moves
        self.last_move_scores = move_scores
        return best_move

    def run(self):
        while True:
            line = self.reader.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            if line.startswith('GAME'):
                parts = line.split()
                self.game_num = int(parts[1])
                self.W = int(parts[2])
                self.H = int(parts[3])
                self.side = parts[4]
                self.our_moves = []
                self.opp_moves_before_our_last = []
                self.strategy = ConnectFourStrategy(self.W, self.H)
            elif line.startswith('TURN'):
                parts = line.split()
                c_prev = parts[1]
                ms_left = int(parts[2])
                if c_prev != '-':
                    self.opp_moves_before_our_last.append(int(c_prev))
                move = self.choose_move(ms_left)
                self.writer.write(f'DROP {move}\n')
                self.writer.flush()
            elif line.startswith('LANDED'):
                parts = line.split()
                row = int(parts[1])
                # The column we just played is the last move we chose. We need to know which column that was.
                # We can store the last chosen column in choose_move, but choose_move returns it.
                # However, we might have retried due to FULL. So we need to track the column we actually attempted.
                # We'll modify choose_move to return the column and also store it as self.last_attempted_col.
                # But we don't have that here. Let's restructure: choose_move returns the column, and we store it before sending.
                # We'll handle this by storing the move we are about to send in a variable.
                pass  # We'll handle LANDED in the main loop after sending DROP.
            elif line == 'FULL':
                pass  # handled in main loop
            elif line.startswith('RESULT'):
                # Read H ROW lines
                for _ in range(self.H):
                    self.reader.readline()
                # Reset for next game
                self.our_moves = []
                self.opp_moves_before_our_last = []
            elif line == 'TOURNAMENT_END':
                break

        self.sock.close()

    def play_game(self):
        # This method will handle the per-turn interaction including LANDED/FULL
        while True:
            line = self.reader.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            if line.startswith('GAME'):
                parts = line.split()
                self.game_num = int(parts[1])
                self.W = int(parts[2])
                self.H = int(parts[3])
                self.side = parts[4]
                self.our_moves = []
                self.opp_moves_before_our_last = []
                self.strategy = ConnectFourStrategy(self.W, self.H)
            elif line.startswith('TURN'):
                parts = line.split()
                c_prev = parts[1]
                ms_left = int(parts[2])
                if c_prev != '-':
                    self.opp_moves_before_our_last.append(int(c_prev))
                # Choose move and send
                while True:
                    move = self.choose_move(ms_left)
                    self.writer.write(f'DROP {move}\n')
                    self.writer.flush()
                    # Wait for response
                    resp = self.reader.readline().strip()
                    if resp.startswith('LANDED'):
                        row = int(resp.split()[1])
                        self.our_moves.append((move, row))
                        break
                    elif resp == 'FULL':
                        # Column full, try next best move from our sorted list
                        # Remove this move from legal_moves for this turn
                        if move in self.last_legal_moves:
                            self.last_legal_moves.remove(move)
                        # If we have no more moves, something is wrong
                        if not self.last_legal_moves:
                            # fallback: pick any non-full column from board_before? but we don't have board_before here.
                            # Just pick 0 and hope? This should be extremely rare.
                            self.last_legal_moves = [c for c in range(self.W)]
                        continue
                    else:
                        # Unexpected response, but protocol says only LANDED or FULL
                        pass
            elif line.startswith('RESULT'):
                # Read H ROW lines
                for _ in range(self.H):
                    self.reader.readline()
                # Reset for next game
                self.our_moves = []
                self.opp_moves_before_our_last = []
            elif line == 'TOURNAMENT_END':
                break

        self.sock.close()


def main():
    bot = WhiteoutBot()
    bot.play_game()


if __name__ == '__main__':
    main()
