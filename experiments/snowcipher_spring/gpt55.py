# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI ChatGPT
import os
import sys
import socket
import threading
import time
import math
import random
from collections import Counter

HOST = "localhost"
PORT = 7474

ALPHABET = "abcdefghijklmnopqrstuvwxyz"
ETAOIN = "etaoinshrdlcumwfgypbvkjxqz"
PLAIN_ORDER = [ord(c) - 97 for c in ETAOIN]

ENGLISH_FREQ = {
    "a": 8.167, "b": 1.492, "c": 2.782, "d": 4.253, "e": 12.702, "f": 2.228,
    "g": 2.015, "h": 6.094, "i": 6.966, "j": 0.153, "k": 0.772, "l": 4.025,
    "m": 2.406, "n": 6.749, "o": 7.507, "p": 1.929, "q": 0.095, "r": 5.987,
    "s": 6.327, "t": 9.056, "u": 2.758, "v": 0.978, "w": 2.360, "x": 0.150,
    "y": 1.974, "z": 0.074,
}
LETTER_LOG = [math.log(ENGLISH_FREQ[chr(97 + i)] / 100.0) for i in range(26)]

TRI_WEIGHT = 0.34
MONO_WEIGHT = 0.045
WORD_WEIGHT = 1.18

COMMON_WORDS = """
the of and to in a is that for it as was with be by on not he i this are or his from at which but have an they you were her one all we can there has been if more when will would who so no out up said what about into than them some could other time only its my two then do first any like now over such our man me even most made after also did many before must through back years where much your way well down should because each just those people how too little state good very make world still own see men work long get here between both life being under never day same another know while last might us great old year off come since against go came right used take three himself few place during without again around however home small found thought went say part once general high upon school every dont does got united left number course war always away something fact though water less public put think almost hand enough far took head yet government system better set told nothing night end why called didnt eyes find going look asked later knew point next program city business group toward let young face side social given present several order possible rather among often second important form women days children perhaps sense room having case quite looked national early use light family seemed feet best ever country question house yes information large help following control power read problem law big service experience area name others means shall together open week within human local person action result line close done reason whether ago change boy girl mother father friend moment air force education across although remember foot top car morning body door health study real process nature whole already voice office data paper special plan value mind book history party land table purpose role sort field rest rate care cause age words effect idea community company evidence difference development quality level
able above according account act actually add administration admit adult affect after again age agency agent agree agreement ahead air all allow almost alone along already also although always american among amount analysis animal answer anyone anything appear apply approach area argue arm around arrive art article artist ask assume attack attention attorney audience author authority available avoid away baby back bad bag ball bank bar base beat beautiful because become bed before begin behavior behind believe benefit best better beyond big bill billion bit black blood blue board body book born both box break bring brother budget build building business call camera campaign can cancer candidate capital car card care career carry case catch cause cell center central century certain certainly chair challenge chance change character charge check child choice choose church citizen city civil claim class clear clearly close coach cold collection college color commercial common compare computer concern condition conference congress consider consumer contain continue control cost could country couple course court cover create crime cultural culture cup current customer dark daughter day dead deal death debate decade decide decision deep defense degree democrat democratic describe design despite detail determine develop development die difference different difficult dinner direction director discover discuss discussion disease doctor dog door down draw dream drive drop drug during each early east easy eat economic economy edge education effect effort eight either election else employee end energy enjoy enough enter entire environment environmental especially establish even evening event ever every everybody everyone everything evidence exactly example executive exist expect experience expert explain eye face fact factor fail fall family far fast father fear federal feel feeling field fight figure fill film final finally financial find fine finger finish fire firm first fish five floor fly focus follow food foot force foreign forget form former forward four free friend front full fund future game garden gas general generation get girl give glass go goal good government great green ground group grow growth guess gun guy hair half hand hang happen happy hard have head health hear heart heat heavy help her here herself high him himself history hit hold home hope hospital hot hotel hour house however huge human hundred husband i idea identify if image imagine impact important improve in include including increase indeed indicate individual industry information inside instead institution interest interesting international interview into investment involve issue it item its itself job join just keep key kid kill kind kitchen know knowledge land language large last late later laugh law lawyer lay lead leader learn least leave left legal less let letter level lie life light like likely line list listen little live local long look lose loss lot love low machine magazine main maintain major majority make man manage management manager many market marriage material matter may maybe me mean measure media medical meet meeting member memory mention message method middle might military million mind minute miss mission model modern moment money month more morning most mother mouth move movement movie mr mrs much music must my myself name nation national natural nature near nearly necessary need network never new news newspaper next nice night no none nor north not note nothing notice now number occur of off offer office officer official often oil old on once one only onto open operation opportunity option or order organization other others our out outside over own owner page pain painting paper parent part participant particular particularly partner party pass past patient pattern pay peace people per perform performance perhaps period person personal phone physical pick picture piece place plan plant play player pm point police policy political politics poor popular population position positive possible power practice prepare present president pressure pretty prevent price private probably problem process produce product production professional professor program project property protect prove provide public pull purpose push put quality question quickly quite race radio raise range rate rather reach read ready real reality realize really reason receive recent recently recognize record red reduce reflect region relate relationship religious remain remember remove report represent republican require research resource respond response responsibility rest result return reveal rich right rise risk road rock role room rule run safe same save say scene school science scientist score sea season seat second section security see seek seem sell send senior sense series serious serve service set seven several sex sexual shake share she shoot short shot should shoulder show side sign significant similar simple simply since sing single sister sit site situation six size skill skin small smile so social society soldier some somebody someone something sometimes son song soon sort sound source south southern space speak special specific speech spend sport spring staff stage stand standard star start state statement station stay step still stock stop store story strategy street strong structure student study stuff style subject success successful such suddenly suffer suggest summer support sure surface system table take talk task tax teach teacher team technology television tell ten tend term test than thank that the their them themselves then theory there these they thing think third this those though thought thousand threat three through throughout throw thus time to today together tonight too top total tough toward town trade traditional training travel treat treatment tree trial trip trouble true truth try turn tv two type under understand unit until up upon us use usually value various very victim view violence visit voice vote wait walk wall want war watch water way we weapon wear week weight well west western what whatever when where whether which while white who whole whom whose why wide wife will win wind window wish with within without woman wonder word work worker world worry would write writer wrong yard yeah year yes yet you young your yourself
im ive id ill youre youve youll youd hes shes its thats theres theyre were wasnt werent isnt arent havent hasnt hadnt dont doesnt didnt cant couldnt shouldnt wouldnt wont wasnt couldnt wouldnt youre wouldnt
"""

