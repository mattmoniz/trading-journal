"""T2 A-LITE (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md, register row 230): v2 firing only on its strongest 5% / 10% of scores.
Reuses train_v2 end to end (hr-022): the same load, frozen feature list, labels, uniqueness weights, walk-forward folds, LightGBM settings and fire()
rule. The ONLY change: train_v2.rolling_threshold is wrapped so each fold's scores also carry thresholds at FIRE_RATE 0.05 / 0.10 (and 0.15 =
v2 itself, kept as a parity arm against the saved v2 trades). One position at a time, STRESS / REALISTIC fills, hour-matched random baseline.
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t2_alite.py --root ES|NQ [--dry]  (--dry: data structure only, reads no label)"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402
import train_v2 as V  # noqa: E402

RATES = (0.05, 0.10, 0.15)


def patched_threshold(Q, sessions):
    keep = V.FIRE_RATE
    try:
        for r in RATES:
            V.FIRE_RATE = r
            Q[f'thr_{int(round(r * 100)):02d}'] = V._orig_rolling_threshold(Q, sessions)
    finally:
        V.FIRE_RATE = keep
    return Q['thr_15']


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True, choices=['ES', 'NQ']); ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    V._orig_rolling_threshold = V.rolling_threshold
    V.rolling_threshold = patched_threshold
    ev, F = V.load(a.root)
    cols = [c for c in F.columns if c not in V.EXCLUDE]
    frozen = json.load(open(V.feature_list_path(a.root)))['columns']
    if frozen != cols:
        sys.exit(f'v2 feature columns differ from the frozen list: {sorted(set(cols) ^ set(frozen))}')
    fl = V.folds()
    window = f'{fl[0][1].date()}..{fl[-1][2].date()} {a.root} Globex out-of-sample'
    print(a.root, 'events', len(F), 'features', len(cols), 'folds', [f[0] for f in fl])
    if a.dry:
        return                                                  # structure only: no label is read on --dry
    look = C.log_look('T2', f'A-lite {a.root} (descriptive, OUT of the Holm family, Amendment 1 M5): v2 at FIRE_RATE 0.05 / 0.10, 0.15 parity arm', window, tests=0)
    adr_c = V.adr_cost(ev)
    L = V.load_labels(a.root, ev, adr_c, V.POINT_USD[a.root])
    Lw = L[L.band == 'STRESS'].assign(session='GLOBEX', w_adr=V.W, h_min=120).reset_index(drop=True)
    uw = V.T1.uniqueness(Lw)
    wts = {s: pd.Series(uw[(Lw.side == s).to_numpy()], index=Lw.eid[Lw.side == s].to_numpy()) for s in (1, -1)}
    P, _ = V.run_folds(F, L, cols, wts)                       # trains on labels (as v2 does); no outcome summary is read before the look
    os.makedirs(C.OUT, exist_ok=True)
    P.to_parquet(os.path.join(C.OUT, f't2_preds_{a.root}.parquet'), index=False)
    saved = pd.read_parquet(os.path.join(C.SM, 'v2_preds_ES_skill.parquet' if a.root == 'ES' else 'v2_preds_NQ_describe.parquet'))
    m = P.merge(saved[['eid', 's', 'thr']], on='eid', suffixes=('', '_v2'))
    par = dict(events=len(P), matched=len(m), s_corr=float(np.corrcoef(m.s, m.s_v2)[0, 1]), s_max_abs_diff=float((m.s - m.s_v2).abs().max()),
               side_agree=float((np.sign(m.s) == np.sign(m.s_v2)).mean()), crossings={r: int((P.s.abs() >= P[f'thr_{int(round(r * 100)):02d}']).sum()) for r in RATES})
    print('parity vs saved v2 preds:', json.dumps(par, default=float))
    tol = (0.99, 0.95) if a.root == 'ES' else (0.95, 0.85)     # NQ: v2's documented retrain tolerance (the 12-01 02:13 re-ingest moved ~22 NQ rows)
    par['gate'] = tol
    if not (par['s_corr'] >= tol[0] and par['side_agree'] >= tol[1] and par['matched'] >= 0.99 * par['events']):   # Amendment 1 M5 parity gate
        json.dump(dict(look=look, root=a.root, parity=par, halted='parity gate failed: no trade computed'), open(os.path.join(C.OUT, f't2_alite_{a.root}.json'), 'w'), indent=1, default=float)
        sys.exit('T2 HALT: retrained v2 does not reproduce the saved v2 scores (corr >= 0.99, side >= 0.95)')
    res = dict(look=look, root=a.root, window=window, parity=par)
    for r in RATES:
        tag = f'{int(round(r * 100)):02d}'
        T = V.add_baselines(V.fire(P.assign(thr=P[f'thr_{tag}']), L), L, F)
        T.to_parquet(os.path.join(C.OUT, f't2_trades_{a.root}_{tag}.parquet'), index=False)
        crossings_by_fold = {str(k): float((g.s.abs() >= g[f'thr_{tag}']).mean()) for k, g in P.groupby('fold')}
        res[f'rate_{tag}'] = dict(summary=V.summary(T, P.trade_date.nunique()),
                                  stress=C.mean_ci(T.R_STRESS, T.trade_date), realistic=C.mean_ci(T.R_REALISTIC, T.trade_date),
                                  vs_random_hour=C.mean_ci(T.R_STRESS - T.R_random_hour, T.trade_date),
                                  p_gateB_v2method=V.block_p(T, 'R_STRESS', 'R_random_hour'),
                                  halves=C.halves_cal(T, 'R_STRESS', '2023-01-01'), top5_day_share=C.top5_share(T, 'R_STRESS'),
                                  crossing_rate_by_fold=crossings_by_fold, by_year=C.by_year(T, 'R_STRESS', group_col='fold'),
                                  slices=C.slice_table(T, 'R_STRESS', F, '2019-12-14'))
        if tag != '15':
            C.write_series(f't2_{a.root}_{tag}', f'v2 {a.root} top {int(tag)}% only (T2, descriptive)', 'DESCRIPTIVE', T.trade_date,
                           T.R_STRESS * C.mnq_usd_per_R(V.W),
                           f'{a.root}: not a test (partly seen: v2 published its score deciles); the forward arm judges it')
    p = os.path.join(C.OUT, f't2_alite_{a.root}.json')
    json.dump(res, open(p, 'w'), indent=1, default=float)
    print('wrote', p, 'look', look)


if __name__ == '__main__':
    main()
