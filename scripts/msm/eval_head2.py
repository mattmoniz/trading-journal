"""Evaluation of docs/MSM_HEAD2_STAGE2_PREREG_20261117.md (Head 2 Stage 2: tick-only direction primary, RTH, EXPLORE only).
Modes:
  --synthetic noise|planted   harness check on SYNTHETIC targets (no label file is opened, no look): noise must give S1 CIs covering 0; planted (60 x standardized h_lr60, see synth()) must be recovered with its sign.
  (default)                   the counted run: checks the prereg sha against scratch/msm/head2/stage2_freeze.json, logs the ledger look FIRST, then joins the labels.
Usage: scripts/msm/guard.sh 2200 scratch/.venv/bin/python scripts/msm/eval_head2.py [--synthetic noise|planted] [--cells primary|all] [--no-kfold] [--seed N] [--nb N]
A1 (2026-11-17): every gate uses WALK-FORWARD predictions (run_wf); the K-fold OOF S1 is reported only."""
import os, sys, json, hashlib, argparse, datetime, subprocess, gc
import numpy as np, pandas as pd, lightgbm as lgb
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, cv, features as F, features2 as F2, features_h2 as FH, eval_head1 as E1
ROOT = store.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'head2'); PREREG = os.path.join(ROOT, 'docs', 'MSM_HEAD2_STAGE2_PREREG_20261117.md')
PREREG_SF = os.path.join(ROOT, 'docs', 'MSM_H60_SCALEFREE_PREREG_20261117.md')
LOG = []; DSR_SLOTS = []; PRIMARY_DAILY_PNL = None

# ---- mirror map (prereg section 3) ----
NEG = ['p_r5', 'p_r30', 'p_r120', 'x_ret30', 'x_imb30', 'x_cusum_dir', 'f_imb1', 'f_imb5', 'f_imb30', 'e_r5', 'e_r30', 'e_div5', 'e_div30', 'e_div30s', 'e_imb30',
       's_pdc', 's_ppoc', 's_vwap', 's_on_pos', 's_on_imb', 's_open_vs_va'] + [c for c in FH.ALL + FH.KDE_U_COLS if c.startswith(('h_lr', 'hv_lr', 'k_g'))]
ONE_MINUS = ['p_pos1', 'p_pos5', 'p_pos20']
PAIRS = [('s_pdh', 's_pdl'), ('s_pvah', 's_pval'), ('s_onh', 's_onl'), ('s_or5h', 's_or5l'), ('s_ibh', 's_ibl'), ('s_pwh', 's_pwl')]
UNSIGNED = F.B_COLS + ['x_sigma', 'x_accel', 'x_absret30', 'x_vol30rel', 'x_dow', 'p_eff30', 'p_eff120'] + F2.GROUPS['C2_vol'] + ['f_vpin', 'f_kyle30', 'f_kyle120'] + F2.SF_COLS + ['f_absorb30', 'f_hawkes10', 'f_hawkes60', 's_touched'] \
    + F2.GROUPS['C5_clock'] + [c for c in FH.ALL + FH.KDE_U_COLS if c.startswith('k_d')] + ['k_nprior']
LIB = F.B_COLS + F.X_COLS + F2.ALL + FH.ALL
LIB_SF = F.B_COLS + F.X_COLS + [c + '_sf' if c in ('f_kyle30', 'f_kyle120') else c for c in F2.ALL] + FH.ALL_U
KDE = [c for c in FH.ALL if c.startswith('k_')]
KDE_SF = [c for c in FH.ALL_U if c.startswith('k_')]
HS_KEYS = [str(h).replace('.', 'p') for h in FH.HS]
HS_U_KEYS = ['u' + str(h).replace('.', 'p') for h in FH.HS_U]
N_TRIALS_SLOTS = 3 * (1 + len(HS_KEYS)) + 2          # registered (cell, model, h) slots: per cell M_mom + M_full x h; + M_noflow, M_flow_es on H60_k2 (x 3 inner classes for the DSR)
MOM = ['p_r5', 'p_r30', 'p_r120', 'x_ret30', 'x_sigma', 'b_clock', 'b_clock2', 'v_sigfast_ratio']
NOFLOW = F.B_COLS + F.X_COLS + F2.GROUPS['C1_price'] + F2.GROUPS['C2_vol'] + F2.GROUPS['C4_struct'] + F2.GROUPS['C5_clock']
FLOW_ES = [c for c in LIB if c not in KDE]
FLOW_ES_SF = [c + '_sf' if c in ('f_kyle30', 'f_kyle120') else c for c in FLOW_ES]


