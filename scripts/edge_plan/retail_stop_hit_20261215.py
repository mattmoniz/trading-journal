"""In-sample catastrophe-stop hit rate of the retail-eve seat: LONG at the open of the 09:30 bar of the eve, out at price_at(15:55), stop 0.50 x adr20 (adr_prev, full session). ONLY dates <= 2025-05-16 (release_grid.load_bars refuses later)."""
import sys, os
import numpy as np, pandas as pd
ROOT = '/home/mmoniz/trading-journal'; sys.path.insert(0, ROOT + '/scripts/edge_plan')
import release_grid as RG, release_windows as RW
cal = RG.with_shared(pd.read_csv(f'{RG.OUT}/calendar.csv', parse_dates=['date']))
rd = pd.DatetimeIndex(sorted(cal[(cal.report == 'RETAIL') & cal.date.isin(RG.AX)].date.unique()))
print('RETAIL report dates in axis', len(rd), rd.min().date(), rd.max().date(), 'max allowed', RG.CUT.date())
for root, dpp in (('ES', 5.0), ('NQ', 2.0)):
    df = RG.load_bars(root, ['open', 'high', 'low', 'close']); assert df.trade_date.max() <= RG.CUT
    A = RG.adr20(df); B = RG.Bars(df)
    sess = pd.DatetimeIndex(sorted(df.trade_date.unique())); sess = sess[sess.dayofweek < 5]
    W = RW.window_values(B, A, sess, '08:30', sess)['DAY_BEFORE']
    sig, en, ex, adr = [pd.Series(np.asarray(x, float), index=sess) for x in W]
    prev, nxt = RW.neighbours(sess, sess)
    prev = pd.Series(prev, index=sess)
    rows = []
    for r in rd:
        if r not in sess: continue
        e = en.get(r); x = ex.get(r); a = adr.get(r); p = prev.get(r)
        if not (np.isfinite(e) and np.isfinite(x) and np.isfinite(a)) or pd.isna(p): continue
        t_lo = RW.at(pd.DatetimeIndex([p]), 570); t_hi = RW.at(pd.DatetimeIndex([p]), 955)    # bars STARTING in [09:30, 15:55): the bar that starts 15:54 is the last
        hi, lo = B.hilo(t_lo, t_hi); lo = float(lo[0])
        stop = e - 0.5 * a; hit = np.isfinite(lo) and lo <= stop
        rows.append(dict(report=r.date(), eve=p.date(), entry=e, exit=x, adr=a, stop_pts=0.5 * a, min_low=lo, hit=bool(hit), pts=x - e, pts_stop=(stop - e) if hit else (x - e)))
    t = pd.DataFrame(rows)
    n = len(t); h = int(t.hit.sum())
    print(f'{root}: N {n} eves; stop 0.50 x ADR20 hit {h} ({h / n:.1%}); mean pts no stop {t.pts.mean():+.2f}, with stop (filled at the stop price, no gap) {t.pts_stop.mean():+.2f}; '
          f'$/trade no stop {t.pts.mean() * dpp:+.2f}, with stop {t.pts_stop.mean() * dpp:+.2f}; median stop distance {t.stop_pts.median():.1f} pts; hits among winners-at-close {int((t.hit & (t.pts > 0)).sum())}, among losers {int((t.hit & (t.pts <= 0)).sum())}; last eve {t.eve.max()}')
    if h: print(t[t.hit][['report', 'eve', 'entry', 'stop_pts', 'min_low', 'pts']].to_string(index=False))
