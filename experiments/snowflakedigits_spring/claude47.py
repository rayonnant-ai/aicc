# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# SnowflakeDigits bot
import os, sys, socket, time

BOUND = 10**12
MAX_COST = 7
MAX_FRAC = 10**60


def pow_bounded(base, exp, bound):
    if exp == 0:
        return 1
    if exp < 0:
        return None
    if base == 0:
        return 0
    if base == 1:
        return 1
    if base == -1:
        return -1 if (exp & 1) else 1
    r = 1
    b = base
    e = exp
    while e:
        if e & 1:
            r *= b
            if abs(r) > bound:
                return None
        e >>= 1
        if e:
            if abs(b) > bound:
                return None
            b *= b
    return r


def build_table(d, max_cost=MAX_COST, bound=BOUND):
    bc = {}
    bh = {}
    level = [[] for _ in range(max_cost + 2)]

    def add(v, cost, how):
        if abs(v) > bound:
            return
        if v in bc:
            return
        bc[v] = cost
        bh[v] = how
        level[cost].append(v)

    for c in range(1, max_cost + 1):
        lit = d * ((10 ** c - 1) // 9)
        if abs(lit) <= bound:
            add(lit, c, ('lit', c))
        for a in range(1, c):
            b = c - a
            if a > b:
                break
            la = level[a]
            lb = level[b]
            for v1 in la:
                av1 = abs(v1)
                for v2 in lb:
                    av2 = abs(v2)
                    s = v1 + v2
                    if abs(s) <= bound:
                        add(s, c, ('+', v1, v2))
                    diff = v1 - v2
                    if abs(diff) <= bound:
                        add(diff, c, ('-', v1, v2))
                        if v1 != v2:
                            add(-diff, c, ('-', v2, v1))
                    if av1 == 0 or av2 == 0:
                        add(0, c, ('*', v1, v2))
                    else:
                        if av2 != 0 and av1 <= bound // av2:
                            prod = v1 * v2
                            if abs(prod) <= bound:
                                add(prod, c, ('*', v1, v2))
                    if v2 != 0 and v1 % v2 == 0:
                        add(v1 // v2, c, ('/', v1, v2))
                    if v1 != 0 and v2 % v1 == 0:
                        add(v2 // v1, c, ('/', v2, v1))
                    if -64 <= v2 <= 64:
                        p = pow_bounded(v1, v2, bound)
                        if p is not None:
                            add(p, c, ('^', v1, v2))
                    if v1 != v2 and -64 <= v1 <= 64:
                        p = pow_bounded(v2, v1, bound)
                        if p is not None:
                            add(p, c, ('^', v2, v1))
    return bc, bh


def make_expr_iter(v, d, bh, memo):
    if v in memo:
        return memo[v]
    stack = [v]
    while stack:
        u = stack[-1]
        if u in memo:
            stack.pop()
            continue
        how = bh[u]
        if how[0] == 'lit':
            memo[u] = str(d) * how[1]
            stack.pop()
        else:
            v1, v2 = how[1], how[2]
            need = False
            if v1 not in memo:
                stack.append(v1)
                need = True
            if v2 not in memo:
                stack.append(v2)
                need = True
            if not need:
                memo[u] = '(' + memo[v1] + how[0] + memo[v2] + ')'
                stack.pop()
    return memo[v]


def solve_target(T, d, bc, bh, memo):
    cands = []

    if T in bc:
        cands.append((bc[T], ('lookup', T)))

    for a, ca in bc.items():
        b = T - a
        if b in bc:
            cands.append((ca + bc[b], ('+', a, b)))
        b = a - T
        if b != 0 and b in bc:
            cands.append((ca + bc[b], ('-', a, b)))
        b = T + a
        if b in bc:
            cands.append((ca + bc[b], ('-', b, a)))
        if a != 0 and T % a == 0:
            b = T // a
            if b in bc:
                cands.append((ca + bc[b], ('*', a, b)))

    for b, cb in bc.items():
        if b == 0:
            continue
        a = T * b
        if abs(a) > MAX_FRAC:
            continue
        if a in bc:
            cands.append((bc[a] + cb, ('/', a, b)))

    if T > 1:
        for e in range(2, 65):
            if e not in bc:
                continue
            if 2 ** e > T * 4 + 100:
                break
            try:
                rf = T ** (1.0 / e)
            except (OverflowError, ValueError):
                continue
            if rf > 2 ** 62 or rf != rf:
                continue
            r = int(round(rf))
            for at in (r - 1, r, r + 1):
                if at >= 2:
                    try:
                        if at ** e == T and at in bc:
                            cands.append((bc[at] + bc[e], ('^', at, e)))
                    except Exception:
                        pass

    for B, cB in bc.items():
        if B < 10:
            continue
        q, r = divmod(T, B)
        if q == 0:
            continue
        if q in bc:
            cq = bc[q]
            if r == 0:
                cands.append((cq + cB, ('*', q, B)))
            elif r in bc:
                cands.append((cq + cB + bc[r], ('qBr+', q, B, r)))
        qp = q + 1
        if qp in bc:
            cqp = bc[qp]
            rn = B - r
            if rn > 0 and rn in bc:
                cands.append((cqp + cB + bc[rn], ('qBr-', qp, B, rn)))

    if not cands:
        return None
    cands.sort(key=lambda x: x[0])

    def E(v):
        return make_expr_iter(v, d, bh, memo)

    for cost, info in cands[:40]:
        tag = info[0]
        try:
            if tag == 'lookup':
                expr = E(info[1])
            elif tag in ('+', '-', '*', '/', '^'):
                _, a, b = info
                expr = '(' + E(a) + tag + E(b) + ')'
            elif tag == 'qBr+':
                _, q, B, r = info
                expr = '((' + E(q) + '*' + E(B) + ')+' + E(r) + ')'
            elif tag == 'qBr-':
                _, q, B, r = info
                expr = '((' + E(q) + '*' + E(B) + ')-' + E(r) + ')'
            else:
                continue
        except Exception:
            continue
        if len(expr) <= 500:
            return (cost, expr)
    return None


def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.stderr.write("BOTNAME not set\n")
        sys.exit(1)

    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)
    try:
        sock.sendall((botname + '\n').encode('ascii'))
    except Exception:
        sys.exit(1)

    rf = sock.makefile('rb')

    def readline():
        try:
            line = rf.readline()
        except Exception:
            return None
        if not line:
            return None
        return line.decode('ascii', errors='replace').rstrip('\n').rstrip('\r')

    while True:
        line = readline()
        if line is None:
            return
        if line.startswith('ROUND '):
            try:
                parts = line.split()
                round_num = int(parts[1])
                d = int(parts[2])
                n = int(parts[3])
            except Exception:
                continue

            targets = []
            abort = False
            for _ in range(n):
                tl = readline()
                if tl is None:
                    abort = True
                    break
                try:
                    tparts = tl.split()
                    targets.append(int(tparts[2]))
                except Exception:
                    targets.append(1)
            if abort:
                return

            start = time.time()
            try:
                bc, bh = build_table(d)
            except Exception:
                bc = {d: 1}
                bh = {d: ('lit', 1)}

            memo = {}
            out_lines = []
            for i, T in enumerate(targets):
                try:
                    if time.time() - start > 27:
                        expr = str(d)
                    else:
                        res = solve_target(T, d, bc, bh, memo)
                        if res is None or len(res[1]) > 500 or ' ' in res[1]:
                            expr = str(d)
                        else:
                            expr = res[1]
                except Exception:
                    expr = str(d)
                if not expr:
                    expr = str(d)
                out_lines.append(f"EXPR {round_num} {i} {expr}")

            msg = ('\n'.join(out_lines) + '\n').encode('ascii')
            try:
                sock.sendall(msg)
            except Exception:
                return
        elif line == 'TOURNAMENT_END':
            return
        # else: ignore (OK/INVALID/END_ROUND or anything else)


if __name__ == '__main__':
    main()
