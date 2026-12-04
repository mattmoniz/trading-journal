"""Seeing the break coming (register row 285, FROZEN prereg docs/WAKEUP_SCIENCE_PREREG_20261204.md, family / claim wakeup_science_20261204).
User 2026-12-04: "Start rocket science stage. What should I expect from how you test this and how it's different from what just failed".
  A1 fake histories: every 1-min bar mirrored by a fair coin (all calm / busy stretches, ranges and |changes| kept, direction random)
     -> how often row 284's own T1 test finds a lead in pure noise (false-lead rate) and where the real look-841 lead ranks;
  A2 regime-honest p for row 284's explore lead (day-block vs month-block vs stationary bootstrap; look 841's events, no new test);
  C  is a break coming? A row 284 wake-up whose whole 15-min window starts 15-45 min after t, forecast at every 5-min point from the
     stillness warning signs + volume + the other market, on top of activity + clock; walk-forward logistic, daily log-loss difference;
  D  a causal Bayes on/off switch on row 284's QUIET-origin rides vs a circular-shift placebo of its own ON/OFF sequence.
Row 284's readings / triggers / ride / boot_mean are imported unchanged (hr-022); stats from scripts/quant/validate.py.
Stages: selftest | count (decision points only, no outcome) | fakes (A1; logs its own look, tests 0) | run (A2, C, D; ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/wakeup_science.py <stage>"""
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
import quiet_wakeup as Q  # noqa: E402

FAMILY = 'wakeup_science_20261204'
PREREG = 'docs/WAKEUP_SCIENCE_PREREG_20261204.md'
EXPLORE = Q.EXPLORE
ERAS = (('E1', '2016-09-09', '2019-12-31'), ('E2', '2020-01-01', '2022-12-31'), ('E3', '2023-01-01', '2025-05-16'))
C_ERAS = (('2018-19', '2018-01-01', '2019-12-31'), ('E2', '2020-01-01', '2022-12-31'), ('E3', '2023-01-01', '2025-05-16'))
TEST_YEARS = tuple(range(2018, 2026))
K_FAKE, FAKE_SEED, SEED = 200, 285_100, 285_001
STEP, H_LO, H_HI, CALM, WIN, DAC, WARM = 5, 15, 45, 60, 60, 15, 25
NS_MIN = DA.NS_MIN
DAY_NS = 86400 * 10**9
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'wakeup_science')
LOOK841 = {'RTH': (595, 0.08571428571428572), 'GLX': (257, 0.12840466926070038)}
BASE = ['lq', 'ltrend', 'lrvol', 'vr15', 'vr60']                       # + 30-min clock buckets
WARN = ['ac1_60', 'd_ac1', 'comp60', 'eff60', 'absz5', 'vol_accel', 'other_stir', 'corr60']
SWITCH_DAYS, SWITCH_MIN = 90, 5


def pval(m):
    """Row 284's convention: share of bootstrap means <= 0 (plus-one rule)."""
    return float((1 + np.sum(np.asarray(m) <= 0)) / (len(m) + 1))


def log_look(tests, label, ref, notes, kind='EXPLORE'):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES 1-min {EXPLORE[0]}..{EXPLORE[1]}', kind=kind, tests=tests, label=label,
        script='scripts/edge_plan/wakeup_science.py', prereg=PREREG, claimSlug=FAMILY, ref=ref, notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def explore_minutes(root):
    B = DA.minutes(root)
    return B[(B.trade_date >= EXPLORE[0]) & (B.trade_date <= EXPLORE[1])].reset_index(drop=True)


# ---------------------------------------------------------------- A1: fake histories
def fake_history(B, seed):
    """Each bar mirrored by an independent fair coin: gap from the previous close and body x (+1 / -1), wicks swapped on -1. Keeps every
    |1-min change| and bar range exactly; contract segments restart at the real first open. B sorted by ns."""
    rng = np.random.default_rng(seed)
    o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close'))
    k = B.contract.to_numpy()
    newc = np.r_[True, k[1:] != k[:-1]]
    eps = rng.choice(np.array([-1.0, 1.0]), len(B))
    gap = np.where(newc, 0.0, o - np.r_[np.nan, c[:-1]])
    body = c - o
    uw, lw = h - np.maximum(o, c), np.minimum(o, c) - l
    step = eps * (gap + body)
    cs = np.cumsum(step)
    st = np.flatnonzero(newc)
    seg = np.cumsum(newc) - 1
    c2 = cs + (o[st] - (cs[st] - step[st]))[seg]
    o2 = c2 - eps * body
    hi = np.maximum(o2, c2) + np.where(eps > 0, uw, lw)
    lo = np.minimum(o2, c2) - np.where(eps > 0, lw, uw)
    return B.assign(open=o2, high=hi, low=lo, close=c2)


