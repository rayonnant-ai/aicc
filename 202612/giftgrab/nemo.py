# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
# bot author: GiftGrabBot v1.0
import os
import sys
import socket
from collections import deque

# Directions: (dx, dy, name)
DIRS = [(0, -1, 'N'), (1, 0, 'E'), (0, 1, 'S'), (-1, 0, 'W')]

def bfs_dist(grid, W, H, sx, sy):
    """Return 2D list of distances from (sx, sy) to all floor cells."""
    dist = [[-1] * W for _ in range(H)]
    q = deque()
    dist[sy][sx] = 0
    q.append((sx, sy))
    while q:
        x, y = q.popleft()
        d = dist[y][x]
        for dx, dy, _ in DIRS:
            nx, ny = x + dx, y + dy
            if 0 <= nx < W and 0 <= ny < H and grid[ny][nx] == '.' and dist[ny][nx] == -1:
                dist[ny][nx] = d + 1
                q.append((nx, ny))
    return dist

def bfs_first_move(grid, W, H, sx, sy, target, blocked_cell):
    """
    BFS from (sx, sy) to target, treating blocked_cell as a wall.
    Returns the first move direction ('N','E','S','W') or None if no path.
    """
    first_move = [[None] * W for _ in range(H)]
    dist = [[-1] * W for _ in range(H)]
    q = deque()
    dist[sy][sx] = 0
    q.append((sx, sy))
    while q:
        x, y = q.popleft()
        if (x, y) == target:
            return first_move[y][x]
        d = dist[y][x]
        for dx, dy, dstr in DIRS:
            nx, ny = x + dx, y + dy
            if 0 <= nx < W and 0 <= ny < H and grid[ny][nx] == '.':
                if (nx, ny) == blocked_cell:
                    continue
                if dist[ny][nx] == -1:
                    dist[ny][nx] = d + 1
                    if (x, y) == (sx, sy):
                        first_move[ny][nx] = dstr
                    else:
                        first_move[ny][nx] = first_move[y][x]
                    q.append((nx, ny))
    return None

def compute_home_target(grid, W, H, side):
    """Choose a home cell on our side of the board."""
    # Ideal center of our half
    if side == 'A':
        ideal_x, ideal_y = W // 4, H // 4
    else:
        ideal_x, ideal_y = 3 * W // 4, 3 * H // 4
    best = None
    best_dist = float('inf')
    for y in range(H):
        for x in range(W):
            if grid[y][x] == '.':
                d = abs(x - ideal_x) + abs(y - ideal_y)
                if d < best_dist:
                    best_dist = d
                    best = (x, y)
    return best if best else (0, 0)  # fallback, should not happen

def decide_move(grid, W, H, my_x, my_y, opp_x, opp_y, gifts, home_target):
    """Choose a move for the current turn."""
    # If there are gifts, evaluate them
    if gifts:
        dist_me = bfs_dist(grid, W, H, my_x, my_y)
        dist_opp = bfs_dist(grid, W, H, opp_x, opp_y)

        best_gift = None
        best_score = -float('inf')
        for gx, gy, gv in gifts:
            d_me = dist_me[gy][gx]
            d_opp = dist_opp[gy][gx]
            if d_me == -1 or d_opp == -1:
                continue
            # Score favors high value, short distance for us, long distance for opponent
            score = gv * (d_opp - d_me + 1) / (d_me + 1)
            if score > best_score:
                best_score = score
                best_gift = (gx, gy)
        if best_gift:
            target = best_gift
        else:
            target = home_target
    else:
        target = home_target

    # If we are already at the target (possible for home_target), stay
    if (my_x, my_y) == target:
        return 'STAY'

    # Find first step toward target, avoiding opponent's current cell
    move = bfs_first_move(grid, W, H, my_x, my_y, target, (opp_x, opp_y))
    if move:
        return move

    # Fallback: if blocked, try to stay put
    return 'STAY'

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())

    f = sock.makefile('r', encoding='ascii')

    game_number = 0
    W = H = 0
    grid = []
    side = ''
    home_target = None

    for line in f:
        line = line.rstrip('\n')
        if not line:
            continue
        parts = line.split()
        cmd = parts[0]

        if cmd == 'GAME':
            game_number = int(parts[1])
            W = int(parts[2])
            H = int(parts[3])
            side = parts[4]
            grid = []
            for _ in range(H):
                row_line = next(f).rstrip('\n')
                row_parts = row_line.split()
                # row_parts[0] == 'ROW', row_parts[1] == y, row_parts[2] == cells
                cells = row_parts[2]
                grid.append(cells)
            home_target = compute_home_target(grid, W, H, side)

        elif cmd == 'TURN':
            t = int(parts[1])
            my_x = int(parts[2]); my_y = int(parts[3])
            opp_x = int(parts[4]); opp_y = int(parts[5])
            # score = int(parts[6]); oscore = int(parts[7])  # not used for move decision
            n = int(parts[8])
            gifts = []
            idx = 9
            for _ in range(n):
                gx = int(parts[idx]); gy = int(parts[idx+1]); gv = int(parts[idx+2])
                gifts.append((gx, gy, gv))
                idx += 3

            move_dir = decide_move(grid, W, H, my_x, my_y, opp_x, opp_y, gifts, home_target)
            move_msg = f"MOVE {game_number} {t} {move_dir}\n"
            sock.sendall(move_msg.encode())

        elif cmd == 'RESULT':
            # Game over, just continue
            pass

        elif cmd == 'TOURNAMENT_END':
            break

    sock.close()

if __name__ == '__main__':
    main()
