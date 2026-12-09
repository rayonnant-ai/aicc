# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
import os
import sys
import socket
import time
import random
from typing import List, Tuple, Dict, Optional

# bot author: GPT-4o (2024-05-13)

DIRS = {'N': (-1, 0), 'E': (0, 1), 'S': (1, 0), 'W': (0, -1)}
DIR_LIST = ['N', 'E', 'S', 'W']

INF = 10**9
MAX_W = 17
MAX_H = 11
MAX_CELLS = MAX_W * MAX_H

# Zobrist hashing tables
random.seed(0xC0FFEE)  # fixed seed for reproducibility
ZOBRIST_BOARD = [[[random.getrandbits(64) for _ in range(6)] for _ in range(MAX_W)] for _ in range(MAX_H)]
ZOBRIST_PLAYER = [[[random.getrandbits(64) for _ in range(MAX_W)] for _ in range(MAX_H)] for _ in range(2)]
ZOBRIST_TURN = random.getrandbits(64)

def val_to_idx(v: int) -> int:
    """Map board value to Zobrist index: -1(rock)->5, 0(water)->0, 1-4->1-4."""
    return 5 if v == -1 else v

class TTEntry:
    __slots__ = ('depth', 'score', 'flag', 'best_move')
    def __init__(self, depth: int, score: int, flag: int, best_move: Optional[str]):
        self.depth = depth
        self.score = score
        self.flag = flag      # 0=exact, 1=alpha, 2=beta
        self.best_move = best_move

class GameState:
    __slots__ = ('W', 'H', 'board', 'a_pos', 'b_pos', 'turn', 'hash')
    def __init__(self, W: int, H: int, board: List[List[int]], a_pos: Tuple[int,int], b_pos: Tuple[int,int], turn: str):
        self.W = W
        self.H = H
        self.board = board
        self.a_pos = a_pos
        self.b_pos = b_pos
        self.turn = turn
        self.hash = 0
        for r in range(H):
            for c in range(W):
                self.hash ^= ZOBRIST_BOARD[r][c][val_to_idx(board[r][c])]
        self.hash ^= ZOBRIST_PLAYER[0][a_pos[0]][a_pos[1]]
        self.hash ^= ZOBRIST_PLAYER[1][b_pos[0]][b_pos[1]]
        if turn == 'A':
            self.hash ^= ZOBRIST_TURN

    def legal_moves(self, player: str) -> List[str]:
        r, c = self.a_pos if player == 'A' else self.b_pos
        other = self.b_pos if player == 'A' else self.a_pos
        moves = []
        for d, (dr, dc) in DIRS.items():
            nr, nc = r + dr, c + dc
            if not (0 <= nr < self.H and 0 <= nc < self.W):
                continue
            val = self.board[nr][nc]
            if val <= 0:  # water or rock
                continue
            if (nr, nc) == other:
                continue
            moves.append(d)
        return moves

    def make_move(self, player: str, direction: str):
        dr, dc = DIRS[direction]
        if player == 'A':
            r, c = self.a_pos
            other_pos = self.b_pos
            player_idx = 0
        else:
            r, c = self.b_pos
            other_pos = self.a_pos
            player_idx = 1

        path = []  # (r, c, old_val)
        cr, cc = r, c
        while True:
            nr, nc = cr + dr, cc + dc
            if not (0 <= nr < self.H and 0 <= nc < self.W):
                break
            val = self.board[nr][nc]
            if val <= 0:
                break
            if (nr, nc) == other_pos:
                break
            # current cell (cr,cc) loses durability
            old_val = self.board[cr][cc]
            path.append((cr, cc, old_val))
            new_val = old_val - 1
            self.board[cr][cc] = new_val
            self.hash ^= ZOBRIST_BOARD[cr][cc][val_to_idx(old_val)]
            self.hash ^= ZOBRIST_BOARD[cr][cc][val_to_idx(new_val)]
            cr, cc = nr, nc

        old_pos = (r, c)
        new_pos = (cr, cc)
        if player == 'A':
            self.a_pos = new_pos
        else:
            self.b_pos = new_pos
        self.hash ^= ZOBRIST_PLAYER[player_idx][old_pos[0]][old_pos[1]]
        self.hash ^= ZOBRIST_PLAYER[player_idx][new_pos[0]][new_pos[1]]

        old_turn = self.turn
        self.turn = 'B' if self.turn == 'A' else 'A'
        self.hash ^= ZOBRIST_TURN

        return (player, path, old_pos, new_pos, old_turn)

    def undo_move(self, info):
        player, path, old_pos, new_pos, old_turn = info
        player_idx = 0 if player == 'A' else 1
        for r, c, old_val in reversed(path):
            cur_val = self.board[r][c]
            self.hash ^= ZOBRIST_BOARD[r][c][val_to_idx(cur_val)]
            self.hash ^= ZOBRIST_BOARD[r][c][val_to_idx(old_val)]
            self.board[r][c] = old_val
        if player == 'A':
            self.a_pos = old_pos
        else:
            self.b_pos = old_pos
        self.hash ^= ZOBRIST_PLAYER[player_idx][new_pos[0]][new_pos[1]]
        self.hash ^= ZOBRIST_PLAYER[player_idx][old_pos[0]][old_pos[1]]
        self.turn = old_turn
        self.hash ^= ZOBRIST_TURN

