# bot author: Gemini 4 Argon (google/gemini-4-argon via OpenRouter)
# bot author: Gemini 2.5 Pro
import math
import os
import socket
import sys
import time

GAMMA = 0.962
GAMMA_TABLE = [GAMMA**i for i in range(200)]


class BoardInfo:
  __slots__ = (
      'W',
      'H',
      'num_cells',
      'is_floor',
      'floor_cells',
      'mirror_cell',
      'adj',
      'valid_moves',
      'dist',
      'centrality',
  )

  def __init__(self, W: int, H: int, rows: tuple[str, ...]):
    self.W = W
    self.H = H
    num_cells = W * H
    self.num_cells = num_cells
    is_floor = [False] * num_cells
    floor_cells = []
    mirror_cell = [0] * num_cells

    for y in range(H):
      row = rows[y]
      yW = y * W
      myW = (H - 1 - y) * W
      for x in range(W):
        u = yW + x
        mirror_cell[u] = myW + (W - 1 - x)
        if row[x] == '.':
          is_floor[u] = True
          floor_cells.append(u)

    self.is_floor = is_floor
    self.floor_cells = floor_cells
    self.mirror_cell = mirror_cell

    adj = [[] for _ in range(num_cells)]
    valid_moves = [[] for _ in range(num_cells)]

    for u in floor_cells:
      x = u % W
      y = u // W
      vm = [('STAY', u)]
      au = []
      if y > 0 and is_floor[u - W]:
        au.append(u - W)
        vm.append(('N', u - W))
      if x + 1 < W and is_floor[u + 1]:
        au.append(u + 1)
        vm.append(('E', u + 1))
      if y + 1 < H and is_floor[u + W]:
        au.append(u + W)
        vm.append(('S', u + W))
      if x > 0 and is_floor[u - 1]:
        au.append(u - 1)
        vm.append(('W', u - 1))
      adj[u] = au
      valid_moves[u] = vm

    self.adj = adj
    self.valid_moves = valid_moves

    dist = [[999] * num_cells for _ in range(num_cells)]
    for u in floor_cells:
      du = dist[u]
      du[u] = 0
      queue = [u]
      for curr in queue:
        nd = du[curr] + 1
        for nxt in adj[curr]:
          if du[nxt] == 999:
            du[nxt] = nd
            queue.append(nxt)
    self.dist = dist

    centrality = [0.0] * num_cells
    n_floors = len(floor_cells) if floor_cells else 1
    for u in floor_cells:
      du = dist[u]
      total_d = 0
      for v in floor_cells:
        d1 = du[v]
        d2 = du[mirror_cell[v]]
        total_d += d1 if d1 < d2 else d2
      centrality[u] = -(total_d / n_floors) + 0.08 * len(adj[u])
    self.centrality = centrality


