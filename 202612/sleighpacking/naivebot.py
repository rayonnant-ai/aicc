# Baseline: shelf packing (first-fit decreasing height). No search.
import os
import socket
import sys


def shelf_pack(W, boxes):
    order = sorted(range(len(boxes)), key=lambda i: -min(boxes[i]))
    shelves = []   # [y, height, used_width]
    top = 0
    places = []
    for i in order:
        w, h = boxes[i]
        rot = 1 if h > w else 0
        bw, bh = (h, w) if rot else (w, h)     # long side along x, short side up
        if bw > W:
            bw, bh, rot = bh, bw, 1 - rot
        for s in shelves:
            if s[2] + bw <= W and bh <= s[1]:
                places.append((i, s[2], s[0], rot))
                s[2] += bw
                break
        else:
            shelves.append([top, bh, bw])
            places.append((i, 0, top, rot))
            top += bh
    return places


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit("BOTNAME not set")
    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('r', encoding='ascii', newline='\n')
    sock.sendall((name + '\n').encode())
    while True:
        line = f.readline()
        if not line or line == 'TOURNAMENT_END\n':
            return
        parts = line.split()
        if parts[0] != 'ROUND':
            continue
        W, N = int(parts[2]), int(parts[3])
        boxes = []
        for _ in range(N):
            _, _, w, h = f.readline().split()
            boxes.append((int(w), int(h)))
        out = ''.join(f"PLACE {i} {x} {y} {r}\n" for i, x, y, r in shelf_pack(W, boxes))
        sock.sendall((out + 'END\n').encode())
        f.readline()
        f.readline()


if __name__ == '__main__':
    main()
