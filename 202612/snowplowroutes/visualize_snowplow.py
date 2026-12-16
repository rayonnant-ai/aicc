#!/home/rrezel/.venvs/llmcomp/bin/python
"""
SnowplowRoutes visualiser (AICC December 2026, Day 8).

Draws two bots' routes for one round from results.log, side by side on the
same map and the same clock. Time runs in cost units: a plow takes 1 unit per
unit of length to drive a street and 2 to plow it, so a route finishes at its
cost and the last plow home marks the makespan. Required streets start white
and take a plow's colour once plowed; other streets are thin grey. Under each
map, one bar per plow fills up to its route's cost. Every route is re-checked
with the server's validator before drawing, and the map in the log must be the
one the server generates for that round, so a wrong log can't produce a wrong
picture.

    ~/.venvs/llmcomp/bin/python visualize_snowplow.py --round 4 --a claude --b gemini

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
SWEEP_SECONDS = 14
HOLD_END = FPS * 5
PANEL_W = 600
PANEL_LEFTS = (25, 655)
MAP_TOP = 130
BAR_GAP = 26

BG = (14, 18, 26)
TEXT = (236, 240, 246)
MUTED = (150, 160, 176)
GREY = (64, 72, 88)
REQ = (226, 232, 240)
GOLD = (250, 204, 21)
DEPOT = (250, 204, 21)


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    try:
        return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)
    except OSError:
        return ImageFont.load_default()


def plow_colour(k, P):
    h = (0.02 + k / P) % 1.0
    r, g, b = colorsys.hls_to_rgb(h, 0.58, 0.85)
    return int(r * 255), int(g * 255), int(b * 255)


# ── Log parsing ──────────────────────────────────────────────────────────────

def parse_round(path, rnd):
    """Returns (W, H, P, depot, streets, {slug: (makespan, routes)})."""
    text = open(path, encoding='utf-8').read()
    m = re.search(rf"^========== ROUND {rnd} \(.*?\n(.*?)(?=^========== |\Z)", text, re.S | re.M)
    if not m:
        sys.exit(f"round {rnd} not in {path}")
    body = m.group(1).split('\n')
    head = next(l for l in body if l.startswith('ROUND '))
    _, _, W, H, P, dx, dy, S = head.split()
    W, H, P = int(W), int(H), int(P)
    streets = [tuple(int(v) for v in l.split()[1:]) for l in body if l.startswith('STREET ')]
    assert len(streets) == int(S)
    bots = {}
    cur = None
    for l in body:
        bm = re.match(r'^  (\w+?)_snowplowroutes_bot +t=\s*[0-9.]+s  (OK  makespan=(\d+)|INVALID)', l)
        if bm:
            cur = bm.group(1)
            bots[cur] = [int(bm.group(3)) if bm.group(3) else None, []]
            continue
        rm = re.match(r'^    ROUTE \d+ (\d+) (\S+)$', l)
        if rm and cur:
            bots[cur][1].append('' if rm.group(2) == '.' else rm.group(2))
    return W, H, P, (int(dx), int(dy)), streets, bots


# ── Drawing ──────────────────────────────────────────────────────────────────

class Panel:
    def __init__(self, slug, left, W, H, P, depot, streets, routes, makespan):
        self.slug, self.left = slug, left
        self.W, self.H, self.P = W, H, P
        self.depot, self.streets = depot, streets
        self.makespan = makespan
        self.cell = min((PANEL_W - 30) / (W - 1), 360 / (H - 1))
        self.ox = left + (PANEL_W - self.cell * (W - 1)) / 2
        self.oy = MAP_TOP + 10
        index = server.build_index(streets)
        # Timeline per plow: (t_start, t_end, from, to, street, plowing)
        self.legs = []
        self.costs = []
        for route in routes:
            t, (x, y) = 0, depot
            legs = []
            for ch in route:
                dxy = server.MOVES[ch.upper()]
                nxt = (x + dxy[0], y + dxy[1])
                s = index[((x, y), nxt)]
                dur = streets[s][4] * (2 if ch.isupper() else 1)
                legs.append((t, t + dur, (x, y), nxt, s, ch.isupper()))
                t += dur
                x, y = nxt
            self.legs.append(legs)
            self.costs.append(t)
        self.bar_top = self.oy + self.cell * (H - 1) + 34

    def px(self, x, y):
        return self.ox + x * self.cell, self.oy + (self.H - 1 - y) * self.cell

    def draw(self, d, t, horizon):
        name, model = LABELS[self.slug]
        d.text((self.left + 10, MAP_TOP - 44), f"{name} ({model})", font=font(22, True), fill=TEXT)
        done = t >= self.makespan
        ms_txt = f"makespan {self.makespan}" if done else f"t = {int(min(t, self.makespan))}"
        w = d.textlength(ms_txt, font=font(20, True))
        d.text((self.left + PANEL_W - 10 - w, MAP_TOP - 42), ms_txt, font=font(20, True),
               fill=GOLD if done else MUTED)
        plowed = {}
        for k, legs in enumerate(self.legs):
            for a, b, _, _, s, pl in legs:
                if pl and b <= t and s not in plowed:
                    plowed[s] = k
        lw = max(2, int(self.cell / 9))
        for i, (x1, y1, x2, y2, ln, req) in enumerate(self.streets):
            p1, p2 = self.px(x1, y1), self.px(x2, y2)
            if i in plowed:
                d.line([p1, p2], fill=plow_colour(plowed[i], self.P), width=lw + 2)
            elif req:
                d.line([p1, p2], fill=REQ, width=lw)
            else:
                d.line([p1, p2], fill=GREY, width=max(1, lw // 2))
        # partly plowed streets: colour the part already covered
        for k, legs in enumerate(self.legs):
            for a, b, u, v, s, pl in legs:
                if pl and a < t < b and s not in plowed:
                    f = (t - a) / (b - a)
                    p1, p2 = self.px(*u), self.px(*v)
                    mid = (p1[0] + (p2[0] - p1[0]) * f, p1[1] + (p2[1] - p1[1]) * f)
                    d.line([p1, mid], fill=plow_colour(k, self.P), width=lw + 2)
        dx, dy = self.px(*self.depot)
        r = self.cell * 0.28
        d.rectangle([dx - r, dy - r, dx + r, dy + r], outline=DEPOT, width=3)
        for k, legs in enumerate(self.legs):
            pos = self.depot
            for a, b, u, v, s, pl in legs:
                if t < a:
                    break
                if t < b:
                    f = (t - a) / (b - a)
                    pos = (u[0] + (v[0] - u[0]) * f, u[1] + (v[1] - u[1]) * f)
                    break
                pos = v
            if t >= self.costs[k] or not legs:
                continue   # home: drawn by the depot square
            x, y = self.px(*pos)
            rr = max(4, self.cell * 0.17)
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=plow_colour(k, self.P), outline=BG, width=2)
        # one bar per plow, filling up to its route cost
        bw = PANEL_W - 70
        bh = max(6, min(14, int((H_PX - 40 - self.bar_top) / self.P) - 4))
        for k, c in enumerate(self.costs):
            y = self.bar_top + k * (bh + 4)
            d.text((self.left + 10, y - 3), f"{k}", font=font(12), fill=MUTED)
            x0 = self.left + 30
            d.rectangle([x0, y, x0 + bw, y + bh], fill=(26, 32, 44))
            fill = min(t, c) / horizon * bw
            if fill > 0:
                d.rectangle([x0, y, x0 + fill, y + bh], fill=plow_colour(k, self.P))
            if c == self.makespan and t >= c:
                # the longest route sets the makespan: outline it
                d.rectangle([x0 - 3, y - 3, x0 + fill + 3, y + bh + 3], outline=TEXT, width=2)
        xm = self.left + 30 + self.makespan / horizon * bw
        if done:
            d.line([xm, self.bar_top - 4, xm, self.bar_top + self.P * (bh + 4)], fill=GOLD, width=2)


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


def render(rnd, W, H, P, panels, out, still_only=False):
    title = f"SnowplowRoutes · round {rnd}"
    info = (f"{W} × {H} intersections, {P} plows, same map for both. White: required streets, "
            f"coloured once plowed. Square: the depot.")
    legend = ("Clock in cost units: driving a street takes its length, plowing it twice that. "
              "Bars: each plow's route cost; outlined, the longest.")
    horizon = max(p.makespan for p in panels) * 1.02

    def frame(t):
        img = Image.new('RGB', (W_PX, H_PX), BG)
        d = ImageDraw.Draw(img)
        d.text((25, 16), title, font=font(28, True), fill=TEXT)
        d.text((25, 54), info, font=font(15), fill=MUTED)
        d.text((25, H_PX - 28), legend, font=font(15), fill=MUTED)
        for p in panels:
            p.draw(d, t, horizon)
        return img

    final = frame(horizon)
    canvas = Image.new('RGB', (1200, 630), BG)
    canvas.paste(final.resize((1120, 630), Image.LANCZOS), (40, 0))
    canvas.save(out + '_og.png')
    if still_only:
        return
    ff = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W_PX}x{H_PX}', '-r', str(FPS), '-i', '-', *encoder(),
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out + '.mp4'],
        stdin=subprocess.PIPE)
    n_frames = FPS * SWEEP_SECONDS
    for i in range(n_frames + 1):
        ff.stdin.write(frame(horizon * i / n_frames).tobytes())
    for _ in range(HOLD_END):
        ff.stdin.write(final.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--round', type=int, required=True)
    ap.add_argument('--a', required=True)
    ap.add_argument('--b', required=True)
    ap.add_argument('--log', default=os.path.join(HERE, 'results.log'))
    ap.add_argument('--out')
    ap.add_argument('--still', action='store_true', help='write only the _og.png')
    args = ap.parse_args()
    W, H, P, depot, streets, bots = parse_round(args.log, args.round)
    # The log's map must be the one the server generates for this round.
    Wp, Hp, Pp, Q = server.ROUND_PLAN[args.round - 1]
    gd, gs = server.generate_map(Wp, Hp, Pp, Q, server.round_seed(args.round))
    if (W, H, P, depot, streets) != (Wp, Hp, Pp, gd, gs):
        sys.exit("map in the log differs from the server's map for this round")
    index = server.build_index(streets)
    panels = []
    for slug, left in zip((args.a, args.b), PANEL_LEFTS):
        if slug not in bots or bots[slug][0] is None:
            sys.exit(f"{slug}: no valid answer in round {args.round}")
        ms, routes = bots[slug]
        mk, costs, err = server.check_routes(depot, streets, index, routes)
        if err or mk != ms or len(routes) != P:
            sys.exit(f"{slug}: routes fail the server's check or disagree with the log: {err}, {mk} vs {ms}")
        panels.append(Panel(slug, left, W, H, P, depot, streets, routes, ms))
    out = args.out or os.path.join(HERE, f"round{args.round}_{args.a}_v_{args.b}")
    render(args.round, W, H, P, panels, out, still_only=args.still)
    print(f"wrote {out}" + ("_og.png" if args.still else ".mp4 and _og.png"))


if __name__ == '__main__':
    main()
