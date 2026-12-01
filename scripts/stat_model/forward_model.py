"""Statistical Edge Model v2 forward shadow, step 1: save the model the walk-forward uses for the current test window (prereg Revision 1 MF6:
retrained each Dec 14). For a forward date D the model is the fold whose test window contains D: trained on every NQ Globex label that ended before
that window, with the same code path as train_v2.run_folds (purge, one-session embargo, 400 trees, uniqueness weights).
PARITY: the saved model's predictions on that window's already-scored events must equal scratch/stat_model/v2_preds_NQ_describe.parquet.
Opus final review 2026-12-01 S1: (a) a new window (Dec 14) has no walk-forward events, so parity is checked by retraining the LATEST window that has
them with the same code and data (it must reproduce those predictions) before the new window is trained; (b) model files are written to temporary
names and renamed only after parity passes; parity uses events before PARITY_END (later rows were rebuilt with late ZN / VX / VIX data, S4).
Parity is a TOLERANCE check, not equality: the 12-01 02:13 re-ingest changed avg_trade_size_15_rel on ~22 of 39,970 training rows, boosting
diverges from tree ~90 on, and the retrained 2026 window reproduces the walk-forward s at corr 0.987 / same side on 94.4% (exact on the 22:31
inputs: max diff 0.0 on 5,548). A code-path error (feature order, wrong labels or window) breaks this far more; pass = corr >= PARITY_CORR and
side agreement >= PARITY_SIDE, and the exact max difference is always reported.
Known limit (S1c): load() caps training at train_v2.FREEZE, so the 2027 window trains through 2026-11-27 and a 2028 retrain would add nothing until
labels_v2 is extended past FREEZE (OPEN_THREADS, due before 2027-12-14).
Writes scratch/stat_model/forward/model_<window>_{long,short}.txt + meta.json. Usage: scratch/.venv/bin/python scripts/stat_model/forward_model.py"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import train_v2 as V  # noqa: E402

OUT = os.path.join(V.SM, 'forward')
PARITY_END = pd.Timestamp('2026-11-20')
PARITY_CORR, PARITY_SIDE = 0.95, 0.85


def window_for(d):
    y = d.year if (d.month, d.day) >= (12, 14) else d.year - 1
    return f'{y + 1}', pd.Timestamp(f'{y}-12-14'), pd.Timestamp(f'{y + 1}-12-13')


def train_window(name, s0, F, L, cols, wts):
    import lightgbm as lgb
    sessions = np.array(sorted(F.trade_date.unique()))
    i_s = int(np.searchsorted(sessions, np.datetime64(s0), side='left'))
    emb = sessions[i_s - 1]
    s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
    lab = {sd: L[(L.band == 'STRESS') & (L.side == sd)].set_index('eid') for sd in (1, -1)}
    models = {}
    for sd in (1, -1):
        ok = F.eid.isin(lab[sd].index).to_numpy() & (F.trade_date < emb).to_numpy()
        ok &= lab[sd].reindex(F.eid).t_exit_us.to_numpy() < s_us
        models[sd] = lgb.LGBMRegressor(**V.LGB).fit(F.loc[ok, cols], lab[sd].reindex(F.eid[ok]).R_gross.to_numpy(),
                                                     sample_weight=wts[sd].reindex(F.eid[ok]).to_numpy())
    return models


def parity(name, models, F, cols):
    D = pd.read_parquet(os.path.join(V.SM, 'v2_preds_NQ_describe.parquet'))
    D = D[(D.fold == name) & (D.trade_date < PARITY_END)]
    if not len(D):
        return {'events': 0}
    X = F.set_index('eid').loc[D.eid, cols]
    pl, ps = models[1].predict(X), models[-1].predict(X)
    s = (pl - ps) / 2.0
    return {'events': int(len(D)), 'max_abs_diff': float(max(np.abs(pl - D.pred_long.to_numpy()).max(), np.abs(ps - D.pred_short.to_numpy()).max())),
            's_corr': float(np.corrcoef(s, D.s.to_numpy())[0, 1]), 'side_agree': float((np.sign(s) == np.sign(D.s.to_numpy())).mean())}


def main():
    ev, F = V.load('NQ')
    P = pd.read_parquet(os.path.join(V.SM, 'v2_preds_NQ_describe.parquet'))
    bad = (ev.decision_ts.reindex(P.eid).to_numpy() != P.decision_ts.to_numpy()).sum()          # S3: eids still point at the same events
    if bad:
        sys.exit(f'EID DRIFT: {bad} walk-forward events no longer match events_NQ by eid; labels and tick features would misalign')
    cols = json.load(open(V.feature_list_path('NQ')))['columns']
    adr_c = V.adr_cost(ev)
    L = V.load_labels('NQ', ev, adr_c, V.POINT_USD['NQ'])
    Lw = L[L.band == 'STRESS'].assign(session='GLOBEX', w_adr=V.W, h_min=120).reset_index(drop=True)
    uw = V.T1.uniqueness(Lw)
    wts = {sd: pd.Series(uw[(Lw.side == sd).to_numpy()], index=Lw.eid[Lw.side == sd].to_numpy()) for sd in (1, -1)}
    name, s0, e0 = window_for(pd.Timestamp.now(tz='America/New_York').tz_localize(None).normalize())
    check = name if (P.fold == name).any() else str(P.fold.astype(int).max())
    cm = train_window(*window_for(pd.Timestamp(f'{int(check) - 1}-12-14'))[:2], F, L, cols, wts) if check != name else None
    models = train_window(name, s0, F, L, cols, wts)
    par = parity(check, models if check == name else cm, F, cols)
    meta = {'window': name, 'test_start': str(s0.date()), 'test_end': str(e0.date()), 'trained_through_embargo': True, 'features': cols,
            'parity_window': check, 'parity': par, 'parity_end': str(PARITY_END.date()), 'parity_rule': f's corr >= {PARITY_CORR}, side >= {PARITY_SIDE}',
            'adr_cost': adr_c, 'lgb': {k: v for k, v in V.LGB.items()}}
    print(json.dumps({k: meta[k] for k in ('window', 'test_start', 'test_end', 'parity_window', 'parity')}))
    if not (par['events'] > 0 and par['s_corr'] >= PARITY_CORR and par['side_agree'] >= PARITY_SIDE):
        sys.exit('PARITY FAILED: the training code no longer reproduces the walk-forward predictions; no model saved')
    os.makedirs(OUT, exist_ok=True)
    for sd, tag in ((1, 'long'), (-1, 'short')):
        p = os.path.join(OUT, f'model_{name}_{tag}.txt')
        models[sd].booster_.save_model(p + '.tmp')
        os.replace(p + '.tmp', p)
    json.dump(meta, open(os.path.join(OUT, f'meta_{name}.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
