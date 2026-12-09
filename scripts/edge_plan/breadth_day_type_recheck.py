"""Second, independent method for row 414 (cv-020). Own loader (raw stitched NQ / RTY bars, raw breadth minute files), plain full sessions
(390 bars), own components (no ranks: each component standardised by its prior 252-session mean / sd), statsmodels OLS with HAC errors.
Same question: at 10:30 does a broad first hour say the rest of the day's size / follow-through / one-wayness beyond NQ's first hour?
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_day_type_recheck.py"""
import json, os, subprocess
import numpy as np, pandas as pd
import statsmodels.api as sm

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')); BD = os.path.join(REPO, 'scratch', 'breadth')
payload = {'family': 'breadth_day_type_20261209', 'dataWindow': '2016-10-03..2025-05-16 (already read by the main pass)', 'kind': 'EXPLORE', 'tests': 3, 'label': 'Row 414 second independent method',
           'script': 'scripts/edge_plan/breadth_day_type_recheck.py', 'prereg': 'docs/BREADTH_DAY_TYPE_PREREG_20261209.md', 'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True); assert r.returncode == 0, r.stderr
look = json.loads(r.stdout.strip().splitlines()[-1])['id']


def bars(root):
    st = pd.read_parquet(os.path.join(REPO, 'scratch', 'stat_model', f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume'])
    et = st.index.tz_convert('America/New_York').tz_localize(None); st = st.assign(day=et.normalize(), mm=et.hour * 60 + et.minute)
    st = st[(et >= '2016-10-03') & (et <= '2025-05-16 23:59:59') & (st.mm >= 570) & (st.mm < 960)]
    st = st[(st.groupby('day').contract.transform('nunique') == 1) & (st.groupby('day').mm.transform('size') == 390)]
    return {c: st.pivot(index='day', columns='mm', values=c) for c in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')}


N, R = bars('NQ'), bars('RTY'); days = N['close'].index
rng = N['high'].max(axis=1) - N['low'].min(axis=1); adr = rng.shift(1).rolling(20, min_periods=10).mean(); radr = (R['high'].max(axis=1) - R['low'].min(axis=1)).shift(1).rolling(20, min_periods=10).mean()
fh = list(range(570, 630)); rest = list(range(630, 960)); o, p = N['open'][570], N['close'][629]; s = np.sign(p - o)
def brd(sym, col):
    d = pd.read_parquet(os.path.join(BD, f'minutes_{sym}.parquet'), columns=['minute_et', col]); d['day'] = d.minute_et.dt.normalize(); d['mm'] = d.minute_et.dt.hour * 60 + d.minute_et.dt.minute
    return d[(d.mm >= 570) & (d.mm < 630)].pivot_table(index='day', columns='mm', values=col, aggfunc='first').reindex(days)
tk, ad, tr = brd('TICK-NYSE', 'mean'), brd('NISS-NASDAQ', 'last'), brd('TRIN-NYSE', 'last')
X = pd.DataFrame(index=days)
X['tick'] = (np.sign(tk).mul(s, axis=0) > 0).mean(axis=1); X['ad'] = s * (ad[629] - ad[570]); X['trin'] = -s * tr.mean(axis=1)
X['rty'] = s * (R['close'][629].reindex(days) - R['open'][570].reindex(days)) / radr.reindex(days)
for c in ('tick', 'ad', 'trin', 'rty'):
    X[c] = (X[c] - X[c].shift(1).rolling(252, min_periods=60).mean()) / X[c].shift(1).rolling(252, min_periods=60).std()
X['score'] = X[['tick', 'ad', 'trin', 'rty']].mean(axis=1, skipna=False)
X['m1'] = (p - o).abs() / adr; X['r1'] = (N['high'][fh].max(axis=1) - N['low'][fh].min(axis=1)) / adr; X['prev'] = rng.shift(1) / adr
X['dsh'] = s * (N['ask_volume'][fh].sum(axis=1) - N['bid_volume'][fh].sum(axis=1)) / N['volume'][fh].sum(axis=1)
e, c = N['open'][630], N['close'][959]; rr = N['high'][rest].max(axis=1) - N['low'][rest].min(axis=1)
Y = pd.DataFrame({'E1': np.log(rr / adr), 'E2': s * (c - e) / adr, 'E3': (c - e).abs() / rr})
out = {'look': look}
for k in Y:
    D = X.join(Y[k]).dropna(); m = sm.OLS(D[k], sm.add_constant(D[['score', 'm1', 'r1', 'prev', 'dsh']])).fit(cov_type='HAC', cov_kwds={'maxlags': 10})
    raw = sm.OLS(D[k], sm.add_constant(D[['score']])).fit(cov_type='HAC', cov_kwds={'maxlags': 10})
    out[k] = dict(n=int(len(D)), t_with_nq_first_hour=float(m.tvalues['score']), t_raw=float(raw.tvalues['score']), first=str(D.index.min())[:10])
print(json.dumps(out, indent=1)); json.dump(out, open(os.path.join(BD, 'day_type', 'recheck.json'), 'w'), indent=1)
