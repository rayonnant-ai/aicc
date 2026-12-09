# bot author: Gemini 4 Argon (google/gemini-4-argon via OpenRouter)
# bot author: Wallace-3.10-SleighPacker
import os
import sys
import math
import time
import random
import socket


def validate_solution(W, boxes, placements):
    N = len(boxes)
    if len(placements) != N:
        return False, -1, -1
    seen = [False] * N
    rects = [None] * N
    L = 0
    S = 0
    for p in placements:
        b_id, x, y, bw, bh, rot = p
        if not (0 <= b_id < N) or seen[b_id]:
            return False, -1, -1
        if not (isinstance(x, int) and isinstance(y, int) and rot in (0, 1)):
            return False, -1, -1
        w0, h0 = boxes[b_id]
        exp_w = h0 if rot == 1 else w0
        exp_h = w0 if rot == 1 else h0
        if bw != exp_w or bh != exp_h:
            return False, -1, -1
        if x < 0 or y < 0 or x + bw > W:
            return False, -1, -1
        seen[b_id] = True
        top = y + bh
        if top > L:
            L = top
        S += top
        rects[b_id] = (x, y, x + bw, top)
    for i in range(N):
        x1, y1, x2, y2 = rects[i]
        for j in range(i + 1, N):
             ox1, oy1, ox2, oy2 = rects[j]
             if x1 < ox2 and ox1 < x2 and y1 < oy2 and oy1 < y2:
                 return False, -1, -1
    return True, L, S


def fallback_shelf_pack(W, boxes):
    N = len(boxes)
    order = sorted(range(N), key=lambda i: max(boxes[i][0], boxes[i][1]), reverse=True)
    placements = []
    cur_x = 0
    cur_y = 0
    shelf_h = 0
    for i in order:
        w0, h0 = boxes[i]
        if w0 >= h0:
            bw, bh, rot = w0, h0, 0
        else:
            bw, bh, rot = h0, w0, 1
        if cur_x + bw > W:
            cur_y += shelf_h
            cur_x = 0
            shelf_h = 0
        placements.append([i, cur_x, cur_y, bw, bh, rot])
        cur_x += bw
        if bh > shelf_h:
            shelf_h = bh
    return placements


def compact_down(placements, W):
    placements.sort(key=lambda p: (p[2], p[2] + p[4]))
    H = [0] * W
    L = 0
    S = 0
    for p in placements:
        x = p[1]
        bw = p[3]
        bh = p[4]
        x2 = x + bw
        by = max(H[x:x2])
        p[2] = by
        top = by + bh
        H[x:x2] = [top] * bw
        if top > L:
            L = top
        S += top
    return L, S, H


def level_roof_boxes(placements, W, L, S, H):
    N = len(placements)
    for _ in range(N):
        exposed = []
        for idx, p in enumerate(placements):
            x = p[1]
            bw = p[3]
            top = p[2] + p[4]
            is_exp = True
            for col in range(x, x + bw):
                if H[col] != top:
                    is_exp = False
                    break
            if is_exp:
                exposed.append((top, idx))
        if not exposed:
            break
        exposed.sort(reverse=True)
        moved = False
        for old_top, idx in exposed:
            p = placements[idx]
            b_id, old_x, old_y, old_bw, old_bh, old_rot = p
            H_rem = H[:]
            old_x2 = old_x + old_bw
            for col in range(old_x, old_x2):
                H_rem[col] = 0
            for j, pj in enumerate(placements):
                if j == idx:
                    continue
                jx = pj[1]
                jx2 = jx + pj[3]
                if jx < old_x2 and old_x < jx2:
                    jtop = pj[2] + pj[4]
                    c1 = old_x if old_x > jx else jx
                    c2 = old_x2 if old_x2 < jx2 else jx2
                    for col in range(c1, c2):
                        if jtop > H_rem[col]:
                            H_rem[col] = jtop

            best_top = old_top
            best_score = (old_top, 0)
            best_cfg = None
            for rot_try, bw_try, bh_try in ((old_rot, old_bw, old_bh), (1 - old_rot, old_bh, old_bw)):
                if bw_try > W:
                    continue
                limit_x = W - bw_try + 1
                for x_try in range(limit_x):
                    base_y = max(H_rem[x_try:x_try + bw_try])
                    top_try = base_y + bh_try
                    if top_try < best_top:
                        wall_match = 0
                        if x_try == 0 or H_rem[x_try - 1] == top_try:
                            wall_match += 1
                        if x_try + bw_try == W or H_rem[x_try + bw_try] == top_try:
                            wall_match += 1
                        best_top = top_try
                        best_score = (top_try, -wall_match)
                        best_cfg = (x_try, base_y, bw_try, bh_try, rot_try)
                    elif top_try == best_top and best_cfg is not None:
                        wall_match = 0
                        if x_try == 0 or H_rem[x_try - 1] == top_try:
                            wall_match += 1
                        if x_try + bw_try == W or H_rem[x_try + bw_try] == top_try:
                            wall_match += 1
                        if (top_try, -wall_match) < best_score:
                            best_score = (top_try, -wall_match)
                            best_cfg = (x_try, base_y, bw_try, bh_try, rot_try)

            if best_cfg is not None:
                nx, ny, nbw, nbh, nrot = best_cfg
                p[1] = nx
                p[2] = ny
                p[3] = nbw
                p[4] = nbh
                p[5] = nrot
                ntop = ny + nbh
                for col in range(nx, nx + nbw):
                    H_rem[col] = ntop
                H = H_rem
                S -= (old_top - ntop)
                L = max(H)
                moved = True
                break
        if not moved:
            break
    return L, S, H


