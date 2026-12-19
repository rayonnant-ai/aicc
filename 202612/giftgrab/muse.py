# bot author: Meta Muse Wonder (meta/muse-wonder via OpenRouter)
# bot author: Muse Wonder
import os
import sys
import socket
from collections import deque


def main():
    name = os.environ.get("BOTNAME")
    if not name:
        sys.exit(1)

    sock = socket.create_connection(("localhost", 7474))
    sock.settimeout(None)
    try:
        sock.sendall((name + "\n").encode("ascii"))
        reader = sock.makefile("rb")

        game_no = 0
        W = 0
        H = 0
        N = 0
        walls = []
        neigh = []
        dist_cache = {}
        center_idx = 0

        def get_dist(src):
            cached = dist_cache.get(src)
            if cached is not None:
                return cached
            dist = [-1] * N
            dist[src] = 0
            q = deque()
            q.append(src)
            while q:
                cur = q.popleft()
                nd = dist[cur] + 1
                for nb in neigh[cur]:
                    if dist[nb] == -1:
                        dist[nb] = nd
                        q.append(nb)
            dist_cache[src] = dist
            return dist

        def dir_between(a, b):
            ax, ay = a % W, a // W
            bx, by = b % W, b // W
            if bx == ax and by == ay - 1:
                return "N"
            if bx == ax + 1 and by == ay:
                return "E"
            if bx == ax and by == ay + 1:
                return "S"
            if bx == ax - 1 and by == ay:
                return "W"
            return "STAY"

        def best_step(my_idx, opp_idx, dist_target, gift_at):
            best = None
            best_key = None
            for nb in neigh[my_idx]:
                if nb == opp_idx:
                    continue
                d = dist_target[nb]
                if d < 0:
                    continue
                gv = gift_at.get(nb, 0)
                key = (d, -gv)
                if best_key is None or key < best_key:
                    best_key = key
                    best = nb
            return best

        def choose_move(t, my_idx, opp_idx, gifts):
            remaining = 151 - t
            if remaining <= 0:
                return "STAY"
            gift_at = {}
            for (gx, gy, gv) in gifts:
                gift_at[gy * W + gx] = gv

            if not gifts:
                if my_idx == center_idx:
                    return "STAY"
                dist_c = get_dist(center_idx)
                if dist_c[my_idx] < 0:
                    return "STAY"
                step = best_step(my_idx, opp_idx, dist_c, gift_at)
                if step is None:
                    return "STAY"
                return dir_between(my_idx, step)

            dist_my = get_dist(my_idx)
            dist_opp = get_dist(opp_idx)
            gidx = [gy * W + gx for (gx, gy, gv) in gifts]

            # Opponent's most attractive gift (to judge contested races).
            opp_best_i = -1
            opp_best_u = -1.0
            for i, (gx, gy, gv) in enumerate(gifts):
                do = dist_opp[gidx[i]]
                if do >= 0:
                    u = gv / (do + 1.0)
                    if u > opp_best_u:
                        opp_best_u = u
                        opp_best_i = i

            gamma = 0.94
            best_cand = None
            best_cand_key = None

            for i, (gx, gy, gv) in enumerate(gifts):
                idx = gidx[i]
                d = dist_my[idx]
                if d <= 0 or d > remaining:
                    continue
                do = dist_opp[idx]
                if do >= 0 and do < d:
                    factor = 0.08 if i == opp_best_i else 0.30
                elif do == d:
                    factor = 0.45
                else:
                    factor = 1.0
                eff = gv * factor
                total = eff * (gamma ** d)
                elapsed = d
                cur = idx
                visited = {i}
                # Greedy rollout: chain further gifts we can beat opponent to.
                while True:
                    dist_cur = get_dist(cur)
                    nxt = None
                    nxt_key = None
                    nxt_d = 0
                    nxt_eff = 0.0
                    for j, (hx, hy, hv) in enumerate(gifts):
                        if j in visited:
                            continue
                        d2 = dist_cur[gidx[j]]
                        if d2 <= 0 or elapsed + d2 > remaining:
                            continue
                        do2 = dist_opp[gidx[j]]
                        arr = elapsed + d2
                        if do2 >= 0 and do2 < arr:
                            continue
                        f2 = 0.5 if do2 == arr else 1.0
                        eff2 = hv * f2
                        key = eff2 / (d2 + 1.0)
                        if nxt_key is None or key > nxt_key:
                            nxt_key = key
                            nxt = j
                            nxt_d = d2
                            nxt_eff = eff2
                    if nxt is None:
                        break
                    elapsed += nxt_d
                    total += nxt_eff * (gamma ** elapsed)
                    cur = gidx[nxt]
                    visited.add(nxt)
                cand_key = (total, eff, -d)
                if best_cand_key is None or cand_key > best_cand_key:
                    best_cand_key = cand_key
                    best_cand = i

            if best_cand is None:
                return "STAY"

            target = gidx[best_cand]
            if target == my_idx:
                return "STAY"
            dist_tgt = get_dist(target)
            step = best_step(my_idx, opp_idx, dist_tgt, gift_at)
            if step is None:
                return "STAY"

            # Predict opponent's first step toward its favourite gift and
            # avoid a head-on collision on a non-gift cell (rule 3).
            try:
                if opp_best_i >= 0:
                    otarget = gidx[opp_best_i]
                    if otarget != opp_idx:
                        dist_ot = get_dist(otarget)
                        opp_step = best_step(opp_idx, my_idx, dist_ot, gift_at)
                        if opp_step is not None and opp_step == step:
                            contested_gift = (
                                step in gift_at
                                and dist_my[step] == 1
                                and dist_opp[step] == 1
                            )
                            if not contested_gift:
                                alt = None
                                alt_key = None
                                for nb in neigh[my_idx]:
                                    if nb == opp_idx or nb == opp_step:
                                        continue
                                    dd = dist_tgt[nb]
                                    if dd < 0:
                                        continue
                                    key = (dd, -gift_at.get(nb, 0))
                                    if alt_key is None or key < alt_key:
                                        alt_key = key
                                        alt = nb
                                if alt is not None and dist_tgt[alt] <= dist_tgt[step] + 1:
                                    step = alt
                                else:
                                    return "STAY"
            except Exception:
                pass

            return dir_between(my_idx, step)

        while True:
            raw = reader.readline()
            if not raw:
                break
            try:
                line = raw.decode("ascii", "ignore").strip()
            except Exception:
                continue
            if not line:
                continue
            parts = line.split()
            cmd = parts[0]

            if cmd == "TOURNAMENT_END":
                break
            elif cmd == "GAME":
                try:
                    game_no = int(parts[1])
                    W = int(parts[2])
                    H = int(parts[3])
                except Exception:
                    continue
                N = W * H
                walls = [False] * N
                for y in range(H):
                    rraw = reader.readline()
                    if not rraw:
                        break
                    rparts = rraw.decode("ascii", "ignore").strip().split()
                    cells = ""
                    if len(rparts) >= 3:
                        cells = rparts[2]
                    elif len(rparts) == 2:
                        cells = rparts[1]
                    for x, ch in enumerate(cells[:W]):
                        if ch == "#":
                            walls[y * W + x] = True
                neigh = []
                for y in range(H):
                    for x in range(W):
                        idx = y * W + x
                        lst = []
                        if not walls[idx]:
                            if y > 0 and not walls[idx - W]:
                                lst.append(idx - W)
                            if x + 1 < W and not walls[idx + 1]:
                                lst.append(idx + 1)
                            if y + 1 < H and not walls[idx + W]:
                                lst.append(idx + W)
                            if x > 0 and not walls[idx - 1]:
                                lst.append(idx - 1)
                        neigh.append(lst)
                dist_cache = {}
                # Central floor cell: good waiting spot for future gifts.
                cx, cy = W / 2.0, H / 2.0
                best_c = None
                best_cd = None
                for y in range(H):
                    for x in range(W):
                        idx = y * W + x
                        if walls[idx]:
                            continue
                        dd = (x - cx) * (x - cx) + (y - cy) * (y - cy)
                        if best_cd is None or dd < best_cd:
                            best_cd = dd
                            best_c = idx
                center_idx = best_c if best_c is not None else 0
            elif cmd == "TURN":
                try:
                    t = int(parts[1])
                    x = int(parts[2]); y = int(parts[3])
                    ox = int(parts[4]); oy = int(parts[5])
                    n = int(parts[8])
                    gifts = []
                    p = 9
                    for _ in range(n):
                        gx = int(parts[p]); gy = int(parts[p + 1]); gv = int(parts[p + 2])
                        p += 3
                        gifts.append((gx, gy, gv))
                except Exception:
                    continue
                try:
                    move = choose_move(t, y * W + x, oy * W + ox, gifts)
                except Exception:
                    move = "STAY"
                if move not in ("N", "E", "S", "W", "STAY"):
                    move = "STAY"
                try:
                    sock.sendall(("MOVE %d %d %s\n" % (game_no, t, move)).encode("ascii"))
                except Exception:
                    break
            elif cmd == "RESULT":
                continue
            else:
                continue
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
