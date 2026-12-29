# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# GiftGrab bot
import os
import sys
import socket
import collections


def bfs_dist(walls, W, H, sx, sy, blocked_set):
    dist = [[-1] * W for _ in range(H)]
    if not (0 <= sx < W and 0 <= sy < H):
        return dist
    if walls[sy][sx]:
        return dist
    dist[sy][sx] = 0
    q = collections.deque()
    q.append((sx, sy))
    while q:
        x, y = q.popleft()
        d = dist[y][x] + 1
        if x > 0:
            nx, ny = x - 1, y
            if not walls[ny][nx] and dist[ny][nx] == -1 and (nx, ny) not in blocked_set:
                dist[ny][nx] = d
                q.append((nx, ny))
        if x + 1 < W:
            nx, ny = x + 1, y
            if not walls[ny][nx] and dist[ny][nx] == -1 and (nx, ny) not in blocked_set:
                dist[ny][nx] = d
                q.append((nx, ny))
        if y > 0:
            nx, ny = x, y - 1
            if not walls[ny][nx] and dist[ny][nx] == -1 and (nx, ny) not in blocked_set:
                dist[ny][nx] = d
                q.append((nx, ny))
        if y + 1 < H:
            nx, ny = x, y + 1
            if not walls[ny][nx] and dist[ny][nx] == -1 and (nx, ny) not in blocked_set:
                dist[ny][nx] = d
                q.append((nx, ny))
    return dist


def choose_move(W, H, walls, mx, my, ox, oy, gifts, t):
    turns_left = 150 - t
    if turns_left < 0:
        turns_left = 0

    op_blocked = {(mx, my)}
    op_dist = bfs_dist(walls, W, H, ox, oy, op_blocked)

    gift_map = {}
    for gx, gy, gv in gifts:
        gift_map[(gx, gy)] = gv

    DIRS = [('STAY', 0, 0), ('N', 0, -1), ('E', 1, 0), ('S', 0, 1), ('W', -1, 0)]

    best_score = -1e18
    best_move = 'STAY'
    discount = 0.88

    for dname, dx, dy in DIRS:
        if dname == 'STAY':
            nx, ny = mx, my
        else:
            nx, ny = mx + dx, my + dy
            if not (0 <= nx < W and 0 <= ny < H):
                continue
            if walls[ny][nx]:
                continue
            if (nx, ny) == (ox, oy):
                continue

        # Immediate pickup when moving into a gift cell
        immediate = 0
        if dname != 'STAY':
            immediate = gift_map.get((nx, ny), 0)

        # Distances from the hypothetical new position (opp will move, so don't block it)
        my_dist = bfs_dist(walls, W, H, nx, ny, set())

        future = 0.0
        for gx, gy, gv in gifts:
            if (gx, gy) == (nx, ny) and dname != 'STAY':
                # already captured in immediate
                continue
            dm = my_dist[gy][gx]
            if dm < 0:
                continue
            total_turns_from_now = dm + (1 if dname != 'STAY' else 1)
            if total_turns_from_now > turns_left + 1:
                continue
            do = op_dist[gy][gx]
            if do < 0:
                do = 10000
            # Effective arrival turn relative to current turn:
            # if we take dname this turn, after this turn we are at (nx,ny),
            # then dm more moves to reach the gift -> arrive after dm additional turns.
            eff_dm = dm + 1  # arrival turn count from current start
            if eff_dm < do:
                future += gv * (discount ** dm)
            elif eff_dm == do:
                future += gv * 0.4 * (discount ** dm)
            else:
                diff = eff_dm - do
                future += gv * 0.08 * (discount ** dm) * (0.5 ** diff)

        # Slight bias to prefer moving over staying
        if dname == 'STAY':
            future *= 0.75

        # Risk of contested target if opponent is adjacent to our target
        if dname != 'STAY' and immediate > 0:
            opp_man = abs(nx - ox) + abs(ny - oy)
            if opp_man == 1:
                # Opp might also step into this cell; both blocked
                immediate_val = immediate * 0.6
            else:
                immediate_val = immediate
        else:
            immediate_val = immediate

        total = immediate_val + future

        # Tie-breaking: slight preference away from edges? Not necessary.
        if total > best_score:
            best_score = total
            best_move = dname

    return best_move


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        print('BOTNAME not set', file=sys.stderr)
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    sock.sendall((name + '\n').encode('ascii'))

    buf = bytearray()

    def readline():
        while True:
            i = buf.find(b'\n')
            if i >= 0:
                line = bytes(buf[:i]).decode('ascii', errors='replace')
                del buf[:i + 1]
                return line
            try:
                chunk = sock.recv(65536)
            except OSError:
                return None
            if not chunk:
                return None
            buf.extend(chunk)

    W = 0
    H = 0
    walls = None
    game_id = 0

    while True:
        line = readline()
        if line is None:
            return
        if not line:
            continue
        parts = line.split()
        if not parts:
            continue
        tag = parts[0]
        if tag == 'GAME':
            try:
                game_id = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
            except Exception:
                return
            walls = [[False] * W for _ in range(H)]
            for y in range(H):
                rl = readline()
                if rl is None:
                    return
                rp = rl.split()
                if len(rp) < 3:
                    continue
                cells = rp[2]
                for x, c in enumerate(cells):
                    if x >= W:
                        break
                    walls[y][x] = (c == '#')
        elif tag == 'TURN':
            try:
                t = int(parts[1])
                mx = int(parts[2]); my = int(parts[3])
                ox = int(parts[4]); oy = int(parts[5])
                n = int(parts[8])
                gifts = []
                idx = 9
                for _ in range(n):
                    gx = int(parts[idx]); gy = int(parts[idx + 1]); gv = int(parts[idx + 2])
                    idx += 3
                    gifts.append((gx, gy, gv))
            except Exception:
                continue
            try:
                move = choose_move(W, H, walls, mx, my, ox, oy, gifts, t)
            except Exception:
                move = 'STAY'
            if move not in ('N', 'E', 'S', 'W', 'STAY'):
                move = 'STAY'
            resp = f'MOVE {game_id} {t} {move}\n'
            try:
                sock.sendall(resp.encode('ascii'))
            except OSError:
                return
        elif tag == 'RESULT':
            pass
        elif tag == 'TOURNAMENT_END':
            try:
                sock.close()
            except Exception:
                pass
            return
        else:
            pass


if __name__ == '__main__':
    main()
