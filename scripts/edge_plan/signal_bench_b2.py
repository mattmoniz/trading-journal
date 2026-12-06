"""Row 331: the signal bench, batch 2 (prereg docs/SIGNAL_BENCH_B2_PREREG_20261205.md; family signal_bench_b2_20261205).
Question: among the break trades the plain rule takes, do 16 inputs about THE BREAK BAR ITSELF, THE PATH INTO IT and THE TIME OF DAY sort the better trades
from the worse ones, once side, market and the picker's 31 inputs are held equal?  NQ + ES + RTY, 2016-09-09..2025-05-16 (batch 1's trade table).
Changes from batch 1 (its section 8.2): the picker's inputs are among the controls, and HIGH / LOW is split inside each market-and-side cell.
No bar after 2025-05-16, none of 2010-2016.   Stages: selftest | feat (builds the inputs; no statistic on outcomes) | run (refuses a second run)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/signal_bench_b2.py <stage>"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import signal_bench as SB  # noqa: E402
import stacked_score as SS  # noqa: E402

FAMILY = CLAIM = 'signal_bench_b2_20261205'; PREREG = 'docs/SIGNAL_BENCH_B2_PREREG_20261205.md'; SCRIPT = 'scripts/edge_plan/signal_bench_b2.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'signal_bench_b2'); TABLE = os.path.join(OUT, 'pooled.parquet'); OLD, ROOTS, ALPHA = SB.OLD, SB.ROOTS, 0.05
TOUCH, CELL_MIN = 0.01, 20
BUCKETS = (('t_dead', 0, 5, '09:30-09:34'), ('t_open', 5, 15, '09:35-09:44'), ('t_am1', 15, 60, '09:45-10:29'), ('t_ib', 60, 75, '10:30-10:44'), ('t_am2', 75, 150, '10:45-11:59'), ('t_lunch', 150, 240, '12:00-13:29'))
FAM = {'the break bar': ['bb_rng', 'bb_close', 'bb_body', 'bb_vol', 'bb_flow', 'bb_ext', 'closed_out'], 'the path into it': ['touches', 'squeeze', 'run5'], 'time of day': [b[0] for b in BUCKETS]}
NEW = [c for v in FAM.values() for c in v]
assert len(NEW) == 16 and not set(NEW) & set(OLD) and not set(NEW) & set(SB.NEW)


def look(name, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ + ES + RTY 1-min bars (explore history; no bar after 2025-05-16, none of 2010-2016)', kind='EXPLORE',
                                                tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


# ---------------------------------------------------------------- the 16 inputs (the break bar and earlier bars of the same session only)
def new_inputs(D, Tr):
    """Tr needs trade_date, m (the break bar's start minute of day), side, cell. b = the break bar; the entry bar b + 1 is never read."""
    i = D['days'].get_indexer(pd.DatetimeIndex(Tr.trade_date)); assert (i >= 0).all(); b = (Tr.m.to_numpy(int) - 1080) % 1440; side = Tr.side.to_numpy(float); A = D['adr'][i]; ib = (Tr.cell == 'IB_BO').to_numpy()
    assert (b >= SS.S930).all(); H, L, C = D['H'], D['L'], D['C']; o, h, l, c = D['O'][i, b], H[i, b], L[i, b], C[i, b]; rng = h - l; safe = np.where(rng > 0, rng, 1.0)
    edge = np.where(side > 0, np.where(ib, D['ibH'][i], D['onH'][i]), np.where(ib, D['ibL'][i], D['onL'][i])); start = np.where(ib, SS.S1030, SS.S930)
    F = dict(bb_rng=rng / A, bb_close=np.where(rng > 0, (c - (h + l) / 2) / safe, 0.0) * side, bb_body=(c - o) / A * side)
    F['bb_vol'] = np.log((D['V'][i, b] + 1) / ((D['cV'][i, b] - D['cV'][i, b - 30]) / 30 + 1)); tot = D['AV'][i, b] + D['BV'][i, b]
    F['bb_flow'] = np.where(tot > 0, (D['AV'][i, b] - D['BV'][i, b]) / np.where(tot > 0, tot, 1.0), np.nan) * side; F['bb_ext'] = (c - edge) * side / A; F['closed_out'] = (F['bb_ext'] > 0).astype(float)
    touches, squeeze = np.zeros(len(i)), np.full(len(i), np.nan)
    for n in range(len(i)):
        lo = max(int(start[n]), int(b[n]) - 60); ext = (H if side[n] > 0 else L)[i[n], lo:b[n]]; touches[n] = float(np.sum(np.abs(ext - edge[n]) <= TOUCH * A[n]))
        hh, ll = H[i[n], b[n] - 30:b[n]], L[i[n], b[n] - 30:b[n]]
        if np.isfinite(hh).any() and np.isfinite(ll).any():
            squeeze[n] = (np.nanmax(hh) - np.nanmin(ll)) / A[n]
    F['touches'], F['squeeze'], F['run5'] = touches, squeeze, (C[i, b - 1] - C[i, b - 6]) / A * side; mm = b - SS.S930
    for name, lo, hi, _ in BUCKETS:
        F[name] = ((mm >= lo) & (mm < hi)).astype(float)
    return pd.DataFrame(F)[NEW]


# ---------------------------------------------------------------- the fit: side, market and the picker's 31 inputs out, then row 327's ridge recipe
def cells(P):
    return (pd.Categorical(P.root, categories=list(ROOTS)).codes * 2 + (P.side.to_numpy(float) > 0)).astype(int)


def full_controls(fz, C, Z):
    return np.c_[C, np.clip(np.nan_to_num((Z - fz['zm']) / fz['zs']), -SS.CLIP, SS.CLIP)]


def fit(Xn, C, Z, y, cell):
    fz = dict(zm=np.nanmean(Z, 0)); zs = np.nanstd(Z, 0); fz['zs'] = np.where(zs > 0, zs, 1.0); CC = full_controls(fz, C, Z); G = np.linalg.pinv(CC)
    mu = np.nanmean(Xn, 0); mu = np.where(np.isfinite(mu), mu, 0.0); Xf = np.where(np.isfinite(Xn), Xn, mu); bx = G @ Xf; R = Xf - CC @ bx; sd = R.std(0); sd = np.where(sd > 1e-12, sd, 1.0)
    M = np.clip(R / sd, -SS.CLIP, SS.CLIP); by = G @ y; yr = y - CC @ by; lam = SS.pick_lam(M, yr, int(0.7 * len(y))); beta = SS.ridge(M, yr, lam); f = M @ beta; med = np.full(2 * len(ROOTS), float(np.median(f)))
    for k in range(len(med)):
        if (cell == k).sum() >= CELL_MIN:
            med[k] = float(np.median(f[cell == k]))
    fz.update(mu=mu, bx=bx, sd=sd, by=by, beta=beta, lam=lam, med=med, f_mean=float(f.mean()), f_sd=float(f.std()) or 1.0, n=int(len(y))); return fz


def partial(fz, Xn, C, Z):
    CC = full_controls(fz, C, Z); return np.clip((np.where(np.isfinite(Xn), Xn, fz['mu']) - CC @ fz['bx']) / fz['sd'], -SS.CLIP, SS.CLIP) @ fz['beta'], CC @ fz['by']


def walk(Xn, C, Z, y, dates, cell):
    """Each block is scored by a model fitted on strictly earlier sessions. HIGH = at or above the training median of the trade's own market-and-side cell.
    Also returns the outcome with the controls taken out by the training fit (for the sized-book figure) and the forecast in training standard deviations."""
    dn = pd.DatetimeIndex(dates).asi8; F, YR, ZS = (np.full(len(y), np.nan) for _ in range(3)); H = np.zeros(len(y), bool); folds = []
    for tr, te in SS.VAL.purged_walk_forward(dn, dn, n_folds=SS.NF, expanding=True, min_train=SS.MIN_TRAIN):
        assert dn[tr].max() < dn[te].min(); fz = fit(Xn[tr], C[tr], Z[tr], y[tr], cell[tr]); f, base = partial(fz, Xn[te], C[te], Z[te]); F[te] = f; H[te] = f >= fz['med'][cell[te]]
        YR[te] = y[te] - base; ZS[te] = np.clip((f - fz['f_mean']) / fz['f_sd'], -2, 2); fz['te'] = te; folds.append(fz)
    return dict(F=F, H=H, YR=YR, ZS=ZS, folds=folds, oos=np.isfinite(F))


def cell_gap(y, a, cell):
    """The gap inside each market-and-side cell, weighted by the cell's size."""
    tot = w = 0.0
    for k in np.unique(cell):
        m = cell == k
        if a[m].any() and (~a[m]).any():
            tot += SB.plain(y[m], a[m]) * m.sum(); w += m.sum()
    return tot / w if w else float('nan')


def report(P, y, W, cell, tag):
    o = W['oos']; r = SB.split_report(P, y, W['H'], o, tag); d = pd.to_datetime(P.trade_date.to_numpy())[o]; x = W['ZS'][o] * W['YR'][o]; p, ci, _ = V.p_one(x, d.to_numpy())
    r['cell_gap'] = cell_gap(y[o], W['H'][o], cell[o]); r['sized'] = dict(usd=SS.usd(x), ci90=[2 * SS.ADR_NOW * v for v in ci], p_one=float(p)); r['high_share'] = float(W['H'][o].mean())
    print(f"      inside market-and-side cells {r['cell_gap']:+.1f}; HIGH share {r['high_share']:.2f}; long share HIGH {r['long_share'][0]:.2f} vs LOW {r['long_share'][1]:.2f}; "
          f"sized by the forecast (one unit per standard deviation): {r['sized']['usd']:+.2f} a trade [{r['sized']['ci90'][0]:+.2f}, {r['sized']['ci90'][1]:+.2f}] p {p:.4f}", flush=True)
    return r


# ---------------------------------------------------------------- stages
def feat():
    look('build', 0, 'Row 331 build: the 16 batch-2 inputs attached to batch 1\'s NQ / ES / RTY break-trade table; no statistic on outcomes computed or printed', {'stage': 'feat'})
    P = pd.read_parquet(SB.TABLE); N, E = SS.tables(); DD = {'NQ': N, 'ES': E, 'RTY': SS.link(SS.load('RTY'), E)}; G = pd.DataFrame(index=P.index, columns=NEW, dtype=float)
    for root in ROOTS:
        m = (P.root == root).to_numpy(); G.loc[m, NEW] = new_inputs(DD[root], P[m].reset_index(drop=True)).to_numpy()
    P = pd.concat([P, G], axis=1); os.makedirs(OUT, exist_ok=True); P.to_parquet(TABLE); R = P[P.rule]; print(f'pooled {len(P)} trades, rule-true {len(R)}', flush=True)
    print('input: share with a reading / mean / sd (rule-true trades)'); [print(f'  {c:10s} {np.isfinite(R[c]).mean():.3f}  {np.nanmean(R[c]):+.3f}  {np.nanstd(R[c]):.3f}') for c in NEW]
    print('touches', R.touches.clip(upper=5).value_counts().sort_index().to_dict(), '(5 = five or more)', flush=True)
    rng = np.random.default_rng(331_001); worst = 0.0
    for q in ROOTS:
        for k in ('O', 'H', 'L', 'C', 'V', 'AV', 'BV'):
            DD[q][k] = np.array(DD[q][k])
    for root in ROOTS:
        Tm = P[P.root == root].reset_index(drop=True); D = DD[root]
        for a in rng.choice(len(Tm), 40, replace=False):
            sub = Tm.iloc[[a]].reset_index(drop=True); t = int((sub.m.iloc[0] - 1080) % 1440 + 1); j = int(D['days'].get_indexer(pd.DatetimeIndex(sub.trade_date))[0]); sv = {k: D[k][j].copy() for k in ('O', 'H', 'L', 'C', 'V', 'AV', 'BV')}
            for k in sv:
                D[k][j, t:] = 9e9
            g = new_inputs(D, sub)[NEW].to_numpy(float); w = sub[NEW].to_numpy(float); worst = max(worst, float(np.nanmax(np.abs(g - w)))); assert (np.isnan(g) == np.isnan(w)).all()
            for k in sv:
                D[k][j] = sv[k]
    print(f'wrecked-bars check (one trade at a time: the entry bar and every later bar of its session set to 9e9, prices and volumes, 120 trades): largest change in any input {worst:.2e} -> {"OK" if worst < 1e-9 else "FAIL"}', flush=True)
    # recount from the raw NQ bars by plain pandas: the edge (overnight or first hour) and whether the break bar closed beyond it
    B = V.frame('NQ', 'calib'); on = B[(B.clock > 1080) | (B.clock <= 570)].groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); ibr = B[(B.clock >= 571) & (B.clock <= 630)].groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'))
    on.index = pd.DatetimeIndex(on.index); ibr.index = pd.DatetimeIndex(ibr.index); cl = B.drop_duplicates('ns').set_index('ns').close; del B; Tn = P[P.root == 'NQ'].reset_index(drop=True); same = n = 0
    for j in rng.choice(len(Tn), 300, replace=False):
        d = pd.Timestamp(Tn.trade_date.iloc[j]); T = ibr if Tn.cell.iloc[j] == 'IB_BO' else on
        if d not in T.index or int(Tn.ns.iloc[j]) not in cl.index:
            continue
        e = T.h[d] if Tn.side.iloc[j] > 0 else T.l[d]; mine = (float(cl[int(Tn.ns.iloc[j])]) - e) * Tn.side.iloc[j] > 0; n += 1; same += int(mine == bool(Tn.closed_out.iloc[j] > 0))
    print(f'recount of "closed beyond the edge" from the raw NQ bars: {same} of {n} equal', flush=True); open(os.path.join(OUT, 'feat.json'), 'w').write(SS.jd(dict(n=int(len(P)), rule_true=int(len(R)), wrecked_max=worst, recount=[same, n])))


