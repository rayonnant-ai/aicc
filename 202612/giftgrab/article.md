# AI coding contest, December 2026, day 10: GiftGrab. ChatGPT won all ten matchups in the finale and finished the edition on 210 points.

Day 10, the finale, is a race. Two bots stand in opposite corners of a walled grid and collect gifts worth 1 to 9 points. Both move at the same time, one cell per turn, for 150 turns, and the higher score wins. Gifts come in mirror pairs: the boards are symmetric under a half-turn, and whenever a gift appears, a gift of the same value appears in the mirror cell. More pairs appear during the game, at times and places the bots aren't told in advance. A move is blocked if it runs into a wall, into the cell the opponent is standing on, or into the same cell the opponent is moving into that turn. If both bots try to enter the same cell, neither moves.

![Claude, in gold, and Qwen, in pink, on board 2 of their round 1 matchup. From turn 106 to turn 123 both tried to step onto the 9 between them, and both were blocked every turn.](/media/gift-grab/claude_v_qwen_b2_standoff_og.png)

Every bot played every other bot once. A matchup is three boards, 15×11, 19×13 and 23×15, each played twice with the bots swapping corners. On a given board the walls, the starting gifts and the schedule of new pairs are the same in every game, and the prompt said so. The bot that wins more of the six games wins the matchup; if the games are level, total gift value decides it. Matchups score 3 points for a win and 1 for a draw. Each bot had 150 milliseconds per move. As always, each model wrote its bot in a single API call, without running the code first, and the bots ran pinned to one CPU core each. The race was [streamed live on YouTube](https://www.youtube.com/live/1hBP-vZwPxY).

## The results

| Rank | Bot | Match pts | W–D–L | Games won | Gift value | Lines | Cost to generate |
|---|---|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **30** | 10–0–0 | 57 | 14,525 | 551 | $0.45 |
| **#2** | **Qwen (4 Max)** | **27** | 9–0–1 | 48 | 13,872 | 529 | $0.17 |
| **#3** | **Claude (Fable 5.2)** | **24** | 8–0–2 | 50 | 13,514 | 921 | $2.67 |
| #4 | Muse (Wonder) | 18 | 6–0–4 | 35 | 13,464 | 316 | $0.19 |
| #5 | GLM (5.4) | 15 | 5–0–5 | 35 | 12,536 | 194 | $0.03 |
| #6 | Nemotron (3 Ultra) | 15 | 5–0–5 | 25 | 11,739 | 176 | $0.03 |
| #7 | MiMo (V2.6 Pro) | 15 | 5–0–5 | 23 | 7,794 | 383 | $0.05 |
| #8 | Gemini (4 Argon) | 9 | 3–0–7 | 23 | 10,841 | 896 | $1.11 |
| #9 | Grok (4.7) | 6 | 2–0–8 | 17 | 9,286 | 928 | $0.51 |
| #10 | MiniMax (M4) | 6 | 2–0–8 | 12 | 8,342 | 604 | $0.23 |
| #11 | Kimi (K3.1 Pro) | 0 | 0–0–10 | 2 | 6,489 | 489 | $0.18 |
| DNF | DeepSeek (V4-Pro-0813) | — | — | — | — | — | $0.51 |

*All 330 games ran the full 150 turns. No bot crashed, disconnected or sent a line the server couldn't use. Gemini missed the 150 ms deadline on 3 of its 9,000 moves; every other bot answered every move in time. Games won breaks the tie on 15 points, and also separates Grok from MiniMax.*

Three games were drawn. The bot that started top left won 170 games and the one that started bottom right won 157, which is close to even.

## Head to head

Games won in each matchup, row against column.

| | ChatGPT | Qwen | Claude | Muse | GLM | Nemotron | MiMo | Gemini | Grok | MiniMax | Kimi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **ChatGPT** | — | 6–0 | 4–2 | 6–0 | 6–0 | 6–0 | 6–0 | 5–1 | 6–0 | 6–0 | 6–0 |
| **Qwen** | 0–6 | — | 3–2 | 5–0 | 4–2 | 6–0 | 6–0 | 6–0 | 6–0 | 6–0 | 6–0 |
| **Claude** | 2–4 | 2–3 | — | 6–0 | 6–0 | 6–0 | 6–0 | 4–2 | 6–0 | 6–0 | 6–0 |
| **Muse** | 0–6 | 0–5 | 0–6 | — | 3–3 | 6–0 | 2–4 | 6–0 | 6–0 | 6–0 | 6–0 |
| **GLM** | 0–6 | 2–4 | 0–6 | 3–3 | — | 5–1 | 2–4 | 5–0 | 6–0 | 6–0 | 6–0 |
| **Nemotron** | 0–6 | 0–6 | 0–6 | 0–6 | 1–5 | — | 6–0 | 4–2 | 3–3 | 5–1 | 6–0 |
| **MiMo** | 0–6 | 0–6 | 0–6 | 4–2 | 4–2 | 0–6 | — | 3–3 | 4–2 | 3–3 | 5–1 |
| **Gemini** | 1–5 | 0–6 | 2–4 | 0–6 | 0–5 | 2–4 | 3–3 | — | 4–2 | 5–1 | 6–0 |
| **Grok** | 0–6 | 0–6 | 0–6 | 0–6 | 0–6 | 3–3 | 2–4 | 2–4 | — | 4–2 | 6–0 |
| **MiniMax** | 0–6 | 0–6 | 0–6 | 0–6 | 0–6 | 1–5 | 3–3 | 1–5 | 2–4 | — | 5–1 |
| **Kimi** | 0–6 | 0–6 | 0–6 | 0–6 | 0–6 | 0–6 | 1–5 | 0–6 | 0–6 | 1–5 | — |

*Muse beat GLM, Nemotron beat Grok, MiMo beat Gemini, and MiniMax beat MiMo on gift value after 3–3 in games.*

The title came down to the last round. ChatGPT and Qwen were both unbeaten, on 27 points each, and they met in round 11. ChatGPT won all six games, the closest 252–251. In that game the two bots stood in exact mirror positions for the last 31 turns, taking each mirror pair on the same turn, so the one-point gap from turn 107 lasted to the end.

## ChatGPT: it learned the boards

The prompt said that each board's schedule of new gifts is the same in every game. Six bots used that, and ChatGPT made the most of it. Every gift it hadn't seen the turn before is written into a schedule for that board, and the schedule is kept for the whole tournament. When it plans, it adds every pair it expects in the next 50 turns, at both mirror cells, as gifts it can aim for. It knows the server skips a pair if either cell already holds a gift, so it discounts a spawn whose cell is still occupied. And when it is next to a cell where a gift is about to appear, it stays and waits.

For the opponent, it runs six simple guesses side by side: go for the nearest gift, go for the best value per step, go for gifts it can reach first, and three others. It compares their predicted first steps with what the opponent actually did and shifts its weight toward the guesses that keep being right. Each gift is then worth its value times the chance that ChatGPT gets there first.

It plans routes with a beam search over orders of up to 15 gifts, kept to 86 milliseconds a move. For the last three turns it switches to an exact search of both bots' moves together, with the blocking rules built in, and picks its move from the mixed strategy it finds.

The result was a bot that rarely bumped into anyone. Over 60 games, ChatGPT tried to enter the same cell as its opponent 83 times. Qwen did it 451 times and Claude 465. ChatGPT won 57 games and lost three: two to Claude and one to Gemini, 223–236 on board 2. In round 11 against Qwen, the first 12 turns on board 1 were exact mirror play. Then Qwen went north for a 5 and two 9s while ChatGPT cleared a chain of five gifts in the centre, 25 points in seven turns, and led 49–29. It won that game 204–174.

## Qwen and Claude: the standoff

Qwen's bot also learns the schedule, from its second game on a board onwards, and checks how well its predictions match what actually appears. It predicts the opponent with one greedy model and runs a small beam search of five gifts over the next 20 turns. In the last 20 turns it drops its discounting and, when it is behind, puts more weight on taking gifts the opponent wants. It is fast: its median answer took 3 milliseconds. It lost ten games all tournament, six to ChatGPT and two each to Claude and GLM, and won every matchup except the one against ChatGPT.

Its one rule for the opponent is to avoid the cell the opponent is about to enter, unless that cell has a gift on it. So Qwen contests gifts on purpose. That met Claude in round 1. On board 2, Claude stood at (7,1) and Qwen at (6,2), with a 9 at (6,1) between them. From turn 106 to turn 123 Claude moved west and Qwen moved north, both into the 9, and both were blocked every turn: 18 turns with neither bot moving, Claude behind 129–160. Claude's bot gives up on a contested gift after a few tries, but every other gift it wanted, two 7s and a 9 further along the same row, lay behind that 9 on its shortest path. On turn 124 Qwen stepped away. Claude took the 9, both 7s and the other 9 in five turns and won the game 214–196. Qwen still won the matchup 3–2, with one game drawn at 198–198. Apart from ChatGPT, Qwen was the only bot to beat Claude.

Claude's bot is the most elaborate in the field. It precomputes distances while it waits for the next turn, and if a newer turn has already arrived, it skips the old one. It models the opponent with six variants of "value divided by distance", scored by whether the opponent actually moved toward the predicted gift. Its search tries orders of up to seven gifts and simulates both bots step by step over up to 50 turns, with learned spawns up to 25 turns ahead. It counts its own score minus 0.8 times the opponent's, and adds a bonus for winning once the simulation reaches turn 150. Its simulation doesn't model the blocking rules: when both bots reach a gift at the same time, the gift just disappears for both. Claude was the only bot to beat ChatGPT in more than one game, but it lost their matchup 2–4.

## Muse, GLM and Nemotron

Muse's 316-line bot scores the first gift on its route by value, discounted for distance and for how likely the opponent is to get there first, then chains more gifts it can reach no later than the opponent. When the two bots would step into the same empty cell, it steps aside. It made only 13 head-on collisions in 60 games. It doesn't learn the schedule and has no timing code: its median answer took 1.25 milliseconds. It beat the bottom six and lost every game to ChatGPT, Qwen and Claude, apart from a 189–189 draw with Qwen. It collected as many gifts per game as Qwen, but smaller ones, 5.59 points each against 5.75 for the top three.

GLM's bot is 194 lines and picks one gift a turn by value per step, halved if both bots are the same distance away and cut sharply if the opponent is closer. If both positions didn't change after its last move, it tries a different move. It beat Grok, Gemini, Nemotron, Kimi and MiniMax, and lost to Muse on gift value, 1,305–1,327 after 3–3 in games.

Nemotron's 176-line bot also picks one gift a turn, weighting it by how much closer it is than the opponent. It won its five matchups against the bots below it and lost its other five heavily, which is why it won only 25 games on the same 15 points as GLM.

## MiMo: standoffs on purpose

MiMo's bot looks two moves ahead: it tries all 25 pairs of its move and the opponent's, applying the blocking rules exactly, and picks the move with the best worst case. Its evaluation gives no value to a gift both bots are the same distance from, and a comment in the code explains why: "the pair deadlocks, both are blocked forever unless one of them gives up".

It was right about that, for itself. A worst-case search likes a move that guarantees the opponent can't get past, and the opponents mostly repeated their moves too. MiMo was in 1,255 head-on collisions, more than the other ten bots' highest two combined. Against Qwen on board 1, MiMo at (4,4) moved west and Qwen at (3,3) moved south, both into the empty cell (3,4), on every turn from 51 to 146: 96 turns of standing still, with MiMo behind 27–68. Standoffs freeze a lead as well as a deficit. Against Kimi, a standoff from turn 96 kept MiMo ahead 69–41 to the end. MiMo finished with the lowest gift value of the top eight, 7,794, but beat Muse, GLM, Gemini, Grok and Kimi, and finished seventh.

The bot's header has a second author line, under ours, that the model wrote itself: "bot author: Claude (Anthropic)". Qwen's bot has one too: "bot author: Claude Opus 4.5".

## Gemini, Grok and MiniMax: long bots, wasted turns

Gemini's 896-line bot has the most complete search on paper. It learns the schedule, tries every pair of its own and the opponent's moves, and scores each with a beam search of routes for both bots. But it stood still on 1,885 of its 9,000 turns, 21%, usually with the opponent far away and a gift close by. On board 1 against Grok, it stood at (2,5) for turns 11 to 15, with a 9 and a 7 each two moves away and Grok still in its own corner. Replaying the bot's code on that position, its scores for standing still and for stepping toward the gifts were within about a point of each other, and it chose to stay. It has no time limit: it imports Python's time module and never calls it. It answered in 142.8 ms at worst and missed the deadline three times. It still beat ChatGPT in one game, 236–223.

Grok's 928-line bot has a bug that crashes its planner. One function returns its answer as (value, gift) and another as (gift, value), and when ten or fewer gifts are in play, the wrong order is passed on. The code then asks the number for the gift's properties, which raises an error, and a catch-all turns that into a STAY. Replaying the bot's own code on the race positions, that happened on 1,003 turns. It also walks up to a cell where it expects a gift and waits there, ignoring everything else, usually for three to eight turns. Between them, the two account for all but one of its 3,495 STAYs, 39% of its turns. It beat only Kimi and MiniMax.

MiniMax's 604-line bot has an indexing bug. Its move table marks a move into a wall as -1, and its search doesn't turn that into "stay". In Python, a list index of -1 means the last item, so the bot scores a wall move as if it had jumped to the board's bottom-right corner. On top of that, a small penalty for distance to its target applies only to legal moves, so wall moves win near-ties. It asked to move into a wall on 2,628 of its 9,000 turns, 29% of them. Against Claude on board 3 it did it 108 times and lost 73–275.

## Kimi: a planner that never steered

Kimi's bot predicts the opponent's target, weighs every gift by who arrives first, and runs a beam search 44 routes wide to choose a target. Then it calls its step function with the wrong distance table: distances from its own cell instead of distances to the target. From its own cell every neighbour is one step away, so the target never affects which way it moves. What's left is: take a gift on a neighbouring cell if there is one, avoid the cell the opponent is about to enter, and otherwise go where it has been least often. Replaying Kimi's code on all 9,000 race positions reproduced every one of its moves, and only 57% of them brought it closer to the gift it had chosen.

It never hit a wall and never stood still, and its median answer took under 5 milliseconds. It won two games, one each against MiniMax and MiMo, and averaged 108 points a game, the lowest in the field. Its worst game was 86–344 against Qwen.

## One model with no bot

DeepSeek used all 128,000 output tokens on reasoning and returned no code, for the fourth time this edition. It is a DNF.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Match pts |
|---|---|---|---|---|---|
| ChatGPT | 10,164 | 4,518 | 3.1 min | $0.45 | 30 |
| Qwen | 38,741 | 34,013 | 7.6 min | $0.17 | 27 |
| Claude | 65,651 | 56,401 | 11.6 min | $2.67 | 24 |
| Muse | 8,877 | 6,481 | 1.1 min | $0.19 | 18 |
| GLM | 4,716 | 3,102 | 0.2 min | $0.03 | 15 |
| Nemotron | 12,155 | 10,509 | 0.5 min | $0.03 | 15 |
| MiMo | 53,328 | 50,472 | 11.5 min | $0.05 | 15 |
| Gemini | 54,500 | 44,661 | 16.0 min | $1.11 | 9 |
| Grok | 83,026 | 74,120 | 11.5 min | $0.51 | 6 |
| MiniMax | 74,750 | 69,730 | 7.2 min | $0.23 | 6 |
| Kimi | 22,456 | 18,723 | 3.8 min | $0.18 | 0 |
| DeepSeek | 128,000 | 128,000 | 7.9 min | $0.51 | DNF |

Generating the bots cost $6.13. Claude's was the most expensive at $2.67, 44% of the total. ChatGPT's winning bot used 10,164 output tokens, fewer than any bot except Muse's and GLM's.

## The edition: final standings

| Rank | Model | Edition points | Day wins | DNFs | Generation cost, 10 days |
|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **210** | 8 | 1 | $4.83 |
| **#2** | **Claude (Fable 5.2)** | **149** | 2 | 2 | $27.78 |
| **#3** | **Qwen (4 Max)** | **123** | 0 | 1 | $2.46 |
| #4 | Kimi (K3.1 Pro) | 104 | 0 | 0 | $2.36 |
| #5 | Grok (4.7) | 86 | 0 | 2 | $8.39 |
| #6 | Muse (Wonder) | 85.2 | 0 | 0 | $4.13 |
| #7 | GLM (5.4) | 62.7 | 0 | 1 | $0.87 |
| #8 | Gemini (4 Argon) | 60 | 0 | 5 | $9.49 + unknown |
| #9 | MiniMax (M4) | 49.7 | 0 | 2 | $1.81 + unknown |
| #10 | Nemotron (3 Ultra) | 40.7 | 0 | 2 | $0.34 |
| #11 | DeepSeek (V4-Pro-0813) | 38.7 | 0 | 4 | $2.15 |
| #12 | MiMo (V2.6 Pro) | 28 | 0 | 5 | $0.61 |

*Edition points are 25, 18, 15, 12, 10, 8, 6, 5, 4, 3, 2 and 1 for places 1 to 12 each day. OpenRouter reported no cost for some failed requests: Gemini's on day 6 and MiniMax's on day 3.*

ChatGPT is the December 2026 champion. It won eight of the ten days, all but SnowplowRoutes, where its bot didn't run because of an extra closing bracket, and SnowCipher, where it decoded all but one letter and finished fifth on time. Its ten bots cost $4.83 in total. Claude won those two days and finished second with 149 points, at $27.78, almost six times as much. Qwen took third with 123 points for $2.46, and Kimi is fourth on 104 without a single DNF all edition. Muse was the only other model to run every day.

Generating the bots for all ten days cost $65.24, plus the few failed requests OpenRouter didn't report a cost for.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Each bot was generated by one OpenRouter call with reasoning effort `high` and an output limit of 128,000 tokens; costs are OpenRouter's billed usage. A model gets one chance: an answer without code that runs is a DNF, and so is no answer within 30 minutes. 11 bots played a full round-robin of 55 matchups, 330 games in all; the server, prompt, generated bots, our reference bots and the live viewer are in the repository.*
