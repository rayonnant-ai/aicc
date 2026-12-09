#!/usr/bin/env python3
"""
Visualize Word Gem Puzzle M05 Round 5 (30x30, MiMo vs Kimi).

Two panels side-by-side. Left is MiMo, right is Kimi. Both bots scan the
starting grid for crossword-traceable words and submit. Kimi's batch
arrives first at the per-round word lock, so MiMo's two static finds come
back TAKEN. Kimi then slides once, claims one slide-derived word, and
spins through 2046 more slides without finding anything else.

Output:
    M05_R5.mp4
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont


N_COLS = 30
N_ROWS = 30

CELL = 16
BOARD_W = N_COLS * CELL
BOARD_H = N_ROWS * CELL

PANEL_INNER_PAD = 14
PANEL_TITLE_H = 36
PANEL_STATS_H = 80
PANEL_W = BOARD_W + 2 * PANEL_INNER_PAD
PANEL_H = PANEL_TITLE_H + BOARD_H + PANEL_STATS_H + 2 * PANEL_INNER_PAD

HEADER_H = 90
PANEL_GAP = 28
OUTER_PAD = 28

CANVAS_W = 2 * PANEL_W + PANEL_GAP + 2 * OUTER_PAD
CANVAS_H = HEADER_H + PANEL_H + 2 * OUTER_PAD

FPS = 24
HOLD_END_FRAMES = 36

BG = (18, 20, 26)
HEADER_BG = (10, 10, 16)
PANEL_BG = (28, 30, 38)
PANEL_BORDER = (70, 70, 84)
TANK_BG = (12, 12, 18)
TANK_GRID = (32, 32, 42)
TANK_WALL = (90, 90, 108)
EMPTY_CELL = (38, 38, 48)
LETTER_FG = (210, 210, 220)
BLANK_BG = (60, 60, 78)
BLANK_HALO = (130, 130, 160)
TEXT = (235, 235, 240)
MUTED = (150, 150, 160)
TAKEN_COLOR = (235, 110, 110)
OK_GLOW = (255, 245, 200)

BOT_DISPLAY = {
    'mimo': 'MiMo (V2-Pro)',
    'kimi': 'Kimi (K2.6)',
}
BOT_COLORS = {
    'mimo': (110, 200, 250),   # blue
    'kimi': (255, 180, 90),    # amber
}
BOT_ORDER = ['mimo', 'kimi']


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

# Action token patterns:
#   Wword=ORIENT_R,C=+N      → OK with positive points
#   Wword=ORIENT_R,C=-N      → OK with negative points (none on this round)
#   Wword=ORIENT_R,C=TAKEN
#   Wword=ORIENT_R,C=DUP
#   S<U|D|L|R>               → slide
W_RE = re.compile(r'^W([a-z]+)=([AD])(\d+),(\d+)=(.+)$')
S_RE = re.compile(r'^S([UDLR])$')


def parse_action_token(tok):
    m = S_RE.match(tok)
    if m:
        return ('SLIDE', m.group(1), 0, None, None, None)
    m = W_RE.match(tok)
    if m:
        word, orient, r, c, status = m.groups()
        r, c = int(r), int(c)
        if status == 'TAKEN':
            return ('TAKEN', word, 0, orient, r, c)
        if status == 'DUP':
            return ('DUP', word, 0, orient, r, c)
        # +N or -N
        try:
            pts = int(status)
            return ('OK', word, pts, orient, r, c)
        except ValueError:
            return ('UNKNOWN', word, 0, orient, r, c)
    return ('UNKNOWN', tok, 0, None, None, None)


def parse_M05_R5(log_path):
    text = open(log_path).read()
    # Find the M05 R5 block: start of "[M05] --- ROUND 5 (30×30) ---"
    # to the next "[M05] === VERDICT" or "[M05] --- ROUND".
    pat = re.compile(
        r'\[M05\]\s*---\s*ROUND\s*5\s*\(30×30\).*?(?=\n\[M05\]\s*===|\Z)',
        re.DOTALL)
    m = pat.search(text)
    if not m:
        sys.exit('M05 R5 block not found')
    block = m.group(0)

    g = re.search(r'\[M05\]\s*GRID\s*30x30\s*blank=(\d+),(\d+)\s*(.+)', block)
    if not g:
        sys.exit('M05 R5 GRID line missing')
    blank_r = int(g.group(1))
    blank_c = int(g.group(2))
    rows_str = g.group(3).strip().split()[0]   # take first whitespace-delimited token
    rows = rows_str.split('/')
    if len(rows) != N_ROWS or any(len(r) != N_COLS for r in rows):
        sys.exit(f'Grid shape mismatch: {len(rows)} rows, '
                 f'col widths {[len(r) for r in rows][:8]}...')
    grid = [list(r) for r in rows]

    bot_actions = {}
    for bot, full_name in [('mimo', 'mimo_word_gem_bot'),
                            ('kimi', 'kimi_word_gem_bot')]:
        am = re.search(rf'\[M05\]\s+ACTIONS\s+{re.escape(full_name)}:\s*(.*)',
                       block)
        if not am:
            print(f'[!] no ACTIONS line for {full_name}', file=sys.stderr)
            bot_actions[bot] = []
            continue
        raw = am.group(1).strip()
        if not raw:
            bot_actions[bot] = []
            continue
        bot_actions[bot] = [parse_action_token(t) for t in raw.split()]
    return grid, (blank_r, blank_c), bot_actions


# ── Slide application ────────────────────────────────────────────────────────

DIR_DR = {'U': -1, 'D': 1, 'L': 0, 'R': 0}
DIR_DC = {'U': 0, 'D': 0, 'L': -1, 'R': 1}


def apply_slide(grid_rows, blank_rc, direction):
    """Apply a slide: blank moves in `direction`, swapping with the adjacent
    tile. Mutates grid_rows in place. Returns new blank_rc.

    Spec semantics: `S U` → blank moves up, the tile above slides down into
    the blank's old position. So we swap (br, bc) with (br + dr, bc + dc).
    """
    br, bc = blank_rc
    dr, dc = DIR_DR[direction], DIR_DC[direction]
    nr, nc = br + dr, bc + dc
    if not (0 <= nr < N_ROWS and 0 <= nc < N_COLS):
        return blank_rc   # invalid slide, leave as-is
    grid_rows[br][bc], grid_rows[nr][nc] = grid_rows[nr][nc], grid_rows[br][bc]
    return (nr, nc)


def cells_for_claim(orient, r, c, word):
    if orient == 'A':
        return [(r, c + i) for i in range(len(word))]
    return [(r + i, c) for i in range(len(word))]


# ── Rendering ─────────────────────────────────────────────────────────────────

def draw_panel(d, x0, y0, bot, grid, blank_rc,
               cell_highlights, last_event,
               score, claims, actions_done, total_actions, slides_done):
    """Render one bot's panel for the current frame state."""
    accent = BOT_COLORS[bot]

    d.rectangle([x0, y0, x0 + PANEL_W, y0 + PANEL_H],
                fill=PANEL_BG, outline=PANEL_BORDER, width=1)

    title_font = load_font(20, bold=True)
    d.text((x0 + PANEL_INNER_PAD, y0 + PANEL_INNER_PAD),
           BOT_DISPLAY[bot], fill=accent, font=title_font)

    bx = x0 + PANEL_INNER_PAD
    by = y0 + PANEL_INNER_PAD + PANEL_TITLE_H
    d.rectangle([bx - 2, by - 2, bx + BOARD_W + 2, by + BOARD_H + 2],
                fill=TANK_BG, outline=TANK_WALL, width=2)

    letter_font = load_font(11, bold=True)
    for r in range(N_ROWS):
        for c in range(N_COLS):
            sx = bx + c * CELL
            sy = by + r * CELL
            ch = grid[r][c]
            is_blank = (r, c) == blank_rc
            highlight = cell_highlights.get((r, c))
            if is_blank:
                fill = BLANK_BG
            elif highlight is not None:
                kind, intensity = highlight
                t = min(1.0, intensity)
                if kind == 'OK':
                    base = accent
                elif kind == 'TAKEN':
                    base = TAKEN_COLOR
                else:
                    base = EMPTY_CELL
                fill = (
                    int(EMPTY_CELL[0] + (base[0] - EMPTY_CELL[0]) * t * 0.85),
                    int(EMPTY_CELL[1] + (base[1] - EMPTY_CELL[1]) * t * 0.85),
                    int(EMPTY_CELL[2] + (base[2] - EMPTY_CELL[2]) * t * 0.85),
                )
            else:
                fill = EMPTY_CELL
            d.rectangle([sx, sy, sx + CELL, sy + CELL],
                        fill=fill, outline=TANK_GRID, width=1)
            if not is_blank and ch != '_':
                tw, th = text_size(d, ch, letter_font)
                d.text((sx + (CELL - tw) // 2, sy + (CELL - th) // 2 - 1),
                       ch, fill=LETTER_FG, font=letter_font)
            elif is_blank:
                # Halo around the blank to make it obvious
                d.rectangle([sx + 1, sy + 1, sx + CELL - 1, sy + CELL - 1],
                            outline=BLANK_HALO, width=1)

    # Stats below the board
    stats_y = by + BOARD_H + 10
    big_font = load_font(22, bold=True)
    sm_font = load_font(11, bold=True)
    val_font = load_font(14)

    score_str = f'+{score}' if score >= 0 else str(score)
    d.text((x0 + PANEL_INNER_PAD, stats_y), 'SCORE', fill=MUTED, font=sm_font)
    d.text((x0 + PANEL_INNER_PAD, stats_y + 14), score_str,
           fill=accent if score > 0 else (TEXT if score == 0 else (240, 130, 130)),
           font=big_font)

    d.text((x0 + PANEL_INNER_PAD + 110, stats_y), 'CLAIMS', fill=MUTED, font=sm_font)
    d.text((x0 + PANEL_INNER_PAD + 110, stats_y + 14), str(claims),
           fill=TEXT, font=big_font)

    d.text((x0 + PANEL_INNER_PAD + 220, stats_y), 'SLIDES', fill=MUTED, font=sm_font)
    d.text((x0 + PANEL_INNER_PAD + 220, stats_y + 14),
           str(slides_done), fill=TEXT, font=big_font)

    d.text((x0 + PANEL_INNER_PAD + 350, stats_y), 'ACTIONS', fill=MUTED, font=sm_font)
    d.text((x0 + PANEL_INNER_PAD + 350, stats_y + 14),
           f'{actions_done}/{total_actions}', fill=TEXT, font=big_font)

    if last_event:
        d.text((x0 + PANEL_INNER_PAD, stats_y + 50), last_event,
               fill=TEXT, font=val_font)


def render_frame(state, frame_idx, total_frames):
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    d = ImageDraw.Draw(img)

    # Header
    d.rectangle([0, 0, CANVAS_W, HEADER_H], fill=HEADER_BG)
    title_font = load_font(26, bold=True)
    sub_font = load_font(14)
    d.text((OUTER_PAD, 14),
           'Word Gem Puzzle  M05 Round 5  (30\u00d730, MiMo vs Kimi)',
           fill=TEXT, font=title_font)
    d.text((OUTER_PAD, 50),
           "Same starting grid, both private. First bot to claim a word wins it; "
           "the other gets TAKEN. Kimi slides; MiMo doesn't.",
           fill=MUTED, font=sub_font)

    # Per-bot panels
    for idx, bot in enumerate(BOT_ORDER):
        px = OUTER_PAD + idx * (PANEL_W + PANEL_GAP)
        py = HEADER_H + OUTER_PAD
        s = state[bot]
        draw_panel(d, px, py, bot, s['grid'], s['blank'],
                   s['highlights'], s['last_event'],
                   s['score'], s['claims'], s['actions_done'],
                   s['total_actions'], s['slides'])

    # Progress bar
    bar_x0 = OUTER_PAD
    bar_x1 = CANVAS_W - OUTER_PAD
    bar_y = HEADER_H - 8
    d.rectangle([bar_x0, bar_y, bar_x1, bar_y + 4], fill=(40, 40, 50))
    if total_frames > 0:
        prog = min(1.0, (frame_idx + 1) / total_frames)
        d.rectangle([bar_x0, bar_y, bar_x0 + int((bar_x1 - bar_x0) * prog),
                     bar_y + 4], fill=(180, 180, 200))

    return img


# ── Frame schedule ───────────────────────────────────────────────────────────

def build_frame_schedule(bot_actions, total_frames, claim_phase_frames):
    """Return per-frame [(bot, action_idx_to_advance_to)] per bot.

    The first claim_phase_frames frames stretch over the first ~few actions
    of each bot (so the claims are clearly visible). The remaining frames
    distribute the slides linearly.
    """
    schedule = {bot: [] for bot in BOT_ORDER}

    for bot in BOT_ORDER:
        actions = bot_actions[bot]
        n_total = len(actions)

        # Find action index after the last W (claim attempt). Slides
        # following that are the "spinning" tail.
        last_W = -1
        for i, (kind, *_rest) in enumerate(actions):
            if kind in ('OK', 'TAKEN', 'DUP', 'UNKNOWN') and \
               actions[i][0] != 'SLIDE':
                last_W = i
        n_claim_phase = last_W + 1 if last_W >= 0 else 0

        # During claim phase: linearly advance from 0 to n_claim_phase
        # over claim_phase_frames frames.
        for f in range(claim_phase_frames):
            prog = (f + 1) / claim_phase_frames
            schedule[bot].append(int(prog * n_claim_phase))

        # During slide phase: linearly advance from n_claim_phase to n_total
        # over the remaining frames.
        slide_frames = total_frames - claim_phase_frames
        for f in range(slide_frames):
            prog = (f + 1) / slide_frames
            schedule[bot].append(n_claim_phase + int(prog * (n_total - n_claim_phase)))

    return schedule


def replay_to_state(bot, actions, n_done, initial_grid, initial_blank):
    """Replay the first n_done actions for a bot, returning the rendered state."""
    grid = [row[:] for row in initial_grid]
    blank = initial_blank
    highlights = {}
    score = 0
    claims = 0
    slides = 0
    last_event = None

    for i in range(min(n_done, len(actions))):
        kind, word_or_dir, pts, orient, r, c = actions[i]
        if kind == 'SLIDE':
            blank = apply_slide(grid, blank, word_or_dir)
            slides += 1
            last_event = f'Slide {word_or_dir}'
        elif kind == 'OK':
            score += pts
            claims += 1
            last_event = f'OK  {word_or_dir} {orient} {r},{c}  {"+" if pts >= 0 else ""}{pts}'
            for cell in cells_for_claim(orient, r, c, word_or_dir):
                highlights[cell] = ('OK', 1.0)
        elif kind == 'TAKEN':
            last_event = f'TAKEN  {word_or_dir} {orient} {r},{c}'
            for cell in cells_for_claim(orient, r, c, word_or_dir):
                highlights[cell] = ('TAKEN', 1.0)
        elif kind == 'DUP':
            last_event = f'DUP  {word_or_dir}'

    # Decay older highlights so the most recent claim glows brightest.
    # We can't do a true time-decay without tracking when each was set;
    # instead, freeze them at intensity 1.0 (they're dramatic enough as-is).

    return dict(grid=grid, blank=blank, highlights=highlights,
                score=score, claims=claims, slides=slides,
                actions_done=n_done, total_actions=len(actions),
                last_event=last_event)


# ── OG image (1200x630) ──────────────────────────────────────────────────────

def render_og_board(d_canvas, x0, y0, board_w, board_h, bot, grid, blank_rc,
                    highlights):
    """Draw a single bot's grid panel for the OG image at (x0, y0) of the
    given pixel size. Cell size is computed to fit."""
    accent = BOT_COLORS[bot]
    cell = min(board_w // N_COLS, board_h // N_ROWS)
    grid_w = cell * N_COLS
    grid_h = cell * N_ROWS

    # Centred within (board_w, board_h)
    bx = x0 + (board_w - grid_w) // 2
    by = y0 + (board_h - grid_h) // 2

    d_canvas.rectangle([bx - 3, by - 3, bx + grid_w + 3, by + grid_h + 3],
                       fill=TANK_BG, outline=TANK_WALL, width=2)

    letter_font = load_font(max(8, cell - 4), bold=True)
    for r in range(N_ROWS):
        for c in range(N_COLS):
            sx = bx + c * cell
            sy = by + r * cell
            ch = grid[r][c]
            is_blank = (r, c) == blank_rc
            highlight = highlights.get((r, c))
            if is_blank:
                fill = BLANK_BG
            elif highlight is not None:
                kind, _intensity = highlight
                base = accent if kind == 'OK' else TAKEN_COLOR
                t = 0.85
                fill = (
                    int(EMPTY_CELL[0] + (base[0] - EMPTY_CELL[0]) * t),
                    int(EMPTY_CELL[1] + (base[1] - EMPTY_CELL[1]) * t),
                    int(EMPTY_CELL[2] + (base[2] - EMPTY_CELL[2]) * t),
                )
            else:
                fill = EMPTY_CELL
            d_canvas.rectangle([sx, sy, sx + cell, sy + cell],
                               fill=fill, outline=TANK_GRID, width=1)
            if not is_blank and ch != '_' and cell >= 8:
                tw, th = text_size(d_canvas, ch, letter_font)
                d_canvas.text((sx + (cell - tw) // 2, sy + (cell - th) // 2 - 1),
                              ch, fill=LETTER_FG, font=letter_font)
            elif is_blank:
                d_canvas.rectangle([sx + 1, sy + 1, sx + cell - 1, sy + cell - 1],
                                   outline=BLANK_HALO, width=1)


def make_og_image(grid, blank_rc, bot_actions, out_path):
    """1200x630 OG image: two grids side by side, no explanatory text.

    Replays only up to each bot's last claim (OK/TAKEN). Slides after the
    last claim would just shuffle letters under the highlights and make the
    annotated cells inconsistent with the word that was claimed there.
    """
    OG_W, OG_H = 1200, 630
    canvas = Image.new('RGB', (OG_W, OG_H), BG)
    d = ImageDraw.Draw(canvas)

    final_state = {}
    for bot in BOT_ORDER:
        actions = bot_actions[bot]
        last_claim_idx = -1
        for i, (kind, *_rest) in enumerate(actions):
            if kind in ('OK', 'TAKEN', 'DUP'):
                last_claim_idx = i
        n_replay = last_claim_idx + 1 if last_claim_idx >= 0 else 0
        final_state[bot] = replay_to_state(bot, actions, n_replay,
                                            grid, blank_rc)

    f_b = lambda sz: load_font(sz, bold=True)

    # Layout: two big grids side-by-side. Reserve a thin top strip for one
    # label line per board (bot name + score), nothing else.
    pad = 24
    label_h = 32
    avail_w = OG_W - 3 * pad             # left pad + middle gap + right pad
    each_w = avail_w // 2
    each_h = OG_H - 2 * pad - label_h

    for idx, bot in enumerate(['mimo', 'kimi']):
        s = final_state[bot]
        gx = pad + idx * (each_w + pad)
        gy = pad

        accent = BOT_COLORS[bot]
        score_str = f'+{s["score"]}' if s['score'] > 0 else str(s['score'])
        label = f'{BOT_DISPLAY[bot]}   {score_str}'
        d.text((gx, gy), label, fill=accent, font=f_b(22))

        render_og_board(d, gx, gy + label_h, each_w, each_h, bot,
                        s['grid'], s['blank'], s['highlights'])

    canvas.save(out_path, optimize=True)


# ── MP4 encoding ─────────────────────────────────────────────────────────────

def encode_mp4(frames, out_path, fps):
    tmpdir = tempfile.mkdtemp(prefix='wgp_m05r5_')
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


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--log', default='results.log')
    p.add_argument('--frames', type=int, default=180,
                   help='animation frames (default 180; ~7.5s at 24fps)')
    p.add_argument('--claim-frames', type=int, default=40,
                   help='frames spent on the claim phase (default 40)')
    p.add_argument('--mp4', default='M05_R5.mp4')
    p.add_argument('--og', default='og_image.png')
    p.add_argument('--fps', type=int, default=FPS)
    p.add_argument('--no-mp4', action='store_true',
                   help='skip mp4 rendering, just generate the OG image')
    args = p.parse_args()

    grid, blank_rc, bot_actions = parse_M05_R5(args.log)

    for bot in BOT_ORDER:
        n_ok = sum(1 for a in bot_actions[bot] if a[0] == 'OK')
        n_taken = sum(1 for a in bot_actions[bot] if a[0] == 'TAKEN')
        n_slide = sum(1 for a in bot_actions[bot] if a[0] == 'SLIDE')
        print(f'[+] {bot}: {len(bot_actions[bot])} actions  '
              f'({n_ok} OK, {n_taken} TAKEN, {n_slide} slides)')

    print(f'[+] writing og image → {args.og}')
    make_og_image(grid, blank_rc, bot_actions, args.og)
    print(f'    {args.og} = {os.path.getsize(args.og) // 1024} KB')

    if args.no_mp4:
        return

    schedule = build_frame_schedule(bot_actions, args.frames, args.claim_frames)

    print(f'[+] rendering {args.frames} frames + {HOLD_END_FRAMES} hold...')
    frames = []
    for f in range(args.frames):
        state = {}
        for bot in BOT_ORDER:
            n_done = schedule[bot][f]
            state[bot] = replay_to_state(bot, bot_actions[bot], n_done,
                                          grid, blank_rc)
        frames.append(render_frame(state, f, args.frames))
        if (f + 1) % 30 == 0:
            print(f'    frame {f + 1}/{args.frames}')

    final = frames[-1]
    for _ in range(HOLD_END_FRAMES):
        frames.append(final)

    print(f'[+] encoding mp4 → {args.mp4}')
    encode_mp4(frames, args.mp4, args.fps)
    print(f'    {args.mp4} = {os.path.getsize(args.mp4) // 1024} KB')


if __name__ == '__main__':
    main()
