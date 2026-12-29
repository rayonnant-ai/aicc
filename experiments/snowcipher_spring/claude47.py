# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# bot author: Claude Sonnet 4.5
import os, sys, socket, threading, time, math, random
from collections import Counter

SIZE = 26**4
ENGLISH_ORDER = 'etaoinshrdlucmwfygpbvkjxqz'
FALLBACK_KEY = ENGLISH_ORDER

state = {}
precompute_done = threading.Event()


def do_precompute():
    try:
        path = "dictionary.txt"
        if not os.path.exists(path):
            try:
                path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt")
            except Exception:
                pass
        words = []
        try:
            with open(path, 'r') as fp:
                for line in fp:
                    w = line.strip()
                    if w and w.isalpha() and w.islower():
                        words.append(w)
        except Exception:
            pass

        counts = [0] * SIZE
        total = 0
        for w in words:
            if len(w) >= 4:
                idxs = [ord(c) - 97 for c in w]
                prev3 = idxs[0]*17576 + idxs[1]*676 + idxs[2]*26
                for i in range(3, len(idxs)):
                    idx = prev3 + idxs[i]
                    counts[idx] += 1
                    total += 1
                    prev3 = (idx % 17576) * 26

        if total == 0:
            log_min = -20.0
            qg_log = [log_min] * SIZE
        else:
            log_min = math.log(0.01 / total)
            qg_log = [log_min] * SIZE
            log_total = math.log(total)
            for i in range(SIZE):
                c = counts[i]
                if c > 0:
                    qg_log[i] = math.log(c) - log_total

        state['qg_log'] = qg_log
        state['log_min'] = log_min
        state['word_set'] = set(words)
    finally:
        precompute_done.set()


def freq_initial_key(freq):
    cipher_order = [ord(c) - 65 for c, _ in freq.most_common()]
    seen = set(cipher_order)
    for i in range(26):
        if i not in seen:
            cipher_order.append(i)
    key = [0] * 26
    for pos, c_idx in enumerate(cipher_order):
        key[c_idx] = ord(ENGLISH_ORDER[pos]) - 97
    return key


def climb(key, quads, pair_quads, qg_log, deadline):
    key = list(key)
    cur = 0.0
    for q0, q1, q2, q3 in quads:
        cur += qg_log[key[q0]*17576 + key[q1]*676 + key[q2]*26 + key[q3]]

    improved = True
    while improved:
        if time.time() >= deadline:
            break
        improved = False
        for i in range(26):
            row = pair_quads[i]
            for j in range(i+1, 26):
                aff = row[j]
                if not aff:
                    continue
                ki = key[i]
                kj = key[j]
                old = 0.0
                new = 0.0
                for qi in aff:
                    q0, q1, q2, q3 = quads[qi]
                    k0 = key[q0]; k1 = key[q1]; k2 = key[q2]; k3 = key[q3]
                    old += qg_log[k0*17576 + k1*676 + k2*26 + k3]
                    if q0 == i: n0 = kj
                    elif q0 == j: n0 = ki
                    else: n0 = k0
                    if q1 == i: n1 = kj
                    elif q1 == j: n1 = ki
                    else: n1 = k1
                    if q2 == i: n2 = kj
                    elif q2 == j: n2 = ki
                    else: n2 = k2
                    if q3 == i: n3 = kj
                    elif q3 == j: n3 = ki
                    else: n3 = k3
                    new += qg_log[n0*17576 + n1*676 + n2*26 + n3]
                if new > old + 1e-9:
                    key[i], key[j] = kj, ki
                    cur += (new - old)
                    improved = True
    return key, cur


def refine_with_words(key, cipher_words, word_set, deadline):
    def count_match(k):
        total = 0
        for w in cipher_words:
            dec = ''.join(chr(k[ord(c)-65] + 97) for c in w)
            if dec in word_set:
                total += len(w)
        return total

    key = list(key)
    best = count_match(key)
    improved = True
    while improved:
        if time.time() >= deadline - 0.1:
            break
        improved = False
        for i in range(26):
            if time.time() >= deadline - 0.1:
                break
            for j in range(i+1, 26):
                key[i], key[j] = key[j], key[i]
                c = count_match(key)
                if c > best:
                    best = c
                    improved = True
                else:
                    key[i], key[j] = key[j], key[i]
    return key, best


