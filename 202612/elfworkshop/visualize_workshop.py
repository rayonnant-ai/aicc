#!/home/rrezel/.venvs/llmcomp/bin/python
"""
ElfWorkshop visualiser (AICC December 2026, Day 5).

Draws two bots' schedules for one round from results.log as Gantt charts, one
above the other on the same time axis: one row per station, one colour per toy.
A cursor sweeps from time 0 to the later makespan and steps appear as they
start. At the end, each schedule's critical path (a chain of steps with no gap
between them that runs from time 0 to the makespan) is outlined. Every
schedule is re-checked with the server's validator before drawing, so a wrong
log can't produce a wrong picture.

    ~/.venvs/llmcomp/bin/python visualize_workshop.py --round 8 --a qwen --b chatgpt

Writes NAME.mp4 and NAME_og.png (1200x630 still of the end). Uses the venv from
requirements-visualize.txt (imageio-ffmpeg: CPU libx264; never the GPU).
"""
import argparse
import colorsys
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
SWEEP_SECONDS = 9
HOLD_END = FPS * 5
LEFT, RIGHT = 70, 40
CHART_W = W_PX - LEFT - RIGHT
PANEL_TOPS = (150, 420)
PANEL_H = 230

BG = (14, 20, 18)
ROW_BG = (24, 34, 31)
TEXT = (236, 240, 236)
MUTED = (150, 166, 158)
GOLD = (250, 204, 21)
LB_LINE = (120, 200, 255)
CURSOR = (236, 240, 236)


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    try:
        return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)
    except OSError:
        return ImageFont.load_default()


def toy_colour(j, J):
    # Spread hues evenly; alternate lightness so neighbouring toys differ.
    h = (j * 0.61803398875) % 1.0
    l = 0.52 if j % 2 else 0.40
    r, g, b = colorsys.hls_to_rgb(h, l, 0.55)
    return int(r * 255), int(g * 255), int(b * 255)


# ── Log parsing ──────────────────────────────────────────────────────────────

ROUND_RE = re.compile(r'^========== ROUND (\d+) \(J=(\d+), M=(\d+)\)')
LB_RE = re.compile(r'^seed=\d+ lower_bound=(\d+)$')
JOB_RE = re.compile(r'^JOB (\d+) (.*)$')
BOT_RE = re.compile(r'^  (\S+)\s+t=\s*[\d.]+s\s+(OK|INVALID)(?:\s+makespan=(\d+))?')
START_RE = re.compile(r'^    START (\d+) (\d+) (.*)$')


def parse_round(path, rnd):
    jobs, lb, J, M = [], None, None, None
    starts, makespans = {}, {}
    cur = None
    inside = False
    with open(path) as f:
        for line in f:
            line = line.rstrip('\n')
            m = ROUND_RE.match(line)
            if m:
                inside = int(m.group(1)) == rnd
                if inside:
                    J, M = int(m.group(2)), int(m.group(3))
                continue
            if not inside:
                continue
            if line.startswith('  results:'):
                break
            if (m := LB_RE.match(line)):
                lb = int(m.group(1))
            elif (m := JOB_RE.match(line)):
                nums = list(map(int, m.group(2).split()))
                jobs.append([(nums[2 * k], nums[2 * k + 1]) for k in range(M)])
            elif (m := BOT_RE.match(line)):
                cur = m.group(1).replace('_elfworkshop_bot', '')
                starts[cur] = []
                if m.group(3):
                    makespans[cur] = int(m.group(3))
            elif (m := START_RE.match(line)) and cur:
                starts[cur].append(list(map(int, m.group(3).split())))
    if J is None:
        sys.exit(f"round {rnd} not in {path}")
    return J, M, lb, jobs, starts, makespans


def critical_path(jobs, M, st):
    """One chain of steps, each starting exactly when its job predecessor or
    station predecessor ends, from a step at time 0 to the makespan."""
    J = len(jobs)
    end = {(j, k): st[j][k] + jobs[j][k][1] for j in range(J) for k in range(M)}
    by_station = {}
    for j in range(J):
        for k in range(M):
            by_station.setdefault(jobs[j][k][0], []).append((st[j][k], j, k))
    prev_on_station = {}
    for ops in by_station.values():
        ops.sort()
        for a, b in zip(ops, ops[1:]):
            prev_on_station[(b[1], b[2])] = (a[1], a[2])
    ms = max(end.values())
    op = max(end, key=lambda o: (end[o] == ms, -o[0]))
    path = [op]
    while st[op[0]][op[1]] > 0:
        j, k = op
        s = st[j][k]
        if k > 0 and end[(j, k - 1)] == s:
            op = (j, k - 1)
        elif op in prev_on_station and end[prev_on_station[op]] == s:
            op = prev_on_station[op]
        else:
            break   # idle gap before this step: the chain starts here
        path.append(op)
    return set(path)


# ── Drawing ──────────────────────────────────────────────────────────────────

