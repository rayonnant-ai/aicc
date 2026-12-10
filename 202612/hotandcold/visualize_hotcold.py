#!/home/rrezel/.venvs/llmcomp/bin/python
"""
HotAndCold visualiser (AICC December 2026, Day 4).

Replays two bots on the same field of one round from results.log, probe by
probe, side by side. Each probe is a dot; its answer is drawn as the diamond of
cells at that Manhattan distance (the nearest hidden gift lies on it). Gifts
are shown faintly from the start (the bots can't see them) and turn gold when
found. Both bots advance one probe at a time, so the one that needs fewer
probes finishes first. Every transcript is replayed against the logged gift
positions before drawing, so a wrong log can't produce a wrong picture.

    ~/.venvs/llmcomp/bin/python visualize_hotcold.py --round 10 --field 3 --a chatgpt --b claude

Writes NAME.mp4 and NAME_og.png (1200x630 still of the end). Uses the venv from
requirements-visualize.txt (imageio-ffmpeg: CPU libx264; never the GPU).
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
W_PX, H_PX = 1280, 720
FPS = 24
FRAMES_PER_PROBE = 4
HOLD_END = FPS * 4
PANEL_W, PANEL_H = 600, 470
PANEL_TOP = 165

BG = (14, 20, 18)
FIELD_BG = (24, 34, 31)
GRID_EDGE = (60, 76, 70)
TEXT = (236, 240, 236)
MUTED = (150, 166, 158)
GOLD = (250, 204, 21)
HIDDEN = (90, 110, 100)
RING_NOW = (120, 200, 255)
RING_OLD = (44, 70, 82)
PROBE_DOT = (236, 240, 236)


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    try:
        return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)
    except OSError:
        return ImageFont.load_default()


# ── Log parsing ──────────────────────────────────────────────────────────────

ROUND_RE = re.compile(r'^========== ROUND (\d+) \(W=(\d+), H=(\d+), K=(\d+), F=(\d+)\)')
GIFTS_RE = re.compile(r'^field (\d+) seed=\d+ gifts=(.*)$')
BOT_RE = re.compile(r'^  (\S+)\s+t=\s*[\d.]+s\s+(OK|INVALID)')
FIELD_RE = re.compile(r'^    field (\d+) \(\d+ probes\): ?(.*)$')


def parse_round(path, rnd):
    W = H = K = None
    gifts, probes = {}, {}
    cur_bot = None
    inside = False
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            m = ROUND_RE.match(line)
            if m:
                inside = int(m.group(1)) == rnd
                if inside:
                    W, H, K = int(m.group(2)), int(m.group(3)), int(m.group(4))
                continue
            if not inside:
                continue
            m = GIFTS_RE.match(line)
            if m:
                gifts[int(m.group(1))] = [tuple(map(int, g.split(','))) for g in m.group(2).split()]
                continue
            m = BOT_RE.match(line)
            if m:
                cur_bot = m.group(1).split('_')[0]
                continue
            m = FIELD_RE.match(line)
            if m and cur_bot:
                seq = []
                for tok in m.group(2).split():
                    if tok.startswith('RAW['):
                        break
                    x, y, d = tok.replace(':', ',').split(',')
                    if d == 'OOB':
                        break
                    seq.append((int(x), int(y), int(d)))
                probes.setdefault(cur_bot, {})[int(m.group(1))] = seq
    if W is None:
        sys.exit(f"round {rnd} not in {path}")
    return W, H, K, gifts, probes


def replay(W, H, gifts, seq):
    """Re-run the probes against the gifts with the server's own rules."""
    st = server.FieldState(W, H, gifts)
    for i, (x, y, d) in enumerate(seq):
        got = st.probe(x, y)
        if got != d:
            sys.exit(f"probe {i} at ({x},{y}): log says {d}, server rules give {got}")
    if st.left:
        sys.exit("transcript doesn't finish the field")


# ── Drawing ──────────────────────────────────────────────────────────────────

