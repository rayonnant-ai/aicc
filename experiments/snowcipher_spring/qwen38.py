# bot author: Qwen3.8 Max (0902) (qwen/qwen3.8-max-0902 via OpenRouter)
# bot author: Qwen3.8
import os
import sys
import socket
import threading
import time
import math

HOST = "localhost"
PORT = 7474
RESPONSE_DEADLINE = 13.0

MAX_PATTERN_LEN = 16
MAX_DP_WORD_LEN = 25

W1 = 0.5
W2 = 1.0
W3 = 2.0
W4 = 3.0

COMMON_BONUS = 80.0
DICT_BONUS = 30.0
UNKNOWN_WORD_PENALTY = -20.0
UNKNOWN_LETTER_PENALTY = -12.0

ENGLISH_ORDER = "etaoinshrdlcumwfgypbvkjxqz"

COMMON_WORDS = """
a about above after again against all also am an and any are as at be because been before being below between both but by can
cant cannot could couldnt did didnt do does doesnt doing dont down during each few for from further had hadnt has hasnt have
havent having he her here hers herself him himself his how i if in into is isnt it its itself just like me more most my myself
no nor not now of off on once only or other our ours ourselves out over own same she should so some such than that the their
theirs them themselves then there these they this those through to too under until up very was wasnt we were werent what when
where which while who whom why will with would wouldnt you your yours yourself yourselves
time year people way day man thing woman life child world school state family student group country problem hand part place case
week company system program question work government number night point home water room mother area money story fact month lot
right study book eye job word business issue side kind head house service friend father power hour game line end member law car
city community name president team minute idea body information back parent face others level office door health person art war
history party result change morning reason research girl guy moment air teacher force education foot boy age policy process music
market sense nation plan college interest death experience effect use class control care field development role effort rate heart
drug show leader light voice wife whole police mind price report decision son view relationship town road arm difference value
building action model season society tax director position player record paper space ground form event matter center couple site
project activity star table court need oil situation cost industry figure street image phone data picture practice piece land
product doctor wall patient worker news test movie north love personal support technology step attention baby computer type
south east west north good new first last long great little own other old right big high different small large next early young
important public bad same able best better sure true clear full special easy strong real simple major military political financial
central national federal local private possible low late hard left deep close fine short light dark whole main single
one two three four five six seven eight nine ten hundred thousand million billion
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december
mr mrs ms dr st
im youre hes shes its were theyre ive youve weve theyd youll hell shell well theyll lets wont
said says asked went came know think see look want give use find tell ask work seem feel try leave call keep let make begin show
hear play run move live believe hold bring happen write provide sit stand lose pay meet include continue set learn change lead
understand watch follow stop create speak read allow add spend grow open walk win offer remember consider appear buy wait serve
die send expect build stay fall cut reach kill remain
"""


class RNG:
    __slots__ = ("x",)

    def __init__(self, seed=123456789):
        self.x = seed & 0xFFFFFFFF
        if self.x == 0:
            self.x = 123456789

    def next(self):
        x = self.x
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self.x = x & 0xFFFFFFFF
        return self.x

    def randint(self, n):
        return self.next() % n

    def random(self):
        return self.next() / 4294967296.0

    def two(self):
        i = self.next() % 26
        j = self.next() % 25
        if j >= i:
            j += 1
        return i, j


RNG_GLOBAL = RNG((int(time.time() * 1000000) ^ os.getpid()) & 0xFFFFFFFF)


class Data:
    __slots__ = (
        "dict_set",
        "common_set",
        "pattern_to_words",
        "pattern_to_common",
        "S1",
        "S2",
        "S3",
        "S4",
        "max_word_len",
        "word_score_cache",
        "ready",
    )

    def __init__(self):
        self.dict_set = set()
        self.common_set = set()
        self.pattern_to_words = {}
        self.pattern_to_common = {}
        self.S1 = []
        self.S2 = []
        self.S3 = []
        self.S4 = []
        self.max_word_len = MAX_DP_WORD_LEN
        self.word_score_cache = {}
        self.ready = False


DATA = None
PREP_DONE = threading.Event()

