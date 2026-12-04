"""Ease of movement BY SIDE: does price go the way it is cheaper to push? (register row 290, FROZEN prereg
docs/EASE_ASYM_PREREG_20261204.md, family / claim ease_asym_20261204). User 2026-12-04: "if you were to compare the volume to the price
movement, like how much the price move over how much volume ... sometimes it might take a lot of bid or ask size to move the market in one
way or the other. Other times ... just a subtle amount ... and it moves a lot. Is there something with regards to how easily the price
moves for the size that is moving it on one side". Rows 286 / 288 tested the OVERALL ease (a push that got nowhere -> fade: not shown).
This row compares the two SIDES.
Readings per minute over the trailing 30 minutes, from every trade on the 10-second grid (row 288's cache):
  ea = (lam_up - lam_dn) / (|lam_up| + |lam_dn|): lam_up = points per net contract in the 10-s buckets where buyers were the aggressors
       (sum sv x dp / sum sv^2 over buckets with sv > 0), lam_dn the same where sellers were. ea > 0: up is the cheaper side.
  er = log((up movement / contracts bought at the ask) / (down movement / contracts sold at the bid)): the user's literal ratio.
  z30 = 30-minute price move in noise units (row 284's sigma): the plain-momentum comparison.
Events: reading at or above the 99th / at or below the 1st percentile of the prior 20 sessions' readings in the same part (hr-003);
60-minute refractory per (trade date, part, reading). Trade: GO WITH the cheap side (ea / er high -> long, low -> short) at the next bar's
open, row 284's ride (+-0.25 ADR20 first passage, 120 min, costs). Two-sided: the hard side winning counts too.
Stages: agg (outcome-free per-minute by-side sums) | selftest | count | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ease_asym.py <stage>"""
import argparse
import gc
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

FAMILY = 'ease_asym_20261204'
PREREG = 'docs/EASE_ASYM_PREREG_20261204.md'
EXPLORE, ERAS, NS_MIN = Q.EXPLORE, W.ERAS, DA.NS_MIN
WIN, REFRACT, HI, LO, FLOOR, GAP_B, SEED = 30, 60, 0.99, 0.01, 0.05, 6, 290_001
SUMS = ['lu_n', 'lu_d', 'ld_n', 'ld_d', 'upm', 'dnm', 'askv', 'bidv']
KINDS = (('EA', 'ea'), ('ER', 'er'), ('MOM', 'z30'))
S10 = os.path.join(ROOT, 'scratch', 'edge_plan', 'stalled_push', 's10')          # row 288's outcome-free 10-second buckets
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ease_asym')


# ---------------------------------------------------------------- outcome-free cache: 10-second buckets -> per-minute by-side sums
def side_agg(A):
    """One calendar day of 10-s buckets (b, close, vol, sv; sorted) -> per minute: the pieces of lam_up / lam_dn, up / down movement, and
    contracts traded at the ask / bid. dp = change of the last price from the previous traded bucket, 0 if that was over a minute ago."""
    b, sv, vol = A.b.to_numpy(), A.sv.to_numpy(float), A.vol.to_numpy(float)
    dp = np.r_[0.0, np.diff(A.close.to_numpy(float))]
    dp[np.r_[True, np.diff(b) > GAP_B]] = 0.0
    up, dn = sv > 0, sv < 0
    X = pd.DataFrame({'m': b // 6, 'lu_n': np.where(up, sv * dp, 0.0), 'lu_d': np.where(up, sv * sv, 0.0), 'ld_n': np.where(dn, sv * dp, 0.0),
                      'ld_d': np.where(dn, sv * sv, 0.0), 'upm': np.maximum(dp, 0.0), 'dnm': np.maximum(-dp, 0.0), 'askv': (vol + sv) / 2, 'bidv': (vol - sv) / 2})
    M = X.groupby('m', sort=True).sum().reset_index()
    M['ns'] = M.m.to_numpy() * 60 * 10**9
    return M.drop(columns='m')


def agg_day(args):
    root, f = args
    out = os.path.join(OUT, 'min', root, os.path.basename(f))
    if os.path.exists(out):
        return 0
    A = pd.read_parquet(f).sort_values('b', kind='stable')
    M = side_agg(A); M['code'] = A.code.iloc[0] if len(A) else None
    M.to_parquet(out + '.tmp'); os.replace(out + '.tmp', out)
    return len(M)


