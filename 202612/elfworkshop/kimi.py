# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
# bot author: Kimi
import os
import random
import socket
import sys
import time


class Instance:
    def __init__(self, jobs_count, machines_count, jobs):
        self.j = jobs_count
        self.m = machines_count
        self.n = jobs_count * machines_count
        self.machine = [0] * self.n
        self.duration = [0] * self.n
        self.job_prev = [-1] * self.n
        self.job_next = [-1] * self.n
        self.job_work = [0] * jobs_count
        machine_load = [0] * machines_count

        for j in range(jobs_count):
            values = jobs[j]
            for k in range(machines_count):
                o = j * machines_count + k
                machine = values[2 * k]
                duration = values[2 * k + 1]
                self.machine[o] = machine
                self.duration[o] = duration
                self.job_work[j] += duration
                machine_load[machine] += duration
                if k:
                    self.job_prev[o] = o - 1
                if k + 1 < machines_count:
                    self.job_next[o] = o + 1

        self.lower_bound = max(max(self.job_work), max(machine_load))


class State:
    __slots__ = ("inst", "seqs", "mpred", "msucc")

    def __init__(self, inst, seqs):
        self.inst = inst
        self.seqs = [list(seq) for seq in seqs]
        self.mpred = [-1] * inst.n
        self.msucc = [-1] * inst.n
        for machine in range(inst.m):
            self.rebuild_machine(machine)

    def rebuild_machine(self, machine):
        seq = self.seqs[machine]
        mpred = self.mpred
        msucc = self.msucc
        previous = -1
        for o in seq:
            mpred[o] = previous
            if previous >= 0:
                msucc[previous] = o
            previous = o
        if previous >= 0:
            msucc[previous] = -1

    def apply_move(self, move):
        machine, first, last = move
        seq = self.seqs[machine]
        a = seq[first]
        b = seq[last]
        if last == first + 1:
            seq[first], seq[last] = b, a
            lo = max(0, first - 1)
            hi = min(len(seq) - 1, first + 2)
            mpred = self.mpred
            msucc = self.msucc
            for pos in range(lo, hi + 1):
                o = seq[pos]
                mpred[o] = seq[pos - 1] if pos else -1
                msucc[o] = seq[pos + 1] if pos + 1 < len(seq) else -1
        else:
            seq[first], seq[last] = b, a
            self.rebuild_machine(machine)
        return a, b

    def evaluate(self, details=False):
        inst = self.inst
        n = inst.n
        duration = inst.duration
        job_prev = inst.job_prev
        job_next = inst.job_next
        mpred = self.mpred
        msucc = self.msucc

        indegree = [0] * n
        stack = []
        for o in range(n):
            degree = 0
            if job_prev[o] >= 0:
                degree += 1
            if mpred[o] >= 0:
                degree += 1
            indegree[o] = degree
            if degree == 0:
                stack.append(o)

        head = [0] * n
        topo = [] if details else None
        count = 0
        makespan = 0
        sum_heads = 0

        while stack:
            o = stack.pop()
            count += 1
            h = head[o]
            sum_heads += h
            finish = h + duration[o]
            if finish > makespan:
                makespan = finish
            if details:
                topo.append(o)

            successor = job_next[o]
            if successor >= 0:
                if finish > head[successor]:
                    head[successor] = finish
                degree = indegree[successor] - 1
                indegree[successor] = degree
                if degree == 0:
                    stack.append(successor)

            successor = msucc[o]
            if successor >= 0:
                if finish > head[successor]:
                    head[successor] = finish
                degree = indegree[successor] - 1
                indegree[successor] = degree
                if degree == 0:
                    stack.append(successor)

        if count != n:
            return None
        if not details:
            return makespan, sum_heads

        tail = [0] * n
        for o in reversed(topo):
            value = 0
            successor = job_next[o]
            if successor >= 0:
                value = duration[successor] + tail[successor]
            successor = msucc[o]
            if successor >= 0:
                other = duration[successor] + tail[successor]
                if other > value:
                    value = other
            tail[o] = value

        critical = bytearray(n)
        for o in range(n):
            if head[o] + duration[o] + tail[o] == makespan:
                critical[o] = 1

        return makespan, sum_heads, head, tail, critical, topo