class BotAgent:

  def __init__(self):
    self.board_cache: dict[tuple[int, int, tuple[str, ...]], BoardInfo] = {}
    self.learned_spawns: dict[
        tuple, dict[int, set[tuple[int, int, int]]]
    ] = {}
    self.current_board: BoardInfo | None = None
    self.board_full_key: tuple | None = None
    self.game_id: int = 0
    self.side: str = 'A'

    self.prev_gifts: dict[int, int] = {}
    self.prev_my_cell: int = -1
    self.prev_opp_cell: int = -1
    self.last_move_target: int = -1
    self.collision_target: int = -1
    self.collision_count: int = 0
    self.last_first_item_cell: int = -1

  def start_game(self, game_id: int, W: int, H: int, side: str, rows: list[str]):
    self.game_id = game_id
    self.side = side
    rows_tuple = tuple(rows)
    bkey = (W, H, rows_tuple)
    if bkey not in self.board_cache:
      self.board_cache[bkey] = BoardInfo(W, H, rows_tuple)
    self.current_board = self.board_cache[bkey]
    self.board_full_key = None

    self.prev_gifts = {}
    self.prev_my_cell = -1
    self.prev_opp_cell = -1
    self.last_move_target = -1
    self.collision_target = -1
    self.collision_count = 0
    self.last_first_item_cell = -1

  def _effective_distances(
      self, start_cell: int, block_cell: int, item_cells: list[int]
  ) -> list[int]:
    board = self.current_board
    dist = board.dist
    d_start = dist[start_cell]
    n_items = len(item_cells)
    res = [0] * n_items
    adjacent_block = d_start[block_cell] == 1
    adj_start = board.adj[start_cell]

    for i in range(n_items):
      tc = item_cells[i]
      d = d_start[tc]
      if d == 0:
        res[i] = 2
      elif adjacent_block and d >= 1:
        # Cannot step onto block_cell on the very next turn (Rule 2)
        best = d + 1  # Wait 1 turn if block_cell moves away
        for nb in adj_start:
          if nb != block_cell:
            cand = 1 + dist[nb][tc]
            if cand < best:
              best = cand
        res[i] = best
      else:
        res[i] = d
    return res

  def _build_routes(
      self,
      start_cell: int,
      turn_now: int,
      base_turn: int,
      item_cells: list[int],
      item_vals: list[float],
      item_ready: list[int],
      first_d_eff: list[int],
      other_first_arr: list[int],
  ) -> list[tuple[float, int, int, int, int, tuple[tuple[int, int], ...]]]:
    board = self.current_board
    dist = board.dist
    n_items = len(item_cells)
    if n_items == 0:
      return [(0.0, start_cell, turn_now - 1, 0, -1, ())]

    # Beam state: (heur_score, curr_cell, curr_turn, visited_mask, first_item_idx, trace)
    beam = []
    for i in range(n_items):
      d_eff = first_d_eff[i]
      arr_t = turn_now + d_eff - 1
      r_t = item_ready[i]
      if arr_t < r_t:
        arr_t = r_t
      if arr_t > 150:
        continue
      oth_t = other_first_arr[i]
      if arr_t < oth_t:
        w = 1.22 if (oth_t - arr_t <= 3) else 1.0
      elif arr_t == oth_t:
        w = 0.50
      else:
        diff = arr_t - oth_t
        w = 0.34 * (0.70**diff) if diff <= 6 else 0.03

      dt = arr_t - base_turn
      disc = GAMMA_TABLE[dt] if dt < 200 else 0.001
      h_score = item_vals[i] * w * disc
      # Small penalty if arriving too early at a future spawn and standing on the spawn cell itself
      if r_t > turn_now and dist[start_cell][item_cells[i]] == 0:
        h_score -= 0.05 * item_vals[i]
      beam.append((h_score, item_cells[i], arr_t + 1, 1 << i, i, ((i, arr_t),)))

    if not beam:
      return [(0.0, start_cell, turn_now - 1, 0, -1, ())]

    beam.sort(key=lambda x: x[0], reverse=True)
    beam = beam[:16]

    completed = list(beam)
    max_depth = 4 if n_items > 6 else min(5, n_items)

    for _ in range(1, max_depth):
      next_candidates = []
      for (
          h_score,
          curr_cell,
          curr_turn,
          v_mask,
          first_idx,
          trace,
      ) in beam:
        if curr_turn > 150:
          continue
        d_curr = dist[curr_cell]
        for i in range(n_items):
          if v_mask & (1 << i):
            continue
          d = d_curr[item_cells[i]]
          d_eff = 2 if d == 0 else d
          arr_t = curr_turn + d_eff - 1
          r_t = item_ready[i]
          if arr_t < r_t:
            arr_t = r_t
          if arr_t > 150:
            continue

          oth_t = other_first_arr[i]
          if arr_t < oth_t:
            w = 1.18 if (oth_t - arr_t <= 3) else 1.0
          elif arr_t == oth_t:
            w = 0.50
          else:
            diff = arr_t - oth_t
            w = 0.32 * (0.70**diff) if diff <= 6 else 0.03

          dt = arr_t - base_turn
          disc = GAMMA_TABLE[dt] if dt < 200 else 0.001
          inc = item_vals[i] * w * disc
          next_candidates.append((
              h_score + inc,
              item_cells[i],
              arr_t + 1,
              v_mask | (1 << i),
              first_idx,
              trace + ((i, arr_t),),
          ))

      if not next_candidates:
        break

      next_candidates.sort(key=lambda x: x[0], reverse=True)
      new_beam = []
      first_counts = {}
      for cand in next_candidates:
        f_idx = cand[4]
        cnt = first_counts.get(f_idx, 0)
        if cnt < 3:
          new_beam.append(cand)
          first_counts[f_idx] = cnt + 1
          if len(new_beam) >= 14:
            break
      beam = new_beam
      completed.extend(beam)

    completed.sort(key=lambda x: x[0], reverse=True)
    final_routes = []
    seen_first = {}
    seen_masks = set()
    for r in completed:
      f_idx = r[4]
      trace_key = (f_idx, r[3], r[1])
      if trace_key in seen_masks:
        continue
      cnt = seen_first.get(f_idx, 0)
      if cnt < 2:
        final_routes.append(r)
        seen_first[f_idx] = cnt + 1
        seen_masks.add(trace_key)
        if len(final_routes) >= 8:
          break
    return final_routes

  def _evaluate_post_state(
      self,
      pos_me: int,
      pos_opp: int,
      gifts_dict: dict[int, int],
      turn_now: int,
      base_turn: int,
      opp_weight: float,
  ) -> tuple[float, float, int]:
    board = self.current_board
    dist = board.dist
    centrality = board.centrality

    # Collect current gifts and known upcoming spawns
    item_cells = []
    item_vals = []
    item_ready = []

    spawns_map = (
        self.learned_spawns.get(self.board_full_key, {})
        if self.board_full_key
        else {}
    )

    # Check if clearing an existing gift unlocks a future spawn on that cell
    unlock_bonus = {}
    max_horizon = min(150, turn_now + 26)
    for t_sp in range(turn_now + 1, max_horizon + 1):
      sp_set = spawns_map.get(t_sp)
      if not sp_set:
        continue
      for c1, c2, gv in sp_set:
        if t_sp == turn_now + 1:
          # If either cell currently has a gift at turn_now, it CANNOT be both cleared and vacated by turn_now + 1
          if c1 in gifts_dict or c2 in gifts_dict:
            continue
          item_cells.append(c1)
          item_vals.append(gv * 0.94)
          item_ready.append(t_sp)
          if c2 != c1:
            item_cells.append(c2)
            item_vals.append(gv * 0.94)
            item_ready.append(t_sp)
        else:
          # t_sp >= turn_now + 2
          if c1 in gifts_dict:
            if dist[pos_me][c1] <= t_sp - turn_now - 1:
              unlock_bonus[c1] = unlock_bonus.get(c1, 0.0) + 0.35 * gv
          else:
            item_cells.append(c1)
            item_vals.append(gv * 0.90)
            item_ready.append(t_sp)
          if c2 != c1:
            if c2 in gifts_dict:
              if dist[pos_me][c2] <= t_sp - turn_now - 1:
                unlock_bonus[c2] = unlock_bonus.get(c2, 0.0) + 0.35 * gv
            else:
              item_cells.append(c2)
              item_vals.append(gv * 0.90)
              item_ready.append(t_sp)

    for cell, gv in gifts_dict.items():
      item_cells.append(cell)
      item_vals.append(float(gv) + unlock_bonus.get(cell, 0.0))
      item_ready.append(turn_now)

    n_items = len(item_cells)
    if n_items == 0:
      # No current gifts or near-horizon spawns; check far-horizon spawns if any
      far_bonus_me = 0.0
      far_bonus_opp = 0.0
      for t_sp in range(max_horizon + 1, 151):
        sp_set = spawns_map.get(t_sp)
        if not sp_set:
          continue
        for c1, c2, gv in sp_set:
          d_me = min(dist[pos_me][c1], dist[pos_me][c2])
          d_opp = min(dist[pos_opp][c1], dist[pos_opp][c2])
          far_bonus_me -= 0.015 * gv * abs(d_me - 1)
          far_bonus_opp -= 0.015 * gv * abs(d_opp - 1)

      pos_val_me = 0.08 * centrality[pos_me] + far_bonus_me
      pos_val_opp = 0.08 * centrality[pos_opp] + far_bonus_opp
      return (
          pos_val_me - opp_weight * pos_val_opp,
          pos_val_opp - 0.88 * pos_val_me,
          -1,
      )

    # Filter to top 16 items if too many
    if n_items > 16:
      d_me_row = dist[pos_me]
      d_opp_row = dist[pos_opp]
      scored_indices = []
      for i in range(n_items):
        c = item_cells[i]
        wait = max(0, item_ready[i] - turn_now)
        dm = max(d_me_row[c], wait)
        do = max(d_opp_row[c], wait)
        rel = item_vals[i] / (min(dm, do) + 2.0)
        scored_indices.append((rel, i))
      scored_indices.sort(reverse=True)
      keep = [idx for _, idx in scored_indices[:16]]
      item_cells = [item_cells[i] for i in keep]
      item_vals = [item_vals[i] for i in keep]
      item_ready = [item_ready[i] for i in keep]
      n_items = 16

    me_d_eff = self._effective_distances(pos_me, pos_opp, item_cells)
    opp_d_eff = self._effective_distances(pos_opp, pos_me, item_cells)

    my_first_arr = [0] * n_items
    opp_first_arr = [0] * n_items
    for i in range(n_items):
      rt = item_ready[i]
      am = turn_now + me_d_eff[i] - 1
      if am < rt:
        am = rt
      my_first_arr[i] = am

      ao = turn_now + opp_d_eff[i] - 1
      if ao < rt:
        ao = rt
      opp_first_arr[i] = ao

    routes_me = self._build_routes(
        pos_me,
        turn_now,
        base_turn,
        item_cells,
        item_vals,
        item_ready,
        me_d_eff,
        opp_first_arr,
    )
    routes_opp = self._build_routes(
        pos_opp,
        turn_now,
        base_turn,
        item_cells,
        item_vals,
        item_ready,
        opp_d_eff,
        my_first_arr,
    )

    k_me = len(routes_me)
    k_opp = len(routes_opp)

    # Pre-unpack opponent traces for fast head-to-head evaluation
    opp_maps = []
    for r_opp in routes_opp:
      mp = {}
      for idx, arr_t in r_opp[5]:
        mp[idx] = arr_t
      opp_maps.append(mp)

    # Compute opponent route weights based on opponent's baseline scores
    max_opp_h = routes_opp[0][0]
    opp_probs = []
    sum_w = 0.0
    for r_opp in routes_opp:
      w = math.exp(max(-10.0, (r_opp[0] - max_opp_h) / 2.2))
      opp_probs.append(w)
      sum_w += w
    inv_sum_w = 1.0 / sum_w if sum_w > 0 else 1.0
    opp_probs = [w * inv_sum_w for w in opp_probs]

    best_me_val = -1e9
    best_first_cell = -1
    opp_route_vals = [0.0] * k_opp

    for r_idx_me, r_me in enumerate(routes_me):
      _, end_cell_me, end_turn_me, mask_me, first_idx_me, trace_me = r_me
      d_end_me = dist[end_cell_me]

      # Future spawn positioning bonus for first item if waiting for spawn
      wait_pos_adj = 0.0
      if first_idx_me >= 0:
        f_cell = item_cells[first_idx_me]
        if item_ready[first_idx_me] > turn_now:
          d_raw = dist[pos_me][f_cell]
          if d_raw == 0:
            # Standing on a cell due to spawn later is risky/requires stepping off
            wait_pos_adj -= 0.06 * item_vals[first_idx_me]
          else:
            # Prefer standing at distance 1 (adjacent neighbor) ready to step in
            wait_pos_adj -= 0.008 * abs(d_raw - 1) * item_vals[first_idx_me]
        if f_cell == self.last_first_item_cell:
          wait_pos_adj += 0.10

      expected_val_me = 0.0

      for r_idx_opp in range(k_opp):
        r_opp = routes_opp[r_idx_opp]
        _, end_cell_opp, end_turn_opp, mask_opp, _, trace_opp = r_opp
        opp_map = opp_maps[r_idx_opp]
        d_end_opp = dist[end_cell_opp]

        my_pts = 0.0
        opp_pts = 0.0

        # 1. Evaluate items in our route
        for idx, t_me in trace_me:
          v = item_vals[idx]
          t_opp = opp_map.get(idx, 999)
          if t_opp == 999:
            # Check if opponent finishes their route and still reaches idx before t_me
            post_opp = max(
                end_turn_opp + d_end_opp[item_cells[idx]] - 1, item_ready[idx]
            )
            if post_opp < t_me:
              t_opp = post_opp
          if t_me < t_opp:
            dt = t_me - base_turn
            my_pts += v * (GAMMA_TABLE[dt] if dt < 200 else 0.001)
          elif t_me == t_opp:
            dt = t_me - base_turn
            disc = GAMMA_TABLE[dt] if dt < 200 else 0.001
            my_pts += 0.48 * v * disc
            opp_pts += 0.48 * v * disc
          else:
            dt = t_opp - base_turn
            if t_opp <= 150:
              opp_pts += v * (GAMMA_TABLE[dt] if dt < 200 else 0.001)

        # 2. Evaluate items in opponent's route not in our route
        for idx, t_opp in trace_opp:
          if not (mask_me & (1 << idx)):
            v = item_vals[idx]
            post_me = max(
                end_turn_me + d_end_me[item_cells[idx]] - 1, item_ready[idx]
            )
            if post_me < t_opp and post_me <= 150:
              dt = post_me - base_turn
              my_pts += 0.75 * v * (GAMMA_TABLE[dt] if dt < 200 else 0.001)
            elif post_me == t_opp and post_me <= 150:
              dt = t_opp - base_turn
              disc = GAMMA_TABLE[dt] if dt < 200 else 0.001
              my_pts += 0.40 * v * disc
              opp_pts += 0.50 * v * disc
            else:
              dt = t_opp - base_turn
              opp_pts += v * (GAMMA_TABLE[dt] if dt < 200 else 0.001)

        # 3. Residual territory value for remaining unvisited items
        both_mask = mask_me | mask_opp
        if both_mask != (1 << n_items) - 1:
          for k in range(n_items):
            if both_mask & (1 << k):
              continue
            ck = item_cells[k]
            rk = item_ready[k]
            vk = item_vals[k]
            est_me = max(end_turn_me + d_end_me[ck] - 1, rk)
            est_opp = max(end_turn_opp + d_end_opp[ck] - 1, rk)
            if est_me > 150 and est_opp > 150:
              continue
            if est_me < est_opp:
              dt = est_me - base_turn
              my_pts += 0.52 * vk * (GAMMA_TABLE[dt] if dt < 200 else 0.001)
            elif est_opp < est_me:
              dt = est_opp - base_turn
              opp_pts += 0.52 * vk * (GAMMA_TABLE[dt] if dt < 200 else 0.001)
            else:
              dt = est_me - base_turn
              disc = GAMMA_TABLE[dt] if dt < 200 else 0.001
              my_pts += 0.24 * vk * disc
              opp_pts += 0.24 * vk * disc

        pair_me_val = my_pts - opp_weight * opp_pts
        expected_val_me += opp_probs[r_idx_opp] * pair_me_val

        if r_idx_me == 0:
          opp_route_vals[r_idx_opp] = opp_pts - 0.88 * my_pts

      expected_val_me += wait_pos_adj
      if expected_val_me > best_me_val:
        best_me_val = expected_val_me
        best_first_cell = item_cells[first_idx_me] if first_idx_me >= 0 else -1

    pos_tie = 0.015 * (centrality[pos_me] - centrality[pos_opp])
    best_me_val += pos_tie
    best_opp_val = max(opp_route_vals) - pos_tie if opp_route_vals else -pos_tie
    return best_me_val, best_opp_val, best_first_cell

  def choose_move(
      self,
      turn: int,
      my_x: int,
      my_y: int,
      opp_x: int,
      opp_y: int,
      my_score: int,
      opp_score: int,
      gifts_list: list[tuple[int, int, int]],
  ) -> str:
    board = self.current_board
    W = board.W
    my_cell = my_y * W + my_x
    opp_cell = opp_y * W + opp_x

    current_gifts: dict[int, int] = {}
    for gx, gy, gv in gifts_list:
      current_gifts[gy * W + gx] = gv

    if turn == 1:
      init_gifts_key = tuple(sorted(current_gifts.items()))
      self.board_full_key = (
          board.W,
          board.H,
          tuple(board.floor_cells),
          init_gifts_key,
      )
      if self.board_full_key not in self.learned_spawns:
        self.learned_spawns[self.board_full_key] = {}
    else:
      # Record any newly spawned gifts on this turn
      if self.board_full_key is not None:
        sp_dict = self.learned_spawns[self.board_full_key]
        mirror_cell = board.mirror_cell
        for c, gv in current_gifts.items():
          if c not in self.prev_gifts:
            mc = mirror_cell[c]
            c1, c2 = (c, mc) if c <= mc else (mc, c)
            if turn not in sp_dict:
              sp_dict[turn] = set()
            sp_dict[turn].add((c1, c2, gv))

      # Check if we collided with opponent on turn - 1 (Rule 3)
      if (
          self.last_move_target != -1
          and self.last_move_target != self.prev_my_cell
          and self.last_move_target != self.prev_opp_cell
          and my_cell == self.prev_my_cell
          and opp_cell == self.prev_opp_cell
      ):
        if self.last_move_target == self.collision_target:
          self.collision_count += 1
        else:
          self.collision_target = self.last_move_target
          self.collision_count = 1
      else:
        self.collision_count = 0
        self.collision_target = -1

    # Adjust opponent weight based on score differential
    score_diff = my_score - opp_score
    if abs(score_diff) <= 10:
      opp_weight = 0.92
    elif score_diff > 10:
      opp_weight = 0.84
    else:
      opp_weight = 0.88

    my_moves = board.valid_moves[my_cell]
    opp_moves = board.valid_moves[opp_cell]
    n_my = len(my_moves)
    n_opp = len(opp_moves)

    payoff_me = [[0.0] * n_opp for _ in range(n_my)]
    payoff_opp = [[0.0] * n_opp for _ in range(n_my)]
    first_target_matrix = [[-1] * n_opp for _ in range(n_my)]

    eval_cache: dict[tuple, tuple[float, float, int]] = {}
    spawns_next = (
        self.learned_spawns[self.board_full_key].get(turn + 1)
        if (self.board_full_key and turn < 150)
        else None
    )

    for i, (m_str_me, t_me) in enumerate(my_moves):
      for j, (m_str_opp, t_opp) in enumerate(opp_moves):
        ns_me = t_me
        ns_opp = t_opp
        # Rule 2: blocked if entering opponent's starting cell
        if ns_me == opp_cell:
          ns_me = my_cell
        if ns_opp == my_cell:
          ns_opp = opp_cell
        # Rule 3: both blocked if entering the same cell
        if ns_me == ns_opp:
          ns_me = my_cell
          ns_opp = opp_cell

        imm_my = current_gifts.get(ns_me, 0) if ns_me != my_cell else 0
        imm_opp = current_gifts.get(ns_opp, 0) if ns_opp != opp_cell else 0

        if turn == 150:
          f_my = my_score + imm_my
          f_opp = opp_score + imm_opp
          win_b = (
              500.0 if f_my > f_opp else (0.0 if f_my == f_opp else -500.0)
          )
          win_b_opp = -win_b
          payoff_me[i][j] = win_b + (f_my - opp_weight * f_opp)
          payoff_opp[i][j] = win_b_opp + (f_opp - 0.88 * f_my)
          continue

        # Construct gifts after turn t moves and t + 1 spawns
        next_gifts = dict(current_gifts)
        if imm_my > 0:
          del next_gifts[ns_me]
        if imm_opp > 0:
          next_gifts.pop(ns_opp, None)

        if spawns_next:
          for c1, c2, gv in spawns_next:
            if (
                c1 not in next_gifts
                and c2 not in next_gifts
                and ns_me != c1
                and ns_me != c2
                and ns_opp != c1
                and ns_opp != c2
            ):
              next_gifts[c1] = gv
              next_gifts[c2] = gv

        state_key = (ns_me, ns_opp, frozenset(next_gifts.items()))
        cached = eval_cache.get(state_key)
        if cached is None:
          cached = self._evaluate_post_state(
              ns_me, ns_opp, next_gifts, turn + 1, turn, opp_weight
          )
          eval_cache[state_key] = cached

        fut_me, fut_opp, f_cell = cached
        val_me = (imm_my - opp_weight * imm_opp) + fut_me
        val_opp = (imm_opp - 0.88 * imm_my) + fut_opp

        # Penalize repeating a stalemate collision when tied or losing
        if (
            self.collision_count >= 2
            and t_me == self.collision_target
            and ns_me == my_cell
            and ns_opp == opp_cell
        ):
          if my_score < opp_score:
            val_me -= 4.5 * self.collision_count
          elif my_score == opp_score:
            val_me -= 2.0 * self.collision_count

        # Slight preference against unnecessary back-and-forth when no gift collected
        if (
            imm_my == 0
            and ns_me == self.prev_my_cell
            and ns_me != my_cell
            and len(current_gifts) == len(self.prev_gifts)
        ):
          val_me -= 0.12

        payoff_me[i][j] = val_me
        payoff_opp[i][j] = val_opp
        first_target_matrix[i][j] = f_cell

    # Estimate opponent move distribution P(j)
    opp_scores = [0.0] * n_opp
    for j in range(n_opp):
      # Opponent assumes we don't make our worst blunders
      col_vals = [payoff_opp[i][j] for i in range(n_my)]
      opp_scores[j] = sum(col_vals) / n_my + 0.5 * max(col_vals)

    max_os = max(opp_scores)
    opp_probs = [math.exp(max(-12.0, (s - max_os) / 1.5)) for s in opp_scores]
    sum_op = sum(opp_probs)
    opp_probs = [p / sum_op for p in opp_probs]

    # Incorporate empirical collision observation if opponent repeatedly targeted collision_target
    if self.collision_count >= 1 and self.collision_target != -1:
      rep_p = 0.62 if self.collision_count == 1 else 0.92
      for j, (_, t_opp) in enumerate(opp_moves):
        if t_opp == self.collision_target:
          for k in range(n_opp):
            if k == j:
              opp_probs[k] = rep_p + (1.0 - rep_p) * opp_probs[k]
            else:
              opp_probs[k] *= 1.0 - rep_p
          break

    best_i = 0
    best_ev = -1e18
    for i, (m_str_me, t_me) in enumerate(my_moves):
      # Moving directly into opp_cell is always blocked by Rule 2, equivalent to STAY
      if t_me == opp_cell and t_me != my_cell:
        continue
      ev = 0.0
      for j in range(n_opp):
        ev += opp_probs[j] * payoff_me[i][j]
      if ev > best_ev:
        best_ev = ev
        best_i = i

    chosen_move, chosen_target = my_moves[best_i]
    self.prev_gifts = current_gifts
    self.prev_my_cell = my_cell
    self.prev_opp_cell = opp_cell
    self.last_move_target = chosen_target
    best_opp_j = max(range(n_opp), key=lambda j: opp_probs[j])
    self.last_first_item_cell = first_target_matrix[best_i][best_opp_j]

    return chosen_move


