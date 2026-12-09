#!/usr/bin/env python3
"""
Render an OG image for CollectTheDots.

Shows the 10 round layouts in a 2×5 grid. Each cell contains a scaled
outline of that round's rectangle and its dots, coloured by the cluster
index they were drawn from. Dot positions are regenerated from the
server's per-round seed so the script is self-contained (no dependency
on results.log).

Usage:
    python3 visualize_og.py
    python3 visualize_og.py --out og_image.png
"""
import argparse
import colorsys
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont


# (w, h, n_dots, n_clusters, sigma) — must match server.py's ROUND_PLAN.
ROUND_PLAN = [
    (120,  80,  50,  5,  5.0),
    (100, 150,  60,  6,  6.0),
    (180, 110,  70,  7,  6.5),
    (130, 200,  80,  8,  7.5),
    (240, 140,  85,  9,  8.5),
    (160, 250,  90, 10,  9.5),
    (270, 170,  95, 11, 10.0),
    (190, 280, 100, 12, 10.5),
    (290, 200, 100, 14, 11.0),
    (220, 300, 100, 16, 11.5),
]


# ── Layout ───────────────────────────────────────────────────────────────────

CANVAS_W = 1200
CANVAS_H = 630
HEADER_H = 70
OUTER_PAD = 18
CELL_GAP = 12

BG = (16, 18, 24)
HEADER_BG = (10, 10, 16)
CELL_BG = (24, 26, 34)
RECT_OUTLINE = (90, 95, 110)
TEXT = (235, 235, 240)
MUTED = (160, 160, 175)
DIM = (110, 115, 130)


# ── Fonts ────────────────────────────────────────────────────────────────────

_FONT_CACHE = {}


def load_font(size, bold=False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    path = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    f = None
    if os.path.exists(path):
        try:
            f = ImageFont.truetype(path, size)
        except OSError:
            pass
    if f is None:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


# ── Round generation (mirrors server.py:generate_round) ──────────────────────

def generate_round(w, h, n, k, sigma, seed):
    rng = random.Random(seed)
    margin = 3
    centers = []
    for _ in range(k):
        cx = rng.uniform(margin + sigma, w - margin - sigma)
        cy = rng.uniform(margin + sigma, h - margin - sigma)
        centers.append((cx, cy))

    dots = []
    cluster_idx = []
    while len(dots) < n:
        ci = len(dots) % k
        cx, cy = centers[ci]
        x = int(round(rng.gauss(cx, sigma)))
        y = int(round(rng.gauss(cy, sigma)))
        x = max(1, min(w - 1, x))
        y = max(1, min(h - 1, y))
        dots.append((x, y))
        cluster_idx.append(ci)
    return dots, cluster_idx


def cluster_color(idx, total):
    h = (idx * 1.0 / max(total, 1)) % 1.0
    r, g, b = colorsys.hsv_to_rgb(h, 0.65, 0.95)
    return (int(r * 255), int(g * 255), int(b * 255))


# ── Drawing ──────────────────────────────────────────────────────────────────

def draw_round_cell(draw, cell_box, round_idx, plan, label_font):
    x0, y0, x1, y1 = cell_box
    cell_w = x1 - x0
    cell_h = y1 - y0

    # Cell background.
    draw.rectangle(cell_box, fill=CELL_BG)

    # Header strip.
    header_h = 22
    w, h, n, k, sigma = plan
    label = f"R{round_idx}  {w}×{h}  N={n}  k={k}"
    draw.text((x0 + 8, y0 + 4), label, fill=TEXT, font=label_font)

    # Plot area (below header).
    plot_x0 = x0 + 8
    plot_y0 = y0 + header_h + 4
    plot_x1 = x1 - 8
    plot_y1 = y1 - 8
    plot_w = plot_x1 - plot_x0
    plot_h = plot_y1 - plot_y0

    # Preserve rectangle aspect ratio.
    scale = min(plot_w / w, plot_h / h)
    rect_px_w = w * scale
    rect_px_h = h * scale
    rect_x0 = plot_x0 + (plot_w - rect_px_w) / 2
    rect_y0 = plot_y0 + (plot_h - rect_px_h) / 2
    rect_x1 = rect_x0 + rect_px_w
    rect_y1 = rect_y0 + rect_px_h

    # Rectangle outline.
    draw.rectangle([rect_x0, rect_y0, rect_x1, rect_y1],
                   outline=RECT_OUTLINE, width=1)

    # Generate dots and draw.
    seed = round_idx * 1000003
    dots, cluster_idx = generate_round(w, h, n, k, sigma, seed)
    dot_r = max(1.2, scale * 1.6)
    for (x, y), ci in zip(dots, cluster_idx):
        # Server uses (0,0) at bottom-left; image y grows down, so flip.
        sx = rect_x0 + x * scale
        sy = rect_y1 - y * scale
        col = cluster_color(ci, k)
        draw.ellipse([sx - dot_r, sy - dot_r, sx + dot_r, sy + dot_r],
                     fill=col)


def render(out_path):
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG)
    draw = ImageDraw.Draw(img)

    # Header.
    draw.rectangle([0, 0, CANVAS_W, HEADER_H], fill=HEADER_BG)
    title_font = load_font(26, bold=True)
    sub_font = load_font(14)
    title = "CollectTheDots · 10 round layouts"
    sub = ("Each rectangle holds 50–100 dots drawn from 5–16 Gaussian clusters. "
           "Colour = cluster index. Bot must cover every dot with non-overlapping "
           "circles inside the rectangle; fewest circles wins.")
    draw.text((OUTER_PAD, 12), title, fill=TEXT, font=title_font)
    draw.text((OUTER_PAD, 44), sub, fill=MUTED, font=sub_font)

    # 2 rows × 5 cols grid.
    grid_top = HEADER_H + OUTER_PAD
    grid_bot = CANVAS_H - OUTER_PAD
    grid_left = OUTER_PAD
    grid_right = CANVAS_W - OUTER_PAD
    grid_w = grid_right - grid_left
    grid_h = grid_bot - grid_top

    cols = 5
    rows = 2
    cell_w = (grid_w - (cols - 1) * CELL_GAP) / cols
    cell_h = (grid_h - (rows - 1) * CELL_GAP) / rows

    label_font = load_font(12, bold=True)

    for round_idx, plan in enumerate(ROUND_PLAN, start=1):
        row = (round_idx - 1) // cols
        col = (round_idx - 1) % cols
        x0 = grid_left + col * (cell_w + CELL_GAP)
        y0 = grid_top + row * (cell_h + CELL_GAP)
        x1 = x0 + cell_w
        y1 = y0 + cell_h
        draw_round_cell(draw, (x0, y0, x1, y1), round_idx, plan, label_font)

    img.save(out_path)
    return out_path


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
