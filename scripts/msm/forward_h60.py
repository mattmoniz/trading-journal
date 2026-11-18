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
MODEL_PATH = os.path.join(OUT_DIR, 'frozen_model.pkl')
CONFIG_PATH = os.path.join(OUT_DIR, 'frozen_config.json')
WARMUP_FH2_PATH = os.path.join(OUT_DIR, 'features_h2_warmup.parquet')
WARMUP_SCORES_PATH = os.path.join(OUT_DIR, 'warmup_scores.parquet')
STATE_PATH = os.path.join(OUT_DIR, 'threshold_state.json')
LEDGER_PATH = os.path.join(OUT_DIR, 'ledger.parquet')
REPORT_MD_PATH = os.path.join(OUT_DIR, 'report.md')
REPORT_JSON_PATH = os.path.join(OUT_DIR, 'report.json')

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


def load_frozen():
    with open(MODEL_PATH, 'rb') as f:
        bundle = pickle.load(f)
    with open(CONFIG_PATH, 'r') as f:
        cfg = json.load(f)
    return bundle, cfg


def score_events(bundle, df):
    """Return (raw_antisym_score, norm_score) for DataFrame df."""
    model = bundle['model']
    scale = float(bundle['scale'])
    raw = E2.antisym(model.predict, df)
    norm = raw / scale
    return raw, norm


def fit_explore_h60_k3(log_ledger=True):
    """Fit M_full for H60_k3 on all explore CUSUM events (2023-03-07..2025-05-16)."""
    E2.check_mirror_map()
    os.makedirs(OUT_DIR, exist_ok=True)
    look_id = None
    if log_ledger:
        look_id = log_look(
            family='msm_h60_forward_freeze_20261117',
            data_window=f'explore {EXPLORE_FROM}..{EXPLORE_TO} (msm tick store), RTH CUSUM events',
            kind='EXPLORE',
            tests=0,
            label='Fit frozen forward H60_k3 M_full model on all explore events (no statistic computed)',
        )

    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet'))
    ev = ev[(ev.date >= EXPLORE_FROM) & (ev.date <= EXPLORE_TO)]
    bad, unsafe, roll, thin = E1.exclusions(mn)
    ev = ev[~ev.date.isin(bad | unsafe | roll | thin)]

    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet'))
    f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
    fh = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'head2', 'features_h2_rth.parquet'))
    df0 = (
        ev[['date', 'dec_sec', 'kind']]
        .merge(f1, on=['date', 'dec_sec', 'kind'])
        .merge(f2, on=['date', 'dec_sec'])
        .merge(fh, on=['date', 'dec_sec'])
    )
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
    best = None
    losses_by_h = {}
    for h in E2.HS_KEYS:
        cols = E2.FLOW_ES + E2.kde_cols(h)
        m = cv.FittedModel(TA, E2.MOM, cols, 'D', 'w', 'reg')
        best_loss = min(m.inner.values())
        losses_by_h[h] = {k: float(v) for k, v in m.inner.items()}
        if best is None or best_loss < best[0]:
            best = (best_loss, h, m, cols)

    _, best_h, best_model, best_cols = best
    sc = E2.inner_oof_scale(best_model, TA, best_cols)
    return {
        'look_id': look_id,
        'model': best_model,
        'h': best_h,
        'scale': float(sc),
        'cols': list(best_cols),
        'losses_by_h': losses_by_h,
        'n_events': int(len(X)),
        'n_dates': int(X.date.nunique()),
        'date_min': str(X.date.min()),
        'date_max': str(X.date.max()),
    }


