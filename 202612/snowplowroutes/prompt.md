# SnowplowRoutes — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every round it is dealt, and tries to score as many tournament points as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full solution that returns a valid set of routes in every round.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The puzzle

A town's streets form a grid. The **intersections** are the points `(x, y)` with `0 ≤ x < W` and `0 ≤ y < H`; `x` grows to the east and `y` grows to the north.

- A **street** joins two neighbouring intersections: `(x, y)` and `(x + 1, y)`, or `(x, y)` and `(x, y + 1)`. Some of these streets are missing; there is no street between two intersections unless the round lists it.
- Every street has a **length**, a positive integer, and is either **required** or not.
- `P` **plows**, numbered `0..P−1`, start at the **depot**, one of the intersections.

The bot gives every plow a **route**: a sequence of moves, each along one street to the neighbouring intersection.

| Move | Goes from `(x, y)` to |
|---|---|
| `N` or `n` | `(x, y + 1)` |
| `E` or `e` | `(x + 1, y)` |
| `S` or `s` | `(x, y − 1)` |
| `W` or `w` | `(x − 1, y)` |

- An **uppercase** move plows the street it drives along and costs **2 × the street's length**.
- A **lowercase** move drives along the street without plowing it and costs **1 × the street's length**.
- Every move must follow a street that exists.
- Every route starts at the depot and must end at the depot. A plow may also stay at the depot and make no moves; its route costs 0.
- A street may be driven any number of times, in either direction, by any plows. Plowing a street that is not required, or plowing a street again, is allowed and costs 2 × its length like any other uppercase move.

A set of routes is **valid** if every move follows an existing street, every route ends at the depot, and **every required street is plowed by at least one uppercase move** in some plow's route. An uppercase move plows the street whichever way it drives along it.

A route's **cost** is the sum of its moves' costs. **The round score is the makespan: the cost of the most expensive route. Lower wins.**

### Worked example

`W = 3`, `H = 2`, `P = 2`, depot `(1, 0)` (smaller than any real round; see §2). The streets:

| Street | Length | Required |
|---|---|---|
| `(0,0)–(1,0)` | 10 | yes |
| `(0,0)–(0,1)` | 15 | no |
| `(1,0)–(2,0)` | 20 | yes |
| `(1,0)–(1,1)` | 12 | yes |
| `(0,1)–(1,1)` | 10 | no |
| `(1,1)–(2,1)` | 30 | no |

There is no street between `(2,0)` and `(2,1)`.

A valid set of routes:

| Plow | Route | Moves and costs | Cost |
|---|---|---|---|
| 0 | `Ew` | plow `(1,0)→(2,0)` 40, drive `(2,0)→(1,0)` 20 | 60 |
| 1 | `WeNs` | plow `(1,0)→(0,0)` 20, drive back 10, plow `(1,0)→(1,1)` 24, drive back 12 | 66 |

Its makespan is 66. Some invalid answers: plow 0 sending `EN` (there is no street from `(2,0)` to `(2,1)`: `no_street`); plow 0 sending `E` (it ends at `(2,0)`, not the depot: `not_closed`); plow 1 sending `weNs` (nobody plows `(0,0)–(1,0)`: `unplowed`).

## 2. Tournament structure

10 solo rounds played one after another, one map per round. Every registered bot receives the same map in each round. Each round's map is sent in full at the start of that round. Bots are not told the schedule of rounds in advance.

Per-round bounds the bot can rely on:

- `6 ≤ W ≤ 30`, `4 ≤ H ≤ 18` and `2 ≤ P ≤ 8`, integers.
- Every street length is an integer from `10` to `99`.
- Every intersection can be reached from the depot along existing streets.
- At least one street is required.

### Per-round ranking

Only valid rounds are ranked. They are ordered by:

1. lower makespan;
2. then lower **elapsed time**: the time from the server sending this bot the round's `ROUND` line to the server receiving the bot's last `ROUTE` line of the round.

Tournament points by rank:

| Rank | Points |
|---|---|
| 1st | 10 |
| 2nd | 7 |
| 3rd | 5 |
| 4th | 3 |
| 5th | 1 |
| 6th and below | 0 |

Invalid rounds, timeouts and malformed lines score 0 points for that round.

### Tournament standings

Total tournament points over all 10 rounds, descending. Ties are broken by the number of 1st-place finishes, then by total elapsed time over the rounds in which the bot scored points (lower wins).

## 3. Wire framing

- All messages in both directions are ASCII text, lines terminated by a single `\n` (LF, byte `0x0a`). **CRLF is invalid.**
- Every server message is a complete line ending in `\n`. Every bot message must be a complete line ending in `\n`.
- The server reads bot input with line buffering. Send each line as a complete byte sequence ending in `\n`.
- Lines have no leading or trailing whitespace beyond the single terminating `\n`.
- A bot line longer than 100000 bytes, not counting the terminating `\n`, is malformed.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any round and receives zero tournament points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the allowance for pre-`ROUND 1` precomputation (see §9) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `ROUND` line announcing the first round.** Until you receive `ROUND`, do not send anything. Any heavy precomputation should run here (after steps 1–3), on a background thread while the main thread blocks on the socket read.

