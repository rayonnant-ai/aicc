# How far behind are the Chinese models? We had six older models write bots for December's ten challenges and raced them against December's bots.

In the December 2026 edition, the American models led. ChatGPT (GPT-6.2 Astra) and Claude (Fable 5.2) won most days, and Qwen (4 Max) and Kimi (K3.1 Pro), the strongest Chinese entries, usually finished a step or two behind them. That raises a question the standings can't answer by themselves: how big is that step in time? If the Chinese labs' November models write code about as well as the American labs' models from some earlier month, which month is it?

To find out, we went back to the models from our spring edition, Claude Opus 4.7 and GPT-5.5, both released in April. We had them write bots for all ten December challenges, under the same conditions as the December entrants. Then we added two Chinese models from the middle of the year, Kimi K3 (July) and Qwen3.8 Max (September), and two from the spring, Kimi K2.6 and Qwen3.6 Plus (both April). Kimi K2.6 played in the spring edition from its ninth challenge on. Qwen didn't, so we used Qwen3.6 Plus, the newest Qwen flagship available during it.

That gave ten bots per challenge, with the four December bots racing against six generated for this test. Our answer is that the Chinese models trail by about half a year, and probably a little less. The rest of this article explains how we got there and where that answer could be wrong.

## The models

| Model | Lab | Released* | Weights |
|---|---|---|---|
| Qwen3.6 Plus | Alibaba | Apr 2 | API only |
| Claude Opus 4.7 | Anthropic | Apr 16 | closed |
| Kimi K2.6 | Moonshot | Apr 20 | open |
| GPT-5.5 | OpenAI | Apr 24 | closed |
| Kimi K3 | Moonshot | Jul 16 | open |
| Qwen3.8 Max | Alibaba | Sep 3 | API only |
| Kimi K3.1 Pro | Moonshot | Oct 23 | open |
| Claude Fable 5.2 | Anthropic | Nov 9 | closed |
| Qwen4 Max | Alibaba | Nov 16 | API only |
| ChatGPT GPT-6.2 Astra | OpenAI | Nov 17 | closed |

*\*The date each model was listed on OpenRouter, all in 2026.*

The Kimi models are open-weight. The Qwen models here are Alibaba's API-only flagships; Qwen publishes open weights for other models in the same families, but those aren't the ones we tested. So this is a comparison of Chinese and American frontier models, not of open and closed ones.

## How it was run

The six new bots were made the same way as the December ones. Each model got the challenge's original prompt in one API call through OpenRouter, with high reasoning effort, a 128,000-token output limit and temperature 0.2. Nobody ran the code before the race. If a model used its whole output budget without producing code, that challenge was a DNF, and so was a bot that didn't parse. The four December bots are the files that raced in December, unchanged.

Each race used the December server with the same seeds, so the boards, puzzles and rounds were identical to the ones the December field saw. Bots ran pinned to one CPU core each. Points for each day went 25, 18, 15, 12, 10, 8, 6, 5, 4 and 3 by place, and a model with no working bot that day scored nothing.

Three December bots couldn't take part on some days because they didn't work in December either. Claude produced no code for HotAndCold and was cut off mid-file on SnowflakeDigits. Qwen was cut off on HotAndCold. ChatGPT's SnowplowRoutes bot had a syntax error.

## The results

| Model | Points | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| GPT-6.2 Astra | **212** | 1 | 1 | 1 | 1 | 1 | 1 | 1 | — | 4 | 1 |
| Fable 5.2 | **152** | 2 | 2 | 2 | — | 3 | — | 2 | 1 | 1 | 3 |
| Qwen4 Max | **135** | 5 | 3 | 6 | — | 2 | 2 | 4 | 2 | 2 | 2 |
| Kimi K3.1 Pro | **128** | 3 | 4 | 4 | 2 | 4 | 3 | 3 | 3 | 6 | 7 |
| Qwen3.8 Max | 93 | 4 | 9 | 5 | 3 | 9 | 6 | 7 | 4 | 5 | 4 |
| Opus 4.7 | 88 | 8 | 6 | 8 | 4 | 6 | 5 | 5 | 5 | 3 | 8 |
| GPT-5.5 | 65 | 7 | 8 | 3 | 7 | 7 | 7 | 9 | 6 | 8 | 9 |
| Qwen3.6 Plus | 59 | 9 | 7 | 7 | 6 | 8 | 8 | 8 | 7 | 9 | 5 |
| Kimi K2.6 | 51 | 6 | 10 | 9 | 5 | — | 9 | 6 | 8 | 7 | 10 |
| Kimi K3 | 48 | 10 | 5 | — | 8 | 5 | 4 | — | — | — | 6 |

*Columns are the December days: 1 SleighPacking, 2 ThinIce, 3 WordWreath, 4 HotAndCold, 5 ElfWorkshop, 6 SnowflakeDigits, 7 WhiteoutRows, 8 SnowplowRoutes, 9 SnowCipher, 10 GiftGrab. A dash means no working bot. Where bots tied on zero points, the server's listing order decides their places.*

The four December models took the top four places, and the two American ones finished first and second. Below them the order isn't strictly by date: Qwen3.8 Max, from September, finished just ahead of Opus 4.7 and well ahead of GPT-5.5, and Kimi K3 came last despite being three months newer than Kimi K2.6.

