# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import time
import random
import gc

TIME_LIMIT = 25.0


def validate(J, M, jobs, flat):
    try:
        if flat is None or len(flat) != J * M:
            return None
        iv = [[] for _ in range(M)]
        mk = 0
        for j in range(J):
            prev = 0
            row = jobs[j]
            base = j * M
            for k in range(M):
                s = flat[base + k]
                if s < prev or s > 10000000:
                    return None
                m, d = row[k]
                prev = s + d
                iv[m].append((s, prev))
            if prev > mk:
                mk = prev
        for lst in iv:
            lst.sort()
            pe = 0
            for s, en in lst:
                if s < pe:
                    return None
                pe = en
        return mk
    except Exception:
        return None


def serial(J, M, jobs):
    flat = []
    tcur = 0
    for j in range(J):
        row = jobs[j]
        for k in range(M):
            flat.append(tcur)
            tcur += row[k][1]
    return flat


def core(J, M, jobs, deadline, holder):
    now = time.monotonic
    rnd = random.random
    randrange = random.randrange
    INF = 1 << 60
    N = J * M
    p = [0] * (N + 1)
    mach = [0] * (N + 1)
    jp = [N] * (N + 1)
    js = [N] * (N + 1)
    jobtot = [0] * J
    mload = [0] * M
    for j in range(J):
        row = jobs[j]
        base = j * M
        for k in range(M):
            o = base + k
            m, d = row[k]
            mach[o] = m
            p[o] = d
            jobtot[j] += d
            mload[m] += d
            if k > 0:
                jp[o] = o - 1
            if k < M - 1:
                js[o] = o + 1
    LB = max(max(jobtot), max(mload))

    def gt(noise):
        nxt = [0] * J
        jr = [0] * J
        mr = [0] * M
        rem = jobtot[:]
        st = [0] * N
        active = list(range(J))
        while active:
            bc = INF
            bm = -1
            for j in active:
                o = j * M + nxt[j]
                s = jr[j]
                m = mach[o]
                if mr[m] > s:
                    s = mr[m]
                s += p[o]
                if s < bc:
                    bc = s
                    bm = m
            mrm = mr[bm]
            bj = -1
            bp = -1.0
            for j in active:
                o = j * M + nxt[j]
                if mach[o] == bm:
                    s = jr[j]
                    if mrm > s:
                        s = mrm
                    if s < bc:
                        if noise > 0:
                            pr = rem[j] * (1.0 + noise * rnd())
                        else:
                            pr = rem[j]
                        if pr > bp:
                            bp = pr
                            bj = j
            o = bj * M + nxt[bj]
            s = jr[bj]
            if mrm > s:
                s = mrm
            st[o] = s
            s += p[o]
            jr[bj] = s
            mr[bm] = s
            rem[bj] -= p[o]
            nxt[bj] += 1
            if nxt[bj] == M:
                active.remove(bj)
        return st, max(jr)

    st, c = gt(0.0)
    holder.append(st)
    t1 = now()
    tries = 0
    while c > LB and tries < 5 and now() - t1 < 0.4 and now() < deadline:
        st2, c2 = gt(0.3)
        tries += 1
        if c2 < c:
            st, c = st2, c2
            holder.append(st)
    if c <= LB:
        return

    order = sorted(range(N), key=st.__getitem__)
    mp = [N] * (N + 1)
    ms = [N] * (N + 1)
    lastm = [N] * M
    for o in order:
        m = mach[o]
        l = lastm[m]
        mp[o] = l
        if l != N:
            ms[l] = o
        lastm[m] = o
    topo = order
    pos = [0] * (N + 1)
    pos[N] = -1
    for i, x in enumerate(topo):
        pos[x] = i
    e = [0] * (N + 1)
    t = [0] * (N + 1)
    dh = bytearray(N + 1)
    dt = bytearray(N + 1)

    def full():
        for x in topo:
            a = e[jp[x]]
            b = e[mp[x]]
            if b > a:
                a = b
            e[x] = a + p[x]
        for x in reversed(topo):
            a = t[js[x]]
            b = t[ms[x]]
            if b > a:
                a = b
            t[x] = a + p[x]
        return max(e)

    def upd(lo, hi, far, near):
        i = lo
        while i <= far:
            j = far + 1
            for x in topo[i:j]:
                if dh[x]:
                    dh[x] = 0
                    a = e[jp[x]]
                    b = e[mp[x]]
                    if b > a:
                        a = b
                    a += p[x]
                    if a != e[x]:
                        e[x] = a
                        s = js[x]
                        dh[s] = 1
                        ps = pos[s]
                        if ps > far:
                            far = ps
                        s = ms[x]
                        dh[s] = 1
                        ps = pos[s]
                        if ps > far:
                            far = ps
            i = j
        i = hi
        while i >= near:
            j = near
            if j > 0:
                seg = topo[i:j - 1:-1]
            else:
                seg = topo[i::-1]
            for x in seg:
                if dt[x]:
                    dt[x] = 0
                    a = t[js[x]]
                    b = t[ms[x]]
                    if b > a:
                        a = b
                    a += p[x]
                    if a != t[x]:
                        t[x] = a
                        s = jp[x]
                        dt[s] = 1
                        ps = pos[s]
                        if 0 <= ps < near:
                            near = ps
                        s = mp[x]
                        dt[s] = 1
                        ps = pos[s]
                        if 0 <= ps < near:
                            near = ps
            i = j - 1
        return max(e)

    def swap(x, y):
        # x immediately precedes y on their machine; make y precede x
        px = pos[x]
        py = pos[y]
        if py == px + 1:
            topo[px] = y
            topo[py] = x
            pos[y] = px
            pos[x] = py
        else:
            marked = {x}
            first = []
            second = [x]
            fa = first.append
            sa = second.append
            madd = marked.add
            for z in topo[px + 1:py]:
                if jp[z] in marked or mp[z] in marked:
                    madd(z)
                    sa(z)
                else:
                    fa(z)
            if jp[y] in marked:
                return -1, -1, -1, -1
            fa(y)
            first += second
            topo[px:py + 1] = first
            i = px
            for z in first:
                pos[z] = i
                i += 1
        a = mp[x]
        c = ms[y]
        ms[a] = y
        mp[y] = a
        ms[y] = x
        mp[x] = y
        ms[x] = c
        mp[c] = x
        dh[x] = 1
        dh[y] = 1
        dh[c] = 1
        dt[a] = 1
        dt[x] = 1
        dt[y] = 1
        pc = pos[c]
        if pc < py:
            pc = py
        pa = pos[a]
        if pa < 0:
            pa = px
        return px, py, pc, pa

    def crit(C):
        x = e.index(C)
        blk = [x]
        lastblk = blk
        blocks = []
        while True:
            r = e[x] - p[x]
            if r <= 0:
                break
            y = mp[x]
            if e[y] == r:
                blk.append(y)
            else:
                y = jp[x]
                if len(blk) > 1:
                    blocks.append(blk)
                blk = [y]
            x = y
        if len(blk) > 1:
            blocks.append(blk)
        return blocks, blk, lastblk

    def eval_seq(mp_s, ms_s):
        indeg = [0] * N
        for o in range(N):
            cdeg = 0
            if jp[o] != N:
                cdeg += 1
            if mp_s[o] != N:
                cdeg += 1
            indeg[o] = cdeg
        stack = [o for o in range(N) if indeg[o] == 0]
        sts = [0] * (N + 1)
        cnt = 0
        while stack:
            o = stack.pop()
            cnt += 1
            en = sts[o] + p[o]
            s = js[o]
            if s != N:
                if en > sts[s]:
                    sts[s] = en
                indeg[s] -= 1
                if indeg[s] == 0:
                    stack.append(s)
            s = ms_s[o]
            if s != N:
                if en > sts[s]:
                    sts[s] = en
                indeg[s] -= 1
                if indeg[s] == 0:
                    stack.append(s)
        if cnt != N:
            return None
        return sts[:N]

    C = full()
    bestC = C
    best = (mp[:], ms[:], topo[:])
    elite = [best]
    try:
        tabu = {}
        it = 0
        Lt = 10.0 + J / float(M)
        tmin = int(Lt)
        tmax = int(1.4 * Lt) + 2
        stall_limit = max(2500, min(6000, 1500000 // N))
        pmax = 4 + max(5, N // 100)
        run_best = C
        stall = 0
        while bestC > LB:
            if now() >= deadline:
                break
            it += 1
            if (it & 1023) == 0 and len(tabu) > 4000:
                tabu = {kk: vv for kk, vv in tabu.items() if vv > it}
            blocks, firstblk, lastblk = crit(C)
            chosen = None
            best_est = INF
            ties = 0
            tabu_moves = []
            for blk in blocks:
                blk.reverse()
                k = len(blk)
                if blk is not lastblk:
                    vl = blk[k - 1]
                    tv = t[vl]
                    cq = t[ms[vl]]
                    for i in range(k - 2, -1, -1):
                        u = blk[i]
                        tju = t[js[u]]
                        if tju > tv and i < k - 2:
                            continue
                        prev = e[mp[u]]
                        hs = []
                        w = i + 1
                        while w < k:
                            l = blk[w]
                            h = e[jp[l]]
                            if prev > h:
                                h = prev
                            hs.append(h)
                            prev = h + p[l]
                            w += 1
                        h = e[jp[u]]
                        if prev > h:
                            h = prev
                        q = tju if tju > cq else cq
                        est = h + p[u] + q
                        nx = q + p[u]
                        w = k - 1
                        while w > i:
                            l = blk[w]
                            q = t[js[l]]
                            if nx > q:
                                q = nx
                            nx = q + p[l]
                            val = hs[w - i - 1] + nx
                            if val > est:
                                est = val
                            w -= 1
                        if est <= best_est:
                            key = tuple(blk[i + 1:]) + (u,)
                            if tabu.get(key, 0) > it and est >= bestC:
                                tabu_moves.append((0, blk, i))
                            elif est < best_est:
                                best_est = est
                                chosen = (0, blk, i)
                                ties = 1
                            else:
                                ties += 1
                                if rnd() * ties < 1.0:
                                    chosen = (0, blk, i)
                if blk is not firstblk and (k > 2 or blk is lastblk):
                    u0 = blk[0]
                    eu = e[u0]
                    ae = e[mp[u0]]
                    for j in range(1, k):
                        v = blk[j]
                        ejv = e[jp[v]]
                        if j > 1 and ejv > eu:
                            continue
                        hv = ejv if ejv > ae else ae
                        prev = hv + p[v]
                        hs = []
                        w = 0
                        while w < j:
                            l = blk[w]
                            h = e[jp[l]]
                            if prev > h:
                                h = prev
                            hs.append(h)
                            prev = h + p[l]
                            w += 1
                        nx = t[ms[v]]
                        est = 0
                        w = j - 1
                        while w >= 0:
                            l = blk[w]
                            q = t[js[l]]
                            if nx > q:
                                q = nx
                            nx = q + p[l]
                            val = hs[w] + nx
                            if val > est:
                                est = val
                            w -= 1
                        q = t[js[v]]
                        if nx > q:
                            q = nx
                        val = hv + p[v] + q
                        if val > est:
                            est = val
                        if est <= best_est:
                            key = (v,) + tuple(blk[:j])
                            if tabu.get(key, 0) > it and est >= bestC:
                                tabu_moves.append((1, blk, j))
                            elif est < best_est:
                                best_est = est
                                chosen = (1, blk, j)
                                ties = 1
                            else:
                                ties += 1
                                if rnd() * ties < 1.0:
                                    chosen = (1, blk, j)
            if chosen is None:
                if not tabu_moves:
                    break
                chosen = tabu_moves[randrange(len(tabu_moves))]

            kind, blk, idx = chosen
            lo = N
            hi = -1
            far = -1
            near = N
            if kind == 0:
                u = blk[idx]
                tabu[tuple(blk[idx:])] = it + randrange(tmin, tmax)
                for w in range(idx + 1, len(blk)):
                    a, b, fc, na = swap(u, blk[w])
                    if a < 0:
                        break
                    if a < lo:
                        lo = a
                    if b > hi:
                        hi = b
                    if fc > far:
                        far = fc
                    if na < near:
                        near = na
            else:
                v = blk[idx]
                tabu[tuple(blk[:idx + 1])] = it + randrange(tmin, tmax)
                for w in range(idx - 1, -1, -1):
                    a, b, fc, na = swap(blk[w], v)
                    if a < 0:
                        break
                    if a < lo:
                        lo = a
                    if b > hi:
                        hi = b
                    if fc > far:
                        far = fc
                    if na < near:
                        near = na
            if hi >= 0:
                C = upd(lo, hi, far, near)

            if C < run_best:
                run_best = C
                stall = 0
                if C < bestC:
                    bestC = C
                    best = (mp[:], ms[:], topo[:])
                    elite.append(best)
                    if len(elite) > 6:
                        del elite[0]
            else:
                stall += 1
                if stall >= stall_limit:
                    if len(elite) == 1 or rnd() < 0.6:
                        src = best
                    else:
                        src = elite[randrange(len(elite))]
                    mp[:] = src[0]
                    ms[:] = src[1]
                    topo[:] = src[2]
                    i = 0
                    for x in topo:
                        pos[x] = i
                        i += 1
                    C = full()
                    tabu.clear()
                    for _ in range(randrange(3, pmax)):
                        pblocks, fb, lb = crit(C)
                        if not pblocks:
                            break
                        pb = pblocks[randrange(len(pblocks))]
                        i = randrange(len(pb) - 1)
                        a, b, fc, na = swap(pb[i + 1], pb[i])
                        if a >= 0:
                            C = upd(a, b, fc, na)
                    if C < bestC:
                        bestC = C
                        best = (mp[:], ms[:], topo[:])
                        elite.append(best)
                        if len(elite) > 6:
                            del elite[0]
                    run_best = C
                    stall = 0
    finally:
        for snap in reversed(elite):
            try:
                r = eval_seq(snap[0], snap[1])
            except Exception:
                r = None
            if r is not None:
                holder.append(r)
                break


def solve(J, M, jobs, deadline):
    holder = []
    try:
        core(J, M, jobs, deadline, holder)
    except Exception:
        pass
    bestf = None
    bestm = None
    for flat in holder:
        mk = validate(J, M, jobs, flat)
        if mk is not None and (bestm is None or mk < bestm):
            bestm = mk
            bestf = flat
    if bestf is None:
        bestf = serial(J, M, jobs)
    return bestf


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    gc.disable()
    sock = None
    tstart = time.monotonic()
    while True:
        try:
            sock = socket.create_connection(('localhost', 7474))
            break
        except Exception:
            if time.monotonic() - tstart > 9.0:
                sys.exit(1)
            time.sleep(0.1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    sock.sendall((name + '\n').encode('ascii'))
    f = sock.makefile('rb')
    while True:
        line = f.readline()
        if not line:
            break
        parts = line.split()
        if not parts:
            continue
        tag = parts[0]
        if tag == b'TOURNAMENT_END':
            break
        if tag != b'ROUND':
            continue
        t0 = time.monotonic()
        try:
            rn = int(parts[1])
            J = int(parts[2])
            M = int(parts[3])
        except Exception:
            continue
        jobs = []
        closed = False
        for _ in range(J):
            l = f.readline()
            if not l:
                closed = True
                break
            vals = l.split()
            nums = [int(v) for v in vals[2:]]
            jobs.append([(nums[2 * k], nums[2 * k + 1]) for k in range(M)])
        if closed:
            break
        try:
            flat = solve(J, M, jobs, t0 + TIME_LIMIT)
        except Exception:
            flat = serial(J, M, jobs)
        out = []
        for j in range(J):
            out.append('START %d %d %s\n' % (
                rn, j, ' '.join(map(str, flat[j * M:(j + 1) * M]))))
        try:
            sock.sendall(''.join(out).encode('ascii'))
        except Exception:
            break
        gc.collect()
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
