# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM (giftgrab greedy BFS bot)
import os
import sys
import socket
from collections import deque


def bfs_dist(W, H, walls, start, blocked):
    """BFS distance map over floor cells, treating `blocked` cell as a wall."""
    dist = [-1] * (W * H)
    si = start[1] * W + start[0]
    dist[si] = 0
    dq = deque([si])
    bi = blocked[1] * W + blocked[0] if blocked is not None else -1
    while dq:
        cur = dq.popleft()
        d = dist[cur] + 1
        cx = cur % W
        cy = cur // W
        # neighbors
        if cx > 0:
            n = cur - 1
            if dist[n] < 0 and not walls[n] and n != bi:
                dist[n] = d
                dq.append(n)
        if cx < W - 1:
            n = cur + 1
            if dist[n] < 0 and not walls[n] and n != bi:
                dist[n] = d
                dq.append(n)
        if cy > 0:
            n = cur - W
            if dist[n] < 0 and not walls[n] and n != bi:
                dist[n] = d
                dq.append(n)
        if cy < H - 1:
            n = cur + W
            if dist[n] < 0 and not walls[n] and n != bi:
                dist[n] = d
                dq.append(n)
    return dist


MOVES = (('N', 0, -1), ('E', 1, 0), ('S', 0, 1), ('W', -1, 0), ('STAY', 0, 0))


def pick_move(dist_to_target, my, op, walls, W, H, exclude):
    """Choose legal move minimizing distance to target; never enter opp cell."""
    best_d = None
    best_m = 'STAY'
    for name, dx, dy in MOVES:
        if name == exclude:
            continue
        nx = my[0] + dx
        ny = my[1] + dy
        if nx < 0 or nx >= W or ny < 0 or ny >= H:
            continue
        ni = ny * W + nx
        if walls[ni]:
            continue
        if (nx, ny) == op:
            continue
        d = dist_to_target[ni]
        if d < 0:
            continue
        if best_d is None or d < best_d:
            best_d = d
            best_m = name
    return best_m


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('r', encoding='ascii', newline='\n')
    sock.sendall((name + '\n').encode('ascii'))

    game_no = 0
    W = H = 0
    walls = None
    center = (0, 0)
    prev_my = None
    prev_op = None
    prev_move = 'STAY'

    while True:
        line = f.readline()
        if not line:
            break
        line = line.rstrip('\n')
        if not line:
            continue
        parts = line.split()
        tag = parts[0]
        if tag == 'GAME':
            game_no = int(parts[1])
            W = int(parts[2])
            H = int(parts[3])
            walls = [False] * (W * H)
            for _ in range(H):
                rline = f.readline().rstrip('\n')
                rp = rline.split()
                y = int(rp[1])
                cells = rp[2]
                base = y * W
                for x in range(W):
                    if cells[x] == '#':
                        walls[base + x] = True
            # nearest floor cell to board center
            cx, cy = W // 2, H // 2
            best = None
            for y in range(H):
                for x in range(W):
                    if not walls[y * W + x]:
                        d2 = (x - cx) * (x - cx) + (y - cy) * (y - cy)
                        if best is None or d2 < best[0]:
                            best = (d2, (x, y))
            center = best[1]
            prev_my = None
            prev_op = None
            prev_move = 'STAY'
        elif tag == 'TURN':
            t = int(parts[1])
            my = (int(parts[2]), int(parts[3]))
            op = (int(parts[4]), int(parts[5]))
            n = int(parts[8])
            gifts = []
            idx = 9
            for _ in range(n):
                gx = int(parts[idx]); gy = int(parts[idx + 1]); gv = int(parts[idx + 2])
                idx += 3
                gifts.append((gx, gy, gv))

            # stuck detection: we tried to move last turn but didn't move
            stuck = (prev_my == my and prev_op == op and prev_move != 'STAY')
            exclude = prev_move if stuck else None

            dme = bfs_dist(W, H, walls, my, op)
            dop = bfs_dist(W, H, walls, op, my)

            target = None
            if gifts:
                best_key = None
                for (gx, gy, gv) in gifts:
                    gi = gy * W + gx
                    dm = dme[gi]
                    if dm < 0:
                        continue
                    do = dop[gi]
                    if do < 0 or dm < do:
                        eff = float(gv)
                    elif dm == do:
                        eff = 0.5 * gv
                    else:
                        eff = gv * (0.3 ** (dm - do))
                    sc = eff / (dm + 1.0)
                    key = (sc, -dm, gv)
                    if best_key is None or key > best_key:
                        best_key = key
                        target = (gx, gy)
            if target is None:
                target = center

            dtt = bfs_dist(W, H, walls, target, op)
            if dtt[my[1] * W + my[0]] < 0:
                dtt = bfs_dist(W, H, walls, target, None)
            mv = pick_move(dtt, my, op, walls, W, H, exclude)
            if stuck and mv == 'STAY' and exclude != 'STAY':
                # try again allowing the excluded move if nothing else works
                alt = pick_move(dtt, my, op, walls, W, H, None)
                if alt != exclude:
                    mv = alt
                else:
                    mv = alt
            sock.sendall(('MOVE %d %d %s\n' % (game_no, t, mv)).encode('ascii'))
            prev_my = my
            prev_op = op
            prev_move = mv
        elif tag == 'RESULT':
            prev_my = None
            prev_op = None
            prev_move = 'STAY'
        elif tag == 'TOURNAMENT_END':
            break
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
