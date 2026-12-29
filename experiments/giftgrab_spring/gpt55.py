# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI o3
import math
import os
import socket
import string
import sys

HOST = "localhost"
PORT = 7474

INF = 10000
DISCOUNT_BASE = 0.94
MAX_DISCOUNT = 800
DISCOUNT = [DISCOUNT_BASE ** i for i in range(MAX_DISCOUNT)]

ACTIONS = ("N", "E", "S", "W", "STAY")
ACTION_INDEX = {a: i for i, a in enumerate(ACTIONS)}
DELTAS = {
    "N": (0, -1),
    "E": (1, 0),
    "S": (0, 1),
    "W": (-1, 0),
}

POTENTIAL_WEIGHT = 0.72
OWN_SCORE_WEIGHT = 0.030
OWN_POTENTIAL_WEIGHT = 0.030
CONTROL_DIFF_WEIGHT = 0.035
CONTROL_OWN_WEIGHT = 0.004
FUTURE_HORIZON = 72


def discount(d):
    if d < 0:
        return 0.0
    if d < MAX_DISCOUNT:
        return DISCOUNT[d]
    return DISCOUNT_BASE ** d


def clamp(x, lo, hi):
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def race_contrib(value, dm, do, turns_left):
    can_m = dm < INF and dm <= turns_left
    can_o = do < INF and do <= turns_left
    if not can_m and not can_o:
        return 0.0
    if can_m and not can_o:
        return value * discount(dm)
    if can_o and not can_m:
        return -value * discount(do)
    if dm == do:
        return 0.0
    margin = do - dm
    factor = margin / (abs(margin) + 0.75)
    return value * discount(min(dm, do)) * factor


class Board:
    __slots__ = (
        "w",
        "h",
        "n",
        "rows",
        "floor",
        "floor_indices",
        "neighbors",
        "move_targets",
        "mirror_idx",
        "dist",
        "central",
    )

    def __init__(self, w, h, rows):
        self.w = w
        self.h = h
        self.n = w * h
        self.rows = tuple(rows)
        self.floor = [False] * self.n
        floors = []
        for y, row in enumerate(rows):
            base = y * w
            for x, ch in enumerate(row):
                if ch == ".":
                    idx = base + x
                    self.floor[idx] = True
                    floors.append(idx)
        self.floor_indices = floors

        self.neighbors = [[] for _ in range(self.n)]
        self.move_targets = {}
        for dname, (dx, dy) in DELTAS.items():
            arr = [-1] * self.n
            for idx in floors:
                x = idx % w
                y = idx // w
                nx = x + dx
                ny = y + dy
                if 0 <= nx < w and 0 <= ny < h:
                    ni = ny * w + nx
                    if self.floor[ni]:
                        arr[idx] = ni
                        self.neighbors[idx].append(ni)
            self.move_targets[dname] = arr
        self.move_targets["STAY"] = list(range(self.n))

        self.mirror_idx = [0] * self.n
        for idx in range(self.n):
            x = idx % w
            y = idx // w
            self.mirror_idx[idx] = (h - 1 - y) * w + (w - 1 - x)

        self.dist = self._compute_distances()
        self.central = self._compute_centrality()

    def _compute_distances(self):
        dist = []
        infrow = [INF] * self.n
        for src in range(self.n):
            if not self.floor[src]:
                dist.append(infrow)
                continue
            d = [INF] * self.n
            d[src] = 0
            q = [src]
            head = 0
            while head < len(q):
                u = q[head]
                head += 1
                nd = d[u] + 1
                for v in self.neighbors[u]:
                    if d[v] == INF:
                        d[v] = nd
                        q.append(v)
            dist.append(d)
        return dist

    def _compute_centrality(self):
        central = [0.0] * self.n
        floors = self.floor_indices
        if not floors:
            return central
        avgs = {}
        max_avg = 0.0
        inv_count = 1.0 / len(floors)
        for idx in floors:
            row = self.dist[idx]
            total = 0
            for j in floors:
                total += row[j]
            avg = total * inv_count
            avgs[idx] = avg
            if avg > max_avg:
                max_avg = avg
        for idx, avg in avgs.items():
            central[idx] = max_avg - avg
        return central

    def legal_actions(self, pos, opp):
        out = []
        for a in ACTIONS:
            if a == "STAY":
                out.append(a)
            else:
                tgt = self.move_targets[a][pos]
                if tgt >= 0 and tgt != opp:
                    out.append(a)
        return out


class BoardMemory:
    __slots__ = ("schedule", "initial")

    def __init__(self):
        self.schedule = {}
        self.initial = {}

    def record_initial(self, idx, value, board):
        self.initial[idx] = value
        self.initial[board.mirror_idx[idx]] = value

    def record_spawn(self, turn, idx, value, board):
        d = self.schedule.get(turn)
        if d is None:
            d = {}
            self.schedule[turn] = d
        d[idx] = value
        d[board.mirror_idx[idx]] = value

    def future_items(self, current_turn):
        items = []
        end = min(150, current_turn + FUTURE_HORIZON)
        sched = self.schedule
        for turn in range(current_turn + 1, end + 1):
            d = sched.get(turn)
            if not d:
                continue
            wait = turn - current_turn
            weight = 0.68 * (0.985 ** wait)
            for idx, value in d.items():
                items.append((turn, idx, value, weight))
        return items


