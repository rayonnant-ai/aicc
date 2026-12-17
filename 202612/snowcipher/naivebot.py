"""Naive baseline: plain frequency analysis. The most common ciphertext
letter is guessed as e, the next as t, and so on; no search."""
import botlib

ENG = 'etaoinshrdlcumwfgypbvkjxqz'


def solve(mode, cipher, deadline):
    freq = [0] * 26
    for ch in cipher:
        if ch != ' ':
            freq[ord(ch) - 65] += 1
    order = sorted(range(26), key=lambda c: (-freq[c], c))
    key = ['a'] * 26
    for i, c in enumerate(order):
        key[c] = ENG[i]
    return ''.join(key)


if __name__ == '__main__':
    botlib.run(solve)
