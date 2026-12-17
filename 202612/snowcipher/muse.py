# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
import threading
import time
import random
import math
from array import array

CORPUS = """
the history of a town is often written in its streets and buildings as much as in its books. people come and go, trades rise and fall, and each generation leaves marks that the next must read as best it can. a market square that once echoed with horses and carts may later be filled with buses and bicycles, yet the shape of the place still tells an old story. when we walk through such a place with open eyes we learn that change is not a single event but a long conversation between what was built and what is needed now.
science begins with careful looking. a child who watches rain fall on a window and asks why the drops run together is already doing the work of a natural philosopher. the great discoveries have rarely come from a sudden flash alone; they have come from patient notes, repeated trials, honest doubt, and the courage to say that a favourite idea is wrong. the world is under no promise to be simple, but it does reward those who measure well and think clearly about what they have measured.
in the morning the house was quiet except for the sound of water heating on the stove and the soft ticking of the clock in the hall. mary put bread on the table, opened the letters that had come the day before, and read the news from her brother who had gone to sea. he wrote of storms and calm days, of strange ports and kind strangers, of work that was hard but fair, and of his hope to be home before winter. she folded the letter with care and placed it in the drawer where she kept all the things she most valued.
a good story does not need to be strange in order to hold us. it needs people whose wishes and fears we can understand, placed in a world that pushes against them in fair and interesting ways. the hero may seek honour, safety, love, revenge, knowledge, or simply a way home, but the desire must be strong enough to carry action. every scene should turn on a choice, and every choice should cost something, so that by the end the reader feels that the final page could not have been reached by any other road.
the river ran low that summer, and the farmers watched the sky each evening for signs of rain. old thomas said he could smell weather coming over the hills, and though the young men laughed at him in june they were listening by august. when the clouds at last gathered and the first drops struck the dust of the road, the whole village seemed to breathe again. children ran out with bare feet, doors stood open, and the sound of water on roofs was sweeter than music.
learning a language is slow work that rewards daily practice more than bursts of effort. ten minutes each morning with a notebook will do more over a year than a whole weekend of frantic study once a month. new words stick when they are met in sentences that matter to the learner, spoken aloud, written by hand, and used again before they fade. mistakes are not a sign of failure but the very path by which the ear and tongue are trained.
the committee met on tuesday to discuss the state of the roads, the price of coal, and the repairs needed at the school. mr hart argued that the bridge should come first, since the farms beyond the river had no other way to reach the market in wet weather. mrs bell agreed about the bridge but asked whether the well by the church could also be mended before winter. after two hours of talk they voted funds for both, appointed three men to oversee the work, and adjourned for tea in good humour.
travel in the north country requires respect for distance and weather. a road that looks short on the map may climb through passes where snow lies until may and where a clear morning can turn to fog by noon. the wise traveller carries warm clothes, food, water, and a lamp, tells a friend the intended route, and is willing to turn back when the mountain says no. those who come safely home are not always the boldest but often the best prepared.
music has been part of human life for longer than writing. a drum can gather a crowd, a song can carry news, and a tune played at a wedding or a funeral binds memory to feeling in a way that plain speech seldom can. instruments differ from place to place, made from wood, bone, metal, skin, and string, yet everywhere the pattern is the same: people listening together, keeping time together, and finding that they are less alone than they were before the first note sounded.
the workshop smelled of oil, hot iron, and cut timber. benches stood along the walls under windows clouded with years of dust, and every tool had its place marked in chalk by a master who believed that order saved both time and fingers. an apprentice learned first to sweep the floor and watch, then to hold and fetch, and only after months to cut a straight line without spoiling the wood. skill, the old man said, is mostly attention repeated until it looks like talent.
when the train finally came into the station the platform was crowded with soldiers returning home, women carrying baskets, students with books under their arms, and porters shouting for room to move the luggage. anne searched the faces at the windows until she saw her father lean out and wave, thinner than she remembered and smiling in a way that made her eyes fill. the war had taken three years from them, but the sound of his voice calling her name gave some of them back in a single moment.
economics is the study of how people choose when they cannot have everything. a family deciding between coal and shoes, a farmer choosing which field to plant, a council weighing a new road against a new school, all face the same hard shape of the problem. prices carry information, but they do not carry all of it, and a wise policy listens also to custom, fairness, and the needs of those who have no money to make their wishes heard in the market.
the garden in april is a place of promises. seeds that looked like dust in the packet push green points through dark soil, the apple tree covers itself in blossom that a single late frost could ruin, and the gardener moves between hope and worry with a watering can. by june the promises begin to be kept: peas climb their sticks, lettuce stands crisp in rows, and the first roses open where thorns guarded bare stems only weeks before.
a letter from the city told james that the firm would take him on as a clerk if he presented himself on monday with clean references and a decent coat. he read it three times at the kitchen table while his mother pretended not to watch. it was not the future he had dreamed of as a boy, which had involved ships and foreign names, but it was a door, and doors, his father said, are for walking through, not for staring at. he packed his bag that night with more hope than fear.
the old lighthouse keeper kept a log of every ship that passed the point, noting wind, tide, and weather in a hand as steady as the light itself. in forty years he had seen calm seas that glittered like glass and storms that tore roofs from houses on the cliff. he told visitors that the light did not conquer the darkness; it simply gave sailors a fixed point by which to judge where they were, and that, he said, is most of what any of us can do for one another.
reading old newspapers is a humbling exercise. the certainties of one decade become the jokes of the next, while small notices that nobody thought important, a birth, a shop opening, a road repaired, turn out to be the seeds of everything that followed. the historian learns to distrust grand claims and to love small facts patiently gathered, for a town, a family, or a nation is built from ordinary days far more than from famous ones.
the night sky rewards those who leave the lit streets and let their eyes grow used to the dark. first the bright stars appear, then fainter ones in crowds, until the pale band of the milky way crosses overhead like smoke. farmers once read seasons in those patterns, sailors steered by them, and lovers and poets have always found in them a mirror for human longing. the stars do not answer our questions, but they teach us how large the questions are.
cooking a good meal from simple things is a skill worth more than many grand accomplishments. bread, soup, eggs, greens from the garden, a little cheese, and fruit can feed a table of friends if the cook pays attention to salt, heat, and timing. the best meals are rarely the most expensive; they are the ones where nothing is wasted, everything is seasoned with care, and people linger afterwards because the room feels warmer than it did before they sat down.
"""

