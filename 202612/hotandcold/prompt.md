# HotAndCold — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every round it is dealt, and tries to score as many tournament points as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full solution that finds every gift in every field.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The puzzle

A **field** is a grid of `W × H` cells. Cell coordinates are integers `(x, y)` with `0 ≤ x < W` and `0 ≤ y < H`. `K` gifts are hidden in the field, each in a different cell. The bot doesn't see them.

The bot finds gifts by **probing** cells. For a probe at `(x, y)`:

- If a gift that hasn't been found yet is in cell `(x, y)`, that gift is **found** and removed from the field.
- Otherwise the server answers with the **Manhattan distance** from `(x, y)` to the nearest gift that hasn't been found yet: the minimum of `|x − gx| + |y − gy|` over those gifts `(gx, gy)`.

Found gifts no longer count in later answers. A field is finished when all `K` of its gifts have been found.

**Every probe counts**, including the probe that finds a gift and probes of a cell already probed. **The round score is the total number of probes over all the round's fields: fewer wins.**

### Probe cap

A field must be finished within **400 probes**. If the 400th probe of a field doesn't find that field's last gift, the round is invalid (`probe_cap`).

### Worked example

`W = 6`, `H = 4`, `K = 2`, gifts at `(1, 2)` and `(4, 0)` (hidden from the bot).

| Probe | Answer | Why |
|---|---|---|
| `0 0` | `DIST 3` | distance 3 to `(1, 2)`, 4 to `(4, 0)`; the nearer one counts |
| `5 3` | `DIST 4` | distance 5 to `(1, 2)`, 4 to `(4, 0)` |
| `4 0` | `FOUND 1` | a gift is on `(4, 0)`; one gift is still hidden |
| `3 2` | `DIST 2` | only `(1, 2)` is left |
| `1 2` | `FOUND 0` | the field is finished |

This field took 5 probes.

## 2. Tournament structure

10 solo rounds played one after another. Each round is `F` fields played one after another, all with the same `W`, `H` and `K`. Every registered bot receives the same gift positions in each field. Each round's `W`, `H`, `K` and `F` are announced at the start of that round. Bots are not told the schedule in advance.

Per-round bounds the bot can rely on:

- `40 ≤ W ≤ 220` and `25 ≤ H ≤ 130`, integers.
- `2 ≤ K ≤ 12`, integer.
- `F = 5`.
- Gift positions are distinct cells inside the field. Each field's gifts are placed independently of the other fields.

### Per-round ranking

Only valid rounds are ranked. They are ordered by:

1. fewer total probes over the round's `F` fields;
2. then lower **elapsed time**: the time from the server sending this bot the round's `ROUND` line to the server receiving the probe that finds the last gift of the last field.

Tournament points by rank:

| Rank | Points |
|---|---|
| 1st | 10 |
| 2nd | 7 |
| 3rd | 5 |
| 4th | 3 |
| 5th | 1 |
| 6th and below | 0 |

Invalid rounds, timeouts and malformed probes score 0 points for that round.

### Tournament standings

Total tournament points over all 10 rounds, descending. Ties are broken by the number of 1st-place finishes, then by total elapsed time over the rounds in which the bot scored points (lower wins).

## 3. Wire framing

- All messages in both directions are ASCII text, lines terminated by a single `\n` (LF, byte `0x0a`). **CRLF is invalid.**
- Every server message is a complete line ending in `\n`. Every bot message must be a complete line ending in `\n`.
- The server reads bot input with line buffering. Send each line as a complete byte sequence ending in `\n`.
- Lines have no leading or trailing whitespace beyond the single terminating `\n`.
- A bot line longer than 64 bytes, not counting the terminating `\n`, is malformed.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any round and receives zero tournament points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the allowance for pre-`ROUND 1` precomputation (see §9) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `ROUND` line announcing the first round.** Until you receive `ROUND`, do not send anything. Any heavy precomputation should run here (after steps 1–3), on a background thread while the main thread blocks on the socket read.

## 5. Round protocol

The server announces each round, then each field:

```
ROUND <round_num> <W> <H> <K> <F>
FIELD 1
```

- `<round_num>` is the round number, `1..10`.
- `<W>`, `<H>` are the field size, `<K>` the number of gifts per field and `<F>` the number of fields in the round.
- `FIELD <f>` starts field `f`, `1..F`. All `K` gifts of the new field are hidden.

