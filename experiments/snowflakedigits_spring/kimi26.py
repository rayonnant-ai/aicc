# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
import os, sys, socket, threading, time, math
from fractions import Fraction

BOTNAME = os.environ.get('BOTNAME', '')
if not BOTNAME:
    sys.exit(1)

sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.connect(('localhost', 7474))
sock.sendall((BOTNAME + '\n').encode())

def recv_line():
    buf = b''
    while True:
        ch = sock.recv(1)
        if not ch:
            return None
        if ch == b'\n':
            return buf.decode()
        buf += ch

def send_line(s):
    sock.sendall((s + '\n').encode())

def integer_kth_root(n, k):
    if n < 0:
        if k % 2 == 0:
            return None
        r = integer_kth_root(-n, k)
        return -r if r is not None else None
    if n == 0:
        return 0
    if k == 1:
        return n
    x = int(round(n ** (1.0 / k)))
    while pow(x + 1, k) <= n:
        x += 1
    while x > 0 and pow(x, k) > n:
        x -= 1
    if pow(x, k) == n:
        return x
    return None

def get_divisors(n):
    n = abs(n)
    factors = {}
    d = 2
    while d * d <= n:
        while n % d == 0:
            factors[d] = factors.get(d, 0) + 1
            n //= d
        d += 1 if d == 2 else 2
        if d * d > n:
            break
    if n > 1:
        factors[n] = 1
    divs = [1]
    for p, e in factors.items():
        new_divs = []
        pe = 1
        for _ in range(e + 1):
            for d0 in divs:
                new_divs.append(d0 * pe)
            pe *= p
        divs = new_divs
    return divs

def build_best(d, max_cost_limit, time_limit):
    start = time.time()
    max_n = 10 ** 12
    max_d = 100
    best = {}
    by_cost = [dict() for _ in range(max_cost_limit + 1)]

    for k in range(1, max_cost_limit + 1):
        s = str(d) * k
        v = Fraction(int(s))
        best[v] = (k, s)
        by_cost[k][v] = s

    def add(cost, v, expr):
        if v not in best or cost < best[v][0]:
            best[v] = (cost, expr)
            by_cost[cost][v] = expr

    for total in range(2, max_cost_limit + 1):
        if time.time() - start > time_limit:
            break
        half = total // 2
        for c1 in range(1, half + 1):
            c2 = total - c1
            d1 = by_cost[c1]
            d2 = by_cost[c2]
            if not d1 or not d2:
                continue
            same = (c1 == c2)
            for v1, e1 in d1.items():
                for v2, e2 in d2.items():
                    v = v1 + v2
                    if abs(v.numerator) <= max_n and (v.denominator == 1 or abs(v.denominator) <= max_d):
                        add(total, v, f"({e1}+{e2})")
                    v = v1 - v2
                    if abs(v.numerator) <= max_n and (v.denominator == 1 or abs(v.denominator) <= max_d):
                        add(total, v, f"({e1}-{e2})")
                    v = v1 * v2
                    if abs(v.numerator) <= max_n and (v.denominator == 1 or abs(v.denominator) <= max_d):
                        add(total, v, f"({e1}*{e2})")
                    if v2 != 0:
                        v = v1 / v2
                        if abs(v.numerator) <= max_n and (v.denominator == 1 or abs(v.denominator) <= max_d):
                            add(total, v, f"({e1}/{e2})")
                    if v2.denominator == 1:
                        e = v2.numerator
                        if -64 <= e <= 64 and not (v1 == 0 and e < 0):
                            try:
                                if e >= 0:
                                    num = pow(v1.numerator, e)
                                    den = pow(v1.denominator, e)
                                else:
                                    num = pow(v1.denominator, -e)
                                    den = pow(v1.numerator, -e)
                                if abs(num) <= max_n and abs(den) <= max_d:
                                    v = Fraction(num, den)
                                    if abs(v.numerator) <= max_n and (v.denominator == 1 or abs(v.denominator) <= max_d):
                                        add(total, v, f"({e1}^{e2})")
                            except OverflowError:
                                pass
                    if not same:
                        v = v2 - v1
                        if abs(v.numerator) <= max_n and (v.denominator == 1 or abs(v.denominator) <= max_d):
                            add(total, v, f"({e2}-{e1})")
                        if v1 != 0:
                            v = v2 / v1
                            if abs(v.numerator) <= max_n and (v.denominator == 1 or abs(v.denominator) <= max_d):
                                add(total, v, f"({e2}/{e1})")
                        if v1.denominator == 1:
                            e = v1.numerator
                            if -64 <= e <= 64 and not (v2 == 0 and e < 0):
                                try:
                                    if e >= 0:
                                        num = pow(v2.numerator, e)
                                        den = pow(v2.denominator, e)
                                    else:
                                        num = pow(v2.denominator, -e)
                                        den = pow(v2.numerator, -e)
                                    if abs(num) <= max_n and abs(den) <= max_d:
                                        v = Fraction(num, den)
                                        if abs(v.numerator) <= max_n and (v.denominator == 1 or abs(v.denominator) <= max_d):
                                            add(total, v, f"({e2}^{e1})")
                                except OverflowError:
                                    pass
    return best

