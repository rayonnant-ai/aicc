# bot author: MiMo V2.6 Pro (xiaomi/mimo-v2.6-pro via OpenRouter)
#!/usr/bin/env python3
# bot author: GPT-5 (OpenAI)
#
# SleighPacking tournament client.
#
# Strategy: strip packing into a bed of width W with free height.
# The core placer is a skyline ("column height") bottom-left / best-fit
# greedy that always puts a box at the lowest feasible y for the chosen
# x, trying both rotations.  Placements are searched with
#
#   * several ordering families (area, max side, min side, perimeter,
#     jittered variants, random shuffles, and perturbations of the best
#     order found so far - iterated local search),
#   * several placement keys (min resulting top, min bottom, ...),
//   * optional adaptive box selection (choose the next box among the K
#     most promising remaining ones),
#   * height-capped search (try to beat the current best length by one),
#   * a shelf (FFDH) baseline followed by an exact gravity compaction.
#
# The best solution found is always kept, verified, and submitted well
# inside the 30 s per-round budget.

import os
import random
import socket
import sys
import time

HOST = "localhost"
PORT = 7474

BIG = 10 ** 9
SEARCH_SECONDS = 21.0


# ---------------------------------------------------------------------------
# wire protocol
# ---------------------------------------------------------------------------

class LineReader:
    """Blocking, buffered reader of LF terminated ASCII lines."""

    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def readline(self):
        while True:
            i = self.buf.find(b"\n")
            if i >= 0:
                line = self.buf[:i]
                self.buf = self.buf[i + 1:]
                return line.decode("ascii")
            chunk = self.sock.recv(65536)
            if not chunk:
                return None
            self.buf += chunk


# ---------------------------------------------------------------------------
# packing primitives
# ---------------------------------------------------------------------------

def evaluate(dims, pl):
    """Return (L, S) of a placement list."""
    L = 0
    S = 0
    for i in range(len(pl)):
        x, y, rot = pl[i]
        w, h = dims[i]
        if rot:
            w, h = h, w
        t = y + h
        S += t
        if t > L:
            L = t
    return L, S


def best_placement(cols, W, opt, keymode, cap, rng, rand_ties):
    """Best position for one box on the skyline `cols`.

    Returns (key, x, y, rot) or None if nothing fits below `cap`.
    Candidate x positions are exactly the skyline run starts, which is
    sufficient: sliding a box left inside a constant-height run never
    raises its bottom.
    """
    runs = [0]
    prev = cols[0]
    for x in range(1, W):
        v = cols[x]
        if v != prev:
            runs.append(x)
            prev = v

    best = None
    bestkey = None
    cnt = 0
    for rot in (0, 1):
        w, h = opt[rot]
        if w > W:
            continue
        lim = W - w
        for x in runs:
            if x > lim:
                break
            if w == 1:
                y = cols[x]
            else:
                y = max(cols[x:x + w])
            top = y + h
            if top > cap:
                continue
            if keymode == 2:
                key = (y, x)
            elif keymode == 1:
                key = (top, x)
            else:
                key = (top, y, x)
            if bestkey is None or key < bestkey:
                bestkey = key
                best = (x, y, rot)
                cnt = 1
            elif rand_ties and key == bestkey:
                cnt += 1
                if rng.random() * cnt < 1.0:
                    best = (x, y, rot)
    if best is None:
        return None
    return (bestkey, best[0], best[1], best[2])


