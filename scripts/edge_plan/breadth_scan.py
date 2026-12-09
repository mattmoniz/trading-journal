"""Breadth deep scan (register row 407; prereg docs/BREADTH_DEEP_SCAN_PREREG_20261209.md).

Search every breadth reading on the DISCOVERY half (2016-10-03..2020-12-31) only; freeze at most 8 cells by the prereg's mechanical rule;
test them ONCE on the CONFIRMATION half (2021-01-01..2025-05-16). `build_panel(lo, hi)` cuts the NQ bars to [lo, hi] BEFORE any forward
outcome is computed, so `discover` cannot read a confirmation-half outcome (a next-day outcome past `hi` is missing by construction).

Causality (cv-118): decision at clock t uses the breadth row of minute t-1 (`asof_join` at t) and NQ bars up to t-1; entry = open of bar t.
Statistic: slope of the outcome on the reading after removing NQ's own state (Frisch-Waugh), t from day-clustered errors.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_scan.py discover | confirm --dry | confirm --user-go | check
"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_xray as X  # noqa: E402  (nq_raw / nq_minutes / session_levels: the ONE NQ cash-session loader)

REPO = BF.REPO
OUTD = os.path.join(REPO, 'scratch', 'breadth', 'scan')
PREREG = 'docs/BREADTH_DEEP_SCAN_PREREG_20261209.md'
FAMILY = 'breadth_deep_scan_20261209'
DISC_END, CONF_START = pd.Timestamp('2020-12-31'), pd.Timestamp('2021-01-01')
SUB_DISC, SUB_CONF = pd.Timestamp('2019-01-01'), pd.Timestamp('2023-03-01')
GRID = list(range(605, 936, 15))                 # 10:05 .. 15:35 every 15 min
OPEN_T, NEXT_T = 590, 945                        # 09:50, 15:45
BUCKETS = {'OPEN': [OPEN_T], 'AM': [c for c in GRID if c <= 710], 'MID': [c for c in GRID if 725 <= c <= 830],
           'PM': [c for c in GRID if c >= 845], 'ALL': GRID, 'NEXT': [NEXT_T]}
HORIZ = [5, 15, 30, 60]
QUOTA = {'DIR': 4, 'SIZE': 2, 'TREND': 2}
T_MIN, T_SUB, NAN_MAX, CLIP = 3.0, 1.0, 0.05, 5.0
PERM_DISC, PERM_CONF, PBLOCK, SEED = 20, 500, 20, 20261209
COST_USD, USD_PT = 2.0 + 2 * 2 * 0.25 * 2.0, 2.0   # $2 round trip + 2 ticks (0.25 pt) each way at $2 a point = $4


def build_panel(lo, hi):
    raw = X.nq_raw(extra=('volume', 'bid_volume', 'ask_volume', 'trades'))
    st, L = X.nq_minutes(raw), X.session_levels(raw)
    dv = st.groupby('trade_date').agg(v=('volume', 'mean'), n=('trades', 'mean'))
    vref = dv.rolling(20, min_periods=10).mean().shift(1)                      # per-minute volume / trades of the PRIOR 20 sessions (J272)
    st = st[(st.trade_date >= lo) & (st.trade_date <= hi)]
    info = st.groupby('trade_date').agg(o=('open', 'first'), c=('close', 'last'), hi=('high', 'max'), lo=('low', 'min'))
    dates = list(info.index)
    nxt = dict(zip(dates[:-1], dates[1:]))
    clocks = sorted(set([OPEN_T] + GRID + [NEXT_T]))
    rows = []
    for td, g in st.groupby('trade_date', sort=True):
        A = L.adr20.get(td, np.nan)
        if not np.isfinite(A):
            continue
        o, h, l, c, k = (g[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'clock'))
        vol, bv, av, trd = (g[x].to_numpy(float) for x in ('volume', 'bid_volume', 'ask_volume', 'trades'))
        v0, n0 = (vref.v.get(td, np.nan), vref.n.get(td, np.nan)) if td in vref.index else (np.nan, np.nan)
        n, pos = len(k), {int(x): i for i, x in enumerate(k)}
        for t in clocks:
            i = pos.get(t)
            if i is None or i < 20 or k[i - 1] != t - 1:
                continue
            d1 = np.diff(c[max(0, i - 61):i])
            seg = c[max(0, i - 31):i]
            den = np.abs(np.diff(seg)).sum()
            r = dict(trade_date=td, clock=t, entry=o[i], adr=A, rv60=d1.std() if len(d1) >= 15 else np.nan,
                     rng15=h[i - 15:i].max() - l[i - 15:i].min(), rng_open=h[:i].max() - l[:i].min(), ret15=c[i - 1] - c[i - 16],
                     ret60=c[i - 1] - (c[i - 61] if i >= 61 else o[0]), ret_open=c[i - 1] - o[0], er30p=abs(seg[-1] - seg[0]) / den if den > 0 else 0.0,
                     # J272: NQ's own SHORT-horizon state, bars <= t-1 (reported sensitivity for the cells; part of the composites' baseline)
                     rng1=h[i - 1] - l[i - 1], rng5=h[i - 5:i].max() - l[i - 5:i].min(), rv15=np.diff(c[i - 16:i]).std(), ret1=c[i - 1] - c[i - 2],
                     ret5=c[i - 1] - c[i - 6], vol5=vol[i - 5:i].sum() / (5 * v0), vol15=vol[i - 15:i].sum() / (15 * v0), trd5=trd[i - 5:i].sum() / (5 * n0),
                     delta5=(av[i - 5:i].sum() - bv[i - 5:i].sum()) / max(vol[i - 5:i].sum(), 1.0),
                     delta15=(av[i - 15:i].sum() - bv[i - 15:i].sum()) / max(vol[i - 15:i].sum(), 1.0))
            if t != NEXT_T:
                for hh in HORIZ:
                    j = i + hh
                    if j <= n and k[j - 1] == t + hh - 1:
                        r[f'ret_{hh}'], r[f'rng_{hh}'] = c[j - 1] - o[i], h[i:j].max() - l[i:j].min()
                if n - i >= 15:
                    r['ret_close'], r['rng_close'] = c[-1] - o[i], h[i:].max() - l[i:].min()
            else:
                nd = nxt.get(td)
                if nd is not None and np.isfinite(L.adr20.get(nd, np.nan)):
                    r['ret_next'], r['rng_next'], r['adr_next'] = info.c[nd] - info.o[nd], info.hi[nd] - info.lo[nd], L.adr20[nd]
            rows.append(r)
    P = pd.DataFrame(rows)
    P['decision_et'] = P.trade_date + pd.to_timedelta(P.clock, unit='m')
    F = pd.read_parquet(BF.OUT)
    j = BF.asof_join(P.decision_et, F)
    for col in BF.SCAN_SIGNED + BF.SCAN_UNSIGNED + ['q_ret15_zc', 'q_ret_open_zc']:
        P[col] = j[col].to_numpy()
    P['feat_clock'] = j['clock'].to_numpy()
    return P.sort_values(['trade_date', 'clock']).reset_index(drop=True)


def outcome_list(bucket):
    hs = ['next'] if bucket == 'NEXT' else HORIZ + ['close']
    out = [('DIR', h) for h in hs] + [('SIZE', h) for h in hs]
    return out + ([('TREND', h) for h in (30, 60, 'close')] if bucket != 'NEXT' else [])


def y_of(D, otype, h):
    adr = D['adr_next'] if h == 'next' else D['adr']
    ret, rng = D[f'ret_{h}'], D[f'rng_{h}']
    if otype == 'DIR':
        return (ret / adr).to_numpy(float)
    if otype == 'SIZE':
        return np.log((rng / adr).where(rng > 0)).to_numpy(float)
    return (ret.abs() / rng.where(rng > 0)).to_numpy(float)


def controls(D, otype, bucket):
    cols = [np.ones(len(D))]
    if len(BUCKETS[bucket]) > 1:
        cols += [(D.clock == c).to_numpy(float) for c in BUCKETS[bucket][1:]]
    a = D.adr.to_numpy(float)
    if otype == 'DIR':
        cols += [D.ret15 / a, D.ret60 / a, D.ret_open / a, D.q_ret15_zc, D.q_ret_open_zc]
    else:
        lg = lambda v: np.log(np.maximum(np.asarray(v, float), 1e-9))
        cols += [lg(D.rv60 / a), lg(D.rng15 / a), lg(D.rng_open / a), D.ret15.abs() / a, D.ret_open.abs() / a, D.er30p]
    return np.column_stack([np.asarray(c, float) for c in cols])


def controls_ext(D, otype, bucket):
    """`controls` + NQ's own short-horizon range, realised volatility, volume, trade count and signed volume (Hydrogen J272, 3b)."""
    a = D.adr.to_numpy(float)
    lg = lambda v: np.log(np.maximum(np.asarray(v, float), 1e-9))
    if otype == 'DIR':
        ex = [D.ret1 / a, D.ret5 / a, D.delta5, D.delta15]
    else:
        ex = [lg(D.rng1 / a + 1e-6), lg(D.rng5 / a), lg(D.rv15 / a), lg(D.vol5), lg(D.vol15), lg(D.trd5), D.delta5.abs(), D.delta15.abs()]
    return np.column_stack([controls(D, otype, bucket)] + [np.asarray(c, float) for c in ex])


