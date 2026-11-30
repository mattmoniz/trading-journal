"""Audit of developing_value_log (prior VAH / VAL / POC feeding C4, C9 and the Globex value inputs) against the SAME
convention recomputed on the msm tick-store minute bars (hr-054, cv-040; Opus critique M9). OUTCOME-BLIND.
Convention = server/services/developingValueService.js computeProfile (audit-only port, not a replacement): RTH
09:30-16:00 1-minute bars, each bar's volume spread evenly over its high-low ticks, POC = the lowest price with the max
volume, value area grown one price level at a time from the POC toward the larger neighbour (ties go up) until 70
percent of volume. Differences come from the bar source (DB price_bars_primary vs tick store; hr-070 flags inflated DB
RTH volume on some mid-2025 dates).
Usage: scratch/.venv/bin/python scripts/msm/audit_value_area.py [--to 2026-06-14] -> scratch/msm/dir/va_audit.csv"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'ml_meta_labeling'))
import store  # noqa: E402
from db import get_connection  # noqa: E402

TICK = 0.25


def compute_profile(h, l, v):
    """Port of computeProfile on integer tick levels."""
    vol = {}
    for hh, ll, vv in zip(h, l, v):
        if not hh >= ll:
            continue
        lo, hi = int(round(ll / TICK)), int(round(hh / TICK))
        n = max(1, int(round((hh - ll) / TICK)) + 1)
        for k in range(lo, hi + 1):
            vol[k] = vol.get(k, 0.0) + vv / n
    if len(vol) < 3:
        return None
    ks = sorted(vol)
    vs = np.array([vol[k] for k in ks])
    tot = vs.sum()
    poc = int(np.argmax(vs))            # first max in ascending price = the JS findIndex
    va = vs[poc]
    up, dn = poc + 1, poc - 1
    while va < tot * 0.70 and (up < len(ks) or dn >= 0):
        ua = vs[up] if up < len(ks) else 0.0
        da = vs[dn] if dn >= 0 else 0.0
        if ua >= da and up < len(ks):
            va += ua
            up += 1
        elif dn >= 0:
            va += da
            dn -= 1
        else:
            va += ua
            up += 1
    return ks[poc] * TICK, ks[up - 1] * TICK, ks[dn + 1] * TICK


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--to', default='2026-06-14')
    a = ap.parse_args()
    mn = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'h', 'l', 'v'])
    mn = mn[(mn.date <= a.to) & (mn.sec >= store.RTH_OPEN_S) & (mn.sec < store.RTH_CLOSE_S)]
    c = get_connection()
    cur = c.cursor()
    cur.execute("SELECT trade_date::text, vah::float, val::float, poc::float FROM developing_value_log WHERE trade_date <= %s AND vah IS NOT NULL", (a.to,))
    db = {r[0]: r[1:] for r in cur.fetchall()}
    c.close()
    rows = []
    for d, g in mn.groupby('date'):
        p = compute_profile(g.h.values, g.l.values, g.v.values)
        if p is None:
            continue
        poc, vah, val = p
        x = db.get(d)
        rows.append(dict(date=d, n_bars=len(g), poc_t=poc, vah_t=vah, val_t=val,
                         poc_db=x[2] if x else np.nan, vah_db=x[0] if x else np.nan, val_db=x[1] if x else np.nan))
    df = pd.DataFrame(rows)
    for k in ('poc', 'vah', 'val'):
        df[f'd_{k}'] = df[f'{k}_db'] - df[f'{k}_t']
    df['va_width_t'] = df.vah_t - df.val_t
    df['max_abs_d'] = df[['d_poc', 'd_vah', 'd_val']].abs().max(axis=1)
    out = os.path.join(store.ROOT, 'scratch', 'msm', 'dir', 'va_audit.csv')
    df.to_csv(out, index=False)
    has = df.dropna(subset=['vah_db'])
    print(f'{len(df)} tick-store RTH sessions, {len(has)} with a DB row, {df.vah_db.isna().sum()} missing in the DB -> {out}')
    for k in ('poc', 'vah', 'val'):
        x = has[f'd_{k}'].abs()
        print(f'  |d_{k}| pts: median {x.median():.2f}  p90 {x.quantile(0.9):.2f}  max {x.max():.2f}  share > 5 pts {(x > 5).mean():.3f}  share > 0.25 x VA width {(x > 0.25 * has.va_width_t).mean():.3f}')
    has = has.assign(year=has.date.str[:4], era=np.where(has.date <= '2025-05-16', 'explore', 'sealed'))
    print(has.groupby('era').agg(n=('date', 'size'), med_max=('max_abs_d', 'median'), gt5=('max_abs_d', lambda s: int((s > 5).sum())),
                                 gt20=('max_abs_d', lambda s: int((s > 20).sum()))).to_string())
    print('worst 8:', has.nlargest(8, 'max_abs_d')[['date', 'd_poc', 'd_vah', 'd_val', 'va_width_t']].to_string(index=False))


if __name__ == '__main__':
    main()