def slice_and_flip_optimize(placements, W, L, S, H):
    best_p = [p[:] for p in placements]
    best_L = L
    best_S = S
    best_H = H[:]

    # 1. Try full vertical flip + compact_down + level_roof_boxes
    flipped = [[p[0], p[1], best_L - (p[2] + p[4]), p[3], p[4], p[5]] for p in best_p]
    fL, fS, fH = compact_down(flipped, W)
    fL, fS, fH = level_roof_boxes(flipped, W, fL, fS, fH)
    if (fL, fS) < (best_L, best_S):
        best_p = flipped
        best_L = fL
        best_S = fS
        best_H = fH

    # 2. Check for horizontal cut lines to apply Smith's rule & per-slice flipping
    if best_L > 1:
        diff = [0] * (best_L + 1)
        for p in best_p:
            y1 = p[2]
            y2 = y1 + p[4]
            if y1 < y2:
                diff[y1] += 1
                diff[y2] -= 1
        cuts = [0]
        active = 0
        for y in range(best_L):
            active += diff[y]
            if y > 0 and active == 0:
                cuts.append(y)
        cuts.append(best_L)

        if len(cuts) > 2:
            slices = []
            for s_idx in range(len(cuts) - 1):
                y_start = cuts[s_idx]
                y_end = cuts[s_idx + 1]
                sh = y_end - y_start
                if sh <= 0:
                    continue
                s_boxes = [p[:] for p in best_p if y_start <= p[2] and p[2] + p[4] <= y_end]
                if not s_boxes:
                    continue
                orig_s = 0
                for p in s_boxes:
                    p[2] -= y_start
                    orig_s += p[2] + p[4]
                flip_boxes = [[p[0], p[1], sh - (p[2] + p[4]), p[3], p[4], p[5]] for p in s_boxes]
                fl_L, fl_S, _ = compact_down(flip_boxes, W)
                if fl_L <= sh and fl_S < orig_s:
                    s_boxes = flip_boxes
                    sh = fl_L
                slices.append((len(s_boxes) / sh, sh, s_boxes))

            slices.sort(key=lambda item: item[0], reverse=True)
            reordered = []
            cur_y = 0
            for _, sh, s_boxes in slices:
                for p in s_boxes:
                    reordered.append([p[0], p[1], p[2] + cur_y, p[3], p[4], p[5]])
                cur_y += sh
            if len(reordered) == len(best_p):
                rL, rS, rH = compact_down(reordered, W)
                rL, rS, rH = level_roof_boxes(reordered, W, rL, rS, rH)
                if (rL, rS) < (best_L, best_S):
                    best_p = reordered
                    best_L = rL
                    best_S = rS
                    best_H = rH

    return best_p, best_L, best_S, best_H


