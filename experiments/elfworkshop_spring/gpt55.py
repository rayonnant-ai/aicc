# bot author: ChatGPT GPT-5.5 (openai/gpt-5.5 via OpenRouter)
# bot author: OpenAI o3

import os
import random
import socket
import sys
import time


INF = 10 ** 18


class JobShopSolver:
    def __init__(self, round_num, jobs, j_count, m_count):
        self.round_num = round_num
        self.J = j_count
        self.M = m_count
        self.N = j_count * m_count

        self.machine = [0] * self.N
        self.duration = [0] * self.N
        self.job_succ = [-1] * self.N
        self.base_indeg = [0] * self.N
        self.rem_work = [0] * self.N

        machine_load = [0] * m_count
        max_job_load = 0

        seed = (round_num * 1000003 + j_count * 9176 + m_count * 101) & 0xFFFFFFFF

        for j in range(j_count):
            total = 0
            for k in range(m_count):
                m, p = jobs[j][k]
                op = j * m_count + k
                self.machine[op] = m
                self.duration[op] = p
                machine_load[m] += p
                total += p
                if k + 1 < m_count:
                    self.job_succ[op] = op + 1
                if k > 0:
                    self.base_indeg[op] = 1
                seed = ((seed * 1103515245 + 12345 + m * 1009 + p * 9173 + op) & 0xFFFFFFFF)
            if total > max_job_load:
                max_job_load = total

        for j in range(j_count):
            running = 0
            for k in range(m_count - 1, -1, -1):
                op = j * m_count + k
                running += self.duration[op]
                self.rem_work[op] = running

        self.lower_bound = max(max_job_load, max(machine_load))
        self.rng = random.Random(seed)

    def compute_schedule(self, seqs):
        n = self.N
        dur = self.duration
        job_succ = self.job_succ

        indeg = self.base_indeg[:]
        mach_succ = [-1] * n

        for seq in seqs:
            prev = -1
            for op in seq:
                if prev != -1:
                    indeg[op] += 1
                    mach_succ[prev] = op
                prev = op

        start = [0] * n
        q = [0] * n
        head = 0
        tail_q = 0

        for op in range(n):
            if indeg[op] == 0:
                q[tail_q] = op
                tail_q += 1

        max_finish = 0

        while head < tail_q:
            op = q[head]
            head += 1
            finish = start[op] + dur[op]
            if finish > max_finish:
                max_finish = finish

            succ = job_succ[op]
            if succ != -1:
                if finish > start[succ]:
                    start[succ] = finish
                indeg[succ] -= 1
                if indeg[succ] == 0:
                    q[tail_q] = succ
                    tail_q += 1

            succ = mach_succ[op]
            if succ != -1:
                if finish > start[succ]:
                    start[succ] = finish
                indeg[succ] -= 1
                if indeg[succ] == 0:
                    q[tail_q] = succ
                    tail_q += 1

        if tail_q != n:
            return None

        tail_after = [0] * n
        for idx in range(n - 1, -1, -1):
            op = q[idx]
            best = 0

            succ = job_succ[op]
            if succ != -1:
                val = dur[succ] + tail_after[succ]
                if val > best:
                    best = val

            succ = mach_succ[op]
            if succ != -1:
                val = dur[succ] + tail_after[succ]
                if val > best:
                    best = val

            tail_after[op] = best

        return max_finish, start, tail_after

    def simple_sequence(self):
        j_count = self.J
        m_count = self.M
        mach = self.machine
        dur = self.duration

        seqs = [[] for _ in range(m_count)]
        job_ready = [0] * j_count
        machine_ready = [0] * m_count

        for j in range(j_count):
            for k in range(m_count):
                op = j * m_count + k
                m = mach[op]
                s = job_ready[j] if job_ready[j] > machine_ready[m] else machine_ready[m]
                f = s + dur[op]
                job_ready[j] = f
                machine_ready[m] = f
                seqs[m].append(op)

        return seqs

    def priority_key(self, rule, j, k, op, est):
        p = self.duration[op]
        rem = self.rem_work[op]
        tail = rem - p
        ready_bias = est
        ops_left = self.M - k

        if rule == 0:
            return (-rem, p, est, j)
        if rule == 1:
            return (p, -rem, est, j)
        if rule == 2:
            return (-p, -rem, est, j)
        if rule == 3:
            return (rem, p, est, j)
        if rule == 4:
            return (-ops_left, p, est, j)
        if rule == 5:
            return (ready_bias, p, -rem, j)
        if rule == 6:
            return (est + p, p, -rem, j)
        if rule == 7:
            return (-tail, p, est, j)
        if rule == 8:
            return (tail, p, est, j)
        if rule == 9:
            return (est, -rem, p, j)
        if rule == 10:
            return (-(rem / p), p, est, j)
        return (-j, p, est)

    def make_weights(self):
        rng = self.rng
        return (
            rng.uniform(-3.0, 3.0),
            rng.uniform(-0.35, 0.35),
            rng.uniform(-0.35, 0.35),
            rng.uniform(-0.08, 0.08),
            rng.uniform(-0.08, 0.08),
            rng.uniform(-8.0, 8.0),
            rng.uniform(0.0, 20.0),
        )

    def dispatch_sequence(self, rule=0, weights=None):
        j_count = self.J
        m_count = self.M
        n = self.N
        mach = self.machine
        dur = self.duration
        rem_work = self.rem_work
        rng = self.rng
        random_mode = weights is not None

        next_step = [0] * j_count
        job_ready = [0] * j_count
        machine_ready = [0] * m_count
        seqs = [[] for _ in range(m_count)]

        for _ in range(n):
            min_ect = INF
            target_m = 0

            for j in range(j_count):
                k = next_step[j]
                if k < m_count:
                    op = j * m_count + k
                    m = mach[op]
                    est = job_ready[j] if job_ready[j] > machine_ready[m] else machine_ready[m]
                    ect = est + dur[op]
                    if ect < min_ect or (random_mode and ect == min_ect and rng.random() < 0.5):
                        min_ect = ect
                        target_m = m

            best_j = -1
            best_value = None

            for j in range(j_count):
                k = next_step[j]
                if k >= m_count:
                    continue
                op = j * m_count + k
                if mach[op] != target_m:
                    continue
                est = job_ready[j] if job_ready[j] > machine_ready[target_m] else machine_ready[target_m]
                if est >= min_ect:
                    continue

                if random_mode:
                    p = dur[op]
                    rem = rem_work[op]
                    tail = rem - p
                    w = weights
                    value = (
                        w[0] * p
                        + w[1] * rem
                        + w[2] * tail
                        + w[3] * est
                        + w[4] * job_ready[j]
                        + w[5] * (m_count - k)
                        + w[6] * rng.random()
                    )
                else:
                    value = self.priority_key(rule, j, k, op, est)

                if best_j < 0 or value < best_value:
                    best_value = value
                    best_j = j

            if best_j < 0:
                for j in range(j_count):
                    if next_step[j] < m_count:
                        best_j = j
                        break

            k = next_step[best_j]
            op = best_j * m_count + k
            m = mach[op]
            s = job_ready[best_j] if job_ready[best_j] > machine_ready[m] else machine_ready[m]
            f = s + dur[op]
            job_ready[best_j] = f
            machine_ready[m] = f
            next_step[best_j] = k + 1
            seqs[m].append(op)

        return seqs

    def critical_blocks(self, seqs, res):
        makespan, start, tail_after = res
        dur = self.duration
        blocks = []

        for m, seq in enumerate(seqs):
            ln = len(seq)
            i = 0
            while i < ln - 1:
                a = seq[i]
                b = seq[i + 1]
                fa = start[a] + dur[a]
                if fa == start[b] and fa + dur[b] + tail_after[b] == makespan:
                    l = i
                    i += 1
                    while i < ln - 1:
                        a = seq[i]
                        b = seq[i + 1]
                        fa = start[a] + dur[a]
                        if fa == start[b] and fa + dur[b] + tail_after[b] == makespan:
                            i += 1
                        else:
                            break
                    blocks.append((m, l, i))
                else:
                    i += 1

        return blocks

    @staticmethod
    def apply_move(seqs, move):
        kind, m, i, j = move
        seq = seqs[m]
        if kind == 0:
            seq[i], seq[j] = seq[j], seq[i]
        elif kind == 1:
            op = seq.pop(i)
            seq.insert(j, op)
        else:
            op = seq.pop(j)
            seq.insert(i, op)

    @staticmethod
    def undo_move(seqs, move):
        kind, m, i, j = move
        seq = seqs[m]
        if kind == 0:
            seq[i], seq[j] = seq[j], seq[i]
        elif kind == 1:
            op = seq.pop(j)
            seq.insert(i, op)
        else:
            op = seq.pop(i)
            seq.insert(j, op)

    def descent_moves(self, seqs, res):
        moves = []
        seen = set()

        for m, l, r in self.critical_blocks(seqs, res):
            for i in range(l, r):
                mv = (0, m, i, i + 1)
                if mv not in seen:
                    seen.add(mv)
                    moves.append(mv)
            if r - l >= 2:
                mv = (1, m, l, r)
                if mv not in seen:
                    seen.add(mv)
                    moves.append(mv)
                mv = (2, m, l, r)
                if mv not in seen:
                    seen.add(mv)
                    moves.append(mv)

        return moves

    def adjacent_moves(self, seqs, res):
        moves = []
        seen = set()

        for m, l, r in self.critical_blocks(seqs, res):
            for i in range(l, r):
                mv = (0, m, i, i + 1)
                if mv not in seen:
                    seen.add(mv)
                    moves.append(mv)

        return moves

    def local_descent(self, seqs, res, deadline, max_iters):
        if res is None:
            res = self.compute_schedule(seqs)
            if res is None:
                return None, seqs

        it = 0
        while it < max_iters and time.monotonic() < deadline:
            it += 1
            current_ms = res[0]
            moves = self.descent_moves(seqs, res)
            if not moves:
                break

            best_ms = current_ms
            best_move = None
            best_res = None

            for idx, mv in enumerate(moves):
                if (idx & 7) == 0 and time.monotonic() >= deadline:
                    break
                self.apply_move(seqs, mv)
                cand = self.compute_schedule(seqs)
                self.undo_move(seqs, mv)

                if cand is not None and cand[0] < best_ms:
                    best_ms = cand[0]
                    best_move = mv
                    best_res = cand

            if best_move is None:
                break

            self.apply_move(seqs, best_move)
            res = best_res

            if res[0] <= self.lower_bound:
                break

        return res, seqs

    def tabu_search(self, seqs, res, deadline, max_iters=2000, max_no_improve=250):
        if res is None:
            res = self.compute_schedule(seqs)
            if res is None:
                return None, seqs

        rng = self.rng
        best_res = res
        best_seq = [s[:] for s in seqs]
        best_ms = res[0]
        tabu = {}
        it = 0
        no_improve = 0
        tenure_base = 7 + int((self.J + self.M) ** 0.5)

        while it < max_iters and no_improve < max_no_improve and time.monotonic() < deadline:
            moves = self.adjacent_moves(seqs, res)
            if not moves:
                break

            chosen = None
            chosen_res = None
            chosen_ms = INF
            any_move = None
            any_res = None
            any_ms = INF
            chosen_pair = None

            for idx, mv in enumerate(moves):
                if (idx & 7) == 0 and time.monotonic() >= deadline:
                    break

                _, m, i, j = mv
                a = seqs[m][i]
                b = seqs[m][j]

                self.apply_move(seqs, mv)
                cand = self.compute_schedule(seqs)
                self.undo_move(seqs, mv)

                if cand is None:
                    continue

                ms = cand[0]
                if ms < any_ms:
                    any_ms = ms
                    any_move = mv
                    any_res = cand

                key = (a, b)
                is_tabu = tabu.get(key, -1) > it
                if (not is_tabu) or ms < best_ms:
                    if ms < chosen_ms:
                        chosen_ms = ms
                        chosen = mv
                        chosen_res = cand
                        chosen_pair = (a, b)

            if chosen is None:
                chosen = any_move
                chosen_res = any_res
                chosen_ms = any_ms
                if chosen is not None:
                    _, m, i, j = chosen
                    chosen_pair = (seqs[m][i], seqs[m][j])

            if chosen is None or chosen_res is None:
                break

            self.apply_move(seqs, chosen)
            it += 1

            if chosen_pair is not None:
                a, b = chosen_pair
                tabu[(b, a)] = it + tenure_base + rng.randrange(tenure_base + 1)

            res = chosen_res

            if chosen_ms < best_ms:
                best_ms = chosen_ms
                best_res = chosen_res
                best_seq = [s[:] for s in seqs]
                no_improve = 0
                if best_ms <= self.lower_bound:
                    break
            else:
                no_improve += 1

        return best_res, best_seq

    def solve(self, deadline):
        candidates = []
        best_ms = INF
        best_seq = None
        best_start = None

        def consider(seq, res):
            nonlocal best_ms, best_seq, best_start
            if res is None:
                return
            candidates.append((res[0], seq, res))
            if res[0] < best_ms:
                best_ms = res[0]
                best_seq = [s[:] for s in seq]
                best_start = res[1]

        seq = self.simple_sequence()
        consider(seq, self.compute_schedule(seq))

        for rule in range(12):
            if time.monotonic() > deadline - 0.2:
                break
            seq = self.dispatch_sequence(rule=rule)
            consider(seq, self.compute_schedule(seq))

        raw_random = 20 if self.N >= 800 else 35
        for _ in range(raw_random):
            if time.monotonic() > deadline - 0.2:
                break
            seq = self.dispatch_sequence(weights=self.make_weights())
            consider(seq, self.compute_schedule(seq))

        candidates.sort(key=lambda x: x[0])

        top_count = 8 if self.N >= 800 else 12
        slice_time = 0.45 if self.N >= 800 else 0.70

        for _, seq0, res0 in candidates[:top_count]:
            if best_ms <= self.lower_bound or time.monotonic() > deadline - 0.25:
                break
            seq = [s[:] for s in seq0]
            sub_deadline = min(deadline, time.monotonic() + slice_time)
            res, seq = self.local_descent(seq, res0, sub_deadline, 80)
            if res is not None and res[0] < best_ms:
                best_ms = res[0]
                best_seq = [s[:] for s in seq]
                best_start = res[1]

        did_main_tabu = False

        while time.monotonic() < deadline - 0.15 and best_ms > self.lower_bound:
            remaining = deadline - time.monotonic()
            if remaining <= 0.2:
                break

            if not did_main_tabu and best_seq is not None:
                did_main_tabu = True
                seq = [s[:] for s in best_seq]
                res = self.compute_schedule(seq)
                sub_deadline = min(deadline, time.monotonic() + min(10.0, max(1.0, remaining * 0.55)))
                res, seq = self.tabu_search(seq, res, sub_deadline, max_iters=2500, max_no_improve=300)
                if res is not None and res[0] < best_ms:
                    best_ms = res[0]
                    best_seq = [s[:] for s in seq]
                    best_start = res[1]
                continue

            seq = self.dispatch_sequence(weights=self.make_weights())
            res = self.compute_schedule(seq)
            if res is None:
                continue

            sub_deadline = min(deadline, time.monotonic() + (0.35 if self.N >= 800 else 0.55))
            res, seq = self.local_descent(seq, res, sub_deadline, 55)

            if res is not None and res[0] < best_ms:
                best_ms = res[0]
                best_seq = [s[:] for s in seq]
                best_start = res[1]

            if (
                res is not None
                and time.monotonic() < deadline - 0.25
                and res[0] <= best_ms * 1.15 + 1
            ):
                sub_deadline = min(deadline, time.monotonic() + (0.55 if self.N >= 800 else 0.80))
                res2, seq2 = self.tabu_search(seq, res, sub_deadline, max_iters=350, max_no_improve=80)
                if res2 is not None and res2[0] < best_ms:
                    best_ms = res2[0]
                    best_seq = [s[:] for s in seq2]
                    best_start = res2[1]

        if best_start is None:
            return self.direct_start_matrix()

        m_count = self.M
        return [[best_start[j * m_count + k] for k in range(m_count)] for j in range(self.J)]

    def direct_start_matrix(self):
        j_count = self.J
        m_count = self.M
        mach = self.machine
        dur = self.duration

        machine_ready = [0] * m_count
        out = [[0] * m_count for _ in range(j_count)]

        for j in range(j_count):
            t = 0
            for k in range(m_count):
                op = j * m_count + k
                m = mach[op]
                s = t if t > machine_ready[m] else machine_ready[m]
                out[j][k] = s
                f = s + dur[op]
                t = f
                machine_ready[m] = f

        return out


