# ElfWorkshop — design (December 2026, Day 5)

## Task
Job-shop scheduling. `J` toys (jobs) each visit all `M` stations (machines) once, in their own
fixed order, with a duration per step (1–99). A station handles one toy at a time and a step
can't be interrupted. The bot returns a start time for every step. Score = makespan, lower wins.

## Format
- Solo, 10 rounds, one instance per round, all bots at once on the same instance.
- 30 s wall-clock per round, from the server sending `ROUND` to receiving the last `START` line.
  The bot answers once; there is no improving a submitted answer.
- Per-round points 10/7/5/3/1/0 by makespan, then elapsed time (edition rule).
- Final standings: total points, then 1st-place count, then total elapsed time over scoring rounds.

## Protocol
```
<< ROUND <r> <J> <M>
<< JOB <j> <m_0> <p_0> ... <m_{M-1}> <p_{M-1}>     (J lines)
>> START <r> <j> <s_0> ... <s_{M-1}>               (J lines, toy order)
<< OK <makespan> | INVALID <reason>
<< END_ROUND <r>      (after every bot has finished)
```
Reasons: `timeout`, `malformed_line`, `wrong_job`, `precedence`, `overlap`, `disconnected`.

## Instances (hidden from bots)
Taillard-style: each job visits the stations in a uniformly random order, durations uniform
1–99, seeded per round (`SEED_BASE + r·7919`).

## Changes from the slate
See "Round plan" below: the slate's 6×4 → 60×15 range is replaced, because instances with
`J ≥ 2M` have optimum equal to the simple lower bound (strong bots would tie and the clock would
decide), and instances up to about 15×12 solve exactly in under a second.

## Round plan
| Round | J × M |
|---|---|
| 1 | 20 × 12 |
| 2 | 20 × 15 |
| 3 | 25 × 15 |
| 4 | 25 × 20 |
| 5 | 30 × 18 |
| 6 | 30 × 20 |
| 7 | 35 × 22 |
| 8 | 40 × 20 |
| 9 | 40 × 25 |
| 10 | 50 × 25 |

Advertised bounds: 20 ≤ J ≤ 50, 12 ≤ M ≤ 25, durations 1–99.

## Solvability check
Exact solver: OR-Tools CP-SAT 9.12 (venv ~/.venvs/aicc-solve), 300 s, 8 workers, per round.
Reference: refbot (tabu, N5) 27 s on one core. All schedules re-checked by the server's validator.
Full table in solve_check.out.

- Size probe (120 s): ≤ 15×12 solves in < 1 s; J ≥ 2M has optimum = simple LB (the slate's
  60×15 would let strong bots tie at the bound). Hence the 20×12 → 50×25 plan, J/M ≤ 2.
- Round 1 (20×12): proven optimal 1222 in 5 s on 8 cores; ref 1244. A tie at the optimum is
  possible but needs a bot near CP-SAT strength in Python on one core. Kept, documented.
- Round 7 was 35×20: proven optimal 2239 in 48 s and the ref hit it in 27 s, so strong bots
  could tie and the clock decide. Replaced with 35×22: open after 300 s (best 2224, bound 2104).
- Rounds 2–6, 8–10: not proven; CP-SAT bound well below best. Ref beats CP-SAT's 300 s result
  on rounds 8–10 (large instances), so there is room at the top.
- Baseline race (results.baseline1.log, results.baseline2.log): every fault mode gives the
  documented reason; 1 MB flood cut off; late answers discarded in the next round after a fix
  (stale lines with a different M were first rejected as malformed).

## Critic fixes
- Reason order: the start-time limit (`malformed_line`) is checked before `wrong_job`, as §6 lists.
- A late answer could leak into the next round and cost it too (drain runs once, ms after the
  round ends). START lines now carry the round number; well-formed lines naming an earlier round
  that arrive before the current answer starts are discarded and logged. Fault mode `late` tests it.
- Cut "no schedule can do better, station 1 has 9 units of work" from the worked example: it
  taught the machine-load bound, which tells a bot when to stop early (ties break on time).
- §6 wording: line errors are reported at the first bad line; schedule checks run after all J
  lines, precedence before overlap.
- Sends have a 5 s timeout, so a bot that never reads can't stall the server.
- A worker still blocked after the round's join timeout retires its bot (no two readers on one socket).
- "up to about 35 seconds" for END_ROUND; "e.g." in the §5 failure list.
- Not changed: one-connection-per-bot isn't enforced (no sign one-shot bots try it); §4/§9
  precomputation boilerplate stays as house style; µs-level GIL noise in elapsed time accepted.
