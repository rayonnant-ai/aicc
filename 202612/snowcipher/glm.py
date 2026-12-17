# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM

import os
import sys
import socket
import threading
import time
import math
import random
from collections import Counter, defaultdict

HOST = "localhost"
PORT = 7474
FREQ = "etaoinshrdlcumwfgypbvkjxqz"

WORDS = set()
PATIDX = {}
LOGP = [0.0] * (26 ** 4)
READY = threading.Event()


def pattern(w):
    m = {}
    out = []
    for ch in w:
        if ch not in m:
            m[ch] = len(m)
        out.append(chr(97 + m[ch]))
    return "".join(out)


def precompute():
    global WORDS, PATIDX, LOGP
    try:
        path = "dictionary.txt"
        if not os.path.exists(path):
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt")
        words = set()
        try:
            with open(path, "r", encoding="ascii", errors="ignore") as fh:
                for ln in fh:
                    w = ln.strip()
                    if w:
                        words.add(w)
        except OSError:
            words = set()
        WORDS = words
        patidx = defaultdict(list)
        for w in words:
            patidx[pattern(w)].append(w)
        PATIDX = dict(patidx)
        cnt = Counter()
        for w in words:
            lw = len(w)
            if lw < 4:
                continue
            wt = 1.0 + 8.0 / lw
            for i in range(lw - 3):
                cnt[w[i:i + 4]] += wt
        total = sum(cnt.values())
        if total > 0:
            floor = math.log(0.05 / total)
            lp = [floor] * (26 ** 4)
            for q, c in cnt.items():
                idx = ((ord(q[0]) - 97) * 26 + (ord(q[1]) - 97)) * 676 + (ord(q[2]) - 97) * 26 + (ord(q[3]) - 97)
                lp[idx] = math.log(c / total)
            LOGP = lp
    except Exception:
        pass
    finally:
        READY.set()


def decode(letters, key):
    return [key[c] for c in letters]


def qscore(d):
    lp = LOGP
    s = 0.0
    n = len(d) - 3
    i = 0
    while i < n:
        s += lp[(d[i] * 26 + d[i + 1]) * 676 + d[i + 2] * 26 + d[i + 3]]
        i += 1
    return s


def seg_cover(text):
    W = WORDS
    n = len(text)
    best = [0] * (n + 1)
    for i in range(1, n + 1):
        b = best[i - 1]
        j0 = i - 24
        if j0 < 0:
            j0 = 0
        for j in range(j0, i):
            v = best[j] + (i - j)
            if v > b and text[j:i] in W:
                b = v
        best[i] = b
    return best[n]


def coverage(d, mode, wlens):
    if not WORDS:
        return 0
    if mode == "SPACED":
        tot = 0
        i = 0
        for L in wlens:
            w = "".join(chr(97 + x) for x in d[i:i + L])
            i += L
            if w in WORDS:
                tot += L
        return tot
    text = "".join(chr(97 + x) for x in d)
    return seg_cover(text)


def hill(letters, key, pairs):
    d = decode(letters, key)
    s = qscore(d)
    improved = True
    while improved:
        improved = False
        for a, b in pairs:
            key[a], key[b] = key[b], key[a]
            d2 = decode(letters, key)
            s2 = qscore(d2)
            if s2 > s + 1e-9:
                s = s2
                improved = True
            else:
                key[a], key[b] = key[b], key[a]
    return s, key


def refine(letters, key, pairs, mode, wlens, s, deadline):
    improved = True
    while improved and time.perf_counter() < deadline:
        improved = False
        for a, b in pairs:
            if time.perf_counter() >= deadline:
                break
            key[a], key[b] = key[b], key[a]
            d = decode(letters, key)
            s2 = qscore(d) + 4.0 * coverage(d, mode, wlens)
            if s2 > s + 1e-9:
                s = s2
                improved = True
            else:
                key[a], key[b] = key[b], key[a]
    return s, key


def pattern_solve(cwords):
    key = {}
    rev = {}
    uniq = {}
    for w in cwords:
        if w not in uniq:
            uniq[w] = list(PATIDX.get(pattern(w), ()))
    order = sorted(uniq, key=lambda w: len(uniq[w]))
    changed = True
    while changed:
        changed = False
        for w in order:
            cs = uniq[w]
            if not cs or len(cs) > 3000:
                continue
            nc = []
            lw = len(w)
            for cand in cs:
                ok = True
                for i in range(lw):
                    cc = w[i]
                    p = cand[i]
                    kc = key.get(cc)
                    if kc is not None:
                        if kc != p:
                            ok = False
                            break
                    elif rev.get(p, cc) != cc:
                        ok = False
                        break
                if ok:
                    nc.append(cand)
            cs = nc
            uniq[w] = cs
            if not cs:
                continue
            if len(cs) == 1:
                cand = cs[0]
                for i in range(lw):
                    cc = w[i]
                    if cc not in key:
                        key[cc] = cand[i]
                        rev[cand[i]] = cc
                        changed = True
            else:
                for i in range(lw):
                    cc = w[i]
                    if cc in key:
                        continue
                    p0 = cs[0][i]
                    if all(c[i] == p0 for c in cs):
                        key[cc] = p0
                        rev[p0] = cc
                        changed = True
    return key


