"""Is the T5A 2-hour SIZE forecast tighter when the market is most active and liquid? (user 2026-12-03: 'those things tend to come through
fruition when the market is most active and liquid'; 'I'm not saying pick direction'). Prereg docs/SIZE_ACCURACY_LIQUIDITY_PREREG_20261203.md,
family size_accuracy_liquidity_20261203. No direction anywhere: only how close the forecast range came to the realized range.
Data: the walk-forward out-of-sample forecasts scratch/stat_model/v3/t5a_preds_<ROOT>.parquet (each yearly fold predicted by a model trained only
on windows that ended before the fold; y = log next-120-min range / ADR20, pred_model the forecast in the same units), events_<ROOT> for the
decision time, stitched_1m_<ROOT> for volume. Sealed year 2025-05-17..2026-06-14 dropped before anything else (asserted).
Error e = y - pred_model (log; e = 0.1 means the realized range was ~10.5% above the forecast); accuracy = mean |e| (lower = tighter).
Tests (ONE look, Holm m = 2, one-sided alpha 0.05, NQ primary):
  T1 clock: RTH forecasts made 10:00-11:59 ET vs the rest of RTH (09:30-09:59, 12:00-15:59). Per session day with both: d = mean|e| rest -
     mean|e| window; stationary bootstrap p(mean d > 0).
  T2 liquidity: RTH forecasts by the volume of the 30 one-minute bars before the decision, terciles among RTH forecasts per calendar year;
     per day with both: d = mean|e| quiet third - mean|e| busy third; same bootstrap.
  PASS per test: Holm p <= 0.05 AND the window / busy third at least 5% tighter (relative mean|e|) AND ES the same sign (reported p).
Usage: --counts (outcome-blind: forecasts per bucket, no realized range read) | --selftest | --run --user-go '<words>'"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import validate as V  # noqa: E402

FAMILY = 'size_accuracy_liquidity_20261203'
PREREG = 'docs/SIZE_ACCURACY_LIQUIDITY_PREREG_20261203.md'
SM = os.path.join(ROOT, 'scratch', 'stat_model')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'size_accuracy_liquidity.json')
SEALED = (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14'))
ET = 'America/New_York'
W0, W1 = 600, 720                 # 10:00-11:59 ET (minutes of the clock day)
RTH0, RTH1 = 570, 960
VOL_MIN = 30
MIN_REL = 0.05                    # practical floor: at least 5% tighter
SEED = 267_001


def frame(root, with_outcome):
    P = pd.read_parquet(os.path.join(SM, 'v3', f't5a_preds_{root}.parquet'),
                        columns=['eid', 'trade_date', 'session', 'pred_model', 'fold'] + (['y'] if with_outcome else []))
    P['trade_date'] = pd.to_datetime(P['trade_date'])
    P = P[~((P.trade_date >= SEALED[0]) & (P.trade_date <= SEALED[1]))].copy()
    assert not ((P.trade_date >= SEALED[0]) & (P.trade_date <= SEALED[1])).any()
    E = pd.read_parquet(os.path.join(SM, f'events_{root}.parquet'), columns=['decision_ts'])
    P['decision_ts'] = E['decision_ts'].reindex(P.eid).to_numpy()
    P = P[P.decision_ts.notna() & np.isfinite(P.pred_model)].copy()
    t = pd.DatetimeIndex(P.decision_ts).tz_convert(ET)
    P['clock'] = t.hour * 60 + t.minute
    P['rth'] = (P.clock >= RTH0) & (P.clock < RTH1)
    P['win'] = (P.clock >= W0) & (P.clock < W1)
    P['vol30'] = vol30(root, P.decision_ts)
    P['year'] = P.trade_date.dt.year
    # Terciles of the prior-30-min volume among RTH forecasts of the same calendar year (an all-hours split was 98-99% RTH in its busy third,
    # i.e. RTH vs Globex, not liquidity: changed after the outcome-blind counts, before any look)
    P['vterc'] = np.nan
    r = P.rth
    P.loc[r, 'vterc'] = P[r].groupby('year')['vol30'].transform(lambda v: pd.qcut(v.rank(method='first'), 3, labels=False)).astype(float)
    return P.reset_index(drop=True)


def vol30(root, dts):
    """Volume of the 30 one-minute bars STARTING in [decision - 31 min, decision - 1 min] (decision_ts = bar start + 60 s; cv-118)."""
    B = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['volume', 'ts_utc'])
    ts = pd.DatetimeIndex(B['ts_utc'] if 'ts_utc' in B.columns else B.index)
    ts = ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')
    v = np.r_[0.0, np.cumsum(B['volume'].to_numpy(float))]
    ns = ts.as_unit('ns').asi8
    d = pd.DatetimeIndex(dts).tz_convert('UTC').as_unit('ns').asi8
    hi = np.searchsorted(ns, d - 60 * 10**9, 'right')          # bars starting <= decision - 1 min
    lo = np.searchsorted(ns, d - (VOL_MIN + 1) * 60 * 10**9, 'left')
    return v[hi] - v[lo]


def day_diff(P, a_mask, b_mask, err):
    """Per day with both groups: mean err in A minus mean err in B."""
    D = pd.DataFrame({'d': P.trade_date, 'a': err.where(a_mask), 'b': err.where(b_mask)})
    g = D.groupby('d').agg(a=('a', 'mean'), b=('b', 'mean')).dropna()
    return (g['a'] - g['b']).to_numpy(float), len(g)


def test(P, kind):
    e = (P.y - P.pred_model); a = e.abs()
    if kind == 'T1':
        R = P[P.rth]; aa = a[P.rth]
        hi_m, lo_m = ~R.win, R.win                                # 'rest' minus 'window'
        x, ndays = day_diff(R, hi_m, lo_m, aa)
        mae_w, mae_r = float(aa[R.win].mean()), float(aa[~R.win].mean())
        rel = 1 - mae_w / mae_r
        extra = dict(mae_window=mae_w, mae_rest=mae_r, n_window=int(R.win.sum()), n_rest=int((~R.win).sum()))
    else:
        ok = P.vterc.notna()
        x, ndays = day_diff(P[ok], P.vterc[ok] == 0, P.vterc[ok] == 2, a[ok])
        mae_b, mae_q = float(a[P.vterc == 2].mean()), float(a[P.vterc == 0].mean())
        rel = 1 - mae_b / mae_q
        extra = dict(mae_busy=mae_b, mae_quiet=mae_q, n_busy=int((P.vterc == 2).sum()), n_quiet=int((P.vterc == 0).sum()))
    p = V.stationary_boot_p(x, reps=5000, seed=SEED) if len(x) > 30 else float('nan')
    return dict(days=ndays, mean_day_diff=float(np.mean(x)), p=p, rel_tighter=float(rel), **extra)


def describe(P):
    e = P.y - P.pred_model
    def blk(m):
        s = e[m]
        return dict(n=int(m.sum()), mae=float(s.abs().mean()), bias=float(s.mean()), share_realized_ge_forecast=float((s >= 0).mean())) if m.sum() else None
    halfhours = {f'{h // 60:02d}:{h % 60:02d}': blk(P.rth & (P.clock >= h) & (P.clock < h + 30)) for h in range(RTH0, RTH1, 30)}
    globex = {}
    for a0, a1, lab in ((1080, 1200, '18-20'), (1200, 1320, '20-22'), (1320, 1440, '22-24'), (0, 120, '00-02'), (120, 240, '02-04'), (240, 360, '04-06'),
                        (360, 480, '06-08'), (480, 570, '08-09:30')):
        globex[lab] = blk(~P.rth & (P.clock >= a0) & (P.clock < a1))
    terc = {str(k): blk(P.vterc == k) for k in (0, 1, 2)}
    years_t1 = {}
    for y, g in P[P.rth].groupby('year'):
        ag = (g.y - g.pred_model).abs()
        years_t1[str(y)] = float(1 - ag[g.win].mean() / ag[~g.win].mean())
    return dict(rth_half_hours=halfhours, globex_blocks=globex, volume_terciles=terc, t1_rel_tighter_by_year=years_t1)


def log_look(go, code):
    lk = dict(family=FAMILY, dataWindow='2019-12-16..2026-11-30 minus sealed 2025-05-17..2026-06-14, T5A walk-forward forecasts NQ + ES', kind='EXPLORE',
              tests=2, label='T5A size forecast tighter at 10:00-12:00 / in the busiest volume third? (no direction)', script='scripts/edge_plan/size_accuracy_liquidity.py',
              prereg=PREREG, claimSlug=FAMILY, notes={'user_go': go, 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run(go):
    import hashlib
    if os.path.exists(OUT):
        sys.exit(f'already run ({OUT})')
    if not go:
        sys.exit("needs --user-go with the user's words")
    code = {p: hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16] for p in ('scripts/edge_plan/size_accuracy_liquidity.py', PREREG)}
    look = log_look(go, code)
    res = dict(look_id=look, code_sha256_16=code)
    for root in ('NQ', 'ES'):
        P = frame(root, True)
        P = P[np.isfinite(P.y)].reset_index(drop=True)
        res[root] = dict(events=len(P), days=int(P.trade_date.nunique()), T1=test(P, 'T1'), T2=test(P, 'T2'), describe=describe(P))
    ps = [res['NQ']['T1']['p'], res['NQ']['T2']['p']]
    ph = V.holm(ps)
    for k, t in enumerate(('T1', 'T2')):
        nq, es = res['NQ'][t], res['ES'][t]
        nq['p_holm'] = float(ph[k])
        nq['PASS'] = bool(nq['p_holm'] <= 0.05 and nq['rel_tighter'] >= MIN_REL and es['mean_day_diff'] > 0)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, 'w'), indent=1, default=str)
    print(json.dumps({r: {t: res[r][t] for t in ('T1', 'T2')} for r in ('NQ', 'ES')}, indent=1, default=str))


def counts():
    out = {}
    for root in ('NQ', 'ES'):
        P = frame(root, False)
        out[root] = dict(forecasts=len(P), days=int(P.trade_date.nunique()), rth=int(P.rth.sum()), window_10_12=int(P.win.sum()),
                         rth_rest=int((P.rth & ~P.win).sum()), days_with_window_and_rest=int(P[P.rth].groupby('trade_date').win.agg(lambda w: w.any() and (~w).any()).sum()),
                         tercile_n={str(k): int((P.vterc == k).sum()) for k in (0, 1, 2)},
                         busy_third_in_window_share=float(P[P.vterc == 2].win.mean()), quiet_third_in_window_share=float(P[P.vterc == 0].win.mean()),
                         busy_third_by_halfhour={f'{h // 60:02d}:{h % 60:02d}': int(((P.vterc == 2) & (P.clock >= h) & (P.clock < h + 30)).sum()) for h in range(RTH0, RTH1, 30)},
                         days_with_busy_and_quiet=int(P[P.vterc.notna()].groupby('trade_date').vterc.agg(lambda v: (v == 0).any() and (v == 2).any()).sum()),
                         years=sorted(P.year.unique().tolist()))
    print(json.dumps(out, indent=1))


def selftest(reps=200):
    """Synthetic days with the real shape (~1,450 days, ~3 window + ~5 rest RTH forecasts, ~12 all-hours): |e| drawn with a planted
    tightening in the window / busy third; checks power, the false-pass rate at zero, and the sign convention."""
    rng = np.random.default_rng(11)
    res = []

    def fake(delta, ndays=1450):
        rows = []
        for d in range(ndays):
            day_s = 0.45 * np.exp(rng.normal(0, 0.25))                 # day-level error scale (some days are harder)
            for k in range(12):
                clock = int(rng.choice([rng.integers(570, 600), rng.integers(600, 720), rng.integers(720, 960), rng.integers(1080, 1440), rng.integers(0, 570)],
                                       p=[0.08, 0.25, 0.30, 0.17, 0.20]))
                win = 600 <= clock < 720
                vt = int(rng.integers(0, 3)) if 570 <= clock < 960 else -1
                s = day_s * (1 - delta * (win or vt == 2))
                rows.append((pd.Timestamp('2020-01-01') + pd.Timedelta(days=d), clock, 570 <= clock < 960, win, vt, rng.standard_t(5) / np.sqrt(5 / 3) * s))
        P = pd.DataFrame(rows, columns=['trade_date', 'clock', 'rth', 'win', 'vterc', 'y'])
        P['pred_model'] = 0.0
        return P

    P = fake(0.10)
    t1, t2 = test(P, 'T1'), test(P, 'T2')
    res.append(('sign: a planted 10% tightening gives positive day differences and rel ~0.10', t1['mean_day_diff'] > 0 and 0.05 < t1['rel_tighter'] < 0.15 and t2['mean_day_diff'] > 0,
                [round(t1['rel_tighter'], 3), round(t2['rel_tighter'], 3)]))
    power = {}
    for delta in (0.10, 0.06, 0.03, 0.0):
        ok1 = ok2 = 0
        for s in range(reps if delta in (0.0, 0.06) else reps // 2):
            P = fake(delta, ndays=600)                                    # 600 days (faster); full data has ~1,450 per root
            a, b = test(P, 'T1'), test(P, 'T2')
            ph = V.holm([a['p'], b['p']])
            ok1 += int(ph[0] <= 0.05 and a['rel_tighter'] >= MIN_REL); ok2 += int(ph[1] <= 0.05 and b['rel_tighter'] >= MIN_REL)
        n = reps if delta in (0.0, 0.06) else reps // 2
        power[delta] = {'T1': ok1 / n, 'T2': ok2 / n}
    res.append(('false pass at zero <= 0.08 per test (600-day synthetic)', power[0.0]['T1'] <= 0.08 and power[0.0]['T2'] <= 0.08, power))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--counts', action='store_true'); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--run', action='store_true'); ap.add_argument('--user-go', default=None)
    A = ap.parse_args()
    if A.selftest:
        sys.exit(0 if selftest() else 1)
    if A.counts:
        counts(); sys.exit(0)
    if A.run:
        run(A.user_go); sys.exit(0)
    ap.error('give --counts, --selftest or --run')
