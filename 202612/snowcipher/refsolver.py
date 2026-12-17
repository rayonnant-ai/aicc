"""
SnowCipher reference solver: quadgram log-likelihood plus simulated annealing
over keys (swap two plaintext letters), with restarts.

Stats come from the statistics corpus: corpus/*.txt minus the passage source
books (make_passages.SOURCE), so the reference never trains on a passage.
In SPACED rounds the model is over 27 symbols (a-z plus space), so word
boundaries count; in UNSPACED rounds over a-z only.

    python3 refsolver.py build      # writes stats27.bin and stats26.bin
"""
import array
import glob
import math
import os
import random
import time

import make_passages

HERE = os.path.dirname(os.path.abspath(__file__))


def corpus_text():
    out = []
    for path in sorted(glob.glob(os.path.join(HERE, 'corpus', 'pg*.txt'))):
        name = os.path.basename(path)[:-4]
        if name in make_passages.SOURCE:
            continue
        for p in make_passages.paragraphs(make_passages.body(path)):
            out.append(' '.join(make_passages.clean_words(p)))
    return ' '.join(out)


def build():
    text = corpus_text()
    for A, name in ((27, 'stats27.bin'), (26, 'stats26.bin')):
        if A == 27:
            seq = [26 if c == ' ' else ord(c) - 97 for c in text]
        else:
            seq = [ord(c) - 97 for c in text if c != ' ']
        n = A ** 4
        counts = array.array('d', [0.0]) * n
        for i in range(len(seq) - 3):
            counts[((seq[i] * A + seq[i + 1]) * A + seq[i + 2]) * A + seq[i + 3]] += 1
        total = sum(counts)
        floor = math.log10(0.01 / total)
        logp = array.array('d', (math.log10(c / total) if c else floor for c in counts))
        with open(os.path.join(HERE, name), 'wb') as f:
            logp.tofile(f)
        print(f"{name}: {len(seq)} symbols, {sum(1 for c in counts if c)} quadgrams seen")


def load(A):
    a = array.array('d')
    with open(os.path.join(HERE, f'stats{A}.bin'), 'rb') as f:
        a.fromfile(f, A ** 4)
    return a


class Model:
    def __init__(self, cipher, spaced, logp):
        """cipher: uppercase letters (and spaces if spaced)."""
        self.A = 27 if spaced else 26
        self.logp = logp
        sym = [26 if c == ' ' else ord(c) - 65 for c in cipher]
        if spaced:
            sym = [26] + sym + [26]
        # distinct cipher quadgrams with multiplicity
        quads = {}
        for i in range(len(sym) - 3):
            q = tuple(sym[i:i + 4])
            quads[q] = quads.get(q, 0) + 1
        self.quads = list(quads.items())
        self.letters = sorted({s for s in sym if s < 26})

    def score(self, key):
        """key[c] = plaintext index for cipher letter c (0..25); 26 maps to 26."""
        A, lp = self.A, self.logp
        k = key + [26]
        s = 0.0
        for (a, b, c, d), m in self.quads:
            s += m * lp[((k[a] * A + k[b]) * A + k[c]) * A + k[d]]
        return s


def solve(cipher, spaced, logp, time_limit, seed=0):
    """Returns (key string of 26 plaintext letters for cipher A..Z, score)."""
    rng = random.Random(seed)
    m = Model(cipher, spaced, logp)
    deadline = time.monotonic() + time_limit
    # Initial key: frequency order.
    eng = 'etaoinshrdlcumwfgypbvkjxqz'
    freq = [0] * 26
    for ch in cipher:
        if ch != ' ':
            freq[ord(ch) - 65] += 1
    order = sorted(range(26), key=lambda c: -freq[c])
    base = [0] * 26
    for i, c in enumerate(order):
        base[c] = ord(eng[i]) - 97
    best_key, best = base[:], m.score(base)
    first = True
    while time.monotonic() < deadline:
        key = base[:] if first else rng.sample(range(26), 26)
        first = False
        cur = m.score(key)
        T = 1.0 + len(cipher) / 300.0
        steps = 0
        stale = 0
        while T > 0.02 and time.monotonic() < deadline:
            a = rng.randrange(26)
            b = rng.randrange(26)
            if a == b:
                continue
            key[a], key[b] = key[b], key[a]
            s = m.score(key)
            if s >= cur or rng.random() < math.exp((s - cur) / T):
                if s > cur + 1e-9:
                    stale = 0
                cur = s
                if s > best:
                    best, best_key = s, key[:]
            else:
                key[a], key[b] = key[b], key[a]
                stale += 1
            steps += 1
            if steps % 200 == 0:
                T *= 0.97
        # greedy polish from the restart's best basin
        improved = True
        key = best_key[:]
        cur = best
        while improved and time.monotonic() < deadline:
            improved = False
            for a in range(26):
                for b in range(a + 1, 26):
                    key[a], key[b] = key[b], key[a]
                    s = m.score(key)
                    if s > cur + 1e-9:
                        cur = s
                        improved = True
                    else:
                        key[a], key[b] = key[b], key[a]
        if cur > best:
            best, best_key = cur, key[:]
    return ''.join(chr(97 + p) for p in best_key), best


def key_score(cipher, spaced, logp, key_str):
    m = Model(cipher, spaced, logp)
    return m.score([ord(c) - 97 for c in key_str])


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['build']:
        build()
    else:
        sys.exit(__doc__)


def dict_stats(path):
    """Quadgram log-probabilities from a word list alone (each word counted
    once): {27: with word-boundary spaces, 26: words run together}."""
    words = [w.strip() for w in open(path) if w.strip().isalpha()]
    out = {}
    for A in (27, 26):
        counts = [0.0] * (A ** 4)
        for w in words:
            seq = [ord(c) - 97 for c in w.lower()]
            if A == 27:
                seq = [26] + seq + [26]
            for i in range(len(seq) - 3):
                counts[((seq[i] * A + seq[i + 1]) * A + seq[i + 2]) * A + seq[i + 3]] += 1
        if A == 26:
            # junctions between words: approximate by running the list together
            run = [ord(c) - 97 for c in ''.join(words[::7]).lower()]
            for i in range(len(run) - 3):
                counts[((run[i] * A + run[i + 1]) * A + run[i + 2]) * A + run[i + 3]] += 0.1
        total = sum(counts)
        floor = math.log10(0.01 / total)
        out[A] = array.array('d', (math.log10(c / total) if c else floor for c in counts))
    return out
