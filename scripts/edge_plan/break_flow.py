"""Seeing the break coming from the TRADES, and which way the flow leans (register row 289, FROZEN prereg
docs/BREAK_FLOW_PREREG_20261204.md, family / claim break_flow_20261204). User 2026-12-04: "We didn't test those old ideas on tick level
data, apparently. Should we? How is the rocket scientist test going?" Row 285 part C asked whether a break (row 284's wake-up trigger)
can be seen 15-45 minutes ahead and failed, but every warning sign it used came from MINUTE bars. This row asks the same question with
trade-level signs (10-year tick store, per-minute aggressor aggregates built for row 286), same points, same label, same baseline, same
walk-forward and scoring (wakeup_science functions, hr-022), and adds the piece the forecast lacks: a DIRECTION from the flow.
Trade-level signs at t (bars <= t): os15 / os60 one-sidedness |net aggressor| / volume; flow_rel one-sided flow in size vs the same clock;
lam_rel price impact per contract vs the same clock; tsize average trade size vs the same clock; trate_accel trade count picking up;
flow_ac1 persistence of minute net flow; flow_prog price progress in the direction of the 60-minute flow (negative = absorbed).
C (2 tests): baseline (activity + clock) vs baseline + the 8 trade signs, out-of-sample log loss by day, 2018..2025, RTH / Globex.
R (2 tests): at causal decision points whose out-of-sample break forecast is in its top decile (prior 20 sessions) AND whose 60-minute
flow is one-sided (top third), ride the flow's side with row 284's ride (+-0.25 ADR20, 120 min, costs). Control: same forecast, two-sided flow.
Stages: selftest | count (points only) | run (logs ONE look first, hr-023). Needs row 286's `buckets` cache.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_flow.py <stage>"""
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
import failed_push as FP  # noqa: E402

FAMILY = 'break_flow_20261204'
PREREG = 'docs/BREAK_FLOW_PREREG_20261204.md'
EXPLORE, ERAS, BASE, NS_MIN = Q.EXPLORE, W.C_ERAS, W.BASE, DA.NS_MIN
TRADE = ['os15', 'os60', 'flow_rel', 'lam_rel', 'tsize', 'trate_accel', 'flow_ac1', 'flow_prog']
HI_PCT, OS_LO, OS_HI, REFRACT, FLOOR, AUC_FLOOR, LEAD_BACK, SEED = 0.90, 1 / 3, 2 / 3, 60, 0.05, 0.010, 15, 289_001
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_flow')


# ---------------------------------------------------------------- frames, readings, decision points (no outcome)
def frame(root):
    """Row 286's minute frame with the per-minute trade aggregates; a bar that starts a new contract has no aggregate (windows across a roll get no reading)."""
    B = FP.flow_frame(root)
    B.loc[(B.contract != B.contract.shift()).to_numpy(), FP.AGG] = np.nan
    return B


def trade_features(R):
    g, sv, vol, n = R._g.to_numpy(), R.sv.to_numpy(float), R.vol.to_numpy(float), R.n.to_numpy(float)
    r, sig = R._r.to_numpy(float), R.sigma.to_numpy(float)
    F = pd.DataFrame(index=R.index)
    with np.errstate(invalid='ignore', divide='ignore'):
        net15, net60 = W.roll(sv, 15, g), W.roll(sv, 60, g)
        v15, v60, n15, n60 = W.roll(vol, 15, g), W.roll(vol, 60, g), W.roll(n, 15, g), W.roll(n, 60, g)
        F['os15'] = np.abs(net15) / v15
        F['os60'] = np.abs(net60) / v60
        F['flow_rel'] = np.log(W.same_clock_ratio(R, np.abs(net15) + 1.0))
        lam = W.roll(R.svdp.to_numpy(float), FP.WIN, g) / W.roll(R.svsq.to_numpy(float), FP.WIN, g)     # row 286's Kyle lambda
        F['lam_rel'] = np.arcsinh(W.same_clock_ratio(R, lam))
        F['tsize'] = np.log(W.same_clock_ratio(R, v15 / n15))
        F['trate_accel'] = np.log(W.same_clock_ratio(R, n15 / n60))
        svl, m = W.gshift(sv, 1, g), 59
        F['flow_ac1'] = W.corr_from(W.roll(sv, m, g), W.roll(svl, m, g), W.roll(sv * sv, m, g), W.roll(svl * svl, m, g), W.roll(sv * svl, m, g), m)
        mv60 = W.roll(r, 60, g)
        F['flow_prog'] = np.sign(net60) * mv60 / (sig * np.sqrt(60))
        F['lean'], F['px60'] = np.sign(net60), np.sign(mv60)
    return F.replace([np.inf, -np.inf], np.nan)


