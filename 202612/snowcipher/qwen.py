# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude Opus 4.5 (Anthropic)
# SnowCipher tournament bot -- dictionary/pattern cryptogram solver + quadgram annealing.
import os
import sys
import socket
import time
import math
import random
import threading

sys.setrecursionlimit(10000)
random.seed(20240607)

HOST = "localhost"
PORT = 7474
NQUAD = 456976  # 26**4

UP2VAL = bytes(((i - 65) if 65 <= i <= 90 else 0) for i in range(256))
LOW2VAL = bytes(((i - 97) if 97 <= i <= 122 else 0) for i in range(256))
VAL2LOW = bytes(((i + 97) if 0 <= i <= 25 else 32) for i in range(256))
PAD = bytearray(230)

COMMON = (
    "the of and to in a is that for it as was with be on not he i by are this have you from or his but "
    "they which one she had we all were her when there an their can will would if what do does did so no "
    "said up out who get got made make like time just him know take people into year your good some could "
    "them see other than then now look only come its over think also back after use two how our work first "
    "well way even new want because any these give day most us about me my am been being has having says "
    "saying done doing making taking getting giving coming going looking thinking knowing seeing wanting "
    "needing trying calling feeling seeming leaving putting keeping holding standing hearing letting "
    "meaning meeting running paying sitting speaking leading reading growing losing falling sending "
    "building understanding drawing breaking receiving dying writing eating buying winning catching "
    "choosing wearing waiting staying stopping moving living loving playing working walking watching "
    "following opening closing starting helping talking laughing smiling crying shouting whispering "
    "answering returning reaching passing pulling pushing carrying dropping raising filling "
    "go went gone come came see saw seen look looked know knew known think thought tell told ask asked "
    "find found gave given took taken put set let begin began begun seem seemed help helped talk talked "
    "turn turned start started show showed hear heard play played run ran move moved live lived believe "
    "believed bring brought happen happened write wrote written sit sat stand stood lose lost pay paid "
    "meet met include included continue continued learn learned change changed lead led understand "
    "understood watch watched follow followed stop stopped create created speak spoke spoken read allow "
    "allowed add added spend spent grow grew open opened walk walked win won offer offered remember "
    "remembered consider considered appear appeared buy bought wait waited serve served die died send sent "
    "build built stay stayed fall fell cut reach reached kill killed remain remained suggest suggested "
    "raise raised pass passed sell sold require required report reported decide decided pull pulled return "
    "returned explain explained carry carried break broke receive received agree agreed support supported "
    "hold held produce produced eat ate cover covered catch caught draw drew choose chose "
    "man men woman women child children night nights days years times things life hand hands eye eyes head "
    "face voice room door house home town city world country place part end side point number group problem "
    "fact case week month morning mother father family friend friends school student teacher water food "
    "money story book books word words question answer job jobs business government war peace power law "
    "order name love hope fear truth mind body heart soul nature earth sun moon star stars sky sea river "
    "tree trees flower flowers grass field road street car cars train ship air light fire wind rain snow "
    "ice cold heat summer winter spring autumn person boy girl baby brother sister husband wife son "
    "daughter uncle aunt cousin king queen prince lord lady sir master servant soldier captain general "
    "doctor nurse lawyer judge police officer priest artist writer poet painter musician singer actor "
    "player worker farmer driver pilot sailor cook merchant banker clerk secretary manager director leader "
    "member partner enemy guest host visitor customer client patient prisoner "
    "good bad great little big small large long short high low old young early late hard easy simple "
    "difficult important possible true false real right wrong left same different next last own such much "
    "many more less least few several both each every none second third very really quite rather almost "
    "enough still already always never often sometimes usually perhaps maybe probably certainly indeed "
    "however therefore although though while until since unless whether else nor yet white black red blue "
    "green yellow brown gray dark bright clear clean dirty beautiful pretty ugly happy sad angry afraid "
    "brave strong weak rich poor fresh warm cool dry wet soft smooth rough sweet bitter loud quiet fast "
    "slow deep wide narrow thick thin heavy empty full "
    "once again here where why today tomorrow yesterday tonight soon later before during between under "
    "above below behind beside near far around through across along against without within upon toward "
    "another anything everything nothing something someone anyone everyone nobody somebody must should "
    "may might shall yes oh ah hey hi hello okay yeah please thank thanks sorry goodbye "
    "one two three four five six seven eight nine ten eleven twelve twenty thirty forty fifty hundred "
    "thousand million fourth fifth avenue park square church hospital library market shop store hotel "
    "restaurant kitchen bedroom bathroom garden window table chair bed floor wall roof stairs clock mirror "
    "picture letter paper pen pencil phone computer music song dance game sport ball team race match "
    "season holiday birthday wedding journey travel country village valley mountain hill lake ocean "
    "island bridge castle tower gate fence path track stone rock sand dust cloud storm thunder silence "
    "shadow colour smell taste touch sight sound thought dream sleep wake rest pain joy grief pride shame "
    "courage wisdom knowledge memory history future present past moment hour minute second "
)

