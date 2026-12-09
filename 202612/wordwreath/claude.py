# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import time
import math
import random
import gc


class _Abort(Exception):
    pass


def scc_tarjan(n, adj):
    index = [-1] * n
    low = [0] * n
    onst = [False] * n
    comp = [-1] * n
    st = []
    idxc = 0
    nc = 0
    for r in range(n):
        if index[r] != -1:
            continue
        index[r] = low[r] = idxc
        idxc += 1
        st.append(r)
        onst[r] = True
        work = [(r, 0)]
        while work:
            v, i = work[-1]
            av = adj[v]
            if i < len(av):
                work[-1] = (v, i + 1)
                w = av[i]
                if index[w] == -1:
                    index[w] = low[w] = idxc
                    idxc += 1
                    st.append(w)
                    onst[w] = True
                    work.append((w, 0))
                elif onst[w]:
                    if index[w] < low[v]:
                        low[v] = index[w]
            else:
                work.pop()
                if work:
                    u = work[-1][0]
                    if low[v] < low[u]:
                        low[u] = low[v]
                if low[v] == index[v]:
                    while True:
                        w = st.pop()
                        onst[w] = False
                        comp[w] = nc
                        if w == v:
                            break
                    nc += 1
    return comp, nc


def check_cycle(cyc, wo):
    m = len(cyc)
    if m < 2:
        return -1
    if len(set(cyc)) != m:
        return -1
    tot = 0
    for i in range(m):
        w = wo[cyc[i - 1]].get(cyc[i])
        if w is None:
            return -1
        tot += w
    return tot


def init_cycle(n, outl, inl, wo, start):
    vis = [False] * n
    rem = [len(o) for o in outl]
    path = [start]
    vis[start] = True
    for q in inl[start]:
        rem[q] -= 1
    u = start
    while True:
        bv = -1
        bk = 1 << 60
        wu = wo[u]
        for v in outl[u]:
            if not vis[v]:
                r = rem[v]
                if r <= 0:
                    r = 1000000
                key = r * 64 - wu[v]
                if key < bk:
                    bk = key
                    bv = v
        if bv < 0:
            break
        vis[bv] = True
        path.append(bv)
        for q in inl[bv]:
            rem[q] -= 1
        u = bv
    L = len(path)
    pos = [-1] * n
    for i, v in enumerate(path):
        pos[v] = i
    pre = [0] * L
    for i in range(1, L):
        pre[i] = pre[i - 1] + wo[path[i - 1]][path[i]]
    best = -1
    bi = -1
    bj = -1
    for j in range(1, L):
        u = path[j]
        pj = pre[j]
        for v, w in wo[u].items():
            i = pos[v]
            if 0 <= i < j:
                val = pj - pre[i] + w
                if val > best:
                    best = val
                    bi = i
                    bj = j
    if best < 0:
        return None
    return path[bi:bj + 1]


def exact_search(n, wo, mo, lb, budget):
    adj = [sorted(wo[u].items(), key=lambda t: -t[1]) for u in range(n)]
    best = lb
    bestc = None
    steps = 0
    vis = [False] * n
    path = []
    s = 0

    def rec(u, wsum, rem):
        nonlocal best, bestc, steps
        steps += 1
        if steps > budget:
            raise _Abort()
        for v, w in adj[u]:
            if v == s:
                if wsum + w > best:
                    best = wsum + w
                    bestc = path[:]
            elif v > s and not vis[v]:
                if wsum + w + rem > best:
                    vis[v] = True
                    path.append(v)
                    rec(v, wsum + w, rem - mo[v])
                    path.pop()
                    vis[v] = False

    suffix = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suffix[i] = suffix[i + 1] + mo[i]
    try:
        for s in range(n):
            if suffix[s] <= best:
                break
            for i in range(n):
                vis[i] = False
            del path[:]
            path.append(s)
            vis[s] = True
            rec(s, 0, suffix[s + 1])
    except _Abort:
        return bestc, best, False
    return bestc, best, True


