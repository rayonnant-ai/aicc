# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import math
import os
import random
import socket
import sys
import threading
import time
from collections import Counter

COMMON = """
the of and to in a is that for it as was with be by on not he i this are or his from at which but have an had they you were their one all we can her has there been if more when will would who so no she other its two these may then do first any my now such like our over man me even most made after also did many before must through back years where much your way well down should because each just those people how too little state good very make world still own see men work long get here between both life being under never day same another know while last might us great old year off come since against go came right used take three himself few house use during without again place around however home small found mrs thought went say part once general high upon school every dont does got united left number course war until always away something fact water though public put think almost hand enough far took head yet government system better set told nothing night end why called didnt eyes find going look asked later knew point next program business give group towards young days let face things several social given within felt along problem service room area four form often side important rather became whole among case large themselves certain possible although past nature known least present air open together different second times women white free sometimes themselves family body five themselves information question money order book power often themselves children seemed company mind country took development u national therefore name real themselves society anything mother father others full themselves am anything really already quite nor less whether early light story mean personal usually themselves actually near everything data food understanding theory rest makes sense perhaps final themselves kind friend themselves themselves
""".split()
COMMON_RANK = {w: i for i, w in enumerate(dict.fromkeys(COMMON))}

CORPUS = """
It is a truth universally acknowledged that a single man in possession of a good fortune must be in want of a wife. However little known the feelings or views of such a man may be on his first entering a neighbourhood, this truth is so well fixed in the minds of the surrounding families that he is considered as the rightful property of some one or other of their daughters.

The quick brown fox jumps over the lazy dog. A journey of a thousand miles begins with a single step. In the beginning there was nothing but a vague idea and a strong desire to understand the world. We learn by doing, by making mistakes, and by trying again when the work becomes difficult. The most important thing is not to stop questioning.

The sun rose slowly above the hills and the first light of morning spread across the fields. Birds called from the trees while a cool wind moved through the grass. It was a quiet day, and for a moment the whole world seemed to be at peace. In the distance a man walked along the road toward the village. He had travelled all night and was looking forward to a hot meal and a place to rest.

When people work together they can achieve things that would be impossible for one person alone. Every member of a group brings different knowledge, experience, and skill. Good leadership means listening as well as speaking. It means making clear decisions, accepting responsibility, and helping others do their best. Success is rarely the result of chance. More often it comes from patience, careful planning, and sustained effort.

The history of every country is shaped by the lives of ordinary people. They build houses, grow food, raise children, and pass their stories from one generation to the next. Great events may attract our attention, but the small choices of daily life are just as important. A letter written to a friend, a promise kept in difficult times, or an act of kindness to a stranger can have consequences that last for many years.

Science gives us a way to ask questions about nature and to test our answers against evidence. A theory is useful only when it explains what we observe and makes predictions that can be checked. Even the best theory may need to change when new facts are discovered. This is not a weakness but a source of strength. Knowledge grows because we are willing to admit that we were wrong.

The city was busiest in the early evening. People were leaving their offices and shops, cars moved slowly through the crowded streets, and the windows of restaurants glowed with warm light. At the central station hundreds of passengers waited for trains. Some were going home to their families, while others were beginning long journeys to places they had never seen. Above the noise came the regular announcement of arrivals and departures.

She opened the old book and turned the pages with care. The paper had become yellow with age, and some of the words were difficult to read. Between two chapters she found a small photograph and a folded map. There was no name on either of them, but a date had been written in the corner. She wondered who had put them there and why they had remained hidden for so long.

There are many reasons why a simple plan can fail. We may not have enough time or money, we may misunderstand the problem, or circumstances may change in ways that nobody expected. The sensible response is to examine what happened without looking for someone to blame. Then we can decide what should be done differently. Experience is valuable only when we learn from it.

Children are naturally curious about the world around them. They ask why the sky is blue, where rain comes from, and how birds know where to go in winter. Adults sometimes stop asking such questions because they believe that everything has already been explained. Yet there is always more to discover. A new way of looking at a familiar thing can be the beginning of understanding.

The road followed the river through a narrow valley. On both sides steep rocks rose above the water, covered here and there with small trees. After several hours the valley opened into a wide green plain. Far away they could see the dark line of a forest and, beyond it, the mountains shining in the afternoon sun. According to their map the next town lay on the other side of the river.

Good writing is usually clear and direct. Choose words that express your meaning, and remove anything that does not help the reader. Short sentences can be powerful, but variety is also important. Read what you have written and listen to its rhythm. If a passage sounds awkward or confusing, it probably needs further work. The purpose of revision is not merely to correct errors but to make the thought more precise.

For most of human history travel was slow and dangerous. News could take weeks or months to reach another part of the world. Today we can speak to someone on another continent in an instant. These changes have brought many benefits, but they have also created new problems. Information moves so quickly that it is often difficult to know what is true. We must learn to judge sources carefully and to resist the pressure to react before we understand.

The garden lay behind the house, sheltered from the wind by a high stone wall. In spring the beds were filled with colour, and in summer the air smelled of roses and cut grass. There were apple trees near the gate and a wooden seat beneath the largest of them. It was her favourite place to sit with a book, especially in the evening when the heat of the day had passed.

No single answer will satisfy everyone. Different people have different needs, and a decision that seems fair to one group may appear unjust to another. The best we can do is to listen carefully, explain our reasons, and remain open to criticism. Respect does not require agreement. It requires us to recognise that other people may have good reasons for seeing the matter in another way.

He had promised to return before dark, but the storm made the journey impossible. Rain struck the windows and thunder rolled across the valley. The fire had burned low, so he added another log and sat watching the flames. Outside, the road disappeared into darkness. He thought about the people waiting for him and hoped that they would understand the delay.

Language changes as people find new ways to express their ideas. Words enter common use, old meanings disappear, and expressions that once seemed strange become familiar. Rules are useful because they help us communicate, but they should not hide the fact that language is a living thing. Its purpose is to carry meaning from one mind to another.

The experiment produced an unexpected result. At first they assumed that one of the instruments was faulty, but repeated measurements gave the same numbers. After checking every part of the procedure, they began to consider a different explanation. If their new idea was correct, it would solve several problems that had puzzled researchers for years. Much more work would be needed before anyone could be certain.

On the last morning of the holiday they walked down to the beach. The tide was out and the wet sand reflected the sky. A few children were building a castle near the water while their parents watched from the steps. They stayed until it was time to leave, then climbed the hill to the hotel without speaking. Each of them wanted to remember the place exactly as it was.

It is easy to judge a decision when we already know what happened afterwards. At the time the choice may have been far less clear. Information was incomplete, several outcomes were possible, and every course of action involved some risk. A fair assessment must consider what was known then, not only what is known now.

The train moved north through flat country. Fields and small villages appeared and vanished beyond the window. Most of the passengers slept or read, lulled by the steady sound of the wheels. Near noon the weather changed and dark clouds gathered ahead. By the time they reached the capital, rain was falling heavily and umbrellas filled the streets around the station.

We often remember an event differently from the people who shared it with us. Memory is not a perfect record. It selects some details and loses others, influenced by our feelings and by later experience. This does not mean that every memory is false, but it does mean that certainty should be treated with care.

A community needs places where people can meet without a special reason. Parks, libraries, markets, and small local shops provide opportunities for conversation and cooperation. When such places disappear, people may live close together while knowing very little about their neighbours. Shared spaces help create a sense of belonging.

The door opened before she could knock. An elderly woman stood in the hall, holding a lamp and looking at her with surprise. For a moment neither of them spoke. Then the woman smiled and stepped aside. The room beyond was warm and crowded with furniture, and somewhere in the house a clock began to strike.

Every problem looks different once it has been divided into smaller parts. Begin with what you know, identify what is missing, and test the simplest explanation first. If that fails, try another approach. Progress is often slow, but each unsuccessful attempt can reveal something useful.

After the meeting ended, several people remained behind to continue the discussion. They had reached agreement on the main question, but many details were still unresolved. It was decided that a smaller group would prepare a report before the end of the month. Everyone understood that the real work was only beginning.

The value of education lies not only in the facts we remember but in the habits of thought we develop. We learn to compare ideas, to ask for evidence, and to explain our conclusions. These abilities are useful in every kind of work and in every part of life.

Winter came early that year. Snow covered the roofs and gathered along the fences, and the river froze at its edges. People rose in darkness and returned home in darkness. Yet there was pleasure in the bright cold air, in the sound of boots on frozen ground, and in the warmth of a room after a long walk outside.

The best decisions are not always the most popular ones. Sometimes it is necessary to accept a small disadvantage now in order to avoid a greater problem later. Patience can be difficult when others demand immediate action, but haste often creates the very difficulties it was meant to prevent.

By the end of the day they were tired but satisfied. The work had taken longer than expected, and several things had gone wrong, but the final result was better than any of them had hoped. They packed their tools, turned off the lights, and walked together toward the road.
"""

