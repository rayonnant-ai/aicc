#!/home/rrezel/.venvs/llmcomp/bin/python
"""
ThinIce game visualiser (AICC December 2026, Day 2).

Replays one game from results.log with the server's own rules (server.slide),
so the picture can't disagree with the referee.

    ~/.venvs/llmcomp/bin/python visualize_game.py --list [--min-plies 30]
    ~/.venvs/llmcomp/bin/python visualize_game.py --a chatgpt --b qwen --board B3 [--out NAME]

--a is the bot playing A (moves first) in the game you want; each board is
played twice per matchup with sides swapped, so (--a, --b, --board) picks
exactly one game. Writes NAME.mp4 (animation) and NAME_og.png (1200x630 still
of the final position). Uses the venv from requirements-visualize.txt
(imageio-ffmpeg: CPU libx264; never the GPU).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

import server

try:   # static CPU ffmpeg with libx264, from requirements-visualize.txt
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    FFMPEG = shutil.which('ffmpeg')

HERE = os.path.dirname(os.path.abspath(__file__))

LABELS = {
    'claude': ('Claude', 'Fable 5.2'), 'chatgpt': ('ChatGPT', 'GPT-6.2 Astra'),
    'gemini': ('Gemini', '4 Argon'), 'grok': ('Grok', '4.7'),
    'kimi': ('Kimi', 'K3.1 Pro'), 'deepseek': ('DeepSeek', 'V4-Pro-0813'),
    'glm': ('GLM', '5.4'), 'minimax': ('MiniMax', 'M4'), 'muse': ('Muse', 'Wonder'),
    'nemo': ('Nemotron', '3 Ultra'), 'qwen': ('Qwen', '4 Max'), 'mimo': ('MiMo', 'V2.6 Pro'),
}

# ── Look ─────────────────────────────────────────────────────────────────────
W_PX, H_PX = 1280, 720            # video frame (even sizes for yuv420p)
FPS = 24
FRAMES_PER_CELL = 2               # slide speed
MIN_FRAMES_PER_MOVE = 8
HOLD_END = FPS * 3

BG = (14, 17, 24)
PANEL = (24, 28, 38)
TEXT = (236, 238, 243)
MUTED = (150, 156, 170)
ROCK = (78, 74, 70)
ROCK_EDGE = (110, 104, 98)
WATER = (16, 44, 82)
WATER_RIPPLE = (28, 66, 112)
ICE = {4: (226, 240, 252), 3: (178, 214, 240), 2: (124, 178, 222), 1: (78, 134, 190)}
CRACK = (40, 70, 110)
COL_A = (250, 204, 21)            # skater A
COL_B = (244, 114, 182)           # skater B
WIN = (134, 239, 172)
LOSE = (252, 165, 165)


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    try:
        return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)
    except OSError:
        return ImageFont.load_default()


def slug(name):
    return name.replace('_thinice_bot', '')


# ── Log parsing ──────────────────────────────────────────────────────────────

MOVE_RE = re.compile(r'^([AB])([NESW])(\d+)\(([\d.]+)s\)$')
END_RE = re.compile(r'^([AB]):(timeout|illegal)')


def parse_log(path):
    text = open(path, encoding='utf-8').read()
    boards = {}
    for m in re.finditer(r'^Board (\S+) (\d+)x(\d+):\n((?:  \S+\n)+)', text, re.M):
        boards[m.group(1)] = [r.strip() for r in m.group(4).splitlines()]
    games = []
    for m in re.finditer(
            r'^  game (\S+) A=(\S+) B=(\S+)\n(?:    note:.*\n)*    moves: (.*)\n'
            r'    clocks left: A (-?[\d.]+)s  B (-?[\d.]+)s\n'
            r'    result: (?:(\S+) wins \((\w+), (\d+) plies\)|no winner \((\w+))', text, re.M):
        moves, end = [], None
        for tok in m.group(4).split():
            mm = MOVE_RE.match(tok)
            if mm:
                moves.append((mm.group(1), mm.group(2), int(mm.group(3)), float(mm.group(4))))
            elif END_RE.match(tok):
                end = tok
        games.append({
            'board': m.group(1), 'a': slug(m.group(2)), 'b': slug(m.group(3)),
            'moves': moves, 'end': end,
            'winner': slug(m.group(7)) if m.group(7) else None,
            'reason': m.group(8) or m.group(10), 'plies': len(moves),
        })
    return boards, games


# ── Replay ───────────────────────────────────────────────────────────────────

def initial_state(rows):
    grid, pos = [], {}
    for r, row in enumerate(rows):
        line = []
        for c, ch in enumerate(row):
            if ch in 'AB':
                pos[ch] = (r, c)
                line.append(server.START_DURABILITY)
            else:
                line.append(server.ROCK if ch == '#' else int(ch))
        grid.append(line)
    return grid, pos


def replay(rows, moves):
    """Yield (grid_before, pos_before, move, end, worn) per move; checks
    every logged move against the server's rules."""
    grid, pos = initial_state(rows)
    for side, d, n, t in moves:
        other = pos['B' if side == 'A' else 'A']
        res = server.slide(grid, pos[side], other, d)
        if res is None or len(res[1]) != n:
            sys.exit(f"replay mismatch at {side}{d}{n}: the log and server.slide disagree")
        end, worn = res
        yield [row[:] for row in grid], dict(pos), (side, d, t), end, worn
        for r, c in worn:
            grid[r][c] -= 1
        pos[side] = end
    yield [row[:] for row in grid], dict(pos), None, None, []


