# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
import os
import sys
import socket
import time
import math
import heapq
from dataclasses import dataclass


HOST = "localhost"
PORT = 7474

SMALL_KEEP = 1_500_000
MAX_DP_COST = 12
MAX_PER_COST = 70_000
MAX_PAIR_OPS = 2_500_000
SEARCH_ITEM_LIMIT = 60_000
BASE_CAND_LIMIT = 450


@dataclass(frozen=True)
class Sol:
    cost: int
    text: str


def stable_hash_int(x: int) -> int:
    return ((x ^ (x >> 30)) * 0xbf58476d1ce4e5b9) & ((1 << 64) - 1)


def value_priority(v: int):
    av = abs(v)
    if av <= 1000:
        return (0, av)
    if 0 <= v <= 1_000_000:
        return (1, stable_hash_int(v))
    if av <= SMALL_KEEP:
        return (2, stable_hash_int(v))
    return (3, av)


def int_pow_limited(a: int, e: int, limit: int):
    if e < 0:
        if a == 1:
            return 1
        if a == -1:
            return -1 if (e & 1) else 1
        return None
    if e == 0:
        return 1
    res = 1
    base = a
    exp = e
    lim = limit
    while exp:
        if exp & 1:
            res *= base
            if abs(res) > lim:
                return None
        exp >>= 1
        if exp:
            base *= base
            if abs(base) > lim and base not in (-1, 0, 1):
                return None
    return res


def prune_dict_text(dct, limit):
    if len(dct) <= limit:
        return dct
    kept = heapq.nsmallest(limit, dct.items(), key=lambda kv: value_priority(kv[0]))
    return dict(kept)


def choose_items_for_pair(items, cap):
    if len(items) <= cap:
        return items
    return heapq.nsmallest(cap, items, key=lambda kv: value_priority(kv[0]))


