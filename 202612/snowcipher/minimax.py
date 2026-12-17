# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
# bot author: Claude Sonnet 4.5
import os
import sys
import socket
import threading
import time
import random
import math
from operator import mul, add, getitem, itemgetter
from itertools import repeat
from collections import Counter

sys.setrecursionlimit(40000)

HOST = 'localhost'
PORT = 7474

ENG_ORDER = "etaoinshrdlcumwfgypbvkjxqz"
ENG_RANK = [ord(ENG_ORDER[i]) - 97 for i in range(26)]
ENG_POS = [ENG_ORDER.index(chr(97 + i)) for i in range(26)]

SPACED_W = 10.0
UNSPACED_W = 2.0

WSC = [0.0] * 26
for _L in range(1, 26):
    WSC[_L] = 1.5 if _L == 1 else float(_L * _L)

TRANS = bytearray(256)
for _i in range(26):
    TRANS[97 + _i] = _i
    TRANS[65 + _i] = _i
TRANS[32] = 26
TRANS = bytes(TRANS)

COMMON_WORDS = """
a able about above across act action actually add after again against age ago agree
ahead air all allow almost alone along already also although always am among an and
another answer any anybody anyone anything anywhere appear apply approach area argue
arm around arrive art as ask at attention authority available away
back bad base be became because become bed before began begin behind being believe
below best better between big bit black blood blue board body book both boy break
bring brother build building business but buy by
call came can cannot car care carry case catch cause center century certain certainly
chair chance change character charge check child children choice choose church city
class clear clearly close cold come common community company complete computer concern
condition consider continue control cost could country course court cover create cup
current cut
dark data daughter day dead deal death decide decision deep degree describe design
desk detail develop did die difference different difficult dinner direction director
do doctor does dog done door down draw dream drive drop drug during
each early east easy eat economy edge education effect effort eight either else end
enough enter even evening event ever every everybody everyone everything everywhere
exactly example expect experience explain eye
face fact fail fall family far fast father fear feel feeling few field fight figure
fill final finally find fine finish fire first five floor follow food foot for force
foreign forget form former forward four free friend from front full fund future
game garden gas gave general get girl give glass go going gone good got government
great green ground group grow growth gun guy
had hair half hand happen happy hard has have he head health hear heart heavy help
her here herself high him himself his history hold home hope hospital hot hotel hour
house how however huge human hundred husband
i idea if important in include increase information inside instead interest into is
it its itself
job join just
keep kept key kid kind kitchen knew know knowledge
land language large last late later laugh law lawyer lay lead leader learn least
leave left less let letter life light like likely line list little live local long
look lose loss lot love low
made make man many market matter may maybe me mean meet member men might million
mind minute miss moment money month more morning most mother move much music must my
myself
name nation near need never new news next night no nobody none nor not nothing now
number
of off offer office often oil old on once one only open or order other others our out
outside over own
page paper parent part party pass past pay people per perhaps person picture piece
place plan plant play point police policy political poor popular population position
possible power present president press pressure pretty private probably problem
process produce product program project public pull purpose push put
question quickly quite
race raise rate rather reach read ready real really reason receive recent record red
reduce remain remember report result return rich right rise risk road rock role room
rule run
said same saw say school science sea search second see seem seen self send sense set
several shall she short should show side sign simple since single sister sit
situation six size small so social society some somebody somehow someone something
sometimes somewhere soon sort sound south space speak special spend sport spring staff
stage stand standard start state stay step still stop story street strong student
study such suddenly summer support sure system
table take talk tax teach teacher team tell ten than thank that the their them
themselves then there these they thing think third this those though thought three
through time to today together too top total toward town trade training travel treat
tree trial trouble true try turn two
under understand until up upon us use used usually
very visit voice vote
wait walk wall want war watch water way we week well went were west what whatever
when where whether which while white who whole whom whose why wide wife will win wind
window wish with within without woman wonder word work world would write wrong
year yes yet you young your yourself
""".split()