def reading_names(otype):
    return list(BF.SCAN_SIGNED) if otype == 'DIR' else [f'abs:{c}' for c in BF.SCAN_SIGNED] + list(BF.SCAN_UNSIGNED)


def reading_frame(D, otype):
    if otype == 'DIR':
        return D[BF.SCAN_SIGNED].copy()
    R = D[BF.SCAN_SIGNED].abs()
    R.columns = [f'abs:{c}' for c in BF.SCAN_SIGNED]
    return pd.concat([R, D[BF.SCAN_UNSIGNED]], axis=1)


def fwl_t(y, Xm, C, days):
    """Slope and day-clustered t of y on each column of Xm after removing C (rows already sorted by day)."""
    Z = np.column_stack([y, Xm])
    coef, *_ = np.linalg.lstsq(C, Z, rcond=None)
    R = Z - C @ coef
    yt, Xt = R[:, 0], R[:, 1:]
    sxx = (Xt ** 2).sum(0)
    beta = (Xt * yt[:, None]).sum(0) / sxx
    S = Xt * (yt[:, None] - Xt * beta)
    starts = np.flatnonzero(np.r_[True, days[1:] != days[:-1]])
    G = np.add.reduceat(S, starts, axis=0)
    return beta, beta / np.sqrt((G ** 2).sum(0) / sxx ** 2)


