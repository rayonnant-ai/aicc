#!/usr/bin/env python3
"""
Render an mp4 animation of Gemini's Round 5 trip plan for WarehouseRobot.

The robot moves along each trip's Manhattan path in sequence: depot → items →
depot, then on to the next trip. Bins are dim until picked up, then light up
in their trip's color. The path traces behind the robot as it moves.

Self-contained: embedded ITEMS and TRIPS (no results.log dependency).

Usage:
    python3 visualize_round5.py
    python3 visualize_round5.py --out round5.mp4
"""
import argparse
import colorsys
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont


# ── Round 5 data ─────────────────────────────────────────────────────────────

WAREHOUSE_W = 110
WAREHOUSE_H = 110
ROUND_TIME_MIN = 691.5726
TRIP_COUNT = 18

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


# ── Animation parameters ─────────────────────────────────────────────────────

CANVAS_W = 1200
CANVAS_H = 630
OUTER_PAD = 32
HEADER_H = 100

FPS = 30
FRAMES_PER_TRIP = 60     # 2 seconds per trip at 30 fps → 36 s total
HOLD_END_FRAMES = 60     # 2 s static at the end

# Colors.
BG = (16, 18, 24)
HEADER_BG = (10, 10, 16)
GRID_BG = (24, 26, 34)
GRID_LINE = (40, 42, 52)
DEPOT = (250, 220, 90)
TEXT = (235, 235, 240)
MUTED = (150, 150, 160)
DIM = (110, 115, 130)
PRIOR_PATH = (60, 64, 78)
ROBOT = (255, 255, 255)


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


def trip_color(trip_idx, total_trips):
    h = (trip_idx * 23 / max(total_trips, 1)) % 1.0
    s = 0.62
    v = 0.92
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


# ── Geometry ─────────────────────────────────────────────────────────────────

def trip_path_points(trip):
    """Return the sequence of (x, y) waypoints for a trip including the depot
    at start and end."""
    return [(0, 0)] + [(ITEMS[i][0], ITEMS[i][1]) for i in trip] + [(0, 0)]


def manhattan_legs(path):
    """Convert a sequence of waypoints into Manhattan sub-legs (each leg is
    (start_xy, end_xy) for a horizontal-then-vertical L). Returns a list of
    (start, end, distance) triples; total leg count is 2 × (len(path) - 1)
    minus zero-length legs.
    """
    legs = []
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        # Horizontal segment first.
        if bx != ax:
            legs.append(((ax, ay), (bx, ay), abs(bx - ax)))
        # Vertical segment next.
        if by != ay:
            legs.append(((bx, ay), (bx, by), abs(by - ay)))
    return legs


def position_along_legs(legs, fraction):
    """Given a list of legs and a fraction [0, 1] of total path length,
    return (x, y) coords + the leg index reached.
    """
    total = sum(d for _, _, d in legs)
    if total == 0:
        return (0, 0), 0
    target = fraction * total
    accum = 0.0
    for li, ((ax, ay), (bx, by), d) in enumerate(legs):
        if accum + d >= target:
            within = (target - accum) / d if d > 0 else 0.0
            x = ax + (bx - ax) * within
            y = ay + (by - ay) * within
            return (x, y), li
        accum += d
    return legs[-1][1], len(legs) - 1


# ── Drawing ──────────────────────────────────────────────────────────────────

