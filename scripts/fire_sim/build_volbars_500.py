#!/usr/bin/env python3
"""Build missing 500-contract volume bars (2026-06-15..2026-10-27) from NQ tick parquets using barbuilder.py (hr-022).

Never reads sealed dates (2025-05-17..2026-06-14).
Supports incremental builds (skips dates already present in out_dir) and bar-for-bar parity checks.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/build_volbars_500.py --from 2026-06-15 --to 2026-10-27 --workers 2 --parity-check
"""
import argparse
import glob
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

for _p in (os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'amt_tell_live')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
from barbuilder import SessionBars, write_session_files  # noqa: E402

SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
SIDE_MAP = {1: 'BUY', -1: 'SELL', 0: 'UNKNOWN'}


def _data_root():
    return ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ')) else MAIN_ROOT


def assert_not_sealed(d_str):
    if SEALED_START <= str(d_str)[:10] <= SEALED_END:
        raise ValueError(f'SEALED WINDOW VIOLATION: {d_str}')


def build_bars_from_ticks(d_str, data_root=None):
    """Build split 500V bars for session d_str from scratch/msm/ticks/NQ using barbuilder.SessionBars('split')."""
    assert_not_sealed(d_str)
    dr = data_root or _data_root()
    store.ROOT = dr
    store.TICKS = os.path.join(dr, 'scratch', 'msm', 'ticks')
    s = store.load_session(d_str, sym='NQ')
    if s is None or len(s) == 0:
        return None
    sb = SessionBars('split')
    for sec, px, sz, sd in zip(s['sec'].values, s['price'].values, s['size'].values, s['side'].values):
        sb.feed(float(sec), float(px), int(sz), SIDE_MAP[int(sd)])
    return sb.all_bars()


def _build_one(args):
    d_str, out_dir, data_root, overwrite = args
    assert_not_sealed(d_str)
    bars_path = os.path.join(out_dir, f'{d_str}.bars.tsv')
    vap_path = os.path.join(out_dir, f'{d_str}.vap.tsv')
    if os.path.exists(bars_path) and os.path.exists(vap_path) and not overwrite:
        return d_str, 'exists', 0
    bars = build_bars_from_ticks(d_str, data_root=data_root)
    if not bars:
        return d_str, 'empty', 0
    write_session_files(bars, bars_path, vap_path)
    return d_str, 'built', len(bars)


