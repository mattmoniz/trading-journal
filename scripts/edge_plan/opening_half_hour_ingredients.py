"""Which ingredient carries the 09:59 opening rule: price travel, the aggressor flow, or the ratio of the two (register row 305; FROZEN prereg
docs/OPENING_HALF_HOUR_INGREDIENTS_PREREG_20261205.md; family opening_half_hour_20261204). User 2026-12-05: 'Isnt the edge coming from
monitoring cumulative aggressor bid or ask data at a point' / 'Do the test'.
Every reading is taken at 09:59:00 on the one-minute bars 09:30-09:58 (the registered rule's clock), ranked against the prior 60 sessions at
the same time (>= 30), top / bottom fifth = an event on that side; every event is traded the same way (enter at the 09:59 bar's open,
+-0.25 ADR20, out after 120 minutes: the registered ride, V.rides). Readings (er = mv - fl exactly):
  RATIO  er = log((up movement / ask volume) / (down movement / bid volume))   the registered rule
  TRAVEL mv = log(up movement / down movement)                                 price only
  FLOW   fl = log(ask volume / bid volume)                                     cumulative aggressor flow (same ranks as (ask - bid) / (ask + bid))
  DELTA  ask volume - bid volume, contracts                                    plain cumulative delta (descriptive)
  PRICE  close 09:58 - close 09:29                                             net price change (descriptive)
Window: 2016-09-09..2025-05-16 only (history the rule was built on; never the held-back year, never 2010-2016).
Stages: selftest | describe (outcome-free) | run (logs ONE look first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_ingredients.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402   the frozen rule's functions (hr-022)

ROOT, Q, W, OH = V.ROOT, V.Q, V.W, V.OH
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fable_review_20261112'))
from zlookback import boot_diff  # noqa: E402

PREREG = 'docs/OPENING_HALF_HOUR_INGREDIENTS_PREREG_20261205.md'
CLAIM = 'opening_half_hour_ingredients_20261205'
SPEC = V.RULES['IN_BEFORE']; CLOCK = SPEC['clock']
READS = {'RATIO': 'er', 'TRAVEL': 'mv', 'FLOW': 'fl', 'DELTA': 'dl', 'PRICE': 'px'}
ADR_NOW = 910.0                                                                  # the rule's ADR20 for 2026-12-07 (look 873), for dollars only
ALPHA, SEED, DRAWS = 0.05, 305_001, 10000
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_ingredients')
NAN = float('nan')


# ---------------------------------------------------------------- readings (no outcome)
def table(B, reading):
    """V.table's session table at the rule's clock, extended with dl and px, ranked by `reading` (the same percentile, side and fifth)."""
    R = Q.readings(B); g = R._g.to_numpy(); r = R._r.to_numpy(float); n = CLOCK - 570
    S = lambda x: W.roll(x, n, g)                                                # noqa: E731
    with np.errstate(invalid='ignore', divide='ignore'):
        up, dn, av, bv = S(np.where(np.isfinite(r), np.maximum(r, 0.0), np.nan)), S(np.where(np.isfinite(r), np.maximum(-r, 0.0), np.nan)), S(R.askv.to_numpy(float)), S(R.bidv.to_numpy(float))
        er, mv, fl = np.log((up / av) / (dn / bv)), np.log(up / dn), np.log(av / bv)
    m = ((R.part == 'RTH') & (R.clock == CLOCK) & ~R.thin).to_numpy()
    E = R.loc[m, ['ns', 'trade_date', 'contract']].copy()
    E['er'], E['mv'], E['fl'], E['dl'], E['px'] = er[m], mv[m], fl[m], (av - bv)[m], (up - dn)[m]
    E['adr'] = Q.adr20(B).reindex(E.trade_date).to_numpy(float)
    E = E.replace([np.inf, -np.inf], np.nan); E = E[E[['er', 'mv', 'fl', 'dl', 'px']].notna().all(axis=1) & (E.adr > 0)].sort_values('ns')
    E['p'] = OH.prior_pct(E[reading].to_numpy(float))
    E = E[E.p.notna() & (E.p != 0.5)].reset_index(drop=True)
    E['s'] = np.where(E.p > 0.5, 1, -1); E['fifth'] = (E.p >= 1 - OH.FIFTH) | (E.p <= OH.FIFTH)
    return E


def sessions(root):
    """{reading name: the session table ranked by it} on the window, no outcome."""
    B = V.frame(root, 'calib'); T = {k: table(B, r) for k, r in READS.items()}
    return B, T


def describe_tables(T):
    """Outcome-free: rank correlations, events, overlap with the ratio's events, how often two rules hold different positions."""
    base = T['RATIO'][['trade_date', 'er', 'mv', 'fl', 'dl', 'px']]
    out = {'sessions': int(len(base)), 'rank_corr': base[['er', 'mv', 'fl', 'dl', 'px']].corr(method='spearman').round(3).to_dict()}
    pos = {k: t.set_index('trade_date').pipe(lambda x: x.s.where(x.fifth, 0)) for k, t in T.items()}
    P = pd.DataFrame(pos).dropna()
    out['events'] = {k: int((P[k] != 0).sum()) for k in P}
    out['same_position_as_ratio'] = {k: float((P[k] == P['RATIO']).mean()) for k in P}
    out['ratio_event_days_where_k_is_with_it'] = {k: float(((P[k] == P['RATIO']) & (P['RATIO'] != 0)).sum() / max(int((P['RATIO'] != 0).sum()), 1)) for k in P}
    tr = T['TRAVEL'].set_index('trade_date'); fl = T['FLOW'].set_index('trade_date').p.reindex(tr.index); ev = tr[tr.fifth]
    agree = np.sign(fl.reindex(ev.index) - 0.5) == ev.s
    out['travel_events_flow_same_side'] = [int(agree.sum()), int((~agree).sum())]
    return out, P


