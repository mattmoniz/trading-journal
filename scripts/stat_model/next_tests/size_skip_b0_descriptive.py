"""Row 258 / C5 DESCRIPTIVE (0 counted tests, logged look in row 241's family; window already read by look 767): what does the combined
live-parity B0 replay (row 241's run_b0_replay hook: UA / J146 + the live L1 gate) do if fires with a BIG same-hour T5A forecast are
skipped? Compared with skipping a RANDOM equal-size set of the same fires (20 seeds), because skipping any fires lowers swings.
Arms: SKIP_TOP3 (pct_hour >= 2/3 and forecast age <= 60 min), SKIP_TOP2 (pct_hour >= 0.5, row 241's BIG)."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import setup_size_forecast as S
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
lk = dict(family='setup_size_forecast_20261202', dataWindow='2026-07-09..2026-11-30 (row 241 window, read by look 767; 0-test descriptive)', kind='EXPLORE',
          tests=0, label='C5 descriptive: B0 replay skipping BIG same-hour-forecast fires vs random-skip placebo', script='scripts/stat_model/next_tests/size_skip_b0_descriptive.py',
          prereg='docs/SIZE_FORECAST_RISK_PREREG_20261203.md')
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
if r.returncode != 0: sys.exit(r.stderr[-300:])
look = json.loads(r.stdout.strip().splitlines()[-1])['id']
m, meta, f_raw, all_days = S.load_population_and_forecasts()
def summ(res, fires, days):
    s = S._b0_book_summary(res, fires, days)
    daily = pd.Series(res['eff_pnl']).groupby(fires['eff_session_date'].astype(str)).sum().reindex(days, fill_value=0.0)
    s['daily_sd'] = round(float(daily.std()), 2); s['daily_mean'] = round(float(daily.mean()), 2)
    s.pop('reason_counts', None); s.pop('ci95_total', None)
    return s
base_res, fires, days = S.run_b0_replay([])
out = dict(look_id=look, base=summ(base_res, fires, days), arms={})
arms = {'SKIP_TOP3': m[(m.pct_hour >= 2 / 3) & (m.age_min <= 60)].id.tolist(), 'SKIP_TOP2': m[m.pct_hour >= 0.5].id.tolist()}
scored = m[m.scored].id.to_numpy()
for name, ids in arms.items():
    res, f2, d2 = S.run_b0_replay(ids)
    real = summ(res, f2, d2); real['n_skipped_candidates'] = len(ids)
    plac = []
    for seed in range(20):
        rid = np.random.default_rng(1000 + seed).choice(scored, size=len(ids), replace=False).tolist()
        pr, pf, pd_ = S.run_b0_replay(rid); plac.append(summ(pr, pf, pd_))
    P = pd.DataFrame(plac)
    real['placebo_median'] = {k: round(float(P[k].median()), 2) for k in ('total_pnl', 'trades', 'max_drawdown', 'worst_day', 'daily_sd', 'daily_mean')}
    real['placebo_share_with_lower_daily_sd'] = round(float((P.daily_sd < real['daily_sd']).mean()), 3)
    real['placebo_share_with_lower_max_dd'] = round(float((P.max_drawdown < real['max_drawdown']).mean()), 3)
    real['placebo_share_with_higher_total'] = round(float((P.total_pnl > real['total_pnl']).mean()), 3)
    out['arms'][name] = real
json.dump(out, open(os.path.join(ROOT, 'scratch/stat_model/next_tests/size_skip_b0_descriptive.json'), 'w'), indent=1, default=float)
print(json.dumps(out, indent=1, default=float))