def causal_keep(ns, g, clock, sess, tns, tg):
    """The two conditions of wakeup_science.label_and_keep that use only the past: a 5-minute point in a warm session with no trigger of the
    same group in the 60 minutes up to t. (Its other two, horizon cover and no trigger in the next 15 minutes, look ahead: label hygiene only.)"""
    cand = (clock % W.STEP == 0) & (sess >= W.WARM)
    if len(tns) == 0:
        return cand
    pv = np.searchsorted(tns, ns, 'right') - 1; pvc = np.maximum(pv, 0)
    return cand & ~((pv >= 0) & (tg[pvc] == g) & (ns - tns[pvc] < W.CALM * NS_MIN))


def build(R, T, with_label=True):
    """Causal decision points with baseline + trade features. `lab` = also a labelled point of row 285 C (y defined). Also the flow lean
    15 minutes before every trigger (its whole 15-minute window comes after the reading)."""
    ns, g, clock = R.ns.to_numpy(), R._g.to_numpy(), R.clock.to_numpy()
    sess = pd.factorize(R.trade_date)[0]
    o = np.argsort(T.ns.to_numpy(), kind='stable'); tns = T.ns.to_numpy()[o]; tg = g[np.searchsorted(ns, tns)]
    y, lab = W.label_and_keep(ns, g, clock, sess, tns, tg)
    causal = causal_keep(ns, g, clock, sess, tns, tg)
    F = pd.concat([W.features(R, R)[BASE], trade_features(R)], axis=1)       # O = R: only the baseline columns are used
    D = F.assign(ns=ns, trade_date=R.trade_date.to_numpy(), part=R.part.to_numpy(), cb=(R.clock // 30).to_numpy(), clock=clock, lab=lab)
    if with_label:
        D['y'] = y.astype(int)
    i = np.clip(np.searchsorted(ns, tns - LEAD_BACK * NS_MIN), 0, len(ns) - 1)
    ok = (ns[i] == tns - LEAD_BACK * NS_MIN) & (g[i] == tg)
    Lr = pd.DataFrame({'trade_date': T.trade_date.to_numpy()[o], 'part': T.part.to_numpy()[o], 's': T.s.to_numpy()[o],
                       'lean': np.where(ok, F.lean.to_numpy()[i], np.nan), 'os60': np.where(ok, F.os60.to_numpy()[i], np.nan)})
    return D[causal].dropna(subset=BASE + TRADE).reset_index(drop=True), Lr.dropna().reset_index(drop=True)


def walk2(D, folds):
    """wakeup_science.walk, but trained on the labelled points and predicting EVERY causal point of the test fold."""
    out, coef, L = [], None, D[D.lab]
    for tr_end, lo, hi in folds:
        tr = L[L.trade_date < tr_end]
        if len(tr):
            tr = tr[tr.trade_date < tr.trade_date.max()]                    # drop the last training session (label overlap)
        te = D[(D.trade_date >= lo) & (D.trade_date <= hi)]
        if len(te) == 0 or len(tr) == 0 or tr.y.sum() < 20:
            continue
        pb, _ = W.fit_predict(tr, te, BASE)
        pf, coef = W.fit_predict(tr, te, BASE + TRADE)
        out.append(te.assign(pb=pb, pf=pf))
    return (pd.concat(out, ignore_index=True) if out else None), coef


def auc_gain_ci(P, reps=200, seed=SEED):
    """Day-block bootstrap 90 percent interval of AUC(full) - AUC(base)."""
    inv = pd.factorize(P.trade_date)[0]; order = np.argsort(inv, kind='stable'); cuts = np.r_[0, np.cumsum(np.bincount(inv))]
    y, pb, pf = P.y.to_numpy(), P.pb.to_numpy(), P.pf.to_numpy(); rng = np.random.default_rng(seed); nd = len(cuts) - 1; out = []
    for _ in range(reps):
        ii = np.concatenate([order[cuts[k]:cuts[k + 1]] for k in rng.integers(0, nd, nd)])
        out.append(W.auc(y[ii], pf[ii]) - W.auc(y[ii], pb[ii]))
    return [float(np.nanpercentile(out, 5)), float(np.nanpercentile(out, 95))]


def lean_events(A, adr):
    """R events on out-of-sample causal points: forecast in its top decile of the prior 20 sessions (same part) AND one-sided 60-minute flow
    ('F', top third) or two-sided flow ('C', bottom third); 60-minute refractory per (trade date, part, kind). Direction = the flow's side."""
    A = A.reset_index(drop=True)
    hi = A.pf.to_numpy() >= Q.prior_quantiles(A, 'pf', [HI_PCT])[:, 0]
    oq = Q.prior_quantiles(A, 'os60', [OS_LO, OS_HI])
    ok = hi & (A.lean.to_numpy() != 0)
    kinds = {'F': ok & (A.os60.to_numpy() >= oq[:, 1]), 'C': ok & (A.os60.to_numpy() <= oq[:, 0])}
    ns, g = A.ns.to_numpy(), pd.factorize(A.trade_date)[0] * 2 + (A.part == 'RTH').to_numpy(int)
    out = []
    for kind, m in kinds.items():
        keep, last = [], {}
        for i in np.flatnonzero(m):
            if g[i] in last and ns[i] - last[g[i]] < REFRACT * NS_MIN:
                continue
            last[g[i]] = ns[i]; keep.append(i)
        T = A.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'pb', 'pf', 'os60', 'lean', 'px60', 'flow_prog']].copy()
        T['kind'] = kind
        out.append(T)
    T = pd.concat(out, ignore_index=True)
    T['s'] = T.lean.astype(int)                                              # RIDE the side the aggressors lean to
    T['agree'] = T.lean == T.px60
    T['adr'] = adr.reindex(T.trade_date).to_numpy(float)
    T['start_ns'] = T.ns + NS_MIN
    return T


