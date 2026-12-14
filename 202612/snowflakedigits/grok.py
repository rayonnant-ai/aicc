# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Grok 4 (xAI)
import bisect
import math
import os
import socket
import sys
import threading
import time
from fractions import Fraction

HOST = "localhost"
PORT = 7474
MAX_NUM = 10**60
VAL_LIMIT = 10**6
MAX_POWER = 10**18

RAW = {
    1: ["1-1", "1", "1+1", "1+1+1", "1+1+1+1", "1+1+1+1+1", "1+1+1+1+1+1",
        "1+1+1+1+1+1+1", "1+1+1+1+1+1+1+1", "1+1+1+1+1+1+1+1+1", "11-1"],
    2: ["2-2", "2/2", "2", "2+2/2", "2+2", "2+2+2/2", "2*2+2", "2*2+2+2/2",
        "2*2*2", "2*2*2+2/2", "(22-2)/2"],
    3: ["3-3", "3/3", "(3+3)/3", "3", "3+3/3", "3+3-3/3", "3*3-3", "3*3-3+3/3",
        "3*3-3/3", "3*3", "(33-3)/3"],
    4: ["4-4", "4/4", "(4+4)/4", "(4+4+4)/4", "4", "4+4/4", "4+(4+4)/4",
        "4+4-4/4", "4+4", "4+4+4/4", "(44-4)/4"],
    5: ["5-5", "5/5", "(5+5)/5", "(5+5+5)/5", "(5*5-5)/5", "5", "5+5/5",
        "5+(5+5)/5", "5+5-(5+5)/5", "5+5-5/5", "5+5"],
    6: ["6-6", "6/6", "(6+6)/6", "(6+6+6)/6", "6-(6+6)/6", "6-6/6", "6",
        "6+6/6", "6+(6+6)/6", "6+(6+6+6)/6", "(66-6)/6"],
    7: ["7-7", "7/7", "(7+7)/7", "(7+7+7)/7", "7-(7+7+7)/7", "7-(7+7)/7",
        "7-7/7", "7", "7+7/7", "7+(7+7)/7", "(77-7)/7"],
    8: ["8-8", "8/8", "(8+8)/8", "(8+8+8)/8", "(8+8+8+8)/8", "8-(8+8+8)/8",
        "8-(8+8)/8", "8-8/8", "8", "8+8/8", "(88-8)/8"],
    9: ["9-9", "9/9", "(9+9)/9", "(9+9+9)/9", "(9+9+9+9)/9", "(99-9)/(9+9)",
        "9-(9+9+9)/9", "9-(9+9)/9", "9-9/9", "9", "9+9/9"],
}

SHARED = {}
LOCK = threading.Lock()


def count_digits(expr):
    return sum(c.isdigit() for c in expr)


def offer(store, val, cost, expr):
    if val < 0 or not expr or len(expr) > 500 or cost < 0 or cost > 80:
        return False
    prev = store.get(val)
    if prev is None or cost < prev[0] or (cost == prev[0] and len(expr) < len(prev[1])):
        store[val] = (cost, expr)
        return True
    return False


