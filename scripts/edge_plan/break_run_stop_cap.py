"""Row 633 EXPLORE (the user 2026-12-17 10:05: "What if we do a 200 loss limit on the breakrun setup"): break and run with a $200 loss limit on one MNQ.
At today's full-session ADR20 (872.1 pts, 2026-12-16, the book's own range function) $200 = 99 points after the $2 round trip = 0.1135 ADR20.
Arms on the saved cash-hours break book (ON_BO + IB_BO, 4,063 trades, 2016-10-07..2025-05-16; history already read for this trade, rows 325 / 394):
  BASE   stop 0.25 x D (live rule)
  TIGHT  stop = min(0.25 x D, 0.1135 ADR20): always traded, the stop pulled in when it would lose more than $200
  SKIP   only trades whose 0.25 x D stop is already <= 0.1135 ADR20 (a cap that refuses the trade)
Same entries, targets, fills and the close exit as GBR.trades (stop moved away from the entry to the tick grid). Dollars at today's ADR20, one MNQ, $2 round trip.
Run: scripts/msm/guard.sh 2500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_stop_cap.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import globex_break_run as GBR  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BOOK = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_more_trades', 'trades_NQ_BASE_with.parquet')
ADR_NOW, CAP_USD, COST = 872.1, 200.0, 2.0
CAP = (CAP_USD - COST) / 2.0 / ADR_NOW                        # 0.1135 ADR20
CUTOFF_NS = pd.Timestamp('2025-05-16 23:59:59', tz='UTC').value


def trades_capped(B, E, cap_frac):
    """GBR.trades with the stop distance = min(0.25 D, cap_frac x the row's ADR20); otherwise identical (same fills, grid, close exit)."""
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); a = np.searchsorted(ns, E.ns.to_numpy()) + 1; b = np.searchsorted(ns, E.end_ns.to_numpy()) + 1
    n_ev = len(E); code, gross, risk = (np.full(n_ev, np.nan) for _ in range(3)); dd, HH, LL, AD = E.d.to_numpy(), E.H.to_numpy(), E.L.to_numpy(), E.adr.to_numpy()
    for n in range(n_ev):
        i0, i1, d = a[n], b[n], dd[n]
        if i0 >= i1: continue
        e = float(o[i0]); D = d * ((HH[n] if d == 1 else LL[n]) - e)
        if D <= 0: continue
        side = -d; sd = min(GBR.F * D, cap_frac * AD[n]) if cap_frac is not None else GBR.F * D
        tg = GBR.grid(e + side * D, side == 1); stp = GBR.grid(e - side * sd, side != 1)
        hs = (l[i0:i1] <= stp) if side == 1 else (h[i0:i1] >= stp); ht = (h[i0:i1] >= tg) if side == 1 else (l[i0:i1] <= tg)
        fs, ft = (int(np.argmax(hs)) if hs.any() else GBR.BIG), (int(np.argmax(ht)) if ht.any() else GBR.BIG)
        if fs <= ft and fs < GBR.BIG: code[n] = -1; px = min(stp, o[i0 + fs]) if side == 1 else max(stp, o[i0 + fs])
        elif ft < fs: code[n] = 1; px = max(tg, o[i0 + ft]) if side == 1 else min(tg, o[i0 + ft])
        else: code[n] = 0; px = c[i1 - 1]
        gross[n], risk[n] = side * (px - e), abs(e - stp)
    return E.assign(code=code, gross=gross, risk=risk)


def usd(Z):
    return (Z.gross / Z.adr * ADR_NOW * 2.0 - COST).to_numpy(float)


