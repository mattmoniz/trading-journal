"""Globex trade labels for D-GLX (docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md section 5). Same code as every msm label
(labels.trade_label / labels.excursions, hr-022) with rth=False (Globex slippage band in fills.Band), H 120 (primary) and 60,
stop 1u, targets k in labels.TARGETS, both sides, REALISTIC and STRESS. u = sigma_t x sqrt(H) x close x f_H (seasonal_u.py).
Sessions with the evening missing or after a contract roll are SKIPPED (no label rows); a window that would pass the
session close is impossible by construction (decisions end 06:25, barrier 08:25). u{H} (points) is stored so S1 can be
measured in risk units (Opus critique M5).
Building labels is not reading them: this prints counts only. Every script that READS these columns logs a ledger
look first (hr-023).
Usage: scratch/.venv/bin/python scripts/msm/labels_glx.py [--tag ''] [--workers 4] -> scratch/msm/dir/labels_glx{tag}.parquet"""
import argparse
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store  # noqa: E402
from fills import REALISTIC, STRESS  # noqa: E402
from labels import TARGETS, excursions, trade_label  # noqa: E402

HS = (120, 60)   # 120 = D-GLX primary (Opus critique S4), 60 reported for comparability with D-RTH
SIDES = ((1, 'L'), (-1, 'S'))


def labels_for(args):
    d, evs = args
    s = store.load_session(d)
    if s is None or s.attrs.get('evening_missing'):
        return []
    sec, px = s.sec.values, s.price.values
    out = []
    for t, kind, sigma, close, f60, f120 in evs:
        row = dict(date=d, dec_sec=t, kind=kind)
        fH = {60: f60, 120: f120}
        for H in HS:
            u = sigma * np.sqrt(H) * close * (fH[H] if fH[H] == fH[H] else 1.0)   # seasonal factor (seasonal_u.py); 1.0 before 40 prior sessions exist
            row[f'u{H}'] = u
            for band in (REALISTIC, STRESS):
                for k in TARGETS:
                    for side, nm in SIDES:
                        r = trade_label(sec, px, t, H, u, side, k, band, False)
                        c = f'{band.name[0]}{H}_{int(k)}{nm}'
                        row['d_' + c] = r['dollars'] if r else np.nan
                        row['o_' + c] = r['outcome'] if r else np.nan
            for side, nm in SIDES:
                e = excursions(sec, px, t, H, u, side, REALISTIC)
                row[f'mfe_{H}{nm}'], row[f'mae_{H}{nm}'] = e if e else (np.nan, np.nan)
        out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', default=os.environ.get('MSM_TAG', ''))
    ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    ev = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'events', f'events_glx{a.tag}.parquet'))
    ev = ev[~ev.evening_missing & ~ev.roll_session]
    sf = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'dir', f'seasonal_glx{a.tag}.parquet'))
    ev = ev.merge(sf, on=['date', 'dec_sec'], how='left')
    jobs = [(d, list(zip(g.dec_sec, g.kind, g.sigma, g.close, g.f60, g.f120))) for d, g in ev.groupby('date')]
    with Pool(a.workers) as pool:
        rows = [r for rr in pool.imap(labels_for, jobs) for r in rr]
    out = pd.DataFrame(rows)
    od = os.path.join(store.ROOT, 'scratch', 'msm', 'dir')
    os.makedirs(od, exist_ok=True)
    fn = os.path.join(od, f'labels_glx{a.tag}.parquet')
    store.atomic_write(fn, lambda t: out.to_parquet(t))
    uf = os.path.join(od, f'u_glx{a.tag}.parquet')          # the barrier units only (no outcome): the evaluator's u for D
    store.atomic_write(uf, lambda t: out[['date', 'dec_sec', 'kind', 'u120', 'u60']].to_parquet(t))
    dcols = [c for c in out.columns if c.startswith('d_')]
    print('rows', len(out), 'dates', out.date.nunique(), 'label columns', len(dcols),
          'rows with any missing label', int(out[dcols].isna().any(axis=1).sum()), '->', fn)


if __name__ == '__main__':
    main()
