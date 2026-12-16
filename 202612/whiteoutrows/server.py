"""
WhiteoutRows Tournament Server (AICC December 2026, Day 7).

Four-in-a-row with gravity on a W x H board (row 0 = bottom), played in a
whiteout: each bot sees its own pieces, and the opponent's moves one turn
late. On its turn a bot is told the column of the opponent's move before
its latest one, so it never knows where the opponent's newest piece went.

  DROP c   -> LANDED r, or FULL (drop again, same turn; dropping into a
              column already answered FULL to you this game is illegal)

First to own 4 in a row after its own drop wins; a full board is a draw.
After every game the full board is revealed to both bots.

Round-robin. Each matchup: the same 3 boards for everyone, each played
twice with sides swapped; level on game wins goes to a sudden-death pair on
a 4th board, still level = draw. 20 s chess clock per bot per game. Match
points 3/1/0; standings by match points, then games won, then fewest own
drops in won games.
"""
import itertools
import json
import os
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
# Spectator feed for the live stream: one JSON object per line, written to
# local disk only (live/relay_events.py copies it to the stream machine), so
# a slow network can never stall a game. Bots never see it.
EVENTS_DIR = 'events'

# (W, H) per board; the last one is the sudden-death board.
BOARD_SIZES = [(8, 6), (9, 7), (11, 8)]
SD_SIZE = (10, 7)

for _W, _H in BOARD_SIZES + [SD_SIZE]:
    assert 8 <= _W <= 11 and 6 <= _H <= 8 and _W > _H, "board outside the bounds in prompt.md"

DROP_RE = re.compile(r'^DROP (0|[1-9][0-9]?)$')
EMPTY, PA, PB = 0, 1, 2
LINES = ((0, 1), (1, 0), (1, 1), (1, -1))   # (dr, dc): horizontal, vertical, two diagonals


# ── Spectator events ─────────────────────────────────────────────────────────

class Events:
    def __init__(self):
        os.makedirs(EVENTS_DIR, exist_ok=True)
        self.path = os.path.join(EVENTS_DIR, time.strftime('%Y%m%dT%H%M%S') + '.jsonl')
        self.f = open(self.path, 'a', encoding='utf-8')
        self.lock = threading.Lock()
        self.ids = itertools.count(1)
        self.failed = False

    def emit(self, kind, **fields):
        fields = {'t': kind, 'ts': round(time.time(), 3), **fields}
        line = json.dumps(fields, separators=(',', ':')) + '\n'
        with self.lock:
            if self.failed:
                return
            try:
                self.f.write(line)
                self.f.flush()
            except OSError as e:   # the race goes on; the stream loses its feed
                self.failed = True
                print(f"[!] spectator feed stopped: {e}", file=sys.stderr)


EVENTS = None   # set in run_tournament


def emit(kind, **fields):
    if EVENTS is not None:
        EVENTS.emit(kind, **fields)


# ── Rules ────────────────────────────────────────────────────────────────────

def is_four(grid, r, c):
    """True if the piece at (r, c) is part of 4 or more in a row."""
    H, W = len(grid), len(grid[0])
    me = grid[r][c]
    for dr, dc in LINES:
        n = 1
        for s in (1, -1):
            rr, cc = r + s * dr, c + s * dc
            while 0 <= rr < H and 0 <= cc < W and grid[rr][cc] == me:
                n += 1
                rr += s * dr
                cc += s * dc
        if n >= 4:
            return True
    return False


def board_rows(grid):
    """Reveal lines, row 0 (bottom) first: '.' empty, 'A', 'B'."""
    return [f"ROW {r} " + ''.join('.AB'[v] for v in row) for r, row in enumerate(grid)]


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
        self.win_drops = 0            # tiebreak, see play_matchup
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

