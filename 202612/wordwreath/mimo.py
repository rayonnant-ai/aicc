# bot author: MiMo V2.6 Pro (xiaomi/mimo-v2.6-pro via OpenRouter)
# bot author: GPT-5 (OpenAI)
#
# WordWreath tournament bot.
#
# A wreath is a simple directed cycle in the graph whose vertices are the
# k-letter joints (first / last k letters of a word) and whose edges are the
# words (first k -> last k).  Only the longest word for a given (first,last)
# pair can ever be used, so the search runs on that reduced weighted graph and
# maximises the total weight (= total number of letters) of a simple cycle.
#
# Pipeline:  exact small-cycle enumeration (2- and 3-cycles), randomised
# greedy walks with path closing, greedy vertex-insertion growth, then local
# search (2-opt segment reversal, Or-opt segment relocation, vertex deletion)
# followed by iterated local search with perturbations.  Every candidate is
# validated against the round's rules before it can be submitted, and a known
# good wreath is kept as a fallback.

import os
import sys
import socket
import time
import random

HOST = 'localhost'
PORT = 7474
SEARCH_SECONDS = 15.0


# --------------------------------------------------------------------- graph

class Graph:
    def __init__(self):
        self.V = 0
        self.out = []      # out[u]  : dict v -> weight (longest word u->v)
        self.outw = []     # outw[u] : dict v -> word
        self.pred = []     # pred[v] : list of u with an edge u->v
        self.k = 2
        self.loop_best = None


def build_graph(words, k):
    g = Graph()
    pairs = {}
    loop_best = None
    for w in words:
        a = w[:k]
        b = w[-k:]
        ln = len(w)
        if a == b:
            if loop_best is None or ln > loop_best[0]:
                loop_best = (ln, w)
            continue
        key = (a, b)
        cur = pairs.get(key)
        if cur is None or ln > cur[0]:
            pairs[key] = (ln, w)

    names = []
    index = {}
    for key in pairs:
        a, b = key
        if a not in index:
            index[a] = len(names)
            names.append(a)
        if b not in index:
            index[b] = len(names)
            names.append(b)

    V = len(names)
    out = [dict() for _ in range(V)]
    outw = [dict() for _ in range(V)]
    pred = [[] for _ in range(V)]
    for key in pairs:
        a, b = key
        ln, w = pairs[key]
        u = index[a]
        v = index[b]
        out[u][v] = ln
        outw[u][v] = w
        pred[v].append(u)

    g.V = V
    g.out = out
    g.outw = outw
    g.pred = pred
    g.k = k
    g.loop_best = loop_best
    return g


# --------------------------------------------------------------- cycle state

class Tour:
    def __init__(self, V):
        self.nxt = [-1] * V
        self.prv = [-1] * V
        self.w = 0
        self.size = 0
        self.head = -1

    def copy(self):
        t = Tour.__new__(Tour)
        t.nxt = self.nxt[:]
        t.prv = self.prv[:]
        t.w = self.w
        t.size = self.size
        t.head = self.head
        return t


def tour_list(t):
    if t.head < 0:
        return []
    lst = []
    v = t.head
    n = 0
    while True:
        lst.append(v)
        v = t.nxt[v]
        n += 1
        if v < 0:
            return None
        if v == t.head:
            break
        if n > t.size + 2:
            return None
    return lst


def tour_words(t, g):
    lst = tour_list(t)
    if lst is None or len(lst) != t.size or not lst:
        return None
    n = len(lst)
    ws = []
    for i in range(n):
        u = lst[i]
        v = lst[(i + 1) % n]
        w = g.outw[u].get(v)
        if w is None:
            return None
        ws.append(w)
    return ws


def tour_from_list(g, verts):
    n = len(verts)
    if n < 2:
        return None
    if len(set(verts)) != n:
        return None
    out = g.out
    tot = 0
    for i in range(n):
        a = verts[i]
        b = verts[(i + 1) % n]
        w = out[a].get(b)
        if w is None:
            return None
        tot += w
    t = Tour(g.V)
    for i in range(n):
        a = verts[i]
        b = verts[(i + 1) % n]
        t.nxt[a] = b
        t.prv[b] = a
    t.w = tot
    t.size = n
    t.head = verts[0]
    return t


