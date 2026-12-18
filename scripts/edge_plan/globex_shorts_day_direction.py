"""Row 627 MAP (docs/GLOBEX_SHORTS_DAY_DIRECTION_EXPLORE_20261217.md): does a big overnight fall in which the Globex POC-join shorts are paying say the NQ cash session will
be down? Readings at 09:30 from NQ stitched 1-min bars (stamped at their start) and the live detector's 10-year POC_JOIN fires; outcomes 09:30-16:00 and 10:00-16:00.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/globex_shorts_day_direction.py"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
BARS = os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet')
EVENTS = os.path.join(ROOT, 'scratch', 'edge_plan', 'good_list_r2b', 'events_B2a.parquet')
START, END = '2016-10-07', '2025-05-16'


def sessions():
    b = pd.read_parquet(BARS, columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'])
    b = b[(b.trade_date >= pd.Timestamp('2016-08-01')) & (b.trade_date <= pd.Timestamp(END))].copy()
    et = b.index.tz_convert('America/New_York'); b['hm'] = et.hour * 100 + et.minute
    return session_table(b), b


def session_table(b):
    """Pure: minute bars (open/high/low/close/contract/trade_date and hm = the bar's START as ET hhmm) -> one row a trade date with the 18:00 open, 09:29 close,
    09:30 / 10:00 opens, 15:59 close, ADR20 (mean full-session range of the prior 20 sessions) and ON / R1 / R2 in ADR20 units. Keeps one-contract sessions that
    start at 18:00. Shared with the row 630 vault check (selloff_fall_long_vault.py), so both read the same definitions."""
    g = b.groupby('trade_date')
    S = pd.DataFrame({'nc': g.contract.nunique(), 'hi': g.high.max(), 'lo': g.low.min(), 'o18': g.open.first(), 't18': g.hm.first()})
    for hm, col, f in ((929, 'c0929', 'close'), (930, 'o0930', 'open'), (1000, 'o1000', 'open'), (1559, 'c1559', 'close')):
        x = b[b.hm == hm].groupby('trade_date')[f].last(); S[col] = x
    S['adr'] = (S.hi - S.lo).rolling(20, min_periods=15).mean().shift(1)
    S = S[(S.nc == 1) & (S.t18 == 1800)].dropna(subset=['c0929', 'o0930', 'o1000', 'c1559', 'adr'])
    S['ON'] = (S.c0929 - S.o18) / S.adr; S['R1'] = (S.c1559 - S.o0930) / S.adr; S['R2'] = (S.c1559 - S.o1000) / S.adr
    return S


def fires(S, b):
    e = pd.read_parquet(EVENTS); e = e[e.cell == 'POC_JOIN'].drop(columns=['adr']).copy()   # this script's own ADR20 (full-session ranges)
    t = pd.to_datetime(e.ns, utc=True).dt.as_unit('ms'); e['t'] = t
    et = t.dt.tz_convert('America/New_York'); hm = et.dt.hour * 100 + et.dt.minute
    e = e[(hm >= 1800) | (hm < 929)].copy()                      # Globex fires known by the 09:29 bar's close
    e['px'] = b.close.reindex(e.t).values                        # the fire bar's close (bar stamped at its start; the fire is decided at its close)
    e['td'] = pd.to_datetime(e.trade_date)
    e = e.join(S[['c0929', 'adr']], on='td').dropna(subset=['px', 'c0929'])
    e['pts'] = e.s * (e.c0929 - e.px) / e.adr
    sh = e[e.s == -1].groupby('td').agg(NSHORT=('s', 'size'), SHORTS=('pts', 'sum'))
    lg = e[e.s == 1].groupby('td').agg(NLONG=('s', 'size'), LONGS=('pts', 'sum'))
    return S.join(sh).join(lg).fillna({'NSHORT': 0, 'SHORTS': 0.0, 'NLONG': 0, 'LONGS': 0.0})


def row(lbl, X, cols=('R1', 'R2')):
    out = f'  {lbl:52s} n {len(X):5d}'
    for c in cols:
        x = X[c]; t = x.mean() / (x.std() / np.sqrt(len(x))) if len(x) > 2 else np.nan
        out += f' | {c} {x.mean():+.3f} (t {t:+.1f}) down {100 * (x < 0).mean():3.0f}%'
    return out


def main():
    S, b = sessions(); D = fires(S, b); D = D[(D.index >= pd.Timestamp(START)) & (D.index <= pd.Timestamp(END))]
    adr_now = 637.9
    print(f'NQ sessions {D.index.min().date()}..{D.index.max().date()}: {len(D)}; R in ADR20 units (x {adr_now} ~ points at a 2026-12 day); down = share of sessions with R < 0')
    print(row('all sessions', D))
    D['onq'] = pd.qcut(D.ON, 5, labels=['Q1 biggest fall', 'Q2', 'Q3', 'Q4', 'Q5 biggest rise'])
    print('-- 1. overnight move quintiles (ON = 09:29 close - 18:00 open)')
    for q, X in D.groupby('onq', observed=True): print(row(f'{q} (ON {X.ON.min():+.2f}..{X.ON.max():+.2f})', X))
    half = D.index[len(D) // 2]
    for nm, side, cnt, pay in (('BIG FALL: Globex shorts', 'Q1 biggest fall', 'NSHORT', 'SHORTS'), ('BIG RISE: Globex longs (mirror)', 'Q5 biggest rise', 'NLONG', 'LONGS')):
        X = D[D.onq == side]; P = X[(X[cnt] >= 1) & (X[pay] > 0)]; N = X[~((X[cnt] >= 1) & (X[pay] > 0))]
        print(f'-- 2/3. {nm}: paying at 09:29 vs not (inside the same quintile)')
        print(row('paying', P)); print(row('not paying / none fired', N))
        for c in ('R1', 'R2'):
            print(f'     {c}: paying minus not {P[c].mean() - N[c].mean():+.3f}; halves paying {P[P.index < half][c].mean():+.3f} / {P[P.index >= half][c].mean():+.3f}, '
                  f'not {N[N.index < half][c].mean():+.3f} / {N[N.index >= half][c].mean():+.3f}')
        print(row('  paying, 2+ fires', X[(X[cnt] >= 2) & (X[pay] > 0)]))
    print('-- described: all sessions by whether Globex shorts are paying at 09:29 (any ON)')
    for lbl, m in (('shorts paying', (D.NSHORT >= 1) & (D.SHORTS > 0)), ('shorts losing', (D.NSHORT >= 1) & (D.SHORTS <= 0)), ('no short fired', D.NSHORT == 0)):
        print(row(lbl, D[m]))
    return D


if __name__ == '__main__':
    main()
