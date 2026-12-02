#!/usr/bin/env python3
"""Build 500-contract split volume bars from NQ tick parquets using barbuilder.py SessionBars('split') (hr-022, the live tell sidecar's own bar rule).

Two tick stores (same per-calendar-day parquet layout, read through scripts/msm/store.load_session):
  --ticks-store msm         scratch/msm/ticks/NQ        2023-03-07 onward (the original default)
  --ticks-store stat_model  scratch/stat_model/ticks/NQ 2016-09-08 onward, exact contract names (cv-133); the 10-year cache (J184 build order step 2)

Never reads sealed dates (2025-05-17..2026-06-14). Bars carry prices, so a sealed-window build is a sealed spend (spendSealedLook, the user's go), not a cache job.
Supports incremental builds (skips dates already present in out_dir), writes manifest.csv in out_dir (one row per date: contract, evening dropped, trades, bars),
and two parity checks against files the ORIGINAL code / the live sidecar wrote: --parity-check (6 fixed dates, rebuilt from ticks) and --compare-dirs (every overlapping
date, file vs file).

Roll evenings: store.load_session drops the 18:00-24:00 evening when the previous calendar day's file is another contract (a mid-week roll). The live sidecar instead reads the
session contract's own .scid, evening included, so on those dates (manifest evening_other_contract=True, ~4 a year) every bar boundary of the session differs from live;
downstream replays must exclude or disclose them.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/build_volbars_500.py --from 2026-06-15 --to 2026-10-27 --workers 2 --parity-check
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/build_volbars_500.py --ticks-store stat_model --from 2016-09-09 --to 2026-12-01 --skip-sealed \
      --out-dir scratch/volbars500_10y --workers 2 --compare-dirs scratch/volbars500_full_20261028,scratch/volbars500_20260615,scratch/amt_tell_live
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


TICK_STORES = {'msm': ('scratch', 'msm', 'ticks'), 'stat_model': ('scratch', 'stat_model', 'ticks')}


def _data_root(ticks_store='msm'):
    return ROOT if os.path.exists(os.path.join(ROOT, *TICK_STORES[ticks_store], 'NQ')) else MAIN_ROOT


def _ticks_dir(data_root, ticks_store):
    return os.path.join(data_root, *TICK_STORES[ticks_store])


QUARTER_CODES = {3: 'H', 6: 'M', 9: 'U', 12: 'Z'}


def _third_friday(y, m):
    import datetime
    d = datetime.date(y, m, 15)
    return d + datetime.timedelta(days=(4 - d.weekday()) % 7)


def live_rule_contract(d_str):
    """Front NQ contract for trade date d_str under live's rule (price_bars_contract_calendar, 2023-2026): the quarterly contract rolls at the session of the
    Monday of its predecessor's expiry week (third-Friday week; that session opens Sunday 18:00 ET). Returns e.g. 'NQM24' (the 10-year store's exact-name format).
    Checked against the DB calendar in --check-live-rule. The 10-year tick store rolls on prior-session volume, 1-2 sessions later."""
    import datetime
    d = datetime.date.fromisoformat(str(d_str)[:10])
    y = d.year
    for yy, m in [(y, 3), (y, 6), (y, 9), (y, 12), (y + 1, 3)]:
        roll_monday = _third_friday(yy, m) - datetime.timedelta(days=4)
        if d < roll_monday:
            return f'NQ{QUARTER_CODES[m]}{yy % 100:02d}'
    raise AssertionError(d_str)


def is_sealed(d_str):
    return SEALED_START <= str(d_str)[:10] <= SEALED_END


def assert_not_sealed(d_str):
    if SEALED_START <= str(d_str)[:10] <= SEALED_END:
        raise ValueError(f'SEALED WINDOW VIOLATION: {d_str}')


def build_bars_from_ticks(d_str, data_root=None, ticks_store='msm', info=None):
    """Build split 500V bars for session d_str from scratch/<ticks_store>/ticks/NQ using barbuilder.SessionBars('split').
    `info` (a dict), when given, receives the session's attrs (contract, evening_missing, evening_other_contract, n_trades, unknown aggressor trades)."""
    assert_not_sealed(d_str)
    dr = data_root or _data_root(ticks_store)
    store.ROOT = dr
    store.TICKS = _ticks_dir(dr, ticks_store)
    s = store.load_session(d_str, sym='NQ')
    if s is None or len(s) == 0:
        return None
    if info is not None:
        info.update(code=s.attrs.get('code'), evening_missing=bool(s.attrs.get('evening_missing')), evening_other_contract=bool(s.attrs.get('evening_other_contract')),
                    n_trades=int(len(s)), n_unknown_side=int((s['side'].values == 0).sum()), volume=int(s['size'].sum()))
    sb = SessionBars('split')
    for sec, px, sz, sd in zip(s['sec'].values, s['price'].values, s['size'].values, s['side'].values):
        sb.feed(float(sec), float(px), int(sz), SIDE_MAP[int(sd)])
    return sb.all_bars()


