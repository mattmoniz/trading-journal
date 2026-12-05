"""Cumulative bought-at-ask versus sold-at-bid BEFORE a break (register row 293, FROZEN prereg docs/CUM_BEFORE_BREAK_PREREG_20261204.md,
family / claim cum_before_break_20261204). User 2026-12-04, after row 292's fixed one-day window showed nothing: "No we need to follow up
on it. Look at it cumulatively all the cumulative aggregate bid size vs ask sizes before it breaks. Something".
Anchor = the break itself (row 284's wake-up trigger, quiet_wakeup.triggers, unchanged). Read at the close of the bar 15 minutes before the
trigger bar, i.e. before the burst's own 15-minute window began. Cumulative reading over a lookback that ends there:
  CD = (contracts bought at the ask - contracts sold at the bid) / (both), from the per-minute sums of every trade (row 290's cache)
  lookbacks 60, 120 and 240 minutes (by the clock, across the Globex / RTH boundary) and the whole trade date so far (since 18:00).
ONE-SIDED = |CD| at or above the 66.7th percentile of the prior 20 sessions' readings for that lookback in the same part (hr-003).
H tests (does the build-up call the break): among breaks whose reading is one-sided, how often CD's side equals the break's direction.
RIDE test (a trade before anything has broken): any minute where the 240-minute CD is at or above its 99th / at or below its 1st
percentile AND the market is QUIET (row 284's quiet ratio in its bottom third); ride CD's side at the next bar's open with row 284's ride
(+-0.25 ADR20, 120 minutes, costs); 120-minute refractory. The same extreme in a BUSY market is the comparison.
Stages: selftest | count (events only) | run (logs ONE look first, hr-023) | paths (descriptive averages for the picture, after run).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/cum_before_break.py <stage>"""
import argparse
import gc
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
import ease_asym as EA  # noqa: E402
import slow_buildup as SB  # noqa: E402

FAMILY = 'cum_before_break_20261204'
PREREG = 'docs/CUM_BEFORE_BREAK_PREREG_20261204.md'
EXPLORE, ERAS, NS_MIN = Q.EXPLORE, W.ERAS, DA.NS_MIN
WINS, LEADB, SES_MIN = (60, 120, 240), 15, 60
KEYS = ['CD60', 'CD120', 'CD240', 'CDS']
ONE_PCT, EXT_LO, EXT_HI, REFRACT, FLOOR, HIT_FLOOR, SEED = 2 / 3, 0.01, 0.99, 120, 0.05, 0.03, 293_001
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'cum_before_break')