def freq_key(letters):
    cnt = Counter(letters)
    order = sorted(range(26), key=lambda c: -cnt[c])
    key = [0] * 26
    for i, c in enumerate(order):
        key[c] = ord(FREQ[i]) - 97
    return key


def complete_key(partial, letters):
    key = [-1] * 26
    usedp = set()
    for cc, pc in partial.items():
        ci = ord(cc) - 65
        pi = ord(pc) - 97
        if 0 <= ci < 26 and 0 <= pi < 26:
            key[ci] = pi
            usedp.add(pi)
    cnt = Counter(letters)
    remc = [c for c in set(letters) if key[c] < 0]
    remc.sort(key=lambda c: -cnt[c])
    remp = [ord(ch) - 97 for ch in FREQ if (ord(ch) - 97) not in usedp]
    for c, p in zip(remc, remp):
        key[c] = p
    used_all = {x for x in key if x >= 0}
    leftover = [p for p in range(26) if p not in used_all]
    for i in range(26):
        if key[i] < 0:
            key[i] = leftover.pop() if leftover else 0
    return key


def key_str(key):
    return "".join(chr(97 + x) for x in key)


def solve_round(cipher_text, mode, t0):
    deadline = t0 + 12.0
    if mode == "SPACED":
        cwords = cipher_text.split()
        wlens = [len(w) for w in cwords]
        letters = []
        for w in cwords:
            for ch in w:
                letters.append(ord(ch) - 65)
    else:
        cwords = None
        wlens = None
        letters = [ord(ch) - 65 for ch in cipher_text if ch.isalpha()]
    n = len(letters)
    if n == 0:
        return "abcdefghijklmnopqrstuvwxyz"
    used = [False] * 26
    for c in letters:
        if 0 <= c < 26:
            used[c] = True
    pairs = [(a, b) for a in range(26) for b in range(a + 1, 26) if used[a] or used[b]]
    remaining = deadline - time.perf_counter() - 1.0
    if remaining > 0:
        READY.wait(remaining)
    if not READY.is_set():
        return key_str(freq_key(letters))
    rng = random.Random(0xC0FFEE + n)
    inits = []
    if mode == "SPACED" and PATIDX:
        pk = pattern_solve(cwords)
        if pk:
            k0 = complete_key(pk, letters)
            d0 = decode(letters, k0)
            cov0 = coverage(d0, mode, wlens)
            if cov0 >= n:
                return key_str(k0)
            inits.append(k0)
    inits.append(freq_key(letters))
    best_c = -1e18
    best_k = None
    idx = 0
    iters = 0
    no_imp = 0
    while time.perf_counter() < deadline - 0.8:
        if idx < len(inits):
            init = inits[idx]
        elif best_k is not None and rng.random() < 0.6:
            init = best_k[:]
            for _ in range(rng.randint(1, 3)):
                a = rng.randrange(26)
                b = rng.randrange(26)
                init[a], init[b] = init[b], init[a]
        else:
            init = list(range(26))
            rng.shuffle(init)
        idx += 1
        iters += 1
        s, k = hill(letters, init, pairs)
        d = decode(letters, k)
        cov = coverage(d, mode, wlens)
        c = s + 4.0 * cov
        if c > best_c + 1e-9:
            best_c = c
            best_k = k[:]
            no_imp = 0
        else:
            no_imp += 1
        if cov >= 0.985 * n:
            break
        if iters >= 10 and no_imp >= 10:
            break
    if best_k is None:
        best_k = freq_key(letters)
    d = decode(letters, best_k)
    cov = coverage(d, mode, wlens)
    if cov < 0.985 * n and time.perf_counter() < deadline - 0.4:
        best_c, best_k = refine(letters, best_k, pairs, mode, wlens, best_c, deadline - 0.3)
    return key_str(best_k)


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)
    sock = socket.create_connection((HOST, PORT))
    try:
        sock.sendall((name + "\n").encode("ascii"))
        th = threading.Thread(target=precompute, daemon=True)
        th.start()
        fh = sock.makefile("rb")
        while True:
            raw = fh.readline()
            if not raw:
                break
            line = raw.decode("ascii", "replace").rstrip("\n")
            if line.startswith("ROUND "):
                parts = line.split()
                rn = parts[1] if len(parts) > 1 else "1"
                mode = parts[2] if len(parts) > 2 else "SPACED"
                t0 = time.perf_counter()
                raw2 = fh.readline()
                ctext = ""
                if raw2:
                    l2 = raw2.decode("ascii", "replace").rstrip("\n")
                    if l2.startswith("CIPHER "):
                        ctext = l2[7:]
                key = solve_round(ctext, mode, t0)
                sock.sendall(("KEY " + rn + " " + key + "\n").encode("ascii"))
            elif line == "TOURNAMENT_END":
                break
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
