#!/usr/bin/env python3
"""
Visualize Round 2 (n=4 disks) of Knights of Hanoi for the top four bots,
arranged 2x2:  Claude (top-left)  Gemini (top-right)
               Kimi   (bottom-left) Grok   (bottom-right)

Outputs round2.mp4 and round2.png (animated PNG, full-canvas frames).

Usage:
    python3 visualize_round2.py                       # both outputs
    python3 visualize_round2.py --apng-only
    python3 visualize_round2.py --mp4-only
    python3 visualize_round2.py --frames-dir out/
    python3 visualize_round2.py --log results.log.1   # alternate log
"""
import argparse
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


# ── layout ────────────────────────────────────────────────────────────────────
CELL = 52
BOARD_W = 8 * CELL          # 416
RANK_LABEL_W = 22
FILE_LABEL_H = 22
BOARD_BLOCK_W = RANK_LABEL_W + BOARD_W
BOARD_BLOCK_H = BOARD_W + FILE_LABEL_H

PANEL_INNER_PAD = 14
PANEL_TITLE_H = 36
PANEL_STATS_H = 44
PANEL_W = BOARD_BLOCK_W + 2 * PANEL_INNER_PAD
PANEL_H = PANEL_TITLE_H + BOARD_BLOCK_H + PANEL_STATS_H + 2 * PANEL_INNER_PAD

HEADER_H = 74
PANEL_GAP = 22
OUTER_PAD = 24

CANVAS_W = 2 * PANEL_W + PANEL_GAP + 2 * OUTER_PAD
CANVAS_H = HEADER_H + 2 * PANEL_H + PANEL_GAP + 2 * OUTER_PAD

FPS = 4
HOLD_END_FRAMES = 14

# ── palette ───────────────────────────────────────────────────────────────────
BG = (18, 20, 26)
HEADER_BG = (10, 10, 16)
PANEL_BG = (28, 30, 38)
PANEL_BORDER = (70, 70, 84)

LIGHT_SQ = (232, 214, 176)
DARK_SQ = (140, 102, 66)
START_RING = (110, 180, 250)
GOAL_RING = (120, 230, 140)
LAST_HIGHLIGHT = (255, 220, 80)
LABEL_SQ_TEXT = (70, 60, 44)

DISK_PALETTE = [
    (110, 200, 240),
    (120, 160, 240),
    (200, 110, 210),
    (240, 110, 140),
    (250, 160, 80),
    (250, 220, 80),
]

TEXT = (235, 235, 240)
MUTED = (150, 150, 160)

# per-bot accent color
BOT_COLORS = {
    'claude_bot':      (110, 180, 250),   # blue
    'gemini_bot':      (140, 220, 130),   # green
    'kimi_bot':        (230, 130, 200),   # pink
    'grok_knight_bot': (240, 150, 80),    # orange
}
BOT_DISPLAY = {
    'claude_bot':      'claude_bot',
    'gemini_bot':      'gemini_bot',
    'kimi_bot':        'kimi_bot',
    'grok_knight_bot': 'grok_knight_bot',
}

DONE_GLOW = (120, 230, 140)


# ── font loader ───────────────────────────────────────────────────────────────
_FONT_CACHE = {}


