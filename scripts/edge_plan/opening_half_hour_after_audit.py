"""Audit of register row 299 (look 869), descriptive, tests 0, logs its own look first. Three parts, NQ and ES, 2016-09-09..2025-05-16:
  1. An independent recount of the direction cells and of "the extreme against the opening was already in" from explicit New York
     timestamps (pandas time index; the main script used a trade date x session minute grid). Row by row against the saved file.
  2. How much of the day-shape shares is built in. A one-sided opening has moved away from its own extreme by construction, so "the low
     was already in" is partly arithmetic. Benchmark: the same days with the path after the decision mirrored around its starting price
     (a coin-flip direction with that day's own size of moves). Real information = the actual share minus the mirror benchmark.
  3. Base rates in market direction (how often any session closes above its 09:59 price) and the cells by year.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_after_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_after as A  # noqa: E402

V, OUT, TOL = A.V, A.OUT, pd.Timedelta('10min')


def log_look():
    mk = os.path.join(OUT, 'look_after_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=A.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ+ES 1-min bars (the row 299 sessions, already read by look 869)', kind='EXPLORE', tests=0,
                  label='Row 299 audit: independent recount of the direction cells from explicit timestamps; mirror benchmark for the day-shape shares (how much is built in); market-direction base rates; cells by year. No test, no selection',
                  script='scripts/edge_plan/opening_half_hour_after_audit.py', prereg=A.PREREG, claimSlug=A.CLAIM, ref='opening_half_hour_20261204_after_audit1', notes={'descriptive': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=A.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    return open(mk).read().strip()


def recount(root, Z):
    """Part 1: explicit timestamps, no grid."""
    a, b = (pd.Timestamp(x) for x in V.WINDOWS['calib'])
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    ts = pd.DatetimeIndex(d.index); ts = ts.tz_localize('UTC') if ts.tz is None else ts; d.index = ts.tz_convert(V.DA.ET).tz_localize(None); d = d.sort_index(); assert d.index.is_unique
    D = pd.DatetimeIndex(Z.trade_date); at = lambda hm, plus=0: D + pd.Timedelta(days=plus) + pd.Timedelta(hm + ':00')   # noqa: E731
    cl = lambda t: d.close.reindex(t, method='ffill', tolerance=TOL).to_numpy(float)                           # noqa: E731
    op = lambda t: d.open.reindex(t, method='bfill', tolerance=TOL).to_numpy(float)                            # noqa: E731
    k = Z.s.to_numpy(float) / Z.adr.to_numpy(float); ok = Z.eve_ok.to_numpy(); p0, a1, c = op(at('09:59')), cl(at('11:58')), cl(at('15:59'))
    e0, e1, n0, o1, c1 = op(at('18:00')), cl(at('23:59')), cl(at('09:29', 1)), op(at('09:30', 1)), cl(at('15:59', 1))
    R = pd.DataFrame({'two': k * (a1 - p0), 'pm': k * (c - a1), 'day': k * (c - p0), 'eve': np.where(ok, k * (e1 - e0), np.nan), 'on': np.where(ok, k * (n0 - e1), np.nan), 'nxt': np.where(ok, k * (c1 - o1), np.nan)})
    day = d.index.normalize(); mins = d.index.hour * 60 + d.index.minute
    o_lo = d.low[(mins >= 570) & (mins <= 598)].groupby(day[(mins >= 570) & (mins <= 598)]).min().reindex(D).to_numpy(); o_hi = d.high[(mins >= 570) & (mins <= 598)].groupby(day[(mins >= 570) & (mins <= 598)]).max().reindex(D).to_numpy()
    r_lo = d.low[(mins >= 599) & (mins <= 959)].groupby(day[(mins >= 599) & (mins <= 959)]).min().reindex(D).to_numpy(); r_hi = d.high[(mins >= 599) & (mins <= 959)].groupby(day[(mins >= 599) & (mins <= 959)]).max().reindex(D).to_numpy()
    R['ext_in'] = np.where(Z.s.to_numpy() > 0, o_lo <= r_lo, o_hi >= r_hi).astype(float)
    worst = {}
    for col in R:
        x, y = R[col].to_numpy(float), Z[col].to_numpy(float); both = np.isfinite(x) & np.isfinite(y)
        worst[col] = (int(both.sum()), int((np.isfinite(x) != np.isfinite(y)).sum()), float(np.abs(x[both] - y[both]).max()))
    wd = pd.Series(D.dayofweek[~ok]).value_counts().sort_index().to_dict()
    print(f'{root} PART 1 recount from explicit timestamps [rows compared, rows present in only one, largest difference]: ' + ' | '.join(f'{c} {v[0]} / {v[1]} / {v[2]:.2e}' for c, v in worst.items()))
    print(f'   sessions without a same-day evening by weekday (0 = Monday): {wd}; evening open bar found for {int(np.isfinite(e0[ok]).sum())} of {int(ok.sum())} sessions with one', flush=True)
    return worst


def mirror(root):
    """Part 2: the day-shape shares against the same days with the later path mirrored around its starting price."""
    B = V.frame(root, 'calib'); E = V.table(B, A.SPEC['clock'], A.SPEC['reading']); T = A.day_table(B); del B
    t = T.iloc[pd.Index(T.trade_date).get_indexer(pd.DatetimeIndex(E.trade_date))].reset_index(drop=True); v = lambda c: t[c].to_numpy(float)   # noqa: E731
    up = E.s.to_numpy() > 0; ev = E.fifth.to_numpy(); dist = (E.p - 0.5).abs().to_numpy(); mid, out = dist < 0.3, dist >= 0.4
    p0, a, c, hi_o, lo_o, hi_r, lo_r, hi_m, lo_m, hi_p, lo_p = (v(x) for x in ('p0', 'a', 'c', 'hi_open', 'lo_open', 'hi_rest', 'lo_rest', 'hi_morn', 'lo_morn', 'hi_pm', 'lo_pm'))
    f = lambda cond, *need: np.where(np.all([np.isfinite(x) for x in need], axis=0), cond.astype(float), np.nan)   # noqa: E731
    rows = {}
    act = f(np.where(up, lo_o <= lo_r, hi_o >= hi_r), lo_o, lo_r, hi_o, hi_r); mir = f(np.where(up, lo_o <= 2 * p0 - hi_r, hi_o >= 2 * p0 - lo_r), lo_o, lo_r, hi_o, hi_r, p0)
    rows['the extreme against the opening was already in by 09:59'] = (act, mir)
    act = f(np.where(up, hi_p > hi_m, lo_p < lo_m), hi_p, hi_m, lo_p, lo_m); mir = f(np.where(up, 2 * a - lo_p > hi_m, 2 * a - hi_p < lo_m), hi_p, hi_m, lo_p, lo_m, a)
    rows['the afternoon made a new extreme the opening\'s way'] = (act, mir)
    act = f(np.where(up, lo_p < lo_m, hi_p > hi_m), hi_p, hi_m, lo_p, lo_m); mir = f(np.where(up, 2 * a - hi_p < lo_m, 2 * a - lo_p > hi_m), hi_p, hi_m, lo_p, lo_m, a)
    rows['the afternoon broke the morning\'s other extreme'] = (act, mir)
    hd, ld = np.maximum(hi_o, hi_r), np.minimum(lo_o, lo_r); hd2, ld2, c2 = np.maximum(hi_o, 2 * p0 - lo_r), np.minimum(lo_o, 2 * p0 - hi_r), 2 * p0 - c
    with np.errstate(invalid='ignore', divide='ignore'):
        pos = np.where(up, (c - ld) / (hd - ld), (hd - c) / (hd - ld)); pos2 = np.where(up, (c2 - ld2) / (hd2 - ld2), (hd2 - c2) / (hd2 - ld2))
    rows['closed in the third of the day\'s range on the opening\'s side'] = (f(pos >= 2 / 3, pos), f(pos2 >= 2 / 3, pos2))
    print(f'{root} PART 2 day shape: actual share, mirror benchmark (half actual + half mirrored path), real information = the difference [90% interval by month blocks]')
    d = E.trade_date.to_numpy()
    for lab, (x, m) in rows.items():
        bench = 0.5 * (x + m); info = x - bench; cells = []
        for nm, g in (('events', ev), ('outer tenth', out), ('middle', mid), ('long events', ev & up), ('short events', ev & ~up)):
            st = A.mean_stat(info[g], d[g]); cells.append(f"{nm}: {np.nanmean(x[g]):.3f} vs {np.nanmean(bench[g]):.3f} = {st['est']:+.3f} [{st['lo']:+.3f}, {st['hi']:+.3f}]")
        print('   ' + lab + ' | ' + ' | '.join(cells), flush=True)
    upc = np.where(np.isfinite(c) & np.isfinite(p0), (c > p0).astype(float), np.nan)
    print(f'{root} PART 3 market direction, share of sessions that close above their 09:59 price: every session {np.nanmean(upc):.3f} | after one-sided UP openings {np.nanmean(upc[ev & up]):.3f} (n {int((ev & up).sum())}) | after one-sided DOWN openings {np.nanmean(upc[ev & ~up]):.3f} (n {int((ev & ~up).sum())}) | '
          f'ordinary openings, ratio above its middle {np.nanmean(upc[mid & up]):.3f}, below {np.nanmean(upc[mid & ~up]):.3f}')


def by_year(root, Z):
    ev = Z[Z.fifth]; g = ev.groupby(ev.trade_date.dt.year)
    print(f'{root} PART 3 events by year [n | two hours | afternoon | held to the close | evening], ADR20, plus = the opening\'s way:')
    for y, q in g:
        print(f"   {y}: {len(q)} | {q.two.mean():+.3f} | {q.pm.mean():+.3f} | {q.day.mean():+.3f} | {q.eve.mean():+.3f}")
    pos = lambda c: int((g[c].mean() > 0).sum())                                                                # noqa: E731
    print(f"   years above zero: two hours {pos('two')} of {g.ngroups}, afternoon {pos('pm')}, held to the close {pos('day')}, evening {pos('eve')}", flush=True)


def main():
    print('look', log_look(), flush=True)
    for root in ('NQ', 'ES'):
        Z = pd.read_parquet(os.path.join(OUT, f'after_{root}.parquet')); w = recount(root, Z)
        assert all(v[1] == 0 and v[2] < 1e-9 for v in w.values()), 'the independent recount disagrees with the saved cells'
        mirror(root); by_year(root, Z)


if __name__ == '__main__':
    main()
