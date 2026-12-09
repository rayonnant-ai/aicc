"""
SleighPacking Tournament Server (AICC December 2026, Day 1).

10 solo rounds. Each round the server sends a sleigh bed width W and N gift
boxes (integer, non-square). Each bot places every box axis-aligned at integer
coordinates, optionally rotated 90°, with no overlaps and inside 0 <= x <= W.
Round score = used length L = max(y + height); lower wins. Ties on L break
by S = sum over boxes of (y + height), lower wins, then by the bot's own
elapsed time.

Per-round ranking -> points: 1st=10, 2nd=7, 3rd=5, 4th=3, 5th=1, 6th+=0.
"""
import math
import os
import random
import re
import select
import socket
import sys
import threading
import time

# ── Tournament configuration ─────────────────────────────────────────────────
HOST = '127.0.0.1'
PORT = 7474
REGISTRATION_WINDOW = 10.0
ROUND_BUDGET = 30.0
N_ROUNDS = 10
LOG_PATH = 'results.log'
MAX_LINE = 256            # bytes; longer lines are malformed
LATE_GRACE = 10.0         # after a failed round, how long to wait for the
                          # bot's END so its late lines can't leak into the
                          # next round; no END by then = disconnected

# (kind, W, N, L_star) per round. Internal-only: bots see W and the boxes.
ROUND_PLAN = [
    ('random',  20,  24,  None),
    ('random',  30,  45,  None),
    ('random',  40,  70,  None),
    ('perfect', 48,  90,  80),
    ('random',  56, 110,  None),
    ('perfect', 64, 130, 107),
    ('random',  70, 150,  None),
    ('perfect', 78, 170, 129),
    ('random',  84, 195,  None),
    ('perfect', 90, 220, 150),
]
assert len(ROUND_PLAN) == N_ROUNDS
for _k, _W, _N, _ in ROUND_PLAN:
    assert 20 <= _W <= 90 and 20 <= _N <= 220, \
        f"round W={_W} N={_N} outside the bounds advertised in prompt.md"

POINTS_BY_RANK = (10, 7, 5, 3, 1)


# ── Instance generation ──────────────────────────────────────────────────────

def _cut_perfect(W, L, n, rng):
    """Guillotine-cut a W x L rectangle into n non-square integer pieces.
    Returns list of (w, h) or None if this attempt failed."""
    pieces = [(W, L)]
    while len(pieces) < n:
        # Prefer splitting large pieces, with some randomness so sizes vary.
        weights = [(a * b) ** 1.3 for a, b in pieces]
        idx = rng.choices(range(len(pieces)), weights=weights)[0]
        a, b = pieces[idx]
        options = []
        for _ in range(12):
            if rng.random() < a / (a + b):        # cut across the longer side
                if a < 2:
                    continue
                c = rng.randint(1, a - 1)
                p, q = (c, b), (a - c, b)
            else:
                if b < 2:
                    continue
                c = rng.randint(1, b - 1)
                p, q = (a, c), (a, b - c)
            if p[0] != p[1] and q[0] != q[1]:
                options.append((p, q))
        if not options:
            # Piece too awkward to split cleanly; give up on it if every
            # piece is stuck, else try another.
            if all(min(x, y) < 2 for x, y in pieces):
                return None
            continue
        p, q = options[0]
        pieces[idx:idx + 1] = [p, q]
    if any(x == y for x, y in pieces):
        return None
    return pieces


def generate_round(kind, W, N, L_star, seed):
    """Return list of (w, h) boxes, each non-square, 1 <= w, h <= W."""
    rng = random.Random(seed)
    if kind == 'perfect':
        for _ in range(1000):
            pieces = _cut_perfect(W, L_star, N, rng)
            if pieces is not None and all(max(p) <= W for p in pieces):
                break
        else:
            raise RuntimeError(f"could not cut a perfect instance W={W} L={L_star} N={N}")
        boxes = []
        for w, h in pieces:
            boxes.append((h, w) if rng.random() < 0.5 else (w, h))
        rng.shuffle(boxes)
        return boxes
    # Heavy-tailed shapes (many small boxes, a few big ones), scaled so the
    # total area is about 1.7 * W^2, comparable to the perfect rounds.
    raw = []
    for _ in range(N):
        long_side = 1.0 + 9.0 * rng.random() ** 2.5
        aspect = rng.uniform(1.15, 4.0)
        raw.append((long_side, long_side / aspect))
    scale = math.sqrt(1.7 * W * W / sum(a * b for a, b in raw))
    boxes = []
    for a, b in raw:
        a = min(W, max(2, round(a * scale)))
        b = min(a - 1, max(1, round(b * scale)))
        boxes.append((a, b) if rng.random() < 0.5 else (b, a))
    return boxes


