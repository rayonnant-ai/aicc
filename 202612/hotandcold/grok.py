# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Claude (Opus 4.6)
import os
import sys
import socket


class LineConn:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def read_line(self):
        try:
            while b"\n" not in self.buf:
                chunk = self.sock.recv(8192)
                if not chunk:
                    return None
                self.buf += chunk
            raw, self.buf = self.buf.split(b"\n", 1)
            return raw.decode("ascii")
        except (OSError, UnicodeDecodeError):
            return None

    def send_line(self, text):
        try:
            self.sock.sendall(text.encode("ascii") + b"\n")
            return True
        except OSError:
            return False


def parse_response(line):
    if not line:
        return ("EOF", None)
    parts = line.split()
    if not parts:
        return ("BAD", None)
    kind = parts[0]
    if kind == "DIST" and len(parts) >= 2:
        try:
            return ("DIST", int(parts[1]))
        except ValueError:
            return ("BAD", None)
    if kind == "FOUND" and len(parts) >= 2:
        try:
            return ("FOUND", int(parts[1]))
        except ValueError:
            return ("BAD", None)
    if kind == "INVALID":
        return ("INVALID", None)
    return ("BAD", None)


class Solver:
    """Find K gifts using Manhattan nearest-distance probes.

    A probe at a corner yields distance d, so at least one gift lies on the
    segment x+y = d (in corner-local coordinates). That segment is searched by
    an interference-immune binary predicate, with a fast path that jumps to the
    implied cell when the numeric bound is likely exact.
    """

    def __init__(self, W, H, K, probe_fn):
        self.W = W
        self.H = H
        self.K = K
        self.remaining = K
        self.probe_fn = probe_fn
        self.empty = bytearray(W * H)
        self._ones = b"\x01" * W
        self.fresh = {}
        self.sent = set()
        self.pref = 0
        self.invalid = False
        self.probe_count = 0

    def mark_empty_cell(self, x, y):
        self.empty[y * self.W + x] = 1

    def is_empty(self, x, y):
        return self.empty[y * self.W + x] != 0

    def mark_ball(self, x, y, rad):
        # Cells at Manhattan distance < rad contain no gift.
        if rad <= 1:
            return
        W = self.W
        H = self.H
        empty = self.empty
        ones = self._ones
        r = rad - 1
        y0 = y - r
        if y0 < 0:
            y0 = 0
        y1 = y + r
        if y1 >= H:
            y1 = H - 1
        for yy in range(y0, y1 + 1):
            rem = r - abs(yy - y)
            x0 = x - rem
            if x0 < 0:
                x0 = 0
            x1 = x + rem
            if x1 >= W:
                x1 = W - 1
            if x0 > x1:
                continue
            base = yy * W
            n = x1 - x0 + 1
            empty[base + x0:base + x1 + 1] = ones[:n]

    def note_found(self, fx, fy, left):
        self.remaining = left
        kept = {}
        for (px, py), dist in self.fresh.items():
            if abs(px - fx) + abs(py - fy) > dist:
                kept[(px, py)] = dist
        self.fresh = kept
        self.mark_empty_cell(fx, fy)

    def do_probe(self, x, y):
        if self.invalid:
            return ("INVALID", None)
        if not (0 <= x < self.W and 0 <= y < self.H):
            self.invalid = True
            return ("INVALID", None)
        key = (x, y)
        cached = self.fresh.get(key)
        if cached is not None:
            return ("DIST", cached)
        self.probe_count += 1
        self.sent.add(key)
        kind, val = self.probe_fn(x, y)
        if kind == "DIST":
            self.fresh[key] = val
            self.mark_empty_cell(x, y)
            if val > 1:
                self.mark_ball(x, y, val)
            return kind, val
        if kind == "FOUND":
            self.note_found(x, y, val)
            return kind, val
        self.invalid = True
        return ("INVALID", None)

    def to_global(self, lx, ly, flip_x, flip_y):
        gx = (self.W - 1 - lx) if flip_x else lx
        gy = (self.H - 1 - ly) if flip_y else ly
        return gx, gy

    def probe_local(self, lx, ly, flip_x, flip_y):
        if not (0 <= lx < self.W and 0 <= ly < self.H):
            self.invalid = True
            return ("INVALID", None)
        gx, gy = self.to_global(lx, ly, flip_x, flip_y)
        return self.do_probe(gx, gy)

    def is_empty_local(self, lx, ly, flip_x, flip_y):
        if not (0 <= lx < self.W and 0 <= ly < self.H):
            return True
        gx, gy = self.to_global(lx, ly, flip_x, flip_y)
        return self.empty[gy * self.W + gx] != 0

    def corner_list(self):
        W = self.W
        H = self.H
        return (
            (0, 0, False, False),
            (W - 1, 0, True, False),
            (0, H - 1, False, True),
            (W - 1, H - 1, True, True),
        )

    def best_fresh_corner(self):
        best = None
        for x, y, fx, fy in self.corner_list():
            dist = self.fresh.get((x, y))
            if dist is None or dist < 1:
                continue
            if best is None or dist < best[0]:
                best = (dist, fx, fy, x, y)
        return best

    def iter_diamond(self, x, y, r):
        for dx in range(-r, r + 1):
            dy = r - abs(dx)
            yield x + dx, y + dy
            if dy:
                yield x + dx, y - dy

    def collect_diamond(self, x, y, r):
        before = self.remaining
        if r < 1 or r > 3:
            return False
        for cx, cy in self.iter_diamond(x, y, r):
            if self.remaining < before or self.invalid:
                return self.remaining < before
            if not (0 <= cx < self.W and 0 <= cy < self.H):
                continue
            if self.empty[cy * self.W + cx]:
                continue
            self.do_probe(cx, cy)
            if self.remaining < before or self.invalid:
                return self.remaining < before
        return self.remaining < before

    def scan_segment(self, d, lo, hi, flip_x, flip_y, before):
        for s in range(hi, lo - 1, -1):
            if self.remaining < before or self.invalid:
                return
            ly = d - s
            if ly < 0 or ly >= self.H or s < 0 or s >= self.W:
                continue
            if self.is_empty_local(s, ly, flip_x, flip_y):
                continue
            kind, r = self.probe_local(s, ly, flip_x, flip_y)
            if self.remaining < before or self.invalid:
                return
            if kind == "DIST" and 1 <= r <= 2:
                gx, gy = self.to_global(s, ly, flip_x, flip_y)
                if self.collect_diamond(gx, gy, r):
                    return

    def maybe_hit(self, d, s, flip_x, flip_y, before):
        """Probe the segment cell implied by offset s. Return updated upper bound."""
        if s < 0 or s >= self.W:
            return s
        b = d - s
        if b < 0 or b >= self.H:
            return s
        if self.is_empty_local(s, b, flip_x, flip_y):
            return s - 1
        kind, r = self.probe_local(s, b, flip_x, flip_y)
        if self.remaining < before or self.invalid:
            return s
        if kind != "DIST":
            return s
        if 1 <= r <= 2:
            gx, gy = self.to_global(s, b, flip_x, flip_y)
            if self.collect_diamond(gx, gy, r):
                return s
        # Immune: rightmost offset <= s - ceil(r/2) after a miss on that cell.
        tighter = s - (r + 1) // 2
        if tighter < s:
            return tighter
        return s - 1

    def accelerate(self, d, lo, hi, flip_x, flip_y, before):
        # Far probe along local +x. Triangle inequality makes the predicate
        # and the numeric upper bound valid even with other gifts present.
        t = hi if hi <= d else d
        if t < 1 or t >= self.W:
            return lo, hi
        kind, r = self.probe_local(t, 0, flip_x, flip_y)
        if self.remaining < before or self.invalid:
            return lo, hi
        if kind != "DIST":
            return lo, hi
        if 1 <= r <= 2:
            gx, gy = self.to_global(t, 0, flip_x, flip_y)
            if self.collect_diamond(gx, gy, r):
                return lo, hi
        if r < d - t:
            return lo, lo - 1
        if r == d - t:
            self.probe_local(t, d - t, flip_x, flip_y)
            return lo, hi
        up = (t + d - r) // 2
        new_hi = t - 1
        if up < new_hi:
            new_hi = up
        if new_hi > hi:
            new_hi = hi
        if new_hi < lo:
            return lo, new_hi
        # Jump to the implied cell when the interference ball is small.
        if d - new_hi <= 20:
            new_hi = self.maybe_hit(d, new_hi, flip_x, flip_y, before)
            if self.remaining < before or self.invalid:
                return lo, new_hi
        hi = new_hi
        if hi - lo <= 10 or self.remaining < before:
            return lo, hi
        # Mirror probe along +y: raises the lower bound on the rightmost gift
        # and can directly reveal the topmost gift on the segment.
        ty = d if d < self.H else self.H - 1
        if ty < 1:
            return lo, hi
        kind, r = self.probe_local(0, ty, flip_x, flip_y)
        if self.remaining < before or self.invalid:
            return lo, hi
        if kind != "DIST":
            return lo, hi
        if 1 <= r <= 2:
            gx, gy = self.to_global(0, ty, flip_x, flip_y)
            if self.collect_diamond(gx, gy, r):
                return lo, hi
        if r < d - ty:
            return lo, hi
        if r == d - ty:
            self.probe_local(d - ty, ty, flip_x, flip_y)
            return lo, hi
        y_up = (ty + d - r) // 2
        new_lo = d - y_up
        if new_lo > lo:
            lo = new_lo
        if lo > hi:
            return lo, hi
        # Leftmost gift sits at (new_lo, d-new_lo) when the y-bound is exact
        # and new_lo was produced by this probe (new_lo == d - y_up).
        if new_lo == d - y_up and d - new_lo <= 20 and lo <= new_lo <= hi:
            hit = self.maybe_hit(d, new_lo, flip_x, flip_y, before)
            if self.remaining < before or self.invalid:
                return lo, hi
            # A miss does not raise min-x for sure (the bound may be loose),
            # but the cell is now empty and will be trimmed.
            if hit < new_lo and lo == new_lo:
                lo = new_lo + 1
        return lo, hi

    def binary_search_find(self, d, flip_x, flip_y, lo, hi):
        before = self.remaining
        W = self.W
        H = self.H
        for _ in range(48):
            if self.invalid or self.remaining < before:
                return
            while lo <= hi and (d - lo < 0 or d - lo >= H or self.is_empty_local(lo, d - lo, flip_x, flip_y)):
                lo += 1
            while lo <= hi and (d - hi < 0 or d - hi >= H or hi >= W or self.is_empty_local(hi, d - hi, flip_x, flip_y)):
                hi -= 1
            if lo > hi:
                return
            if lo == hi:
                self.probe_local(lo, d - lo, flip_x, flip_y)
                return
            if hi - lo <= 2:
                self.scan_segment(d, lo, hi, flip_x, flip_y, before)
                return
            test = (lo + hi + 1) // 2
            if test <= lo:
                test = lo + 1
            if test > hi:
                test = hi
            if test <= 0 or test >= W:
                return
            kind, r = self.probe_local(test, 0, flip_x, flip_y)
            if self.invalid or self.remaining < before:
                return
            if kind != "DIST":
                return
            if 1 <= r <= 2:
                gx, gy = self.to_global(test, 0, flip_x, flip_y)
                if self.collect_diamond(gx, gy, r):
                    return
            if r < d - test:
                return
            if r == d - test:
                lo = test
                if lo == hi:
                    self.probe_local(lo, d - lo, flip_x, flip_y)
                    return
                continue
            up = (test + d - r) // 2
            new_hi = test - 1
            if up < new_hi:
                new_hi = up
            if new_hi > hi:
                new_hi = hi
            if new_hi < lo:
                return
            if d - new_hi <= 18 and new_hi != test:
                new_hi = self.maybe_hit(d, new_hi, flip_x, flip_y, before)
                if self.invalid or self.remaining < before:
                    return
                if new_hi < lo:
                    return
            hi = new_hi
        if lo <= hi < W and 0 <= d - lo < H:
            self.probe_local(lo, d - lo, flip_x, flip_y)

    def localize(self, d, flip_x, flip_y):
        if d <= 0 or self.invalid or self.remaining <= 0:
            return
        lo = d - (self.H - 1)
        if lo < 0:
            lo = 0
        hi = d if d < self.W else self.W - 1
        if lo > hi:
            return
        before = self.remaining
        if hi - lo <= 2:
            self.scan_segment(d, lo, hi, flip_x, flip_y, before)
            return
        lo, hi = self.accelerate(d, lo, hi, flip_x, flip_y, before)
        if self.remaining < before or self.invalid or lo > hi:
            return
        self.binary_search_find(d, flip_x, flip_y, lo, hi)

    def acquire_and_localize(self):
        before = self.remaining
        if self.K <= 2:
            max_shop, stop_d = 2, 28
        elif self.K <= 5:
            max_shop, stop_d = 3, 20
        else:
            max_shop, stop_d = 4, 14
        corners = self.corner_list()
        order = [self.pref, self.pref ^ 3]
        for i in range(4):
            if i not in order:
                order.append(i)
        best = None
        tries = 0
        for i in order:
            if self.invalid or self.remaining < before:
                return
            if tries >= max_shop and best is not None:
                break
            x, y, fx, fy = corners[i]
            cached = self.fresh.get((x, y))
            if cached is not None:
                d = cached
                tries += 1
            else:
                kind, val = self.do_probe(x, y)
                tries += 1
                if self.invalid:
                    return
                if kind == "FOUND":
                    return
                if kind != "DIST":
                    self.invalid = True
                    return
                d = val
            if best is None or d < best[0]:
                best = (d, fx, fy, i)
            if d <= stop_d:
                break
        if best is None:
            self.invalid = True
            return
        d, fx, fy, i = best
        self.pref = i
        if d <= 2:
            x, y, fx, fy = corners[i]
            self.collect_diamond(x, y, d)
            if self.remaining < before or self.invalid:
                return
        self.localize(d, fx, fy)

    def find_one(self):
        if self.remaining <= 0 or self.invalid:
            return
        before = self.remaining
        fresh = self.best_fresh_corner()
        if fresh is not None and fresh[0] <= 32:
            d, fx, fy, cx, cy = fresh
            if d <= 2:
                self.collect_diamond(cx, cy, d)
            else:
                self.localize(d, fx, fy)
            if self.remaining < before or self.invalid:
                return
            self.fresh.pop((cx, cy), None)
            if self.remaining < before or self.invalid:
                return
        self.acquire_and_localize()

    def emergency(self):
        # Fresh distance from a real probe, then immune search, then a full
        # segment sweep of cells never probed. Guarantees a find if any gift
        # remains and we still have probe budget.
        self.fresh.clear()
        before = self.remaining
        kind, val = self.do_probe(0, 0)
        if self.invalid:
            return False
        if kind == "FOUND":
            return True
        if kind != "DIST":
            return False
        d = val
        lo = d - (self.H - 1)
        if lo < 0:
            lo = 0
        hi = d if d < self.W else self.W - 1
        self.binary_search_find(d, False, False, lo, hi)
        if self.remaining < before or self.invalid:
            return self.remaining < before
        for s in range(lo, hi + 1):
            if self.probe_count >= 396 or self.invalid:
                return False
            y = d - s
            if (s, y) in self.sent:
                continue
            kind, val = self.do_probe(s, y)
            if kind == "FOUND":
                return True
            if kind != "DIST":
                return False
        return self.remaining < before

    def solve(self):
        try:
            spins = 0
            limit = self.K + 6
            while self.remaining > 0 and not self.invalid:
                spins += 1
                if spins > limit or self.probe_count >= 390:
                    break
                before = self.remaining
                self.find_one()
                if self.invalid:
                    return
                if self.remaining < before:
                    continue
                if not self.emergency():
                    return
                if self.remaining >= before:
                    return
        except Exception:
            self.invalid = True


def make_probe(conn):
    def probe(x, y):
        if not conn.send_line("PROBE " + str(x) + " " + str(y)):
            return ("EOF", None)
        return parse_response(conn.read_line())
    return probe


def play_round(conn, W, H, K, F):
    probe_fn = make_probe(conn)
    done = 0
    while done < F:
        line = conn.read_line()
        if line is None:
            return
        if line.startswith("FIELD"):
            solver = Solver(W, H, K, probe_fn)
            solver.solve()
            if solver.invalid:
                return
            done += 1
        else:
            return


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(("localhost", 7474), timeout=5)
    except OSError:
        sys.exit(1)
    sock.settimeout(None)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    conn = LineConn(sock)
    try:
        if not conn.send_line(name):
            sys.exit(1)
        while True:
            line = conn.read_line()
            if line is None or line == "TOURNAMENT_END":
                break
            if not line.startswith("ROUND "):
                continue
            parts = line.split()
            if len(parts) < 6:
                break
            try:
                W = int(parts[2])
                H = int(parts[3])
                K = int(parts[4])
                F = int(parts[5])
            except ValueError:
                break
            play_round(conn, W, H, K, F)
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
