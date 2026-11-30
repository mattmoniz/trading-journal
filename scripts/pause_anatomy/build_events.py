"""Pause events + order-flow fingerprint (docs/PAUSE_ANATOMY_PREREG_20261130.md sections 1-2). OUTCOME-BLIND: every window
ends at the pause time P; nothing after P is read; prints counts and feature quantiles only.
Usage: scratch/.venv/bin/python scripts/pause_anatomy/build_events.py [--from 2023-03-07] [--to 2025-05-16]
       -> scratch/pause_anatomy/events.parquet"""
import argparse
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'ml_meta_labeling'))
import store  # noqa: E402
from features_dir import Zigzag  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'pause_anatomy')
P_FROM, P_TO = store.RTH_OPEN_S + 1800, store.RTH_OPEN_S + 5.5 * 3600     # 10:00 .. 15:00 ET
STALL, MIN_DEPTH, TICK = 3, 0.25, 0.25


def find_pauses(mn, sig):
    dates, secs, cl, hi, lo, codes = (mn.date.to_numpy(object), mn.sec.to_numpy(np.int64), mn.c.to_numpy(float),
                                      mn.h.to_numpy(float), mn.l.to_numpy(float), mn.code.to_numpy(object))
    t_start = mn.t_start.to_numpy(np.int64)
    tix = {int(t): k for k, t in enumerate(t_start)}
    z5, z15 = Zigzag(0.5), Zigzag(1.5)
    pb = {1: None, -1: None}     # open pullback per side: dict(start_i, ext, stall, H1, Lp)
    rows, last_code, last_u = [], None, np.nan
    for i in range(len(cl)):
        if codes[i] != last_code:
            z5.reset(); z15.reset(); pb = {1: None, -1: None}; last_code = codes[i]
        u = sig[i] * math.sqrt(60.0) * cl[i] if sig[i] == sig[i] else last_u
        last_u = u
        if u != u:
            continue
        sl0, sh0 = z5.sl, z5.sh
        z5.update(cl[i], 0.5 * u, int(t_start[i]))
        z15.update(cl[i], 1.5 * u, int(t_start[i]))
        new_high, new_low = z5.sh is not sh0 and z5.sh is not None, z5.sl is not sl0 and z5.sl is not None
        # side +1: big picture UP (r 1.5 last confirmation a low), pullback after an r 0.5 high; side -1 mirrored
        for side in (1, -1):
            p = pb[side]
            ends = (side == 1 and new_low) or (side == -1 and new_high) or z15.dir != side or (p is not None and dates[p['start_i']] != dates[i])
            if p is not None and ends:
                pb[side] = p = None
            starts = (side == 1 and new_high) or (side == -1 and new_low)
            if starts and z15.dir == side:
                ext_t = int((z5.sh if side == 1 else z5.sl)[1])
                j0 = tix[ext_t]
                prev = z5.sl if side == 1 else z5.sh       # the swing before the high (low before H1 / high before L1)
                pb[side] = p = dict(start_i=j0, H1=(hi[j0] if side == 1 else lo[j0]), H1_sec=int(secs[j0]),
                                    Lp=(prev[0] if prev else np.nan), ext=None, stall=0)
                seg = lo[j0:i + 1] if side == 1 else hi[j0:i + 1]
                p['ext'] = float(seg.min() if side == 1 else seg.max())
                p['stall'] = 0
                continue
            if p is None:
                continue
            bar_ext = lo[i] if side == 1 else hi[i]
            if side * (p['ext'] - bar_ext) > 0:            # new pullback extreme
                p['ext'], p['stall'] = float(bar_ext), 0
                continue
            p['stall'] += 1
            if p['stall'] == STALL:
                P = int(secs[i]) + 60
                leg = side * (p['H1'] - p['Lp']) if p['Lp'] == p['Lp'] else np.nan
                depth = side * (p['H1'] - p['ext']) / leg if leg and leg > 0 else np.nan
                if P_FROM <= P <= P_TO and dates[i] == dates[p['start_i']] and depth == depth and depth >= MIN_DEPTH:
                    rows.append(dict(date=dates[i], side=side, P=P, H1=p['H1'], H1_sec=p['H1_sec'], Lp=p['Lp'], ext=p['ext'],
                                     depth=depth, close_P=cl[i], u_P=u, code=codes[i], big_leg_age_min=(t_start[i] - (z15.sl if side == 1 else z15.sh)[1]) / 60.0))
    return pd.DataFrame(rows)


