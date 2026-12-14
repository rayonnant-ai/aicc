# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM-4.6
import os
import sys
import socket
import threading
import time
import math
from math import gcd
from fractions import Fraction

sys.setrecursionlimit(20000)

HOST = "localhost"
PORT = 7474
BOUND = 10 ** 12
CAPS = {2: 64, 3: 150, 4: 1200, 5: 5000, 6: 20000, 7: 15000, 8: 15000}
PAUSE = threading.Event()


def _ins(out, n, d2, a, op, b):
    if d2 < 0:
        n = -n
        d2 = -d2
    if n == 0:
        if 0 not in out:
            out[0] = "(" + a + op + b + ")"
        return
    g = gcd(-n if n < 0 else n, d2)
    if g > 1:
        n //= g
        d2 //= g
    if -BOUND <= n <= BOUND and d2 <= BOUND:
        k = n if d2 == 1 else (n, d2)
        if k not in out:
            out[k] = "(" + a + op + b + ")"


def _ins2(out, n, d2, a, op, b):
    if d2 < 0:
        n = -n
        d2 = -d2
    if -BOUND <= n <= BOUND and d2 <= BOUND:
        k = n if d2 == 1 else (n, d2)
        if k not in out:
            out[k] = "(" + a + op + b + ")"


def powr(an, ad, k):
    if k >= 0:
        if an == 0:
            return (1, 1) if k == 0 else (0, 1)
        if k == 0:
            return (1, 1)
        if k * max(1, abs(an).bit_length()) > 45 or k * max(1, ad.bit_length()) > 45:
            return None
        return (an ** k, ad ** k)
    if an == 0:
        return None
    kk = -k
    if kk * max(1, abs(an).bit_length()) > 45 or kk * max(1, ad.bit_length()) > 45:
        return None
    n2 = ad ** kk
    d2 = an ** kk
    if d2 < 0:
        n2 = -n2
        d2 = -d2
    return (n2, d2)


def gen_pairs(out, an, ad, aex, bn, bd, bex):
    abd = ad * bd
    anbd = an * bd
    bnad = bn * ad
    _ins(out, anbd + bnad, abd, aex, "+", bex)
    _ins(out, anbd - bnad, abd, aex, "-", bex)
    _ins(out, bnad - anbd, abd, bex, "-", aex)
    _ins(out, an * bn, abd, aex, "*", bex)
    if bn != 0:
        _ins(out, an * bd, ad * bn, aex, "/", bex)
    if an != 0:
        _ins(out, bn * ad, bd * an, bex, "/", aex)
    if bd == 1 and -64 <= bn <= 64:
        r = powr(an, ad, bn)
        if r:
            _ins2(out, r[0], r[1], aex, "^", bex)
    if ad == 1 and -64 <= an <= 64:
        r = powr(bn, bd, an)
        if r:
            _ins2(out, r[0], r[1], bex, "^", aex)


