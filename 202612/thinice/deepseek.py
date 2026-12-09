# bot author: DeepSeek V4-Pro-0813 (deepseek/deepseek-v4-pro-0813 via OpenRouter)
# bot author: assistant

import os
import socket
import sys
import time


DIR_LIST = ['N', 'E', 'S', 'W']
DIRS = {'N': (-1, 0), 'E': (0, 1), 'S': (1, 0), 'W': (0, -1)}

INF = 10 ** 9
WIN = 1000000
MAX_DEPTH = 20


class TimeUp(Exception):
    pass


class State:
    __slots__ = ('W', 'H', 'grid', 'posA', 'posB', 'turn')

    def __init__(self, W, H, grid, posA, posB, turn):
        self.W = W
        self.H = H
        self.grid = grid
        self.posA = posA
        self.posB = posB
        self.turn = turn

    def other(self, side):
        return 'B' if side == 'A' else 'A'

    def pos(self, side):
        return self.posA if side == 'A' else self.posB

    def legal_moves(self, side=None):
        if side is None:
            side = self.turn
        r, c = self.pos(side)
        opp = self.pos(self.other(side))
        moves = []
        for d in DIR_LIST:
            dr, dc = DIRS[d]
            nr = r + dr
            nc = c + dc
            if 0 <= nr < self.H and 0 <= nc < self.W:
                cell = self.grid[nr][nc]
                if cell > 0 and (nr, nc) != opp:
                    moves.append(d)
        return moves

    def slide_dest(self, side, d):
        r, c = self.pos(side)
        dr, dc = DIRS[d]
        opp = self.pos(self.other(side))
        dist = 0
        while True:
            nr = r + dr
            nc = c + dc
            if nr < 0 or nr >= self.H or nc < 0 or nc >= self.W:
                break
            cell = self.grid[nr][nc]
            if cell <= 0 or (nr, nc) == opp:
                break
            r, c = nr, nc
            dist += 1
        return (r, c), dist

    def apply_move(self, side, d):
        r, c = self.pos(side)
        dr, dc = DIRS[d]
        opp = self.pos(self.other(side))

        cur_r, cur_c = r, c
        while True:
            nr = cur_r + dr
            nc = cur_c + dc
            if nr < 0 or nr >= self.H or nc < 0 or nc >= self.W:
                break
            cell = self.grid[nr][nc]
            if cell <= 0 or (nr, nc) == opp:
                break
            cur_r, cur_c = nr, nc

        if (cur_r, cur_c) == (r, c):
            raise ValueError('illegal move')

        changes = []
        rr, cc = r, c
        while (rr, cc) != (cur_r, cur_c):
            old = self.grid[rr][cc]
            if old <= 0:
                raise ValueError('wore non-ice')
            self.grid[rr][cc] = old - 1
            changes.append((rr, cc, old))
            rr += dr
            cc += dc

        old_pos = self.pos(side)
        if side == 'A':
            self.posA = (cur_r, cur_c)
        else:
            self.posB = (cur_r, cur_c)

        old_turn = self.turn
        self.turn = self.other(side)
        return (side, old_pos, (cur_r, cur_c), changes, old_turn)

    def undo_move(self, record):
        side, old_pos, new_pos, changes, old_turn = record
        for r, c, old in changes:
            self.grid[r][c] = old
        if side == 'A':
            self.posA = old_pos
        else:
            self.posB = old_pos
        self.turn = old_turn


def other(side):
    return 'B' if side == 'A' else 'A'


def init_state(W, H, rows):
    grid = []
    posA = posB = None
    for r, row in enumerate(rows):
        g_row = []
        for c, ch in enumerate(row):
            if ch == '#':
                g_row.append(-1)
            elif ch == 'A':
                posA = (r, c)
                g_row.append(4)
            elif ch == 'B':
                posB = (r, c)
                g_row.append(4)
            else:
                g_row.append(int(ch))
        grid.append(g_row)
    return State(W, H, grid, posA, posB, 'A')


def adj_durability_sum(state, side):
    r, c = state.pos(side)
    opp = state.pos(other(side))
    total = 0
    for d in DIR_LIST:
        dr, dc = DIRS[d]
        nr = r + dr
        nc = c + dc
        if 0 <= nr < state.H and 0 <= nc < state.W:
            cell = state.grid[nr][nc]
            if cell > 0 and (nr, nc) != opp:
                total += cell
    return total


def evaluate(state):
    me = state.turn
    opp = other(me)

    my_moves = state.legal_moves(me)
    opp_moves = state.legal_moves(opp)

    if not my_moves:
        return -WIN
    if not opp_moves:
        return WIN

    score = 6 * (len(my_moves) - len(opp_moves))
    score += adj_durability_sum(state, me) - adj_durability_sum(state, opp)

    my_pos = state.pos(me)
    opp_pos = state.pos(opp)
    score += state.grid[my_pos[0]][my_pos[1]] - state.grid[opp_pos[0]][opp_pos[1]]
    return score