TRAINING_TEXT = """
the people of the town had been waiting in the street while the light of the morning came over the houses and the fields. the old man said that there was no reason to fear the change, for every season brought its own labor and its own reward. in the course of the day the children went to school, the women opened the doors of the market, and the men talked quietly about the work that must be done before night.
it was a matter of common knowledge that the best plan was often the simplest one. when a question arose, the first duty of a reasonable person was to look at the facts, compare the evidence, and consider the effect upon the whole community. this was not always easy, because every family had its private hopes and every friend had a different memory of what had happened before.
in another place and at another time a young woman stood by the window and read a letter from her brother. she thought of the road across the country, of the river under the bridge, and of the small room in which they had lived when they were children. nothing in the letter was very important, yet each word seemed to carry the sound of his voice and the feeling of home.
the government of a free country depends upon the judgment of ordinary people. they choose leaders, question authority, and demand that public power be used with care. no system is perfect, and no law can answer every problem, but a nation grows stronger when its citizens are willing to speak honestly and listen patiently to one another.
after the meeting the professor returned to his office and wrote several pages about history, language, and the nature of human choice. he believed that ideas were living things. they passed from mind to mind, changed by experience, tested by difficulty, and made useful by action. the value of an idea was not found in words alone but in the service it gave to life.
the house was quiet in the evening. a fire burned low, rain moved against the glass, and someone in the next room turned the pages of a book. she had expected to feel lonely, but instead she felt the deep peace that comes when the day has been completed and the future can wait until morning. for a long time she watched the shadows and remembered the faces of her friends.
there are moments in every life when the whole world seems to stand still. a decision must be made, a journey must begin, or a truth must finally be spoken. at such times courage is not the absence of fear but the power to act in spite of it. the smallest step may become the beginning of a greater road.
science asks that every claim be tested, every result be measured, and every theory be open to correction. business asks for judgment, patience, and trust. art asks for imagination. family asks for loyalty and forgiveness. in all these things the same rule returns: careful attention to the real conditions of life is better than pride, anger, or empty opinion.
"""

