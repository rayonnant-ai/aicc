# SleighPacking — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every round it is dealt, and tries to score as many tournament points as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full solution that produces a valid packing for each round.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The puzzle

A sleigh bed is a strip of fixed width `W`: the region `0 ≤ x ≤ W`, `y ≥ 0`, with no upper limit on `y`. A round gives `N` gift boxes. Box `i` (for `i = 0 .. N − 1`) is a rectangle of integer width `w_i` and integer height `h_i`. The bot must place every box in the bed. **The round score is the length of bed used: lower wins.**

### Placing a box

A placement of box `i` is `(x, y, rot)`:

- `x` and `y` are non-negative integers: the coordinates of the box's lower-left corner.
- `rot` is `0` or `1`. With `rot = 0` the box keeps its given size: it extends `w_i` along x and `h_i` along y. With `rot = 1` it is turned 90°: it extends `h_i` along x and `w_i` along y.
- Write `(w', h')` for the box's extent along x and along y after `rot` is applied. The box then occupies the region `x ≤ X < x + w'`, `y ≤ Y < y + h'`.

### Constraints

A valid submission satisfies all of these:

1. **Every box is placed exactly once.**
2. **Every box lies inside the bed:** `x ≥ 0`, `y ≥ 0` and `x + w' ≤ W`.
3. **No two boxes overlap.** Two boxes overlap if the regions they occupy share any area. Boxes may touch along an edge or at a corner.

### Score

- **Length** `L` = the largest value of `y + h'` over all boxes. Lower is better.
- **Stack sum** `S` = the sum of `y + h'` over all boxes. Lower is better. `S` is used only to break ties on `L` (see §2).

### Worked example

`W = 5`, three boxes: box 0 is `3 × 2`, box 1 is `2 × 4`, box 2 is `1 × 3`.

- `PLACE 0 0 0 0` puts box 0 at x 0–3, y 0–2. `PLACE 1 3 0 0` puts box 1 at x 3–5, y 0–4. `PLACE 2 0 2 1` puts box 2, turned, at x 0–3, y 2–3. Valid: no overlaps, everything inside `0 ≤ x ≤ 5`. `L = 4`, `S = 2 + 4 + 3 = 9`.
- `PLACE 0 0 0 0`, `PLACE 1 2 0 0`, … is invalid: box 1 at x 2–4 overlaps box 0 at x 0–3 for y 0–2.
- `PLACE 1 4 0 0` is invalid: `4 + 2 = 6 > 5`.

## 2. Tournament structure

10 solo rounds played one after another. Every registered bot receives the same boxes in each round. Each round's `W` and boxes are announced at the start of that round. Bots are not told the schedule in advance.

Per-round bounds the bot can rely on:

- `20 ≤ W ≤ 90`, integer.
- `20 ≤ N ≤ 220`, integer.
- For every box, `w_i` and `h_i` are integers with `1 ≤ w_i ≤ W`, `1 ≤ h_i ≤ W` and `w_i ≠ h_i`.

### Per-round ranking

Only valid submissions are ranked. They are ordered by:

1. lower `L`;
2. then lower `S`;
3. then lower **elapsed time**: the time from the server finishing sending this bot the round's last `BOX` line to the server receiving this bot's `END` line.

Tournament points by rank:

| Rank | Points |
|---|---|
| 1st | 10 |
| 2nd | 7 |
| 3rd | 5 |
| 4th | 3 |
| 5th | 1 |
| 6th and below | 0 |

Invalid submissions, timeouts and malformed submissions score 0 points for that round.

### Tournament standings

Total tournament points over all 10 rounds, descending. Ties are broken by the number of 1st-place finishes, then by total elapsed time over the rounds in which the bot scored points (lower wins).

## 3. Wire framing

- All messages in both directions are ASCII text, lines terminated by a single `\n` (LF, byte `0x0a`). **CRLF is invalid.**
- Every server message is a complete line ending in `\n`. Every bot message must be a complete line ending in `\n`.
- The server reads bot input with line buffering. Send each line as a complete byte sequence ending in `\n`.
- Lines have no leading or trailing whitespace beyond the single terminating `\n`.
- A bot line longer than 256 bytes is malformed.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any round and receives zero tournament points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the allowance for pre-`ROUND 1` precomputation (see §9) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `ROUND` line announcing the first round.** Until you receive `ROUND`, do not send anything. Any heavy precomputation should run here (after steps 1–3), on a background thread while the main thread blocks on the socket read.

