#!/usr/bin/env python3
"""
Visualize Round 10 (30×30) of HappyHexominos: Claude's perfect 35-shape tiling.

Reads Claude's R10 submission grid from results.log, recovers the canonical
free-hexomino shape of each of the 150 piece-instances, and renders a single
PNG of the completed tiling. Each piece is colored by its canonical shape so
the 35 distinct hexominoes appear as 35 distinct colors; a side panel shows
the catalog of all 35 free hexominoes.

Usage:
    python3 visualize_round10.py
    python3 visualize_round10.py --log results.log --out round10_og.png
"""
import argparse
import colorsys
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont


# ── Layout ───────────────────────────────────────────────────────────────────

N_COLS = 30
N_ROWS = 30
N_SHAPES = 35
N_PIECES = N_COLS * N_ROWS // 6   # 150

CELL = 22
GRID_LINE = (40, 42, 52)
BOARD_W = N_COLS * CELL
BOARD_H = N_ROWS * CELL

LEGEND_W = 360
LEGEND_CELL = 12
LEGEND_PAD_X = 18
LEGEND_PAD_Y = 18

OUTER_PAD = 24
HEADER_H = 80
GAP = 22

CANVAS_W = OUTER_PAD * 2 + BOARD_W + GAP + LEGEND_W
CANVAS_H = OUTER_PAD * 2 + HEADER_H + max(BOARD_H, 0)

BG = (16, 18, 24)
HEADER_BG = (10, 10, 16)
TEXT = (235, 235, 240)
MUTED = (150, 150, 160)
EMPTY_CELL = (28, 30, 38)
LAST_HIGHLIGHT = (255, 255, 255)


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


# ── Hexomino canonicalization (mirrored from server.py) ──────────────────────

def _normalize(cells):
    mr = min(r for r, c in cells)
    mc = min(c for r, c in cells)
    return frozenset((r - mr, c - mc) for r, c in cells)


def _all_orientations(cells):
    out = set()
    cur = cells
    for _ in range(4):
        cur = _normalize(cur)
        out.add(cur)
        cur = frozenset((c, -r) for r, c in cur)
    cur = frozenset((r, -c) for r, c in cells)
    for _ in range(4):
        cur = _normalize(cur)
        out.add(cur)
        cur = frozenset((c, -r) for r, c in cur)
    return out


def _canonical(cells):
    return min(_all_orientations(cells), key=lambda s: tuple(sorted(s)))


def _enumerate_polyominoes(n):
    shapes = {frozenset([(0, 0)])}
    for _ in range(n - 1):
        new = set()
        for s in shapes:
            for (r, c) in s:
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = r + dr, c + dc
                    if (nr, nc) not in s:
                        new.add(_normalize(s | {(nr, nc)}))
        shapes = new
    canon = set()
    for s in shapes:
        canon.add(_canonical(s))
    return sorted(canon, key=lambda x: tuple(sorted(x)))


HEXOMINOES = _enumerate_polyominoes(6)
assert len(HEXOMINOES) == N_SHAPES
HEX_ID = {h: i for i, h in enumerate(HEXOMINOES)}


# ── Color palette: 35 distinct hues ──────────────────────────────────────────

def shape_color(shape_id):
    """Pick a saturated color for shape index 0..34."""
    h = (shape_id * 13 / 35.0) % 1.0       # spread across the hue circle
    s = 0.62
    v = 0.92
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


SHAPE_COLOR = [shape_color(i) for i in range(N_SHAPES)]


# ── Parse Claude's R10 submission from results.log ───────────────────────────

CELL_RE = re.compile(r'\[(\d+)\]')


