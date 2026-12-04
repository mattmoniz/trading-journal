"""Stalled push in 30 SECONDS: the article's absorption ratio and tape-speed exhaustion, tested (register row 288, FROZEN prereg
docs/STALLED_PUSH_30S_PREREG_20261204.md, family / claim stalled_push_30s_20261204). User 2026-12-04: "I also came across this article
which I found interesting and might help us find aggressors in tick data" (susanpotter.net, order-flow quantitative methods); "Did you read
the article I sent to you and take any ideas from that?". Row 286 asks the same question over 30 MINUTES; the article puts it at 15-30 s.
Readings, from EVERY trade (10-year tick store), on a 10-second grid, trailing 30 seconds (3 buckets), each relative to the trailing 20
minutes that end before the window (120 buckets):
  relnet = |net aggressor contracts| / mean |net|          (the article's one-sided aggressive volume vs its recent average)
  dn     = push side x price change / mean |price change|  (displacement the push got, in units of a typical 30-s move; its absorption
           ratio is contracts per tick, i.e. big relnet with small dn)
  speed  = trades / mean trades                            (the article's tape velocity)
BIG PUSH: relnet at or above the 99th percentile of the prior 20 sessions' readings in the same part (hr-003). Among big pushes:
STALLED (kind 'F') = dn at or below the 10th percentile of the prior 20 sessions' BIG pushes; CONTROL (kind 'C') = dn between their 40th
and 60th percentile (same flow, ordinary progress). 5-minute refractory per (trade date, part, kind).
Trade: FADE the pushed side at the open of the first traded 10-s bucket that starts >= 10 s after the event is known; exit at the last
price 5 minutes after entry (1 and 15 minutes reported). Effect in ADR20; dollars = MNQ $2/pt after quiet_wakeup.COST.
Stages: buckets (outcome-free tick -> 10-s cache) | selftest | count (events only) | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/stalled_push.py <stage>"""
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
import failed_push as FP  # noqa: E402

FAMILY = 'stalled_push_30s_20261204'
PREREG = 'docs/STALLED_PUSH_30S_PREREG_20261204.md'
EXPLORE, SEALED, ERAS, TICKS = Q.EXPLORE, FP.SEALED, W.ERAS, FP.TICKS
NS_B, NS_MIN = 10**10, DA.NS_MIN                 # one 10-second bucket, one minute
WIN_B, REF_B, LAT_B = 3, 120, 2                  # 30-s window, 20-min reference, entry bucket = event bucket + 2 (10 s after it is known)
BIG_PCT, STALL_PCT, C_LO, C_HI, FAST_PCT = 0.99, 0.10, 0.40, 0.60, 0.90
REFRACT_MIN, H, HS, OVERLAP_DAYS, SEED = 5, 5, (1, 5, 15), 95, 288_001
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'stalled_push')
PX = ['open', 'high', 'low', 'close']
FLOW = ['vol', 'sv', 'n']


