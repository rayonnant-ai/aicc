# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: Qwen3.5
import os
import sys
import socket
import time
import math

HOST = "localhost"
PORT = 7474

DIRS = (
    ("N", 0, -1),
    ("E", 1, 0),
    ("S", 0, 1),
    ("W", -1, 0),
)

PROB_SCALE = 0.18
VIRTUAL_FACTOR = 0.65
GOAL_BONUS = 0.03
CONTINUE_BONUS = 0.012
FAILED_TARGET_PENALTY = 0.35
MOVE_BIAS = 0.006


class BoardKnowledge:
    def __init__(self):
        # turn -> {pair_key: value}
        self.spawns = {}

    def record_spawn(self, turn, idx, value, mirror):
        m = mirror[idx]
        key = idx if idx <= m else m
        d = self.spawns.setdefault(turn, {})
        if key not in d:
            d[key] = value

    def pairs_at(self, turn, mirror):
        d = self.spawns.get(turn)
        if not d:
            return []
        out = []
        for key, value in d.items():
            out.append((key, mirror[key], value))
        return out


class Game:
    def __init__(self, number, W, H, side, rows, knowledge):
        self.number = number
        self.W = W
        self.H = H
        self.side = side
        self.N = W * H
        self.rows = tuple(rows)

        self.walls = [False] * self.N
        for y, row in enumerate(self.rows):
            base = y * W
            for x, ch in enumerate(row):
                if ch == "#":
                    self.walls[base + x] = True

        self.mirror = [0] * self.N
        for y in range(H):
            my = H - 1 - y
            base = y * W
            mbase = my * W
            for x in range(W):
                self.mirror[base + x] = mbase + (W - 1 - x)

        self.neighbors = [[] for _ in range(self.N)]
        for y in range(H):
            for x in range(W):
                idx = y * W + x
                if self.walls[idx]:
                    continue
                if y > 0:
                    nidx = idx - W
                    if not self.walls[nidx]:
                        self.neighbors[idx].append(nidx)
                if y + 1 < H:
                    nidx = idx + W
                    if not self.walls[nidx]:
                        self.neighbors[idx].append(nidx)
                if x > 0:
                    nidx = idx - 1
                    if not self.walls[nidx]:
                        self.neighbors[idx].append(nidx)
                if x + 1 < W:
                    nidx = idx + 1
                    if not self.walls[nidx]:
                        self.neighbors[idx].append(nidx)

        self.key = (W, H, self.rows)
        self.kb = knowledge.setdefault(self.key, BoardKnowledge())

        self.prev_gifts = None
        self.last_dir = None
        self.last_target = None
        self.last_failed_target = None


def bfs(start, neighbors, n):
    dist = [-1] * n
    if start < 0 or start >= n:
        return dist
    dist[start] = 0
    q = [start]
    head = 0
    while head < len(q):
        v = q[head]
        head += 1
        nd = dist[v] + 1
        for nb in neighbors[v]:
            if dist[nb] == -1:
                dist[nb] = nd
                q.append(nb)
    return dist


def gift_contribution(value, dm, do, turns_left):
    if dm < 0:
        dm = turns_left + 1000
    if do < 0:
        do = turns_left + 1000

    if dm > turns_left and do > turns_left:
        return 0.0

    if dm <= turns_left:
        my_factor = 1.0 / (dm + 1)
    else:
        my_factor = 0.0

    if do <= turns_left:
        opp_factor = 1.0 / (do + 1)
    else:
        opp_factor = 0.0

    if dm > turns_left:
        prob = 0.0
    elif do > turns_left:
        prob = 1.0
    else:
        prob = 0.5 + PROB_SCALE * (do - dm)
        if prob < 0.05:
            prob = 0.05
        elif prob > 0.95:
            prob = 0.95

    return value * (prob * my_factor - (1.0 - prob) * opp_factor)


def evaluate_future(
    gift_items,
    gifts_dict,
    my_final,
    opp_final,
    my_moved,
    opp_moved,
    dme,
    dop,
    turns_left,
    expected_pairs,
):
    total = 0.0

    for pos, value in gift_items:
        if my_moved and pos == my_final:
            continue
        if opp_moved and pos == opp_final:
            continue
        total += gift_contribution(value, dme[pos], dop[pos], turns_left)

    if expected_pairs:
        for a, b, value in expected_pairs:
            if a == b:
                cells = (a,)
            else:
                cells = (a, b)

            blocked = False
            for p in cells:
                if my_final == p or opp_final == p or p in gifts_dict:
                    blocked = True
                    break
            if blocked:
                continue

            for p in cells:
                total += VIRTUAL_FACTOR * gift_contribution(value, dme[p], dop[p], turns_left)

    return total