def sieve(n):
    if n < 2:
        return []
    is_p = bytearray(b"\x01") * (n + 1)
    is_p[0:2] = b"\x00\x00"
    r = int(n ** 0.5)
    for i in range(2, r + 1):
        if is_p[i]:
            is_p[i * i:n + 1:i] = b"\x00" * (((n - i * i) // i) + 1)
    return [i for i in range(2, n + 1) if is_p[i]]


def iroot(n, e):
    if n < 1 or e < 1:
        return None
    if e == 1:
        return n
    lo, hi = 1, 1 << ((n.bit_length() + e - 1) // e)
    if hi < 1:
        hi = 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        p = mid ** e
        if p == n:
            return mid
        if p < n:
            lo = mid
        else:
            hi = mid - 1
    if lo ** e == n:
        return lo
    return None


def check_size(fr):
    if abs(fr.numerator) > MAX_NUM or fr.denominator > MAX_NUM:
        raise OverflowError


def pow_frac(base, exp):
    if exp.denominator != 1:
        raise ValueError
    e = exp.numerator
    if e < -64 or e > 64:
        raise ValueError
    if e == 0:
        return Fraction(1)
    if e < 0:
        if base == 0:
            raise ZeroDivisionError
        return Fraction(1) / pow_frac(base, Fraction(-e))
    num = base.numerator ** e
    den = base.denominator ** e
    if abs(num) > MAX_NUM or den > MAX_NUM:
        raise OverflowError
    return Fraction(num, den)


def eval_expr(expr, d):
    if not expr or len(expr) > 500:
        return None
    ds = str(d)
    for ch in expr:
        if ch.isdigit():
            if ch != ds:
                return None
        elif ch not in "+-*/^()":
            return None
    pos = 0
    n = len(expr)

    def parse_expr():
        nonlocal pos
        val = parse_term()
        while pos < n and expr[pos] in "+-":
            op = expr[pos]
            pos += 1
            rhs = parse_term()
            val = val + rhs if op == "+" else val - rhs
            check_size(val)
        return val

    def parse_term():
        nonlocal pos
        val = parse_power()
        while pos < n and expr[pos] in "*/":
            op = expr[pos]
            pos += 1
            rhs = parse_power()
            if op == "*":
                val = val * rhs
            else:
                if rhs == 0:
                    raise ZeroDivisionError
                val = val / rhs
            check_size(val)
        return val

    def parse_power():
        nonlocal pos
        val = parse_factor()
        if pos < n and expr[pos] == "^":
            pos += 1
            exp = parse_power()
            val = pow_frac(val, exp)
            check_size(val)
        return val

    def parse_factor():
        nonlocal pos
        if pos < n and expr[pos] == "(":
            pos += 1
            val = parse_expr()
            if pos >= n or expr[pos] != ")":
                raise ValueError
            pos += 1
            return val
        start = pos
        while pos < n and expr[pos] == ds:
            pos += 1
        if start == pos:
            raise ValueError
        return Fraction(int(expr[start:pos]))

    try:
        result = parse_expr()
        if pos != n:
            return None
        return result
    except Exception:
        return None


def backup_small(n, d):
    ds = str(d)
    if n == 0:
        return f"({ds}-{ds})"
    if n == d:
        return ds
    one = f"({ds}/{ds})"
    expr = one
    for _ in range(n - 1):
        expr = f"({expr}+{one})"
    return expr


def load_seeds(d):
    digits = list(RAW[d])
    for i in range(11):
        got = eval_expr(digits[i], d)
        if got is None or got != i:
            digits[i] = backup_small(i, d)
    return digits


def horner_from(n, d, digits):
    if n < 0:
        return None
    if n <= 9:
        return digits[n]
    ten = digits[10]
    s = str(n)
    expr = digits[int(s[0])]
    for ch in s[1:]:
        dig = int(ch)
        if dig == 0:
            expr = f"({expr})*({ten})"
        else:
            expr = f"({expr})*({ten})+({digits[dig]})"
    return expr


def factorize(n, primes, max_primes=None):
    factors = []
    orig = n
    limit = len(primes) if max_primes is None else max_primes
    for i, p in enumerate(primes):
        if i >= limit or p * p > n:
            break
        if n % p == 0:
            e = 0
            while n % p == 0:
                n //= p
                e += 1
            factors.append((p, e))
        if n == 1:
            break
    if n > 1:
        factors.append((n, 1))
    if not factors:
        factors.append((orig, 1))
    return factors


def build_dp(d, strings, stop_event, time_limit):
    deadline = time.perf_counter() + time_limit
    max_cost = 8
    cost_arr = [10**9] * (VAL_LIMIT + 1)
    best = {}
    levels = [[] for _ in range(max_cost + 3)]
    ds = str(d)

    def seed(val, cost, expr):
        offer(strings, val, cost, expr)
        if 0 <= val <= VAL_LIMIT and 1 <= cost <= max_cost and cost_arr[val] > cost:
            cost_arr[val] = cost
            best[val] = (cost, "X", None, None)
            levels[cost].append(val)

    for i in range(1, 11):
        seed(i, count_digits(strings[i][1]) if i in strings else count_digits(RAW[d][i]),
             strings[i][1] if i in strings else RAW[d][i])
    if 0 in strings:
        pass
    for k in range(1, 8):
        v = int(ds * k)
        if v <= VAL_LIMIT:
            seed(v, k, ds * k)

    reached = 1
    for cost in range(2, max_cost + 1):
        if stop_event is not None and stop_event.is_set():
            break
        if time.perf_counter() > deadline:
            break
        reached = cost
        for c1 in range(1, cost):
            c2 = cost - c1
            if c1 > c2:
                continue
            if time.perf_counter() > deadline:
                break
            A = levels[c1]
            B = levels[c2]
            if not A or not B:
                continue
            na, nb = len(A), len(B)
            if na * nb > 350000:
                cap_b = max(80, 350000 // max(na, 1))
                cap_a = max(80, 350000 // max(nb, 1))
                if na > cap_a:
                    A = sorted(A)[:cap_a]
                if nb > cap_b:
                    B = sorted(B)[:cap_b]
            same = c1 == c2
            ticks = 0
            for a in A:
                if cost_arr[a] != c1:
                    continue
                for b in B:
                    ticks += 1
                    if ticks & 4095 == 0 and time.perf_counter() > deadline:
                        return best, reached
                    if same and a > b:
                        continue
                    if cost_arr[b] != c2:
                        continue
                    if a <= VAL_LIMIT - b:
                        s = a + b
                        if cost_arr[s] > cost:
                            cost_arr[s] = cost
                            best[s] = (cost, "+", a, b)
                            levels[cost].append(s)
                    if a > b:
                        diff = a - b
                        if diff and cost_arr[diff] > cost:
                            cost_arr[diff] = cost
                            best[diff] = (cost, "-", a, b)
                            levels[cost].append(diff)
                    elif b > a:
                        diff = b - a
                        if cost_arr[diff] > cost:
                            cost_arr[diff] = cost
                            best[diff] = (cost, "-", b, a)
                            levels[cost].append(diff)
                    if a > 1 and b > 1 and a <= VAL_LIMIT // b:
                        prod = a * b
                        if cost_arr[prod] > cost:
                            cost_arr[prod] = cost
                            best[prod] = (cost, "*", a, b)
                            levels[cost].append(prod)
                    if b > 1 and a % b == 0:
                        q = a // b
                        if 0 < q <= VAL_LIMIT and cost_arr[q] > cost:
                            cost_arr[q] = cost
                            best[q] = (cost, "/", a, b)
                            levels[cost].append(q)
                    if a > 1 and a != b and b % a == 0:
                        q = b // a
                        if 0 < q <= VAL_LIMIT and cost_arr[q] > cost:
                            cost_arr[q] = cost
                            best[q] = (cost, "/", b, a)
                            levels[cost].append(q)
                    if 2 <= b <= 20 and a >= 2 and (a <= 200 or b <= 8):
                        if b * math.log(a) <= math.log(VAL_LIMIT) + 1e-6:
                            pw = a ** b
                            if 0 < pw <= VAL_LIMIT and cost_arr[pw] > cost:
                                cost_arr[pw] = cost
                                best[pw] = (cost, "^", a, b)
                                levels[cost].append(pw)
                    if a != b and 2 <= a <= 20 and b >= 2 and (b <= 200 or a <= 8):
                        if a * math.log(b) <= math.log(VAL_LIMIT) + 1e-6:
                            pw = b ** a
                            if 0 < pw <= VAL_LIMIT and cost_arr[pw] > cost:
                                cost_arr[pw] = cost
                                best[pw] = (cost, "^", b, a)
                                levels[cost].append(pw)
    return best, reached


def reconstruct(val, best, strings, cache, stack):
    if val in cache:
        return cache[val]
    if val in stack:
        return None
    info = best.get(val)
    if info is None:
        if val in strings:
            cache[val] = strings[val][1]
            return cache[val]
        return None
    cost, op, a, b = info
    if op == "X":
        e = strings.get(val, (None, None))[1]
        cache[val] = e
        return e
    if op == "L":
        cache[val] = str(val)
        return cache[val]
    stack.add(val)
    le = reconstruct(a, best, strings, cache, stack)
    re = reconstruct(b, best, strings, cache, stack)
    stack.discard(val)
    if not le or not re:
        return None
    e = f"({le}){op}({re})"
    cache[val] = e
    return e


def gap_fill(n, d, digits, strings, memo):
    if n in memo:
        return memo[n]
    if n in strings:
        memo[n] = strings[n]
        return memo[n]
    if 0 <= n <= 10:
        e = digits[n]
        memo[n] = (count_digits(e), e)
        return memo[n]
    q, r = divmod(n, 10)
    cq, eq = gap_fill(q, d, digits, strings, memo)
    ten = digits[10]
    tc = count_digits(ten)
    if r == 0:
        e = f"({eq})*({ten})"
        c = cq + tc
    else:
        er = digits[r]
        e = f"({eq})*({ten})+({er})"
        c = cq + tc + count_digits(er)
    memo[n] = (c, e)
    offer(strings, n, c, e)
    return memo[n]


def add_powers(d, digits, strings, get_exp):
    ds = str(d)
    bases = []
    seen = set()

    def add_base(val, cost, expr):
        if val < 2 or val in seen:
            return
        seen.add(val)
        bases.append((val, cost, expr))

    add_base(d, 1, ds)
    add_base(int(ds * 2), 2, ds * 2)
    add_base(int(ds * 3), 3, ds * 3)
    add_base(int(ds * 4), 4, ds * 4)
    add_base(d + d, 2, f"({ds}+{ds})")
    add_base(d * d, 2, f"({ds}*{ds})")
    ten = digits[10]
    add_base(10, count_digits(ten), ten)
    for v in range(2, 40):
        hit = get_exp(v)
        if hit and hit[0] <= 5 and v not in seen:
            add_base(v, hit[0], hit[1])

    for base, bc, be in bases:
        if bc > 6:
            continue
        p = base
        for e in range(2, 48):
            if p > MAX_POWER // base:
                break
            p *= base
            ehit = get_exp(e)
            if not ehit:
                continue
            c = bc + ehit[0]
            if c > 16:
                continue
            expr = f"({be})^({ehit[1]})"
            if len(expr) <= 500:
                offer(strings, p, c, expr)


def add_neighborhoods(strings, stop_event):
    smalls = []
    for v, (c, e) in list(strings.items()):
        if 0 < v <= 600 and c <= 8 and len(e) <= 80:
            smalls.append((v, c, e))
    if len(smalls) > 250:
        smalls.sort(key=lambda t: (t[1], t[0]))
        smalls = smalls[:250]
    ms = []
    for v, (c, e) in list(strings.items()):
        if v >= 2 and c <= 5 and len(e) <= 60:
            ms.append((v, c, e))
    if len(ms) > 180:
        ms.sort(key=lambda t: (t[1], -len(str(t[0]))))
        ms = ms[:180]
    ticks = 0
    for M, cM, eM in ms:
        if stop_event is not None and stop_event.is_set():
            return
        for S, cS, eS in smalls:
            ticks += 1
            c = cM + cS
            if c > 18:
                continue
            if M > S:
                expr = f"({eM})-({eS})"
                if len(expr) <= 500:
                    offer(strings, M - S, c, expr)
            if M + S <= MAX_POWER:
                expr = f"({eM})+({eS})"
                if len(expr) <= 500:
                    offer(strings, M + S, c, expr)
            if S > 1 and M <= MAX_POWER // S and c <= 12:
                expr = f"({eM})*({eS})"
                if len(expr) <= 500:
                    offer(strings, M * S, c, expr)


def build_buckets(strings):
    buckets = [[] for _ in range(28)]
    for v, (c, e) in strings.items():
        if v < 2 or c > 8 or len(e) > 120:
            continue
        dl = len(str(v))
        if dl < 28:
            buckets[dl].append((v, c, e))
    out = []
    sorted_cheap = []
    for dl in range(28):
        buckets[dl].sort(key=lambda t: (t[1], t[0]))
        keep = buckets[dl][:40]
        # always keep very cheap
        extra = [t for t in buckets[dl] if t[1] <= 3][:15]
        merged = {t[0]: t for t in keep}
        for t in extra:
            merged[t[0]] = t
        items = list(merged.values())
        out.append(items)
        sorted_cheap.extend(items)
    sorted_cheap.sort(key=lambda t: t[0])
    # dedupe sorted
    dedup = []
    last = None
    for t in sorted_cheap:
        if last is not None and t[0] == last:
            continue
        dedup.append(t)
        last = t[0]
    return out, dedup


def build_snapshot(d, time_limit, stop_event, primes):
    t0 = time.perf_counter()
    digits = load_seeds(d)
    strings = {}
    ds = str(d)
    for i in range(11):
        offer(strings, i, count_digits(digits[i]), digits[i])
    for k in range(1, 40):
        v = int(ds * k)
        if v > 10**24:
            break
        offer(strings, v, k, ds * k)

    dp_budget = max(0.05, time_limit * 0.62)
    best, reached = build_dp(d, strings, stop_event, dp_budget)
    cache = {}
    # export useful DP results
    exported = 0
    items = sorted(best.items(), key=lambda kv: (kv[1][0], kv[0]))
    for val, (cost, op, a, b) in items:
        if stop_event is not None and stop_event.is_set():
            break
        if time.perf_counter() - t0 > time_limit * 0.8:
            break
        if val in strings and strings[val][0] <= cost:
            continue
        e = reconstruct(val, best, strings, cache, set())
        if e and len(e) <= 500:
            c = count_digits(e)
            offer(strings, val, c, e)
            exported += 1
            if exported > 40000:
                break

    gmemo = {}
    for n in range(0, 160):
        gap_fill(n, d, digits, strings, gmemo)

    def get_exp(n):
        if n in strings:
            return strings[n]
        if n in best:
            e = reconstruct(n, best, strings, cache, set())
            if e:
                return (count_digits(e), e)
        if 0 <= n <= 300:
            return gap_fill(n, d, digits, strings, gmemo)
        return None

    add_powers(d, digits, strings, get_exp)
    if time.perf_counter() - t0 < time_limit * 0.95:
        add_neighborhoods(strings, stop_event)
    buckets, sorted_cheap = build_buckets(strings)
    score = len(strings) + 80 * reached
    return {
        "d": d,
        "digits": digits,
        "strings": strings,
        "best": best,
        "buckets": buckets,
        "sorted_cheap": sorted_cheap,
        "primes": primes,
        "score": score,
        "max_cost": reached,
        "cache": cache,
    }


class Solver:
    def __init__(self, snap):
        self.d = snap["d"]
        self.ds = str(self.d)
        self.digits = snap["digits"]
        self.strings = snap["strings"]
        self.best = snap["best"]
        self.buckets = snap["buckets"]
        self.sorted_cheap = snap["sorted_cheap"]
        self.primes = snap["primes"]
        self.cache = snap.get("cache") or {}
        self.memo = {}
        self.horner_cache = {}
        self.est_cache = {}
        self.visiting = set()
        self.deadline = 0.0
        self.calls = 0
        self.cheap_vals = [t[0] for t in self.sorted_cheap]

    def horner(self, n):
        if n in self.horner_cache:
            return self.horner_cache[n]
        e = horner_from(n, self.d, self.digits)
        self.horner_cache[n] = e
        return e

    def reconstruct(self, val):
        return reconstruct(val, self.best, self.strings, self.cache, set())

    def lookup(self, n):
        if n in self.memo:
            return self.memo[n]
        best_c = 10**9
        best_e = None
        st = self.strings.get(n)
        if st and st[0] < best_c and len(st[1]) <= 500:
            best_c, best_e = st
        info = self.best.get(n)
        if info and info[0] < best_c:
            e = self.reconstruct(n)
            if e and len(e) <= 500 and count_digits(e) < best_c:
                best_c = count_digits(e)
                best_e = e
        if n > 0:
            s = str(n)
            if len(s) <= 40 and s == self.ds * len(s) and len(s) < best_c:
                best_c, best_e = len(s), s
        if best_e is None:
            return None
        return (best_c, best_e)

    def est(self, x):
        if x == 0:
            return 0
        c = self.est_cache.get(x)
        if c is not None:
            return c
        hit = self.strings.get(x)
        if hit:
            self.est_cache[x] = hit[0]
            return hit[0]
        if x in self.memo:
            self.est_cache[x] = self.memo[x][0]
            return self.memo[x][0]
        D = len(str(x))
        self.est_cache[x] = D + 2
        return D + 2

    def timed_out(self):
        return time.perf_counter() > self.deadline or self.calls > 60000

    def solve(self, n, depth=0):
        if n in self.memo:
            return self.memo[n]
        hit = self.lookup(n)
        if hit and (n <= 10 or hit[0] <= len(str(n))):
            self.memo[n] = hit
            return hit
        if n in self.visiting or depth > 22 or self.timed_out():
            if hit:
                return hit
            e = self.horner(n)
            return (count_digits(e), e)
        self.visiting.add(n)
        self.calls += 1
        try:
            result = self._search(n, depth, hit)
            self.memo[n] = result
            return result
        finally:
            self.visiting.discard(n)

    def _search(self, n, depth, hit):
        D = len(str(n))
        h = self.horner(n)
        best_c = count_digits(h)
        best_e = h
        if hit and hit[0] < best_c and len(hit[1]) <= 500:
            best_c, best_e = hit

        def consider(expr):
            nonlocal best_c, best_e
            if not expr or len(expr) > 500 or " " in expr:
                return
            c = count_digits(expr)
            if c < best_c:
                best_c = c
                best_e = expr

        # perfect powers
        if n <= 10**12 and not self.timed_out():
            r = math.isqrt(n)
            if r > 1 and r * r == n:
                rh = self.lookup(r) or self.solve(r, depth + 1)
                eh = self.lookup(2)
                if rh and eh:
                    consider(f"({rh[1]})^({eh[1]})")
            if depth <= 2 or n <= 10**7:
                for e in (3, 4, 5, 6, 7, 8, 9, 10, 12, 16):
                    if self.timed_out():
                        break
                    root = iroot(n, e)
                    if root and root > 1:
                        rh = self.lookup(root) or self.solve(root, depth + 1)
                        eh = self.lookup(e)
                        if rh and eh:
                            consider(f"({rh[1]})^({eh[1]})")

        # factorization
        if n > 1 and not self.timed_out():
            max_p = None if depth == 0 else 80
            facts = factorize(n, self.primes, max_p)
            if not (len(facts) == 1 and facts[0][0] == n and facts[0][1] == 1):
                ok = True
                parts = []
                for p, e in facts:
                    if self.timed_out():
                        ok = False
                        break
                    if p == n and e == 1:
                        ok = False
                        break
                    ph = self.lookup(p)
                    if ph is None:
                        if p < n:
                            ph = self.solve(p, depth + 1)
                        else:
                            ok = False
                            break
                    if e == 1:
                        parts.append(ph[1])
                    else:
                        eh = self.lookup(e)
                        if eh is None and e < n:
                            eh = self.solve(e, depth + 1)
                        if not eh:
                            ok = False
                            break
                        parts.append(f"({ph[1]})^({eh[1]})")
                if ok and parts:
                    expr = parts[0]
                    for part in parts[1:]:
                        expr = f"({expr})*({part})"
                    consider(expr)

        # multiplier splits
        cands = []
        seen_m = set()

        def push(est, M, cM, eM, B, C):
            if M in seen_m or M <= 1 or M >= n or B < 1:
                return
            if cM >= best_c:
                return
            seen_m.add(M)
            cands.append((est, M, cM, eM, B, C))

        # repdigits
        for k in range(1, min(D, 20)):
            R = int(self.ds * k)
            if R >= n:
                break
            B, C = divmod(n, R)
            if B < 1:
                continue
            est = k + self.est(B) + (self.est(C) if C else 0)
            push(est, R, k, self.ds * k, B, C)

        # powers of small bases
        base_list = [(self.d, 1, self.ds),
                     (int(self.ds * 2), 2, self.ds * 2),
                     (int(self.ds * 3), 3, self.ds * 3),
                     (self.d * self.d, 2, f"({self.ds}*{self.ds})"),
                     (self.d + self.d, 2, f"({self.ds}+{self.ds})")]
        ten_e = self.digits[10]
        base_list.append((10, count_digits(ten_e), ten_e))
        for base, bc, be in base_list:
            if base < 2:
                continue
            p = base
            for e in range(2, 36):
                if p > n // base:
                    break
                p *= base
                if p >= n:
                    break
                eh = self.lookup(e)
                if not eh:
                    continue
                cM = bc + eh[0]
                B, C = divmod(n, p)
                est = cM + self.est(B) + (self.est(C) if C else 0)
                push(est, p, cM, f"({be})^({eh[1]})", B, C)

        # bucket multipliers near half magnitude
        lo = max(1, D // 5)
        hi = D - 1
        for dl in range(lo, hi + 1):
            if dl >= len(self.buckets):
                break
            for M, cM, eM in self.buckets[dl][:18]:
                if M >= n:
                    continue
                B, C = divmod(n, M)
                if B < 1:
                    continue
                est = cM + self.est(B) + (self.est(C) if C else 0)
                # prefer balanced
                dB = len(str(B))
                dC = len(str(C)) if C else 0
                if max(dB, dC) >= D:
                    est += 8
                push(est, M, cM, eM, B, C)

        cands.sort(key=lambda t: t[0])
        limit = 8 if D >= 6 else 12
        tried = 0
        for est, M, cM, eM, B, C in cands:
            if tried >= limit or self.timed_out() or cM >= best_c:
                break
            if est > best_c + 6 and tried >= 3:
                break
            tried += 1
            if B == 1 and C == 0:
                consider(eM)
                continue
            bh = self.lookup(B)
            if bh is None:
                bh = self.solve(B, depth + 1)
            if not bh or bh[0] + cM >= best_c:
                continue
            if C == 0:
                consider(f"({bh[1]})*({eM})")
            else:
                ch = self.lookup(C)
                if ch is None:
                    ch = self.solve(C, depth + 1)
                if ch and bh[0] + cM + ch[0] < best_c:
                    if B == 1:
                        consider(f"({eM})+({ch[1]})")
                    else:
                        consider(f"({bh[1]})*({eM})+({ch[1]})")

        # subtraction from nearby cheap numbers
        if depth <= 2 and not self.timed_out():
            subs = []
            for k in range(D, min(D + 3, 28)):
                R = int(self.ds * k)
                if R > n:
                    S = R - n
                    subs.append((len(str(S)), R, k, self.ds * k, S))
            p = self.d
            for e in range(2, 40):
                if p > MAX_POWER // max(self.d, 2):
                    break
                p *= self.d
                if p > n:
                    eh = self.lookup(e)
                    if eh:
                        subs.append((len(str(p - n)), p, 1 + eh[0], f"({self.ds})^({eh[1]})", p - n))
                    if p > n * 4:
                        break
            # 10^k above n
            pk = 10
            for e in range(1, 16):
                if e > 1:
                    if pk > MAX_POWER // 10:
                        break
                    pk *= 10
                if pk > n:
                    eh = self.lookup(e) if e > 1 else (count_digits(self.digits[10]), self.digits[10])
                    if e == 1:
                        subs.append((len(str(pk - n)), pk, count_digits(self.digits[10]), self.digits[10], pk - n))
                    elif eh:
                        subs.append((len(str(pk - n)), pk, count_digits(self.digits[10]) + eh[0],
                                     f"({self.digits[10]})^({eh[1]})", pk - n))
                    break
            subs.sort(key=lambda t: t[0])
            used = 0
            for sd, M, cM, eM, S in subs:
                if used >= 4 or self.timed_out() or cM >= best_c:
                    break
                sh = self.lookup(S)
                if sh is None and (S <= 100000 or len(str(S)) <= 5):
                    sh = self.solve(S, depth + 1)
                if sh and cM + sh[0] < best_c:
                    consider(f"({eM})-({sh[1]})")
                    used += 1

        # ratio pattern and db hits at the top
        if depth == 0 and not self.timed_out():
            self._ratio(n, consider, best_c)
            if len(self.strings) <= 80000 and not self.timed_out():
                self._scan(n, consider, best_c)

        return (best_c, best_e)

    def _ratio(self, n, consider, best_c):
        if not self.cheap_vals:
            return
        for b in range(1, 25):
            if self.timed_out():
                return
            bh = self.lookup(b)
            if not bh or bh[0] >= best_c:
                continue
            if n > MAX_POWER // b:
                continue
            prod = n * b
            idx = bisect.bisect_left(self.cheap_vals, prod)
            for j in range(max(0, idx - 2), min(len(self.sorted_cheap), idx + 2)):
                M, cM, eM = self.sorted_cheap[j]
                if cM + bh[0] >= best_c:
                    continue
                if M == prod:
                    consider(f"({eM})/({bh[1]})")
                elif M > prod:
                    S = M - prod
                    sh = self.lookup(S)
                    if sh and cM + bh[0] + sh[0] < best_c:
                        consider(f"(({eM})-({sh[1]}))/({bh[1]})")
                else:
                    S = prod - M
                    sh = self.lookup(S)
                    if sh and cM + bh[0] + sh[0] < best_c:
                        consider(f"(({eM})+({sh[1]}))/({bh[1]})")

    def _scan(self, n, consider, best_c):
        ticks = 0
        for val, (c, e) in self.strings.items():
            ticks += 1
            if ticks & 2047 == 0 and self.timed_out():
                return
            if c >= best_c or val <= 1 or len(e) > 200:
                continue
            if val < n and n % val == 0:
                q = n // val
                qh = self.strings.get(q)
                if qh and c + qh[0] < best_c:
                    consider(f"({e})*({qh[1]})")
            if val > n:
                S = val - n
                sh = self.strings.get(S)
                if sh and c + sh[0] < best_c:
                    consider(f"({e})-({sh[1]})")
            elif val < n:
                S = n - val
                sh = self.strings.get(S)
                if sh and c + sh[0] < best_c:
                    consider(f"({e})+({sh[1]})")

    def solve_top(self, n, deadline):
        self.deadline = deadline
        self.calls = 0
        if time.perf_counter() > deadline:
            return self.horner(n)
        try:
            return self.solve(n, 0)[1]
        except Exception:
            return self.horner(n)


def merge_strings(dst, src):
    for val, (c, e) in src.items():
        if c <= 24 and len(e) <= 500:
            offer(dst, val, c, e)


def worker_main(stop_event):
    try:
        primes = sieve(10**6)
        with LOCK:
            SHARED["primes"] = primes
        budget = 0.22
        while not stop_event.is_set():
            for d in range(1, 10):
                if stop_event.is_set():
                    return
                try:
                    snap = build_snapshot(d, budget, stop_event, primes)
                except Exception:
                    continue
                if not snap:
                    continue
                with LOCK:
                    old = SHARED.get(d)
                    if old and "strings" in old:
                        merge_strings(snap["strings"], old["strings"])
                        snap["score"] = len(snap["strings"]) + 80 * snap.get("max_cost", 0)
                    if old is None or snap.get("score", 0) >= old.get("score", 0):
                        SHARED[d] = snap
            budget = min(5.5, budget * 1.45 + 0.12)
    except Exception:
        return


class LineReader:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def readline(self):
        while b"\n" not in self.buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                return None
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("ascii").rstrip("\r")


def send_line(sock, text):
    sock.sendall(text.encode("ascii") + b"\n")


def choose_expr(n, d, digits, candidate):
    hor = horner_from(n, d, digits)
    options = []
    if candidate:
        options.append(candidate)
    if hor:
        options.append(hor)
    best = None
    best_c = 10**9
    for e in options:
        if not e or len(e) > 500 or " " in e:
            continue
        got = eval_expr(e, d)
        if got is not None and got == n:
            c = count_digits(e)
            if c < best_c:
                best_c = c
                best = e
    if best:
        return best
    # last resort: still send horner (verifier should accept it)
    return hor if hor else digits[1]


def handle_round(reader, sock, header, stop_holder):
    parts = header.split()
    if len(parts) < 4:
        return
    round_num = int(parts[1])
    d = int(parts[2])
    n = int(parts[3])
    targets = []
    for _ in range(n):
        line = reader.readline()
        if line is None:
            return
        tp = line.split()
        targets.append(int(tp[2]))
    with LOCK:
        primes = SHARED.get("primes")
        snap = SHARED.get(d)
    if primes is None:
        primes = sieve(2 * 10**5)
    if snap is None:
        snap = build_snapshot(d, 0.7, None, primes)
    solver = Solver(snap)
    digits = snap["digits"]
    start = time.perf_counter()
    round_deadline = start + 25.0
    for i, target in enumerate(targets):
        now = time.perf_counter()
        left = round_deadline - now
        remaining = n - i
        if left < 0.08 * remaining:
            expr = horner_from(target, d, digits)
        else:
            slice_end = now + max(0.05, left / remaining)
            try:
                cand = solver.solve_top(target, slice_end)
            except Exception:
                cand = None
            expr = choose_expr(target, d, digits, cand)
        if len(expr) > 500 or " " in expr:
            expr = horner_from(target, d, digits)
        send_line(sock, f"EXPR {round_num} {i} {expr}")
    # keep discoveries
    with LOCK:
        cur = SHARED.get(d)
        if cur is not None:
            merge_strings(cur["strings"], solver.memo)
            merge_strings(cur["strings"], solver.strings)


def main():
    try:
        name = os.environ["BOTNAME"]
    except KeyError:
        sys.exit(1)
    if not name:
        sys.exit(1)
    sock = socket.create_connection((HOST, PORT))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.sendall(name.encode("ascii") + b"\n")
    reader = LineReader(sock)
    stop_event = threading.Event()
    worker = threading.Thread(target=worker_main, args=(stop_event,), daemon=True)
    worker.start()
    try:
        while True:
            line = reader.readline()
            if line is None:
                break
            if line.startswith("ROUND"):
                stop_event.set()
                worker.join(timeout=1.5)
                try:
                    handle_round(reader, sock, line, stop_event)
                except Exception:
                    pass
                stop_event = threading.Event()
                worker = threading.Thread(target=worker_main, args=(stop_event,), daemon=True)
                worker.start()
            elif line.startswith("TOURNAMENT_END"):
                break
    finally:
        stop_event.set()
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
