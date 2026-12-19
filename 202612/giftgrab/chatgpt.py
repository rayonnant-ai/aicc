# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import time
import math
import random
import heapq
from collections import deque
from functools import lru_cache


INF = 10000
CLOCK = time.monotonic


class Board:
    def __init__(self, rows):
        self.w = w = len(rows[0])
        self.h = h = len(rows)
        self.n = n = w * h
        self.floor = [i for i, c in enumerate(b"".join(rows)) if c == 46]
        self.adj = [[] for _ in range(n)]
        for i in self.floor:
            x, y = i % w, i // w
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and 0 <= yy < h and rows[yy][xx] == 46:
                    self.adj[i].append(yy * w + xx)
        self.rows = [None] * n
        self.cursor = 0
        self.schedule = {}
        self.plays = 0
        self.sample = random.Random(7353).sample(self.floor, min(34, len(self.floor)))
        self.dirs = {0: "STAY", -w: "N", w: "S", -1: "W", 1: "E"}

    def bfs(self, p, block=-1):
        d = [INF] * self.n
        d[p] = 0
        if p == block:
            return d
        q = [p]
        for x in q:
            v = d[x] + 1
            for y in self.adj[x]:
                if d[y] == INF and y != block:
                    d[y] = v
                    q.append(y)
        return d

    def dist(self, p):
        d = self.rows[p]
        if d is None:
            d = self.rows[p] = self.bfs(p)
        return d

    def warm(self):
        end = CLOCK() + 0.004
        while self.cursor < len(self.floor) and CLOCK() < end:
            self.dist(self.floor[self.cursor])
            self.cursor += 1


