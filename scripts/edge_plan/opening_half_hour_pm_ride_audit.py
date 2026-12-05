"""Audit of register row 300 (look 871), descriptive, tests 0, logs its own look first. NQ and ES, 2016-09-09..2025-05-16.
  1. An independent recount of every session's afternoon trade from explicit New York timestamps (pandas time index and a plain walk
     over the bars 11:59..15:59), against the saved rides row by row.
  2. From the saved rides only: is the afternoon lean specific to one-sided openings? Events against ordinary openings (difference and
     its interval), every session pooled, and by year. Post hoc readings, no verdict.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_pm_ride_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_pm_ride as P  # noqa: E402

A, V, OUT = P.A, P.V, P.OUT


def log_look():
    mk = os.path.join(OUT, 'look_pm_ride_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=P.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ+ES 1-min bars (the row 300 sessions, already read by look 871)', kind='EXPLORE', tests=0,
                  label='Row 300 audit: independent recount of the afternoon trade from explicit timestamps; events against ordinary openings and every session pooled (post hoc, no verdict); by year',
                  script='scripts/edge_plan/opening_half_hour_pm_ride_audit.py', prereg=P.PREREG, claimSlug=P.CLAIM, ref='opening_half_hour_20261204_pmride_audit1', notes={'descriptive': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=P.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    return open(mk).read().strip()


def recount(root, Z):
    a, b = (pd.Timestamp(x) for x in V.WINDOWS['calib'])
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    ts = pd.DatetimeIndex(d.index); ts = ts.tz_localize('UTC') if ts.tz is None else ts; d.index = ts.tz_convert(V.DA.ET).tz_localize(None); d = d.sort_index()
    mins = d.index.hour * 60 + d.index.minute; pm = d[(mins >= 719) & (mins <= 959)]; by = {k: g for k, g in pm.groupby(pm.index.normalize())}
    bad, n, ent = 0, 0, 0.0
    for day, s, adr, ride, entry in zip(pd.DatetimeIndex(Z.trade_date), Z.s.to_numpy(), Z.adr.to_numpy(float), Z.ride.to_numpy(float), Z.entry.to_numpy(float)):
        g = by[day]; e = float(g.open.iloc[0]); assert g.index[0] == day + pd.Timedelta('11:59:00') and g.contract.nunique() == 1
        up, dn = e + P.K * adr, e - P.K * adr; hu, hd = (g.high.to_numpy() >= up), (g.low.to_numpy() <= dn)
        fu = int(np.argmax(hu)) if hu.any() else 10**9; fd = int(np.argmax(hd)) if hd.any() else 10**9
        want = 0 if fu == fd else (int(s) if fu < fd else -int(s)); bad += int(want != ride); n += 1; ent = max(ent, abs(e - entry))
    print(f'{root} PART 1 recount from explicit timestamps: {n} sessions, rides that differ {bad}, largest entry-price difference {ent:.2e}', flush=True)
    return bad, ent


def lean(root, Z):
    ev = Z.fifth.to_numpy(); dist = (Z.p - 0.5).abs().to_numpy(); mid = dist < 0.3; r = Z.ride.to_numpy(float); d = Z.trade_date.to_numpy(); em = ev | mid
    e, m, al = A.mean_stat(r[ev], d[ev]), A.mean_stat(r[mid], d[mid]), A.mean_stat(r, d); df = A.diff_stat(r[em], ev[em], d[em]); y = Z.groupby(Z.trade_date.dt.year).ride.agg(['size', 'mean'])
    f = lambda q: f"{q['est']:+.4f} [{q['lo']:+.4f}, {q['hi']:+.4f}] two-sided p {q['p']:.4f} n {q['n']}"                # noqa: E731
    print(f'{root} PART 2 (saved rides, post hoc): events {f(e)} | ordinary openings {f(m)} | events minus ordinary {f(df)} | EVERY session {f(al)}')
    print(f"   every session by year [n, ride]: {json.dumps({str(k): [int(v['size']), round(float(v['mean']), 3)] for k, v in y.iterrows()})}; years above zero {int((y['mean'] > 0).sum())} of {len(y)}")
    q = Z.assign(dec=pd.cut(Z.p, [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0], include_lowest=True)).groupby('dec', observed=True).ride.agg(['size', 'mean'])
    print('   by tenth of the opening ratio percentile [n, ride in the ratio side direction]: ' + ' | '.join(f"{str(k)} {int(v['size'])} {v['mean']:+.3f}" for k, v in q.iterrows()), flush=True)


def main():
    print('look', log_look(), flush=True)
    for root in ('NQ', 'ES'):
        Z = pd.read_parquet(os.path.join(OUT, f'pm_ride_{root}.parquet')); bad, ent = recount(root, Z); assert bad == 0 and ent < 1e-9, 'the independent recount disagrees with the saved rides'
        lean(root, Z)


if __name__ == '__main__':
    main()
