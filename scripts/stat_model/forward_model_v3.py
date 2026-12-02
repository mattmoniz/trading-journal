"""Statistical Edge Model v3 forward shadow, step 1: save the model of the current walk-forward window for each root (NQ, ES), all hours
(docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md section 6 + 7 F; register row 237). NO ORDERS, ever.
For a forward date D the model is the fold whose test window contains D (Dec 14 .. Dec 13), trained exactly as train_v3 / train_v2.run_folds
(purge on label end, one-session embargo, 400 trees per side, uniqueness weights) via forward_model.train_window (hr-022).
Saved with it (meta_<root>_<window>.json): the frozen columns, the 250-session ADR cost, the rv_60 decile cuts of the training years (the
market-state firing score, 7 G) and the firing rule (scratch/stat_model/v3/fire_rule.json, written when the DRY decides it; default 'ms_z').
PARITY: where train_v3 walk-forward predictions exist for that window (NQ describe; ES only after its look), the saved model must reproduce them
(s corr >= 0.95, same side >= 0.85; forward_model's tolerance rule), else nothing is saved. Training ES reads ES labels without producing any
statistic: logged as a tests = 0 look (as T5 / T7 did).
Usage: scratch/.venv/bin/python scripts/stat_model/forward_model_v3.py [--root NQ|ES] [--window 2026]"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import train_v3 as V3  # noqa: E402
import forward_model as FM  # noqa: E402
V = V3.V

FWD = os.path.join(V3.OUT, 'forward')
PARITY_CORR, PARITY_SIDE = FM.PARITY_CORR, FM.PARITY_SIDE


def fire_rule():
    p = os.path.join(V3.OUT, 'fire_rule.json')
    return json.load(open(p))['rule'] if os.path.exists(p) else 'ms_z'


def build(root, name=None):
    # Opus J164 M2: no v3 forward model (and so no nightly ES fitting on ES labels) before the ONE ES look has been run
    if not os.path.exists(os.path.join(V3.OUT, 'v3_ES_skill_full.json')):
        sys.exit('v3 forward models are built only AFTER the ES look (scratch/stat_model/v3/v3_ES_skill_full.json missing)')
    ev, F = V3.load(root)
    cols = V3.columns(F)
    if json.load(open(V3.feature_list_path(root)))['columns'] != cols:
        sys.exit('v3 columns differ from the frozen list')
    if name is None:
        name, s0, e0 = FM.window_for(pd.Timestamp.now(tz='America/New_York').tz_localize(None).normalize())
    else:
        name, s0, e0 = FM.window_for(pd.Timestamp(f'{int(name) - 1}-12-14'))
    V3.log_look(root, f'forward model training, window {name} (fit only, no statistic)', 0)   # Opus S6: NQ fits read NQ labels too (hr-023)
    adr_c = V.adr_cost(ev)
    L = V3.load_labels(root, ev, adr_c)
    Lw = L[L.band == 'STRESS'].reset_index(drop=True)
    uw = V.T1.uniqueness(Lw)
    wts = {sd: pd.Series(uw[(Lw.side == sd).to_numpy()], index=Lw.eid[Lw.side == sd].to_numpy()) for sd in (1, -1)}
    models = FM.train_window(name, s0, F, L, cols, wts)
    par = {'events': 0, 'note': 'no walk-forward predictions for this window/root yet'}
    pp = os.path.join(V3.OUT, f'v3_preds_{root}_{"describe" if root == "NQ" else "skill"}_full.parquet')
    if os.path.exists(pp):
        P = pd.read_parquet(pp)
        check = name if (P.fold.astype(str) == str(name)).any() else str(P.fold.astype(int).max())
        D = P[P.fold.astype(str) == str(check)]
        if not len(D):                                                         # Opus S6: fail closed, never save an unchecked model
            sys.exit(f'PARITY NOT CHECKED {root} {name}: {pp} exists but has no rows for fold {check}; no model saved')
        if len(D):
            cm = models if check == name else FM.train_window(*FM.window_for(pd.Timestamp(f'{int(check) - 1}-12-14'))[:2], F, L, cols, wts)
            X = F.set_index('eid').loc[D.eid, cols]
            pl, ps = cm[1].predict(X), cm[-1].predict(X)
            s = (pl - ps) / 2.0
            ref = D.s_raw.to_numpy() if 's_raw' in D.columns else D.s.to_numpy()
            par = {'check_window': check, 'events': int(len(D)),
                   's_corr': float(np.corrcoef(s, ref)[0, 1]),
                   'side_agree': float((np.sign(s) == np.sign(ref)).mean()),
                   'max_abs_diff_s_raw': float(np.abs(s - ref).max())}
            if 'pred_long' in D.columns and 'pred_short' in D.columns:
                par['max_abs_diff_pred_long'] = float(np.abs(pl - D.pred_long.to_numpy()).max())
                par['max_abs_diff_pred_short'] = float(np.abs(ps - D.pred_short.to_numpy()).max())
            if not (par['s_corr'] >= PARITY_CORR and par['side_agree'] >= PARITY_SIDE):
                sys.exit(f'PARITY FAILED {root} {name} (checked {check}): {par}; no model saved')
    rv_train = F[F.trade_date < s0].rv_60.to_numpy(float)
    meta = dict(root=root, window=name, test_start=str(s0.date()), test_end=str(e0.date()), features=cols, adr_cost=adr_c,
                rv_cuts=[float(x) for x in np.nanquantile(rv_train, np.linspace(0.1, 0.9, 9))], fire_rule=fire_rule(), parity=par,
                prereg=V3.PREREG, lgb={k: v for k, v in V.LGB.items()})
    os.makedirs(FWD, exist_ok=True)
    for sd, tag in ((1, 'long'), (-1, 'short')):
        p = os.path.join(FWD, f'model_{root}_{name}_{tag}.txt')
        assert not os.path.islink(p), f'refusing to write through symlink: {p}'
        models[sd].booster_.save_model(p + '.tmp')
        os.replace(p + '.tmp', p)
    meta_p = os.path.join(FWD, f'meta_{root}_{name}.json')
    assert not os.path.islink(meta_p), f'refusing to write through symlink: {meta_p}'
    json.dump(meta, open(meta_p, 'w'), indent=1, default=str)
    print(json.dumps({k: meta[k] for k in ('root', 'window', 'test_start', 'fire_rule', 'parity')}, default=str))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--root', choices=['NQ', 'ES']); ap.add_argument('--window'); a = ap.parse_args()
    for r in ([a.root] if a.root else ['NQ', 'ES']):
        build(r, a.window)
