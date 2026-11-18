"""Evaluation, freeze, nightly scoring, blind count, and prospective read for MSM Head 3.
Models:
  M_static: bet_class_coarse + is_long + scale-free geometry
  M_state:  C1-C6 (with f_kyle*_sf) + prequential Head 1 + is_long-signed flow/mom/ES
  M_full:   M_static + M_state (PRIMARY)

Modes:
  --freeze                    Fit M_static/M_state/M_full on all DEV fires and save frozen_models.pkl + frozen_config.json.
  --score-day YYYY-MM-DD      Outcome-blind nightly scoring of one day's clean RTH fires -> prospective_ledger.parquet.
  --blind-count               Write outcome-free msmHead3Forward telemetry to public/forward_shadow_counts.json.
  --read 25|60                Verify freeze SHA, log ONE FORWARD look, label first N clean sessions, evaluate frozen models.
  --mode dev --confirm-dev    Pre-freeze DEV walk-forward + placebos + DEV gate (Claude runs).
  --synthetic <mode>          Frozen-then-prospective split on DEV features with synthetic labels ONLY.
"""
import os
import sys
import json
import pickle
import hashlib
import tempfile
import datetime
import argparse
import subprocess
import numpy as np
import pandas as pd
import lightgbm as lgb
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store
import cv
import features_head3 as FH3
import labels_head3 as LH3

sys.path.insert(0, os.path.join(store.ROOT, 'scripts', 'ml_meta_labeling'))
from deflated_sharpe import deflated_sharpe_ratio

ROOT = store.ROOT
OUT = os.path.join(ROOT, 'scratch', 'msm', 'head3')
FROZEN_PKL_PATH = os.path.join(OUT, 'frozen_models.pkl')
FROZEN_CFG_PATH = os.path.join(OUT, 'frozen_config.json')
LEDGER_PATH = os.path.join(OUT, 'prospective_ledger.parquet')
PROSP_FEAT_PATH = os.path.join(OUT, 'prospective_features.parquet')
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
MINUTES_PATH = os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')

FREEZE_FILES = {
    'features_head3': 'scripts/msm/features_head3.py',
    'labels_head3': 'scripts/msm/labels_head3.py',
    'eval_head3': 'scripts/msm/eval_head3.py',
    'extract_setups_h3': 'scripts/msm/extract_setups_h3.mjs',
    'prereg': 'docs/MSM_HEAD3_PREREG_20261118.md',   # job 32 SHOULD 2: the frozen prereg text itself is hashed
}


def prospective_from_now():
    """First session whose 09:35 ET decision window starts AFTER the freeze (job 32 MUST 4): today if frozen before
    09:35 ET on a weekday, else the next weekday."""
    from zoneinfo import ZoneInfo
    now = datetime.datetime.now(ZoneInfo('America/New_York'))
    d = now.date()
    if now.weekday() < 5 and (now.hour, now.minute) < (9, 35):
        return d.isoformat()
    d += datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d.isoformat()

RIDGE_ALPHAS = (10.0, 100.0, 1000.0)
LGB_SPECS = (
    ('lgb_d2', dict(max_depth=2, num_leaves=4, learning_rate=0.03, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=20.0, verbose=-1, seed=cv.SEED, num_threads=4)),
    ('lgb_d3', dict(max_depth=3, num_leaves=7, learning_rate=0.03, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=20.0, verbose=-1, seed=cv.SEED, num_threads=4)),
)
N_HPARAM_SETS = len(RIDGE_ALPHAS) + len(LGB_SPECS)


class H3FittedModel:
    """Picklable wrapper for a fitted Head 3 Ridge or LightGBM model."""

    def __init__(self, cols, spec, lin=None, booster_str=None):
        self.cols = list(cols)
        self.spec = spec
        self.lin = lin
        self.booster_str = booster_str

    def predict(self, S):
        X = S[self.cols].values
        if self.lin is not None:
            return self.lin(X)
        b = lgb.Booster(model_str=self.booster_str)
        return b.predict(X)

    def top_features(self, k=10):
        if self.lin is not None:
            imp = np.abs(self.lin.m.coef_)
        else:
            b = lgb.Booster(model_str=self.booster_str)
            imp = b.feature_importance(importance_type='gain')
        order = np.argsort(-imp)
        return [self.cols[int(i)] for i in order[:k]]


