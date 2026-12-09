import sys

def hungarian(cost):
    n = len(cost)
    u = [0] * (n + 1)
    v = [0] * (n + 1)
    p = [0] * (n + 1)
    way = [0] * (n + 1)

    for i in range(1, n + 1):
        p[0] = i
        minv = [float('inf')] * (n + 1)
        used = [False] * (n + 1)
        j0 = 0

        while True:
            used[j0] = True
            i0 = p[j0]
            delta = float('inf')
            j1 = 0

            for j in range(1, n + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j

            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta

            j0 = j1
            if p[j0] == 0:
                break

        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    # Build assignment
    assignment = [-1] * n
    for j in range(1, n + 1):
        if p[j] != 0:
            assignment[p[j] - 1] = j - 1

    # Compute cost
    total_cost = 0
    for i in range(n):
        if assignment[i] < len(cost[0]):
            total_cost += cost[i][assignment[i]]

    return total_cost


def main():
    with open('input.txt', 'r') as f:
        data = f.read().strip().split()

    n = int(data[0])
    m = int(data[1])

    idx = 2
    cost = []
    for i in range(n):
        row = list(map(int, data[idx:idx + m]))
        idx += m
        # Pad with zeros if needed
        row += [0] * (n - m)
        cost.append(row)

    result = hungarian(cost)
    print(result)


if __name__ == "__main__":
    main()