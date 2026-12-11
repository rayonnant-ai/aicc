"""Naive baseline: non-delay dispatch, ties broken by job index. No search."""
import botlib

if __name__ == '__main__':
    botlib.run(lambda jobs, M, deadline: botlib.dispatch(jobs, M, key=lambda j, k: 0))
