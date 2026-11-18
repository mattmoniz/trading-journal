"""Frozen forward logger for the Head 2 Stage 2 H60_k3 M_full lead (no orders).

Modes:
  --freeze              Fit M_full for H60_k3 on ALL explore events (2023-03-07..2025-05-16),
                        log EXPLORE look first, save frozen_model.pkl + frozen_config.json.
  --warmup              Score every RTH CUSUM event from 2025-05-17..2026-11-17 (features only,
                        NO labels) to seed rolling P10/P90 threshold_state.json + warmup_scores.parquet.
  --day YYYY-MM-DD      Score one session (>= 2026-11-18, idempotent; or --dry-run on 2026-11-17),
                        apply rolling threshold state as of before that session, append to ledger.parquet.
  --label               For complete forward sessions (>= 2026-11-18), log FORWARD look first,
                        fill outcome columns on fired rows in ledger.parquet.
  --report              Write descriptive weekly roll-up to report.md + report.json.
"""
import argparse
import datetime
import gc
import hashlib
import json
import os
import pickle
import platform
import subprocess
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
import pyarrow as pa
import scipy
import sklearn

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv
import eval_head1 as E1
import eval_head2 as E2
import features as F
import features2 as F2
import features_h2 as FH
import labels_h2 as LH
import store

ROOT = store.ROOT
OUT_DIR = os.path.join(ROOT, 'scratch', 'msm', 'forward_h60')
OUT_DIR_SF = os.path.join(ROOT, 'scratch', 'msm', 'forward_h60_sf')
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
MODEL_PATH = os.path.join(OUT_DIR, 'frozen_model.pkl')
CONFIG_PATH = os.path.join(OUT_DIR, 'frozen_config.json')
WARMUP_FH2_PATH = os.path.join(OUT_DIR, 'features_h2_warmup.parquet')
WARMUP_SCORES_PATH = os.path.join(OUT_DIR, 'warmup_scores.parquet')
STATE_PATH = os.path.join(OUT_DIR, 'threshold_state.json')
LEDGER_PATH = os.path.join(OUT_DIR, 'ledger.parquet')
REPORT_MD_PATH = os.path.join(OUT_DIR, 'report.md')
REPORT_JSON_PATH = os.path.join(OUT_DIR, 'report.json')


def paths_for(model_mode='raw'):
    d = OUT_DIR_SF if model_mode == 'sf' else OUT_DIR
    fh2_name = 'features_h2_sf_warmup.parquet' if model_mode == 'sf' else 'features_h2_warmup.parquet'
    return {
        'out_dir': d,
        'model': os.path.join(d, 'frozen_model.pkl'),
        'config': os.path.join(d, 'frozen_config.json'),
        'warmup_fh2': os.path.join(d, fh2_name),
        'warmup_scores': os.path.join(d, 'warmup_scores.parquet'),
        'state': os.path.join(d, 'threshold_state.json'),
        'ledger': os.path.join(d, 'ledger.parquet'),
        'report_md': os.path.join(d, 'report.md'),
        'report_json': os.path.join(d, 'report.json'),
    }

EXPLORE_FROM = '2023-03-07'
EXPLORE_TO = '2025-05-16'
WARMUP_FROM = '2025-05-17'
WARMUP_TO = '2026-11-17'
FORWARD_FROM = '2026-11-18'

LOOKBACK_DATES = 60
MIN_DATES = 20

LABEL_COL_PREFIXES = ('d_', 'o_', 'mfe_', 'mae_')
LABEL_COLS_EXACT = {'dL', 'dS', 'sL', 'sS', 'D'}

LEDGER_COLUMNS = [
    'date', 'dec_sec', 'et_time', 'raw_score', 'norm_score',
    'p10', 'p90', 'fired', 'side', 'entry_ref_price',
    'usd_realistic', 'usd_stress', 'outcome_realistic', 'outcome_stress',
    'mfe_u', 'mae_u', 'labeled_at',
]
SF_BOTH_LABEL_COLS = [
    'd_R60_3L', 'd_R60_3S', 'd_S60_3L', 'd_S60_3S',
    'o_R60_3L', 'o_R60_3S', 'o_S60_3L', 'o_S60_3S',
    'mfe_60L', 'mae_60L', 'mfe_60S', 'mae_60S',
]
LEDGER_COLUMNS_SF = (
    ['date', 'dec_sec', 'kind', 'sigma', 'et_time', 'raw_score', 'norm_score', 'mom_raw_score', 'mom_norm_score',
     'p10', 'p90', 'fired', 'side', 'entry_ref_price']
    + SF_BOTH_LABEL_COLS
    + ['usd_realistic', 'usd_stress', 'outcome_realistic', 'outcome_stress', 'mfe_u', 'mae_u', 'labeled_at']
)


def assert_no_label_cols(df, context=''):
    """Sample-hygiene guard: assert no label/outcome columns exist in df."""
    bad = [
        c for c in df.columns
        if c.startswith(LABEL_COL_PREFIXES) or c in LABEL_COLS_EXACT
    ]
    if bad:
        raise AssertionError(f'Label columns found in {context}: {bad}')


def dec_sec_to_et(dec_sec):
    """Convert session seconds (since 18:00 ET prior day) to HH:MM:SS ET."""
    sec_et = (int(round(float(dec_sec))) - 21600) % 86400
    hh, rem = divmod(sec_et, 3600)
    mm, ss = divmod(rem, 60)
    return f'{hh:02d}:{mm:02d}:{ss:02d}'


