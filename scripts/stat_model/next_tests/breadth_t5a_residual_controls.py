"""EXPLORE follow-up to look 792 (same window, 0 counted tests, logged): does the ABV residual effect survive controlling for NQ's
own |15-minute move| at the decision time (causal, bars strictly before the decision), and does it hold in both chronological halves?"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import breadth_t5a_residual as B

ROOT = B.ROOT
lk = dict(family='breadth_t5a_residual_explore_20261202', dataWindow=f'{B.START}..{B.END} RTH (controls v2: + within-hour)', kind='EXPLORE', tests=0,
          label='Look 792 follow-up: ABV effect vs NQ own 15m move, chronological halves', script='scripts/stat_model/next_tests/breadth_t5a_residual_controls.py',
          prereg='(explore)')
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
if r.returncode != 0:
    sys.exit(r.stderr[-300:])
print('look', json.loads(r.stdout.strip().splitlines()[-1])['id'])
p = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/v3/t5a_preds_NQ.parquet'))
ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'))
d = p.join(ev[['decision_ts', 'session', 'adr20']].rename(columns={'session': 'evs'}), on='eid')
d = d[(d.evs == 'RTH') & (d.trade_date >= B.START) & (d.trade_date <= B.END)].copy().sort_values('decision_ts')
d['res'] = d.y - d.pred_model
t = pd.DatetimeIndex(d.decision_ts)
abv = B.load_scid('ABVDIFF-NQ', pd.Timestamp(B.START, tz='UTC') - pd.Timedelta(days=2))
a_now, a_ts = B.asof(abv, t); a_prev, p_ts = B.asof(abv, t - pd.Timedelta(minutes=15))
etd = t.tz_convert('America/New_York').date
same = (pd.DatetimeIndex(a_ts).tz_localize('UTC').tz_convert('America/New_York').date == etd) & \
       (pd.DatetimeIndex(p_ts).tz_localize('UTC').tz_convert('America/New_York').date == etd)
d['ABV'] = np.where(same, np.abs(a_now - a_prev), np.nan)
bars = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/bars_1m/NQZ26.parquet'))
bars = pd.concat([bars, pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/bars_1m/NQU26.parquet'))]).sort_index()
bars = bars[~bars.index.duplicated()]
cl = bars['close']
# bar stamped at START: the last complete bar before decision t is the one starting at t-1min (cv-118)
c_now, _ = B.asof(cl, t - pd.Timedelta(minutes=0))
c_prev, _ = B.asof(cl, t - pd.Timedelta(minutes=15))
d['MOVE15'] = np.abs(np.log(c_now / c_prev)) / (d.adr20.values / c_now)
days = sorted(d.trade_date.unique())
def rolling_rank(col):
    rk = np.full(len(d), np.nan); vals = d[col].values; td = d.trade_date.values
    for i, day in enumerate(days):
        if i < 20: continue
        ref = vals[np.isin(td, days[i-20:i])]; ref = ref[np.isfinite(ref)]
        if len(ref) < 50: continue
        m = td == day; rk[m] = np.searchsorted(np.sort(ref), vals[m]) / len(ref)
    return rk
d['rA'], d['rM'] = rolling_rank('ABV'), rolling_rank('MOVE15')
ok = d[np.isfinite(d.rA) & np.isfinite(d.rM)].copy()
print('corr(rank ABV, rank NQ 15m move) =', round(ok.rA.corr(ok.rM, method='spearman'), 3))
X = np.column_stack([np.ones(len(ok)), ok.rA - 0.5, ok.rM - 0.5])
beta = np.linalg.lstsq(X, ok.res.values, rcond=None)[0]
print('OLS res ~ rankABV + rankMOVE15: ABV coef (top vs bottom ~ 2/3 of coef) =', round(beta[1], 4), ' MOVE15 coef =', round(beta[2], 4))
# day-block bootstrap of the ABV coefficient
ud = np.array(days[20:]); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in ok.trade_date])
rng = np.random.default_rng(3); bs = []
for _ in range(2000):
    st = rng.integers(0, len(ud) - 5 + 1, size=int(np.ceil(len(ud) / 5)))
    sel = np.concatenate([np.arange(s, s + 5) for s in st])[:len(ud)]
    w = np.bincount(sel, minlength=len(ud))[di].astype(float)
    sw = np.sqrt(w)
    bs.append(np.linalg.lstsq(X * sw[:, None], ok.res.values * sw, rcond=None)[0][1])
bs = np.array(bs)
print('ABV coef 95% CI (5-day blocks):', np.round(np.percentile(bs, [2.5, 97.5]), 4), ' p(two-sided) ~', round(float(np.mean(np.abs(bs - bs.mean()) >= abs(beta[1]))), 4))
for lab, m in (('within NQ-move tercile low', ok.rM <= 1/3), ('mid', (ok.rM > 1/3) & (ok.rM < 2/3)), ('high', ok.rM >= 2/3)):
    s = ok[m]
    print(f'  {lab:28s} ABV top-minus-bottom residual: {s[s.rA >= 2/3].res.mean() - s[s.rA <= 1/3].res.mean():+.3f}  (n {int((s.rA>=2/3).sum())}/{int((s.rA<=1/3).sum())})')
half = ok.trade_date < sorted(ok.trade_date.unique())[len(ok.trade_date.unique()) // 2]
for lab, m in (('first half', half), ('second half', ~half)):
    s = ok[m]
    print(f'  {lab:28s} ABV top-minus-bottom residual: {s[s.rA >= 2/3].res.mean() - s[s.rA <= 1/3].res.mean():+.3f}')
# time-of-day check: ABV top-minus-bottom within each ET decision hour (ABV ranked within hour across the prior 20 sessions)
ok['hr'] = pd.DatetimeIndex(ok.decision_ts).tz_convert('America/New_York').hour
print('within-hour (ABV top vs bottom tercile of all-hours rank):')
diffs, ws = [], []
for h, s in ok.groupby('hr'):
    a, b = s[s.rA >= 2/3], s[s.rA <= 1/3]
    if len(a) >= 15 and len(b) >= 15:
        dd = a.res.mean() - b.res.mean(); diffs.append(dd); ws.append(min(len(a), len(b)))
        print(f'  {h:02d}:00  {dd:+.3f}  (n {len(a)}/{len(b)})')
print('  weighted mean within-hour diff:', round(float(np.average(diffs, weights=ws)), 3))
