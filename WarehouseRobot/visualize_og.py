#!/usr/bin/env python3
"""
Render an OG image for WarehouseRobot showing Gemini's Round 5 trip plan.

Static layout: 110 m × 110 m warehouse, 90 items at integer bin coordinates,
18 colored trips drawn as polylines from the depot at (0, 0). The trip
placements and item positions are embedded as Python literals below so the
script is self-contained without depending on the (gitignored) results.log.

Usage:
    python3 visualize_og.py
    python3 visualize_og.py --out og_image.png
"""
import argparse
import colorsys
import os
import sys

from PIL import Image, ImageDraw, ImageFont


# ── Round 5 data (Gemini, 691.57 min, 18 trips) ──────────────────────────────

WAREHOUSE_W = 110
WAREHOUSE_H = 110
ROUND_TIME_MIN = 691.5726
TRIP_COUNT = 18

# Each item is (x, y, weight_kg). Index into this list is the item id.
ITEMS = [
    (69, 35, 21), (108, 59, 9), (16, 96, 22), (63, 7, 24), (16, 109, 6),
    (30, 64, 14), (101, 85, 21), (65, 58, 24), (58, 26, 21), (15, 28, 2),
    (34, 49, 13), (4, 52, 3), (17, 97, 14), (8, 92, 12), (80, 28, 5),
    (28, 47, 14), (102, 72, 23), (32, 54, 11), (15, 46, 5), (17, 98, 14),
    (14, 21, 19), (73, 44, 21), (20, 61, 3), (59, 61, 21), (91, 49, 19),
    (42, 58, 6), (33, 103, 20), (9, 29, 13), (27, 88, 21), (13, 28, 6),
    (40, 60, 20), (66, 35, 1), (56, 89, 7), (71, 80, 20), (40, 22, 3),
    (64, 52, 5), (84, 90, 12), (65, 35, 22), (47, 4, 19), (80, 47, 21),
    (68, 79, 22), (94, 10, 7), (56, 70, 21), (75, 100, 10), (36, 8, 11),
    (17, 17, 1), (34, 51, 7), (80, 7, 15), (95, 53, 6), (35, 44, 20),
    (45, 0, 8), (49, 17, 5), (74, 11, 23), (32, 1, 4), (11, 30, 17),
    (95, 39, 18), (74, 91, 15), (71, 18, 6), (110, 76, 6), (33, 46, 15),
    (61, 64, 15), (92, 24, 6), (26, 80, 9), (36, 68, 20), (22, 37, 24),
    (39, 6, 20), (60, 42, 11), (92, 3, 18), (17, 28, 12), (85, 28, 5),
    (18, 46, 16), (26, 3, 12), (9, 4, 18), (82, 0, 12), (87, 31, 23),
    (39, 17, 22), (12, 90, 25), (4, 30, 21), (76, 3, 8), (76, 82, 20),
    (108, 76, 11), (28, 79, 14), (29, 76, 13), (99, 52, 12), (57, 105, 2),
    (4, 49, 15), (34, 10, 18), (24, 6, 6), (81, 15, 7), (67, 3, 14),
]

# Each trip is a list of item indices in visit order.
TRIPS = [
    [45, 25, 42, 63, 22, 11, 85],
    [31, 39, 74, 3],
    [67, 47, 52, 86, 53],
    [62, 81, 28, 76],
    [1, 58, 80, 6, 83],
    [20, 68, 54, 77],
    [7, 23, 64],
    [34, 66, 8, 75, 44],
    [17, 30, 46, 49],
    [84, 43, 36, 79, 60, 72],
    [57, 14, 69, 55, 61, 41, 78, 89],
    [26, 82, 5, 9, 29, 27],
    [50, 38, 65, 71],
    [51, 21, 0, 37],
    [32, 56, 33, 40, 35],
    [4, 19, 12, 2, 13],
    [16, 48, 24, 88, 73],
    [87, 59, 10, 15, 70, 18],
]


# ── Layout ───────────────────────────────────────────────────────────────────

CANVAS_W = 1200
CANVAS_H = 630
OUTER_PAD = 32
HEADER_H = 100

BG = (16, 18, 24)
HEADER_BG = (10, 10, 16)
GRID_BG = (24, 26, 34)
GRID_LINE = (40, 42, 52)
DEPOT = (250, 220, 90)
TEXT = (235, 235, 240)
MUTED = (150, 150, 160)
DIM = (110, 115, 130)


# ── Font loader ──────────────────────────────────────────────────────────────

_FONT_CACHE = {}


