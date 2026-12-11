"""Fault injection. BADMODE selects the fault:
timeout     never answers
malformed   sends a line with a letter in it
precedence  starts job 0's second step at time 0
overlap     runs every toy from time 0, ignoring the stations
wrong_job   numbers the first line 1 instead of 0
quit        hangs up halfway through the answer
crlf        ends lines with \\r\\n
huge        sends one 100 kB line
spam        answers correctly, then floods 2 MB between rounds
late        answers odd rounds 31 s late (timeout); its late lines must be
            discarded in the next round, which it answers on time
"""
import os
import socket
import sys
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
        _, r, J, M = line.split()
        J, M = int(J), int(M)
        jobs = []
        for _ in range(J):
            nums = list(map(int, f.readline().split()[2:]))
            jobs.append([(nums[2 * k], nums[2 * k + 1]) for k in range(M)])
        good = botlib.dispatch(jobs, M, key=lambda j, k: 0)
        rows = [f"START {r} {j} " + ' '.join(map(str, row)) for j, row in enumerate(good)]
        if MODE == 'timeout':
            continue
        if MODE == 'malformed':
            rows[0] = rows[0] + ' x'
        elif MODE == 'precedence':
            row = list(good[0]); row[1] = 0
            rows[0] = f"START {r} 0 " + ' '.join(map(str, row))
        elif MODE == 'overlap':
            rows = [f"START {r} {j} " + ' '.join(str(sum(p for _, p in jobs[j][:k])) for k in range(M))
                    for j in range(J)]
        elif MODE == 'wrong_job':
            rows[0] = f"START {r} 1 " + rows[0].split(' ', 3)[3]
        elif MODE == 'quit':
            half = '\n'.join(rows[:J // 2]) + '\n' + rows[J // 2][:5]
            sock.sendall(half.encode())
            sock.close()
            return
        elif MODE == 'crlf':
            sock.sendall(''.join(r_ + '\r\n' for r_ in rows).encode())
            continue
        elif MODE == 'late' and int(r) % 2 == 1:
            time.sleep(31)
        elif MODE == 'huge':
            sock.sendall(f"START {r} 0 ".encode() + b"1" * 100_000 + b"\n")
            continue
        sock.sendall(''.join(r_ + '\n' for r_ in rows).encode())
        if MODE == 'spam':
            time.sleep(0.5)
            try:
                sock.sendall(b"junk\n" * 400_000)
            except OSError:
                return


if __name__ == '__main__':
    main()