def insert_at(t, x, u, v, d):
    t.nxt[u] = x
    t.prv[x] = u
    t.nxt[x] = v
    t.prv[v] = x
    t.w += d
    t.size += 1


def remove_at(t, g, x):
    u = t.prv[x]
    v = t.nxt[x]
    if u < 0 or v < 0:
        return False
    w_uv = g.out[u].get(v)
    if w_uv is None:
        return False
    d = w_uv - g.out[u][x] - g.out[x][v]
    t.nxt[u] = v
    t.prv[v] = u
    t.nxt[x] = -1
    t.prv[x] = -1
    t.w += d
    t.size -= 1
    if t.head == x:
        t.head = v
    return True


def reverse_seg(seg, t):
    a = seg[0]
    b = seg[-1]
    p0 = t.prv[a]
    s0 = t.nxt[b]
    t.nxt[p0] = b
    t.prv[b] = p0
    t.nxt[a] = s0
    t.prv[s0] = a
    n = len(seg)
    for i in range(n - 1):
        t.nxt[seg[i + 1]] = seg[i]
        t.prv[seg[i]] = seg[i + 1]


# ------------------------------------------------------------------- moves

def best_insert(t, g, x):
    best = None
    outx = g.out[x]
    for u in g.pred[x]:
        v = t.nxt[u]
        if v < 0 or v == x:
            continue
        w_uv = g.out[u][v]
        w_xv = outx.get(v)
        if w_xv is None:
            continue
        d = g.out[u][x] + w_xv - w_uv
        if best is None or d > best[0]:
            best = (d, u, v)
    return best


def grow_pass(t, g, order, min_delta):
    n = 0
    for x in order:
        if t.nxt[x] >= 0:
            continue
        b = best_insert(t, g, x)
        if b is None or b[0] < min_delta:
            continue
        insert_at(t, x, b[1], b[2], b[0])
        n += 1
    return n


def grow_all(t, g, rng, mode, until):
    order = list(range(g.V))
    for _ in range(14):
        if time.monotonic() > until:
            break
        rng.shuffle(order)
        if grow_pass(t, g, order, mode) == 0:
            break


def try_two_opt(t, g, u, p):
    if u == p:
        return False
    v = t.nxt[u]
    if v < 0 or v == p:
        return False
    q = t.nxt[p]
    if q < 0:
        return False
    out = g.out
    w_up = out[u].get(p)
    if w_up is None:
        return False
    w_vq = out[v].get(q)
    if w_vq is None:
        return False
    seg = []
    cur = v
    lim = t.size + 2
    while True:
        seg.append(cur)
        if cur == p:
            break
        nx = t.nxt[cur]
        if nx < 0:
            return False
        if cur not in out[nx]:
            return False
        cur = nx
        if len(seg) > lim:
            return False
    if len(seg) >= t.size:
        return False
    d = w_up + w_vq - out[u][v] - out[p][q]
    if d <= 0:
        return False
    reverse_seg(seg, t)
    t.w += d
    return True


def two_opt_pass(t, g, until):
    total = 0
    out = g.out
    while time.monotonic() < until:
        lst = tour_list(t)
        if lst is None:
            return total
        m = len(lst)
        if m < 4:
            return total
        pos = [-1] * g.V
        for i in range(m):
            pos[lst[i]] = i
        rv = [0] * m
        for i in range(m):
            a = lst[i]
            b = lst[(i + 1) % m]
            rv[i] = 1 if a in out[b] else 0
        P = [0] * (2 * m + 1)
        for i in range(2 * m):
            P[i + 1] = P[i] + rv[i % m]
        moves = []
        for u in lst:
            v = t.nxt[u]
            du = out[u]
            for p in du:
                if p == v:
                    continue
                if t.nxt[p] < 0:
                    continue
                q = t.nxt[p]
                w_vq = out[v].get(q)
                if w_vq is None:
                    continue
                j = pos[v]
                i2 = pos[p]
                if i2 <= j:
                    i2 += m
                if P[i2] - P[j] != i2 - j:
                    continue
                d = du[p] + w_vq - du[v] - out[p][q]
                if d > 0:
                    moves.append((-d, u, p))
        if not moves:
            return total
        moves.sort()
        applied = 0
        for item in moves:
            if applied >= 32:
                break
            if time.monotonic() > until:
                break
            if try_two_opt(t, g, item[1], item[2]):
                applied += 1
                total += 1
        if applied == 0:
            return total
    return total