class Player:
    def __init__(self, board, side):
        self.b = board
        self.side = side
        self.old = {}
        self.ohist = deque(maxlen=7)
        self.reliability = [0.0] * 6
        self.pred = None
        self.last = -1
        self.want = -1
        self.failed = 0
        self.opp_idle = 0
        self.goal = -1
        self.rng = random.Random(int.from_bytes(os.urandom(8), "big"))
        self.familiar = board.plays > 0
        board.plays += 1

    def idle(self, p, o):
        b = self.b
        dp = b.dist(p)
        opts = [z for z in b.adj[p] if z != o]
        if not opts:
            return p
        ds = [b.dist(c) for c in b.sample]
        ms = [b.dist(b.n - 1 - c) for c in b.sample]
        refs = [(d, m, min(d[o], m[o])) for d, m in zip(ds, ms)]
        def quality(z):
            acc = 0
            for d, m, ref in refs:
                a, c = d[z], m[z]
                k = min(a, c)
                acc += k + .18 * (a + c) + .46 * min(6, max(-6, k - ref))
            return acc / len(refs) + .115 * dp[z] - .24 * len(b.adj[z])
        dest = min((z for z in b.floor if z != o), key=quality)
        if dest == p:
            return p
        d = b.dist(dest)
        return min(opts, key=lambda z: (d[z], quality(z)))

    def endgame(self, t, p, o, lead, gifts, stop):
        b = self.b
        steps = 151 - t
        cellmask = [0] * b.n
        vals = []
        def bit(c, v):
            h = 1 << len(vals)
            vals.append(v)
            cellmask[c] |= h
            return h
        mask = 0
        dp, do = b.dist(p), b.dist(o)
        sched = []
        relevant = set()
        for tm in range(t + 1, 151):
            pairs = []
            for c, v in b.schedule.get(tm, {}).items():
                m = b.n - 1 - c
                if min(dp[c], do[c], dp[m], do[m]) > steps:
                    continue
                relevant.update((c, m))
                pairs.append((c, m, v))
            sched.append(pairs)
        for c, v in gifts.items():
            if min(dp[c], do[c]) <= steps or c in relevant:
                mask |= bit(c, v)
        waves = []
        for pairs in sched:
            waves.append([(c, m, bit(c, v) | (bit(m, v) if m != c else 0))
                          for c, m, v in pairs])
        def matrix_value(mat, root=False):
            lows = [min(row) for row in mat]
            i = max(range(len(mat)), key=lows.__getitem__)
            lo = lows[i]
            hi = min(map(max, zip(*mat)))
            if hi - lo < .00001 or len(mat) == 1:
                if root:
                    return self.rng.choice([k for k, a in enumerate(lows) if a == lo])
                return lo
            nr, nc = len(mat), len(mat[0])
            rs, cs = [0.] * nr, [0.] * nc
            counts = [0] * nr
            reps = 70 if root else 10
            for _ in range(reps):
                counts[i] += 1
                r = mat[i]
                for j in range(nc):
                    cs[j] += r[j]
                j = min(range(nc), key=cs.__getitem__)
                for k in range(nr):
                    rs[k] += mat[k][j]
                i = max(range(nr), key=rs.__getitem__)
            if root:
                return self.rng.choices(range(nr), weights=counts)[0]
            return .5 * (max(rs) + min(cs)) / reps

        @lru_cache(None)
        def solve(level, x, y, have, diff):
            if CLOCK() >= stop:
                raise TimeoutError
            ax = [v for v in b.adj[x] if v != y] + [x]
            ay = [v for v in b.adj[y] if v != x] + [y]
            mat = []
            for u in ax:
                r = []
                for v in ay:
                    xx, yy = (x, y) if u == v else (u, v)
                    a = have & cellmask[xx] if xx != x else 0
                    c = have & cellmask[yy] if yy != y else 0
                    va = vals[a.bit_length()-1] if a else 0
                    vc = vals[c.bit_length()-1] if c else 0
                    dd = diff + va - vc
                    if level == steps - 1:
                        s = dd + (32 if dd > 0 else -32 if dd < 0 else 0)
                    else:
                        mm = have ^ a ^ c
                        for h, k, bits in waves[level]:
                            if (xx != h and yy != h and xx != k and yy != k
                                    and not mm & (cellmask[h] | cellmask[k])):
                                mm |= bits
                        s = solve(level + 1, xx, yy, mm, dd)
                    r.append(s + .04 * va - .005 * vc)
                mat.append(r)
            if level == 0:
                return ax[matrix_value(mat, True)]
            return matrix_value(mat)
        try:
            return solve(0, p, o, mask, lead)
        finally:
            solve.cache_clear()

    def move(self, t, p, o, lead, gifts, start):
        b = self.b
        n = b.n
        remaining = 151 - t
        dp, do = b.dist(p), b.dist(o)
        if t > 1:
            for c, v in gifts.items():
                if c not in self.old:
                    key = min(c, n-1-c)
                    b.schedule.setdefault(t, {})[key] = v
            self.failed = self.failed + 1 if p == self.last and self.want != p else 0
            self.opp_idle = self.opp_idle + 1 if self.ohist and o == self.ohist[-1] else 0
            if self.pred:
                for k, pr in enumerate(self.pred):
                    self.reliability[k] = (.91 * self.reliability[k] +
                                           math.log(.13 + .87 * pr.get(o, 0.)))
        self.old = gifts
        self.ohist.append(o)
        self.pred = None
        if remaining <= 3:
            try:
                return self.endgame(t, p, o, lead, gifts, start + .087)
            except TimeoutError:
                return max((c for c in b.adj[p] if c != o),
                           key=lambda c: gifts.get(c, 0), default=p)

        # Each event has its own earliest collection time, measured in moves.
        events = [(c, v, 1) for c, v in gifts.items()]
        for tm in range(t + 1, min(151, t + 51)):
            for c, v in b.schedule.get(tm, {}).items():
                m = n - 1 - c
                events.append((c, v, tm-t+1))
                if m != c:
                    events.append((m, v, tm-t+1))
        events = [e for e in events if min(dp[e[0]], do[e[0]]) <= remaining]
        if len(events) > 58:
            def key(e, d):
                return max(d[e[0]], e[2]) + .15 * d[e[0]] - 1.24 * e[1]
            ours = sorted(events, key=lambda e: key(e, dp))[:38]
            their = sorted(events, key=lambda e: key(e, do))[:26]
            events = list(dict.fromkeys(ours + their))
        if not events:
            self.goal = -1
            return self.idle(p, o)

        cells, value, rel = map(list, zip(*events))
        L = len(events)
        idx = range(L)
        bits = [1 << i for i in idx]
        curindex = {c: i for i, (c, v, r) in enumerate(events) if r == 1}
        deps = [[] for _ in idx]
        for i in idx:
            if rel[i] > 1:
                c = cells[i]
                for q in {c, n-1-c}:
                    if q in gifts:
                        deps[i].append(curindex.get(q, -1))
        drows = [b.dist(c) for c in cells]
        dij = [[max(1, d[c]) for c in cells] for d in drows]
        pd = [max(1, dp[c]) for c in cells]
        od = [max(1, do[c]) for c in cells]
        opts = [c for c in b.adj[p] if c != o]
        oopts = [c for c in b.adj[o] if c != p]
        if not opts:
            return p
        # Track headings: two equally attractive targets are not equally
        # probable if one requires the rival to retrace its last few moves.
        heading = []
        hist = list(self.ohist)
        for i, d in enumerate(drows):
            u = 0.
            for k in range(1, min(5, len(hist))):
                u += (.72 ** (k-1)) * (d[hist[-k-1]] - d[hist[-k]])
            heading.append(max(.63, min(1.58, 1 + .17 * u)))

        near = []
        for i in idx:
            nei = sorted((j for j in idx if j != i and rel[j] <= 18),
                         key=lambda j: value[j] / (dij[i][j]+2)**1.22,
                         reverse=True)[:3]
            near.append(sum(value[j] / (dij[i][j]+2) for j in nei))

        # Estimate rival itineraries with a mixture of race-aware, nearest,
        # density-aware and value-rate collectors. Fit weights during play.
        horizon = min(remaining, max(52, min(pd) + 17))
        def itinerary(m, own, rival=None):
            posd = pd if own else od
            unused = list(idx)
            eta = [INF] * L
            first = -1
            lasti = -1
            tt = 0
            while unused and tt < horizon:
                win = -1
                best = -1
                choice_a = INF
                d = posd if lasti < 0 else dij[lasti]
                for i in unused:
                    a = max(tt + d[i], rel[i])
                    if a > horizon or (rel[i] > 1 and m != 4):
                        continue
                    cost = a - tt
                    if m == 0:
                        merit = (1 + .017 * value[i]) / (cost + .5)
                    elif m == 1:
                        merit = value[i] / cost
                    elif m == 2:
                        merit = (value[i] + 1.5) / (cost + .7)
                    elif m == 5:
                        merit = (1 + .001 * (L-i)) / cost
                    else:
                        merit = (value[i] + 1.4 + 1.3 * near[i]) / (cost + 2.2)
                    if m in (2, 3, 4) and rival is not None:
                        rival_a = rival[i]
                        if a > rival_a:
                            merit *= .16 + .36 * min(1., rival_a / a)
                        elif a + 5 >= rival_a:
                            merit *= 1.16
                    if lasti < 0 and not own and m != 5:
                        merit *= heading[i]
                    if deps[i]:
                        merit *= .43
                    if merit > best:
                        best, win, choice_a = merit, i, a
                if win < 0:
                    break
                if first < 0:
                    first = win
                tt = eta[win] = choice_a
                lasti = win
                unused.remove(win)
            return eta, first
        our_eta = itinerary(4, True, od)[0]
        etas = []
        predictions = []
        raw = [math.exp(.47 * (a - max(self.reliability))) + .045 for a in self.reliability]
        weights = [a / sum(raw) for a in raw]
        probstep = {}
        for m in range(len(raw)):
            eta, f = itinerary(m, False, our_eta)
            etas.append(eta)
            if f < 0 or not oopts:
                pr = {o: 1.0}
            else:
                d = drows[f]
                low = min(d[q] for q in oopts)
                op = [q for q in oopts if d[q] == low]
                if rel[f] > 1 and od[f] == 1:
                    op = [o]
                pr = dict.fromkeys(op, 1. / len(op))
            predictions.append(pr)
            for q, h in pr.items():
                probstep[q] = probstep.get(q, 0.) + h * weights[m]
        self.pred = predictions

        # Compute first-leg routes with collision costs. Beyond the immediate
        # neighborhood, do not treat the rival as a permanent wall.
        paths = [b.dist(z) for z in opts]
        avoids = ([b.bfs(z, o) for z in opts] if dp[o] <= 5 else paths)
        initial = []
        nextcell = []
        riskcost = []
        for i, c in enumerate(cells):
            best = 1e9
            bestz = p
            bestd = INF
            risk = 0.
            for j, z in enumerate(opts):
                h = paths[j][c] + 1
                if avoids is not paths and avoids[j][c] > paths[j][c]:
                    h += min(avoids[j][c] - paths[j][c],
                             2 + min(12, self.opp_idle))
                # Do not stage on a scheduled spawn cell.
                if rel[i] == 2 and z in (c, n-1-c):
                    continue
                col = probstep.get(z, 0.) if z in b.adj[o] else 0.
                penalty = col * (1.55 + min(7, self.failed) * (.48 if lead >= 0 else 1.2))
                if lead > 0 and z == c and rel[i] == 1:
                    penalty *= .40
                if self.failed and z == self.want and z in b.adj[o]:
                    penalty += .45 * min(5, self.failed)
                k = h + penalty - .11 * min(5, do[z]) - .09 * len(b.adj[z])
                if self.last == z:
                    k += .24
                if k < best:
                    best, bestz, bestd, risk = k, z, h, penalty
            if pd[i] == 1 and c != p and rel[i] > 1 and p != n-1-c:
                bestz, bestd, risk = p, 1, 0.
            initial.append(max(rel[i], bestd + int(risk * .77 + .31)))
            nextcell.append(bestz)
            riskcost.append(risk)

        # Value each possible arrival using the distribution of opponent
        # arrival times, rather than discarding everything on their half.
        scale = (17. if not self.familiar else 21.) + min(6, min(pd) * .32)
        disc = [math.exp(-s / scale) for s in range(horizon + 1)]
        rewards = []
        depdata = []
        inactive = min(.90, max(0, self.opp_idle - 3) * .09) if dp[o] > 2 else 0.
        for i in idx:
            earliest = max(od[i], rel[i])
            eta = [v[i] for v in etas]
            threat = sum(w * math.exp(-max(0, a-earliest)/12.)
                         for w, a in zip(weights, eta))
            denial = 1. + (1.-inactive) * (.32 * threat + .16 * math.exp(-od[i]/12.))
            row = [0.] * (horizon + 1)
            for s in range(max(1, rel[i]), horizon + 1):
                loss = 0.
                if s >= earliest:
                    # Forecasts become less precise several pickups out.
                    for w, a in zip(weights, eta):
                        if a == INF:
                            continue
                        spread = min(6., .13 * a + .18)
                        if s >= a + spread:
                            loss += w
                        elif s > a - spread:
                            loss += w * (.50 + .5 * (s-a)/spread)
                    prior = min(.89, .21 + .062 * (s-earliest))
                    mix = min(.47, .11 + s * .009)
                    loss = ((1-mix) * loss + mix * prior) * (1-inactive)
                row[s] = value[i] * denial * disc[s] * (1. - min(.992, loss))
            rewards.append(row)
            depdata.append([(bits[j] if j >= 0 else 0,
                             .05 + .77 * sum(w for w, e in zip(weights, etas)
                                             if j >= 0 and e[j] < rel[i]-1))
                            for j in deps[i]])

        # Event-space orienteering beam. Merge permutations that reach the
        # same endpoint with the same visited set. A tail estimate is used
        # for pruning; the chosen route is scored on actual planned pickups.
        width = min(68, max(30, 2100 // L))
        tail = [min(10., 2.8 + near[i] * 1.35) for i in idx]
        winners = []
        bestval = -1.
        bestfirst = -1
        for i in idx:
            a = initial[i]
            if a > horizon:
                continue
            gain = rewards[i][a]
            for _, factor in depdata[i]:
                gain *= factor
            gain -= .21 * riskcost[i]
            if self.goal == cells[i] and self.failed == 0:
                gain += .24
            if nextcell[i] == self.last and p != self.last:
                gain -= .19
            score = gain + disc[a] * 1.5
            if score > bestval:
                bestval, bestfirst = score, i
            winners.append((gain + disc[a]*tail[i], gain, a, bits[i], i, i))
        if bestfirst < 0:
            feasible = [i for i in idx if initial[i] <= remaining]
            if feasible:
                i = max(feasible, key=lambda j: value[j] / initial[j])
                self.goal = cells[i]
                return nextcell[i]
            self.goal = -1
            return self.idle(p, o)
        beam = heapq.nlargest(width, winners)
        order = [sorted(idx, key=lambda j: (dij[i][j], -value[j])) for i in idx]
        deadline = start + .086
        for depth in range(1, min(16, L)):
            pool = {}
            cutoff = False
            for k, (_, gain, tm, mask, first, last) in enumerate(beam):
                if not k % 5 and CLOCK() >= deadline:
                    cutoff = True
                    break
                ds = dij[last]
                for i in order[last]:
                    arr = tm + ds[i]
                    if arr > horizon:
                        break
                    h = bits[i]
                    if mask & h:
                        continue
                    a = max(rel[i], arr)
                    if a > horizon:
                        continue
                    extra = rewards[i][a]
                    if extra < .037:
                        continue
                    if depdata[i]:
                        for bitmask, factor in depdata[i]:
                            if not mask & bitmask:
                                extra *= factor
                        if (cells[last] == cells[i] or cells[last] + cells[i] == n-1) and tm == rel[i]-1:
                            continue
                    ng = gain + extra
                    m = mask | h
                    score = ng + 1.5 * disc[a]
                    if score > bestval:
                        bestval, bestfirst = score, first
                    rank = ng + tail[i] * disc[a]
                    key = (m, i)
                    old = pool.get(key)
                    if old is None or rank > old[0]:
                        pool[key] = (rank, ng, a, m, first, i)
            if cutoff or not pool:
                break
            beam = heapq.nlargest(width, pool.values())
        self.goal = cells[bestfirst]
        return nextcell[bestfirst]


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        raise SystemExit(1)
    until = CLOCK() + 9.5
    while True:
        try:
            sock = socket.create_connection(("localhost", 7474))
            break
        except ConnectionRefusedError:
            if CLOCK() >= until:
                raise
            time.sleep(.04)
    with sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode("ascii") + b"\n")
        boards = {}
        with sock.makefile("rb") as stream:
            for line in stream:
                fields = line.split()
                if not fields:
                    continue
                typ = fields[0]
                if typ == b"GAME":
                    g, w, h = map(int, fields[1:4])
                    rows = []
                    for _ in range(h):
                        row = stream.readline()
                        if not row:
                            return
                        rows.append(row.split()[2])
                    key = tuple(rows)
                    if key not in boards:
                        boards[key] = Board(rows)
                    board = boards[key]
                    player = Player(board, fields[4])
                elif typ == b"TURN":
                    start = CLOCK()
                    t, x, y, ox, oy, sc, osc, count = map(int, fields[1:9])
                    nums = iter(map(int, fields[9:]))
                    gifts = {gx + gy*w: v for gx, gy, v in zip(nums, nums, nums)}
                    p, o = x + w*y, ox + w*oy
                    z = player.move(t, p, o, sc-osc, gifts, start)
                    player.last, player.want = p, z
                    move = board.dirs.get(z-p, "STAY")
                    sock.sendall(f"MOVE {g} {t} {move}\n".encode("ascii"))
                    board.warm()
                elif typ == b"TOURNAMENT_END":
                    break


if __name__ == "__main__":
    main()
