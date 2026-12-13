# Look 1341 (describe only). Scale-out blends on the saved break-and-run book (row 398 table): per trade, a k-of-n scale-out is exactly the weighted
# average of each contract's own outcome (same path, same fills), shown per ONE-contract equivalent so it compares with today's single MNQ.
import pandas as pd, numpy as np
m = pd.read_parquet('/home/mmoniz/trading-journal/scratch/edge_plan/break_run_context_table/market_entry.parquet')
V = {'A today: hold all': m.u_hold,
     'B 2 of 5 off at +1R, 3 keep the stop': 0.4 * m.u_bank + 0.6 * m.u_hold,
     'C 2 of 5 off at +1R, 3 stop to entry': 0.4 * m.u_bank + 0.6 * m.u_be,
     'D 1 of 2 off at +1R, 1 stop to entry': 0.5 * m.u_bank + 0.5 * m.u_be,
     'E all: stop to entry at +1R (row 398)': m.u_be,
     'F all off at +1R': m.u_bank}
rows = []
for k, u in V.items():
    d = u.groupby(m.trade_date).sum(); eq = d.cumsum(); w20 = d.rolling(20).sum().min()
    h1 = u[m.trade_date < '2021-01-01'].mean(); h2 = u[m.trade_date >= '2021-01-01'].mean()
    rows.append(dict(variant=k, per_trade=u.mean(), per_day=d.mean(), day_sd=d.std(), worst_trade=u.min(), worst_20d=w20, deepest_drop=(eq - eq.cummax()).min(),
                     losing_days=(d < 0).mean(), win_trades=(u > 0).mean(), money_per_sd=d.mean() / d.std(), h1=h1, h2=h2,
                     reached1R_ended_red=((u < 0) & m.trig).sum() / m.trig.sum()))
R = pd.DataFrame(rows).set_index('variant')
pd.set_option('display.width', 250); print(R.round(3).to_string())
print('n trades', len(m), 'days', m.trade_date.nunique(), 'reached +1R close', int(m.trig.sum()))