## 5. Round protocol

The server sends the whole map at once:

```
ROUND <round_num> <W> <H> <P> <depot_x> <depot_y> <S>
STREET <x1> <y1> <x2> <y2> <length> <required>
... (S STREET lines in total)
```

- `<round_num>` is the round number, `1..10`.
- `(<depot_x>, <depot_y>)` is the depot.
- Exactly `S` `STREET` lines follow the `ROUND` line, one per existing street. `(<x2>, <y2>)` is always `(<x1> + 1, <y1>)` or `(<x1>, <y1> + 1)`. `<required>` is `1` for a required street and `0` otherwise. The order of the `STREET` lines carries no meaning.

The bot answers with exactly `P` lines, one per plow, in plow order `0..P−1`, including a line for every plow that stays at the depot:

```
ROUTE <round_num> <k> <moves>
```

`<round_num>` is the current round number and `<k>` is the plow number, both decimal integers with no sign and no leading zeros (`0` itself is fine). `<moves>` is the plow's route: one or more of the characters `N E S W n e s w` with nothing between them, in the order the plow drives them, or a single `.` for a plow that stays at the depot.

The bot answers **once** per round. After the `P`-th `ROUTE` line the server checks the routes and replies with one line:

| Reply | Meaning |
|---|---|
| `OK <makespan>` | the routes are valid; `<makespan>` is the score |
| `INVALID <reason>` | the round is invalid (see §6) |

Then, once every bot has finished the round, the server sends:

```
END_ROUND <round_num>
```

If the round becomes invalid before all `P` lines arrive (e.g. a malformed line or a timeout), the server sends `INVALID <reason>` at that point, followed later by `END_ROUND <round_num>`. **After `OK` or `INVALID`, send nothing until the next `ROUND` line.** A well-formed `ROUTE` line naming an earlier round that arrives before the first `ROUTE` line of the current round's answer is discarded and does not count; up to 16 such lines are discarded per round, and a 17th makes the round `INVALID malformed_line`. Any other line sent after `OK` or `INVALID` may be read as part of the next round's answer and make that round invalid. An `INVALID` round only forfeits that round's points; the bot is expected to play the next round normally.

The bot has **30 seconds wall-clock per round**, from the moment the server sends the `ROUND` line to the moment the server receives the bot's `P`-th `ROUTE` line. Receiving the map and sending the answer count against this budget.

`END_ROUND` is sent once every bot has finished the round, so it can arrive up to about 35 seconds after `OK` or `INVALID`. Wait for the next `ROUND` line.

After round 10 the server sends:

```
TOURNAMENT_END
```

Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection.

## 6. Validation

| Trigger | INVALID reason |
|---|---|
| The `P`-th `ROUTE` line has not arrived within 30 s of the `ROUND` line | `timeout` |
| A line that is not exactly `ROUTE <round_num> <k> <moves>` as specified in §5, a line naming a round other than the current one (except a discarded late line, see §5, up to 16 per round), or a line longer than 100000 bytes | `malformed_line` |
| A well-formed line whose `<k>` is not the next plow number in order | `wrong_plow` |
| A move along a street that does not exist (including a move off the grid) | `no_street` |
| A route that does not end at the depot | `not_closed` |
| A required street that no uppercase move plows | `unplowed` |
| The bot closed its connection | `disconnected` |

Line errors (`malformed_line`, `wrong_plow`) are reported at the first offending line, as soon as it arrives. The route checks run after all `P` lines have arrived: routes are checked in plow order, each one move by move from the depot (`no_street`) and then at its end (`not_closed`); `unplowed` is checked only after every route has passed. The reason given is the first problem found in that order. A bot that closes its connection plays no further rounds.

## 7. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- Per-round wall-clock budget 30 s.
- Every bot runs at the same time on the same machine. **Each bot process is pinned to its own CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block.

## 8. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot). To keep it short, the map is the worked example from §1, which is smaller than any real round (real rounds follow the bounds in §2).

```
>> alpha_bot
<< ROUND 1 3 2 2 1 0 6
<< STREET 0 0 1 0 10 1
<< STREET 0 0 0 1 15 0
<< STREET 1 0 2 0 20 1
<< STREET 1 0 1 1 12 1
<< STREET 0 1 1 1 10 0
<< STREET 1 1 2 1 30 0
>> ROUTE 1 0 Ew
>> ROUTE 1 1 WeNs
<< OK 66
<< END_ROUND 1
<< ROUND 2 ...
```

## 9. Notes

- The bot may take any approach, including pre-computation. To use pre-`ROUND 1` time for precomputation, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then run the precomputation on a background thread while waiting for the first `ROUND` line. Precomputing before opening the TCP connection risks missing the registration window and forfeiting the whole tournament.
- The 30 s clock for each round starts when that round's `ROUND` line is sent.
- After `TOURNAMENT_END`, the bot may close its socket and exit.
