"""VX timing around ES swings, DESCRIPTIVE (user 2026-12-02: "does it take longer for VIX to register ... are we accounting for any delay
in confirmation or preconfirmation", and "the VIX we have has a 15 minute delay"). Follow-up to row 246 (NOT SHOWN, looks 778 / 779).

Reads NO NQ outcome and no ES price after a swing: only the front VX futures path around each ES swing (row 246's own S4_pb_med swings
from scripts/vix_tide/events.py, hr-022), on the screen window 2016-10-07..2022-12-31, news minutes excluded like the test.
Per swing (side s = +1 at a new 60-min ES high, -1 at a low; "confirming" VX moves AGAINST price: down at a high, up at a low):
  1. Response path: median s-signed VX change from T to T+k (k = -60..+60 min) relative to VX at T, in VX points and in units of the
     swing's own rolling 60-min VX change SD (dvx1_sd); confirming = negative.
  2. Late confirmation: among swings NOT confirmed at T (VX 60-min change >= 0 at a high / <= 0 at a low), the share whose VX moves the
     confirming way by T+5 / 15 / 30 / 60 (beyond 0.25 SD).
  3. VX first: minute of VX's own extreme in [T-60, T+60] (its low at an ES high) relative to T.
  4. The 15-minute delay: with the delayed feed the decision at T sees VX only to T-15; agreement of the confirmation status computed on
     [T-75, T-15] with the true one on [T-60, T], and how often a T+15 decision (delayed feed sees VX to T) matches the true T+15 status.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python -W ignore scripts/vix_tide/timing_descriptive.py"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import events as EV  # noqa: E402

OFFS = list(range(-60, 61, 5))
OUT = os.path.join(EV.DATA_ROOT, 'scratch', 'vix_tide', 'timing_descriptive_2016_2022.json')


def main():
    df = EV.build_short_features(end_date=EV.SCREEN_END)
    df = df[(df.td_str >= EV.SCREEN_START) & (df.td_str <= EV.SCREEN_END)].reset_index(drop=True)
    ts = df.ts_s.to_numpy(np.int64)
    vx = df.vx_front.to_numpy(float)
    fn = df.fn.to_numpy(object)
    pos = pd.Series(np.arange(len(df)), index=ts)
    ev = df[(df.swing_s4 != 0) & (~df.near_news_60m)].copy()
    out = {}
    for sess in ('RTH', 'GLX'):
        e = ev[ev.sess == sess]
        i0 = e.index.to_numpy()
        s = e.swing_s4.to_numpy(float)
        sd = e.dvx1_sd.to_numpy(float)
        path = np.full((len(e), len(OFFS)), np.nan)
        for j, k in enumerate(OFFS):
            pk = pos.reindex(ts[i0] + k * 60).to_numpy()
            ok = ~np.isnan(pk)
            pk_i = np.where(ok, pk, 0).astype(np.int64)
            same = ok & (fn[pk_i] == fn[i0])
            path[:, j] = np.where(same, s * (vx[pk_i] - vx[i0]), np.nan)     # s-signed: negative = confirming (fear falls at a high)
        zpath = path / np.where(sd > 0, sd, np.nan)[:, None]
        j0 = OFFS.index(0)
        jm60 = OFFS.index(-60)
        conf_t = -path[:, jm60]                    # s-signed VX change over [T-60, T] (path holds vx(T+k) - vx(T), so negate at k = -60); < 0 = confirmed
        nc = conf_t >= 0
        r = dict(n_swings=int(len(e)), nc_share_at_T=float(np.nanmean(nc[np.isfinite(conf_t)])))
        r['median_path_vx_pts'] = {str(k): float(np.nanmedian(path[:, j])) for j, k in enumerate(OFFS)}
        r['median_path_sd'] = {str(k): float(np.nanmedian(zpath[:, j])) for j, k in enumerate(OFFS)}
        late = {}
        for k in (5, 15, 30, 60):
            j = OFFS.index(k)
            m = nc & np.isfinite(zpath[:, j])
            late[str(k)] = float(np.mean(zpath[m, j] < -0.25)) if m.any() else None
        r['late_confirm_share_of_NC'] = late
        base = {}
        for k in (5, 15, 30, 60):
            j = OFFS.index(k)
            m = ~nc & np.isfinite(zpath[:, j])
            base[str(k)] = float(np.mean(zpath[m, j] < -0.25)) if m.any() else None
        r['further_confirm_share_of_confirmed'] = base
        # VX-first: minute of VX's extreme against price (its min of s-signed path) in [T-60, T+60]
        P = np.where(np.isfinite(path), path, np.inf)
        valid = np.isfinite(path).sum(axis=1) >= len(OFFS) - 2
        argm = np.array(OFFS)[np.argmin(P[valid], axis=1)]
        r['vx_extreme_minute_rel_T'] = dict(n=int(valid.sum()), p10=float(np.percentile(argm, 10)), p25=float(np.percentile(argm, 25)),
                                           median=float(np.median(argm)), p75=float(np.percentile(argm, 75)), p90=float(np.percentile(argm, 90)),
                                           share_before_T=float(np.mean(argm < 0)), share_at_or_after_T=float(np.mean(argm >= 0)))
        # 15-minute delayed feed: status on [T-75, T-15] vs the true [T-60, T]
        def status(a, b):
            pa = pos.reindex(ts[i0] + a * 60).to_numpy()
            pb = pos.reindex(ts[i0] + b * 60).to_numpy()
            ok = ~np.isnan(pa) & ~np.isnan(pb)
            ia = np.where(ok, pa, 0).astype(np.int64)
            ib = np.where(ok, pb, 0).astype(np.int64)
            ok &= (fn[ia] == fn[i0]) & (fn[ib] == fn[i0])
            return np.where(ok, s * (vx[ib] - vx[ia]) >= 0, np.nan)
        true_T = status(-60, 0)
        delayed_T = status(-75, -15)
        m = np.isfinite(true_T) & np.isfinite(delayed_T)
        true_15 = status(-45, 15)
        delayed_15 = status(-60, 0)
        m2 = np.isfinite(true_15) & np.isfinite(delayed_15)
        r['delay15'] = dict(agree_at_T=float(np.mean(true_T[m] == delayed_T[m])), n=int(m.sum()),
                            agree_at_T_plus_15=float(np.mean(true_15[m2] == delayed_15[m2])), n15=int(m2.sum()))
        out[sess] = r
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, 'w'), indent=1)
    for sess, r in out.items():
        print(f"== {sess}: {r['n_swings']} swings, not confirmed at T {r['nc_share_at_T']:.1%}")
        print('  median s-signed VX path (SD units; negative = confirming):',
              {k: round(v, 2) for k, v in r['median_path_sd'].items() if int(k) % 15 == 0})
        print('  late confirmation (share of NC that confirm by T+k):', {k: round(v, 3) for k, v in r['late_confirm_share_of_NC'].items()})
        print('  further confirmation among confirmed (baseline):', {k: round(v, 3) for k, v in r['further_confirm_share_of_confirmed'].items()})
        print('  VX extreme vs T (minutes):', {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r['vx_extreme_minute_rel_T'].items()})
        print('  15-min delayed feed agreement:', r['delay15'])
    print('->', OUT)


if __name__ == '__main__':
    main()
