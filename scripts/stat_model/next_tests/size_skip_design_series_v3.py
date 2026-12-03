"""Row 258 / C5 forward-arm DESIGN data, v3 = BLOCK-PERMUTATION twins, imported from the forward scorer (c5_skip_forward.twin_ids;
hr-022: one implementation). v2 (look 805) was stopped: fraction-borrowed twins skipped 3x the rule in a calm week (count bias).
Older notes, v2 = FRACTION-RESAMPLED twins (v1 day-matched twins skip nearly the same fires on
the rule's big days, so they test only within-day selection). v2 twin k, session s: borrow the rule's skip FRACTION of a random OTHER
session r (fraction = rule skips / pool, outcome-free), skip Binomial(pool_s, frac_r) random pool fires of s: same clustering shape
(most sessions none, some nearly all), random days.
Original v1 notes: (0 counted tests; spent window 2026-07-09..11-30, family setup_size_forecast_20261202).
Saves per-session P&L of the live-parity B0 replay for BASE, SKIP (fresh <= 60 min AND same-hour pct >= 2/3, the frozen forward rule)
and 100 DAY-MATCHED random twins (each session: skip the same number of fires as SKIP, drawn from that session's fresh-forecast fires,
seed = 2000 + k). Uses: (1) the twin rank of SKIP's daily SD / max drawdown on 100 twins (supersedes look 801's 20 whole-window seeds;
look 802 was stopped before any output and is superseded by this look); (2) the forward arm's N_max (sessions to the e >= 80 bar)
by block-resampling these day series. Output: scratch/stat_model/next_tests/size_skip_design_series.parquet + .json."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import setup_size_forecast as S
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(ROOT, 'scratch/stat_model/next_tests/size_skip_design_series_v3')
lk = dict(family='setup_size_forecast_20261202', dataWindow='2026-07-09..2026-11-30 (spent; 0-test design data)', kind='EXPLORE', tests=0,
          label='C5 forward-arm design v3: B0 day series BASE / SKIP / 100 BLOCK-PERMUTATION twins (scorer twin_ids)',
          script='scripts/stat_model/next_tests/size_skip_design_series_v3.py', prereg='docs/SIZE_FORECAST_RISK_PREREG_20261203.md')
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
if r.returncode != 0: sys.exit(r.stderr[-300:])
look = json.loads(r.stdout.strip().splitlines()[-1])['id']
m, meta, f_raw, all_days = S.load_population_and_forecasts()
fresh = m['scored'] & (m['age_min'] <= 60) & ~m['b0_reason'].isin(['DEMOTED', 'SIM1_REFUSED', 'GUARD_EXPANSION_FADE']) & ~m['b0_reason'].astype(str).str.contains('BLIND')   # = the forward scorer's pool
skip = fresh & (m['pct_hour'] >= 2 / 3)
skip_ids = m.loc[skip, 'id'].tolist()
per_day_n = m[skip].groupby('sd').size()
pool = {d: g['id'].to_numpy() for d, g in m[fresh].groupby('sd')}

sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
import unified_account as UA                      # the B0 CARD engine (every live gate incl. SIM1_REFUSED) = the forward scorer's engine
WE = '2026-12-01'
REF = UA.load_sim1_refusals(refresh=False)
CTX = UA.build_context(WE)
days = [d for d in (str(x) for x in UA.build(WE, refusals=REF, C=CTX)[1]) if '2026-07-09' <= d <= '2026-11-30']

def book(ids, reason='GUARD_SIZE_SKIP'):
    f, _ = UA.build(WE, refusals=REF, C=CTX, extra_stand_down_ids=ids, extra_reason=reason)
    return f.groupby(f['eff_session_date'].astype(str))['pnl_unified'].sum().reindex(days, fill_value=0.0)

cols = {'BASE': book(None), 'SKIP': book(skip_ids)}
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model'))
import c5_skip_forward as F
pool_n = pd.Series({d: len(v) for d, v in pool.items()})
frac = (per_day_n.reindex(pool_n.index, fill_value=0) / pool_n).astype(float)
n_by_s = per_day_n.to_dict()
for k in range(100):
    cols[f'TWIN_{k:03d}'] = book(F.twin_ids(days, pool, n_by_s, k, seed=4000), 'GUARD_SIZE_SKIP_TWIN')
D = pd.DataFrame(cols); D.index.name = 'session'
D.to_parquet(OUT + '.parquet')

def dd(x):
    eq = np.cumsum(x); return float(np.max(np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:] - eq))
tw = [c for c in D if c.startswith('TWIN_')]
summ = {c: dict(total=round(float(D[c].sum()), 2), daily_sd=round(float(D[c].std()), 2), max_dd=round(dd(D[c].to_numpy()), 2),
                mean_abs=round(float(D[c].abs().mean()), 2)) for c in ('BASE', 'SKIP')}
T = pd.DataFrame({c: dict(total=float(D[c].sum()), daily_sd=float(D[c].std()), max_dd=dd(D[c].to_numpy()), mean_abs=float(D[c].abs().mean())) for c in tw}).T
out = dict(look_id=look, sessions=len(D), skipped_candidates=len(skip_ids), sessions_with_skips=int(len(per_day_n)), arms=summ,
           rule_frac_quantiles={str(q): round(float(frac.quantile(q)), 3) for q in (0.25, 0.5, 0.75, 0.9)}, pool_sessions=int(len(pool_n)),
           twin_median={k: round(float(T[k].median()), 2) for k in T},
           twin_share_lower_sd=round(float((T.daily_sd < summ['SKIP']['daily_sd']).mean()), 3),
           twin_share_lower_dd=round(float((T.max_dd < summ['SKIP']['max_dd']).mean()), 3),
           twin_share_lower_mean_abs=round(float((T.mean_abs < summ['SKIP']['mean_abs']).mean()), 3),
           twin_share_higher_total=round(float((T.total > summ['SKIP']['total']).mean()), 3))
json.dump(out, open(OUT + '.json', 'w'), indent=1); print(json.dumps(out, indent=1))
