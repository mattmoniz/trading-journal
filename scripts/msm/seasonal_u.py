"""Seasonal (intraday-periodicity) factor for the D-GLX barrier unit (Opus critique S5; Andersen and Bollerslev 1997).
OUTCOME-BLIND (uses only 1-minute returns, never a label).
The span-30 EWMA sigma lags scheduled volatility steps (London open, pre-RTH). For an event at clock time t (dec_sec)
on session d and horizon H minutes:
    f_H(d, t) = sqrt( mean over the prior N sessions of [ RV(t, t + H) / H ] / mean over the same sessions of [ RV(t - 30, t) / 30 ] )
with RV the sum of squared 1-minute log returns at the SAME clock minutes (the events.py minute grid: an empty minute is a
zero return). Only sessions strictly before d are used. u_H = sigma_t x sqrt(H) x close x f_H.
N = 40 sessions; f is clipped to [0.5, 3] (a guard against an empty window, fixed now, not tuned).
Usage: scratch/.venv/bin/python scripts/msm/seasonal_u.py [--tag ''] -> scratch/msm/dir/seasonal_glx{tag}.parquet (date, dec_sec, f60, f120)"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store  # noqa: E402

N_PRIOR = 40
SIGMA_FILE = {'': 'sigma.parquet', '_sealed': 'sigma_sealed.parquet', '_fwd': 'sigma_fwd.parquet'}
GRID_END = store.RTH_OPEN_S        # Globex minutes 18:00..09:29 (the H120 window of a 06:25 decision ends at 08:25)
NMIN = GRID_END // 60


def minute_matrix(tag):
    sg = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'events', SIGMA_FILE[tag]), columns=['date', 'sec', 'r'])
    sg = sg[sg.sec < GRID_END]
    dates = sorted(sg.date.unique())
    M = np.zeros((len(dates), NMIN))
    di = {d: i for i, d in enumerate(dates)}
    M[sg.date.map(di).values, (sg.sec.values // 60).astype(int)] = sg.r.values.astype(float) ** 2
    return dates, M


def factors(dates, M, ev):
    """ev: (date, dec_sec). Window sums over prior sessions via a cumulative sum along the minute axis."""
    C = np.concatenate([np.zeros((M.shape[0], 1)), np.cumsum(M, axis=1)], axis=1)   # C[:, k] = sum of minutes < k
    di = {d: i for i, d in enumerate(dates)}
    out = []
    for d, t in zip(ev.date.values, ev.dec_sec.values):
        i = di.get(d)
        k = int(t // 60)                    # the decision is the close of minute k-1: minutes < k are known
        row = {'date': d, 'dec_sec': t, 'f60': np.nan, 'f120': np.nan}
        if i is None or i < N_PRIOR or k < 30:
            out.append(row)
            continue
        P = C[i - N_PRIOR:i]
        past = (P[:, k] - P[:, k - 30]).mean() / 30.0
        for H in (60, 120):
            hi = min(k + H, NMIN)
            fut = (P[:, hi] - P[:, k]).mean() / max(hi - k, 1)
            row[f'f{H}'] = float(np.clip(np.sqrt(fut / past), 0.5, 3.0)) if past > 0 else np.nan
        out.append(row)
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', default='', choices=list(SIGMA_FILE))
    a = ap.parse_args()
    ev = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'events', f'events_glx{a.tag}.parquet'), columns=['date', 'dec_sec']).drop_duplicates()
    dates, M = minute_matrix(a.tag)
    f = factors(dates, M, ev)
    p = os.path.join(store.ROOT, 'scratch', 'msm', 'dir', f'seasonal_glx{a.tag}.parquet')
    store.atomic_write(p, lambda tmp: f.to_parquet(tmp, index=False))
    f['hour'] = ((18 + f.dec_sec // 3600) % 24).astype(int)
    print(f'{len(f)} events -> {p}; NaN share f120 {f.f120.isna().mean():.3f}')
    print('median f120 by ET hour:', f.groupby('hour').f120.median().round(2).to_dict())


if __name__ == '__main__':
    main()