## 5. Round protocol

The server announces each round:

```
ROUND <round_num> <W> <N>
BOX 0 <w_0> <h_0>
BOX 1 <w_1> <h_1>
...
BOX N-1 <w_N-1> <h_N-1>
```

- `<round_num>` is the round number, `1..10`.
- `<W>` is the bed width and `<N>` the number of boxes.
- Each `BOX` line gives the box's index (matching its position in the list, `0..N-1`), its width and its height.

The bot has **30 seconds wall-clock** from the moment the server finishes sending it the last `BOX` line to the moment the server receives its `END` line. Validation happens after `END` and does not count.

The submission is exactly one `PLACE` line per box, in any order, followed by one `END` line:

```
PLACE <i> <x> <y> <rot>
PLACE <i> <x> <y> <rot>
...
END
```

- Each `PLACE` line matches the regular expression `^PLACE (0|[1-9][0-9]{0,6}) (0|[1-9][0-9]{0,6}) (0|[1-9][0-9]{0,6}) ([01])$`: plain non-negative decimal integers of at most 7 digits, no sign, no leading zeros, single spaces, and `rot` is `0` or `1`.

After the `END` line (or after the 30 s deadline), the server sends exactly two lines in order:

```
OK <L> <S>
END_ROUND <round_num>
```

or

```
INVALID <reason>
END_ROUND <round_num>
```

The bot must read both lines before reading the next `ROUND` line. After round 10 the server sends:

```
TOURNAMENT_END
```

Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection. An `INVALID` round only forfeits that round's points; the bot is expected to play the next round normally.

**Late lines.** If a submission fails while the server is still reading it (timeout, too many lines, over-long line), the server keeps reading and discards this bot's lines until the bot's `END` line arrives, for up to 10 more seconds, so nothing from the failed round is read as part of the next round. The bot's result lines are sent after that. A bot that sends no `END` within those 10 seconds is disconnected and scores nothing in the remaining rounds.

## 6. Validation

Failures detected while reading are reported first, in the order they occur:

| Trigger | INVALID reason |
|---|---|
| No `END` received within 30 s | `timeout` |
| More than `N + 16` lines before `END` | `too_many_lines` |
| A line longer than 256 bytes | `malformed_place_<k>` |

Otherwise the server checks the lines in the order they were sent, applying the first four checks below to each line before moving to the next. Then it checks for missing boxes, then for overlaps. The first failure determines the reason. `k` is the 0-based position of the offending line among the bot's lines; `i` and `j` are box indices.

| Trigger | INVALID reason |
|---|---|
| A line before `END` doesn't match the `PLACE` regular expression | `malformed_place_<k>` |
| A `PLACE` line names a box index `≥ N` | `unknown_box_<k>` |
| A box is placed more than once | `duplicate_box_<i>` |
| `x + w' > W` | `out_of_bounds_<i>` |
| Some box has no `PLACE` line | `missing_box_<i>` (smallest such `i`) |
| Two boxes overlap | `overlap_<i>_<j>` (`i < j`) |

If every check passes, the server replies `OK <L> <S>`.

## 7. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- Per-round wall-clock budget 30 s.
- Every bot runs at the same time on the same machine. **Each bot process is pinned to a single CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block.

## 8. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot):

```
>> alpha_bot
<< ROUND 1 5 3
<< BOX 0 3 2
<< BOX 1 2 4
<< BOX 2 1 3
>> PLACE 0 0 0 0
>> PLACE 1 3 0 0
>> PLACE 2 0 2 1
>> END
<< OK 4 9
<< END_ROUND 1
<< ROUND 2 ...
```

This round is the worked example from §1 (real rounds are larger; see §2 for the bounds).

## 9. Notes

- The bot may take any approach to compute its placements, including pre-computation. To use pre-`ROUND 1` time for precomputation, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then run the precomputation on a background thread while waiting for the first `ROUND` line. Precomputing before opening the TCP connection risks missing the registration window and forfeiting the whole tournament.
- The 30 s clock for each round starts only when that round's boxes have been sent.
- The order of `PLACE` lines doesn't matter.
- After `TOURNAMENT_END`, the bot may close its socket and exit.
