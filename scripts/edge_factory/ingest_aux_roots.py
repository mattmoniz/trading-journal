#!/usr/bin/env python3
"""Stream-ingest RTY / 6E / DX Sierra .scid files into worktree scratch/stat_model and build rolls (B7, hr-028)."""
import argparse
import glob
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'stat_model')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import f2_state as F2  # noqa: E402
import features_htf as HTF  # noqa: E402
import ingest_scid as IS  # noqa: E402
import roll as RL  # noqa: E402

DEFAULT_DATA_DIR = '/mnt/c/SierraChart-DTC/Data'
DEFAULT_SYM_LIST = os.path.join(ROOT, 'reports', 'edge_factory_symbols_RTY_6E_DX_plain.txt')


def _assert_worktree_path(path):
    real_root = os.path.realpath(ROOT)
    real_out = os.path.realpath(path)
    if not (real_out == real_root or real_out.startswith(real_root + os.sep)):
        raise RuntimeError(f'Refusing to write outside worktree: {path} -> {real_out}')


def find_scid_for_symbol(sym, data_dir=DEFAULT_DATA_DIR):
    """Locate .scid file for symbol, allowing optional ICE/exchange suffix (e.g. DXZ16_FUT_ICE.scid)."""
    exact = os.path.join(data_dir, f'{sym}.scid')
    if os.path.exists(exact):
        return exact
    matches = sorted(glob.glob(os.path.join(data_dir, f'{sym}[_-]*.scid')) + glob.glob(os.path.join(data_dir, f'{sym}.*.scid')))
    return matches[0] if matches else None


def load_symbol_list(sym_path=DEFAULT_SYM_LIST):
    with open(sym_path, 'r', encoding='utf-8') as fh:
        return [line.strip() for line in fh if line.strip()]


def run_ingest(roots=('RTY', '6E', 'DX'), data_dir=DEFAULT_DATA_DIR, sym_path=DEFAULT_SYM_LIST, allow_snap_fresh=True):
    bars_dir = os.path.join(ROOT, 'scratch', 'stat_model', 'bars_1m')
    snap_dir = os.path.join(ROOT, 'scratch', 'stat_model', 'snap')
    _assert_worktree_path(bars_dir)
    _assert_worktree_path(snap_dir)
    os.makedirs(bars_dir, exist_ok=True)
    os.makedirs(snap_dir, exist_ok=True)

    symbols = load_symbol_list(sym_path)
    by_root = {r: [s for s in symbols if s.startswith(r)] for r in roots}

    inventory = {}
    for root in roots:
        syms = by_root.get(root, [])
        present, missing = [], []
        ingested_ok, skipped, errors = 0, 0, []
        for s in syms:
            p = find_scid_for_symbol(s, data_dir=data_dir)
            if p is None:
                missing.append(s)
                continue
            present.append({'symbol': s, 'path': p, 'size': os.path.getsize(p)})
            try:
                src = p
                age = time.time() - os.path.getmtime(p)
                if age < IS.MIN_FILE_AGE_S and allow_snap_fresh:
                    snap_p = os.path.join(snap_dir, os.path.basename(p))
                    shutil.copy2(p, snap_p)
                    old_t = time.time() - (IS.MIN_FILE_AGE_S + 60)
                    os.utime(snap_p, (old_t, old_t))
                    src = snap_p
                res = IS.ingest(src, bars_dir, force=False)
                if src != p and os.path.exists(src):
                    os.unlink(src)
                if res.get('status') in ('OK', 'UNCHANGED'):
                    ingested_ok += 1
                else:
                    skipped += 1
            except Exception as exc:
                errors.append({'symbol': s, 'error': str(exc)})

        roll_summary = None
        roll_offs_summary = None
        if ingested_ok > 0:
            roll_summary = RL.build(root)
            st_clean = F2.load_clean_stitched(root)
            offs = HTF.roll_offsets(st_clean)
            n_meas = sum(1 for v in offs.values() if v is not None)
            n_none = sum(1 for v in offs.values() if v is None)
            roll_offs_summary = {'switches': len(offs), 'measured': n_meas, 'unmeasured': n_none, 'clean_bars': int(len(st_clean))}

        inventory[root] = {
            'expected': len(syms),
            'present': len(present),
            'missing': missing,
            'ingested_ok': ingested_ok,
            'skipped': skipped,
            'errors': errors,
            'roll_summary': roll_summary,
            'roll_offsets': roll_offs_summary,
        }
        print(json.dumps({root: {k: v for k, v in inventory[root].items() if k != 'missing'} | {'n_missing': len(missing)}}), flush=True)

    return inventory


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--roots', nargs='+', default=['RTY', '6E', 'DX'])
    ap.add_argument('--data-dir', default=DEFAULT_DATA_DIR)
    ap.add_argument('--sym-list', default=DEFAULT_SYM_LIST)
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'edge_factory', 'aux_ingest_report.json'))
    a = ap.parse_args()
    inv = run_ingest(roots=tuple(a.roots), data_dir=a.data_dir, sym_path=a.sym_list)
    _assert_worktree_path(a.out)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(inv, fh, indent=2)
    print(f'aux ingest complete -> {a.out}')


if __name__ == '__main__':
    main()