# ---------------------------------------------------------------- statistics
def p_one(x, days):
    return V.p_one(x, days)


def p_two_boot(draws, est):
    """Two-sided p from bootstrap draws of an estimate: twice the smaller tail around zero."""
    return float(min(1.0, 2 * min((draws <= 0).mean(), (draws >= 0).mean()) + 1.0 / len(draws))), [float(np.percentile(draws, 5)), float(np.percentile(draws, 95))], 2.80 * float(np.std(draws))


def paired(a, b, days):
    """Per-session P&L of rule a minus rule b (0 on a session without an event); day and month block; the larger p."""
    x = np.asarray(a, float) - np.asarray(b, float); d = pd.to_datetime(pd.Series(days))
    res = [p_two_boot(Q.boot_mean(x, blk, n=DRAWS, seed=SEED), x.mean()) for blk in (d.to_numpy(), d.dt.to_period('M').astype(str).to_numpy())]
    return float(x.mean()), max(r[0] for r in res), res[1][1], max(r[2] for r in res)


def split(Za, Zb):
    """Mean ride of group a minus group b; day and month block (boot_diff on the block labels); the larger p."""
    res = []
    for f in (lambda s: s.astype(str), lambda s: s.dt.to_period('M').astype(str)):
        dr = boot_diff(f(Za.trade_date).to_numpy(), Za.ride.to_numpy(float), f(Zb.trade_date).to_numpy(), Zb.ride.to_numpy(float), draws=DRAWS, seed=SEED)
        res.append(p_two_boot(dr, 0.0))
    return float(Za.ride.mean() - Zb.ride.mean()), max(r[0] for r in res), res[1][1], max(r[2] for r in res)


def usd(Z):
    return float(2 * ((Z.gross / Z.adr).mean() * ADR_NOW - Q.COST)) if len(Z) else NAN


def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); run = 0.0
    for i, j in enumerate(o):
        run = max(run, min(1.0, (len(ps) - i) * ps[j])); adj[j] = run
    return adj.tolist()


def rule_rides(B, T):
    return {k: V.rides(B, t, SPEC['delay'], SPEC['k'], SPEC['horizon']) for k, t in T.items()}


def one(X, Y):
    """A reading's events: effect, interval, p, ES, halves, sides, bands, dollars at ADR20 910."""
    Z, Zy = X[X.fifth], Y[Y.fifth]; p, ci, mde = p_one(Z.ride, Z.trade_date); h = pd.Timestamp(V.HALVES_AT['calib']); dist = (X.p - 0.5).abs()
    tri = lambda q: [int(len(q)), float(q.ride.mean()) if len(q) else NAN, usd(q)]   # noqa: E731
    return dict(n=int(len(Z)), effect=float(Z.ride.mean()), ci90=ci, p=p, mde=mde, usd_at_910=usd(Z), es=tri(Zy)[:2],
                halves=[tri(Z[Z.trade_date <= h]), tri(Z[Z.trade_date > h])], sides={'long': tri(Z[Z.s == 1]), 'short': tri(Z[Z.s == -1])},
                bands={'outer tenth': tri(X[dist >= 0.4]), 'next tenth': tri(X[(dist >= 0.3) & (dist < 0.4)]), 'middle': tri(X[dist < 0.3])})


