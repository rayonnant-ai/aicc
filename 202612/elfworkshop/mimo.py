# bot author: MiMo V2.6 Pro (xiaomi/mimo-v2.6-pro via OpenRouter)
# bot author: Claude (Anthropic)

import heapq
import os
import random
import socket
import sys
import time

HOST = "localhost"
PORT = 7474
BUDGET = 22.0


class Connection:
    """Buffered ASCII line reader over a TCP socket."""

    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def readline(self):
        buf = self.buf
        while True:
            idx = buf.find(b"\n")
            if idx >= 0:
                self.buf = buf[idx + 1:]
                return buf[:idx].decode("ascii", "replace")
            try:
                data = self.sock.recv(65536)
            except OSError:
                return None
            if not data:
                return None
            buf += data
            self.buf = buf


class Solver:
    """Job-shop solver: dispatching-rule starts + iterated local search on
    machine sequences, evaluated by longest-path (earliest start) scheduling."""

    def __init__(self, J, M, jobs):
        self.J = J
        self.M = M
        N = J * M
        self.N = N
        dur = [0] * N
        mach = [0] * N
        for j in range(J):
            row = jobs[j]
            base = j * M
            for k in range(M):
                op = base + k
                mach[op] = row[2 * k]
                dur[op] = row[2 * k + 1]
        self.dur = dur
        self.mach = mach
        jp = [0] * N
        jsucc = [-1] * N
        for i in range(N):
            r = i % M
            if r:
                jp[i] = 1
            if r != M - 1:
                jsucc[i] = i + 1
        self.jp = jp
        self.jsucc = jsucc
        self.mpred = [-1] * N
        self.msucc = [-1] * N
        self.indeg = [0] * N
        self.indeg_base = [0] * N
        self.es = [0] * N
        self.le = [0] * N
        self.crit = [False] * N
        self.stack = []
        self.zeros = [0] * N
        self.seqs = []
        self.mk = 0

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------
    def ssgs(self, key):
        J, M, N = self.J, self.M, self.N
        dur = self.dur
        mach = self.mach
        mach_free = [0] * self.M
        job_ready = [0] * J
        nxt = [0] * J
        start = [0] * N
        heap = [(key[j * M], j) for j in range(J)]
        heapq.heapify(heap)
        while heap:
            j = heapq.heappop(heap)[1]
            k = nxt[j]
            op = j * M + k
            m = mach[op]
            s = job_ready[j]
            f = mach_free[m]
            if f > s:
                s = f
            start[op] = s
            e = s + dur[op]
            job_ready[j] = e
            mach_free[m] = e
            nxt[j] = k + 1
            if k + 1 < M:
                heapq.heappush(heap, (key[op + 1], j))
        return start

    def seqs_from_start(self, start):
        seqs = [[] for _ in range(self.M)]
        mach = self.mach
        for op in range(self.N):
            seqs[mach[op]].append(op)
        for m in range(self.M):
            seqs[m].sort(key=lambda op: start[op])
        return seqs

    def initial_keys(self, rng):
        J, M, N = self.J, self.M, self.N
        dur = self.dur
        remw = [0] * N
        for j in range(J):
            acc = 0
            base = j * M
            for k in range(M - 1, -1, -1):
                op = base + k
                acc += dur[op]
                remw[op] = acc
        keys = []
        keys.append([-remw[i] for i in range(N)])
        keys.append([-remw[i] + dur[i] * 0.001 for i in range(N)])
        keys.append([-(M - (i % M)) * 1000.0 + dur[i] for i in range(N)])
        keys.append([float(dur[i]) for i in range(N)])
        keys.append([-float(dur[i]) for i in range(N)])
        keys.append([float(i) for i in range(N)])
        keys.append([-remw[i] * 1000.0 + dur[i] for i in range(N)])
        for _ in range(10):
            keys.append([rng.random() for _ in range(N)])
        for _ in range(6):
            keys.append([-remw[i] + rng.random() * 40.0 for i in range(N)])
        for _ in range(6):
            keys.append([rng.random() * (remw[i] + 1.0) for i in range(N)])
        return keys

    # ------------------------------------------------------------------
    # state handling
    # ------------------------------------------------------------------
    def set_seqs(self, seqs):
        self.seqs = [list(s) for s in seqs]
        self._rebuild_links()

    def _rebuild_links(self):
        N = self.N
        mpred = self.mpred
        msucc = self.msucc
        for i in range(N):
            mpred[i] = -1
            msucc[i] = -1
        for seq in self.seqs:
            prev = -1
            for op in seq:
                if prev >= 0:
                    msucc[prev] = op
                    mpred[op] = prev
                prev = op
        ib = self.indeg_base
        jp = self.jp
        for i in range(N):
            ib[i] = jp[i] + (1 if mpred[i] >= 0 else 0)

    def swap(self, m, p):
        """Swap the two operations at positions p, p+1 of machine m.
        Applying the same call again restores the previous state."""
        seq = self.seqs[m]
        a = seq[p]
        b = seq[p + 1]
        x = seq[p - 1] if p > 0 else -1
        y = seq[p + 2] if p + 2 < len(seq) else -1
        msucc = self.msucc
        mpred = self.mpred
        ib = self.indeg_base
        jp = self.jp
        msucc[a] = y
        msucc[b] = a
        if x >= 0:
            msucc[x] = b
        mpred[a] = b
        mpred[b] = x
        if y >= 0:
            mpred[y] = a
        ib[a] = jp[a] + 1
        ib[b] = jp[b] + (1 if x >= 0 else 0)
        if y >= 0:
            ib[y] = jp[y] + 1
        seq[p] = b
        seq[p + 1] = a

    # ------------------------------------------------------------------
    # evaluation: longest path in the disjunctive graph
    # ------------------------------------------------------------------
    def evaluate(self):
        N = self.N
        indeg = self.indeg
        indeg[:] = self.indeg_base
        es = self.es
        es[:] = self.zeros
        stack = self.stack
        stack.clear()
        append = stack.append
        for i in range(N):
            if indeg[i] == 0:
                append(i)
        head = 0
        nstk = len(stack)
        jsucc = self.jsucc
        msucc = self.msucc
        dur = self.dur
        mk = 0
        while head < nstk:
            op = stack[head]
            head += 1
            e = es[op] + dur[op]
            if e > mk:
                mk = e
            s = jsucc[op]
            if s >= 0:
                if e > es[s]:
                    es[s] = e
                d = indeg[s] - 1
                indeg[s] = d
                if d == 0:
                    append(s)
                    nstk += 1
            s = msucc[op]
            if s >= 0:
                if e > es[s]:
                    es[s] = e
                d = indeg[s] - 1
                indeg[s] = d
                if d == 0:
                    append(s)
                    nstk += 1
        if nstk < N:
            return -1
        self.mk = mk
        return mk

    def compute_critical(self):
        N = self.N
        le = self.le
        crit = self.crit
        es = self.es
        dur = self.dur
        jsucc = self.jsucc
        msucc = self.msucc
        stack = self.stack
        mk = self.mk
        for idx in range(N - 1, -1, -1):
            op = stack[idx]
            v = mk
            s = jsucc[op]
            if s >= 0:
                t = le[s]
                if t < v:
                    v = t
            s = msucc[op]
            if s >= 0:
                t = le[s]
                if t < v:
                    v = t
            le[op] = v
            crit[op] = (es[op] + dur[op] == v)

    # ------------------------------------------------------------------
    # neighbourhoods
    # ------------------------------------------------------------------
    def block_moves(self):
        moves = []
        crit = self.crit
        for m in range(self.M):
            seq = self.seqs[m]
            n = len(seq)
            i = 0
            while i < n:
                if crit[seq[i]]:
                    lo = i
                    while i < n and crit[seq[i]]:
                        i += 1
                    hi = i - 1
                    if hi > lo:
                        moves.append((m, lo))
                        if hi - 1 != lo:
                            moves.append((m, hi - 1))
                else:
                    i += 1
        return moves

    def broad_moves(self):
        moves = []
        crit = self.crit
        for m in range(self.M):
            seq = self.seqs[m]
            for p in range(len(seq) - 1):
                if crit[seq[p]] and crit[seq[p + 1]]:
                    moves.append((m, p))
        return moves

    def full_moves(self):
        moves = []
        for m in range(self.M):
            seq = self.seqs[m]
            for p in range(len(seq) - 1):
                moves.append((m, p))
        return moves

    def try_moves(self, moves, deadline):
        monotonic = time.monotonic
        improved = False
        mk = self.mk
        swap = self.swap
        evaluate = self.evaluate
        cnt = 0
        for mv in moves:
            if (cnt & 31) == 0 and monotonic() >= deadline:
                break
            cnt += 1
            m = mv[0]
            p = mv[1]
            swap(m, p)
            nm = evaluate()
            if 0 <= nm < mk:
                mk = nm
                self.mk = nm
                improved = True
            else:
                swap(m, p)
        return improved

    def descend(self, deadline, thorough=False):
        monotonic = time.monotonic
        max_stage = 2 if thorough else 1
        stage = 0
        while True:
            if monotonic() >= deadline:
                return
            mk = self.evaluate()
            if mk < 0:
                return
            self.mk = mk
            self.compute_critical()
            if stage == 0:
                moves = self.block_moves()
            elif stage == 1:
                moves = self.broad_moves()
            else:
                moves = self.full_moves()
            if moves and self.try_moves(moves, deadline):
                stage = 0
            else:
                if stage >= max_stage:
                    return
                stage += 1

    def perturb(self, strength, rng):
        randrange = rng.randrange
        for _ in range(strength):
            m = randrange(self.M)
            seq = self.seqs[m]
            n = len(seq)
            if n < 2:
                continue
            if randrange(5) == 0:
                p = randrange(n)
                q = randrange(n)
                if p == q:
                    continue
                op = seq.pop(p)
                seq.insert(q, op)
                self._rebuild_links()
                if self.evaluate() < 0:
                    seq.pop(q)
                    seq.insert(p, op)
                    self._rebuild_links()
            else:
                p = randrange(n - 1)
                self.swap(m, p)
                if self.evaluate() < 0:
                    self.swap(m, p)


