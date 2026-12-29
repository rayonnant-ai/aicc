# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
import os
import sys
import socket
import threading
import queue
import time

# bot author: Claude

class WhiteoutBot:
    def __init__(self):
        self.sock = None
        self.q = queue.Queue()
        self.W = 0
        self.H = 0
        self.side = ''
        self.my_bits = 0
        self.opp_bits = 0
        self.height = []
        self.my_successful_cols = []
        self.opp_known_cols = []
        self.hidden_options = []
        self.move_order = []
        self.lines = []
        self.win_masks = []
        self.last_drop_col = -1
        self.time_left = 20000

    def bit_pos(self, r, c):
        return c * self.H + r

    def precompute(self):
        self.lines = []
        self.win_masks = [[] for _ in range(self.W * self.H)]
        for r in range(self.H):
            for c in range(self.W):
                if c + 3 < self.W:
                    mask = 0
                    for k in range(4):
                        mask |= 1 << self.bit_pos(r, c + k)
                    self.lines.append(mask)
                    for k in range(4):
                        self.win_masks[self.bit_pos(r, c + k)].append(mask)
                if r + 3 < self.H:
                    mask = 0
                    for k in range(4):
                        mask |= 1 << self.bit_pos(r + k, c)
                    self.lines.append(mask)
                    for k in range(4):
                        self.win_masks[self.bit_pos(r + k, c)].append(mask)
                if c + 3 < self.W and r + 3 < self.H:
                    mask = 0
                    for k in range(4):
                        mask |= 1 << self.bit_pos(r + k, c + k)
                    self.lines.append(mask)
                    for k in range(4):
                        self.win_masks[self.bit_pos(r + k, c + k)].append(mask)
                if c + 3 < self.W and r - 3 >= 0:
                    mask = 0
                    for k in range(4):
                        mask |= 1 << self.bit_pos(r - k, c + k)
                    self.lines.append(mask)
                    for k in range(4):
                        self.win_masks[self.bit_pos(r - k, c + k)].append(mask)

    def is_win(self, bits, pos):
        for mask in self.win_masks[pos]:
            if bits & mask == mask:
                return True
        return False

    def evaluate(self, my_bits, opp_bits):
        score = 0
        for mask in self.lines:
            myc = (my_bits & mask).bit_count()
            if myc:
                oppc = (opp_bits & mask).bit_count()
                if oppc:
                    continue
                if myc == 1:
                    score += 1
                elif myc == 2:
                    score += 10
                elif myc == 3:
                    score += 100
            else:
                oppc = (opp_bits & mask).bit_count()
                if oppc == 1:
                    score -= 1
                elif oppc == 2:
                    score -= 10
                elif oppc == 3:
                    score -= 100
        return score

    def negamax(self, my_bits, opp_bits, height, depth, alpha, beta, tt):
        key = (my_bits, opp_bits, depth)
        if key in tt:
            return tt[key]
        if all(h == self.H for h in height):
            return 0
        if depth == 0:
            return self.evaluate(my_bits, opp_bits)
        best = -10**9
        for c in self.move_order:
            if height[c] >= self.H:
                continue
            h = height[c]
            pos = self.bit_pos(h, c)
            new_my = my_bits | (1 << pos)
            if self.is_win(new_my, pos):
                best = 10**6
                break
            height[c] += 1
            val = -self.negamax(opp_bits, new_my, height, depth - 1, -beta, -alpha, tt)
            height[c] -= 1
            if val > best:
                best = val
                if val > alpha:
                    alpha = val
                    if alpha >= beta:
                        break
        tt[key] = best
        return best

    def replay_get_row(self, col):
        sim_height = [0] * self.W
        my_idx = 0
        opp_idx = 0
        ply = 1
        while True:
            is_a = (ply % 2 == 1)
            if is_a:
                if self.side == 'A':
                    if my_idx < len(self.my_successful_cols):
                        c = self.my_successful_cols[my_idx]
                        my_idx += 1
                        sim_height[c] += 1
                    else:
                        return sim_height[col]
                else:
                    if opp_idx < len(self.opp_known_cols):
                        c = self.opp_known_cols[opp_idx]
                        opp_idx += 1
                        sim_height[c] += 1
                    else:
                        return sim_height[col]
            else:
                if self.side == 'B':
                    if my_idx < len(self.my_successful_cols):
                        c = self.my_successful_cols[my_idx]
                        my_idx += 1
                        sim_height[c] += 1
                    else:
                        return sim_height[col]
                else:
                    if opp_idx < len(self.opp_known_cols):
                        c = self.opp_known_cols[opp_idx]
                        opp_idx += 1
                        sim_height[c] += 1
                    else:
                        return sim_height[col]
            ply += 1

    def choose_move(self):
        valid = [c for c in range(self.W) if self.height[c] < self.H]
        if not valid:
            return 0
        if len(valid) == 1:
            return valid[0]

        for c in valid:
            h = self.height[c]
            pos = self.bit_pos(h, c)
            if self.is_win(self.my_bits | (1 << pos), pos):
                return c

        safe = []
        for c in valid:
            h = self.height[c]
            pos = self.bit_pos(h, c)
            height2 = list(self.height)
            height2[c] += 1
            bad = False
            for c2 in range(self.W):
                if height2[c2] < self.H:
                    pos2 = self.bit_pos(height2[c2], c2)
                    if self.is_win(self.opp_bits | (1 << pos2), pos2):
                        bad = True
                        break
            if not bad:
                safe.append(c)
        candidates = safe if safe else valid

        empty = self.W * self.H - (self.my_bits.bit_count() + self.opp_bits.bit_count())
        moves_left = empty // 2 + 1
        budget = min(self.time_left / max(1, moves_left), 400) / 1000.0
        start = time.perf_counter()
        base_scores = {}
        best_move = candidates[0]

        for depth in range(1, 20):
            best_score = -10**9
            best_c = candidates[0]
            for c in candidates:
                h = self.height[c]
                pos = self.bit_pos(h, c)
                new_my = self.my_bits | (1 << pos)
                height2 = list(self.height)
                height2[c] += 1
                tt = {}
                score = -self.negamax(self.opp_bits, new_my, height2, depth - 1, -10**9, 10**9, tt)
                base_scores[c] = score
                if score > best_score:
                    best_score = score
                    best_c = c
            best_move = best_c
            if time.perf_counter() - start > budget * 0.5:
                break

        top = sorted(candidates, key=lambda c: base_scores.get(c, -10**9), reverse=True)[:3]
        best_final = best_move
        best_final_score = -10**9

        for c in top:
            worst = 10**9
            if not self.hidden_options:
                h = self.height[c]
                pos = self.bit_pos(h, c)
                new_my = self.my_bits | (1 << pos)
                if self.is_win(new_my, pos):
                    worst = 10**6
                else:
                    height2 = list(self.height)
                    height2[c] += 1
                    bad = False
                    for c2 in range(self.W):
                        if height2[c2] < self.H:
                            pos2 = self.bit_pos(height2[c2], c2)
                            if self.is_win(self.opp_bits | (1 << pos2), pos2):
                                bad = True
                                break
                    if bad:
                        worst = -10**6
                    else:
                        tt = {}
                        worst = -self.negamax(self.opp_bits, new_my, height2, 3, -10**9, 10**9, tt)
            else:
                for hidden_pos in self.hidden_options:
                    true_opp = self.opp_bits | (1 << hidden_pos)
                    h = self.height[c]
                    hidden_r = hidden_pos % self.H
                    hidden_c = hidden_pos // self.H
                    if c == hidden_c and h == hidden_r:
                        my_row = h + 1
                        if my_row >= self.H:
                            worst = -10**9
                            break
                        my_pos = self.bit_pos(my_row, c)
                        height2 = list(self.height)
                        height2[c] += 2
                    else:
                        my_row = h
                        my_pos = self.bit_pos(my_row, c)
                        height2 = list(self.height)
                        height2[c] += 1

                    new_my = self.my_bits | (1 << my_pos)
                    if self.is_win(new_my, my_pos):
                        score = 10**6
                    else:
                        bad = False
                        for c2 in range(self.W):
                            if height2[c2] < self.H:
                                pos2 = self.bit_pos(height2[c2], c2)
                                if self.is_win(true_opp | (1 << pos2), pos2):
                                    bad = True
                                    break
                        if bad:
                            score = -10**6
                        else:
                            tt = {}
                            score = -self.negamax(true_opp, new_my, height2, 3, -10**9, 10**9, tt)
                    if score < worst:
                        worst = score
                    if worst <= -10**6:
                        break
            if worst > best_final_score:
                best_final_score = worst
                best_final = c
        return best_final

    def handle_turn(self, opp_col_str):
        if opp_col_str != '-':
            col = int(opp_col_str)
            row = self.replay_get_row(col)
            pos = self.bit_pos(row, col)
            if not (self.opp_bits >> pos) & 1:
                self.opp_bits |= (1 << pos)
                self.height[col] += 1
                self.opp_known_cols.append(col)

        self.hidden_options = []
        for c in range(self.W):
            h = self.height[c]
            if h < self.H:
                self.hidden_options.append(self.bit_pos(h, c))

        move = self.choose_move()
        self.last_drop_col = move
        self.send(f'DROP {move}')

    def handle_landed(self, r):
        c = self.last_drop_col
        h = self.height[c]
        pos = self.bit_pos(r, c)
        self.my_bits |= (1 << pos)
        self.my_successful_cols.append(c)
        if r == h:
            self.height[c] += 1
        elif r == h + 1:
            hidden_pos = self.bit_pos(h, c)
            if not (self.opp_bits >> hidden_pos) & 1:
                self.opp_bits |= (1 << hidden_pos)
                self.height[c] += 1
                self.opp_known_cols.append(c)
            self.height[c] += 1
        else:
            self.height[c] = r + 1

    def handle_full(self):
        c = self.last_drop_col
        h = self.height[c]
        if h < self.H:
            hidden_pos = self.bit_pos(h, c)
            if not (self.opp_bits >> hidden_pos) & 1:
                self.opp_bits |= (1 << hidden_pos)
                self.height[c] += 1
                self.opp_known_cols.append(c)
        move = self.choose_move()
        self.last_drop_col = move
        self.send(f'DROP {move}')

    def send(self, msg):
        self.sock.sendall((msg + '\n').encode('ascii'))

    def reader(self):
        buf = b''
        while True:
            try:
                data = self.sock.recv(4096)
                if not data:
                    break
                buf += data
                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    self.q.put(line.decode('ascii'))
            except Exception:
                break

    def run(self):
        botname = os.environ.get('BOTNAME', '')
        if not botname:
            sys.exit(1)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect(('localhost', 7474))
        self.sock.sendall((botname + '\n').encode('ascii'))
        t = threading.Thread(target=self.reader, daemon=True)
        t.start()
        while True:
            msg = self.q.get()
            if msg.startswith('GAME'):
                parts = msg.split()
                self.W = int(parts[2])
                self.H = int(parts[3])
                self.side = parts[4]
                self.my_bits = 0
                self.opp_bits = 0
                self.height = [0] * self.W
                self.my_successful_cols = []
                self.opp_known_cols = []
                self.hidden_options = []
                self.move_order = sorted(range(self.W), key=lambda c: abs(c - (self.W - 1) / 2))
                self.precompute()
            elif msg.startswith('TURN'):
                parts = msg.split()
                self.time_left = int(parts[2])
                self.handle_turn(parts[1])
            elif msg.startswith('LANDED'):
                r = int(msg.split()[1])
                self.handle_landed(r)
            elif msg.startswith('FULL'):
                self.handle_full()
            elif msg.startswith('RESULT'):
                for _ in range(self.H):
                    self.q.get()
            elif msg == 'TOURNAMENT_END':
                break

if __name__ == '__main__':
    bot = WhiteoutBot()
    bot.run()
