"""Head 2 direction labels (plan section 4 B1/B2; blueprint phase 4 'triple barrier'): for every event (CUSUM and RANDOM), BOTH sides, H in {60 (primary), 15} minutes, target k in {1, 2, 3} u with a
1u stop, REALISTIC and STRESS fills, by the SAME code as every other msm label (labels.trade_label / labels.excursions; u = sigma_t x sqrt(H) x close, as eval_step2.labels_for).
Columns: d_{R|S}{H}_{k}{L|S} = USD per trade after the round-trip cost, o_... = outcome (1 target, -1 stop, 0 time exit, NaN no entry print); mfe_{H}{L|S} / mae_{H}{L|S} in u units (REALISTIC entry).
Building labels is not reading them: this script prints counts only. Every script that READS these columns logs a ledger look first (hr-023).
Usage: scripts/msm/guard.sh 1000 scratch/.venv/bin/python scripts/msm/labels_h2.py [--tag ''] [--workers 1] -> scratch/msm/head2/labels_h2_rth{tag}.parquet"""
import os, sys, argparse
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store
from labels import trade_label, excursions, TARGETS
from fills import REALISTIC, STRESS
HS = (60, 15); SIDES = ((1, 'L'), (-1, 'S'))


def labels_for(args):
    d, evs = args; s = store.load_session(d)
    if s is None: return []
    sec, px = s.sec.values, s.price.values; out = []
    for t, kind, sigma, close in evs:
        row = dict(date=d, dec_sec=t, kind=kind)
        for H in HS:
            u = sigma * np.sqrt(H) * close
            for band in (REALISTIC, STRESS):
                for k in TARGETS:
                    for side, nm in SIDES:
                        r = trade_label(sec, px, t, H, u, side, k, band, True); c = f'{band.name[0]}{H}_{int(k)}{nm}'
                        row['d_' + c] = r['dollars'] if r else np.nan; row['o_' + c] = r['outcome'] if r else np.nan
            for side, nm in SIDES:
                e = excursions(sec, px, t, H, u, side, REALISTIC); row[f'mfe_{H}{nm}'], row[f'mae_{H}{nm}'] = e if e else (np.nan, np.nan)
        out.append(row)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--tag', default=os.environ.get('MSM_TAG', '')); ap.add_argument('--workers', type=int, default=1); ap.add_argument('--dates', default=None)
    A = ap.parse_args()
    ev = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'events', f'events_rth{A.tag}.parquet'))
    if A.dates: lo, hi = A.dates.split(':'); ev = ev[(ev.date >= lo) & (ev.date <= hi)]
    jobs = [(d, list(zip(g.dec_sec, g.kind, g.sigma, g.close))) for d, g in ev.groupby('date')]
    if A.workers > 1:
        with Pool(A.workers) as pool: rows = [r for rr in pool.imap(labels_for, jobs) for r in rr]
    else: rows = [r for rr in map(labels_for, jobs) for r in rr]
    out = pd.DataFrame(rows); od = os.path.join(store.ROOT, 'scratch', 'msm', 'head2'); os.makedirs(od, exist_ok=True)
    fn = os.path.join(od, f'labels_h2_rth{A.tag}' + (f'_{A.dates.replace(":", "_")}' if A.dates else '') + '.parquet')
    store.atomic_write(fn, lambda t: out.to_parquet(t))
    dcols = [c for c in out.columns if c.startswith('d_')]
    print('rows', len(out), 'dates', out.date.nunique(), 'label columns', len(dcols), 'rows with any missing label', int(out[dcols].isna().any(axis=1).sum()), '->', fn)
