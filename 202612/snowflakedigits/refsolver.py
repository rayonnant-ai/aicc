"""Reference solver for SnowflakeDigits (server-side tooling, not shown to bots).

build_table(d, K): every rational reachable with at most K copies of d (bounded), with
its cheapest expression. solve(N, ...): beam search over N = q*A +/- r and N = A*m
decompositions, using the table for small parts and cheap "anchors" (literals, powers,
products) for the big ones. Used by refbot.py and solve_check.py.
"""
import heapq
import math
import time
from fractions import Fraction as F

NUM_BOUND = 10**13
DEN_BOUND = 10**4


def _wrap(e):
    """Parenthesise unless e is a bare literal or already one parenthesised group."""
    if e.isdigit():
        return e
    if e[0] == '(' and e[-1] == ')':
        depth = 0
        for i, ch in enumerate(e):
            depth += ch == '('
            depth -= ch == ')'
            if depth == 0 and i < len(e) - 1:
                break
        else:
            return e
    return '(' + e + ')'


def build_table(d, K=5, deadline=None):
    """levels[k] = {Fraction: expr} for values whose cheapest cost is exactly k."""
    levels = {}
    seen = {}
    for k in range(1, K + 1):
        cur = {}
        lit = F(int(str(d) * k))
        if lit not in seen:
            cur[lit] = str(d) * k
        for i in range(1, k):
            j = k - i
            A = levels[i]
            B = levels[j]
            for a, ea in A.items():
                wa = _wrap(ea)
                for b, eb in B.items():
                    wb = _wrap(eb)
                    cands = []
                    if i <= j:  # + and * are commutative
                        cands.append((a + b, ea + '+' + eb))
                        cands.append((a * b, wa + '*' + wb))
                    cands.append((a - b, ea + '-' + wb))
                    if b:
                        cands.append((a / b, wa + '/' + wb))
                    if b.denominator == 1 and 2 <= b <= 40 and a.denominator == 1 and 2 <= abs(a):
                        if math.log10(abs(a)) * int(b) <= 13:
                            cands.append((a ** int(b), wa + '^' + wb))
                    for v, e in cands:
                        if abs(v.numerator) > NUM_BOUND or v.denominator > DEN_BOUND:
                            continue
                        if v in seen or v in cur:
                            continue
                        cur[v] = e
                if deadline and time.time() > deadline:
                    break
        levels[k] = cur
        for v, e in cur.items():
            seen[v] = (k, e)
    ints = {}
    for v, (k, e) in seen.items():
        if v.denominator == 1 and v >= 0:
            ints[int(v)] = (k, e)
    return ints


class Solver:
    def __init__(self, d, K=5, beam=6, depth=4):
        self.d = d
        self.T = build_table(d, K)
        self.beam = beam
        self.depth = depth
        # anchors: integers >= 2 that are cheap for their size
        anchors = {}
        for v, (c, e) in self.T.items():
            if v >= 2:
                anchors[v] = (c, e)
        # powers of cheap bases beyond the table bound
        small = [(v, c, e) for v, (c, e) in self.T.items() if 2 <= v <= 10**4 and c <= 3]
        exps = [(v, c, e) for v, (c, e) in self.T.items() if 2 <= v <= 60 and c <= 3]
        for b, cb, eb in small:
            for x, cx, ex in exps:
                if math.log10(b) * x > 14:
                    continue
                val = b ** x
                cost = cb + cx
                if val not in anchors or anchors[val][0] > cost:
                    anchors[val] = (cost, _wrap(eb) + '^' + _wrap(ex))
        # keep only anchors that are cheap relative to size
        self.anchors = sorted((v, c, e) for v, (c, e) in anchors.items()
                              if c <= 2 + 1.0 * math.log10(v))
        self.memo = {}

    def est(self, x):
        if x in self.T:
            return self.T[x][0]
        return 3 + 1.3 * math.log10(max(x, 1))

    def solve(self, N, depth=None):
        if depth is None:
            depth = self.depth
        if N in self.T:
            return self.T[N]
        key = (N, depth)
        if key in self.memo:
            return self.memo[key]
        cands = []
        for A, cA, eA in self.anchors:
            if A > 2 * N:
                break
            q, r = divmod(N, A)
            if r == 0:
                cands.append((self.est(q) + cA, 'mul', A, cA, eA, q, 0))
            elif q >= 1:
                cands.append((self.est(q) + cA + self.est(r), '+', A, cA, eA, q, r))
            r2 = A - r
            if r and q + 1 >= 1:
                cands.append((self.est(q + 1) + cA + self.est(r2), '-', A, cA, eA, q + 1, r2))
        best = None
        for sc, op, A, cA, eA, q, r in heapq.nsmallest(self.beam if depth > 0 else 1, cands):
            sub = depth - 1 if depth > 0 else 0
            if depth == 0:
                # greedy finish
                cq = self.T.get(q) or self.solve_greedy(q)
                cr = (self.T.get(r) or self.solve_greedy(r)) if r else None
            else:
                cq = self.solve(q, sub)
                cr = self.solve(r, sub) if r else None
            if q == 1:
                cost, e = cA, eA
            else:
                cost, e = cq[0] + cA, _wrap(cq[1]) + '*' + _wrap(eA)
            if r:
                cost += cr[0]
                e = e + ('+' if op == '+' else '-') + (cr[1] if op == '+' else _wrap(cr[1]))
            if best is None or cost < best[0]:
                best = (cost, e)
        self.memo[key] = best
        return best

    def solve_greedy(self, N):
        if N in self.T:
            return self.T[N]
        return self.solve(N, 0)