def fallback_schedule(jobs, J, M):
    starts = [[0] * M for _ in range(J)]
    t = 0
    for j in range(J):
        row = jobs[j]
        for k in range(M):
            starts[j][k] = t
            t += row[2 * k + 1]
    return starts


def solve(jobs, J, M, t0):
    deadline = t0 + BUDGET
    sol = Solver(J, M, jobs)
    rng = random.Random(0x5EED ^ (J * 1000003 + M * 7919))

    cands = []
    for key in sol.initial_keys(rng):
        if time.monotonic() >= deadline:
            break
        start = sol.ssgs(key)
        seqs = sol.seqs_from_start(start)
        sol.set_seqs(seqs)
        mk = sol.evaluate()
        if mk > 0:
            cands.append((mk, [list(s) for s in sol.seqs]))
    if not cands:
        seqs = [[op for op in range(sol.N) if sol.mach[op] == m] for m in range(M)]
        sol.set_seqs(seqs)
        sol.evaluate()
        cands.append((sol.mk, [list(s) for s in sol.seqs]))
    cands.sort(key=lambda t: t[0])
    best_mk, best_seqs = cands[0]

    sol.set_seqs(best_seqs)
    mk = sol.evaluate()
    if mk > 0:
        best_mk = mk
        best_seqs = [list(s) for s in sol.seqs]

    strength = 4
    stall = 0
    last_improve = time.monotonic()
    ils_deadline = deadline - 3.0
    while True:
        now = time.monotonic()
        if now >= ils_deadline:
            break
        if now - last_improve > 10.0 and now - t0 > 15.0:
            break
        sol.descend(ils_deadline)
        cur = sol.mk
        if 0 < cur < best_mk:
            best_mk = cur
            best_seqs = [list(s) for s in sol.seqs]
            last_improve = time.monotonic()
            stall = 0
            strength = 4
            sol.perturb(strength, rng)
        else:
            stall += 1
            if stall >= 3:
                stall = 0
                strength = min(strength + 5, 45)
                if strength >= 45 and rng.random() < 0.5:
                    key = [rng.random() for _ in range(sol.N)]
                    start = sol.ssgs(key)
                    sol.set_seqs(sol.seqs_from_start(start))
                    continue
            sol.set_seqs(best_seqs)
            sol.perturb(strength, rng)

    sol.set_seqs(best_seqs)
    sol.evaluate()
    sol.descend(deadline, thorough=True)
    if 0 < sol.mk < best_mk:
        best_mk = sol.mk
        best_seqs = [list(s) for s in sol.seqs]

    sol.set_seqs(best_seqs)
    sol.evaluate()
    es = sol.es
    starts = [[0] * M for _ in range(J)]
    for j in range(J):
        base = j * M
        row = starts[j]
        for k in range(M):
            row[k] = es[base + k]
    return starts


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection((HOST, PORT))
    except OSError:
        sys.exit(1)
    try:
        sock.sendall(name.encode("ascii") + b"\n")
    except OSError:
        sys.exit(1)

    conn = Connection(sock)
    try:
        while True:
            line = conn.readline()
            if line is None:
                break
            if line.startswith("ROUND "):
                round_num = 0
                J = 0
                M = 0
                jobs = []
                try:
                    parts = line.split()
                    round_num = int(parts[1])
                    J = int(parts[2])
                    M = int(parts[3])
                    t0 = time.monotonic()
                    for _ in range(J):
                        jl = conn.readline()
                        if jl is None:
                            raise RuntimeError("closed")
                        toks = jl.split()
                        jobs.append([int(x) for x in toks[2:]])
                    starts = solve(jobs, J, M, t0)
                except RuntimeError:
                    break
                except Exception:
                    try:
                        starts = fallback_schedule(jobs, J, M)
                    except Exception:
                        break
                out = []
                for j in range(J):
                    out.append("START %d %d %s" % (
                        round_num, j, " ".join(str(v) for v in starts[j])))
                sock.sendall(("\n".join(out) + "\n").encode("ascii"))
            elif line == "TOURNAMENT_END":
                break
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
