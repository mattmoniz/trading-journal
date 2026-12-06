"""Row 330: the signal bench, batch 1 (prereg docs/SIGNAL_BENCH_B1_PREREG_20261205.md; family signal_bench_b1_20261205).
Question: among the break trades the plain rule takes (row 329: the break bar closes in the half of yesterday's cash range on the break's side), does a batch
of 20 NEW weak inputs, none of them among the picker's 31, sort the better trades from the worse ones?  NQ + ES + RTY, 2016-09-09..2025-05-16.
The test: a ridge on the 20 inputs only, after side / market / side-by-market are taken out of the outcome and of every input (so the known long bias and
market levels cannot pass as news), fitted walk-forward on the pooled trades of strictly earlier sessions; gap HIGH - LOW above zero, one-sided, days resampled whole.
No bar after 2025-05-16, none of 2010-2016.   Stages: selftest | feat (builds the inputs; no statistic on outcomes) | power | run (refuses a second run)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/signal_bench.py <stage>"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import older_years_checks as OYC  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import stacked_score as SS  # noqa: E402

FAMILY = CLAIM = 'signal_bench_b1_20261205'; PREREG = 'docs/SIGNAL_BENCH_B1_PREREG_20261205.md'; SCRIPT = 'scripts/edge_plan/signal_bench.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'signal_bench_b1'); TABLE = os.path.join(OUT, 'pooled.parquet'); OLD = SS.FEATS + SS.EXTRA
ROOTS, ALPHA = ('NQ', 'ES', 'RTY'), 0.05
FOMC = os.path.join(V.ROOT, 'scripts', 'quant', 'data', 'fomc_scheduled_2010_2025.csv'); VIX = os.path.join(V.ROOT, 'scripts', 'quant', 'data', 'vix_close_1990_20250516.csv')
FAM = {'bigger-range location': ['p_wk', 'p_20d'], 'calendar': ['mon', 'fri', 'tom', 'opex', 'monS', 'friS', 'tomS', 'opexS'], 'Fed day': ['fomc', 'fomcS'],
       'sequence in the day': ['n_prior', 'opp_prior', 'same_prior'], 'other markets agree': ['conf'], 'volatility': ['yr_rng', 'vix_lvl', 'vix_d1S', 'vix_d5S']}
NEW = [c for v in FAM.values() for c in v]
assert len(NEW) == 20 and not set(NEW) & set(OLD)


def look(name, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ + ES + RTY 1-min bars (explore history; no bar after 2025-05-16, none of 2010-2016)', kind='EXPLORE',
                                                tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


# ---------------------------------------------------------------- the 20 inputs (bars before the entry bar and earlier sessions only)
def day_hl(D):
    """Each session's cash high / low (bars starting 09:30..15:59), the same convention as stacked_score's pdH / pdL."""
    H, L = D['H'][:, SS.S930:], D['L'][:, SS.S930:]; ok = np.isfinite(H).any(1) & np.isfinite(L).any(1)
    return np.where(ok, np.nanmax(np.where(np.isfinite(H), H, -np.inf), 1), np.nan), np.where(ok, np.nanmin(np.where(np.isfinite(L), L, np.inf), 1), np.nan)


def week_range(days, dh, dl):
    """Per session: the cash high / low of the latest EARLIER Monday-to-Friday week that has sessions."""
    days = pd.DatetimeIndex(days); wk = (days - pd.to_timedelta(days.weekday, unit='D')).asi8; u, inv = np.unique(wk, return_inverse=True)
    f = lambda x, fn, bad: np.array([fn(np.where(np.isfinite(x[inv == k]), x[inv == k], bad)) if np.isfinite(x[inv == k]).any() else np.nan for k in range(len(u))])   # noqa: E731
    wh, wl = f(dh, np.max, -np.inf), f(dl, np.min, np.inf); return np.r_[np.nan, wh[:-1]][inv], np.r_[np.nan, wl[:-1]][inv]


def calendar(days):
    """Session-date flags: Monday, Friday, turn of the month (last session of a month or one of its first three), the week holding the third Friday."""
    days = pd.DatetimeIndex(days); ym = days.year * 12 + days.month; first = pd.Series(np.asarray(ym)).groupby(np.asarray(ym)).cumcount().to_numpy()
    last = np.r_[ym[1:] != ym[:-1], False]; fri = days - pd.to_timedelta(days.weekday, unit='D') + pd.Timedelta(days=4)
    return dict(mon=(days.weekday == 0).astype(float), fri=(days.weekday == 4).astype(float), tom=((first < 3) | last).astype(float), opex=((fri.day >= 15) & (fri.day <= 21)).astype(float))


def vix_table(days):
    """Per session date: the last VIX close of an EARLIER calendar date: its rank among the 250 closes before it (minus one half), and its log change over 1 and 5 closes."""
    v = pd.read_csv(VIX, parse_dates=['trade_date']).sort_values('trade_date'); vd = v.trade_date.to_numpy('datetime64[ns]'); c = v.vix_close.to_numpy(float)
    k = np.searchsorted(vd, pd.DatetimeIndex(days).to_numpy('datetime64[ns]'), side='left') - 1; n = len(days); lvl, d1, d5 = (np.full(n, np.nan) for _ in range(3))
    for a, j in enumerate(k):
        if j >= 250:
            ref = c[j - 250:j]; lvl[a] = ((ref < c[j]).sum() + 0.5 * (ref == c[j]).sum()) / 250 - 0.5; d1[a] = np.log(c[j] / c[j - 1]); d5[a] = np.log(c[j] / c[j - 5])
    return lvl, d1, d5


def sequence(Tr):
    """Per trade: how many counted break trades of the same market came earlier in the session (strictly earlier bars), and whether any was the other way / the same way."""
    n, opp, same = (np.zeros(len(Tr)) for _ in range(3)); ns = Tr.ns.to_numpy(); side = Tr.side.to_numpy(float)
    for _, idx in Tr.groupby('trade_date', sort=False).indices.items():
        for a in idx:
            e = idx[ns[idx] < ns[a]]; n[a] = len(e); opp[a] = float((side[e] != side[a]).any()); same[a] = float((side[e] == side[a]).any())
    return n, opp, same


def confirm(root, DD, Tr, i, t):
    """How many of the other two markets have their last close beyond their OWN same edge (overnight or first hour) on the trade's side: 0, 1 or 2."""
    side = Tr.side.to_numpy(float); ib = (Tr.cell == 'IB_BO').to_numpy(); out = np.zeros(len(Tr)); d = DD[root]['days'][i]
    for q in ROOTS:
        if q == root:
            continue
        Dq = DD[q]; j = Dq['days'].get_indexer(d); ok = j >= 0; jj = np.where(ok, j, 0); px = Dq['C'][jj, t - 1]
        hi = np.where(ib, Dq['ibH'][jj], Dq['onH'][jj]); lo = np.where(ib, Dq['ibL'][jj], Dq['onL'][jj])
        out += (ok & np.where(side > 0, px > hi, px < lo)).astype(float)
    return out