COMMON_PHRASES = """
of the in the to the and the for the on the with the from the by the at the into the about the over the after the before the under the between the through the against the
it was that the he was she was there was there were they were we were you were i was it is this is that is there is who was what was when the where the
as a with a in a to a for a of a on a by a from a not a such a into a
and he and she and they and it and we and i but the because the while the when the if the
to be will be would be could be should be has been had been have been was not were not did not do not does not can not
one of some of many of most of all of part of kind of sort of out of up to
the people the time the first the last the other the same the world the state the government the country the house the day the night the way the man the woman the child the family the work the school the city the water the room the hand the eye the head the life the year
"""

TOP_TRIGRAMS = """
the and ing ion tio ent ati for her ter hat tha ere ate his con res ver all ons nce men ith ted ers pro thi wit are ess not ive was ect rea com eve per int est sta cti ica ist ear ain one our iti rat
"""
TOP_QUADS = """
tion ther that ofth fthe with inth nthe here ould ight have hich whic this thin they atio ever from ough were hing ment ions andt ndth dthe thep thes thee ther tthe cons ting ents ance ount ence tive ater ason
"""


def pattern_of_word(w):
    mp = {}
    nxt = 0
    out = []
    for ch in w:
        v = mp.get(ch)
        if v is None:
            v = chr(97 + nxt)
            mp[ch] = v
            nxt += 1
        out.append(v)
    return "".join(out)


