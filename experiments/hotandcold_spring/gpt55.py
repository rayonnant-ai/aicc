# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI o3

import os
import socket
import sys


HOST = "localhost"
PORT = 7474


class InvalidRound(Exception):
    pass


class TournamentFinished(Exception):
    pass


class Client:
    def __init__(self, sock: socket.socket):
        self.sock = sock
        self.reader = sock.makefile("rb")

    def read_line(self) -> str:
        data = self.reader.readline()
        if not data:
            raise EOFError
        if data.endswith(b"\n"):
            data = data[:-1]
        return data.decode("ascii", "strict")

    def send_line(self, line: str) -> None:
        self.sock.sendall(line.encode("ascii"))

    def probe(self, x: int, y: int):
        self.send_line(f"PROBE {x} {y}\n")
        line = self.read_line()

        if line == "TOURNAMENT_END":
            raise TournamentFinished

        if line.startswith("INVALID "):
            raise InvalidRound(line[8:])

        parts = line.split(" ")
        if len(parts) == 2 and parts[0] == "DIST":
            return "DIST", int(parts[1])
        if len(parts) == 2 and parts[0] == "FOUND":
            return "FOUND", int(parts[1])

        raise InvalidRound("unexpected_reply")


class FieldSolver:
    def __init__(self, client: Client, width: int, height: int, gifts: int):
        self.client = client
        self.w = width
        self.h = height
        self.left = gifts

    def probe(self, x: int, y: int):
        kind, value = self.client.probe(x, y)
        if kind == "FOUND":
            self.left = value
        return kind, value

    def solve(self) -> None:
        while self.left > 0:
            if self.left == 1:
                self.find_last_gift()
            else:
                self.find_northwest_extreme_gift()

    def feasible_x_interval_for_sum(self, d: int):
        lo = max(0, d - (self.h - 1))
        hi = min(self.w - 1, d)
        return lo, hi

    def find_last_gift(self) -> None:
        kind, d1 = self.probe(0, 0)
        if kind == "FOUND":
            return

        lo, hi = self.feasible_x_interval_for_sum(d1)
        if lo == hi:
            self.probe(lo, d1 - lo)
            return

        if self.w == 1:
            self.probe(0, d1)
            return

        kind, d2 = self.probe(self.w - 1, 0)
        if kind == "FOUND":
            return

        x = (d1 - d2 + (self.w - 1)) // 2
        y = d1 - x
        self.probe(x, y)

    def find_northwest_extreme_gift(self) -> None:
        kind, d = self.probe(0, 0)
        if kind == "FOUND":
            return

        lo, hi = self.feasible_x_interval_for_sum(d)

        if lo == hi:
            self.probe(lo, d - lo)
            return

        # Gifts with minimum x+y=d lie on this diagonal.  For a top-row
        # probe (t, 0), the reply equals d-t exactly iff at least one such
        # gift has x >= t.  Binary search finds the maximum x on the nearest
        # diagonal, hence an exact gift cell (x, d-x).
        while lo < hi:
            mid = (lo + hi + 1) // 2
            kind, r = self.probe(mid, 0)
            if kind == "FOUND":
                return

            target = d - mid
            if r == target:
                lo = mid
            elif r > target:
                bound = (d + mid - r) // 2
                if bound < lo:
                    hi = lo
                else:
                    hi = min(mid - 1, bound)
            else:
                lo = mid

        self.probe(lo, d - lo)


def read_until_end_round(client: Client) -> None:
    while True:
        line = client.read_line()
        if line == "TOURNAMENT_END":
            raise TournamentFinished
        if line.startswith("END_ROUND "):
            return


def play_round(client: Client, w: int, h: int, k: int, f: int) -> None:
    try:
        for _ in range(f):
            line = client.read_line()
            if line == "TOURNAMENT_END":
                raise TournamentFinished
            if line.startswith("INVALID "):
                raise InvalidRound(line[8:])
            if not line.startswith("FIELD "):
                raise InvalidRound("expected_field")

            solver = FieldSolver(client, w, h, k)
            solver.solve()

        read_until_end_round(client)

    except InvalidRound:
        read_until_end_round(client)


def main() -> int:
    botname = os.environ.get("BOTNAME")
    if not botname:
        return 1

    try:
        name_line = (botname + "\n").encode("ascii")
    except UnicodeEncodeError:
        return 1

    try:
        sock = socket.create_connection((HOST, PORT))
        sock.settimeout(None)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass

        client = Client(sock)
        sock.sendall(name_line)

        while True:
            line = client.read_line()
            if line == "TOURNAMENT_END":
                break

            if not line.startswith("ROUND "):
                continue

            parts = line.split(" ")
            if len(parts) != 6:
                continue

            try:
                _round_num = int(parts[1])
                w = int(parts[2])
                h = int(parts[3])
                k = int(parts[4])
                f = int(parts[5])
            except ValueError:
                continue

            play_round(client, w, h, k, f)

    except (EOFError, OSError, TournamentFinished):
        pass
    finally:
        try:
            sock.close()
        except Exception:
            pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
