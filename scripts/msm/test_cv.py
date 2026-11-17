"""Sanity tests for scripts/msm/cv.py on synthetic data: (1) a linear signal -> the chosen class does not lose to the base and the gain is positive; (2) pure noise extras -> gain CI includes or sits below 0;
(3) a strongly nonlinear signal -> a tree class (lgb / hybrid) is chosen; (4) outer test dates never enter any fit (checked by poisoning the test-fold labels). Usage: scratch/.venv/bin/python scripts/msm/test_cv.py"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv
rng = np.random.default_rng(1)


def make(n_days=180, per=20, f=None):
    d = np.repeat([f'2024-{1 + i // 28:02d}-{1 + i % 28:02d}' for i in range(n_days)], per); n = len(d)
    X = rng.normal(size=(n, 4)); y = 0.5 * X[:, 0] + (f(X) if f else 0) + rng.normal(size=n)
    return pd.DataFrame({'date': d, 'dec_sec': np.tile(np.arange(per) * 600 + 56100, n_days), 'b0': X[:, 0], 'x1': X[:, 1], 'x2': X[:, 2], 'x3': X[:, 3], 'y': y, 'w': 1.0})


D = make(f=lambda X: 0.4 * X[:, 1]); pb, pm, ch = cv.run_outer(D, ['b0'], ['b0', 'x1', 'x2', 'x3'], 'y', 'w', 'reg'); g, ci, p = cv.gain_ci(D, D.y.values, pb, pm, 'reg', D.w.values, nb=500)
print('linear signal: gain', round(g, 3), ci, 'classes', ch); assert g > 0.05 and ci[0] > 0
D = make(); pb, pm, ch = cv.run_outer(D, ['b0'], ['b0', 'x1', 'x2', 'x3'], 'y', 'w', 'reg'); g, ci, p = cv.gain_ci(D, D.y.values, pb, pm, 'reg', D.w.values, nb=500)
print('noise extras: gain', round(g, 4), ci, 'classes', ch); assert ci[0] < 0.01
D = make(f=lambda X: 1.5 * np.sign(X[:, 1] * X[:, 2])); pb, pm, ch = cv.run_outer(D, ['b0'], ['b0', 'x1', 'x2', 'x3'], 'y', 'w', 'reg'); g, ci, p = cv.gain_ci(D, D.y.values, pb, pm, 'reg', D.w.values, nb=500)
print('nonlinear signal: gain', round(g, 3), 'classes', ch); assert all(c in ('lgb', 'hybrid') for c in ch) and g > 0.2
D = make(f=lambda X: 0.4 * X[:, 1]); test = cv.outer_folds(sorted(D.date.unique()))[2][0]
T = D[~D.date.isin(test)]; S = D[D.date.isin(test)]; p1, c1, _, b1 = cv.fit_predict(T, S, ['b0'], ['b0', 'x1', 'x2', 'x3'], 'y', 'w', 'reg')
S2 = S.copy(); S2['y'] = 1e6; p2, c2, _, b2 = cv.fit_predict(T, S2, ['b0'], ['b0', 'x1', 'x2', 'x3'], 'y', 'w', 'reg')
assert np.allclose(p1, p2) and np.allclose(b1, b2); print('test labels never used in fitting: OK')
D = make(n_days=150, f=lambda X: 0.4 * X[:, 1]); D['date'] = pd.to_datetime('2023-06-01') + pd.to_timedelta(np.repeat(np.arange(150) * 2, 20), unit='D'); D['date'] = D.date.dt.strftime('%Y-%m-%d')
g1, b1, p1 = cv.walk_forward(D, ['b0'], ['b0', 'x1', 'x2', 'x3'], 'y', 'w', 'reg', start='2023-09')
D2 = D.copy(); late = D2.date >= '2024-01-01'; D2.loc[late, 'y'] = D2.loc[late, 'y'] * -50
g2, b2, p2 = cv.walk_forward(D2, ['b0'], ['b0', 'x1', 'x2', 'x3'], 'y', 'w', 'reg', start='2023-09')
early = (D.date < '2024-01-01').values & np.isfinite(p1)
assert early.sum() > 100 and np.allclose(p1[early], p2[early]) and np.allclose(b1[early], b2[early]); print('walk-forward: later labels never reach earlier predictions: OK')
for test, emb in cv.outer_folds(sorted(D.date.unique())):
    assert not (test & emb)
print('all cv tests passed')
