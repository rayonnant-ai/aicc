# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
# bot author: Qwen
import os
import sys
import socket

def solve(boxes, W):
    best_result = None
    best_L = float('inf')
    best_S = float('inf')
    
    strategies = [
        lambda b: (-max(b[1], b[2]), -b[1]*b[2]),
        lambda b: (-b[1]*b[2], -max(b[1], b[2])),
        lambda b: (-b[1], -b[2]),
        lambda b: (-b[2], -b[1]),
        lambda b: (-min(b[1], b[2]), -b[1]*b[2]),
    ]
    
    for key in strategies:
        sorted_boxes = sorted(boxes, key=key)
        placed = []
        placements = [None] * len(boxes)
        L = 0
        S = 0
        valid = True
        
        for idx, w, h in sorted_boxes:
            best_pos = None
            for rot, cw, ch in [(0, w, h), (1, h, w)]:
                if cw > W:
                    continue
                
                req_y = [0] * (W - cw + 1)
                for px, py, pw, ph in placed:
                    val = py + ph
                    start = max(0, px - cw + 1)
                    end = min(W - cw, px + pw - 1)
                    for x in range(start, end + 1):
                        if val > req_y[x]:
                            req_y[x] = val
                            
                for x in range(W - cw + 1):
                    y = req_y[x]
                    if best_pos is None or y < best_pos[0] or (y == best_pos[0] and x < best_pos[1]):
                        best_pos = (y, x, rot, cw, ch)
            
            if best_pos is None:
                valid = False
                break
                
            y, x, rot, cw, ch = best_pos
            placed.append((x, y, cw, ch))
            placements[idx] = (x, y, rot)
            if y + ch > L:
                L = y + ch
            S += y + ch
            
        if valid:
            if L < best_L or (L == best_L and S < best_S):
                best_L = L
                best_S = S
                best_result = placements
                
    return best_result

def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)
        
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.connect(('localhost', 7474))
    sock.sendall(f"{botname}\n".encode())
    
    rfile = sock.makefile('r')
    wfile = sock.makefile('w')
    
    try:
        while True:
            line = rfile.readline()
            if not line:
                break
            line = line.strip()
            if line.startswith('ROUND'):
                parts = line.split()
                round_num = int(parts[1])
                W = int(parts[2])
                N = int(parts[3])
                
                boxes = []
                for _ in range(N):
                    box_line = rfile.readline().strip()
                    b_parts = box_line.split()
                    idx = int(b_parts[1])
                    w = int(b_parts[2])
                    h = int(b_parts[3])
                    boxes.append((idx, w, h))
                    
                placements = solve(boxes, W)
                if placements is None:
                    placements = [(0, 0, 0)] * N
                    
                for idx in range(N):
                    x, y, rot = placements[idx]
                    wfile.write(f"PLACE {idx} {x} {y} {rot}\n")
                wfile.write("END\n")
                wfile.flush()
                
                resp1 = rfile.readline().strip()
                resp2 = rfile.readline().strip()
            elif line == 'TOURNAMENT_END':
                break
    except Exception:
        pass
    finally:
        sock.close()

if __name__ == '__main__':
    main()