def new_inputs(root, DD, Tr):
    """The 20 inputs for one market's trades (Tr as stacked_score.t2_table returns it). Signed ones are turned to the trade's side."""
    D = DD[root]; i = D['days'].get_indexer(pd.DatetimeIndex(Tr.trade_date)); assert (i >= 0).all(); t = (Tr.m.to_numpy(int) - 1080) % 1440 + 1; side = Tr.side.to_numpy(float)
    A = D['adr'][i]; px = D['C'][i, t - 1]; dh, dl = day_hl(D); wh, wl = week_range(D['days'], dh, dl)
    mh = pd.Series(dh).shift(1).rolling(20, min_periods=10).max().to_numpy(); ml = pd.Series(dl).shift(1).rolling(20, min_periods=10).min().to_numpy()
    pos = lambda hi, lo: np.clip(np.divide(px - (hi + lo) / 2, hi - lo, out=np.full(len(i), np.nan), where=np.isfinite(hi - lo) & (hi - lo != 0)), -2, 2)   # noqa: E731
    F = dict(p_wk=pos(wh[i], wl[i]) * side, p_20d=pos(mh[i], ml[i]) * side); cal = calendar(D['days'])
    for k in ('mon', 'fri', 'tom', 'opex'):
        F[k] = cal[k][i]; F[k + 'S'] = cal[k][i] * side
    fd = set(pd.read_csv(FOMC, parse_dates=['event_date']).event_date.dt.normalize()); F['fomc'] = np.array([float(x in fd) for x in D['days'][i]]); F['fomcS'] = F['fomc'] * side
    F['n_prior'], F['opp_prior'], F['same_prior'] = sequence(Tr); F['conf'] = confirm(root, DD, Tr, i, t)
    lvl, d1, d5 = vix_table(D['days']); F['yr_rng'] = (D['pdH'][i] - D['pdL'][i]) / A; F['vix_lvl'] = lvl[i]; F['vix_d1S'] = -d1[i] * side; F['vix_d5S'] = -d5[i] * side
    return pd.DataFrame(F)[NEW]