class Panel:
    def __init__(self, bot, jobs, M, st, top, horizon):
        self.bot, self.jobs, self.M, self.st, self.top = bot, jobs, M, st, top
        self.horizon = horizon
        self.makespan = max(st[j][-1] + jobs[j][-1][1] for j in range(len(jobs)))
        self.crit = critical_path(jobs, M, st)
        self.row_h = PANEL_H / M

    def x(self, t):
        return LEFT + CHART_W * t / self.horizon

    def draw(self, img, t_now, lb, rank_note, final=False):
        d = ImageDraw.Draw(img)
        name, model = LABELS.get(self.bot, (self.bot, ''))
        y_title = self.top - 34
        d.text((LEFT, y_title), name, font=font(22, True), fill=TEXT)
        d.text((LEFT + font(22, True).getlength(name) + 10, y_title + 6), model,
               font=font(15), fill=MUTED)
        status = f"makespan {self.makespan}" if t_now >= self.makespan else "building..."
        d.text((W_PX - RIGHT, y_title + 4), status + rank_note, font=font(17, True),
               fill=GOLD if t_now >= self.makespan else MUTED, anchor='ra')
        for m in range(self.M):
            y0 = self.top + m * self.row_h
            d.rectangle([LEFT, y0 + 0.5, LEFT + CHART_W, y0 + self.row_h - 0.5], fill=ROW_BG)
        J = len(self.jobs)
        for j in range(J):
            col = toy_colour(j, J)
            for k, (m, p) in enumerate(self.jobs[j]):
                s = self.st[j][k]
                if s >= t_now:
                    continue
                e = min(s + p, t_now)
                y0 = self.top + m * self.row_h
                box = [self.x(s), y0 + 1, max(self.x(s) + 1, self.x(e) - 0.5), y0 + self.row_h - 1]
                d.rectangle(box, fill=col)
        if final:
            for j, k in self.crit:
                m, p = self.jobs[j][k]
                s = self.st[j][k]
                y0 = self.top + m * self.row_h
                d.rectangle([self.x(s), y0, self.x(s + p), y0 + self.row_h], outline=GOLD, width=2)
        # Lower bound: no schedule can finish before it.
        xl = self.x(lb)
        for y in range(int(self.top), int(self.top + PANEL_H), 8):
            d.line([xl, y, xl, y + 4], fill=LB_LINE, width=2)
        if t_now < self.horizon:
            xc = self.x(t_now)
            d.line([xc, self.top - 4, xc, self.top + PANEL_H + 4], fill=CURSOR, width=1)
        if t_now >= self.makespan:
            xm = self.x(self.makespan)
            d.line([xm, self.top - 4, xm, self.top + PANEL_H + 4], fill=GOLD, width=2)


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


def render(rnd, J, M, lb, panels, out):
    title = f"ElfWorkshop · round {rnd}"
    info = (f"{J} toys × {M} stations. One row per station, one colour per toy. "
            f"Dashed blue: the lower bound ({lb}); no schedule can finish earlier.")
    legend = "gold outline: the critical path, steps with no gap between them from time 0 to the makespan"
    horizon = max(p.makespan for p in panels) * 1.02
    ms = sorted(p.makespan for p in panels)
    notes = []
    for p in panels:
        gap = 100.0 * (p.makespan - lb) / lb
        notes.append(f"  ({gap:.1f}% above bound)")

    ff = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W_PX}x{H_PX}', '-r', str(FPS), '-i', '-', *encoder(),
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out + '.mp4'],
        stdin=subprocess.PIPE)

    def frame(t, final=False):
        img = Image.new('RGB', (W_PX, H_PX), BG)
        d = ImageDraw.Draw(img)
        d.text((40, 20), title, font=font(28, True), fill=TEXT)
        d.text((40, 60), info, font=font(15), fill=MUTED)
        d.text((40, H_PX - 34), legend, font=font(15), fill=MUTED)
        for p, note in zip(panels, notes):
            p.draw(img, t, lb, note if t >= p.makespan else '', final=final)
        return img

    n_frames = FPS * SWEEP_SECONDS
    for i in range(n_frames + 1):
        ff.stdin.write(frame(horizon * i / n_frames).tobytes())
    final = frame(horizon, final=True)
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
    J, M, lb, jobs, starts, makespans = parse_round(args.log, args.round)
    # The log's instance must be the one the server generates for this round.
    J0, M0 = server.ROUND_PLAN[args.round - 1]
    if (J, M) != (J0, M0) or jobs != server.generate_instance(J, M, server.round_seed(args.round)):
        sys.exit("logged instance differs from the server's generator")
    panels = []
    for i, bot in enumerate((args.a, args.b)):
        st = starts.get(bot)
        if not st or len(st) != J:
            sys.exit(f"{bot} has no complete schedule for round {args.round}")
        ms, err = server.check_schedule(jobs, M, st)
        if err or ms != makespans.get(bot):
            sys.exit(f"{bot}: schedule fails the server's check or disagrees with the log: {err}, {ms}")
        panels.append(Panel(bot, jobs, M, st, PANEL_TOPS[i], 1))
    horizon = max(p.makespan for p in panels) * 1.02
    for p in panels:
        p.horizon = horizon
    out = args.out or os.path.join(HERE, f"round{args.round}_{args.a}_v_{args.b}")
    render(args.round, J, M, lb, panels, out)
    print(f"wrote {out}.mp4 and {out}_og.png ({args.a} {panels[0].makespan}, "
          f"{args.b} {panels[1].makespan}, bound {lb})")


if __name__ == '__main__':
    main()