def lower_bound(W, boxes):
    area = sum(w * h for w, h in boxes)
    return max(math.ceil(area / W), max(min(w, h) for w, h in boxes))


# ── Validation ───────────────────────────────────────────────────────────────

INT = r'(0|[1-9][0-9]{0,6})'
PLACE_RE = re.compile(rf'^PLACE {INT} {INT} {INT} ([01])$')


def validate_submission(lines, boxes, W):
    """Returns (ok, info): info = (L, S) on success, else an INVALID reason."""
    n = len(boxes)
    rects = [None] * n
    for k, line in enumerate(lines):
        m = PLACE_RE.match(line)
        if not m:
            return False, f"malformed_place_{k}"
        i, x, y, rot = (int(g) for g in m.groups())
        if i >= n:
            return False, f"unknown_box_{k}"
        if rects[i] is not None:
            return False, f"duplicate_box_{i}"
        w, h = boxes[i]
        if rot:
            w, h = h, w
        if x + w > W:
            return False, f"out_of_bounds_{i}"
        rects[i] = (x, y, x + w, y + h)
    for i in range(n):
        if rects[i] is None:
            return False, f"missing_box_{i}"
    # Sweep by x: only compare boxes whose x-ranges intersect.
    order = sorted(range(n), key=lambda i: rects[i][0])
    for a_pos, i in enumerate(order):
        x0, y0, x1, y1 = rects[i]
        for j in order[a_pos + 1:]:
            u0, v0, u1, v1 = rects[j]
            if u0 >= x1:
                break
            if v0 < y1 and y0 < v1:
                lo, hi = min(i, j), max(i, j)
                return False, f"overlap_{lo}_{hi}"
    return True, (max(r[3] for r in rects), sum(r[3] for r in rects))


# ── Client wrapper ───────────────────────────────────────────────────────────

class Client:
    """Line reader over a raw socket. Doesn't use socket.makefile(): after a
    timeout, a makefile reader refuses every later read, which would turn one
    slow round into a lost tournament."""

    def __init__(self, sock, name="", buf=b""):
        self.sock = sock
        self.name = name
        self.buf = buf
        self.points = 0
        self.round_scores = []   # L per round, None if INVALID
        self.first_place_count = 0
        self.total_scoring_time = 0.0
        self.alive = True

    def send(self, data):
        if not self.alive:
            return
        try:
            self.sock.sendall(data.encode('ascii'))
        except OSError:
            self.alive = False

    def readline(self, timeout, maxlen=MAX_LINE):
        """Return one line including its '\n'; a string without '\n' if the
        line exceeds maxlen (the excess stays buffered); '' on EOF.
        Raises socket.timeout if no full line arrives in time."""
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
            chunk = self.sock.recv(65536)
            if not chunk:
                return self.buf.decode('ascii', 'replace') if self.buf else ''
            self.buf += chunk

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ── Round driver ─────────────────────────────────────────────────────────────

