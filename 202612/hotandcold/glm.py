# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM-4.7
import os
import sys
import socket

HOST = "localhost"
PORT = 7474
ENUM_MAX = 6
EMERGENCY = 350


class Field:
    """Tracks one field: the candidate set of possible gift cells plus the
    most recent DIST replies, and chooses the next probe."""

    __slots__ = ("W", "H", "K", "C", "last", "prev", "probes", "found")

    def __init__(self, W, H, K):
        self.W = W
        self.H = H
        self.K = K
        self.C = bytearray(b"\x01") * (W * H)
        self.last = None   # (x, y, e) of the most recent DIST reply
        self.prev = None   # (x, y, e) of the DIST reply before that
        self.probes = 0
        self.found = 0

    def remove_within(self, qx, qy, r):
        """Mark every cell within Manhattan distance r of (qx, qy) as gift-free."""
        if r < 0:
            return
        C = self.C
        W = self.W
        y0 = qy - r
        if y0 < 0:
            y0 = 0
        y1 = qy + r
        if y1 >= self.H:
            y1 = self.H - 1
        for y in range(y0, y1 + 1):
            rem = r - abs(y - qy)
            x0 = qx - rem
            if x0 < 0:
                x0 = 0
            x1 = qx + rem
            if x1 >= W:
                x1 = W - 1
            if x1 >= x0:
                base = y * W
                C[base + x0:base + x1 + 1] = b"\x00" * (x1 - x0 + 1)

    def ring(self, qx, qy, e):
        """Candidate cells at Manhattan distance exactly e from (qx, qy)."""
        C = self.C
        W = self.W
        H = self.H
        out = []
        seen = set()
        for t in range(e + 1):
            xa = qx + e - t
            xb = qx - e + t
            for x in (xa, xb):
                if 0 <= x < W:
                    for y in (qy + t, qy - t):
                        if 0 <= y < H and C[y * W + x]:
                            c = (x, y)
                            if c not in seen:
                                seen.add(c)
                                out.append(c)
        return out

    def centroid_probe(self):
        """Probe the candidate cell nearest the centroid of the candidate set."""
        C = self.C
        W = self.W
        H = self.H
        sx = 0
        sy = 0
        n = 0
        for y in range(H):
            base = y * W
            row = C[base:base + W]
            if 1 in row:
                for x in range(W):
                    if C[base + x]:
                        sx += x
                        sy += y
                        n += 1
        if n == 0:
            return (W // 2, H // 2)
        cx = sx / n
        cy = sy / n
        best = None
        bd = 1e30
        for y in range(H):
            base = y * W
            dy = y - cy
            for x in range(W):
                if C[base + x]:
                    dx = x - cx
                    d = dx * dx + dy * dy
                    if d < bd:
                        bd = d
                        best = (x, y)
        return best

    def on_dist(self, x, y, e):
        self.remove_within(x, y, e - 1)
        self.prev = self.last
        self.last = (x, y, e)

    def on_found(self, x, y):
        self.C[y * self.W + x] = 0
        self.found += 1
        self.last = None
        self.prev = None

    def next_probe(self):
        """Choose the next probe given that the latest reply was DIST."""
        px, py, e = self.last
        R = self.ring(px, py, e)
        if not R:
            return self.centroid_probe()
        if self.probes >= EMERGENCY:
            return R[0]
        # If the previous reply was also DIST, the gift that answered both
        # times lies on the intersection of the two rings; when that
        # intersection is tiny, probe it directly.
        if self.prev is not None:
            qx, qy, ed = self.prev
            S = [c for c in R
                 if abs(c[0] - qx) + abs(c[1] - qy) == ed]
            if 0 < len(S) <= ENUM_MAX:
                return S[0]
        if len(R) <= ENUM_MAX:
            return R[0]
        # Shrink a large ring by probing one of its extreme cells; a hit ends
        # the chase, a miss yields a new (usually much smaller) ring.
        if self.probes % 2:
            return min(R, key=lambda c: (c[0] + c[1], c[0]))
        return max(R, key=lambda c: (c[0] + c[1], c[0]))


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    sock = socket.create_connection((HOST, PORT))
    rf = sock.makefile("r", encoding="ascii", newline="\n")
    sock.sendall((name + "\n").encode("ascii"))

    W = H = K = 0
    field = None
    lx = ly = 0

    def send_probe(x, y):
        nonlocal lx, ly
        lx = x
        ly = y
        field.probes += 1
        sock.sendall(("PROBE %d %d\n" % (x, y)).encode("ascii"))

    while True:
        line = rf.readline()
        if not line:
            break
        parts = line.split()
        if not parts:
            continue
        t = parts[0]
        if t == "ROUND":
            W = int(parts[1])
            H = int(parts[2])
            K = int(parts[3])
            field = None
        elif t == "FIELD":
            field = Field(W, H, K)
            send_probe(W // 2, H // 2)
        elif t == "DIST":
            if field is not None:
                field.on_dist(lx, ly, int(parts[1]))
                x, y = field.next_probe()
                send_probe(x, y)
        elif t == "FOUND":
            if field is not None:
                left = int(parts[1])
                field.on_found(lx, ly)
                if left > 0:
                    x, y = field.centroid_probe()
                    send_probe(x, y)
        elif t == "TOURNAMENT_END":
            break
        # OK / END_ROUND / INVALID need no action; after INVALID we send
        # nothing until the next ROUND line, which the loop above handles.
    try:
        sock.close()
    except OSError:
        pass


if __name__ == "__main__":
    main()
