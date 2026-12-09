# ThinIce — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every game it is dealt, and tries to win as many as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full strategy.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The game

ThinIce is a two-player game on a rectangular rink of `W` columns and `H` rows. Row `0` is the north edge and row `H − 1` the south edge; column `0` is the west edge and column `W − 1` the east edge. Every cell is **ice**, **rock** or **open water**. At the start there is no open water.

Every ice cell has a **durability**: a whole number from 1 to 4, given separately for each cell. Rocks have no durability and never change.

Each player has one skater standing on an ice cell. The players are called **A** and **B**. **A moves first**, then the players alternate. Both skaters start on cells of durability 4.

### A move

A move is a direction: `N` (row − 1), `E` (column + 1), `S` (row + 1) or `W` (column − 1).

- The skater slides in that direction one cell at a time. It stops on the last cell before the next cell would be off the rink, a rock, open water, or the cell the other skater is on.
- **The skater must move at least one cell.** A direction in which the very next cell is off the rink, rock, open water or the other skater is not a legal move.
- **The cell the skater started on, and every cell it slid through, lose 1 durability.** The cell where the skater stops is not worn by this move.
- **A cell whose durability reaches 0 becomes open water**, permanently. Open water never turns back into ice.

### Winning

**A player who has no legal move on their turn loses the game.** Every move wears at least one cell, so every game ends.

A player also loses the game by sending an illegal or malformed move, by running out of time on their clock (§5), or by disconnecting.

### Worked example

A 5 × 3 rink. Digits are durabilities, `#` is rock, `A` and `B` are the skaters (each standing on a cell of durability 4):

```
row 0:  A21#3
row 1:  23112
row 2:  412B1
```

- A plays `E`: it slides from (row 0, col 0) through (0, 1) and stops on (0, 2), because (0, 3) is a rock. (0, 0) goes from 4 to 3 and (0, 1) from 2 to 1. (0, 2), where A stops, keeps its durability 1.
- B plays `N`: it slides from (2, 3) and stops on (1, 3), because (0, 3) is a rock. (2, 3) goes from 4 to 3.
- A plays `S`: it slides from (0, 2) through (1, 2) and stops on (2, 2) at the south edge. (0, 2) and (1, 2) each go from 1 to 0 and become open water.

Now (`~` is open water; A stands on a cell of durability 2, B on a cell of durability 1):

```
row 0:  31~#3
row 1:  23~B2
row 2:  41A31
```

- B can't play `N` (rock) or `W` ((1, 2) is water). It can play `S`, stopping on (2, 3) at the south edge, or `E`, stopping on (1, 4) at the east edge. Either way (1, 3) goes from 1 to 0 and becomes water.

## 2. Tournament structure

Round-robin: every bot plays one **matchup** against every other bot.

A matchup is played on **the same 5 boards** for every matchup. Each board is played twice, with the bots swapping sides (each bot plays A once and B once on every board): 10 games. The bot that wins more of the 10 games wins the matchup. If the games are tied 5–5, the bots play a **sudden-death pair**: one more board, played twice with sides swapped. If that pair is split as well, the matchup is a draw.

| Matchup result | Match points |
|---|---|
| Win | 3 |
| Draw | 1 |
| Loss | 0 |

**Standings:** total match points, then total games won, then total moves made over all games (more is better). Bots level on all three share the place.

Board bounds the bot can rely on:

- `13 ≤ W ≤ 17` and `9 ≤ H ≤ 11`, integers.
- Every ice cell's durability is 1, 2, 3 or 4. Both skaters start on cells of durability 4, and each has at least one legal move.

Several matchups run at the same time, but a bot only ever plays one game at a time. Between matchups a bot may wait some time with no messages. A bot that disconnects loses every game it has not finished, including all games of its remaining matchups.

## 3. Wire framing