def trades(root, D):
    """Row 325's break trades and row 327's 31 inputs, built exactly as row 329 built them (NQ from the saved trade file, ES / RTY from the book)."""
    if root == 'NQ':
        Z = pd.read_parquet(SS.TRADES)
    else:
        B = V.frame(root, 'calib'); _, Z, _, _, _ = OYC.book(B); del B
    return SS.t2_table(D, Z)


def build():
    N, E = SS.tables(); DD = {'NQ': N, 'ES': E, 'RTY': SS.link(SS.load('RTY'), E)}; parts = []
    for root in ROOTS:
        Tr, X, y = trades(root, DD[root]); P = pd.DataFrame(X, columns=OLD); G = new_inputs(root, DD, Tr)
        P = pd.concat([pd.DataFrame(dict(root=root, trade_date=pd.to_datetime(Tr.trade_date.to_numpy()), ns=Tr.ns.to_numpy(), m=Tr.m.to_numpy(int), side=Tr.side.to_numpy(float), cell=Tr.cell.to_numpy(), y=y)), P, G], axis=1)
        parts.append(P); print(f'{root}: {len(P)} trades', flush=True)
    P = pd.concat(parts, ignore_index=True).sort_values(['trade_date', 'ns', 'root'], kind='stable').reset_index(drop=True); P['rule'] = np.where(np.isfinite(P.p_pd), P.p_pd > 0, False)
    return P, DD


# ---------------------------------------------------------------- the fit: controls out, then row 327's ridge recipe
def controls(P):
    side = P.side.to_numpy(float); es = (P.root == 'ES').to_numpy(float); rty = (P.root == 'RTY').to_numpy(float); return np.c_[np.ones(len(P)), side, es, rty, side * es, side * rty]


def fit(Xn, C, y):
    """Least squares of the outcome and of every input on the controls, then stacked_score's ridge recipe (standardize, clip, penalty by the 70 / 30 rule) on what is left."""
    mu = np.nanmean(Xn, 0); mu = np.where(np.isfinite(mu), mu, 0.0); Xf = np.where(np.isfinite(Xn), Xn, mu); G = np.linalg.pinv(C); bx = G @ Xf; R = Xf - C @ bx; sd = R.std(0); sd = np.where(sd > 1e-12, sd, 1.0)
    M = np.clip(R / sd, -SS.CLIP, SS.CLIP); yr = y - C @ (G @ y); lam = SS.pick_lam(M, yr, int(0.7 * len(y))); b = SS.ridge(M, yr, lam)
    return dict(mu=mu, bx=bx, sd=sd, beta=b, lam=lam, median=float(np.median(M @ b)), n=int(len(y)))


def partial(fz, Xn, C):
    return np.clip((np.where(np.isfinite(Xn), Xn, fz['mu']) - C @ fz['bx']) / fz['sd'], -SS.CLIP, SS.CLIP) @ fz['beta']


def walk(Xn, C, y, dates):
    """Walk-forward over the pooled rows (sorted by date): each block is scored by a model fitted on strictly earlier sessions. HIGH = at or above the training median."""
    dn = pd.DatetimeIndex(dates).asi8; F = np.full(len(y), np.nan); H = np.zeros(len(y), bool); folds = []
    for tr, te in SS.VAL.purged_walk_forward(dn, dn, n_folds=SS.NF, expanding=True, min_train=SS.MIN_TRAIN):
        assert dn[tr].max() < dn[te].min(); fz = fit(Xn[tr], C[tr], y[tr]); F[te] = partial(fz, Xn[te], C[te]); H[te] = F[te] >= fz['median']; fz['te'] = te; folds.append(fz)
    return F, H, folds