_PAT_SEEN = [-1] * 256
_PAT_ID = [0] * 256
_PAT_TICK = 0


def pattern_bytes(w):
    global _PAT_TICK
    _PAT_TICK += 1
    tick = _PAT_TICK
    seen = _PAT_SEEN
    ids = _PAT_ID
    out = bytearray()
    nxt = 0
    for b in w:
        if seen[b] != tick:
            seen[b] = tick
            ids[b] = nxt
            nxt += 1
        out.append(ids[b])
    return bytes(out)


def add_word_counts(w, c1, c2, c3, c4):
    ctx1 = -1
    ctx2 = -1
    ctx3 = -1
    for b in w:
        x = b - 97
        if x < 0 or x >= 26:
            ctx1 = ctx2 = ctx3 = -1
            continue
        c1[x] += 1
        if ctx1 >= 0:
            c2[ctx1 * 26 + x] += 1
            if ctx2 >= 0:
                c3[ctx2 * 26 + x] += 1
                if ctx3 >= 0:
                    c4[ctx3 * 26 + x] += 1
        if ctx2 >= 0:
            ctx3 = ctx2 * 26 + x
        if ctx1 >= 0:
            ctx2 = ctx1 * 26 + x
        ctx1 = x


def pattern_and_count(w, c1, c2, c3, c4):
    global _PAT_TICK
    _PAT_TICK += 1
    tick = _PAT_TICK
    seen = _PAT_SEEN
    ids = _PAT_ID
    out = bytearray()
    nxt = 0

    ctx1 = -1
    ctx2 = -1
    ctx3 = -1

    for b in w:
        if seen[b] != tick:
            seen[b] = tick
            ids[b] = nxt
            nxt += 1
        out.append(ids[b])

        x = b - 97
        if x < 0 or x >= 26:
            ctx1 = ctx2 = ctx3 = -1
            continue

        c1[x] += 1
        if ctx1 >= 0:
            c2[ctx1 * 26 + x] += 1
            if ctx2 >= 0:
                c3[ctx2 * 26 + x] += 1
                if ctx3 >= 0:
                    c4[ctx3 * 26 + x] += 1

        if ctx2 >= 0:
            ctx3 = ctx2 * 26 + x
        if ctx1 >= 0:
            ctx2 = ctx1 * 26 + x
        ctx1 = x

    return bytes(out)


def find_dictionary():
    candidates = ["dictionary.txt"]
    try:
        base = os.path.dirname(os.path.abspath(__file__))
        candidates.append(os.path.join(base, "dictionary.txt"))
    except Exception:
        pass
    for p in candidates:
        try:
            if os.path.isfile(p):
                return p
        except Exception:
            pass
    return None


def counts_to_scores(counts, weight):
    log = math.log
    return [weight * log(c + 1.0) for c in counts]


def prepare_data():
    global DATA
    try:
        common_list = []
        common_set = set()
        for s in COMMON_WORDS.split():
            b = s.encode("ascii")
            if b not in common_set:
                common_set.add(b)
                common_list.append(b)

        dict_set = set()
        pattern_to_words = {}

        c1 = [0] * 26
        c2 = [0] * (26 * 26)
        c3 = [0] * (26 * 26 * 26)
        c4 = [0] * (26 * 26 * 26 * 26)

        path = find_dictionary()
        if path is not None:
            with open(path, "rb") as f:
                for line in f:
                    w = line.strip()
                    if not w:
                        continue
                    if w in dict_set:
                        continue
                    dict_set.add(w)
                    lw = len(w)
                    if lw <= MAX_PATTERN_LEN:
                        pat = pattern_and_count(w, c1, c2, c3, c4)
                        lst = pattern_to_words.get(pat)
                        if lst is None:
                            pattern_to_words[pat] = [w]
                        else:
                            lst.append(w)
                    else:
                        add_word_counts(w, c1, c2, c3, c4)

        for w in common_list:
            lw = len(w)
            if w not in dict_set:
                dict_set.add(w)
                if lw <= MAX_PATTERN_LEN:
                    pat = pattern_and_count(w, c1, c2, c3, c4)
                    lst = pattern_to_words.get(pat)
                    if lst is None:
                        pattern_to_words[pat] = [w]
                    else:
                        lst.append(w)
                else:
                    add_word_counts(w, c1, c2, c3, c4)

        pattern_to_common = {}
        for w in common_list:
            if len(w) <= MAX_PATTERN_LEN:
                pat = pattern_bytes(w)
                lst = pattern_to_common.get(pat)
                if lst is None:
                    pattern_to_common[pat] = [w]
                else:
                    lst.append(w)

        S1 = counts_to_scores(c1, W1)
        S2 = counts_to_scores(c2, W2)
        S3 = counts_to_scores(c3, W3)
        S4 = counts_to_scores(c4, W4)

        data = Data()
        data.dict_set = dict_set
        data.common_set = common_set
        data.pattern_to_words = pattern_to_words
        data.pattern_to_common = pattern_to_common
        data.S1 = S1
        data.S2 = S2
        data.S3 = S3
        data.S4 = S4
        data.max_word_len = MAX_DP_WORD_LEN
        data.word_score_cache = {}
        data.ready = True
        DATA = data
    except Exception:
        try:
            DATA = Data()
        except Exception:
            DATA = None
    finally:
        PREP_DONE.set()


