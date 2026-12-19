"""Naive bot: a random legal-looking direction each turn."""
import random
from botlib import run

rnd = random.Random(7)


def choose(g, t, me, op, sc, osc, gifts):
    return rnd.choice(['N', 'E', 'S', 'W', 'STAY'])


if __name__ == '__main__':
    run(choose)
