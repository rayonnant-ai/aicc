"""
HotAndCold Tournament Server (AICC December 2026, Day 4).

10 solo rounds. Each round is F fields of the same W x H size with K hidden
gifts each. The bot probes cells; the server answers with the Manhattan
distance to the nearest gift not yet found in the current field, or FOUND when
the probe lands on a gift (the gift is removed). Round score = total probes
over the F fields; fewer wins. Ties on probes break by the bot's elapsed time.

Per-round ranking -> points: 1st=10, 2nd=7, 3rd=5, 4th=3, 5th=1, 6th+=0.
"""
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
FIELDS_PER_ROUND = 5
PROBE_CAP = 400           # probes per field; the 400th probe must finish it
LOG_PATH = 'results.log'
MAX_LINE = 64             # bytes; longer lines are malformed
SEED_BASE = 20261210

# (W, H, K) per round. Bots see W, H, K and F.
ROUND_PLAN = [
    (40, 25, 2),
    (60, 35, 3),
    (80, 50, 4),
    (100, 60, 5),
    (120, 70, 6),
    (140, 85, 7),
    (160, 95, 8),
    (180, 105, 9),
    (200, 120, 10),
    (220, 130, 12),
]
assert len(ROUND_PLAN) == N_ROUNDS
for _W, _H, _K in ROUND_PLAN:
    assert 40 <= _W <= 220 and 25 <= _H <= 130 and 2 <= _K <= 12, \
        f"round {_W}x{_H} K={_K} outside the bounds advertised in prompt.md"

POINTS_BY_RANK = (10, 7, 5, 3, 1)
PROBE_RE = re.compile(r'^PROBE (0|[1-9][0-9]*) (0|[1-9][0-9]*)$')   # MAX_LINE bounds the size
DRAIN_CAP = 1 << 20      # bytes discarded between rounds before a bot is cut off


# ── Instance generation ──────────────────────────────────────────────────────

def field_seed(round_idx, field_idx):
    return SEED_BASE + round_idx * 7919 + field_idx * 104729


