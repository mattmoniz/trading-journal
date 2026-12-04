"""VIX futures as a lead for NQ on 10 years (register row 287, FROZEN prereg docs/VX_LEAD_10Y_PREREG_20261204.md, family / claim
vx_lead_10y_20261204). User 2026-12-04: "Feel free to look at VIX tick data as well", "7x normal volume isnt a signal? Compared second for
second?", "Ok continue with it too". Row 158 asked the flow question on 5 months (the 10-year files arrived 11-30); this is 2016-2025.
  V1  row 158's frozen primary recipe at lag 0: F15 = (ask vol - bid vol) / (ask + bid) of the VX front over the last 15 minutes -> NQ
      forward 30-minute return (in ADR20), OLS with controls (NQ past 15 min, VX price change 15 min), decision points every 15 minutes.
  V2  VX volume surge: 5-minute VX volume vs its same-clock median at or above the 99th percentile of the prior 20 sessions (60-minute
      refractory) -> ride NQ in the direction of its own last 15 minutes (row 284's ride). > 0 = the surge marks continuation, < 0 = a turn.
      Control: an NQ volume surge of the same rank with NO VX surge.
  D   descriptive: who moves first, in 5-second steps, on every 10th RTH session (VX ticks straight from the .scid files).
Stages: selftest | count (no outcome) | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vx_lead.py <stage>"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE, os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'vacuum_sim')):
    sys.path.insert(0, p)
import validate as V  # noqa: E402
import panel as P  # noqa: E402
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import wakeup_science as W  # noqa: E402

FAMILY = 'vx_lead_10y_20261204'
PREREG = 'docs/VX_LEAD_10Y_PREREG_20261204.md'
EXPLORE, ERAS = Q.EXPLORE, W.ERAS
K, H, STEP, CARRY, SURGE_PCT, CTL_MAX, REFRACT, SEED = 15, 30, 15, 30, 0.99, 0.90, 60, 287_001
FLOOR_V1, FLOOR_V2 = 0.005, 0.05
NS_MIN = DA.NS_MIN
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vx_lead')
SCID = '/mnt/c/SierraChart-DTC/Data/{}_FUT_CFE.scid'
SCID_DT = np.dtype([('t', '<i8'), ('o', '<f4'), ('h', '<f4'), ('l', '<f4'), ('c', '<f4'), ('n', '<u4'), ('v', '<u4'), ('bv', '<u4'), ('av', '<u4')])
SCID_EPOCH_US = 2209161600 * 10**6           # 1899-12-30 -> 1970-01-01, microseconds


def vx_front():
    """trade date -> VX front contract code (the quant panel's own roll; sealed and vault rows already dropped by panel.load)."""
    return P.load('VX', 'daily')['contract'].astype(str)


def vx_minutes(codes):
    files = P.contract_files('VX'); out = []
    for c in sorted(set(codes)):
        if c not in files:
            continue
        d = pd.read_parquet(files[c], columns=['close', 'volume', 'bid_volume', 'ask_volume'])
        ix = pd.DatetimeIndex(d.index); ix = ix.tz_localize('UTC') if ix.tz is None else ix.tz_convert('UTC')
        out.append(pd.DataFrame({'ns': ix.as_unit('ns').asi8, 'front': c, 'vclose': d.close.to_numpy(float), 'vvol': d.volume.to_numpy(float),
                                 'vbid': d.bid_volume.to_numpy(float), 'vask': d.ask_volume.to_numpy(float)}))
    return pd.concat(out, ignore_index=True)


def frame(root, front=None, vxm=None):
    """Row 284's explore minute frame of `root` with the VX front's minute joined by timestamp (no VX print that minute = zero volume;
    VX price carried forward at most 30 minutes inside a trade date)."""
    B = W.explore_minutes(root)
    front = vx_front() if front is None else front
    B['front'] = B.trade_date.map(front)
    vxm = vx_minutes(B.front.dropna().unique()) if vxm is None else vxm
    B = B.merge(vxm, on=['ns', 'front'], how='left')
    has = B.front.notna().to_numpy()
    for c in ('vvol', 'vbid', 'vask'):
        B[c] = np.where(has, B[c].fillna(0.0), np.nan)
    B['vclose'] = B.groupby('trade_date').vclose.ffill(limit=CARRY)
    return B


def readings(B):
    R = Q.readings(B)
    g, r = R._g.to_numpy(), R._r.to_numpy(float)
    adr = Q.adr20(B).reindex(R.trade_date).to_numpy(float)
    a, b = W.roll(R.vask.to_numpy(float), K, g), W.roll(R.vbid.to_numpy(float), K, g)
    with np.errstate(invalid='ignore', divide='ignore'):
        R['F15'] = np.where(a + b > 0, (a - b) / (a + b), np.nan)
        R['vx_chg'] = R.vclose.to_numpy(float) - W.gshift(R.vclose.to_numpy(float), K, g)
        R['nq_past'] = W.roll(r, K, g) / adr
        R['vrel5'] = W.same_clock_ratio(R, W.roll(R.vvol.to_numpy(float), 5, g))
        R['nrel5'] = W.same_clock_ratio(R, W.roll(R.volume.to_numpy(float), 5, g))
    R['adr'] = adr
    return R.replace([np.inf, -np.inf], np.nan)


def add_outcome(R):
    """V1's only outcome column: NQ / ES forward 30-minute return in ADR20 (same group and contract, exactly 30 minutes later). After the look."""
    g, c, ns, k = R._g.to_numpy(), R.close.to_numpy(float), R.ns.to_numpy(), R.contract.to_numpy()
    i = np.arange(len(c)); j = np.minimum(i + H, len(c) - 1)
    ok = (i + H < len(c)) & (g[j] == g) & (k[j] == k) & (ns[j] - ns == H * NS_MIN)
    R['fwd'] = np.where(ok, (c[j] - c) / R.adr.to_numpy(float), np.nan)
    return R


def v1_points(R):
    ck = R.clock.to_numpy()
    rth = (R.part == 'RTH').to_numpy() & (ck >= 585) & (ck <= 960 - H)
    glx = (R.part == 'GLX').to_numpy() & ((ck >= 1110) | (ck <= 570 - H))
    return R[(ck % STEP == 0) & (rth | glx) & R[['F15', 'vx_chg', 'nq_past']].notna().all(axis=1).to_numpy()]


def ols_day_boot(D, y, xs, n=2000, seed=SEED):
    """Coefficient of the first regressor in y ~ 1 + z(xs); day-block bootstrap from per-day X'X and X'y sums. Returns (b, draws)."""
    D = D.dropna(subset=[y] + xs)
    X = np.column_stack([np.ones(len(D))] + [((D[c] - D[c].mean()) / D[c].std()).to_numpy(float) for c in xs]); Y = D[y].to_numpy(float)
    d = pd.factorize(D.trade_date)[0]; nd = d.max() + 1; k = X.shape[1]
    xx = np.zeros((nd, k, k)); xy = np.zeros((nd, k))
    np.add.at(xx, d, X[:, :, None] * X[:, None, :]); np.add.at(xy, d, X * Y[:, None])
    b = float(np.linalg.solve(xx.sum(0), xy.sum(0))[1])
    rng = np.random.default_rng(seed); out = np.empty(n)
    for i in range(n):
        pk = rng.integers(0, nd, nd)
        out[i] = np.linalg.solve(xx[pk].sum(0), xy[pk].sum(0))[1]
    return b, out, int(len(D)), int(nd)


def two_sided(m):
    m = np.asarray(m); return float(min(1.0, 2 * min((1 + np.sum(m <= 0)) / (len(m) + 1), (1 + np.sum(m >= 0)) / (len(m) + 1))))


def surge_events(R):
    """VX volume surges (kind 'S') and NQ-only volume surges (kind 'C': NQ 5-min volume in its top 1%, VX below its 90th pct). No outcome."""
    vt = Q.prior_quantiles(R, 'vrel5', [CTL_MAX, SURGE_PCT]); nt = Q.prior_quantiles(R, 'nrel5', [SURGE_PCT])[:, 0]
    ok = R.z15.notna() & (R.z15 != 0) & np.isfinite(vt[:, 1])
    kinds = {'S': ok & (R.vrel5 >= vt[:, 1]), 'C': ok & (R.nrel5 >= nt) & (R.vrel5 < vt[:, 0])}
    ns, g = R.ns.to_numpy(), R._g.to_numpy(); out = []
    for kind, m in kinds.items():
        keep, last = [], {}
        for i in np.flatnonzero(m.to_numpy()):
            if g[i] in last and ns[i] - last[g[i]] < REFRACT * NS_MIN:
                continue
            last[g[i]] = ns[i]; keep.append(i)
        T = R.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'contract', 'close', 'z15', 'vrel5', 'nrel5', 'vx_chg', 'adr']].copy()
        T['kind'] = kind; out.append(T)
    T = pd.concat(out, ignore_index=True)
    T['s'] = np.sign(T.z15).astype(int)                                  # ride NQ's own last 15 minutes
    T['start_ns'] = T.ns + NS_MIN
    return T