def anneal(n, outl, inl, wo, wi, mo, cyc, tdead, ub, rng, T0, T1):
    rnd = rng.random
    exp = math.exp
    now_f = time.time
    nxt = [-1] * n
    prv = [-1] * n
    cw = [0] * n
    m = len(cyc)
    cur = 0
    for i in range(m):
        u = cyc[i - 1]
        v = cyc[i]
        w = wo[u][v]
        nxt[u] = v
        prv[v] = u
        cw[u] = w
        cur += w
    best = cur
    best_nxt = nxt[:]
    best_anchor = cyc[0]
    anchor = cyc[0]
    t0 = now_f()
    total = tdead - t0
    if total <= 0.005:
        return None
    ratio = T1 / T0
    T = T0
    slack = 3.0 * T + 1.0
    NEG = -(1 << 60)
    MAXEXT = 8
    PEXT = 0.3
    S = 24
    it = 0
    while True:
        it += 1
        if not (it & 127):
            now = now_f()
            if now >= tdead:
                break
            T = T0 * ratio ** ((now - t0) / total)
            slack = 3.0 * T + 1.0
            if cur >= ub:
                break
        x = int(rnd() * n)
        if nxt[x] < 0:
            # ear move through a chain of free nodes containing x
            fw = [x]
            t = x
            wc = 0
            dead = False
            for _ in range(MAXEXT):
                has = False
                fr = []
                for y in outl[t]:
                    if nxt[y] >= 0:
                        has = True
                    elif y not in fw:
                        fr.append(y)
                if fr and (not has or rnd() < PEXT):
                    y = fr[int(rnd() * len(fr))]
                    wc += wo[t][y]
                    fw.append(y)
                    t = y
                else:
                    if not has:
                        dead = True
                    break
            if dead:
                continue
            bw = []
            h = x
            for _ in range(MAXEXT):
                has = False
                fr = []
                for y in inl[h]:
                    if nxt[y] >= 0:
                        has = True
                    elif y not in fw and y not in bw:
                        fr.append(y)
                if fr and (not has or rnd() < PEXT):
                    y = fr[int(rnd() * len(fr))]
                    wc += wo[y][h]
                    bw.append(y)
                    h = y
                else:
                    if not has:
                        dead = True
                    break
            if dead:
                continue
            wot = wo[t]
            mt = mo[t] + slack
            bd = NEG
            ba = -1
            bb = -1
            for a, wa in wi[h].items():
                if nxt[a] < 0:
                    continue
                base = wa + wc
                lim = base + mt
                b = nxt[a]
                seg = cw[a]
                while b != a:
                    wb = wot.get(b)
                    if wb is not None:
                        d = base + wb - seg
                        if d > bd:
                            bd = d
                            ba = a
                            bb = b
                    if seg >= lim:
                        break
                    seg += cw[b]
                    b = nxt[b]
            if ba < 0 or bb < 0:
                continue
            delta = bd
            mv = 1
        else:
            if rnd() < 0.5:
                # segment relocation / removal
                p = prv[x]
                r = rnd()
                s2 = x
                mid = -1
                internal = 0
                L = 1
                if r > 0.6:
                    s2 = nxt[x]
                    internal = cw[x]
                    L = 2
                    if s2 == p:
                        continue
                    if r > 0.85:
                        mid = s2
                        s2 = nxt[mid]
                        internal += cw[mid]
                        L = 3
                        if s2 == p:
                            continue
                nn = nxt[s2]
                if nn == p:
                    continue
                wpn = wo[p].get(nn)
                if wpn is None:
                    continue
                gb = wpn - cw[p] - cw[s2]
                wos = wo[s2]
                wix = wi[x]
                bd = NEG
                bu = -1
                for u, wu in wix.items():
                    v = nxt[u]
                    if v < 0 or u == p or u == s2 or u == mid:
                        continue
                    wv = wos.get(v)
                    if wv is not None:
                        d = wu + wv - cw[u]
                        if d > bd:
                            bd = d
                            bu = u
                rm = gb - internal
                if bu >= 0 and gb + bd >= rm:
                    delta = gb + bd
                    mv = 2
                else:
                    delta = rm
                    mv = 3
            else:
                # windowed 3-opt segment exchange
                a3 = x
                ap3 = nxt[x]
                walk = []
                y = ap3
                for _ in range(S):
                    if y == a3:
                        break
                    walk.append(y)
                    y = nxt[y]
                lw = len(walk)
                if lw < 2:
                    continue
                woa = wo[a3]
                bl = []
                for j in range(1, lw):
                    wab = woa.get(walk[j])
                    if wab is not None:
                        bl.append((j - 1, wab))
                if not bl:
                    continue
                wiap = wi[ap3]
                cwa = cw[a3]
                bd = NEG
                mb = -1
                mc = -1
                mwab = 0
                mwca = 0
                mwbc = 0
                mcp = -1
                for jc in range(1, lw):
                    c = walk[jc]
                    wca = wiap.get(c)
                    if wca is None:
                        continue
                    cp = walk[jc + 1] if jc + 1 < lw else y
                    basec = wca - cw[c] - cwa
                    for j, wab in bl:
                        if j >= jc:
                            break
                        b = walk[j]
                        wbc = wo[b].get(cp)
                        if wbc is not None:
                            d = basec + wab + wbc - cw[b]
                            if d > bd:
                                bd = d
                                mb = j
                                mc = jc
                                mwab = wab
                                mwca = wca
                                mwbc = wbc
                                mcp = cp
                if mb < 0:
                    continue
                delta = bd
                mv = 4
        # acceptance
        if delta < 0:
            if rnd() >= exp(delta / T):
                continue
            if cur > best:
                best = cur
                best_nxt = nxt[:]
                best_anchor = anchor
        # apply
        if mv == 1:
            y = nxt[ba]
            while y != bb:
                ny = nxt[y]
                nxt[y] = -1
                prv[y] = -1
                y = ny
            p = ba
            if bw:
                for y in reversed(bw):
                    nxt[p] = y
                    prv[y] = p
                    cw[p] = wo[p][y]
                    p = y
            for y in fw:
                nxt[p] = y
                prv[y] = p
                cw[p] = wo[p][y]
                p = y
            nxt[p] = bb
            prv[bb] = p
            cw[p] = wo[p][bb]
            anchor = ba
        elif mv == 2:
            v = nxt[bu]
            nxt[p] = nn
            prv[nn] = p
            cw[p] = wpn
            nxt[bu] = x
            prv[x] = bu
            cw[bu] = wix[bu]
            nxt[s2] = v
            prv[v] = s2
            cw[s2] = wos[v]
            anchor = p
        elif mv == 3:
            y = x
            for _ in range(L):
                ny = nxt[y]
                nxt[y] = -1
                prv[y] = -1
                y = ny
            nxt[p] = nn
            prv[nn] = p
            cw[p] = wpn
            anchor = p
        else:
            b = walk[mb]
            bp = walk[mb + 1]
            c = walk[mc]
            nxt[a3] = bp
            prv[bp] = a3
            cw[a3] = mwab
            nxt[c] = ap3
            prv[ap3] = c
            cw[c] = mwca
            nxt[b] = mcp
            prv[mcp] = b
            cw[b] = mwbc
            anchor = a3
        cur += delta
    if cur > best:
        best = cur
        best_nxt = nxt
        best_anchor = anchor
    res = []
    y = best_anchor
    for _ in range(n + 1):
        res.append(y)
        y = best_nxt[y]
        if y == best_anchor or y < 0:
            break
    return res


