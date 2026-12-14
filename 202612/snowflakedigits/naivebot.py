"""Naive baseline: one greedy decomposition step per level with a 5-digit
table, no beam."""
import botlib
from refsolver import Solver

_S = {}


def solve(d, targets, deadline):
    if d not in _S:
        _S[d] = Solver(d, K=5, beam=1, depth=0)
    return [_S[d].solve(N)[1] for N in targets]


if __name__ == '__main__':
    botlib.run(solve)
