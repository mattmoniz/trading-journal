"""Row 258 / C5 DESCRIPTIVE, placebo extension of look 801 (size_skip_b0_descriptive.py): 80 more random-skip seeds per arm
(1020..1099; look 801 used 1000..1019) so the real skip rule's rank among random equal-size skips is read on 100, not 20.
Same arms, same population, same live-parity B0 replay (setup_size_forecast.run_b0_replay); 0 counted tests."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import setup_size_forecast as S
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(ROOT, 'scratch/stat_model/next_tests/size_skip_b0_placebo_ext.json')
prev = json.load(open(os.path.join(ROOT, 'scratch/stat_model/next_tests/size_skip_b0_descriptive.json')))
lk = dict(family='setup_size_forecast_20261202', dataWindow='2026-07-09..2026-11-30 (row 241 window; 0-test descriptive)', kind='EXPLORE',
          tests=0, label='C5 descriptive: placebo extension of look 801 to 100 random-skip seeds per arm',
          script='scripts/stat_model/next_tests/size_skip_b0_placebo_ext.py', prereg='docs/SIZE_FORECAST_RISK_PREREG_20261203.md')
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
if r.returncode != 0: sys.exit(r.stderr[-300:])
look = json.loads(r.stdout.strip().splitlines()[-1])['id']
m, meta, f_raw, all_days = S.load_population_and_forecasts()
def summ(res, fires, days):
    s = S._b0_book_summary(res, fires, days)
    daily = pd.Series(res['eff_pnl']).groupby(fires['eff_session_date'].astype(str)).sum().reindex(days, fill_value=0.0)
    return dict(total_pnl=float(s['total_pnl']), max_drawdown=float(s['max_drawdown']), daily_sd=float(daily.std()), trades=int(s['trades']))
arms = {'SKIP_TOP3': m[(m.pct_hour >= 2 / 3) & (m.age_min <= 60)].id.tolist(), 'SKIP_TOP2': m[m.pct_hour >= 0.5].id.tolist()}
scored = m[m.scored].id.to_numpy()
out = dict(look_id=look, extends_look=prev['look_id'], arms={})
for name, ids in arms.items():
    real = prev['arms'][name]
    assert real['n_skipped_candidates'] == len(ids), (name, real['n_skipped_candidates'], len(ids))
    plac = []
    for seed in range(1020, 1100):
        rid = np.random.default_rng(seed).choice(scored, size=len(ids), replace=False).tolist()
        pr, pf, pd_ = S.run_b0_replay(rid); plac.append(summ(pr, pf, pd_))
    P = pd.DataFrame(plac)
    P.to_csv(OUT.replace('.json', f'_{name}.csv'), index=False)
    out['arms'][name] = dict(
        n_new_seeds=len(P), real=dict(daily_sd=real['daily_sd'], max_drawdown=real['max_drawdown'], total_pnl=real['total_pnl']),
        new_placebo_median={k: round(float(P[k].median()), 2) for k in ('daily_sd', 'max_drawdown', 'total_pnl', 'trades')},
        new_share_lower_daily_sd=round(float((P.daily_sd < real['daily_sd']).mean()), 3),
        new_share_lower_max_dd=round(float((P.max_drawdown < real['max_drawdown']).mean()), 3),
        new_share_higher_total=round(float((P.total_pnl > real['total_pnl']).mean()), 3))
json.dump(out, open(OUT, 'w'), indent=1)
print(json.dumps(out, indent=1))