# ---------------------------------------------------------------- cumulative readings (no outcome)
def cum_readings(B):
    """Row 284's readings plus, for every minute, the cumulative bought-minus-sold share (CD) and the price change in ADR20 (PX) over each
    lookback ending at that bar's close. Lookbacks run by the clock over the continuous frame; a window needs half its minutes present."""
    R = W.readings_plus(B).reset_index(drop=True)
    ns = R.ns.to_numpy(); val = R.askv.notna().to_numpy()
    a, b = np.where(val, R.askv.to_numpy(float), 0.0), np.where(val, R.bidv.to_numpy(float), 0.0)
    cd, cv, cn = np.r_[0.0, np.cumsum(a - b)], np.r_[0.0, np.cumsum(a + b)], np.r_[0, np.cumsum(val)]
    con = R.contract.to_numpy(); r2 = np.r_[0.0, np.diff(R.close.to_numpy(float))]; r2[np.r_[True, con[1:] != con[:-1]]] = 0.0
    cr = np.r_[0.0, np.cumsum(r2)]
    R['adr'] = Q.adr20(R).reindex(R.trade_date).to_numpy(float)
    adr, i = R.adr.to_numpy(float), np.arange(len(R))

    def win(j, minc):
        den, cnt = cv[i + 1] - cv[j], cn[i + 1] - cn[j]
        ok = (cnt >= minc) & (den > 0)
        with np.errstate(invalid='ignore', divide='ignore'):
            return np.where(ok, (cd[i + 1] - cd[j]) / np.where(den > 0, den, 1.0), np.nan), np.where(ok, (cr[i + 1] - cr[j]) / adr, np.nan)
    for L in WINS:
        R[f'CD{L}'], R[f'PX{L}'] = win(np.searchsorted(ns, ns - L * NS_MIN, 'right'), L // 2)
    R['CDS'], R['PXS'] = win(pd.Series(i).groupby(R.trade_date.to_numpy()).transform('min').to_numpy(), SES_MIN)
    for k in KEYS:                                                            # ONE-SIDED: |CD| in the top third of the prior 20 sessions (same part)
        R['one_' + k] = (R[k].abs() >= Q.prior_quantiles(R.assign(_a=R[k].abs()), '_a', [ONE_PCT])[:, 0]).to_numpy()
    return R


def break_table(R, T):
    """Every wake-up trigger with the cumulative readings at the close of the bar 15 minutes before its trigger bar."""
    ns = R.ns.to_numpy(); t = T.ns.to_numpy() - LEADB * NS_MIN
    ri = np.clip(np.searchsorted(ns, t), 0, len(ns) - 1); ok = ns[ri] == t
    X = T[['ns', 'trade_date', 'part', 's', 'origin', 'z15', 'sigma', 'adr']].copy().reset_index(drop=True)
    X['burst'] = X.z15.abs() * X.sigma * np.sqrt(15) / X.adr                  # size of the 15-minute burst itself, in ADR20
    X['ri'] = np.where(ok, ri, -1)
    for k in KEYS:
        X[k] = np.where(ok, R[k].to_numpy(float)[ri], np.nan)
        X['PX' + k[2:]] = np.where(ok, R['PX' + k[2:]].to_numpy(float)[ri], np.nan)
        X['one_' + k] = np.where(ok, R['one_' + k].to_numpy()[ri], False)
    return X


def ride_events(R):
    """Minutes where the 240-minute CD is extreme (top / bottom 1 percent of the prior 20 sessions, same part) in a QUIET ('Q', quiet ratio
    in its bottom third) or a BUSY ('B', top third) market; one per 120 minutes per (trade date, part, kind). Direction = CD's side."""
    qs = Q.prior_quantiles(R, 'CD240', [EXT_LO, EXT_HI]); ql = Q.prior_quantiles(R, 'q', [1 / 3, 2 / 3])
    cd, q = R.CD240.to_numpy(float), R.q.to_numpy(float)
    with np.errstate(invalid='ignore'):
        s = np.where(cd >= qs[:, 1], 1, np.where(cd <= qs[:, 0], -1, 0))
        kinds = {'Q': (s != 0) & (q <= ql[:, 0]), 'B': (s != 0) & (q >= ql[:, 1])}
    ns, g = R.ns.to_numpy(), R._g.to_numpy()
    out = []
    for kind, m in kinds.items():
        keep, last = [], {}
        for i in np.flatnonzero(m):
            if g[i] in last and ns[i] - last[g[i]] < REFRACT * NS_MIN:
                continue
            last[g[i]] = ns[i]; keep.append(i)
        T = R.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'contract', 'adr', 'CD240', 'PX240', 'q']].copy()
        T['kind'], T['s'] = kind, s[keep]
        out.append(T)
    T = pd.concat(out, ignore_index=True)
    T['with_price'] = np.sign(T.PX240) == T.s                                 # price had already gone the flow's way over the 4 hours
    T['start_ns'] = T.ns + NS_MIN
    return T


def counts(X, T):
    return {p: dict(breaks=int((X.part == p).sum()), with_reading={k: int(((X.part == p) & X[k].notna()).sum()) for k in KEYS},
                    one_sided={k: int(((X.part == p) & X['one_' + k]).sum()) for k in KEYS},
                    quiet_origin=int(((X.part == p) & (X.origin == 'QUIET')).sum()),
                    ride_events_quiet=int(((T.part == p) & (T.kind == 'Q')).sum()), ride_events_busy=int(((T.part == p) & (T.kind == 'B')).sum()),
                    ride_quiet_per_year={str(y): int(n) for y, n in T[(T.part == p) & (T.kind == 'Q')].trade_date.dt.year.value_counts().sort_index().items()})
            for p in ('RTH', 'GLX')}


def prep(root):
    B = EA.frame(root); R = cum_readings(B)
    return B, R, break_table(R, Q.triggers(B)), ride_events(R)


def count_stage():
    out = {}
    for root in ('NQ', 'ES'):
        B, R, X, T = prep(root)
        out[root] = dict(with_ticks=float(B.askv.notna().mean()), **counts(X, T))
        del B, R; gc.collect()
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES 1-min bars + per-minute bought-at-ask / sold-at-bid sums {EXPLORE[0]}..{EXPLORE[1]}', kind='EXPLORE', tests=6,
        label='Cumulative bought-at-ask vs sold-at-bid before a break: side of the 240-minute and trade-date-so-far totals vs the direction of row 284 triggers (one-sided third; RTH, Globex) and a ride of the extreme 240-minute total in a quiet market; two-sided',
        script='scripts/edge_plan/cum_before_break.py', prereg=PREREG, claimSlug=FAMILY, ref='cum_before_break_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def hit_rows(X, key, one=True):
    Z = X[X[key].notna() & (X[key] != 0)]
    if one:
        Z = Z[Z['one_' + key].astype(bool)]
    return Z, (np.sign(Z[key]) == Z.s).to_numpy(float)


