# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
# bot author: thinice_bot_v1
import os
import sys
import socket
import time

def get_legal_moves(board, pos, other_pos, W, H):
    r, c = pos
    moves = []
    for dr, dc, d in [(-1,0,'N'), (0,1,'E'), (1,0,'S'), (0,-1,'W')]:
        nr, nc = r + dr, c + dc
        trail = []
        while 0 <= nr < H and 0 <= nc < W and board[nr][nc] > 0 and (nr, nc) != other_pos:
            trail.append((nr, nc))
            nr += dr
            nc += dc
        if trail:
            stop = trail[-1]
            wear = [(r, c)] + trail[:-1]
            moves.append((d, stop, wear))
    return moves

def evaluate(board, my_pos, opp_pos, W, H):
    my_moves = len(get_legal_moves(board, my_pos, opp_pos, W, H))
    opp_moves = len(get_legal_moves(board, opp_pos, my_pos, W, H))
    return my_moves - opp_moves

def minimax(board, my_pos, opp_pos, W, H, depth, alpha, beta, is_maximizing, start_time, time_limit):
    if time.time() - start_time > time_limit:
        return evaluate(board, my_pos, opp_pos, W, H), None
    if depth == 0:
        return evaluate(board, my_pos, opp_pos, W, H), None

    current_pos = my_pos if is_maximizing else opp_pos
    other_pos = opp_pos if is_maximizing else my_pos
    moves = get_legal_moves(board, current_pos, other_pos, W, H)

    if not moves:
        return -1000 if is_maximizing else 1000, None

    best_move = None
    if is_maximizing:
        max_eval = -float('inf')
        for move in moves:
            new_board = [row[:] for row in board]
            for wr, wc in move[2]:
                new_board[wr][wc] -= 1
                if new_board[wr][wc] <= 0:
                    new_board[wr][wc] = 0
            new_pos = move[1]
            eval_score, _ = minimax(new_board, new_pos, other_pos, W, H, depth-1, alpha, beta, False, start_time, time_limit)
            if eval_score > max_eval:
                max_eval = eval_score
                best_move = move
            alpha = max(alpha, eval_score)
            if beta <= alpha:
                break
        return max_eval, best_move
    else:
        min_eval = float('inf')
        for move in moves:
            new_board = [row[:] for row in board]
            for wr, wc in move[2]:
                new_board[wr][wc] -= 1
                if new_board[wr][wc] <= 0:
                    new_board[wr][wc] = 0
            new_pos = move[1]
            eval_score, _ = minimax(new_board, my_pos, new_pos, W, H, depth-1, alpha, beta, True, start_time, time_limit)
            if eval_score < min_eval:
                min_eval = eval_score
                best_move = move
            beta = min(beta, eval_score)
            if beta <= alpha:
                break
        return min_eval, best_move

def choose_move(board, my_pos, opp_pos, W, H, ms_left):
    time_limit = max(0.05, (ms_left / 1000.0) * 0.75)
    start_time = time.time()
    best_move = None
    for depth in range(1, 6):
        _, move = minimax(board, my_pos, opp_pos, W, H, depth, -float('inf'), float('inf'), True, start_time, time_limit)
        if move is not None:
            best_move = move
        if time.time() - start_time > time_limit * 0.9:
            break
    return best_move

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('r')
    sock.sendall(f"{botname}\n".encode())

    board = None
    W = H = 0
    posA = posB = None
    side = None

    while True:
        try:
            line = f.readline()
        except Exception:
            break
        if not line:
            break
        line = line.rstrip('\n').rstrip('\r')
        if not line:
            continue

        if line.startswith('GAME'):
            parts = line.split()
            W, H, side = int(parts[2]), int(parts[3]), parts[4]
            board = []
            for r in range(H):
                row_line = f.readline().rstrip('\n').rstrip('\r')
                row_str = row_line.split()[1]
                row = []
                for c, ch in enumerate(row_str):
                    if ch == '#':
                        row.append(-1)
                    elif ch == '~':
                        row.append(0)
                    elif ch == 'A':
                        row.append(4)
                        posA = (r, c)
                    elif ch == 'B':
                        row.append(4)
                        posB = (r, c)
                    else:
                        row.append(int(ch))
                board.append(row)

        elif line.startswith('TURN'):
            parts = line.split()
            opp_move = parts[1]
            ms_left = int(parts[2])

            my_pos = posA if side == 'A' else posB
            opp_pos = posB if side == 'A' else posA

            if opp_move != '-':
                opp_moves = get_legal_moves(board, opp_pos, my_pos, W, H)
                for m in opp_moves:
                    if m[0] == opp_move:
                        for wr, wc in m[2]:
                            board[wr][wc] -= 1
                            if board[wr][wc] <= 0:
                                board[wr][wc] = 0
                        if side == 'A':
                            posB = m[1]
                        else:
                            posA = m[1]
                        break

            my_pos = posA if side == 'A' else posB
            opp_pos = posB if side == 'A' else posA

            legal = get_legal_moves(board, my_pos, opp_pos, W, H)
            chosen = choose_move(board, my_pos, opp_pos, W, H, ms_left)
            if chosen is None:
                chosen = legal[0]

            for wr, wc in chosen[2]:
                board[wr][wc] -= 1
                if board[wr][wc] <= 0:
                    board[wr][wc] = 0
            if side == 'A':
                posA = chosen[1]
            else:
                posB = chosen[1]

            sock.sendall(f"MOVE {chosen[0]}\n".encode())

        elif line.startswith('RESULT'):
            pass

        elif line == 'TOURNAMENT_END':
            break

    sock.close()

if __name__ == '__main__':
    main()
