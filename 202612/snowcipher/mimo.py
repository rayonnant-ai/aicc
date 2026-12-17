# bot author: MiMo V2.6 Pro (xiaomi/mimo-v2.6-pro via OpenRouter)
#!/usr/bin/env python3
# bot author: Claude (Anthropic)

import math
import os
import random
import socket
import sys
import threading
import time
from collections import Counter

HOST = "localhost"
PORT = 7474

BOUNDARY = 26
BS_B = bytes([BOUNDARY])
ZERO_TAIL = bytes(230)

ENG_FREQ = "etaoinshrdlcumwfgypbvkjxqz"

WORD_BONUS = 1.5
WORD_FLAT = 0.4

SEARCH_SPACED = 8.0
REFINE_SPACED = 12.0
SEARCH_UNSPACED = 11.5
HARD_LIMIT = 13.0

COMMON_WORDS = (
    "the of and to a in that is was he for it with as his on be at by i this had not are "
    "but from or have an they which one you were her all she there would their we him been "
    "has when who will more no if out so said what up its about into than them can only "
    "other new some could time these two may then do first any my now such like our over "
    "man me even most made after also did many before must through back years where much "
    "your way well down should because each just those people mr how too little state good "
    "very make world still own see men work long get here between both life being under "
    "never day same another know while last might us great old year off come since against "
    "go came right used take three"
).split()


def _cipher_table():
    t = bytearray(256)
    for i in range(26):
        t[65 + i] = i
    t[32] = BOUNDARY
    return bytes(t)


def _lower_table():
    t = bytearray(256)
    for i in range(26):
        t[97 + i] = i
    return bytes(t)


CIPHER_TO_IDX = _cipher_table()
TO_IDX = _lower_table()


class Model:
    def __init__(self):
        self.tri_sp = [0.0] * (27 ** 3)
        self.tri_un = [0.0] * (26 ** 3)
        self.dict_set = set()
        self.pat_map = {}
        self.ready = False


MODEL = Model()


def find_dict_path():
    cands = []
    try:
        cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt"))
    except Exception:
        pass
    cands.append("dictionary.txt")
    try:
        cands.append(os.path.join(os.getcwd(), "dictionary.txt"))
    except Exception:
        pass
    for p in cands:
        try:
            if os.path.isfile(p):
                return p
        except Exception:
            pass
    return None


def pattern(w):
    m = {}
    out = bytearray(len(w))
    n = 0
    for i in range(len(w)):
        ch = w[i]
        v = m.get(ch)
        if v is None:
            v = n
            m[ch] = v
            n += 1
        out[i] = v
    return bytes(out)


def trigram_log(buf, base):
    cnt = Counter(zip(buf, buf[1:], buf[2:]))
    bb = base * base
    floor = math.log(0.05)
    T = [floor] * (bb * base)
    lg = math.log
    for (x, y, z), v in cnt.items():
        T[x * bb + y * base + z] = lg(v + 0.05)
    return T


def build_model():
    path = find_dict_path()
    if path is None:
        return
    try:
        with open(path, 'rb') as fh:
            raw = fh.read()
    except OSError:
        return
    words = []
    ap = words.append
    for line in raw.split(b'\n'):
        w = line.strip()
        if w and w.isalpha():
            ap(w.translate(TO_IDX))
    if not words:
        return
    MODEL.dict_set = set(words)

    common = []
    try:
        for w in COMMON_WORDS:
            common.append(w.encode('ascii').translate(TO_IDX))
    except Exception:
        common = []

    weighted = list(words)
    weighted.extend(w for w in words if len(w) <= 4)
    if common:
        weighted.extend(common * 300)
    try:
        random.Random(20240607).shuffle(weighted)
    except Exception:
        pass

    corpus_sp = BS_B + BS_B.join(weighted) + BS_B
    corpus_un = b''.join(weighted)
    MODEL.tri_sp = trigram_log(corpus_sp, 27)
    MODEL.tri_un = trigram_log(corpus_un, 26)

    pm = {}
    for w in words:
        L = len(w)
        if 3 <= L <= 18:
            pm.setdefault((L, pattern(w)), []).append(w)
    MODEL.pat_map = pm
    MODEL.ready = True


def _build():
    try:
        build_model()
    except Exception:
        pass


def refine_words(score_fn, cwords, pat_map, dset, key0, score0, deadline):
    key = bytearray(key0)
    cur = score0
    improved = True
    while improved and time.monotonic() < deadline:
        improved = False
        for cw in cwords:
            if time.monotonic() > deadline:
                break
            L = len(cw)
            if L < 3 or L > 18:
                continue
            cur_word = bytes(key[c] for c in cw)
            if cur_word in dset:
                continue
            cands = pat_map.get((L, pattern(cw)))
            if not cands:
                continue
            if len(cands) > 40:
                ranked = []
                ap = ranked.append
                for p in cands:
                    n = 0
                    for c, ch in zip(cw, p):
                        if key[c] == ch:
                            n += 1
                    ap((n, p))
                ranked.sort(key=lambda t: t[0], reverse=True)
                cands = [p for _, p in ranked[:40]]
            best_local = None
            best_local_s = cur
            for p in cands:
                nk = bytearray(key)
                for c, ch in zip(cw, p):
                    nk[c] = ch
                s = score_fn(bytes(nk))
                if s > best_local_s:
                    best_local_s = s
                    best_local = nk
                if time.monotonic() > deadline:
                    break
            if best_local is not None:
                key = best_local
                cur = best_local_s
                improved = True
    return key, cur


