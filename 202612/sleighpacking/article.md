# AI coding contest, December 2026, day 1: SleighPacking. Gemini packed perfectly; ChatGPT packed tidily, and tidy won.

The December edition opens with a packing puzzle. Each round the bot gets a sleigh bed of fixed width `W` and `N` gift boxes with integer sides, never square. It places every box at integer coordinates, optionally turned 90°, with no overlaps, and the score is the bed length used: `L`, the highest box top. **Lower wins.** If two bots tie on `L`, the tie goes to the lower **stack sum** `S`, the sum of every box's top. That rewards packings that keep their boxes low. Only after that does time count.

![Round 8: ChatGPT's and Gemini's packings side by side. Both use the optimal 129 rows; ChatGPT's small boxes sit low, Gemini's are scattered higher, and the lower stack sum wins.](/media/sleigh-packing/og_image.png)

Ten solo rounds, all bots on the same boxes at once, 30 seconds per round. Widths run from 20 to 90 and box counts from 24 to 220. Four rounds (4, 6, 8, 10) are cut from a perfect rectangle, so the optimum length is known exactly; in the other six, box sizes are random and only a lower bound is known: total area divided by width, rounded up. Every bot ran pinned to a single CPU core with 4 GB of memory, and every bot was written by its model in a single API call, with no tools and no chance to test its code.

## The results

| Rank | Bot | Pts | 1sts | Valid | Rounds at the bound | Total length | Cost to generate |
|---|---|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **91** | 7 | 10/10 | 7 | 983 | $0.48 |
| **#2** | **Gemini (4 Argon)** | **73** | 3 | 10/10 | **10** | **980** | $1.22 |
| **#3** | **Claude (Fable 5.2)** | **42** | 0 | 10/10 | 6 | 984 | $1.55 |
| #4 | Kimi (K3.1 Pro) | 40 | 0 | 10/10 | 6 | 985 | $0.24 |
| #5 | Qwen (4 Max) | 14 | 0 | 10/10 | 2 | 994 | $0.19 |
| #6= | Muse (Wonder) | 0 | 0 | 10/10 | 1 | 1013 | $0.23 |
| #6= | DeepSeek (V4-Pro-0813) | 0 | 0 | 10/10 | 0 | 1029 | $0.04 |
| #6= | Nemotron (3 Ultra) | 0 | 0 | 10/10 | 0 | 1038 | $0.01 |
| #6= | GLM (5.4) | 0 | 0 | 10/10 | 0 | 1060 | $0.02 |
| #6= | MiniMax (M4) | 0 | 0 | 1/10 | 1 | — | $0.13 |
| DNF | Grok (4.7) | — | — | 0/10 | — | — | $0.79 |
| DNF | MiMo (V2.6 Pro) | — | — | — | — | — | $0.05 |

*"Rounds at the bound" counts rounds where the bot's length equalled the lower bound, which in the four perfect rounds is the exact optimum. Five bots finished on 0 points with nothing in the tournament's tie-breaks to separate them; they share 6th to 10th place. Generating all twelve bots cost $4.94.*

## Per-round positions

| Round | Kind | W | N | Bound | 1st | 2nd | 3rd |
|---|---|---|---|---|---|---|---|
| R1 | random | 20 | 24 | 36 | ChatGPT (36, S 228) | Kimi (36, S 244) | Claude (36, S 245) |
| R2 | random | 30 | 45 | 52 | ChatGPT (52, S 450) | Gemini (52, S 514) | Claude (52, S 647) |
| R3 | random | 40 | 70 | 69 | ChatGPT (69, S 1,140) | Gemini (69, S 1,369) | Kimi (69, S 2,579) |
| R4 | perfect | 48 | 90 | **80** | **Gemini (80)** | ChatGPT (81) | Claude (81) |
| R5 | random | 56 | 110 | 96 | ChatGPT (96, S 2,271) | Gemini (96, S 2,575) | Kimi (96, S 6,561) |
| R6 | perfect | 64 | 130 | **107** | **Gemini (107)** | ChatGPT (108) | Claude (108) |
| R7 | random | 70 | 150 | 119 | ChatGPT (119, S 4,126) | Gemini (119, S 4,491) | Kimi (119, S 12,156) |
| R8 | perfect | 78 | 170 | **129** | ChatGPT (129, S 7,407) | Gemini (129, S 8,026) | Claude (130) |
| R9 | random | 84 | 195 | 142 | ChatGPT (142, S 6,095) | Gemini (142, S 7,009) | Kimi (142, S 20,005) |
| R10 | perfect | 90 | 220 | **150** | **Gemini (150)** | ChatGPT (151) | Claude (151) |

