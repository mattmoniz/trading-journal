#!/usr/bin/env python3
"""Outcome-blind DISCOVERY clustering & K selection for J125.

Prereg: docs/SITUATION_DISCOVERY_PREREG_20261126.md §3
Reads ONLY outcome-free minute_features.parquet, fits StandardScaler + clustering
(KMeans vs GMM_diag, K in 4..8) strictly on DISCOVERY minutes separately for RTH and GLX,
selects (method, K) strictly via outcome-blind stability (5-fold day-block ARI) + Silhouette,
and assigns frozen cluster labels to all DISCOVERY & CONFIRM minutes.
"""
import argparse
import json
import os
import pickle
import sys
from itertools import combinations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import build_minute_states as BMS  # noqa: E402

FEATURE_COLS = BMS.FEATURE_COLS
K_GRID = (4, 5, 6, 7, 8)
METHODS = ('KMeans', 'GMM_diag')
MIN_CLUSTER_SHARE = 0.03
N_DAY_FOLDS = 5
N_SIL_SUBSAMPLES = 5
SIL_SUBSAMPLE_N = 10000
SEED = 20261126


def _fit_predict_method(method, k, X_fit, X_pred=None, seed=SEED):
    if method == 'KMeans':
        m = KMeans(n_clusters=k, n_init=10, random_state=seed)
        labels_fit = m.fit_predict(X_fit)
        labels_pred = m.predict(X_pred) if X_pred is not None else labels_fit
        bic = None
    elif method == 'GMM_diag':
        m = GaussianMixture(
            n_components=k, covariance_type='diag', n_init=3, max_iter=200, random_state=seed
        )
        m.fit(X_fit)
        labels_fit = m.predict(X_fit)
        labels_pred = m.predict(X_pred) if X_pred is not None else labels_fit
        bic = float(m.bic(X_fit))
    else:
        raise ValueError(f'Unknown method: {method}')
    return m, labels_fit, labels_pred, bic


def _plain_words_description(centroid_orig, sess):
    """Turn a cluster's original-scale centroid dict into a concise plain-English phrase."""
    parts = []
    # Time of day
    tod_f = centroid_orig['tod_frac']
    if sess == 'RTH':
        m = 930 + tod_f * 389.0
        hm = (1080 + int(round(m))) % 1440
        hh, mm = hm // 60, hm % 60
        if m < 990:
            tod_txt = f'US open ({hh:02d}:{mm:02d})'
        elif m < 1080:
            tod_txt = f'late morning ({hh:02d}:{mm:02d})'
        elif m < 1200:
            tod_txt = f'midday ({hh:02d}:{mm:02d})'
        else:
            tod_txt = f'afternoon/close ({hh:02d}:{mm:02d})'
    else:
        m = tod_f * 929.0
        hm = (1080 + int(round(m))) % 1440
        hh, mm = hm // 60, hm % 60
        if m < 480:
            tod_txt = f'Asia ({hh:02d}:{mm:02d})'
        elif m < 840:
            tod_txt = f'Europe ({hh:02d}:{mm:02d})'
        else:
            tod_txt = f'pre-RTH ({hh:02d}:{mm:02d})'
    parts.append(tod_txt)

    # Bar speed (dur_z < 0 is fast)
    dz = centroid_orig['speed_dur_z']
    if dz <= -0.40:
        parts.append('fast bars')
    elif dz >= 0.40:
        parts.append('slow bars')
    else:
        parts.append('normal bar speed')

    # Accel (accel_3_z < 0 is speeding up)
    az = centroid_orig['accel_3_z']
    if az <= -0.30:
        parts.append('accelerating')
    elif az >= 0.30:
        parts.append('decelerating')

    # Velocity 30m
    vz = centroid_orig['velocity_30m_z']
    if vz >= 0.50:
        parts.append('high 30m velocity')
    elif vz <= -0.45:
        parts.append('low 30m velocity')

    # Participation
    pz = centroid_orig['volume_rel_z']
    if pz >= 0.45:
        parts.append('high participation')
    elif pz <= -0.45:
        parts.append('low participation')

    # Range so far
    rz = centroid_orig['range_so_far_z']
    if rz >= 0.45:
        parts.append('wide range so far')
    elif rz <= -0.45:
        parts.append('narrow range so far')

    # VIX1D/VIX
    vx = centroid_orig['vix1d_vix_pct_v2']
    if vx >= 0.65:
        parts.append('high 0DTE IV')
    elif vx <= 0.35:
        parts.append('low 0DTE IV')

    # ES/NQ 15s divergence
    ez = centroid_orig['es_nq_div15_z']
    if ez >= 0.45:
        parts.append('high ES/NQ 15s div')
    elif ez <= -0.40:
        parts.append('tight ES/NQ')

    return ', '.join(parts)