def improve(n, outl, inl, wo, wi, mo, cyc, w, tdead, ub, rng):
    t0 = time.time()
    total = tdead - t0
    if total <= 0.02:
        return cyc, w
    phases = [(0.6, 1.6, 0.1), (0.2, 0.7, 0.08), (0.2, 0.5, 0.06)]
    tcur = t0
    for frac, Ta, Tb in phases:
        tend = tcur + frac * total
        c2 = None
        try:
            c2 = anneal(n, outl, inl, wo, wi, mo, cyc, tend, ub, rng, Ta, Tb)
        except Exception:
            c2 = None
        tcur = tend
        if c2:
            w2 = check_cycle(c2, wo)
            if w2 > w:
                cyc = c2
                w = w2
        if w >= ub:
            break
    return cyc, w


def cyc_words(c, nodes, bestw):
    m = len(c)
    return [bestw[(nodes[c[i]], nodes[c[(i + 1) % m]])] for i in range(m)]


def _solve(k, words, t_start, cands, rng):
    hard_deadline = t_start + 13.0
    ids = {}
    bestw = {}
    best_self = None
    for w in words:
        a = w[:k]
        b = w[-k:]
        if a == b:
            if best_self is None or len(w) > len(best_self):
                best_self = w
            continue
        u = ids.get(a)
        if u is None:
            u = len(ids)
            ids[a] = u
        v = ids.get(b)
        if v is None:
            v = len(ids)
            ids[b] = v
        key = (u, v)
        o = bestw.get(key)
        if o is None or len(w) > len(o):
            bestw[key] = w
    gbest = 0
    if best_self is not None:
        cands.append((len(best_self), [best_self]))
        gbest = len(best_self)
    n = len(ids)
    if n == 0:
        return
    adj = [[] for _ in range(n)]
    for (u, v) in bestw:
        adj[u].append(v)
    comp, nc = scc_tarjan(n, adj)
    members = [[] for _ in range(nc)]
    for v in range(n):
        members[comp[v]].append(v)
    comps = []
    for cid in range(nc):
        nodes = members[cid]
        ln = len(nodes)
        if ln < 2:
            continue
        loc = {g: i for i, g in enumerate(nodes)}
        outl = [[] for _ in range(ln)]
        inl = [[] for _ in range(ln)]
        wo = [{} for _ in range(ln)]
        wi = [{} for _ in range(ln)]
        for i, g in enumerate(nodes):
            for h in adj[g]:
                if comp[h] == cid:
                    j = loc[h]
                    wl = len(bestw[(g, h)])
                    outl[i].append(j)
                    inl[j].append(i)
                    wo[i][j] = wl
                    wi[j][i] = wl
        mo = [(max(d.values()) if d else 0) for d in wo]
        ub = sum(mo)
        comps.append((ub, ln, nodes, outl, inl, wo, wi, mo))
    comps.sort(key=lambda c: -c[0])

    for (ub, ln, nodes, outl, inl, wo, wi, mo) in comps:
        if ub <= gbest:
            break
        if time.time() > hard_deadline:
            break
        bc = None
        bwt = -1
        nst = 6 if ln <= 3000 else 3
        for _ in range(nst):
            st = rng.randrange(ln)
            c = init_cycle(ln, outl, inl, wo, st)
            if c is not None:
                w = check_cycle(c, wo)
                if w > bwt:
                    bwt = w
                    bc = c
            if time.time() - t_start > 2.5:
                break
        if bc is None:
            continue
        cands.append((bwt, cyc_words(bc, nodes, bestw)))
        if bwt > gbest:
            gbest = bwt
        done = False
        if ln <= 30:
            try:
                c2, w2, done = exact_search(ln, wo, mo, bwt, 200000)
                if c2 is not None:
                    wchk = check_cycle(c2, wo)
                    if wchk > bwt:
                        bc = c2
                        bwt = wchk
                        cands.append((bwt, cyc_words(bc, nodes, bestw)))
            except Exception:
                done = False
        if not done and bwt < ub:
            now = time.time()
            tb = min(11.0, max(1.5, 0.05 * ln))
            tdead = min(hard_deadline, now + tb)
            if tdead - now > 0.05:
                c2, w2 = improve(ln, outl, inl, wo, wi, mo, bc, bwt, tdead, ub, rng)
                if w2 > bwt:
                    bc = c2
                    bwt = w2
                    cands.append((bwt, cyc_words(bc, nodes, bestw)))
        if bwt > gbest:
            gbest = bwt


