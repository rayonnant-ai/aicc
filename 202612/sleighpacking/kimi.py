# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import os
import sys
import socket
import time
import random


class _OutOfTime(Exception):
    pass


def box_dims(boxes, i, rot):
    w, h = boxes[i]
    return (h, w) if rot else (w, h)


def measure(boxes, pl):
    length = 0
    stack_sum = 0
    for i, p in enumerate(pl):
        _, y, rot = p
        _, hh = box_dims(boxes, i, rot)
        top = y + hh
        if top > length:
            length = top
        stack_sum += top
    return length, stack_sum


def stack_packing(W, boxes):
    pl = [None] * len(boxes)
    y = 0
    for i, (w, h) in enumerate(boxes):
        if h <= w:
            rot = 0
            hh = h
        else:
            rot = 1
            hh = w
        pl[i] = (0, y, rot)
        y += hh
    return pl


def lowest_y(mask, height):
    y = 0
    window = (1 << height) - 1
    while True:
        conflict = (mask >> y) & window
        if not conflict:
            return y
        y += (conflict & -conflict).bit_length()


def range_or(tree, left, right):
    value = 0
    while left < right:
        if left & 1:
            value |= tree[left]
            left += 1
        if right & 1:
            right -= 1
            value |= tree[right]
        left >>= 1
        right >>= 1
    return value


def make_tree(columns):
    W = len(columns)
    base = 1
    while base < W:
        base <<= 1
    tree = [0] * (2 * base)
    tree[base:base + W] = columns
    for k in range(base - 1, 0, -1):
        tree[k] = tree[k << 1] | tree[(k << 1) | 1]
    return tree, base


def rebuild_tree(tree, base, columns):
    W = len(columns)
    tree[base:base + W] = columns
    for k in range(base - 1, 0, -1):
        tree[k] = tree[k << 1] | tree[(k << 1) | 1]


def bottom_support(columns, cand):
    x, y, ww, _, _ = cand
    if y == 0:
        return ww
    bit = 1 << (y - 1)
    total = 0
    for xx in range(x, x + ww):
        if columns[xx] & bit:
            total += 1
    return total


def contact_score(columns, W, cand):
    x, y, ww, hh, _ = cand
    score = bottom_support(columns, cand)
    window = (1 << hh) - 1
    if x == 0:
        score += hh
    else:
        score += ((columns[x - 1] >> y) & window).bit_count()
    if x + ww == W:
        score += hh
    else:
        score += ((columns[x + ww] >> y) & window).bit_count()
    return score