def _lgb_fit_inner(T, cols, ycol, wcol, splits, params_base):
    L = 0.0
    W = 0.0
    its = []
    X = T[cols].values
    y = T[ycol].values
    w = T[wcol].values
    dates_arr = T['date'].values
    for trn, te in splits:
        td = sorted(set(dates_arr[trn]))
        cut = td[max(1, int(len(td) * 0.8))]
        fit_m = trn & (dates_arr < cut)
        val_m = trn & (dates_arr >= cut)
        if fit_m.sum() < 50 or val_m.sum() < 20:
            fit_m = trn
            val_m = te
        n_fit = int(fit_m.sum())
        p = dict(params_base, objective='regression', min_data_in_leaf=max(60, n_fit // 100))
        ds = lgb.Dataset(X[fit_m], y[fit_m], weight=w[fit_m])
        dv = lgb.Dataset(X[val_m], y[val_m], weight=w[val_m], reference=ds)
        m = lgb.train(p, ds, 1500, valid_sets=[dv], callbacks=[lgb.early_stopping(50, verbose=False)])
        best = m.best_iteration or 100
        p2 = dict(params_base, objective='regression', min_data_in_leaf=max(60, int(trn.sum()) // 100))
        m2 = lgb.train(p2, lgb.Dataset(X[trn], y[trn], weight=w[trn]), best)
        pred = m2.predict(X[te])
        L += float(np.sum(((pred - y[te]) ** 2) * w[te]))
        W += float(w[te].sum())
        its.append(best)
    return L / max(W, 1e-12), max(10, int(round(np.mean(its))))


def fit_h3_model_obj(T, cols, ycol='y_target', wcol='w'):
    """Fit M_static / M_state / M_full using <= 5 hyperparameter sets via 3-fold date-grouped inner CV."""
    splits = cv.inner_splits(T, k=3)
    best_loss = np.inf
    best_spec = None
    best_param = None

    X = T[cols].values
    y = T[ycol].values
    w = T[wcol].values

    for alpha in RIDGE_ALPHAS:
        L = 0.0
        W = 0.0
        for trn, te in splits:
            f = cv.fit_linear_fixed(X[trn], y[trn], w[trn], 'reg', alpha)
            pred = f(X[te])
            L += float(np.sum(((pred - y[te]) ** 2) * w[te]))
            W += float(w[te].sum())
        loss_val = L / max(W, 1e-12)
        if loss_val < best_loss:
            best_loss, best_spec, best_param = loss_val, f'ridge_a{int(alpha)}', alpha

    for name, pbase in LGB_SPECS:
        loss_val, n_rounds = _lgb_fit_inner(T, cols, ycol, wcol, splits, pbase)
        if loss_val < best_loss:
            best_loss, best_spec, best_param = loss_val, name, (pbase, n_rounds)

    if best_spec.startswith('ridge_'):
        model = cv.LinearFit(X, y, w, 'reg', best_param)
        return H3FittedModel(cols, best_spec, lin=model)
    pbase, n_rounds = best_param
    p = dict(pbase, objective='regression', min_data_in_leaf=max(60, len(T) // 100))
    booster = lgb.train(p, lgb.Dataset(X, y, weight=w), n_rounds)
    return H3FittedModel(cols, best_spec, booster_str=booster.model_to_string())


def fit_h3_model(T, cols, ycol='y_target', wcol='w'):
    m = fit_h3_model_obj(T, cols, ycol=ycol, wcol=wcol)
    return m.predict, m.spec


def expanding_wf(df, cols, ycol='y_target', wcol='w', min_days=40, step=10, embargo=1):
    """Expanding walk-forward with 1-session embargo and refit every 10 trading days."""
    dates = sorted(df['date'].unique())
    preds = np.full(len(df), np.nan)
    chosen = []
    for i in range(min_days, len(dates), step):
        test_dates = set(dates[i:i + step])
        train_end = i - embargo
        if train_end < min_days - embargo:
            continue
        train_dates = set(dates[:train_end])
        tr_mask = df['date'].isin(train_dates).values
        te_mask = df['date'].isin(test_dates).values
        if tr_mask.sum() < 100 or te_mask.sum() == 0:
            continue
        pred_fn, spec = fit_h3_model(df[tr_mask], cols, ycol=ycol, wcol=wcol)
        preds[te_mask] = pred_fn(df[te_mask])
        chosen.append((dates[i], spec))
    return preds, chosen


def block_bootstrap_delta(dates, delta, nb=2000, block_days=1, seed=cv.SEED):
    """Circular block bootstrap over trading days for paired mean delta per fire."""
    tmp = pd.DataFrame({'date': dates, 'd': delta, 'n': 1.0})
    g = tmp.groupby('date', sort=True)[['d', 'n']].sum().values
    obs = float(g[:, 0].sum() / g[:, 1].sum())
    n_days = len(g)
    if n_days < 2:
        return dict(obs=obs, ci95=[obs, obs], p_one_sided=1.0, sd=0.0, z=0.0)
    rng = np.random.default_rng(seed)
    nblk = int(np.ceil(n_days / block_days))
    bs = np.empty(nb)
    for b in range(nb):
        st = rng.integers(0, n_days, nblk)
        idx = (st[:, None] + np.arange(block_days)[None, :]).ravel()[:n_days] % n_days
        s = g[idx].sum(0)
        bs[b] = s[0] / s[1]
    sd = float(np.std(bs, ddof=1))
    z = float(obs / sd) if sd > 0 else 0.0
    p_one = float(((bs <= 0).sum() + 1) / (nb + 1))
    return dict(obs=obs, ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], p_one_sided=p_one, sd=sd, z=z)


def evaluate_policy(df_oos, pred, y_r, y_s, p_static=None, nb=2000, seed=cv.SEED, n_trials=15):
    take = pred > 0.0
    skip_rate = float((~take).mean())
    delta_r = np.where(take, 0.0, -y_r)
    delta_s = np.where(take, 0.0, -y_s)

    b1 = block_bootstrap_delta(df_oos['date'].values, delta_r, nb=nb, block_days=1, seed=seed)
    b5 = block_bootstrap_delta(df_oos['date'].values, delta_r, nb=nb, block_days=5, seed=seed + 1)
    delta_s_mean = float(np.mean(delta_s))

    try:
        qbin = pd.qcut(pred, 5, labels=False, duplicates='drop')
        q_means = [float(y_r[qbin == k].mean()) for k in sorted(np.unique(qbin))]
        rho = float(spearmanr(np.arange(len(q_means)), q_means).statistic) if len(q_means) >= 3 else np.nan
        q5_q1 = float(q_means[-1] - q_means[0]) if len(q_means) >= 2 else np.nan
    except Exception:
        q_means, rho, q5_q1 = [], np.nan, np.nan

    dates = sorted(df_oos['date'].unique())
    mid_d = dates[len(dates) // 2]
    h1 = df_oos['date'].values < mid_d
    halves = [float(delta_r[h1].mean()), float(delta_r[~h1].mean())] if h1.any() and (~h1).any() else [np.nan, np.nan]

    act_mask = df_oos['is_active'].values.astype(bool)
    edge_mask = df_oos['is_edge_attributable'].values.astype(bool)
    delta_active = float(delta_r[act_mask].mean()) if act_mask.any() else np.nan
    delta_edge = float(delta_r[edge_mask].mean()) if edge_mask.any() else np.nan

    by_bc = {}
    tot_bc_n = 0
    tot_bc_sum = 0.0
    for bc, g in df_oos.assign(dr=delta_r).groupby('bet_class_coarse'):
        n_bc = int(len(g))
        d_bc = float(g['dr'].mean())
        by_bc[bc] = dict(n=n_bc, delta=d_bc)
        tot_bc_n += n_bc
        tot_bc_sum += n_bc * d_bc
    pooled_within_bc_delta = float(tot_bc_sum / tot_bc_n) if tot_bc_n > 0 else np.nan

    static_comp = {}
    if p_static is not None:
        take_st = p_static > 0.0
        delta_st = np.where(take_st, 0.0, -y_r)
        diff_fs = delta_r - delta_st
        boot_fs = block_bootstrap_delta(df_oos['date'].values, diff_fs, nb=nb, block_days=1, seed=seed + 2)
        static_comp['delta_static_zero'] = float(delta_st.mean())
        static_comp['delta_full_minus_static'] = float(diff_fs.mean())
        static_comp['boot_1d_diff'] = boot_fs
        static_comp['boot_5d_diff'] = block_bootstrap_delta(df_oos['date'].values, diff_fs, nb=nb, block_days=5, seed=seed + 3)   # reported, not gated (job 32)
        # Amendment A1 (Claude 2026-11-18, after the static_only harness: 19/50 false passes with a point-estimate gate 3):
        # the dominant class's own full-minus-static gain (VALUE_FADE ~82 percent of fires); the old class-n-weighted
        # "pooled within-bet_class delta" equals the overall delta by construction and tested nothing.
        vf = (df_oos['bet_class_coarse'].values == 'VALUE_FADE')
        static_comp['delta_full_minus_static_value_fade'] = float(diff_fs[vf].mean()) if vf.any() else np.nan
        n_skip = int((~take).sum())
        if 0 < n_skip < len(p_static):
            order = np.argsort(p_static, kind='mergesort')            # exact n_skip even with tied leaf scores (job 32)
            take_matched = np.ones(len(p_static), dtype=bool); take_matched[order[:n_skip]] = False
            delta_matched = np.where(take_matched, 0.0, -y_r)
            static_comp['delta_static_matched_n'] = float(delta_matched.mean())
            static_comp['delta_full_minus_matched'] = float(delta_r.mean() - delta_matched.mean())

    daily_delta = pd.Series(delta_r).groupby(df_oos['date'].values).sum().values
    dsr = deflated_sharpe_ratio(daily_delta, n_trials=int(n_trials))

    return dict(
        n_oos=int(len(df_oos)),
        n_days=int(len(dates)),
        skip_rate=skip_rate,
        delta_realistic=b1['obs'],
        boot_1d=b1,
        boot_5d=b5,
        delta_stress=delta_s_mean,
        quintile_means=q_means,
        quintile_spearman=rho,
        q5_minus_q1=q5_q1,
        halves=halves,
        delta_active=delta_active,
        delta_edge_attr=delta_edge,
        by_bet_class=by_bc,
        pooled_within_bc_delta=pooled_within_bc_delta,
        static_comp=static_comp,
        dsr=dsr,
    )


def pass_check(ev, checkpoint, max_drift=0.0):
    """Apply prereg section 7 checkpoint rules (25 = harm-only, 60 = primary full PASS)."""
    cp = int(checkpoint)
    if cp == 25:
        ci1_upper_lt_0 = bool(ev['boot_1d']['ci95'][1] < 0.0)
        skip_bad = bool(ev['skip_rate'] < 0.05 or ev['skip_rate'] > 0.70)
        drift_bad = bool(max_drift > 1.5)
        abort = ci1_upper_lt_0 or skip_bad or drift_bad
        return dict(
            checkpoint=25,
            status='ABORT' if abort else 'CONTINUE',
            abort=abort,
            passed=False,
            gates=dict(
                ci1_upper_lt_0=ci1_upper_lt_0,
                skip_outside_05_70=skip_bad,
                drift_gt_1_5=drift_bad,
            ),
        )
    if cp == 60:
        g1_ci = bool(ev['boot_1d']['ci95'][0] > 0.0 and ev['boot_5d']['ci95'][0] > 0.0)
        g2_stress = bool(np.isfinite(ev['delta_stress']) and ev['delta_stress'] > 0.0)
        # Amendment A1: gate 3 = 1-day block-bootstrap CI LOWER bound of (delta_full - delta_static) > 0, AND the
        # VALUE_FADE full-minus-static gain > 0 (point); was a point estimate (a coin flip when only static inputs carry signal).
        sc = ev.get('static_comp', {})
        ci_fs = (sc.get('boot_1d_diff') or {}).get('ci95', [np.nan, np.nan])
        dvf = sc.get('delta_full_minus_static_value_fade', np.nan)
        g3_static_and_bc = bool(np.isfinite(ci_fs[0]) and ci_fs[0] > 0.0 and np.isfinite(dvf) and dvf > 0.0)
        rho = ev.get('quintile_spearman', np.nan)
        q51 = ev.get('q5_minus_q1', np.nan)
        g4_quintiles = bool(np.isfinite(rho) and rho > 0.0 and np.isfinite(q51) and q51 > 0.0)
        halves = ev.get('halves', [np.nan, np.nan])
        da = ev.get('delta_active', np.nan)
        g5_halves_and_active = bool(
            len(halves) == 2 and np.isfinite(halves[0]) and np.isfinite(halves[1])
            and halves[0] > 0.0 and halves[1] > 0.0 and np.isfinite(da) and da >= 0.0
        )
        passed = g1_ci and g2_stress and g3_static_and_bc and g4_quintiles and g5_halves_and_active
        return dict(
            checkpoint=60,
            status='PASS' if passed else 'FAIL',
            passed=passed,
            gates=dict(
                g1_ci_1d_5d=g1_ci,
                g2_delta_stress=g2_stress,
                g3_full_gt_static_and_within_bc=g3_static_and_bc,
                g4_quintile_spearman_and_q5_q1=g4_quintiles,
                g5_both_halves_and_active=g5_halves_and_active,
            ),
        )
    raise ValueError(f'Unsupported checkpoint: {checkpoint}')


def run_placebos(df, ycol, wcol, real_diff_vs_static, min_days=40, step=10, embargo=1, n_col_draws=20, seed=cv.SEED):
    """Job 30 MUST 6 placebos."""
    rng = np.random.default_rng(seed)
    df_p1 = df.copy()
    bucket = (df_p1['dec_sec'] // 1800).astype(int)
    for (_, _), idx in df_p1.groupby(['bet_class_coarse', bucket]).groups.items():
        ix = list(idx)
        df_p1.loc[ix, ycol] = rng.permutation(df_p1.loc[ix, ycol].values)
    p_full_1, _ = expanding_wf(df_p1, FH3.FULL_COLS, ycol=ycol, wcol=wcol, min_days=min_days, step=step, embargo=embargo)
    oos1 = ~np.isnan(p_full_1)
    delta_p1 = float(np.where(p_full_1[oos1] > 0.0, 0.0, -df_p1[ycol].values[oos1]).mean())

    p_st, _ = expanding_wf(df, FH3.STATIC_COLS, ycol=ycol, wcol=wcol, min_days=min_days, step=step, embargo=embargo)
    oos = ~np.isnan(p_st)
    delta_st = float(np.where(p_st[oos] > 0.0, 0.0, -df[ycol].values[oos]).mean())
    diffs = []
    for _ in range(n_col_draws):
        df_p2 = df.copy()
        perm = rng.permutation(len(df_p2))
        for c in FH3.STATE_COLS:
            df_p2[c] = df_p2[c].values[perm]
        p_f2, _ = expanding_wf(df_p2, FH3.FULL_COLS, ycol=ycol, wcol=wcol, min_days=min_days, step=step, embargo=embargo)
        delta_f2 = float(np.where(p_f2[oos] > 0.0, 0.0, -df_p2[ycol].values[oos]).mean())
        diffs.append(delta_f2 - delta_st)

    null_mean = float(np.mean(diffs))
    null_sd = float(np.std(diffs, ddof=1)) if len(diffs) > 1 else 0.0
    z_vs_null = float((real_diff_vs_static - null_mean) / null_sd) if null_sd > 0 else np.nan
    return dict(
        label_perm_delta=delta_p1,
        col_perm_draws=len(diffs),
        col_perm_diff_mean=null_mean,
        col_perm_diff_sd=null_sd,
        real_minus_static=real_diff_vs_static,
        z_vs_col_null=z_vs_null,
    )


def make_synthetic(df, kind, rng, planted_scale=None):
    if kind in ('noise', 'noise0'):
        y_r = rng.normal(0.0, 50.0, len(df))
    elif kind == 'noise_neg':
        y_r = rng.normal(-3.0, 50.0, len(df))
    elif kind == 'static_only':
        x = df['g_target_over_F'].fillna(0.0).values
        sd = np.std(x)
        z = np.clip((x - np.mean(x)) / (sd if sd > 0 else 1.0), -3.0, 3.0)
        sign_bc = np.where(df['bet_class_coarse'].values == 'VALUE_FADE', 1.0, -1.0)
        y_r = 20.0 * z * sign_bc + rng.normal(-3.0, 50.0, len(df))
    elif kind in ('planted', 'planted_mde'):
        scale = planted_scale if planted_scale is not None else (25.0 if kind == 'planted' else 17.9)
        x = df['dir_f_imb30'].fillna(0.0).values
        sd = np.std(x)
        z = np.clip((x - np.mean(x)) / (sd if sd > 0 else 1.0), -3.0, 3.0)
        y_r = rng.normal(0.0, 50.0, len(df)) + float(scale) * z
    else:
        raise ValueError(f'Unknown synthetic mode: {kind}')
    return y_r, y_r - 4.0


def _file_sha256(rel_path):
    path = os.path.join(ROOT, rel_path)
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def _log_look(family, data_window, kind, tests, label):
    payload = {
        'family': family,
        'dataWindow': data_window,
        'kind': kind,
        'tests': int(tests),
        'label': label,
        'script': 'scripts/msm/eval_head3.py',
    }
    r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(payload)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(f'log_look failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def verify_freeze():
    if not os.path.exists(FROZEN_CFG_PATH) or not os.path.exists(FROZEN_PKL_PATH):
        raise SystemExit(f'Missing freeze artifacts: {FROZEN_CFG_PATH} / {FROZEN_PKL_PATH}')
    with open(FROZEN_CFG_PATH) as f:
        fz = json.load(f)
    for k, rel in fz.get('files', {}).items():
        sha = _file_sha256(rel)
        if sha != fz['sha256'][k]:
            raise SystemExit(f'Freeze SHA mismatch for {rel}: got {sha}, expected {fz["sha256"][k]}')
    return fz


def run_freeze(args):
    df = pd.read_parquet(args.features)
    FH3.assert_no_forbidden(df)
    FH3.assert_no_forbidden(df, FH3.FULL_COLS)
    d_min, d_max = str(df['date'].min()), str(df['date'].max())
    if d_max >= '2026-11-18':
        raise SystemExit(f'Refusing --freeze on dates >= 2026-11-18 (max={d_max})')

    look_id = _log_look('msm_head3_freeze_20261118', f'{d_min}..{d_max}', 'EXPLORE', 0, 'Head 3 DEV freeze fit (no outcome stats)')
    labs = pd.read_parquet(args.labels)
    m = df.merge(labs[['id', 'dollars_R']], on='id', how='inner')
    m['y_target'] = m['dollars_R']

    m_static = fit_h3_model_obj(m, FH3.STATIC_COLS, ycol='y_target', wcol='w')
    m_state = fit_h3_model_obj(m, FH3.STATE_COLS, ycol='y_target', wcol='w')
    m_full = fit_h3_model_obj(m, FH3.FULL_COLS, ycol='y_target', wcol='w')

    os.makedirs(OUT, exist_ok=True)
    bundle = dict(M_static=m_static, M_state=m_state, M_full=m_full)
    store.atomic_write(FROZEN_PKL_PATH, lambda t: pickle.dump(bundle, open(t, 'wb')))

    dev_stats = {}
    for c in FH3.FULL_COLS:
        vals = df[c].values.astype(float)
        dev_stats[c] = dict(mean=float(np.nanmean(vals)), std=float(np.nanstd(vals, ddof=1)))

    cfg = dict(
        frozen_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        look_id=look_id,
        train_date_range=[d_min, d_max],
        n_train=int(len(m)),
        n_days=int(m['date'].nunique()),
        n_hparam_sets=N_HPARAM_SETS,
        n_models_fitted=3,
        n_trials_dsr=N_HPARAM_SETS * 3,
        specs=dict(M_static=m_static.spec, M_state=m_state.spec, M_full=m_full.spec),
        cols=dict(M_static=FH3.STATIC_COLS, M_state=FH3.STATE_COLS, M_full=FH3.FULL_COLS),
        top10_features=m_full.top_features(10),
        dev_feature_stats=dev_stats,
        files=FREEZE_FILES,
        sha256={k: _file_sha256(rel) for k, rel in FREEZE_FILES.items()},
        prospective_from=prospective_from_now(),
    )
    store.atomic_write(FROZEN_CFG_PATH, lambda t: open(t, 'w').write(json.dumps(cfg, indent=2) + '\n'))
    print(f'Frozen M_static={m_static.spec}, M_state={m_state.spec}, M_full={m_full.spec} on n={len(m)} ({d_min}..{d_max}), look_id={look_id}')


def _upsert_parquet_by_date(path, new_df, date_val):
    if os.path.exists(path):
        old = pd.read_parquet(path)
        old = old[old['date'] != date_val]
        comb = pd.concat([old, new_df], ignore_index=True)
    else:
        comb = new_df.copy()
    sort_cols = [c for c in ('date', 'fired_at', 'dec_sec', 'id') if c in comb.columns]
    comb = comb.sort_values(sort_cols).reset_index(drop=True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    store.atomic_write(path, lambda t: comb.to_parquet(t, index=False))
    return comb


def run_score_day(args):
    day = args.score_day
    pf_from = '2026-11-18'
    if os.path.exists(FROZEN_CFG_PATH):
        pf_from = json.load(open(FROZEN_CFG_PATH)).get('prospective_from', pf_from)
    if day < pf_from and not args.dry_run:
        raise SystemExit(f'Refusing --score-day {day} < prospective_from {pf_from} without --dry-run')

    with tempfile.TemporaryDirectory() as tmpd:
        tmp_setups = os.path.join(tmpd, f'setups_{day}.parquet')
        tmp_feats = os.path.join(tmpd, f'feats_{day}.parquet')
        r1 = subprocess.run(
            ['node', os.path.join(HERE, 'extract_setups_h3.mjs'), '--from', day, '--to', day, '--out', tmp_setups],
            capture_output=True, text=True, cwd=ROOT,
        )
        if r1.returncode != 0:
            raise SystemExit(f'extract_setups_h3.mjs failed: {r1.stderr or r1.stdout}')

        setups_day = pd.read_parquet(tmp_setups)
        if len(setups_day) == 0:
            print(f'--score-day {day}: 0 clean RTH fires (dry_run={args.dry_run})')
            return

        r2 = subprocess.run(
            [sys.executable, '-W', 'ignore', os.path.join(HERE, 'features_head3.py'), '--setups', tmp_setups, '--out', tmp_feats],
            capture_output=True, text=True, cwd=ROOT,
        )
        if r2.returncode != 0:
            raise SystemExit(f'features_head3.py failed: {r2.stderr or r2.stdout}')

        feat_day = pd.read_parquet(tmp_feats)
        if len(feat_day) == 0:
            print(f'--score-day {day}: 0 feature rows after exclusions (dry_run={args.dry_run})')
            return

        FH3.assert_no_forbidden(feat_day)
        FH3.assert_no_forbidden(feat_day, FH3.FULL_COLS)
        feat_day = feat_day.merge(setups_day[['id', 'fired_at']], on='id', how='left')

        if os.path.exists(FROZEN_PKL_PATH) and os.path.exists(FROZEN_CFG_PATH):
            verify_freeze()
            with open(FROZEN_PKL_PATH, 'rb') as f:
                bundle = pickle.load(f)
            m_static, m_state, m_full = bundle['M_static'], bundle['M_state'], bundle['M_full']
        elif args.dry_run:
            # Outcome-blind dry-run smoke when DEV freeze has not been run yet
            dummy_y = np.zeros(len(feat_day))
            d_df = feat_day.copy()
            d_df['y_target'] = dummy_y
            m_static = H3FittedModel(FH3.STATIC_COLS, 'dry_run_zero', lin=cv.LinearFit(d_df[FH3.STATIC_COLS].values, dummy_y, d_df['w'].values, 'reg', 100.0))
            m_state = H3FittedModel(FH3.STATE_COLS, 'dry_run_zero', lin=cv.LinearFit(d_df[FH3.STATE_COLS].values, dummy_y, d_df['w'].values, 'reg', 100.0))
            m_full = H3FittedModel(FH3.FULL_COLS, 'dry_run_zero', lin=cv.LinearFit(d_df[FH3.FULL_COLS].values, dummy_y, d_df['w'].values, 'reg', 100.0))
            print('[dry-run] frozen_models.pkl absent; using outcome-blind zero-fit smoke models')
        else:
            raise SystemExit(f'Missing frozen models at {FROZEN_PKL_PATH}; run --freeze first')

        pred_full = m_full.predict(feat_day)
        pred_static = m_static.predict(feat_day)
        pred_state = m_state.predict(feat_day)

        ledger_day = pd.DataFrame({
            'id': feat_day['id'].astype(int),
            'date': feat_day['date'].astype(str),
            'fired_at': feat_day['fired_at'].astype(str),
            'bet_class_coarse': feat_day['bet_class_coarse'].astype(str),
            'is_active': feat_day['is_active'].astype(bool),
            'is_edge_attributable': feat_day['is_edge_attributable'].astype(bool),
            'pred_full': pred_full.astype(float),
            'pred_static': pred_static.astype(float),
            'pred_state': pred_state.astype(float),
            'take_full': (pred_full > 0.0).astype(bool),
            'take_static_zero': (pred_static > 0.0).astype(bool),
            'take_static_matched': np.full(len(feat_day), np.nan, dtype=float),
        })

        if args.dry_run:
            print(f'[dry-run] --score-day {day}: n={len(ledger_day)}, skip_rate_full={(~ledger_day["take_full"]).mean():.3f} (ledger NOT written)')
            return

        _upsert_parquet_by_date(LEDGER_PATH, ledger_day, day)
        _upsert_parquet_by_date(PROSP_FEAT_PATH, feat_day, day)
        print(f'--score-day {day}: appended {len(ledger_day)} fires -> {LEDGER_PATH}')


def run_blind_count():
    data = json.load(open(COUNTS_PATH)) if os.path.exists(COUNTS_PATH) else {}
    if not os.path.exists(LEDGER_PATH):
        data['msmHead3Forward'] = dict(
            sessions=0, fires=0, target=60, checkpoints=[25, 60], since='2026-11-18',
            skip_rate_full=None, skip_rate_static=None, score_sd_full=None, score_sd_static=None,
            daily_last_25=[], feature_drift_top10={},
            updated=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )
        store.atomic_write(COUNTS_PATH, lambda t: open(t, 'w').write(json.dumps(data, indent=1) + '\n'))
        print(f'--blind-count: 0 prospective fires -> {COUNTS_PATH}')
        return

    led = pd.read_parquet(LEDGER_PATH)
    dates = sorted(led['date'].unique())
    last25 = dates[-25:]

    mn = pd.read_parquet(MINUTES_PATH) if os.path.exists(MINUTES_PATH) else pd.DataFrame(columns=['date', 'sec', 'h', 'l'])
    mn_sub = mn[mn['date'].isin(last25)]

    daily = []
    for d in last25:
        g = led[led['date'] == d]
        md = mn_sub[mn_sub['date'] == d]
        md_rth = md[(md['sec'] >= store.RTH_OPEN_S) & (md['sec'] < store.RTH_CLOSE_S)]
        use_md = md_rth if len(md_rth) > 0 else md
        rng_pts = float(use_md['h'].max() - use_md['l'].min()) if len(use_md) > 0 else None
        daily.append(dict(
            date=d,
            fires=int(len(g)),
            skip_rate_full=float((~g['take_full'].astype(bool)).mean()),
            skip_rate_static=float((~g['take_static_zero'].astype(bool)).mean()),
            session_range_pts=rng_pts,
        ))

    drift = {}
    if os.path.exists(FROZEN_CFG_PATH) and os.path.exists(PROSP_FEAT_PATH):
        fz = json.load(open(FROZEN_CFG_PATH))
        pf = pd.read_parquet(PROSP_FEAT_PATH)
        dev_stats = fz.get('dev_feature_stats', {})
        for col in fz.get('top10_features', []):
            if col in pf.columns and col in dev_stats:
                d_mu = dev_stats[col]['mean']
                d_sd = dev_stats[col]['std']
                vals_c = pf[col].values.astype(float)
                if not np.any(np.isfinite(vals_c)):
                    continue   # job 32 SHOULD 1: never write NaN into the JSON counts file
                p_mu = float(np.nanmean(vals_c))
                sd_shift = float((p_mu - d_mu) / d_sd) if d_sd > 0 else 0.0
                drift[col] = dict(sd_shift=sd_shift, abs_sd_shift=abs(sd_shift))

    data['msmHead3Forward'] = dict(
        sessions=int(len(dates)),
        fires=int(len(led)),
        target=60,
        checkpoints=[25, 60],
        since=dates[0] if dates else '2026-11-18',
        skip_rate_full=float((~led['take_full'].astype(bool)).mean()),
        skip_rate_static=float((~led['take_static_zero'].astype(bool)).mean()),
        score_sd_full=float(np.std(led['pred_full'].values, ddof=1)) if len(led) > 1 else 0.0,
        score_sd_static=float(np.std(led['pred_static'].values, ddof=1)) if len(led) > 1 else 0.0,
        daily_last_25=daily,
        feature_drift_top10=drift,
        updated=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    )
    store.atomic_write(COUNTS_PATH, lambda t: open(t, 'w').write(json.dumps(data, indent=1) + '\n'))
    print(f'--blind-count: sessions={len(dates)}, fires={len(led)} -> {COUNTS_PATH}')


def _label_prospective_dates(target_dates, fire_ids):
    d_min, d_max = target_dates[0], target_dates[-1]
    with tempfile.TemporaryDirectory() as tmpd:
        tmp_setups = os.path.join(tmpd, 'prosp_setups.parquet')
        r = subprocess.run(
            ['node', os.path.join(HERE, 'extract_setups_h3.mjs'), '--from', d_min, '--to', d_max, '--out', tmp_setups],
            capture_output=True, text=True, cwd=ROOT,
        )
        if r.returncode != 0:
            raise SystemExit(f'extract_setups_h3.mjs failed: {r.stderr or r.stdout}')
        setups = pd.read_parquet(tmp_setups)
    setups = setups[setups['date'].isin(target_dates) & setups['id'].isin(fire_ids)].copy()

    rows = []
    for d, g in setups.groupby('date', sort=True):
        s = store.load_session(d, 'NQ')
        if s is None or len(s) == 0:
            raise SystemExit(f'Missing tick session for prospective date {d}')
        sec = s['sec'].values
        px = s['price'].values
        open18 = pd.Timestamp(d) - pd.Timedelta(hours=6)
        for r in g.itertuples():
            t_dec = LH3._session_sec(r.fired_at, open18)
            t_exp = LH3._session_sec(r.expires_at, open18)
            side = 1 if int(r.is_long) == 1 else -1
            rec = dict(id=int(r.id), date=d)
            for band, tag in ((LH3.REALISTIC, 'R'), (LH3.STRESS, 'S')):
                res = LH3.simulate_setup(
                    sec, px, t_dec, t_exp, side,
                    float(r.entry_zone_low), float(r.entry_zone_high),
                    float(r.stop_level), float(r.t1_level),
                    band, rth=True,
                )
                rec[f'dollars_{tag}'] = float(res['dollars'])
                rec[f'outcome_{tag}'] = res['outcome']
            rows.append(rec)
    return pd.DataFrame(rows)


def run_read(args):
    cp = int(args.read)
    fz = verify_freeze()
    if not os.path.exists(LEDGER_PATH) or not os.path.exists(PROSP_FEAT_PATH):
        raise SystemExit('Missing prospective_ledger.parquet or prospective_features.parquet')

    led = pd.read_parquet(LEDGER_PATH)
    all_dates = sorted(led['date'].unique())
    if len(all_dates) < cp:
        raise SystemExit(f'Need {cp} clean prospective sessions, only have {len(all_dates)}')
    pf_from = fz.get('prospective_from', '2026-11-18')
    all_dates = [d for d in all_dates if d >= pf_from]
    if len(all_dates) < cp:
        raise SystemExit(f'Need {cp} clean prospective sessions >= {pf_from}, only have {len(all_dates)}')
    target_dates = all_dates[:cp]
    d_min, d_max = target_dates[0], target_dates[-1]

    look_id = _log_look(
        'msm_head3_20261118',
        f'{d_min}..{d_max}',
        'FORWARD',
        1 if cp == 60 else 0,
        f'Head 3 prospective checkpoint N={cp}' + (' (harm-only)' if cp == 25 else ' (primary)'),
    )

    led_n = led[led['date'].isin(target_dates)].copy()
    labs_n = _label_prospective_dates(target_dates, set(led_n['id'].astype(int)))
    m = led_n.merge(labs_n, on=['id', 'date'], how='inner').sort_values(['date', 'fired_at', 'id']).reset_index(drop=True)

    pf = pd.read_parquet(PROSP_FEAT_PATH)
    pf_n = pf[pf['date'].isin(target_dates)]
    max_drift = 0.0
    dev_stats = fz.get('dev_feature_stats', {})
    for col in fz.get('top10_features', []):
        if col in pf_n.columns and col in dev_stats and dev_stats[col]['std'] > 0:
            p_mu = float(np.nanmean(pf_n[col].values.astype(float)))
            max_drift = max(max_drift, abs((p_mu - dev_stats[col]['mean']) / dev_stats[col]['std']))

    nb = args.nb if args.nb != 1000 else 10000
    n_trials = int(fz.get('n_trials_dsr', N_HPARAM_SETS * 3))
    ev_frozen = evaluate_policy(
        m, m['pred_full'].values, m['dollars_R'].values, m['dollars_S'].values,
        p_static=m['pred_static'].values, nb=nb, seed=args.seed, n_trials=n_trials,
    )
    gate_frozen = pass_check(ev_frozen, cp, max_drift=max_drift)

    # Secondary: monthly expanding refit on DEV + earlier prospective months (never the scored month)
    dev_f = pd.read_parquet(args.features)
    dev_l = pd.read_parquet(args.labels)[['id', 'dollars_R', 'dollars_S']]
    dev_m = dev_f.merge(dev_l, on='id', how='inner')
    prosp_m = pf_n.merge(labs_n[['id', 'dollars_R', 'dollars_S']], on='id', how='inner')
    common_cols = [c for c in dev_m.columns if c in prosp_m.columns]
    comb = pd.concat([dev_m[common_cols], prosp_m[common_cols]], ignore_index=True)
    comb['y_target'] = comb['dollars_R']

    p_sec_full = np.full(len(prosp_m), np.nan)
    p_sec_stat = np.full(len(prosp_m), np.nan)
    for mo in sorted(prosp_m['date'].str[:7].unique()):
        tr = comb['date'] < f'{mo}-01'
        te_p = prosp_m['date'].str[:7] == mo
        mf = fit_h3_model_obj(comb[tr], FH3.FULL_COLS, ycol='y_target', wcol='w')
        ms = fit_h3_model_obj(comb[tr], FH3.STATIC_COLS, ycol='y_target', wcol='w')
        p_sec_full[te_p.values] = mf.predict(prosp_m[te_p])
        p_sec_stat[te_p.values] = ms.predict(prosp_m[te_p])

    ev_sec = evaluate_policy(
        prosp_m, p_sec_full, prosp_m['dollars_R'].values, prosp_m['dollars_S'].values,
        p_static=p_sec_stat, nb=nb, seed=args.seed, n_trials=n_trials,
    )
    gate_sec = pass_check(ev_sec, cp, max_drift=max_drift)

    out = dict(
        checkpoint=cp,
        look_id=look_id,
        window=f'{d_min}..{d_max}',
        max_top10_drift_sd=max_drift,
        primary_frozen=dict(eval=ev_frozen, pass_check=gate_frozen),
        secondary_monthly_expanding=dict(eval=ev_sec, pass_check=gate_sec),
    )
    print(json.dumps(out, indent=2))


def run_synthetic(df, args):
    dates = sorted(df['date'].unique())
    if len(dates) < 65:
        raise SystemExit(f'Need >= 65 dates for 60/30 frozen-prospective split, got {len(dates)}')
    split_idx = min(60, len(dates) - 20)
    tr_dates = set(dates[:split_idx])
    te_dates = set(dates[split_idx:])
    tr_mask = df['date'].isin(tr_dates).values
    te_mask = df['date'].isin(te_dates).values
    tr_df = df[tr_mask].copy()
    te_df = df[te_mask].copy()

    mode = args.synthetic
    if mode in ('noise', 'noise0', 'noise_neg', 'static_only'):
        n_seeds = args.seeds if args.seeds is not None else 50
        rows = []
        for s_idx in range(n_seeds):
            seed_i = args.seed + s_idx
            rng = np.random.default_rng(seed_i)
            y_r, y_s = make_synthetic(df, mode, rng, planted_scale=args.planted_scale)
            tr_df['y_target'] = y_r[tr_mask]
            m_stat = fit_h3_model_obj(tr_df, FH3.STATIC_COLS, ycol='y_target', wcol='w')
            m_full = fit_h3_model_obj(tr_df, FH3.FULL_COLS, ycol='y_target', wcol='w')
            p_stat = m_stat.predict(te_df)
            p_full = m_full.predict(te_df)
            ev = evaluate_policy(te_df, p_full, y_r[te_mask], y_s[te_mask], p_static=p_stat, nb=args.nb, seed=seed_i, n_trials=N_HPARAM_SETS * 2)
            pc = pass_check(ev, 60)
            rows.append(dict(
                seed=seed_i,
                passed=pc['passed'],
                skip_rate=ev['skip_rate'],
                delta=ev['delta_realistic'],
                p_1d=ev['boot_1d']['p_one_sided'],
                z_1d=ev['boot_1d']['z'],
                z_fs_1d=ev['static_comp']['boot_1d_diff']['z'],
            ))
        rdf = pd.DataFrame(rows)
        n_pass = int(rdf['passed'].sum())
        rej = float((rdf['p_1d'] < 0.05).mean())
        sd_z = float(rdf['z_1d'].std(ddof=1)) if len(rdf) > 1 else np.nan
        sd_z_fs = float(rdf['z_fs_1d'].std(ddof=1)) if len(rdf) > 1 else np.nan
        mean_skip = float(rdf['skip_rate'].mean())
        print(f'=== SYNTHETIC {mode.upper()} HARNESS ({n_seeds} seeds, train={len(tr_dates)}d, test={len(te_dates)}d) ===')
        print(f'False full-PASS: {n_pass}/{n_seeds} (criterion <= 5/50) | raw 1-sided rej (p<0.05): {rej:.3f} | SD(z_1d)={sd_z:.3f} | SD(z_full_minus_static)={sd_z_fs:.3f} | mean_skip_rate={mean_skip:.3f}')
        return

    # planted / planted_mde
    rng = np.random.default_rng(args.seed)
    y_r, y_s = make_synthetic(df, mode, rng, planted_scale=args.planted_scale)
    tr_df['y_target'] = y_r[tr_mask]
    m_stat = fit_h3_model_obj(tr_df, FH3.STATIC_COLS, ycol='y_target', wcol='w')
    m_state = fit_h3_model_obj(tr_df, FH3.STATE_COLS, ycol='y_target', wcol='w')
    m_full = fit_h3_model_obj(tr_df, FH3.FULL_COLS, ycol='y_target', wcol='w')
    p_stat = m_stat.predict(te_df)
    p_state = m_state.predict(te_df)
    p_full = m_full.predict(te_df)
    ev_full = evaluate_policy(te_df, p_full, y_r[te_mask], y_s[te_mask], p_static=p_stat, nb=args.nb, seed=args.seed, n_trials=N_HPARAM_SETS * 3)
    ev_state = evaluate_policy(te_df, p_state, y_r[te_mask], y_s[te_mask], p_static=p_stat, nb=args.nb, seed=args.seed, n_trials=N_HPARAM_SETS * 3)
    pc = pass_check(ev_full, 60)
    print(f'=== SYNTHETIC {mode.upper()} HARNESS (train={len(tr_dates)}d, test={len(te_dates)}d, scale={args.planted_scale}) ===')
    print('specs:', dict(M_static=m_stat.spec, M_state=m_state.spec, M_full=m_full.spec))
    print('pass_check:', json.dumps(pc, indent=2))
    print('M_full:', json.dumps(ev_full, indent=2))
    print('M_state delta_realistic:', round(ev_state['delta_realistic'], 3), '1d CI:', [round(x, 3) for x in ev_state['boot_1d']['ci95']])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--features', default=os.path.join(OUT, 'features_head3_rth.parquet'))
    ap.add_argument('--labels', default=os.path.join(OUT, 'labels_head3_rth.parquet'))
    ap.add_argument('--freeze', action='store_true')
    ap.add_argument('--score-day', default=None)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--blind-count', action='store_true')
    ap.add_argument('--read', type=int, choices=[25, 60], default=None)
    ap.add_argument('--synthetic', choices=['noise', 'noise0', 'noise_neg', 'static_only', 'planted', 'planted_mde'])
    ap.add_argument('--planted-scale', type=float, default=None)
    ap.add_argument('--seeds', type=int, default=None)
    ap.add_argument('--seed', type=int, default=cv.SEED)
    ap.add_argument('--nb', type=int, default=1000)
    ap.add_argument('--mode', choices=['dev'], default=None)
    ap.add_argument('--confirm-dev', action='store_true')
    ap.add_argument('--run-placebos', action='store_true')   # accepted for the prereg's command line; DEV mode always runs both placebos
    args = ap.parse_args()

    if args.freeze:
        run_freeze(args)
        return
    if args.score_day:
        run_score_day(args)
        return
    if args.blind_count:
        run_blind_count()
        return
    if args.read is not None:
        run_read(args)
        return

    df = pd.read_parquet(args.features)
    FH3.assert_no_forbidden(df)
    FH3.assert_no_forbidden(df, FH3.FULL_COLS)

    if args.synthetic:
        run_synthetic(df, args)
        return

    if args.mode == 'dev':
        if not args.confirm_dev:
            raise SystemExit('Refusing to run on real DEV labels without --confirm-dev')
        d_min, d_max = str(df['date'].min()), str(df['date'].max())
        look_id = _log_look('msm_head3_dev_eval_20261118', f'{d_min}..{d_max}', 'EXPLORE', 1, 'Head 3 DEV walk-forward + placebos')
        labs = pd.read_parquet(args.labels)
        m = df.merge(labs[['id', 'dollars_R', 'dollars_S']], on='id', how='inner')
        m['y_target'] = m['dollars_R']
        p_static, _ = expanding_wf(m, FH3.STATIC_COLS, ycol='y_target', wcol='w')
        p_state, _ = expanding_wf(m, FH3.STATE_COLS, ycol='y_target', wcol='w')
        p_full, specs = expanding_wf(m, FH3.FULL_COLS, ycol='y_target', wcol='w')
        oos = ~np.isnan(p_full)
        ev_full = evaluate_policy(m[oos], p_full[oos], m['dollars_R'].values[oos], m['dollars_S'].values[oos], p_static=p_static[oos], nb=args.nb, seed=args.seed, n_trials=N_HPARAM_SETS * 3)
        ev_state = evaluate_policy(m[oos], p_state[oos], m['dollars_R'].values[oos], m['dollars_S'].values[oos], p_static=p_static[oos], nb=args.nb, seed=args.seed, n_trials=N_HPARAM_SETS * 3)
        m_oos = m[oos].reset_index(drop=True)
        act = m_oos['is_active'].values.astype(bool)
        u1_skip = m_oos['g_target_over_F'].values > 0.50
        full_skip = p_full[oos] <= 0.0
        yr_oos = m_oos['dollars_R'].values
        u1_overlap = dict(
            n_active=int(act.sum()), n_u1_skip=int((act & u1_skip).sum()),
            n_full_skip_active=int((act & full_skip).sum()), n_both_skip_active=int((act & u1_skip & full_skip).sum()),
            delta_u1_active=float(np.where(u1_skip[act], -yr_oos[act], 0.0).mean()) if act.any() else np.nan,
            delta_full_beyond_u1_active=float(np.where(full_skip[act] & ~u1_skip[act], -yr_oos[act], 0.0).mean()) if act.any() else np.nan,
        )
        placebos = run_placebos(m, 'y_target', 'w', ev_full['static_comp']['delta_full_minus_static'], seed=args.seed)
        diff_fs = ev_full['static_comp']['delta_full_minus_static']
        d1_thresh = placebos['col_perm_diff_mean'] + 2.0 * placebos['col_perm_diff_sd']
        d2_thresh = placebos['label_perm_delta'] - ev_full['static_comp']['delta_static_zero']
        # MDE at the 60-session read: two-sided 95 percent CI lower > 0 at 80 percent power -> (1.960 + 0.842) = 2.80 SE (job 32 MUST 3)
        sd_scale = float(np.sqrt(ev_full['n_days'] / 60.0) * 2.80)
        mde_fire = float(ev_full['boot_1d']['sd'] * sd_scale)
        dev_gate = dict(
            delta_full_minus_static=diff_fs,
            d1_null_mean_plus_2sd=d1_thresh, d1_passed=bool(diff_fs > d1_thresh),
            d2_label_perm_minus_static=d2_thresh, d2_passed=bool(diff_fs > d2_thresh),
            passed=bool(diff_fs > d1_thresh and diff_fs > d2_thresh),
            mde_60=dict(per_fire=mde_fire, per_skip=(mde_fire / ev_full['skip_rate']) if ev_full['skip_rate'] > 0 else None,
                        gate3_per_fire=float(ev_full['static_comp']['boot_1d_diff']['sd'] * sd_scale), mult=2.80, co025_bar_per_trade=17.9),
        )
        print(json.dumps(dict(look_id=look_id, full=ev_full, state=ev_state, specs=specs, u1_overlap=u1_overlap, placebos=placebos, dev_gate=dev_gate), indent=2, default=lambda o: None))
        return

    ap.print_help()


if __name__ == '__main__':
    main()
