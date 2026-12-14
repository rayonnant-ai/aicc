"""Smoke test: decimal Horner construction for every target. Always valid,
very expensive (often above the penalty)."""
import botlib

if __name__ == '__main__':
    botlib.run(lambda d, targets, deadline: [botlib.horner10(d, N) for N in targets])
