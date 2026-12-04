"""Failed push at the TRADE level: aggressive flow that gets nowhere (register row 286, FROZEN prereg docs/FAILED_PUSH_PREREG_20261204.md, family /
claim failed_push_20261204). User 2026-12-04: "I don't think the noise is in one minute bars. I think the noise is at the tick level"; "Do you
think hedge funds like Renaissance are looking at minute bars". Illustration (one night, 12-03): 20:00-20:30 aggressors bought ~800 net, price
impact per contract in the bottom 0-5% of the prior 20 evenings, the gain was gone by 20:35, the break came at 21:30.
Readings, from EVERY trade (10-year tick store scratch/stat_model/ticks, price / size / aggressor side), per minute over the trailing 30 minutes:
  net30  = buyer-aggressor minus seller-aggressor contracts
  lam30  = sum(sv x dp) / sum(sv^2) over 10-second buckets (sv = net aggressor contracts, dp = price change): points per net contract (Kyle's lambda)
  nrel   = |net30| / its same-clock median over the prior 20 sessions;  lrel = lam30 / its same-clock median (time of day removed)
FAILED PUSH at bar t: nrel at or above the 90th percentile AND lrel at or below the 10th percentile of the prior 20 sessions' readings in the
same part (hr-003); 60-minute refractory per (trade date, part). CONTROL: same flow bar, lrel between its 40th and 60th percentile.
Trade: FADE the pushed side at the next bar's open; row 284's ride (+-0.25 ADR20 first passage within 120 min, costs; quiet_wakeup.ride, hr-022).
Stages: buckets (outcome-free tick -> per-minute cache) | selftest | count (events only) | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/failed_push.py <stage>"""
import argparse
import glob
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
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import wakeup_science as W  # noqa: E402

FAMILY = 'failed_push_20261204'
PREREG = 'docs/FAILED_PUSH_PREREG_20261204.md'
EXPLORE = Q.EXPLORE
SEALED = ('2025-05-17', '2026-06-13')            # calendar dates never bucketed
ERAS = W.ERAS
WIN, REFRACT, N_PCT, L_PCT, C_LO, C_HI, FLOOR, SEED = 30, 60, 0.90, 0.10, 0.40, 0.60, 0.05, 286_001
NS_MIN = DA.NS_MIN
TICKS = os.path.join(ROOT, 'scratch', 'stat_model', 'ticks')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'failed_push')
AGG = ['sv', 'vol', 'n', 'svdp', 'svsq']


# ---------------------------------------------------------------- outcome-free cache: every trade -> per-minute flow aggregates
def minute_agg(ts_us, price, size, side):
    """Trades (sorted by time) -> one row per minute: sv (net aggressor contracts), vol, n trades, and the 10-second pieces of lambda:
    svdp = sum(sv10 x dp10), svsq = sum(sv10^2), dp10 = last price of the 10-s bucket minus the last price of the previous non-empty one."""
    b = ts_us // 10_000_000
    T = pd.DataFrame({'b': b, 'px': price, 'sz': size, 'sv': size * side})
    g = T.groupby('b', sort=True).agg(px=('px', 'last'), vol=('sz', 'sum'), sv=('sv', 'sum'), n=('sz', 'count'))
    g['dp'] = g.px.diff().fillna(0.0)
    g['svdp'], g['svsq'] = g.sv * g.dp, g.sv.astype(float) ** 2
    g['m'] = g.index // 6
    return g.groupby('m').agg(sv=('sv', 'sum'), vol=('vol', 'sum'), n=('n', 'sum'), svdp=('svdp', 'sum'), svsq=('svsq', 'sum')).reset_index()


def bucket_day(args):
    root, f = args
    d = os.path.basename(f)[:10]
    out = os.path.join(OUT, 'min', root, d + '.parquet')
    if os.path.exists(out):
        return d, 'exists'
    T = pd.read_parquet(f, columns=['ts_us', 'price', 'size', 'side']).sort_values('ts_us', kind='stable')
    M = minute_agg(T.ts_us.to_numpy(), T.price.to_numpy(), T['size'].to_numpy(), T.side.to_numpy())
    M['ns'] = M.m.to_numpy() * 60 * 10**9
    M['code'] = json.load(open(f.replace('.parquet', '.meta.json'))).get('code')
    M.drop(columns='m').to_parquet(out + '.tmp'); os.replace(out + '.tmp', out)
    return d, len(M)


