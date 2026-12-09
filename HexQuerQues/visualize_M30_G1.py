#!/usr/bin/env python3.10
"""
Visualize HexQuerQues M30 Game 1 (Kimi vs Claude, Kimi=A).

Outputs:
    M30_G1.mp4    — animation of all moves in game 1
    M30_G1_og.png — 1200x630 still showing the final reachable position

Game 1 ends in DRAW (4-4 captures) by 40-ply quiet rule. Highlights:
- ply 0/0/1/2: opening slide-then-trade exchange (each side captures 1)
- ply 7-12: another exchange that drops both sides to 2 pieces
- ply 13: Kimi's spectacular chain capture (3,4 -> 3,0 -> 3,2) takes 2 in one move
- ply 14-36: 23-ply shuffle stalemate as both refuse to enter losing positions
"""
import argparse
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

# ── Layout ──────────────────────────────────────────────────────────────────
CANVAS_W, CANVAS_H = 1100, 780
HEADER_H = 80
PANEL_W = 720
PANEL_H = CANVAS_H - HEADER_H - 20
SIDE_W = CANVAS_W - PANEL_W - 30
BOARD_CX = 10 + PANEL_W // 2
BOARD_CY = HEADER_H + PANEL_H // 2
RING_RADII = [70, 140, 210, 280]
N_VERTS = 6
PIECE_R = 22

# Animation
FPS = 24
FRAMES_PER_PLY = 10        # ~0.42s per ply
HOLD_END_FRAMES = 60       # 2.5s on the final position

# Palette
BG = (18, 20, 26)
HEADER_BG = (10, 10, 16)
PANEL_BG = (24, 26, 32)
PANEL_BORDER = (60, 62, 74)
LINE = (170, 175, 195)
SPOKE = (110, 115, 135)
EMPTY_DOT = (60, 64, 78)
TEXT = (235, 235, 240)
MUTED = (150, 152, 165)
PIECE_A = (110, 200, 250)   # Kimi (color A in this game)
PIECE_B = (235, 110, 110)   # Claude
HIGHLIGHT = (255, 220, 90)  # source highlight
ARROW_A = (140, 220, 255)
ARROW_B = (250, 150, 150)
CAPTURE_RING = (255, 80, 80)


def vertex(r, i):
    a = math.radians(30 + i * 60)
    return (BOARD_CX + RING_RADII[r] * math.cos(a),
            BOARD_CY - RING_RADII[r] * math.sin(a))


def initial_board():
    b = ['.'] * 24
    for ri in (2, 3):
        for ii in range(N_VERTS):
            b[ri * N_VERTS + ii] = 'A' if ii % 2 == 0 else 'B'
    return b


# ── Move parsing ────────────────────────────────────────────────────────────

PLY_RE = re.compile(
    r'G1 ply \d+ ([AB])=\S+ MOVE (.+?) → OK (\d+) \(pieces A=(\d+) B=(\d+),'
    r' clock [AB]=([\d.]+)s\)'
)


def parse_moves(log_path):
    """Return list of dicts for game 1 plies."""
    text = open(log_path).read()
    # Restrict to M30 game 1 region.
    start = text.find('[M30] --- GAME 1')
    end = text.find('[M30]   GAME_END 1')
    if start < 0 or end < 0:
        sys.exit("M30 G1 block not found")
    body = text[start:end]
    plies = []
    for m in PLY_RE.finditer(body):
        color, move_str, captures, pa, pb, clk = m.groups()
        cells = [(int(p.split(',')[0]), int(p.split(',')[1]))
                 for p in re.split(r'\s*->\s*', move_str.strip())]
        plies.append({
            'color': color,
            'cells': cells,
            'captures': int(captures),
            'pieces': {'A': int(pa), 'B': int(pb)},
            'clock_color': color,
            'clock': float(clk),
        })
    return plies


# ── Move application ───────────────────────────────────────────────────────

def neighbors_idx(r, i):
    return [(r, (i + 1) % 6), (r, (i - 1) % 6)] + \
           ([(r - 1, i)] if r > 0 else []) + \
           ([(r + 1, i)] if r < 3 else [])