def draw_frame(state, panel_box, to_px, fnt):
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG)
    draw = ImageDraw.Draw(img)

    # Header.
    draw.rectangle([0, 0, CANVAS_W, OUTER_PAD + HEADER_H - 12], fill=HEADER_BG)
    title_font = load_font(32, bold=True)
    sub_font = load_font(18)
    title = "WarehouseRobot · Round 5 · Gemini (Pro 3.1)"
    sub = (f"Trip {state['trip_idx'] + 1} / {TRIP_COUNT}   ·   "
           f"load {state['load']:>2d} kg   ·   "
           f"items picked {state['picked']} / {len(ITEMS)}   ·   "
           f"final time 691.57 min")
    draw.text((OUTER_PAD, OUTER_PAD + 6), title, fill=TEXT, font=title_font)
    draw.text((OUTER_PAD, OUTER_PAD + 50), sub, fill=MUTED, font=sub_font)

    # Warehouse panel background.
    pl, pt, pr, pb = panel_box
    draw.rectangle([pl, pt, pr, pb], fill=GRID_BG, outline=GRID_LINE, width=1)

    # Grid every 10 m.
    for k in range(0, WAREHOUSE_W + 1, 10):
        x = pl + (k / WAREHOUSE_W) * (pr - pl)
        draw.line([x, pt, x, pb], fill=GRID_LINE, width=1)
    for k in range(0, WAREHOUSE_H + 1, 10):
        y = pb - (k / WAREHOUSE_H) * (pb - pt)
        draw.line([pl, y, pr, y], fill=GRID_LINE, width=1)

    # Prior trips' paths (faded).
    for ti in range(state['trip_idx']):
        path = trip_path_points(TRIPS[ti])
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            mx, my = bx, ay
            x1, y1 = to_px(ax, ay)
            x2, y2 = to_px(mx, my)
            x3, y3 = to_px(bx, by)
            draw.line([x1, y1, x2, y2], fill=PRIOR_PATH, width=1)
            draw.line([x2, y2, x3, y3], fill=PRIOR_PATH, width=1)

    # Current trip's path traced up to the robot's position.
    cur_color = trip_color(state['trip_idx'], len(TRIPS))
    legs = state['cur_legs']
    cur_leg_idx = state['cur_leg_idx']
    rx, ry = state['robot_pos']
    for li in range(min(cur_leg_idx, len(legs))):
        (ax, ay), (bx, by), _ = legs[li]
        x1, y1 = to_px(ax, ay)
        x2, y2 = to_px(bx, by)
        draw.line([x1, y1, x2, y2], fill=cur_color, width=2)
    # Partial current leg from leg start to robot.
    if cur_leg_idx < len(legs):
        (ax, ay), _, _ = legs[cur_leg_idx]
        x1, y1 = to_px(ax, ay)
        x2, y2 = to_px(rx, ry)
        draw.line([x1, y1, x2, y2], fill=cur_color, width=2)

    # All bins. Picked = trip color (bright), unpicked = dim grey.
    for idx, (x, y, _w) in enumerate(ITEMS):
        sx, sy = to_px(x, y)
        if idx in state['picked_set']:
            ti = state['item_to_trip'][idx]
            col = trip_color(ti, len(TRIPS))
            r = 4
        else:
            col = DIM
            r = 3
        draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=col)

    # Depot.
    dx, dy = to_px(0, 0)
    r = 6
    draw.rectangle([dx - r, dy - r, dx + r, dy + r], fill=DEPOT)

    # Robot.
    px, py = to_px(rx, ry)
    rr = 6
    draw.ellipse([px - rr, py - rr, px + rr, py + rr], fill=ROBOT,
                 outline=cur_color, width=2)

    # Right-side mini legend showing trip count & current trip.
    legend_left = pr + 24
    cur_y = pt + 4
    fnt_label = load_font(14, bold=True)
    fnt_text = load_font(13)
    draw.text((legend_left, cur_y), "Current trip", fill=TEXT, font=fnt_label)
    cur_y += 22
    draw.rectangle(
        [legend_left, cur_y, legend_left + 14, cur_y + 12],
        fill=cur_color,
    )
    cur_trip_items = TRIPS[state['trip_idx']]
    cur_trip_w = sum(ITEMS[i][2] for i in cur_trip_items)
    line = (f"T{state['trip_idx']:>2d}  {cur_trip_w:>3d} kg  "
            f"{len(cur_trip_items):>2d} items")
    draw.text((legend_left + 22, cur_y - 1), line, fill=TEXT, font=fnt_text)
    cur_y += 28

    draw.text((legend_left, cur_y), "Completed trips",
              fill=TEXT, font=fnt_label)
    cur_y += 22
    sw = 14
    for ti in range(state['trip_idx']):
        col = trip_color(ti, len(TRIPS))
        draw.rectangle(
            [legend_left, cur_y, legend_left + sw, cur_y + 10],
            fill=col,
        )
        cur_y += 14

    return img


# ── Main animation driver ────────────────────────────────────────────────────

