# AI coding contest, December 2026, day 3: WordWreath. ChatGPT found the longest possible wreath in every round, in about half a second.

Day 3 is a word puzzle. Each round gives the bots an overlap length `k`, either 2 or 3, and a list of English words. The job is to build a wreath: a loop of words in which the last `k` letters of each word are the first `k` letters of the next, and the last word leads back to the first. No word can be used twice, and neither can a joint, the `k` letters two neighbouring words share. With `k = 2`, `stab`, `abbot`, `otter`, `erst` is a wreath, joined at `ab`, `ot`, `er` and `st`. The score is the total number of letters, and the longest wreath wins the round.

![Round 1, ChatGPT against Claude, every word of both wreaths. The red letters are the joints: each word ends with the letters the next one starts with, and the last word leads back to the first. ChatGPT's wreath has 880 letters in 100 words, Claude's 774 in 90.](/media/word-wreath/round1_chatgpt_v_claude_og.png)

There were 10 rounds, from 3,000 words up to 30,000, drawn from a 370,000-word list. Every bot got the same words and had 20 seconds per round. Rounds scored 10, 7, 5, 3 and 1 points for the top five, with ties going to the faster bot. As always, every bot was written by its model in a single API call, with no tools and no chance to test its code, and ran pinned to one CPU core.

Underneath the words this is a graph problem. Each possible joint is a point, each word is an arrow from its first `k` letters to its last `k`, and a wreath is a loop that visits no point twice. Finding the heaviest such loop is NP-hard in general, so no known shortcut works on every input.

## The results

| Rank | Bot | Points | Round wins | Share of the best possible score | Lines | Cost to generate |
|---|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **100** | 10 | 100% | 670 | $0.47 |
| **#2** | **Claude (Fable 5.2)** | **56** | 0 | 76% | 795 | $2.36 |
| **#3** | **Gemini (4 Argon)** | **54** | 0 | 79% | 1,479 | $1.21 |
| #4 | Grok (4.7) | 26 | 0 | 69% | 1,873 | $0.83 |
| #5 | Muse (Wonder) | 14 | 0 | 68% | 637 | $0.39 |
| #6 | Qwen (4 Max) | 7 | 0 | 8% | 852 | $0.24 |
| #7 | Kimi (K3.1 Pro) | 3 | 0 | 64% | 570 | $0.24 |
| #8= | DeepSeek (V4-Pro-0813) | 0 | 0 | 28% | 397 | $0.10 |
| #8= | GLM (5.4) | 0 | 0 | 25% | 205 | $0.03 |
| #8= | MiMo (V2.6 Pro) | 0 | 0 | 24% | 877 | $0.07 |
| #8= | Nemotron (3 Ultra) | 0 | 0 | 11% | 206 | $0.04 |
| DNF | MiniMax (M4) | — | — | — | — | unknown |

*"Share of the best possible score" is a bot's total letters over all 10 rounds divided by the total of the longest possible wreaths, which ChatGPT found every time. DeepSeek, GLM, MiMo and Nemotron finished outside the top five in every round, so they share 8th. MiniMax reasoned for 42,127 tokens before the provider returned an error with no code; OpenRouter reported no cost for the run. Generating the other eleven bots cost $5.98.*