def heuristic(state: GameState) -> int:
    """Score from perspective of player to move."""
    my_moves = len(state.legal_moves(state.turn))
    opp = 'B' if state.turn == 'A' else 'A'
    opp_moves = len(state.legal_moves(opp))
    return my_moves - opp_moves

class TimeoutError(Exception):
    pass

def negamax(state: GameState, depth: int, alpha: int, beta: int,
            time_limit: float, tt: Dict[int, TTEntry]) -> Tuple[int, Optional[str]]:
    if time.perf_counter() > time_limit:
        raise TimeoutError

    h = state.hash
    if h in tt:
        entry = tt[h]
        if entry.depth >= depth:
            if entry.flag == 0:
                return entry.score, entry.best_move
            elif entry.flag == 1:
                alpha = max(alpha, entry.score)
            elif entry.flag == 2:
                beta = min(beta, entry.score)
            if alpha >= beta:
                return entry.score, entry.best_move

    moves = state.legal_moves(state.turn)
    if not moves:
        return -INF, None

    if depth == 0:
        return heuristic(state), None

    best_score = -INF
    best_move = None
    alpha_orig = alpha

    for move in moves:
        undo = state.make_move(state.turn, move)
        score, _ = negamax(state, depth-1, -beta, -alpha, time_limit, tt)
        score = -score
        state.undo_move(undo)
        if score > best_score:
            best_score = score
            best_move = move
        alpha = max(alpha, best_score)
        if alpha >= beta:
            break

    flag = 0
    if best_score <= alpha_orig:
        flag = 1
    elif best_score >= beta:
        flag = 2
    tt[h] = TTEntry(depth, best_score, flag, best_move)
    return best_score, best_move

def find_best_move(state: GameState, time_limit: float) -> str:
    tt: Dict[int, TTEntry] = {}
    best_move = None
    for depth in range(1, 100):
        try:
            score, move = negamax(state, depth, -INF, INF, time_limit, tt)
            if move is not None:
                best_move = move
        except TimeoutError:
            break
    if best_move is None:
        moves = state.legal_moves(state.turn)
        best_move = moves[0] if moves else 'N'
    return best_move

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())

    sockfile = sock.makefile('r', encoding='ascii')

    state: Optional[GameState] = None
    my_side: Optional[str] = None

    for line in sockfile:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        cmd = parts[0]
        if cmd == 'GAME':
            g = int(parts[1])
            W = int(parts[2])
            H = int(parts[3])
            my_side = parts[4]
            board = []
            a_pos = b_pos = None
            for r in range(H):
                row_line = next(sockfile).strip()
                row = []
                for c, ch in enumerate(row_line):
                    if ch == '#':
                        row.append(-1)
                    elif ch == 'A':
                        a_pos = (r, c)
                        row.append(4)
                    elif ch == 'B':
                        b_pos = (r, c)
                        row.append(4)
                    else:
                        row.append(int(ch))
                board.append(row)
            state = GameState(W, H, board, a_pos, b_pos, 'A')
        elif cmd == 'TURN':
            opp_move = parts[1]
            ms_left = int(parts[2])
            if opp_move != '-':
                opp_side = 'B' if my_side == 'A' else 'A'
                state.make_move(opp_side, opp_move)
            # our turn
            time_budget = min(1.0, max(0.05, (ms_left - 100) / 1000.0))
            time_limit = time.perf_counter() + time_budget
            move = find_best_move(state, time_limit)
            state.make_move(my_side, move)
            sock.sendall(f"MOVE {move}\n".encode())
        elif cmd == 'RESULT':
            state = None
        elif cmd == 'TOURNAMENT_END':
            break

    sock.close()

if __name__ == '__main__':
    main()