def counts(D):
    return {p: dict(causal_points=int((D.part == p).sum()), labelled_points=int(((D.part == p) & D.lab).sum()), days=int(D[D.part == p].trade_date.nunique()),
                    per_year={str(y): int(n) for y, n in D[D.part == p].trade_date.dt.year.value_counts().sort_index().items()}) for p in ('RTH', 'GLX')}


def count_stage():
    out = {}
    for root in ('NQ', 'ES'):
        B = frame(root); T = Q.triggers(B); R = W.readings_plus(B)
        D, _ = build(R, T, with_label=False)
        out[root] = dict(with_ticks=float(B.sv.notna().mean()), **counts(D))
        del B, R, D; gc.collect()
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES 1-min bars + per-minute trade aggregates {EXPLORE[0]}..{EXPLORE[1]}', kind='EXPLORE', tests=4,
        label='Break forecast with trade-level warning signs (C: baseline vs + 8 trade signs, walk-forward 2018-2025) and riding the one-sided flow lean at high-forecast points (R); RTH, Globex',
        script='scripts/edge_plan/break_flow.py', prereg=PREREG, claimSlug=FAMILY, ref='break_flow_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def process(root, alone=False):
    """One market: C statistics per part, R events with their rides, the lean before every trigger."""
    B = frame(root); T = Q.triggers(B); R = W.readings_plus(B)
    D, Lr = build(R, T)
    adr = Q.adr20(B); Bk = B[['ns', 'open', 'high', 'low', 'close', 'contract', 'trade_date']].copy()
    del B, R; gc.collect()
    folds, C, As, one = W.year_folds(), {}, [], {}
    for p in ('RTH', 'GLX'):
        A, coef = walk2(D[D.part == p], folds)
        P = A[A.lab]
        C[p] = {**W.c_stats(P[['trade_date', 'y', 'pb', 'pf']], eras=ERAS), 'auc_gain_ci90': auc_gain_ci(P), 'coef_last_fold': coef, 'causal_oos_points': int(len(A))}
        As.append(A)
        print(root, p, json.dumps({k: v for k, v in C[p].items() if k != 'eras'}, default=str), flush=True)
        if alone:                                                            # descriptive: each trade sign alone on top of the baseline
            X = D[(D.part == p) & D.lab]; one[p] = {}
            for w in TRADE:
                Pw, _ = W.walk(X, BASE, BASE + [w], folds)
                one[p][w] = dict(auc_gain=W.auc(Pw.y, Pw.pf) - W.auc(Pw.y, Pw.pb), d=float((W.ll(Pw.y, Pw.pb) - W.ll(Pw.y, Pw.pf)).mean()))
            print(root, p, 'alone', json.dumps(one[p]), flush=True)
    A = pd.concat(As, ignore_index=True).sort_values('ns', kind='stable').reset_index(drop=True)
    E = Q.ride(Bk, lean_events(A, adr)); E = E[E.ride_a.notna()].reset_index(drop=True)
    return dict(C=C, E=E, L=Lr, alone=one)


