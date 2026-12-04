"""Quiet market wakes up: does a burst out of QUIET carry on? (register row 284, FROZEN prereg docs/QUIET_WAKEUP_PREREG_20261204.md, family / claim
quiet_wakeup_20261204). User 2026-12-04 after the ~850-pt overnight drop: "maybe in that stillness is where the signal is before the break";
"prices sort of moving laxily and then eventually it just picks up relative to what it was doing just before that"; "measure it ... through
standard deviation so that you can just measure that type of signal in any condition". The market itself (hr-057), not setup fires.
Every reading is in units of the market's OWN current noise, so it means the same on a quiet night and a busy afternoon:
  noise   sigma_t = sqrt(EWMA of squared 1-min close changes, half-life 60 min), from bars up to t-15 only (the burst never inflates its own
          yardstick); reset at each session part (RTH 09:30-16:00 / Globex), >= 30 bars.
  score   z15 = (close_t - close_t-15) / (sigma_t x sqrt(15))   (about N(0,1) when nothing is happening, in any regime: selftest)
  straight eff = |close_t - close_t-15| / sum |1-min changes| over the 15 bars   (a random walk ~ 0.26; a straight line = 1)
  quiet   q = sigma_t / its median at the same clock minute over the prior 20 sessions (>= 10)
WAKE-UP (trigger) at the close of bar t: |z15| at or above the 99th percentile AND eff at or above the 90th percentile of the prior 20
sessions' 1-minute readings in the same part (hr-003: rolling, no fixed numbers); then no new trigger in that part for 60 minutes.
ORIGIN: QUIET = q in the bottom third, BUSY = top third, of the prior 20 sessions' q readings (same part); MID otherwise.
RIDE: enter at the next bar's open in the burst's direction; first passage within 120 min of +0.25 ADR20 (RIDE) vs -0.25 ADR20 (FAIL);
ride_a = +1 / -1 / 0 (tie or neither); $ = first barrier (gap fills at the open, cv-030) or the 120-min close, minus 1 tick each side and
Lucid's $1 (drop_anticipation.first_passage, hr-022).
Stages: selftest | count (triggers only, no outcome) | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/quiet_wakeup.py <stage>"""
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
import drop_anticipation as DA  # noqa: E402

FAMILY = 'quiet_wakeup_20261204'
PREREG = 'docs/QUIET_WAKEUP_PREREG_20261204.md'
EXPLORE = ('2016-09-09', '2025-05-16')      # sealed year after it, vault before it: neither read
RECENT = ('2026-06-15', '2026-12-03')       # descriptive only
HALVES_AT = '2021-01-01'
HL, MINB, W, REFRACT, NREF, MINREF = 60, 30, 15, 60, 20, 10
Z_PCT, E_PCT, Q_LO, Q_HI = 0.99, 0.90, 1 / 3, 2 / 3
COST = 2 * DA.TICK + DA.FEE_PTS              # 1.0 NQ pt round trip
FLOOR = 0.05
SEED = 284_001
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'quiet_wakeup')
NS_MIN = DA.NS_MIN


def readings(B):
    """B: DA.minutes() frame (sorted). Adds part, sigma, z15, eff, sig_prev45 per bar; per (trade_date, part) group, same contract."""
    B = B.copy()
    B['part'] = DA.part_of(B.clock.to_numpy())
    g = pd.Series(pd.factorize(B.trade_date)[0] * 2 + (B.part == 'RTH').to_numpy(int), index=B.index)   # unit-safe group id (cv-135)
    newc = (B.contract != B.contract.shift()) | (g != g.shift())
    r = B.close.diff().where(~newc)
    B['_g'] = g
    B['_r'] = r
    ew = (r ** 2).groupby(g).transform(lambda s: s.ewm(halflife=HL, min_periods=MINB).mean())
    sig = np.sqrt(ew.groupby(g).shift(W))
    c = B.close
    mv = c - c.groupby(g).shift(W)
    path = r.abs().groupby(g).transform(lambda s: s.rolling(W, min_periods=W).sum())
    # a window that crosses a contract change has a NaN change inside -> path NaN -> no reading
    B['sigma'] = sig
    B['z15'] = mv / (sig * np.sqrt(W))
    B['eff'] = (mv.abs() / path).where(path > 0)
    B['sig_prev45'] = sig.groupby(g).shift(45)
    return B