def load_font(size, bold=False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else
        "/System/Library/Fonts/Supplemental/Arial.ttf",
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


# ── parsing & simulation ──────────────────────────────────────────────────────

def square_to_coord(s):
    f, r = s[0].upper(), s[1]
    return (int(r) - 1, ord(f) - ord('A'))    # (row, col), row 0 = rank 1


def parse_round2_from_log(log_path):
    text = open(log_path).read()
    m = re.search(r'--- ROUND 2:.*?(?=--- ROUND 3:)', text, re.DOTALL)
    if not m:
        sys.exit("Round 2 block not found in log.")
    block = m.group(0)

    bots = {}
    for bot in ('claude_bot', 'gemini_bot', 'kimi_bot', 'grok_knight_bot'):
        mv = re.search(rf'  {re.escape(bot)}: ([A-Ha-h0-9,]+)$', block, re.MULTILINE)
        mc = re.search(rf'  {re.escape(bot):<28}\s*\|\s*(\d+) moves', block)
        if not mv or not mc:
            sys.exit(f"Failed to parse {bot} in round 2")
        raw = mv.group(1)
        tokens = raw.split(',')
        moves = []
        for tok in tokens:
            src = square_to_coord(tok[:2])
            dst = square_to_coord(tok[2:4])
            moves.append((src, dst))
        bots[bot] = {
            'moves': moves,
            'count': int(mc.group(1)),
        }
    return bots


def simulate(moves, n):
    """Produce list of board states (one per step, 0..len(moves))."""
    board = {(0, 0): list(range(n, 0, -1))}
    states = [{'board': {k: list(v) for k, v in board.items()},
               'last_dst': None, 'move_idx': 0}]
    for i, (src, dst) in enumerate(moves):
        disk = board[src].pop()
        if not board[src]:
            del board[src]
        board.setdefault(dst, []).append(disk)
        states.append({
            'board': {k: list(v) for k, v in board.items()},
            'last_dst': dst,
            'move_idx': i + 1,
        })
    return states


# ── rendering ─────────────────────────────────────────────────────────────────

def draw_board(img, d, x0, y0, board, last_dst=None):
    """
    Draw an 8x8 chess board at (x0, y0) with the current disk placement.
    Board origin (0,0) = A1 = bottom-left square.
    """
    # file letters (bottom)
    f_font = load_font(12, bold=True)
    for c in range(8):
        letter = chr(ord('a') + c)
        lx = x0 + RANK_LABEL_W + c * CELL + CELL // 2
        ly = y0 + BOARD_W + 4
        tw, th = text_size(d, letter, f_font)
        d.text((lx - tw // 2, ly), letter, fill=MUTED, font=f_font)

    # rank numbers (left)
    r_font = load_font(12, bold=True)
    for r in range(8):
        num = str(r + 1)
        rank_draw_row = 7 - r
        rx = x0 + 4
        ry = y0 + rank_draw_row * CELL + CELL // 2
        tw, th = text_size(d, num, r_font)
        d.text((rx, ry - th // 2), num, fill=MUTED, font=r_font)

    # squares
    for r in range(8):
        for c in range(8):
            board_draw_row = 7 - r
            sx = x0 + RANK_LABEL_W + c * CELL
            sy = y0 + board_draw_row * CELL
            is_light = (r + c) % 2 == 1     # a1 is dark → (0+0)=0 even → dark
            fill = LIGHT_SQ if is_light else DARK_SQ
            d.rectangle([sx, sy, sx + CELL, sy + CELL], fill=fill)

    # highlight start (A1) and goal (H8)
    def ring(square, color, width=3):
        r, c = square
        board_draw_row = 7 - r
        sx = x0 + RANK_LABEL_W + c * CELL
        sy = y0 + board_draw_row * CELL
        d.rectangle([sx + 1, sy + 1, sx + CELL - 2, sy + CELL - 2],
                    outline=color, width=width)

    ring((0, 0), START_RING, width=3)
    ring((7, 7), GOAL_RING, width=3)

    # last-moved cell highlight
    if last_dst is not None:
        ring(last_dst, LAST_HIGHLIGHT, width=3)

    # disks on squares
    max_disk_size = 6    # palette allows up to size 6
    for (r, c), stack in board.items():
        if not stack:
            continue
        board_draw_row = 7 - r
        sx = x0 + RANK_LABEL_W + c * CELL
        sy = y0 + board_draw_row * CELL
        # draw disks bottom-up (largest first); stack[0] is bottom, stack[-1] top
        disk_h = 6
        # start from bottom of cell, stack upward
        for idx, disk in enumerate(stack):
            # disk width scales with disk number
            base_w = 16 + (disk - 1) * 6
            dw = min(CELL - 6, base_w)
            dh = disk_h
            dx = sx + (CELL - dw) // 2
            dy = sy + CELL - 5 - (idx + 1) * (disk_h + 1)
            color = DISK_PALETTE[(disk - 1) % len(DISK_PALETTE)]
            d.rectangle([dx, dy, dx + dw, dy + dh], fill=color,
                        outline=(20, 20, 28), width=1)
            # draw disk number if big enough
            if dw >= 18:
                small = load_font(9, bold=True)
                n = str(disk)
                tw, th = text_size(d, n, small)
                d.text((dx + (dw - tw) // 2 - 1, dy + (dh - th) // 2 - 1),
                       n, fill=(20, 20, 28), font=small)


def draw_panel(img, d, x0, y0, bot_name, state, total_moves, done):
    """
    Draw a single panel (box with title, board, stats) at (x0, y0).
    """
    # panel box
    d.rectangle([x0, y0, x0 + PANEL_W, y0 + PANEL_H],
                fill=PANEL_BG, outline=PANEL_BORDER, width=1)

    # title strip
    title_y = y0 + PANEL_INNER_PAD
    title_font = load_font(18, bold=True)
    subtitle_font = load_font(13)
    accent = BOT_COLORS.get(bot_name, TEXT)
    title = BOT_DISPLAY.get(bot_name, bot_name)
    d.text((x0 + PANEL_INNER_PAD, title_y), title, fill=accent, font=title_font)
    tw, _ = text_size(d, title, title_font)
    sub = f"total: {total_moves} moves"
    d.text((x0 + PANEL_INNER_PAD + tw + 14, title_y + 4),
           sub, fill=MUTED, font=subtitle_font)

    # board
    board_x = x0 + PANEL_INNER_PAD
    board_y = y0 + PANEL_INNER_PAD + PANEL_TITLE_H
    draw_board(img, d, board_x, board_y, state['board'],
               last_dst=state.get('last_dst'))

    # stats
    stats_y = board_y + BOARD_BLOCK_H + 8
    stats_font = load_font(16, bold=True)
    lbl_font = load_font(11, bold=True)
    move_idx = state['move_idx']
    d.text((x0 + PANEL_INNER_PAD, stats_y),
           "MOVE", fill=MUTED, font=lbl_font)
    d.text((x0 + PANEL_INNER_PAD, stats_y + 14),
           f"{move_idx} / {total_moves}",
           fill=TEXT, font=stats_font)

    if done:
        # "solved" banner on the right of stats
        banner_font = load_font(14, bold=True)
        bx = x0 + PANEL_W - PANEL_INNER_PAD - 110
        by = stats_y + 6
        d.rectangle([bx, by, bx + 110, by + 28], fill=DONE_GLOW,
                    outline=(255, 255, 255), width=1)
        txt = "SOLVED"
        tw, th = text_size(d, txt, banner_font)
        d.text((bx + (110 - tw) // 2, by + (28 - th) // 2 - 1),
               txt, fill=(20, 30, 20), font=banner_font)


def render_frame(step, bot_order, bot_data):
    """Render one frame at a given step index (bots that have finished stay frozen)."""
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    d = ImageDraw.Draw(img)

    # header
    d.rectangle([0, 0, CANVAS_W, HEADER_H], fill=HEADER_BG)
    title_font = load_font(26, bold=True)
    sub_font = load_font(13)
    d.text((OUTER_PAD, 14),
           "Knights of Hanoi  \u2014  Round 2  \u2014  n=4 disks, top 4 bots",
           fill=TEXT, font=title_font)
    d.text((OUTER_PAD, 46),
           "A1 (bottom-left, blue ring) \u2192 H8 (top-right, green ring). "
           "One frame per knight move; shorter solutions finish early.",
           fill=MUTED, font=sub_font)

    # 2x2 panels
    for idx, bot in enumerate(bot_order):
        row = idx // 2
        col = idx % 2
        px = OUTER_PAD + col * (PANEL_W + PANEL_GAP)
        py = HEADER_H + OUTER_PAD + row * (PANEL_H + PANEL_GAP)

        states = bot_data[bot]['states']
        total = bot_data[bot]['count']
        s = states[min(step, len(states) - 1)]
        done = step >= len(states) - 1
        draw_panel(img, d, px, py, bot, s, total, done)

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
    p.add_argument('--out-prefix', default='round2')
    p.add_argument('--frames-dir', default=None)
    p.add_argument('--mp4-only', action='store_true')
    p.add_argument('--apng-only', action='store_true')
    args = p.parse_args()

    bots = parse_round2_from_log(args.log)

    # 2x2 order: Claude TL, Gemini TR, Kimi BL, Grok BR
    bot_order = ['claude_bot', 'gemini_bot', 'kimi_bot', 'grok_knight_bot']
    bot_data = {}
    for bot in bot_order:
        moves = bots[bot]['moves']
        states = simulate(moves, n=4)
        bot_data[bot] = {'states': states, 'count': bots[bot]['count']}
        print(f"[+] {bot}: {len(moves)} moves, {len(states)} states")

    total_steps = max(len(bot_data[b]['states']) for b in bot_order)
    n_frames = total_steps + HOLD_END_FRAMES
    print(f"[+] Total frames: {n_frames} @ {FPS}fps "
          f"(≈{n_frames / FPS:.1f}s)")

    frames = []
    durations = []
    for step in range(total_steps):
        frames.append(render_frame(step, bot_order, bot_data))
        durations.append(int(1000 / FPS))
    for _ in range(HOLD_END_FRAMES):
        frames.append(render_frame(total_steps - 1, bot_order, bot_data))
        durations.append(int(1500 / FPS))

    # frames-dir mode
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
        tmpdir = tempfile.mkdtemp(prefix="knights_r2_")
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
