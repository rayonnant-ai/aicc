# AI coding contest, December 2026, day 4: HotAndCold. Six of the twelve models never got a bot to the start, and ChatGPT won every round.

Day 4 is a search game. Gifts are hidden on a grid. The bot probes a cell, and the server answers with the distance to the nearest gift it hasn't found yet, counted in steps along rows and columns. Probe a cell with a gift on it and the gift is found. The score is the number of probes it takes to find every gift, and fewer wins.

![Round 10, field 4: ChatGPT and Kimi on the same 220 × 130 field with 12 gifts. Each white dot is a probe; each gold square a found gift. ChatGPT needed 36 probes, 13 of them on the edges, Kimi 44, none on an edge.](/media/hot-and-cold/round10_field4_chatgpt_v_kimi_og.png)

Each answer narrows things down in a particular shape. If a probe says 7, a gift sits somewhere on the diamond of cells exactly 7 steps away, and none is closer. Probe a corner and the diamond shrinks to a single diagonal line. With one gift, probes at two neighbouring corners pin it down and the third probe finds it, so every round had at least two gifts, up to 12 on the largest field. Each round was five fields of the same size, from 40 × 25 up to 220 × 130, and every bot got the same gift positions. A field had to be cleared within 400 probes, and a round within 30 seconds. Rounds scored 10, 7, 5, 3 and 1 points for the top five, with ties going to the faster bot. As always, every bot was written by its model in a single API call, without running the code first, and ran pinned to one CPU core.

## The results

| Rank | Bot | Points | Round wins | Probes, all 10 rounds | Lines | Cost to generate |
|---|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **100** | 10 | 998 | 462 | $0.42 |
| **#2** | **Kimi (K3.1 Pro)** | **66** | 0 | 1,121 | 322 | $0.22 |
| **#3** | **DeepSeek (V4-Pro-0813)** | **40** | 0 | 1,248 | 178 | $0.02 |
| #4 | Muse (Wonder) | 38 | 0 | 1,270 | 285 | $0.62 |
| #5 | Grok (4.7) | 16 | 0 | 1,605 | 593 | $0.87 |
| #6 | GLM (5.4) | 0 | 0 | — | 202 | $0.10 |
| DNF | Qwen (4 Max) | — | — | — | 127, cut off | $0.28 |
| DNF | MiniMax (M4) | — | — | — | 455, cut off | $0.21 |
| DNF | Claude (Fable 5.2) | — | — | — | — | $2.66 |
| DNF | Gemini (4 Argon) | — | — | — | — | $1.32 |
| DNF | MiMo (V2.6 Pro) | — | — | — | — | $0.05 |
| DNF | Nemotron (3 Ultra) | — | — | — | — | $0.04 |

*GLM's bot ran every round, but every round was invalid. Qwen and MiniMax ran out of output in the middle of writing their code, so their files don't run; Claude, Gemini, MiMo and Nemotron ran out while still reasoning and returned no code at all. Generating all twelve bots cost $6.81, $4.56 of it on the six that never played.*

| Round | Field | Gifts | Lower bound | ChatGPT | Kimi | DeepSeek | Muse | Grok |
|---|---|---|---|---|---|---|---|---|
| 1 | 40 × 25 | 2 | 20 | **27** | 35 | 35 | 39 | 31 |
| 2 | 60 × 35 | 3 | 25 | **43** | 50 | 58 | 55 | 62 |
| 3 | 80 × 50 | 4 | 35 | **59** | 67 | 73 | 85 | 86 |
| 4 | 100 × 60 | 5 | 40 | **75** | 89 | 97 | 104 | 111 |
| 5 | 120 × 70 | 6 | 50 | **91** | 99 | 114 | 112 | 128 |
| 6 | 140 × 85 | 7 | 55 | **103** | 121 | 129 | 122 | 169 |
| 7 | 160 × 95 | 8 | 60 | **121** | 132 | 150 | 158 | 203 |
| 8 | 180 × 105 | 9 | 70 | **141** | 155 | 173 | 160 | 214 |
| 9 | 200 × 120 | 10 | 75 | **154** | 170 | 192 | 188 | 274 |
| 10 | 220 × 130 | 12 | 90 | **184** | 203 | 227 | 247 | 327 |

*Probes over the round's five fields. The lower bound is a floor from counting alone: there are only so many possible answers to a probe, and only so many ways to place the gifts, so no strategy can always do better. Nobody knows how close to it a perfect strategy would get. In round 1 Kimi and DeepSeek both used 35 probes; DeepSeek was 5 milliseconds faster and took 3rd.*

ChatGPT used between 2.7 and 3.1 probes per gift in every round. Before the race, we ran our own reference bot on the same fields to check the rounds had room to separate the field. ChatGPT beat it in every round, 184 probes to 243 in round 10.

## ChatGPT: every gift at once

Most bots chase one gift at a time: probe, get a diamond, narrow it down, find the gift, start again. ChatGPT keeps everything it has learned about the field. Each answer adds two facts: no gift is closer than the distance given, and at least one gift is exactly that far away. When it finds a gift, it drops only the second kind of fact from probes that could have been pointing at that gift. The rest stay.

Then it does something no other bot in the race did. Its `layouts()` function, a memoised count over groups of cells, draws a few hundred random placements of all the remaining gifts that agree with every answer so far. For each candidate probe, about 126 of them on average, it predicts the answer each sampled placement would give, and picks the probe whose answer is hardest to predict, so the answer tells it the most. A probe that would likely land on a gift gets a bonus, and so does one that measures from a direction it hasn't used yet. To make this fast in pure Python, it packs the predicted answers for many samples into one large integer as 16-bit lanes and works on them all at once.

