# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import time
import math


class OutOfTime(Exception):
    pass


def soft(values, temp):
    peak = max(values)
    if peak <= -8:
        return [1.0 / len(values)] * len(values)
    a = [math.exp((x - peak) / temp) if x > -8 else 0.0 for x in values]
    z = sum(a)
    return [x / z for x in a]


class Player:
    def __init__(self, w, h, side, weights):
        self.w, self.h, self.first = w, h, side == b'A'
        self.s = h + 1
        self.bottom = sum(1 << (i * self.s) for i in range(w))
        self.board = self.bottom * ((1 << h) - 1)
        self.cols = [((1 << h) - 1) << (i * self.s) for i in range(w)]
        self.colnum = {1 << (i*self.s+j): i for i in range(w) for j in range(h)}
        self.order = sorted(range(w), key=lambda i: abs(2*i-w+1))
        self.dirs = (self.s, self.s - 1, self.s + 1)
        self.lines = []
        for d in (1,) + self.dirs:
            v = self.board
            self.lines.append((d, v & (v >> d) & (v >> (2*d)) & (v >> (3*d))))
        self.pack = w * self.s
        self.wcache = {}
        self.lcache = {}
        self.tt = {}
        self.nodes = 0
        self.mine = []
        self.theirs = []
        self.banned = set()
        self.oldpred = None
        self.weights = weights
        self.retry = {}

    def landing(self, mask):
        return (mask + self.bottom) & self.board

    def wins(self, x):
        cached = self.wcache.get(x)
        if cached is not None:
            return cached
        a = (x << 1) & (x << 2) & (x << 3)
        for d in self.dirs:
            l = x << d
            r = x >> d
            ll = l & (l << d)
            rr = r & (r >> d)
            a |= (ll & ((x << (3*d)) | r)) | (rr & ((x >> (3*d)) | l))
        self.wcache[x] = a = a & self.board
        return a

    def linescore(self, x):
        val = self.lcache.get(x)
        if val is not None:
            return val
        tw = free = 0
        for d, starts in self.lines:
            y = x >> d
            t = x | y
            pair = x & y
            tw = (tw << self.pack) | (starts & (pair | (pair >> (2*d)) | (t & (t >> (2*d)))))
            free = (free << self.pack) | (starts & ~(t | (t >> (2*d))))
        self.lcache[x] = val = (tw, free, free.bit_count())
        return val

    def static(self, p, q, mask, mov):
        t, f, n = self.linescore(p)
        u, g, m = self.linescore(q)
        a = self.wins(p) & ~mask
        b = self.wins(q) & ~mask
        low = mov | (mov << 1) | (mov << 2)
        return (3 * (m-n) + 9 * ((t & g).bit_count() - (u & f).bit_count())
                + 32 * (a.bit_count() - b.bit_count())
                + 15 * ((a & low).bit_count() - (b & low).bit_count())
                + 30 * ((a & (a >> 1)).bit_count() - (b & (b >> 1)).bit_count()))

    def quick(self, p, q, mask, mov):
        # Tactical one-move values, including forced wins in two drops.
        a = self.wins(p) & mov
        threats = self.wins(q) & ~mask
        need = threats & mov
        res = [-9.] * self.w
        for c, col in enumerate(self.cols):
            b = mov & col
            if not b:
                continue
            if a & b:
                res[c] = 1.
                continue
            if need & ~b or ((b << 1) & threats):
                res[c] = -.987
                continue
            m = mask | b
            v = self.landing(m)
            new = p | b
            f = self.wins(new) & ~m
            force = f & v
            if force and (force & (force-1) or (force << 1) & f):
                res[c] = .952
                continue
            if not v:
                res[c] = 0.
                continue
            sc = self.static(new, q, m, v)
            res[c] = .73 * sc / (67 + abs(sc)) + (.16 if force else 0.)
        return res

    def policies(self, p, q, hidden, repeat):
        # Models of the opponent, all conditioned only on what they can see.
        mask = p | q
        mov = self.landing(mask)
        raw = self.quick(p, q, mask, mov)
        w = self.w
        legal = [c for c in range(w) if raw[c] > -8]
        if not legal:
            return [[1./w]*w for _ in self.weights]
        peak = max(raw)
        decisive = peak >= .94
        bad = peak > -.95
        tactical = [(-9. if v < -8 else
                     -1.3 if ((decisive and v < peak-.02) or (bad and v < -.95)) else 0.)
                    for v in raw]
        u = [1./len(legal) if c in legal else 0. for c in range(w)]
        ctr = [abs(2*c-w+1)*.5 for c in range(w)]
        centr = soft([tactical[c] - .115*ctr[c] for c in range(w)], .095)
        left = soft([tactical[c] - .095*c for c in range(w)], .067)
        stick = soft([tactical[c] - .055*ctr[c] + (.35 if c == repeat else 0)
                      for c in range(w)], .12)
        greedy = soft(raw, .067)
        expv = list(raw)
        if hidden:
            hraw = self.quick(q, p, mask, mov)
            opts = [c for c in legal if hraw[c] < .999]
            if opts:
                hi = max(hraw[c] - .026*ctr[c] for c in opts)
                ps = [math.exp((hraw[c] - .026*ctr[c]-hi)/.12) for c in opts]
                norm = sum(ps)
                expv = [0.]*w
                total = 0.
                for c, pr in zip(opts, ps):
                    bit = mov & self.cols[c]
                    m = mask | bit
                    mv = self.landing(m)
                    if not mv:
                        continue
                    pr = .7*pr/norm + .3/len(opts)
                    total += pr
                    vals = self.quick(p, q | bit, m, mv)
                    best = max(vals)
                    for k in legal:
                        expv[k] += pr*(vals[k] if vals[k] > -8 else best)
                if total:
                    expv = [expv[c]/total if c in legal else -9. for c in range(w)]
                else:
                    expv = raw
        pred = soft(expv, .105)
        sharp = soft([expv[c] - .022*ctr[c] for c in range(w)], .046)
        right = soft([tactical[c] - .095*(w-1-c) for c in range(w)], .067)
        return [u, centr, left, stick, greedy, pred, sharp, right]

    def mixture(self, models):
        return [sum(k*v for k, v in zip(self.weights, vals)) for vals in zip(*models)]

    def learn(self, c):
        if self.oldpred is not None:
            ws = [a**.94 * (.985*m[c] + .015/self.w)
                  for a, m in zip(self.weights, self.oldpred)]
            z = sum(ws)
            self.weights[:] = [.985*a/z + .015/len(ws) for a in ws]

    def position(self):
        ht = [0]*self.w
        p = q = last = 0
        for j in range(len(self.mine)+1):
            if self.first and j < len(self.mine):
                c,r = self.mine[j]
                last = 1 << (c*self.s+r)
                p |= last
                ht[c] += 1
            if j < len(self.theirs):
                c = self.theirs[j]
                q |= 1 << (c*self.s+ht[c])
                ht[c] += 1
            if not self.first and j < len(self.mine):
                c,r = self.mine[j]
                last = 1 << (c*self.s+r)
                p |= last
                ht[c] += 1
        return p, q, last

    def search(self, p, q, mask, depth, alpha, beta):
        self.nodes += 1
        if not self.nodes & 255 and time.monotonic() >= self.deadline:
            raise OutOfTime
        mov = self.landing(mask)
        if not mov:
            return 0
        if self.wins(p) & mov:
            return 10000 - mask.bit_count()
        threats = self.wins(q) & ~mask
        forced = threats & mov
        if forced & (forced-1):
            return mask.bit_count() - 9999
        opts = (forced or mov) & ~(threats >> 1)
        if not opts:
            return mask.bit_count() - 9999
        if depth <= 0 and (not forced or depth < -4):
            return self.static(p, q, mask, mov)

        key = mask + p
        entry = self.tt.get(key)
        pref = 0
        if entry:
            ed, ev, flag, pref = entry
            if ed >= depth:
                if not flag or (flag == 1 and ev >= beta) or (flag == -1 and ev <= alpha):
                    return ev

        start = alpha
        if not opts & (opts-1):
            bestbit = opts
            best = -self.search(q, p|opts, mask|opts, depth-1, -beta, -alpha)
        else:
            best = -11000
            bestbit = 0
            if pref & opts:
                best = -self.search(q, p|pref, mask|pref, depth-1, -beta, -alpha)
                bestbit = pref
                opts ^= pref
                if best > alpha:
                    alpha = best
            if alpha < beta:
                moves = [opts & self.cols[c] for c in self.order if opts & self.cols[c]]
                if depth >= 3:
                    def priority(b):
                        win = self.wins(p|b) & ~(mask|b)
                        return 4*(win & (mov | (b << 1))).bit_count() + win.bit_count()
                    moves.sort(key=priority, reverse=True)
                for b in moves:
                    val = -self.search(q, p|b, mask|b, depth-1, -beta, -alpha)
                    if val > best:
                        best, bestbit = val, b
                        if val > alpha:
                            alpha = val
                            if val >= beta:
                                break
        if depth > 0 and (not entry or entry[0] <= depth):
            self.tt[key] = (depth, best, 1 if best >= beta else -1 if best <= start else 0, bestbit)
        return best

    def reply_eval(self, p, q, a, prob):
        # At our next turn we learn the current world, but not their reply.
        mask = p | q | a
        mov = self.landing(mask)
        if not mov:
            return (0., 0., 0.)
        win = self.wins(q) & mov
        p |= a
        sums = [0.] * self.w
        legal = [i for i in range(self.w) if self.cols[i] & mov]
        mean = z = 0.
        worst = 1.
        common = 0.
        for j in legal:
            b = mov & self.cols[j]
            pr = prob[j] + .000001
            z += pr
            m = mask | b
            mv = self.landing(m)
            if win & b or not mv:
                v = -.99 if win & b else 0.
                common += pr*v
            else:
                vals = self.quick(p, q|b, m, mv)
                v = max(vals)
                for i in legal:
                    sums[i] += pr * (vals[i] if vals[i] > -8 else v)
            worst = min(worst, v)
            mean += pr*v
        mean /= z
        plan = (common + max(sums[i] for i in legal))/z
        return worst, mean, max(0., mean-plan)

    def utility(self, v, count):
        if abs(v) > 9000:
            dist = max(0, 10000-abs(v)-count)
            return math.copysign(max(.76, 1.-.012*dist), v)
        return .82*v/(72.+abs(v))

    def turn(self, reveal, ms, start):
        if reveal != b'-':
            c = int(reveal)
            self.learn(c)
            self.theirs.append(c)
        p, q, last = self.position()
        mask = p | q
        avail = self.landing(mask)
        actions = [c for c in self.order if avail & self.cols[c] and c not in self.banned]
        self.retry = {}
        if not p and self.first:
            self.oldpred = None
            return self.order[0]

        count = mask.bit_count() + 1
        left = self.w*self.h - count
        secs = ms*.001
        budget = min(1.38, max(.008, (secs-.22)/max(3, min(21., left*.36+1.))),
                     max(.001, secs*.39))
        self.deadline = start + budget
        models = self.policies(q, p ^ last, bool(last), self.theirs[-1] if self.theirs else -1)
        self.oldpred = models
        prior = self.mixture(models)
        worlds = []
        for c in actions:
            bit = avail & self.cols[c]
            m = mask | bit
            if bit & self.wins(q) or not self.landing(m):
                continue
            weight = prior[c] + .009/self.w
            worlds.append((weight, c, q|bit, m))
        if not worlds:
            return actions[0]
        total = sum(t[0] for t in worlds)
        worlds = [(wt/total,c,o,m) for wt,c,o,m in sorted(worlds, reverse=True)]
        # Vectors indexed by the possible hidden column and our action.
        values = {}
        corr = {}
        solved = set()
        full = {}
        for wt,c,o,m in worlds:
            mov = self.landing(m)
            v = self.quick(p,o,m,mov)
            for a in actions:
                if v[a] < -8:
                    full[c] = a
                    continue
                k = c,a
                values[k] = v[a]
                corr[k] = (v[a],0.)
                if v[a] >= .999:
                    solved.add(k)
        def stateval(c, a):
            k = c,a
            deep = values[k]
            if deep >= .999:
                return deep
            mean, cost = corr[k]
            return deep + .59*max(0., mean-deep) - .73*cost

        def aggregate():
            scores = dict.fromkeys(actions, 0.)
            for wt,c,o,m in worlds:
                dic = {a:stateval(c,a) for a in actions if (c,a) in values}
                best = max(dic, key=dic.get)
                if c in full:
                    dic[full[c]] = dic[best]
                    self.retry[full[c]] = best
                for a,s in dic.items():
                    scores[a] += wt*s
            return scores

        def rank(scores):
            return sorted(actions, key=lambda a:scores[a], reverse=True)

        scores = aggregate()
        if max(scores.values()) > .99999:
            return rank(scores)[0]
        # Do not let partial calculation of a world bias some actions upwards.
        for wt,c,o,m in worlds:
            if time.monotonic() >= self.deadline:
                return rank(aggregate())[0]
            mov = self.landing(m)
            replyprior = self.mixture(self.policies(o, p, True, c))
            add = []
            for a in actions:
                k = c,a
                if k in solved or k not in values:
                    continue
                if time.monotonic() >= self.deadline:
                    return rank(aggregate())[0]
                worst, mean, cost = self.reply_eval(p,o,mov & self.cols[a],replyprior)
                add.append((k,worst,mean,cost))
            for k,worst,mean,cost in add:
                values[k] = worst
                corr[k] = mean,cost
                if worst <= -.985 or worst >= .94 or left == 1:
                    solved.add(k)
        # Iteratively improve the perfect-play component of each action.
        # Previous searches survive in the transposition table across turns.
        try:
            for depth in range(3, min(19,left+1)):
                scores = aggregate()
                ranked = rank(scores)
                lead = scores[ranked[0]]
                if depth <= 3:
                    active = ranked
                else:
                    active = [a for i,a in enumerate(ranked)
                              if i < 3 or (i < 7 and scores[a] >= lead-.27)]
                jobs = []
                for wt,c,o,m in worlds:
                    for i,a in enumerate(active):
                        k = c,a
                        if k in values and k not in solved:
                            jobs.append((wt/(1.+i*.24),c,a,o,m))
                if not jobs:
                    break
                jobs.sort(reverse=True)
                for _,c,a,o,m in jobs:
                    if time.monotonic() >= self.deadline:
                        raise OutOfTime
                    b = self.landing(m) & self.cols[a]
                    v = -self.search(o,p|b,m|b,depth,-11000,11000)
                    values[c,a] = self.utility(v,count)
                    if abs(v) > 9000 or depth >= left-1:
                        solved.add((c,a))
        except OutOfTime:
            pass
        return rank(aggregate())[0]

    def tidy(self):
        if len(self.wcache) > 155000:
            self.wcache.clear()
        if len(self.lcache) > 95000:
            self.lcache.clear()
        if len(self.tt) > 195000:
            self.tt.clear()


