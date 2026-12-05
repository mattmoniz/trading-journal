"""The ratio over the opening half hour (register row 295, FROZEN prereg docs/OPENING_HALF_HOUR_PREREG_20261204.md, family / claim
opening_half_hour_20261204). User 2026-12-04 20:05 ET: "There is something to that ratio idea. Im telling you".
Rows 290 / 293 / 294 each found, after the fact and on the same history, that the ratio's money sits at its FIRST reading of the US
session: row 290's ratio events at 09:59-10:00 (the 30-minute ratio in its top / bottom 1 percent of all recent readings; 115 days) rode
+0.183, about $26 a trade. This row asks the registered question on the days NOT yet seen: is a one-sided opening half hour, by the
user's ratio, followed by more of the same?
One decision per session part, at the close of its 30th bar (10:00 ET for RTH, 18:30 ET for the Globex reopen):
  er = log((up movement / contracts bought at the ask) / (down movement / contracts sold at the bid)) over those 30 bars (row 290's reading,
       ease_asym.readings, unchanged); its halves mv = log(up / down movement), fl = log(bought / sold); px = the price change in ADR20.
  Each reading's percentile among the prior 60 OPENING readings of the same part (at least 30; hr-003).
  Event = the ratio in its top fifth (long) or bottom fifth (short); entry at the next bar's open; row 284's ride (+-0.25 ADR20 first
  passage, 120 minutes, costs).
SEEN days (excluded from the tests, reported apart) = a row 290 ratio event fired at the first or second reading of that session part.
Stages: selftest | count (events only) | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour.py <stage>"""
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
import ratio_stack as RS  # noqa: E402

FAMILY = 'opening_half_hour_20261204'
PREREG = 'docs/OPENING_HALF_HOUR_PREREG_20261204.md'
EXPLORE, ERAS, NS_MIN = Q.EXPLORE, W.ERAS, DA.NS_MIN
OPEN_CLOCK = {'RTH': 600, 'GLX': 1110}          # decision time of the 30th bar: 10:00 ET (bars 09:30-09:59), 18:30 ET (bars 18:00-18:29)
REF_N, REF_MIN, FIFTH, FLOOR, SEED = 60, 30, 0.20, 0.05, 295_001
READS = ('er', 'mv', 'fl', 'px')
NAMES = {'er': 'the ratio', 'mv': 'travel (which way price went more)', 'fl': 'who traded more', 'px': 'the price change'}
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour')
NAN = float('nan')


# ---------------------------------------------------------------- readings and events (no outcome)
def prior_pct(x):
    """For each value: the share of the previous REF_N finite values that lie below it (ties count half); NaN with fewer than REF_MIN."""
    x = np.asarray(x, float); out = np.full(len(x), np.nan); hist = []
    for i, v in enumerate(x):
        if np.isfinite(v):
            ref = np.array(hist[-REF_N:])
            if len(ref) >= REF_MIN:
                out[i] = float((ref < v).mean() + 0.5 * (ref == v).mean())
            hist.append(v)
    return out


def opening(B, keep_all=False):
    """One row per session part with a complete opening half hour (30 bars from 09:30 / 18:00 in one contract, trade sums present): the
    readings at its close and each reading's percentile among the prior openings of that part. s = the ratio's side (+1 above its median
    opening, -1 below); fifth = the ratio in its top or bottom fifth."""
    R = EA.readings(B); g = R._g.to_numpy()
    S = lambda c: W.roll(R[c].to_numpy(float), EA.WIN, g)                         # noqa: E731
    with np.errstate(invalid='ignore', divide='ignore'):
        R['mv'], R['fl'] = np.log(S('upm') / S('dnm')), np.log(S('askv') / S('bidv'))
    R['adr'] = Q.adr20(R).reindex(R.trade_date).to_numpy(float)
    i = np.arange(len(R)); j = np.clip(i - (EA.WIN - 1), 0, None); con = R.contract.to_numpy()   # px: close of the 30th bar minus the OPEN of the first
    R['px'] = np.where((i >= EA.WIN - 1) & (g[j] == g) & (con[j] == con), (R.close.to_numpy(float) - R.open.to_numpy(float)[j]) / R.adr.to_numpy(float), np.nan)
    R = R.replace([np.inf, -np.inf], np.nan); out = []
    for p, ck in OPEN_CLOCK.items():
        E = R[(R.part == p) & (R.clock == ck) & R.er.notna() & (R.adr > 0)][['ns', 'trade_date', 'clock', 'part', 'contract', 'adr', 'er', 'mv', 'fl', 'px']].sort_values('ns').copy()
        for c in READS:
            E['p_' + c] = prior_pct(E[c].to_numpy(float))
        out.append(E)
    E = pd.concat(out, ignore_index=True)
    if keep_all:                                                                    # selftest: the table before the warm-up rows are dropped
        return E
    E = E[E.p_er.notna() & (E.p_er != 0.5)].reset_index(drop=True)
    E['s'] = np.where(E.p_er > 0.5, 1, -1)
    E['fifth'] = (E.p_er >= 1 - FIFTH) | (E.p_er <= FIFTH)
    E['start_ns'] = E.ns + NS_MIN
    return E


