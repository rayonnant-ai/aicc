# bot author: DeepSeek V4-Pro-0813 (deepseek/deepseek-v4-pro-0813 via OpenRouter)
# bot author: adept-ai/v1

import os
import socket
import sys

ALLOWED_BOTNAME_CHARS = set(
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789_-"
)


def read_line(reader):
    raw = reader.readline()
    if not raw:
        return None
    return raw.decode("ascii").strip()


def send_probe(sock, x, y):
    sock.sendall(f"PROBE {x} {y}\n".encode("ascii"))


def mark_diamond(eliminated, W, H, cx, cy, r):
    """Mark all cells with L1 distance <= r from (cx, cy) as eliminated."""
    if r < 0:
        return

    y0 = cy - r
    if y0 < 0:
        y0 = 0
    y1 = cy + r
    if y1 >= H:
        y1 = H - 1

    for yy in range(y0, y1 + 1):
        dx = r - abs(yy - cy)
        if dx < 0:
            continue
        x0 = cx - dx
        if x0 < 0:
            x0 = 0
        x1 = cx + dx
        if x1 >= W:
            x1 = W - 1

        if x0 <= x1:
            start = yy * W + x0
            length = x1 - x0 + 1
            eliminated[start:start + length] = b"\x01" * length


def play_field(reader, sock, W, H, K):
    """
    Play one field until FOUND 0 or INVALID.

    The strategy keeps a bytearray of cells that cannot contain any still-hidden
    gift.  A DIST d reply at probe p removes the open L1 ball of radius d-1
    around p, because every hidden gift must be at distance at least d from p.
    We then probe the first remaining candidate in row-major order.  The scan
    index is monotonic, so each cell is examined at most once per field.
    """
    N = W * H
    eliminated = bytearray(N)
    scan_idx = 0

    while True:
        # Find the first not-yet-eliminated cell.
        while scan_idx < N and eliminated[scan_idx]:
            scan_idx += 1

        if scan_idx >= N:
            # Safety fallback: should not happen because remaining gifts are
            # always valid candidates.  Scan from the beginning once just in
            # case a programming error left a candidate behind.
            scan_idx = 0
            while scan_idx < N and eliminated[scan_idx]:
                scan_idx += 1
            if scan_idx >= N:
                return "done"

        idx = scan_idx
        scan_idx = idx + 1

        x = idx % W
        y = idx // W

        send_probe(sock, x, y)
        reply = read_line(reader)

        if reply is None:
            return "disconnected"

        parts = reply.split()
        if not parts:
            continue

        if parts[0] == "FOUND":
            eliminated[idx] = 1
            if int(parts[1]) == 0:
                return "done"
        elif parts[0] == "DIST":
            d = int(parts[1])
            mark_diamond(eliminated, W, H, x, y, d - 1)
        elif parts[0] == "INVALID":
            return "invalid"
        else:
            # Unexpected line during a field.  Stop sending to avoid making
            # things worse; the main loop will re-synchronize on ROUND.
            return "invalid"


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        return 1
    if not (1 <= len(botname) <= 32 and all(c in ALLOWED_BOTNAME_CHARS for c in botname)):
        return 1

    try:
        sock = socket.create_connection(("localhost", 7474))
    except Exception:
        return 2

    # No read timeout: idle reads must block.
    sock.sendall(botname.encode("ascii") + b"\n")
    reader = sock.makefile("rb")

    W = H = K = F = 0
    round_invalid = False

    while True:
        line = read_line(reader)
        if line is None:
            break
        if not line:
            continue

        parts = line.split()
        cmd = parts[0]

        if cmd == "ROUND":
            # ROUND <round_num> <W> <H> <K> <F>
            W = int(parts[2])
            H = int(parts[3])
            K = int(parts[4])
            F = int(parts[5])
            round_invalid = False

        elif cmd == "FIELD":
            if not round_invalid:
                result = play_field(reader, sock, W, H, K)
                if result == "disconnected":
                    break
                if result == "invalid":
                    round_invalid = True

        elif cmd == "TOURNAMENT_END":
            break

        elif cmd == "INVALID":
            # If an INVALID arrives outside play_field, do not send anything
            # until the next ROUND.
            round_invalid = True

        # OK, END_ROUND, and any other lines are ignored here.

    try:
        sock.close()
    except Exception:
        pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