def log_look(family, data_window, kind, tests, label):
    """Log a look through the canonical scripts/msm/log_look.mjs bridge."""
    payload = {
        'family': family,
        'dataWindow': data_window,
        'kind': kind,
        'tests': tests,
        'label': label,
        'script': 'scripts/msm/forward_h60.py',
    }
    res = subprocess.run(
        ['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(payload)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if res.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {res.stderr.strip()}')
    return json.loads(res.stdout.strip().splitlines()[-1])['id']


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def git_commit_hash():
    res = subprocess.run(
        ['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, cwd=ROOT
    )
    return res.stdout.strip() if res.returncode == 0 else 'unknown'


def compute_rolling_threshold(history, lookback=LOOKBACK_DATES, min_dates=MIN_DATES):
    """Compute (P10, P90) from the last `lookback` date entries in `history`."""
    if len(history) < lookback:
        return float('nan'), float('nan')
    win = history[-lookback:]
    arrays = []
    nonempty = 0
    for entry in win:
        arr = np.asarray(entry['scores'], dtype=float)
        arr = arr[np.isfinite(arr)]
        if len(arr) > 0:
            nonempty += 1
            arrays.append(arr)
    if nonempty < min_dates:
        return float('nan'), float('nan')
    h = np.concatenate(arrays)
    return float(np.percentile(h, 10)), float(np.percentile(h, 90))


def apply_fire_rule(norm_scores, p10, p90):
    """Apply Stage 2 fire rule (eval_head2.py:118-120) given scalar p10, p90."""
    s = np.asarray(norm_scores, dtype=float)
    if not (np.isfinite(p10) and np.isfinite(p90)):
        return np.zeros(len(s), dtype=int)
    side = np.where(s >= p90, 1, np.where(s <= p10, -1, 0))
    side[~np.isfinite(s)] = 0
    return side.astype(int)


def load_frozen(model_mode='raw'):
    p = paths_for(model_mode)
    with open(p['model'], 'rb') as f:
        bundle = pickle.load(f)
    with open(p['config'], 'r') as f:
        cfg = json.load(f)
    return bundle, cfg


def score_events(bundle, df):
    """Return (raw_antisym_score, norm_score) for DataFrame df."""
    model = bundle['model']
    scale = float(bundle['scale'])
    raw = E2.antisym(model.predict, df)
    norm = raw / scale
    return raw, norm


def score_mom(bundle, df):
    """Return (mom_raw_score, mom_norm_score) if mom_model is in bundle, else (NaN, NaN)."""
    if 'mom_model' not in bundle or bundle['mom_model'] is None:
        n = len(df)
        return np.full(n, np.nan), np.full(n, np.nan)
    raw = E2.antisym(bundle['mom_model'].predict, df)
    return raw, raw / float(bundle['mom_scale'])


def fit_explore_h60_k3(log_ledger=True, model_mode='raw'):
    """Fit M_full (or M_full_sf + M_mom for model_mode='sf') for H60_k3 on all explore CUSUM events (2023-03-07..2025-05-16)."""
    E2.check_mirror_map()
    p = paths_for(model_mode)
    os.makedirs(p['out_dir'], exist_ok=True)
    look_id = None
    if log_ledger:
        fam = 'msm_h60_scalefree_freeze_20261117' if model_mode == 'sf' else 'msm_h60_forward_freeze_20261117'
        lbl = (
            'Fit frozen scale-free H60_k3 M_full_sf + M_mom on all explore events (no statistic computed)'
            if model_mode == 'sf'
            else 'Fit frozen forward H60_k3 M_full model on all explore events (no statistic computed)'
        )
        look_id = log_look(
            family=fam,
            data_window=f'explore {EXPLORE_FROM}..{EXPLORE_TO} (msm tick store), RTH CUSUM events',
            kind='EXPLORE',
            tests=0,
            label=lbl,
        )

    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet'))
    ev = ev[(ev.date >= EXPLORE_FROM) & (ev.date <= EXPLORE_TO)]
    bad, unsafe, roll, thin = E1.exclusions(mn)
    ev = ev[~ev.date.isin(bad | unsafe | roll | thin)]

    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet'))
    f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
    fh_name = 'features_h2_sf_rth.parquet' if model_mode == 'sf' else 'features_h2_rth.parquet'
    fh = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'head2', fh_name))
    df0 = (
        ev[['date', 'dec_sec', 'kind']]
        .merge(f1, on=['date', 'dec_sec', 'kind'])
        .merge(f2, on=['date', 'dec_sec'])
        .merge(fh, on=['date', 'dec_sec'])
    )
    if model_mode == 'sf':
        f2sf = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_sf_rth.parquet'))
        df0 = df0.merge(f2sf, on=['date', 'dec_sec'])
        del f2sf
    assert not df0.duplicated(['date', 'dec_sec', 'kind']).any(), 'duplicate events after feature merge'
    del mn, ev, f1, f2, fh
    gc.collect()

    lab = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'head2', 'labels_h2_rth.parquet'))
    lab = lab[(lab.date >= EXPLORE_FROM) & (lab.date <= EXPLORE_TO)]
    df0 = df0.merge(lab, on=['date', 'dec_sec', 'kind'])
    assert not df0.duplicated(['date', 'dec_sec', 'kind']).any(), 'duplicate events after label merge'
    del lab
    gc.collect()

    X = df0[df0.kind == 'CUSUM'].sort_values(['date', 'dec_sec']).reset_index(drop=True)
    del df0
    gc.collect()
    X['dL'], X['dS'] = X['d_R60_3L'], X['d_R60_3S']
    X = X.dropna(subset=['dL', 'dS']).reset_index(drop=True)
    X['D'] = X.dL - X.dS
    X['w'] = cv.uniqueness(X, 60)

    TA = E2.augment(X)
    hs_keys = E2.HS_U_KEYS if model_mode == 'sf' else E2.HS_KEYS
    kde_pool = E2.KDE_SF if model_mode == 'sf' else E2.KDE
    base_flow = E2.FLOW_ES_SF if model_mode == 'sf' else E2.FLOW_ES
    best = None
    losses_by_h = {}
    for h in hs_keys:
        cols = base_flow + E2.kde_cols(h, kde_pool)
        m = cv.FittedModel(TA, E2.MOM, cols, 'D', 'w', 'reg')
        best_loss = min(m.inner.values())
        losses_by_h[h] = {k: float(v) for k, v in m.inner.items()}
        if best is None or best_loss < best[0]:
            best = (best_loss, h, m, cols)

    _, best_h, best_model, best_cols = best
    sc = E2.inner_oof_scale(best_model, TA, best_cols)
    mom_model = mom_sc = None
    if model_mode == 'sf':
        mom_model = cv.FittedModel(TA, E2.MOM, E2.MOM, 'D', 'w', 'reg')
        mom_sc = E2.inner_oof_scale(mom_model, TA, E2.MOM)
    return {
        'look_id': look_id,
        'model': best_model,
        'h': best_h,
        'scale': float(sc),
        'cols': list(best_cols),
        'mom_model': mom_model,
        'mom_scale': float(mom_sc) if mom_sc is not None else None,
        'losses_by_h': losses_by_h,
        'n_events': int(len(X)),
        'n_dates': int(X.date.nunique()),
        'date_min': str(X.date.min()),
        'date_max': str(X.date.max()),
    }