def find_bar_file(d_str, extra_dirs=()):
    """Locate existing 500V .bars.tsv for date d_str across standard directories (never sealed)."""
    assert_not_sealed(d_str)
    dr = _data_root()
    candidates = []
    for ed in extra_dirs:
        candidates.append(os.path.join(ed, f'{d_str}.bars.tsv'))
        candidates.append(os.path.join(ed, f'{d_str}.split.bars.tsv'))
    for base in (ROOT, MAIN_ROOT):
        candidates.extend([
            os.path.join(base, 'scratch', 'amt_tell_live', f'{d_str}.split.bars.tsv'),
            os.path.join(base, 'scratch', 'volbars500_20260615', f'{d_str}.bars.tsv'),
            os.path.join(base, 'scratch', 'volbars500_full_20261028', f'{d_str}.bars.tsv'),
        ])
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def parity_check(dates_with_refs, data_root=None):
    """Compare SessionBars('split') tick reconstruction bar-for-bar against existing .bars.tsv files."""
    dr = data_root or _data_root()
    results = []
    for d_str, ref_path in dates_with_refs:
        assert_not_sealed(d_str)
        mine = build_bars_from_ticks(d_str, data_root=dr)
        if mine is None:
            results.append({'date': d_str, 'ref': ref_path, 'status': 'NO_TICKS', 'n_mine': 0, 'n_ref': 0, 'bad': -1})
            continue
        ref = pd.read_csv(ref_path, sep='\t', header=None).values
        n = min(len(mine), len(ref))
        bad = 0
        for k in range(n):
            b, comp = mine[k]
            r = ref[k]
            ok = (
                abs(b['start'] - float(r[1])) < 0.01
                and abs(b['end'] - float(r[2])) < 0.01
                and b['o'] == float(r[3])
                and b['h'] == float(r[4])
                and b['l'] == float(r[5])
                and b['c'] == float(r[6])
                and int(b['v']) == int(r[7])
                and abs(b['bid'] - float(r[8])) < 1e-6
                and abs(b['ask'] - float(r[9])) < 1e-6
                and int(comp) == int(r[11])
            )
            if not ok:
                bad += 1
        status = 'MATCH' if bad == 0 and len(mine) == len(ref) else 'DIFF'
        results.append({'date': d_str, 'ref': ref_path, 'status': status, 'n_mine': len(mine), 'n_ref': len(ref), 'bad': bad})
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='d_from', default='2026-06-15')
    ap.add_argument('--to', dest='d_to', default='2026-10-27')
    ap.add_argument('--out-dir', default=os.path.join(ROOT, 'scratch', 'volbars500_20260615'))
    ap.add_argument('--workers', type=int, default=2)
    ap.add_argument('--overwrite', action='store_true')
    ap.add_argument('--parity-check', action='store_true')
    a = ap.parse_args()

    dr = _data_root()
    if a.parity_check:
        refs = [
            ('2025-03-11', os.path.join(dr, 'scratch', 'volbars500_full_20261028', '2025-03-11.bars.tsv')),
            ('2025-03-12', os.path.join(dr, 'scratch', 'volbars500_full_20261028', '2025-03-12.bars.tsv')),
            ('2025-05-15', os.path.join(dr, 'scratch', 'volbars500_full_20261028', '2025-05-15.bars.tsv')),
            ('2026-10-28', os.path.join(dr, 'scratch', 'amt_tell_live', '2026-10-28.split.bars.tsv')),
            ('2026-11-10', os.path.join(dr, 'scratch', 'amt_tell_live', '2026-11-10.split.bars.tsv')),
            ('2026-11-24', os.path.join(dr, 'scratch', 'amt_tell_live', '2026-11-24.split.bars.tsv')),
        ]
        refs = [(d, p) for d, p in refs if os.path.exists(p)]
        res = parity_check(refs, data_root=dr)
        for r in res:
            print(f"PARITY {r['date']} ({os.path.basename(os.path.dirname(r['ref']))}): status={r['status']} mine={r['n_mine']} ref={r['n_ref']} bad={r['bad']}")
        if any(r['status'] != 'MATCH' for r in res):
            raise SystemExit('Parity check failed!')

    tick_files = sorted(glob.glob(os.path.join(dr, 'scratch', 'msm', 'ticks', 'NQ', '*.parquet')))
    dates = []
    for p in tick_files:
        d_str = os.path.basename(p)[:10]
        if a.d_from <= d_str <= a.d_to:
            assert_not_sealed(d_str)
            # Only trading days (skip Sunday evening-only parquets with < 1000 RTH trades? Let store/barbuilder handle or check weekday < 5)
            if pd.Timestamp(d_str).weekday() < 5:
                dates.append(d_str)

    os.makedirs(a.out_dir, exist_ok=True)
    tasks = [(d, a.out_dir, dr, a.overwrite) for d in dates]
    built = exists = empty = 0
    if a.workers > 1:
        with Pool(min(2, a.workers)) as pool:
            for d_str, st, nb in pool.imap_unordered(_build_one, tasks):
                if st == 'built':
                    built += 1
                elif st == 'exists':
                    exists += 1
                else:
                    empty += 1
    else:
        for t in tasks:
            d_str, st, nb = _build_one(t)
            if st == 'built':
                built += 1
            elif st == 'exists':
                exists += 1
            else:
                empty += 1
    print(f'build_volbars_500: total_weekdays={len(dates)} built={built} exists={exists} empty={empty} -> {a.out_dir}')


if __name__ == '__main__':
    main()
