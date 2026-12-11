# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import time
import random
from bisect import bisect_right


clock = time.monotonic


class Workshop:
    def __init__(self, jobs, seed):
        self.j = jn = len(jobs)
        self.m = mn = len(jobs[0])
        self.n = n = jn * mn
        self.ops = list(range(1, n + 1))
        self.rng = rng = random.Random(seed)
        self.machine = mach = [0] * (n + 1)
        self.p = p = [0] * (n + 1)
        self.jp = jp = [0] * (n + 1)
        self.js = js = [0] * (n + 1)
        self.first = []
        self.last = []
        self.by_m = by_m = [[] for _ in range(mn)]
        self.job = [0] * (n + 1)
        release = [0] * (n + 1)
        tail = [0] * (n + 1)
        self.lb = 0
        for j, row in enumerate(jobs):
            o = j * mn + 1
            self.first.append(o)
            self.last.append(o + mn - 1)
            length = sum(d for _, d in row)
            self.lb = max(self.lb, length)
            t = 0
            for k, (m, d) in enumerate(row):
                mach[o] = m
                p[o] = d
                by_m[m].append(o)
                self.job[o] = j
                if k:
                    jp[o] = o - 1
                    js[o - 1] = o
                release[o] = t
                t += d
                tail[o] = length - t
                o += 1
        for row in by_m:
            desc = sorted(row, key=tail.__getitem__, reverse=True)
            for r in {release[o] for o in row}:
                t = r
                for o in desc:
                    if release[o] >= r:
                        t += p[o]
                        if t + tail[o] > self.lb:
                            self.lb = t + tail[o]
        self.rem = ([tail[i] + p[i] for i in range(n + 1)],
                    [release[i] + p[i] for i in range(n + 1)])
        self.hash_a = [0] + [rng.getrandbits(31) for _ in self.ops]
        self.hash_b = [0] + [rng.getrandbits(31) for _ in self.ops]
        self.scale = sum(p) / n
        self.best = self.compress(self.ops)
        self.bc = max(self.best)
        self.pool = []

    def compress(self, seq):
        # seq is a linear extension of the job precedences.
        h = [0] * (self.n + 1)
        free = [0] * self.m
        p, ma, jp = self.p, self.machine, self.jp
        for o in seq:
            m = ma[o]
            f = h[jp[o]]
            if f < free[m]:
                f = free[m]
            h[o] = free[m] = f + p[o]
        return h

    def remember(self, h):
        c = max(h)
        if c < self.bc:
            self.bc, self.best = c, h[:]
        return c

    def forward_times(self, f, reverse):
        if not reverse:
            return f
        c = max(f)
        p = self.p
        return self.compress(sorted(self.ops, key=lambda o: c - f[o] + p[o]))

    def dispatch(self, reverse):
        rng, p, ma = self.rng, self.p, self.machine
        free = [0] * self.m
        jp, js = (self.js, self.jp) if reverse else (self.jp, self.js)
        ready = (self.last if reverse else self.first)[:]
        rem = self.rem[reverse]
        f = [0] * (self.n + 1)
        alpha = rng.choice((0, 0, 0.25, 0.65, 1))
        noise = self.scale * rng.uniform(0.4, 4.5)
        durcoef = rng.uniform(-1.8, 0.2)
        delay = rng.uniform(0.15, 2.5)
        priority = [r + durcoef * d + noise * rng.random()
                    for r, d in zip(rem, p)]
        est = [0] * len(ready)
        while ready:
            val = 1e30
            pivot = 0
            for i, o in enumerate(ready):
                a = f[jp[o]]
                b = free[ma[o]]
                t = b if b > a else a
                est[i] = t
                w = t + alpha * p[o]
                if w < val:
                    val, pivot = w, ma[o]
            best = -1e30
            ix = 0
            for i, o in enumerate(ready):
                if ma[o] == pivot and est[i] <= val:
                    w = priority[o] - delay * est[i]
                    if w > best:
                        best, ix = w, i
            o = ready[ix]
            f[o] = free[pivot] = est[ix] + p[o]
            if js[o]:
                ready[ix] = js[o]
            else:
                ready[ix] = ready[-1]
                ready.pop()
        return self.forward_times(f, reverse)

    def pack(self, seq, reverse):
        # Serial insertion, including holes before already placed operations.
        jp = self.js if reverse else self.jp
        ends = [[] for _ in range(self.m)]
        starts = [[] for _ in range(self.m)]
        ma, p = self.machine, self.p
        f = [0] * (self.n + 1)
        for o in seq:
            t = f[jp[o]]
            m, d = ma[o], p[o]
            e, s = ends[m], starts[m]
            i = bisect_right(e, t)
            while i < len(s) and t + d > s[i]:
                t = e[i]
                i += 1
            f[o] = t + d
            s.insert(i, t)
            e.insert(i, t + d)
        return self.forward_times(f, reverse)

    def sequence(self, h, reverse):
        if reverse:
            p = self.p
            return sorted(self.ops, key=lambda o: p[o] - h[o])
        return sorted(self.ops, key=h.__getitem__)

    def justify(self, h):
        rev = self.pack(self.sequence(h, True), True)
        fwd = self.pack(self.sequence(rev, False), False)
        return min((h, rev, fwd), key=max)

    def permutation_seed(self):
        # An insertion construction for common-route (flow shop) instances.
        m = self.m
        jobs = sorted(range(self.j),
                      key=lambda j: -sum(self.p[j*m+1:(j+1)*m+1]))
        rows = [self.p[j*m+1:(j+1)*m+1] for j in range(self.j)]
        perm = []
        for j in jobs:
            l = len(perm)
            heads = [[0] * (m + 1)]
            for k in perm:
                prev = heads[-1]
                nxt = [0] * (m + 1)
                row = rows[k]
                for a in range(m):
                    nxt[a+1] = max(prev[a+1], nxt[a]) + row[a]
                heads.append(nxt)
            q = [0] * (m + 1)
            best, pos = 10**9, l
            for i in range(l, -1, -1):
                t = v = 0
                for a, d in enumerate(rows[j]):
                    t = max(t, heads[i][a+1]) + d
                    v = max(v, t + q[a])
                if v < best:
                    best, pos = v, i
                if i:
                    row = rows[perm[i-1]]
                    for a in range(m-1, -1, -1):
                        q[a] = max(q[a], q[a+1]) + row[a]
            perm.insert(pos, j)
        return self.compress(o for j in perm for o in range(j*m+1, (j+1)*m+1))

    def archive(self, h):
        c = self.remember(h)
        mp = [0] * (self.n + 1)
        for row in self.by_m:
            a = 0
            for o in sorted(row, key=h.__getitem__):
                mp[o] = a
                a = o
        pool = self.pool
        nearest, dist = -1, self.n + 1
        for i, (_, _, old) in enumerate(pool):
            d = sum(x != y for x, y in zip(mp, old))
            if d < dist:
                nearest, dist = i, d
        if dist <= max(5, self.n // 14):
            if pool[nearest][0] <= c:
                return
            del pool[nearest]
        pool.append((c, h[:], mp))
        pool.sort(key=lambda e: e[0])
        del pool[12:]

    def offspring(self, phase):
        rng = self.rng
        draw = rng.random()
        if draw < 0.105:
            return self.justify(self.dispatch(rng.randrange(2)))

        pool = self.pool
        if not pool or rng.random() < 0.43:
            h = self.best
        else:
            h = pool[int((rng.random() ** 1.65) * len(pool))][1]
        rev = rng.randrange(2)
        seq = self.sequence(h, rev)
        if draw < 0.22:
            return self.pack(seq, rev)
        if draw < 0.59 or len(pool) < 2:
            # Vary job priorities without violating within-job order.
            spread = self.scale * rng.uniform(2, 13)
            if phase % 5 == 0:
                spread *= 1.9
            bias = [rng.uniform(-spread, spread) for _ in range(self.j)]
            job = self.job
            if rev:
                p = self.p
                seq.sort(key=lambda o: bias[job[o]] - h[o] + p[o])
            else:
                seq.sort(key=lambda o: bias[job[o]] + h[o])
        else:
            other = rng.choice(pool)[1]
            prob = rng.uniform(0.1, 0.65)
            mask = [rng.random() < prob for _ in range(self.j)]
            job = self.job
            sub = [o for o in self.sequence(other, rev) if mask[job[o]]]
            if draw < 0.91:
                it = iter(sub)
                seq = [next(it) if mask[job[o]] else o for o in seq]
            else:
                seq = [o for o in seq if not mask[job[o]]] + sub
        return self.justify(self.pack(seq, rev))

    def solve(self, deadline):
        different = any(self.machine[o] != self.machine[(o-1) % self.m+1]
                        for o in self.ops)
        if not different:
            self.remember(self.justify(self.permutation_seed()))
        for k in range(8):
            if clock() >= deadline or self.bc == self.lb:
                return self.best
            self.remember(self.justify(self.dispatch(k % 2)))
        phase = 0
        while clock() < deadline and self.bc > self.lb:
            h = self.best if phase == 0 else self.offspring(phase)
            state = Search(self, h)
            besth = state.h[:]
            bestc = self.remember(besth)
            stale = it = 0
            rng = self.rng
            limit = rng.randrange(680, 1500) if phase else 1200
            kickperiod = rng.randrange(150, 260)
            start = clock()
            while clock() < deadline and bestc > self.lb:
                it += 1
                kicking = stale >= kickperiod and stale % kickperiod < 9
                extended = kicking or it % 3 == 0 or stale % 70 > 54
                if not state.iteration(it, bestc, extended, kicking):
                    break
                if state.cost < bestc:
                    bestc, besth = state.cost, state.h[:]
                    stale = 0
                    if bestc < self.bc:
                        self.best, self.bc = besth, bestc
                else:
                    stale += 1
                if stale >= limit or (stale > 270 and clock() - start > 5.8):
                    break
            self.archive(besth)
            phase += 1
        return self.best


class Search:
    def __init__(self, w, initial):
        self.w = w
        self.p = p = w.p
        self.jp, self.js = jp, js = w.jp, w.js
        self.mp = mp = [0] * (w.n + 1)
        self.ms = ms = [0] * (w.n + 1)
        self.h = h = [0] * (w.n + 1)
        self.q = q = [0] * (w.n + 1)
        seq = sorted(w.ops, key=initial.__getitem__)
        last = [0] * w.m
        for o in seq:
            m = w.machine[o]
            v = last[m]
            last[m] = o
            mp[o] = v
            if v:
                ms[v] = o
            h[o] = max(h[v], h[jp[o]]) + p[o]
        for o in reversed(seq):
            q[o] = max(q[js[o]], q[ms[o]]) + p[o]
        self.cost = max(h)
        self.flags = bytearray(w.n + 1)
        self.tf = [{} for _ in h]
        self.tr = [{} for _ in h]
        self.directions = (
            (mp, ms, jp, js, h, q, self.tf, w.hash_a, w.hash_b),
            (ms, mp, js, jp, q, h, self.tr, w.hash_b, w.hash_a))
        self.fp = sum(w.hash_a[mp[o]] * w.hash_b[o] for o in seq)
        self.seen = {self.fp: 0}

    def blocks(self):
        # Trace a tight path. Sample ties in both directions, so that
        # different critical paths of the same schedule can be explored.
        w = self.w
        rng = w.rng
        fwd = rng.getrandbits(1)
        if fwd:
            ends, t, pred, other = w.first, self.q, self.ms, self.js
        else:
            ends, t, pred, other = w.last, self.h, self.mp, self.jp
        o = rng.choice([x for x in ends if t[x] == self.cost])
        p = self.p
        block_end = o
        blocks = []
        while o:
            a, b = pred[o], other[o]
            if a and t[a] == t[o] - p[o] and (t[b] != t[a] or rng.getrandbits(2)):
                o = a
            else:
                if block_end != o:
                    blocks.append((block_end, o) if fwd else (o, block_end))
                block_end = o = b
        return blocks

    def iteration(self, it, incumbent, extended, kick):
        blocks = self.blocks()
        if not blocks:
            return False
        p = self.p
        rand = self.w.rng.random
        amp = self.w.scale * 1.65 if kick else 0
        best = 1e30
        choice = None
        fp = self.fp
        seen = self.seen
        for dr, (mp, ms, jp, js, h, q, tabu, hx, hy) in enumerate(self.directions):
            for start, end in blocks:
                if dr:
                    start, end = end, start
                x = start
                while x != end:
                    a = mp[x]
                    b = ms[x]
                    v = b
                    r = h[a]
                    z = 0
                    after = False
                    jx = js[x]
                    hj, qj = h[jx], q[jx] - p[jx]
                    rx, dx, sx = h[jp[x]], p[x], q[jx]
                    # Move x past a consecutive machine segment ending at v.
                    # r is its new exit time excluding x. z estimates the
                    # longest path exiting the segment along a job edge.
                    while v:
                        dv = p[v]
                        if h[v] - dv >= hj and q[v] <= qj:
                            break
                        ready = h[jp[v]]
                        if ready > r:
                            r = ready
                        r += dv
                        zz = r + q[js[v]]
                        if zz > z:
                            z = zz
                        nv = ms[v]
                        if x == start or v == end or after:
                            out = q[nv]
                            cost = ((r if r >= rx else rx) + dx +
                                    (sx if sx >= out else out))
                            if z > cost:
                                cost = z
                            ev = cost
                            if amp:
                                ev += amp * rand()
                            if ev < best:
                                if cost >= incumbent and (
                                    tabu[v].get(x, 0) > it or
                                    (a and tabu[a].get(b, 0) > it) or
                                    (nv and tabu[x].get(nv, 0) > it)
                                ):
                                    ev += 50000
                                if ev < best:
                                    nf = (fp + hx[a] * (hy[b] - hy[x])
                                          + hx[v] * (hy[x] - hy[nv])
                                          + hx[x] * (hy[nv] - hy[b]))
                                    if seen.get(nf, -100000) > it - 800:
                                        ev += 120000
                                    ev += rand()
                                    if ev < best:
                                        best = ev
                                        choice = dr, x, v, nf
                        if v == end:
                            if not extended:
                                break
                            after = True
                        v = nv
                    x = b
        if choice is None:
            return False
        dr, x, v, nf = choice
        mp, ms = self.directions[dr][:2]
        a, b, nv = mp[x], ms[x], ms[v]
        expiry = it + self.w.rng.randrange(7, 17)
        tf, tr = (self.tr, self.tf) if dr else (self.tf, self.tr)
        if a:
            tf[a][x] = tr[x][a] = expiry
            ms[a] = b
        tf[x][b] = tr[b][x] = expiry
        if nv:
            tf[v][nv] = tr[nv][v] = expiry
            mp[nv] = x
        mp[b] = a
        ms[v], mp[x], ms[x] = x, v, nv
        self.fp = nf
        seen[nf] = it
        hf = [b, x]
        if nv:
            hf.append(nv)
        qr = [x, v]
        if a:
            qr.append(a)
        if dr:
            hf, qr = qr, hf
        self.propagate(self.h, self.jp, self.mp, self.js, self.ms, hf)
        self.propagate(self.q, self.js, self.ms, self.jp, self.mp, qr)
        self.cost = max(map(self.h.__getitem__, self.w.last))
        return True

    def propagate(self, t, jp, mp, js, ms, queue):
        # Re-establish longest-path labels only in the affected cones.
        flag, p = self.flags, self.p
        for o in queue:
            flag[o] = 1
        push = queue.append
        for o in queue:
            flag[o] = 0
            a, b = t[jp[o]], t[mp[o]]
            f = (a if a > b else b) + p[o]
            if f != t[o]:
                t[o] = f
                v = js[o]
                if v and not flag[v]:
                    flag[v] = 1
                    push(v)
                v = ms[o]
                if v and not flag[v]:
                    flag[v] = 1
                    push(v)


def play(sock):
    with sock.makefile("rb") as stream:
        while True:
            line = stream.readline()
            arrived = clock()
            if not line or line == b"TOURNAMENT_END\n":
                return
            if not line.startswith(b"ROUND "):
                continue
            _, rnd, jn, mn = line.split()
            rn, jn, mn = int(rnd), int(jn), int(mn)
            jobs = []
            for _ in range(jn):
                line = stream.readline()
                if not line:
                    return
                vals = list(map(int, line.split()[2:]))
                jobs.append(list(zip(vals[::2], vals[1::2])))
            seed = 8317823 + 751 * rn
            for row in jobs:
                for m, p in row:
                    seed = (seed * 1000003 + m * 101 + p) & 0xffffffff
            w = Workshop(jobs, seed)
            try:
                h = w.solve(arrived + 28.65)
            except Exception:
                h = w.best
            # Final serial decoding also ensures the submitted solution is
            # compact for its selected orders.
            h = w.compress(sorted(w.ops, key=h.__getitem__))
            lines = []
            for j in range(jn):
                first = j * mn + 1
                times = " ".join(str(h[o] - w.p[o]) for o in range(first, first + mn))
                lines.append(f"START {rn} {j} {times}\n")
            sock.sendall("".join(lines).encode("ascii"))


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        raise SystemExit(1)
    registration = name.encode("ascii") + b"\n"
    until = clock() + 9.4
    while True:
        try:
            sock = socket.create_connection(("localhost", 7474))
            break
        except ConnectionRefusedError:
            if clock() >= until:
                raise
            time.sleep(0.035)
    with sock:
        sock.sendall(registration)
        play(sock)


if __name__ == "__main__":
    main()
