# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
# bot author: GPT-4
import os
import sys
import socket
from collections import deque

def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))

    rfile = sock.makefile('rb')

    W = H = 0
    grid = None
    neighbors = None
    game_num = 0

    DIRS = {'N': (0, -1), 'E': (1, 0), 'S': (0, 1), 'W': (-1, 0), 'STAY': (0, 0)}
    DIR_LIST = ['N', 'E', 'S', 'W', 'STAY']

    for line in rfile:
        if not line:
            break
        line = line.decode('ascii').strip()
        if not line:
            continue
        parts = line.split()
        if not parts:
            continue
        cmd = parts[0]
        if cmd == 'GAME':
            game_num = int(parts[1])
            W = int(parts[2])
            H = int(parts[3])
            grid = [[False] * W for _ in range(H)]
            for _ in range(H):
                row_line = rfile.readline()
                if not row_line:
                    return
                row_line = row_line.decode('ascii').strip()
                rp = row_line.split()
                ry = int(rp[1])
                rc = rp[2]
                for x, ch in enumerate(rc):
                    grid[ry][x] = (ch == '.')
            neighbors = [[[] for _ in range(W)] for _ in range(H)]
            for y in range(H):
                for x in range(W):
                    if not grid[y][x]:
                        continue
                    nbs = []
                    if x + 1 < W and grid[y][x + 1]:
                        nbs.append((x + 1, y))
                    if x - 1 >= 0 and grid[y][x - 1]:
                        nbs.append((x - 1, y))
                    if y + 1 < H and grid[y + 1][x]:
                        nbs.append((x, y + 1))
                    if y - 1 >= 0 and grid[y - 1][x]:
                        nbs.append((x, y - 1))
                    neighbors[y][x] = nbs
        elif cmd == 'TURN':
            turn = int(parts[1])
            mx = int(parts[2])
            my = int(parts[3])
            ox = int(parts[4])
            oy = int(parts[5])
            mscore = int(parts[6])
            oscore = int(parts[7])
            n = int(parts[8])
            gifts = []
            idx = 9
            for i in range(n):
                gx = int(parts[idx])
                gy = int(parts[idx + 1])
                gv = int(parts[idx + 2])
                gifts.append((gx, gy, gv))
                idx += 3

            best_move = 'STAY'
            best_val = -10**18
            cx_off = W / 2.0
            cy_off = H / 2.0

            for my_dir in DIR_LIST:
                mdx, mdy = DIRS[my_dir]
                mtx = mx + mdx
                mty = my + mdy
                if not (0 <= mtx < W and 0 <= mty < H and grid[mty][mtx]):
                    mtx, mty = mx, my
                my_blocked_by_start = (mtx == ox and mty == oy)

                worst = 10**18
                for opp_dir in DIR_LIST:
                    odx, ody = DIRS[opp_dir]
                    otx = ox + odx
                    oty = oy + ody
                    if not (0 <= otx < W and 0 <= oty < H and grid[oty][otx]):
                        otx, oty = ox, oy
                    opp_blocked_by_start = (otx == mx and oty == my)

                    my_blocked = my_blocked_by_start
                    opp_blocked = opp_blocked_by_start
                    if not my_blocked and not opp_blocked and (mtx == otx and mty == oty):
                        my_blocked = True
                        opp_blocked = True

                    mnx, mny = (mx, my) if my_blocked else (mtx, mty)
                    onx, ony = (ox, oy) if opp_blocked else (otx, oty)

                    moved_me = not my_blocked and (mtx != mx or mty != my)
                    moved_opp = not opp_blocked and (otx != ox or oty != oy)

                    nmscore = mscore
                    noscore = oscore
                    ngifts = []
                    for gx, gy, gv in gifts:
                        if moved_me and mnx == gx and mny == gy:
                            nmscore += gv
                        elif moved_opp and onx == gx and ony == gy:
                            noscore += gv
                        else:
                            ngifts.append((gx, gy, gv))

                    val = nmscore - noscore

                    if ngifts:
                        dme = [[-1] * W for _ in range(H)]
                        dq = deque()
                        dq.append((mnx, mny))
                        dme[mny][mnx] = 0
                        while dq:
                            cx, cy = dq.popleft()
                            nd = dme[cy][cx] + 1
                            for nx2, ny2 in neighbors[cy][cx]:
                                if dme[ny2][nx2] == -1:
                                    dme[ny2][nx2] = nd
                                    dq.append((nx2, ny2))

                        dopp = [[-1] * W for _ in range(H)]
                        dq = deque()
                        dq.append((onx, ony))
                        dopp[ony][onx] = 0
                        while dq:
                            cx, cy = dq.popleft()
                            nd = dopp[cy][cx] + 1
                            for nx2, ny2 in neighbors[cy][cx]:
                                if dopp[ny2][nx2] == -1:
                                    dopp[ny2][nx2] = nd
                                    dq.append((nx2, ny2))

                        for gx, gy, gv in ngifts:
                            dm = dme[gy][gx]
                            do = dopp[gy][gx]
                            if dm == -1 or do == -1:
                                continue
                            diff = do - dm
                            if diff >= 2:
                                val += gv
                            elif diff == 1:
                                val += gv * 0.6
                            elif diff == 0:
                                pass
                            elif diff == -1:
                                val -= gv * 0.6
                            else:
                                val -= gv

                    val -= 0.001 * (abs(mnx - cx_off) + abs(mny - cy_off))

                    if val < worst:
                        worst = val

                if worst > best_val:
                    best_val = worst
                    best_move = my_dir

            sock.sendall(f'MOVE {game_num} {turn} {best_move}\n'.encode('ascii'))
        elif cmd == 'RESULT':
            pass
        elif cmd == 'TOURNAMENT_END':
            break

    sock.close()

if __name__ == '__main__':
    main()