def search_expr(T, best, max_cost):
    T_frac = Fraction(T)
    if T_frac in best and best[T_frac][0] <= max_cost:
        return best[T_frac][1], best[T_frac][0]

    best_cost = None
    best_expr = None
    items = list(best.items())

    for v1, (c1, e1) in items:
        if c1 >= max_cost:
            continue
        rem = max_cost - c1

        v2 = T_frac - v1
        if v2 in best:
            c2, e2 = best[v2]
            if c2 <= rem:
                c = c1 + c2
                if best_cost is None or c < best_cost:
                    best_cost = c
                    best_expr = f"({e1}+{e2})"

        v2 = v1 - T_frac
        if v2 in best:
            c2, e2 = best[v2]
            if c2 <= rem:
                c = c1 + c2
                if best_cost is None or c < best_cost:
                    best_cost = c
                    best_expr = f"({e1}-{e2})"

        v2 = T_frac + v1
        if v2 in best:
            c2, e2 = best[v2]
            if c2 <= rem:
                c = c1 + c2
                if best_cost is None or c < best_cost:
                    best_cost = c
                    best_expr = f"({e2}-{e1})"

        if v1 != 0:
            v2 = T_frac / v1
            if v2 in best:
                c2, e2 = best[v2]
                if c2 <= rem:
                    c = c1 + c2
                    if best_cost is None or c < best_cost:
                        best_cost = c
                        best_expr = f"({e1}*{e2})"

        if T_frac != 0:
            v2 = v1 / T_frac
            if v2 in best:
                c2, e2 = best[v2]
                if c2 <= rem:
                    c = c1 + c2
                    if best_cost is None or c < best_cost:
                        best_cost = c
                        best_expr = f"({e1}/{e2})"

        if v1 != 0:
            v2 = T_frac * v1
            if v2 in best:
                c2, e2 = best[v2]
                if c2 <= rem:
                    c = c1 + c2
                    if best_cost is None or c < best_cost:
                        best_cost = c
                        best_expr = f"({e2}/{e1})"

    divs = get_divisors(T)
    for a in divs:
        b = T // a
        a_frac = Fraction(a)
        b_frac = Fraction(b)
        if a_frac in best and b_frac in best:
            c = best[a_frac][0] + best[b_frac][0]
            if c <= max_cost and (best_cost is None or c < best_cost):
                best_cost = c
                best_expr = f"({best[a_frac][1]}*{best[b_frac][1]})"

    for e in range(2, 65):
        e_frac = Fraction(e)
        if e_frac not in best:
            continue
        c_e = best[e_frac][0]
        if c_e >= max_cost:
            continue
        a = integer_kth_root(T, e)
        if a is not None:
            a_frac = Fraction(a)
            if a_frac in best:
                c = best[a_frac][0] + c_e
                if c <= max_cost and (best_cost is None or c < best_cost):
                    best_cost = c
                    best_expr = f"({best[a_frac][1]}^{best[e_frac][1]})"

    for a in range(2, 65):
        a_frac = Fraction(a)
        if a_frac not in best:
            continue
        c_a = best[a_frac][0]
        if c_a >= max_cost:
            continue
        e = integer_kth_root(T, a)
        if e is not None:
            e_frac = Fraction(e)
            if e_frac in best:
                c = c_a + best[e_frac][0]
                if c <= max_cost and (best_cost is None or c < best_cost):
                    best_cost = c
                    best_expr = f"({best[a_frac][1]}^{best[e_frac][1]})"

    if best_expr:
        return best_expr, best_cost
    return None, None

def fallback_expr(d, T):
    s = str(T)
    def digit_expr(n):
        if n == 0:
            return f"({d}-{d})"
        return "(" + "+".join([str(d)] * n) + ")/" + str(d)
    expr = digit_expr(int(s[0]))
    for ch in s[1:]:
        expr = f"({expr}*({d}{d}-{d})/{d}+{digit_expr(int(ch))})"
    return expr

precomputed = {}
precompute_lock = threading.Lock()

def precompute_digit(d):
    with precompute_lock:
        if d in precomputed:
            return
    best = build_best(d, 14, 25.0)
    with precompute_lock:
        precomputed[d] = best

threading.Thread(target=lambda: [precompute_digit(d) for d in range(1, 10)], daemon=True).start()

while True:
    line = recv_line()
    if line is None:
        break
    if line.startswith('ROUND'):
        parts = line.split()
        round_num = int(parts[1])
        d = int(parts[2])
        n = int(parts[3])
        targets = []
        for _ in range(n):
            tline = recv_line()
            targets.append(int(tline.split()[2]))

        precompute_digit(d)
        with precompute_lock:
            best = precomputed[d]

        expressions = []
        has_correct = False
        fallback_used = False

        for i, T in enumerate(targets):
            penalty = 3 * len(str(T))
            expr = None
            if penalty > 1:
                expr, _ = search_expr(T, best, penalty - 1)
            if expr:
                expressions.append(expr)
                has_correct = True
            else:
                if not has_correct and not fallback_used:
                    expressions.append(fallback_expr(d, T))
                    has_correct = True
                    fallback_used = True
                else:
                    expressions.append(str(d))

        for i, expr in enumerate(expressions):
            send_line(f"EXPR {round_num} {i} {expr}")
    elif line.startswith('OK') or line.startswith('INVALID'):
        continue
    elif line.startswith('END_ROUND'):
        continue
    elif line.startswith('TOURNAMENT_END'):
        break

sock.close()
sys.exit(0)
