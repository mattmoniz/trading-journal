"""Row 409 audit (cv-020 second method + diagnostics of the confirmed cell; descriptive, logs its look). Does NOT use panel() / ols_t() / same_clock_z():
raw stitched bars, its own rolling median / MAD, group means and a day bootstrap. Both halves side by side.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_close_auction_recheck.py"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_close_auction as CA  # noqa: E402  (constants + log_look only)
import breadth_xray as X  # noqa: E402
import vol_control_held as VH  # noqa: E402

USD, COST = 2.0, 4.0   # one MNQ; 2 dollars commission + 2 ticks each way


def rz(s):
    """(x - median) / (1.4826 * MAD) against the prior 20 sessions (at least 10), written out by hand."""
    v = s.to_numpy(float); out = np.full(len(v), np.nan)
    for i in range(len(v)):
        w = v[max(0, i - 20):i]; w = w[np.isfinite(w)]
        if len(w) >= 10:
            m = np.median(w); out[i] = (v[i] - m) / (1.4826 * np.median(np.abs(w - m)) + 1e-9)
    return pd.Series(out, index=s.index)


def main():
    look = CA.log_look(12, 'Row 409 audit: second-method re-derivation + diagnostics of the confirmed own-return cell (both halves, descriptive)', '2016-10-03..2025-05-16 NQ cash session')
    raw = X.nq_raw(); st = X.nq_minutes(raw); L = X.session_levels(raw); st = st[st.close_clock == 960]
    O, C = st.pivot(index='trade_date', columns='clock', values='open'), st.pivot(index='trade_date', columns='clock', values='close')
    adr = L.adr20.reindex(O.index)
    Be = VH.S.load('ES', '2016-10-01', '2025-05-16', held=False); Xv = VH.X_of(VH.es_daily(Be)).reindex(O.index)
    Sx = Xv.shift(1).rolling(3, min_periods=2).mean(); qh = Sx.rolling(250, min_periods=120).quantile(0.8).shift(1); ql = Sx.rolling(250, min_periods=120).quantile(0.2).shift(1)
    vc = pd.Series(np.where(Sx > qh, -1, np.where(Sx < ql, 1, 0)), index=O.index)
    z = {E: rz((C[E] - O[E]) / adr) for E in (930, 935, 940, 945, 950, 955)}
    rng = np.random.default_rng(11)

    def trades(E, thr=1.0, entry=None, exit_=959, idx=None):
        e = E + 1 if entry is None else entry; side = np.sign(z[E]).where(z[E].abs() >= thr, 0.0)
        T = pd.DataFrame({'side': side, 'pts': side * (C[exit_] - O[e]), 'z': z[E], 'adr': adr, 'vc': vc}).dropna(subset=['pts', 'z'])
        T = T[T.side != 0]; T['usd'] = T.pts * USD - COST
        return T if idx is None else T[(T.index >= idx[0]) & (T.index <= idx[1])]

    for name, win in (('2016-10..2020-12 (search half)', CA.DISC), ('2021-01..2025-05 (untouched half)', CA.CONF)):
        w = (pd.Timestamp(win[0]), pd.Timestamp(win[1])); T = trades(950, idx=w); print(f'\n===== {name}')
        bs = np.array([T.usd.sample(len(T), replace=True, random_state=int(s)).mean() for s in rng.integers(0, 1e9, 5000)])
        print(f'A rule: trades {len(T)}, per trade ${T.usd.mean():.2f}, median ${T.usd.median():.2f}, winners {(T.usd > 0).mean():.2f}, total ${T.usd.sum():.0f}, bootstrap 90% range ${np.quantile(bs, .05):.2f}..${np.quantile(bs, .95):.2f}, p {float((bs <= 0).mean()):.4f}')
        print(f'  before cost: {T.pts.mean():.2f} points a trade = {100 * (T.pts / T.adr).mean():.2f}% of the day range; with 5 dollars cost ${(T.pts * USD - 5).mean():.2f}')
        d = pd.DataFrame({'z': z[950], 'y': C[959] - O[951], 'adr': adr}).dropna(); d = d[(d.index >= w[0]) & (d.index <= w[1])]
        b = pd.cut(d.z, [-np.inf, -2, -1, 1, 2, np.inf], labels=['z<=-2', '-2..-1', 'middle', '1..2', 'z>=2'])
        print('B dose-response, points to the close by size of the 15:50 move:', d.groupby(b, observed=True).y.agg(['size', 'mean']).round(2).to_dict('index'))
        path = [float((T.side * (C[m].reindex(T.index) - O[951].reindex(T.index))).mean()) for m in range(951, 960)]
        print('C path, average signed points after entry at the close of 15:51..15:59:', [round(p, 2) for p in path])
        for lab, kw in (('entry one minute later (15:52 open)', dict(entry=952)), ('exit at the 15:54 close', dict(exit_=954)), ('exit at the 15:57 close', dict(exit_=957))):
            t = trades(950, idx=w, **kw); print(f'D {lab}: trades {len(t)}, per trade ${t.usd.mean():.2f}, winners {(t.usd > 0).mean():.2f}')
        print('E longs:', len(T[T.side > 0]), f'${T[T.side > 0].usd.mean():.2f}', '| shorts:', len(T[T.side < 0]), f'${T[T.side < 0].usd.mean():.2f}')
        print('F same rule at other minutes ($ a trade):', {f'{E // 60}:{E % 60:02d}': (len(t), round(float(t.usd.mean()), 2)) for E in (930, 935, 940, 945, 950, 955) for t in [trades(E, idx=w)]})
        ag = np.where(T.vc == 0, 'vol-control flat', np.where(T.vc == T.side, 'same side as vol-control', 'against vol-control'))
        print('G by the volatility-control side that day:', T.groupby(ag).usd.agg(['size', 'mean']).round(2).to_dict('index'))
        print('H by threshold:', {thr: (len(t), round(float(t.usd.mean()), 2)) for thr in (0.5, 1.0, 1.5, 2.0) for t in [trades(950, thr=thr, idx=w)]})
        print('J by year ($ a trade; % of day range before cost):', {int(k): (len(g), round(float(g.usd.mean()), 2), round(float(100 * (g.pts / g.adr).mean()), 2)) for k, g in T.groupby(T.index.year)})
    print('\nlook', look)


if __name__ == '__main__':
    main()