def try_or_opt(t, g, x1, xs, p, rev):
    out = g.out
    seg = []
    cur = x1
    for _ in range(3):
        seg.append(cur)
        if cur == xs:
            break
        cur = t.nxt[cur]
        if cur < 0:
            return False
    if seg[-1] != xs:
        return False
    segset = set(seg)
    if p in segset:
        return False
    u = t.prv[x1]
    v = t.nxt[xs]
    if u < 0 or v < 0:
        return False
    if u in segset or v in segset:
        return False
    q = t.nxt[p]
    if q < 0 or q in segset:
        return False
    w_uv = out[u].get(v)
    if w_uv is None:
        return False
    w_pq = out[p].get(q)
    if w_pq is None:
        return False
    g_rm = out[u][x1] + out[xs][v] - w_uv
    if not rev:
        w_px1 = out[p].get(x1)
        w_xsq = out[xs].get(q)
        if w_px1 is None or w_xsq is None:
            return False
        d = w_px1 + w_xsq - w_pq - g_rm
        if d <= 0:
            return False
        t.nxt[u] = v
        t.prv[v] = u
        t.nxt[p] = x1
        t.prv[x1] = p
        t.nxt[xs] = q
        t.prv[q] = xs
        t.w += d
        return True
    for i in range(len(seg) - 1):
        if seg[i] not in out[seg[i + 1]]:
            return False
    w_pxs = out[p].get(xs)
    w_x1q = out[x1].get(q)
    if w_pxs is None or w_x1q is None:
        return False
    d = w_pxs + w_x1q - w_pq - g_rm
    if d <= 0:
        return False
    t.nxt[u] = v
    t.prv[v] = u
    for i in range(len(seg) - 1):
        a = seg[i]
        b = seg[i + 1]
        t.nxt[b] = a
        t.prv[a] = b
    t.nxt[p] = xs
    t.prv[xs] = p
    t.nxt[x1] = q
    t.prv[q] = x1
    t.w += d
    return True


def or_opt_pass(t, g, until):
    total = 0
    out = g.out
    while time.monotonic() < until:
        lst = tour_list(t)
        if lst is None:
            return total
        m = len(lst)
        if m < 4:
            return total
        moves = []
        for i in range(m):
            seg = []
            segset = set()
            cur = lst[i]
            for _ in range(3):
                if cur in segset:
                    break
                seg.append(cur)
                segset.add(cur)
                x1 = seg[0]
                xs = seg[-1]
                u = t.prv[x1]
                v = t.nxt[xs]
                if u < 0 or v < 0 or u in segset or v in segset:
                    break
                w_uv = out[u].get(v)
                if w_uv is not None:
                    g_rm = out[u][x1] + out[xs][v] - w_uv
                    for p in g.pred[x1]:
                        if p in segset:
                            continue
                        q = t.nxt[p]
                        if q < 0 or q in segset:
                            continue
                        w_pq = out[p].get(q)
                        if w_pq is None:
                            continue
                        w_xsq = out[xs].get(q)
                        if w_xsq is None:
                            continue
                        d = out[p][x1] + w_xsq - w_pq - g_rm
                        if d > 0:
                            moves.append((-d, x1, xs, p, False))
                    revok = True
                    for j in range(len(seg) - 1):
                        if seg[j] not in out[seg[j + 1]]:
                            revok = False
                            break
                    if revok:
                        for p in g.pred[xs]:
                            if p in segset:
                                continue
                            q = t.nxt[p]
                            if q < 0 or q in segset:
                                continue
                            w_pq = out[p].get(q)
                            if w_pq is None:
                                continue
                            w_x1q = out[x1].get(q)
                            if w_x1q is None:
                                continue
                            d = out[p][xs] + w_x1q - w_pq - g_rm
                            if d > 0:
                                moves.append((-d, x1, xs, p, True))
                cur = t.nxt[cur]
                if cur < 0:
                    break
        if not moves:
            return total
        moves.sort()
        applied = 0
        for item in moves:
            if applied >= 48:
                break
            if time.monotonic() > until:
                break
            if try_or_opt(t, g, item[1], item[2], item[3], item[4]):
                applied += 1
                total += 1
        if applied == 0:
            return total
    return total