def solve_round(model, cipher, mode, t0):
    full = cipher.encode('ascii', 'replace').translate(CIPHER_TO_IDX)
    spaced = (mode == 'SPACED')
    if spaced:
        cwords = full.split(BS_B)
    else:
        cwords = [full]

    dset = model.dict_set

    if spaced:
        T = model.tri_sp

        def score_fn(key):
            table = key + ZERO_TAIL
            dec = [w.translate(table) for w in cwords]
            buf = BS_B + BS_B.join(dec) + BS_B
            s = 0.0
            for x, y, z in zip(buf, buf[1:], buf[2:]):
                s += T[x * 729 + y * 27 + z]
            b = 0.0
            for w in dec:
                if w in dset:
                    b += WORD_BONUS * len(w) + WORD_FLAT
            return s + b
    else:
        T = model.tri_un

        def score_fn(key):
            buf = full.translate(key + ZERO_TAIL)
            s = 0.0
            for x, y, z in zip(buf, buf[1:], buf[2:]):
                s += T[x * 676 + y * 26 + z]
            return s

    if spaced:
        deadline_search = t0 + SEARCH_SPACED
        deadline_refine = t0 + REFINE_SPACED
    else:
        deadline_search = t0 + SEARCH_UNSPACED
        deadline_refine = deadline_search
    deadline_hard = t0 + HARD_LIMIT

    cnt = [0] * 26
    for b in full:
        if b < BOUNDARY:
            cnt[b] += 1
    order = sorted(range(26), key=lambda i: (-cnt[i], i))
    freq_key = bytearray(26)
    for r, ci in enumerate(order):
        freq_key[ci] = ord(ENG_FREQ[r]) - 97

    best_key = bytearray(freq_key)
    best_score = score_fn(bytes(best_key))

    def hill_climb(key, deadline):
        key = bytearray(key)
        cur = score_fn(bytes(key))
        while True:
            improved = False
            for i in range(25):
                for j in range(i + 1, 26):
                    key[i], key[j] = key[j], key[i]
                    s = score_fn(bytes(key))
                    if s > cur:
                        cur = s
                        improved = True
                    else:
                        key[i], key[j] = key[j], key[i]
                if time.monotonic() > deadline:
                    return key, cur
            if not improved:
                break
        return key, cur

    rnd = random.Random()
    it = 0
    stale = 0
    while True:
        now = time.monotonic()
        if now > deadline_search:
            break
        if stale >= 4 and now - t0 > 4.0:
            break
        it += 1
        if it == 1:
            start_key = bytearray(freq_key)
        elif it % 3 == 0:
            start_key = bytearray(best_key)
            for _ in range(2 + (it % 5)):
                a = rnd.randrange(26)
                b = rnd.randrange(26)
                start_key[a], start_key[b] = start_key[b], start_key[a]
        else:
            start_key = bytearray(rnd.sample(range(26), 26))
        k, s = hill_climb(start_key, deadline_search)
        if s > best_score:
            best_score = s
            best_key = bytearray(k)
            stale = 0
        elif it > 1:
            stale += 1

    if spaced and model.pat_map and time.monotonic() < deadline_refine:
        k, s = refine_words(score_fn, cwords, model.pat_map, dset,
                            best_key, best_score, deadline_refine)
        if s > best_score:
            best_score = s
            best_key = bytearray(k)
        left = min(deadline_hard, time.monotonic() + 1.2)
        if time.monotonic() < left:
            k2, s2 = hill_climb(best_key, left)
            if s2 > best_score:
                best_score = s2
                best_key = bytearray(k2)

    return ''.join(chr(97 + best_key[i]) for i in range(26))


def main():
    name = os.environ.get('BOTNAME', '')
    if not name:
        sys.stderr.write('BOTNAME not set\n')
        sys.exit(2)

    try:
        sock = socket.create_connection((HOST, PORT))
    except OSError as exc:
        sys.stderr.write('connect failed: %r\n' % (exc,))
        sys.exit(1)

    try:
        sock.sendall(name.encode('ascii') + b'\n')
    except OSError:
        sys.exit(1)

    worker = threading.Thread(target=_build, daemon=True)
    worker.start()

    f = sock.makefile('rb')
    try:
        while True:
            line = f.readline()
            if not line:
                break
            if line.endswith(b'\n'):
                line = line[:-1]
            if line.startswith(b'ROUND '):
                t0 = time.monotonic()
                rnum = 0
                mode = 'SPACED'
                parts = line.split(b' ')
                if len(parts) >= 3:
                    try:
                        rnum = int(parts[1])
                    except ValueError:
                        rnum = 0
                    mode = parts[2].decode('ascii', 'replace')
                cline = f.readline()
                if not cline:
                    break
                if cline.endswith(b'\n'):
                    cline = cline[:-1]
                cipher = ''
                if cline.startswith(b'CIPHER '):
                    cipher = cline[7:].decode('ascii', 'replace')
                worker.join(8.0)
                try:
                    key = solve_round(MODEL, cipher, mode, t0)
                except Exception:
                    key = 'a' * 26
                try:
                    sock.sendall(('KEY %d %s\n' % (rnum, key)).encode('ascii'))
                except OSError:
                    break
            elif line.startswith(b'TOURNAMENT_END'):
                break
    finally:
        try:
            f.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


if __name__ == '__main__':
    main()
