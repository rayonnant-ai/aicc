"""
GiftGrab Tournament Server (AICC December 2026, Day 10, the finale).

Two bots on a walled grid, moving at the same time, collect gifts worth 1 to
9. Each turn both bots get the full state and answer MOVE <g> <t> <N|E|S|W|STAY>
within 150 ms; a missing answer counts as STAY. A move is blocked if it would
leave the board, enter a wall, enter the opponent's current cell, or enter
the same cell as the opponent's move. Gifts appear in 180-degree-symmetric
pairs from a schedule fixed per board. 150 turns; the higher total wins.

Round-robin. Each matchup: 3 boards, each played twice with the starting
corners swapped. Matchup: more game wins, then more gift value over its six
games, else a draw. Match points 3/1/0; standings by match points, then
game wins, then gift value.

Matchups run one at a time and every turn lasts TURN_PERIOD, so the live
stream can show each game at the speed it is played. For test races only,
GG_FAST=1 drops the turn padding and the gap between games, and
GG_CONCURRENT=1 runs each round's matchups at the same time.
"""
import itertools
import json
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
MOVE_DEADLINE = 0.150      # seconds from sending TURN to the last accepted MOVE
FAST = os.environ.get('GG_FAST') == '1'
CONCURRENT = os.environ.get('GG_CONCURRENT') == '1'
TURN_PERIOD = 0.0 if FAST else 0.150   # minimum wall time of a turn (live pacing)
GAME_GAP = 0.0 if FAST else 2.0        # pause between games (live pacing)
TURNS = 150
MAX_LINE = 32
LOG_PATH = 'results.log'
# Spectator feed for the live stream: one JSON object per line, written to
# local disk only (live/relay_events.py copies it to the stream machine), so
# a slow network can never stall a game. Bots never see it.
EVENTS_DIR = 'events'

# Boards from make_boards.py ('#' wall, '.' floor), row 0 at the top.
BOARDS = {
    'B1': [
        '...............',
        '........#....##',
        '........##.....',
        '..#.....####...',
        '.........#.....',
        '......#.#......',
        '.....#.........',
        '...####.....#..',
        '.....##........',
        '##....#........',
        '...............',
    ],
    'B2': [
        '...........##..#...',
        '...........#...#...',
        '........##.....#...',
        '#....#...........##',
        '.....##...#.......#',
        '.....#....#.##....#',
        '..#.............#..',
        '#....##.#....#.....',
        '#.......#...##.....',
        '##...........#....#',
        '...#.....##........',
        '...#...#...........',
        '...#..##...........',
    ],
    'B3': [
        '....#.........#.....###',
        '..#.....#####.#.....##.',
        '.......................',
        '.......##.......##.....',
        '.....................#.',
        '##...#...............#.',
        '....###.#....##.#....#.',
        '.#..###.........###..#.',
        '.#....#.##....#.###....',
        '.#...............#...##',
        '.#.....................',
        '.....##.......##.......',
        '.......................',
        '.##.....#.#####.....#..',
        '###.....#.........#....',
    ],
}
BOARD_SEEDS = {'B1': 20261218_1, 'B2': 20261218_2, 'B3': 20261218_3}
INITIAL_PAIRS = {'B1': 6, 'B2': 8, 'B3': 10}
SPAWN_CHANCE = {'B1': 0.22, 'B2': 0.28, 'B3': 0.34}   # chance of a new pair after each turn

MOVE_RE = re.compile(r'^MOVE ([1-9][0-9]{0,3}) ([1-9][0-9]{0,2}) (N|E|S|W|STAY)$')
DIRS = {'N': (0, -1), 'E': (1, 0), 'S': (0, 1), 'W': (-1, 0), 'STAY': (0, 0)}


def board_size(name):
    rows = BOARDS[name]
    return len(rows[0]), len(rows)


