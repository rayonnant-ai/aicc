"""ThinIce baseline: plays a random legal move. Not a contestant."""
import os
import random
import socket
import sys

DIRS = {'N': (-1, 0), 'E': (0, 1), 'S': (1, 0), 'W': (0, -1)}


class Board:
    """g[r][c]: -1 rock, 0 water, 1..4 ice durability."""
    def __init__(self, rows):
        self.H, self.W = len(rows), len(rows[0])
        self.g = []
        self.pos = {}
        for r, row in enumerate(rows):
            line = []
            for c, ch in enumerate(row):
                if ch in 'AB':
                    self.pos[ch] = (r, c)
                    line.append(4)
                elif ch == '#':
                    line.append(-1)
                else:
                    line.append(int(ch))
            self.g.append(line)

    def slide(self, who, d):
        other = self.pos['B' if who == 'A' else 'A']
        dr, dc = DIRS[d]
        r, c = self.pos[who]
        worn = []
        while True:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < self.H and 0 <= nc < self.W) or self.g[nr][nc] <= 0 or (nr, nc) == other:
                break
            worn.append((r, c))
            r, c = nr, nc
        return ((r, c), worn) if worn else None

    def legal(self, who):
        return [d for d in 'NESW' if self.slide(who, d)]

    def apply(self, who, d):
        end, worn = self.slide(who, d)
        for r, c in worn:
            self.g[r][c] -= 1
        self.pos[who] = end


def choose(board, me, ms_left):
    return random.choice(board.legal(me))


def main(choose_fn=choose):
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((name + '\n').encode())
    f = sock.makefile('r', encoding='ascii', newline='\n')
    board, me = None, None
    while True:
        line = f.readline()
        if not line or line == 'TOURNAMENT_END\n':
            break
        parts = line.split()
        if parts[0] == 'GAME':
            H, me = int(parts[3]), parts[4]
            rows = [f.readline().split()[1] for _ in range(H)]
            board = Board(rows)
        elif parts[0] == 'TURN':
            opp = 'B' if me == 'A' else 'A'
            if parts[1] != '-':
                board.apply(opp, parts[1])
            d = choose_fn(board, me, int(parts[2]))
            board.apply(me, d)
            sock.sendall(f"MOVE {d}\n".encode())
    sock.close()


if __name__ == '__main__':
    main()