def t1_on(T, part, n, seed):
    X = T[(T.part == part) & (T.origin == 'QUIET')]
    m = Q.boot_mean(X.ride_a.to_numpy(float), X.trade_date.to_numpy(), n=n, seed=seed)
    return dict(n=int(len(X)), all=int((T.part == part).sum()), effect=float(X.ride_a.mean()), p=pval(m), usd=float(X.usd.mean()))


def run_fakes():
    os.makedirs(OUT, exist_ok=True)
    path, mark = os.path.join(OUT, 'fakes.jsonl'), os.path.join(OUT, 'fakes_look.txt')
    if not os.path.exists(mark):
        lk = log_look(0, 'A1: row 284 T1 test on 200 sign-randomized fake histories of NQ explore (method calibration, no real outcome read)',
                      'wakeup_science_20261204_fakes', {'K': K_FAKE, 'seed0': FAKE_SEED})
        open(mark, 'w').write(lk + '\n'); print(lk)
    done = sum(1 for _ in open(path)) if os.path.exists(path) else 0
    B = explore_minutes('NQ')
    for i in range(done, K_FAKE):
        F = fake_history(B, FAKE_SEED + i)
        T = Q.ride(F, Q.triggers(F))
        T = T[T.ride_a.notna()]
        rec = {'i': i, **{p: t1_on(T, p, 2000, SEED + i) for p in ('RTH', 'GLX')}}
        with open(path, 'a') as f:
            f.write(json.dumps(rec) + '\n')
        if i % 10 == 0:
            print(i, json.dumps(rec), flush=True)
    return summarize_fakes()


