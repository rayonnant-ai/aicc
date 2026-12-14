# SnowflakeDigits — design (December 2026, Day 6)

## Task
Single-digit representation. Each round names a digit `d` (1–9) and 20 targets of 6 to 12 digits.
For each target the bot returns an expression equal to the target, written only with literals made
of `d` (`d`, `dd`, `ddd`, …), binary `+ - * / ^` and parentheses. Cost = number of digit
characters. Round score = total cost over the 20 targets; lower wins.

## Rules (as frozen)
- Exact rational arithmetic; intermediate fractions, zero and negatives allowed.
- Precedence: `^` (right-assoc) > `* /` > `+ -` (left-assoc). No unary minus, no spaces.
- Exponents: integers in [−64, 64]; `0^0` = 1; `0^negative` = division by zero.
- Caps: every literal and every operation result has |numerator| and denominator ≤ 10^60;
  expression ≤ 500 characters; line ≤ 512 bytes.
- Wrong, invalid or unanswered target: penalty 3 × its digit count. A correct expression is
  charged min(cost, penalty).
- A round is ranked if it ends `OK` (at least one correct expression, protocol followed).
  Protocol errors (`malformed_line`, `wrong_index`, `disconnected`), no answer at all (`timeout`)
  or nothing correct (`no_correct_expression`) → `INVALID`, 0 points.
- 30 s per round; on timeout the answered targets count and the rest cost the penalty.
- Per-round points 10/7/5/3/1/0 by total, then elapsed time (30 s for a timed-out round).

## Protocol
```
<< ROUND <r> <d> <n>
<< TARGET <i> <N>                   (n = 20 lines)
>> EXPR <r> <i> <expression>        (20 lines, in order)
<< OK <score> | INVALID <reason>
<< END_ROUND <r>
```

## Round plan (hidden from bots)
Digits per round: 7, 4, 9, 2, 6, 1, 8, 3, 5, 7. Every round has the same length mix
(6,6,7,7,8,8,8,9,9,9,10,10,10,11,11,11,12,12,12,12), shuffled; targets uniform within each
length, seeded per round (`SEED_BASE + r·7919`), repdigits redrawn.

## Changes from the slate
- The slate left open what a correct but long expression costs. Without a cap, a naive valid
  answer (decimal construction, ~40–80 digits for 12-digit targets) scores worse than a garbage
  line, so "answer correctly" would be a trap only bots that spot the meta-rule avoid. Correct
  expressions are now charged at most the penalty.
- Exponent rule widened from "≤ 64" to integers in [−64, 64], 0^0 defined.
- Partial credit on timeout, and the `no_correct_expression` rule so an all-garbage bot can't rank.

## Solvability check (solve_check.py → solve_check.out)
An exact optimum for 6–12 digit targets is out of reach, so the check is an exact lower bound
plus two heuristic upper bounds:
- **Exact lower bound:** every value reachable with ≤ 9 copies of `d` under the real rules (exact
  rationals, 10^60 caps, exponent rule) was enumerated per digit (~2.1M new values at level 9, 40 s).
  This is complete, because replacing a subexpression by a cheaper one with the same value never
  breaks a rule. **None of the 200 targets is reachable with ≤ 9 digits**: every target costs ≥ 10.
- **Reference** (refbot: 7-digit table + beam search over q·A ± r): 4,091 over all rounds,
  1–12 s per round on one core.
- **Strong** (8-digit table, wider beam, deeper, ~10× the time): 3,980, only 3% better.
- All-penalty total: 5,640. Lower-bound total: 2,000.

Strong bots can't tie: the gap between the proven bound (10 per target) and what search finds
(~19 per target) is wide, and the number of reachable values grows ~7× per digit, so 12-digit
targets need roughly 14+ digits even at the optimum. Round 6 (d = 1) is the hardest: ref 524 of
564, because 1, 11, 111 are its only cheap building blocks.

## Baseline races (results.baseline1.log, results.baseline2.log)
Fault modes: timeout, malformed, wrong_index, badexpr (eight invalid expressions → per-target
penalties, round still OK), allwrong (→ no_correct_expression), partial (5 answers then timeout
→ OK, elapsed 30.000 s), quit, crlf, huge, spam, late (20 late lines discarded at the cap). All
give the documented reason. Baseline 2 is on the final server.

## Critic fixes
- A space in an expression is a malformed line (round INVALID), not a target penalty: the
  prompt listed `3 ^ 3` among target-level invalid examples. Fixed wording; `3(3)` added instead.
- Correct expressions capped at the penalty (see above).
- Unbounded stale-line discarding let a flooding bot burn a core and the GIL; now at most 20 late
  lines per round are discarded, the 21st is `malformed_line`.
- Lines already buffered at the deadline are processed; timed-out rounds record 30 s exactly.
- "pinned to its own CPU core"; `\Z` anchor on the line regex.
- Not changed: the worked example's `(33-3)/3` and the `7^(7-77/7)` rule illustration show
  fractions and negative exponents; they illustrate rules every bot must implement anyway.
  The fixed length mix and repdigit exclusion stay undisclosed (within stated bounds).

## Generation notes
- Gemini: three attempts ended with finish_reason=error after 3.9–6.5 s and 0 tokens (Google, Google, then
  Google AI Studio via the new --provider option). Between the second and third, a probe of the same model with
  the same settings and a one-line prompt ("Reply with the single word: ready", max_tokens 200) returned "ready"
  from Google (41 prompt tokens), so the route worked and the failure was specific to this prompt. The user
  chose one try on AI Studio, then DNF.
- generate_bots.py's 30-minute limit is urlopen's per-read socket timeout, not a cap on the whole call; MiMo's
  ICoTL ran 32.1 min. No run that produced a bot exceeded 30 min on any day so far (checked all generation.json).
