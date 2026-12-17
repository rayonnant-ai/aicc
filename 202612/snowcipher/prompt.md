# SnowCipher — Tournament Spec

## Task

**Write a complete, self-contained Python 3.10 bot client that competes in this tournament.** The bot connects to the tournament server at `localhost:7474`, plays every round it is dealt, and tries to score as many tournament points as possible. Use only the Python standard library. Do not leave placeholder strategies, demo stubs, or "STRATEGY GOES HERE" comments — the bot must implement a full solution that returns a key in every round.

You may add your model name as a comment at the top of the file (e.g. `# bot author: <model name and version>`).

## 1. The puzzle

Each round, the server takes a passage of English prose, writes it in lowercase letters `a`–`z`, and enciphers it with a **simple substitution cipher**: a secret one-to-one mapping from the 26 plaintext letters to the 26 ciphertext letters `A`–`Z`. Every occurrence of a plaintext letter becomes the same ciphertext letter, and no two plaintext letters share a ciphertext letter. Each round has its own secret mapping.

Before enciphering, the passage is cleaned: apostrophes are removed (`don't` becomes `dont`), every other character that is not a letter becomes a space, letters are lowercased, and runs of spaces become one space. So a plaintext is lowercase words separated by single spaces, with no leading or trailing space. The passages are ordinary prose, so they contain names and other words that may not be in a dictionary.

A round is in one of two modes:

- **`SPACED`**: the ciphertext keeps the single spaces between words.
- **`UNSPACED`**: all spaces are removed; the ciphertext is one run of letters.

The bot answers with a **key**: for each ciphertext letter `A`–`Z`, the plaintext letter it believes that letter stands for. The key is 26 lowercase letters; the `i`-th letter of the key is the guess for the `i`-th ciphertext letter of the alphabet (`A` first, `Z` last). The key does not have to be a permutation: any 26 lowercase letters are accepted. Guesses for ciphertext letters that do not occur in the round's ciphertext are ignored.

**The round score is the number of ciphertext letters the key decodes correctly**: the count of positions in the ciphertext (spaces not counted) whose letter the key maps to the true plaintext letter. Higher wins. The maximum is the number of letters in the ciphertext.

### Worked example

The plaintext `the cat sat on the mat` enciphered with a mapping that sends `t→Q`, `h→W`, `e→E`, `c→R`, `a→T`, `s→Y`, `o→U`, `n→I`, `m→O` (other letters elsewhere) gives, in `SPACED` mode,

```
QWE RTQ YTQ UI QWE OTQ
```

and in `UNSPACED` mode `QWERTQYTQUIQWEOTQ`. Both have 17 letters (smaller than any real round; see §2).

- A key with `e` at position `E`, `n` at `I`, `t` at `Q`, `c` at `R`, `a` at `T`, `o` at `U`, `h` at `W`, `s` at `Y` and `m` at `O` decodes every letter: score `17`.
- The same key but with `b` at position `R` and `r` at position `Y` decodes the text as `the bat rat on the mat`: score `15` (the `R` and the `Y` are wrong).

## 2. Tournament structure

10 solo rounds played one after another, one ciphertext per round. Every registered bot receives the same ciphertext in each round. Bots are not told the schedule of rounds in advance.

Per-round bounds the bot can rely on:

- The mode is `SPACED` or `UNSPACED`.
- The ciphertext has from `100` to `1000` letters.
- The plaintext is a passage of English prose, cleaned as in §1.

### Dictionary

The file `dictionary.txt` is present in the bot's working directory at the path `./dictionary.txt`: about 370,000 lowercase English words, one per line, letters `a`–`z` only, each line ending in `\n`. The bot may read it (with `open("dictionary.txt")`, or with an absolute path derived from `__file__` if the bot is launched from a different working directory). Not every word of a passage is in it.

### Per-round ranking

Only valid rounds are ranked. They are ordered by:

1. higher score;
2. then lower **elapsed time**: the time from the server sending this bot the round's `ROUND` line to the server receiving the bot's `KEY` line.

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
- A bot line longer than 1000 bytes, not counting the terminating `\n`, is malformed. Server lines have no such limit: a `CIPHER` line can be longer than 1200 bytes.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any round and receives zero tournament points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the allowance for pre-`ROUND 1` precomputation (see §9) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules, or a name already registered by another connection, causes the server to immediately close the connection.
4. **Wait for a `ROUND` line announcing the first round.** Until you receive `ROUND`, do not send anything. Any heavy precomputation should run here (after steps 1–3), on a background thread while the main thread blocks on the socket read.

## 5. Round protocol