def critical_moves(state, analysis, expanded=False):
    duration = state.inst.duration
    head = analysis[2]
    critical = analysis[4]
    moves = []

    for machine, seq in enumerate(state.seqs):
        limit = len(seq) - 1
        i = 0
        while i < limit:
            a = seq[i]
            b = seq[i + 1]
            if not (
                critical[a]
                and critical[b]
                and head[a] + duration[a] == head[b]
            ):
                i += 1
                continue

            start = i
            end = i + 1
            while end < limit:
                a = seq[end]
                b = seq[end + 1]
                if (
                    critical[a]
                    and critical[b]
                    and head[a] + duration[a] == head[b]
                ):
                    end += 1
                else:
                    break

            moves.append((machine, start, start + 1))
            if end - 1 > start:
                moves.append((machine, end - 1, end))

            if expanded and end - start >= 2:
                moves.append((machine, start, end))
                for pos in range(start + 1, end - 1):
                    moves.append((machine, pos, pos + 1))
                if end - start >= 3:
                    moves.append((machine, start, start + 2))
                    moves.append((machine, end - 2, end))
            i = end

    return moves


def gt_schedule(inst, rng, rule, randomized=False, reverse=False):
    jobs_count = inst.j
    machines_count = inst.m
    duration = inst.duration
    machine_of = inst.machine

    next_step = [0] * jobs_count
    job_ready = [0] * jobs_count
    machine_ready = [0] * machines_count
    remaining_work = list(inst.job_work)
    seqs = [[] for _ in range(machines_count)]

    for _ in range(inst.n):
        available = []
        pivot_ec = None
        pivot_machine = -1

        for j in range(jobs_count):
            step = next_step[j]
            if step >= machines_count:
                continue
            route_step = machines_count - 1 - step if reverse else step
            o = j * machines_count + route_step
            machine = machine_of[o]
            earliest_start = max(job_ready[j], machine_ready[machine])
            earliest_completion = earliest_start + duration[o]
            entry = (o, j, machine, earliest_start, earliest_completion)
            available.append(entry)
            if (
                pivot_ec is None
                or earliest_completion < pivot_ec
                or (earliest_completion == pivot_ec and rng.random() < 0.25)
            ):
                pivot_ec = earliest_completion
                pivot_machine = machine

        conflict = [
            entry
            for entry in available
            if entry[2] == pivot_machine and entry[3] < pivot_ec
        ]

        if randomized:
            if rule == 0:
                chosen = max(
                    conflict,
                    key=lambda e: remaining_work[e[1]] * (0.6 + 0.8 * rng.random()),
                )
            elif rule == 1:
                chosen = min(
                    conflict,
                    key=lambda e: duration[e[0]] * (0.6 + 0.8 * rng.random()),
                )
            elif rule == 2:
                chosen = max(
                    conflict,
                    key=lambda e: duration[e[0]] * (0.6 + 0.8 * rng.random()),
                )
            elif rule == 3:
                chosen = max(
                    conflict,
                    key=lambda e: (
                        (machines_count - next_step[e[1]])
                        * (0.6 + 0.8 * rng.random())
                        + remaining_work[e[1]] * 0.002
                    ),
                )
            elif rule == 4:
                chosen = max(
                    conflict,
                    key=lambda e: (
                        remaining_work[e[1]] + 4 * duration[e[0]]
                    )
                    * (0.65 + 0.7 * rng.random()),
                )
            elif rule == 5:
                chosen = min(
                    conflict,
                    key=lambda e: e[3] + rng.random() * 60.0,
                )
            else:
                chosen = conflict[rng.randrange(len(conflict))]
        else:
            if rule == 0:
                chosen = max(
                    conflict,
                    key=lambda e: (remaining_work[e[1]], duration[e[0]], -e[1]),
                )
            elif rule == 1:
                chosen = min(
                    conflict,
                    key=lambda e: (duration[e[0]], -remaining_work[e[1]], e[1]),
                )
            elif rule == 2:
                chosen = max(
                    conflict,
                    key=lambda e: (duration[e[0]], remaining_work[e[1]], -e[1]),
                )
            elif rule == 3:
                chosen = max(
                    conflict,
                    key=lambda e: (
                        machines_count - next_step[e[1]],
                        remaining_work[e[1]],
                        -e[1],
                    ),
                )
            elif rule == 4:
                chosen = max(
                    conflict,
                    key=lambda e: (
                        remaining_work[e[1]] + 4 * duration[e[0]],
                        -e[1],
                    ),
                )
            elif rule == 5:
                chosen = min(
                    conflict,
                    key=lambda e: (e[3], -remaining_work[e[1]], e[1]),
                )
            else:
                chosen = conflict[rng.randrange(len(conflict))]

        o, j, machine, earliest_start, _ = chosen
        completion = earliest_start + duration[o]
        seqs[machine].append(o)
        job_ready[j] = completion
        machine_ready[machine] = completion
        next_step[j] += 1
        remaining_work[j] -= duration[o]

    if reverse:
        return [list(reversed(seq)) for seq in seqs]
    return seqs


