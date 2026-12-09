# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import sys
import time
import random
import math
from itertools import groupby

clock = time.monotonic


def down(p, W):
    row = [0] * W
    out = []
    for i, x, y, w, h in sorted(p, key=lambda b: b[2]):
        z = max(row[x:x+w])
        row[x:x+w] = [z+h] * w
        out.append((i, x, z, w, h))
    return out


def left(p):
    row = [0] * max(y+h for _, x, y, w, h in p)
    out = []
    for i, x, y, w, h in sorted(p, key=lambda b: b[1]):
        z = max(row[y:y+h])
        row[y:y+h] = [z+w] * h
        out.append((i, z, y, w, h))
    return out


def height(p):
    return max(b[2]+b[4] for b in p)


def turn(p, H):
    return [(i, x, H-y-h, w, h) for i, x, y, w, h in p]


def mirror(p, W):
    return [(i, W-x-w, y, w, h) for i, x, y, w, h in p]


def layers(p):
    groups = []
    edge = -1
    for b in sorted(p, key=lambda b: b[2]):
        if b[2] >= edge:
            groups.append([])
        groups[-1].append(b)
        edge = max(edge, b[2]+b[4])
    return groups


def layer_order(p, rng=None, W=0):
    chunks = []
    for g in layers(p):
        base = g[0][2]
        H = height(g)-base
        g = [(i, x, y-base, w, h) for i, x, y, w, h in g]
        if rng is None:
            if sum(2*y+h-H for i, x, y, w, h in g) > 0:
                g = turn(g, H)
        else:
            if rng.random() < .5:
                g = turn(g, H)
            if rng.random() < .5:
                g = mirror(g, W)
        chunks.append((H / len(g), H, g))
    if rng is None:
        chunks.sort(key=lambda a: a[0])
    else:
        rng.shuffle(chunks)
    out = []
    z = 0
    for _, H, g in chunks:
        out.extend((i, x, y+z, w, h) for i, x, y, w, h in g)
        z += H
    return out


def free_rects(f, c):
    # Inclusion-maximal rectangles between two column profiles.
    W = len(f)
    e = [0] + [x for x in range(1, W) if f[x] != f[x-1] or c[x] != c[x-1]] + [W]
    spaces = []
    for j, a in enumerate(e[:-1]):
        lo, hi = f[a], c[a]
        for k in range(j+1, len(e)):
            b = e[k]
            if lo >= hi:
                break
            if (not a or f[a-1] > lo or c[a-1] < hi) and (b == W or f[b] > lo or c[b] < hi):
                spaces.append((a, lo, b, hi))
            if b < W:
                lo = max(lo, f[b])
                hi = min(hi, c[b])
    return spaces


def subtract(spaces, x, y, r, t):
    old, new = [], []
    for a, b, c, d in spaces:
        if r <= a or x >= c or t <= b or y >= d:
            old.append((a, b, c, d))
        else:
            if a < x:
                new.append((a, b, x, d))
            if r < c:
                new.append((r, b, c, d))
            if b < y:
                new.append((a, b, c, y))
            if t < d:
                new.append((a, t, c, d))
    if len(new) > 1:
        new = sorted(set(new), key=lambda v: (v[0]-v[2])*(v[3]-v[1]))
    for a, b, c, d in new:
        for l, s, r, t in old:
            if l <= a and s <= b and r >= c and t >= d:
                break
        else:
            old.append((a, b, c, d))
    return old