def check_mirror_map():
    cls = NEG + ONE_MINUS + [a for p in PAIRS for a in p] + UNSIGNED
    dup = {c for c in cls if cls.count(c) > 1}
    missing = [c for c in LIB if c not in cls]
    missing_sf = [c for c in LIB_SF if c not in cls]
    extra = [c for c in cls if c not in LIB and c not in LIB_SF]
    assert not dup and not missing and not missing_sf and not extra, f'mirror map: dup {dup} missing {missing} missing_sf {missing_sf} extra {extra}'


def mirror(X):
    """Price reflected about the decision price (prereg section 3). X: DataFrame with the library columns (others untouched)."""
    M = X.copy()
    for c in NEG:
        if c in M: M[c] = -X[c]
    for c in ONE_MINUS:
        if c in M: M[c] = 1 - X[c]
    for a, b in PAIRS:
        if a in M and b in M: M[a], M[b] = -X[b], -X[a]
    return M


def kde_cols(h, kde_pool=None):
    pool = KDE if kde_pool is None else kde_pool
    return [c for c in pool if c == 'k_nprior' or c.endswith('_' + h)]


def augment(T):
    M = mirror(T); M['D'] = -T['D']; return pd.concat([T, M], ignore_index=True)


def antisym(f, S):
    """Job 13 must-fix 1: the policy score is the antisymmetric part 0.5 (f(x) - f(mirror x)), exact for every class (LightGBM / hybrid splits and bagging are not antisymmetric)."""
    return 0.5 * (f(S) - f(mirror(S)))


def refit_like(m, TA, cols):
    """Refit m's chosen class at m's chosen settings (ridge alpha, boosting rounds, hybrid base alpha) on TA; returns raw predict(S). Used for the inner-OOF scale only."""
    y, w = TA.D.values, TA.w.values; X = TA[cols].values
    if m.cls == 'ridge':
        lf = cv.LinearFit(X, y, w, 'reg', m.lin.m.alpha); return lambda S: lf(S[cols].values)
    rounds = lgb.Booster(model_str=m.booster).num_trees()
    if m.cls == 'lgb':
        b = cv._lgb_train(X, y, w, 'reg', rounds); return lambda S: b.predict(S[cols].values, raw_score=True)
    base = cv.LinearFit(TA[MOM].values, y, w, 'reg', m.base.m.alpha); b = cv._lgb_train(X, y, w, 'reg', rounds, base(TA[MOM].values))
    return lambda S: b.predict(S[cols].values, raw_score=True) + base(S[MOM].values)


def inner_oof_scale(m, TA, cols):
    """Job 13 must-fix 2: the SD of the antisymmetrized inner-CV out-of-fold predictions of the chosen model (training fold only). Every outer fold's score is divided by its own scale, so the
    rolling P90/P10 thresholds compare like with like across fold boundaries (model class / bandwidth switches no longer swing the fire rate)."""
    o = np.full(len(TA), np.nan)
    for trn, te in cv.inner_splits(TA):
        f = refit_like(m, TA[trn], cols); o[te] = antisym(f, TA[te])
    o = o[np.isfinite(o)]; return float(np.std(o)) if len(o) > 1 and np.std(o) > 0 else 1.0


def fit_fold(T, S, cols, choose_h, hs_keys=HS_KEYS, kde_pool=None):
    """Fits on the mirror-augmented T; returns (normalized antisymmetric prediction on S, class, chosen h or None, inner losses per h). With choose_h, cols is the list WITHOUT KDE and h is
    chosen by the best inner-CV loss."""
    TA = augment(T)
    if not choose_h:
        m = cv.FittedModel(TA, MOM, cols, 'D', 'w', 'reg'); sc = inner_oof_scale(m, TA, cols); return antisym(m.predict, S) / sc, m.cls, None, None
    best = None; Lh = {}
    for h in hs_keys:
        c = cols + kde_cols(h, kde_pool); m = cv.FittedModel(TA, MOM, c, 'D', 'w', 'reg'); L = min(m.inner.values()); Lh[h] = dict(m.inner)
        if best is None or L < best[0]: best = (L, h, m, c)
    sc = inner_oof_scale(best[2], TA, best[3])
    return antisym(best[2].predict, S) / sc, best[2].cls, best[1], Lh


def boot_mean(dates, x, w, nb=10000, block_days=1, seed=cv.SEED):
    """Weighted mean of x with a (circular) day-block bootstrap CI and one-sided p (H1 > 0)."""
    g = pd.DataFrame({'date': dates, 'a': x * w, 'b': w}).groupby('date')[['a', 'b']].sum().values; n = len(g)
    if n < 2: return float('nan'), [float('nan')] * 2, 1.0
    obs = g[:, 0].sum() / g[:, 1].sum(); rng = np.random.default_rng(seed); nblk = int(np.ceil(n / block_days)); bs = np.empty(nb)
    for i in range(nb):
        st = rng.integers(0, n, nblk); idx = (st[:, None] + np.arange(block_days)[None, :]).ravel()[:n] % n; s = g[idx].sum(0); bs[i] = s[0] / s[1]
    return float(obs), [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], float(((bs <= 0).sum() + 1) / (nb + 1))


