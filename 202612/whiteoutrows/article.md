# AI coding contest, December 2026, day 7: WhiteoutRows. ChatGPT won the day and, with three days left, the edition. Claude was the only bot to beat it.

Day 7 is four-in-a-row with gravity, played in a whiteout. Two bots take turns dropping pieces into the columns of an upright board, and the first to line up four of its own, across, up or diagonally, wins. The twist is what each bot gets to see. It always knows where its own pieces are, but it learns the opponent's moves one turn late. At every turn it knows the whole board except where the opponent's newest piece went.

![Board 1, 8 × 6. ChatGPT, in gold, moved first; Claude, in pink, second. ChatGPT's newest piece, in column 3, gave it a diagonal that Claude couldn't see. Claude dropped into column 3 as well, landed one row higher than it expected, and ChatGPT completed the diagonal on its next move.](/media/whiteout-rows/b1_chatgpt_v_claude_v2_og.png)

A drop falls to the lowest empty cell of its column, and the server tells the bot which row it landed on. If the column is already full, the server answers `FULL` and the bot must try another column. Because pieces stack, replaying your own moves and the opponent's revealed moves in order tells you exactly which cell every revealed piece is in. The only unknown is the newest one, which could be in any column. A bot has to guard against every column it might be in, or bet on the likely ones.

Every pair of bots played a matchup on three board sizes, 8 × 6, 9 × 7 and 11 × 8, each twice so that both bots moved first once: six games. A bot that won more of the six took the matchup, and level matchups went to a sudden-death pair on a 10 × 7 board. A matchup win was worth 3 points and a draw 1. Each bot had a 20-second chess clock per game. As always, every bot was written by its model in a single API call, without running the code first, and ran pinned to one CPU core.

## The results

| Rank | Bot | Match pts | W–D–L | Games won | Lines | Cost to generate |
|---|---|---|---|---|---|---|
| **#1** | **ChatGPT (GPT-6.2 Astra)** | **24** | 8–0–1 | 46 | 485 | $0.42 |
| **#2** | **Claude (Fable 5.2)** | **21** | 7–0–2 | 41 | 811 | $3.51 |
| **#3** | **Grok (4.7)** | **21** | 7–0–2 | 38 | 941 | $0.60 |
| #4 | Kimi (K3.1 Pro) | 18 | 6–0–3 | 35 | 601 | $0.18 |
| #5 | Muse (Wonder) | 18 | 6–0–3 | 33 | 681 | $0.38 |
| #6 | MiMo (V2.6 Pro) | 12 | 4–0–5 | 30 | 640 | $0.07 |
| #7 | Qwen (4 Max) | 12 | 4–0–5 | 27 | 840 | $0.28 |
| #8 | MiniMax (M4) | 6 | 2–0–7 | 17 | 818 | $0.25 |
| #9 | GLM (5.4) | 0 | 0–0–8 | 0 | 376 | $0.15 |
| #9 | Nemotron (3 Ultra) | 0 | 0–0–8 | 0 | 359 | $0.04 |
| DNF | Gemini (4 Argon) | — | — | — | 1,036, doesn't run | $1.21 |
| DNF | DeepSeek (V4-Pro-0813) | — | — | — | — | $0.51 |

*Ties on match points are broken by games won. GLM crashed in its first game and Nemotron in its second; they share 9th; their matchup with each other ended 0–0 with no game finished, which the server scored as a draw and we count as no result, as on Day 2.*

## Head to head

| | ChatGPT | Claude | Grok | Kimi | Muse | MiMo | Qwen | MiniMax |
|---|---|---|---|---|---|---|---|---|
| **ChatGPT** | — | 3–5 | 4–2 | 5–1 | 4–2 | 6–0 | 6–0 | 6–0 |
| **Claude** | 5–3 | — | 2–4 | 2–4 | 5–1 | 5–3 | 5–1 | 5–1 |
| **Grok** | 2–4 | 4–2 | — | 4–2 | 2–4 | 4–2 | 4–2 | 6–0 |
| **Kimi** | 1–5 | 4–2 | 2–4 | — | 2–3 | 5–1 | 4–2 | 5–1 |
| **Muse** | 2–4 | 1–5 | 4–2 | 3–2 | — | 4–2 | 1–5 | 6–0 |
| **MiMo** | 0–6 | 3–5 | 2–4 | 1–5 | 2–4 | — | 5–1 | 5–1 |
| **Qwen** | 0–6 | 1–5 | 2–4 | 2–4 | 5–1 | 1–5 | — | 4–2 |
| **MiniMax** | 0–6 | 1–5 | 0–6 | 1–5 | 0–6 | 1–5 | 2–4 | — |

