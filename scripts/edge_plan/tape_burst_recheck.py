"""Row 415 second method (cv-020), search half only. Independent of tape_burst.py's signal and outcome code: the burst is found with a
plain per-bar loop (numpy percentiles on explicit windows), the outcome comes from the stitched 1-minute bars (entry = the open of the
minute after the burst's minute, exit = the close 30 minutes later), and the test is a plain t on per-session means (scipy).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_recheck.py"""
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_xray as X  # noqa: E402
import tape_burst as T  # noqa: E402  (constants, the bar cache path and the look logger only)

look = T.log_look(2, 'row 415 second method: T1 / T2 by a per-bar loop and 1-minute-bar outcomes, search half', f'{T.DISC[0]}..{T.DISC[1]}')
B = pd.read_parquet(T.BARS); B = B[(B.date >= T.DISC[0]) & (B.date <= T.DISC[1])]
raw = X.nq_raw(); adr = X.session_levels(raw).adr20; raw = raw[(raw.clock >= 570) & (raw.clock < 960)]
mins = {d.strftime('%Y-%m-%d'): g.set_index('clock')[['open', 'close']] for d, g in raw.groupby('trade_date')}
rows = []
for d, g in B.groupby('date'):
    A = adr.get(pd.Timestamp(d), np.nan); M = mins.get(d)
    if not np.isfinite(A) or M is None or len(g) < 200:
        continue
    sec, dur, up, dn, c = (g[k].to_numpy() for k in ('sec', 'dur', 'up', 'dn', 'c')); n = len(g); nxt = -1.0
    d3 = np.array([dur[i - 2:i + 1].sum() if i >= 2 else np.nan for i in range(n)]); u3 = np.array([up[i - 2:i + 1].sum() if i >= 2 else np.nan for i in range(n)]); n3 = np.array([dn[i - 2:i + 1].sum() if i >= 2 else np.nan for i in range(n)])
    sh = np.abs(u3 / np.maximum(u3 + n3, 1) - 0.5); pm = np.array([(c[i - 3] - c[i - 33]) / A if i >= 33 else np.nan for i in range(n)])
    for i in np.flatnonzero((sec >= T.RTH_A) & (sec <= T.RTH_B)):
        if sec[i] < nxt or i < 140:
            continue
        w = slice(i - 100, i); wd, ws, wp = d3[w], sh[w], np.abs(pm[w])
        if np.isnan(wd).sum() > 40 or np.isnan(wp).sum() > 40 or not np.isfinite(pm[i]):
            continue
        if not (d3[i] <= np.nanpercentile(wd, 5) and sh[i] >= np.nanpercentile(ws, 80)):
            continue
        dirn = np.sign(u3[i] - n3[i])
        if dirn == 0:
            continue
        withp = dirn * np.sign(pm[i]) > 0; ctx = 'CAP' if (withp and abs(pm[i]) >= np.nanpercentile(wp, 200 / 3)) else ('INI' if ((not withp) or abs(pm[i]) <= np.nanpercentile(wp, 100 / 3)) else 'MIX')
        m = int((sec[i] + 64800) // 60) % 1440 + 1
        if m in M.index and (m + 29) in M.index:
            rows.append((d, ctx, dirn * (M.close[m + 29] - M.open[m]) / A)); nxt = sec[i] + T.GAP_S
E = pd.DataFrame(rows, columns=['date', 'ctx', 'y']); print(len(E), E.y.isna().sum(), E.dtypes.to_dict()); E['y'] = E.y.astype(float); out = dict(look=look, events=len(E), context=E.ctx.value_counts().to_dict())
for k, c_, s in (('T1_initiation_continues', 'INI', 1.0), ('T2_capitulation_reverses', 'CAP', -1.0)):
    x = (s * E[E.ctx == c_].groupby('date').y.mean()).dropna().to_numpy(float); t, p = stats.ttest_1samp(x, 0.0); out[k] = dict(n=int((E.ctx == c_).sum()), sessions=len(x), pooled_mean_adr=round(float(s * E[E.ctx == c_].y.mean()), 4), session_mean_adr=round(float(x.mean()), 4), t=round(float(t), 2), win=round(float((s * E[E.ctx == c_].y > 0).mean()), 3))
json.dump(out, open(os.path.join(T.OUTD, 'recheck_disc.json'), 'w'), indent=1); print(json.dumps(out, indent=1))