def greedy_pack(W, opts, order, keymode, cap, rng, rand_ties, adaptive_k=0):
    """Skyline greedy packer.  Returns list of (x, y, rot) or None."""
    n = len(opts)
    cols = [0] * W
    res = [None] * n

    if adaptive_k <= 0:
        for idx in order:
            bp = best_placement(cols, W, opts[idx], keymode, cap, rng, rand_ties)
            if bp is None:
                return None
            x, y, rot = bp[1], bp[2], bp[3]
            w, h = opts[idx][rot]
            t = y + h
            for k in range(x, x + w):
                cols[k] = t
            res[idx] = (x, y, rot)
        return res

    # adaptive: at every step look at the K first remaining boxes and take
    # the one achieving the best placement key (ties -> bigger box first).
    remaining = list(order)
    while remaining:
        K = adaptive_k if adaptive_k < len(remaining) else len(remaining)
        bestj = -1
        bestbp = None
        bestkey = None
        for j in range(K):
            idx = remaining[j]
            bp = best_placement(cols, W, opts[idx], keymode, cap, rng, rand_ties)
            if bp is None:
                continue
            ck = (bp[0], j)
            if bestkey is None or ck < bestkey:
                bestkey = ck
                bestbp = bp
                bestj = j
        if bestj < 0:
            return None
        idx = remaining.pop(bestj)
        x, y, rot = bestbp[1], bestbp[2], bestbp[3]
        w, h = opts[idx][rot]
        t = y + h
        for k in range(x, x + w):
            cols[k] = t
        res[idx] = (x, y, rot)
    return res


def ffdh(W, dims, order, mode):
    """Shelf (first fit decreasing height style) baseline.

    mode 0 -> every box lies flat (height = min side)
    mode 1 -> every box stands up (height = max side)
    """
    n = len(dims)
    pl = [None] * n
    shelf_y = []
    shelf_h = []
    shelf_rem = []
    for i in order:
        w0, h0 = dims[i]
        if mode == 0:
            if h0 < w0:
                w, h, rot = w0, h0, 0
            else:
                w, h, rot = h0, w0, 1
        else:
            if h0 > w0:
                w, h, rot = w0, h0, 0
            else:
                w, h, rot = h0, w0, 1
        placed = False
        for s in range(len(shelf_y)):
            if shelf_rem[s] >= w and shelf_h[s] >= h:
                pl[i] = (W - shelf_rem[s], shelf_y[s], rot)
                shelf_rem[s] -= w
                placed = True
                break
        if not placed:
            y = 0
            if shelf_y:
                y = shelf_y[-1] + shelf_h[-1]
            shelf_y.append(y)
            shelf_h.append(h)
            shelf_rem.append(W - w)
            pl[i] = (0, y, rot)
    return pl


def compact(W, dims, pl):
    """Exact gravity compaction: settle every box down, then slide it left.

    Both sub-passes are exact for the current configuration, so a couple of
    alternating passes converges to a locally minimal arrangement.  Never
    increases L or S.
    """
    n = len(pl)
    xs = [0] * n
    ys = [0] * n
    ws = [0] * n
    hs = [0] * n
    for i in range(n):
        x, y, rot = pl[i]
        w, h = dims[i]
        if rot:
            w, h = h, w
        xs[i] = x
        ys[i] = y
        ws[i] = w
        hs[i] = h

    for _ in range(8):
        changed = False

        # drop pass (boxes processed bottom-up)
        coltop = [0] * W
        for i in sorted(range(n), key=ys.__getitem__):
            x0 = xs[i]
            x1 = x0 + ws[i]
            ym = 0
            for k in range(x0, x1):
                v = coltop[k]
                if v > ym:
                    ym = v
            if ym != ys[i]:
                ys[i] = ym
                changed = True
            t = ym + hs[i]
            for k in range(x0, x1):
                if coltop[k] < t:
                    coltop[k] = t

        # left shift pass (boxes processed left-to-right)
        maxtop = 0
        for i in range(n):
            t = ys[i] + hs[i]
            if t > maxtop:
                maxtop = t
        rowr = [0] * (maxtop + 1)
        for i in sorted(range(n), key=xs.__getitem__):
            y0 = ys[i]
            y1 = y0 + hs[i]
            xm = 0
            for k in range(y0, y1):
                v = rowr[k]
                if v > xm:
                    xm = v
            if xm != xs[i]:
                xs[i] = xm
                changed = True
            r = xm + ws[i]
            for k in range(y0, y1):
                if rowr[k] < r:
                    rowr[k] = r

        if not changed:
            break

    return [(xs[i], ys[i], pl[i][2]) for i in range(n)]


