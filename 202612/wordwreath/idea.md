# WordWreath — design (December 2026, Day 3)

## Task
Build the longest closed wreath of words.

- A round gives an overlap `k` and a list of `N` distinct lowercase words.
- A wreath is a sequence of words `w_1 … w_m` (m ≥ 1) from the list in which the last `k`
  letters of each word are the first `k` letters of the next word, and the last `k`
  letters of `w_m` are the first `k` letters of `w_1`.
- No word may appear twice. Each **joint** (the shared `k`-letter string between a word and
  the next) may appear only once.
- **Score:** the sum of the lengths of the words in the wreath. Higher wins.

As a graph: nodes are `k`-letter strings, each word is an edge from its first `k` letters to
its last `k` letters, weighted by its length. A wreath is a simple cycle (the joint rule
means no node repeats), and the task is the maximum-weight simple cycle: NP-hard, with no
easy ceiling.

## Changes from the slate
- `k` is 2 or 3, never 1. With `k = 1` there are only 26 joints; a branch-and-bound search
  finds the optimum in well under a second, so many bots would tie and the clock would
  decide the round (the SquishyWordBits failure the slate wanted to avoid).
- Words are 3–20 letters and at least `k + 1` letters long, so no word is a bare joint.

## Format
- Solo, 10 rounds, played serially, all bots at once on the same instance.
- 20 s wall-clock per round, from the last word sent to the bot's `END` received.
  10 s registration window.
- Per-round points 10/7/5/3/1/0 by rank among valid submissions. Ties on score broken by
  earlier `END` (elapsed time), per the edition rules.
- Final standings: total points, then 1st-place count, then total elapsed time over rounds
  that scored points.

## Protocol
```
ROUND <r> <k> <N>
<word>                 × N
```
Bot replies with the wreath, one word per line in order, then `END`.
Server replies `OK <score> <m>` or `INVALID <reason>`, then `END_ROUND <r>`.
After round 10, `TOURNAMENT_END`.

## Instances (hidden from bots)
Random samples of the 370,105-word English list used in SquishyWordBits (`words.txt`),
seeded per round. Five k=2 rounds (3k–18k words) and five k=3 rounds (10k–30k words); see ROUND_PLAN.
Every round is checked to contain at least one wreath.

## Ceiling check (the edition's solvability rule, adapted to a solo optimisation)
The worry here is not a solved game but a round where every decent bot reaches the same
optimum and the clock decides. Before freezing: compute an upper bound per round (cycle
cover relaxation: each joint keeps its best outgoing and best incoming word) and run a
strong reference search for 17 s with different seeds. The bound turned out loose (the
reference reaches 17–65% of it), so the useful signal is variance: the reference's score
changes from seed to seed in every round, and naive scores 5–15% of the reference. No
round looks saturated.