# ── Drawing ──────────────────────────────────────────────────────────────────

class Layout:
    def __init__(self, rows, w, h, left, top, max_w, max_h):
        self.H, self.W = len(rows), len(rows[0])
        self.cell = min(max_w // self.W, max_h // self.H)
        self.x0 = left + (max_w - self.cell * self.W) // 2
        self.y0 = top + (max_h - self.cell * self.H) // 2

    def xy(self, r, c):
        return self.x0 + c * self.cell, self.y0 + r * self.cell

    def centre(self, r, c):
        x, y = self.xy(r, c)
        return x + self.cell / 2, y + self.cell / 2


def draw_board(d, lay, grid, digits=True):
    s = lay.cell
    f = font(max(10, s // 3), True)
    for r in range(lay.H):
        for c in range(lay.W):
            x, y = lay.xy(r, c)
            v = grid[r][c]
            box = [x + 1, y + 1, x + s - 1, y + s - 1]
            if v == server.ROCK:
                d.rounded_rectangle(box, radius=s // 6, fill=ROCK, outline=ROCK_EDGE)
            elif v <= 0:
                d.rectangle(box, fill=WATER)
                d.arc([x + s * .2, y + s * .3, x + s * .8, y + s * .7], 200, 340, fill=WATER_RIPPLE, width=2)
            else:
                d.rectangle(box, fill=ICE[v])
                if v <= 2:   # visible cracks on worn ice
                    d.line([x + s * .2, y + s * .3, x + s * .5, y + s * .55, x + s * .45, y + s * .8],
                           fill=CRACK, width=1)
                if v == 1:
                    d.line([x + s * .5, y + s * .55, x + s * .8, y + s * .45], fill=CRACK, width=1)
                if digits:
                    tw = d.textlength(str(v), font=f)
                    d.text((x + (s - tw) / 2, y + s * .28), str(v), font=f,
                           fill=(40, 60, 90) if v >= 3 else (230, 240, 250))


def draw_skater(d, lay, rc, colour, label):
    cx, cy = rc
    rad = lay.cell * 0.36
    d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=colour, outline=(20, 20, 20), width=2)
    f = font(int(rad * 1.1), True)
    tw = d.textlength(label, font=f)
    d.text((cx - tw / 2, cy - rad * 0.62), label, font=f, fill=(20, 20, 20))


def draw_panel(d, x, game, ply, total, clocks, last, result=None):
    def who(side):
        s = game['a'] if side == 'A' else game['b']
        return LABELS.get(s, (s, ''))
    y = 110
    for side, col in (('A', COL_A), ('B', COL_B)):
        name, model = who(side)
        d.ellipse([x, y + 4, x + 22, y + 26], fill=col)
        d.text((x + 34, y), name, font=font(26, True), fill=TEXT)
        d.text((x + 34, y + 34), f"{model} · plays {side}" + (" (moves first)" if side == 'A' else ""),
               font=font(15), fill=MUTED)
        d.text((x + 34, y + 58), f"clock {clocks[side]:5.2f}s", font=font(16), fill=MUTED)
        y += 110
    d.text((x, y + 10), f"Move {ply} / {total}", font=font(22, True), fill=TEXT)
    if last:
        side, dr, t = last
        d.text((x, y + 44), f"{who(side)[0]}: {dr}  ({t:.2f}s)", font=font(18), fill=MUTED)
    if result:
        text, col = result
        head, _, why = text.partition(': ')
        d.text((x, y + 96), head, font=font(26, True), fill=col)
        if why:
            d.text((x, y + 132), why, font=font(17), fill=col)
    ly = 560
    for v in (4, 3, 2, 1):
        d.rectangle([x + (4 - v) * 52, ly, x + (4 - v) * 52 + 40, ly + 26], fill=ICE[v])
        d.text((x + (4 - v) * 52 + 14, ly + 3), str(v), font=font(15, True), fill=(40, 60, 90) if v >= 3 else TEXT)
    d.rectangle([x + 4 * 52, ly, x + 4 * 52 + 40, ly + 26], fill=WATER)
    d.rectangle([x + 5 * 52, ly, x + 5 * 52 + 40, ly + 26], fill=ROCK)
    d.text((x, ly + 34), "durability 4 → 1      water      rock", font=font(13), fill=MUTED)


def result_text(game):
    if game['winner'] is None:
        return ("No winner", MUTED)
    name = LABELS.get(game['winner'], (game['winner'],))[0]
    why = {'no_moves': 'opponent has no legal move', 'illegal': 'opponent sent an illegal move',
           'timeout': "opponent's clock ran out", 'disconnected': 'opponent disconnected'}[game['reason']]
    return (f"{name} wins: {why}", WIN)


def encoder():
    """libx264 if this ffmpeg has it, else MPEG-4 Part 2 with a loud warning.
    CPU encoders only: never use the GPU (NVENC) on this machine, it crashes it."""
    probe = subprocess.run([FFMPEG, '-v', 'error', '-f', 'lavfi', '-i', 'color=s=64x64:d=0.2',
                            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-f', 'null', '-'],
                           capture_output=True)
    if probe.returncode == 0:
        return ['-c:v', 'libx264', '-preset', 'medium', '-crf', '20']
    print("WARNING: this ffmpeg has no libx264; writing MPEG-4 Part 2, which most browsers "
          "can't play. Re-encode to H.264 before publishing.", file=sys.stderr)
    return ['-c:v', 'mpeg4', '-qscale:v', '3']


def render(game, rows, out, title):
    lay = Layout(rows, W_PX, H_PX, 30, 90, 820, 600)
    steps = list(replay(rows, game['moves']))
    total = len(game['moves'])
    clocks = {'A': 20.0, 'B': 20.0}
    ff = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W_PX}x{H_PX}', '-r', str(FPS), '-i', '-', *encoder(),
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out + '.mp4'],
        stdin=subprocess.PIPE)

    def frame(grid, pos_px, ply, last, result=None):
        img = Image.new('RGB', (W_PX, H_PX), BG)
        d = ImageDraw.Draw(img)
        d.text((30, 22), title, font=font(30, True), fill=TEXT)
        d.text((30, 60), f"Board {game['board']} · {lay.W}×{lay.H}", font=font(16), fill=MUTED)
        draw_board(d, lay, grid)
        for side, col in (('A', COL_A), ('B', COL_B)):
            draw_skater(d, lay, pos_px[side], col, side)
        d.rounded_rectangle([880, 90, W_PX - 30, H_PX - 30], radius=14, fill=PANEL)
        draw_panel(d, 905, game, ply, total, clocks, last, result)
        return img

    last_img = None
    for i, (grid, pos, mv, end, worn) in enumerate(steps):
        if mv is None:
            break
        side, dr, t = mv
        path = worn + [end]          # start, cells passed, stop
        n = max(MIN_FRAMES_PER_MOVE, FRAMES_PER_CELL * (len(path) - 1))
        g = [row[:] for row in grid]
        for k in range(n + 1):
            f = k / n * (len(path) - 1)
            j = int(f)
            # wear each cell once the skater has left it
            for (r, c) in path[:j]:
                g[r][c] = grid[r][c] - 1
            a = lay.centre(*path[j])
            b = lay.centre(*path[min(j + 1, len(path) - 1)])
            frac = f - j
            px = {s: lay.centre(*pos[s]) for s in 'AB'}
            px[side] = (a[0] + (b[0] - a[0]) * frac, a[1] + (b[1] - a[1]) * frac)
            if k == n:
                clocks[side] -= t
            last_img = frame(g, px, i + 1 if k == n else i, mv if k == n else (steps[i - 1][2] if i else None))
            ff.stdin.write(last_img.tobytes())

    grid, pos = steps[-1][0], steps[-1][1]
    final = frame(grid, {s: lay.centre(*pos[s]) for s in 'AB'}, total,
                  steps[-2][2] if len(steps) > 1 else None, result_text(game))
    for _ in range(HOLD_END):
        ff.stdin.write(final.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    og = final.resize((1120, 630), Image.LANCZOS)
    canvas = Image.new('RGB', (1200, 630), BG)
    canvas.paste(og, (40, 0))
    canvas.save(out + '_og.png')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--log', default=os.path.join(HERE, 'results.log'))
    ap.add_argument('--list', action='store_true', help='list played games, longest first')
    ap.add_argument('--min-plies', type=int, default=0)
    ap.add_argument('--a', help='bot slug playing A in the chosen game')
    ap.add_argument('--b', help='bot slug playing B')
    ap.add_argument('--board', help='B1..B5 or SD')
    ap.add_argument('--out', help='output name without extension')
    args = ap.parse_args()
    if not FFMPEG and not args.list:
        sys.exit("no ffmpeg: install requirements-visualize.txt into ~/.venvs/llmcomp")

    boards, games = parse_log(args.log)
    if not boards or not games:
        sys.exit(f"no boards or games found in {args.log}")
    if args.list:
        played = sorted((g for g in games if g['plies'] >= max(1, args.min_plies)),
                        key=lambda g: -g['plies'])
        for g in played:
            print(f"{g['plies']:4d} plies  {g['board']:3}  A={g['a']:9} B={g['b']:9} "
                  f"winner={g['winner']} ({g['reason']})")
        return
    if not (args.a and args.b and args.board):
        sys.exit("give --a, --b and --board, or --list")
    match = [g for g in games if g['a'] == args.a and g['b'] == args.b and g['board'] == args.board]
    if len(match) != 1:
        sys.exit(f"expected exactly one game for A={args.a} B={args.b} {args.board}, found {len(match)}")
    game = match[0]
    if game['plies'] == 0:
        sys.exit("that game has no moves (forfeit)")
    out = args.out or os.path.join(HERE, f"{args.a}_v_{args.b}_{args.board}")
    la, lb = LABELS[game['a']][0], LABELS[game['b']][0]
    render(game, boards[game['board']], out, f"ThinIce · {la} vs {lb}")
    print(f"wrote {out}.mp4 and {out}_og.png ({game['plies']} moves, {result_text(game)[0]})")


if __name__ == '__main__':
    main()