def _build_one(args):
    d_str, out_dir, data_root, overwrite, ticks_store = args
    assert_not_sealed(d_str)
    bars_path = os.path.join(out_dir, f'{d_str}.bars.tsv')
    vap_path = os.path.join(out_dir, f'{d_str}.vap.tsv')
    if os.path.exists(bars_path) and os.path.exists(vap_path) and not overwrite:
        return d_str, 'exists', 0, None
    info = {}
    bars = build_bars_from_ticks(d_str, data_root=data_root, ticks_store=ticks_store, info=info)
    if not bars:
        return d_str, 'empty', 0, None
    write_session_files(bars, bars_path, vap_path)   # atomic (tmp + rename), so a kill never leaves a truncated file that a rerun skips as 'exists'
    lr = live_rule_contract(d_str)
    info.update(date=d_str, n_bars=len(bars), live_rule_contract=lr, contract_matches_live_rule=(info.get('code') == lr),
                # usable for a live-parity replay: the session's ticks come from the contract live would trade, evening included
                live_comparable=bool(info.get('code') == lr and not info.get('evening_other_contract')))
    return d_str, 'built', len(bars), info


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


def parity_check(dates_with_refs, data_root=None, ticks_store='msm'):
    """Compare SessionBars('split') tick reconstruction bar-for-bar against existing .bars.tsv files."""
    dr = data_root or _data_root(ticks_store)
    results = []
    for d_str, ref_path in dates_with_refs:
        assert_not_sealed(d_str)
        mine = build_bars_from_ticks(d_str, data_root=dr, ticks_store=ticks_store)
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


def _bar_rows_equal(a, r):
    """One bars.tsv row vs another (same columns as parity_check): start / end within 0.01 s, o h l c v bid ask equal, completed flag equal."""
    return (abs(float(a[1]) - float(r[1])) < 0.01 and abs(float(a[2]) - float(r[2])) < 0.01 and all(float(a[k]) == float(r[k]) for k in (3, 4, 5, 6, 7))
            and abs(float(a[8]) - float(r[8])) < 1e-6 and abs(float(a[9]) - float(r[9])) < 1e-6 and int(a[11]) == int(r[11]))


