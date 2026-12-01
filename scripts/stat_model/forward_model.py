"""Statistical Edge Model v2 forward shadow, step 1: save the model the walk-forward uses for the current test window (prereg Revision 1 MF6:
retrained each Dec 14). For a forward date D the model is the fold whose test window contains D: trained on every NQ Globex label that ended before
that window, with the same code path as train_v2.run_folds (purge, one-session embargo, 400 trees, uniqueness weights).
PARITY: the saved model's predictions on that window's already-scored events must equal scratch/stat_model/v2_preds_NQ_describe.parquet.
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


def main():
    ev, F = V.load('NQ')
    cols = json.load(open(V.feature_list_path('NQ')))['columns']
    adr_c = V.adr_cost(ev)
    L = V.load_labels('NQ', ev, adr_c, V.POINT_USD['NQ'])
    Lw = L[L.band == 'STRESS'].assign(session='GLOBEX', w_adr=V.W, h_min=120).reset_index(drop=True)
    uw = V.T1.uniqueness(Lw)
    wts = {sd: pd.Series(uw[(Lw.side == sd).to_numpy()], index=Lw.eid[Lw.side == sd].to_numpy()) for sd in (1, -1)}
    name, s0, e0 = window_for(pd.Timestamp.now(tz='America/New_York').tz_localize(None).normalize())
    models = train_window(name, s0, F, L, cols, wts)
    os.makedirs(OUT, exist_ok=True)
    for sd, tag in ((1, 'long'), (-1, 'short')):
        models[sd].booster_.save_model(os.path.join(OUT, f'model_{name}_{tag}.txt'))
    D = pd.read_parquet(os.path.join(V.SM, 'v2_preds_NQ_describe.parquet'))
    D = D[D.fold == name]
    X = F.set_index('eid').loc[D.eid, cols]
    pl, ps = models[1].predict(X), models[-1].predict(X)
    diff = float(max(np.abs(pl - D.pred_long.to_numpy()).max(), np.abs(ps - D.pred_short.to_numpy()).max())) if len(D) else float('nan')
    meta = {'window': name, 'test_start': str(s0.date()), 'test_end': str(e0.date()), 'trained_through_embargo': True, 'features': cols,
            'parity_events': int(len(D)), 'parity_max_abs_diff': diff, 'adr_cost': adr_c, 'lgb': {k: v for k, v in V.LGB.items()}}
    json.dump(meta, open(os.path.join(OUT, f'meta_{name}.json'), 'w'), indent=1, default=str)
    print(json.dumps({k: meta[k] for k in ('window', 'test_start', 'test_end', 'parity_events', 'parity_max_abs_diff')}))
    if not (diff < 1e-9):
        sys.exit('PARITY FAILED: the saved model does not reproduce the walk-forward predictions')


if __name__ == '__main__':
    main()
