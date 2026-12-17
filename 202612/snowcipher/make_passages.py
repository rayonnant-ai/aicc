"""
Cut SnowCipher's 10 plaintext passages from public-domain Project Gutenberg
books and write passages.txt (hidden from bots; read by server.py).

Each passage comes from one paragraph of one of the SOURCE books, starting at a
sentence start. Cleaning: apostrophes are dropped (don't -> dont), every other
non-letter becomes a space, letters are lowercased, spaces are collapsed.
Paragraphs with digits or non-ASCII letters are skipped. A passage is the
shortest run of whole words from its start with at least the round's target
number of letters.

The statistics corpus used by refsolver (corpus/ minus SOURCE) never shares a
book with the passages.

Usage: python3 make_passages.py            # writes passages.txt
"""
import random
import re
import sys
import unicodedata

SEED = 20261217
SOURCE = ['pg1661', 'pg345', 'pg98', 'pg84', 'pg1342']
# (mode, target letters) per round; the slate's schedule.
PLAN = [('SPACED', 600), ('SPACED', 400), ('SPACED', 250), ('SPACED', 180), ('SPACED', 120),
        ('UNSPACED', 600), ('UNSPACED', 400), ('UNSPACED', 300), ('UNSPACED', 200),
        ('UNSPACED', 150)]


def body(path):
    text = open(path, encoding='utf-8-sig').read().replace('\r\n', '\n')
    s = re.search(r'\*\*\* ?START OF TH(E|IS) PROJECT GUTENBERG EBOOK[^\n]*\n', text)
    e = re.search(r'\*\*\* ?END OF TH(E|IS) PROJECT GUTENBERG EBOOK', text)
    if not s or not e:
        sys.exit(f"{path}: no Gutenberg START/END markers")
    return text[s.end():e.start()]


def paragraphs(text):
    for p in re.split(r'\n\s*\n', text):
        p = ' '.join(p.split())
        if p:
            yield p


def clean_words(raw):
    raw = raw.replace("'", '').replace('’', '').replace('‘', '')
    return re.sub(r'[^a-z]+', ' ', raw.lower()).split()


def usable(p):
    if re.search(r'[0-9]', p):
        return False
    for ch in p:
        if ord(ch) > 127 and unicodedata.category(ch).startswith('L'):
            return False
    if p.upper() == p:          # headings
        return False
    return True


def cut(p, target, rng):
    """A passage from a sentence start in paragraph p, or None."""
    starts = [0] + [m.end() for m in re.finditer(r'[.!?]["”]?\s+(?=["“]?[A-Z])', p)]
    rng.shuffle(starts)
    for st in starts:
        words = clean_words(p[st:])
        out, n = [], 0
        for w in words:
            out.append(w)
            n += len(w)
            if n >= target:
                return out
    return None


def main():
    rng = random.Random(SEED)
    books = {b: [p for p in paragraphs(body(f'corpus/{b}.txt')) if usable(p)] for b in SOURCE}
    used = set()
    lines = []
    for r, (mode, target) in enumerate(PLAN, 1):
        book = SOURCE[(r - 1) % len(SOURCE)]
        paras = books[book]
        while True:
            i = rng.randrange(len(paras))
            if (book, i) in used:
                continue
            words = cut(paras[i], target, rng)
            if words:
                used.add((book, i))
                break
        text = ' '.join(words)
        nletters = sum(len(w) for w in words)
        lines.append(f"{r}\t{mode}\t{nletters}\t{book}\t{text}\n")
        print(f"round {r}: {mode} {nletters} letters from {book} paragraph {i}")
    with open('passages.txt', 'w') as f:
        f.writelines(lines)


if __name__ == '__main__':
    main()