def buckets():
    from multiprocessing import Pool
    for root in ('NQ', 'ES'):
        os.makedirs(os.path.join(OUT, 'min', root), exist_ok=True)
        fs = [f for f in sorted(glob.glob(os.path.join(TICKS, root, '*.parquet'))) if not (SEALED[0] <= os.path.basename(f)[:10] <= SEALED[1])]
        with Pool(5) as pool:
            n = sum(1 for _ in pool.imap_unordered(bucket_day, [(root, f) for f in fs], chunksize=8))
        print(root, 'days', n, flush=True)


def flow_frame(root, lo=EXPLORE[0], hi=EXPLORE[1]):
    """Row 284's minute frame (stitched bars) with the tick aggregates joined by minute; a minute whose tick file is another contract or
    missing gets NaN (no reading). The calendar day after `hi` is never loaded."""
    B = DA.minutes(root)
    B = B[(B.trade_date >= lo) & (B.trade_date <= hi)].reset_index(drop=True)
    fs = [f for f in sorted(glob.glob(os.path.join(OUT, 'min', root, '*.parquet'))) if os.path.basename(f)[:10] <= hi and os.path.basename(f)[:10] >= str(pd.Timestamp(lo) - pd.Timedelta(days=4))[:10]]
    A = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    A = A.groupby('ns', as_index=False).agg({**{c: 'sum' for c in AGG}, 'code': 'first'})
    B = B.merge(A, on='ns', how='left')
    B.loc[~(B.code == B.contract).fillna(False).to_numpy(), AGG] = np.nan
    return B


# ---------------------------------------------------------------- readings and events (no outcome)
def flow_readings(B):
    B = B.copy()
    B['part'] = DA.part_of(B.clock.to_numpy())
    g = (pd.factorize(B.trade_date)[0] * 2 + (B.part == 'RTH').to_numpy(int))
    newc = (B.contract != B.contract.shift()).to_numpy()
    for c in AGG:                                                      # a window that crosses a contract change has no reading
        B.loc[newc, c] = np.nan
    B['_g'] = g
    B['net30'] = W.roll(B.sv.to_numpy(float), WIN, g)
    with np.errstate(invalid='ignore', divide='ignore'):
        B['lam30'] = W.roll(B.svdp.to_numpy(float), WIN, g) / W.roll(B.svsq.to_numpy(float), WIN, g)
        B['nrel'] = W.same_clock_ratio(B, B.net30.abs().to_numpy(float))
        B['lrel'] = W.same_clock_ratio(B, B.lam30.to_numpy(float))
    return B.replace([np.inf, -np.inf], np.nan)


def events(B):
    """Failed pushes (kind 'F') and same-flow normal-impact controls (kind 'C'); one per 60 minutes per group and kind. No outcome."""
    B = flow_readings(B)
    nt = Q.prior_quantiles(B, 'nrel', [N_PCT])[:, 0]
    lt = Q.prior_quantiles(B, 'lrel', [L_PCT, C_LO, C_HI])
    big = (B.nrel >= nt) & B.lrel.notna() & np.isfinite(lt[:, 0]) & (B.net30 != 0)
    kinds = {'F': big & (B.lrel <= lt[:, 0]), 'C': big & (B.lrel >= lt[:, 1]) & (B.lrel <= lt[:, 2])}
    ns, g = B.ns.to_numpy(), B._g.to_numpy()
    out = []
    for kind, m in kinds.items():
        keep, last = [], {}
        for i in np.flatnonzero(m.to_numpy()):
            if g[i] in last and ns[i] - last[g[i]] < REFRACT * NS_MIN:
                continue
            last[g[i]] = ns[i]; keep.append(i)
        T = B.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'contract', 'close', 'net30', 'lam30', 'nrel', 'lrel']].copy()
        T['kind'] = kind
        out.append(T)
    T = pd.concat(out, ignore_index=True)
    T['push'] = np.sign(T.net30).astype(int)
    T['s'] = -T.push                                                    # FADE the pushed side
    T['adr'] = Q.adr20(B).reindex(T.trade_date).to_numpy(float)
    T['start_ns'] = T.ns + NS_MIN
    return T