def same_clock_q(B):
    X = B.pivot_table(index='trade_date', columns='clock', values='sigma', aggfunc='last').sort_index()
    ref = X.rolling(NREF, min_periods=MINREF).median().shift(1).stack()
    return B.sigma.to_numpy() / ref.reindex(pd.MultiIndex.from_arrays([B.trade_date, B.clock])).to_numpy(float)


def prior_quantiles(B, col, qs):
    """For every bar: the quantiles qs of `col` over the prior 20 trade dates' readings in the same part (>= 10 dates), else NaN."""
    D = B[['trade_date', 'part', col]].dropna()
    by = {k: g[col].to_numpy() for k, g in D.groupby(['trade_date', 'part'])}
    days = sorted(B.trade_date.unique())
    pos = {d: i for i, d in enumerate(days)}
    out = np.full((len(B), len(qs)), np.nan)
    for (d, p), idx in B.groupby(['trade_date', 'part']).indices.items():
        prior = [by[(q, p)] for q in days[max(0, pos[d] - NREF):pos[d]] if (q, p) in by]
        if len(prior) >= MINREF:
            out[idx] = np.quantile(np.concatenate(prior), qs)
    return out


def adr20(B):
    d = B.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'))
    return (d.h - d.l).rolling(20, min_periods=20).mean().shift(1)


def triggers(B):
    """Wake-up triggers (no outcome). Returns one row per trigger with the reading and origin state."""
    B = readings(B)
    B['q'] = same_clock_q(B)
    zt = prior_quantiles(B.assign(az=B.z15.abs()), 'az', [Z_PCT])[:, 0]
    et = prior_quantiles(B, 'eff', [E_PCT])[:, 0]
    qq = prior_quantiles(B, 'q', [Q_LO, Q_HI])
    cand = (B.z15.abs() >= zt) & (B.eff >= et) & np.isfinite(qq[:, 0]) & B.q.notna()
    idx = np.flatnonzero(cand.to_numpy())
    keep, last = [], {}
    ns, g = B.ns.to_numpy(), B._g.to_numpy()
    for i in idx:                                       # refractory: one trigger per burst (60 min, same part session)
        if g[i] in last and ns[i] - last[g[i]] < REFRACT * NS_MIN:
            continue
        last[g[i]] = ns[i]; keep.append(i)
    T = B.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'contract', 'close', 'sigma', 'z15', 'eff', 'q', 'sig_prev45']].copy()
    T['qlo'], T['qhi'] = qq[keep, 0], qq[keep, 1]
    T['origin'] = np.where(T.q <= T.qlo, 'QUIET', np.where(T.q >= T.qhi, 'BUSY', 'MID'))
    T['pin_drop'] = (T.origin == 'QUIET') & (T.sigma < T.sig_prev45)        # descriptive: noise was still falling into the burst
    T['s'] = np.sign(T.z15).astype(int)
    T['adr'] = adr20(B).reindex(T.trade_date).to_numpy(float)
    T['start_ns'] = T.ns + NS_MIN                                            # the next bar: entry at its open
    return T.reset_index(drop=True)


