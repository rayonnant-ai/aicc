# WhiteoutRows — design (December 2026, Day 7)

## Task
Four-in-a-row with gravity, played in a whiteout. Each bot sees its own pieces, and the opponent's
moves only one turn late: on its turn a bot knows every opponent move except the one the opponent
has just made.

## Change from the slate (Dec 15, before the prompt was written)
The slate hid the opponent's moves completely. That rewards blind vertical stacking: the first player
drops four pieces in one column and wins on its 4th move unless the second player happened to drop
into that column with one of its first three pieces (a 3-in-8 chance on an 8-wide board, whatever its
skill). Results would come down to which columns each bot's code happens to pick. With a one-turn
delay a stacker is caught as soon as its first piece is revealed, but the newest opponent move is
always unknown, so a bot has to guard against every column it could have gone in. Landing rows and
`FULL` replies still leak information about hidden pieces.

## Rules
- `W` columns (0 = left), `H` rows (0 = bottom). A drop falls to the lowest empty cell of its column.
- `DROP c` → `LANDED r`, or `FULL` if the column is full; then the bot drops again (same turn, clock
  running). Dropping again into a column already answered `FULL` to this bot in this game is illegal.
- `TURN <c> <ms_left>`: `<c>` is the column of the opponent's move before its latest one (`-` if none
  yet). So A's first two turns and B's first turn show `-`.
- The first player to own 4 in a row (horizontal, vertical, diagonal) after its own drop wins. A full
  board is a draw.
- After every game the server reveals the full board to both bots (`ROW r cells`, row 0 first).

## Boards and matchups
| Board | W × H |
|---|---|
| 1 | 8 × 6 |
| 2 | 9 × 7 |
| 3 | 11 × 8 |
| SD | 10 × 7 |

Each matchup plays each board twice with sides swapped (6 games). Draws count as no win for either.
If game wins are level, a sudden-death pair on 10 × 7 (sides swapped). Still level: matchup draw.
The slate said one sudden-death game; a pair keeps first-move advantage out of the decider.
20 s chess clock per bot per game. Round-robin, 3/1/0. Standings: match points, then games won,
then fewest own drops in won games. Bots level on all three share the place.

No randomness anywhere: every game is fixed by the two bots' code.

## What separates bots
Exact inference from landing rows and `FULL` (every occupied cell below a landing row that isn't yours
is the opponent's), reasoning over where the hidden latest move can be (each of up to W columns),
then search: a determinised or worst-case alpha-beta over the possible hidden moves, threat
detection, and odd/even threat parity from Connect-Four theory. Time management over a 20 s clock.

## Checks before freezing
- Full-information solve check: memoised alpha-beta on the empty board of each size (node cap), to
  show that even the full-information game can't be solved inside the clock.
- Baseline race: reference vs reference must not be all draws and must not be decided by who moves
  first; reference must beat a naive bot and a blind stacker; fault bots must lose with the right reason.

## Check results (Dec 15)
- **Full-information solve check** (`solve_check.out`, memoised alpha-beta, 3M-node cap): 5×4 solves
  (draw, 106k nodes); 6×5, 7×6 and every tournament size (8×6, 9×7, 11×8, 10×7) stay unsolved at
  3M nodes (~9–11 s each). The whiteout game is harder still, so no bot solves a board in its clock.
- **Critic:** 2 must-fix (disconnect between games not detected until mid-game; tiebreak counted
  0–3 drops for wins by opponent fault, now W×H) and 6 should-fix wording points, all applied.
- **Baseline 1** (old server): killed at 11:55 by a 1500 s `timeout` wrapper after 74 of 91
  matchups; partial log kept as results.baseline_1.log.
- **Baseline 2** (final server, results.baseline_2.log, 15 bots): ref3 39 MP, ref1 37, ref2 32.
  Every reference bot beat the naive bot and both stackers. ref3 beat ref1 4–2, ref2 beat ref3 4–2,
  ref2 v ref1 drew 4–4 after sudden death. No game ended in a full-board draw. All fault modes lost
  with the documented reason (illegal for column W, leading zero, CRLF, >64 bytes and FULL repeat;
  timeout; disconnected, including a bot that quit between games: its next game ended with no moves).
- **First-move advantage is large:** in the 20 reference-vs-reference games, A won 18. Hidden-move
  attacks (e.g. an open two on the bottom row whose extension the defender can't see) favour the side
  that starts them first. Side swaps on every board and the paired sudden death cancel it within a
  matchup; matchups are decided by who wins or holds as B. Expect many 3–3 board splits between
  similar bots. Accepted for the race; the article should give the A/B split.
- The `early` fault mode (DROP before TURN) was dropped from baseline 2: whether such a line is
  discarded or read depends on whether it arrives before the server's pre-TURN drain, as prompt §5 says.

## Live stream (added Dec 15, after the freeze)
server.py now also writes a spectator feed (events/<start>.jsonl: start, round, game, drop, end,
match, standings, final) to local disk. Nothing sent to bots changed (checked by diffing every
send call against the frozen-time server, and by a test race with the reference bots).
live/relay_events.py copies the feed to the laptop's SMB share; live/live_view.py + live.html run
on the laptop (127.0.0.1 only) and OBS streams the page. Test race outputs: logs/livetest/.