def polish_packing(placements, W):
    work = [p[:] for p in placements]
    L, S, H = compact_down(work, W)
    L, S, H = level_roof_boxes(work, W, L, S, H)
    work, L, S, H = slice_and_flip_optimize(work, W, L, S, H)

    # Try rotating tall boxes in place from top to bottom
    indices = sorted(range(len(work)), key=lambda idx: work[idx][2] + work[idx][4], reverse=True)
    for idx in indices:
        p = work[idx]
        bw, bh = p[3], p[4]
        if bh <= bw or bh > W:
            continue
        old_x = p[1]
        cand_xs = [min(old_x, W - bh)]
        mid_x = max(0, min(W - bh, old_x - (bh - bw) // 2))
        if mid_x not in cand_xs:
            cand_xs.append(mid_x)
        left_x = max(0, min(W - bh, old_x - (bh - bw)))
        if left_x not in cand_xs:
            cand_xs.append(left_x)

        for nx in cand_xs:
            trial = [q[:] for q in work]
            trial[idx][1] = nx
            trial[idx][3] = bh
            trial[idx][4] = bw
            trial[idx][5] = 1 - trial[idx][5]
            tL, tS, tH = compact_down(trial, W)
            if (tL, tS) < (L, S):
                tL, tS, tH = level_roof_boxes(trial, W, tL, tS, tH)
                trial, tL, tS, tH = slice_and_flip_optimize(trial, W, tL, tS, tH)
                work, L, S, H = trial, tL, tS, tH
                break

    # Try horizontal reflection + compact_down + level_roof_boxes
    hflip = [[p[0], W - (p[1] + p[3]), p[2], p[3], p[4], p[5]] for p in work]
    hL, hS, hH = compact_down(hflip, W)
    hL, hS, hH = level_roof_boxes(hflip, W, hL, hS, hH)
    if (hL, hS) < (L, S):
        work, L, S, H = hflip, hL, hS, hH

    return work, L, S


class FastSkylineDecoder:
    def __init__(self, W, boxes):
        self.W = W
        self.boxes = boxes
        self.N = len(boxes)
        self.w0 = [b[0] for b in boxes]
        self.h0 = [b[1] for b in boxes]
        self.min_dims = [min(b[0], b[1]) for b in boxes]
        self.max_dims = [max(b[0], b[1]) for b in boxes]
        self.areas = [b[0] * b[1] for b in boxes]
        self.global_min_dim = min(self.min_dims)

        self.base_dim_count = [0] * (W + 1)
        self.width_boxes = [[] for _ in range(W + 1)]
        self.height_boxes = [[] for _ in range(W + 1)]

        for i, (bw0, bh0) in enumerate(boxes):
            self.base_dim_count[bw0] += 1
            self.base_dim_count[bh0] += 1
            self.width_boxes[bw0].append((i, 0, bh0))
            self.height_boxes[bh0].append((i, 0, bw0))
            self.width_boxes[bh0].append((i, 1, bw0))
            self.height_boxes[bw0].append((i, 1, bh0))

    def get_box_orientations(self, i, mode, seg_w, wall_h):
        bw0 = self.w0[i]
        bh0 = self.h0[i]
        if mode == 0:
            if bw0 >= bh0:
                return ((0, bw0, bh0), (1, bh0, bw0))
            return ((1, bh0, bw0), (0, bw0, bh0))
        elif mode == 1:
            if bw0 < bh0:
                return ((0, bw0, bh0), (1, bh0, bw0))
            return ((1, bh0, bw0), (0, bw0, bh0))
        elif mode == 2:
            f0 = bw0 <= seg_w
            f1 = bh0 <= seg_w
            if f0 and f1:
                if bw0 >= bh0:
                    return ((0, bw0, bh0), (1, bh0, bw0))
                return ((1, bh0, bw0), (0, bw0, bh0))
            elif f0:
                return ((0, bw0, bh0), (1, bh0, bw0))
            return ((1, bh0, bw0), (0, bw0, bh0))
        else:
            if abs(bh0 - wall_h) <= abs(bw0 - wall_h):
                return ((0, bw0, bh0), (1, bh0, bw0))
            return ((1, bh0, bw0), (0, bw0, bh0))

    def decode(self, order, rot_mode, L_target, variant=0, raise_thresh=0):
        W = self.W
        N = self.N
        w0 = self.w0
        h0 = self.h0
        width_boxes = self.width_boxes
        height_boxes = self.height_boxes
        g_min_dim = self.global_min_dim
        dim_count = self.base_dim_count[:]

        pos = [0] * N
        for idx, b_id in enumerate(order):
            pos[b_id] = idx

        placed = [False] * N
        placements = [None] * N
        placed_count = 0
        head_idx = 0
        sky = [[0, W, 0]]
        any_raised = False
        INF = 1000000000

        while placed_count < N:
            # Find lowest segment (tie-break by narrowest width, then leftmost x)
            min_y = sky[0][2]
            min_w = sky[0][1]
            min_idx = 0
            num_sky = len(sky)
            for idx in range(1, num_sky):
                sy = sky[idx][2]
                if sy < min_y or (sy == min_y and sky[idx][1] < min_w):
                    min_y = sy
                    min_w = sky[idx][1]
                    min_idx = idx

            seg = sky[min_idx]
            x, w, y = seg[0], seg[1], seg[2]
            y_L = sky[min_idx - 1][2] if min_idx > 0 else INF
            y_R = sky[min_idx + 1][2] if min_idx + 1 < num_sky else INF
            ny = y_L if y_L < y_R else y_R
            h_L = y_L - y
            h_R = y_R - y
            h_C = L_target - y

            best_tier = -100
            best_neg_pos = -INF
            best_sub = -INF
            best_cand = None

            if w >= g_min_dim and h_C >= g_min_dim:
                # Step A: Exact width matches (bw == w)
                for i, rot, bh in width_boxes[w]:
                    if placed[i] or bh > h_C:
                        continue
                    if bh == h_L and bh == h_R:
                        tier = 70
                    elif bh == h_L or bh == h_R:
                        tier = 60
                    elif bh == h_C:
                        tier = 58
                    elif h_C - bh >= g_min_dim:
                        tier = 50
                    else:
                        tier = 40
                    npos = -pos[i]
                    sub = -bh if variant == 0 else bh
                    if tier > best_tier or (tier == best_tier and (npos > best_neg_pos or (npos == best_neg_pos and sub > best_sub))):
                        best_tier = tier
                        best_neg_pos = npos
                        best_sub = sub
                        best_cand = (i, rot, w, bh, 0)

                # Step B: Exact wall / ceiling height matches (bh in {h_L, h_R, h_C}, bw < w)
                if best_tier < 60:
                    wall_targets = []
                    if 1 <= h_L <= W and h_L <= h_C:
                        wall_targets.append((h_L, 0, True))
                    if 1 <= h_R <= W and h_R <= h_C:
                        if h_R != h_L:
                            wall_targets.append((h_R, 1, True))
                    if 1 <= h_C <= W and h_C != h_L and h_C != h_R:
                        wall_targets.append((h_C, 0 if h_L >= h_R else 1, False))

                    for target_h, pref_side, is_side_wall in wall_targets:
                        for i, rot, bw in height_boxes[target_h]:
                            if placed[i] or bw >= w:
                                continue
                            rem_w = w - bw
                            same_box_has_rem = 1 if (w0[i] == rem_w or h0[i] == rem_w) else 0
                            can_pair = dim_count[rem_w] > same_box_has_rem
                            if is_side_wall:
                                if can_pair:
                                    tier = 55 if variant == 1 else 45
                                elif rem_w >= g_min_dim:
                                    tier = 35
                                else:
                                    tier = 20
                            else:
                                if can_pair:
                                    tier = 38
                                elif rem_w >= g_min_dim:
                                    tier = 28
                                else:
                                    tier = 18
                            npos = -pos[i]
                            sub = bw
                            if tier > best_tier or (tier == best_tier and (npos > best_neg_pos or (npos == best_neg_pos and sub > best_sub))):
                                best_tier = tier
                                best_neg_pos = npos
                                best_sub = sub
                                best_cand = (i, rot, bw, target_h, pref_side)

                # Optional notch smoothing if raise_thresh > 0 and no exact width/wall match
                if best_tier < 25 and raise_thresh > 0 and ny < INF:
                    dh = ny - y
                    if dh <= raise_thresh * 2 and w * dh <= W and ny + g_min_dim <= L_target:
                        sky[min_idx][2] = ny
                        any_raised = True
                        p = min_idx
                        if p + 1 < len(sky) and sky[p + 1][2] == ny:
                            sky[p][1] += sky[p + 1][1]
                            del sky[p + 1]
                        if p > 0 and sky[p - 1][2] == ny:
                            sky[p - 1][1] += sky[p][1]
                            del sky[p]
                        continue

                # Step C: Scan priority order if no strong wall/width match was found
                if best_tier < 25:
                    while head_idx < N and placed[order[head_idx]]:
                        head_idx += 1
                    side_default = 0 if h_L >= h_R else 1
                    wall_ref = h_L if h_L < h_R else h_R
                    lookahead = 0
                    max_lookahead = 1 if variant == 0 else 8
                    for idx in range(head_idx, N):
                        i = order[idx]
                        if placed[i]:
                            continue
                        if self.min_dims[i] > w or self.min_dims[i] > h_C:
                            continue
                        orients = self.get_box_orientations(i, rot_mode[i], w, wall_ref)
                        for rot, bw, bh in orients:
                            if bw <= w and bh <= h_C:
                                rem_w = w - bw
                                same_rem = 1 if (w0[i] == rem_w or h0[i] == rem_w) else 0
                                if dim_count[rem_w] > same_rem:
                                    tier = 15
                                elif rem_w >= g_min_dim:
                                    tier = 10
                                else:
                                    tier = 5
                                npos = -idx
                                sub = -bh
                                if tier > best_tier or (tier == best_tier and (npos > best_neg_pos or (npos == best_neg_pos and sub > best_sub))):
                                    best_tier = tier
                                    best_neg_pos = npos
                                    best_sub = sub
                                    best_cand = (i, rot, bw, bh, side_default)
                                if tier == 15:
                                    break
                        if best_tier >= 15:
                            break
                        if best_tier >= 10:
                            lookahead += 1
                            if lookahead >= max_lookahead:
                                break

            if best_cand is None:
                # No box fits in w under L_target
                if ny < L_target:
                    sky[min_idx][2] = ny
                    any_raised = True
                    p = min_idx
                    if p + 1 < len(sky) and sky[p + 1][2] == ny:
                        sky[p][1] += sky[p + 1][1]
                        del sky[p + 1]
                    if p > 0 and sky[p - 1][2] == ny:
                        sky[p - 1][1] += sky[p][1]
                        del sky[p]
                    continue

                # ny >= L_target: find candidate that minimizes y + bh (or raise if ny is lower)
                while head_idx < N and placed[order[head_idx]]:
                    head_idx += 1
                side_default = 0 if h_L >= h_R else 1
                min_top = INF
                fallback_cand = None
                for idx in range(head_idx, N):
                    i = order[idx]
                    if placed[i] or self.min_dims[i] > w:
                        continue
                    bw0, bh0 = w0[i], h0[i]
                    if bw0 <= w:
                        top0 = y + bh0
                        if top0 < min_top or (top0 == min_top and bw0 == w):
                            min_top = top0
                            fallback_cand = (i, 0, bw0, bh0, side_default)
                    if bh0 <= w:
                        top1 = y + bw0
                        if top1 < min_top or (top1 == min_top and bh0 == w):
                            min_top = top1
                            fallback_cand = (i, 1, bh0, bw0, side_default)

                if fallback_cand is None or ny < min_top:
                    sky[min_idx][2] = ny
                    any_raised = True
                    p = min_idx
                    if p + 1 < len(sky) and sky[p + 1][2] == ny:
                        sky[p][1] += sky[p + 1][1]
                        del sky[p + 1]
                    if p > 0 and sky[p - 1][2] == ny:
                        sky[p - 1][1] += sky[p][1]
                        del sky[p]
                    continue
                best_cand = fallback_cand

            # Place best_cand
            b_id, rot, bw, bh, side = best_cand
            placed[b_id] = True
            dim_count[w0[b_id]] -= 1
            dim_count[h0[b_id]] -= 1
            px = x if (side == 0 or bw == w) else (x + w - bw)
            placements[placed_count] = [b_id, px, y, bw, bh, rot]
            placed_count += 1

            top_y = y + bh
            if bw == w:
                sky[min_idx][2] = top_y
                p = min_idx
            elif side == 0:
                sky[min_idx][0] = x + bw
                sky[min_idx][1] = w - bw
                sky.insert(min_idx, [x, bw, top_y])
                p = min_idx
            else:
                sky[min_idx][1] = w - bw
                sky.insert(min_idx + 1, [x + w - bw, bw, top_y])
                p = min_idx + 1

            if p + 1 < len(sky) and sky[p + 1][2] == top_y:
                sky[p][1] += sky[p + 1][1]
                del sky[p + 1]
            if p > 0 and sky[p - 1][2] == top_y:
                sky[p - 1][1] += sky[p][1]
                del sky[p]

        if any_raised:
            L, S, _ = compact_down(placements, W)
        else:
            L = 0
            S = 0
            for p in placements:
                top = p[2] + p[4]
                if top > L:
                    L = top
                S += top

        peak_area = 0
        for p in placements:
            top = p[2] + p[4]
            if top > L_target:
                peak_area += p[3] * (top - L_target)

        return placements, L, S, peak_area


def greedy_best_fit_skyline(W, boxes, rule_id, L_target):
    N = len(boxes)
    placed = [False] * N
    placements = []
    induced_order = []
    induced_rot = [0] * N
    sky = [[0, W, 0]]
    INF = 1000000000
    min_dim = min(min(b[0], b[1]) for b in boxes)
    dim_count = [0] * (W + 1)
    for bw0, bh0 in boxes:
        dim_count[bw0] += 1
        dim_count[bh0] += 1

    while len(placements) < N:
        min_y = sky[0][2]
        min_w = sky[0][1]
        min_idx = 0
        for idx in range(1, len(sky)):
            sy = sky[idx][2]
            if sy < min_y or (sy == min_y and sky[idx][1] < min_w):
                min_y = sy
                min_w = sky[idx][1]
                min_idx = idx

        x, w, y = sky[min_idx]
        y_L = sky[min_idx - 1][2] if min_idx > 0 else INF
        y_R = sky[min_idx + 1][2] if min_idx + 1 < len(sky) else INF
        ny = y_L if y_L < y_R else y_R
        h_L = y_L - y
        h_R = y_R - y
        h_C = L_target - y
        wall_min = h_L if h_L < h_R else h_R

        best_score = None
        best_cand = None

        for i in range(N):
            if placed[i]:
                continue
            w0, h0 = boxes[i]
            if w0 > w and h0 > w:
                continue
            area = w0 * h0
            for rot, bw, bh in ((0, w0, h0), (1, h0, w0)):
                if bw > w:
                    continue
                under_ceil = 1 if (y + bh <= L_target) else 0
                rem_w = w - bw
                same_rem = 1 if (w0 == rem_w or h0 == rem_w) else 0
                can_pair = 1 if (rem_w > 0 and dim_count[rem_w] > same_rem) else 0
                no_dead_w = 1 if (rem_w == 0 or rem_w >= min_dim or can_pair) else 0

                if bw == w:
                    side = 0
                    if bh == h_L and bh == h_R:
                        fit = 6
                    elif bh == h_L or bh == h_R or bh == h_C:
                        fit = 5
                    else:
                        fit = 4
                else:
                    if bh == h_L:
                        side = 0
                        fit = 3 if (can_pair or rem_w >= min_dim) else 2
                    elif bh == h_R:
                        side = 1
                        fit = 3 if (can_pair or rem_w >= min_dim) else 2
                    else:
                        side = 0 if h_L >= h_R else 1
                        fit = 2 if (bh == h_C and no_dead_w) else (1 if can_pair else (0 if no_dead_w else -1))

                if rule_id == 0:
                    sc = (under_ceil, fit, bw, area, -bh)
                elif rule_id == 1:
                    sc = (under_ceil, fit, can_pair, -abs(bh - wall_min), bw, area)
                elif rule_id == 2:
                    sc = (under_ceil, fit, -bh, bw, area)
                elif rule_id == 3:
                    sc = (under_ceil, fit, area, -bh, bw)
                elif rule_id == 4:
                    at_border = (x == 0 or x + w == W)
                    sc = (under_ceil, fit, bh if at_border else -bh, bw, area)
                elif rule_id == 5:
                    sc = (under_ceil, fit, -(y + bh), -area, bw)
                elif rule_id == 6:
                    sc = (under_ceil, bw == w, can_pair, fit, max(bw, bh), -bh)
                else:
                    sc = (under_ceil, fit, no_dead_w, -(y + bh), bw)

                if not under_ceil:
                    sc = (0, -(y + bh), fit, bw)

                if best_score is None or sc > best_score:
                    best_score = sc
                    best_cand = (i, rot, bw, bh, side)

        if best_cand is None or (best_score[0] == 0 and ny < L_target):
            if ny < INF:
                sky[min_idx][2] = ny
                p = min_idx
                if p + 1 < len(sky) and sky[p + 1][2] == ny:
                    sky[p][1] += sky[p + 1][1]
                    del sky[p + 1]
                if p > 0 and sky[p - 1][2] == ny:
                    sky[p - 1][1] += sky[p][1]
                    del sky[p]
                continue

        b_id, rot, bw, bh, side = best_cand
        if y + bh > ny and ny < INF and best_score[0] == 0:
            sky[min_idx][2] = ny
            p = min_idx
            if p + 1 < len(sky) and sky[p + 1][2] == ny:
                sky[p][1] += sky[p + 1][1]
                del sky[p + 1]
            if p > 0 and sky[p - 1][2] == ny:
                sky[p - 1][1] += sky[p][1]
                del sky[p]
            continue

        placed[b_id] = True
        w0, h0 = boxes[b_id]
        dim_count[w0] -= 1
        dim_count[h0] -= 1
        induced_order.append(b_id)
        if (rot == 0 and w0 >= h0) or (rot == 1 and h0 >= w0):
            induced_rot[b_id] = 0
        else:
            induced_rot[b_id] = 1

        px = x if (side == 0 or bw == w) else (x + w - bw)
        placements.append([b_id, px, y, bw, bh, rot])
        top_y = y + bh
        if bw == w:
            sky[min_idx][2] = top_y
            p = min_idx
        elif side == 0:
            sky[min_idx][0] = x + bw
            sky[min_idx][1] = w - bw
            sky.insert(min_idx, [x, bw, top_y])
            p = min_idx
        else:
            sky[min_idx][1] = w - bw
            sky.insert(min_idx + 1, [x + w - bw, bw, top_y])
            p = min_idx + 1

        if p + 1 < len(sky) and sky[p + 1][2] == top_y:
            sky[p][1] += sky[p + 1][1]
            del sky[p + 1]
        if p > 0 and sky[p - 1][2] == top_y:
            sky[p - 1][1] += sky[p][1]
            del sky[p]

    L, S, _ = compact_down(placements, W)
    return placements, L, S, induced_order, induced_rot


def build_exact_row_genome(W, boxes, prefer_many_boxes=True):
    N = len(boxes)
    used = [False] * N
    rows = []

    height_cands = list(range(1, W + 1))
    if not prefer_many_boxes:
        height_cands.reverse()

    while True:
        best_row = None
        best_ratio = -1.0
        for H in height_cands:
            cands = []
            w_sum = 0
            for i in range(N):
                if used[i]:
                    continue
                w0, h0 = boxes[i]
                if h0 == H:
                    cands.append((i, 0, w0, H))
                    w_sum += w0
                elif w0 == H:
                    cands.append((i, 1, h0, H))
                    w_sum += h0
            if w_sum < W or len(cands) < 2:
                continue

            # Sort cands so subset sum prefers packing more boxes (or larger boxes)
            cands.sort(key=lambda c: c[2], reverse=not prefer_many_boxes)
            dp = 1
            parent = {}
            for idx, (b_id, rot, bw, bh) in enumerate(cands):
                new_dp = dp | (dp << bw)
                diff = new_dp ^ dp
                while diff:
                    lsb = diff & -diff
                    s_val = lsb.bit_length() - 1
                    if s_val <= W:
                        parent[s_val] = (idx, s_val - bw)
                    diff ^= lsb
                dp = new_dp
                if (dp >> W) & 1:
                    break

            if (dp >> W) & 1:
                chosen = []
                cur = W
                while cur > 0:
                    c_idx, prev_s = parent[cur]
                    chosen.append(cands[c_idx])
                    cur = prev_s
                ratio = (len(chosen) / H) if prefer_many_boxes else (H * 100.0 + len(chosen))
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_row = (H, chosen)

        if best_row is None:
            break
        H, chosen = best_row
        for b_id, rot, bw, bh in chosen:
            used[b_id] = True
        rows.append((len(chosen) / H, H, chosen))

    rows.sort(key=lambda r: r[0], reverse=True)
    order = []
    rot_mode = [0] * N
    for _, H, chosen in rows:
        for b_id, rot, bw, bh in chosen:
            order.append(b_id)
            rot_mode[b_id] = 0 if bw >= bh else 1

    rem = [i for i in range(N) if not used[i]]
    rem.sort(key=lambda i: (boxes[i][0] * boxes[i][1], max(boxes[i][0], boxes[i][1])), reverse=True)
    order.extend(rem)
    return order, rot_mode


def solve_round(W, boxes, start_time):
    N = len(boxes)
    rng = random.Random(42 + W * 1009 + N * 37)

    # Compute lower bound on L
    total_area = sum(w * h for w, h in boxes)
    L_area = (total_area + W - 1) // W
    max_min_dim = max(min(w, h) for w, h in boxes)
    wide_stack = sum(min(w, h) for w, h in boxes if min(w, h) > W // 2)
    L_lb = max(L_area, max_min_dim, wide_stack)

    # Guaranteed valid baseline
    best_placements = fallback_shelf_pack(W, boxes)
    best_placements, best_L, best_S = polish_packing(best_placements, W)

    decoder = FastSkylineDecoder(W, boxes)
    elite_pool = []

    def consider_candidate(placements, L, S, order, rot_mode, variant, raise_thresh):
        nonlocal best_placements, best_L, best_S
        if L <= best_L + 2:
            p_copy = [p[:] for p in placements]
            cL, cS, cH = compact_down(p_copy, W)
            cL, cS, cH = level_roof_boxes(p_copy, W, cL, cS, cH)
            if cL <= best_L:
                p_copy, cL, cS, cH = slice_and_flip_optimize(p_copy, W, cL, cS, cH)
            if (cL, cS) < (best_L, best_S):
                p_copy, cL, cS = polish_packing(p_copy, W)
                if (cL, cS) < (best_L, best_S):
                    best_L = cL
                    best_S = cS
                    best_placements = p_copy
            L, S = cL, cS

        # Update elite pool (up to 10 diverse genomes)
        key = (L, S)
        if len(elite_pool) < 10 or key < elite_pool[-1][0]:
            for e_key, _, _, _, _ in elite_pool:
                if e_key == key:
                    return L, S
            elite_pool.append((key, order[:], rot_mode[:], variant, raise_thresh))
            elite_pool.sort(key=lambda x: x[0])
            if len(elite_pool) > 10:
                elite_pool.pop()
        return L, S

    # Stage 1: Constructive Portfolio
    base_orders = [
        sorted(range(N), key=lambda i: (boxes[i][0] * boxes[i][1], max(boxes[i][0], boxes[i][1])), reverse=True),
        sorted(range(N), key=lambda i: (max(boxes[i][0], boxes[i][1]), boxes[i][0] * boxes[i][1]), reverse=True),
        sorted(range(N), key=lambda i: (min(boxes[i][0], boxes[i][1]), boxes[i][0] * boxes[i][1]), reverse=True),
        sorted(range(N), key=lambda i: (boxes[i][0] + boxes[i][1], boxes[i][0] * boxes[i][1]), reverse=True),
        sorted(range(N), key=lambda i: (min(boxes[i][0], boxes[i][1]), -(boxes[i][0] * boxes[i][1]))),
        sorted(range(N), key=lambda i: (boxes[i][0] * boxes[i][1], min(boxes[i][0], boxes[i][1]))),
        sorted(range(N), key=lambda i: (max(boxes[i][0], boxes[i][1]) / min(boxes[i][0], boxes[i][1]), boxes[i][0] * boxes[i][1]), reverse=True),
    ]

    er_order1, er_rot1 = build_exact_row_genome(W, boxes, True)
    er_order2, er_rot2 = build_exact_row_genome(W, boxes, False)
    base_orders.append(er_order1)
    base_orders.append(er_order2)

    rot_templates = [
        [0] * N,
        [1] * N,
        [2] * N,
        [3] * N,
        er_rot1,
        [0 if boxes[i][0] >= boxes[i][1] else 1 for i in range(N)],
    ]

    for ord_idx, order in enumerate(base_orders):
        for r_idx, r_temp in enumerate(rot_templates):
            if ord_idx >= 5 and r_idx >= 3:
                continue
            for tgt in (L_lb, best_L - 1, best_L):
                if tgt < L_lb:
                    continue
                v = (ord_idx + r_idx) & 1
                pls, pL, pS, _ = decoder.decode(order, r_temp, tgt, variant=v, raise_thresh=0)
                consider_candidate(pls, pL, pS, order, r_temp, v, 0)

    # Greedy Best-Fit Skyline Portfolio
    for rule_id in range(8):
        for tgt in (L_lb, best_L - 1, best_L + W):
            if tgt < L_lb:
                continue
            pls, pL, pS, ind_ord, ind_rot = greedy_best_fit_skyline(W, boxes, rule_id, tgt)
            consider_candidate(pls, pL, pS, ind_ord, ind_rot, rule_id & 1, 0)
            pls2, pL2, pS2, _ = decoder.decode(ind_ord, ind_rot, max(L_lb, best_L - 1), variant=1, raise_thresh=0)
            consider_candidate(pls2, pL2, pS2, ind_ord, ind_rot, 1, 0)

    if not elite_pool:
        elite_pool.append(((best_L, best_S), base_orders[0][:], [0] * N, 0, 0))

    # Stage 2: Metaheuristic Search (Guided Bottleneck SA + ILS + Ruin & Recreate)
    hard_limit = 24.2
    last_improve_time = time.monotonic()
    hit_lb_time = last_improve_time if best_L <= L_lb else None

    cur_order = elite_pool[0][1][:]
    cur_rot = elite_pool[0][2][:]
    cur_var = elite_pool[0][3]
    cur_raise = elite_pool[0][4]

    cur_tgt = max(L_lb, best_L - 1)
    cur_pls, cur_L, cur_S, cur_peak = decoder.decode(cur_order, cur_rot, cur_tgt, cur_var, cur_raise)

    temp = max(2.0, W * 0.4)
    iteration = 0
    stagnation = 0

    while True:
        iteration += 1
        if (iteration & 15) == 0:
            now = time.monotonic()
            elapsed = now - start_time
            if elapsed >= hard_limit:
                break
            if best_L <= L_lb:
                if hit_lb_time is None:
                    hit_lb_time = now
                if now - hit_lb_time >= 3.2 and now - last_improve_time >= 1.8:
                    break
                if now - hit_lb_time >= 6.5:
                    break
            else:
                idle = now - last_improve_time
                if N <= 50 and elapsed >= 7.0 and idle >= 5.0:
                    break
                if N <= 110 and elapsed >= 12.0 and idle >= 7.5:
                    break
                if elapsed >= 15.0 and idle >= 9.0:
                    break

        # Periodically restart from elite pool and re-seed temperature
        if stagnation >= 260:
            stagnation = 0
            e_idx = rng.randrange(min(len(elite_pool), 6))
            _, e_ord, e_rot, e_var, e_raise = elite_pool[e_idx]
            cur_order = e_ord[:]
            cur_rot = e_rot[:]
            cur_var = e_var if rng.random() < 0.75 else (1 - e_var)
            cur_raise = e_raise if rng.random() < 0.7 else rng.choice((0, 0, 1, 2))
            temp = max(1.5, W * 0.3)

            # Apply a ruin-and-recreate perturbation on restart
            if rng.random() < 0.55 and N >= 8:
                k = rng.randint(3, min(14, N // 3))
                picked_indices = sorted(rng.sample(range(N), k), reverse=True)
                removed = [cur_order.pop(idx) for idx in picked_indices]
                mode_sort = rng.randrange(4)
                if mode_sort == 0:
                    removed.sort(key=lambda b: boxes[b][0] * boxes[b][1], reverse=True)
                elif mode_sort == 1:
                    removed.sort(key=lambda b: min(boxes[b][0], boxes[b][1]))
                elif mode_sort == 2:
                    removed.sort(key=lambda b: max(boxes[b][0], boxes[b][1]), reverse=True)
                else:
                    rng.shuffle(removed)
                ins_pos = rng.randint(0, len(cur_order))
                cur_order[ins_pos:ins_pos] = removed

            cur_tgt = max(L_lb, best_L - 1) if (best_L > L_lb and rng.random() < 0.7) else best_L
            cur_pls, cur_L, cur_S, cur_peak = decoder.decode(cur_order, cur_rot, cur_tgt, cur_var, cur_raise)

        # Choose target ceiling mode: L-reduction vs S-reduction
        s_mode = (best_L <= L_lb) or ((iteration & 3) == 0)
        L_target = best_L if s_mode else max(L_lb, best_L - 1)

        new_order = cur_order[:]
        new_rot = cur_rot[:]
        new_var = cur_var
        new_raise = cur_raise

        op = rng.random()
        if op < 0.28:
            # Bottleneck box mutation: target boxes at top of packing
            thresh_y = cur_L - 1 if cur_L > L_target else cur_L - max(1, cur_L // 8)
            top_boxes = [p[0] for p in cur_pls if p[2] + p[4] >= thresh_y]
            if top_boxes:
                b_star = top_boxes[rng.randrange(len(top_boxes))]
                idx_star = new_order.index(b_star)
                sub_op = rng.random()
                if sub_op < 0.45 and idx_star > 0:
                    # Promote earlier in order
                    new_pos = rng.randint(0, idx_star - 1)
                    new_order.pop(idx_star)
                    new_order.insert(new_pos, b_star)
                    if rng.random() < 0.4:
                        new_rot[b_star] = (new_rot[b_star] + 1) & 3
                elif sub_op < 0.80:
                    new_rot[b_star] = (new_rot[b_star] + rng.randint(1, 3)) & 3
                else:
                    other_idx = rng.randrange(N)
                    new_order[idx_star], new_order[other_idx] = new_order[other_idx], new_order[idx_star]
            else:
                i = rng.randrange(N)
                j = rng.randrange(N)
                new_order[i], new_order[j] = new_order[j], new_order[i]

        elif op < 0.52:
            # Swap two elements (prefer nearby swaps)
            i = rng.randrange(N)
            if rng.random() < 0.7:
                step = rng.randint(1, min(20, N - 1))
                j = (i + step) % N
            else:
                j = rng.randrange(N)
            new_order[i], new_order[j] = new_order[j], new_order[i]
            if rng.random() < 0.25:
                b = new_order[i]
                new_rot[b] = 1 - (new_rot[b] & 1)

        elif op < 0.74:
            # Single element relocate
            i = rng.randrange(N)
            b = new_order.pop(i)
            j = rng.randrange(N)
            new_order.insert(j, b)
            if rng.random() < 0.3:
                new_rot[b] = (new_rot[b] + 1) & 3

        elif op < 0.90:
            # Flip 1 to 3 box orientation preferences
            cnt = 1 if rng.random() < 0.65 else rng.randint(2, 3)
            for _ in range(cnt):
                b = rng.randrange(N)
                new_rot[b] = (new_rot[b] + rng.randint(1, 3)) & 3

        else:
            # Block shift or reverse or decoder parameter toggle
            sub = rng.random()
            if sub < 0.45 and N >= 6:
                seg_len = rng.randint(2, min(10, N // 2))
                start_i = rng.randint(0, N - seg_len)
                seg = new_order[start_i:start_i + seg_len]
                del new_order[start_i:start_i + seg_len]
                if rng.random() < 0.5:
                    seg.reverse()
                ins_i = rng.randint(0, len(new_order))
                new_order[ins_i:ins_i] = seg
            elif sub < 0.75:
                new_var = 1 - new_var
            else:
                new_raise = rng.choice((0, 0, 1, 2))

        cand_pls, cand_L, cand_S, cand_peak = decoder.decode(new_order, new_rot, L_target, new_var, new_raise)

        prev_best = (best_L, best_S)
        if cand_L <= best_L + 1:
            cand_L, cand_S = consider_candidate(cand_pls, cand_L, cand_S, new_order, new_rot, new_var, new_raise)

        if (best_L, best_S) < prev_best:
            last_improve_time = time.monotonic()
            if best_L <= L_lb and hit_lb_time is None:
                hit_lb_time = last_improve_time
            stagnation = 0
        else:
            stagnation += 1

        # Simulated Annealing acceptance criterion
        if s_mode:
            delta_L = cand_L - cur_L
            delta = delta_L * (W * N) + (cand_S - cur_S)
        else:
            delta_L = cand_L - cur_L
            delta_peak = cand_peak - cur_peak
            delta = delta_L * (W * 4) + delta_peak + (cand_S - cur_S) * 0.02

        if delta <= 0 or (temp > 0.05 and rng.random() < math.exp(-min(50.0, delta / temp))):
            cur_order = new_order
            cur_rot = new_rot
            cur_var = new_var
            cur_raise = new_raise
            cur_pls = cand_pls
            cur_L = cand_L
            cur_S = cand_S
            cur_peak = cand_peak

        temp = max(0.15, temp * 0.996)

    # Final polish & strict self-validation
    best_placements, best_L, best_S = polish_packing(best_placements, W)
    ok, _, _ = validate_solution(W, boxes, best_placements)
    if not ok:
        best_placements = fallback_shelf_pack(W, boxes)
    return best_placements


def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(1)

    sock = socket.create_connection(("localhost", 7474))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.sendall((botname + "\n").encode("ascii"))

    reader = sock.makefile("r", encoding="ascii", newline="\n")

    try:
        while True:
            line = reader.readline()
            if not line:
                break
            line = line.rstrip("\n")
            if not line:
                continue
            if line == "TOURNAMENT_END":
                break
            parts = line.split()
            if parts[0] == "ROUND":
                round_num = int(parts[1])
                W = int(parts[2])
                N = int(parts[3])
                boxes = [None] * N
                for _ in range(N):
                    bline = reader.readline()
                    if not bline:
                        return
                    bparts = bline.rstrip("\n").split()
                    idx = int(bparts[1])
                    bw = int(bparts[2])
                    bh = int(bparts[3])
                    boxes[idx] = (bw, bh)

                start_time = time.monotonic()
                placements = solve_round(W, boxes, start_time)

                out_lines = [f"PLACE {p[0]} {p[1]} {p[2]} {p[5]}\n" for p in placements]
                out_lines.append("END\n")
                sock.sendall("".join(out_lines).encode("ascii"))

                # Read result line (OK / INVALID) and END_ROUND line
                res_line = reader.readline()
                if not res_line:
                    break
                end_round_line = reader.readline()
                if not end_round_line:
                    break
    finally:
        try:
            reader.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