def check_boards():
    for name, rows in BOARDS.items():
        W, H = board_size(name)
        assert all(len(r) == W and set(r) <= set('.#') for r in rows), name
        assert 9 <= W <= 25 and 9 <= H <= 25, f"{name} outside the bounds in prompt.md"
        for y in range(H):
            for x in range(W):
                assert rows[y][x] == rows[H - 1 - y][W - 1 - x], f"{name} not symmetric"
        assert rows[0][0] == '.' and rows[H - 1][W - 1] == '.', name
        floor = [(x, y) for y in range(H) for x in range(W) if rows[y][x] == '.']
        seen, stack = {floor[0]}, [floor[0]]
        while stack:
            x, y = stack.pop()
            for dx, dy in DIRS.values():
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and rows[ny][nx] == '.' and (nx, ny) not in seen:
                    seen.add((nx, ny))
                    stack.append((nx, ny))
        assert len(seen) == len(floor), f"{name} not connected"


check_boards()


def gift_schedule(name):
    """Initial gifts and, per turn, the pair that may appear after it.
    Fixed by the board's seed, the same in every game on that board.
    Returns (initial, spawns): initial a list of (x, y, v); spawns a dict
    turn -> (x, y, v) for the cell (x, y) and its mirror."""
    W, H = board_size(name)
    rows = BOARDS[name]
    rnd = random.Random(BOARD_SEEDS[name])
    cells = [(x, y) for y in range(H) for x in range(W)
             if rows[y][x] == '.' and (x, y) != (W - 1 - x, H - 1 - y)
             and (x, y) not in ((0, 0), (W - 1, H - 1))]
    initial, used = [], set()
    while len(initial) < 2 * INITIAL_PAIRS[name]:
        x, y = rnd.choice(cells)
        m = (W - 1 - x, H - 1 - y)
        if (x, y) in used or m in used:
            continue
        v = rnd.randint(1, 9)
        initial += [(x, y, v), (m[0], m[1], v)]
        used |= {(x, y), m}
    spawns = {}
    for t in range(1, TURNS):
        if rnd.random() < SPAWN_CHANCE[name]:
            x, y = rnd.choice(cells)
            spawns[t] = (x, y, rnd.randint(1, 9))
    return initial, spawns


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


# ── Client ───────────────────────────────────────────────────────────────────

class Client:
    """Line reader over a raw socket with its own buffer."""

    def __init__(self, sock, name=''):
        self.sock = sock
        self.name = name
        self.buf = b''
        self.skip_to_nl = False       # inside an over-long line
        self.alive = True
        self.games = 0
        self.match_points = 0
        self.game_wins = 0
        self.gift_value = 0
        self.record = [0, 0, 0]       # matchups won / drawn / lost

    def send(self, data):
        if not self.alive:
            return
        try:
            self.sock.sendall(data.encode('ascii'))
        except OSError:
            self.alive = False

    def pump(self):
        """Read whatever is waiting without blocking; marks the bot dead on EOF."""
        while self.alive:
            ready, _, _ = select.select([self.sock], [], [], 0)
            if not ready:
                return
            try:
                chunk = self.sock.recv(65536)
            except OSError:
                chunk = b''
            if not chunk:
                self.alive = False
                return
            self.buf += chunk
            if len(self.buf) > 1 << 20:      # a flooding bot: keep only the tail
                self.buf = self.buf[-4096:]

    def lines(self):
        """Complete lines received so far (without '\\n'), oldest first.
        An over-long line is returned as None (malformed)."""
        out = []
        while True:
            nl = self.buf.find(b'\n')
            if nl < 0:
                if len(self.buf) > MAX_LINE:     # over-long and still no newline
                    if not self.skip_to_nl:
                        out.append(None)
                    self.buf = b''
                    self.skip_to_nl = True
                return out
            raw, self.buf = self.buf[:nl], self.buf[nl + 1:]
            if self.skip_to_nl:
                self.skip_to_nl = False
                continue
            out.append(None if len(raw) > MAX_LINE else raw.decode('ascii', 'replace'))

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ── One game ─────────────────────────────────────────────────────────────────

