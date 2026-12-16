# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import os
import socket
import sys
import time

WIN_BASE = 10_000_000
ROOT_WIN = WIN_BASE + 500_000
INF = 10**12


class SearchTimeout(Exception):
    pass


def has_four(bits, stride):
    for direction in (1, stride, stride - 1, stride + 1):
        x = bits & (bits >> direction)
        if x & (x >> (2 * direction)):
            return True
    return False


class Belief:
    __slots__ = ("me", "opponent", "heights", "hidden", "weight")

    def __init__(self, me, opponent, heights, hidden, weight=1.0):
        self.me = me
        self.opponent = opponent
        self.heights = heights
        self.hidden = hidden
        self.weight = weight


class Searcher:
    def __init__(self, game):
        self.game = game
        self.W = game.W
        self.H = game.H
        self.stride = game.stride
        self.windows = game.windows
        self.center_order = game.center_order
        self.center_rank = game.center_rank
        self.column_masks = game.column_masks
        self.center_values = game.center_values
        self.tt = {}
        self.nodes = 0
        self.deadline = 0.0

    def winning_columns(self, bits, heights):
        result = []
        stride = self.stride
        for c in range(self.W):
            row = heights[c]
            if row < self.H:
                bit = 1 << (c * stride + row)
                if has_four(bits | bit, stride):
                    result.append(c)
        return result

    def evaluate(self, current, other, heights):
        score = 0
        for window in self.windows:
            a = (current & window).bit_count()
            b = (other & window).bit_count()
            if b == 0:
                if a == 3:
                    score += 140
                elif a == 2:
                    score += 18
                elif a == 1:
                    score += 2
            elif a == 0:
                if b == 3:
                    score -= 140
                elif b == 2:
                    score -= 18
                elif b == 1:
                    score -= 2

        for c in range(self.W):
            mask = self.column_masks[c]
            difference = (current & mask).bit_count() - (other & mask).bit_count()
            score += int(4.0 * self.center_values[c] * difference)

        current_wins = self.winning_columns(current, heights)
        other_wins = self.winning_columns(other, heights)
        if current_wins:
            score += 100_000 * len(current_wins)
        if other_wins:
            score -= 90_000 * len(other_wins)
        return score

    def check_clock(self):
        self.nodes += 1
        if (self.nodes & 127) == 0 and time.perf_counter() >= self.deadline:
            raise SearchTimeout()

    def negamax(self, current, other, heights, depth, alpha, beta):
        self.check_clock()

        current_wins = self.winning_columns(current, heights)
        if current_wins:
            return WIN_BASE + depth

        other_wins = self.winning_columns(other, heights)
        if len(other_wins) >= 2:
            return -WIN_BASE - depth + 1

        if depth <= 0:
            return self.evaluate(current, other, heights)

        key = (current, other)
        entry = self.tt.get(key)
        original_alpha = alpha
        original_beta = beta
        tt_best = -1
        if entry is not None:
            entry_depth, entry_value, flag, tt_best = entry
            if entry_depth >= depth:
                if flag == 0:
                    return entry_value
                if flag == 1:
                    if entry_value > alpha:
                        alpha = entry_value
                elif entry_value < beta:
                    beta = entry_value
                if alpha >= beta:
                    return entry_value

        legal = [c for c in self.center_order if heights[c] < self.H]
        if not legal:
            return 0

        if len(other_wins) == 1:
            moves = [other_wins[0]]
        elif tt_best in legal:
            moves = [tt_best] + [c for c in legal if c != tt_best]
        else:
            moves = legal

        best_value = -INF
        best_move = moves[0]
        stride = self.stride

        for c in moves:
            bit = 1 << (c * stride + heights[c])
            new_heights = list(heights)
            new_heights[c] += 1
            value = -self.negamax(
                other,
                current | bit,
                tuple(new_heights),
                depth - 1,
                -beta,
                -alpha,
            )
            if value > best_value:
                best_value = value
                best_move = c
            if value > alpha:
                alpha = value
            if alpha >= beta:
                break

        if best_value <= original_alpha:
            flag = 2
        elif best_value >= original_beta:
            flag = 1
        else:
            flag = 0
        self.tt[key] = (depth, best_value, flag, best_move)
        return best_value

    def analyze(self, belief, moves, deadline, heuristic_scores):
        self.deadline = deadline
        scores = dict(heuristic_scores)
        if time.perf_counter() >= deadline:
            return scores

        order = sorted(moves, key=lambda c: self.center_rank[c])
        depth = 2
        maximum_depth = sum(self.H - row for row in belief.heights) + 1
        stride = self.stride

        while depth <= maximum_depth:
            new_scores = {}
            try:
                for c in order:
                    if time.perf_counter() >= deadline:
                        raise SearchTimeout()
                    row = belief.heights[c]
                    if row >= self.H:
                        new_scores[c] = -2 * WIN_BASE
                        continue
                    bit = 1 << (c * stride + row)
                    new_me = belief.me | bit
                    if has_four(new_me, stride):
                        new_scores[c] = ROOT_WIN
                        continue
                    new_heights = list(belief.heights)
                    new_heights[c] += 1
                    new_scores[c] = -self.negamax(
                        belief.opponent,
                        new_me,
                        tuple(new_heights),
                        depth - 1,
                        -INF,
                        INF,
                    )
            except SearchTimeout:
                break

            scores = new_scores
            order = sorted(
                moves,
                key=lambda c: (-scores[c], self.center_rank[c]),
            )

            best = max(scores.values())
            worst = min(scores.values())
            if best >= ROOT_WIN:
                break
            if depth >= 5 and best > WIN_BASE // 2:
                break
            if worst < -WIN_BASE // 2 and best < -WIN_BASE // 2:
                break
            depth += 1

        return scores


