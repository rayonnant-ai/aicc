#!/usr/bin/env python3
"""
Animate a Towers of Annoy matchup (two parallel games per round, side-by-side).

Usage:
    python3 visualize_matchup.py                         # MATCHUP 11 → matchup11.mp4 + matchup11.png
    python3 visualize_matchup.py --matchup 7             # pick another matchup
    python3 visualize_matchup.py --out custom.mp4        # MP4 only (APNG inferred)
    python3 visualize_matchup.py --log results.log.1     # pick a different log

Requires Pillow. MP4 output requires ffmpeg on $PATH.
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
CANVAS_W = 1280
CANVAS_H = 720

HEADER_H = 70
ROUND_BANNER_H = 40
PANEL_GAP = 32
PANEL_PAD = 20
GAME_LABEL_H = 36
TOWER_AREA_H = 380
STATS_H = 70

FPS = 4
HOLD_ROUND_END_FRAMES = 6       # pause after a round finishes before next round
HOLD_MATCHUP_END_FRAMES = 12    # final hold

# ── palette ───────────────────────────────────────────────────────────────────
BG = (22, 22, 28)
HEADER_BG = (10, 10, 16)
ROUND_BANNER_BG = (30, 30, 40)
PANEL_BG = (32, 32, 42)
PANEL_BORDER = (70, 70, 84)
TOWER_BASE = (54, 54, 66)
TOWER_ROD = (80, 80, 96)
LABEL = (170, 170, 180)
TEXT = (235, 235, 240)
MUTED = (140, 140, 152)

# Disk color gradient (small → large). Indexed by disk size 1..m.
DISK_PALETTE = [
    (120, 210, 240),
    (110, 180, 250),
    (140, 150, 230),
    (190, 130, 210),
    (230, 110, 170),
    (240, 120, 110),
    (250, 170, 85),
    (250, 210, 90),
    (220, 235, 110),
]
LAST_MOVED_EDGE = (255, 230, 90)   # highlight on the disk that just moved

HERO_WIN_GLOW = (120, 230, 140)
VILLAIN_WIN_GLOW = (230, 110, 110)


def disk_color(size, m):
    # pick from palette scaled to m disks
    idx = min(len(DISK_PALETTE) - 1, max(0, size - 1))
    return DISK_PALETTE[idx]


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
    font = None
    for p in candidates:
        if os.path.exists(p):
            try:
                font = ImageFont.truetype(p, size)
                break
            except OSError:
                pass
    if font is None:
        font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def text_size(draw, text, font):
    bb = draw.textbbox((0, 0), text, font=font)
    return bb[2] - bb[0], bb[3] - bb[1]


# ── log parsing ───────────────────────────────────────────────────────────────

def parse_matchup(log_path, matchup_num):
    text = open(log_path).read()
    start = re.search(rf'=== MATCHUP {matchup_num}/\d+: ([^\n]+) ===', text)
    if not start:
        sys.exit(f"Matchup {matchup_num} not found in {log_path}")
    block_start = start.start()
    next_matchup = re.search(r'=== MATCHUP \d+/\d+:', text[block_start + 10:])
    if next_matchup:
        block_end = block_start + 10 + next_matchup.start()
    else:
        block_end = len(text)
    block = text[block_start:block_end]

    # matchup title line
    title_line = start.group(1).strip()  # "gemini_bot vs GrokTowersBot"
    # matchup result
    mr = re.search(r'Matchup result: ([^\n]+)', block)
    matchup_result_line = mr.group(1).strip() if mr else ""

    rounds = []
    # round header pattern
    round_starts = list(re.finditer(
        r'  Round (\d+): (\d+) towers, (\d+) disks, hero budget (\d+)', block))
    for i, rm in enumerate(round_starts):
        round_num = int(rm.group(1))
        n = int(rm.group(2))
        m = int(rm.group(3))
        budget = int(rm.group(4))
        start_idx = rm.end()
        end_idx = round_starts[i + 1].start() if i + 1 < len(round_starts) else block.find('Matchup result:', start_idx)
        if end_idx < 0:
            end_idx = len(block)
        body = block[start_idx:end_idx]

        # Parse the two Game sections (cleaner than the step-by-step lines;
        # contains the full move replay + winner annotation).
        game_matches = list(re.finditer(
            r'    Game (\d+) \(HERO=([^,]+), VILLAIN=([^)]+)\): '
            r'(HERO|VILLAIN) wins after (\d+)/(\d+) hero moves\n'
            r'((?:      (?:HERO|VILLAIN) [^\n]+\n)+)'
            r'      final: ([^\n]+)', body))
        games = []
        for gm in game_matches:
            game_num = int(gm.group(1))
            hero = gm.group(2).strip()
            villain = gm.group(3).strip()
            winner = gm.group(4)
            hero_moves_made = int(gm.group(5))
            budget_shown = int(gm.group(6))
            moves_text = gm.group(7)
            final = gm.group(8).strip()

            moves = []
            for line in moves_text.strip().split('\n'):
                s = line.strip()
                if s.startswith('HERO '):
                    a, b = s.split(' ', 1)[1].split('->')
                    moves.append(('HERO', int(a), int(b)))
                elif s.startswith('VILLAIN PASS'):
                    moves.append(('VILLAIN', 'PASS', None))
                elif s.startswith('VILLAIN '):
                    rest = s.split(' ', 1)[1]
                    a, b = rest.split('->')
                    moves.append(('VILLAIN', int(a), int(b)))
            games.append({
                'num': game_num, 'hero': hero, 'villain': villain,
                'winner': winner, 'hero_moves_made': hero_moves_made,
                'budget': budget_shown, 'moves': moves, 'final': final,
            })

        if len(games) != 2:
            sys.exit(f"Expected 2 games in round {round_num}; got {len(games)}")
        rounds.append({
            'round': round_num, 'n': n, 'm': m, 'budget': budget,
            'games': games,
        })

    return title_line, matchup_result_line, rounds


# ── game playback ─────────────────────────────────────────────────────────────

def init_towers(n, m):
    towers = [[] for _ in range(n)]
    towers[0] = list(range(m, 0, -1))   # bottom = m, top = 1
    return towers


def apply_move(towers, mv):
    """mv = ('HERO'/'VILLAIN', from, to) or ('VILLAIN', 'PASS', None). Returns the disk moved (or None)."""
    role, f, t = mv
    if f == 'PASS':
        return None
    disk = towers[f].pop()
    towers[t].append(disk)
    return disk


def build_step_sequence(game):
    """
    Return list of (hero_state, villain_state) snapshots.
    Each entry is a "step" (one hero move + one villain response).
    hero_state and villain_state are dicts with:
        towers: list[list[int]]
        last_move: (role, from, to) or ('VILLAIN', 'PASS', None) or None
        hero_moves_after: int
        result: None | 'HERO_WIN' | 'VILLAIN_WIN'
    """
    moves = game['moves']
    budget = game['budget']
    towers = init_towers_placeholder = None  # placeholder; init via outer

    # We don't have n in game dict directly — caller provides via play.
    # Instead, build a flat sequence of post-move snapshots, returned for rendering.
    return moves


def snapshots_for_game(n, m, moves, winner):
    """Produce a list of snapshots, one per half-move (hero then villain).
    Each snapshot is a dict: towers, last_move, hero_moves_after, result.
    """
    towers = init_towers(n, m)
    out = []
    # initial state (frame 0): empty, pre-move
    out.append({
        'towers': [list(t) for t in towers],
        'last_move': None,
        'last_disk': None,
        'hero_moves_after': 0,
        'result': None,
    })
    hero_count = 0
    for mv in moves:
        apply_move(towers, mv)
        role = mv[0]
        if role == 'HERO':
            hero_count += 1
        last_disk_at = mv[2] if mv[1] != 'PASS' else None
        out.append({
            'towers': [list(t) for t in towers],
            'last_move': mv,
            'last_disk': last_disk_at,
            'hero_moves_after': hero_count,
            'result': None,
        })
    # tag final snapshot with result
    if out:
        out[-1]['result'] = 'HERO_WIN' if winner == 'HERO' else 'VILLAIN_WIN'
    return out


# ── rendering ─────────────────────────────────────────────────────────────────

def draw_panel(draw, img, px, py, pw, ph, game, n, m, snapshot,
               is_active_side, bot_gemini_color, bot_grok_color,
               hero_name, villain_name):
    """Draw a single-game panel at (px, py) of size (pw, ph)."""
    # panel background + border
    draw.rectangle([px, py, px + pw, py + ph], fill=PANEL_BG, outline=PANEL_BORDER, width=1)

    # game label band
    label_y = py
    draw.rectangle([px, label_y, px + pw, label_y + GAME_LABEL_H], fill=(20, 20, 28))
    label_font = load_font(15, bold=True)

    # role pills
    hero_color = name_color(hero_name, bot_gemini_color, bot_grok_color)
    villain_color = name_color(villain_name, bot_gemini_color, bot_grok_color)
    draw.text((px + 14, label_y + 10), f"HERO  {hero_name}",
              fill=hero_color, font=label_font)
    vw_w, _ = text_size(draw, f"VILLAIN  {villain_name}", label_font)
    draw.text((px + pw - vw_w - 14, label_y + 10), f"VILLAIN  {villain_name}",
              fill=villain_color, font=label_font)

    # towers area
    towers_y0 = label_y + GAME_LABEL_H + 10
    towers_h = TOWER_AREA_H - 10
    tower_base_y = towers_y0 + towers_h - 20

    # compute tower width
    avail_w = pw - 2 * PANEL_PAD
    tower_w = max(40, min(130, (avail_w - (n - 1) * 6) // n))
    total_towers_w = n * tower_w + (n - 1) * 6
    x0 = px + (pw - total_towers_w) // 2

    # disk width scale
    def disk_width(size):
        if m <= 1:
            return tower_w - 8
        min_w = max(14, tower_w // 4)
        max_w = tower_w - 6
        if m == 1:
            return max_w
        return int(min_w + (max_w - min_w) * (size - 1) / (m - 1))

    disk_h = min(18, max(8, (towers_h - 40) // m))

    towers = snapshot['towers']
    last_disk_tower = snapshot.get('last_disk')

    for t_idx in range(n):
        tx = x0 + t_idx * (tower_w + 6)
        # tower rod (thin vertical line)
        rod_x = tx + tower_w // 2
        top_y = tower_base_y - (m * disk_h + 6)
        draw.rectangle([rod_x - 2, top_y, rod_x + 2, tower_base_y], fill=TOWER_ROD)
        # base platform
        draw.rectangle([tx, tower_base_y, tx + tower_w, tower_base_y + 6], fill=TOWER_BASE)
        # tower index label
        small = load_font(11)
        idx_txt = str(t_idx)
        iw, ih = text_size(draw, idx_txt, small)
        draw.text((tx + (tower_w - iw) // 2, tower_base_y + 9), idx_txt,
                  fill=MUTED, font=small)
        # highlight goal tower
        if t_idx == n - 1:
            draw.rectangle([tx, tower_base_y + 6, tx + tower_w, tower_base_y + 7],
                           fill=(110, 180, 250))

        # disks stacked bottom → top
        stack = towers[t_idx]
        for stack_idx, disk in enumerate(stack):
            dw = disk_width(disk)
            dx = tx + (tower_w - dw) // 2
            dy = tower_base_y - (stack_idx + 1) * disk_h
            fill = disk_color(disk, m)
            # highlight if this is the just-moved disk (top of its tower)
            is_last = (last_disk_tower == t_idx and stack_idx == len(stack) - 1)
            outline = LAST_MOVED_EDGE if is_last else (20, 20, 28)
            outline_w = 2 if is_last else 1
            draw.rectangle([dx, dy, dx + dw, dy + disk_h], fill=fill,
                           outline=outline, width=outline_w)
            # disk number
            dfont = load_font(11, bold=True)
            dtxt = str(disk)
            tw, th = text_size(draw, dtxt, dfont)
            draw.text((dx + (dw - tw) // 2, dy + (disk_h - th) // 2 - 1),
                      dtxt, fill=(20, 20, 28), font=dfont)

    # stats strip
    stats_y = py + ph - STATS_H + 10
    stat_font = load_font(14, bold=True)
    lbl_font = load_font(11)
    hero_moves = snapshot['hero_moves_after']
    budget = game['budget']
    lm = snapshot.get('last_move')
    draw.text((px + 14, stats_y), "HERO MOVES",
              fill=LABEL, font=lbl_font)
    draw.text((px + 14, stats_y + 16),
              f"{hero_moves} / {budget}",
              fill=TEXT, font=stat_font)

    # last action
    if lm is None:
        last_str = "(start)"
    elif lm[1] == 'PASS':
        last_str = "VILLAIN  PASS"
    else:
        last_str = f"{lm[0]}  {lm[1]} → {lm[2]}"
    draw.text((px + 150, stats_y), "LAST ACTION", fill=LABEL, font=lbl_font)
    draw.text((px + 150, stats_y + 16), last_str, fill=TEXT, font=stat_font)

    # result overlay (if game ended)
    if snapshot.get('result'):
        banner_y = towers_y0 + 10
        banner_h = 44
        if snapshot['result'] == 'HERO_WIN':
            color = HERO_WIN_GLOW
            msg = f"HERO WINS  ·  {hero_name} solved in {hero_moves} / {budget}"
        else:
            color = VILLAIN_WIN_GLOW
            if hero_moves >= budget:
                msg = f"VILLAIN WINS  ·  {hero_name} ran out of budget"
            else:
                msg = f"VILLAIN WINS  ·  {hero_name} forfeited"
        banner_font = load_font(16, bold=True)
        mw, mh = text_size(draw, msg, banner_font)
        bx = px + (pw - mw) // 2 - 20
        bx2 = bx + mw + 40
        draw.rectangle([bx, banner_y, bx2, banner_y + banner_h],
                       fill=color, outline=(255, 255, 255), width=2)
        draw.text((bx + 20, banner_y + (banner_h - mh) // 2 - 2),
                  msg, fill=(20, 20, 30), font=banner_font)


def name_color(name, gemini_color, grok_color):
    n = name.lower()
    if 'gemini' in n:
        return gemini_color
    if 'grok' in n:
        return grok_color
    return TEXT


def render_frame(round_data, snap_a, snap_b, matchup_title,
                 bot_a_score, bot_b_score, round_num, total_rounds,
                 gemini_color, grok_color):
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    d = ImageDraw.Draw(img)

    # header
    d.rectangle([0, 0, CANVAS_W, HEADER_H], fill=HEADER_BG)
    title_font = load_font(24, bold=True)
    sub_font = load_font(13)
    d.text((24, 14), f"Towers of Annoy  ·  Matchup: {matchup_title}",
           fill=TEXT, font=title_font)
    # matchup score at right
    bot_names = matchup_title.split(' vs ')
    score_font = load_font(22, bold=True)
    score_txt = f"{bot_a_score} — {bot_b_score}"
    stw, sth = text_size(d, score_txt, score_font)
    d.text((CANVAS_W - stw - 30, 16), score_txt, fill=TEXT, font=score_font)
    d.text((24, 44), f"Round {round_num} of {total_rounds}  ·  "
                     f"{round_data['n']} towers, {round_data['m']} disks, "
                     f"hero budget {round_data['budget']}",
           fill=MUTED, font=sub_font)

    # round banner
    banner_y = HEADER_H
    d.rectangle([0, banner_y, CANVAS_W, banner_y + ROUND_BANNER_H],
                fill=ROUND_BANNER_BG)
    bname = f"ROUND {round_num}"
    bfont = load_font(15, bold=True)
    bw, bh = text_size(d, bname, bfont)
    d.text((24, banner_y + (ROUND_BANNER_H - bh) // 2), bname,
           fill=(200, 200, 220), font=bfont)

    # two panels
    panel_y = HEADER_H + ROUND_BANNER_H + 16
    panel_w = (CANVAS_W - 2 * 24 - PANEL_GAP) // 2
    panel_h = CANVAS_H - panel_y - 24
    ga, gb = round_data['games']
    draw_panel(d, img, 24, panel_y, panel_w, panel_h, ga, round_data['n'],
               round_data['m'], snap_a, True, gemini_color, grok_color,
               ga['hero'], ga['villain'])
    draw_panel(d, img, 24 + panel_w + PANEL_GAP, panel_y, panel_w, panel_h,
               gb, round_data['n'], round_data['m'], snap_b, False,
               gemini_color, grok_color, gb['hero'], gb['villain'])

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
    p.add_argument('--matchup', type=int, default=11)
    p.add_argument('--out-prefix', default=None,
                   help="base name for outputs (defaults to matchup{N})")
    p.add_argument('--frames-dir', default=None,
                   help="skip video/APNG and write PNG frames to this dir")
    p.add_argument('--mp4-only', action='store_true')
    p.add_argument('--apng-only', action='store_true')
    args = p.parse_args()

    prefix = args.out_prefix or f"matchup{args.matchup}"
    title, result_line, rounds = parse_matchup(args.log, args.matchup)
    total_rounds = len(rounds)
    if total_rounds == 0:
        sys.exit("No rounds parsed.")

    gemini_color = (110, 180, 250)
    grok_color = (230, 130, 90)

    # Build per-game snapshot sequences.
    all_rounds_data = []
    for r in rounds:
        g1, g2 = r['games']
        snaps1 = snapshots_for_game(r['n'], r['m'], g1['moves'], g1['winner'])
        snaps2 = snapshots_for_game(r['n'], r['m'], g2['moves'], g2['winner'])
        all_rounds_data.append({
            'round_data': r, 'snaps1': snaps1, 'snaps2': snaps2,
        })

    frames = []
    durations = []
    running_a = 0
    running_b = 0

    for rd in all_rounds_data:
        r = rd['round_data']
        s1 = rd['snaps1']
        s2 = rd['snaps2']
        # number of "ticks" this round is max(len(s1), len(s2))
        total_ticks = max(len(s1), len(s2))
        # update running match scores at end of this round
        g1_winner = r['games'][0]['winner']   # HERO/VILLAIN
        g2_winner = r['games'][1]['winner']
        # in game 1 (A=hero): if HERO wins → A +1
        r_a = 1 if g1_winner == 'HERO' else 0
        r_b = 1 if g1_winner == 'VILLAIN' else 0
        # in game 2 (B=hero): if HERO wins → B +1
        r_b += 1 if g2_winner == 'HERO' else 0
        r_a += 1 if g2_winner == 'VILLAIN' else 0

        for tick in range(total_ticks):
            snap_a = s1[min(tick, len(s1) - 1)]
            snap_b = s2[min(tick, len(s2) - 1)]
            img = render_frame(r, snap_a, snap_b, title,
                               running_a, running_b,
                               r['round'], total_rounds,
                               gemini_color, grok_color)
            frames.append(img)
            durations.append(int(1000 / FPS))

        # apply round score after all ticks in this round
        running_a += r_a
        running_b += r_b

        # hold frames at end of round with score updated
        snap_a = s1[-1]
        snap_b = s2[-1]
        for _ in range(HOLD_ROUND_END_FRAMES):
            img = render_frame(r, snap_a, snap_b, title,
                               running_a, running_b,
                               r['round'], total_rounds,
                               gemini_color, grok_color)
            frames.append(img)
            durations.append(int(1000 / FPS))

    # extra hold on final frame
    final_img = frames[-1]
    for _ in range(HOLD_MATCHUP_END_FRAMES):
        frames.append(final_img)
        durations.append(int(1500 / FPS))

    print(f"[+] Matchup: {title}")
    print(f"[+] Rounds: {total_rounds}")
    print(f"[+] Final score: {running_a}–{running_b}  ({result_line})")
    print(f"[+] Total frames: {len(frames)}")

    # frames-dir mode
    if args.frames_dir:
        os.makedirs(args.frames_dir, exist_ok=True)
        for i, f in enumerate(frames):
            f.save(os.path.join(args.frames_dir, f"frame_{i:04d}.png"))
        print(f"[+] Wrote frames to {args.frames_dir}")
        return

    want_apng = not args.mp4_only
    want_mp4 = not args.apng_only

    # APNG
    if want_apng:
        apng_path = f"{prefix}.png"
        write_apng_full_frames(apng_path, frames, durations)
        print(f"[+] Wrote {apng_path} ({os.path.getsize(apng_path) // 1024} KB)")

    # MP4
    if want_mp4:
        tmpdir = tempfile.mkdtemp(prefix="annoy_frames_")
        try:
            for i, f in enumerate(frames):
                f.save(os.path.join(tmpdir, f"frame_{i:04d}.png"))
            # pick encoder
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
            mp4_path = f"{prefix}.mp4"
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