def counts(R, T):
    Pn = v1_points(R)
    return {p: dict(v1_points=int((Pn.part == p).sum()), v1_days=int(Pn[Pn.part == p].trade_date.nunique()),
                    surges=int(((T.part == p) & (T.kind == 'S')).sum()), controls=int(((T.part == p) & (T.kind == 'C')).sum()),
                    surges_per_year={str(y): int(n) for y, n in T[(T.part == p) & (T.kind == 'S')].trade_date.dt.year.value_counts().sort_index().items()})
            for p in ('RTH', 'GLX')}


def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'VX front + NQ / ES 1-min {EXPLORE[0]}..{EXPLORE[1]} (+ 5-second ticks on every 10th RTH session, descriptive)', kind='EXPLORE', tests=4,
        label='VIX futures lead for NQ on 10 years: V1 row 158 flow recipe (RTH, Globex), V2 VX volume surge -> NQ continuation or turn (RTH, Globex)',
        script='scripts/edge_plan/vx_lead.py', prereg=PREREG, claimSlug=FAMILY, ref='vx_lead_10y_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def ols_b(D, y, xs):
    D = D.dropna(subset=[y] + xs)
    if len(D) < 50:
        return float('nan')
    X = np.column_stack([np.ones(len(D))] + [((D[c] - D[c].mean()) / D[c].std()).to_numpy(float) for c in xs])
    return float(np.linalg.lstsq(X, D[y].to_numpy(float), rcond=None)[0][1])


