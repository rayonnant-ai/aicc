# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import time
import math
import random
import struct
from bisect import bisect_right
from collections import Counter
from functools import lru_cache


class TooComplex(Exception):
    pass


def layouts(groups, k, need, n, rng):
    """Sample uniformly from k-subsets which hit every required ring."""
    groups.sort(key=lambda g: (-g[0].bit_count(), g[0]))
    masks = [g[0] for g in groups]
    pools = [g[1] for g in groups]
    sizes = list(map(len, pools))
    m = len(groups)
    ends = [0]
    for s in sizes:
        ends.append(ends[-1] + s)
    suffix = [0] * (m + 1)
    for i in range(m - 1, -1, -1):
        suffix[i] = suffix[i + 1] | masks[i]
    ways = [[math.comb(s, j) for j in range(min(k, s) + 1)] for s in sizes]
    moves = {}
    visited = 0

    @lru_cache(None)
    def count(i, left, req):
        nonlocal visited
        visited += 1
        if visited > 9000:
            raise TooComplex
        if req & ~suffix[i] or left > ends[m] - ends[i]:
            return 0
        if not req:
            return math.comb(ends[m] - ends[i], left)
        if not left:
            return 0
        nxt = req & ~masks[i]
        accum = 0
        choices = []
        cutoffs = []
        for j in range(min(left, sizes[i]) + 1):
            r = nxt if j else req
            v = ways[i][j] * count(i + 1, left - j, r)
            if v:
                accum += v
                choices.append(j)
                cutoffs.append(accum)
        if accum:
            moves[i, left, req] = choices, cutoffs
        return accum

    try:
        if not count(0, k, need):
            raise TooComplex
    finally:
        count.cache_clear()

    out = []
    sample = rng.sample
    for _ in range(n):
        pts = []
        left = k
        req = need
        i = 0
        while req:
            choices, cutoffs = moves[i, left, req]
            if len(choices) == 1:
                j = choices[0]
            else:
                j = choices[bisect_right(cutoffs, rng.randrange(cutoffs[-1]))]
            if j:
                pool = pools[i]
                if j == 1:
                    pts.append(rng.choice(pool))
                elif j == sizes[i]:
                    pts.extend(pool)
                else:
                    pts.extend(sample(pool, j))
                req &= ~masks[i]
                left -= j
            i += 1
        if left:
            if i == m - 1:
                pts.extend(sample(pools[i], left))
            else:
                for v in sample(range(ends[i], ends[m]), left):
                    g = bisect_right(ends, v) - 1
                    pts.append(pools[g][v - ends[g]])
        out.append(pts)
    return out


class Oracle:
    """Evaluate hypothetical probes on many posterior layouts in parallel.

    A Python integer holds one unsigned 16-bit lane per layout. The high
    bit is scratch space for lane-wise comparisons without borrowing.
    """
    def __init__(self, samples, slopes):
        n = len(samples)
        self.n = n
        fmt = struct.Struct('<%dH' % n)
        self.unpack = fmt.unpack
        self.bytelen = 2 * n

        def pack(vals):
            return int.from_bytes(fmt.pack(*vals), 'little')

        self.one = pack([1] * n)
        guard = self.guard = self.one << 15
        self.xdata = []
        self.ydata = []
        self.tags = []
        for col in zip(*samples):
            xs, ys = zip(*col)
            self.xdata.append(pack(xs) + guard)
            self.ydata.append(pack(ys) + guard)
            st = [slopes.get(p, 0) for p in col]
            # Status 1: already have a sum measurement. 2: difference.
            # 3: vertex of one ring. 4: multiple independent measurements.
            u = pack([int(t in (2, 3)) for t in st])
            v = pack([int(t in (1, 3)) for t in st])
            base = pack([1 + bool(t) for t in st])
            self.tags.append((base, u, u ^ v))
        self.xcache = {}
        self.ycache = {}
        self.elog = [0] + [j * math.log2(n / j) for j in range(1, n + 1)]

    def axis(self, q, cache, data):
        if q in cache:
            return cache[q]
        vals = []
        shift = self.one * q
        guard = self.guard
        for z in data:
            diff = z - shift
            ge = (diff & guard) >> 15
            mask = ge * 65535
            # z has a guard bit. Both subtractions produce nonnegative
            # lanes; discard the guard after choosing the correct sign.
            mag = ((diff & mask) | (((guard << 1) + shift - z) & ~mask)) & ~guard
            vals.append((mag << 2, ge))
        cache[q] = vals
        return vals

    def evaluate(self, x, y, hit_value, fresh_value):
        xx = self.axis(x, self.xcache, self.xdata)
        yy = self.axis(y, self.ycache, self.ydata)
        guard = self.guard
        best = None
        for (a, sx), (b, sy), (base, u, flip) in zip(xx, yy, self.tags):
            cross = u ^ ((sx ^ sy) & flip)
            val = a + b + base - (cross << 1)
            if best is None:
                best = val
            else:
                choose = (((guard + best - val) & guard) >> 15) * 65535
                best ^= (best ^ val) & choose
        hist = Counter(self.unpack(best.to_bytes(self.bytelen, 'little')))
        hit = hist.get(0, 0) + hist.get(1, 0) + hist.get(2, 0)
        value = hit * hit_value
        distances = {}
        for packed, cnt in hist.items():
            d = packed >> 2
            distances[d] = distances.get(d, 0) + cnt
            if d:
                t = packed & 3
                if t == 0:
                    value += 1.85 * cnt
                elif t == 1:
                    value += fresh_value * cnt
        return value + sum(self.elog[j] for j in distances.values())