def thresholds(D, pred, lookback=60, min_dates=20):
    """Per date: (P10, P90) of pred over the CUSUM events of the previous `lookback` dates; NaN for the first `lookback` dates and while fewer than `min_dates` of those dates
    carry a prediction (A1: the walk-forward's first months fire only once 20 dates of its own scores exist)."""
    dl = sorted(D.date.unique()); by = {d: pred[(D.date == d).values] for d in dl}; th = {}
    for i, d in enumerate(dl):
        if i < lookback: th[d] = (np.nan, np.nan); continue
        win = [by[x][np.isfinite(by[x])] for x in dl[i - lookback:i]]
        if sum(len(x) > 0 for x in win) < min_dates: th[d] = (np.nan, np.nan); continue
        h = np.concatenate(win); th[d] = (np.percentile(h, 10), np.percentile(h, 90))
    return th


def fires(D, pred, th):
    lo = D.date.map(lambda d: th.get(d, (np.nan, np.nan))[0]).values; hi = D.date.map(lambda d: th.get(d, (np.nan, np.nan))[1]).values
    side = np.where(pred >= hi, 1, np.where(pred <= lo, -1, 0)); side[~np.isfinite(lo)] = 0; return side


def causal_long_share(dts, s, w, min_fires=20):
    """S2's q per fire: the uniqueness-weighted long share of the fires on EARLIER dates (0.5 until >= min_fires earlier fires), so S2 stays a martingale difference."""
    g = pd.DataFrame({'d': dts, 'l': (s > 0) * w, 'w': w, 'n': 1}).groupby('d')[['l', 'w', 'n']].sum().sort_index()
    c = g.cumsum().shift(1).fillna(0.0); q = np.where(c.n >= min_fires, c.l / c.w.where(c.w > 0, np.nan), 0.5); q = pd.Series(np.nan_to_num(q, nan=0.5), index=g.index)
    return q.reindex(dts).values


def causal_quintile(D, pred, lookback=60, min_dates=20):
    """S5 quintile of |pred| per event from the 20/40/60/80th percentiles of |pred| over the previous `lookback` dates (>= min_dates with predictions); -1 when no edges."""
    dl = sorted(D.date.unique()); a = np.abs(pred); by = {d: a[(D.date == d).values] for d in dl}; out = np.full(len(D), -1)
    for i, d in enumerate(dl):
        if i < lookback: continue
        win = [by[x][np.isfinite(by[x])] for x in dl[i - lookback:i]]
        if sum(len(x) > 0 for x in win) < min_dates: continue
        edges = np.percentile(np.concatenate(win), [20, 40, 60, 80]); m = (D.date == d).values & np.isfinite(a)
        out[m] = np.searchsorted(edges, a[m], side='right')
    return out


def say(*a):
    s = ' '.join(str(x) for x in a); LOG.append(s); print(s, flush=True)


