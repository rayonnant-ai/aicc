"""Naive baseline: one nearest-neighbour giant tour, cut into P pieces of
roughly equal length, no improvement."""
import random

import botlib
import refsolver


def solve(W, H, P, depot, streets, deadline):
    inst = refsolver.Instance(W, H, P, depot, streets)
    tour = refsolver.giant_tour(inst, random.Random(0))
    share = -(-len(tour) // P)
    pieces = [tour[i:i + share] for i in range(0, len(tour), share)]
    pieces += [[] for _ in range(P - len(pieces))]
    return [refsolver.to_moves(inst, r) for r in pieces]


if __name__ == '__main__':
    botlib.run(solve)
