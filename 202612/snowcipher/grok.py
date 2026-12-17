# bot author: Grok 4.7 (x-ai/grok-4.7 via OpenRouter)
# bot author: Claude Opus 4.6
import array
import gc
import math
import os
import random
import socket
import sys
import threading
import time
from collections import Counter

END = 26
SPACE = 26
N4 = 26 ** 4
N3 = 27 ** 3
NEG = -10 ** 18

ENG = "etaoinshrdlcumwfgypbvkjxqz"
ENG_IDX = [ord(c) - 97 for c in ENG]
LF = [0] * 26
for _rank, _ch in enumerate(ENG):
    LF[ord(_ch) - 97] = 26 - _rank

COMMON_ORDER = (
    "the of and to a in is that it for was on with as he be at by this are or his from had not "
    "but what all were when we there can an your which their said if do will each about how up out "
    "them then she many some so these would other into has more her two like him see time could no "
    "make than first been its who now people my made over did down only way find use may water long "
    "little very after words called just where most know get through back much before go good new "
    "write our me man too any day same right look think also around another came come work three must "
    "because does part even place well such here take why things help put years different away again "
    "off went old number great tell men say small every found still between name should home big give "
    "air line set own under read last never us left end along while might next sound below saw something "
    "thought both few those always looked show large often together asked house world going want school "
    "important until form food keep children feet land side without boy once animal life enough took "
    "four head above kind began almost live page got earth need far hand high year mother light country "
    "father let night picture being study second soon story since white ever paper hard near sentence "
    "better best across during today however sure knew try told young sun thing whole hear example heard "
    "several change answer room sea against top turned learn point city play toward five himself usually "
    "money seen car morning body upon family later turn move face door cut done group true leave half "
    "red fish plants living black eat short united run book gave order open ground cold really table "
    "remember tree course front american space inside ago early yes yet among however still through"
).split()

PAIRS = (
    "of the|in the|to the|on the|for the|and the|to be|in a|of a|it is|that the|with the|from the|"
    "by the|at the|is a|for a|was a|it was|he was|she was|as a|on a|with a|have been|had been|has been|"
    "have to|it would|would be|could be|will be|can be|there is|there are|there was|there were|he had|"
    "she had|it had|one of|out of|such as|rather than|in which|on which|at least|as well|more than|"
    "into the|about the|over the|after the|before the|between the|through the|under the|he said|"
    "she said|they said|this is|that is|what is|do not|did not|was not|is not|are not|were not|not be|"
    "to do|to have|the same|the other|the first|the most|in his|in her|in this|of his|of her|and his|"
    "and her|with his|with her|to his|to her|for his|for her|as he|as she|when he|when she|when the|"
    "if he|if the|if you|but the|but he|but it|which is|which was|who was|that he|that she|that it|"
    "that was|and that|and then|and he|and she|in fact|a few|a little|the end|at all|because of|"
    "instead of|going to|want to|able to|in order|the world|their own|so that|even if|as if|than the|"
    "from a|and a|with it|from his|from her|of which|to which|would have|could have|should have|"
    "may be|might be|must be|has to|had to|was to|went to|back to|up to|out of the|one of the|"
    "it is a|there is a|this is a|that is a|he was a|she was a|it was a|as well as|in order to|"
    "the end of|a lot of|part of the|most of the|some of the|all of the|end of the|such as a|"
    "would have been|could have been|it would be|there would|and in the|and on the|but in the|"
    "was in the|were in the|been in the|out of a|into a|on to the|in to the|at the end|at the same|"
    "for the first|in the first|of the first|to the same|in the same|on the other|of the other|"
    "and the other|in the world|of the world|to the world|all the|all of|not the|not a|but a|"
    "or the|or a|if the|if a|so the|so he|so she|then he|then she|then the|when a|where the|"
    "where he|which he|which the|who had|who was|what he|what the|how the|how to|about a|about his|"
    "after a|after he|before a|before he|over the|under a|through a|between a|against the|without a|"
    "within the|during the|around the|along the|across the|toward the|upon the|per the|via the"
).split("|")

TOP_QUADS = (
    "tion nthe ther that ofth fthe thes with inth here ould ting atio ment ions ough ance ence heir "
    "were ight have hich whic this from ever know them some ound rest hing othe they andt thre fort "
    "ingt ngth tothe dthe ofthe inthe isth eath ight fter nder able ould would could their there "
    "these those other about thei eart auth throu ught nati onal ment ence ance ight ver y ound "
    "sand sting thing after befor which while shall still might being first great after never "
    "every where under again place point found small house world right again another little between"
).split()

EXTRAS = (
    "dont cant wont im ive youre youve youd youll hes shes theyre theyve theyd theyll weve "
    "isnt arent wasnt werent didnt doesnt couldnt wouldnt shouldnt hasnt havent hadnt mustnt "
    "neednt thats whats whos heres theres lets aint gonna wanna gotta couldve wouldve shouldve "
    "mightve mustve yall oclock mr mrs ms dr jr sr vs etc ive youll theyll weve youre theyre"
).split()

FUNC = (
    "the", "of", "and", "to", "a", "in", "is", "it", "for", "was", "on", "as", "he", "be", "at",
    "by", "or", "his", "an", "we", "are", "but", "not", "you", "all", "her", "had", "one",
)

CRIBS = ("the", "and", "ing", "her", "hat", "ent", "ion", "tha", "for", "ter", "was", "you",
         "ith", "ver", "wit", "thi", "nde", "had", "not", "int", "eth", "rea", "est", "sth")

PRIOR = {}
WORD_SET = set()
TRIE = {}
PATTERN_INDEX = {}
QUAD = array.array("h", [0])
TRI = array.array("h", [0])
READY = threading.Event()