ETAOIN = "etaoinshrdlcumwfgypbvkjxqz"
STATE = {"dict_set": set(), "dict_words": [], "logp": None, "done": threading.Event()}


def compute_logp(counts):
    total = float(sum(counts))
    if total <= 0:
        return array("f", [-7.0]) * (26 ** 4)
    floor = math.log10(0.01 / total)
    logp = array("f", [floor]) * (26 ** 4)
    lt = math.log10(total)
    for i, c in enumerate(counts):
        if c:
            logp[i] = math.log10(c) - lt
    return logp


def corpus_counts():
    counts = [0] * (26 ** 4)
    data = CORPUS.lower().encode("ascii", "ignore")
    code = 0
    run = 0
    for b in data:
        if 97 <= b <= 122:
            code = (code * 26 + (b - 97)) % 456976
            run += 1
            if run >= 4:
                counts[code] += 1
        else:
            run = 0
            code = 0
    return counts


def precompute():
    try:
        paths = ["dictionary.txt"]
        try:
            alt = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt")
            if alt not in paths:
                paths.append(alt)
        except Exception:
            pass
        words = []
        for p in paths:
            try:
                with open(p, "rb") as f:
                    words = f.read().split()
                if words:
                    break
            except Exception:
                continue
        if words:
            STATE["dict_words"] = words
            STATE["dict_set"] = set(words)
    except Exception:
        pass
    try:
        counts = corpus_counts()
        STATE["logp"] = compute_logp(counts)
        words = STATE.get("dict_words") or []
        if words:
            for w in words:
                if len(w) < 4:
                    continue
                code = 0
                run = 0
                for b in w:
                    if 97 <= b <= 122:
                        code = (code * 26 + (b - 97)) % 456976
                        run += 1
                        if run >= 4:
                            counts[code] += 1
                    else:
                        run = 0
                        code = 0
            STATE["logp"] = compute_logp(counts)
    except Exception:
        pass
    finally:
        STATE["done"].set()


