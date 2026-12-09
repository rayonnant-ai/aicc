#!/usr/bin/env python3
"""
Render an OG image for PalinPrimeBits.

Shows the 10 scheduled palindromic primes p(n) (one per round), their binary
expansions, and the longest contiguous 1-run highlighted. The decimal value
and 1-run length sit alongside each row.

Self-contained: the (n, p(n), k) tuples are embedded so the script does not
depend on the gitignored `results.log` or even `answers.txt`.

Usage:
    python3 visualize_og.py
    python3 visualize_og.py --out og_image.png
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont


# ── Round schedule: (n, p(n), longest_1_run) ─────────────────────────────────

ROUNDS = [
    (5_000,     920_787_029,         3),
    (10_000,    13_649_694_631,      5),
    (20_000,    32_965_656_923,      4),
    (30_000,    72_453_735_427,      4),
    (50_000,    1_021_526_251_201,   4),
    (75_000,    1_295_363_635_921,   4),
    (100_000,   1_565_887_885_651,   4),
    (250_000,   7_242_297_922_427,   4),
    (500_000,   112_291_717_192_211, 5),
    (1_000_000, 175_606_737_606_571, 6),
]


# ── Layout ───────────────────────────────────────────────────────────────────

CANVAS_W = 1200
CANVAS_H = 630
OUTER_PAD = 32
HEADER_H = 88

BG = (16, 18, 24)
HEADER_BG = (10, 10, 16)
TEXT = (235, 235, 240)
MUTED = (160, 160, 175)
DIM = (110, 115, 130)
ROW_BG = (24, 26, 34)
ROW_BG_ALT = (28, 30, 38)
BIT_0 = (78, 84, 100)
BIT_1 = (180, 200, 240)
RUN_HI = (255, 196, 80)


# ── Fonts ────────────────────────────────────────────────────────────────────

_FONT_CACHE = {}


def load_font(size, bold=False, mono=False):
    key = (size, bold, mono)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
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


# ── Helpers ──────────────────────────────────────────────────────────────────

def longest_run_span(bits):
    """Return (start, end_exclusive) of the longest contiguous '1' substring.
    On ties, returns the leftmost.
    """
    best_start, best_len = 0, 0
    cur_start, cur_len = 0, 0
    for i, b in enumerate(bits):
        if b == '1':
            if cur_len == 0:
                cur_start = i
            cur_len += 1
            if cur_len > best_len:
                best_len = cur_len
                best_start = cur_start
        else:
            cur_len = 0
    return best_start, best_start + best_len


def fmt_int(n):
    return f"{n:,}"


# ── Drawing ──────────────────────────────────────────────────────────────────

def render(out_path):
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG)
    draw = ImageDraw.Draw(img)

    # Header.
    draw.rectangle([0, 0, CANVAS_W, OUTER_PAD + HEADER_H - 12], fill=HEADER_BG)
    title_font = load_font(28, bold=True)
    sub_font = load_font(15)
    title = "PalinPrimeBits · longest 1-run in binary of p(n)"
    sub = ("p(n) is the n-th palindromic prime (OEIS A002385). "
           "The 10 rounds of the tournament are shown below.")
    draw.text((OUTER_PAD, OUTER_PAD + 4), title, fill=TEXT, font=title_font)
    draw.text((OUTER_PAD, OUTER_PAD + 42), sub, fill=MUTED, font=sub_font)

    # Layout for rows.
    panel_top = OUTER_PAD + HEADER_H
    panel_bot = CANVAS_H - OUTER_PAD
    panel_left = OUTER_PAD
    panel_right = CANVAS_W - OUTER_PAD

    row_count = len(ROUNDS)
    row_gap = 2
    row_h = (panel_bot - panel_top - (row_count - 1) * row_gap) // row_count

    # Max binary length across the field — gives column scale.
    max_bits = max(p.bit_length() for (_, p, _) in ROUNDS)

    # Reserve column widths: round label, n value, decimal p(n), k, bits.
    label_w = 60
    n_col_w = 120
    p_col_w = 220
    k_col_w = 30

    bit_panel_left = panel_left + label_w + n_col_w + p_col_w + k_col_w + 10
    bit_panel_right = panel_right
    bit_panel_w = bit_panel_right - bit_panel_left
    bit_w = bit_panel_w / max_bits

    label_font = load_font(14, bold=True)
    val_font = load_font(13, mono=True)
    k_font = load_font(16, bold=True)
    bit_font = load_font(10, mono=True)

    for i, (n, p, k) in enumerate(ROUNDS):
        y0 = panel_top + i * (row_h + row_gap)
        y1 = y0 + row_h
        bg = ROW_BG if i % 2 == 0 else ROW_BG_ALT
        draw.rectangle([panel_left, y0, panel_right, y1], fill=bg)

        # Round label.
        draw.text((panel_left + 8, y0 + (row_h - 14) // 2),
                  f"R{i + 1}", fill=TEXT, font=label_font)

        # n.
        n_text = f"n = {fmt_int(n)}"
        draw.text((panel_left + label_w, y0 + (row_h - 13) // 2),
                  n_text, fill=MUTED, font=val_font)

        # p(n) decimal.
        p_text = fmt_int(p)
        draw.text((panel_left + label_w + n_col_w,
                   y0 + (row_h - 13) // 2),
                  p_text, fill=TEXT, font=val_font)

        # k value.
        k_text = f"k={k}"
        draw.text((panel_left + label_w + n_col_w + p_col_w,
                   y0 + (row_h - 16) // 2),
                  k_text, fill=RUN_HI, font=k_font)

        # Binary bits, right-aligned to bit_panel_right.
        bits = bin(p)[2:]
        n_bits = len(bits)
        start_x = bit_panel_right - n_bits * bit_w
        run_s, run_e = longest_run_span(bits)

        bit_top = y0 + 4
        bit_bot = y1 - 4
        bit_height = bit_bot - bit_top

        # Draw each bit as a small column. The longest 1-run gets the
        # highlight colour; other 1s the dim blue; 0s the muted grey.
        for j, b in enumerate(bits):
            bx0 = start_x + j * bit_w
            bx1 = bx0 + bit_w - 0.5
            if b == '1':
                col = RUN_HI if (run_s <= j < run_e) else BIT_1
            else:
                col = BIT_0
            draw.rectangle([bx0, bit_top, bx1, bit_bot], fill=col)

    # Footer note.
    foot_font = load_font(11)
    draw.text(
        (OUTER_PAD, CANVAS_H - 22),
        "Yellow = longest contiguous 1-run.  "
        "Blue = other 1 bits.  Grey = 0 bits.",
        fill=DIM, font=foot_font,
    )

    img.save(out_path)
    return out_path


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="og_image.png")
    args = p.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    out_path = args.out if os.path.isabs(args.out) else os.path.join(here, args.out)
    render(out_path)
    print(f"[*] Wrote {out_path} ({os.path.getsize(out_path) / 1024:.1f} KiB)")


if __name__ == "__main__":
    main()
