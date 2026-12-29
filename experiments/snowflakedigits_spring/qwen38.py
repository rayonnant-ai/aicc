# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: OpenAI GPT-5.2
import os
import sys
import socket
import threading
import time

INF = 10 ** 9
HOST = "localhost"
PORT = 7474

CONST_MAX_VAL = 500
CONST_MAX_COST = 12

TABLE_MAX_ABS = 2_000_000
TABLE_FAST_COST = 8
TABLE_DEEP_COST = 10

CARRY_BOUND_SMALL = 8
CARRY_BOUND_MED = 10
CARRY_BOUND_LARGE = 12

MAX_EXPR_LEN = 500
ROUND_TIME_BUDGET = 28.0

DIGITS = {}
TABLES = {}
REP_CACHE = {}
TWO_CACHE = {}
PRIMES = None
LOCK = threading.Lock()
ROUND_ACTIVE = threading.Event()


class Table:
    __slots__ = ("d", "built_cost", "max_abs", "best", "by_cost")

    def __init__(self, d, built_cost, max_abs, best, by_cost):
        self.d = d
        self.built_cost = built_cost
        self.max_abs = max_abs
        self.best = best
        self.by_cost = by_cost


def expr_cost(s):
    return sum(1 for ch in s if ch.isdigit())


def quick_valid(expr, ds):
    if not expr or len(expr) > MAX_EXPR_LEN:
        return False
    allowed = set("+-*/^()")
    for ch in expr:
        if ch.isdigit():
            if ch != ds:
                return False
        elif ch not in allowed:
            return False
    return True


def limited_pow(base, exp, limit):
    if exp < -64 or exp > 64:
        return None
    if exp == 0:
        return 1
    if exp < 0:
        if base == 1:
            return 1
        if base == -1:
            return -1 if ((-exp) & 1) else 1
        return None
    if base == 0:
        return 0
    if base == 1:
        return 1
    if base == -1:
        return -1 if (exp & 1) else 1

    res = 1
    for _ in range(exp):
        res *= base
        if abs(res) > limit:
            return None
    return res


def generic_constants(d, parenthesize=False):
    ds = str(d)
    if parenthesize:
        one = f"({ds}/{ds})"
        zero = f"({ds}-{ds})"
        ten = f"(({ds}{ds}-{ds})/{ds})"
    else:
        one = f"{ds}/{ds}"
        zero = f"{ds}-{ds}"
        ten = f"({ds}{ds}-{ds})/{ds}"

    digits = {}
    digits[0] = zero
    digits[1] = one

    for a in range(2, 6):
        e = "+".join([one] * a)
        digits[a] = f"({e})" if parenthesize else e

    for a in range(6, 10):
        m = 10 - a
        e = ten + "".join("-" + one for _ in range(m))
        digits[a] = f"({e})" if parenthesize else e

    return digits, ten