def fallback_start_from_jobs(jobs, j_count, m_count):
    machine_ready = [0] * m_count
    out = [[0] * m_count for _ in range(j_count)]

    for j in range(j_count):
        t = 0
        for k in range(m_count):
            m, p = jobs[j][k]
            s = t if t > machine_ready[m] else machine_ready[m]
            out[j][k] = s
            f = s + p
            t = f
            machine_ready[m] = f

    return out


def read_line(file_obj):
    line = file_obj.readline()
    if not line:
        return None
    if line.endswith(b"\n"):
        line = line[:-1]
    return line.decode("ascii")


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(1)

    try:
        sock = socket.create_connection(("localhost", 7474))
    except OSError:
        sys.exit(1)

    try:
        sock.sendall(botname.encode("ascii") + b"\n")
    except Exception:
        sys.exit(1)

    file_obj = sock.makefile("rb")

    try:
        while True:
            line = read_line(file_obj)
            if line is None:
                break

            if not line:
                continue

            parts = line.split()
            if not parts:
                continue

            tag = parts[0]

            if tag == "TOURNAMENT_END":
                break

            if tag != "ROUND":
                continue

            received_at = time.monotonic()

            try:
                round_num = int(parts[1])
                j_count = int(parts[2])
                m_count = int(parts[3])
            except Exception:
                break

            jobs = []
            ok = True

            for expected_j in range(j_count):
                job_line = read_line(file_obj)
                if job_line is None:
                    ok = False
                    break

                jp = job_line.split()
                if len(jp) != 3 + 2 * m_count:
                    ok = False
                    break

                row = []
                try:
                    for k in range(m_count):
                        st = int(jp[3 + 2 * k])
                        du = int(jp[4 + 2 * k])
                        row.append((st, du))
                except Exception:
                    ok = False
                    break

                jobs.append(row)

            if not ok:
                break

            work_deadline = received_at + 28.0

            try:
                solver = JobShopSolver(round_num, jobs, j_count, m_count)
                starts = solver.solve(work_deadline)
            except Exception:
                starts = fallback_start_from_jobs(jobs, j_count, m_count)

            lines = []
            for j in range(j_count):
                row = starts[j]
                lines.append(
                    "START "
                    + str(round_num)
                    + " "
                    + str(j)
                    + " "
                    + " ".join(str(int(x)) for x in row)
                    + "\n"
                )

            try:
                sock.sendall("".join(lines).encode("ascii"))
            except Exception:
                break

    finally:
        try:
            file_obj.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
