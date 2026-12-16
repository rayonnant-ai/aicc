"""Reference bot: refsolver (giant tour, optimal split, local search with
restarts) until 3 s before the deadline."""
import time

import botlib
import refsolver


def solve(W, H, P, depot, streets, deadline):
    _, routes, _ = refsolver.solve(W, H, P, depot, streets, deadline - time.monotonic())
    return routes


if __name__ == '__main__':
    botlib.run(solve)