class Solver:
    def __init__(self, W, boxes, seed, start):
        self.W = W
        self.boxes = boxes
        self.n = len(boxes)
        self.ws = [b[0] for b in boxes]
        self.hs = [b[1] for b in boxes]
        self.areas = [b[0] * b[1] for b in boxes]
        self.maxs = [max(b) for b in boxes]
        self.mins = [min(b) for b in boxes]
        self.rng = random.Random(seed)
        self.start = start
        self.deadline = start + 26.8

        area_lb = (sum(self.areas) + W - 1) // W
        height_lb = max(self.mins)
        wide_lb = 0
        for i in range(self.n):
            if 2 * self.mins[i] > W:
                wide_lb += self.mins[i]
        self.lb = max(area_lb, height_lb, wide_lb)

        self.best_pl = stack_packing(W, boxes)
        self.bestL, self.bestS = measure(boxes, self.best_pl)
        self.best_order = list(range(self.n))
        self.best_method = 0
        self.elite = []
        self.orders = self.make_orders()

    def make_orders(self):
        indices = list(range(self.n))
        keys = [
            lambda i: (-self.areas[i], -self.maxs[i], -self.mins[i]),
            lambda i: (-self.maxs[i], -self.areas[i], -self.mins[i]),
            lambda i: (-self.mins[i], -self.maxs[i], -self.areas[i]),
            lambda i: (-(self.ws[i] + self.hs[i]), -self.areas[i]),
            lambda i: (-self.hs[i], -self.ws[i]),
            lambda i: (-self.ws[i], -self.hs[i]),
            lambda i: (-self.maxs[i], -self.mins[i], i),
            lambda i: (-self.areas[i], -self.mins[i], i),
            lambda i: (-(self.maxs[i] / self.mins[i]), -self.areas[i]),
            lambda i: (-self.mins[i], -self.areas[i], i),
        ]
        orders = []
        seen = set()
        for key in keys:
            order = sorted(indices, key=key)
            marker = tuple(order)
            if marker not in seen:
                seen.add(marker)
                orders.append(order)
        return orders

    def consider(self, pl, order=None, method=0):
        if pl is None:
            return False
        L, S = measure(self.boxes, pl)
        improved = L < self.bestL or (L == self.bestL and S < self.bestS)
        if improved:
            self.bestL = L
            self.bestS = S
            self.best_pl = [tuple(p) for p in pl]
            if order is not None:
                self.best_order = list(order)
                self.best_method = method
        elif L == self.bestL and S == self.bestS and order is not None:
            self.best_order = list(order)
            self.best_method = method
        return improved

    def add_elite(self, order, method, L, S):
        if order is None or L > self.bestL + 2:
            return
        for k, entry in enumerate(self.elite):
            if entry[2] == order and entry[3] == method:
                if (L, S) < (entry[0], entry[1]):
                    self.elite[k] = (L, S, list(order), method)
                    self.elite.sort(key=lambda e: (e[0], e[1]))
                return
        self.elite.append((L, S, list(order), method))
        self.elite.sort(key=lambda e: (e[0], e[1]))
        if len(self.elite) > 14:
            del self.elite[14:]

    def shelf_pack(self, order, mode):
        shelves = []
        pl = [None] * self.n
        currentL = 0
        for i in order:
            w = self.ws[i]
            h = self.hs[i]
            orientations = ((w, h, 0), (h, w, 1))
            best = None
            best_data = None
            for si, shelf in enumerate(shelves):
                sy, sh, used = shelf
                for ww, hh, rot in orientations:
                    if hh <= sh and used + ww <= self.W:
                        remaining = self.W - used - ww
                        if mode == 0:
                            key = (currentL, sh - hh, remaining, sy, used, rot)
                        else:
                            key = (currentL, remaining, sh - hh, sy, used, rot)
                        if best is None or key < best:
                            best = key
                            best_data = (used, sy, rot, si)
            for ww, hh, rot in orientations:
                newL = currentL + hh
                remaining = self.W - ww
                if mode == 0:
                    key = (newL, 0, remaining, currentL, 0, rot)
                else:
                    key = (newL, remaining, 0, currentL, 0, rot)
                if best is None or key < best:
                    best = key
                    best_data = (0, currentL, rot, -1)
            x, y, rot, si = best_data
            ww, hh = box_dims(self.boxes, i, rot)
            pl[i] = (x, y, rot)
            if si < 0:
                shelves.append([currentL, hh, ww])
                currentL += hh
            else:
                shelves[si][2] += ww
        return pl

    def column_pack(self, order, height_limit, method):
        W = self.W
        columns = [0] * W
        tree, base = make_tree(columns)
        pl = [None] * self.n
        currentL = 0
        currentS = 0

        for step, i in enumerate(order):
            if (step & 7) == 0 and time.monotonic() > self.deadline:
                raise _OutOfTime
            w = self.ws[i]
            h = self.hs[i]
            orientations = ((w, h, 0), (h, w, 1))
            best_top = None
            candidates = []

            for ww, hh, rot in orientations:
                if ww > W:
                    continue
                window = (1 << hh) - 1
                for x in range(W - ww + 1):
                    mask = range_or(tree, base + x, base + x + ww)
                    y = lowest_y(mask, hh)
                    top = y + hh
                    if height_limit is not None and top > height_limit:
                        continue
                    if best_top is None or top < best_top:
                        best_top = top
                        candidates = [(x, y, ww, hh, rot)]
                    elif top == best_top:
                        candidates.append((x, y, ww, hh, rot))

            if not candidates:
                return None

            if method == 0 or len(candidates) == 1:
                chosen = min(candidates, key=lambda c: (c[0], -c[2], c[4]))
            elif method == 1:
                chosen = min(
                    candidates,
                    key=lambda c: (-bottom_support(columns, c), c[0], -c[2], c[4])
                )
            elif method == 2:
                chosen = min(
                    candidates,
                    key=lambda c: (-contact_score(columns, W, c), c[0], -c[2], c[4])
                )
            elif method == 3:
                chosen = min(
                    candidates,
                    key=lambda c: (
                        -bottom_support(columns, c),
                        abs(2 * c[0] + c[2] - W),
                        c[0],
                        c[4],
                    )
                )
            else:
                chosen = max(
                    candidates,
                    key=lambda c: (
                        bottom_support(columns, c)
                        + self.rng.random() * max(1, c[2]),
                        -c[0],
                    )
                )

            x, y, ww, hh, rot = chosen
            pl[i] = (x, y, rot)
            bits = ((1 << hh) - 1) << y
            for xx in range(x, x + ww):
                columns[xx] |= bits
            rebuild_tree(tree, base, columns)
            top = y + hh
            if top > currentL:
                currentL = top
            currentS += top

        return pl, currentL, currentS

    def maxrects_pack(self, order, H, method):
        W = self.W
        free = [(0, 0, W, H)]
        pl = [None] * self.n

        for step, i in enumerate(order):
            if (step & 3) == 0 and time.monotonic() > self.deadline:
                raise _OutOfTime
            w = self.ws[i]
            h = self.hs[i]
            orientations = ((w, h, 0), (h, w, 1))
            best_key = None
            best_data = None

            for fx, fy, fw, fh in free:
                for ww, hh, rot in orientations:
                    if ww > fw or hh > fh:
                        continue
                    short = min(fw - ww, fh - hh)
                    long = max(fw - ww, fh - hh)
                    area_fit = fw * fh - ww * hh
                    top = fy + hh
                    if method == 0:
                        key = (short, long, top, fx, rot)
                    elif method == 1:
                        key = (area_fit, short, top, fx, rot)
                    elif method == 2:
                        key = (top, fx, short, area_fit, rot)
                    elif method == 3:
                        key = (long, short, top, area_fit, fx, rot)
                    elif method == 4:
                        key = (fh - hh, fw - ww, top, fx, rot)
                    else:
                        key = (fy, fx, area_fit, short, rot)
                    if best_key is None or key < best_key:
                        best_key = key
                        best_data = (fx, fy, ww, hh, rot)

            if best_data is None:
                return None

            nx, ny, nw, nh, rot = best_data
            pl[i] = (nx, ny, rot)
            new_free = []
            for f in free:
                fx, fy, fw, fh = f
                if nx >= fx + fw or nx + nw <= fx or ny >= fy + fh or ny + nh <= fy:
                    new_free.append(f)
                    continue
                if nx > fx:
                    new_free.append((fx, fy, nx - fx, fh))
                if nx + nw < fx + fw:
                    new_free.append((nx + nw, fy, fx + fw - nx - nw, fh))
                if ny > fy:
                    new_free.append((fx, fy, fw, ny - fy))
                if ny + nh < fy + fh:
                    new_free.append((fx, ny + nh, fw, fy + fh - ny - nh))

            free = new_free
            k = 0
            while k < len(free):
                if (k & 15) == 0 and time.monotonic() > self.deadline:
                    raise _OutOfTime
                a = free[k]
                contained = False
                j = 0
                while j < len(free):
                    if j != k:
                        b = free[j]
                        if b[0] <= a[0] and b[1] <= a[1] and b[0] + b[2] >= a[0] + a[2] and b[1] + b[3] >= a[1] + a[3]:
                            free.pop(k)
                            contained = True
                            break
                    j += 1
                if not contained:
                    k += 1

        L, S = measure(self.boxes, pl)
        return pl, L, S

    def random_order(self):
        indices = list(range(self.n))
        if self.rng.random() < 0.12:
            self.rng.shuffle(indices)
            return indices
        if self.rng.random() < 0.5:
            base = self.orders[self.rng.randrange(len(self.orders))]
            order = list(base)
            block = self.rng.randrange(2, 10)
            for a in range(0, self.n, block):
                part = order[a:a + block]
                self.rng.shuffle(part)
                order[a:a + block] = part
            for _ in range(self.rng.randrange(1, 5)):
                a = self.rng.randrange(self.n)
                b = self.rng.randrange(self.n)
                order[a], order[b] = order[b], order[a]
            return order

        kind = self.rng.randrange(5)
        if kind == 0:
            metric = self.areas
        elif kind == 1:
            metric = self.maxs
        elif kind == 2:
            metric = self.mins
        elif kind == 3:
            metric = [self.ws[i] + self.hs[i] for i in indices]
        else:
            metric = [self.areas[i] + self.maxs[i] * self.maxs[i] for i in indices]
        noise = [0.65 + 0.7 * self.rng.random() for _ in indices]
        return sorted(indices, key=lambda i: -metric[i] * noise[i])

    def mutate(self, order, strength):
        child = list(order)
        n = self.n
        for _ in range(strength):
            kind = self.rng.randrange(10)
            if kind < 5:
                a = self.rng.randrange(n)
                b = self.rng.randrange(n)
                child[a], child[b] = child[b], child[a]
            elif kind < 9:
                a = self.rng.randrange(n)
                b = self.rng.randrange(n)
                item = child.pop(a)
                child.insert(b, item)
            else:
                a = self.rng.randrange(n)
                b = self.rng.randrange(n)
                if a > b:
                    a, b = b, a
                child[a:b + 1] = reversed(child[a:b + 1])
        return child

    def crossover(self, first, second):
        n = self.n
        a = self.rng.randrange(n + 1)
        b = self.rng.randrange(n + 1)
        if a > b:
            a, b = b, a
        child = [-1] * n
        child[a:b] = first[a:b]
        used = set(first[a:b])
        genes = [g for g in second if g not in used]
        positions = list(range(b, n)) + list(range(0, a))
        for pos, gene in zip(positions, genes):
            child[pos] = gene
        return child

    def gravity(self, original):
        if time.monotonic() > self.deadline:
            return original
        W = self.W
        columns = [0] * W
        tree, base = make_tree(columns)
        pl = [None] * self.n
        order = sorted(range(self.n), key=lambda i: (original[i][1], original[i][0], i))
        for step, i in enumerate(order):
            if (step & 15) == 0 and time.monotonic() > self.deadline:
                return original
            x, _, rot = original[i]
            ww, hh = box_dims(self.boxes, i, rot)
            mask = range_or(tree, base + x, base + x + ww)
            y = lowest_y(mask, hh)
            pl[i] = (x, y, rot)
            bits = ((1 << hh) - 1) << y
            for xx in range(x, x + ww):
                columns[xx] |= bits
            rebuild_tree(tree, base, columns)
        return pl

    def relocate(self, original, passes=3):
        pl = [tuple(p) for p in original]
        W = self.W
        currentL, currentS = measure(self.boxes, pl)

        for _ in range(passes):
            changed = False
            order = sorted(
                range(self.n),
                key=lambda i: (-(pl[i][1] + box_dims(self.boxes, i, pl[i][2])[1]), i)
            )
            for count, i in enumerate(order):
                if time.monotonic() > self.deadline:
                    return pl
                columns = [0] * W
                otherL = 0
                for j in range(self.n):
                    if j == i:
                        continue
                    x, y, rot = pl[j]
                    ww, hh = box_dims(self.boxes, j, rot)
                    bits = ((1 << hh) - 1) << y
                    for xx in range(x, x + ww):
                        columns[xx] |= bits
                    if y + hh > otherL:
                        otherL = y + hh

                tree, base = make_tree(columns)
                old_x, old_y, old_rot = pl[i]
                old_top = old_y + box_dims(self.boxes, i, old_rot)[1]
                w = self.ws[i]
                h = self.hs[i]
                best_primary = None
                candidates = []

                for ww, hh, rot in ((w, h, 0), (h, w, 1)):
                    for x in range(W - ww + 1):
                        mask = range_or(tree, base + x, base + x + ww)
                        y = lowest_y(mask, hh)
                        top = y + hh
                        primary = (max(otherL, top), top)
                        if primary[0] > currentL:
                            continue
                        if best_primary is None or primary < best_primary:
                            best_primary = primary
                            candidates = [(x, y, ww, hh, rot)]
                        elif primary == best_primary:
                            candidates.append((x, y, ww, hh, rot))

                if not candidates:
                    continue
                chosen = max(
                    candidates,
                    key=lambda c: (contact_score(columns, W, c), -c[0], c[2])
                )
                x, y, ww, hh, rot = chosen
                newL = max(otherL, y + hh)
                newS = currentS - old_top + y + hh
                if (newL, newS) < (currentL, currentS):
                    pl[i] = (x, y, rot)
                    currentL = newL
                    currentS = newS
                    changed = True
            if not changed:
                break
        return pl

    def run(self):
        try:
            initial_end = self.start + 6.0
            for oi, order in enumerate(self.orders[:6]):
                if time.monotonic() > initial_end:
                    break
                pl = self.shelf_pack(order, oi & 1)
                L, S = measure(self.boxes, pl)
                self.consider(pl, order, oi % 3)
                self.add_elite(order, oi % 3, L, S)

            for oi, order in enumerate(self.orders):
                if time.monotonic() > initial_end:
                    break
                methods = (0, 1, 2) if oi < 5 else (oi % 3,)
                for method in methods:
                    if time.monotonic() > initial_end:
                        break
                    result = self.column_pack(order, None, method)
                    if result is not None:
                        pl, L, S = result
                        self.consider(pl, order, method)
                        self.add_elite(order, method, L, S)

            compacted = self.gravity(self.best_pl)
            self.consider(compacted)

            mr_end = self.start + 12.5
            configs = [
                (0, 0), (1, 0), (0, 1), (1, 2),
                (2, 0), (3, 1), (0, 3), (2, 2),
                (4, 2), (0, 4),
            ]
            for order_index, method in configs:
                if time.monotonic() > mr_end or self.bestL <= self.lb:
                    break
                order = self.orders[order_index % len(self.orders)]
                low = self.lb
                while low <= self.bestL - 1 and time.monotonic() < mr_end:
                    high = self.bestL - 1
                    mid = (low + high) // 2
                    result = self.maxrects_pack(order, mid, method)
                    if result is None:
                        low = mid + 1
                    else:
                        pl, L, S = result
                        self.consider(pl, order, method)
                        self.add_elite(order, method, L, S)

            search_end = self.start + 23.5
            iteration = 0
            stale = 0
            while time.monotonic() < search_end:
                iteration += 1

                if iteration % 13 == 0:
                    if self.rng.random() < 0.55:
                        order = self.mutate(self.best_order, 2 + self.rng.randrange(6))
                    else:
                        order = self.random_order()
                    if self.bestL == self.lb or iteration % 26 == 0:
                        target = self.bestL
                    else:
                        target = self.bestL - 1
                    result = self.maxrects_pack(order, target, self.rng.randrange(6))
                    if result is not None:
                        pl, L, S = result
                        if self.consider(pl, order, self.best_method):
                            stale = 0
                        else:
                            stale += 1
                        self.add_elite(order, self.best_method, L, S)
                    else:
                        stale += 1
                    continue

                parent_method = self.best_method
                if iteration % 19 == 0 or not self.elite:
                    order = self.random_order()
                elif iteration % 17 == 0:
                    order = sorted(
                        range(self.n),
                        key=lambda i: (self.best_pl[i][1], self.best_pl[i][0], i)
                    )
                    order = self.mutate(order, 1 + self.rng.randrange(3))
                else:
                    parent = self.elite[self.rng.randrange(min(7, len(self.elite)))]
                    parent_order = parent[2]
                    parent_method = parent[3]
                    if len(self.elite) > 1 and self.rng.random() < 0.2:
                        other = self.elite[self.rng.randrange(min(7, len(self.elite)))]
                        order = self.crossover(parent_order, other[2])
                        order = self.mutate(order, 1 + self.rng.randrange(3))
                    else:
                        strength = 1 + self.rng.randrange(2 + min(9, 2 + stale // 25))
                        order = self.mutate(parent_order, strength)

                if self.rng.random() < 0.45:
                    method = parent_method
                else:
                    method = self.rng.randrange(5)

                if iteration % 5 == 0:
                    target = None
                elif self.bestL == self.lb or iteration % 4 == 0:
                    target = self.bestL
                else:
                    target = self.bestL - 1

                result = self.column_pack(order, target, method)
                if result is not None:
                    pl, L, S = result
                    if self.consider(pl, order, method):
                        stale = 0
                    else:
                        stale += 1
                    self.add_elite(order, method, L, S)
                else:
                    stale += 1

        except _OutOfTime:
            pass

        if time.monotonic() < self.deadline:
            compacted = self.gravity(self.best_pl)
            self.consider(compacted)
        if time.monotonic() < self.deadline:
            relocated = self.relocate(self.best_pl, 3)
            self.consider(relocated)
        if time.monotonic() < self.deadline:
            compacted = self.gravity(self.best_pl)
            self.consider(compacted)
        return self.best_pl


def valid_packing(W, boxes, pl):
    if pl is None or len(pl) != len(boxes):
        return False
    rects = []
    for i, p in enumerate(pl):
        if p is None or len(p) != 3:
            return False
        x, y, rot = p
        if rot not in (0, 1) or x < 0 or y < 0:
            return False
        ww, hh = box_dims(boxes, i, rot)
        if x + ww > W:
            return False
        rects.append((x, y, x + ww, y + hh))
    for i in range(len(rects)):
        a = rects[i]
        for j in range(i):
            b = rects[j]
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                return False
    return True


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 1

    sock = socket.create_connection(("localhost", 7474))
    stream = sock.makefile("rb")

    def read_line():
        raw = stream.readline()
        if not raw:
            raise EOFError
        return raw.decode("ascii")[:-1]

    try:
        sock.sendall(name.encode("ascii") + b"\n")
        while True:
            line = read_line()
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "TOURNAMENT_END":
                break
            if parts[0] != "ROUND":
                continue

            round_num = int(parts[1])
            W = int(parts[2])
            N = int(parts[3])
            boxes = [None] * N
            for _ in range(N):
                box_line = read_line().split()
                idx = int(box_line[1])
                boxes[idx] = (int(box_line[2]), int(box_line[3]))

            start = time.monotonic()
            fallback = stack_packing(W, boxes)
            try:
                seed = (round_num * 1000003) ^ (W * 10007) ^ (N * 101)
                for i, (w, h) in enumerate(boxes):
                    seed = (seed * 1664525 + w * 101 + h * 1009 + i) & 0xFFFFFFFF
                pl = Solver(W, boxes, seed, start).run()
            except Exception:
                pl = fallback

            if not valid_packing(W, boxes, pl):
                pl = fallback

            output = []
            for i, (x, y, rot) in enumerate(pl):
                output.append("PLACE %d %d %d %d\n" % (i, x, y, rot))
            output.append("END\n")
            sock.sendall("".join(output).encode("ascii"))

            read_line()
            read_line()
    except (EOFError, BrokenPipeError, ConnectionError, OSError):
        return 0
    finally:
        try:
            stream.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