def era_split(X, fn):
    return {k: fn(X[(X.trade_date >= lo) & (X.trade_date <= hi)]) for k, lo, hi in ERAS}


def tests(Rs, Ts):
    xs, res = ['F15', 'nq_past', 'vx_chg'], {}
    for p in ('RTH', 'GLX'):
        D, De = (v1_points(Rs[r]) for r in ('NQ', 'ES')); D, De = D[D.part == p], De[De.part == p]
        b, m, n, nd = ols_day_boot(D, 'fwd', xs)
        eras = era_split(D, lambda Z: ols_b(Z, 'fwd', xs))
        res[f'V1_{p}'] = dict(effect=b, unit='ADR20 per 1 SD of VX net buying', ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=two_sided(m), n=n, days=nd,
                              eras=eras, es=ols_b(De, 'fwd', xs), floor=FLOOR_V1, mde=2.8 * float(np.std(m)))
        X, Xe = Ts['NQ'][Ts['NQ'].part == p], Ts['ES'][Ts['ES'].part == p]
        S, C = X[X.kind == 'S'], X[X.kind == 'C']
        m = Q.boot_mean(S.ride_a.to_numpy(float), S.trade_date.to_numpy(), seed=SEED)
        from zlookback import boot_diff
        dm = boot_diff(S.trade_date.to_numpy(), S.ride_a.to_numpy(float), C.trade_date.to_numpy(), C.ride_a.to_numpy(float), seed=SEED)
        mean_s = lambda Z: float(Z[Z.kind == 'S'].ride_a.mean())  # noqa: E731
        res[f'V2_{p}'] = dict(effect=float(S.ride_a.mean()), unit='ride score riding NQ own last 15 min after a VX volume surge (+ continuation, - turn)',
                              ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=two_sided(m), n=int(len(S)), days=int(S.trade_date.nunique()),
                              eras=era_split(X, mean_s), es=mean_s(Xe), floor=FLOOR_V2, mde=2.8 * float(np.std(m)), usd=float(S.usd.mean()),
                              control=dict(n=int(len(C)), ride=float(C.ride_a.mean()), usd=float(C.usd.mean())),
                              surge_minus_control=dict(effect=float(S.ride_a.mean() - C.ride_a.mean()), ci90=[float(np.percentile(dm, 5)), float(np.percentile(dm, 95))]),
                              by_vx_dir={('VX up' if k > 0 else 'VX down or flat'): [int(len(g_)), float(g_.ride_a.mean())] for k, g_ in S.groupby(S.vx_chg > 0)})
    adj = V.holm([r['p'] for r in res.values()])
    for r, a in zip(res.values(), adj):
        r['holm'] = float(a); sg = np.sign(r['effect'])
        r['lead'] = bool(a < 0.10 and abs(r['effect']) >= r['floor'] and all(np.sign(v) == sg for v in r['eras'].values()) and np.sign(r['es']) == sg)
    return res


