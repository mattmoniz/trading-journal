"""Row 258 / C5 forward-arm DESIGN data (0 counted tests; spent window 2026-07-09..11-30, family setup_size_forecast_20261202).
Saves per-session P&L of the live-parity B0 replay for BASE, SKIP (fresh <= 60 min AND same-hour pct >= 2/3, the frozen forward rule)
and 100 DAY-MATCHED random twins (each session: skip the same number of fires as SKIP, drawn from that session's fresh-forecast fires,
seed = 2000 + k). Uses: (1) the twin rank of SKIP's daily SD / max drawdown on 100 twins (supersedes look 801's 20 whole-window seeds;
look 802 was stopped before any output and is superseded by this look); (2) the forward arm's N_max (sessions to the e >= 80 bar)
by block-resampling these day series. Output: scratch/stat_model/next_tests/size_skip_design_series.parquet + .json.
STOPPED 2026-12-03 ~03:09 ET (look 803) before any output: day-matched twins are the wrong yardstick (they skip nearly the same fires
on the rule's big days); superseded by size_skip_design_series_v2.py (fraction-resampled twins, card engine). File re-created from the session record
after an accidental delete; the trailing summary block (twin ranks to .json) is omitted, it never ran."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import setup_size_forecast as S
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(ROOT, 'scratch/stat_model/next_tests/size_skip_design_series')
lk = dict(family='setup_size_forecast_20261202', dataWindow='2026-07-09..2026-11-30 (spent; 0-test design data)', kind='EXPLORE', tests=0,
          label='C5 forward-arm design: B0 day series BASE / SKIP / 100 day-matched random twins (supersedes stopped look 802)',
          script='scripts/stat_model/next_tests/size_skip_design_series.py', prereg='docs/SIZE_FORECAST_RISK_PREREG_20261203.md')
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
if r.returncode != 0: sys.exit(r.stderr[-300:])
look = json.loads(r.stdout.strip().splitlines()[-1])['id']
m, meta, f_raw, all_days = S.load_population_and_forecasts()
fresh = m['scored'] & (m['age_min'] <= 60)
skip = fresh & (m['pct_hour'] >= 2 / 3)
skip_ids = m.loc[skip, 'id'].tolist()
per_day_n = m[skip].groupby('sd').size()
pool = {d: g['id'].to_numpy() for d, g in m[fresh].groupby('sd')}

def daily(res, fires, days):
    return pd.Series(res['eff_pnl']).groupby(fires['eff_session_date'].astype(str)).sum().reindex(days, fill_value=0.0)

base_res, fires, days = S.run_b0_replay([])
cols = {'BASE': daily(base_res, fires, days)}
res, f2, d2 = S.run_b0_replay(skip_ids, 'GUARD_SIZE_SKIP'); cols['SKIP'] = daily(res, f2, d2)
for k in range(100):
    rng = np.random.default_rng(2000 + k); ids = []
    for d, n in per_day_n.items():
        ids += rng.choice(pool[d], size=int(n), replace=False).tolist()
    res, f2, d2 = S.run_b0_replay(ids, 'GUARD_SIZE_SKIP_TWIN'); cols[f'TWIN_{k:03d}'] = daily(res, f2, d2)
D = pd.DataFrame(cols); D.index.name = 'session'
D.to_parquet(OUT + '.parquet')