def main():
  botname = os.environ.get('BOTNAME', '')
  if not botname:
    sys.exit(1)

  try:
    sock = socket.create_connection(('localhost', 7474))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.settimeout(None)
  except Exception:
    sys.exit(1)

  try:
    sock.sendall(f'{botname}\n'.encode('ascii'))
    sock_file = sock.makefile('r', encoding='ascii', newline='\n')
    agent = BotAgent()

    game_id = 0
    W = 0
    H = 0
    side = 'A'
    rows: list[str] = []

    for line in sock_file:
      line = line.rstrip('\n')
      if not line:
        continue
      parts = line.split()
      cmd = parts[0]

      if cmd == 'TURN':
        turn = int(parts[1])
        try:
          my_x = int(parts[2])
          my_y = int(parts[3])
          opp_x = int(parts[4])
          opp_y = int(parts[5])
          my_score = int(parts[6])
          opp_score = int(parts[7])
          n_gifts = int(parts[8])
          gifts_list = []
          idx = 9
          for _ in range(n_gifts):
            gifts_list.append(
                (int(parts[idx]), int(parts[idx + 1]), int(parts[idx + 2]))
            )
            idx += 3
          move_str = agent.choose_move(
              turn,
              my_x,
              my_y,
              opp_x,
              opp_y,
              my_score,
              opp_score,
              gifts_list,
          )
        except Exception:
          move_str = 'STAY'
        sock.sendall(f'MOVE {game_id} {turn} {move_str}\n'.encode('ascii'))

      elif cmd == 'GAME':
        game_id = int(parts[1])
        W = int(parts[2])
        H = int(parts[3])
        side = parts[4]
        rows = []

      elif cmd == 'ROW':
        rows.append(parts[2])
        if len(rows) == H:
          agent.start_game(game_id, W, H, side, rows)

      elif cmd == 'RESULT':
        pass

      elif cmd == 'TOURNAMENT_END':
        break

  except Exception:
    pass
  finally:
    try:
      sock.close()
    except Exception:
      pass


if __name__ == '__main__':
  main()