def ride(B, T):
    o = pd.Series(B.open.to_numpy(float), index=B.ns.to_numpy())
    entry = o.reindex(T.start_ns).to_numpy(float)
    ok0 = np.isfinite(entry)
    a_fp, pnl_s, tie = DA.first_passage(B, T.start_ns.to_numpy(), np.where(ok0, entry, 0.0), np.where(ok0, T.adr.to_numpy(float), np.nan))
    ok = ok0 & np.isfinite(pnl_s)                                           # no entry bar, no ADR20 yet, or no bars after: not a trade
    s = T.s.to_numpy()
    ra = np.where(ok, -s * a_fp, np.nan)
    pnl = np.where(s == -1, pnl_s, -pnl_s - 2 * COST)                       # long net = -(short gross) - cost (see selftest)
    return T.assign(entry=entry, ride_a=ra, usd=np.where(ok, 2 * pnl, np.nan), tie=tie)


def boot_mean(a, days, n=10000, seed=SEED):
    u, inv = np.unique(days, return_inverse=True)
    sm = np.bincount(inv, weights=a, minlength=len(u)); ct = np.bincount(inv, minlength=len(u)).astype(float)
    pk = np.random.default_rng(seed).integers(0, len(u), (n, len(u)))
    return sm[pk].sum(1) / np.maximum(ct[pk].sum(1), 1)


def effect(T, kind):
    """kind T1: mean ride_a of QUIET-origin triggers. T2: QUIET minus BUSY. Event-weighted, day-block bootstrap (the lesson of row 283)."""
    Qd, Bd = T[T.origin == 'QUIET'], T[T.origin == 'BUSY']
    if kind == 'T1':
        return float(Qd.ride_a.mean()), boot_mean(Qd.ride_a.to_numpy(float), Qd.trade_date.to_numpy())
    from zlookback import boot_diff
    return float(Qd.ride_a.mean() - Bd.ride_a.mean()), boot_diff(Qd.trade_date.to_numpy(), Qd.ride_a.to_numpy(float), Bd.trade_date.to_numpy(), Bd.ride_a.to_numpy(float), seed=SEED)


def tests(N, E, R):
    res = {}
    for p in ('RTH', 'GLX'):
        for kind in ('T1', 'T2'):
            X = N[N.part == p]
            eff_, m = effect(X, kind)
            h = [effect(X[X.trade_date < HALVES_AT], kind)[0], effect(X[X.trade_date >= HALVES_AT], kind)[0]]
            es = effect(E[E.part == p], kind)[0]
            rc = effect(R[R.part == p], kind)[0] if len(R) else float('nan')
            usd = {o: [int((X.origin == o).sum()), float(X[X.origin == o].usd.mean()), float(X[X.origin == o].ride_a.mean())] for o in ('QUIET', 'MID', 'BUSY')}
            money_ok = usd['QUIET'][1] > 0 if kind == 'T1' else usd['QUIET'][1] > usd['BUSY'][1]
            res[f'{kind}_{p}'] = dict(effect=eff_, ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=float((1 + np.sum(m <= 0)) / (len(m) + 1)),
                                      halves=h, es=es, recent=rc, mde=2.49 * float(np.std(m)), by_origin=usd, money_ok=bool(money_ok),
                                      quiet_by_dir={('up' if k == 1 else 'down'): [int(len(g)), float(g.ride_a.mean()), float(g.usd.mean())] for k, g in X[X.origin == 'QUIET'].groupby('s')},
                                      pin_drop=[int(X.pin_drop.sum()), float(X[X.pin_drop].ride_a.mean()), float(X[X.pin_drop].usd.mean())])
    adj = V.holm([r['p'] for r in res.values()])
    for r, a in zip(res.values(), adj):
        r['holm'] = float(a)
        r['lead'] = bool(a < 0.10 and r['effect'] >= FLOOR and min(r['halves']) > 0 and r['es'] > 0 and r['money_ok'])
    return res


def counts(T):
    out = {}
    for p in ('RTH', 'GLX'):
        X = T[T.part == p]
        out[p] = dict(triggers=len(X), days=int(X.trade_date.nunique()), **{o.lower(): int((X.origin == o).sum()) for o in ('QUIET', 'MID', 'BUSY')},
                      up=int((X.s == 1).sum()), down=int((X.s == -1).sum()), pin_drop=int(X.pin_drop.sum()),
                      per_year={str(y): int(n) for y, n in X.trade_date.dt.year.value_counts().sort_index().items()})
    return out