class Resources:
    def __init__(self):
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.pause = threading.Event()
        self.quad_log = None
        self.tri_log = None
        self.letter_log = LETTER_LOG[:]
        self.word_set = set()
        self.pattern_index = {}
        self.common_words = []
        self.common_rank = {}
        self.common_patterns = {}
        seen = set()
        for raw in COMMON_WORDS.split():
            w = raw.strip().lower()
            if w and w.isalpha() and w not in seen:
                seen.add(w)
                self.common_rank[w] = len(self.common_words) + 1
                self.common_words.append(w)
        for w in self.common_words:
            pat = pattern_of_word(w)
            self.common_patterns.setdefault(pat, []).append((w, self.common_rank[w]))

    def start(self):
        t = threading.Thread(target=self._precompute, daemon=True)
        t.start()

    def snapshot(self):
        if not self.ready.is_set():
            self.ready.wait(1.0)
        with self.lock:
            return {
                "quad": self.quad_log,
                "tri": self.tri_log,
                "letter": self.letter_log,
                "word_set": self.word_set,
                "pattern_index": self.pattern_index,
                "common_rank": self.common_rank,
                "common_patterns": self.common_patterns,
            }

    def _add_sequence(self, seq, weight, qcounts, tcounts, lcounts):
        n = len(seq)
        if n <= 0:
            return
        for x in seq:
            lcounts[x] += weight
        for i in range(n - 2):
            idx = (seq[i] * 26 + seq[i + 1]) * 26 + seq[i + 2]
            tcounts[idx] += weight
        for i in range(n - 3):
            idx = ((seq[i] * 26 + seq[i + 1]) * 26 + seq[i + 2]) * 26 + seq[i + 3]
            qcounts[idx] += weight

    def _letters(self, text):
        res = []
        for ch in text.lower():
            o = ord(ch)
            if 97 <= o <= 122:
                res.append(o - 97)
        return res

    def _finalize(self, qcounts, tcounts, lcounts):
        tq = sum(qcounts)
        tt = sum(tcounts)
        tl = sum(lcounts)
        lq = math.log(tq)
        lt = math.log(tt)
        ll = math.log(tl)
        for i, v in enumerate(qcounts):
            qcounts[i] = math.log(v) - lq
        for i, v in enumerate(tcounts):
            tcounts[i] = math.log(v) - lt
        letter = [math.log(v) - ll for v in lcounts]
        return qcounts, tcounts, letter

    def _set_model(self, q, t, l, word_set=None, pattern_index=None):
        with self.lock:
            self.quad_log = q
            self.tri_log = t
            self.letter_log = l
            if word_set is not None:
                self.word_set = word_set
            if pattern_index is not None:
                self.pattern_index = pattern_index
            self.ready.set()

    def _dictionary_paths(self):
        paths = []
        try:
            paths.append(os.path.join(os.getcwd(), "dictionary.txt"))
        except Exception:
            pass
        try:
            paths.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt"))
        except Exception:
            pass
        out = []
        for p in paths:
            if p not in out:
                out.append(p)
        return out

    def _precompute(self):
        try:
            qcounts = [0.035] * (26 ** 4)
            tcounts = [0.08] * (26 ** 3)
            lcounts = [1.0] * 26

            self._add_sequence(self._letters(TRAINING_TEXT), 9.0, qcounts, tcounts, lcounts)
            self._add_sequence(self._letters(COMMON_PHRASES), 32.0, qcounts, tcounts, lcounts)

            for rank, w in enumerate(self.common_words, 1):
                weight = max(0.8, 34.0 / (rank ** 0.48))
                self._add_sequence([ord(c) - 97 for c in w], weight, qcounts, tcounts, lcounts)

            for g in TOP_TRIGRAMS.split():
                if len(g) == 3 and g.isalpha():
                    a, b, c = (ord(x) - 97 for x in g)
                    tcounts[(a * 26 + b) * 26 + c] += 1400.0
            for g in TOP_QUADS.split():
                if len(g) == 4 and g.isalpha():
                    a, b, c, d = (ord(x) - 97 for x in g)
                    qcounts[((a * 26 + b) * 26 + c) * 26 + d] += 1200.0

            bq, bt, bl = self._finalize(qcounts[:], tcounts[:], lcounts[:])
            self._set_model(bq, bt, bl)

            path = None
            for p in self._dictionary_paths():
                if os.path.exists(p):
                    path = p
                    break
            if not path:
                return

            word_set = set()
            pattern_index = {}
            processed = 0
            with open(path, "r", encoding="ascii", errors="ignore") as f:
                for line in f:
                    while self.pause.is_set():
                        time.sleep(0.02)
                    w = line.strip()
                    if not w or not w.isalpha():
                        continue
                    lw = len(w)
                    if lw <= 24:
                        word_set.add(w)
                    if 2 <= lw <= 14:
                        pat = pattern_of_word(w)
                        lst = pattern_index.get(pat)
                        if lst is None:
                            pattern_index[pat] = [w]
                        elif len(lst) < 900:
                            lst.append(w)
                    if 3 <= lw <= 18:
                        arr = [ord(c) - 97 for c in w]
                        self._add_sequence(arr, 0.075, qcounts, tcounts, lcounts)
                    processed += 1
                    if processed % 4000 == 0:
                        pass

            fq, ft, fl = self._finalize(qcounts, tcounts, lcounts)
            self._set_model(fq, ft, fl, word_set, pattern_index)
        except Exception:
            self.ready.set()