class Model(object):
    def __init__(self):
        self.words = []
        self.wordset = set()
        self.common = set()
        self.by_pat = {}
        self.A_sp = None
        self.A_un = None
        self.maxlen = 14
        self.segset = set()
        self.prefixes = set()


MODEL = Model()
MODEL_EVENT = threading.Event()
SEG_EVENT = threading.Event()


def _find_dict():
    cands = ['dictionary.txt']
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        cands.append(os.path.join(here, 'dictionary.txt'))
    except Exception:
        pass
    for p in cands:
        try:
            if os.path.exists(p):
                return p
        except Exception:
            pass
    return None


def count_quads(data):
    lst = list(data)
    n = len(lst)
    if n < 4:
        return Counter()
    a0 = lst[0:n - 3]
    a1 = lst[1:n - 2]
    a2 = lst[2:n - 1]
    a3 = lst[3:n]
    it = map(add,
             map(add, map(mul, a0, repeat(19683)), map(mul, a1, repeat(729))),
             map(add, map(mul, a2, repeat(27)), a3))
    return Counter(it)


def build_table(counter, alpha=0.15):
    total = sum(counter.values())
    V = 27 ** 4
    denom = total + alpha * V
    floor = math.log(alpha / denom)
    A = [[floor] * 729 for _ in range(729)]
    for idx, c in counter.items():
        A[idx // 729][idx % 729] = math.log((c + alpha) / denom)
    return A


def build_model():
    global MODEL
    m = Model()
    MODEL = m
    try:
        path = _find_dict()
        words = []
        if path:
            with open(path, 'r', encoding='ascii', errors='ignore') as f:
                for line in f:
                    w = line.strip()
                    if w and w.isalpha() and w.islower():
                        words.append(w)
        if len(words) < 200:
            words = list(COMMON_WORDS)
        m.words = words
        m.wordset = set(words)
        m.common = set(w for w in COMMON_WORDS if w in m.wordset)

        by_pat = {}
        for w in words:
            wb = w.encode('ascii')
            pat = bytes(map(wb.index, wb))
            lst = by_pat.get(pat)
            if lst is None:
                by_pat[pat] = [w]
            else:
                lst.append(w)
        m.by_pat = by_pat

        rng = random.Random(20240607)
        cw = [w for w in COMMON_WORDS if w in m.wordset]
        corpus = cw * 150
        if len(words) > 50000:
            corpus = corpus + rng.sample(words, 50000)
        else:
            corpus = corpus + list(words)
        rng.shuffle(corpus)
        big_sp = (' ' + ' '.join(corpus) + ' ').encode('ascii')
        big_un = ''.join(corpus).encode('ascii')
        m.A_sp = build_table(count_quads(big_sp.translate(TRANS)))
        m.A_un = build_table(count_quads(big_un.translate(TRANS)))
    except Exception:
        pass
    finally:
        MODEL_EVENT.set()

    try:
        words = m.words
        MAXLEN = 14
        m.maxlen = MAXLEN
        bylen = [[] for _ in range(MAXLEN + 1)]
        for w in words:
            L = len(w)
            if 1 <= L <= MAXLEN:
                bylen[L].append(w)
        segset = set()
        for L in range(1, MAXLEN + 1):
            segset.update(bylen[L])
        m.segset = segset
        prefixes = set()
        for L in range(1, MAXLEN + 1):
            for ln in range(L, MAXLEN + 1):
                lst = bylen[ln]
                if lst:
                    prefixes.update(map(itemgetter(slice(0, L)), lst))
        m.prefixes = prefixes
    except Exception:
        pass
    finally:
        SEG_EVENT.set()


class Problem(object):
    def __init__(self, cipher, mode, m):
        self.mode = mode
        self.m = m
        text = cipher.encode('ascii')
        self.text = text
        codes = [26 if b == 32 else b - 65 for b in text]
        self.codes = codes
        n = len(codes)
        self.n = n
        self.bc = [codes[i] * 27 + codes[i + 1] for i in range(n - 1)]
        self.bc2 = self.bc[2:]
        self.A = m.A_sp if mode == 'SPACED' else m.A_un
        counts = [0] * 26
        for c in codes:
            if c < 26:
                counts[c] += 1
        self.counts = counts
        self.occ = [c for c in range(26) if counts[c] > 0]
        if mode == 'SPACED':
            ws = cipher.split(' ')
            self.wordbytes = [w.encode('ascii') for w in ws]
            self.wordlens = [len(w) for w in ws]
            self.cb = None
        else:
            self.wordbytes = None
            self.wordlens = None
            self.cb = text


class QScorer(object):
    def __init__(self, prob):
        self.prob = prob
        self.k1 = None
        self.k2 = None
        self.AM = None
        self.tbl = None

    def set(self, k1):
        k1 = list(k1)
        self.k1 = k1
        A = self.prob.A
        k2 = [0] * 729
        AM = [None] * 729
        for x in range(729):
            v = k1[x // 27] * 27 + k1[x % 27]
            k2[x] = v
            AM[x] = A[v]
        self.k2 = k2
        self.AM = AM
        tbl = bytearray(256)
        for c in range(26):
            tbl[65 + c] = 97 + k1[c]
        self.tbl = tbl

    def swap(self, a, b):
        k1 = self.k1
        k1[a], k1[b] = k1[b], k1[a]
        tbl = self.tbl
        tbl[65 + a] = 97 + k1[a]
        tbl[65 + b] = 97 + k1[b]
        k2 = self.k2
        AM = self.AM
        A = self.prob.A
        for i in (a, b):
            ki = k1[i] * 27
            base = i * 27
            for j in range(27):
                v = ki + k1[j]
                k2[base + j] = v
                AM[base + j] = A[v]
                v2 = k1[j] * 27 + k1[i]
                k2[j * 27 + i] = v2
                AM[j * 27 + i] = A[v2]

    def score(self):
        return sum(map(getitem,
                       map(self.AM.__getitem__, self.prob.bc),
                       map(self.k2.__getitem__, self.prob.bc2)))


def key_string(k1):
    return ''.join(chr(97 + k1[c]) for c in range(26))


def fallback_key(cipher):
    counts = [0] * 26
    for ch in cipher:
        o = ord(ch)
        if 65 <= o <= 90:
            counts[o - 65] += 1
    order = sorted(range(26), key=lambda c: (-counts[c], c))
    k = [0] * 26
    for i, c in enumerate(order):
        k[c] = ENG_RANK[i]
    return ''.join(chr(97 + p) for p in k)


def freq_init(prob):
    counts = prob.counts
    order = sorted(range(26), key=lambda c: (-counts[c], c))
    k1 = [0] * 27
    for i, c in enumerate(order):
        k1[c] = ENG_RANK[i]
    k1[26] = 26
    return k1


def fill_unassigned(k, prob):
    k = list(k)
    used = set(k[c] for c in range(26) if k[c] != -1)
    avail = [p for p in range(26) if p not in used]
    avail.sort(key=lambda p: ENG_POS[p])
    un = [c for c in range(26) if k[c] == -1]
    un.sort(key=lambda c: (-prob.counts[c], c))
    for c, p in zip(un, avail):
        k[c] = p
    while len(k) < 27:
        k.append(26)
    k[26] = 26
    return k


def climb(prob, qs, scorefn, deadline, rng):
    best = scorefn()
    occset = set(prob.occ)
    pairs = [(i, j) for i in range(26) for j in range(i + 1, 26)
             if i in occset or j in occset]
    if not pairs:
        return best
    while True:
        improved = False
        rng.shuffle(pairs)
        for (a, b) in pairs:
            qs.swap(a, b)
            s = scorefn()
            if s > best + 1e-9:
                best = s
                improved = True
            else:
                qs.swap(a, b)
            if time.time() > deadline:
                return best
        if not improved:
            return best


def segscore(plain, prefixes, segset, maxlen):
    n = len(plain)
    dp = [-1e18] * (n + 1)
    cov = [0] * (n + 1)
    dp[0] = 0.0
    for i in range(n):
        base = dp[i]
        j = i
        lim = i + maxlen
        if lim > n:
            lim = n
        while j < lim:
            j += 1
            sub = plain[i:j]
            if sub not in prefixes:
                break
            if sub in segset:
                v = base + WSC[j - i]
                if v > dp[j]:
                    dp[j] = v
                    cov[j] = cov[i] + (j - i)
        v = base - 1.0
        if v > dp[i + 1]:
            dp[i + 1] = v
            cov[i + 1] = cov[i]
    return dp[n], cov[n]


def spaced_score(prob, m, qs):
    tbl = qs.tbl
    wordset = m.wordset
    ws = prob.wordbytes
    wl = prob.wordlens
    ds = 0
    for j in range(len(ws)):
        if ws[j].translate(tbl) in wordset:
            ds += wl[j]
    return qs.score() + SPACED_W * ds


def spaced_coverage(prob, m, tbl):
    wordset = m.wordset
    ws = prob.wordbytes
    wl = prob.wordlens
    tot = 0
    cov = 0
    for j in range(len(ws)):
        L = wl[j]
        tot += L
        if ws[j].translate(tbl) in wordset:
            cov += L
    return cov, tot


def csp_spaced(prob, m, deadline):
    wordbytes = prob.wordbytes
    wordlens = prob.wordlens
    by_pat = m.by_pat
    common = m.common
    items = []
    for j in range(len(wordbytes)):
        wb = wordbytes[j]
        L = wordlens[j]
        if L == 0:
            continue
        if L == 1:
            cands = ['a', 'i']
        else:
            pat = bytes(map(wb.index, wb))
            cands = by_pat.get(pat)
            if not cands:
                continue
            cands = sorted(cands, key=lambda w: (0 if w in common else 1, w))
            if len(cands) > 400:
                cands = cands[:400]
        items.append((wb, L, cands))
    if not items:
        return None
    items.sort(key=lambda it: (len(it[2]), -it[1]))
    n = len(items)
    cand_pairs = []
    cand_w = []
    for (wb, L, cands) in items:
        cl = [b - 65 for b in wb]
        plist = []
        wlist = []
        for cw in cands:
            cb = cw.encode('ascii')
            pairs = []
            seen = 0
            for jj in range(L):
                c = cl[jj]
                bit = 1 << c
                if seen & bit:
                    continue
                seen |= bit
                pairs.append((c, cb[jj] - 97))
            plist.append(pairs)
            wlist.append(L + (3 if cw in common else 0))
        cand_pairs.append(plist)
        cand_w.append(wlist)
    rem = [0.0] * (n + 1)
    for i in range(n - 1, -1, -1):
        rem[i] = rem[i + 1] + max(cand_w[i])

    k = [-1] * 26
    rev = [-1] * 26
    best = [-1e18]
    bestkey = [None]
    nodes = [0]
    stop = [False]

    def dfs(idx, score):
        if score > best[0]:
            best[0] = score
            bestkey[0] = k[:]
        if idx == n:
            return
        if score + rem[idx] <= best[0]:
            return
        nodes[0] += 1
        if (nodes[0] & 511) == 0 and time.time() > deadline:
            stop[0] = True
            return
        plist = cand_pairs[idx]
        wlist = cand_w[idx]
        for ci in range(len(plist)):
            pairs = plist[ci]
            ok = True
            for (c, p) in pairs:
                kc = k[c]
                if kc != -1:
                    if kc != p:
                        ok = False
                        break
                elif rev[p] != -1 and rev[p] != c:
                    ok = False
                    break
            if not ok:
                continue
            changed = []
            for (c, p) in pairs:
                if k[c] == -1:
                    k[c] = p
                    rev[p] = c
                    changed.append((c, p))
            dfs(idx + 1, score + wlist[ci])
            for (c, p) in changed:
                k[c] = -1
                rev[p] = -1
            if stop[0]:
                return
        dfs(idx + 1, score)

    try:
        dfs(0, 0.0)
    except RecursionError:
        pass
    return bestkey[0]


def solve_spaced(prob, m, t0):
    start = time.time()
    hard = t0 + 11.5
    k = None
    try:
        k = csp_spaced(prob, m, min(start + 1.6, hard))
    except Exception:
        k = None
    if k is None:
        k = freq_init(prob)
    else:
        k = fill_unassigned(k, prob)
    qs = QScorer(prob)
    qs.set(k)
    cov, tot = spaced_coverage(prob, m, qs.tbl)
    rng = random.Random(5)
    if cov >= tot:
        climb(prob, qs, lambda: spaced_score(prob, m, qs),
              min(start + 2.0, hard), rng)
        return key_string(qs.k1)
    deadline = min(start + 3.2, hard)
    best = climb(prob, qs, lambda: spaced_score(prob, m, qs), deadline, rng)
    bestk = qs.k1[:]
    occ = prob.occ
    while time.time() < deadline and len(occ) > 1:
        kk = bestk[:]
        for _ in range(rng.randint(2, 3)):
            a = rng.choice(occ)
            b = rng.choice(occ)
            if a != b:
                kk[a], kk[b] = kk[b], kk[a]
        qs.set(kk)
        s = climb(prob, qs, lambda: spaced_score(prob, m, qs), deadline, rng)
        if s > best:
            best = s
            bestk = qs.k1[:]
    return key_string(bestk)


def assign_from_votes(votes):
    k = [-1] * 26
    used = [False] * 26
    order = sorted(range(26), key=lambda c: -max(votes[c]))
    for c in order:
        bestp = -1
        bestv = -1.0
        for p in range(26):
            if not used[p] and votes[c][p] > bestv:
                bestv = votes[c][p]
                bestp = p
        if bestp < 0:
            for p in range(26):
                if not used[p]:
                    bestp = p
                    break
        k[c] = bestp
        used[bestp] = True
    improved = True
    while improved:
        improved = False
        for a in range(26):
            for b in range(a + 1, 26):
                cur = votes[a][k[a]] + votes[b][k[b]]
                new = votes[a][k[b]] + votes[b][k[a]]
                if new > cur + 1e-9:
                    k[a], k[b] = k[b], k[a]
                    improved = True
    k.append(26)
    return k


def vote_init(prob, m, deadline):
    cb = prob.cb
    n = prob.n
    votes = [[0.0] * 26 for _ in range(26)]
    by_pat = m.by_pat
    common = m.common
    for i in range(n):
        if (i & 31) == 0 and time.time() > deadline:
            return None
        lim = min(12, n - i)
        for L in range(4, lim + 1):
            sub = cb[i:i + L]
            pat = bytes(map(sub.index, sub))
            cands = by_pat.get(pat)
            if not cands:
                continue
            if len(cands) > 12:
                cands = [w for w in cands if w in common]
                if not cands:
                    continue
                if len(cands) > 12:
                    cands = cands[:12]
            wgt = (L * L) / float(len(cands))
            for w in cands:
                for j in range(L):
                    votes[sub[j] - 65][ord(w[j]) - 97] += wgt
    return assign_from_votes(votes)


def full_score(prob, m, qs):
    plain = prob.cb.translate(qs.tbl)
    ss, cov = segscore(plain, m.prefixes, m.segset, m.maxlen)
    q = qs.score()
    return q + UNSPACED_W * ss, q, cov


def climb_combined(prob, qs, m, deadline, bestfull, bestq, rng):
    occset = set(prob.occ)
    pairs = [(i, j) for i in range(26) for j in range(i + 1, 26)
             if i in occset or j in occset]
    if not pairs:
        return bestfull, bestq
    margin = max(5.0, 0.03 * prob.n)
    while True:
        improved = False
        rng.shuffle(pairs)
        for (a, b) in pairs:
            qs.swap(a, b)
            q = qs.score()
            accepted = False
            if q > bestq - margin:
                plain = prob.cb.translate(qs.tbl)
                ss, cov = segscore(plain, m.prefixes, m.segset, m.maxlen)
                f = q + UNSPACED_W * ss
                if f > bestfull + 1e-9:
                    bestfull = f
                    bestq = q
                    improved = True
                    accepted = True
            if not accepted:
                qs.swap(a, b)
            if time.time() > deadline:
                return bestfull, bestq
        if not improved:
            return bestfull, bestq


def solve_unspaced(prob, m, t0):
    start = time.time()
    hard = t0 + 11.5
    p1 = min(start + 3.2, hard)
    p2 = min(start + 7.5, hard)
    rng = random.Random(12345)

    starts = [freq_init(prob)]
    try:
        v = vote_init(prob, m, min(start + 0.7, hard))
        if v is not None:
            starts.append(v)
    except Exception:
        pass

    qs = QScorer(prob)
    bestk = None
    bests = -1e18
    for k in starts:
        qs.set(k)
        s = climb(prob, qs, qs.score, p1, rng)
        if s > bests:
            bests = s
            bestk = qs.k1[:]
        if time.time() > p1:
            break
    if bestk is None:
        bestk = freq_init(prob)

    occ = prob.occ
    while time.time() < p1 and len(occ) > 1:
        k = bestk[:]
        for _ in range(rng.randint(2, 4)):
            a = rng.choice(occ)
            b = rng.choice(occ)
            if a != b:
                k[a], k[b] = k[b], k[a]
        qs.set(k)
        s = climb(prob, qs, qs.score, p1, rng)
        if s > bests:
            bests = s
            bestk = qs.k1[:]

    qs.set(bestk)
    if not SEG_EVENT.is_set():
        SEG_EVENT.wait(max(0.0, min(t0 + 8.5, hard) - time.time()))
    if not SEG_EVENT.is_set() or not m.prefixes:
        return key_string(qs.k1)

    bestfull, bestq, cov = full_score(prob, m, qs)
    bestk = qs.k1[:]
    if cov >= prob.n:
        return key_string(bestk)
    bestfull, bestq = climb_combined(prob, qs, m, p2, bestfull, bestq, rng)
    bestk = qs.k1[:]
    while time.time() < p2 and len(occ) > 1:
        k = bestk[:]
        for _ in range(rng.randint(2, 3)):
            a = rng.choice(occ)
            b = rng.choice(occ)
            if a != b:
                k[a], k[b] = k[b], k[a]
        qs.set(k)
        f, q, c = full_score(prob, m, qs)
        f, q = climb_combined(prob, qs, m, p2, f, q, rng)
        if f > bestfull:
            bestfull = f
            bestq = q
            bestk = qs.k1[:]
    return key_string(bestk)


def solve(cipher, mode, t0):
    MODEL_EVENT.wait()
    m = MODEL
    if m.A_sp is None or m.A_un is None:
        return fallback_key(cipher)
    if mode != 'SPACED':
        mode = 'UNSPACED'
    prob = Problem(cipher, mode, m)
    if prob.n < 4:
        return fallback_key(cipher)
    if mode == 'SPACED':
        return solve_spaced(prob, m, t0)
    return solve_unspaced(prob, m, t0)


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection((HOST, PORT))
    except OSError:
        sys.exit(1)
    try:
        sock.sendall((name + '\n').encode('ascii'))
    except OSError:
        sys.exit(1)

    th = threading.Thread(target=build_model, daemon=True)
    th.start()

    rfile = sock.makefile('rb')
    while True:
        try:
            raw = rfile.readline()
        except OSError:
            break
        if not raw:
            break
        line = raw.decode('ascii', 'replace').rstrip('\r\n')
        if line.startswith('ROUND '):
            t0 = time.time()
            parts = line.split(' ')
            if len(parts) < 4:
                continue
            rnum = parts[1]
            mode = parts[2]
            try:
                raw2 = rfile.readline()
            except OSError:
                break
            if not raw2:
                break
            cline = raw2.decode('ascii', 'replace').rstrip('\r\n')
            if not cline.startswith('CIPHER '):
                continue
            cipher = cline[7:]
            try:
                key = solve(cipher, mode, t0)
            except Exception:
                key = fallback_key(cipher)
            if not key or len(key) != 26 or not key.isalpha() or not key.islower():
                key = fallback_key(cipher)
            try:
                sock.sendall(('KEY %s %s\n' % (rnum, key)).encode('ascii'))
            except OSError:
                break
        elif line.startswith('TOURNAMENT_END'):
            break
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
