#!/usr/bin/env python3
"""Row 585 (docs/TREND_SEAT_BREAK_STRENGTH_PREREG_20261215.md, section 'Row 585'): the trend seat WAITS at a check where the push toward the trade is weak
(bottom causal third of row 584's push), and the next half-hour check decides again. Baseline = the seat (row 505 stage 2: 0.25 x RTH ADR20 stop, 2 stop-outs).
Stages: selftest | run."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import noise_band_stop as NS  # noqa: E402
import trend_seat_break_strength as BS  # noqa: E402
import validate as QV  # noqa: E402

ROOT = NB.ROOT; FAMILY = CLAIM = 'trend_seat_wait_for_push_20261215'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'trend_seat_wait_for_push'); SAVED = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_stop', 'trades_NQ_s025_cap2.parquet')
SHARE, CAP = 0.25, 2


def push_at(C, O0, d, k, side, a):
    ref = C[d, k - BS.WIN - 1] if k - BS.WIN - 1 >= 0 else O0[d]
    return side * (C[d, k - 1] - ref) / a


def day_cuts(T, push, days):
    """For each session: the 1/3 quantile of baseline pushes on EARLIER days (>= MIN_PRIOR of them), else NaN."""
    s = pd.DataFrame(dict(day=pd.DatetimeIndex(T.day), p=push)).sort_values('day'); out = {}
    for d in days:
        prior = s.p[s.day < d].to_numpy(); out[d] = float(np.quantile(prior, 1 / 3)) if len(prior) >= BS.MIN_PRIOR else np.nan
    return out


def daily_usd(T, days, sp):
    return (T.pts * 2.0 - sp["cost"]).groupby(T.day).sum().reindex(days).fillna(0.0)


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    g = NB.load('NQ'); F = NB.features(g); sp = NB.spec('NQ'); adr = NB.adr20(g, F); idx = np.flatnonzero(F['ok'] & np.isfinite(adr)); days = g['days'][idx]
    T0 = NS.trades(g, F, idx, SHARE, adr, CAP); S = pd.read_parquet(SAVED)
    gate = len(T0) == len(S) and np.allclose(T0.pts.to_numpy(), S.pts.to_numpy()) and (T0.entry_min.to_numpy() == S.entry_min.to_numpy()).all(); assert gate, 'baseline does not match the saved seat trades: nothing read'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09..2025-05-16 NQ 1-minute bars; nothing later', kind='EXPLORE', tests=1, script='scripts/edge_plan/trend_seat_wait_for_push.py',
                            prereg='docs/TREND_SEAT_BREAK_STRENGTH_PREREG_20261215.md', claimSlug=CLAIM, ref='trend seat wait for push 20261215',
                            label='Row 585: trend seat waits at a weak-push check (next check re-decides) vs the seat; 1 counted paired daily test'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    C = pd.DataFrame(g['close']).ffill(axis=1).to_numpy(); O0 = g['open'][:, 0]; di = pd.Series(np.arange(len(g['days'])), index=g['days'])
    p0 = np.array([push_at(C, O0, int(di[pd.Timestamp(r.day)]), r.entry_min - NB.M0, r.side, adr[int(di[pd.Timestamp(r.day)])]) for r in T0.itertuples()])
    cuts = day_cuts(T0, p0, g['days']); waits = []

    def busy(d, k, side):
        c = cuts[g['days'][d]]; return bool(np.isfinite(c) and push_at(C, O0, d, k, side, adr[d]) < c)
    T1 = NS.trades(g, F, idx, SHARE, adr, CAP, busy=busy, skipped=waits)
    x0, x1 = daily_usd(T0, days, sp), daily_usd(T1, days, sp); dx = (x1 - x0).to_numpy(); h = np.asarray(pd.DatetimeIndex(days) < pd.Timestamp(NB.HALF)); t = QV.hac_mean_test(dx)
    wd = pd.DataFrame(waits, columns=['d', 'k', 'want', 'held']); wd['day'] = g['days'][wd.d.to_numpy()]
    later = T1.merge(wd.groupby('day').k.min().rename('wk').reset_index(), on='day'); later = later[(later.entry_min - NB.M0) > later.wk]

    def book(x, T):
        eq = x.cumsum(); return dict(usd_session=round(float(x.mean()), 2), total=round(float(x.sum()), 0), max_drawdown=round(float((eq.cummax().clip(lower=0) - eq).max()), 0), worst_day=round(float(x.min()), 0), trades=int(len(T)),
                                     hit=round(float((T.pts > 0).mean()), 3))
    res = dict(look=int(open(mk).read().strip()), gate=bool(gate), seat=book(x0, T0), wait=book(x1, T1), diff_mean=round(float(dx.mean()), 2), t=t['t'], p_one=t['p_one'],
               halves=[round(float(dx[h].mean()), 2), round(float(dx[~h].mean()), 2)], days_changed=int((np.abs(dx) > 1e-9).sum()), waits=int(len(wd)), wait_sessions=int(wd.day.nunique()),
               sessions_with_later_entry=int(later.day.nunique()))
    res['verdict'] = 'PASS' if (res['p_one'] <= 0.10 and min(res['halves']) > 0) else 'LEAN' if (res['p_one'] <= 0.20 and min(res['halves']) > 0) else 'NOT SHOWN'
    import zn_auction_concession as ZC
    v9, vx, vn = ZC.iv_close('VIX9D'), ZC.iv_close('VIX'), ZC.iv_close('VXN'); res['context'] = {}
    for nm, f in (('vix9d_over_vix_high', ZC.prior_flag((v9 / vx).dropna(), days, 60)), ('vxn_over_vix_high', ZC.prior_flag((vn / vx).dropna(), days, 60))):
        for val in (1.0, 0.0):
            m = f == val; res['context'][f'{nm}={int(val)}'] = dict(days=int(m.sum()), diff=round(float(dx[m].mean()), 2))
    rv = pd.Series(np.nansum(g['volume'][:, :30], axis=1), index=g['days']); rvr = (rv / rv.rolling(20, min_periods=20).mean().shift(1)).reindex(days).to_numpy(); med = np.nanmedian(rvr)
    res['context']['open_30min_relvol_above_median'] = dict(days=int((rvr > med).sum()), diff=round(float(dx[rvr > med].mean()), 2)); res['context']['open_30min_relvol_below'] = dict(days=int((rvr <= med).sum()), diff=round(float(dx[rvr <= med].mean()), 2))
    res['by_year'] = {int(y): round(float(v), 2) for y, v in pd.Series(dx, index=days).groupby(pd.DatetimeIndex(days).year).mean().items()}
    T1.to_parquet(os.path.join(OUT, 'trades_wait.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    C = np.arange(100.0)[None, :].repeat(2, 0); O0 = np.array([0.0, 0.0])
    assert abs(push_at(C, O0, 0, 30, 1, 10.0) - 2.9) < 1e-12 and abs(push_at(C, O0, 0, 60, -1, 10.0) + 3.0) < 1e-12
    T = pd.DataFrame(dict(day=pd.to_datetime(['2020-01-01'] * 200 + ['2020-01-02'] * 10))); p = np.r_[np.arange(200.0), np.zeros(10)]
    BS.MIN_PRIOR, keep = 150, BS.MIN_PRIOR; c = day_cuts(T, p, pd.to_datetime(['2020-01-01', '2020-01-02']))
    assert np.isnan(c[pd.Timestamp('2020-01-01')]) and abs(c[pd.Timestamp('2020-01-02')] - np.quantile(np.arange(200.0), 1 / 3)) < 1e-9
    print('selftest 2/2 OK')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
