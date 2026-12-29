# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: OpenAI GPT-5.5
import os
import sys
import socket

PROBE_CAP = 400
ATTACK_LIMIT = 8
MAX_PURSUE_ITER = 90
MAX_JUMP_ITER = 120


class Bot:
    def __init__(self, name):
        self.sock = socket.create_connection(("localhost", 7474))
        try:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        self.rfile = self.sock.makefile("r", encoding="ascii", newline="\n")
        self.send_line(name)

    def send_line(self, s):
        self.sock.sendall((s + "\n").encode("ascii"))

    def send_probe(self, x, y):
        self.send_line(f"PROBE {x} {y}")

    def readline(self):
        return self.rfile.readline()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class Solver:
    def __init__(self, bot, W, H, K):
        self.bot = bot
        self.W = W
        self.H = H
        self.k_rem = K
        self.probes = 0
        self.invalid = False

        self.found = []
        self.all_mask = (1 << W) - 1
        self.cand = [self.all_mask for _ in range(H)]
        self.cand_count = W * H

        # Active DIST constraints: (x, y, d), each still requires at least one
        # remaining gift at Manhattan distance d from (x, y).
        self.active = []

        # Cached current distances for cells that are known to be gift-free.
        self.current_dist = {}

    # ---------- basic helpers ----------

    def in_bounds(self, x, y):
        return 0 <= x < self.W and 0 <= y < self.H

    def probes_left(self):
        return PROBE_CAP - self.probes

    def is_candidate(self, x, y):
        return ((self.cand[y] >> x) & 1) != 0

    def remove_candidate(self, x, y):
        bit = 1 << x
        old = self.cand[y]
        if old & bit:
            self.cand[y] = old & ~bit
            self.cand_count -= 1

    def remove_active(self, x, y, d):
        self.active = [(ax, ay, ad) for (ax, ay, ad) in self.active
                       if not (ax == x and ay == y and ad == d)]

    # ---------- state updates ----------

    def exclude_diamond(self, x, y, r):
        if r < 0:
            return
        ymin = max(0, y - r)
        ymax = min(self.H - 1, y + r)
        for ny in range(ymin, ymax + 1):
            rem = r - abs(ny - y)
            x1 = max(0, x - rem)
            x2 = min(self.W - 1, x + rem)
            if x1 <= x2:
                length = x2 - x1 + 1
                mask = ((1 << length) - 1) << x1
                old = self.cand[ny]
                new = old & ~mask
                if new != old:
                    self.cand_count -= old.bit_count() - new.bit_count()
                    self.cand[ny] = new

    def on_dist(self, x, y, d):
        idx = y * self.W + x
        if self.active:
            self.active = [(ax, ay, ad) for (ax, ay, ad) in self.active
                           if not (ax == x and ay == y)]
        self.current_dist[idx] = d
        self.active.append((x, y, d))
        self.exclude_diamond(x, y, d - 1)

    def on_found(self, x, y, left):
        self.k_rem = left
        self.found.append((x, y))
        self.remove_candidate(x, y)

        if self.current_dist:
            for idx, d in list(self.current_dist.items()):
                cx = idx % self.W
                cy = idx // self.W
                if abs(cx - x) + abs(cy - y) == d:
                    del self.current_dist[idx]

        if self.active:
            self.active = [(ax, ay, ad) for (ax, ay, ad) in self.active
                           if abs(ax - x) + abs(ay - y) != ad]

    # ---------- probing ----------

    def probe(self, x, y, use_cache=True):
        if self.invalid:
            return ("INVALID", "local_invalid")
        if not self.in_bounds(x, y):
            return ("INVALID", "local_out_of_bounds")
        if self.probes >= PROBE_CAP:
            return ("INVALID", "local_probe_cap")

        idx = y * self.W + x
        if use_cache and idx in self.current_dist:
            return ("DIST", self.current_dist[idx])

        self.bot.send_probe(x, y)
        line = self.bot.readline()
        if not line:
            self.invalid = True
            return ("INVALID", "eof")

        line = line.strip()
        self.probes += 1

        if line.startswith("DIST"):
            d = int(line.split()[1])
            self.on_dist(x, y, d)
            return ("DIST", d)

        if line.startswith("FOUND"):
            left = int(line.split()[1])
            self.on_found(x, y, left)
            return ("FOUND", left)

        self.invalid = True
        return ("INVALID", line)

    # ---------- candidate / boundary utilities ----------

    def boundary_cells(self, x, y, d, ordered=True):
        cells = []
        if d < 0:
            return cells
        if d == 0:
            if self.in_bounds(x, y) and self.is_candidate(x, y):
                cells.append((x, y))
            return cells

        W = self.W
        H = self.H
        cand = self.cand

        # Segment 1: (x+d, y) to (x, y+d)
        for dx in range(d, -1, -1):
            dy = d - dx
            nx = x + dx
            ny = y + dy
            if 0 <= nx < W and 0 <= ny < H and ((cand[ny] >> nx) & 1):
                cells.append((nx, ny))

        # Segment 2: just after (x, y+d) to (x-d, y)
        for dx in range(-1, -d - 1, -1):
            dy = d + dx
            nx = x + dx
            ny = y + dy
            if 0 <= nx < W and 0 <= ny < H and ((cand[ny] >> nx) & 1):
                cells.append((nx, ny))

        # Segment 3: just after (x-d, y) to (x, y-d)
        for dx in range(-d + 1, 1):
            dy = -d - dx
            nx = x + dx
            ny = y + dy
            if 0 <= nx < W and 0 <= ny < H and ((cand[ny] >> nx) & 1):
                cells.append((nx, ny))

        # Segment 4: just after (x, y-d) to just before (x+d, y)
        for dx in range(1, d):
            dy = -d + dx
            nx = x + dx
            ny = y + dy
            if 0 <= nx < W and 0 <= ny < H and ((cand[ny] >> nx) & 1):
                cells.append((nx, ny))

        return cells

    def list_candidates(self):
        cells = []
        for y, mask in enumerate(self.cand):
            m = mask
            while m:
                lsb = m & -m
                x = lsb.bit_length() - 1
                cells.append((x, y))
                m ^= lsb
        return cells

    def candidate_score(self, x, y):
        score = 0
        for ax, ay, ad in self.active:
            if abs(x - ax) + abs(y - ay) == ad:
                score += 1
        return score

    def choose_best_candidate(self, cells):
        best = cells[0]
        best_score = -1
        for x, y in cells:
            s = self.candidate_score(x, y)
            if s > best_score:
                best_score = s
                best = (x, y)
        return best

    # ---------- attack / pursuit ----------

    def attack_cells(self, cx, cy, cd):
        # The active constraint guarantees at least one gift in its current
        # candidate boundary. Probe those few cells until one is found.
        for _ in range(ATTACK_LIMIT + 6):
            if self.k_rem == 0:
                return True
            if self.invalid:
                return False

            s = self.boundary_cells(cx, cy, cd, ordered=False)
            if not s:
                self.remove_active(cx, cy, cd)
                return False
            if len(s) > ATTACK_LIMIT:
                return False

            x, y = self.choose_best_candidate(s)
            res = self.probe(x, y, use_cache=False)
            if res[0] == "FOUND":
                return True
            if res[0] == "INVALID":
                return False
            # DIST: candidate set shrank; retry the same constraint.
        return False

    def try_global_attack(self):
        best = None
        scan_all = len(self.active) <= 30

        for cx, cy, cd in self.active:
            if cd <= 8 or scan_all:
                s = self.boundary_cells(cx, cy, cd, ordered=False)
                if 0 < len(s) <= ATTACK_LIMIT:
                    if best is None or len(s) < best[0]:
                        best = (len(s), cx, cy, cd)
                        if len(s) == 1:
                            break

        if best is not None:
            return self.attack_cells(best[1], best[2], best[3])
        return False

    def try_candidate_probe(self):
        if self.cand_count <= 0:
            return False

        left = self.probes_left()
        if (self.cand_count <= left and
            self.cand_count <= max(self.k_rem + 2, 4) and
                self.cand_count <= 16):
            cells = self.list_candidates()
            cells.sort(key=lambda c: self.candidate_score(c[0], c[1]), reverse=True)
            before = self.k_rem

            for x, y in cells:
                if self.k_rem == 0:
                    return True
                if not self.is_candidate(x, y):
                    continue
                res = self.probe(x, y, use_cache=False)
                if res[0] == "INVALID":
                    return False
                if res[0] == "FOUND" and self.k_rem == 0:
                    return True

            return self.k_rem < before
        return False

    def choose_constraint(self):
        if not self.active:
            return None

        best = None
        for c in self.active:
            cx, cy, cd = c
            if cd <= 12:
                s = self.boundary_cells(cx, cy, cd, ordered=False)
                if s:
                    if best is None or len(s) < best[0]:
                        best = (len(s), c)

        if best is not None:
            return best[1]

        return min(self.active, key=lambda c: c[2])

    def pursue_constraint(self, cx, cy, cd):
        for _ in range(MAX_PURSUE_ITER):
            if self.invalid:
                return False
            if self.k_rem == 0:
                return True
            if self.k_rem == 1:
                return self.solve_single()

            s = self.boundary_cells(cx, cy, cd, ordered=True)
            if not s:
                self.remove_active(cx, cy, cd)
                return False

            if len(s) <= ATTACK_LIMIT:
                return self.attack_cells(cx, cy, cd)

            qx, qy = s[len(s) // 2]
            res = self.probe(qx, qy, use_cache=False)
            if res[0] == "FOUND":
                return True
            if res[0] == "INVALID":
                return False

            e = res[1]

            # Switch only when the new constraint is much closer or already tiny.
            # Otherwise stay on the current boundary; the exclusion still shrinks it.
            if e <= 4 or 2 * e <= cd:
                cx, cy, cd = qx, qy, e

        return False

    def start_fresh(self):
        if self.found:
            x, y = self.found[-1]
        else:
            x, y = self.W // 2, self.H // 2

        res = self.probe(x, y, use_cache=False)
        if res[0] == "FOUND":
            return True
        if res[0] == "INVALID":
            return False
        return True

    # ---------- fallback distance-halving search ----------

    def jump_find(self):
        if self.k_rem == 0:
            return True
        if self.k_rem == 1:
            return self.solve_single()

        if self.active:
            x, y, d = min(self.active, key=lambda c: c[2])
        else:
            if self.found:
                x, y = self.found[-1]
            else:
                x, y = self.W // 2, self.H // 2
            res = self.probe(x, y, use_cache=True)
            if res[0] == "FOUND":
                return True
            if res[0] == "INVALID":
                return False
            d = res[1]

        for _ in range(MAX_JUMP_ITER):
            if self.k_rem == 0:
                return True
            if self.k_rem == 1:
                return self.solve_single()

            if d <= 4:
                s = self.boundary_cells(x, y, d, ordered=False)
                if 0 < len(s) <= ATTACK_LIMIT:
                    if self.attack_cells(x, y, d):
                        return True

            if d <= 1:
                improved = False
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if self.in_bounds(nx, ny):
                        res = self.probe(nx, ny, use_cache=True)
                        if res[0] == "FOUND":
                            return True
                        if res[0] == "DIST" and res[1] < d:
                            x, y, d = nx, ny, res[1]
                            improved = True
                            break
                if not improved:
                    return False
                continue

            t = d // 2
            best = None
            for nx, ny in ((x + t, y), (x - t, y), (x, y + t), (x, y - t)):
                if self.in_bounds(nx, ny):
                    res = self.probe(nx, ny, use_cache=True)
                    if res[0] == "FOUND":
                        return True
                    if res[0] == "DIST":
                        if best is None or res[1] < best[0]:
                            best = (res[1], nx, ny)

            if best is not None and best[0] < d:
                x, y, d = best[1], best[2], best[0]
                continue

            improved = False
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if self.in_bounds(nx, ny):
                    res = self.probe(nx, ny, use_cache=True)
                    if res[0] == "FOUND":
                        return True
                    if res[0] == "DIST" and res[1] < d:
                        x, y, d = nx, ny, res[1]
                        improved = True
                        break

            if not improved:
                return False

        return False

    # ---------- endgame for one gift ----------

    def single_possibles(self):
        if not self.active:
            return []

        cx, cy, cd = min(self.active, key=lambda c: c[2])
        base = self.boundary_cells(cx, cy, cd, ordered=False)
        if not base:
            return []

        poss = []
        for x, y in base:
            ok = True
            for ax, ay, ad in self.active:
                if abs(x - ax) + abs(y - ay) != ad:
                    ok = False
                    break
            if ok:
                poss.append((x, y))
        return poss

    def solve_single(self):
        if self.k_rem != 1:
            return self.k_rem == 0

        if self.cand_count == 1:
            cells = self.list_candidates()
            if cells:
                x, y = cells[0]
                res = self.probe(x, y, use_cache=False)
                if res[0] == "FOUND":
                    return True
                if res[0] == "INVALID":
                    return False

        poss = self.single_possibles()
        if poss:
            if len(poss) == 1:
                x, y = poss[0]
                res = self.probe(x, y, use_cache=False)
                if res[0] == "FOUND":
                    return True
                if res[0] == "INVALID":
                    return False
            elif len(poss) <= min(10, self.probes_left()):
                for x, y in poss:
                    if self.k_rem == 0:
                        return True
                    if not self.is_candidate(x, y):
                        continue
                    res = self.probe(x, y, use_cache=False)
                    if res[0] == "FOUND":
                        return True
                    if res[0] == "INVALID":
                        return False

        if self.try_global_attack():
            return self.k_rem == 0

        # Two-corner triangulation for a single remaining gift.
        res0 = self.probe(0, 0, use_cache=False)
        if res0[0] == "FOUND":
            return True
        if res0[0] == "INVALID":
            return False
        d0 = res0[1]

        res1 = self.probe(self.W - 1, 0, use_cache=False)
        if res1[0] == "FOUND":
            return True
        if res1[0] == "INVALID":
            return False
        d1 = res1[1]

        x = (self.W - 1 + d0 - d1) // 2
        y = d0 - x
        if self.in_bounds(x, y):
            res = self.probe(x, y, use_cache=False)
            if res[0] == "FOUND":
                return True
            if res[0] == "INVALID":
                return False

        # Fallback triangulation with the bottom-left corner.
        res2 = self.probe(0, self.H - 1, use_cache=False)
        if res2[0] == "FOUND":
            return True
        if res2[0] == "INVALID":
            return False
        d2 = res2[1]

        y = (self.H - 1 + d0 - d2) // 2
        x = d0 - y
        if self.in_bounds(x, y):
            res = self.probe(x, y, use_cache=False)
            if res[0] == "FOUND":
                return True
            if res[0] == "INVALID":
                return False

        # Last resort: if candidate set is tiny, probe it.
        if self.cand_count <= self.probes_left() and self.cand_count <= 20:
            for x, y in self.list_candidates():
                res = self.probe(x, y, use_cache=False)
                if res[0] == "FOUND":
                    return True
                if res[0] == "INVALID":
                    return False

        return self.k_rem == 0

    # ---------- field driver ----------

    def play(self):
        no_progress = 0

        while not self.invalid and self.k_rem > 0:
            if self.probes >= PROBE_CAP:
                return False

            if self.k_rem == 1:
                if not self.solve_single():
                    return False
                continue

            before = self.k_rem

            if self.try_candidate_probe():
                if self.k_rem == 0:
                    return True
                if self.k_rem < before:
                    no_progress = 0
                continue

            if self.try_global_attack():
                if self.k_rem == 0:
                    return True
                if self.k_rem < before:
                    no_progress = 0
                continue

            c = self.choose_constraint()
            if c is not None:
                cx, cy, cd = c
                if self.pursue_constraint(cx, cy, cd):
                    if self.k_rem == 0:
                        return True
                    if self.k_rem < before:
                        no_progress = 0
                    continue

                no_progress += 1
                if no_progress >= 3:
                    if not self.jump_find():
                        if not self.start_fresh():
                            return False
                    no_progress = 0
                continue

            if not self.start_fresh():
                return False
            if self.k_rem < before:
                no_progress = 0

        return (not self.invalid) and self.k_rem == 0


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)

    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
    if len(name) < 1 or len(name) > 32 or any(c not in allowed for c in name):
        sys.exit(1)

    bot = Bot(name)

    while True:
        line = bot.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue

        if line == "TOURNAMENT_END":
            break

        if line.startswith("ROUND"):
            parts = line.split()
            if len(parts) < 6:
                break

            W = int(parts[2])
            H = int(parts[3])
            K = int(parts[4])
            F = int(parts[5])

            end_seen = False

            for _ in range(1, F + 1):
                line = bot.readline()
                if not line:
                    bot.close()
                    return
                line = line.strip()

                if line.startswith("END_ROUND"):
                    end_seen = True
                    break

                if line.startswith("INVALID"):
                    break

                if not line.startswith("FIELD"):
                    break

                solver = Solver(bot, W, H, K)
                if not solver.play():
                    break

            if not end_seen:
                while True:
                    line = bot.readline()
                    if not line:
                        bot.close()
                        return
                    line = line.strip()
                    if line.startswith("END_ROUND"):
                        break

            continue

    bot.close()


if __name__ == "__main__":
    main()