def r_stats(X, Y):
    from zlookback import boot_diff
    Fd, Cd = X[X.kind == 'F'], X[X.kind == 'C']
    m = Q.boot_mean(Fd.ride_a.to_numpy(float), Fd.trade_date.to_numpy(), seed=SEED)
    mm = Q.boot_mean(Fd.ride_a.to_numpy(float), Fd.trade_date.dt.to_period('M').astype(str).to_numpy(), seed=SEED)
    dd = boot_diff(Fd.trade_date.to_numpy(), Fd.ride_a.to_numpy(float), Cd.trade_date.to_numpy(), Cd.ride_a.to_numpy(float), seed=SEED)
    era = lambda Z, lo, hi: float(Z[(Z.trade_date >= lo) & (Z.trade_date <= hi)].ride_a.mean())   # noqa: E731
    cut = lambda col, names: {names[bool(k)]: [int(len(z)), float(z.ride_a.mean()), float(z.usd.mean())] for k, z in Fd.groupby(col)}   # noqa: E731
    return dict(effect=float(Fd.ride_a.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=W.pval(m), p_month=W.pval(mm),
                n=int(len(Fd)), days=int(Fd.trade_date.nunique()), usd=float(Fd.usd.mean()), mde=2.49 * float(np.std(m)),
                eras={k: era(Fd, lo, hi) for k, lo, hi in ERAS}, es=float(Y[Y.kind == 'F'].ride_a.mean()),
                control=dict(n=int(len(Cd)), ride=float(Cd.ride_a.mean()), usd=float(Cd.usd.mean())),
                f_minus_c=dict(effect=float(Fd.ride_a.mean() - Cd.ride_a.mean()), ci90=[float(np.percentile(dd, 5)), float(np.percentile(dd, 95))]),
                by_lean=cut(Fd.lean > 0, {True: 'buyers lean (long)', False: 'sellers lean (short)'}),
                by_agree=cut('agree', {True: 'price already going that way', False: 'price flat or against (absorbed)'}))


def lean_hit(Lr):
    """Descriptive: did the 60-minute flow lean read 15 minutes before a trigger point the way the break went?"""
    out = {}
    for p in ('RTH', 'GLX'):
        X = Lr[(Lr.part == p) & (Lr.lean != 0)]
        hit = (X.lean == X.s).to_numpy(float); top = X.os60 >= X.os60.quantile(2 / 3)
        m = Q.boot_mean(hit, X.trade_date.to_numpy(), seed=SEED)
        out[p] = dict(n=int(len(X)), hit=float(hit.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))],
                      one_sided_third=[int(top.sum()), float(hit[top.to_numpy()].mean())])
    return out


