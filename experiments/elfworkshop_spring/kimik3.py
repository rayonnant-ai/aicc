# bot author: Kimi K3 (moonshotai/kimi-k3 via OpenRouter)
# bot author: Claude Opus 4.5 (Anthropic)
import os
import sys
import socket
import time
import random

HOST = "localhost"
PORT = 7474
GT_SECONDS = 2.5
ROUND_SECONDS = 25.2
STAGNATE_SECONDS = 6.0
STAGNATE_ITERS = 250
MAX_MOVES_PER_ITER = 28


def simple_schedule(J, M, mach, dur):
    mach_free = [0] * M
    res = []
    for j in range(J):
        r = 0
        row = [0] * M
        base = j * M
        for k in range(M):
            m = mach[base + k]
            mf = mach_free[m]
            s = r if r > mf else mf
            row[k] = s
            r = s + dur[base + k]
            mach_free[m] = r
        res.append(row)
    return res


def make_decode(J, M, mach, dur):
    N = J * M

    def decode(order, start, seq):
        ptr = [0] * M
        step = [0] * J
        job_ready = [0] * J
        mach_free = [0] * M
        inq = [False] * M
        stack = []
        for m in range(M):
            if mach[order[m][0] * M] == m:
                stack.append(m)
                inq[m] = True
        cnt = 0
        while stack:
            m = stack.pop()
            inq[m] = False
            om = order[m]
            j = om[ptr[m]]
            base = j * M
            k = step[j]
            if mach[base + k] != m:
                continue
            jr = job_ready[j]
            mf = mach_free[m]
            s = jr if jr > mf else mf
            idx = base + k
            f = s + dur[idx]
            start[idx] = s
            seq[cnt] = idx
            cnt += 1
            step[j] = k + 1
            job_ready[j] = f
            mach_free[m] = f
            pi = ptr[m] + 1
            ptr[m] = pi
            if pi < J:
                j2 = om[pi]
                if (not inq[m]) and mach[j2 * M + step[j2]] == m:
                    stack.append(m)
                    inq[m] = True
            k += 1
            if k < M:
                m2 = mach[base + k]
                if (not inq[m2]) and order[m2][ptr[m2]] == j:
                    stack.append(m2)
                    inq[m2] = True
        if cnt < N:
            return -1
        cmax = 0
        for v in job_ready:
            if v > cmax:
                cmax = v
        return cmax

    return decode


def gt_order(J, M, mach, dur, jobwork, mode, rng):
    step = [0] * J
    job_ready = [0] * J
    mach_free = [0] * M
    rem = jobwork[:]
    order = [[] for _ in range(M)]
    N = J * M
    for _ in range(N):
        best_ect = -1
        mstar = -1
        for j in range(J):
            k = step[j]
            if k < M:
                idx = j * M + k
                m = mach[idx]
                mf = mach_free[m]
                jr = job_ready[j]
                est = jr if jr > mf else mf
                ect = est + dur[idx]
                if best_ect < 0 or ect < best_ect:
                    best_ect = ect
                    mstar = m
        msf = mach_free[mstar]
        cands = []
        for j in range(J):
            k = step[j]
            if k < M:
                idx = j * M + k
                if mach[idx] == mstar:
                    jr = job_ready[j]
                    est = jr if jr > msf else msf
                    if est < best_ect:
                        cands.append(j)
        if mode == 0:
            sel = cands[0]
            bw = rem[sel]
            for j in cands[1:]:
                if rem[j] > bw:
                    bw = rem[j]
                    sel = j
        elif mode == 1:
            sel = cands[0]
            bd = dur[sel * M + step[sel]]
            for j in cands[1:]:
                d = dur[j * M + step[j]]
                if d < bd:
                    bd = d
                    sel = j
        elif mode == 2:
            sel = cands[0]
            bd = dur[sel * M + step[sel]]
            for j in cands[1:]:
                d = dur[j * M + step[j]]
                if d > bd:
                    bd = d
                    sel = j
        elif mode == 3:
            sel = cands[0]
            bd = step[sel]
            for j in cands[1:]:
                if step[j] < bd:
                    bd = step[j]
                    sel = j
        else:
            if rng.random() < 0.25:
                sel = rng.choice(cands)
            else:
                sel = cands[0]
                bw = rem[sel] * rng.uniform(0.6, 1.4)
                for j in cands[1:]:
                    w = rem[j] * rng.uniform(0.6, 1.4)
                    if w > bw:
                        bw = w
                        sel = j
        k = step[sel]
        idx = sel * M + k
        jr = job_ready[sel]
        est = jr if jr > msf else msf
        f = est + dur[idx]
        order[mstar].append(sel)
        step[sel] = k + 1
        job_ready[sel] = f
        mach_free[mstar] = f
        rem[sel] -= dur[idx]
    return order


