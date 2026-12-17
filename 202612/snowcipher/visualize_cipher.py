#!/home/rrezel/.venvs/llmcomp/bin/python
"""
SnowCipher visualiser (AICC December 2026, Day 9).

Replays one round from results.log on its real clock. Every bot that answered
has a panel showing the ciphertext until the moment its KEY line reached the
server (its elapsed time in the log); then the panel shows the text its key
decodes, with each wrongly decoded letter in red. Bots are ordered by their
rank in the round. Nothing is simulated: the bots only ever sent one key, so
the video shows that key arriving when it arrived.

The round in the log is checked before drawing: the logged true key must be
the one the logged seed generates, the logged ciphertext must be the plaintext
enciphered with it, the plaintext must be the round's passage, and each bot's
logged score must be what its logged key scores.

    ~/.venvs/llmcomp/bin/python visualize_cipher.py --round 5

The first second of the round is shown at quarter speed (several bots answer
inside it); the clock on screen always shows real time. Writes NAME.mp4 and
NAME_og.png (1200x630 still of the end). CPU libx264 only, never the GPU.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import textwrap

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

W_PX, H_PX = 1280, 720
FPS = 24
INTRO = FPS * 2            # ciphertext alone before the clock starts
SLOW_UNTIL = 1.0           # real seconds shown slowed down
SLOW_FACTOR = 4
HOLD_END = FPS * 6
WRAP = 52

BG = (14, 18, 26)
TEXT = (236, 240, 246)
MUTED = (150, 160, 176)
DIM = (88, 98, 116)
RED = (248, 92, 92)
GOLD = (250, 204, 21)
PANEL = (24, 30, 42)


def font(size, bold=False, mono=False):
    name = ('DejaVuSansMono-Bold.ttf' if bold else 'DejaVuSansMono.ttf') if mono else \
           ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')
    return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)


def parse_round(log_path, rnd):
    text = open(log_path, encoding='utf-8').read()
    m = re.search(rf"========== ROUND {rnd} \((\w+), (\d+) letters\) ==========\n(.*?)  results:\n",
                  text, re.S)
    if not m:
        sys.exit(f"round {rnd} not in {log_path}")
    mode, nletters, body = m.group(1), int(m.group(2)), m.group(3)
    seed = int(re.search(r"^seed=(\d+)$", body, re.M).group(1))
    plain = re.search(r"^plain  (.*)$", body, re.M).group(1)
    tkey = re.search(r"^truekey (\w+)$", body, re.M).group(1)
    cipher = re.search(r"^CIPHER (.*)$", body, re.M).group(1)
    bots = []
    for bm in re.finditer(r"^  (\w+?)_snowcipher_bot +t= *([\d.]+)s +OK +correct=(\d+)/\d+ .*?key=([a-z]{26})",
                          body, re.M):
        bots.append((bm.group(1), float(bm.group(2)), int(bm.group(3)), bm.group(4)))
    return mode, nletters, seed, plain, tkey, cipher, bots


def check(rnd, mode, seed, plain, tkey, cipher, bots):
    if server.true_key(server.make_key(seed)) != tkey:
        sys.exit("logged true key is not the one the logged seed generates")
    if server.encipher(plain, server.make_key(seed)) != cipher:
        sys.exit("logged ciphertext is not the plaintext under the true key")
    pmode, pplain = server.load_passages()[rnd - 1]
    if (pmode, pplain) != (mode, plain):
        sys.exit("logged plaintext is not the round's passage")
    for slug, _, correct, key in bots:
        if server.score_key(cipher, plain, key) != correct:
            sys.exit(f"{slug}: logged score disagrees with its logged key")


def real_time(frame_idx):
    """Real round time (s) shown at frame frame_idx after the intro."""
    slow_frames = SLOW_UNTIL * SLOW_FACTOR * FPS
    if frame_idx <= slow_frames:
        return frame_idx / (SLOW_FACTOR * FPS)
    return SLOW_UNTIL + (frame_idx - slow_frames) / FPS


def wrapped_positions(s):
    """Lines of s wrapped at WRAP on spaces, as lists of character indices."""
    lines, cur = [], []
    words = []
    i = 0
    for w in s.split(' '):
        words.append(list(range(i, i + len(w))))
        i += len(w) + 1
    for w in words:
        need = len(cur) + (1 if cur else 0) + len(w)
        if cur and need > WRAP:
            lines.append(cur)
            cur = []
        if cur:
            cur.append(None)        # a space
        cur.extend(w)
    if cur:
        lines.append(cur)
    return lines


def render(rnd, mode, nletters, plain, cipher, bots, note, out, still_only=False):
    ranked = sorted(bots, key=lambda b: (-b[2], b[1]))
    lines = wrapped_positions(cipher) if mode == 'SPACED' else \
        [list(range(i, min(i + WRAP, len(cipher)))) for i in range(0, len(cipher), WRAP)]
    mono = font(16, mono=True)
    cw = mono.getlength('M')
    lh = 19
    cols = (25, 655)
    block_h = 30 + lh * len(lines) + 12
    top = 118
    per_col = (len(ranked) + 1) // 2
    title = f"SnowCipher · round {rnd} · {mode.lower()}, {nletters} letters"
    info = ("Each panel shows the ciphertext until that bot's key reached the server, "
            "then the text its key decodes. Red: wrong letters.")
    legend = (f"Real clock. The first second is shown at 1/{SLOW_FACTOR} speed. "
              "Panels in finishing order: score, then time.")

    def frame(t, show_note=False):
        img = Image.new('RGB', (W_PX, H_PX), BG)
        d = ImageDraw.Draw(img)
        d.text((25, 14), title, font=font(26, True), fill=TEXT)
        d.text((25, 50), info, font=font(15), fill=MUTED)
        clock = 'ciphertext sent' if t is None else f"t = {t:5.2f} s of 15"
        w = d.textlength(clock, font=font(22, True))
        d.text((W_PX - 25 - w, 16), clock, font=font(22, True), fill=GOLD if t is not None else MUTED)
        bar_w = W_PX - 50
        d.rectangle([25, 80, 25 + bar_w, 86], fill=PANEL)
        if t is not None:
            d.rectangle([25, 80, 25 + int(bar_w * min(t, 15) / 15), 86], fill=GOLD)
            for slug, el, _, _ in ranked:
                if el <= t:
                    x = 25 + int(bar_w * el / 15)
                    d.line([x, 76, x, 90], fill=TEXT, width=1)
        for i, (slug, el, correct, key) in enumerate(ranked):
            x0 = cols[i // per_col]
            y0 = top + (i % per_col) * (block_h + 8)
            d.rectangle([x0, y0, x0 + 600, y0 + block_h], fill=PANEL)
            name, model = LABELS[slug]
            answered = t is not None and el <= t
            d.text((x0 + 10, y0 + 6), f"#{i + 1} {name}", font=font(17, True),
                   fill=TEXT if answered else MUTED)
            d.text((x0 + 10 + d.textlength(f"#{i + 1} {name} ", font=font(17, True)), y0 + 9),
                   model, font=font(13), fill=MUTED)
            if answered:
                s = f"{correct}/{nletters} at {el:.2f} s"
                col = GOLD if correct == nletters else (TEXT if correct >= 0.9 * nletters else RED)
                w = d.textlength(s, font=font(16, True))
                d.text((x0 + 590 - w, y0 + 7), s, font=font(16, True), fill=col)
            for li, idxs in enumerate(lines):
                y = y0 + 30 + li * lh
                for ci, k in enumerate(idxs):
                    if k is None:
                        continue
                    c = cipher[k]
                    x = x0 + 10 + ci * cw
                    if not answered:
                        d.text((x, y), c, font=mono, fill=DIM)
                    else:
                        g = key[ord(c) - 65]
                        ok = g == plain[k]
                        d.text((x, y), g, font=mono, fill=TEXT if ok else RED)
                        if not ok:
                            d.line([x, y + lh - 2, x + cw - 1, y + lh - 2], fill=RED, width=2)
        if show_note and note:
            d.text((25, H_PX - 52), note, font=font(17, True), fill=GOLD)
        d.text((25, H_PX - 26), legend, font=font(14), fill=MUTED)
        return img

    final = frame(15.0, show_note=True)
    canvas = Image.new('RGB', (1200, 630), BG)
    canvas.paste(final.resize((1120, 630), Image.LANCZOS), (40, 0))
    canvas.save(out + '_og.png')
    if still_only:
        return
    ff = subprocess.Popen(
        [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W_PX}x{H_PX}', '-r', str(FPS), '-i', '-',
         '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out + '.mp4'],
        stdin=subprocess.PIPE)
    intro = frame(None)
    for _ in range(INTRO):
        ff.stdin.write(intro.tobytes())
    i = 0
    while True:
        t = real_time(i)
        if t > 15.0:
            break
        ff.stdin.write(frame(t).tobytes())
        i += 1
    for _ in range(HOLD_END):
        ff.stdin.write(final.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--round', type=int, required=True)
    ap.add_argument('--log', default=os.path.join(HERE, 'results.log'))
    ap.add_argument('--note', default='', help='caption shown on the end frame')
    ap.add_argument('--out')
    ap.add_argument('--still', action='store_true', help='write only the _og.png')
    args = ap.parse_args()
    mode, nletters, seed, plain, tkey, cipher, bots = parse_round(args.log, args.round)
    if not bots:
        sys.exit("no valid answers in this round")
    check(args.round, mode, seed, plain, tkey, cipher, bots)
    out = args.out or os.path.join(HERE, f"round{args.round}_all_bots")
    render(args.round, mode, nletters, plain, cipher, bots, args.note, out, still_only=args.still)
    print(f"wrote {out}" + ("_og.png" if args.still else ".mp4 and _og.png"))


if __name__ == '__main__':
    main()
