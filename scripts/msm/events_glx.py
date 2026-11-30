"""Globex decision points for D-GLX (docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md section 5). OUTCOME-BLIND.
Reuses events.py (hr-022): the same continuous EWMA sigma (span from scratch/msm/events/params.json, fitted by QLIKE on
explore half 1), the same symmetric CUSUM and the same decision convention (the CLOSE of the triggering minute).
Only the window and the CUSUM multiple differ:
  WINDOW: decisions 18:30-06:25 ET (dec_sec 1800..44700) so a 120-minute barrier (the D-GLX primary) ends before the
          08:30 releases and the 18:00-18:29 reopen is skipped (cv-056).
  m:      the RTH multiple from params.json (no refit; Opus critique S3: the same event definition in sigma units, about
          5.6 events per hour as in RTH; a 20-per-night refit, m 8.14, made Globex events a breakout-like population).
  RANDOM: 10 decision times per session drawn uniformly from the same window (seed = date + 1), selection control.
Sessions whose evening is missing (minute layer flag) or that follow a contract roll are flagged, not dropped here.
Usage: scratch/.venv/bin/python scripts/msm/events_glx.py   (env MSM_ERA_TO / MSM_TAG as events.py)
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

WIN_A, WIN_B = 1800, 44700   # 18:30-06:25 ET: an H120 window ends by 08:25, before the 08:30 releases (Opus critique M10 / S4)
ERA_TO = os.environ.get('MSM_ERA_TO', '2025-05-16')
TAG = os.environ.get('MSM_TAG', '')


def in_win(t):
    return WIN_A <= t <= WIN_B


def main():
    ap = argparse.ArgumentParser()
    ap.parse_args()
    df = pd.read_parquet(E.MIN)
    df = df[df.date <= ERA_TO]
    flags = df.groupby('date').agg(evening_missing=('evening_missing', 'max'), code=('code', 'first'))
    sessions = E.build_all(df)
    span = json.load(open(os.path.join(E.OUT, 'params.json')))['span']
    ss_all = E.sigma_series(sessions, span)
    m = json.load(open(os.path.join(E.OUT, 'params.json')))['m']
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