def tests(N, E):
    res = {}
    for p in ('RTH', 'GLX'):
        res[f'C_{p}'] = {**N['C'][p], 'es_d': E['C'][p]['d'], 'alone': N['alone'].get(p)}
        res[f'R_{p}'] = r_stats(N['E'][N['E'].part == p], E['E'][E['E'].part == p])
    keys = ['C_RTH', 'C_GLX', 'R_RTH', 'R_GLX']
    for k, a in zip(keys, V.holm([res[k]['p'] for k in keys])):
        r = res[k]; r['holm'] = float(a)
        if k[0] == 'C':
            r['pass'] = bool(a < 0.10 and r['auc_gain'] >= AUC_FLOOR and all(e['d'] > 0 for e in r['eras'].values()) and r['es_d'] > 0)
        else:
            r['lead'] = bool(a < 0.10 and r['effect'] >= FLOOR and min(r['eras'].values()) > 0 and r['es'] > 0 and r['usd'] > 0)
    res['lean_before_break'] = lean_hit(N['L'])
    return res


def main_run():
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and not os.path.exists(os.path.join(OUT, 'result.json')):
        print('resuming under', open(mk).read().strip(), flush=True)       # the look is in the ledger and no outcome was saved: no second look
    else:
        look = log_look(json.load(open(os.path.join(OUT, 'counts.json')))); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    N = process('NQ', alone=True); N['E'].to_parquet(os.path.join(OUT, 'events_NQ.parquet'))
    E = process('ES'); E['E'].to_parquet(os.path.join(OUT, 'events_ES.parquet'))
    res = tests(N, E)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k in ('C_RTH', 'C_GLX'):
        r = res[k]
        print(f"{k}: d {r['d']:+.5f} p {r['p']:.4f} Holm {r['holm']:.3f} AUC {r['auc_base']:.4f} -> {r['auc_full']:.4f} ({r['auc_gain']:+.4f}, 90% {r['auc_gain_ci90']}) "
              f"eras {json.dumps({e: round(v['d'], 5) for e, v in r['eras'].items()})} ES d {r['es_d']:+.5f} base rate {r['base_rate']:.4f} n {r['n']} PASS {r['pass']}")
    for k in ('R_RTH', 'R_GLX'):
        r = res[k]
        print(f"{k}: ride {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} month-p {r['p_month']:.4f} n {r['n']} / {r['days']} d ${r['usd']:+.2f} "
              f"MDE {r['mde']:.3f} eras {json.dumps({e: round(v, 3) for e, v in r['eras'].items()})} ES {r['es']:+.3f} | control {r['control']} | F-C {r['f_minus_c']} | {r['by_lean']} | {r['by_agree']} | LEAD {r['lead']}")
    print('lean before break', json.dumps(res['lean_before_break']))


# ---------------------------------------------------------------- selftest (synthetic only)
def bsynth(n_days, seed, plant=False):
    """RTH-only GARCH minutes with net aggressor flow sv loosely tied to the price change. plant: on ~60% of days an hour of one-sided flow
    (+-45 a minute) that moves price not at all, then a 15-minute burst the same way: a break announced only by the trades."""
    rng = np.random.default_rng(seed)
    r, hs = W.garch(n_days * 389, rng)
    sv = (12 * r / hs + rng.normal(0, 30, len(r))).round()
    for d in range(n_days if plant else 0):
        if rng.random() < 0.6:
            m0 = d * 389 + int(rng.integers(150, 300)); s = rng.choice([-1.0, 1.0])
            sv[m0 - 60:m0] += s * 45; r[m0:m0 + 15] += s * 1.2 * hs[m0:m0 + 15]
    return W.bars_from(2.0 * r, n_days, seed=seed).assign(sv=sv, vol=np.abs(sv) + 60.0, n=40.0, svdp=sv * 2.0 * r, svsq=sv ** 2)


