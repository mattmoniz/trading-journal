"""POST HOC (uncounted) follow-up to the step-2 result (Q1 NOT PASSED: the within-date label-permutation placebo gave +3.9% because the candidate may use a NONLINEAR class on the baseline
inputs while the baseline was held linear). Fair comparison: the baseline gets the same class freedom (ridge / LightGBM / hybrid chosen by the same inner CV) on B + x_sigma; the candidate is unchanged.
Same data, folds, weights (scripts/msm/eval_step2.py helpers). Arms on CUSUM y60 and RANDOM y60: FLEX-BASE vs CAND, and the same within-date permutation placebo for that comparison.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/eval_step2_fair.py"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import cv, eval_step2 as E2, features as F
ROOT = E2.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'step2')
o = dict(family='msm_step2_20261116', dataWindow='explore 2023-03-07..2025-05-16 (msm tick store)', kind='EXPLORE', tests=0, label='POST HOC step 2: flexible-class baseline vs candidate (uncounted)', script='scripts/msm/eval_step2_fair.py', prereg='docs/MSM_STEP2_PREREG_20261116.md')
r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
if r.returncode != 0: sys.exit('LOOK NOT LOGGED: ' + r.stderr)
print('look', json.loads(r.stdout.strip().splitlines()[-1])['id'], flush=True)
lab = pd.read_parquet(os.path.join(OUT, 'labels.parquet'))
f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet')); f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
df0 = f1.merge(f2, on=['date', 'dec_sec'], how='inner').merge(lab, on=['date', 'dec_sec', 'kind'], how='inner')
res = {}


def pair(D, ycol, wcol):
    """Out-of-fold predictions of the flexible baseline (class chosen on BASE only) and of the candidate, same folds."""
    pf = np.full(len(D), np.nan); pc = np.full(len(D), np.nan)
    for test, emb in cv.outer_folds(sorted(D.date.unique())):
        te = D.date.isin(test).values; tr = ~D.date.isin(test | emb).values
        pf[te] = cv.fit_predict(D[tr], D[te], E2.BASE, E2.BASE, ycol, wcol, 'reg')[0]
        pc[te] = cv.fit_predict(D[tr], D[te], E2.BASE, E2.CAND, ycol, wcol, 'reg')[0]
    return pf, pc


for pop in ('CUSUM', 'RANDOM'):
    D = df0[df0.kind == pop].sort_values(['date', 'dec_sec']).reset_index(drop=True); D['w60'] = cv.uniqueness(D, 60); D = D.dropna(subset=['y60']).reset_index(drop=True)
    pf, pc = pair(D, 'y60', 'w60'); g, ci, p = cv.gain_ci(D, D.y60.values, pf, pc, 'reg', D.w60.values)
    dts = sorted(D.date.unique()); h = (D.date < dts[len(dts) // 2]).values; w = D.w60.values; y = D.y60.values
    halves = [float(1 - np.sum(cv.loss(y[m], pc[m], 'reg') * w[m]) / np.sum(cv.loss(y[m], pf[m], 'reg') * w[m])) for m in (h, ~h)]
    res[f'{pop}_y60_cand_vs_flexbase'] = dict(gain=g, ci95=ci, p=p, halves=halves); print(pop, 'candidate vs FLEXIBLE baseline:', round(g, 4), [round(x, 4) for x in ci], 'halves', [round(x, 4) for x in halves], flush=True)
    if pop == 'CUSUM':
        rng = np.random.default_rng(cv.SEED + 9); P = D.copy(); P['y60'] = P.groupby('date').y60.transform(lambda x: x.sample(frac=1, random_state=int(rng.integers(1e9))).values)
        pf2, pc2 = pair(P, 'y60', 'w60'); g2, ci2, p2 = cv.gain_ci(P, P.y60.values, pf2, pc2, 'reg', P.w60.values)
        res['CUSUM_placebo_perm_flexbase'] = dict(gain=g2, ci95=ci2); print('placebo (within-date permutation) candidate vs flexible baseline:', round(g2, 4), [round(x, 4) for x in ci2], flush=True)
json.dump(res, open(os.path.join(OUT, 'fair_results.json'), 'w'), indent=1)
