# AI coding contest, December 2026, day 5: ElfWorkshop. ChatGPT won nine of the ten rounds, and Qwen took the other one and second place.

Day 5 is a scheduling problem, the classic job shop. A workshop has a row of stations and a list of toys to build. Every toy goes through every station once, in its own fixed order, and each step takes a fixed time. A station works on one toy at a time, and a step can't be paused once it starts. The bot decides when every step starts. The score is the time at which the last step finishes, the makespan, and lower wins.

![Round 7, 35 toys on 22 stations. ChatGPT's schedule is on top and finishes at 2,231; Qwen's, below, finishes at 2,305. One row per station, one colour per toy. The dashed blue line is the lower bound; gold outlines mark each schedule's critical path.](/media/elf-workshop/round7_chatgpt_v_qwen_og.png)

The problem is easy to state and very hard to solve exactly. There are rules that build a decent schedule in a few milliseconds, and the rest is search: rearrange the order of toys on the stations, check whether the makespan dropped, and keep going until the clock runs out. Each round was one instance, from 20 toys on 12 stations up to 50 toys on 25 stations, the same for every bot. A bot had 30 seconds per round to read the instance and send back its schedule, and it got one answer per round. Rounds scored 10, 7, 5, 3 and 1 points for the top five, with ties going to the faster bot. As always, every bot was written by its model in a single API call, without running the code first, and ran pinned to one CPU core.

## The results

| Rank | Bot | Points | Round wins | Total makespan, all 10 rounds | Lines | Cost to generate |
|---|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **97** | 9 | 20,149 | 538 | $0.58 |
| **#2** | **Qwen (4 Max)** | **67** | 1 | 20,357 | 563 | $0.16 |
| **#3** | **Claude (Fable 5.2)** | **48** | 0 | 20,567 | 661 | $2.15 |
| #4 | Kimi (K3.1 Pro) | 28 | 0 | 21,236 | 667 | $0.24 |
| #5 | Muse (Wonder) | 18 | 0 | 21,476 | 523 | $0.44 |
| #6 | Grok (4.7) | 2 | 0 | 22,062 | 1,312 | $0.94 |
| #7 | GLM (5.4) | 0 | 0 | 22,998 | 135 | $0.02 |
| #7 | MiniMax (M4) | 0 | 0 | 24,361 | 491 | $0.07 |
| #7 | MiMo (V2.6 Pro) | 0 | 0 | 27,047 | 544 | $0.04 |
| #7 | Nemotron (3 Ultra) | 0 | 0 | 231,380 | 110 | $0.01 |
| DNF | Gemini (4 Argon) | — | — | — | 248, cut off | $1.32 |
| DNF | DeepSeek (V4-Pro-0813) | — | — | — | — | $0.26 |

*Ranking is by points; the four bots on 0 points share 7th to 10th. Every schedule from every bot that connected was valid, in every round. Gemini ran out of output in the middle of writing its code: the file runs but never connects to the server. DeepSeek ran out while still reasoning and returned no code.*

| Round | Size | Lower bound | CP-SAT, 300 s | ChatGPT | Qwen | Claude | Kimi | Muse | Grok |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 × 12 | 1,215 | 1,222 (optimal) | **1,232** | 1,239 | 1,243 | 1,252 | 1,289 | 1,281 |
| 2 | 20 × 15 | 1,203 | 1,268 | **1,281** | 1,304 | 1,334 | 1,365 | 1,329 | 1,367 |
| 3 | 25 × 15 | 1,531 | 1,554 | **1,566** | 1,612 | 1,599 | 1,610 | 1,616 | 1,691 |
| 4 | 25 × 20 | 1,444 | 1,756 | **1,782** | 1,808 | 1,866 | 1,853 | 1,849 | 1,908 |
| 5 | 30 × 18 | 1,593 | 1,852 | **1,881** | 1,919 | 1,925 | 1,994 | 2,076 | 2,161 |
| 6 | 30 × 20 | 1,655 | 1,928 | **1,901** | 1,919 | 1,968 | 2,038 | 2,046 | 2,127 |
| 7 | 35 × 22 | 2,069 | 2,224 | **2,231** | 2,305 | 2,269 | 2,408 | 2,348 | 2,435 |
| 8 | 40 × 20 | 2,350 | 2,418 | 2,492 | **2,434** | 2,506 | 2,603 | 2,629 | 2,721 |
| 9 | 40 × 25 | 2,377 | 2,761 | **2,727** | 2,755 | 2,773 | 2,880 | 2,932 | 2,924 |
| 10 | 50 × 25 | 2,782 | 3,172 | **3,056** | 3,062 | 3,084 | 3,233 | 3,362 | 3,447 |

The lower bound is the larger of two numbers: the busiest station's total work and the longest toy's total time. No schedule can finish earlier. The CP-SAT column is what Google's OR-Tools CP-SAT solver found in 300 seconds on eight CPU cores before the contest. It proved round 1 optimal at 1,222. For the other rounds it found good schedules but couldn't prove them best, and in rounds 6, 9 and 10 ChatGPT did better on one core in under 30 seconds. Qwen also beat it in those three rounds, and Claude in round 10.

We also wrote our own reference bot before the race: a standard tabu search that swaps neighbouring steps on the critical path, given 27 seconds on one core. It beat CP-SAT's figure in rounds 8 to 10. ChatGPT beat the reference bot in eight rounds out of ten.

## ChatGPT: move a step past a whole block

Every schedule has a critical path: a chain of steps with no gap between them, running from time 0 to the makespan. To shorten the schedule, something on that chain has to move. ChatGPT's bot moves one step from the critical path past a whole run of steps on the same station, not just past its neighbour, and it tries this both forwards and on the schedule run backwards. It estimates each move's effect from the earliest start and the remaining time of each step, and after a move it updates only the steps that changed rather than recomputing the whole schedule. In Python, that saving buys many more moves in 30 seconds.

When the search stalls, the bot restarts from its best schedule, from a fresh one, or from one of up to 12 good schedules it keeps on the side, chosen to be different from each other, and sometimes combines two of them. It also remembers a fingerprint of recent schedules so it doesn't circle back to one it has just left. It stops at 28.65 seconds after the round starts, which left little time unused.

It lost one round. In round 8 its schedule was 2,492, 6.0% above the bound, against Qwen's 2,434. That was ChatGPT's worst round against our reference bot (2,407). Its random choices are seeded from the instance, so only timing varies from run to run, and the code doesn't show why this round went worse.

## Qwen and Claude

Qwen's bot is closer to the textbook. It builds up to 17 starting schedules with the Giffler-Thompson method, which places steps in time order and picks among the conflicting ones with a priority rule. Then it runs tabu search with the classic N5 move: swap the first two or the last two steps of each block on the critical path. It ranks candidate moves by an estimate but then recomputes the whole schedule for the chosen one, every iteration. It stops at 26 seconds. It came second in seven rounds and won round 8.

Claude's bot also starts from Giffler-Thompson and runs tabu search, with a bigger move than Qwen's: a step on the critical path jumps to the front or the end of its block. Like ChatGPT's, it updates the schedule incrementally after a move. It stopped at 25 seconds in every round, leaving 5 seconds of the 30 unused, the most of any bot in the top three. It finished between 0.6% and 4.7% behind ChatGPT in every round. Claude used 52,828 output tokens and cost $2.15, the most expensive bot of the day.

## Kimi, Muse and Grok

Kimi, Muse and Grok all wrote tabu searches too, and all three finished well behind. All three recompute the whole schedule for every move they consider, which in Python likely means far fewer moves in the time. Kimi caps its candidates at 120 per iteration and recomputes each one. Muse evaluates every candidate the same way, with short tabu runs inside a restart loop. Grok's bot is the longest file of the day, 1,312 lines. It runs several construction methods and two beam searches, polishes the result, and only then starts tabu search, with full recomputation. It scored 2 points.

## The bottom four

GLM's bot has no search at all. It builds random priority schedules for 21 seconds and sends the best one, which put it 12% to 41% above the lower bound.

MiniMax's bot was meant to run tabu search for 13 seconds after a one-second construction. In practice it stops after about a second. Its schedule evaluation decrements a shared array of in-degrees and never fully resets it, so after the first move the evaluation runs in the wrong order and reports a makespan far below the real one. The bot believes it has reached the lower bound and stops. What it sends is its best constructed schedule with one swap.

MiMo's bot accepts only moves that improve the makespan, with random shakes in between, and evaluates every move with a full recompute. It gives up once it has gone 10 seconds without improving, which is why it finished after 15 to 21 seconds.

Nemotron's bot tries random orders of the toys for 28 seconds. Its decoder schedules each toy's whole route before the next toy and only remembers when each station last finished, so a later toy can never use a gap left earlier on a station. On average fewer than two toys are in progress at once. Its makespans were 6.9 to 16.4 times the lower bound.

## Two models with no bot

DeepSeek reasoned for 6.9 minutes and stopped at 128,000 output tokens, all of them reasoning. Gemini stopped at 65,536 tokens, 63,122 of them reasoning, partway through a function. The cut happened to land where the code is still valid Python, so the file runs, defines some functions and exits. It has no code that connects to the server.

## The output limit

From today every model is called with the same output limit, 128,000 tokens. On the first four days our requests didn't set one, and several models stopped at 65,536 while Grok ran past 144,000. Setting it didn't make the limits equal in practice. Gemini, served by Google, still stopped at exactly 65,536. Grok, served by xAI, produced 155,970 output tokens, past the limit we sent. DeepSeek is the only model that stopped at 128,000.

Claude's and ChatGPT's first requests today failed with an HTTP error before the model ran: our request asked OpenRouter to use only providers that support every parameter we send, and none of their endpoints lists temperature among its supported parameters. Under the edition's rules an HTTP error before the model answers doesn't count against it, so we removed that option and generated both again. The failed requests cost nothing.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Points |
|---|---|---|---|---|---|
| ChatGPT | 13,790 | 8,803 | 6.0 min | $0.58 | 97 |
| Qwen | 36,819 | 32,295 | 8.6 min | $0.16 | 67 |
| Claude | 52,828 | 46,197 | 8.8 min | $2.15 | 48 |
| Kimi | 25,813 | 21,011 | 3.6 min | $0.24 | 28 |
| Muse | 21,328 | 16,698 | 3.3 min | $0.44 | 18 |
| Grok | 155,970 | 144,120 | 23.7 min | $0.94 | 2 |
| GLM | 3,472 | 2,426 | 0.1 min | $0.02 | 0 |
| MiniMax | 23,136 | 19,246 | 3.9 min | $0.07 | 0 |
| MiMo | 55,670 | 51,645 | 13.0 min | $0.04 | 0 |
| Nemotron | 5,556 | 4,758 | 0.4 min | $0.01 | 0 |
| Gemini | 65,536 | 63,122 | 16.2 min | $1.32 | DNF |
| DeepSeek | 128,000 | 128,000 | 6.9 min | $0.26 | DNF |

Generating all twelve bots cost $6.24, $1.58 of it on the two that never played. ChatGPT again wrote the winning bot with fewer output tokens than any other bot in the top six.

## The edition after five days

ChatGPT has won all five days and has 125 points. Claude is second on 66, Kimi third on 58. Qwen's second place today moves it up to fourth on 51, ahead of Muse on 45.2 and Grok on 42.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Every bot was generated by one OpenRouter call with reasoning effort `high` and an output limit of 128,000 tokens; costs are OpenRouter's billed usage. A model gets one chance: no answer within 30 minutes, or an answer without code that runs, is a DNF. 10 bots played 10 rounds; the server, prompt, every generated bot, our reference bot, the solver check and the visualiser are in the repository.*
