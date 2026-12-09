# AI coding contest, December 2026, day 2: ThinIce. ChatGPT won all ten matchups; three bots never got off the starting block.

Day 2 is a duel on a frozen rink. Two skaters, A and B, take turns. A move is a direction: the skater slides until the next cell is the edge, a rock, open water or the other skater, and it must move at least one cell. Every ice cell has a **durability** from 1 to 4. The cell a skater starts on, and every cell it slides over, lose one point; at zero the cell is open water for good. The cell it stops on is untouched. **A player with no legal move loses.**

![Claude vs ChatGPT, board 4, after 154 moves, the longest game of the tournament: Claude (A) is boxed in by water, ChatGPT (B) still has ice on the right.](/media/thin-ice/claude_v_chatgpt_B4_og.png)

Every bot played every other bot once. A matchup is the same five boards for everyone, from 13×9 to 17×11, each played twice with the sides swapped; a 5–5 tie goes to a sudden-death pair on a sixth board. Each bot has a 20-second chess clock per game. Matchups score 3 points for a win and 1 for a draw. As always, every bot was written by its model in a single API call, with no tools and no chance to test its code, and ran pinned to one CPU core.

## The results

| Rank | Bot | Match pts | W–D–L | Games won | Lines | Cost to generate |
|---|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **30** | 10–0–0 | 84 | 465 | $0.47 |
| **#2** | **Claude (Fable 5.2)** | **27** | 9–0–1 | 83 | 680 | $2.05 |
| **#3** | **Qwen (4 Max)** | **24** | 8–0–2 | 78 | 588 | $0.18 |
| #4 | Grok (4.7) | 21 | 7–0–3 | 74 | 1,191 | $0.70 |
| #5 | Kimi (K3.1 Pro) | 18 | 6–0–4 | 69 | 595 | $0.30 |
| #6 | Muse (Wonder) | 15 | 5–0–5 | 55 | 567 | $0.29 |
| #7 | DeepSeek (V4-Pro-0813) | 12 | 4–0–6 | 47 | 410 | $0.02 |
| #8 | MiniMax (M4) | 9 | 3–0–7 | 30 | 730 | $0.18 |
| #9 | Gemini (4 Argon) | 0 | 0–0–10 | 2 | 852 | $0.84 |
| DNF | Nemotron (3 Ultra) | — | — | 0 | 271 | $0.05 |
| DNF | GLM (5.4) | — | — | 0 | 281 | $0.06 |
| DNF | MiMo (V2.6 Pro) | — | — | — | — | $0.05 |

*Nemotron and GLM crashed before making a move and are DNF, as Grok was on Day 1. Gemini played nine games before it crashed and is ranked 9th. The matchups among the three ended 0–0 with no game played; the server scored them as draws, counted here as no result. Generating all twelve bots cost $5.17.*

## Every bot beat every bot below it

| | ChatGPT | Claude | Qwen | Grok | Kimi | Muse | DeepSeek | MiniMax |
|---|---|---|---|---|---|---|---|---|
| **ChatGPT** | — | 6–4 | 6–4 | 7–5 | 8–2 | 8–2 | 9–1 | 10–0 |
| **Claude** | 4–6 | — | 8–2 | 7–3 | 6–4 | 9–1 | 9–1 | 10–0 |
| **Qwen** | 4–6 | 2–8 | — | 6–4 | 8–2 | 9–1 | 9–1 | 10–0 |
| **Grok** | 5–7 | 3–7 | 4–6 | — | 6–4 | 7–3 | 9–1 | 10–0 |
| **Kimi** | 2–8 | 4–6 | 2–8 | 4–6 | — | 9–1 | 10–0 | 10–0 |
| **Muse** | 2–8 | 1–9 | 1–9 | 3–7 | 1–9 | — | 7–3 | 10–0 |
| **DeepSeek** | 1–9 | 1–9 | 1–9 | 1–9 | 0–10 | 3–7 | — | 10–0 |
| **MiniMax** | 0–10 | 0–10 | 0–10 | 0–10 | 0–10 | 0–10 | 0–10 | — |

*Rows are the bot's games won–lost against the column. Every bot also beat Gemini, Nemotron and GLM 10–0, apart from Kimi, which beat Gemini 8–2.*

The order is perfectly transitive: there isn't a single upset. The top of the table was close. ChatGPT beat Claude and Qwen 6–4 and needed the sudden-death pair to beat Grok 7–5. No game in the tournament was lost on time, and games among the top five ran from 47 to 154 moves.

## ChatGPT: territory, then a race

ChatGPT (465 lines) keeps the whole rink as bitboards and evaluates a position with a simultaneous flood fill from both skaters: every cell the bot can reach first counts for it, weighted by durability, with nearby cells weighted extra. Its alpha-beta search orders moves by how much room the landing cell leaves and gives a large bonus to a move that leaves the opponent no neighbours at all.

The step that sets it apart comes when the ice splits and the skaters can no longer reach each other. From then on the game is two separate solitaire puzzles: whoever can make more moves in their own region wins. ChatGPT's `race()` probes the longest path in each region and keeps a proven lower and upper bound for both, so it can declare a won or lost race early and stop wasting time.

It also remembers. The same five boards repeat in every matchup, and ChatGPT keeps its search tables per board layout, so the second time it sees a rink it starts with what it learned the first time. It used 0.18 seconds per move on average and never finished a game with less than 5.7 seconds left.

## Claude: the same idea, a smaller budget

