"""Solvability check for ElfWorkshop (run before freezing the prompt).

For each round's instance, as the server generates it:
  - the simple lower bound (longest job, busiest station) the server logs;
  - OR-Tools CP-SAT: best makespan found, proven lower bound, whether it
    proved optimality, and the time at which it first found its final value;
  - the naive bot (non-delay dispatch) and the reference bot (tabu search,
    single core, same 27 s a bot gets).
Every schedule is re-checked with the server's own validator.

Usage: ~/.venvs/aicc-solve/bin/python solve_check.py [cpsat_seconds] [workers] [rounds...]
(the reference bot is run with the system python3.10 on one core via taskset).
"""
import json
import os
import subprocess
import sys
import time

from ortools.sat.python import cp_model

import server
import botlib

HERE = os.path.dirname(os.path.abspath(__file__))


def cpsat(jobs, M, seconds, workers):
    md = cp_model.CpModel()
    horizon = sum(p for job in jobs for _, p in job)
    starts = []
    per_machine = [[] for _ in range(M)]
    ends = []
    for job in jobs:
        prev = None
        row = []
        for m, p in job:
            s = md.NewIntVar(0, horizon, '')
            e = md.NewIntVar(0, horizon, '')
            per_machine[m].append(md.NewIntervalVar(s, p, e, ''))
            if prev is not None:
                md.Add(s >= prev)
            prev = e
            row.append(s)
        starts.append(row)
        ends.append(prev)
    for ivs in per_machine:
        md.AddNoOverlap(ivs)
    mk = md.NewIntVar(0, horizon, '')
    md.AddMaxEquality(mk, ends)
    md.Minimize(mk)

    class Track(cp_model.CpSolverSolutionCallback):
        def __init__(self):
            super().__init__()
            self.t0 = time.time()
            self.hist = []

        def on_solution_callback(self):
            self.hist.append((round(time.time() - self.t0, 2), int(self.ObjectiveValue())))

    so = cp_model.CpSolver()
    so.parameters.max_time_in_seconds = seconds
    so.parameters.num_workers = workers
    so.parameters.random_seed = 1
    cb = Track()
    st = so.Solve(md, cb)
    sched = [[so.Value(s) for s in row] for row in starts]
    best = int(so.ObjectiveValue())
    t_best = next(t for t, v in cb.hist if v == best)
    return best, int(so.BestObjectiveBound()), st == cp_model.OPTIMAL, t_best, sched


def ref_run(r):
    # Run refbot.solve in a separate single-core process for the bot's budget.
    code = (
        "import sys,json,time; sys.path.insert(0, %r); import server, refbot\n"
        "J, M = server.ROUND_PLAN[%d - 1]\n"
        "jobs = server.generate_instance(J, M, server.round_seed(%d))\n"
        "print(json.dumps(refbot.solve(jobs, M, time.monotonic() + 27.0)))\n"
    ) % (HERE, r, r)
    out = subprocess.run(['taskset', '-c', '11', 'python3.10', '-c', code],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 300
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    rounds = [int(a) for a in sys.argv[3:]] or range(1, server.N_ROUNDS + 1)
    print(f"CP-SAT {secs:.0f} s, {workers} workers; reference: 27 s on one core")
    print("round  JxM    LB    naive   ref   cpsat_best  cpsat_bound  optimal  t_best   ref_gap")
    for r in rounds:
        J, M = server.ROUND_PLAN[r - 1]
        jobs = server.generate_instance(J, M, server.round_seed(r))
        lb = server.lower_bound(jobs, M)
        naive, err = server.check_schedule(jobs, M, botlib.dispatch(jobs, M, lambda j, k: 0))
        assert err is None, err
        ref, err = server.check_schedule(jobs, M, ref_run(r))
        assert err is None, err
        best, bound, opt, t_best, sched = cpsat(jobs, M, secs, workers)
        v, err = server.check_schedule(jobs, M, sched)
        assert err is None and v == best, (err, v, best)
        print(f"{r:>5}  {J}x{M:<4} {lb:>5} {naive:>7} {ref:>5} {best:>11} {bound:>12}  "
              f"{str(opt):>7} {t_best:>7.1f}s {100 * (ref - best) / best:>7.2f}%", flush=True)


if __name__ == '__main__':
    main()
