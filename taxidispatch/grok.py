# min-cost assignment (Hungarian problem) using min-cost flow + SPFA
# reads from input.txt, writes to stdout
# suitable for N,M <= 500

import sys
from collections import deque

INF = 10**18

def read_input():
    with open("input.txt", "r") as f:
        lines = f.read().splitlines()
    
    line = lines[0].split()
    N = int(line[0])
    M = int(line[1])
    
    cost = []
    for i in range(1, N+1):
        row = list(map(int, lines[i].split()))
        cost.append(row)
    
    return N, M, cost


class MinCostFlow:
    def __init__(self, n):
        self.n = n
        self.graph = [[] for _ in range(n)]
        self.INF = INF

    def add_edge(self, fr, to, cap, cost):
        # forward edge
        self.graph[fr].append([to, cap, cost, len(self.graph[to])])
        # reverse edge
        self.graph[to].append([fr, 0, -cost, len(self.graph[fr])-1])

    def min_cost(self, source, sink, flow_needed):
        total_cost = 0
        V = self.n

        while flow_needed > 0:
            # SPFA (Shortest Path Faster Algorithm) = Bellman-Ford with queue
            dist = [self.INF] * V
            dist[source] = 0
            prevv = [-1] * V
            preve = [-1] * V
            in_queue = [False] * V
            cnt = [0] * V  # detect negative cycle (optional safety)

            q = deque()
            q.append(source)
            in_queue[source] = True
            cnt[source] += 1

            while q:
                u = q.popleft()
                in_queue[u] = False

                for i, (v, cap, cost, _) in enumerate(self.graph[u]):
                    if cap > 0 and dist[v] > dist[u] + cost:
                        dist[v] = dist[u] + cost
                        prevv[v] = u
                        preve[v] = i

                        if not in_queue[v]:
                            q.append(v)
                            in_queue[v] = True
                            cnt[v] += 1
                            # Negative cycle check (rarely needed here)
                            if cnt[v] > V:
                                return -1  # negative cycle (should not happen)

            if dist[sink] == self.INF:
                return -1  # cannot send more flow

            # find min flow along path
            f = flow_needed
            v = sink
            while v != source:
                u = prevv[v]
                e_idx = preve[v]
                f = min(f, self.graph[u][e_idx][1])  # cap
                v = u

            # update flow and cost
            flow_needed -= f
            total_cost += f * dist[sink]

            # update capacities
            v = sink
            while v != source:
                u = prevv[v]
                e_idx = preve[v]
                rev_idx = self.graph[u][e_idx][3]

                self.graph[u][e_idx][1] -= f     # reduce forward cap
                self.graph[v][rev_idx][1] += f   # increase reverse cap

                v = u

        return total_cost


def solve():
    N, M, cost_matrix = read_input()

    # nodes:
    # 0          = source
    # 1 .. N     = drivers
    # N+1 .. N+M = passengers
    # N+M+1      = sink

    S = 0
    T = N + M + 1
    V = N + M + 2

    mcf = MinCostFlow(V)

    # source → drivers : capacity 1, cost 0
    for i in range(1, N+1):
        mcf.add_edge(S, i, 1, 0)

    # passengers → sink : capacity 1, cost 0
    for j in range(1, M+1):
        mcf.add_edge(N + j, T, 1, 0)

    # drivers → passengers : capacity 1, cost = c[i][j]
    for i in range(N):
        for j in range(M):
            mcf.add_edge(i+1, N + j + 1, 1, cost_matrix[i][j])

    # We need to match exactly M passengers (since N >= M)
    min_cost = mcf.min_cost(S, T, M)

    print(min_cost)


if __name__ == "__main__":
    solve()