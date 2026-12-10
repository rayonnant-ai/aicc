# HotAndCold — design (December 2026, Day 4)

## Task
Find `K` hidden gifts on a `W × H` grid using as few probes as possible.

- The bot sends `PROBE x y`. The server answers with the Manhattan distance from `(x, y)` to
  the nearest gift that hasn't been found yet, or `FOUND <left>` if a gift sits on that cell
  (the gift is then removed).
- A round is 5 fields of the same size and `K`, played one after another. The round score
  is the total number of probes over the 5 fields. **Fewer wins.**
- A field must be finished within 400 probes; otherwise the round is invalid.

## Changes from the slate
- **`K` runs from 2 to 12, never 1.** With one gift, two corner probes give `x + y` and
  `x − y`, so the third probe always finds it (a lucky first probe can do it in 2). Every
  competent bot would score the same and the clock would decide the round.
- **Five fields per round instead of one.** One field of a few gifts is a small sample:
  placement luck swings the count by several probes, and with small `K` strong bots can tie.
  Summing five fields evens out luck and makes exact ties between different strategies
  unlikely. All bots get the same gift positions.

## Format
- Solo, 10 rounds, played serially, all bots at once on the same fields.
- 30 s wall-clock per round, covering all five fields and every round trip, from the server
  sending the `ROUND` line to the server receiving the probe that finds the last gift of
  field 5. 10 s registration window.
- Per-round points 10/7/5/3/1/0 by rank among valid rounds: fewer probes, then lower elapsed
  time (edition rule).
- Final standings: total points, then 1st-place count, then total elapsed time over rounds
  that scored points.

## Protocol
```
<< ROUND <r> <W> <H> <K> <F>
<< FIELD <f>
>> PROBE <x> <y>
<< DIST <d>            (d ≥ 1)
<< FOUND <left>        (gifts still hidden in this field)
... after FOUND 0: FIELD <f+1>, or after field F: OK <total_probes> then END_ROUND <r>
<< INVALID <reason>    (instead of the reply; then END_ROUND <r>)
```
Reasons: `timeout`, `malformed_line`, `out_of_bounds`, `probe_cap`, `disconnected`.

## Instances (hidden from bots)
Gifts are distinct cells, uniform at random, seeded per round and field.

| Round | W × H | K |
|---|---|---|
| 1 | 40 × 25 | 2 |
| 2 | 60 × 35 | 3 |
| 3 | 80 × 50 | 4 |
| 4 | 100 × 60 | 5 |
| 5 | 120 × 70 | 6 |
| 6 | 140 × 85 | 7 |
| 7 | 160 × 95 | 8 |
| 8 | 180 × 105 | 9 |
| 9 | 200 × 120 | 10 |
| 10 | 220 × 130 | 12 |

## Solvability check (the edition rule, adapted)
An exact optimal strategy is out of reach: the state is the set of gift configurations
consistent with every answer so far, up to C(28600, 12) of them. What matters for fairness
is whether strong bots would tie. Checks before freezing (see `solve_check.py`):

- **Information lower bound** per field: `ceil(log(C(W·H, K)) / log(max distinct answers))`,
  and at least `K` probes (one per gift). Reported per round so the article can show gaps.
- **Two strong reference strategies** on every field: probe totals per round should mostly
  differ between them (no saturation), and both must sit well above the lower bound (headroom).
- **Naive baseline** (hill-climbing) must stay valid on the small rounds and fail the cap on
  the large ones, so the probe cap separates search from deduction.

## Check results (`solve_check.out`, before freezing)
- Reference bots finish 2.2–2.7× above the information lower bound in every round: plenty of
  headroom, no round close to solved.
- Naive hill-climbing exceeds the cap from round 4; the corner-diagonal smoke test from round 7.
- Two reference modes tie on round 1 (K = 2, 33 probes) and on a few rounds in other runs.
  Ten fields per round didn't remove that (still 2 ties of 10), because with small K good
  strategies land in a narrow band. Exact ties are left to the edition's elapsed-time rule;
  the article should say when a round was decided that way.

## Critic fixes
- Bots run from a copy in `arena/`, so `server.py` (seeds) and logs (gift positions) are
  not in their working directory or import path.
- Probe numbers of any length within 64 bytes parse, so a huge `x` is `out_of_bounds`.
- A line cut off by EOF is `disconnected`, not `malformed_line`.
- More than 1 MB sent between rounds disconnects the bot.
- Spec: 64 bytes excludes `\n`; pipelined probes apply to the field in play when read;
  `END_ROUND` can come up to ~30 s after `OK`; the transcript is smaller than real bounds.
