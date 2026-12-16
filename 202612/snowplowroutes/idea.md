# SnowplowRoutes — design (December 2026, Day 8)

## Task
Min-max rural postman on a street grid. A `W × H` lattice of intersections with some streets
missing; every street has a length (10–99) and some are required. `P` plows each drive a closed
route from the depot, written as a move string over `N E S W` (uppercase plows the street, cost
2 × length; lowercase drives it, cost 1 × length). Every required street must be plowed at
least once. Score = makespan (most expensive route), lower wins.

## Format
- Solo, 10 rounds, one map per round, all bots at once on the same map.
- 30 s wall-clock per round, from `ROUND` to the last `ROUTE` line. One answer per round.
- Per-round points 10/7/5/3/1/0 by makespan, then elapsed time (edition rule).
- Final standings: total points, then 1st-place count, then total elapsed time over scoring rounds.

## Protocol
```
<< ROUND <r> <W> <H> <P> <depot_x> <depot_y> <S>
<< STREET <x1> <y1> <x2> <y2> <length> <required>      (S lines; (x2,y2) is the E or N neighbour)
>> ROUTE <r> <k> <moves>|.                             (P lines, plow order)
<< OK <makespan> | INVALID <reason>
<< END_ROUND <r>      (after every bot has finished)
```
Reasons: `timeout`, `malformed_line`, `wrong_plow`, `no_street`, `not_closed`, `unplowed`,
`disconnected`. Lines up to 100000 bytes (the smoke bot's one-plow route on round 10 is 21,696
moves). Late `ROUTE` lines naming an earlier round are discarded, at most 16 per round.

## Maps (hidden from bots)
Seeded per round (`SEED_BASE + r·7919`). Random spanning tree of the lattice (so every
intersection is reachable), plus each other lattice street with chance 0.8; lengths uniform
10–99; each street required with the round's required share (table below); depot uniform over the intersections.

## Round plan
| Round | W × H | P | required share |
|---|---|---|---|
| 1 | 12 × 7 | 3 | 0.60 |
| 2 | 14 × 8 | 3 | 0.60 |
| 3 | 16 × 9 | 4 | 0.30 |
| 4 | 16 × 10 | 8 | 0.60 |
| 5 | 18 × 11 | 4 | 0.60 |
| 6 | 20 × 12 | 5 | 0.60 |
| 7 | 22 × 13 | 5 | 0.35 |
| 8 | 24 × 14 | 6 | 0.60 |
| 9 | 27 × 16 | 7 | 0.60 |
| 10 | 30 × 18 | 8 | 0.60 |

Advertised bounds: 6 ≤ W ≤ 30, 4 ≤ H ≤ 18, 2 ≤ P ≤ 8, lengths 10–99 (the slate's range).
The required share is not disclosed.

## Changes from the slate and the first draft
- First draft ran 8×5 P=2 → 30×18 P=8, all at a 0.60 required share. On 8×5 P=2 three refsolver
  seeds all stopped at exactly 1849 (CP-SAT 1837 in 60 s): strong bots would tie and the clock
  would decide 10 points. Rounds now start at 12×7 P=3; three seeds per round give different
  values on every round (ref_seeds.out).
- Structure varies, not just size: rounds 3 and 7 have few required streets (deadheading and
  clustering), round 4 has 8 plows on 16×10 (balancing).

## Solvability check
Exact model in OR-Tools CP-SAT 9.12 (venv ~/.venvs/aicc-solve): per plow, integer traversals
(0–2) per street direction, plow flags, flow balance, single-commodity flow for connectivity
to the depot, plows sorted by cost. Solutions are rebuilt into move strings (Hierholzer) and
re-checked by the server's validator. Reference: refsolver (giant tour, optimal split, local
search with restarts), 27 s on one core.

CP-SAT is warm-started from a 27 s refsolver run (HINT_SECONDS=27), 300 s, 8 workers.
Results: solve_check.out. Reference seeds: ref_seeds.out.

## Baseline races
- results.baseline1.log (first-draft plan): every fault mode gave the documented reason. Found
  one server bug: a bot cut off by the between-round flood cap still got a worker on its closed
  socket (ValueError in select, worker died). Fixed: workers start only for bots still alive
  after the drain.
- results.baseline2.log (final plan, fixed server): every fault mode gave the documented reason,
  no server errors; late lines discarded; flood bot cut off after round 1.

## Critic fixes
- Round and plow numbers in ROUTE lines are capped at 6 digits by the regex: a 5000-digit
  number made int() raise (Python's 4300-digit limit), killing the worker and knocking the bot
  out for good. The worker body is also wrapped: any server exception is logged to stderr and
  scores that round `INVALID server_error` without retiring the bot.
- At the deadline the server polls the socket once before declaring a timeout, so a line that
  arrived while the worker waited for the GIL still counts.
- A bot whose map send timed out (stopped reading) is scored `disconnected` for the round.
- `ROUTE 0 ...` is no longer discarded as a late line (only rounds 1..current−1).
- Prompt: uppercase plows a street whichever way it is driven; idle plows still send a line;
  only well-formed late lines are discarded.
- Not changed (house style, same as days 1–7): scoring-time tie-break over scoring rounds only;
  the §4/§9 precomputation boilerplate; the 1 MiB between-round cap not stated in the prompt;
  ms-level elapsed-time noise.


## Generation notes
- Gemini: first call ended after 5.2 s with finish_reason=error and no tokens (provider Google), an
  error before the model could answer, so it was generated again per the edition rule; the rerun
  returned a bot (1,424 lines, 1017 s). Both runs are in generation.json.
- Grok: returned a compiling bot after 2,265 s (37.8 min), past the 30-minute limit. The
  generator's timeout is per socket read, not per call, so it wasn't cut off. The user decided
  (Dec 16) to let Grok race this once; the article says it went over 30 minutes. xAI also
  ignored max_tokens: 198,666 output tokens against the 128,000 cap.
- ChatGPT: syntax error (unmatched ')' at line 572): DNF.
- MiMo: finish=length at 65,536 output tokens, all reasoning, no code: DNF.