def prune(out, cap):
    if len(out) <= cap:
        return out
    res = {}
    buckets = {}
    for k, v in out.items():
        if type(k) is int and -2000 <= k <= 2000:
            res[k] = v
            continue
        if type(k) is int:
            n = k
            dd = 1
        else:
            n = k[0]
            dd = k[1]
        b = (dd == 1, abs(n).bit_length() // 4, dd.bit_length() // 4)
        lst = buckets.get(b)
        if lst is None:
            buckets[b] = [k]
        else:
            lst.append(k)
    if len(res) >= cap:
        return res
    lists = [l for l in buckets.values() if l]
    while len(res) < cap and lists:
        nxt = []
        for l in lists:
            if l:
                k = l.pop()
                res[k] = out[k]
                if len(res) >= cap:
                    break
            if l:
                nxt.append(l)
        lists = nxt
    return res


def build_small(L, d, n):
    out = {}
    ds = str(d)
    lit = int(ds * n)
    out[lit] = ds * n
    seeds = []
    for m in (n - 1, n - 2):
        if m >= 1:
            seeds.append((int(ds * m), ds * m))
    seeds.append((lit, ds * n))
    for sv, sx in seeds:
        gen_pairs(out, sv, 1, sx, d, 1, ds)
        for k2, wex in L[2].items():
            if type(k2) is int:
                wn = k2
                wd = 1
            else:
                wn = k2[0]
                wd = k2[1]
            gen_pairs(out, sv, 1, sx, wn, wd, wex)
    L[n] = out


def build_levels(d, deadline=None, pause=False):
    L = [None] * 13
    L[1] = {d: str(d)}
    ds = str(d)

    def pc():
        if pause and PAUSE.is_set():
            while PAUSE.is_set():
                time.sleep(0.02)

    done = 1
    for n in range(2, 9):
        out = {}
        lit = int(ds * n)
        out[lit] = ds * n
        for k, vex in L[n - 1].items():
            pc()
            if type(k) is int:
                gen_pairs(out, k, 1, vex, d, 1, ds)
            else:
                gen_pairs(out, k[0], k[1], vex, d, 1, ds)
        if n >= 4:
            L2 = L[2]
            for k, vex in L[n - 2].items():
                pc()
                if type(k) is int:
                    vn = k
                    vd = 1
                else:
                    vn = k[0]
                    vd = k[1]
                for k2, wex in L2.items():
                    if type(k2) is int:
                        wn = k2
                        wd = 1
                    else:
                        wn = k2[0]
                        wd = k2[1]
                    gen_pairs(out, vn, vd, vex, wn, wd, wex)
        if n >= 6 and len(L[n - 3]) * len(L[3]) <= 200000:
            for k, vex in L[n - 3].items():
                pc()
                if type(k) is int:
                    vn = k
                    vd = 1
                else:
                    vn = k[0]
                    vd = k[1]
                for k2, wex in L[3].items():
                    if type(k2) is int:
                        wn = k2
                        wd = 1
                    else:
                        wn = k2[0]
                        wd = k2[1]
                    gen_pairs(out, vn, vd, vex, wn, wd, wex)
        out = prune(out, CAPS.get(n, 50000))
        L[n] = out
        done = n
        if deadline is not None and time.monotonic() > deadline and n >= 6:
            break
    for n in range(done + 1, 13):
        build_small(L, d, n)
    return L


def _lk(get, n, d2):
    if d2 < 0:
        n = -n
        d2 = -d2
    if n == 0:
        return get(0)
    g = gcd(-n if n < 0 else n, d2)
    if g > 1:
        n //= g
        d2 //= g
    return get(n) if d2 == 1 else get((n, d2))


def split_search(T, L, deadline, maxc):
    for c in range(2, maxc + 1):
        if c <= 12:
            e = L[c].get(T)
            if e is not None:
                return (c, e)
        lo = c - 12
        if lo < 1:
            lo = 1
        hi = c - 1
        if hi > 12:
            hi = 12
        if hi < lo:
            continue
        for i in range(lo, hi + 1):
            j = c - i
            X = L[i]
            Y = L[j]
            if len(X) <= len(Y):
                S = X
                B = Y
            else:
                S = Y
                B = X
            Bget = B.get
            for k, yex in S.items():
                if type(k) is int:
                    yn = k
                    yd = 1
                else:
                    yn = k[0]
                    yd = k[1]
                tyd = T * yd
                e = _lk(Bget, tyd - yn, yd)
                if e is not None:
                    return (c, "(" + e + "+" + yex + ")")
                e = _lk(Bget, tyd + yn, yd)
                if e is not None:
                    return (c, "(" + e + "-" + yex + ")")
                e = _lk(Bget, yn - tyd, yd)
                if e is not None:
                    return (c, "(" + yex + "-" + e + ")")
                if yn != 0:
                    e = _lk(Bget, T * yn, yd)
                    if e is not None:
                        return (c, "(" + e + "/" + yex + ")")
                    e = _lk(Bget, T * yd, yn)
                    if e is not None:
                        return (c, "(" + e + "*" + yex + ")")
                    e = _lk(Bget, yn, tyd)
                    if e is not None:
                        return (c, "(" + yex + "/" + e + ")")
            if deadline is not None and time.monotonic() > deadline:
                return None
    return None


def pow_search(T, base, explevel):
    if T < 4:
        return None
    best = None
    logT = math.log(T)
    for a, (la, aex) in base.items():
        if a < 2 or a * a > T:
            continue
        k = int(logT / math.log(a) + 0.5)
        for kk in (k - 1, k, k + 1):
            if kk < 2 or kk > 64:
                continue
            if kk * a.bit_length() > 45:
                continue
            if a ** kk == T:
                ev = explevel.get(kk)
                if ev is not None:
                    cost = la + ev[0]
                    if best is None or cost < best[0]:
                        best = (cost, "(" + aex + "^" + ev[1] + ")")
    return best


def prodadj_search(T, s13, base):
    best = None
    for cv, cl, cex in s13:
        for r, op in ((T - cv, "+"), (T + cv, "-")):
            if r < 2:
                continue
            for av, al, aex in s13:
                if av < 2 or av > r:
                    continue
                if r % av == 0:
                    b = r // av
                    ev = base.get(b)
                    if ev is not None:
                        cost = cl + al + ev[0]
                        if best is None or cost < best[0]:
                            best = (cost, "((" + aex + "*" + ev[1] + ")" + op + cex + ")")
        if cv >= 2 and T % cv == 0:
            r = T // cv
            for av, al, aex in s13:
                if av >= 2 and av <= r and r % av == 0:
                    b = r // av
                    ev = base.get(b)
                    if ev is not None:
                        cost = cl + al + ev[0]
                        if best is None or cost < best[0]:
                            best = (cost, "((" + aex + "*" + ev[1] + ")*" + cex + ")")
    return best


def solve_target(T, L, base, explevel, s13, deadline):
    cands = []
    try:
        p = pow_search(T, base, explevel)
        if p:
            cands.append(p)
    except Exception:
        pass
    try:
        q = prodadj_search(T, s13, base)
        if q:
            cands.append(q)
    except Exception:
        pass
    lim = 24
    if cands:
        lim = min(24, min(c[0] for c in cands) - 1)
    if lim >= 2:
        s = split_search(T, L, deadline, lim)
        if s:
            cands.append(s)
    if not cands:
        return None
    return min(cands, key=lambda t: t[0])[1]


class FB(object):
    def __init__(self, d, base):
        self.d = d
        self.base = base if base else {}
        s = str(d)
        self.e10 = "(" + s + s + "/" + s + "-" + s + "/" + s + ")"
        self.p100 = "(" + self.e10 + "*" + self.e10 + ")"
        self.one = "(" + s + "/" + s + ")"
        self.memo = {}

    def small(self, n):
        m = self.memo
        if n in m:
            return m[n]
        ev = self.base.get(n)
        if ev is not None and ev[0] <= 10:
            r = ev[1]
        elif n < 10:
            if n == 1:
                r = self.one
            else:
                r = "(" + "+".join([self.one] * n) + ")"
        elif n < 100:
            q, rm = divmod(n, 10)
            if rm == 0:
                r = "(" + self.small(q) + "*" + self.e10 + ")"
            else:
                r = "(" + self.small(q) + "*" + self.e10 + "+" + self.small(rm) + ")"
        else:
            q, rm = divmod(n, 100)
            if rm == 0:
                r = "(" + self.small(q) + "*" + self.p100 + ")"
            else:
                r = "(" + self.small(q) + "*" + self.p100 + "+" + self.small(rm) + ")"
        m[n] = r
        return r

    def pow10(self, k):
        key = ("p", k)
        if key in self.memo:
            return self.memo[key]
        r = "(" + self.e10 + "^" + self.small(k) + ")"
        self.memo[key] = r
        return r

    def expr(self, T):
        if T < 1000:
            return self.small(T)
        e = len(str(T)) - 1
        k = e - 3
        if k < 1:
            k = 1
        p = 10 ** k
        t = T // p
        r = T % p
        core = "(" + self.small(t) + "*" + self.pow10(k) + ")"
        if r == 0:
            return core
        return "(" + core + "+" + self.expr(r) + ")"


def eval_expr(s):
    n = len(s)
    pos = [0]
    LIMIT = 10 ** 60

    def chk(fr):
        if abs(fr.numerator) > LIMIT or fr.denominator > LIMIT:
            raise ValueError("size")
        return fr

    def atom():
        if pos[0] >= n:
            raise ValueError("eof")
        c = s[pos[0]]
        if c == "(":
            pos[0] += 1
            v = expr()
            if pos[0] >= n or s[pos[0]] != ")":
                raise ValueError("paren")
            pos[0] += 1
            return v
        if c.isdigit():
            j = pos[0]
            while j < n and s[j].isdigit():
                j += 1
            v = int(s[pos[0]:j])
            pos[0] = j
            if v > LIMIT:
                raise ValueError("size")
            return Fraction(v)
        raise ValueError("char")

    def power():
        a = atom()
        if pos[0] < n and s[pos[0]] == "^":
            pos[0] += 1
            b = power()
            if b.denominator != 1 or not (-64 <= b <= 64):
                raise ValueError("exp")
            if a == 0 and b < 0:
                raise ValueError("div0")
            return chk(a ** int(b))
        return a

    def term():
        v = power()
        while pos[0] < n and s[pos[0]] in "*/":
            op = s[pos[0]]
            pos[0] += 1
            w = power()
            if op == "*":
                v = chk(v * w)
            else:
                if w == 0:
                    raise ValueError("div0")
                v = chk(v / w)
        return v

    def expr():
        v = term()
        while pos[0] < n and s[pos[0]] in "+-":
            op = s[pos[0]]
            pos[0] += 1
            w = term()
            if op == "+":
                v = chk(v + w)
            else:
                v = chk(v - w)
        return v

    v = expr()
    if pos[0] != n:
        raise ValueError("trail")
    return v


def verify(expr, d, T):
    try:
        if not expr or len(expr) > 500:
            return False
        ds = str(d)
        for ch in expr:
            if ch in "+-*/^()":
                continue
            if ch == ds:
                continue
            return False
        v = eval_expr(expr)
        return v == T
    except Exception:
        return False


def do_round(sock, rn, d, targets, cache):
    PAUSE.set()
    try:
        t0 = time.monotonic()
        L = None
        base = {}
        try:
            L = cache.get(d)
            if L is None:
                L = build_levels(d, deadline=time.monotonic() + 9.0, pause=False)
                cache[d] = L
            for lvl in range(1, 13):
                for k, ex in L[lvl].items():
                    if type(k) is int and k not in base:
                        base[k] = (lvl, ex)
        except Exception:
            L = None
        explevel = {}
        for k in range(-64, 65):
            v = base.get(k)
            if v is not None:
                explevel[k] = v
        s13 = []
        seen = set()
        if L is not None:
            for lvl in (1, 2, 3):
                for k, ex in L[lvl].items():
                    if type(k) is int and k not in seen:
                        seen.add(k)
                        s13.append((k, lvl, ex))
        fb = FB(d, base)
        nt = len(targets)
        for i in range(nt):
            T = targets[i]
            expr = None
            try:
                left = 25.0 - (time.monotonic() - t0)
                sl = max(0.03, min(1.0, left / max(1, nt - i)))
                if L is not None:
                    expr = solve_target(T, L, base, explevel, s13, time.monotonic() + sl)
                if expr is not None and not verify(expr, d, T):
                    expr = None
            except Exception:
                expr = None
            if expr is None:
                try:
                    e2 = fb.expr(T)
                    if verify(e2, d, T):
                        expr = e2
                except Exception:
                    pass
                if expr is None:
                    expr = str(d)
            sock.sendall(("EXPR %d %d %s\n" % (rn, i, expr)).encode("ascii"))
    except Exception:
        pass
    finally:
        PAUSE.clear()


def background(cache):
    try:
        for dg in range(1, 10):
            if dg in cache:
                continue
            L = build_levels(dg, deadline=None, pause=True)
            if dg not in cache:
                cache[dg] = L
    except Exception:
        pass


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    sock = socket.create_connection((HOST, PORT))
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    sock.sendall((name + "\n").encode("ascii"))
    cache = {}
    th = threading.Thread(target=background, args=(cache,), daemon=True)
    th.start()
    f = sock.makefile("rb")
    while True:
        raw = f.readline()
        if not raw:
            break
        line = raw.decode("ascii", "replace").strip()
        if not line:
            continue
        parts = line.split()
        if parts[0] == "ROUND" and len(parts) >= 4:
            try:
                rn = int(parts[1])
                d = int(parts[2])
                n = int(parts[3])
            except Exception:
                continue
            targets = []
            ok = True
            for _ in range(n):
                tl = f.readline()
                if not tl:
                    ok = False
                    break
                targets.append(int(tl.decode("ascii", "replace").split()[2]))
            if ok:
                do_round(sock, rn, d, targets, cache)
        elif parts[0] == "TOURNAMENT_END":
            break
    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