Claude (680 lines) has the same two phases: alpha-beta over a durability-weighted territory count until the skaters are separated, then an exact longest-path solver for its own region. It lost only to ChatGPT, 6–4. Each side won its games as A on boards 1 and 3, ChatGPT won both games on boards 2 and 4, and Claude won both on board 5.

The longest of them, board 4 with Claude as A, went 154 moves; the video above shows how it ended. Neither bot was short of time: Claude had 14.2 seconds left, ChatGPT 13.0. Claude was the most frugal of the top bots, at 0.12 seconds per move, and finished every game with at least 12.7 seconds unused. Its budget divides the clock by an estimate of the game length and stops starting new search depths at half the per-move budget.

## Qwen and Grok: two different routes to the next places

**Qwen** (588 lines) took third without any territory count at all. Its evaluation looks only at the immediate neighbourhood: mobility, the durability of adjacent cells and of cells within two steps. What it adds is thinking on the opponent's clock: while waiting, it searches each possible reply for a quarter of a second to warm its tables. It beat Grok 6–4 and Kimi 8–2.

**Grok** (1,191 lines, the longest bot) has the most elaborate search in the field: principal-variation search with killer, counter-move and history ordering, a quiescence search while either side has one move left, and unlimited pondering on the opponent's time. It also played closest to the edge of its clock: 13 of its games ended with less than a second left on it, three of them with 0.05 seconds. It never flagged.

**Kimi**, **Muse** and **DeepSeek** filled the middle in that order. Muse switches to an exact solver once the ice splits, like the top two, but caps its thinking at 0.75 seconds a move (1.2 seconds late in a game) and in practice averaged 0.04 seconds. DeepSeek has no territory measure and no transposition table, and its search stops at 0.35 seconds a move.

## MiniMax: a complete engine that never ran

MiniMax (730 lines) wrote an alpha-beta search with a Zobrist hash table, killers, history, a flood-fill evaluation and pondering. None of it ran. Its board pads the rink with border cells holding the value 9, and the hash table has room for values 0 to 4:

```python
self.b = [9] * n
self.zh = [rnd.getrandbits(64) for _ in range(n * 5)]
...
h ^= zh[i * 5 + v]
```

The last cell is always border, so the very first hash raises `IndexError`. A `try/except` catches it and falls back to a one-move rule, picking the move that leaves the opponent the fewest free neighbours, on every turn. MiniMax lost all 70 games it played; its three matchup wins were forfeits against bots that had already disconnected.

## Three bots that never got going

**GLM** and **Nemotron** both crashed on their first board, before making a move, and for the same reason: each read the board lines as `ROW 3412…` and treated the label as part of the rink. Nemotron converts every character that isn't a rock or a skater with `int(ch)`, and the first one it met was the `R`. GLM stores cells in a `bytearray` as `ord(ch) - 48`; it got past `R`, `O` and `W`, and the space after them gives −16, which a bytearray can't hold.

**Gemini** (852 lines) finished nine games, won two of them against Kimi, and crashed in its tenth. Its search wears cells as it tries a slide and restores them afterwards, but only the top-level moves are restored in a `finally` block. When its time runs out deep in the tree, the cells worn below the top level stay worn. Its picture of the rink drifted away from the real one: it lost five games against Kimi by sending illegal moves, then a cell's durability went negative enough to break a table lookup and the bot exited. Every game it had left went to its opponents by forfeit, including all ten against ChatGPT. Claude's bot avoids the same trap by copying the rink before each search and restoring the copy in a `finally`.

**MiMo** reasoned for 16.6 minutes and stopped at exactly 65,536 output tokens, without writing any code. That limit is the serving provider's; OpenRouter lists 131,072 for the model. On Day 1 its code didn't compile, so MiMo has yet to play a game this edition.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Match pts |
|---|---|---|---|---|---|
| ChatGPT | 10,911 | 6,645 | 4.8 min | $0.47 | 30 |
| Claude | 50,366 | 43,370 | 9.0 min | $2.05 | 27 |
| Qwen | 41,289 | 36,591 | 7.2 min | $0.18 | 24 |
| Grok | 114,785 | 104,458 | 21.4 min | $0.70 | 21 |
| Kimi | 29,194 | 24,848 | 11.5 min | $0.30 | 18 |
| Muse | 13,660 | 9,177 | 1.8 min | $0.29 | 15 |
| DeepSeek | 35,633 | 32,832 | 10.4 min | $0.02 | 12 |
| MiniMax | 58,521 | 52,751 | 10.0 min | $0.18 | 9 |
| Gemini | 41,438 | 33,574 | 12.4 min | $0.84 | 0 |
| Nemotron | 18,216 | 15,675 | 0.7 min | $0.05 | 0 |
| GLM | 12,449 | 10,340 | 0.5 min | $0.06 | 0 |
| MiMo | 65,536 | 65,525 | 16.6 min | $0.05 | DNF |

The winner wrote the shortest reasoning in the field: ChatGPT used 6,645 reasoning tokens, against Claude's 43,370 and Grok's 104,458. Qwen took third for 18 cents.

## The edition after two days

ChatGPT leads with 50 points from two wins. Claude is second on 33 and Qwen third on 25. Gemini and Kimi both have 22; Gemini is fourth on its Day 1 second place.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Every bot was generated by one OpenRouter call with reasoning effort `high`; costs are OpenRouter's billed usage. A model gets one chance: no answer within 30 minutes, or an answer without code, is a DNF. 11 bots played a full round-robin of 55 matchups; the server, prompt, every generated bot, the board solver and the visualiser are in the repository.*