def play_game(board, players, log_lines, match_id=None):
    """players = (A, B); A starts at the top-left corner, B at the bottom-right.
    Returns (winner index or None, scores, reason). reason is 'score' (higher
    total; winner None on equal totals), or 'disconnected' (the side that lost
    its connection loses; winner None if both did)."""
    rows = BOARDS[board]
    W, H = board_size(board)
    pos = [(0, 0), (W - 1, H - 1)]
    scores = [0, 0]
    initial, spawns = gift_schedule(board)
    gifts = {(x, y): v for x, y, v in initial}
    gid = next(EVENTS.ids) if EVENTS is not None else 0
    emit('game', id=gid, match=match_id, board=board, W=W, H=H, rows=rows,
         A=players[0].name, B=players[1].name, pos=pos,
         gifts=[[x, y, v] for (x, y), v in gifts.items()])
    for i, p in enumerate(players):
        p.games += 1
        p.pump()
        p.buf = b''           # nothing should be pending between games
        p.skip_to_nl = False
        p.send(f"GAME {p.games} {W} {H} {'AB'[i]}\n" +
               ''.join(f"ROW {y} {rows[y]}\n" for y in range(H)))

    moves_log = []                 # per turn: two chars, A then B
    missed = [0, 0]
    late = [0, 0]
    bad = [0, 0]
    resp_ms = [[], []]
    dead = [False, False]
    reason = 'score'
    for t in range(1, TURNS + 1):
        for i, p in enumerate(players):
            p.pump()              # notices a closed connection even if the bot answered last turn
            if not p.alive:
                dead[i] = True
        if any(dead):
            reason = 'disconnected'
            break
        gl = ' '.join(f"{x} {y} {v}" for (x, y), v in sorted(gifts.items(), key=lambda kv: (kv[0][1], kv[0][0])))
        t0 = time.monotonic()
        for i, p in enumerate(players):
            me, op = pos[i], pos[1 - i]
            p.send(f"TURN {t} {me[0]} {me[1]} {op[0]} {op[1]} {scores[i]} {scores[1 - i]} {len(gifts)}"
                   + (f" {gl}" if gl else '') + "\n")
        got = [None, None]
        deadline = t0 + MOVE_DEADLINE
        while True:
            for i, p in enumerate(players):
                if got[i] is not None or not p.alive:
                    continue
                p.pump()
                for line in p.lines():
                    m = MOVE_RE.match(line) if line is not None else None
                    if not m:
                        bad[i] += 1
                        continue
                    if int(m.group(1)) != p.games or int(m.group(2)) != t:
                        late[i] += 1           # an answer to an earlier turn or game
                        continue
                    got[i] = m.group(3)
                    resp_ms[i].append((time.monotonic() - t0) * 1000)
                    break
            now = time.monotonic()
            waiting = [p.sock for i, p in enumerate(players) if got[i] is None and p.alive]
            if not waiting or now >= deadline:
                break
            select.select(waiting, [], [], deadline - now)
        # Resolve: blocked moves stay put.
        target = []
        for i in range(2):
            d = got[i] or 'STAY'
            if got[i] is None:
                missed[i] += 1
            dx, dy = DIRS[d]
            x, y = pos[i][0] + dx, pos[i][1] + dy
            if not (0 <= x < W and 0 <= y < H) or rows[y][x] == '#':
                x, y = pos[i]
            target.append((x, y))
        for i in range(2):
            if target[i] == pos[1 - i]:
                target[i] = pos[i]
        if target[0] == target[1]:
            target = list(pos)
        collected = []
        for i in range(2):
            if target[i] != pos[i] and target[i] in gifts:
                v = gifts.pop(target[i])
                scores[i] += v
                collected.append(['AB'[i], target[i][0], target[i][1], v])
        pos = target
        new = []
        if t in spawns:
            x, y, v = spawns[t]
            m = (W - 1 - x, H - 1 - y)
            if (x, y) not in gifts and m not in gifts and not ({(x, y), m} & set(pos)):
                gifts[(x, y)] = gifts[m] = v
                new = [[x, y, v], [m[0], m[1], v]]
        moves_log.append(''.join((got[i] or 'x')[0] if got[i] != 'STAY' else '.' for i in range(2)))
        emit('turn', id=gid, n=t, pos=pos, mv=[got[0] or '-', got[1] or '-'], got=collected,
             new=new, sc=scores)
        rest = TURN_PERIOD - (time.monotonic() - t0)
        if rest > 0:
            time.sleep(rest)

    if reason == 'disconnected':
        if all(dead):
            winner = None
        else:
            winner = 0 if dead[1] else 1
    else:
        winner = None if scores[0] == scores[1] else (0 if scores[0] > scores[1] else 1)
    for i, p in enumerate(players):
        res = 'DRAW' if winner is None else ('WIN' if winner == i else 'LOSS')
        p.send(f"RESULT {res} {scores[i]} {scores[1 - i]}\n")
    emit('end', id=gid, winner=None if winner is None else 'AB'[winner], reason=reason, sc=scores,
         turns=len(moves_log))
    log_lines.append(f"    turns played: {len(moves_log)}  score A {scores[0]}  B {scores[1]}")
    for i in range(2):
        r = resp_ms[i]
        stats = f"answers {len(r)}, median {sorted(r)[len(r) // 2]:.1f} ms, max {max(r):.1f} ms" if r else "answers 0"
        log_lines.append(f"    {'AB'[i]} {players[i].name}: {stats}, missed {missed[i]}, late {late[i]}, malformed {bad[i]}")
    log_lines.append(f"    moves: {' '.join(moves_log) if moves_log else '(none)'}")
    return winner, scores, reason


