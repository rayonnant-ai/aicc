# Reference bot (not an entrant): iterated local search on the joint graph.
# Construct a short cycle, grow it with insertions, then perturb and repeat.
import os
import random
import socket
import sys
import time


def build(words, k):
    best = {}
    for w in words:
        key = (w[:k], w[-k:])
        if key not in best or len(w) > len(best[key]):
            best[key] = w
    out = {}
    inn = {}
    for (u, v), w in best.items():
        if u == v:
            continue
        out.setdefault(u, {})[v] = len(w)
        inn.setdefault(v, {})[u] = len(w)
    return best, out, inn


def cycle_score(cyc, out):
    return sum(out[cyc[i]][cyc[(i + 1) % len(cyc)]] for i in range(len(cyc)))


def short_cycle(start, out):
    """BFS from start back to start; returns node list or None."""
    prev = {start: None}
    q = [start]
    for u in q:
        for v in out.get(u, ()):
            if v == start:
                path = [u]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                return path[::-1]
            if v not in prev:
                prev[v] = u
                q.append(v)
    return None


def improve(cyc, out, inn, rng, deadline):
    """First-improvement local search: insert one or two unused joints between
    neighbours, or swap a joint for an unused one."""
    used = set(cyc)
    improved = True
    while improved and time.monotonic() < deadline:
        improved = False
        m = len(cyc)
        order = list(range(m))
        rng.shuffle(order)
        for i in order:
            if i >= len(cyc):
                continue
            m = len(cyc)
            u, v = cyc[i], cyc[(i + 1) % m]
            base = out[u][v]
            ou = out.get(u, {})
            iv = inn.get(v, {})
            # insert x
            best_gain, best_ins = 0, None
            for x, wux in ou.items():
                if x in used:
                    continue
                wxv = out.get(x, {}).get(v)
                if wxv is not None and wux + wxv - base > best_gain:
                    best_gain, best_ins = wux + wxv - base, (x,)
            # insert x, y
            if best_ins is None:
                for x, wux in ou.items():
                    if x in used:
                        continue
                    for y, wxy in out.get(x, {}).items():
                        if y in used or y == x:
                            continue
                        wyv = iv.get(y)
                        if wyv is not None and wux + wxy + wyv - base > best_gain:
                            best_gain, best_ins = wux + wxy + wyv - base, (x, y)
            if best_ins:
                cyc[i + 1:i + 1] = list(best_ins)
                used.update(best_ins)
                improved = True
                continue
            # swap v for an unused y between u and w
            if m >= 3:
                w = cyc[(i + 2) % m]
                cur = base + out[v][w]
                for y, wuy in ou.items():
                    if y in used:
                        continue
                    wyw = out.get(y, {}).get(w)
                    if wyw is not None and wuy + wyw > cur:
                        j = (i + 1) % m
                        used.discard(v)
                        cyc[j] = y
                        used.add(y)
                        improved = True
                        break
    return cyc


def solve(words, k, budget, seed=1):
    t0 = time.monotonic()
    deadline = t0 + budget
    rng = random.Random(seed)
    best, out, inn = build(words, k)
    # Fallback: a self-loop word (prefix == suffix) is a one-word wreath.
    loops = [w for (u, v), w in best.items() if u == v]
    best_cyc, best_val = None, 0
    nodes = list(out)
    rng.shuffle(nodes)
    starts = []
    for s in nodes[:200]:
        c = short_cycle(s, out)
        if c:
            starts.append(c)
        if time.monotonic() > t0 + budget * 0.1:
            break
    if not starts:
        if loops:
            w = max(loops, key=len)
            return [w]
        return []
    cur = list(max(starts, key=len))
    cur = improve(cur, out, inn, rng, deadline)
    best_cyc, best_val = list(cur), cycle_score(cur, out)
    # Iterated local search: cut a random segment, re-grow.
    while time.monotonic() < deadline:
        c = list(best_cyc)
        m = len(c)
        if m < 4:
            c = list(rng.choice(starts))
        else:
            seg = rng.randint(2, max(2, m // 6))
            i = rng.randrange(m)
            # remove seg nodes after i; reconnect if an edge exists, else retry
            rest = [c[(i + 1 + j) % m] for j in range(seg, m)]
            rest = rest[-1:] + rest[:-1]
            ok = all(rest[(t + 1) % len(rest)] in out.get(rest[t], {}) for t in range(len(rest)))
            if not ok:
                continue
            c = rest
        c = improve(c, out, inn, rng, deadline)
        val = cycle_score(c, out)
        if val > best_val:
            best_cyc, best_val = list(c), val
    wreath = [best[(best_cyc[i], best_cyc[(i + 1) % len(best_cyc)])]
              for i in range(len(best_cyc))]
    if loops and max(len(w) for w in loops) > best_val:
        return [max(loops, key=len)]
    return wreath


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit("BOTNAME not set")
    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('r', encoding='ascii', newline='\n')
    sock.sendall((name + '\n').encode())
    while True:
        line = f.readline()
        if not line or line == 'TOURNAMENT_END\n':
            return
        parts = line.split()
        if parts[0] != 'ROUND':
            continue
        k, n = int(parts[2]), int(parts[3])
        t0 = time.monotonic()
        words = [f.readline()[:-1] for _ in range(n)]
        wreath = solve(words, k, 17.0 - (time.monotonic() - t0))
        sock.sendall((''.join(w + '\n' for w in wreath) + 'END\n').encode())
        print(f.readline().strip(), flush=True)   # OK / INVALID
        f.readline()                               # END_ROUND


if __name__ == '__main__':
    main()
