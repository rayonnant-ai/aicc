# SnowCipher — design (December 2026, Day 9)

## Task
Break a simple substitution cipher. Each round's plaintext is a passage of public-domain English
prose, cleaned to lowercase words separated by single spaces, enciphered with a random
permutation of the 26 letters and sent in uppercase. The bot answers with a key (its plaintext
guess for each ciphertext letter A–Z). Score = number of ciphertext letters decoded correctly,
higher wins.

## Format
- Solo, 10 rounds, one ciphertext per round, all bots at once on the same ciphertext.
- 15 s wall-clock per round, from `ROUND` to the `KEY` line. One answer per round.
- Per-round points 10/7/5/3/1/0 by score, then elapsed time (edition rule).
- Final standings: total points, then 1st-place count, then total elapsed time over scoring rounds.

## Protocol
```
<< ROUND <r> <SPACED|UNSPACED> <L>
<< CIPHER <ciphertext>
>> KEY <r> <26 lowercase letters>
<< OK <correct> <L> | INVALID <reason>
<< END_ROUND <r>      (after every bot has finished)
```
Reasons: `timeout`, `malformed_line`, `disconnected` (plus server-only `server_error`). The key
need not be a permutation. Lines up to 1000 bytes. Late `KEY` lines naming an earlier round are
discarded, at most 16 per round.

## Passages (hidden from bots)
`make_passages.py` cuts one passage per round from five Project Gutenberg novels (Sherlock
Holmes, Dracula, A Tale of Two Cities, Frankenstein, Pride and Prejudice; round r uses book
(r−1) mod 5), from a random sentence start in a random paragraph with no digits and no accented
letters, as the shortest run of whole words reaching the target letter count. Cleaning:
apostrophes dropped, other non-letters → space, lowercase, spaces collapsed. The key per round
is `random.Random(seed_base + r·7919)` shuffling A–Z, with seed_base a random 64-bit number in
`seed_base.secret` (kept out of the arena; each round's seed is logged after the round). Output:
`passages.txt` (round, mode, letters, book, text).

## Round plan (the slate's)
| Round | Mode | Letters |
|---|---|---|
| 1 | SPACED | 602 |
| 2 | SPACED | 400 |
| 3 | SPACED | 250 |
| 4 | SPACED | 183 |
| 5 | SPACED | 122 |
| 6 | UNSPACED | 602 |
| 7 | UNSPACED | 400 |
| 8 | UNSPACED | 300 |
| 9 | UNSPACED | 201 |
| 10 | UNSPACED | 155 |

Advertised bounds: mode SPACED or UNSPACED, 100–1000 letters. Bots get `dictionary.txt` (the
370,105-word list from SquishyWordBits and WordWreath) in their working directory.

## Expected ties
The slate accepts that long rounds are easy: strong bots will all decode rounds 1–4 and 6
completely, and the clock (elapsed time) splits them. The short spaced round 5 and the short
unspaced rounds 7–10 separate solvers.

## Solvability check
`refsolver.py`: quadgram log-likelihood (27 symbols with spaces for SPACED, 26 for UNSPACED)
built from 15 other Gutenberg books (no passage source book), simulated annealing over letter
swaps with restarts and a greedy polish. `solve_check.py` runs it per round with several seeds
and compares the found key's model score with the true key's.

- 15 s, 3 seeds (solve_check_15s.out): every round has a seed that decodes all letters except
  round 5. Rounds 7, 9 and 10 have failed seeds (stuck in a wrong basin), so in-budget search
  quality matters.
- Round 5: the best key under the model decodes 121/122. The one wrong letter is the only `k`
  in the passage: `think` vs `thing` ("anxiety to think well"). Both are words, so the round's
  ciphertext genuinely leaves that letter open; 121 or 122 both count as solved.
- 60 s, 3 seeds (solve_check.out, final keys): every seed decodes every round completely
  except round 5 (121/122, the think/thing letter).
- 15 s, 3 seeds, final keys (solve_check_15s.out): failed seeds on rounds 4 (1 of 3) and 9 (2 of 3).
- The first checks ran on keys from the old public date-based seed (`*_oldkeys_*.out`): same
  picture, 60 s solved everything but the round 5 letter.

## Baseline race
results.baseline1.log: ref_corpus (corpus quadgrams), ref_dict (quadgrams from dictionary.txt
alone, the only text bots are given), naive (frequency order), smoke (identity key), 11 fault
modes. Every fault mode gave the documented reason; no server errors.
results.baseline2.log (final server and keys): same, no server errors. ref_corpus
[602, 400, 250, 183, 121, 602, 400, 300, 90, 155]; ref_dict [602, 399, 250, 183, 35, 602, 359,
281, 137, 131]. The table below is baseline 1 (old keys).

| Bot | R1 | R2 | R3 | R4 | R5 | R6 | R7 | R8 | R9 | R10 |
|---|---|---|---|---|---|---|---|---|---|---|
| ref_corpus | 602 | 400 | 250 | 183 | 121 | 602 | 400 | 300 | 87 | 155 |
| ref_dict | 602 | 399 | 250 | 105 | 105 | 602 | 250 | 199 | 88 | 62 |
| naive | 201 | 73 | 63 | 52 | 24 | 143 | 135 | 63 | 58 | 21 |
| smoke | 0 | 0 | 23 | 14 | 0 | 0 | 58 | 8 | 47 | 0 |

## Critic fixes
- dictionary.txt had CRLF line endings (inherited from SquishyWordBits): a bot reading it in
  binary mode would get `word\r` and match nothing. Converted to LF; the prompt says lines end in `\n`.
- Prompt: ROUND 1 follows the registration window at once, precomputation counts against round
  1; server lines can exceed 1200 bytes; late lines get no reply; unlisted INVALID reasons mean
  the same as any INVALID.
- Bots could read the plaintexts from disk: the arena was inside the challenge folder (`../`
  held passages.txt, the source books and results.log), and results.log held the plaintext and
  true key while a round was played. The arena is now ~/aicc_arena/snowcipher; the server
  writes nothing about a round until every bot has finished it, and the schedule only after
  the last round.
- The key seed was guessable (date + the 7919 formula used by other servers in the repo): now
  a secret random seed base.
- An accepted line handled a few ms past 15 s (GIL) has its elapsed time capped at 15 s.
- Not taken (house style): disclosing the 1 MiB between-round flood cap.

## Generation notes
- Gemini: four attempts (3.5–4.7 s each) ended `finish_reason=error`, empty error body. A probe
  with the real system prompt and prompt.md and max_tokens 1000 came back `native_finish_reason
  = SAFETY` with 0 prompt tokens: Google's safety filter blocks the prompt before the model
  runs. Google Vertex is the only OpenRouter endpoint. Trivial prompts work (also at
  max_tokens 128,000). Decision (user, Dec 17): Gemini is DNF for Day 9; the article reports the
  safety block.
- DeepSeek: ICoTL (128,000 reasoning tokens, no answer), DNF.
- Grok: 26.0 min, 1540 lines, SyntaxError at line 1153 (`nonlocal` after use), DNF.

## Race (Dec 17)
9 bots raced (Gemini, DeepSeek, Grok DNF), no INVALID rounds, no server errors. Points: Claude 91
(7 wins, 3215/3215 letters), MiniMax 46, Qwen 45, GLM 32 (2 wins), ChatGPT 26 (1 win, 3214),
Kimi 10, MiMo 9, Muse 1, Nemotron 0. The race's seeds are in results.log (kept out of the repo
with the other logs); seed_base.secret is not committed.
