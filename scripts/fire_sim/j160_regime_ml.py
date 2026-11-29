#!/usr/bin/env python3
"""J160 v1 (user go 2026-11-28; docs/J160_REGIME_MODEL_INPUTS_PLAN_20261127.md): does the prior session's balance / expansion
regime help the Engine B-ML day switch? Same panel, same walk-forward, same OOS rows: GBM v2 (current shadow) vs GBM v3
(v2 + regime_features.REGIME_FEATURES). Both day maps are scored on the VERIFIED live-like engine (rescore ml_day_gate),
against B0's S2 day switch, on the OOS days only. Shadow research only: no live change.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/j160_regime_ml.py --look-id N"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engine_b_ml as EB  # noqa: E402
import j146_ovn_combined_replay as J146  # noqa: E402
import rescore_challengers_verified as RS  # noqa: E402
import regime_features as RF  # noqa: E402
import setup_capture_landing as SCL  # noqa: E402
import beta_split as BS  # noqa: E402

WINDOW_END = '2026-11-25'


def main():
    if '--look-id' not in sys.argv:
        sys.exit('refusing: log the research look first (hr-023) and pass --look-id')
    look_id = int(sys.argv[sys.argv.index('--look-id') + 1])
    ctx = SCL.load_causal_tables(forward_cutoff=SCL.FORWARD_CUTOFF)
    shares = RF.rth_expansion_share_by_day({d: b for d, b in ctx['bars_by_day'].items() if d >= '2026-06-01'}, ctx['va_map'])
    moves = BS.nq_session_moves(ctx['bars_by_day'])

    fires_eb = EB.prepare_all_fires(window_end=WINDOW_END)
    sources = EB.load_macro_sources(bar_start=EB.BACKFILL_MIN, bar_end='2026-12-01')
    panel = EB.build_unit_day_panel(fires_eb, sources)
    panel3 = RF.add_prev_session_regime_features(panel, shares)
    v2_cols = list(EB.FEATURE_COLS_V2)
    oos_v2, _ = EB.run_walk_forward(panel, warmup_sessions=EB.WARMUP_SESSIONS, feature_cols=v2_cols)
    oos_v3, _ = EB.run_walk_forward(panel3, warmup_sessions=EB.WARMUP_SESSIONS, feature_cols=v2_cols + RF.REGIME_FEATURES)
    assert len(oos_v2) == len(oos_v3) and (oos_v2['unit_dir'].values == oos_v3['unit_dir'].values).all() \
        and (oos_v2['eff_session_date'].astype(str).values == oos_v3['eff_session_date'].astype(str).values).all(), 'OOS rows must match'
    oos_days = sorted(set(str(x) for x in oos_v2['eff_session_date']))

    C = J146.build_live_like_context(WINDOW_END)
    days = C['all_days']
    mask = np.array([d in set(oos_days) for d in days])

    def score(on_map):
        a = J146.run_live_like_book(C, day_gate=RS.ml_day_gate(C, on_map, oos_days))
        return pd.Series(a['eff_pnl']).groupby(C['fires']['eff_session_date'].astype(str).values).sum().reindex(days, fill_value=0.0)[mask]

    b0 = pd.Series(J146.run_live_like_book(C)['eff_pnl']).groupby(C['fires']['eff_session_date'].astype(str).values).sum().reindex(days, fill_value=0.0)[mask]
    m2 = {(r.unit_dir, str(r.eff_session_date)): bool(r.gbm_on) for r in oos_v2.itertuples()}
    m3 = {(r.unit_dir, str(r.eff_session_date)): bool(r.gbm_on) for r in oos_v3.itertuples()}
    s2, s3 = score(m2), score(m3)
    mid = int(mask.sum()) // 2

    def cmp(a, b, name):
        d = a - b
        ud = BS.up_down_split(d, moves)
        return {'compare': name, 'delta': round(float(d.sum()), 2), 'h1': round(float(d.iloc[:mid].sum()), 2), 'h2': round(float(d.iloc[mid:].sum()), 2),
                'drop_best_day': round(float(d.sum() - d.max()), 2), 'up_down': ud, 'passes_both_directions': BS.passes_both_directions(ud)}

    agree = float(np.mean([m2[k] == m3.get(k) for k in m2]))
    out = {'look_id': look_id, 'oos_days': len(oos_days), 'oos_window': f'{oos_days[0]}..{oos_days[-1]}',
           'books': {'b0_s2': round(float(b0.sum()), 2), 'gbm_v2': round(float(s2.sum()), 2), 'gbm_v3_regime': round(float(s3.sum()), 2)},
           'v3_vs_v2': cmp(s3, s2, 'GBM v3 (regime inputs) vs GBM v2'), 'v3_vs_b0': cmp(s3, b0, 'GBM v3 vs B0 S2'),
           'v2_vs_b0': cmp(s2, b0, 'GBM v2 vs B0 S2'), 'on_agreement_v2_v3': round(agree, 4),
           'prev_exp_share_days': len(shares)}
    path = os.path.abspath(os.path.join(HERE, '..', '..', 'reports', 'j160_regime_ml_2026-11-29.json'))
    json.dump(out, open(path, 'w'), indent=2, default=str)
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    main()