def counts(T):
    return {p: {k: dict(n=int(len(X)), days=int(X.trade_date.nunique()), buy_push=int((X.push == 1).sum()), sell_push=int((X.push == -1).sum()),
                        per_year={str(y): int(n) for y, n in X.trade_date.dt.year.value_counts().sort_index().items()})
                for k, X in ((k, T[(T.part == p) & (T.kind == k)]) for k in ('F', 'C'))} for p in ('RTH', 'GLX')}


def count_stage():
    out = {}
    for root in ('NQ', 'ES'):
        B = flow_frame(root)
        out[root] = dict(minutes=int(len(B)), with_ticks=float(B.sv.notna().mean()), **counts(events(B)))
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES every trade + 1-min bars {EXPLORE[0]}..{EXPLORE[1]}', kind='EXPLORE', tests=4,
        label='Failed push (trade level): fade large aggressor flow with bottom-decile price impact; T1 fade > 0, T2 vs normal-impact control (RTH, Globex)',
        script='scripts/edge_plan/failed_push.py', prereg=PREREG, claimSlug=FAMILY, ref='failed_push_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def effect(X, kind):
    """T1: mean ride_a of fading failed pushes. T2: failed pushes minus the normal-impact controls. Event-weighted, day-block bootstrap."""
    Fd, Cd = X[X.kind == 'F'], X[X.kind == 'C']
    if len(Fd) < 2 or (kind == 'T2' and len(Cd) < 2):
        return float('nan'), np.array([np.nan])
    if kind == 'T1':
        return float(Fd.ride_a.mean()), Q.boot_mean(Fd.ride_a.to_numpy(float), Fd.trade_date.to_numpy())
    from zlookback import boot_diff
    return float(Fd.ride_a.mean() - Cd.ride_a.mean()), boot_diff(Fd.trade_date.to_numpy(), Fd.ride_a.to_numpy(float), Cd.trade_date.to_numpy(), Cd.ride_a.to_numpy(float), seed=SEED)


def tests(N, E):
    res = {}
    for p in ('RTH', 'GLX'):
        X, Y = N[N.part == p], E[E.part == p]
        for kind in ('T1', 'T2'):
            eff_, m = effect(X, kind)
            eras = {k: effect(X[(X.trade_date >= lo) & (X.trade_date <= hi)], kind)[0] for k, lo, hi in ERAS}
            usd = {k: [int((X.kind == k).sum()), float(X[X.kind == k].usd.mean()), float(X[X.kind == k].ride_a.mean())] for k in ('F', 'C')}
            Fd = X[X.kind == 'F']
            mm = Q.boot_mean(Fd.ride_a.to_numpy(float), Fd.trade_date.dt.to_period('M').astype(str).to_numpy()) if kind == 'T1' else None
            res[f'{kind}_{p}'] = dict(effect=eff_, ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=W.pval(m), eras=eras, es=effect(Y, kind)[0],
                                      mde=2.49 * float(np.std(m)), by_kind=usd, p_month=(W.pval(mm) if mm is not None else None),
                                      money_ok=bool(usd['F'][1] > 0 if kind == 'T1' else usd['F'][1] > usd['C'][1]),
                                      by_push={('buyers failed (short)' if k == 1 else 'sellers failed (long)'): [int(len(g)), float(g.ride_a.mean()), float(g.usd.mean())] for k, g in Fd.groupby('push')})
    adj = V.holm([r['p'] for r in res.values()])
    for r, a in zip(res.values(), adj):
        r['holm'] = float(a)
        r['lead'] = bool(a < 0.10 and r['effect'] >= FLOOR and min(r['eras'].values()) > 0 and r['es'] > 0 and r['money_ok'])
    return res


