"""Naive bot: greedy hill-climb. From the current cell, step to the first neighbour that
lowers the distance; a found gift restarts the climb from that cell."""
import botlib

STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def solve_field(c, W, H, K):
    left = K
    p = (W // 2, H // 2)
    d = c.probe(*p)
    while left:
        if d == 0:
            left -= 1
            if not left:
                return
            q = (p[0] + 1, p[1]) if p[0] + 1 < W else (p[0] - 1, p[1])
            p, d = q, c.probe(*q)
            continue
        for dx, dy in STEPS:
            q = (p[0] + dx, p[1] + dy)
            if 0 <= q[0] < W and 0 <= q[1] < H:
                d2 = c.probe(*q)
                if d2 < d:
                    p, d = q, d2
                    break


if __name__ == '__main__':
    botlib.run(solve_field)