def agg():
    from multiprocessing import Pool
    for root in ('NQ', 'ES'):
        os.makedirs(os.path.join(OUT, 'min', root), exist_ok=True)
        fs = sorted(glob.glob(os.path.join(S10, root, '*.parquet')))
        with Pool(4) as pool:
            n = sum(1 for _ in pool.imap_unordered(agg_day, [(root, f) for f in fs], chunksize=16))
        print(root, 'days', n, flush=True)


def frame(root, lo=EXPLORE[0], hi=EXPLORE[1]):
    """Row 284's minute frame with the by-side sums joined by minute (the same join as failed_push.flow_frame, on this cache): a minute whose
    tick file is another contract or missing, and the first bar of a new contract, have none. The calendar day after `hi` is never loaded."""
    B = DA.minutes(root)
    B = B[(B.trade_date >= lo) & (B.trade_date <= hi)].reset_index(drop=True)
    lo0 = str(pd.Timestamp(lo) - pd.Timedelta(days=4))[:10]
    fs = [f for f in sorted(glob.glob(os.path.join(OUT, 'min', root, '*.parquet'))) if lo0 <= os.path.basename(f)[:10] <= hi]
    A = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    A = A.groupby('ns', as_index=False).agg({**{c: 'sum' for c in SUMS}, 'code': 'first'})
    B = B.merge(A, on='ns', how='left')
    bad = ~(B.code == B.contract).fillna(False).to_numpy() | (B.contract != B.contract.shift()).to_numpy()
    B.loc[bad, SUMS] = np.nan
    return B


# ---------------------------------------------------------------- readings and events (no outcome)
def readings(B):
    R = Q.readings(B)
    g = R._g.to_numpy()
    S = lambda c: W.roll(R[c].to_numpy(float), WIN, g)                           # noqa: E731
    with np.errstate(invalid='ignore', divide='ignore'):
        lu, ld = S('lu_n') / S('lu_d'), S('ld_n') / S('ld_d')
        R['lam_up'], R['lam_dn'] = lu, ld
        R['ea'] = (lu - ld) / (np.abs(lu) + np.abs(ld))
        R['er'] = np.log((S('upm') / S('askv')) / (S('dnm') / S('bidv')))
        R['z30'] = W.roll(R._r.to_numpy(float), WIN, g) / (R.sigma.to_numpy(float) * np.sqrt(WIN))
    return R.replace([np.inf, -np.inf], np.nan)


def events(B):
    """Extreme readings: s = +1 where the reading is at or above its prior 99th percentile (up is the cheap side / price ran up), -1 at or
    below its 1st. One per 60 minutes per (trade date, part, reading). No outcome."""
    R = readings(B)
    ns, g = R.ns.to_numpy(), R._g.to_numpy()
    out = []
    for kind, col in KINDS:
        q = Q.prior_quantiles(R, col, [LO, HI]); x = R[col].to_numpy(float)
        with np.errstate(invalid='ignore'):
            s = np.where(x >= q[:, 1], 1, np.where(x <= q[:, 0], -1, 0))
        keep, last = [], {}
        for i in np.flatnonzero(s != 0):
            if g[i] in last and ns[i] - last[g[i]] < REFRACT * NS_MIN:
                continue
            last[g[i]] = ns[i]; keep.append(i)
        T = R.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'contract', 'close', 'ea', 'er', 'z30', 'lam_up', 'lam_dn']].copy()
        T['kind'], T['s'] = kind, s[keep]
        out.append(T)
    T = pd.concat(out, ignore_index=True)
    T['adr'] = Q.adr20(R).reindex(T.trade_date).to_numpy(float)
    T['start_ns'] = T.ns + NS_MIN
    return T


def counts(T):
    return {p: {k: dict(n=int(len(X)), days=int(X.trade_date.nunique()), up_cheap=int((X.s == 1).sum()), down_cheap=int((X.s == -1).sum()),
                        per_year={str(y): int(n) for y, n in X.trade_date.dt.year.value_counts().sort_index().items()})
                for k, X in ((k, T[(T.part == p) & (T.kind == k)]) for k, _ in KINDS)} for p in ('RTH', 'GLX')}


def count_stage():
    out = {}
    for root in ('NQ', 'ES'):
        B = frame(root)
        out[root] = dict(minutes=int(len(B)), with_ticks=float(B.lu_d.notna().mean()), **counts(events(B)))
        del B; gc.collect()
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES every trade (10-second grid -> per-minute by-side sums) + 1-min bars {EXPLORE[0]}..{EXPLORE[1]}', kind='EXPLORE', tests=4,
        label='Ease of movement by side: go with the side price moves more cheaply on (by-side Kyle lambda asymmetry EA; movement per contract ratio ER), top / bottom 1 percent, two-sided; RTH, Globex',
        script='scripts/edge_plan/ease_asym.py', prereg=PREREG, claimSlug=FAMILY, ref='ease_asym_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def two_sided(m):
    m = np.asarray(m); return float(min(1.0, 2 * min((1 + np.sum(m <= 0)) / (len(m) + 1), (1 + np.sum(m >= 0)) / (len(m) + 1))))


