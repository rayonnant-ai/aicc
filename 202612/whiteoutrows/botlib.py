"""Shared plumbing for the WhiteoutRows test bots (not given to the models).

Tracks the known board (every move except the opponent's latest), the
columns the hidden piece can be in, and offers a small alpha-beta search
that scores a drop against every possible hidden column.
"""
import os
import socket
import sys
import time


class Conn:
    def __init__(self):
        name = os.environ.get('BOTNAME', '')
        if not name:
            sys.exit("BOTNAME missing")
        self.name = name
        self.sock = socket.create_connection(('localhost', 7474))
        self.f = self.sock.makefile('rb')
        self.send(name)

    def send(self, line):
        self.sock.sendall((line + '\n').encode())

    def recv(self):
        line = self.f.readline()
        if not line:
            return None
        return line.decode().rstrip('\n')


class Game:
    """Knowledge for one game, from this bot's side."""

    def __init__(self, W, H, side):
        self.W, self.H = W, H
        self.me = 1 if side == 'A' else 2
        self.opp = 3 - self.me
        self.my_moves = []        # (col, row) landed
        self.opp_known = []       # revealed opponent columns, in order
        self.full_now = set()     # columns answered FULL this game

    def opp_made(self):
        """Opponent moves made when it is my turn."""
        return len(self.my_moves) + (0 if self.me == 1 else 1)

    def reveal(self, tok):
        if tok == '-':
            return
        c = int(tok)
        if len(self.opp_known) < self.opp_made() - 1:
            self.opp_known.append(c)

    def known_board(self):
        """Replay every known move in order. Returns grid[r][c] and heights."""
        W, H = self.W, self.H
        grid = [[0] * W for _ in range(H)]
        hts = [0] * W
        seq = []
        mine, theirs = list(self.my_moves), list(self.opp_known)
        turn = 1                  # A moves first
        while mine or theirs:
            if turn == self.me:
                if not mine:
                    break
                c, r = mine.pop(0)
                seq.append((self.me, c, r))
            else:
                if not theirs:
                    break
                seq.append((self.opp, theirs.pop(0), None))
            turn = 3 - turn
        for who, c, r in seq:
            row = hts[c]
            if r is not None and r != row:
                print(f"inconsistent: my piece in col {c} at row {r}, replay says {row}",
                      file=sys.stderr)
            grid[row][c] = who
            hts[c] += 1
        return grid, hts

    def hidden_candidates(self, grid, hts):
        """Columns the opponent's latest move can be in (empty list if none hidden)."""
        if self.opp_made() == len(self.opp_known):
            return []
        cands = []
        for c in range(self.W):
            if hts[c] >= self.H:
                continue
            if c in self.full_now and hts[c] < self.H - 1:
                continue          # FULL told us more than one piece is missing: impossible
            if c in self.full_now:
                return [c]        # only the hidden piece can have filled it
            g = [row[:] for row in grid]
            g[hts[c]][c] = self.opp
            if four_at(g, hts[c], c):
                continue          # the game would have ended
            cands.append(c)
        return cands


LINES = ((0, 1), (1, 0), (1, 1), (1, -1))


def four_at(g, r, c):
    H, W = len(g), len(g[0])
    me = g[r][c]
    for dr, dc in LINES:
        n = 1
        for s in (1, -1):
            rr, cc = r + s * dr, c + s * dc
            while 0 <= rr < H and 0 <= cc < W and g[rr][cc] == me:
                n += 1
                rr += s * dr
                cc += s * dc
        if n >= 4:
            return True
    return False


def windows(W, H):
    out = []
    for r in range(H):
        for c in range(W):
            for dr, dc in LINES:
                cells = [(r + k * dr, c + k * dc) for k in range(4)]
                if all(0 <= a < H and 0 <= b < W for a, b in cells):
                    out.append(cells)
    return out


