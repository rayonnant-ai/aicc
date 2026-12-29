# bot author: Kimi K2.6 (moonshotai/kimi-k2.6 via OpenRouter)
# bot author: SnowBot

import os
import sys
import socket
import time
import random
import math
import threading
from collections import defaultdict

_ENGLISH_FREQ_RAW = {
    'e': 12702, 't': 9056, 'a': 8167, 'o': 7507, 'i': 6966,
    'n': 6749, 's': 6327, 'h': 6094, 'r': 5987, 'd': 4253,
    'l': 4025, 'c': 2782, 'u': 2758, 'm': 2406, 'w': 2360,
    'f': 2228, 'g': 2015, 'y': 1974, 'p': 1929, 'b': 1492,
    'v': 978, 'k': 772, 'j': 153, 'x': 150, 'q': 95, 'z': 74
}
_TOTAL_ENG = sum(_ENGLISH_FREQ_RAW.values())
ENGLISH_FREQ = [0.0] * 26
for idx, ch in enumerate('abcdefghijklmnopqrstuvwxyz'):
    ENGLISH_FREQ[idx] = _ENGLISH_FREQ_RAW.get(ch, 0.0) / _TOTAL_ENG


def word_pattern(word):
    d = {}
    pat = []
    nxt = 0
    for ch in word:
        if ch not in d:
            d[ch] = nxt
            nxt += 1
        pat.append(d[ch])
    return tuple(pat)


def greedy_assign(votes):
    assigned_cipher = [False] * 26
    assigned_plain = [False] * 26
    key = ['a'] * 26
    entries = []
    for ci in range(26):
        row = votes[ci]
        for pi in range(26):
            entries.append((row[pi], ci, pi))
    entries.sort(reverse=True)
    for _, ci, pi in entries:
        if not assigned_cipher[ci] and not assigned_plain[pi]:
            key[ci] = chr(ord('a') + pi)
            assigned_cipher[ci] = True
            assigned_plain[pi] = True
    rem_c = [i for i in range(26) if not assigned_cipher[i]]
    rem_p = [i for i in range(26) if not assigned_plain[i]]
    for ci, pi in zip(rem_c, rem_p):
        key[ci] = chr(ord('a') + pi)
    return ''.join(key)


class DictionaryData:
    def __init__(self, path):
        self.words = set()
        self.pattern_index = defaultdict(list)
        self.max_word_len = 0
        self.word_set_bytes = set()
        self.word_sets = []
        self.active_lengths = []
        self.max_len_dp = 0
        self._load(path)

    def _load(self, path):
        with open(path, 'r', encoding='utf-8') as f:
            for line in f:
                w = line.rstrip('\n')
                if not w:
                    continue
                self.words.add(w)
                l = len(w)
                if l > self.max_word_len:
                    self.max_word_len = l
                self.pattern_index[(l, word_pattern(w))].append(w)
        self.word_set_bytes = {w.encode() for w in self.words}
        max_dp = min(20, self.max_word_len)
        self.word_sets = [set() for _ in range(max_dp + 1)]
        for w in self.words:
            l = len(w)
            if l <= max_dp:
                self.word_sets[l].add(w.encode())
        self.active_lengths = [l for l in range(1, max_dp + 1) if self.word_sets[l]]
        self.max_len_dp = max_dp


def freq_key(cipher_text):
    counts = [0] * 26
    for ch in cipher_text:
        o = ord(ch)
        if 65 <= o <= 90:
            counts[o - 65] += 1
    cipher_order = sorted(range(26), key=lambda i: -counts[i])
    plain_order = sorted(range(26), key=lambda i: -ENGLISH_FREQ[i])
    key = ['a'] * 26
    for ci, pi in zip(cipher_order, plain_order):
        key[ci] = chr(ord('a') + pi)
    return ''.join(key)


def vote_key(items, pattern_index, cipher_freq):
    votes = [[0.0] * 26 for _ in range(26)]
    for item in items:
        cands = pattern_index.get((len(item), word_pattern(item)))
        if not cands:
            continue
        nc = len(cands)
        if nc > 500:
            continue
        w = 1.0 / nc
        for cand in cands:
            for cc, pc in zip(item, cand):
                votes[ord(cc) - 65][ord(pc) - 97] += w
    for ci in range(26):
        cf = cipher_freq[ci]
        if cf == 0.0:
            continue
        row = votes[ci]
        for pi in range(26):
            row[pi] += cf * ENGLISH_FREQ[pi] * 10.0
    return greedy_assign(votes)