def main_run():
    os.makedirs(OUT, exist_ok=True)
    Bs = {r: flow_frame(r) for r in ('NQ', 'ES')}
    Ts = {r: events(Bs[r]) for r in Bs}
    print(log_look({r: counts(Ts[r]) for r in Ts}), flush=True)
    for r in Ts:
        Ts[r] = Q.ride(Bs[r], Ts[r]); Ts[r] = Ts[r][Ts[r].ride_a.notna()]
        Ts[r].to_parquet(os.path.join(OUT, f'events_{r}.parquet'))
    res = tests(Ts['NQ'], Ts['ES'])
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k, r in res.items():
        print(f"{k}: effect {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} month-p {r['p_month']} | eras "
              f"{json.dumps({e: round(v, 3) for e, v in r['eras'].items()})} ES {r['es']:+.3f} | MDE {r['mde']:.3f} | [N, $/trade, ride] {r['by_kind']} | {r['by_push']} | LEAD {r['lead']}")


# ---------------------------------------------------------------- selftest (synthetic only)
def fsynth(n_days, seed, plant=False, lam=0.02):
    """RTH-only minutes: net aggressor flow sv ~ N(0, 30); price change = lam x sv + noise. plant: on ~70% of days 30 minutes of heavy buying
    (+60 / min) that moves price NOT AT ALL, then a 20-minute fall of 1 point a minute (the failed push by construction)."""
    rng = np.random.default_rng(seed); n = n_days * 389
    sv = rng.normal(0, 30, n).round(); r = lam * sv + rng.normal(0, 0.8, n)
    for d in range(n_days if plant else 0):
        if rng.random() < 0.7:
            m0 = d * 389 + int(rng.integers(120, 300))
            sv[m0:m0 + 30] = rng.normal(60, 20, 30).round(); r[m0:m0 + 30] = rng.normal(0, 0.3, 30); r[m0 + 30:m0 + 50] -= 1.0
    B = W.bars_from(r, n_days, seed=seed)
    return B.assign(sv=sv, vol=np.abs(sv) + 50, n=40.0, svdp=sv * r, svsq=sv ** 2)


def selftest():
    ts = np.array([1, 2, 11, 25, 61]) * 1_000_000
    M = minute_agg(ts, np.array([100.0, 100.25, 100.5, 100.0, 101.0]), np.array([2, 1, 3, 4, 5]), np.array([1, 1, -1, -1, 1]))
    assert list(M.sv) == [-4, 5] and list(M.vol) == [10, 5] and np.allclose(M.svdp, [1.25, 5.0]) and np.allclose(M.svsq, [34, 25])
    print('S1 trade aggregation ok')
    B = fsynth(60, 1)
    R1 = flow_readings(B); i0 = 59 * 389 + 200
    B2 = B.copy(); late = B2.ns > B.ns.iloc[i0]
    B2.loc[late, ['sv', 'svdp', 'svsq']] *= 7; B2.loc[late, ['open', 'high', 'low', 'close']] += 50
    R2 = flow_readings(B2)
    cols = ['net30', 'lam30', 'nrel', 'lrel']
    assert np.allclose(R1[cols].iloc[:i0 + 1].to_numpy(float), R2[cols].iloc[:i0 + 1].to_numpy(float), equal_nan=True) and R1[cols].iloc[i0 - 5:i0 + 1].notna().all().all()
    print('S2 causal ok')
    N = fsynth(200, 2); T = Q.ride(N, events(N)); T = T[T.ride_a.notna()]
    f, c = T[T.kind == 'F'], T[T.kind == 'C']
    print('S3 null: failed pushes %d (fade ride %+.3f), controls %d (%+.3f)' % (len(f), f.ride_a.mean(), len(c), c.ride_a.mean()))
    assert len(f) > 100 and len(c) > 100 and abs(f.ride_a.mean()) < 0.15 and abs(c.ride_a.mean()) < 0.15
    P = fsynth(200, 3, plant=True); T = Q.ride(P, events(P)); T = T[T.ride_a.notna()]
    f = T[T.kind == 'F']; m = Q.boot_mean(f.ride_a.to_numpy(float), f.trade_date.to_numpy())
    print('S4 planted: failed pushes %d, buyers-failed share %.2f, fade ride %+.3f, p %.4f' % (len(f), (f.push == 1).mean(), f.ride_a.mean(), W.pval(m)))
    assert f.ride_a.mean() > 0.2 and W.pval(m) < 0.01 and (f.push == 1).mean() > 0.6
    print('selftest: 4/4 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['buckets', 'selftest', 'count', 'run'])
    a = ap.parse_args()
    {'buckets': buckets, 'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
