"""Globex decision points for D-GLX (docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md section 5). OUTCOME-BLIND.
Reuses events.py (hr-022): the same continuous EWMA sigma (span from scratch/msm/events/params.json, fitted by QLIKE on
explore half 1), the same symmetric CUSUM and the same decision convention (the CLOSE of the triggering minute).
Only the window and the CUSUM multiple differ:
  WINDOW: decisions 18:30-08:20 ET (dec_sec 1800..51600) so a 60-minute barrier ends before the 09:30 RTH open and the
          18:00-18:29 reopen is skipped (cv-056).
  m_glx:  the multiple giving a mean of 20 Globex events per session inside the window, fitted on explore half 1
          (2023-03-07..2024-04-10) by event COUNTS only; written to scratch/msm/events/params_glx.json.
  RANDOM: 10 decision times per session drawn uniformly from the same window (seed = date + 1), selection control.
Sessions whose evening is missing (minute layer flag) or that follow a contract roll are flagged, not dropped here.
Usage: scratch/.venv/bin/python scripts/msm/events_glx.py [--fit]   (env MSM_ERA_TO / MSM_TAG as events.py)
       -> scratch/msm/events/events_glx{tag}.parquet"""
import argparse
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import events as E  # noqa: E402
import store  # noqa: E402

WIN_A, WIN_B = 1800, 51600
TARGET = 20
ERA_TO = os.environ.get('MSM_ERA_TO', '2025-05-16')
TAG = os.environ.get('MSM_TAG', '')


def in_win(t):
    return WIN_A <= t <= WIN_B


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fit', action='store_true')
    a = ap.parse_args()
    df = pd.read_parquet(E.MIN)
    df = df[df.date <= ERA_TO]
    flags = df.groupby('date').agg(evening_missing=('evening_missing', 'max'), code=('code', 'first'))
    sessions = E.build_all(df)
    span = json.load(open(os.path.join(E.OUT, 'params.json')))['span']
    pf = os.path.join(E.OUT, 'params_glx.json')
    ss_all = E.sigma_series(sessions, span)
    if a.fit or not os.path.exists(pf):
        ss = [x for x in ss_all if E.FIT_FROM <= x[0] <= E.FIT_TO and not flags.loc[x[0], 'evening_missing']]
        lo, hi = 0.5, 20.0
        for _ in range(40):
            m = (lo + hi) / 2
            mean = np.mean([sum(1 for t, _ in E.cusum_events(g, r, s, m) if in_win(t)) for d, g, c, r, s in ss])
            lo, hi = (m, hi) if mean > TARGET else (lo, m)
        params = dict(span=span, m=round((lo + hi) / 2, 4), target_per_session=TARGET, window_dec_sec=[WIN_A, WIN_B],
                      fit_window=[E.FIT_FROM, E.FIT_TO], n_fit_sessions=len(ss), fitted_at=datetime.datetime.now().isoformat(timespec='seconds'))
        json.dump(params, open(pf, 'w'), indent=1)
        print('fitted', params)
    m = json.load(open(pf))['m']
    lam = 1 - 2 / (span + 1)
    after = lambda s, r, i: float(np.sqrt(lam * s[i] ** 2 + (1 - lam) * r[i] ** 2))
    rows = []
    prev_code = None
    for d, grid, c, r, s in ss_all:
        code = flags.loc[d, 'code']
        roll = prev_code is not None and code != prev_code
        prev_code = code
        ev_missing = bool(flags.loc[d, 'evening_missing'])
        idx = {g: i for i, g in enumerate(grid)}
        for t, dirn in E.cusum_events(grid, r, s, m):
            if in_win(t) and (t - 60) in idx:
                i = idx[t - 60]
                rows.append((d, float(t), 'CUSUM', dirn, after(s, r, i), float(c[i]), ev_missing, roll))
        rng = np.random.default_rng(int(d.replace('-', '')) + 1)
        win = [g + 60 for g in grid if in_win(g + 60)]
        for t in (sorted(rng.choice(win, size=min(10, len(win)), replace=False)) if win else []):
            i = idx[t - 60]
            rows.append((d, float(t), 'RANDOM', 0, after(s, r, i), float(c[i]), ev_missing, roll))
    ev = pd.DataFrame(rows, columns=['date', 'dec_sec', 'kind', 'cusum_dir', 'sigma', 'close', 'evening_missing', 'roll_session'])
    store.atomic_write(os.path.join(E.OUT, f'events_glx{TAG}.parquet'), lambda t: ev.to_parquet(t))
    ok = ev[~ev.evening_missing & ~ev.roll_session]
    print(ev.groupby('kind').size().to_dict(), '| usable sessions', ok.date.nunique(), 'of', ev.date.nunique(),
          '| CUSUM per usable session', round(ok[ok.kind == 'CUSUM'].groupby('date').size().mean(), 1))
    print('CUSUM by ET hour:', ok[ok.kind == 'CUSUM'].dec_sec.map(lambda x: (18 + int(x // 3600)) % 24).value_counts().sort_index().to_dict())


if __name__ == '__main__':
    main()
