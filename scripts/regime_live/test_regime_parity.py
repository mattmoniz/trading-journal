#!/usr/bin/env python3
"""Parity (hr-040 / hr-022): the live regime sidecar must give the SAME va_ib regime as the research tagging
(setup_capture_arming.tag_fires_causal) on historical fires. Run with scratch/.venv python (needs pyarrow):
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/regime_live/test_regime_parity.py [N]"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
sys.path.insert(0, HERE)
import setup_capture_arming as SCA  # noqa: E402
import setup_capture_landing as SCL  # noqa: E402
import regime_sidecar as SC  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
fp = SCL.SD.resolve_data_path('scratch/fire_sim/fires.parquet')
f = pd.read_parquet(fp, columns=['id', 'fired_at', 'session_date', 'session', 'is_long', 'bet_class'])
f = f[(f['session_date'] >= '2026-10-01') & (f['session_date'] <= '2026-11-25') & f['bet_class'].isin(['VALUE_FADE', 'GLOBEX_LEVEL'])]
rng = np.random.default_rng(20261127)
parts = [g.sample(min(len(g), N // 2), random_state=int(rng.integers(1e9))) for _, g in f.groupby('session')]
s = pd.concat(parts).reset_index(drop=True)
s['eff_session_date'] = s['session_date'].astype(str)
s['fired_ts'] = s['fired_at']
ctx = SCL.load_causal_tables(forward_cutoff=SCL.FORWARD_CUTOFF)
day_scores = pd.DataFrame({'eff_session_date': s['eff_session_date'].unique(), 't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
tagged = SCA.tag_fires_causal(s, ctx, day_scores)
conn = SC._connect()
bad = 0
try:
    for r in tagged.itertuples():
        live = SC.regime_at(conn, str(r.fired_at), 'RTH' if r.session == 'RTH' else 'GLOBEX')
        if live['regime'] != r.va_ib_regime or live['sub'] != r.va_ib_sub:
            bad += 1
            print(f'MISMATCH id={r.id} {r.fired_at} {r.session}: research {r.va_ib_regime}/{r.va_ib_sub} vs live {live["regime"]}/{live["sub"]}')
finally:
    conn.close()
n_exp = int((tagged['va_ib_regime'] == 'EXPANSION').sum())
print(f'parity: {len(tagged) - bad}/{len(tagged)} match ({n_exp} EXPANSION, {len(tagged) - n_exp} other)')
sys.exit(1 if bad else 0)