def cmd_freeze(model_mode='raw'):
    p = paths_for(model_mode)
    res = fit_explore_h60_k3(log_ledger=True, model_mode=model_mode)
    bundle = {
        'model': res['model'],
        'h': res['h'],
        'scale': res['scale'],
        'cols': res['cols'],
        'mom_cols': list(E2.MOM),
        'model_mode': model_mode,
    }
    if model_mode == 'sf':
        bundle['mom_model'] = res['mom_model']
        bundle['mom_scale'] = res['mom_scale']
    store.atomic_write(p['model'], lambda fpath: pickle.dump(bundle, open(fpath, 'wb')))

    cfg = {
        'frozen_at': datetime.datetime.now().isoformat(timespec='seconds'),
        'look_id': res['look_id'],
        'cell': 'H60_k3',
        'model_mode': model_mode,
        'model_name': 'M_full_sf' if model_mode == 'sf' else 'M_full',
        'model_class': res['model'].cls,
        'h': res['h'],
        'scale': res['scale'],
        'mom_model_class': res['mom_model'].cls if res.get('mom_model') else None,
        'mom_scale': res.get('mom_scale'),
        'inner_losses_by_h': res['losses_by_h'],
        'feature_list': res['cols'],
        'mom_cols': list(E2.MOM),
        'training_date_range': [res['date_min'], res['date_max']],
        'training_events': res['n_events'],
        'training_dates': res['n_dates'],
        'git_commit': git_commit_hash(),
        'sha256': {
            'eval_head2.py': file_sha256(os.path.join(HERE, 'eval_head2.py')),
            'cv.py': file_sha256(os.path.join(HERE, 'cv.py')),
            'features2.py': file_sha256(os.path.join(HERE, 'features2.py')),
            'features_h2.py': file_sha256(os.path.join(HERE, 'features_h2.py')),
            'labels_h2.py': file_sha256(os.path.join(HERE, 'labels_h2.py')),
        },
        'package_versions': {
            'python': platform.python_version(),
            'numpy': np.__version__,
            'pandas': pd.__version__,
            'lightgbm': lgb.__version__,
            'scikit-learn': sklearn.__version__,
            'scipy': scipy.__version__,
            'pyarrow': pa.__version__,
        },
        'fire_rule': {
            'score_formula': '0.5 * (f(x) - f(mirror(x))) / inner_oof_scale',
            'score_citations': ['scripts/msm/eval_head2.py:56-58', 'scripts/msm/eval_head2.py:92-93'],
            'thresholds': (
                'Per date d, (P10, P90) = np.percentile(h, [10, 90]) over all finite normalized '
                'CUSUM scores from the previous lookback=60 dates in the evaluated date sequence, '
                'provided >= min_dates=20 of those 60 dates have >= 1 finite score; otherwise (NaN, NaN).'
            ),
            'thresholds_citation': 'scripts/msm/eval_head2.py:106-115',
            'fire_condition': (
                'CUSUM events only: side = +1 if norm_score >= P90, -1 if norm_score <= P10, '
                '0 otherwise (and 0 whenever P10/P90 is NaN). Fires are events with side != 0.'
            ),
            'fire_condition_citation': 'scripts/msm/eval_head2.py:118-120',
            's1_weighting': (
                'x1 = side * (dL - dS) / 2 weighted by w = cv.uniqueness(D, 60), where w is the '
                'per-date mean inverse concurrency across [dec_min, dec_min + 60).'
            ),
            's1_weighting_citations': ['scripts/msm/eval_head2.py:148-154', 'scripts/msm/cv.py:191-197'],
        },
    }
    store.atomic_write(p['config'], lambda fpath: json.dump(cfg, open(fpath, 'w'), indent=2))
    print(
        f"FROZEN ({model_mode}): class={cfg['model_class']} h={cfg['h']} scale={cfg['scale']:.6f} "
        f"events={cfg['training_events']} dates={cfg['training_dates']} look={cfg['look_id']}"
    )


def _merge_step2_sf_live(df, tag='_live'):
    """Ensure f_kyle30_sf and f_kyle120_sf are present on df (from sidecar parquet if available, else computed from NQ_minutes)."""
    if 'f_kyle30_sf' in df.columns and 'f_kyle120_sf' in df.columns and not df['f_kyle30_sf'].isna().all():
        return df
    sf_path = os.path.join(ROOT, 'scratch', 'msm', 'features', f'step2_sf_rth{tag}.parquet')
    if os.path.exists(sf_path):
        f2sf = pd.read_parquet(sf_path)
        m = df.drop(columns=[c for c in ('f_kyle30_sf', 'f_kyle120_sf') if c in df.columns]).merge(f2sf, on=['date', 'dec_sec'], how='left')
        if not m['f_kyle30_sf'].isna().all():
            return m
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    dt = F2.daily_table(mn)
    dv20 = dt['rth_v'].shift(1).rolling(20, min_periods=20).mean()
    m = df.copy()
    U = m['close'].astype(float) * m['sigma'].astype(float) * np.sqrt(60)
    mult = (m['date'].map(dv20).astype(float) / 390.0) / 100.0 / U.where(U > 0)
    m['f_kyle30_sf'] = m['f_kyle30'].astype(float) * mult
    m['f_kyle120_sf'] = m['f_kyle120'].astype(float) * mult
    return m


