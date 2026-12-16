"""Smoke test: plow 0 drives out to each required street in turn, plows it
and comes straight back to the depot; the other plows stay home ('.').
Always valid, very expensive."""
import botlib
import refsolver


def solve(W, H, P, depot, streets, deadline):
    inst = refsolver.Instance(W, H, P, depot, streets)
    moves = ''.join(refsolver.to_moves(inst, [2 * i]) for i in range(inst.nreq))
    return [moves] + [''] * (P - 1)


if __name__ == '__main__':
    botlib.run(solve)
