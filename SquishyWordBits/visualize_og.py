#!/usr/bin/env python3
"""
Render an OG image for SquishyWordBits showing words placed in a bitstream.

Reads Kimi's Round 10 submission from results.log.1, regenerates the same
20,000-bit stream from the round seed (server is deterministic), then draws
a slice of the bitstream as monospace 0/1 text with colored bars under each
placed word and the word's letters labeled above the bar.

Usage:
    python3 visualize_og.py
    python3 visualize_og.py --slice-start 0 --slice-len 300
    python3 visualize_og.py --out og_image.png
"""
import argparse
import colorsys
import os
import random
import re
import sys

from PIL import Image, ImageDraw, ImageFont


# ── Layout ───────────────────────────────────────────────────────────────────

CANVAS_W = 1200
CANVAS_H = 630
OUTER_PAD = 32
HEADER_H = 110

CHAR_W = 12
CHAR_H = 18
ROW_GAP = 28        # vertical gap between bitstream rows (above each row: word labels + bar)
BAR_H = 8
LABEL_GAP = 4

BG = (16, 18, 24)
HEADER_BG = (10, 10, 16)
TEXT = (235, 235, 240)
MUTED = (150, 150, 160)
BIT0 = (90, 92, 110)
BIT1 = (200, 205, 220)


# ── Letter encoding (mirrors server) ─────────────────────────────────────────

LETTER_BITS = {chr(ord('a') + i): format(i, 'b') for i in range(26)}


def encode_word(word):
    return ''.join(LETTER_BITS[c] for c in word.lower())


def build_bitstream(n_bits, seed):
    rng = random.Random(seed)
    return ''.join(rng.choice('01') for _ in range(n_bits))


# ── Font loader ──────────────────────────────────────────────────────────────

_FONT_CACHE = {}


def load_font(size, mono=False, bold=False):
    key = (size, mono, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    f = None
    for p in candidates:
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, size)
                break
            except OSError:
                pass
    if f is None:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


# ── Word-color palette ───────────────────────────────────────────────────────

def word_color(word_idx):
    """Stable color per word (cycles a generous hue palette)."""
    h = ((word_idx * 23) % 360) / 360.0
    s = 0.55 + 0.15 * ((word_idx * 7) % 5) / 5.0
    v = 0.85
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


# ── Parse Kimi's R10 submission from results.log.1 ───────────────────────────

WORD_RE = re.compile(r'WORD (\w+) (\d+)')


def parse_kimi_r10(log_path):
    with open(log_path, encoding='utf-8') as f:
        text = f.read()
    r10_start = text.find('========== ROUND 10 (bits=20000)')
    if r10_start < 0:
        sys.exit("ROUND 10 not found in log")
    nx = text.find('==========', r10_start + 50)
    r10 = text[r10_start:nx if nx > 0 else None]
    m = re.search(
        r'kimi_squishy_word_bits_bot\s+t=\s*[\d.]+s\s+OK\s+score=(\d+)\s+words=(\d+)',
        r10)
    if not m:
        sys.exit("Kimi R10 OK line not found")
    score, expected_count = int(m.group(1)), int(m.group(2))
    after = r10[m.end():]

    placements = []   # list[(word, offset)]
    for line in after.splitlines():
        if line.startswith('      WORD '):
            wm = WORD_RE.search(line)
            if wm:
                placements.append((wm.group(1), int(wm.group(2))))
        elif re.match(r'  [a-z]+_squishy.*t=', line) or line.startswith('  results:'):
            break
    if len(placements) != expected_count:
        sys.exit(f"placement count mismatch: got {len(placements)}, expected {expected_count}")
    return placements, score, expected_count


# ── Drawing ──────────────────────────────────────────────────────────────────

def draw_header(draw, score, word_count, slice_start, slice_len):
    title_font = load_font(32, bold=True)
    sub_font = load_font(18)

    title = "SquishyWordBits · Round 10 · Kimi (K2.6)"
    sub = (f"20,000-bit stream · {word_count} words placed · "
           f"round score {score} · showing bits {slice_start}–{slice_start + slice_len - 1}")

    draw.text((OUTER_PAD, OUTER_PAD + 6), title, fill=TEXT, font=title_font)
    draw.text((OUTER_PAD, OUTER_PAD + 50), sub, fill=MUTED, font=sub_font)