def cmd_warmup(workers=2, model_mode='raw'):
    p = paths_for(model_mode)
    os.makedirs(p['out_dir'], exist_ok=True)
    bundle, _ = load_frozen(model_mode=model_mode)

    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth_live.parquet'))
    ev = ev[(ev.date >= WARMUP_FROM) & (ev.date <= WARMUP_TO) & (ev.kind == 'CUSUM')].copy()
    bad, unsafe, roll, thin = E1.exclusions(mn)
    ev = ev[~ev.date.isin(bad | unsafe | roll | thin)].sort_values(['date', 'dec_sec']).reset_index(drop=True)
    del mn
    gc.collect()

    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth_live.parquet'))
    f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth_live.parquet'))
    f1 = f1[(f1.date >= WARMUP_FROM) & (f1.date <= WARMUP_TO)]
    f2 = f2[(f2.date >= WARMUP_FROM) & (f2.date <= WARMUP_TO)]

    fh_path = p['warmup_fh2']
    if os.path.exists(fh_path):
        fh = pd.read_parquet(fh_path)
        if len(fh) != len(ev) or set(fh.date) != set(ev.date):
            fh = FH.build(ev, workers=workers, only_u=(model_mode == 'sf'))
            store.atomic_write(fh_path, lambda fpath: fh.to_parquet(fpath))
    else:
        fh = FH.build(ev, workers=workers, only_u=(model_mode == 'sf'))
        store.atomic_write(fh_path, lambda fpath: fh.to_parquet(fpath))

    df = (
        ev[['date', 'dec_sec', 'kind', 'close']]
        .merge(f1, on=['date', 'dec_sec', 'kind'])
        .merge(f2, on=['date', 'dec_sec'])
        .merge(fh, on=['date', 'dec_sec'])
        .sort_values(['date', 'dec_sec'])
        .reset_index(drop=True)
    )
    if model_mode == 'sf':
        df = _merge_step2_sf_live(df, tag='_live')
    assert not df.duplicated(['date', 'dec_sec']).any(), 'duplicate warmup events'
    assert_no_label_cols(df, 'warmup')
    del f1, f2, fh
    gc.collect()

    raw, norm = score_events(bundle, df)
    mom_raw, mom_norm = score_mom(bundle, df)
    th = E2.thresholds(df, norm, lookback=LOOKBACK_DATES, min_dates=MIN_DATES)
    side = E2.fires(df, norm, th)

    out_dict = {
        'date': df.date.values,
        'dec_sec': df.dec_sec.astype(float).values,
        'et_time': [dec_sec_to_et(t) for t in df.dec_sec.values],
        'raw_score': raw,
        'norm_score': norm,
        'p10': [th[d][0] for d in df.date.values],
        'p90': [th[d][1] for d in df.date.values],
        'fired': side != 0,
        'side': side.astype(int),
        'entry_ref_price': df.close.astype(float).values,
    }
    if model_mode == 'sf':
        out_dict['mom_raw_score'] = mom_raw
        out_dict['mom_norm_score'] = mom_norm
    out = pd.DataFrame(out_dict)
    store.atomic_write(p['warmup_scores'], lambda fpath: out.to_parquet(fpath))

    dates_sorted = sorted(out.date.unique())
    history = []
    for d in dates_sorted[-LOOKBACK_DATES:]:
        vals = out.loc[out.date == d, 'norm_score'].values
        vals = vals[np.isfinite(vals)]
        history.append({'date': str(d), 'scores': [float(v) for v in vals]})

    state = {
        'lookback': LOOKBACK_DATES,
        'min_dates': MIN_DATES,
        'last_date': str(dates_sorted[-1]) if dates_sorted else None,
        'history': history,
    }
    store.atomic_write(p['state'], lambda fpath: json.dump(state, open(fpath, 'w'), indent=2))

    eval_mask = np.isfinite(out.p10.values)
    n_eval = int(eval_mask.sum())
    n_fires = int(out.loc[eval_mask, 'fired'].sum())
    rate = (n_fires / n_eval) if n_eval else float('nan')
    print(
        f'WARMUP ({model_mode}): dates={len(dates_sorted)} events={len(out)} '
        f'eval_events={n_eval} fires={n_fires} fire_rate={rate:.4f}'
    )
    if model_mode == 'sf' and n_eval > 0:
        from scipy.stats import spearmanr
        ev_df = out.loc[eval_mask].copy()
        ev_df['mo'] = ev_df['date'].str[:7]
        mo_stats = ev_df.groupby('mo').agg(
            sd=('norm_score', lambda s: float(np.nanstd(s))),
            fr=('fired', 'mean'),
        )
        med_sd = float(mo_stats['sd'].median())
        n_ok_fr = int(((mo_stats['fr'] >= 0.10) & (mo_stats['fr'] <= 0.32)).sum())
        rho_r120 = float(spearmanr(df['p_r120'].values, norm, nan_policy='omit')[0])
        rho_pdc = float(spearmanr(df['s_pdc'].values, norm, nan_policy='omit')[0])
        print(
            f'WARMUP_GATE_B_DIAG: months={len(mo_stats)} median_monthly_sd={med_sd:.3f} '
            f'fire_rate_in_0.10_0.32={n_ok_fr}/{len(mo_stats)} '
            f'spearman(p_r120)={rho_r120:+.3f} spearman(s_pdc)={rho_pdc:+.3f}'
        )


def build_day_inputs(date_str, events_path=None, tag='_live', from_scratch=False, model_mode='raw'):
    """Build or load one session's events + Head1/Step2/Head2 features (NO labels).
    For model_mode='sf', includes both CUSUM and RANDOM events; for 'raw', CUSUM only."""
    if events_path is None:
        events_path = os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_rth{tag}.parquet')
    ev_all = pd.read_parquet(events_path)
    if model_mode == 'sf':
        ev = ev_all[ev_all.date == date_str].sort_values(['kind', 'dec_sec']).reset_index(drop=True)
    else:
        ev = ev_all[(ev_all.date == date_str) & (ev_all.kind == 'CUSUM')].sort_values('dec_sec').reset_index(drop=True)
    if len(ev) == 0:
        return ev

    if from_scratch:
        mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
        mn_sub = mn[mn.date <= date_str]
        f1 = F.build(ev, mn_sub)
        f2 = F2.build_step2(ev=ev, workers=1, era_to=date_str, mn_df=mn_sub)
        del mn, mn_sub
    else:
        f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', f'head1_rth{tag}.parquet'))
        f1 = f1[f1.date == date_str] if model_mode == 'sf' else f1[(f1.date == date_str) & (f1.kind == 'CUSUM')]
        f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', f'step2_rth{tag}.parquet'))
        f2 = f2[f2.date == date_str]
        if len(f1) == 0 or len(f2) == 0:
            mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
            mn_sub = mn[mn.date <= date_str]
            if len(f1) == 0:
                f1 = F.build(ev, mn_sub)
            if len(f2) == 0:
                f2 = F2.build_step2(ev=ev, workers=1, era_to=date_str, mn_df=mn_sub)
            del mn, mn_sub

    fh = FH.build(ev, workers=1, only_u=(model_mode == 'sf'))
    df = (
        ev[['date', 'dec_sec', 'kind', 'close', 'sigma']]
        .merge(f1, on=['date', 'dec_sec', 'kind'])
        .merge(f2, on=['date', 'dec_sec'])
        .merge(fh, on=['date', 'dec_sec'])
        .sort_values(['kind', 'dec_sec'])
        .reset_index(drop=True)
    )
    if model_mode == 'sf':
        df = _merge_step2_sf_live(df, tag=tag)
    assert_no_label_cols(df, f'build_day_inputs({date_str})')
    return df