def compare_dirs(out_dir, ref_dirs, manifest=None):
    """File-vs-file parity of out_dir's bars against every overlapping date in ref_dirs (files the original builder or the live sidecar wrote).
    Returns rows (date, ref_dir, status, n_mine, n_ref, bad, evening_other_contract)."""
    mine_dates = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(out_dir, '*.bars.tsv')))
    ev = {}
    if manifest is not None and len(manifest):
        ev = dict(zip(manifest['date'], manifest['evening_other_contract']))
    rows = []
    for d in mine_dates:
        for rd in ref_dirs:
            rp = None
            for name in (f'{d}.bars.tsv', f'{d}.split.bars.tsv'):
                if os.path.exists(os.path.join(rd, name)):
                    rp = os.path.join(rd, name)
                    break
            if rp is None:
                continue
            m = pd.read_csv(os.path.join(out_dir, f'{d}.bars.tsv'), sep='\t', header=None).values
            r = pd.read_csv(rp, sep='\t', header=None).values
            n = min(len(m), len(r))
            bad = sum(0 if _bar_rows_equal(m[k], r[k]) else 1 for k in range(n))
            status = 'MATCH' if bad == 0 and len(m) == len(r) else 'DIFF'
            rows.append(dict(date=d, ref_dir=os.path.basename(rd.rstrip('/')), status=status, n_mine=len(m), n_ref=len(r), bad=bad,
                             evening_other_contract=bool(ev.get(d, False))))
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='d_from', default='2026-06-15')
    ap.add_argument('--to', dest='d_to', default='2026-10-27')
    ap.add_argument('--out-dir', default=os.path.join(ROOT, 'scratch', 'volbars500_20260615'))
    ap.add_argument('--workers', type=int, default=2)
    ap.add_argument('--overwrite', action='store_true')
    ap.add_argument('--parity-check', action='store_true')
    ap.add_argument('--ticks-store', choices=sorted(TICK_STORES), default='msm')
    ap.add_argument('--skip-sealed', action='store_true', help='leave sealed dates out of a range that spans them (default: refuse such a range)')
    ap.add_argument('--check-live-rule', action='store_true', help='compare live_rule_contract() with price_bars_contract_calendar (read-only SELECT) and exit')
    ap.add_argument('--compare-dirs', default='', help='comma-separated reference dirs; after the build, file-vs-file parity for every overlapping date -> out_dir/parity.csv')
    a = ap.parse_args()

    dr = _data_root(a.ticks_store)
    if a.check_live_rule:
        sys.path.insert(0, os.path.join(ROOT, 'scripts', 'amt_tell_live'))
        import persist
        cur = persist.connect().cursor()
        cur.execute("SELECT trade_date::text, contract FROM price_bars_contract_calendar WHERE symbol='NQ' ORDER BY trade_date")
        cal = cur.fetchall()
        bad = [(d, c, live_rule_contract(d)) for d, c in cal if pd.Timestamp(d).weekday() < 5 and live_rule_contract(d) != c]
        print(f'check-live-rule: {len(cal)} calendar rows {cal[0][0]}..{cal[-1][0]}, weekday mismatches {len(bad)}')
        for b in bad:
            print('  ', *b)
        return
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
        res = parity_check(refs, data_root=dr, ticks_store=a.ticks_store)
        for r in res:
            print(f"PARITY {r['date']} ({os.path.basename(os.path.dirname(r['ref']))}): status={r['status']} mine={r['n_mine']} ref={r['n_ref']} bad={r['bad']}")
        if any(r['status'] != 'MATCH' for r in res):
            raise SystemExit('Parity check failed!')

    tick_files = sorted(glob.glob(os.path.join(_ticks_dir(dr, a.ticks_store), 'NQ', '*.parquet')))
    dates = []
    for p in tick_files:
        d_str = os.path.basename(p)[:10]
        if a.d_from <= d_str <= a.d_to:
            if a.skip_sealed and is_sealed(d_str):
                continue
            assert_not_sealed(d_str)
            # Only trading days (skip Sunday evening-only parquets with < 1000 RTH trades? Let store/barbuilder handle or check weekday < 5)
            if pd.Timestamp(d_str).weekday() < 5:
                dates.append(d_str)

    os.makedirs(a.out_dir, exist_ok=True)
    tasks = [(d, a.out_dir, dr, a.overwrite, a.ticks_store) for d in dates]
    built = exists = empty = 0
    man_path = os.path.join(a.out_dir, 'manifest.csv')
    man = pd.read_csv(man_path) if os.path.exists(man_path) else pd.DataFrame()
    new_rows, empty_dates = [], []

    def _tally(res):
        nonlocal built, exists, empty
        d_str, st, nb, info = res
        if st == 'built':
            built += 1
            new_rows.append(info)
            if built % 100 == 0:
                print(f'  built {built} (last {d_str})', flush=True)
        elif st == 'exists':
            exists += 1
        else:
            empty += 1
            empty_dates.append(d_str)

    if a.workers > 1:
        with Pool(min(2, a.workers)) as pool:
            for res in pool.imap_unordered(_build_one, tasks):
                _tally(res)
    else:
        for t in tasks:
            _tally(_build_one(t))
    if new_rows:
        add = pd.DataFrame(new_rows)
        man = add if man.empty else pd.concat([man[~man['date'].isin(add['date'])], add], ignore_index=True)
        man = man.sort_values('date').reset_index(drop=True)
        store.atomic_write(man_path, lambda t: man.to_csv(t, index=False))
    print(f'build_volbars_500: store={a.ticks_store} total_weekdays={len(dates)} built={built} exists={exists} empty={empty} -> {a.out_dir}')
    if empty_dates:
        print('  empty (no ticks in the session window): ' + ' '.join(sorted(empty_dates)))
    if len(man):
        print(f"  manifest {len(man)} dates; evening_other_contract (roll evenings dropped, differ from live): {int(man['evening_other_contract'].sum())}; "
              f"evening_missing: {int(man['evening_missing'].sum())}; contract != live rule: {int((~man['contract_matches_live_rule'].astype(bool)).sum())}; "
              f"live_comparable: {int(man['live_comparable'].astype(bool).sum())}; unknown-side trades: {int(man['n_unknown_side'].sum())}")

    if a.compare_dirs:
        refs = [os.path.join(ROOT, x) if not os.path.isabs(x) else x for x in a.compare_dirs.split(',') if x]
        par = compare_dirs(a.out_dir, refs, man)
        store.atomic_write(os.path.join(a.out_dir, 'parity.csv'), lambda t: par.to_csv(t, index=False))
        if par.empty:
            print('  compare-dirs: no overlapping dates')
        else:
            for rd, g in par.groupby('ref_dir'):
                diff = g[g.status != 'MATCH']
                print(f"  compare-dirs {rd}: {len(g)} dates, MATCH {int((g.status == 'MATCH').sum())}, DIFF {len(diff)} "
                      f"(of which roll evenings {int(diff['evening_other_contract'].sum())})" + (f": {' '.join(diff['date'].head(12))}" if len(diff) else ''))


if __name__ == '__main__':
    main()
