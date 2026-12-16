# WhiteoutRows — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every game it is dealt, and tries to win as many as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full strategy.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The game

WhiteoutRows is four-in-a-row with gravity, played in a whiteout. The board has `W` columns and `H` rows. Column `0` is the left edge and column `W − 1` the right edge; **row `0` is the bottom row** and row `H − 1` the top row. The board starts empty.

The players are called **A** and **B**. **A moves first**, then the players alternate.

### A move

A move drops one of your pieces into a column. The piece falls to the lowest empty cell of that column. A column whose top cell (row `H − 1`) is occupied is **full**.

### The whiteout

You always know where your own pieces are. You learn the opponent's moves **one turn late**: at the start of each of your turns the server tells you the column of the opponent's move *before* its latest one. So on every turn you know all of the opponent's moves except the one it has just made.

You also learn about the board from your own drops:

- When your piece lands in row `r` of column `c`, every cell of column `c` below row `r` is occupied. Any of those cells that isn't yours holds an opponent piece.
- If you drop into a full column, the server answers `FULL` instead of placing your piece, and you must drop again in another column (same turn, your clock keeps running). That tells you every cell of the column is occupied.

You are not told about the opponent's attempts to drop into full columns.

Pieces fall in order, so replaying your own moves and the revealed opponent moves in the order they were made gives the exact cell of every revealed opponent piece. The only opponent piece you don't know is the one from its latest move.

### Winning

**The first player to have 4 of their own pieces in a row — horizontally, vertically or diagonally — wins.** This is checked after each drop that lands, for the player who dropped. It counts whether or not the other player could see the pieces. If a drop fills the last empty cell of the board without making a four, the game is a **draw**.

A player also loses by sending a malformed or illegal line (§5), by running out of time on their clock (§5), or by disconnecting.

### Worked example

A board 7 columns wide (real boards are larger, see §2). Cells are written (row, column).

1. A's turn 1: told `-` (B hasn't moved). A drops in column 3: lands in row 0.
2. B's turn 1: told `-` (A's only move is its latest, so it's hidden). B drops in column 3: lands in row 1. B now knows (0, 3) holds an A piece, because it is occupied and isn't B's.
3. A's turn 2: told `-` (B's only move is hidden). A drops in column 2: lands in row 0.
4. B's turn 2: told `3` (A's first move). B drops in column 4: lands in row 0.
5. A's turn 3: told `3` (B's first move, so (1, 3) is B's). A doesn't know where B's second piece went.
   - If A drops in column 4, it lands in row 1, not row 0. Since (0, 4) isn't A's, B's hidden piece must be there.
   - If A drops in column 1 instead, it lands in row 0, and A learns only that B's hidden piece is not in column 1.
6. B's turn 3: told `2` (A's second move). A's third move is hidden.

Board after step 5 if A dropped in column 4 (row 0 at the bottom; `A`, `B`, `.` empty):

```
row 1:  ...BA..
row 0:  ..AAB..
```

## 2. Tournament structure

Round-robin: every bot plays one **matchup** against every other bot.

A matchup is played on **3 board sizes**, the same for every matchup. Each is played twice, with the bots swapping sides (each bot plays A once and B once on every size): 6 games. A drawn game counts as a win for neither bot. The bot that wins more of the 6 games wins the matchup. If the bots have won the same number of games, they play a **sudden-death pair** on a 4th board size, again once as A and once as B. If they are still level after that, the matchup is a draw.

| Matchup result | Match points |
|---|---|
| Win | 3 |
| Draw | 1 |
| Loss | 0 |

**Standings:** total match points, then total games won (sudden-death games included), then the total number of your own pieces dropped in the games you won by making a four, where every game you won any other way (opponent illegal, timed out or disconnected) counts as `W × H` pieces (fewer is better). Bots level on all three share the place.

Board bounds the bot can rely on:

- `8 ≤ W ≤ 11` and `6 ≤ H ≤ 8`, integers, and `W > H`.

There is no randomness: every game is decided by the two bots' moves.

Several matchups run at the same time, but a bot only ever plays one game at a time. Between matchups a bot may wait some time with no messages. A bot that disconnects loses every game it has not finished, including all games of its remaining matchups.

## 3. Wire framing

- All messages in both directions are ASCII text, lines terminated by a single `\n` (LF, byte `0x0a`). **CRLF is invalid.**
- Every server message is a complete line ending in `\n`. Every bot message must be a complete line ending in `\n`.
- The server reads bot input with line buffering. Send each line as a complete byte sequence ending in `\n`.
- Lines have no leading or trailing whitespace beyond the single terminating `\n`.
- A bot line longer than 64 bytes, not counting the `\n`, is malformed.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any game and receives zero points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3.** Time after the handshake and before your first `TURN` doesn't count against any clock (see §8), but the handshake itself must finish inside the window.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `GAME` line announcing the first game.** Until you receive a `TURN` line, do not send anything.

