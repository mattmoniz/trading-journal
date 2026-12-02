"""Grind-up events over the 10-year stitched NQ minute bars (2016-09..), OUTCOME-BLIND: counts and parity only, no forward return is read.
Order-flow universe step 1 (J184 scoping, user 2026-12-02: rebuild the user's setups over years of history to test ride / stop rules on them).
Reuses the live rule exactly (hr-022): scripts/grind_up/build_events.events_from (GrindWalker + quiet_table) and scripts/msm/events.build_all +
sigma_series with the fitted span from scratch/msm/events/params.json. Only new code: converting scratch/stat_model/stitched_1m_NQ.parquet
(the 10-year stitch, roll.py calendar) into the msm minute layout (date = session date, sec = seconds from the 18:00 ET session open, cv-119).
Parity: on the overlap with scratch/grind_up/events.parquet (msm minutes 2023-03-07..2026-06-14) the rebuilt confirmations must match by
(date, T, side) with the same k / strict / quiet / htf; mismatches are listed (roll days, the EWMA seed, minute-bar differences).
Usage: scratch/.venv/bin/python -W ignore scripts/grind_up/history_10y.py [--to 2026-11-30] -> scratch/grind_up/events_10y.parquet"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import store  # noqa: E402
import events as EV  # noqa: E402  (scripts/msm/events.py)
import build_events as BE  # noqa: E402

STITCH = os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet')
ROLL = os.path.join(ROOT, 'scratch', 'stat_model', 'roll_NQ.parquet')
OUT = os.path.join(ROOT, 'scratch', 'grind_up', 'events_10y.parquet')
REF = os.path.join(ROOT, 'scratch', 'grind_up', 'events.parquet')


def minutes_from_stitch(to):
    """stitched 1-min bars -> msm layout (date, sec, h, l, c, code, t_start), front contract only, every session kept (J185)."""
    st = pd.read_parquet(STITCH, columns=['contract', 'high', 'low', 'close', 'trade_date'])
    st['date'] = pd.DatetimeIndex(st['trade_date']).strftime('%Y-%m-%d')
    st = st[st['date'] <= to]
    # J185 fix: NO thin_front drop. It removed real NYSE days (2020-03-16, 2025-09-16, 2025-11-28, 2026-06-15) and kept 5 holidays.
    # Like live, every session with bars feeds sigma and quiet_table's 20-session window (Thanksgiving included); events are then
    # kept on NYSE trading days only (grind_live.py skips non-NYSE sessions via store.trading_days).
    t_start = (st.index.as_unit('s').asi8).astype(np.int64)
    opens = {d: store.session_open_utc_us(d) // 1_000_000 for d in st['date'].unique()}
    sec = t_start - st['date'].map(opens).to_numpy(np.int64)
    mn = pd.DataFrame({'date': st['date'].to_numpy(object), 'sec': sec, 'h': st['high'].to_numpy(float), 'l': st['low'].to_numpy(float),
                       'c': st['close'].to_numpy(float), 'code': st['contract'].to_numpy(object), 't_start': t_start})
    assert mn['sec'].between(0, 23 * 3600).all(), 'sec outside the 18:00 ET session (cv-119)'
    return mn.sort_values('t_start', kind='mergesort').reset_index(drop=True), 0


def sigma_for(mn, span):
    """The msm EWMA sigma (events.build_all + sigma_series, same span), looked up at each bar's (date, sec)."""
    sessions = EV.build_all(mn[['date', 'sec', 'c', 'code']])
    parts = [pd.DataFrame({'date': d, 'sec': grid.astype(np.int64), 'sigma': s}) for d, grid, c, r, s in EV.sigma_series(sessions, span)]
    sg = pd.concat(parts, ignore_index=True)
    return mn[['date', 'sec']].merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)


def parity(ev, ref_path=REF, skip_first=5):
    """Compare with the existing msm-built events on the overlap (skipping the first sessions of the reference while its EWMA seeds)."""
    ref = pd.read_parquet(ref_path)
    days = sorted(ref['date'].unique())[skip_first:]
    lo, hi = days[0], days[-1]
    a = ev[(ev['date'] >= lo) & (ev['date'] <= hi)]
    b = ref[(ref['date'] >= lo) & (ref['date'] <= hi)]
    key = ['date', 'T', 'side']
    m = a.merge(b, on=key, how='outer', suffixes=('_new', '_ref'), indicator=True)
    both = m[m['_merge'] == 'both']
    out = {'window': f'{lo}..{hi}', 'new': int(len(a)), 'ref': int(len(b)), 'matched': int(len(both)),
           'only_new': int((m['_merge'] == 'left_only').sum()), 'only_ref': int((m['_merge'] == 'right_only').sum())}
    for col in ('k', 'strict', 'htf', 'quiet'):
        x, y = both[f'{col}_new'], both[f'{col}_ref']
        out[f'{col}_equal'] = round(float(((x == y) | (x.isna() & y.isna())).mean()), 4) if len(both) else None
    gk = lambda d: d.assign(grind=(d['k'] >= 2) & (d['quiet'] == True))  # noqa: E712
    ga, gb = gk(a), gk(b)
    sa = set(map(tuple, ga.loc[ga['grind'], key].to_numpy())); sb = set(map(tuple, gb.loc[gb['grind'], key].to_numpy()))
    out.update(grind_new=len(sa), grind_ref=len(sb), grind_both=len(sa & sb))
    bad_days = m.loc[m['_merge'] != 'both', 'date'].value_counts()
    out['mismatch_days_top'] = {str(k): int(v) for k, v in bad_days.head(12).items()}
    out['mismatch_days_n'] = int(len(bad_days))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--to', default='2026-11-30')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    span = int(json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json')))['span'])
    mn, n_thin = minutes_from_stitch(a.to)
    sig = sigma_for(mn, span)
    ev = BE.events_from(mn, sig)
    nyse = set(store.trading_days(mn['date'].min(), mn['date'].max()))
    n_all = len(ev)
    ev = ev[ev['date'].isin(nyse)].reset_index(drop=True)           # live fires on NYSE sessions only (J185)
    store.atomic_write(a.out, lambda t: ev.to_parquet(t, index=False))
    ev['year'] = ev['date'].str.slice(0, 4)
    ev['grind'] = (ev['k'] >= 2) & (ev['quiet'] == True)  # noqa: E712
    print(f'{len(mn):,} minute bars, {mn.date.nunique()} sessions ({mn.date.min()}..{mn.date.max()}), span {span}; events on non-NYSE days dropped: {n_all - len(ev)}')
    print(f'{len(ev):,} confirmations 10:00-15:00 -> {a.out}')
    print('COUNTS ONLY (no outcomes):')
    print(ev.groupby(['year', 'side']).agg(n=('k', 'size'), sessions=('date', 'nunique'), k_ge2=('k', lambda x: int((x >= 2).sum())),
                                           grind=('grind', 'sum'), quiet=('quiet', 'mean')).round(3).to_string())
    print('PARITY vs scratch/grind_up/events.parquet:')
    print(json.dumps(parity(ev), indent=1))


if __name__ == '__main__':
    main()
