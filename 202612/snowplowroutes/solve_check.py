"""Solvability check for SnowplowRoutes (run before freezing the prompt).

For each round's map, as the server generates it:
  - the simple lower bound the server logs;
  - OR-Tools CP-SAT on an exact model (per plow: integer traversals per
    direction, plow flags, flow balance, single-commodity flow for
    connectivity to the depot): best makespan, proven bound, whether it proved
    optimality, and when it first found its final value;
  - optionally a hint (routes from a file of ROUTE lines) to warm-start it.
Every solution is turned into move strings and re-checked with the server's
own validator.

Usage: [HINT_SECONDS=27] ~/.venvs/aicc-solve/bin/python solve_check.py SECONDS WORKERS ROUND...
(HINT_SECONDS > 0 warm-starts CP-SAT from a refsolver run of that length.)
"""
import json
import sys
import time
from collections import defaultdict

from ortools.sat.python import cp_model

import server

HINT_SECONDS = float(__import__('os').environ.get('HINT_SECONDS', '0'))
DIRS = {(0, 1): 'N', (1, 0): 'E', (0, -1): 'S', (-1, 0): 'W'}
MAX_T = 2   # an optimal route never needs to drive one direction of a street more than twice


def solve(W, H, P, depot, streets, seconds, workers, hint=None):
    md = cp_model.CpModel()
    nodes = [(x, y) for x in range(W) for y in range(H)]
    N = len(nodes)
    arcs = []   # (street index, tail, head)
    for i, (x1, y1, x2, y2, _, _) in enumerate(streets):
        arcs.append((i, (x1, y1), (x2, y2)))
        arcs.append((i, (x2, y2), (x1, y1)))
    req = [i for i, s in enumerate(streets) if s[5]]
    horizon = sum(2 * s[4] * MAX_T * 2 for s in streets)
    mk = md.NewIntVar(server.lower_bound(depot, streets, P), horizon, 'mk')
    T, Pl, costs = [], [], []
    for k in range(P):
        t = [md.NewIntVar(0, MAX_T, '') for _ in arcs]
        p = {i: md.NewBoolVar('') for i in req}
        f = [md.NewIntVar(0, N, '') for _ in arcs]
        y = {n: md.NewBoolVar('') for n in nodes}
        out_t, in_t = defaultdict(list), defaultdict(list)
        out_f, in_f = defaultdict(list), defaultdict(list)
        for a, (i, u, v) in enumerate(arcs):
            out_t[u].append(t[a]); in_t[v].append(t[a])
            out_f[u].append(f[a]); in_f[v].append(f[a])
            md.Add(t[a] <= MAX_T * y[u])
            md.Add(f[a] <= N * t[a])
        for n in nodes:
            md.Add(sum(out_t[n]) == sum(in_t[n]))
            if n != depot:
                md.Add(sum(in_f[n]) - sum(out_f[n]) == y[n])
        md.Add(y[depot] == 1)
        for i in req:
            md.Add(p[i] <= t[2 * i] + t[2 * i + 1])
        c = sum(streets[i][4] * t[a] for a, (i, _, _) in enumerate(arcs)) + \
            sum(streets[i][4] * p[i] for i in req)
        cv = md.NewIntVar(0, horizon, '')
        md.Add(cv == c)
        md.Add(cv <= mk)
        T.append(t); Pl.append(p); costs.append(cv)
    for i in req:
        md.AddBoolOr([Pl[k][i] for k in range(P)])
    for k in range(P - 1):
        md.Add(costs[k] >= costs[k + 1])   # symmetry: plows sorted by cost
    md.Minimize(mk)
    if hint:
        # Warm start from the reference routes: traversal counts and plow
        # flags per plow, plows sorted by cost to match the symmetry rule.
        index = server.build_index(streets)
        _, hcosts, _ = server.check_routes(depot, streets, index, hint)
        for k, route in enumerate(sorted(hint, key=lambda r: -hcosts[hint.index(r)])):
            cnt = defaultdict(int)
            x, y = depot
            for ch in route:
                dx, dy = server.MOVES[ch.upper()]
                i = index[((x, y), (x + dx, y + dy))]
                cnt[2 * i + (0 if (streets[i][0], streets[i][1]) == (x, y) else 1)] += 1
                if ch.isupper() and i in Pl[k]:
                    md.AddHint(Pl[k][i], 1)
                x, y = x + dx, y + dy
            for a in range(len(arcs)):
                md.AddHint(T[k][a], min(MAX_T, cnt[a]))

    class Track(cp_model.CpSolverSolutionCallback):
        def __init__(self):
            super().__init__()
            self.t0 = time.time()
            self.hist = []

        def on_solution_callback(self):
            self.hist.append((round(time.time() - self.t0, 2), int(self.ObjectiveValue())))

    sol = cp_model.CpSolver()
    sol.parameters.max_time_in_seconds = seconds
    sol.parameters.num_workers = workers
    sol.parameters.repair_hint = bool(hint)
    tr = Track()
    t0 = time.time()
    st = sol.Solve(md, tr)
    wall = time.time() - t0
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return dict(status=sol.StatusName(st), wall=round(wall, 1))
    routes = []
    for k in range(P):
        mult = [sol.Value(T[k][a]) for a in range(len(arcs))]
        plow = {i for i in req if sol.Value(Pl[k][i])}
        routes.append(euler(depot, arcs, mult, plow))
    return dict(status=sol.StatusName(st), best=int(sol.ObjectiveValue()),
                bound=int(sol.BestObjectiveBound()), wall=round(wall, 1),
                first_final=next(t for t, v in tr.hist if v == tr.hist[-1][1]) if tr.hist else None,
                hist=tr.hist[-6:], routes=routes)


