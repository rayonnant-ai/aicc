# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
# bot author: Claude Opus 4.5 (Anthropic)
#
# GiftGrab tournament bot.
#
# Strategy
# --------
# * Schedule learning.  The tournament replays the same three boards and a
#   board's gift schedule is identical in every game, so every spawn the bot
#   sees is recorded per board.  From the second game on a board the bot knows
#   where and when gifts will appear and plans routes around them.
# * Evaluation.  A position is scored with a greedy rollout: both bots build a
#   route through the visible gifts and the known future spawns (respecting
#   spawn times, the 150 turn limit and the fact that standing on a spawn cell
#   cancels the pair), and conflicts are settled by arrival time.
# * Search.  The move is chosen by a shallow simultaneous-move search on top
#   of that evaluation: paranoid over the opponent's replies, blended with the
#   opponent's predicted greedy reply.  This handles the collision rules,
#   body blocking and spawn denial.

import math
import os
import socket
import sys
import time
from collections import deque

TURNS = 150
MOVE_NAMES = ("N", "E", "S", "W", "STAY")
MAX_GIFTS = 32
MAX_CUR = 24
MAX_STEPS = 9


class Board:
    """Board geometry plus a lazily filled all-pairs distance table."""

    def __init__(self, W, H, rows):
        self.W = W
        self.H = H
        N = W * H
        self.N = N
        self.key = "%d %d %s" % (W, H, "|".join(rows))
        floor = [False] * N
        for y in range(H):
            row = rows[y]
            base = y * W
            for x in range(W):
                if row[x] == ".":
                    floor[base + x] = True
        self.floor = floor
        adj = [[] for _ in range(N)]
        step = [[-1] * 5 for _ in range(N)]
        for y in range(H):
            base = y * W
            for x in range(W):
                i = base + x
                if not floor[i]:
                    continue
                if y > 0 and floor[i - W]:
                    adj[i].append(i - W)
                    step[i][0] = i - W
                if x < W - 1 and floor[i + 1]:
                    adj[i].append(i + 1)
                    step[i][1] = i + 1
                if y < H - 1 and floor[i + W]:
                    adj[i].append(i + W)
                    step[i][2] = i + W
                if x > 0 and floor[i - 1]:
                    adj[i].append(i - 1)
                    step[i][3] = i - 1
                step[i][4] = i
        self.adj = adj
        self.step = step
        self.mirror = [(H - 1 - y) * W + (W - 1 - x) for y in range(H) for x in range(W)]
        self.dist = [None] * N
        self.csum = [0.0] * N
        self.ccount = 0
        order = [i for i in range(N) if floor[i]]
        order.sort(
            key=lambda i: min(i % W + i // W, (W - 1 - i % W) + (H - 1 - i // W)),
            reverse=True,
        )
        self.pending = order

    def bfs(self, src):
        dist = [-1] * self.N
        dist[src] = 0
        q = deque([src])
        adj = self.adj
        while q:
            u = q.popleft()
            du = dist[u] + 1
            for v in adj[u]:
                if dist[v] < 0:
                    dist[v] = du
                    q.append(v)
        return dist

    def compute_row(self, i):
        if self.dist[i] is not None:
            return
        d = self.bfs(i)
        self.dist[i] = d
        cs = self.csum
        for j in range(self.N):
            dj = d[j]
            if dj > 0:
                cs[j] += dj
        self.ccount += 1

    def fill(self, deadline):
        pending = self.pending
        while pending:
            i = pending.pop()
            if self.dist[i] is None:
                self.compute_row(i)
                if time.perf_counter() >= deadline:
                    return

    def ensure(self, cells, deadline):
        for i in cells:
            if self.dist[i] is None:
                self.compute_row(i)
                if time.perf_counter() >= deadline:
                    return


class Bot:
    def __init__(self):
        self.boards = {}
        self.schedules = {}
        self.prior_pairs = 30.0
        self.avg_value = 5.0
        self.board = None
        self.W = 0
        self.H = 0
        self.game_no = 0
        self.sched = {}
        self.gifts = []
        self.eff = []
        self.gift_at = {}
        self.spawn_pairs = {}
        self.prev_gifts = None
        self.prev_target = -1
        self.central_w = 0.0

    # ------------------------------------------------------------------ setup

    def start_game(self, g, W, H, side, rows):
        self.game_no = g
        self.W = W
        self.H = H
        key = "%d %d %s" % (W, H, "|".join(rows))
        b = self.boards.get(key)
        if b is None:
            b = Board(W, H, rows)
            self.boards[key] = b
        self.board = b
        self.sched = self.schedules.setdefault(key, {})
        self.prev_gifts = None
        self.prev_target = -1
        b.fill(time.perf_counter() + 0.03)

    def row(self, c):
        d = self.board.dist[c]
        if d is None:
            self.board.compute_row(c)
            d = self.board.dist[c]
        return d

    def on_result(self):
        try:
            sched = self.sched
            total = sum(len(v) for v in sched.values()) / 2.0
            if total > 0:
                self.prior_pairs = 0.6 * self.prior_pairs + 0.4 * total
            vals = [v for lst in sched.values() for (_, v) in lst]
            if vals:
                self.avg_value = 0.6 * self.avg_value + 0.4 * (sum(vals) / len(vals))
        except Exception:
            pass

    # ----------------------------------------------------------- turn set-up

    def prepare(self, t, my_pos, opp_pos, cur):
        sched = self.sched
        if self.prev_gifts is None:
            due = 0
            new = list(cur)
        else:
            due = t - 1
            new = [g for g in cur if g not in self.prev_gifts]
        if new:
            lst = sched.setdefault(due, [])
            for g in new:
                if g not in lst:
                    lst.append(g)
        self.prev_gifts = set(cur)

        b = self.board
        mirror = b.mirror
        items = []
        seen = set()
        for cell, val in cur:
            if cell in seen:
                continue
            seen.add(cell)
            items.append((cell, val, 0))
        dme = self.row(my_pos)
        dop = self.row(opp_pos)
        if len(items) > MAX_CUR:
            items.sort(key=lambda g: -(g[1] - 0.1 * dme[g[0]]))
            items = items[:MAX_CUR]

        future = []
        for due_t in sorted(sched):
            if due_t < t:
                continue
            lst = sched[due_t]
            cells = set(c for c, _ in lst)
            for cell, val in lst:
                if cell in seen:
                    continue
                mc = mirror[cell]
                if mc not in cells or mc in seen:
                    continue
                seen.add(cell)
                seen.add(mc)
                future.append((cell, val, due_t))
                future.append((mc, val, due_t))

        if len(items) + len(future) > MAX_GIFTS:
            pairs = [(future[i], future[i + 1]) for i in range(0, len(future), 2)]
            pairs.sort(key=lambda p: -(p[0][1] - 0.12 * (dme[p[0][0]] + dop[p[0][0]])))
            keep = max(0, (MAX_GIFTS - len(items)) // 2)
            future = []
            for p in pairs[:keep]:
                future.append(p[0])
                future.append(p[1])

        gifts = items + future
        self.gifts = gifts
        self.gift_at = {g[0]: i for i, g in enumerate(gifts)}
        sp = {}
        for i in range(len(items), len(gifts), 2):
            sp.setdefault(gifts[i][2], []).append((i, i + 1))
        self.spawn_pairs = sp

        eff = []
        for i, (cell, val, avail) in enumerate(gifts):
            di = dme[cell]
            bonus = 0.0
            for j, (c2, v2, a2) in enumerate(gifts):
                if i != j:
                    dd = dme[c2]
                    if dd > 0 and abs(dd - di) <= 2:
                        bonus += v2
            eff.append(val + min(4.0, 0.1 * bonus))
        self.eff = eff

        known = sum(len(v) for v in sched.values()) / 2.0
        unknown = max(0.0, self.prior_pairs - known)
        self.central_w = 0.03 * unknown * self.avg_value * max(0, TURNS - t) / TURNS

    # ------------------------------------------------------------- evaluation

    def route(self, start, t0, mask, block, prev):
        gifts = self.gifts
        eff = self.eff
        remaining = [i for i in range(len(gifts)) if (mask >> i) & 1]
        pos = start
        now = t0
        total = 0
        route = []
        while remaining and len(route) < MAX_STEPS:
            dp = self.row(pos)
            best = -1
            best_sc = 0.0
            best_arr = 0
            for i in remaining:
                cell = gifts[i][0]
                d = dp[cell]
                if d <= 0:
                    continue
                arr = now + d - 1
                av = gifts[i][2]
                if arr <= av:
                    arr = av + 1
                if arr > TURNS:
                    continue
                if block is not None:
                    ba = block.get(i)
                    if ba is not None and ba <= arr:
                        continue
                sc = eff[i] / (arr - now + 1.0)
                if cell == prev:
                    sc *= 1.08
                if sc > best_sc:
                    best_sc = sc
                    best = i
                    best_arr = arr
            if best < 0:
                break
            remaining.remove(best)
            total += gifts[best][1]
            route.append((best, best_arr))
            pos = gifts[best][0]
            now = best_arr + 1
        return total, route

    def evaluate(self, st):
        my_pos, opp_pos, my_sc, opp_sc, t, mask = st
        ov, oroute = self.route(opp_pos, t, mask, None, -1)
        oarr = dict(oroute)
        mv, mroute = self.route(my_pos, t, mask, oarr, self.prev_target)
        marr = dict(mroute)
        ov2, _ = self.route(opp_pos, t, mask, marr, -1)
        v = (my_sc - opp_sc) + 0.01 * my_sc + (mv - ov2)
        b = self.board
        if b.ccount:
            dc = (b.csum[opp_pos] - b.csum[my_pos]) / b.ccount
            v += self.central_w * math.tanh(dc / 6.0)
        step = b.step
        pred = 4
        if oroute:
            tgt = self.gifts[oroute[0][0]][0]
            dr = self.row(tgt)
            bd = dr[opp_pos]
            for k in range(4):
                c = step[opp_pos][k]
                if c >= 0 and dr[c] < bd:
                    bd = dr[c]
                    pred = k
        elif b.ccount:
            bc = b.csum[opp_pos]
            for k in range(4):
                c = step[opp_pos][k]
                if c >= 0 and b.csum[c] < bc:
                    bc = b.csum[c]
                    pred = k
        my_target = self.gifts[mroute[0][0]][0] if mroute else -1
        return v, pred, my_target

    def apply(self, st, m, o):
        my_pos, opp_pos, my_sc, opp_sc, t, mask = st
        step = self.board.step
        nt = step[my_pos][m]
        ot = step[opp_pos][o]
        if nt == opp_pos:
            nt = my_pos
        if ot == my_pos:
            ot = opp_pos
        if nt == ot:
            nt = my_pos
            ot = opp_pos
        gifts = self.gifts
        ga = self.gift_at
        if nt != my_pos:
            i = ga.get(nt)
            if i is not None and (mask >> i) & 1 and gifts[i][2] < t:
                my_sc += gifts[i][1]
                mask &= ~(1 << i)
        if ot != opp_pos:
            i = ga.get(ot)
            if i is not None and (mask >> i) & 1 and gifts[i][2] < t:
                opp_sc += gifts[i][1]
                mask &= ~(1 << i)
        sp = self.spawn_pairs.get(t)
        if sp:
            for i, j in sp:
                if (mask >> i) & 1 and (mask >> j) & 1:
                    ci = gifts[i][0]
                    cj = gifts[j][0]
                    if nt == ci or ot == ci or nt == cj or ot == cj:
                        mask &= ~((1 << i) | (1 << j))
        return (nt, ot, my_sc, opp_sc, t + 1, mask)

    # ----------------------------------------------------------------- search

    def choose_move(self, t, my_pos, opp_pos, my_sc, opp_sc, t0):
        b = self.board
        deadline = t0 + 0.105
        cells = set()
        for p in (my_pos, opp_pos):
            cells.add(p)
            for k in range(5):
                c = b.step[p][k]
                if c >= 0:
                    cells.add(c)
                    for k2 in range(5):
                        c2 = b.step[c][k2]
                        if c2 >= 0:
                            cells.add(c2)
        for g in self.gifts:
            cells.add(g[0])
        b.ensure(cells, t0 + 0.045)

        mask = (1 << len(self.gifts)) - 1
        st = (my_pos, opp_pos, my_sc, opp_sc, t, mask)
        v0, pred0, tgt0 = self.evaluate(st)
        self.prev_target = tgt0

        prog = [0.0] * 5
        if tgt0 >= 0:
            for m in range(5):
                c = b.step[my_pos][m]
                if c >= 0:
                    prog[m] = -0.02 * self.row(c)[tgt0]

        vals = [[v0] * 5 for _ in range(5)]
        preds = [[4] * 5 for _ in range(5)]
        for m in range(5):
            for o in range(5):
                st2 = self.apply(st, m, o)
                v, pr, _ = self.evaluate(st2)
                vals[m][o] = v
                preds[m][o] = pr
            if time.perf_counter() > deadline:
                break

        score1 = [0.5 * min(vals[m]) + 0.5 * vals[m][pred0] + prog[m] for m in range(5)]
        order = sorted(range(5), key=lambda m: -score1[m])
        best = order[0]

        res = {}
        ok = True
        for m in order[:3]:
            if time.perf_counter() > deadline:
                ok = False
                break
            tot = []
            for o in range(5):
                st2 = self.apply(st, m, o)
                pr = preds[m][o]
                b2 = -1e18
                for m2 in range(5):
                    st3 = self.apply(st2, m2, pr)
                    v3, _, _ = self.evaluate(st3)
                    if v3 > b2:
                        b2 = v3
                tot.append(b2)
            res[m] = 0.5 * min(tot) + 0.5 * tot[pred0] + prog[m]
        if ok and len(res) == 3:
            best = max(res, key=lambda m: res[m])
        return best

    # --------------------------------------------------------------- fallback

    def fallback(self, my_pos, cur):
        b = self.board
        if b is None:
            return 4
        d = self.row(my_pos)
        best = -1
        bs = 0.0
        for cell, val in cur:
            dd = d[cell]
            if dd > 0:
                s = val / (dd + 1.0)
                if s > bs:
                    bs = s
                    best = cell
        if best < 0:
            return 4
        dr = self.row(best)
        bd = dr[my_pos]
        bm = 4
        for k in range(4):
            c = b.step[my_pos][k]
            if c >= 0 and dr[c] < bd:
                bd = dr[c]
                bm = k
        return bm

    def safe_move(self, t, my_pos, opp_pos, my_sc, opp_sc, cur, t0):
        try:
            self.prepare(t, my_pos, opp_pos, cur)
            if time.perf_counter() - t0 > 0.10:
                return self.fallback(my_pos, cur)
            return self.choose_move(t, my_pos, opp_pos, my_sc, opp_sc, t0)
        except Exception:
            try:
                return self.fallback(my_pos, cur)
            except Exception:
                return 4

    def idle(self, t0):
        try:
            b = self.board
            if b is not None and b.pending:
                b.fill(t0 + 0.09)
        except Exception:
            pass


class Reader:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def readline(self):
        while True:
            i = self.buf.find(b"\n")
            if i >= 0:
                line = self.buf[:i]
                self.buf = self.buf[i + 1:]
                return line.decode("ascii", "replace")
            try:
                chunk = self.sock.recv(65536)
            except OSError:
                return None
            if not chunk:
                return None
            self.buf += chunk


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection(("localhost", 7474))
    except OSError:
        sys.exit(1)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    try:
        sock.sendall((name + "\n").encode("ascii"))
    except (OSError, UnicodeEncodeError):
        sys.exit(1)

    reader = Reader(sock)
    bot = Bot()
    W = 0
    while True:
        line = reader.readline()
        if line is None:
            break
        if not line:
            continue
        try:
            parts = line.split(" ")
            tag = parts[0]
            if tag == "GAME":
                g = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
                rows = []
                broken = False
                for _ in range(H):
                    rl = reader.readline()
                    if rl is None:
                        broken = True
                        break
                    rp = rl.split(" ")
                    if len(rp) < 3:
                        broken = True
                        break
                    rows.append(rp[2])
                if broken:
                    break
                bot.start_game(g, W, H, side, rows)
            elif tag == "TURN":
                t0 = time.perf_counter()
                t = int(parts[1])
                x = int(parts[2])
                y = int(parts[3])
                ox = int(parts[4])
                oy = int(parts[5])
                sc = int(parts[6])
                osc = int(parts[7])
                n = int(parts[8])
                cur = []
                idx = 9
                for _ in range(n):
                    gx = int(parts[idx])
                    gy = int(parts[idx + 1])
                    gv = int(parts[idx + 2])
                    idx += 3
                    cur.append((gy * W + gx, gv))
                mv = bot.safe_move(t, y * W + x, oy * W + ox, sc, osc, cur, t0)
                sock.sendall(
                    ("MOVE %d %d %s\n" % (bot.game_no, t, MOVE_NAMES[mv])).encode("ascii")
                )
                bot.idle(t0)
            elif tag == "RESULT":
                bot.on_result()
            elif tag == "TOURNAMENT_END":
                break
        except (ValueError, IndexError):
            continue
        except OSError:
            break
    try:
        sock.close()
    except OSError:
        pass


if __name__ == "__main__":
    main()