class Panel:
    def __init__(self, bot, seq, gifts, W, H, x0):
        self.bot, self.seq, self.gifts, self.W, self.H = bot, seq, gifts, W, H
        self.cell = min(PANEL_W / W, (PANEL_H - 10) / H)
        self.fw, self.fh = self.cell * W, self.cell * H
        self.x0 = x0 + (PANEL_W - self.fw) / 2
        self.y0 = PANEL_TOP + (PANEL_H - 10 - self.fh) / 2

    def cx(self, x):
        return self.x0 + (x + 0.5) * self.cell

    def cy(self, y):
        return self.y0 + (y + 0.5) * self.cell

    def diamond(self, img, x, y, d, colour, width):
        """Outline of cells at distance d from (x, y), clipped to the field."""
        layer = Image.new('RGBA', (W_PX, H_PX), (0, 0, 0, 0))
        dl = ImageDraw.Draw(layer)
        pts = [(self.cx(x), self.cy(y - d)), (self.cx(x + d), self.cy(y)),
               (self.cx(x), self.cy(y + d)), (self.cx(x - d), self.cy(y)),
               (self.cx(x), self.cy(y - d))]
        dl.line(pts, fill=colour + (255,), width=width, joint='curve')
        mask = Image.new('L', (W_PX, H_PX), 0)
        ImageDraw.Draw(mask).rectangle([self.x0, self.y0, self.x0 + self.fw, self.y0 + self.fh],
                                       fill=255)
        img.paste(layer, (0, 0), Image.composite(layer, Image.new('RGBA', layer.size), mask))

    def draw(self, img, n, final=False):
        d = ImageDraw.Draw(img)
        name, model = LABELS.get(self.bot, (self.bot, ''))
        shown = self.seq[:n]
        found = [(x, y) for x, y, dist in shown if dist == 0]
        done = len(shown) == len(self.seq)
        ty = self.y0 - PANEL_TOP
        d.text((self.x0, ty + PANEL_TOP - 62), name, font=font(26, True), fill=TEXT)
        d.text((self.x0 + font(26, True).getlength(name) + 10, ty + PANEL_TOP - 54), model,
               font=font(16), fill=MUTED)
        status = f"{len(shown)} probes · {len(found)}/{len(self.gifts)} gifts found"
        d.text((self.x0, ty + PANEL_TOP - 28), status, font=font(17, True),
               fill=GOLD if done else TEXT)
        d.rectangle([self.x0, self.y0, self.x0 + self.fw, self.y0 + self.fh],
                    fill=FIELD_BG, outline=GRID_EDGE)
        for i, (x, y, dist) in enumerate(shown):
            if dist > 0 and i < len(shown) - 1:
                self.diamond(img, x, y, dist, RING_OLD, 1)
        r = max(2.0, self.cell * 0.6)
        for gx, gy in self.gifts:
            if (gx, gy) not in found:
                d.rectangle([self.cx(gx) - r, self.cy(gy) - r, self.cx(gx) + r, self.cy(gy) + r],
                            outline=HIDDEN)
        if shown and shown[-1][2] > 0 and not final:
            x, y, dist = shown[-1]
            self.diamond(img, x, y, dist, RING_NOW, 2)
        pr = max(1.5, self.cell * 0.35)
        for x, y, dist in shown:
            if dist > 0:
                d.ellipse([self.cx(x) - pr, self.cy(y) - pr, self.cx(x) + pr, self.cy(y) + pr],
                          fill=PROBE_DOT)
        for gx, gy in found:
            d.rectangle([self.cx(gx) - r, self.cy(gy) - r, self.cx(gx) + r, self.cy(gy) + r],
                        fill=GOLD)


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


def render(rnd, fld, W, H, K, panels, out):
    title = f"HotAndCold · round {rnd}, field {fld}"
    info = (f"{W} × {H} cells, {K} hidden gifts in every field. Each probe answers with the distance "
            f"to the nearest hidden gift, so one lies on the blue diamond.")
    legend = ("white dot: a probe    grey outline: a gift the bot hasn't found (it can't see it)    "
              "gold: found    faint lines: earlier diamonds")
    longest = max(len(p.seq) for p in panels)
    ff = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W_PX}x{H_PX}', '-r', str(FPS), '-i', '-', *encoder(),
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out + '.mp4'],
        stdin=subprocess.PIPE)

    def frame(n, final=False):
        img = Image.new('RGB', (W_PX, H_PX), BG)
        d = ImageDraw.Draw(img)
        d.text((40, 20), title, font=font(28, True), fill=TEXT)
        d.text((40, 58), info, font=font(15), fill=MUTED)
        d.text((40, H_PX - 40), legend, font=font(15), fill=MUTED)
        for p in panels:
            p.draw(img, min(n, len(p.seq)), final=final)
        return img

    for n in range(longest + 1):
        img = frame(n)
        for _ in range(FRAMES_PER_PROBE):
            ff.stdin.write(img.tobytes())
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
    ap.add_argument('--field', type=int, required=True)
    ap.add_argument('--a', required=True)
    ap.add_argument('--b', required=True)
    ap.add_argument('--out')
    args = ap.parse_args()
    W, H, K, gifts, probes = parse_round(args.log, args.round)
    g = gifts[args.field]
    panels = []
    for i, bot in enumerate((args.a, args.b)):
        seq = probes.get(bot, {}).get(args.field)
        if seq is None:
            sys.exit(f"{bot} has no transcript for round {args.round} field {args.field}")
        replay(W, H, g, seq)
        panels.append(Panel(bot, seq, g, W, H, 30 + i * (PANEL_W + 20)))
    out = args.out or os.path.join(HERE, f"round{args.round}_field{args.field}_{args.a}_v_{args.b}")
    render(args.round, args.field, W, H, K, panels, out)
    print(f"wrote {out}.mp4 and {out}_og.png ({args.a} {len(panels[0].seq)} probes, "
          f"{args.b} {len(panels[1].seq)} probes)")


if __name__ == '__main__':
    main()
