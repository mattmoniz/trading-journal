"""Statistical Edge Model, Phase 1a: Sierra .scid tick file -> 1-minute bars (parquet), one file per contract.

Spec: docs/NQ_TRADING_SPEC.md section 3 (data). Plan: docs/NQ_STAT_MODEL_PHASE0_AUDIT_20261130.md section 6.

Format: the shared reader scripts/tick_microstructure/scid_reader.py is the source of truth (40-byte
records, int64 microseconds since 1899-12-30 UTC, Open == 0 marks a single trade with Close = trade
price and High/Low = ask/bid, Open == FIRST/LAST sentinel marks one exchange trade split into
sub-records). Its constants are imported, not copied (cv-077). This module is a vectorized numpy
version for bulk ingest: the shared reader yields one Python object per tick, which is far too slow
for ~10 years of NQ + ES ticks.

Bar rules:
  * Bars are built from TRADE prices only (the Close field); High/Low of tick records are ask/bid.
  * Bars are stamped at their START minute, UTC (cv-118: a bar's close is known at ts + 59 s).
  * volume / bid_volume / ask_volume are sums over all records (sub-trades sum correctly).
  * trades = logical trades = single-trade records + FIRST sub-trade records + orphan LAST records,
    matching TradeMerger's counting when FIRST/LAST pairs are well formed.
  * Price scale is detected per file (the old install stores points x 100, the 2026-11-30 Denali
    download stores plain points) against a per-root plausibility range; ambiguity is an error.

Memory: the file is memory-mapped and processed in fixed chunks (hr-028); minute aggregates are
combined across chunk boundaries.

Deviation from the reviewer's 'extend tick_store' (hr-035, 2026-11-30): scripts/msm/tick_store.py is a per-date TICK store keyed
to the DB contract calendar (2023+) and reads record by record; this module produces 1-minute BARS for 2016+ in bulk.
Both share scid_reader's format constants.

Usage: python3 -I scripts/stat_model/ingest_scid.py <file.scid> [...] [--out DIR] [--force]
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'tick_microstructure'))
from scid_reader import FIRST_SUB_TRADE, LAST_SUB_TRADE, RECORD_SIZE  # noqa: E402

DEFAULT_OUT = os.path.join(REPO, 'scratch', 'stat_model', 'bars_1m')
REC_DTYPE = np.dtype([('dt', '<i8'), ('o', '<f4'), ('h', '<f4'), ('l', '<f4'), ('c', '<f4'),
                      ('nt', '<u4'), ('tv', '<u4'), ('bv', '<u4'), ('av', '<u4')])
assert REC_DTYPE.itemsize == RECORD_SIZE
SENTINEL_TOL = 1e30
CHUNK = 5_000_000  # records per chunk (~200 MB)
# Days from 1899-12-30 to 1970-01-01, to move the SCDateTime epoch to Unix microseconds.
EPOCH_SHIFT_US = 25569 * 86_400 * 1_000_000
# Plausible price ranges per root (points). A data sanity check for scale detection only, never a
# trading threshold.
PLAUSIBLE = {
    'NQ': (1_000, 60_000), 'ES': (1_000, 15_000), 'MNQ': (1_000, 60_000),
    'VX': (5, 150), 'ZN': (60, 250), 'VIX': (5, 150),
    'RTY': (500, 5_000), 'DX': (60, 150), '6E': (0.7, 1.6),
    'GC': (200, 20_000), 'CL': (5, 250), 'SI': (5, 200), '6J': (0.004, 0.015), '6A': (0.5, 1.2),   # 6A dollars an AUD (row 559); SI 2026-12-14: silver dollars an ounce (row 557); 6J dollars a yen (row 558)
      # 2026-12-08: scale detection reads the first 200,000 records' median only, so CLK20's negative prints (2020-04-20) do not matter here
}  # ZN raw = decimal points (126.859375, 1/64 steps; checked ZNZ17/ZNH20 2026-11-30)
MIN_FILE_AGE_S = 120  # skip files Sierra may still be writing


def root_of(path):
    name = os.path.basename(path)
    for r in sorted(PLAUSIBLE, key=len, reverse=True):
        if name.startswith(r):
            return r
    raise ValueError(f'unknown root for {name}')


def open_records(path):
    with open(path, 'rb') as f:
        head = f.read(56)
    if len(head) < 56 or head[:4] != b'SCID':
        raise ValueError(f'{path}: not a SCID file')
    header_size = int.from_bytes(head[4:8], 'little')
    n = (os.path.getsize(path) - header_size) // RECORD_SIZE
    if n <= 0:
        return None, header_size
    return np.memmap(path, dtype=REC_DTYPE, mode='r', offset=header_size, shape=(n,)), header_size


def detect_scale(recs, root):
    sample = recs[: min(len(recs), 200_000)]
    trade = (sample['o'] == 0.0) & (sample['c'] != 0.0)   # 2026-12-14: an all-zero EMPTY record (o == c == 0; 15 in SIU12) is not a trade
    px = sample['c'][trade] if trade.any() else sample['c']
    med = float(np.median(px))
    lo, hi = PLAUSIBLE[root]
    ok = [s for s in (1.0, 100.0) if lo <= med / s <= hi]
    if len(ok) != 1:
        raise ValueError(f'price scale ambiguous for {root}: median raw close {med} fits scales {ok}')
    return ok[0]


def chunk_minutes(rec, scale):
    """Minute aggregates for one chunk. Returns a DataFrame indexed by minute (int64 Unix minutes)."""
    rec = rec[~((rec['o'] == 0.0) & (rec['c'] == 0.0))]   # 2026-12-14: drop all-zero EMPTY records (no price; SIU12 has 15) so they never become 0-price bars
    o = rec['o']
    is_first = np.abs(o - FIRST_SUB_TRADE) < SENTINEL_TOL
    is_last = np.abs(o - LAST_SUB_TRADE) < SENTINEL_TOL
    is_single = o == 0.0
    # 'other' = Open holds a real price: either an old-format single trade (o == h == l == c, seen on a few
    # 2017-2018 NQ days) or a time-aggregated bar record (e.g. VXK21_FUT_CFE.scid is 1-minute bars). Both
    # carry true O/H/L/C in their fields, so they are used as-is; tick records use Close only (High/Low = ask/bid).
    is_other = ~(is_first | is_last | is_single)
    unknown = int(is_other.sum())
    # orphan LAST = a LAST whose previous record is not a FIRST (counts as its own trade)
    prev_first = np.concatenate(([False], is_first[:-1]))
    orphan_last = is_last & ~prev_first
    logical = (is_single | is_first | orphan_last).astype(np.int64) + np.where(is_other, rec['nt'], 0).astype(np.int64)
    minute = (rec['dt'] - EPOCH_SHIFT_US) // 60_000_000
    c = rec['c'].astype(np.float64) / scale
    po = np.where(is_other, rec['o'].astype(np.float64) / scale, c)
    ph = np.where(is_other, rec['h'].astype(np.float64) / scale, c)
    pl = np.where(is_other, rec['l'].astype(np.float64) / scale, c)
    df = pd.DataFrame({'m': minute, 'po': po, 'ph': ph, 'pl': pl, 'px': c, 'tv': rec['tv'].astype(np.int64), 'bv': rec['bv'].astype(np.int64),
                       'av': rec['av'].astype(np.int64), 'lg': logical, 'rec': 1})
    g = df.groupby('m', sort=True)
    out = pd.DataFrame({'open': g['po'].first(), 'high': g['ph'].max(), 'low': g['pl'].min(), 'close': g['px'].last(),
                        'volume': g['tv'].sum(), 'bid_volume': g['bv'].sum(), 'ask_volume': g['av'].sum(),
                        'trades': g['lg'].sum(), 'records': g['rec'].sum()})
    return out, unknown


def combine(parts):
    df = pd.concat(parts)
    if not df.index.has_duplicates:
        return df
    g = df.groupby(level=0, sort=True)
    return pd.DataFrame({'open': g['open'].first(), 'high': g['high'].max(), 'low': g['low'].min(), 'close': g['close'].last(),
                         'volume': g['volume'].sum(), 'bid_volume': g['bid_volume'].sum(), 'ask_volume': g['ask_volume'].sum(),
                         'trades': g['trades'].sum(), 'records': g['records'].sum()})


def ingest(path, out_dir, force=False):
    contract = os.path.basename(path).split('.')[0]
    dst = os.path.join(out_dir, f'{contract}.parquet')
    meta_path = os.path.join(out_dir, f'{contract}.meta.json')
    age = time.time() - os.path.getmtime(path)
    if age < MIN_FILE_AGE_S:
        return {'contract': contract, 'status': 'SKIPPED_FRESH', 'age_s': round(age)}
    if not force and os.path.exists(meta_path):
        meta = json.load(open(meta_path))
        if meta.get('src_size') == os.path.getsize(path) and meta.get('src_mtime') == int(os.path.getmtime(path)):
            return {**meta, 'status': 'UNCHANGED'}
    t0 = time.time()
    root = root_of(path)
    recs, _ = open_records(path)
    if recs is None:
        meta = {'contract': contract, 'status': 'EMPTY', 'src_size': os.path.getsize(path)}
        os.makedirs(out_dir, exist_ok=True)
        json.dump(meta, open(meta_path, 'w'), indent=1)
        return meta
    dts = recs['dt'][:: max(1, len(recs) // 10_000)]
    non_monotonic = int((np.diff(dts) < 0).sum())
    scale = detect_scale(recs, root)
    parts, unknown = [], 0
    for i in range(0, len(recs), CHUNK):
        part, u = chunk_minutes(np.asarray(recs[i:i + CHUNK]), scale)
        parts.append(part)
        unknown += u
    bars = combine(parts)
    bars.index = pd.to_datetime(bars.index.astype('int64') * 60, unit='s', utc=True)
    bars.index.name = 'ts_utc'
    bars.insert(0, 'contract', contract)
    os.makedirs(out_dir, exist_ok=True)
    tmp = dst + '.tmp'
    bars.to_parquet(tmp)
    os.replace(tmp, dst)
    meta = {'contract': contract, 'root': root, 'status': 'OK', 'records': int(len(recs)), 'bars': int(len(bars)),
            'first_utc': str(bars.index[0]), 'last_utc': str(bars.index[-1]), 'price_scale': scale,
            'non_tick_records': unknown, 'non_monotonic_sampled': non_monotonic,
            'src_size': os.path.getsize(path), 'src_mtime': int(os.path.getmtime(path)), 'seconds': round(time.time() - t0, 1)}
    json.dump(meta, open(meta_path, 'w'), indent=1)
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('files', nargs='+')
    ap.add_argument('--out', default=DEFAULT_OUT)
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    for p in a.files:
        print(json.dumps(ingest(p, a.out, a.force)), flush=True)


if __name__ == '__main__':
    main()