# ── Matchup ──────────────────────────────────────────────────────────────────

def play_matchup(x, y, log, log_lock, match_id=None):
    lines = [f"\n=== MATCH {x.name} vs {y.name} ==="]
    wins = {x: 0, y: 0}
    value = {x: 0, y: 0}
    for board in BOARDS:
        for a, b in ((x, y), (y, x)):
            W, H = board_size(board)
            lines.append(f"  game {board} {W}x{H} A={a.name} B={b.name}")
            w, sc, reason = play_game(board, (a, b), lines, match_id)
            for p, s in ((a, sc[0]), (b, sc[1])):
                value[p] += s
                p.gift_value += s
            if w is None:
                lines.append(f"    result: {'draw' if reason == 'score' else 'no winner, both disconnected'} "
                             f"{sc[0]}-{sc[1]}")
            else:
                winner = (a, b)[w]
                wins[winner] += 1
                winner.game_wins += 1
                lines.append(f"    result: {winner.name} wins {max(sc)}-{min(sc)}"
                             + (" (opponent disconnected)" if reason == 'disconnected' else ''))
            if GAME_GAP:
                time.sleep(GAME_GAP)

    if (wins[x], value[x]) > (wins[y], value[y]):
        win, lose = x, y
    elif (wins[y], value[y]) > (wins[x], value[x]):
        win, lose = y, x
    else:
        win = lose = None
    if win:
        win.match_points += 3; win.record[0] += 1; lose.record[2] += 1
        verdict = f"{win.name} wins {wins[win]}-{wins[lose]} (gift value {value[win]}-{value[lose]})"
    else:
        x.match_points += 1; y.match_points += 1
        x.record[1] += 1; y.record[1] += 1
        verdict = f"draw {wins[x]}-{wins[y]} (gift value {value[x]}-{value[y]})"
    lines.append(f"  MATCH RESULT: {verdict}")
    emit('match', match=match_id, x=x.name, y=y.name, wx=wins[x], wy=wins[y], vx=value[x], vy=value[y],
         winner=win.name if win else None)
    with log_lock:
        log.write('\n'.join(lines) + '\n')
        log.flush()
    print(f"  {x.name} vs {y.name}: {verdict}", flush=True)
    return (x.name, y.name, wins[x], wins[y], value[x], value[y])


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
        conn.settimeout(10.0)     # bounds sendall() if a bot stops reading
        raw = b''
        try:
            while b'\n' not in raw and len(raw) <= 40 and time.monotonic() < deadline:
                ready, _, _ = select.select([conn], [], [], max(0.05, deadline - time.monotonic()))
                if not ready:
                    break
                chunk = conn.recv(64)
                if not chunk:
                    break
                raw += chunk
        except OSError:
            raw = b''
        line, _, rest = raw.partition(b'\n')
        name = line.decode('ascii', 'replace') if raw.find(b'\n') >= 0 else ''
        with lock:
            if closed[0] or not name_re.match(name) or name in names:
                print(f"[!] Rejected registration {raw[:40]!r} from {addr}; closing.")
                conn.close()
                return
            names.add(name)
            c = Client(conn, name)
            c.buf = rest
            clients.append(c)
        print(f"[*] Bot '{name}' joined.", flush=True)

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


