#!/home/rrezel/.venvs/llmcomp/bin/python
"""
WhiteoutRows visualiser (AICC December 2026, Day 7).

Replays one game from the race's spectator feed (events/*.jsonl), drop by
drop. The real board is in the middle; on each side is what that bot knows
at that moment: its own pieces and the opponent's revealed ones. The
opponent's newest piece is missing from a bot's view until the server
reveals it a turn later, unless the bot's own piece has landed on top of it
in the same column: then the bot knows the cell below is the opponent's (any
occupied cell that isn't yours is), and its view shows it. Every drop is re-checked against the rules (gravity, rows,
the winning four), so a wrong feed can't produce a wrong picture.

    ~/.venvs/llmcomp/bin/python visualize_whiteout.py --list
    ~/.venvs/llmcomp/bin/python visualize_whiteout.py --a chatgpt --b claude --board B2

Writes NAME.mp4 and NAME_og.png (1200x630 still of the end). Uses the venv from
requirements-visualize.txt (imageio-ffmpeg: CPU libx264; never the GPU).
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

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

W_PX, H_PX = 1280, 720
FPS = 24
PER_DROP = 22            # frames per drop
FALL = 8                 # frames of the falling animation
HOLD_END = FPS * 5

BG = (12, 18, 28)
PANEL = (22, 31, 46)
HOLE = (34, 48, 73)
FRAME = (15, 23, 36)
TEXT = (236, 242, 248)
MUTED = (140, 156, 176)
WIN = (74, 222, 128)
COL = {'A': (250, 204, 21), 'B': (244, 114, 182)}


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    try:
        return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)
    except OSError:
        return ImageFont.load_default()


def slug(name):
    return name.split('_')[0]


def label(name):
    return LABELS.get(slug(name), (name, ''))[0]


# ── Feed ─────────────────────────────────────────────────────────────────────

def load_games(path):
    games, order = {}, []
    with open(path, encoding='utf-8') as f:
        for line in f:
            ev = json.loads(line)
            if ev['t'] == 'game':
                games[ev['id']] = dict(ev, drops=[], end=None)
                order.append(ev['id'])
            elif ev['t'] == 'drop' and ev['id'] in games:
                games[ev['id']]['drops'].append(ev)
            elif ev['t'] == 'end' and ev['id'] in games:
                games[ev['id']]['end'] = ev
    return [games[i] for i in order]


LINES = ((0, 1), (1, 0), (1, 1), (1, -1))


def four_cells(grid, r, c, W, H):
    me, out = grid[r][c], []
    for dr, dc in LINES:
        line = [(r, c)]
        for s in (1, -1):
            rr, cc = r + s * dr, c + s * dc
            while 0 <= rr < H and 0 <= cc < W and grid[rr][cc] == me:
                line.append((rr, cc))
                rr += s * dr
                cc += s * dc
        if len(line) >= 4:
            out += line
    return out


def replay(g):
    """Yield (grid, drop, four) after each drop, checking the feed against the rules."""
    W, H = g['W'], g['H']
    grid = [[None] * W for _ in range(H)]
    hts = [0] * W
    for k, d in enumerate(g['drops']):
        want = 'AB'[k % 2]
        if d['side'] != want or d['row'] != hts[d['col']]:
            sys.exit(f"feed inconsistent at drop {k + 1}: {d}")
        grid[d['row']][d['col']] = d['side']
        hts[d['col']] += 1
        four = four_cells(grid, d['row'], d['col'], W, H)
        if four and k != len(g['drops']) - 1:
            sys.exit(f"four before the last drop at drop {k + 1}")
        yield [row[:] for row in grid], d, four


def view(drops_so_far, side, W, H):
    """What `side` knows after these drops: own pieces, opponent pieces except
    the opponent's newest, which it knows only if one of its own pieces has
    landed on top of it in the same column. Returns (grid, hidden, inferred)."""
    grid = [[None] * W for _ in range(H)]
    opp = [d for d in drops_so_far if d['side'] != side]
    hidden = opp[-1] if opp else None
    for d in drops_so_far:
        if d is hidden:
            continue
        grid[d['row']][d['col']] = d['side']
    if hidden:
        above_mine = any(d['side'] == side and d['col'] == hidden['col'] and d['row'] > hidden['row']
                         for d in drops_so_far)
        if above_mine:
            grid[hidden['row']][hidden['col']] = hidden['side']
            return grid, hidden, True
    return grid, hidden, False


# ── Drawing ──────────────────────────────────────────────────────────────────

def board(d, grid, x, y, cell, W, H, four=(), dashed=None, falling=None):
    d.rounded_rectangle([x - 8, y - 8, x + cell * W + 8, y + cell * H + 8], radius=10, fill=FRAME)
    rad = cell * 0.4
    fourset = set(four)
    for r in range(H):
        for c in range(W):
            cx, cy = x + (c + 0.5) * cell, y + (H - r - 0.5) * cell
            v = grid[r][c]
            if falling and (r, c) == falling[:2]:
                v = None
            fill = COL[v] if v in COL else HOLE
            d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=fill)
            if (r, c) in fourset:
                d.ellipse([cx - rad - 4, cy - rad - 4, cx + rad + 4, cy + rad + 4], outline=WIN, width=4)
    if falling:
        r, c, side, frac = falling
        cx = x + (c + 0.5) * cell
        top = y - cell * 0.6
        cy = top + ((y + (H - r - 0.5) * cell) - top) * frac
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=COL[side])
    if dashed:
        r, c = dashed
        cx, cy = x + (c + 0.5) * cell, y + (H - r - 0.5) * cell
        rr = rad + 5
        for k in range(12):          # dashed ring
            a0 = k * 30
            d.arc([cx - rr, cy - rr, cx + rr, cy + rr], a0, a0 + 18, fill=TEXT, width=3)


def render(g, out, title):
    W, H = g['W'], g['H']
    steps = list(replay(g))
    names = {'A': g['A'], 'B': g['B']}
    end = g['end'] or {}
    ff = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W_PX}x{H_PX}', '-r', str(FPS), '-i', '-', *encoder(),
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out + '.mp4'],
        stdin=subprocess.PIPE)

    big = min(560 / W, 420 / H)
    small = min(300 / W, 230 / H)
    bx, by = (W_PX - big * W) / 2, 170
    sx = {'A': 40, 'B': W_PX - 40 - small * W}
    sy = 250

    def frame(k, grid, d, four, frac=None, result=None):
        img = Image.new('RGB', (W_PX, H_PX), BG)
        dr = ImageDraw.Draw(img)
        dr.text((40, 26), title, font=font(30, True), fill=TEXT)
        sd = "sudden death · " if g['label'] == 'SD' else ""
        dr.text((40, 66), f"WhiteoutRows · {sd}board {g['label']} · {W}×{H} · "
                          f"each bot sees the other's moves one turn late",
                font=font(17), fill=MUTED)
        drops = g['drops'][:k]
        falling = (d['row'], d['col'], d['side'], frac) if (d and frac is not None) else None
        hid = None
        if d and frac is None and not result:
            hid = (d['row'], d['col'])
        board(dr, grid, bx, by, big, W, H, four=four if result else (), dashed=hid, falling=falling)
        dr.text((W_PX / 2, by - 30), "The real board", font=font(20, True), fill=TEXT, anchor='mm')
        for s in 'AB':
            v, hidden, inferred = view(drops, s, W, H)
            x = sx[s]
            dr.text((x + small * W / 2, sy - 64), f"{label(names[s])}", font=font(24, True),
                    fill=COL[s], anchor='mm')
            dr.text((x + small * W / 2, sy - 36), f"plays {s}{' (first)' if s == 'A' else ''} · what it knows",
                    font=font(15), fill=MUTED, anchor='mm')
            # At the end, still show what the bot knew, and ring the piece it
            # never saw (where it really landed); during play the ring is left
            # off, since the bot doesn't know where that piece is.
            ring = (hidden['row'], hidden['col']) if (result and hidden and not inferred) else None
            board(dr, v, x, sy, small, W, H, dashed=ring)
            if hidden:
                opp = label(names['B' if s == 'A' else 'A'])
                if not result:
                    cap = f"newest {opp} piece: {'deduced' if inferred else 'unseen'}"
                elif inferred:
                    cap = f"had deduced {opp}'s last piece"
                elif hidden is drops[-1] and end.get('reason') == 'four':
                    cap = "never saw the winning piece (ringed)"
                else:
                    cap = f"never saw {opp}'s last piece (ringed)"
                dr.text((x + small * W / 2, sy + small * H + 30), cap,
                        font=font(14), fill=MUTED, anchor='mm')
            clock = next((dd['ms'] for dd in reversed(drops) if dd['side'] == s), 20000)
            dr.text((x + small * W / 2, sy + small * H + 56), f"clock {clock / 1000:.1f} s",
                    font=font(15), fill=TEXT, anchor='mm')
        if d and not result:
            mover = label(names[d['side']])
            other = label(names['B' if d['side'] == 'A' else 'A'])
            dr.text((W_PX / 2, by + big * H + 34),
                    f"Drop {k}: {mover} plays column {d['col']}"
                    + (f" (after FULL in {', '.join(map(str, d['fulls']))})" if d['fulls'] else ""),
                    font=font(20, True), fill=TEXT, anchor='mm')
            if frac is None:
                dr.text((W_PX / 2, by + big * H + 62), f"dashed ring: {other} can't see this piece yet",
                        font=font(16), fill=MUTED, anchor='mm')
        if result:
            dr.text((W_PX / 2, by + big * H + 40), result, font=font(26, True), fill=WIN, anchor='mm')
        return img

    final = None
    for k, (grid, d, four) in enumerate(steps, 1):
        for f in range(PER_DROP):
            if f < FALL:
                img = frame(k, grid, d, four, frac=(f + 1) / FALL)
            else:
                img = frame(k, grid, d, four)
            ff.stdin.write(img.tobytes())
    grid, d, four = steps[-1]
    if end.get('winner'):
        res = f"{label(names[end['winner']])} wins" + (" with four in a row" if end['reason'] == 'four'
                                                        else f" ({end['reason']})")
    else:
        res = "Draw: the board is full" if end.get('reason') == 'full' else f"No result ({end.get('reason')})"
    final = frame(len(steps), grid, None, four, result=res)
    for _ in range(HOLD_END):
        ff.stdin.write(final.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    og = final.resize((1120, 630), Image.LANCZOS)
    canvas = Image.new('RGB', (1200, 630), BG)
    canvas.paste(og, (40, 0))
    canvas.save(out + '_og.png')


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    feeds = sorted(glob.glob(os.path.join(HERE, 'events', '*.jsonl')))
    ap.add_argument('--feed', default=feeds[-1] if feeds else None)
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--a', help='bot slug playing A')
    ap.add_argument('--b', help='bot slug playing B')
    ap.add_argument('--board', help='B1, B2, B3 or SD')
    ap.add_argument('--out', help='output name without extension')
    args = ap.parse_args()
    if not args.feed:
        sys.exit("no events/*.jsonl feed found")
    games = load_games(args.feed)
    if args.list:
        for g in games:
            e = g['end'] or {}
            print(f"{g['label']:3} A={slug(g['A']):8} B={slug(g['B']):8} drops={len(g['drops']):3} "
                  f"winner={e.get('winner')} {e.get('reason')}")
        return
    if not FFMPEG:
        sys.exit("no ffmpeg: install requirements-visualize.txt into ~/.venvs/llmcomp")
    pick = [g for g in games if slug(g['A']) == args.a and slug(g['B']) == args.b and g['label'] == args.board]
    if len(pick) != 1:
        sys.exit(f"{len(pick)} games match --a {args.a} --b {args.b} --board {args.board}")
    g = pick[0]
    out = os.path.join(HERE, args.out or f"{args.board.lower()}_{args.a}_v_{args.b}")
    title = f"{label(g['A'])} vs {label(g['B'])}"
    render(g, out, title)
    print(f"wrote {out}.mp4 and {out}_og.png")


if __name__ == '__main__':
    main()