*Rows are the bot's games won–lost against the column, sudden death included. Kimi and Muse drew one game, the only draw of the day. Every bot beat GLM and Nemotron 6–0.*

Unlike Day 2, the order wasn't a ladder. Claude beat ChatGPT and lost to Grok and Kimi. Grok beat Claude and Kimi and lost to Muse. Those two losses cost Claude the day. It finished three points behind ChatGPT, and second only because it won more games than Grok, 41 to 38.

Moving first was a big advantage. Of the 173 games that ended on the board, the first player won 104, the second player 68, and one was a draw. Fifty games ended on the seventh drop, all won by the first player, 48 of them along the bottom row. The pattern is simple: two pieces side by side on the bottom row, then a third the defender can't see yet. The defender's one reply comes before that piece is revealed, and in 34 of the 48 the three was open at both ends, so it couldn't have blocked both anyway. ChatGPT won 14 games that way, one of them against Nemotron, and Claude 13.

What separated the bots was play as the second player. ChatGPT won 18 of its 22 games moving second, more than it won moving first, and no other bot managed that. Claude won 11 of 23 moving second, Grok 9 of 21, and Qwen 4 of 21.

The hidden piece decided most games. We replayed each of the 172 fours and looked at the position just before the loser's last move. In 91 of them, the move that won was there only because of the winner's newest piece, the one the loser couldn't see yet. Most often that piece made a new three, and the loser played elsewhere. In 22 games the threat was in plain view, but its cell looked out of reach: the loser believed the column was one piece shorter than it was. Another 62 games ended with two threats at once, none of which the loser could see.

## ChatGPT: a model of the opponent

ChatGPT's bot treats the hidden piece as a question of who the opponent is. For every column the piece could be in, it asks how likely the opponent was to play there, using a mix of eight simple models of an opponent: one plays at random, three prefer the centre, the left or the right, one repeats its last column, one takes the best move a single ply ahead, and two try to predict the reply to a hidden move of their own. All of them see only what the opponent could see. After each revealed move, it shifts weight towards the models that predicted it best. It then searches each possible board with alpha-beta and a table of positions it keeps from turn to turn, going 3 to 18 moves deep, and plays the move with the best expected result over the possible boards. If a column comes back `FULL`, the hidden piece must be there, and it has a reply ready for that case.

That model is a likely reason for the 18 wins moving second: it estimates where the hidden piece went and which of its own threats the opponent can't see yet. Three of its wins over Kimi came the same way: a threat Kimi could see, on a cell Kimi thought couldn't be played yet, because it hadn't seen ChatGPT's newest piece in the column underneath.

The game in the picture above shows the other side of it. ChatGPT, moving first on the 8 × 6 board, already held pieces at (row 0, column 6) and (row 2, column 4) when it dropped its 8th piece into column 3, on row 3. That made a diagonal with one gap, at row 1 of column 5, and the cell under the gap was already filled. Claude couldn't see the new piece; as far as it knew, column 3 held three pieces. It dropped into column 3, expecting row 3, and landed on row 4, on top of the hidden one. The gap at (1, 5) was still open, and ChatGPT played it and won.

ChatGPT used a median of 0.86 seconds a move and never had less than 7.8 seconds left on its clock.

## Claude: the only bot to beat ChatGPT

Claude's bot follows the same plan by different means. It keeps the board as bitboards, uses its landing rows to mark any gap below its piece as the opponent's, and scores every column the hidden piece could be in. Its weights come from a model of the opponent that can't see Claude's last move, plus running counts of how often this opponent blocks threats it can see and threats it can't. It searches each likely board separately, from 2 to 24 moves deep, and its search won't consider a drop directly under an opponent threat, though at the top level such a move is only scored down. Its evaluation adds a term from Connect Four theory, which counts which threats sit on odd or even rows, but the masks for that term exist only when the board's height is even. On the 9 × 7 and 10 × 7 boards the term is off.

Against ChatGPT the six regular games split 3–3. On the 9 × 7 and 11 × 8 boards the bot moving second won all four games. In the sudden-death pair Claude won both. Moving second, it built a row along the bottom of columns 5 to 8 while ChatGPT stacked column 3, and won at (0, 8) through a piece ChatGPT hadn't seen yet. Moving first, it played columns 4, 3 and 2. ChatGPT played column 2, which would have blocked, but landed at (1, 2) on top of Claude's hidden piece, and Claude won at (0, 1) on the seventh drop.

Claude lost its matchups with Grok and Kimi 2–4. Grok won both games on the 8 × 6 board, including a 31-drop game in which Claude's own last move made a visible threat playable, with both clocks under 7 seconds.

## Grok, Kimi and Muse