def play_game(size, players, log_lines, match_id=None, label=''):
    """players = (A, B). Returns (winner_index or None, reason, drops per side).
    winner None with reason 'full' is a draw; with any other reason both
    bots were gone."""
    W, H = size
    grid = [[EMPTY] * W for _ in range(H)]
    heights = [0] * W
    cols = [[], []]                 # landed columns per side, in order
    full_told = [set(), set()]      # columns answered FULL to each side
    gid = next(EVENTS.ids) if EVENTS is not None else 0
    emit('game', id=gid, match=match_id, label=label, W=W, H=H,
         A=players[0].name, B=players[1].name)
    for i, p in enumerate(players):
        p.games += 1
        p.send(f"GAME {p.games} {W} {H} {'AB'[i]}\n")

    clocks = [GAME_CLOCK, GAME_CLOCK]
    history = []
    side = 0
    loser, reason, draw = None, None, False
    for i, p in enumerate(players):
        p.drain()               # nothing is pending at game start; detects EOF
        if not p.alive:
            loser, reason = i, 'disconnected'
            break
    while loser is None and not draw:
        p = players[side]
        if not p.alive:
            loser, reason = side, 'disconnected'
            break
        dropped = p.drain()
        if dropped:
            log_lines.append(f"    note: discarded {dropped} bytes {p.name} sent out of turn")
        if not p.alive:
            loser, reason = side, 'disconnected'
            break
        opp = cols[1 - side]
        seen = str(opp[-2]) if len(opp) >= 2 else '-'
        p.send(f"TURN {seen} {max(0, int(clocks[side] * 1000))}\n")
        t0 = time.monotonic()
        fulls = []
        spent = None            # set on timeout, before the grace wait
        while True:             # one turn: DROPs until one lands
            remaining = clocks[side] - (time.monotonic() - t0)
            try:
                line = p.readline(max(0.0, remaining)) if remaining > 0 else None
            except socket.timeout:
                line = None
            elapsed = time.monotonic() - t0
            if line is None or elapsed > clocks[side]:
                loser, reason = side, 'timeout'
                history.append(f"{'AB'[side]}:timeout({elapsed:.2f}s)")
                spent = elapsed
                try:                # swallow the late answer
                    if p.readline(LATE_GRACE) == '':
                        p.alive = False
                except socket.timeout:
                    pass
                break
            if line == '':
                p.alive = False
                loser, reason = side, 'disconnected'
                break
            m = DROP_RE.match(line[:-1]) if line.endswith('\n') else None
            c = int(m.group(1)) if m else -1
            if not m or c >= W or c in full_told[side]:
                loser, reason = side, 'illegal'
                history.append(f"{'AB'[side]}:illegal({line.strip()[:20]!r})")
                break
            if heights[c] == H:
                full_told[side].add(c)
                fulls.append(c)
                p.send("FULL\n")
                continue
            r = heights[c]
            heights[c] += 1
            grid[r][c] = side + 1
            cols[side].append(c)
            p.moves += 1
            p.send(f"LANDED {r}\n")
            f = ''.join(f"{x}F," for x in fulls)
            history.append(f"{'AB'[side]}{f}{c}({elapsed:.3f}s)")
            emit('drop', id=gid, side='AB'[side], col=c, row=r, fulls=fulls,
                 ms=max(0, int((clocks[side] - elapsed) * 1000)))
            if is_four(grid, r, c):
                loser, reason = 1 - side, 'four'
            elif all(h == H for h in heights):
                draw, reason = True, 'full'
            break
        clocks[side] -= spent if spent is not None else time.monotonic() - t0
        side = 1 - side

    if draw:
        winner = None
        for p in players:
            p.send("RESULT DRAW full\n")
    else:
        winner = 1 - loser
        if not players[winner].alive:
            winner = None       # both gone: nobody wins this game
        for i, p in enumerate(players):
            p.send(f"RESULT {'WIN' if i == winner else 'LOSS'} {reason}\n")
    emit('end', id=gid, winner=None if winner is None else 'AB'[winner], reason=reason)
    reveal = ''.join(line + '\n' for line in board_rows(grid))
    for p in players:
        p.send(reveal)
    log_lines.append(f"    moves: {' '.join(history) if history else '(none)'}")
    log_lines.append(f"    clocks left: A {clocks[0]:.2f}s  B {clocks[1]:.2f}s")
    for line in reversed(board_rows(grid)):
        log_lines.append(f"      {line}")
    return winner, reason, (len(cols[0]), len(cols[1]))


# ── Matchup ──────────────────────────────────────────────────────────────────