def session_pnl(R):
    """Per session: the ride if the reading made an event that day, else 0."""
    return pd.DataFrame({k: r.set_index('trade_date').pipe(lambda x: x.ride.where(x.fifth, 0.0)) for k, r in R.items()}).dropna()


def tests(R):
    """H1 FLOW alone (one-sided > 0); H2 RATIO minus TRAVEL per session (two-sided); H3 among TRAVEL events, flow on the same side minus the
    opposite side (two-sided). Holm over the three at 0.05."""
    out = {}
    z = R['FLOW'][R['FLOW'].fifth]; p, ci, mde = p_one(z.ride, z.trade_date); out['H1_FLOW_alone'] = dict(effect=float(z.ride.mean()), p=p, ci90=ci, mde=mde, n=int(len(z)))
    S = session_pnl(R); e, p, ci, mde = paired(S.RATIO, S.TRAVEL, S.index); out['H2_RATIO_minus_TRAVEL'] = dict(effect=e, p=p, ci90=ci, mde=mde, n=int(len(S)))
    tr = R['TRAVEL']; ev = tr[tr.fifth]; fp = R['FLOW'].set_index('trade_date').p.reindex(ev.trade_date).to_numpy(float)
    ok = np.isfinite(fp); ev, fp = ev[ok], fp[ok]; same = np.sign(fp - 0.5) == ev.s.to_numpy()
    e, p, ci, mde = split(ev[same], ev[~same]); out['H3_flow_with_travel_minus_against'] = dict(effect=e, p=p, ci90=ci, mde=mde, n=[int(same.sum()), int((~same).sum())],
                                                                                              with_=float(ev[same].ride.mean()), against=float(ev[~same].ride.mean()))
    for k, a in zip(out, holm([out[k]['p'] for k in out])):
        out[k]['holm'] = a; out[k]['shown'] = bool(a < ALPHA)
    return out, S


def run():
    os.makedirs(OUT, exist_ok=True); rp, mk = os.path.join(OUT, 'result.json'), os.path.join(OUT, 'look.txt')
    if os.path.exists(rp):
        sys.exit('already run: ' + rp)
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ+ES 1-min bars with bid / ask volume (history the rule was built on; rows 295 / 296 read travel, flow and price change there descriptively)', kind='EXPLORE', tests=3,
                  label='Row 305: which ingredient carries the 09:59 opening rule: flow alone (H1), ratio vs travel per session (H2), flow with vs against travel among travel events (H3); delta and price change descriptive',
                  script='scripts/edge_plan/opening_half_hour_ingredients.py', prereg=PREREG, claimSlug=CLAIM, ref='opening_half_hour_20261204_ingredients1', notes={'reads': READS, 'spec': SPEC, 'adr_now': ADR_NOW})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    RR = {}
    for root in ('NQ', 'ES'):
        B, T = sessions(root); RR[root] = rule_rides(B, T); del B; gc.collect()
    res = {'readings': {k: one(RR['NQ'][k], RR['ES'][k]) for k in READS}}
    res['tests'], S = tests(RR['NQ']); res['tests_ES'], Sy = tests(RR['ES'])
    for k, r in res['readings'].items():
        print(f"{k:7s} events {r['n']:4d}  targets minus stops {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f}  ${r['usd_at_910']:+.2f}/trade at ADR 910 | ES {r['es'][1]:+.3f} (n {r['es'][0]}) | halves {r['halves'][0][1]:+.3f} / {r['halves'][1][1]:+.3f} | long {r['sides']['long'][1]:+.3f} short {r['sides']['short'][1]:+.3f} | outer tenth {r['bands']['outer tenth'][1]:+.3f} (n {r['bands']['outer tenth'][0]}) next {r['bands']['next tenth'][1]:+.3f}", flush=True)
    for lab, tt in (('NQ', res['tests']), ('ES', res['tests_ES'])):
        for k, t in tt.items():
            print(f"{lab} {k}: {t['effect']:+.4f} [90% {t['ci90'][0]:+.4f}, {t['ci90'][1]:+.4f}] p {t['p']:.4f} Holm {t['holm']:.4f} MDE {t['mde']:.3f} n {t['n']} {'SHOWN' if t['shown'] else 'NOT SHOWN'}" + (f" (with {t['with_']:+.3f} / against {t['against']:+.3f})" if 'with_' in t else ''), flush=True)
    res['per_session_mean'] = {k: float(v) for k, v in S.mean().items()}; res['per_session_mean_ES'] = {k: float(v) for k, v in Sy.mean().items()}
    print('per-session mean (all sessions, 0 without an event) NQ', {k: round(v, 4) for k, v in res['per_session_mean'].items()}, '| ES', {k: round(v, 4) for k, v in res['per_session_mean_ES'].items()})
    json.dump(res, open(rp, 'w'), indent=1, default=float)


