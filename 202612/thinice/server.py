"""
ThinIce Tournament Server (AICC December 2026, Day 2).

Two skaters on a rink with rocks. Every ice cell has a durability, 1-4.
A move is N/E/S/W: the skater slides until the next cell is off the rink,
rock, open water or the other skater, and must move at least one cell.
The cell it started on and every cell it slid through lose 1 durability;
a cell at 0 is open water. The stopping cell is not worn. No legal move on
your turn = loss.

Round-robin. Each matchup: the same 5 boards for everyone, each played twice
with sides swapped; 5-5 goes to a sudden-death pair on a 6th board, still
level = draw. 20 s chess clock per bot per game. Match points 3/1/0;
standings by match points, then games won, then moves made.
"""
import os
import random
import re
import select
import socket
import sys
import threading
import time

# ── Configuration ────────────────────────────────────────────────────────────
HOST = '127.0.0.1'
PORT = 7474
REGISTRATION_WINDOW = 10.0
GAME_CLOCK = 20.0          # seconds per bot per game
LATE_GRACE = 5.0           # after a timeout, wait this long for the late line
MAX_LINE = 64
LOG_PATH = 'results.log'
SEED_BASE = 20261208
ROCK_DENSITY = 0.12
DURABILITY = (1, 2, 3, 4)  # each ice cell's durability, equal shares
START_DURABILITY = 4       # the cells the skaters start on

# (W, H) per board; the last one is the sudden-death board.
BOARD_SIZES = [(13, 9), (14, 10), (15, 10), (16, 11), (17, 11)]
SD_SIZE = (15, 9)
# One seed per board, then the sudden-death board. Each was checked with
# solve_boards.py: none solves within 3M positions. (Board 2's first seed,
# SEED_BASE + 2*7919, solved in ~3M positions / 16 s and was replaced.)
BOARD_SEEDS = [SEED_BASE + 1 * 7919, SEED_BASE + 2 * 7919 + 1, SEED_BASE + 3 * 7919,
               SEED_BASE + 4 * 7919, SEED_BASE + 5 * 7919]
SD_SEED = SEED_BASE + 99 * 7919
assert len(BOARD_SEEDS) == len(BOARD_SIZES)


def tournament_boards():
    boards = [make_board(W, H, sd) for (W, H), sd in zip(BOARD_SIZES, BOARD_SEEDS)]
    return boards, make_board(*SD_SIZE, SD_SEED)


for _W, _H in BOARD_SIZES + [SD_SIZE]:
    assert 13 <= _W <= 17 and 9 <= _H <= 11, "board outside the bounds in prompt.md"

DIRS = {'N': (-1, 0), 'E': (0, 1), 'S': (1, 0), 'W': (0, -1)}
MOVE_RE = re.compile(r'^MOVE ([NESW])$')
ROCK = -1   # grid values: ROCK, 0 = open water, 1..4 = ice durability


# ── Rules ────────────────────────────────────────────────────────────────────

def slide(grid, pos, other, d):
    """Return (end, worn_cells) for a slide, or None if it can't move.
    worn_cells = the start cell and every cell slid through."""
    H, W = len(grid), len(grid[0])
    dr, dc = DIRS[d]
    r, c = pos
    worn = []
    while True:
        nr, nc = r + dr, c + dc
        if not (0 <= nr < H and 0 <= nc < W) or grid[nr][nc] <= 0 or (nr, nc) == other:
            break
        worn.append((r, c))
        r, c = nr, nc
    if not worn:
        return None
    return (r, c), worn


def legal_moves(grid, pos, other):
    return [d for d in 'NESW' if slide(grid, pos, other, d) is not None]


# ── Boards ───────────────────────────────────────────────────────────────────

def reachable(grid, start):
    """Cells reachable by walking (4-neighbour ice), for sanity checks."""
    H, W = len(grid), len(grid[0])
    seen = {start}
    stack = [start]
    while stack:
        r, c = stack.pop()
        for dr, dc in DIRS.values():
            n = (r + dr, c + dc)
            if 0 <= n[0] < H and 0 <= n[1] < W and grid[n[0]][n[1]] > 0 and n not in seen:
                seen.add(n)
                stack.append(n)
    return seen


