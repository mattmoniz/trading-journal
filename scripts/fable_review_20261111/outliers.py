"""Prereg amendment A7: descriptive breakdown of STOP_SWEEP, C_PAIRED, IB_BULLISH, RTH_FLUSH on the real rows 2026-06-15..2026-10-11. Look 285. Descriptive only."""
import re, numpy as np, pandas as pd
D = 'scratch/fable_review_20261111/'; rng = np.random.default_rng(20261111)
d = pd.read_csv(D + 'real_rows.csv'); d = d[d.actual_pnl.notna()].copy(); d['fired_at'] = pd.to_datetime(d.fired_at, format='mixed')
bars = pd.read_csv(D + 'nq1m_real.csv', parse_dates=['ts']).set_index('ts').close
rth = bars.between_time('09:30', '15:59'); g = rth.groupby(rth.index.date); daydir = np.sign(g.last() - g.first()); daydir.index = daydir.index.astype(str)
d['side'] = d.setup_type.map(lambda s: 1 if re.search('LONG|BULLISH|_UP', s) else (-1 if re.search('SHORT|BEARISH|_DOWN', s) else 0))
d['cal'] = d.fired_at.dt.strftime('%Y-%m-%d'); d['dd'] = d.cal.map(daydir); d['match'] = (d.side * d.dd) > 0; d['month'] = d.fired_at.dt.strftime('%Y-%m')
def boot(x):
    days = sorted(x.trade_date.unique()); by = {k: v.actual_pnl.values for k, v in x.groupby('trade_date')}; out = []
    for _ in range(4000): out.append(np.concatenate([by[days[j]] for j in rng.integers(0, len(days), len(days))]).mean())
    return np.percentile(out, 5), np.percentile(out, 95)
allr = d[d.is_rth == 't']; print(f"all RTH rows: N {len(allr)} mean {allr.actual_pnl.mean():+.2f} | share matching the day's direction {allr.match.mean():.2f} | matched mean {allr[allr.match].actual_pnl.mean():+.2f} unmatched {allr[~allr.match].actual_pnl.mean():+.2f}")
for fam in ('STOP_SWEEP', 'C_PAIRED', 'IB_BULLISH', 'RTH_FLUSH'):
    x = d[d.setup_type.str.startswith(fam)].copy(); lo, hi = boot(x); byday = x.groupby('trade_date').actual_pnl.sum().sort_values(ascending=False); tot = x.actual_pnl.sum(); top3 = byday.head(3)
    rest = x[~x.trade_date.isin(top3.index)]
    print(f"\n{fam}: N {len(x)} on {x.trade_date.nunique()} days | origin {x.origin_status.value_counts().to_dict()} | ${x.actual_pnl.mean():+.2f}/row, 90% day-block [{lo:+.1f}, {hi:+.1f}], sd {x.actual_pnl.std():.0f}, median {x.actual_pnl.median():+.1f}, win share {np.mean(x.actual_pnl > 0):.2f}")
    print(f"  total ${tot:+.0f}; best 3 days ${top3.sum():+.0f} ({', '.join(f'{k} {v:+.0f}' for k, v in top3.items())}); without them N {len(rest)} mean ${rest.actual_pnl.mean():+.2f}; worst day ${byday.min():+.0f}")
    print('  by month: ' + ' | '.join(f"{m} N {len(v)} ${v.actual_pnl.mean():+.1f}" for m, v in x.groupby('month')))
    print('  by side: ' + ' | '.join(f"{'long' if s > 0 else 'short'} N {len(v)} ${v.actual_pnl.mean():+.1f}" for s, v in x.groupby('side')))
    print(f"  side matched the day's RTH direction in {x.match.mean():.2f} of rows | matched N {int(x.match.sum())} ${x[x.match].actual_pnl.mean():+.1f} | unmatched N {int((~x.match).sum())} ${x[~x.match].actual_pnl.mean():+.1f}")
    nm = x[x.resolution_method != 'MARK_TO_MARKET']; print(f"  excluding MARK_TO_MARKET: N {len(nm)} ${nm.actual_pnl.mean():+.2f} | resolution mix {x.resolution_method.value_counts().to_dict()}")
    print(f"  rth share {np.mean(x.is_rth == 't'):.2f} | hours: {x.fired_at.dt.hour.value_counts().sort_index().to_dict()}")