class Game:
    __slots__ = (
        "number",
        "side",
        "board",
        "memory",
        "prev_gifts",
        "prev_my_pos",
        "seed",
    )

    def __init__(self, number, side, board, memory, bot_seed):
        self.number = number
        self.side = side
        self.board = board
        self.memory = memory
        self.prev_gifts = None
        self.prev_my_pos = None
        self.seed = (bot_seed ^ (number * 1000003) ^ (17 if side == "A" else 7919)) & 0xFFFFFFFF

    def observe_gifts(self, turn, gifts):
        if self.prev_gifts is None:
            for idx, value in gifts.items():
                self.memory.record_initial(idx, value, self.board)
        else:
            prev = self.prev_gifts
            for idx, value in gifts.items():
                if idx not in prev:
                    self.memory.record_spawn(turn, idx, value, self.board)

    def noise(self, action, turn, pos):
        x = (self.seed ^ ((turn + 1) * 2654435761) ^ ((pos + 3) * 2246822519)
             ^ ((ACTION_INDEX[action] + 11) * 3266489917)) & 0xFFFFFFFF
        x ^= (x >> 16)
        x = (x * 0x7FEB352D) & 0xFFFFFFFF
        x ^= (x >> 15)
        return (x & 0xFFFF) / 65535.0

    def intention(self, pos, opp, action):
        if action == "STAY":
            return pos, False
        tgt = self.board.move_targets[action][pos]
        if tgt < 0 or tgt == opp:
            return pos, False
        return tgt, True

    def simulate(self, me, opp, my_action, opp_action, gifts):
        mt, mmove = self.intention(me, opp, my_action)
        ot, omove = self.intention(opp, me, opp_action)

        if mmove and omove and mt == ot:
            nme = me
            nopp = opp
            mmoved = False
            omoved = False
        else:
            nme = mt if mmove else me
            nopp = ot if omove else opp
            mmoved = mmove
            omoved = omove

        my_gain = 0
        opp_gain = 0
        new_gifts = gifts

        if mmoved and nme in gifts:
            if new_gifts is gifts:
                new_gifts = dict(gifts)
            my_gain = new_gifts.pop(nme, 0)

        if omoved and nopp in new_gifts:
            if new_gifts is gifts:
                new_gifts = dict(gifts)
            opp_gain = new_gifts.pop(nopp, 0)

        return nme, nopp, my_gain, opp_gain, new_gifts

    def evaluate(self, pos, opp, score_diff, my_score_abs, gifts, state_turn, future_items):
        board = self.board
        if state_turn > 150:
            return score_diff + OWN_SCORE_WEIGHT * my_score_abs

        turns_left = 151 - state_turn
        if turns_left <= 0:
            return score_diff + OWN_SCORE_WEIGHT * my_score_abs

        dpos = board.dist[pos]
        dopp = board.dist[opp]
        pot = 0.0
        own_pot = 0.0

        for idx, value in gifts.items():
            dm = dpos[idx]
            do = dopp[idx]
            pot += race_contrib(value, dm, do, turns_left)
            if dm <= turns_left:
                own_pot += value * discount(dm)

        for avail, idx, value, weight in future_items:
            if avail > 150:
                continue
            mir = board.mirror_idx[idx]
            dm0 = dpos[idx]
            do0 = dopp[idx]

            if avail <= state_turn:
                if idx == pos or idx == opp or mir == pos or mir == opp:
                    continue
                if idx in gifts or mir in gifts:
                    continue
                dm = dm0
                do = do0
            else:
                if idx in gifts:
                    continue
                wait = avail - state_turn
                need = wait + 1
                dm = max(dm0, need) if dm0 < INF else INF
                do = max(do0, need) if do0 < INF else INF
                pot += weight * 0.12 * race_contrib(value, dm0, do0, turns_left)

            pot += weight * race_contrib(value, dm, do, turns_left)
            if dm <= turns_left:
                own_pot += weight * value * discount(dm)

        val = score_diff
        val += POTENTIAL_WEIGHT * pot
        val += OWN_SCORE_WEIGHT * my_score_abs
        val += OWN_POTENTIAL_WEIGHT * own_pot
        val += CONTROL_DIFF_WEIGHT * (board.central[pos] - board.central[opp])
        val += CONTROL_OWN_WEIGHT * board.central[pos]
        return val

    def choose_move(self, turn, me, opp, score, oscore, gifts):
        self.observe_gifts(turn, gifts)

        board = self.board
        my_actions = board.legal_actions(me, opp)
        opp_actions = board.legal_actions(opp, me)
        future_items = self.memory.future_items(turn)
        base_diff = score - oscore

        if base_diff >= 0:
            risk = 0.35 + 0.25 * (turn / 150.0) + min(base_diff, 20) * 0.005
        else:
            risk = 0.30 - min(-base_diff, 20) * 0.006
        risk = clamp(risk, 0.12, 0.78)

        best_action = "STAY"
        best_score = -1.0e100

        for action in my_actions:
            vals = []
            immediate_gain_for_tie = 0
            target = board.move_targets[action][me] if action != "STAY" else me
            if target < 0 or target == opp:
                target = me

            for oa in opp_actions:
                nme, nopp, gain, ogain, ngifts = self.simulate(me, opp, action, oa, gifts)
                if gain > immediate_gain_for_tie:
                    immediate_gain_for_tie = gain
                val = self.evaluate(
                    nme,
                    nopp,
                    base_diff + gain - ogain,
                    score + gain,
                    ngifts,
                    turn + 1,
                    future_items,
                )
                vals.append(val)

            worst = min(vals)
            best = max(vals)

            beta = 0.45
            m = worst
            wsum = 0.0
            vsum = 0.0
            for v in vals:
                wt = math.exp(-beta * (v - m))
                wsum += wt
                vsum += wt * v
            soft = vsum / wsum if wsum else worst

            gamble = 0.0
            if base_diff < 0 and turn > 95:
                gamble = clamp((-base_diff) / 35.0 + (turn - 95) / 90.0, 0.0, 0.38)

            action_score = risk * worst + (1.0 - risk - gamble) * soft + gamble * best

            if action != "STAY":
                action_score += 0.00015
            if immediate_gain_for_tie:
                action_score += 0.00025 * immediate_gain_for_tie
            if self.prev_my_pos is not None and target == self.prev_my_pos and target not in gifts:
                action_score -= 0.010
            action_score += self.noise(action, turn, me) * 0.000001

            if action_score > best_score:
                best_score = action_score
                best_action = action

        self.prev_gifts = gifts
        self.prev_my_pos = me
        return best_action


