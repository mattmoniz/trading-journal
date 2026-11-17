"""Evaluation of docs/MSM_HEAD2_STAGE2_PREREG_20261117.md (Head 2 Stage 2: tick-only direction primary, RTH, EXPLORE only).
Modes:
  --synthetic noise|planted   harness check on SYNTHETIC targets (no label file is opened, no look): noise must give S1 CIs covering 0; planted (a signal on p_r30) must be recovered with its sign.
  (default)                   the counted run: checks the prereg sha against scratch/msm/head2/stage2_freeze.json, logs the ledger look FIRST, then joins the labels.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/eval_head2.py [--synthetic noise|planted] [--cells primary|all] [--no-wf]"""
import os, sys, json, hashlib, argparse, datetime, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, cv, features as F, features2 as F2, features_h2 as FH, eval_head1 as E1
ROOT = store.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'head2'); PREREG = os.path.join(ROOT, 'docs', 'MSM_HEAD2_STAGE2_PREREG_20261117.md')
LOG = []

# ---- mirror map (prereg section 3) ----
NEG = ['p_r5', 'p_r30', 'p_r120', 'x_ret30', 'x_imb30', 'x_cusum_dir', 'f_imb1', 'f_imb5', 'f_imb30', 'e_r5', 'e_r30', 'e_div5', 'e_div30', 'e_div30s', 'e_imb30',
       's_pdc', 's_ppoc', 's_vwap', 's_on_pos', 's_on_imb', 's_open_vs_va'] + [c for c in FH.ALL if c.startswith(('h_lr', 'hv_lr', 'k_g'))]
ONE_MINUS = ['p_pos1', 'p_pos5', 'p_pos20']
PAIRS = [('s_pdh', 's_pdl'), ('s_pvah', 's_pval'), ('s_onh', 's_onl'), ('s_or5h', 's_or5l'), ('s_ibh', 's_ibl'), ('s_pwh', 's_pwl')]
UNSIGNED = F.B_COLS + ['x_sigma', 'x_accel', 'x_absret30', 'x_vol30rel', 'x_dow', 'p_eff30', 'p_eff120'] + F2.GROUPS['C2_vol'] + ['f_vpin', 'f_kyle30', 'f_kyle120', 'f_absorb30', 'f_hawkes10', 'f_hawkes60', 's_touched'] \
    + F2.GROUPS['C5_clock'] + [c for c in FH.ALL if c.startswith('k_d')] + ['k_nprior']
LIB = F.B_COLS + F.X_COLS + F2.ALL + FH.ALL
KDE = [c for c in FH.ALL if c.startswith('k_')]
HS_KEYS = [str(h).replace('.', 'p') for h in FH.HS]
MOM = ['p_r5', 'p_r30', 'p_r120', 'x_ret30', 'x_sigma', 'b_clock', 'b_clock2', 'v_sigfast_ratio']
NOFLOW = F.B_COLS + F.X_COLS + F2.GROUPS['C1_price'] + F2.GROUPS['C2_vol'] + F2.GROUPS['C4_struct'] + F2.GROUPS['C5_clock']
FLOW_ES = [c for c in LIB if c not in KDE]


def check_mirror_map():
    cls = NEG + ONE_MINUS + [a for p in PAIRS for a in p] + UNSIGNED
    dup = {c for c in cls if cls.count(c) > 1}; missing = [c for c in LIB if c not in cls]; extra = [c for c in cls if c not in LIB]
    assert not dup and not missing and not extra, f'mirror map: dup {dup} missing {missing} extra {extra}'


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


def kde_cols(h):
    return [c for c in KDE if c == 'k_nprior' or c.endswith('_' + h)]


def augment(T):
    M = mirror(T); M['D'] = -T['D']; return pd.concat([T, M], ignore_index=True)