def frequency_key(cipher_bytes):
    freq = [0] * 26
    for b in cipher_bytes:
        if 65 <= b <= 90:
            freq[b - 65] += 1
    order = sorted(range(26), key=lambda i: (-freq[i], i))
    plain_order = [ord(c) - 97 for c in ENGLISH_ORDER]
    key = [0] * 26
    for c, p in zip(order, plain_order):
        key[c] = p
    return bytearray(key)


def key_to_table(key):
    table = bytearray(range(256))
    for i, p in enumerate(key):
        table[65 + i] = 97 + p
    return table


def key_to_output(key):
    out = []
    vals = list(key)
    if len(vals) < 26:
        vals.extend([0] * (26 - len(vals)))
    for p in vals[:26]:
        if 97 <= p <= 122:
            p -= 97
        out.append(chr(97 + (p % 26)))
    return "".join(out)


def random_perturbed(key, rng, n):
    k = bytearray(key)
    for _ in range(n):
        i, j = rng.two()
        k[i], k[j] = k[j], k[i]
    return bytes(k)


def apply_forcing(key, table, word, plain):
    for cb, pb in zip(word, plain):
        c = cb - 65
        p = pb - 97
        if c < 0 or c >= 26 or p < 0 or p >= 26:
            continue
        if key[c] != p:
            try:
                pos = key.index(p)
            except ValueError:
                continue
            if pos == c:
                continue
            key[c], key[pos] = key[pos], key[c]
            table[65 + c], table[65 + pos] = table[65 + pos], table[65 + c]


def make_force_key(key, table, cipher_words, data, rng):
    if not cipher_words:
        return None
    word = cipher_words[rng.randint(len(cipher_words))]
    pat = pattern_bytes(word)
    cand = None

    if rng.random() < 0.75:
        cl = data.pattern_to_common.get(pat)
        if cl:
            if len(cl) <= 5:
                cand = cl[rng.randint(len(cl))]
            else:
                cand = cl[rng.randint(min(len(cl), 8))]

    if cand is None:
        fl = data.pattern_to_words.get(pat)
        if fl:
            cand = fl[rng.randint(len(fl))]

    if cand is None or len(cand) != len(word):
        return None

    new_key = bytearray(key)
    new_table = bytearray(table)
    apply_forcing(new_key, new_table, word, cand)
    return new_key, new_table