def select_and_fit_track(df_track, sess):
    """Run outcome-blind K & method selection on DISCOVERY minutes of one track, then fit & label all."""
    disc_mask = (df_track['split'] == 'DISCOVERY').values
    disc_df = df_track[disc_mask].copy().reset_index(drop=True)
    X_disc_raw = disc_df[FEATURE_COLS].values.astype(float)

    prep = Pipeline([
        ('imputer', SimpleImputer(strategy='median')),
        ('scaler', StandardScaler()),
    ])
    X_disc = prep.fit_transform(X_disc_raw)

    # 5 chronological day-blocks for leave-one-block-out stability
    disc_days = sorted(disc_df['eff_session_date'].unique())
    day_folds = np.array_split(np.array(disc_days), N_DAY_FOLDS)
    fold_masks = [~disc_df['eff_session_date'].isin(set(fb)).values for fb in day_folds]

    # Pre-sample 5 deterministic 10k indices for Silhouette scoring
    rng = np.random.default_rng(SEED)
    sil_indices = []
    n_disc = len(X_disc)
    sub_n = min(SIL_SUBSAMPLE_N, n_disc)
    for _ in range(N_SIL_SUBSAMPLES):
        sil_indices.append(rng.choice(n_disc, size=sub_n, replace=False))

    candidates = []
    for method in METHODS:
        for k in K_GRID:
            _, labels_full, _, bic = _fit_predict_method(method, k, X_disc, seed=SEED)
            counts = np.bincount(labels_full, minlength=k)
            min_share = float(counts.min() / len(labels_full))
            admissible = min_share >= MIN_CLUSTER_SHARE

            # 5-fold day-block stability ARI
            fold_preds = []
            for fm in fold_masks:
                _, _, lp, _ = _fit_predict_method(method, k, X_disc[fm], X_disc, seed=SEED)
                fold_preds.append(lp)
            aris = [
                adjusted_rand_score(fold_preds[i], fold_preds[j])
                for i, j in combinations(range(N_DAY_FOLDS), 2)
            ]
            mean_ari = float(np.mean(aris))
            min_ari = float(np.min(aris))

            # Silhouette on 5 subsamples
            sils = [
                float(silhouette_score(X_disc[idx], labels_full[idx]))
                for idx in sil_indices
            ]
            mean_sil = float(np.mean(sils))

            candidates.append({
                'sess': sess,
                'method': method,
                'k': int(k),
                'admissible': bool(admissible),
                'min_share': round(min_share, 4),
                'ari_mean': round(mean_ari, 4),
                'ari_min': round(min_ari, 4),
                'silhouette_mean': round(mean_sil, 4),
                'bic': round(bic, 1) if bic is not None else None,
            })

    adm = [c for c in candidates if c['admissible']]
    if not adm:
        raise RuntimeError(f'No admissible clustering candidate for {sess} with min_share >= {MIN_CLUSTER_SHARE}')

    aris_a = np.array([c['ari_mean'] for c in adm], dtype=float)
    sils_a = np.array([c['silhouette_mean'] for c in adm], dtype=float)
    ari_sd = float(np.std(aris_a, ddof=0)) or 1.0
    sil_sd = float(np.std(sils_a, ddof=0)) or 1.0
    ari_z = (aris_a - aris_a.mean()) / ari_sd
    sil_z = (sils_a - sils_a.mean()) / sil_sd
    for i, c in enumerate(adm):
        c['composite_score'] = round(float(0.5 * ari_z[i] + 0.5 * sil_z[i]), 4)

    # Sort descending by composite_score, then ari_mean, then smaller k
    winner = sorted(adm, key=lambda c: (-c['composite_score'], -c['ari_mean'], c['k']))[0]
    win_method, win_k = winner['method'], winner['k']

    # Refit winner on all DISCOVERY minutes and order cluster IDs deterministically by (tod_frac, speed_dur_z)
    model, disc_raw_labels, _, _ = _fit_predict_method(win_method, win_k, X_disc, seed=SEED)
    raw_means = []
    for cid in range(win_k):
        m_c = disc_raw_labels == cid
        raw_means.append((
            float(np.nanmean(disc_df.loc[m_c, 'tod_frac'].values)),
            float(np.nanmean(disc_df.loc[m_c, 'speed_dur_z'].values)),
            cid,
        ))
    raw_means.sort()
    remap = {old_cid: new_cid for new_cid, (_, _, old_cid) in enumerate(raw_means)}

    # Predict ALL rows (DISCOVERY + CONFIRM)
    X_all = prep.transform(df_track[FEATURE_COLS].values.astype(float))
    all_raw_labels = model.predict(X_all)
    all_cids = np.array([remap[int(c)] for c in all_raw_labels], dtype=np.int16)

    # Cluster profiles on DISCOVERY & CONFIRM
    profiles = []
    for new_cid in range(win_k):
        m_d = disc_mask & (all_cids == new_cid)
        m_c = (~disc_mask) & (all_cids == new_cid)
        cent_orig = {col: round(float(np.nanmean(df_track.loc[m_d, col].values)), 3) for col in FEATURE_COLS}
        cent_conf = {col: round(float(np.nanmean(df_track.loc[m_c, col].values)), 3) for col in FEATURE_COLS}
        label = f'{sess}_C{new_cid}'
        desc = _plain_words_description(cent_orig, sess)
        profiles.append({
            'cluster_id': int(new_cid),
            'cluster_label': label,
            'description': desc,
            'disc_n': int(m_d.sum()),
            'disc_share': round(float(m_d.sum() / disc_mask.sum()), 4),
            'conf_n': int(m_c.sum()),
            'conf_share': round(float(m_c.sum() / (~disc_mask).sum()), 4),
            'centroid_disc': cent_orig,
            'centroid_conf': cent_conf,
        })

    return {
        'sess': sess,
        'winner': winner,
        'candidates': candidates,
        'profiles': profiles,
        'prep': prep,
        'model': model,
        'remap': remap,
        'cluster_ids': all_cids,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--in-parquet', default=os.path.join(ROOT, 'scratch', 'situation_discovery', 'minute_features.parquet'))
    ap.add_argument('--out-dir', default=os.path.join(ROOT, 'scratch', 'situation_discovery'))
    args = ap.parse_args()

    df = pd.read_parquet(args.in_parquet)
    BMS.assert_no_sealed_or_future(df['eff_session_date'], label='minute_features')
    forbidden = [c for c in df.columns if any(w in c.lower() for w in ('range_15', 'range_60', 'persist', 'dollars', 'pnl', 'outcome'))]
    if forbidden:
        raise RuntimeError(f'Outcome columns leaked into cluster_discovery input: {forbidden}')

    print(f'Loaded {len(df)} outcome-free minute states across {df["eff_session_date"].nunique()} days.')

    rth_df = df[df['sess'] == 'RTH'].copy().reset_index(drop=True)
    glx_df = df[df['sess'] == 'GLX'].copy().reset_index(drop=True)

    print('Selecting (method, K) outcome-blind on DISCOVERY RTH...')
    res_rth = select_and_fit_track(rth_df, 'RTH')
    print(f"  RTH winner: {res_rth['winner']}")

    print('Selecting (method, K) outcome-blind on DISCOVERY GLX...')
    res_glx = select_and_fit_track(glx_df, 'GLX')
    print(f"  GLX winner: {res_glx['winner']}")

    rth_df['cluster_id'] = res_rth['cluster_ids']
    rth_df['cluster_label'] = [f'RTH_C{int(c)}' for c in res_rth['cluster_ids']]
    glx_df['cluster_id'] = res_glx['cluster_ids']
    glx_df['cluster_label'] = [f'GLX_C{int(c)}' for c in res_glx['cluster_ids']]

    out_df = pd.concat([rth_df, glx_df], ignore_index=True).sort_values(
        ['eff_session_date', 'sess_min'], kind='mergesort'
    ).reset_index(drop=True)

    os.makedirs(args.out_dir, exist_ok=True)
    pq_out = os.path.join(args.out_dir, 'minute_clusters.parquet')
    out_df.to_parquet(pq_out + '.tmp', index=False)
    os.replace(pq_out + '.tmp', pq_out)

    models_out = os.path.join(args.out_dir, 'cluster_models.pkl')
    with open(models_out + '.tmp', 'wb') as fh:
        pickle.dump({
            'feature_cols': FEATURE_COLS,
            'RTH': {k: res_rth[k] for k in ('winner', 'prep', 'model', 'remap', 'profiles')},
            'GLX': {k: res_glx[k] for k in ('winner', 'prep', 'model', 'remap', 'profiles')},
        }, fh)
    os.replace(models_out + '.tmp', models_out)

    summary = {
        'rth_winner': res_rth['winner'],
        'glx_winner': res_glx['winner'],
        'rth_candidates': res_rth['candidates'],
        'glx_candidates': res_glx['candidates'],
        'rth_profiles': res_rth['profiles'],
        'glx_profiles': res_glx['profiles'],
    }
    sum_out = os.path.join(args.out_dir, 'discovery_summary.json')
    with open(sum_out, 'w') as fh:
        json.dump(summary, fh, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