def delete_pass(t, g):
    if t.size <= 2:
        return 0
    lst = tour_list(t)
    if lst is None:
        return 0
    n = 0
    for x in lst:
        if t.size <= 2:
            break
        u = t.prv[x]
        v = t.nxt[x]
        w_uv = g.out[u].get(v)
        if w_uv is None:
            continue
        d = w_uv - g.out[u][x] - g.out[x][v]
        if d > 0:
            if remove_at(t, g, x):
                n += 1
    return n


def local_search(t, g, rng, until):
    order = list(range(g.V))
    while time.monotonic() < until:
        prog = False
        rng.shuffle(order)
        if grow_pass(t, g, order, 1):
            prog = True
        if two_opt_pass(t, g, until):
            prog = True
        if or_opt_pass(t, g, until):
            prog = True
        if delete_pass(t, g):
            prog = True
        if not prog:
            break
    return t


def perturb(t, g, rng, nrem):
    lst = tour_list(t)
    if lst is None or len(lst) < 4:
        return
    nrem = min(nrem, len(lst) - 2)
    if nrem < 1:
        return
    xs = rng.sample(lst, nrem)
    for x in xs:
        if t.size <= 2:
            break
        remove_at(t, g, x)
    rng.shuffle(xs)
    for x in xs:
        b = best_insert(t, g, x)
        if b is None:
            continue
        insert_at(t, x, b[1], b[2], b[0])


# -------------------------------------------------------- seed constructions

def best_two_cycle(g):
    out = g.out
    best = None
    for u in range(g.V):
        du = out[u]
        for v in du:
            if v < u:
                continue
            w2 = out[v].get(u)
            if w2 is None:
                continue
            tot = du[v] + w2
            if best is None or tot > best[0]:
                best = (tot, [u, v])
    return best


def best_three_cycle(g):
    out = g.out
    best = None
    for u in range(g.V):
        du = out[u]
        for v in du:
            w1 = du[v]
            dv = out[v]
            for x in dv:
                if x == u:
                    continue
                w3 = out[x].get(u)
                if w3 is None:
                    continue
                tot = w1 + dv[x] + w3
                if best is None or tot > best[0]:
                    best = (tot, [u, v, x])
    return best


def walk_cycles(g, rng, count, until):
    V = g.V
    out = g.out
    starts = [u for u in range(V) if out[u]]
    if not starts:
        return []
    res = []
    ns = len(starts)
    for _ in range(count):
        if time.monotonic() > until:
            break
        s = starts[rng.randrange(ns)]
        visited = {s}
        path = [s]
        psum = [0]
        cur = s
        while True:
            cands = []
            du = out[cur]
            for v in du:
                if v not in visited:
                    cands.append((du[v], v))
            if not cands:
                break
            cands.sort(reverse=True)
            top = cands[:4]
            if rng.random() < 0.7:
                idx = 0
            else:
                idx = rng.randrange(len(top))
            wt, nv = top[idx]
            path.append(nv)
            visited.add(nv)
            psum.append(psum[-1] + wt)
            cur = nv
        best = None
        for i in range(len(path) - 1):
            wc = out[cur].get(path[i])
            if wc is None:
                continue
            tot = psum[-1] - psum[i] + wc
            if best is None or tot > best[0]:
                best = (tot, i)
        if best is not None:
            res.append((best[0], path[best[1]:]))
    return res


def find_any_cycle(g):
    V = g.V
    state = [0] * V
    for s in range(V):
        if state[s] != 0 or not g.out[s]:
            continue
        path = [s]
        state[s] = 1
        stack = [iter(list(g.out[s].keys()))]
        while stack:
            it = stack[-1]
            adv = False
            for v in it:
                if state[v] == 1:
                    i = path.index(v)
                    return path[i:]
                if state[v] == 0:
                    state[v] = 1
                    path.append(v)
                    stack.append(iter(list(g.out[v].keys())))
                    adv = True
                    break
            if not adv:
                state[path[-1]] = 2
                stack.pop()
                path.pop()
    return None


