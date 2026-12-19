# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import os
import socket
import sys
import time


DISTANCE_CACHES = {}


class Game:
    DIRECTIONS = (("N", 0, -1), ("E", 1, 0), ("S", 0, 1), ("W", -1, 0))

    def __init__(self, number, width, height, side, rows):
        self.number = number
        self.w = width
        self.h = height
        self.side = side
        self.n = width * height
        self.rows = rows
        self.floor = [
            i for i in range(self.n)
            if rows[i // width][i % width] == "."
        ]
        self.neighbors = [[] for _ in range(self.n)]
        for i in self.floor:
            x = i % width
            y = i // width
            for _, dx, dy in self.DIRECTIONS:
                nx = x + dx
                ny = y + dy
                if 0 <= nx < width and 0 <= ny < height:
                    j = ny * width + nx
                    if rows[ny][nx] == ".":
                        self.neighbors[i].append(j)

        signature = tuple(rows)
        self.dist_cache = DISTANCE_CACHES.setdefault(signature, {})

        if self.floor:
            cx = sum(i % width for i in self.floor) / len(self.floor)
            cy = sum(i // width for i in self.floor) / len(self.floor)
            self.center = min(
                self.floor,
                key=lambda i: (i % width - cx) ** 2
                + (i // width - cy) ** 2,
            )
        else:
            self.center = 0

        self.visits = [0] * self.n
        self.target = None
        self.opp_target = None
        self.prev_pos = None
        self.prev_desired = None
        self.block_streak = 0
        self.blocked_last = False

    def distances(self, source):
        cached = self.dist_cache.get(source)
        if cached is not None:
            return cached
        dist = [-1] * self.n
        dist[source] = 0
        queue = [source]
        head = 0
        neighbors = self.neighbors
        while head < len(queue):
            u = queue[head]
            head += 1
            nd = dist[u] + 1
            for v in neighbors[u]:
                if dist[v] < 0:
                    dist[v] = nd
                    queue.append(v)
        self.dist_cache[source] = dist
        return dist

    def direction(self, source, destination):
        if destination == source:
            return "STAY"
        if destination == source - self.w:
            return "N"
        if destination == source + self.w:
            return "S"
        if destination == source - 1:
            return "W"
        if destination == source + 1:
            return "E"
        return "STAY"

    def opponent_plan(self, pos, opp, gifts, my_dist, opp_dist, remaining):
        best_gift = None
        best_score = -1.0e100
        for g, value in gifts.items():
            d = opp_dist[g]
            md = my_dist[g]
            if d < 0 or d > remaining:
                continue
            if md < 0:
                md = 10000
            if d < md:
                control = 1.16
            elif d == md:
                control = 0.80
            else:
                control = 0.34
            score = (value * control + 0.30) / (d + 1.2)
            score += 0.040 * value - 0.012 * d
            if g == self.opp_target:
                score *= 1.08
            if score > best_score:
                best_score = score
                best_gift = g

        next_cell = None
        if best_gift is not None:
            d = opp_dist[best_gift]
            if d > 0:
                options = [
                    v for v in self.neighbors[opp]
                    if v != pos and opp_dist[v] == d - 1
                ]
                if options:
                    next_cell = max(
                        options,
                        key=lambda v: (gifts.get(v, 0), -self.visits[v]),
                    )
        elif opp != self.center:
            d = opp_dist[self.center]
            if d > 0:
                options = [
                    v for v in self.neighbors[opp]
                    if v != pos and opp_dist[v] == d - 1
                ]
                if options:
                    next_cell = options[0]
        return best_gift, next_cell

    def waiting_step(self, pos, opp, gifts, opp_next):
        valid = [v for v in self.neighbors[pos] if v != opp]
        if not valid:
            return pos
        cx = self.center % self.w
        cy = self.center // self.w

        def score(v):
            x = v % self.w
            y = v // self.w
            result = -1.15 * self.visits[v]
            result -= 0.07 * ((x - cx) ** 2 + (y - cy) ** 2)
            result += 0.10 * len(self.neighbors[v])
            result += 20.0 * gifts.get(v, 0)
            if v == opp_next:
                result -= 20.0
            return result

        return max(valid, key=score)

    def step_toward(self, pos, opp, target, dist, gifts, opp_next):
        if target is None or target == pos or dist[target] < 0:
            return self.waiting_step(pos, opp, gifts, opp_next)
        valid = [v for v in self.neighbors[pos] if v != opp]
        if not valid:
            return pos
        old_distance = dist[target]

        def score(v):
            dv = dist[v]
            if dv < 0:
                dv = 10000
            result = -6.0 * dv
            if dv == old_distance - 1:
                result += 2.0
            gift_value = gifts.get(v, 0)
            if gift_value:
                result += 2.8 * gift_value
            if v == opp_next:
                if gift_value:
                    result -= 24.0 if self.block_streak else 1.5
                else:
                    result -= 16.0
            if self.block_streak and v == self.prev_desired:
                result -= 5.0
            result -= 0.025 * self.visits[v]
            return result

        return max(valid, key=score)

    def decide(self, turn, pos, opp, score, oscore, gifts):
        started = time.perf_counter()
        deadline = started + 0.105
        remaining = 151 - turn

        if (
            self.prev_pos is not None
            and pos == self.prev_pos
            and self.prev_desired is not None
            and self.prev_desired != self.prev_pos
        ):
            self.blocked_last = True
            self.block_streak += 1
        else:
            self.blocked_last = False
            self.block_streak = 0
        self.visits[pos] += 1

        my_dist = self.distances(pos)
        opp_dist = self.distances(opp)
        opp_target, opp_next = self.opponent_plan(
            pos, opp, gifts, my_dist, opp_dist, remaining
        )
        self.opp_target = opp_target

        if not gifts:
            if pos == self.center:
                next_cell = self.waiting_step(pos, opp, gifts, opp_next)
            else:
                next_cell = self.step_toward(
                    pos, opp, self.center, my_dist, gifts, opp_next
                )
            self.prev_pos = pos
            self.prev_desired = next_cell
            self.target = None
            return self.direction(pos, next_cell)

        detours = {}
        if opp_target in gifts:
            first_leg = opp_dist[opp_target]
            from_opp_target = self.distances(opp_target)
            if first_leg >= 0:
                for g in gifts:
                    second_leg = from_opp_target[g]
                    if second_leg >= 0:
                        detours[g] = first_leg + second_leg

        def availability(g, arrival, first):
            od = opp_dist[g]
            if od < 0:
                od = 1000000
            if arrival < od:
                return 1.0
            if arrival == od:
                if score < oscore:
                    return 0.82
                if score > oscore:
                    return 0.58
                return 0.68
            if g == opp_target:
                return 0.10 if first else 0.08
            detour = detours.get(g)
            if detour is not None and arrival <= detour:
                return 0.80 if first else 0.68
            return 0.30 if first else 0.42

        ranked = []
        for g, value in gifts.items():
            d = my_dist[g]
            if d < 0 or d > remaining:
                continue
            av = availability(g, d, True)
            rank = value * av * (0.955 ** d) + 0.015 * value
            if d == 1:
                rank += 0.12 * value
            if g == self.target:
                rank *= 1.07
                if self.blocked_last:
                    rank *= 0.70
                if self.block_streak >= 2 and len(gifts) > 1:
                    rank *= 0.55
            ranked.append((rank, g))

        if not ranked:
            reachable = [g for g in gifts if my_dist[g] >= 0]
            if reachable:
                target = min(
                    reachable,
                    key=lambda g: (my_dist[g], -gifts[g]),
                )
                next_cell = self.step_toward(
                    pos, opp, target, my_dist, gifts, opp_next
                )
            else:
                next_cell = self.waiting_step(pos, opp, gifts, opp_next)
                target = None
            self.prev_pos = pos
            self.prev_desired = next_cell
            self.target = target
            return self.direction(pos, next_cell)

        ranked.sort(reverse=True)
        direct_target = ranked[0][1]
        selected = [g for _, g in ranked[:12]]

        extras = sorted(
            (g for _, g in ranked),
            key=lambda g: (my_dist[g], -gifts[g]),
        )[:3]
        extras += sorted(
            (g for _, g in ranked),
            key=lambda g: (-gifts[g], my_dist[g]),
        )[:2]
        if self.target in gifts and my_dist[self.target] >= 0:
            extras.append(self.target)
        for g in extras:
            if g not in selected and len(selected) < 16:
                selected.append(g)

        target = direct_target
        horizon = min(40, remaining)
        if time.perf_counter() < deadline and horizon > 0:
            matrix = []
            for g in selected:
                distances_from_g = self.distances(g)
                matrix.append([distances_from_g[h] for h in selected])

            discount = [0.955 ** i for i in range(horizon + 1)]
            # State: discounted route value, elapsed moves, last gift,
            # collected bitmask, first gift. Replanning every turn keeps the
            # route responsive to new gifts and to the opponent.
            beam = [(0.0, 0, -1, 0, -1)]
            best = None
            for _ in range(4):
                if time.perf_counter() > deadline:
                    break
                expanded = []
                for route_score, elapsed, last, mask, first in beam:
                    for j, g in enumerate(selected):
                        bit = 1 << j
                        if mask & bit:
                            continue
                        if last < 0:
                            d = my_dist[g]
                        else:
                            d = matrix[last][j]
                        if d < 0:
                            continue
                        arrival = elapsed + d
                        if arrival > horizon or arrival > remaining:
                            continue
                        is_first = first < 0
                        reward = (
                            gifts[g]
                            * discount[arrival]
                            * availability(g, arrival, is_first)
                        )
                        if is_first:
                            if g == self.target:
                                reward *= 1.06
                            if d == 1:
                                reward *= 1.04
                            new_first = j
                        else:
                            new_first = first
                        state = (
                            route_score + reward,
                            arrival,
                            j,
                            mask | bit,
                            new_first,
                        )
                        expanded.append(state)
                        if (
                            best is None
                            or state[0] > best[0] + 1.0e-12
                            or (
                                abs(state[0] - best[0]) <= 1.0e-12
                                and state[1] < best[1]
                            )
                        ):
                            best = state
                if not expanded:
                    break
                expanded.sort(
                    key=lambda s: s[0] - 0.0015 * s[1],
                    reverse=True,
                )
                beam = expanded[:44]
            if best is not None and best[4] >= 0:
                target = selected[best[4]]

        next_cell = self.step_toward(
            pos, opp, target, my_dist, gifts, opp_next
        )
        self.prev_pos = pos
        self.prev_desired = next_cell
        self.target = target
        return self.direction(pos, next_cell)

    def fallback(self, pos, opp, gifts):
        valid = [v for v in self.neighbors[pos] if v != opp]
        if not valid:
            return "STAY"
        adjacent_gifts = [v for v in valid if v in gifts]
        if adjacent_gifts:
            return self.direction(
                pos, max(adjacent_gifts, key=lambda v: gifts[v])
            )
        cx = self.center % self.w
        cy = self.center // self.w
        destination = min(
            valid,
            key=lambda v: (
                abs(v % self.w - cx) + abs(v // self.w - cy),
                self.visits[v],
            ),
        )
        return self.direction(pos, destination)


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 1

    sock = socket.create_connection(("localhost", 7474))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.sendall(name.encode("ascii") + b"\n")
    reader = sock.makefile("rb")
    game = None
    game_number = 0

    try:
        while True:
            raw = reader.readline()
            if not raw:
                break
            line = raw.decode("ascii").rstrip("\n")
            parts = line.split()
            if not parts:
                continue

            if parts[0] == "GAME":
                game_number = int(parts[1])
                width = int(parts[2])
                height = int(parts[3])
                side = parts[4]
                rows = [""] * height
                for _ in range(height):
                    row_line = reader.readline()
                    if not row_line:
                        return 0
                    row_parts = row_line.decode("ascii").rstrip("\n").split()
                    rows[int(row_parts[1])] = row_parts[2]
                game = Game(game_number, width, height, side, rows)

            elif parts[0] == "TURN" and game is not None:
                turn = int(parts[1])
                x = int(parts[2])
                y = int(parts[3])
                ox = int(parts[4])
                oy = int(parts[5])
                score = int(parts[6])
                oscore = int(parts[7])
                count = int(parts[8])
                pos = y * game.w + x
                opp = oy * game.w + ox
                gifts = {}
                for i in range(count):
                    base = 9 + 3 * i
                    gx = int(parts[base])
                    gy = int(parts[base + 1])
                    value = int(parts[base + 2])
                    gifts[gy * game.w + gx] = value
                try:
                    direction = game.decide(
                        turn, pos, opp, score, oscore, gifts
                    )
                except Exception:
                    try:
                        direction = game.fallback(pos, opp, gifts)
                    except Exception:
                        direction = "STAY"
                message = (
                    "MOVE %d %d %s\n"
                    % (game_number, turn, direction)
                ).encode("ascii")
                sock.sendall(message)

            elif parts[0] == "TOURNAMENT_END":
                break
    finally:
        reader.close()
        sock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