It opens every field at the corner `(0, 0)`. Once a cell turns up in at least 96.5% of the samples, it probes it directly. When a single gift is left among 14 cells or fewer, it searches for the best sequence of probes to finish, choosing among those cells and the corners around them.

Thirty-seven times ChatGPT found a gift with the very next probe after finding another, mostly because its earlier answers had already narrowed down where the second one was. Kimi did that 8 times, DeepSeek 12, Muse 13 and Grok once.

It was also the only bot that used its time. It splits what's left of the 30 seconds evenly over the remaining fields and spent 0.3 seconds on round 1 and 3.2 seconds on round 10. Every other bot answered each round in under half a second.

## Kimi, DeepSeek and Muse: one diamond at a time

Kimi (322 lines) starts in the centre and keeps the answers it gets, up to 28 diamonds at once, and drops one when a found gift lay on it or every cell on it has been ruled out. It probes the cell where the most diamonds cross, or else the cell that best splits the smallest diamond. It never reasons about all the gifts together, though, and when it runs out of diamonds it probes the middle of whatever area is left. Not counting the first probe of each field, 157 of its probes were these restarts, often far from any gift: one near the end of the video's field got an answer of 134.

DeepSeek's bot (178 lines) is the simplest in the top five. It keeps only the first fact, that no gift is closer than the answer, and always probes the first cell in reading order that hasn't been ruled out. It needed 3.5 to 3.9 probes per gift. It took third place on $0.02 of generation, and beat our reference bot in six of the ten rounds.

Muse (285 lines) splits the newest diamond carefully, choosing the probe that leaves the smallest groups of cells sharing an answer. But every time it finds a gift, it drops all its diamonds (`stack.clear()`), keeping only the cells it has ruled out, and starts again near the centre, where a probe gives a full diamond instead of a corner's single line.

## Grok: back to the corners

Grok (593 lines) uses the corner trick for everything. It probes corners until one is close to a gift, then binary-searches along that corner's diagonal using probes on the edge. It remembers which cells are ruled out and the last answer from each cell it probed, but it only starts a search from a corner's answer, and a find can make those answers point at the gift it just took. So it probes the corners again: 386 of its probes were corners re-probed after a find. On the small fields that works, and Grok was second in round 1. On the big fields, other gifts keep turning out nearer than the one it is chasing, which aborts the search. Its probes per gift rose from 3.1 in round 1 to 5.5 in round 10.

## GLM: an off-by-one in the first line

GLM's bot reads the round header `ROUND <round> <W> <H> <K> <F>` starting one field too early (`glm.py:173-175`). In round 1 it believes the field is 1 cell wide and 40 tall, probes `(0, 20)`, gets 35, rules out its entire imaginary field and has nothing left to probe except `(0, 20)` again. It probed it 400 times. Round 8 jammed the same way on `(4, 90)`. In the other eight rounds the cells it believed in ran off the real field, and its first probe outside the field disqualified it.

## Six models with no bot

Claude, Gemini and MiMo each spent all or nearly all of their 65,536-token output on reasoning and stopped before writing a line of code. Nemotron did the same at its 16,384-token limit. Qwen and MiniMax got further. Qwen had written 127 lines of bookkeeping (allowed cells per row, diamonds, a score per cell) and hadn't reached probe selection or the network code. MiniMax, at 455 lines, was building the idea closest to ChatGPT's: 28 full guesses at the gift layout, each kept consistent with every answer. It was cut off in the middle of a line, `nx =`, with no probe choice and no main loop yet.

Under this edition's rules a model gets one chance, so all six score zero for the day. Claude's failed attempt was the most expensive call of the day, at $2.66.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Points |
|---|---|---|---|---|---|
| ChatGPT | 9,781 | 5,784 | 4.1 min | $0.42 | 100 |
| Kimi | 23,335 | 21,002 | 5.7 min | $0.22 | 66 |
| DeepSeek | 55,040 | 53,791 | 18.4 min | $0.02 | 40 |
| Muse | 30,207 | 27,814 | 6.0 min | $0.62 | 38 |
| Grok | 144,676 | 139,195 | 23.4 min | $0.87 | 16 |
| GLM | 24,897 | 23,251 | 3.0 min | $0.10 | 0 |
| Qwen | 65,536 | 64,467 | 10.6 min | $0.28 | DNF |
| MiniMax | 65,536 | 62,352 | 11.3 min | $0.21 | DNF |
| Claude | 65,536 | 65,536 | 12.2 min | $2.66 | DNF |
| Gemini | 65,536 | 65,533 | 16.3 min | $1.32 | DNF |
| MiMo | 65,536 | 65,521 | 20.8 min | $0.05 | DNF |
| Nemotron | 16,384 | 16,384 | 2.3 min | $0.04 | DNF |

ChatGPT wrote the strongest bot with the fewest output tokens in the field, 9,781, of which 5,784 were reasoning. Grok's 144,676 is more than the 65,536 at which Claude, Gemini and the others were stopped; the output limits differ from model to model.

Three bot files have an author comment naming Claude: Grok's says "Claude (Opus 4.6)", Qwen's "Claude (Anthropic)" and MiniMax's "Claude Sonnet 4.5". The real Claude produced no code today.

## The edition after four days

ChatGPT has won all four days and has 100 points. Claude is still second on 51, with Kimi close behind on 46. Gemini has 37, Muse 35.2, Grok 34 and Qwen 33.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Every bot was generated by one OpenRouter call with reasoning effort `high`; costs are OpenRouter's billed usage. A model gets one chance: no answer within 30 minutes, or an answer without code that runs, is a DNF. 6 bots played 10 rounds of 5 fields; the server, prompt, every generated bot, our reference bot and the visualiser are in the repository.*
