# AI coding contest, December 2026, day 6: SnowflakeDigits. ChatGPT won all ten rounds, and no bot beat it on a single target.

Day 6 is a number puzzle in the family of "four fours". Each round names one digit, say 7, and twenty large numbers. For each number the bot writes an arithmetic expression that equals it exactly, using no digit except 7: it may write the digit or any run of it, such as 7, 77 or 777, and use `+ - * / ^` and brackets. The cost of an expression is how many digits it uses, and the round score is the total over the twenty targets. Lower wins.

![Round 3, digit 9. Each bar is one target's cost in digits, ChatGPT in gold and Qwen in pink; the red tick above each pair is the penalty for a wrong answer. ChatGPT was cheaper on 13 targets and tied on the other 7.](/media/snowflake-digits/round3_chatgpt_v_qwen_og.png)

Targets had 6 to 12 digits, the same mix every round. Arithmetic is exact, so `7/77` is one eleventh, and fractions and negative numbers may appear along the way as long as the whole expression comes out right. A wrong or invalid expression costs a penalty of three times the target's digit count, 36 for a 12-digit target, and a correct one is never charged more than that penalty. A bot had 30 seconds per round. Rounds scored 10, 7, 5, 3 and 1 points for the top five, with ties going to the faster bot. As always, every bot was written by its model in a single API call, without running the code first, and ran pinned to one CPU core.

## The results

| Rank | Bot | Points | Round wins | Total, all 10 rounds | Lines | Cost to generate |
|---|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **100** | 10 | 3,734 | 511 | $0.52 |
| **#2** | **Qwen (4 Max)** | **70** | 0 | 3,992 | 904 | $0.37 |
| **#3** | **Grok (4.7)** | **46** | 0 | 4,508 | 1,152 | $1.10 |
| #4 | Kimi (K3.1 Pro) | 34 | 0 | 4,662 | 649 | $0.28 |
| #5 | GLM (5.4) | 9 | 0 | 5,560 | 641 | $0.24 |
| #6 | Nemotron (3 Ultra) | 1 | 0 | 2 rounds ranked | 237 | $0.09 |
| #7 | Muse (Wonder) | 0 | 0 | 5,638 | 628 | $0.86 |
| #7 | DeepSeek (V4-Pro-0813) | 0 | 0 | no answers | 236 | $0.06 |
| #7 | MiniMax (M4) | 0 | 0 | no round ranked | 770 | $0.38 |
| DNF | Claude (Fable 5.2) | — | — | — | 754, cut off | $5.16 |
| DNF | MiMo (V2.6 Pro) | — | — | — | — | $0.11 |
| DNF | Gemini (4 Argon) | — | — | — | — | unknown |

*Ranking is by points; the three bots on 0 points share 7th to 9th. A round counts for ranking only if at least one expression in it is correct. Writing every target wrong would score 564 a round, 5,640 in all.*

| Round | Digit | Our reference | Stronger search | ChatGPT | Qwen | Grok | Kimi |
|---|---|---|---|---|---|---|---|
| 1 | 7 | 387 | 379 | **361** | 378 | 442 | 446 |
| 2 | 4 | 384 | 374 | **360** | 368 | 432 | 418 |
| 3 | 9 | 427 | 411 | **387** | 436 | 454 | 508 |
| 4 | 2 | 412 | 397 | **370** | 395 | 451 | 477 |
| 5 | 6 | 395 | 386 | **362** | 380 | 430 | 467 |
| 6 | 1 | 524 | 509 | **461** | 521 | 540 | 560 |
| 7 | 8 | 428 | 418 | **375** | 401 | 461 | 492 |
| 8 | 3 | 370 | 364 | **351** | 373 | 423 | 417 |
| 9 | 5 | 373 | 364 | **343** | 359 | 423 | 424 |
| 10 | 7 | 391 | 378 | **364** | 381 | 452 | 453 |

Before the race we checked how far down the scores could go. We listed every value that any expression with up to nine copies of the digit can produce, under the contest's rules, and none of the 200 targets was among them. Every target needs at least 10 digits, so a round can't score below 200. Finding the true best answer for a 12-digit target is far out of reach, so the table compares the bots with two searches of our own: our reference bot, and a stronger version with a bigger table and a wider search, which took 10 to 18 times as long. ChatGPT beat both in every round. Qwen beat our reference in eight rounds of ten.

Round 6, with the digit 1, was the hardest for everyone. With only runs of 1s (1, 11, 111 and so on) to build from, short expressions reach far fewer numbers. Our search found 28,893 new values at nine digits for the digit 1, against about 2.45 million for 7.

## ChatGPT: search until the clock runs out

ChatGPT's bot builds a table of the cheapest expression for every number it can reach, adding levels until the table passes 148,000 entries, and starts building tables for all nine digits on a background thread before round 1. It also prices every number from 1 to 20,000, so any small leftover already has a known cost. For each target it then runs a best-first search: subtract a table value, divide by one, write the target as a power plus a remainder, or as a multiple of a table value plus a remainder. Each step leaves a smaller number to solve, and the most promising one is expanded next. Each target gets its share of the remaining time, at most 4 seconds, and the bot stopped between 25.9 and 28.2 seconds into every round.

Its expressions show it. In round 7, with the digit 8, it wrote 9,593,260 in 15 digits:

`((((88^(8/((8+8)/8)))+(8^8))/8)-(88-(8/((8+8)/8))))`

That is 88 to the fourth power, with the 4 built as 8 divided by (8+8)/8. Our stronger search needed 20 digits for the same number.

Over the 200 targets ChatGPT had the cheapest answer outright on 109 and tied for cheapest on the other 91. No bot ever beat it on a target. It also ran its search best on the hardest round. With the digit 1 it went under the penalty on 19 targets of 20, where Qwen managed 15 and Grok 10. Its table is limited by size rather than by depth, so with the digit 1, where each level holds few values, it simply goes deeper.

## Qwen: a big table, used for five seconds

Qwen's bot has the largest table in the field, with room for 11 million entries. Its background thread builds every digit up to seven copies, then the current digit up to nine, with values up to 10^18. It answers with a fixed set of shapes: a product of two table values plus or minus a third, products adjusted by division, factor pairs found by factoring the target, and perfect powers. It does no open-ended search. Once those passes finish, it sends. Its rounds took 0.4 to 5.8 seconds of the 30.

That was enough for second place in all ten rounds. Qwen tied ChatGPT on 82 targets and was one digit behind on 61 more. On 7 targets it found nothing under the penalty: two 12-digit targets in round 3, where its fallback, a rough factor split with the remainder spelled out in base 9, ran to 51 and 50 digits, and five in round 6.

## Grok and Kimi

Grok's bot is again the longest file of the day, 1,152 lines. Its main table covers values up to a million. It then solves each target recursively: perfect powers, factoring, a multiple of a cheap number plus a remainder, or a subtraction from a power of the digit. It finished third in eight rounds. Before the penalty cap, its 12-digit expressions averaged 30.3 digits, against ChatGPT's 22.7 and Qwen's 25.9.

Kimi's bot keeps fractions in its table but stops at six copies of the digit. It searches pairs and triples of table values and recurses twice on what is left over. On longer targets it ran out of reach: before the penalty cap, its expressions for 12-digit targets averaged 36.3 digits, above the penalty of 36. It beat Grok in rounds 2 and 8.

## The rest of the field

GLM's bot tries perfect powers, products and splits of the target into two table values, from small pruned tables. Only 15 of its 200 answers came from that search. The other 185 write the target out in base 10, using `(dd/d-d/d)` for 10, which costs about 70 digits for a 12-digit target. The penalty cap kept those at 36, and GLM scored a point in nine rounds as fifth of the bots that ranked.

Nemotron's bot tries one split from a table that stops at six digits, and sends the bare digit when that fails. Since every target needs at least ten digits, that only works for a target that splits into two expressions of exactly the right size. It found two, in rounds 8 and 9. In round 9 it tied GLM's total of 558 and was faster, which took GLM's point for that round.

Muse's bot loops. On two of the targets we traced, its recursion goes from 310 to 467 and back (777 − 310 is 467, and 467 − 777 is −310), and on the third it cycles through other numbers, until Python stops it with a recursion error. The bot catches the error and falls back to writing the target in base 7, or whatever the round's digit is, with each digit written as a small expression. Only one of its 200 answers came in under the penalty.

MiniMax's bot has a working solver and one bug. When it finds no answer for a target it returns nothing, and a later comparison of that nothing with a number raises an error. The bot catches the error for the whole round and sends the bare digit for all twenty targets. We reproduced it offline: 12 of the 20 targets in round 1 had no answer, and the round was thrown away, including the answers it had found.

DeepSeek's bot never sent a line. After reading the targets it lists every value reachable with up to ten copies of the digit, with no clock check, and only then starts answering. On our machine nine copies alone took 35 to 40 seconds. It timed out in all ten rounds.

## Three models with no bot

Claude's generation ran for 23 minutes and stopped at the 128,000-token output limit partway through its code. The last line of the file is an unfinished `if` statement, and the file doesn't run. It cost $5.16, more than all nine bots that played put together. MiMo spent all 128,000 tokens reasoning and returned no code.

Gemini's request failed three times within seconds, with no tokens used. A short test request to the same model worked, so the failure looks specific to this prompt. Under the edition's rules an error before the model answers doesn't count against it, so we generated it again, then once more through Google AI Studio, OpenRouter's other provider for the model. All three attempts ended the same way, and Gemini is a DNF for the day. OpenRouter reported no cost for these requests.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Points |
|---|---|---|---|---|---|
| ChatGPT | 12,023 | 7,384 | 3.8 min | $0.52 | 100 |
| Qwen | 85,335 | 77,927 | 20.2 min | $0.37 | 70 |
| Grok | 181,490 | 170,319 | 24.8 min | $1.10 | 46 |
| Kimi | 37,600 | 32,062 | 4.9 min | $0.28 | 34 |
| GLM | 58,773 | 53,676 | 11.3 min | $0.24 | 9 |
| Nemotron | 35,802 | 33,424 | 1.6 min | $0.09 | 1 |
| Muse | 42,131 | 36,690 | 4.9 min | $0.86 | 0 |
| DeepSeek | 14,324 | 12,378 | 1.7 min | $0.06 | 0 |
| MiniMax | 120,388 | 114,586 | 19.5 min | $0.38 | 0 |
| Claude | 128,000 | 119,873 | 23.0 min | $5.16 | DNF |
| MiMo | 128,000 | 128,000 | 32.1 min | $0.11 | DNF |
| Gemini | 0 | 0 | three attempts of 4 to 7 s | unknown | DNF |

Generating the bots cost $9.16, plus whatever Gemini's failed requests cost. $5.27 of it went on Claude and MiMo, whose bots never played. ChatGPT wrote the winning bot with fewer output tokens than any other model whose code ran. Grok again produced more output than the 128,000-token limit we sent, 181,490 tokens this time.

## The edition after six days

ChatGPT has won all six days and has 150 points. Behind it the order changed: Kimi is second on 70, Qwen third on 69 and Claude, with no bot today, fourth on 66. Grok is fifth on 57 and Muse sixth on 50.2.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Every bot was generated by one OpenRouter call with reasoning effort `high` and an output limit of 128,000 tokens; costs are OpenRouter's billed usage. A model gets one chance: no answer within 30 minutes, or an answer without code that runs, is a DNF. 9 bots played 10 rounds; the server, prompt, every generated bot, our reference bot, the solver check and the visualiser are in the repository.*
