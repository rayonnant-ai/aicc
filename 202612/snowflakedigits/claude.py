# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import threading
import time
import gc
from bisect import bisect_left, bisect_right
from math import isqrt, log10
from fractions import Fraction
from itertools import compress

LIMIT = 10 ** 13
BG_MAXENT = 1300000
ROUND_MAXENT = 5500000
GLOBAL_MAXENT = 15000000
KMAX = 22
INF = 10 ** 9
W = 2048
BUILD_SOFT = 7.0
BUILD_HARD = 10.0
SOLVE_END = 19.5
HARD_END = 25.0
CAP_COUNT = 40000

PR = []
TABS = {}
LOCK = threading.Lock()
BUSY = [False]


class Abort(Exception):
    pass


def _root_limit(e):
    b = int(round(LIMIT ** (1.0 / e)))
    while b ** e > LIMIT:
        b -= 1
    while (b + 1) ** e <= LIMIT:
        b += 1
    return b


ROOT = [0, LIMIT] + [_root_limit(e) for e in range(2, 44)]


def iroot(v, e):
    r = int(round(v ** (1.0 / e)))
    while r > 0 and r ** e > v:
        r -= 1
    while (r + 1) ** e <= v:
        r += 1
    return r


def ensure_primes():
    global PR
    if PR:
        return
    N = 2000100
    s = bytearray([1]) * (N + 1)
    s[0] = 0
    s[1] = 0
    for i in range(2, isqrt(N) + 1):
        if s[i]:
            s[i * i::i] = bytes(len(range(i * i, N + 1, i)))
    PR = list(compress(range(N + 1), s))


