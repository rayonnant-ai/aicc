"""
SnowCipher Tournament Server (AICC December 2026, Day 9).

Codebreaking: 10 solo rounds, one ciphertext per round. Each round's
plaintext is a passage of public-domain English prose (passages.txt, hidden
from bots), lowercased; the server enciphers it with a random letter
substitution (a permutation of the 26 letters, seeded per round) and sends it
in uppercase. Rounds 1-5 keep the single spaces between words; rounds 6-10
have no spaces. The bot answers with a key: the plaintext letter it guesses
for each ciphertext letter A..Z. Score = the number of ciphertext letters the
key decodes correctly. Higher wins; ties break by the bot's elapsed time.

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
ROUND_BUDGET = 15.0
N_ROUNDS = 10
LOG_PATH = 'results.log'
PASSAGES_PATH = 'passages.txt'
MAX_LINE = 1000           # bytes, excluding '\n'; longer lines are malformed
SEND_TIMEOUT = 5.0        # a bot that stops reading is cut off after this
# The key seed base is secret until the race is over (a bot can't rebuild the
# keys from a guessable seed). It lives in seed_base.secret outside the arena;
# results.log records each round's seed after that round has been played.
SEED_FILE = 'seed_base.secret'

# Bounds advertised in prompt.md. Every round must fit inside them.
L_MIN, L_MAX = 100, 1000  # letters in a ciphertext

POINTS_BY_RANK = (10, 7, 5, 3, 1)
DRAIN_CAP = 1 << 20      # bytes discarded between rounds before a bot is cut off
MAX_STALE = 16           # late KEY lines from an earlier round discarded per round


# ── Rounds ───────────────────────────────────────────────────────────────────

def load_passages(path=PASSAGES_PATH):
    """Returns [(mode, plaintext)] for rounds 1..10, checked against the bounds."""
    rounds = []
    with open(path) as f:
        for n, line in enumerate(f, 1):
            r, mode, nletters, _book, text = line.rstrip('\n').split('\t')
            assert int(r) == n, f"passages.txt line {n} is round {r}"
            assert mode in ('SPACED', 'UNSPACED'), mode
            assert re.fullmatch(r'[a-z]+( [a-z]+)*', text), f"round {n}: bad characters"
            letters = text.replace(' ', '')
            assert len(letters) == int(nletters), f"round {n}: letter count"
            assert L_MIN <= len(letters) <= L_MAX, f"round {n}: outside advertised bounds"
            rounds.append((mode, text if mode == 'SPACED' else letters))
    assert len(rounds) == N_ROUNDS, f"{len(rounds)} passages, expected {N_ROUNDS}"
    return rounds


def seed_base():
    with open(SEED_FILE) as f:
        v = int(f.read().strip())
    assert v > 10 ** 15, "seed_base.secret must hold a large random integer"
    return v


def round_seed(round_idx):
    return seed_base() + round_idx * 7919


def make_key(seed):
    """enc[p] = ciphertext letter for plaintext letter p (a random permutation)."""
    rng = random.Random(seed)
    perm = list('ABCDEFGHIJKLMNOPQRSTUVWXYZ')
    rng.shuffle(perm)
    return {chr(97 + i): perm[i] for i in range(26)}


def encipher(plain, enc):
    return ''.join(' ' if ch == ' ' else enc[ch] for ch in plain)


def score_key(cipher, plain, key):
    """key: 26 lowercase letters, key[i] = guess for ciphertext letter A+i.
    Returns the number of ciphertext letters decoded correctly."""
    return sum(1 for c, p in zip(cipher, plain) if c != ' ' and key[ord(c) - 65] == p)


def true_key(enc):
    dec = {v: k for k, v in enc.items()}
    return ''.join(dec[chr(65 + i)] for i in range(26))


class Client:
    """Line reader over a raw socket. Doesn't use socket.makefile(): after a
    timeout, a makefile reader refuses every later read, which would turn one
    slow round into a lost tournament."""

    def __init__(self, sock, name="", buf=b""):
        self.sock = sock
        self.name = name
        self.buf = buf
        self.points = 0
        self.round_scores = []   # correct letters per round, None if INVALID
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

LINE_RE = re.compile(r'^KEY (0|[1-9][0-9]{0,5}) ([a-z]{26})\Z')


def round_text(round_idx, mode, cipher):
    nletters = len(cipher.replace(' ', ''))
    return f"ROUND {round_idx} {mode} {nletters}\nCIPHER {cipher}\n"


def play_round(client, round_idx, text, cipher, plain):
    """Send the ciphertext, read one KEY line, score it.

    Returns (ok, correct_or_reason, elapsed, key, detail)."""
    start = time.monotonic()
    deadline = start + ROUND_BUDGET
    client.send(text)
    if not client.alive:
        client.close()
        return False, 'disconnected', time.monotonic() - start, None, \
            f"send of the ciphertext timed out after {SEND_TIMEOUT:.0f} s"

    stale = 0

    def fail(reason, detail=None, elapsed=None):
        client.send(f"INVALID {reason}\n")
        if stale and 'late lines' not in (detail or ''):
            detail = (detail + '; ' if detail else '') + f"discarded {stale} late lines"
        return False, reason, (time.monotonic() - start) if elapsed is None else elapsed, \
            None, detail

    while True:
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
            return False, 'disconnected', time.monotonic() - start, None, None
        if line == '':
            client.alive = False
            return False, 'disconnected', time.monotonic() - start, None, None
        if not line.endswith('\n'):
            if client.eof:
                client.alive = False
                return False, 'disconnected', time.monotonic() - start, None, \
                    f"partial line {line[:80]!r}"
            return fail("malformed_line", f"line longer than {MAX_LINE} bytes")
        body = line[:-1]
        m = LINE_RE.match(body)
        if not m:
            return fail("malformed_line", f"{body[:120]!r}")
        r, key = int(m.group(1)), m.group(2)
        if 1 <= r < round_idx:
            # A late answer to an earlier round: discard it (prompt §5).
            stale += 1
            if stale > MAX_STALE:
                return fail("malformed_line", f"more than {MAX_STALE} late lines from an earlier round")
            continue
        if r != round_idx:
            return fail("malformed_line", f"line names round {r}")
        break
    elapsed = time.monotonic() - start
    correct = score_key(cipher, plain, key)
    nletters = len(cipher.replace(' ', ''))
    client.send(f"OK {correct} {nletters}\n")
    note = f"discarded {stale} late lines from an earlier round" if stale else None
    return True, correct, elapsed, key, note


def run_round(round_idx, mode, plain, clients, log, log_lock):
    seed = round_seed(round_idx)
    enc = make_key(seed)
    cipher = encipher(plain, enc)
    tkey = true_key(enc)
    nletters = len(plain.replace(' ', ''))
    text = round_text(round_idx, mode, cipher)
    assert score_key(cipher, plain, tkey) == nletters

    # Nothing about the round goes to disk until every bot has finished it:
    # results.log must not hold the plaintext while a round is being played.
    print(f"\n[*] Round {round_idx}: {mode}, {nletters} letters")

    live = [c for c in clients if c.alive]
    drained = []
    for c in live:
        nbytes = c.drain()
        if nbytes:
            drained.append(f"  {c.name}: discarded {nbytes} bytes sent between rounds")
    # drain() cuts off a bot that floods between rounds: don't start a worker
    # on its closed socket.
    live = [c for c in live if c.alive]

    results = {}
    results_lock = threading.Lock()

    def worker(c):
        try:
            res = play_round(c, round_idx, text, cipher, plain)
        except Exception as e:
            # A server bug must not pass silently or knock the bot out: log it,
            # score the round as invalid and keep the bot in the tournament.
            print(f"[!] server error playing {c.name} in round {round_idx}: {e!r}",
                  file=sys.stderr)
            c.send("INVALID server_error\n")
            res = (False, 'server_error', 0.0, None, repr(e)[:200])
        with results_lock:
            results[c] = res

    threads = [threading.Thread(target=worker, args=(c,), daemon=True) for c in live]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=ROUND_BUDGET + 5.0)

    valid = []
    log_lines = [f"\n========== ROUND {round_idx} ({mode}, {nletters} letters) ==========",
                 f"seed={seed}", f"plain  {plain}", f"truekey {tkey}", text.rstrip('\n')] + drained
    for c in clients:
        with results_lock:
            res = results.get(c)
        if res is None:
            ok, info, elapsed, key, detail = False, 'disconnected', 0.0, None, None
            if c.alive:
                # Its worker is still blocked past the budget: retire the bot so
                # two workers never read one socket.
                c.alive = False
                c.close()
        else:
            ok, info, elapsed, key, detail = res
            # The line can be handled a few ms after the deadline by a thread
            # waiting for the GIL; it arrived in time, so cap its clock.
            elapsed = min(elapsed, ROUND_BUDGET)
        if ok:
            valid.append((c, info, elapsed))
            c.round_scores.append(info)
            wrong = sum(1 for i in range(26) if key[i] != tkey[i]
                        and chr(65 + i) in cipher)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  OK  correct={info}/{nletters} "
                             f"({100.0 * info / nletters:.1f}%)  key={key}  "
                             f"wrong_cipher_letters={wrong}"
                             + (f"  ({detail})" if detail else ""))
            log_lines.append(f"    decoded {''.join(' ' if ch == ' ' else key[ord(ch) - 65] for ch in cipher)}")
        else:
            c.round_scores.append(None)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  INVALID  {info}"
                             + (f"  ({detail})" if detail else ""))

    for c in clients:
        c.send(f"END_ROUND {round_idx}\n")

    valid.sort(key=lambda v: (-v[1], v[2]))
    rank_log = []
    for slot, (c, correct, elapsed) in enumerate(valid):
        pts = POINTS_BY_RANK[slot] if slot < len(POINTS_BY_RANK) else 0
        c.points += pts
        if pts:
            c.total_scoring_time += elapsed
        if slot == 0:
            c.first_place_count += 1
        rank_log.append(f"    #{slot + 1}  {c.name}  correct={correct}/{nletters}  "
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
    rounds = load_passages()   # fail before opening the port if passages.txt is bad
    seed_base()                # ... or if seed_base.secret is missing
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
    print(f"[*] SnowCipher server live on {HOST}:{PORT}. "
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
              f"one ciphertext per round, {ROUND_BUDGET:.0f} s per round.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    log.flush()

    for round_idx, (mode, plain) in enumerate(rounds, 1):
        run_round(round_idx, mode, plain, clients, log, log_lock)

    log.write("\nPlan: " + ', '.join(f"{m} {len(p.replace(' ', ''))}" for m, p in rounds) + "\n")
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
    log.write("\n========== PER-BOT ROUND CORRECT LETTERS ==========\n")
    for c in clients:
        cells = ', '.join('--' if r is None else str(r) for r in c.round_scores)
        log.write(f"  {c.name:<34}  [{cells}]\n")
    log.close()
    for c in clients:
        c.close()
    server_sock.close()


if __name__ == '__main__':
    run_tournament()