def solve_round(mode, cipher_text, data, time_limit):
    start = time.perf_counter()
    cipher_bytes = cipher_text.encode()
    n = len(cipher_text)

    cipher_freq = [0.0] * 26
    for ch in cipher_text:
        o = ord(ch)
        if 65 <= o <= 90:
            cipher_freq[o - 65] += 1
    total = sum(cipher_freq)
    if total > 0:
        cipher_freq = [c / total for c in cipher_freq]

    if mode == 'SPACED':
        word_set_bytes = data.word_set_bytes
        def score(key_bytes):
            table = bytes.maketrans(b'ABCDEFGHIJKLMNOPQRSTUVWXYZ', key_bytes)
            decrypted = cipher_bytes.translate(table)
            s = 0
            for w in decrypted.split():
                if w in word_set_bytes:
                    s += len(w)
            return s
    else:
        ws = data.word_sets
        al = data.active_lengths
        def score(key_bytes):
            table = bytes.maketrans(b'ABCDEFGHIJKLMNOPQRSTUVWXYZ', key_bytes)
            dec = cipher_bytes.translate(table)
            m = len(dec)
            dp = [0] * (m + 1)
            best = 0
            for i in range(m):
                di = dp[i]
                if di < best:
                    di = best
                else:
                    best = di
                rem = m - i
                for l in al:
                    if l > rem:
                        break
                    if dec[i:i + l] in ws[l]:
                        val = di + l
                        nxt = i + l
                        if dp[nxt] < val:
                            dp[nxt] = val
            if dp[m] < best:
                dp[m] = best
            return dp[m]

    best_key = freq_key(cipher_text).encode()
    best_score = score(best_key)

    if mode == 'SPACED':
        items = list(set(cipher_text.split()))
    else:
        items = []
        max_sub = min(8, n)
        for i in range(n):
            limit = n - i
            if limit > max_sub:
                limit = max_sub
            for l in range(1, limit + 1):
                items.append(cipher_text[i:i + l])
        items = list(set(items))

    if items:
        vk = vote_key(items, data.pattern_index, cipher_freq)
        vk_bytes = vk.encode()
        s = score(vk_bytes)
        if s > best_score:
            best_key = vk_bytes
            best_score = s

    current_key = bytearray(best_key)
    current_score = best_score
    indices = list(range(26))

    sa_limit = time_limit * 0.7
    total_limit = time_limit

    while True:
        elapsed = time.perf_counter() - start
        if elapsed > sa_limit:
            break
        T = 10.0 * (1.0 - elapsed / sa_limit) + 0.5
        i, j = random.sample(indices, 2)
        current_key[i], current_key[j] = current_key[j], current_key[i]
        new_score = score(bytes(current_key))
        delta = new_score - current_score
        if delta > 0 or (T > 0 and math.exp(delta / T) > random.random()):
            current_score = new_score
            if new_score > best_score:
                best_score = new_score
                best_key = bytes(current_key)
        else:
            current_key[i], current_key[j] = current_key[j], current_key[i]

    current_key = bytearray(best_key)
    current_score = best_score
    while True:
        elapsed = time.perf_counter() - start
        if elapsed > total_limit:
            break
        best_swap_score = current_score
        best_swap = None
        for i in range(26):
            for j in range(i + 1, 26):
                if time.perf_counter() - start > total_limit:
                    break
                current_key[i], current_key[j] = current_key[j], current_key[i]
                s = score(bytes(current_key))
                if s > best_swap_score:
                    best_swap_score = s
                    best_swap = (i, j)
                current_key[i], current_key[j] = current_key[j], current_key[i]
            if time.perf_counter() - start > total_limit:
                break
        if best_swap:
            i, j = best_swap
            current_key[i], current_key[j] = current_key[j], current_key[i]
            current_score = best_swap_score
            if current_score > best_score:
                best_score = current_score
                best_key = bytes(current_key)
        else:
            break

    return best_key.decode()


def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    dict_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dictionary.txt')
    data = None

    def load_data():
        nonlocal data
        data = DictionaryData(dict_path)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode())

    loader = threading.Thread(target=load_data)
    loader.start()

    f = sock.makefile('rb')

    while True:
        line = f.readline()
        if not line:
            break
        line = line.decode().strip()
        if line.startswith('ROUND'):
            parts = line.split()
            round_num = int(parts[1])
            mode = parts[2]
            cipher_line = f.readline()
            if not cipher_line:
                break
            cipher_line = cipher_line.decode().strip()
            cipher_text = cipher_line[7:]
            loader.join()
            key = solve_round(mode, cipher_text, data, time_limit=13.0)
            sock.sendall(f'KEY {round_num} {key}\n'.encode())
        elif line.startswith('OK') or line.startswith('INVALID'):
            continue
        elif line.startswith('END_ROUND'):
            continue
        elif line == 'TOURNAMENT_END':
            break

    sock.close()


if __name__ == '__main__':
    main()