def describe():
    for root in ('NQ', 'ES'):
        B, T = sessions(root); d, P = describe_tables(T); del B; gc.collect()
        print(root, json.dumps(d, indent=1, default=float), flush=True)


# ---------------------------------------------------------------- selftest (synthetic only)
def selftest():
    d = V.vsynth(120, 5); B = V.frame_from(d)
    for k, r in READS.items():
        if r in ('er', 'mv', 'fl'):
            a, b = table(B, r), V.table(B, CLOCK, r)
            assert len(a) == len(b) and np.allclose(a[['er', 'mv', 'fl', 'p']].to_numpy(float), b[['er', 'mv', 'fl', 'p']].to_numpy(float)) and (a.fifth == b.fifth).all() and (a.s == b.s).all(), k
    t = table(B, 'er'); assert np.allclose(t.er, t.mv - t.fl)
    day = B.trade_date.iloc[-1]; D = B[B.trade_date == day]; M = D[(D.clock >= 571) & (D.clock <= CLOCK)]; row = t.iloc[-1]
    assert abs(row.dl - (M.askv.sum() - M.bidv.sum())) < 1e-6 and abs(row.px - (M.close.iloc[-1] - D[D.clock == 570].close.iloc[0])) < 1e-6
    print('S1 readings: RATIO / TRAVEL / FLOW tables equal the frozen V.table exactly; er = mv - fl; delta and price change exact against a recount')
    B2 = B.copy(); late = (B2.trade_date == day) & (B2.clock > CLOCK); B2.loc[late, ['open', 'high', 'low', 'close']] += 40; B2.loc[late, ['askv', 'bidv']] *= 5
    for r in READS.values():
        a, b = table(B, r), table(B2, r); assert np.allclose(a[['er', 'mv', 'fl', 'dl', 'px', 'p']].to_numpy(float), b[['er', 'mv', 'fl', 'dl', 'px', 'p']].to_numpy(float))
    print('S2 causal: nothing after 09:58 moves any reading')
    pool = {'H1': [], 'H2': [], 'H3': []}
    for seed in range(41, 61):
        Bn = V.frame_from(V.vsynth(160, seed)); R = rule_rides(Bn, {k: table(Bn, r) for k, r in READS.items()})
        out, _ = tests(R); [pool[h].append(out[k]['effect']) for h, k in zip(pool, out)]
    for h, v in pool.items():
        v = np.array(v); print(f'S3 no signal, 20 seeds, {h}: mean {v.mean():+.4f} sd {v.std():.4f}'); assert abs(v.mean()) < 3 * v.std() / np.sqrt(len(v)) + 1e-9
    assert np.allclose(holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
    x = pd.DataFrame({'trade_date': pd.to_datetime(['2017-01-03', '2017-01-04', '2017-02-01', '2017-02-02']), 'ride': [1.0, 1.0, -1.0, -1.0]})
    e, p, _, _ = split(x.iloc[:2], x.iloc[2:]); assert e == 2.0 and p < 0.01
    print('S4 no built-in offset in H1-H3 on no-signal data; Holm and the two-group bootstrap ok')
    print('selftest: 4/4 pass')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'describe', 'run']); a = ap.parse_args()
    {'selftest': selftest, 'describe': describe, 'run': run}[a.stage]()


if __name__ == '__main__':
    main()
