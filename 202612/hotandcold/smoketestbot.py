"""Smoke-test bot: probe (0, 0); the nearest gift lies on the diagonal x + y = d, so walk
that diagonal until it is found; repeat. Correct but slow, so it exceeds the probe cap on
large fields."""
import botlib


def solve_field(c, W, H, K):
    for _ in range(K):
        d = c.probe(0, 0)
        if d == 0:
            continue
        for x in range(max(0, d - (H - 1)), min(W - 1, d) + 1):
            if c.probe(x, d - x) == 0:
                break
        else:
            raise RuntimeError("diagonal exhausted without a gift")


if __name__ == '__main__':
    botlib.run(solve_field)