# ---------------------------------------------------------------- validation

def verify_wreath(ws, k, wordset):
    n = len(ws)
    if n == 0:
        return False
    if n > 26 ** k:
        return False
    if len(set(ws)) != n:
        return False
    joints = set()
    for i in range(n):
        w = ws[i]
        if w not in wordset:
            return False
        lw = len(w)
        if lw < k or lw > 32:
            return False
        for ch in w:
            if ch < 'a' or ch > 'z':
                return False
        j = w[-k:]
        if j in joints:
            return False
        joints.add(j)
        nx = ws[(i + 1) % n]
        if nx[:k] != j:
            return False
    return True


# -------------------------------------------------------------------- solver

def compute(k, words, deadline):
    best_words = None
    try:
        g = build_graph(words, k)
        wordset = set(words)
        rng = random.Random(1234567 + 31 * k + len(words))

        best_score = -1
        best_words = None
        best_t = None

        if g.loop_best is not None:
            best_score = g.loop_best[0]
            best_words = [g.loop_best[1]]

        def record(t):
            nonlocal best_score, best_words, best_t
            ws = tour_words(t, g)
            if ws is None:
                return
            sc = 0
            for w in ws:
                sc += len(w)
            if sc <= best_score:
                return
            if not verify_wreath(ws, k, wordset):
                return
            best_score = sc
            best_words = ws
            best_t = t.copy()

        seeds = []

        b2 = best_two_cycle(g)
        if b2 is not None:
            seeds.append(b2[1])

        cost3 = 0
        for v in range(g.V):
            cost3 += len(g.out[v]) * len(g.pred[v])
        if cost3 <= 25000000:
            b3 = best_three_cycle(g)
            if b3 is not None:
                seeds.append(b3[1])

        walks = walk_cycles(g, rng, 40, min(deadline, time.monotonic() + 1.5))
        walks.sort(key=lambda r: -r[0])
        for _, cyc in walks[:5]:
            seeds.append(cyc)

        dc = find_any_cycle(g)
        if dc is not None:
            seeds.append(dc)

        for seed in seeds:
            if time.monotonic() > deadline - 8.0:
                break
            for mode in (1, -10 ** 9):
                t = tour_from_list(g, seed)
                if t is None:
                    continue
                grow_all(t, g, rng, mode,
                         min(deadline - 6.0, time.monotonic() + 3.0))
                local_search(t, g, rng,
                             min(deadline - 0.5, time.monotonic() + 2.5))
                record(t)

        while best_t is not None and time.monotonic() < deadline - 0.3:
            t = best_t.copy()
            perturb(t, g, rng, rng.randint(2, 7))
            local_search(t, g, rng,
                         min(deadline - 0.3, time.monotonic() + 1.6))
            record(t)

    except Exception:
        pass

    if best_words:
        return best_words
    return []


# --------------------------------------------------------------- wire client

def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.stderr.write('BOTNAME missing\n')
        sys.exit(2)
    try:
        payload = name.encode('ascii')
    except Exception:
        sys.stderr.write('BOTNAME not ascii\n')
        sys.exit(2)

    sock = socket.create_connection((HOST, PORT))
    try:
        sock.sendall(payload + b'\n')
        rf = sock.makefile('rb')
        while True:
            line = rf.readline()
            if not line:
                break
            line = line.rstrip(b'\n')
            if line == b'TOURNAMENT_END':
                break
            if not line.startswith(b'ROUND '):
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            try:
                k = int(parts[2])
                n_words = int(parts[3])
            except ValueError:
                continue
            words = []
            alive = True
            for _ in range(n_words):
                wl = rf.readline()
                if not wl:
                    alive = False
                    break
                words.append(wl.rstrip(b'\n').decode('ascii'))
            if not alive:
                break

            t0 = time.monotonic()
            try:
                submission = compute(k, words, t0 + SEARCH_SECONDS)
            except Exception:
                submission = []

            buf = bytearray()
            for w in submission:
                buf += w.encode('ascii')
                buf += b'\n'
            buf += b'END\n'
            sock.sendall(bytes(buf))

            rf.readline()   # OK <score> <m>  or  INVALID <reason>
            rf.readline()   # END_ROUND <round_num>
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == '__main__':
    main()
