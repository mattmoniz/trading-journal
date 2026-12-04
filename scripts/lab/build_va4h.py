"""Research Lab P3: the 4-hour value-area / POC migration factor (user 12-04; design v2 section 3c). UNTESTED: a display / explore factor,
not a signal. NQ and ES only (computeProfile's tick is 0.25). Per Globex session, six ET clock blocks (18-22, 22-02, 02-06, 06-10, 10-14,
14-18; same blocks as the store's bars_4h). Each block's POC / VAH / VAL come from the app's own computeProfile (Node worker
scripts/lab/va_profile_worker.mjs; spread-volume method, hr-021 / hr-022) over the stitched Sierra minutes (scratch/quant/roll; never
price_bars_primary volume, hr-070). Known at the block's END (causal, cv-118: a consumer may use block b only after its last minute closed).
Migration vs the previous block (same root, consecutive in time):
  HIGHER  this VAL > previous VAH (value moved fully above)      LOWER   this VAH < previous VAL
  INSIDE  inside the previous value area                         OUTSIDE wider on both sides
  OVERLAP_UP / OVERLAP_DOWN  overlapping, POC higher / lower     UNCHANGED  overlapping, same POC
Acceptance = the block's close vs the PREVIOUS block's value: ABOVE / BELOW / INSIDE. No previous block within 4 days (the sealed gap,
a data hole) = None.
SEALED minutes are dropped before anything is computed; output va_4h.parquet in the Lab store, every row tagged `win`.
Usage: scratch/.venv/bin/python scripts/lab/build_va4h.py [--root NQ] [--check-rth N]"""
import argparse
import json
import os
import subprocess
import sys
import threading

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'lab'))
import panel as P  # noqa: E402
from build_store import windows  # noqa: E402

STORE = os.path.join(ROOT, 'scratch', 'lab', 'store')
STITCHED = os.path.join(ROOT, 'scratch', 'quant', 'roll', 'stitched_1m_{}.parquet')
WORKER = os.path.join(ROOT, 'scripts', 'lab', 'va_profile_worker.mjs')
ET = 'America/New_York'