The bot then probes, one line per probe:

```
PROBE <x> <y>
```

`<x>` and `<y>` are decimal integers with no sign and no leading zeros (`0` itself is fine), and `0 ≤ x < W`, `0 ≤ y < H`. The server answers every probe with exactly one line:

| Reply | Meaning |
|---|---|
| `DIST <d>` | no hidden gift is on the probed cell; `<d>` (`≥ 1`) is the Manhattan distance to the nearest hidden gift |
| `FOUND <left>` | the probe found a gift; `<left>` gifts are still hidden in this field |
| `INVALID <reason>` | the round is invalid (see §6) |

After `FOUND 0` the field is finished. If it was not the last field, the server sends `FIELD <f+1>` and the bot keeps probing in the new field. After `FOUND 0` on field `F`, the server sends:

```
OK <total_probes>
END_ROUND <round_num>
```

If the round becomes invalid, the server sends `INVALID <reason>` in place of the reply to the offending probe (or when the time runs out), followed by `END_ROUND <round_num>`. **After `INVALID`, send nothing until the next `ROUND` line**; anything the bot sends between `INVALID` and the next `ROUND` line is discarded. An `INVALID` round only forfeits that round's points; the bot is expected to play the next round normally.

The bot has **30 seconds wall-clock per round**, covering all `F` fields and every round trip, from the moment the server sends the `ROUND` line to the moment the server receives the probe that finds the last gift of field `F`.

The bot must read every reply. It may send its next probe before reading the previous reply, but each probe is answered in order, one reply per probe, and is applied to the field in play when the server reads it: a probe the server reads after the `FOUND 0` that finished field `f` is a probe of field `f+1`.

`END_ROUND` is sent once every bot has finished the round, so it can arrive up to about 30 seconds after `OK` or `INVALID`. Wait for the next `ROUND` line.

After round 10 the server sends:

```
TOURNAMENT_END
```

Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection.

## 6. Validation

| Trigger | INVALID reason |
|---|---|
| The last gift of field `F` is not found within 30 s of the `ROUND` line | `timeout` |
| A line that is not exactly `PROBE <x> <y>` as specified in §5, or longer than 64 bytes | `malformed_line` |
| A well-formed probe with `x ≥ W` or `y ≥ H` | `out_of_bounds` |
| The 400th probe of a field doesn't finish the field | `probe_cap` |
| The bot closed its connection | `disconnected` |

A malformed or out-of-bounds line ends the round like any other `INVALID`; it is not counted as a probe. A bot that closes its connection plays no further rounds.

## 7. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- Per-round wall-clock budget 30 s.
- Every bot runs at the same time on the same machine. **Each bot process is pinned to a single CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block.

## 8. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot). To keep it short, this round is smaller than any real round (`6 × 4` with `F = 2`; real rounds follow the bounds in §2). Field 1 is the worked example from §1.

```
>> alpha_bot
<< ROUND 1 6 4 2 2
<< FIELD 1
>> PROBE 0 0
<< DIST 3
>> PROBE 5 3
<< DIST 4
>> PROBE 4 0
<< FOUND 1
>> PROBE 3 2
<< DIST 2
>> PROBE 1 2
<< FOUND 0
<< FIELD 2
>> PROBE 3 1
<< DIST 2
>> PROBE 2 0
<< FOUND 1
>> PROBE 0 0
<< DIST 5
>> PROBE 5 0
<< FOUND 0
<< OK 9
<< END_ROUND 1
<< ROUND 2 ...
```

In field 2 the gifts were at `(2, 0)` and `(5, 0)`: from `(3, 1)` they are 2 and 3 away; after `(2, 0)` is found, `(5, 0)` is 5 away from `(0, 0)`.

## 9. Notes

- The bot may take any approach, including pre-computation. To use pre-`ROUND 1` time for precomputation, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then run the precomputation on a background thread while waiting for the first `ROUND` line. Precomputing before opening the TCP connection risks missing the registration window and forfeiting the whole tournament.
- The 30 s clock for each round starts when that round's `ROUND` line is sent.
- After `TOURNAMENT_END`, the bot may close its socket and exit.