def build_constants(d):
    ds = str(d)
    max_val = CONST_MAX_VAL
    max_cost = CONST_MAX_COST

    best = {}
    exact = [{} for _ in range(max_cost + 1)]
    items = [[] for _ in range(max_cost + 1)]

    def add(cost, val, expr):
        if cost < 0 or cost > max_cost:
            return
        if val < 0 or val > max_val:
            return
        prev = best.get(val)
        if prev is not None:
            pc, pe = prev
            if pc < cost:
                return
            if pc == cost and len(expr) >= len(pe):
                return
        best[val] = (cost, expr)
        exact[cost][val] = expr

    # Atomic literal d
    add(1, d, ds)

    # Safe parenthesized seeds for arbitrary composition.
    paren_digits, paren_ten = generic_constants(d, True)
    add(2, 0, paren_digits[0])
    add(2, 1, paren_digits[1])
    add(expr_cost(paren_ten), 10, paren_ten)
    for a in range(2, 10):
        add(expr_cost(paren_digits[a]), a, paren_digits[a])

    items[1] = list(exact[1].items())

    def process_pair(va, ea, vb, eb, cost):
        # addition
        v = va + vb
        if 0 <= v <= max_val:
            add(cost, v, f"({ea}+{eb})")

        # subtraction, positive results only
        if va >= vb:
            v = va - vb
            if 0 <= v <= max_val:
                add(cost, v, f"({ea}-{eb})")
        if vb >= va:
            v = vb - va
            if 0 <= v <= max_val:
                add(cost, v, f"({eb}-{ea})")

        # multiplication
        v = va * vb
        if 0 <= v <= max_val:
            add(cost, v, f"({ea}*{eb})")

        # division
        if vb != 0 and va % vb == 0:
            v = va // vb
            if 0 <= v <= max_val:
                add(cost, v, f"({ea}/{eb})")
        if va != 0 and vb % va == 0:
            v = vb // va
            if 0 <= v <= max_val:
                add(cost, v, f"({eb}/{ea})")

        # powers
        if -64 <= vb <= 64:
            v = limited_pow(va, vb, max_val)
            if v is not None and v >= 0:
                add(cost, v, f"({ea}^{eb})")
        if -64 <= va <= 64:
            v = limited_pow(vb, va, max_val)
            if v is not None and v >= 0:
                add(cost, v, f"({eb}^{ea})")

    for c in range(2, max_cost + 1):
        lit = ds * c
        val = int(lit)
        if val <= max_val:
            add(c, val, lit)

        for i in range(1, c // 2 + 1):
            j = c - i
            li = items[i]
            lj = items[j]
            if not li or not lj:
                continue

            if i == j:
                L = li
                for ai in range(len(L)):
                    va, ea = L[ai]
                    for bi in range(ai, len(L)):
                        vb, eb = L[bi]
                        process_pair(va, ea, vb, eb, c)
            else:
                for va, ea in li:
                    for vb, eb in lj:
                        process_pair(va, ea, vb, eb, c)

        items[c] = list(exact[c].items())

    const_expr = {}
    const_cost = [INF] * (max_val + 1)
    for v, (c, e) in best.items():
        const_expr[v] = e
        const_cost[v] = c

    # Ensure essential constants exist, using parenthesized generic forms if needed.
    for a in range(10):
        if a >= len(const_cost) or const_cost[a] >= INF:
            e = paren_digits[a]
            const_expr[a] = e
            const_cost[a] = expr_cost(e)
    if 10 >= len(const_cost) or const_cost[10] >= INF:
        const_expr[10] = paren_ten
        const_cost[10] = expr_cost(paren_ten)

    # Fallback digit expressions may be compact because they are used only in Horner fallback.
    compact_digits, compact_ten = generic_constants(d, False)
    digit_expr = {}
    digit_cost = {}
    for a in range(10):
        cand = []
        if a < len(const_cost) and const_cost[a] < INF:
            cand.append((const_cost[a], const_expr[a]))
        ce = compact_digits[a]
        cand.append((expr_cost(ce), ce))
        cand.sort(key=lambda x: (x[0], len(x[1])))
        digit_expr[a] = cand[0][1]
        digit_cost[a] = cand[0][0]

    ten_candidates = []
    if 10 < len(const_cost) and const_cost[10] < INF:
        ten_candidates.append((const_cost[10], const_expr[10]))
    ten_candidates.append((expr_cost(paren_ten), paren_ten))
    ten_candidates.sort(key=lambda x: (x[0], len(x[1])))
    ten_expr = ten_candidates[0][1]
    ten_cost = ten_candidates[0][0]

    return {
        "d": d,
        "ds": ds,
        "const_expr": const_expr,
        "const_cost": const_cost,
        "digit_expr": digit_expr,
        "digit_cost": digit_cost,
        "ten_expr": ten_expr,
        "ten_cost": ten_cost,
        "tenpow_cache": {},
        "atoms": None,
        "table": None,
    }


def get_digit_data(d):
    with LOCK:
        data = DIGITS.get(d)
    if data is not None:
        return data

    data = build_constants(d)
    with LOCK:
        if d not in DIGITS:
            DIGITS[d] = data
            REP_CACHE[d] = {}
            TWO_CACHE[d] = {}
        return DIGITS[d]


def set_table(d, tbl):
    if tbl is None:
        return
    with LOCK:
        old = TABLES.get(d)
        if (
            old is None
            or tbl.built_cost > old.built_cost
            or (tbl.built_cost == old.built_cost and len(tbl.best) > len(old.best))
        ):
            TABLES[d] = tbl
            TWO_CACHE[d] = {}


def get_table(d, deadline=None):
    with LOCK:
        tbl = TABLES.get(d)
    if tbl is not None:
        return tbl

    if deadline is not None and time.monotonic() < deadline - 2.0:
        tbl = build_table(d, TABLE_FAST_COST, TABLE_MAX_ABS, time_limit=1.0)
        set_table(d, tbl)
        return tbl
    return None


def build_table(d, max_cost, max_abs, time_limit=None, should_stop=None):
    ds = str(d)
    deadline = time.monotonic() + time_limit if time_limit is not None else None

    best = {}
    exact = [{} for _ in range(max_cost + 1)]
    items = [[] for _ in range(max_cost + 1)]

    def add(cost, val, expr):
        if cost < 0 or cost > max_cost:
            return
        if abs(val) > max_abs:
            return
        prev = best.get(val)
        if prev is not None:
            pc, pe = prev
            if pc < cost:
                return
            if pc == cost and len(expr) >= len(pe):
                return
        best[val] = (cost, expr)
        exact[cost][val] = expr

    def check_stop():
        if deadline is not None and time.monotonic() > deadline:
            return True
        if should_stop is not None and should_stop():
            return True
        return False

    add(1, d, ds)
    add(2, 0, f"({ds}-{ds})")
    add(2, 1, f"({ds}/{ds})")
    items[1] = list(exact[1].items())

    def process_pair(va, ea, vb, eb, cost):
        # addition
        v = va + vb
        if abs(v) <= max_abs:
            add(cost, v, f"({ea}+{eb})")

        # subtraction both orders
        v = va - vb
        if abs(v) <= max_abs:
            add(cost, v, f"({ea}-{eb})")
        v = vb - va
        if abs(v) <= max_abs:
            add(cost, v, f"({eb}-{ea})")

        # multiplication
        if va == 0 or vb == 0:
            add(cost, 0, f"({ea}*{eb})")
        else:
            if abs(va) <= max_abs // abs(vb):
                v = va * vb
                if abs(v) <= max_abs:
                    add(cost, v, f"({ea}*{eb})")

        # division both orders, exact integer results only
        if vb != 0 and va % vb == 0:
            v = va // vb
            if abs(v) <= max_abs:
                add(cost, v, f"({ea}/{eb})")
        if va != 0 and vb % va == 0:
            v = vb // va
            if abs(v) <= max_abs:
                add(cost, v, f"({eb}/{ea})")

        # powers
        if -64 <= vb <= 64:
            v = limited_pow(va, vb, max_abs)
            if v is not None:
                add(cost, v, f"({ea}^{eb})")
        if -64 <= va <= 64:
            v = limited_pow(vb, va, max_abs)
            if v is not None:
                add(cost, v, f"({eb}^{ea})")

    completed = 1
    stopped = False

    for c in range(2, max_cost + 1):
        if check_stop():
            stopped = True
            break

        lit = ds * c
        val = int(lit)
        if abs(val) <= max_abs:
            add(c, val, lit)

        ops = 0
        for i in range(1, c // 2 + 1):
            j = c - i
            li = items[i]
            lj = items[j]
            if not li or not lj:
                continue

            if i == j:
                L = li
                for ai in range(len(L)):
                    va, ea = L[ai]
                    for bi in range(ai, len(L)):
                        vb, eb = L[bi]
                        ops += 1
                        if (ops & 4095) == 0 and check_stop():
                            stopped = True
                            break
                        process_pair(va, ea, vb, eb, c)
                    if stopped:
                        break
            else:
                for va, ea in li:
                    for vb, eb in lj:
                        ops += 1
                        if (ops & 4095) == 0 and check_stop():
                            stopped = True
                            break
                        process_pair(va, ea, vb, eb, c)
            if stopped:
                break

        if stopped:
            break

        items[c] = list(exact[c].items())
        completed = c

    if completed < max_cost:
        best = {v: ce for v, ce in best.items() if ce[0] <= completed}

    by_cost = [[] for _ in range(completed + 1)]
    for v, (c, e) in best.items():
        if c <= completed:
            by_cost[c].append((v, e))

    return Table(d, completed, max_abs, best, by_cost)


def sieve(n):
    bs = bytearray(b"\x01") * (n + 1)
    bs[0:2] = b"\x00\x00"
    r = int(n ** 0.5)
    for i in range(2, r + 1):
        if bs[i]:
            start = i * i
            step = i
            bs[start:n + 1:step] = b"\x00" * (((n - start) // step) + 1)
    return [i for i in range(2, n + 1) if bs[i]]


def precompute():
    global PRIMES
    try:
        for d in range(1, 10):
            get_digit_data(d)

        PRIMES = sieve(1_000_000)

        for cost in (TABLE_FAST_COST, TABLE_DEEP_COST):
            for d in range(1, 10):
                while ROUND_ACTIVE.is_set():
                    time.sleep(0.05)
                tbl = build_table(
                    d,
                    cost,
                    TABLE_MAX_ABS,
                    should_stop=lambda: ROUND_ACTIVE.is_set(),
                )
                set_table(d, tbl)
    except Exception:
        pass


def repunit_expr(value, data, limit):
    if value < 0:
        return None
    if value == 0:
        c = data["const_cost"][0] if 0 < len(data["const_cost"]) else INF
        if c < INF and c <= limit:
            return (c, data["const_expr"][0])
        return None

    d = data["d"]
    cache = REP_CACHE.setdefault(d, {})
    got = cache.get(value)
    if got is not None and got[0] <= limit:
        return got

    s = str(value)
    n = len(s)
    if n > 12 or limit < 1:
        return None

    if limit <= 18:
        C = CARRY_BOUND_SMALL
    elif limit <= 30:
        C = CARRY_BOUND_MED
    else:
        C = CARRY_BOUND_LARGE

    carries = list(range(-C, C + 1))
    digits = [int(ch) for ch in reversed(s)]
    max_a = 9 + 22 * C + 5
    offset = max_a
    width = 2 * max_a + 1

    const_cost = data["const_cost"]
    coeff_cost = []
    for k in range(1, n + 1):
        row = [INF] * width
        for idx in range(width):
            a = idx - offset
            if a == 0:
                row[idx] = 0
                continue
            aa = abs(a)
            if aa == 1:
                c = k
            else:
                repeat = aa * k
                cc = const_cost[aa] if aa < len(const_cost) else INF
                mult = k + cc if cc < INF else INF
                c = repeat if repeat < mult else mult
            if c <= limit - 1:
                row[idx] = c
        coeff_cost.append(row)

    limit_coef = limit - 1

    if n == 1:
        a = digits[0]
        if -max_a <= a <= max_a:
            c0 = coeff_cost[0][a + offset]
            if c0 < INF:
                total = c0 + 1
                if total <= limit:
                    carries_seq = [0, 0]
                    expr = build_repunit_expression(value, digits, carries_seq, data)
                    if expr is not None:
                        actual = expr_cost(expr)
                        if actual <= limit and quick_valid(expr, data["ds"]):
                            res = (actual, expr)
                            if value not in cache or actual < cache[value][0]:
                                cache[value] = res
                            return res
        return None

    dp = {}
    for c1 in carries:
        dp[(0, c1)] = 0

    parents = []

    for i in range(1, n):
        new_dp = {}
        parent = {}
        final_step = (i == n - 1)
        for (cprev, ccur), cost in dp.items():
            sprev = digits[i - 1] + 10 * ccur - cprev
            for cnext in carries:
                if final_step and cnext != 0:
                    continue
                scur = digits[i] + 10 * cnext - ccur
                a = sprev - scur
                if a < -max_a or a > max_a:
                    continue
                addc = coeff_cost[i - 1][a + offset]
                if addc >= INF:
                    continue
                nc = cost + addc
                if nc > limit_coef:
                    continue
                st = (ccur, cnext)
                old = new_dp.get(st)
                if old is None or nc < old:
                    new_dp[st] = nc
                    parent[st] = (cprev, ccur)
        dp = new_dp
        parents.append(parent)
        if not dp:
            return None

    best_total = None
    best_state = None
    for (cprev, cnext), cost in dp.items():
        if cnext != 0:
            continue
        slast = digits[n - 1] - cprev
        if slast < -max_a or slast > max_a:
            continue
        addc = coeff_cost[n - 1][slast + offset]
        if addc >= INF:
            continue
        total = cost + addc + 1
        if total <= limit and (best_total is None or total < best_total):
            best_total = total
            best_state = (cprev, cnext)

    if best_state is None:
        return None

    states = [best_state]
    st = best_state
    for idx in range(len(parents) - 1, -1, -1):
        p = parents[idx].get(st)
        if p is None:
            return None
        states.append(p)
        st = p
    states.reverse()

    carries_seq = [0] + [x[1] for x in states]
    expr = build_repunit_expression(value, digits, carries_seq, data)
    if expr is None:
        return None

    actual = expr_cost(expr)
    if actual > limit or not quick_valid(expr, data["ds"]):
        return None

    res = (actual, expr)
    if value not in cache or actual < cache[value][0]:
        cache[value] = res
    return res


def build_repunit_expression(value, digits, carries, data):
    d = data["d"]
    ds = data["ds"]
    const_cost = data["const_cost"]
    const_expr = data["const_expr"]
    n = len(digits)

    svals = []
    for i in range(n):
        svals.append(digits[i] + 10 * carries[i + 1] - carries[i])

    pos_terms = []
    neg_terms = []

    for k in range(1, n + 1):
        a = svals[k - 1] - (svals[k] if k < n else 0)
        if a == 0:
            continue
        sign = 1 if a > 0 else -1
        aa = abs(a)
        lit = ds * k

        if aa == 1:
            term = lit
            if sign > 0:
                pos_terms.append(term)
            else:
                neg_terms.append(term)
            continue

        repeat_cost = aa * k
        cc = const_cost[aa] if aa < len(const_cost) else INF
        if cc < INF and k + cc <= repeat_cost and aa in const_expr:
            term = f"{lit}*({const_expr[aa]})"
            if sign > 0:
                pos_terms.append(term)
            else:
                neg_terms.append(term)
        else:
            if sign > 0:
                pos_terms.extend([lit] * aa)
            else:
                neg_terms.extend([lit] * aa)

    if not pos_terms:
        return None

    sum_expr = pos_terms[0]
    for t in pos_terms[1:]:
        sum_expr += "+" + t
    for t in neg_terms:
        sum_expr += "-" + t

    return f"({sum_expr})/{ds}"


def ten_pow_expr(k, data):
    cache = data["tenpow_cache"]
    if k in cache:
        return cache[k]

    if k == 0:
        c = data["const_cost"][1] if 1 < len(data["const_cost"]) else INF
        if c < INF:
            res = (c, data["const_expr"][1])
        else:
            res = None
        cache[k] = res
        return res

    if k == 1:
        res = (data["ten_cost"], data["ten_expr"])
        cache[k] = res
        return res

    cc = data["const_cost"]
    ce = data["const_expr"]
    if k >= len(cc) or cc[k] >= INF:
        cache[k] = None
        return None

    cost = data["ten_cost"] + cc[k]
    expr = f"({data['ten_expr']}^({ce[k]}))"
    res = (cost, expr)
    cache[k] = res
    return res


def get_subexpr(x, data, limit, allow_repunit=True, max_rep_digits=6):
    if x < 0 or limit <= 0:
        return None

    best = None

    def upd(cost, expr):
        nonlocal best
        if cost <= limit and (best is None or cost < best[0] or (cost == best[0] and len(expr) < len(best[1]))):
            best = (cost, expr)

    if x == 0:
        if 0 < len(data["const_cost"]) and data["const_cost"][0] < INF:
            upd(data["const_cost"][0], data["const_expr"][0])
        return best

    tbl = data.get("table")
    if tbl is not None:
        ent = tbl.best.get(x)
        if ent is not None and ent[0] <= limit:
            upd(ent[0], ent[1])

    s = str(x)
    if s == data["ds"] * len(s) and len(s) <= limit:
        upd(len(s), data["ds"] * len(s))

    if x < len(data["const_cost"]) and data["const_cost"][x] < INF:
        upd(data["const_cost"][x], data["const_expr"][x])

    if allow_repunit and len(s) <= max_rep_digits:
        r = repunit_expr(x, data, limit)
        if r is not None and r[0] <= limit:
            upd(r[0], r[1])

    return best


def table_two_term(target, data, limit, deadline=None):
    if limit <= 1:
        return None

    d = data["d"]
    cache = TWO_CACHE.setdefault(d, {})
    got = cache.get(target)
    if got is not None and got[0] <= limit:
        return got

    tbl = data.get("table")
    if tbl is None or tbl.built_cost < 1:
        return None

    best_cost = limit + 1
    best_expr = None
    completed = True
    ops = 0

    def consider(expr, cost):
        nonlocal best_cost, best_expr
        if cost < best_cost and len(expr) <= MAX_EXPR_LEN:
            best_cost = cost
            best_expr = expr

    max_c = min(tbl.built_cost, limit - 1)
    for cx in range(1, max_c + 1):
        if cx + 1 >= best_cost:
            break
        for x, ex in tbl.by_cost[cx]:
            ops += 1
            if (ops & 2047) == 0:
                if deadline is not None and time.monotonic() > deadline:
                    completed = False
                    break
                if best_cost <= 2:
                    break

            # addition: target = x + y
            y = target - x
            ent = tbl.best.get(y)
            if ent is not None:
                cy, ey = ent
                cost = cx + cy
                if cost < best_cost:
                    consider(f"({ex})+({ey})", cost)

            # subtraction: target = x - y
            y = x - target
            ent = tbl.best.get(y)
            if ent is not None:
                cy, ey = ent
                cost = cx + cy
                if cost < best_cost:
                    consider(f"({ex})-({ey})", cost)

            # subtraction: target = y - x
            y = target + x
            ent = tbl.best.get(y)
            if ent is not None:
                cy, ey = ent
                cost = cx + cy
                if cost < best_cost:
                    consider(f"({ey})-({ex})", cost)

            # multiplication: target = x * y
            if x != 0 and target % x == 0:
                y = target // x
                ent = tbl.best.get(y)
                if ent is not None:
                    cy, ey = ent
                    cost = cx + cy
                    if cost < best_cost:
                        consider(f"({ex}*{ey})", cost)

            # division: target = x / y
            if target != 0 and x % target == 0:
                y = x // target
                if y != 0:
                    ent = tbl.best.get(y)
                    if ent is not None:
                        cy, ey = ent
                        cost = cx + cy
                        if cost < best_cost:
                            consider(f"({ex})/({ey})", cost)

            # division: target = y / x
            if x != 0:
                y = target * x
                if abs(y) <= tbl.max_abs:
                    ent = tbl.best.get(y)
                    if ent is not None:
                        cy, ey = ent
                        cost = cx + cy
                        if cost < best_cost:
                            consider(f"({ey})/({ex})", cost)

        if best_cost <= 2:
            break
        if not completed:
            break

    if best_expr is not None and quick_valid(best_expr, data["ds"]):
        res = (best_cost, best_expr)
        if completed:
            old = cache.get(target)
            if old is None or res[0] < old[0]:
                cache[target] = res
        return res

    return None


def factor_pairs(n, deadline=None):
    pairs = []

    if PRIMES:
        temp = n
        factors = []
        for p in PRIMES:
            if p * p > temp:
                break
            if deadline is not None and time.monotonic() > deadline:
                return pairs
            if temp % p == 0:
                cnt = 0
                while temp % p == 0:
                    temp //= p
                    cnt += 1
                factors.append((p, cnt))
        if temp > 1:
            factors.append((temp, 1))

        divs = [1]
        for p, cnt in factors:
            new = []
            mul = 1
            for _ in range(cnt + 1):
                for d0 in divs:
                    new.append(d0 * mul)
                mul *= p
            divs = new

        seen = set()
        for d0 in divs:
            if d0 > 1 and d0 * d0 <= n and n % d0 == 0:
                q = n // d0
                if q > 1 and (d0, q) not in seen:
                    pairs.append((d0, q))
                    seen.add((d0, q))
        return pairs

    if n % 2 == 0:
        pairs.append((2, n // 2))
    p = 3
    ops = 0
    while p * p <= n:
        ops += 1
        if (ops & 8191) == 0 and deadline is not None and time.monotonic() > deadline:
            break
        if n % p == 0:
            pairs.append((p, n // p))
        p += 2

    return pairs


def get_atoms(data):
    if data["atoms"] is not None:
        return data["atoms"]

    d = data["d"]
    ds = data["ds"]
    atoms = {}

    def put(val, cost, expr):
        old = atoms.get(val)
        if old is None or cost < old[0] or (cost == old[0] and len(expr) < len(old[1])):
            atoms[val] = (cost, expr)

    # literals
    for l in range(1, 13):
        lit = ds * l
        val = int(lit)
        put(val, l, lit)

    # powers of d
    for e in range(1, 65):
        val = limited_pow(d, e, 10 ** 15)
        if val is None:
            if d > 1:
                break
            continue
        if e == 1:
            put(val, 1, ds)
        else:
            if e < len(data["const_cost"]) and data["const_cost"][e] < INF:
                cost = 1 + data["const_cost"][e]
                expr = f"({ds}^({data['const_expr'][e]}))"
                put(val, cost, expr)

    # powers of 10
    for k in range(1, 13):
        tp = ten_pow_expr(k, data)
        if tp is not None:
            put(10 ** k, tp[0], tp[1])

    data["atoms"] = [(v, c, e) for v, (c, e) in atoms.items()]
    return data["atoms"]


def fallback_expr(T, data):
    s = str(T)

    def build_with(digit_expr, ten_expr):
        expr = digit_expr[int(s[0])]
        for ch in s[1:]:
            a = int(ch)
            if a == 0:
                expr = f"({expr}*({ten_expr}))"
            else:
                expr = f"({expr}*({ten_expr})+{digit_expr[a]})"
        return expr

    e = build_with(data["digit_expr"], data["ten_expr"])
    if len(e) <= MAX_EXPR_LEN and quick_valid(e, data["ds"]):
        return e

    compact_digits, compact_ten = generic_constants(data["d"], False)
    e = build_with(compact_digits, compact_ten)
    if len(e) <= MAX_EXPR_LEN and quick_valid(e, data["ds"]):
        return e

    # Absolute last resort: syntactically valid but probably wrong.
    return data["ds"]


def try_decimal_splits(T, data, limit, deadline):
    best = None

    def upd(cost, expr):
        nonlocal best
        if cost < limit and (best is None or cost < best[0] or (cost == best[0] and len(expr) < len(best[1]))):
            best = (cost, expr)

    s = str(T)
    n = len(s)
    p10 = 1
    powers = [1]
    for _ in range(n):
        p10 *= 10
        powers.append(p10)

    # Prefer balanced splits, but try all if time permits.
    order = []
    mid = n // 2
    for k in range(1, n):
        order.append((abs(k - mid), k))
    order.sort()

    for _, k in order:
        if deadline is not None and time.monotonic() > deadline:
            break

        ten = ten_pow_expr(k, data)
        if ten is None or ten[0] >= limit:
            continue
        ten_cost, ten_expr = ten
        p = powers[k]

        high = T // p
        low = T % p

        # Normal: high * 10^k + low
        rem = limit - ten_cost
        if low == 0:
            if high == 1:
                upd(ten_cost, ten_expr)
            else:
                he = get_subexpr(high, data, rem, True, 6)
                if he is not None:
                    cost = he[0] + ten_cost
                    if cost < limit:
                        upd(cost, f"({he[1]})*({ten_expr})")
        else:
            if high == 1:
                le = get_subexpr(low, data, rem, True, 6)
                if le is not None:
                    cost = ten_cost + le[0]
                    if cost < limit:
                        upd(cost, f"({ten_expr})+({le[1]})")
            else:
                he = get_subexpr(high, data, rem, True, 6)
                if he is not None:
                    le = get_subexpr(low, data, rem - he[0], True, 6)
                    if le is not None:
                        cost = he[0] + ten_cost + le[0]
                        if cost < limit:
                            upd(cost, f"({he[1]})*({ten_expr})+({le[1]})")

            # Balanced: (high+1)*10^k - (10^k-low)
            low2 = p - low
            high2 = high + 1
            if low2 > 0:
                he = get_subexpr(high2, data, rem, True, 6)
                if he is not None:
                    le = get_subexpr(low2, data, rem - he[0], True, 6)
                    if le is not None:
                        cost = he[0] + ten_cost + le[0]
                        if cost < limit:
                            upd(cost, f"({he[1]})*({ten_expr})-({le[1]})")

    return best


def try_atoms(T, data, limit, deadline):
    best = None

    def upd(cost, expr):
        nonlocal best
        if cost < limit and (best is None or cost < best[0] or (cost == best[0] and len(expr) < len(best[1]))):
            best = (cost, expr)

    atoms = get_atoms(data)
    for val, cost, expr in atoms:
        if deadline is not None and time.monotonic() > deadline:
            break
        if cost >= limit:
            continue

        r = T - val
        if r == 0:
            upd(cost, expr)
            continue

        rem = limit - cost
        if r > 0:
            re = get_subexpr(r, data, rem, True, 6)
            if re is not None:
                c = cost + re[0]
                if c < limit:
                    upd(c, f"({expr})+({re[1]})")
        else:
            re = get_subexpr(-r, data, rem, True, 6)
            if re is not None:
                c = cost + re[0]
                if c < limit:
                    upd(c, f"({expr})-({re[1]})")

    return best


def try_factors(T, data, limit, deadline):
    best = None

    def upd(cost, expr):
        nonlocal best
        if cost < limit and (best is None or cost < best[0] or (cost == best[0] and len(expr) < len(best[1]))):
            best = (cost, expr)

    pairs = factor_pairs(T, deadline)
    pairs.sort(key=lambda x: x[0])
    if len(pairs) > 200:
        pairs = pairs[:200]

    for a, b in pairs:
        if deadline is not None and time.monotonic() > deadline:
            break
        if a <= 1 or b <= 1:
            continue

        ea = get_subexpr(a, data, limit - 1, True, 6)
        if ea is None:
            continue
        eb = get_subexpr(b, data, limit - ea[0], True, 6)
        if eb is None:
            continue

        cost = ea[0] + eb[0]
        if cost < limit:
            upd(cost, f"({ea[1]})*({eb[1]})")

    return best


def try_perfect_power(T, data, limit, deadline):
    best = None

    def upd(cost, expr):
        nonlocal best
        if cost < limit and (best is None or cost < best[0] or (cost == best[0] and len(expr) < len(best[1]))):
            best = (cost, expr)

    # Small exponent perfect powers.
    for e in range(2, 65):
        if deadline is not None and time.monotonic() > deadline:
            break

        if e >= len(data["const_cost"]) or data["const_cost"][e] >= INF:
            continue
        exp_cost = data["const_cost"][e]
        if exp_cost >= limit:
            continue

        # Float approximation with integer correction is adequate for T <= 1e12.
        approx = int(round(T ** (1.0 / e)))
        if approx < 2:
            approx = 2

        for r in (approx - 2, approx - 1, approx, approx + 1, approx + 2):
            if r < 2:
                continue
            v = r ** e
            if v == T:
                be = get_subexpr(r, data, limit - exp_cost, True, 6)
                if be is not None:
                    cost = be[0] + exp_cost
                    if cost < limit:
                        upd(cost, f"({be[1]}^({data['const_expr'][e]}))")
                break

    return best


def solve_target(T, data, deadline, penalty):
    ds = data["ds"]
    best_expr = None
    best_cost = penalty + 1

    def consider(expr, cost=None):
        nonlocal best_expr, best_cost
        if expr is None:
            return
        if cost is None:
            cost = expr_cost(expr)
        if cost <= penalty and cost < best_cost and quick_valid(expr, ds):
            best_expr = expr
            best_cost = cost

    # Direct literal.
    s = str(T)
    if s == ds * len(s):
        consider(ds * len(s), len(s))

    # Direct table.
    tbl = data.get("table")
    if tbl is not None:
        ent = tbl.best.get(T)
        if ent is not None:
            consider(ent[1], ent[0])

    # Repunit/carry construction.
    if time.monotonic() < deadline - 0.3:
        r = repunit_expr(T, data, min(best_cost - 1, penalty))
        if r is not None:
            consider(r[1], r[0])

    # Two-term table search.
    if time.monotonic() < deadline - 0.3 and best_cost > 2:
        r = table_two_term(T, data, min(best_cost - 1, penalty), deadline - 0.15)
        if r is not None:
            consider(r[1], r[0])

    # Perfect powers.
    if time.monotonic() < deadline - 0.3 and best_cost > 2:
        r = try_perfect_power(T, data, min(best_cost, penalty + 1), deadline - 0.15)
        if r is not None:
            consider(r[1], r[0])

    # Factors.
    if time.monotonic() < deadline - 0.5 and best_cost > 2:
        r = try_factors(T, data, min(best_cost, penalty + 1), deadline - 0.2)
        if r is not None:
            consider(r[1], r[0])

    # Decimal splits.
    if time.monotonic() < deadline - 0.5 and best_cost > 2:
        r = try_decimal_splits(T, data, min(best_cost, penalty + 1), deadline - 0.2)
        if r is not None:
            consider(r[1], r[0])

    # Large atom offsets.
    if time.monotonic() < deadline - 0.3 and best_cost > 2:
        r = try_atoms(T, data, min(best_cost, penalty + 1), deadline - 0.1)
        if r is not None:
            consider(r[1], r[0])

    if best_expr is not None:
        return best_expr

    return fallback_expr(T, data)


def solve_round(round_num, d, targets, sock):
    deadline = time.monotonic() + ROUND_TIME_BUDGET
    ROUND_ACTIVE.set()
    try:
        data = get_digit_data(d)
        tbl = get_table(d, deadline)
        data["table"] = tbl

        for i, T in enumerate(targets):
            penalty = 3 * len(str(T))
            remaining = deadline - time.monotonic()

            if remaining < 0.35:
                expr = fallback_expr(T, data)
            else:
                try:
                    expr = solve_target(T, data, deadline, penalty)
                except Exception:
                    expr = fallback_expr(T, data)

            if not quick_valid(expr, data["ds"]):
                try:
                    expr = fallback_expr(T, data)
                except Exception:
                    expr = data["ds"]

            if not quick_valid(expr, data["ds"]):
                expr = data["ds"]

            line = f"EXPR {round_num} {i} {expr}\n"
            sock.sendall(line.encode("ascii"))
    finally:
        ROUND_ACTIVE.clear()


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(1)

    try:
        sock = socket.create_connection((HOST, PORT))
    except Exception:
        sys.exit(1)

    sock.sendall((botname + "\n").encode("ascii"))

    t = threading.Thread(target=precompute, daemon=True)
    t.start()

    sockfile = sock.makefile("r", newline="\n", encoding="ascii")

    while True:
        line = sockfile.readline()
        if not line:
            break
        line = line.rstrip("\n")

        if line.startswith("ROUND "):
            parts = line.split()
            if len(parts) != 4:
                continue
            round_num = int(parts[1])
            d = int(parts[2])
            n = int(parts[3])

            targets = []
            ok = True
            for _ in range(n):
                tline = sockfile.readline()
                if not tline:
                    ok = False
                    break
                tparts = tline.rstrip("\n").split()
                if len(tparts) != 3:
                    ok = False
                    break
                targets.append(int(tparts[2]))

            if not ok:
                break

            solve_round(round_num, d, targets, sock)

        elif line.startswith("TOURNAMENT_END"):
            break
        else:
            # OK, INVALID, END_ROUND
            continue

    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