def cmd_day(date_str, dry_run=False, model_mode='raw'):
    if not dry_run and date_str < FORWARD_FROM:
        raise ValueError(f'--day without --dry-run requires date >= {FORWARD_FROM}, got {date_str}')

    p = paths_for(model_mode)
    if not dry_run and os.path.exists(p['ledger']):
        existing = pd.read_parquet(p['ledger'])
        if (existing.date == date_str).any():
            print(f'DAY {date_str}: already in ledger, skipping (idempotent)')
            return

    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    bad, unsafe, roll, thin = E1.exclusions(mn)
    del mn
    if date_str in (bad | unsafe | roll | thin):
        reasons = [k for k, s in (('bad', bad), ('unsafe', unsafe), ('roll', roll), ('thin', thin)) if date_str in s]
        print(f'DAY {date_str}: excluded ({",".join(reasons)}), skipping')
        return

    bundle, _ = load_frozen(model_mode=model_mode)
    with open(p['state'], 'r') as f:
        state = json.load(f)

    history = list(state['history'])
    if dry_run and state.get('last_date') == date_str and os.path.exists(p['warmup_scores']):
        ws = pd.read_parquet(p['warmup_scores'])
        ws = ws[ws.date < date_str]
        history = []
        for d in sorted(ws.date.unique())[-LOOKBACK_DATES:]:
            vals = ws.loc[ws.date == d, 'norm_score'].values
            vals = vals[np.isfinite(vals)]
            history.append({'date': str(d), 'scores': [float(v) for v in vals]})
    elif not dry_run and state.get('last_date') and date_str <= state['last_date']:
        raise ValueError(f'date {date_str} <= threshold_state last_date {state["last_date"]}')

    df = build_day_inputs(date_str, tag='_live', from_scratch=False, model_mode=model_mode)
    if len(df) == 0:
        print(f'DAY {date_str}: 0 events found, skipping')
        return

    p10, p90 = compute_rolling_threshold(history, state['lookback'], state['min_dates'])
    raw, norm = score_events(bundle, df)
    mom_raw, mom_norm = score_mom(bundle, df)
    is_cusum = (df.kind.values == 'CUSUM') if 'kind' in df.columns else np.ones(len(df), dtype=bool)
    side = np.where(is_cusum, apply_fire_rule(norm, p10, p90), 0).astype(int)

    row_dict = {
        'date': df.date.values,
        'dec_sec': df.dec_sec.astype(float).values,
        'et_time': [dec_sec_to_et(t) for t in df.dec_sec.values],
        'raw_score': raw,
        'norm_score': norm,
        'p10': np.full(len(df), p10, dtype=float),
        'p90': np.full(len(df), p90, dtype=float),
        'fired': side != 0,
        'side': side,
        'entry_ref_price': df.close.astype(float).values,
        'usd_realistic': np.full(len(df), np.nan, dtype=float),
        'usd_stress': np.full(len(df), np.nan, dtype=float),
        'outcome_realistic': np.full(len(df), np.nan, dtype=float),
        'outcome_stress': np.full(len(df), np.nan, dtype=float),
        'mfe_u': np.full(len(df), np.nan, dtype=float),
        'mae_u': np.full(len(df), np.nan, dtype=float),
        'labeled_at': pd.Series([None] * len(df), dtype=object),
    }
    if model_mode == 'sf':
        row_dict['kind'] = df.kind.values
        row_dict['sigma'] = df.sigma.astype(float).values
        row_dict['mom_raw_score'] = mom_raw
        row_dict['mom_norm_score'] = mom_norm
        for col in SF_BOTH_LABEL_COLS:
            row_dict[col] = np.full(len(df), np.nan, dtype=float)
        new_rows = pd.DataFrame(row_dict)[LEDGER_COLUMNS_SF]
    else:
        new_rows = pd.DataFrame(row_dict)[LEDGER_COLUMNS]

    n_fires = int((side != 0).sum())
    n_long = int((side > 0).sum())
    n_short = int((side < 0).sum())
    print(
        f'DAY {date_str} ({"DRY-RUN" if dry_run else "LIVE"}, {model_mode}): '
        f'events={len(new_rows)} (cusum={int(is_cusum.sum())}) p10={p10:.4f} p90={p90:.4f} '
        f'fires={n_fires} (long={n_long}, short={n_short})'
    )
    if dry_run:
        return

    if os.path.exists(p['ledger']):
        prev = pd.read_parquet(p['ledger'])
        combined = pd.concat([prev, new_rows], ignore_index=True)
    else:
        combined = new_rows
    store.atomic_write(p['ledger'], lambda fpath: combined.to_parquet(fpath))

    vals = norm[is_cusum & np.isfinite(norm)]
    history.append({'date': date_str, 'scores': [float(v) for v in vals]})
    state['history'] = history[-state['lookback']:]
    state['last_date'] = date_str
    store.atomic_write(p['state'], lambda fpath: json.dump(state, open(fpath, 'w'), indent=2))