def load_rule():
    P = pd.read_parquet(TABLE); R = P[P.rule].reset_index(drop=True); return P, R, R[NEW].to_numpy(float), SB.controls(R), R[OLD].to_numpy(float), R.y.to_numpy(float), pd.to_datetime(R.trade_date.to_numpy()), cells(R)


def run():
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: stage run is done (' + rp + ')')
    lk = look('run', 1, 'Row 331 the test: among rule-true NQ / ES / RTY break trades, a walk-forward ridge on the 16 batch-2 inputs (side, market and the picker\'s 31 inputs taken out first; HIGH / LOW split inside market-and-side cells): gap HIGH - LOW above zero, one-sided 0.05; groups, time-of-day table, weights, placebo described', {'stage': 'run'})
    P, R, Xn, C, Z, y, d, cell = load_rule(); res = dict(look=lk); W = walk(Xn, C, Z, y, d, cell); r = report(R, y, W, cell, 'THE TEST, all 16 inputs'); res['test'] = r
    r['label'] = 'ADDS TO THE RULE' if (r['diff_usd'] > 0 and r['p_one'] <= ALPHA) else ('LEANS' if r['diff_usd'] > 0 else 'NOT SHOWN'); print('VERDICT:', r['label'], flush=True)
    print(f"   by market (gap, n): " + '; '.join(f'{k} {v[0]:+.1f} ({v[1]})' for k, v in r['by_market'].items()) + f" | inside longs {r['by_side']['long']:+.1f}, inside shorts {r['by_side']['short']:+.1f}", flush=True)
    print('   by year: ' + '; '.join(f'{k} {v:+.0f}' for k, v in r['by_year'].items()), flush=True); res['families'] = {}
    for name, cols in FAM.items():
        j = [NEW.index(c) for c in cols]; a = report(R, y, walk(Xn[:, j], C, Z, y, d, cell), cell, f'   alone: {name} ({len(cols)})'); k = [n for n in range(len(NEW)) if n not in j]; Wk = walk(Xn[:, k], C, Z, y, d, cell)
        a['batch_without_usd'] = SB.plain(y[Wk['oos']], Wk['H'][Wk['oos']]); res['families'][name] = a; print(f"      the batch without it: gap {a['batch_without_usd']:+.1f}", flush=True)
    B = np.array([f['beta'] for f in W['folds']]); last = B[-1]; res['weights'] = {c: dict(last=float(last[n]), same_sign=float((np.sign(B[:, n]) == np.sign(last[n])).mean())) for n, c in enumerate(NEW)}; res['lams'] = [f['lam'] for f in W['folds']]
    print('   weights of the last model (per standard deviation, dollars; share of the blocks with the same sign): ' + ', '.join(f"{c} {2 * SS.ADR_NOW * w['last']:+.1f} ({w['same_sign']:.0%})" for c, w in sorted(res['weights'].items(), key=lambda kv: -abs(kv[1]['last']))), flush=True)
    print('   penalties by block:', res['lams'], flush=True)
    # described: the time-of-day table read directly (every rule-true trade; pooled and NQ alone), and the first five minutes against the rest
    mm = (R.m.to_numpy(int) - 570); nq = (R.root == 'NQ').to_numpy(); res['time'] = {}
    for name, lo, hi, lab in BUCKETS + (('t_pm', 240, 999, '13:30-15:00'),):
        m = (mm >= lo) & (mm < hi); res['time'][lab] = dict(n=int(m.sum()), usd=SS.usd(y[m]), n_nq=int((m & nq).sum()), usd_nq=SS.usd(y[m & nq]), late=SS.usd(y[m & np.asarray(d >= pd.Timestamp(SS.LATE))]))
        print(f"   {lab}: {res['time'][lab]['usd']:+.1f} a trade (n {m.sum()}); NQ alone {res['time'][lab]['usd_nq']:+.1f} (n {(m & nq).sum()}); 2023-25 {res['time'][lab]['late']:+.1f}", flush=True)
    g = SB.gap(y, mm < 5, d); res['dead_zone'] = g; print(f"   first five minutes against the rest: {g['taken_usd']:+.1f} (n {g['n'][0]}) vs {g['skipped_usd']:+.1f} (n {g['n'][1]}); gap {g['diff_usd']:+.1f} [{g['ci90'][0]:+.1f}, {g['ci90'][1]:+.1f}]", flush=True)
    # described: the same models on the trades the rule skips
    Q = P[~P.rule & np.isfinite(P.p_pd)].reset_index(drop=True); Xq, Cq, Zq, yq, dq, cq = Q[NEW].to_numpy(float), SB.controls(Q), Q[OLD].to_numpy(float), Q.y.to_numpy(float), pd.to_datetime(Q.trade_date.to_numpy()), cells(Q)
    Fq = np.full(len(Q), np.nan); Hq = np.zeros(len(Q), bool)
    for k, fz in enumerate(W['folds']):
        lo = d[fz['te']].min(); hi = d[W['folds'][k + 1]['te']].min() if k + 1 < len(W['folds']) else d.max() + pd.Timedelta(days=1); m = np.asarray((dq >= lo) & (dq < hi))
        if m.any():
            Fq[m] = partial(fz, Xq[m], Cq[m], Zq[m])[0]; Hq[m] = Fq[m] >= fz['med'][cq[m]]
    res['rule_false'] = SB.split_report(Q, yq, Hq, np.isfinite(Fq), '   on the trades the rule skips')
    rng = np.random.default_rng(331_003); pl = []
    for _ in range(20):
        ys = y.copy()
        for k in ROOTS:
            m = np.flatnonzero((R.root == k).to_numpy()); ys[m] = np.roll(y[m], int(rng.integers(250, len(m) - 250)))
        Wp = walk(Xn, C, Z, ys, d, cell); pl.append(SB.plain(ys[Wp['oos']], Wp['H'][Wp['oos']]))
    res['placebo'] = dict(mean=float(np.mean(pl)), sd=float(np.std(pl)), max=float(np.max(pl)), n_at_or_above=int(sum(v >= r['diff_usd'] for v in pl)))
    print(f"   placebo (outcomes shifted within each market, 20 runs): mean gap {np.mean(pl):+.1f}, sd {np.std(pl):.1f}, largest {np.max(pl):+.1f}; at or above the real gap: {res['placebo']['n_at_or_above']} of 20", flush=True)
    pd.DataFrame(dict(root=R.root, trade_date=R.trade_date, ns=R.ns, cell=R.cell, f=W['F'], high=W['H'], oos=W['oos'])).to_parquet(os.path.join(OUT, 'forecast.parquet')); open(rp, 'w').write(SS.jd(res))


