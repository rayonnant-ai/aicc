"""
ElfWorkshop Tournament Server (AICC December 2026, Day 5).

Job-shop scheduling. 10 solo rounds, one instance per round. Each of J toys
(jobs) visits every one of M stations (machines) once, in its own fixed order,
for a fixed duration per step. A station works on one toy at a time and a step
can't be interrupted. The bot answers with a start time for every step. Score
= makespan (the time the last step finishes); lower wins. Ties on makespan
break by the bot's elapsed time.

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
LOG_PATH = 'results.log'
MAX_LINE = 512            # bytes, excluding '\n'; longer lines are malformed
MAX_START = 10_000_000    # start times above this are malformed
SEND_TIMEOUT = 5.0        # a bot that stops reading is cut off after this
SEED_BASE = 20261211

# Bounds advertised in prompt.md. Every round must fit inside them.
J_MIN, J_MAX = 20, 50
M_MIN, M_MAX = 12, 25
P_MIN, P_MAX = 1, 99

# (J, M) per round. Bots see J and M only.
ROUND_PLAN = [
    (20, 12),
    (20, 15),
    (25, 15),
    (25, 20),
    (30, 18),
    (30, 20),
    (35, 22),
    (40, 20),
    (40, 25),
    (50, 25),
]
assert len(ROUND_PLAN) == N_ROUNDS
for _J, _M in ROUND_PLAN:
    assert J_MIN <= _J <= J_MAX and M_MIN <= _M <= M_MAX and _J != _M, \
        f"round {_J}x{_M} outside the bounds advertised in prompt.md"

POINTS_BY_RANK = (10, 7, 5, 3, 1)
INT = r'(0|[1-9][0-9]*)'
DRAIN_CAP = 1 << 20      # bytes discarded between rounds before a bot is cut off


# ── Instance generation ──────────────────────────────────────────────────────

def round_seed(round_idx):
    return SEED_BASE + round_idx * 7919


def generate_instance(J, M, seed):
    """Taillard-style: each job visits every machine once in a random order,
    durations uniform in [P_MIN, P_MAX]. Returns a list of jobs, each a list
    of (machine, duration) in processing order."""
    rng = random.Random(seed)
    return [[(m, rng.randint(P_MIN, P_MAX)) for m in rng.sample(range(M), M)]
            for _ in range(J)]


def lower_bound(jobs, M):
    """max(longest job, busiest machine). Every schedule's makespan is at
    least this; the log records it so the article can show gaps."""
    job_len = max(sum(p for _, p in job) for job in jobs)
    load = [0] * M
    for job in jobs:
        for m, p in job:
            load[m] += p
    return max(job_len, max(load))


def check_schedule(jobs, M, starts):
    """starts[j][k] = start of job j's k-th step. Returns (makespan, None) if
    feasible, else (None, (reason, detail))."""
    for j, job in enumerate(jobs):
        t = 0
        for k, (m, p) in enumerate(job):
            s = starts[j][k]
            if s < t:
                return None, ('precedence',
                              f"job {j} step {k} starts at {s}, before its previous step ends at {t}")
            t = s + p
    per_machine = [[] for _ in range(M)]
    for j, job in enumerate(jobs):
        for k, (m, p) in enumerate(job):
            per_machine[m].append((starts[j][k], starts[j][k] + p, j, k))
    for m, ivs in enumerate(per_machine):
        ivs.sort()
        for a, b in zip(ivs, ivs[1:]):
            if b[0] < a[1]:
                return None, ('overlap',
                              f"station {m}: job {a[2]} step {a[3]} [{a[0]},{a[1]}) "
                              f"overlaps job {b[2]} step {b[3]} [{b[0]},{b[1]})")
    makespan = max(starts[j][-1] + jobs[j][-1][1] for j in range(len(jobs)))
    return makespan, None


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
        self.round_scores = []   # makespan per round, None if INVALID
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
        """Discard anything the bot sent outside a round (e.g. lines after an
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

def play_round(client, round_idx, jobs, M):
    """Send the instance, read J START lines, validate.

    Returns (ok, makespan_or_reason, elapsed, starts, detail). starts is the
    list of start-time rows read so far (for the log)."""
    J = len(jobs)
    out = [f"ROUND {round_idx} {J} {M}\n"]
    for j, job in enumerate(jobs):
        out.append(f"JOB {j} " + ' '.join(f"{m} {p}" for m, p in job) + "\n")
    start = time.monotonic()
    deadline = start + ROUND_BUDGET
    client.send(''.join(out))
    line_re = re.compile(r'^START [0-9 ]*$')
    num_re = re.compile(INT + '$')
    starts = []
    stale = 0

    def fail(reason, detail=None):
        client.send(f"INVALID {reason}\n")
        return False, reason, time.monotonic() - start, starts, detail

    j = 0
    while j < J:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return fail("timeout")
        try:
            line = client.readline(timeout=remaining)
        except socket.timeout:
            return fail("timeout")
        except OSError:
            client.alive = False
            return False, "disconnected", time.monotonic() - start, starts, None
        if line == '':
            client.alive = False
            return False, "disconnected", time.monotonic() - start, starts, None
        if not line.endswith('\n'):
            if client.eof:
                # A partial line handed back at EOF: the bot hung up mid-line.
                client.alive = False
                return False, "disconnected", time.monotonic() - start, starts, \
                    f"partial line {line[:80]!r}"
            return fail("malformed_line", f"line for job {j} longer than {MAX_LINE} bytes")
        body = line[:-1]
        fields = body.split(' ')[1:]
        if not line_re.match(body) or len(fields) < 2 or not all(num_re.match(x) for x in fields):
            return fail("malformed_line", f"line for job {j}: {body[:120]!r}")
        nums = [int(x) for x in fields]
        if nums[0] < round_idx and j == 0:
            # A late answer to an earlier round: discard it (prompt §5).
            stale += 1
            continue
        if nums[0] != round_idx:
            return fail("malformed_line", f"line for job {j} names round {nums[0]}")
        if len(nums) != M + 2:
            return fail("malformed_line", f"line for job {j} has {len(nums) - 2} start times, not {M}")
        row = nums[2:]
        if any(s > MAX_START for s in row):
            return fail("malformed_line", f"job {j}: start time above {MAX_START}")
        if nums[1] != j:
            return fail("wrong_job", f"expected job {j}, got job {nums[1]}")
        starts.append(row)
        j += 1
    elapsed = time.monotonic() - start
    makespan, err = check_schedule(jobs, M, starts)
    if err:
        reason, detail = err
        client.send(f"INVALID {reason}\n")
        return False, reason, elapsed, starts, detail
    client.send(f"OK {makespan}\n")
    note = f"discarded {stale} late lines from an earlier round" if stale else None
    return True, makespan, elapsed, starts, note


def run_round(round_idx, J, M, clients, log, log_lock):
    seed = round_seed(round_idx)
    jobs = generate_instance(J, M, seed)
    lb = lower_bound(jobs, M)

    with log_lock:
        log.write(f"\n========== ROUND {round_idx} (J={J}, M={M}) ==========\n")
        log.write(f"seed={seed} lower_bound={lb}\n")
        for j, job in enumerate(jobs):
            log.write(f"JOB {j} " + ' '.join(f"{m} {p}" for m, p in job) + "\n")
        log.flush()
    print(f"\n[*] Round {round_idx}: {J} jobs x {M} stations, lower bound {lb}")

    live = [c for c in clients if c.alive]
    for c in live:
        n = c.drain()
        if n:
            with log_lock:
                log.write(f"  {c.name}: discarded {n} bytes sent between rounds\n")

    results = {}
    results_lock = threading.Lock()

    def worker(c):
        res = play_round(c, round_idx, jobs, M)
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
            ok, info, elapsed, starts, detail = False, "disconnected", 0.0, [], None
            if c.alive:
                # Its worker is still blocked past the budget: retire the bot so
                # two workers never read one socket.
                c.alive = False
                c.close()
        else:
            ok, info, elapsed, starts, detail = res
        if ok:
            valid.append((c, info, elapsed))
            c.round_scores.append(info)
            gap = 100.0 * (info - lb) / lb
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  OK  makespan={info}  "
                             f"gap_to_lb={gap:.2f}%" + (f"  ({detail})" if detail else ""))
        else:
            c.round_scores.append(None)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  INVALID  {info}"
                             + (f"  ({detail})" if detail else ""))
        for j, row in enumerate(starts):
            log_lines.append(f"    START {round_idx} {j} " + ' '.join(map(str, row)))

    for c in clients:
        c.send(f"END_ROUND {round_idx}\n")

    valid.sort(key=lambda v: (v[1], v[2]))
    rank_log = []
    for slot, (c, makespan, elapsed) in enumerate(valid):
        pts = POINTS_BY_RANK[slot] if slot < len(POINTS_BY_RANK) else 0
        c.points += pts
        if pts:
            c.total_scoring_time += elapsed
        if slot == 0:
            c.first_place_count += 1
        rank_log.append(f"    #{slot + 1}  {c.name}  makespan={makespan}  "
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
    print(f"[*] ElfWorkshop server live on {HOST}:{PORT}. "
          f"Registration window: {REGISTRATION_WINDOW}s")
    name_re = re.compile(r'^[A-Za-z0-9_-]{1,32}$')
    start_reg = time.monotonic()
    reg_deadline = start_reg + REGISTRATION_WINDOW

    def register(conn, addr):
        # One thread per connection, so a bot that connects and stays silent
        # can't hold up anyone else's registration.
        conn.settimeout(SEND_TIMEOUT)   # reads go through select(); this bounds sendall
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
              f"one instance per round, {ROUND_BUDGET:.0f} s per round.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    log.write(f"Plan: {ROUND_PLAN}\n")
    log.flush()

    for round_idx, (J, M) in enumerate(ROUND_PLAN, 1):
        run_round(round_idx, J, M, clients, log, log_lock)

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
    log.write("\n========== PER-BOT ROUND MAKESPANS ==========\n")
    for c in clients:
        cells = ', '.join('--' if r is None else str(r) for r in c.round_scores)
        log.write(f"  {c.name:<34}  [{cells}]\n")
    log.close()
    for c in clients:
        c.close()
    server_sock.close()


if __name__ == '__main__':
    run_tournament()