def aggregate_values(values, risk_weight):
    if not values:
        return 0.0

    mn = min(values)
    mx = max(values)
    if mx - mn < 1e-9:
        return mn

    temp = max(2.0, (mx - mn) * 0.25)
    weights = []
    for v in values:
        weights.append(math.exp(-(v - mn) / temp) + 0.05)

    s = sum(weights)
    if s <= 0.0:
        return mn

    expected = sum(w * v for w, v in zip(weights, values)) / s
    return (1.0 - risk_weight) * expected + risk_weight * mn


def choose_move(game, turn, my_pos, opp_pos, gifts, score, oscore):
    W = game.W
    H = game.H
    N = game.N
    walls = game.walls
    neighbors = game.neighbors

    gift_items = list(gifts.items())
    turns_left = 150 - turn

    my_actions = [("STAY", my_pos, False)]
    x = my_pos % W
    y = my_pos // W
    for dname, dx, dy in DIRS:
        nx = x + dx
        ny = y + dy
        if 0 <= nx < W and 0 <= ny < H:
            nidx = ny * W + nx
            if not walls[nidx] and nidx != opp_pos:
                my_actions.append((dname, nidx, True))

    opp_actions = [("STAY", opp_pos, False)]
    ox = opp_pos % W
    oy = opp_pos // W
    for dname, dx, dy in DIRS:
        nx = ox + dx
        ny = oy + dy
        if 0 <= nx < W and 0 <= ny < H:
            nidx = ny * W + nx
            if not walls[nidx] and nidx != my_pos:
                opp_actions.append((dname, nidx, True))

    my_positions = {target for _, target, _ in my_actions}
    opp_positions = {target for _, target, _ in opp_actions}

    dist_me = {p: bfs(p, neighbors, N) for p in my_positions}
    dist_opp = {p: bfs(p, neighbors, N) for p in opp_positions}

    expected_pairs = game.kb.pairs_at(turn + 1, game.mirror) if turn < 150 else []

    goal = None
    if gift_items:
        dcur = dist_me.get(my_pos)
        ocur = dist_opp.get(opp_pos)
        if dcur is not None and ocur is not None:
            best_goal_score = -1e100
            for pos, value in gift_items:
                dm = dcur[pos]
                do = ocur[pos]
                if dm < 0 or dm > turns_left:
                    continue
                if do < 0 or do > turns_left:
                    prob = 1.0
                else:
                    prob = 0.5 + PROB_SCALE * (do - dm)
                    if prob < 0.05:
                        prob = 0.05
                    elif prob > 0.95:
                        prob = 0.95
                goal_score = value * prob / (dm + 1)
                if goal_score > best_goal_score:
                    best_goal_score = goal_score
                    goal = pos

    lead = score - oscore
    if lead > 0:
        risk_weight = 0.45 if turns_left < 40 else 0.35
    elif lead < 0:
        risk_weight = 0.20
    else:
        risk_weight = 0.35

    best_value = -1e100
    best_action = my_actions[0]

    for ma in my_actions:
        m_dir, m_target, m_moving = ma
        values = []

        for oa in opp_actions:
            o_dir, o_target, o_moving = oa

            my_final = m_target
            opp_final = o_target
            my_moved = m_moving
            opp_moved = o_moving

            if my_moved and opp_moved and my_final == opp_final:
                my_final = my_pos
                opp_final = opp_pos
                my_moved = False
                opp_moved = False

            my_gain = 0
            opp_gain = 0
            if my_moved:
                gv = gifts.get(my_final)
                if gv:
                    my_gain = gv
            if opp_moved:
                gv = gifts.get(opp_final)
                if gv:
                    opp_gain = gv

            val = float(my_gain - opp_gain)
            dme = dist_me[my_final]
            dop = dist_opp[opp_final]
            val += evaluate_future(
                gift_items,
                gifts,
                my_final,
                opp_final,
                my_moved,
                opp_moved,
                dme,
                dop,
                turns_left,
                expected_pairs,
            )
            values.append(val)

        agg = aggregate_values(values, risk_weight)

        if m_moving:
            agg += MOVE_BIAS
            if game.last_failed_target is not None and m_target == game.last_failed_target:
                agg -= FAILED_TARGET_PENALTY

            if goal is not None:
                dcur_goal = dist_me[my_pos][goal]
                if dcur_goal > 0:
                    dnew_goal = dist_me[m_target][goal]
                    if dnew_goal == dcur_goal - 1:
                        agg += GOAL_BONUS

        if game.last_dir is not None and m_dir == game.last_dir:
            agg += CONTINUE_BONUS

        if agg > best_value + 1e-9:
            best_value = agg
            best_action = ma

    return best_action[0], best_action[1]