class Solver:
    def __init__(self, ciphertext, mode, logp, dict_set):
        self.mode = mode
        self.logp = logp
        self.dict_set = dict_set
        seq = []
        for ch in ciphertext:
            o = ord(ch)
            if 65 <= o <= 90:
                seq.append(o - 65)
        self.seq = seq
        self.n = len(seq)
        freq = [0] * 26
        for c in seq:
            freq[c] += 1
        self.freq = freq
        self.present = [c for c in range(26) if freq[c] > 0]
        # distinct quadgrams
        qmap = {}
        qa = []
        qb = []
        qc = []
        qd = []
        qcnt = []
        for i in range(len(seq) - 3):
            a = seq[i]; b = seq[i + 1]; c = seq[i + 2]; d = seq[i + 3]
            code = ((a * 26 + b) * 26 + c) * 26 + d
            idx = qmap.get(code)
            if idx is None:
                qmap[code] = len(qa)
                qa.append(a); qb.append(b); qc.append(c); qd.append(d); qcnt.append(1)
            else:
                qcnt[idx] += 1
        self.qa = qa; self.qb = qb; self.qc = qc; self.qd = qd; self.qcnt = qcnt
        self.nq = len(qa)
        q_aff = [[] for _ in range(26)]
        for idx in range(self.nq):
            for letter in {qa[idx], qb[idx], qc[idx], qd[idx]}:
                q_aff[letter].append(idx)
        self.q_aff = q_aff
        # words for SPACED
        self.words = []
        self.wcnt = []
        self.w_aff = [[] for _ in range(26)]
        self.total_word_tokens = 0
        if mode == "SPACED":
            wmap = {}
            for raw in ciphertext.split(" "):
                if not raw:
                    continue
                wt = tuple(ord(ch) - 65 for ch in raw if "A" <= ch <= "Z")
                if not wt:
                    continue
                self.total_word_tokens += 1
                idx = wmap.get(wt)
                if idx is None:
                    wmap[wt] = len(self.words)
                    self.words.append(wt)
                    self.wcnt.append(1)
                else:
                    self.wcnt[idx] += 1
            for idx, wt in enumerate(self.words):
                for letter in set(wt):
                    self.w_aff[letter].append(idx)

    def freq_dec(self):
        order = sorted(self.present, key=lambda c: -self.freq[c])
        dec = [-1] * 26
        plains = [ord(ch) - 97 for ch in ETAOIN]
        for i, c in enumerate(order):
            if i < len(plains):
                dec[c] = plains[i]
        used = set(x for x in dec if x >= 0)
        rest = [p for p in plains if p not in used]
        ri = 0
        for c in range(26):
            if dec[c] < 0:
                dec[c] = rest[ri]; ri += 1
        return dec

    def full_quad(self, dec):
        logp = self.logp
        s = 0.0
        qa = self.qa; qb = self.qb; qc = self.qc; qd = self.qd; qcnt = self.qcnt
        for i in range(self.nq):
            p = ((dec[qa[i]] * 26 + dec[qb[i]]) * 26 + dec[qc[i]]) * 26 + dec[qd[i]]
            s += qcnt[i] * logp[p]
        return s

    def word_plain_bytes(self, dec, wi):
        return bytes([dec[c] + 97 for c in self.words[wi]])

    def word_score_one(self, dec, wi):
        w = self.words[wi]
        pb = bytes([dec[c] + 97 for c in w])
        if len(w) == 1:
            return 30.0 if pb == b"a" or pb == b"i" else -30.0
        if pb in self.dict_set:
            return 12.0 + 4.0 * len(w)
        return -6.0 - 2.0 * len(w)

    def full_word(self, dec):
        if not self.words or not self.dict_set:
            return 0.0
        s = 0.0
        for wi in range(len(self.words)):
            s += self.wcnt[wi] * self.word_score_one(dec, wi)
        return s

    def coverage(self, dec):
        if not self.words or not self.dict_set or self.total_word_tokens == 0:
            return 0.0
        good = 0
        for wi, w in enumerate(self.words):
            pb = bytes([dec[c] + 97 for c in w])
            if len(w) == 1:
                ok = pb == b"a" or pb == b"i"
            else:
                ok = pb in self.dict_set
            if ok:
                good += self.wcnt[wi]
        return good / float(self.total_word_tokens)

    def hill_climb(self, start_dec, deadline, use_words, steps, t0, t1, rng):
        dec = start_dec[:]
        cur_q = self.full_quad(dec)
        cur_w = self.full_word(dec) if use_words else 0.0
        best_dec = dec[:]
        best_score = cur_q + cur_w
        if len(self.present) < 2:
            return best_dec, best_score
        logp = self.logp
        qa = self.qa; qb = self.qb; qc = self.qc; qd = self.qd; qcnt = self.qcnt
        q_aff = self.q_aff
        q_seen = [0] * max(1, self.nq)
        w_seen = [0] * max(1, len(self.words))
        stamp = 1
        present = self.present
        np_ = len(present)
        ratio = (t1 / t0) if t0 > 0 else 1.0
        for step in range(steps):
            if (step & 255) == 0 and time.time() >= deadline:
                break
            x = present[rng.randrange(np_)]
            y = present[rng.randrange(np_)]
            if x == y:
                continue
            stamp += 1
            if stamp > 1000000000:
                q_seen = [0] * max(1, self.nq)
                w_seen = [0] * max(1, len(self.words))
                stamp = 1
            affected = []
            for letter in (x, y):
                for qi in q_aff[letter]:
                    if q_seen[qi] != stamp:
                        q_seen[qi] = stamp
                        affected.append(qi)
            old_q = 0.0
            for qi in affected:
                p = ((dec[qa[qi]] * 26 + dec[qb[qi]]) * 26 + dec[qc[qi]]) * 26 + dec[qd[qi]]
                old_q += qcnt[qi] * logp[p]
            waffected = []
            old_w = 0.0
            if use_words:
                for letter in (x, y):
                    for wi in self.w_aff[letter]:
                        if w_seen[wi] != stamp:
                            w_seen[wi] = stamp
                            waffected.append(wi)
                for wi in waffected:
                    old_w += self.wcnt[wi] * self.word_score_one(dec, wi)
            dec[x], dec[y] = dec[y], dec[x]
            new_q = 0.0
            for qi in affected:
                p = ((dec[qa[qi]] * 26 + dec[qb[qi]]) * 26 + dec[qc[qi]]) * 26 + dec[qd[qi]]
                new_q += qcnt[qi] * logp[p]
            new_w = 0.0
            if use_words:
                for wi in waffected:
                    new_w += self.wcnt[wi] * self.word_score_one(dec, wi)
            dq = new_q - old_q
            dw = new_w - old_w
            delta = dq + dw
            accept = False
            if delta >= 0:
                accept = True
            else:
                temp = t0 * (ratio ** (step / float(steps))) if steps else t1
                if temp > 1e-9:
                    v = delta / temp
                    if v > -700 and rng.random() < math.exp(v):
                        accept = True
            if accept:
                cur_q += dq
                cur_w += dw
                tot = cur_q + cur_w
                if tot > best_score:
                    best_score = tot
                    best_dec = dec[:]
            else:
                dec[x], dec[y] = dec[y], dec[x]
        return best_dec, best_score

    def solve(self, deadline, rng):
        start = time.time()
        best_dec = self.freq_dec()
        best_score = self.full_quad(best_dec)
        if self.n < 4 or len(self.present) < 2:
            return best_dec
        spaced = self.mode == "SPACED" and bool(self.dict_set) and bool(self.words)
        total_budget = max(0.5, deadline - start)
        phase1_deadline = start + total_budget * 0.55 if spaced else deadline
        if self.n <= 250:
            steps = 20000
        elif self.n <= 600:
            steps = 12000
        else:
            steps = 7000
        restart = 0
        stagnation = 0
        while time.time() < phase1_deadline:
            if restart == 0:
                init = self.freq_dec()
            elif restart % 3 == 2:
                plains = list(range(26))
                rng.shuffle(plains)
                init = plains[:]
            else:
                init = best_dec[:]
                for _ in range(rng.randrange(3, 9)):
                    x = rng.choice(self.present); y = rng.choice(self.present)
                    init[x], init[y] = init[y], init[x]
            cand, cand_score = self.hill_climb(init, phase1_deadline, False, steps, 9.0, 0.4, rng)
            if cand_score > best_score + 1e-9:
                best_score = cand_score
                best_dec = cand
                stagnation = 0
            else:
                stagnation += 1
            restart += 1
            if spaced and self.coverage(best_dec) >= 0.999:
                return best_dec
            if not spaced and restart >= 6 and stagnation >= 4:
                break
            if restart >= 40:
                break
        if not spaced:
            return best_dec
        # word-aware refinement
        best2 = best_dec
        best_total = best_score + self.full_word(best_dec)
        first = True
        it = 0
        while time.time() < deadline:
            if first:
                init = best2[:]
                first = False
            else:
                init = best2[:]
                for _ in range(rng.randrange(2, 8)):
                    x = rng.choice(self.present); y = rng.choice(self.present)
                    init[x], init[y] = init[y], init[x]
            cand, cand_total = self.hill_climb(init, deadline, True, steps, 4.0, 0.15, rng)
            if cand_total > best_total + 1e-9:
                best_total = cand_total
                best2 = cand
            it += 1
            if self.coverage(best2) >= 0.999:
                break
            if it >= 30:
                break
        return best2


