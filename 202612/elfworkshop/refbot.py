"""Reference bot (not shown to models): dispatch start + tabu search over the
N5 neighbourhood (swap the first two / last two operations of each critical
block), moves ranked by the head/tail estimate, full re-evaluation after each
accepted move. Used to measure the headroom above a priority-rule schedule.

REFTIME (seconds of search per round, default: until 3 s before the budget).
"""
import os
import random
import time

import botlib


def solve(jobs, M, deadline):
    J = len(jobs)
    N = J * M
    mach = [0] * N
    dur = [0] * N
    for j, job in enumerate(jobs):
        for k, (m, p) in enumerate(job):
            mach[j * M + k] = m
            dur[j * M + k] = p
    jpred = [o - 1 if o % M else -1 for o in range(N)]
    jsucc = [o + 1 if (o + 1) % M else -1 for o in range(N)]

    # Initial sequence: best of a few dispatch rules (most work remaining etc.).
    rem = [[sum(p for _, p in job[k:]) for k in range(M)] for job in jobs]
    best_starts, best_ms = None, None
    for key in (lambda j, k: -rem[j][k], lambda j, k: jobs[j][k][1],
                lambda j, k: -jobs[j][k][1], lambda j, k: 0):
        st = botlib.dispatch(jobs, M, key)
        ms = max(st[j][-1] + jobs[j][-1][1] for j in range(J))
        if best_ms is None or ms < best_ms:
            best_starts, best_ms = st, ms
    seqs = [[] for _ in range(M)]
    order = sorted(range(N), key=lambda o: best_starts[o // M][o % M])
    for o in order:
        seqs[mach[o]].append(o)

    def evaluate(seqs):
        mpred = [-1] * N
        msucc = [-1] * N
        for s in seqs:
            for a, b in zip(s, s[1:]):
                mpred[b] = a
                msucc[a] = b
        indeg = [0] * N
        for o in range(N):
            indeg[o] = (jpred[o] >= 0) + (mpred[o] >= 0)
        stack = [o for o in range(N) if indeg[o] == 0]
        topo = []
        while stack:
            o = stack.pop()
            topo.append(o)
            for nx in (jsucc[o], msucc[o]):
                if nx >= 0:
                    indeg[nx] -= 1
                    if indeg[nx] == 0:
                        stack.append(nx)
        if len(topo) < N:
            return None     # the sequences contain a cycle
        head = [0] * N
        for o in topo:
            a = jpred[o]
            b = mpred[o]
            h = 0
            if a >= 0:
                h = head[a] + dur[a]
            if b >= 0:
                t = head[b] + dur[b]
                if t > h:
                    h = t
            head[o] = h
        tail = [0] * N
        for o in reversed(topo):
            a = jsucc[o]
            b = msucc[o]
            t = 0
            if a >= 0:
                t = tail[a] + dur[a]
            if b >= 0:
                u = tail[b] + dur[b]
                if u > t:
                    t = u
            tail[o] = t
        ms = max(head[o] + dur[o] for o in range(N))
        return head, tail, mpred, msucc, ms

    def critical_blocks(head, tail, mpred, ms):
        # Walk one critical path back from an op that ends at the makespan.
        o = max(range(N), key=lambda x: (head[x] + dur[x] + tail[x] == ms, tail[x] == 0, head[x]))
        path = [o]
        while head[o] > 0:
            a = jpred[o]
            b = mpred[o]
            if b >= 0 and head[b] + dur[b] == head[o]:
                o = b
            else:
                o = a
            path.append(o)
        path.reverse()
        blocks = []
        cur = [path[0]]
        for o in path[1:]:
            if mach[o] == mach[cur[-1]] and o == msucc_g[cur[-1]]:
                cur.append(o)
            else:
                blocks.append(cur)
                cur = [o]
        blocks.append(cur)
        return blocks

    rng = random.Random(1)
    head, tail, mpred, msucc, ms = evaluate(seqs)
    msucc_g = msucc
    best_ms = ms
    best_head = head[:]
    tabu = {}
    it = 0
    since = 0
    best_seqs = [s[:] for s in seqs]
    stop = deadline
    if os.environ.get('REFTIME'):
        stop = min(deadline, time.monotonic() + float(os.environ['REFTIME']))
    while time.monotonic() < stop:
        it += 1
        blocks = critical_blocks(head, tail, mpred, ms)
        moves = []
        nb = len(blocks)
        for bi, b in enumerate(blocks):
            if len(b) < 2:
                continue
            if bi > 0:
                moves.append((b[0], b[1]))
            if bi < nb - 1 and (len(b) > 2 or bi == 0):
                moves.append((b[-2], b[-1]))
        if not moves:
            break   # one block: makespan is optimal
        cand = []
        for u, v in moves:
            # Estimate makespan after swapping adjacent u -> v on one machine.
            pu, pv = dur[u], dur[v]
            a = mpred[u]
            rv = head[jpred[v]] + dur[jpred[v]] if jpred[v] >= 0 else 0
            if a >= 0:
                rv = max(rv, head[a] + dur[a])
            ru = head[jpred[u]] + dur[jpred[u]] if jpred[u] >= 0 else 0
            ru = max(ru, rv + pv)
            c = msucc[v]
            qu = tail[jsucc[u]] + dur[jsucc[u]] if jsucc[u] >= 0 else 0
            if c >= 0:
                qu = max(qu, tail[c] + dur[c])
            qv = tail[jsucc[v]] + dur[jsucc[v]] if jsucc[v] >= 0 else 0
            qv = max(qv, qu + pu)
            est = max(rv + pv + qv, ru + pu + qu)
            is_tabu = tabu.get((v, u), 0) > it
            if is_tabu and est >= best_ms:
                continue
            cand.append((est, rng.random(), u, v))
        if not cand:
            tabu.clear()
            continue
        est, _, u, v = min(cand)
        s = seqs[mach[u]]
        i = s.index(u)
        s[i], s[i + 1] = v, u
        tabu[(u, v)] = it + 8 + rng.randint(0, 6)
        head, tail, mpred, msucc, ms = evaluate(seqs)
        msucc_g = msucc
        if ms < best_ms:
            best_ms, best_head = ms, head[:]
            best_seqs = [x[:] for x in seqs]
            since = 0
        else:
            since += 1
            if since > 2000:
                seqs = [x[:] for x in best_seqs]
                # Perturb: a few random adjacent swaps on the best
                # solution, each undone if it creates a cycle.
                for _ in range(3):
                    x = seqs[rng.randrange(M)]
                    i = rng.randrange(len(x) - 1)
                    x[i], x[i + 1] = x[i + 1], x[i]
                    if evaluate(seqs) is None:
                        x[i], x[i + 1] = x[i + 1], x[i]
                head, tail, mpred, msucc, ms = evaluate(seqs)
                msucc_g = msucc
                tabu.clear()
                since = 0
    return [[best_head[j * M + k] for k in range(M)] for j in range(J)]


if __name__ == '__main__':
    botlib.run(solve)