def render_slice(bitstream, placements, slice_start, slice_len, out_path):
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    draw = ImageDraw.Draw(img)

    # Header background.
    draw.rectangle([0, 0, CANVAS_W, OUTER_PAD + HEADER_H - 12], fill=HEADER_BG)

    # Find placements that intersect the slice and clip them.
    slice_end = slice_start + slice_len
    visible = []
    for idx, (word, off) in enumerate(placements):
        enc_len = len(encode_word(word))
        word_end = off + enc_len
        if word_end <= slice_start or off >= slice_end:
            continue
        # Clip to slice.
        clip_start = max(off, slice_start)
        clip_end = min(word_end, slice_end)
        visible.append({
            'word': word,
            'off': off,
            'enc_len': enc_len,
            'clip_start': clip_start,
            'clip_end': clip_end,
            'idx': idx,
            'fully_visible': off >= slice_start and word_end <= slice_end,
        })

    draw_header(draw, score=None, word_count=len(placements),
                slice_start=slice_start, slice_len=slice_len)

    # Lay out bits in rows.
    bits_per_row = (CANVAS_W - 2 * OUTER_PAD) // CHAR_W
    n_rows = (slice_len + bits_per_row - 1) // bits_per_row

    # Reserve vertical space per row: word label area + bar + bits.
    avail_h = CANVAS_H - OUTER_PAD - HEADER_H - OUTER_PAD
    row_h = avail_h // n_rows
    label_h = max(14, row_h - CHAR_H - BAR_H - LABEL_GAP * 2)

    bits_font = load_font(13, mono=True, bold=True)
    word_font = load_font(11, mono=False, bold=True)

    for row_idx in range(n_rows):
        row_start = row_idx * bits_per_row
        row_bit_start = slice_start + row_start
        row_bit_end = min(row_bit_start + bits_per_row, slice_end)
        n_in_row = row_bit_end - row_bit_start

        y_top = OUTER_PAD + HEADER_H + row_idx * row_h
        y_label = y_top
        y_bar = y_label + label_h + LABEL_GAP
        y_bits = y_bar + BAR_H + LABEL_GAP

        # Draw bits.
        for i in range(n_in_row):
            bit = bitstream[row_bit_start + i]
            x = OUTER_PAD + i * CHAR_W
            color = BIT1 if bit == '1' else BIT0
            draw.text((x, y_bits), bit, fill=color, font=bits_font)

        # Draw word bars + labels for placements in this row.
        for v in visible:
            # Determine the part of the word that falls in this row.
            piece_start = max(v['clip_start'], row_bit_start)
            piece_end = min(v['clip_end'], row_bit_end)
            if piece_end <= piece_start:
                continue
            x0 = OUTER_PAD + (piece_start - row_bit_start) * CHAR_W
            x1 = OUTER_PAD + (piece_end - row_bit_start) * CHAR_W
            color = word_color(v['idx'])
            # Bar.
            draw.rectangle([x0, y_bar, x1 - 1, y_bar + BAR_H - 1], fill=color)
            # Label: only on the row containing the word's start.
            if v['off'] >= row_bit_start and v['off'] < row_bit_end:
                label = v['word']
                # Truncate if too long for the bar.
                tw = draw.textlength(label, font=word_font)
                if tw > x1 - x0 - 4:
                    # Keep label even if it overflows the bar; reader can see.
                    pass
                draw.text((x0 + 2, y_label + label_h - 13),
                          label, fill=color, font=word_font)

    img.save(out_path)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--log', default='results.log.1')
    p.add_argument('--out', default='og_image.png')
    p.add_argument('--slice-start', type=int, default=0)
    p.add_argument('--slice-len', type=int, default=380)
    args = p.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    log_path = args.log if os.path.isabs(args.log) else os.path.join(here, args.log)
    out_path = args.out if os.path.isabs(args.out) else os.path.join(here, args.out)

    placements, score, _ = parse_kimi_r10(log_path)

    # Regenerate the R10 bitstream from seed (round_idx=10, seed = 10*1000003).
    seed = 10 * 1000003
    bitstream = build_bitstream(20000, seed)

    # Sanity-check the first placement.
    word, off = placements[0]
    enc = encode_word(word)
    if bitstream[off:off + len(enc)] != enc:
        sys.exit(
            f"bitstream regen mismatch: {word!r} at offset {off}: "
            f"expected {enc!r}, got {bitstream[off:off+len(enc)]!r}")

    print(f"[*] Placements: {len(placements)}, score: {score}")
    print(f"[*] Slice: bits {args.slice_start}–{args.slice_start + args.slice_len - 1}")

    visible = sum(1 for w, off in placements
                  if off + len(encode_word(w)) > args.slice_start
                  and off < args.slice_start + args.slice_len)
    print(f"[*] Words intersecting slice: {visible}")

    # Render and save with the visible-count info.
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, CANVAS_W, OUTER_PAD + HEADER_H - 12], fill=HEADER_BG)

    title_font = load_font(32, bold=True)
    sub_font = load_font(18)
    title = "SquishyWordBits · Round 10 · Kimi (K2.6)"
    sub = (f"20,000-bit stream · {len(placements)} words placed · "
           f"round score {score} · showing bits "
           f"{args.slice_start}–{args.slice_start + args.slice_len - 1}")
    draw.text((OUTER_PAD, OUTER_PAD + 6), title, fill=TEXT, font=title_font)
    draw.text((OUTER_PAD, OUTER_PAD + 50), sub, fill=MUTED, font=sub_font)

    # Lay out bits in rows.
    bits_per_row = (CANVAS_W - 2 * OUTER_PAD) // CHAR_W
    n_rows = (args.slice_len + bits_per_row - 1) // bits_per_row

    avail_h = CANVAS_H - OUTER_PAD - HEADER_H - OUTER_PAD
    row_h = avail_h // n_rows
    label_h = max(14, row_h - CHAR_H - BAR_H - LABEL_GAP * 2)

    bits_font = load_font(13, mono=True, bold=True)
    word_font = load_font(11, mono=False, bold=True)

    slice_end = args.slice_start + args.slice_len
    visible_words = []
    for idx, (word, off) in enumerate(placements):
        enc_len = len(encode_word(word))
        word_end = off + enc_len
        if word_end <= args.slice_start or off >= slice_end:
            continue
        visible_words.append({'word': word, 'off': off, 'enc_len': enc_len,
                              'idx': idx})

    for row_idx in range(n_rows):
        row_start_in_slice = row_idx * bits_per_row
        row_bit_start = args.slice_start + row_start_in_slice
        row_bit_end = min(row_bit_start + bits_per_row, slice_end)
        n_in_row = row_bit_end - row_bit_start

        y_top = OUTER_PAD + HEADER_H + row_idx * row_h
        y_label = y_top
        y_bar = y_label + label_h + LABEL_GAP
        y_bits = y_bar + BAR_H + LABEL_GAP

        for i in range(n_in_row):
            bit = bitstream[row_bit_start + i]
            x = OUTER_PAD + i * CHAR_W
            color = BIT1 if bit == '1' else BIT0
            draw.text((x, y_bits), bit, fill=color, font=bits_font)

        for v in visible_words:
            piece_start = max(v['off'], row_bit_start)
            piece_end = min(v['off'] + v['enc_len'], row_bit_end)
            if piece_end <= piece_start:
                continue
            x0 = OUTER_PAD + (piece_start - row_bit_start) * CHAR_W
            x1 = OUTER_PAD + (piece_end - row_bit_start) * CHAR_W
            color = word_color(v['idx'])
            draw.rectangle([x0, y_bar, x1 - 1, y_bar + BAR_H - 1], fill=color)
            # Label: only on the row containing word start.
            if v['off'] >= row_bit_start and v['off'] < row_bit_end:
                draw.text((x0 + 2, y_label + label_h - 13),
                          v['word'], fill=color, font=word_font)

    img.save(out_path)
    size = os.path.getsize(out_path)
    print(f"[*] Wrote {out_path} ({size / 1024:.1f} KiB)")


if __name__ == '__main__':
    main()