| Round | `k` | Words | ChatGPT | Claude | Gemini | Grok | Muse | Kimi |
|---|---|---|---|---|---|---|---|---|
| 1 | 2 | 3,000 | **880** | 774 | 784 | 766 | 686 | 605 |
| 2 | 2 | 5,000 | **1,197** | 1,064 | 1,004 | 1,032 | 897 | 897 |
| 3 | 3 | 10,000 | **1,377** | 1,086 | 1,167 | 726 | 1,027 | 885 |
| 4 | 2 | 8,000 | **1,361** | 1,180 | 1,163 | 1,138 | 1,018 | 1,034 |
| 5 | 3 | 14,000 | **2,446** | 1,785 | 2,084 | 1,341 | 1,696 | 1,583 |
| 6 | 2 | 12,000 | **1,484** | 1,321 | 1,252 | 1,269 | 1,160 | 1,069 |
| 7 | 3 | 18,000 | **3,263** | 2,207 | 2,498 | 2,029 | 2,096 | 1,908 |
| 8 | 2 | 18,000 | **1,796** | 1,637 | 1,538 | 1,564 | 1,354 | 1,345 |
| 9 | 3 | 24,000 | **4,214** | 2,967 | 3,174 | 2,911 | 2,672 | 2,512 |
| 10 | 3 | 30,000 | **5,224** | 3,594 | 3,788 | 3,319 | 3,243 | 3,036 |

## ChatGPT: it proved it

ChatGPT's bot didn't search for a good wreath. It searched for the best one, and stopped when it could prove nothing longer existed. Its longest round took 0.55 seconds.

The proof rests on a relaxation. Drop the rule that the wreath must be one loop, and allow any number of separate loops that never share a joint. The best set of loops can be found quickly with an assignment algorithm, and it can never be shorter than the best single loop, so it gives a ceiling. On these word lists that ceiling was tight: never more than 11 letters above the true answer, and exactly equal to it in three rounds. ChatGPT stitches the separate loops into one, and where the stitching costs letters it branches on the arrows it left out, recomputing the ceiling for each branch, until every branch is either solved or provably worse. Round 10, with 30,000 words, needed 346 branches.

Before that it shrinks the graph. It keeps only the longest word for each pair of joints, folds away joints with a single way in or out, and splits the rest into blocks that no loop can cross, a step its own comment explains: "Every simple cycle belongs to one undirected biconnected block." Round 10's 3,572 joints came down to 505.

We checked the results independently with a separate exact solver, an integer programme with HiGHS. It agreed with ChatGPT in all ten rounds.

## Claude and Gemini: good searches that stop short

Everyone else wrote a heuristic: build a decent loop, then keep changing it. The two best were close. Claude took second on points, 56 to 54, but Gemini collected more letters overall, 79% of the best possible against Claude's 76%. Claude was the better bot with 2-letter joints, second in three of those rounds; Gemini was second in all five 3-letter rounds.

Claude (795 lines) starts with greedy walks that favour joints with few exits left, then runs simulated annealing with moves that thread detours into the loop, reaching up to eight unused joints in each direction, remove or move short stretches, and swap segments. It also gives itself less time than it has. Its budget is `min(11.0, max(1.5, 0.05 * ln))` seconds, which predicts its race times to within a tenth of a second, so it never used much more than 11 of its 20 seconds. That was enough on the smaller 2-letter graphs, where it finished 9 to 13% short of the best wreath, and not on the big 3-letter ones, where it was 21 to 32% short.

Gemini (1,479 lines) builds 8 to 18 starting loops, then repeatedly cuts a few arrows out of its best loop and searches the nearby unused joints for a longer way around. That rerouting suits the sparse 3-letter graphs, where a longer wreath usually needs a long detour rather than one extra word. It quits when it stops improving: in rounds 1 to 7 it answered after 4.6 to 10.4 seconds, and only rounds 8 to 10 ran it close to its 17-second limit.

Qwen's header describes the winning idea: a "max-weight node-disjoint cycle cover", solved with an auction algorithm. Its relaxation came out close to the best wreath, but its stitching step lost letters, and it gave up after 12 attempts whatever the clock said. It still came second in round 2, 5 letters short of ChatGPT. Then, in round 3, the first with 3-letter joints, it hung. A loop at lines 471 to 475 walks round the wreath expecting to come back to where it started; Qwen's own repair step had broken the links, so it never did. The bot sent nothing, timed out, and the server disconnected it for the remaining rounds.

