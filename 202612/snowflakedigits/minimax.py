# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
# bot author: Claude Sonnet 4.5 (Anthropic)
# SnowflakeDigits tournament bot.
# Strategy: per-digit dynamic-programming value tables (minimal-cost expression for
# every reachable value, built level by level in number of digit characters), plus a
# meet-in-the-middle target solver that combines table entries with factorisation,
# magnitude-bucketed range scans and a bounded three-part deep search.

import os
import sys
import socket
import threading
import time
from fractions import Fraction

HOST = 'localhost'
PORT = 7474

SIZE_LIM = 10 ** 60
MAG = 10 ** 20
FRAC_MAG = 10 ** 6
FRAC_MAG_HI = 1000
FRAC_GUARD = 10 ** 7
HIGH_COST = 10
FRAC_LIST_COST = 8
POW_LO = -64
POW_HI = 64

MAX_TABLE = 1800000
MAX_TOTAL = 3600000
PRE_LEVEL = 10
ROUND_LEVEL = 12
BUILD_BUDGET = 11.0
SOLVE_DEADLINE = 23.0
DIV_COST = 8
BOUND_MIN = 10 ** 7
DEEP_I = 6
DEEP_K = 4
DEEP_THRESH = 13
DEEP_WORK = 400000


# ---------------------------------------------------------------- utilities

def decade(v):
    if type(v) is int:
        x = v if v >= 0 else -v
    else:
        n = v.numerator
        d = v.denominator
        a = n if n >= 0 else -n
        x = a if a > d else d
    if x == 0:
        return 0
    return len(str(x)) - 1


def powval(base, e):
    """Exact value of base**e for an integer exponent e, or None if out of range."""
    if e == 0:
        return 1
    if e == 1:
        return base
    if base == 0:
        return 0 if e > 0 else None
    if type(base) is int:
        bl = (base if base > 0 else -base).bit_length()
    else:
        n = base.numerator
        dd = base.denominator
        a = n if n > 0 else -n
        an = a.bit_length()
        dn = dd.bit_length()
        bl = an if an > dn else dn
    k = e if e > 0 else -e
    if k * bl > 80:
        return None
    if e > 0:
        return base ** e
    if type(base) is int:
        return Fraction(1, base ** k)
    return Fraction(1, 1) / (base ** k)