def syn(seed, plant):
    B = bsynth(200, seed, plant); T = Q.triggers(B); R = W.readings_plus(B)
    D, Lr = build(R, T)
    ch = np.array_split(np.sort(D.trade_date.unique()), 5)
    A, _ = walk2(D, [(c[0], c[0], c[-1]) for c in ch[1:]])
    E = Q.ride(B, lean_events(A, Q.adr20(B))); E = E[E.ride_a.notna()]
    return W.c_stats(A[A.lab][['trade_date', 'y', 'pb', 'pf']], eras=(), reps=500), E, Lr[Lr.lean != 0]


def selftest():
    B = bsynth(40, 1); R1 = W.readings_plus(B); F1 = trade_features(R1); i0 = 39 * 389 + 200
    B2 = B.copy(); late = B2.ns > B.ns.iloc[i0]
    B2.loc[late, ['sv', 'svdp', 'svsq', 'vol', 'n']] *= 5; B2.loc[late, ['open', 'high', 'low', 'close']] += 40
    F2 = trade_features(W.readings_plus(B2))
    assert np.allclose(F1.iloc[:i0 + 1].to_numpy(float), F2.iloc[:i0 + 1].to_numpy(float), equal_nan=True) and F1[TRADE].iloc[i0 - 20:i0 + 1].notna().all().all()
    print('S1 trade signs causal ok')
    ns = np.arange(300) * NS_MIN; g = np.zeros(300, int); clock = 600 + np.arange(300); sess = np.full(300, 30)
    tns, tg = np.array([200 * NS_MIN]), np.array([0])
    y, keep = W.label_and_keep(ns, g, clock, sess, tns, tg); ck = causal_keep(ns, g, clock, sess, tns, tg)
    assert list(np.flatnonzero(ck)) == [i for i in range(0, 300, 5) if not 200 <= i < 260] and not (keep & ~ck).any()
    print('S2 causal points ok (every 5-minute point except the hour after a trigger; row 285 labelled points are a subset)')
    fp, rides, hits = 0, [], []
    for s in range(8):
        st, E, Lr = syn(700 + s, False)
        fp += int(st['p'] < 0.05 and st['auc_gain'] >= AUC_FLOOR and st['d'] > 0)
        rides.append(E[E.kind == 'F'].ride_a.to_numpy()); hits.append((Lr.lean == Lr.s).to_numpy())
    rides, hits = np.concatenate(rides), np.concatenate(hits)
    print('S3 nulls: C false passes %d / 8; ride of the lean %+.3f (N %d); lean hit before a break %.3f (N %d)' % (fp, rides.mean(), len(rides), hits.mean(), len(hits)))
    assert fp <= 2 and abs(rides.mean()) < 0.12 and abs(hits.mean() - 0.5) < 0.06
    st, E, Lr = syn(790, True); f = E[E.kind == 'F']
    pr = W.pval(Q.boot_mean(f.ride_a.to_numpy(float), f.trade_date.to_numpy()))
    print('S4 planted: C p %.4f AUC %.3f -> %.3f (%+.3f); ride of the lean %+.3f (N %d, p %.4f); lean hit before a break %.3f' % (
        st['p'], st['auc_base'], st['auc_full'], st['auc_gain'], f.ride_a.mean(), len(f), pr, (Lr.lean == Lr.s).mean()))
    assert st['p'] < 0.05 and st['auc_gain'] >= AUC_FLOOR and f.ride_a.mean() > 0.15 and pr < 0.01 and (Lr.lean == Lr.s).mean() > 0.7
    print('selftest: 4/4 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    {'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
