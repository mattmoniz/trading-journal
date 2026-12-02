"""Row 238 (Bigger-Picture Lean) forward shadow, step 1: fit and save the LightGBM window model for each root (NQ, ES)
(docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md sections 4, 6, 8 G; family `stat_htf_direction_20261201`). NO ORDERS, ever.

For a forward date D, the model is the walk-forward fold whose test window contains D (Dec 14 .. Dec 13), trained with EXACTLY
htf_direction.walk_forward's training mask (purge on target end, one-session embargo, 1/(blocks that day) weights, LGB_HTF).
PARITY: on that fold's rows of preds_<root>.parquet, max |pred diff| < 1e-9, else exit without saving.
For a window with no walk-forward rows (2027+, after the Dec 14 retrain): accepted only if refitting the latest window that
has rows reproduces it to < 1e-9 (forward_model_v3's convention). Otherwise fail closed.
Usage: scratch/.venv/bin/python scripts/stat_model/htf_forward_model.py [--root NQ|ES] [--window 2026]"""
import argparse
import json
import os
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'next_tests'))
import common as NC  # noqa: E402
import forward_model as FM  # noqa: E402
import htf_direction as HD  # noqa: E402

FWD = os.path.join(HD.OUT, 'forward')
PARITY_TOL = 1e-9


def fit_window(B, y, t_end_us, s0, cols):
    """Fit LGB_HTF using EXACTLY htf_direction.walk_forward's training mask and day weights for fold start s0."""
    sess = np.array(sorted(B.trade_date.unique()))
    i_s = int(np.searchsorted(sess, np.datetime64(s0), side='left'))
    if i_s == 0:
        sys.exit(f'no training sessions before fold start {s0}')
    emb = sess[i_s - 1]
    s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
    w = 1.0 / B.groupby('trade_date').trade_date.transform('size').to_numpy(float)
    tr = ((B.trade_date < emb).to_numpy() & (t_end_us > 0) & (t_end_us < s_us) & np.isfinite(y))
    m = lgb.LGBMRegressor(**HD.LGB_HTF).fit(B.loc[tr, cols], y[tr], sample_weight=w[tr])
    return m, int(tr.sum())


def build(root, name=None):
    # Claude audit (J169 Q2): rebuild inputs in-process from the stitched bars so a Dec 14 retrain sees every session up to its embargo
    # (the saved blocks / targets files stop at 2026-12-01). History must equal the saved files row for row (P.row indexes stay valid).
    st = HD.FB.load_stitched(root)
    offs = HD.HTF.roll_offsets(st)
    B = HD.block_frame(st, offs, HD.block_ends(st), extra=root)
    B0 = pd.read_parquet(os.path.join(HD.OUT, f'blocks_{root}.parquet'))
    n0 = len(B0)
    assert len(B) >= n0 and (pd.DatetimeIndex(B.decision_ts[:n0]) == pd.DatetimeIndex(B0.decision_ts)).all(), 'history blocks changed'
    for c in HD.input_columns(B0):
        a, b = B[c].to_numpy(float)[:n0], B0[c].to_numpy(float)
        assert np.array_equal(np.isnan(a), np.isnan(b)) and np.nanmax(np.abs(a - b), initial=0.0) < 1e-12, f'history input {c} changed'
    cols = HD.input_columns(B)
    frozen = json.load(open(HD.FROZEN))['columns']
    if cols != frozen:
        sys.exit(f'{root} input columns differ from {HD.FROZEN}')

    if name is None:
        name, s0, e0 = FM.window_for(pd.Timestamp.now(tz=HD.ET).tz_localize(None).normalize())
    else:
        name, s0, e0 = FM.window_for(pd.Timestamp(f'{int(name) - 1}-12-14'))

    look_id = NC.log_look(
        'htf_direction',
        f'{root} forward model fit window {name} (fit only, no statistic)',
        'forward',
        tests=0,
        extra={'family': HD.FAMILY, 'prereg': HD.PREREG},
    )

    Y = HD._targets_frame(st, offs, B)                 # outcomes: built only after the look above is logged (hr-023)
    y = Y.y.to_numpy()
    te_us = Y.t_end_us.to_numpy()
    m, train_count = fit_window(B, y, te_us, s0, cols)

    pp = os.path.join(HD.OUT, f'preds_{root}.parquet')
    if not os.path.exists(pp):
        sys.exit(f'PARITY NOT CHECKED {root} {name}: {pp} missing; failing closed')
    P = pd.read_parquet(pp)
    has_fold = (P.fold.astype(str) == str(name)).any()
    check = str(name) if has_fold else str(P.fold.astype(int).max())
    D = P[P.fold.astype(str) == check]
    if not len(D):
        sys.exit(f'PARITY NOT CHECKED {root} {name}: {pp} has no rows for fold {check}; failing closed')

    if check == str(name):
        cm = m
    else:
        _, cs0, _ = FM.window_for(pd.Timestamp(f'{int(check) - 1}-12-14'))
        cm, _ = fit_window(B, y, te_us, cs0, cols)

    X_chk = B.set_index('decision_ts').loc[D.decision_ts, cols]
    pred_chk = cm.predict(X_chk)
    max_diff = float(np.abs(pred_chk - D.pred.to_numpy()).max())
    if not (np.isfinite(max_diff) and max_diff < PARITY_TOL):
        sys.exit(f'PARITY FAILED {root} {name} (checked {check}): max_abs_diff={max_diff} >= {PARITY_TOL}; no model saved')

    os.makedirs(FWD, exist_ok=True)
    model_p = os.path.join(FWD, f'model_{root}_{name}.txt')
    assert not os.path.islink(model_p), f'refusing to write through symlink: {model_p}'
    m.booster_.save_model(model_p + '.tmp')
    os.replace(model_p + '.tmp', model_p)

    meta = dict(
        root=root,
        window=name,
        test_start=str(s0.date()),
        test_end=str(e0.date()),
        features=cols,
        train_count=train_count,
        look_id=look_id,
        parity=dict(check_window=check, blocks=int(len(D)), max_abs_diff=max_diff),
        prereg=HD.PREREG,
        lgb=dict(HD.LGB_HTF),
    )
    meta_p = os.path.join(FWD, f'meta_{root}_{name}.json')
    assert not os.path.islink(meta_p), f'refusing to write through symlink: {meta_p}'
    with open(meta_p + '.tmp', 'w') as f:
        json.dump(meta, f, indent=1, default=str)
    os.replace(meta_p + '.tmp', meta_p)

    print(json.dumps({k: meta[k] for k in ('root', 'window', 'train_count', 'look_id', 'parity')}, default=str))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', choices=['NQ', 'ES'])
    ap.add_argument('--window')
    a = ap.parse_args()
    for r in ([a.root] if a.root else ['NQ', 'ES']):
        build(r, a.window)
