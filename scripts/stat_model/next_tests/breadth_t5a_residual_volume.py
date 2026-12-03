"""EXPLORE follow-up to looks 792 / 793 (0 counted tests, logged): ABVDIFF-NQ is NOT advance-decline (Sierra: volume at ask or higher minus
volume at bid or lower across NASDAQ-100 stocks; NISS is the advance-decline). Does its 15-minute |change| effect on the T5A residual survive
NQ's OWN 15-minute volume and NQ's own 15-minute |ask - bid volume| (aggressive flow), both causal, ranked vs the prior 20 sessions?"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import breadth_t5a_residual as B
ROOT = B.ROOT
lk = dict(family='breadth_t5a_residual_explore_20261202', dataWindow=f'{B.START}..{B.END} RTH (controls v3: NQ volume + NQ aggressive flow)',
          kind='EXPLORE', tests=0, label='Look 792 follow-up: ABVDIFF effect vs NQ own 15m volume and |ask-bid volume|',
          script='scripts/stat_model/next_tests/breadth_t5a_residual_volume.py', prereg='(explore)')
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
if r.returncode != 0: sys.exit(r.stderr[-300:])
print('look', json.loads(r.stdout.strip().splitlines()[-1])['id'])
p = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/v3/t5a_preds_NQ.parquet'))
ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'))
d = p.join(ev[['decision_ts', 'session', 'contract']].rename(columns={'session': 'evs'}), on='eid')
d = d[(d.evs == 'RTH') & (d.trade_date >= B.START) & (d.trade_date <= B.END)].copy().sort_values('decision_ts')
d['res'] = d.y - d.pred_model
t = pd.DatetimeIndex(d.decision_ts)
abv = B.load_scid('ABVDIFF-NQ', pd.Timestamp(B.START, tz='UTC') - pd.Timedelta(days=2))
a_now, a_ts = B.asof(abv, t); a_prev, p_ts = B.asof(abv, t - pd.Timedelta(minutes=15))
etd = t.tz_convert('America/New_York').date
same = (pd.DatetimeIndex(a_ts).tz_localize('UTC').tz_convert('America/New_York').date == etd) & (pd.DatetimeIndex(p_ts).tz_localize('UTC').tz_convert('America/New_York').date == etd)
d['ABV'] = np.where(same, np.abs(a_now - a_prev), np.nan)
bars = pd.concat([pd.read_parquet(os.path.join(ROOT, f'scratch/stat_model/bars_1m/{c}.parquet')) for c in ('NQU26', 'NQZ26')])
vol, agg = [], []
for c, g in d.groupby('contract'):
    bb = bars[bars.contract == c].sort_index() if 'contract' in bars else bars
    bb = bb[~bb.index.duplicated()]
    cv = bb.volume.cumsum(); cd = (bb.ask_volume - bb.bid_volume).cumsum()
    # bars stamped at START; last complete bar before t starts at t-1min: as-of strictly before t on the START stamp is that bar (cv-118)
    tt = pd.DatetimeIndex(g.decision_ts)
    v1, _ = B.asof(cv, tt); v0, _ = B.asof(cv, tt - pd.Timedelta(minutes=15))
    f1, _ = B.asof(cd, tt); f0, _ = B.asof(cd, tt - pd.Timedelta(minutes=15))
    vol.append(pd.Series(v1 - v0, index=g.index)); agg.append(pd.Series(np.abs(f1 - f0), index=g.index))
d['NQVOL'] = pd.concat(vol); d['NQAGG'] = pd.concat(agg)
days = sorted(d.trade_date.unique())
def rr(col):
    rk = np.full(len(d), np.nan); vals = d[col].values; td = d.trade_date.values
    for i, day in enumerate(days):
        if i < 20: continue
        ref = vals[np.isin(td, days[i-20:i])]; ref = ref[np.isfinite(ref)]
        if len(ref) < 50: continue
        m = td == day; rk[m] = np.searchsorted(np.sort(ref), vals[m]) / len(ref)
    return rk
for c in ('ABV', 'NQVOL', 'NQAGG'): d['r' + c] = rr(c)
ok = d[np.isfinite(d.rABV) & np.isfinite(d.rNQVOL) & np.isfinite(d.rNQAGG)].copy()
print('n', len(ok), '| rank corr ABV~NQ volume', round(ok.rABV.corr(ok.rNQVOL, method='spearman'), 3), '| ABV~NQ aggressive flow', round(ok.rABV.corr(ok.rNQAGG, method='spearman'), 3))
X = np.column_stack([np.ones(len(ok)), ok.rABV - .5, ok.rNQVOL - .5, ok.rNQAGG - .5])
beta = np.linalg.lstsq(X, ok.res.values, rcond=None)[0]
ud = np.array(days[20:]); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in ok.trade_date])
rng = np.random.default_rng(11); bs = []
for _ in range(2000):
    st = rng.integers(0, len(ud) - 4, size=int(np.ceil(len(ud) / 5)))
    sel = np.concatenate([np.arange(s, s + 5) for s in st])[:len(ud)]
    w = np.sqrt(np.bincount(sel, minlength=len(ud))[di].astype(float))
    bs.append(np.linalg.lstsq(X * w[:, None], ok.res.values * w, rcond=None)[0])
bs = np.array(bs)
for j, nm in enumerate(['ABVDIFF speed', 'NQ own volume', 'NQ own aggressive flow'], start=1):
    print(f'  {nm:24s} coef {beta[j]:+.4f}  95% CI [{np.percentile(bs[:, j], 2.5):+.4f}, {np.percentile(bs[:, j], 97.5):+.4f}]')
for lab, m in (('NQ volume low tercile', ok.rNQVOL <= 1/3), ('mid', (ok.rNQVOL > 1/3) & (ok.rNQVOL < 2/3)), ('high', ok.rNQVOL >= 2/3)):
    s = ok[m]; print(f'  within {lab:22s} ABVDIFF top-minus-bottom: {s[s.rABV >= 2/3].res.mean() - s[s.rABV <= 1/3].res.mean():+.3f} (n {int((s.rABV>=2/3).sum())}/{int((s.rABV<=1/3).sum())})')