def gap(y, a, days):
    return SS.diff_one(y, a, ~a, days)


def plain(y, a):
    return float(SS.usd(y[a]) - SS.usd(y[~a])) if a.any() and (~a).any() else float('nan')


def split_report(P, y, H, o, tag):
    """One HIGH / LOW split, pooled and broken out. P = the rows walked, o = rows that have a forecast."""
    d = pd.to_datetime(P.trade_date.to_numpy())[o]; yy, a = y[o], H[o]; r = gap(yy, a, d); half, late = pd.Timestamp(SS.HALF), pd.Timestamp(SS.LATE); root = P.root.to_numpy()[o]; side = P.side.to_numpy(float)[o]; yr = d.year.to_numpy()
    r.update(halves=[plain(yy[d < half], a[d < half]), plain(yy[d >= half], a[d >= half])], late=plain(yy[d >= late], a[d >= late]),
             by_market={k: [plain(yy[root == k], a[root == k]), int((root == k).sum())] for k in ROOTS}, by_side={k: plain(yy[side == v], a[side == v]) for k, v in (('long', 1.0), ('short', -1.0))},
             by_year={int(v): round(plain(yy[yr == v], a[yr == v]), 1) for v in np.unique(yr)}, long_share=[float((side[a] > 0).mean()), float((side[~a] > 0).mean())],
             market_mix={k: [float((root[a] == k).mean()), float((root[~a] == k).mean())] for k in ROOTS})
    r['years_ahead'] = [sum(1 for v in r['by_year'].values() if v > 0), len(r['by_year'])]
    print(f"{tag}: HIGH {r['taken_usd']:+.2f} (n {r['n'][0]}) vs LOW {r['skipped_usd']:+.2f} (n {r['n'][1]}); gap {r['diff_usd']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.4f}; halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f}; "
          f"2023-25 {r['late']:+.1f}; ahead {r['years_ahead'][0]} of {r['years_ahead'][1]} years", flush=True)
    return r


