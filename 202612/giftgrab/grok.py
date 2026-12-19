# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Grok 4 (xAI)
import os
import socket
import sys
import time
from collections import deque

LAST = 150
INF = 10 ** 9
DIRS = (("N", 0, -1), ("E", 1, 0), ("S", 0, 1), ("W", -1, 0))
DELTA = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0), "STAY": (0, 0)}


class Gift:
    __slots__ = (
        "x", "y", "v", "spawn", "predicted", "weight", "deadline",
        "md", "od", "ma", "oa", "eff",
    )

    def __init__(self, x, y, v, spawn, predicted=False):
        self.x = x
        self.y = y
        self.v = int(v)
        self.spawn = int(spawn)
        self.predicted = predicted
        self.weight = 1.0
        self.deadline = LAST
        self.md = -1
        self.od = -1
        self.ma = INF
        self.oa = INF
        self.eff = float(v)


class Bot:
    def __init__(self):
        self.memory = {}
        self.fp = None
        self.W = 0
        self.H = 0
        self.wall = []
        self.rows = []
        self.rows_got = 0
        self.game_id = 0
        self.prev_pos = None
        self.prev_move = None
        self.prev_turn = 0
        self.prev_gifts = {}
        self.cooldown = {}
        self.fails = {}

    def reset_game(self, gid, W, H, side):
        self.game_id = gid
        self.W = W
        self.H = H
        self.wall = [[False] * W for _ in range(H)]
        self.rows = [None] * H
        self.rows_got = 0
        self.fp = None
        self.prev_pos = None
        self.prev_move = None
        self.prev_turn = 0
        self.prev_gifts = {}
        self.cooldown = {}
        self.fails = {}

    def add_row(self, y, cells):
        if y < 0 or y >= self.H:
            return
        self.rows[y] = cells
        row = self.wall[y]
        for x, ch in enumerate(cells[: self.W]):
            row[x] = ch == "#"
        self.rows_got += 1
        if self.rows_got >= self.H and all(r is not None for r in self.rows):
            self.fp = (self.W, self.H, tuple(self.rows))
            self.memory.setdefault(self.fp, {})

    def inb(self, x, y):
        return 0 <= x < self.W and 0 <= y < self.H

    def bfs(self, sx, sy):
        W = self.W
        H = self.H
        wall = self.wall
        dist = [-1] * (W * H)
        si = sy * W + sx
        dist[si] = 0
        q = deque((si,))
        while q:
            i = q.popleft()
            x = i % W
            y = i // W
            nd = dist[i] + 1
            if y > 0:
                ni = i - W
                if dist[ni] < 0 and not wall[y - 1][x]:
                    dist[ni] = nd
                    q.append(ni)
            if y + 1 < H:
                ni = i + W
                if dist[ni] < 0 and not wall[y + 1][x]:
                    dist[ni] = nd
                    q.append(ni)
            if x > 0:
                ni = i - 1
                if dist[ni] < 0 and not wall[y][x - 1]:
                    dist[ni] = nd
                    q.append(ni)
            if x + 1 < W:
                ni = i + 1
                if dist[ni] < 0 and not wall[y][x + 1]:
                    dist[ni] = nd
                    q.append(ni)
        return dist

    def search(self, sx, sy, goals, blocked):
        if (sx, sy) in goals:
            return "STAY", 0
        W = self.W
        H = self.H
        wall = self.wall
        dist = [-1] * (W * H)
        first = [None] * (W * H)
        si = sy * W + sx
        dist[si] = 0
        q = deque((si,))
        while q:
            i = q.popleft()
            x = i % W
            y = i // W
            base = dist[i]
            fd0 = first[i]
            for name, dx, dy in DIRS:
                nx = x + dx
                ny = y + dy
                if nx < 0 or ny < 0 or nx >= W or ny >= H:
                    continue
                if wall[ny][nx] or (nx, ny) in blocked:
                    continue
                ni = ny * W + nx
                if dist[ni] >= 0:
                    continue
                dist[ni] = base + 1
                fd = name if i == si else fd0
                first[ni] = fd
                if (nx, ny) in goals:
                    return fd, dist[ni]
                q.append(ni)
        return None, INF

    def arrival(self, cur, dist, spawn):
        if dist <= 0:
            return INF
        earliest = cur + dist - 1
        if earliest > LAST:
            return INF
        if spawn <= earliest:
            return earliest
        if spawn > LAST:
            return INF
        if dist <= spawn - cur + 1:
            return spawn
        return earliest

    def record_spawns(self, turn, cur):
        mem = self.memory.get(self.fp)
        if mem is None:
            self.prev_gifts = cur
            return
        if turn > 1:
            spawned = []
            prev = self.prev_gifts
            for (x, y), v in cur.items():
                if prev.get((x, y)) != v:
                    spawned.append((x, y, v))
            if spawned:
                bucket = mem.setdefault(turn, set())
                W = self.W
                H = self.H
                wall = self.wall
                for x, y, v in spawned:
                    bucket.add((x, y, v))
                    mx = W - 1 - x
                    my = H - 1 - y
                    if 0 <= mx < W and 0 <= my < H and not wall[my][mx]:
                        bucket.add((mx, my, v))
        self.prev_gifts = cur

    def annotate(self, turn, cur, my_dist, opp_dist, behind, deficit):
        W = self.W
        gifts = []
        sec_me = []
        sec_opp = []
        for (x, y), v in cur.items():
            g = Gift(x, y, v, turn, False)
            idx = y * W + x
            md = my_dist[idx]
            od = opp_dist[idx]
            g.md = md
            g.od = od
            g.ma = self.arrival(turn, md, turn) if md > 0 else INF
            g.oa = self.arrival(turn, od, turn) if od > 0 else INF
            gifts.append(g)
            if g.ma < g.oa and g.ma <= LAST:
                sec_me.append(g)
            elif g.oa < g.ma and g.oa <= LAST:
                sec_opp.append(g)

        mem = self.memory.get(self.fp, {})
        pred_cells = {}
        for ts in sorted(mem.keys()):
            if ts <= turn:
                continue
            for x, y, v in mem[ts]:
                if (x, y) in cur or (x, y) in pred_cells:
                    continue
                if not self.inb(x, y) or self.wall[y][x]:
                    continue
                pred_cells[(x, y)] = (v, ts)

        preds = []
        for (x, y), (v, ts) in pred_cells.items():
            g = Gift(x, y, v, ts, True)
            idx = y * W + x
            md = my_dist[idx]
            od = opp_dist[idx]
            g.md = md
            g.od = od
            g.ma = self.arrival(turn, md, ts) if md > 0 else INF
            g.oa = self.arrival(turn, od, ts) if od > 0 else INF
            if g.ma > LAST:
                continue
            window = ts - turn + 1
            if md > 0 and md <= window and ts <= LAST:
                g.deadline = ts
                g.weight = 1.0
            else:
                g.deadline = LAST
                g.weight = 0.75
            g.eff = g.v * g.weight
            preds.append(g)

        cands = []
        for g in sec_me:
            g.deadline = (g.oa - 1) if g.oa < INF else LAST
            if g.deadline > LAST:
                g.deadline = LAST
            if g.deadline < g.ma:
                continue
            g.weight = 1.0
            g.eff = float(g.v)
            cands.append(g)
        for g in preds:
            cands.append(g)

        tie_lim = 8 if behind else 4
        steal_ok = behind
        for g in gifts:
            if g.ma > LAST or g.md <= 0:
                continue
            if g.ma < g.oa:
                continue
            until = self.cooldown.get((g.x, g.y), 0)
            cooled = turn < until
            if g.ma == g.oa:
                if g.md > tie_lim or cooled:
                    continue
                if behind and (g.v >= deficit or g.v >= 6):
                    g.weight = 0.62
                elif behind:
                    g.weight = 0.48
                else:
                    g.weight = 0.30
                g.deadline = LAST
                g.eff = g.v * g.weight
                cands.append(g)
            elif steal_ok and g.md <= g.od + 1 and g.md <= 9 and g.v >= 5 and not cooled:
                g.weight = 0.20
                g.deadline = LAST
                g.eff = g.v * g.weight
                cands.append(g)
        return cands, sec_me, sec_opp

    def feasible(self, cur, dm, g):
        d = dm[g.y * self.W + g.x]
        if d <= 0:
            return INF, 0
        arr = self.arrival(cur, d, g.spawn)
        if arr > LAST or arr > g.deadline:
            return INF, d
        return arr, d

    def greedy(self, start, start_turn, gifts, cache, forced=None):
        if not gifts:
            return 0.0, None
        if start not in cache:
            cache[start] = self.bfs(start[0], start[1])
        W = self.W

        def take_arr(pos, cur, g):
            dm = cache.get(pos)
            if dm is None:
                dm = self.bfs(pos[0], pos[1])
                cache[pos] = dm
            arr, d = self.feasible(cur, dm, g)
            return arr, d, dm

        if forced is not None:
            arr, d, dm = take_arr(start, start_turn, forced)
            if arr >= INF:
                return 0.0, None
            first = forced
        else:
            dm = cache[start]
            first = None
            best_key = None
            arr = INF
            for g in gifts:
                a, d = self.feasible(start_turn, dm, g)
                if a >= INF:
                    continue
                slack = (g.deadline - a) if g.deadline < 800 else 30
                urgent = 1 if slack <= 2 else 0
                key = (urgent, g.eff / (d + 0.45) + 0.12 * g.eff, g.eff)
                if best_key is None or key > best_key:
                    best_key = key
                    first = g
                    arr = a
            if first is None:
                return 0.0, None

        total = first.eff
        cur_pos = (first.x, first.y)
        cur_turn = arr + 1
        rest = [g for g in gifts if g is not first]
        steps = 0
        while rest and cur_turn <= LAST and steps < 48:
            steps += 1
            if cur_pos not in cache:
                cache[cur_pos] = self.bfs(cur_pos[0], cur_pos[1])
            dm = cache[cur_pos]
            best = None
            best_key = None
            best_arr = None
            for g in rest:
                a, d = self.feasible(cur_turn, dm, g)
                if a >= INF:
                    continue
                slack = (g.deadline - a) if g.deadline < 800 else 30
                urgent = 1 if slack <= 2 else 0
                key = (urgent, g.eff / (d + 0.45) + 0.12 * g.eff, g.eff, -a)
                if best_key is None or key > best_key:
                    best_key = key
                    best = g
                    best_arr = a
            if best is None:
                break
            total += best.eff
            cur_pos = (best.x, best.y)
            cur_turn = best_arr + 1
            rest.remove(best)
        return total, first

    def exact(self, start, start_turn, gifts, cache):
        n = len(gifts)
        if n == 0:
            return 0.0, None
        if n > 10:
            return self.greedy(start, start_turn, gifts, cache)
        if start not in cache:
            cache[start] = self.bfs(start[0], start[1])
        W = self.W
        for g in gifts:
            pos = (g.x, g.y)
            if pos not in cache:
                cache[pos] = self.bfs(g.x, g.y)
        sdm = cache[start]
        N = 1 << n
        dp = [[INF] * n for _ in range(N)]
        prev = [[-1] * n for _ in range(N)]
        for i, g in enumerate(gifts):
            d = sdm[g.y * W + g.x]
            if d <= 0:
                continue
            arr = self.arrival(start_turn, d, g.spawn)
            if arr <= LAST and arr <= g.deadline:
                dp[1 << i][i] = arr + 1
                prev[1 << i][i] = -1
        for mask in range(N):
            for i in range(n):
                tfree = dp[mask][i]
                if tfree >= INF or tfree > LAST:
                    continue
                dm = cache[(gifts[i].x, gifts[i].y)]
                for j in range(n):
                    bit = 1 << j
                    if mask & bit:
                        continue
                    gj = gifts[j]
                    d = dm[gj.y * W + gj.x]
                    if d <= 0:
                        continue
                    arr = self.arrival(tfree, d, gj.spawn)
                    if arr > LAST or arr > gj.deadline:
                        continue
                    nmask = mask | bit
                    nfree = arr + 1
                    if nfree < dp[nmask][j]:
                        dp[nmask][j] = nfree
                        prev[nmask][j] = i
        mask_val = [0.0] * N
        for mask in range(1, N):
            lsb = mask & -mask
            bit = lsb.bit_length() - 1
            mask_val[mask] = mask_val[mask ^ lsb] + gifts[bit].eff
        best_val = 0.0
        best_fin = INF
        best_mask = 0
        best_i = -1
        for mask in range(1, N):
            val = mask_val[mask]
            if val <= best_val + 1e-9 and not (abs(val - best_val) < 1e-9):
                continue
            fin = INF
            end_i = -1
            row = dp[mask]
            for i in range(n):
                if row[i] < fin:
                    fin = row[i]
                    end_i = i
            if end_i < 0:
                continue
            if val > best_val + 1e-9 or (abs(val - best_val) < 1e-9 and fin < best_fin):
                best_val = val
                best_fin = fin
                best_mask = mask
                best_i = end_i
        if best_i < 0:
            return 0.0, None
        mask = best_mask
        j = best_i
        while prev[mask][j] != -1:
            i = prev[mask][j]
            mask ^= 1 << j
            j = i
        return best_val, gifts[j]

    def prune(self, gifts):
        if len(gifts) <= 16:
            return gifts
        must = []
        rest = []
        must_ids = set()
        for g in gifts:
            tight = g.deadline <= LAST and g.ma <= g.deadline and (g.deadline - g.ma) <= 3
            if g.md <= 3 or g.predicted or tight or g.weight >= 0.99:
                must.append(g)
                must_ids.add(id(g))
            else:
                rest.append(g)
        rest.sort(key=lambda g: -(g.eff / (max(g.md, 1) + 0.4)))
        # keep a few highest absolute value even if far
        by_val = sorted(gifts, key=lambda g: -g.eff)
        out = list(must)
        seen = set(must_ids)
        for g in by_val[:5]:
            if id(g) not in seen:
                out.append(g)
                seen.add(id(g))
        for g in rest:
            if id(g) not in seen:
                out.append(g)
                seen.add(id(g))
            if len(out) >= 16:
                break
        return out[:16]

    def plan(self, me, turn, gifts, cache, t0):
        if not gifts:
            return None, 0.0
        usable = []
        for g in gifts:
            until = self.cooldown.get((g.x, g.y), 0)
            if turn < until and not (g.weight >= 0.99 and g.md == 1):
                continue
            usable.append(g)
        if not usable:
            usable = gifts
        pool = self.prune(usable)
        if time.monotonic() - t0 > 0.06:
            return self.greedy(me, turn, pool, cache)

        if len(pool) <= 10:
            return self.exact(me, turn, pool, cache)

        if me not in cache:
            cache[me] = self.bfs(me[0], me[1])
        dm = cache[me]
        scored = []
        for g in pool:
            a, d = self.feasible(turn, dm, g)
            if a >= INF:
                continue
            slack = (g.deadline - a) if g.deadline < 800 else 30
            score = g.eff / (d + 0.45) + 2.2 * g.eff / (slack + 1)
            scored.append((score, g))
        scored.sort(key=lambda z: z[0], reverse=True)

        trials = []
        seen = set()

        def add(g):
            if g is None or id(g) in seen:
                return
            seen.add(id(g))
            trials.append(g)

        for _, g in scored[:6]:
            add(g)
        by_val = sorted(pool, key=lambda g: -g.eff)
        for g in by_val[:4]:
            add(g)
        near = [g for g in pool if 0 < g.md <= 4]
        near.sort(key=lambda g: (g.md, -g.eff))
        for g in near[:3]:
            add(g)
        tight = None
        tight_d = INF
        for g in pool:
            if g.ma <= g.deadline and g.deadline < tight_d:
                tight_d = g.deadline
                tight = g
        add(tight)

        best_val = -1.0
        best_g = None
        for g in trials:
            if time.monotonic() - t0 > 0.08:
                break
            val, first = self.greedy(me, turn, pool, cache, forced=g)
            if first is not None and val > best_val + 1e-9:
                best_val = val
                best_g = first
        # exact on a focused subset, keep it if it beats greedy
        if time.monotonic() - t0 < 0.055:
            focus = []
            fs = set()
            for g in trials:
                if id(g) not in fs:
                    focus.append(g)
                    fs.add(id(g))
                if len(focus) >= 10:
                    break
            if 1 <= len(focus) <= 10:
                ev, ef = self.exact(me, turn, focus, cache)
                if ef is not None and ev > best_val + 1e-9:
                    best_val = ev
                    best_g = ef
        if best_g is None and scored:
            best_g = scored[0][1]
            best_val = 0.0
        return best_g, best_val

    def soon_spawns(self, turn, horizon):
        mem = self.memory.get(self.fp, {})
        cells = set()
        for ts, items in mem.items():
            if turn < ts <= turn + horizon:
                for x, y, v in items:
                    cells.add((x, y))
        return cells

    def step_onto(self, me, goal, opp, opp_next, gift_at, avoid):
        gx, gy = goal
        gdist = self.bfs(gx, gy)
        W = self.W
        mx, my = me
        md = gdist[my * W + mx]
        if md < 0:
            return None
        if md == 0:
            return "STAY"
        best = None
        best_key = None
        for name, dx, dy in DIRS:
            nx = mx + dx
            ny = my + dy
            if not self.inb(nx, ny) or self.wall[ny][nx] or (nx, ny) == opp:
                continue
            nd = gdist[ny * W + nx]
            if nd != md - 1:
                continue
            key = [0, 0, 0]
            gv = gift_at.get((nx, ny), 0)
            if gv and (nx, ny) != opp_next:
                key[0] = 2
                key[1] = gv
            elif (nx, ny) == opp_next:
                key[0] = -2
            if (nx, ny) in avoid:
                key[0] -= 1
            key[2] = -nx - ny
            if best_key is None or key > best_key:
                best_key = key
                best = name
        if best is not None:
            # if the chosen step lands on an imminent spawn, detour when cheap
            dx, dy = DELTA[best]
            landing = (mx + dx, my + dy)
            if landing in avoid and landing != goal:
                alt, alen = self.search(mx, my, {goal}, {opp} | (avoid - {goal}))
                if alt and alen <= md + 3:
                    return alt
            return best
        d, _ = self.search(mx, my, {goal}, {opp})
        return d

    def choose_dir(self, me, opp, target, turn, opp_next, gift_at):
        mx, my = me
        ox, oy = opp
        if target is None:
            return self.wander(me, opp, None)
        tx, ty = target.x, target.y
        spawn = target.spawn
        soon = self.soon_spawns(turn, 5)
        if target.predicted and turn < spawn:
            if (mx, my) == (tx, ty):
                for name, dx, dy in DIRS:
                    nx, ny = mx + dx, my + dy
                    if self.inb(nx, ny) and not self.wall[ny][nx] and (nx, ny) != opp:
                        if (nx, ny) not in soon:
                            return name
                for name, dx, dy in DIRS:
                    nx, ny = mx + dx, my + dy
                    if self.inb(nx, ny) and not self.wall[ny][nx] and (nx, ny) != opp:
                        return name
                return "STAY"
            goals = set()
            for name, dx, dy in DIRS:
                nx, ny = tx + dx, ty + dy
                if self.inb(nx, ny) and not self.wall[ny][nx]:
                    goals.add((nx, ny))
            if (mx, my) in goals:
                return "STAY"
            blocked = {opp, (tx, ty)}
            blocked |= {c for c in soon if c != (tx, ty)}
            if opp_next:
                d, dist = self.search(mx, my, goals, blocked | {opp_next})
                d2, dist2 = self.search(mx, my, goals, blocked)
                if d and d2 and dist <= dist2 + 2:
                    return d
                if d2:
                    return d2
                if d:
                    return d
            else:
                d, _ = self.search(mx, my, goals, blocked)
                if d:
                    return d
            d, _ = self.search(mx, my, goals, {opp, (tx, ty)})
            if d:
                return d
            return self.wander(me, opp, (tx, ty))

        avoid = {c for c in soon if c != (tx, ty)}
        step = self.step_onto(me, (tx, ty), opp, opp_next, gift_at, avoid)
        if step:
            return step
        return self.wander(me, opp, (tx, ty))

    def wander(self, me, opp, toward):
        mx, my = me
        if toward is None:
            toward = (self.W // 2, self.H // 2)
            if toward == me:
                toward = opp
        d, _ = self.search(mx, my, {toward}, {opp})
        if d and d != "STAY":
            return d
        for name, dx, dy in DIRS:
            nx, ny = mx + dx, my + dy
            if self.inb(nx, ny) and not self.wall[ny][nx] and (nx, ny) != opp:
                return name
        return "STAY"

    def predict_opp_step(self, opp, gifts):
        ox, oy = opp
        best = None
        best_s = -1.0
        for g in gifts:
            if g.predicted or g.od <= 0:
                continue
            if g.od <= g.md or g.oa <= g.ma:
                s = g.v / (g.od + 0.35)
                if s > best_s:
                    best_s = s
                    best = g
        if best is None:
            return None
        d, _ = self.search(ox, oy, {(best.x, best.y)}, set())
        if not d or d == "STAY":
            return None
        dx, dy = DELTA[d]
        return (ox + dx, oy + dy)

    def adjacent_secure(self, gifts):
        best = None
        for g in gifts:
            if g.predicted and g.spawn > g.spawn:
                continue
            if g.md == 1 and g.weight >= 0.99 and g.ma < g.oa and g.ma <= LAST:
                if best is None or g.v > best.v:
                    best = g
        return best

    def legalize(self, me, opp, move):
        if move not in DELTA:
            move = "STAY"
        if move == "STAY":
            return "STAY"
        dx, dy = DELTA[move]
        nx, ny = me[0] + dx, me[1] + dy
        if self.inb(nx, ny) and not self.wall[ny][nx] and (nx, ny) != opp:
            return move
        for name, ddx, ddy in DIRS:
            tx, ty = me[0] + ddx, me[1] + ddy
            if self.inb(tx, ty) and not self.wall[ty][tx] and (tx, ty) != opp:
                return name
        return "STAY"

    def on_turn(self, turn, me, opp, my_score, opp_score, triples):
        t0 = time.monotonic()
        if (
            self.prev_turn == turn - 1
            and self.prev_move
            and self.prev_move != "STAY"
            and self.prev_pos == me
        ):
            dx, dy = DELTA[self.prev_move]
            tried = (me[0] + dx, me[1] + dy)
            self.fails[tried] = self.fails.get(tried, 0) + 1
            self.cooldown[tried] = turn + min(10, 2 + self.fails[tried])

        cur = {}
        for x, y, v in triples:
            if self.inb(x, y) and not self.wall[y][x]:
                cur[(x, y)] = v
        self.record_spawns(turn, cur)

        my_dist = self.bfs(me[0], me[1])
        opp_dist = self.bfs(opp[0], opp[1])

        # provisional annotation to estimate who is ahead on secure gifts
        rough, sec_me, sec_opp = self.annotate(turn, cur, my_dist, opp_dist, False, 0)
        cache = {me: my_dist, opp: opp_dist}
        my_items = [g for g in rough if g.weight >= 0.99]
        my_est, _ = self.greedy(me, turn, my_items, cache) if my_items else (0.0, None)
        opp_items = []
        for g in sec_opp:
            og = Gift(g.x, g.y, g.v, turn, False)
            og.deadline = LAST
            og.eff = float(g.v)
            og.weight = 1.0
            og.spawn = turn
            opp_items.append(og)
        opp_est, _ = self.greedy(opp, turn, opp_items, cache) if opp_items else (0.0, None)
        my_proj = my_score + my_est
        opp_proj = opp_score + opp_est
        behind = my_proj <= opp_proj + 0.5
        deficit = max(0.0, opp_proj - my_proj)

        cands, sec_me, sec_opp = self.annotate(turn, cur, my_dist, opp_dist, behind, deficit)
        # refresh distance fields already set; cooldown applied inside plan
        target = None
        try:
            target, _ = self.plan(me, turn, cands, cache, t0)
        except Exception:
            target = None

        if target is None:
            # pressure the best visible gift, else center
            best = None
            best_s = -1.0
            W = self.W
            for (x, y), v in cur.items():
                d = my_dist[y * W + x]
                if d <= 0:
                    continue
                s = v / (d + 0.5)
                if s > best_s:
                    best_s = s
                    best = (x, y, v)
            if best is not None:
                target = Gift(best[0], best[1], best[2], turn, False)
                target.md = my_dist[best[1] * W + best[0]]
                target.deadline = LAST
                target.weight = 1.0

        # guaranteed adjacent pickup unless it blows a tighter, richer deadline
        adj = None
        for g in cands:
            if g.md == 1 and g.weight >= 0.99 and g.ma < g.oa and g.ma <= LAST:
                if adj is None or g.v > adj.v:
                    adj = g
        if adj is not None and target is not adj:
            override = True
            if target is not None and target.weight >= 0.99:
                slack = target.deadline - target.ma if target.ma < INF else 99
                if slack <= 1 and target.eff > adj.v + 0.5:
                    override = False
            if override:
                target = adj

        gift_at = cur
        opp_next = None
        try:
            # build a light list carrying od/md for prediction
            pred_src = cands if cands else []
            if not pred_src:
                pred_src = sec_me + sec_opp
            opp_next = self.predict_opp_step(opp, pred_src if pred_src else [])
        except Exception:
            opp_next = None

        # if opponent is standing on a future spawn we wanted, don't camp it
        if (
            target is not None
            and target.predicted
            and turn < target.spawn
            and opp == (target.x, target.y)
        ):
            target = adj if adj is not None else None

        try:
            move = self.choose_dir(me, opp, target, turn, opp_next, gift_at)
        except Exception:
            move = self.wander(me, opp, None)
        move = self.legalize(me, opp, move)
        self.prev_pos = me
        self.prev_move = move
        self.prev_turn = turn
        return move


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)
    sock = socket.create_connection(("localhost", 7474))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.settimeout(None)
    sock.sendall((name + "\n").encode("ascii"))
    bot = Bot()
    buf = b""
    try:
        while True:
            while b"\n" not in buf:
                chunk = sock.recv(16384)
                if not chunk:
                    return
                buf += chunk
            raw, buf = buf.split(b"\n", 1)
            try:
                line = raw.decode("ascii")
            except Exception:
                continue
            if not line:
                continue
            if line.startswith("TOURNAMENT_END"):
                return
            if line.startswith("GAME "):
                parts = line.split()
                try:
                    bot.reset_game(int(parts[1]), int(parts[2]), int(parts[3]), parts[4])
                except Exception:
                    pass
                continue
            if line.startswith("ROW "):
                sp = line.split(" ", 2)
                try:
                    bot.add_row(int(sp[1]), sp[2])
                except Exception:
                    pass
                continue
            if line.startswith("TURN "):
                mv = "STAY"
                tnum = None
                try:
                    parts = line.split()
                    tnum = int(parts[1])
                    x = int(parts[2])
                    y = int(parts[3])
                    ox = int(parts[4])
                    oy = int(parts[5])
                    score = int(parts[6])
                    oscore = int(parts[7])
                    n = int(parts[8])
                    triples = []
                    idx = 9
                    for _ in range(n):
                        triples.append((int(parts[idx]), int(parts[idx + 1]), int(parts[idx + 2])))
                        idx += 3
                    if bot.W > 0 and bot.wall:
                        mv = bot.on_turn(tnum, (x, y), (ox, oy), score, oscore, triples)
                    else:
                        mv = "STAY"
                except Exception:
                    mv = "STAY"
                if mv not in ("N", "E", "S", "W", "STAY"):
                    mv = "STAY"
                if tnum is not None:
                    msg = "MOVE " + str(bot.game_id) + " " + str(tnum) + " " + mv + "\n"
                    try:
                        sock.sendall(msg.encode("ascii"))
                    except Exception:
                        return
                continue
            # RESULT and anything else: ignore
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