def greedy_fallback(game, my_pos, opp_pos, gifts):
    if not gifts:
        return "STAY", my_pos

    dme = bfs(my_pos, game.neighbors, game.N)
    dop = bfs(opp_pos, game.neighbors, game.N)

    best_pos = None
    best_score = -1e100

    for pos, value in gifts.items():
        dm = dme[pos]
        if dm < 0:
            continue
        do = dop[pos]
        if do < 0:
            prob = 1.0
        else:
            prob = 0.5 + PROB_SCALE * (do - dm)
            if prob < 0.05:
                prob = 0.05
            elif prob > 0.95:
                prob = 0.95
        score = value * prob / (dm + 1)
        if score > best_score:
            best_score = score
            best_pos = pos

    if best_pos is None or best_pos == my_pos:
        return "STAY", my_pos

    target_dist = dme[best_pos]
    x = my_pos % game.W
    y = my_pos // game.W

    for dname, dx, dy in DIRS:
        nx = x + dx
        ny = y + dy
        if 0 <= nx < game.W and 0 <= ny < game.H:
            nidx = ny * game.W + nx
            if (
                not game.walls[nidx]
                and nidx != opp_pos
                and dme[nidx] == target_dist - 1
            ):
                return dname, nidx

    for dname, dx, dy in DIRS:
        nx = x + dx
        ny = y + dy
        if 0 <= nx < game.W and 0 <= ny < game.H:
            nidx = ny * game.W + nx
            if not game.walls[nidx] and nidx != opp_pos:
                return dname, nidx

    return "STAY", my_pos


def main():
    botname = os.environ.get("BOTNAME", "")
    if not botname or len(botname) > 32:
        sys.exit(1)

    allowed = set(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
    )
    for ch in botname:
        if ch not in allowed:
            sys.exit(1)

    sock = None
    deadline = time.monotonic() + 8.5
    while time.monotonic() < deadline:
        try:
            sock = socket.create_connection((HOST, PORT), timeout=1.0)
            break
        except OSError:
            time.sleep(0.1)

    if sock is None:
        sys.exit(1)

    sock.settimeout(None)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass

    try:
        sock.sendall(botname.encode("ascii") + b"\n")
    except OSError:
        sys.exit(1)

    reader = sock.makefile("rb")
    knowledge = {}
    game = None

    while True:
        line = reader.readline()
        if not line:
            break

        try:
            text = line.decode("ascii").rstrip("\r\n")
        except UnicodeDecodeError:
            continue

        if not text:
            continue

        parts = text.split()
        if not parts:
            continue

        cmd = parts[0]

        if cmd == "GAME":
            try:
                gnum = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]

                rows = []
                ok = True
                for _ in range(H):
                    row_line = reader.readline()
                    if not row_line:
                        ok = False
                        break
                    rtext = row_line.decode("ascii").rstrip("\r\n")
                    rparts = rtext.split()
                    if len(rparts) >= 3:
                        rows.append(rparts[2])
                    else:
                        rows.append("")

                if not ok:
                    break

                game = Game(gnum, W, H, side, rows, knowledge)
            except Exception:
                game = None

        elif cmd == "TURN":
            if game is None:
                continue

            try:
                turn = int(parts[1])
                x = int(parts[2])
                y = int(parts[3])
                ox = int(parts[4])
                oy = int(parts[5])
                score = int(parts[6])
                oscore = int(parts[7])
                n = int(parts[8])

                gifts = {}
                idx = 9
                W = game.W
                for _ in range(n):
                    gx = int(parts[idx])
                    gy = int(parts[idx + 1])
                    gv = int(parts[idx + 2])
                    idx += 3
                    gifts[gy * W + gx] = gv

                my_pos = y * W + x
                opp_pos = oy * W + ox

                if game.prev_gifts is None:
                    game.prev_gifts = gifts.copy()
                else:
                    for pos, val in gifts.items():
                        old = game.prev_gifts.get(pos)
                        if old is None or old != val:
                            game.kb.record_spawn(turn, pos, val, game.mirror)
                    game.prev_gifts = gifts.copy()

                if game.last_target is not None:
                    if game.last_target != my_pos:
                        game.last_failed_target = game.last_target
                    else:
                        game.last_failed_target = None

                move_dir = "STAY"
                target = my_pos

                try:
                    move_dir, target = choose_move(
                        game, turn, my_pos, opp_pos, gifts, score, oscore
                    )
                except Exception:
                    try:
                        move_dir, target = greedy_fallback(game, my_pos, opp_pos, gifts)
                    except Exception:
                        move_dir = "STAY"
                        target = my_pos

                game.last_dir = move_dir
                game.last_target = target

                msg = f"MOVE {game.number} {turn} {move_dir}\n"
                sock.sendall(msg.encode("ascii"))

            except Exception:
                try:
                    if game is not None and "turn" in locals():
                        sock.sendall(
                            f"MOVE {game.number} {turn} STAY\n".encode("ascii")
                        )
                except Exception:
                    pass

        elif cmd == "RESULT":
            game = None

        elif cmd == "TOURNAMENT_END":
            break

        else:
            continue

    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
