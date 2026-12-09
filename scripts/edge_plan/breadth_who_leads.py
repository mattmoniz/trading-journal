"""Who moves first, NQ or the breadth reading? Descriptive lead-lag on the DISCOVERY half only (2016-10-03..2020-12-31; the 2021-2025
half is spent for the breadth_deep_scan family and is not read here). Per session: correlation of NQ's 1-minute return at minute m with
the breadth change at minute m+k, k = -3..+3 (k > 0: NQ first; k < 0: breadth first). Reported as the mean of per-session correlations
with a session-level t. Register row 407 follow-up; logs its look first (hr-023)."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, '/home/mmoniz/trading-journal/scripts/edge_plan')
import breadth_features as BF, breadth_xray as X, breadth_scan as S

look = S.log_look(2, 'Breadth deep scan follow-up: who leads, NQ or breadth (1-minute lead-lag, discovery half only)', '2016-10-03..2020-12-31 NQ cash session')
st = X.nq_minutes(X.nq_raw())
st = st[st.trade_date <= S.DISC_END].sort_values(['trade_date', 'clock'])
st['r'] = st.groupby('trade_date').close.diff()
out = {}
for sym, col, name in (('TICK-NQ', 'mean', 'Nasdaq TICK (minute average)'), ('TICK-NQ', 'last', 'Nasdaq TICK (last print)'), ('NISS-NQ', 'last', 'Nasdaq-100 advance-decline')):
    b = BF.load_minutes(sym, [col]); b = b[b.trade_date <= S.DISC_END].sort_values(['trade_date', 'clock'])
    b['d'] = b.groupby('trade_date')[col].diff()
    m = st[['trade_date', 'clock', 'r']].merge(b[['trade_date', 'clock', 'd']], on=['trade_date', 'clock']).dropna()
    rows = []
    for k in range(-3, 4):
        m['dk'] = m.groupby('trade_date').d.shift(-k)
        c = m.dropna(subset=['dk']).groupby('trade_date').apply(lambda g: np.corrcoef(g.r, g.dk)[0, 1] if len(g) > 60 and g.r.std() > 0 and g.dk.std() > 0 else np.nan).dropna()
        rows.append((k, float(c.mean()), float(c.mean() / (c.std() / np.sqrt(len(c)))), len(c)))
    out[name] = rows
    print(name)
    for k, c, t, n in rows:
        who = 'same minute' if k == 0 else (f'NQ first by {k} min' if k > 0 else f'breadth first by {-k} min')
        print(f'   {who:24s} corr {c:+.3f}  t {t:+7.1f}  sessions {n}')
print('look', look)