def render_frames(frames_dir):
    pl = OUTER_PAD
    pt = OUTER_PAD + HEADER_H
    pb = CANVAS_H - OUTER_PAD
    pr = pl + (pb - pt)
    panel_box = (pl, pt, pr, pb)

    def to_px(wx, wy):
        sx = pl + (wx / WAREHOUSE_W) * (pr - pl)
        sy = pb - (wy / WAREHOUSE_H) * (pb - pt)
        return sx, sy

    item_to_trip = {}
    for ti, trip in enumerate(TRIPS):
        for idx in trip:
            item_to_trip[idx] = ti

    fnt = load_font(13)
    frame_idx = 0
    picked_set = set()
    load = 0

    for ti, trip in enumerate(TRIPS):
        path = trip_path_points(trip)
        legs = manhattan_legs(path)

        for f in range(FRAMES_PER_TRIP):
            fraction = f / max(FRAMES_PER_TRIP - 1, 1)
            robot_pos, leg_idx = position_along_legs(legs, fraction)

            # Determine which items have been picked at this point.
            # Compute distance traversed and check for waypoints reached.
            total_d = sum(d for _, _, d in legs)
            traversed = fraction * total_d
            accum = 0.0
            cur_load = 0
            local_picked = set(picked_set)
            for li, ((ax, ay), (bx, by), d) in enumerate(legs):
                if accum + d <= traversed + 1e-6:
                    # This leg fully traversed. Check if its endpoint matches
                    # a pickup waypoint (i.e., one of the trip's items).
                    for idx in trip:
                        ix, iy, iw = ITEMS[idx]
                        if (bx, by) == (ix, iy) and idx not in local_picked:
                            local_picked.add(idx)
                            cur_load += iw
                            break
                accum += d
            current_load = sum(
                ITEMS[idx][2] for idx in trip if idx in local_picked
            )

            state = {
                'trip_idx': ti,
                'cur_legs': legs,
                'cur_leg_idx': leg_idx,
                'robot_pos': robot_pos,
                'picked': len(local_picked),
                'picked_set': local_picked,
                'load': current_load,
                'item_to_trip': item_to_trip,
            }
            img = draw_frame(state, panel_box, to_px, fnt)
            img.save(os.path.join(frames_dir, f"f{frame_idx:05d}.png"))
            frame_idx += 1

        # Trip complete: commit pickups, robot back at depot, load 0.
        for idx in trip:
            picked_set.add(idx)
        load = 0

    # Final hold frame.
    final_state = {
        'trip_idx': len(TRIPS) - 1,
        'cur_legs': manhattan_legs(trip_path_points(TRIPS[-1])),
        'cur_leg_idx': len(manhattan_legs(trip_path_points(TRIPS[-1]))),
        'robot_pos': (0, 0),
        'picked': len(picked_set),
        'picked_set': picked_set,
        'load': 0,
        'item_to_trip': item_to_trip,
    }
    final_img = draw_frame(final_state, panel_box, to_px, fnt)
    for _ in range(HOLD_END_FRAMES):
        final_img.save(os.path.join(frames_dir, f"f{frame_idx:05d}.png"))
        frame_idx += 1

    return frame_idx


def encode_mp4(frames_dir, out_path, fps):
    if not shutil.which('ffmpeg'):
        sys.exit("ffmpeg not found; install or use --frames-only")
    cmd = [
        'ffmpeg', '-y', '-framerate', str(fps),
        '-i', os.path.join(frames_dir, 'f%05d.png'),
        '-c:v', 'h264_nvenc', '-pix_fmt', 'yuv420p',
        '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2',
        out_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"ffmpeg failed: {r.stderr[-500:]}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', default='round5.mp4')
    p.add_argument('--frames-only', action='store_true')
    args = p.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    out_path = args.out if os.path.isabs(args.out) else os.path.join(here, args.out)

    with tempfile.TemporaryDirectory(prefix='wr_r5_') as tmp:
        n = render_frames(tmp)
        print(f"[*] Rendered {n} frames")
        if args.frames_only:
            return
        encode_mp4(tmp, out_path, FPS)
        size = os.path.getsize(out_path)
        print(f"[*] Wrote {out_path} ({size / 1024:.1f} KiB)")


if __name__ == '__main__':
    main()