def nh(Z, key):
    return [int(len(Z)), float((np.sign(Z[key]) == Z.s).mean()) if len(Z) else float('nan')]


def h_stat(X, Y, key):
    Z, h = hit_rows(X, key); p, ci, sd = SB.boot_p(h - 0.5, Z.trade_date)
    px = 'PX' + key[2:]; b3 = X.burst.quantile(2 / 3)
    return dict(effect=float(h.mean() - 0.5), hit=float(h.mean()), ci90=ci, p=p, n=int(len(Z)), mde=2.80 * sd, eras=SB.era_means(Z.trade_date, h - 0.5),
                es=float(hit_rows(Y, key)[1].mean() - 0.5), all_breaks=nh(hit_rows(X, key, one=False)[0], key),
                by_origin={o: nh(Z[Z.origin == o], key) for o in ('QUIET', 'MID', 'BUSY')},
                by_burst={'largest third of bursts': nh(Z[Z.burst >= b3], key), 'the rest': nh(Z[Z.burst < b3], key)},
                by_price={'price had gone with the flow': nh(Z[np.sign(Z[px]) == np.sign(Z[key])], key), 'price flat or against (absorbed)': nh(Z[np.sign(Z[px]) != np.sign(Z[key])], key)},
                by_break={'up-breaks': nh(Z[Z.s == 1], key), 'down-breaks': nh(Z[Z.s == -1], key)},
                other_lookbacks={k: dict(one_sided=nh(hit_rows(X, k)[0], k), all=nh(hit_rows(X, k, one=False)[0], k)) for k in KEYS})


def trio(Z):
    return [int(len(Z)), float(Z.ride_a.mean()) if len(Z) else float('nan'), float(Z.usd.mean()) if len(Z) else float('nan')]


