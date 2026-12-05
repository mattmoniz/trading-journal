"""Controls for row 314 (Amendment A2 in docs/CLOCK_PUSH_SCALP_PREREG_20261205.md; post hoc, on years already read; logs its own look first):
  placebo : the same trade around NON-round times (each named boundary shifted by +433 s and by -167 s), same signals measured at the
            shifted time. A real clock effect shows nothing there; a flaw in the method (plain momentum, the fill model) shows up again.
  worst   : the named cells with the WORST fill inside the first second (a long buys at the highest ask-side trade in the second after the
            order and sells at the lowest bid-side trade in the second after the exit).
  sides   : direction-free check of the aggressor flag (ask-side trades print above bid-side trades made in the same 20 ms).
  book    : the six named cells as one daily book from the saved rows: trades a day, dollars a day per MNQ, by year, how the cells move
            together, and day-block plan odds.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/clock_push_controls.py <run|book>"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clock_push as C  # noqa: E402

US, H, V = C.US, C.H, C.V
NAMED = {'C0945': (C.T930 + 900, 'sig', 1), 'T1': (C.T10, 'rule', 1), 'C1015': (C.T10 + 900, 'sig', 1), 'C1030': (C.T10 + 1800, 'sig', 1), 'C1550': (15 * H + 3000, 'sig', 1), 'F1600': (16 * H, 'sig_day', -1)}
SHIFTS = (0, 433, -167)


def look():
    mk = os.path.join(C.OUT, 'look_controls.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        lk = dict(family=C.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ every trade around the six named boundaries and the same boundaries shifted by +433 s / -167 s (years already read by looks 908 / 909)', kind='EXPLORE', tests=18,
                  label='Row 314 controls (post hoc): placebo at non-round times, worst fill inside the first second, aggressor-flag check', script='scripts/edge_plan/clock_push_controls.py', prereg=C.PREREG, claimSlug=C.CLAIM,
                  ref=f'{C.FAMILY}_controls1', notes=dict(shifts=SHIFTS, post_hoc=True))
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=V.ROOT, capture_output=True, text=True); i = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
        if i is None:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(i) + '\n')
    print('look', open(mk).read().strip(), flush=True)


def worst(tx, ix, px, t, up):
    """Worst price among one side's trades in the second after t (highest for a buy, lowest for a sell); NaN if none."""
    a, b = np.searchsorted(tx, t, 'left'), np.searchsorted(tx, t + US, 'left')
    return float(px[ix[a:b]].max() if up else px[ix[a:b]].min()) if b > a else np.nan