def minutes(root):
    m = pd.read_parquet(STITCHED.format(root), columns=['high', 'low', 'close', 'volume', 'trade_date'])
    m = m.reset_index()
    s, e = P.sealed_window()
    td = pd.to_datetime(m.trade_date)
    m = m[~((td >= s) & (td <= e))].copy()
    et = m.ts_utc.dt.tz_convert(ET)
    m['block'] = (((et.dt.hour - 18) % 24) // 4).astype(np.int8)
    m['et_min'] = (et.dt.hour * 60 + et.dt.minute).astype(np.int16)
    return m


def run_profiles(groups):
    """groups: iterable of (key, frame). Streams to the Node worker, returns {key: result}."""
    p = subprocess.Popen(['node', WORKER], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1 << 20)
    res = {}

    def reader():
        for line in p.stdout:
            line = line.strip()
            if line.startswith('{'):
                r = json.loads(line)
                res[r['k']] = r
    t = threading.Thread(target=reader)
    t.start()
    for k, g in groups:
        p.stdin.write(json.dumps({'k': k, 'h': g.high.round(2).tolist(), 'l': g.low.round(2).tolist(), 'v': g.volume.astype(float).tolist()}) + '\n')
    p.stdin.close()
    p.wait()
    t.join()
    if p.returncode != 0:
        raise RuntimeError(f'profile worker exit {p.returncode}')
    return res


def migration(df):
    pv, ph, pp = df.val.shift(1), df.vah.shift(1), df.poc.shift(1)
    cond = [df.val > ph, df.vah < pv, (df.val >= pv) & (df.vah <= ph), (df.val < pv) & (df.vah > ph), df.poc > pp, df.poc < pp]
    lab = ['HIGHER', 'LOWER', 'INSIDE', 'OUTSIDE', 'OVERLAP_UP', 'OVERLAP_DOWN']
    m = np.select(cond, lab, default='UNCHANGED')
    m = np.where(pv.isna(), None, m)
    acc = np.where(pv.isna(), None, np.where(df.close > ph, 'ABOVE', np.where(df.close < pv, 'BELOW', 'INSIDE')))
    return m, acc


def build(root):
    m = minutes(root)
    g = m.groupby(['trade_date', 'block'], sort=True)
    meta = g.agg(start_utc=('ts_utc', 'first'), end_utc=('ts_utc', 'last'), high=('high', 'max'), low=('low', 'min'), close=('close', 'last'),
                 n_min=('ts_utc', 'size')).reset_index()
    keys = [f'{td.date()}|{b}' for td, b in zip(meta.trade_date, meta.block)]
    res = run_profiles(((f'{td.date()}|{b}', fr) for (td, b), fr in g))
    meta['poc'] = [res.get(k, {}).get('poc') for k in keys]
    meta['vah'] = [res.get(k, {}).get('vah') for k in keys]
    meta['val'] = [res.get(k, {}).get('val') for k in keys]
    meta['vol'] = [res.get(k, {}).get('vol') for k in keys]
    meta = meta.dropna(subset=['poc']).sort_values('start_utc').reset_index(drop=True)
    meta['known_at_utc'] = meta.end_utc + pd.Timedelta(minutes=1)     # minute bars stamped at their start (cv-118)
    meta['migration'], meta['acceptance'] = migration(meta)
    gap = meta.start_utc.diff() > pd.Timedelta(days=4)               # across the sealed-year gap or a data hole: no previous block to compare
    meta.loc[gap, ['migration', 'acceptance']] = None
    meta['root'] = root
    meta['win'] = windows(meta.trade_date, root)
    return meta, m


def check_rth(root, m, n):
    """Independent reference (cv-027): the same pipeline over each RTH session vs developing_value_log (DB bars, not the Sierra minutes,
    so small differences are expected; large ones mean a pipeline bug). Prints per-day POC / VAH / VAL gaps in points."""
    import psycopg2
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'lab'))
    from trials import _env
    e = _env()
    c = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    ref = pd.read_sql("SELECT trade_date, poc::float, vah::float, val::float FROM developing_value_log WHERE trade_date >= '2026-10-01' ORDER BY trade_date DESC LIMIT %s", c, params=(n,))
    c.close()
    rth = m[(m.et_min >= 570) & (m.et_min < 960)]
    rth = rth[pd.to_datetime(rth.trade_date).dt.date.isin(set(pd.to_datetime(ref.trade_date).dt.date))]
    res = run_profiles(((str(pd.Timestamp(td).date()), fr) for td, fr in rth.groupby('trade_date')))
    gaps = []
    for _, r in ref.iterrows():
        k = str(pd.Timestamp(r.trade_date).date())
        if k in res and 'poc' in res[k]:
            gaps.append({'date': k, 'poc_gap': res[k]['poc'] - r.poc, 'vah_gap': res[k]['vah'] - r.vah, 'val_gap': res[k]['val'] - r.val})
    print(json.dumps({'rth_check_days': len(gaps), 'median_abs_gap_pts': {c: float(np.median([abs(g[c]) for g in gaps])) for c in ('poc_gap', 'vah_gap', 'val_gap')} if gaps else None, 'days': gaps}, indent=0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', action='append', choices=['NQ', 'ES'])
    ap.add_argument('--check-rth', type=int, default=0)
    a = ap.parse_args()
    parts = []
    for root in a.root or ['NQ', 'ES']:
        df, m = build(root)
        parts.append(df)
        print(f'[va4h] {root}: {len(df)} blocks {df.trade_date.min().date()}..{df.trade_date.max().date()}', json.dumps(df.migration.value_counts(dropna=False).to_dict()))
        if a.check_rth and root == 'NQ':
            check_rth(root, m, a.check_rth)
    out = pd.concat(parts, ignore_index=True)
    assert not (out.win == 'SEALED').any()
    path = os.path.join(STORE, 'va_4h.parquet')
    out.to_parquet(path + '.tmp', index=False)
    os.replace(path + '.tmp', path)
    print(f'[va4h] wrote {len(out)} rows -> {os.path.relpath(path, ROOT)}')


if __name__ == '__main__':
    main()
