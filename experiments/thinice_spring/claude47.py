# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# bot author: Claude (anthropic)
import os
import sys
import socket
import time

DIRS = [('N', -1, 0), ('E', 0, 1), ('S', 1, 0), ('W', 0, -1)]
DIR_MAP = {d: (dr, dc) for d, dr, dc in DIRS}


def legal_moves(board, W, H, pos, other):
    moves = []
    pr, pc = pos
    orr, occ = other
    for d, dr, dc in DIRS:
        r, c = pr, pc
        path = []
        while True:
            nr = r + dr
            nc = c + dc
            if nr < 0 or nr >= H or nc < 0 or nc >= W:
                break
            cell = board[nr][nc]
            if cell <= 0:
                break
            if nr == orr and nc == occ:
                break
            path.append((r, c))
            r = nr
            c = nc
        if path:
            moves.append((d, (r, c), path))
    return moves


def count_moves(board, W, H, pos, other):
    pr, pc = pos
    orr, occ = other
    cnt = 0
    for d, dr, dc in DIRS:
        nr = pr + dr
        nc = pc + dc
        if 0 <= nr < H and 0 <= nc < W:
            if board[nr][nc] > 0 and not (nr == orr and nc == occ):
                cnt += 1
    return cnt


def reachable_area(board, W, H, pos, other):
    seen = {pos}
    stack = [pos]
    orr, occ = other
    while stack:
        pr, pc = stack.pop()
        for d, dr, dc in DIRS:
            r, c = pr, pc
            while True:
                nr = r + dr
                nc = c + dc
                if nr < 0 or nr >= H or nc < 0 or nc >= W:
                    break
                cell = board[nr][nc]
                if cell <= 0:
                    break
                if nr == orr and nc == occ:
                    break
                r = nr
                c = nc
            if (r, c) != (pr, pc) and (r, c) not in seen:
                seen.add((r, c))
                stack.append((r, c))
    return len(seen) - 1


def evaluate(board, W, H, pos_me, pos_opp):
    my_mob = count_moves(board, W, H, pos_me, pos_opp)
    opp_mob = count_moves(board, W, H, pos_opp, pos_me)
    my_r = reachable_area(board, W, H, pos_me, pos_opp)
    opp_r = reachable_area(board, W, H, pos_opp, pos_me)
    return (my_r - opp_r) * 10 + (my_mob - opp_mob) * 2


class TimeUp(Exception):
    pass


def search(board, W, H, pos_me, pos_opp, me_to_move, depth, alpha, beta, deadline, counter):
    counter[0] += 1
    if counter[0] & 255 == 0:
        if time.monotonic() > deadline:
            raise TimeUp

    if me_to_move:
        moves = legal_moves(board, W, H, pos_me, pos_opp)
    else:
        moves = legal_moves(board, W, H, pos_opp, pos_me)

    if not moves:
        return (-100000 - depth) if me_to_move else (100000 + depth)

    if depth == 0:
        return evaluate(board, W, H, pos_me, pos_opp)

    if me_to_move:
        best = -999999
        for d, end, path in moves:
            saved = [board[r][c] for r, c in path]
            for r, c in path:
                board[r][c] -= 1
            try:
                val = search(board, W, H, end, pos_opp, False,
                             depth - 1, alpha, beta, deadline, counter)
            finally:
                for i, (r, c) in enumerate(path):
                    board[r][c] = saved[i]
            if val > best:
                best = val
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best
    else:
        best = 999999
        for d, end, path in moves:
            saved = [board[r][c] for r, c in path]
            for r, c in path:
                board[r][c] -= 1
            try:
                val = search(board, W, H, pos_me, end, True,
                             depth - 1, alpha, beta, deadline, counter)
            finally:
                for i, (r, c) in enumerate(path):
                    board[r][c] = saved[i]
            if val < best:
                best = val
            if best < beta:
                beta = best
            if alpha >= beta:
                break
        return best