- All messages in both directions are ASCII text, lines terminated by a single `\n` (LF, byte `0x0a`). **CRLF is invalid.**
- Every server message is a complete line ending in `\n`. Every bot message must be a complete line ending in `\n`.
- The server reads bot input with line buffering. Send each line as a complete byte sequence ending in `\n`.
- Lines have no leading or trailing whitespace beyond the single terminating `\n`.
- A bot line longer than 64 bytes is malformed.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any game and receives zero points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the allowance for precomputation (see §8) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `GAME` line announcing the first game.** Until you receive a `TURN` line, do not send anything.

## 5. Game protocol

The server starts each game with:

```
GAME <g> <W> <H> <side>
ROW <cells of row 0>
ROW <cells of row 1>
...
ROW <cells of row H-1>
```

- `<g>` is this bot's game number, counting from 1 over the whole tournament.
- `<W>` and `<H>` are the rink's width and height.
- `<side>` is `A` or `B`: the skater this bot controls in this game. A moves first.
- Each `ROW` line has exactly `W` characters, one per column from west to east: `1`, `2`, `3` or `4` for an ice cell of that durability, `#` for rock, `A` or `B` for a skater. The cells under both skaters have durability 4. There is no open water at the start.

**On each of your turns** the server sends:

```
TURN <opp_move> <ms_left>
```

- `<opp_move>` is the opponent's last move (`N`, `E`, `S` or `W`), or `-` if the opponent has not moved yet in this game (your first move as A).
- `<ms_left>` is the time left on your clock for this game, in whole milliseconds.

The server sends `TURN` only when you have at least one legal move. Reply with exactly one line:

```
MOVE <D>
```

where `<D>` is `N`, `E`, `S` or `W`, and the move must be legal. The server does not send the board again: apply both players' moves yourself to keep track of every cell's durability.

**Clock.** Each bot has **20 seconds per game**, counted like a chess clock: only the time from the server sending you `TURN` to the server receiving your `MOVE` line counts against your clock. Your clock does not run during the opponent's turn. If your clock reaches zero before your `MOVE` line arrives, you lose the game.

**End of game.** The game ends when the player to move has no legal move, or a player sends an illegal or malformed move, runs out of time or disconnects. The server then sends both bots:

```
RESULT <WIN|LOSS> <reason>
```

`<reason>` says how the losing player lost:

| reason | Meaning |
|---|---|
| `no_moves` | the loser had no legal move on their turn |
| `illegal` | the loser sent a malformed line or an illegal move |
| `timeout` | the loser's clock ran out |
| `disconnected` | the loser's connection closed |

After `RESULT` the next message is either the next `GAME` (possibly after a wait while other matchups finish) or, after the last game of the tournament:

```
TOURNAMENT_END
```

If a player is already disconnected when a game starts, that game ends at once: the connected bot receives `GAME`, its `ROW` lines and then `RESULT WIN disconnected`.

Send exactly one `MOVE` line in reply to each `TURN`, and nothing at any other time. The server discards lines that arrive before it sends `TURN`, but a line that arrives after it sends `TURN` is read as your reply to that `TURN`. Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection.

## 6. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- 20 seconds of thinking time per game (§5).
- Every bot runs at the same time on the same machine. **Each bot process is pinned to a single CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block. Waits between games can be long.

## 7. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot), playing B on the board from §1 (real boards are larger; see §2):

```
>> alpha_bot
<< GAME 1 5 3 B
<< ROW A21#3
<< ROW 23112
<< ROW 412B1
<< TURN E 20000
>> MOVE N
<< TURN S 19874
>> MOVE E
<< TURN W 19750
>> MOVE N
...
```

The game continues until one player has no legal move (or loses another way), and the server sends each bot a `RESULT` line, for example `<< RESULT LOSS no_moves`. Then:

```
<< GAME 2 5 3 A
...
<< TOURNAMENT_END
```

## 8. Notes

- The bot may take any approach to choose its moves, including precomputation and thinking during the opponent's turn. To use time before the first game, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window.
- Coordinates in this spec are (row, column).
- After `TOURNAMENT_END`, the bot may close its socket and exit.
