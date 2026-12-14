#!/home/rrezel/.venvs/llmcomp/bin/python
"""
SnowflakeDigits visualiser (AICC December 2026, Day 6).

Plays one round from results.log for two bots, target by target. The top
panel shows the current target and both bots' expressions being typed out,
with the round's digit highlighted; the bottom panel builds a bar chart of
each target's cost for both bots, with the penalty marked, and keeps running
totals. Every expression is re-scored with the server's evaluator and the
targets are checked against the server's generator, so a wrong log can't
produce a wrong picture.

    ~/.venvs/llmcomp/bin/python visualize_digits.py --round 3 --a chatgpt --b qwen

Writes NAME.mp4 and NAME_og.png (1200x630 still of the end). Uses the venv from
requirements-visualize.txt (imageio-ffmpeg: CPU libx264; never the GPU).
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
W_PX, H_PX = 1280, 720
FPS = 24
PER_TARGET = 1.6          # seconds per target
TYPE_FRAC = 0.55          # share of that time spent typing the expressions
HOLD_END = FPS * 5

BG = (12, 18, 28)
PANEL = (22, 31, 46)
TEXT = (236, 242, 248)
MUTED = (140, 156, 176)
ICE = (125, 211, 252)
COLOURS = ((250, 204, 21), (244, 114, 182))   # bot A gold, bot B pink
PEN = (239, 68, 68)

CHART_L, CHART_R = 70, 1210
CHART_TOP, CHART_BOT = 430, 650


def font(size, bold=False, mono=False):
    name = ('DejaVuSansMono-Bold.ttf' if bold else 'DejaVuSansMono.ttf') if mono else \
        ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')
    try:
        return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)
    except OSError:
        return ImageFont.load_default()


def parse_round(path, rnd):
    """Return (d, targets, {bot: [(expr, cost, reason)]}) for one round."""
    text = open(path, encoding='utf-8').read()
    m = re.search(rf"========== ROUND {rnd} \(d=(\d)\) ==========\n(.*?)(?=\n========== |\Z)",
                  text, re.S)
    if not m:
        sys.exit(f"round {rnd} not in log")
    d = int(m.group(1))
    body = m.group(2)
    targets = [int(x) for x in re.findall(r"^TARGET \d+ (\d+)$", body, re.M)]
    bots = {}
    cur = None
    for line in body.split('\n'):
        hm = re.match(r"^  ([a-z]+)_\S+ +t=", line)
        if hm:
            cur = hm.group(1)
            bots[cur] = []
            continue
        em = re.match(rf"^    EXPR {rnd} (\d+) (\S+)    \[(cost=(\d+)|PENALTY=(\d+) (\w+).*)\]$", line)
        if em and cur:
            cost = int(em.group(4) or em.group(5))
            bots[cur].append((em.group(2), cost, em.group(6)))
        elif not line.startswith('    '):
            cur = None
    return d, targets, bots


def fmt(n):
    return f"{n:,}"


def wrap(expr, width):
    return [expr[i:i + width] for i in range(0, len(expr), width)] or ['']


def draw_expr(d, x, y, expr, digit, f, width=92, max_lines=3):
    """Draw expr in mono, digits in ICE, operators muted; wraps; returns height."""
    lines = wrap(expr, width)
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [lines[max_lines - 1][:width - 1] + '…']
    cw = f.getbbox('0')[2]
    for li, line in enumerate(lines):
        for ci, ch in enumerate(line):
            col = ICE if ch.isdigit() else MUTED
            d.text((x + ci * cw, y + li * 24), ch, font=f, fill=col)
    return len(lines) * 24


def render(rnd, digit, targets, A, B, names, out):
    n = len(targets)
    pens = [server.penalty(t) for t in targets]
    ymax = max(pens) * 1.08
    f_mono = font(18, mono=True)
    totals_final = [sum(c for _, c, _ in s) for s in (A, B)]
    cheaper = sum(1 for a, b in zip(A, B) if a[1] < b[1])
    dearer = sum(1 for a, b in zip(A, B) if a[1] > b[1])

    ff = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W_PX}x{H_PX}', '-r', str(FPS), '-i', '-', *encoder(),
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out + '.mp4'],
        stdin=subprocess.PIPE)

    col_w = (CHART_R - CHART_L) / n

    def ybar(v):
        return CHART_BOT - (CHART_BOT - CHART_TOP) * v / ymax

    def frame(k, frac, final=False):
        """k = current target index (0..n-1); frac = progress within it."""
        img = Image.new('RGB', (W_PX, H_PX), BG)
        d = ImageDraw.Draw(img)
        d.text((40, 18), f"SnowflakeDigits · round {rnd} · digit {digit}", font=font(28, True), fill=TEXT)
        d.text((40, 58), f"Write each target with no digit but {digit}, using + - * / ^ and brackets. "
                         f"Cost = digits used; lower wins.", font=font(15), fill=MUTED)
        # Running totals.
        done = n if final else k + (1 if frac >= TYPE_FRAC else 0)
        for i, (s, (nm, ver)) in enumerate(zip((A, B), names)):
            tot = sum(c for _, c, _ in s[:done])
            x = 860 + i * 190
            d.text((x, 14), nm, font=font(20, True), fill=COLOURS[i])
            d.text((x, 40), fmt(tot), font=font(30, True), fill=TEXT)
        # Top panel.
        d.rounded_rectangle([40, 92, W_PX - 40, 400], radius=10, fill=PANEL)
        if final:
            d.text((64, 110), "Round total", font=font(20, True), fill=MUTED)
            for i, (nm, ver) in enumerate(names):
                d.text((64, 150 + i * 70), f"{nm}", font=font(30, True), fill=COLOURS[i])
                d.text((300, 150 + i * 70), f"{fmt(totals_final[i])} digits", font=font(30, True), fill=TEXT)
            d.text((64, 300), f"{names[0][0]} was cheaper on {cheaper} of {n} targets, "
                              f"{names[1][0]} on {dearer}, tied on {n - cheaper - dearer}.",
                   font=font(20), fill=TEXT)
            d.text((64, 336), f"Writing every target wrong would cost {fmt(sum(pens))}.",
                   font=font(18), fill=MUTED)
        else:
            t = targets[k]
            d.text((64, 104), f"Target {k + 1} of {n}", font=font(18), fill=MUTED)
            d.text((64, 128), fmt(t), font=font(40, True), fill=TEXT)
            d.text((64 + font(40, True).getlength(fmt(t)) + 20, 146),
                   f"{len(str(t))} digits · a wrong answer costs {pens[k]}", font=font(16), fill=MUTED)
            typed = min(1.0, frac / TYPE_FRAC)
            for i, s in enumerate((A, B)):
                expr, cost, reason = s[k]
                y = 196 + i * 100
                d.text((64, y), names[i][0], font=font(18, True), fill=COLOURS[i])
                shown = expr[:max(1, int(len(expr) * typed))]
                draw_expr(d, 64, y + 26, shown, digit, f_mono)
                if typed >= 1.0:
                    tag = f"{cost} digits" if reason is None else f"wrong ({reason}): {cost}"
                    d.text((W_PX - 64 - font(18, True).getlength(tag), y), tag, font=font(18, True),
                           fill=TEXT if reason is None else PEN)
        # Bottom chart.
        d.text((CHART_L, CHART_TOP - 30), "cost per target (digits)", font=font(15), fill=MUTED)
        d.line([CHART_L, CHART_BOT, CHART_R, CHART_BOT], fill=MUTED, width=1)
        for j in range(n):
            x0 = CHART_L + j * col_w
            # penalty tick
            yp = ybar(pens[j])
            d.line([x0 + 4, yp, x0 + col_w - 4, yp], fill=PEN, width=2)
            if j < done:
                bw = (col_w - 12) / 2
                for i, s in enumerate((A, B)):
                    c = s[j][1]
                    xa = x0 + 6 + i * bw
                    d.rectangle([xa, ybar(c), xa + bw - 2, CHART_BOT], fill=COLOURS[i])
            if j == k and not final:
                d.rectangle([x0 + 1, CHART_TOP - 6, x0 + col_w - 1, CHART_BOT], outline=TEXT, width=1)
            d.text((x0 + col_w / 2 - 6, CHART_BOT + 6), str(j + 1), font=font(12), fill=MUTED)
        d.text((CHART_L, H_PX - 34), "red tick: the penalty for that target (3 × its digit count)",
               font=font(14), fill=MUTED)
        return img

    per = int(FPS * PER_TARGET)
    for k in range(n):
        for i in range(per):
            ff.stdin.write(frame(k, i / per).tobytes())
    final = frame(n - 1, 1.0, final=True)
    for _ in range(HOLD_END):
        ff.stdin.write(final.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    canvas = Image.new('RGB', (1200, 630), BG)
    canvas.paste(final.resize((1120, 630), Image.LANCZOS), (40, 0))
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
    ap = argparse.ArgumentParser()
    ap.add_argument('--log', default=os.path.join(HERE, 'results.log'))
    ap.add_argument('--round', type=int, required=True)
    ap.add_argument('--a', required=True)
    ap.add_argument('--b', required=True)
    ap.add_argument('--out')
    args = ap.parse_args()
    digit, targets, bots = parse_round(args.log, args.round)
    d0, t0 = server.generate_targets(args.round)
    if (digit, targets) != (d0, t0):
        sys.exit("logged targets differ from the server's generator")
    seqs = []
    for bot in (args.a, args.b):
        s = bots.get(bot)
        if not s or len(s) != len(targets):
            sys.exit(f"{bot} has no complete answer for round {args.round}")
        for (expr, cost, reason), t in zip(s, targets):
            c2, r2, _ = server.score_expression(expr, digit, t)
            if (c2, r2) != (cost, reason):
                sys.exit(f"{bot}: {expr[:60]} rescored as {c2} {r2}, log says {cost} {reason}")
        seqs.append(s)
    out = args.out or os.path.join(HERE, f"round{args.round}_{args.a}_v_{args.b}")
    names = [LABELS[args.a], LABELS[args.b]]
    render(args.round, digit, targets, seqs[0], seqs[1], names, out)
    print(f"wrote {out}.mp4 and {out}_og.png ({args.a} {sum(c for _, c, _ in seqs[0])}, "
          f"{args.b} {sum(c for _, c, _ in seqs[1])})")


if __name__ == '__main__':
    main()