def generate_seed_keys(cipher_words, base_key, data, rng, max_seeds=8):
    if not cipher_words:
        return []

    freq = {}
    for w in cipher_words:
        freq[w] = freq.get(w, 0) + 1

    items = sorted(freq.items(), key=lambda kv: (-kv[1], len(kv[0])))
    seeds = []
    seen = set()

    for w, _cnt in items:
        if len(seeds) >= max_seeds:
            break
        if len(w) > MAX_PATTERN_LEN:
            continue

        pat = pattern_bytes(w)
        cands = []

        cl = data.pattern_to_common.get(pat)
        if cl:
            cands.extend(cl[:3])
        else:
            fl = data.pattern_to_words.get(pat)
            if fl:
                for _ in range(min(3, len(fl))):
                    cands.append(fl[rng.randint(len(fl))])

        for plain in cands:
            if len(plain) != len(w):
                continue
            k = bytearray(base_key)
            t = key_to_table(k)
            apply_forcing(k, t, w, plain)
            kb = bytes(k)
            if kb not in seen:
                seen.add(kb)
                seeds.append(kb)
                if len(seeds) >= max_seeds:
                    break

    return seeds


def ngram_score_bytes(w, S1, S2, S3, S4):
    score = 0.0
    ctx1 = -1
    ctx2 = -1
    ctx3 = -1

    for b in w:
        x = b - 97
        if x < 0 or x >= 26:
            ctx1 = ctx2 = ctx3 = -1
            continue

        score += S1[x]
        if ctx1 >= 0:
            score += S2[ctx1 * 26 + x]
            if ctx2 >= 0:
                score += S3[ctx2 * 26 + x]
                if ctx3 >= 0:
                    score += S4[ctx3 * 26 + x]

        if ctx2 >= 0:
            ctx3 = ctx2 * 26 + x
        if ctx1 >= 0:
            ctx2 = ctx1 * 26 + x
        ctx1 = x

    return score


def make_spaced_score(cipher_bytes, data):
    S1 = data.S1
    S2 = data.S2
    S3 = data.S3
    S4 = data.S4
    dict_set = data.dict_set
    common_set = data.common_set
    cb = cipher_bytes

    def score(table):
        plain = cb.translate(table)
        total = 0.0
        ctx1 = -1
        ctx2 = -1
        ctx3 = -1

        for b in plain:
            if b == 32:
                ctx1 = ctx2 = ctx3 = -1
            else:
                x = b - 97
                total += S1[x]
                if ctx1 >= 0:
                    idx2 = ctx1 * 26 + x
                    total += S2[idx2]
                    if ctx2 >= 0:
                        idx3 = ctx2 * 26 + x
                        total += S3[idx3]
                        if ctx3 >= 0:
                            total += S4[ctx3 * 26 + x]

                if ctx2 >= 0:
                    ctx3 = ctx2 * 26 + x
                if ctx1 >= 0:
                    ctx2 = ctx1 * 26 + x
                ctx1 = x

        for w in plain.split():
            if w in common_set:
                total += COMMON_BONUS
            elif w in dict_set:
                total += DICT_BONUS
            else:
                total += UNKNOWN_WORD_PENALTY

        return total

    return score


def make_cont_score(cipher_bytes, data):
    S1 = data.S1
    S2 = data.S2
    S3 = data.S3
    S4 = data.S4
    cb = cipher_bytes

    def score(table):
        plain = cb.translate(table)
        total = 0.0
        ctx1 = -1
        ctx2 = -1
        ctx3 = -1

        for b in plain:
            x = b - 97
            if x < 0 or x >= 26:
                ctx1 = ctx2 = ctx3 = -1
                continue

            total += S1[x]
            if ctx1 >= 0:
                idx2 = ctx1 * 26 + x
                total += S2[idx2]
                if ctx2 >= 0:
                    idx3 = ctx2 * 26 + x
                    total += S3[idx3]
                    if ctx3 >= 0:
                        total += S4[ctx3 * 26 + x]

            if ctx2 >= 0:
                ctx3 = ctx2 * 26 + x
            if ctx1 >= 0:
                ctx2 = ctx1 * 26 + x
            ctx1 = x

        return total

    return score


def local_optimize(key, table, score_func, passes=1, deadline=None):
    current = score_func(table)

    for _ in range(passes):
        improved = False
        for i in range(26):
            ti = 65 + i
            for j in range(i + 1, 26):
                if deadline is not None and time.time() > deadline:
                    return key, table, current
                tj = 65 + j

                key[i], key[j] = key[j], key[i]
                table[ti], table[tj] = table[tj], table[ti]

                sc = score_func(table)
                if sc > current + 1e-9:
                    current = sc
                    improved = True
                else:
                    key[i], key[j] = key[j], key[i]
                    table[ti], table[tj] = table[tj], table[ti]

        if not improved:
            break

    return key, table, current