class Searcher:
    """Plain full-information alpha-beta with a window-count evaluation."""

    WEIGHT = (0, 1, 6, 40, 0)

    def __init__(self, W, H):
        self.W, self.H = W, H
        self.wins = windows(W, H)
        mid = (W - 1) / 2
        self.order = sorted(range(W), key=lambda c: abs(c - mid))
        self.deadline = 0
        self.nodes = 0

    def evaluate(self, g, me):
        s = 0
        opp = 3 - me
        for cells in self.wins:
            a = b = 0
            for r, c in cells:
                v = g[r][c]
                if v == me:
                    a += 1
                elif v == opp:
                    b += 1
            if a and not b:
                s += self.WEIGHT[a]
            elif b and not a:
                s -= self.WEIGHT[b]
        return s

    def negamax(self, g, hts, me, depth, alpha, beta):
        """Value for `me`, who is to move."""
        self.nodes += 1
        if (self.nodes & 255) == 0 and time.monotonic() > self.deadline:
            raise TimeoutError
        moves = [c for c in self.order if hts[c] < self.H]
        if not moves:
            return 0
        for c in moves:           # immediate win
            r = hts[c]
            g[r][c] = me
            w = four_at(g, r, c)
            g[r][c] = 0
            if w:
                return 100000 + depth
        if depth == 0:
            return self.evaluate(g, me)
        best = -10**9
        for c in moves:
            r = hts[c]
            g[r][c] = me
            hts[c] += 1
            v = -self.negamax(g, hts, 3 - me, depth - 1, -beta, -alpha)
            hts[c] -= 1
            g[r][c] = 0
            if v > best:
                best = v
            if v > alpha:
                alpha = v
            if alpha >= beta:
                break
        return best

    def choose(self, game, budget, worst_weight=0.5):
        """Pick a column: score each drop in every world (one per hidden
        candidate column), combine min and mean. Iterative deepening."""
        grid, hts = game.known_board()
        cands = game.hidden_candidates(grid, hts)
        worlds = []
        for h in (cands or [None]):
            g = [row[:] for row in grid]
            t = hts[:]
            if h is not None:
                g[t[h]][h] = game.opp
                t[h] += 1
            worlds.append((g, t))
        me, opp = game.me, game.opp
        moves = [c for c in self.order if hts[c] < self.H and c not in game.full_now]
        self.deadline = time.monotonic() + budget
        best_col = moves[0]
        depth = 0
        while True:
            try:
                scores = {}
                for c in moves:
                    vals = []
                    for g, t in worlds:
                        if t[c] >= self.H:
                            continue      # FULL in this world; retry handled by caller
                        r = t[c]
                        g[r][c] = me
                        t[c] += 1
                        if four_at(g, r, c):
                            v = 100000
                        else:
                            v = -self.negamax(g, t, opp, depth, -10**9, 10**9)
                        t[c] -= 1
                        g[r][c] = 0
                        vals.append(v)
                    if vals:
                        scores[c] = worst_weight * min(vals) + (1 - worst_weight) * sum(vals) / len(vals)
                best_col = max(moves, key=lambda c: scores.get(c, -10**9))
            except TimeoutError:
                break
            depth += 1
            if depth > 12 or time.monotonic() > self.deadline:
                break
        return best_col


def run(choose_fn, label):
    """Main loop. choose_fn(game, searcher, ms_left) -> column."""
    conn = Conn()
    game = searcher = None
    while True:
        line = conn.recv()
        if line is None or line == 'TOURNAMENT_END':
            break
        parts = line.split()
        if parts[0] == 'GAME':
            W, H = int(parts[2]), int(parts[3])
            game = Game(W, H, parts[4])
            searcher = Searcher(W, H)
        elif parts[0] == 'TURN':
            game.reveal(parts[1])
            ms = int(parts[2])
            while True:
                c = choose_fn(game, searcher, ms)
                conn.send(f"DROP {c}")
                ans = conn.recv()
                if ans is None:
                    return
                if ans == 'FULL':
                    game.full_now.add(c)
                    continue
                if ans.startswith('LANDED'):
                    game.my_moves.append((c, int(ans.split()[1])))
                    break
                print(f"{label}: unexpected {ans!r}", file=sys.stderr)
                break
        elif parts[0] == 'RESULT':
            print(f"{label}: {line}", file=sys.stderr)
