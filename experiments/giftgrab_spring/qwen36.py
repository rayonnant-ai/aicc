# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
import os
import sys
import socket
from collections import deque

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.create_connection(('localhost', 7474))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.sendall((botname + '\n').encode('ascii'))
    f = sock.makefile('r', encoding='ascii')

    game_id = None
    W = H = 0
    side = None
    board = []
    walls = set()
    my_pos = (0, 0)
    opp_pos = (0, 0)
    gifts = []

    try:
        for line in f:
            line = line.strip()
            if not line:
                continue

            parts = line.split()
            cmd = parts[0]

            if cmd == 'GAME':
                game_id = int(parts[1])
                W = int(parts[2])
                H = int(parts[3])
                side = parts[4]
                board = [None] * H
                walls = set()
                gifts = []
                continue

            if cmd == 'ROW':
                y = int(parts[1])
                board[y] = parts[2]
                continue

            if cmd == 'TURN':
                t = int(parts[1])
                x = int(parts[2])
                y = int(parts[3])
                ox = int(parts[4])
                oy = int(parts[5])
                score = int(parts[6])
                oscore = int(parts[7])
                n = int(parts[8])
                gifts = []
                idx = 9
                for _ in range(n):
                    gx = int(parts[idx])
                    gy = int(parts[idx+1])
                    gv = int(parts[idx+2])
                    gifts.append((gx, gy, gv))
                    idx += 3

                my_pos = (x, y)
                opp_pos = (ox, oy)

                if not walls:
                    for ry in range(H):
                        if board[ry] is None:
                            continue
                        row_str = board[ry]
                        for rx in range(W):
                            if row_str[rx] == '#':
                                walls.add((rx, ry))

                move_dir = compute_move(my_pos, opp_pos, gifts, walls, W, H)
                sock.sendall(f"MOVE {game_id} {t} {move_dir}\n".encode('ascii'))
                continue

            if cmd == 'RESULT':
                board = []
                walls = set()
                gifts = []
                continue

            if cmd == 'TOURNAMENT_END':
                break
    except Exception:
        pass
    finally:
        sock.close()

def compute_move(pos, opp_pos, gifts, walls, W, H):
    px, py = pos
    ox, oy = opp_pos

    if not gifts:
        return 'STAY'

    dist = [[-1]*W for _ in range(H)]
    parent = [[None]*W for _ in range(H)]
    dist[py][px] = 0
    queue = deque([(px, py)])

    while queue:
        cx, cy = queue.popleft()
        for dx, dy in [(0, -1), (1, 0), (0, 1), (-1, 0)]:
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in walls and dist[ny][nx] == -1:
                dist[ny][nx] = dist[cy][cx] + 1
                parent[ny][nx] = (cx, cy)
                queue.append((nx, ny))

    best_gift = None
    best_score = -1
    for gx, gy, gv in gifts:
        if not (0 <= gx < W and 0 <= gy < H):
            continue
        d = dist[gy][gx]
        if d > 0:
            score = gv / d
            if score > best_score:
                best_score = score
                best_gift = (gx, gy)

    if best_gift is None:
        return 'STAY'

    gx, gy = best_gift
    path = []
    curr = (gx, gy)
    while curr != (px, py):
        path.append(curr)
        curr = parent[curr[1]][curr[0]]
    path.reverse()
    first_step = path[0]

    if first_step == (ox, oy):
        return 'STAY'

    dx = first_step[0] - px
    dy = first_step[1] - py
    if dy == -1: return 'N'
    if dx == 1: return 'E'
    if dy == 1: return 'S'
    if dx == -1: return 'W'
    return 'STAY'

if __name__ == '__main__':
    main()
