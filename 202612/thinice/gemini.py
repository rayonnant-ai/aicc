# bot author: Gemini 4 Argon (google/gemini-4-argon via OpenRouter)
# bot author: Claude Opus 4.6
import os
import random
import socket
import sys
import time

MATE_SCORE = 1_000_000
MATE_THRESHOLD = 900_000
EXACT = 0
LOWER = 1
UPPER = 2


class SearchTimeout(Exception):
  pass


class ThinIceEngine:

  def __init__(self):
    rng = random.Random(0x5448494E494345)
    self.zdec = [
        [rng.getrandbits(64) for _ in range(5)] for _ in range(256)
    ]
    self.zme = [rng.getrandbits(64) for _ in range(256)]
    self.zopp = [rng.getrandbits(64) for _ in range(256)]
    self.vis = [0] * 256
    self.vis_token = 0
    self.q_pos = [0] * 32
    self.q_dir = [0] * 32
    self.tt = {}
    self.killers = [0] * 128
    self.history = [0] * 1024

    self.w = 0
    self.h = 0
    self.stride = 0
    self.board = []
    self.my_side = 'A'
    self.my_pos = 0
    self.opp_pos = 0
    self.board_hash = 0
    self.nodes = 0
    self.deadline = 0.0

  def setup_game(self, w: int, h: int, side: str, rows: list[str]) -> None:
    self.w = w
    self.h = h
    s = w + 2
    self.stride = s
    n_cells = (h + 2) * s
    board = [0] * n_cells
    pos_a = 0
    pos_b = 0

    for r, row_str in enumerate(rows):
      base = (r + 1) * s + 1
      for c, ch in enumerate(row_str):
        idx = base + c
        if ch == '#':
          board[idx] = 0
        elif ch == 'A':
          board[idx] = 4
          pos_a = idx
        elif ch == 'B':
          board[idx] = 4
          pos_b = idx
        else:
          board[idx] = ord(ch) - 48

    self.board = board
    self.my_side = side
    if side == 'A':
      self.my_pos = pos_a
      self.opp_pos = pos_b
    else:
      self.my_pos = pos_b
      self.opp_pos = pos_a

    bh = 0
    zdec = self.zdec
    for idx, d in enumerate(board):
      if d > 0:
        for k in range(d):
          bh ^= zdec[idx][k]
    self.board_hash = bh
    self.tt.clear()
    self.killers = [0] * 128
    self.history = [0] * 1024

  def dir_to_step(self, d_char: str) -> int:
    s = self.stride
    if d_char == 'N':
      return -s
    if d_char == 'E':
      return 1
    if d_char == 'S':
      return s
    return -1

  def apply_move(self, is_me: bool, d_char: str) -> None:
    step = self.dir_to_step(d_char)
    board = self.board
    zdec = self.zdec
    bh = self.board_hash
    pos = self.my_pos if is_me else self.opp_pos
    other = self.opp_pos if is_me else self.my_pos

    nxt = pos + step
    while board[nxt] and nxt != other:
      nxt += step
    stop_pos = nxt - step

    c = pos
    while c != stop_pos:
      nd = board[c] - 1
      board[c] = nd
      bh ^= zdec[c][nd]
      c += step

    self.board_hash = bh
    if is_me:
      self.my_pos = stop_pos
    else:
      self.opp_pos = stop_pos

  def get_legal_moves(self, pos: int, other: int) -> list[tuple[str, int, int]]:
    board = self.board
    s = self.stride
    res = []
    for d_char, step in (('N', -s), ('E', 1), ('S', s), ('W', -1)):
      nxt = pos + step
      if board[nxt] and nxt != other:
        while board[nxt] and nxt != other:
          nxt += step
        res.append((d_char, step, nxt - step))
    return res

  def eval_pos(self, my_pos: int, opp_pos: int, ply: int) -> int:
    board = self.board
    s = self.stride
    ns = -s
    vis = self.vis
    q_pos = self.q_pos
    q_dir = self.q_dir

    # Check opp viable exits & single-exit vulnerability
    opp_viable = 0
    opp_only_exit = 0
    for step in (ns, 1, s, -1):
      n = opp_pos + step
      if n == my_pos:
        if board[my_pos] >= 2:
          opp_viable += 1
          opp_only_exit = n
      elif board[n] > 0:
        opp_viable += 1
        opp_only_exit = n

    if opp_viable == 0:
      return MATE_SCORE - (ply + 1)

    # Evaluate MY perspective
    opp_val = board[opp_pos]
    board[opp_pos] = 0
    tok = self.vis_token + 1
    self.vis_token = tok
    vis[my_pos] = tok

    my_safe = 0
    my_hop1_exits = 0
    my_hop1_dur = 0
    my_path_dur = 0
    my_station_dur = 0
    attack_bonus = 0
    tail = 0

    for step, p1, p2, is_h in (
        (ns, -1, 1, 0),
        (1, ns, s, 1),
        (s, -1, 1, 0),
        (-1, ns, s, 1),
    ):
      nxt = my_pos + step
      if board[nxt]:
        p_dur = board[my_pos] - 1
        while board[nxt]:
          p_dur += board[nxt] - 1
          nxt += step
        s1 = nxt - step
        my_path_dur += p_dur - (board[s1] - 1)

        # Check if this move immediately kills opp's only viable exit
        if opp_viable == 1 and opp_only_exit != my_pos:
          if s1 == opp_only_exit:
            board[opp_pos] = opp_val
            return MATE_SCORE - (ply + 1)
          if board[opp_only_exit] == 1:
            if is_h:
              if (s1 - opp_only_exit) * step > 0 and (
                  opp_only_exit - my_pos
              ) * step >= 0:
                board[opp_pos] = opp_val
                return MATE_SCORE - (ply + 1)
            else:
              diff = opp_only_exit - my_pos
              if (
                  diff * step >= 0
                  and (s1 - opp_only_exit) * step > 0
                  and diff % s == 0
              ):
                board[opp_pos] = opp_val
                return MATE_SCORE - (ply + 1)

        d1 = board[s1 + p1]
        d2 = board[s1 + p2]
        d_back = board[s1 - step] - 1
        d_fwd = (opp_val - 1) if (nxt == opp_pos and opp_val >= 2) else 0
        ex1 = (d1 > 0) + (d2 > 0) + (d_back > 0) + (d_fwd > 0)

        if ex1 > 0:
          my_safe += 1
          my_hop1_exits += ex1
          sd = d1 + d2 + d_back + d_fwd + board[s1]
          my_hop1_dur += sd
          if nxt == opp_pos or (
              abs(s1 - opp_pos) in (1, s) and board[s1] >= 1
          ):
            attack_bonus += 1
          if vis[s1] != tok:
            vis[s1] = tok
            my_station_dur += sd
            q_pos[tail] = s1
            q_dir[tail] = is_h
            tail += 1

          if d_back > 0:
            b = s1 - step
            while b != my_pos and board[b] >= 2:
              b -= step
            if b == my_pos and board[my_pos] >= 2:
              b -= step
              while board[b]:
                b -= step
            s2_b = b + step
            if vis[s2_b] != tok:
              bd1 = board[s2_b + p1]
              bd2 = board[s2_b + p2]
              if bd1 or bd2:
                vis[s2_b] = tok
                my_station_dur += bd1 + bd2 + board[s2_b]
                if tail < 16:
                  q_pos[tail] = s2_b
                  q_dir[tail] = is_h
                  tail += 1

    head = 0
    while head < tail and tail < 16:
      u = q_pos[head]
      uh = q_dir[head]
      head += 1
      if uh:
        p1, p2 = ns, s
        q1, q2 = -1, 1
        nh = 0
      else:
        p1, p2 = -1, 1
        q1, q2 = ns, s
        nh = 1

      nxt = u + p1
      if board[nxt]:
        while board[nxt]:
          nxt += p1
        v = nxt - p1
        if vis[v] != tok:
          vq1 = board[v + q1]
          vq2 = board[v + q2]
          vb = board[v - p1] - 1
          if vq1 or vq2 or vb > 0:
            vis[v] = tok
            my_station_dur += vq1 + vq2 + vb + board[v]
            q_pos[tail] = v
            q_dir[tail] = nh
            tail += 1
            if tail >= 16:
              break

      nxt = u + p2
      if board[nxt]:
        while board[nxt]:
          nxt += p2
        v = nxt - p2
        if vis[v] != tok:
          vq1 = board[v + q1]
          vq2 = board[v + q2]
          vb = board[v - p2] - 1
          if vq1 or vq2 or vb > 0:
            vis[v] = tok
            my_station_dur += vq1 + vq2 + vb + board[v]
            q_pos[tail] = v
            q_dir[tail] = nh
            tail += 1

    my_stations = tail
    board[opp_pos] = opp_val

    # Evaluate OPP perspective
    my_val = board[my_pos]
    board[my_pos] = 0
    tok += 1
    self.vis_token = tok
    vis[opp_pos] = tok

    opp_safe = 0
    opp_hop1_exits = 0
    opp_hop1_dur = 0
    opp_path_dur = 0
    opp_station_dur = 0
    tail = 0

    for step, p1, p2, is_h in (
        (ns, -1, 1, 0),
        (1, ns, s, 1),
        (s, -1, 1, 0),
        (-1, ns, s, 1),
    ):
      nxt = opp_pos + step
      if board[nxt]:
        p_dur = board[opp_pos] - 1
        while board[nxt]:
          p_dur += board[nxt] - 1
          nxt += step
        s1 = nxt - step
        opp_path_dur += p_dur - (board[s1] - 1)

        d1 = board[s1 + p1]
        d2 = board[s1 + p2]
        d_back = board[s1 - step] - 1
        d_fwd = (my_val - 1) if (nxt == my_pos and my_val >= 2) else 0
        ex1 = (d1 > 0) + (d2 > 0) + (d_back > 0) + (d_fwd > 0)

        if ex1 > 0:
          opp_safe += 1
          opp_hop1_exits += ex1
          sd = d1 + d2 + d_back + d_fwd + board[s1]
          opp_hop1_dur += sd
          if vis[s1] != tok:
            vis[s1] = tok
            opp_station_dur += sd
            q_pos[tail] = s1
            q_dir[tail] = is_h
            tail += 1

          if d_back > 0:
            b = s1 - step
            while b != opp_pos and board[b] >= 2:
              b -= step
            if b == opp_pos and board[opp_pos] >= 2:
              b -= step
              while board[b]:
                b -= step
            s2_b = b + step
            if vis[s2_b] != tok:
              bd1 = board[s2_b + p1]
              bd2 = board[s2_b + p2]
              if bd1 or bd2:
                vis[s2_b] = tok
                opp_station_dur += bd1 + bd2 + board[s2_b]
                if tail < 16:
                  q_pos[tail] = s2_b
                  q_dir[tail] = is_h
                  tail += 1

    head = 0
    while head < tail and tail < 16:
      u = q_pos[head]
      uh = q_dir[head]
      head += 1
      if uh:
        p1, p2 = ns, s
        q1, q2 = -1, 1
        nh = 0
      else:
        p1, p2 = -1, 1
        q1, q2 = ns, s
        nh = 1

      nxt = u + p1
      if board[nxt]:
        while board[nxt]:
          nxt += p1
        v = nxt - p1
        if vis[v] != tok:
          vq1 = board[v + q1]
          vq2 = board[v + q2]
          vb = board[v - p1] - 1
          if vq1 or vq2 or vb > 0:
            vis[v] = tok
            opp_station_dur += vq1 + vq2 + vb + board[v]
            q_pos[tail] = v
            q_dir[tail] = nh
            tail += 1
            if tail >= 16:
              break

      nxt = u + p2
      if board[nxt]:
        while board[nxt]:
          nxt += p2
        v = nxt - p2
        if vis[v] != tok:
          vq1 = board[v + q1]
          vq2 = board[v + q2]
          vb = board[v - p2] - 1
          if vq1 or vq2 or vb > 0:
            vis[v] = tok
            opp_station_dur += vq1 + vq2 + vb + board[v]
            q_pos[tail] = v
            q_dir[tail] = nh
            tail += 1

    opp_stations = tail
    board[my_pos] = my_val

    score = 0
    if my_safe == 0:
      score -= 50000
    elif opp_safe == 0:
      score += 45000

    score += 220 * (my_safe - opp_safe)
    if opp_safe == 1:
      score += 450
      if attack_bonus > 0:
        score += 500
    elif attack_bonus > 0:
      score += 120
    if my_safe == 1:
      score -= 280

    score += 180 * (my_stations - opp_stations)
    score += 22 * (my_station_dur - opp_station_dur)
    score += 65 * (my_hop1_exits - opp_hop1_exits)
    score += 14 * (my_hop1_dur - opp_hop1_dur)
    score += 10 * (my_path_dur - opp_path_dur)

    if my_stations <= 5 and opp_stations > my_stations:
      score -= (6 - my_stations) * 350
    if opp_stations <= 5 and my_stations > opp_stations:
      score += (6 - opp_stations) * 350

    return score

  def negamax(
      self,
      my_pos: int,
      opp_pos: int,
      bh: int,
      depth: int,
      alpha: int,
      beta: int,
      ply: int,
      ext: int,
  ) -> int:
    self.nodes += 1
    if (self.nodes & 255) == 0:
      if time.perf_counter() >= self.deadline:
        raise SearchTimeout()

    board = self.board
    s = self.stride
    ns = -s

    # Check 1: Does my_pos have any legal moves?
    if (
        (board[my_pos + ns] == 0 or my_pos + ns == opp_pos)
        and (board[my_pos + 1] == 0 or my_pos + 1 == opp_pos)
        and (board[my_pos + s] == 0 or my_pos + s == opp_pos)
        and (board[my_pos - 1] == 0 or my_pos - 1 == opp_pos)
    ):
      return -MATE_SCORE + ply

    # Check 2: Does opp_pos have 0 viable exits regardless of our move?
    n1 = opp_pos + ns
    n2 = opp_pos + 1
    n3 = opp_pos + s
    n4 = opp_pos - 1
    if (
        board[n1] <= (1 if n1 == my_pos else 0)
        and board[n2] <= (1 if n2 == my_pos else 0)
        and board[n3] <= (1 if n3 == my_pos else 0)
        and board[n4] <= (1 if n4 == my_pos else 0)
    ):
      return MATE_SCORE - (ply + 1)

    # Mate distance pruning
    low_m = -MATE_SCORE + ply
    high_m = MATE_SCORE - ply - 1
    if alpha < low_m:
      alpha = low_m
    if beta > high_m:
      beta = high_m
    if alpha >= beta:
      return alpha

    tt_key = bh ^ self.zme[my_pos] ^ self.zopp[opp_pos]
    tt_entry = self.tt.get(tt_key)
    tt_move = -1
    if tt_entry is not None:
      tt_depth, tt_flag, tt_score, tt_move = tt_entry
      if tt_depth >= depth:
        if tt_score > MATE_THRESHOLD:
          tt_score -= ply
        elif tt_score < -MATE_THRESHOLD:
          tt_score += ply
        if tt_flag == EXACT:
          return tt_score
        if tt_flag == LOWER and tt_score >= beta:
          return tt_score
        if tt_flag == UPPER and tt_score <= alpha:
          return tt_score

    if depth <= 0:
      return self.eval_pos(my_pos, opp_pos, ply)

    # Generate legal moves and order them
    opp_val = board[opp_pos]
    board[opp_pos] = 0
    moves = []
    killer = self.killers[ply]
    hist = self.history
    h_base = my_pos << 2

    for di, step, p1, p2 in (
        (0, ns, -1, 1),
        (1, 1, ns, s),
        (2, s, -1, 1),
        (3, -1, ns, s),
    ):
      nxt = my_pos + step
      if board[nxt]:
        while board[nxt]:
          nxt += step
        stop_pos = nxt - step
        d1 = board[stop_pos + p1]
        d2 = board[stop_pos + p2]
        d_back = board[stop_pos - step] - 1
        d_fwd = (opp_val - 1) if (nxt == opp_pos and opp_val >= 2) else 0
        ex = (d1 > 0) + (d2 > 0) + (d_back > 0) + (d_fwd > 0)

        if di == tt_move:
          order = 1_000_000
        elif ex == 0:
          order = -100_000
        else:
          order = (
              ex * 4000
              + (d1 + d2 + d_back + d_fwd) * 200
              + (2000 if di == killer else 0)
              + (1500 if nxt == opp_pos else 0)
              + hist[h_base + di]
          )
        moves.append((order, di, step, stop_pos, ex))

    board[opp_pos] = opp_val

    n_moves = len(moves)
    if n_moves > 1:
      moves.sort(reverse=True)
      next_depth = depth - 1
      next_ext = ext
    else:
      if ext < 8 and ply < 64:
        next_depth = depth
        next_ext = ext + 1
      else:
        next_depth = depth - 1
        next_ext = ext

    orig_alpha = alpha
    best_score = -MATE_SCORE
    best_di = moves[0][1]
    zdec = self.zdec

    for i, (_, di, step, stop_pos, ex) in enumerate(moves):
      # Make move
      nbh = bh
      c = my_pos
      while c != stop_pos:
        nd = board[c] - 1
        board[c] = nd
        nbh ^= zdec[c][nd]
        c += step

      # PVS search
      if i == 0:
        score = -self.negamax(
            opp_pos,
            stop_pos,
            nbh,
            next_depth,
            -beta,
            -alpha,
            ply + 1,
            next_ext,
        )
      else:
        r = 1 if (next_depth >= 2 and ex == 0) else 0
        score = -self.negamax(
            opp_pos,
            stop_pos,
            nbh,
            next_depth - r,
            -alpha - 1,
            -alpha,
            ply + 1,
            next_ext,
        )
        if score > alpha and (r > 0 or score < beta):
          score = -self.negamax(
              opp_pos,
              stop_pos,
              nbh,
              next_depth,
              -beta,
              -alpha,
              ply + 1,
              next_ext,
          )

      # Unmake move
      c = my_pos
      while c != stop_pos:
        board[c] += 1
        c += step

      if score > best_score:
        best_score = score
        best_di = di
        if score > alpha:
          alpha = score
          if alpha >= beta:
            self.killers[ply] = di
            hist[h_base + di] += depth * depth
            break

    # Store in TT
    if best_score <= orig_alpha:
      flag = UPPER
    elif best_score >= beta:
      flag = LOWER
    else:
      flag = EXACT

    store_score = best_score
    if store_score > MATE_THRESHOLD:
      store_score += ply
    elif store_score < -MATE_THRESHOLD:
      store_score -= ply
    self.tt[tt_key] = (depth, flag, store_score, best_di)

    return best_score

  def choose_move(self, ms_left: int) -> str:
    legal = self.get_legal_moves(self.my_pos, self.opp_pos)
    if not legal:
      return 'N'
    if len(legal) == 1:
      return legal[0][0]

    # Time budget calculation
    t_start = time.perf_counter()
    safety_ms = 400
    avail_ms = max(20, ms_left - safety_ms)
    total_dur = sum(self.board)
    est_turns = max(6, min(28, total_dur // 10))
    soft_sec = (avail_ms / est_turns) * 0.00085
    hard_sec = min(avail_ms * 0.00035, (avail_ms / est_turns) * 0.00165)
    self.deadline = t_start + hard_sec
    self.nodes = 0

    if len(self.tt) > 600_000:
      self.tt.clear()

    # Initial move ordering at root
    board = self.board
    s = self.stride
    ns = -s
    zdec = self.zdec
    my_pos = self.my_pos
    opp_pos = self.opp_pos
    bh = self.board_hash

    root_moves = []
    for d_char, step, stop_pos in legal:
      c = my_pos
      nbh = bh
      while c != stop_pos:
        nd = board[c] - 1
        board[c] = nd
        nbh ^= zdec[c][nd]
        c += step
      init_sc = -self.negamax(
          opp_pos, stop_pos, nbh, 0, -MATE_SCORE, MATE_SCORE, 1, 0
      )
      c = my_pos
      while c != stop_pos:
        board[c] += 1
        c += step
      root_moves.append([init_sc, d_char, step, stop_pos])

    root_moves.sort(key=lambda x: x[0], reverse=True)
    best_move = root_moves[0][1]
    best_score = root_moves[0][0]

    # Iterative deepening
    for depth in range(1, 64):
      if time.perf_counter() - t_start >= soft_sec:
        break
      try:
        alpha = -MATE_SCORE
        beta = MATE_SCORE
        cur_best_move = root_moves[0][1]
        cur_best_score = -MATE_SCORE

        for i, rm in enumerate(root_moves):
          _, d_char, step, stop_pos = rm
          c = my_pos
          nbh = bh
          while c != stop_pos:
            nd = board[c] - 1
            board[c] = nd
            nbh ^= zdec[c][nd]
            c += step

          try:
            if i == 0:
              sc = -self.negamax(
                  opp_pos, stop_pos, nbh, depth - 1, -beta, -alpha, 1, 0
              )
            else:
              sc = -self.negamax(
                  opp_pos,
                  stop_pos,
                  nbh,
                  depth - 1,
                  -alpha - 1,
                  -alpha,
                  1,
                  0,
              )
              if sc > alpha:
                sc = -self.negamax(
                    opp_pos, stop_pos, nbh, depth - 1, -beta, -alpha, 1, 0
                )
          finally:
            c = my_pos
            while c != stop_pos:
              board[c] += 1
              c += step

          rm[0] = sc
          if sc > cur_best_score:
            cur_best_score = sc
            cur_best_move = d_char
            if sc > alpha:
              alpha = sc

        root_moves.sort(key=lambda x: x[0], reverse=True)
        best_move = cur_best_move
        best_score = cur_best_score

        # Stop early if forced win in 1-2 plies found
        if best_score >= MATE_SCORE - 2:
          break
      except SearchTimeout:
        break

    return best_move


def main() -> None:
  botname = os.environ.get('BOTNAME', '')
  if not botname:
    sys.exit(1)

  try:
    sock = socket.create_connection(('localhost', 7474))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.sendall(f'{botname}\n'.encode('ascii'))
  except OSError:
    sys.exit(1)

  engine = ThinIceEngine()
  rfile = sock.makefile('r', encoding='ascii', newline='\n')

  try:
    while True:
      line = rfile.readline()
      if not line:
        break
      line = line.rstrip('\n')
      if not line:
        continue

      parts = line.split()
      cmd = parts[0]

      if cmd == 'GAME':
        w = int(parts[2])
        h = int(parts[3])
        side = parts[4]
        rows = []
        for _ in range(h):
          rline = rfile.readline()
          if not rline:
            return
          rows.append(rline.rstrip('\n').split()[1])
        engine.setup_game(w, h, side, rows)

      elif cmd == 'TURN':
        opp_move = parts[1]
        ms_left = int(parts[2])
        if opp_move != '-':
          engine.apply_move(False, opp_move)
        move_dir = engine.choose_move(ms_left)
        engine.apply_move(True, move_dir)
        sock.sendall(f'MOVE {move_dir}\n'.encode('ascii'))

      elif cmd == 'RESULT':
        continue

      elif cmd == 'TOURNAMENT_END':
        break
  except (OSError, EOFError):
    pass
  finally:
    try:
      rfile.close()
    except OSError:
      pass
    try:
      sock.close()
    except OSError:
      pass


if __name__ == '__main__':
  main()