def selftest():
    rng = np.random.default_rng(11); n = 6000; d = pd.Timestamp('2017-01-02') + pd.to_timedelta(np.sort(rng.integers(0, 2500, n)), unit='D'); side = np.where(rng.random(n) < 0.5, 1.0, -1.0)
    P = pd.DataFrame(dict(root=rng.choice(ROOTS, n), side=side)); C = SB.controls(P); cell = cells(P); Z = rng.normal(size=(n, 4)); X = rng.normal(size=(n, 5)); X[:, 0] = side * np.abs(rng.normal(size=n)) + 0.3 * rng.normal(size=n); X[:, 1] = Z[:, 0] + 0.5 * rng.normal(size=n); ok = []
    y = 0.03 * X[:, 3] + 0.1 * rng.normal(size=n); W = walk(X, C, Z, y, d, cell); o = W['oos']; ok.append(('a planted signal is found', SB.plain(y[o], W['H'][o]) / (2 * SS.ADR_NOW) > 0.02 and np.mean(W['ZS'][o] * W['YR'][o]) > 0.01))
    y = 0.05 * side + 0.1 * rng.normal(size=n); W = walk(X, C, Z, y, d, cell); o = W['oos']; ok.append(('a pure side effect does not pass, and HIGH holds as many longs as LOW', abs(SB.plain(y[o], W['H'][o]) / (2 * SS.ADR_NOW)) < 0.012 and abs((side[o & W['H']] > 0).mean() - (side[o & ~W['H']] > 0).mean()) < 0.06))
    y = 0.05 * Z[:, 0] + 0.1 * rng.normal(size=n); W = walk(X, C, Z, y, d, cell); o = W['oos']; ok.append(('an effect of an OLD input does not pass through a new input that leans on it', abs(SB.plain(y[o], W['H'][o]) / (2 * SS.ADR_NOW)) < 0.012))
    Xs = np.zeros((n, 2)); Xs[:, 0] = (rng.random(n) < 0.03); y = 0.05 * side + 0.1 * rng.normal(size=n); W = walk(Xs, C, Z, y, d, cell); o = W['oos']
    ok.append(('a rare flag cannot turn the split into longs against shorts', abs((side[o & W['H']] > 0).mean() - (side[o & ~W['H']] > 0).mean()) < 0.15 if (o & ~W['H']).any() and (o & W['H']).any() else True))
    days = pd.DatetimeIndex(['2024-01-02', '2024-01-03']); NSn = SS.NS; D = dict(days=days, adr=np.array([100.0, 100.0]), onH=np.array([110.0, 110.0]), onL=np.array([90.0, 90.0]), ibH=np.array([112.0, 112.0]), ibL=np.array([95.0, 95.0]))
    for k in 'OHLC':
        D[k] = np.full((2, NSn), 100.0)
    for k in ('V', 'AV', 'BV'):
        D[k] = np.full((2, NSn), 10.0)
    b = SS.S930 + 20; D['H'][0, b - 3] = 109.5; D['O'][0, b] = 109.0; D['H'][0, b] = 111.0; D['L'][0, b] = 108.0; D['C'][0, b] = 110.5; D['V'][0, b] = 40.0; D['AV'][0, b] = 30.0; D['BV'][0, b] = 10.0; D['cV'] = np.c_[np.zeros((2, 1)), np.cumsum(D['V'], axis=1)]
    T = pd.DataFrame(dict(trade_date=[days[0]], m=[570 + 20], side=[1.0], cell=['ON_BO'])); g = new_inputs(D, T).iloc[0]
    ok.append(('the break-bar inputs on a hand-made bar', bool(abs(g.bb_rng - 0.03) < 1e-12 and abs(g.bb_close - (110.5 - 109.5) / 3) < 1e-12 and abs(g.bb_body - 0.015) < 1e-12 and abs(g.bb_ext - 0.005) < 1e-12 and g.closed_out == 1 and g.touches == 1
                                                           and abs(g.bb_flow - 0.5) < 1e-12 and abs(g.bb_vol - np.log(41 / 11)) < 1e-12 and g.t_am1 == 1 and g.t_dead == 0 and abs(g['squeeze'] - 0.095) < 1e-12)))
    for name, v in ok:
        print(('PASS ' if v else 'FAIL ') + name)
    print(f'selftest {sum(bool(v) for _, v in ok)} of {len(ok)}'); sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    {'feat': feat, 'run': run, 'selftest': selftest}[sys.argv[1]]()