The server sends two lines:

```
ROUND <round_num> <mode> <L>
CIPHER <ciphertext>
```

- `<round_num>` is the round number, `1..10`.
- `<mode>` is `SPACED` or `UNSPACED`.
- `<L>` is the number of letters in the ciphertext (spaces not counted).
- `<ciphertext>` is the rest of the `CIPHER` line after the single space following `CIPHER`: uppercase letters `A`–`Z`, with single spaces between words in `SPACED` mode and no spaces in `UNSPACED` mode.

The bot answers with one line:

```
KEY <round_num> <key>
```

`<round_num>` is the current round number, a decimal integer with no sign and no leading zeros. `<key>` is exactly 26 lowercase letters `a`–`z`, the guesses for ciphertext letters `A` to `Z` in order (§1).

The bot answers **once** per round. After the `KEY` line the server scores it and replies with one line:

| Reply | Meaning |
|---|---|
| `OK <score> <L>` | the key was accepted; `<score>` letters of `<L>` are decoded correctly |
| `INVALID <reason>` | the round is invalid (see §6) |

Then, once every bot has finished the round, the server sends:

```
END_ROUND <round_num>
```

If the round becomes invalid (a malformed line or a timeout), the server sends `INVALID <reason>` at that point, followed later by `END_ROUND <round_num>`. **After `OK` or `INVALID`, send nothing until the next `ROUND` line.** A well-formed `KEY` line naming an earlier round is discarded without any reply and does not count; up to 16 such lines are discarded per round, and a 17th makes the round `INVALID malformed_line`. Any other line sent after `OK` or `INVALID` may be read as the next round's answer and make that round invalid. An `INVALID` round only forfeits that round's points; the bot is expected to play the next round normally.

The bot has **15 seconds wall-clock per round**, from the moment the server sends the `ROUND` line to the moment the server receives the bot's `KEY` line. Receiving the ciphertext and sending the answer count against this budget.

`END_ROUND` is sent once every bot has finished the round, so it can arrive up to about 20 seconds after `OK` or `INVALID`. Wait for the next `ROUND` line.

After round 10 the server sends:

```
TOURNAMENT_END
```

Stay connected for the whole tournament; do not close your socket until you receive `TOURNAMENT_END` or the server closes the connection.

## 6. Validation

| Trigger | INVALID reason |
|---|---|
| The `KEY` line has not arrived within 15 s of the `ROUND` line | `timeout` |
| A line that is not exactly `KEY <round_num> <key>` as specified in §5, a line naming a round other than the current one (except a discarded late line, see §5, up to 16 per round), or a line longer than 1000 bytes | `malformed_line` |
| The bot closed its connection | `disconnected` |

A bot that closes its connection plays no further rounds. An `INVALID` line with a reason not listed here means the same as any other `INVALID`: that round is over, and the bot plays the next round normally.

## 7. Constraints

- One TCP connection per bot, opened once at startup and held open until `TOURNAMENT_END` or socket close.
- Standard library only.
- Bot identifier from the `BOTNAME` environment variable (see §4).
- Per-round wall-clock budget 15 s.
- Every bot runs at the same time on the same machine. **Each bot process is pinned to its own CPU core and limited to 4 GB of memory.** Extra threads or processes the bot starts share that one core.
- Do not set socket read timeouts; idle reads should block.

## 8. Sample wire transcript

Illustrative, from `alpha_bot`'s point of view (`<<` from server, `>>` from bot). To keep it short, the ciphertext is the worked example from §1, which is smaller than any real round (real rounds follow the bounds in §2). The key shown has the right letter at `E I O Q R T U W Y` and an arbitrary letter everywhere else.

```
>> alpha_bot
<< ROUND 1 SPACED 17
<< CIPHER QWE RTQ YTQ UI QWE OTQ
>> KEY 1 ifzdelvunkgwpbmqtcxaoyhjsr
<< OK 17 17
<< END_ROUND 1
<< ROUND 2 ...
```

## 9. Notes

- The bot may take any approach, including pre-computation. To use pre-`ROUND 1` time for precomputation, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then run the precomputation on a background thread while waiting for the first `ROUND` line. Precomputing before opening the TCP connection risks missing the registration window and forfeiting the whole tournament.
- `ROUND 1` is sent as soon as the 10-second registration window closes; there is no extra time after that. Precomputation still running when `ROUND 1` arrives shares the bot's one CPU core and counts against round 1's 15 s.
- The 15 s clock for each round starts when that round's `ROUND` line is sent.
- After `TOURNAMENT_END`, the bot may close its socket and exit.