def stats(D, side, pred, H, nb, eval_dates):
    """S1-S5 and descriptives for one model's fires on CUSUM events D (columns dL, dS, sL, sS, D, w, date). eval_dates: sorted dates with thresholds (halves and per-day sums use them)."""
    f = side != 0; Df = D[f]; s = side[f]; w = Df.w.values; dts = Df.date.values
    if f.sum() < 10: return dict(n_fires=int(f.sum()))
    pnl = np.where(s > 0, Df.dL, Df.dS); pnl_s = np.where(s > 0, Df.sL, Df.sS); x1 = s * Df.D.values / 2
    q = float((s > 0).mean()); qd = causal_long_share(dts, s, w); x2 = pnl - (qd * Df.dL.values + (1 - qd) * Df.dS.values)   # job 15 must-fix 3: causal, weighted q
    allD = list(eval_dates); half = allD[len(allD) // 2]; hm = dts < half
    o = dict(n_fires=int(f.sum()), fire_dates=int(pd.Series(dts).nunique()), long_share=q)
    o['S1'] = dict(zip(('mean', 'ci95', 'p'), boot_mean(dts, x1, w, nb)))
    o['S1']['ci95_block5'] = boot_mean(dts, x1, w, nb // 2, 5)[1]; o['S1']['ci95_block10'] = boot_mean(dts, x1, w, nb // 2, 10)[1]
    o['S1']['halves'] = [boot_mean(dts[m], x1[m], w[m], 200)[0] for m in (hm, ~hm)]; o['S1']['unweighted'] = float(x1.mean())
    o['S2'] = dict(zip(('mean', 'ci95', 'p'), boot_mean(dts, x2, w, nb)))
    o['S3'] = dict(zip(('mean', 'ci95', 'p'), boot_mean(dts, pnl, w, nb))); o['S3']['halves'] = [boot_mean(dts[m], pnl[m], w[m], 200)[0] for m in (hm, ~hm)]
    o['S3']['stress_mean'] = boot_mean(dts, pnl_s, w, 200)[0]; o['S3']['unweighted'] = float(pnl.mean())
    o['S3']['usd_per_day'] = float(pd.Series(pnl).groupby(dts).sum().reindex(allD, fill_value=0).mean())
    o['long'] = dict(n=int((s > 0).sum()), S1=float(x1[s > 0].mean()) if (s > 0).any() else None, pnl=float(pnl[s > 0].mean()) if (s > 0).any() else None)
    o['short'] = dict(n=int((s < 0).sum()), S1=float(x1[s < 0].mean()) if (s < 0).any() else None, pnl=float(pnl[s < 0].mean()) if (s < 0).any() else None)
    day = pd.Series(x1 * w).groupby(dts).sum(); o['S1']['top5_day_share'] = float(day.nlargest(5).sum() / day.sum()) if day.sum() > 0 else None
    from scipy.stats import spearmanr
    qb = causal_quintile(D, pred); ok = np.isfinite(pred) & (qb >= 0) & D.date.isin(set(allD)).values         # job 15 should-fix 5: rolling causal edges, evaluated dates only
    qm = pd.Series(np.sign(pred[ok]) * D.D.values[ok] / 2).groupby(qb[ok]).mean().reindex(range(5)).values
    o['S5'] = dict(quintile_means=[float(v) for v in qm], spearman=float(spearmanr(np.arange(5), qm)[0]) if np.isfinite(qm).all() else None,
                   top_minus_bottom=float(qm[-1] - qm[0]), n=int(ok.sum()))
    okp = np.isfinite(pred); qp = pd.qcut(np.abs(pred[okp]), 5, labels=False, duplicates='drop'); qmp = pd.Series(np.sign(pred[okp]) * D.D.values[okp] / 2).groupby(qp).mean().values
    o['S5_pooled_descriptive'] = dict(quintile_means=[float(v) for v in qmp], note='pooled qcut over all months: not causal, reported only')
    o['pnl_by_day'] = pd.DataFrame({'pnl': pnl, 'pnl_w': pnl * w, 'x1_w': x1 * w}).groupby(dts).sum()      # job 13 must-fix 4: uniqueness-weighted daily sums for S4
    return o


def daily_sharpe(byday, alld):
    s = byday['pnl'].reindex(alld, fill_value=0.0); return float(s.mean() / s.std()) if s.std() > 0 else float('nan')


def pass_check(st, H, k):
    """Prereg section 7 as amended after job 13 (applied mechanically; the counted verdict is this function's output)."""
    if 'S1' not in st: return dict(PASS=False, why='fewer than 10 fires')
    c = dict(S1_p_holm_lt_005=None, S1_ci_excl_0=st['S1']['ci95'][0] > 0, S2_ci_lower_gt_0=st['S2']['ci95'][0] > 0, S3_ci_lower_gt_0=st['S3']['ci95'][0] > 0,
             S3_stress_gt_0=st['S3']['stress_mean'] > 0, S1_both_halves_gt_0=all(v > 0 for v in st['S1']['halves']),
             S5_top_minus_bottom_gt_0=st['S5']['top_minus_bottom'] > 0)
    s4 = st.get('S4_vs_mom'); c['S4_weighted_pnl_gt_0_all_and_halves'] = bool(s4 and s4['mean'] > 0 and all(v > 0 for v in s4['halves']))
    return c                                                                            # A1: S6 (walk-forward) is now the basis of every gate; the K-fold OOF S1 is reported only


def run_cell(D, R, models, hs_keys=HS_KEYS, kde_pool=None):
    """Outer purged K-fold OOF predictions for every model on CUSUM (D) and RANDOM (R) events; returns {model: (predD, predR, classes, hs)}."""
    P = {m: [np.full(len(D), np.nan), np.full(len(R), np.nan), [], []] for m in models}
    for test, emb in cv.outer_folds(sorted(D.date.unique()), 6):
        te = D.date.isin(test).values; tr = ~D.date.isin(test | emb).values; ter = R.date.isin(test).values
        S = pd.concat([D[te], R[ter]], ignore_index=True)
        for m, (cols, ch) in models.items():
            p, cls, h, Lh = fit_fold(D[tr], S, cols, ch, hs_keys=hs_keys, kde_pool=kde_pool); P[m][0][te] = p[:te.sum()]; P[m][1][ter] = p[te.sum():]; P[m][2].append(cls); P[m][3].append(h)
            say(f'  fold {min(test)}..{max(test)} {m}: class {cls}' + (f' h {h}' if h else '') + (' inner L(h): ' + ', '.join(f'{k}={min(v.values()):.2f}' for k, v in Lh.items()) if Lh else ''))
    return P


def run_wf(D, R, models, hs_keys=HS_KEYS, kde_pool=None):
    """A1 (2026-11-17, after the noise harness): the INFERENTIAL predictions. Expanding monthly walk-forward (test months from 2023-09, >= 60 training dates), every model, CUSUM and
    RANDOM events scored. Month m's model sees only earlier months, so each month's S1 term has mean zero given the past and the terms are uncorrelated (a martingale difference
    sequence): the day bootstrap is valid. The K-fold OOF S1 is not (each fold's model trains on the other folds' outcomes, so fold terms covary; on pure noise its CI excluded 0 in
    7 of 36 model-draws, Bengio & Grandvalet 2004)."""
    P = {m: [np.full(len(D), np.nan), np.full(len(R), np.nan), [], []] for m in models}
    for mo in sorted(x for x in D.date.str[:7].unique() if x >= '2023-09'):
        te = (D.date.str[:7] == mo).values; tr = (D.date < mo + '-01').values; ter = (R.date.str[:7] == mo).values
        if D[tr].date.nunique() < 60: continue
        S = pd.concat([D[te], R[ter]], ignore_index=True)
        for m, (cols, ch) in models.items():
            p, cls, h, Lh = fit_fold(D[tr], S, cols, ch, hs_keys=hs_keys, kde_pool=kde_pool); P[m][0][te] = p[:te.sum()]; P[m][1][ter] = p[te.sum():]; P[m][2].append(cls); P[m][3].append(h)
        say(f'  WF {mo}: ' + ', '.join(f'{m} {P[m][2][-1]}' + (f' h {P[m][3][-1]}' if P[m][3][-1] else '') for m in models))
    return P


def antisymmetry_check(D, cols=FLOW_ES):
    """A mirror-augmented RIDGE must be exactly antisymmetric: pred(mirror(x)) = -pred(x) (prereg section 4)."""
    dates = sorted(D.date.unique()); T = D[D.date.isin(dates[:len(dates) // 2])]; S = D[D.date.isin(dates[len(dates) // 2:])].head(2000)
    m = cv.FittedModel(augment(T), MOM, cols, 'D', 'w', 'reg', classes=('ridge',)); a, b = m.predict(S), m.predict(mirror(S))
    err = float(np.max(np.abs(a + b))); say(f'antisymmetry (ridge, mirror-augmented): max |p(x) + p(mirror x)| = {err:.2e} (pred scale {np.std(a):.3g})')
    assert err < 1e-6 * max(1.0, np.std(a)), 'mirror augmentation does not give an antisymmetric ridge'
    MS = mirror(S); assert np.allclose(mirror(MS)[cols].values, S[cols].values, equal_nan=True), 'mirror(mirror(x)) != x'
    for c in ('lgb', 'hybrid'):                                                       # job 13 must-fix 1: the raw trees are NOT antisymmetric; the policy score antisym() is, exactly
        m = cv.FittedModel(augment(T), MOM, cols, 'D', 'w', 'reg', classes=(c,)); a, b = m.predict(S), m.predict(MS); raw = float(np.max(np.abs(a + b)))
        e2 = float(np.max(np.abs(antisym(m.predict, S) + antisym(m.predict, MS)))); say(f'antisymmetry ({c}): raw max |p(x) + p(mirror x)| = {raw:.3g} (scale {np.std(a):.3g}); antisym() score: {e2:.2e}')
        assert e2 < 1e-9 * max(1.0, np.std(a)), f'antisym() score of {c} is not antisymmetric'


def synth(D, mode, rng):
    """Synthetic outcomes of a plausible scale (no label is read): Sigma ~ N(-4, 100), D ~ N(0, 200) (+ 60 x standardized h_lr60 when planted: a NEW Head 2 input, so M_full and
    M_flow_es should recover it and M_mom / M_noflow should not)."""
    sig = rng.normal(-4, 100, len(D)); d = rng.normal(0, 200, len(D))
    if mode == 'planted': z = D.h_lr60.fillna(0).values; d = d + 60 * np.clip((z - np.nanmean(z)) / np.nanstd(z), -3, 3)
    return sig / 2 + d / 2, sig / 2 - d / 2


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--synthetic', choices=['noise', 'planted']); ap.add_argument('--cells', default='all'); ap.add_argument('--no-kfold', action='store_true')
    ap.add_argument('--nb', type=int, default=10000); ap.add_argument('--seed', type=int, default=None); ap.add_argument('--scalefree', action='store_true'); A = ap.parse_args()
    if A.seed is not None and not A.synthetic: sys.exit('--seed is for --synthetic runs only')
    check_mirror_map(); os.makedirs(OUT, exist_ok=True)                            # job 15 must-fix 2: was inside the if body (never ran)
    sf_prefix = 'scalefree_' if A.scalefree else ''
    tag = (f'_{sf_prefix}synthetic_{A.synthetic}' if A.scalefree else f'_synthetic_{A.synthetic}') + (f'_seed{A.seed}' if A.seed is not None else '') if A.synthetic else ('_scalefree' if A.scalefree else '')
    look = None; prereg_path = PREREG_SF if A.scalefree else PREREG; sha = hashlib.sha256(open(prereg_path, 'rb').read()).hexdigest()
    if not A.synthetic:
        if A.scalefree:
            o = dict(family='msm_h60_scalefree_explore_20261117', dataWindow='explore 2023-03-07..2025-05-16 (msm tick store), RTH CUSUM + RANDOM events', kind='EXPLORE', tests=1,
                     label='Head 2 H60_k3 scale-free rebuild Gate A explore walk-forward (M_mom, M_full_sf, M_flow_es_sf)', script='scripts/msm/eval_head2.py --scalefree', prereg='docs/MSM_H60_SCALEFREE_PREREG_20261117.md')
        else:
            fz = json.load(open(os.path.join(OUT, 'stage2_freeze.json')))
            if sha != fz['prereg_sha256']: sys.exit('Stage 2 prereg changed since the freeze: stopping')
            o = dict(family='msm_head2_stage2_20261117', dataWindow='explore 2023-03-07..2025-05-16 (msm tick store), RTH CUSUM + RANDOM events', kind='EXPLORE', tests=3,
                     label='Head 2 Stage 2: tick-only mirror-symmetric direction primary (3 cells, S1 vs random direction, Holm)', script='scripts/msm/eval_head2.py', prereg='docs/MSM_HEAD2_STAGE2_PREREG_20261117.md')
        r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
        if r.returncode != 0: sys.exit('LOOK NOT LOGGED: ' + r.stderr)
        look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    say('look', look, 'prereg sha', sha[:16], 'mode', (f'scalefree/{A.synthetic or "COUNTED"}' if A.scalefree else (A.synthetic or 'COUNTED')), datetime.datetime.now().isoformat(timespec='seconds'))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet')); ev = ev[(ev.date >= '2023-03-07') & (ev.date <= '2025-05-16')]
    bad, unsafe, roll, thin = E1.exclusions(mn); ev = ev[~ev.date.isin(bad | unsafe | roll | thin)]
    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet')); f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
    fh = pd.read_parquet(os.path.join(OUT, 'features_h2_sf_rth.parquet' if A.scalefree else 'features_h2_rth.parquet'))
    df0 = ev[['date', 'dec_sec', 'kind']].merge(f1, on=['date', 'dec_sec', 'kind']).merge(f2, on=['date', 'dec_sec']).merge(fh, on=['date', 'dec_sec'])   # job 15 must-fix 1: f1 keyed by kind
    if A.scalefree:
        f2sf = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_sf_rth.parquet'))
        df0 = df0.merge(f2sf, on=['date', 'dec_sec']); del f2sf
    assert not df0.duplicated(['date', 'dec_sec', 'kind']).any(), 'duplicate events after the feature merge'
    del mn, ev, f1, f2, fh; gc.collect()                                                 # job 15 must-fix 4: memory headroom under the guard
    rng = np.random.default_rng(cv.SEED if A.seed is None else A.seed)            # --seed: extra synthetic noise draws (harness false-positive rate)
    if not A.synthetic:
        lab = pd.read_parquet(os.path.join(OUT, 'labels_h2_rth.parquet')); df0 = df0.merge(lab, on=['date', 'dec_sec', 'kind']); del lab
        assert not df0.duplicated(['date', 'dec_sec', 'kind']).any(), 'duplicate events after the label merge'
    say('rows', len(df0), df0.groupby('kind').size().to_dict(), 'dates', df0.date.nunique())
    CELLS = [(60, 3)] if A.scalefree else ([(60, 2), (60, 3), (15, 2)] if A.cells == 'all' else [(60, 2)])
    full_name = 'M_full_sf' if A.scalefree else 'M_full'
    primary_cell = 'H60_k3' if A.scalefree else 'H60_k2'
    hs_keys, kde_pool = (HS_U_KEYS, KDE_SF) if A.scalefree else (HS_KEYS, KDE)
    res = dict(look=look, prereg_sha256=sha, mode=A.synthetic or 'COUNTED', scalefree=A.scalefree, cells={}); pvals = {}
    for H, k in CELLS:
        key = f'H{H}_k{k}'; say(f'== cell {key}')
        pops = {}
        for kind in ('CUSUM', 'RANDOM'):
            X = df0[df0.kind == kind].sort_values(['date', 'dec_sec']).reset_index(drop=True)
            if A.synthetic: X['dL'], X['dS'] = synth(X, A.synthetic, rng); X['sL'], X['sS'] = X.dL - 4, X.dS - 4
            else: X['dL'], X['dS'], X['sL'], X['sS'] = X[f'd_R{H}_{k}L'], X[f'd_R{H}_{k}S'], X[f'd_S{H}_{k}L'], X[f'd_S{H}_{k}S']
            X = X.dropna(subset=['dL', 'dS']).reset_index(drop=True); X['D'] = X.dL - X.dS; X['w'] = cv.uniqueness(X, H); pops[kind] = X
        D, R = pops['CUSUM'], pops['RANDOM']
        if A.synthetic and key == primary_cell: antisymmetry_check(D, cols=FLOW_ES_SF if A.scalefree else FLOW_ES)
        if A.scalefree:
            models = {'M_mom': (MOM, False), 'M_full_sf': (FLOW_ES_SF, True), 'M_flow_es_sf': (FLOW_ES_SF, False)}
        else:
            models = {'M_mom': (MOM, False), 'M_full': (FLOW_ES, True)}
            if (H, k) == (60, 2): models.update({'M_noflow': (NOFLOW, False), 'M_flow_es': (FLOW_ES, False)})
        P = run_wf(D, R, models, hs_keys=hs_keys, kde_pool=kde_pool)                                                # A1: walk-forward predictions are the inferential basis of every gate
        K = None if A.no_kfold else run_cell(D, R, models, hs_keys=hs_keys, kde_pool=kde_pool)                     # K-fold OOF: reported only (its CI is too narrow, see run_wf)
        cres = {}; byday = {}; evd = {}
        for m in models:
            th = thresholds(D, P[m][0]); evd[m] = sorted(d for d, t in th.items() if np.isfinite(t[0])); side = fires(D, P[m][0], th)
            st = stats(D, side, P[m][0], H, A.nb, evd[m]); byday[m] = st.pop('pnl_by_day', None)
            st['basis'] = 'walk-forward'; st['eval_dates'] = dict(first=evd[m][0], last=evd[m][-1], n=len(evd[m])) if evd[m] else None; st['classes'] = P[m][2]; st['h'] = P[m][3]
            if A.scalefree and evd[m]:
                ev_mask = D.date.isin(set(evd[m])).values
                tmp_m = pd.DataFrame({'mo': D.date.str[:7].values[ev_mask], 'p': P[m][0][ev_mask], 'f': (side[ev_mask] != 0).astype(float)})
                st['monthly'] = {mo: dict(n=int(len(g)), fire_rate=float(g['f'].mean()), score_sd=float(np.nanstd(g['p']))) for mo, g in tmp_m.groupby('mo')}
            if K is not None:
                sk = fires(D, K[m][0], thresholds(D, K[m][0])); fk = sk != 0
                st['kfold_S1_reported'] = boot_mean(D.date.values[fk], sk[fk] * D.D.values[fk] / 2, D.w.values[fk], 2000) if fk.sum() > 10 else None
                st['kfold_classes'] = K[m][2]; st['kfold_h'] = K[m][3]
            if m == full_name:
                sr = fires(R, P[m][1], th); fr = sr != 0
                st['S7_random'] = dict(n=int(fr.sum()), S1=boot_mean(R.date.values[fr], sr[fr] * R.D.values[fr] / 2, R.w.values[fr], 2000)) if fr.sum() > 10 else None
                sr2 = fires(R, P[m][1], thresholds(R, P[m][1])); fr2 = sr2 != 0                # job 13 should-fix 2: RANDOM events under their OWN rolling P90/P10 (CI upper < 0 = warning)
                st['S7_random_own_th'] = dict(n=int(fr2.sum()), S1=boot_mean(R.date.values[fr2], sr2[fr2] * R.D.values[fr2] / 2, R.w.values[fr2], 2000)) if fr2.sum() > 10 else None
            cres[m] = st
            if 'S1' in st: say(f"  {m}: fires {st['n_fires']} long {st['long_share']:.2f} | S1 {st['S1']['mean']:+.2f} {np.round(st['S1']['ci95'], 2)} p {st['S1']['p']:.4f} | S2 {st['S2']['mean']:+.2f} | S3 {st['S3']['mean']:+.2f} {np.round(st['S3']['ci95'], 2)} stress {st['S3']['stress_mean']:+.2f} | S5 rho {st['S5']['spearman']:+.2f}"
                                  + (f" | kfold S1 {st['kfold_S1_reported'][0]:+.2f} (reported)" if st.get('kfold_S1_reported') else ''))
        allD = evd[full_name]                                                                  # the walk-forward's evaluated dates
        if not allD: sys.exit(f'{key}: walk-forward produced no evaluated dates')
        if evd.get('M_mom') != allD: say(f'  WARNING {key}: M_mom evaluated dates differ from {full_name} ({len(evd.get("M_mom") or [])} vs {len(allD)}); S4 uses {full_name} dates, 0 elsewhere')
        hm = np.array(allD) < allD[len(allD) // 2]
        if byday.get(full_name) is not None and byday.get('M_mom') is not None:
            s4 = {}
            for col in ('pnl_w', 'x1_w', 'pnl'):                                              # GATED: uniqueness-weighted P&L ('pnl_w'); x1_w and unweighted pnl reported
                diff = byday[full_name][col].reindex(allD, fill_value=0) - byday['M_mom'][col].reindex(allD, fill_value=0)
                r = dict(zip(('mean', 'ci95', 'p'), boot_mean(np.array(allD), diff.values, np.ones(len(allD)), 2000))); r['halves'] = [float(diff[hm].mean()), float(diff[~hm].mean())]; s4[col] = r
            cres[full_name]['S4_vs_mom'] = dict(s4['pnl_w'], unweighted_pnl=s4['pnl'], x1_weighted=s4['x1_w'])
        for m in models:                                                                        # job 13 must-fix 5: daily-P&L Sharpe per trial slot (DSR computed after all cells)
            if byday.get(m) is not None: DSR_SLOTS.append(dict(cell=key, model=m, daily_sr=daily_sharpe(byday[m], allD), n_days=len(allD)))
        if key == primary_cell and byday.get(full_name) is not None: PRIMARY_DAILY_PNL = byday[full_name]['pnl'].reindex(allD, fill_value=0.0).values
        if 'S1' in cres[full_name]: pvals[key] = cres[full_name]['S1']['p']
        cres[full_name]['pass_checks'] = pass_check(cres[full_name], H, k)
        res['cells'][key] = cres; gc.collect()
        pd.DataFrame({'date': D.date, 'dec_sec': D.dec_sec, **{f'wf_{m}': P[m][0] for m in P}, **({f'kfold_{m}': K[m][0] for m in K} if K else {})}).to_parquet(os.path.join(OUT, f'oof_stage2{tag}_{key}.parquet'))
    ks = sorted(pvals, key=pvals.get); holm = {}; run = 0.0
    for i, kk in enumerate(ks): run = max(run, min(1.0, (len(ks) - i) * pvals[kk])); holm[kk] = run
    res['holm'] = holm; say(f'Holm (S1, {full_name}):', {k_: round(v, 4) for k_, v in holm.items()})
    for kk, v in holm.items():
        pc = res['cells'][kk][full_name].get('pass_checks', {})
        if 'PASS' in pc: continue
        pc['S1_p_holm_lt_005'] = bool(v < 0.05); pc = {a: (bool(b) if b is not None else None) for a, b in pc.items()}; pc['PASS'] = all(x for x in pc.values() if x is not None)
        res['cells'][kk][full_name]['pass_checks'] = pc; say(f'  {kk} PASS: {pc["PASS"]}  ', {a: b for a, b in pc.items() if a != "PASS"})
    # Deflated Sharpe (job 13 must-fix 5): daily P&L returns; trials = the recorded slots x 3 inner classes; sr_trial_std from the observed slots
    srs = [s['daily_sr'] for s in DSR_SLOTS if np.isfinite(s['daily_sr'])]; n_tr = N_TRIALS_SLOTS * 3
    try:
        sys.path.insert(0, os.path.join(ROOT, 'scripts', 'ml_meta_labeling')); import deflated_sharpe as DS
        if PRIMARY_DAILY_PNL is not None and len(srs) > 1:
            res['dsr'] = dict(n_trials=n_tr, slots=DSR_SLOTS, sr_trial_std=float(np.std(srs)),
                              at_n_trials=DS.deflated_sharpe_ratio(PRIMARY_DAILY_PNL, n_tr, float(np.std(srs))),
                              note='scripts/ml_meta_labeling/deflated_sharpe.py on the primary cell M_full walk-forward DAILY P&L (its evaluated dates, 0 on no-fire days); reported, not gated')
            say('DSR (primary, daily P&L):', {a: (round(b, 4) if isinstance(b, float) else b) for a, b in res['dsr']['at_n_trials'].items()})
    except Exception as e:
        res['dsr'] = dict(error=str(e), slots=DSR_SLOTS)
    json.dump(res, open(os.path.join(OUT, f'stage2_results{tag}.json'), 'w'), indent=1, default=float); open(os.path.join(OUT, f'stage2_output{tag}.txt'), 'w').write('\n'.join(LOG) + '\n')