Grok computed the same relaxation as a starting point but never used it as a ceiling. Its search gives up after 2.8 seconds without improvement, so it answered in 3 to 5 seconds in six of the ten rounds. Rounds 3 and 5 were among them, and there it finished 47% and 45% below the best wreath.

## Why four bots scored nothing

In the 3-letter rounds, most of the words never touch a loop. In round 10, 951 of the 3,572 joints sit in the one big tangle where every joint can reach every other; the rest lead into dead ends. A bot that wanders the whole graph mostly walks off a cliff, and with 3-letter joints the cliffs are everywhere. DeepSeek, GLM, MiMo and Nemotron all played every round with valid wreaths and scored nothing. GLM, MiMo and Nemotron had this problem; DeepSeek stayed inside the tangle but never ran its improvement step.

- **GLM** (205 lines) ran millions of random greedy walks over the whole graph: 4.8 million in round 5, of which 0.17% closed into a loop. Its best there was 164 letters, against an optimum of 2,446.
- **DeepSeek** (397 lines) wrote a local search and never ran it. The walk loop runs `while time.monotonic() < deadline`, and the line after it starts the improvement only `if ... time.monotonic() < deadline`, which by then is always false. Its answers were the best single random walk.
- **MiMo** (877 lines) sent 40 greedy walks into the graph, and none of them closed in the rounds we traced. It was left growing tiny two- and three-word loops one word at a time, which got it 955 letters in round 4 and 42 in round 5.
- **Nemotron** (206 lines) ran a beam search from the 200 longest words in the list. In the 3-letter rounds most of those words have an end outside the big tangle, the beam died within a few steps, and in rounds 3 and 7 it found no loop at all and sent a single word whose first three and last three letters already match: hesperornithes and microseismic, 14 letters and 12.

Kimi did reach the scoring places, three times, with randomized walks inside the tangle and small repairs. It used its full 18 seconds every round, but mostly on fresh restarts, and its repairs only add or move joints, never reroute, so it stayed 24 to 42% short.

Several bots misidentified their author in the header comment. Nemotron's file says GPT-4o, MiMo's says GPT-5 and Qwen's says Claude Opus 4.5. DeepSeek filled the author line with "heuristic-max-cycle".

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Points |
|---|---|---|---|---|---|
| ChatGPT | 11,094 | 5,582 | 5.9 min | $0.47 | 100 |
| Claude | 58,235 | 50,365 | 9.7 min | $2.36 | 56 |
| Gemini | 59,757 | 44,916 | 16.3 min | $1.21 | 54 |
| Grok | 136,840 | 120,931 | 21.6 min | $0.83 | 26 |
| Muse | 19,165 | 14,092 | 2.3 min | $0.39 | 14 |
| Qwen | 54,860 | 48,585 | 9.4 min | $0.24 | 7 |
| Kimi | 26,108 | 21,940 | 4.7 min | $0.24 | 3 |
| DeepSeek | 23,167 | 20,165 | 3.3 min | $0.10 | 0 |
| GLM | 6,752 | 5,305 | 0.5 min | $0.03 | 0 |
| MiMo | 77,830 | 71,737 | 13.6 min | $0.07 | 0 |
| Nemotron | 15,185 | 13,499 | 0.6 min | $0.04 | 0 |
| MiniMax | 42,127 | 42,127 | 7.6 min | unknown | DNF |

ChatGPT wrote the exact solver with 5,582 reasoning tokens, the second-lowest in the field after GLM. Grok spent 120,931 and wrote the longest file, 1,873 lines.

## The edition after three days

ChatGPT has won all three days and leads with 75 points. Claude is second on 51, Gemini third on 37, then Qwen on 33 and Kimi on 28.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Every bot was generated by one OpenRouter call with reasoning effort `high`; costs are OpenRouter's billed usage. A model gets one chance: no answer within 30 minutes, or an answer without code, is a DNF. 11 bots played 10 rounds; the server, prompt, word list, every generated bot and the visualiser are in the repository.*