def anneal_search(key, table, score_func, end_time, force_words, data, rng):
    current = score_func(table)
    best_key = bytes(key)
    best_score = current
    T = 40.0
    no_improve = 0

    while time.time() < end_time:
        T *= 0.9999
        if T < 0.5:
            T = 0.5

        if force_words is not None and data is not None and rng.random() < 0.12:
            cand = make_force_key(key, table, force_words, data, rng)
            if cand is not None:
                nk, nt = cand
                sc = score_func(nt)
                delta = sc - current
                accept = False

                if delta > 0:
                    accept = True
                elif delta > -500:
                    if delta > -T:
                        accept = rng.random() < 0.5
                    elif delta > -3 * T:
                        accept = rng.random() < 0.15
                    elif delta > -6 * T:
                        accept = rng.random() < 0.03

                if accept:
                    key, table = nk, nt
                    current = sc
                    no_improve = 0
                else:
                    no_improve += 1
        else:
            i, j = rng.two()
            ti = 65 + i
            tj = 65 + j

            key[i], key[j] = key[j], key[i]
            table[ti], table[tj] = table[tj], table[ti]

            sc = score_func(table)
            delta = sc - current
            accept = False

            if delta > 0:
                accept = True
            elif delta > -500:
                if delta > -T:
                    accept = rng.random() < 0.5
                elif delta > -3 * T:
                    accept = rng.random() < 0.15
                elif delta > -6 * T:
                    accept = rng.random() < 0.03

            if accept:
                current = sc
                no_improve = 0
            else:
                key[i], key[j] = key[j], key[i]
                table[ti], table[tj] = table[tj], table[ti]
                no_improve += 1

        if current > best_score:
            best_score = current
            best_key = bytes(key)

        if no_improve > 12000:
            key = bytearray(best_key)
            table = key_to_table(key)
            for _ in range(6):
                i, j = rng.two()
                ti = 65 + i
                tj = 65 + j
                key[i], key[j] = key[j], key[i]
                table[ti], table[tj] = table[tj], table[ti]
            current = score_func(table)
            no_improve = 0
            T = 40.0

    return best_key, best_score


def solve_spaced(cipher_bytes, time_limit, initial_keys=None, use_extra_seeds=True):
    start = time.time()
    deadline = start + max(0.3, time_limit - 0.2)

    freq = frequency_key(cipher_bytes)
    data = DATA
    if data is None or not getattr(data, "ready", False):
        return bytes(freq)

    score_func = make_spaced_score(cipher_bytes, data)
    cipher_words = cipher_bytes.split()
    rng = RNG_GLOBAL

    seeds = []
    if initial_keys:
        for k in initial_keys:
            if k is not None and len(k) == 26:
                seeds.append(bytes(k))

    seeds.append(bytes(freq))

    if use_extra_seeds and time.time() < deadline:
        for _ in range(4):
            seeds.append(random_perturbed(freq, rng, 3))
        seeds.extend(generate_seed_keys(cipher_words, bytes(freq), data, rng, max_seeds=6))

    best_key = None
    best_score = -1e100

    for s in seeds:
        if time.time() > deadline:
            break
        k = bytearray(s)
        t = key_to_table(k)
        sc = score_func(t)
        if sc > best_score:
            best_score = sc
            best_key = bytes(k)

    if best_key is None:
        best_key = bytes(freq)
        best_score = score_func(key_to_table(best_key))

    if time.time() < deadline:
        k = bytearray(best_key)
        t = key_to_table(k)
        k, t, sc = local_optimize(k, t, score_func, passes=1, deadline=deadline)
        if sc > best_score:
            best_score = sc
            best_key = bytes(k)

    anneal_end = min(deadline - 0.6, time.time() + max(0.5, (deadline - time.time()) * 0.75))
    if time.time() < anneal_end:
        k = bytearray(best_key)
        t = key_to_table(k)
        ann_key, ann_score = anneal_search(k, t, score_func, anneal_end, cipher_words, data, rng)
        if ann_score > best_score:
            best_score = ann_score
            best_key = ann_key

    if time.time() < deadline:
        k = bytearray(best_key)
        t = key_to_table(k)
        k, t, sc = local_optimize(k, t, score_func, passes=2, deadline=deadline)
        if sc > best_score:
            best_key = bytes(k)

    return best_key


