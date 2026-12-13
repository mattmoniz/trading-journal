"""Look 1344 (describe only; no rule change). Gold's 110 confirmed fresh-monthly-level trades (stage E, 2019-01..2025-05-16) split by context known BEFORE
the trade: gold's own 20-day range vs its prior 250 sessions, VIX at the prior close, the dollar's 20-day trend (6E: euro up = dollar down), and whether
the trade went with or against the dollar's trend (gold usually moves opposite the dollar). Thirds by the context's own cut points."""
import sys, pandas as pd, numpy as np
SC = '/home/mmoniz/trading-journal/scratch/stat_model'
E = pd.read_parquet('/home/mmoniz/trading-journal/scratch/gold_crude/stage_e/trades_GC.parquet'); E = E[E.fresh].reset_index(drop=True)
def daily(root, d0):
    d = pd.read_parquet(f'{SC}/stitched_1m_{root}.parquet', columns=['high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(d0)), ('trade_date', '<=', pd.Timestamp('2025-05-16'))])
    et = d.index.tz_convert('America/New_York'); d = d[((et.hour * 60 + et.minute - 1080) % 1440) < 1380]
    return d.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'), c=('close', 'last'))
g = daily('GC', '2017-06-01'); r20 = (g.h - g.l).rolling(20).mean()
gold_vol = (r20 / r20.rolling(250).median()).shift(1)                      # >1 = gold busier than its own year
v = pd.read_parquet('/home/mmoniz/trading-journal/scratch/edge_plan/trade_path_map/vix_daily.parquet'); v = v[v.symbol == 'VIX'].assign(trade_date=lambda x: pd.to_datetime(x.trade_date)).set_index('trade_date').close.sort_index()
vix_prev = v.shift(1)
e6 = daily('6E', '2018-06-01'); usd_trend = (-(e6.c / e6.c.shift(20) - 1)).shift(1)   # >0 = dollar rose over the last 20 sessions
E['net'] = E.pts * 10 - 3.6
E['gold_vol'] = E.date.map(gold_vol); E['vix'] = E.date.map(lambda x: vix_prev.asof(x)); E['usd'] = E.date.map(lambda x: usd_trend.asof(x))
E['with_usd_inverse'] = np.sign(E.usd) == -E.side                           # gold long while the dollar fell, or short while it rose
print('trades', len(E), '| missing context:', int(E[['gold_vol', 'vix', 'usd']].isna().any(axis=1).sum()))
for col, lab in (('gold_vol', "gold's own volatility (20-day range / its year's median)"), ('vix', 'VIX (stocks fear gauge) at the prior close'), ('usd', "dollar's 20-day trend (+ = dollar up)")):
    q = E[col].quantile([1 / 3, 2 / 3]).to_numpy(); b = np.where(E[col] <= q[0], 'low', np.where(E[col] <= q[1], 'mid', 'high'))
    print(f"\n{lab}: cuts {q[0]:.2f} / {q[1]:.2f}")
    for k in ('low', 'mid', 'high'):
        s = E[b == k]; print(f"  {k:>4}: {len(s):>3} trades, net {s.net.mean():+7.2f} a trade, winners {(s.net > 0).mean():.0%}, median {s.net.median():+6.1f}")
s1, s0 = E[E.with_usd_inverse], E[~E.with_usd_inverse]
print(f"\ntrade side vs the dollar: opposite the dollar's trend (the usual gold way) {len(s1)} trades net {s1.net.mean():+.2f}; same way as the dollar {len(s0)} trades net {s0.net.mean():+.2f}")