class Game:
    def __init__(self, width, height, side):
        self.W = width
        self.H = height
        self.side = side
        self.stride = height + 1
        self.full_columns = set()
        self.own_count = 0
        self.turn_deadline = 0.0

        self.center_order = sorted(
            range(width),
            key=lambda c: (abs(2 * c - (width - 1)), -c),
        )
        self.center_rank = {c: i for i, c in enumerate(self.center_order)}
        self.column_masks = []
        self.center_values = []
        for c in range(width):
            mask = 0
            for r in range(height):
                mask |= 1 << (c * self.stride + r)
            self.column_masks.append(mask)
            self.center_values.append(
                max(0.0, 3.0 - abs(c - (width - 1) / 2.0))
            )

        windows = []
        directions = ((0, 1), (1, 0), (1, 1), (1, -1))
        for r in range(height):
            for c in range(width):
                for dr, dc in directions:
                    cells = []
                    for k in range(4):
                        rr = r + dr * k
                        cc = c + dc * k
                        if not (0 <= rr < height and 0 <= cc < width):
                            break
                        cells.append(1 << (cc * self.stride + rr))
                    if len(cells) == 4:
                        mask = 0
                        for bit in cells:
                            mask |= bit
                        windows.append(mask)
        self.windows = windows

        empty_heights = tuple([0] * width)
        self.beliefs = [Belief(0, 0, empty_heights, -1, 1.0)]

    def winning_columns(self, bits, heights):
        result = []
        for c in range(self.W):
            row = heights[c]
            if row < self.H:
                bit = 1 << (c * self.stride + row)
                if has_four(bits | bit, self.stride):
                    result.append(c)
        return result

    @staticmethod
    def normalize(beliefs):
        if not beliefs:
            return beliefs
        total = sum(b.weight for b in beliefs)
        if total <= 0.0:
            weight = 1.0 / len(beliefs)
            for b in beliefs:
                b.weight = weight
        else:
            for b in beliefs:
                b.weight /= total
        return beliefs

    def make_hidden_beliefs(self, bases):
        result = []
        for base in bases:
            my_winning_before = set(
                self.winning_columns(base.me, base.heights)
            )
            for c in range(self.W):
                row = base.heights[c]
                if row >= self.H:
                    continue
                bit = 1 << (c * self.stride + row)
                new_opponent = base.opponent | bit
                if has_four(new_opponent, self.stride):
                    continue
                new_heights = list(base.heights)
                new_heights[c] += 1
                new_heights = tuple(new_heights)

                centrality = 1.0 - abs(c - (self.W - 1) / 2.0) / self.W
                raw_weight = 1.0 + 0.20 * centrality
                if c in my_winning_before:
                    raw_weight += 4.0

                my_wins_after = self.winning_columns(base.me, new_heights)
                if my_wins_after:
                    raw_weight *= 0.28

                opponent_threats = self.winning_columns(
                    new_opponent, new_heights
                )
                raw_weight += 0.35 * len(opponent_threats)

                result.append(
                    Belief(
                        base.me,
                        new_opponent,
                        new_heights,
                        c,
                        base.weight * raw_weight,
                    )
                )
        return self.normalize(result)

    def start_turn(self, revealed, milliseconds_left):
        started = time.perf_counter()

        if self.beliefs:
            if revealed == "-":
                opponent_has_moved = not (
                    self.side == "A" and self.own_count == 0
                )
                if opponent_has_moved:
                    self.beliefs = self.make_hidden_beliefs(self.beliefs)
            else:
                column = int(revealed)
                bases = [
                    b for b in self.beliefs if b.hidden == column
                ]
                self.beliefs = self.make_hidden_beliefs(bases)

        if self.beliefs:
            b = self.beliefs[0]
            occupied = (b.me | b.opponent).bit_count()
        else:
            occupied = min(self.W * self.H, 2 * self.own_count + 1)

        remaining_turns = max(1, (self.W * self.H - occupied + 1) // 2)
        usable = max(0.0, milliseconds_left - 250) / 1000.0
        budget = min(
            1.35,
            usable * 1.70 / max(6, remaining_turns),
        )
        budget = max(0.0, min(budget, usable))
        self.turn_deadline = started + budget

    def on_full(self, column):
        self.full_columns.add(column)
        self.beliefs = self.normalize([
            b for b in self.beliefs if b.heights[column] == self.H
        ])

    def on_landed(self, column, row):
        self.own_count += 1
        updated = []
        bit = 1 << (column * self.stride + row)
        for b in self.beliefs:
            if b.heights[column] != row:
                continue
            new_me = b.me | bit
            new_heights = list(b.heights)
            new_heights[column] += 1
            # If play continues, any hypothetical board in which this drop
            # would already have won is inconsistent with the next TURN.
            if not has_four(new_me, self.stride):
                updated.append(
                    Belief(
                        new_me,
                        b.opponent,
                        tuple(new_heights),
                        b.hidden,
                        b.weight,
                    )
                )
        self.beliefs = self.normalize(updated)

    def fallback_move(self):
        for c in self.center_order:
            if c not in self.full_columns:
                return c
        return 0

    def immediate_win_in_all(self, beliefs, column):
        for b in beliefs:
            row = b.heights[column]
            if row >= self.H:
                return False
            bit = 1 << (column * self.stride + row)
            if not has_four(b.me | bit, self.stride):
                return False
        return True

    def choose_move(self):
        if not self.beliefs:
            return self.fallback_move()

        beliefs = self.beliefs
        possible = [
            c for c in self.center_order
            if c not in self.full_columns
            and any(b.heights[c] < self.H for b in beliefs)
        ]
        if not possible:
            return self.fallback_move()

        safe = [
            c for c in possible
            if all(b.heights[c] < self.H for b in beliefs)
        ]
        moves = safe if safe else possible
        if len(moves) == 1:
            return moves[0]

        occupied = (beliefs[0].me | beliefs[0].opponent).bit_count()
        center = self.W // 2
        if occupied <= 1 and center in moves:
            return center

        for c in moves:
            if self.immediate_win_in_all(beliefs, c):
                return c

        searcher = Searcher(self)
        all_scores = []
        for b in beliefs:
            heuristic = {}
            for c in moves:
                row = b.heights[c]
                if row >= self.H:
                    heuristic[c] = -2 * WIN_BASE
                    continue
                bit = 1 << (c * self.stride + row)
                new_me = b.me | bit
                if has_four(new_me, self.stride):
                    heuristic[c] = ROOT_WIN
                    continue
                new_heights = list(b.heights)
                new_heights[c] += 1
                heuristic[c] = -searcher.evaluate(
                    b.opponent,
                    new_me,
                    tuple(new_heights),
                )
            all_scores.append(heuristic)

        deadline = self.turn_deadline
        indices = sorted(
            range(len(beliefs)),
            key=lambda i: -beliefs[i].weight,
        )
        for position, index in enumerate(indices):
            now = time.perf_counter()
            remaining = deadline - now
            if remaining <= 0.001:
                break
            slice_length = remaining / (len(indices) - position)
            local_deadline = min(deadline, now + slice_length)
            all_scores[index] = searcher.analyze(
                beliefs[index],
                moves,
                local_deadline,
                all_scores[index],
            )

        total_weight = sum(b.weight for b in beliefs)
        if total_weight <= 0.0:
            total_weight = float(len(beliefs))
            weights = [1.0] * len(beliefs)
        else:
            weights = [b.weight for b in beliefs]

        best_column = moves[0]
        best_metric = -INF
        for c in moves:
            values = [scores[c] for scores in all_scores]
            worst = min(values)
            average = sum(
                weights[i] * values[i] for i in range(len(values))
            ) / total_weight
            metric = 0.46 * worst + 0.54 * average
            metric -= 0.0001 * self.center_rank[c]
            if metric > best_metric:
                best_metric = metric
                best_column = c
        return best_column


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 2

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect(("localhost", 7474))
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode("ascii") + b"\n")
        incoming = sock.makefile("rb")

        def read_line():
            raw = incoming.readline()
            if not raw:
                return None
            return raw[:-1].decode("ascii")

        def consume_rows(game):
            for _ in range(game.H):
                if read_line() is None:
                    return False
            return True

        game = None
        while True:
            line = read_line()
            if line is None:
                break
            if line == "TOURNAMENT_END":
                break

            if line.startswith("GAME "):
                parts = line.split()
                game = Game(int(parts[2]), int(parts[3]), parts[4])
                continue

            if line.startswith("RESULT "):
                if game is not None and not consume_rows(game):
                    break
                continue

            if not line.startswith("TURN ") or game is None:
                continue

            parts = line.split()
            game.start_turn(parts[1], int(parts[2]))

            while True:
                column = game.choose_move()
                sock.sendall(("DROP %d\n" % column).encode("ascii"))
                answer = read_line()
                if answer is None:
                    return 0
                if answer == "FULL":
                    game.on_full(column)
                    continue
                if answer.startswith("LANDED "):
                    game.on_landed(column, int(answer.split()[1]))
                    break
                if answer.startswith("RESULT "):
                    if not consume_rows(game):
                        return 0
                    break
                if answer == "TOURNAMENT_END":
                    return 0
                break

        incoming.close()
        return 0
    except (ConnectionError, OSError):
        return 0
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
