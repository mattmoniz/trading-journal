#!/usr/bin/env python3
"""Row 681 (docs/GC_CL_PULLBACK_ENTRY_PREREG_20261217.md): after row 679's big moment, a resting limit WITH the move at half the burst back (60 min), stop at the burst's start,
out at the pit close. Window 2011-03-01..2016-09-08. Stages: selftest | counts (fill counts only, no P&L) | run --look N.
The moment code is row 679's, imported unchanged (hr-022)."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gc_cl_big_moment_ride as BM  # noqa: E402
QV = BM.QV

A, B = '2011-03-01', '2016-09-08'
HALF = pd.Timestamp('2014-01-01')
WAIT, FRAC = 60, 0.5
OUT = os.path.join(BM.REPO, 'scratch', 'edge_plan', 'gc_cl_pullback_entry')


def snap_fav(x, tick, side):
    """Limit snapped to the tick in the trade's favour (a long buys lower, a short sells higher)."""
    k = x / tick; return (np.floor(k + 1e-9) if side > 0 else np.ceil(k - 1e-9)) * tick


def pullback_trade(o, h, l, c, t, side, p0, p1, tick):
    """Limit L live from bar t for WAIT bars; filled when a bar trades through L by a tick. Then stop at p0 (from the fill bar: a bar reaching both = filled then stopped),
    a stop the market opens past fills at the open (cv-030; only from the bar after the fill). Out at the last finished bar's close. None = not filled."""
    L = snap_fav(p1 - side * FRAC * abs(p1 - p0), tick, side); n = len(c)
    for j in range(t, min(t + WAIT, n)):
        if not np.isfinite(l[j]): continue
        if (side > 0 and l[j] <= L - tick) or (side < 0 and h[j] >= L + tick):
            if (side > 0 and l[j] <= p0) or (side < 0 and h[j] >= p0): return L, p0, 'stop', j
            for k in range(j + 1, n):
                if not np.isfinite(o[k]): continue
                if (side > 0 and l[k] <= p0) or (side < 0 and h[k] >= p0): return L, (min(p0, o[k]) if side > 0 else max(p0, o[k])), 'stop', j
            last = np.flatnonzero(np.isfinite(c))[-1]; return L, c[last], 'close', j
    return None


def build(root, with_outcome=True):
    s = BM.SPEC[root]; g = BM.load(root, A, B); z, adr, q = BM.readings(g); rows = []
    for d, t, kind in BM.events(g, z, q):
        day = g['days'][d]
        if kind != 'BIG' or not (pd.Timestamp(A) <= day <= pd.Timestamp(B)): continue
        o, h, l, c = (g[x][d] for x in ('open', 'high', 'low', 'close')); side = int(np.sign(z[d, t]))
        if side == 0: continue
        p0, p1 = c[t - 1 - BM.LOOKBACK], c[t - 1]
        pb = pullback_trade(o, h, l, c, t, side, p0, p1, s['tick']); ch = BM.walk(o, l, h, c, t, side, p0)
        r = dict(trade_date=day, root=root, side=side, filled=pb is not None, adr=float(adr[d]))
        if with_outcome:
            r['chase_r'] = (side * (ch[1] - ch[0]) - s['cost']) / adr[d] if ch else np.nan
            if pb: r.update(r=(side * (pb[1] - pb[0]) - s['cost']) / adr[d], how=pb[2], usd=(side * (pb[1] - pb[0]) - s['cost']) * s['usd'])
        rows.append(r)
    return pd.DataFrame(rows)


def summ(x, d):
    x = np.asarray(x, float); d = pd.DatetimeIndex(d); o = np.argsort(d); x, d = x[o], d[o]; h1 = d < HALF
    if len(x) < 10: return dict(n=int(len(x)))
    return dict(n=int(len(x)), mean=float(x.mean()), p=QV.stationary_boot_p(x), ci90=QV.block_ci(x), halves=[float(x[h1].mean()), float(x[~h1].mean())])


def counts():
    res = {}
    for root in BM.SPEC:
        T = build(root, with_outcome=False); res[root] = dict(moments=int(len(T)), filled=int(T.filled.sum()), fill_rate=round(float(T.filled.mean()), 3))
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res))


