"""Grind-up events (docs/GRIND_UP_PREREG_20261130.md section 3). OUTCOME-BLIND: nothing after the decision time T is read;
prints counts only.
Every r = 0.5 zigzag swing confirmation (features_dir.Zigzag, the direction models' C10 swings, hr-022) walked once over ALL
minute bars (cv-098), reset on a contract change. For a confirmed LOW: strict higher low iff the close-based swing is above
the previous confirmed low AND its bar's wick (1-minute low) is above the previous low bar's wick; k = consecutive strict
higher lows (0 after a non-higher low). Mirror for highs (k_dn = consecutive strict lower highs). QUIET = sigma at the
confirming bar below the median of sigma at the same clock minute over the prior 20 sessions. HTF = the r = 1.5 zigzag's
last confirmed low above its previous one (lows) / last high below its previous one (highs), as of T.
Usage: scratch/.venv/bin/python scripts/grind_up/build_events.py [--to 2026-06-14] -> scratch/grind_up/events.parquet"""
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

OUT = os.path.join(ROOT, 'scratch', 'grind_up')
T_FROM, T_TO = store.RTH_OPEN_S + 1800, store.RTH_OPEN_S + 5.5 * 3600     # 10:00 .. 15:00 ET (msm sec)


def quiet_table(mn, sig):
    """sigma at each RTH minute vs the median of sigma at the same minute over the prior 20 sessions (causal)."""
    x = pd.DataFrame({'date': mn.date.values, 'sec': mn.sec.values, 'sigma': sig})
    x = x[(x.sec >= store.RTH_OPEN_S) & (x.sec < store.RTH_CLOSE_S)]
    pv = x.pivot_table(index='date', columns='sec', values='sigma').sort_index()
    med = pv.rolling(20, min_periods=20).median().shift(1)
    q = (pv < med).where(med.notna())
    return q.stack(future_stack=True).rename('quiet').reset_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--to', default='2026-06-14')
    a = ap.parse_args()
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'h', 'l', 'c', 'code'])
    mn = mn[mn.date <= a.to].sort_values(['date', 'sec'], kind='mergesort').reset_index(drop=True)
    opens = {d: store.session_open_utc_us(d) // 1_000_000 for d in mn.date.unique()}
    mn['t_start'] = mn.date.map(opens).astype(np.int64) + mn.sec.astype(np.int64)
    mn = mn.sort_values('t_start', kind='mergesort').reset_index(drop=True)
    sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_sealed.parquet'), columns=['date', 'sec', 'sigma'])
    sig = mn[['date', 'sec']].merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)
    dates, secs, cl, hi, lo, codes = (mn.date.to_numpy(object), mn.sec.to_numpy(np.int64), mn.c.to_numpy(float),
                                      mn.h.to_numpy(float), mn.l.to_numpy(float), mn.code.to_numpy(object))
    t_start = mn.t_start.to_numpy(np.int64)
    tix = {int(t): k for k, t in enumerate(t_start)}
    z5, z15 = Zigzag(0.5), Zigzag(1.5)
    k_up = k_dn = 0
    rows = []
    last_code, last_u = None, np.nan
    for i in range(len(cl)):
        if codes[i] != last_code:
            z5.reset(); z15.reset()
            k_up = k_dn = 0
            last_code = codes[i]
        u = sig[i] * math.sqrt(60.0) * cl[i] if sig[i] == sig[i] else last_u
        last_u = u
        if u != u:
            continue
        sl0, sh0 = z5.sl, z5.sh
        z5.update(cl[i], 0.5 * u, int(t_start[i]))
        z15.update(cl[i], 1.5 * u, int(t_start[i]))
        T = int(secs[i]) + 60
        for side, new, prev in ((1, z5.sl, z5.psl), (-1, z5.sh, z5.psh)):
            if new is (sl0 if side == 1 else sh0) or new is None:
                continue                                 # no new confirmation of this kind on this bar
            strict = False
            if prev is not None:
                wn = lo[tix[int(new[1])]] if side == 1 else hi[tix[int(new[1])]]
                wp = lo[tix[int(prev[1])]] if side == 1 else hi[tix[int(prev[1])]]
                strict = bool(side * (new[0] - prev[0]) > 0 and side * (wn - wp) > 0)
            if side == 1:
                k_up = k_up + 1 if strict else 0
                k = k_up
                htf = bool(z15.sl and z15.psl and z15.sl[0] > z15.psl[0])
                H = z5.sh[0] if z5.sh else np.nan        # the swing high between the two lows
            else:
                k_dn = k_dn + 1 if strict else 0
                k = k_dn
                htf = bool(z15.sh and z15.psh and z15.sh[0] < z15.psh[0])
                H = z5.sl[0] if z5.sl else np.nan
            depth = (abs(H - new[0]) / abs(H - prev[0])) if prev is not None and H == H and H != prev[0] else np.nan
            rows.append(dict(date=dates[i], T=T, side=side, swing=new[0], prev=prev[0] if prev else np.nan, strict=strict, k=k,
                             htf=htf, depth=depth, px_T=cl[i], u_T=u, code=codes[i]))
    ev = pd.DataFrame(rows)
    ev = ev[(ev['T'] >= T_FROM) & (ev['T'] <= T_TO)].reset_index(drop=True)
    q = quiet_table(mn, sig)
    q['T'] = q.sec + 60
    ev = ev.merge(q[['date', 'T', 'quiet']], on=['date', 'T'], how='left')
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, 'events.parquet')
    store.atomic_write(p, lambda t: ev.to_parquet(t, index=False))
    ev['era'] = np.where(ev.date <= '2025-05-16', 'explore', 'sealed')
    ev['grind'] = (ev.k >= 2) & (ev.quiet == True)  # noqa: E712
    print(len(ev), 'confirmations 10:00-15:00 ->', p)
    print(ev.groupby(['era', 'side']).agg(n=('k', 'size'), sessions=('date', 'nunique'), strict=('strict', 'mean'), k_ge2=('k', lambda x: (x >= 2).mean()),
                                          quiet=('quiet', 'mean'), grind=('grind', 'sum'), htf=('htf', 'mean')).round(3).to_string())


if __name__ == '__main__':
    main()
