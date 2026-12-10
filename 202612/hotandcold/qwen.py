# bot author: Qwen4 Max (qwen/qwen4-max via OpenRouter)
# bot author: Claude (Anthropic) — HotAndCold tournament client
import os
import sys
import socket


def _wt(s):
    # weight ~ 256 / s  (quantised to powers of two so updates stay cheap)
    return 256 >> (s.bit_length() - 1)


class FieldSolver:
    """Constraint propagation over 'nearest hidden gift' Manhattan answers.

    cand[y]  : bitmask of cells that may still hide a gift
    rings    : equality constraints (some hidden gift lies exactly at dist d)
    scores   : sum of 1/|ring| over rings containing a cell  -> gift likelihood
    """

    def __init__(self, W, H, K):
        self.W = W
        self.H = H
        self.left = K
        self.cand = [(1 << W) - 1] * H
        self.ncand = W * H
        self.rings = []            # [px, py, d, cells(set), weight, active]
        self.cell_rings = {}
        self.cell_score = {}
        self.buckets = {}
        self.forced = set()
        self.dirty = set()
        self.found = []
        self.nprobes = 0
        self.since_found = 0
        self.corners = ((0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1))
        self.corner_rid = [-2, -2, -2, -2]
        self.corner_last = [-1, -1, -1, -1]

    # ---------------- bookkeeping ----------------
    def reset(self):
        W, H = self.W, self.H
        self.cand = [(1 << W) - 1] * H
        for (x, y) in self.found:
            self.cand[y] &= ~(1 << x)
        self.ncand = W * H - len(self.found)
        self.rings = []
        self.cell_rings = {}
        self.cell_score = {}
        self.buckets = {}
        self.forced = set()
        self.dirty = set()
        self.corner_rid = [-2, -2, -2, -2]
        self.corner_last = [-1, -1, -1, -1]

    def _score_add(self, idx, delta):
        cs = self.cell_score
        bk = self.buckets
        old = cs.get(idx, 0)
        if old:
            b = bk[old]
            b.discard(idx)
            if not b:
                del bk[old]
        new = old + delta
        if new > 0:
            cs[idx] = new
            b = bk.get(new)
            if b is None:
                bk[new] = {idx}
            else:
                b.add(idx)
        elif old:
            del cs[idx]

    def _drop(self, idx):
        self.ncand -= 1
        rl = self.cell_rings.pop(idx, None)
        if rl:
            rings = self.rings
            dirty = self.dirty
            for rid in rl:
                rings[rid][3].discard(idx)
                dirty.add(rid)
        old = self.cell_score.pop(idx, 0)
        if old:
            b = self.buckets[old]
            b.discard(idx)
            if not b:
                del self.buckets[old]
        self.forced.discard(idx)

    def _flush(self):
        dirty = self.dirty
        if not dirty:
            return
        rings = self.rings
        for rid in dirty:
            r = rings[rid]
            if not r[5]:
                continue
            cells = r[3]
            s = len(cells)
            if s == 0:
                r[5] = False
                continue
            nw = _wt(s)
            if nw != r[4]:
                delta = nw - r[4]
                r[4] = nw
                for c in cells:
                    self._score_add(c, delta)
            if s == 1:
                self.forced.add(next(iter(cells)))
        dirty.clear()

    def _exclude(self, px, py, rad):
        if rad < 0:
            return
        W, H = self.W, self.H
        cand = self.cand
        y0 = py - rad
        if y0 < 0:
            y0 = 0
        y1 = py + rad
        if y1 >= H:
            y1 = H - 1
        for y in range(y0,
