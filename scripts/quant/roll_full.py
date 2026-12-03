"""Full-history causal roll (2009/10-2026) for the quant panel, WITHOUT touching scratch/stat_model: its roll_* / stitched_* files feed the
live T5A scorer and the 17:05 nightly job (forward_nightly.sh re-runs roll.py over scratch/stat_model/bars_1m), so the 2010-2016 vault
contracts live apart in scratch/stat_model/bars_1m_vault/ and never enter that folder.
This script links both folders into scratch/quant/bars_1m_all/ and runs the ONE roll (scripts/stat_model/roll.py, hr-022) with its input
and output folders pointed there; writes scratch/quant/roll/roll_<ROOT>.parquet (+ summary; stitched minutes are not needed by the panel).
Check: from the existing coverage start, the front contract per trade date must equal scratch/stat_model/roll_<ROOT>.parquet.
Outcome-blind (volumes and contract names only). Usage: scratch/.venv/bin/python -I scripts/quant/roll_full.py [--root NQ ...] [--keep-stitched]"""
import argparse
import glob
import json
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
SM = os.path.join(REPO, 'scratch', 'stat_model')
ALL = os.path.join(REPO, 'scratch', 'quant', 'bars_1m_all')
OUT = os.path.join(REPO, 'scratch', 'quant', 'roll')
sys.path.insert(0, os.path.join(REPO, 'scripts', 'stat_model'))
import roll as ROLL  # noqa: E402


def link_all():
    """Symlink every contract file of bars_1m and bars_1m_vault into bars_1m_all (a name in both = error: no silent override)."""
    os.makedirs(ALL, exist_ok=True)
    seen = {}
    for src in ('bars_1m', 'bars_1m_vault'):
        for p in glob.glob(os.path.join(SM, src, '*')):
            n = os.path.basename(p)
            if n.endswith('.tmp'):
                continue
            if n in seen and seen[n] != src:
                raise SystemExit(f'{n} is in both {seen[n]} and {src}')
            seen[n] = src
            dst = os.path.join(ALL, n)
            if os.path.islink(dst) and os.readlink(dst) == p:
                continue
            if os.path.lexists(dst):
                os.remove(dst)
            os.symlink(p, dst)
    for n in os.listdir(ALL):                                   # drop links whose source is gone
        if n not in seen:
            os.remove(os.path.join(ALL, n))
    return len(seen)


def build(root, keep_stitched=False):
    ROLL.BARS, ROLL.OUT = ALL, OUT
    os.makedirs(OUT, exist_ok=True)
    s = ROLL.build(root)
    st = os.path.join(OUT, f'stitched_1m_{root}.parquet')
    if os.path.exists(st) and not keep_stitched:
        os.remove(st)                                           # not needed by the panel; avoids a second copy of every minute
    # keep_stitched (2026-12-03, busy-down close-short confirmation): the minute series stays in scratch/quant/roll ONLY (wl-131)
    new = pd.read_parquet(os.path.join(OUT, f'roll_{root}.parquet'))[['trade_date', 'contract']]
    old = pd.read_parquet(os.path.join(SM, f'roll_{root}.parquet'))[['trade_date', 'contract']]
    m = old.merge(new, on='trade_date', how='left', suffixes=('_old', '_new'))
    diff = m[m.contract_old != m.contract_new]
    s['overlap_check'] = {'old_days': len(old), 'days_differing': len(diff),
                          'examples': [f'{d.date()}: old {a} new {b}' for d, a, b in diff.head(8).itertuples(index=False)]}
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', action='append', choices=['NQ', 'ES', 'RTY', 'ZN', '6E'])
    ap.add_argument('--keep-stitched', action='store_true', help='keep stitched_1m_<ROOT>.parquet in scratch/quant/roll (never scratch/stat_model)')
    a = ap.parse_args()
    roots = a.root or ['NQ', 'ES', 'RTY', 'ZN', '6E']
    print(json.dumps({'linked_files': link_all()}), flush=True)
    for r in roots:
        print(json.dumps(build(r, a.keep_stitched), default=str), flush=True)


if __name__ == '__main__':
    main()