def main():
    name = os.environ.get('BOTNAME')
    if not name:
        raise SystemExit(1)
    limit = time.monotonic()+9.5
    while True:
        try:
            sock = socket.create_connection(('localhost', 7474))
            break
        except ConnectionRefusedError:
            if time.monotonic() >= limit:
                raise
            time.sleep(.035)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.sendall(name.encode('ascii')+b'\n')
    startweights = [.065,.115,.06,.08,.16,.24,.24,.04]
    weights = startweights[:]
    with sock, sock.makefile('rb') as rd:
        for line in rd:
            fields = line.split()
            cmd = fields[0]
            if cmd == b'GAME':
                weights[:] = [.76*x+.24*y for x,y in zip(weights,startweights)]
                game = Player(int(fields[2]),int(fields[3]),fields[4],weights)
            elif cmd == b'TURN':
                c = game.turn(fields[1], int(fields[2]), time.monotonic())
                sock.sendall(b'DROP %d\n'%c)
            elif cmd == b'FULL':
                game.banned.add(c)
                alt = game.retry.get(c)
                if alt is None or alt in game.banned:
                    p,q,_ = game.position()
                    mov = game.landing(p|q)
                    alt = next(i for i in game.order if i not in game.banned and mov & game.cols[i])
                c = alt
                sock.sendall(b'DROP %d\n'%c)
            elif cmd == b'LANDED':
                game.mine.append((c,int(fields[1])))
                game.tidy()
            elif cmd == b'TOURNAMENT_END':
                break


if __name__ == '__main__':
    main()