def segmentation_eval(table, cipher_bytes, data, need_words=False):
    plain = cipher_bytes.translate(table)
    L = len(plain)
    max_len = data.max_word_len
    NEG = -1e100

    best = [NEG] * (L + 1)
    back = [0] * (L + 1)
    best[0] = 0.0

    dict_set = data.dict_set
    common_set = data.common_set
    cache = data.word_score_cache
    S1 = data.S1
    S2 = data.S2
    S3 = data.S3
    S4 = data.S4

    for i in range(1, L + 1):
        x = plain[i - 1] - 97
        if 0 <= x < 26:
            single = S1[x] + UNKNOWN_LETTER_PENALTY
        else:
            single = UNKNOWN_LETTER_PENALTY

        bi = best[i - 1] + single
        back_i = i - 1

        start = i - max_len
        if start < 0:
            start = 0

        for j in range(start, i):
            w = plain[j:i]
            if w in dict_set:
                sc = cache.get(w)
                if sc is None:
                    ng = ngram_score_bytes(w, S1, S2, S3, S4)
                    if w in common_set:
                        bonus = COMMON_BONUS
                    else:
                        bonus = DICT_BONUS
                    sc = ng + bonus
                    if len(cache) < 500000:
                        cache[w] = sc

                cand = best[j] + sc
                if cand > bi:
                    bi = cand
                    back_i = j

        best[i] = bi
        back[i] = back_i

    if not need_words:
        return best[L]

    words = []
    pos = L
    while pos > 0:
        j = back[pos]
        if j >= pos:
            j = pos - 1
        words.append(plain[j:pos])
        pos = j
    words.reverse()
    return best[L], words


def solve_unspaced(cipher_bytes, time_limit):
    start = time.time()
    deadline = start + max(0.3, time_limit - 0.2)

    freq = frequency_key(cipher_bytes)
    data = DATA
    if data is None or not getattr(data, "ready", False):
        return bytes(freq)

    rng = RNG_GLOBAL
    cont_score = make_cont_score(cipher_bytes, data)

    phase1_end = start + min(3.5, max(0.3, time_limit * 0.28))
    phase2_end = start + min(8.0, max(phase1_end - start + 0.5, time_limit * 0.62))
    if phase2_end > deadline - 0.5:
        phase2_end = deadline - 0.5
    if phase2_end < phase1_end:
        phase2_end = phase1_end
    if phase2_end < start:
        phase2_end = start
        phase1_end = start

    seeds = [bytes(freq)]
    for _ in range(5):
        seeds.append(random_perturbed(freq, rng, 3))

    candidates = []
    for s in seeds:
        if time.time() > phase1_end:
            break
        k = bytearray(s)
        t = key_to_table(k)
        k, t, sc = local_optimize(k, t, cont_score, passes=1, deadline=phase1_end)
        candidates.append((sc, bytes(k)))

    if not candidates:
        t = key_to_table(freq)
        candidates = [(cont_score(t), bytes(freq))]

    candidates.sort(key=lambda x: x[0], reverse=True)
    best_cont_score, best_cont_key = candidates[0]

    if time.time() < phase1_end:
        k = bytearray(best_cont_key)
        t = key_to_table(k)
        ann_key, ann_score = anneal_search(k, t, cont_score, phase1_end, None, data, rng)
        if ann_score > best_cont_score:
            best_cont_score = ann_score
            best_cont_key = ann_key
        candidates.append((ann_score, ann_key))
        candidates.sort(key=lambda x: x[0], reverse=True)

    unique = []
    seen = set()
    for sc, k in candidates:
        kb = bytes(k)
        if kb not in seen:
            seen.add(kb)
            unique.append((sc, kb))
        if len(unique) >= 10:
            break

    if not unique:
        unique = [(best_cont_score, bytes(best_cont_key))]

    best_seg_score = -1e100
    best_seg_key = unique[0][1]
    best_seg_words = None

    for _sc, key in unique:
        if time.time() > phase2_end:
            break
        table = key_to_table(key)
        seg_score, words = segmentation_eval(table, cipher_bytes, data, True)
        if seg_score > best_seg_score:
            best_seg_score = seg_score
            best_seg_key = key
            best_seg_words = words

    current_key = best_seg_key
    current_words = best_seg_words
    current_score = best_seg_score

    iterations = 0
    while current_words is not None and time.time() < deadline - 1.0 and iterations < 2:
        iterations += 1

        parts = []
        pos = 0
        ok = True
        for w in current_words:
            l = len(w)
            if pos + l > len(cipher_bytes):
                ok = False
                break
            parts.append(cipher_bytes[pos:pos + l])
            pos += l

        if not ok or pos != len(cipher_bytes):
            break

        spaced_cipher = b" ".join(parts)
        rem = deadline - time.time() - 0.5
        if rem < 1.0:
            break

        alloc = min(2.5, rem * 0.6)
        refined = solve_spaced(spaced_cipher, alloc, initial_keys=[current_key], use_extra_seeds=False)

        table = key_to_table(refined)
        new_score, new_words = segmentation_eval(table, cipher_bytes, data, True)

        if new_score > current_score:
            current_score = new_score
            current_key = refined
            current_words = new_words
        else:
            break

    return current_key if current_key is not None else bytes(freq)