class Mini:
    def __init__(self, d: int):
        self.d = d
        self.best = {}
        self.short = {}
        self._build()

    def _record_short(self, v: int, sol: Sol):
        old = self.short.get(v)
        if old is None or len(sol.text) < len(old.text) or (len(sol.text) == len(old.text) and sol.cost < old.cost):
            self.short[v] = sol

    def _add(self, dp, c: int, v: int, text: str, limit: int = 300):
        if abs(v) > limit:
            return
        if len(text) > 240:
            return
        sol = Sol(c, text)
        self._record_short(v, sol)
        old = self.best.get(v)
        if old is None or c < old.cost or (c == old.cost and len(text) < len(old.text)):
            self.best[v] = sol
            cur = dp[c]
            oldc = cur.get(v)
            if oldc is None or len(text) < len(oldc.text):
                cur[v] = sol

    def _build(self):
        maxc = 10
        dp = [dict() for _ in range(maxc + 1)]
        ds = str(self.d)
        for c in range(1, maxc + 1):
            lit = int(ds * c)
            self._add(dp, c, lit, ds * c)
        for c in range(1, maxc + 1):
            for i in range(1, c):
                j = c - i
                if not dp[i] or not dp[j]:
                    continue
                for av, a in list(dp[i].items()):
                    for bv, b in list(dp[j].items()):
                        at = a.text
                        bt = b.text
                        self._add(dp, c, av + bv, f"({at}+{bt})")
                        self._add(dp, c, av - bv, f"({at}-{bt})")
                        self._add(dp, c, bv - av, f"({bt}-{at})")
                        self._add(dp, c, av * bv, f"({at}*{bt})")
                        if bv != 0 and av % bv == 0:
                            self._add(dp, c, av // bv, f"({at}/{bt})")
                        if av != 0 and bv % av == 0:
                            self._add(dp, c, bv // av, f"({bt}/{at})")
                        if -64 <= bv <= 64:
                            pv = int_pow_limited(av, bv, 300)
                            if pv is not None:
                                self._add(dp, c, pv, f"({at}^{bt})")
                        if -64 <= av <= 64:
                            pv = int_pow_limited(bv, av, 300)
                            if pv is not None:
                                self._add(dp, c, pv, f"({bt}^{at})")
        for k in range(0, 13):
            if k not in self.best:
                self.best[k] = self._manual_const(k)
            if k not in self.short:
                self.short[k] = self.best[k]
        if 10 not in self.best:
            self.best[10] = Sol(4, f"(({self.d}{self.d}-{self.d})/{self.d})")

    def _join_terms(self, terms, op="+"):
        if not terms:
            return ""
        return op.join(terms)

    def _manual_const(self, n: int) -> Sol:
        d = self.d
        ds = str(d)
        if n == 0:
            return Sol(2, f"({ds}-{ds})")
        candidates = []
        one = ds if d == 1 else f"({ds}/{ds})"
        one_cost = 1 if d == 1 else 2

        if n > 0:
            terms = [one] * n
            candidates.append(Sol(one_cost * n, "(" + "+".join(terms) + ")"))

        if n >= d:
            rem = n - d
            terms = [ds] + [one] * rem
            candidates.append(Sol(1 + one_cost * rem, "(" + "+".join(terms) + ")"))
        else:
            rem = d - n
            if rem == 0:
                candidates.append(Sol(1, ds))
            else:
                text = ds + "".join("-" + one for _ in range(rem))
                candidates.append(Sol(1 + one_cost * rem, "(" + text + ")"))

        rep11 = f"({ds}{ds}/{ds})"
        if n <= 11:
            rem = 11 - n
            text = rep11 + "".join("-" + one for _ in range(rem))
            candidates.append(Sol(3 + one_cost * rem, "(" + text + ")"))
        else:
            rem = n - 11
            text = rep11 + "".join("+" + one for _ in range(rem))
            candidates.append(Sol(3 + one_cost * rem, "(" + text + ")"))

        return min(candidates, key=lambda s: (s.cost, len(s.text)))


class DigitCache:
    def __init__(self, d: int):
        self.d = d
        self.mini = Mini(d)
        self.dp = [dict() for _ in range(MAX_DP_COST + 1)]
        self.best = {}
        self.combo = [None for _ in range(MAX_DP_COST + 1)]
        self.max_built = 0
        self.search_items = []
        self.base_candidates = []

    def _try_add(self, cur, c: int, v: int, text: str):
        if abs(v) > SMALL_KEEP:
            return
        if len(text) > 500:
            return
        old = self.best.get(v)
        if old is not None and old.cost < c:
            return
        if v in cur:
            return
        cur[v] = text

    def _merge_cost(self, c: int, cur):
        cur = prune_dict_text(cur, MAX_PER_COST)
        self.dp[c] = cur
        self.combo[c] = None
        for v, text in cur.items():
            old = self.best.get(v)
            if old is None or c < old.cost or (c == old.cost and len(text) < len(old.text)):
                self.best[v] = Sol(c, text)

    def _items(self, c: int):
        if self.combo[c] is None:
            self.combo[c] = list(self.dp[c].items())
        return self.combo[c]

    def _limited_pair_items(self, i: int, j: int):
        ai = self._items(i)
        bj = self._items(j)
        li = len(ai)
        lj = len(bj)
        if li * lj <= MAX_PAIR_OPS:
            return ai, bj
        scale = math.sqrt(MAX_PAIR_OPS / max(1, li * lj))
        ci = max(120, int(li * scale))
        cj = max(120, int(lj * scale))
        ci = min(ci, li)
        cj = min(cj, lj)
        return choose_items_for_pair(ai, ci), choose_items_for_pair(bj, cj)

    def build(self, deadline: float, max_cost: int = MAX_DP_COST):
        if self.max_built >= max_cost:
            return
        ds = str(self.d)
        start = self.max_built + 1
        timed_out = False
        for c in range(start, max_cost + 1):
            cur = dict()
            lit = int(ds * c)
            if abs(lit) <= SMALL_KEEP:
                self._try_add(cur, c, lit, ds * c)
            op_count = 0
            for i in range(1, c // 2 + 1):
                j = c - i
                if i > self.max_built or j > self.max_built:
                    continue
                if not self.dp[i] or not self.dp[j]:
                    continue
                left_items, right_items = self._limited_pair_items(i, j)
                for av, at in left_items:
                    for bv, bt in right_items:
                        self._try_add(cur, c, av + bv, f"({at}+{bt})")
                        self._try_add(cur, c, av - bv, f"({at}-{bt})")
                        self._try_add(cur, c, bv - av, f"({bt}-{at})")
                        self._try_add(cur, c, av * bv, f"({at}*{bt})")
                        if bv != 0 and av % bv == 0:
                            self._try_add(cur, c, av // bv, f"({at}/{bt})")
                        if av != 0 and bv % av == 0:
                            self._try_add(cur, c, bv // av, f"({bt}/{at})")
                        if -64 <= bv <= 64:
                            pv = int_pow_limited(av, bv, SMALL_KEEP)
                            if pv is not None:
                                self._try_add(cur, c, pv, f"({at}^{bt})")
                        if -64 <= av <= 64:
                            pv = int_pow_limited(bv, av, SMALL_KEEP)
                            if pv is not None:
                                self._try_add(cur, c, pv, f"({bt}^{at})")
                        op_count += 1
                        if (op_count & 8191) == 0:
                            if len(cur) > MAX_PER_COST * 2:
                                cur = prune_dict_text(cur, MAX_PER_COST)
                            if time.monotonic() > deadline:
                                timed_out = True
                                break
                    if timed_out:
                        break
                if timed_out:
                    break
                if len(cur) > MAX_PER_COST * 2:
                    cur = prune_dict_text(cur, MAX_PER_COST)
            self._merge_cost(c, cur)
            self.max_built = c
            if timed_out or time.monotonic() > deadline:
                break
        self._prepare_helpers()

    def _prepare_helpers(self):
        items = []
        for v, sol in self.best.items():
            if sol.cost <= MAX_DP_COST:
                items.append((v, sol))
        items.sort(key=lambda kv: (kv[1].cost, value_priority(kv[0]), len(kv[1].text)))
        self.search_items = items[:SEARCH_ITEM_LIMIT]

        bases = {}
        for v, sol in self.best.items():
            if 2 <= v <= 1_000_000 and sol.cost <= 10:
                score = sol.cost * 100 - int(math.log2(v) * 18)
                old = bases.get(v)
                if old is None or (score, sol.cost, len(sol.text)) < old[0]:
                    bases[v] = ((score, sol.cost, len(sol.text)), sol)
        arr = [(v, data[1]) for v, data in bases.items()]
        arr.sort(key=lambda kv: (kv[1].cost * 100 - int(math.log2(kv[0]) * 18), kv[1].cost, -kv[0]))
        self.base_candidates = arr[:BASE_CAND_LIMIT]


DIGIT_CACHES = {}
PRIMES = None


def get_cache(d: int) -> DigitCache:
    cache = DIGIT_CACHES.get(d)
    if cache is None:
        cache = DigitCache(d)
        DIGIT_CACHES[d] = cache
    return cache


def get_primes():
    global PRIMES
    if PRIMES is not None:
        return PRIMES
    limit = 1_000_000
    sieve = bytearray(b"\x01") * (limit + 1)
    sieve[0:2] = b"\x00\x00"
    r = int(limit ** 0.5)
    for p in range(2, r + 1):
        if sieve[p]:
            step = p
            start = p * p
            sieve[start:limit + 1:step] = b"\x00" * (((limit - start) // step) + 1)
    PRIMES = [i for i in range(2, limit + 1) if sieve[i]]
    return PRIMES


def integer_nth_root(n: int, e: int) -> int:
    if e <= 1:
        return n
    lo, hi = 1, int(n ** (1.0 / e)) + 3
    while pow(hi, e) < n:
        hi *= 2
    while lo <= hi:
        mid = (lo + hi) // 2
        pm = pow(mid, e)
        if pm == n:
            return mid
        if pm < n:
            lo = mid + 1
        else:
            hi = mid - 1
    return hi


class RoundSolver:
    def __init__(self, d: int, targets, deadline: float):
        self.d = d
        self.ds = str(d)
        self.targets = targets
        self.deadline = deadline
        self.cache = get_cache(d)
        self.memo = {}
        self.factor_memo = {}

    def const_sol(self, n: int, prefer_short: bool = False) -> Sol:
        if not prefer_short:
            sol = self.cache.best.get(n)
            if sol is not None:
                return sol
            sol = self.cache.mini.best.get(n)
            if sol is not None:
                return sol
        sol = self.cache.mini.short.get(n)
        if sol is not None:
            return sol
        sol = self.cache.mini.best.get(n)
        if sol is not None:
            return sol
        return self.cache.mini._manual_const(n)

    def literal_sol(self, n: int):
        s = str(n)
        if s and all(ch == self.ds for ch in s):
            return Sol(len(s), s)
        return None

    def pow10_sol(self, k: int) -> Sol:
        val = 10 ** k
        direct = self.cache.best.get(val)
        ten = self.const_sol(10)
        if k == 1:
            cand = ten
        else:
            exp = self.const_sol(k)
            cand = Sol(ten.cost + exp.cost, f"({ten.text}^{exp.text})")
        if direct is not None and (direct.cost < cand.cost or (direct.cost == cand.cost and len(direct.text) < len(cand.text))):
            return direct
        return cand

    def horner_expr(self, n: int) -> Sol:
        s = str(n)
        ten = self.const_sol(10, prefer_short=True)
        first = int(s[0])
        sol = self.const_sol(first, prefer_short=True)
        cost = sol.cost
        text = sol.text
        for ch in s[1:]:
            dig = int(ch)
            if dig == 0:
                text = f"({text}*{ten.text})"
                cost += ten.cost
            else:
                dsol = self.const_sol(dig, prefer_short=True)
                text = f"({text}*{ten.text}+{dsol.text})"
                cost += ten.cost + dsol.cost
        return Sol(cost, text)

    def fallback_expr(self, n: int) -> Sol:
        lit = self.literal_sol(n)
        candidates = []
        if lit is not None:
            candidates.append(lit)
        h = self.horner_expr(n)
        candidates.append(h)

        s = str(n)
        for group in (3, 6):
            if len(s) > group:
                first_len = len(s) % group
                if first_len == 0:
                    first_len = group
                parts = [int(s[:first_len])]
                for pos in range(first_len, len(s), group):
                    parts.append(int(s[pos:pos + group]))
                base = self.pow10_sol(group)
                expr = self.horner_expr(parts[0])
                cost = expr.cost
                text = expr.text
                for p in parts[1:]:
                    if p == 0:
                        text = f"({text}*{base.text})"
                        cost += base.cost
                    else:
                        ps = self.horner_expr(p)
                        text = f"({text}*{base.text}+{ps.text})"
                        cost += base.cost + ps.cost
                candidates.append(Sol(cost, text))

        valid = [c for c in candidates if len(c.text) <= 500]
        if valid:
            return min(valid, key=lambda x: (x.cost, len(x.text)))
        return min(candidates, key=lambda x: len(x.text))

    def update(self, best: Sol, cand: Sol) -> Sol:
        if cand is None:
            return best
        if len(cand.text) > 500:
            return best
        if cand.cost < best.cost or (cand.cost == best.cost and len(cand.text) < len(best.text)):
            return cand
        return best

    def combine2(self, a: Sol, op: str, b: Sol) -> Sol:
        return Sol(a.cost + b.cost, f"({a.text}{op}{b.text})")

    def factorize(self, n: int):
        if n in self.factor_memo:
            return self.factor_memo[n]
        x = n
        fac = []
        for p in get_primes():
            if p * p > x:
                break
            if x % p == 0:
                e = 0
                while x % p == 0:
                    x //= p
                    e += 1
                fac.append((p, e))
        if x > 1:
            fac.append((x, 1))
        self.factor_memo[n] = fac
        return fac

    def divisors_from_factors(self, fac):
        divs = [1]
        for p, e in fac:
            cur = []
            pe = 1
            for _ in range(e + 1):
                for d in divs:
                    cur.append(d * pe)
                pe *= p
            divs = cur
        return divs

    def find_binary_table(self, n: int):
        best = None
        table = self.cache.best
        items = self.cache.search_items
        counter = 0
        for av, asol in items:
            bsol = table.get(n - av)
            if bsol is not None:
                cand = self.combine2(asol, "+", bsol)
                best = cand if best is None else self.update(best, cand)

            bval = av - n
            bsol = table.get(bval)
            if bsol is not None:
                cand = self.combine2(asol, "-", bsol)
                best = cand if best is None else self.update(best, cand)

            if av != 0 and n % av == 0:
                bsol = table.get(n // av)
                if bsol is not None:
                    cand = self.combine2(asol, "*", bsol)
                    best = cand if best is None else self.update(best, cand)

            if av != 0:
                aval = n * av
                if abs(aval) <= SMALL_KEEP:
                    bsol = table.get(aval)
                    if bsol is not None:
                        cand = self.combine2(bsol, "/", asol)
                        best = cand if best is None else self.update(best, cand)

            counter += 1
            if (counter & 4095) == 0 and time.monotonic() > self.deadline:
                break
        return best

    def perfect_power_candidate(self, n: int, depth: int):
        best = None
        if n <= 1:
            return None
        maxe = min(40, int(math.log2(n)) + 1)
        for e in range(2, maxe + 1):
            root = integer_nth_root(n, e)
            if root > 1 and pow(root, e) == n:
                bsol = self.solve(root, depth + 1)
                esol = self.const_sol(e)
                cand = Sol(bsol.cost + esol.cost, f"({bsol.text}^{esol.text})")
                best = cand if best is None else self.update(best, cand)
        return best

    def solve(self, n: int, depth: int = 0) -> Sol:
        if n in self.memo:
            return self.memo[n]
        if time.monotonic() > self.deadline:
            return self.fallback_expr(n)
        if n == 0:
            return self.const_sol(0)
        if n < 0:
            raise ValueError("negative solve")

        best = self.fallback_expr(n)

        lit = self.literal_sol(n)
        if lit is not None:
            best = self.update(best, lit)

        table_sol = self.cache.best.get(n)
        if table_sol is not None:
            best = self.update(best, table_sol)

        if n <= 12:
            best = self.update(best, self.const_sol(n))

        btab = self.find_binary_table(n)
        if btab is not None:
            best = self.update(best, btab)

        pp = self.perfect_power_candidate(n, depth)
        if pp is not None:
            best = self.update(best, pp)

        s = str(n)
        L = len(s)
        if L > 1:
            order = []
            for k in (L // 2, 3, 6, 9, L - 1, 1, 2, 4, 5, 7, 8, 10, 11):
                if 1 <= k < L and k not in order:
                    order.append(k)
            for k in order:
                if time.monotonic() > self.deadline:
                    break
                base_val = 10 ** k
                q, r = divmod(n, base_val)
                if q <= 0:
                    continue
                base_sol = self.pow10_sol(k)
                qsol = self.solve(q, depth + 1)
                if r == 0:
                    cand = self.combine2(qsol, "*", base_sol)
                    best = self.update(best, cand)
                else:
                    rsol = self.solve(r, depth + 1)
                    prod = self.combine2(qsol, "*", base_sol)
                    cand = self.combine2(prod, "+", rsol)
                    best = self.update(best, cand)

                    delta = base_val - r
                    if delta > 0:
                        q2sol = self.solve(q + 1, depth + 1)
                        dsol = self.solve(delta, depth + 1)
                        prod2 = self.combine2(q2sol, "*", base_sol)
                        cand2 = self.combine2(prod2, "-", dsol)
                        best = self.update(best, cand2)

        if depth < 2:
            for m in range(max(1, L - 2), min(12, L + 2) + 1):
                lit_val = int(self.ds * m)
                if lit_val == n:
                    continue
                delta = n - lit_val
                if delta == 0 or abs(delta) >= n:
                    continue
                lsol = Sol(m, self.ds * m)
                if delta > 0:
                    dsol = self.solve(delta, depth + 1)
                    best = self.update(best, self.combine2(lsol, "+", dsol))
                else:
                    dsol = self.solve(-delta, depth + 1)
                    best = self.update(best, self.combine2(lsol, "-", dsol))

        if depth < 2:
            for bval, bsol in self.cache.base_candidates:
                if time.monotonic() > self.deadline:
                    break
                if bval <= 1 or bval >= n:
                    continue
                q, r = divmod(n, bval)
                if q <= 0:
                    continue
                if r == 0:
                    qsol = self.solve(q, depth + 1)
                    best = self.update(best, self.combine2(qsol, "*", bsol))
                else:
                    r_direct = self.cache.best.get(r)
                    if r_direct is not None:
                        qsol = self.solve(q, depth + 1)
                        prod = self.combine2(qsol, "*", bsol)
                        best = self.update(best, self.combine2(prod, "+", r_direct))
                    delta = bval - r
                    d_direct = self.cache.best.get(delta)
                    if d_direct is not None:
                        qsol = self.solve(q + 1, depth + 1)
                        prod = self.combine2(qsol, "*", bsol)
                        best = self.update(best, self.combine2(prod, "-", d_direct))

        if depth < 2 and n > 1:
            try:
                fac = self.factorize(n)
                if len(fac) > 1 or (fac and fac[0][1] > 1):
                    divs = self.divisors_from_factors(fac)
                    useful = set()
                    for a in divs:
                        if 1 < a < n:
                            b = n // a
                            if a <= b and (a in self.cache.best or b in self.cache.best):
                                useful.add(a)
                    loghalf = 0.5 * math.log(n)
                    mids = [a for a in divs if 1 < a <= n // a]
                    mids.sort(key=lambda x: abs(math.log(x) - loghalf))
                    for a in mids[:80]:
                        useful.add(a)
                    checked = 0
                    for a in useful:
                        if checked >= 180 or time.monotonic() > self.deadline:
                            break
                        b = n // a
                        if a <= 1 or b <= 1 or a * b != n:
                            continue
                        asol = self.solve(a, depth + 1)
                        bsol = self.solve(b, depth + 1)
                        best = self.update(best, self.combine2(asol, "*", bsol))
                        checked += 1
            except Exception:
                pass

        self.memo[n] = best
        return best


def solve_round(round_num: int, d: int, targets, round_start: float):
    hard_deadline = round_start + 28.0
    cache = get_cache(d)
    build_deadline = min(round_start + 17.5, hard_deadline - 5.0)
    if cache.max_built < MAX_DP_COST and time.monotonic() < build_deadline:
        cache.build(build_deadline, MAX_DP_COST)
    else:
        cache._prepare_helpers()

    solver = RoundSolver(d, targets, hard_deadline - 0.6)
    answers = []
    for t in targets:
        if time.monotonic() > hard_deadline - 1.2:
            sol = solver.fallback_expr(t)
        else:
            sol = solver.solve(t)
            if len(sol.text) > 500:
                sol = solver.fallback_expr(t)
        if len(sol.text) > 500:
            sol = solver.fallback_expr(t)
        answers.append(sol.text)
    return answers


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(1)

    try:
        sock = socket.create_connection((HOST, PORT))
    except OSError:
        sys.exit(1)

    try:
        sock.sendall(botname.encode("ascii") + b"\n")
    except Exception:
        sock.close()
        sys.exit(1)

    reader = sock.makefile("rb", buffering=0)

    try:
        while True:
            raw = reader.readline()
            if not raw:
                break
            if not raw.endswith(b"\n"):
                break
            line = raw[:-1].decode("ascii", "strict")
            if line == "TOURNAMENT_END":
                break
            if not line.startswith("ROUND "):
                continue
            round_start = time.monotonic()
            parts = line.split(" ")
            if len(parts) != 4:
                break
            round_num = int(parts[1])
            d = int(parts[2])
            n = int(parts[3])
            targets = []
            ok = True
            for _ in range(n):
                traw = reader.readline()
                if not traw or not traw.endswith(b"\n"):
                    ok = False
                    break
                tline = traw[:-1].decode("ascii", "strict")
                tp = tline.split(" ")
                if len(tp) != 3 or tp[0] != "TARGET":
                    ok = False
                    break
                targets.append(int(tp[2]))
            if not ok:
                break

            exprs = solve_round(round_num, d, targets, round_start)
            out_lines = []
            for i, expr in enumerate(exprs):
                if len(expr) > 500:
                    expr = RoundSolver(d, targets, time.monotonic() + 1.0).fallback_expr(targets[i]).text
                    if len(expr) > 500:
                        expr = expr[:500]
                out_lines.append(f"EXPR {round_num} {i} {expr}\n")
            try:
                sock.sendall("".join(out_lines).encode("ascii"))
            except (BrokenPipeError, OSError):
                break
    finally:
        try:
            reader.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