def tabu_search(J, M, mach, dur, inv, order0, decode, rng, deadline):
    N = J * M
    order = [lst[:] for lst in order0]
    pos = [[0] * J for _ in range(M)]
    start = [0] * N
    seq = [0] * N
    tail = [0] * N

    def rebuild_pos():
        for m in range(M):
            om = order[m]
            pm = pos[m]
            for i in range(J):
                pm[om[i]] = i

    rebuild_pos()
    cur = decode(order, start, seq)
    best = cur
    best_order = [lst[:] for lst in order]
    tabu = {}
    it = 0
    last_imp_it = 0
    last_imp_time = time.monotonic()

    def perturb():
        nonlocal cur, last_imp_it
        for m in range(M):
            order[m][:] = best_order[m]
        if J > 1:
            for _ in range(2 + rng.randint(0, 4)):
                mm = rng.randrange(M)
                xx = rng.randrange(J - 1)
                om = order[mm]
                om[xx], om[xx + 1] = om[xx + 1], om[xx]
                if decode(order, start, seq) < 0:
                    om[xx], om[xx + 1] = om[xx + 1], om[xx]
        rebuild_pos()
        c = decode(order, start, seq)
        if c < 0:
            for m in range(M):
                order[m][:] = best_order[m]
            rebuild_pos()
            c = decode(order, start, seq)
        cur = c
        tabu.clear()
        last_imp_it = it

    while time.monotonic() < deadline:
        it += 1
        cmax = cur
        for ii in range(N - 1, -1, -1):
            idx = seq[ii]
            j = idx // M
            k = idx - j * M
            m = mach[idx]
            t1 = tail[idx + 1] if k + 1 < M else 0
            pj1 = pos[m][j] + 1
            if pj1 < J:
                j2 = order[m][pj1]
                t2 = tail[j2 * M + inv[j2][m]]
            else:
                t2 = 0
            tail[idx] = dur[idx] + (t1 if t1 > t2 else t2)
        crit = bytearray(N)
        for idx in range(N):
            if start[idx] + tail[idx] == cmax:
                crit[idx] = 1
        moves = []
        for m in range(M):
            om = order[m]
            im = None
            run = -1
            for i in range(J):
                j = om[i]
                if crit[j * M + inv[j][m]]:
                    if run < 0:
                        run = i
                else:
                    if run >= 0:
                        if i - run >= 2:
                            moves.append((m, run))
                            if i - 2 > run:
                                moves.append((m, i - 2))
                        run = -1
            if run >= 0 and J - run >= 2:
                moves.append((m, run))
                if J - 2 > run:
                    moves.append((m, J - 2))
        if not moves:
            perturb()
            continue
        if len(moves) > MAX_MOVES_PER_ITER:
            moves = rng.sample(moves, MAX_MOVES_PER_ITER)
        best_move = None
        best_mc = None
        fb_move = None
        fb_c = None
        for (m, x) in moves:
            om = order[m]
            a = om[x]
            b = om[x + 1]
            om[x] = b
            om[x + 1] = a
            c = decode(order, start, seq)
            om[x] = a
            om[x + 1] = b
            if c < 0:
                continue
            if fb_c is None or c < fb_c:
                fb_c = c
                fb_move = (m, x)
            key = (m, a, b) if a < b else (m, b, a)
            if tabu.get(key, 0) <= it or c < best:
                if best_mc is None or c < best_mc:
                    best_mc = c
                    best_move = (m, x)
        if best_move is None:
            if fb_move is None:
                perturb()
                continue
            best_move = fb_move
            best_mc = fb_c
        m, x = best_move
        om = order[m]
        a = om[x]
        b = om[x + 1]
        om[x] = b
        om[x + 1] = a
        pos[m][a] = x + 1
        pos[m][b] = x
        key = (m, a, b) if a < b else (m, b, a)
        tabu[key] = it + 8 + rng.randint(0, 6)
        cur = best_mc
        decode(order, start, seq)
        if cur < best:
            best = cur
            best_order = [lst[:] for lst in order]
            last_imp_it = it
            last_imp_time = time.monotonic()
        else:
            if time.monotonic() - last_imp_time > STAGNATE_SECONDS:
                break
            if it - last_imp_it > STAGNATE_ITERS:
                perturb()
    return best_order, best


