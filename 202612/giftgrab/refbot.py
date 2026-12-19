"""Reference bot: goes for the gift with the best value per step, counting
only gifts it can reach no later than the opponent (REFCONTEST=0 ignores the
opponent: the greedy bot). REFLOOK looks one gift further ahead."""
import os
from botlib import run

CONTEST = os.environ.get('REFCONTEST', '1') == '1'
LOOK = os.environ.get('REFLOOK', '1') == '1'


def choose(g, t, me, op, sc, osc, gifts):
    if not gifts:
        return 'STAY'
    dm, do = g.dist_from(me), g.dist_from(op)
    left = 151 - t
    best, bv = None, -1.0
    for c, v in gifts.items():
        a = dm.get(c)
        if a is None or a == 0 or a > left:
            continue
        b = do.get(c, 10 ** 9)
        if CONTEST and b < a:
            continue
        val = v / a
        if LOOK:
            dc = g.dist_from(c)
            nxt = max((w / (dc[e] + a) for e, w in gifts.items() if e != c and e in dc and dc[e] > 0), default=0)
            val = (v + 0.5 * nxt * a) / a
        if CONTEST and b == a:
            val *= 0.4
        if val > bv:
            best, bv = c, val
    if best is None:
        best = max(gifts, key=lambda c: gifts[c] / (dm.get(c, 10 ** 9) + 1))
    return g.step_towards(me, best, avoid=op)


if __name__ == '__main__':
    run(choose)
