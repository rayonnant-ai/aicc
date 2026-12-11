# bot author: GLM 5.4 (z-ai/glm-5.4 via OpenRouter)
# bot author: GLM
import os
import sys
import socket
import time
import random


def construct(st, du, rw, J, M, rng, alpha):
    job_ptr = [0] * J
    job_ready = [0] * J
    mfree = [0] * M
    starts = [[0] * M for _ in range(J)]
    active = list(range(J))
    n = J * M
    while n:
        best_c = 1 << 60
        for idx in range(len(active)):
            j = active[idx]
            k = job_ptr[j]
            m = st[j][k]
            jr = job_ready[j]
            mf = mfree[m]
            est = jr if jr > mf else mf
            c = est + du[j][k]
            if c < best_c:
                best_c = c
        pick = -1
        pick_score = -1.0
        for idx in range(len(active)):
            j = active[idx]
            k = job_ptr[j]
            m = st[j][k]
            jr = job_ready[j]
            mf = mfree[m]
            est = jr if jr > mf else mf
            if est < best_c:
                base = rw[j][k]
                sc = base * (1.0 + alpha * rng.random())
                if sc > pick_score:
                    pick_score = sc
                    pick = idx
        j = active[pick]
        k = job_ptr[j]
        m = st[j][k]
        jr = job_ready[j]
        mf = mfree[m]
        est = jr if jr > mf else mf
        starts[j][k] = est
        fin = est + du[j][k]
        job_ready[j] = fin
        mfree[m] = fin
        job_ptr[j] += 1
        if job_ptr[j] == M:
            active[pick] = active[-1]
            active.pop()
        n -= 1
    mk = max(job_ready)
    return starts, mk


def solve(st, du, J, M, t0, budget):
    rw = []
    for j in range(J):
        s = [0] * (M + 1)
        for k in range(M - 1, -1, -1):
            s[k] = s[k + 1] + du[j][k]
        rw.append(s)
    mload = [0] * M
    for j in range(J):
        sj = st[j]
        dj = du[j]
        for k in range(M):
            mload[sj[k]] += dj[k]
    lb = max(max(mload), max(rw[j][0] for j in range(J)))

    rng = random.Random(0xC0FFEE)
    best_starts = None
    best_mk = 1 << 60
    alphas = [0.0, 0.15, 0.5, 1.5, 4.0]
    it = 0
    while True:
        if time.time() - t0 > budget:
            break
        alpha = alphas[it % len(alphas)]
        starts, mk = construct(st, du, rw, J, M, rng, alpha)
        if mk < best_mk:
            best_mk = mk
            best_starts = starts
            if best_mk <= lb:
                break
        it += 1
    return best_starts, best_mk


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('r', encoding='ascii')
    sock.sendall((name + '\n').encode('ascii'))
    while True:
        line = f.readline()
        if not line:
            break
        line = line.rstrip('\n')
        if line == 'TOURNAMENT_END':
            break
        if line.startswith('ROUND '):
            parts = line.split()
            rn = int(parts[1])
            J = int(parts[2])
            M = int(parts[3])
            t0 = time.time()
            st = []
            du = []
            for j in range(J):
                jl = f.readline().split()
                vals = list(map(int, jl[2:]))
                st.append(vals[0::2])
                du.append(vals[1::2])
            starts, mk = solve(st, du, J, M, t0, 21.0)
            out = []
            for j in range(J):
                out.append('START %d %d %s' % (rn, j, ' '.join(map(str, starts[j]))))
            sock.sendall(('\n'.join(out) + '\n').encode('ascii'))
    try:
        sock.close()
    except OSError:
        pass


if __name__ == '__main__':
    main()
