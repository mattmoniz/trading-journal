"""POST HOC diagnostics of the Head 1 result (docs/MSM_HEAD1_PREREG_20261116.md PASSED, look 391). UNCOUNTED (look logged with tests 0). Question (co-004, hr-041): where does the gain over the hard baseline
come from? Same labels (scratch/msm/head1/labels.parquet), same folds, weights and LightGBM configuration as eval_head1.py (functions imported, not re-implemented). Arms, each vs the same in-fold ridge on B:
  A  LightGBM on B only                 (flexibility alone, no new information)
  B  ridge on B + x_sigma                (a better volatility estimator, linear)
  C  LightGBM on B + X without x_sigma   (everything except the EWMA sigma)
  D  LightGBM on B + X                   (the registered model, re-run for reference)
  E  ridge on B + X                      (all inputs, linear)
for CUSUM y60 / y15 and RANDOM y60. Usage: scratch/.venv/bin/python scripts/msm/eval_head1_diag.py"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import eval_head1 as E, features as F
E.LOG = []


def cv_arm(df, ycol, wcol, cols, how):
    dates = sorted(df.date.unique()); pb = np.full(len(df), np.nan); pm = np.full(len(df), np.nan)
    for test, emb in E.folds(dates):
        te = df.date.isin(test).values; tr = ~df.date.isin(test | emb).values; T, S = df[tr], df[te]
        pb[te] = E.fit_linear(T[F.B_COLS].values, T[ycol].values, T[wcol].values, S[F.B_COLS].values, 'reg')
        if how == 'lgb': pm[te], _ = E.fit_lgb(T, S, cols, ycol, 'reg', wcol)
        else: pm[te] = E.fit_linear(T[cols].values, T[ycol].values, T[wcol].values, S[cols].values, 'reg')
    return pb, pm


if __name__ == '__main__':
    look = E.log_look(0, 'POST HOC Head 1 diagnostics: where the gain comes from (LightGBM on B only; ridge + sigma; without sigma; ridge all); uncounted')
    print('look', look)
    ft = pd.read_parquet(os.path.join(E.ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet')); lab = pd.read_parquet(os.path.join(E.OUT, 'labels.parquet'))
    df0 = ft.merge(lab, on=['date', 'dec_sec', 'kind'], how='inner'); out = {}
    X_NOSIG = [c for c in F.X_COLS if c != 'x_sigma']
    arms = {'A_lgb_B': (F.B_COLS, 'lgb'), 'B_ridge_B+sigma': (F.B_COLS + ['x_sigma'], 'lin'), 'C_lgb_B+X-sigma': (F.B_COLS + X_NOSIG, 'lgb'), 'D_lgb_B+X': (F.B_COLS + F.X_COLS, 'lgb'), 'E_ridge_B+X': (F.B_COLS + F.X_COLS, 'lin')}
    for pop, H in (('CUSUM', 60), ('CUSUM', 15), ('RANDOM', 60)):
        D = df0[df0.kind == pop].sort_values(['date', 'dec_sec']).reset_index(drop=True); D[f'w{H}'] = E.uniqueness(D, H); D = D.dropna(subset=[f'y{H}']).reset_index(drop=True)
        for name, (cols, how) in arms.items():
            pb, pm = cv_arm(D, f'y{H}', f'w{H}', cols, how); obs, ci, p = E.gain_ci(D, D[f'y{H}'].values, pb, pm, 'reg', D[f'w{H}'].values)
            out[f'{pop}_y{H}_{name}'] = dict(gain=obs, ci95=ci); print(f'{pop} y{H} {name:18s}: gain {obs:+.4f} [{ci[0]:+.4f}, {ci[1]:+.4f}]', flush=True)
    json.dump(out, open(os.path.join(E.OUT, 'diag.json'), 'w'), indent=1)
