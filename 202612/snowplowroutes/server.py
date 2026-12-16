"""
SnowplowRoutes Tournament Server (AICC December 2026, Day 8).

Arc routing: min-max rural postman. 10 solo rounds, one map per round. The map
is a W x H lattice of intersections with some streets missing; every street
has an integer length and some are marked required. P plows start at the
depot. The bot gives each plow a closed route from the depot as a string of
moves (N E S W); an uppercase move plows the street it drives along and costs
2 x length, a lowercase move drives it without plowing and costs 1 x length.
Every required street must be plowed by at least one plow. Score = makespan,
the cost of the most expensive route; lower wins. Ties on makespan break by
the bot's elapsed time.

Per-round ranking -> points: 1st=10, 2nd=7, 3rd=5, 4th=3, 5th=1, 6th+=0.
"""
import heapq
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
MAX_LINE = 100_000        # bytes, excluding '\n'; longer lines are malformed
SEND_TIMEOUT = 5.0        # a bot that stops reading is cut off after this
SEED_BASE = 20261216

# Bounds advertised in prompt.md. Every round must fit inside them.
W_MIN, W_MAX = 6, 30
H_MIN, H_MAX = 4, 18
P_MIN, P_MAX = 2, 8
LEN_MIN, LEN_MAX = 10, 99
KEEP_EXTRA = 0.80          # chance a street outside the random spanning tree exists

# (W, H, P, required share) per round. Bots see each round's map only when it
# starts; the required share (chance each street is required) is not disclosed.
# Rounds 3 and 7 have few required streets (deadheading and clustering matter
# more); round 4 has many plows for its size (balancing matters more).
ROUND_PLAN = [
    (12, 7, 3, 0.60),
    (14, 8, 3, 0.60),
    (16, 9, 4, 0.30),
    (16, 10, 8, 0.60),
    (18, 11, 4, 0.60),
    (20, 12, 5, 0.60),
    (22, 13, 5, 0.35),
    (24, 14, 6, 0.60),
    (27, 16, 7, 0.60),
    (30, 18, 8, 0.60),
]
assert len(ROUND_PLAN) == N_ROUNDS
for _W, _H, _P, _Q in ROUND_PLAN:
    assert W_MIN <= _W <= W_MAX and H_MIN <= _H <= H_MAX and P_MIN <= _P <= P_MAX \
        and 0 < _Q <= 1, f"round {_W}x{_H} P={_P} outside the bounds advertised in prompt.md"

POINTS_BY_RANK = (10, 7, 5, 3, 1)
DRAIN_CAP = 1 << 20      # bytes discarded between rounds before a bot is cut off
MOVES = {'N': (0, 1), 'E': (1, 0), 'S': (0, -1), 'W': (-1, 0)}


# ── Map generation ───────────────────────────────────────────────────────────

def round_seed(round_idx):
    return SEED_BASE + round_idx * 7919


def generate_map(W, H, P, req_share, seed):
    """Returns (depot, streets). streets: list of (x1, y1, x2, y2, length,
    required) with (x2, y2) the east or north neighbour of (x1, y1), sorted.
    The street graph is connected over all W x H intersections: a random
    spanning tree plus each other lattice street with chance KEEP_EXTRA."""
    rng = random.Random(seed)
    lattice = [((x, y), (x + 1, y)) for y in range(H) for x in range(W - 1)] + \
              [((x, y), (x, y + 1)) for y in range(H - 1) for x in range(W)]
    rng.shuffle(lattice)
    parent = {(x, y): (x, y) for x in range(W) for y in range(H)}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    kept = []
    for a, b in lattice:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
            kept.append((a, b))
        elif rng.random() < KEEP_EXTRA:
            kept.append((a, b))
    kept.sort(key=lambda e: (e[0][1], e[0][0], e[1][1], e[1][0]))
    while True:
        streets = [(a[0], a[1], b[0], b[1], rng.randint(LEN_MIN, LEN_MAX),
                    1 if rng.random() < req_share else 0) for a, b in kept]
        if sum(s[5] for s in streets) >= P:
            break
    depot = (rng.randrange(W), rng.randrange(H))
    return depot, streets


def build_index(streets):
    """(node, node) -> street index, both directions."""
    idx = {}
    for i, (x1, y1, x2, y2, _, _) in enumerate(streets):
        idx[((x1, y1), (x2, y2))] = i
        idx[((x2, y2), (x1, y1))] = i
    return idx