def summary(nm, Z):
    u = usd(Z); d = pd.to_datetime(Z.trade_date); day = pd.Series(u, index=d).groupby(level=0).sum(); eq = day.cumsum(); dd = float((eq - eq.cummax()).min())
    half = d < pd.Timestamp('2021-01-01')
    worst_trade = float(u.min()); t = u.mean() / (u.std(ddof=1) / np.sqrt(len(u)))
    return dict(arm=nm, n=len(Z), stop_out=round(float((Z.code == -1).mean()), 3), target=round(float((Z.code == 1).mean()), 3), per_trade=round(float(u.mean()), 2), t=round(float(t), 2),
                total=round(float(u.sum())), max_dd=round(dd), worst_trade=round(worst_trade), halves=[round(float(u[half.values].mean()), 2), round(float(u[~half.values].mean()), 2)],
                longest_losing_run=int(max((len(x) for x in ''.join('L' if v < 0 else 'W' for v in u).split('W')), default=0)), worst_month=round(float(pd.Series(u, index=d.values).groupby(d.dt.to_period('M').values).sum().min())), by_cell={k: round(float(usd(g).mean()), 2) for k, g in Z.groupby('cell')},
                by_side={('long' if k == 1 else 'short'): round(float(usd(g).mean()), 2) for k, g in Z.groupby(-Z.d)})


def main():
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='break_run_stop_cap_20261217', dataWindow='NQ 2016-10-07..2025-05-16 (break book, already read)', kind='EXPLORE', tests=2,
                        label='row 633: break and run with a $200 loss limit (stop pulled in / trade skipped) vs the live 0.25 D stop', script='scripts/edge_plan/break_run_stop_cap.py',
                        claimSlug='break_run_stop_cap_20261217', ref='register row 633 explore c (longs ON, streaks)'))], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    print('look', json.loads(r.stdout.strip().splitlines()[-1])['id'], f'cap {CAP:.4f} ADR20 = {CAP * ADR_NOW:.1f} pts today', flush=True)
    E = pd.read_parquet(BOOK); E = E[E.cell.isin(['IB_BO', 'ON_BO'])].sort_values('ns').reset_index(drop=True)
    B = V.frame('NQ', 'calib'); B = B[B.ns <= CUTOFF_NS].reset_index(drop=True)
    base = trades_capped(B, E, None); assert np.allclose(base.gross, E.gross, equal_nan=True) and np.array_equal(base.code, E.code), 'base does not reproduce the saved book'
    tight = trades_capped(B, E, CAP); skip = base[(GBR.F * E.dist / E.adr) <= CAP + 1e-12]
    print('base reproduces the saved book: OK; share of trades whose live stop is already <= $200 today:', round(len(skip) / len(base), 3), flush=True)
    for nm, Z in (('BASE 0.25 D', base), ('TIGHT min(0.25 D, $200)', tight), ('SKIP if stop > $200', skip), ('BASE on the SKIP days', base.loc[skip.index])):
        print(json.dumps(summary(nm, Z)), flush=True)
    L = E.d.to_numpy() == -1                                     # side = -d: a long is a break of the HIGH (d = -1)
    ON = (E.cell == 'ON_BO').to_numpy()
    for nm, Z in (('LONGS BASE', base[L]), ('LONGS TIGHT $200', tight[L]), ('LONGS ON-break BASE', base[L & ON]), ('LONGS ON-break TIGHT $200', tight[L & ON])):
        print(json.dumps(summary(nm, Z)), flush=True)
    rec = E[pd.to_datetime(E.trade_date) >= pd.Timestamp('2023-01-01')]
    print('recent 2023-01..2025-05 (described):', json.dumps({nm: summary(nm, Z.loc[Z.index.isin(rec.index)])['per_trade'] for nm, Z in (('base', base), ('tight', tight))}), flush=True)
    print('live stop in $ today (0.25 D at ADR 872): median', round(float((GBR.F * E.dist / E.adr * ADR_NOW * 2).median())), 'p25', round(float((GBR.F * E.dist / E.adr * ADR_NOW * 2).quantile(.25))),
          'p75', round(float((GBR.F * E.dist / E.adr * ADR_NOW * 2).quantile(.75))), flush=True)


if __name__ == '__main__':
    main()