def solve(cipher, mode, deadline):
    qg_log = state.get('qg_log')
    word_set = state.get('word_set', set())

    letters_only = cipher.replace(' ', '')
    if not letters_only:
        return FALLBACK_KEY
    freq = Counter(letters_only)

    if qg_log is None:
        key = freq_initial_key(freq)
        return ''.join(chr(k + 97) for k in key)

    quads = []
    cipher_words = None
    if mode == 'SPACED':
        cipher_words = [w for w in cipher.split(' ') if w]
        for word in cipher_words:
            if len(word) >= 4:
                for i in range(len(word) - 3):
                    quads.append((ord(word[i])-65, ord(word[i+1])-65,
                                  ord(word[i+2])-65, ord(word[i+3])-65))
    else:
        for i in range(len(cipher) - 3):
            quads.append((ord(cipher[i])-65, ord(cipher[i+1])-65,
                          ord(cipher[i+2])-65, ord(cipher[i+3])-65))

    if not quads:
        key = freq_initial_key(freq)
        return ''.join(chr(k + 97) for k in key)

    letter_quads = [set() for _ in range(26)]
    for qi, q in enumerate(quads):
        for letter in q:
            letter_quads[letter].add(qi)

    pair_quads = [[() for _ in range(26)] for _ in range(26)]
    for i in range(26):
        for j in range(i+1, 26):
            pair_quads[i][j] = tuple(letter_quads[i] | letter_quads[j])

    init_key = freq_initial_key(freq)
    best_key, best_score = climb(init_key, quads, pair_quads, qg_log, deadline)

    attempts = 0
    hard_deadline = deadline - 0.7
    while time.time() < hard_deadline and attempts < 300:
        new_key = best_key[:]
        n_swaps = random.randint(2, 6)
        for _ in range(n_swaps):
            a, b = random.sample(range(26), 2)
            new_key[a], new_key[b] = new_key[b], new_key[a]
        k, s = climb(new_key, quads, pair_quads, qg_log, hard_deadline)
        if s > best_score:
            best_score = s
            best_key = k
        attempts += 1

    if mode == 'SPACED' and word_set and cipher_words and time.time() < deadline - 0.3:
        refined, _ = refine_with_words(best_key, cipher_words, word_set, deadline)
        best_key = refined

    return ''.join(chr(k + 97) for k in best_key)


def main():
    bot_name = os.environ.get('BOTNAME', '')
    if not bot_name:
        sys.stderr.write("BOTNAME not set\n")
        sys.exit(1)

    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception as e:
        sys.stderr.write(f"Connection failed: {e}\n")
        sys.exit(1)

    try:
        sock.sendall((bot_name + '\n').encode('ascii'))
    except Exception as e:
        sys.stderr.write(f"Send BOTNAME failed: {e}\n")
        sys.exit(1)

    t = threading.Thread(target=do_precompute, daemon=True)
    t.start()

    f = sock.makefile('r', encoding='ascii', newline='\n')

    try:
        while True:
            line = f.readline()
            if not line:
                break
            line = line.rstrip('\r\n')
            if not line:
                continue

            if line.startswith('ROUND '):
                start_time = time.time()
                deadline = start_time + 13.0
                parts = line.split(' ')
                if len(parts) < 4:
                    continue
                try:
                    round_num = int(parts[1])
                except ValueError:
                    continue
                mode = parts[2]

                cipher_line = f.readline()
                if not cipher_line:
                    break
                cipher_line = cipher_line.rstrip('\r\n')
                if cipher_line.startswith('CIPHER '):
                    cipher = cipher_line[7:]
                else:
                    cipher = cipher_line

                if not precompute_done.is_set():
                    wait_time = max(0.1, deadline - time.time() - 4.0)
                    precompute_done.wait(timeout=wait_time)

                try:
                    key = solve(cipher, mode, deadline)
                except Exception:
                    key = FALLBACK_KEY

                if len(key) != 26 or not all('a' <= c <= 'z' for c in key):
                    key = FALLBACK_KEY

                try:
                    sock.sendall(f'KEY {round_num} {key}\n'.encode('ascii'))
                except Exception:
                    break

            elif line.startswith('TOURNAMENT_END'):
                break
            else:
                continue
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == '__main__':
    main()