def euler(depot, arcs, mult, plow):
    """Hierholzer on the chosen directed arcs; the first traversal of each
    street in `plow` is written uppercase."""
    out = defaultdict(list)
    for a, (i, u, v) in enumerate(arcs):
        out[u].extend([(v, i)] * mult[a])
    if not out[depot]:
        return ''
    stack, path = [(depot, None)], []
    while stack:
        u, i = stack[-1]
        if out[u]:
            stack.append(out[u].pop())
        else:
            path.append(stack.pop())
    path.reverse()
    moves, prev, todo = [], depot, set(plow)
    for v, i in path[1:]:
        ch = DIRS[(v[0] - prev[0], v[1] - prev[1])]
        if i in todo:
            todo.discard(i)
            ch = ch.upper()
        else:
            ch = ch.lower()
        moves.append(ch)
        prev = v
    assert not todo, "plowed street not on the route"
    return ''.join(moves)


def main():
    seconds, workers = float(sys.argv[1]), int(sys.argv[2])
    rounds = [int(a) for a in sys.argv[3:]] or range(1, server.N_ROUNDS + 1)
    for r in rounds:
        W, H, P, Q = server.ROUND_PLAN[r - 1]
        depot, streets = server.generate_map(W, H, P, Q, server.round_seed(r))
        lb = server.lower_bound(depot, streets, P)
        hint = None
        if HINT_SECONDS:
            import refsolver
            _, hint, _ = refsolver.solve(W, H, P, depot, streets, HINT_SECONDS)
            line_ref = server.check_routes(depot, streets, server.build_index(streets), hint)[0]
        res = solve(W, H, P, depot, streets, seconds, workers, hint)
        line = dict(round=r, W=W, H=H, P=P, Q=Q, streets=len(streets),
                    required=sum(s[5] for s in streets), simple_lb=lb,
                    **{k: v for k, v in res.items() if k != 'routes'})
        if hint:
            line['ref_hint'] = line_ref
        if 'routes' in res:
            mkv, costs, err = server.check_routes(depot, streets, server.build_index(streets),
                                                  res['routes'])
            line['validator'] = mkv if err is None else f"INVALID {err}"
        print(json.dumps(line), flush=True)


if __name__ == '__main__':
    main()
