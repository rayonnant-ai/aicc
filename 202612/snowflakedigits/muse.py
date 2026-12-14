# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
import math
import time
import threading
from fractions import Fraction

sys.setrecursionlimit(10000)

def wrap(e):
    if not e:
        return e
    if e.isdigit():
        return e
    if e[0] == '(' and e[-1] == ')':
        return e
    return '(' + e + ')'

def simple_fallback(d, n):
    dc = str(d)
    if n == 0:
        return '(' + dc + '-' + dc + ')'
    if d == 1:
        base10 = '(11-1)'
        s = str(n)
        def de(v):
            if v == 0:
                return '(1-1)'
            if v == 1:
                return '1'
            return '(' + '+'.join(['1'] * v) + ')'
        expr = de(int(s[0]))
        for ch in s[1:]:
            v = int(ch)
            if v == 0:
                expr = '(' + wrap(expr) + '*' + base10 + ')'
            else:
                expr = '(' + wrap(expr) + '*' + base10 + '+' + wrap(de(v)) + ')'
        return expr
    digits = []
    t = n
    while t > 0:
        digits.append(t % d)
        t //= d
    if not digits:
        digits = [0]
    digits.reverse()
    def de(v):
        if v == 0:
            return '(' + dc + '-' + dc + ')'
        if v == 1:
            return '(' + dc + '/' + dc + ')'
        return '((' + '+'.join([dc] * v) + ')/' + dc + ')'
    expr = de(digits[0])
    for v in digits[1:]:
        if v == 0:
            expr = '(' + wrap(expr) + '*' + dc + ')'
        else:
            expr = '(' + wrap(expr) + '*' + dc + '+' + wrap(de(v)) + ')'
    return expr

def evaluate_expr(expr):
    s = expr
    n = len(s)
    pos = [0]
    def check(fr):
        if abs(fr.numerator) > 10 ** 60 or fr.denominator > 10 ** 60:
            raise ValueError('size')
        return fr
    def parse_expr():
        v = parse_term()
        while pos[0] < n and s[pos[0]] in '+-':
            op = s[pos[0]]
            pos[0] += 1
            r = parse_term()
            v = check(v + r if op == '+' else v - r)
        return v
    def parse_term():
        v = parse_power()
        while pos[0] < n and s[pos[0]] in '*/':
            op = s[pos[0]]
            pos[0] += 1
            r = parse_power()
            if op == '*':
                v = check(v * r)
            else:
                if r == 0:
                    raise ValueError('div0')
                v = check(v / r)
        return v
    def parse_power():
        base = parse_atom()
        if pos[0] < n and s[pos[0]] == '^':
            pos[0] += 1
            ex = parse_power()
            if ex.denominator != 1:
                raise ValueError('exp')
            ei = ex.numerator
            if ei < -64 or ei > 64:
                raise ValueError('exp range')
            if base == 0 and ei < 0:
                raise ValueError('div0')
            if base == 0 and ei == 0:
                return Fraction(1)
            return check(base ** ei)
        return base
    def parse_atom():
        if pos[0] >= n:
            raise ValueError('eof')
        ch = s[pos[0]]
        if ch == '(':
            pos[0] += 1
            v = parse_expr()
            if pos[0] >= n or s[pos[0]] != ')':
                raise ValueError('paren')
            pos[0] += 1
            return v
        if ch.isdigit():
            j = pos[0]
            while j < n and s[j].isdigit():
                j += 1
            v = Fraction(int(s[pos[0]:j]))
            pos[0] = j
            return check(v)
        raise ValueError('char')
    v = parse_expr()
    if pos[0] != n:
        raise ValueError('trailing')
    return v

def verify_expr(expr, target, d):
    if not expr or len(expr) > 500:
        return False
    dc = str(d)
    for ch in expr:
        if ch.isdigit():
            if ch != dc:
                return False
        elif ch not in '+-*/^()':
            return False
    try:
        return evaluate_expr(expr) == target
    except Exception:
        return False

