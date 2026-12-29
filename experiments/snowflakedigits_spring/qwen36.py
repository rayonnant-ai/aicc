# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
import socket
import os
import sys
import time
from fractions import Fraction

def solve_round(d, targets, time_limit=25.0):
    start = time.time()
    MAX_COST = 12
    best = {}
    by_cost = [set() for _ in range(MAX_COST + 1)]

    for k in range(1, 13):
        val = int(str(d) * k)
        expr = str(d) * k
        f = Fraction(val)
        if f not in best or k < best[f][0]:
            best[f] = (k, expr)
            by_cost[k].add(f)

    by_cost_list = [list(s) for s in by_cost]

    for c in range(2, MAX_COST + 1):
        if time.time() - start > time_limit:
            break
        for c1 in range(1, c // 2 + 1):
            if time.time() - start > time_limit:
                break
            c2 = c - c1
            list1 = by_cost_list[c1]
            list2 = by_cost_list[c2]
            if len(list1) * len(list2) > 40000:
                list1 = list1[:150]
                list2 = list2[:250]

            for v1 in list1:
                e1 = best[v1][1]
                for v2 in list2:
                    e2 = best[v2][1]

                    nv = v1 + v2
                    if abs(nv.numerator) <= 10**60 and abs(nv.denominator) <= 10**60:
                        if nv not in best or c < best[nv][0]:
                            best[nv] = (c, f"({e1}+{e2})")
                            by_cost[c].add(nv)

                    nv = v1 - v2
                    if abs(nv.numerator) <= 10**60 and abs(nv.denominator) <= 10**60:
                        if nv not in best or c < best[nv][0]:
                            best[nv] = (c, f"({e1}-{e2})")
                            by_cost[c].add(nv)

                    nv = v1 * v2
                    if abs(nv.numerator) <= 10**60 and abs(nv.denominator) <= 10**60:
                        if nv not in best or c < best[nv][0]:
                            best[nv] = (c, f"({e1}*{e2})")
                            by_cost[c].add(nv)

                    if v2 != 0:
                        nv = v1 / v2
                        if abs(nv.numerator) <= 10**60 and abs(nv.denominator) <= 10**60:
                            if nv not in best or c < best[nv][0]:
                                best[nv] = (c, f"({e1}/{e2})")
                                by_cost[c].add(nv)

                    if v2.denominator == 1:
                        exp = v2.numerator
                        if -64 <= exp <= 64:
                            if v1 == 0 and exp < 0:
                                continue
                            try:
                                nv = v1 ** exp
                                if abs(nv.numerator) <= 10**60 and abs(nv.denominator) <= 10**60:
                                    if nv not in best or c < best[nv][0]:
                                        best[nv] = (c, f"({e1}^{e2})")
                                        by_cost[c].add(nv)
                            except Exception:
                                pass

        if len(by_cost[c]) > 10000:
            by_cost[c] = set(list(by_cost[c])[:8000])
        by_cost_list[c] = list(by_cost[c])

    results = []
    for t in targets:
        ft = Fraction(t)
        if ft in best:
            results.append(best[ft][1])
        else:
            results.append(str(d))
    return results

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    f = sock.makefile('r', encoding='ascii')
    sock.sendall((botname + '\n').encode('ascii'))

    while True:
        line = f.readline()
        if not line:
            break
        line = line.strip()
        if line.startswith('ROUND'):
            parts = line.split()
            r = int(parts[1])
            d = int(parts[2])
            n = int(parts[3])
            targets = []
            for _ in range(n):
                tline = f.readline().strip()
                targets.append(int(tline.split()[2]))

            exprs = solve_round(d, targets)
            for i, expr in enumerate(exprs):
                sock.sendall(f"EXPR {r} {i} {expr}\n".encode('ascii'))

            reply = f.readline().strip()
            while True:
                next_line = f.readline()
                if not next_line:
                    break
                next_line = next_line.strip()
                if next_line.startswith('END_ROUND'):
                    break
                if next_line == 'TOURNAMENT_END':
                    sock.close()
                    return
        elif line == 'TOURNAMENT_END':
            break

    sock.close()

if __name__ == '__main__':
    main()