def small_search(cells):
    # Exact decision tree for a small single-gift endgame. Restrict actions
    # to possible hits and the corners of their bounding rectangle.
    a = list(cells)
    xs, ys = zip(*a)
    extra = [(x, y) for x in (min(xs), max(xs)) for y in (min(ys), max(ys))]
    actions = []
    for p in dict.fromkeys(a + extra):
        parts = {}
        for j, (x, y) in enumerate(a):
            d = abs(p[0] - x) + abs(p[1] - y)
            if d:
                parts[d] = parts.get(d, 0) | (1 << j)
        actions.append((p, tuple(parts.values())))

    @lru_cache(None)
    def best(mask):
        size = mask.bit_count()
        if size == 1:
            return 1, a[mask.bit_length() - 1]
        cost = 1 << 30
        pick = None
        for p, parts in actions:
            children = [mask & z for z in parts if mask & z]
            if mask in children:
                continue
            v = size + sum(best(z)[0] for z in children)
            if v < cost:
                cost, pick = v, p
                if cost == 2 * size - 1:
                    break
        return cost, pick

    result = best((1 << len(a)) - 1)[1]
    best.cache_clear()
    return result


class Field:
    def __init__(self, w, h, k, rng):
        self.w = w
        self.h = h
        self.left = k
        self.rng = rng
        self.cells = [(x, y) for x in range(w) for y in range(h)]
        self.obs = []
        self.probes = 0

    def update(self, q, d):
        x, y = q
        if d < 0:
            self.left -= 1
            self.cells.remove(q)
            self.obs = [(a, b, s) for a, b, s in self.obs if q not in s]
        else:
            self.cells = [(a, b) for a, b in self.cells
                          if abs(a - x) + abs(b - y) >= d]
            for _, _, s in self.obs:
                s.difference_update([p for p in s if abs(p[0]-x) + abs(p[1]-y) < d])
            ring = {p for p in self.cells if abs(p[0]-x) + abs(p[1]-y) == d}
            self.obs.append((x, y, ring))

    def query(self, compact):
        if not self.probes:
            return (0, 0)
        rng = self.rng
        w, h = self.w, self.h
        cells = self.cells
        obs = self.obs
        k = self.left
        if len(cells) == k:
            return cells[0]
        for _, _, s in obs:
            if len(s) == 1:
                return next(iter(s))
        candidates = {}
        def add(p):
            candidates[p] = None

        for x in (0, w-1):
            for y in (0, h-1):
                add((x, y))

        if k == 1 and obs:
            rem = set.intersection(*(s for _, _, s in obs))
            if len(rem) <= 14:
                return small_search(rem)
            cells = list(rem)
            # A monotone diagonal is completely decoded by probing an end.
            x, y = cells[0]
            if (all(a+b == x+y for a, b in cells)
                    or all(a-b == x-y for a, b in cells)):
                return min(cells)

        slopes = {}
        rings = []
        for x, y, s in sorted(obs, key=lambda t: len(t[2])):
            if not any(z <= s for z in rings):
                rings.append(s)
            sides = [[], [], [], []]
            for p in s:
                a, b = p
                side = 2 * (a >= x) + (b >= y)
                sides[side].append(p)
                st = 3 if a == x or b == y else (1 if side in (0, 3) else 2)
                old = slopes.get(p, 0)
                if not old:
                    slopes[p] = st
                elif old != st or old == 3:
                    slopes[p] = 4
            for side in sides:
                if side:
                    side.sort()
                    add(side[0])
                    add(side[-1])
                    add(side[len(side)//2])
                    if not compact:
                        add(side[len(side)//4])
                        add(side[len(side)*3//4])
        n = 224 if compact else 384
        if k == 1:
            pts = cells if len(cells) <= n + 80 else rng.sample(cells, n)
            samples = [[p] for p in pts]
            if len(cells) <= 96:
                for p in cells:
                    add(p)
        else:
            if len(rings) > 17:
                raise TooComplex
            membership = {}
            for i, s in enumerate(rings):
                bit = 1 << i
                for p in s:
                    membership[p] = membership.get(p, 0) | bit
            grouped = {}
            for p, mask in membership.items():
                grouped.setdefault(mask, []).append(p)
            free = [p for p in cells if p not in membership]
            if free:
                grouped[0] = free
            samples = layouts(list(grouped.items()), k, (1 << len(rings))-1, n, rng)
        freq = Counter(p for group in samples for p in group)
        common = freq.most_common(16 if compact else 28)
        if common[0][1] >= len(samples) * 0.965:
            return common[0][0]
        for p, _ in common:
            add(p)
        for _ in range(10 if compact else 22):
            add(rng.choice(rng.choice(samples)))

        # Seek both broad new projections and unambiguous crossings of old
        # ones. In particular try edge probes near ends of known segments.
        div = 5 if compact else 8
        for j in range(div+1):
            x = (w-1)*j//div
            y = (h-1)*j//div
            add((x, 0))
            add((x, h-1))
            add((0, y))
            add((w-1, y))
        for _ in range(8 if compact else 24):
            add((rng.randrange(w), rng.randrange(h)))
        for p, _ in common[:5]:
            a, b = p
            for q in ((a, 0), (a, h-1), (0, b), (w-1, b)):
                add(q)

        if len(candidates) > 235:
            # Keep likely hits and a spread of geometric choices.
            shortlist = dict.fromkeys(p for p, _ in common)
            for p in rng.sample(list(candidates), 205):
                shortlist[p] = None
            candidates = shortlist
        oracle = Oracle(samples, slopes)
        best = -1
        choice = None
        hit_value = 6.9 + 0.095 * math.log2(w*h/k)
        for x, y in candidates:
            edge = int(x in (0, w-1)) + int(y in (0, h-1))
            val = oracle.evaluate(x, y, hit_value, 0.18 + 0.34*edge)
            if val > best:
                best, choice = val, (x, y)
        return choice


def binary_finish(w, h, k):
    # From the southwest corner, the nearest gifts minimize x+y=d.
    # Probing (m,0) has distance d-m iff some minimizer has x>=m.
    while k:
        d = yield (0, 0)
        if d < 0:
            k -= 1
            continue
        lo = max(0, d-h+1)
        hi = min(w-1, d)
        while lo < hi:
            m = (lo+hi+1)//2
            ans = yield (m, 0)
            if ans < 0:
                k -= 1
                break
            if ans == d-m:
                lo = m
            else:
                hi = m-1
        else:
            yield (lo, d-lo)
            k -= 1


def strategy(w, h, k, deadline, rng):
    f = Field(w, h, k, rng)
    while f.left:
        spare = deadline - time.monotonic()
        if spare < 0.45 or f.probes >= 195:
            break
        try:
            q = f.query(spare < 0.19 * f.left)
        except TooComplex:
            break
        d = yield q
        if d < 0 and f.left == 1:
            return
        f.probes += 1
        f.update(q, d)
    yield from binary_finish(w, h, f.left)


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        raise SystemExit(1)
    # A short connection retry accommodates simultaneous process startup.
    until = time.monotonic() + 9.6
    while True:
        try:
            sock = socket.create_connection(('localhost', 7474))
            break
        except ConnectionRefusedError:
            if time.monotonic() >= until:
                raise
            time.sleep(0.025)
    with sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode('ascii') + b'\n')
        rng = random.Random(740574)
        play = None
        with sock.makefile('rb') as wire:
            while True:
                line = wire.readline()
                if not line:
                    return
                parts = line.split()
                kind = parts[0]
                if kind == b'TOURNAMENT_END':
                    return
                if kind == b'ROUND':
                    _, w, h, k, fields = map(int, parts[1:])
                    end = time.monotonic() + 29.25
                    play = None
                elif kind == b'FIELD':
                    now = time.monotonic()
                    remaining = fields - int(parts[1]) + 1
                    deadline = now + (end-now) / remaining
                    play = strategy(w, h, k, deadline, rng)
                    q = next(play)
                    sock.sendall(b'PROBE %d %d\n' % q)
                elif kind in (b'FOUND', b'DIST') and play is not None:
                    if kind == b'FOUND' and parts[1] == b'0':
                        play.close()
                        play = None
                    else:
                        q = play.send(-1 if kind == b'FOUND' else int(parts[1]))
                        sock.sendall(b'PROBE %d %d\n' % q)
                elif kind == b'INVALID':
                    play = None


if __name__ == '__main__':
    main()
