#!/usr/bin/env python3
"""Row 506 audit (cv-020): a second derivation of the overnight-drift trade lists that shares no code with overnight_drift.py or screen_lib. The other bar store
(scratch/stat_model), New York wall-clock strings, plain per-session loops. Written by Claude before seeing the first script, run only after that script's one run.
  OD   long: open of the first bar starting 02:00..02:04 New York -> open of the first bar starting 03:00..03:04, every night.
  BtD  long: 01:30..01:34 -> 03:30..03:34, only when the previous trading day's sum(ask_volume - bid_volume) / sum(volume) over bars starting 15:15..16:14 is below 0.
Compares its lists with the saved ones (scratch/edge_plan/overnight_drift/trades_{root}_{OD,BtD}.parquet) and prints counts only: no average is computed here.
Usage: overnight_drift_audit.py NQ|ES   (the ledger look for the audit is logged by the caller first)."""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')); STORE = os.path.join(ROOT, 'scratch', 'stat_model'); SAVED = os.path.join(ROOT, 'scratch', 'edge_plan', 'overnight_drift')
LO, HI = pd.Timestamp('2016-09-01'), pd.Timestamp('2025-05-16')          # explore years only; the filter sits in the parquet read


def first_open(g, a, b):
    """Open and time of the first bar whose New York clock is in [a, b] (strings HH:MM), or None."""
    m = g[(g.hm >= a) & (g.hm <= b)]
    return (None, None) if m.empty else (float(m.open.iloc[0]), m.index[0])


def derive(root):
    d = pd.read_parquet(os.path.join(STORE, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'volume', 'bid_volume', 'ask_volume', 'trade_date'], filters=[('trade_date', '>=', LO), ('trade_date', '<=', HI)])
    assert pd.to_datetime(d.trade_date).max() <= HI; d = d.sort_index(); d['hm'] = d.index.tz_convert('America/New_York').strftime('%H:%M'); d['day'] = pd.to_datetime(d.trade_date)
    thin = pd.read_parquet(os.path.join(STORE, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(thin[thin.thin_front.astype(bool)].trade_date))
    od, btd, prev = [], [], None                                           # prev = (day, rsv, contract at its close hour)
    for day, g in d.groupby('day', sort=True):
        con = g.contract[(g.hm >= '01:30') & (g.hm <= '03:34')]; night_con = con.iloc[0] if len(con) else None; one_con = len(con) > 0 and con.nunique() == 1
        if day not in thin and one_con:
            e, et = first_open(g, '02:00', '02:04'); x, xt = first_open(g, '03:00', '03:04')
            if e is not None and x is not None: od.append((day, et, e, xt, x, x - e, np.nan))
            if prev is not None and prev[1] is not None and prev[1] < 0 and prev[2] == night_con:
                e, et = first_open(g, '01:30', '01:34'); x, xt = first_open(g, '03:30', '03:34')
                if e is not None and x is not None: btd.append((day, et, e, xt, x, x - e, prev[1]))
        c = g[(g.hm >= '15:15') & (g.hm <= '16:14')]; v = float(c.volume.sum())
        prev = (day, (float((c.ask_volume - c.bid_volume).sum()) / v) if v > 0 else None, c.contract.iloc[-1] if len(c) else None)
    cols = ['day', 'entry_ts', 'entry', 'exit_ts', 'exit', 'move_pts', 'rsv']
    return pd.DataFrame(od, columns=cols), pd.DataFrame(btd, columns=cols)


def compare(mine, saved, name):
    a = mine.set_index('day'); b = saved.assign(day=pd.to_datetime(saved.day)).set_index('day'); both = a.index.intersection(b.index)
    eq = np.isclose(a.loc[both, 'entry'], b.loc[both, 'entry']) & np.isclose(a.loc[both, 'exit'], b.loc[both, 'exit'])
    print(f'{name}: mine {len(a)}, saved {len(b)}, nights in both {len(both)}, entry and exit prices equal {int(eq.sum())}, only mine {len(a.index.difference(b.index))}, only saved {len(b.index.difference(a.index))}')
    for lab, ix in (('only mine', a.index.difference(b.index)), ('only saved', b.index.difference(a.index)), ('prices differ', both[~eq])):
        if len(ix): print(f'   {lab}, first 8: ' + ', '.join(str(x.date()) for x in ix[:8]))
    if 'rsv' in b.columns and name.endswith('BtD') and len(both): print(f'   closing imbalance equal on {int(np.isclose(a.loc[both, "rsv"], b.loc[both, "rsv"], atol=1e-9).sum())} of {len(both)}')
    return len(a) == len(b) == len(both) == int(eq.sum())


if __name__ == '__main__':
    root = sys.argv[1]; assert root in ('NQ', 'ES'); od, btd = derive(root); ok = True
    for name, mine in (('OD', od), ('BtD', btd)):
        p = os.path.join(SAVED, f'trades_{root}_{name}.parquet'); assert os.path.exists(p), f'run overnight_drift.py first ({p})'; ok &= compare(mine, pd.read_parquet(p), f'{root} {name}')
    print('ALL EQUAL' if ok else 'DIFFERENCES: see above'); sys.exit(0 if ok else 2)