def cmd_label(model_mode='raw'):
    p = paths_for(model_mode)
    if not os.path.exists(p['ledger']):
        print('LABEL: no ledger.parquet yet, nothing to do')
        return
    ledger = pd.read_parquet(p['ledger'])
    assert (ledger.date >= FORWARD_FROM).all(), 'Refusing to label non-forward dates in ledger'
    todo = ledger[ledger['d_R60_3L'].isna()] if model_mode == 'sf' else ledger[ledger.fired & ledger.usd_realistic.isna()]
    if len(todo) == 0:
        print('LABEL: 0 unlabeled rows')
        return

    todo_dates = sorted(todo.date.unique())
    ev_live = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth_live.parquet'))
    ev_live = ev_live[ev_live.date.isin(todo_dates)]
    if model_mode != 'sf':
        ev_live = ev_live[ev_live.kind == 'CUSUM']

    ready_dates = [d for d in todo_dates if store.load_session(d) is not None]
    if not ready_dates:
        print('LABEL: no complete sessions ready for labeling')
        return

    # hr-023: labeling reads forward outcomes, so it logs a tests = 0 FORWARD look in BOTH modes (Claude 2026-11-18; the sf
    # mode had skipped it). The sf watch-only log keeps P&L blind: nightly runs --day / --count only, never --label.
    look_id = log_look(
        family='msm_h60_sf_watch_labels_20261118' if model_mode == 'sf' else 'msm_h60_forward_20261118',
        data_window=f'forward {ready_dates[0]}..{ready_dates[-1]} ({len(ready_dates)} sessions, H60_k3 {"all events, both sides" if model_mode == "sf" else "fired events"})',
        kind='FORWARD',
        tests=0,
        label=f'Forward H60_k3 ({model_mode}) ledger outcome labels (REALISTIC & STRESS fills), no statistic computed',
    )

    jobs = [
        (d, list(zip(g.dec_sec, g.kind, g.sigma, g.close)))
        for d, g in ev_live[ev_live.date.isin(ready_dates)].groupby('date')
    ]
    rows = [r for rr in map(LH.labels_for, jobs) for r in rr]
    lab = pd.DataFrame(rows)
    if len(lab) == 0:
        print('LABEL: labels_for returned 0 rows')
        return

    key_cols = ['date', 'dec_sec', 'kind'] if model_mode == 'sf' else ['date', 'dec_sec']
    lab_idx = lab.set_index(key_cols)
    now_iso = datetime.datetime.now().isoformat(timespec='seconds')
    updated = 0
    mask = (ledger['d_R60_3L'].isna() & ledger.date.isin(ready_dates)) if model_mode == 'sf' else (ledger.fired & ledger.usd_realistic.isna() & ledger.date.isin(ready_dates))
    for idx in ledger.index[mask]:
        key = (ledger.at[idx, 'date'], float(ledger.at[idx, 'dec_sec']), ledger.at[idx, 'kind']) if model_mode == 'sf' else (ledger.at[idx, 'date'], float(ledger.at[idx, 'dec_sec']))
        if key not in lab_idx.index:
            continue
        r = lab_idx.loc[key]
        if model_mode == 'sf':
            for col in SF_BOTH_LABEL_COLS:
                ledger.at[idx, col] = float(r[col])
        if bool(ledger.at[idx, 'fired']):
            s_chr = 'L' if int(ledger.at[idx, 'side']) > 0 else 'S'
            ledger.at[idx, 'usd_realistic'] = float(r[f'd_R60_3{s_chr}'])
            ledger.at[idx, 'usd_stress'] = float(r[f'd_S60_3{s_chr}'])
            ledger.at[idx, 'outcome_realistic'] = float(r[f'o_R60_3{s_chr}'])
            ledger.at[idx, 'outcome_stress'] = float(r[f'o_S60_3{s_chr}'])
            ledger.at[idx, 'mfe_u'] = float(r[f'mfe_60{s_chr}'])
            ledger.at[idx, 'mae_u'] = float(r[f'mae_60{s_chr}'])
        ledger.at[idx, 'labeled_at'] = now_iso
        updated += 1

    store.atomic_write(p['ledger'], lambda fpath: ledger.to_parquet(fpath))
    print(f'LABEL ({model_mode}): look={look_id} updated={updated} rows across {len(ready_dates)} sessions')


def cmd_count(model_mode='sf', counts_path=None):
    """Blind nightly count update to public/forward_shadow_counts.json key msmH60Forward (zero P&L / outcome values read)."""
    p = paths_for(model_mode)
    cp = counts_path or COUNTS_PATH
    if os.path.exists(p['ledger']):
        cols = ['date', 'fired', 'side', 'labeled_at'] + (['kind'] if model_mode == 'sf' else [])
        df = pd.read_parquet(p['ledger'], columns=cols)
        df = df[df.date >= FORWARD_FROM]
    else:
        df = pd.DataFrame(columns=['date', 'fired', 'side', 'labeled_at', 'kind'])

    is_cusum = (df['kind'] == 'CUSUM') if ('kind' in df.columns and len(df)) else pd.Series([True] * len(df), index=df.index)
    cusum_df = df[is_cusum] if len(df) else df
    random_df = df[~is_cusum] if ('kind' in df.columns and len(df)) else df.iloc[0:0]
    fired = cusum_df[cusum_df.fired] if len(cusum_df) else cusum_df
    labeled_dates = int(cusum_df.loc[cusum_df.labeled_at.notna(), 'date'].nunique()) if len(cusum_df) else 0

    entry = {
        'sessions': int(cusum_df.date.nunique()) if len(cusum_df) else 0,
        'labeled_sessions': labeled_dates,
        'events_cusum': int(len(cusum_df)),
        'events_random': int(len(random_df)),
        'fires': int(len(fired)),
        'long_fires': int((fired.side > 0).sum()) if len(fired) else 0,
        'short_fires': int((fired.side < 0).sum()) if len(fired) else 0,
        'checkpoints': [60, 120, 250],
        'since': FORWARD_FROM,
        'last_session': str(df.date.max()) if len(df) else None,
        'model': model_mode,
        'updated': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        # watch-only log (user 2026-11-17 'Fires are fine'): the last 25 CUSUM fires with time, side and the decision-time
        # reference price; NO outcome, P&L or label field is read or written here (P&L stays blind until a checkpoint).
        'status': 'UNPROVEN: Gate A NOT PASSED (look 414); watch-only, never places orders',
        'recent_fires': [],
    }
    if len(fired):
        import pyarrow.parquet as _pq
        names = _pq.read_schema(p['ledger']).names                       # schema only: no outcome column is ever read
        fcols = [c for c in ('date', 'dec_sec', 'et_time', 'side', 'entry_ref_price', 'kind', 'fired') if c in names]
        fr = pd.read_parquet(p['ledger'], columns=fcols)
        fr = fr[(fr.date >= FORWARD_FROM) & fr.fired.astype(bool)]
        if 'kind' in fr.columns:
            fr = fr[fr['kind'] == 'CUSUM']
        fr = fr.sort_values([c for c in ('date', 'dec_sec') if c in fr.columns]).tail(25)
        entry['recent_fires'] = [
            {'date': str(r.date), 'time_et': str(getattr(r, 'et_time', '')), 'side': 'LONG' if int(r.side) > 0 else 'SHORT',
             'ref_price': round(float(getattr(r, 'entry_ref_price', float('nan'))), 2)}
            for r in fr.itertuples()
        ]
    os.makedirs(os.path.dirname(cp), exist_ok=True)
    cur = json.load(open(cp)) if os.path.exists(cp) else {}
    cur['msmH60Forward'] = entry
    store.atomic_write(cp, lambda fpath: json.dump(cur, open(fpath, 'w'), indent=1))
    print(f"COUNT ({model_mode}): sessions={entry['sessions']} labeled={entry['labeled_sessions']} fires={entry['fires']} -> {cp}")
    return entry