def is_neighbor(a, b):
    r0, i0 = a
    r1, i1 = b
    if r0 == r1 and (i1 - i0) % 6 in (1, 5):
        return True
    if i0 == i1 and abs(r1 - r0) == 1:
        return True
    return False


def jumped_cell(a, b):
    """For a jump from a=(r0,i0) to b=(r1,i1), return the middle cell."""
    r0, i0 = a; r1, i1 = b
    if r0 == r1:
        d = (i1 - i0) % 6
        if d == 2:
            return (r0, (i0 + 1) % 6)
        if d == 4:
            return (r0, (i0 - 1) % 6)
    if i0 == i1 and abs(r1 - r0) == 2:
        return ((r0 + r1) // 2, i0)
    return None


def apply_move(board, cells, color):
    """Returns (new_board, list_of_jumped_cells)."""
    nb = board[:]
    jumped = []
    nb[cells[0][0] * 6 + cells[0][1]] = '.'
    cur = cells[0]
    for nxt in cells[1:]:
        if is_neighbor(cur, nxt):
            # slide
            pass
        else:
            jr, ji = jumped_cell(cur, nxt)
            jumped.append((jr, ji))
            nb[jr * 6 + ji] = '.'
        nb[nxt[0] * 6 + nxt[1]] = color
        nb[cur[0] * 6 + cur[1]] = '.'
        cur = nxt
    nb[cur[0] * 6 + cur[1]] = color
    return nb, jumped


# ── Rendering ───────────────────────────────────────────────────────────────

_FONT_CACHE = {}


def load_font(sz, bold=False):
    key = (sz, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    p = ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold
         else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    if os.path.exists(p):
        f = ImageFont.truetype(p, sz)
    else:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def text_size(d, s, font):
    bb = d.textbbox((0, 0), s, font=font)
    return bb[2] - bb[0], bb[3] - bb[1]


def draw_board_lines(d):
    # Concentric hexagon outlines
    for r in range(4):
        pts = [vertex(r, i) for i in range(6)]
        for i in range(6):
            d.line([pts[i], pts[(i + 1) % 6]], fill=LINE, width=2)
    # Radial spokes
    for i in range(6):
        pts = [vertex(r, i) for r in range(4)]
        for k in range(3):
            d.line([pts[k], pts[k + 1]], fill=SPOKE, width=1)


def draw_pieces(d, board, source_highlight=None, capture_marks=None):
    capture_marks = capture_marks or set()
    for v in range(24):
        r, i = v // 6, v % 6
        x, y = vertex(r, i)
        cell = board[v]
        is_src = (source_highlight == (r, i))
        is_capt = (r, i) in capture_marks

        # Highlight halo on source
        if is_src:
            d.ellipse([x - PIECE_R - 6, y - PIECE_R - 6,
                       x + PIECE_R + 6, y + PIECE_R + 6],
                      outline=HIGHLIGHT, width=3)

        if cell == 'A':
            d.ellipse([x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R],
                      fill=PIECE_A, outline=(20, 30, 50), width=2)
        elif cell == 'B':
            d.ellipse([x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R],
                      fill=PIECE_B, outline=(50, 20, 20), width=2)
        else:
            d.ellipse([x - 5, y - 5, x + 5, y + 5],
                      fill=EMPTY_DOT, outline=LINE, width=1)

        if is_capt:
            # X-mark over a piece about to be captured
            d.line([x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R],
                   fill=CAPTURE_RING, width=4)
            d.line([x - PIECE_R, y + PIECE_R, x + PIECE_R, y - PIECE_R],
                   fill=CAPTURE_RING, width=4)


def draw_arrow(d, src, dst, color, width=4):
    sx, sy = vertex(*src)
    tx, ty = vertex(*dst)
    # Arrow body: shrink endpoints inside the piece radius
    dx = tx - sx; dy = ty - sy
    length = math.hypot(dx, dy)
    if length == 0:
        return
    ux, uy = dx / length, dy / length
    # Pull endpoints in by piece radius + 6
    pad = PIECE_R + 6
    sx2, sy2 = sx + ux * pad, sy + uy * pad
    tx2, ty2 = tx - ux * pad, ty - uy * pad
    d.line([(sx2, sy2), (tx2, ty2)], fill=color, width=width)
    # Arrowhead
    head_len = 14
    head_w = 10
    px, py = -uy, ux
    p1 = (tx2 - ux * head_len + px * head_w, ty2 - uy * head_len + py * head_w)
    p2 = (tx2 - ux * head_len - px * head_w, ty2 - uy * head_len - py * head_w)
    d.polygon([p1, (tx2, ty2), p2], fill=color)


def render_frame(board, ply_idx, total_plies, last_move, in_progress,
                 stats, title):
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    d = ImageDraw.Draw(img)

    # Header
    d.rectangle([0, 0, CANVAS_W, HEADER_H], fill=HEADER_BG)
    d.text((30, 14), title, fill=TEXT, font=load_font(26, bold=True))
    d.text((30, 50),
           "Kimi (A=blue) vs Claude (B=red) — M30 Game 1, ends DRAW (4-4 captures)",
           fill=MUTED, font=load_font(13))

    # Progress bar
    d.rectangle([30, HEADER_H - 8, CANVAS_W - 30, HEADER_H - 4],
                fill=(40, 40, 50))
    if total_plies > 0:
        prog = min(1.0, ply_idx / total_plies)
        d.rectangle([30, HEADER_H - 8,
                     30 + int((CANVAS_W - 60) * prog), HEADER_H - 4],
                    fill=(180, 180, 200))

    # Board panel
    d.rectangle([10, HEADER_H, 10 + PANEL_W, HEADER_H + PANEL_H],
                fill=PANEL_BG, outline=PANEL_BORDER, width=1)
    draw_board_lines(d)

    # Capture marks (transient: only on the in-progress frame)
    capture_marks = set()
    if in_progress and last_move:
        for jc in last_move.get('jumped', []):
            capture_marks.add(jc)
    src = last_move['cells'][0] if (in_progress and last_move) else None
    draw_pieces(d, board, source_highlight=src, capture_marks=capture_marks)

    # In-progress arrow
    if in_progress and last_move:
        cells = last_move['cells']
        color = last_move['color']
        arrow_color = ARROW_A if color == 'A' else ARROW_B
        for k in range(len(cells) - 1):
            draw_arrow(d, cells[k], cells[k + 1], arrow_color, width=5)

    # Side panel
    sx = 10 + PANEL_W + 20
    sy = HEADER_H
    d.rectangle([sx, sy, sx + SIDE_W - 30, sy + PANEL_H],
                fill=PANEL_BG, outline=PANEL_BORDER, width=1)

    f_b = lambda s: load_font(s, bold=True)
    f_r = lambda s: load_font(s, bold=False)

    py = sy + 16
    d.text((sx + 18, py), "PLY", fill=MUTED, font=f_b(11))
    d.text((sx + 18, py + 12), f"{ply_idx}/{total_plies}",
           fill=TEXT, font=f_b(28))
    py += 60

    d.text((sx + 18, py), "PIECES", fill=MUTED, font=f_b(11))
    d.text((sx + 18, py + 12), "Kimi (A)",
           fill=PIECE_A, font=f_b(14))
    d.text((sx + 110, py + 12), str(stats['pieces']['A']),
           fill=TEXT, font=f_b(20))
    d.text((sx + 18, py + 36), "Claude (B)",
           fill=PIECE_B, font=f_b(14))
    d.text((sx + 110, py + 36), str(stats['pieces']['B']),
           fill=TEXT, font=f_b(20))
    py += 70

    d.text((sx + 18, py), "CAPTURES", fill=MUTED, font=f_b(11))
    d.text((sx + 18, py + 12), f"A {stats['captures_a']} | B {stats['captures_b']}",
           fill=TEXT, font=f_b(18))
    py += 50

    d.text((sx + 18, py), "CLOCKS", fill=MUTED, font=f_b(11))
    d.text((sx + 18, py + 12), f"A {stats['clock_a']:5.2f}s",
           fill=PIECE_A if stats['clock_a'] > 10 else (240, 130, 130),
           font=f_r(15))
    d.text((sx + 18, py + 32), f"B {stats['clock_b']:5.2f}s",
           fill=PIECE_B if stats['clock_b'] > 10 else (240, 100, 100),
           font=f_r(15))
    py += 70

    d.text((sx + 18, py), "LAST MOVE", fill=MUTED, font=f_b(11))
    if last_move:
        cells_str = ' → '.join(f"{r},{i}" for r, i in last_move['cells'])
        col = PIECE_A if last_move['color'] == 'A' else PIECE_B
        d.text((sx + 18, py + 12), last_move['color'],
               fill=col, font=f_b(16))
        d.text((sx + 38, py + 12), cells_str, fill=TEXT, font=f_r(13))
        if last_move['captures'] > 0:
            d.text((sx + 18, py + 32),
                   f"+{last_move['captures']} capture"
                   + ("s" if last_move['captures'] > 1 else ""),
                   fill=CAPTURE_RING, font=f_b(13))
    py += 60

    return img


def encode_mp4(frames, out_path, fps):
    tmpdir = tempfile.mkdtemp(prefix='hexq_m30g1_')
    try:
        for i, f in enumerate(frames):
            f.save(os.path.join(tmpdir, f'frame_{i:04d}.png'))
        encoders = subprocess.run(
            ['ffmpeg', '-hide_banner', '-encoders'],
            capture_output=True, text=True, check=False).stdout
        if 'libx264' in encoders:
            enc = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '20']
        elif 'h264_nvenc' in encoders:
            enc = ['-c:v', 'h264_nvenc', '-preset', 'medium', '-cq', '22']
        else:
            enc = ['-c:v', 'mpeg4', '-qscale:v', '3']
        cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
               '-framerate', str(fps),
               '-i', os.path.join(tmpdir, 'frame_%04d.png'),
               '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2',
               '-pix_fmt', 'yuv420p',
               *enc, out_path]
        subprocess.check_call(cmd)
    finally:
        shutil.rmtree(tmpdir)


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--log', default='results.log')
    p.add_argument('--mp4', default='M30_G1.mp4')
    p.add_argument('--og',  default='M30_G1_og.png')
    p.add_argument('--fps', type=int, default=FPS)
    args = p.parse_args()

    plies = parse_moves(args.log)
    print(f"[+] parsed {len(plies)} plies in M30 G1")

    board = initial_board()
    captures_a = 0
    captures_b = 0
    clocks = {'A': 30.0, 'B': 30.0}
    frames = []

    title = "HexQuerQues M30 — Kimi vs Claude — Game 1"

    # Initial frame (pre-move)
    init_stats = {
        'pieces': {'A': 6, 'B': 6},
        'captures_a': 0, 'captures_b': 0,
        'clock_a': 30.0, 'clock_b': 30.0,
    }
    for _ in range(20):  # 0.83s splash on initial position
        frames.append(render_frame(board, 0, len(plies), None, False,
                                    init_stats, title))

    for idx, ply in enumerate(plies, 1):
        # Compute jumped cells
        new_board, jumped = apply_move(board, ply['cells'], ply['color'])
        ply['jumped'] = jumped
        col = ply['color']
        if col == 'A':
            captures_a += ply['captures']
        else:
            captures_b += ply['captures']
        clocks[col] = ply['clock']

        # In-progress frames: source highlighted, arrow drawn, jumped marked
        in_progress_stats = {
            'pieces': ply['pieces'],
            'captures_a': captures_a, 'captures_b': captures_b,
            'clock_a': clocks['A'], 'clock_b': clocks['B'],
        }
        # Show pre-state with highlight + arrow + capture X marks for half the frames
        for _ in range(FRAMES_PER_PLY // 2):
            frames.append(render_frame(board, idx, len(plies), ply, True,
                                        in_progress_stats, title))
        # Apply move; show new state for the rest
        board = new_board
        for _ in range(FRAMES_PER_PLY - FRAMES_PER_PLY // 2):
            frames.append(render_frame(board, idx, len(plies), ply, False,
                                        in_progress_stats, title))

    # Hold final
    last = frames[-1]
    for _ in range(HOLD_END_FRAMES):
        frames.append(last)

    print(f"[+] rendering {len(frames)} frames @ {args.fps}fps")
    encode_mp4(frames, args.mp4, args.fps)
    print(f"    {args.mp4} = {os.path.getsize(args.mp4) // 1024} KB")

    # OG still: final position
    last.save(args.og, optimize=True)
    print(f"    {args.og} = {os.path.getsize(args.og) // 1024} KB")


if __name__ == '__main__':
    main()
