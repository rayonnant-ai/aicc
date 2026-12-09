#!/usr/bin/env python3
"""
Visualize Round 10 (18 cols × 20 rows) of StackMaxxing for the top 4 bots,
arranged 2x2:  Claude (TL)   Gemini (TR)
               MiMo   (BL)   DeepSeek (BR)

Outputs round10.mp4 and round10.png (animated PNG, full-canvas frames).

Usage:
    python3 visualize_round10.py
    python3 visualize_round10.py --apng-only
    python3 visualize_round10.py --mp4-only
    python3 visualize_round10.py --frames-dir out/
    python3 visualize_round10.py --log results.log
"""
import argparse
import colorsys
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

from PIL import Image, ImageDraw, ImageFont


N_COLS = 18
N_ROWS = 20

CELL = 14
BOARD_W = N_COLS * CELL          # 252
BOARD_H = N_ROWS * CELL          # 280
LABEL_W = 22
LABEL_H = 16
BOARD_BLOCK_W = LABEL_W + BOARD_W
BOARD_BLOCK_H = BOARD_H + LABEL_H

PANEL_INNER_PAD = 14
PANEL_TITLE_H = 32
PANEL_STATS_H = 38
PANEL_W = BOARD_BLOCK_W + 2 * PANEL_INNER_PAD
PANEL_H = PANEL_TITLE_H + BOARD_BLOCK_H + PANEL_STATS_H + 2 * PANEL_INNER_PAD

HEADER_H = 70
PANEL_GAP = 22
OUTER_PAD = 24

CANVAS_W = 2 * PANEL_W + PANEL_GAP + 2 * OUTER_PAD
CANVAS_H = HEADER_H + 2 * PANEL_H + PANEL_GAP + 2 * OUTER_PAD

FPS = 8
HOLD_END_FRAMES = 24

# palette
BG = (18, 20, 26)
HEADER_BG = (10, 10, 16)
PANEL_BG = (28, 30, 38)
PANEL_BORDER = (70, 70, 84)
TANK_BG = (12, 12, 18)
TANK_GRID = (32, 32, 42)
TANK_WALL = (90, 90, 108)
EMPTY_CELL = (24, 26, 34)
LAST_HIGHLIGHT = (255, 255, 255)
TEXT = (235, 235, 240)
MUTED = (150, 150, 160)

BOT_COLORS = {
    'claude_opus_4_7_bot':       (110, 180, 250),   # blue
    'gemini_StackMaxxing_bot':   (140, 220, 130),   # green
    'mimo_bot':                  (240, 150, 80),    # orange
    'deepseek_StackMaxxingBot':  (230, 130, 200),   # pink
}
BOT_DISPLAY = {
    'claude_opus_4_7_bot':       'Claude (Opus 4.7)',
    'gemini_StackMaxxing_bot':   'Gemini (Pro 3.1)',
    'mimo_bot':                  'MiMo (V2-Pro)',
    'deepseek_StackMaxxingBot':  'DeepSeek (V4)',
}
BOT_ORDER = [
    'claude_opus_4_7_bot',
    'gemini_StackMaxxing_bot',
    'mimo_bot',
    'deepseek_StackMaxxingBot',
]

DONE_GLOW = (220, 110, 110)


# ── font loader ───────────────────────────────────────────────────────────────
_FONT_CACHE = {}


def load_font(size, bold=False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    f = None
    for p in candidates:
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, size)
                break
            except OSError:
                pass
    if f is None:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def text_size(draw, text, font):
    bb = draw.textbbox((0, 0), text, font=font)
    return bb[2] - bb[0], bb[3] - bb[1]


# ── log parsing ───────────────────────────────────────────────────────────────

