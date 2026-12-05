"""Audit of register row 310 BEFORE the 2011-2016 look: the forwarded cells' events and rides on the screen years, recounted by plain loops
written from the prereg text (cv-020), not from good_list.py's vector code. Value areas are the shared computeProfile output (checked against
the app's level_prices separately). Logs its own look first (the ride recount reads screen-year outcomes).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/good_list_audit.py"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import good_list as G  # noqa: E402

OV, NS = G.OV, G.NS


def slow_ext_pd(B, S, sm, adr, i):
    """Fresh overnight touches of the prior cash high / low for session i, by a bar-by-bar state machine."""
    s = S[i]; out = []
    if i == 0 or not (s['ok'] and not s['thin'] and S[i - 1]['ok'] and S[i - 1]['k'] == s['k']) or len(s['on']) < 60 or not len(s['r']) or s['r'][0] <= s['a']:
        return out
    A = adr.get(s['td'], np.nan)
    if not (np.isfinite(A) and A > 0):
        return out
    pr = B.iloc[S[i - 1]['r']]; on = B.iloc[s['on']]
    for L in (float(pr.high.max()), float(pr.low.min())):
        far, seen, last = False, False, -10**9
        for j in range(len(on)):
            row = on.iloc[j]; m = int(sm[s['on'][j]])
            if j == 0:
                g = s['on'][0] - 1; pc = float(B.close.iloc[g]) if (g >= 0 and B.contract.iloc[g] == s['k']) else float(row.open)
            else:
                pc = float(on.close.iloc[j - 1])
            if min(row.low, pc) <= L <= max(row.high, pc):
                fresh = (not seen) or far; seen, far = True, False
                if fresh and (m >= 1085 or m <= 449) and pc != L and j - last >= 120:
                    out.append((int(row.ns), -1 if pc < L else 1)); last = j
            elif abs(row.close - L) >= 0.10 * A:
                far = True
    return out


def slow_flush_glx(B, S, sm, adr, P, i):
    s = S[i]
    if i < 2 or not (S[i - 2]['ok'] and S[i - 1]['ok'] and S[i - 2]['k'] == S[i - 1]['k'] == s['k']) or s['thin'] or len(s['on']) < 60:
        return None
    p = P.get(f'D|{i - 2}', {}); A = adr.get(S[i - 1]['td'], np.nan)
    if p.get('poc') is None or not (np.isfinite(A) and A > 0):
        return None
    last_cash = S[i - 1]['r'][-1]; idx = [g for g in range(last_cash, S[i - 1]['b']) if sm[g] >= 959] + list(s['on']); c, h, l, ns = B.close.to_numpy(), B.high.to_numpy(), B.low.to_numpy(), B.ns.to_numpy()
    dep = None
    for n, g in enumerate(idx):
        if c[g] < p['val']:
            dep = (n, -1); break
        if c[g] > p['vah']:
            dep = (n, 1); break
    if dep is None:
        return None
    rest = idx[dep[0] + 1:]
    if len(rest) <= 30:
        return None
    bh, bl = max(h[g] for g in rest[:30]), min(l[g] for g in rest[:30])
    for g in rest[30:]:
        if c[g] > bh + 0.08 * A:
            return (int(ns[g]), 1, 'FLUSH_GLX_CONT' if dep[1] == 1 else 'FLUSH_GLX_REV')
        if c[g] < bl - 0.08 * A:
            return (int(ns[g]), -1, 'FLUSH_GLX_CONT' if dep[1] == -1 else 'FLUSH_GLX_REV')
    return None


def slow_ride(B, pos, e_ns, side, A, k, hz):
    """The trade's first passage by a loop: +1 target first, -1 stop first, 0 neither or both in one bar; None without an entry bar."""
    g = pos.get(e_ns + NS)
    if g is None:
        return None
    ns, o, h, l, kk = B.ns.to_numpy(), B.open.to_numpy(), B.high.to_numpy(), B.low.to_numpy(), B.contract.to_numpy(); entry = o[g]; up, dn = entry + k * A, entry - k * A; j = g
    while j < len(ns) and ns[j] < ns[g] + hz * NS and kk[j] == kk[g]:
        a, b = h[j] >= up, l[j] <= dn
        if a or b:
            return 0 if (a and b) else (side if a else -side)
        j += 1
    return 0


def main():
    G.look_once('audit', 0, 'Row 310 audit before the 2011-2016 look: forwarded cells (prior-day high / low overnight break; Globex flush continuation) recounted by plain loops on the screen years: events and rides at 0.25 / 120 and 0.10 / 60', {'audit': True})
    good = []
    for root in ('NQ', 'ES'):
        B = OV.frame(root, 'calib'); sm, S = G.sessions(B); P, _, _ = G.profiles(B, S); adr = G.Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); E = G.events(B)
        rng = np.random.default_rng(310); pickd = sorted(rng.choice(len(S), 450, replace=False)); tds = {S[i]['td'] for i in pickd}
        mine = E[(E.cell == 'EXT_PD_O') & E.trade_date.isin(pd.to_datetime(list(tds)))]; a = sorted((int(n), int(s)) for n, s in zip(mine.ns, mine.s)); b = sorted(x for i in pickd for x in slow_ext_pd(B, S, sm, adr, i))
        t = a == b; good.append(t); print(f'{root} prior-day high / low overnight touches on 450 random sessions: vector {len(a)}, plain loop {len(b)} -> {"EQUAL" if t else "MISMATCH"}', flush=True)
        mine = E[E.cell.isin(['FLUSH_GLX_CONT', 'FLUSH_GLX_REV']) & E.trade_date.isin(pd.to_datetime(list(tds)))]; a = sorted((int(n), int(s), c) for n, s, c in zip(mine.ns, mine.s, mine.cell)); b = sorted(x for x in (slow_flush_glx(B, S, sm, adr, P, i) for i in pickd) if x)
        t = a == b; good.append(t); print(f'{root} Globex flush events on the same sessions: vector {len(a)}, plain loop {len(b)} -> {"EQUAL" if t else "MISMATCH"}', flush=True)
        pos = dict(zip(B.ns.to_numpy().tolist(), range(len(B))))
        for cn, d, k, hz in (('EXT_PD_O', -1, 0.25, 120), ('EXT_PD_O', -1, 0.10, 60), ('FLUSH_GLX_CONT', 1, 0.10, 60)):
            Z = OV.rides(B, G.pick(E, cn).reset_index(drop=True), 0, k, hz); q = Z.sample(min(400, len(Z)), random_state=310)
            slow = [slow_ride(B, pos, int(n), int(s), float(A), k, hz) for n, s, A in zip(q.ns, q.s, q.adr)]
            t = bool((np.array(slow, float) == q.ride.to_numpy(float)).all()); good.append(t)
            print(f"{root} {cn} at {k} / {hz}: all {len(Z)} rides mean {d * Z.ride.mean():+.4f} in the tested direction; {len(q)} recounted by a loop -> {'EQUAL' if t else 'MISMATCH'}", flush=True)
        del B
    print('AUDIT ' + ('PASS' if all(good) else 'FAIL') + f' ({sum(good)}/{len(good)})'); sys.exit(0 if all(good) else 1)


if __name__ == '__main__':
    main()