def build(root):
    B = DA.minutes(root)
    win = ((B.trade_date >= EXPLORE[0]) & (B.trade_date <= EXPLORE[1])) | ((B.trade_date >= RECENT[0]) & (B.trade_date <= RECENT[1]))
    B = B[win].reset_index(drop=True)
    return B, triggers(B)


def log_look(n):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES 1-min {EXPLORE[0]}..{EXPLORE[1]} (+ recent {RECENT[0]}..{RECENT[1]} descriptive)', kind='EXPLORE', tests=4,
        label='Quiet wakes up: noise-standardized bursts out of quiet vs busy, ride 0.25 ADR20 (RTH, Globex)', script='scripts/edge_plan/quiet_wakeup.py',
        prereg=PREREG, claimSlug=FAMILY, ref='quiet_wakeup_20261204_run1', notes=n)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def main_run():
    T = {}
    for r in ('NQ', 'ES'):
        _, T[r] = build(r)
    print(log_look({r: counts(T[r][T[r].trade_date <= EXPLORE[1]]) for r in T}))
    for r in ('NQ', 'ES'):
        B = DA.minutes(r)
        T[r] = ride(B, T[r]); del B
    os.makedirs(OUT, exist_ok=True)
    for r in T:
        T[r].to_parquet(os.path.join(OUT, f'triggers_{r}.parquet'))
    ex = lambda X: X[(X.trade_date <= EXPLORE[1]) & X.ride_a.notna()]  # noqa: E731
    rc = lambda X: X[(X.trade_date >= RECENT[0]) & X.ride_a.notna()]  # noqa: E731
    res = tests(ex(T['NQ']), ex(T['ES']), rc(T['NQ']))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k, r in res.items():
        print(f"{k}: effect {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} | halves {r['halves'][0]:+.3f}/{r['halves'][1]:+.3f} "
              f"ES {r['es']:+.3f} recent {r['recent']:+.3f} | MDE {r['mde']:.3f} | by origin [N, $/trade, ride_a] {r['by_origin']} | QUIET by dir {r['quiet_by_dir']} | pin drop {r['pin_drop']} | LEAD {r['lead']}")


def synth(n_days, sig_of_day, seed=0, bursts=None):
    """RTH-only synthetic minutes (decision clocks 09:31..15:59), random walk with a per-day noise level; bursts {day: [(minute, pts)]}."""
    rng = np.random.default_rng(seed); rows = []; px = 20000.0
    days = pd.bdate_range('2024-01-02', periods=n_days)
    for k, d in enumerate(days):
        step = rng.normal(0, sig_of_day(k), 389)
        for m0, pts in (bursts or {}).get(k, []):
            step[m0:m0 + 15] = pts / 15
        c = px + np.cumsum(step); px = c[-1]
        o = np.r_[c[0], c[:-1]]
        t0 = pd.Timestamp(d.strftime('%Y-%m-%d') + ' 09:30', tz=DA.ET).tz_convert('UTC').as_unit('ns').value
        for i in range(389):
            rows.append((t0 + i * NS_MIN, d, 571 + i, 'NQH24', o[i], max(o[i], c[i]) + 0.25, min(o[i], c[i]) - 0.25, c[i], 100))
    return pd.DataFrame(rows, columns=['ns', 'trade_date', 'clock', 'contract', 'open', 'high', 'low', 'close', 'volume'])


