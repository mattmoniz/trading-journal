"""Row 410 audit (cv-020 second method for N1, the closing-auction minute on ES; descriptive, logs its look). Does NOT use root_panel() / ols_t() /
same_clock_z() / session_levels(): raw stitched ES bars, its own cash-session range, its own rolling median / MAD, group means and a bootstrap.
Both halves side by side, one MES (5 dollars a point), cost 7 dollars (2 commission + 2 ticks each way) and 4.50 (1 tick each way).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/close_auction_nuances_recheck.py"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402  (paths + the research window only)
import breadth_close_auction as CA  # noqa: E402  (constants + log_look only)

CA.FAMILY, CA.PREREG = 'close_auction_nuances_20261209', 'docs/CLOSE_AUCTION_NUANCES_PREREG_20261209.md'
USD, COST, COST_1T = 5.0, 7.0, 4.5


def rz(s):
    """(x - median) / (1.4826 * MAD) against the prior 20 sessions (at least 10), written out by hand."""
    v = s.to_numpy(float); out = np.full(len(v), np.nan)
    for i in range(len(v)):
        w = v[max(0, i - 20):i]; w = w[np.isfinite(w)]
        if len(w) >= 10:
            m = np.median(w); out[i] = (v[i] - m) / (1.4826 * np.median(np.abs(w - m)) + 1e-9)
    return pd.Series(out, index=s.index)


def main():
    look = CA.log_look(4, 'Row 410 audit: second-method re-derivation of N1 (ES own 15:50 move -> 15:51..15:59) + cost sensitivity (both halves, descriptive)', '2016-10-03..2025-05-16 ES cash session')
    st = pd.read_parquet(os.path.join(BF.SM, 'stitched_1m_ES.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
    et = st.index.tz_convert('America/New_York').tz_localize(None); st = st.assign(et=et, clock=et.hour * 60 + et.minute); st['trade_date'] = pd.to_datetime(st['trade_date'])
    st = st[(st.trade_date >= BF.START) & (st.et <= BF.END) & (st.clock >= 570) & (st.clock < 960) & (st.et.dt.normalize() == st.trade_date)]
    g = st.groupby('trade_date'); full = (g.clock.min() == 570) & (g.clock.max() == 959) & (g.contract.nunique() == 1)          # full cash sessions on one contract
    st = st[st.trade_date.isin(full[full].index)]; g = st.groupby('trade_date')
    adr = (g.high.max() - g.low.min()).rolling(20, min_periods=10).mean().shift(1)                                           # the prior 20 cash-session ranges
    O, C = st.pivot(index='trade_date', columns='clock', values='open'), st.pivot(index='trade_date', columns='clock', values='close')
    z = rz((C[950] - O[950]) / adr.reindex(O.index)); side = np.sign(z).where(z.abs() >= 1, 0.0)
    T = pd.DataFrame({'side': side, 'pts': side * (C[959] - O[951]), 'adr': adr.reindex(O.index)}).dropna(); T = T[T.side != 0]; T['usd'] = T.pts * USD - COST
    rng = np.random.default_rng(13)
    for name, win in (('2016-10..2020-12 (search half)', CA.DISC), ('2021-01..2025-05 (confirmation half)', CA.CONF)):
        t = T[(T.index >= pd.Timestamp(win[0])) & (T.index <= pd.Timestamp(win[1]))]; print(f'\n===== {name}')
        bs = np.array([t.usd.sample(len(t), replace=True, random_state=int(s)).mean() for s in rng.integers(0, 1e9, 5000)])
        print(f'one MES at 7 dollars: trades {len(t)}, per trade ${t.usd.mean():.2f}, median ${t.usd.median():.2f}, winners {(t.usd > 0).mean():.2f}, total ${t.usd.sum():.0f}, bootstrap 90% range ${np.quantile(bs, .05):.2f}..${np.quantile(bs, .95):.2f}')
        print(f'  before cost: {t.pts.mean():.3f} points = ${(t.pts * USD).mean():.2f} a trade = {100 * (t.pts / t.adr).mean():.2f}% of the day range; at 4.50 dollars (1 tick each way) ${(t.pts * USD - COST_1T).mean():.2f}')
        print(f'  average ES day range on trade days: {t.adr.mean():.1f} points = ${t.adr.mean() * USD:.0f} on one MES; the 7 dollar cost is {100 * COST / (t.adr.mean() * USD):.2f}% of it')
        print('  by year ($ a trade at 7; % of the day range before cost):', {int(k): (len(v), round(float(v.usd.mean()), 2), round(float(100 * (v.pts / v.adr).mean()), 2)) for k, v in t.groupby(t.index.year)})
        print('  longs:', len(t[t.side > 0]), f'${t[t.side > 0].usd.mean():.2f}', '| shorts:', len(t[t.side < 0]), f'${t[t.side < 0].usd.mean():.2f}')
    print('\nlook', look)


if __name__ == '__main__':
    main()
