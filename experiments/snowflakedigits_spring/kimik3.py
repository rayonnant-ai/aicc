# bot author: Kimi K3 (moonshotai/kimi-k3 via OpenRouter)
# bot author: Claude Opus 4.5 (Anthropic)
import os
import sys
import time
import socket
import threading
from fractions import Fraction

INT_MAX = 10 ** 13
FRAC_NUM_MAX = 10 ** 12
FRAC_DEN_MAX = 10 ** 4
DB_CAP = 800000
UPGRADE_CAP = 4
MAX_COST = 7

REP = {}
for _d in range(1, 10):
    REP[_d] = [0]
    for _k in range(1, 14):
        REP[_d].append(int(str(_d) * _k))

dbs = {}
db_lock = threading.Lock()
round_active = threading.Event()
upgraded_order = []
ROUND_DEADLINE = 0.0


class BuildAbort(Exception):
    pass


def fdiv(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return Fraction(a, b)
    return a / b


def fpow(a, b):
    if not isinstance(b, int) or b < -64 or b > 64:
        return None
    if a == 0:
        if b < 0:
            return None
        return 1 if b == 0 else 0
    if b == 0:
        return 1
    ab = b if b > 0 else -b
    if ab >= 2:
        if isinstance(a, int):
            an = a if a >= 0 else -a
            ad = 1
        else:
            an = a.numerator if a.numerator >= 0 else -a.numerator
            ad = a.denominator
        if an > 1 and an.bit_length() * ab > 60:
            return None
        if ad > 1 and ad.bit_length() * ab > 60:
            return None
    if isinstance(a, int):
        return Fraction(a) ** b
    return a ** b


def build(d, upto, best, layers, deadline=None, abort_flag=None):
    ds = str(d)
    for c in range(len(layers), upto + 1):
        layer = {}
        Rk = REP[d][c]
        if Rk not in best:
            layer[Rk] = ds * c

        def add(nv, e1, op, e2, _layer=layer, _best=best):
            if isinstance(nv, Fraction):
                if nv.denominator == 1:
                    nv = nv.numerator
                elif nv.numerator > FRAC_NUM_MAX or nv.numerator < -FRAC_NUM_MAX or nv.denominator > FRAC_DEN_MAX:
                    return
            if isinstance(nv, int):
                if nv > INT_MAX or nv < -INT_MAX:
                    return
            if nv not in _best and nv not in _layer:
                _layer[nv] = "(" + e1 + op + e2 + ")"

        count = 0
        aborted = False
        for i in range(1, c // 2 + 1):
            j = c - i
            Li = list(layers[i].items())
            Lj = list(layers[j].items())
            if i == j:
                pairs = ((Li[a], Li[b]) for a in range(len(Li)) for b in range(a, len(Li)))
            else:
                pairs = ((x, y) for x in Li for y in Lj)
            for (v1, e1), (v2, e2) in pairs:
                add(v1 + v2, e1, "+", e2)
                add(v1 - v2, e1, "-", e2)
                add(v2 - v1, e2, "-", e1)
                add(v1 * v2, e1, "*", e2)
                if v2 != 0:
                    add(fdiv(v1, v2), e1, "/", e2)
                if v1 != 0:
                    add(fdiv(v2, v1), e2, "/", e1)
                pw = fpow(v1, v2)
                if pw is not None:
                    add(pw, e1, "^", e2)
                pw = fpow(v2, v1)
                if pw is not None:
                    add(pw, e2, "^", e1)
                count += 1
                if (count & 4095) == 0:
                    if len(best) + len(layer) > DB_CAP:
                        aborted = True
                        break
                    if deadline is not None and time.monotonic() > deadline:
                        aborted = True
                        break
                    if abort_flag is not None and abort_flag():
                        aborted = True
                        break
            if aborted:
                break
        if aborted:
            for v, e in layer.items():
                if v not in best:
                    best[v] = (c, e)
            raise BuildAbort()
        layers.append(layer)
        for v, e in layer.items():
            best[v] = (c, e)


def make_info(best, layers, maxcost):
    ints = []
    fracs = []
    for v, ce in best.items():
        t = (v, ce[0], ce[1])
        if isinstance(v, int):
            ints.append(t)
        else:
            fracs.append(t)
    ints.sort(key=lambda t: t[1])
    fracs.sort(key=lambda t: t[1])
    return {
        'best': best,
        'layers': layers,
        'maxcost': maxcost,
        'left5': [t for t in ints if t[1] <= 5],
        'left6': [t for t in ints if t[1] <= 6],
        'left7': ints,
        'fleft5': [t for t in fracs if t[1] <= 5],
    }


def mm(T, left, best, cur):
    bc = cur[0] if cur is not None else 1 << 30
    be = cur[1] if cur is not None else None
    get = best.get
    dl = ROUND_DEADLINE
    mt = time.monotonic
    for idx in range(len(left)):
        v, c, e = left[idx]
        if c + 1 >= bc:
            break
        if (idx & 2047) == 2047 and mt() > dl:
            break
        r = get(T - v)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + e + "+" + r[1] + ")"
        r = get(v - T)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + e + "-" + r[1] + ")"
        r = get(T + v)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + r[1] + "-" + e + ")"
        if v:
            if T % v == 0:
                r = get(T // v)
                if r is not None and c + r[0] < bc:
                    bc = c + r[0]
                    be = "(" + e + "*" + r[1] + ")"
            if v % T == 0:
                r = get(v // T)
                if r is not None and c + r[0] < bc:
                    bc = c + r[0]
                    be = "(" + e + "/" + r[1] + ")"
            r = get(T * v)
            if r is not None and c + r[0] < bc:
                bc = c + r[0]
                be = "(" + r[1] + "/" + e + ")"
    if be is None:
        return cur
    return (bc, be)


def mm_frac(T, fleft, best, cur):
    bc = cur[0] if cur is not None else 1 << 30
    be = cur[1] if cur is not None else None
    get = best.get
    dl = ROUND_DEADLINE
    mt = time.monotonic
    for idx in range(len(fleft)):
        v, c, e = fleft[idx]
        if c + 1 >= bc:
            break
        if (idx & 2047) == 2047 and mt() > dl:
            break
        if v == 0:
            continue
        r = get(T - v)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + e + "+" + r[1] + ")"
        r = get(v - T)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + e + "-" + r[1] + ")"
        r = get(T + v)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + r[1] + "-" + e + ")"
        r = get(T / v)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + e + "*" + r[1] + ")"
        r = get(v / T)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + e + "/" + r[1] + ")"
        r = get(T * v)
        if r is not None and c + r[0] < bc:
            bc = c + r[0]
            be = "(" + r[1] + "/" + e + ")"
    if be is None:
        return cur
    return (bc, be)


def power_check(T, best, cur):
    bc = cur[0] if cur is not None else 1 << 30
    be = cur[1] if cur is not None else None
    get = best.get
    for w in range(2, 41):
        a = T ** (1.0 / w)
        if a < 1.5:
            break
        r = int(round(a))
        found = 0
        for cand in (r - 1, r, r + 1):
            if cand >= 2 and cand ** w == T:
                found = cand
                break
        if found:
            er = get(found)
            ew = get(w)
            if er is not None and ew is not None:
                cc = er[0] + ew[0]
                if cc < bc:
                    bc = cc
                    be = "(" + er[1] + "^" + ew[1] + ")"
    if be is None:
        return cur
    return (bc, be)


def digit_expr(m, d):
    ds = str(d)
    if m == 0:
        return "(" + ds + "-" + ds + ")"
    if m == d:
        return ds
    if m == 1:
        return "(" + ds + "/" + ds + ")"
    if d == 1:
        return "(" + "+".join(["1"] * m) + ")"
    return "(" + "+".join([ds] * m) + ")/" + ds


def horner(T, d):
    ds = str(d)
    s = str(T)
    e = digit_expr(int(s[0]), d)
    for ch in s[1:]:
        e = "(" + e + "*(" + ds + ds + "-" + ds + ")/" + ds + "+" + digit_expr(int(ch), d) + ")"
    return (e.count(ds), e)


def solve(T, d, depth, memo):
    cur = memo.get(T)
    if cur is not None:
        return cur
    info = dbs[d]
    best = info['best']
    cur = best.get(T)
    if time.monotonic() > ROUND_DEADLINE:
        if cur is None:
            cur = horner(T, d)
        memo[T] = cur
        return cur
    if depth == 0:
        left = info['left5'] if T > 100000000 else info['left6']
        cur = mm(T, left, best, cur)
        cur = power_check(T, best, cur)
    else:
        cur = mm(T, info['left5'], best, cur)
    pen = 3 * len(str(T))
    if depth == 0 and T <= 100000000 and (cur is None or cur[0] >= pen - 2):
        cur = mm_frac(T, info['fleft5'], best, cur)
        if cur is None or cur[0] >= pen - 2:
            cur = mm(T, info['left7'], best, cur)
    if depth == 1 and (cur is None or cur[0] > 13):
        cur = mm(T, info['left6'], best, cur)
    do_split = False
    if depth < 2 and T >= 1000:
        if depth == 0:
            if T > 100000000:
                do_split = cur is None or cur[0] > 20
            else:
                do_split = cur is None or cur[0] >= pen - 2
        else:
            do_split = cur is None
    if do_split:
        n = len(str(T))
        ds = str(d)
        ks = sorted(set(k for k in (n // 2 - 1, n // 2, n // 2 + 1, n - 4, n - 5, 4, 5) if 2 <= k <= n - 1))
        for k in ks:
            if time.monotonic() > ROUND_DEADLINE:
                break
            Rk = REP[d][k]
            repstr = ds * k
            hi, lo = divmod(T, Rk)
            if hi < 1:
                continue
            ch = solve(hi, d, depth + 1, memo)
            if lo == 0:
                cc = ch[0] + k
                if cur is None or cc < cur[0]:
                    cur = (cc, "(" + ch[1] + "*" + repstr + ")")
            else:
                cl = solve(lo, d, depth + 1, memo)
                cc = ch[0] + k + cl[0]
                if cur is None or cc < cur[0]:
                    cur = (cc, "(" + ch[1] + "*" + repstr + "+" + cl[1] + ")")
                hi2 = hi + 1
                lo2 = Rk - lo
                ch2 = solve(hi2, d, depth + 1, memo)
                cl2 = solve(lo2, d, depth + 1, memo)
                cc = ch2[0] + k + cl2[0]
                if cur is None or cc < cur[0]:
                    cur = (cc, "(" + ch2[1] + "*" + repstr + "-" + cl2[1] + ")")
    if cur is None:
        cur = horner(T, d)
    memo[T] = cur
    return cur


def ensure_db(d, deadline):
    with db_lock:
        info = dbs.get(d)
        if info is None:
            best = {d: (1, str(d))}
            layers = [None, {d: str(d)}]
            try:
                build(d, 6, best, layers)
            except BuildAbort:
                pass
            info = make_info(best, layers, len(layers) - 1)
            dbs[d] = info
        if info['maxcost'] < MAX_COST:
            if d not in upgraded_order and len(upgraded_order) >= UPGRADE_CAP:
                old = upgraded_order.pop(0)
                oinfo = dbs.get(old)
                if oinfo is not None and oinfo['maxcost'] >= MAX_COST:
                    bl = oinfo['layers']
                    best6 = {}
                    for cc in range(1, MAX_COST):
                        for v, e in bl[cc].items():
                            best6[v] = (cc, e)
                    dbs[old] = make_info(best6, bl[:MAX_COST], MAX_COST - 1)
            try:
                build(d, MAX_COST, info['best'], info['layers'], deadline=deadline)
                info['maxcost'] = MAX_COST
            except BuildAbort:
                info['maxcost'] = len(info['layers']) - 1
            dbs[d] = make_info(info['best'], info['layers'], info['maxcost'])
            if d in upgraded_order:
                upgraded_order.remove(d)
            upgraded_order.append(d)


def precompute_worker():
    try:
        for d in range(1, 10):
            while round_active.is_set():
                time.sleep(0.05)
            with db_lock:
                if d in dbs:
                    continue
                best = {d: (1, str(d))}
                layers = [None, {d: str(d)}]
                try:
                    build(d, 6, best, layers, abort_flag=round_active.is_set)
                except BuildAbort:
                    pass
                dbs[d] = make_info(best, layers, len(layers) - 1)
    except Exception:
        pass


def main():
    global ROUND_DEADLINE
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = None
    for _ in range(50):
        try:
            sock = socket.create_connection(('localhost', 7474), timeout=5)
            break
        except OSError:
            time.sleep(0.2)
    if sock is None:
        sys.exit(1)
    sock.settimeout(None)
    sock.sendall(name.encode('ascii') + b'\n')
    threading.Thread(target=precompute_worker, daemon=True).start()
    f = sock.makefile('rb')
    while True:
        line = f.readline()
        if not line:
            break
        text = line.decode('ascii', 'replace')
        if text.startswith('ROUND'):
            parts = text.split()
            rnum = int(parts[1])
            d = int(parts[2])
            n = int(parts[3])
            targets = []
            for _ in range(n):
                tl = f.readline().decode('ascii', 'replace').split()
                targets.append(int(tl[2]))
            t0 = time.monotonic()
            ROUND_DEADLINE = t0 + 24.0
            round_active.set()
            try:
                try:
                    ensure_db(d, t0 + 9.0)
                except Exception:
                    pass
                memo = {}
                for i in range(n):
                    T = targets[i]
                    e = None
                    if time.monotonic() <= ROUND_DEADLINE:
                        try:
                            e = solve(T, d, 0, memo)[1]
                        except Exception:
                            e = None
                    if e is None or len(e) > 500 or ' ' in e:
                        e = horner(T, d)[1]
                    sock.sendall(("EXPR %d %d %s\n" % (rnum, i, e)).encode('ascii'))
            finally:
                round_active.clear()
        elif text.startswith('TOURNAMENT_END'):
            break
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit(1)