def verify(W, dims, pl):
    """Independent validity check of a placement list."""
    if pl is None or len(pl) != len(dims):
        return False
    cols = [[] for _ in range(W)]
    for i in range(len(dims)):
        p = pl[i]
        if p is None:
            return False
        x, y, rot = p
        w, h = dims[i]
        if rot:
            w, h = h, w
        if x < 0 or y < 0 or x + w > W:
            return False
        y1 = y + h
        for k in range(x, x + w):
            for (a, b) in cols[k]:
                if y < b and a < y1:
                    return False
            cols[k].append((y, y1))
    return True


def jittered_order(rng, keys, n, amt=0.4):
    idx = list(range(n))
    idx.sort(key=lambda i: -keys[i] * (1.0 - amt + 2.0 * amt * rng.random()))
    return idx


# ---------------------------------------------------------------------------
# per round solver
# ---------------------------------------------------------------------------

def solve(W, dims, rng, deadline):
    n = len(dims)
    opts = [((w, h), (h, w)) for (w, h) in dims]

    ar = [0] * n
    amin = [0] * n
    amax = [0] * n
    per = [0] * n
    area = 0
    for i in range(n):
        w, h = dims[i]
        ar[i] = w * h
        area += ar[i]
        if w < h:
            amin[i] = w
            amax[i] = h
        else:
            amin[i] = h
            amax[i] = w
        per[i] = w + h

    lb = (area + W - 1) // W
    if max(amin) > lb:
        lb = max(amin)

    best_ls = None
    best_pl = None
    best_order = None

    def consider(pl, order):
        nonlocal best_ls, best_pl, best_order
        L, S = evaluate(dims, pl)
        if best_ls is None or L < best_ls[0] or (L == best_ls[0] and S < best_ls[1]):
            best_ls = (L, S)
            best_pl = pl
            best_order = list(order)
            return True
        return False

    idx = list(range(n))

    # ---- seed phase -------------------------------------------------
    seed_orders = [
        sorted(idx, key=lambda i: -ar[i]),
        sorted(idx, key=lambda i: -amax[i]),
        sorted(idx, key=lambda i: -amin[i]),
        sorted(idx, key=lambda i: -per[i]),
        sorted(idx, key=lambda i: (-amax[i], -ar[i])),
        sorted(idx, key=lambda i: (-amin[i], -ar[i])),
        sorted(idx, key=lambda i: (ar[i], i)),
    ]

    for o in seed_orders:
        for km in (0, 1, 2):
            pl = greedy_pack(W, opts, o, km, BIG, rng, False, 0)
            if pl is not None:
                consider(pl, o)
            if time.time() > deadline:
                break
        if time.time() > deadline:
            break
        for mode in (0, 1):
            pl = ffdh(W, dims, o, mode)
            if pl is not None:
                consider(compact(W, dims, pl), o)
            if time.time() > deadline:
                break
        if time.time() > deadline:
            break

    if time.time() <= deadline:
        for km in (0, 2):
            for ak in (3, 6):
                pl = greedy_pack(W, opts, seed_orders[0], km, BIG, rng, False, ak)
                if pl is not None:
                    consider(pl, seed_orders[0])
                if time.time() > deadline:
                    break
            if time.time() > deadline:
                break

    if best_ls is None:
        pl = greedy_pack(W, opts, seed_orders[0], 0, BIG, rng, False, 0)
        if pl is not None:
            consider(pl, seed_orders[0])

    # If the theoretical lower bound is already reached only S can improve;
    # spend a bounded amount of extra time on that (and finish quickly).
    if best_ls is not None and best_ls[0] <= lb:
        d = time.time() + 6.0
        if d < deadline:
            deadline = d

    # ---- randomized search -----------------------------------------
    while time.time() < deadline:
        r = rng.random()
        if r < 0.30 and best_order is not None:
            o = list(best_order)
            k = 1 + rng.randrange(3) if rng.random() < 0.7 else 5 + rng.randrange(10)
            for _ in range(k):
                a = rng.randrange(n)
                b = rng.randrange(n)
                o[a], o[b] = o[b], o[a]
        elif r < 0.50:
            o = jittered_order(rng, ar, n)
        elif r < 0.62:
            o = jittered_order(rng, amax, n)
        elif r < 0.72:
            o = jittered_order(rng, amin, n)
        elif r < 0.80:
            o = jittered_order(rng, per, n)
        elif r < 0.86:
            o = sorted(idx, key=lambda i: (-amax[i], -ar[i]))
        elif r < 0.92:
            o = sorted(idx, key=lambda i: (-amin[i], -ar[i]))
        else:
            o = list(idx)
            rng.shuffle(o)

        # shelf baseline from time to time
        if rng.random() < 0.07:
            pl = ffdh(W, dims, o, rng.randrange(2))
            if pl is not None:
                consider(compact(W, dims, pl), o)
            continue

        q = rng.random()
        if q < 0.36:
            km = 0
        elif q < 0.52:
            km = 1
        elif q < 0.68:
            km = 2
        else:
            km = 0
        rt = q >= 0.68

        ak = 0
        if rng.random() < 0.20:
            ak = rng.choice((2, 3, 5, 8))

        Lb = best_ls[0]
        c = rng.random()
        if Lb > lb and c < 0.55:
            cap = Lb - 1
        elif Lb <= lb and c < 0.70:
            cap = Lb
        else:
            cap = BIG

        pl = greedy_pack(W, opts, o, km, cap, rng, rt, ak)
        if pl is None:
            continue
        L, S = evaluate(dims, pl)
        if L > best_ls[0] + 1:
            continue
        consider(compact(W, dims, pl), o)

    # ---- finalise --------------------------------------------------
    if best_pl is None:
        best_pl = greedy_pack(W, opts, seed_orders[0], 0, BIG, rng, False, 0)

    cand = compact(W, dims, best_pl)
    if verify(W, dims, cand):
        return cand
    if verify(W, dims, best_pl):
        return best_pl

    # last-resort trivially valid stacking (never expected to be used)
    out = []
    y = 0
    for i in range(n):
        w, h = dims[i]
        rot = 0
        if w > W:
            w, h = h, w
            rot = 1
        out.append((0, y, rot))
        y += h
    return out


# ---------------------------------------------------------------------------
# main loop
# ---------------------------------------------------------------------------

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
        reader = LineReader(sock)
        rng = random.Random(
            (int(time.time() * 1000) & 0xFFFFFFFF) ^ (os.getpid() << 8) ^ 0x9E3779B9
        )

        while True:
            line = reader.readline()
            if line is None:
                return
            if line == "TOURNAMENT_END":
                return
            if not line.startswith("ROUND "):
                continue

            parts = line.split()
            W = int(parts[2])
            N = int(parts[3])

            dims = []
            for _ in range(N):
                b = reader.readline()
                if b is None:
                    return
                p = b.split()
                dims.append((int(p[2]), int(p[3])))

            t0 = time.time()
            pl = solve(W, dims, rng, t0 + SEARCH_SECONDS)

            out = []
            for i in range(N):
                x, y, rot = pl[i]
                out.append("PLACE %d %d %d %d" % (i, x, y, rot))
            out.append("END")
            sock.sendall(("\n".join(out) + "\n").encode("ascii"))

            reader.readline()   # OK <L> <S>  or  INVALID <reason>
            reader.readline()   # END_ROUND <round_num>
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
