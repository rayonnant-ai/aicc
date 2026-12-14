# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import os
import sys
import socket
import threading
import time
import math
import heapq
import bisect
from fractions import Fraction

CAP = 10 ** 15


def norm(v):
    if isinstance(v, Fraction) and v.denominator == 1:
        return v.numerator
    return v


def fdiv(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return norm(Fraction(a, b))
    return norm(Fraction(a) / Fraction(b))


def in_cap(v):
    v = norm(v)
    if isinstance(v, int):
        return abs(v) <= CAP
    return abs(v.numerator) <= CAP and v.denominator <= CAP


def power_value(a, e):
    if type(e) is not int or e < 0 or e > 64:
        return None
    if e == 0:
        return 1
    if a == 0:
        return 0
    if e == 1 or a == 1:
        return a
    try:
        if isinstance(a, int):
            if (a.bit_length() - 1) * e > 52:
                return None
            v = pow(a, e)
        else:
            bits = max(a.numerator.bit_length(), a.denominator.bit_length())
            if max(1, bits - 1) * e > 56:
                return None
            v = a ** e
        v = norm(v)
        return v if in_cap(v) else None
    except (ArithmeticError, OverflowError, ValueError):
        return None


def iroot(n, k):
    if n <= 1:
        return n
    lo = 1
    hi = 1 << ((n.bit_length() + k - 1) // k)
    ans = 1
    while lo <= hi:
        mid = (lo + hi) // 2
        v = pow(mid, k)
        if v <= n:
            ans = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return ans


class Solver:
    def __init__(self, d):
        self.d = d
        self.ch = str(d)
        self.best = {d: (1, self.ch)}
        self.levels = [{}, {d: self.ch}]
        self.next_cost = 2
        self.max_cost = 1
        self.prepared = False
        self.fallback_cache = {}
        self.memo = {}

    def global_add(self, value, cost, expr):
        value = norm(value)
        if not in_cap(value):
            return
        old = self.best.get(value)
        if old is None or cost < old[0] or (cost == old[0] and len(expr) < len(old[1])):
            self.best[value] = (cost, expr)

    def build(self, max_cost, deadline, stop_event=None):
        if self.next_cost > max_cost:
            return

        def stopped():
            return time.monotonic() >= deadline or (stop_event is not None and stop_event.is_set())

        while self.next_cost <= max_cost:
            k = self.next_cost
            new = {}
            lit = self.ch * k
            lv = int(lit)
            if lv not in self.best:
                new[lv] = lit

            def put(v, ea, op, eb):
                if v is None:
                    return
                v = norm(v)
                if not in_cap(v) or v in self.best:
                    return
                old = new.get(v)
                if old is None:
                    new[v] = "(" + ea + op + eb + ")"
                else:
                    ne = "(" + ea + op + eb + ")"
                    if len(ne) < len(old):
                        new[v] = ne

            was_stopped = False
            counter = 0
            for i in range(1, k // 2 + 1):
                j = k - i
                if i >= len(self.levels) or j >= len(self.levels):
                    continue
                A = list(self.levels[i].items())
                B = list(self.levels[j].items())
                for ai, (a, ea) in enumerate(A):
                    if stopped():
                        was_stopped = True
                        break
                    start = ai if i == j else 0
                    for bi in range(start, len(B)):
                        b, eb = B[bi]
                        counter += 1
                        if (counter & 255) == 0 and stopped():
                            was_stopped = True
                            break

                        if a != 0 or b != 0:
                            put(a + b, ea, "+", eb)
                        if a != 0 and b != 0 and a != 1 and b != 1:
                            put(a * b, ea, "*", eb)
                        if a >= b:
                            put(a - b, ea, "-", eb)
                        else:
                            put(b - a, eb, "-", ea)
                        if b != 0 and a != 0:
                            put(fdiv(a, b), ea, "/", eb)
                        if a != 0 and b != 0:
                            put(fdiv(b, a), eb, "/", ea)
                        put(power_value(a, b), ea, "^", eb)
                        put(power_value(b, a), eb, "^", ea)
                    if was_stopped:
                        break
                if was_stopped:
                    break

            for v, e in new.items():
                if v not in self.best:
                    self.best[v] = (k, e)
            self.levels.append(new)
            self.max_cost = k
            self.next_cost = k + 1
            self.prepared = False
            if was_stopped:
                return

    def prepare(self):
        for k in range(1, 13):
            lit = self.ch * k
            v = int(lit)
            self.global_add(v, k, lit)
            if k >= 2:
                self.global_add(v // self.d, k + 1, "(" + lit + "/" + self.ch + ")")

        items = [(v, c, e) for v, (c, e) in self.best.items()]
        items.sort(key=lambda x: (x[1], len(x[2])))
        self.items = items
        self.small3 = [x for x in items if x[1] <= 3]
        self.small4 = [x for x in items if x[1] <= 4]

        fifth = [x for x in items if x[1] == 5]
        if len(fifth) > 2500:
            fifth = [fifth[(i * len(fifth)) // 2500] for i in range(2500)]
        extras = [x for x in items if x[1] > 6]
        self.reduced = self.small4 + fifth + extras
        self.reduced.sort(key=lambda x: (x[1], len(x[2])))

        self.int_items = sorted((x for x in items if type(x[0]) is int), key=lambda x: x[0])
        self.int_values = [x[0] for x in self.int_items]
        reduced_set = {id(x) for x in self.reduced}
        self.reduced_int = sorted((x for x in self.reduced if type(x[0]) is int), key=lambda x: x[0])

        pool = [x for x in self.int_items if x[1] <= 4 and 2 <= x[0] <= 10 ** 12]
        if len(pool) > 1600:
            pool = [pool[(i * len(pool)) // 1600] for i in range(1600)]
        pool5 = [x for x in self.int_items if x[1] == 5 and 2 <= x[0] <= 10 ** 12]
        if len(pool5) > 400:
            pool5 = [pool5[(i * len(pool5)) // 400] for i in range(400)]
        self.approx_mult = pool + pool5
        self.power_exponents = [(v, c, e) for v, c, e in items if type(v) is int and 2 <= v <= 64]
        self.prepared = True

    def binary(self, n):
        zero = self.best.get(0, (2, "(" + self.ch + "-" + self.ch + ")"))
        one = self.best.get(1, (2, "(" + self.ch + "/" + self.ch + ")"))
        two = self.best.get(2, (3, "((" + self.ch + "+" + self.ch + ")/" + self.ch + ")"))
        if n == 0:
            return zero
        bits = bin(n)[3:]
        cost, expr = one
        for bit in bits:
            expr = "(" + expr + "*" + two[1] + ")"
            cost += two[0]
            if bit == "1":
                expr = "(" + expr + "+" + one[1] + ")"
                cost += one[0]
        return cost, expr

    def fallback(self, n):
        direct = self.best.get(n)
        if direct is not None:
            return direct
        cached = self.fallback_cache.get(n)
        if cached is not None:
            return cached
        if n < 16:
            ans = self.binary(n)
            self.fallback_cache[n] = ans
            return ans

        k = min(12, max(1, len(str(n)) // 2))
        if self.d == 1:
            k = max(2, k)
        base = 0
        while k > 0:
            r = int(self.ch * k)
            if 1 < r < n:
                base = r
                break
            k -= 1
        if base == 0:
            ans = self.binary(n)
            self.fallback_cache[n] = ans
            return ans

        q, r = divmod(n, base)
        lit = self.ch * k
        bc, be = self.best.get(base, (k, lit))
        if q == 1:
            cost, expr = bc, be
        else:
            qc, qe = self.fallback(q)
            cost = qc + bc
            expr = "(" + qe + "*" + be + ")"
        if r:
            rc, re = self.fallback(r)
            cost += rc
            expr = "(" + expr + "+" + re + ")"
        ans = (cost, expr)
        self.fallback_cache[n] = ans
        return ans

    @staticmethod
    def update_best(best, cost, expr):
        if cost < best[0] and len(expr) <= 480:
            best[0] = cost
            best[1] = expr

    def pair_search(self, target, best, items, deadline):
        def accept(y, cx, ex, kind):
            info = self.best.get(y)
            if info is None:
                return
            cy, ey = info
            cost = cx + cy
            if cost >= best[0]:
                return
            if kind == 0:
                expr = "(" + ex + "+" + ey + ")"
            elif kind == 1:
                expr = "(" + ex + "-" + ey + ")"
            elif kind == 2:
                expr = "(" + ey + "-" + ex + ")"
            elif kind == 3:
                expr = "(" + ex + "*" + ey + ")"
            elif kind == 4:
                expr = "(" + ex + "/" + ey + ")"
            else:
                expr = "(" + ey + "/" + ex + ")"
            self.update_best(best, cost, expr)

        for num, (x, cx, ex) in enumerate(items):
            if cx + 1 >= best[0]:
                break
            if (num & 1023) == 0 and time.monotonic() >= deadline:
                break
            accept(target - x, cx, ex, 0)
            if x >= target:
                accept(x - target, cx, ex, 1)
            accept(target + x, cx, ex, 2)
            if x != 0:
                accept(fdiv(target, x), cx, ex, 3)
                accept(fdiv(x, target), cx, ex, 4)
                accept(target * x, cx, ex, 5)

    def perfect_powers(self, target, best, deadline):
        for e, ce, ee in self.power_exponents:
            if ce + 1 >= best[0]:
                continue
            if time.monotonic() >= deadline:
                return
            b = iroot(target, e)
            if pow(b, e) != target:
                continue
            info = self.best.get(b)
            if info is not None:
                cb, eb = info
                self.update_best(best, cb + ce, "(" + eb + "^" + ee + ")")

    def triple_mul(self, target, best, deadline):
        for ai, (a, ca, ea) in enumerate(self.small3):
            if type(a) is not int or a < 2:
                continue
            if time.monotonic() >= deadline:
                return
            for ci, (c, cc, ec) in enumerate(self.small4):
                if type(c) is not int or ca + cc + 1 >= best[0]:
                    continue
                if (ci & 1023) == 0 and time.monotonic() >= deadline:
                    return

                rem = target - c
                if rem >= 0 and rem % a == 0:
                    info = self.best.get(rem // a)
                    if info is not None:
                        cb, eb = info
                        expr = "((" + ea + "*" + eb + ")+" + ec + ")"
                        self.update_best(best, ca + cb + cc, expr)
                rem = target + c
                if rem % a == 0:
                    info = self.best.get(rem // a)
                    if info is not None:
                        cb, eb = info
                        expr = "((" + ea + "*" + eb + ")-" + ec + ")"
                        self.update_best(best, ca + cb + cc, expr)
                rem = c - target
                if rem >= 0 and rem % a == 0:
                    info = self.best.get(rem // a)
                    if info is not None:
                        cb, eb = info
                        expr = "(" + ec + "-(" + ea + "*" + eb + "))"
                        self.update_best(best, ca + cb + cc, expr)

                if target % a == 0:
                    u = target // a
                    info = self.best.get(u - c)
                    if info is not None:
                        cb, eb = info
                        expr = "(" + ea + "*(" + ec + "+" + eb + "))"
                        self.update_best(best, ca + cb + cc, expr)
                    if c >= u:
                        info = self.best.get(c - u)
                        if info is not None:
                            cb, eb = info
                            expr = "(" + ea + "*(" + ec + "-" + eb + "))"
                            self.update_best(best, ca + cb + cc, expr)
                    info = self.best.get(u + c)
                    if info is not None:
                        cb, eb = info
                        expr = "(" + ea + "*(" + eb + "-" + ec + "))"
                        self.update_best(best, ca + cb + cc, expr)

    def triple_div(self, target, best, deadline):
        for den, cd, ed in self.small3:
            if den == 0 or cd + 2 >= best[0]:
                continue
            if time.monotonic() >= deadline:
                return
            u = norm(target * den)
            for x, cx, ex in self.small3:
                if cd + cx + 1 >= best[0]:
                    continue
                info = self.best.get(u - x)
                if info is not None:
                    cy, ey = info
                    expr = "((" + ex + "+" + ey + ")/" + ed + ")"
                    self.update_best(best, cd + cx + cy, expr)
                if x >= u:
                    info = self.best.get(x - u)
                    if info is not None:
                        cy, ey = info
                        expr = "((" + ex + "-" + ey + ")/" + ed + ")"
                        self.update_best(best, cd + cx + cy, expr)
                info = self.best.get(u + x)
                if info is not None:
                    cy, ey = info
                    expr = "((" + ey + "-" + ex + ")/" + ed + ")"
                    self.update_best(best, cd + cx + cy, expr)
                if x != 0:
                    info = self.best.get(fdiv(u, x))
                    if info is not None:
                        cy, ey = info
                        expr = "((" + ex + "*" + ey + ")/" + ed + ")"
                        self.update_best(best, cd + cx + cy, expr)

    def approx_candidates(self, target, limit, deadline):
        heap = []
        seq = 0
        keep = max(12, limit * 3)

        def push(score, base_cost, base_expr, product, residual):
            nonlocal seq
            data = (score, base_cost, base_expr, product, residual)
            entry = (-score, seq, data)
            seq += 1
            if len(heap) < keep:
                heapq.heappush(heap, entry)
            elif score < -heap[0][0]:
                heapq.heapreplace(heap, entry)

        scan = self.int_items if limit > 4 else self.reduced_int
        for num, (a, ca, ea) in enumerate(scan):
            if (num & 2047) == 0 and time.monotonic() >= deadline:
                break
            if a == 0 or a > 2 * target:
                continue
            residual = abs(target - a)
            if residual == 0 or residual > target:
                continue
            score = ca + 2 * len(str(residual))
            push(score, ca, ea, a, residual)

        for ai, (a, ca, ea) in enumerate(self.approx_mult):
            if (ai & 255) == 0 and time.monotonic() >= deadline:
                break
            if a < 2 or a > target:
                continue
            desired = target // a
            pos = bisect.bisect_left(self.int_values, desired)
            for p in range(max(0, pos - 2), min(len(self.int_items), pos + 3)):
                b, cb, eb = self.int_items[p]
                if b < 2:
                    continue
                product = a * b
                if product == target or product == 0 or product > 4 * target:
                    continue
                residual = abs(target - product)
                if residual > target:
                    continue
                score = ca + cb + 2 * len(str(residual))
                push(score, ca + cb, "(" + ea + "*" + eb + ")", product, residual)

        return sorted((x[2] for x in heap), key=lambda x: x[0])

    def search(self, target, initial, depth, deadline, full=True):
        key = (target, depth, full)
        cached = self.memo.get(key)
        if cached is not None and cached[0] <= initial[0]:
            return cached

        direct = self.best.get(target)
        if direct is not None:
            best = [direct[0], direct[1]]
        else:
            fb = self.fallback(target)
            best = [fb[0], fb[1]]
        if initial[0] < best[0]:
            best = [initial[0], initial[1]]
        if cached is not None and cached[0] < best[0]:
            best = [cached[0], cached[1]]

        if time.monotonic() < deadline:
            self.pair_search(target, best, self.items if full else self.reduced, deadline)
        if full and time.monotonic() < deadline:
            self.perfect_powers(target, best, deadline)
        if full and time.monotonic() < deadline:
            self.triple_mul(target, best, deadline)
        if full and time.monotonic() < deadline:
            self.triple_div(target, best, deadline)

        if depth > 0 and time.monotonic() < deadline and best[0] > 2:
            limit = 16 if full else 4
            candidates = self.approx_candidates(target, limit, deadline)
            for score, base_cost, base_expr, product, residual in candidates[:limit]:
                if time.monotonic() >= deadline:
                    break
                if base_cost + 1 >= best[0]:
                    continue
                sub = self.search(residual, self.fallback(residual), depth - 1, deadline, False)
                total = base_cost + sub[0]
                if total >= best[0]:
                    continue
                if product < target:
                    expr = "(" + base_expr + "+" + sub[1] + ")"
                else:
                    expr = "(" + base_expr + "-" + sub[1] + ")"
                self.update_best(best, total, expr)

        ans = (best[0], best[1])
        self.memo[key] = ans
        return ans


class Precomputer:
    def __init__(self):
        self.cache = {}
        self.lock = threading.Lock()
        self.thread = None
        self.stop_event = None

    def start(self):
        if self.thread is not None and self.thread.is_alive():
            return
        stop = threading.Event()
        self.stop_event = stop
        self.thread = threading.Thread(target=self.run, args=(stop,), daemon=True)
        self.thread.start()

    def stop(self):
        stop = self.stop_event
        thread = self.thread
        if stop is not None:
            stop.set()
        if thread is not None and thread.is_alive():
            thread.join()
        self.thread = None
        self.stop_event = None

    def get(self, d):
        with self.lock:
            solver = self.cache.get(d)
            if solver is None:
                solver = Solver(d)
                self.cache[d] = solver
            return solver

    def run(self, stop):
        for _ in range(3):
            progress = False
            for d in range(1, 10):
                if stop.is_set():
                    return
                solver = self.get(d)
                if solver.max_cost < 5:
                    progress = True
                    solver.build(5, time.monotonic() + 1.4, stop)
                    if stop.is_set():
                        return
            if not progress:
                return


def play_round(round_num, d, targets, started, precomputer):
    precomputer.stop()
    solver = precomputer.get(d)
    solver.build(6, started + 6.0)
    solver.prepare()

    try:
        answers = [solver.fallback(t) for t in targets]
        search_end = started + 25.0
        n = len(targets)
        for i, target in enumerate(targets):
            now = time.monotonic()
            if now >= search_end:
                break
            share = (search_end - now) / (n - i)
            deadline = min(search_end, now + max(0.03, share))
            answers[i] = solver.search(target, answers[i], 2, deadline, True)

        allowed = set(solver.ch + "+-*/^()")
        expressions = []
        for target, answer in zip(targets, answers):
            expr = answer[1]
            if len(expr) > 480 or any(c not in allowed for c in expr):
                expr = solver.fallback(target)[1]
            if len(expr) > 490:
                expr = solver.ch
            expressions.append(expr)
    except Exception:
        emergency = Solver(d)
        emergency.prepare()
        expressions = []
        for target in targets:
            expr = emergency.fallback(target)[1]
            expressions.append(expr if len(expr) <= 490 else emergency.ch)

    payload = "".join(
        "EXPR " + str(round_num) + " " + str(i) + " " + expr + "\n"
        for i, expr in enumerate(expressions)
    )
    return payload.encode("ascii")


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 1

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("localhost", 7474))
    sock.sendall(name.encode("ascii") + b"\n")
    reader = sock.makefile("rb")

    precomputer = Precomputer()
    precomputer.start()
    try:
        while True:
            line = reader.readline()
            if not line:
                break
            if line == b"TOURNAMENT_END\n":
                break
            if not line.startswith(b"ROUND "):
                continue

            started = time.monotonic()
            parts = line.decode("ascii").split()
            round_num = int(parts[1])
            d = int(parts[2])
            n = int(parts[3])
            targets = []
            for _ in range(n):
                target_line = reader.readline()
                if not target_line:
                    return 0
                targets.append(int(target_line.decode("ascii").split()[2]))

            payload = play_round(round_num, d, targets, started, precomputer)
            sock.sendall(payload)
            precomputer.start()
    finally:
        precomputer.stop()
        try:
            reader.close()
        finally:
            sock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
