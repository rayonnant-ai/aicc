# bot author: Gemini 4 Argon (google/gemini-4-argon via OpenRouter)
# bot author: Gemini 3.1 Pro
from heapq import heappop, heappush
import os
import random
import socket
import sys
import time


def jps_lb(ops, r, P, q):
  order = sorted(ops, key=r.__getitem__)
  heap = []
  t = 0
  lb = 0
  idx = 0
  L = len(order)
  while idx < L or heap:
    if not heap:
      t = r[order[idx]]
    while idx < L and r[order[idx]] <= t:
      u = order[idx]
      heappush(heap, (-q[u], P[u]))
      idx += 1
    next_r = r[order[idx]] if idx < L else 1000000000
    neg_qu, rem_p = heappop(heap)
    if t + rem_p <= next_r:
      t += rem_p
      val = t - neg_qu
      if val > lb:
        lb = val
    else:
      used = next_r - t
      t = next_r
      heappush(heap, (neg_qu, rem_p - used))
  return lb


def is_infeasible(UB, M, N, P, JP, JS, mach_ops, r_base, q_base):
  r = r_base[:]
  q = q_base[:]
  for u in range(1, N + 1):
    if r[u] + P[u] + q[u] > UB:
      return True
  changed = True
  passes = 0
  while changed and passes < 8:
    changed = False
    passes += 1
    for m in range(M):
      ops = mach_ops[m]
      if jps_lb(ops, r, P, q) > UB:
        return True
      L = len(ops)
      for idx1 in range(L):
        u = ops[idx1]
        ru = r[u]
        pu = P[u]
        qu = q[u]
        for idx2 in range(idx1 + 1, L):
          v = ops[idx2]
          rv = r[v]
          pv = P[v]
          qv = q[v]
          if ru + pu + pv + qv > UB:
            if rv + pv > ru:
              ru = r[u] = rv + pv
              changed = True
            if qu + pu > qv:
              qv = q[v] = qu + pu
              changed = True
            if ru + pu + qu > UB or rv + pv + qv > UB:
              return True
          elif rv + pv + pu + qu > UB:
            if ru + pu > rv:
              rv = r[v] = ru + pu
              changed = True
            if qv + pv > qu:
              qu = q[u] = qv + pv
              changed = True
            if ru + pu + qu > UB or rv + pv + qv > UB:
              return True
    if changed:
      for u in range(1, N + 1):
        jp = JP[u]
        if jp and r[jp] + P[jp] > r[u]:
          r[u] = r[jp] + P[jp]
          if r[u] + P[u] + q[u] > UB:
            return True
      for u in range(N, 0, -1):
        js = JS[u]
        if js and q[js] + P[js] > q[u]:
          q[u] = q[js] + P[js]
          if r[u] + P[u] + q[u] > UB:
            return True
  return False


def compute_full_eq(N, P, JP, JS, MP, MS):
  indeg = [0] * (N + 1)
  for u in range(1, N + 1):
    indeg[u] = (1 if JP[u] else 0) + (1 if MP[u] else 0)
  topo = [u for u in range(1, N + 1) if indeg[u] == 0]
  head = 0
  while head < len(topo):
    u = topo[head]
    head += 1
    js = JS[u]
    if js:
      indeg[js] -= 1
      if indeg[js] == 0:
        topo.append(js)
    ms = MS[u]
    if ms:
      indeg[ms] -= 1
      if indeg[ms] == 0:
        topo.append(ms)
  if len(topo) != N:
    return None, None, None, -1
  E = [0] * (N + 1)
  for x in topo:
    e1 = E[MP[x]]
    e2 = E[JP[x]]
    E[x] = (e1 if e1 > e2 else e2) + P[x]
  topo.sort(key=E.__getitem__)
  cmax = E[topo[-1]]
  Q = [0] * (N + 1)
  for x in topo[::-1]:
    q1 = Q[MS[x]]
    q2 = Q[JS[x]]
    Q[x] = (q1 if q1 > q2 else q2) + P[x]
  return topo, E, Q, cmax


def compute_hash(N, MS, H1, H2):
  h = 0
  for u in range(1, N + 1):
    h ^= H1[u] * H2[MS[u]]
  return h & 0xFFFFFFFFFFFFFFFF


def generate_gt_schedule(
    J,
    M,
    N,
    P,
    JP,
    JS,
    mach,
    r_base,
    q_base,
    bn_weight,
    alpha,
    rule,
    rng,
    H1,
    H2,
):
  next_op = [j * M + 1 for j in range(J)]
  job_ready = [0] * J
  mach_ready = [0] * M
  last_on_mach = [0] * M
  MP = [0] * (N + 1)
  MS = [0] * (N + 1)
  E = [0] * (N + 1)
  topo = []

  avail = list(range(J))
  while avail:
    min_c = 1000000000
    min_s = 1000000000
    best_j = -1
    for j in avail:
      u = next_op[j]
      m = mach[u]
      rj = job_ready[j]
      rm = mach_ready[m]
      s = rj if rj > rm else rm
      c = s + P[u]
      if s < min_s:
        min_s = s
      if c < min_c:
        min_c = c
        best_j = j

    m_star = mach[next_op[best_j]]
    thresh = min_s + alpha * (min_c - min_s)

    chosen_j = best_j
    best_score = -1e18
    for j in avail:
      u = next_op[j]
      if mach[u] != m_star:
        continue
      rj = job_ready[j]
      rm = mach_ready[m_star]
      s = rj if rj > rm else rm
      if s <= thresh:
        pu = P[u]
        rem_w = q_base[u] + pu
        if rule == 0:
          sc = rem_w * 1000 - s
        elif rule == 1:
          sc = (rem_w * 1000) // pu
        elif rule == 2:
          sc = rem_w * 2 - pu
        elif rule == 3:
          sc = -pu * 1000 + rem_w
        elif rule == 4:
          sc = pu * 1000 + rem_w
        elif rule == 5:
          sc = bn_weight[u] * 100 - s
        elif rule == 6:
          sc = q_base[u] - s * 2
        else:
          noise = 85 + (rng.randrange(31))
          sc = rem_w * noise - s * 20
        if sc > best_score:
          best_score = sc
          chosen_j = j

    u = next_op[chosen_j]
    rj = job_ready[chosen_j]
    rm = mach_ready[m_star]
    s = rj if rj > rm else rm
    c = s + P[u]
    prev_m = last_on_mach[m_star]
    if prev_m:
      MS[prev_m] = u
      MP[u] = prev_m
    last_on_mach[m_star] = u
    mach_ready[m_star] = c
    job_ready[chosen_j] = c
    E[u] = c
    topo.append(u)
    if JS[u]:
      next_op[chosen_j] = JS[u]
    else:
      avail.remove(chosen_j)

  topo.sort(key=E.__getitem__)
  cmax = E[topo[-1]]
  Q = [0] * (N + 1)
  for x in topo[::-1]:
    q1 = Q[MS[x]]
    q2 = Q[JS[x]]
    Q[x] = (q1 if q1 > q2 else q2) + P[x]
  h = compute_hash(N, MS, H1, H2)
  return cmax, h,
