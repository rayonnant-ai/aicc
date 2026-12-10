# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        sys.exit(1)
    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('rb')

    def send_line(s):
        sock.sendall((s + '\n').encode('ascii'))

    def read_line():
        raw = f.readline()
        if not raw:
            return None
        return raw.decode('ascii', 'ignore').strip()

    send_line(name)

    W = 0
    H = 0
    K = 0

    def solve_field(fw, fh, fk):
        Wl = fw
        Hl = fh
        N = Wl * Hl
        xs = list(range(Wl)) * Hl
        ys = [yy for yy in range(Hl) for _ in range(Wl)]
        cand = bytearray(b'\x01' * N)
        stack = []
        remaining = fk
        field_done = False
        invalid = False

        def do_probe(x, y):
            nonlocal remaining, field_done, invalid
            send_line('PROBE %d %d' % (x, y))
            line = read_line()
            if line is None:
                invalid = True
                field_done = True
                return None
            parts = line.split()
            if not parts:
                invalid = True
                field_done = True
                return None
            if parts[0] == 'DIST':
                try:
                    d = int(parts[1])
                except Exception:
                    invalid = True
                    field_done = True
                    return None
                idx = y * Wl + x
                cand[idx] = 0
                if d >= 1:
                    r = d - 1
                    y_lo = y - r
                    if y_lo < 0:
                        y_lo = 0
                    y_hi = y + r
                    if y_hi >= Hl:
                        y_hi = Hl - 1
                    for yy in range(y_lo, y_hi + 1):
                        rem = r - abs(yy - y)
                        x_lo = x - rem
                        if x_lo < 0:
                            x_lo = 0
                        x_hi = x + rem
                        if x_hi >= Wl:
                            x_hi = Wl - 1
                        base = yy * Wl
                        cand[base + x_lo:base + x_hi + 1] = b'\x00' * (x_hi - x_lo + 1)
                ring = set()
                if d >= 0:
                    for dx in range(-d, d + 1):
                        xx = x + dx
                        if xx < 0 or xx >= Wl:
                            continue
                        adx = dx if dx >= 0 else -dx
                        dy = d - adx
                        yy1 = y + dy
                        if 0 <= yy1 < Hl:
                            ii = yy1 * Wl + xx
                            if cand[ii]:
                                ring.add(ii)
                        if dy != 0:
                            yy2 = y - dy
                            if 0 <= yy2 < Hl:
                                ii = yy2 * Wl + xx
                                if cand[ii]:
                                    ring.add(ii)
                return ('DIST', d, ring)
            elif parts[0] == 'FOUND':
                try:
                    left = int(parts[1])
                except Exception:
                    left = 0
                idx = y * Wl + x
                if 0 <= idx < N:
                    cand[idx] = 0
                remaining = left
                stack.clear()
                if left == 0:
                    field_done = True
                return ('FOUND', left, None)
            else:
                invalid = True
                field_done = True
                return ('INVALID', 0, None)

        def probe_with_focus(x, y, focus_before):
            res = do_probe(x, y)
            if res is not None and res[0] == 'DIST':
                d = res[1]
                ring = res[2]
                if focus_before is None:
                    stack.clear()
                    if ring:
                        stack.append(ring)
                else:
                    ff = {i for i in focus_before if cand[i]}
                    if not ff:
                        if ring:
                            stack.append(ring)
                    else:
                        pred = {i for i in ff if abs(xs[i] - x) + abs(ys[i] - y) == d}
                        if pred and len(pred) < len(ff):
                            stack.append(pred)
                        elif not pred and ring and len(ring) < len(ff):
                            stack.append(ring)
            return res

        def find_center_candidate():
            cx = Wl // 2
            cy = Hl // 2
            if cand[cy * Wl + cx]:
                return cy * Wl + cx
            max_r = Wl + Hl
            for r in range(1, max_r + 1):
                for dx in range(-r, r + 1):
                    x = cx + dx
                    if x < 0 or x >= Wl:
                        continue
                    dy = r - (dx if dx >= 0 else -dx)
                    if dy == 0:
                        y = cy
                        if 0 <= y < Hl and cand[y * Wl + x]:
                            return y * Wl + x
                    else:
                        y = cy + dy
                        if 0 <= y < Hl and cand[y * Wl + x]:
                            return y * Wl + x
                        y = cy - dy
                        if 0 <= y < Hl and cand[y * Wl + x]:
                            return y * Wl + x
            return cy * Wl + cx

        def choose_central(F):
            fl = list(F)
            if len(fl) == 1:
                return fl[0]
            fx = [xs[i] for i in fl]
            fy = [ys[i] for i in fl]
            best = fl[0]
            best_score = None
            for a in range(len(fl)):
                s = 0
                xa = fx[a]
                ya = fy[a]
                for b in range(len(fl)):
                    s += abs(fx[b] - xa) + abs(fy[b] - ya)
                score = (s, fl[a])
                if best_score is None or score < best_score:
                    best_score = score
                    best = fl[a]
            return best

        def choose_split(F):
            fl = list(F)
            fx = [xs[i] for i in fl]
            fy = [ys[i] for i in fl]
            if len(fl) <= 48:
                pool = fl
            else:
                pool_set = set()
                pool_set.add(min(fl, key=lambda i: xs[i]))
                pool_set.add(max(fl, key=lambda i: xs[i]))
                pool_set.add(min(fl, key=lambda i: ys[i]))
                pool_set.add(max(fl, key=lambda i: ys[i]))
                step = max(1, len(fl) // 16)
                by_x = sorted(fl, key=lambda i: (xs[i], ys[i]))
                by_y = sorted(fl, key=lambda i: (ys[i], xs[i]))
                by_s = sorted(fl, key=lambda i: (xs[i] + ys[i], xs[i]))
                by_d = sorted(fl, key=lambda i: (xs[i] - ys[i], xs[i]))
                for lst in (by_x, by_y, by_s, by_d):
                    pool_set.update(lst[::step])
                pool = list(pool_set)
            best = pool[0] if pool else fl[0]
            best_score = None
            m = len(fl)
            for q in pool:
                qx = xs[q]
                qy = ys[q]
                counts = {}
                for t in range(m):
                    d = abs(fx[t] - qx) + abs(fy[t] - qy)
                    counts[d] = counts.get(d, 0) + 1
                exp_sq = 0
                maxc = 0
                for v in counts.values():
                    exp_sq += v * v
                    if v > maxc:
                        maxc = v
                score = (exp_sq, maxc, q)
                if best_score is None or score < best_score:
                    best_score = score
                    best = q
            return best

        while not field_done and not invalid:
            if stack:
                new_stack = []
                for s in stack:
                    fs = {i for i in s if cand[i]}
                    if fs and fs not in new_stack:
                        new_stack.append(fs)
                stack[:] = new_stack
                if len(stack) > 24:
                    stack[:] = [stack[0]] + stack[-12:]
            if not stack:
                q = find_center_candidate()
                probe_with_focus(xs[q], ys[q], None)
                continue
            focus = stack[-1]
            if len(focus) == 1:
                q = next(iter(focus))
                probe_with_focus(xs[q], ys[q], focus)
            elif len(focus) <= 6:
                q = choose_central(focus)
                probe_with_focus(xs[q], ys[q], focus)
            else:
                q = choose_split(focus)
                probe_with_focus(xs[q], ys[q], focus)
        return not invalid

    while True:
        line = read_line()
        if line is None:
            break
        if not line:
            continue
        parts = line.split()
        if not parts:
            continue
        cmd = parts[0]
        if cmd == 'ROUND':
            try:
                W = int(parts[2])
                H = int(parts[3])
                K = int(parts[4])
            except Exception:
                pass
        elif cmd == 'FIELD':
            if W > 0 and H > 0:
                solve_field(W, H, K)
        elif cmd == 'TOURNAMENT_END':
            break
        else:
            continue
    try:
        sock.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