CONTRA = (
    "dont cant wont didnt isnt wasnt arent werent hasnt havent hadnt doesnt couldnt wouldnt shouldnt "
    "mustnt neednt im ive ill id youre youve youll youd hes shes hed shell thats theres heres whats whos "
    "wheres whens hows theyre theyve theyll theyd weve wed well were lets aint yall oclock maam tis twas "
    "neer eer gonna gotta wanna kinda outta lemme gimme dunno yeah nope yep huh hmm oh ah uh ha hey hi "
    "hello bye wow oops ouch haha shh okay ok"
)

NAMES = (
    "john mary james robert michael william david richard joseph thomas charles christopher daniel matthew "
    "anthony donald mark paul steven andrew kenneth george joshua kevin brian edward ronald timothy jason "
    "jeffrey ryan jacob gary nicholas eric jonathan stephen larry justin scott brandon benjamin samuel "
    "frank gregory raymond alexander patrick jack dennis jerry tyler aaron jose henry adam douglas nathan "
    "peter zachary kyle walter harold jeremy ethan carl keith roger gerald christian terry sean austin "
    "arthur lawrence jesse dylan bryan joe jordan billy bruce albert willie gabriel logan alan juan wayne "
    "roy ralph randy eugene vincent russell louis philip bobby johnny bradley elizabeth patricia jennifer "
    "linda barbara susan jessica sarah karen nancy lisa margaret betty sandra ashley kimberly emily donna "
    "michelle carol amanda dorothy melissa deborah stephanie rebecca laura sharon cynthia kathleen amy "
    "shirley angela helen anna brenda pamela nicole samantha katherine emma rachel carolyn janet maria "
    "heather diane julie joyce victoria kelly christina ruth joan virginia lauren judith evelyn olivia "
    "hannah martha cheryl megan andrea jacqueline ann gloria jean alice kathryn judy sophia grace denise "
    "amber doris marilyn danielle beverly abigail natalie theresa diana brittany charlotte marie kayla alexis"
)

PROSE = """
The morning light came slowly through the window, and for a long time she lay still, listening to the
rain against the glass. It was the kind of day that made the whole house seem quiet, as though the world
outside had been wrapped in a soft grey cloth. She thought about the letter on the table and about what
her brother had said the night before. There was no easy answer, and perhaps there never had been one.
In the years since the war, the little town had changed more than anyone cared to admit. The old mill by
the river was gone, and in its place stood a row of new houses with bright doors and small gardens.
Children who had never seen the water wheel played there in the evenings, and their voices carried across
the fields where the wheat had once grown. Some of the older people said that nothing was the same, but
they said it without much anger, because they knew that change was the price of staying alive.
Science is not a collection of facts so much as a way of asking questions. When a researcher begins an
experiment, she does not know what the result will be, and that uncertainty is the heart of the work.
Every measurement carries some error, every conclusion must be tested again, and the best we can do is to
describe the world a little more accurately than we did before. It is slow and patient work, and it
depends on the honesty of people who will never meet one another.
He put down the book and looked at the clock. It was later than he had thought, and the train would leave
in twenty minutes. There was still time to write a note, but he could not find the words that would
explain why he was going. In the end he simply took his coat from the hook by the door, turned off the
lamp, and stepped out into the cold air of the street.
The forest was full of sounds that morning. Birds called from the high branches, a stream ran over stones
somewhere below the path, and the wind moved through the leaves with a long steady breath. We walked for
an hour without speaking, and it did not feel strange. There are places where words are not needed, and
this was one of them. Later, when the sun was higher, we sat on a fallen tree and shared the bread and
cheese that we had brought, and the dog lay at our feet with his eyes half closed.
"""

