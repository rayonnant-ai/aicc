# bot author: Kimi K3.1 Pro (moonshotai/kimi-k3.1-pro via OpenRouter)
import os
import random
import socket
import sys
import time


def solve_round(words, out, self_loops, start_time, rng):
    adj = [
        sorted(
            ((v, ew[0], ew[1]) for v, ew in d.items()),
            key=lambda e: (-e[1], e[0]),
        )
        for d in out
    ]
    n = len(adj)
    radj = [[] for _ in range(n)]
    for u in range(n):
        for v, _, _ in adj[u]:
            radj[v].append(u)

    deadline = start_time + 18.0

    # Kosaraju's algorithm, iteratively.
    seen = bytearray(n)
    order = []
    for s in range(n):
        if seen[s]:
            continue
        seen[s] = 1
        stack = [(s, 0)]
        while stack:
            v, i = stack[-1]
            if i < len(adj[v]):
                to = adj[v][i][0]
                stack[-1] = (v, i + 1)
                if not seen[to]:
                    seen[to] = 1
                    stack.append((to, 0))
            else:
                order.append(v)
                stack.pop()

    comp = [-1] * n
    comp_vertices = []
    for s in reversed(order):
        if comp[s] >= 0:
            continue
        cid = len(comp_vertices)
        comp[s] = cid
        stack = [s]
        vertices = []
        while stack:
            v = stack.pop()
            vertices.append(v)
            for u in radj[v]:
                if comp[u] < 0:
                    comp[u] = cid
                    stack.append(u)
        comp_vertices.append(vertices)

    ccount = len(comp_vertices)
    comp_best = [None] * ccount
    comp_best_score = [0] * ccount
    best_cycle = None
    best_score = 0

    def cycle_score(cycle):
        if len(cycle) == 1:
            return self_loops[cycle[0]][0]
        total = 0
        ln = len(cycle)
        for i in range(ln):
            total += out[cycle[i]][cycle[(i + 1) % ln]][0]
        return total

    def consider(cycle, cid, score=None):
        nonlocal best_cycle, best_score
        if not cycle:
            return
        if score is None:
            score = cycle_score(cycle)
        if score > comp_best_score[cid]:
            comp_best_score[cid] = score
            comp_best[cid] = list(cycle)
        if score > best_score:
            best_score = score
            best_cycle = list(cycle)

    self_max = [0] * ccount
    for u, (w, _) in self_loops.items():
        cid = comp[u]
        if w > self_max[cid]:
            self_max[cid] = w
        consider([u], cid, w)

    # Depth-first traversal supplies a valid cycle in every nontrivial SCC.
    color = bytearray(n)
    pos = [-1] * n
    for s in range(n):
        if color[s]:
            continue
        color[s] = 1
        pos[s] = 0
        path = [s]
        stack = [(s, 0)]
        while stack:
            v, i = stack[-1]
            if i < len(adj[v]):
                stack[-1] = (v, i + 1)
                to = adj[v][i][0]
                if color[to] == 0:
                    color[to] = 1
                    pos[to] = len(path)
                    path.append(to)
                    stack.append((to, 0))
                elif color[to] == 1:
                    j = pos[to]
                    cycle = path[j:]
                    consider(cycle, comp[to])
            else:
                color[v] = 2
                pos[v] = -1
                path.pop()
                stack.pop()

    # For any cycle, each used vertex needs one incoming and one outgoing edge.
    in_max = [0] * n
    in_sum = [0] * ccount
    out_sum = [0] * ccount
    component_degree = [0] * n
    for u in range(n):
        cid = comp[u]
        maximum = 0
        degree = 0
        for v, w, _ in adj[u]:
            if comp[v] == cid:
                degree += 1
                if w > maximum:
                    maximum = w
                if w > in_max[v]:
                    in_max[v] = w
        component_degree[u] = degree
        out_sum[cid] += maximum
    for v in range(n):
        in_sum[comp[v]] += in_max[v]

    comp_ub = [0] * ccount
    for cid in range(ccount):
        if len(comp_vertices[cid]) > 1:
            comp_ub[cid] = max(
                self_max[cid], min(in_sum[cid], out_sum[cid])
            )
        else:
            comp_ub[cid] = self_max[cid]

    def greedy_cycle(start, cid, mode, local_deadline):
        path = [start]
        position = {start: 0}
        prefix = [0]
        current = start
        local_best = None
        local_score = 0
        steps = 0

        while True:
            steps += 1
            if (steps & 31) == 0 and time.monotonic() >= local_deadline:
                break

            candidates = []
            for to, w, _ in adj[current]:
                if comp[to] != cid:
                    continue
                j = position.get(to)
                if j is not None:
                    if len(path) - j >= 2:
                        score = prefix[-1] - prefix[j] + w
                        if score > local_score:
                            local_score = score
                            local_best = path[j:]
                else:
                    candidates.append((to, w))

            if not candidates:
                break

            if mode == 1 and len(candidates) > 32:
                candidates = candidates[:32]

            chosen = None
            chosen_value = -1.0e100
            if mode == 1:
                for to, w in candidates:
                    onward = 0
                    for y, _, _ in adj[to]:
                        if comp[y] == cid and y not in position:
                            onward += 1
                    value = 0.8 * w - 1.2 * onward + 4.0 * rng.random()
                    if value > chosen_value:
                        chosen_value = value
                        chosen = to
            elif mode == 2:
                for to, w in candidates:
                    value = (
                        0.7 * w
                        + 0.5 * min(component_degree[to], 12)
                        + 7.0 * rng.random()
                    )
                    if value > chosen_value:
                        chosen_value = value
                        chosen = to
            elif mode == 3:
                for to, w in candidates:
                    value = 0.4 * w + 14.0 * rng.random()
                    if value > chosen_value:
                        chosen_value = value
                        chosen = to
            else:
                for to, w in candidates:
                    value = w + 5.0 * rng.random()
                    if value > chosen_value:
                        chosen_value = value
                        chosen = to

            edge_weight = out[current][chosen][0]
            path.append(chosen)
            position[chosen] = len(path) - 1
            prefix.append(prefix[-1] + edge_weight)
            current = chosen

        return local_best, local_score

    def best_insertion(a, b, old_weight, used, cid, max_internal, local_deadline):
        best_gain = 0
        best_path = None
        calls = 0
        stopped = False

        def visit(current, total, internal):
            nonlocal best_gain, best_path, calls, stopped
            if stopped:
                return
            calls += 1
            if (calls & 127) == 0 and time.monotonic() >= local_deadline:
                stopped = True
                return

            if internal:
                closing = out[current].get(b)
                if closing is not None:
                    gain = total + closing[0] - old_weight
                    if gain > best_gain:
                        best_gain = gain
                        best_path = list(internal)

            depth = len(internal)
            if depth >= max_internal:
                return

            if max_internal == 1:
                branch_limit = None
            elif max_internal == 2:
                branch_limit = 16
            else:
                branch_limit = 10 if depth == 0 else 8

            taken = 0
            for to, w, _ in adj[current]:
                if comp[to] != cid or to in used or to in internal:
                    continue
                taken += 1
                visit(to, total + w, internal + [to])
                if stopped:
                    return
                if branch_limit is not None and taken >= branch_limit:
                    break

        visit(a, 0, [])
        return best_path

    def augment(cycle, cid, local_deadline, max_internal):
        if len(cycle) < 2:
            return cycle
        used = set(cycle)

        while time.monotonic() < local_deadline:
            improved = False
            i = 0
            while i < len(cycle):
                if (i & 15) == 0 and time.monotonic() >= local_deadline:
                    return cycle
                a = cycle[i]
                b = cycle[(i + 1) % len(cycle)]
                old_weight = out[a][b][0]
                insertion = best_insertion(
                    a, b, old_weight, used, cid, max_internal, local_deadline
                )
                if insertion:
                    cycle[i + 1:i + 1] = insertion
                    used.update(insertion)
                    improved = True
                i += 1
            if not improved:
                break
        return cycle

    def relocate(cycle, cid, local_deadline):
        # Remove one vertex through a bypass edge and insert it elsewhere.
        for _ in range(40):
            if len(cycle) < 3 or time.monotonic() >= local_deadline:
                break
            ln = len(cycle)
            succ = {cycle[i]: cycle[(i + 1) % ln] for i in range(ln)}
            best_gain = 0
            best_move = None

            for i, x in enumerate(cycle):
                if (i & 31) == 0 and time.monotonic() >= local_deadline:
                    break
                a = cycle[(i - 1) % ln]
                b = cycle[(i + 1) % ln]
                bypass = out[a].get(b)
                if bypass is None:
                    continue
                removal_delta = (
                    bypass[0] - out[a][x][0] - out[x][b][0]
                )

                for c in radj[x]:
                    if comp[c] != cid or c not in succ or c == a or c == x:
                        continue
                    d = succ[c]
                    xd = out[x].get(d)
                    if xd is None:
                        continue
                    gain = (
                        removal_delta
                        + out[c][x][0]
                        + xd[0]
                        - out[c][d][0]
                    )
                    if gain > best_gain:
                        best_gain = gain
                        best_move = (x, c)

            if best_move is None:
                break
            x, c = best_move
            cycle.pop(cycle.index(x))
            cycle.insert(cycle.index(c) + 1, x)
        return cycle

    def exact_small(cid, local_deadline):
        vertices = comp_vertices[cid]
        size = len(vertices)
        rank = {v: i for i, v in enumerate(vertices)}
        nodes = 0
        aborted = False

        def dfs(current, total, start, start_index, path, used):
            nonlocal nodes, aborted
            if aborted:
                return
            nodes += 1
            if nodes > 600000:
                aborted = True
                return
            if (nodes & 2047) == 0 and time.monotonic() >= local_deadline:
                aborted = True
                return

            closing = out[current].get(start)
            if closing is not None and len(path) >= 2:
                consider(path, cid, total + closing[0])

            for to, w, _ in adj[current]:
                if comp[to] != cid or rank[to] < start_index or to in used:
                    continue
                used.add(to)
                path.append(to)
                dfs(to, total + w, start, start_index, path, used)
                path.pop()
                used.remove(to)
                if aborted:
                    return

        for start_index, start in enumerate(vertices):
            if aborted:
                break
            dfs(start, 0, start, start_index, [start], {start})
        return not aborted

    global_ub = max(comp_ub, default=0)
    if best_score < global_ub and time.monotonic() < deadline:
        phase_end = min(deadline, start_time + 3.5)
        component_order = sorted(
            range(ccount), key=lambda c: comp_ub[c], reverse=True
        )

        for cid in component_order:
            if time.monotonic() >= phase_end or best_score >= global_ub:
                break
            if comp_ub[cid] <= best_score:
                continue
            vertices = comp_vertices[cid]

            if len(vertices) <= 8:
                if exact_small(cid, phase_end):
                    comp_ub[cid] = comp_best_score[cid]
                continue

            seed = None
            seed_score = 0
            attempts = 4 if len(vertices) > 40 else 7
            for t in range(attempts):
                if time.monotonic() >= phase_end:
                    break
                start = vertices[rng.randrange(len(vertices))]
                candidate, score = greedy_cycle(start, cid, t & 3, phase_end)
                if candidate:
                    consider(candidate, cid, score)
                    if score > seed_score:
                        seed = candidate
                        seed_score = score

            if seed is None and comp_best[cid] and len(comp_best[cid]) > 1:
                seed = list(comp_best[cid])
            if seed:
                slice_end = min(phase_end, time.monotonic() + 0.45)
                candidate = augment(list(seed), cid, slice_end, 1)
                if len(vertices) <= 2500 and time.monotonic() < phase_end:
                    slice_end = min(phase_end, time.monotonic() + 0.35)
                    candidate = augment(candidate, cid, slice_end, 2)
                candidate = relocate(candidate, cid, phase_end)
                consider(candidate, cid)

        global_ub = max(comp_ub, default=0)

        iteration = 0
        active = []
        while time.monotonic() < deadline and best_score < global_ub:
            if (iteration & 3) == 0:
                active = [
                    cid for cid in component_order
                    if comp_ub[cid] > best_score
                ][:6]
                if not active:
                    break

            cid = active[iteration % len(active)]
            vertices = comp_vertices[cid]
            start = vertices[rng.randrange(len(vertices))]
            candidate, score = greedy_cycle(
                start, cid, iteration & 3, deadline
            )
            if candidate:
                consider(candidate, cid, score)
                slice_end = min(deadline, time.monotonic() + 0.24)
                candidate = augment(candidate, cid, slice_end, 1)
                consider(candidate, cid)

            if iteration % 5 == 4:
                base = comp_best[cid]
                if base and len(base) > 1 and time.monotonic() < deadline:
                    candidate = list(base)
                    slice_end = min(deadline, time.monotonic() + 0.38)
                    candidate = augment(candidate, cid, slice_end, 2)
                    if iteration % 20 == 19 and time.monotonic() < deadline:
                        slice_end = min(deadline, time.monotonic() + 0.30)
                        candidate = augment(candidate, cid, slice_end, 3)
                    candidate = relocate(candidate, cid, deadline)
                    consider(candidate, cid)
            iteration += 1

    if best_cycle is None:
        for candidate in comp_best:
            if candidate:
                best_cycle = candidate
                break

    if len(best_cycle) == 1:
        return [words[self_loops[best_cycle[0]][1]]]

    result = []
    ln = len(best_cycle)
    for i in range(ln):
        u = best_cycle[i]
        v = best_cycle[(i + 1) % ln]
        result.append(words[out[u][v][1]])
    return result


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        return 2

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("localhost", 7474))
    sock.sendall(name.encode("ascii") + b"\n")
    reader = sock.makefile("rb", buffering=65536)

    try:
        while True:
            line = reader.readline()
            if not line or line == b"TOURNAMENT_END\n":
                break
            if not line.startswith(b"ROUND "):
                continue

            _, round_b, k_b, n_b = line.split()
            round_num = int(round_b)
            k = int(k_b)
            count = int(n_b)

            words = []
            joints = {}
            out = []
            self_loops = {}

            for index in range(count):
                word = reader.readline()[:-1]
                words.append(word)
                weight = len(word)

                first = word[:k]
                u = joints.get(first)
                if u is None:
                    u = len(joints)
                    joints[first] = u
                    out.append({})

                last = word[-k:]
                v = joints.get(last)
                if v is None:
                    v = len(joints)
                    joints[last] = v
                    out.append({})

                if u == v:
                    old = self_loops.get(u)
                    if old is None or weight > old[0]:
                        self_loops[u] = (weight, index)
                else:
                    old = out[u].get(v)
                    if old is None or weight > old[0]:
                        out[u][v] = (weight, index)

            start_time = time.monotonic()
            rng = random.Random(
                (round_num * 1000003) ^ (count * 9176) ^ k
            )
            wreath = solve_round(words, out, self_loops, start_time, rng)
            payload = b"\n".join(wreath) + b"\nEND\n"
            sock.sendall(payload)

            result = reader.readline()
            end_round = reader.readline()
            if not result or not end_round:
                break
    finally:
        reader.close()
        sock.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