def parse_grid_from_log(log_path):
    """Find the Round 10 entry, the claude_* OK line, and the 30 rows that
    follow under 'submission:'. Return a 30×30 grid of int piece-ids."""
    with open(log_path, 'r', encoding='utf-8') as f:
        text = f.read()
    # Slice from "ROUND 10 (30×30" onwards.
    start = text.find("ROUND 10 (30")
    if start < 0:
        sys.exit("Round 10 (30×30) not found in log.")
    text = text[start:]

    # Find Claude's OK line.
    m = re.search(r"^\s+(claude_[A-Za-z0-9_-]+)\s+t=\s*[\d.]+s\s+OK\s+inv=\d+",
                  text, re.MULTILINE)
    if not m:
        sys.exit("Claude OK line not found in Round 10.")
    after_ok = text[m.end():]
    # The next 'submission:' line begins the grid.
    sub = re.search(r"^\s+submission:\s*\n", after_ok, re.MULTILINE)
    if not sub:
        sys.exit("submission: marker not found after Claude OK.")
    rest = after_ok[sub.end():]
    rows = []
    for line in rest.splitlines():
        line = line.rstrip()
        if not line.startswith('['):
            break
        cells = [int(x) for x in CELL_RE.findall(line)]
        if len(cells) != N_COLS:
            sys.exit(f"row width mismatch: got {len(cells)}, expected {N_COLS}")
        rows.append(cells)
        if len(rows) == N_ROWS:
            break
    if len(rows) != N_ROWS:
        sys.exit(f"got {len(rows)} rows, expected {N_ROWS}")
    return rows


# ── Group cells per piece-instance, classify each piece's shape ──────────────

def group_pieces(grid):
    """Return list of (piece_id, shape_id, [(r, c), ...]) sorted by piece_id.

    Cells inside a piece are returned in raster order (top-to-bottom,
    left-to-right) so the piece's anchor is its first cell.
    """
    cells_by_pid = {}
    for r in range(N_ROWS):
        for c in range(N_COLS):
            cells_by_pid.setdefault(grid[r][c], []).append((r, c))
    out = []
    for pid in sorted(cells_by_pid):
        cells = cells_by_pid[pid]
        canon = _canonical(frozenset(cells))
        shape_id = HEX_ID[canon]
        out.append((pid, shape_id, cells))
    return out


# ── Drawing ──────────────────────────────────────────────────────────────────

def draw_header(draw, n_shapes_used, n_pieces_placed, total_pieces):
    title = "HappyHexominos · Round 10 · Claude (Opus 4.7)"
    sub = (f"30×30 board · {n_pieces_placed}/{total_pieces} pieces placed · "
           f"{n_shapes_used}/{N_SHAPES} distinct hexominoes")
    big = load_font(28, bold=True)
    small = load_font(18, bold=False)
    draw.text((OUTER_PAD, OUTER_PAD + 4), title, fill=TEXT, font=big)
    draw.text((OUTER_PAD, OUTER_PAD + 44), sub, fill=MUTED, font=small)


def draw_board(draw, grid_state, last_cells):
    """Render the board state at OUTER_PAD x (OUTER_PAD + HEADER_H)."""
    x0 = OUTER_PAD
    y0 = OUTER_PAD + HEADER_H
    # Background and grid lines.
    draw.rectangle([x0, y0, x0 + BOARD_W, y0 + BOARD_H], fill=EMPTY_CELL)
    for r in range(N_ROWS):
        for c in range(N_COLS):
            cx = x0 + c * CELL
            cy = y0 + r * CELL
            shape_id = grid_state[r][c]
            if shape_id is not None:
                col = SHAPE_COLOR[shape_id]
                draw.rectangle([cx, cy, cx + CELL - 1, cy + CELL - 1], fill=col)
    # Outline current piece's cells in white.
    if last_cells:
        for (r, c) in last_cells:
            cx = x0 + c * CELL
            cy = y0 + r * CELL
            draw.rectangle([cx, cy, cx + CELL - 1, cy + CELL - 1],
                           outline=LAST_HIGHLIGHT, width=2)
    # Outer frame.
    draw.rectangle([x0 - 1, y0 - 1, x0 + BOARD_W, y0 + BOARD_H],
                   outline=GRID_LINE, width=1)


