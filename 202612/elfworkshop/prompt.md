# ElfWorkshop — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every round it is dealt, and tries to score as many tournament points as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full solution that returns a valid schedule in every round.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The puzzle

A workshop has `M` **stations**, numbered `0..M−1`, and `J` **toys** to build, numbered `0..J−1`.

- Every toy passes through **every station exactly once**, in its own fixed order. Toy `j`'s route is a list of `M` **steps**; step `k` (`0 ≤ k < M`) names a station and a duration (a positive integer).
- A toy's steps run in route order: step `k + 1` cannot start before step `k` has finished.
- A station works on at most one toy at a time.
- A step, once started, runs for its full duration without interruption.

The bot chooses a **start time** for every step: a non-negative integer. Step `k` of toy `j` with duration `p` that starts at time `s` occupies its station during `[s, s + p)` and finishes at `s + p`. Two steps on the same station may touch (one may start at the moment the other finishes) but must not overlap.

A schedule is **valid** if every toy's steps are in route order without overlap (each step starts no earlier than the finish of the toy's previous step) and no station has two overlapping steps.

**The round score is the makespan: the time at which the last step of the schedule finishes. Lower wins.**

### Worked example

`J = 3`, `M = 2` (smaller than any real round; see §2):

| Toy | Step 0 | Step 1 |
|---|---|---|
| 0 | station 0, 3 | station 1, 2 |
| 1 | station 1, 4 | station 0, 1 |
| 2 | station 0, 2 | station 1, 3 |

A valid schedule (start times by step):

| Toy | Step 0 | Step 1 |
|---|---|---|
| 0 | 0 (station 0 during `[0, 3)`) | 4 (station 1 during `[4, 6)`) |
| 1 | 0 (station 1 during `[0, 4)`) | 5 (station 0 during `[5, 6)`) |
| 2 | 3 (station 0 during `[3, 5)`) | 6 (station 1 during `[6, 9)`) |

Its makespan is 9: toy 2's last step finishes at 9. Starting toy 0's step 1 at 3 instead of 4 would overlap toy 1's step 0 on station 1 (`overlap`); starting it at 2 would also start it before toy 0's step 0 finishes (`precedence`).

## 2. Tournament structure

10 solo rounds played one after another, one instance per round. Every registered bot receives the same instance in each round. Each round's instance is sent in full at the start of that round. Bots are not told the schedule of rounds in advance.

Per-round bounds the bot can rely on:

- `20 ≤ J ≤ 50` and `12 ≤ M ≤ 25`, integers.
- Every duration is an integer from `1` to `99`.
- Every toy's route visits each of the `M` stations exactly once.

### Per-round ranking

Only valid rounds are ranked. They are ordered by:

1. lower makespan;
2. then lower **elapsed time**: the time from the server sending this bot the round's `ROUND` line to the server receiving the bot's last `START` line of the round.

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
- A bot line longer than 512 bytes, not counting the terminating `\n`, is malformed.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any round and receives zero tournament points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the allowance for pre-`ROUND 1` precomputation (see §9) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `ROUND` line announcing the first round.** Until you receive `ROUND`, do not send anything. Any heavy precomputation should run here (after steps 1–3), on a background thread while the main thread blocks on the socket read.

## 5. Round protocol

The server sends the whole instance at once:

```
ROUND <round_num> <J> <M>
JOB 0 <station> <duration> <station> <duration> ... (M pairs)
JOB 1 ...
...
JOB <J-1> ...
```

- `<round_num>` is the round number, `1..10`.
- Exactly `J` `JOB` lines follow the `ROUND` line, for toys `0..J−1` in order. Each has `M` pairs `<station> <duration>`: the toy's steps `0..M−1` in route order.

The bot answers with exactly `J` lines, one per toy, in toy order `0..J−1`:

```
START <round_num> <j> <s_0> <s_1> ... <s_{M-1}>
```

`<round_num>` is the current round number, `<j>` is the toy number and `<s_k>` is the start time of toy `j`'s step `k` (the `k`-th pair of its `JOB` line). All numbers are decimal integers with no sign and no leading zeros (`0` itself is fine), separated by single spaces. Start times must be at most `10000000`.

The bot answers **once** per round. After the `J`-th `START` line the server checks the schedule and replies with one line:

| Reply | Meaning |
|---|---|
| `OK <makespan>` | the schedule is valid; `<makespan>` is its score |
| `INVALID <reason>` | the round is invalid (see §6) |

Then, once every bot has finished the round, the server sends:

```
END_ROUND <round_num>
```

If the round becomes invalid before all `J` lines arrive (e.g. a malformed line or a timeout), the server sends `INVALID <reason>` at that point, followed later by `END_ROUND <round_num>`. **After `OK` or `INVALID`, send nothing until the next `ROUND` line.** A `START` line naming an earlier round (with any number of start times) that arrives before the first `START` line of the current round's answer is discarded and does not count. Any other line sent after `OK` or `INVALID` may be read as part of the next round's answer and make that round invalid. An `INVALID` round only forfeits that round's points; the bot is expected to play the next round normally.

The bot has **30 seconds wall-clock per round**, from the moment the server sends the `ROUND` line to the moment the server receives the bot's `J`-th `START` line. Receiving the instance and sending the answer count against this budget.

`END_ROUND` is sent once every bot has finished the round, so it can arrive up to about 35 seconds after `OK` or `INVALID`. Wait for the next `ROUND` line.

After round 10 the server sends:

```
TOURNAMENT_END
```

Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection.

## 6. Validation

| Trigger | INVALID reason |
|---|---|
| The `J`-th `START` line has not arrived within 30 s of the `ROUND` line | `timeout` |
| A line that is not exactly `START <round_num> <j>` followed by `M` start times as specified in §5, a line naming a round other than the current one (except a discarded late line, see §5), a start time above `10000000`, or a line longer than 512 bytes | `malformed_line` |
| A well-formed line whose `<j>` is not the next toy number in order | `wrong_job` |
| A step starts before the previous step of the same toy has finished | `precedence` |
| Two steps on the same station overlap | `overlap` |
| The bot closed its connection | `disconnected` |

Line errors (`malformed_line`, `wrong_job`) are reported at the first offending line, as soon as it arrives. The schedule checks run after all `J` lines have arrived: if a schedule breaks both rules, the reason given is `precedence`. A bot that closes its connection plays no further rounds.

## 7. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- Per-round wall-clock budget 30 s.
- Every bot runs at the same time on the same machine. **Each bot process is pinned to a single CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block.

## 8. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot). To keep it short, the instance is the worked example from §1, which is smaller than any real round (real rounds follow the bounds in §2).

```
>> alpha_bot
<< ROUND 1 3 2
<< JOB 0 0 3 1 2
<< JOB 1 1 4 0 1
<< JOB 2 0 2 1 3
>> START 1 0 0 4
>> START 1 1 0 5
>> START 1 2 3 6
<< OK 9
<< END_ROUND 1
<< ROUND 2 ...
```

## 9. Notes

- The bot may take any approach, including pre-computation. To use pre-`ROUND 1` time for precomputation, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then run the precomputation on a background thread while waiting for the first `ROUND` line. Precomputing before opening the TCP connection risks missing the registration window and forfeiting the whole tournament.
- The 30 s clock for each round starts when that round's `ROUND` line is sent.
- After `TOURNAMENT_END`, the bot may close its socket and exit.
