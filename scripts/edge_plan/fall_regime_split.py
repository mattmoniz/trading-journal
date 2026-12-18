"""Row 629 MAP (docs/FALL_REGIME_SPLIT_EXPLORE_20261217.md): after a big overnight fall, does a causal regime read at 09:29 (VIX9D / VIX >= 1; NQ below its 50-session
average; NQ 20-session change < 0) separate "keeps falling" from "bounces" in the cash session? Mirror on big rises. EXPLORE 2016-10-07..2025-12-31 only.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/fall_regime_split.py"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import globex_shorts_day_direction as G  # noqa: E402
from zn_auction_concession import iv_close  # noqa: E402

START, END = '2016-10-07', '2025-12-31'; ADR_NOW = 637.9


def chained_index(S, b):
    """A chained cash-close index that never crosses a roll gap: day-to-day close change inside one contract, the session's own move on a contract change."""
    ct = b.groupby('trade_date').contract.first().reindex(S.index)
    prev_c = S.c1559.shift(1); same = ct.eq(ct.shift(1))
    r = np.where(same, S.c1559 / prev_c - 1.0, S.c1559 / S.o18 - 1.0)
    return pd.Series(np.cumprod(1.0 + np.nan_to_num(r)), index=S.index)


def dd_from_high(idx, n=252, min_periods=200):
    """A1: real sell-off stretches = the PRIOR close's drawdown from the highest prior close of the last n sessions (known before the session opens)."""
    return idx.shift(1) / idx.shift(1).rolling(n, min_periods=min_periods).max() - 1.0


def table():
    G.END = END
    S, b = G.sessions()
    idx = chained_index(S, b)
    S['B_down50'] = (idx.shift(1) < idx.shift(1).rolling(50, min_periods=40).mean()).astype(float).where(idx.shift(1).rolling(50, min_periods=40).mean().notna())
    S['C_down20'] = (idx.shift(1) < idx.shift(21)).astype(float).where(idx.shift(21).notna())
    dd = dd_from_high(idx)
    S['dd'] = dd; S['D_dd10'] = (dd <= -0.10).astype(float).where(dd.notna()); S['D_dd15'] = (dd <= -0.15).astype(float).where(dd.notna())
    v9, vx = iv_close('VIX9D'), iv_close('VIX'); ratio = (v9 / vx).dropna()
    pos = ratio.index.searchsorted(S.index, 'left') - 1                       # last close strictly before the session date
    S['A_stress'] = np.where(pos >= 0, (ratio.values[np.clip(pos, 0, None)] >= 1.0).astype(float), np.nan)
    S = S[(S.index >= pd.Timestamp(START)) & (S.index <= pd.Timestamp(END))].copy()
    lo, hi = S.ON.quantile(0.2), S.ON.quantile(0.8)
    S['kind'] = np.where(S.ON <= lo, 'fall', np.where(S.ON >= hi, 'rise', 'other'))
    return S, lo, hi


def cell(X):
    if len(X) < 5: return f'n {len(X):4d} (too few)'
    out = f'n {len(X):4d}'
    for c in ('R1', 'R2'):
        x = X[c]; t = x.mean() / (x.std() / np.sqrt(len(x)))
        out += f' | {c} {x.mean():+.3f} ({x.mean() * ADR_NOW:+5.0f} pts) t {t:+.1f} down {100 * (x < 0).mean():3.0f}%'
    return out


def main():
    S, lo, hi = table(); half = S.index[len(S) // 2]
    print(f'NQ sessions {S.index.min().date()}..{S.index.max().date()}: {len(S)}; big fall ON <= {lo:+.2f} ADR20 ({(S.kind == "fall").sum()}), big rise >= {hi:+.2f} ({(S.kind == "rise").sum()})')
    print('all big falls      ', cell(S[S.kind == 'fall'])); print('all big rises      ', cell(S[S.kind == 'rise'])); print('all sessions       ', cell(S))
    for col, on_lbl, off_lbl in (('A_stress', 'VIX9D/VIX >= 1 (stress)', 'VIX9D/VIX < 1 (calm)'), ('B_down50', 'below 50-day avg', 'above 50-day avg'),
                                 ('C_down20', '20-day change < 0', '20-day change >= 0')):
        print(f'\n-- {col}: share of sessions flagged {S[col].mean():.0%}')
        for kind in ('fall', 'rise'):
            for flag, lbl in ((1.0, on_lbl), (0.0, off_lbl)):
                X = S[(S.kind == kind) & (S[col] == flag)]
                print(f'  big {kind:4s} | {lbl:26s} {cell(X)}')
                print(f'  {"":9s}   halves R2 {X[X.index < half].R2.mean():+.3f} (n {int((X.index < half).sum())}) / {X[X.index >= half].R2.mean():+.3f} (n {int((X.index >= half).sum())})')
    return S


def drawdown():
    """A1: big-fall days in sell-off stretches (D_dd10 / D_dd15) and a per-stretch listing (described)."""
    S, lo, hi = table(); half = S.index[len(S) // 2]
    print(f'NQ {S.index.min().date()}..{S.index.max().date()}; big fall ON <= {lo:+.2f} ADR20; all big falls ' + cell(S[S.kind == 'fall']))
    for col, lbl in (('D_dd10', '>= 10% below 1-year high'), ('D_dd15', '>= 15% below 1-year high')):
        print(f'-- {col}: {S[col].mean():.0%} of sessions')
        for flag, nm in ((1.0, lbl), (0.0, 'not')):
            X = S[(S.kind == 'fall') & (S[col] == flag)]
            print(f'  big fall | {nm:26s} {cell(X)}  halves R2 {X[X.index < half].R2.mean():+.3f} / {X[X.index >= half].R2.mean():+.3f}')
        X = S[(S.kind == 'rise') & (S[col] == 1.0)]; print(f'  big rise | {lbl:26s} {cell(X)}')
    print('-- stretches (consecutive >= 10% drawdown sessions, gaps <= 5 merged): big-fall days inside each')
    on = S.D_dd10 == 1.0; ix = np.flatnonzero(on.values); runs = []
    for i in ix:
        if runs and i - runs[-1][1] <= 6: runs[-1][1] = i
        else: runs.append([i, i])
    for a, b in runs:
        X = S.iloc[a:b + 1]; F = X[X.kind == 'fall']
        if len(X) < 10: continue
        r2 = F.R2.mean() if len(F) else np.nan
        print(f'  {X.index[0].date()} .. {X.index[-1].date()}  sessions {len(X):4d}  worst dd {X.dd.min():+.0%}  big falls {len(F):3d}  R2 {r2:+.3f} ({r2 * ADR_NOW:+5.0f} pts)  '
              f'down {100 * (F.R2 < 0).mean() if len(F) else float("nan"):3.0f}%  all-day R2 mean {X.R2.mean():+.3f}')


if __name__ == '__main__':
    drawdown() if sys.argv[1:2] == ['drawdown'] else main()
