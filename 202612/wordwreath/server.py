"""
WordWreath Tournament Server (AICC December 2026, Day 3).

10 solo rounds. Each round the server sends an overlap k (2 or 3) and N distinct
lowercase words. Each bot returns a wreath: words from the list, in order, where
the last k letters of each word are the first k letters of the next, and the
last word links back to the first. No word may be used twice and no joint (the
shared k-letter string) may occur twice. Round score = total length of the
words in the wreath; higher wins. Ties on score break by the bot's elapsed time.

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
ROUND_BUDGET = 20.0
N_ROUNDS = 10
LOG_PATH = 'results.log'
WORDS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'words.txt')
MAX_LINE = 64             # bytes; longer lines are malformed
LATE_GRACE = 10.0         # after a failed round, how long to wait for the
                          # bot's END so its late lines can't leak into the
                          # next round; no END by then = disconnected
MIN_LEN, MAX_LEN = 3, 20
SEED_BASE = 20261209

# (k, N) per round. Bots see k, N and the words.
ROUND_PLAN = [
    (2,  3000),
    (2,  5000),
    (3, 10000),
    (2,  8000),
    (3, 14000),
    (2, 12000),
    (3, 18000),
    (2, 18000),
    (3, 24000),
    (3, 30000),
]
assert len(ROUND_PLAN) == N_ROUNDS
for _k, _N in ROUND_PLAN:
    assert 2 <= _k <= 3 and 3000 <= _N <= 30000, \
        f"round k={_k} N={_N} outside the bounds advertised in prompt.md"

POINTS_BY_RANK = (10, 7, 5, 3, 1)


# ── Instance generation ──────────────────────────────────────────────────────

_DICT = None


def dictionary():
    global _DICT
    if _DICT is None:
        with open(WORDS_PATH, encoding='ascii') as f:
            words = [w.strip() for w in f]
        _DICT = sorted({w for w in words if re.fullmatch(r'[a-z]+', w)})
    return _DICT


def generate_round(k, N, seed):
    """N distinct words, MIN_LEN..MAX_LEN letters and at least k+1 letters,
    in random order."""
    lo = max(MIN_LEN, k + 1)
    pool = [w for w in dictionary() if lo <= len(w) <= MAX_LEN]
    rng = random.Random(seed)
    words = rng.sample(pool, N)
    return words


def best_edges(words, k):
    """Longest word for each (prefix, suffix) joint pair."""
    best = {}
    for w in words:
        key = (w[:k], w[-k:])
        if key not in best or len(w) > len(best[key]):
            best[key] = w
    return best


def cyclic_nodes(best):
    """Joints that lie on some cycle: nodes of strongly connected components
    with a cycle (size > 1, or a self-loop). Iterative Tarjan."""
    adj = {}
    for (u, v) in best:
        adj.setdefault(u, []).append(v)
        adj.setdefault(v, [])
    index, low, on, stack, comp_of = {}, {}, set(), [], {}
    counter = 0
    comps = []
    for root in adj:
        if root in index:
            continue
        work = [(root, iter(adj[root]))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on.add(root)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(adj[w])))
                    advanced = True
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                comps.append(comp)
    good = set()
    for comp in comps:
        if len(comp) > 1 or (comp[0], comp[0]) in best:
            for v in comp:
                comp_of[v] = id(comp)
            good.update(comp)
    return good, comp_of


def upper_bound(words, k):
    """Cycle-cover relaxation: in a wreath every joint has one word leaving
    and one arriving, both inside the same cyclic component. So the score is
    at most min(sum of best out-word, sum of best in-word) over those joints."""
    best = best_edges(words, k)
    good, comp_of = cyclic_nodes(best)
    out_best, in_best = {}, {}
    for (u, v), w in best.items():
        if u in good and v in good and comp_of[u] == comp_of[v]:
            out_best[u] = max(out_best.get(u, 0), len(w))
            in_best[v] = max(in_best.get(v, 0), len(w))
    return min(sum(out_best.values()), sum(in_best.values())), len(good)


# ── Validation ───────────────────────────────────────────────────────────────

WORD_RE = re.compile(r'^[a-z]{1,32}$')


def validate_submission(lines, word_set, k):
    """Returns (ok, info): info = (score, m) on success, else an INVALID reason."""
    if not lines:
        return False, "empty_wreath"
    used = set()
    joints = set()
    for i, w in enumerate(lines):
        if not WORD_RE.match(w):
            return False, f"malformed_line_{i}"
        if w not in word_set:
            return False, f"unknown_word_{i}"
        if w in used:
            return False, f"duplicate_word_{i}"
        used.add(w)
        if i > 0 and lines[i - 1][-k:] != w[:k]:
            return False, f"broken_link_{i}"
    if lines[-1][-k:] != lines[0][:k]:
        return False, "not_closed"
    for i, w in enumerate(lines):
        j = w[-k:]
        if j in joints:
            return False, f"duplicate_joint_{i}"
        joints.add(j)
    return True, (sum(len(w) for w in lines), len(lines))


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
        self.round_scores = []   # score per round, None if INVALID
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
                # EOF: hand back any partial line once, then '' from now on.
                data, self.buf = self.buf, b''
                return data.decode('ascii', 'replace')
            self.buf += chunk

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ── Round driver ─────────────────────────────────────────────────────────────

def collect_submission(client, deadline, max_lines):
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
            return lines, end_ts or time.monotonic(), err or "disconnected"
        if err is not None:
            if line == 'END\n':
                return lines, end_ts, err
            continue
        if not line.endswith('\n'):
            # Over-long line, or a partial line followed by EOF.
            lines.append(line[:MAX_LINE])
            err, end_ts = f"malformed_line_{len(lines) - 1}", time.monotonic()
            continue
        s = line[:-1]
        if s == 'END':
            return lines, time.monotonic(), None
        lines.append(s)
        if len(lines) > max_lines:
            err, end_ts = "too_many_lines", time.monotonic()


def run_round(round_idx, k, N, clients, log, log_lock):
    seed = SEED_BASE + round_idx * 7919
    words = generate_round(k, N, seed)
    word_set = set(words)
    ub, n_cyclic = upper_bound(words, k)
    assert n_cyclic > 0, f"round {round_idx} has no wreath"
    max_lines = 26 ** k   # a wreath has at most one word per joint

    with log_lock:
        log.write(f"\n========== ROUND {round_idx} (k={k}, N={N}) ==========\n")
        log.write(f"seed={seed}\n")
        log.write(f"upper_bound={ub}  cyclic_joints={n_cyclic}\n")
        log.write("words: " + ' '.join(words) + "\n")
        log.flush()
    print(f"\n[*] Round {round_idx}: k={k}, N={N}, UB={ub}, "
          f"cyclic joints={n_cyclic}, seed={seed}")

    payload = f"ROUND {round_idx} {k} {N}\n" + ''.join(w + '\n' for w in words)
    live = [c for c in clients if c.alive]

    results = {}
    results_lock = threading.Lock()

    def worker(c):
        # Each bot's clock starts when its own copy of the round is sent.
        c.send(payload)
        start = time.monotonic()
        lines, end_ts, err = collect_submission(c, start + ROUND_BUDGET, max_lines)
        if err is None:
            ok, info = validate_submission(lines, word_set, k)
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
            score, m = info
            valid.append((c, score, m, elapsed))
            c.send(f"OK {score} {m}\n")
            c.round_scores.append(score)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  OK  score={score}  words={m}"
                             f"  of_ub={100.0 * score / ub:.1f}%")
        else:
            c.send(f"INVALID {info}\n")
            c.round_scores.append(None)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  INVALID  {info}")
        log_lines.append(f"    submission ({len(lines)} lines): " + ' '.join(lines))

    for c in clients:
        c.send(f"END_ROUND {round_idx}\n")

    valid.sort(key=lambda v: (-v[1], v[3]))
    rank_log = []
    for slot, (c, score, m, elapsed) in enumerate(valid):
        pts = POINTS_BY_RANK[slot] if slot < len(POINTS_BY_RANK) else 0
        c.points += pts
        if pts:
            c.total_scoring_time += elapsed
        if slot == 0:
            c.first_place_count += 1
        rank_log.append(f"    #{slot + 1}  {c.name}  score={score}  words={m}  "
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
    dictionary()   # load before the registration window opens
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
    print(f"[*] WordWreath server live on {HOST}:{PORT}. "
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

    for round_idx, (k, N) in enumerate(ROUND_PLAN, 1):
        run_round(round_idx, k, N, clients, log, log_lock)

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
    log.write("\n========== PER-BOT ROUND SCORES ==========\n")
    for c in clients:
        cells = ', '.join('--' if r is None else str(r) for r in c.round_scores)
        log.write(f"  {c.name:<34}  [{cells}]\n")
    log.close()
    for c in clients:
        c.close()
    server_sock.close()


if __name__ == '__main__':
    run_tournament()