def with_rides(B, T):
    """ride_a / usd for the trade WITH the cheap side, usd_rev for the opposite trade (its own costs)."""
    T = Q.ride(B, T)
    T['usd_rev'] = Q.ride(B, T.assign(s=-T.s)).usd.to_numpy()
    return T[T.ride_a.notna()].reset_index(drop=True)


def stat(X, Y, M):
    """X: events of one reading and part (NQ); Y: the same on ES; M: the momentum events of that part (NQ)."""
    from zlookback import boot_diff
    m = Q.boot_mean(X.ride_a.to_numpy(float), X.trade_date.to_numpy(), seed=SEED)
    mm = Q.boot_mean(X.ride_a.to_numpy(float), X.trade_date.dt.to_period('M').astype(str).to_numpy(), seed=SEED)
    dd = boot_diff(X.trade_date.to_numpy(), X.ride_a.to_numpy(float), M.trade_date.to_numpy(), M.ride_a.to_numpy(float), seed=SEED)
    era = lambda Z, lo, hi: float(Z[(Z.trade_date >= lo) & (Z.trade_date <= hi)].ride_a.mean())   # noqa: E731
    cut = lambda key, names: {names[bool(k)]: [int(len(z)), float(z.ride_a.mean()), float(z.usd.mean())] for k, z in X.groupby(key)}   # noqa: E731
    return dict(effect=float(X.ride_a.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=two_sided(m), p_month=two_sided(mm),
                n=int(len(X)), days=int(X.trade_date.nunique()), usd=float(X.usd.mean()), usd_rev=float(X.usd_rev.mean()), mde=2.80 * float(np.std(m)),
                eras={k: era(X, lo, hi) for k, lo, hi in ERAS}, es=float(Y.ride_a.mean()),
                momentum=dict(n=int(len(M)), ride=float(M.ride_a.mean()), usd=float(M.usd.mean())),
                minus_momentum=dict(effect=float(X.ride_a.mean() - M.ride_a.mean()), ci90=[float(np.percentile(dd, 5)), float(np.percentile(dd, 95))]),
                by_side=cut(X.s > 0, {True: 'up is cheap (long)', False: 'down is cheap (short)'}),
                by_price=cut(np.sign(X.z30) == X.s, {True: 'price already went that way', False: 'price flat or the other way'}))


def tests(N, E):
    res = {}
    for p in ('RTH', 'GLX'):
        for kind in ('EA', 'ER'):
            pick = lambda T, k: T[(T.part == p) & (T.kind == k)]              # noqa: E731
            res[f'{kind}_{p}'] = stat(pick(N, kind), pick(E, kind), pick(N, 'MOM'))
    for r, a in zip(res.values(), V.holm([r['p'] for r in res.values()])):
        sg = np.sign(r['effect'])
        r['holm'] = float(a)
        r['lead'] = bool(a < 0.10 and abs(r['effect']) >= FLOOR and all(np.sign(v) == sg for v in r['eras'].values()) and np.sign(r['es']) == sg
                         and (r['usd'] if sg > 0 else r['usd_rev']) > 0)
        r['direction'] = 'with the cheap side' if sg > 0 else 'against the cheap side'
    return res


def main_run():
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and not os.path.exists(os.path.join(OUT, 'result.json')):
        print('resuming under', open(mk).read().strip(), flush=True)           # the look is in the ledger and no outcome was saved: no second look
    else:
        look = log_look(json.load(open(os.path.join(OUT, 'counts.json')))); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    Ts = {}
    for root in ('NQ', 'ES'):
        B = frame(root)
        Ts[root] = with_rides(B, events(B)); Ts[root].to_parquet(os.path.join(OUT, f'events_{root}.parquet'))
        del B; gc.collect()
    res = tests(Ts['NQ'], Ts['ES'])
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k, r in res.items():
        print(f"{k}: ride {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] two-sided p {r['p']:.4f} Holm {r['holm']:.3f} month-p {r['p_month']:.4f} n {r['n']} / {r['days']} d "
              f"$ with {r['usd']:+.2f} / against {r['usd_rev']:+.2f} MDE {r['mde']:.3f} eras {json.dumps({e: round(v, 3) for e, v in r['eras'].items()})} ES {r['es']:+.3f} | "
              f"momentum {r['momentum']} | minus momentum {r['minus_momentum']} | {r['by_side']} | {r['by_price']} | LEAD {r['lead']} ({r['direction']})")


# ---------------------------------------------------------------- selftest (synthetic only)
def esynth(n_days, seed, plant=False, lam=0.02):
    """RTH-only 10-s buckets: sv ~ N(0, 10), dp = lam x sv + noise, the same lam for buying and selling. plant: on ~30% of days selling moves
    price twice as far per contract as buying for 30 minutes (down is cheap), then price falls 0.05 a bucket for an hour."""
    rng = np.random.default_rng(seed); nm = n_days * 389; nb = nm * 6
    sv = rng.normal(0, 10, nb).round(); k = np.full(nb, lam); drift = np.zeros(nb)
    for d in range(n_days if plant else 0):
        if rng.random() < 0.3:
            b0 = (d * 389 + int(rng.integers(100, 250))) * 6
            k[b0 - 180:b0] = np.where(sv[b0 - 180:b0] < 0, 2 * lam, lam); drift[b0:b0 + 360] = -0.05
    dp = k * sv + rng.normal(0, 0.15, nb) + drift
    A = pd.DataFrame({'b': np.arange(nb), 'close': 20000.0 + np.cumsum(dp), 'vol': np.abs(sv) + 4, 'sv': sv})
    M = side_agg(A)
    B = W.bars_from(dp.reshape(nm, 6).sum(1), n_days, seed=seed)
    return B.assign(**{c: M[c].to_numpy() for c in SUMS})


def selftest():
    A = pd.DataFrame({'b': [0, 1, 2, 7, 8, 20], 'close': [100.0, 101.0, 100.5, 100.5, 102.0, 110.0], 'sv': [2, 3, -4, -1, 5, 1], 'vol': [4, 3, 6, 1, 5, 1]})
    M = side_agg(A)
    want = {'lu_n': [3.0, 7.5, 0.0], 'lu_d': [13.0, 25.0, 1.0], 'ld_n': [2.0, 0.0, 0.0], 'ld_d': [16.0, 1.0, 0.0], 'upm': [1.0, 1.5, 0.0], 'dnm': [0.5, 0.0, 0.0],
            'askv': [7.0, 5.0, 1.0], 'bidv': [6.0, 1.0, 0.0]}
    assert all(np.allclose(M[c], v) for c, v in want.items()), M
    print('S1 by-side sums exact on a hand-built tape (a price change across a gap of over a minute is not counted)')
    B = esynth(40, 1); R1 = readings(B); i0 = 39 * 389 + 200
    B2 = B.copy(); late = B2.ns > B.ns.iloc[i0]
    B2.loc[late, SUMS] *= 3; B2.loc[late, 'lu_n'] += 50; B2.loc[late, ['open', 'high', 'low', 'close']] += 30
    R2 = readings(B2); cols = ['ea', 'er', 'z30']
    assert np.allclose(R1[cols].iloc[:i0 + 1].to_numpy(float), R2[cols].iloc[:i0 + 1].to_numpy(float), equal_nan=True) and R1[cols].iloc[i0 - 5:i0 + 1].notna().all().all()
    print('S2 causal ok')
    N = esynth(200, 2); T = with_rides(N, events(N))
    out = {k: T[T.kind == k] for k, _ in KINDS}
    print('S3 null: ' + ', '.join('%s %d (%+.3f)' % (k, len(x), x.ride_a.mean()) for k, x in out.items()))
    assert all(len(x) > 150 and abs(x.ride_a.mean()) < 0.15 for x in out.values())
    P = esynth(200, 3, plant=True); T = with_rides(P, events(P)); f = T[(T.kind == 'EA') & (T.s == -1)]
    m = Q.boot_mean(f.ride_a.to_numpy(float), f.trade_date.to_numpy())
    print('S4 planted (down made cheap, then a fall): EA down-cheap events %d, ride %+.3f, p %.4f; EA up-cheap events %d, ride %+.3f' % (
        len(f), f.ride_a.mean(), W.pval(m), ((T.kind == 'EA') & (T.s == 1)).sum(), T[(T.kind == 'EA') & (T.s == 1)].ride_a.mean()))
    assert len(f) > 30 and f.ride_a.mean() > 0.3 and W.pval(m) < 0.01
    print('selftest: 4/4 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['agg', 'selftest', 'count', 'run'])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    {'agg': agg, 'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