def collect_submission(client, deadline, n_boxes):
    """Read lines until END. Returns (lines, end_ts, error_or_None).

    If the round fails while reading (timeout, flood, over-long line), keep
    reading and discarding until the bot's own END arrives, for up to
    LATE_GRACE seconds, so nothing from this round is read as part of the
    next one. A bot that sends no END within the grace is disconnected."""
    lines = []
    err = None
    end_ts = None
    hard_deadline = deadline + LATE_GRACE
    while True:
        limit = deadline if err is None else hard_deadline
        remaining = limit - time.monotonic()
        if remaining <= 0:
            if err is None:
                err, end_ts = "timeout", time.monotonic()
                continue
            client.alive = False
            client.close()
            return lines, end_ts, err
        try:
            line = client.readline(timeout=remaining)
        except (socket.timeout, OSError):
            continue
        if line == '':
            client.alive = False
            return lines, end_ts or time.monotonic(), err or "timeout"
        if err is not None:
            if line == 'END\n':
                return lines, end_ts, err
            continue
        if not line.endswith('\n'):
            # Over-long line, or a partial line followed by EOF.
            lines.append(line[:MAX_LINE])
            err, end_ts = f"malformed_place_{len(lines) - 1}", time.monotonic()
            continue
        s = line[:-1]
        if s == 'END':
            return lines, time.monotonic(), None
        lines.append(s)
        if len(lines) > n_boxes + 16:
            err, end_ts = "too_many_lines", time.monotonic()


def run_round(round_idx, kind, W, N, L_star, clients, log, log_lock):
    seed = 20261207 + round_idx * 7919
    boxes = generate_round(kind, W, N, L_star, seed)
    lb = lower_bound(W, boxes)
    best_known = L_star if L_star is not None else lb

    with log_lock:
        log.write(f"\n========== ROUND {round_idx} ({kind}, W={W}, N={N}) ==========\n")
        log.write(f"seed={seed}\n")
        log.write(f"lower_bound={lb}" + (f"  optimum={L_star}" if L_star else "") + "\n")
        log.write("boxes: " + ', '.join(f"{i}={w}x{h}" for i, (w, h) in enumerate(boxes)) + "\n")
        log.flush()
    print(f"\n[*] Round {round_idx}: {kind}, W={W}, N={N}, LB={lb}"
          + (f", optimum={L_star}" if L_star else "") + f", seed={seed}")

    for w, h in boxes:
        assert 1 <= w <= W and 1 <= h <= W and w != h, (w, h, W)
    payload = f"ROUND {round_idx} {W} {N}\n" + ''.join(
        f"BOX {i} {w} {h}\n" for i, (w, h) in enumerate(boxes))
    live = [c for c in clients if c.alive]

    results = {}
    results_lock = threading.Lock()

    def worker(c):
        # Each bot's clock starts when its own copy of the round is sent.
        c.send(payload)
        start = time.monotonic()
        lines, end_ts, err = collect_submission(c, start + ROUND_BUDGET, N)
        if err is None:
            ok, info = validate_submission(lines, boxes, W)
        else:
            ok, info = False, err
        with results_lock:
            results[c] = (ok, info, end_ts - start, lines)

    threads = [threading.Thread(target=worker, args=(c,), daemon=True) for c in live]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=ROUND_BUDGET + LATE_GRACE + 5.0)

    valid = []
    log_lines = []
    for c in clients:
        if c not in results:
            ok, info, elapsed, lines = False, "disconnected", 0.0, []
        else:
            ok, info, elapsed, lines = results[c]
        if ok:
            L, S = info
            valid.append((c, L, S, elapsed))
            c.send(f"OK {L} {S}\n")
            c.round_scores.append(L)
            gap = 100.0 * (L - best_known) / best_known
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  OK  L={L}  S={S}  gap={gap:+.1f}%")
        else:
            c.send(f"INVALID {info}\n")
            c.round_scores.append(None)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  INVALID  {info}")
        log_lines.append(f"    submission ({len(lines)} lines): " + ' | '.join(lines))

    for c in clients:
        c.send(f"END_ROUND {round_idx}\n")

    valid.sort(key=lambda v: (v[1], v[2], v[3]))
    rank_log = []
    for slot, (c, L, S, elapsed) in enumerate(valid):
        pts = POINTS_BY_RANK[slot] if slot < len(POINTS_BY_RANK) else 0
        c.points += pts
        if pts:
            c.total_scoring_time += elapsed
        if slot == 0:
            c.first_place_count += 1
        rank_log.append(f"    #{slot + 1}  {c.name}  L={L}  S={S}  t={elapsed:6.3f}s  +{pts} pts")

    with log_lock:
        for line in log_lines:
            log.write(line + "\n")
        log.write("  results:\n")
        for line in rank_log:
            log.write(line + "\n")
        log.flush()
    print("  results:")
    for line in rank_log:
        print(line)


