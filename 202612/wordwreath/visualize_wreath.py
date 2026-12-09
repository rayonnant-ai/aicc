#!/home/rrezel/.venvs/llmcomp/bin/python
"""
WordWreath visualiser (AICC December 2026, Day 3).

Types out two bots' wreaths from one round of results.log, word by word:
each word's first and last k letters (its joints) are highlighted, so you can
see the last letters of one word match the first letters of the next, and an
arrow after the last word marks that it leads back to the first. Both chains type at the same pace.
Every submission is re-checked with the server's own validator before drawing.

    ~/.venvs/llmcomp/bin/python visualize_wreath.py --round 1 --a chatgpt --b claude [--out NAME]

Writes NAME.mp4 (animation) and NAME_og.png (1200x630 still of the finished
chains). Uses the venv from requirements-visualize.txt (imageio-ffmpeg: CPU
libx264; never the GPU).
"""
import argparse
import math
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
CELLS_PER_FRAME = 2.0             # both chains type at the same pace
HOLD_END = FPS * 4

BG = (14, 20, 18)
TEXT = (236, 240, 236)
MUTED = (150, 166, 158)
GOLD = (250, 204, 21)
JOINT_TXT = (255, 236, 236)
JOINT_BG = (150, 36, 44)                    # joints: berry red
CLOSE = (250, 204, 21)


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    try:
        return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)
    except OSError:
        return ImageFont.load_default()


# ── Log parsing ──────────────────────────────────────────────────────────────

def parse_round(path, rnd):
    text = open(path, encoding='utf-8').read()
    m = re.search(rf'========== ROUND {rnd} \(k=(\d), N=(\d+)\) ==========\n(.*?)(?=\n========== |\Z)',
                  text, re.S)
    if not m:
        sys.exit(f"round {rnd} not found in {path}")
    k, n, body = int(m.group(1)), int(m.group(2)), m.group(3)
    words = re.search(r'^words: (.*)$', body, re.M).group(1).split()
    subs = {}
    for bot, sub in re.findall(r'^  (\w+?)_wordwreath_bot .*\n    submission \(\d+ lines\): ?(.*)$',
                               body, re.M):
        subs[bot] = sub.split()
    return k, n, words, subs


# ── Drawing ──────────────────────────────────────────────────────────────────

def mono(size, bold=False):
    name = 'DejaVuSansMono-Bold.ttf' if bold else 'DejaVuSansMono.ttf'
    try:
        return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)
    except OSError:
        return ImageFont.load_default()


