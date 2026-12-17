"""
SnowCipher solvability check. For each round: run the reference solver with
several seeds and a time limit, and report the letters it decodes correctly
and whether its key scores at least as well as the true key under the
quadgram model. A found key that beats the true key while decoding letters
wrongly would mean the round's ciphertext doesn't pin down its plaintext
(for this model); a found key equal to the true key on all cipher letters
present means the round is solved exactly.

    python3 solve_check.py <round> <seconds> <seeds>
"""
import sys

import refsolver
import server


def main():
    r, secs, seeds = int(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    mode, plain = server.load_passages()[r - 1]
    enc = server.make_key(server.round_seed(r))
    cipher = server.encipher(plain, enc)
    tkey = server.true_key(enc)
    spaced = mode == 'SPACED'
    logp = refsolver.load(27 if spaced else 26)
    n = len(cipher.replace(' ', ''))
    ts = refsolver.key_score(cipher, spaced, logp, tkey)
    present = sorted(set(cipher) - {' '})
    for seed in range(seeds):
        key, s = refsolver.solve(cipher, spaced, logp, secs, seed)
        correct = server.score_key(cipher, plain, key)
        wrong = ''.join(c for c in present if key[ord(c) - 65] != tkey[ord(c) - 65])
        print(f"round {r} {mode} n={n} seed={seed} t={secs:.0f}s correct={correct}/{n} "
              f"({100 * correct / n:.1f}%) score={s:.2f} true_score={ts:.2f} "
              f"{'BEATS_TRUE' if s > ts + 1e-6 and correct < n else ''} "
              f"wrong_cipher_letters={wrong or '-'}", flush=True)


if __name__ == '__main__':
    main()