class Table(object):
    def __init__(self, d):
        self.d = d
        self.T = {}
        self.levels = [[]]
        self.K = 0
        self.times = []
        self.done = False
        self.pen = 1.0
        self.final_K = -1
        self.expr_memo = {}
        self.scan_memo = {}
        self.cap = 1
        self.pref = [[]]
        self.candS = []
        self.R = []
        self.bigR = []
        self.eA = 1.5
        self.eB = 2.0

    # ---------- construction ----------
    def build_next(self, abort=None):
        k = self.K + 1
        t0 = time.time()
        T = self.T
        L = self.levels
        d = self.d
        new = set()
        add = new.add
        upd = new.update
        lit = int(str(d) * k)
        if lit <= LIMIT:
            add(lit)
        for i in range(1, k // 2 + 1):
            j = k - i
            Li = L[i]
            Lj = L[j]
            nj = len(Lj)
            if not Li or not nj:
                continue
            exps = Lj[:bisect_right(Lj, 43)]
            for x in Li:
                if abort is not None and abort():
                    raise Abort()
                upd(map(x.__add__, Lj))
                upd(map(abs, map(x.__rsub__, Lj)))
                if x > 1:
                    hi = bisect_right(Lj, LIMIT // x)
                    if hi:
                        upd(map(x.__mul__, Lj if hi >= nj else Lj[:hi]))
                    lo = bisect_left(Lj, x)
                    if lo < nj:
                        upd([y // x for y in (Lj[lo:] if lo else Lj) if not y % x])
                    hi = bisect_right(Lj, x)
                    if hi:
                        upd([x // y for y in (Lj if hi >= nj else Lj[:hi]) if not x % y])
                    if x * x <= LIMIT:
                        for y in exps:
                            if y < 2:
                                continue
                            v = x ** y
                            if v > LIMIT:
                                break
                            add(v)
                    if x <= 43:
                        hi = bisect_right(Lj, ROOT[x])
                        if hi:
                            upd([y ** x for y in (Lj if hi >= nj else Lj[:hi])])
        if abort is not None and abort():
            raise Abort()
        lv = [v for v in new if v not in T and 0 < v <= LIMIT]
        del new
        lv.sort()
        T.update(dict.fromkeys(lv, k))
        L.append(lv)
        self.K = k
        self.times.append(time.time() - t0)

    def predict(self):
        K = self.K
        if K < 3:
            return 0.0, 60.0
        L = self.levels
        n1 = len(L[K])
        n0 = max(1, len(L[K - 1]))
        g = n1 / float(n0)
        if g < 1.3:
            g = 1.3
        t1 = self.times[-1]
        tp = self.times[-2]
        if tp > 0.01:
            r = t1 / tp
            if r < 2.0:
                r = 2.0
            elif r > 15.0:
                r = 15.0
        else:
            r = 7.0
        if r < g:
            r = g
        return t1 * r * 1.3 * self.pen, n1 * g

    def next_info(self):
        pt, ps = self.predict()
        return pt, len(self.T) + ps

    def finalize(self):
        K = self.K
        if self.final_K == K:
            return
        L = self.levels
        Tg = self.T.get
        cend = [0]
        c = 0
        for i in range(1, K + 1):
            c += len(L[i])
            cend.append(c)
        cap = 1
        for i in range(1, K + 1):
            if cend[i] <= CAP_COUNT:
                cap = i
            else:
                break
        self.cap = cap
        pref = [[]]
        acc = []
        for i in range(1, cap + 1):
            acc = acc + L[i]
            pref.append(acc)
        self.pref = pref
        self.candS = sorted(acc)
        R = []
        for i in range(1, K + 1):
            li = L[i]
            hi = bisect_right(li, W)
            if i > 3 and len(R) + hi > 450:
                break
            for v in li[:hi]:
                R.append((i, v))
        self.R = R
        big = []
        for i in range(1, min(K, 6) + 1):
            li = L[i]
            for v in li[bisect_right(li, W):]:
                big.append((i, v))
            if len(big) >= 12:
                break
        self.bigR = big[:12]
        means = {}
        K1 = K + 1
        for kd in (1, 2, 3):
            lo = 10 ** kd
            hi = lo * 10
            tot = 0
            miss = 0
            for v in range(lo, hi):
                cc = Tg(v)
                if cc is None:
                    miss += 1
                    tot += K1
                else:
                    tot += cc
            if miss * 40 <= hi - lo:
                means[kd] = tot / float(hi - lo)
        if 3 in means and 2 in means:
            A = means[3] - means[2]
            ax = 3.68
            ay = means[3]
        elif 2 in means and 1 in means:
            A = means[2] - means[1]
            ax = 2.68
            ay = means[2]
        elif 1 in means:
            A = 1.5
            ax = 1.68
            ay = means[1]
        else:
            A = 1.5
            ax = 1.0
            ay = 4.0
        if A < 1.1:
            A = 1.1
        if A > 2.4:
            A = 2.4
        self.eA = A
        self.eB = ay - A * ax
        self.scan_memo = {}
        self.final_K = K

    # ---------- expressions for table values ----------
    def expr(self, v):
        memo = self.expr_memo
        s = memo.get(v)
        if s is not None:
            return s
        k = self.T[v]
        ds = str(self.d)
        if v == int(ds * k):
            s = ds * k
        else:
            s = None
            for i in range(1, k // 2 + 1):
                s = self._split(v, i, k - i)
                if s is not None:
                    break
            if s is None:
                raise ValueError('no split')
        memo[v] = s
        return s

    def _split(self, v, i, j):
        Tg = self.T.get
        E = self.expr
        for x in self.levels[i]:
            y = v - x
            if y > 0 and Tg(y, 99) <= j:
                return '(' + E(x) + '+' + E(y) + ')'
            y = v + x
            if Tg(y, 99) <= j:
                return '(' + E(y) + '-' + E(x) + ')'
            y = x - v
            if y > 0 and Tg(y, 99) <= j:
                return '(' + E(x) + '-' + E(y) + ')'
            if x > 1:
                if v % x == 0:
                    y = v // x
                    if Tg(y, 99) <= j:
                        return '(' + E(x) + '*' + E(y) + ')'
                    if v > x:
                        t = v
                        e = 0
                        while t % x == 0:
                            t //= x
                            e += 1
                        if t == 1 and e >= 2 and Tg(e, 99) <= j:
                            return '(' + E(x) + '^' + E(e) + ')'
                y = v * x
                if Tg(y, 99) <= j:
                    return '(' + E(y) + '/' + E(x) + ')'
                if x % v == 0:
                    y = x // v
                    if y > 1 and Tg(y, 99) <= j:
                        return '(' + E(x) + '/' + E(y) + ')'
                if x <= 43 and v > 1:
                    r = iroot(v, x)
                    if r >= 2 and r ** x == v and Tg(r, 99) <= j:
                        return '(' + E(r) + '^' + E(x) + ')'
        return None

    def E(self, v):
        if v in self.T:
            return self.expr(v)
        m = self.scan_memo[v]
        op, x, y = m[2]
        return '(' + self.expr(x) + op + self.expr(y) + ')'

    # ---------- heuristics ----------
    def est(self, u):
        lg = log10(u)
        e = self.eA * lg + self.eB
        if lg > 8.0:
            t = lg - 8.0
            e += 0.5 * t * t
        k1 = self.K + 1.0
        return e if e > k1 else k1

    def scan(self, u, imax):
        memo = self.scan_memo
        m = memo.get(u)
        if m is not None:
            if m[0] >= imax:
                return m
            best = m[1]
            form = m[2]
        else:
            best = INF
            form = None
        T = self.T
        Tk = T.keys()
        Tg = T.get
        cand = self.pref[imax]
        for y in Tk & [u - x for x in cand]:
            c = T[y] + T[u - y]
            if c < best:
                best = c
                form = ('+', y, u - y)
        for y in Tk & [u + x for x in cand]:
            c = T[y] + T[y - u]
            if c < best:
                best = c
                form = ('-', y, y - u)
        for y in Tk & [x - u for x in cand]:
            c = T[y] + T[y + u]
            if c < best:
                best = c
                form = ('-', y + u, y)
        for x in [x for x in cand if not u % x]:
            if x > 1:
                cy = Tg(u // x)
                if cy is not None:
                    c = cy + T[x]
                    if c < best:
                        best = c
                        form = ('*', x, u // x)
        lim = LIMIT // u
        if lim >= 2:
            cs = self.candS
            hi = bisect_right(cs, lim)
            src = cs[:hi] if hi <= len(cand) else cand
            for y in Tk & [u * x for x in src]:
                x = y // u
                if x > 1:
                    c = T[y] + T[x]
                    if c < best:
                        best = c
                        form = ('/', y, x)
        if m is None and u > 3:
            for e in range(2, 44):
                r = int(round(u ** (1.0 / e)))
                if r < 2:
                    break
                for rr in (r - 1, r, r + 1):
                    if rr >= 2 and rr ** e == u:
                        cr = Tg(rr)
                        ce = Tg(e)
                        if cr is not None and ce is not None and cr + ce < best:
                            best = cr + ce
                            form = ('^', rr, e)
        m = (imax, best, form)
        memo[u] = m
        return m

    def cost2(self, u, b, deep):
        if b <= self.K:
            return None
        imax = b // 2
        if imax > self.cap:
            imax = self.cap
        if not deep:
            e = int(self.est(u) * 0.5)
            if e < 4:
                e = 4
            if e < imax:
                imax = e
        if imax < 1:
            imax = 1
        c = self.scan(u, imax)[1]
        return c if c <= b else None


def window_factors(n, offs):
    fac = {}
    for o in offs:
        fac[o] = []
    lim = isqrt(n + W)
    np_ = bisect_right(PR, lim)
    ns = bisect_right(PR, 2 * W)
    if ns > np_:
        ns = np_
    for idx in range(ns):
        p = PR[idx]
        rho = n % p
        start = rho - p * ((rho + W) // p)
        for off in range(start, W + 1, p):
            if off in fac:
                fac[off].append(p)
    if np_ > ns:
        pl = PR[ns:np_]
        rs = [n % p for p in pl]
        hits = [(p, r) for p, r in zip(pl, rs) if r <= W or p - r <= W]
        for p, r in hits:
            off = r if r <= W else r - p
            if off in fac:
                fac[off].append(p)
    return fac


def divisors(M, plist):
    divs = [1]
    m = M
    for p in plist:
        if m % p:
            continue
        base = divs
        addl = []
        pk = 1
        while m % p == 0:
            m //= p
            pk *= p
            addl.extend([x * pk for x in base])
        divs = base + addl
    if m > 1:
        divs = divs + [x * m for x in divs]
    return divs


def plan_expr(tab, plan):
    kind, r, a, q = plan
    E = tab.E
    if a:
        prod = '(' + E(a) + '*' + E(q) + ')'
    else:
        prod = E(q)
    if kind == 0:
        return prod
    if kind == 1:
        return '(' + prod + '+' + E(r) + ')'
    if kind == -1:
        return '(' + prod + '-' + E(r) + ')'
    return '(' + E(r) + '-' + prod + ')'


def solve_target(tab, n, deadline):
    T = tab.T
    if n in T:
        return tab.expr(n)
    K = tab.K
    K1 = K + 1
    Tg = T.get
    est = tab.est
    m0 = tab.scan(n, tab.cap)
    best = m0[1]
    plan = None
    if best > K + 2:
        now = time.time()
        gen_deadline = now + 0.35 * max(0.0, deadline - now)
        cands = []

        def handle(M, plist, cr, kind, r):
            nonlocal best, plan
            if cr:
                cM = Tg(M)
                if cM is not None:
                    if cr + cM < best:
                        best = cr + cM
                        plan = (kind, r, 0, M)
                elif cr + K1 < best:
                    cands.append((cr + est(M), cr, kind, r, 0, M, 1))
            for a in divisors(M, plist):
                if a < 2 or a * a > M:
                    continue
                q = M // a
                ca = Tg(a)
                cq = Tg(q)
                if ca is not None:
                    if cq is not None:
                        tot = cr + ca + cq
                        if tot < best:
                            best = tot
                            plan = (kind, r, a, q)
                    else:
                        p = cr + ca
                        if p + K1 < best:
                            cands.append((p + est(q), p, kind, r, a, q, 1))
                elif cq is not None:
                    p = cr + cq
                    if p + K1 < best:
                        cands.append((p + est(a), p, kind, r, a, q, 2))
                else:
                    if cr + K1 + K1 < best:
                        cands.append((cr + est(a) + est(q), cr, kind, r, a, q, 3))

        offs = {0: 0}
        maxcr = best - K - 2
        for c, v in tab.R:
            if c > maxcr:
                break
            offs[v] = c
            offs[-v] = c
        fac = window_factors(n, offs)
        handle(n, fac[0], 0, 0, 0)
        for c, v in tab.R:
            if c > best - K - 2:
                break
            handle(n - v, fac[v], c, 1, v)
            handle(n + v, fac[-v], c, -1, v)
        for c, v in tab.bigR:
            if c > best - K - 2:
                break
            if time.time() > gen_deadline:
                break
            for kind, M in ((1, n - v), (-1, n + v), (2, v - n)):
                if M < 2 or (kind != 1 and M > 4 * n):
                    continue
                pl = PR[:bisect_right(PR, isqrt(M))]
                handle(M, [p for p in pl if not M % p], c, kind, v)
        cands.sort()
        timeup = False
        for deep in (False, True):
            for key, p, kind, r, a, q, mask in cands:
                if mask == 3:
                    if p + K1 + K1 >= best:
                        continue
                    if time.time() > deadline:
                        timeup = True
                        break
                    c1 = tab.cost2(a, best - 1 - p - K1, deep)
                    if c1 is None:
                        continue
                    c2 = tab.cost2(q, best - 1 - p - c1, deep)
                    if c2 is None:
                        continue
                    best = p + c1 + c2
                    plan = (kind, r, a, q)
                else:
                    if p + K1 >= best:
                        continue
                    if time.time() > deadline:
                        timeup = True
                        break
                    u = q if mask == 1 else a
                    c1 = tab.cost2(u, best - 1 - p, deep)
                    if c1 is None:
                        continue
                    best = p + c1
                    plan = (kind, r, a, q)
            if timeup:
                break
    if plan is not None:
        return plan_expr(tab, plan)
    if m0[2] is not None:
        return tab.E(n)
    return None


def fallback(tab, n):
    T = tab.T
    Tg = T.get
    cs = tab.candS
    s = isqrt(n)
    lo = bisect_left(cs, max(2, s // 8))
    hi = bisect_right(cs, s * 8)
    sel = cs[lo:hi]
    if len(sel) > 80:
        sel.sort(key=T.__getitem__)
        sel = sel[:80]
    best = INF
    plan = None
    im = min(tab.cap, 5)
    for a in sel:
        if a < 2 or a >= n:
            continue
        q, r = divmod(n, a)
        if q < 1:
            continue
        tot = T[a]
        cq = Tg(q)
        if cq is None:
            cq = tab.scan(q, im)[1]
        if cq >= INF:
            continue
        tot += cq
        if r:
            cr = Tg(r)
            if cr is None:
                cr = tab.scan(r, im)[1]
            if cr >= INF:
                continue
            tot += cr
        if tot < best:
            best = tot
            plan = (1 if r else 0, r, a, q)
    return plan


def chain_expr(tab, n, depth):
    T = tab.T
    if n in T:
        return tab.expr(n)
    if depth > 14:
        raise ValueError('depth')
    m = tab.scan(n, min(tab.cap, 5))
    if m[2] is not None:
        return tab.E(n)
    cs = tab.candS
    s = isqrt(n)
    i = bisect_right(cs, s) - 1
    while i >= 0 and cs[i] < 2:
        i -= 1
    if i < 0:
        raise ValueError('no base')
    a = cs[i]
    q, r = divmod(n, a)
    e = '(' + tab.expr(a) + '*' + chain_expr(tab, q, depth + 1) + ')'
    if r:
        e = '(' + e + '+' + chain_expr(tab, r, depth + 1) + ')'
    return e


def verify(s, d, target):
    try:
        if not s or len(s) > 500:
            return False
        n = len(s)
        ds = str(d)
        BIG = 10 ** 60
        pos = [0]

        def chk(v):
            if abs(v.numerator) > BIG or v.denominator > BIG:
                raise ValueError('size')
            return v

        def parse_atom():
            p = pos[0]
            if p < n and s[p] == '(':
                pos[0] = p + 1
                v = parse_expr()
                p = pos[0]
                if p >= n or s[p] != ')':
                    raise ValueError('paren')
                pos[0] = p + 1
                return v
            st = p
            while p < n and s[p] == ds:
                p += 1
            if p == st:
                raise ValueError('atom')
            pos[0] = p
            return chk(Fraction(int(s[st:p])))

        def parse_pow():
            b = parse_atom()
            p = pos[0]
            if p < n and s[p] == '^':
                pos[0] = p + 1
                e = parse_pow()
                if e.denominator != 1 or abs(e.numerator) > 64:
                    raise ValueError('exp')
                e = e.numerator
                if b == 0:
                    if e < 0:
                        raise ValueError('zero')
                    return Fraction(1) if e == 0 else Fraction(0)
                return chk(b ** e)
            return b

        def parse_term():
            v = parse_pow()
            while pos[0] < n and s[pos[0]] in '*/':
                op = s[pos[0]]
                pos[0] += 1
                w = parse_pow()
                if op == '*':
                    v = chk(v * w)
                else:
                    if w == 0:
                        raise ValueError('div0')
                    v = chk(v / w)
            return v

        def parse_expr():
            v = parse_term()
            while pos[0] < n and s[pos[0]] in '+-':
                op = s[pos[0]]
                pos[0] += 1
                w = parse_term()
                if op == '+':
                    v = chk(v + w)
                else:
                    v = chk(v - w)
            return v

        val = parse_expr()
        if pos[0] != n:
            return False
        return val == target
    except Exception:
        return False


def prepare_table(d, t0):
    tab = TABS[d]
    while tab.K < KMAX:
        pt, tot = tab.next_info()
        if tab.K >= 5 and tot > ROUND_MAXENT:
            break
        now = time.time()
        if tab.K >= 6 and now + pt > t0 + BUILD_SOFT:
            break
        if tab.K >= 5 and tot > BG_MAXENT:
            others = 0
            for x in TABS:
                if x != d:
