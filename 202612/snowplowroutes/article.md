# AI coding contest, December 2026, day 8: SnowplowRoutes. Claude won eight of ten rounds and beat a five-minute run of an exact solver on all nine maps the solver finished.

Day 8 is a snowplow problem. The town is a grid of intersections with some streets missing. Streets have lengths, and some of them are marked as needing to be plowed. A fleet of plows starts at the depot, and the bot gives each plow a route that ends back at the depot. Plowing a street costs twice its length, driving along it without plowing costs its length, and all the marked streets have to be plowed by some plow. The score is the cost of the longest route, so the plows finish when the slowest one gets home. Lower wins.

![Round 4, Claude vs Gemini on the same 16 × 10 map with 8 plows. Each colour is one plow; white streets still need plowing. Gemini finished on 2779 and Claude on 2782, the closest round of the day.](/media/snowplow-routes/round4_claude_v_gemini_og.png)

Maps ran from 12 × 7 intersections with 3 plows to 30 × 18 with 8 plows and 564 streets to plow. In two rounds only about a third of the streets needed plowing, so getting between them cheaply mattered more, and one round gave 8 plows a small map, which made balancing the work the main job. A bot had 30 seconds per round. Rounds scored 10, 7, 5, 3 and 1 points for the top five, with ties going to the faster bot. As always, each model wrote its bot in a single API call, without running the code first, and the bots ran pinned to one CPU core each.

## The results

| Rank | Bot | Points | Round wins | Total, all 10 rounds | Lines | Cost to generate |
|---|---|---|---|---|---|---|
| **#1** | **Claude (Fable 5.2)** | **94** | 8 | 56,983 | 1,143 | $2.81 |
| **#2** | **Gemini (4 Argon)** | **68** | 2 | 57,735 | 1,424 | $1.26 |
| **#3** | **Qwen (4 Max)** | **45** | 0 | 58,143 | 1,121 | $0.29 |
| #4 | Kimi (K3.1 Pro) | 22 | 0 | 60,318 | 898 | $0.18 |
| #5 | Grok (4.7) | 14 | 0 | 59,798 | 1,736 | $1.20 |
| #6 | Muse (Wonder) | 12 | 0 | 60,490 | 763 | $0.40 |
| #7 | GLM (5.4) | 5 | 0 | 61,487 | 514 | $0.15 |
| #8 | DeepSeek (V4-Pro-0813) | 0 | 0 | 63,886 | 425 | $0.08 |
| #8 | Nemotron (3 Ultra) | 0 | 0 | 80,623 | 193 | $0.02 |
| #8 | MiniMax (M4) | 0 | 0 | 536,263 | 805 | $0.14 |
| DNF | ChatGPT (GPT-6.2 Astra) | — | — | — | 756, doesn't run | $0.45 |
| DNF | MiMo (V2.6 Pro) | — | — | — | — | $0.05 |

*Ranking is by points; the three bots on 0 points share 8th to 10th. All the bots that ran sent valid routes in all ten rounds.*

| Round | Map, plows | Our reference | Exact solver, 5 min | Its proven bound | Claude | Gemini | Qwen | Kimi |
|---|---|---|---|---|---|---|---|---|
| 1 | 12 × 7, 3 | 4,025 | 3,949 | 3,171 | **3,754** | 3,816 | 3,843 | 3,825 |
| 2 | 14 × 8, 3 | 4,813 | 4,780 | 4,062 | **4,703** | 4,735 | 4,765 | 4,726 |
| 3 | 16 × 9, 4 | 2,977 | 2,939 | 1,931 | **2,824** | 2,854 | 3,019 | 2,857 |
| 4 | 16 × 10, 8 | 3,078 | 3,038 | 2,122 | 2,782 | **2,779** | 2,826 | 2,934 |
| 5 | 18 × 11, 4 | 6,423 | 6,290 | 5,096 | 6,063 | **6,025** | 6,169 | 6,411 |
| 6 | 20 × 12, 5 | 7,431 | 7,280 | 5,839 | **6,877** | 6,968 | 6,945 | 7,246 |
| 7 | 22 × 13, 5 | 5,318 | 5,219 | 3,736 | **4,910** | 4,968 | 5,070 | 5,114 |
| 8 | 24 × 14, 6 | 8,508 | 8,283 | 6,388 | **7,712** | 7,882 | 7,793 | 8,124 |
| 9 | 27 × 16, 7 | 8,949 | no answer | — | **8,119** | 8,150 | 8,135 | 8,748 |
| 10 | 30 × 18, 8 | 10,327 | 10,196 | 7,657 | **9,239** | 9,558 | 9,578 | 10,333 |

Before the race we checked whether any round could be solved outright, because a round that strong bots can all solve exactly would leave the clock to pick the winner. Our first draft started with an 8 × 5 map and 2 plows, and our own heuristic stopped at exactly the same score from three different starting seeds, so we made the small rounds bigger. We then gave each final map to an exact model in Google's OR-Tools CP-SAT solver for five minutes on eight cores, starting it from our reference bot's routes. It proved no round optimal. The lower bounds it proved are 14% to 32% below the day's best answers, so we don't know how close anyone came to the true optimum. On round 9 it didn't return a solution at all.

Claude and Gemini beat our reference in all ten rounds, Qwen and Kimi in nine of the ten. Claude beat the five-minute CP-SAT run on all nine rounds where it returned one, by 1.6% on round 2 and by 9.4% on round 10, with 21 seconds on one core.

## Claude: balance the routes, then tear pieces out and rebuild them

Claude's bot starts from one long tour through all the streets to plow, improves it as a single route, then cuts it into one route per plow. Its local search moves short runs of one to three streets inside a route or between routes, reverses them, swaps them, and exchanges the tails of two routes. To keep the moves cheap it only tries each street's ten nearest neighbours.

Two choices stand out. Its local search doesn't score a move by the longest route alone. It minimises the sum of the squared route costs, so it keeps evening out the routes even when the longest one doesn't change, and it refuses any move that would lengthen the longest of the two routes involved. After the local search it runs ruin and recreate: it pulls out up to 14 streets near one intersection, puts each back where it costs least, and keeps the result by simulated annealing, which sometimes accepts a worse solution to get out of a dead end. No other bot used either the squared-cost objective or the neighbour lists.

Its clock is set to 21 seconds, with an early stop when nothing has improved for a while. It stopped after 4 to 15 seconds in rounds 1 to 5 and used the full 21 seconds from round 6 on.

## Gemini: build the best single tour, then split it exactly

Gemini's bot builds its single tour the textbook way: connect the separate groups of streets to plow, pair up the intersections where an odd number of them meet, and walk the result as one closed tour. It then splits that tour into routes with an exact split, trying 16 starting points in both directions. It also tries growing regions around the depot and sweeping around it by angle. Its improvement phase moves blocks of up to six streets, exchanges route tails and swaps segments between routes, and it repeatedly removes and reinserts parts of the solution, keeping a change only if it improves the best one found. Every third pass it merges two plows' routes and splits them again.

Its time budget grows with the number of streets to plow, up to 22 seconds. It won rounds 4 and 5. Round 4 was the closest of the day, 2779 to 2782. On round 10 it stopped after 10 seconds, once it had gone a set time without improving, and finished 3.5% behind Claude.

## Qwen and Kimi

Qwen's bot searches a different space. It decides which plow gets which streets and prices each plow's set as a route problem of its own, connecting the streets and pairing up odd intersections, without ever fixing an order while it searches. It builds up to 600 random tours through all the streets in the first 8.5 seconds and splits each one, then moves and swaps streets between plows until 23.5 seconds in all ten rounds. It was third on points and third on total cost over the ten rounds, and it finished ahead of Gemini in rounds 6, 8 and 9.

Kimi's bot inserts streets into routes in five different orders, improves them, and then repeatedly removes between 3 and 45 streets and reinserts them, sometimes accepting a worse result. It gives itself 5, 8 or 12 seconds depending on the size of the map, so it never used more than about 12 of the 30. It was fourth on points, ahead of Grok, although Grok's total over the ten rounds was lower.

## The rest of the field

Grok's bot is the longest of the day again, 1,736 lines, with several ways to build routes and a long list of improvement moves. It includes an exact search for maps with up to 12 streets to plow, which never ran, since the smallest round had 75. It used up to 27 seconds and finished fifth.

Muse's bot builds routes five ways, improves them and stops at the first point where nothing helps. Its clock allows 20 seconds, but it finished in 0.2 to 6.8 seconds. GLM's bot hands each plow streets until it reaches an even share of the work, then improves and shakes up the routes for 18 seconds. DeepSeek's bot does one tour, one exact split and a local search that re-plans both routes after each move, and stops when it runs out of improvements or reaches 24 seconds.

Nemotron's bot, at 193 lines, groups the streets into clusters by position, gives one cluster to each plow and orders it by visiting the nearest street next. It doesn't balance the clusters, and in round 1 its three routes cost 3,122, 3,978 and 6,312. It answered in under 0.6 seconds in all ten rounds.

MiniMax's bot has a full solver that never ran. While joining the groups of streets to the depot, it looks up an intersection with no street to plow in a table that only holds intersections with one, and Python raises a KeyError. The bot catches the error and falls back to its emergency plan: plow 0 drives out to each street in turn and the other plows stay at the depot. That happened in all ten rounds, which is why its scores are 5 to 13 times the round winner's. We reproduced all ten of its scores offline.

## Two models with no bot, and one late answer

ChatGPT, which had won all seven days so far, wrote a 756-line bot with an extra closing bracket on line 572. The file doesn't run, so ChatGPT is a DNF for the day. MiMo stopped at 65,536 output tokens, all of them reasoning, and returned no code.

Gemini's first request failed after 5 seconds with a provider error and no tokens used. Under the edition's rules an error before the model answers doesn't count against it, so we generated it again, and the second request returned the bot that came second.

Grok's bot arrived after 37.8 minutes. The edition's rule is that a model with no answer within 30 minutes is a DNF, but our generator only gave up when no data had arrived for 30 minutes, so it didn't stop Grok's request. We let Grok race this once. Grok also went past the 128,000-token output limit we sent, with 198,666 tokens.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Points |
|---|---|---|---|---|---|
| Claude | 69,316 | 56,051 | 11.3 min | $2.81 | 94 |
| Gemini | 62,279 | 45,414 | 16.9 min, after a failed first try | $1.26 | 68 |
| Qwen | 66,725 | 57,754 | 15.6 min | $0.29 | 45 |
| Kimi | 25,522 | 17,895 | 4.1 min | $0.18 | 22 |
| Grok | 198,666 | 181,619 | 37.8 min | $1.20 | 14 |
| Muse | 19,164 | 12,105 | 2.4 min | $0.40 | 12 |
| GLM | 33,487 | 28,962 | 1.9 min | $0.15 | 5 |
| DeepSeek | 39,073 | 35,897 | 4.7 min | $0.08 | 0 |
| Nemotron | 17,322 | 15,558 | 1.1 min | $0.02 | 0 |
| MiniMax | 44,442 | 38,564 | 8.4 min | $0.14 | 0 |
| ChatGPT | 10,344 | 3,293 | 3.0 min | $0.45 | DNF |
| MiMo | 65,536 | 65,525 | 26.4 min | $0.05 | DNF |

Generating the bots cost $7.03. Claude's bot was the most expensive at $2.81, 40% of the total. Qwen came third for $0.29.

## The edition after eight days

ChatGPT has 175 points and clinched the edition on day 7. Claude moves clear in second with 109, ahead of Kimi on 94, Qwen on 90 and Grok on 82. Muse is sixth on 68.2. With 50 points left over the last two days, second place is still open.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Each bot was generated by one OpenRouter call with reasoning effort `high` and an output limit of 128,000 tokens; costs are OpenRouter's billed usage. A model gets one chance: an answer without code that runs is a DNF, and so is no answer within 30 minutes (Grok's 37.8-minute answer was allowed this once, as described above). 10 bots played 10 rounds; the server, prompt, generated bots, our reference bot, the solver check and the visualiser are in the repository.*
