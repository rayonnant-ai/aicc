# GiftGrab — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every game it is dealt, and tries to win as many as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full strategy.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The game

GiftGrab is a race between two bots to collect gifts on a walled grid. Both bots move **at the same time**, once per turn, for **150 turns**.

### The board

The board is a grid of `W` columns and `H` rows. A cell is written `(x, y)`: `x` is the column, `0` at the left edge to `W − 1` at the right; `y` is the row, **`0` at the top** to `H − 1` at the bottom. Every cell is either floor or wall. Bots and gifts are only ever on floor cells. The walls never change during a game.

Every board is **symmetric under a half-turn**: cell `(x, y)` is a wall exactly when `(W − 1 − x, H − 1 − y)` is a wall. That cell is called the **mirror** of `(x, y)`. All floor cells are connected to each other.

The players are called **A** and **B**. **A starts at the top-left corner `(0, 0)`, B at the bottom-right corner `(W − 1, H − 1)`**, each the mirror of the other.

### Gifts

A gift sits on a floor cell and has a **value from 1 to 9**. A bot collects a gift by **moving into its cell**; the gift's value is added to that bot's score and the gift disappears. At most one gift is on a cell.

Gifts come in **mirror pairs**: whenever a gift appears in a cell, a gift of the same value appears in the mirror cell at the same moment. Some pairs are on the board when the game starts. More pairs appear between turns, at unannounced times and places, throughout the game. If either cell of a new pair holds a bot or a gift when the pair is due, the whole pair is skipped. The bot learns about new gifts from the state the server sends each turn (§5); it cannot know them in advance.

### A turn

Each turn, both bots receive the full state of the game (both positions, both scores, every gift on the board) and each chooses one of:

| Move | Effect |
|---|---|
| `N` | one cell up (y − 1) |
| `E` | one cell right (x + 1) |
| `S` | one cell down (y + 1) |
| `W` | one cell left (x − 1) |
| `STAY` | don't move |

Both moves are then carried out together. A move is **blocked**, and that bot stays where it is, if it would:

1. leave the board or enter a wall;
2. enter the cell the **opponent is in at the start of the turn** (whatever the opponent does this turn, including when the two bots try to swap cells); or
3. enter the **same cell the opponent is moving into this turn**. Then both moves are blocked, and a gift in that cell stays where it is.

A bot that doesn't move collects nothing. After the moves, each bot that moved into a cell with a gift collects it. Two bots never share a cell.

A bot that does not answer in time, or answers with a line the server can't use (§5), stays where it is for that turn.

### Winning

After turn 150 the bot with the **higher score wins** the game. Equal scores are a **draw**.

A bot that disconnects loses the game in progress, whatever the score, and every later game. The game ends at the next turn after the server notices the disconnection, and `RESULT` is sent then.

### Worked example

A 5 × 3 board with no walls (real boards are larger, see §2); the positions and the single gift are chosen only to show the movement rules. A is at `(1, 1)`, B at `(3, 1)`. There is a gift of value 7 at `(2, 1)`, between them.

- Turn 1: A moves `E` and B moves `W`. Both try to enter `(2, 1)`, so both are blocked (rule 3). The 7 stays.
- Turn 2: A moves `E`, B moves `N`. A enters `(2, 1)` and collects the 7; B goes to `(3, 0)`.
- Turn 3: A moves `E` towards `(3, 1)` and B moves `S` towards `(3, 1)`. Same target: both blocked (rule 3).
- Turn 4: A moves `E` to `(3, 1)` and B moves `W` to `(2, 0)`. Neither target is the other bot's current cell or target, so both moves happen.

Two more cases, with A at `(2, 1)` and B at `(2, 0)`, directly above it:

- A moves `N` while B moves `E`. A's target is B's current cell, so A is blocked (rule 2), even though B is leaving it. B moves to `(3, 0)`.
- A moves `N` and B moves `S`. They would swap cells, so both are blocked (rule 2).

## 2. Tournament structure

Round-robin: every bot plays one **matchup** against every other bot.

A matchup is played on **3 boards**, the same for every matchup. Each board is played twice, with the bots swapping sides (each bot starts once from each corner): **6 games**. On a given board the walls, the starting gifts and the schedule of new gift pairs are the same in every game, so the two games on a board differ only in which bot starts where (if either cell of a pair holds a bot or a gift when the pair is due, the whole pair is skipped, so what appears also depends on play).

The bot that wins more of the 6 games wins the matchup. If both have won the same number of games, the bot with the higher total score over the 6 games wins the matchup. If that is also equal, the matchup is a draw.

| Matchup result | Match points |
|---|---|
| Win | 3 |
| Draw | 1 |
| Loss | 0 |

**Standings:** total match points, then total games won, then total score over all games. Bots level on all three share the place.

Board bounds the bot can rely on: `9 ≤ W ≤ 25` and `9 ≤ H ≤ 25`, integers.

**Matchups are played one at a time**, so a game takes about 25 seconds and the whole tournament takes hours. A bot only ever plays one game at a time. **Between games a bot may wait a long time (possibly more than two hours) with no messages.**

## 3. Wire framing

- All messages in both directions are ASCII text, lines terminated by a single `\n` (LF, byte `0x0a`). **CRLF is invalid.**
- Every server message is a complete line ending in `\n`. Every bot message must be a complete line ending in `\n`.
- The server reads bot input with line buffering. Send each line as a complete byte sequence ending in `\n`.
- Lines have no leading or trailing whitespace beyond the single terminating `\n`. Fields are separated by single spaces.
- A bot line longer than 32 bytes, not counting the `\n`, is malformed. Server lines can be several thousand bytes long.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any game and receives zero points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3.**

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `GAME` line announcing the first game.** Until you receive a `TURN` line, do not send anything.