def main():
    botname = os.environ.get("BOTNAME", "")
    if not botname:
        sys.exit(1)

    if len(botname) < 1 or len(botname) > 32:
        sys.exit(1)

    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
    if any(c not in allowed for c in botname):
        sys.exit(1)

    try:
        sock = socket.create_connection((HOST, PORT))
    except Exception:
        sys.exit(1)

    try:
        sock.sendall(botname.encode("ascii") + b"\n")
    except Exception:
        sys.exit(1)

    prep = threading.Thread(target=prepare_data, daemon=True)
    prep.start()

    rfile = sock.makefile("r", encoding="ascii", newline="\n")

    while True:
        line = rfile.readline()
        if not line:
            break
        line = line.rstrip("\n")

        if line.startswith("ROUND "):
            round_start = time.time()
            parts = line.split()
            if len(parts) != 4:
                continue

            try:
                round_num = int(parts[1])
                mode = parts[2]
            except Exception:
                continue

            cipher_line = rfile.readline()
            if not cipher_line:
                break
            cipher_line = cipher_line.rstrip("\n")

            if cipher_line.startswith("CIPHER "):
                cipher_text = cipher_line[7:]
            else:
                cipher_text = ""

            cipher_bytes = cipher_text.encode("ascii", "ignore")

            remaining = RESPONSE_DEADLINE - (time.time() - round_start)
            if not PREP_DONE.is_set():
                PREP_DONE.wait(max(0.0, min(2.0, remaining - 1.0)))

            time_limit = RESPONSE_DEADLINE - (time.time() - round_start)
            if time_limit < 0.5:
                key_ints = frequency_key(cipher_bytes)
            else:
                if mode == "SPACED":
                    key_ints = solve_spaced(cipher_bytes, time_limit)
                else:
                    key_ints = solve_unspaced(cipher_bytes, time_limit)

            if key_ints is None or len(key_ints) != 26:
                key_ints = frequency_key(cipher_bytes)

            key_str = key_to_output(key_ints)

            try:
                sock.sendall(("KEY " + str(round_num) + " " + key_str + "\n").encode("ascii"))
            except Exception:
                break

            reply = rfile.readline()
            if not reply:
                break

            while True:
                line2 = rfile.readline()
                if not line2:
                    break
                line2 = line2.rstrip("\n")
                if line2.startswith("END_ROUND"):
                    break
                if line2.startswith("TOURNAMENT_END"):
                    return

            if not line2:
                break

        elif line.startswith("TOURNAMENT_END"):
            break
        elif line.startswith("END_ROUND"):
            continue
        else:
            continue

    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