def seen_keys(B):
    """(trade date, part) pairs where a row 290 ratio event fired at the first or second reading of the part: their rides are known."""
    T = EA.events(B); T = T[T.kind == 'ER']
    first = ((T.part == 'RTH') & T.clock.isin([OPEN_CLOCK['RTH'] - 1, OPEN_CLOCK['RTH']])) | ((T.part == 'GLX') & T.clock.isin([OPEN_CLOCK['GLX'], OPEN_CLOCK['GLX'] + 1]))
    return set(zip(T[first].trade_date, T[first].part))


def build(B):
    E = opening(B); sk = seen_keys(B)
    E['seen'] = [k in sk for k in zip(E.trade_date, E.part)]
    return E


def side_of(E, c):
    """Top / bottom fifth of reading c against its own prior openings: +1 / -1, else 0."""
    p = E['p_' + c].to_numpy(float)
    with np.errstate(invalid='ignore'):
        return np.where(p >= 1 - FIFTH, 1, np.where(p <= FIFTH, -1, 0))


def counts(E):
    out = {}
    for p in OPEN_CLOCK:
        X = E[E.part == p]; F = X[X.fifth]; sx = {c: side_of(X, c) for c in READS}
        out[p] = dict(sessions=int(len(X)), ratio_fifth=int(len(F)), seen_days=int(X.seen.sum()), seen_in_fifth=int(F.seen.sum()), test_events=int((~F.seen).sum()),
                      test_long=int(((~F.seen) & (F.s == 1)).sum()), test_short=int(((~F.seen) & (F.s == -1)).sum()),
                      test_per_year={str(y): int(n) for y, n in F[~F.seen].trade_date.dt.year.value_counts().sort_index().items()},
                      same_side_fifth_as_ratio={c: int(((sx['er'] != 0) & (sx[c] == sx['er'])).sum()) for c in ('mv', 'fl', 'px')},
                      rank_corr_with_ratio={c: float(X[['er', c]].corr(method='spearman').iloc[0, 1]) for c in ('mv', 'fl', 'px')})
    return out


def count_stage():
    out = {}
    for root in ('NQ', 'ES'):
        B = EA.frame(root); out[root] = counts(build(B))
        del B; gc.collect()
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES 1-min bars + per-minute by-side trade sums {EXPLORE[0]}..{EXPLORE[1]}; one decision per session part at the close of its opening half hour', kind='EXPLORE', tests=2,
        label='The ratio over the opening half hour (10:00 ET; 18:30 ET reopen): top / bottom fifth against its own prior 60 openings, ride its side (row 284 ride), on days without a row 290 first-reading ratio event (those are known); two-sided',
        script='scripts/edge_plan/opening_half_hour.py', prereg=PREREG, claimSlug=FAMILY, ref='opening_half_hour_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def with_rides(B, E):
    """Both directions' first passage for every session (the ride depends on the side only through its sign and costs)."""
    L, S_ = Q.ride(B, E.assign(s=1)), Q.ride(B, E.assign(s=-1))
    E = E.assign(ride_L=L.ride_a.to_numpy(float), usd_L=L.usd.to_numpy(float), ride_S=S_.ride_a.to_numpy(float), usd_S=S_.usd.to_numpy(float))
    return E[E.ride_L.notna()].reset_index(drop=True)