def lead_lag(dates, front):
    """D: 5-second lead-lag between VX front and NQ price changes on the given RTH sessions (ticks; descriptive). Returns corr by lag and era."""
    cache, lags = {}, list(range(-6, 7)); acc = {}
    for d in dates:
        ds = pd.Timestamp(d).strftime('%Y-%m-%d'); code = front.get(pd.Timestamp(d))
        fn = os.path.join(ROOT, 'scratch', 'stat_model', 'ticks', 'NQ', ds + '.parquet')
        if code is None or not os.path.exists(fn) or not os.path.exists(SCID.format(code)):
            continue
        if code not in cache:
            cache.clear()
            A = np.fromfile(SCID.format(code), dtype=SCID_DT, offset=56)
            cache[code] = (A['t'] - SCID_EPOCH_US, A['c'].astype(float))
        vt, vp = cache[code]
        lo = pd.Timestamp(ds + ' 09:30', tz='America/New_York').value // 1000; hi = lo + 390 * 60 * 10**6
        a, b = np.searchsorted(vt, lo), np.searchsorted(vt, hi)
        N = pd.read_parquet(fn, columns=['ts_us', 'price']); N = N[(N.ts_us >= lo) & (N.ts_us < hi)]
        if b - a < 200 or len(N) < 5000:
            continue
        def bins(t, px):
            s = pd.Series(px, index=(t - lo) // 5_000_000).groupby(level=0).last().reindex(range(4680)).ffill()
            return s.diff().fillna(0.0).to_numpy()
        rv, rn = bins(vt[a:b], vp[a:b]), bins(N.ts_us.to_numpy(), N.price.to_numpy())
        if rv.std() == 0 or rn.std() == 0:
            continue
        era = next((k for k, lo_, hi_ in ERAS if lo_ <= ds <= hi_), None)
        x = (rv - rv.mean()) / rv.std(); y = (rn - rn.mean()) / rn.std()
        e = acc.setdefault(era, dict(n=0, c=np.zeros(len(lags))))
        e['n'] += 1
        for q, k in enumerate(lags):                                     # k > 0: VX first, NQ follows k bins later
            e['c'][q] += float(np.mean(x[max(0, -k):len(x) - max(0, k)] * y[max(0, k):len(y) - max(0, -k)]))
    return {era: dict(sessions=e['n'], corr_by_lag_seconds={str(5 * k): round(float(c / e['n']), 4) for k, c in zip(lags, e['c'])}) for era, e in acc.items()}


def prep(with_frames=('NQ', 'ES')):
    front = vx_front(); Rs = {}
    vxm = None
    for r in with_frames:
        B = W.explore_minutes(r); B['front'] = B.trade_date.map(front)
        if vxm is None:
            vxm = vx_minutes(B.front.dropna().unique())
        Rs[r] = (frame(r, front, vxm), None)
        Rs[r] = (Rs[r][0], readings(Rs[r][0]))
    return front, Rs


def count_stage():
    front, Rs = prep()
    out = {r: counts(R, surge_events(R)) for r, (_, R) in Rs.items()}
    out['vx_minutes_with_trades_share'] = {r: float((R.vvol > 0).mean()) for r, (_, R) in Rs.items()}
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


def main_run():
    os.makedirs(OUT, exist_ok=True)
    front, Rs = prep()
    Ts = {r: surge_events(R) for r, (_, R) in Rs.items()}
    print(log_look({r: counts(Rs[r][1], Ts[r]) for r in Ts}), flush=True)
    for r in Ts:
        Ts[r] = Q.ride(Rs[r][0], Ts[r]); Ts[r] = Ts[r][Ts[r].ride_a.notna()]
        Ts[r].to_parquet(os.path.join(OUT, f'surges_{r}.parquet'))
    Ro = {r: add_outcome(R) for r, (_, R) in Rs.items()}
    res = tests(Ro, Ts)
    dates = sorted(Ro['NQ'].trade_date.unique())[::10]
    res['D_lead_lag'] = lead_lag(dates, front)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k, r in res.items():
        print(k, json.dumps(r, default=str))


def selftest():
    rng = np.random.default_rng(1)
    D = pd.DataFrame({'trade_date': np.repeat(pd.bdate_range('2020-01-01', periods=300), 20), 'F15': rng.normal(0, 1, 6000), 'nq_past': rng.normal(0, 1, 6000), 'vx_chg': rng.normal(0, 1, 6000)})
    D['fwd'] = 0.02 * D.F15 + rng.normal(0, 0.1, 6000); D['nul'] = rng.normal(0, 0.1, 6000)
    b, m, _, _ = ols_day_boot(D, 'fwd', ['F15', 'nq_past', 'vx_chg'], n=500); b0, m0, _, _ = ols_day_boot(D, 'nul', ['F15', 'nq_past', 'vx_chg'], n=500)
    assert abs(b - 0.02) < 0.004 and two_sided(m) < 0.01 and abs(b0) < 3 * m0.std() + 1e-9 and abs(ols_b(D, 'fwd', ['F15', 'nq_past', 'vx_chg']) - b) < 1e-9
    print('S1 regression + day bootstrap ok (planted 0.020 -> %.4f, null %.4f)' % (b, b0))
    B = W.gsynth(60, 2); n = len(B)
    B = B.assign(vvol=rng.integers(0, 20, n).astype(float), vclose=20 + np.cumsum(rng.normal(0, 0.01, n)))
    B['vask'] = np.floor(B.vvol * rng.random(n)); B['vbid'] = B.vvol - B.vask
    day, m0_ = 50, 200; i0 = day * 389 + m0_
    B.loc[i0:i0 + 4, 'vvol'] *= 40                                             # a planted VX volume surge
    R1 = readings(B); T = surge_events(R1)
    hit = T[(T.kind == 'S') & (T.trade_date == B.trade_date.iloc[i0]) & (T.ns >= B.ns.iloc[i0]) & (T.ns <= B.ns.iloc[i0 + 6])]
    assert len(hit) == 1, 'the planted VX surge fires once'
    B2 = B.copy(); late = B2.ns > B.ns.iloc[i0 + 10]
    B2.loc[late, ['vvol', 'vask', 'vbid', 'volume']] *= 5; B2.loc[late, ['open', 'high', 'low', 'close', 'vclose']] += 9
    R2 = readings(B2); cols = ['F15', 'vx_chg', 'nq_past', 'vrel5', 'nrel5']
    assert np.allclose(R1[cols].iloc[:i0 + 11].to_numpy(float), R2[cols].iloc[:i0 + 11].to_numpy(float), equal_nan=True)
    print('S2 planted surge fires once; S3 no reading sees later bars')
    Ra = add_outcome(R1.copy()); k = 30 * 389 + 100
    assert abs(Ra.fwd.iloc[k] - (Ra.close.iloc[k + 30] - Ra.close.iloc[k]) / Ra.adr.iloc[k]) < 1e-12 and np.isnan(Ra.fwd.iloc[30 * 389 + 370])
    print('S4 outcome = the close 30 minutes later, none across the session end\nselftest: 4/4 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    {'selftest': selftest, 'count': count_stage, 'run': main_run}[ap.parse_args().stage]()


if __name__ == '__main__':
    main()
