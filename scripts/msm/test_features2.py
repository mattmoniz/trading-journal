"""Prefix-invariance test for scripts/msm/features2.py session_rows: for a decision time t, removing every NQ and ES tick at or after t (and every 500V bar ending at or after t) must leave every input
unchanged, and corrupting those later ticks must too. Uses real explore sessions. Usage: scratch/.venv/bin/python scripts/msm/test_features2.py"""
import os, sys, copy
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, features2 as F2
real_load = store.load_session
rng = np.random.default_rng(3); checks = 0
for d in ['2023-06-14', '2023-11-02', '2024-03-20']:
    for t in [float(x) for x in rng.choice(np.arange(56100, 75600, 60), 4, replace=False)]:
        full = {s: real_load(d, s) for s in ('NQ', 'ES')}
        ctx = dict(span=30, sfast={}, esig={}, h1=1e9, l1=-1e9, h5=1e9, l5=-1e9, h20=1e9, l20=-1e9, pdh=None, pdl=None, pdc=None, pvah=None, pval=None, ppoc=None, pwh=np.nan, pwl=np.nan, garch=0.0, bucket_v=800.0,
                   absorb_ref={}, pace_ref={}, bars=F2.bar_ends(d), news_min=[], fomc=0, prev_date=None, prev_gap_days=1)
        px = full['NQ'][full['NQ'].sec < t].price.iloc[-1]; ev = [(t, float(px), 1e-4)]
        a = pd.DataFrame(F2.session_rows((d, ev, ctx)))
        def cut(day, sym='NQ', corrupt=False):
            s = full[sym].copy()
            if corrupt:
                m = s.sec >= t; s.loc[m, 'price'] = s.loc[m, 'price'] * 1.1; s.loc[m, 'size'] = s.loc[m, 'size'] * 9; s.loc[m, 'side'] = -s.loc[m, 'side']
            else: s = s[s.sec < t].copy()
            s.attrs = dict(full[sym].attrs); return s
        for corrupt in (False, True):
            store.load_session = lambda day, sym='NQ', c=corrupt: cut(day, sym, c)
            c2 = dict(ctx); c2['bars'] = ctx['bars'][ctx['bars'][:, 0] < t] if not corrupt else ctx['bars']
            b = pd.DataFrame(F2.session_rows((d, ev, c2))); store.load_session = real_load
            pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-12); checks += 1
print('all', checks, 'step-2 feature causality checks passed')