def _sort_moves(state, side, moves):
    infos = []
    for d in moves:
        stop, dist = state.slide_dest(side, d)
        dur = state.grid[stop[0]][stop[1]]
        infos.append((d, dur, dist))
    infos.sort(key=lambda x: (-x[1], x[2]))
    return [d for d, _, _ in infos]


def order_moves(state, side, moves, previous_best=None):
    if previous_best is not None and previous_best in moves:
        rest = [m for m in moves if m != previous_best]
        return [previous_best] + _sort_moves(state, side, rest)
    return _sort_moves(state, side, moves)


def negamax(state, depth, alpha, beta, deadline, nodes):
    nodes[0] += 1
    if (nodes[0] & 1023) == 0 and time.monotonic() > deadline:
        raise TimeUp

    moves = state.legal_moves(state.turn)
    if not moves:
        return -WIN

    if depth == 0:
        return evaluate(state)

    ordered = order_moves(state, state.turn, moves, None)
    value = -INF

    for move in ordered:
        rec = state.apply_move(state.turn, move)
        try:
            child = -negamax(state, depth - 1, -beta, -alpha, deadline, nodes)
        finally:
            state.undo_move(rec)

        if child > value:
            value = child
        if value > alpha:
            alpha = value
        if alpha >= beta:
            break

    return value


def fallback_move(state, legal):
    me = state.turn
    opp = other(me)
    best = legal[0]
    best_score = -INF

    for d in legal:
        rec = state.apply_move(me, d)
        try:
            opp_moves = state.legal_moves(opp)
            if not opp_moves:
                return d
            my_after = len(state.legal_moves(me))
            score = -3 * len(opp_moves) + my_after
        finally:
            state.undo_move(rec)

        if score > best_score:
            best_score = score
            best = d

    return best


def choose_move(state, legal, ms_left):
    me = state.turn
    opp = other(me)

    if len(legal) == 1:
        return legal[0]

    # Immediate win check.
    for d in legal:
        rec = state.apply_move(me, d)
        try:
            if not state.legal_moves(opp):
                return d
        finally:
            state.undo_move(rec)

    if ms_left < 800:
        return fallback_move(state, legal)

    time_limit_s = min(0.35, (ms_left - 800) / 60000.0)
    if time_limit_s < 0.01:
        time_limit_s = 0.01
    deadline = time.monotonic() + time_limit_s

    best_move = None
    previous_best = None
    nodes = [0]

    try:
        for depth in range(1, MAX_DEPTH + 1):
            if time.monotonic() > deadline:
                break

            ordered = order_moves(state, me, legal, previous_best)
            alpha = -INF
            beta = INF
            current_best = ordered[0]

            for move in ordered:
                rec = state.apply_move(me, move)
                try:
                    val = -negamax(state, depth - 1, -beta, -alpha, deadline, nodes)
                finally:
                    state.undo_move(rec)

                if val > alpha:
                    alpha = val
                    current_best = move
                if alpha >= beta:
                    break

            best_move = current_best
            previous_best = best_move

            if alpha >= WIN - 1000:
                break
            if time.monotonic() > deadline:
                break

    except TimeUp:
        pass

    if best_move is None:
        best_move = fallback_move(state, legal)
    return best_move


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    sock.settimeout(None)
    sock.sendall(name.encode('ascii') + b'\n')

    sf = sock.makefile('r', encoding='ascii', newline='\n')

    W = H = 0
    side = None
    expected_rows = 0
    rows = []
    state = None

    try:
        while True:
            line = sf.readline()
            if not line:
                break
            line = line.rstrip('\r\n')
            if not line:
                continue

            parts = line.split()

            if parts[0] == 'GAME':
                game_no = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
                expected_rows = H
                rows = []
                state = None

            elif parts[0] == 'ROW':
                row_text = line.split(' ', 1)[1]
                rows.append(row_text)
                if len(rows) == expected_rows:
                    state = init_state(W, H, rows)

            elif parts[0] == 'TURN':
                opp_move = parts[1]
                ms_left = int(parts[2])

                if opp_move != '-':
                    opp_side = other(side)
                    try:
                        state.apply_move(opp_side, opp_move)
                    except ValueError:
                        # Should never happen with a legal server-provided move.
                        pass

                legal = state.legal_moves(state.turn)
                if not legal:
                    move = 'N'
                else:
                    move = choose_move(state, legal, ms_left)

                sock.sendall(f'MOVE {move}\n'.encode('ascii'))

                try:
                    state.apply_move(side, move)
                except ValueError:
                    pass

            elif parts[0] == 'RESULT':
                # Wait for the next GAME or TOURNAMENT_END.
                pass

            elif parts[0] == 'TOURNAMENT_END':
                break

    finally:
        try:
            sf.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


if __name__ == '__main__':
    main()