# ---------------------------------------------------------------- stages
def feat():
    """Builds the pooled table. No statistic on outcomes is computed or printed; the outcome column is only carried along (a build look is logged all the same)."""
    look('build', 0, 'Row 330 build: the 20 batch-1 inputs attached to the NQ / ES / RTY break trades; no statistic on outcomes computed or printed', {'stage': 'feat'}); P, DD = build(); P.to_parquet(TABLE)
    R = P[P.rule]; print(f'pooled {len(P)} trades, rule-true {len(R)} ({", ".join(f"{k} {int((R.root == k).sum())}" for k in ROOTS)})', flush=True)
    print('input: share with a reading / mean / sd (rule-true trades)'); [print(f'  {c:10s} {np.isfinite(R[c]).mean():.3f}  {np.nanmean(R[c]):+.3f}  {np.nanstd(R[c]):.3f}') for c in NEW]
    print('conf counts', R.conf.value_counts().sort_index().to_dict(), '| n_prior', R.n_prior.value_counts().sort_index().to_dict(), '| Fed days among sessions', int(R[R.fomc > 0].trade_date.nunique()), flush=True)
    # 1. nothing at or after the entry bar is read: wreck those bars in every market, one sampled trade at a time, and rebuild its inputs
    rng = np.random.default_rng(330_001); worst = 0.0; bar = ['p_wk', 'p_20d', 'conf', 'yr_rng']
    for q in ROOTS:                                  # the session tables can be read-only views: take writable copies for the check
        for k in 'OHLC':
            DD[q][k] = np.array(DD[q][k])
    for root in ROOTS:
        Tm = P[P.root == root].reset_index(drop=True)
        for a in rng.choice(len(Tm), 40, replace=False):
            sub = Tm.iloc[[a]].reset_index(drop=True); t = int((sub.m.iloc[0] - 1080) % 1440 + 1); keep = {}
            for q in ROOTS:
                j = int(DD[q]['days'].get_indexer(pd.DatetimeIndex(sub.trade_date))[0])
                if j >= 0:
                    keep[q] = (j, {k: DD[q][k][j].copy() for k in 'OHLC'})
                    for k in 'OHLC':
                        DD[q][k][j, t:] = 9e9
            G = new_inputs(root, DD, sub); worst = max(worst, float(np.nanmax(np.abs(G[bar].to_numpy(float) - sub[bar].to_numpy(float)))))
            for q, (j, sv) in keep.items():
                for k in 'OHLC':
                    DD[q][k][j] = sv[k]
    print(f'wrecked-bars check (one trade at a time: its entry bar and every later bar of that session set to 9e9 in all three markets, 120 trades): largest change in a bar-reading input {worst:.2e} -> {"OK" if worst < 1e-9 else "FAIL"}', flush=True)
    # 2. recount of the weekly location from the raw NQ bars by plain pandas
    B = V.frame('NQ', 'calib'); cash = B[(B.clock >= 571) & (B.clock <= 960)].groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); cash.index = pd.DatetimeIndex(cash.index); wk = cash.index - pd.to_timedelta(cash.index.weekday, unit='D')
    W = cash.groupby(wk).agg(h=('h', 'max'), l=('l', 'min')).sort_index(); cl = B.drop_duplicates('ns').set_index('ns').close; del B; Tn = P[P.root == 'NQ'].reset_index(drop=True); same = n = 0
    for j in rng.choice(len(Tn), 300, replace=False):
        d = pd.Timestamp(Tn.trade_date.iloc[j]); w = d - pd.Timedelta(days=d.weekday()); k = W.index.searchsorted(w) - 1
        if k < 0 or int(Tn.ns.iloc[j]) not in cl.index or not np.isfinite(Tn.p_wk.iloc[j]):
            continue
        mine = np.clip((float(cl[int(Tn.ns.iloc[j])]) - (W.h.iloc[k] + W.l.iloc[k]) / 2) / (W.h.iloc[k] - W.l.iloc[k]), -2, 2) * Tn.side.iloc[j]; n += 1; same += int(abs(mine - Tn.p_wk.iloc[j]) < 1e-9)
    print(f'recount of last week\'s location from the raw NQ bars: {same} of {n} equal', flush=True)
    open(os.path.join(OUT, 'feat.json'), 'w').write(SS.jd(dict(n=int(len(P)), rule_true=int(len(R)), wrecked_max=worst, recount=[same, n])))


def load_rule():
    P = pd.read_parquet(TABLE); R = P[P.rule].reset_index(drop=True); return P, R, R[NEW].to_numpy(float), controls(R), R.y.to_numpy(float), pd.to_datetime(R.trade_date.to_numpy())


def power():
    """From the spread of outcomes only: the standard error of a HIGH - LOW gap when trades are split at random one by one, and when whole days are split."""
    look('power', 0, 'Row 330 power: the standard error of a half-and-half gap among rule-true NQ / ES / RTY break trades from the spread of outcomes only (random splits; no input used)', {'stage': 'power'})
    P, R, Xn, C, y, d = load_rule(); dn = d.asi8; te = np.concatenate([b for _, b in SS.VAL.purged_walk_forward(dn, dn, n_folds=SS.NF, expanding=True, min_train=SS.MIN_TRAIN)]); yy, dd = y[te], d[te]; rng = np.random.default_rng(330_002); out = {}
    for name in ('trade by trade', 'whole days'):
        ses = []
        for _ in range(6):
            if name == 'whole days':
                u, inv = np.unique(dd.asi8, return_inverse=True); a = (rng.random(len(u)) < 0.5)[inv]
            else:
                a = rng.random(len(yy)) < 0.5
            r = gap(yy, a, dd); ses.append((r['ci90'][1] - r['ci90'][0]) / 3.29)
        se = float(np.mean(ses)); out[name] = dict(se=se, found_80=2.49 * se, found_50=1.645 * se); print(f'{name}: standard error of the gap {se:.1f}; a true gap of {2.49 * se:.0f} is found 4 times in 5, of {1.645 * se:.0f} half the time', flush=True)
    out['n'] = int(len(yy)); print(f'rule-true trades with a walk-forward forecast: {len(yy)} of {len(y)}', flush=True); open(os.path.join(OUT, 'power.json'), 'w').write(SS.jd(out))


