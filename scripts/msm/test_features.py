"""Prefix-invariance test for scripts/msm/features.py (plan section 5): changing any minute bar that has not CLOSED by the decision time, or any later session, must not change an input.
Usage: scratch/.venv/bin/python scripts/msm/test_features.py   (needs scratch/msm/minutes/NQ_minutes.parquet)"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, features as F
mn = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
mn = mn[(mn.date >= '2023-06-01') & (mn.date <= '2023-09-30')]
rng = np.random.default_rng(7); dates = sorted(mn.date.unique()); checks = 0
for trial in range(30):
    d = dates[rng.integers(25, len(dates) - 1)]; secs = mn[(mn.date == d) & (mn.sec >= 56040) & (mn.sec <= 75540)].sec.values; t = float(rng.choice(secs) + 60)
    ev = pd.DataFrame([dict(date=d, dec_sec=t, kind='RANDOM', cusum_dir=0, sigma=1e-4, close=float(mn[(mn.date == d) & (mn.sec == t - 60)].c.iloc[0]))])
    a = F.build(ev, mn)
    m2 = mn.copy(); fut = (m2.date == d) & (m2.sec + 60 > t)
    for col in ['o', 'h', 'l', 'c']: m2.loc[fut, col] = m2.loc[fut, col] * (1 + rng.normal(0, 0.05, fut.sum()))
    m2.loc[fut, ['v', 'buy', 'sell']] = m2.loc[fut, ['v', 'buy', 'sell']] * 7
    later = m2.date > d; m2.loc[later, ['h', 'l', 'c']] = m2.loc[later, ['h', 'l', 'c']] * 3
    b = F.build(ev, m2)
    pd.testing.assert_frame_equal(a, b); checks += 1
    # and the bar that closes exactly AT the decision is used: changing it must change something
    m3 = mn.copy(); last = (m3.date == d) & (m3.sec == t - 60); m3.loc[last, 'h'] = m3.loc[last, 'h'] + 500
    c = F.build(ev, m3); assert not c[F.B_COLS + F.X_COLS].equals(a[F.B_COLS + F.X_COLS]), 'the just-closed bar is not used'; checks += 1
print('all', checks, 'feature causality checks passed')
