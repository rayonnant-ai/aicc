# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
import os
import sys
import socket
import threading
import time
from fractions import Fraction

# bot author: GPT-4o

MAX_COST = 6          # maximum cost for BFS precomputation
MAX_LITERAL_LEN = 12  # maximum length of literals (concatenated digits)
MAX_TOTAL_COST = 35   # maximum cost we will try to achieve (penalty - 1 for 12-digit targets)
SIZE_LIMIT = 10**60   # numerator/denominator limit

precomputed = {}      # digit -> (all_exprs, int_exprs)
precompute_lock = threading.Lock()
precompute_done = set()

def precompute_digit(d, max_cost=MAX_COST):
    """Return (all_exprs, int_exprs) for digit d.
    all_exprs: dict mapping Fraction -> (cost, expr_str) for all expressions up to max_cost plus literals up to MAX_LITERAL_LEN.
    int_exprs: dict mapping int -> (cost, expr_str) for integers in [-64, 64] that are in all_exprs.
    """
    # cost_buckets[c] = list of (value, expr) with minimal cost exactly c
    cost_buckets = [[] for _ in range(max_cost + 1)]
    best = {}  # value -> (cost, expr)

    # literals of length 1..max_cost
    for l in range(1, max_cost + 1):
        lit = str(d) * l
        val = Fraction(int(lit))
        if val not in best or best[val][0] > l:
            best[val] = (l, lit)
            cost_buckets[l].append((val, lit))

    # helper to try adding a new expression
    def try_add(val, expr, cost):
        if abs(val.numerator) > SIZE_LIMIT or abs(val.denominator) > SIZE_LIMIT:
            return
        if len(expr) > 500:
            return
        if val not in best or best[val][0] > cost:
            best[val] = (cost, expr)
            cost_buckets[cost].append((val, expr))

    # generate expressions for costs 2..max_cost
    for c in range(2, max_cost + 1):
        # literal of length c (already added above, but keep for completeness)
        # binary operations
        for c1 in range(1, c):
            c2 = c - c1
            for v1, e1 in cost_buckets[c1]:
                for v2, e2 in cost_buckets[c2]:
                    # addition
                    try_add(v1 + v2, f"({e1})+({e2})", c)
                    # subtraction
                    try_add(v1 - v2, f"({e1})-({e2})", c)
                    # multiplication
                    try_add(v1 * v2, f"({e1})*({e2})", c)
                    # division
                    if v2 != 0:
                        try_add(v1 / v2, f"({e1})/({e2})", c)
                    # power
                    if v2.denominator == 1:
                        exp = v2.numerator
                        if -64 <= exp <= 64:
                            if not (v1 == 0 and exp <= 0):
                                try_add(v1 ** exp, f"({e1})^({e2})", c)

    # add longer literals (length max_cost+1 .. MAX_LITERAL_LEN)
    for l in range(max_cost + 1, MAX_LITERAL_LEN + 1):
        lit = str(d) * l
        val = Fraction(int(lit))
        if val not in best or best[val][0] > l:
            best[val] = (l, lit)

    # build int_exprs for exponents
    int_exprs = {}
    for val, (cost, expr) in best.items():
        if val.denominator == 1:
            i = val.numerator
            if -64 <= i <= 64:
                if i not in int_exprs or cost < int_exprs[i][0]:
                    int_exprs[i] = (cost, expr)

    return best, int_exprs

def precompute_all():
    for d in range(1, 10):
        best, int_exprs = precompute_digit(d)
        with precompute_lock:
            precomputed[d] = (best, int_exprs)
            precompute_done.add(d)