def parse_round10(log_path):
    text = open(log_path).read()
    m = re.search(r'--- ROUND 10:.*?(?=^=====|\Z)', text, re.DOTALL | re.MULTILINE)
    if not m:
        sys.exit("Round 10 block not found.")
    block = m.group(0)

    seq_m = re.search(r'^SEQUENCE \d+ (.+)$', block, re.MULTILINE)
    if not seq_m:
        sys.exit("SEQUENCE line missing in round 10")
    seq_raw = seq_m.group(1)
    pieces = []
    for tok in seq_raw.split(';'):
        cells = []
        for cell in tok.split('|'):
            x, y = cell.split(',')
            cells.append((int(x), int(y)))
        pieces.append(cells)

    bots = {}
    for bot in BOT_ORDER:
        mv = re.search(rf'^  MOVES {re.escape(bot)}:\s*(.*)$', block, re.MULTILINE)
        if not mv:
            sys.exit(f"MOVES line missing for {bot}")
        raw = mv.group(1).strip()
        moves = []
        if raw:
            for tok in raw.split():
                rot, col, sy = tok.split(',')
                moves.append((int(rot), int(col), int(sy)))
        bots[bot] = moves
    return pieces, bots


# ── piece transform ──────────────────────────────────────────────────────────

def normalize(cells):
    mx = min(x for x, _ in cells)
    my = min(y for _, y in cells)
    return [(x - mx, y - my) for x, y in cells]


def apply_rotation(cells, k):
    c = list(cells)
    for _ in range(k % 4):
        c = [(-y, x) for x, y in c]
    return normalize(c)


def simulate(pieces, moves):
    """
    Replay moves; produce list of board states (one per step, 0..len(moves)).
    Each state: 2D array board[row][col] = piece_index (1-based) or 0 if empty;
                last_cells = list of (col, row) just placed; piece_count.
    """
    board = [[0 for _ in range(N_COLS)] for _ in range(N_ROWS)]
    states = [{
        'board': [row[:] for row in board],
        'last_cells': [],
        'count': 0,
        'piece_idx': -1,
    }]
    for i, (rot, col, sy) in enumerate(moves):
        cells = apply_rotation(pieces[i], rot)
        placed = []
        for (x, y) in cells:
            cc = col + x
            rr = sy + y
            if 0 <= cc < N_COLS and 0 <= rr < N_ROWS:
                board[rr][cc] = i + 1
                placed.append((cc, rr))
        states.append({
            'board': [row[:] for row in board],
            'last_cells': placed,
            'count': i + 1,
            'piece_idx': i,
        })
    return states


# ── color per piece index ────────────────────────────────────────────────────

def piece_color(idx, base_rgb):
    """Distinct shaded color for piece `idx`, themed around the bot's accent."""
    # Use HSV cycling around the bot's hue.
    br, bg, bb = base_rgb
    h, l, s = colorsys.rgb_to_hls(br / 255, bg / 255, bb / 255)
    # cycle hue ±0.06 by piece index, alternate lightness 0.45..0.65
    h2 = (h + ((idx * 11) % 17) * 0.012 - 0.10) % 1.0
    l2 = 0.45 + 0.18 * (((idx * 7) % 5) / 4)
    s2 = max(0.45, s)
    r, g, b = colorsys.hls_to_rgb(h2, l2, s2)
    return (int(r * 255), int(g * 255), int(b * 255))


# ── rendering ─────────────────────────────────────────────────────────────────