def validate(seq, k, wordset):
    m = len(seq)
    if m == 0 or m > 26 ** k:
        return False
    if len(set(seq)) != m:
        return False
    joints = set()
    for i in range(m):
        w = seq[i]
        if w not in wordset:
            return False
        j = w[-k:]
        if j != seq[(i + 1) % m][:k]:
            return False
        if j in joints:
            return False
        joints.add(j)
    return True


def fallback(k, words):
    edges = {}
    for w in words:
        a = w[:k]
        b = w[-k:]
        if a == b:
            return [w]
        d = edges.get(a)
        if d is None:
            d = {}
            edges[a] = d
        if b not in d:
            d[b] = w
    color = {}
    for root in edges:
        if root in color:
            continue
        stack = [(root, iter(list(edges[root].items())))]
        color[root] = 1
        pathn = [root]
        pathw = []
        while stack:
            node, itr = stack[-1]
            adv = False
            for b, w in itr:
                c = color.get(b, 0)
                if c == 1:
                    i = pathn.index(b)
                    return pathw[i:] + [w]
                if c == 0 and b in edges:
                    color[b] = 1
                    stack.append((b, iter(list(edges[b].items()))))
                    pathn.append(b)
                    pathw.append(w)
                    adv = True
                    break
            if not adv:
                color[node] = 2
                stack.pop()
                pathn.pop()
                if pathw:
                    pathw.pop()
    return None


