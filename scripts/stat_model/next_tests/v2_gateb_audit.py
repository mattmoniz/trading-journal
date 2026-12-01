"""v2 ES Gate B audit (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md section 7 L; register row 228). Post hoc on the SPENT v2 ES skill
trades (look 665), logged tests = 0 before anything is read.
Why: v2's Gate B compared each fired trade with random events from the same calendar month x ET hour x side. That pool includes events
EARLIER in the month whose outcomes are part of the multi-day path the inputs look back over, so a score that fades multi-day moves
"beats random" with zero edge (Opus critique MF1; reproduced by Claude on a random walk: +0.019..+0.029 R vs ~0 with a forward pool).
Re-scored here with the FORWARD pool of section 7 A: per trade, mean STRESS net R of all events with the same ET hour and side whose
decision is more than 120 min after the trade's and within the next 63 sessions (if < 50 events, add events more than 61 sessions before).
Reported: month-pool gain (parity with look 665's +0.033), forward-pool gain and one-sided 5-day-block p, far-pool gain.
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/v2_gateb_audit.py [--selftest]"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402

V3_PREREG = 'docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md'
GAP_MIN, AHEAD, BEHIND, MIN_N = 120, 63, 61, 50


def forward_pool(T, S):
    """T: trades (decision_ts UTC, side). S: pool events (decision_ts UTC, side, R, trade_date). Returns (forward, far) pool means per trade."""
    dates = np.sort(S.trade_date.unique())
    sidx = {d: i for i, d in enumerate(dates)}
    S = S.assign(hr=S.decision_ts.dt.tz_convert('America/New_York').dt.hour, k=S.trade_date.map(sidx)).sort_values('decision_ts')
    grp = {key: (g.decision_ts.to_numpy(), g.k.to_numpy(), np.concatenate([[0.0], np.cumsum(g.R.to_numpy())])) for key, g in S.groupby(['hr', 'side'])}
    tdt = pd.to_datetime(T.decision_ts, utc=True)
    thr = tdt.dt.tz_convert('America/New_York').dt.hour.to_numpy()
    tk = np.searchsorted(dates, T.trade_date.to_numpy())
    fwd, far = np.full(len(T), np.nan), np.full(len(T), np.nan)
    for j, (t, h, sd, k) in enumerate(zip(tdt.to_numpy(), thr, T.side.to_numpy(), tk)):
        if (h, sd) not in grp:
            continue
        ts, kk, cs = grp[(h, sd)]
        a = np.searchsorted(ts, t + np.timedelta64(GAP_MIN, 'm'), side='right')
        b = a + np.searchsorted(kk[a:], k + AHEAD, side='right')
        tot, n = cs[b] - cs[a], b - a
        if n < MIN_N:
            e = np.searchsorted(kk, k - BEHIND, side='left')               # events more than 61 sessions before
            tot, n = tot + cs[e], n + e
        fwd[j] = tot / n if n else np.nan
        lo, hi = np.searchsorted(kk, k - BEHIND, side='left'), np.searchsorted(kk, k + BEHIND, side='right')
        nfar = lo + (len(kk) - hi)
        far[j] = (cs[lo] + (cs[-1] - cs[hi])) / nfar if nfar else np.nan
    return fwd, far


def selftest():
    """Random walk, zero edge: a fader must show ~0 gain vs the forward pool."""
    rng = np.random.default_rng(3)
    S_, M = 900, 1380
    p = np.cumsum(rng.normal(size=S_ * M))
    idx = np.arange(20 * M, S_ * M - 121, 30)
    fwd = (p[idx + 120] - p[idx]) / 30.0
    hi = pd.Series(p).rolling(20 * M).max().to_numpy()[idx]; lo = pd.Series(p).rolling(20 * M).min().to_numpy()[idx]
    score = -((p[idx] - lo) / (hi - lo) - 0.5)
    t0 = pd.Timestamp('2010-01-04 23:00', tz='UTC')
    dts = t0 + pd.to_timedelta(idx, unit='m')
    td = pd.to_datetime((idx // M), unit='D', origin='2010-01-05')
    S = pd.concat([pd.DataFrame(dict(decision_ts=dts, side=s, R=s * fwd, trade_date=td)) for s in (1, -1)], ignore_index=True)
    fire = np.abs(score) >= np.quantile(np.abs(score), 0.85)
    T = pd.DataFrame(dict(decision_ts=dts[fire], side=np.sign(score[fire]).astype(int), trade_date=td[fire]))
    T['R'] = T.side * fwd[fire]
    f, _ = forward_pool(T, S)
    g = np.nanmean(T.R - f)
    print('selftest: fader mean R %.4f, gain vs forward pool %.4f' % (T.R.mean(), g))
    assert abs(g - T.R.mean()) < 0.01, 'forward pool not ~neutral on a random walk'


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--selftest', action='store_true'); a = ap.parse_args()
    if a.selftest:
        return selftest()
    import train_v2 as V
    C.log_look('V2AUDIT', 'v2 ES Gate B re-scored with the forward random pool (v3 prereg 7 L / Opus MF1), post hoc on spent look-665 trades',
               '2019-12-14..2026-11-30 ES Globex', tests=0, extra=dict(family='stat_edge_model_v3_20261201', prereg=V3_PREREG))
    ev, F = V.load('ES')
    L = V.load_labels('ES', ev, V.adr_cost(ev), V.POINT_USD['ES'])
    S = L[L.band == 'STRESS'][['decision_ts', 'side', 'R', 'trade_date']].copy()
    S['decision_ts'] = pd.to_datetime(S.decision_ts, utc=True)
    T = pd.read_parquet(os.path.join(C.SM, 'v2_trades_ES_skill.parquet'))
    fwd, far = forward_pool(T, S)
    T = T.assign(R_random_fwd=fwd, R_random_far=far)
    res = dict(trades=len(T), mean_R_stress=float(T.R_STRESS.mean()),
               gain_month_pool=float((T.R_STRESS - T.R_random_hour).mean()), p_month_pool=V.block_p(T, 'R_STRESS', 'R_random_hour'),
               gain_forward_pool=float(np.nanmean(T.R_STRESS - T.R_random_fwd)), p_forward_pool=V.block_p(T, 'R_STRESS', 'R_random_fwd'),
               gain_far_pool=float(np.nanmean(T.R_STRESS - T.R_random_far)), p_far_pool=V.block_p(T, 'R_STRESS', 'R_random_far'),
               pool_mean_month=float(T.R_random_hour.mean()), pool_mean_forward=float(np.nanmean(fwd)), pool_mean_far=float(np.nanmean(far)),
               halves_forward=C.halves_cal(T.assign(d=T.R_STRESS - T.R_random_fwd), 'd', '2023-01-01'))
    json.dump(res, open(os.path.join(C.OUT, 'v2_gateb_audit_ES.json'), 'w'), indent=1, default=float)
    print(json.dumps(res, default=float, indent=1))


if __name__ == '__main__':
    main()