def fingerprint(tk, e, big):
    """F1-F7 for one pause from the session's ticks (all with sec < P)."""
    s, side = e['side'], e['side']
    w = tk[(tk.sec >= e['H1_sec']) & (tk.sec < e['P'])]
    if len(w) < 20:
        return {}
    px = w.price.to_numpy()
    k = int(np.argmin(px)) if s == 1 else int(np.argmax(px))
    X = float(w.sec.iloc[k])
    d, pz = w[w.sec < X], w[w.sec >= X]
    out = dict(X_sec=X, low_px=float(px[k]))

    def dl(x):
        v = x['size'].sum()
        return float(s * (x['size'][x.side > 0].sum() - x['size'][x.side < 0].sum()) / v) if v > 0 else np.nan
    dd, dp = (X - e['H1_sec']), (e['P'] - X)
    out['F1_delta_descent'] = dl(d) if dd >= 60 else np.nan        # side-adjusted: + = aggressors WITH the big trend
    out['F2_delta_pause'] = dl(pz) if dp >= 60 else np.nan
    out['F3_delta_shift'] = out['F2_delta_pause'] - out['F1_delta_descent']
    out['F4_vol_ratio'] = float((pz['size'].sum() / dp) / (d['size'].sum() / dd)) if dd >= 60 and dp >= 60 and d['size'].sum() > 0 else np.nan
    near = (pz.price <= px[k] + TICK) if s == 1 else (pz.price >= px[k] - TICK)
    against = pz.side < 0 if s == 1 else pz.side > 0
    out['F5_against_at_extreme'] = float(pz['size'][near & against].sum() / pz['size'].sum()) if pz['size'].sum() > 0 else np.nan
    withv = pz['size'][(pz.side > 0) if s == 1 else (pz.side < 0)]
    out['F6_big_with'] = float(withv[withv >= big].sum() / withv.sum()) if withv.sum() > 0 and big == big else np.nan
    out['F7_pace'] = float((len(pz) / dp) / (len(d) / dd)) if dd >= 60 and dp >= 60 and len(d) else np.nan
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='d0', default='2023-03-07')
    ap.add_argument('--to', dest='d1', default='2025-05-16')
    ap.add_argument('--sigma', default='sigma_sealed.parquet')    # sigma_live.parquet (nightly; identical on the overlap) for dates after 2026-06-12
    ap.add_argument('--out', default=None)                    # 2026-11-30: the tell-flow forward log writes a fixed path nightly
    a = ap.parse_args()
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'h', 'l', 'c', 'code'])
    mn = mn[mn.date <= a.d1].sort_values(['date', 'sec'], kind='mergesort').reset_index(drop=True)
    opens = {d: store.session_open_utc_us(d) // 1_000_000 for d in mn.date.unique()}
    mn['t_start'] = mn.date.map(opens).astype(np.int64) + mn.sec.astype(np.int64)
    mn = mn.sort_values('t_start', kind='mergesort').reset_index(drop=True)
    sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', a.sigma), columns=['date', 'sec', 'sigma'])
    sig = mn[['date', 'sec']].merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)
    ev = find_pauses(mn, sig)
    ev = ev[(ev.date >= a.d0) & (ev.date <= a.d1)].reset_index(drop=True)
    p95 = {}
    feats = []
    sessions = sorted(mn[(mn.date >= a.d0) & (mn.date <= a.d1)].date.unique())
    by = {d: g for d, g in ev.groupby('date')}
    for d in sessions:
        tk = store.load_session(d)
        if tk is None:
            continue
        rth = tk[(tk.sec >= store.RTH_OPEN_S) & (tk.sec < store.RTH_CLOSE_S)]
        prior = [p95[x] for x in sorted(p95)[-20:]]
        big = float(np.median(prior)) if len(prior) >= 10 else np.nan
        if d in by:
            for idx, e in by[d].iterrows():
                f = fingerprint(tk, e, big)
                f['idx'] = idx
                feats.append(f)
        if len(rth):
            p95[d] = float(np.percentile(rth['size'], 95))
    F = pd.DataFrame(feats).set_index('idx')
    ev = ev.join(F)
    os.makedirs(OUT, exist_ok=True)
    p = a.out or os.path.join(OUT, f'events_{a.d0}_{a.d1}.parquet')
    store.atomic_write(p, lambda t: ev.to_parquet(t, index=False))
    print(len(ev), 'pauses ->', p)
    print(ev.groupby('side').agg(n=('P', 'size'), sessions=('date', 'nunique'), depth_med=('depth', 'median')).to_string())
    cols = [c for c in ev.columns if c.startswith('F')]
    print(ev[ev.side == 1][cols].describe().T[['count', '25%', '50%', '75%']].round(3).to_string())


if __name__ == '__main__':
    main()
