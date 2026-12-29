# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
# bot author: HotAndColdBot

import os
import sys
import socket

class RoundInvalid(Exception):
    pass

def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.exit(1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())
    infile = sock.makefile('r', newline='\n')
    outfile = sock

    while True:
        line = infile.readline()
        if not line:
            break
        line = line.strip()
        if line.startswith('ROUND'):
            parts = line.split()
            W = int(parts[2])
            H = int(parts[3])
            K = int(parts[4])
            F = int(parts[5])
            play_round(infile, outfile, W, H, K, F)
        elif line == 'TOURNAMENT_END':
            break

    sock.close()

def play_round(infile, outfile, W, H, K, F):
    try:
        for f in range(1, F + 1):
            line = infile.readline()
            while line and not line.strip().startswith('FIELD'):
                line = infile.readline()
            if not line:
                return
            play_field(infile, outfile, W, H, K)
        infile.readline()
        infile.readline()
    except RoundInvalid:
        while True:
            line = infile.readline()
            if not line:
                return
            if line.strip().startswith('END_ROUND'):
                return

def play_field(infile, outfile, W, H, K):
    eliminated = bytearray(W * H)
    active_spheres = []
    found = []
    epoch_probes = []

    def eliminate(x, y, d):
        if d <= 0:
            return
        for dx in range(-d + 1, d):
            xx = x + dx
            if 0 <= xx < W:
                dy = d - 1 - abs(dx)
                y_start = y - dy
                y_end = y + dy
                if y_start < 0:
                    y_start = 0
                if y_end >= H:
                    y_end = H - 1
                base = xx * H
                for yy in range(y_start, y_end + 1):
                    eliminated[base + yy] = 1

    def send_probe(x, y):
        outfile.sendall(f"PROBE {x} {y}\n".encode())

    def read_reply():
        line = infile.readline()
        if not line:
            raise RoundInvalid("disconnected")
        line = line.strip()
        if line.startswith('DIST'):
            return int(line.split()[1])
        elif line.startswith('FOUND'):
            return 0
        elif line.startswith('INVALID'):
            raise RoundInvalid(line)
        else:
            raise RoundInvalid(line)

    def get_reference():
        corners = [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)]
        for cx, cy in corners:
            if not eliminated[cx * H + cy]:
                return cx, cy
        for cid in range(W * H):
            if not eliminated[cid]:
                return cid // H, cid % H
        return 0, 0

    while len(found) < K:
        if K - len(found) == 1:
            if len(epoch_probes) >= 2:
                p1 = epoch_probes[-2]
                p2 = epoch_probes[-1]
            elif len(epoch_probes) == 1:
                rx, ry = get_reference()
                send_probe(rx, ry)
                d = read_reply()
                if d == 0:
                    found.append((rx, ry))
                    eliminated[rx * H + ry] = 1
                    break
                eliminate(rx, ry, d)
                epoch_probes.append((rx, ry, d))
                p1 = epoch_probes[-2]
                p2 = epoch_probes[-1]
            else:
                refs = []
                for cx, cy in [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)]:
                    if len(refs) < 2 and not eliminated[cx * H + cy]:
                        refs.append((cx, cy))
                if len(refs) < 2:
                    for cid in range(W * H):
                        if len(refs) < 2 and not eliminated[cid]:
                            cx, cy = cid // H, cid % H
                            if (cx, cy) not in refs:
                                refs.append((cx, cy))
                for rx, ry in refs:
                    send_probe(rx, ry)
                    d = read_reply()
                    if d == 0:
                        found.append((rx, ry))
                        eliminated[rx * H + ry] = 1
                        break
                    eliminate(rx, ry, d)
                    epoch_probes.append((rx, ry, d))
                if len(found) == K:
                    break
                if len(epoch_probes) < 2:
                    continue
                p1 = epoch_probes[-2]
                p2 = epoch_probes[-1]

            x1, y1, d1 = p1
            x2, y2, d2 = p2
            if d1 > d2:
                x1, y1, d1, x2, y2, d2 = x2, y2, d2, x1, y1, d1

            candidates = []
            x_start = max(0, x1 - d1)
            x_end = min(W - 1, x1 + d1)
            for x in range(x_start, x_end + 1):
                dx1 = abs(x - x1)
                rem1 = d1 - dx1
                if rem1 < 0:
                    continue
                if rem1 == 0:
                    ys = [y1]
                else:
                    ys = [y1 - rem1, y1 + rem1]
                for y in ys:
                    if 0 <= y < H and not eliminated[x * H + y]:
                        if abs(x - x2) + abs(y - y2) == d2:
                            candidates.append((x, y))

            found_it = False
            for x, y in candidates:
                send_probe(x, y)
                d = read_reply()
                if d == 0:
                    found.append((x, y))
                    eliminated[x * H + y] = 1
                    found_it = True
                    break
                else:
                    eliminate(x, y, d)
            if found_it:
                break
            continue

        new_spheres = []
        for sx, sy, sd in active_spheres:
            covered = False
            for gx, gy in found:
                if abs(gx - sx) + abs(gy - sy) == sd:
                    covered = True
                    break
            if not covered:
                new_spheres.append((sx, sy, sd))
        active_spheres = new_spheres

        if not active_spheres:
            rx, ry = get_reference()
            send_probe(rx, ry)
            d = read_reply()
            if d == 0:
                found.append((rx, ry))
                eliminated[rx * H + ry] = 1
                epoch_probes = []
                continue
            eliminate(rx, ry, d)
            active_spheres.append((rx, ry, d))
            epoch_probes.append((rx, ry, d))
            continue

        score = [0] * (W * H)
        sum_dist = [0] * (W * H)
        sphere_cell_lists = []
        min_size = None
        best_cells = None

        for sx, sy, sd in active_spheres:
            cells = []
            for dx in range(-sd, sd + 1):
                xx = sx + dx
                if 0 <= xx < W:
                    dy = sd - abs(dx)
                    if dy == 0:
                        yy = sy
                        if 0 <= yy < H:
                            cid = xx * H + yy
                            if not eliminated[cid]:
                                cells.append(cid)
                    else:
                        yy1 = sy - dy
                        if 0 <= yy1 < H:
                            cid = xx * H + yy1
                            if not eliminated[cid]:
                                cells.append(cid)
                        yy2 = sy + dy
                        if 0 <= yy2 < H:
                            cid = xx * H + yy2
                            if not eliminated[cid]:
                                cells.append(cid)
            if not cells:
                continue
            sphere_cell_lists.append(cells)
            size = len(cells)
            if min_size is None or size < min_size:
                min_size = size
                best_cells = cells
            for cid in cells:
                score[cid] += 1
                cx = cid // H
                cy = cid % H
                sum_dist[cid] += abs(cx - sx) + abs(cy - sy)

        if best_cells is None:
            active_spheres = []
            continue

        center_x = W // 2
        center_y = H // 2
        best_cid = None
        best_s = -1
        best_sd = None
        best_dtc = None
        for cid in best_cells:
            s = score[cid]
            sd = sum_dist[cid]
            x = cid // H
            y = cid % H
            dtc = abs(x - center_x) + abs(y - center_y)
            if (best_cid is None or
                s > best_s or
                (s == best_s and sd < best_sd) or
                (s == best_s and sd == best_sd and dtc < best_dtc)):
                best_cid = cid
                best_s = s
                best_sd = sd
                best_dtc = dtc

        x = best_cid // H
        y = best_cid % H
        send_probe(x, y)
        d = read_reply()
        if d == 0:
            found.append((x, y))
            eliminated[x * H + y] = 1
            epoch_probes = []
        else:
            eliminate(x, y, d)
            active_spheres.append((x, y, d))
            epoch_probes.append((x, y, d))

if __name__ == '__main__':
    main()