def choose_move(board, W, H, pos_me, pos_opp, ms_left):
    moves = legal_moves(board, W, H, pos_me, pos_opp)
    if not moves:
        return 'N'  # shouldn't happen

    budget_s = max(0.03, min(0.35, ms_left / 1000.0 / 40.0))
    deadline = time.monotonic() + budget_s
    counter = [0]

    best_move = moves[0][0]
    move_order = list(moves)

    try:
        for depth in range(1, 40):
            current_best = None
            current_val = -999999
            alpha = -999999
            beta = 999999
            scored = []
            for d, end, path in move_order:
                saved = [board[r][c] for r, c in path]
                for r, c in path:
                    board[r][c] -= 1
                try:
                    val = search(board, W, H, end, pos_opp, False,
                                 depth - 1, alpha, beta, deadline, counter)
                finally:
                    for i, (r, c) in enumerate(path):
                        board[r][c] = saved[i]
                scored.append((val, d, end, path))
                if val > current_val:
                    current_val = val
                    current_best = d
                if current_val > alpha:
                    alpha = current_val
            best_move = current_best
            scored.sort(key=lambda x: -x[0])
            move_order = [(d, end, path) for _, d, end, path in scored]
            if current_val > 50000:
                break
            if current_val < -50000:
                break
    except TimeUp:
        pass

    return best_move


def apply_move(board, W, H, pos, other, direction):
    dr, dc = DIR_MAP[direction]
    r, c = pos
    orr, occ = other
    while True:
        nr = r + dr
        nc = c + dc
        if nr < 0 or nr >= H or nc < 0 or nc >= W:
            break
        cell = board[nr][nc]
        if cell <= 0:
            break
        if nr == orr and nc == occ:
            break
        board[r][c] -= 1
        r = nr
        c = nc
    return (r, c)


def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.stderr.write("BOTNAME not set\n")
        sys.exit(1)

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(('localhost', 7474))
    s.sendall((botname + '\n').encode('ascii'))

    f = s.makefile('rb')

    board = None
    W = H = 0
    side = 'A'
    pos_me = (0, 0)
    pos_opp = (0, 0)
    row_idx = 0

    while True:
        raw = f.readline()
        if not raw:
            break
        try:
            line = raw.decode('ascii').rstrip('\n').rstrip('\r')
        except Exception:
            continue
        if not line:
            continue
        parts = line.split()
        tag = parts[0]

        if tag == 'GAME':
            W = int(parts[2])
            H = int(parts[3])
            side = parts[4]
            board = []
            row_idx = 0
        elif tag == 'ROW':
            row_str = parts[1] if len(parts) > 1 else ''
            row = []
            for c_idx, ch in enumerate(row_str):
                if ch == '#':
                    row.append(-1)
                elif ch in '1234':
                    row.append(int(ch))
                elif ch == 'A':
                    row.append(4)
                    if side == 'A':
                        pos_me = (row_idx, c_idx)
                    else:
                        pos_opp = (row_idx, c_idx)
                elif ch == 'B':
                    row.append(4)
                    if side == 'B':
                        pos_me = (row_idx, c_idx)
                    else:
                        pos_opp = (row_idx, c_idx)
                else:
                    row.append(-1)
            board.append(row)
            row_idx += 1
        elif tag == 'TURN':
            opp_move = parts[1]
            try:
                ms_left = int(parts[2])
            except Exception:
                ms_left = 20000
            if opp_move != '-' and opp_move in DIR_MAP:
                pos_opp = apply_move(board, W, H, pos_opp, pos_me, opp_move)

            move = choose_move(board, W, H, pos_me, pos_opp, ms_left)
            try:
                s.sendall(('MOVE ' + move + '\n').encode('ascii'))
            except Exception:
                break
            pos_me = apply_move(board, W, H, pos_me, pos_opp, move)
        elif tag == 'RESULT':
            board = None
        elif tag == 'TOURNAMENT_END':
            break

    try:
        s.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