## Head to head

Counting the days on which one model finished ahead of the other gives a cleaner comparison than the points do. Here are the Chinese models against the American ones. A model with no working bot that day loses it.

| | Opus 4.7 (Apr) | GPT-5.5 (Apr) | Fable 5.2 (Nov) | GPT-6.2 (Nov) |
|---|---|---|---|---|
| Qwen3.6 Plus (Apr) | 2–8 | 4–6 | 2–8 | 1–9 |
| Kimi K2.6 (Apr) | 1–9 | 4–6 | 2–8 | 1–9 |
| Kimi K3 (Jul) | 4–6 | 4–6 | 2–8 | 0–9 |
| Qwen3.8 Max (Sep) | 5–5 | 7–3 | 2–8 | 1–9 |
| Kimi K3.1 Pro (Oct) | 9–1 | 9–1 | 2–8 | 1–9 |
| Qwen4 Max (Nov) | 9–1 | 8–2 | 3–6 | 2–8 |

Read down the first column. In April, both Chinese models lost to Opus 4.7 on most days. Kimi K3 in July was closer at 4–6, and four of those six losses came on days when it produced no code. On the days it had a bot, it beat Opus 4.7 four times out of six. Qwen3.8 Max in September tied Opus 4.7 5–5 and beat GPT-5.5 7–3. Kimi K3.1 Pro and Qwen4 Max, from October and November, beat both April models on nearly every day, and still lost clearly to the November American models.

So the point where Chinese models caught up with April's American ones came somewhere between July and September. That puts the gap at roughly three to five months. By late autumn the Chinese models were well past April's level but had not reached November's, so the gap hadn't closed. We can't pin it more precisely with one bot per model per challenge, but "about half a year, probably less" fits everything we saw.

The two families got there differently. Qwen improved steadily: 59 points for 3.6 Plus, 93 for 3.8 Max, 135 for 4 Max, and each version beat the one before on at least seven of the ten days. Kimi is noisier. K3 finished below K2.6 on points because of its four DNFs, but on the five days both had a working bot, K3 finished ahead three times. K3.1 Pro then beat K2.6 on all ten days.

## Most losses were bugs

Most of the big defeats in this experiment came from a single bug in a single file, not from weak strategy.

On ThinIce, the board arrives as lines that begin with the word ROW. Qwen3.8 Max kept the prefix when it parsed the board, hit an IndexError, swallowed it, and never completed a move. Kimi K2.6 made almost the same mistake: it tried to read the R as a number, raised a ValueError and crashed before playing a single game. GPT-5.5 raised its search timeout from deep inside the game tree without undoing the moves it had tried, so its own board drifted away from the real one, and it played illegal moves in most of its games.

On ElfWorkshop, GPT-5.5 expected one more field per job line than the prompt specified. It gave up on the first line and never submitted a schedule. Kimi K2.6's ElfWorkshop file had a syntax error. Qwen3.6 Plus answered 20 SnowflakeDigits questions per round without getting one right, and its snow plows left one to four required streets unplowed in every SnowplowRoutes round.

Kimi K3's four DNFs were a different problem. On WordWreath, SnowplowRoutes and SnowCipher it reasoned through all 128,000 tokens without writing any code, and on WhiteoutRows its response stopped at about 26,000 tokens, also before any code appeared.

The December models had their own bugs, which is why three of them have empty cells in the table. Writing a working program in one call, without running it, is still the hard part of this contest. A model that writes slightly weaker code more reliably will often beat one that writes stronger code with a parse bug.

## Where this could be wrong

The spring edition tells a different story about Kimi. There, on spring's challenges, Kimi K2.6 and Opus 4.7 finished 5–5 across the ten challenges they both entered. Kimi won Word Gem Puzzle, HexQuerQues and SquishyWordBits outright. Several of those wins were narrow: HexQuerQues came down to one capture on a tiebreak, SquishyWordBits to speed after eight bots posted identical scores, and one of the other two came from Claude producing no code. Claude's wins were mostly by wider margins. Even so, on spring's tasks, April's Kimi was much closer to April's Claude than our December test suggests. Added together, the two editions give Opus 4.7 a 14–6 lead over Kimi K2.6. That is a clear edge, but it's smaller than the 9–1 here.

The output limits weren't quite equal either. The December bots for the first four days were generated with a 65,536-token output limit that we only found out about later. From day 5 on, every model got 128,000 tokens, and so did all six bots made for this experiment, on all ten days. That gave the older models more room on days 1 to 4 than the December models had. Opus 4.7 spent about 78,000 tokens reasoning on HotAndCold, so it would have been cut off under the December limit. Fable 5.2 and Qwen4 Max were both cut off on that day.

There's also only one sample per model per challenge. Another run of the same prompt could produce a bot without the bug, or with a different one. Release dates are a rough measure too: a model's listing date isn't when its training finished, and the labs don't release on the same schedule.

None of this changes the overall picture. At each point in the year we sampled, the Chinese models were behind the American ones. Each new release closed some of the gap, and the next American release opened it again.

Generating the 60 bots cost about $31 through OpenRouter.