class RoundSolver:
    def __init__(self, mode, ciphertext, resources):
        self.mode = mode
        self.ciphertext = ciphertext
        snap = resources.snapshot()
        self.qlog = snap["quad"]
        self.tlog = snap["tri"]
        self.llog = snap["letter"] or LETTER_LOG
        self.word_set = snap["word_set"] or set()
        self.pattern_index = snap["pattern_index"] or {}
        self.common_rank = snap["common_rank"]
        self.common_patterns = snap["common_patterns"]
        self.word_score_cache = {}

        self.words = []
        self.word_arrays = []
        self.ci = []
        self.word_offsets = []
        if mode == "SPACED":
            raw_words = ciphertext.split(" ")
            pos = 0
            for w in raw_words:
                if not w:
                    continue
                arr = [ord(ch) - 65 for ch in w]
                self.words.append(w)
                self.word_arrays.append(arr)
                self.word_offsets.append(pos)
                self.ci.extend(arr)
                pos += len(arr)
        else:
            arr = [ord(ch) - 65 for ch in ciphertext if "A" <= ch <= "Z"]
            self.ci = arr

        self.n = len(self.ci)
        self.counts = [0] * 26
        self.positions = [[] for _ in range(26)]
        for i, c in enumerate(self.ci):
            self.counts[c] += 1
            self.positions[c].append(i)

        self.quad_starts = []
        self.tri_starts = []
        if self.mode == "SPACED":
            for off, arr in zip(self.word_offsets, self.word_arrays):
                ln = len(arr)
                for k in range(ln - 3):
                    self.quad_starts.append(off + k)
                for k in range(ln - 2):
                    self.tri_starts.append(off + k)
        else:
            self.quad_starts = list(range(max(0, self.n - 3)))
            self.tri_starts = list(range(max(0, self.n - 2)))

        self.pairs = [(a, b) for a in range(26) for b in range(a + 1, 26) if self.counts[a] or self.counts[b]]
        self.pair_q = self._make_pair_ngram_table(self.quad_starts, 4)
        self.pair_t = self._make_pair_ngram_table(self.tri_starts, 3)
        self.pair_w = self._make_pair_word_table() if self.mode == "SPACED" else None

    def _make_pair_ngram_table(self, starts, width):
        by = [[] for _ in range(26)]
        for s in starts:
            seen = set()
            for p in range(s, s + width):
                if 0 <= p < self.n:
                    c = self.ci[p]
                    if c not in seen:
                        by[c].append(s)
                        seen.add(c)
        return self._make_pair_table(by, max(1, len(starts) + 1))

    def _make_pair_word_table(self):
        by = [[] for _ in range(26)]
        for wi, arr in enumerate(self.word_arrays):
            for c in set(arr):
                by[c].append(wi)
        return self._make_pair_table(by, max(1, len(self.word_arrays) + 1))

    def _make_pair_table(self, by, universe):
        table = [[[] for _ in range(26)] for __ in range(26)]
        mark = [0] * universe
        stamp = 1
        for a in range(26):
            for b in range(a + 1, 26):
                stamp += 1
                res = []
                for x in by[a]:
                    if x < universe and mark[x] != stamp:
                        mark[x] = stamp
                        res.append(x)
                for x in by[b]:
                    if x < universe and mark[x] != stamp:
                        mark[x] = stamp
                        res.append(x)
                table[a][b] = res
                table[b][a] = res
        return table

    def fallback_key(self):
        cipher_order = sorted(range(26), key=lambda c: (-self.counts[c], c))
        key = [0] * 26
        used = [False] * 26
        for c, p in zip(cipher_order, PLAIN_ORDER):
            key[c] = p
            used[p] = True
        rest = [p for p in range(26) if not used[p]]
        idx = 0
        for c in range(26):
            if self.counts[c] == 0:
                key[c] = rest[idx]
                idx += 1
        return key

    def initial_keys(self):
        freq_key = self.fallback_key()
        matrix = [[0.0] * 26 for _ in range(26)]
        for c in range(26):
            cnt = self.counts[c]
            if cnt:
                for p in range(26):
                    matrix[c][p] += cnt * 2.15 * LETTER_LOG[p]

        if self.mode == "SPACED":
            wc = Counter(self.words)
            for cw, cnt in wc.items():
                arr = [ord(ch) - 65 for ch in cw]
                lw = len(arr)
                if lw == 1:
                    matrix[arr[0]][0] += 120.0 * cnt
                    matrix[arr[0]][8] += 95.0 * cnt
                    continue
                if lw > 14:
                    continue
                pat = pattern_of_word(cw)
                common = self.common_patterns.get(pat, ())
                for cand, rank in common:
                    if len(cand) != lw:
                        continue
                    wt = cnt * (48.0 / (rank ** 0.42) + (18.0 if rank <= 40 else 0.0)) * (1.0 + min(lw, 8) / 7.0)
                    for cc, pcch in zip(arr, cand):
                        matrix[cc][ord(pcch) - 97] += wt
                candlist = self.pattern_index.get(pat)
                if candlist and 4 <= lw <= 14 and len(candlist) <= 260:
                    wt = cnt * (13.0 + min(lw, 9)) / math.sqrt(len(candlist))
                    for cand in candlist:
                        if len(cand) != lw:
                            continue
                        for cc, pcch in zip(arr, cand):
                            matrix[cc][ord(pcch) - 97] += wt

        vote_key = freq_key[:]
        for _ in range(18):
            improved = False
            for a in range(26):
                for b in range(a + 1, 26):
                    pa = vote_key[a]
                    pb = vote_key[b]
                    d = matrix[a][pb] + matrix[b][pa] - matrix[a][pa] - matrix[b][pb]
                    if d > 1e-9:
                        vote_key[a], vote_key[b] = pb, pa
                        improved = True
            if not improved:
                break

        keys = [vote_key]
        if freq_key != vote_key:
            keys.append(freq_key)
        return keys, vote_key, freq_key

    def word_score_string(self, w):
        cache = self.word_score_cache
        v = cache.get(w)
        if v is not None:
            return v
        rank = self.common_rank.get(w)
        if rank is not None:
            v = 82.0 / (rank ** 0.33) + 12.0 + min(len(w), 10) * 2.2
        elif w in self.word_set:
            v = 8.0 + min(22.0, 1.65 * len(w))
            if len(w) <= 2:
                v += 4.0
        else:
            lw = len(w)
            v = 0.0
            if lw == 1:
                v = -34.0
            elif lw == 2:
                v = -8.5
            elif lw >= 4:
                has_vowel = any(ch in "aeiouy" for ch in w)
                if not has_vowel:
                    v -= 13.0
            qi = w.find("q")
            while qi != -1:
                if qi + 1 >= lw or w[qi + 1] != "u":
                    v -= 16.0
                    break
                qi = w.find("q", qi + 1)
            if "j" in w and lw <= 3:
                v -= 2.0
        if len(cache) > 120000:
            cache.clear()
        cache[w] = v
        return v

    def word_score_arr(self, arr, key):
        return self.word_score_string("".join(ALPHABET[key[c]] for c in arr))

    def word_score_arr_swap(self, arr, key, a, b, pa, pb):
        chars = []
        for c in arr:
            if c == a:
                chars.append(ALPHABET[pb])
            elif c == b:
                chars.append(ALPHABET[pa])
            else:
                chars.append(ALPHABET[key[c]])
        return self.word_score_string("".join(chars))

    def make_plain(self, key):
        return [key[c] for c in self.ci]

    def initial_score(self, key, plain):
        score = 0.0
        if self.qlog is not None:
            qlog = self.qlog
            for s in self.quad_starts:
                score += qlog[((plain[s] * 26 + plain[s + 1]) * 26 + plain[s + 2]) * 26 + plain[s + 3]]
        if self.tlog is not None:
            tlog = self.tlog
            tw = TRI_WEIGHT
            for s in self.tri_starts:
                score += tw * tlog[(plain[s] * 26 + plain[s + 1]) * 26 + plain[s + 2]]
        mw = MONO_WEIGHT
        llog = self.llog
        for p in plain:
            score += mw * llog[p]
        word_cache = []
        if self.mode == "SPACED":
            total = 0.0
            for arr in self.word_arrays:
                ws = self.word_score_arr(arr, key)
                word_cache.append(ws)
                total += ws
            score += WORD_WEIGHT * total
        return score, word_cache

    def delta_swap(self, a, b, key, plain, word_cache):
        pa = key[a]
        pb = key[b]
        if pa == pb:
            return 0.0
        d = MONO_WEIGHT * (
            self.counts[a] * (self.llog[pb] - self.llog[pa]) +
            self.counts[b] * (self.llog[pa] - self.llog[pb])
        )
        ci = self.ci
        if self.qlog is not None:
            qlog = self.qlog
            for s in self.pair_q[a][b]:
                old = qlog[((plain[s] * 26 + plain[s + 1]) * 26 + plain[s + 2]) * 26 + plain[s + 3]]
                vals = []
                for pos in (s, s + 1, s + 2, s + 3):
                    cc = ci[pos]
                    if cc == a:
                        vals.append(pb)
                    elif cc == b:
                        vals.append(pa)
                    else:
                        vals.append(plain[pos])
                new = qlog[((vals[0] * 26 + vals[1]) * 26 + vals[2]) * 26 + vals[3]]
                d += new - old
        if self.tlog is not None:
            tlog = self.tlog
            tw = TRI_WEIGHT
            for s in self.pair_t[a][b]:
                old = tlog[(plain[s] * 26 + plain[s + 1]) * 26 + plain[s + 2]]
                vals = []
                for pos in (s, s + 1, s + 2):
                    cc = ci[pos]
                    if cc == a:
                        vals.append(pb)
                    elif cc == b:
                        vals.append(pa)
                    else:
                        vals.append(plain[pos])
                new = tlog[(vals[0] * 26 + vals[1]) * 26 + vals[2]]
                d += tw * (new - old)
        if self.mode == "SPACED" and self.pair_w is not None:
            wd = 0.0
            for wi in self.pair_w[a][b]:
                wd += self.word_score_arr_swap(self.word_arrays[wi], key, a, b, pa, pb) - word_cache[wi]
            d += WORD_WEIGHT * wd
        return d

    def apply_swap(self, a, b, key, plain, word_cache):
        pa = key[a]
        pb = key[b]
        key[a], key[b] = pb, pa
        for pos in self.positions[a]:
            plain[pos] = pb
        for pos in self.positions[b]:
            plain[pos] = pa
        if self.mode == "SPACED" and self.pair_w is not None:
            for wi in self.pair_w[a][b]:
                word_cache[wi] = self.word_score_arr(self.word_arrays[wi], key)

    def optimize(self, start_key, deadline, rng):
        key = start_key[:]
        plain = self.make_plain(key)
        score, word_cache = self.initial_score(key, plain)
        pair_order = self.pairs[:]
        passes = 0
        while time.monotonic() < deadline:
            passes += 1
            if passes % 4 == 0:
                rng.shuffle(pair_order)
            best_d = 1e-8
            best_pair = None
            for idx, (a, b) in enumerate(pair_order):
                d = self.delta_swap(a, b, key, plain, word_cache)
                if d > best_d:
                    best_d = d
                    best_pair = (a, b)
                if (idx & 63) == 0 and time.monotonic() >= deadline:
                    return key, score
            if best_pair is None:
                break
            self.apply_swap(best_pair[0], best_pair[1], key, plain, word_cache)
            score += best_d
        return key, score

    def random_key(self, rng, base_key, strength):
        k = base_key[:]
        seen_ciphers = [c for c in range(26) if self.counts[c]]
        all_ciphers = list(range(26))
        pool = seen_ciphers if len(seen_ciphers) >= 2 and rng.random() < 0.75 else all_ciphers
        for _ in range(strength):
            a, b = rng.sample(pool, 2)
            k[a], k[b] = k[b], k[a]
        if rng.random() < 0.22:
            vals = list(range(26))
            rng.shuffle(vals)
            k = vals
        return k

    def solve(self, deadline):
        if self.n == 0:
            return ETAOIN
        seed = 1469598103934665603
        for c in self.ci[:300]:
            seed = ((seed ^ (c + 65)) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
        rng = random.Random(seed)

        initial, vote_key, freq_key = self.initial_keys()
        best_key = initial[0][:]
        best_score = -1e100
        runs = 0
        no_improve = 0
        start_time = time.monotonic()

        for k in initial:
            if time.monotonic() >= deadline:
                break
            ok, sc = self.optimize(k, deadline, rng)
            runs += 1
            if sc > best_score:
                best_score = sc
                best_key = ok[:]
                no_improve = 0
            else:
                no_improve += 1

        bases = [best_key, vote_key, freq_key]
        while time.monotonic() < deadline:
            base = bases[runs % len(bases)]
            if runs % 5 == 4:
                strength = rng.randint(10, 26)
            elif runs % 3 == 2:
                strength = rng.randint(6, 17)
            else:
                strength = rng.randint(2, 9)
            k = self.random_key(rng, base, strength)
            ok, sc = self.optimize(k, deadline, rng)
            runs += 1
            if sc > best_score + 1e-7:
                best_score = sc
                best_key = ok[:]
                bases[0] = best_key
                no_improve = 0
            else:
                no_improve += 1

            elapsed = time.monotonic() - start_time
            if self.mode == "SPACED" and runs >= 11 and no_improve >= 7 and elapsed > 4.0:
                break
            if self.mode != "SPACED" and runs >= 22 and no_improve >= 12 and elapsed > 8.0 and self.n >= 450:
                break

        return "".join(ALPHABET[p] for p in best_key)


def solve_round(mode, ciphertext, resources, deadline):
    try:
        solver = RoundSolver(mode, ciphertext, resources)
        return solver.solve(deadline)
    except Exception:
        counts = [0] * 26
        for ch in ciphertext:
            if "A" <= ch <= "Z":
                counts[ord(ch) - 65] += 1
        order = sorted(range(26), key=lambda c: (-counts[c], c))
        key = [0] * 26
        used = [False] * 26
        for c, p in zip(order, PLAIN_ORDER):
            key[c] = p
            used[p] = True
        rest = [p for p in range(26) if not used[p]]
        ri = 0
        for c in range(26):
            if not used[key[c]] or counts[c] == 0:
                if counts[c] == 0 and ri < len(rest):
                    key[c] = rest[ri]
                    ri += 1
        return "".join(ALPHABET[p] for p in key)


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(2)

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.connect((HOST, PORT))
        s.sendall(botname.encode("ascii") + b"\n")
    except Exception:
        try:
            s.close()
        except Exception:
            pass
        sys.exit(1)

    resources = Resources()
    resources.start()

    f = s.makefile("r", encoding="ascii", newline="\n")
    try:
        while True:
            line = f.readline()
            if line == "":
                break
            if line.endswith("\n"):
                line = line[:-1]
            if line == "TOURNAMENT_END":
                break
            if not line.startswith("ROUND "):
                continue
            round_start = time.monotonic()
            parts = line.split(" ")
            if len(parts) != 4:
                continue
            try:
                round_num = int(parts[1])
                mode = parts[2]
            except Exception:
                continue
            cipher_line = f.readline()
            if cipher_line == "":
                break
            if cipher_line.endswith("\n"):
                cipher_line = cipher_line[:-1]
            if not cipher_line.startswith("CIPHER "):
                continue
            ciphertext = cipher_line[7:]
            deadline = round_start + 14.20
            resources.pause.set()
            try:
                key = solve_round(mode, ciphertext, resources, deadline - 0.06)
            finally:
                resources.pause.clear()
            if len(key) != 26 or any(ch < "a" or ch > "z" for ch in key):
                key = (key + ETAOIN)[:26]
                key = "".join((ch if "a" <= ch <= "z" else "e") for ch in key)
            msg = f"KEY {round_num} {key}\n".encode("ascii")
            s.sendall(msg)
    finally:
        try:
            f.close()
        except Exception:
            pass
        try:
            s.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