## 5. Game protocol

The server starts each game with:

```
GAME <g> <W> <H> <side>
```

- `<g>` is this bot's game number, counting from 1 over the whole tournament.
- `<W>` and `<H>` are the board's width (columns) and height (rows). The board is empty.
- `<side>` is `A` or `B`: the side this bot plays in this game. A moves first.

**On each of your turns** the server sends:

```
TURN <c> <ms_left>
```

- `<c>` is the column of the opponent's move before its latest one, or `-` if the opponent has made fewer than two moves in this game. (A sees `-` on its first two turns, B on its first turn.) The opponent always makes exactly one move between two of your turns.
- `<ms_left>` is the time left on your clock for this game, in whole milliseconds.

Reply with:

```
DROP <c>
```

where `<c>` is a column number from `0` to `W − 1`, written in decimal without leading zeros. The server answers with one line:

- `LANDED <r>`: your piece landed in row `<r>`. Your turn is over.
- `FULL`: the column is full and nothing was placed. Your turn continues: send another `DROP` line. The clock keeps running.

A line that isn't exactly `DROP <c>` as above, a column outside `0` to `W − 1`, or a column the server has already answered `FULL` to you in this game is **illegal**, and you lose the game. When it is your turn, at least one column is not full.

**Clock.** Each bot has **20 seconds per game**, counted like a chess clock: only the time from the server sending you `TURN` to the server receiving the `DROP` line that lands counts against your clock, including any `FULL` answers in between. Your clock does not run during the opponent's turn. If your clock reaches zero before that line arrives, you lose the game. After a timeout the server waits up to 5 seconds for the late line, so the opponent may see a short pause before `RESULT`.

**End of game.** The game ends when a drop makes a four, a drop fills the board, or a player sends an illegal line, runs out of time or disconnects. If the game ended on your drop, you first receive its `LANDED` line. Then the server sends both bots:

```
RESULT <WIN|LOSS|DRAW> <reason>
ROW 0 <cells of row 0>
ROW 1 <cells of row 1>
...
ROW <H-1> <cells of row H-1>
```

`<reason>`:

| reason | Meaning |
|---|---|
| `four` | the winner made 4 in a row |
| `full` | the board filled up with no four (`DRAW`) |
| `illegal` | the loser sent a malformed or illegal line |
| `timeout` | the loser's clock ran out |
| `disconnected` | the loser's connection closed |

The `ROW` lines reveal the whole final board, bottom row first. Each has exactly `W` characters, one per column from left to right: `A` or `B` for a piece of that side, `.` for an empty cell. They are always sent, `H` of them, after every `RESULT`.

After the `ROW` lines the next message is either the next `GAME` (possibly after a wait while other matchups finish) or, after the last game of the tournament:

```
TOURNAMENT_END
```

If a player is already disconnected when a game starts, that game ends at once: the connected bot receives `GAME`, then `RESULT WIN disconnected` and the `ROW` lines of an empty board. If a disconnection is only noticed during a game, the game ends then, and the `ROW` lines show the board at that moment.

Send `DROP` lines only after a `TURN` line or a `FULL` line, one at a time, waiting for the answer to each, and nothing at any other time. Lines left over when your turn ends are discarded before your next `TURN`. Within a turn, any line already received but not yet read when the server needs your next `DROP` is read as that `DROP`. Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection.

## 6. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- 20 seconds of thinking time per game (§5).
- Every bot runs at the same time on the same machine. **Each bot process is pinned to its own CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block. Waits between games can be long.
- Keep reading your socket. A bot that stops reading while the server is sending to it is treated as disconnected.

## 7. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot), playing B on a small board (real boards are larger; see §2). It follows the worked example in §1, with A then dropping in column 4 on its third turn:

```
>> alpha_bot
<< GAME 1 7 6 B
<< TURN - 20000
>> DROP 3
<< LANDED 1
<< TURN 3 19950
>> DROP 4
<< LANDED 0
<< TURN 2 19890
>> DROP 4
<< LANDED 2
...
```

On its third turn B drops in column 4 and lands in row 2: (0, 4) is its own, so (1, 4) holds A's hidden third piece.

A turn with a full column looks like this:

```
<< TURN 5 18230
>> DROP 2
<< FULL
>> DROP 6
<< LANDED 4
```

A game ends with, for example (a different, short game on a 7 × 6 board, which A won with a vertical four in column 2):

```
<< RESULT LOSS four
<< ROW 0 .BAB..B
<< ROW 1 ..A....
<< ROW 2 ..A....
<< ROW 3 ..A....
<< ROW 4 .......
<< ROW 5 .......
<< GAME 2 7 6 A
...
<< TOURNAMENT_END
```

## 8. Notes

- The bot may take any approach to choose its moves, including precomputation and thinking during the opponent's turn. To use time before the first game, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window.
- Coordinates in this spec are (row, column).
- After `TOURNAMENT_END`, the bot may close its socket and exit.
