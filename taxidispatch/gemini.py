import sys

def solve():
    # Read from input.txt as specified, fallback to stdin if testing manually
    try:
        with open('input.txt', 'r') as f:
            content = f.read().split()
    except FileNotFoundError:
        content = sys.stdin.read().split()
        
    if not content:
        return
        
    N = int(content[0])
    M = int(content[1])
    
    # Parse the cost matrix
    idx = 2
    cost_matrix = []
    for i in range(N):
        row = []
        for j in range(M):
            row.append(int(content[idx]))
            idx += 1
        cost_matrix.append(row)
        
    # The standard Hungarian algorithm assigns every row to a column. 
    # Since N (drivers) >= M (passengers), we transpose the matrix 
    # so we have M rows and N columns. We match all M passengers to N drivers.
    C = [[0] * (N + 1) for _ in range(M + 1)]
    for i in range(N):
        for j in range(M):
            # 1-based indexing for the algorithm
            C[j+1][i+1] = cost_matrix[i][j]
            
    # u: potentials for rows (passengers)
    # v: potentials for columns (drivers)
    # p: p[j] is the row assigned to column j
    # way: remembers the previous column in the alternating path
    u = [0] * (M + 1)
    v = [0] * (N + 1)
    p = [0] * (N + 1)
    way = [0] * (N + 1)
    
    INF = float('inf')
    
    # Hungarian Algorithm Core O(M^2 * N)
    for i in range(1, M + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (N + 1)
        used = [False] * (N + 1)
        
        while p[j0] != 0:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            
            row_i0 = C[i0]
            u_i0 = u[i0]
            
            # Find the minimum slack
            for j in range(1, N + 1):
                if not used[j]:
                    cur = row_i0[j] - u_i0 - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
                        
            # Update potentials
            for j in range(N + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
                    
            j0 = j1
            
        # Augment the path
        while j0 != 0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            
    # Accumulate the true total cost from the assigned pairs
    total_cost = 0
    for j in range(1, N + 1):
        if p[j] != 0:
            total_cost += C[p[j]][j]
            
    # Output result to stdout
    print(total_cost)

if __name__ == '__main__':
    solve()