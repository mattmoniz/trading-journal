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


def fills(q, g, m):
    """(entry buy, entry sell, exit sell, exit buy) prices of fill model m (NEXT / PREV / WORSE / MID) with the order g ms late."""
    bp, bn, sp, sn, lp, ln, xp, xn = (q[f'{c}{g}'].to_numpy(float) for c in ('bp', 'bn', 'sp', 'sn', 'xlp', 'xln', 'xsp', 'xsn'))
    return {'NEXT': (bn, sn, ln, xn), 'PREV': (bp, sp, lp, xp), 'WORSE': (np.fmax(bp, bn), np.fmin(sp, sn), np.fmin(lp, ln), np.fmax(xp, xn)),
            'MID': ((bp + bn) / 2, (sp + sn) / 2, (lp + ln) / 2, (xp + xn) / 2)}[m]


def day_worker(a):
    d, con = a[0], a[1]; shifts = a[2] if len(a) > 2 else (0,); cells = a[3] if len(a) > 3 else K.NAMED; f = os.path.join(C.TICKS, d + '.parquet')
    if not os.path.exists(f) or json.load(open(f.replace('.parquet', '.meta.json'))).get('code') != con:
        return []
    X = pd.read_parquet(f, columns=['ts_us', 'price', 'side']); ts, px, sd = X.ts_us.to_numpy(), X.price.to_numpy(float), X.side.to_numpy()
    if not (np.diff(ts) >= 0).all():
        o = np.argsort(ts, kind='stable'); ts, px, sd = ts[o], px[o], sd[o]
    ib, isl = np.flatnonzero(sd > 0), np.flatnonzero(sd < 0); tb, tsl = ts[ib], ts[isl]; out = []
    day0 = int(pd.Timestamp(f'{d} 09:30:00', tz='America/New_York').value // 1000); i9 = int(np.searchsorted(ts, day0, 'left')); p_open = float(px[i9 - 1]) if i9 > 0 else np.nan
    for name, (b, _, _) in cells.items():
        for sh in shifts:
            t0 = day0 + (b - C.T930 + sh) * US; r = C.boundary_row(ts, px, tb, ib, tsl, isl, t0)
            if r is None:
                continue
            r.update(date=d, cell=name, shift=sh, sig_day=r['p_sig'] - p_open)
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


def plan_odds(seq, nd, n, target, limit, seed, years=3, sims=3000):
    """Whole days drawn together; the floor trails the best end-of-day balance and is fixed during the day; any dip to it is a bust."""
    rng = np.random.default_rng(seed); res = np.zeros(3)
    for _ in range(sims):
        bal, peak, out = 0.0, 0.0, 2
        for k in rng.integers(0, nd, 252 * years):
            path = bal + np.cumsum(seq[k]) * n
            if (path <= peak - limit).any():
                out = 1; break
            bal = path[-1]; peak = max(peak, bal)
            if bal >= target:
                out = 0; break
        res[out] += 1
    return res / sims


def book():
    """The conservative book from the saved rows: fills = WORSE (and MID) with the order 250 ms late; the two paper-tradeable cells and all six."""
    Z = pd.read_parquet(os.path.join(C.OUT, 'rows_fills.parquet')); ev = K.events(Z); days = np.array(sorted(Z.date.unique())); nd = len(days); parts = []; g = 250
    for name in K.NAMED:
        q, sd = ev[(name, 0)]; s = np.asarray(sd, float)
        for m, (eb, es, xl, xs) in {'WORSE': (np.fmax(q[f'bp{g}'], q[f'bn{g}']), np.fmin(q[f'sp{g}'], q[f'sn{g}']), np.fmin(q[f'xlp{g}'], q[f'xln{g}']), np.fmax(q[f'xsp{g}'], q[f'xsn{g}'])),
                                    'MID': ((q[f'bp{g}'] + q[f'bn{g}']) / 2, (q[f'sp{g}'] + q[f'sn{g}']) / 2, (q[f'xlp{g}'] + q[f'xln{g}']) / 2, (q[f'xsp{g}'] + q[f'xsn{g}']) / 2)}.items():
            gp = np.where(s > 0, np.asarray(xl, float) - np.asarray(eb, float), np.asarray(es, float) - np.asarray(xs, float)); ok = np.isfinite(gp)
            parts.append(pd.DataFrame({'date': q.date.to_numpy()[ok], 'cell': name, 'b': K.NAMED[name][0], 'model': m, 'x': gp[ok] / q.adr.to_numpy(float)[ok], 'pts': gp[ok] - C.COMM}))
    A = pd.concat(parts, ignore_index=True).sort_values(['date', 'b']); A.to_parquet(os.path.join(C.OUT, 'book_fills.parquet'))
    for label, cells in (('TWO cells (09:45:00 with the move, 16:00:00 against the day)', ['C0945', 'F1600']), ('ALL SIX cells', list(K.NAMED))):
        for m in ('WORSE', 'MID'):
            T = A[(A.model == m) & A.cell.isin(cells)]; yrs = pd.to_datetime(pd.Series(days)).dt.year.to_numpy()
            pt = T.groupby('date').pts.sum().reindex(days, fill_value=0.0).to_numpy()
            print(f"=== {label}, fills {m}, order 250 ms late: {len(T)} trades on {nd} sessions = {len(T) / nd:.2f} a session")
            print('   as traded after 1.0 pt, NQ points a session by year: ' + ' | '.join(f"{y}: {pt[yrs == y].mean():+.2f}" for y in sorted(set(yrs))))
            for adr in C.ADRS:
                u = (2 * (T.x * adr - C.COMM)).to_numpy(); d = pd.Series(u, index=T.date.to_numpy()).groupby(level=0).sum().reindex(days, fill_value=0.0)
                print(f"   ADR {adr}, per MNQ: ${u.mean():+.2f} a trade (SD ${u.std():.0f}), ${d.mean():+.2f} a session (SD ${d.std():.0f}), sessions up {float((d > 0).mean()):.2f} / down {float((d < 0).mean()):.2f}, worst session ${d.min():+.0f}, worst 1% ${np.percentile(d, 1):+.0f}; "
                      f"by year $ a session: " + ' | '.join(f"{y}: {d.to_numpy()[yrs == y].mean():+.1f}" for y in sorted(set(yrs))))
                by = {k: v.to_numpy() for k, v in pd.Series(u, index=T.date.to_numpy()).groupby(level=0)}; seq = [by.get(x, np.zeros(1)) for x in days]
                for plan, target, limit in (('50K', 3000, 2000), ('150K', 9000, 4500)):
                    print(f"      {plan} plan ({limit} trailing, {target} target): " + ' | '.join(f"{n} MNQ ${d.mean() * n:+.0f} a session, worst session ${d.min() * n:+.0f}, passes {r[0]:.2f} / busts {r[1]:.2f} / open {r[2]:.2f}"
                                                                                           for n in (3, 5, 10, 20) for r in [plan_odds(seq, nd, n, target, limit, 314_003 + n)]), flush=True)


if __name__ == '__main__':
    {'run': main, 'book': book}[sys.argv[1] if len(sys.argv) > 1 else 'run']()
