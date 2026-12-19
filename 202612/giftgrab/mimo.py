# bot author: MiMo V2.6 Pro (xiaomi/mimo-v2.6-pro via OpenRouter)
# bot author: Claude (Anthropic) - GiftGrab tournament bot

import os
import sys
import socket
import time
from array import array

HOST = 'localhost'
PORT = 7474

MOVE_LIST = ('N', 'E', 'S', 'W', 'STAY')
INF = 65535

# Mild time discount: collecting a gift now is strictly better than collecting
# the same gift one turn later, and faster routes are preferred when ordering
# a sequence of pickups.
DISC = 0.99
DISC_POW = [1.0]
for _i in range(500):
    DISC_POW.append(DISC_POW[-1] * DISC)

THINK_LIMIT = 0.075


class Game:
    """Per-game state: board, cached BFS distances and move selection."""

    def __init__(self, gnum, W, H, rows, side):
        self.gnum = gnum
        self.W = W
        self.H = H
        self.side = side
        n = W * H
        self.n = n

        floor = bytearray(n)
        for y in range(H):
            row = rows[y]
            base = y * W
            for x in range(W):
                if row[x] == '.':
                    floor[base + x] = 1
        self.floor = floor

        adj = [()] * n
        dest = {}
        for m in MOVE_LIST:
            dest[m] = [-1] * n

        for y in range(H):
            base = y * W
            for x in range(W):
                i = base + x
                if not floor[i]:
                    continue
                lst = []
                if y > 0 and floor[i - W]:
                    lst.append(i - W)
                    dest['N'][i] = i - W
                if x + 1 < W and floor[i + 1]:
                    lst.append(i + 1)
                    dest['E'][i] = i + 1
                if y + 1 < H and floor[i + W]:
                    lst.append(i + W)
                    dest['S'][i] = i + W
                if x > 0 and floor[i - 1]:
                    lst.append(i - 1)
                    dest['W'][i] = i - 1
                adj[i] = tuple(lst)
                dest['STAY'][i] = i

        self.adj = adj
        self.dest = dest

        # Tiny positional tie-break: prefer cells near the middle of the board,
        # which are on average closer to newly spawned gift pairs.
        cx = (W - 1) * 0.5
        cy = (H - 1) * 0.5
        cent = [0.0] * n
        for y in range(H):
            for x in range(W):
                cent[y * W + x] = -float(abs(x - cx) + abs(y - cy))
        self.cent = cent

        self.cache = {}
        self.prev_my = -1

    # ------------------------------------------------------------------
    # distances
    # ------------------------------------------------------------------
    def bfs(self, src):
        d = self.cache.get(src)
        if d is None:
            n = self.n
            d = array('H', [INF]) * n
            d[src] = 0
            q = [src]
            head = 0
            adj = self.adj
            while head < len(q):
                u = q[head]
                head += 1
                nd = d[u] + 1
                for v in adj[u]:
                    if d[v] == INF:
                        d[v] = nd
                        q.append(v)
            self.cache[src] = d
        return d

    # ------------------------------------------------------------------
    # simultaneous move resolution
    # ------------------------------------------------------------------
    def resolve(self, my_idx, opp_idx, m, o):
        tm = self.dest[m][my_idx]
        to = self.dest[o][opp_idx]
        my_ok = (m != 'STAY') and (tm >= 0)
        opp_ok = (o != 'STAY') and (to >= 0)
        if not my_ok:
            tm = my_idx
        if not opp_ok:
            to = opp_idx
        # rule 2: cannot enter the cell the opponent occupies right now
        # rule 3: cannot both enter the same cell
        blocked_me = my_ok and (tm == opp_idx or tm == to)
        blocked_opp = opp_ok and (to == my_idx or to == tm)
        new_me = my_idx if blocked_me else tm
        new_opp = opp_idx if blocked_opp else to
        return new_me, new_opp, (my_ok and not blocked_me), (opp_ok and not blocked_opp)

    def simulate(self, my_idx, opp_idx, m, o, gifts):
        nm, no, moved_me, moved_opp = self.resolve(my_idx, opp_idx, m, o)
        gain_m = 0
        gain_o = 0
        if not gifts:
            return nm, no, 0, 0, gifts
        if moved_me or moved_opp:
            rem = []
            for item in gifts:
                gi = item[0]
                if moved_me and gi == nm:
                    gain_m += item[1]
                elif moved_opp and gi == no:
                    gain_o += item[1]
                else:
                    rem.append(item)
            gifts = rem
        return nm, no, gain_m, gain_o, gifts

    # ------------------------------------------------------------------
    # evaluation
    # ------------------------------------------------------------------
    def tour(self, start, claims, turns_left):
        """Estimated points a bot can bank from its claimed gifts."""
        if len(claims) == 1:
            gi, v = claims[0]
            d = self.bfs(start)[gi]
            if d > turns_left:
                return 0.0
            return v * DISC_POW[d]
        rem = list(claims)
        total = 0.0
        cur = start
        t = 0
        while rem:
            cdist = self.bfs(cur)
            best_i = -1
            best_rate = -1.0
            best_d = 0
            for i in range(len(rem)):
                gi, v = rem[i]
                d = cdist[gi]
                if t + d > turns_left:
                    continue
                rate = v / (d + 1)
                if rate > best_rate:
                    best_rate = rate
                    best_i = i
                    best_d = d
            if best_i < 0:
                break
            gi, v = rem.pop(best_i)
            t += best_d
            total += v * DISC_POW[t]
            cur = gi
        return total

    def eval_state(self, me, opp, gifts, my_score, opp_score, turn):
        turns_left = 151 - turn
        base = float(my_score - opp_score)
        if turns_left <= 0 or not gifts:
            return base
        my_claims = []
        opp_claims = []
        dme_arr = self.bfs(me)
        dopp_arr = self.bfs(opp)
        tl = turns_left
        for item in gifts:
            gi = item[0]
            dme = dme_arr[gi]
            dopp = dopp_arr[gi]
            if dme <= tl:
                if dopp <= tl:
                    if dme < dopp:
                        my_claims.append(item)
                    elif dopp < dme:
                        opp_claims.append(item)
                    # strictly equidistant: the pair deadlocks, both are
                    # blocked forever unless one of them gives up -> worth 0
                else:
                    my_claims.append(item)
            elif dopp <= tl:
                opp_claims.append(item)
        val = base
        if my_claims:
            val += self.tour(me, my_claims, tl)
        if opp_claims:
            val -= self.tour(opp, opp_claims, tl)
        return val

    # ------------------------------------------------------------------
    # move selection: 2-ply minimax (my move, opponent's best reply)
    # ------------------------------------------------------------------
    def choose_move(self, turn, my_idx, opp_idx, my_score, opp_score, gifts):
        t0 = time.monotonic()
        best_m = 'STAY'
        best_key = (-1e300, -1e300, -1e300)
        prev = self.prev_my
        gt = tuple(gifts)

        for m in MOVE_LIST:
            worst = 1e300
            total = 0.0
            for o in MOVE_LIST:
                nm, no, gm, go, rem = self.simulate(my_idx, opp_idx, m, o, gt)
                v = self.eval_state(nm, no, rem,
                                    my_score + gm, opp_score + go, turn + 1)
                if v < worst:
                    worst = v
                total += v
            mean = total * 0.2

            nm0 = self.dest[m][my_idx]
            if m != 'STAY' and nm0 >= 0:
                third = 0.001 * self.cent[nm0]
                if nm0 == prev:
                    third -= 1.0
            else:
                third = 0.001 * self.cent[my_idx]

            key = (worst, mean, third)
            if key > best_key:
                best_key = key
                best_m = m

            if time.monotonic() - t0 > THINK_LIMIT:
                break

        self.prev_my = my_idx
        return best_m


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.stderr.write('BOTNAME environment variable is missing\n')
        sys.exit(3)

    try:
        sock = socket.create_connection((HOST, PORT))
    except OSError as exc:
        sys.stderr.write('connection failed: %s\n' % exc)
        sys.exit(1)

    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass

    try:
        sock.sendall(name.encode('ascii') + b'\n')
    except OSError:
        sys.exit(1)

    rf = sock.makefile('rb')
    game = None
    try:
        while True:
            raw = rf.readline()
            if not raw:
                break
            if raw.endswith(b'\n'):
                raw = raw[:-1]
            if raw.endswith(b'\r'):
                raw = raw[:-1]
            if not raw:
                continue

            if raw.startswith(b'GAME '):
                try:
                    parts = raw.split()
                    gnum = int(parts[1])
                    W = int(parts[2])
                    H = int(parts[3])
                    side = parts[4].decode('ascii') if len(parts) > 4 else 'A'
                except (ValueError, IndexError):
                    continue
                rows = []
                good = True
                for _y in range(H):
                    rl = rf.readline()
                    if not rl:
                        good = False
                        break
                    if rl.endswith(b'\n'):
                        rl = rl[:-1]
                    sp = rl.split(b' ', 2)
                    if len(sp) < 3:
                        good = False
                        break
                    rows.append(sp[2].decode('ascii', 'replace'))
                if not good:
                    break
                if len(rows) != H:
                    continue
                try:
                    game = Game(gnum, W, H, rows, side)
                except Exception:
                    game = None

            elif raw.startswith(b'TURN '):
                if game is None:
                    continue
                mv = 'STAY'
                t = -1
                try:
                    parts = raw.split()
                    t = int(parts[1])
                    x = int(parts[2])
                    y = int(parts[3])
                    ox = int(parts[4])
                    oy = int(parts[5])
                    myscore = int(parts[6])
                    oscore = int(parts[7])
                    ng = int(parts[8])
                    W = game.W
                    gifts = []
                    k = 9
                    for _i in range(ng):
                        gx = int(parts[k])
                        gy = int(parts[k + 1])
                        gv = int(parts[k + 2])
                        k += 3
                        gifts.append((gy * W + gx, gv))
                    my_idx = y * W + x
                    opp_idx = oy * W + ox
                    mv = game.choose_move(t, my_idx, opp_idx,
                                          myscore, oscore, gifts)
                except Exception:
                    mv = 'STAY'
                if t < 0:
                    continue
                try:
                    sock.sendall(('MOVE %d %d %s\n'
                                  % (game.gnum, t, mv)).encode('ascii'))
                except OSError:
                    break

            elif raw.startswith(b'RESULT '):
                continue

            elif raw.startswith(b'TOURNAMENT_END'):
                break
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == '__main__':
    main()