def iroot(n, k):
    if n < 0 or k < 2:
        return None
    if n == 0:
        return 0
    if n == 1:
        return 1
    hi = 1 << ((n.bit_length() + k - 1) // k)
    lo = 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if mid ** k <= n:
            lo = mid
        else:
            hi = mid - 1
    if lo ** k == n:
        return lo
    return None


def power_bases(T, e):
    """All rational bases b with b**e == T (T positive)."""
    if e == 0:
        return ()
    if e == 1:
        return (T,)
    if e > 1:
        r = iroot(T, e)
        if r is None:
            return ()
        if (e & 1) == 0 and r > 0:
            return (r, -r)
        return (r,)
    k = -e
    if k == 1:
        return (Fraction(1, T),)
    r = iroot(T, k)
    if r is None:
        return ()
    if (k & 1) == 0:
        return (Fraction(1, r), Fraction(-1, r))
    return (Fraction(1, r),)


_primes = None
_primes_lock = threading.Lock()


def ensure_primes():
    global _primes
    if _primes is not None:
        return
    with _primes_lock:
        if _primes is not None:
            return
        n = 1000000
        s = bytearray(b'\x01') * (n + 1)
        s[0] = 0
        s[1] = 0
        i = 2
        while i * i <= n:
            if s[i]:
                s[i * i::i] = bytearray(len(s[i * i::i]))
            i += 1
        _primes = [i for i in range(n + 1) if s[i]]


def divisors_of(n):
    ensure_primes()
    m = n
    f = []
    for p in _primes:
        if p * p > m:
            break
        if m % p == 0:
            e = 0
            while m % p == 0:
                m //= p
                e += 1
            f.append((p, e))
    if m > 1:
        f.append((m, 1))
    divs = [1]
    for p, e in f:
        base = divs
        divs = []
        pw = 1
        for _ in range(e + 1):
            for x in base:
                divs.append(x * pw)
            pw *= p
    return divs


def in_size(v):
    if type(v) is int:
        return -SIZE_LIM <= v <= SIZE_LIM
    return -SIZE_LIM <= v.numerator <= SIZE_LIM and v.denominator <= SIZE_LIM


def req_vals(target, a):
    """Values R with a op R == target (or R op a == target); index encodes the form."""
    out = [target - a, a - target, target + a]
    if a != 0:
        if type(a) is int:
            if target % a == 0:
                out.append(target // a)
            elif -FRAC_GUARD <= a <= FRAC_GUARD:
                out.append(Fraction(target, a))
            else:
                out.append(None)
            out.append(a * target)
            if a % target == 0:
                out.append(a // target)
            elif -FRAC_GUARD <= a <= FRAC_GUARD:
                out.append(Fraction(a, target))
            else:
                out.append(None)
        else:
            out.append(target / a)
            out.append(a * target)
            out.append(a / target)
    else:
        out.append(None)
        out.append(None)
        out.append(None)
    return out


def combine(e1, e2, f):
    """Expression for 'a op R' given expression e1 for a, e2 for R and form f."""
    if f == 0:
        return '(' + e1 + '+' + e2 + ')'
    if f == 1:
        return '(' + e1 + '-' + e2 + ')'
    if f == 2:
        return '(' + e2 + '-' + e1 + ')'
    if f == 3:
        return '(' + e1 + '*' + e2 + ')'
    if f == 4:
        return '(' + e2 + '/' + e1 + ')'
    return '(' + e1 + '/' + e2 + ')'


def sane(e, d):
    if not e or len(e) > 500:
        return False
    ds = str(d)
    for ch in e:
        if ch.isdigit():
            if ch != ds:
                return False
        elif ch not in '+-*/^()':
            return False
    return True


# ---------------------------------------------------------------- value table

class Table(object):
    def __init__(self, d):
        self.d = d
        self.info = {}
        self.vals = {}
        self.cb = {}
        self.fracs = []
        self.exps = []
        self.level = 0
        self.top = 0
        self.state = None
        self.count = 0

    def _register(self, v, c, e):
        self.info[v] = (c, e)
        self.vals.setdefault(c, []).append(v)
        k = decade(v)
        dmap = self.cb.get(c)
        if dmap is None:
            dmap = self.cb[c] = {}
        lst = dmap.get(k)
        if lst is None:
            lst = dmap[k] = []
        lst.append(v)
        if type(v) is not int:
            if c <= FRAC_LIST_COST:
                self.fracs.append((v, c, e))
        elif POW_LO <= v <= POW_HI:
            self.exps.append((v, c, e))
        if c > self.top:
            self.top = c
        self.count += 1

    def build_step(self, deadline, max_ops):
        info = self.info
        if self.state is None:
            if self.count >= MAX_TABLE:
                return False
            c = self.level + 1
            s = str(self.d) * c
            lit = int(s)
            if lit not in info:
                self._register(lit, c, s)
            self.state = [c, c // 2, 0, 0]
        c, i, ai, bi = self.state
        if c > self.top:
            self.top = c
        vals = self.vals
        fracs = self.fracs
        exps = self.exps
        newlist = vals.setdefault(c, [])
        dmap = self.cb.setdefault(c, {})
        mg = MAG
        fm = FRAC_MAG
        fh = FRAC_MAG_HI
        hc = HIGH_COST
        flc = FRAC_LIST_COST
        cnt = [self.count]

        def add(v, op, ea, eb):
            if type(v) is int:
                if v > mg or v < -mg:
                    return
            else:
                n = v.numerator
                dd = v.denominator
                if c < hc:
                    if n > fm or n < -fm or dd > fm:
                        return
                else:
                    if n > fh or n < -fh or dd > fh:
                        return
            e = '(' + ea + op + eb + ')'
            info[v] = (c, e)
            newlist.append(v)
            k = decade(v)
            lst = dmap.get(k)
            if lst is None:
                lst = dmap[k] = []
            lst.append(v)
            if type(v) is not int:
                if c <= flc:
                    fracs.append((v, c, e))
            elif POW_LO <= v <= POW_HI:
                exps.append((v, c, e))
            cnt[0] += 1

        ops = 0
        stop = False
        while not stop:
            if ops >= max_ops or time.time() >= deadline:
                stop = True
                break
            j = c - i
            la = vals.get(i)
            if la is None:
                la = ()
            lb = vals.get(j)
            if lb is None:
                lb = ()
            na = len(la)
            nb = na if i == j else len(lb)
            if i == j and bi < ai:
                bi = ai
            while ai < na:
                a = la[ai]
                ea = info[a][1]
                tia = type(a) is int
                while bi < nb:
                    b = lb[bi]
                    ops += 8
                    v = a + b
                    if v not in info:
                        add(v, '+', ea, info[b][1])
                    v = a - b
                    if v not in info:
                        add(v, '-', ea, info[b][1])
                    v = b - a
                    if v not in info:
                        add(v, '-', info[b][1], ea)
                    v = a * b
                    if v not in info:
                        add(v, '*', ea, info[b][1])
                    if b != 0:
                        if tia and type(b) is int:
                            if a % b == 0:
                                v = a // b
                                if v not in info:
                                    add(v, '/', ea, info[b][1])
                            elif -FRAC_GUARD <= a <= FRAC_GUARD and -FRAC_GUARD <= b <= FRAC_GUARD:
                                v = Fraction(a, b)
                                if v not in info:
                                    add(v, '/', ea, info[b][1])
                        else:
                            v = a / b
                            if v not in info:
                                add(v, '/', ea, info[b][1])
                    if a != 0:
                        if tia and type(b) is int:
                            if b % a == 0:
                                v = b // a
                                if v not in info:
                                    add(v, '/', info[b][1], ea)
                            elif -FRAC_GUARD <= a <= FRAC_GUARD and -FRAC_GUARD <= b <= FRAC_GUARD:
                                v = Fraction(b, a)
                                if v not in info:
                                    add(v, '/', info[b][1], ea)
                        else:
                            v = b / a
                            if v not in info:
                                add(v, '/', info[b][1], ea)
                    if type(b) is int and POW_LO <= b <= POW_HI:
                        v = powval(a, b)
                        if v is not None and v not in info:
                            add(v, '^', ea, info[b][1])
                    if tia and POW_LO <= a <= POW_HI:
                        v = powval(b, a)
                        if v is not None and v not in info:
                            add(v, '^', info[b][1], ea)
                    bi += 1
                    if ops >= max_ops or ((ops & 2047) == 0 and time.time() >= deadline):
                        stop = True
                        break
                if stop:
                    break
                ai += 1
                bi = ai if i == j else 0
            if stop:
                break
            i -= 1
            if i < 1:
                self.level = c
                self.state = None
                self.count = cnt[0]
                return True
            ai = 0
            bi = 0
        self.state = [c, i, ai, bi]
        self.count = cnt[0]
        return False

    # ------------------------------------------------------------ searching

    def solve(self, T, deadline):
        info = self.info
        bc = None
        be = None
        r = info.get(T)
        if r is not None:
            bc = r[0]
            be = r[1]

        for e, ce, ee in self.exps:
            if e == 0 or e == 1:
                continue
            if bc is not None and ce + 1 >= bc:
                continue
            for base in power_bases(T, e):
                r = info.get(base)
                if r is not None:
                    tot = ce + r[0]
                    if bc is None or tot < bc:
                        bc = tot
                        be = '(' + r[1] + '^' + ee + ')'

        for dv in divisors_of(T):
            q = T // dv
            for s1, s2 in ((dv, q), (-dv, -q)):
                r1 = info.get(s1)
                if r1 is None:
                    continue
                r2 = info.get(s2)
                if r2 is None:
                    continue
                tot = r1[0] + r2[0]
                if bc is None or tot < bc:
                    bc = tot
                    be = '(' + r1[1] + '*' + r2[1] + ')'

        for fv, fc, fe in self.fracs:
            if bc is not None and fc + 1 >= bc:
                break
            if fv == 0:
                continue
            r2 = info.get(T / fv)
            if r2 is not None:
                tot = fc + r2[0]
                if bc is None or tot < bc:
                    bc = tot
                    be = '(' + fe + '*' + r2[1] + ')'

        hi = T + (T if T > BOUND_MIN else BOUND_MIN)
        klo = decade(T // 2)
        khi = decade(hi)
        maxc = self.top
        for c in range(1, maxc + 1):
            if bc is not None and c + 1 >= bc:
                break
            dmap = self.cb.get(c)
            if not dmap:
                continue
            if time.time() > deadline:
                break
            for k in range(klo, khi + 1):
                lst = dmap.get(k)
                if not lst:
                    continue
                for a in lst:
                    av = a if a >= 0 else -a
                    if 2 * av < T or av > hi:
                        continue
                    r2 = info.get(T - a)
                    if r2 is not None:
                        tot = c + r2[0]
                        if bc is None or tot < bc:
                            bc = tot
                            be = '(' + info[a][1] + '+' + r2[1] + ')'
                    r2 = info.get(a - T)
                    if r2 is not None:
                        tot = c + r2[0]
                        if bc is None or tot < bc:
                            bc = tot
                            be = '(' + info[a][1] + '-' + r2[1] + ')'
                    r2 = info.get(T + a)
                    if r2 is not None:
                        tot = c + r2[0]
                        if bc is None or tot < bc:
                            bc = tot
                            be = '(' + r2[1] + '-' + info[a][1] + ')'

        for c in range(1, DIV_COST + 1):
            if bc is not None and c + 1 >= bc:
                break
            lst = self.vals.get(c)
            if not lst:
                continue
            for s in lst:
                if s == 0:
                    continue
                r2 = info.get(T * s)
                if r2 is not None:
                    tot = c + r2[0]
                    if bc is None or tot < bc:
                        bc = tot
                        be = '(' + r2[1] + '/' + info[s][1] + ')'

        return bc, be

    def deep(self, T, bc, be, deadline, wlimit):
        info = self.info
        vals = self.vals
        work = 0
        for i in range(1, DEEP_I + 1):
            la = vals.get(i)
            if not la:
                continue
            for a in la:
                ra = info[a]
                ca = ra[0]
                if bc is not None and ca + 2 >= bc:
                    continue
                ea = ra[1]
                for R, f1 in zip(req_vals(T, a), (0, 1, 2, 3, 4, 5)):
                    if R is None or R == 0:
                        continue
                    if not in_size(R):
                        continue
                    for k in range(1, DEEP_K + 1):
                        lb = vals.get(k)
                        if not lb:
                            continue
                        for b in lb:
                            rb = info[b]
                            cb2 = rb[0]
                            if bc is not None and ca + cb2 + 1 >= bc:
                                continue
                            eb = rb[1]
                            for c, f2 in zip(req_vals(R, b), (0, 1, 2, 3, 4, 5)):
                                if c is None:
                                    continue
                                x = info.get(c)
                                if x is not None:
                                    tot = ca + cb2 + x[0]
                                    if bc is None or tot < bc:
                                        bc = tot
                                        be = combine(ea, combine(eb, x[1], f2), f1)
                        work += len(lb)
                        if work > wlimit or time.time() > deadline:
                            return bc, be
                work += 1
        return bc, be


# ---------------------------------------------------------------- table cache

tables = {}
_tlock = threading.Lock()


def get_table(d):
    with _tlock:
        t = tables.get(d)
        if t is None:
            t = Table(d)
            tables[d] = t
        return t


def total_count():
    with _tlock:
        return sum(t.count for t in tables.values())


class Builder(threading.Thread):
    def __init__(self):
        threading.Thread.__init__(self)
        self.daemon = True
        self.pause = threading.Event()
        self.idle = threading.Event()
        self.idle.set()
        self.stop = False

    def run(self):
        try:
            ensure_primes()
        except Exception:
            pass
        d = 1
        while not self.stop:
            if self.pause.is_set():
                self.idle.set()
                time.sleep(0.02)
                continue
            self.idle.clear()
            try:
                t = get_table(d)
                if (t.level < PRE_LEVEL and t.count < MAX_TABLE
                        and total_count() < MAX_TOTAL):
                    t.build_step(time.time() + 0.25, 250000)
            except Exception:
                pass
            d = d % 9 + 1
        self.idle.set()


# ---------------------------------------------------------------- round logic

def solve_round(tab, targets, t0, d):
    deadline = t0 + SOLVE_DEADLINE
    bdead = t0 + BUILD_BUDGET
    if time.time() < bdead:
        while (tab.level < ROUND_LEVEL and tab.count < MAX_TABLE
               and time.time() < bdead):
            try:
                tab.build_step(bdead, 500000)
            except Exception:
                break

    n = len(targets)
    res = [None] * n
    order = sorted(range(n), key=lambda i: (len(str(targets[i])), targets[i]))
    for idx in order:
        if time.time() >= deadline:
            break
        try:
            res[idx] = tab.solve(targets[idx], deadline)
        except Exception:
            res[idx] = None

    cand = [i for i in range(n) if res[i] is None or res[i][0] > DEEP_THRESH]
    cand.sort(key=lambda i: (res[i] is not None,
                             -(res[i][0] if res[i] is not None else 0)))
    for idx in cand:
        now = time.time()
        if now >= deadline - 0.2:
            break
        cur = res[idx]
        bc = cur[0] if cur else None
        be = cur[1] if cur else None
        try:
            nb = tab.deep(targets[idx], bc, be, deadline, DEEP_WORK)
        except Exception:
            nb = (bc, be)
        if nb[0] is not None and (bc is None or nb[0] < bc):
            res[idx] = nb

    out = []
    ds = str(d)
    for i in range(n):
        e = None
        if res[i] is not None and res[i][1]:
            e = res[i][1]
        if not e or not sane(e, d):
            e = ds
        out.append(e)
    return out


def do_round(sock, builder, rd):
    d = rd['d']
    targets = rd['t']
    rnum = rd['r']
    t0 = rd['t0']
    t1 = time.time()
    while not builder.idle.is_set() and time.time() - t1 < 1.0:
        time.sleep(0.005)
    try:
        tab = get_table(d)
        exprs = solve_round(tab, targets, t0, d)
    except Exception:
        exprs = [str(d)] * len(targets)
    out = []
    for i, e in enumerate(exprs):
        out.append('EXPR %d %d %s\n' % (rnum, i, e))
    try:
        sock.sendall(''.join(out).encode('ascii'))
    except Exception:
        pass
    builder.pause.clear()


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.stderr.write('BOTNAME missing\n')
        return 1
    try:
        sock = socket.create_connection((HOST, PORT))
    except Exception as ex:
        sys.stderr.write('connect failed: %r\n' % (ex,))
        return 1
    try:
        sock.sendall((name + '\n').encode('ascii'))
    except Exception:
        return 1

    rf = sock.makefile('rb')
    builder = Builder()
    builder.start()

    pending = None
    try:
        while True:
            raw = rf.readline()
            if not raw:
                break
            s = raw.decode('ascii', 'replace')
            while s and s[-1] in '\r\n':
                s = s[:-1]
            if not s:
                continue
            if pending is not None:
                if s.startswith('TARGET'):
                    p = s.split()
                    if len(p) >= 3:
                        try:
                            pending['t'].append(int(p[2]))
                        except ValueError:
                            pass
                    if len(pending['t']) >= pending['n']:
                        do_round(sock, builder, pending)
                        pending = None
                    continue
                pending = None
            if s.startswith('ROUND'):
                p = s.split()
                if len(p) >= 4:
                    try:
                        pending = {'r': int(p[1]), 'd': int(p[2]),
                                   'n': int(p[3]), 't': [],
                                   't0': time.time()}
                    except ValueError:
                        pending = None
                    if pending is not None:
                        builder.pause.set()
            elif s.startswith('TOURNAMENT_END'):
                break
    finally:
        builder.stop = True
        try:
            sock.close()
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