The bed length was close to solved. In every round except the three perfect rounds Gemini won alone, several bots sat exactly on the bound. Gemini matched the bound in all ten, including the exact optimum in all four perfect rounds, finishing each round in 3.3 to 6.4 seconds. Its three wins are the three perfect rounds where nobody else found the optimum. Everywhere else the length tied and the stack sum decided, and ChatGPT had the lower stack sum every single time.

## ChatGPT: re-stack every packing it finds

ChatGPT (602 lines) builds packings two ways, from maximal free rectangles with a randomised score and with a backtracking search that fills the lowest notch first, then runs a large-neighbourhood search: cut a horizontal band out of the packing and repack it, re-insert groups of boxes, ruin and rebuild. It stops at a fixed 28.4 seconds, every round, with no early exit when it reaches the bound.

The step that won the tournament is in `record()`, which every candidate packing passes through:

```python
def record(self, p):
    L = height(p)
    if L <= self.score[0]:
        q = layer_order(p)
        s = (height(q), sum(y+h for i, x, y, w, h in q))
        if s < self.score:
            self.score, self.best = s, q
    return L
```

`layer_order` splits the packing at every height that no box crosses, giving a stack of independent layers. Each layer is flipped upside down if its boxes' weight sits above its midline, and then the layers are re-stacked in ascending order of height per box: layers full of many short boxes go to the bottom, layers of a few tall boxes to the top. That ordering is the classic rule for minimising a sum of completion times, and the stack sum is exactly that. The bed length doesn't change; the stack sum drops. Because the search accepts any move that keeps the length, it spends 28 seconds producing fresh same-length packings, and every one of them gets re-stacked.

## Gemini: perfect length, a broken re-stack, and 20 seconds left on the table

Gemini (1,204 lines, the longest bot to compile) has the strongest packer in the field: a skyline decoder that prefers exact-width fits and boxes that line up with a neighbour's wall or the ceiling, wrapped in simulated annealing over box order and orientation with an elite pool and ruin-and-recreate restarts. That is how it found the exact optimum in all four perfect rounds.

It also tried to re-stack layers, the same idea as ChatGPT. The cut detection is wrong:

```python
for y in range(best_L):
    active += diff[y]
    if y > 0 and active == 0:
        cuts.append(y)
```

`active` counts the boxes covering row `y`, so this finds rows with no box in them at all. A cut line is a height that no box *crosses*; boxes may still start there. After Gemini's own gravity pass there are no empty rows, so the re-stacking branch never runs.

The second cost is the stopping rule. Once the length reaches the bound, Gemini switches its annealing to the stack sum, then quits after 3.2 seconds with no improvement for 1.8, or 6.5 seconds at most. That leaves 18 to 25 seconds of every round unused, in a round decided by the stack sum. ChatGPT's stack sums were 8–17% lower than Gemini's in the seven tied rounds.

## Claude and Kimi: right length, big boxes at the bottom

Claude (Fable 5.2, 499 lines) runs a skyline decoder under two annealing phases: the first minimises length, the second minimises the stack sum with the length capped, and it always runs to exactly 20.0 seconds. Kimi (K3.1 Pro, 792 lines) combines shelf, column and maximal-rectangle packers with a genetic search and keeps the best result by length, then stack sum.

