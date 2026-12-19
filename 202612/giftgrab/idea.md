# GiftGrab — design (December 2026, Day 10, the finale)

## Task
A 1v1 simultaneous-move race to collect gifts on a walled grid, run live on YouTube (18:00
Vancouver time, Dec 18).

## Rules (as in prompt.md)
- Board `W × H`, `(x, y)` with `y = 0` at the top. Walls are half-turn symmetric; all floor connected.
  A starts at `(0, 0)`, B at `(W−1, H−1)`.
- Gifts 1–9 in mirror pairs: some at the start, more after turns from a schedule fixed per board
  (seeded). A due pair is skipped whole if either cell holds a bot or a gift.
- Each turn the server sends both bots the full state (`TURN t x y ox oy score oscore n ...`); each
  answers `MOVE g t N|E|S|W|STAY` within 150 ms. No usable answer = STAY. Blocked moves (wall/edge,
  into the opponent's current cell, both into the same cell) stay put. Entering a gift's cell collects it.
- 150 turns; higher score wins, equal is a draw. Disconnect loses the game in progress and all later games.
- Matchup: 3 boards × 2 (corners swapped). More game wins, then more total score, else draw. 3/1/0.
  Standings: match points, game wins, total score.

## Changes from the slate
- Moves echo the game and turn number (`MOVE g t dir`), so a late answer can never be applied to a
  later turn. The turn number alone wasn't enough: a bot that is always late falls further behind
  every game, and in the first baseline its answer to turn t of an earlier game arrived during turn t
  of a later one and was accepted (3 games of bad_slow).
- A malformed line is ignored (that turn may become a STAY) instead of losing the game: a game is
  150 quick turns, and one bad line shouldn't decide it.
- Matchups run one at a time (the slate said concurrently), and every turn lasts at least 150 ms, so
  the stream shows each game at the speed it is played. This is also fairer: with 150 ms per move,
  concurrent bots would compete for the machine. Cost: ~25 s per game, ~2¾ h for 12 bots.
- Matchup tiebreak on total score (the slate had none), to cut down drawn matchups.

## Boards (make_boards.py, seeds 1812–1814)
| Board | W × H | walls | starting pairs | spawn chance per turn |
|---|---|---|---|---|
| B1 | 15 × 11 | 14% | 6 | 0.22 |
| B2 | 19 × 13 | 18% | 8 | 0.28 |
| B3 | 23 × 15 | 20% | 10 | 0.34 |

## What separates bots
Deadline discipline in Python (150 ms including the network), shortest paths around walls, choosing
gifts by value against distance, routing through several gifts, and reacting to the opponent: gifts it
will reach first are lost causes, contested cells cause mutual blocks, and standing in a corridor can
block it.

## Checks before freezing
- Boards: half-turn symmetric, all floor connected, corners open, within the prompt's bounds
  (asserted in server.py at import).
- Critic (separate agent, prompt vs server): 2 must-fix (TURN 1 follows the board immediately, so
  board work eats turn 1; sample showed a different board for game 2) and 7 smaller points, applied:
  a stale over-long-line flag across games, disconnect noticed only for bots still to answer,
  listening socket left open after registration, wording of timing and pair skipping.
- Baseline 1 (fast, concurrent, old MOVE format): stopped in round 8 to switch to the final server;
  partial log results.baseline_1_partial.log. It found the stale-answer bug above. Every fault mode
  behaved as specified: slow and silent bots scored 0, malformed lines were ignored, a bot that quit
  lost that game and all later ones at once, CRLF and wrong-turn answers counted as STAY.
- Baseline 2 (final server, fast + concurrent, results.baseline_2.log, 12 bots): ref1 33 MP, ref2 30,
  greedy 27; ref1 beat greedy 5–1, ref1 v ref2 3–3 (ref1 on gift value 1288–1226). Reference-vs-
  reference games: A won 9, B won 9, no draws, so the corners are fair. No always-late bot (slow,
  silent, CRLF, wrong turn) had a single move accepted. Reference bots never missed a deadline
  (worst answer 79.8 ms with six matchups running at once).
- Live test (sequential, real pacing, logs/livetest/): 3 reference bots, 18 games of 22.5 s each
  plus the 2 s gaps. The live page (live/live.html) was checked from screenshots through a local
  copy of live_view.py: board, flashes, matchup panel, standings and the FINAL screen.

## Generation (Dec 18, prompt sha256 3ab17b1b…, 09:48–10:04 Vancouver time)
11 bots compiled. DeepSeek DNF: 128,000 reasoning tokens, no code (as on Day 9). Total $6.13.
