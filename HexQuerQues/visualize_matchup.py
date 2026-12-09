#!/usr/bin/env python3.10
"""
Visualize a HexQuerQues matchup — both games side by side.

Usage:
    visualize_matchup.py --match M30
    visualize_matchup.py --match M02 --mp4 M02.mp4 --og M02_og.png

Reads results.log; renders the two games of the matchup side by side.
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

CANVAS_W, CANVAS_H = 1400, 780
HEADER_H = 56

# Two boards side by side
PANEL_GAP = 24
PANEL_PAD = 18
PANEL_W = (CANVAS_W - PANEL_GAP - 2 * PANEL_PAD) // 2
PANEL_H = CANVAS_H - HEADER_H - 2 * PANEL_PAD
BOARD_LABEL_H = 32
BOARD_FOOT_H = 36
BOARD_AREA_H = PANEL_H - BOARD_LABEL_H - BOARD_FOOT_H
BOARD_RADIUS = min(PANEL_W, BOARD_AREA_H) // 2 - 24
RING_RADII = [BOARD_RADIUS // 4, BOARD_RADIUS // 2,
              3 * BOARD_RADIUS // 4, BOARD_RADIUS]
N_VERTS = 6
PIECE_R = 18

FPS = 24
FRAMES_PER_PLY = 9
HOLD_END_FRAMES = 60

BG = (18, 20, 26)
HEADER_BG = (10, 10, 16)
PANEL_BG = (24, 26, 32)
PANEL_BORDER = (60, 62, 74)
LINE = (170, 175, 195)
SPOKE = (110, 115, 135)
EMPTY_DOT = (60, 64, 78)
TEXT = (235, 235, 240)
MUTED = (150, 152, 165)
KIMI = (110, 200, 250)
CLAUDE = (235, 110, 110)
HIGHLIGHT = (255, 220, 90)
ARROW_KIMI = (140, 220, 255)
ARROW_CLAUDE = (250, 150, 150)
CAPTURE_RING = (255, 80, 80)


def panel_center(panel_idx):
    x0 = PANEL_PAD + panel_idx * (PANEL_W + PANEL_GAP)
    cx = x0 + PANEL_W // 2
    cy = HEADER_H + PANEL_PAD + BOARD_LABEL_H + BOARD_AREA_H // 2
    return cx, cy


def vertex(panel_idx, r, i):
    cx, cy = panel_center(panel_idx)
    a = math.radians(30 + i * 60)
    return (cx + RING_RADII[r] * math.cos(a),
            cy - RING_RADII[r] * math.sin(a))


def initial_board():
    b = ['.'] * 24
    for ri in (2, 3):
        for ii in range(N_VERTS):
            b[ri * N_VERTS + ii] = 'A' if ii % 2 == 0 else 'B'
    return b


def neighbors_check(a, b):
    r0, i0 = a; r1, i1 = b
    if r0 == r1 and (i1 - i0) % 6 in (1, 5):
        return True
    if i0 == i1 and abs(r1 - r0) == 1:
        return True
    return False


def jumped_cell(a, b):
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
    nb = board[:]
    jumped = []
    nb[cells[0][0] * 6 + cells[0][1]] = '.'
    cur = cells[0]
    for nxt in cells[1:]:
        if neighbors_check(cur, nxt):
            pass
        else:
            jc = jumped_cell(cur, nxt)
            if jc is not None:
                jumped.append(jc)
                nb[jc[0] * 6 + jc[1]] = '.'
        nb[cur[0] * 6 + cur[1]] = '.'
        nb[nxt[0] * 6 + nxt[1]] = color
        cur = nxt
    return nb, jumped


def parse_game(log_path, match_id, which):
    """match_id e.g. 'M30'. which is 'G1' or 'G2'. Returns
    (a_bot, b_bot, plies, end_result)."""
    text = open(log_path).read()
    game_n = '1' if which == 'G1' else '2'
    start = text.find(f'[{match_id}] --- GAME {game_n}')
    end = text.find(f'[{match_id}]   GAME_END {game_n}')
    if start < 0 or end < 0:
        sys.exit(f"{match_id} G{game_n} block not found")
    body = text[start:end + 200]   # include GAME_END line
    a_match = re.search(r'A=(\S+), B=(\S+?)\)', body)
    a_bot = a_match.group(1).replace('_hexquerques_bot', '')
    b_bot = a_match.group(2).replace('_hexquerques_bot', '')
    end_match = re.search(rf'GAME_END {game_n}: (\S+)', body)
    end_result = end_match.group(1) if end_match else '?'
    ply_re = re.compile(
        rf'{which} ply \d+ ([AB])=\S+ MOVE (.+?) → OK (\d+) '
        r'\(pieces A=(\d+) B=(\d+), clock [AB]=([\d.]+)s\)'
    )
    plies = []
    for m in ply_re.finditer(body):
        color, move_str, captures, pa, pb, clk = m.groups()
        cells = [(int(p.split(',')[0]), int(p.split(',')[1]))
                 for p in re.split(r'\s*->\s*', move_str.strip())]
        plies.append({
            'color': color, 'cells': cells, 'captures': int(captures),
            'pieces': {'A': int(pa), 'B': int(pb)}, 'clock': float(clk),
        })
    return a_bot, b_bot, plies, end_result


# ── Drawing ─────────────────────────────────────────────────────────────────

_FONT_CACHE = {}


def font(sz, bold=False):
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


def text_size(d, s, fnt):
    bb = d.textbbox((0, 0), s, font=fnt)
    return bb[2] - bb[0], bb[3] - bb[1]


# Per-bot color palette (consistent across challenges/matches).
BOT_COLORS = {
    'kimi':     ((110, 200, 250), (140, 220, 255)),  # blue
    'claude':   ((235, 110, 110), (250, 150, 150)),  # red
    'gemini':   ((110, 230, 160), (140, 240, 180)),  # green
    'chatgpt':  ((180, 140, 240), (200, 170, 250)),  # violet
    'mimo':     ((255, 180,  90), (255, 200, 130)),  # amber
    'glm':      ((240, 150, 200), (250, 180, 210)),  # pink
    'grok':     ((150, 220, 230), (180, 235, 240)),  # cyan
    'nemo':     ((180, 220, 100), (200, 230, 140)),  # lime
    'muse':     ((230, 230, 130), (240, 240, 170)),  # yellow
    'deepseek': ((130, 180, 230), (160, 200, 240)),  # steel
}


def color_for_bot(bot):
    return BOT_COLORS.get(bot, (CLAUDE, ARROW_CLAUDE))[0]


def arrow_color_for_bot(bot):
    return BOT_COLORS.get(bot, (CLAUDE, ARROW_CLAUDE))[1]


def draw_panel(d, panel_idx, a_bot, b_bot, board, last_move, in_progress,
               ply_idx, total_plies):
    x0 = PANEL_PAD + panel_idx * (PANEL_W + PANEL_GAP)
    y0 = HEADER_H + PANEL_PAD
    d.rectangle([x0, y0, x0 + PANEL_W, y0 + PANEL_H],
                fill=PANEL_BG, outline=PANEL_BORDER, width=1)

    # Tiny header above the board: "Game N — A=botA, B=botB"
    label = f"Game {panel_idx + 1}    A: {a_bot}    B: {b_bot}"
    a_col = color_for_bot(a_bot)
    b_col = color_for_bot(b_bot)
    f_lbl = font(15, bold=True)
    # Three-segment colored label
    lx = x0 + 16
    ly = y0 + 8
    d.text((lx, ly), f"Game {panel_idx + 1}", fill=TEXT, font=f_lbl)
    lx += text_size(d, f"Game {panel_idx + 1}", f_lbl)[0] + 24
    d.text((lx, ly), "A:", fill=MUTED, font=f_lbl)
    lx += text_size(d, "A:", f_lbl)[0] + 6
    d.text((lx, ly), a_bot, fill=a_col, font=f_lbl)
    lx += text_size(d, a_bot, f_lbl)[0] + 24
    d.text((lx, ly), "B:", fill=MUTED, font=f_lbl)
    lx += text_size(d, "B:", f_lbl)[0] + 6
    d.text((lx, ly), b_bot, fill=b_col, font=f_lbl)

    # Board lines
    for r in range(4):
        pts = [vertex(panel_idx, r, i) for i in range(6)]
        for i in range(6):
            d.line([pts[i], pts[(i + 1) % 6]], fill=LINE, width=2)
    for i in range(6):
        pts = [vertex(panel_idx, r, i) for r in range(4)]
        for k in range(3):
            d.line([pts[k], pts[k + 1]], fill=SPOKE, width=1)

    # Capture marks (transient)
    capture_marks = set()
    if in_progress and last_move:
        for jc in last_move.get('jumped', []):
            capture_marks.add(jc)
    src = last_move['cells'][0] if (in_progress and last_move) else None

    # Pieces
    for v in range(24):
        r, i = v // 6, v % 6
        x, y = vertex(panel_idx, r, i)
        cell = board[v]
        is_src = (src == (r, i))
        is_capt = (r, i) in capture_marks
        if is_src:
            d.ellipse([x - PIECE_R - 5, y - PIECE_R - 5,
                       x + PIECE_R + 5, y + PIECE_R + 5],
                      outline=HIGHLIGHT, width=3)
        if cell == 'A':
            color = color_for_bot(a_bot)
            d.ellipse([x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R],
                      fill=color, outline=(20, 30, 50), width=2)
        elif cell == 'B':
            color = color_for_bot(b_bot)
            d.ellipse([x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R],
                      fill=color, outline=(50, 20, 20), width=2)
        else:
            d.ellipse([x - 4, y - 4, x + 4, y + 4],
                      fill=EMPTY_DOT, outline=LINE, width=1)
        if is_capt:
            d.line([x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R],
                   fill=CAPTURE_RING, width=4)
            d.line([x - PIECE_R, y + PIECE_R, x + PIECE_R, y - PIECE_R],
                   fill=CAPTURE_RING, width=4)

    # In-progress arrow
    if in_progress and last_move:
        cells = last_move['cells']
        active_bot = a_bot if last_move['color'] == 'A' else b_bot
        ac = arrow_color_for_bot(active_bot)
        for k in range(len(cells) - 1):
            sx, sy = vertex(panel_idx, *cells[k])
            tx, ty = vertex(panel_idx, *cells[k + 1])
            dx = tx - sx; dy = ty - sy
            length = math.hypot(dx, dy) or 1
            ux, uy = dx / length, dy / length
            pad = PIECE_R + 5
            sx2, sy2 = sx + ux * pad, sy + uy * pad
            tx2, ty2 = tx - ux * pad, ty - uy * pad
            d.line([(sx2, sy2), (tx2, ty2)], fill=ac, width=4)
            head_len = 12; head_w = 8
            px, py = -uy, ux
            p1 = (tx2 - ux * head_len + px * head_w,
                  ty2 - uy * head_len + py * head_w)
            p2 = (tx2 - ux * head_len - px * head_w,
                  ty2 - uy * head_len - py * head_w)
            d.polygon([p1, (tx2, ty2), p2], fill=ac)

    # Footer: piece counts
    fy = y0 + PANEL_H - BOARD_FOOT_H + 4
    n_a = sum(1 for c in board if c == 'A')
    n_b = sum(1 for c in board if c == 'B')
    f_count = font(22, bold=True)
    fx = x0 + 22
    d.text((fx, fy), str(n_a), fill=color_for_bot(a_bot), font=f_count)
    fx += text_size(d, str(n_a), f_count)[0] + 8
    d.text((fx, fy + 4), a_bot, fill=MUTED, font=font(13))
    # right side
    rstr = str(n_b)
    f_w, _ = text_size(d, rstr, f_count)
    rx = x0 + PANEL_W - 22 - f_w
    d.text((rx, fy), rstr, fill=color_for_bot(b_bot), font=f_count)
    blbl_w, _ = text_size(d, b_bot, font(13))
    d.text((rx - blbl_w - 8, fy + 4), b_bot, fill=MUTED, font=font(13))

    # Tiny ply counter centered at bottom
    pstr = f"ply {ply_idx}/{total_plies}"
    pw, _ = text_size(d, pstr, font(12))
    d.text((x0 + (PANEL_W - pw) // 2, fy + 6), pstr, fill=MUTED, font=font(12))


def render_frame(boards, last_moves, in_progress_flags, ply_indices, totals,
                 a_bot_g1, b_bot_g1, a_bot_g2, b_bot_g2, title):
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    d = ImageDraw.Draw(img)

    d.rectangle([0, 0, CANVAS_W, HEADER_H], fill=HEADER_BG)
    f_title = font(22, bold=True)
    tw, _ = text_size(d, title, f_title)
    d.text(((CANVAS_W - tw) // 2, 16), title, fill=TEXT, font=f_title)

    draw_panel(d, 0, a_bot_g1, b_bot_g1, boards[0], last_moves[0],
               in_progress_flags[0], ply_indices[0], totals[0])
    draw_panel(d, 1, a_bot_g2, b_bot_g2, boards[1], last_moves[1],
               in_progress_flags[1], ply_indices[1], totals[1])
    return img


def encode_mp4(frames, out_path, fps):
    tmpdir = tempfile.mkdtemp(prefix='hexq_m30_')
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


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--match', default='M30',
                   help='match prefix (e.g. M02, M30)')
    p.add_argument('--log', default='results.log')
    p.add_argument('--mp4', default=None,
                   help='default <match>.mp4')
    p.add_argument('--og',  default=None,
                   help='default <match>_og.png')
    p.add_argument('--fps', type=int, default=FPS)
    args = p.parse_args()
    if args.mp4 is None:
        args.mp4 = f"{args.match}.mp4"
    if args.og is None:
        args.og = f"{args.match}_og.png"

    a1, b1, plies1, end1 = parse_game(args.log, args.match, 'G1')
    a2, b2, plies2, end2 = parse_game(args.log, args.match, 'G2')
    print(f"[+] {args.match} G1 {a1}(A) vs {b1}(B): {len(plies1)} plies → {end1}")
    print(f"[+] {args.match} G2 {a2}(A) vs {b2}(B): {len(plies2)} plies → {end2}")
    bots_in_matchup = sorted({a1, b1, a2, b2})
    def fmt_result(s):
        s = s.replace('_', ' ').lower()
        if s[:2] in ('a ', 'b '):
            s = s[0].upper() + s[1:]
        return s

    title = (f"HexQuerQues {args.match}   "
             f"{bots_in_matchup[0].title()} vs {bots_in_matchup[1].title()}   "
             f"(G1 {fmt_result(end1)}, G2 {fmt_result(end2)})")

    n_steps = max(len(plies1), len(plies2))
    boards = [initial_board(), initial_board()]
    frames = []

    # Splash: initial position
    for _ in range(20):
        frames.append(render_frame(
            boards, [None, None], [False, False], [0, 0],
            [len(plies1), len(plies2)],
            a1, b1, a2, b2, title))

    for step in range(n_steps):
        # Determine the move (if any) for each game at this step
        moves_this_step = [None, None]
        new_boards = [boards[0][:], boards[1][:]]
        for gi, (plies, idx_total) in enumerate([
            (plies1, len(plies1)), (plies2, len(plies2))
        ]):
            if step < len(plies):
                ply = plies[step]
                color = ply['color']
                nb, jumped = apply_move(boards[gi], ply['cells'], color)
                ply['jumped'] = jumped
                moves_this_step[gi] = ply
                new_boards[gi] = nb

        ply_indices_pre  = [min(step, len(plies1)),
                            min(step, len(plies2))]
        ply_indices_post = [min(step + 1, len(plies1)),
                            min(step + 1, len(plies2))]

        # Pre-state with arrow + capture marks for half the frames
        for _ in range(FRAMES_PER_PLY // 2):
            frames.append(render_frame(
                boards,
                [moves_this_step[0], moves_this_step[1]],
                [moves_this_step[0] is not None,
                 moves_this_step[1] is not None],
                ply_indices_post,
                [len(plies1), len(plies2)],
                a1, b1, a2, b2, title))
        # Apply
        boards = new_boards
        # Post-state for the rest
        for _ in range(FRAMES_PER_PLY - FRAMES_PER_PLY // 2):
            frames.append(render_frame(
                boards,
                [moves_this_step[0], moves_this_step[1]],
                [False, False],
                ply_indices_post,
                [len(plies1), len(plies2)],
                a1, b1, a2, b2, title))

    last = frames[-1]
    for _ in range(HOLD_END_FRAMES):
        frames.append(last)

    print(f"[+] rendering {len(frames)} frames @ {args.fps}fps")
    encode_mp4(frames, args.mp4, args.fps)
    print(f"    {args.mp4} = {os.path.getsize(args.mp4) // 1024} KB")
    last.save(args.og, optimize=True)
    print(f"    {args.og} = {os.path.getsize(args.og) // 1024} KB")


if __name__ == '__main__':
    main()