def ride_stat(Tx, Ty):
    Z, Bz = Tx[Tx.kind == 'Q'], Tx[Tx.kind == 'B']
    m = Q.boot_mean(Z.ride_a.to_numpy(float), Z.trade_date.to_numpy(), seed=SEED)
    mm = Q.boot_mean(Z.ride_a.to_numpy(float), Z.trade_date.dt.to_period('M').astype(str).to_numpy(), seed=SEED)
    return dict(effect=float(Z.ride_a.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=max(EA.two_sided(m), EA.two_sided(mm)),
                n=int(len(Z)), days=int(Z.trade_date.nunique()), usd=float(Z.usd.mean()), usd_rev=float(Z.usd_rev.mean()), mde=2.80 * float(np.std(m)),
                eras=SB.era_means(Z.trade_date, Z.ride_a), es=float(Ty[Ty.kind == 'Q'].ride_a.mean()), busy_market=trio(Bz),
                by_side={'buyers lead (long)': trio(Z[Z.s == 1]), 'sellers lead (short)': trio(Z[Z.s == -1])},
                by_price={'price had gone with the flow': trio(Z[Z.with_price]), 'price flat or against (absorbed)': trio(Z[~Z.with_price])})


def tests(Xn, Xe, Tn, Te):
    res = {}
    for p in ('RTH', 'GLX'):
        res[f'H240_{p}'] = h_stat(Xn[Xn.part == p], Xe[Xe.part == p], 'CD240')
        res[f'HSES_{p}'] = h_stat(Xn[Xn.part == p], Xe[Xe.part == p], 'CDS')
        res[f'RIDE_{p}'] = ride_stat(Tn[Tn.part == p], Te[Te.part == p])
    for (k, r), a in zip(res.items(), V.holm([r['p'] for r in res.values()])):
        sg = np.sign(r['effect']); same = all(np.sign(v) == sg for v in r['eras'].values()) and np.sign(r['es']) == sg
        r['holm'] = float(a)
        if k[0] == 'H':
            r['pass'] = bool(a < 0.10 and abs(r['effect']) >= HIT_FLOOR and same)
        else:
            r['lead'] = bool(a < 0.10 and abs(r['effect']) >= FLOOR and same and (r['usd'] if sg > 0 else r['usd_rev']) > 0)
            r['direction'] = 'with the cumulative flow' if sg > 0 else 'against the cumulative flow'
    return res


def paths(R, X, L=240):
    """Descriptive, for the picture: the average build-up over the L minutes before the burst window, signed so that + = toward the way it
    broke. cd = cumulative (bought - sold) as a share of the window's volume; px = cumulative price change in ADR20."""
    ns = R.ns.to_numpy(); val = R.askv.notna().to_numpy()
    d = np.where(val, (R.askv - R.bidv).to_numpy(float), 0.0); v = np.where(val, (R.askv + R.bidv).to_numpy(float), 0.0)
    con = R.contract.to_numpy(); r2 = np.r_[0.0, np.diff(R.close.to_numpy(float))]; r2[np.r_[True, con[1:] != con[:-1]]] = 0.0
    out = {}
    groups = {'all breaks': np.ones(len(X), bool), 'out of a quiet market': (X.origin == 'QUIET').to_numpy(), 'one-sided build-up': X.one_CD240.astype(bool).to_numpy(),
              'largest third of bursts': (X.burst >= X.burst.quantile(2 / 3)).to_numpy()}
    for p in ('RTH', 'GLX'):
        acc = {g: [np.zeros(L + 1), np.zeros(L + 1), 0] for g in groups}
        for n, (ri, s, a, pt, c) in enumerate(zip(X.ri.to_numpy(), X.s.to_numpy(), X.adr.to_numpy(float), X.part.to_numpy(), X.CD240.to_numpy(float))):
            if pt != p or ri < 0 or not np.isfinite(c) or not a > 0:
                continue
            t0 = ns[ri] - L * NS_MIN; j = int(np.searchsorted(ns, t0, 'right')); tot = v[j:ri + 1].sum()
            if tot <= 0:
                continue
            off = ((ns[j:ri + 1] - t0) // NS_MIN).astype(int)
            cdp, pxp = np.full(L + 1, np.nan), np.full(L + 1, np.nan); cdp[0] = pxp[0] = 0.0
            cdp[off], pxp[off] = np.cumsum(d[j:ri + 1]) / tot, np.cumsum(r2[j:ri + 1]) / a
            cdp, pxp = pd.Series(cdp).ffill().to_numpy() * s, pd.Series(pxp).ffill().to_numpy() * s
            for g, m in groups.items():
                if m[n]:
                    acc[g][0] += cdp; acc[g][1] += pxp; acc[g][2] += 1
        out[p] = {g: dict(n=int(c), cd=(a_ / max(c, 1)).round(5).tolist(), px=(b_ / max(c, 1)).round(5).tolist()) for g, (a_, b_, c) in acc.items()}
    return out


def main_run():
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and not os.path.exists(os.path.join(OUT, 'result.json')):
        print('resuming under', open(mk).read().strip(), flush=True)           # the look is in the ledger and no outcome was saved: no second look
    else:
        look = log_look(json.load(open(os.path.join(OUT, 'counts.json')))); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    Xs, Ts = {}, {}
    for root in ('NQ', 'ES'):
        B, R, X, T = prep(root)
        Xs[root], Ts[root] = X, EA.with_rides(B, T)
        Xs[root].to_parquet(os.path.join(OUT, f'breaks_{root}.parquet')); Ts[root].to_parquet(os.path.join(OUT, f'rides_{root}.parquet'))
        if root == 'NQ':
            json.dump(paths(R, X), open(os.path.join(OUT, 'paths.json'), 'w'))
        del B, R; gc.collect()
    res = tests(Xs['NQ'], Xs['ES'], Ts['NQ'], Ts['ES'])
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    e3 = lambda d: json.dumps({k: round(v, 3) for k, v in d.items()})                   # noqa: E731
    for k, r in res.items():
        if k[0] == 'H':
            print(f"{k}: one-sided build-up matched the break {r['hit']:.3f} ({r['effect']:+.3f} vs a coin) [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} n {r['n']} "
                  f"MDE {r['mde']:.3f} eras {e3(r['eras'])} ES {r['es']:+.3f} | all breaks {r['all_breaks']} | origin {r['by_origin']} | burst {r['by_burst']} | {r['by_price']} | {r['by_break']} | "
                  f"lookbacks {r['other_lookbacks']} | PASS {r['pass']}")
        else:
            print(f"{k}: ride {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} n {r['n']} / {r['days']} d $ with {r['usd']:+.2f} / against {r['usd_rev']:+.2f} "
                  f"MDE {r['mde']:.3f} eras {e3(r['eras'])} ES {r['es']:+.3f} | busy market [n, ride, $] {r['busy_market']} | {r['by_side']} | {r['by_price']} | LEAD {r['lead']} ({r['direction']})")


# ---------------------------------------------------------------- selftest (synthetic only)
def csynth(n_days, seed, plant=False):
    """RTH-only GARCH minutes with bought / sold volume loosely tied to price. plant: on ~60% of days four hours of one-sided buying (or
    selling) in a quieter tape that price does not follow, then a burst that way."""
    rng = np.random.default_rng(seed); n = n_days * 389
    r, hs = W.garch(n, rng)
    sv = (10 * r / hs + rng.normal(0, 30, n)).round()
    for d in range(n_days if plant else 0):
        if rng.random() < 0.6:
            m0 = d * 389 + int(rng.integers(300, 350)); s = rng.choice([-1.0, 1.0])
            sv[m0 - 240:m0] += s * 25; r[m0 - 240:m0] *= 0.6; r[m0:m0 + 15] += s * 1.4 * hs[m0:m0 + 15]
    vol = np.abs(sv) + 100
    return W.bars_from(2.0 * r, n_days, seed=seed).assign(askv=(vol + sv) / 2, bidv=(vol - sv) / 2)


def selftest():
    B = csynth(40, 1); R = cum_readings(B); i = 39 * 389 + 330; ns = R.ns.to_numpy()
    M = (ns > ns[i] - 240 * NS_MIN) & (ns <= ns[i]); D = (R.trade_date == R.trade_date.iloc[i]).to_numpy() & (ns <= ns[i])
    cdb = lambda m: float((R.askv[m] - R.bidv[m]).sum() / (R.askv[m] + R.bidv[m]).sum())   # noqa: E731
    j = int(np.flatnonzero(M)[0])
    assert abs(R.CD240.iloc[i] - cdb(M)) < 1e-12 and abs(R.CDS.iloc[i] - cdb(D)) < 1e-12 and M.sum() == 240
    assert abs(R.PX240.iloc[i] - (R.close.iloc[i] - R.close.iloc[j - 1]) / R.adr.iloc[i]) < 1e-9
    print('S1 cumulative totals and price change exact against a brute-force recount (240 minutes; trade date so far)')
    B2 = B.copy(); late = B2.ns > ns[i]
    B2.loc[late, ['askv', 'bidv']] *= 4; B2.loc[late, 'askv'] += 50; B2.loc[late, ['open', 'high', 'low', 'close']] += 30
    R2 = cum_readings(B2); cols = KEYS + ['PX60', 'PX120', 'PX240', 'PXS'] + ['one_' + k for k in KEYS]
    assert np.allclose(R[cols].iloc[:i + 1].to_numpy(float), R2[cols].iloc[:i + 1].to_numpy(float), equal_nan=True)
    print('S2 causal ok')
    B = csynth(260, 2); R = cum_readings(B); X = break_table(R, Q.triggers(B)); T = EA.with_rides(B, ride_events(R))
    Z, h = hit_rows(X, 'CD240'); q = T[T.kind == 'Q']
    print('S3 null: one-sided breaks %d, matched %.3f; quiet rides %d, ride %+.3f' % (len(Z), h.mean(), len(q), q.ride_a.mean()))
    assert len(Z) >= 20 and abs(h.mean() - 0.5) < 3.5 * 0.5 / np.sqrt(len(Z)) and len(q) >= 20 and abs(q.ride_a.mean()) < 3.5 / np.sqrt(len(q))
    B = csynth(260, 3, plant=True); R = cum_readings(B); X = break_table(R, Q.triggers(B)); T = EA.with_rides(B, ride_events(R))
    Z, h = hit_rows(X, 'CD240'); q = T[T.kind == 'Q']; pv = EA.two_sided(Q.boot_mean(q.ride_a.to_numpy(float), q.trade_date.to_numpy()))
    P = paths(R, X)['RTH']['all breaks']
    print('S4 planted (four quiet hours of one-sided flow, then a burst that way): one-sided breaks %d, matched %.3f; quiet rides %d, ride %+.3f, p %.4f; average build-up at the end %+.3f of volume' % (
        len(Z), h.mean(), len(q), q.ride_a.mean(), pv, P['cd'][-1]))
    assert h.mean() > 0.8 and q.ride_a.mean() > 0.2 and pv < 0.01 and P['cd'][-1] > 0.05 and P['n'] > 50
    print('selftest: 4/4 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    {'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