def make_board(W, H, seed):
    rng = random.Random(seed)
    for _ in range(10000):
        grid = [[ROCK if rng.random() < ROCK_DENSITY else rng.choice(DURABILITY)
                 for _ in range(W)] for _ in range(H)]
        ice = [(r, c) for r in range(H) for c in range(W) if grid[r][c] > 0]
        a = rng.choice(ice)
        b = rng.choice(ice)
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) < (W + H) // 2:
            continue
        grid[a[0]][a[1]] = grid[b[0]][b[1]] = START_DURABILITY
        if len(legal_moves(grid, a, b)) < 2 or len(legal_moves(grid, b, a)) < 2:
            continue
        region = reachable(grid, a)
        if b not in region or len(region) < 0.8 * len(ice):
            continue
        return grid, a, b
    raise RuntimeError(f"no board for {W}x{H} seed {seed}")


def board_rows(grid, a, b):
    """Rows as sent to bots: '#' rock, '1'-'4' ice durability, 'A'/'B' skaters
    (standing on durability-4 ice). There is no water at the start."""
    rows = []
    for r, row in enumerate(grid):
        cells = ['#' if v == ROCK else str(v) for v in row]
        if a[0] == r:
            cells[a[1]] = 'A'
        if b[0] == r:
            cells[b[1]] = 'B'
        rows.append(''.join(cells))
    return rows


# ── Client ───────────────────────────────────────────────────────────────────

class Client:
    """Line reader over a raw socket with its own buffer (socket.makefile
    refuses every read after one timeout)."""

    def __init__(self, sock, name=''):
        self.sock = sock
        self.name = name
        self.buf = b''
        self.alive = True
        self.games = 0
        self.match_points = 0
        self.game_wins = 0
        self.moves = 0
        self.record = [0, 0, 0]       # matchups won / drawn / lost

    def send(self, data):
        if not self.alive:
            return
        try:
            self.sock.sendall(data.encode('ascii'))
        except OSError:
            self.alive = False

    def readline(self, timeout, maxlen=MAX_LINE):
        """One line with its '\\n'; a string without '\\n' if over maxlen;
        '' on EOF. Raises socket.timeout."""
        deadline = time.monotonic() + timeout
        while True:
            nl = self.buf.find(b'\n', 0, maxlen + 1)
            if nl >= 0:
                line, self.buf = self.buf[:nl + 1], self.buf[nl + 1:]
                return line.decode('ascii', 'replace')
            if len(self.buf) > maxlen:
                line, self.buf = self.buf[:maxlen], self.buf[maxlen:]
                return line.decode('ascii', 'replace')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout()
            ready, _, _ = select.select([self.sock], [], [], remaining)
            if not ready:
                raise socket.timeout()
            try:
                chunk = self.sock.recv(65536)
            except OSError:
                chunk = b''
            if not chunk:
                return ''
            self.buf += chunk

    def drain(self):
        """Discard everything the bot sent while it wasn't its turn.
        Returns the number of bytes dropped; marks the bot dead on EOF."""
        dropped = len(self.buf)
        self.buf = b''
        stop = time.monotonic() + 0.5     # a flooding bot can't hold us here
        while self.alive and time.monotonic() < stop:
            ready, _, _ = select.select([self.sock], [], [], 0)
            if not ready:
                break
            try:
                chunk = self.sock.recv(65536)
            except OSError:
                chunk = b''
            if not chunk:
                self.alive = False
                break
            dropped += len(chunk)
        return dropped

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ── One game ─────────────────────────────────────────────────────────────────