def fit_fold(T, S, cols, choose_h):
    """Fits on the mirror-augmented T; returns (prediction on S, class, chosen h or None). With choose_h, cols is the list WITHOUT KDE and h is chosen by the best inner-CV loss."""
    TA = augment(T)
    if not choose_h:
        m = cv.FittedModel(TA, MOM, cols, 'D', 'w', 'reg'); return m.predict(S), m.cls, None
    best = None
    for h in HS_KEYS:
        m = cv.FittedModel(TA, MOM, cols + kde_cols(h), 'D', 'w', 'reg'); L = min(m.inner.values())
        if best is None or L < best[0]: best = (L, h, m)
    return best[2].predict(S), best[2].cls, best[1]


def boot_mean(dates, x, w, nb=10000, block_days=1, seed=cv.SEED):
    """Weighted mean of x with a (circular) day-block bootstrap CI and one-sided p (H1 > 0)."""
    g = pd.DataFrame({'date': dates, 'a': x * w, 'b': w}).groupby('date')[['a', 'b']].sum().values; n = len(g)
    if n < 2: return float('nan'), [float('nan')] * 2, 1.0
    obs = g[:, 0].sum() / g[:, 1].sum(); rng = np.random.default_rng(seed); nblk = int(np.ceil(n / block_days)); bs = np.empty(nb)
    for i in range(nb):
        st = rng.integers(0, n, nblk); idx = (st[:, None] + np.arange(block_days)[None, :]).ravel()[:n] % n; s = g[idx].sum(0); bs[i] = s[0] / s[1]
    return float(obs), [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], float(((bs <= 0).sum() + 1) / (nb + 1))


def thresholds(D, pred, lookback=60):
    """Per date: (P10, P90) of pred over the CUSUM events of the previous `lookback` dates; NaN for the first `lookback` dates."""
    dl = sorted(D.date.unique()); by = {d: pred[(D.date == d).values] for d in dl}; th = {}
    for i, d in enumerate(dl):
        if i < lookback: th[d] = (np.nan, np.nan); continue
        h = np.concatenate([by[x] for x in dl[i - lookback:i]]); h = h[np.isfinite(h)]; th[d] = (np.percentile(h, 10), np.percentile(h, 90))
    return th


def fires(D, pred, th):
    lo = D.date.map(lambda d: th.get(d, (np.nan, np.nan))[0]).values; hi = D.date.map(lambda d: th.get(d, (np.nan, np.nan))[1]).values
    side = np.where(pred >= hi, 1, np.where(pred <= lo, -1, 0)); side[~np.isfinite(lo)] = 0; return side


def say(*a):
    s = ' '.join(str(x) for x in a); LOG.append(s); print(s, flush=True)