def solve(J, M, route, p, t0):
    N = J * M
    mach = [0] * N
    dur = [0] * N
    inv = [[0] * M for _ in range(J)]
    jobwork = [0] * J
    for j in range(J):
        base = j * M
        rj = route[j]
        pj = p[j]
        iv = inv[j]
        w = 0
        for k in range(M):
            mk = rj[k]
            dk = pj[k]
            mach[base + k] = mk
            dur[base + k] = dk
            iv[mk] = k
            w += dk
        jobwork[j] = w
    fb = simple_schedule(J, M, mach, dur)
    try:
        decode = make_decode(J, M, mach, dur)
        start = [0] * N
        seq = [0] * N
        rng = random.Random((J << 8) ^ M ^ 0x9E3779B9)
        best_order = None
        best_c = None
        gt_end = t0 + GT_SECONDS
        mode = 0
        while time.monotonic() < gt_end:
            o = gt_order(J, M, mach, dur, jobwork, mode, rng)
            c = decode(o, start, seq)
            if c >= 0 and (best_c is None or c < best_c):
                best_c = c
                best_order = o
            if mode < 4:
                mode += 1
        if best_order is None:
            return fb
        deadline = t0 + ROUND_SECONDS
        bo, bc = tabu_search(J, M, mach, dur, inv, best_order, decode, rng, deadline)
        if bo is not None and 0 <= bc and (best_c is None or bc <= best_c):
            best_order = bo
            best_c = bc
        c = decode(best_order, start, seq)
        if c < 0:
            return fb
        return [start[j * M:(j + 1) * M] for j in range(J)]
    except Exception:
        return fb


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    try:
        s = socket.create_connection((HOST, PORT))
    except Exception:
        sys.exit(1)
    try:
        s.sendall(name.encode("ascii") + b"\n")
        f = s.makefile("rb")
        while True:
            line = f.readline()
            if not line:
                break
            if line[:5] == b"ROUND":
                parts = line.split()
                rnd = int(parts[1])
                J = int(parts[2])
                M = int(parts[3])
                t0 = time.monotonic()
                route = []
                p = []
                for _ in range(J):
                    jl = f.readline().split()
                    r = [0] * M
                    d = [0] * M
                    for k in range(M):
                        r[k] = int(jl[2 + 2 * k])
                        d[k] = int(jl[3 + 2 * k])
                    route.append(r)
                    p.append(d)
                starts = solve(J, M, route, p, t0)
                out = []
                for j in range(J):
                    out.append("START %d %d %s\n" % (rnd, j, " ".join(map(str, starts[j]))))
                s.sendall("".join(out).encode("ascii"))
            elif line[:14] == b"TOURNAMENT_END":
                break
    except Exception:
        pass
    try:
        s.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