def prep(D, otype, h, bucket, kept=None, scales=None, ext=False):
    """Rows of one cell family: valid outcome, controls and every kept reading; readings scaled by `scales` (discovery SD) and clipped."""
    R = reading_frame(D, otype)
    if kept is None:
        kept = [c for c in R.columns if R[c].isna().mean() <= NAN_MAX]
    R = R[kept]
    y, C = y_of(D, otype, h), controls(D, otype, bucket)
    ok = np.isfinite(y) & np.isfinite(C).all(1) & R.notna().all(1).to_numpy()
    if ext:                                                    # composites: the extended NQ-own set IS the control set
        C = controls_ext(D, otype, bucket)
        ok &= np.isfinite(C).all(1)
    Ce = controls_ext(D, otype, bucket)
    Xm = R.to_numpy(float)[ok]
    if scales is None:
        scales = {c: float(np.nanstd(Xm[:, i])) or 1.0 for i, c in enumerate(kept)}
    sc = np.array([scales[c] for c in kept])
    Xm = np.clip(Xm / sc, -CLIP, CLIP)
    return dict(y=y[ok], X=Xm, C=C[ok], Ce=Ce[ok], days=D.trade_date.to_numpy()[ok], clock=D.clock.to_numpy()[ok], kept=kept, scales=scales, ok=ok)


def permuted_X(D, kept, otype, scales, ok, rng):
    """Readings taken from a DIFFERENT session at the same clock (sessions permuted within PBLOCK-session blocks)."""
    days = np.array(sorted(D.trade_date.unique()))
    mp = {}
    for b in range(0, len(days), PBLOCK):
        blk = days[b:b + PBLOCK]
        mp.update(dict(zip(blk, rng.permutation(blk))))
    R = reading_frame(D, otype)[kept]
    R.index = pd.MultiIndex.from_arrays([D.trade_date, D.clock])
    Rp = R.reindex(pd.MultiIndex.from_arrays([D.trade_date.map(mp), D.clock])).to_numpy(float)[ok]
    sc = np.array([scales[c] for c in kept])
    Rp = np.clip(Rp / sc, -CLIP, CLIP)
    return np.where(np.isnan(Rp), np.nanmean(Rp, axis=0), Rp)


