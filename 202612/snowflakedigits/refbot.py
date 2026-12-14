"""Reference bot: 7-digit table, beam search over q*A +/- r decompositions,
deadline-aware (falls back to a greedy step, then to decimal Horner)."""
import time

import botlib
from refsolver import Solver

_S = {}


def solve(d, targets, deadline):
    if d not in _S:
        _S[d] = Solver(d, K=7, beam=6, depth=4)
    S = _S[d]
    out = []
    for i, N in enumerate(targets):
        left = deadline - time.monotonic()
        share = left / (len(targets) - i)
        if share > 0.3:
            out.append(S.solve(N)[1])
        elif left > 0.05:
            out.append(S.solve(N, 0)[1])
        else:
            out.append(botlib.horner10(d, N))
    return out


if __name__ == '__main__':
    botlib.run(solve)
