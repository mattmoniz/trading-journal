"""Trade-flow cue: the cue tables (docs/TRADE_FLOW_CUE_PREREG_20261130.md section 2). OUTCOME-BLIND: decision fields only;
nothing after a cue's decision time is read; prints counts only.
- Tell fires: the research V1 tell fires (scripts/amt_vbars/trades_V1_explore.csv, 1,760 fires 2023-04..2025-05; the live code
  was parity-tested against this research on 34 days). Only decision columns are read (date, ei, sig, dir, risk, fb); the
  decision time is the entry bar's start and the entry price its open (the 500-volume research bars, scratch/volbars500_full).
- Long liquidity pulls: every RTH onset of the live detector's research code (scripts/vacuum_sim capitulation_replay_lib
  .build_events, the same chain the live shadow uses), with the live `taken` rule (one position at a time per track, 30-bar
  hold); decision = the signal bar's end, entry = the next bar's open. Parity: taken RTH onsets vs the live taken fires
  (scratch/j53_onsets_dump.csv, decision columns date / s / sod_a only) on the overlapping 2026 dates.
Usage: scratch/.venv/bin/python scripts/trade_flow_cue/build_cues.py  -> scratch/trade_flow_cue/{tell,pull}_cues.parquet"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'amt_vbars'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
import capitulation_replay_lib as L_  # noqa: E402
import vbars as V  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'trade_flow_cue')
HOLD = 30                     # scripts/vacuum_live/shadow.py HOLD (30-bar hold, one position at a time per track)
SOD_OFFSET = 21600            # ET second of day -> seconds since the 18:00 open
TELL_COLS = ['date', 'ei', 'sig', 'dir', 'risk', 'fb']     # decision fields only (no xj / reason / broke / pts / net / mfe)


def tell_cues():
    T = pd.read_csv(os.path.join(ROOT, 'scripts', 'amt_vbars', 'trades_V1_explore.csv'), usecols=TELL_COLS)
    rows = []
    for d, g in T.groupby('date'):
        S = V.load_session(d)
        for r in g.itertuples(index=False):
            rows.append(dict(date=d, ei=int(r.ei), sig=int(r.sig), dir=int(r.dir), risk=float(r.risk), fb=bool(r.fb),
                             t_e=float(S['start'][r.ei]), sig_end=float(S['end'][r.sig]), entry=float(S['o'][r.ei])))
    return pd.DataFrame(rows).sort_values(['date', 't_e']).reset_index(drop=True)


def pull_cues():
    ev = L_.build_events()
    R = pd.DataFrame([dict(date=e['date'], k=int(e['k']), dir=int(e['dir']), t_e=float(e['t']), entry=float(e['o1']), corpus=e['corpus'], flag=e['flag'])
                      for e in ev if e['track'] == 'RTH'])
    R = R.sort_values(['date', 'k']).reset_index(drop=True)
    taken = np.zeros(len(R), bool)
    for d, g in R.groupby('date', sort=False):
        lock = 0
        for i, k in zip(g.index, g.k):
            if k >= lock:
                taken[i] = True
                lock = k + HOLD
    R['taken'] = taken
    return R


def parity(R):
    J = pd.read_csv(os.path.join(ROOT, 'scratch', 'j53_onsets_dump.csv'), usecols=['date', 's', 'sod_a'])
    J['t'] = J.sod_a + SOD_OFFSET
    both = sorted(set(J.date) & set(R.date))
    m = n_live = n_res = 0
    for d in both:
        a = J[J.date == d]
        b = R[(R.date == d) & R.taken]
        n_live += len(a)
        n_res += len(b)
        for s, t in zip(a.s, a.t):
            m += int(((b.dir == s) & ((b.t_e - t).abs() <= 1.0)).any())
    return dict(dates=len(both), live_taken=n_live, research_taken=n_res, live_matched=m)


def main():
    os.makedirs(OUT, exist_ok=True)
    F = tell_cues()
    F.to_parquet(os.path.join(OUT, 'tell_cues.parquet'), index=False)
    print('tell fires', len(F), 'sessions', F.date.nunique(), F.date.min(), F.date.max(), 'long share', round(float((F.dir == 1).mean()), 3),
          't_e in 10:00-14:30', int(((F.t_e >= 57600) & (F.t_e <= 73800)).sum()))
    R = pull_cues()
    R.to_parquet(os.path.join(OUT, 'pull_cues.parquet'), index=False)
    ex = R[R.corpus == 'EXPLORE']
    print('RTH pull onsets', len(R), 'explore', len(ex), 'explore taken', int(ex.taken.sum()), 'explore taken long', int((ex.taken & (ex.dir == 1)).sum()),
          'in 10:00-15:00', int((ex.taken & (ex.dir == 1) & (ex.t_e >= 57600) & (ex.t_e <= 75600)).sum()), 'sessions', ex.date.nunique(),
          'entry missing', int(ex.entry.isna().sum()))
    print('parity vs live taken fires:', parity(R))


if __name__ == '__main__':
    main()
