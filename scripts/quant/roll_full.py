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
sys.path.insert(0, HERE)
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


def _load_root_on_schedule(root, _orig=None):
    """ROLL.load_root with the stray weekend prints (Fri 17:00 -> Sun 18:00 ET; panel.off_schedule) AND bars on exchange non-sessions (CMES
    holidays) dropped. In the 2011-2012 Sierra files
    a Sunday-morning print in the NEXT contract made it that ghost session's volume leader, and the forward-only latch then switched 2-7
    weeks early (J215, verified 12-03: NQ 2011-11-21 / 2012-02-20 / 2012-05-21, ES 2011-04-25 / 2011-11-21 / 2012-08-06 / 2014-09-01).
    roll.py itself (the live nightly roll, 2016+ data, no such prints) is NOT edited; the overlap check proves the 2016+ calendar unchanged."""
    import panel as P
    bars = _orig(root)
    off = P.off_schedule(bars.index)
    sessions, _ = P.calendar_info('CMES', bars['trade_date'].min(), bars['trade_date'].max() + pd.Timedelta(days=7))
    non_session = ~bars['trade_date'].isin(sessions)            # exchange holidays: e.g. Good Friday 2011-04-22 ESU11 6 lots > ESM11 3 lots
    print(json.dumps({'root': root, 'off_schedule_bars_dropped': int(off.sum()), 'non_session_bars_dropped': int((non_session & ~off).sum())}), flush=True)
    return bars[~off & ~non_session]


def build(root, keep_stitched=False):
    """Runs the ONE roll into a temp folder, then moves the files into scratch/quant/roll atomically (os.replace), so a reader
    (panel.py) never sees a half-written file. Asserts the output is never scratch/stat_model and the 2016+ calendar equals the live one."""
    import functools
    import shutil
    import tempfile
    assert os.path.realpath(OUT) != os.path.realpath(SM), 'roll_full must never write scratch/stat_model (wl-131)'
    os.makedirs(OUT, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=OUT, prefix='.tmp_')
    orig = ROLL.load_root
    ROLL.BARS, ROLL.OUT = ALL, tmp
    ROLL.load_root = functools.partial(_load_root_on_schedule, _orig=orig)
    try:
        s = ROLL.build(root)
    finally:
        ROLL.load_root = orig
    new = pd.read_parquet(os.path.join(tmp, f'roll_{root}.parquet'))[['trade_date', 'contract']]
    old = pd.read_parquet(os.path.join(SM, f'roll_{root}.parquet'))[['trade_date', 'contract']]
    m = old.merge(new, on='trade_date', how='left', suffixes=('_old', '_new'))
    dropped = m[m.contract_new.isna()]                          # exchange non-sessions dropped on purpose (mourning days, Good Fridays)
    s['dates_dropped_non_session'] = [str(pd.Timestamp(d).date()) for d in dropped.trade_date]
    diff = m[m.contract_new.notna() & (m.contract_old != m.contract_new)]
    s['overlap_check'] = {'old_days': len(old), 'days_differing': len(diff),
                          'examples': [f'{d.date()}: old {a} new {b}' for d, a, b in diff.head(8).itertuples(index=False)]}
    seam_end = pd.Timestamp(old.trade_date.min()) + pd.Timedelta(days=14)
    off_seam = diff[pd.to_datetime(diff.trade_date) > seam_end]
    s['overlap_check']['days_differing_after_seam'] = len(off_seam)
    if len(off_seam):
        shutil.rmtree(tmp)
        raise SystemExit(f'{root}: {len(off_seam)} days differ from the live roll after its 2016 start seam; nothing written')
    for n in os.listdir(tmp):
        if n.startswith('stitched_1m_') and not keep_stitched:
            continue
        os.replace(os.path.join(tmp, n), os.path.join(OUT, n))
    shutil.rmtree(tmp)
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
