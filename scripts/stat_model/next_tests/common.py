"""Shared helpers for the six next tests of the Statistical Edge Model (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md, family stat_model_next_20261201).
Ledger looks go through scripts/msm/log_look.mjs (hr-023) BEFORE any outcome column is read; CIs are day-block bootstraps over trade_date."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
OUT = os.path.join(SM, 'next_tests')
FAMILY = 'stat_model_next_20261201'
PREREG = 'docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md'
SEED = 1201
N_BOOT = 5000


def log_look(test, label, window, tests=1, dry=False):
    """Log one ledger look for `test` (T1..T6) before reading outcomes; returns the look id (None on --dry)."""
    if dry:
        return None
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': f'{test}: {label}',
               'script': os.path.relpath(sys.argv[0], ROOT), 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def day_block(values, days, n=N_BOOT, seed=SEED, stat='mean'):
    """Day-block bootstrap of a per-row quantity: resample whole days with replacement. Returns (point, lo90_one_sided, p_one_sided_gt0, lo95, hi95)."""
    v = pd.Series(np.asarray(values, float)); d = pd.Series(np.asarray(days))
    ok = v.notna().to_numpy(); v, d = v[ok].to_numpy(), d[ok].to_numpy()
    if len(v) == 0:
        return dict(n=0, mean=np.nan, lo90=np.nan, p=np.nan, lo95=np.nan, hi95=np.nan, days=0)
    u, inv = np.unique(d, return_inverse=True)
    s = np.bincount(inv, weights=v); c = np.bincount(inv)
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(u), size=(n, len(u)))
    boots = s[pick].sum(1) / c[pick].sum(1)
    m = float(v.mean())
    p = float(np.mean((boots - m) >= m))                                   # one-sided p for mean > 0: bootstrap centred under the null
    return dict(n=int(len(v)), days=int(len(u)), mean=m, lo90=float(np.quantile(boots, 0.10)), p=p,
                lo95=float(np.quantile(boots, 0.025)), hi95=float(np.quantile(boots, 0.975)))


def diff_block(a_vals, a_days, b_vals, b_days, n=N_BOOT, seed=SEED):
    """Mean(a) - mean(b) for two row sets sharing a day universe: days resampled jointly. One-sided p for diff > 0 (centred)."""
    A = pd.DataFrame({'v': np.asarray(a_vals, float), 'd': np.asarray(a_days)}).dropna()
    B = pd.DataFrame({'v': np.asarray(b_vals, float), 'd': np.asarray(b_days)}).dropna()
    u = np.unique(np.concatenate([A.d.to_numpy(), B.d.to_numpy()]))
    ix = {x: i for i, x in enumerate(u)}
    sa = np.bincount(A.d.map(ix), weights=A.v, minlength=len(u)); ca = np.bincount(A.d.map(ix), minlength=len(u))
    sb = np.bincount(B.d.map(ix), weights=B.v, minlength=len(u)); cb = np.bincount(B.d.map(ix), minlength=len(u))
    rng = np.random.default_rng(seed); pick = rng.integers(0, len(u), size=(n, len(u)))
    with np.errstate(invalid='ignore', divide='ignore'):
        boots = sa[pick].sum(1) / ca[pick].sum(1) - sb[pick].sum(1) / cb[pick].sum(1)
    obs = float(A.v.mean() - B.v.mean())
    boots = boots[np.isfinite(boots)]
    return dict(diff=obs, n_a=len(A), n_b=len(B), lo90=float(np.quantile(boots, 0.10)), lo95=float(np.quantile(boots, 0.025)),
                hi95=float(np.quantile(boots, 0.975)), p=float(np.mean((boots - obs) >= obs)))


def halves(df, col, date_col='trade_date'):
    d = df.sort_values(date_col); cut = d[date_col].iloc[len(d) // 2] if len(d) else None
    a, b = d[d[date_col] < cut], d[d[date_col] >= cut]
    return dict(first=float(a[col].mean()) if len(a) else np.nan, second=float(b[col].mean()) if len(b) else np.nan, cut=str(cut)[:10])


def top5_share(df, col, date_col='trade_date'):
    s = df.groupby(date_col)[col].sum(); tot = s.sum()
    return float(s.abs().sort_values(ascending=False).head(5).sum() / s.abs().sum()) if len(s) and s.abs().sum() else np.nan


def holm(pvals, alpha=0.10):
    """Holm step-down: dict name -> (p, adjusted p, reject)."""
    items = sorted(pvals.items(), key=lambda kv: kv[1]); m = len(items); out = {}; run = 0.0
    for i, (k, p) in enumerate(items):
        adj = min(1.0, max(run, (m - i) * p)); run = adj; out[k] = (p, adj, adj < alpha)
    return out