def play_game(board, players, log_lines):
    """players = (A, B). Returns (winner_index or None, reason, moves list)."""
    grid0, a0, b0 = board
    grid = [row[:] for row in grid0]
    pos = [a0, b0]
    W, H = len(grid[0]), len(grid)
    rows = board_rows(grid, a0, b0)
    for i, p in enumerate(players):
        p.games += 1
        p.send(f"GAME {p.games} {W} {H} {'AB'[i]}\n" + ''.join(f"ROW {r}\n" for r in rows))

    clocks = [GAME_CLOCK, GAME_CLOCK]
    history = []
    last = '-'
    side = 0
    loser, reason = None, None
    # A bot already gone forfeits before any move is played (0 moves).
    for i, p in enumerate(players):
        if not p.alive:
            loser, reason = i, 'disconnected'
            break
    while loser is None:
        p = players[side]
        if not p.alive:
            loser, reason = side, 'disconnected'
            break
        moves_avail = legal_moves(grid, pos[side], pos[1 - side])
        if not moves_avail:
            loser, reason = side, 'no_moves'
            break
        dropped = p.drain()
        if dropped:
            log_lines.append(f"    note: discarded {dropped} bytes {p.name} sent out of turn")
        if not p.alive:
            loser, reason = side, 'disconnected'
            break
        ms = max(0, int(clocks[side] * 1000))
        p.send(f"TURN {last} {ms}\n")
        t0 = time.monotonic()
        try:
            line = p.readline(clocks[side])
        except socket.timeout:
            line = None
        elapsed = time.monotonic() - t0
        clocks[side] -= elapsed
        if line is None or clocks[side] < 0:
            loser, reason = side, 'timeout'
            history.append(f"{'AB'[side]}:timeout({elapsed:.2f}s)")
            # Swallow the late answer so it can't be read as a later move.
            try:
                late = p.readline(LATE_GRACE)
                if late == '':
                    p.alive = False
            except socket.timeout:
                pass
            break
        if line == '':
            p.alive = False
            loser, reason = side, 'disconnected'
            break
        m = MOVE_RE.match(line[:-1]) if line.endswith('\n') else None
        if not m or m.group(1) not in moves_avail:
            loser, reason = side, 'illegal'
            history.append(f"{'AB'[side]}:illegal({line.strip()[:20]!r})")
            break
        d = m.group(1)
        end, worn = slide(grid, pos[side], pos[1 - side], d)
        for r, c in worn:
            grid[r][c] -= 1
        pos[side] = end
        p.moves += 1
        history.append(f"{'AB'[side]}{d}{len(worn)}({elapsed:.3f}s)")
        last = d
        side = 1 - side

    winner = 1 - loser
    if not players[winner].alive:
        winner = None          # both gone: nobody wins this game
    for i, p in enumerate(players):
        p.send(f"RESULT {'WIN' if i == winner else 'LOSS'} {reason}\n")
    log_lines.append(f"    moves: {' '.join(history) if history else '(none)'}")
    log_lines.append(f"    clocks left: A {clocks[0]:.2f}s  B {clocks[1]:.2f}s")
    return winner, reason, len(history)


# ── Matchup ──────────────────────────────────────────────────────────────────

def play_matchup(x, y, boards, sd_board, log, log_lock):
    lines = [f"\n=== MATCH {x.name} vs {y.name} ==="]
    wins = {x: 0, y: 0}

    def pair(board, label):
        for a, b in ((x, y), (y, x)):
            lines.append(f"  game {label} A={a.name} B={b.name}")
            w, reason, n = play_game(board, (a, b), lines)
            if w is None:
                lines.append(f"    result: no winner ({reason}, both disconnected)")
                continue
            winner = (a, b)[w]
            wins[winner] += 1
            winner.game_wins += 1
            lines.append(f"    result: {winner.name} wins ({reason}, {n} plies)")

    for k, board in enumerate(boards, 1):
        pair(board, f"B{k}")
    if wins[x] == wins[y]:
        lines.append("  tied: sudden-death pair")
        pair(sd_board, "SD")

    if wins[x] > wins[y]:
        x.match_points += 3; x.record[0] += 1; y.record[2] += 1
        verdict = f"{x.name} wins {wins[x]}-{wins[y]}"
    elif wins[y] > wins[x]:
        y.match_points += 3; y.record[0] += 1; x.record[2] += 1
        verdict = f"{y.name} wins {wins[y]}-{wins[x]}"
    else:
        x.match_points += 1; y.match_points += 1
        x.record[1] += 1; y.record[1] += 1
        verdict = f"draw {wins[x]}-{wins[y]}"
    lines.append(f"  MATCH RESULT: {verdict}")
    with log_lock:
        log.write('\n'.join(lines) + '\n')
        log.flush()
    print(f"  {x.name} vs {y.name}: {verdict}")
    return (x.name, y.name, wins[x], wins[y])