def solve_round(k, words, t_start, rnum):
    wordset = set(words)
    cands = []
    rng = random.Random(1234567 + 7919 * rnum)
    try:
        _solve(k, words, t_start, cands, rng)
    except Exception:
        pass
    try:
        cands.sort(key=lambda c: -c[0])
        for sc, seq in cands:
            try:
                if validate(seq, k, wordset):
                    return seq
            except Exception:
                continue
    except Exception:
        pass
    try:
        fb = fallback(k, words)
        if fb and validate(fb, k, wordset):
            return fb
    except Exception:
        pass
    if words:
        return [words[0]]
    return ["a"]


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    sock = None
    t_begin = time.time()
    while True:
        try:
            sock = socket.create_connection(('localhost', 7474))
            break
        except OSError:
            if time.time() - t_begin > 9.5:
                sys.exit(2)
            time.sleep(0.1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    sock.sendall((name + '\n').encode('ascii'))
    try:
        gc.disable()
    except Exception:
        pass
    f = sock.makefile('rb')
    while True:
        line = f.readline()
        if not line:
            break
        line = line.strip()
        if line.startswith(b'ROUND'):
            parts = line.split()
            try:
                rnum = int(parts[1])
                k = int(parts[2])
                N = int(parts[3])
            except Exception:
                continue
            words = []
            eof = False
            for _ in range(N):
                wl = f.readline()
                if not wl:
                    eof = True
                    break
                words.append(wl.strip().decode('ascii'))
            if eof:
                break
            t_start = time.time()
            seq = solve_round(k, words, t_start, rnum)
            out = '\n'.join(seq) + '\nEND\n'
            try:
                sock.sendall(out.encode('ascii'))
            except Exception:
                break
            try:
                gc.collect()
            except Exception:
                pass
        elif line.startswith(b'TOURNAMENT_END'):
            break
        else:
            continue
    try:
        f.close()
    except Exception:
        pass
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
