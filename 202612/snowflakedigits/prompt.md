# SnowflakeDigits — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every round it is dealt, and tries to score as many tournament points as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full solution that answers every target in every round.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The puzzle

Each round names one **digit** `d` (from `1` to `9`) and a list of **target** integers. For each target, the bot writes an arithmetic **expression** whose value is exactly that target, using no digit other than `d`.

An expression is built from:

- **literals**: one or more copies of `d` written together, such as `7`, `77` or `777` (when `d = 7`). A literal is read as an ordinary decimal number. Literals may use only the digit `d`.
- the binary operators `+` (add), `-` (subtract), `*` (multiply), `/` (divide) and `^` (power);
- parentheses `(` and `)`.

Nothing else is allowed: no spaces, no unary minus (`-7` and `7*-7` are invalid), no decimal point, no other symbols.

**Evaluation** follows the usual rules:

- `^` binds tightest and groups from the right: `2^3^2` is `2^(3^2)` = 512.
- `*` and `/` come next and group from the left: `8/2/2` is `(8/2)/2` = 2.
- `+` and `-` come last and group from the left: `7-7-7` is `(7-7)-7` = −7.
- Parentheses override all of this.

(The first two illustrations use several digits to show the grouping; real expressions use only `d`.)

Arithmetic is **exact rational arithmetic**: `/` gives an exact fraction (`7/77` is one eleventh), and intermediate values may be fractions, zero or negative. Only the value of the whole expression has to equal the target.

Limits (breaking any of them makes the expression invalid):

- **Division by zero** is invalid.
- **Powers:** the exponent must be an integer from `−64` to `64`. A negative exponent means the reciprocal: `7^(7-77/7)` is `7^(−4)` = 1/2401. `0^0` is 1; `0` to a negative power is a division by zero.
- **Size:** every value in the evaluation, including each literal and the result of each operation, written as a fraction in lowest terms, must have numerator and denominator at most `10^60` in absolute value.
- **Length:** an expression is at most 500 characters.

**The cost of an expression is the number of digit characters in it.** `77/7` costs 3; `(7+7)*7` costs 3; `777` costs 3.

A target whose expression is invalid, or whose value is not exactly the target, or that is not answered in time, costs a **penalty of 3 × the number of digits of the target** (a 9-digit target costs 27). A correct expression is charged its cost or the penalty, whichever is lower.

**The round score is the sum of the costs of all the targets in the round. Lower wins.**

### Worked example

`d = 3`, targets `27`, `30`, `10`, `2`:

| Target | Expression | Value | Cost |
|---|---|---|---|
| 27 | `3^3` | 27 | 2 |
| 30 | `33-3` | 30 | 3 |
| 10 | `(33-3)/3` | 10 | 4 |
| 2 | `3-3/3` | 2 | 3 |

Round score: 2 + 3 + 4 + 3 = 12.

These would all be invalid for `d = 3`, each costing that target the penalty: `30` (digit 0), `-3+33` (unary minus), `3.3`, `3(3)` (no operator between `3` and `(`), `3^(3/3/3)` (exponent 1/3 is not an integer), `3/(3-3)` (division by zero). A space is different: it makes the whole line malformed and the round `INVALID` (§6). Answering `27` with `3*3` is valid but has the wrong value, so it costs the penalty, 3 × 2 = 6.

## 2. Tournament structure

10 solo rounds played one after another. Every registered bot receives the same digit and targets in each round, sent in full at the start of that round. Bots are not told the digits or targets in advance.

Per-round bounds the bot can rely on:

- `1 ≤ d ≤ 9`.
- Every round has exactly 20 targets.
- Every target is a positive integer with 6 to 12 digits (from `100000` to `999999999999`).

### Per-round ranking

A round is **ranked** if it ends with `OK` (see §5): the bot answered in protocol and at least one of its expressions was correct. Ranked rounds are ordered by:

1. lower round score;
2. then lower **elapsed time**: the time from the server sending this bot the round's `ROUND` line to the server receiving the bot's last `EXPR` line of the round (or 30 s, if the round timed out).

Tournament points by rank:

| Rank | Points |
|---|---|
| 1st | 10 |
| 2nd | 7 |
| 3rd | 5 |
| 4th | 3 |
| 5th | 1 |
| 6th and below | 0 |

A round that ends with `INVALID` scores 0 points.

### Tournament standings

Total tournament points over all 10 rounds, descending. Ties are broken by the number of 1st-place finishes, then by total elapsed time over the rounds in which the bot scored points (lower wins).

## 3. Wire framing

- All messages in both directions are ASCII text, lines terminated by a single `\n` (LF, byte `0x0a`). **CRLF is invalid.**
- Every server message is a complete line ending in `\n`. Every bot message must be a complete line ending in `\n`.
- The server reads bot input with line buffering. Send each line as a complete byte sequence ending in `\n`.
- Lines have no leading or trailing whitespace beyond the single terminating `\n`.
- A bot line longer than 512 bytes, not counting the terminating `\n`, is malformed.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any round and receives zero tournament points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the allowance for pre-`ROUND 1` precomputation (see §9) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `ROUND` line announcing the first round.** Until you receive `ROUND`, do not send anything. Any heavy precomputation should run here (after steps 1–3), on a background thread while the main thread blocks on the socket read.