def round_robin(players):
    """Circle method. Returns a list of rounds, each a list of (x, y)."""
    ps = list(players)
    if len(ps) % 2:
        ps.append(None)
    n = len(ps)
    rounds = []
    for _ in range(n - 1):
        pairs = [(ps[i], ps[n - 1 - i]) for i in range(n // 2)]
        rounds.append([(a, b) for a, b in pairs if a is not None and b is not None])
        ps = [ps[0]] + [ps[-1]] + ps[1:-1]
    return rounds


# ── Tournament ───────────────────────────────────────────────────────────────

def rotate_log():
    if not os.path.exists(LOG_PATH):
        return
    n = 1
    while os.path.exists(f"{LOG_PATH}.{n}"):
        n += 1
    for i in range(n - 1, 0, -1):
        os.rename(f"{LOG_PATH}.{i}", f"{LOG_PATH}.{i + 1}")
    os.rename(LOG_PATH, f"{LOG_PATH}.1")


def register_bots(server_sock):
    clients, names = [], set()
    lock = threading.Lock()
    name_re = re.compile(r'^[A-Za-z0-9_-]{1,32}$')
    deadline = time.monotonic() + REGISTRATION_WINDOW
    closed = [False]

    def register(conn, addr):
        # Bounds sendall() if a bot stops reading; reads use select first.
        conn.settimeout(10.0)
        c = Client(conn)
        try:
            raw = c.readline(max(0.05, deadline - time.monotonic()))
        except (socket.timeout, OSError):
            raw = ''
        name = raw[:-1] if raw.endswith('\n') else ''
        with lock:
            if closed[0] or not name_re.match(name) or name in names:
                print(f"[!] Rejected registration {raw!r} from {addr}; closing.")
                conn.close()
                return
            names.add(name)
            c.name = name
            clients.append(c)
        print(f"[*] Bot '{name}' joined.")

    threads = []
    while time.monotonic() < deadline:
        try:
            conn, addr = server_sock.accept()
        except socket.timeout:
            continue
        t = threading.Thread(target=register, args=(conn, addr), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join(timeout=1.0)
    with lock:
        closed[0] = True
        return list(clients)


def run_tournament():
    rotate_log()
    log = open(LOG_PATH, 'w', encoding='utf-8')
    log_lock = threading.Lock()

    boards, sd_board = tournament_boards()

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((HOST, PORT))
    server_sock.listen(32)
    server_sock.settimeout(0.5)
    print(f"[*] ThinIce server on {HOST}:{PORT}. Registration window {REGISTRATION_WINDOW}s")
    clients = register_bots(server_sock)
    if len(clients) < 2:
        print("[!] Fewer than two bots registered.")
        log.write("Fewer than two bots registered.\n")
        log.close()
        sys.exit(1)

    log.write(f"Tournament: {len(clients)} bots, round-robin.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    for k, (grid, a, b) in enumerate(boards + [sd_board], 1):
        label = f"B{k}" if k <= len(boards) else "SD"
        log.write(f"Board {label} {len(grid[0])}x{len(grid)}:\n")
        for r in board_rows(grid, a, b):
            log.write(f"  {r}\n")
    log.flush()

    results = []
    for rnd, pairs in enumerate(round_robin(clients), 1):
        print(f"\n[*] Round {rnd}: {len(pairs)} matchups")
        with log_lock:
            log.write(f"\n########## ROUND {rnd} ##########\n")
        out = []
        threads = [threading.Thread(target=lambda x=x, y=y: out.append(
            play_matchup(x, y, boards, sd_board, log, log_lock)), daemon=True) for x, y in pairs]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        results.extend(out)

    for c in clients:
        c.send("TOURNAMENT_END\n")

    key = lambda c: (-c.match_points, -c.game_wins, -c.moves)
    final = sorted(clients, key=key)
    log.write("\n========== FINAL STANDINGS ==========\n")
    header = "  rank  bot                               MP   W-D-L   games  moves"
    print("\n" + header)
    log.write(header + "\n")
    for i, c in enumerate(final):
        rank = next(j for j, d in enumerate(final) if key(d) == key(c)) + 1
        tied = sum(1 for d in final if key(d) == key(c)) > 1
        line = (f"  {str(rank) + ('=' if tied else ''):<5} {c.name:<32} {c.match_points:>3}  "
                f"{c.record[0]:>2}-{c.record[1]}-{c.record[2]:<2}  {c.game_wins:>5}  {c.moves:>5}")
        print(line)
        log.write(line + "\n")
    log.write("\n========== MATCHUPS ==========\n")
    for xn, yn, wx, wy in results:
        log.write(f"  {xn} {wx}-{wy} {yn}\n")
    log.close()
    for c in clients:
        c.close()
    server_sock.close()


if __name__ == '__main__':
    run_tournament()