ENG_ORDER = "etaoinshrdlcumwfgypbvkjxqz"
ENG_FREQ = (12.7, 9.1, 8.2, 7.5, 7.0, 6.7, 6.3, 6.1, 6.0, 4.3,
            4.0, 2.8, 2.8, 2.4, 2.4, 2.2, 2.0, 2.0, 1.9, 1.5,
            0.98, 0.77, 0.15, 0.15, 0.095, 0.074)
ENG_LOG = [math.log(x / 100.0) for x in ENG_FREQ]
ENG_INDEX = {c: i for i, c in enumerate(ENG_ORDER)}


def letters_only(s):
    return "".join(c for c in s.lower() if "a" <= c <= "z")


def word_pattern(w):
    labels = {}
    out = []
    for c in w:
        if c not in labels:
            labels[c] = chr(97 + len(labels))
        out.append(labels[c])
    return str(len(w)) + ":" + "".join(out)


class Resource:
    def __init__(self):
        self.words = set(COMMON_RANK)
        self.patterns = {}
        for w in self.words:
            self.patterns.setdefault(word_pattern(w), []).append(w)
        self.q = self.build_q(None)
        self.ready = threading.Event()
        self.error = None

    def build_q(self, words):
        counts = [0] * 456976

        def add(text, weight):
            if len(text) < 4 or weight <= 0:
                return
            a = [ord(c) - 97 for c in text]
            code = ((a[0] * 26 + a[1]) * 26 + a[2]) * 26 + a[3]
            counts[code] += weight
            for i in range(4, len(a)):
                code = (code % 17576) * 26 + a[i]
                counts[code] += weight

        corpus = letters_only(CORPUS)
        add(corpus, 220 if words is not None else 1)
        common_text = letters_only(" ".join(COMMON_RANK))
        add(common_text, 5 if words is not None else 1)
        if words is not None:
            for w in words:
                if len(w) >= 4:
                    add(w, 1)
            for w, rank in COMMON_RANK.items():
                add(w, max(3, 1200 // (rank + 8)))
        else:
            for w, rank in COMMON_RANK.items():
                add(w, max(1, 40 // (rank + 3)))
        total = sum(counts)
        log_total = math.log(max(1, total))
        floor = -12.0
        q = [floor] * 456976
        for i, c in enumerate(counts):
            if c:
                v = math.log(c + 0.5) - log_total
                q[i] = v if v > floor else floor
        return q

    def load(self):
        try:
            base = os.path.dirname(os.path.abspath(__file__))
            path = os.path.join(base, "dictionary.txt")
            if not os.path.exists(path):
                path = "dictionary.txt"
            words = set()
            patterns = {}
            with open(path, "r", encoding="ascii", errors="ignore") as f:
                for line in f:
                    w = line.strip()
                    if not w:
                        continue
                    words.add(w)
                    if len(w) <= 32:
                        patterns.setdefault(word_pattern(w), []).append(w)
            for w in COMMON_RANK:
                if w not in words:
                    words.add(w)
                    patterns.setdefault(word_pattern(w), []).append(w)
            q = self.build_q(words)
            self.words = words
            self.patterns = patterns
            self.q = q
        except Exception as exc:
            self.error = exc
        finally:
            self.ready.set()


class Engine:
    def __init__(self, cipher_letters, q, rng, deadline):
        self.c = [ord(c) - 65 for c in cipher_letters]
        self.n = len(self.c)
        self.q = q
        self.rng = rng
        self.deadline = deadline
        self.counts = Counter(self.c)
        self.active = sorted(self.counts)
        starts = [set() for _ in range(26)]
        for i, ci in enumerate(self.c):
            lo = max(0, i - 3)
            hi = min(i, self.n - 4)
            for s in range(lo, hi + 1):
                starts[ci].add(s)
        self.starts = starts
        self.pair_cache = {}
        self.key = list(range(26))
        self.codes = []
        self.current_score = 0.0

    def pair_starts(self, a, b):
        k = a * 26 + b
        v = self.pair_cache.get(k)
        if v is None:
            v = tuple(sorted(self.starts[a] | self.starts[b]))
            self.pair_cache[k] = v
        return v

    def code_at(self, s):
        c = self.c
        k = self.key
        return ((k[c[s]] * 26 + k[c[s + 1]]) * 26 + k[c[s + 2]]) * 26 + k[c[s + 3]]

    def set_key(self, key):
        self.key = key.copy()
        self.codes = [self.code_at(s) for s in range(self.n - 3)]
        q = self.q
        self.current_score = sum(q[x] for x in self.codes)

    def full_q(self, key):
        c = self.c
        n = self.n
        code = ((key[c[0]] * 26 + key[c[1]]) * 26 + key[c[2]]) * 26 + key[c[3]]
        q = self.q
        total = q[code]
        for i in range(4, n):
            code = (code % 17576) * 26 + key[c[i]]
            total += q[code]
        return total

    def swap_delta(self, a, b):
        affected = self.pair_starts(a, b)
        q = self.q
        codes = self.codes
        old = 0.0
        for s in affected:
            old += q[codes[s]]
        self.key[a], self.key[b] = self.key[b], self.key[a]
        new = 0.0
        for s in affected:
            new += q[self.code_at(s)]
        self.key[a], self.key[b] = self.key[b], self.key[a]
        return new - old

    def apply_swap(self, a, b, delta):
        self.key[a], self.key[b] = self.key[b], self.key[a]
        for s in self.pair_starts(a, b):
            self.codes[s] = self.code_at(s)
        self.current_score += delta

    def steepest(self, max_sweeps=45):
        active = self.active
        for _ in range(max_sweeps):
            if time.monotonic() >= self.deadline:
                break
            best_delta = 1e-8
            best_pair = None
            for ii in range(len(active) - 1):
                a = active[ii]
                for b in active[ii + 1:]:
                    d = self.swap_delta(a, b)
                    if d > best_delta:
                        best_delta = d
                        best_pair = (a, b)
                if time.monotonic() >= self.deadline:
                    break
            if best_pair is None:
                break
            self.apply_swap(best_pair[0], best_pair[1], best_delta)
        return self.current_score

    def anneal(self, steps=600):
        active = self.active
        if len(active) < 2:
            return
        rng = self.rng
        for step in range(steps):
            if (step & 31) == 0 and time.monotonic() >= self.deadline:
                return
            a = active[rng.randrange(len(active))]
            b = active[rng.randrange(len(active) - 1)]
            if b >= a:
                b += 1
            d = self.swap_delta(a, b)
            t = 5.0 * ((0.08 / 5.0) ** (step / max(1, steps - 1)))
            if d >= 0.0 or rng.random() < math.exp(max(-50.0, d / t)):
                self.apply_swap(a, b, d)


class Solver:
    def __init__(self, resource, cipher, mode, deadline):
        self.cipher = cipher
        self.mode = mode
        self.deadline = deadline
        self.search_deadline = deadline - 0.55
        self.cipher_letters = cipher.replace(" ", "")
        self.n = len(self.cipher_letters)
        self.cipher_words = cipher.split() if mode == "SPACED" else []
        self.cword_counts = Counter(self.cipher_words)
        self.words = resource.words
        self.patterns = resource.patterns
        self.common = COMMON_RANK
        self.q = resource.q
        self.rng = random.Random(cipher + mode)
        self.counts = Counter(ord(c) - 65 for c in self.cipher_letters)
        self.active = sorted(self.counts)
        self.engine = Engine(self.cipher_letters, self.q, self.rng, self.search_deadline)
        self.candidates = {}
        self.best_q = -1e100
        self.best_key = None
        self.last_early = None

    def frequency_key(self, partial=None, jitter=False):
        key = [-1] * 26
        used = 0
        if partial is not None:
            for i, p in enumerate(partial):
                if p >= 0:
                    key[i] = p
                    used |= 1 << p
        remaining_cipher = [i for i in self.active if key[i] < 0]
        if jitter:
            avg = self.n / max(1, len(self.active))
            remaining_cipher.sort(key=lambda i: -(self.counts[i] + self.rng.uniform(-1.5, 1.5) * (avg + 2)))
        else:
            remaining_cipher.sort(key=lambda i: (-self.counts[i], i))
        remaining_plain = [ENG_INDEX[c] for c in ENG_ORDER if not (used >> ENG_INDEX[c]) & 1]
        for ci, pi in zip(remaining_cipher, remaining_plain):
            key[ci] = pi
            used |= 1 << pi
        rest = [p for p in range(26) if not (used >> p) & 1]
        it = iter(rest)
        for i in range(26):
            if key[i] < 0:
                key[i] = next(it)
        return key

    def decrypt_word(self, cw, key):
        return "".join(chr(97 + key[ord(c) - 65]) for c in cw)

    def word_bonus(self, key):
        bonus = 0.0
        for cw in self.cipher_words:
            w = self.decrypt_word(cw, key)
            l = len(w)
            rank = self.common.get(w)
            if rank is not None:
                bonus += 14.0 + 1.4 * l + max(0.0, 5.0 - rank / 150.0)
            elif w in self.words:
                bonus += 2.0 + 0.9 * l
            elif l == 1 and w not in ("a", "i"):
                bonus -= 6.0
            elif l >= 4:
                bonus -= 0.15 * l
        return bonus

    def spaced_metrics(self, key):
        known = 0
        common = 0
        for cw in self.cipher_words:
            w = self.decrypt_word(cw, key)
            if w in self.words:
                known += len(w)
            if w in self.common:
                common += len(w)
        return known, common

    def segmentation(self, key):
        text = "".join(chr(97 + key[ord(c) - 65]) for c in self.cipher_letters)
        n = len(text)
        neg = -1e100
        score = [neg] * (n + 1)
        cov = [0] * (n + 1)
        ccov = [0] * (n + 1)
        nw = [0] * (n + 1)
        score[0] = 0.0
        words = self.words
        common = self.common
        for i in range(n):
            base = score[i]
            if base == neg:
                continue
            v = base - 6.0
            if v > score[i + 1]:
                score[i + 1] = v
                cov[i + 1] = cov[i]
                ccov[i + 1] = ccov[i]
                nw[i + 1] = nw[i]
            maxl = min(24, n - i)
            for l in range(1, maxl + 1):
                w = text[i:i + l]
                rank = common.get(w)
                if rank is not None:
                    weight = 3.0 + 1.15 * l + max(0.0, 5.0 - 2.0 * math.log10(rank + 1))
                    is_common = 1
                elif l >= 2 and w in words:
                    weight = 0.8 + 0.72 * l
                    is_common = 0
                else:
                    continue
                j = i + l
                v = base + weight
                if v > score[j]:
                    score[j] = v
                    cov[j] = cov[i] + l
                    ccov[j] = ccov[i] + (l if is_common else 0)
                    nw[j] = nw[i] + 1
        return score[n], cov[n], ccov[n], nw[n]

    def consider(self, key, qscore=None):
        if qscore is None:
            qscore = self.engine.full_q(key)
        ks = "".join(chr(97 + p) for p in key)
        old = self.candidates.get(ks)
        if old is None or qscore > old[0]:
            self.candidates[ks] = (qscore, key.copy())
        if qscore > self.best_q:
            self.best_q = qscore
            self.best_key = key.copy()

    def csp_seeds(self, phase_deadline):
        if not self.patterns or not self.cipher_words:
            return []
        infos = []
        for cw, occ in self.cword_counts.items():
            if len(cw) < 3 or len(cw) > 32:
                continue
            cands = self.patterns.get(word_pattern(cw.lower()))
            if cands:
                infos.append((cw, cands, occ))
        if not infos:
            return []
        infos.sort(key=lambda x: (len(x[1]) / (len(x[0]) ** 2), -len(x[0])))
        infos = infos[:24]
        states = []
        nodes = [0]
        node_limit = 3600

        def compatible(cw, cand, mapping, used):
            for c, p in zip(cw, cand):
                ci = ord(c) - 65
                pi = ord(p) - 97
                m = mapping[ci]
                if m >= 0:
                    if m != pi:
                        return False
                elif (used >> pi) & 1:
                    return False
            return True

        def freq_fit(cw, cand, mapping):
            fit = 0.0
            for c, p in zip(cw, cand):
                ci = ord(c) - 65
                if mapping[ci] < 0:
                    observed = math.log((self.counts[ci] + 0.5) / (self.n + 13.0))
                    fit -= abs(observed - ENG_LOG[ord(p) - 97])
            return fit

        def evaluate(mapping):
            assigned = sum(1 for x in mapping if x >= 0)
            if assigned < 4:
                return
            value = 0.0
            for cw, occ in self.cword_counts.items():
                ok = True
                out = []
                for c in cw:
                    p = mapping[ord(c) - 65]
                    if p < 0:
                        ok = False
                        break
                    out.append(chr(97 + p))
                if not ok:
                    continue
                w = "".join(out)
                l = len(w)
                if w in self.common:
                    value += occ * (12.0 + 2.0 * l)
                elif w in self.words:
                    value += occ * (3.0 + l)
                else:
                    value -= occ * 0.35 * l
            value += 0.05 * assigned
            states.append((value, tuple(mapping)))
            states.sort(key=lambda x: x[0], reverse=True)
            del states[8:]

        def dfs(mapping, used, remaining, depth):
            nodes[0] += 1
            if nodes[0] > node_limit or time.monotonic() >= phase_deadline:
                evaluate(mapping)
                return
            if depth >= 3 and (nodes[0] % 9 == 0 or depth >= 7):
                evaluate(mapping)
            viable_map = {}
            zeros = []
            for idx in remaining:
                cw, cands, _ = infos[idx]
                viable = [cand for cand in cands if compatible(cw, cand, mapping, used)]
                if viable:
                    viable_map[idx] = viable
                else:
                    zeros.append(idx)
            positive = [i for i in remaining if i in viable_map]
            if not positive or depth >= 9:
                evaluate(mapping)
                return
            chosen = min(positive, key=lambda i: (len(viable_map[i]), -len(infos[i][0])))
            viable = viable_map[chosen]
            if len(viable) > 180 and depth > 1:
                evaluate(mapping)
                return
            cw = infos[chosen][0]

            def cand_order(cand):
                rank = self.common.get(cand)
                if rank is not None:
                    return (0, rank)
                return (1, -freq_fit(cw, cand, mapping))

            viable.sort(key=cand_order)
            new_remaining = tuple(i for i in remaining if i != chosen and i not in zeros)
            limit = 24 if len(viable) <= 48 else 14
            for cand in viable[:limit]:
                nm = mapping.copy()
                nu = used
                good = True
                for c, p in zip(cw, cand):
                    ci = ord(c) - 65
                    pi = ord(p) - 97
                    if nm[ci] >= 0:
                        if nm[ci] != pi:
                            good = False
                            break
                    else:
                        if (nu >> pi) & 1:
                            good = False
                            break
                        nm[ci] = pi
                        nu |= 1 << pi
                if good:
                    dfs(nm, nu, new_remaining, depth + 1)
                if nodes[0] > node_limit or time.monotonic() >= phase_deadline:
                    return
            if depth >= 1 and len(cw) >= 4 and len(viable) > 1:
                dfs(mapping, used, new_remaining, depth + 1)

        dfs([-1] * 26, 0, tuple(range(len(infos))), 0)
        seeds = []
        seen = set()
        for _, mapping in states:
            if mapping in seen:
                continue
            seen.add(mapping)
            seeds.append(self.frequency_key(mapping))
        return seeds

    def word_descent(self, key, max_sweeps=12):
        self.engine.set_key(key)
        wb = self.word_bonus(self.engine.key)
        active = self.engine.active
        for _ in range(max_sweeps):
            if time.monotonic() >= self.search_deadline:
                break
            best = 1e-7
            pair = None
            best_wb = wb
            for ii in range(len(active) - 1):
                a = active[ii]
                for b in active[ii + 1:]:
                    dq = self.engine.swap_delta(a, b)
                    self.engine.key[a], self.engine.key[b] = self.engine.key[b], self.engine.key[a]
                    nb = self.word_bonus(self.engine.key)
                    self.engine.key[a], self.engine.key[b] = self.engine.key[b], self.engine.key[a]
                    d = dq + nb - wb
                    if d > best:
                        best = d
                        pair = (a, b)
                        best_wb = nb
                if time.monotonic() >= self.search_deadline:
                    break
            if pair is None:
                break
            dq = self.engine.swap_delta(pair[0], pair[1])
            self.engine.apply_swap(pair[0], pair[1], dq)
            wb = best_wb
        return self.engine.key.copy(), self.engine.current_score

    def early_key(self, key, qscore):
        if self.mode == "SPACED":
            known, common = self.spaced_metrics(key)
            qavg = qscore / max(1, self.n)
            if known == self.n or (known / self.n >= 0.93 and common / self.n >= 0.18 and qavg > -10.8):
                return key.copy()
            return None
        if len(self.candidates) < 2:
            return None
        ks = "".join(chr(97 + p) for p in key)
        if ks == self.last_early:
            return None
        self.last_early = ks
        _, cov, ccov, nw = self.segmentation(key)
        qavg = qscore / max(1, self.n)
        if (cov / self.n >= 0.965 and ccov / self.n >= 0.28 and
                nw <= self.n / 3.0 and qavg > -10.7):
            return key.copy()
        return None

    def run(self):
        freq = self.frequency_key()
        seeds = []
        if self.mode == "SPACED" and time.monotonic() < self.search_deadline:
            phase = min(self.search_deadline, time.monotonic() + 2.1)
            try:
                seeds.extend(self.csp_seeds(phase))
            except Exception:
                pass
        seeds.append(freq)
        seeds = seeds[:6]
        for si, seed in enumerate(seeds):
            if time.monotonic() >= self.search_deadline:
                break
            self.engine.set_key(seed)
            q = self.engine.steepest()
            key = self.engine.key.copy()
            self.consider(key, q)
            if self.mode == "SPACED":
                key2, q2 = self.word_descent(key)
                self.consider(key2, q2)
                early = self.early_key(key2, q2)
                if early is not None:
                    return early
            else:
                early = self.early_key(key, q)
                if early is not None:
                    return early

        restart = 0
        while time.monotonic() < self.search_deadline and restart < 1000:
            restart += 1
            if self.best_key is not None and restart % 5 != 0:
                key = self.best_key.copy()
                swaps = 2 + (restart % 7)
                for _ in range(swaps):
                    a = self.active[self.rng.randrange(len(self.active))]
                    b = self.active[self.rng.randrange(len(self.active))]
                    if a != b:
                        key[a], key[b] = key[b], key[a]
            elif restart % 5 == 1:
                key = self.frequency_key(jitter=True)
            else:
                key = list(range(26))
                self.rng.shuffle(key)
            self.engine.set_key(key)
            if restart % 4 == 0:
                self.engine.anneal(550)
            q = self.engine.steepest()
            key = self.engine.key.copy()
            self.consider(key, q)
            if self.mode == "SPACED":
                if restart % 2 == 0 or q >= self.best_q - 0.2 * self.n:
                    key2, q2 = self.word_descent(key, 9)
                    self.consider(key2, q2)
                    early = self.early_key(key2, q2)
                    if early is not None:
                        return early
            else:
                early = self.early_key(key, q)
                if early is not None:
                    return early

        if not self.candidates:
            return freq
        items = []
        for ks, (_, key) in self.candidates.items():
            items.append((self.engine.full_q(key), ks, key))
        items.sort(key=lambda x: x[0], reverse=True)
        if self.mode == "SPACED":
            best_value = -1e100
            best_key = items[0][2]
            for q, _, key in items[:24]:
                value = q + self.word_bonus(key)
                if value > best_value:
                    best_value = value
                    best_key = key
            return best_key.copy()
        best_value = -1e100
        best_key = items[0][2]
        for q, _, key in items[:12]:
            if time.monotonic() >= self.deadline - 0.08:
                break
            seg, _, _, _ = self.segmentation(key)
            value = q + seg
            if value > best_value:
                best_value = value
                best_key = key
        return best_key.copy()


def fallback_key(cipher):
    counts = Counter(cipher.replace(" ", ""))
    active = sorted(counts, key=lambda c: (-counts[c], c))
    key = ["?"] * 26
    used = set()
    for c, p in zip(active, ENG_ORDER):
        key[ord(c) - 65] = p
        used.add(p)
    rest = iter([c for c in ENG_ORDER if c not in used])
    for i in range(26):
        if key[i] == "?":
            key[i] = next(rest)
    return "".join(key)


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 1
    sock = socket.create_connection(("localhost", 7474))
    sock.sendall(name.encode("ascii") + b"\n")
    reader = sock.makefile("rb")
    box = []

    def prepare():
        try:
            r = Resource()
            box.append(r)
            r.load()
        except Exception:
            pass

    threading.Thread(target=prepare, daemon=True).start()
    try:
        while True:
            raw = reader.readline()
            if not raw:
                break
            line = raw.decode("ascii", "replace")
            if line.endswith("\n"):
                line = line[:-1]
            if line == "TOURNAMENT_END":
                break
            if not line.startswith("ROUND "):
                continue
            started = time.monotonic()
            parts = line.split()
            round_num = int(parts[1])
            mode = parts[2]
            cipher = None
            while cipher is None:
                raw = reader.readline()
                if not raw:
                    return 0
                line = raw.decode("ascii", "replace")
                if line.endswith("\n"):
                    line = line[:-1]
                if line.startswith("CIPHER "):
                    cipher = line[7:]
                elif line == "TOURNAMENT_END":
                    return 0
            answer = fallback_key(cipher)
            try:
                deadline = started + 13.2
                if not box:
                    time.sleep(0.03)
                if box:
                    resource = box[0]
                    if not resource.ready.is_set():
                        wait = min(3.0, max(0.0, deadline - time.monotonic() - 4.0))
                        resource.ready.wait(wait)
                    solver = Solver(resource, cipher, mode, deadline)
                    key = solver.run()
                    candidate = "".join(chr(97 + p) for p in key)
                    if len(candidate) == 26 and all("a" <= c <= "z" for c in candidate):
                        answer = candidate
            except Exception:
                pass
            msg = "KEY " + str(round_num) + " " + answer + "\n"
            sock.sendall(msg.encode("ascii"))
    finally:
        try:
            reader.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