def perturb(state, rng, strength, deadline):
    inst = state.inst
    for _ in range(strength):
        if time.perf_counter() >= deadline:
            return
        move = None
        if rng.random() < 0.75:
            analysis = state.evaluate(True)
            if analysis is not None:
                moves = critical_moves(state, analysis, rng.random() < 0.2)
                if moves:
                    move = moves[rng.randrange(len(moves))]

        if move is None:
            machine = rng.randrange(inst.m)
            first = rng.randrange(inst.j - 1)
            last = first + 1
            if rng.random() < 0.25:
                last = rng.randrange(inst.j)
                if last == first:
                    last = (last + 1) % inst.j
                if first > last:
                    first, last = last, first
                if first == last:
                    continue
            move = (machine, first, last)

        state.apply_move(move)
        if state.evaluate(False) is None:
            state.apply_move(move)


def solve(inst, deadline, seed):
    rng = random.Random(seed)
    pool = []
    best_c = 10 ** 18
    best_sh = 10 ** 18
    best_seqs = None

    for r in range(18):
        if r and (best_c <= inst.lower_bound or time.perf_counter() >= deadline):
            break
        if r < 7:
            rule = r
            randomized = False
            reverse = False
        elif r < 9:
            rule = rng.randrange(7)
            randomized = True
            reverse = False
        elif r < 16:
            rule = (r - 9) % 7
            randomized = False
            reverse = True
        else:
            rule = rng.randrange(7)
            randomized = True
            reverse = True

        seqs = gt_schedule(inst, rng, rule, randomized, reverse)
        value = State(inst, seqs).evaluate(False)
        if value is None:
            continue
        c, sh = value
        pool.append((c, sh, seqs))
        if c < best_c or (c == best_c and sh < best_sh):
            best_c = c
            best_sh = sh
            best_seqs = seqs

    if best_seqs is None:
        return None
    if best_c <= inst.lower_bound or time.perf_counter() >= deadline:
        return best_seqs

    pool.sort(key=lambda entry: (entry[0], entry[1]))
    state = State(inst, best_seqs)
    tabu = {}
    iteration = 0
    stall = 0
    restarts = 0
    stall_limit = 180 + rng.randrange(100)
    final_phase = False

    def restart_state(restart_number):
        if not final_phase and restart_number < len(pool):
            return State(inst, pool[restart_number][2])
        if not final_phase and restart_number % 4 == 1:
            seqs = gt_schedule(
                inst,
                rng,
                rng.randrange(7),
                True,
                rng.random() < 0.5,
            )
            return State(inst, seqs)
        restarted = State(inst, best_seqs)
        strength = 3 + rng.randrange(6) if final_phase else 5 + rng.randrange(9)
        perturb(restarted, rng, strength, deadline)
        return restarted

    while best_c > inst.lower_bound and time.perf_counter() < deadline:
        if not final_phase and deadline - time.perf_counter() < 2.5:
            final_phase = True
            state = State(inst, best_seqs)
            tabu = {}
            stall = 0

        analysis = state.evaluate(True)
        if analysis is None:
            state = State(inst, best_seqs)
            tabu = {}
            stall = 0
            continue

        current_c, current_sh = analysis[0], analysis[1]
        if current_c < best_c or (current_c == best_c and current_sh < best_sh):
            if current_c < best_c:
                stall = 0
            best_c = current_c
            best_sh = current_sh
            best_seqs = [list(seq) for seq in state.seqs]
            if best_c <= inst.lower_bound:
                break

        expanded = iteration % 8 == 0
        moves = critical_moves(state, analysis, expanded)
        if not moves:
            restarts += 1
            state = restart_state(restarts)
            tabu = {}
            stall = 0
            continue

        if len(moves) > 120:
            moves = rng.sample(moves, 120)
        rng.shuffle(moves)

        chosen = None
        chosen_key = None
        best_any = None
        best_any_key = None
        stop = False

        for index, move in enumerate(moves):
            if (index & 3) == 0 and time.perf_counter() >= deadline:
                stop = True
                break

            a, b = state.apply_move(move)
            value = state.evaluate(False)
            state.apply_move(move)
            if value is None:
                continue

            c, sh = value
            key = (c, sh, rng.random())
            if best_any_key is None or key < best_any_key:
                best_any_key = key
                best_any = (move, c, sh)

            is_tabu = tabu.get((a, b), 0) > iteration
            if (not is_tabu or c < best_c) and (
                chosen_key is None or key < chosen_key
            ):
                chosen_key = key
                chosen = (move, c, sh)

        if stop:
            break
        if chosen is None:
            chosen = best_any
        if chosen is None:
            restarts += 1
            state = restart_state(restarts)
            tabu = {}
            stall = 0
            continue
        if time.perf_counter() >= deadline:
            break

        move, c, sh = chosen
        a, b = state.apply_move(move)
        tenure = 7 + rng.randrange(9) + min(4, len(moves) // 5)
        tabu[(b, a)] = iteration + tenure
        iteration += 1
        stall += 1

        if c < best_c or (c == best_c and sh < best_sh):
            if c < best_c:
                stall = 0
            best_c = c
            best_sh = sh
            best_seqs = [list(seq) for seq in state.seqs]

        if (iteration & 511) == 0:
            tabu = {key: until for key, until in tabu.items() if until > iteration}

        if stall >= stall_limit:
            restarts += 1
            state = restart_state(restarts)
            tabu = {}
            stall = 0
            stall_limit = 160 + rng.randrange(120)

    return best_seqs


def sequential_starts(inst):
    starts = [0] * inst.n
    current = 0
    for j in range(inst.j):
        for k in range(inst.m):
            o = j * inst.m + k
            starts[o] = current
            current += inst.duration[o]
    return starts


def starts_are_valid(inst, starts):
    if len(starts) != inst.n:
        return False
    for o in range(inst.n):
        if starts[o] < 0 or starts[o] > 10000000:
            return False
        previous = inst.job_prev[o]
        if previous >= 0 and starts[o] < starts[previous] + inst.duration[previous]:
            return False

    for machine in range(inst.m):
        operations = [o for o in range(inst.n) if inst.machine[o] == machine]
        operations.sort(key=lambda o: (starts[o], o))
        previous_finish = 0
        for o in operations:
            if starts[o] < previous_finish:
                return False
            previous_finish = starts[o] + inst.duration[o]
    return True


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 1

    sock = None
    try:
        sock = socket.create_connection(("localhost", 7474))
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(name.encode("ascii") + b"\n")
        reader = sock.makefile("rb")

        while True:
            line = reader.readline()
            if not line:
                break
            if line.startswith(b"TOURNAMENT_END"):
                break
            if not line.startswith(b"ROUND "):
                continue

            round_started = time.perf_counter()
            parts = line.split()
            round_number = int(parts[1])
            jobs_count = int(parts[2])
            machines_count = int(parts[3])
            jobs = []
            for _ in range(jobs_count):
                job_line = reader.readline()
                if not job_line:
                    return 1
                job_parts = job_line.split()
                jobs.append([int(value) for value in job_parts[2:]])

            inst = Instance(jobs_count, machines_count, jobs)
            seed = (
                round_number * 0x9E3779B1
                + inst.n * 0x85EBCA6B
                + sum((i + 1) * value for i, value in enumerate(inst.duration))
                + sum((i + 3) * value for i, value in enumerate(inst.machine))
            ) & 0xFFFFFFFFFFFFFFFF

            best_seqs = solve(inst, round_started + 27.0, seed)
            starts = None
            if best_seqs is not None:
                analysis = State(inst, best_seqs).evaluate(True)
                if analysis is not None:
                    starts = analysis[2]
            if starts is None or not starts_are_valid(inst, starts):
                starts = sequential_starts(inst)

            output = []
            for j in range(jobs_count):
                values = starts[j * machines_count:(j + 1) * machines_count]
                output.append(
                    "START %d %d %s\n"
                    % (
                        round_number,
                        j,
                        " ".join(str(value) for value in values),
                    )
                )
            sock.sendall("".join(output).encode("ascii"))

    except (OSError, ValueError, UnicodeError):
        return 1
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
