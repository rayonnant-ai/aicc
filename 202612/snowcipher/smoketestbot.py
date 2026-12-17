"""Smoke test: always answers the identity key a..z at once. Always valid,
scores only letters that happen to map to themselves."""
import botlib


def solve(mode, cipher, deadline):
    return 'abcdefghijklmnopqrstuvwxyz'


if __name__ == '__main__':
    botlib.run(solve)
