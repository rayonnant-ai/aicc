# SleighPacking — design (December 2026, Day 1)

## Task
Pack every gift box into a sleigh bed of fixed width `W`, using as little bed length as possible.

- The bed is the strip `0 ≤ x ≤ W`, `y ≥ 0`.
- Each round has `N` boxes. Box `i` has integer dimensions `w_i × h_i`, never square.
- The bot places each box axis-aligned at integer coordinates `(x, y)` (its lower-left corner), optionally rotated 90° (`rot = 1` swaps `w` and `h`).
- A box occupies `[x, x + w') × [y, y + h')`. Boxes must not overlap (touching edges is fine), must satisfy `x ≥ 0`, `y ≥ 0`, `x + w' ≤ W`, and all `N` must be placed.
- **Score:** used length `L = max(y + h')` over all boxes. Lower wins.

Integer coordinates lose nothing: with integer box sizes, any packing can be slid down and left onto integer coordinates without getting longer.

## Format
- Solo, 10 rounds, played serially, all bots at once on the same instance.
- 30 s wall-clock per round, measured from the last `BOX` line sent to the bot's `END` received. 10 s registration window.
- Per-round points 10/7/5/3/1/0 by rank among valid submissions (series standard). Ties on `L` broken by earliest `END` timestamp.
- Final standings: total points, then 1st-place count, then cumulative submission time over rounds that scored points.

## Protocol
```
ROUND <r> <W> <N>
BOX <i> <w> <h>        × N, i = 0..N-1
```
Bot replies with exactly one line per box, any order, then END:
```
PLACE <i> <x> <y> <rot>
END
```
Server replies `OK <L>` or `INVALID <reason>`, then `END_ROUND <r>`. After round 10, `TOURNAMENT_END`.

## Bounds disclosed to bots
- `20 ≤ W ≤ 90`, `20 ≤ N ≤ 220`.
- `1 ≤ w_i, h_i ≤ W`, `w_i ≠ h_i`, so every box fits in either orientation.

## Instances (hidden from bots)
Rounds alternate between two kinds; the bots aren't told which is which.
- **Perfect** (odd rounds): a `W × L*` rectangle is guillotine-cut into `N` non-square pieces, which are shuffled and randomly rotated. The optimum is exactly `L*`.
- **Random** (even rounds): heavy-tailed box sizes (many small boxes, a few big ones). Only the lower bound `max(ceil(area / W), max_i min(w_i, h_i))` is known.

| R | kind | W | N | L* |
|---|---|---|---|---|
| 1 | perfect | 20 | 20 | 34 |
| 2 | random | 24 | 30 | — |
| 3 | perfect | 36 | 50 | 58 |
| 4 | random | 40 | 70 | — |
| 5 | perfect | 50 | 90 | 83 |
| 6 | random | 56 | 110 | — |
| 7 | perfect | 70 | 140 | 117 |
| 8 | random | 76 | 170 | — |
| 9 | perfect | 80 | 180 | 134 |
| 10 | random | 90 | 220 | — |

Seeds are fixed per round and logged, so every instance can be regenerated.

## Validation (first failure wins)
`timeout` · `malformed_place_<k>` · `unknown_box_<k>` · `duplicate_box_<i>` · `out_of_bounds_<i>` · `overlap_<i>_<j>` · `missing_box_<i>` · `too_many_lines`

## Hostile-input handling
- Numbers in `PLACE` lines are limited to 7 digits by the line regex, so no huge integers.
- The server stops reading after `N + 16` lines without `END` (`too_many_lines`), and reads with a line-length cap, so a bot that floods can't exhaust memory.
- The overlap check is O(N²) ≤ 24k pair tests per bot per round. That's cheap, and it runs after the deadline, outside any bot's clock.
- The server binds to 127.0.0.1.

## Why it separates bots
- Perfect rounds have a known optimum, so the article can report exactly how far each bot was from perfect.
- Random rounds have no known optimum, which rewards search depth and using the full time budget.
- Simple shelf packing typically lands 15–30% above the lower bound. Skyline/bottom-left heuristics with orientation choice get closer, and search over box order (local search, restarts) closes more of the gap. The spread should be wide, and exact ties should be rare except on R1.

## Logging (replayable)
Per round: seed, kind, `W`, `N`, `L*` or lower bound, every box, and every bot's full submission (all lines, valid or not), result, `L`, time, rank and points.
