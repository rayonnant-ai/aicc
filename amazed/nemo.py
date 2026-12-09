import socket
import sys
from collections import deque

HOST = 'localhost'
PORT = 7474
BOT_NAME = 'nemo_bot\n'  # include newline as per spec

# Directions
DIRS = {'U': (-1, 0), 'D': (1, 0), 'L': (0, -1), 'R': (0, 1)}
MOVE_CHARS = ['U', 'D', 'L', 'R']

class MazeClient:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((HOST, PORT))
        self.file = self.sock.makefile('rw', newline='\n')
        # internal map: (r, c) -> char
        self.map = {}
        # visited set (internal coordinates)
        self.visited = set()
        # current position (internal coordinates)
        self.r = 0
        self.c = 0
        # offset to convert internal to absolute (set after first teleport)
        self.offset_r = 0
        self.offset_c = 0
        self.absolute = False  # True once we know absolute coordinates via teleport
        self.round = 0
        self.steps = 0

    def send_name(self):
        self.file.write(BOT_NAME)
        self.file.flush()

    def read_line(self):
        line = self.file.readline()
        if not line:
            raise EOFError('Server closed connection')
        return line

    def read_view(self):
        """Read exactly 5 lines of view, each line includes newline."""
        view = []
        for _ in range(5):
            line = self.file.readline()
            if not line:
                raise EOFError('Server closed connection while reading view')
            view.append(line.rstrip('\n'))
        return view

    def update_map_from_view(self, view):
        """Update internal map with the 5x5 view centered at (self.r, self.c)."""
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                ch = view[dr + 2][dc + 2]
                abs_r = self.r + dr + self.offset_r
                abs_c = self.c + dc + self.offset_c
                if ch == '#':
                    self.map[(abs_r, abs_c)] = '#'
                elif ch in ' <>ABCDEFGHIJKLMNOPQRSTUVWXYZ':
                    # empty, start, exit, portal
                    self.map[(abs_r, abs_c)] = ch
                elif ch == '?':
                    # fog/unknown - we don't store anything; treat as unknown
                    pass
                else:
                    # Should not happen
                    pass

    def bfs_to_nearest_unknown(self):
        """Return a direction (char) that moves toward the nearest unknown cell
        that is not known to be a wall, using BFS over known non-wall cells.
        If none, return None."""
        start = (self.r, self.c)
        q = deque()
        q.append((start[0], start[1], []))
        visited_local = set()
        visited_local.add(start)
        while q:
            cr, cc, path = q.popleft()
            for dch, (dr, dc) in DIRS.items():
                nr, nc = cr + dr, cc + dc
                # If we already know this neighbor is a wall, skip
                if self.map.get((nr + self.offset_r, nc + self.offset_c)) == '#':
                    continue
                map_key = (nr + self.offset_r, nc + self.offset_c)
                if map_key not in self.map:
                    # Found frontier
                    if not path:
                        return dch
                    else:
                        return path[0]
                if (nr, nc) not in visited_local:
                    # Only add if we know it's not a wall
                    if self.map.get(map_key) != '#':
                        visited_local.add((nr, nc))
                        q.append((nr, nc, path + [dch]))
        return None

    def choose_move(self):
        """Decide next move. Prefer moving towards unknown; else random."""
        move = self.bfs_to_nearest_unknown()
        if move is None:
            # No frontier known; try a random direction that is not a known wall
            import random
            random.shuffle(MOVE_CHARS)
            for m in MOVE_CHARS:
                dr, dc = DIRS[m]
                nr, nc = self.r + dr, self.c + dc
                map_key = (nr + self.offset_r, nc + self.offset_c)
                if self.map.get(map_key) != '#':
                    return m
            # If all adjacent are known walls, just pick any (will hit wall)
            return MOVE_CHARS[0]
        return move

    def handle_teleport(self, line):
        """Parse TELEPORT line and adjust offset."""
        parts = line.strip().split()
        if len(parts) != 3 or parts[0] != 'TELEPORT':
            return False
        abs_r = int(parts[1])
        abs_c = int(parts[2])
        self.offset_r = abs_r - self.r
        self.offset_c = abs_c - self.c
        self.absolute = True
        return True

    def play_round(self):
        # Read ROUND line
        line = self.read_line()
        if not line.startswith('ROUND'):
            # Treat as first view line (should not happen per spec, but be safe)
            self.round = 0
            view_lines = [line.rstrip('\n')] + [self.file.readline().rstrip('\n') for _ in range(4)]
            self.update_map_from_view(view_lines)
        else:
            self.round = int(line.split()[1])
            view = self.read_view()
            self.update_map_from_view(view)

        # Main turn loop
        while True:
            move = self.choose_move()
            self.file.write(move + '\n')
            self.file.flush()
            self.steps += 1

            resp = self.read_line()
            if resp == 'WALL\n':
                dr, dc = DIRS[move]
                nr, nc = self.r + dr, self.c + dc
                self.map[(nr + self.offset_r, nc + self.offset_c)] = '#'
                continue
            if resp.startswith('TELEPORT'):
                if self.handle_teleport(resp):
                    view = self.read_view()
                    self.update_map_from_view(view)
                    continue
                else:
                    break
            if resp == 'DONE\n':
                parts = resp.strip().split()
                if len(parts) == 2:
                    server_steps = int(parts[1])
                break
            if resp == 'ELIMINATED\n':
                return
            # Otherwise resp is a view (5 lines)
            view_lines = [resp.rstrip('\n')] + [self.file.readline().rstrip('\n') for _ in range(4)]
            dr, dc = DIRS[move]
            self.r += dr
            self.c += dc
            self.visited.add((self.r, self.c))
            self.update_map_from_view(view_lines)

    def close(self):
        self.file.close()
        self.sock.close()

def main():
    client = MazeClient()
    try:
        client.send_name()
        while True:
            client.play_round()
    except EOFError:
        pass
    finally:
        client.close()

if __name__ == '__main__':
    main()