class Solver:
    def __init__(self, W, boxes, stop, seed):
        self.W = W
        self.boxes = boxes
        self.n = len(boxes)
        self.ids = list(range(self.n))
        self.area = [w*h for w, h in boxes]
        self.longs = [max(b) for b in boxes]
        self.shorts = [min(b) for b in boxes]
        self.orients = [(b, (b[1], b[0])) for b in boxes]
        self.stop = stop
        self.R = random.Random(seed)
        self.best = []
        self.score = (10**9, 10**12)
        self.lb = (sum(self.area)+W-1)//W
        # Dual-feasible width bounds. Each unit of strip height can supply
        # at most k tracks for boxes wider than W/(k+1).
        for k in range(1, 9):
            d = sum(min(h if w*(k+1) > W else 0 for w, h in o)
                    for o in self.orients)
            self.lb = max(self.lb, (d+k-1)//k)
        self.lb = max(self.lb, max(self.shorts))

    def record(self, p):
        L = height(p)
        if L <= self.score[0]:
            q = layer_order(p)
            s = (height(q), sum(y+h for i, x, y, w, h in q))
            if s < self.score:
                self.score, self.best = s, q
        return L

    def order(self, ids):
        R = self.R
        typ = R.randrange(8)
        amp = R.choice((0, .05, .18, .4, .8, 1.5))
        vals = self.area if typ < 3 else self.longs if typ < 5 else self.shorts
        if typ == 7:
            a = R.random()
            return sorted(ids, key=lambda i: -(a*self.longs[i]+(1-a)*self.shorts[i])*(1+R.random()*amp))
        return sorted(ids, key=lambda i: -vals[i]*(1+R.random()*amp))

    def maxpack(self, ids, f, c, mode=None):
        R = self.R
        if mode is None:
            mode = R.randrange(6)
        spaces = free_rects(f, c)
        out = []
        A = R.choice((0, .17, .5, 1, 1.5))
        B = R.choice((.015, .12, .35, .7))
        bonus = R.choice((0, .08, .25, .55))*self.W
        for i in ids:
            w0, h0 = self.boxes[i]
            best = 1e90
            pos = None
            for a, b, e, t in spaces:
                rw, rh = e-a, t-b
                for w, h in ((w0, h0), (h0, w0)):
                    dw, dh = rw-w, rh-h
                    if dw < 0 or dh < 0:
                        continue
                    if mode < 2:
                        v = b + A*h + B*dw
                    elif mode == 2:
                        v = min(dw, dh)+B*max(dw, dh)+.003*b
                    elif mode == 3:
                        v = (rw*rh-w*h)/self.W + B*(b+h)
                    elif mode == 4:
                        v = dw + B*(b+A*h)
                    else:
                        v = b + B*(h+min(dw, dh))
                    if not dw:
                        v -= bonus
                    if not dh:
                        v -= bonus
                    v += .0001*a
                    if v < best:
                        best, pos = v, (i, a, b, w, h)
            if pos is None:
                return None
            out.append(pos)
            _, x, y, w, h = pos
            spaces = subtract(spaces, x, y, x+w, y+h)
        return out

    def valley(self, ids, f, c, limit, deadline):
        # Place into a lowest notch. With a tight ceiling we search several
        # choices and budget all wasted cells against the available slack.
        W, R = self.W, self.R
        INF = 1000000
        waste = sum(c)-sum(f)-sum(self.area[i] for i in ids)
        if waste < 0:
            return None
        coeff = R.choice((.15, .5, 1, 2.5))
        pref = R.choice((-.65, -.25, 0, .2, .55))
        exact = W * R.choice((.15, .4, .85, 1.8))
        contact = R.choice((.08, .3, .7, 1.3))
        balance = R.choice((0, .12, .4))
        noise = W*R.choice((0, .025, .09, .22))
        size = R.choice((self.longs, self.shorts, None))
        weights = {i: coeff*(self.area[i]/W if size is None else size[i])+R.random()*noise for i in ids}
        # Compress identical unordered shapes.
        copies = {}
        for i in ids:
            copies.setdefault((self.shorts[i], self.longs[i]), []).append(i)
        keys = list(copies)
        keys.sort(key=lambda k: -weights[copies[k][-1]])
        roof_flat = max(c) == min(c)
        out = []
        nodes = [0]
        def visit(row, space, remaining):
            if remaining == 0:
                return True
            nodes[0] += 1
            if nodes[0] > limit or ((nodes[0] & 31) == 0 and clock() > deadline):
                return False
            z = min(row)
            if z >= INF:
                return False
            a = row.index(z)
            b = a+1
            while b < W and row[b] == z:
                b += 1
            gap = b-a
            dl = row[a-1]-z if a else INF
            dr = row[b]-z if b<W else INF
            cand = []
            for key in keys:
                inds = copies[key]
                if not inds or key[0] > gap:
                    continue
                i = inds[-1]
                for w, h in self.orients[i]:
                    if w > gap:
                        continue
                    t = z+h
                    if roof_flat and t > c[0]:
                        continue
                    base = weights[i]+pref*h+balance*w
                    if w == gap:
                        base += exact
                        dl1 = min(dl, h) + min(dr, h)
                        if dl == h or dr == h:
                            base += exact*.43
                        opts = ((a, dl1),)
                    elif dl >= dr:
                        opts = ((a, min(dl, h)+(exact*.45 if dl==h else 0)),
                                (b-w, min(dr, h)+(exact*.45 if dr==h else 0)))
                    else:
                        opts = ((b-w, min(dr, h)+(exact*.45 if dr==h else 0)),
                                (a, min(dl, h)+(exact*.45 if dl==h else 0)))
                    for x, touch in opts:
                        if not roof_flat and t > min(c[x:x+w]):
                            continue
                        cand.append((base+contact*touch, i, x, w, h, key))
                        if limit <= len(ids)*3+4:
                            break
            if len(cand)>1:
                cand.sort(reverse=True)
            for _, i, x, w, h, key in cand:
                q = row[:]
                t = z+h
                if roof_flat:
                    q[x:x+w] = [t if t < c[0] else INF]*w
                else:
                    q[x:x+w] = [t if t < v else INF for v in c[x:x+w]]
                copies[key].pop()
                out.append((i, x, z, w, h))
                if visit(q, space, remaining-1):
                    return True
                out.pop()
                copies[key].append(i)
                if nodes[0] > limit:
                    return False
            # Bridge the notch at its lower neighbouring lip.
            nz = min(z+dl, z+dr)
            fill = [min(nz, v) for v in c[a:b]]
            loss = sum(fill)-gap*z
            if space >= loss and loss > 0:
                q = row[:]
                q[a:b] = [v if v < c[a+j] else INF for j, v in enumerate(fill)]
                return visit(q, space-loss, remaining)
            return False
        q = [v if v < c[x] else INF for x, v in enumerate(f)]
        return out if visit(q, waste, len(ids)) else None

    def settle(self, p):
        R, W = self.R, self.W
        p = down(p, W)
        self.record(p)
        if R.random() < .65:
            p = turn(p, height(p))
            p = down(p, W)
            self.record(p)
        if R.random() < .57:
            if R.random() < .5:
                p = mirror(p, W)
            p = down(left(p), W)
            self.record(p)
        return p

    def construct(self, k, until):
        W, R, n = self.W, self.R, self.n
        f = [0]*W
        big = 1+sum(self.longs)
        if k % 4 == 0:
            return self.valley(self.ids, f, [big]*W, 3*n+4, until)
        target = big if k%4 == 1 else int(self.score[0]*R.uniform(.96, 1.06))
        order = self.order(self.ids)
        return self.maxpack(order, f, [target]*W, 0 if k%8==1 else None)

    def insert_many(self, p, num):
        # Drop the remaining packing. For reinsertion at a cut in its
        # precedence order, prefix and suffix longest paths give the exact
        # resulting height without having to simulate the whole packing.
        R, W = self.R, self.W
        rem = R.sample(p, num)
        omit = {v[0] for v in rem}
        p = [v for v in p if v[0] not in omit]
        R.shuffle(rem)
        for idx, ox, oy, ow, oh in rem:
            if clock() >= self.stop:
                return None
            p = down(p, W)
            tops = [y+h for i, x, y, w, h in p]
            sky = [0]*W
            depths = [0]*len(p)
            for j in range(len(p)-1, -1, -1):
                i, x, y, w, h = p[j]
                d = max(sky[x:x+w])+h
                depths[j] = d
                sky[x:x+w] = [d]*w
            best = (10**9, 10**9)
            edges = {0, W}
            for _, x, y, w, h in p:
                edges.add(x)
                edges.add(x+w)
            for w, h in self.orients[idx]:
                points = list({a for e in edges for a in (e, e-w) if 0<=a<=W-w})
                if len(points) > 18:
                    points = R.sample(points, 16)+[0, W-w]
                if w == ow and ox not in points:
                    points.append(ox)
                R.shuffle(points)
                for x in points:
                    events = [j for j, v in enumerate(p) if v[1]<x+w and v[1]+v[3]>x]
                    after = [0]*(len(events)+1)
                    d = 0
                    for k in range(len(events)-1, -1, -1):
                        d = max(d, depths[events[k]])
                        after[k] = d
                    floor = 0
                    for k in range(len(events)+1):
                        v = floor+h+after[k]
                        if v <= best[0]:
                            tie = R.random()
                            if (v, tie) < best:
                                best = (v, tie)
                                pos = (events[k] if k<len(events) else len(p), x, w, h)
                        if k<len(events):
                            floor = max(floor, tops[events[k]])
            j, x, w, h = pos
            p.insert(j, (idx, x, 0, w, h))
            # Compact in this order (the inserted entry does not yet have
            # a meaningful y-coordinate).
            row = [0]*W
            q = []
            for i, x, y, w, h in p:
                y = max(row[x:x+w])
                row[x:x+w] = [y+h]*w
                q.append((i, x, y, w, h))
            p = q
        return p

    def band(self, p):
        R, W, n = self.R, self.W, self.n
        r = R.random()
        if r < .27:
            m = R.randint(2, min(n, 9))
        elif r < .62:
            m = R.randint(7, min(n, 23))
        elif r < .9:
            m = R.randint(min(16,n), min(n, 53))
        else:
            m = R.randint(max(2, n//4), n)
        start = R.randrange(n-m+1)
        if R.random() < .19:
            start = R.choice((0, n-m))
        t = R.choice((0, .5, 1))
        p = sorted(p, key=lambda b: b[2]+t*b[4])
        bot, mid, top = p[:start], p[start:start+m], p[start+m:]
        H = height(p)
        if R.random() < .19:
            top = mirror(top, W)
        f = [0]*W
        c = [H]*W
        for _, x, y, w, h in bot:
            f[x:x+w] = [y+h]*w
        for _, x, y, w, h in reversed(top):
            c[x:x+w] = [y]*w
        ids = [v[0] for v in mid]
        space = sum(c)-sum(f)-sum(self.area[i] for i in ids)
        gain = min(space//W, min(b-a for a, b in zip(f, c)), H-self.lb)
        if gain < -W//2:
            return None
        q = R.random()
        if gain > 0 and q < .69:
            reduction = R.choice((1, max(1, int(gain*R.random())), gain))
        elif q < .86:
            reduction = min(0, gain)
        else:
            reduction = min(gain, 0)-R.randint(1, max(1, W//7))
        c = [z-reduction for z in c]
        HH = H-reduction
        flip = R.random()<.5
        if flip:
            f, c = [HH-z for z in c], [HH-z for z in f]
        refl = R.random()<.5
        if refl:
            f.reverse()
            c.reverse()
        new = None
        attempts = 1 if m>65 else R.randint(1, 4)
        for j in range(attempts):
            if clock() >= self.stop:
                return None
            if R.random() < (.49 if m <= 28 else .29):
                budget = R.choice((55, 130, 450, 950)) if m <= 28 else 2*m+70
                new = self.valley(ids, f, c, budget, min(self.stop, clock()+.075))
            else:
                order = self.order(ids)
                if R.random()<.2:
                    order = ids if not flip else ids[::-1]
                new = self.maxpack(order, f, c)
            if new is not None:
                if refl:
                    new = mirror(new, W)
                if flip:
                    new = turn(new, HH)
                return bot + new + [(i,x,y-reduction,w,h) for i,x,y,w,h in top]
        return None

    def ruin(self, p):
        R, W, n = self.R, self.W, self.n
        omit = set(R.sample(self.ids, R.randint(max(2,n//12), max(4,n//2))))
        keep = down([v for v in p if v[0] not in omit], W)
        if R.random() < .5:
            keep = down(left(keep), W)
        H = height(keep)+sum(self.longs[i] for i in omit)
        spaces = [(0, 0, W, H)]
        for _,x,y,w,h in keep:
            spaces = subtract(spaces, x,y,x+w,y+h)
        out = keep[:]
        alpha = R.uniform(.3, 1.2)
        beta = R.uniform(.03,.42)
        for i in self.order(list(omit)):
            val = 1e30
            for l,b,r,t in spaces:
                for w,h in self.orients[i]:
                    if r-l>=w and t-b>=h:
                        s = b + alpha*h + beta*(r-l-w)
                        if s < val:
                            val = s
                            pos = (i,l,b,w,h)
            if val == 1e30:
                return None
            out.append(pos)
            _,x,y,w,h = pos
            spaces = subtract(spaces, x,y,x+w,y+h)
        return out

    def solve(self):
        W, n, R = self.W, self.n, self.R
        p = []
        y = 0
        for i in sorted(self.ids, key=self.shorts.__getitem__):
            w, h = self.longs[i], self.shorts[i]
            p.append((i, 0, y, w, h))
            y += h
        self.record(p)
        shorts = sorted(self.shorts)
        if sum(shorts[:2]) > W:
            return self.best
        start = clock()
        stage = start + min(3.4, .14*(self.stop-start))
        k = 0
        while clock() < stage:
            q = self.construct(k, stage)
            k += 1
            if q:
                self.settle(q)
        cur, ch = self.best, self.score[0]
        stale = 0
        it = 0
        basin = ch
        while clock() < self.stop:
            it += 1
            if stale > 110 or R.random() < .008:
                cur = self.best
                if R.random()<.8:
                    cur = down(layer_order(cur, R, W), W)
                if R.random()<.5:
                    cur = turn(cur, height(cur))
                ch = self.record(cur)
                stale = 0
                basin = ch
            mode = R.random()
            if mode < .135:
                q = self.insert_many(cur, R.choice((1,1,2,2,3,4,6)))
            elif mode < .154:
                q = self.ruin(cur)
            elif mode < .165:
                q = self.construct(it, self.stop)
            elif mode < .19:
                q = layer_order(cur, R, W)
            else:
                q = self.band(cur)
            stale += 1
            if q:
                q = self.settle(q)
                v = height(q)
                if v < basin:
                    stale = 0
                    basin = v
                if v <= ch or (v <= self.score[0]+max(W*.45, .01*ch)
                               and R.random() < .36*math.exp(-(v-ch)/max(1, W*.09))):
                    cur, ch = q, v
                elif v > self.score[0] and self.score[0] < ch and R.random()<.06:
                    cur, ch = self.best, self.score[0]
        return self.best


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        return 1
    with socket.create_connection(('localhost', 7474)) as s:
        s.sendall(name.encode('ascii')+b'\n')
        sys.setrecursionlimit(5000)
        with s.makefile('rb') as f:
            while True:
                line = f.readline()
                if not line or line == b'TOURNAMENT_END\n':
                    return 0
                fields = line.split()
                if not fields or fields[0] != b'ROUND':
                    continue
                number, W, n = map(int, fields[1:])
                start = clock()
                boxes = []
                for _ in range(n):
                    line = f.readline()
                    if not line:
                        return 0
                    _, _, w, h = line.split()
                    boxes.append((int(w), int(h)))
                solver = Solver(W, boxes, start+28.4, number*52903+n*37+W)
                try:
                    pack = solver.solve()
                except Exception:
                    pack = solver.best
                if not pack:
                    pack = []
                    y = 0
                    for i,(w,h) in enumerate(boxes):
                        pack.append((i,0,y,w,h))
                        y += h
                msg = ''.join('PLACE %d %d %d %d\n' % (i,x,y,int(w!=boxes[i][0]))
                              for i,x,y,w,h in pack)+'END\n'
                s.sendall(msg.encode('ascii'))
                if not f.readline() or not f.readline():
                    return 0


if __name__ == '__main__':
    sys.exit(main())
