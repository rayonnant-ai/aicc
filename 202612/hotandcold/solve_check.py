"""Pre-freeze check for HotAndCold on the server's own fields.

An exact optimal strategy is out of reach (the state is every gift configuration consistent
with the answers so far), so this reports, per round:
  - an information lower bound: each field needs at least K probes, and at least
    ceil(log C(W*H, K) / log A) probes where A bounds the distinct answers a probe can give
    (distances 1..W+H-2 plus FOUND);
  - the probe totals of two reference strategies (refbot modes A and B) and the naive and
    smoke-test bots, with 'cap' where a field ran past 400 probes.
Strong bots tie only if different good strategies land on the same totals.
"""
import importlib
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402


class Capped(Exception):
    pass


class FakeConn:
    def __init__(self, W, H, gifts):
        self.state = server.FieldState(W, H, gifts)
        self.probes = 0

    def probe(self, x, y):
        assert 0 <= x < self.state.W and 0 <= y < self.state.H, (x, y)
        self.probes += 1
        d = self.state.probe(x, y)
        if self.state.left and self.probes >= server.PROBE_CAP:
            raise Capped
        return d


def load(mod, mode=None):
    if mode:
        os.environ['REFMODE'] = mode
    m = importlib.import_module(mod)
    return importlib.reload(m)


def info_bound(W, H, K):
    log_states = math.lgamma(W * H + 1) - math.lgamma(K + 1) - math.lgamma(W * H - K + 1)
    answers = W + H - 2 + 1
    return max(K, math.ceil(log_states / math.log(answers)))


def run(solver, W, H, K, fields, **kw):
    total = 0
    for gifts in fields:
        c = FakeConn(W, H, gifts)
        try:
            solver(c, W, H, K, **kw)
        except Capped:
            return 'cap'
        assert not c.state.left, "solver returned with gifts left"
        total += c.probes
    return total


def main():
    bots = [('refA', load('refbot', 'A').solve_field, {}),
            ('refB', load('refbot', 'B').solve_field, {}),
            ('refA_s2', load('refbot', 'A').solve_field, {'rng': random.Random(99)}),
            ('naive', load('naivebot').solve_field, {}),
            ('smoke', load('smoketestbot').solve_field, {})]
    print(f"{'round':>5} {'size':>9} {'K':>3} {'bound':>6} " + ' '.join(f"{b[0]:>8}" for b in bots))
    for r, (W, H, K) in enumerate(server.ROUND_PLAN, 1):
        fields = [server.generate_field(W, H, K, server.field_seed(r, f))
                  for f in range(1, server.FIELDS_PER_ROUND + 1)]
        bound = info_bound(W, H, K) * len(fields)
        res = []
        for name, fn, kw in bots:
            if name.startswith('ref'):
                fn = load('refbot', name[3]).solve_field
            res.append(run(fn, W, H, K, fields, **kw))
        print(f"{r:>5} {W:>4}x{H:<4} {K:>3} {bound:>6} " + ' '.join(f"{str(x):>8}" for x in res),
              flush=True)


if __name__ == '__main__':
    main()