def parse_turn(line, board):
    parts = line.split(" ")
    turn = int(parts[1])
    x = int(parts[2])
    y = int(parts[3])
    ox = int(parts[4])
    oy = int(parts[5])
    score = int(parts[6])
    oscore = int(parts[7])
    n = int(parts[8])
    gifts = {}
    p = 9
    w = board.w
    for _ in range(n):
        gx = int(parts[p])
        gy = int(parts[p + 1])
        gv = int(parts[p + 2])
        gifts[gy * w + gx] = gv
        p += 3
    return turn, y * w + x, oy * w + ox, score, oscore, gifts


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    allowed = set(string.ascii_letters + string.digits + "_-")
    if len(name) > 32 or any(c not in allowed for c in name):
        sys.exit(1)

    bot_seed = 0
    for i, ch in enumerate(name):
        bot_seed = (bot_seed * 131 + (i + 1) * ord(ch)) & 0xFFFFFFFF

    try:
        sock = socket.create_connection((HOST, PORT))
    except OSError:
        sys.exit(1)

    try:
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass

        sock.sendall(name.encode("ascii") + b"\n")
        reader = sock.makefile("rb")

        board_cache = {}
        memory_cache = {}
        game = None

        while True:
            raw = reader.readline()
            if not raw:
                break
            if raw.endswith(b"\n"):
                raw = raw[:-1]
            line = raw.decode("ascii")

            if not line:
                continue

            if line.startswith("GAME "):
                parts = line.split(" ")
                gnum = int(parts[1])
                w = int(parts[2])
                h = int(parts[3])
                side = parts[4]
                rows = []
                for _ in range(h):
                    rraw = reader.readline()
                    if not rraw:
                        return
                    if rraw.endswith(b"\n"):
                        rraw = rraw[:-1]
                    rline = rraw.decode("ascii")
                    rparts = rline.split(" ", 2)
                    rows.append(rparts[2])

                key = (w, h, tuple(rows))
                board = board_cache.get(key)
                if board is None:
                    board = Board(w, h, rows)
                    board_cache[key] = board
                memory = memory_cache.get(key)
                if memory is None:
                    memory = BoardMemory()
                    memory_cache[key] = memory
                game = Game(gnum, side, board, memory, bot_seed)

            elif line.startswith("TURN "):
                if game is None:
                    continue
                turn, me, opp, score, oscore, gifts = parse_turn(line, game.board)
                move = game.choose_move(turn, me, opp, score, oscore, gifts)
                msg = f"MOVE {game.number} {turn} {move}\n".encode("ascii")
                try:
                    sock.sendall(msg)
                except OSError:
                    break

            elif line.startswith("RESULT "):
                game = None

            elif line == "TOURNAMENT_END":
                break

    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
