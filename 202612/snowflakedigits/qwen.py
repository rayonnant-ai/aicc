# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude (Anthropic) — SnowflakeDigits tournament client
import os
import sys
import socket
import threading
import time
import math
import random
from fractions import Fraction

LIM = 10 ** 18
BIG = 10 ** 60
CAP = 11000000

RUN = threading.Event()
PAUSED = threading.Event()
RUN.set()

tables = {}
current_digit = None
seen = [0] * 10


def total_entries():
    t = 0
    for tb in tables.values():
        t += len(tb.tab)
    return t


def comb(a, op, b):
    return '(' + a + op + b + ')'


def strip_outer(e):
    if e[:1] == '(' and e[-1:] == ')':
        return e[1:-1]
    return e


class Table:
    def __init__(self, d):
        self.d = d
        self.tab = {}
        self.lv = [[] for _ in range(12)]
        self.le = [[] for _ in range(12)]
        self.depth = 0
        self.lists = None

    def truncate(self, k):
        if self.depth <= k:
            return
        tab = self.tab
        for c in range(k + 1, self.depth + 1):
            for v in self.lv[c]:
                if v in tab:
                    del tab[v]
            self.lv[c] = []
            self.le[c] = []
        self.depth = k
        self.lists = None

    def extend(self, c, deadline, bg):
        if c > 10:
            return False
        d = self.d
        ds = str(d)
        tab = self.tab
        get = tab.get
        cc = chr(c)
        newv = []
        newe = []
        ap = newv.append
        bp = newe.append
        lit = int(ds * c)
        if lit <= LIM and get(lit) is None:
            e = ds * c
            tab[lit] = cc + e
            ap(lit)
            bp(e)
        aborted = False
        for a in range(1, c // 2 + 1):
            b = c - a
            va = self.lv[a]
            ea = self.le[a]
            vb = self.lv[b]
            eb = self.le[b]
            if not va or not vb:
                continue
            same = (a == b)
            nb = len(vb)
            for i in range(len(va)):
                u = va[i]
                ue = ea[i]
                au = -u if u < 0 else u
                ubl = au.bit_length()
                ubig = au > 1
                uexp = 1 < u <= 64
                start = i if same else 0
                for k in range(start, nb, 2048):
                    if bg and not RUN.is_set():
                        PAUSED.set()
                        RUN.wait()
                    if deadline is not None and time.monotonic() > deadline:
                        aborted = True
                        break
                    if total_entries() > CAP:
                        aborted = True
                        break
                    for v, ve in zip(vb[k:k + 2048], eb[k:k + 2048]):
                        x = u + v
                        if -LIM <= x <= LIM and get(x) is None:
                            e = '(' + ue + '+' + ve + ')'
                            tab[x] = cc + e
                            ap(x)
                            bp(e)
                        x = u - v
                        if -LIM <= x <= LIM and get(x) is None:
                            e = '(' + ue + '-' + ve + ')'
                            tab[x] = cc + e
                            ap(x)
                            bp(e)
                        x = v - u
                        if -LIM <= x <= LIM and get(x) is None:
                            e = '(' + ve + '-' + ue + ')'
                            tab[x] = cc + e
                            ap(x)
                            bp(e)
                        x = u * v
                        if -LIM <= x <= LIM and get(x) is None:
                            e = '(' + ue + '*' + ve + ')'
                            tab[x] = cc + e
                            ap(x)
                            bp(e)
                        if v and u % v == 0:
                            x = u // v
                            if get(x) is None:
                                e = '(' + ue + '/' + ve + ')'
                                tab[x] = cc + e
                                ap(x)
                                bp(e)
                        if u and v % u == 0:
                            x = v // u
                            if get(x) is None:
                                e = '(' + ve + '/' + ue + ')'
                                tab[x] = cc + e
                                ap(x)
                                bp(e)
                        if ubig and 1 < v <= 64 and ubl * v <= 60:
                            x = u ** v
                            if -LIM <= x <= LIM and get(x) is None:
                                e = '(' + ue + '^' + ve + ')'
                                tab[x] = cc + e
                                ap(x)
                                bp(e)
                        if uexp:
                            av = -v if v < 0 else v
                            if av > 1 and av.bit_length() * u <= 60:
                                x = v ** u
                                if -LIM <= x <= LIM and get(x) is None:
                                    e = '(' + ve + '^' + ue + ')'
                                    tab[x] = cc + e
                                    ap(x)
                                    bp(e)
                if aborted:
                    break
            if aborted:
                break
        self.lv[c] = newv
        self.le[c] = newe
        self.depth = c
        self.lists = None
        return not aborted


def get_table(d):
    tb = tables.get(d)
    if tb is None:
        tb = Table(d)
        tables[d] = tb
    return tb


def free_mem(d, need):
    if need >= 9 and total_entries() > 3000000:
        for od, t in list(tables.items()):
            if od != d and t.depth >= 8:
                t.truncate(7)


def pause_bg():
    PAUSED.clear()
    RUN.clear()
    PAUSED.wait(5.0)


def resume_bg():
    RUN.set()


def pick_task():
    cd = current_digit
    order = sorted(range(1, 10), key=lambda x: (0 if x == cd else 1, -seen[x], x))
    for d in order:
        t = tables.get(d)
        dep = t.depth if t else 0
        if dep < 7:
            return (d, dep + 1)
    if cd is not None:
        t = tables.get(cd)
        if t is not None and t.depth < 9:
            return (cd, t.depth + 1)
    tot = total_entries()
    for d in order:
        t = tables.get(d)
        dep = t.depth if t else 0
        if dep < 8 and tot + 1300000 < CAP:
            return (d, dep + 1)
    return None


def worker():
    while True:
        if not RUN.is_set():
            PAUSED.set()
            RUN.wait()
        try:
            task = pick_task()
            if task is None:
                time.sleep(0.2)
                continue
            d, c = task
            if total_entries() > CAP:
                time.sleep(0.5)
                continue
            tb = get_table(d)
            if c >= 9:
                free_mem(d, 9)
            tb.extend(c, None, True)
        except Exception:
            time.sleep(0.5)


SP = []


def sieve(n):
    b = bytearray([1]) * (n + 1)
    b[0] = b[1] = 0
    for i in range(2, int(n ** 0.5) + 1):
        if b[i]:
            b[i * i::i] = bytearray(len(b[i * i::i]))
    return [i for i in range(n + 1) if b[i]]


SP = sieve(1000)


def is_prime(n):
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for a in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        ok = False
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                ok = True
                break
        if not ok:
            return False
    return True


def pollard(n):
    if n % 2 == 0:
        return 2
    if n % 3 == 0:
        return 3
    while True:
        y = random.randrange(1, n)
        c = random.randrange(1, n)
        m = 128
        g = r = q = 1
        x = ys = y
        while g == 1:
            x = y
            for _ in range(r):
                y = (y * y + c) % n
            k = 0
            while k < r and g == 1:
                ys = y
                lim = min(m, r - k)
                for _ in range(lim):
                    y = (y * y + c) % n
                    q = q * abs(x - y) % n
                g = math.gcd(q, n)
                k += m
            r *= 2
        if g == n:
            g = 1
            while g == 1:
                ys = (ys * ys + c) % n
                g = math.gcd(abs(x - ys), n)
        if g != n:
            return g


def horner(v, d, tab):
    ds = str(d)
    if v == 0:
        return (2, '(' + ds + '-' + ds + ')')
    base = d if d >= 2 else 11
    bex = ds if d >= 2 else '11'
    digs = []
    x = v
    while x:
        digs.append(x % base)
        x //= base
    digs.reverse()

    def sm(g):
        e = tab.get(g)
        if e is not None:
            return e[1:]
        if g == 0:
            return '(' + ds + '-' + ds + ')'
        one = '(' + ds + '/' + ds + ')'
        return '(' + '+'.join([one] * g) + ')'

    ex = sm(digs[0])
    for g in digs[1:]:
        ex = '(' + ex + '*' + bex + ')'
        if g:
            ex = '(' + ex + '+' + sm(g) + ')'
    return (ex.count(ds), ex)


class Bad(Exception):
    pass


def validate(expr, d, target):
    try:
        if not expr or len(expr) > 500:
            return False
        dc = str(d)
        for ch in expr:
            if ch not in '0123456789+-*/^()':
                return False
            if ch.isdigit() and ch != dc:
                return False
        n = len(expr)
        i = 0

        def chk(v):
            if v.denominator > BIG or abs(v.numerator) > BIG:
                raise Bad()

        def atom():
            nonlocal i
            if i < n and expr[i] == '(':
                i += 1
                v = pexpr()
                if i >= n or expr[i] != ')':
                    raise Bad()
                i += 1
                return v
            j = i
            while i < n and expr[i] == dc:
                i += 1
            if i == j:
                raise Bad()
            if i - j > 61:
                raise Bad()
            v = Fraction(int(expr[j:i]))
            chk(v)
            return v

        def ppow():
            nonlocal i
            b = atom()
            if i < n and expr[i] == '^':
                i += 1
                e = ppow()
                if e.denominator != 1:
                    raise Bad()
                k = e.numerator
                if k < -64 or k > 64:
                    raise Bad()
                if b == 0 and k < 0:
                    raise Bad()
                if abs(k) > 1 and b != 0:
                    if b.numerator.bit_length() * abs(k) > 220:
                        raise Bad()
                    if b.denominator.bit_length() * abs(k) > 220:
                        raise Bad()
                v = b ** k
                chk(v)
                return v
            return b

        def pterm():
            nonlocal i
            v = ppow()
            while i < n and expr[i] in '*/':
                op = expr[i]
                i += 1
                w = ppow()
                if op == '*':
                    v = v * w
                else:
                    if w == 0:
                        raise Bad()
                    v = v / w
                chk(v)
            return v

        def pexpr():
            nonlocal i
            v = pterm()
            while i < n and expr[i] in '+-':
                op = expr[i]
                i += 1
                w = pterm()
                v = v + w if op == '+' else v - w
                chk(v)
            return v

        val = pexpr()
        if i != n:
            return False
        return val == target
    except Exception:
        return False


class RoundSolver:
    def __init__(self, tb, d):
        self.tb = tb
        self.tab = tb.tab
        self.get = tb.tab.get
        self.d = d
        self.depth = tb.depth
        self.fc = {}
        self.dc = {}
        if tb.lists is None:
            flat = []
            ends = {}
            large = []
            addc = []
            mulc = []
            addc4 = []
            mulc4 = []
            bases = []
            for c in range(1, min(tb.depth, 9) + 1):
                for v in tb.lv[c]:
                    if v >= 2:
                        if c <= 9:
                            flat.append((v, c))
                        if c <= 6 and v >= 1000:
                            large.append((v, c))
                        if c <= 3:
                            mulc.append((v, c))
                        if c <= 4:
                            mulc4.append((v, c))
                        if c <= 6 and v >= 10:
                            bases.append((v, c))
                    if c <= 3:
                        addc.append((v, c))
                    if c <= 4:
                        addc4.append((v, c))
                ends[c] = len(flat)
            bases.sort(key=lambda p: -(math.log(p[0]) / p[1]))
            bases = bases[:250]
            tb.lists = (flat, ends, large, addc, mulc, addc4, mulc4, bases)
        (self.flat_list, self.ends, self.large, self.addc, self.mulc,
         self.addc4, self.mulc4, self.bases) = tb.lists

    def E(self, v):
        return self.tab[v][1:]

    def divs(self, N):
        r = self.dc.get(N)
        if r is not None:
            return r
        f = self.fc.get(N)
        if f is None:
            n = N
            f = {}
            for p in SP:
                if p * p > n:
                    break
                while n % p == 0:
                    f[p] = f.get(p, 0) + 1
                    n //= p
            if n > 1:
                stack = [n]
                while stack:
                    m = stack.pop()
                    if m == 1:
                        continue
                    if is_prime(m):
                        f[m] = f.get(m, 0) + 1
                        continue
                    g = pollard(m)
                    stack.append(g)
                    stack.append(m // g)
            f = sorted(f.items())
            if len(self.fc) < 20000:
                self.fc[N] = f
        ds = [1]
        for p, e in f:
            nd = []
            pe = 1
            for _ in range(e + 1):
                for x in ds:
                    nd.append(x * pe)
                pe *= p
            ds = nd
            if len(ds) > 30000:
                ds = ds[:30000]
                break
        ds.sort()
        if len(self.dc) < 20000:
            self.dc[N] = ds
        return ds

    def pairscan(self, N, extra, bc, be, sign):
        get = self.get
        for a in self.divs(N):
            if a * a > N:
                break
            if a < 2:
                continue
            ea = get(a)
            if ea is None:
                continue
            ca = ord(ea[0])
            if ca + extra + 1 >= bc:
                continue
            b = N // a
            eb = get(b)
            if eb is None:
                continue
            t = ca + ord(eb[0]) + extra
            if t < bc:
                bc = t
                be = comb(ea[1:], '*', eb[1:])
        return (bc, be)

    def quick(self, T, best, dl):
        get = self.get
        bc, be = best
        e = get(T)
        if e is not None and ord(e[0]) < bc:
            bc, be = ord(e[0]), e[1:]
        bc, be = self.pairscan(T, 0, bc, be, 1)
        for k in range(2, 61):
            if bc <= 3:
                break
            r = int(round(T ** (1.0 / k)))
            for rr in (r - 1, r, r + 1):
                if rr < 2:
                    continue
                if rr ** k == T:
                    ea = get(rr)
                    ek = get(k)
                    if ea is not None and ek is not None:
                        t = ord(ea[0]) + ord(ek[0])
                        if t < bc:
                            bc, be = t, comb(ea[1:], '^', ek[1:])
        bc, be = self.flat(T, 6, (bc, be), dl)
        bc, be = self.scan(T, (bc, be), dl)
        return (bc, be)

    def scan(self, T, best, dl):
        get = self.get
        bc, be = best
        for v, cv in self.large:
            if cv + 1 >= bc:
                continue
            w = T - v
            if w > 0:
                e = get(w)
                if e is not None:
                    t = cv + ord(e[0])
                    if t < bc:
                        bc, be = t, comb(self.E(v), '+', e[1:])
            elif w < 0:
                e = get(-w)
                if e is not None:
                    t = cv + ord(e[0])
                    if t < bc:
                        bc, be = t, comb(self.E(v), '-', e[1:])
            e = get(T + v)
            if e is not None:
                t = cv + ord(e[0])
                if t < bc:
                    bc, be = t, comb(e[1:], '-', self.E(v))
            if cv <= 3:
                e = get(T * v)
                if e is not None:
                    t = cv + ord(e[0])
                    if t < bc:
                        bc, be = t, comb(e[1:], '/', self.E(v))
        return (bc, be)

    def flat(self, T, maxc, best, dl):
        get = self.get
        bc, be = best
        maxc = min(maxc, self.depth, 9)
        end = self.ends.get(maxc, 0)
        lst = self.flat_list
        tab = self.tab
        for k in range(0, end, 4096):
            if time.monotonic() > dl:
                break
            for B, cB in lst[k:k + 4096]:
                if cB + 1 >= bc:
                    return (bc, be)
                if B > T:
                    continue
                A, r = divmod(T, B)
                e = get(A)
                if e is not None:
                    t = ord(e[0]) + cB
                    if r == 0:
                        if t < bc:
                            bc = t
                            be = comb(e[1:], '*', tab[B][1:])
                    elif t + 1 < bc:
                        e2 = get(r)
                        if e2 is not None:
                            tt = t + ord(e2[0])
                            if tt < bc:
                                bc = tt
                                be = comb(comb(e[1:], '*', tab[B][1:]), '+', e2[1:])
                        e3 = get(A + 1)
                        if e3 is not None:
                            t3 = ord(e3[0]) + cB
                            if t3 + 1 < bc:
                                e4 = get(B - r)
                                if e4 is not None:
                                    tt = t3 + ord(e4[0])
                                    if tt < bc:
                                        bc = tt
                                        be = comb(comb(e3[1:], '*', tab[B][1:]), '-', e4[1:])
        return (bc, be)

    def forms(self, T, best, dl, wide=False):
        get = self.get
        bc, be = best
        addl = self.addc4 if wide else self.addc
        mull = self.mulc4 if wide else self.mulc
        for c, cc in addl:
            if c == 0 or cc + 2 >= bc:
                continue
            N = T - c
            if N < 4:
                continue
            nb, ne = self.pairscan(N, cc, bc, be, 1)
            if nb < bc:
                bc = nb
                be = comb(ne, '+' if c > 0 else '-', self.E(abs(c)))
            if time.monotonic() > dl:
                return (bc, be)
        for c, cc in mull:
            if cc + 2 >= bc:
                continue
            N = T * c
            nb, ne = self.pairscan(N, cc, bc, be, 1)
            if nb < bc:
                bc = nb
                be = comb(ne, '/', self.E(c))
            if time.monotonic() > dl:
                return (bc, be)
        for v, cv in self.large:
            if cv > 3 or cv + 2 >= bc:
                continue
            if v * 4 < T or v > T * 4:
                continue
            for N, op in ((T - v, '+'), (v - T, '-'), (T + v, '-')):
                if N < 4:
                    continue
                nb, ne = self.pairscan(N, cv, bc, be, 1)
                if nb < bc:
                    bc = nb
                    if op == '+' and N == T - v:
                        be = comb(ne, '+', self.E(v))
                    elif N == v - T:
                        be = comb(self.E(v), '-', ne)
                    else:
                        be = comb(ne, '-', self.E(v))
            if time.monotonic() > dl:
                break
        return (bc, be)

    def fallback(self, T):
        tab = self.tab
        get = self.get
        memo = {}
        bases = self.bases

        def est(x):
            e = get(x)
            if e is not None:
                return ord(e[0])
            if x < 2:
                return 2
            return int(2.4 * math.log10(x)) + 3

        def rec(x, depth):
            if x in memo:
                return memo[x]
            e = get(x)
            if e is not None:
                r = (ord(e[0]), e[1:])
                memo[x] = r
                return r
            if x < 2 or depth >= 3:
                r = horner(x, self.d, tab)
                memo[x] = r
                return r
            opts = []
            for B, cB in bases:
                if B > x:
                    continue
                A, rr = divmod(x, B)
                sc = cB + est(A) + (est(rr) if rr else 0)
                opts.append((sc, B, cB, A, rr))
            opts.sort()
            best = None
            for sc, B, cB, A, rr in opts[:8]:
                ca, ea = rec(A, depth + 1)
                if rr:
                    cr, er = rec(rr, depth + 1)
                    tot = cB + ca + cr
                    ex = comb(comb(ea, '*', self.E(B)), '+', er)
                else:
                    tot = cB + ca
                    ex = comb(ea, '*', self.E(B))
                if best is None or tot < best[0]:
                    best = (tot, ex)
            if best is None:
                best = horner(x, self.d, tab)
            memo[x] = best
            return best

        try:
            return rec(T, 0)[1]
        except Exception:
            return horner(T, self.d, tab)[1]


def solve_round(d, targets, t0):
    pause_bg()
    try:
        tb = get_table(d)
        while tb.depth < 7 and time.monotonic() < t0 + 6.0:
            if not tb.extend(tb.depth + 1, t0 + 6.0, False):
                break
        if tb.depth < 8 and time.monotonic() < t0 + 7.0:
            free_mem(d, 8)
            tb.extend(8, t0 + 9.5, False)
        if tb.depth < 9 and time.monotonic() < t0 + 8.5:
            free_mem(d, 9)
            tb.extend(9, t0 + 15.0, False)
        sv = RoundSolver(tb, d)
        dl = t0 + 26.0
        n = len(targets)
        res = []
        for T in targets:
            res.append((3 * len(str(T)), None))
        for i, T in enumerate(targets):
            res[i] = sv.quick(T, res[i], min(dl, time.monotonic() + 2.0))
        for maxc in (7, 8):
            for i, T in enumerate(targets):
                if time.monotonic() > dl:
                    break
                res[i] = sv.flat(T, maxc, res[i], dl)
        for i, T in enumerate(targets):
            if time.monotonic() > dl:
                break
            res[i] = sv.forms(T, res[i], dl, False)
        if time.monotonic() < dl - 2.0:
            for i, T in enumerate(targets):
                if time.monotonic() > dl:
                    break
                res[i] = sv.forms(T, res[i], dl, True)
        if time.monotonic() < dl - 2.0:
            idx = sorted(range(n), key=lambda i: -res[i][0])
            for i in idx:
                if time.monotonic() > dl:
                    break
                res[i] = sv.flat(targets[i], 9, res[i], dl)
        out = []
        for i, T in enumerate(targets):
            c, e = res[i]
            expr = None
            if e is not None:
                expr = strip_outer(e)
                if not validate(expr, d, T):
                    expr = None
            if expr is None:
                try:
                    expr = strip_outer(sv.fallback(T))
                except Exception:
                    expr = None
                if expr is None or not validate(expr, d, T):
                    expr = strip_outer(horner(T, d, sv.tab)[1])
            out.append(expr)
        return out
    except Exception:
        tb = tables.get(d)
        tt = tb.tab if tb else {}
        return [strip_outer(horner(T, d, tt)[1]) for T in targets]
    finally:
        resume_bg()


def main():
    global current_digit
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    try:
        s = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)
    try:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    try:
        s.sendall((name + '\n').encode('ascii'))
    except Exception:
        sys.exit(1)
    th = threading.Thread(target=worker, daemon=True)
    th.start()
    f = s.makefile('rb')
    while True:
        try:
            line = f.readline()
        except Exception:
            break
        if not line:
            break
        try:
            txt = line.decode('ascii', 'replace').rstrip('\n')
        except Exception:
            continue
        if txt.startswith('ROUND '):
            p = txt.split()
            if len(p) < 4:
                continue
            rn = int(p[1])
            d = int(p[2])
            n = int(p[3])
            t0 = time.monotonic()
            targets = []
            bad = False
            for _ in range(n):
                tl = f.readline()
                if not tl:
                    bad = True
                    break
                pp = tl.split()
                if len(pp) < 3:
                    bad = True
                    break
                targets.append(int(pp[2]))
            if bad:
                break
            current_digit = d
            seen[d] += 1
            ans = solve_round(d, targets, t0)
            buf = []
            for i, e in enumerate(ans):
                buf.append('EXPR %d %d %s\n' % (rn, i, e))
            try:
                s.sendall(''.join(buf).encode('ascii'))
            except Exception:
                break
        elif txt.startswith('TOURNAMENT_END'):
            break
    try:
        s.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