def play_matchup(x, y, log, log_lock, match_id=None):
    lines = [f"\n=== MATCH {x.name} vs {y.name} ==="]
    wins = {x: 0, y: 0}

    def pair(size, label):
        for a, b in ((x, y), (y, x)):
            lines.append(f"  game {label} {size[0]}x{size[1]} A={a.name} B={b.name}")
            w, reason, drops = play_game(size, (a, b), lines, match_id, label)
            if w is None:
                if reason == 'full':
                    lines.append(f"    result: draw (full board, {sum(drops)} drops)")
                else:
                    lines.append(f"    result: no winner ({reason}, both disconnected)")
                continue
            winner = (a, b)[w]
            wins[winner] += 1
            winner.game_wins += 1
            # Tiebreak: own drops in games won by four; any other win
            # (opponent illegal, timeout, disconnected) counts as W*H.
            winner.win_drops += drops[w] if reason == 'four' else size[0] * size[1]
            lines.append(f"    result: {winner.name} wins ({reason}, {drops[w]} own drops)")

    for k, size in enumerate(BOARD_SIZES, 1):
        pair(size, f"B{k}")
    if wins[x] == wins[y]:
        lines.append("  tied: sudden-death pair")
        pair(SD_SIZE, "SD")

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
    emit('match', match=match_id, x=x.name, y=y.name, wx=wins[x], wy=wins[y])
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


def standings_rows(clients):
    key = lambda c: (-c.match_points, -c.game_wins, c.win_drops)
    final = sorted(clients, key=key)
    rows = []
    for c in final:
        rank = next(j for j, d in enumerate(final) if key(d) == key(c)) + 1
        tied = sum(1 for d in final if key(d) == key(c)) > 1
        rows.append({'rank': rank, 'tied': tied, 'bot': c.name, 'mp': c.match_points,
                     'w': c.record[0], 'd': c.record[1], 'l': c.record[2],
                     'games': c.game_wins, 'win_drops': c.win_drops})
    return rows


def run_tournament():
    global EVENTS
    rotate_log()
    log = open(LOG_PATH, 'w', encoding='utf-8')
    log_lock = threading.Lock()

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((HOST, PORT))
    server_sock.listen(32)
    server_sock.settimeout(0.5)
    print(f"[*] WhiteoutRows server on {HOST}:{PORT}. Registration window {REGISTRATION_WINDOW}s")
    clients = register_bots(server_sock)
    if len(clients) < 2:
        print("[!] Fewer than two bots registered.")
        log.write("Fewer than two bots registered.\n")
        log.close()
        sys.exit(1)

    EVENTS = Events()
    print(f"[*] Spectator feed: {EVENTS.path}")
    emit('start', bots=[c.name for c in clients],
         boards=[list(sz) for sz in BOARD_SIZES], sd=list(SD_SIZE))
    log.write(f"Tournament: {len(clients)} bots, round-robin.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    log.write("Boards: " + ', '.join(f"B{k} {w}x{h}" for k, (w, h) in enumerate(BOARD_SIZES, 1))
              + f", SD {SD_SIZE[0]}x{SD_SIZE[1]}\n")
    log.flush()

    results = []
    all_rounds = round_robin(clients)
    match_ids = itertools.count(1)
    for rnd, pairs in enumerate(all_rounds, 1):
        print(f"\n[*] Round {rnd}: {len(pairs)} matchups")
        ids = [next(match_ids) for _ in pairs]
        emit('round', n=rnd, of=len(all_rounds),
             pairs=[{'match': m, 'x': x.name, 'y': y.name} for m, (x, y) in zip(ids, pairs)])
        with log_lock:
            log.write(f"\n########## ROUND {rnd} ##########\n")
        out = []
        threads = [threading.Thread(target=lambda x=x, y=y, m=m: out.append(
            play_matchup(x, y, log, log_lock, m)), daemon=True) for m, (x, y) in zip(ids, pairs)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        results.extend(out)
        emit('standings', after_round=rnd, rows=standings_rows(clients))

    for c in clients:
        c.send("TOURNAMENT_END\n")
    emit('final', rows=standings_rows(clients))

    key = lambda c: (-c.match_points, -c.game_wins, c.win_drops)
    final = sorted(clients, key=key)
    log.write("\n========== FINAL STANDINGS ==========\n")
    header = "  rank  bot                               MP   W-D-L   games  win_drops"
    print("\n" + header)
    log.write(header + "\n")
    for c in final:
        rank = next(j for j, d in enumerate(final) if key(d) == key(c)) + 1
        tied = sum(1 for d in final if key(d) == key(c)) > 1
        line = (f"  {str(rank) + ('=' if tied else ''):<5} {c.name:<32} {c.match_points:>3}  "
                f"{c.record[0]:>2}-{c.record[1]}-{c.record[2]:<2}  {c.game_wins:>5}  {c.win_drops:>9}")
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
