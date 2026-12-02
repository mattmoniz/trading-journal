"""AMT tell fires over the 10-year 500V cache, OUTCOME-BLIND (J184 build order step 3; order-flow universe for the row-245 grid).

Reuses the live decision code exactly (hr-022): scripts/amt_tell_live/core.py (baseline_inputs, replay with the live BOOK_SPEC: V1, V3, V1P) on top of
scripts/amt_vbars/vbars.py + trade.py, reading bars through vbars.load_session (the file round trip live's session_arrays mirrors). Only new code: the
date loop with live's rolling prior-20-session baseline (persist.load_prior_stats: the 20 sessions before d, holidays included like live's validated
stats) and the output columns.

Outcome-blind: the stored rows hold ENTRY fields only (date, book, dir, signal bar, entry bar, entry price, stop, risk, fallback flag). trade.simulate
walks each position to its exit internally (one position at a time is part of the rule), but no exit, P&L, MFE or break flag is stored or printed.

Bars: scratch/volbars500_10y (build_volbars_500.py --ticks-store stat_model), whose manifest.csv flags sessions that cannot match live (roll evening
dropped, or the store's contract differs from live's roll rule): those rows carry live_comparable = False.

Parity: on every date in both the cache and amt_tell_trades (bar_rule 'split', live since 2026-10-28) the (book, sig_idx, direction, entry_idx,
risk_points) must match; mismatches are listed.
Usage: scratch/.venv/bin/python -W ignore scripts/amt_vbars/history_10y_fires.py [--bars-dir scratch/volbars500_10y] [--out scratch/amt_tell_10y/fires_split.parquet]"""
import argparse
import datetime
import glob
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'amt_tell_live'))
import vbars as V  # noqa: E402
import core  # noqa: E402  (scripts/amt_tell_live/core.py; imports trade as T)

T = core.T
MAX_PRIOR_SPAN_DAYS = 45      # 20 prior sessions span ~28 calendar days; a longer span means a hole (the sealed window, missing files) -> no baseline
ENTRY_COLS = ['date', 'book', 'dir', 'sig_idx', 'entry_idx', 'sig_end_sec', 'entry_price', 'stop_price', 'risk_points', 'stop_fallback']


def fires_for_session(S, prior_stats):
    """Entry rows for one session (all live books) or [] when the baseline is not usable. prior_stats = [(rth_range, {hour: sec}), ...] oldest first."""
    inp = core.baseline_inputs(prior_stats)
    if inp is None:
        return None
    ctx = T.prep(S, inp[0], inp[1])
    if ctx is None:
        return None
    books, _ = core.replay(ctx, final=True)
    rows = []
    for b, trs in books.items():
        for t in trs:
            rows.append(dict(date=S['d'], book=b, dir=int(t['dir']), sig_idx=int(t['sig']), entry_idx=int(t['ei']), sig_end_sec=float(S['end'][t['sig']]),
                             entry_price=float(t['entry']), stop_price=float(t['stop']), risk_points=float(t['risk']), stop_fallback=bool(t['fb'])))
    return rows


def live_parity(fires):
    """Compare with the live amt_tell_trades rows (bar_rule split) on the overlapping dates."""
    import persist
    cur = persist.connect().cursor()
    cur.execute("SELECT trade_date::text, book, direction, sig_idx, entry_idx, risk_points::float FROM amt_tell_trades WHERE bar_rule='split' ORDER BY 1, 2, 4")
    live = pd.DataFrame(cur.fetchall(), columns=['date', 'book', 'dir', 'sig_idx', 'entry_idx', 'risk_live'])
    days = sorted(set(live['date']) & set(fires['date']))
    a = fires[fires['date'].isin(days)][['date', 'book', 'dir', 'sig_idx', 'entry_idx', 'risk_points', 'live_comparable']]
    b = live[live['date'].isin(days)]
    m = a.merge(b, on=['date', 'book', 'dir', 'sig_idx', 'entry_idx'], how='outer', indicator=True)
    both = m[m['_merge'] == 'both']
    risk_eq = bool((np.abs(both['risk_points'] - both['risk_live']) < 1e-6).all()) if len(both) else None
    return dict(days=len(days), replay=int(len(a)), live=int(len(b)), matched=int(len(both)), only_replay=int((m['_merge'] == 'left_only').sum()),
                only_live=int((m['_merge'] == 'right_only').sum()), risk_equal=risk_eq,
                mismatch_rows=m[m['_merge'] != 'both'][['date', 'book', 'dir', 'sig_idx', 'entry_idx', '_merge']].astype(str).values.tolist()[:40])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bars-dir', default=os.path.join(ROOT, 'scratch', 'volbars500_10y'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'amt_tell_10y', 'fires_split.parquet'))
    ap.add_argument('--from', dest='d_from', default='0000')
    ap.add_argument('--to', dest='d_to', default='9999')
    a = ap.parse_args()
    V.ROOT = a.bars_dir
    mp = os.path.join(a.bars_dir, 'manifest.csv')
    if os.path.exists(mp):
        man = pd.read_csv(mp)
        comparable = dict(zip(man['date'], man['live_comparable'].astype(bool)))
    else:
        print(f'WARNING: no {mp}; every row gets live_comparable = False', flush=True)
        comparable = {}
    dates = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(a.bars_dir, '*.bars.tsv')))
    dates = [d for d in dates if d <= a.d_to]
    hist, hist_dates, rows = [], [], []
    n_base = n_nobase = 0
    for k, d in enumerate(dates):
        try:
            S = V.load_session(d)
        except Exception as e:  # noqa: BLE001 -- an unreadable file is reported and skipped, never silently
            print('skip', d, repr(e)[:120], flush=True)
            continue
        if d >= a.d_from:
            prior = hist[-core.PRIOR_N:]
            span_ok = len(hist_dates) >= core.PRIOR_N and (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(hist_dates[-core.PRIOR_N])).days <= MAX_PRIOR_SPAN_DAYS
            r = fires_for_session(S, prior) if span_ok else None
            if r is None:
                n_nobase += 1
            else:
                n_base += 1
                rows.extend(r)
        hist.append(V.session_stats(S))
        hist_dates.append(d)
        if (k + 1) % 250 == 0:
            print(f'  {k + 1}/{len(dates)} sessions ({d}), fires so far {len(rows)}', flush=True)
    fires = pd.DataFrame(rows, columns=ENTRY_COLS)
    fires['live_comparable'] = fires['date'].map(comparable).fillna(False).astype(bool)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    tmp = a.out + '.tmp'
    fires.to_parquet(tmp, index=False)
    os.replace(tmp, a.out)
    print(f'{len(dates)} sessions; with a usable baseline {n_base}, without {n_nobase}; {len(fires)} entries -> {a.out}')
    print('COUNTS ONLY (no outcomes):')
    f = fires.assign(year=fires['date'].str.slice(0, 4))
    print(f.groupby(['year', 'book']).agg(n=('dir', 'size'), sessions=('date', 'nunique'), long=('dir', lambda x: int((x == 1).sum())),
                                          short=('dir', lambda x: int((x == -1).sum())), med_risk=('risk_points', 'median'),
                                          not_comparable=('live_comparable', lambda x: int((~x).sum()))).round(2).to_string())
    print('LIVE PARITY vs amt_tell_trades (split):')
    print(live_parity(fires))


if __name__ == '__main__':
    main()