def small_primes(limit=1000):
    sieve = [True] * (limit + 1)
    sieve[0] = sieve[1] = False
    for i in range(2, int(limit ** 0.5) + 1):
        if sieve[i]:
            step = i
            start = i * i
            sieve[start:limit + 1:step] = [False] * ((limit - start) // step + 1)
    return [i for i, v in enumerate(sieve) if v]

PRIMES = small_primes(1000)

class Solver:
    def __init__(self, d):
        self.d = d
        self.dc = str(d)
        self.deadline = float('inf')
        self._calls = 0
        self.memo = {}
        self._fb_cache = {}
        self._res_cache = {}
        self._build_best()
        self._build_aux()

    def _build_best(self):
        d = self.d
        dc = self.dc
        cap = 15000
        max_cost = 8
        best_expr = {}
        best_cost = {}
        levels = [[] for _ in range(max_cost + 1)]
        start = time.monotonic()
        repunit = 0
        for c in range(1, max_cost + 1):
            if c > 5 and time.monotonic() - start > 7.0:
                break
            new = {}
            repunit = repunit * 10 + 1
            lit = d * repunit
            if lit <= cap and lit not in best_expr:
                new[lit] = dc * c
            # combinations, i <= j
            for i in range(1, c // 2 + 1):
                j = c - i
                A = levels[i]
                B = levels[j]
                if not A or not B:
                    continue
                if len(A) * len(B) > 2500000:
                    A2 = [it for it in A if abs(it[0]) <= 3000]
                    B2 = [it for it in B if abs(it[0]) <= 3000]
                    if not A2 or not B2:
                        continue
                    A, B = A2, B2
                    if len(A) * len(B) > 2500000:
                        continue
                same = (i == j)
                for a, ea in A:
                    for b, eb in B:
                        v = a + b
                        if -cap <= v <= cap and v not in best_expr and v not in new:
                            new[v] = '(' + ea + '+' + eb + ')'
                        v = a - b
                        if -cap <= v <= cap and v not in best_expr and v not in new:
                            new[v] = '(' + ea + '-' + eb + ')'
                        if not same:
                            v = b - a
                            if -cap <= v <= cap and v not in best_expr and v not in new:
                                new[v] = '(' + eb + '-' + ea + ')'
                        if a != 0 and b != 0:
                            if abs(a) <= cap // abs(b):
                                v = a * b
                                if v not in best_expr and v not in new:
                                    new[v] = '(' + ea + '*' + eb + ')'
                        if b != 0 and a % b == 0:
                            v = a // b
                            if -cap <= v <= cap and v not in best_expr and v not in new:
                                new[v] = '(' + ea + '/' + eb + ')'
                        if not same and a != 0 and b % a == 0:
                            v = b // a
                            if -cap <= v <= cap and v not in best_expr and v not in new:
                                new[v] = '(' + eb + '/' + ea + ')'
                        if 2 <= b <= 12 and a not in (0, 1, -1):
                            res = 1
                            ok = True
                            for _ in range(b):
                                res *= a
                                if abs(res) > cap:
                                    ok = False
                                    break
                            if ok and res not in best_expr and res not in new:
                                new[res] = '(' + ea + '^' + eb + ')'
                        if not same and 2 <= a <= 12 and b not in (0, 1, -1):
                            res = 1
                            ok = True
                            for _ in range(a):
                                res *= b
                                if abs(res) > cap:
                                    ok = False
                                    break
                            if ok and res not in best_expr and res not in new:
                                new[res] = '(' + eb + '^' + ea + ')'
            lvl = []
            for v, e in new.items():
                best_expr[v] = e
                best_cost[v] = c
                lvl.append((v, e))
            levels[c] = lvl
        self.best_expr = best_expr
        self.best_cost = best_cost

    def _build_aux(self):
        d = self.d
        dc = self.dc
        best_expr = self.best_expr
        best_cost = self.best_cost
        manual = {}
        for k in range(2, 9):
            rep = (10 ** k - 1) // 9
            manual[d * rep] = (k, dc * k)
            manual[rep] = (k + 1, '(' + dc * k + '/' + dc + ')')
        for k in range(2, 13):
            val = d ** k
            if val <= 10 ** 12:
                manual[val] = (k, '(' + '*'.join([dc] * k) + ')')
        if 10 in best_expr:
            for pw in range(2, 6):
                if pw in best_expr:
                    val = 10 ** pw
                    e = '(' + wrap(best_expr[10]) + '^' + wrap(best_expr[pw]) + ')'
                    manual[val] = (best_cost[10] + best_cost[pw], e)
        self.manual = manual
        # addends
        add_dict = {}
        for v, c in best_cost.items():
            if c <= 6:
                add_dict[v] = (c, best_expr[v])
        for v, (c, e) in manual.items():
            if c <= 6 and (v not in add_dict or c < add_dict[v][0]):
                add_dict[v] = (c, e)
        self.addends = [(v, c, e) for v, (c, e) in add_dict.items()]
        # bases
        base_dict = {}
        for v, c in best_cost.items():
            if 2 <= v <= 20000 and c <= 6:
                base_dict[v] = (c, best_expr[v])
        for v, (c, e) in manual.items():
            if v >= 2 and (v not in base_dict or c < base_dict[v][0]):
                base_dict[v] = (c, e)
        items = list(base_dict.items())
        items.sort(key=lambda kv: kv[1][0] / math.log(kv[0]) if kv[0] > 1 else 999)
        selected = {}
        for v, ce in items[:45]:
            selected[v] = ce
        for v in (d, d * d, 10, 11, 100, 1000, 10000):
            if v in base_dict:
                selected[v] = base_dict[v]
        for v, (c, e) in manual.items():
            if c <= 7:
                selected[v] = (c, e)
        if d == 1 and 10 in base_dict:
            selected[10] = base_dict[10]
        self.bases = [(v, c, e) for v, (c, e) in selected.items() if v >= 2]
        # large cheap for additive candidates
        large = {}
        for v, (c, e) in manual.items():
            large[v] = (c, e)
        for k in range(9, 14):
            rep = (10 ** k - 1) // 9
            v = d * rep
            if v <= 10 ** 13:
                large[v] = (k, dc * k)
            if rep <= 10 ** 13:
                large[rep] = (k + 1, '(' + dc * k + '/' + dc + ')')
        for v, c in best_cost.items():
            if c <= 6 and abs(v) >= 100:
                if v not in large or c < large[v][0]:
                    large[v] = (c, best_expr[v])
        self.large_cheap = [(v, c, e) for v, (c, e) in large.items()]

    def _residue(self, B):
        cached = self._res_cache.get(B)
        if cached is not None:
            return cached
        mp = {}
        for val, cost, expr in self.addends:
            mod = val % B
            cur = mp.get(mod)
            if cur is None or cost < cur[0] or (cost == cur[0] and abs(val) < abs(cur[1])):
                mp[mod] = (cost, val, expr)
        self._res_cache[B] = mp
        return mp

    def _est(self, m):
        if m <= 0:
            return 0
        c = self.best_cost.get(m)
        if c is not None:
            return c
        got = self.memo.get(m)
        if got is not None:
            return got[0]
        return 3.0 + 0.95 * math.log(m + 1)

    def fallback(self, n):
        got = self._fb_cache.get(n)
        if got is not None:
            return got
        d = self.d
        dc = self.dc
        if n == 0:
            expr = '(' + dc + '-' + dc + ')'
            self._fb_cache[n] = expr
            return expr
        if n < 0:
            pos = self.fallback(-n)
            expr = '((' + dc + '-' + dc + ')-' + wrap(pos) + ')'
            self._fb_cache[n] = expr
            return expr
        if d == 1:
            expr = simple_fallback(1, n)
            self._fb_cache[n] = expr
            return expr
        # base d using best digit expressions when available
        digits = []
        t = n
        while t > 0:
            digits.append(t % d)
            t //= d
        digits.reverse()
        best_expr = self.best_expr
        def de(v):
            e = best_expr.get(v)
            if e is not None:
                return e
            if v == 0:
                return '(' + dc + '-' + dc + ')'
            if v == 1:
                return '(' + dc + '/' + dc + ')'
            return '((' + '+'.join([dc] * v) + ')/' + dc + ')'
        expr = de(digits[0])
        for v in digits[1:]:
            if v == 0:
                expr = '(' + wrap(expr) + '*' + dc + ')'
            else:
                expr = '(' + wrap(expr) + '*' + dc + '+' + wrap(de(v)) + ')'
        self._fb_cache[n] = expr
        return expr

    def solve(self, n):
        if n == 0:
            if 0 in self.best_expr:
                return (self.best_cost[0], self.best_expr[0])
            return (2, '(' + self.dc + '-' + self.dc + ')')
        if n < 0:
            c, e = self.solve(-n)
            return (c + 2, '((' + self.dc + '-' + self.dc + ')-' + wrap(e) + ')')
        if n in self.best_expr:
            return (self.best_cost[n], self.best_expr[n])
        got = self.memo.get(n)
        if got is not None:
            return got
        self._calls += 1
        if self._calls % 64 == 0 and time.monotonic() > self.deadline:
            raise TimeoutError()
        fb = self.fallback(n)
        best_cost = fb.count(self.dc)
        best_expr = fb
        def consider(cost, expr):
            nonlocal best_cost, best_expr
            if cost < best_cost:
                best_cost = cost
                best_expr = expr
        # perfect powers
        if n >= 4:
            for k in range(2, 7):
                try:
                    root = int(round(n ** (1.0 / k)))
                except Exception:
                    continue
                for cand in range(max(2, root - 2), root + 3):
                    if cand ** k == n:
                        cr, er = self.solve(cand)
                        ck, ek = self.solve(k)
                        consider(cr + ck, '(' + wrap(er) + '^' + wrap(ek) + ')')
        # small factorisation
        if n > 20:
            for p in PRIMES:
                if p > 100 or p * p > n and p > 100:
                    break
                if p > 100:
                    break
                if n % p == 0:
                    cp, ep = self.solve(p)
                    cq, eq = self.solve(n // p)
                    consider(cp + cq, '(' + wrap(ep) + '*' + wrap(eq) + ')')
                    break
        # additive large cheap
        for val, cost, expr in self.large_cheap:
            if val == n:
                consider(cost, expr)
                continue
            diff = n - val
            if 0 < diff <= 100000:
                c2, e2 = self.solve(diff)
                consider(cost + c2, '(' + wrap(expr) + '+' + wrap(e2) + ')')
            elif diff < 0 and -diff <= 100000:
                c2, e2 = self.solve(-diff)
                consider(cost + c2, '(' + wrap(expr) + '-' + wrap(e2) + ')')
        # base decompositions
        scored = []
        for B, cB, eB in self.bases:
            if B < 2 or B >= n:
                continue
            q, r = divmod(n, B)
            if q < 1:
                continue
            res = self._residue(B)
            a_entry = res.get(n % B)
            est = self._est(q) + cB + (a_entry[0] if a_entry is not None else (self._est(r) if r else 0))
            scored.append((est, B, cB, eB, q, r, a_entry))
        scored.sort(key=lambda x: x[0])
        for est, B, cB, eB, q, r, a_entry in scored[:7]:
            cq, eq = self.solve(q)
            if r == 0:
                consider(cq + cB, '(' + wrap(eq) + '*' + wrap(eB) + ')')
            else:
                cr, er = self.solve(r)
                consider(cq + cB + cr, '(' + wrap(eq) + '*' + wrap(eB) + '+' + wrap(er) + ')')
                if q + 1 < n:
                    cq1, eq1 = self.solve(q + 1)
                    cr2, er2 = self.solve(B - r)
                    consider(cq1 + cB + cr2, '(' + wrap(eq1) + '*' + wrap(eB) + '-' + wrap(er2) + ')')
            if a_entry is not None:
                acost, aval, aexpr = a_entry
                if aval != r:
                    if aval == n:
                        consider(acost, aexpr)
                    else:
                        q2 = (n - aval) // B
                        if 1 <= q2 < n:
                            cq2, eq2 = self.solve(q2)
                            consider(cq2 + cB + acost, '(' + wrap(eq2) + '*' + wrap(eB) + '+' + wrap(aexpr) + ')')
        result = (best_cost, best_expr)
        self.memo[n] = result
        return result

_solvers = {}
_solver_locks = {}
_global_lock = threading.Lock()
round_active = threading.Event()

def get_solver(d):
    s = _solvers.get(d)
    if s is not None:
        return s
    with _global_lock:
        lock = _solver_locks.get(d)
        if lock is None:
            lock = threading.Lock()
            _solver_locks[d] = lock
    with lock:
        s = _solvers.get(d)
        if s is not None:
            return s
        s = Solver(d)
        _solvers[d] = s
        return s

def background_precompute():
    try:
        for d in range(1, 10):
            while round_active.is_set():
                time.sleep(0.05)
            try:
                get_solver(d)
            except Exception:
                pass
    except Exception:
        pass

def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((name + '\n').encode('ascii'))
    bg = threading.Thread(target=background_precompute, daemon=True)
    bg.start()
    f = sock.makefile('rb')
    try:
        while True:
            line = f.readline()
            if not line:
                break
            try:
                text = line.decode('ascii')
            except Exception:
                continue
            if text.endswith('\n'):
                text = text[:-1]
            if text == 'TOURNAMENT_END':
                break
            if not text.startswith('ROUND '):
                continue
            parts = text.split(' ')
            if len(parts) != 4:
                continue
            try:
                round_num = int(parts[1])
                d = int(parts[2])
                n = int(parts[3])
            except Exception:
                continue
            targets = []
            ok_read = True
            for _ in range(n):
                tl = f.readline()
                if not tl:
                    ok_read = False
                    break
                tt = tl.decode('ascii')
                if tt.endswith('\n'):
                    tt = tt[:-1]
                tp = tt.split(' ')
                try:
                    targets.append(int(tp[2]))
                except Exception:
                    targets.append(100000)
            if not ok_read:
                break
            round_active.set()
            start = time.monotonic()
            answers = []
            try:
                solver = get_solver(d)
                for idx, target in enumerate(targets):
                    remaining = (start + 25.0) - time.monotonic()
                    if remaining < 1.5:
                        expr = solver.fallback(target)
                    else:
                        solver.deadline = min(start + 24.0, time.monotonic() + 6.0)
                        try:
                            _, expr = solver.solve(target)
                        except Exception:
                            expr = solver.fallback(target)
                        if not verify_expr(expr, target, d):
                            expr = solver.fallback(target)
                    if len(expr) > 500:
                        expr = solver.fallback(target)
                    if len(expr) > 500:
                        expr = str(d)
                    answers.append(expr)
            except Exception:
                answers = []
                for target in targets:
                    e = simple_fallback(d, target)
                    if len(e) > 500:
                        e = str(d)
                    answers.append(e)
            finally:
                round_active.clear()
            try:
                out = ''.join('EXPR %d %d %s\n' % (round_num, i, answers[i]) for i in range(len(answers)))
                sock.sendall(out.encode('ascii'))
            except Exception:
                break
    finally:
        try:
            f.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass

if __name__ == '__main__':
    main()