def cmd_read(n_checkpoint, model_mode='sf', log_ledger=True):
    """Counted forward read at checkpoint N in {60, 120, 250}. Logs 1 FORWARD look (tests=1)."""
    assert n_checkpoint in (60, 120, 250), f'checkpoint must be 60, 120, or 250, got {n_checkpoint}'
    p = paths_for(model_mode)
    if not os.path.exists(p['ledger']):
        raise RuntimeError(f'No ledger at {p["ledger"]}')
    df = pd.read_parquet(p['ledger'])
    df = df[(df.date >= FORWARD_FROM) & df['d_R60_3L'].notna() & df['d_R60_3S'].notna()].sort_values(['date', 'dec_sec']).reset_index(drop=True)
    cusum_dates = sorted(df.loc[df.kind == 'CUSUM', 'date'].unique())
    if len(cusum_dates) < n_checkpoint:
        raise RuntimeError(f'Only {len(cusum_dates)} labeled CUSUM sessions; need {n_checkpoint} for --read {n_checkpoint}')

    eval_dates = cusum_dates[:n_checkpoint]
    sub = df[df.date.isin(set(eval_dates))].copy()
    look_id = None
    if log_ledger:
        look_id = log_look(
            family='msm_h60_forward_20261118',
            data_window=f'forward {eval_dates[0]}..{eval_dates[-1]} ({len(eval_dates)} clean sessions)',
            kind='FORWARD',
            tests=1,
            label=f'Counted forward read checkpoint N={n_checkpoint} for H60_k3_{model_mode}',
        )

    D = sub[sub.kind == 'CUSUM'].sort_values(['date', 'dec_sec']).reset_index(drop=True)
    R = sub[sub.kind == 'RANDOM'].sort_values(['date', 'dec_sec']).reset_index(drop=True)
    for X in (D, R):
        X['dL'], X['dS'], X['sL'], X['sS'] = X['d_R60_3L'], X['d_R60_3S'], X['d_S60_3L'], X['d_S60_3S']
        X['D'] = X['dL'] - X['dS']
        X['w'] = cv.uniqueness(X, 60) if len(X) else np.array([], dtype=float)

    st = E2.stats(D, D.side.values.astype(int), D.norm_score.values.astype(float), 60, 10000, eval_dates)
    byday_full = st.pop('pnl_by_day', None)

    # S4 vs M_mom using rolling thresholds on mom_norm_score over the evaluated dates
    mom_th = E2.thresholds(D, D.mom_norm_score.values.astype(float), lookback=LOOKBACK_DATES, min_dates=MIN_DATES)
    mom_side = E2.fires(D, D.mom_norm_score.values.astype(float), mom_th)
    mom_st = E2.stats(D, mom_side, D.mom_norm_score.values.astype(float), 60, 2000, eval_dates)
    byday_mom = mom_st.pop('pnl_by_day', None)
    if byday_full is not None and byday_mom is not None:
        hm = np.array(eval_dates) < eval_dates[len(eval_dates) // 2]
        diff = byday_full['pnl_w'].reindex(eval_dates, fill_value=0) - byday_mom['pnl_w'].reindex(eval_dates, fill_value=0)
        r = dict(zip(('mean', 'ci95', 'p'), E2.boot_mean(np.array(eval_dates), diff.values, np.ones(len(eval_dates)), 2000)))
        r['halves'] = [float(diff[hm].mean()), float(diff[~hm].mean())]
        st['S4_vs_mom'] = r

    # S7 (RANDOM)
    if len(R):
        d_th = D.groupby('date')[['p10', 'p90']].first().to_dict('index')
        sr = E2.fires(R, R.norm_score.values.astype(float), {d: (v['p10'], v['p90']) for d, v in d_th.items()})
        fr = sr != 0
        st['S7_random'] = dict(n=int(fr.sum()), S1=E2.boot_mean(R.date.values[fr], sr[fr] * R.D.values[fr] / 2, R.w.values[fr], 2000)) if fr.sum() > 10 else None

    res = {'look_id': look_id, 'checkpoint': n_checkpoint, 'model': model_mode, 'eval_dates': [eval_dates[0], eval_dates[-1]], 'stats': st}
    print(f"READ N={n_checkpoint} look={look_id}: S1={st.get('S1', {}).get('mean')} ci95={st.get('S1', {}).get('ci95')}")
    return res


def max_drawdown(pnls):
    if len(pnls) == 0:
        return 0.0
    cum = np.cumsum(pnls)
    peak = np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:]
    dd = peak - cum
    return float(np.max(dd)) if len(dd) else 0.0