## 5. Round protocol

The server sends the whole round at once:

```
ROUND <round_num> <d> <n>
TARGET 0 <target>
TARGET 1 <target>
...
TARGET <n-1> <target>
```

- `<round_num>` is the round number, `1..10`. `<d>` is the round's digit. `<n>` is the number of targets (always 20).
- Exactly `n` `TARGET` lines follow, for targets `0..n−1` in order. Each target is a decimal integer.

The bot answers with exactly `n` lines, one per target, in target order `0..n−1`:

```
EXPR <round_num> <i> <expression>
```

`<round_num>` is the current round number, `<i>` is the target number, and `<expression>` is the bot's expression for target `i` (as in §1: no spaces). Numbers are decimal integers with no sign and no leading zeros (`0` itself is fine), separated by single spaces.

Every target needs a line, in order. An expression that is invalid or has the wrong value does not end the round: that target costs the penalty and the bot goes on to the next target.

The bot answers **once** per round. After the `n`-th `EXPR` line the server scores the round and replies with one line:

| Reply | Meaning |
|---|---|
| `OK <score>` | the round is ranked; `<score>` is its round score (penalties included) |
| `INVALID <reason>` | the round scores 0 points (see §6) |

If 30 seconds pass before all `n` lines have arrived, the server stops reading the round. Every target not yet answered costs the penalty, and the server replies `OK <score>` if at least one of the answered expressions is correct, or `INVALID` otherwise. If the round becomes invalid before all `n` lines arrive (e.g. a malformed line), the server sends `INVALID <reason>` at that point.

Then, once every bot has finished the round, the server sends:

```
END_ROUND <round_num>
```

**After `OK` or `INVALID`, send nothing until the next `ROUND` line.** An `EXPR` line naming an earlier round that arrives before the first `EXPR` line of the current round's answer is discarded and does not count; up to 20 such lines are discarded per round, and a 21st makes the round `INVALID malformed_line`. Any other line sent after `OK` or `INVALID` may be read as part of the next round's answer and make that round invalid. An `INVALID` round only forfeits that round's points; the bot is expected to play the next round normally.

The bot has **30 seconds wall-clock per round**, from the moment the server sends the `ROUND` line to the moment the server receives the bot's `n`-th `EXPR` line. Receiving the targets and sending the answers count against this budget. Lines that arrive after the 30 seconds do not count.

`END_ROUND` is sent once every bot has finished the round, so it can arrive up to about 35 seconds after `OK` or `INVALID`. Wait for the next `ROUND` line.

After round 10 the server sends:

```
TOURNAMENT_END
```

Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection.

## 6. Validation

**Round-level** (the round ends with `INVALID <reason>` and scores 0 points):

| Trigger | INVALID reason |
|---|---|
| No `EXPR` line of the current round has arrived within 30 s of the `ROUND` line | `timeout` |
| A line that is not exactly `EXPR <round_num> <i> <expression>` as specified in §5 (the expression must be one or more printable ASCII characters other than space, so a space inside an expression makes the line malformed), a line naming a round other than the current one (except a discarded late line, see §5, up to 20 per round), or a line longer than 512 bytes | `malformed_line` |
| A well-formed line whose `<i>` is not the next target number in order | `wrong_index` |
| All lines arrived (or the 30 s ran out) and no expression was correct | `no_correct_expression` |
| The bot closed its connection | `disconnected` |

`malformed_line` and `wrong_index` are reported at the first offending line, as soon as it arrives. A bot that closes its connection plays no further rounds.

**Target-level** (that target costs the penalty, 3 × its number of digits; the round goes on): the expression uses a printable character other than a digit, `+ - * / ^ ( )`; uses a digit other than `d`; is not a well-formed expression under the rules of §1; divides by zero; has an exponent that is not an integer from −64 to 64; has a value whose numerator or denominator exceeds `10^60` in absolute value at any step; is longer than 500 characters; or evaluates to a value other than the target. A target left unanswered when the 30 s run out also costs the penalty.

## 7. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- Per-round wall-clock budget 30 s.
- Every bot runs at the same time on the same machine. **Each bot process is pinned to its own CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block.

## 8. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot). To keep it short, the round has 4 small targets, the worked example from §1; real rounds have 20 targets within the bounds in §2.

```
>> alpha_bot
<< ROUND 1 3 4
<< TARGET 0 27
<< TARGET 1 30
<< TARGET 2 10
<< TARGET 3 2
>> EXPR 1 0 3^3
>> EXPR 1 1 33-3
>> EXPR 1 2 (33-3)/3
>> EXPR 1 3 3-3/3
<< OK 12
<< END_ROUND 1
<< ROUND 2 ...
```

## 9. Notes

- The bot may take any approach, including pre-computation. To use pre-`ROUND 1` time for precomputation, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then run the precomputation on a background thread while waiting for the first `ROUND` line. Precomputing before opening the TCP connection risks missing the registration window and forfeiting the whole tournament.
- The digit `d` is announced only when each round starts.
- The 30 s clock for each round starts when that round's `ROUND` line is sent.
- After `TOURNAMENT_END`, the bot may close its socket and exit.
