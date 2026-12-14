"""
SnowflakeDigits Tournament Server (AICC December 2026, Day 6).

Single-digit representation. 10 solo rounds. Each round names a digit d (1-9)
and 20 target integers. For each target the bot returns an arithmetic
expression whose value is exactly the target, written with no digit other than
d: literals are runs of d (d, dd, ddd, ...), operators + - * / ^ and
parentheses. A target's cost is the number of digit characters in its
expression; a wrong or invalid expression, or a target left unanswered, costs
a penalty of 3 x the target's number of digits, and a correct expression is
charged at most that penalty. Round score = total cost over
the 20 targets; lower wins. Ties break by the bot's elapsed time.

Expressions are parsed by an iterative shunting-yard parser and evaluated with
exact Fraction arithmetic under hard caps; nothing a bot sends is ever eval'd.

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
from fractions import Fraction

# ── Tournament configuration ─────────────────────────────────────────────────
HOST = '127.0.0.1'
PORT = 7474
REGISTRATION_WINDOW = 10.0
ROUND_BUDGET = 30.0
N_ROUNDS = 10
N_TARGETS = 20
LOG_PATH = 'results.log'
MAX_LINE = 512            # bytes, excluding '\n'; longer lines are malformed
MAX_EXPR = 500            # characters in one expression
VALUE_CAP = 10 ** 60      # |numerator| and denominator of every intermediate value
EXP_CAP = 64              # exponents must be integers in [-EXP_CAP, EXP_CAP]
PENALTY_PER_DIGIT = 3     # wrong/invalid/unanswered target costs this x its digit count
SEND_TIMEOUT = 5.0        # a bot that stops reading is cut off after this
SEED_BASE = 20261214

# Bounds advertised in prompt.md. Every round must fit inside them.
D_MIN, D_MAX = 1, 9
LEN_MIN, LEN_MAX = 6, 12   # digits per target

# Digit per round. Bots see d only when the round starts.
ROUND_DIGITS = [7, 4, 9, 2, 6, 1, 8, 3, 5, 7]
# Digit counts of the 20 targets in every round (shuffled per round).
TARGET_LENGTHS = [6, 6, 7, 7, 8, 8, 8, 9, 9, 9, 10, 10, 10, 11, 11, 11, 12, 12, 12, 12]
assert len(ROUND_DIGITS) == N_ROUNDS and len(TARGET_LENGTHS) == N_TARGETS
assert all(D_MIN <= d <= D_MAX for d in ROUND_DIGITS)
assert all(LEN_MIN <= n <= LEN_MAX for n in TARGET_LENGTHS)

POINTS_BY_RANK = (10, 7, 5, 3, 1)
DRAIN_CAP = 1 << 20      # bytes discarded between rounds before a bot is cut off


# ── Target generation ────────────────────────────────────────────────────────

def round_seed(round_idx):
    return SEED_BASE + round_idx * 7919


def generate_targets(round_idx):
    """20 distinct targets with the digit counts in TARGET_LENGTHS, uniform
    within each digit count, in shuffled order. A target written with d
    alone (d, dd, ddd, ...) is redrawn."""
    rng = random.Random(round_seed(round_idx))
    d = ROUND_DIGITS[round_idx - 1]
    lengths = TARGET_LENGTHS[:]
    rng.shuffle(lengths)
    targets = []
    for n in lengths:
        while True:
            t = rng.randrange(10 ** (n - 1), 10 ** n)
            if t not in targets and set(str(t)) != {str(d)}:
                break
        targets.append(t)
    return d, targets


def penalty(target):
    return PENALTY_PER_DIGIT * len(str(target))


# ── Expression evaluation ────────────────────────────────────────────────────

class ExprError(Exception):
    def __init__(self, reason, detail=''):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


_PREC = {'+': 1, '-': 1, '*': 2, '/': 2, '^': 3}
_ALLOWED = set('0123456789()+-*/^')


def _check(v):
    if abs(v.numerator) > VALUE_CAP or v.denominator > VALUE_CAP:
        raise ExprError('too_large', 'an intermediate value exceeds 10^60')
    return v


def _power(a, b):
    if b.denominator != 1 or abs(b) > EXP_CAP:
        raise ExprError('bad_exponent', f'exponent {b} is not an integer in [-{EXP_CAP}, {EXP_CAP}]')
    e = int(b)
    if a == 0:
        if e < 0:
            raise ExprError('division_by_zero', '0 raised to a negative power')
        return Fraction(1) if e == 0 else Fraction(0)
    # Refuse before computing anything huge: n >= 2^(bits-1), so n^|e| >= 2^((bits-1)|e|).
    for part in (abs(a.numerator), a.denominator):
        if (part.bit_length() - 1) * abs(e) > 200:   # 2^200 > 10^60
            raise ExprError('too_large', 'a power exceeds 10^60')
    return _check(a ** e)


def evaluate(expr, d):
    """Return (value, cost) for an expression in digit d, or raise ExprError.
    cost = number of digit characters. Grammar: binary + - * / ^ with the
    usual precedence (^ highest, right-associative), parentheses, literals
    made only of the digit d. No unary operators, no spaces."""
    if len(expr) > MAX_EXPR:
        raise ExprError('too_long', f'{len(expr)} characters')
    for ch in expr:
        if ch not in _ALLOWED:
            raise ExprError('bad_char', f'character {ch!r}')
    dc = str(d)
    # Tokenise.
    tokens = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch.isdigit():
            j = i
            while j < n and expr[j].isdigit():
                j += 1
            lit = expr[i:j]
            if set(lit) != {dc}:
                raise ExprError('wrong_digit', f'literal {lit[:20]!r} uses a digit other than {d}')
            tokens.append(('num', lit))
            i = j
        else:
            tokens.append(('op', ch))
            i += 1
    if not tokens:
        raise ExprError('syntax', 'empty expression')
    # Shunting-yard to RPN, checking operand/operator alternation as we go.
    out = []
    stack = []
    expect_operand = True
    for kind, tok in tokens:
        if kind == 'num':
            if not expect_operand:
                raise ExprError('syntax', 'two operands in a row')
            out.append(('num', tok))
            expect_operand = False
        elif tok == '(':
            if not expect_operand:
                raise ExprError('syntax', "'(' after an operand")
            stack.append(tok)
        elif tok == ')':
            if expect_operand:
                raise ExprError('syntax', "')' where an operand was expected")
            while stack and stack[-1] != '(':
                out.append(('op', stack.pop()))
            if not stack:
                raise ExprError('syntax', "unmatched ')'")
            stack.pop()
        else:
            if expect_operand:
                raise ExprError('syntax', f"operator {tok!r} where an operand was expected")
            p = _PREC[tok]
            while stack and stack[-1] != '(':
                top = stack[-1]
                tp = _PREC[top]
                if tp > p or (tp == p and tok != '^'):
                    out.append(('op', stack.pop()))
                else:
                    break
            stack.append(tok)
            expect_operand = True
    if expect_operand:
        raise ExprError('syntax', 'expression ends with an operator')
    while stack:
        tok = stack.pop()
        if tok == '(':
            raise ExprError('syntax', "unmatched '('")
        out.append(('op', tok))
    # Evaluate.
    vals = []
    cost = 0
    for kind, tok in out:
        if kind == 'num':
            cost += len(tok)
            if len(tok) > 61:
                raise ExprError('too_large', 'a literal exceeds 10^60')
            vals.append(_check(Fraction(int(tok))))
            continue
        b = vals.pop()
        a = vals.pop()
        if tok == '+':
            v = _check(a + b)
        elif tok == '-':
            v = _check(a - b)
        elif tok == '*':
            v = _check(a * b)
        elif tok == '/':
            if b == 0:
                raise ExprError('division_by_zero', 'division by zero')
            v = _check(a / b)
        else:
            v = _power(a, b)
        vals.append(v)
    assert len(vals) == 1
    return vals[0], cost


def score_expression(expr, d, target):
    """Return (cost, reason, detail). reason is None for a correct expression;
    otherwise cost is the penalty."""
    try:
        value, cost = evaluate(expr, d)
    except ExprError as e:
        return penalty(target), e.reason, e.detail
    if value != target:
        shown = str(value) if len(str(value)) <= 40 else str(value)[:40] + '...'
        return penalty(target), 'wrong_value', f'value {shown}'
    # A correct expression never costs more than the penalty (prompt §1).
    return min(cost, penalty(target)), None, None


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
        self.round_scores = []   # total per round, None if the round scored nothing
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

LINE_RE = re.compile(r'^EXPR (0|[1-9][0-9]*) (0|[1-9][0-9]*) ([\x21-\x7e]+)\Z')
MAX_STALE = N_TARGETS     # late lines from an earlier round discarded per round


def play_round(client, round_idx, d, targets):
    """Send the round, read up to N_TARGETS EXPR lines, score them.

    Returns (status, total_or_reason, elapsed, entries, detail) where status
    is 'ok' (scored; total given), or 'invalid' (round scores nothing).
    entries is a list of (expr, cost, reason, detail) per answered target."""
    n = len(targets)
    out = [f"ROUND {round_idx} {d} {n}\n"]
    for i, t in enumerate(targets):
        out.append(f"TARGET {i} {t}\n")
    start = time.monotonic()
    deadline = start + ROUND_BUDGET
    client.send(''.join(out))
    entries = []
    stale = 0

    def fail(reason, detail=None):
        client.send(f"INVALID {reason}\n")
        if stale:
            detail = (detail + '; ' if detail else '') + f"discarded {stale} late lines"
        return 'invalid', reason, time.monotonic() - start, entries, detail

    i = 0
    timed_out = False
    while i < n:
        remaining = deadline - time.monotonic()
        if remaining <= 0 and b'\n' not in client.buf:
            timed_out = True
            break
        try:
            # Lines already buffered when the deadline passes still count.
            line = client.readline(timeout=max(remaining, 0.0))
        except socket.timeout:
            timed_out = True
            break
        except OSError:
            client.alive = False
            return 'invalid', 'disconnected', time.monotonic() - start, entries, None
        if line == '':
            client.alive = False
            return 'invalid', 'disconnected', time.monotonic() - start, entries, None
        if not line.endswith('\n'):
            if client.eof:
                client.alive = False
                return 'invalid', 'disconnected', time.monotonic() - start, entries, \
                    f"partial line {line[:80]!r}"
            return fail("malformed_line", f"line for target {i} longer than {MAX_LINE} bytes")
        body = line[:-1]
        m = LINE_RE.match(body)
        if not m:
            return fail("malformed_line", f"line for target {i}: {body[:120]!r}")
        r, idx, expr = int(m.group(1)), int(m.group(2)), m.group(3)
        if r < round_idx and i == 0:
            # A late answer to an earlier round: discard it (prompt §5).
            stale += 1
            if stale > MAX_STALE:
                return fail("malformed_line", f"more than {MAX_STALE} late lines from an earlier round")
            continue
        if r != round_idx:
            return fail("malformed_line", f"line for target {i} names round {r}")
        if idx != i:
            return fail("wrong_index", f"expected target {i}, got target {idx}")
        cost, reason, detail = score_expression(expr, d, targets[i])
        entries.append((expr, cost, reason, detail))
        i += 1
    elapsed = ROUND_BUDGET if timed_out else time.monotonic() - start
    if not any(reason is None for _, _, reason, _ in entries):
        # Nothing correct: the round scores nothing, whatever the cause.
        if timed_out and not entries:
            client.send("INVALID timeout\n")
            return 'invalid', 'timeout', elapsed, entries, \
                f"discarded {stale} late lines" if stale else None
        return fail("no_correct_expression",
                    f"{len(entries)} answered, none correct" + (", then timeout" if timed_out else ""))
    total = sum(cost for _, cost, _, _ in entries)
    total += sum(penalty(t) for t in targets[len(entries):])
    client.send(f"OK {total}\n")
    notes = []
    if timed_out:
        notes.append(f"timeout after {len(entries)} of {n} targets")
    if stale:
        notes.append(f"discarded {stale} late lines from an earlier round")
    return 'ok', total, elapsed, entries, '; '.join(notes) or None


def run_round(round_idx, clients, log, log_lock):
    d, targets = generate_targets(round_idx)
    pen_total = sum(penalty(t) for t in targets)

    with log_lock:
        log.write(f"\n========== ROUND {round_idx} (d={d}) ==========\n")
        log.write(f"seed={round_seed(round_idx)} all_penalty_total={pen_total}\n")
        for i, t in enumerate(targets):
            log.write(f"TARGET {i} {t}\n")
        log.flush()
    print(f"\n[*] Round {round_idx}: digit {d}, {len(targets)} targets")

    live = [c for c in clients if c.alive]
    for c in live:
        nbytes = c.drain()
        if nbytes:
            with log_lock:
                log.write(f"  {c.name}: discarded {nbytes} bytes sent between rounds\n")

    results = {}
    results_lock = threading.Lock()

    def worker(c):
        res = play_round(c, round_idx, d, targets)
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
            status, info, elapsed, entries, detail = 'invalid', 'disconnected', 0.0, [], None
            if c.alive:
                # Its worker is still blocked past the budget: retire the bot so
                # two workers never read one socket.
                c.alive = False
                c.close()
        else:
            status, info, elapsed, entries, detail = res
        if status == 'ok':
            valid.append((c, info, elapsed))
            c.round_scores.append(info)
            n_ok = sum(1 for e in entries if e[2] is None)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  OK  total={info}  "
                             f"correct={n_ok}/{len(targets)}" + (f"  ({detail})" if detail else ""))
        else:
            c.round_scores.append(None)
            log_lines.append(f"  {c.name:<34} t={elapsed:6.3f}s  INVALID  {info}"
                             + (f"  ({detail})" if detail else ""))
        for i, (expr, cost, reason, rdetail) in enumerate(entries):
            tag = f"cost={cost}" if reason is None else f"PENALTY={cost} {reason}" + \
                (f" ({rdetail})" if rdetail else '')
            log_lines.append(f"    EXPR {round_idx} {i} {expr}    [{tag}]")

    for c in clients:
        c.send(f"END_ROUND {round_idx}\n")

    valid.sort(key=lambda v: (v[1], v[2]))
    rank_log = []
    for slot, (c, total, elapsed) in enumerate(valid):
        pts = POINTS_BY_RANK[slot] if slot < len(POINTS_BY_RANK) else 0
        c.points += pts
        if pts:
            c.total_scoring_time += elapsed
        if slot == 0:
            c.first_place_count += 1
        rank_log.append(f"    #{slot + 1}  {c.name}  total={total}  "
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
    print(f"[*] SnowflakeDigits server live on {HOST}:{PORT}. "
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
              f"{N_TARGETS} targets per round, {ROUND_BUDGET:.0f} s per round.\n")
    log.write(f"Bots: {', '.join(c.name for c in clients)}\n")
    log.write(f"Digits: {ROUND_DIGITS}\n")
    log.flush()

    for round_idx in range(1, N_ROUNDS + 1):
        run_round(round_idx, clients, log, log_lock)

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
    log.write("\n========== PER-BOT ROUND TOTALS ==========\n")
    for c in clients:
        cells = ', '.join('--' if r is None else str(r) for r in c.round_scores)
        log.write(f"  {c.name:<34}  [{cells}]\n")
    log.close()
    for c in clients:
        c.close()
    server_sock.close()


if __name__ == '__main__':
    run_tournament()