def find_expression(target, all_exprs, int_exprs, max_cost):
    """Return an expression string for target with cost <= max_cost, or None."""
    target_frac = Fraction(target)
    # direct hit
    if target_frac in all_exprs:
        c, e = all_exprs[target_frac]
        if c <= max_cost:
            return e

    best_expr = None
    best_cost = max_cost + 1

    # prepare list of (value, cost, expr) for all expressions with cost <= max_cost
    items = [(v, c, e) for v, (c, e) in all_exprs.items() if c <= max_cost]

    # meet-in-the-middle: combine two expressions
    for v1, c1, e1 in items:
        if c1 >= best_cost:
            continue
        # addition: v1 + v2 = target
        v2 = target_frac - v1
        if v2 in all_exprs:
            c2, e2 = all_exprs[v2]
            if c1 + c2 <= max_cost and c1 + c2 < best_cost:
                best_cost = c1 + c2
                best_expr = f"({e1})+({e2})"
        # subtraction: v1 - v2 = target
        v2 = v1 - target_frac
        if v2 in all_exprs:
            c2, e2 = all_exprs[v2]
            if c1 + c2 <= max_cost and c1 + c2 < best_cost:
                best_cost = c1 + c2
                best_expr = f"({e1})-({e2})"
        # subtraction: v2 - v1 = target
        v2 = target_frac + v1
        if v2 in all_exprs:
            c2, e2 = all_exprs[v2]
            if c1 + c2 <= max_cost and c1 + c2 < best_cost:
                best_cost = c1 + c2
                best_expr = f"({e2})-({e1})"
        # multiplication
        if v1 != 0:
            if target_frac % v1 == 0:
                v2 = target_frac / v1
                if v2 in all_exprs:
                    c2, e2 = all_exprs[v2]
                    if c1 + c2 <= max_cost and c1 + c2 < best_cost:
                        best_cost = c1 + c2
                        best_expr = f"({e1})*({e2})"
            # division: v1 / v2 = target
            if target_frac != 0:
                if v1 % target_frac == 0:
                    v2 = v1 / target_frac
                    if v2 in all_exprs:
                        c2, e2 = all_exprs[v2]
                        if c1 + c2 <= max_cost and c1 + c2 < best_cost:
                            best_cost = c1 + c2
                            best_expr = f"({e1})/({e2})"
            # division: v2 / v1 = target
            v2 = target_frac * v1
            if v2 in all_exprs:
                c2, e2 = all_exprs[v2]
                if c1 + c2 <= max_cost and c1 + c2 < best_cost:
                    best_cost = c1 + c2
                    best_expr = f"({e2})/({e1})"

    # perfect power check: target = base^exp
    for exp, (c_exp, e_exp) in int_exprs.items():
        if exp <= 1:
            continue
        # compute integer exp-th root of target
        # target is positive integer
        cand = int(round(target ** (1.0 / exp)))
        for base in (cand - 1, cand, cand + 1):
            if base <= 0:
                continue
            if base ** exp == target:
                base_frac = Fraction(base)
                if base_frac in all_exprs:
                    c_base, e_base = all_exprs[base_frac]
                    total_cost = c_base + c_exp
                    if total_cost <= max_cost and total_cost < best_cost:
                        best_cost = total_cost
                        best_expr = f"({e_base})^({e_exp})"

    return best_expr

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())

    # start background precomputation
    precompute_thread = threading.Thread(target=precompute_all, daemon=True)
    precompute_thread.start()

    rfile = sock.makefile('r', encoding='ascii')

    while True:
        line = rfile.readline()
        if not line:
            break
        line = line.rstrip('\n')
        if line.startswith('ROUND'):
            parts = line.split()
            round_num = int(parts[1])
            d = int(parts[2])
            n = int(parts[3])
            targets = []
            for _ in range(n):
                target_line = rfile.readline().strip()
                _, _, val = target_line.split()
                targets.append(int(val))

            # wait for precomputation for this digit
            while d not in precomputed:
                time.sleep(0.01)
            all_exprs, int_exprs = precomputed[d]

            for i, target in enumerate(targets):
                penalty = 3 * len(str(target))
                max_cost = penalty - 1
                expr = find_expression(target, all_exprs, int_exprs, max_cost)
                if expr is None:
                    # fallback: any valid expression (will be wrong, incur penalty)
                    expr = str(d)
                sock.sendall(f"EXPR {round_num} {i} {expr}\n".encode())

            # read round result
            result_line = rfile.readline().strip()
            # read END_ROUND
            end_line = rfile.readline().strip()
        elif line == 'TOURNAMENT_END':
            break

    sock.close()

if __name__ == '__main__':
    main()
