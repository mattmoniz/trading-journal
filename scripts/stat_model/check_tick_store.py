"""Statistical Edge Model: check every stat-model tick-store day (scratch/stat_model/ticks/<SYM>/<date>.parquet, scripts/msm/tick_store.py --contracts roll)
against the 1-minute bars built by the INDEPENDENT reader scripts/stat_model/ingest_scid.py (scratch/stat_model/bars_1m/<contract>.parquet).
Per day: volume, buyer / seller volume and minute OHLC must agree. A day that disagrees is listed and excluded downstream (cv-020: two readers, not one run twice).
Writes scratch/stat_model/ticks/<SYM>_check.parquet (one row per date). Reads no outcome. Usage: scratch/.venv/bin/python scripts/stat_model/check_tick_store.py --sym NQ"""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')


def check(sym):
    tdir = os.path.join(SM, 'ticks', sym)
    bars = {}
    rows = []
    for fm in sorted(glob.glob(os.path.join(tdir, '*.meta.json'))):
        m = json.load(open(fm))
        d = m['date']
        if m.get('missing'):
            rows.append({'date': d, 'status': 'MISSING', 'contract': m.get('mapped_contract')})
            continue
        c = m['code']
        if c not in bars:
            bars[c] = pd.read_parquet(os.path.join(SM, 'bars_1m', f'{c}.parquet'))
        t = pd.read_parquet(os.path.join(tdir, f'{d}.parquet'))
        t['minute'] = pd.to_datetime(t.ts_us // 60_000_000 * 60_000_000, unit='us', utc=True)
        t['bsz'] = t['size'].where(t.side == 1, 0)
        t['ssz'] = t['size'].where(t.side == -1, 0)
        g = t.groupby('minute').agg(o=('price', 'first'), h=('price', 'max'), l=('price', 'min'), c=('price', 'last'), v=('size', 'sum'),
                                    bv=('bsz', 'sum'), sv=('ssz', 'sum'))
        b = bars[c].reindex(g.index)
        miss = int(b.close.isna().sum())
        bb = b.dropna(subset=['close'])
        gg = g.loc[bb.index]
        r = {'date': d, 'contract': c, 'minutes': len(g), 'minutes_missing_in_bars': miss,
             'vol_ticks': int(g.v.sum()), 'vol_bars': int(bb.volume.sum()),
             'ohlc_mismatch_min': int(((gg.h - bb.high).abs() > 1e-6).sum() + ((gg.l - bb.low).abs() > 1e-6).sum() + ((gg.c - bb.close).abs() > 1e-6).sum()),
             'buy_vol_diff': int((gg.bv - bb.ask_volume).abs().sum()), 'sell_vol_diff': int((gg.sv - bb.bid_volume).abs().sum())}
        r['status'] = 'OK' if (miss == 0 and r['vol_ticks'] == r['vol_bars'] and r['ohlc_mismatch_min'] == 0) else 'MISMATCH'
        rows.append(r)
    out = pd.DataFrame(rows)
    out.to_parquet(os.path.join(SM, 'ticks', f'{sym}_check.parquet'), index=False)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sym', default='NQ')
    o = check(ap.parse_args().sym)
    print(o.status.value_counts().to_dict())
    print(o[o.status != 'OK'].head(20).to_string())