def day_worker(a):
    d, con = a; f = os.path.join(C.TICKS, d + '.parquet')
    if not os.path.exists(f) or json.load(open(f.replace('.parquet', '.meta.json'))).get('code') != con:
        return []
    X = pd.read_parquet(f, columns=['ts_us', 'price', 'side']); ts, px, sd = X.ts_us.to_numpy(), X.price.to_numpy(float), X.side.to_numpy()
    if not (np.diff(ts) >= 0).all():
        o = np.argsort(ts, kind='stable'); ts, px, sd = ts[o], px[o], sd[o]
    ib, isl = np.flatnonzero(sd > 0), np.flatnonzero(sd < 0); tb, tsl = ts[ib], ts[isl]; out = []
    day0 = int(pd.Timestamp(f'{d} 09:30:00', tz='America/New_York').value // 1000); i9 = int(np.searchsorted(ts, day0, 'left')); p_open = float(px[i9 - 1]) if i9 > 0 else np.nan
    for name, (b, _, _) in NAMED.items():
        for sh in SHIFTS:
            t0 = day0 + (b - C.T930 + sh) * US; r = C.boundary_row(ts, px, tb, ib, tsl, isl, t0)
            if r is None:
                continue
            te, tx = t0 - C.ENTRY_S * US, t0 + C.EXIT_S * US
            r.update(date=d, cell=name, shift=sh, sig_day=r['p_sig'] - p_open, ebw=worst(tb, ib, px, te, True), esw=worst(tsl, isl, px, te, False), xlw=worst(tsl, isl, px, tx, False), xsw=worst(tb, ib, px, tx, True)); out.append(r)
    # aggressor flag: pairs of consecutive trades of opposite sides within 20 ms, 09:30-16:00 -> (pairs, ask-side above, equal, below)
    m = (ts >= day0) & (ts < day0 + 6.5 * H * US); t2, p2, s2 = ts[m], px[m], sd[m]; k = (np.diff(t2) <= 20_000) & (s2[1:] != s2[:-1]); dlt = (p2[1:] - p2[:-1])[k] * s2[1:][k]
    out.append(dict(date=d, cell='SIDES', shift=0, pairs=int(k.sum()), above=int((dlt > 0).sum()), equal=int((dlt == 0).sum()), below=int((dlt < 0).sum())))
    return out


def events(Z):
    """Rows of one cell / shift -> (rows, side) with the cell's own event rule."""
    out = {}
    for (name, sh), q in Z.groupby(['cell', 'shift']):
        b, col, sign = NAMED[name]; q = q.reset_index(drop=True).assign(b=b)
        if col == 'rule':
            m = q.fifth.fillna(False).astype(bool); out[(name, sh)] = (q[m], q[m].s)
        else:
            ev, sd = C.strong(q, col); out[(name, sh)] = (q[ev], sign * sd[ev])
    return out


def run():
    from multiprocessing import Pool
    look(); B = V.frame('NQ', 'calib'); E = V.table(B, 599, 'er'); del B; E['date'] = E.trade_date.dt.strftime('%Y-%m-%d')
    with Pool(3) as pool:
        R = [r for day in pool.imap(day_worker, list(zip(E.date, E.contract)), chunksize=8) for r in day]
    Z = pd.DataFrame(R).merge(E[['date', 'trade_date', 'adr', 's', 'fifth']], on='date', how='left'); Z.to_parquet(os.path.join(C.OUT, 'rows_controls.parquet'))
    S = Z[Z.cell == 'SIDES']; n = S.pairs.sum(); print(f"aggressor flag, opposite-side trades within 20 ms (cash session, {int(n)} pairs): ask-side trade above the bid-side one {S.above.sum() / n:.3f}, equal {S['equal'].sum() / n:.3f}, below {S.below.sum() / n:.3f}")
    Z = Z[Z.cell != 'SIDES']; ev = events(Z)
    for name in NAMED:
        for sh in SHIFTS:
            q, sd = ev[(name, sh)]; C.line(f"{name} {'at the boundary' if sh == 0 else f'PLACEBO shifted {sh:+d} s'}", C.stat(q, sd))
        q, sd = ev[(name, 0)]; w = q.assign(eb=q.ebw, es=q.esw, xl5=q.xlw, xs5=q.xsw); C.line(f'{name} WORST fill inside the first second, both ways', C.stat(w, sd))


def book():
    A = pd.concat([pd.read_parquet(os.path.join(C.OUT, 'rows_screen.parquet')), pd.read_parquet(os.path.join(C.OUT, 'rows_confirm.parquet'))], ignore_index=True)
    A = A.drop_duplicates(['date', 'b'], keep='first').reset_index(drop=True)      # 10:00:00 after 2021 is in both files; keep one
    parts = []; ev, sd = C.strong(A); D = A[A.sig_day.notna()]; evd, sdd = C.strong(D, 'sig_day')
    for name, (b, col, sign) in NAMED.items():
        if col == 'rule':
            q = A[(A.b == b) & A.fifth.fillna(False).astype(bool)]; s = q.s.to_numpy(float)
        elif col == 'sig':
            m = ev & (A.b == b); q = A[m]; s = sd[m].to_numpy(float)
        else:
            m = evd & (D.b == b); q = D[m]; s = sign * sdd[m].to_numpy(float)
        g = C.g_points(q, s); ok = np.isfinite(g); parts.append(pd.DataFrame({'date': q.date.to_numpy()[ok], 'cell': name, 'b': b, 'x': g[ok] / q.adr.to_numpy(float)[ok], 'pts': g[ok] - C.COMM}))
    T = pd.concat(parts, ignore_index=True).sort_values(['date', 'b']); T.to_parquet(os.path.join(C.OUT, 'book.parquet')); days = pd.Series(sorted(A.date.unique())); nd = len(days)
    for adr in C.ADRS:
        T['u'] = 2 * (T.x * adr - C.COMM); d = T.groupby('date').u.sum().reindex(days.to_numpy(), fill_value=0.0); yr = pd.to_datetime(pd.Series(d.index)).dt.year.to_numpy()
        print(f"ADR {adr}: {len(T)} trades on {nd} sessions = {len(T) / nd:.2f} a day; a day with a trade {float((T.groupby('date').size().reindex(days.to_numpy(), fill_value=0) > 0).mean()):.2f} of sessions | per MNQ: ${T.u.mean():+.2f} a trade, "
              f"${d.mean():+.2f} a session (SD ${d.std():.0f}), days up {float((d > 0).mean()):.2f} / down {float((d < 0).mean()):.2f}, worst day ${d.min():+.0f}, best ${d.max():+.0f}, worst 1% of days ${np.percentile(d, 1):+.0f}; daily mean / SD {d.mean() / d.std():.3f} (x sqrt(252) = {d.mean() / d.std() * np.sqrt(252):.2f})")
        print('   by year, $ a session per MNQ at this ADR [as traded, points a session after 1.0 pt]: ' + ' | '.join(f"{y}: {d[yr == y].mean():+.1f} [{T[pd.to_datetime(T.date).dt.year == y].pts.sum() / (yr == y).sum():+.2f}]" for y in sorted(set(yr))))
        print('   by cell [n, $ a trade, share of the book]: ' + ' | '.join(f"{c}: {len(q)}, {q.u.mean():+.2f}, {q.u.sum() / T.u.sum():.2f}" for c, q in T.groupby('cell')))
        if adr == C.ADRS[0]:
            P = T.pivot_table(index='date', columns='cell', values='u', aggfunc='sum'); print('   cells on the same day, correlation of results (pairs with 100+ shared days): ' + ' | '.join(f"{a}-{b} {P[a].corr(P[b]):+.2f} (n {int((P[a].notna() & P[b].notna()).sum())})" for i, a in enumerate(P.columns) for b in P.columns[i + 1:] if (P[a].notna() & P[b].notna()).sum() >= 100))
        seq = [g.u.to_numpy() for _, g in T.groupby('date')] + [np.zeros(1)] * (nd - T.date.nunique()); rng = np.random.default_rng(314_002)
        for plan, target, limit, cap in (('50K', 3000, 2000, 40), ('150K', 9000, 4500, 100)):
            for n in (3, 5, 10, 20):
                res = []
                for _ in range(3000):
                    bal, peak, out = 0.0, 0.0, None
                    for k in rng.integers(0, nd, 756):                           # three years of sessions, whole days drawn together
                        floor = peak - limit; path = bal + np.cumsum(seq[k]) * n
                        if (path <= floor).any():
                            out = 'bust'; break
                        bal = path[-1]; peak = max(peak, bal)
                        if bal >= target:
                            out = 'pass'; break
                    res.append(out)
                res = np.array(res, dtype=object); print(f"   {plan} ({limit} end-of-day trailing, {target} target), {n} MNQ a trade: ${d.mean() * n:+.0f} a session, SD ${d.std() * n:.0f}, worst day seen ${d.min() * n:+.0f} | passes {float((res == 'pass').mean()):.2f}, busts first {float((res == 'bust').mean()):.2f}, undecided in 3 years {float((res == None).mean()):.2f}")   # noqa: E711


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['run', 'book']); a = ap.parse_args(); {'run': run, 'book': book}[a.stage]()