def shortest_from(src, streets):
    adj = {}
    for x1, y1, x2, y2, ln, _ in streets:
        adj.setdefault((x1, y1), []).append(((x2, y2), ln))
        adj.setdefault((x2, y2), []).append(((x1, y1), ln))
    dist = {src: 0}
    pq = [(0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, ln in adj.get(u, ()):
            nd = d + ln
            if nd < dist.get(v, 1 << 60):
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return dist


def lower_bound(depot, streets, P):
    """max(the cheapest closed route through the farthest required street,
    total plowing cost split evenly over P plows). Every makespan is at least
    this; the log records it so the article can show gaps."""
    dist = shortest_from(depot, streets)
    far = 0
    plow_total = 0
    for x1, y1, x2, y2, ln, req in streets:
        if req:
            plow_total += 2 * ln
            far = max(far, dist[(x1, y1)] + dist[(x2, y2)] + 2 * ln)
    return max(far, -(-plow_total // P))


def check_routes(depot, streets, index, routes):
    """routes[k] = move string ('' for an idle plow). Returns
    (makespan, costs, None) if valid, else (None, costs_so_far, (reason, detail))."""
    plowed = set()
    costs = []
    for k, route in enumerate(routes):
        x, y = depot
        cost = 0
        for i, ch in enumerate(route):
            dx, dy = MOVES[ch.upper()]
            nxt = (x + dx, y + dy)
            s = index.get(((x, y), nxt))
            if s is None:
                return None, costs, ('no_street',
                                     f"plow {k} move {i + 1} '{ch}' from ({x},{y})")
            ln = streets[s][4]
            if ch.isupper():
                cost += 2 * ln
                plowed.add(s)
            else:
                cost += ln
            x, y = nxt
        if (x, y) != depot:
            return None, costs, ('not_closed', f"plow {k} ends at ({x},{y})")
        costs.append(cost)
    missing = [i for i, s in enumerate(streets) if s[5] and i not in plowed]
    if missing:
        x1, y1, x2, y2 = streets[missing[0]][:4]
        return None, costs, ('unplowed',
                             f"{len(missing)} required streets unplowed, first "
                             f"({x1},{y1})-({x2},{y2})")
    return max(costs), costs, None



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

    def poll_now(self):
        """Move whatever has already arrived on the socket into buf, without
        waiting (bounded by MAX_LINE so a flood can't stall the round)."""
        while self.alive and len(self.buf) <= MAX_LINE:
            try:
                ready, _, _ = select.select([self.sock], [], [], 0)
                if not ready:
                    return
                chunk = self.sock.recv(65536)
            except OSError:
                return
            if not chunk:
                return
            self.buf += chunk

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass



# ── Round driver ─────────────────────────────────────────────────────────────

LINE_RE = re.compile(r'^ROUTE (0|[1-9][0-9]{0,5}) (0|[1-9][0-9]{0,5}) ([NESWnesw]+|\.)\Z')
MAX_STALE = 2 * P_MAX     # late lines from an earlier round discarded per round


def round_text(round_idx, W, H, P, depot, streets):
    out = [f"ROUND {round_idx} {W} {H} {P} {depot[0]} {depot[1]} {len(streets)}\n"]
    for x1, y1, x2, y2, ln, req in streets:
        out.append(f"STREET {x1} {y1} {x2} {y2} {ln} {req}\n")
    return ''.join(out)


def play_round(client, round_idx, text, P, depot, streets, index):
    """Send the map, read P ROUTE lines, validate.

    Returns (ok, makespan_or_reason, elapsed, routes, costs, detail). routes
    is the list of move strings read so far (for the log)."""
    start = time.monotonic()
    deadline = start + ROUND_BUDGET
    client.send(text)
    routes = []
    if not client.alive:
        # The map could not be delivered (the bot stopped reading): no score.
        client.close()
        return False, 'disconnected', time.monotonic() - start, routes, [], \
            f"send of the map timed out after {SEND_TIMEOUT:.0f} s"

    stale = 0

    def fail(reason, detail=None, elapsed=None):
        client.send(f"INVALID {reason}\n")
        if stale:
            detail = (detail + '; ' if detail else '') + f"discarded {stale} late lines"
        return False, reason, (time.monotonic() - start) if elapsed is None else elapsed, \
            routes, [], detail

    k = 0
    while k < P:
        remaining = deadline - time.monotonic()
        if remaining <= 0 and b'\n' not in client.buf:
            # A line may have reached the socket just before the deadline
            # while this thread waited for the GIL: take what is there.
            client.poll_now()
            if b'\n' not in client.buf:
                return fail("timeout", elapsed=ROUND_BUDGET)
        try:
            # Lines already buffered when the deadline passes still count.
            line = client.readline(timeout=max(remaining, 0.0))
        except socket.timeout:
            return fail("timeout", elapsed=ROUND_BUDGET)
        except OSError:
            client.alive = False
            return False, 'disconnected', time.monotonic() - start, routes, [], None
        if line == '':
            client.alive = False
            return False, 'disconnected', time.monotonic() - start, routes, [], None
        if not line.endswith('\n'):
            if client.eof:
                client.alive = False
                return False, 'disconnected', time.monotonic() - start, routes, [], \
                    f"partial line {line[:80]!r}"
            return fail("malformed_line", f"line for plow {k} longer than {MAX_LINE} bytes")
        body = line[:-1]
        m = LINE_RE.match(body)
        if not m:
            return fail("malformed_line", f"line for plow {k}: {body[:120]!r}")
        r, plow, moves = int(m.group(1)), int(m.group(2)), m.group(3)
        if 1 <= r < round_idx and k == 0:
            # A late answer to an earlier round: discard it (prompt §5).
            stale += 1
            if stale > MAX_STALE:
                return fail("malformed_line", f"more than {MAX_STALE} late lines from an earlier round")
            continue
        if r != round_idx:
            return fail("malformed_line", f"line for plow {k} names round {r}")
        if plow != k:
            return fail("wrong_plow", f"expected plow {k}, got plow {plow}")
        routes.append('' if moves == '.' else moves)
        k += 1
    elapsed = time.monotonic() - start
    makespan, costs, err = check_routes(depot, streets, index, routes)
    if err:
        reason, detail = err
        client.send(f"INVALID {reason}\n")
        if stale:
            detail += f"; discarded {stale} late lines"
        return False, reason, elapsed, routes, costs, detail
    client.send(f"OK {makespan}\n")
    note = f"discarded {stale} late lines from an earlier round" if stale else None
    return True, makespan, elapsed, routes, costs, note


def run_round(round_idx, W, H, P, Q, clients, log, log_lock):
    seed = round_seed(round_idx)
    depot, streets = generate_map(W, H, P, Q, seed)
    index = build_index(streets)
    lb = lower_bound(depot, streets, P)
    text = round_text(round_idx, W, H, P, depot, streets)
    n_req = sum(s[5] for s in streets)

    with log_lock:
        log.write(f"\n========== ROUND {round_idx} (W={W}, H={H}, P={P}, required_share={Q}) ==========\n")
        log.write(f"seed={seed} depot={depot[0]},{depot[1]} streets={len(streets)} "
                  f"required={n_req} lower_bound={lb}\n")
        log.write(text)
        log.flush()
    print(f"\n[*] Round {round_idx}: {W}x{H}, {P} plows, {len(streets)} streets "
          f"({n_req} required), lower bound {lb}")

    live = [c for c in clients if c.alive]
    for c in live:
        nbytes = c.drain()
        if nbytes:
            with log_lock:
                log.write(f"  {c.name}: discarded {nbytes} bytes sent between rounds\n")
    # drain() cuts off a bot that floods between rounds: don't start a worker
    # on its closed socket.
    live = [c for c in live if c.alive]

    results = {}
    results_lock = threading.Lock()

    def worker(c):
        try:
            res = play_round(c, round_idx, text, P, depot, streets, index)
        except Exception as e:
            # A server bug must not pass silently or knock the bot out: log it,
            # score the round as invalid and keep the bot in the tournament.
            print(f"[!] server error playing {c.name} in round {round_idx}: {e!r}",
                  file=sys.stderr)
            c.send("INVALID server_error\n")
            res = (False, 'server_error', 0.0, [], [], repr(e)[:200])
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
            ok, info, elapsed, routes, costs, detail = False, 'disconnected', 0.0, [], [], None
            if c.alive:
                # Its worker is still blocked past the budget: retire the bot so
                # two workers never read one socket.
                c.alive = False
                c.close()
        else:
            ok, info, elapsed, routes, costs, detail = res
        if ok:
            valid.append((c, info, elapsed))
            c.round_scores.append(info)
            gap = 100.0 * (info - lb) / lb
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  OK  makespan={info}  "
                             f"gap_to_lb={gap:.2f}%  costs={costs}"
                             + (f"  ({detail})" if detail else ""))
        else:
            c.round_scores.append(None)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  INVALID  {info}"
                             + (f"  ({detail})" if detail else ""))
        for k, route in enumerate(routes):
            log_lines.append(f"    ROUTE {round_idx} {k} {route or '.'}")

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
    print(f"[*] SnowplowRoutes server live on {HOST}:{PORT}. "
          f"Registration window: {REGISTRATION_WINDOW}s")
    name_re = re.compile(r'^[A-Za-z0-9_-]{1,32}$')
    start_reg = time.monotonic()
    reg_deadline = start_reg + REGISTRATION_WINDOW

    def register(conn, addr):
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
              f"one map per round, {ROUND_BUDGET:.0f} s per round.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    log.write(f"Plan: {ROUND_PLAN}\n")
    log.flush()

    for round_idx, (W, H, P, Q) in enumerate(ROUND_PLAN, 1):
        run_round(round_idx, W, H, P, Q, clients, log, log_lock)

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
