"""Fill-model bracket for row 314 (Amendment A3 in docs/CLOCK_PUSH_SCALP_PREREG_20261205.md; post hoc, years already read; own look first).
A market buy fills at the ask when it arrives. With trades only, the ask at that instant lies between the last ask-side trade BEFORE the
order and the first one AFTER it. The runner used the first one after (kind to the trader: when no buyer shows up it is because price is
falling, and the next ask-side trade prints lower). Here, for the six named cells, with the order arriving 0 ms and 250 ms late:
  NEXT (the runner's), PREV (last same-side trade before the arrival), WORSE (the worse of the two for the trader), MID (their average).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/clock_push_fills.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clock_push as C  # noqa: E402
import clock_push_controls as K  # noqa: E402

US, V = C.US, C.V; LAGS = (0, 250_000)


def look():
    mk = os.path.join(C.OUT, 'look_fills.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        lk = dict(family=C.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ every trade around the six named boundaries (years already read by looks 908-910)', kind='EXPLORE', tests=24,
                  label='Row 314 fill-model bracket (post hoc): next / previous / worse / average same-side trade at the order arrival, 0 and 250 ms late', script='scripts/edge_plan/clock_push_fills.py', prereg=C.PREREG,
                  claimSlug=C.CLAIM, ref=f'{C.FAMILY}_fills1', notes=dict(lags_us=LAGS, post_hoc=True))
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=V.ROOT, capture_output=True, text=True); i = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
        if i is None:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(i) + '\n')
    print('look', open(mk).read().strip(), flush=True)


def around(tx, ix, px, t):
    """(last trade of this side before t if within 5 s, first at or after t if within 5 s)."""
    k = int(np.searchsorted(tx, t, 'left'))
    return (float(px[ix[k - 1]]) if k > 0 and t - tx[k - 1] <= 5 * US else np.nan, float(px[ix[k]]) if k < len(tx) and tx[k] - t <= 5 * US else np.nan)


def day_worker(a):
    d, con = a; f = os.path.join(C.TICKS, d + '.parquet')
    if not os.path.exists(f) or json.load(open(f.replace('.parquet', '.meta.json'))).get('code') != con:
        return []
    X = pd.read_parquet(f, columns=['ts_us', 'price', 'side']); ts, px, sd = X.ts_us.to_numpy(), X.price.to_numpy(float), X.side.to_numpy()
    if not (np.diff(ts) >= 0).all():
        o = np.argsort(ts, kind='stable'); ts, px, sd = ts[o], px[o], sd[o]
    ib, isl = np.flatnonzero(sd > 0), np.flatnonzero(sd < 0); tb, tsl = ts[ib], ts[isl]; out = []
    day0 = int(pd.Timestamp(f'{d} 09:30:00', tz='America/New_York').value // 1000); i9 = int(np.searchsorted(ts, day0, 'left')); p_open = float(px[i9 - 1]) if i9 > 0 else np.nan
    for name, (b, _, _) in K.NAMED.items():
        t0 = day0 + (b - C.T930) * US; r = C.boundary_row(ts, px, tb, ib, tsl, isl, t0)
        if r is None:
            continue
        r.update(date=d, cell=name, shift=0, sig_day=r['p_sig'] - p_open)
        for lag in LAGS:
            te, tx = t0 - C.ENTRY_S * US + lag, t0 + C.EXIT_S * US + lag; g = lag // 1000
            (r[f'bp{g}'], r[f'bn{g}']), (r[f'sp{g}'], r[f'sn{g}']) = around(tb, ib, px, te), around(tsl, isl, px, te)          # entry: buy side, sell side
            (r[f'xsp{g}'], r[f'xsn{g}']), (r[f'xlp{g}'], r[f'xln{g}']) = around(tb, ib, px, tx), around(tsl, isl, px, tx)      # exit: a short buys, a long sells
        out.append(r)
    return out


def main():
    from multiprocessing import Pool
    look(); B = V.frame('NQ', 'calib'); E = V.table(B, 599, 'er'); del B; E['date'] = E.trade_date.dt.strftime('%Y-%m-%d')
    with Pool(3) as pool:
        R = [r for day in pool.imap(day_worker, list(zip(E.date, E.contract)), chunksize=8) for r in day]
    Z = pd.DataFrame(R).merge(E[['date', 'trade_date', 'adr', 's', 'fifth']], on='date', how='left'); Z.to_parquet(os.path.join(C.OUT, 'rows_fills.parquet')); ev = K.events(Z); tot = {}
    for name in K.NAMED:
        q, sd = ev[(name, 0)]
        for g in (0, 250):
            models = {'NEXT': (q[f'bn{g}'], q[f'sn{g}'], q[f'xln{g}'], q[f'xsn{g}']), 'PREV': (q[f'bp{g}'], q[f'sp{g}'], q[f'xlp{g}'], q[f'xsp{g}']),
                      'WORSE': (np.fmax(q[f'bp{g}'], q[f'bn{g}']), np.fmin(q[f'sp{g}'], q[f'sn{g}']), np.fmin(q[f'xlp{g}'], q[f'xln{g}']), np.fmax(q[f'xsp{g}'], q[f'xsn{g}'])),
                      'MID': ((q[f'bp{g}'] + q[f'bn{g}']) / 2, (q[f'sp{g}'] + q[f'sn{g}']) / 2, (q[f'xlp{g}'] + q[f'xln{g}']) / 2, (q[f'xsp{g}'] + q[f'xsn{g}']) / 2)}
            row = []
            for m, (eb, es, xl, xs) in models.items():
                r = C.stat(q.assign(eb=eb, es=es, xl5=xl, xs5=xs), sd); row.append(f"{m} {r['fills_pct']:+.3f}% ${r['usd']['637.9']:+.2f} (mean/SD {r['sharpe']:+.3f}; as traded 2023-25 {r['as_traded_pts']['2023-25'][1]:+.2f} pt)")
                tot.setdefault((g, m), []).append((r['n'], r['usd']['637.9'], r['usd']['910.4']))
            print(f"{name}, order arriving {g} ms late [% of ADR20 between fills, $ per MNQ after 1.0 pt at ADR 637.9]: " + ' | '.join(row), flush=True)
    for (g, m), v in tot.items():
        n = sum(a for a, _, _ in v); print(f"all six cells, {g} ms, {m}: ${sum(a * b for a, b, _ in v) / n:+.2f} a trade at ADR 637.9, ${sum(a * c for a, _, c in v) / n:+.2f} at 910; less one more tick each way (thin MNQ book): ${sum(a * b for a, b, _ in v) / n - 1:+.2f} / ${sum(a * c for a, _, c in v) / n - 1:+.2f}")


if __name__ == '__main__':
    main()