def selftest():
    B = synth(40, lambda k: 0.5 if k % 2 else 3.0, seed=1)
    R = readings(B); R = R[R.trade_date >= R.trade_date.unique()[5]]
    qd = R.assign(od=pd.factorize(R.trade_date)[0] % 2)
    s0, s1 = qd[qd.od == 0].z15.std(), qd[qd.od == 1].z15.std()
    assert 0.75 < s0 < 1.3 and 0.75 < s1 < 1.3, f'z15 about N(0,1) on quiet AND busy days ({s0:.2f} / {s1:.2f})'
    T = triggers(B)
    days = sorted(B.trade_date.unique()); quiet_days = set(days[1::2])
    tq, tb = int(T.trade_date.isin(quiet_days).sum()), int((~T.trade_date.isin(quiet_days)).sum())
    assert tq > 0 and tb > 0 and 0.4 < tq / tb < 2.5, f'triggers fire at a similar rate in quiet and busy regimes ({tq} / {tb})'
    B = synth(26, lambda k: 1.0, seed=2, bursts={25: [(200, 60.0), (230, 60.0)]})
    T = triggers(B); T = T[T.trade_date == T.trade_date.max()]
    hit = T[(T.clock >= 571 + 200) & (T.clock <= 571 + 216)]
    assert len(hit) == 1 and int(hit.s.iloc[0]) == 1, 'the straight +60-pt burst triggers once, upward'
    t1 = int(hit.clock.iloc[0])
    assert not ((T.clock > t1) & (T.clock < t1 + REFRACT)).any(), 'no second trigger inside 60 minutes (the 2nd burst 30 min later is the same episode)'
    B2 = B.copy(); late = B2.ns > int(hit.ns.iloc[0]); B2.loc[late, ['open', 'high', 'low', 'close']] = 1.0
    R1, R2 = readings(B), readings(B2); i = int(np.flatnonzero(B.ns.to_numpy() == int(hit.ns.iloc[0]))[0])
    assert np.allclose(R1.loc[i, ['z15', 'eff', 'sigma']].to_numpy(float), R2.loc[i, ['z15', 'eff', 'sigma']].to_numpy(float)), 'no reading sees later bars'
    Rd = ride(B, hit)
    adr = float(hit.adr.iloc[0])
    assert Rd.ride_a.iloc[0] == 1 and abs(Rd.usd.iloc[0] - 2 * (DA.K * adr - COST)) < 1e-6, 'a long ride that reaches +0.25 ADR20 pays k x ADR20 less the round trip'
    Bn = synth(300, lambda k: 0.5 if k % 2 else 3.0, seed=3); Tn = ride(Bn, triggers(Bn)); Tn = Tn[Tn.ride_a.notna()]
    assert len(Tn) > 150 and abs(Tn.ride_a.mean()) < 0.15, f'random walk: bursts do not carry on by construction ({Tn.ride_a.mean():+.3f}, N {len(Tn)})'
    print('selftest: 7/7 pass')


SEALED = ('2025-05-17', '2026-06-14')
CHECK = os.path.join(OUT, 'sealed_check_ok.json')
EXPECT = {'RTH': (595, 0.08571428571428572), 'GLX': (257, 0.12840466926070038)}   # look 841, T1 QUIET N and mean ride


def evaluate(root, lo, hi):
    """The exact explore path (triggers -> ride) on one window; prior sessions for the rolling references come from before `lo`."""
    M = DA.minutes(root)
    B = M[(M.trade_date >= pd.Timestamp(lo) - pd.Timedelta(days=60)) & (M.trade_date <= hi)].reset_index(drop=True)
    T = triggers(B)
    T = T[(T.trade_date >= lo) & (T.trade_date <= hi)].reset_index(drop=True)
    T = ride(M, T)
    return T[T.ride_a.notna()]