def generate_field(W, H, K, seed):
    """K distinct gift cells, uniform at random."""
    rng = random.Random(seed)
    cells = rng.sample(range(W * H), K)
    return [(c % W, c // W) for c in cells]


class FieldState:
    def __init__(self, W, H, gifts):
        self.W, self.H = W, H
        self.left = set(gifts)

    def probe(self, x, y):
        """Return 0 if (x, y) is a hidden gift (and remove it), else the
        Manhattan distance to the nearest hidden gift."""
        if (x, y) in self.left:
            self.left.discard((x, y))
            return 0
        return min(abs(x - gx) + abs(y - gy) for gx, gy in self.left)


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
        self.round_scores = []   # probes per round, None if INVALID
        self.first_place_count = 0
        self.total_scoring_time = 0.0
        self.alive = True
        self.eof = False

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
                # EOF: hand back any partial line once, then '' from now on.
                self.eof = True
                data, self.buf = self.buf, b''
                return data.decode('ascii', 'replace')
            self.buf += chunk

    def drain(self):
        """Discard anything the bot sent outside a round (e.g. probes after an
        INVALID), so it can't be read as part of the next round. Returns the
        number of bytes discarded."""
        n = len(self.buf)
        self.buf = b''
        if not self.alive:
            return n
        while True:
            try:
                ready, _, _ = select.select([self.sock], [], [], 0)
                if not ready:
                    return n
                chunk = self.sock.recv(65536)
            except OSError:
                self.alive = False
                return n
            if not chunk:
                self.alive = False
                return n
            n += len(chunk)
            if n > DRAIN_CAP:
                # A bot flooding between rounds would hold up the next round.
                self.alive = False
                self.close()
                return n

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ── Round driver ─────────────────────────────────────────────────────────────

def play_round(client, round_idx, W, H, K, fields):
    """Run one bot through every field of the round.

    Returns (ok, total_probes_or_reason, elapsed, transcript) where transcript
    is a list per field of (x, y, reply) tuples, or a raw line for a failure."""
    client.send(f"ROUND {round_idx} {W} {H} {K} {len(fields)}\n")
    start = time.monotonic()
    deadline = start + ROUND_BUDGET
    total = 0
    transcript = []

    def fail(reason):
        client.send(f"INVALID {reason}\n")
        return False, reason, time.monotonic() - start, transcript

    for f_idx, gifts in enumerate(fields, 1):
        state = FieldState(W, H, gifts)
        moves = []
        transcript.append(moves)
        client.send(f"FIELD {f_idx}\n")
        used = 0
        while state.left:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return fail("timeout")
            try:
                line = client.readline(timeout=remaining)
            except socket.timeout:
                return fail("timeout")
            except OSError:
                client.alive = False
                return False, "disconnected", time.monotonic() - start, transcript
            if line == '':
                client.alive = False
                return False, "disconnected", time.monotonic() - start, transcript
            if not line.endswith('\n'):
                moves.append(line[:MAX_LINE])
                if client.eof:
                    # A partial line handed back at EOF: the bot hung up mid-line.
                    client.alive = False
                    return False, "disconnected", time.monotonic() - start, transcript
                return fail("malformed_line")
            m = PROBE_RE.match(line[:-1])
            if not m:
                moves.append(line[:-1])
                return fail("malformed_line")
            x, y = int(m.group(1)), int(m.group(2))
            if x >= W or y >= H:
                moves.append((x, y, 'OOB'))
                return fail("out_of_bounds")
            used += 1
            total += 1
            d = state.probe(x, y)
            moves.append((x, y, d))
            if d > 0 and used >= PROBE_CAP:
                return fail("probe_cap")
            if d == 0:
                if not state.left:
                    break
                if used >= PROBE_CAP:
                    return fail("probe_cap")
                client.send(f"FOUND {len(state.left)}\n")
            else:
                client.send(f"DIST {d}\n")
        # Field finished: the last gift was found on this probe.
        if f_idx < len(fields):
            client.send("FOUND 0\n")
    elapsed = time.monotonic() - start
    client.send("FOUND 0\n")
    client.send(f"OK {total}\n")
    return True, total, elapsed, transcript


def format_transcript(transcript):
    out = []
    for f_idx, moves in enumerate(transcript, 1):
        parts = []
        for mv in moves:
            if isinstance(mv, tuple):
                parts.append(f"{mv[0]},{mv[1]}:{mv[2]}")
            else:
                parts.append(f"RAW[{mv!r}]")
        out.append(f"    field {f_idx} ({sum(isinstance(m, tuple) and m[2] != 'OOB' for m in moves)} probes): "
                   + ' '.join(parts))
    return out


def run_round(round_idx, W, H, K, clients, log, log_lock):
    fields = [generate_field(W, H, K, field_seed(round_idx, f))
              for f in range(1, FIELDS_PER_ROUND + 1)]

    with log_lock:
        log.write(f"\n========== ROUND {round_idx} (W={W}, H={H}, K={K}, "
                  f"F={FIELDS_PER_ROUND}) ==========\n")
        for f_idx, gifts in enumerate(fields, 1):
            log.write(f"field {f_idx} seed={field_seed(round_idx, f_idx)} gifts="
                      + ' '.join(f"{x},{y}" for x, y in gifts) + "\n")
        log.flush()
    print(f"\n[*] Round {round_idx}: {W}x{H}, K={K}, {FIELDS_PER_ROUND} fields")

    live = [c for c in clients if c.alive]
    for c in live:
        n = c.drain()
        if n:
            with log_lock:
                log.write(f"  {c.name}: discarded {n} bytes sent between rounds\n")

    results = {}
    results_lock = threading.Lock()

    def worker(c):
        res = play_round(c, round_idx, W, H, K, fields)
        with results_lock:
            results[c] = res

    threads = [threading.Thread(target=worker, args=(c,), daemon=True) for c in live]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=ROUND_BUDGET + 5.0)

    valid = []
    log_lines = []
    for c in clients:
        with results_lock:
            res = results.get(c)
        if res is None:
            # Dead before the round, or a worker still stuck past the budget.
            ok, info, elapsed, transcript = False, "disconnected", 0.0, []
        else:
            ok, info, elapsed, transcript = res
        if ok:
            valid.append((c, info, elapsed))
            c.round_scores.append(info)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  OK  probes={info}")
        else:
            c.round_scores.append(None)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  INVALID  {info}")
        log_lines.extend(format_transcript(transcript))

    for c in clients:
        c.send(f"END_ROUND {round_idx}\n")

    valid.sort(key=lambda v: (v[1], v[2]))
    rank_log = []
    for slot, (c, probes, elapsed) in enumerate(valid):
        pts = POINTS_BY_RANK[slot] if slot < len(POINTS_BY_RANK) else 0
        c.points += pts
        if pts:
            c.total_scoring_time += elapsed
        if slot == 0:
            c.first_place_count += 1
        rank_log.append(f"    #{slot + 1}  {c.name}  probes={probes}  "
                        f"t={elapsed:6.3f}s  +{pts} pts")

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
    print(f"[*] HotAndCold server live on {HOST}:{PORT}. "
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
    log.write(f"Tournament: {len(clients)} bots, {N_ROUNDS} rounds, "
              f"{FIELDS_PER_ROUND} fields per round, cap {PROBE_CAP} probes per field.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    log.write(f"Plan: {ROUND_PLAN}\n")
    log.flush()

    for round_idx, (W, H, K) in enumerate(ROUND_PLAN, 1):
        run_round(round_idx, W, H, K, clients, log, log_lock)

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
    log.write("\n========== PER-BOT ROUND PROBES ==========\n")
    for c in clients:
        cells = ', '.join('--' if r is None else str(r) for r in c.round_scores)
        log.write(f"  {c.name:<34}  [{cells}]\n")
    log.close()
    for c in clients:
        c.close()
    server_sock.close()


if __name__ == '__main__':
    run_tournament()