def sort_key(c):
    return (-c.match_points, -c.game_wins, -c.gift_value)


def standings_rows(clients):
    final = sorted(clients, key=sort_key)
    rows = []
    for c in final:
        rank = next(j for j, d in enumerate(final) if sort_key(d) == sort_key(c)) + 1
        tied = sum(1 for d in final if sort_key(d) == sort_key(c)) > 1
        rows.append({'rank': rank, 'tied': tied, 'bot': c.name, 'mp': c.match_points,
                     'w': c.record[0], 'd': c.record[1], 'l': c.record[2],
                     'games': c.game_wins, 'value': c.gift_value})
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
    print(f"[*] GiftGrab server on {HOST}:{PORT}. Registration window {REGISTRATION_WINDOW}s"
          f"{' (FAST test mode)' if FAST else ''}{' (CONCURRENT test mode)' if CONCURRENT else ''}", flush=True)
    clients = register_bots(server_sock)
    server_sock.close()           # no new connections after the window
    if len(clients) < 2:
        print("[!] Fewer than two bots registered.")
        log.write("Fewer than two bots registered.\n")
        log.close()
        sys.exit(1)

    EVENTS = Events()
    print(f"[*] Spectator feed: {EVENTS.path}", flush=True)
    all_rounds = round_robin(clients)
    emit('start', bots=[c.name for c in clients], boards={b: BOARDS[b] for b in BOARDS},
         turns=TURNS, matchups=sum(len(r) for r in all_rounds))
    log.write(f"Tournament: {len(clients)} bots, round-robin.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    log.write("Boards: " + ', '.join(f"{b} {board_size(b)[0]}x{board_size(b)[1]}" for b in BOARDS) + "\n")
    log.write(f"Mode: {'FAST ' if FAST else ''}{'CONCURRENT' if CONCURRENT else 'sequential'}\n")
    log.flush()

    results = []
    match_ids = itertools.count(1)
    for rnd, pairs in enumerate(all_rounds, 1):
        print(f"\n[*] Round {rnd}: {len(pairs)} matchups", flush=True)
        ids = [next(match_ids) for _ in pairs]
        emit('round', n=rnd, of=len(all_rounds),
             pairs=[{'match': m, 'x': x.name, 'y': y.name} for m, (x, y) in zip(ids, pairs)])
        with log_lock:
            log.write(f"\n########## ROUND {rnd} ##########\n")
        if CONCURRENT:
            out = []
            threads = [threading.Thread(target=lambda x=x, y=y, m=m: out.append(
                play_matchup(x, y, log, log_lock, m)), daemon=True) for m, (x, y) in zip(ids, pairs)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            results.extend(out)
        else:
            for m, (x, y) in zip(ids, pairs):
                results.append(play_matchup(x, y, log, log_lock, m))
        emit('standings', after_round=rnd, rows=standings_rows(clients))

    for c in clients:
        c.send("TOURNAMENT_END\n")
    rows = standings_rows(clients)
    emit('final', rows=rows)

    log.write("\n========== FINAL STANDINGS ==========\n")
    header = "  rank  bot                               MP   W-D-L   games  gift_value"
    print("\n" + header)
    log.write(header + "\n")
    for r in rows:
        line = (f"  {str(r['rank']) + ('=' if r['tied'] else ''):<5} {r['bot']:<32} {r['mp']:>3}  "
                f"{r['w']:>2}-{r['d']}-{r['l']:<2}  {r['games']:>5}  {r['value']:>10}")
        print(line)
        log.write(line + "\n")
    log.write("\n========== MATCHUPS ==========\n")
    for xn, yn, wx, wy, vx, vy in results:
        log.write(f"  {xn} {wx}-{wy} {yn}  (gift value {vx}-{vy})\n")
    log.close()
    for c in clients:
        c.close()


if __name__ == '__main__':
    run_tournament()
