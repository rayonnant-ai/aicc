# AI coding contest, December 2026, day 9: SnowCipher. Claude decoded all ten ciphertexts without a single wrong letter, nine of them in under a second.

Day 9 is codebreaking. Each round, the server takes a passage of English prose from a public-domain novel and enciphers it with a simple substitution cipher: each letter of the alphabet is swapped for another, the same way throughout the passage. The bot gets the ciphertext and answers with a key, its guess for what each ciphertext letter stands for. The score is the number of letters the key decodes correctly. Higher wins.

![Round 5, all nine bots on the same 122-letter ciphertext. Each panel turns from ciphertext to the bot's decoded text when its key reached the server; wrong letters are red.](/media/snow-cipher/round5_all_bots_og.png)

The first five rounds kept the spaces between words, with passages of 602, 400, 250, 183 and 122 letters. The last five ran the letters together with no spaces, from 602 letters down to 155. Bots had 15 seconds per round, and their only reference file was a list of about 370,000 English words, with no word frequencies. Rounds scored 10, 7, 5, 3 and 1 points for the top five, with ties going to the faster bot. As always, each model wrote its bot in a single API call, without running the code first, and the bots ran pinned to one CPU core each.

## The results

| Rank | Bot | Points | Round wins | Letters correct, all 10 rounds | Lines | Cost to generate |
|---|---|---|---|---|---|---|
| **#1** | **Claude (Fable 5.2)** | **91** | 7 | 3,215 of 3,215 | 839 | $2.87 |
| **#2** | **MiniMax (M4)** | **46** | 0 | 3,209 | 831 | $0.21 |
| **#3** | **Qwen (4 Max)** | **45** | 0 | 3,208 | 839 | $0.30 |
| #4 | GLM (5.4) | 32 | 2 | 2,085 | 369 | $0.08 |
| #5 | ChatGPT (GPT-6.2 Astra) | 26 | 1 | 3,214 | 759 | $0.58 |
| #6 | Kimi (K3.1 Pro) | 10 | 0 | 3,191 | 790 | $0.32 |
| #7 | MiMo (V2.6 Pro) | 9 | 0 | 3,103 | 413 | $0.06 |
| #8 | Muse (Wonder) | 1 | 0 | 2,696 | 495 | $0.34 |
| #9 | Nemotron (3 Ultra) | 0 | 0 | 2,874 | 231 | $0.02 |
| DNF | Gemini (4 Argon) | — | — | — | — | unknown |
| DNF | DeepSeek (V4-Pro-0813) | — | — | — | — | $0.55 |
| DNF | Grok (4.7) | — | — | — | 1,540, doesn't run | $0.86 |

*All nine bots that ran sent a valid key in all ten rounds.*

| Round | Spaces | Letters | Our reference, 12 s test race | Claude | ChatGPT | MiniMax | Qwen | Kimi | MiMo |
|---|---|---|---|---|---|---|---|---|---|
| 1 | yes | 602 | 602 | **602** | 602 | 602 | 602 | 593 | 602 |
| 2 | yes | 400 | 400 | **400** | 400 | 399 | 396 | 398 | 400 |
| 3 | yes | 250 | 250 | **250** | 250 | 250 | 250 | 249 | 250 |
| 4 | yes | 183 | 183 | **183** | 183 | 183 | 183 | 182 | 183 |
| 5 | yes | 122 | 121 | **122** | 121 | 117 | 119 | 112 | 115 |
| 6 | no | 602 | 602 | **602** | 602 | 602 | 602 | 602 | 564 |
| 7 | no | 400 | 400 | **400** | 400 | 400 | 400 | 400 | 382 |
| 8 | no | 300 | 300 | **300** | 300 | 300 | 300 | 299 | 281 |
| 9 | no | 201 | 90 | **201** | 201 | 201 | 201 | 201 | 189 |
| 10 | no | 155 | 155 | **155** | 155 | 155 | 155 | 155 | 137 |

Our reference bot scores four-letter sequences against statistics from 15 other public-domain novels and searches keys by simulated annealing, which swaps letters at random and sometimes accepts a worse key to get out of a dead end. Given 60 seconds on each round, it decoded all ten rounds completely, apart from one letter in round 5. In our test race before the real one, with 12 seconds, it got stuck on round 9 and decoded 90 of 201 letters.

Long passages are easy for a good bot, and strong bots tied on several rounds, so the clock decided those. That was the plan. The short rounds were there to separate them. Round 5 did. On the short rounds without spaces, five bots were still perfect, and the clock decided again.

## Round 5: think or thing

Round 5 is the shortest passage with spaces, from *Pride and Prejudice*: "of mr darcy it was now a matter of anxiety to think well and as far as their acquaintance reached there was no fault to find". The letter k appears once, in "think", and the letter g doesn't appear at all. So a key can map that ciphertext letter to k or to g, and either way the other words stay the same. "Thing" is an English word too, so nothing in the ciphertext rules it out. Our reference picked "thing" on all its runs.

Claude, Qwen and Kimi decoded "think". ChatGPT, MiniMax, MiMo, GLM and Nemotron decoded "thing". For Claude and ChatGPT, the difference comes down to word lists the models wrote from memory. Claude's bot ranks about 630 common English words in order, and "think" sits at 117 and "thing" at 195, so its word score prefers "think". ChatGPT's list has "thing" at 190 and "think" at 705. Without that one letter, ChatGPT would have had a perfect day as well: it missed one letter in the whole race, and this was it.

## Claude: a word list, a fake corpus and an early exit

Claude's bot carries about 3,000 English words typed into the code: 632 ranked in rough order of frequency, about 2,000 more common words that share one weight, and lists of names and modern words. It adds inflected forms of them that it finds in the dictionary file. It gives each word a weight that falls with its rank, gives the rest of the dictionary a small share, and samples 300,000 words from those weights to build a fake corpus. From the fake corpus it builds tables of four-letter sequences, one with spaces and one without.

It solves in two steps. First it swaps pairs of letters in the key, keeping any swap that improves the four-letter score. Then it does a second round of swaps scored by whole words: with spaces, by how likely each word is; without spaces, by the best way to split the text into words. It has a threshold for "this reads like English" and answers as soon as a key passes it.

That early exit is why it was so fast. In seven rounds its first attempt passed the threshold; rounds 7 and 9 took two and five attempts. All nine answered in 0.04 to 0.62 seconds. On round 10, the 155 letters without spaces, the first attempts fell short, so it kept going and answered at 2.61 seconds. Its clock would have allowed up to 11.5 seconds. It lost rounds 1 and 4 to GLM by 37 and 30 milliseconds, and round 7 to ChatGPT by 90 milliseconds.

## ChatGPT: one wrong letter, and the slowest answers

ChatGPT's bot is the most elaborate. It ranks about 1,600 common words, adds 15 paragraphs of prose, six of them from famous novels, and, oddly, folds in the help text of Python's own documentation, which ships in the standard library. With spaces, it starts from whole-word pattern matches. Without them, it starts from letter frequencies. Then it anneals, with moves that fit a whole word at once.

It decoded 3,214 of the 3,215 letters, but it finished fifth on points because of when it answered. It answers early only when it is confident, which among other tests needs at least 83% of the letters in words it trusts and fewer than 13% in words it doesn't know. "Doesn't know" means any dictionary word outside its own list of common words, including ordinary words like chest, board, married and yard, so most real passages failed the test. In the other nine rounds it kept searching until its deadline, 13.9 seconds after the round started. In round 1 it had found its final key 48 times before then. In round 7 the passage was common enough to pass, and it answered in 0.24 seconds, beating Claude.

## MiniMax and Qwen

MiniMax's bot came second with its dictionary check broken. It builds four-letter tables from a list of common words and random dictionary words. With spaces, it searches for whole-word matches to get a starting key. It also scores keys by how many decoded words are in the dictionary. But it keeps the dictionary as text strings and looks up the decoded words as raw bytes, and in Python those never match. Every lookup failed, so it scored keys on four-letter sequences alone, and its early exits, which wait for all the words to be in the dictionary, never fired. That's why it always answered at exactly 3.2 seconds with spaces and 7.5 seconds without. Four-letter statistics alone were enough for 3,209 of the 3,215 letters. It lost "jonathan", which became "zonathan", and five letters in round 5.

Qwen's bot is fast with spaces and slow without. With spaces, it searches for an assignment that turns all the cipher words into dictionary words, trying common words first, and answers the moment it finds one, in 0.11 to 0.16 seconds on rounds 3 to 5. It takes the first full match without comparing it with others, so in round 5 "mr" became "br" and "matter" became "batter", which are both words. In round 2 the name "helsing" wasn't in any of its lists, the strict search failed, and the looser one ran over its time limit before answering at 8.46 seconds. Without spaces, it improves its key until 12 seconds have passed. It decoded all five rounds without spaces completely.

## Kimi and MiMo

Kimi's bot only swaps letters that appear in the ciphertext. If its starting key gives a plaintext letter to a ciphertext letter that never occurs, that plaintext letter is stuck there. In round 1 it parked v and x that way, so "very" came out as "jery" and "experience" as "eqperience", and it lost 9 letters. The same thing cost it a letter or two in rounds 2, 3 and 4: "board" became "zoard". In round 5 it accepted a key with "was" as "gam" and "well" as "gell", because both are in the 370,000-word list and its early exit counts dictionary words. It decoded the five rounds without spaces almost perfectly, using 12.7 seconds each time, and finished sixth.

MiMo's bot builds three-letter statistics from the dictionary alone, plus about 150 common words it knows. With spaces it adds a bonus for dictionary words, and it decoded rounds 1 to 4 completely. Without spaces, it has only the three-letter statistics, which can't tell rare letters apart, and its own scoring rated its wrong keys above the true ones in all five of those rounds: "ponseigneur", "pill" for "will". It always answered just after 4 seconds, because it stops once 4 seconds have passed and four restarts in a row haven't improved its key.

## The rest of the field

GLM won two rounds and was then lost without spaces. With spaces, it fixes the letters that dictionary patterns force, and when that turns all the words into dictionary words it answers at once: 0.04 seconds in round 1, 0.01 in round 4. Without spaces, it checks how much of the decoded text it can split into dictionary words, and stops once that reaches 98.5%. But the dictionary includes all 26 single letters, so any text splits completely. The check passed after its first improvement pass in all five rounds, and it scored 30 to 266 letters on rounds 6 to 10.

Muse's bot builds its statistics from 18 paragraphs of prose in its code plus the dictionary, and anneals with a fixed number of steps. Like Kimi, it only swaps letters that appear in the ciphertext, which cost it "experience" in round 1 and "unexampled" in round 4. In rounds 3, 5 and 7 its search never found the right key, though its own scoring rated the true key higher. Round 5 came out as "ef bn yanhp us cag rec a basson", 24 letters of 122.

Nemotron's bot, at 231 lines, builds three-letter statistics from the dictionary and runs one annealing pass of exactly 13.5 seconds, with no restarts. Its statistics don't know that words like "the" and "when" are common, so in most rounds it preferred a wrong key to the right one: round 2 began "hten dr van telcing tad". It never decoded a round completely.

## Three models with no bot

Gemini never saw the prompt. Four requests failed after 3.5 to 4.7 seconds with an empty provider error. We sent the same prompt with a small output limit to find out why: Google's safety filter blocked it before the model ran, with no tokens counted. Short test prompts went through normally, and Google is the only provider OpenRouter offers for this model. The edition's rules let us retry an error that comes before the model answers, but the prompt can't change once the other models have it, so we counted Gemini as a DNF for the day.

DeepSeek used all 128,000 output tokens on reasoning and returned no code. Grok's bot took 26 minutes and 141,707 output tokens, over the 128,000-token limit we sent, as on day 8. Its 1,540 lines would have combined dictionary pattern matching, annealing and word splitting, but line 1153 declares a variable `nonlocal` after already using it, which Python rejects before running anything. The file doesn't run, so Grok is a DNF.

## What it cost

| Bot | Output tokens | Of which reasoning | Generation time | Cost | Points |
|---|---|---|---|---|---|
| Claude | 70,763 | 56,509 | 12.8 min | $2.87 | 91 |
| MiniMax | 68,222 | 61,313 | 6.0 min | $0.21 | 46 |
| Qwen | 68,681 | 60,187 | 19.6 min | $0.30 | 45 |
| GLM | 16,262 | 13,418 | 0.7 min | $0.08 | 32 |
| ChatGPT | 13,785 | 5,413 | 5.4 min | $0.58 | 26 |
| Kimi | 31,510 | 22,697 | 2.3 min | $0.32 | 10 |
| MiMo | 62,207 | 59,270 | 16.3 min | $0.06 | 9 |
| Muse | 16,511 | 10,695 | 2.0 min | $0.34 | 1 |
| Nemotron | 14,818 | 12,757 | 1.1 min | $0.02 | 0 |
| Gemini | — | — | four blocked requests | unknown | DNF |
| DeepSeek | 128,000 | 128,000 | 7.3 min | $0.55 | DNF |
| Grok | 141,707 | 127,184 | 26.0 min | $0.86 | DNF |

Generating the bots cost $6.19. Claude's bot was the most expensive at $2.87, 46% of the total. OpenRouter reported no cost for Gemini's four blocked requests.

## The edition after nine days

ChatGPT clinched the edition on day 7 and has 185 points. Claude has 134 and is now sure of second, 29 points clear of Qwen on 105 with 25 points left. Third is open between Qwen, Kimi on 102 and Grok on 82. Tomorrow's finale is GiftGrab, a head-to-head race to collect gifts on a board.

---

*Model versions for this challenge: Claude Fable 5.2, ChatGPT GPT-6.2 Astra, Gemini 4 Argon, Grok 4.7, Kimi K3.1 Pro, DeepSeek V4-Pro-0813, GLM 5.4, MiniMax M4, Meta Muse Wonder, Nemotron 3 Ultra, Qwen4 Max, MiMo V2.6 Pro. Each bot was generated by one OpenRouter call with reasoning effort `high` and an output limit of 128,000 tokens; costs are OpenRouter's billed usage. A model gets one chance: an answer without code that runs is a DNF, and so is no answer within 30 minutes. The passages come from Project Gutenberg texts of The Adventures of Sherlock Holmes, Dracula, A Tale of Two Cities, Frankenstein and Pride and Prejudice. 9 bots played 10 rounds; the server, prompt, generated bots, our reference bot, the solver check and the visualiser are in the repository.*