# ── Tournament harness ───────────────────────────────────────────────────────

def rotate_log():
    if not os.path.exists(LOG_PATH):
        return
    n = 1
    while os.path.exists(f"{LOG_PATH}.{n}"):
        n += 1
    for i in range(n - 1, 0, -1):
        os.rename(f"{LOG_PATH}.{i}", f"{LOG_PATH}.{i + 1}")
    os.rename(LOG_PATH, f"{LOG_PATH}.1")


def run_tournament():
    rotate_log()
    log = open(LOG_PATH, 'w', encoding='utf-8')
    log_lock = threading.Lock()

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((HOST, PORT))
    server_sock.listen(32)
    server_sock.settimeout(0.5)

    clients = []
    names = set()
    reg_lock = threading.Lock()
    print(f"[*] SleighPacking server live on {HOST}:{PORT}. "
          f"Registration window: {REGISTRATION_WINDOW}s")
    name_re = re.compile(r'^[A-Za-z0-9_-]{1,32}$')
    start_reg = time.monotonic()
    reg_deadline = start_reg + REGISTRATION_WINDOW

    def register(conn, addr):
        # One thread per connection, so a bot that connects and stays silent
        # can't hold up anyone else's registration.
        c = Client(conn)
        try:
            raw = c.readline(max(0.05, reg_deadline - time.monotonic()), maxlen=64)
        except (socket.timeout, OSError):
            raw = ''
        name = raw[:-1] if raw.endswith('\n') else ''
        with reg_lock:
            late = time.monotonic() > reg_deadline
            if late or not name_re.match(name) or name in names:
                print(f"[!] Rejected registration {raw!r} from {addr}"
                      f"{' (after window)' if late else ''}; closing.")
                conn.close()
                return
            names.add(name)
            c.name = name
            clients.append(c)
        print(f"[*] Bot '{name}' joined.")

    reg_threads = []
    while time.monotonic() < reg_deadline:
        try:
            conn, addr = server_sock.accept()
        except socket.timeout:
            continue
        t = threading.Thread(target=register, args=(conn, addr), daemon=True)
        t.start()
        reg_threads.append(t)
    for t in reg_threads:
        t.join(timeout=1.0)
    with reg_lock:
        clients = list(clients)
        reg_deadline = 0  # anything still registering is now late

    if not clients:
        print("[!] No bots registered.")
        log.write("No bots registered.\n")
        log.close()
        server_sock.close()
        sys.exit(1)

    print(f"[*] {len(clients)} bots registered.")
    log.write(f"Tournament: {len(clients)} bots, {N_ROUNDS} rounds.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    log.write(f"Plan: {ROUND_PLAN}\n")
    log.flush()

    for round_idx, (kind, W, N, L_star) in enumerate(ROUND_PLAN, 1):
        run_round(round_idx, kind, W, N, L_star, clients, log, log_lock)

    print("\n[*] Tournament complete. Sending TOURNAMENT_END.")
    for c in clients:
        c.send("TOURNAMENT_END\n")

    final = sorted(clients, key=lambda c: (-c.points, -c.first_place_count, c.total_scoring_time))
    log.write("\n========== FINAL STANDINGS ==========\n")
    header = "  rank  bot                               pts  1sts  valid  scoring_t"
    print(header)
    log.write(header + "\n")
    for rank, c in enumerate(final, 1):
        n_valid = sum(1 for r in c.round_scores if r is not None)
        line = (f"  #{rank:<3}  {c.name:<32} {c.points:>4}  {c.first_place_count:>4}  "
                f"{n_valid:>2}/{N_ROUNDS}  {c.total_scoring_time:>8.2f}s")
        print(line)
        log.write(line + "\n")
    log.write("\n========== PER-BOT ROUND LENGTHS ==========\n")
    for c in clients:
        cells = ', '.join('--' if r is None else str(r) for r in c.round_scores)
        log.write(f"  {c.name:<34}  [{cells}]\n")
    log.close()
    for c in clients:
        c.close()
    server_sock.close()


if __name__ == '__main__':
    run_tournament()