def cmd_freeze():
    res = fit_explore_h60_k3(log_ledger=True)
    bundle = {
        'model': res['model'],
        'h': res['h'],
        'scale': res['scale'],
        'cols': res['cols'],
        'mom_cols': list(E2.MOM),
    }
    store.atomic_write(MODEL_PATH, lambda p: pickle.dump(bundle, open(p, 'wb')))

    cfg = {
        'frozen_at': datetime.datetime.now().isoformat(timespec='seconds'),
        'look_id': res['look_id'],
        'cell': 'H60_k3',
        'model_name': 'M_full',
        'model_class': res['model'].cls,
        'h': res['h'],
        'scale': res['scale'],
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
    store.atomic_write(CONFIG_PATH, lambda p: json.dump(cfg, open(p, 'w'), indent=2))
    print(
        f"FROZEN: class={cfg['model_class']} h={cfg['h']} scale={cfg['scale']:.6f} "
        f"events={cfg['training_events']} dates={cfg['training_dates']} look={cfg['look_id']}"
    )


def cmd_warmup(workers=2):
    os.makedirs(OUT_DIR, exist_ok=True)
    bundle, _ = load_frozen()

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

    if os.path.exists(WARMUP_FH2_PATH):
        fh = pd.read_parquet(WARMUP_FH2_PATH)
        if len(fh) != len(ev) or set(fh.date) != set(ev.date):
            fh = FH.build(ev, workers=workers)
            store.atomic_write(WARMUP_FH2_PATH, lambda p: fh.to_parquet(p))
    else:
        fh = FH.build(ev, workers=workers)
        store.atomic_write(WARMUP_FH2_PATH, lambda p: fh.to_parquet(p))

    df = (
        ev[['date', 'dec_sec', 'kind', 'close']]
        .merge(f1, on=['date', 'dec_sec', 'kind'])
        .merge(f2, on=['date', 'dec_sec'])
        .merge(fh, on=['date', 'dec_sec'])
        .sort_values(['date', 'dec_sec'])
        .reset_index(drop=True)
    )
    assert not df.duplicated(['date', 'dec_sec']).any(), 'duplicate warmup events'
    assert_no_label_cols(df, 'warmup')
    del f1, f2, fh
    gc.collect()

    raw, norm = score_events(bundle, df)
    th = E2.thresholds(df, norm, lookback=LOOKBACK_DATES, min_dates=MIN_DATES)
    side = E2.fires(df, norm, th)

    out = pd.DataFrame({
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
    })
    store.atomic_write(WARMUP_SCORES_PATH, lambda p: out.to_parquet(p))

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
    store.atomic_write(STATE_PATH, lambda p: json.dump(state, open(p, 'w'), indent=2))

    eval_mask = np.isfinite(out.p10.values)
    n_eval = int(eval_mask.sum())
    n_fires = int(out.loc[eval_mask, 'fired'].sum())
    rate = (n_fires / n_eval) if n_eval else float('nan')
    print(
        f'WARMUP: dates={len(dates_sorted)} events={len(out)} '
        f'eval_events={n_eval} fires={n_fires} fire_rate={rate:.4f}'
    )


def build_day_inputs(date_str, events_path=None, tag='_live', from_scratch=False):
    """Build or load one session's CUSUM events + Head1/Step2/Head2 features (NO labels)."""
    if events_path is None:
        events_path = os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_rth{tag}.parquet')
    ev_all = pd.read_parquet(events_path)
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
        f1 = f1[(f1.date == date_str) & (f1.kind == 'CUSUM')]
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

    fh = FH.build(ev, workers=1)
    df = (
        ev[['date', 'dec_sec', 'kind', 'close']]
        .merge(f1, on=['date', 'dec_sec', 'kind'])
        .merge(f2, on=['date', 'dec_sec'])
        .merge(fh, on=['date', 'dec_sec'])
        .sort_values(['date', 'dec_sec'])
        .reset_index(drop=True)
    )
    assert_no_label_cols(df, f'build_day_inputs({date_str})')
    return df


def cmd_day(date_str, dry_run=False):
    if not dry_run and date_str < FORWARD_FROM:
        raise ValueError(f'--day without --dry-run requires date >= {FORWARD_FROM}, got {date_str}')

    if not dry_run and os.path.exists(LEDGER_PATH):
        existing = pd.read_parquet(LEDGER_PATH)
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

    bundle, _ = load_frozen()
    with open(STATE_PATH, 'r') as f:
        state = json.load(f)

    history = list(state['history'])
    if dry_run and state.get('last_date') == date_str and os.path.exists(WARMUP_SCORES_PATH):
        ws = pd.read_parquet(WARMUP_SCORES_PATH)
        ws = ws[ws.date < date_str]
        history = []
        for d in sorted(ws.date.unique())[-LOOKBACK_DATES:]:
            vals = ws.loc[ws.date == d, 'norm_score'].values
            vals = vals[np.isfinite(vals)]
            history.append({'date': str(d), 'scores': [float(v) for v in vals]})
    elif not dry_run and state.get('last_date') and date_str <= state['last_date']:
        raise ValueError(f'date {date_str} <= threshold_state last_date {state["last_date"]}')

    df = build_day_inputs(date_str, tag='_live', from_scratch=False)
    if len(df) == 0:
        print(f'DAY {date_str}: 0 CUSUM events found, skipping')
        return

    p10, p90 = compute_rolling_threshold(history, state['lookback'], state['min_dates'])
    raw, norm = score_events(bundle, df)
    side = apply_fire_rule(norm, p10, p90)

    new_rows = pd.DataFrame({
        'date': df.date.values,
        'dec_sec': df.dec_sec.astype(float).values,
        'et_time': [dec_sec_to_et(t) for t in df.dec_sec.values],
        'raw_score': raw,
        'norm_score': norm,
        'p10': np.full(len(df), p10, dtype=float),
        'p90': np.full(len(df), p90, dtype=float),
        'fired': side != 0,
        'side': side.astype(int),
        'entry_ref_price': df.close.astype(float).values,
        'usd_realistic': np.full(len(df), np.nan, dtype=float),
        'usd_stress': np.full(len(df), np.nan, dtype=float),
        'outcome_realistic': np.full(len(df), np.nan, dtype=float),
        'outcome_stress': np.full(len(df), np.nan, dtype=float),
        'mfe_u': np.full(len(df), np.nan, dtype=float),
        'mae_u': np.full(len(df), np.nan, dtype=float),
        'labeled_at': pd.Series([None] * len(df), dtype=object),
    })

    n_fires = int((side != 0).sum())
    n_long = int((side > 0).sum())
    n_short = int((side < 0).sum())
    print(
        f'DAY {date_str} ({"DRY-RUN" if dry_run else "LIVE"}): '
        f'events={len(new_rows)} p10={p10:.4f} p90={p90:.4f} '
        f'fires={n_fires} (long={n_long}, short={n_short})'
    )
    if dry_run:
        return

    if os.path.exists(LEDGER_PATH):
        prev = pd.read_parquet(LEDGER_PATH)
        combined = pd.concat([prev, new_rows], ignore_index=True)
    else:
        combined = new_rows
    store.atomic_write(LEDGER_PATH, lambda p: combined.to_parquet(p))

    vals = norm[np.isfinite(norm)]
    history.append({'date': date_str, 'scores': [float(v) for v in vals]})
    state['history'] = history[-state['lookback']:]
    state['last_date'] = date_str
    store.atomic_write(STATE_PATH, lambda p: json.dump(state, open(p, 'w'), indent=2))


def cmd_label():
    if not os.path.exists(LEDGER_PATH):
        print('LABEL: no ledger.parquet yet, nothing to do')
        return
    ledger = pd.read_parquet(LEDGER_PATH)
    assert (ledger.date >= FORWARD_FROM).all(), 'Refusing to label non-forward dates in ledger'
    todo = ledger[ledger.fired & ledger.usd_realistic.isna()]
    if len(todo) == 0:
        print('LABEL: 0 unlabeled fired rows')
        return

    todo_dates = sorted(todo.date.unique())
    ev_live = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth_live.parquet'))
    ev_live = ev_live[(ev_live.date.isin(todo_dates)) & (ev_live.kind == 'CUSUM')]

    ready_dates = [d for d in todo_dates if store.load_session(d) is not None]
    if not ready_dates:
        print('LABEL: no complete sessions ready for labeling')
        return

    look_id = log_look(
        family='msm_h60_forward_20261118',
        data_window=f'forward {ready_dates[0]}..{ready_dates[-1]} ({len(ready_dates)} sessions, H60_k3 fired events)',
        kind='FORWARD',
        tests=0,
        label='Forward H60_k3 ledger outcome labels (REALISTIC & STRESS fills)',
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

    lab_idx = lab.set_index(['date', 'dec_sec'])
    now_iso = datetime.datetime.now().isoformat(timespec='seconds')
    updated = 0
    for idx in ledger.index[ledger.fired & ledger.usd_realistic.isna() & ledger.date.isin(ready_dates)]:
        key = (ledger.at[idx, 'date'], float(ledger.at[idx, 'dec_sec']))
        if key not in lab_idx.index:
            continue
        r = lab_idx.loc[key]
        s_chr = 'L' if int(ledger.at[idx, 'side']) > 0 else 'S'
        ledger.at[idx, 'usd_realistic'] = float(r[f'd_R60_3{s_chr}'])
        ledger.at[idx, 'usd_stress'] = float(r[f'd_S60_3{s_chr}'])
        ledger.at[idx, 'outcome_realistic'] = float(r[f'o_R60_3{s_chr}'])
        ledger.at[idx, 'outcome_stress'] = float(r[f'o_S60_3{s_chr}'])
        ledger.at[idx, 'mfe_u'] = float(r[f'mfe_60{s_chr}'])
        ledger.at[idx, 'mae_u'] = float(r[f'mae_60{s_chr}'])
        ledger.at[idx, 'labeled_at'] = now_iso
        updated += 1

    store.atomic_write(LEDGER_PATH, lambda p: ledger.to_parquet(p))
    print(f'LABEL: look={look_id} updated={updated} fired rows across {len(ready_dates)} sessions')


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
    ap = argparse.ArgumentParser(description='Frozen forward logger for Head 2 Stage 2 H60_k3 M_full')
    ap.add_argument('--freeze', action='store_true')
    ap.add_argument('--warmup', action='store_true')
    ap.add_argument('--day', type=str, default=None, help='YYYY-MM-DD')
    ap.add_argument('--dry-run', action='store_true', help='Used with --day to score without mutating state/ledger')
    ap.add_argument('--label', action='store_true')
    ap.add_argument('--report', action='store_true')
    ap.add_argument('--workers', type=int, default=2)
    A = ap.parse_args()

    if A.freeze:
        cmd_freeze()
    if A.warmup:
        cmd_warmup(workers=A.workers)
    if A.day:
        cmd_day(A.day, dry_run=A.dry_run)
    if A.label:
        cmd_label()
    if A.report:
        cmd_report()