def pat_tuple(s):
    m = {}
    p = []
    n = 0
    for ch in s:
        i = m.get(ch)
        if i is None:
            m[ch] = n
            i = n
            n += 1
        p.append(i)
    return tuple(p)


def find_dict():
    cands = []
    try:
        cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt"))
    except NameError:
        pass
    cands.append("dictionary.txt")
    cands.append(os.path.join(os.getcwd(), "dictionary.txt"))
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return None


def weight_for_rank(i):
    return max(8, int(4500 / (1.0 + i * 0.45)))


def precompute():
    global WORD_SET, TRIE, PATTERN_INDEX, QUAD, TRI, PRIOR
    try:
        _precompute_inner()
    except Exception:
        pass
    finally:
        READY.set()


def _precompute_inner():
    global WORD_SET, TRIE, PATTERN_INDEX, QUAD, TRI, PRIOR
    PRIOR = {}
    for i, w in enumerate(COMMON_ORDER):
        if w and all("a" <= c <= "z" for c in w):
            PRIOR[w] = PRIOR.get(w, 0) + weight_for_rank(i)

    raw = []
    path = find_dict()
    if path:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                w = line.strip()
                if w and w.isascii() and w.isalpha() and w.islower():
                    raw.append(w)
    seen = set()
    words = []
    for w in raw:
        if w not in seen:
            seen.add(w)
            words.append(w)
    for w in EXTRAS:
        if w and w.isascii() and w.isalpha() and w.islower() and w not in seen:
            seen.add(w)
            words.append(w)
            PRIOR.setdefault(w, 40)
    for w in PRIOR:
        if w not in seen and w.isascii() and w.isalpha() and w.islower():
            seen.add(w)
            words.append(w)
    for ch in ("a", "i"):
        if ch not in seen:
            seen.add(ch)
            words.append(ch)
            PRIOR.setdefault(ch, 20000)

    qcounts = [0] * N4
    tcounts = [0] * N3
    trie = {}
    pat_index = {}

    for w in words:
        pt = pat_tuple(w)
        bucket = pat_index.get(pt)
        if bucket is None:
            pat_index[pt] = [w]
        else:
            bucket.append(w)
        olist = [ord(ch) - 97 for ch in w]
        node = trie
        for c in olist:
            nxt = node.get(c)
            if nxt is None:
                nxt = {}
                node[c] = nxt
            node = nxt
        node[END] = True
        lw = len(olist)
        if lw >= 4:
            a0, b0, c0 = olist[0], olist[1], olist[2]
            for j in range(3, lw):
                d0 = olist[j]
                qcounts[((a0 * 26 + b0) * 26 + c0) * 26 + d0] += 1
                a0, b0, c0 = b0, c0, d0
        if lw == 1:
            tcounts[(SPACE * 27 + olist[0]) * 27 + SPACE] += 1
        elif lw >= 2:
            tcounts[(SPACE * 27 + olist[0]) * 27 + olist[1]] += 1
            for j in range(2, lw):
                tcounts[(olist[j - 2] * 27 + olist[j - 1]) * 27 + olist[j]] += 1
            tcounts[(olist[-2] * 27 + olist[-1]) * 27 + SPACE] += 1

    def add_quads(s, wt):
        if len(s) < 4 or wt <= 0:
            return
        o = [ord(ch) - 97 for ch in s]
        a0, b0, c0 = o[0], o[1], o[2]
        for j in range(3, len(o)):
            d0 = o[j]
            qcounts[((a0 * 26 + b0) * 26 + c0) * 26 + d0] += wt
            a0, b0, c0 = b0, c0, d0

    def add_spaced_phrase(parts, wt):
        if wt <= 0:
            return
        seq = [SPACE]
        for part in parts:
            for ch in part:
                seq.append(ord(ch) - 97)
            seq.append(SPACE)
        if len(seq) < 3:
            return
        for i in range(len(seq) - 2):
            tcounts[(seq[i] * 27 + seq[i + 1]) * 27 + seq[i + 2]] += wt

    for w, wt in PRIOR.items():
        if not w or any(not ("a" <= c <= "z") for c in w):
            continue
        add_quads(w, max(1, wt // 3))
        add_spaced_phrase((w,), max(1, wt // 3))

    for phrase in PAIRS:
        parts = phrase.split()
        if len(parts) < 2:
            continue
        if any(any(not ("a" <= c <= "z") for c in p) for p in parts):
            continue
        joined = "".join(parts)
        add_quads(joined, 3500)
        add_spaced_phrase(parts, 3500)
        # boundary-only extra imprint
        if len(parts) == 2:
            b = len(parts[0])
            s = parts[0] + parts[1]
            if len(s) >= 4:
                o = [ord(ch) - 97 for ch in s]
                for i in range(max(0, b - 3), min(len(s) - 3, b)):
                    idx = ((o[i] * 26 + o[i + 1]) * 26 + o[i + 2]) * 26 + o[i + 3]
                    qcounts[idx] += 2500

    for i, q in enumerate(TOP_QUADS):
        if len(q) == 4 and all("a" <= c <= "z" for c in q):
            add_quads(q, max(200, 9000 - i * 80))

    # short-function concatenations capture cross-boundary quadgrams
    fl = [w for w in FUNC if all("a" <= c <= "z" for c in w)]
    for a in fl:
        for b in fl:
            ab = a + b
            for c in fl:
                add_quads(ab + c, 2)

    def to_log(counts):
        out = array.array("h", [0]) * len(counts)
        for i, c in enumerate(counts):
            v = int(round(math.log(c + 0.08) * 100.0))
            if v > 32767:
                v = 32767
            elif v < -32768:
                v = -32768
            out[i] = v
        return out

    QUAD = to_log(qcounts)
    TRI = to_log(tcounts)

    for pt, lst in pat_index.items():
        if 1 < len(lst) <= 500:
            lst.sort(key=lambda w, P=PRIOR, L=LF: (P.get(w, 0), sum(L[ord(ch) - 97] for ch in w)), reverse=True)

    WORD_SET = seen
    TRIE = trie
    PATTERN_INDEX = pat_index
    gc.collect()
    gc.disable()


def letter_counts(ct):
    cnt = [0] * 26
    for ch in ct:
        o = ord(ch)
        if 65 <= o <= 90:
            cnt[o - 65] += 1
    return cnt


def freq_key(counts):
    order = sorted(range(26), key=lambda i: (-counts[i], i))
    key = [0] * 26
    for rank, c in enumerate(order):
        key[c] = ENG_IDX[rank]
    return key


def key_str(key):
    chars = []
    for p in key:
        if not isinstance(p, int) or p < 0 or p > 25:
            p = 0
        chars.append(chr(97 + p))
    s = "".join(chars)
    if len(s) != 26:
        s = ENG
    return s


def ensure_perm(key):
    if not key or len(key) != 26:
        return freq_key([1] * 26)
    seen = [False] * 26
    out = [-1] * 26
    bad = []
    for i, p in enumerate(key):
        if isinstance(p, int) and 0 <= p < 26 and not seen[p]:
            out[i] = p
            seen[p] = True
        else:
            bad.append(i)
    rem = [p for p in ENG_IDX if not seen[p]]
    ri = 0
    for i in range(26):
        if out[i] < 0:
            if ri < len(rem):
                out[i] = rem[ri]
                ri += 1
            else:
                out[i] = 0
    return out


def complete_key(partial, counts):
    key = partial[:]
    used = [False] * 26
    for p in key:
        if isinstance(p, int) and 0 <= p < 26:
            used[p] = True
        else:
            pass
    rem_c = [c for c in range(26) if key[c] < 0]
    rem_c.sort(key=lambda c: -counts[c])
    rem_p = [p for p in ENG_IDX if not used[p]]
    for c, p in zip(rem_c, rem_p):
        key[c] = p
        used[p] = True
    rem_p2 = [p for p in range(26) if not used[p]]
    ri = 0
    for i in range(26):
        if key[i] < 0:
            key[i] = rem_p2[ri] if ri < len(rem_p2) else 0
            ri += 1
    return key


def perturb(key, n):
    for _ in range(n):
        a = random.randrange(26)
        b = random.randrange(26)
        key[a], key[b] = key[b], key[a]
    return key


def random_perm():
    k = list(range(26))
    random.shuffle(k)
    return k


def apply_mapping(key, cipher_letters, plain_word):
    key = key[:]
    inv = [-1] * 26
    for c, p in enumerate(key):
        inv[p] = c
    for c_let, pch in zip(cipher_letters, plain_word):
        p_want = ord(pch) - 97
        cur = key[c_let]
        if cur == p_want:
            continue
        other = inv[p_want]
        if other < 0:
            continue
        key[c_let], key[other] = key[other], key[c_let]
        inv[cur] = other
        inv[p_want] = c_let
    return key


def dict_score_key(words_idx, key, trie):
    total = 0
    if not trie:
        return 0
    for w in words_idx:
        node = trie
        ok = True
        for c in w:
            node = node.get(key[c])
            if node is None:
                ok = False
                break
        if ok and END in node:
            L = len(w)
            total += L * L * L
    return total


def is_hard(length, n0):
    if n0 <= 0 or n0 > 160:
        return False
    if n0 == 1 and length >= 2:
        return True
    if length >= 8 and n0 <= 120:
        return True
    if length >= 6 and n0 <= 50:
        return True
    if length >= 5 and n0 <= 22:
        return True
    if length >= 4 and n0 <= 8:
        return True
    if length >= 3 and n0 <= 2:
        return True
    return False


def csp_solve(words, counts, deadline):
    if not PATTERN_INDEX or not TRIE:
        return None
    uniq = list(dict.fromkeys(words))
    hard = []
    for w in uniq:
        if len(w) < 2:
            continue
        raw = PATTERN_INDEX.get(pat_tuple(w))
        if not raw:
            continue
        n0 = len(raw)
        if not is_hard(len(w), n0):
            continue
        cidx = tuple(ord(ch) - 65 for ch in w)
        cands = [tuple(ord(ch) - 97 for ch in pw) for pw in raw]
        hard.append((cidx, cands, len(w), n0))
    if not hard:
        return None
    hard.sort(key=lambda it: (it[3], -it[2]))
    c2p = [-1] * 26
    p2c = [-1] * 26
    best_key = None
    best_sc = -1
    nodes = [0]
    words_idx = [tuple(ord(ch) - 65 for ch in w) for w in words]

    def fits_of(cidx, cands):
        out = []
        for cand in cands:
            ok = True
            for a, b in zip(cidx, cand):
                pa = c2p[a]
                if pa != -1 and pa != b:
                    ok = False
                    break
                pb = p2c[b]
                if pb != -1 and pb != a:
                    ok = False
                    break
            if ok:
                out.append(cand)
        return out

    def assign_cand(cidx, cand):
        added = []
        for a, b in zip(cidx, cand):
            if c2p[a] == -1:
                c2p[a] = b
                p2c[b] = a
                added.append(a)
        return added

    def undo(added):
        for a in reversed(added):
            b = c2p[a]
            c2p[a] = -1
            if b >= 0:
                p2c[b] = -1

    def save():
        nonlocal best_key, best_sc
        key = complete_key(c2p, counts)
        sc = dict_score_key(words_idx, key, TRIE)
        # prefer more assigned letters on ties
        assigned = sum(1 for x in c2p if x >= 0)
        sc = sc * 1000 + assigned
        if sc > best_sc:
            best_sc = sc
            best_key = key

    def bt(idx):
        if time.perf_counter() >= deadline:
            save()
            return True
        nodes[0] += 1
        if nodes[0] > 35000:
            save()
            return True
        if idx >= len(hard):
            added_final = []
            # close singletons and reject inconsistent completions
            guard = 0
            while guard < 8:
                guard += 1
                changed = False
                bad = False
                for cidx, cands, _L, _n0 in hard:
                    f = fits_of(cidx, cands)
                    if not f:
                        bad = True
                        break
                    if len(f) == 1:
                        ad = assign_cand(cidx, f[0])
                        if ad:
                            added_final.append(ad)
                            changed = True
                if bad:
                    for ad in reversed(added_final):
                        undo(ad)
                    return False
                if not changed:
                    break
            save()
            for ad in reversed(added_final):
                undo(ad)
            return False
        cidx, cands, _L, _n0 = hard[idx]
        f = fits_of(cidx, cands)
        if not f:
            return False
        if len(f) == 1:
            ad = assign_cand(cidx, f[0])
            stop = bt(idx + 1)
            undo(ad)
            return stop
        if len(f) > 28:
            return bt(idx + 1)
        if nodes[0] % 48 == 0:
            save()
        branch = f[:24]
        for cand in branch:
            if time.perf_counter() >= deadline:
                save()
                return True
            ad = assign_cand(cidx, cand)
            stop = bt(idx + 1)
            undo(ad)
            if stop:
                return True
        return False

    bt(0)
    return best_key


class SpacedState:
    def __init__(self, words, trie):
        self.trie = trie
        self.words = [tuple(ord(ch) - 65 for ch in w) for w in words if w]
        self.n = len(self.words)
        self.by = [[] for _ in range(26)]
        used = [False] * 26
        for wi, w in enumerate(self.words):
            seen = set()
            for c in w:
                used[c] = True
                if c not in seen:
                    seen.add(c)
                    self.by[c].append(wi)
        self.used = used
        self.key = list(range(26))
        self.word_sc = [0] * self.n
        self.dict_total = 0
        self.best_key = self.key[:]
        self.best_sc = NEG
        self.wstamp = bytearray(self.n if self.n else 1)
        self.wgen = 0
        self.aff = []
        self.pairs = [(i, j) for i in range(26) for j in range(i + 1, 26) if used[i] or used[j]]
        if not self.pairs:
            self.pairs = [(0, 1)]
        self.reset(list(range(26)))

    def current_score(self):
        return self.dict_total

    def _wscore(self, w):
        node = self.trie
        key = self.key
        for c in w:
            node = node.get(key[c])
            if node is None:
                return 0
        if END in node:
            L = len(w)
            return L * L * L
        return 0

    def reset(self, key):
        self.key = key[:]
        total = 0
        ws = self.word_sc
        for i, w in enumerate(self.words):
            sc = self._wscore(w)
            ws[i] = sc
            total += sc
        self.dict_total = total
        if total > self.best_sc:
            self.best_sc = total
            self.best_key = self.key[:]
        return total

    def coverage(self):
        matched = 0
        total = 0
        for w, sc in zip(self.words, self.word_sc):
            L = len(w)
            total += L
            if sc:
                matched += L
        if total <= 0:
            return 0.0
        return matched / total

    def swap(self, a, b):
        if a == b:
            return self.dict_total
        key = self.key
        key[a], key[b] = key[b], key[a]
        self.wgen += 1
        if self.wgen >= 256:
            self.wstamp = bytearray(self.n if self.n else 1)
            self.wgen = 1
        g = self.wgen
        st = self.wstamp
        aff = self.aff
        aff.clear()
        for c in (a, b):
            for wi in self.by[c]:
                if st[wi] != g:
                    st[wi] = g
                    aff.append(wi)
        total = self.dict_total
        wsc = self.word_sc
        words = self.words
        for wi in aff:
            new_sc = self._wscore(words[wi])
            total += new_sc - wsc[wi]
            wsc[wi] = new_sc
        self.dict_total = total
        if total > self.best_sc:
            self.best_sc = total
            self.best_key = key[:]
        return total


class QuadState:
    def __init__(self, ci, quad):
        self.ci = ci
        self.q = quad
        self.n = len(ci)
        self.pos = [[] for _ in range(26)]
        for i, c in enumerate(ci):
            self.pos[c].append(i)
        self.used = [bool(self.pos[c]) for c in range(26)]
        self.plain = [0] * self.n
        self.key = list(range(26))
        self.score = 0
        self.best_key = self.key[:]
        self.best_sc = NEG
        self.stamp = bytearray(max(self.n - 3, 1))
        self.gen = 0
        self.aff = []
        self.ops = 0
        self.pairs = [(i, j) for i in range(26) for j in range(i + 1, 26) if self.used[i] or self.used[j]]
        if not self.pairs:
            self.pairs = [(0, 1)]
        self.reset(list(range(26)))

    def current_score(self):
        return self.score

    def _full(self):
        n = self.n
        if n < 4:
            return 0
        p = self.plain
        q = self.q
        s = 0
        i0 = p[0]
        i1 = p[1]
        i2 = p[2]
        for t in range(3, n):
            i3 = p[t]
            s += q[((i0 * 26 + i1) * 26 + i2) * 26 + i3]
            i0, i1, i2 = i1, i2, i3
        return s

    def reset(self, key):
        self.key = key[:]
        k = self.key
        ci = self.ci
        plain = self.plain
        for i, c in enumerate(ci):
            plain[i] = k[c]
        self.score = self._full()
        if self.score > self.best_sc:
            self.best_sc = self.score
            self.best_key = self.key[:]
        self.ops = 0
        return self.score

    def swap(self, a, b):
        if a == b:
            return self.score
        n = self.n
        q = self.q
        plain = self.plain
        self.gen += 1
        if self.gen >= 256:
            self.stamp = bytearray(max(n - 3, 1))
            self.gen = 1
        g = self.gen
        stamp = self.stamp
        aff = self.aff
        aff.clear()
        old = 0
        if n >= 4:
            max_s = n - 3
            for c in (a, b):
                for p in self.pos[c]:
                    lo = p - 3
                    if lo < 0:
                        lo = 0
                    hi = p + 1
                    if hi > max_s:
                        hi = max_s
                    for s in range(lo, hi):
                        if stamp[s] != g:
                            stamp[s] = g
                            aff.append(s)
            for s in aff:
                old += q[((plain[s] * 26 + plain[s + 1]) * 26 + plain[s + 2]) * 26 + plain[s + 3]]
        self.key[a], self.key[b] = self.key[b], self.key[a]
        na = self.key[a]
        nb = self.key[b]
        for p in self.pos[a]:
            plain[p] = na
        for p in self.pos[b]:
            plain[p] = nb
        if n >= 4:
            new = 0
            for s in aff:
                new += q[((plain[s] * 26 + plain[s + 1]) * 26 + plain[s + 2]) * 26 + plain[s + 3]]
            self.score = self.score - old + new
        self.ops += 1
        if self.ops >= 4000:
            self.ops = 0
            self.score = self._full()
        if self.score > self.best_sc:
            self.best_sc = self.score
            self.best_key = self.key[:]
        return self.score


def climb(state, deadline):
    pairs = state.pairs
    tick = 0
    while time.perf_counter() < deadline:
        random.shuffle(pairs)
        improved = False
        for a, b in pairs:
            tick += 1
            if tick >= 20:
                tick = 0
                if time.perf_counter() >= deadline:
                    break
            before = state.current_score()
            state.swap(a, b)
            if state.current_score() <= before:
                state.swap(a, b)
            else:
                improved = True
        if not improved:
            break
    return state.current_score()


def sa(state, deadline, T0, T1, used=None):
    t0 = time.perf_counter()
    span = deadline - t0
    if span <= 0.02:
        return
    cur = state.current_score()
    if T0 < T1:
        T0, T1 = T1, T0
    if T0 <= 0:
        T0 = 1.0
    if T1 <= 0:
        T1 = 0.01
    ratio = T1 / T0
    while True:
        now = time.perf_counter()
        if now >= deadline:
            break
        prog = (now - t0) / span
        if prog > 1.0:
            prog = 1.0
        T = T0 * (ratio ** prog)
        a = random.randrange(26)
        b = random.randrange(26)
        if a == b:
            continue
        if used is not None and not used[a] and not used[b]:
            continue
        before = cur
        state.swap(a, b)
        new = state.current_score()
        delta = new - before
        if delta >= 0 or (T > 1e-9 and random.random() < math.exp(delta / T)):
            cur = new
        else:
            state.swap(a, b)
            cur = state.current_score()


def calibrate_T(state, samples=24):
    base = state.current_score()
    deltas = []
    key = state.key
    for _ in range(samples):
        a = random.randrange(26)
        b = random.randrange(26)
        if a == b:
            continue
        state.swap(a, b)
        deltas.append(abs(state.current_score() - base))
        state.swap(a, b)
    if not deltas:
        return 80.0
    deltas.sort()
    med = deltas[len(deltas) // 2]
    if med < 1:
        med = 60.0
    return float(med)


def trigram_score(words_idx, key, tri):
    if len(tri) < N3:
        return 0
    s = 0
    prev2 = -1
    prev1 = SPACE
    first = True
    for w in words_idx:
        if not first:
            cur = SPACE
            if prev2 >= 0:
                s += tri[(prev2 * 27 + prev1) * 27 + cur]
            prev2, prev1 = prev1, cur
        first = False
        for c in w:
            cur = key[c]
            if prev2 >= 0:
                s += tri[(prev2 * 27 + prev1) * 27 + cur]
            prev2, prev1 = prev1, cur
    if prev2 >= 0:
        s += tri[(prev2 * 27 + prev1) * 27 + SPACE]
    return s


def polish_spaced(words_idx, key, trie, tri, cov, deadline):
    key = key[:]
    if not trie or time.perf_counter() >= deadline:
        return key
    min_len = 2 if cov >= 0.90 else 5
    frozen = [False] * 26
    for w in words_idx:
        if len(w) < min_len:
            continue
        node = trie
        ok = True
        for c in w:
            node = node.get(key[c])
            if node is None:
                ok = False
                break
        if ok and END in node:
            for c in w:
                frozen[c] = True
    free = [c for c in range(26) if not frozen[c]]
    if len(free) <= 1:
        return key
    pairs = [(free[i], free[j]) for i in range(len(free)) for j in range(i + 1, len(free))]
    if not pairs:
        return key
    cur = trigram_score(words_idx, key, tri)
    while time.perf_counter() < deadline:
        random.shuffle(pairs)
        improved = False
        for a, b in pairs:
            if time.perf_counter() >= deadline:
                break
            key[a], key[b] = key[b], key[a]
            sc = trigram_score(words_idx, key, tri)
            if sc > cur:
                cur = sc
                improved = True
            else:
                key[a], key[b] = key[b], key[a]
        if not improved:
            break
    return key


def dp_details(plain):
    n = len(plain)
    if n == 0 or not TRIE:
        return 0, 0, []
    dp = [NEG] * (n + 1)
    cov = [0] * (n + 1)
    how = [0] * (n + 1)
    dp[0] = 0
    root = TRIE
    for i in range(n):
        base = dp[i]
        if base < -10 ** 17:
            continue
        cb = cov[i]
        sc = base - 14
        if sc > dp[i + 1]:
            dp[i + 1] = sc
            cov[i + 1] = cb
            how[i + 1] = 0
        node = root
        j = i
        while j < n:
            node = node.get(plain[j])
            if node is None:
                break
            j += 1
            if END in node:
                L = j - i
                val = base + L * L * L
                nc = cb + L
                if val > dp[j] or (val == dp[j] and nc > cov[j]):
                    dp[j] = val
                    cov[j] = nc
                    how[j] = L
    return dp[n], cov[n], how


def eval_key_dp(ci, key):
    plain = [key[c] for c in ci]
    sc, covered, how = dp_details(plain)
    n = len(ci)
    frac = (covered / n) if n else 0.0
    return sc, frac, how, plain


def polish_unspaced(ci, key, cov_hint, deadline):
    key = ensure_perm(key)
    if time.perf_counter() >= deadline or not TRIE or not ci:
        return key
    sc, frac, how, plain = eval_key_dp(ci, key)
    n = len(ci)
    min_len = 5 if frac >= 0.62 else 7
    frozen = [False] * 26
    i = n
    guard = 0
    while i > 0 and guard < n + 2:
        guard += 1
        L = how[i] if i < len(how) else 0
        if L <= 0:
            i -= 1
            continue
        if L >= min_len:
            for p in range(i - L, i):
                frozen[ci[p]] = True
        i -= L
    free = [c for c in range(26) if not frozen[c]]
    if len(free) <= 1:
        # still allow a short full climb if coverage is mediocre and time remains
        if frac < 0.98 and deadline - time.perf_counter() > 0.4:
            return _dp_climb_all(ci, key, deadline)
        return key

    def score_of(k):
        s, _f, _h, _p = eval_key_dp(ci, k)
        return s

    pairs = [(free[a], free[b]) for a in range(len(free)) for b in range(a + 1, len(free))]
    cur = sc
    sweeps = 0
    while time.perf_counter() < deadline and sweeps < 6:
        random.shuffle(pairs)
        improved = False
        tick = 0
        for a, b in pairs:
            tick += 1
            if tick >= 8 and time.perf_counter() >= deadline:
                break
            key[a], key[b] = key[b], key[a]
            ns = score_of(key)
            if ns > cur:
                cur = ns
                improved = True
            else:
                key[a], key[b] = key[b], key[a]
        sweeps += 1
        if not improved:
            break
    if frac < 0.93 and deadline - time.perf_counter() > 0.8:
        key = _dp_climb_all(ci, key, deadline)
    return key


def _dp_climb_all(ci, key, deadline):
    key = key[:]
    cur, _f, _h, _p = eval_key_dp(ci, key)
    pairs = [(i, j) for i in range(26) for j in range(i + 1, 26)]
    while time.perf_counter() < deadline:
        random.shuffle(pairs)
        improved = False
        tick = 0
        for a, b in pairs:
            tick += 1
            if tick >= 6 and time.perf_counter() >= deadline:
                break
            key[a], key[b] = key[b], key[a]
            ns, _f2, _h2, _p2 = eval_key_dp(ci, key)
            if ns > cur:
                cur = ns
                improved = True
            else:
                key[a], key[b] = key[b], key[a]
        if not improved:
            break
    return key


def anchor_key(ct, counts, deadline):
    if not PATTERN_INDEX or time.perf_counter() >= deadline:
        return None
    n = len(ct)
    if n < 12:
        return None
    best = {}
    # longer, rarer patterns first; collect unique segments
    for L in (14, 13, 12, 11, 10, 9, 8, 7):
        if time.perf_counter() >= deadline:
            break
        if n < L:
            continue
        limit = n - L + 1
        step = 1 if n <= 700 else 1
        i = 0
        while i < limit:
            if (i & 63) == 0 and time.perf_counter() >= deadline:
                break
            seg = ct[i:i + L]
            prev = best.get(seg)
            if prev is not None:
                prev[0] += 1
                i += step
                continue
            raw = PATTERN_INDEX.get(pat_tuple(seg))
            if raw:
                nc = len(raw)
                if 1 <= nc <= (6 if L >= 10 else 4):
                    best[seg] = [1, L, raw]
            i += step
    if not best:
        return None
    anchors = []
    for seg, (rep, L, raw) in best.items():
        anchors.append((len(raw), -L, -rep, seg, raw))
    anchors.sort()
    anchors = anchors[:12]
    items = []
    for _nc, _L, _rep, seg, raw in anchors:
        cidx = tuple(ord(ch) - 65 for ch in seg)
        cands = [tuple(ord(ch) - 97 for ch in pw) for pw in raw[:8]]
        items.append((cidx, cands))
    if not items:
        return None
    c2p = [-1] * 26
    p2c = [-1] * 26
    best_partial = None
    best_assigned = -1
    nodes = [0]

    def consistent(cidx, cand):
        for a, b in zip(cidx, cand):
            if c2p[a] != -1 and c2p[a] != b:
                return False
            if p2c[b] != -1 and p2c[b] != a:
                return False
        return True

    def assign(cidx, cand):
        added = []
        for a, b in zip(cidx, cand):
            if c2p[a] == -1:
                c2p[a] = b
                p2c[b] = a
                added.append(a)
        return added

    def undo(added):
        for a in reversed(added):
            b = c2p[a]
            c2p[a] = -1
            if b >= 0:
                p2c[b] = -1

    def bt(ai, assigned_letters):
        if time.perf_counter() >= deadline or nodes[0] > 20000:
            return True
        nodes[0] += 1
        if assigned_letters > best_assigned:
            # record
            nonlocal best_partial, best_assigned
            best_assigned = assigned_letters
            best_partial = c2p[:]
        if ai >= len(items):
            return False
        cidx, cands = items[ai]
        progressed = False
        for cand in cands:
            if consistent(cidx, cand):
                ad = assign(cidx, cand)
                stop = bt(ai + 1, sum(1 for x in c2p if x >= 0))
                undo(ad)
                progressed = True
                if stop:
                    return True
        # skip false alignment
        return bt(ai + 1, assigned_letters)

    try:
        bt(0, 0)
    except Exception:
        return None
    if best_partial is None or best_assigned < 5:
        return None
    return complete_key(best_partial, counts)


def crib_inits(ci, base):
    n = len(ci)
    if n < 3:
        return []
    cnt = Counter()
    for i in range(n - 2):
        a, b, c = ci[i], ci[i + 1], ci[i + 2]
        if a != b and b != c and a != c:
            cnt[(a, b, c)] += 1
    top = [t for t, _ in cnt.most_common(4)]
    out = []
    seen = set()
    for tri in top:
        for crib in CRIBS[:10]:
            if len(set(crib)) < 3:
                continue
            k = apply_mapping(base, tri, crib)
            tup = tuple(k)
            if tup not in seen:
                seen.add(tup)
                out.append(k)
    return out


def solve_spaced(ct, deadline):
    counts = letter_counts(ct)
    fk = freq_key(counts)
    if not ct or not TRIE:
        return key_str(ensure_perm(fk))
    words = [w for w in ct.split(" ") if w]
    if not words:
        return key_str(ensure_perm(fk))
    state = SpacedState(words, TRIE)
    words_idx = state.words

    best_key = fk[:]
    state.reset(best_key)
    best_sc = state.dict_total
    best_cov = state.coverage()
    if state.best_sc > best_sc:
        best_sc = state.best_sc
        best_key = state.best_key[:]

    def adopt_state():
        nonlocal best_key, best_sc, best_cov
        if state.best_sc > best_sc:
            best_sc = state.best_sc
            best_key = state.best_key[:]
            state.reset(best_key)
            best_cov = state.coverage()
            return True
        return False

    def climb_from(key, dl):
        state.best_sc = NEG
        state.reset(key)
        climb(state, dl)
        return adopt_state()

    # fast inits
    t_csp = min(deadline - 0.3, time.perf_counter() + 0.35)
    partial = None
    if t_csp > time.perf_counter():
        try:
            partial = csp_solve(words, counts, t_csp)
        except Exception:
            partial = None
    inits = [fk]
    if partial:
        inits.append(ensure_perm(partial))
    inits.append(perturb(fk[:], 4))

    for init in inits:
        if time.perf_counter() >= deadline - 0.15:
            break
        climb_from(init, deadline)
        if best_cov >= 0.995:
            break

    if best_cov < 0.97 and time.perf_counter() < deadline - 1.0:
        try:
            deep = csp_solve(words, counts, min(deadline - 0.4, time.perf_counter() + 1.15))
        except Exception:
            deep = None
        if deep:
            climb_from(ensure_perm(deep), deadline)

    stable = 0
    restarts = 0
    while time.perf_counter() < deadline - 0.2:
        if best_cov >= 0.995:
            break
        if best_cov >= 0.96 and stable >= 1:
            break
        if best_cov >= 0.90 and stable >= 2:
            break
        if stable >= 3 and best_cov >= 0.72:
            break
        if restarts >= 8 and stable >= 2:
            break
        restarts += 1
        slice_end = min(deadline - 0.15, time.perf_counter() + (1.1 if best_cov < 0.8 else 0.7))
        if random.random() < 0.55 and best_key is not None:
            start = best_key[:]
            perturb(start, random.randint(2, 5))
        elif random.random() < 0.5:
            start = fk[:]
            perturb(start, random.randint(2, 7))
        else:
            start = random_perm()
        state.best_sc = NEG
        state.reset(start)
        sa(state, slice_end, 140.0, 0.6, state.used)
        state.reset(state.best_key)
        climb(state, slice_end)
        if adopt_state():
            stable = 0
        else:
            stable += 1

    state.reset(best_key)
    # refresh coverage at the chosen key
    best_cov = state.coverage()
    polished = polish_spaced(words_idx, state.key[:], TRIE, TRI, best_cov, deadline)
    return key_str(ensure_perm(polished))


def solve_unspaced(ct, deadline):
    counts = letter_counts(ct)
    fk = freq_key(counts)
    ci = bytes(ord(ch) - 65 for ch in ct if "A" <= ch <= "Z")
    if not ci:
        return key_str(ensure_perm(fk))
    if len(QUAD) < N4 or not TRIE:
        return key_str(ensure_perm(fk))

    inits = [fk[:]]
    try:
        ak = anchor_key(ct, counts, min(deadline - 0.4, time.perf_counter() + 0.55))
        if ak:
            inits.append(ensure_perm(ak))
    except Exception:
        pass
    try:
        inits.extend(crib_inits(ci, fk)[:12])
    except Exception:
        pass
    inits.append(perturb(fk[:], 3))
    inits.append(random_perm())

    state = QuadState(ci, QUAD)
    # rank inits by raw quadgram score
    scored = []
    for init in inits:
        state.best_sc = NEG
        sc = state.reset(ensure_perm(init))
        scored.append((sc, ensure_perm(init)))
    scored.sort(key=lambda x: -x[0])
    # unique
    uniq_inits = []
    seen = set()
    for _sc, k in scored:
        t = tuple(k)
        if t not in seen:
            seen.add(t)
            uniq_inits.append(k)
    uniq_inits = uniq_inits[:8]

    best_key = fk[:]
    best_dp = NEG
    best_frac = 0.0

    def consider(key):
        nonlocal best_key, best_dp, best_frac
        key = ensure_perm(key)
        sc, frac, _how, _plain = eval_key_dp(ci, key)
        if sc > best_dp:
            best_dp = sc
            best_frac = frac
            best_key = key[:]
            return True
        return False

    # quick climb from the best few inits, track DP quality not just quadgrams
    for init in uniq_inits[:4]:
        if time.perf_counter() >= deadline - 0.3:
            break
        state.best_sc = NEG
        state.reset(init)
        climb(state, min(deadline - 0.2, time.perf_counter() + 0.45))
        consider(state.best_key)
        if best_frac >= 0.985:
            break

    stable = 0
    restarts = 0
    while time.perf_counter() < deadline - (0.35 if best_frac >= 0.97 else 1.6):
        if best_frac >= 0.99:
            break
        if best_frac >= 0.96 and stable >= 1:
            break
        if best_frac >= 0.90 and stable >= 2:
            break
        if stable >= 3 and restarts >= 3 and best_frac >= 0.8:
            break
        restarts += 1
        reserve = 0.35 if best_frac >= 0.97 else 1.6
        slice_end = min(deadline - reserve, time.perf_counter() + (1.6 if best_frac < 0.85 else 0.9))
        if slice_end <= time.perf_counter() + 0.05:
            break
        r = random.random()
        if r < 0.4 and best_key is not None:
            start = best_key[:]
            perturb(start, random.randint(2, 4))
        elif r < 0.7:
            start = uniq_inits[restarts % len(uniq_inits)][:]
            perturb(start, random.randint(1, 3))
        elif r < 0.85:
            start = fk[:]
            perturb(start, random.randint(2, 6))
        else:
            start = random_perm()
        state.best_sc = NEG
        state.reset(ensure_perm(start))
        # calibrate on this basin
        T = calibrate_T(state)
        sa(state, slice_end, max(30.0, T * 2.5), max(0.4, T * 0.01), state.used)
        state.reset(state.best_key)
        climb(state, slice_end)
        if consider(state.best_key):
            stable = 0
        else:
            stable += 1

    polished = polish_unspaced(ci, best_key, best_frac, deadline)
    # if polish time remains and result is weak, one more dp climb is inside polish
    sc, frac, _h, _p = eval_key_dp(ci, polished)
    if sc < best_dp and best_frac > frac + 0.02:
        # polish hurt segmentation; keep previous and do a short frozen polish only if time
        polished = best_key
    return key_str(ensure_perm(polished))


class Reader:
    def __init__(self, sock):
        self.sock = sock
        self.buf = bytearray()

    def readline(self):
        buf = self.buf
        while True:
            nl = buf.find(b"\n")
            if nl >= 0:
                line = bytes(buf[:nl])
                del buf[: nl + 1]
                try:
                    return line.decode("ascii")
                except UnicodeDecodeError:
                    return ""
            try:
                chunk = self.sock.recv(65536)
            except OSError:
                return None
            if not chunk:
                if buf:
                    line = bytes(buf)
                    buf.clear()
                    try:
                        return line.decode("ascii")
                    except UnicodeDecodeError:
                        return ""
                return None
            buf.extend(chunk)


def connect_server():
    deadline = time.perf_counter() + 6.0
    last_err = None
    while time.perf_counter() < deadline:
        for host in ("127.0.0.1", "localhost"):
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.connect((host, 7474))
                return sock
            except OSError as e:
                last_err = e
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass
        time.sleep(0.02)
    raise OSError("connect failed: %s" % (last_err,))


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    try:
        name_line = (name + "\n").encode("ascii")
    except UnicodeEncodeError:
        sys.exit(1)
    try:
        sock = connect_server()
    except OSError:
        sys.exit(1)
    try:
        sock.sendall(name_line)
    except OSError:
        sys.exit(1)
    threading.Thread(target=precompute, daemon=True).start()
    reader = Reader(sock)
    while True:
        line = reader.readline()
        if line is None or line == "TOURNAMENT_END":
            break
        if not line.startswith("ROUND "):
            continue
        t_recv = time.perf_counter()
        rnd = None
        try:
            parts = line.split(" ")
            rnd = int(parts[1])
            mode = parts[2]
            cline = reader.readline()
            if cline is None:
                break
            cipher = cline[7:] if cline.startswith("CIPHER ") else ""
            READY.wait()
            deadline = t_recv + 13.6
            ks = None
            try:
                if cipher and time.perf_counter() < deadline - 0.05:
                    if mode == "UNSPACED":
                        ks = solve_unspaced(cipher, deadline)
                    else:
                        ks = solve_spaced(cipher, deadline)
            except Exception:
                ks = None
            if not ks or len(ks) != 26 or any(c < "a" or c > "z" for c in ks):
                ks = key_str(ensure_perm(freq_key(letter_counts(cipher))))
            sock.sendall(("KEY %d %s\n" % (rnd, ks)).encode("ascii"))
        except Exception:
            if rnd is not None:
                try:
                    fb = key_str(freq_key([1] * 26))
                    sock.sendall(("KEY %d %s\n" % (rnd, fb)).encode("ascii"))
                except Exception:
                    break
            else:
                break
    try:
        sock.close()
    except OSError:
        pass


if __name__ == "__main__":
    main()
