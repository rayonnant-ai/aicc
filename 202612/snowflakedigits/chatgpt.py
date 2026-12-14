# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import sys
import time
import math
import heapq
import bisect
import threading

clock = time.monotonic
VMAX = 10 ** 24
SMALL = 20000
INF = 1000000


def op(x, s, y):
    return '(' + x + s + y + ')'


class Bank:
    def __init__(self, d):
        self.d = d
        self.s = str(d)
        self.tab = {d: (1, self.s)}
        self.layers = [[], [(d, self.s)]]
        self.full = 1
        self.ready = False
        self.pmax = [0, 0]
        for i in range(2, 65):
            v = int(VMAX ** (1 / i))
            while (v + 1) ** i <= VMAX:
                v += 1
            while v ** i > VMAX:
                v -= 1
            self.pmax.append(v)

    def layer(self, until):
        c = self.full + 1
        t = self.tab
        ls = self.layers
        new = []
        ls.append(new)
        lit = self.s * c
        v = int(lit)
        if v <= VMAX and v not in t:
            new.append((v, lit))
            t[v] = (c, lit)
        pm = self.pmax
        counter = 0
        for i in range(1, c // 2 + 1):
            j = c - i
            same = i == j
            for a, e in ls[j]:
                counter += 1
                if counter % 256 == 0:
                    if len(t) >= 330000 or clock() >= until:
                        return False
                for b, f in ls[i]:
                    if same and b > a:
                        continue
                    v = a + b
                    if v <= VMAX and v not in t:
                        h = '(' + e + '+' + f + ')'
                        t[v] = c, h
                        new.append((v, h))
                    if a >= b:
                        x, y, g, h = a, b, e, f
                    else:
                        x, y, g, h = b, a, f, e
                    v = x - y
                    if v and v not in t:
                        z = '(' + g + '-' + h + ')'
                        t[v] = c, z
                        new.append((v, z))
                    if y > 1:
                        if x % y == 0:
                            v = x // y
                            if v not in t:
                                z = '(' + g + '/' + h + ')'
                                t[v] = c, z
                                new.append((v, z))
                        v = x * y
                        if v <= VMAX and v not in t:
                            z = '(' + g + '*' + h + ')'
                            t[v] = c, z
                            new.append((v, z))
                        if y <= 64 and x <= pm[y]:
                            v = x ** y
                            if v not in t:
                                z = '(' + g + '^' + h + ')'
                                t[v] = c, z
                                new.append((v, z))
                        if x <= 64 and y <= pm[x]:
                            v = y ** x
                            if v not in t:
                                z = '(' + h + '^' + g + ')'
                                t[v] = c, z
                                new.append((v, z))
        self.full = c
        return True

    def finish(self, until):
        if self.ready:
            return
        while self.full < 20 and len(self.tab) < 148000 and clock() < until:
            if not self.layer(until):
                break
        t = self.tab
        L = SMALL
        cost = [INF] * (L + 1)
        expr = [None] * (L + 1)
        for x in range(1, L + 1):
            hit = t.get(x)
            if hit:
                cost[x], expr[x] = hit
        offsets = [(x, cost[x], expr[x]) for x in range(1, 1501)
                   if cost[x] <= 5 or x <= 10 and expr[x] is not None]
        for x in range(1, L + 1):
            bc = cost[x]
            if bc > self.full:
                be = expr[x]
                for a, c, e in offsets:
                    if a < x and c + cost[x-a] < bc:
                        bc = c + cost[x-a]
                        be = op(expr[x-a], '+', e)
                    if x + a <= L and c + cost[x+a] < bc:
                        bc = c + cost[x+a]
                        be = op(expr[x+a], '-', e)
                cost[x], expr[x] = bc, be
            for a in range(2, min(x, L // x) + 1):
                c = bc + cost[a]
                if c < cost[a*x]:
                    cost[a*x] = c
                    expr[a*x] = op(expr[x], '*', expr[a])
        for x in range(L, 0, -1):
            bc = cost[x]
            if bc <= self.full:
                continue
            be = expr[x]
            for a, c, e in offsets:
                if x + a <= L and cost[x+a] + c < bc:
                    bc = cost[x+a] + c
                    be = op(expr[x+a], '-', e)
                if 1 < a <= L // x and cost[x*a] + c < bc:
                    bc = cost[x*a] + c
                    be = op(expr[x*a], '/', e)
            cost[x], expr[x] = bc, be
        for x in range(1, L + 1):
            c = cost[x]
            if x not in t:
                while len(self.layers) <= c:
                    self.layers.append([])
                self.layers[c].append((x, expr[x]))
                t[x] = c, expr[x]
            elif t[x][0] > c:
                t[x] = c, expr[x]
        self.bases = []
        for c, group in enumerate(self.layers):
            group.sort()
            if len(self.bases) < 40000:
                for a, e in group:
                    if 1 < a < 10 ** 13:
                        self.bases.append((a, c, e))
                        if len(self.bases) == 40000:
                            break
        self.fastbases = self.bases[:90]
        self.ready = True

    def radix(self, n):
        t = self.tab
        hit = t.get(n)
        if hit:
            return hit
        result = None
        for k in (10000, 1000, 100, 1111, int(self.s * 3)):
            c, e = t[k]
            v = n
            s = []
            while v not in t:
                v, r = divmod(v, k)
                s.append(r)
            bc, be = t[v]
            for r in reversed(s):
                bc += c
                be = op(be, '*', e)
                if r:
                    f, h = t[r]
                    bc += f
                    be = op(be, '+', h)
            if result is None or bc < result[0]:
                result = bc, be
        return result


class Search:
    def __init__(self, bank, n, initial, aux, end):
        self.B = bank
        self.t = bank.tab
        self.n = n
        self.aux = aux
        self.best, self.answer = initial
        self.end = end
        self.spent = 0
        self.pre = self.post = ''
        self.heap = []
        self.seen = {n: 0}
        self.serial = 0
        self.rate = (0.85 if bank.d == 1 else 0.77 if bank.d <= 3 else 0.72)
        self.lb = bank.full + 1

    def record(self, c, e):
        if c + self.spent < self.best:
            self.best = c + self.spent
            self.answer = self.pre + e + self.post
            return True
        return False

    def offer(self, n, w, left, right):
        g = self.spent + w
        if n <= 0 or n > VMAX or g + 1 >= self.best:
            return
        hit = self.t.get(n)
        if hit:
            if g + hit[0] < self.best:
                self.record(w + hit[0], left + hit[1] + right)
            return
        hit = self.aux.get(n)
        if hit and g + hit[0] < self.best:
            self.record(w + hit[0], left + hit[1] + right)
        if g + self.lb >= self.best or self.seen.get(n, INF) <= g:
            return
        self.seen[n] = g
        score = g + max(self.lb, n.bit_length() * self.rate) + 0.055 * g
        self.serial += 1
        heapq.heappush(self.heap, (score, g, self.serial, n,
                                  self.pre + left, right + self.post))

    def warm(self, n):
        hit = self.t.get(n) or self.aux.get(n)
        if hit:
            return hit
        t = self.t
        bc, be = self.B.radix(n)
        for a, c, e in self.B.fastbases:
            if a >= n:
                continue
            q, r = divmod(n, a)
            h = t.get(q)
            if h:
                if not r:
                    if c + h[0] < bc:
                        bc, be = c + h[0], op(h[1], '*', e)
                else:
                    f = t.get(r)
                    if f and c + h[0] + f[0] < bc:
                        bc = c + h[0] + f[0]
                        be = op(op(h[1], '*', e), '+', f[1])
            if r:
                h = t.get(q + 1)
                if h:
                    f = t.get(a - r)
                    if f and c + h[0] + f[0] < bc:
                        bc = c + h[0] + f[0]
                        be = op(op(h[1], '*', e), '-', f[1])
            h = t.get(n+a)
            if h and c + h[0] < bc:
                bc, be = c + h[0], op(h[1], '-', e)
            h = t.get(n-a)
            if h and c + h[0] < bc:
                bc, be = c + h[0], op(h[1], '+', e)
        self.aux[n] = bc, be
        return bc, be

    def binary(self, n, quota, stop, root=False):
        t = self.t
        best = self.best - self.spent
        be = None
        cnt = 0
        for c, group in enumerate(self.B.layers):
            if 2*c >= best:
                break
            for a, e in group:
                cnt += 1
                if cnt > quota or (cnt & 1023 == 0 and clock() >= stop):
                    if be is not None:
                        self.record(best, be)
                    return
                if a < n:
                    h = t.get(n-a)
                    if h and h[0] + c < best:
                        best, be = h[0]+c, op(h[1], '+', e)
                elif a > n:
                    h = t.get(a-n)
                    if h and h[0] + c < best:
                        best, be = h[0]+c, op(e, '-', h[1])
                    if a % n == 0:
                        h = t.get(a//n)
                        if h and h[0]+c < best:
                            best, be = h[0]+c, op(e, '/', h[1])
                h = t.get(n+a)
                if h and h[0] + c < best:
                    best, be = h[0]+c, op(h[1], '-', e)
                if a > 1:
                    h = t.get(n*a)
                    if h and h[0] + c < best:
                        best, be = h[0]+c, op(h[1], '/', e)
                    if a < n and n % a == 0:
                        h = t.get(n//a)
                        if h and h[0]+c < best:
                            best, be = h[0]+c, op(h[1], '*', e)
        if be is not None:
            self.record(best, be)

    def shifts(self, n, deep):
        offer = self.offer
        for c, group in enumerate(self.B.layers):
            if c + self.spent + 1 >= self.best:
                break
            if c <= (5 if deep == 0 else 3):
                for a, e in group:
                    if a < n:
                        offer(n-a, c, '(', '+' + e + ')')
                    elif n < a < 20*n:
                        offer(a-n, c, '(' + e + '-', ')')
                    if a < 2*n:
                        offer(n+a, c, '(', '-' + e + ')')
                    if a > 1 and c <= (4 if deep == 0 else 2):
                        offer(n*a, c, '(', '/' + e + ')')
                        if a > n and a % n == 0:
                            offer(a//n, c, '(' + e + '/', ')')
            elif group:
                j = bisect.bisect_left(group, (n,))
                width = 5 if deep == 0 else 2
                for a, e in group[max(0, j-width):j+width]:
                    if a < n and a*3 > n:
                        offer(n-a, c, '(', '+' + e + ')')
                    elif n < a < 2*n:
                        offer(a-n, c, '(' + e + '-', ')')

    def powers(self, n, deep):
        t = self.t
        for p in range(2, min(64 if not deep else 8, n.bit_length()) + 1):
            cp, ep = t[p]
            if cp + self.spent + 1 >= self.best:
                continue
            a = int(n ** (1 / p) + 0.5)
            for b in (a, a-1 if a**p > n else a+1):
                if b <= 1:
                    continue
                v = b ** p
                if v > VMAX:
                    continue
                r = abs(n-v)
                if not r:
                    self.offer(b, cp, '(', '^' + ep + ')')
                    continue
                f = t.get(r)
                sign = '+' if n > v else '-'
                if f:
                    self.offer(b, cp + f[0], '((', '^'+ep+')'+sign+f[1]+')')
                h = t.get(b)
                if h and r < n//2:
                    e = op(h[1], '^', ep)
                    self.offer(r, cp + h[0], '('+e+sign, ')')

    def bases(self, n, quota, stop, root):
        t = self.t
        aux = self.aux
        offer = self.offer
        warmcount = 0
        for i, (a, c, e) in enumerate(self.B.bases):
            if i >= quota or c+1 >= self.best-self.spent:
                break
            if i & 255 == 0 and clock() >= stop:
                break
            if a >= n:
                continue
            q, r = divmod(n, a)
            if not r:
                offer(q, c, '(', '*' + e + ')')
                continue
            if q == 1:
                continue
            for u, v, sign in ((q, r, '+'), (q+1, a-r, '-')):
                h = t.get(u)
                f = t.get(v)
                if h and f:
                    w = c + h[0] + f[0]
                    if w + self.spent < self.best:
                        self.record(w, op(op(h[1], '*', e), sign, f[1]))
                    continue
                if not h and not f and root and warmcount < 360:
                    if v < u:
                        f = aux.get(v)
                        if not f:
                            f = self.warm(v)
                            warmcount += 1
                    else:
                        h = aux.get(u)
                        if not h:
                            h = self.warm(u)
                            warmcount += 1
                if f and c + f[0] + self.lb <= self.best - self.spent:
                    offer(u, c + f[0], '((', '*'+e+')'+sign+f[1]+')')
                if h and c + h[0] + self.lb <= self.best - self.spent:
                    offer(v, c + h[0], '(' + op(e, '*', h[1]) + sign, ')')

    def run(self):
        start = clock()
        dt = self.end - start
        if dt <= 0.015:
            return self.best, self.answer
        n = self.n
        self.binary(n, 500000, start + dt*0.28, True)
        self.shifts(n, 0)
        self.powers(n, 0)
        self.bases(n, 40000, start + dt*0.54, True)
        steps = 0
        while self.heap and clock() < self.end - 0.003:
            _, g, _, n, p, s = heapq.heappop(self.heap)
            if self.seen.get(n) != g or g + self.lb >= self.best:
                continue
            self.spent, self.pre, self.post = g, p, s
            steps += 1
            if steps <= 28 or g <= 3:
                count, count2 = 5200, 1700
            elif steps <= 150:
                count, count2 = 900, 450
            else:
                count, count2 = 310, 165
            self.binary(n, count, self.end)
            if g + self.lb < self.best:
                self.shifts(n, 1)
                self.bases(n, count2, self.end, False)
                if steps <= 200:
                    self.powers(n, 1)
        return self.best, self.answer


def round_answers(B, values, start):
    B.finish(start + 4.2)
    end = start + 28.2
    ans = {v: B.radix(v) for v in values}
    todo = [v for v in ans if v not in B.tab]
    aux = {}
    for i, v in enumerate(todo):
        now = clock()
        left = (end - now) / (len(todo) - i)
        if left < 0.022:
            break
        until = min(end, now + min(4.0, left))
        search = Search(B, v, ans[v], aux, until)
        ans[v] = search.run()
        aux[v] = ans[v]
        del search
    return [ans[v][1] for v in values]


def seed(banks, stop):
    for d in range(1, 10):
        if stop.is_set():
            return
        b = Bank(d)
        while b.full < 7 and not stop.is_set():
            b.layer(float('inf'))
        banks.setdefault(d, b)


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        return 1
    sock = socket.create_connection(('localhost', 7474))
    sock.sendall(name.encode('ascii') + b'\n')
    reader = sock.makefile('rb')
    banks = {}
    stop = threading.Event()
    threading.Thread(target=seed, args=(banks, stop), daemon=True).start()
    try:
        while True:
            line = reader.readline()
            if not line or line == b'TOURNAMENT_END\n':
                break
            if not line.startswith(b'ROUND '):
                continue
            start = clock()
            stop.set()
            _, rn, digit, count = line.split()
            d = int(digit)
            values = []
            for _ in range(int(count)):
                line = reader.readline()
                if not line:
                    return 0
                values.append(int(line.split()[2]))
            if d not in banks:
                banks.setdefault(d, Bank(d))
            answers = round_answers(banks[d], values, start)
            data = b''.join(b'EXPR ' + rn + b' ' + str(i).encode('ascii') +
                            b' ' + e.encode('ascii') + b'\n'
                            for i, e in enumerate(answers))
            sock.sendall(data)
    finally:
        stop.set()
        reader.close()
        sock.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