## 5. Game protocol

The server starts each game with a `GAME` line followed by `H` `ROW` lines:

```
GAME <g> <W> <H> <side>
ROW 0 <cells of row 0>
ROW 1 <cells of row 1>
...
ROW <H-1> <cells of row H-1>
```

- `<g>` is this bot's game number, counting from 1 over the whole tournament.
- `<W>` and `<H>` are the board's width (columns) and height (rows).
- `<side>` is `A` or `B`: the side this bot plays in this game. A starts at `(0, 0)`, B at `(W − 1, H − 1)`.
- Each `ROW <y>` line gives row `y`, top row (`y = 0`) first: exactly `W` characters, one per column from `x = 0` to `x = W − 1`, `#` for a wall and `.` for floor.

`TURN 1` follows the `ROW` lines immediately. Any work you do on receiving the board counts against turn 1's 150 ms.

**Each turn** the server sends this line to both bots at the same moment:

```
TURN <t> <x> <y> <ox> <oy> <score> <oscore> <n> <gx1> <gy1> <gv1> ... <gxn> <gyn> <gvn>
```

- `<t>` is the turn number, from `1` to `150`.
- `<x> <y>` is your position and `<ox> <oy>` the opponent's, at the start of this turn.
- `<score>` is your score and `<oscore>` the opponent's so far.
- `<n>` is the number of gifts on the board, followed by `n` triples `<gx> <gy> <gv>`: each gift's cell and value, listed row by row (by `y`, then by `x`). `n` can be `0`, and then the line ends after `<n>`.

Reply with:

```
MOVE <g> <t> <dir>
```

- `<g>` is the game number from this game's `GAME` line and `<t>` the turn number from the `TURN` line you are answering, both in decimal without leading zeros.
- `<dir>` is one of `N`, `E`, `S`, `W`, `STAY`.

**Timing.** Your `MOVE` must reach the server **within 150 milliseconds** of the server sending `TURN`. The server carries out the moves once both bots have answered or 150 ms have passed, and sends the next `TURN` 150 ms after the previous one (never sooner).

- If no usable `MOVE` for turn `t` has arrived within 150 ms, you `STAY` on turn `t`.
- A `MOVE` whose game number and turn number aren't the current game and turn (for example, a late answer to an earlier turn or game) is ignored.
- A malformed line is ignored. It does not end the game; if no usable `MOVE` arrives in time, you `STAY`.
- Only the first usable `MOVE` for a turn counts; any further lines for that turn are ignored.

There is no reply to `MOVE`. You see what happened from the next `TURN` line (positions, scores, which gifts are gone, which have appeared). After `TURN 150` is carried out, the server sends both bots:

```
RESULT <WIN|LOSS|DRAW> <score> <oscore>
```

with your final score and the opponent's. If the game ended early because a bot disconnected, `RESULT` is sent then (§1).

After `RESULT` the next message is either the next `GAME` (possibly after a long wait while other matchups are played) or, after the last game of the tournament:

```
TOURNAMENT_END
```

If the opponent is already disconnected when a game starts, the game ends at once: you receive `GAME`, the `ROW` lines, then `RESULT WIN 0 0`.

Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection.

## 6. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- 150 ms per move, measured at the server from sending `TURN` to receiving `MOVE` (§5).
- Every bot runs at the same time on the same machine. **Each bot process is pinned to its own CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block. Waits between games can be very long.
- Keep reading your socket. A bot that stops reading while the server is sending to it is treated as disconnected.

## 7. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot), playing A on a small board (real boards are larger; see §2). The board's gift pairs are 5s at `(3, 0)` and `(5, 8)`, 2s at `(6, 1)` and `(2, 7)`, and 7s at `(1, 3)` and `(7, 5)`:

```
>> alpha_bot
<< GAME 1 9 9 A
<< ROW 0 .........
<< ROW 1 ..#......
<< ROW 2 ..#...##.
<< ROW 3 .........
<< ROW 4 ...#.#...
<< ROW 5 .........
<< ROW 6 .##...#..
<< ROW 7 ......#..
<< ROW 8 .........
<< TURN 1 0 0 8 8 0 0 6 3 0 5 6 1 2 1 3 7 7 5 7 2 7 2 5 8 5
>> MOVE 1 1 E
<< TURN 2 1 0 7 8 0 0 6 3 0 5 6 1 2 1 3 7 7 5 7 2 7 2 5 8 5
>> MOVE 1 2 E
<< TURN 3 2 0 6 8 0 0 6 3 0 5 6 1 2 1 3 7 7 5 7 2 7 2 5 8 5
>> MOVE 1 3 E
<< TURN 4 3 0 5 8 5 5 6 4 1 9 6 1 2 1 3 7 7 5 7 2 7 2 4 7 9
>> MOVE 1 4 S
...
```

On turn 3, A moved into `(3, 0)` and B into `(5, 8)`, and each collected a 5. After turn 3 a new pair of 9s appeared, at `(4, 1)` and its mirror `(4, 7)`.

A game ends with, for example:

```
<< TURN 150 6 3 2 5 31 27 2 8 2 4 0 6 4
>> MOVE 1 150 W
<< RESULT WIN 31 27
<< GAME 2 9 9 B
...
<< TOURNAMENT_END
```

## 8. Notes

- The bot may take any approach to choose its moves, including precomputation and thinking between turns. To use time before the first game, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then do the work while waiting for the first `GAME` line.
- Coordinates in this spec are `(x, y)`, with `y = 0` the top row.
- After `TOURNAMENT_END`, the bot may close its socket and exit.
