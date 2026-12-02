"""Statistical Edge Model, tick-only features at every decision point (docs/STAT_MODEL_DESIGN_20261130.md section 12: order flow, pace / cadence,
defended levels). Causal: only ticks with ts < decision time. Relative: thresholds come from the session's own trades so far, prices in ADR20 units.
  big trades:   'large' = size >= the 99th percentile of this session's trade sizes so far (>= 2,000 trades, else NaN); volume share and net side
                (buyer - seller) / large volume over the last 15 minutes
  500-contract volume bars (the user's institutional-involvement read): duration of the last completed bar, mean of the last 5 vs the last 20
                (< 1 = speeding up), bars completed in the last 15 minutes
  burst:        trades per second in the last 60 s / over the last 15 minutes
  defended extremes: the session-so-far low / high; minutes in the last 60 whose low (high) came within 0.02 ADR of it without breaking it after it
                was set (retests that held), and minutes since it was set
Writes scratch/stat_model/features_ticks_<ROOT>.parquet keyed by eid (row of events_<ROOT>.parquet). Usage: ... features_ticks.py --root NQ [--workers 6]"""
import argparse
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import store  # noqa: E402

store.TICKS = os.path.join(SM, 'ticks')
SYM = 'NQ'
VOLBAR = 500
NEAR_ADR = 0.02
COLS = ['large_share_15', 'large_net_15', 'vb_dur_last', 'vb_speed_5_20', 'vb_count_15', 'burst_60_900',
        'low_retests_60', 'high_retests_60', 'min_since_low', 'min_since_high']


def session_features_df(d, ev, s):
    if s is None or len(s) < 1000:
        return [(eid, *([np.nan] * len(COLS))) for eid in ev.eid]
    sec, px = s.sec.to_numpy(float), s.price.to_numpy(float)
    sz, sd = s['size'].to_numpy(np.int64), s.side.to_numpy(np.int8)
    cumv = np.cumsum(sz)
    bar_end_idx = np.searchsorted(cumv, np.arange(VOLBAR, cumv[-1] + 1, VOLBAR), side='left')     # tick index completing each 500-contract bar
    bar_end_t = sec[bar_end_idx]
    open_us = store.session_open_utc_us(d)
    mi = (sec // 60).astype(np.int64)
    mdf = pd.DataFrame({'m': mi, 'p': px}).groupby('m').p.agg(['min', 'max'])
    mins, mlo, mhi = mdf.index.to_numpy(), mdf['min'].to_numpy(), mdf['max'].to_numpy()
    out = []
    for r in ev.itertuples():
        t = (r.decision_ts.value // 1000 - open_us) / 1e6
        k = int(np.searchsorted(sec, t, side='left'))              # ticks [0, k) are before the decision
        if k < 2000:
            out.append((r.eid, *([np.nan] * len(COLS))))
            continue
        thr = np.percentile(sz[:k], 99)
        a15 = int(np.searchsorted(sec, t - 900, side='left'))
        w_sz, w_sd = sz[a15:k], sd[a15:k]
        big = w_sz >= thr
        vol15 = w_sz.sum()
        bigv = w_sz[big].sum()
        large_share = bigv / vol15 if vol15 else np.nan
        large_net = (w_sz[big] * w_sd[big]).sum() / bigv if bigv else 0.0
        nb = int(np.searchsorted(bar_end_t, t, side='left'))       # completed volume bars before t
        if nb >= 21:
            durs = np.diff(bar_end_t[nb - 21:nb])
            vb_last, vb_speed = durs[-1], durs[-5:].mean() / (durs.mean() + 1e-9)
        else:
            vb_last = vb_speed = np.nan
        vb_count = nb - int(np.searchsorted(bar_end_t, t - 900, side='left'))
        a60 = int(np.searchsorted(sec, t - 60, side='left'))
        burst = ((k - a60) / 60.0) / ((k - a15) / 900.0 + 1e-9)
        m_now = int(t // 60)                                       # minutes strictly before the decision minute boundary
        j = int(np.searchsorted(mins, m_now, side='left'))
        lo_s, hi_s = mlo[:j], mhi[:j]
        near = NEAR_ADR * r.adr20
        i_lo, i_hi = int(np.argmin(lo_s)), int(np.argmax(hi_s))
        L, H = lo_s[i_lo], hi_s[i_hi]
        win0 = max(0, j - 60)
        lo_ret = int(np.sum(lo_s[max(win0, i_lo + 1):j] <= L + near))
        hi_ret = int(np.sum(hi_s[max(win0, i_hi + 1):j] >= H - near))
        out.append((r.eid, large_share, large_net, vb_last, vb_speed, vb_count, burst, lo_ret, hi_ret,
                    m_now - mins[i_lo], m_now - mins[i_hi]))
    return out


def session_features(args):
    d, ev = args
    return session_features_df(d, ev, store.load_session(d, SYM))


def build(root, workers, dates=None):
    global SYM
    SYM = root
    ev = pd.read_parquet(os.path.join(SM, f'events_{root}.parquet'))
    ev['eid'] = np.arange(len(ev))
    ev['d'] = ev.trade_date.dt.strftime('%Y-%m-%d')
    if dates:
        ev = ev[ev.d.isin(dates)]
    rows = []
    with Pool(workers) as pool:
        for n, part in enumerate(pool.imap_unordered(session_features, [(d, g) for d, g in ev.groupby('d')], chunksize=4), 1):
            rows.extend(part)
            if n % 200 == 0:
                print(n, 'sessions', flush=True)
    F = pd.DataFrame(rows, columns=['eid'] + COLS).sort_values('eid')
    F[COLS] = F[COLS].astype('float32')
    name = f'features_ticks_{root}.parquet' if not dates else f'features_ticks_{root}_test.parquet'
    store.atomic_write(os.path.join(SM, name), lambda t: F.to_parquet(t, index=False))
    return F


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='NQ')
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--dates', nargs='*')
    a = ap.parse_args()
    F = build(a.root, a.workers, a.dates)
    print(F.shape, F[COLS].describe().T[['mean', 'min', 'max']].round(3).to_string())
