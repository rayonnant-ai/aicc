#!/usr/bin/env python3
"""
Visualize Word Gem Puzzle Round 11 (19 cols × 15 rows) for the top 4 bots
by tournament rank, arranged 2x2:
    Claude (TL)    GLM (TR)
    ChatGPT (BL)   Nemotron (BR)

Outputs:
    round11.mp4   — animated tournament playback (top 4 bots side-by-side)
    og_image.png  — 1200×630 still frame for the website's og:image tag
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

from PIL import Image, ImageDraw, ImageFont


# ── Round 11 dims ──────────────────────────────────────────────────────────────
N_COLS = 19
N_ROWS = 15

# ── Layout ────────────────────────────────────────────────────────────────────
CELL = 22
BOARD_W = N_COLS * CELL          # 418
BOARD_H = N_ROWS * CELL          # 330

PANEL_INNER_PAD = 14
PANEL_TITLE_H = 36
PANEL_STATS_H = 64
PANEL_W = BOARD_W + 2 * PANEL_INNER_PAD
PANEL_H = PANEL_TITLE_H + BOARD_H + PANEL_STATS_H + 2 * PANEL_INNER_PAD

HEADER_H = 80
PANEL_GAP = 24
OUTER_PAD = 28

CANVAS_W = 2 * PANEL_W + PANEL_GAP + 2 * OUTER_PAD
CANVAS_H = HEADER_H + 2 * PANEL_H + PANEL_GAP + 2 * OUTER_PAD

FPS = 12
HOLD_END_FRAMES = 30

# ── Palette ───────────────────────────────────────────────────────────────────
BG = (18, 20, 26)
HEADER_BG = (10, 10, 16)
PANEL_BG = (28, 30, 38)
PANEL_BORDER = (70, 70, 84)
TANK_BG = (12, 12, 18)
TANK_GRID = (32, 32, 42)
TANK_WALL = (90, 90, 108)
EMPTY_CELL = (38, 38, 48)
LETTER_FG = (200, 200, 215)
BLANK_BG = (60, 60, 78)
TEXT = (235, 235, 240)
MUTED = (150, 150, 160)

# Per-bot accent colors (used for cell highlights and titles)
BOT_DISPLAY = {
    'gpt55_wordgem_bot':       'ChatGPT (GPT 5.5)',
    'GlmBot':                  'GLM (5.1)',
    'nemo_word_gem_bot':       'Nemotron (3 Super)',
    'claude_bot':              'Claude (Opus 4.7)',
}
BOT_COLORS = {
    'gpt55_wordgem_bot':       (110, 230, 160),   # green
    'GlmBot':                  (190, 130, 240),   # purple
    'nemo_word_gem_bot':       (90, 200, 100),    # forest
    'claude_bot':              (110, 180, 250),   # blue
}
BOT_ORDER = [
    'claude_bot',
    'GlmBot',
    'gpt55_wordgem_bot',
    'nemo_word_gem_bot',
]


# ── Font loader ───────────────────────────────────────────────────────────────
_FONT_CACHE = {}


def load_font(size, bold=False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    p = ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold
         else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    if os.path.exists(p):
        f = ImageFont.truetype(p, size)
    else:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def text_size(draw, text, font):
    bb = draw.textbbox((0, 0), text, font=font)
    return bb[2] - bb[0], bb[3] - bb[1]


# ── Log parsing ───────────────────────────────────────────────────────────────

def parse_round11(log_path):
    text = open(log_path).read()
    m = re.search(r'--- ROUND 11:.*?(?=^--- ROUND 12|^=====|\Z)',
                  text, re.DOTALL | re.MULTILINE)
    if not m:
        sys.exit('Round 11 block not found.')
    block = m.group(0)

    g = re.search(r'^GRID 19x15 blank=(\d+),(\d+) (.+)$', block, re.MULTILINE)
    if not g:
        sys.exit('Round 11 GRID line missing.')
    blank_r = int(g.group(1))
    blank_c = int(g.group(2))
    rows_str = g.group(3).strip()
    rows = rows_str.split('/')
    if len(rows) != N_ROWS or any(len(r) != N_COLS for r in rows):
        sys.exit(f'Grid shape mismatch: {len(rows)} rows, '
                 f'col widths {[len(r) for r in rows]}')
    grid = [list(r) for r in rows]

    # Parse per-bot ACTIONS line.
    bot_actions = {}
    for bot in BOT_ORDER:
        am = re.search(rf'^  ACTIONS {re.escape(bot)}:\s*(.*)$',
                       block, re.MULTILINE)
        if not am:
            print(f'[!] no ACTIONS line for {bot}; using empty.', file=sys.stderr)
            bot_actions[bot] = []
            continue
        raw = am.group(1).strip()
        if not raw:
            bot_actions[bot] = []
            continue
        tokens = raw.split()
        parsed = []
        for tok in tokens:
            # Parse action token. Format examples:
            #   Wword=+5         (claimed for +5)
            #   Wword=-1         (claimed for -1)
            #   Wword=DUP        (duplicate)
            #   Wword=TAKEN      (already taken)
            #   Wword!reason     (DQ — terminates round for this bot)
            #   SU / SD / SL / SR  (slide; not used in this round)
            if tok.startswith('W'):
                if '=' in tok:
                    word_part, status = tok[1:].split('=', 1)
                    if status == 'DUP':
                        parsed.append(('DUP', word_part, 0))
                    elif status == 'TAKEN':
                        parsed.append(('TAKEN', word_part, 0))
                    else:
                        try:
                            pts = int(status)
                            parsed.append(('OK', word_part, pts))
                        except ValueError:
                            parsed.append(('UNKNOWN', word_part, 0))
                elif '!' in tok:
                    word_part, _ = tok[1:].split('!', 1)
                    parsed.append(('DQ', word_part, 0))
                else:
                    parsed.append(('UNKNOWN', tok[1:], 0))
            elif tok.startswith('S'):
                parsed.append(('SLIDE', tok[1:], 0))
            else:
                parsed.append(('UNKNOWN', tok, 0))
        bot_actions[bot] = parsed
    return grid, (blank_r, blank_c), bot_actions


# ── Rendering ─────────────────────────────────────────────────────────────────

def draw_panel(d, x0, y0, bot, grid, blank_rc,
               highlighted_cells, last_word, last_pts,
               score, claims, actions_done, total_actions):
    """Draw one bot's panel. highlighted_cells is dict[(r,c)] -> intensity (0..1)."""
    accent = BOT_COLORS[bot]

    # Panel border
    d.rectangle([x0, y0, x0 + PANEL_W, y0 + PANEL_H],
                fill=PANEL_BG, outline=PANEL_BORDER, width=1)

    # Title
    title_font = load_font(18, bold=True)
    d.text((x0 + PANEL_INNER_PAD, y0 + PANEL_INNER_PAD),
           BOT_DISPLAY[bot], fill=accent, font=title_font)

    # Board
    bx = x0 + PANEL_INNER_PAD
    by = y0 + PANEL_INNER_PAD + PANEL_TITLE_H
    d.rectangle([bx - 2, by - 2, bx + BOARD_W + 2, by + BOARD_H + 2],
                fill=TANK_BG, outline=TANK_WALL, width=2)

    # Cells
    letter_font = load_font(12, bold=True)
    blank_font = load_font(11, bold=True)
    for r in range(N_ROWS):
        for c in range(N_COLS):
            sx = bx + c * CELL
            sy = by + r * CELL
            ch = grid[r][c]
            is_blank = (r, c) == blank_rc
            intensity = highlighted_cells.get((r, c), 0.0)
            if is_blank:
                fill = BLANK_BG
            elif intensity > 0:
                # blend EMPTY_CELL with accent based on intensity
                t = min(1.0, intensity)
                fill = (
                    int(EMPTY_CELL[0] + (accent[0] - EMPTY_CELL[0]) * t * 0.85),
                    int(EMPTY_CELL[1] + (accent[1] - EMPTY_CELL[1]) * t * 0.85),
                    int(EMPTY_CELL[2] + (accent[2] - EMPTY_CELL[2]) * t * 0.85),
                )
            else:
                fill = EMPTY_CELL
            d.rectangle([sx, sy, sx + CELL, sy + CELL],
                        fill=fill, outline=TANK_GRID, width=1)
            if not is_blank:
                tw, th = text_size(d, ch, letter_font)
                d.text((sx + (CELL - tw) // 2, sy + (CELL - th) // 2 - 1),
                       ch, fill=LETTER_FG, font=letter_font)

    # Stats area below board
    stats_y = by + BOARD_H + 8
    big_font = load_font(20, bold=True)
    sm_font = load_font(11, bold=True)
    val_font = load_font(13)

    d.text((x0 + PANEL_INNER_PAD, stats_y), 'SCORE', fill=MUTED, font=sm_font)
    score_str = f'{score:+d}' if score < 0 else str(score)
    d.text((x0 + PANEL_INNER_PAD, stats_y + 14), score_str,
           fill=accent if score >= 0 else (240, 130, 130), font=big_font)

    d.text((x0 + PANEL_INNER_PAD + 110, stats_y), 'CLAIMS', fill=MUTED, font=sm_font)
    d.text((x0 + PANEL_INNER_PAD + 110, stats_y + 14), str(claims),
           fill=TEXT, font=big_font)

    d.text((x0 + PANEL_INNER_PAD + 220, stats_y), 'SENT', fill=MUTED, font=sm_font)
    d.text((x0 + PANEL_INNER_PAD + 220, stats_y + 14),
           f'{actions_done}/{total_actions}', fill=TEXT, font=big_font)

    if last_word:
        last_label = 'LAST'
        d.text((x0 + PANEL_INNER_PAD, stats_y + 42),
               last_label, fill=MUTED, font=sm_font)
        last_pts_s = f'+{last_pts}' if last_pts >= 0 else str(last_pts)
        d.text((x0 + PANEL_INNER_PAD + 38, stats_y + 42),
               f'{last_word} ({last_pts_s})', fill=TEXT, font=val_font)


def render_frame(actions_done_per_bot, grid_per_bot, blank_per_bot, bot_actions,
                 cell_intensity, frame_idx, total_frames):
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    d = ImageDraw.Draw(img)

    # Header
    d.rectangle([0, 0, CANVAS_W, HEADER_H], fill=HEADER_BG)
    title_font = load_font(24, bold=True)
    sub_font = load_font(13)
    d.text((OUTER_PAD, 14),
           'Word Gem Puzzle  Round 11  (19\u00d715, top 4 by tournament rank)',
           fill=TEXT, font=title_font)
    d.text((OUTER_PAD, 46),
           'Each bot races to claim words on the same starting grid. '
           'First bot to OK a word gets the points; others get TAKEN. '
           'Frame steps through commands sent.',
           fill=MUTED, font=sub_font)

    # Per-bot stats — compute score and last word from actions consumed
    for idx, bot in enumerate(BOT_ORDER):
        row = idx // 2
        col = idx % 2
        px = OUTER_PAD + col * (PANEL_W + PANEL_GAP)
        py = HEADER_H + OUTER_PAD + row * (PANEL_H + PANEL_GAP)

        actions = bot_actions[bot]
        n_done = actions_done_per_bot[bot]
        score = 0
        claims = 0
        last_word = None
        last_pts = 0
        for kind, word, pts in actions[:n_done]:
            if kind == 'OK':
                score += pts
                claims += 1
                last_word = f'{word} OK'
                last_pts = pts
            elif kind == 'TAKEN':
                last_word = f'{word} TAKEN'
                last_pts = 0
            elif kind == 'DUP':
                last_word = f'{word} DUP'
                last_pts = 0
            elif kind == 'DQ':
                last_word = f'{word} DQ'
                last_pts = 0

        draw_panel(d, px, py, bot, grid_per_bot[bot], blank_per_bot[bot],
                   cell_intensity[bot], last_word, last_pts,
                   score, claims, n_done, len(actions))

    # Progress bar at bottom of header
    bar_x0 = OUTER_PAD
    bar_x1 = CANVAS_W - OUTER_PAD
    bar_y = HEADER_H - 8
    d.rectangle([bar_x0, bar_y, bar_x1, bar_y + 4], fill=(40, 40, 50))
    if total_frames > 0:
        prog = min(1.0, (frame_idx + 1) / total_frames)
        d.rectangle([bar_x0, bar_y, bar_x0 + int((bar_x1 - bar_x0) * prog),
                     bar_y + 4], fill=(180, 180, 200))

    return img


def find_letter_positions(grid):
    """Map letter -> list of (r,c) for path inference (we don't get paths from
    the log; we estimate cell highlights for each claimed word by picking ANY
    valid 8-adjacent path)."""
    pos = {}
    for r in range(N_ROWS):
        for c in range(N_COLS):
            ch = grid[r][c]
            if ch == '_':
                continue
            pos.setdefault(ch, []).append((r, c))
    return pos


DIR_DELTAS = {'U': (-1, 0), 'D': (1, 0), 'L': (0, -1), 'R': (0, 1)}


def simulate_bot_stream(actions, start_grid, start_blank):
    """Walk through one bot's action stream, applying slides in order and
    finding a valid path for each OK on the grid as it stands at that moment.

    Returns:
      final_grid : list[list[str]]   — bot's grid after all slides applied
      final_blank: (r, c)             — bot's blank after all slides
      cells_per_action : list[set or None]   — for each action index, the set
          of cells (r,c) the OK'd word occupies on that-time grid; None for
          non-OK actions. Coordinates are absolute grid positions and don't
          shift when subsequent slides happen, so accumulating these gives a
          'where on the board did the bot hit' coverage map.
    """
    grid = [row[:] for row in start_grid]
    blank = start_blank
    cells_per_action = []
    for kind, word, pts in actions:
        if kind == 'SLIDE':
            d = word  # 'U' / 'D' / 'L' / 'R'
            dr, dc = DIR_DELTAS.get(d, (0, 0))
            br, bc = blank
            nr, nc = br + dr, bc + dc
            if 0 <= nr < N_ROWS and 0 <= nc < N_COLS:
                grid[br][bc], grid[nr][nc] = grid[nr][nc], grid[br][bc]
                blank = (nr, nc)
            cells_per_action.append(None)
        elif kind == 'OK':
            path = trace_word(word, grid, blank)
            cells_per_action.append(set(path) if path else None)
        else:
            cells_per_action.append(None)
    return grid, blank, cells_per_action


def trace_word(word, grid, blank_rc):
    """Find one valid path of `word` on `grid`, or None. Used to highlight
    cells when an OK is observed (server log doesn't include the path)."""
    n = len(word)
    if n == 0:
        return None
    starts = [(r, c) for r in range(N_ROWS) for c in range(N_COLS)
              if grid[r][c] == word[0] and (r, c) != blank_rc]

    def dfs(p, used):
        if len(p) == n:
            return p
        r, c = p[-1]
        target = word[len(p)]
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = r + dr, c + dc
                if not (0 <= nr < N_ROWS and 0 <= nc < N_COLS):
                    continue
                if (nr, nc) in used or (nr, nc) == blank_rc:
                    continue
                if grid[nr][nc] != target:
                    continue
                used.add((nr, nc))
                got = dfs(p + [(nr, nc)], used)
                if got:
                    return got
                used.remove((nr, nc))
        return None

    for s in starts:
        got = dfs([s], {s})
        if got:
            return got
    return None


# ── MP4 / OG output ───────────────────────────────────────────────────────────

def encode_mp4(frames, out_path, fps):
    tmpdir = tempfile.mkdtemp(prefix='wgp_r10_')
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


def make_og_image(grid, blank_rc, bot_actions, bot_paths_per_action,
                  cell_intensity_final, og_path):
    """Compose a 1200x630 OG image: a large render of Claude's 30x30 grid
    on the right showing R25 final coverage, headline+standings on the left."""
    OG_W, OG_H = 1200, 630
    canvas = Image.new('RGB', (OG_W, OG_H), BG)
    d = ImageDraw.Draw(canvas)

    # Right side: a single big panel showing Claude's R25 final grid.
    # Render at OG_H - 40 height with a 30x30 grid → cell size ≈ 19px.
    panel_size = OG_H - 40
    cell = (panel_size - 8) // N_ROWS
    big_w = cell * N_COLS + 8
    big_h = cell * N_ROWS + 8
    panel_x = OG_W - big_w - 20
    panel_y = 20
    panel = Image.new('RGB', (big_w, big_h), TANK_BG)
    pd = ImageDraw.Draw(panel)
    pd.rectangle([0, 0, big_w - 1, big_h - 1], outline=TANK_WALL, width=2)

    accent = BOT_COLORS['claude_bot']
    big_letter_font = load_font(max(9, cell - 6), bold=True)
    ci = cell_intensity_final['claude_bot']
    for r in range(N_ROWS):
        for c in range(N_COLS):
            sx = 4 + c * cell
            sy = 4 + r * cell
            ch = grid[r][c]
            is_blank = (r, c) == blank_rc
            intensity = ci.get((r, c), 0.0)
            if is_blank:
                fill = BLANK_BG
            elif intensity > 0:
                t = min(1.0, intensity)
                fill = (
                    int(EMPTY_CELL[0] + (accent[0] - EMPTY_CELL[0]) * t * 0.85),
                    int(EMPTY_CELL[1] + (accent[1] - EMPTY_CELL[1]) * t * 0.85),
                    int(EMPTY_CELL[2] + (accent[2] - EMPTY_CELL[2]) * t * 0.85),
                )
            else:
                fill = EMPTY_CELL
            pd.rectangle([sx, sy, sx + cell, sy + cell],
                         fill=fill, outline=TANK_GRID, width=1)
            if not is_blank and cell >= 14:
                pdt = pd
                tw, th = pdt.textbbox((0, 0), ch, font=big_letter_font)[2:4]
                pdt.text((sx + (cell - tw) // 2, sy + (cell - th) // 2 - 1),
                         ch, fill=LETTER_FG, font=big_letter_font)
    canvas.paste(panel, (panel_x, panel_y))

    # Left side: headline + standings
    f_b = lambda sz: load_font(sz, bold=True)
    f_r = lambda sz: load_font(sz, bold=False)

    left_x = 36
    d.text((left_x, 50), 'AICC Day 12', fill=(180, 180, 200), font=f_b(22))
    d.text((left_x, 82), 'Word Gem Puzzle', fill=(255, 255, 255), font=f_b(46))
    d.text((left_x, 154), 'Sliding-puzzle letters.', fill=(200, 200, 210), font=f_r(17))
    d.text((left_x, 180), 'First bot to claim a word wins it.', fill=(200, 200, 210), font=f_r(17))

    d.text((left_x, 232), 'ROUND 11  (19\u00d715, 284 tiles)',
           fill=(180, 180, 200), font=f_b(15))
    standings = [
        ('Claude', 2134, BOT_COLORS['claude_bot']),
        ('GLM', 275, BOT_COLORS['GlmBot']),
        ('ChatGPT', 0, BOT_COLORS['gpt55_wordgem_bot']),
        ('Nemotron', -117, BOT_COLORS['nemo_word_gem_bot']),
    ]
    y = 264
    for name, score, col in standings:
        d.text((left_x, y), name, fill=col, font=f_b(20))
        score_str = f'{score:+d}' if score < 0 else str(score)
        d.text((left_x + 150, y), score_str, fill=(220, 220, 230), font=f_b(20))
        y += 30

    d.text((left_x, OG_H - 80), 'Claude\'s coverage shown right',
           fill=(150, 150, 165), font=f_r(13))
    d.text((left_x, OG_H - 50), 'aicc.rayonnant.ai',
           fill=(140, 200, 250), font=f_r(16))

    canvas.save(og_path, optimize=True)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--log', default='results.log')
    p.add_argument('--frames', type=int, default=80,
                   help='number of frames in the animation (default: 80)')
    p.add_argument('--mp4', default='round11.mp4')
    p.add_argument('--og', default='og_image.png')
    p.add_argument('--fps', type=int, default=FPS)
    args = p.parse_args()

    grid, blank_rc, bot_actions = parse_round11(args.log)

    for bot in BOT_ORDER:
        n_ok = sum(1 for kind, _, _ in bot_actions[bot] if kind == 'OK')
        print(f'[+] {bot}: {len(bot_actions[bot])} actions, {n_ok} OKs')

    # Each bot advances at its own pace: action_idx = (frame / total_frames) * len(actions).
    # Per-bot per-frame "actions consumed" up to len(actions).
    total_frames = args.frames

    # Pre-compute per-frame actions_done for each bot
    per_frame_actions_done = []
    for f in range(total_frames):
        prog = (f + 1) / total_frames
        per_frame_actions_done.append({
            bot: int(prog * len(bot_actions[bot]))
            for bot in BOT_ORDER
        })

    # Per-bot: simulate slides + claims; record cells used per OK on the
    # bot's grid AS IT WAS at that action index (slides mutate per-bot grid).
    print(f'[+] simulating bots and tracing per-action paths...')
    bot_cells_per_action = {}
    bot_final_grid = {}
    bot_final_blank = {}
    for bot in BOT_ORDER:
        fg, fb, cells = simulate_bot_stream(bot_actions[bot], grid, blank_rc)
        bot_cells_per_action[bot] = cells
        bot_final_grid[bot] = fg
        bot_final_blank[bot] = fb
        n_traced = sum(1 for c in cells if c)
        n_ok = sum(1 for k, _, _ in bot_actions[bot] if k == 'OK')
        print(f'    {bot}: {n_traced}/{n_ok} OKs traced; '
              f'final blank @ {fb}')

    # Build frames. Each panel shows the bot's FINAL grid (post all slides);
    # cell highlights accumulate from each OK's traced path on the
    # then-current grid, which is reasonable since slide moves are sparse.
    print(f'[+] rendering {total_frames} animation frames + {HOLD_END_FRAMES} hold...')
    frames = []
    for f in range(total_frames):
        actions_done = per_frame_actions_done[f]
        cell_intensity = {bot: {} for bot in BOT_ORDER}
        for bot in BOT_ORDER:
            n_done = actions_done[bot]
            ci = cell_intensity[bot]
            for cells in bot_cells_per_action[bot][:n_done]:
                if cells is None:
                    continue
                for cell in cells:
                    ci[cell] = min(1.0, ci.get(cell, 0.0) + 0.05)
        # Per-panel: render with that bot's FINAL grid so letter positions
        # match its post-slide reality.
        frames.append(render_frame(actions_done, bot_final_grid, bot_final_blank,
                                    bot_actions, cell_intensity, f, total_frames))
        if (f + 1) % 20 == 0:
            print(f'    frame {f + 1}/{total_frames}')

    # Hold final frame
    final = frames[-1]
    for _ in range(HOLD_END_FRAMES):
        frames.append(final)

    print(f'[+] encoding mp4 → {args.mp4}')
    encode_mp4(frames, args.mp4, args.fps)
    print(f'    {args.mp4} = {os.path.getsize(args.mp4) // 1024} KB')

    # Build final cumulative cell intensity for OG
    final_intensity = {bot: {} for bot in BOT_ORDER}
    for bot in BOT_ORDER:
        ci = final_intensity[bot]
        for cells in bot_cells_per_action[bot]:
            if cells is None:
                continue
            for cell in cells:
                ci[cell] = min(1.0, ci.get(cell, 0.0) + 0.05)

    print(f'[+] writing og image → {args.og}')
    make_og_image(bot_final_grid['claude_bot'], bot_final_blank['claude_bot'],
                  bot_actions, None, final_intensity, args.og)
    print(f'    {args.og} = {os.path.getsize(args.og) // 1024} KB')


if __name__ == '__main__':
    main()
