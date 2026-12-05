"""Independent recount for row 314 (scripts/edge_plan/clock_push.py), no new data: (1) 30 random T1 days, every fill re-derived from the raw
trade file with plain pandas filters (not the search the runner uses); (2) the runner's last-trade path at 10:00:00 against look 863's saved
per-second grid on the same days; (3) T1's mean recomputed from the saved rows without the runner's functions.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/clock_push_audit.py"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clock_push as C  # noqa: E402

Z = pd.read_parquet(os.path.join(C.OUT, 'rows_screen.parquet')); T = Z[(Z.b == C.T10) & Z.fifth].reset_index(drop=True); rng = np.random.default_rng(314_777); bad = 0
for r in T.sample(30, random_state=7).itertuples():
    X = pd.read_parquet(os.path.join(C.TICKS, r.date + '.parquet'), columns=['ts_us', 'price', 'side']).sort_values('ts_us', kind='stable')
    t0 = pd.Timestamp(r.date + ' 10:00:00', tz='America/New_York').value // 1000; te, tx = t0 - 10 * C.US, t0 + 5 * C.US
    pick = lambda t, s, w: (lambda q: float(q.price.iloc[0]) if len(q) else np.nan)(X[(X.ts_us >= t) & (X.ts_us <= t + w * C.US) & (X.side == s)])   # noqa: E731
    mine = dict(eb=pick(te, 1, 5), es=pick(te, -1, 5), xl5=pick(tx, -1, 60), xs5=pick(tx, 1, 60), p0=float(X[X.ts_us < t0].price.iloc[-1]), m1=float(X[X.ts_us < t0 + C.US].price.iloc[-1]))
    for k, v in mine.items():
        if not (v == getattr(r, k) or (np.isnan(v) and np.isnan(getattr(r, k)))):
            bad += 1; print('MISMATCH', r.date, k, v, getattr(r, k))
print(f'(1) 30 days x 6 prices re-derived from the raw trades: {180 - bad} of 180 agree')
G = np.load(os.path.join(C.V.ROOT, 'scratch', 'edge_plan', 'opening_half_hour', 'why_ticks_NQ.npz'), allow_pickle=False); gd = pd.Series(np.arange(len(G['date'])), index=G['date'])
m = T.date.isin(gd.index); q = T[m]; k = gd[q.date].to_numpy(); b0, b1 = G['before'][k, 1200], G['before'][k, 1201]
print(f"(2) same days in look 863's grid: {int(m.sum())} of {len(T)}; price just before 10:00:00 equal on {float((b0 == q.p0.to_numpy()).mean()):.4f}, just before 10:00:01 equal on {float((b1 == q.m1.to_numpy()).mean()):.4f}; "
      f"first second, signed, % of ADR20: grid {100 * float((q.s * (b1 - b0) / q.adr).mean()):+.4f}, runner {100 * float((q.s * (q.m1 - q.p0) / q.adr).mean()):+.4f} (look 863 printed +0.62)")
g = np.where(T.s > 0, T.xl5 - T.eb, T.es - T.xs5); ok = np.isfinite(g); x = g[ok] / T.adr[ok]
print(f"(3) T1 by hand: n {int(ok.sum())}, mean between the fills {100 * x.mean():+.4f}% of ADR20, won {int((g[ok] > 0).sum())} lost {int((g[ok] < 0).sum())}, $ at 637.9 {2 * (x.mean() * 637.9 - 1):+.2f}; "
      f"long n {int((T.s[ok] > 0).sum())} {100 * x[T.s[ok] > 0].mean():+.3f}%, short n {int((T.s[ok] < 0).sum())} {100 * x[T.s[ok] < 0].mean():+.3f}%")
flip = np.where(T.s > 0, T.es - T.xs5, T.xl5 - T.eb); print(f"    the opposite side on the same days (placebo): {100 * np.nanmean(flip / T.adr):+.4f}% of ADR20")