def stats(D, side, pred, H, nb):
    """S1-S5 and descriptives for one model's fires on CUSUM events D (columns dL, dS, sL, sS, D, w, date)."""
    f = side != 0; Df = D[f]; s = side[f]; w = Df.w.values; dts = Df.date.values
    if f.sum() < 10: return dict(n_fires=int(f.sum()))
    pnl = np.where(s > 0, Df.dL, Df.dS); pnl_s = np.where(s > 0, Df.sL, Df.sS); x1 = s * Df.D.values / 2
    q = float((s > 0).mean()); x2 = pnl - (q * Df.dL.values + (1 - q) * Df.dS.values)
    allD = sorted(D.date.unique()); half = allD[len(allD) // 2]; hm = dts < half
    o = dict(n_fires=int(f.sum()), fire_dates=int(pd.Series(dts).nunique()), long_share=q)
    o['S1'] = dict(zip(('mean', 'ci95', 'p'), boot_mean(dts, x1, w, nb)))
    o['S1']['ci95_block5'] = boot_mean(dts, x1, w, nb // 2, 5)[1]; o['S1']['ci95_block10'] = boot_mean(dts, x1, w, nb // 2, 10)[1]
    o['S1']['halves'] = [boot_mean(dts[m], x1[m], w[m], 200)[0] for m in (hm, ~hm)]; o['S1']['unweighted'] = float(x1.mean())
    o['S2'] = dict(zip(('mean', 'ci95', 'p'), boot_mean(dts, x2, w, nb)))
    o['S3'] = dict(zip(('mean', 'ci95', 'p'), boot_mean(dts, pnl, w, nb))); o['S3']['halves'] = [boot_mean(dts[m], pnl[m], w[m], 200)[0] for m in (hm, ~hm)]
    o['S3']['stress_mean'] = boot_mean(dts, pnl_s, w, 200)[0]; o['S3']['unweighted'] = float(pnl.mean())
    o['S3']['usd_per_day'] = float(pd.Series(pnl).groupby(dts).sum().reindex(allD[60:], fill_value=0).mean())
    o['long'] = dict(n=int((s > 0).sum()), S1=float(x1[s > 0].mean()) if (s > 0).any() else None, pnl=float(pnl[s > 0].mean()) if (s > 0).any() else None)
    o['short'] = dict(n=int((s < 0).sum()), S1=float(x1[s < 0].mean()) if (s < 0).any() else None, pnl=float(pnl[s < 0].mean()) if (s < 0).any() else None)
    day = pd.Series(x1 * w).groupby(dts).sum(); o['S1']['top5_day_share'] = float(day.nlargest(5).sum() / day.sum()) if day.sum() > 0 else None
    ok = np.isfinite(pred); qb = pd.qcut(np.abs(pred[ok]), 5, labels=False, duplicates='drop'); xa = np.sign(pred[ok]) * D.D.values[ok] / 2
    qm = pd.Series(xa).groupby(qb).mean().values; from scipy.stats import spearmanr
    o['S5'] = dict(quintile_means=[float(v) for v in qm], spearman=float(spearmanr(np.arange(len(qm)), qm)[0]), top_minus_bottom=float(qm[-1] - qm[0]))
    o['pnl_by_day'] = pd.Series(pnl).groupby(dts).sum()
    return o


def run_cell(D, R, models, nb, wf):
    """Outer purged K-fold OOF predictions for every model on CUSUM (D) and RANDOM (R) events; returns {model: (predD, predR, classes, hs)}."""
    P = {m: [np.full(len(D), np.nan), np.full(len(R), np.nan), [], []] for m in models}
    for test, emb in cv.outer_folds(sorted(D.date.unique()), 6):
        te = D.date.isin(test).values; tr = ~D.date.isin(test | emb).values; ter = R.date.isin(test).values
        S = pd.concat([D[te], R[ter]], ignore_index=True)
        for m, (cols, ch) in models.items():
            p, cls, h = fit_fold(D[tr], S, cols, ch); P[m][0][te] = p[:te.sum()]; P[m][1][ter] = p[te.sum():]; P[m][2].append(cls); P[m][3].append(h)
            say(f'  fold {min(test)}..{max(test)} {m}: class {cls}' + (f' h {h}' if h else ''))
    if wf:
        p = np.full(len(D), np.nan); cols, ch = models['M_full']
        for mo in sorted(m for m in D.date.str[:7].unique() if m >= '2023-09'):
            te = (D.date.str[:7] == mo).values; tr = (D.date < mo + '-01').values
            if D[tr].date.nunique() < 60: continue
            p[te] = fit_fold(D[tr], D[te], cols, ch)[0]
        P['WF'] = [p, None, [], []]
    return P


def antisymmetry_check(D):
    """A mirror-augmented RIDGE must be exactly antisymmetric: pred(mirror(x)) = -pred(x) (prereg section 4)."""
    dates = sorted(D.date.unique()); T = D[D.date.isin(dates[:len(dates) // 2])]; S = D[D.date.isin(dates[len(dates) // 2:])].head(2000)
    m = cv.FittedModel(augment(T), MOM, FLOW_ES, 'D', 'w', 'reg', classes=('ridge',)); a, b = m.predict(S), m.predict(mirror(S))
    err = float(np.max(np.abs(a + b))); say(f'antisymmetry (ridge, mirror-augmented): max |p(x) + p(mirror x)| = {err:.2e} (pred scale {np.std(a):.3g})')
    assert err < 1e-6 * max(1.0, np.std(a)), 'mirror augmentation does not give an antisymmetric ridge'


def synth(D, mode, rng):
    """Synthetic outcomes of a plausible scale (no label is read): Sigma ~ N(-4, 100), D ~ N(0, 200) (+ 60 x standardized h_lr60 when planted: a NEW Head 2 input, so M_full and
    M_flow_es should recover it and M_mom / M_noflow should not)."""
    sig = rng.normal(-4, 100, len(D)); d = rng.normal(0, 200, len(D))
    if mode == 'planted': z = D.h_lr60.fillna(0).values; d = d + 60 * np.clip((z - np.nanmean(z)) / np.nanstd(z), -3, 3)
    return sig / 2 + d / 2, sig / 2 - d / 2


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--synthetic', choices=['noise', 'planted']); ap.add_argument('--cells', default='all'); ap.add_argument('--no-wf', action='store_true')
    ap.add_argument('--nb', type=int, default=10000); A = ap.parse_args(); check_mirror_map(); os.makedirs(OUT, exist_ok=True)
    tag = f'_synthetic_{A.synthetic}' if A.synthetic else ''; look = None; sha = hashlib.sha256(open(PREREG, 'rb').read()).hexdigest()
    if not A.synthetic:
        fz = json.load(open(os.path.join(OUT, 'stage2_freeze.json')))
        if sha != fz['prereg_sha256']: sys.exit('Stage 2 prereg changed since the freeze: stopping')
        o = dict(family='msm_head2_stage2_20261117', dataWindow='explore 2023-03-07..2025-05-16 (msm tick store), RTH CUSUM + RANDOM events', kind='EXPLORE', tests=3,
                 label='Head 2 Stage 2: tick-only mirror-symmetric direction primary (3 cells, S1 vs random direction, Holm)', script='scripts/msm/eval_head2.py', prereg='docs/MSM_HEAD2_STAGE2_PREREG_20261117.md')
        r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
        if r.returncode != 0: sys.exit('LOOK NOT LOGGED: ' + r.stderr)
        look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    say('look', look, 'prereg sha', sha[:16], 'mode', A.synthetic or 'COUNTED', datetime.datetime.now().isoformat(timespec='seconds'))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet')); ev = ev[(ev.date >= '2023-03-07') & (ev.date <= '2025-05-16')]
    bad, unsafe, roll, thin = E1.exclusions(mn); ev = ev[~ev.date.isin(bad | unsafe | roll | thin)]
    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet')); f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
    fh = pd.read_parquet(os.path.join(OUT, 'features_h2_rth.parquet'))
    df0 = ev[['date', 'dec_sec', 'kind']].merge(f1.drop(columns=['kind'], errors='ignore'), on=['date', 'dec_sec']).merge(f2, on=['date', 'dec_sec']).merge(fh, on=['date', 'dec_sec'])
    rng = np.random.default_rng(cv.SEED)
    if not A.synthetic: lab = pd.read_parquet(os.path.join(OUT, 'labels_h2_rth.parquet')); df0 = df0.merge(lab, on=['date', 'dec_sec', 'kind'])
    say('rows', len(df0), df0.groupby('kind').size().to_dict(), 'dates', df0.date.nunique())
    CELLS = [(60, 2), (60, 3), (15, 2)] if A.cells == 'all' else [(60, 2)]
    res = dict(look=look, prereg_sha256=sha, mode=A.synthetic or 'COUNTED', cells={}); pvals = {}
    for H, k in CELLS:
        key = f'H{H}_k{k}'; say(f'== cell {key}')
        pops = {}
        for kind in ('CUSUM', 'RANDOM'):
            X = df0[df0.kind == kind].sort_values(['date', 'dec_sec']).reset_index(drop=True)
            if A.synthetic: X['dL'], X['dS'] = synth(X, A.synthetic, rng); X['sL'], X['sS'] = X.dL - 4, X.dS - 4
            else: X['dL'], X['dS'], X['sL'], X['sS'] = X[f'd_R{H}_{k}L'], X[f'd_R{H}_{k}S'], X[f'd_S{H}_{k}L'], X[f'd_S{H}_{k}S']
            X = X.dropna(subset=['dL', 'dS']).reset_index(drop=True); X['D'] = X.dL - X.dS; X['w'] = cv.uniqueness(X, H); pops[kind] = X
        D, R = pops['CUSUM'], pops['RANDOM']
        if A.synthetic and key == 'H60_k2': antisymmetry_check(D)
        models = {'M_mom': (MOM, False), 'M_full': (FLOW_ES, True)}
        if (H, k) == (60, 2): models.update({'M_noflow': (NOFLOW, False), 'M_flow_es': (FLOW_ES, False)})
        P = run_cell(D, R, models, A.nb, wf=(H, k) == (60, 2) and not A.no_wf)
        cres = {}; byday = {}
        for m in models:
            th = thresholds(D, P[m][0]); side = fires(D, P[m][0], th); st = stats(D, side, P[m][0], H, A.nb); byday[m] = st.pop('pnl_by_day', None)
            st['classes'] = P[m][2]; st['h'] = P[m][3]
            if m == 'M_full':
                sr = fires(R, P[m][1], th); fr = sr != 0
                st['S7_random'] = dict(n=int(fr.sum()), S1=boot_mean(R.date.values[fr], sr[fr] * R.D.values[fr] / 2, R.w.values[fr], 2000)) if fr.sum() > 10 else None
                if 'WF' in P:
                    sw = fires(D, P['WF'][0], thresholds(D, P['WF'][0])); fw = sw != 0
                    st['S6_walk_forward'] = boot_mean(D.date.values[fw], sw[fw] * D.D.values[fw] / 2, D.w.values[fw], 2000) if fw.sum() > 10 else None
            cres[m] = st
            if 'S1' in st: say(f"  {m}: fires {st['n_fires']} long {st['long_share']:.2f} | S1 {st['S1']['mean']:+.2f} {np.round(st['S1']['ci95'], 2)} p {st['S1']['p']:.4f} | S2 {st['S2']['mean']:+.2f} | S3 {st['S3']['mean']:+.2f} {np.round(st['S3']['ci95'], 2)} stress {st['S3']['stress_mean']:+.2f} | S5 rho {st['S5']['spearman']:+.2f}")
        if byday.get('M_full') is not None and byday.get('M_mom') is not None:
            allD = sorted(D.date.unique())[60:]; diff = byday['M_full'].reindex(allD, fill_value=0) - byday['M_mom'].reindex(allD, fill_value=0); hm = np.array(allD) < allD[len(allD) // 2]
            cres['M_full']['S4_vs_mom'] = dict(zip(('mean', 'ci95', 'p'), boot_mean(np.array(allD), diff.values, np.ones(len(allD)), 2000))); cres['M_full']['S4_vs_mom']['halves'] = [float(diff[hm].mean()), float(diff[~hm].mean())]
        if 'S1' in cres['M_full']: pvals[key] = cres['M_full']['S1']['p']
        res['cells'][key] = cres
        pd.DataFrame({'date': D.date, 'dec_sec': D.dec_sec, **{f'pred_{m}': P[m][0] for m in P}}).to_parquet(os.path.join(OUT, f'oof_stage2{tag}_{key}.parquet'))
    ks = sorted(pvals, key=pvals.get); holm = {}; run = 0.0
    for i, kk in enumerate(ks): run = max(run, min(1.0, (len(ks) - i) * pvals[kk])); holm[kk] = run
    res['holm'] = holm; say('Holm (S1, M_full):', {k_: round(v, 4) for k_, v in holm.items()})
    json.dump(res, open(os.path.join(OUT, f'stage2_results{tag}.json'), 'w'), indent=1, default=float); open(os.path.join(OUT, f'stage2_output{tag}.txt'), 'w').write('\n'.join(LOG) + '\n')