def run():
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: stage run is done (' + rp + ')')
    lk = look('run', 1, 'Row 330 the test: among rule-true NQ / ES / RTY break trades, a walk-forward ridge on the 20 batch-1 inputs (side, market and side-by-market taken out first): gap HIGH - LOW above zero, one-sided 0.05; families, markets, sides, years, weights and placebo described', {'stage': 'run'})
    P, R, Xn, C, y, d = load_rule(); res = dict(look=lk); F, H, folds = walk(Xn, C, y, d); o = np.isfinite(F); r = split_report(R, y, H, o, 'THE TEST, all 20 inputs'); res['test'] = r
    r['label'] = 'ADDS TO THE RULE' if (r['diff_usd'] > 0 and r['p_one'] <= ALPHA) else ('LEANS' if r['diff_usd'] > 0 else 'NOT SHOWN'); print('VERDICT:', r['label'], flush=True)
    print(f"   by market (gap, n): " + '; '.join(f'{k} {v[0]:+.1f} ({v[1]})' for k, v in r['by_market'].items()) + f" | longs {r['by_side']['long']:+.1f}, shorts {r['by_side']['short']:+.1f} | long share HIGH {r['long_share'][0]:.2f} vs LOW {r['long_share'][1]:.2f}", flush=True)
    print('   by year: ' + '; '.join(f'{k} {v:+.0f}' for k, v in r['by_year'].items()), flush=True)
    # described: each family alone, and the batch without each family
    res['families'] = {}
    for name, cols in FAM.items():
        j = [NEW.index(c) for c in cols]; Fk, Hk, _ = walk(Xn[:, j], C, y, d); a = split_report(R, y, Hk, np.isfinite(Fk), f'   alone: {name} ({len(cols)})')
        k = [n for n in range(len(NEW)) if n not in j]; Fw, Hw, _ = walk(Xn[:, k], C, y, d); ow = np.isfinite(Fw); a['batch_without_usd'] = plain(y[ow], Hw[ow]); res['families'][name] = a
        print(f"      the batch without it: gap {a['batch_without_usd']:+.1f}", flush=True)
    # described: weights of the last block's model and how often each kept its sign
    B = np.array([f['beta'] for f in folds]); last = B[-1]; res['weights'] = {c: dict(last=float(last[n]), same_sign=float((np.sign(B[:, n]) == np.sign(last[n])).mean())) for n, c in enumerate(NEW)}; res['lams'] = [f['lam'] for f in folds]
    print('   weights of the last model (per standard deviation, dollars; share of the blocks with the same sign): ' + ', '.join(f"{c} {2 * SS.ADR_NOW * w['last']:+.1f} ({w['same_sign']:.0%})" for c, w in sorted(res['weights'].items(), key=lambda kv: -abs(kv[1]['last']))), flush=True)
    print('   penalties by block:', res['lams'], flush=True)
    # described: the batch after the picker's 31 inputs are also taken out
    Z = R[OLD].to_numpy(float); zm = np.nanmean(Z, 0); zs = np.nanstd(Z, 0); zs = np.where(zs > 0, zs, 1.0); C2 = np.c_[C, np.clip(np.nan_to_num((Z - zm) / zs), -SS.CLIP, SS.CLIP)]; F2, H2, _ = walk(Xn, C2, y, d)
    res['beyond_picker'] = split_report(R, y, H2, np.isfinite(F2), '   with the picker\'s 31 inputs also taken out')
    # described: the same models on the trades the rule skips
    Q = P[~P.rule & np.isfinite(P.p_pd)].reset_index(drop=True); Xq, Cq, yq, dq = Q[NEW].to_numpy(float), controls(Q), Q.y.to_numpy(float), pd.to_datetime(Q.trade_date.to_numpy()); Fq = np.full(len(Q), np.nan); Hq = np.zeros(len(Q), bool)
    for k, fz in enumerate(folds):
        lo = d[fz['te']].min(); hi = d[folds[k + 1]['te']].min() if k + 1 < len(folds) else d.max() + pd.Timedelta(days=1); m = np.asarray((dq >= lo) & (dq < hi))
        if m.any():
            Fq[m] = partial(fz, Xq[m], Cq[m]); Hq[m] = Fq[m] >= fz['median']
    res['rule_false'] = split_report(Q, yq, Hq, np.isfinite(Fq), '   on the trades the rule skips')
    # described: placebo. Outcomes shifted by a random number of sessions within each market break the link to the inputs and keep everything else.
    rng = np.random.default_rng(330_003); pl = []
    for _ in range(20):
        ys = y.copy()
        for k in ROOTS:
            m = np.flatnonzero((R.root == k).to_numpy()); ys[m] = np.roll(y[m], int(rng.integers(250, len(m) - 250)))
        Fp, Hp, _ = walk(Xn, C, ys, d); op = np.isfinite(Fp); pl.append(plain(ys[op], Hp[op]))
    res['placebo'] = dict(mean=float(np.mean(pl)), sd=float(np.std(pl)), max=float(np.max(pl)), n_at_or_above=int(sum(v >= r['diff_usd'] for v in pl)))
    print(f"   placebo (outcomes shifted within each market, 20 runs): mean gap {np.mean(pl):+.1f}, sd {np.std(pl):.1f}, largest {np.max(pl):+.1f}; at or above the real gap: {res['placebo']['n_at_or_above']} of 20", flush=True)
    pd.DataFrame(dict(root=R.root, trade_date=R.trade_date, ns=R.ns, cell=R.cell, f=F, high=H, oos=o)).to_parquet(os.path.join(OUT, 'forecast.parquet')); open(rp, 'w').write(SS.jd(res))


