"""Smoke test: run the jobs one after another, never two at once. Always
valid, makespan = sum of all durations."""
import botlib


def serial(jobs, M, deadline):
    t = 0
    starts = []
    for job in jobs:
        row = []
        for m, p in job:
            row.append(t)
            t += p
        starts.append(row)
    return starts


if __name__ == '__main__':
    botlib.run(serial)