QUAD = None
WORDSET = None
BONUS = None
RANK = None
PIDX = None
P3 = None
EV_NG = threading.Event()
EV_DICT = threading.Event()


def clean_text(s):
    s = s.replace("'", "").lower()
    out = []
    prev_sp = True
    for ch in s:
        if "a" <= ch <= "z":
            out.append(ch)
            prev_sp = False
        else:
            if not prev_sp:
                out.append(" ")
            prev_sp = True
    t = "".join(out)
    return t.strip()


def make_log(counts):
    tot = sum(counts) + 0.5 * NQUAD
    fl = math.log10(0.5 / tot)
    tab = [fl] * NQUAD
    lg = math.log10
    for i, c in enumerate(counts):
        if c:
            tab[i] = lg((c + 0.5) / tot)
    return tab


def precompute():
    global QUAD, WORDSET, BONUS, RANK, PIDX, P3
    try:
        rnd = random.Random(987654321)
        common = COMMON.split()
        counts = [0] * NQUAD
        m = len(common)
        tot = 0.0
        for i in range(m):
            tot += 1.0 / (i + 10)
        flat = []
        for i, w in enumerate(common):
            r = int(60000.0 / ((i + 10) * tot))
            if r < 1:
                r = 1
            wv = w.encode().translate(LOW2VAL)
            for _ in range(r):
                flat.append(wv)
        ch = rnd.choice
        text = b"".join([ch(flat) for _ in range(170000)])
        idx = 0
        for c in text:
            idx = (idx % 17576) * 26 + c
            counts[idx] += 3
        del flat, text
        pv = clean_text(PROSE).replace(" ", "").encode().translate(LOW2VAL)
        idx = 0
        for c in pv:
            idx = (idx % 17576) * 26 + c
            counts[idx] += 120
        QUAD = make_log(counts)
        EV_NG.set()

        data = b""
        for path in ("dictionary.txt",
                     os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt")):
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
                break
            except OSError:
                continue
        raw = data.split()
        del data
        words = [w for w in raw if w.isalpha() and w.islower()]
        del raw
        ws = set(words)
        extra = CONTRA.split() + NAMES.split()
        for w in extra:
            b = w.encode()
            if b not in ws:
                ws.add(b)
                words.append(b)
        WORDSET = ws
        bonus = {}
        rank = {}
        for i, w in enumerate(common):
            b = w.encode()
            if b not in rank:
                rank[b] = i
            bonus[b] = 3.0 if i < 130 else (2.0 if i < 420 else 1.0)
        for w in CONTRA.split():
            b = w.encode()
            bonus[b] = 2.5
            if b not in rank:
                rank[b] = 60
        BONUS = bonus
        RANK = rank
        p3 = {}
        pidx = {}
        for w in words:
            lw = len(w)
            if lw >= 3:
                k = w[:3]
                v = p3.get(k, 0)
                if lw > v:
                    p3[k] = lw if lw < 22 else 22
            seen = {}
            out = []
            ap = out.append
            for c in w:
                j = seen.get(c)
                if j is None:
                    j = len(seen)
                    seen[c] = j
                ap(j)
            t = tuple(out)
            l = pidx.get(t)
            if l is None:
                pidx[t] = [w]
            else:
                l.append(w)
        P3 = p3
        PIDX = pidx
        EV_DICT.set()
        for w in words:
            if len(w) < 4:
                continue
            v = w.translate(LOW2VAL)
            idx = (v[0] * 26 + v[1]) * 26 + v[2]
            for c in v[3:]:
                idx = (idx % 17576) * 26 + c
                counts[idx] += 1
        QUAD = make_log(counts)
    except Exception:
        try:
            if WORDSET is None:
                WORDSET = set(w.encode() for w in COMMON.split())
                BONUS = {}
                RANK = {}
                P3 = {}
                PIDX = {}
            EV_NG.set()
            EV_DICT.set()
        except Exception:
            pass


def pattern_of(v):
    seen = {}
    out = []
    for c in v:
        j = seen.get(c)
        if j is None:
            j = len(seen)
            seen[c] = j
        out.append(j)
    return tuple(out)


def freq_key(ct):
    cnt = [0] * 26
    for c in ct:
        cnt[c] += 1
    order = sorted(range(26), key=lambda i: -cnt[i])
    eng = "etaoinshrdlcumwfgypbvkjxqz"
    key = [0] * 26
    for r, c in enumerate(order):
        key[c] = ord(eng[r]) - 97
    return key


def complete_perm(key):
    used = set(k for k in key if k >= 0)
    free = [p for p in range(26) if p not in used]
    out = list(key)
    fi = 0
    for i in range(26):
        if out[i] < 0:
            if fi < len(free):
                out[i] = free[fi]
                fi += 1
            else:
                out[i] = 0
    return out


def key_string(key):
    out = []
    for c in range(26):
        v = key[c]
        if v < 0 or v > 25:
            v = 0
        out.append(chr(97 + v))
    return "".join(out)


def perturb(key, k):
    kk = list(key)
    for _ in range(k):
        a = random.randrange(26)
        b = random.randrange(26)
        kk[a], kk[b] = kk[b], kk[a]
    return kk


def segment(a):
    ws = WORDSET
    bon = BONUS
    p3 = P3
    n = len(a)
    sc = [-1e18] * (n + 1)
    sc[0] = 0.0
    bk = [0] * (n + 1)
    for i in range(n):
        base = sc[i]
        v = base - 4.0
        if v > sc[i + 1]:
            sc[i + 1] = v
            bk[i + 1] = i
        w = a[i:i + 1]
        if w in ws:
            v = base + 1.0 + bon.get(w, 0.0)
            if v > sc[i + 1]:
                sc[i + 1] = v
                bk[i + 1] = i
        if i + 1 < n:
            w = a[i:i + 2]
            if w in ws:
                v = base + 2.0 + bon.get(w, 0.0)
                if v > sc[i + 2]:
                    sc[i + 2] = v
                    bk[i + 2] = i
        lim = i + p3.get(a[i:i + 3], 0)
        if lim > n:
            lim = n
        for j in range(i + 3, lim + 1):
            w = a[i:j]
            if w in ws:
                v = base + (j - i) + bon.get(w, 0.0)
                if v > sc[j]:
                    sc[j] = v
                    bk[j] = i
    covered = 0
    i = n
    while i > 0:
        j = bk[i]
        if j >= i:
            break
        if (i - j) == 1 and a[j:i] not in ws:
            pass
        else:
            covered += i - j
        i = j
    return sc[n], covered


def make_scorer(ct, tbl, spans, seg):
    tab = QUAD
    ws = WORDSET
    bon = BONUS
    if spans is not None:
        def sc():
            p = ct.translate(tbl)
            s = 0.0
            idx = 0
            for x in p:
                idx = (idx % 17576) * 26 + x
                s += tab[idx]
            a = p.translate(VAL2LOW)
            for i, j in spans:
                w = a[i:j]
                if w in ws:
                    s += 1.5 * (j - i) + 1.5 * bon.get(w, 0.0)
                else:
                    s -= 1.0 * (j - i)
            return s
    elif seg:
        def sc():
            p = ct.translate(tbl)
            s = 0.0
            idx = 0
            for x in p:
                idx = (idx % 17576) * 26 + x
                s += tab[idx]
            a = p.translate(VAL2LOW)
            s += 1.5 * segment(a)[0]
            return s
    else:
        def sc():
            p = ct.translate(tbl)
            s = 0.0
            idx = 0
            for x in p:
                idx = (idx % 17576) * 26 + x
                s += tab[idx]
            return s
    return sc


def anneal(ct, key, deadline, T0, T1, spans=None, early=False):
    tbl = bytearray(key) + bytearray(PAD)
    sc = make_scorer(ct, tbl, spans, False)
    n = len(ct)
    rnd = random.random
    rr = random.randrange
    exp = math.exp
    mono = time.monotonic
    cur = sc()
    best = cur
    bkey = list(tbl[:26])
    t_start = mono()
    total = deadline - t_start
    if total <= 0.02:
        return bkey, best
    lr = math.log(T1 / T0)
    T = T0
    it = 0
    covn = 0.985 * n
    while True:
        it += 1
        if (it & 127) == 0:
            el = mono() - t_start
            if el >= total:
                break
            T = T0 * exp(lr * (el / total))
            if early and (it & 2047) == 0:
                aa = ct.translate(bytearray(bkey) + bytearray(PAD)).translate(VAL2LOW)
                if segment(aa)[1] >= covn:
                    break
        a = rr(26)
        b = rr(26)
        if a == b:
            continue
        tbl[a], tbl[b] = tbl[b], tbl[a]
        s = sc()
        d = s - cur
        if d >= 0.0 or rnd() < exp(d / T):
            cur = s
            if s > best:
                best = s
                bkey = list(tbl[:26])
        else:
            tbl[a], tbl[b] = tbl[b], tbl[a]
    return bkey, best


def hill(key, deadline, ct, spans=None, seg=False):
    tbl = bytearray(key) + bytearray(PAD)
    sc = make_scorer(ct, tbl, spans, seg)
    cur = sc()
    present = sorted(set(ct))
    m = len(present)
    mono = time.monotonic
    tick = 0
    while True:
        bs = cur
        bp = None
        stop = False
        for ii in range(m):
            a = present[ii]
            for jj in range(ii + 1, m):
                b = present[jj]
                tbl[a], tbl[b] = tbl[b], tbl[a]
                s = sc()
                tbl[a], tbl[b] = tbl[b], tbl[a]
                if s > bs + 1e-9:
                    bs = s
                    bp = (a, b)
                tick += 1
                if (tick & 15) == 0 and mono() > deadline:
                    stop = True
                    break
            if stop:
                break
        if bp is not None:
            a, b = bp
            tbl[a], tbl[b] = tbl[b], tbl[a]
            cur = bs
        if stop or bp is None:
            break
        if mono() > deadline:
            break
    return list(tbl[:26]), cur


def optimize(ct, key, deadline, spans=None, seg=False):
    mono = time.monotonic
    key, _ = hill(key, min(deadline, mono() + 1.2), ct, spans=spans, seg=False)
    key, s = hill(key, deadline, ct, spans=spans, seg=seg)
    n = len(ct)
    while mono() < deadline - 0.35:
        cand = perturb(key, random.choice((2, 2, 3, 4)))
        sub = min(deadline - 0.25, mono() + 0.6)
        cand, _ = anneal(ct, cand, sub, max(3.0, 0.012 * n), 0.3, spans=spans)
        cand, cs = hill(cand, deadline, ct, spans=spans, seg=seg)
        if cs > s:
            key, s = cand, cs
    return key, s


class _TO(Exception):
    pass


def dict_search(vars_, deadline, max_skips):
    n = len(vars_)
    c2p = [-1] * 26
    p2c = [-1] * 26
    masks = []
    for cw, cl, w in vars_:
        mm = 0
        for a in cw:
            mm |= 1 << a
        masks.append(mm)
    ok = [True] * n
    best_map = [None]
    best_cov = [-1]
    full = [False]
    nodes = [0]
    mono = time.monotonic

    def fits(cw, pw):
        for a, b in zip(cw, pw):
            mv = c2p[a]
            if mv >= 0:
                if mv != b:
                    return False
            elif p2c[b] >= 0:
                return False
        return True

    def dfs(i, cov, skips):
        nodes[0] += 1
        if (nodes[0] & 31) == 0 and mono() > deadline:
            raise _TO
        if cov > best_cov[0]:
            best_cov[0] = cov
            best_map[0] = c2p[:]
        bad = 0
        for k in range(i, n):
            if not ok[k]:
                bad += 1
                if bad > skips:
                    return False
        if i == n:
            best_map[0] = c2p[:]
            best_cov[0] = cov
            full[0] = True
            return True
        cw, cl, w = vars_[i]
        for pw in cl:
            if not fits(cw, pw):
                continue
            added = []
            ch = 0
            for a, b in zip(cw, pw):
                if c2p[a] < 0:
                    c2p[a] = b
                    p2c[b] = a
                    added.append((a, b))
                    ch |= 1 << a
            flipped = []
            if ch:
                for k in range(i + 1, n):
                    if masks[k] & ch and ok[k]:
                        cw2, cl2, _ = vars_[k]
                        v = False
                        for pw2 in cl2:
                            if fits(cw2, pw2):
                                v = True
                                break
                        if not v:
                            ok[k] = False
                            flipped.append(k)
            if dfs(i + 1, cov + w, skips):
                return True
            for k in flipped:
                ok[k] = True
            for a, b in added:
                c2p[a] = -1
                p2c[b] = -1
        if skips > 0:
            if dfs(i + 1, cov, skips - 1):
                return True
        return False

    try:
        dfs(0, 0, max_skips)
    except _TO:
        pass
    except RecursionError:
        pass
    return best_map[0], best_cov[0], full[0]


def fill_mapping(mapping, ct, spans):
    key = complete_perm(mapping)
    present = set(ct)
    unknown = [c for c in sorted(present) if mapping[c] < 0]
    if not unknown:
        return key
    donors = [c for c in range(26) if mapping[c] < 0]
    tbl = bytearray(key) + bytearray(PAD)
    sc = make_scorer(ct, tbl, spans, False)
    for c in unknown:
        best_s = sc()
        best_d = None
        for d in donors:
            if d == c:
                continue
            tbl[c], tbl[d] = tbl[d], tbl[c]
            s = sc()
            tbl[c], tbl[d] = tbl[d], tbl[c]
            if s > best_s:
                best_s = s
                best_d = d
        if best_d is not None:
            tbl[c], tbl[best_d] = tbl[best_d], tbl[c]
    return list(tbl[:26])


def solve_spaced(cipher, ct, deadline):
    cwords = cipher.split(" ")
    cnt = {}
    for w in cwords:
        cnt[w] = cnt.get(w, 0) + 1
    spans = []
    i = 0
    for w in cwords:
        spans.append((i, i + len(w)))
        i += len(w)
    vars_ = []
    rk = RANK
    for w, c in cnt.items():
        wv = w.encode().translate(UP2VAL)
        pat = pattern_of(wv)
        cands = PIDX.get(pat)
        if not cands:
            continue
        if len(cands) > 1:
            cands = sorted(cands, key=lambda x: rk.get(x, 1000000))
        cl = [x.translate(LOW2VAL) for x in cands]
        vars_.append((wv, cl, c * len(wv)))
    vars_.sort(key=lambda t: (len(t[1]), -len(t[0])))
    mono = time.monotonic
    if not vars_:
        key = complete_perm(freq_key(ct))
        key, _ = optimize(ct, key, deadline, spans=spans, seg=False)
        return key_string(key)
    r = dict_search(vars_, min(deadline, mono() + 2.5), 0)
    if not r[2] and mono() < deadline - 2.0:
        r2 = dict_search(vars_, min(deadline - 1.5, mono() + 3.0), 3)
        if r2[1] > r[1] or (r2[2] and not r[2]):
            r = r2
    mapping = r[0] if r[0] is not None else [-1] * 26
    key = fill_mapping(mapping, ct, spans)
    if r[2]:
        return key_string(key)
    a = ct.translate(bytearray(key) + bytearray(PAD)).translate(VAL2LOW)
    ws = WORDSET
    cov = 0
    for (i, j) in spans:
        if a[i:j] in ws:
            cov += j - i
    if cov >= 0.92 * len(ct):
        return key_string(key)
    key, _ = optimize(ct, key, deadline, spans=spans, seg=False)
    return key_string(key)


def solve_unspaced(ct, deadline):
    n = len(ct)
    mono = time.monotonic
    reserve = min(4.5, max(1.5, n * 0.006))
    sa_end = deadline - reserve
    best_key = None
    best_s = -1e18
    fk = freq_key(ct)
    attempt = 0
    per = max(0.4, min(3.0, 0.0035 * n))
    T0 = max(6.0, 0.04 * n)
    while True:
        now = mono()
        left = sa_end - now
        if left < 0.3:
            break
        sub = now + min(left, per)
        if attempt == 0:
            init = fk
        elif best_key is not None and attempt % 3 != 0:
            init = perturb(best_key, 2 + (attempt % 4))
        else:
            init = random.sample(range(26), 26)
        k, s = anneal(ct, init, sub, T0, 0.3, spans=None, early=True)
        if s > best_s:
            best_s = s
            best_key = k
        attempt += 1
        a = ct.translate(bytearray(best_key) + bytearray(PAD)).translate(VAL2LOW)
        if segment(a)[1] >= 0.97 * n:
            break
    if best_key is None:
        best_key = fk
    key, _ = optimize(ct, best_key, deadline, spans=None, seg=True)
    return key_string(key)


def solve(cipher, mode, t0):
    deadline = t0 + 12.0
    letters = cipher.replace(" ", "")
    if not letters:
        return "abcdefghijklmnopqrstuvwxyz"
    ct = letters.encode("ascii", "replace").translate(UP2VAL)
    w = deadline - time.monotonic() - 4.0
    if w > 0:
        EV_DICT.wait(min(w, 9.0))
    if not EV_DICT.is_set() or QUAD is None or WORDSET is None:
        return key_string(freq_key(ct))
    w = deadline - time.monotonic() - 3.0
    if w > 0 and not EV_NG.is_set():
        EV_NG.wait(min(w, 9.0))
    if mode == "SPACED":
        return solve_spaced(cipher, ct, deadline)
    return solve_unspaced(ct, deadline)


def fallback_key(cipher):
    try:
        ct = cipher.replace(" ", "").encode("ascii", "replace").translate(UP2VAL)
        return key_string(freq_key(ct))
    except Exception:
        return "etaoinshrdlcumwfgypbvkjxqz"


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)
    try:
        sock = socket.create_connection((HOST, PORT))
    except OSError:
        sys.exit(2)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    try:
        sock.sendall(name.encode("ascii") + b"\n")
    except Exception:
        sys.exit(3)
    try:
        threading.Thread(target=precompute, daemon=True).start()
    except Exception:
        pass
    f = sock.makefile("rb")
    rnd = 0
    mode = "SPACED"
    t0 = time.monotonic()
    while True:
        try:
            line = f.readline()
        except OSError:
            break
        if not line:
            break
        if line.endswith(b"\n"):
            line = line[:-1]
        if line.startswith(b"ROUND "):
            parts = line.split()
            try:
                rnd = int(parts[1])
                mode = parts[2].decode("ascii")
            except Exception:
                pass
            t0 = time.monotonic()
        elif line.startswith(b"CIPHER "):
            cipher = line[7:].decode("ascii", "replace")
            try:
                key = solve(cipher, mode, t0)
            except Exception:
                key = fallback_key(cipher)
            if len(key) != 26:
                key = fallback_key(cipher)
            try:
                sock.sendall(("KEY %d %s\n" % (rnd, key)).encode("ascii"))
            except OSError:
                break
        elif line.startswith(b"TOURNAMENT_END"):
            break
    try:
        f.close()
    except Exception:
        pass
    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
