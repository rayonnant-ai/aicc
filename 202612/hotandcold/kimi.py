# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import bisect
import os
import socket
import sys
import time


class Field:
    __slots__ = (
        "w", "h", "k", "remaining", "allowed", "active", "probes",
        "deadline", "size",
    )

    def __init__(self, w, h, k, deadline):
        self.w = w
        self.h = h
        self.k = k
        self.remaining = k
        self.size = w * h
        self.allowed = bytearray(b"\x01") * self.size
        self.active = []
        self.probes = 0
        self.deadline = deadline

    def ring(self, x, y, d):
        """All in-grid cells whose Manhattan distance from (x,y) is d."""
        w = self.w
        h = self.h
        result = []
        lo = max(-d, -x)
        hi = min(d, w - 1 - x)
        for dx in range(lo, hi + 1):
            rem = d - (dx if dx >= 0 else -dx)
            xx = x + dx
            if rem == 0:
                result.append(y * w + xx)
            else:
                yy = y - rem
                if yy >= 0:
                    result.append(yy * w + xx)
                yy = y + rem
                if yy < h:
                    result.append(yy * w + xx)
        return result

    def exclude_ball(self, x, y, d):
        """A DIST d answer rules out every cell at distance less than d."""
        if d <= 1:
            self.allowed[y * self.w + x] = 0
            return
        a = self.allowed
        w = self.w
        r = d - 1
        y0 = max(0, y - r)
        y1 = min(self.h - 1, y + r)
        for yy in range(y0, y1 + 1):
            span = r - abs(yy - y)
            x0 = max(0, x - span)
            x1 = min(w - 1, x + span)
            if x0 <= x1:
                start = yy * w + x0
                length = x1 - x0 + 1
                a[start:start + length] = b"\x00" * length

    def restart_probe(self):
        """With no live equality ring, probe near the center of allowed space."""
        a = self.allowed
        w = self.w
        if self.probes == 0:
            idx = (self.h // 2) * w + (w // 2)
            if a[idx]:
                return idx

        count = 0
        sx = 0
        sy = 0
        first = -1
        for idx, value in enumerate(a):
            if value:
                if first < 0:
                    first = idx
                x = idx % w
                y = idx // w
                sx += x
                sy += y
                count += 1
        if count == 0:
            return 0
        if self.deadline - time.monotonic() < 2.0:
            return first

        cx = sx / count
        cy = sy / count
        best = first
        best_dist = None
        for idx, value in enumerate(a):
            if value:
                x = idx % w
                y = idx // w
                dist = abs(x - cx) + abs(y - cy)
                if best_dist is None or dist < best_dist:
                    best_dist = dist
                    best = idx
        return best

    def minimax_candidate(self, cells):
        """
        If q is probed and answers d, the old ring retains only candidates at
        distance >= d, while the new ring has at most 4d cells.  Choose q to
        minimize the worst resulting guaranteed candidate-set bound.
        """
        n = len(cells)
        if n <= 2:
            return cells[0]

        w = self.w
        coords = [(idx % w, idx // w) for idx in cells]
        cx = sum(p[0] for p in coords) / n
        cy = sum(p[1] for p in coords) / n

        if n <= 48:
            sample = cells
        else:
            chosen = set()
            sample = []
            for j in range(40):
                pos = (j * (n - 1)) // 39
                idx = cells[pos]
                if idx not in chosen:
                    chosen.add(idx)
                    sample.append(idx)
            central = min(
                cells,
                key=lambda idx: abs(idx % w - cx) + abs(idx // w - cy),
            )
            if central not in chosen:
                sample.append(central)

        best_q = cells[0]
        best_key = None
        for q in sample:
            qx = q % w
            qy = q // w
            distances = sorted(
                abs(qx - x) + abs(qy - y) for x, y in coords
            )
            worst = 0
            expected = 0
            i = 0
            while i < n:
                d = distances[i]
                j = bisect.bisect_right(distances, d, i + 1)
                if d:
                    survivors = n - i
                    ring_bound = 4 * d
                    bound = survivors if survivors < ring_bound else ring_bound
                    if bound > worst:
                        worst = bound
                    expected += (j - i) * bound
                i = j
            key = (worst, expected, sum(distances))
            if best_key is None or key < best_key:
                best_key = key
                best_q = q
        return best_q

    def choose_probe(self):
        if not self.active:
            return self.restart_probe()

        a = self.allowed
        candidate_sets = []
        retained = []
        for obs in self.active:
            cells = [idx for idx in obs[3] if a[idx]]
            if cells:
                candidate_sets.append(cells)
                retained.append(obs)
        self.active = retained
        if not candidate_sets:
            return self.restart_probe()

        smallest = min(candidate_sets, key=len)
        if len(smallest) == 1:
            return smallest[0]

        # Late in a field, use only the monotone guaranteed-progress rule.
        if self.probes < 240:
            votes = {}
            for cells in candidate_sets:
                for idx in cells:
                    votes[idx] = votes.get(idx, 0) + 1
            max_vote = max(votes.values())
            if max_vote > 1:
                top = [idx for idx, v in votes.items() if v == max_vote]
                small_set = set(smallest)
                w = self.w
                n = len(smallest)
                cx = sum(idx % w for idx in smallest) / n
                cy = sum(idx // w for idx in smallest) / n

                def intersection_key(idx):
                    x = idx % w
                    y = idx // w
                    return (
                        1 if idx in small_set else 0,
                        -(abs(x - cx) + abs(y - cy)),
                    )

                return max(top, key=intersection_key)

        if self.deadline - time.monotonic() < 2.0:
            w = self.w
            n = len(smallest)
            cx = sum(idx % w for idx in smallest) / n
            cy = sum(idx // w for idx in smallest) / n
            return min(
                smallest,
                key=lambda idx: abs(idx % w - cx) + abs(idx // w - cy),
            )
        return self.minimax_candidate(smallest)

    def play(self, sock, reader):
        while self.probes < 400:
            idx = self.choose_probe()
            x = idx % self.w
            y = idx // self.w
            sock.sendall(("PROBE %d %d\n" % (x, y)).encode("ascii"))
            self.probes += 1

            reply = reader.readline()
            if not reply:
                return False
            parts = reply.split()
            if not parts:
                return False
            tag = parts[0]

            if tag == b"DIST":
                d = int(parts[1])
                self.exclude_ball(x, y, d)
                cells = self.ring(x, y, d)
                self.active.append((x, y, d, cells))
                if len(self.active) > 28:
                    self.active = self.active[-28:]

            elif tag == b"FOUND":
                left = int(parts[1])
                self.allowed[idx] = 0
                self.remaining = left
                if left == 0:
                    return True
                # If the found cell was not on an observation's ring, that
                # observation's nearest gift is necessarily still hidden.
                kept = []
                for obs in self.active:
                    ox, oy, od, _ = obs
                    if abs(x - ox) + abs(y - oy) != od:
                        kept.append(obs)
                self.active = kept

            elif tag == b"INVALID":
                return False
            else:
                return False
        return False


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 2

    try:
        sock = socket.create_connection(("localhost", 7474))
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode("ascii") + b"\n")
        reader = sock.makefile("rb", buffering=65536)
    except (OSError, UnicodeError):
        return 1

    w = h = k = 0
    deadline = 0.0
    try:
        while True:
            raw = reader.readline()
            if not raw:
                break
            parts = raw.split()
            if not parts:
                continue
            tag = parts[0]

            if tag == b"ROUND" and len(parts) >= 6:
                w = int(parts[2])
                h = int(parts[3])
                k = int(parts[4])
                deadline = time.monotonic() + 29.0

            elif tag == b"FIELD":
                field = Field(w, h, k, deadline)
                field.play(sock, reader)

            elif tag == b"TOURNAMENT_END":
                break
    except (OSError, ValueError, IndexError):
        pass
    finally:
        try:
            reader.close()
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
