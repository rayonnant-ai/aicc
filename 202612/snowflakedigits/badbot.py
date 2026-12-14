"""Fault injection. BADMODE selects the fault:
timeout     never answers
malformed   first line has two spaces after EXPR
wrong_index numbers the first line 1 instead of 0
badexpr     invalid expressions on targets 0-7 (unary minus, wrong digit,
            div by zero, big power, bad exponent, too long, syntax, wrong
            value), valid on the rest: penalties, round still OK
allwrong    every expression is valid but has the wrong value
partial     answers the first 5 targets, then waits past the 30 s
quit        hangs up halfway through the answer
crlf        ends lines with \\r\\n
huge        sends one 100 kB line
spam        answers correctly, then floods 2 MB between rounds
late        answers odd rounds 31 s late (timeout); its late lines must be
            discarded in the next round, which it answers on time
"""
import os
import socket
import time

import botlib

MODE = os.environ.get('BADMODE', 'timeout')


def main():
    name = os.environ['BOTNAME']
    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((name + '\n').encode())
    f = sock.makefile('r', encoding='ascii', newline='\n')
    while True:
        line = f.readline()
        if not line or line.startswith('TOURNAMENT_END'):
            return
        if not line.startswith('ROUND'):
            continue
        _, r, d, n = line.split()
        d, n = int(d), int(n)
        targets = [int(f.readline().split()[2]) for _ in range(n)]
        exprs = [botlib.horner10(d, N) for N in targets]
        D = str(d)
        if MODE == 'timeout':
            continue
        if MODE == 'badexpr':
            o = str(d % 9 + 1)
            exprs[:8] = ['-' + D, o, D + '/(' + D + '-' + D + ')', D * 30 + '^' + D,
                         D + '^(' + D + '/' + D * 2 + ')', '(' * 250 + D + ')' * 250,
                         D + D[0] + '(' + D + ')', D]
        if MODE == 'allwrong':
            exprs = [D for _ in targets]
        rows = [f"EXPR {r} {i} {e}" for i, e in enumerate(exprs)]
        if MODE == 'malformed':
            rows[0] = f"EXPR  {r} 0 {exprs[0]}"
        elif MODE == 'wrong_index':
            rows[0] = f"EXPR {r} 1 {exprs[0]}"
        elif MODE == 'partial':
            sock.sendall(''.join(x + '\n' for x in rows[:5]).encode())
            time.sleep(31)
            continue
        elif MODE == 'quit':
            half = '\n'.join(rows[:n // 2]) + '\n' + rows[n // 2][:5]
            sock.sendall(half.encode())
            sock.close()
            return
        elif MODE == 'crlf':
            sock.sendall(''.join(x + '\r\n' for x in rows).encode())
            continue
        elif MODE == 'late' and int(r) % 2 == 1:
            time.sleep(31)
        elif MODE == 'huge':
            sock.sendall(f"EXPR {r} 0 ".encode() + b"7" * 100_000 + b"\n")
            continue
        sock.sendall(''.join(x + '\n' for x in rows).encode())
        if MODE == 'spam':
            time.sleep(0.5)
            try:
                sock.sendall(b"junk\n" * 400_000)
            except OSError:
                return


if __name__ == '__main__':
    main()