def load_font(size, bold=False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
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


# ── Per-trip color palette ───────────────────────────────────────────────────

def trip_color(trip_idx, total_trips):
    """Distinct hue per trip; saturated and bright."""
    h = (trip_idx * 23 / max(total_trips, 1)) % 1.0
    s = 0.62
    v = 0.92
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


# ── Drawing ──────────────────────────────────────────────────────────────────

def render(out_path):
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG)
    draw = ImageDraw.Draw(img)

    # Header bar.
    draw.rectangle([0, 0, CANVAS_W, OUTER_PAD + HEADER_H - 12], fill=HEADER_BG)
    title_font = load_font(32, bold=True)
    sub_font = load_font(18)
    title = "WarehouseRobot · Round 5 · Gemini (Pro 3.1)"
    sub = (f"{WAREHOUSE_W} × {WAREHOUSE_H} m warehouse · {len(ITEMS)} items · "
           f"{TRIP_COUNT} trips · total {ROUND_TIME_MIN:.2f} min")
    draw.text((OUTER_PAD, OUTER_PAD + 6), title, fill=TEXT, font=title_font)
    draw.text((OUTER_PAD, OUTER_PAD + 50), sub, fill=MUTED, font=sub_font)

    # Layout: warehouse panel on the left (square), legend / stats on right.
    panel_top = OUTER_PAD + HEADER_H
    panel_bottom = CANVAS_H - OUTER_PAD
    panel_size = panel_bottom - panel_top
    panel_left = OUTER_PAD
    panel_right = panel_left + panel_size

    legend_left = panel_right + 24
    legend_right = CANVAS_W - OUTER_PAD

    # Warehouse panel background.
    draw.rectangle(
        [panel_left, panel_top, panel_right, panel_bottom],
        fill=GRID_BG, outline=GRID_LINE, width=1,
    )

    # Coordinate transform: warehouse (0..W, 0..H) → panel pixels.
    def to_px(wx, wy):
        # y inverted so (0,0) sits at bottom-left of the panel.
        sx = panel_left + (wx / WAREHOUSE_W) * panel_size
        sy = panel_bottom - (wy / WAREHOUSE_H) * panel_size
        return sx, sy

    # Faint grid every 10 m.
    for k in range(0, WAREHOUSE_W + 1, 10):
        x = panel_left + (k / WAREHOUSE_W) * panel_size
        draw.line([x, panel_top, x, panel_bottom], fill=GRID_LINE, width=1)
    for k in range(0, WAREHOUSE_H + 1, 10):
        y = panel_bottom - (k / WAREHOUSE_H) * panel_size
        draw.line([panel_left, y, panel_right, y], fill=GRID_LINE, width=1)

    # Trip routes: each trip starts at (0, 0), visits each item in order,
    # returns to (0, 0). Drawn as a polyline of Manhattan segments. The
    # robot moves on the grid, so each leg is L-shaped (x first, then y;
    # the choice between the two right-angle paths doesn't affect distance).
    for ti, trip in enumerate(TRIPS):
        col = trip_color(ti, len(TRIPS))
        path = [(0, 0)]
        for idx in trip:
            path.append((ITEMS[idx][0], ITEMS[idx][1]))
        path.append((0, 0))

        # Draw polylines as L-shaped Manhattan segments.
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            # Horizontal then vertical leg.
            mx, my = bx, ay
            x1, y1 = to_px(ax, ay)
            x2, y2 = to_px(mx, my)
            x3, y3 = to_px(bx, by)
            draw.line([x1, y1, x2, y2], fill=col, width=2)
            draw.line([x2, y2, x3, y3], fill=col, width=2)

    # Item bins: small dots, colored by their trip.
    item_to_trip = [0] * len(ITEMS)
    for ti, trip in enumerate(TRIPS):
        for idx in trip:
            item_to_trip[idx] = ti
    for idx, (x, y, w) in enumerate(ITEMS):
        col = trip_color(item_to_trip[idx], len(TRIPS))
        sx, sy = to_px(x, y)
        r = 3
        draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=col)

    # Depot at (0, 0): yellow square.
    dx, dy = to_px(0, 0)
    r = 6
    draw.rectangle([dx - r, dy - r, dx + r, dy + r], fill=DEPOT)

    # Legend / stats panel on the right.
    fnt_label = load_font(14, bold=True)
    fnt_text = load_font(13)
    fnt_small = load_font(11)
    cur_y = panel_top + 4

    draw.text((legend_left, cur_y), "Trips by total weight",
              fill=TEXT, font=fnt_label)
    cur_y += 22
    weights = []
    for ti, trip in enumerate(TRIPS):
        w = sum(ITEMS[idx][2] for idx in trip)
        weights.append((ti, w, len(trip)))
    weights.sort(key=lambda t: -t[1])
    swatch_h = 16
    for (ti, total_w, n_items) in weights:
        col = trip_color(ti, len(TRIPS))
        # Swatch.
        draw.rectangle(
            [legend_left, cur_y, legend_left + 14, cur_y + 12],
            fill=col,
        )
        line = f"T{ti:>2d}  {total_w:>3d} kg  {n_items:>2d} items"
        draw.text((legend_left + 22, cur_y - 1), line,
                  fill=TEXT, font=fnt_text)
        cur_y += swatch_h

    # Footer note inside the panel.
    note_y = panel_bottom - 28
    draw.text(
        (legend_left, note_y),
        "Yellow square = depot (0, 0). Lines are Manhattan-grid robot paths.",
        fill=DIM, font=fnt_small,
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
    size = os.path.getsize(out_path)
    print(f"[*] Wrote {out_path} ({size / 1024:.1f} KiB)")


if __name__ == "__main__":
    main()