def fallback_key(ciphertext):
    freq = [0] * 26
    seq = []
    for ch in ciphertext:
        if "A" <= ch <= "Z":
            c = ord(ch) - 65
            seq.append(c)
            freq[c] += 1
    order = sorted(range(26), key=lambda c: -freq[c])
    dec = ["a"] * 26
    for i, c in enumerate(order):
        dec[c] = ETAOIN[i]
    return "".join(dec)


def solve_round(ciphertext, mode, round_num):
    start = time.time()
    try:
        if STATE["logp"] is None:
            STATE["done"].wait(timeout=2.0)
        logp = STATE["logp"]
        if logp is None:
            logp = compute_logp(corpus_counts())
            STATE["logp"] = logp
        n = sum(1 for ch in ciphertext if "A" <= ch <= "Z")
        if n > 500:
            budget = 11.5
        elif n > 200:
            budget = 10.5
        else:
            budget = 9.5
        deadline = start + budget
        rng = random.Random(987654321 + round_num * 100003 + n * 131)
        solver = Solver(ciphertext, mode, logp, STATE.get("dict_set") or set())
        dec = solver.solve(deadline, rng)
        if len(dec) != 26:
            return fallback_key(ciphertext)
        return "".join(chr(dec[i] + 97) for i in range(26))
    except Exception:
        try:
            return fallback_key(ciphertext)
        except Exception:
            return "abcdefghijklmnopqrstuvwxyz"


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    sock = socket.create_connection(("localhost", 7474))
    try:
        sock.sendall((name + "\n").encode("ascii"))
        thread = threading.Thread(target=precompute, daemon=True)
        thread.start()
        rfile = sock.makefile("rb")
        while True:
            line = rfile.readline()
            if not line:
                break
            try:
                text = line.decode("ascii")
            except Exception:
                continue
            if text.endswith("\n"):
                text = text[:-1]
            if text == "TOURNAMENT_END":
                break
            if text.startswith("ROUND "):
                parts = text.split(" ")
                if len(parts) < 4:
                    continue
                try:
                    round_num = int(parts[1])
                except Exception:
                    continue
                mode = parts[2]
                cipher_line = rfile.readline()
                if not cipher_line:
                    break
                try:
                    ctext_line = cipher_line.decode("ascii")
                except Exception:
                    ctext_line = ""
                if ctext_line.endswith("\n"):
                    ctext_line = ctext_line[:-1]
                ciphertext = ""
                if ctext_line.startswith("CIPHER "):
                    ciphertext = ctext_line[7:]
                elif ctext_line == "CIPHER":
                    ciphertext = ""
                key = solve_round(ciphertext, mode, round_num)
                try:
                    sock.sendall(("KEY %d %s\n" % (round_num, key)).encode("ascii"))
                except Exception:
                    break
            else:
                continue
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
