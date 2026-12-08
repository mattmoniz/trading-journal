"""Register row 387 (family break_retest_long_watch_20261208; plan docs/BREAK_RETEST_LONG_WATCH_PREREG_20261208.md). The user 2026-12-07: "I think retests may work better for
longs" / "Yea wire it in". A paper WATCH log, no orders: break and run's own UP breaks, entered on a retest of the broken high (row 386's retest arm, imported unchanged).
Rebuilt from bars on every run (deterministic), completed cash sessions from FORWARD_FROM. Not blind, not evidence, decides nothing.
  log   after a close: rebuild the log file (prints counts only)
  dry   wiring check on the last sessions BEFORE FORWARD_FROM: counts only, no result printed
  show  the watch log (the retest trade's rows and totals; the market-entry twin's dollars stay hidden until break and run's own read, section 4)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_retest_long_forward.py log|dry|show"""
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import break_run_forward as BRF  # noqa: E402   (HIST_FROM, completed, the windowed held-back-safe load, row 325's book)
import expand_retest as X  # noqa: E402          (retest: the frozen arm)

FORWARD_FROM, CHECK_BY, WAIT = '2026-12-08', '2027-01-19', 30
FAMILY = CLAIM = 'break_retest_long_watch_20261208'; PREREG = 'docs/BREAK_RETEST_LONG_WATCH_PREREG_20261208.md'
OUT = os.path.join(BRF.ROOT, 'scratch', 'edge_plan', 'break_retest_long_forward'); LOG, MARK = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'look.txt')
USD_PT, COST_PTS = BRF.USD_PT, BRF.COST_PTS


def build(first_day, last_day=None):
    B = BRF.OHF.load_window(BRF.SYM, BRF.HIST_FROM, pd.Timestamp(datetime.date.today())); assert B is not None, 'no bars'
    through = pd.Timestamp(B.trade_date.max()).date().isoformat(); _, Z, _, _, _ = BRF.OYC.book(B); td = pd.to_datetime(Z.trade_date)
    keep = (td >= pd.Timestamp(first_day)) & td.isin(BRF.completed(B)) & np.isfinite(Z.gross.to_numpy(float)) & (Z.side.to_numpy(float) == 1.0)
    if last_day is not None:
        keep &= td <= pd.Timestamp(last_day)
    Z = Z[keep].sort_values('ns').reset_index(drop=True)
    if not len(Z):
        return Z.assign(fill=[], r_entry=[], r_code=[], r_gross=[], r_risk=[], r_wait=[]), through
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); f, e, cd, g, rk, wb = X.retest(ns, o, h, l, c, Z, wait=WAIT)
    return Z.assign(fill=f, r_entry=e, r_code=cd, r_gross=g, r_risk=rk, r_wait=wb), through


def log():
    os.makedirs(OUT, exist_ok=True); Z, through = build(FORWARD_FROM)
    Z[['trade_date', 'cell', 'ns', 'H', 'L', 'adr', 'entry', 'gross', 'fill', 'r_entry', 'r_code', 'r_gross', 'r_risk', 'r_wait']].rename(columns={'entry': 'twin_entry', 'gross': 'twin_gross'}).to_parquet(LOG)
    print(json.dumps(dict(bars_through=through, since=FORWARD_FROM, long_breaks=int(len(Z)), retest_fills=int(Z.fill.sum()) if len(Z) else 0, check_by=CHECK_BY)))


def dry(last_n=8):
    Z, through = build('2026-11-01', (pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)).date().isoformat()); d = sorted(pd.to_datetime(Z.trade_date).unique())[-last_n:]; Z = Z[pd.to_datetime(Z.trade_date).isin(d)]
    print(json.dumps(dict(bars_through=through, sessions_checked=len(d), long_breaks=int(len(Z)), retest_fills=int(Z.fill.sum()), fills_have_entry_and_code=bool(np.isfinite(Z.r_entry[Z.fill]).all() and np.isfinite(Z.r_code[Z.fill]).all()),
                          fill_at_or_below_the_high=bool((Z.r_entry[Z.fill] <= Z.H[Z.fill]).all()))))


def show():
    assert os.path.exists(LOG), 'no log yet: run the log stage after a close'
    if not os.path.exists(MARK):
        lk = X.L.log_look(dict(family=FAMILY, dataWindow=f'{FORWARD_FROM}.. NQ forward, paper watch log (no orders)', kind='EXPLORE', tests=0, script='scripts/edge_plan/break_retest_long_forward.py', prereg=PREREG, claimSlug=CLAIM,
                               ref='register row 387', label='row 387: the long-only retest trade, an open paper watch log beside break and run (the user asked to see it); not evidence, decides nothing', notes={'reads': 'the watch log, on request'}))
        assert lk is not None, 'the look was not logged: nothing is shown'; open(MARK, 'w').write(str(lk))
    Z = pd.read_parquet(LOG)
    if not len(Z):
        sys.exit('no long breaks logged yet (the log counts completed sessions from its start; run `log` after a close)')
    F = Z[Z.fill.astype(bool)].copy(); F['usd'] = USD_PT * (F.r_gross - COST_PTS); twin_open = os.path.exists(BRF.READ_PATH) or datetime.date.today().isoformat() > BRF.READ_BY
    print(f'long breaks {len(Z)} | retest fills {len(F)} | since {FORWARD_FROM} | a watch log: not evidence')
    for z in F.itertuples(index=False):
        print(f"  {pd.Timestamp(z.trade_date).date()} {z.cell:6s} in {z.r_entry:.2f} {'target' if z.r_code == 1 else 'stop' if z.r_code == -1 else 'close'} {z.usd:+.0f} dollars")
    if len(F):
        print(f'retest trade: {F.usd.sum():+.0f} dollars on {len(F)} filled, {F.usd.mean():+.1f} a trade, {(F.r_gross > 0).mean():.0%} winners')
    print('market-entry twin: ' + (f'{(USD_PT * (Z.twin_gross - COST_PTS)).sum():+.0f} dollars on {len(Z)}' if twin_open else f"{len(Z)} trades, dollars hidden until break and run's own read ({BRF.READ_BY})"))


if __name__ == '__main__':
    {'log': log, 'dry': dry, 'show': show}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