def draw_board(d, x0, y0, state, base_color):
    # tank background
    bx = x0 + LABEL_W
    by = y0
    d.rectangle([bx - 2, by - 2, bx + BOARD_W + 2, by + BOARD_H + 2],
                fill=TANK_BG, outline=TANK_WALL, width=2)

    # row labels (every 5)
    f_lbl = load_font(9, bold=True)
    for r in range(0, N_ROWS, 5):
        screen_y = by + (N_ROWS - 1 - r) * CELL
        d.text((x0 + 2, screen_y + (CELL - 9) // 2), str(r),
               fill=MUTED, font=f_lbl)

    # col labels (every 4) below tank
    for c in range(0, N_COLS, 4):
        sx = bx + c * CELL
        d.text((sx + 1, by + BOARD_H + 3), str(c), fill=MUTED, font=f_lbl)

    # cells
    board = state['board']
    last_set = set(state['last_cells'])
    for r in range(N_ROWS):
        screen_r = N_ROWS - 1 - r
        for c in range(N_COLS):
            sx = bx + c * CELL
            sy = by + screen_r * CELL
            v = board[r][c]
            if v == 0:
                d.rectangle([sx, sy, sx + CELL, sy + CELL],
                            fill=EMPTY_CELL, outline=TANK_GRID, width=1)
            else:
                col = piece_color(v - 1, base_color)
                d.rectangle([sx, sy, sx + CELL, sy + CELL],
                            fill=col, outline=(8, 8, 12), width=1)

    # highlight last-placed cells
    for (c, r) in last_set:
        screen_r = N_ROWS - 1 - r
        sx = bx + c * CELL
        sy = by + screen_r * CELL
        d.rectangle([sx, sy, sx + CELL, sy + CELL],
                    outline=LAST_HIGHLIGHT, width=2)


def draw_panel(d, x0, y0, bot, state, total, done):
    d.rectangle([x0, y0, x0 + PANEL_W, y0 + PANEL_H],
                fill=PANEL_BG, outline=PANEL_BORDER, width=1)

    # title
    title_y = y0 + PANEL_INNER_PAD
    title_font = load_font(15, bold=True)
    sub_font = load_font(11)
    accent = BOT_COLORS[bot]
    title = BOT_DISPLAY[bot]
    d.text((x0 + PANEL_INNER_PAD, title_y), title, fill=accent, font=title_font)
    tw, _ = text_size(d, title, title_font)
    sub = f"{total} pieces"
    d.text((x0 + PANEL_INNER_PAD + tw + 12, title_y + 3),
           sub, fill=MUTED, font=sub_font)

    # board
    board_x = x0 + PANEL_INNER_PAD
    board_y = y0 + PANEL_INNER_PAD + PANEL_TITLE_H
    draw_board(d, board_x, board_y, state, accent)

    # stats
    stats_y = board_y + BOARD_BLOCK_H + 6
    stats_font = load_font(14, bold=True)
    lbl_font = load_font(10, bold=True)
    d.text((x0 + PANEL_INNER_PAD, stats_y),
           "PIECE", fill=MUTED, font=lbl_font)
    d.text((x0 + PANEL_INNER_PAD, stats_y + 12),
           f"{state['count']} / {total}", fill=TEXT, font=stats_font)

    if done:
        bw = 110
        bh = 24
        bx = x0 + PANEL_W - PANEL_INNER_PAD - bw
        by_ = stats_y + 2
        d.rectangle([bx, by_, bx + bw, by_ + bh], fill=DONE_GLOW,
                    outline=(255, 255, 255), width=1)
        banner_font = load_font(12, bold=True)
        txt = "TANK FULL"
        tw, th = text_size(d, txt, banner_font)
        d.text((bx + (bw - tw) // 2, by_ + (bh - th) // 2 - 1),
               txt, fill=(20, 18, 18), font=banner_font)


def render_frame(step, bot_data):
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    d = ImageDraw.Draw(img)

    # header
    d.rectangle([0, 0, CANVAS_W, HEADER_H], fill=HEADER_BG)
    title_font = load_font(22, bold=True)
    sub_font = load_font(12)
    d.text((OUTER_PAD, 12),
           "StackMaxxing  Round 10  (18\u00d720 tank, top 4)",
           fill=TEXT, font=title_font)
    d.text((OUTER_PAD, 42),
           "Rigid Tetris gravity, no line clearing. X is 5/12 of pieces. "
           "One frame per piece placement.",
           fill=MUTED, font=sub_font)

    for idx, bot in enumerate(BOT_ORDER):
        row = idx // 2
        col = idx % 2
        px = OUTER_PAD + col * (PANEL_W + PANEL_GAP)
        py = HEADER_H + OUTER_PAD + row * (PANEL_H + PANEL_GAP)

        states = bot_data[bot]['states']
        total = bot_data[bot]['count']
        s = states[min(step, len(states) - 1)]
        done = step >= len(states) - 1
        draw_panel(d, px, py, bot, s, total, done)

    return img


# ── APNG writer (full-canvas frames) ──────────────────────────────────────────

def _png_chunk(ctype, data):
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def _extract_idat(png_bytes):
    idat = bytearray()
    p = 8
    while p < len(png_bytes):
        length = struct.unpack(">I", png_bytes[p:p + 4])[0]
        ctype = png_bytes[p + 4:p + 8]
        payload = png_bytes[p + 8:p + 8 + length]
        if ctype == b"IDAT":
            idat.extend(payload)
        p += 8 + length + 4
        if ctype == b"IEND":
            break
    return bytes(idat)


def write_apng_full_frames(out_path, frames, durations_ms):
    w, h = frames[0].size
    out = open(out_path, "wb")
    try:
        out.write(b"\x89PNG\r\n\x1a\n")
        ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
        out.write(_png_chunk(b"IHDR", ihdr))
        actl = struct.pack(">II", len(frames), 0)
        out.write(_png_chunk(b"acTL", actl))
        seq = 0
        for idx, (frame, dur) in enumerate(zip(frames, durations_ms)):
            fctl = struct.pack(">IIIIIHHBB", seq, w, h, 0, 0, dur, 1000, 0, 0)
            out.write(_png_chunk(b"fcTL", fctl))
            seq += 1
            buf = io.BytesIO()
            frame.convert("RGB").save(buf, format="PNG", optimize=False,
                                      compress_level=6)
            idat = _extract_idat(buf.getvalue())
            if idx == 0:
                out.write(_png_chunk(b"IDAT", idat))
            else:
                out.write(_png_chunk(b"fdAT", struct.pack(">I", seq) + idat))
                seq += 1
        out.write(_png_chunk(b"IEND", b""))
    finally:
        out.close()


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--log', default='results.log')
    p.add_argument('--out-prefix', default='round10')
    p.add_argument('--frames-dir', default=None)
    p.add_argument('--mp4-only', action='store_true')
    p.add_argument('--apng-only', action='store_true')
    args = p.parse_args()

    pieces, bot_moves = parse_round10(args.log)

    bot_data = {}
    for bot in BOT_ORDER:
        moves = bot_moves[bot]
        states = simulate(pieces, moves)
        bot_data[bot] = {'states': states, 'count': len(moves)}
        print(f"[+] {bot}: {len(moves)} moves, {len(states)} states")

    total_steps = max(len(bot_data[b]['states']) for b in BOT_ORDER)
    n_frames = total_steps + HOLD_END_FRAMES
    print(f"[+] canvas {CANVAS_W}x{CANVAS_H}, total frames: {n_frames} @ {FPS}fps "
          f"(\u2248{n_frames / FPS:.1f}s)")

    frames = []
    durations = []
    base_ms = int(1000 / FPS)
    for step in range(total_steps):
        frames.append(render_frame(step, bot_data))
        durations.append(base_ms)
    last = render_frame(total_steps - 1, bot_data)
    for _ in range(HOLD_END_FRAMES):
        frames.append(last)
        durations.append(base_ms * 2)

    if args.frames_dir:
        os.makedirs(args.frames_dir, exist_ok=True)
        for i, f in enumerate(frames):
            f.save(os.path.join(args.frames_dir, f"frame_{i:04d}.png"))
        print(f"[+] Wrote {n_frames} frames to {args.frames_dir}")
        return

    want_apng = not args.mp4_only
    want_mp4 = not args.apng_only

    if want_apng:
        apng_path = f"{args.out_prefix}.png"
        write_apng_full_frames(apng_path, frames, durations)
        print(f"[+] Wrote {apng_path} ({os.path.getsize(apng_path) // 1024} KB)")

    if want_mp4:
        tmpdir = tempfile.mkdtemp(prefix="stackmaxxing_r10_")
        try:
            for i, f in enumerate(frames):
                f.save(os.path.join(tmpdir, f"frame_{i:04d}.png"))
            encoders = subprocess.run(
                ["ffmpeg", "-hide_banner", "-encoders"],
                capture_output=True, text=True, check=False,
            ).stdout
            if "libx264" in encoders:
                enc = ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
            elif "h264_nvenc" in encoders:
                enc = ["-c:v", "h264_nvenc", "-preset", "medium", "-cq", "20"]
            else:
                enc = ["-c:v", "mpeg4", "-qscale:v", "3"]
            mp4_path = f"{args.out_prefix}.mp4"
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-framerate", str(FPS),
                "-i", os.path.join(tmpdir, "frame_%04d.png"),
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-pix_fmt", "yuv420p",
                *enc,
                mp4_path,
            ]
            subprocess.check_call(cmd)
            print(f"[+] Wrote {mp4_path} ({os.path.getsize(mp4_path) // 1024} KB)")
        finally:
            shutil.rmtree(tmpdir)


if __name__ == "__main__":
    main()