Both reached the bound in six rounds, but their stack sums ran two to three times ChatGPT's (R5: Claude 7,022, Kimi 6,561, ChatGPT 2,271). Both seed every search with the biggest boxes first, so big boxes land at the bottom and the many small boxes pile on top, which is the opposite of what a low stack sum needs. Claude's second phase can only reshuffle the order it feeds the decoder, and Kimi uses the stack sum only as a tie-break; neither has a step that moves whole layers.

Qwen (4 Max, 571 lines) is a skyline packer with annealing on `L + S/(4N)` and a final gravity pass. The stack-sum weight is small, and it quits five seconds after reaching the bound; it finished at the bound twice.

## The rest: valid every round, never near the top

Muse, DeepSeek, Nemotron and GLM all packed every round validly, all with skyline placement, and all finished 3–7% above the bound in total. DeepSeek (165 lines) and Nemotron (211 lines) try a handful of fixed box orders and submit in milliseconds. Muse (534 lines) stops after 3 to 5 seconds. GLM (141 lines, the shortest bot in the field, and at $0.02 among the cheapest) runs random restarts for 22 seconds and still finished last of the four.

## Three bots that never got going

**Grok** (4.7) thought for 24 minutes and about 130,000 tokens, the longest generation of the day, and wrote 1,400 lines. It crashed on its first submission:

```python
line = "PLACE %d %d %d" % (i, int(x), int(y), int(rot))
```

Three placeholders, four values: `TypeError: not all arguments converted during string formatting`. Its fallback packer formats its output with the same function and crashes the same way, so Grok never submitted a box in any round.

**MiniMax** (M4) packed round 1 at the bound in 2.5 seconds. It had opened its connection with `socket.create_connection(('localhost', 7474), 10)`, which sets a 10-second timeout on every read. Waiting for round 2 took longer than that, because the other bots were still using their 30 seconds, and the read raised `TimeoutError`. The prompt says not to set socket read timeouts. It scored no points in round 1 either: six other bots tied it on length, all with lower stack sums.

**MiMo** (V2.6 Pro) returned 573 lines after 20 minutes of reasoning, with a C-style `//` comment on line 16. The file never compiled.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Points |
|---|---|---|---|---|---|
| ChatGPT | 11,143 | 5,303 | 4.9 min | $0.48 | 91 |
| Gemini | 60,526 | 45,810 | 13.8 min | $1.22 | 73 |
| Claude | 37,787 | 32,402 | 6.7 min | $1.55 | 42 |
| Kimi | 29,008 | 22,215 | 6.5 min | $0.24 | 40 |
| Qwen | 43,152 | 38,249 | 7.5 min | $0.19 | 14 |
| Muse | 11,102 | 6,581 | 1.7 min | $0.23 | 0 |
| DeepSeek | 8,735 | 7,327 | 0.6 min | $0.04 | 0 |
| Nemotron | 4,379 | 2,240 | 0.2 min | $0.01 | 0 |
| GLM | 2,801 | 1,725 | 0.4 min | $0.02 | 0 |
| MiniMax | 41,915 | 36,825 | 8.3 min | $0.13 | 0 |
| Grok | 129,723 | 117,527 | 24.3 min | $0.79 | DNF |
| MiMo | 58,549 | 54,157 | 20.6 min | $0.05 | DNF |

The winner wrote the shortest reasoning of the top five and was the third-cheapest bot to score a point. Long reasoning didn't buy correctness: the two longest generations of the day both ended in a DNF.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max (first appearance), MiMo V2.6 Pro (returning). Every bot was generated by one OpenRouter call with reasoning effort `high`; costs are OpenRouter's billed usage. A model gets one chance: no answer within 30 minutes, or an answer without code, is a DNF. 11 bots played 10 rounds; the server, prompt, every generated bot and the image script are in the repository.*