def draw_legend(draw, shapes_placed, last_shape_id):
    """Right-side panel: 5 columns × 7 rows of shape badges, each showing
    the shape's bounding-box thumbnail and colored swatch.
    """
    x0 = OUTER_PAD + BOARD_W + GAP
    y0 = OUTER_PAD + HEADER_H
    draw.rectangle([x0, y0, x0 + LEGEND_W, y0 + BOARD_H],
                   fill=(24, 26, 34), outline=GRID_LINE)

    title = "Shape catalog"
    fnt = load_font(16, bold=True)
    draw.text((x0 + LEGEND_PAD_X, y0 + 8), title, fill=TEXT, font=fnt)

    # Each badge: 4×4 thumbnail (shape drawn at LEGEND_CELL pixels per cell).
    badge_w = 4 * LEGEND_CELL + 8
    badge_h = 4 * LEGEND_CELL + 18
    cols = 5
    avail_w = LEGEND_W - 2 * LEGEND_PAD_X
    col_w = avail_w / cols
    rows_needed = (N_SHAPES + cols - 1) // cols
    avail_h = BOARD_H - 40 - 2 * LEGEND_PAD_Y
    row_h = avail_h / rows_needed

    sm = load_font(11, bold=False)
    sm_bold = load_font(11, bold=True)
    for sid in range(N_SHAPES):
        row = sid // cols
        col = sid % cols
        bx = x0 + LEGEND_PAD_X + int(col * col_w)
        by = y0 + 32 + LEGEND_PAD_Y + int(row * row_h)
        # Thumbnail: shape cells in its color, bg in dark.
        cells = sorted(HEXOMINOES[sid])
        rs = [r for r, c in cells]
        cs = [c for r, c in cells]
        rng_r = max(rs) - min(rs) + 1
        rng_c = max(cs) - min(cs) + 1
        cell_set = set(cells)
        thumb_size = LEGEND_CELL
        # Centered 4x4 bounding box for layout consistency.
        box_w = 4 * thumb_size
        box_h = 4 * thumb_size
        # Draw faint background box.
        draw.rectangle([bx, by, bx + box_w, by + box_h],
                       fill=(18, 20, 26))
        # Center the shape's bounding rect in the box.
        ox = bx + (box_w - rng_c * thumb_size) // 2
        oy = by + (box_h - rng_r * thumb_size) // 2
        is_used = sid in shapes_placed
        is_current = (last_shape_id == sid)
        for (cr, cc) in cells:
            tx = ox + (cc - min(cs)) * thumb_size
            ty = oy + (cr - min(rs)) * thumb_size
            fill = SHAPE_COLOR[sid] if is_used else (60, 60, 70)
            draw.rectangle([tx, ty, tx + thumb_size - 1, ty + thumb_size - 1],
                           fill=fill)
        if is_current:
            draw.rectangle([bx - 1, by - 1, bx + box_w + 1, by + box_h + 1],
                           outline=LAST_HIGHLIGHT, width=2)
        # Label below.
        label = f"#{sid}"
        fnt_label = sm_bold if is_used else sm
        col_label = TEXT if is_used else MUTED
        draw.text((bx + 2, by + box_h + 1), label, fill=col_label, font=fnt_label)


def render_frame(grid_state, shapes_placed, n_pieces_placed, last_cells,
                 last_shape_id):
    img = Image.new('RGB', (CANVAS_W, CANVAS_H), BG)
    draw = ImageDraw.Draw(img)
    # Header bg.
    draw.rectangle([0, 0, CANVAS_W, OUTER_PAD + HEADER_H - 8], fill=HEADER_BG)
    draw_header(draw, len(shapes_placed), n_pieces_placed, N_PIECES)
    draw_board(draw, grid_state, last_cells)
    draw_legend(draw, shapes_placed, last_shape_id)
    return img


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--log', default='results.log')
    p.add_argument('--out', default='round10_og.png')
    args = p.parse_args()

    log_path = args.log
    if not os.path.isabs(log_path):
        log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                log_path)
    grid = parse_grid_from_log(log_path)
    pieces = group_pieces(grid)
    if len(pieces) != N_PIECES:
        sys.exit(f"got {len(pieces)} pieces, expected {N_PIECES}")
    shapes_used = {sid for (_, sid, _) in pieces}
    print(f"[*] Parsed Claude R10: {len(pieces)} pieces, "
          f"{len(shapes_used)}/{N_SHAPES} distinct shapes")

    # Build final grid state.
    grid_state = [[None] * N_COLS for _ in range(N_ROWS)]
    for (_pid, shape_id, cells) in pieces:
        for (r, c) in cells:
            grid_state[r][c] = shape_id
    img = render_frame(grid_state, shapes_used, len(pieces), [], None)

    out_path = args.out
    if not os.path.isabs(out_path):
        out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                out_path)
    img.save(out_path)
    size = os.path.getsize(out_path)
    print(f"[*] Wrote {out_path} ({size / 1024:.1f} KiB)")


if __name__ == '__main__':
    main()
