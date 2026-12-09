"""Second, independent method for rows 412 / 413 (cv-020): own loader, own events, own scaling. Shares no code with inflection_anatomy.py.
Raw stitched NQ one-minute bars + the raw advance-decline and TICK minute files; plain full cash sessions (09:30-15:59, 390 bars);
ADR20 = mean of the prior 20 sessions' ranges; reference = mean / standard deviation of the same minute over the prior 20 sessions
(the main script uses median / MAD), so the numbers are close, not identical. Both halves were already read by the main script.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/inflection_anatomy_recheck.py"""
import json
import os
import subprocess

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')); BD = os.path.join(REPO, 'scratch', 'breadth')
payload = {'family': 'flow_ahead_of_stocks_20261209', 'dataWindow': '2016-10-03..2025-05-16 NQ cash session + advance-decline / TICK minutes (both halves already read)', 'kind': 'EXPLORE', 'tests': 4,
           'label': 'Rows 412 / 413 second independent method (own events, own scaling)', 'script': 'scripts/edge_plan/inflection_anatomy_recheck.py', 'prereg': 'docs/FLOW_AHEAD_OF_STOCKS_PREREG_20261209.md',
           'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True); assert r.returncode == 0, r.stderr
look = json.loads(r.stdout.strip().splitlines()[-1])['id']

st = pd.read_parquet(os.path.join(REPO, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume'])
et = st.index.tz_convert('America/New_York').tz_localize(None); st = st.assign(et=et, day=et.normalize(), mm=et.hour * 60 + et.minute)
st = st[(st.et >= '2016-10-03') & (st.et <= '2025-05-16 23:59:59') & (st.mm >= 570) & (st.mm < 960)]
st = st[st.groupby('day').contract.transform('nunique') == 1]; st = st[st.groupby('day').mm.transform('size') == 390].sort_values('et').reset_index(drop=True)
rng = st.groupby('day').high.max() - st.groupby('day').low.min(); adr = rng.shift(1).rolling(20, min_periods=10).mean()


def ref_z(wide):
    """Rows = days, columns = minutes: (x - mean of the same minute over the prior 20 sessions) / its standard deviation."""
    return (wide - wide.shift(1).rolling(20, min_periods=10).mean()) / wide.shift(1).rolling(20, min_periods=10).std()


W = {c: st.pivot(index='day', columns='mm', values=c) for c in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')}
d15 = (W['ask_volume'] - W['bid_volume']).T.rolling(15, min_periods=15).sum().T / W['volume'].T.rolling(15, min_periods=15).sum().T; flow_z = ref_z(d15)
ad = pd.read_parquet(os.path.join(BD, 'minutes_NISS-NQ.parquet'), columns=['trade_date', 'clock', 'last']); ad = ad[(ad.clock >= 570) & (ad.clock < 960)]
A = ad.pivot_table(index='trade_date', columns='clock', values='last', aggfunc='last').reindex(index=W['close'].index, columns=W['close'].columns); ad_z = ref_z(A - A.shift(15, axis=1))
rows = []
for day in W['close'].index:
    a = adr.get(day, np.nan)
    if not np.isfinite(a):
        continue
    o, h, l, c = (W[k].loc[day].to_numpy() for k in ('open', 'high', 'low', 'close')); fz, az = flow_z.loc[day].to_numpy(), ad_z.loc[day].to_numpy(); i = 30
    while i < 389:
        if i >= 390 - 90:
            break
        lo = max(0, i - 59); s = 0
        if c[i] >= c[lo:i + 1].max() and c[i] - l[lo:i + 1].min() >= 0.25 * a:
            s = 1
        elif c[i] <= c[lo:i + 1].min() and h[lo:i + 1].max() - c[i] >= 0.25 * a:
            s = -1
        if s == 0:
            i += 1; continue
        e = o[i + 1]; res, j = 'OPEN', 389
        for k in range(i + 1, 390):
            up, dn = h[k] >= e + 0.25 * a, l[k] <= e - 0.25 * a
            if up or dn:
                res, j = ('TIE' if up and dn else ('CONT' if (up and s == 1) or (dn and s == -1) else 'TURN')), k; break
        rows.append((day, s, res, s * (fz[i] - az[i]))); i = j
E = pd.DataFrame(rows, columns=['day', 'side', 'res', 'x']); out = {'look': look}
for name, lo, hi in (('search_half_2016_2020', '2016-10-03', '2020-12-31'), ('second_half_2021_2025', '2021-01-01', '2025-05-16')):
    D = E[(E.day >= lo) & (E.day <= hi)]; R = D[D.res.isin(['TURN', 'CONT'])].dropna(subset=['x']); t = (R.res == 'TURN').astype(float)
    q1, q2 = R.x.quantile(1 / 3), R.x.quantile(2 / 3); rho = R.x.rank().corr(t)
    by = pd.DataFrame({'d': R.day, 'x': (R.x - R.x.mean()) / R.x.std(), 't': t}); g = by.groupby('d').apply(lambda v: (v.x * (v.t - t.mean())).sum()); slope_t = g.sum() / np.sqrt((g ** 2).sum())
    out[name] = dict(events=len(D), sessions=int(D.day.nunique()), turn=int((D.res == 'TURN').sum()), cont=int((D.res == 'CONT').sum()), turn_rate=float(t.mean()) if len(R) else None,
                     all_turn_rate=float((D.res == 'TURN').sum() / D.res.isin(['TURN', 'CONT']).sum()), top_third_turn=float(t[R.x >= q2].mean()), bottom_third_turn=float(t[R.x <= q1].mean()),
                     rank_corr=float(rho), session_clustered_t=float(slope_t), n=len(R))
print(json.dumps(out, indent=1)); json.dump(out, open(os.path.join(BD, 'inflection', 'recheck.json'), 'w'), indent=1)
