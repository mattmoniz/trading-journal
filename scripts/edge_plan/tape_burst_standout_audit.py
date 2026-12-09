"""Row 422 audit (Claude, after Hydrogen J278's one run): is the standout burst's hold-to-close lean (cash hours) the burst, or something
simpler? Independent re-build of the standout events (own loop), then: by context, by year, by time of day, median / top days, and the
control that matters: bars with the same tick tilt (top 10%) that are NOT fast (speed below the 5-session median), held to the close.
Logs its own look. Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_standout_audit.py"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import tape_burst as T  # noqa: E402

look = T.log_look(6, 'row 422 audit: standout hold-to-close, own rebuild + tilt-not-fast control, context, year, time, day concentration', f'{T.FIRST}..{T.LAST}')
B = pd.read_parquet(T.BARS); S = T.signals(B, T.adr20()); S = S[(S.sec >= 55800) & (S.sec < 79200)].copy(); S['tilt'] = S.share.abs()
dates = sorted(S.date.unique()); by = {d: g.reset_index(drop=True) for d, g in S.groupby('date')}; rows = []
for k in range(5, len(dates)):
    ref = pd.concat([by[d] for d in dates[k - 5:k]]); q95, q50, t90 = ref.speed.quantile(.95), ref.speed.quantile(.50), ref.tilt.quantile(.90); g = by[dates[k]]
    sec, o, c = g.sec.to_numpy(), g.o.to_numpy(), g.c.to_numpy(); n = len(g); jc = int(np.searchsorted(sec, 79140, side='right')) - 1; A = g.adr.iloc[0]
    base = g.ok.to_numpy() & (g.tilt.to_numpy() >= t90) & (g.d.to_numpy() != 0) & (sec >= 57600) & (sec <= 77400)
    for name, flag in (('standout', base & (g.speed.to_numpy() >= q95)), ('tilt_not_fast', base & (g.speed.to_numpy() < q50))):
        nxt = -1e18
        for i in np.flatnonzero(flag):
            if sec[i] < nxt or i + 20 >= n or jc <= i + 1:
                continue
            nxt = sec[i] + T.GAP_S; d = g.d.iloc[i]; rows.append((name, dates[k], sec[i], d, g.ctx.iloc[i], d * g.prior.iloc[i], d * (c[i + 20] - o[i + 1]) / A, d * (c[jc] - o[i + 1]) / A, A))
E = pd.DataFrame(rows, columns=['kind', 'date', 'sec', 'd', 'ctx', 'prior_d', 'y20', 'yclose', 'adr']); E.to_parquet(os.path.join(T.OUTD, 'standout_audit_events.parquet'), index=False)
X = E[E.kind == 'standout']; C = E[E.kind == 'tilt_not_fast']; out = dict(look=look)
f = lambda D: {a: b for a, b in T.mean_test(D, 'yclose', 1.0).items() if a in ('n', 'sessions', 'mean_adr', 't', 'win', 'usd_at_own_adr')}
out['standout_rebuilt'] = f(X); out['control_tilt_not_fast'] = f(C); out['standout_median_yclose'] = round(float(X.yclose.median()), 4)
ds = X.groupby('date').yclose.sum().sort_values(ascending=False); out['top5_days_share_of_total'] = round(float(ds.head(5).sum() / ds.sum()), 3); out['without_top10_days_mean'] = round(float(X[~X.date.isin(ds.head(10).index)].yclose.mean()), 4)
out['by_context'] = {k: f(D) for k, D in X.groupby('ctx')}; out['by_direction'] = {str(k): f(D) for k, D in X.groupby('d')}
out['by_year'] = {k: (len(D), round(float(D.yclose.mean()), 4)) for k, D in X.groupby(X.date.str[:4])}
out['by_time'] = {k: f(X[(X.sec >= a) & (X.sec < b)]) for k, a, b in (('10:00-11:00', 57600, 61200), ('11:00-12:30', 61200, 66600), ('12:30-14:00', 66600, 72000), ('14:00-15:30', 72000, 77401))}
# the move already made before the burst (same sign as the burst?) and whether yclose survives it: slope of yclose on prior_d
D = X.dropna(subset=['prior_d']); out['corr_yclose_with_prior_move'] = round(float(np.corrcoef(D.prior_d, D.yclose)[0, 1]), 3)
out['against_prior_move'] = f(D[D.prior_d < 0]); out['with_prior_move'] = f(D[D.prior_d > 0])
json.dump(out, open(os.path.join(T.OUTD, 'standout_audit.json'), 'w'), indent=1, default=str); print(json.dumps(out, indent=1, default=str))
