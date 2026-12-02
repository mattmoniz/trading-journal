"""T5A Move-Size Forecast forward model, step 1: save the LightGBM + OLS strong-baseline betas for the current walk-forward window (NQ, ES),
all hours (docs/SETUP_FIRES_V3_T5A_TAG_PREREG_20261201.md; register row 240). NO ORDERS, ever.
Fits the T5A LightGBM of the walk-forward window containing the date (Dec 14 .. Dec 13), exactly as t5a_size.py fits that fold (same columns + x1, x2,
same training mask: trade_date < embargo and t_end_us < fold_start - 6h). Also stores the OLS strong-baseline and reference-baseline betas.
PARITY: against scratch/stat_model/v3/t5a_preds_<root>.parquet rows of that fold (or latest available fold on Dec 14):
max |pred_model diff| < 1e-9, else exit without saving. Fails closed if the preds file is missing or has no rows for the fold.
Refuses to run unless scratch/stat_model/v3/t5a_size_ES.json exists.
Logs a ledger look (tests = 0) before reading the future-range target y.
Usage: scratch/.venv/bin/python scripts/stat_model/forward_model_t5a.py --root NQ|ES [--window 2026]"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'next_tests'))
import train_v3 as V3  # noqa: E402
import forward_model as FM  # noqa: E402
import t5_size as T5  # noqa: E402
import t5a_size as T5A  # noqa: E402
V = V3.V

FWD = os.path.join(V3.OUT, 'forward')
PARITY_TOL = 1e-9


def train_t5a_window(s0, F, D, cols, XREF, XSTRONG):
    import lightgbm as lgb
    sessions = np.array(sorted(F.trade_date.unique()))
    i_s = int(np.searchsorted(sessions, np.datetime64(s0), side='left'))
    if i_s == 0:
        sys.exit(f'no embargo session before {s0}')
    emb = sessions[i_s - 1]
    s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
    tr = ((D.trade_date < emb) & (D.t_end_us < s_us)).to_numpy()
    mcols = cols + ['x1', 'x2']
    m = lgb.LGBMRegressor(**V.LGB).fit(D.loc[tr, mcols], D.y[tr])
    beta_strong = np.linalg.lstsq(XSTRONG[tr], D.y[tr].to_numpy(), rcond=None)[0]
    beta_ref = np.linalg.lstsq(XREF[tr], D.y[tr].to_numpy(), rcond=None)[0]
    return m, beta_strong, beta_ref, int(tr.sum())


def build(root, name=None):
    es_done = os.path.join(V3.OUT, 't5a_size_ES.json')
    if not os.path.exists(es_done):
        sys.exit(f'refusing to run: {es_done} missing')
    ev, F = V3.load(root)
    cols = V3.columns(F)
    if json.load(open(V3.feature_list_path(root)))['columns'] != cols:
        sys.exit('v3 columns differ from the frozen list')
    if name is None:
        name, s0, e0 = FM.window_for(pd.Timestamp.now(tz='America/New_York').tz_localize(None).normalize())
    else:
        name, s0, e0 = FM.window_for(pd.Timestamp(f'{int(name) - 1}-12-14'))
    look = V3.log_look(root, f'T5A forward model training, window {name} (fit only, no statistic)', 0,
                       script='scripts/stat_model/forward_model_t5a.py')
    Y = T5.build_targets(root, ev)
    D = F.merge(Y, on='eid', how='inner')
    ok = np.isfinite(D.y) & np.isfinite(D.x1) & np.isfinite(D.x2)
    D = D[ok].reset_index(drop=True)
    XREF, XSTRONG, phase_levels, strong_cols = T5A.strong_design(D)
    mcols = cols + ['x1', 'x2']
    m, beta_strong, beta_ref, n_train = train_t5a_window(s0, F, D, cols, XREF, XSTRONG)

    pp = os.path.join(V3.OUT, f't5a_preds_{root}.parquet')
    if not os.path.exists(pp):
        sys.exit(f'PARITY NOT CHECKED {root} {name}: {pp} missing; no model saved')
    P = pd.read_parquet(pp)
    check = str(name) if (P.fold.astype(str) == str(name)).any() else str(P.fold.astype(int).max())
    Dp = P[P.fold.astype(str) == str(check)]
    if not len(Dp):
        sys.exit(f'PARITY NOT CHECKED {root} {name}: {pp} exists but has no rows for fold {check}; no model saved')

    if check == str(name):
        cm, c_beta_strong = m, beta_strong
    else:
        _, cs0, _ = FM.window_for(pd.Timestamp(f'{int(check) - 1}-12-14'))
        cm, c_beta_strong, _, _ = train_t5a_window(cs0, F, D, cols, XREF, XSTRONG)
    idx = D.set_index('eid')
    X_chk = idx.loc[Dp.eid, mcols]
    pred_chk = cm.predict(X_chk)
    max_diff = float(np.abs(pred_chk - Dp.pred_model.to_numpy()).max())
    pos_chk = idx.index.get_indexer(Dp.eid)
    max_diff_base = float(np.abs(XSTRONG[pos_chk] @ c_beta_strong - Dp.pred_base.to_numpy()).max())
    par = {'check_window': check, 'events': int(len(Dp)),
           'max_abs_diff_pred_model': max_diff, 'max_abs_diff_pred_base': max_diff_base}
    if not (max_diff < PARITY_TOL):
        sys.exit(f'PARITY FAILED {root} {name} (checked {check}): {par}; no model saved')

    meta = dict(root=root, window=str(name), test_start=str(s0.date()), test_end=str(e0.date()),
                features=mcols, n_train=n_train, look=look,
                strong_cols=strong_cols, phase_levels=phase_levels,
                strong_beta=[float(x) for x in beta_strong],
                ref_beta=[float(x) for x in beta_ref],
                parity=par, prereg=V3.PREREG, lgb={k: v for k, v in V.LGB.items()})
    os.makedirs(FWD, exist_ok=True)
    mp = os.path.join(FWD, f'model_t5a_{root}_{name}.txt')
    assert not os.path.islink(mp), f'refusing to write through symlink: {mp}'
    m.booster_.save_model(mp + '.tmp')
    os.replace(mp + '.tmp', mp)
    meta_p = os.path.join(FWD, f'meta_t5a_{root}_{name}.json')
    assert not os.path.islink(meta_p), f'refusing to write through symlink: {meta_p}'
    with open(meta_p + '.tmp', 'w') as fh:
        json.dump(meta, fh, indent=1, default=str)
    os.replace(meta_p + '.tmp', meta_p)
    print(json.dumps({k: meta[k] for k in ('root', 'window', 'test_start', 'n_train', 'look', 'parity')}, default=str))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', choices=['NQ', 'ES'])
    ap.add_argument('--window')
    a = ap.parse_args()
    for r in ([a.root] if a.root else ['NQ', 'ES']):
        build(r, a.window)
