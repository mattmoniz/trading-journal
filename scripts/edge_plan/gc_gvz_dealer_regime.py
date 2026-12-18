#!/usr/bin/env python3
"""Row 682 (docs/GC_GVZ_DEALER_REGIME_PREREG_20261217.md): row 679's big-moment ride split by the GVZ (OVX for crude) spot-vol regime known before the open.
Stages: counts (regime counts only) | run --look N. Window 2019-01-01..2025-05-16 (row 679's module, its 'confirm' dates)."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import gc_cl_big_moment_ride as BM  # noqa: E402
QV = BM.QV
IV = {'GC': 'GVZ', 'CL': 'OVX'}
HALF = pd.Timestamp('2022-01-01')
OUT = os.path.join(BM.REPO, 'scratch', 'edge_plan', 'gc_gvz_dealer_regime')


def regime(root, g):
    """Per trade date d: corr(dIV, dPrice) over the 20 sessions ending d-1, and IV(d-1) vs its 60-day median ending d-1. Price = pit-close (last finished pit bar)."""
    iv = pd.read_csv(os.path.join(BM.REPO, 'scratch', 'iv', f'iv_daily_{IV[root]}.csv'), parse_dates=['trade_date']).set_index('trade_date').close
    c = g['close']; last = np.array([c[i, np.flatnonzero(np.isfinite(c[i]))[-1]] if np.isfinite(c[i]).any() else np.nan for i in range(len(c))])
    px = pd.Series(last, index=g['days']); px[~g['ok']] = np.nan
    D = pd.concat([px.rename('px'), iv.rename('iv')], axis=1).dropna().sort_index(); D = D[D.index >= g['days'].min()]
    ch = D.diff(); corr = ch.px.rolling(20, min_periods=15).corr(ch.iv).shift(1); lvl = (D.iv > D.iv.rolling(60, min_periods=40).median()).shift(1)
    return pd.DataFrame(dict(corr=corr, iv_high=lvl)).reindex(g['days'])


def build(root):
    a, b = BM.WIN['confirm']; g = BM.load(root, a, b); z, adr, q = BM.readings(g); T = BM.trades(root, g, z, adr, q, a, b); T = T[T.kind == 'BIG'].copy()
    R = regime(root, g); T['corr'] = R['corr'].reindex(T.trade_date).to_numpy(); T['iv_high'] = R['iv_high'].reindex(T.trade_date).to_numpy()
    T = T[np.isfinite(T['corr'])]; T['with_regime'] = T['corr'] > 0; return T


def summ(x, d):
    x = np.asarray(x, float); d = pd.DatetimeIndex(d); o = np.argsort(d); x, d = x[o], d[o]; h1 = d < HALF
    if len(x) < 10: return dict(n=int(len(x)))
    return dict(n=int(len(x)), mean=float(x.mean()), p=QV.stationary_boot_p(x), ci90=QV.block_ci(x), halves=[float(x[h1].mean()), float(x[~h1].mean())])


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'counts':
        for root in BM.SPEC:
            a, b = BM.WIN['confirm']; g = BM.load(root, a, b); z, adr, q = BM.readings(g); R = regime(root, g)
            ev = [BM.SPEC and g['days'][d] for d, t, k in BM.events(g, z, q) if k == 'BIG' and g['days'][d] >= pd.Timestamp(a)]
            cr = R['corr'].reindex(ev); print(root, 'moments', len(ev), 'with-regime', int((cr > 0).sum()), 'opposite', int((cr <= 0).sum()), 'no regime yet', int(cr.isna().sum()))
    elif st == 'run':
        look = int(sys.argv[sys.argv.index('--look') + 1]); res = dict(look=look, markets={})
        for root in BM.SPEC:
            T = build(root); W, O = T[T.with_regime], T[~T.with_regime]; hi = T.iv_high == True  # noqa: E712
            res['markets'][root] = dict(with_regime=summ(W.r, W.trade_date), opposite=summ(O.r, O.trade_date), all=summ(T.r, T.trade_date),
                                        iv_high=summ(T.r[hi], T.trade_date[hi]), iv_low=summ(T.r[~hi], T.trade_date[~hi]), usd_with=float(W.usd.mean()))
        g_ = res['markets']['GC']; w, o = g_['with_regime'], g_['opposite']
        res['verdict_GC'] = 'PASS (explore)' if (w['mean'] > 0 and w['p'] <= 0.05 and w['mean'] > o['mean'] and all(h > 0 for h in w['halves'])) else ('LEAN' if (w['mean'] > 0 and w['p'] <= 0.10) else 'NOT SHOWN')
        os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'run.json'), 'w'), indent=1, default=str)
        for root, m in res['markets'].items():
            f = lambda s: f"n {s['n']} {s['mean']:+.4f} R p {s['p']:.3f} halves {s['halves'][0]:+.4f}/{s['halves'][1]:+.4f}"  # noqa: E731
            print(f"{root} ({IV[root]}): WITH {f(m['with_regime'])} (${m['usd_with']:+.2f}/trade) | OPPOSITE {f(m['opposite'])} | ALL {m['all']['mean']:+.4f} | iv high {m['iv_high']['mean']:+.4f} low {m['iv_low']['mean']:+.4f}")
        print('GOLD VERDICT:', res['verdict_GC'])
    else: sys.exit(__doc__)