# ---------------------------------------------------------------- outcome-free cache: every trade -> 10-second buckets
def bucket_agg(ts_us, price, size, side):
    T = pd.DataFrame({'b': ts_us // 10_000_000, 'px': price, 'sz': size, 'sv': size * side})
    return T.groupby('b', sort=True).agg(open=('px', 'first'), high=('px', 'max'), low=('px', 'min'), close=('px', 'last'),
                                         vol=('sz', 'sum'), sv=('sv', 'sum'), n=('sz', 'count')).reset_index()


def bucket_day(args):
    root, f = args
    d = os.path.basename(f)[:10]
    out = os.path.join(OUT, 's10', root, d + '.parquet')
    if os.path.exists(out):
        return d, 'exists'
    T = pd.read_parquet(f, columns=['ts_us', 'price', 'size', 'side']).sort_values('ts_us', kind='stable')
    M = bucket_agg(T.ts_us.to_numpy(), T.price.to_numpy(), T['size'].to_numpy(), T.side.to_numpy())
    M['code'] = json.load(open(f.replace('.parquet', '.meta.json'))).get('code')
    M.to_parquet(out + '.tmp'); os.replace(out + '.tmp', out)
    return d, len(M)


def buckets():
    from multiprocessing import Pool
    for root in ('NQ', 'ES'):
        os.makedirs(os.path.join(OUT, 's10', root), exist_ok=True)
        fs = [f for f in sorted(glob.glob(os.path.join(TICKS, root, '*.parquet'))) if not (SEALED[0] <= os.path.basename(f)[:10] <= SEALED[1])]
        with Pool(4) as pool:
            n = sum(1 for _ in pool.imap_unordered(bucket_day, [(root, f) for f in fs], chunksize=8))
        print(root, 'days', n, flush=True)


def grid(Bm, A):
    """Minute rows Bm (ns, trade_date, clock, contract, adr) x 6 ten-second buckets, with the trade buckets A joined. A traded minute whose
    tick file is another contract (or missing) is `bad`: no reading may use it. An empty bucket inside a good minute is zero flow."""
    A = A.assign(ns=A.b.to_numpy() * NS_B)
    if not A.ns.is_unique:
        A = A.groupby('ns', as_index=False).agg(open=('open', 'first'), high=('high', 'max'), low=('low', 'min'), close=('close', 'last'),
                                                vol=('vol', 'sum'), sv=('sv', 'sum'), n=('n', 'sum'), code=('code', 'first'))
    cm = A.assign(mns=A.ns // NS_MIN * NS_MIN).groupby('mns').code.first()
    good = cm.reindex(Bm.ns.to_numpy()).to_numpy() == Bm.contract.to_numpy()
    m = len(Bm)
    G = pd.DataFrame({'ns': np.repeat(Bm.ns.to_numpy(), 6) + np.tile(np.arange(6) * NS_B, m)})
    for c in ('trade_date', 'clock', 'contract', 'adr'):
        G[c] = np.repeat(Bm[c].to_numpy(), 6)
    G['bad'] = ~np.repeat(good, 6)
    G = G.merge(A[['ns'] + PX + FLOW], on='ns', how='left')
    G[FLOW] = G[FLOW].fillna(0.0)
    G.loc[G.bad, PX + FLOW] = np.nan
    return G


def chunks(root):
    """Year by year (memory, hr-028): yields (first kept trade date, grid frame that starts OVERLAP_DAYS earlier). An event needs the prior
    20 sessions' big pushes, each of which needs its own prior 20 sessions: 40 sessions of run-in, 95 calendar days gives ~62."""
    B = DA.minutes(root)
    B['adr'] = Q.adr20(B).reindex(B.trade_date).to_numpy(float)
    B = B[(B.trade_date >= EXPLORE[0]) & (B.trade_date <= EXPLORE[1])].reset_index(drop=True)
    files = {os.path.basename(f)[:10]: f for f in glob.glob(os.path.join(OUT, 's10', root, '*.parquet'))}
    for y in range(int(EXPLORE[0][:4]), int(EXPLORE[1][:4]) + 1):
        lo, hi = max(EXPLORE[0], f'{y}-01-01'), min(EXPLORE[1], f'{y}-12-31')
        lo0 = str(pd.Timestamp(lo) - pd.Timedelta(days=OVERLAP_DAYS))[:10]
        Bm = B[(B.trade_date >= lo0) & (B.trade_date <= hi)]
        fs = [files[d] for d in sorted(files) if str(pd.Timestamp(lo0) - pd.Timedelta(days=4))[:10] <= d <= hi]   # the day after `hi` is never loaded
        if len(Bm) and fs:
            yield lo, grid(Bm, pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True))


# ---------------------------------------------------------------- readings and events (no outcome)
def rmean(x, n, g, ns, minc):
    """Mean of the finite x over the last n rows, when the window sits in one group, has >= minc finite values and spans <= 2x its nominal time."""
    x = np.asarray(x, float); fin = np.isfinite(x)
    cs = np.r_[0.0, np.cumsum(np.where(fin, x, 0.0))]; cf = np.r_[0, np.cumsum(fin)]
    i = np.arange(len(x)); j = i - n + 1; jj = np.clip(j, 0, None)
    cnt = cf[i + 1] - cf[jj]
    ok = (j >= 0) & (g[jj] == g) & (cnt >= minc) & (ns - ns[jj] <= 2 * n * NS_B)
    return np.where(ok, (cs[i + 1] - cs[jj]) / np.maximum(cnt, 1), np.nan)


def lag(x, k, g, ns):
    """x k rows earlier when that row is in the same group and exactly k x 10 s earlier, else NaN."""
    out = np.full(len(x), np.nan)
    out[k:] = np.where((g[k:] == g[:-k]) & (ns[k:] - ns[:-k] == k * NS_B), x[:-k], np.nan)
    return out


def readings(G):
    G = G.sort_values('ns').reset_index(drop=True)
    G['part'] = DA.part_of(G.clock.to_numpy())
    g = pd.factorize(G.trade_date)[0] * 2 + (G.part == 'RTH').to_numpy(int)
    ns = G.ns.to_numpy()
    G['_g'] = g
    tight = np.isfinite(lag(np.ones(len(G)), WIN_B - 1, g, ns))                 # the 3 buckets are consecutive 10-s steps of one group
    net = np.where(tight, W.roll(G.sv.to_numpy(float), WIN_B, g), np.nan)
    ntr = np.where(tight, W.roll(G.n.to_numpy(float), WIN_B, g), np.nan)
    px = pd.Series(np.where(G.n.to_numpy(float) > 0, G.close.to_numpy(float), np.nan)).groupby(g).ffill().to_numpy()
    px = np.where(G.bad.to_numpy(), np.nan, px)                                 # last traded price; none inside a bad minute
    disp = px - lag(px, WIN_B, g, ns)
    ref = lambda v: lag(rmean(v, REF_B, g, ns, REF_B // 2), WIN_B, g, ns)       # noqa: E731  20 minutes ending BEFORE the 30-s window
    with np.errstate(invalid='ignore', divide='ignore'):
        G['net'], G['px'] = net, px
        G['relnet'] = np.abs(net) / ref(np.abs(net))
        G['speed'] = ntr / ref(ntr)
        G['dn'] = np.sign(net) * disp / ref(np.abs(disp))
    return G.replace([np.inf, -np.inf], np.nan)


def events(G):
    """(readings frame, events): stalled big pushes ('F') and ordinary-progress big pushes ('C'). No outcome."""
    R = readings(G)
    big = (R.relnet >= Q.prior_quantiles(R, 'relnet', [BIG_PCT])[:, 0]) & (R.net != 0) & R.dn.notna()
    R['dn_big'] = R.dn.where(big)
    dq = Q.prior_quantiles(R, 'dn_big', [STALL_PCT, C_LO, C_HI])
    fast = (R.speed >= Q.prior_quantiles(R, 'speed', [FAST_PCT])[:, 0]).to_numpy()
    kinds = {'F': big & (R.dn <= dq[:, 0]), 'C': big & (R.dn >= dq[:, 1]) & (R.dn <= dq[:, 2])}
    ns, g = R.ns.to_numpy(), R._g.to_numpy()
    out = []
    for kind, m in kinds.items():
        keep, last = [], {}
        for i in np.flatnonzero(m.to_numpy()):
            if g[i] in last and ns[i] - last[g[i]] < REFRACT_MIN * NS_MIN:
                continue
            last[g[i]] = ns[i]; keep.append(i)
        T = R.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'contract', 'adr', 'net', 'relnet', 'dn', 'speed']].copy()
        T['i'], T['kind'], T['fast'] = keep, kind, fast[keep]
        out.append(T)
    T = pd.concat(out, ignore_index=True)
    T['push'] = np.sign(T.net).astype(int)
    T['s'] = -T.push                                                            # FADE the pushed side
    return R, T


def add_outcome(R, T):
    """Entry = open of the first traded bucket LAT_B..LAT_B+5 rows after the event row (same group, <= 70 s later). Exit per horizon h =
    last traded price at the bucket that ends h minutes after the entry bucket starts (same group, grid present within the last minute)."""
    ns, g, n, opn, px = R.ns.to_numpy(), R._g.to_numpy(), R.n.to_numpy(float), R.open.to_numpy(float), R.px.to_numpy(float)
    i = T.i.to_numpy(); N = len(R)
    k = np.full(len(T), -1)
    for o in range(LAT_B, LAT_B + 6):
        c = np.clip(i + o, 0, N - 1)
        ok = (k < 0) & (i + o < N) & (g[c] == g[i]) & (ns[c] - ns[i] <= 7 * NS_B) & (n[c] > 0) & np.isfinite(opn[c])
        k = np.where(ok, c, k)
    has = k >= 0; kk = np.clip(k, 0, None)
    entry = np.where(has, opn[kk], np.nan)
    T = T.assign(entry=entry, entry_ns=np.where(has, ns[kk], -1))
    for h in HS:
        tgt = ns[kk] + h * NS_MIN - NS_B
        e = np.clip(np.searchsorted(ns, tgt, side='right') - 1, 0, N - 1)
        ok = has & (g[e] == g[kk]) & (ns[e] >= tgt - NS_MIN) & (e > kk)
        pts = np.where(ok, T.s.to_numpy() * (px[e] - entry), np.nan)
        T[f'pts{h}'], T[f'r{h}'] = pts, pts / T.adr.to_numpy(float)
    T['usd'] = 2 * (T[f'pts{H}'] - Q.COST)                                      # MNQ $2 / pt after 2 ticks + fee (hr-005)
    return T


def process(root, with_outcome):
    out = []
    for lo, G in chunks(root):
        R, T = events(G)
        T = T[T.trade_date >= lo]
        out.append(add_outcome(R, T) if with_outcome else T)
        print(root, lo, len(T), flush=True)
        del R, G; gc.collect()
    return pd.concat(out, ignore_index=True).drop(columns='i')


def counts(T):
    return {p: {k: dict(n=int(len(X)), days=int(X.trade_date.nunique()), buy_push=int((X.push == 1).sum()), sell_push=int((X.push == -1).sum()),
                        fast=int(X.fast.sum()), per_year={str(y): int(n) for y, n in X.trade_date.dt.year.value_counts().sort_index().items()})
                for k, X in ((k, T[(T.part == p) & (T.kind == k)]) for k in ('F', 'C'))} for p in ('RTH', 'GLX')}


def count_stage():
    out = {root: counts(process(root, False)) for root in ('NQ', 'ES')}
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES every trade on a 10-second grid {EXPLORE[0]}..{EXPLORE[1]}', kind='EXPLORE', tests=4,
        label='Stalled push in 30 seconds (article absorption ratio): fade top-1% aggressor flow with bottom-decile progress, 5-min exit; T1 fade > 0, T2 vs ordinary-progress control (RTH, Globex)',
        script='scripts/edge_plan/stalled_push.py', prereg=PREREG, claimSlug=FAMILY, ref='stalled_push_30s_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def effect(X, kind, col=f'r{H}'):
    """T1: mean fade return (ADR20) of stalled pushes. T2: stalled minus ordinary-progress controls. Event-weighted, day-block bootstrap."""
    Fd, Cd = X[(X.kind == 'F') & X[col].notna()], X[(X.kind == 'C') & X[col].notna()]
    if len(Fd) < 2 or (kind == 'T2' and len(Cd) < 2):
        return float('nan'), np.array([np.nan])
    if kind == 'T1':
        return float(Fd[col].mean()), Q.boot_mean(Fd[col].to_numpy(float), Fd.trade_date.to_numpy(), seed=SEED)
    from zlookback import boot_diff
    return float(Fd[col].mean() - Cd[col].mean()), boot_diff(Fd.trade_date.to_numpy(), Fd[col].to_numpy(float), Cd.trade_date.to_numpy(), Cd[col].to_numpy(float), seed=SEED)


def tests(N, E):
    res, col = {}, f'r{H}'
    for p in ('RTH', 'GLX'):
        X, Y = N[(N.part == p) & N[col].notna()], E[(E.part == p) & E[col].notna()]
        Fd = X[X.kind == 'F']
        for kind in ('T1', 'T2'):
            eff_, m = effect(X, kind)
            eras = {k: effect(X[(X.trade_date >= lo) & (X.trade_date <= hi)], kind)[0] for k, lo, hi in ERAS}
            by = {k: [int((X.kind == k).sum()), float(X[X.kind == k].usd.mean()), float(X[X.kind == k].pts5.mean())] for k in ('F', 'C')}
            mm = Q.boot_mean(Fd[col].to_numpy(float), Fd.trade_date.dt.to_period('M').astype(str).to_numpy(), seed=SEED) if kind == 'T1' else None
            res[f'{kind}_{p}'] = dict(
                effect=eff_, ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=W.pval(m), eras=eras, es=effect(Y, kind)[0],
                mde=2.49 * float(np.std(m)), by_kind=by, p_month=(W.pval(mm) if mm is not None else None),
                money_ok=bool(by['F'][1] > 0 if kind == 'T1' else by['F'][1] > by['C'][1]),
                horizons={f'{h}m': [float(X[X.kind == k][f'pts{h}'].mean()) for k in ('F', 'C')] for h in HS},
                by_push={('buyers stalled (short)' if k == 1 else 'sellers stalled (long)'): [int(len(g)), float(g.pts5.mean()), float(g.usd.mean())] for k, g in Fd.groupby('push')},
                by_speed={('tape-speed surge' if k else 'ordinary speed'): [int(len(g)), float(g.pts5.mean()), float(g.usd.mean())] for k, g in Fd.groupby('fast')})
    adj = V.holm([r['p'] for r in res.values()])
    for r, a in zip(res.values(), adj):
        r['holm'] = float(a)
        r['lead'] = bool(a < 0.10 and r['effect'] > 0 and min(r['eras'].values()) > 0 and r['es'] > 0 and r['money_ok'])
    return res


def main_run():
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and not os.path.exists(os.path.join(OUT, 'result.json')):
        # Operational resume (added 2026-12-04 17:10 after the memory guard stopped the first attempt in pass 2, nothing read or saved):
        # the look is already in the ledger, so the outcome pass runs under it and no second look is logged.
        print('resuming under', open(mk).read().strip(), flush=True)
    else:
        cs = {r: counts(process(r, False)) for r in ('NQ', 'ES')}                # pass 1: events only, so the look is logged before any outcome
        look = log_look(cs); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    Ts = {}
    for r in ('NQ', 'ES'):
        Ts[r] = process(r, True)
        Ts[r].to_parquet(os.path.join(OUT, f'events_{r}.parquet'))
    res = tests(Ts['NQ'], Ts['ES'])
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k, r in res.items():
        print(f"{k}: effect {r['effect']:+.5f} ADR20 [90% {r['ci90'][0]:+.5f}, {r['ci90'][1]:+.5f}] p {r['p']:.4f} Holm {r['holm']:.3f} month-p {r['p_month']} | eras "
              f"{json.dumps({e: round(v, 5) for e, v in r['eras'].items()})} ES {r['es']:+.5f} | MDE {r['mde']:.5f} | [N, $/trade, pts] {r['by_kind']} | pts F,C by horizon {r['horizons']} | "
              f"{r['by_push']} | {r['by_speed']} | LEAD {r['lead']}")


# ---------------------------------------------------------------- selftest (synthetic only)
def ssynth(n_days, seed, plant=0, lam=0.02):
    """RTH-only 10-s grid: net aggressor flow sv ~ N(0, 10) per bucket; price change = lam x sv + noise. plant = planted stalled pushes per
    day: 30 s of heavy buying (+80 a bucket) while price slips 0.3 a bucket, then 5 minutes of falling 0.3 a bucket."""
    rng = np.random.default_rng(seed); nb = 2340; n = n_days * nb
    sv = rng.normal(0, 10, n).round(); r = lam * sv + rng.normal(0, 0.5, n)
    for d in range(n_days):
        for m0 in d * nb + rng.choice(np.arange(300, 2100, 100), plant, replace=False) + int(rng.integers(0, 50)) if plant else ():
            sv[m0:m0 + 3] = 80; r[m0:m0 + 3] = -0.3; r[m0 + 3:m0 + 33] -= 0.3
    c = 20000.0 + np.cumsum(r); o = np.r_[20000.0, c[:-1]]
    days = pd.bdate_range('2024-01-02', periods=n_days)
    t0 = np.repeat([pd.Timestamp(d.strftime('%Y-%m-%d') + ' 09:30', tz=DA.ET).tz_convert('UTC').as_unit('ns').value for d in days], nb)
    i = np.tile(np.arange(nb), n_days)
    return pd.DataFrame({'ns': t0 + i * NS_B, 'trade_date': np.repeat(days, nb), 'clock': 571 + i // 6, 'contract': 'NQH24', 'adr': 300.0, 'bad': False,
                         'open': o, 'high': np.maximum(o, c), 'low': np.minimum(o, c), 'close': c, 'vol': np.abs(sv) + 5, 'sv': sv, 'n': 5.0})


def selftest():
    A = bucket_agg(np.array([1, 2, 11, 25, 61]) * 1_000_000, np.array([100.0, 100.25, 100.5, 100.0, 101.0]), np.array([2, 1, 3, 4, 5]), np.array([1, 1, -1, -1, 1]))
    assert list(A.b) == [0, 1, 2, 6] and list(A.sv) == [3, -3, -4, 5] and list(A.open) == [100.0, 100.5, 100.0, 101.0] and list(A.close) == [100.25, 100.5, 100.0, 101.0] and list(A.n) == [2, 1, 1, 1]
    Bm = pd.DataFrame({'ns': [0, NS_MIN], 'trade_date': pd.Timestamp('2024-01-02'), 'clock': [571, 572], 'contract': ['NQH24', 'NQM24'], 'adr': 300.0})
    Gd = grid(Bm, A.assign(code='NQH24'))
    assert len(Gd) == 12 and list(Gd.sv[:6]) == [3, -3, -4, 0, 0, 0] and Gd.bad[6:].all() and Gd.sv[6:].isna().all() and not Gd.bad[:6].any()
    print('S1 trade -> 10-s buckets -> grid ok (other-contract minute has no reading)')
    G = ssynth(60, 1); R1 = readings(G); i0 = 59 * 2340 + 1200
    G2 = G.copy(); late = G2.ns > G.ns.iloc[i0]
    G2.loc[late, ['sv', 'n']] *= 7; G2.loc[late, PX] += 50
    R2 = readings(G2); cols = ['net', 'relnet', 'speed', 'dn']
    assert np.allclose(R1[cols].iloc[:i0 + 1].to_numpy(float), R2[cols].iloc[:i0 + 1].to_numpy(float), equal_nan=True) and R1[cols].iloc[i0 - 5:i0 + 1].notna().all().all()
    print('S2 causal ok')
    R, T = events(ssynth(150, 2)); T = add_outcome(R, T)
    f, c = T[T.kind == 'F'], T[T.kind == 'C']
    assert (T.entry_ns[T.entry.notna()] - T.ns[T.entry.notna()] >= LAT_B * NS_B).all()
    pf = W.pval(Q.boot_mean(f.r5.dropna().to_numpy(float), f.trade_date[f.r5.notna()].to_numpy()))
    print('S3 null: stalled %d (fade %+.2f pt, p %.3f), controls %d (%+.2f pt)' % (len(f), f.pts5.mean(), pf, len(c), c.pts5.mean()))
    assert len(f) > 100 and len(c) > 100 and abs(f.pts5.mean()) < 0.6 and abs(c.pts5.mean()) < 0.6 and 0.01 < pf < 0.99
    P = ssynth(150, 3, plant=1); R, T = events(P); T = add_outcome(R, T)
    f = T[(T.kind == 'F') & T.r5.notna()]; m = Q.boot_mean(f.r5.to_numpy(float), f.trade_date.to_numpy())
    print('S4 planted: stalled %d, buyers-stalled share %.2f, fade %+.2f pt, p %.4f' % (len(f), (f.push == 1).mean(), f.pts5.mean(), W.pval(m)))
    assert f.pts5.mean() > 2.0 and W.pval(m) < 0.01 and (f.push == 1).mean() > 0.6
    days = sorted(P.trade_date.unique()); _, Tb = events(P[P.trade_date >= days[60]])
    key = lambda X: sorted(zip(X.ns[X.trade_date >= days[125]], X.kind[X.trade_date >= days[125]]))   # noqa: E731
    assert key(T) == key(Tb) and len(key(T)) > 20
    print('S5 chunk-independent: the same events from a frame that starts 65 sessions earlier as from the whole history')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['buckets', 'selftest', 'count', 'run'])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    {'buckets': buckets, 'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