def selftest():
    rng = np.random.default_rng(7); n = 6000; d = pd.Timestamp('2017-01-02') + pd.to_timedelta(np.sort(rng.integers(0, 2500, n)), unit='D'); side = np.where(rng.random(n) < 0.5, 1.0, -1.0)
    P = pd.DataFrame(dict(root=rng.choice(ROOTS, n), side=side)); C = controls(P); X = rng.normal(size=(n, 5)); X[:, 0] = side * np.abs(rng.normal(size=n)) + 0.3 * rng.normal(size=n); ok = []
    y = 0.03 * X[:, 3] + 0.1 * rng.normal(size=n); F, H, _ = walk(X, C, y, d); o = np.isfinite(F); z = plain(y[o], H[o]) / (2 * SS.ADR_NOW); ok.append(('a planted signal is found', z > 0.02))
    y = 0.05 * side + 0.1 * rng.normal(size=n); F, H, _ = walk(X, C, y, d); o = np.isfinite(F); z = plain(y[o], H[o]) / (2 * SS.ADR_NOW); ok.append(('a pure side effect does not pass through an input that leans with the side', abs(z) < 0.012))
    days = pd.DatetimeIndex(['2024-01-02', '2024-01-05', '2024-01-08', '2024-01-12', '2024-01-16', '2024-01-31', '2024-02-01']); wh, wl = week_range(days, np.array([5., 9, 7, 8, 3, 4, 6]), np.array([1., 2, 0, 3, 1, 2, 2]))
    ok.append(('last week\'s range is the latest EARLIER week', bool(np.isnan(wh[0]) and wh[2] == 9 and wl[2] == 1 and wh[4] == 8 and wl[4] == 0 and wh[5] == 3)))
    c = calendar(days); ok.append(('calendar flags', bool(c['mon'][2] == 1 and c['fri'][1] == 1 and c['tom'][5] == 1 and c['tom'][6] == 1 and c['tom'][3] == 0 and c['opex'][4] == 1 and c['opex'][2] == 0)))
    T = pd.DataFrame(dict(trade_date=['a', 'a', 'a', 'b'], ns=[1, 2, 3, 1], side=[1., -1., 1., 1.])); n_, opp, same = sequence(T); ok.append(('sequence counts use earlier bars only', bool(list(n_) == [0, 1, 2, 0] and list(opp) == [0, 1, 1, 0] and list(same) == [0, 0, 1, 0])))
    for name, v in ok:
        print(('PASS ' if v else 'FAIL ') + name)
    print(f'selftest {sum(v for _, v in ok)} of {len(ok)}'); sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    {'feat': feat, 'power': power, 'run': run, 'selftest': selftest}[sys.argv[1]]()