def summarize_fakes():
    R = [json.loads(x) for x in open(os.path.join(OUT, 'fakes.jsonl'))]
    out = {'K': len(R)}
    for p in ('RTH', 'GLX'):
        e = np.array([r[p]['effect'] for r in R]); ps = np.array([r[p]['p'] for r in R])
        real = LOOK841[p][1]
        out[p] = dict(false_lead_rate=float(np.mean(ps < 0.05)), band=[0.020, 0.085], above_band=bool(np.mean(ps < 0.05) > 0.085),
                      real_effect=real, real_rank_p=float((1 + np.sum(e >= real)) / (len(e) + 1)), fake_mean=float(e.mean()), fake_sd=float(e.std()),
                      fake_q95=float(np.quantile(e, 0.95)), mde=2.49 * float(e.std()), fake_n_median=float(np.median([r[p]['n'] for r in R])),
                      fake_usd_mean=float(np.mean([r[p]['usd'] for r in R])))
    json.dump(out, open(os.path.join(OUT, 'fakes_summary.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))
    return out


# ---------------------------------------------------------------- A2: regime-honest p for row 284's explore lead
def era_of(dates):
    d = pd.to_datetime(pd.Series(dates)).to_numpy()
    out = np.full(len(d), '', dtype=object)
    for name, lo, hi in ERAS:
        out[(d >= np.datetime64(lo)) & (d <= np.datetime64(hi))] = name
    return out


def part_a2():
    T = pd.read_parquet(os.path.join(Q.OUT, 'triggers_NQ.parquet'))
    T = T[(T.trade_date <= EXPLORE[1]) & T.ride_a.notna()]
    out = {}
    for p in ('RTH', 'GLX'):
        X = T[(T.part == p) & (T.origin == 'QUIET')].sort_values('ns')
        a = X.ride_a.to_numpy(float)
        assert len(X) == LOOK841[p][0] and abs(a.mean() - LOOK841[p][1]) < 1e-12, f'A2 {p}: not look 841 ({len(X)}, {a.mean()})'
        md = Q.boot_mean(a, X.trade_date.to_numpy(), n=10000, seed=SEED)
        mm = Q.boot_mean(a, X.trade_date.dt.to_period('M').astype(str).to_numpy(), n=10000, seed=SEED)
        ci = lambda m: [float(np.percentile(m, 5)), float(np.percentile(m, 95))]  # noqa: E731
        e = era_of(X.trade_date)
        out[p] = dict(n=int(len(a)), effect=float(a.mean()), day=dict(p=pval(md), ci90=ci(md)), month=dict(p=pval(mm), ci90=ci(mm)),
                      stationary=dict(p=V.stationary_boot_p(a, reps=10000, seed=SEED), ci90=V.block_ci(a, 0.90, reps=10000, seed=SEED + 1),
                                      block=V.optimal_block(a)),
                      by_era={k: [int((e == k).sum()), float(a[e == k].mean()), float(X.usd.to_numpy()[e == k].mean())] for k, _, _ in ERAS})
        out[p]['width_ratio_month_vs_day'] = (out[p]['month']['ci90'][1] - out[p]['month']['ci90'][0]) / (out[p]['day']['ci90'][1] - out[p]['day']['ci90'][0])
        out[p]['regime_carried'] = bool(out[p]['day']['p'] < 0.05 and out[p]['month']['p'] > 0.10)
    return out


# ---------------------------------------------------------------- C: is a break coming?
def roll(x, n, g):
    """Sum of x over the last n bars when all n are finite and in the same group (groups contiguous in time), else NaN."""
    x = np.asarray(x, float); fin = np.isfinite(x)
    cs = np.r_[0.0, np.cumsum(np.where(fin, x, 0.0))]; cf = np.r_[0, np.cumsum(fin)]
    i = np.arange(len(x)); j = i - n + 1; jj = np.clip(j, 0, None)
    ok = (j >= 0) & (g[jj] == g) & ((cf[i + 1] - cf[jj]) == n)
    return np.where(ok, cs[i + 1] - cs[jj], np.nan)


def gshift(x, k, g):
    y = np.full(len(x), np.nan); y[k:] = np.asarray(x, float)[:-k]
    gg = np.r_[np.full(k, -1), g[:-k]]
    return np.where(gg == g, y, np.nan)


def corr_from(sx, sy, sxx, syy, sxy, m):
    vx, vy = sxx - sx * sx / m, syy - sy * sy / m
    with np.errstate(invalid='ignore', divide='ignore'):
        return np.where((vx > 0) & (vy > 0), (sxy - sx * sy / m) / np.sqrt(np.abs(vx * vy)), np.nan)


def same_clock_ratio(R, v):
    """v / its median at the same clock minute over the prior 20 trade dates (>= 10; NaN-tolerant, cv-134)."""
    X = pd.DataFrame({'d': R.trade_date.to_numpy(), 'clock': R.clock.to_numpy(), 'v': v}).pivot_table(index='d', columns='clock', values='v', aggfunc='last').sort_index()
    ref = X.rolling(Q.NREF, min_periods=Q.MINREF).median().shift(1).stack()
    return v / ref.reindex(pd.MultiIndex.from_arrays([R.trade_date.to_numpy(), R.clock.to_numpy()])).to_numpy(float)


def readings_plus(B):
    R = Q.readings(B)
    R['q'] = Q.same_clock_q(R)
    return R


def features(R, O):
    """Baseline + warning-sign readings for every bar of R (this market) from bars <= t; O = the other market's readings (by ns)."""
    g, r, sig = R._g.to_numpy(), R._r.to_numpy(float), R.sigma.to_numpy(float)
    vol, h, l, k, ns = R.volume.to_numpy(float), R.high.to_numpy(float), R.low.to_numpy(float), R.contract.to_numpy(), R.ns.to_numpy()
    F = pd.DataFrame(index=R.index)
    with np.errstate(invalid='ignore', divide='ignore'):
        F['lq'] = np.log(R.q.to_numpy(float))
        F['ltrend'] = np.log(sig / R.sig_prev45.to_numpy(float))
        F['lrvol'] = np.log(same_clock_ratio(R, roll(vol, 30, g)))
        F['vr15'] = np.log(roll(r * r, 15, g) / 15 / sig ** 2)
        F['vr60'] = np.log(roll(r * r, WIN, g) / WIN / sig ** 2)
        rl, m = gshift(r, 1, g), WIN - 1
        a1 = corr_from(roll(r, m, g), roll(rl, m, g), roll(r * r, m, g), roll(rl * rl, m, g), roll(r * rl, m, g), m)
        F['ac1_60'] = a1
        F['d_ac1'] = a1 - gshift(a1, DAC, g)
        j = np.arange(len(g)) - (WIN - 1); jj = np.clip(j, 0, None)
        okw = (j >= 0) & (g[jj] == g) & (k[jj] == k)
        rng_ = pd.Series(h).rolling(WIN).max().to_numpy() - pd.Series(l).rolling(WIN).min().to_numpy()
        F['comp60'] = np.where(okw, np.log(rng_ / (sig * np.sqrt(WIN))), np.nan)
        F['eff60'] = np.abs(roll(r, WIN, g)) / roll(np.abs(r), WIN, g)
        z5 = roll(r, 5, g) / (sig * np.sqrt(5))
        F['absz5'] = np.abs(z5)
        F['vol_accel'] = np.log(same_clock_ratio(R, roll(vol, 15, g) / roll(vol, WIN, g)))
        on, og, orr, osig = O.ns.to_numpy(), O._g.to_numpy(), O._r.to_numpy(float), O.sigma.to_numpy(float)
        oz5 = roll(orr, 5, og) / (osig * np.sqrt(5))
        ix = np.clip(np.searchsorted(on, ns), 0, len(on) - 1); hit = on[ix] == ns
        oz5m, orm = np.where(hit, oz5[ix], np.nan), np.where(hit, orr[ix], np.nan)
        F['other_stir'] = np.abs(oz5m) - F.absz5.to_numpy()
        both = np.isfinite(r) & np.isfinite(orm); x, y = np.where(both, r, np.nan), np.where(both, orm, np.nan)
        F['corr60'] = corr_from(roll(x, WIN, g), roll(y, WIN, g), roll(x * x, WIN, g), roll(y * y, WIN, g), roll(x * y, WIN, g), WIN)
    return F.replace([np.inf, -np.inf], np.nan)


def label_and_keep(ns, g, clock, sess, tns, tg):
    """Pure. keep: 5-minute point, warm, horizon covered by the same group, no trigger of the same group in the 60 min up to t, no trigger
    in (t, t + 15 min) (its window overlaps t: neither coming nor not). y: a trigger at a bar in [t + 15, t + 45 min]. tns sorted."""
    cand = (clock % STEP == 0) & (sess >= WARM)
    j = np.searchsorted(ns, ns + H_HI * NS_MIN, 'right') - 1
    cover = (g[j] == g) & (ns[j] >= ns + (H_HI - 5) * NS_MIN)
    if len(tns) == 0:
        return np.zeros(len(ns), bool), cand & cover
    last = len(tns) - 1
    nf = np.searchsorted(tns, ns, 'right')                      # first trigger after t
    amb = (nf <= last) & (tns[np.minimum(nf, last)] < ns + H_LO * NS_MIN)
    nx = np.searchsorted(tns, ns + H_LO * NS_MIN, 'left')
    y = (nx <= last) & (tns[np.minimum(nx, last)] <= ns + H_HI * NS_MIN)
    pv = nf - 1; pvc = np.maximum(pv, 0)
    calm = ~((pv >= 0) & (tg[pvc] == g) & (ns - tns[pvc] < CALM * NS_MIN))
    return y, cand & cover & calm & ~amb


def build_c(R, O, T, with_label=True):
    ns, g = R.ns.to_numpy(), R._g.to_numpy()
    sess = pd.factorize(R.trade_date)[0]
    tns = np.sort(T.ns.to_numpy()); tg = g[np.searchsorted(ns, tns)]
    y, keep = label_and_keep(ns, g, R.clock.to_numpy(), sess, tns, tg)
    F = features(R, O)
    D = F.assign(trade_date=R.trade_date.to_numpy(), part=R.part.to_numpy(), cb=(R.clock // 30).to_numpy(), clock=R.clock.to_numpy())
    if with_label:
        D['y'] = y.astype(int)
    return D[keep].dropna(subset=BASE + WARN).reset_index(drop=True)


def design(D, cols, buckets):
    return np.column_stack([D[cols].to_numpy(float)] + [(D.cb.to_numpy() == b).astype(float) for b in buckets])


def fit_predict(tr, te, cols):
    from sklearn.linear_model import LogisticRegression
    buckets = np.sort(tr.cb.unique())
    Xtr, Xte = design(tr, cols, buckets), design(te, cols, buckets)
    mu, sd = Xtr.mean(0), Xtr.std(0); sd[sd == 0] = 1.0
    m = LogisticRegression(C=1.0, max_iter=1000).fit((Xtr - mu) / sd, tr.y.to_numpy())
    return m.predict_proba((Xte - mu) / sd)[:, 1], dict(zip(cols, m.coef_[0][:len(cols)].round(4).tolist()))


def walk(D, base, full, folds):
    """folds: [(train_end_exclusive, test_lo, test_hi)]. Out-of-sample rows with pb (baseline) and pf (full); last fold's full coefficients."""
    out, coef = [], None
    for tr_end, lo, hi in folds:
        tr = D[D.trade_date < tr_end]
        if len(tr):
            tr = tr[tr.trade_date < tr.trade_date.max()]           # drop the last training session (label overlap)
        te = D[(D.trade_date >= lo) & (D.trade_date <= hi)]
        if len(te) == 0 or tr.y.sum() < 20:
            continue
        pb, _ = fit_predict(tr, te, base)
        pf, coef = fit_predict(tr, te, full)
        out.append(te[['trade_date', 'y']].assign(pb=pb, pf=pf))
    return (pd.concat(out, ignore_index=True) if out else None), coef


def ll(y, p):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def auc(y, p):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, p)) if 0 < np.sum(y) < len(y) else float('nan')


def c_stats(P, eras=C_ERAS, reps=2000):
    P = P.assign(d=ll(P.y.to_numpy(), P.pb.to_numpy()) - ll(P.y.to_numpy(), P.pf.to_numpy()))
    dd = P.groupby('trade_date').d.mean()
    h = V.hac_mean_test(dd.to_numpy()); pb = V.stationary_boot_p(dd.to_numpy(), reps=reps, seed=SEED)
    out = dict(n=int(len(P)), days=int(len(dd)), pos=int(P.y.sum()), base_rate=float(P.y.mean()), d=float(dd.mean()), p_hac=float(h['p_one']),
               p_boot=float(pb), auc_base=auc(P.y, P.pb), auc_full=auc(P.y, P.pf))
    out['p'] = max(out['p_hac'], out['p_boot'])
    out['auc_gain'] = out['auc_full'] - out['auc_base']
    out['eras'] = {}
    for name, lo, hi in eras:
        Z = P[(P.trade_date >= lo) & (P.trade_date <= hi)]; x = dd[(dd.index >= pd.Timestamp(lo)) & (dd.index <= pd.Timestamp(hi))]
        out['eras'][name] = dict(n=int(len(Z)), pos=int(Z.y.sum()), d=float(x.mean()) if len(x) else float('nan'),
                                 auc_base=auc(Z.y, Z.pb) if len(Z) else float('nan'), auc_full=auc(Z.y, Z.pf) if len(Z) else float('nan'))
    return out


def year_folds(years=TEST_YEARS):
    return [(pd.Timestamp(f'{y}-01-01'), pd.Timestamp(f'{y}-01-01'), pd.Timestamp(f'{y}-12-31')) for y in years]


def part_c(Ds):
    folds, res = year_folds(), {}
    for root, D in Ds.items():
        for p in ('RTH', 'GLX'):
            P, coef = walk(D[D.part == p], BASE, BASE + WARN, folds)
            res[f'{root}_{p}'] = {**c_stats(P), 'coef_last_fold': coef}
            print(root, p, json.dumps({k: v for k, v in res[f'{root}_{p}'].items() if k != 'eras'}, default=str), flush=True)
    adj = V.holm([res['NQ_RTH']['p'], res['NQ_GLX']['p']])
    for p, a in zip(('RTH', 'GLX'), adj):
        r = res[f'NQ_{p}']; r['holm'] = float(a)
        r['pass'] = bool(a < 0.10 and r['auc_gain'] >= 0.010 and all(e['d'] > 0 for e in r['eras'].values()) and res[f'ES_{p}']['d'] > 0)
    for p in ('RTH', 'GLX'):                                         # descriptive: each warning sign alone on top of the baseline (NQ)
        X = Ds['NQ'][Ds['NQ'].part == p]; one = {}
        for w in WARN:
            P, _ = walk(X, BASE, BASE + [w], folds)
            one[w] = dict(auc_gain=auc(P.y, P.pf) - auc(P.y, P.pb), d=float((ll(P.y, P.pb) - ll(P.y, P.pf)).mean()))
        res[f'NQ_{p}']['alone'] = one
        print('alone', p, json.dumps(one), flush=True)
    return res


# ---------------------------------------------------------------- D: a causal on/off switch for the intermittent continuation edge
def switch_on(ns, start_ns, ra, days=SWITCH_DAYS, nmin=SWITCH_MIN):
    """Event i is ON if, among events that fired in the `days` before it AND whose 120-min ride ended before its entry, there are >= nmin
    and rides > fails (Beta(1, 1) prior: posterior P(ride share > 1/2) > 1/2). No evidence = OFF."""
    end = start_ns + DA.HORIZON * NS_MIN
    on = np.zeros(len(ns), bool)
    for i in range(len(ns)):
        m = (ns < ns[i]) & (ns >= ns[i] - days * DAY_NS) & (end <= start_ns[i])
        if m.sum() >= nmin:
            on[i] = (ra[m] == 1).sum() > (ra[m] == -1).sum()
    return on


def part_d():
    T = pd.read_parquet(os.path.join(Q.OUT, 'triggers_NQ.parquet'))
    T = T[(T.trade_date <= EXPLORE[1]) & T.ride_a.notna()]
    res = {}
    for p in ('RTH', 'GLX'):
        X = T[(T.part == p) & (T.origin == 'QUIET')].sort_values('ns').reset_index(drop=True)
        ra, usd = X.ride_a.to_numpy(float), X.usd.to_numpy(float)
        on = switch_on(X.ns.to_numpy(), X.start_ns.to_numpy(), ra)
        pp, real, q95 = V.placebo_p(on.astype(float), usd, n=2000, seed=SEED, stat=np.sum)
        e = era_of(X.trade_date)
        res[p] = dict(n=int(len(X)), on_share=float(on.mean()), taken=int(on.sum()), taken_usd=float(usd[on].sum()), all_usd=float(usd.sum()),
                      taken_mean=float(usd[on].mean()) if on.any() else float('nan'), all_mean=float(usd.mean()), p=pp, placebo_q95=q95,
                      by_era={k: dict(n=int((e == k).sum()), on_share=float(on[e == k].mean()), taken=int((on & (e == k)).sum()),
                                      taken_usd=float(usd[on & (e == k)].sum()), all_usd=float(usd[e == k].sum()),
                                      taken_ride=float(ra[on & (e == k)].mean()) if (on & (e == k)).any() else None) for k, _, _ in ERAS})
    adj = V.holm([res['RTH']['p'], res['GLX']['p']])
    for p, a in zip(('RTH', 'GLX'), adj):
        r = res[p]; r['holm'] = float(a)
        r['pass'] = bool(a < 0.10 and r['taken_usd'] > r['all_usd'] and r['by_era']['E3']['taken_usd'] >= r['by_era']['E3']['all_usd'] and r['taken_mean'] > 0)
    return res


# ---------------------------------------------------------------- selftest helpers (synthetic only)
def bars_from(r, n_days, contracts=None, seed=0):
    days = pd.bdate_range('2024-01-02', periods=n_days); n = 389
    c = 20000.0 + np.cumsum(r); o = np.r_[20000.0, c[:-1]]
    t0 = np.repeat([pd.Timestamp(d.strftime('%Y-%m-%d') + ' 09:30', tz=DA.ET).tz_convert('UTC').as_unit('ns').value for d in days], n)
    i = np.tile(np.arange(n), n_days)
    vol = 100 + np.random.default_rng(seed).integers(0, 50, len(r))
    return pd.DataFrame({'ns': t0 + i * NS_MIN, 'trade_date': np.repeat(days, n), 'clock': 571 + i,
                         'contract': contracts if contracts is not None else 'NQH24', 'open': o, 'high': np.maximum(o, c) + 0.25,
                         'low': np.minimum(o, c) - 0.25, 'close': c, 'volume': vol.astype(float)})


def garch(n, rng, w=0.02, a=0.08, b=0.90):
    e = rng.standard_t(5, n) / np.sqrt(5 / 3); r = np.empty(n); hs = np.empty(n); hv, prev = 1.0, 0.0
    for t in range(n):
        hv = w + a * prev * prev + b * hv; hs[t] = np.sqrt(hv); r[t] = hs[t] * e[t]; prev = r[t]
    return r, hs


def gsynth(n_days, seed, plant=False):
    """RTH-only GARCH(1,1) t(5) minutes, no direction. plant: on ~60% of days a 15-min straight burst, preceded by an hour of HELD tape
    (lag-1 memory -0.4 at constant variance: each change tends to reverse, a tight range for the noise): the 'held up before breaking'
    warning by construction, invisible to activity. (A rising positive-memory ramp fired the 15-min rule inside the ramp itself.)"""
    rng = np.random.default_rng(seed)
    r, hs = garch(n_days * 389, rng)
    if plant:
        for d in range(n_days):
            if rng.random() < 0.6:
                m0 = d * 389 + int(rng.integers(150, 300)); s = rng.choice([-1.0, 1.0])
                for i in range(60):                                  # held: each change tends to reverse (negative memory) at constant variance
                    r[m0 - 60 + i] = -0.4 * r[m0 - 61 + i] + np.sqrt(1 - 0.16) * r[m0 - 60 + i]
                r[m0:m0 + 15] += s * 1.2 * hs[m0:m0 + 15]
    return bars_from(2.0 * r, n_days, seed=seed)


def synth_c(seed, plant):
    B, O = gsynth(200, seed, plant), gsynth(200, seed + 7777)
    D = build_c(readings_plus(B), readings_plus(O), Q.triggers(B))
    dates = np.sort(D.trade_date.unique()); ch = np.array_split(dates, 5)
    P, _ = walk(D, BASE, BASE + WARN, [(c[0], c[0], c[-1]) for c in ch[1:]])
    return c_stats(P, eras=(), reps=500)


def info_limit(reps=150, mu=0.8, k=0.25, seed=11):
    """S7: at equal false alarms per day on GARCH noise, does a CUSUM (k) catch a constant 30-min push earlier than row 284's rule?"""
    rng = np.random.default_rng(seed)
    def sig_of(r):
        al = 1 - 0.5 ** (1 / Q.HL); v = np.empty(len(r)); m = 1.0
        for t, x in enumerate(r):
            m = (1 - al) * m + al * x * x; v[t] = m
        return np.r_[np.full(Q.W, np.nan), np.sqrt(v)[:-Q.W]]
    def zeff(r, s):
        c = np.cumsum(r); mv = c - np.r_[np.full(15, np.nan), c[:-15]]
        path = np.convolve(np.abs(r), np.ones(15), 'full')[:len(r)]; path[:14] = np.nan
        return mv / (s * np.sqrt(15)), np.abs(mv) / path
    def cus(x, h, ref=60):
        sp = sn = 0.0; out = []; last = -10**9
        for t, v in enumerate(x):
            if not np.isfinite(v):
                continue
            sp = max(0.0, sp + v - k); sn = max(0.0, sn - v - k)
            if max(sp, sn) >= h and t - last >= ref:
                out.append(t); last = t; sp = sn = 0.0
        return out
    r0, _ = garch(200_000, rng); s0 = sig_of(r0); z, ef = zeff(r0, s0)
    zt, et = np.nanquantile(np.abs(z), 0.99), np.nanquantile(ef, 0.90)
    nz, last = 0, -10**9
    for i in np.flatnonzero((np.abs(z) >= zt) & (ef >= et)):
        if i - last >= 60:
            nz += 1; last = i
    lo, hi = 1.0, 40.0
    for _ in range(25):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if len(cus(r0 / s0, mid)) > nz else (lo, mid)
    dz, dc = [], []
    for _ in range(reps):
        r, hs = garch(900, rng); r[600:630] += mu * hs[600:630]; s = sig_of(r); z_, e_ = zeff(r, s); x = r / s
        hit = [i for i in range(600, 645) if z_[i] >= zt and e_[i] >= et]
        dz.append(hit[0] - 600 if hit else np.nan)
        sp, d = 0.0, np.nan
        for t in range(300, 645):
            if np.isfinite(x[t]):
                sp = max(0.0, sp + x[t] - k)
            if t >= 600 and sp >= hi:
                d = t - 600; break
        dc.append(d)
    return dict(z_delay=float(np.nanmedian(dz)), z_caught=float(np.mean(np.isfinite(dz))), c_delay=float(np.nanmedian(dc)), c_caught=float(np.mean(np.isfinite(dc))), h=hi)


def selftest():
    ok = 0
    # S1 fake history: |changes|, ranges, OHLC order kept; signs lose their memory; a new contract restarts at the real open
    rng = np.random.default_rng(1); e = rng.normal(0, 1, 389 * 30); r = np.empty_like(e); prev = 0.0
    for t, x in enumerate(e):
        prev = 0.5 * prev + x; r[t] = prev
    Bm = bars_from(r, 30, contracts=np.where(np.arange(len(r)) < 389 * 15, 'NQH24', 'NQM24'))
    F = fake_history(Bm, 3)
    seg = Bm.contract.to_numpy()[1:] == Bm.contract.to_numpy()[:-1]
    assert np.allclose(np.abs(np.diff(F.close))[seg], np.abs(np.diff(Bm.close))[seg]) and np.allclose(F.high - F.low, Bm.high - Bm.low)
    assert (F.low <= np.minimum(F.open, F.close) + 1e-9).all() and (F.high >= np.maximum(F.open, F.close) - 1e-9).all()
    ac = lambda x: float(np.corrcoef(x[1:], x[:-1])[0, 1])  # noqa: E731
    a_real, a_fake = ac(np.diff(Bm.close.to_numpy())[seg]), ac(np.diff(F.close.to_numpy())[seg])
    assert a_real > 0.4 and abs(a_fake) < 0.03, (a_real, a_fake)
    i2 = 389 * 15
    assert abs(F.open.iloc[i2] - Bm.open.iloc[i2]) < 1e-9 and abs(F.open.iloc[0] - Bm.open.iloc[0]) < 1e-9
    ok += 1; print('S1 fake history ok (lag-1 memory real %.2f -> fake %+.3f)' % (a_real, a_fake))
    # S2 causality: features at t do not move when bars after t change (this market and the other)
    B, O = gsynth(40, 2), gsynth(40, 3)
    F1 = features(readings_plus(B), readings_plus(O))
    i0 = 39 * 389 + 200; t0 = B.ns.iloc[i0]
    B2, O2 = B.copy(), O.copy()
    for X in (B2, O2):
        late = X.ns > t0
        X.loc[late, ['open', 'high', 'low', 'close']] += np.linspace(5, 300, late.sum())[:, None]
        X.loc[late, 'volume'] *= 3
    F2 = features(readings_plus(B2), readings_plus(O2))
    assert np.allclose(F1.iloc[:i0 + 1].to_numpy(float), F2.iloc[:i0 + 1].to_numpy(float), equal_nan=True)
    assert F1.iloc[i0 - 20:i0 + 1][BASE + WARN].notna().all().all(), 'features exist late in a warm session'
    ok += 1; print('S2 causal ok')
    # S3 label / keep on a hand-built group: trigger at bar 200
    ns = np.arange(300) * NS_MIN; g = np.zeros(300, int); clock = 600 + np.arange(300); sess = np.full(300, 30)
    y, keep = label_and_keep(ns, g, clock, sess, np.array([200 * NS_MIN]), np.array([0]))
    kt = np.flatnonzero(keep)
    assert list(kt) == list(range(0, 186, 5)), kt
    assert list(np.flatnonzero(y & keep)) == list(range(155, 186, 5)), np.flatnonzero(y & keep)
    ok += 1; print('S3 label ok')
    # S4 C test: 20 GARCH nulls stay within the binomial bound (<= 3 false passes at alpha 0.05); a planted warning is found
    fp, gains = 0, []
    for s in range(20):
        st = synth_c(900 + s, False); gains.append(st['auc_gain'])
        fp += int(st['p'] < 0.05 and st['auc_gain'] >= 0.010 and st['d'] > 0)
    pl = synth_c(990, True)
    print('S4 nulls: false passes %d / 20, AUC gain median %+.4f; planted: p %.4f AUC %.3f -> %.3f gain %+.3f' % (fp, np.median(gains), pl['p'], pl['auc_base'], pl['auc_full'], pl['auc_gain']))
    assert fp <= 3 and pl['p'] < 0.05 and pl['auc_gain'] >= 0.010
    ok += 1
    # S5 switch causal: flipping later outcomes never changes an earlier state
    rng = np.random.default_rng(5); n = 300
    ev = np.cumsum(rng.integers(1, 4, n)) * DAY_NS; ra = rng.choice([-1.0, 0.0, 1.0], n)
    on1 = switch_on(ev, ev + NS_MIN, ra); ra2 = ra.copy(); ra2[151:] *= -1
    on2 = switch_on(ev, ev + NS_MIN, ra2)
    assert (on1[:152] == on2[:152]).all() and not on1[:5].any()
    ok += 1; print('S5 switch causal ok (ON share %.2f)' % on1.mean())
    # S6 circular-shift placebo: ~ uniform on random outcomes; small on a planted regime
    low = 0
    for s in range(200):
        rr = np.random.default_rng(600 + s)
        sw = np.repeat(rr.random(30) < 0.5, 10).astype(float); u = rr.normal(0, 10, 300)
        low += int(V.placebo_p(sw, u, n=500, seed=s, stat=np.sum)[0] < 0.05)
    u = np.r_[np.full(150, 5.0), np.full(150, -5.0)] + np.random.default_rng(7).normal(0, 10, 300)
    on = switch_on(ev, ev + NS_MIN, np.sign(u))
    pr = V.placebo_p(on.astype(float), u, n=2000, seed=1, stat=np.sum)[0]
    print('S6 placebo: random %d / 200 below 0.05; planted regime p %.4f' % (low, pr))
    assert low <= 19 and pr < 0.01
    ok += 1
    # S7 information limit (prereg section 2): the CUSUM is not >= 3 minutes earlier at equal false alarms
    il = info_limit()
    print('S7 info limit:', json.dumps(il))
    assert il['c_delay'] > il['z_delay'] - 3
    ok += 1
    print(f'selftest: {ok}/7 pass')


def count_stage():
    Rs, Ts = {}, {}
    for root in ('NQ', 'ES'):
        B = explore_minutes(root); Ts[root] = Q.triggers(B); Rs[root] = readings_plus(B); del B
    out = {}
    for root, other in (('NQ', 'ES'), ('ES', 'NQ')):
        D = build_c(Rs[root], Rs[other], Ts[root], with_label=False)
        out[root] = {p: dict(points=int((D.part == p).sum()), days=int(D[D.part == p].trade_date.nunique()),
                             per_year={str(y): int(n) for y, n in D[D.part == p].trade_date.dt.year.value_counts().sort_index().items()},
                             triggers=int((Ts[root].part == p).sum())) for p in ('RTH', 'GLX')}
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


def main_run():
    os.makedirs(OUT, exist_ok=True)
    Rs, Ts = {}, {}
    for root in ('NQ', 'ES'):
        B = explore_minutes(root); Ts[root] = Q.triggers(B); Rs[root] = readings_plus(B); del B
    cnt = json.load(open(os.path.join(OUT, 'counts.json'))) if os.path.exists(os.path.join(OUT, 'counts.json')) else None
    lk = log_look(4, 'Row 285: C break coming (stillness warning signs + volume + other market vs activity + clock; RTH, Globex), D Bayes on/off switch on '
                  'row 284 QUIET rides (RTH, Globex); A2 regime-honest p (no new test)', 'wakeup_science_20261204_run1', {'counts': cnt})
    print(lk, flush=True)
    res = {'look': lk}
    save = lambda: json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)  # noqa: E731
    res['A2'] = part_a2(); save(); print('A2', json.dumps(res['A2'], default=str), flush=True)
    res['D'] = part_d(); save(); print('D', json.dumps(res['D'], default=str), flush=True)
    Ds = {'NQ': build_c(Rs['NQ'], Rs['ES'], Ts['NQ']), 'ES': build_c(Rs['ES'], Rs['NQ'], Ts['ES'])}
    del Rs
    res['C'] = part_c(Ds); save()
    for k in ('NQ_RTH', 'NQ_GLX'):
        r = res['C'][k]
        print(f"C {k}: d {r['d']:+.5f} p {r['p']:.4f} Holm {r['holm']:.4f} AUC {r['auc_base']:.4f} -> {r['auc_full']:.4f} ({r['auc_gain']:+.4f}) "
              f"eras {json.dumps({e: round(v['d'], 5) for e, v in r['eras'].items()})} ES d {res['C']['ES_' + k[3:]]['d']:+.5f} PASS {r['pass']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'fakes', 'fakes_summary', 'run'])
    a = ap.parse_args()
    {'selftest': selftest, 'count': count_stage, 'fakes': run_fakes, 'fakes_summary': summarize_fakes, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
