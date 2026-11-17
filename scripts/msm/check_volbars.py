"""Phase A3 of docs/MARKET_STATE_MODEL_PLAN_20261116.md: rebuild 500-contract bars from the msm tick store with the ONE bar rule (scripts/amt_tell_live/barbuilder.py SessionBars, overflow split)
and compare bar-for-bar with the existing research files (scratch/volbars500_full_20261028 explore, scratch/volbars500_forward_20261116 forward). A day MATCHES when the bar count is equal and every bar's
start / end agree within 0.01 s and open / high / low / close / bid / ask volume are equal. Reads no outcome. Output scratch/msm/validation/volbars_check.csv.
Usage: scratch/.venv/bin/python scripts/msm/check_volbars.py [--workers 8] [--dates ...]"""
import os, sys, glob, argparse
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'amt_tell_live'))
import store
from barbuilder import SessionBars
DIRS = [os.path.join(ROOT, 'scratch', 'volbars500_full_20261028'), os.path.join(ROOT, 'scratch', 'volbars500_forward_20261116')]
SIDE = {1: 'BUY', -1: 'SELL', 0: 'UNKNOWN'}


def ref_file(d):
    for D in DIRS:
        p = os.path.join(D, d + '.bars.tsv')
        if os.path.exists(p): return p
    return None


def work(d):
    rf = ref_file(d)
    if rf is None: return dict(date=d, status='NO_REF')
    s = store.load_session(d)
    if s is None: return dict(date=d, status='NO_TICKS')
    sb = SessionBars('split')
    for sec, px, sz, sd in zip(s.sec.values, s.price.values, s['size'].values, s.side.values): sb.feed(float(sec), float(px), int(sz), SIDE[int(sd)])
    mine = sb.all_bars()
    ref = pd.read_csv(rf, sep='\t', header=None).values
    out = dict(date=d, n_mine=len(mine), n_ref=len(ref), evening_missing=s.attrs['evening_missing'])
    n = min(len(mine), len(ref)); bad = 0; first_bad = None
    for k in range(n):
        b, comp = mine[k]; r = ref[k]
        ok = abs(b['start'] - r[1]) < 0.01 and abs(b['end'] - r[2]) < 0.01 and b['o'] == r[3] and b['h'] == r[4] and b['l'] == r[5] and b['c'] == r[6] and abs(b['bid'] - r[8]) < 1e-6 and abs(b['ask'] - r[9]) < 1e-6
        if not ok:
            bad += 1
            if first_bad is None: first_bad = k
    out.update(bad_bars=bad, first_bad=first_bad, status='MATCH' if bad == 0 and len(mine) == len(ref) else 'DIFF')
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--workers', type=int, default=8); ap.add_argument('--dates', nargs='*'); A = ap.parse_args()
    dates = A.dates or sorted(set(os.path.basename(p)[:10] for D in DIRS for p in glob.glob(os.path.join(D, '*.bars.tsv'))))
    with Pool(A.workers) as pool: rows = list(pool.imap_unordered(work, dates))
    df = pd.DataFrame(rows).sort_values('date'); os.makedirs(os.path.join(ROOT, 'scratch', 'msm', 'validation'), exist_ok=True)
    df.to_csv(os.path.join(ROOT, 'scratch', 'msm', 'validation', 'volbars_check.csv'), index=False)
    print(df.status.value_counts().to_string()); d2 = df[df.status == 'DIFF']
    if len(d2): print(d2.head(30).to_string()); print('DIFF share of bars on DIFF days: median', (d2.bad_bars / d2.n_ref).median())