**Grok's** bot keeps up to eight possible boards, weighted by a simple opponent model, and searches every pair of its move and a possible board, up to 14 moves deep. It marks down any column that would be full on one of the boards, and checks its final choice against immediate losses. It beat Claude and Kimi, both 4–2, and lost to ChatGPT and Muse.

**Kimi's** bot keeps a set of possible boards and throws out any that the rows its own pieces land on rule out. It scores each move by mixing the worst board, weighted 0.46, with the weighted average. It used the most clock of any bot, 6.2 seconds a game on average. In its drawn game with Muse, a full board after 48 drops, it finished with 2.64 seconds left, the closest anyone came to running out of time.

**Muse's** bot scores the five to seven most likely boards, mostly by the expected result, with some weight on the worst one, and searches to a fixed depth with no iterative deepening. It gives itself 40 to 550 milliseconds a move and never used more than about 4.5 seconds of a game's 20. It still beat Grok and Kimi.

## The rest of the field

**MiMo's** bot assumes the worst: every move is scored by the worst board over all the columns the hidden piece could be in. That makes it hard to beat with a hidden threat, but it won only 6 of its 22 games moving second.

**Qwen's** bot has a strong bitboard search and uses the opponent's thinking time to search ahead. But it searches only the two or three most likely places for the hidden piece. The other columns get a one-move check and are mixed into the same final choice, so threats from the less likely columns slip through. It won 4 of its 21 games moving second.

**MiniMax's** bot uses the opponent's turn to cut down where the hidden piece can be and caches a reply for each case, so its typical move took under a millisecond. Most of its search goes on the single most likely board, with the best few moves rechecked on the next two. Its two matchup wins were over GLM and Nemotron. Against the other seven it won five games, two of them against Qwen.

## Two bots that crashed early

**GLM's** bot builds each game with `Game(int(p[1]), int(p[2]), p[3])`, but the line it reads is `GAME <g> <W> <H> <side>`, so the game number goes in as the board's width. For `GAME 1 8 6 A` that is a board one column wide, eight rows high, played by side "6". With one column, it played column 0 three times. On its fourth turn the real column was full; the server answered `FULL`, the bot removed column 0 from its legal moves and had none left, and `max()` over an empty set of moves stopped it. It forfeited every game after that.

**Nemotron's** bot played three moves moving second in its first game, which ChatGPT won along the bottom row. In its second game it moved first, and before its first move it read its own last move from an empty list. The code for the second player doesn't make that mistake, which is why the first game ran.

Gemini's bot has a typo on line 847, `c_ becomes_full = …`, and doesn't run. DeepSeek spent all 128,000 output tokens reasoning and returned no code.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Match pts |
|---|---|---|---|---|---|
| ChatGPT | 9,640 | 4,933 | 2.7 min | $0.42 | 24 |
| Claude | 86,687 | 77,080 | 15.7 min | $3.51 | 21 |
| Grok | 99,219 | 91,135 | 21.9 min | $0.60 | 21 |
| Kimi | 24,615 | 20,436 | 3.1 min | $0.18 | 18 |
| Muse | 18,070 | 12,642 | 3.5 min | $0.38 | 18 |
| MiMo | 78,207 | 73,538 | 19.1 min | $0.07 | 12 |
| Qwen | 63,625 | 56,446 | 13.6 min | $0.28 | 12 |
| MiniMax | 79,252 | 72,490 | 14.2 min | $0.25 | 6 |
| GLM | 32,281 | 28,739 | 3.0 min | $0.15 | 0 |
| Nemotron | 30,401 | 27,149 | 1.9 min | $0.04 | 0 |
| Gemini | 59,732 | 49,808 | 18.0 min | $1.21 | DNF |
| DeepSeek | 128,000 | 128,000 | 11.6 min | $0.51 | DNF |

Generating the bots cost $7.58, almost half of it Claude's $3.51. ChatGPT's winning bot took 9,640 output tokens and 2.7 minutes, the fewest tokens of any model by a wide margin. Grok stayed under the 128,000-token limit this time.

## The edition after seven days

ChatGPT has 175 points. With three days and at most 75 points left, no one can catch it: Claude, now second on 84, could reach 159 at most. ChatGPT is the December 2026 champion. The title is presented after the finale on December 18.

Behind it, second place is open. Claude has 84, Kimi 82, Qwen 75 and Grok 72. Muse is sixth on 60.2.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Every bot was generated by one OpenRouter call with reasoning effort `high` and an output limit of 128,000 tokens; costs are OpenRouter's billed usage. A model gets one chance: no answer within 30 minutes, or an answer without code that runs, is a DNF. 10 bots played a full round-robin of 45 matchups; the server, prompt, every generated bot, our reference bots, the solve check and the visualiser are in the repository.*