def cmd_report():
    os.makedirs(OUT_DIR, exist_ok=True)
    if os.path.exists(LEDGER_PATH):
        df = pd.read_parquet(LEDGER_PATH)
        df = df[df.date >= FORWARD_FROM].sort_values(['date', 'dec_sec']).reset_index(drop=True)
    else:
        df = pd.DataFrame(columns=LEDGER_COLUMNS)

    fired = df[df.fired] if len(df) else df
    labeled = fired[fired.usd_realistic.notna()] if len(fired) else fired

    r_vals = labeled.usd_realistic.values.astype(float) if len(labeled) else np.array([], dtype=float)
    s_vals = labeled.usd_stress.values.astype(float) if len(labeled) else np.array([], dtype=float)

    summary = {
        'generated_at': datetime.datetime.now().isoformat(timespec='seconds'),
        'sessions': int(df.date.nunique()) if len(df) else 0,
        'events': int(len(df)),
        'fires': int(len(fired)),
        'long_fires': int((fired.side > 0).sum()) if len(fired) else 0,
        'short_fires': int((fired.side < 0).sum()) if len(fired) else 0,
        'labeled_fires': int(len(labeled)),
        'mean_usd_realistic': float(np.mean(r_vals)) if len(r_vals) else None,
        'mean_usd_stress': float(np.mean(s_vals)) if len(s_vals) else None,
        'cum_pnl_realistic': float(np.sum(r_vals)) if len(r_vals) else 0.0,
        'cum_pnl_stress': float(np.sum(s_vals)) if len(s_vals) else 0.0,
        'max_drawdown_realistic': max_drawdown(r_vals),
        'max_drawdown_stress': max_drawdown(s_vals),
        'note': 'DESCRIPTIVE ONLY (no pass/fail; counted reads are registered separately).',
    }

    weekly = []
    if len(df):
        df_w = df.copy()
        df_w['week'] = pd.to_datetime(df_w['date']).dt.to_period('W-SUN').astype(str)
        cum_r = 0.0
        for wk, g in df_w.groupby('week', sort=True):
            gf = g[g.fired]
            gl = gf[gf.usd_realistic.notna()]
            wr = float(gl.usd_realistic.sum()) if len(gl) else 0.0
            ws = float(gl.usd_stress.sum()) if len(gl) else 0.0
            cum_r += wr
            weekly.append({
                'week': wk,
                'sessions': int(g.date.nunique()),
                'events': int(len(g)),
                'fires': int(len(gf)),
                'long': int((gf.side > 0).sum()),
                'short': int((gf.side < 0).sum()),
                'labeled': int(len(gl)),
                'mean_usd_realistic': float(gl.usd_realistic.mean()) if len(gl) else None,
                'mean_usd_stress': float(gl.usd_stress.mean()) if len(gl) else None,
                'week_pnl_realistic': wr,
                'week_pnl_stress': ws,
                'cum_pnl_realistic': cum_r,
            })

    report = {'summary': summary, 'weekly': weekly}
    store.atomic_write(REPORT_JSON_PATH, lambda p: json.dump(report, open(p, 'w'), indent=2))

    lines = [
        '# H60_k3 Frozen Forward Logger — Weekly Roll-Up',
        '',
        '> **DESCRIPTIVE ONLY:** No pass/fail verdict is issued here; counted reads are registered separately.',
        '',
        f"- **Generated:** {summary['generated_at']}",
        f"- **Sessions:** {summary['sessions']} | **CUSUM Events:** {summary['events']} | **Fires:** {summary['fires']} (Long {summary['long_fires']} / Short {summary['short_fires']})",
        f"- **Labeled Fires:** {summary['labeled_fires']}",
        f"- **Mean USD / Fire (REALISTIC):** {summary['mean_usd_realistic']:.2f}" if summary['mean_usd_realistic'] is not None else '- **Mean USD / Fire (REALISTIC):** N/A',
        f"- **Mean USD / Fire (STRESS):** {summary['mean_usd_stress']:.2f}" if summary['mean_usd_stress'] is not None else '- **Mean USD / Fire (STRESS):** N/A',
        f"- **Cumulative P&L (REALISTIC / STRESS):** ${summary['cum_pnl_realistic']:.2f} / ${summary['cum_pnl_stress']:.2f}",
        f"- **Max Drawdown (REALISTIC / STRESS):** ${summary['max_drawdown_realistic']:.2f} / ${summary['max_drawdown_stress']:.2f}",
        '',
        '## Weekly Breakdown',
        '',
        '| Week | Sessions | Events | Fires | Long | Short | Labeled | Mean REALISTIC | Mean STRESS | Week P&L | Cum P&L |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for w in weekly:
        mr = f"{w['mean_usd_realistic']:+.2f}" if w['mean_usd_realistic'] is not None else 'N/A'
        ms = f"{w['mean_usd_stress']:+.2f}" if w['mean_usd_stress'] is not None else 'N/A'
        lines.append(
            f"| {w['week']} | {w['sessions']} | {w['events']} | {w['fires']} | {w['long']} | {w['short']} | "
            f"{w['labeled']} | {mr} | {ms} | ${w['week_pnl_realistic']:+.2f} | ${w['cum_pnl_realistic']:+.2f} |"
        )
    if not weekly:
        lines.append('| (none yet) | 0 | 0 | 0 | 0 | 0 | 0 | N/A | N/A | $0.00 | $0.00 |')

    store.atomic_write(REPORT_MD_PATH, lambda p: open(p, 'w').write('\n'.join(lines) + '\n'))
    print(f"REPORT: sessions={summary['sessions']} fires={summary['fires']} -> {REPORT_MD_PATH}")


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Frozen forward logger for Head 2 Stage 2 H60_k3')
    ap.add_argument('--model', choices=['raw', 'sf'], default='raw', help='Model variant: raw (Stage 2) or sf (scale-free)')
    ap.add_argument('--freeze', action='store_true')
    ap.add_argument('--warmup', action='store_true')
    ap.add_argument('--day', type=str, default=None, help='YYYY-MM-DD')
    ap.add_argument('--dry-run', action='store_true', help='Used with --day to score without mutating state/ledger')
    ap.add_argument('--label', action='store_true')
    ap.add_argument('--count', action='store_true', help='Update blind counts in public/forward_shadow_counts.json')
    ap.add_argument('--read', type=int, choices=[60, 120, 250], default=None, help='Counted forward read at checkpoint N')
    ap.add_argument('--report', action='store_true')
    ap.add_argument('--workers', type=int, default=2)
    A = ap.parse_args()

    if A.freeze:
        cmd_freeze(model_mode=A.model)
    if A.warmup:
        cmd_warmup(workers=A.workers, model_mode=A.model)
    if A.day:
        cmd_day(A.day, dry_run=A.dry_run, model_mode=A.model)
    if A.label:
        cmd_label(model_mode=A.model)
    if A.count:
        cmd_count(model_mode=A.model)
    if A.read:
        cmd_read(A.read, model_mode=A.model)
    if A.report:
        if A.model == 'sf':
            cmd_count(model_mode='sf')
        else:
            cmd_report()
