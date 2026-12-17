"""Reference bot: refsolver (quadgrams + simulated annealing with restarts)
until 3 s before the deadline. REFSTATS=corpus uses quadgrams from the
statistics corpus (books that share no text with the passages);
REFSTATS=dict builds them from dictionary.txt alone, the only text the
contestants are given."""
import os
import time

import botlib
import refsolver

STATS = os.environ.get('REFSTATS', 'corpus')
if STATS == 'dict':
    LOGP = refsolver.dict_stats('dictionary.txt')
else:
    LOGP = {27: refsolver.load(27), 26: refsolver.load(26)}


def solve(mode, cipher, deadline):
    spaced = mode == 'SPACED'
    key, _ = refsolver.solve(cipher, spaced, LOGP[27 if spaced else 26],
                             deadline - time.monotonic())
    return key


if __name__ == '__main__':
    botlib.run(solve)