def t1(T, part, seed=SEED):
    Q = T[(T.part == part) & (T.origin == 'QUIET')]
    if len(Q) < 2:
        return dict(n=len(Q))
    m = boot_mean(Q.ride_a.to_numpy(float), Q.trade_date.to_numpy(), seed=seed)
    g = Q[(Q.clock >= 480) & (Q.clock < 540)]
    return dict(n=len(Q), days=int(Q.trade_date.nunique()), effect=float(Q.ride_a.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))],
                p=float((1 + np.sum(m <= 0)) / (len(m) + 1)), usd=float(Q.usd.mean()), usd_median=float(Q.usd.median()),
                rides=int((Q.ride_a == 1).sum()), fails=int((Q.ride_a == -1).sum()),
                by_dir={('up' if k == 1 else 'down'): [int(len(x)), float(x.ride_a.mean()), float(x.usd.mean())] for k, x in Q.groupby('s')},
                h08=[int(len(g)), float(g.ride_a.mean()) if len(g) else None], all_origins={o: [int((T[T.part == part].origin == o).sum()), float(T[(T.part == part) & (T.origin == o)].ride_a.mean())] for o in ('QUIET', 'MID', 'BUSY')})


def file_hash():
    import hashlib
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()


def sealed_check():
    """cv-111 phase 2: the sealed code path, end to end, on the EXPLORE window must reproduce look 841's T1 numbers exactly. Separate command."""
    T = evaluate('NQ', EXPLORE[0], EXPLORE[1])
    got = {p: (t1(T, p)['n'], t1(T, p)['effect']) for p in ('RTH', 'GLX')}
    for p in ('RTH', 'GLX'):
        assert got[p][0] == EXPECT[p][0] and abs(got[p][1] - EXPECT[p][1]) < 1e-12, f'{p}: sealed path gives {got[p]}, look 841 gave {EXPECT[p]}'
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(hash=file_hash(), got=got, at=pd.Timestamp.now().isoformat()), open(CHECK, 'w'))
    print(f'sealed-path check PASSED on explore rows: {got} (script hash recorded)')


def sealed_run():
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ok.get('hash') != file_hash():
        raise SystemExit('REFUSED: run the separate `check` stage on this exact script first (cv-111)')
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.spendSealedLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]}', label='Quiet wake-up T1 (RTH, Globex) on the sealed year, frozen rule of look 841 (user go 2026-12-04)',
        script='scripts/edge_plan/quiet_wakeup.py', prereg=PREREG + '#9', claimSlug=FAMILY, ref='quiet_wakeup_20261204_sealed', tests=2)) + "); console.log('sealed look ' + id); process.exit(0); })")
    r = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit('SEALED SPEND FAILED, nothing read: ' + r.stderr[-500:])
    print(r.stdout.strip().split('\n')[-1])
    res = {}
    for root in ('NQ', 'ES'):
        T = evaluate(root, SEALED[0], SEALED[1])
        T.to_parquet(os.path.join(OUT, f'sealed_triggers_{root}.parquet'))
        res[root] = {p: t1(T, p) for p in ('RTH', 'GLX')}
    adj = V.holm([res['NQ'][p].get('p', 1.0) for p in ('RTH', 'GLX')])
    for p, a in zip(('RTH', 'GLX'), adj):
        r_ = res['NQ'][p]; r_['holm'] = float(a)
        r_['verdict'] = ('CONFIRMED' if r_.get('effect', 0) > 0 and r_.get('usd', 0) > 0 and a < 0.10 else
                         'CONSISTENT' if r_.get('effect', 0) > 0 and r_.get('usd', 0) > 0 else 'CONTRADICTED')
    json.dump(res, open(os.path.join(OUT, 'sealed_result.json'), 'w'), indent=1, default=str)
    for root in res:
        for p, r_ in res[root].items():
            print(root, p, json.dumps(r_, default=str))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run', 'check', 'sealed'])
    a = ap.parse_args()
    if a.stage == 'selftest':
        return selftest()
    if a.stage == 'count':
        out = {}
        for r in ('NQ', 'ES'):
            _, T = build(r)
            out[r] = {'explore': counts(T[T.trade_date <= EXPLORE[1]]), 'recent': counts(T[T.trade_date >= RECENT[0]])}
        os.makedirs(OUT, exist_ok=True)
        json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
        print(json.dumps(out, indent=1))
        return
    if a.stage == 'check':
        return sealed_check()
    if a.stage == 'sealed':
        return sealed_run()
    main_run()


if __name__ == '__main__':
    main()
