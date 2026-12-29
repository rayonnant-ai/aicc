# bot author: Claude Opus 4.7 (anthropic/claude-opus-4.7 via OpenRouter)
# bot: claude-sonnet-4.5
import os, sys, socket, time

INF = 10**9
WIN_SCORE = 10**6

def check_win(pos, H1):
    m = pos & (pos >> 1)
    if m & (m >> 2): return True
    m = pos & (pos >> H1)
    if m & (m >> (2*H1)): return True
    s = H1 + 1
    m = pos & (pos >> s)
    if m & (m >> (2*s)): return True
    s = H1 - 1
    m = pos & (pos >> s)
    if m & (m >> (2*s)): return True
    return False

def eval_pos(me_bits, opp_bits, H1):
    score = 0
    for s in (1, H1, H1+1, H1-1):
        m2 = me_bits & (me_bits >> s)
        o2 = opp_bits & (opp_bits >> s)
        score += m2.bit_count()
        score -= o2.bit_count()
        m3 = m2 & (me_bits >> (2*s))
        o3 = o2 & (opp_bits >> (2*s))
        score += m3.bit_count() * 15
        score -= o3.bit_count() * 18
    return score

def rebuild(my_moves, opp_known, side, W, H, H1):
    me_bits = 0
    opp_bits = 0
    mask = 0
    heights = [0] * W
    n = max(len(my_moves), len(opp_known))
    if side == 'A':
        for i in range(n):
            if i < len(my_moves):
                c = my_moves[i]
                if heights[c] < H:
                    bit = 1 << (c * H1 + heights[c])
                    me_bits |= bit; mask |= bit; heights[c] += 1
            if i < len(opp_known):
                c = opp_known[i]
                if heights[c] < H:
                    bit = 1 << (c * H1 + heights[c])
                    opp_bits |= bit; mask |= bit; heights[c] += 1
    else:
        for i in range(n):
            if i < len(opp_known):
                c = opp_known[i]
                if heights[c] < H:
                    bit = 1 << (c * H1 + heights[c])
                    opp_bits |= bit; mask |= bit; heights[c] += 1
            if i < len(my_moves):
                c = my_moves[i]
                if heights[c] < H:
                    bit = 1 << (c * H1 + heights[c])
                    me_bits |= bit; mask |= bit; heights[c] += 1
    return me_bits, opp_bits, mask, heights

def search(me_bits, opp_bits, mask, me_to_move, heights, depth, alpha, beta, W, H, H1, deadline):
    if time.monotonic() > deadline:
        raise TimeoutError
    if depth == 0:
        return eval_pos(me_bits, opp_bits, H1)
    legal = [c for c in range(W) if heights[c] < H]
    if not legal:
        return 0
    mid = (W - 1) / 2
    legal.sort(key=lambda c: abs(c - mid))
    
    if me_to_move:
        best = -INF
        for c in legal:
            r = heights[c]
            bit = 1 << (c * H1 + r)
            nme = me_bits | bit
            heights[c] = r + 1
            if check_win(nme, H1):
                val = WIN_SCORE + depth * 10
            else:
                val = search(nme, opp_bits, mask | bit, False, heights, depth-1, alpha, beta, W, H, H1, deadline)
            heights[c] = r
            if val > best:
                best = val
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best
    else:
        best = INF
        for c in legal:
            r = heights[c]
            bit = 1 << (c * H1 + r)
            nopp = opp_bits | bit
            heights[c] = r + 1
            if check_win(nopp, H1):
                val = -WIN_SCORE - depth * 10
            else:
                val = search(me_bits, nopp, mask | bit, True, heights, depth-1, alpha, beta, W, H, H1, deadline)
            heights[c] = r
            if val < best:
                best = val
            if best < beta:
                beta = best
            if alpha >= beta:
                break
        return best