class Chain:
    """A wreath written out word by word, separated by spaces. Each word's
    first and last k letters (its joints) are highlighted, so the last k
    letters of one word visibly match the first k of the next. A return arrow
    after the last word marks that it leads back to the first."""

    def __init__(self, bot, wreath, k, x, y, width, font_px):
        self.bot, self.wreath, self.k = bot, wreath, k
        self.x, self.y = x, y
        self.f = mono(font_px, True)
        self.cw = self.f.getlength('m')
        self.lh = int(font_px * 1.5)
        per_line = int(width // self.cw)
        self.total = sum(len(w) for w in wreath)
        # cells: (char, kind, word index); kind 'j' joint, 'b' body, 's' space, 'c' closing arrow
        units = []
        for i, w in enumerate(wreath):
            u = [(c, 'j' if p < k or p >= len(w) - k else 'b', i) for p, c in enumerate(w)]
            u.append((' ', 's', i))
            units.append(u)
        units[-1] = units[-1][:-1] + [(' ', 's', 0), ('\u21ba', 'c', 0)]
        self.lines, line = [], []
        for u in units:
            if line and len(line) + len(u) - 1 > per_line:
                self.lines.append(line)
                line = []
            line.extend(u)
        if line:
            self.lines.append(line)
        self.n_cells = sum(len(l) for l in self.lines)
        self.word_done_at = []
        pos = 0
        for w in wreath:
            pos += len(w) + 1
            self.word_done_at.append(pos - 1)

    def height(self):
        return len(self.lines) * self.lh

    def draw(self, d, typed, final=False):
        name, model = LABELS.get(self.bot, (self.bot, ''))
        done = sum(1 for t in self.word_done_at if t <= typed)
        score = sum(len(w) for w, t in zip(self.wreath, self.word_done_at) if t <= typed)
        d.text((self.x, self.y - 46), name, font=font(26, True), fill=TEXT)
        nx = self.x + d.textlength(name, font=font(26, True)) + 12
        d.text((nx, self.y - 38), model, font=font(15), fill=MUTED)
        s = f"{score:,} letters · {done} words"
        f = font(24, True)
        d.text((self.x + W_PX - 80 - d.textlength(s, font=f), self.y - 44), s, font=f,
               fill=GOLD if final else TEXT)
        cell = 0
        for li, line in enumerate(self.lines):
            yy = self.y + li * self.lh
            for ci, (c, kind, wi) in enumerate(line):
                if cell >= typed:
                    return
                xx = self.x + ci * self.cw
                if kind == 'j':
                    d.rectangle((xx, yy - 1, xx + self.cw, yy + self.lh - 7), fill=JOINT_BG)
                    col = JOINT_TXT
                elif kind == 'c':
                    col = CLOSE
                else:
                    col = TEXT
                d.text((xx, yy), c, font=self.f, fill=col)
                cell += 1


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


def render(rnd, k, n, chains, out, a_x):
    title = f"WordWreath · round {rnd}"
    info = (f"Each word's last {k} letters (red) are the next word's first {k}, and the last word "
            f"leads back to the first. No word or joint twice. {n:,} words to choose from.")
    longest = max(c.n_cells for c in chains)
    n_frames = math.ceil(longest / CELLS_PER_FRAME)
    ff = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W_PX}x{H_PX}', '-r', str(FPS), '-i', '-', *encoder(),
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out + '.mp4'],
        stdin=subprocess.PIPE)

    def frame(typed, final=False):
        img = Image.new('RGB', (W_PX, H_PX), BG)
        d = ImageDraw.Draw(img)
        d.text((a_x, 20), title, font=font(28, True), fill=TEXT)
        d.text((a_x, 58), info, font=font(15), fill=MUTED)
        for c in chains:
            c.draw(d, typed, final=final or typed >= c.n_cells)
        return img

    for f in range(n_frames + 1):
        ff.stdin.write(frame(f * CELLS_PER_FRAME).tobytes())
    final = frame(longest, final=True)
    for _ in range(HOLD_END):
        ff.stdin.write(final.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    canvas = Image.new('RGB', (1200, 630), BG)
    canvas.paste(final.resize((1120, 630), Image.LANCZOS), (40, 0))
    canvas.save(out + '_og.png')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--log', default=os.path.join(HERE, 'results.log'))
    ap.add_argument('--round', type=int, required=True)
    ap.add_argument('--a', required=True)
    ap.add_argument('--b', required=True)
    ap.add_argument('--out')
    args = ap.parse_args()
    k, n, words, subs = parse_round(args.log, args.round)
    word_set = set(words)
    wreaths = []
    for bot in (args.a, args.b):
        if bot not in subs:
            sys.exit(f"{bot} has no submission in round {args.round}")
        ok, info = server.validate_submission(subs[bot], word_set, k)
        if not ok:
            sys.exit(f"{bot}'s round {args.round} submission is invalid ({info}); nothing to draw")
        wreaths.append((bot, subs[bot], info[0]))
    chains = []
    y = 150
    for bot, wr, score in wreaths:
        c = Chain(bot, wr, k, 40, y, W_PX - 80, 17)
        chains.append(c)
        y += c.height() + 90
    if y - 90 > H_PX - 10:
        sys.exit(f"wreaths too long to fit one frame ({y} px); pick a smaller round")
    out = args.out or os.path.join(HERE, f"round{args.round}_{args.a}_v_{args.b}")
    render(args.round, k, n, chains, out, 40)
    print(f"wrote {out}.mp4 and {out}_og.png "
          f"({args.a} {wreaths[0][2]}, {args.b} {wreaths[1][2]})")


if __name__ == '__main__':
    main()
