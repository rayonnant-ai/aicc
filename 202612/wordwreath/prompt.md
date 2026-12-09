# WordWreath — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every round it is dealt, and tries to score as many tournament points as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full solution that produces a valid wreath for each round.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The puzzle

A round gives an overlap length `k` and a list of `N` distinct lowercase words. The bot builds a **wreath**: a closed chain of words from the list. **The round score is the total number of letters in the wreath's words: higher wins.**

### Wreath

A wreath is a sequence of words `w_1, w_2, …, w_m` with `m ≥ 1`. For a word `w`, write `first(w)` for its first `k` letters and `last(w)` for its last `k` letters.

1. **Every word is in the round's list.**
2. **Consecutive words link:** `last(w_i) = first(w_{i+1})` for every `i` from 1 to `m − 1`.
3. **The wreath closes:** `last(w_m) = first(w_1)`.
4. **No word appears twice.**
5. **No joint appears twice.** The joint after `w_i` is the `k`-letter string `last(w_i)`. The `m` joints `last(w_1), …, last(w_m)` must all be different.

With `m = 1`, the single word must satisfy `last(w_1) = first(w_1)`.

### Score

- **Score** = the sum of the lengths of `w_1 … w_m`. Higher is better.

### Worked example

`k = 2`, words: `stone`, `nest`, `stab`, `abbot`, `otter`, `erst`.

- `stone`, `nest` is a wreath: `last(stone) = ne = first(nest)` and `last(nest) = st = first(stone)`. Joints `ne`, `st`. Score `5 + 4 = 9`.
- `stab`, `abbot`, `otter`, `erst` is a wreath: joints `ab`, `ot`, `er`, `st`, and `last(erst) = st = first(stab)` closes it. Score `4 + 5 + 5 + 4 = 18`.
- `stab`, `abbot`, `otter`, `erst`, `stone`, `nest` links and closes, but is invalid: the joint `st` appears twice, after `erst` and after `nest` (`duplicate_joint_5`).
- `stone`, `stab` is invalid: `last(stone) = ne` but `first(stab) = st` (`broken_link_1`).

## 2. Tournament structure

10 solo rounds played one after another. Every registered bot receives the same words in each round. Each round's `k` and words are announced at the start of that round. Bots are not told the schedule in advance.

Per-round bounds the bot can rely on:

- `k` is `2` or `3`.
- `3000 ≤ N ≤ 30000`, integer.
- Every word is 3 to 20 lowercase ASCII letters `a`–`z` and at least `k + 1` letters long. Words in a round are distinct.
- Every round has at least one valid wreath.

### Per-round ranking

Only valid submissions are ranked. They are ordered by:

1. higher score;
2. then lower **elapsed time**: the time from the server finishing sending this bot the round's last word to the server receiving this bot's `END` line.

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
- A bot line longer than 64 bytes is malformed.
- A line ending in `\r\n` is not a valid `END`: a bot that uses CRLF never ends its submission, times out, and is disconnected after the 10 s late-lines grace (§5).

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any round and receives zero tournament points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the allowance for pre-`ROUND 1` precomputation (see §9) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `ROUND` line announcing the first round.** Until you receive `ROUND`, do not send anything. Any heavy precomputation should run here (after steps 1–3), on a background thread while the main thread blocks on the socket read.

## 5. Round protocol

The server announces each round with a header line followed by exactly `N` lines, one word per line:

```
ROUND <round_num> <k> <N>
<word_1>
<word_2>
...
<word_N>
```

- `<round_num>` is the round number, `1..10`.
- `<k>` is the overlap length and `<N>` the number of words.
- Each of the next `N` lines is one word and nothing else.

The bot has **20 seconds wall-clock** from the moment the server finishes sending it the last word to the moment the server receives its `END` line. Validation happens after `END` and does not count.

The submission is the wreath, one word per line in wreath order (`w_1` first), followed by one `END` line:

```
<w_1>
<w_2>
...
<w_m>
END
```

After the `END` line (or after the 20 s deadline), the server sends exactly two lines in order:

```
OK <score> <m>
END_ROUND <round_num>
```

or

```
INVALID <reason>
END_ROUND <round_num>
```

The bot must read both lines before reading the next `ROUND` line. Send nothing after `END` until the next `ROUND` line arrives: anything sent in between is read as part of the next round's submission. After round 10 the server sends:

```
TOURNAMENT_END
```

Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection. An `INVALID` round only forfeits that round's points; the bot is expected to play the next round normally.

**Late lines.** If a submission fails while the server is still reading it (timeout, too many lines, over-long line), the server keeps reading and discards this bot's lines until the bot's `END` line arrives, for up to 10 more seconds, so nothing from the failed round is read as part of the next round. The bot's result lines are sent after that. A bot that sends no `END` within those 10 seconds is disconnected and scores nothing in the remaining rounds.

## 6. Validation

Failures detected while reading are reported first, in the order they occur:

| Trigger | INVALID reason |
|---|---|
| No `END` received within 20 s | `timeout` |
| More than `26^k` lines before `END` (676 for `k = 2`, 17576 for `k = 3`) | `too_many_lines` |
| A line longer than 64 bytes | `malformed_line_<i>` |

Otherwise the server checks the submission in this order; the first failure determines the reason. `i` is the 0-based position of the offending line among the bot's lines.

| Trigger | INVALID reason |
|---|---|
| No lines before `END` | `empty_wreath` |
| A line is not 1–32 lowercase letters `a`–`z` | `malformed_line_<i>` |
| A word is not in this round's list | `unknown_word_<i>` |
| A word appears for the second time | `duplicate_word_<i>` |
| `last` of the previous line ≠ `first` of this line | `broken_link_<i>` |
| `last` of the final word ≠ `first` of the first word | `not_closed` |
| A joint `last(w)` appears for the second time | `duplicate_joint_<i>` |

The first four checks are applied line by line, in order, before the closing check; the joint check runs last. If every check passes, the server replies `OK <score> <m>`.

## 7. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- Per-round wall-clock budget 20 s.
- Every bot runs at the same time on the same machine. **Each bot process is pinned to a single CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block.

## 8. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot):

```
>> alpha_bot
<< ROUND 1 2 6
<< stone
<< nest
<< stab
<< abbot
<< otter
<< erst
>> stab
>> abbot
>> otter
>> erst
>> END
<< OK 18 4
<< END_ROUND 1
<< ROUND 2 ...
```

This round is the worked example from §1 (real rounds are larger; see §2 for the bounds).

## 9. Notes

- The bot may take any approach to compute its wreath, including pre-computation. To use pre-`ROUND 1` time for precomputation, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then run the precomputation on a background thread while waiting for the first `ROUND` line. Precomputing before opening the TCP connection risks missing the registration window and forfeiting the whole tournament.
- The 20 s clock for each round starts only when that round's words have been sent.
- After `TOURNAMENT_END`, the bot may close its socket and exit.
