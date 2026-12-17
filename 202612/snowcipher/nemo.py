# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
import os
import sys
import socket
import threading
import time
import random
import math

# bot author: <model name and version>

def precompute(precomputed, done_event):
    try:
        words = []
        with open("dictionary.txt", "r", encoding="ascii") as f:
            for line in f:
                w = line.strip()
                if w:
                    words.append(w)

        # unigram frequencies (letters only)
        unigram = [0] * 26
        for w in words:
            for ch in w:
                unigram[ord(ch) - 97] += 1

        # corpora
        spaced = " ".join(words)
        unspaced = "".join(words)

        # trigram counts (27^3 = 19683)
        V = 27 * 27 * 27
        cnt_spaced = [0] * V
        cnt_unspaced = [0] * V

        for i in range(len(spaced) - 2):
            a, b, c = spaced[i], spaced[i+1], spaced[i+2]
            ia = 26 if a == ' ' else ord(a) - 97
            ib = 26 if b == ' ' else ord(b) - 97
            ic = 26 if c == ' ' else ord(c) - 97
            cnt_spaced[(ia * 27 + ib) * 27 + ic] += 1

        for i in range(len(unspaced) - 2):
            a, b, c = unspaced[i], unspaced[i+1], unspaced[i+2]
            ia = ord(a) - 97
            ib = ord(b) - 97
            ic = ord(c) - 97
            cnt_unspaced[(ia * 27 + ib) * 27 + ic] += 1

        total_spaced = len(spaced) - 2
        total_unspaced = len(unspaced) - 2

        log_spaced = [0.0] * V
        log_unspaced = [0.0] * V
        for i in range(V):
            # add-one smoothing
            p_sp = (cnt_spaced[i] + 1) / (total_spaced + V)
            p_un = (cnt_unspaced[i] + 1) / (total_unspaced + V)
            log_spaced[i] = math.log(p_sp)
            log_unspaced[i] = math.log(p_un)

        precomputed["unigram"] = unigram
        precomputed["log_spaced"] = log_spaced
        precomputed["log_unspaced"] = log_unspaced
    finally:
        done_event.set()


def solve(ciphertext, mode, precomputed):
    # convert ciphertext to ints: A-Z -> 0-25, space -> 26
    ct = []
    for ch in ciphertext:
        if ch == ' ':
            ct.append(26)
        else:
            ct.append(ord(ch) - 65)

    n = len(ct)
    if mode == "SPACED":
        log_prob = precomputed["log_spaced"]
    else:
        log_prob = precomputed["log_unspaced"]

    # frequency analysis for initial mapping
    freq = [0] * 26
    for c in ct:
        if c != 26:
            freq[c] += 1

    plain_freq = precomputed["unigram"]
    cipher_letters = [i for i in range(26) if freq[i] > 0]
    cipher_letters.sort(key=lambda x: freq[x], reverse=True)
    plain_letters = list(range(26))
    plain_letters.sort(key=lambda x: plain_freq[x], reverse=True)

    mapping = [0] * 26
    inv = [0] * 26
    for c, p in zip(cipher_letters, plain_letters):
        mapping[c] = p
        inv[p] = c

    used = set(mapping[c] for c in cipher_letters)
    remaining = [p for p in range(26) if p not in used]
    idx = 0
    for c in range(26):
        if freq[c] == 0:
            mapping[c] = remaining[idx]
            inv[remaining[idx]] = c
            idx += 1

    # decoded text
    decoded = [0] * n
    for i, c in enumerate(ct):
        decoded[i] = 26 if c == 26 else mapping[c]

    # initial score
    score = 0.0
    for i in range(n - 2):
        a, b, c = decoded[i], decoded[i+1], decoded[i+2]
        score += log_prob[(a * 27 + b) * 27 + c]

    best_map = mapping[:]
    best_score = score

    appearing = [c for c in range(26) if freq[c] > 0]
    if len(appearing) < 2:
        return "".join(chr(best_map[i] + 97) for i in range(26))

    start = time.time()
    limit = 13.5
    T_start = 10.0
    T_end = 0.01

    while time.time() - start < limit:
        elapsed = time.time() - start
        frac = elapsed / limit
        T = T_start * (T_end / T_start) ** frac

        c1, c2 = random.sample(appearing, 2)
        p1, p2 = mapping[c1], mapping[c2]
        if p1 == p2:
            continue

        # swap
        mapping[c1], mapping[c2] = p2, p1
        inv[p1], inv[p2] = c2, c1

        # affected positions
        affected = [i for i, c in enumerate(ct) if c == c1 or c == c2]
        starts = set()
        for pos in affected:
            for s in (pos-2, pos-1, pos):
                if 0 <= s <= n-3:
                    starts.add(s)

        old_sum = 0.0
        new_sum = 0.0
        for s in starts:
            a_old, b_old, c_old = decoded[s], decoded[s+1], decoded[s+2]
            old_sum += log_prob[(a_old * 27 + b_old) * 27 + c_old]

            a_new = mapping[ct[s]] if ct[s] != 26 else 26
            b_new = mapping[ct[s+1]] if ct[s+1] != 26 else 26
            c_new = mapping[ct[s+2]] if ct[s+2] != 26 else 26
            new_sum += log_prob[(a_new * 27 + b_new) * 27 + c_new]

        delta = new_sum - old_sum
        accept = delta > 0 or random.random() < math.exp(delta / T)

        if accept:
            for pos in affected:
                decoded[pos] = mapping[ct[pos]] if ct[pos] != 26 else 26
            score += delta
            if score > best_score:
                best_score = score
                best_map = mapping[:]
        else:
            mapping[c1], mapping[c2] = p1, p2
            inv[p1], inv[p2] = c1, c2

    return "".join(chr(best_map[i] + 97) for i in range(26))


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("localhost", 7474))
    sock.sendall((botname + "\n").encode("ascii"))

    precomputed = {}
    done = threading.Event()
    t = threading.Thread(target=precompute, args=(precomputed, done), daemon=True)
    t.start()

    rfile = sock.makefile("r", encoding="ascii", newline="\n")

    while True:
        line = rfile.readline()
        if not line:
            break
        line = line.rstrip("\n")

        if line.startswith("ROUND "):
            parts = line.split()
            round_num = int(parts[1])
            mode = parts[2]
            # L = int(parts[3])  # not needed

            cipher_line = rfile.readline()
            if not cipher_line:
                break
            cipher_line = cipher_line.rstrip("\n")
            if not cipher_line.startswith("CIPHER "):
                continue
            ciphertext = cipher_line[7:]

            done.wait(timeout=10)
            key = solve(ciphertext, mode, precomputed)
            sock.sendall(f"KEY {round_num} {key}\n".encode("ascii"))

        elif line == "TOURNAMENT_END":
            break
        # OK, INVALID, END_ROUND are ignored

    sock.close()


if __name__ == "__main__":
    main()