def traded(E, s):
    """Rows of E with a side s (+1 / -1; 0 dropped): ride_a / usd in that direction, usd_rev for the opposite trade."""
    s = np.asarray(s); Z = E[s != 0].copy(); s = s[s != 0]
    Z['s'] = s
    Z['ride_a'], Z['usd'], Z['usd_rev'] = np.where(s == 1, Z.ride_L, Z.ride_S), np.where(s == 1, Z.usd_L, Z.usd_S), np.where(s == 1, Z.usd_S, Z.usd_L)
    return Z


def trio(Z):
    return [int(len(Z)), float(Z.ride_a.mean()) if len(Z) else NAN, float(Z.usd.mean()) if len(Z) else NAN]


def stat(X, Y):
    """X: one part's sessions with rides (NQ); Y: the same on ES. The test = the ratio's top / bottom fifth on days not seen."""
    F = traded(X, np.where(X.fifth, X.s, 0)); Fy = traded(Y, np.where(Y.fifth, Y.s, 0)); Z, Zy = F[~F.seen], Fy[~Fy.seen]
    m = Q.boot_mean(Z.ride_a.to_numpy(float), Z.trade_date.to_numpy(), seed=SEED)
    mm = Q.boot_mean(Z.ride_a.to_numpy(float), Z.trade_date.dt.to_period('M').astype(str).to_numpy(), seed=SEED)
    d = Z.groupby('trade_date').usd.sum().sort_values(ascending=False); Wo = Z[~Z.trade_date.isin(d.index[:5])]
    A = traded(X, X.s); dist = (A.p_er - 0.5).abs()                                 # every session, traded on the ratio's side of its median
    oth = {}
    for c in ('mv', 'fl', 'px'):
        Tc = traded(X[~X.seen], side_of(X[~X.seen], c)); oth[NAMES[c]] = trio(Tc)
    U = X[~X.seen]; se, sf, sp = side_of(U, 'er'), side_of(U, 'fl'), side_of(U, 'px')
    return dict(effect=float(Z.ride_a.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=max(EA.two_sided(m), EA.two_sided(mm)), n=int(len(Z)),
                usd=float(Z.usd.mean()), usd_rev=float(Z.usd_rev.mean()), median_usd=float(Z.usd.median()), mde=2.80 * float(np.std(m)), eras=SB.era_means(Z.trade_date, Z.ride_a),
                es=float(Zy.ride_a.mean()), es_n=int(len(Zy)), barriers=[int((Z.ride_a > 0).sum()), int((Z.ride_a < 0).sum()), int((Z.ride_a == 0).sum())],
                without_5_best_days=trio(Wo), by_side={'long': trio(Z[Z.s == 1]), 'short': trio(Z[Z.s == -1])},
                by_year={str(y): trio(q) for y, q in Z.groupby(Z.trade_date.dt.year)},
                seen_days={'NQ': trio(F[F.seen]), 'ES': trio(Fy[Fy.seen])}, whole_fifth_seen_and_unseen=trio(F),
                bands={'outer tenth': trio(A[dist >= 0.4]), 'next tenth': trio(A[(dist >= 0.3) & (dist < 0.4)]), 'middle three fifths': trio(A[dist < 0.3])},
                bands_unseen={'outer tenth': trio(A[(dist >= 0.4) & ~A.seen]), 'next tenth': trio(A[(dist >= 0.3) & (dist < 0.4) & ~A.seen])},
                other_readings_unseen_days=oth,
                with_the_total={'ratio fifth, total fifth the same way': trio(traded(U, np.where((se != 0) & (sf == se), se, 0))), 'ratio fifth, total not with it': trio(traded(U, np.where((se != 0) & (sf != se), se, 0)))},
                with_the_price={'ratio fifth, price change fifth the same way': trio(traded(U, np.where((se != 0) & (sp == se), se, 0))), 'ratio fifth, price change not with it': trio(traded(U, np.where((se != 0) & (sp != se), se, 0))),
                                'price change fifth, ratio not with it': trio(traded(U, np.where((sp != 0) & (se != sp), sp, 0)))})


def tests(Xn, Xe):
    res = {f'OPEN_{p}': stat(Xn[Xn.part == p], Xe[Xe.part == p]) for p in OPEN_CLOCK}
    for r, a in zip(res.values(), V.holm([r['p'] for r in res.values()])):
        sg = np.sign(r['effect'])
        r['holm'] = float(a)
        r['lead'] = bool(a < 0.10 and abs(r['effect']) >= FLOOR and all(np.sign(v) == sg for v in r['eras'].values()) and np.sign(r['es']) == sg
                         and (r['usd'] if sg > 0 else r['usd_rev']) > 0)
        r['direction'] = 'with the opening ratio' if sg > 0 else 'against the opening ratio'
    return res


def main_run():
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and not os.path.exists(os.path.join(OUT, 'result.json')):
        print('resuming under', open(mk).read().strip(), flush=True)           # the look is in the ledger and no outcome was saved: no second look
    else:
        look = log_look(json.load(open(os.path.join(OUT, 'counts.json')))); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    Xs = {}
    for root in ('NQ', 'ES'):
        B = EA.frame(root); Xs[root] = with_rides(B, build(B)); Xs[root].to_parquet(os.path.join(OUT, f'sessions_{root}.parquet'))
        del B; gc.collect()
    res = tests(Xs['NQ'], Xs['ES'])
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k, r in res.items():
        print(f"{k}: ride {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} n {r['n']} $ with {r['usd']:+.2f} / against {r['usd_rev']:+.2f} median $ {r['median_usd']:+.2f} "
              f"MDE {r['mde']:.3f} eras {json.dumps({e: round(v, 3) for e, v in r['eras'].items()})} ES {r['es']:+.3f} (n {r['es_n']}) | target / stop / neither {r['barriers']} | without 5 best days {r['without_5_best_days']} | "
              f"{r['by_side']} | seen days [n, ride, $] {r['seen_days']} | whole fifth {r['whole_fifth_seen_and_unseen']} | bands {r['bands']} | bands, unseen days {r['bands_unseen']} | "
              f"other readings, unseen days {r['other_readings_unseen_days']} | {r['with_the_total']} | {r['with_the_price']} | LEAD {r['lead']} ({r['direction']})")
        print('   by year [n, ride, $]: ' + json.dumps({y: [v[0], round(v[1], 3), round(v[2], 2)] for y, v in r['by_year'].items()}))


# ---------------------------------------------------------------- selftest (synthetic only)
def osynth(n_days, seed, plant=False, lam=0.02):
    """RTH-only 10-second buckets (ratio_stack.rsynth's noise). plant: on ~40% of days one side h is the cheap side for the opening half
    hour (twice the movement per contract), and price then drifts h's way for 90 minutes."""
    rng = np.random.default_rng(seed); nm = n_days * 389; nb = nm * 6
    sv = rng.normal(0, 10, nb).round(); k = np.full(nb, lam); extra = np.zeros(nb)
    for d in range(n_days if plant else 0):
        if rng.random() < 0.4:
            b0 = d * 389 * 6; h = rng.choice([-1.0, 1.0]); o = slice(b0 + 6, b0 + 186)       # bars 09:30-09:59 (the frame's first bar is 09:29, clock 570... see selftest S1)
            k[o] = np.where(np.sign(sv[o]) == h, 2 * lam, lam); extra[b0 + 186:b0 + 726] += h * 0.04
    dp = k * sv + rng.normal(0, 0.15, nb) + extra
    M = EA.side_agg(pd.DataFrame({'b': np.arange(nb), 'close': 20000.0 + np.cumsum(dp), 'vol': np.abs(sv) + 4, 'sv': sv}))
    B = W.bars_from(dp.reshape(nm, 6).sum(1), n_days, seed=seed).assign(**{c: M[c].to_numpy() for c in EA.SUMS})
    B['clock'] = B.clock - 1                                                        # first bar = 09:29 (clock 570), as in the real frame
    return B


def selftest():
    B = osynth(80, 1); E = opening(B); d = E.trade_date.iloc[-1]; row = E.iloc[-1]
    M = ((B.trade_date == d) & (B.clock >= 571) & (B.clock <= 600)).to_numpy()
    S = lambda c: float(B[c][M].sum())                                              # noqa: E731
    assert M.sum() == 30 and row.clock == 600 and abs(row.er - np.log((S('upm') / S('askv')) / (S('dnm') / S('bidv')))) < 1e-9
    assert abs(row.mv - np.log(S('upm') / S('dnm'))) < 1e-9 and abs(row.fl - np.log(S('askv') / S('bidv'))) < 1e-9 and abs(row.er - (row.mv - row.fl)) < 1e-9
    c0 = float(B[(B.trade_date == d) & (B.clock == 571)].open.iloc[0]); c1 = float(B[(B.trade_date == d) & (B.clock == 600)].close.iloc[0])
    assert abs(row.px - (c1 - c0) / row.adr) < 1e-9 and row.start_ns == int(B[(B.trade_date == d) & (B.clock == 601)].ns.iloc[0])
    x = opening(B, keep_all=True).er.to_numpy(float); i = len(x) - 1; ref = x[max(0, i - REF_N):i]
    assert x[i] == row.er and abs(row.p_er - (ref < x[i]).mean()) < 1e-12 and len(ref) >= REF_MIN
    print('S1 opening readings exact against a brute-force recount (bars 09:30-09:59, read at 10:00, entry at the 10:00 bar open); percentile against the prior 60 openings exact')
    B2 = B.copy(); late = (B2.trade_date == d) & (B2.clock > 600)
    B2.loc[late, EA.SUMS] *= 3; B2.loc[late, ['open', 'high', 'low', 'close']] += 30
    E2 = opening(B2); cols = list(READS) + ['p_' + c for c in READS] + ['s']
    assert np.allclose(E[cols].to_numpy(float), E2[cols].to_numpy(float), equal_nan=True) and (E.fifth == E2.fifth).all()
    print('S2 causal ok (nothing after 10:00 moves a reading)')
    rides = []
    for seed in range(11, 35):                                                      # 24 no-signal seeds of the test statistic itself
        Bn = osynth(150, seed); X = with_rides(Bn, build(Bn)); Z = traded(X, np.where(X.fifth & ~X.seen, X.s, 0)); rides.append(Z.ride_a.to_numpy(float))
    allr = np.concatenate(rides); se = allr.std() / np.sqrt(len(allr))
    print('S3 no signal, 24 seeds pooled: ride of the test events %+.4f (n %d, se %.4f)' % (allr.mean(), len(allr), se))
    assert len(allr) > 800 and abs(allr.mean()) < 3 * se
    Bp = osynth(300, 3, plant=True); X = with_rides(Bp, build(Bp)); Z = traded(X, np.where(X.fifth & ~X.seen, X.s, 0)); Mid = traded(X, np.where(~X.fifth, X.s, 0))
    pv = EA.two_sided(Q.boot_mean(Z.ride_a.to_numpy(float), Z.trade_date.to_numpy()))
    print('S4 planted (a cheap side in the opening half hour, then 90 minutes that way): test events %d, ride %+.3f, p %.4f; seen days %d; the middle three fifths %+.3f' % (
        len(Z), Z.ride_a.mean(), pv, int(X.seen.sum()), Mid.ride_a.mean()))
    assert len(Z) > 25 and Z.ride_a.mean() > 0.3 and pv < 0.01 and Z.ride_a.mean() > Mid.ride_a.mean() + 0.2
    T = pd.DataFrame({'ride_L': [1.0, -1.0, 0.0], 'usd_L': [10.0, -12.0, -2.0], 'ride_S': [-1.0, 1.0, 0.0], 'usd_S': [-12.0, 10.0, -2.0]})
    Zt = traded(T, np.array([1, -1, 0]))
    assert list(Zt.ride_a) == [1.0, 1.0] and list(Zt.usd) == [10.0, 10.0] and list(Zt.usd_rev) == [-12.0, -12.0] and list(prior_pct([1.0] * 31))[-1] == 0.5
    print('S5 side bookkeeping ok (long takes the long ride, short the short ride; ties in the percentile count half)')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    {'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
