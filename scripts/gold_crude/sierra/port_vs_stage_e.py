# Parity of the Sierra study's single-contract logic (port) against stage E's confirmed trades, 2019-01..2025-05-16 (already read; no new outcome look).
import sys, pandas as pd, numpy as np
sys.path.insert(0, '/home/mmoniz/trading-journal/scripts/gold_crude/sierra'); import gold_month_level_port as G
SC = '/home/mmoniz/trading-journal/scratch/stat_model'
E = pd.read_parquet('/home/mmoniz/trading-journal/scratch/gold_crude/stage_e/trades_GC.parquet'); E = E[E.fresh]
roll = pd.read_parquet(f'{SC}/roll_GC.parquet', filters=[('trade_date', '>=', pd.Timestamp('2019-01-01')), ('trade_date', '<=', pd.Timestamp('2025-05-16'))])
rows = []
for (y, m), g in roll.groupby([roll.trade_date.dt.year, roll.trade_date.dt.month]):
    con = g.sort_values('trade_date').contract.iloc[0]          # front on the month's first session
    lo = (pd.Timestamp(y, m, 1) - pd.DateOffset(months=1) - pd.Timedelta(days=2)).tz_localize('America/New_York').tz_convert('UTC')
    hi = min(pd.Timestamp(y, m, 1) + pd.DateOffset(months=1), pd.Timestamp('2025-05-17')).tz_localize('America/New_York').tz_convert('UTC')
    b = pd.read_parquet(f'{SC}/bars_1m/{con}.parquet', columns=['high', 'low', 'close'], filters=[('ts_utc', '>=', lo), ('ts_utc', '<', hi)])
    _, _, fires = G.run(b)
    for f in fires:
        if f['fresh'] and f['month'] == f'{y}-{m:02d}':
            rows.append(dict(date=pd.Timestamp(f['date']), level=f['level'], side=1 if f['side'] == 'LONG' else -1, pts=f['pts'], con=con))
P = pd.DataFrame(rows)
P = P[P.date <= '2025-05-16']
k = ['date', 'level', 'side']
M = E.merge(P, on=k, how='outer', suffixes=('_e', '_p'), indicator=True)
both = M[M._merge == 'both']
print('stage E fresh trades', len(E), '| study port fresh fires', len(P), '| same date+level+side', len(both), '| only stage E', int((M._merge == 'left_only').sum()), '| only port', int((M._merge == 'right_only').sum()))
print('of the shared: points equal within 0.15', int((np.abs(both.pts_e - both.pts_p) <= 0.15).sum()), 'of', len(both))
net = lambda s: (s * 10 - 3.6)
print(f"net a trade: stage E {net(E.pts).mean():+.2f} on {len(E)} | study port {net(P.pts).mean():+.2f} on {len(P)}")
print(M[M._merge != 'both'][k + ['pts_e', 'pts_p', 'con', '_merge']].to_string())
