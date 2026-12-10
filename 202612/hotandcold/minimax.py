# bot author: MiniMax M4 (minimax/minimax-m4 via OpenRouter)
# bot author: Claude Sonnet 4.5 (Anthropic)
import math
import os
import random
import socket
import sys
import time

HOST = "localhost"
PORT = 7474

NP = 28
HIT_BONUS = 3.0


class Shell:
    __slots__ = ("px", "py", "d", "bit", "cells", "valid", "ver", "nvalid")

    def __init__(self, px, py, d, bit, cells):
        self.px = px
        self.py = py
        self.d = d
        self.bit = bit
        self.cells = cells
        self.valid = []
        self.ver = -1
        self.nvalid = 0


class Field:
    """Constraint store + particle posterior for one field."""

    def __init__(self, W, H, K, seed):
        self.W = W
        self.H = H
        self.N = W * H
        self.k = K
        self.rnd = random.Random(seed)
        self.forb = bytearray(self.N)
        self.sig = [0] * self.N
        self.cand = list(range(self.N))
        self.pos = list(range(self.N))
        self.shells = []
        self.bit_shell = {}
        self.next_bit = 0
        self.full_mask = 0
        self.version = 0
        self.inter_cache = {}
        self.particles = []
        self.pdirty = True
        self.probes = 0

    # ------------------------------------------------------------------
    # constraint bookkeeping
    # ------------------------------------------------------------------
    def _forbid(self, c):
        if self.forb[c]:
            return
        self.forb[c] = 1
        p = self.pos[c]
        last = self.cand.pop()
        if p < len(self.cand):
            self.cand[p] = last
            self.pos[last] = p

    def _forbid_ball(self, px, py, r):
        if r < 0:
            return
        W = self.W
        H = self.H
        forb = self.forb
        cand = self.cand
        pos = self.pos
        for dy in range(-r, r + 1):
            y = py + dy
            if y < 0 or y >= H:
                continue
            rem = r - abs(dy)
            x0 = px - rem
            x1 = px + rem
            if x0 < 0:
                x0 = 0
            if x1 >= W:
                x1 = W - 1
            base = y * W
            for x in range(x0, x1 + 1):
                c = base + x
                if not forb[c]:
                    forb[c] = 1
                    p = pos[c]
                    last = cand.pop()
                    if p < len(cand):
                        cand[p] = last
                        pos[last] = p

    def _add_shell(self, px, py, d):
        W = self.W
        H = self.H
        forb = self.forb
        sig = self.sig
        bit = 1 << self.next_bit
        self.next_bit += 1
        cells = []
        for dy in range(-d, d + 1):
            y = py + dy
            if y < 0 or y >= H:
                continue
            rem = d - abs(dy)
            if rem == 0:
                xs = (px,)
            else:
                xs = []
                if px - rem >= 0:
                    xs.append(px - rem)
                if px + rem < W:
                    xs.append(px + rem)
            base = y * W
            for x in xs:
                c = base + x
                cells.append(c)
                if not forb[c]:
                    sig[c] |= bit
        sh = Shell(px, py, d, bit, cells)
        self.shells.append(sh)
        self.bit_shell[bit] = sh
        self.full_mask |= bit
        return sh

    def _remove_shell(self, sh):
        bit = sh.bit
        nb = ~bit
        sig = self.sig
        for c in sh.cells:
            sig[c] &= nb
        self.shells.remove(sh)
        self.bit_shell.pop(bit, None)
        self.full_mask &= nb

    def observe_dist(self, px, py, d):
        self._forbid_ball(px, py, d - 1)
        self._add_shell(px, py, d)
        self.version += 1
        self.inter_cache.clear()
        self.pdirty = True

    def observe_found(self, cx, cy, left):
        for sh in list(self.shells):
            if abs(sh.px - cx) + abs(sh.py - cy) == sh.d:
                self._remove_shell(sh)
        self._forbid(cy * self.W + cx)
        self.version += 1
        self.inter_cache.clear()
        self.k = left
        self.pdirty = True

    def shell_valid(self, sh):
        if sh.ver != self.version:
            forb = self.forb
            sh.valid = [c for c in sh.cells if not forb[c]]
            sh.nvalid = len(sh.valid)
            sh.ver = self.version
        return sh.valid

    def smallest_shell(self, mask):
        best = None
        bestn = 1 << 30
        m = mask
        bs = self.bit_shell
        while m:
            low = m & -m
            m ^= low
            sh = bs.get(low)
            if sh is None:
                continue
            if sh.ver != self.version:
                self.shell_valid(sh)
            n = sh.nvalid
            if n < bestn:
                bestn = n
                best = sh
                if n <= 1:
                    break
        return best

    def compute_inter(self, need):
        sh = self.smallest_shell(need)
        if sh is None:
            return []
        sig = self.sig
        res = []
        for c in self.shell_valid(sh):
            if (sig[c] & need) == need:
                res.append(c)
        return res

    # ------------------------------------------------------------------
    # particle posterior
    # ------------------------------------------------------------------
    def random_config(self):
        k = self.k
        cand = self.cand
        if len(cand) < k:
            return None
        return self.rnd.sample(cand, k)

    def greedy_init(self):
        k = self.k
        if k <= 0:
            return []
        sig = self.sig
        cand = self.cand
        rnd = self.rnd
        seen = set()
        cfg = []
        missing = self.full_mask
        while missing:
            if len(cfg) >= k:
                return None
            sh = self.smallest_shell(missing)
            if sh is None:
                return None
            best = None
            bestn = -1
            for c in self.shell_valid(sh):
                if c in seen:
                    continue
                n = (sig[c] & missing).bit_count()
                if n > bestn:
                    bestn = n
                    best = [c]
                elif n == bestn:
                    best.append(c)
            if not best:
                return None
            c = best[rnd.randrange(len(best))]
            cfg.append(c)
            seen.add(c)
            missing &= ~sig[c]
        g = 0
        while len(cfg) < k and cand and g < 80:
            g += 1
            c = cand[rnd.randrange(len(cand))]
            if c not in seen:
                seen.add(c)
                cfg.append(c)
        if len(cfg) < k:
            return None
        return cfg

    def repair(self, cfg, tries=10):
        k = self.k
        if k <= 0:
            return []
        sig = self.sig
        forb = self.forb
        cand = self.cand
        rnd = self.rnd
        full = self.full_mask
        for _ in range(tries):
            seen = set()
            new = []
            for c in cfg:
                if c not in seen and not forb[c]:
                    seen.add(c)
                    new.append(c)
                    if len(new) == k:
                        break
            cfg = new
            g = 0
            while len(cfg) < k and cand and g < 40:
                g += 1
                c = cand[rnd.randrange(len(cand))]
                if c not in seen:
                    seen.add(c)
                    cfg.append(c)
            if len(cfg) < k:
                return None
            cov = 0
            for c in cfg:
                cov |= sig[c]
            if cov == full:
                return cfg
            missing = full & ~cov
            sh = self.smallest_shell(missing)
            if sh is None:
                return None
            best = None
            bestn = -1
            for c in self.shell_valid(sh):
                if c in seen:
                    continue
                n = (sig[c] & missing).bit_count()
                if n > bestn:
                    bestn = n
                    best = [c]
                elif n == bestn:
                    best.append(c)
            if not best:
                continue
            target = best[rnd.randrange(len(best))]
            pre = [0] * (k + 1)
            for i in range(k):
                pre[i + 1] = pre[i] | sig[cfg[i]]
            suf = [0] * (k + 1)
            for i in range(k - 1, -1, -1):
                suf[i] = suf[i + 1] | sig[cfg[i]]
            free = [i for i in range(k)
                    if (sig[cfg[i]] & ~(pre[i] | suf[i + 1])) == 0]
            if free:
                i = free[rnd.randrange(len(free))]
            else:
                i = rnd.randrange(k)
            cfg[i] = target
        return None

    def quick_clean(self):
        k = self.k
        forb = self.forb
        cand = self.cand
        rnd = self.rnd
        for idx, cfg in enumerate(self.particles):
            seen = set()
            new = []
            for c in cfg:
                if c not in seen and not forb[c]:
                    seen.add(c)
                    new.append(c)
                    if len(new) == k:
                        break
            g = 0
            while len(new) < k and cand and g < 20:
                g += 1
                c = cand[rnd.randrange(len(cand))]
                if c not in seen:
                    seen.add(c)
                    new.append(c)
            self.particles[idx] = new

    def update_particles(self):
        k = self.k
        if k <= 0:
            self.particles = []
            return
        newp = []
        for cfg in self.particles:
            if len(cfg) > k:
                cfg = cfg[:k]
            r = self.repair(cfg)
            if r is None:
                r = self.greedy_init()
            if r is None:
                r = self.random_config()
            if r is not None:
                newp.append(r)
        guard = 0
        while len(newp) < NP and guard < 80:
            guard += 1
            r = self.greedy_init()
            if r is None:
                r = self.random_config()
            if r is not None:
                newp.append(r)
        self.particles = newp

    def mcmc(self, moves, deadline):
        k = self.k
        if k <= 0:
            return
        P = self.particles
        if not P:
            return
        cand = self.cand
        if not cand:
            return
        rnd = self.rnd
        sig = self.sig
        cache = self.inter_cache
        for m in range(moves):
            if (m & 7) == 0 and time.perf_counter() > deadline:
                break
            for cfg in P:
                if len(cfg) != k:
                    continue
                i = rnd.randrange(k)
                a = cfg[i]
                others = 0
                for j in range(k):
                    if j != i:
                        others |= sig[cfg[j]]
                need = sig[a] & ~others
                if need:
                    lst = cache.get(need)
                    if lst is None:
                        lst = self.compute_inter(need)
                        if len(cache) > 600:
                            cache.clear()
                        cache[need] = lst
                    if not lst:
                        continue
                    b = lst[rnd.randrange(len(lst))]
                else:
                    b = cand[rnd.randrange(len(cand))]
                if b == a or b in cfg:
                    continue
                cfg[i] = b

    # ------------------------------------------------------------------
    # decision
    # ------------------------------------------------------------------
    def gen_candidates(self, nmax):
        W = self.W
        H = self.H
        rnd = self.rnd
        out = []
        seen = set()

        def add(c):
            if c not in seen:
                seen.add(c)
                out.append(c)

        counts = {}
        for cfg in self.particles:
            for c in cfg:
                counts[c] = counts.get(c, 0) + 1
        items = sorted(counts.items(), key=lambda kv: -kv[1])
        for c, _ in items[:12]:
            add(c)
        add(0)
        add(W - 1)
        add((H - 1) * W)
        add(H * W - 1)
        xs = []
        ys = []
        for cfg in self.particles[:8]:
            for c in cfg:
                xs.append(c % W)
                ys.append(c // W)
        if xs:
            cx = (min(xs) + max(xs)) // 2
            cy = (min(ys) + max(ys)) // 2
            add(cy * W + cx)
        cand = self.cand
        if cand:
            for _ in range(6):
                add(cand[rnd.randrange(len(cand))])
        live = [cfg for cfg in self.particles if cfg]
        if live:
            for _ in range(6):
                cfg = live[rnd.randrange(len(live))]
                c = cfg[rnd.randrange(len(cfg))]
                x = c % W
                y = c // W
                dx, dy = ((1, 0), (-1, 0), (0, 1), (0, -1))[rnd.randrange(4)]
                nx =
