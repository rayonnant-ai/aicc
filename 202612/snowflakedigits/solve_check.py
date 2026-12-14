"""Solvability check for SnowflakeDigits (run before freezing the prompt).

Per round:
  1. Exact lower bounds. Enumerate every value any expression with at most
     K_EXACT copies of d can take, under the server's real rules (exact
     rationals, |numerator| and denominator <= 10^60, integer exponents in
     [-64, 64], no division by zero). The enumeration keeps every reachable
     value at its cheapest cost, which is complete: swapping a subexpression
     for a cheaper one with the same value never breaks a rule, because the
     rules depend only on values. A target not reached needs at least
     K_EXACT + 1 digits.
  2. Reference: refsolver with a 7-digit table (what refbot runs).
  3. Strong: refsolver with an 8-digit table, a wider beam and deeper search,
     no time limit.
Every expression is re-scored by server.score_expression.

Usage: python3 solve_check.py [K_EXACT] > solve_check.out
"""
import sys
import time
from fractions import Fraction as F

import server
from refsolver import Solver

CAP = server.VALUE_CAP


def exact_levels(d, K, log):
    """levels[k] = set of values whose cheapest expression has exactly k digits."""
    levels = {}
    seen = set()
    for k in range(1, K + 1):
        t0 = time.time()
        cur = set()
        lit = F(int(str(d) * k))
        if lit not in seen:
            cur.add(lit)
        for i in range(1, k):
            A = levels[i]
            B = levels[k - i]
            for a in A:
                an, ad = a.numerator, a.denominator
                for b in B:
                    out = [a - b]
                    if i <= k - i:   # + and * commute: one order is enough
                        out.append(a + b)
                        out.append(a * b)
                    if b:
                        out.append(a / b)
                    if b.denominator == 1 and -64 <= b <= 64:
                        e = int(b)
                        if a == 0:
                            if e >= 0:
                                out.append(F(1) if e == 0 else F(0))
                        elif max(abs(an).bit_length() - 1, ad.bit_length() - 1) * abs(e) <= 200:
                            out.append(a ** e)
                    for v in out:
                        if abs(v.numerator) <= CAP and v.denominator <= CAP and v not in seen:
                            cur.add(v)
        levels[k] = cur
        seen |= cur
        log(f"    d={d} level {k}: {len(cur)} new values ({time.time() - t0:.1f}s)")
    return levels


def main():
    K_EXACT = int(sys.argv[1]) if len(sys.argv) > 1 else 7

    def log(s):
        print(s, flush=True)

    log(f"SnowflakeDigits solvability check. Exact enumeration to {K_EXACT} digits.")
    exact_cache = {}
    grand = {'lb': 0, 'ref': 0, 'strong': 0, 'pen': 0}
    for r in range(1, server.N_ROUNDS + 1):
        d, targets = server.generate_targets(r)
        log(f"\n== Round {r}: d={d}")
        if d not in exact_cache:
            levels = exact_levels(d, K_EXACT, log)
            cost_of = {}
            for k, vals in levels.items():
                for v in vals:
                    if v.denominator == 1 and v > 0:
                        cost_of[int(v)] = k
            exact_cache[d] = cost_of
        cost_of = exact_cache[d]
        t0 = time.time()
        ref = Solver(d, K=7, beam=6, depth=4)
        t_ref_build = time.time() - t0
        strong = Solver(d, K=8, beam=12, depth=5)
        rows = []
        t_ref = t_strong = 0.0
        for N in targets:
            exact = cost_of.get(N)
            lb = exact if exact is not None else K_EXACT + 1
            t1 = time.time()
            cr, er = ref.solve(N)
            t_ref += time.time() - t1
            t1 = time.time()
            cs, es = strong.solve(N)
            t_strong += time.time() - t1
            sr = server.score_expression(er, d, N)
            ss = server.score_expression(es, d, N)
            assert sr[1] is None and ss[1] is None, (N, er, es, sr, ss)
            rows.append((N, lb, exact is not None, sr[0], ss[0], es))
        tot = {'lb': sum(x[1] for x in rows), 'ref': sum(x[3] for x in rows),
               'strong': sum(x[4] for x in rows), 'pen': sum(server.penalty(x[0]) for x in rows)}
        for key in grand:
            grand[key] += tot[key]
        for N, lb, ex, cr, cs, es in rows:
            log(f"  {N:>13}  lb={'=' if ex else '>='}{lb:<3} ref={cr:<3} strong={cs:<3} "
                f"pen={server.penalty(N):<3} {es}")
        log(f"  totals: lower bound {tot['lb']}, ref {tot['ref']} ({t_ref_build + t_ref:.1f}s), "
            f"strong {tot['strong']} ({t_strong:.1f}s), all-penalty {tot['pen']}")
    log(f"\nALL ROUNDS: lower bound {grand['lb']}, ref {grand['ref']}, strong {grand['strong']}, "
        f"all-penalty {grand['pen']}")


if __name__ == '__main__':
    main()
