"""Prereg docs/POC_ESCAPE_RATIO_PREREG_20261124.md, step 1: 5-minute NQ bars from the per-date tick store, with each bar's own POC and 70% value area.
Input  scratch/msm/ticks/NQ/<date>.parquet (+ .meta.json for the contract). Streams one date at a time (hr-028). Reads NO outcome.
Output scratch/poc_escape/bars5m/<date>.parquet: bar (naive ET 'YYYY-MM-DD HH:MM:SS', bar START), o h l c v av bv ntr poc vah val contract.
Usage: scratch/.venv/bin/python scripts/poc_escape/build_bars_5m.py --from 2023-03-07 --to 2025-05-16 [--workers 6]"""
import os, sys, json, glob, argparse
from multiprocessing import Pool
import numpy as np, pandas as pd, pyarrow.parquet as pq
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SRC = os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ'); OUT = os.path.join(ROOT, 'scratch', 'poc_escape', 'bars5m')
TICK = 0.25; VA_SHARE = 0.70

def poc_of(prices, vols, lo, hi):
    """Max-volume price; ties -> closest to the middle of [lo, hi], then the lower price."""
    m = vols.max(); cand = prices[vols == m]
    mid = (lo + hi) / 2.0
    d = np.abs(cand - mid); best = cand[d == d.min()]
    return float(best.min())

def value_area(prices, vols, poc):
    """Grow one tick at a time from the POC toward the side with more volume until >= 70% (equal sides: add both)."""
    order = np.argsort(prices); p = prices[order]; v = vols[order]
    i = int(np.where(p == poc)[0][0]); lo = hi = i; tot = v.sum(); acc = v[i]
    while acc < VA_SHARE * tot and (lo > 0 or hi < len(p) - 1):
        up = v[hi + 1] if hi < len(p) - 1 else -1; dn = v[lo - 1] if lo > 0 else -1
        if up > dn: hi += 1; acc += up
        elif dn > up: lo -= 1; acc += dn
        else: hi += 1; lo -= 1; acc += up + dn
    return float(p[hi]), float(p[lo])

def build(date):
    f = os.path.join(SRC, f'{date}.parquet'); out = os.path.join(OUT, f'{date}.parquet')
    if not os.path.exists(f): return date, 0, 'no ticks'
    meta = json.load(open(f.replace('.parquet', '.meta.json')))
    df = pq.read_table(f, columns=['ts_us', 'price', 'size', 'side']).to_pandas()
    if df.empty: return date, 0, 'empty'
    et = pd.to_datetime(df.ts_us, unit='us', utc=True).dt.tz_convert('America/New_York').dt.tz_localize(None)
    df['bar'] = et.dt.floor('5min'); df['price'] = (df.price / TICK).round() * TICK
    df['av'] = np.where(df.side == 1, df['size'], 0); df['bv'] = np.where(df.side == -1, df['size'], 0)
    g = df.groupby('bar', sort=True)
    bars = pd.DataFrame({'o': g.price.first(), 'h': g.price.max(), 'l': g.price.min(), 'c': g.price.last(), 'v': g['size'].sum(), 'av': g.av.sum(), 'bv': g.bv.sum(), 'ntr': g.size()})
    vap = df.groupby(['bar', 'price'])['size'].sum()
    poc, vah, val = [], [], []
    for b, row in bars.iterrows():
        s = vap.loc[b]; pr = s.index.to_numpy(dtype=float); vo = s.to_numpy(dtype=float)
        pc = poc_of(pr, vo, row.l, row.h); hh, ll = value_area(pr, vo, pc)
        poc.append(pc); vah.append(hh); val.append(ll)
    bars['poc'] = poc; bars['vah'] = vah; bars['val'] = val; bars['contract'] = meta.get('mapped_contract')
    bars = bars.reset_index(); bars['bar'] = bars.bar.dt.strftime('%Y-%m-%d %H:%M:%S')
    os.makedirs(OUT, exist_ok=True); bars.to_parquet(out, index=False)
    return date, len(bars), 'ok'

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--from', dest='f', required=True); ap.add_argument('--to', dest='t', required=True); ap.add_argument('--workers', type=int, default=6)
    a = ap.parse_args()
    dates = sorted(os.path.basename(x)[:10] for x in glob.glob(os.path.join(SRC, '*.parquet')) if a.f <= os.path.basename(x)[:10] <= a.t)
    with Pool(a.workers) as pool:
        res = pool.map(build, dates, chunksize=4)
    bad = [r for r in res if r[2] != 'ok']
    print(f'dates {len(res)}, bars {sum(r[1] for r in res)}, not ok {len(bad)} {bad[:5]}')
