# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
# bot author: GPT-4o
import os
import sys
import socket
import time

class Skyline:
    __slots__ = ('W', 'segments')
    def __init__(self, W):
        self.W = W
        self.segments = [(0, W, 0)]  # (x1, x2, y)

    def _max_height(self, x1, x2):
        """Return maximum skyline height in [x1, x2]."""
        max_h = 0
        for seg_x1, seg_x2, seg_y in self.segments:
            if seg_x2 <= x1:
                continue
            if seg_x1 >= x2:
                break
            if seg_y > max_h:
                max_h = seg_y
        return max_h

    def find_best_position(self, w, h):
        """Find (x, y) that minimizes y for a box of width w, height h."""
        best_y = None
        best_x = None
        # Candidate x positions: segment boundaries and segment_right - w
        candidates = set()
        candidates.add(0)
        candidates.add(self.W - w)
        for seg_x1, seg_x2, _ in self.segments:
            candidates.add(seg_x1)
            cand = seg_x2 - w
            if 0 <= cand <= self.W - w:
                candidates.add(cand)
        for x in candidates:
            if x < 0 or x + w > self.W:
                continue
            y = self._max_height(x, x + w)
            if best_y is None or y < best_y or (y == best_y and x < best_x):
                best_y = y
                best_x = x
        return best_x, best_y

    def place_box(self, x, w, h, y):
        """Update skyline after placing box at (x, y) with size (w, h)."""
        new_segments = []
        i = 0
        n = len(self.segments)
        # Add segments before x
        while i < n and self.segments[i][1] <= x:
            new_segments.append(self.segments[i])
            i += 1
        # Split segment at x if needed
        if i < n and self.segments[i][0] < x < self.segments[i][1]:
            seg_x1, seg_x2, seg_y = self.segments[i]
            new_segments.append((seg_x1, x, seg_y))
            self.segments[i] = (x, seg_x2, seg_y)
        # Now segments[i] starts at x (or i == n)
        # Add the new box segment
        new_top = y + h
        new_segments.append((x, x + w, new_top))
        # Skip segments that are completely covered by [x, x+w]
        while i < n and self.segments[i][1] <= x + w:
            i += 1
        # Split segment at x+w if needed
        if i < n and self.segments[i][0] < x + w < self.segments[i][1]:
            seg_x1, seg_x2, seg_y = self.segments[i]
            new_segments.append((x + w, seg_x2, seg_y))
            i += 1
        # Add remaining segments
        while i < n:
            new_segments.append(self.segments[i])
            i += 1
        # Merge adjacent segments with same height
        merged = []
        for seg in new_segments:
            if merged and merged[-1][2] == seg[2] and merged[-1][1] == seg[0]:
                merged[-1] = (merged[-1][0], seg[1], seg[2])
            else:
                merged.append(seg)
        self.segments = merged

def pack_boxes(boxes, W, sort_key, orientation_strategy):
    """
    boxes: list of (w, h, idx)
    sort_key: function to sort boxes
    orientation_strategy: 'both' (try both orientations per box), 'original', 'rotate_if_wider'
    Returns: placements dict {idx: (x, y, rot)}, L, S
    """
    sorted_boxes = sorted(boxes, key=sort_key)
    skyline = Skyline(W)
    placements = {}
    for w, h, idx in sorted_boxes:
        best = None
        if orientation_strategy == 'both':
            # Try both orientations
            for rot, (ww, hh) in enumerate([(w, h), (h, w)]):
                if ww > W:
                    continue
                x, y = skyline.find_best_position(ww, hh)
                if best is None or y < best[1] or (y == best[1] and x < best[0]):
                    best = (x, y, rot, ww, hh)
        elif orientation_strategy == 'original':
            if w <= W:
                x, y = skyline.find_best_position(w, h)
                best = (x, y, 0, w, h)
        elif orientation_strategy == 'rotate_if_wider':
            # Rotate so that width <= height? Actually we want to fit width in W.
            # Try both but prefer orientation with smaller width? Not sure.
            # We'll just try both and pick lower y.
            for rot, (ww, hh) in enumerate([(w, h), (h, w)]):
                if ww > W:
                    continue
                x, y = skyline.find_best_position(ww, hh)
                if best is None or y < best[1] or (y == best[1] and x < best[0]):
                    best = (x, y, rot, ww, hh)
        if best is None:
            # Should not happen because w_i <= W and h_i <= W, but rotation might exceed W? Actually both dimensions <= W per spec.
            # Fallback: place at (0, current max height) with original orientation if fits.
            x, y = skyline.find_best_position(w, h)
            best = (x, y, 0, w, h)
        x, y, rot, ww, hh = best
        skyline.place_box(x, ww, hh, y)
        placements[idx] = (x, y, rot)
    # Compute L and S
    L = 0
    S = 0
    for idx, (x, y, rot) in placements.items():
        w, h = boxes[idx][0], boxes[idx][1]
        if rot == 1:
            w, h = h, w
        top = y + h
        if top > L:
            L = top
        S += top
    return placements, L, S

def solve_round(boxes, W):
    """Try multiple strategies and return best placements."""
    strategies = [
        (lambda b: (-max(b[0], b[1]), -min(b[0], b[1])), 'both'),
        (lambda b: (-b[0]*b[1], -max(b[0], b[1])), 'both'),
        (lambda b: (-b[1], -b[0]), 'both'),  # sort by height descending
        (lambda b: (-b[0], -b[1]), 'both'),  # sort by width descending
        (lambda b: (-max(b[0], b[1]), -min(b[0], b[1])), 'rotate_if_wider'),
    ]
    best_placements = None
    best_L = None
    best_S = None
    for sort_key, orient in strategies:
        placements, L, S = pack_boxes(boxes, W, sort_key, orient)
        if best_L is None or L < best_L or (L == best_L and S < best_S):
            best_L = L
            best_S = S
            best_placements = placements
    return best_placements

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    # Use makefile for line reading
    rfile = sock.makefile('r', encoding='ascii')
    wfile = sock.makefile('w', encoding='ascii')
    # Send botname
    wfile.write(botname + '\n')
    wfile.flush()
    while True:
        line = rfile.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        if line == 'TOURNAMENT_END':
            break
        if line.startswith('ROUND'):
            parts = line.split()
            round_num = int(parts[1])
            W = int(parts[2])
            N = int(parts[3])
            boxes = []
            for _ in range(N):
                box_line = rfile.readline().strip()
                _, idx, w, h = box_line.split()
                boxes.append((int(w), int(h), int(idx)))
            # Solve
            placements = solve_round(boxes, W)
            # Output PLACE lines in index order
            for idx in range(N):
                x, y, rot = placements[idx]
                wfile.write(f'PLACE {idx} {x} {y} {rot}\n')
            wfile.write('END\n')
            wfile.flush()
            # Read result lines
            result = rfile.readline().strip()
            end_round = rfile.readline().strip()
            # We could parse result for debugging, but not needed.
        else:
            # Unexpected line, ignore?
            pass
    sock.close()

if __name__ == '__main__':
    main()
