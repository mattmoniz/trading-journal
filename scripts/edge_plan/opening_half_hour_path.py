"""Descriptive (look logged first, tests 0): how fast does the gain of row 295's test events arrive after 10:00:00, from the raw trades?
Look 861 showed a one-minute entry delay halves the ride. For every NQ / ES test event (top / bottom fifth of the opening ratio, unseen
days): the signed price change, in the trade's direction, from the first trade at or after 10:00:00.000 ET to the last trade at or before
10:00:00 + h, for h from 0.1 second to 10 minutes. Reads one day's trades at a time (hr-028).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_path.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour')
TICKS = os.path.join(ROOT, 'scratch', 'stat_model', 'ticks')
HS = (0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600)
ERAS = (('2016-19', '2016-09-09', '2019-12-31'), ('2020-22', '2020-01-01', '2022-12-31'), ('2023-25', '2023-01-01', '2025-05-16'))


def log_look():
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family='opening_half_hour_20261204', dataWindow='NQ+ES every trade 10:00:00-10:10:00 ET on the row 295 test days, explore 2016-09-09..2025-05-16', kind='EXPLORE', tests=0,
        label='Descriptive: signed price path of the row 295 test events from the first trade at 10:00:00 ET, 0.1 second to 10 minutes (how fast the gain arrives; what a late fill loses). No test, no selection',
        script='scripts/edge_plan/opening_half_hour_path.py', prereg='docs/OPENING_HALF_HOUR_PREREG_20261204.md', claimSlug='opening_half_hour_20261204', ref='opening_half_hour_20261204_path1', notes={'horizons_s': HS})) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED: ' + p.stderr[-300:])
    return p.stdout.strip().split('\n')[-1]


def path_of(root, T):
    rows = []
    for d, t0_ns, s, con in zip(T.trade_date.dt.strftime('%Y-%m-%d'), T.start_ns.to_numpy(), T.s.to_numpy(), T.contract.to_numpy()):
        f = os.path.join(TICKS, root, d + '.parquet')
        if not os.path.exists(f) or json.load(open(f.replace('.parquet', '.meta.json'))).get('code') != con:
            continue
        X = pd.read_parquet(f, columns=['ts_us', 'price']); ts, px = X.ts_us.to_numpy(), X.price.to_numpy(float)
        o = np.argsort(ts, kind='stable'); ts, px = ts[o], px[o]; t0 = int(t0_ns) // 1000
        i0 = int(np.searchsorted(ts, t0, 'left'))
        if i0 >= len(ts) or i0 == 0 or ts[i0] - t0 > 5_000_000:                 # no trade within 5 seconds of 10:00:00: skip
            continue
        entry = px[i0]; r = dict(date=d, s=int(s), first_trade_ms=(ts[i0] - t0) / 1000.0, gap=s * (entry - px[i0 - 1]))
        for h in HS:
            j = int(np.searchsorted(ts, t0 + int(h * 1_000_000), 'right')) - 1
            r[f'm{h}'] = s * (px[max(j, i0)] - entry)
        rows.append(r)
    return pd.DataFrame(rows)


def main():
    print(log_look(), flush=True)
    for root in ('NQ', 'ES'):
        E = pd.read_parquet(os.path.join(OUT, f'sessions_{root}.parquet')); T = E[(E.part == 'RTH') & E.fifth & ~E.seen]
        P = path_of(root, T); P.to_parquet(os.path.join(OUT, f'path_{root}.parquet')); d = pd.to_datetime(P.date)
        print(f'===== {root}: {len(P)} of {len(T)} test events with trades; first trade after 10:00:00 at a median {P.first_trade_ms.median():.0f} ms (90th pct {P.first_trade_ms.quantile(0.9):.0f} ms); '
              f'signed gap from the last trade before 10:00:00 to the first after: {P.gap.mean():+.3f} pts')
        print('   mean signed move from the first trade at 10:00:00, in points, by time after 10:00:00: ' + ' | '.join(f'{h}s {P[f"m{h}"].mean():+.2f}' for h in HS))
        for nm, lo, hi in ERAS:
            Z = P[(d >= lo) & (d <= hi)]
            print(f'   {nm} (n {len(Z)}): ' + ' | '.join(f'{h}s {Z[f"m{h}"].mean():+.2f}' for h in HS))
        big = P['m1'].abs() >= P['m1'].abs().quantile(0.9)
        print(f'   the tenth of days with the largest move in the first second (|move| >= {P["m1"].abs().quantile(0.9):.2f} pts): 60 s move {P[big]["m60"].mean():+.2f} pts (n {int(big.sum())}); the other nine tenths: {P[~big]["m60"].mean():+.2f} pts')
        print('   60-second move minus what a late fill gives up: fill 0.25 s late %+.2f | 1 s late %+.2f | 5 s late %+.2f | 10 s late %+.2f pts' % tuple((P['m60'] - P[f'm{h}']).mean() for h in (0.25, 1, 5, 10)))
        print('   share of events where the first 60 seconds went the trade\'s way: %.3f; first second: %.3f (flat counted against)' % ((P.m60 > 0).mean(), (P.m1 > 0).mean()))


if __name__ == '__main__':
    main()