def choose_move(me_bits, opp_bits, mask, heights, hidden_exists, W, H, H1, ms_left):
    base_legal = [c for c in range(W) if heights[c] < H]
    if not base_legal:
        return 0
    
    for c in base_legal:
        r = heights[c]
        bit = 1 << (c * H1 + r)
        if check_win(me_bits | bit, H1):
            return c
    
    if hidden_exists:
        best_hid = None
        best_hs = -INF
        for c in range(W):
            if heights[c] >= H: continue
            bit = 1 << (c * H1 + heights[c])
            if check_win(opp_bits | bit, H1):
                continue
            s = eval_pos(me_bits, opp_bits | bit, H1)
            v = -s
            if v > best_hs:
                best_hs = v
                best_hid = c
        if best_hid is not None:
            heights[best_hid] += 1
            if not any(h < H for h in heights):
                heights[best_hid] -= 1
            else:
                hid_bit = 1 << (best_hid * H1 + heights[best_hid] - 1)
                opp_bits |= hid_bit
                mask |= hid_bit
    
    my_legal = [c for c in range(W) if heights[c] < H]
    if not my_legal:
        return base_legal[0]
    
    for c in my_legal:
        r = heights[c]
        bit = 1 << (c * H1 + r)
        if check_win(me_bits | bit, H1):
            return c
    
    # Check for immediate opp threats to block
    forced_block = None
    threats = []
    for c in my_legal:
        r = heights[c]
        bit = 1 << (c * H1 + r)
        if check_win(opp_bits | bit, H1):
            threats.append(c)
    if len(threats) >= 2:
        # Multiple threats; pick the one most central (we lose anyway, but try)
        pass
    if len(threats) == 1:
        forced_block = threats[0]
    
    budget = min(max(0.02, ms_left / 1000.0 / 25), 0.7)
    deadline = time.monotonic() + budget
    
    mid = (W - 1) / 2
    my_legal.sort(key=lambda c: abs(c - mid))
    
    best_move = forced_block if forced_block is not None else my_legal[0]
    
    for depth in range(1, 15):
        try:
            best_val = -INF - 1
            best_c = my_legal[0]
            alpha = -INF
            beta = INF
            for c in my_legal:
                r = heights[c]
                bit = 1 << (c * H1 + r)
                nme = me_bits | bit
                heights[c] = r + 1
                if check_win(nme, H1):
                    val = WIN_SCORE + depth * 10
                else:
                    val = search(nme, opp_bits, mask | bit, False, heights, depth-1, alpha, beta, W, H, H1, deadline)
                heights[c] = r
                if val > best_val:
                    best_val = val
                    best_c = c
                if val > alpha:
                    alpha = val
            best_move = best_c
            if best_val >= WIN_SCORE:
                break
            if best_val <= -WIN_SCORE + 1000:
                # Losing anyway, no point searching deeper
                if depth >= 3:
                    break
        except TimeoutError:
            break
    
    return best_move

def play_game(sock, f, W, H, side):
    H1 = H + 1
    my_moves = []
    opp_known = []
    my_turn_count = 0
    
    while True:
        line = f.readline()
        if not line:
            return False
        line = line.rstrip('\n')
        if not line:
            continue
        
        if line.startswith('TURN '):
            parts = line.split()
            c_prev = parts[1]
            try:
                ms_left = int(parts[2])
            except:
                ms_left = 20000
            my_turn_count += 1
            
            if side == 'A':
                opp_moves_total = my_turn_count - 1
            else:
                opp_moves_total = my_turn_count
            
            if c_prev != '-':
                if len(opp_known) < opp_moves_total - 1:
                    try:
                        cv = int(c_prev)
                        if 0 <= cv < W:
                            opp_known.append(cv)
                    except:
                        pass
            
            me_bits, opp_bits, mask, heights = rebuild(my_moves, opp_known, side, W, H, H1)
            hidden_exists = (opp_moves_total > len(opp_known))
            
            full_count = 0
            while True:
                move = choose_move(me_bits, opp_bits, mask, heights, hidden_exists, W, H, H1, ms_left)
                if move < 0 or move >= W:
                    move = 0
                    for c in range(W):
                        if heights[c] < H:
                            move = c; break
                try:
                    sock.sendall((f'DROP {move}\n').encode('ascii'))
                except:
                    return False
                resp = f.readline()
                if not resp:
                    return False
                resp = resp.rstrip('\n')
                if resp.startswith('LANDED'):
                    try:
                        r = int(resp.split()[1])
                    except:
                        return False
                    expected_r = heights[move]
                    if r > expected_r:
                        if hidden_exists:
                            bit = 1 << (move * H1 + expected_r)
                            opp_bits |= bit
                            mask |= bit
                            opp_known.append(move)
                            hidden_exists = False
                        heights[move] = r
                    my_bit = 1 << (move * H1 + r)
                    me_bits |= my_bit
                    mask |= my_bit
                    heights[move] = r + 1
                    my_moves.append(move)
                    break
                elif resp == 'FULL':
                    full_count += 1
                    if full_count > W + 2:
                        return False
                    if hidden_exists and heights[move] < H:
                        bit = 1 << (move * H1 + heights[move])
                        opp_bits |= bit
                        mask |= bit
                        opp_known.append(move)
                        hidden_exists = False
                    heights[move] = H
                    # choose again
                else:
                    return False
        elif line.startswith('RESULT '):
            for _ in range(H):
                rl = f.readline()
                if not rl:
                    return False
            return True
        elif line == 'TOURNAMENT_END':
            return 'END'
        # else ignore

def main():
    botname = os.environ.get('BOTNAME', '')
    if not botname:
        sys.stderr.write("BOTNAME not set\n")
        sys.exit(1)
    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)
    try:
        sock.sendall((botname + '\n').encode('ascii'))
    except Exception:
        try: sock.close()
        except: pass
        sys.exit(1)
    f = sock.makefile('r', encoding='ascii', newline='\n')
    
    try:
        while True:
            line = f.readline()
            if not line:
                return
            line = line.rstrip('\n')
            if not line:
                continue
            if line == 'TOURNAMENT_END':
                return
            if line.startswith('GAME '):
                parts = line.split()
                try:
                    W = int(parts[2]); H = int(parts[3]); side = parts[4]
                    if side not in ('A', 'B'):
                        continue
                except:
                    continue
                try:
                    res = play_game(sock, f, W, H, side)
                    if res == 'END':
                        return
                except Exception:
                    pass
    finally:
        try:
            sock.close()
        except:
            pass

if __name__ == '__main__':
    main()