def log_look(tests, label, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label,
               'script': 'scripts/edge_plan/breadth_scan.py', 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ---------- stage: discover (discovery half only) ----------
def scan(P, rng=None, perms=0):
    """All cells on panel P. Returns (cells, placebo |t| by outcome type, kept readings + scales per (bucket, otype, h))."""
    cells, plac, meta = [], {'DIR': [], 'SIZE': [], 'TREND': []}, {}
    for bucket, clocks in BUCKETS.items():
        D = P[P.clock.isin(clocks)].reset_index(drop=True)
        for otype, h in outcome_list(bucket):
            if f'ret_{h}' not in D:
                continue
            M = prep(D, otype, h, bucket)
            if len(M['y']) < 500:
                continue
            beta, t = fwl_t(M['y'], M['X'], M['C'], M['days'])
            C0 = M['C'][:, :max(1, len(BUCKETS[bucket]))]                     # intercept + clock dummies only
            _, t_raw = fwl_t(M['y'], M['X'], C0, M['days'])
            subs = []
            for mk in (M['days'] < np.datetime64(SUB_DISC), M['days'] >= np.datetime64(SUB_DISC)):
                subs.append(fwl_t(M['y'][mk], M['X'][mk], M['C'][mk], M['days'][mk])[1] if mk.sum() > 300 else np.full(len(M['kept']), np.nan))
            meta[f'{bucket}|{otype}|{h}'] = dict(kept=M['kept'], scales=M['scales'])
            for i, name in enumerate(M['kept']):
                cells.append(dict(otype=otype, bucket=bucket, h=str(h), reading=name, n=int(len(M['y'])), days=int(len(np.unique(M['days']))),
                                  beta=float(beta[i]), t=float(t[i]), t_clock_only=float(t_raw[i]), t_sub1=float(subs[0][i]), t_sub2=float(subs[1][i])))
            for _ in range(perms):
                Xp = permuted_X(D, M['kept'], otype, M['scales'], M['ok'], rng)
                plac[otype] += list(np.abs(fwl_t(M['y'], Xp, M['C'], M['days'])[1]))
    return cells, plac, meta


def select(cells, ceil):
    """Prereg section 5: |t| >= max(3, placebo p99), both sub-periods same sign with |t| >= 1, one cell per reading per type, quotas."""
    out = []
    for otype, quota in QUOTA.items():
        seen, n = set(), 0
        for c in sorted([c for c in cells if c['otype'] == otype], key=lambda c: -abs(c['t'])):
            s = np.sign(c['t'])
            if abs(c['t']) < max(T_MIN, ceil[otype]) or n >= quota:
                break
            if c['reading'] in seen or not (s * c['t_sub1'] >= T_SUB and s * c['t_sub2'] >= T_SUB):
                continue
            seen.add(c['reading']); n += 1
            out.append(dict(c, sign=int(s)))
    return out


def discover():
    os.makedirs(OUTD, exist_ok=True)
    P = build_panel(BF.START, DISC_END)
    assert P.trade_date.max() <= DISC_END, 'discovery panel leaked past its end'
    ncell = sum(len(reading_names(o)) for b in BUCKETS for o, _ in outcome_list(b))
    look = log_look(ncell, f'Breadth deep scan DISCOVERY: up to {ncell} cells, 2016-10..2020-12 only', '2016-10-03..2020-12-31 NQ cash session, breadth v3')
    rng = np.random.default_rng(SEED)
    cells, plac, meta = scan(P, rng, PERM_DISC)
    ceil = {k: float(np.quantile(v, 0.99)) for k, v in plac.items()}
    pmax = {k: float(np.max(v)) for k, v in plac.items()}
    cands = select(cells, ceil)
    for c in cands:
        m = meta[f"{c['bucket']}|{c['otype']}|{c['h']}"]
        c['kept'], c['scales'] = m['kept'], m['scales']
    res = dict(look=look, window=['2016-10-03', str(DISC_END.date())], sessions=int(P.trade_date.nunique()), cells=len(cells),
               placebo_p99=ceil, placebo_max=pmax, placebo_n={k: len(v) for k, v in plac.items()},
               real_abs_t_p99={o: float(np.quantile([abs(c['t']) for c in cells if c['otype'] == o], 0.99)) for o in QUOTA},
               n_over_3={o: int(sum(abs(c['t']) >= 3 for c in cells if c['otype'] == o)) for o in QUOTA}, candidates=len(cands))
    pd.DataFrame(cells).to_parquet(os.path.join(OUTD, 'discovery_cells.parquet'), index=False)
    json.dump(res, open(os.path.join(OUTD, 'discovery.json'), 'w'), indent=1)
    json.dump(cands, open(os.path.join(OUTD, 'candidates.json'), 'w'), indent=1)
    print(json.dumps(res, indent=1))
    for c in cands:
        print(f"CAND {c['otype']:5s} {c['bucket']:4s} h={c['h']:5s} {c['reading']:24s} t={c['t']:+.2f} (clock-only {c['t_clock_only']:+.2f}; subs {c['t_sub1']:+.2f} / {c['t_sub2']:+.2f}) n={c['n']}")


# ---------- stage: composites (discovery half only; Amendment 1) ----------
NFOLD, EMBARGO = 5, 2
RIDGE_L = [10, 100, 1000, 10000]
CV_T_MIN, COMP_QUOTA = 2.5, {'DIR': 2, 'SIZE': 2, 'TREND': 2}
LGB = dict(n_estimators=200, learning_rate=0.03, num_leaves=8, min_child_samples=200, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
           reg_lambda=5.0, verbose=-1, n_jobs=8, random_state=SEED, deterministic=True, force_row_wise=True)
MODELS = os.path.join(OUTD, 'models')


def _folds(days):
    """Chronological session blocks; training sessions within EMBARGO sessions of the test block are purged."""
    u = np.unique(days)
    idx = np.searchsorted(u, days)
    for b in np.array_split(np.arange(len(u)), NFOLD):
        yield (idx < b[0] - EMBARGO) | (idx > b[-1] + EMBARGO), (idx >= b[0]) & (idx <= b[-1])


def _gbm(Xtr, ytr):
    import lightgbm as lgb
    return lgb.LGBMRegressor(**LGB).fit(Xtr, ytr)


def _resid(y, C):
    coef, *_ = np.linalg.lstsq(C, y, rcond=None)
    return y - C @ coef


def _ridge(A, r, lam):
    mu = A.mean(0)
    Ac = A - mu
    return np.linalg.solve(Ac.T @ Ac + lam * len(A) / 1000.0 * np.eye(A.shape[1]), Ac.T @ r), mu


def composite_cell(D, otype, h, bucket):
    """One (outcome, bucket, horizon): NQ-own boosted baseline s0 (out-of-fold), then a ridge and a boosted model of the readings on what
    is left of the outcome after NQ's own state (linear controls + s0). Returns CV stats and the full-discovery fits."""
    M = prep(D, otype, h, bucket, ext=True)
    y, Xm, C, days = M['y'], M['X'], M['C'], M['days']
    n = len(y)
    if n < 800:
        return None
    Cx = np.column_stack([C[:, 1:], M['clock']])
    folds = list(_folds(days))
    s0 = np.full(n, np.nan)
    for tr, te in folds:
        s0[te] = _gbm(Cx[tr], y[tr]).predict(Cx[te])
    Cp = np.column_stack([C, s0])
    fold_r = []
    for tr, te in folds:
        coef, *_ = np.linalg.lstsq(Cp[tr], y[tr], rcond=None)
        fold_r.append((tr, te, y[tr] - Cp[tr] @ coef, y[te] - Cp[te] @ coef))
    G = np.column_stack([Xm, M['clock']])
    res = {}
    best = None
    for lam in RIDGE_L:
        sc = np.full(n, np.nan)
        for tr, te, r_tr, _ in fold_r:
            w, mu = _ridge(Xm[tr], r_tr, lam)
            sc[te] = (Xm[te] - mu) @ w
        t = float(fwl_t(y, sc[:, None], Cp, days)[1][0])
        if best is None or t > best[0]:
            best = (t, lam, sc)
    sg = np.full(n, np.nan)
    for tr, te, r_tr, _ in fold_r:
        sg[te] = _gbm(G[tr], r_tr).predict(G[te])
    tg = float(fwl_t(y, sg[:, None], Cp, days)[1][0])
    pos = lambda sc: int(sum(np.corrcoef(r_te, sc[te])[0, 1] > 0 for _, te, _, r_te in fold_r))
    r = _resid(y, Cp)
    w, mu = _ridge(Xm, r, best[1])
    res['ridge'] = dict(cv_t=best[0], folds_pos=pos(best[2]), lam=best[1], w=[float(v) for v in w], xmean=[float(v) for v in mu], s_sd=float(np.std(best[2])))
    res['gbm'] = dict(cv_t=tg, folds_pos=pos(sg), s_sd=float(np.std(sg)))
    return dict(M=M, Cx=Cx, G=G, r=r, y=y, res=res)


def composites():
    os.makedirs(MODELS, exist_ok=True)
    P = build_panel(BF.START, DISC_END)
    assert P.trade_date.max() <= DISC_END, 'discovery panel leaked past its end'
    todo = [(b, o, h) for b in BUCKETS for o, h in outcome_list(b)]
    look = log_look(2 * len(todo), f'Breadth deep scan COMPOSITES: ridge + boosted model per cell family ({len(todo)}), purged CV, 2016-10..2020-12 only',
                    '2016-10-03..2020-12-31 NQ cash session, breadth v3')
    rows, keep = [], {}
    for bucket, otype, h in todo:
        D = P[P.clock.isin(BUCKETS[bucket])].reset_index(drop=True)
        if f'ret_{h}' not in D:
            continue
        cc = composite_cell(D, otype, h, bucket)
        if cc is None:
            continue
        for learner, v in cc['res'].items():
            rows.append(dict(otype=otype, bucket=bucket, h=str(h), learner=learner, n=int(len(cc['y'])), cv_t=v['cv_t'], folds_pos=v['folds_pos']))
        keep[(otype, bucket, str(h))] = cc
    T = pd.DataFrame(rows)
    T.to_parquet(os.path.join(OUTD, 'composites_cv.parquet'), index=False)
    chosen = []
    for otype, quota in COMP_QUOTA.items():
        seen = set()
        for r_ in T[(T.otype == otype) & (T.cv_t >= CV_T_MIN) & (T.folds_pos >= 4)].sort_values('cv_t', ascending=False).itertuples():
            if (r_.bucket, r_.h) in seen or len(seen) >= quota:
                continue
            seen.add((r_.bucket, r_.h))
            cc = keep[(otype, r_.bucket, r_.h)]
            tag = f'{otype}_{r_.bucket}_{r_.h}'
            base = _gbm(cc['Cx'], cc['y'])
            base.booster_.save_model(os.path.join(MODELS, f'{tag}_base.txt'))
            e = dict(otype=otype, bucket=r_.bucket, h=r_.h, learner=r_.learner, cv_t=float(r_.cv_t), folds_pos=int(r_.folds_pos), n=int(r_.n),
                     kept=cc['M']['kept'], scales=cc['M']['scales'], base_file=f'{tag}_base.txt', **{k: v for k, v in cc['res'][r_.learner].items() if k not in ('cv_t', 'folds_pos')})
            if r_.learner == 'gbm':
                m = _gbm(cc['G'], cc['r'])
                m.booster_.save_model(os.path.join(MODELS, f'{tag}_gbm.txt'))
                e['model_file'] = f'{tag}_gbm.txt'
                imp = sorted(zip(cc['M']['kept'] + ['clock'], m.booster_.feature_importance('gain')), key=lambda z: -z[1])[:6]
                e['top_inputs'] = [[a, float(b)] for a, b in imp]
            else:
                e['top_inputs'] = [[a, float(b)] for a, b in sorted(zip(cc['M']['kept'], e['w']), key=lambda z: -abs(z[1]))[:6]]
            for f in ('base_file', 'model_file'):
                if f in e:
                    e[f + '_sha'] = hashlib.sha256(open(os.path.join(MODELS, e[f]), 'rb').read()).hexdigest()
            chosen.append(e)
    json.dump(chosen, open(os.path.join(OUTD, 'composites.json'), 'w'), indent=1)
    print('look', look, 'learner-cells', len(T), 'cv_t >= 2.5:', int((T.cv_t >= CV_T_MIN).sum()), 'chosen', len(chosen))
    print(T.sort_values('cv_t', ascending=False).head(14).round(2).to_string(index=False))
    for e in chosen:
        print(f"COMP {e['otype']:5s} {e['bucket']:4s} h={e['h']:5s} {e['learner']:5s} cv t={e['cv_t']:+.2f} folds+ {e['folds_pos']}/5 top {[a for a, _ in e['top_inputs'][:4]]}")


# ---------- stage: confirm (ONE look on the confirmation half; --dry = the same code on discovery rows, cv-111) ----------
def cand_hash():
    """One hash over the frozen cell list and the frozen composites (whose model files carry their own sha inside composites.json)."""
    hsh = hashlib.sha256(open(os.path.join(OUTD, 'candidates.json'), 'rb').read())
    cp = os.path.join(OUTD, 'composites.json')
    if os.path.exists(cp):
        hsh.update(open(cp, 'rb').read())
    return hsh.hexdigest()


def money(D, M, x, sign, h):
    """Plain rule: trade in the slope's direction when the frozen-scale signal x is beyond 1 SD; hold h; one position at a time; 1 MNQ."""
    d = D[M['ok']].reset_index(drop=True)
    pts = d[f'ret_{h}'].to_numpy(float)
    trades, busy = [], {}
    for i in range(len(d)):
        td, t = d.trade_date.iloc[i], int(d.clock.iloc[i])
        if abs(x[i]) < 1.0 or t < busy.get(td, 0):
            continue
        busy[td] = 10 ** 6 if h in ('close', 'next') else t + int(h)
        trades.append((td, sign * np.sign(x[i]) * pts[i] * USD_PT - COST_USD))
    if not trades:
        return None
    T = pd.DataFrame(trades, columns=['trade_date', 'usd'])
    return dict(trades=len(T), usd_per_trade=float(T.usd.mean()), win_rate=float((T.usd > 0).mean()), total_usd=float(T.usd.sum()),
                trades_per_session=float(len(T) / d.trade_date.nunique()), cost_usd=COST_USD,
                by_year={int(k): round(float(v), 2) for k, v in T.groupby(pd.to_datetime(T.trade_date).dt.year).usd.mean().items()})


def confirm(dry, user_go):
    cands = json.load(open(os.path.join(OUTD, 'candidates.json')))
    if not dry:
        if not user_go:
            sys.exit('refusing: the confirmation half is ONE look; pass --user-go (user 2026-12-09: try again and look deeper)')
        hf = os.path.join(OUTD, 'freeze_hash.txt')
        if not os.path.exists(hf) or open(hf).read().strip() != cand_hash():
            sys.exit('refusing: candidates.json does not match the frozen hash (run `freeze` at the freeze commit)')
    lo, hi, sub = (BF.START, DISC_END, SUB_DISC) if dry else (CONF_START, BF.END, SUB_CONF)
    ncomp = len(json.load(open(os.path.join(OUTD, 'composites.json')))) if os.path.exists(os.path.join(OUTD, 'composites.json')) else 0
    look = log_look(0 if dry else len(cands) + ncomp, 'Breadth deep scan ' + ('confirm --dry on discovery rows (pre-spend check, no new test)' if dry else f'CONFIRMATION: {len(cands)} frozen cells + {ncomp} frozen composites, Holm 0.05'),
                    f'{lo.date()}..{hi.date()} NQ cash session, breadth v3')
    P = build_panel(lo, hi)
    assert P.trade_date.min() >= lo and P.trade_date.max() <= hi
    rng = np.random.default_rng(SEED + 1)
    out = []
    for c in cands:
        h = c['h'] if c['h'] in ('close', 'next') else int(c['h'])
        D = P[P.clock.isin(BUCKETS[c['bucket']])].reset_index(drop=True)
        M = prep(D, c['otype'], h, c['bucket'], kept=c['kept'], scales=c['scales'])
        i = c['kept'].index(c['reading'])
        beta, t = fwl_t(M['y'], M['X'], M['C'], M['days'])
        s = c['sign']
        subs = []
        for mk in (M['days'] < np.datetime64(sub), M['days'] >= np.datetime64(sub)):
            subs.append(float(fwl_t(M['y'][mk], M['X'][mk][:, [i]], M['C'][mk], M['days'][mk])[1][0]))
        Xp = np.column_stack([permuted_X(D, [c['reading']], c['otype'], c['scales'], M['ok'], rng)[:, 0] for _ in range(PERM_CONF)])
        tp = fwl_t(M['y'], Xp, M['C'], M['days'])[1]
        q = pd.qcut(M['X'][:, i], 5, labels=False, duplicates='drop')
        fin = np.isfinite(M['Ce']).all(1)
        be, te = fwl_t(M['y'][fin], M['X'][fin][:, [i]], M['Ce'][fin], M['days'][fin])
        r = dict(otype=c['otype'], bucket=c['bucket'], h=c['h'], reading=c['reading'], sign=s, t_disc=c['t'], n=int(len(M['y'])),
                 beta_ext=float(be[0]), t_ext=float(te[0]),
                 days=int(len(np.unique(M['days']))), beta=float(beta[i]), t=float(t[i]), p=float(norm.sf(s * t[i])), t_subs=subs,
                 subs_same_sign=bool(all(s * v > 0 for v in subs)), placebo_p=float((s * tp >= s * t[i]).mean()), placebo_mean_t=float(tp.mean()),
                 y_by_quintile=[float(v) for v in pd.Series(M['y']).groupby(q).mean().to_numpy()], y_sd=float(np.std(M['y'])))
        if c['otype'] == 'DIR':
            r['money_1MNQ'] = money(D, M, M['X'][:, i], s, h)
        out.append(r)
    cpath = os.path.join(OUTD, 'composites.json')
    for c in (json.load(open(cpath)) if os.path.exists(cpath) else []):
        import lightgbm as lgb
        for f in ('base_file', 'model_file'):
            if f in c:
                assert hashlib.sha256(open(os.path.join(MODELS, c[f]), 'rb').read()).hexdigest() == c[f + '_sha'], f'{c[f]} changed since the freeze'
        h = c['h'] if c['h'] in ('close', 'next') else int(c['h'])
        D = P[P.clock.isin(BUCKETS[c['bucket']])].reset_index(drop=True)
        M = prep(D, c['otype'], h, c['bucket'], kept=c['kept'], scales=c['scales'], ext=True)
        Cx = np.column_stack([M['C'][:, 1:], M['clock']])
        Cp = np.column_stack([M['C'], lgb.Booster(model_file=os.path.join(MODELS, c['base_file'])).predict(Cx)])
        if c['learner'] == 'ridge':
            w, mu = np.array(c['w']), np.array(c['xmean'])
            score = lambda Xm: (Xm - mu) @ w
        else:
            bst = lgb.Booster(model_file=os.path.join(MODELS, c['model_file']))
            score = lambda Xm: bst.predict(np.column_stack([Xm, M['clock']]))
        sc = score(M['X'])
        beta, t = fwl_t(M['y'], sc[:, None], Cp, M['days'])
        subs = [float(fwl_t(M['y'][mk], sc[mk][:, None], Cp[mk], M['days'][mk])[1][0]) for mk in (M['days'] < np.datetime64(sub), M['days'] >= np.datetime64(sub))]
        tp = np.array([fwl_t(M['y'], score(permuted_X(D, c['kept'], c['otype'], c['scales'], M['ok'], rng))[:, None], Cp, M['days'])[1][0] for _ in range(PERM_CONF)])
        ry, rs = _resid(M['y'], Cp), _resid(sc, Cp)
        q = pd.qcut(sc, 5, labels=False, duplicates='drop')
        r = dict(otype=c['otype'], bucket=c['bucket'], h=c['h'], reading=f"COMPOSITE:{c['learner']}", sign=1, t_disc=c['cv_t'], n=int(len(M['y'])),
                 days=int(len(np.unique(M['days']))), beta=float(beta[0]), t=float(t[0]), p=float(norm.sf(t[0])), t_subs=subs,
                 subs_same_sign=bool(all(v > 0 for v in subs)), placebo_p=float((tp >= t[0]).mean()), placebo_mean_t=float(tp.mean()),
                 partial_r2=float(np.corrcoef(ry, rs)[0, 1] ** 2), y_by_quintile=[float(v) for v in pd.Series(M['y']).groupby(q).mean().to_numpy()],
                 y_sd=float(np.std(M['y'])), resid_sd_after_nq_own=float(np.std(ry)))
        if c['otype'] == 'DIR':
            r['money_1MNQ'] = money(D, M, sc / c['s_sd'], 1, h)
        out.append(r)
    order = sorted(range(len(out)), key=lambda k: out[k]['p'])
    stop = False
    for rank, k in enumerate(order):
        r = out[k]
        r['holm_alpha'] = 0.05 / (len(out) - rank)
        r['holm_pass'] = (not stop) and r['p'] < r['holm_alpha']
        stop = stop or not r['holm_pass']
        r['PASS'] = bool(r['holm_pass'] and r['placebo_p'] < 0.10 and r['subs_same_sign'])
    res = dict(look=look, dry=dry, window=[str(lo.date()), str(hi.date())], candidates_sha256=cand_hash(), sessions=int(P.trade_date.nunique()), results=out)
    json.dump(res, open(os.path.join(OUTD, 'confirm_dry.json' if dry else 'confirmation.json'), 'w'), indent=1)
    for r in out:
        print(f"{'PASS' if r['PASS'] else 'fail'} {r['otype']:5s} {r['bucket']:4s} h={r['h']:5s} {r['reading']:24s} disc t={r['t_disc']:+.2f} -> t={r['t']:+.2f}{(' (strict NQ controls ' + format(r['t_ext'], '+.2f') + ')') if 't_ext' in r else ''} p={r['p']:.4f} "
              f"(holm {r['holm_alpha']:.4f}) subs {r['t_subs'][0]:+.2f}/{r['t_subs'][1]:+.2f} placebo p={r['placebo_p']:.3f} n={r['n']}")
    print('look', look, 'sessions', res['sessions'])


def check():
    """Unit checks on the discovery half (no look: reads no outcome beyond what the checks compare against raw bars of the same rows)."""
    P = build_panel(BF.START, pd.Timestamp('2017-03-31'))
    raw = X.nq_raw()
    st = X.nq_minutes(raw).set_index('minute_et')
    r = P[(P.clock == 725) & P.ret_30.notna()].iloc[40]
    t0 = r.decision_et
    assert abs(r.entry - st.open[t0]) < 1e-9 and abs(r.ret_30 - (st.close[t0 + pd.Timedelta(minutes=29)] - st.open[t0])) < 1e-9, 'forward return misaligned'
    assert abs(r.ret15 - (st.close[t0 - pd.Timedelta(minutes=1)] - st.close[t0 - pd.Timedelta(minutes=16)])) < 1e-9, 'past return misaligned'
    assert (P.feat_clock.dropna() == P.clock[P.feat_clock.notna()] - 1).mean() > 0.999, 'breadth row is not the minute before the decision'
    D = P[P.clock.isin(GRID)].reset_index(drop=True)
    M = prep(D, 'DIR', 30, 'ALL')
    rng = np.random.default_rng(0)
    plant = (M['y'] / np.std(M['y']) + rng.normal(0, 3, len(M['y'])))[:, None]          # a reading that sees the future: t must be large
    past = (D.ret15 / D.adr).to_numpy()[M['ok']][:, None]                                # a reading that is a control: slope must be ~0
    tp = fwl_t(M['y'], plant, M['C'], M['days'])[1][0]
    tc = fwl_t(M['y'], past / np.std(past), M['C'], M['days'])[1][0]
    assert tp > 8 and abs(tc) < 0.5, f'plant t {tp:.1f}, control t {tc:.2e}'   # a control's residual is numerical noise: t ~ 0
    print(f'CHECK PASS: alignment ok, plant t {tp:.1f}, control t {tc:.1e}, rows {len(P)}')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'discover':
        discover()
    elif cmd == 'composites':
        composites()
    elif cmd == 'freeze':
        open(os.path.join(OUTD, 'freeze_hash.txt'), 'w').write(cand_hash()); print('frozen', cand_hash())
    elif cmd == 'confirm':
        confirm('--dry' in sys.argv, '--user-go' in sys.argv)
    elif cmd == 'check':
        check()
    else:
        print('commands: check | discover | composites | freeze | confirm --dry | confirm --user-go')
