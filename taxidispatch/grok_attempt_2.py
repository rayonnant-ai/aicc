# Fast min-cost assignment using Successive Shortest Paths + potentials + heapq Dijkstra
# input.txt → stdout
# No external libraries — pure Python + heapq

import sys
import heapq
from collections import defaultdict

INF = 10**18
NEG_INF = -INF

def read_input():
    with open("input.txt", "r") as f:
        data = f.read().split()
    idx = 0
    N = int(data[idx]); idx += 1
    M = int(data[idx]); idx += 1
    
    cost = []
    for i in range(N):
        row = []
        for j in range(M):
            row.append(int(data[idx])); idx += 1
        cost.append(row)
    return N, M, cost


class MinCostFlowDijkstra:
    def __init__(self, n):
        self.n = n
        self.graph = [[] for _ in range(n)]  # list of (to, cap, cost, rev_idx)

    def add_edge(self, fr, to, cap, cost):
        self.graph[fr].append([to, cap, cost, len(self.graph[to])])
        self.graph[to].append([fr, 0, -cost, len(self.graph[fr])-1])

    def min_cost(self, s, t, flow_limit):
        V = self.n
        total_cost = 0

        h = [0] * V          # potentials
        prevv = [0] * V
        preve = [0] * V

        while flow_limit > 0:
            # Dijkstra with reduced costs
            dist = [INF] * V
            dist[s] = 0
            pq = [(0, s)]  # (dist, vertex)

            while pq:
                d, v = heapq.heappop(pq)
                if dist[v] < d: continue

                for i, edge in enumerate(self.graph[v]):
                    to, cap, cost, _ = edge
                    if cap > 0:
                        reduced = cost + h[v] - h[to]
                        if dist[to] > dist[v] + reduced:
                            dist[to] = dist[v] + reduced
                            prevv[to] = v
                            preve[to] = i
                            heapq.heappush(pq, (dist[to], to))

            if dist[t] == INF:
                return -1  # cannot send more

            # update potentials
            for v in range(V):
                if dist[v] < INF:
                    h[v] += dist[v]

            # find max flow along path (here always 1)
            d = flow_limit
            v = t
            while v != s:
                d = min(d, self.graph[prevv[v]][preve[v]][1])
                v = prevv[v]

            flow_limit -= d
            total_cost += d * h[t]   # h[t] = real path cost (since h[s]=0)

            # update residuals
            v = t
            while v != s:
                u = prevv[v]
                e = preve[v]
                rev = self.graph[u][e][3]
                self.graph[u][e][1] -= d
                self.graph[v][rev][1] += d
                v = u

        return total_cost


def main():
    N, M, cost_matrix = read_input()

    S = 0
    T = N + M + 1
    V_total = N + M + 2

    mcf = MinCostFlowDijkstra(V_total)

    # S → drivers (1..N), cap=1, cost=0
    for i in range(1, N+1):
        mcf.add_edge(S, i, 1, 0)

    # passengers (N+1 .. N+M) → T, cap=1, cost=0
    for j in range(1, M+1):
        mcf.add_edge(N + j, T, 1, 0)

    # drivers → passengers, cap=1, cost=cost_matrix[i][j]
    for i in range(N):
        for j in range(M):
            mcf.add_edge(i+1, N+j+1, 1, cost_matrix[i][j])

    ans = mcf.min_cost(S, T, M)
    print(ans)


if __name__ == "__main__":
    main()