def run(look):
    assert look, 'run needs --look <id>'
    T = pd.concat([build(r) for r in BM.SPEC], ignore_index=True); os.makedirs(OUT, exist_ok=True); T.to_parquet(os.path.join(OUT, 'run.parquet'))
    F = T[T.filled]; res = dict(look=look, pooled=summ(F.r, F.trade_date), markets={})
    for root in BM.SPEC:
        f = F[F.root == root]; a = T[T.root == root]; yr = f.trade_date.dt.year
        res['markets'][root] = dict(pullback=summ(f.r, f.trade_date), usd=float(f.usd.mean()), stop_share=float((f.how == 'stop').mean()), fill_rate=float(a.filled.mean()),
                                    chase_all_days=summ(a.chase_r.dropna(), a.trade_date[a.chase_r.notna()]), chase_filled_days=summ(f.chase_r.dropna(), f.trade_date[f.chase_r.notna()]),
                                    long=[int((f.side > 0).sum()), float(f.r[f.side > 0].mean())], short=[int((f.side < 0).sum()), float(f.r[f.side < 0].mean())],
                                    by_year={str(y): [int((yr == y).sum()), round(float(f.r[yr == y].mean()), 4)] for y in sorted(set(yr))})
    P = res['pooled']; both = all(res['markets'][r]['pullback']['mean'] >= 0 for r in BM.SPEC)
    res['verdict'] = 'PASS (explore)' if (P['mean'] > 0 and P['p'] <= 0.05 and both) else 'NOT SHOWN'
    json.dump(res, open(os.path.join(OUT, 'run.json'), 'w'), indent=1, default=str)
    print(f"POOLED: n {P['n']} mean {P['mean']:+.4f} R p {P['p']:.3f} CI [{P['ci90'][0]:+.4f}, {P['ci90'][1]:+.4f}] halves {P['halves'][0]:+.4f}/{P['halves'][1]:+.4f} -> {res['verdict']}")
    for root, m in res['markets'].items():
        pb = m['pullback']
        print(f"{root}: pullback n {pb['n']} mean {pb['mean']:+.4f} p {pb['p']:.3f} ${m['usd']:+.2f}/trade fill {m['fill_rate']:.0%} stops {m['stop_share']:.0%} | chase all days {m['chase_all_days']['mean']:+.4f} (n {m['chase_all_days']['n']}), chase on filled days {m['chase_filled_days']['mean']:+.4f}")
        print(f"   long {m['long']} short {m['short']} | by year {m['by_year']}")


def selftest():
    ok = []; tk = 0.1
    o = np.array([100, 100, 100, 100, 100, 100, 104, 103, 102, 105, 106, 108.0]); h = o + 0.3; l = o - 0.3; c = o.copy(); c[5] = 104.0
    r = pullback_trade(o, h, l, c, 7, 1, 100.0, 104.0, tk); ok.append(('long limit at half the burst fills on a trade-through, rides to close', r is not None and abs(r[0] - 102.0) < 1e-9 and r[2] == 'close' and r[1] == 108.0))
    l2 = l.copy(); l2[8] = 101.95; r2 = pullback_trade(o, h, l2, c, 7, 1, 100.0, 104.0, tk); ok.append(('touch without a 1-tick trade-through does not fill at that bar', r2 is None or r2[3] != 8))
    o3 = o.copy(); o3[10] = 98.0; l3 = o3 - 0.3; r3 = pullback_trade(o3, o3 + 0.3, l3, o3, 7, 1, 100.0, 104.0, tk); ok.append(('stop gapped past fills at the open', r3[2] == 'stop' and r3[1] == 98.0))
    ok.append(('limit snaps in the trade\'s favour', snap_fav(102.05, tk, 1) == 102.0 and abs(snap_fav(102.05, tk, -1) - 102.1) < 1e-9))
    for nm, v in ok: print(('PASS ' if v else 'FAIL ') + nm)
    print(f"SELFTEST {'PASS' if all(v for _, v in ok) else 'FAIL'} {sum(v for _, v in ok)}/{len(ok)}")


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    look = int(sys.argv[sys.argv.index('--look') + 1]) if '--look' in sys.argv else None
    {'selftest': selftest, 'counts': counts, 'run': lambda: run(look)}.get(st, lambda: sys.exit(__doc__))()
