"""MSM Head 2 Forward Shadow: Self-Retraining Order-Book Tape Signal (2026-11-18+ RTH).

Pre-registration: docs/MSM_HEAD2_FORWARD_SHADOW_PREREG_20261125.md
Predecessor:      docs/MSM_HEAD2_STAGE1A_RESULT_20261117.md (look 415, row 130, powered null #1 under co-025)

Reuses:
  - scripts/msm/eval_head2_stage1a.py (grid, raw features, causal OFI normalization, controls, IC & bootstrap, decile MDE, synthetic paths)
  - scripts/msm/features_s1.py (guarded 1s RTH feature builder)
  - scripts/msm/fills.py (1 MNQ, $2 RT commission + LIVE 1-tick/side slippage band)
  - scripts/msm/cv.py (contiguous date-block inner CV with 1-session embargo)
  - scripts/msm/eval_head1.py (upstream MSM exclusions)
  - scripts/depth_absorption/depth_reader.py + reconstruct_stage0.py (depth replay & price scale check)

Strict hygiene invariants:
  - NEVER reads sealed window 2025-05-17..2026-06-14 or spent depth era <= 2026-11-17 for model training/evaluation.
  - --score loads ONLY outcome-blind columns (never bid_px/ask_px) and writes pred_<date>.parquet BEFORE outcomes exist.
  - --join-outcomes runs in a separate step for dates < before_date whose pred_<date>.parquet already exists.
  - --refit trains ONLY on joined 2026-11-18+ sessions strictly prior to any scored date.
  - --blind-count writes counts + learning-curve generation status ONLY (never OOS IC or P&L before --read).
  - --read logs ONE FORWARD look via scripts/msm/log_look.mjs (family msm_head2_forward_20261125) before reading outcomes.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/head2_forward.py --nightly
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/head2_forward.py --synthetic noise --seeds 0-29
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/head2_forward.py --synthetic planted
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from sklearn.linear_model import Ridge

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes')) else MAIN_ROOT

for p in (
    HERE,
    os.path.join(ROOT, 'scripts', 'depth_absorption'),
    os.path.join(DATA_ROOT, 'scratch', 'msm', 'head2', 'stage0'),
):
    if p not in sys.path:
        sys.path.insert(0, p)

import cv  # noqa: E402
import eval_head1 as E1  # noqa: E402
import eval_head2_stage1a as E1A  # noqa: E402
import features_s1 as fs1  # noqa: E402
import fills  # noqa: E402
import store  # noqa: E402
from depth_reader import CLEAR_BOOK, detect_price_scale, read_depth_records  # noqa: E402

if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')
if not os.path.exists(os.path.join(E1.ROOT, 'scratch', 'msm', 'validation')):
    E1.ROOT = DATA_ROOT

ET = ZoneInfo('America/New_York')
UTC = ZoneInfo('UTC')

FORWARD_START = '2026-11-18'
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
CAP_DATE = '2027-01-06'
TARGET_SESSIONS = 60
CAP_MIN_SESSIONS = 20

DELAY_S = E1A.CONFIG['registered_delay_s']  # 15 s
HORIZONS_S = E1A.CONFIG['registered_horizons_s']  # (60, 300)
FEATURE_COLS = list(E1A.CONFIG['registered_features'])  # ['OFI_30s', 'mp_mid_30s', 'mp_last_30s']
CONTROL_COLS = list(E1A.CONFIG['control_names'])  # ['r_mid_30s', 'r_mid_300s', 'tr_imb_30s']

REFIT_MIN_DAYS = 5
REFIT_STEP_DAYS = 5  # weekly expanding refit (5 trading sessions)
RIDGE_ALPHAS = (10.0, 100.0, 1000.0, 10000.0)
PRIOR_FALLBACK_RMS = (1.0, 0.35, 0.50)

DECILE_LOOKBACK_DAYS = 20
DECILE_MIN_PRIOR_DAYS = 3
LIVE_BAND_15S = fills.live_band(float(DELAY_S))  # 1 MNQ, $2 RT + 1 tick/side slip ($3.00 total friction)

LOOK_FAMILY = 'msm_head2_forward_20261125'
CLAIM_SLUG = 'msm_head2_forward_shadow_20261125'
PREREG_REL = os.path.join('docs', 'MSM_HEAD2_FORWARD_SHADOW_PREREG_20261125.md')

DEPTH_INSTALLS = (
    ('SierraChart', '/mnt/c/SierraChart/Data/MarketDepthData'),
    ('SierraChart-DTC', '/mnt/c/SierraChart-DTC/Data/MarketDepthData'),
)

BLIND_FEAT_COLS = [
    'sec_utc', 'ofi_1s', 'stall_flag',
    'tw_mp_mid', 'mp_mid_end', 'mp_div_last_end', 'tw_spread_ticks',
]


def default_paths(out_dir=None, counts_path=None):
    out = out_dir or os.path.join(ROOT, 'scratch', 'msm', 'head2_forward')
    bbo_dir = os.path.join(DATA_ROOT, 'scratch', 'msm', 'head2', 'stage1', 'bbo')
    feat_dir = os.path.join(DATA_ROOT, 'scratch', 'msm', 'head2', 'stage1', 'feat1s')
    return {
        'out_dir': out,
        'models_dir': os.path.join(out, 'models'),
        'bbo_dir': bbo_dir,
        'feat_dir': feat_dir,
        'ticks_dir': os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks', 'NQ'),
        'minutes_parquet': os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'),
        'counts_path': counts_path or os.path.join(ROOT, 'public', 'forward_shadow_counts.json'),
        'blind_counts_path': os.path.join(out, 'blind_counts.json'),
        'inventory_path': os.path.join(out, 'forward_inventory.json'),
        'prereg_path': os.path.join(ROOT, PREREG_REL),
    }


def assert_forward_date(date_str):
    """Refuse sealed window (2025-05-17..2026-06-14) or spent depth era (< 2026-11-18)."""
    if SEALED_START <= date_str <= SEALED_END:
        raise ValueError(f'REFUSED: {date_str} is inside the sealed window {SEALED_START}..{SEALED_END}')
    if date_str < FORWARD_START:
        raise ValueError(f'REFUSED: {date_str} is before forward start {FORWARD_START} (spent depth era)')


def _contract_code(c):
    c = c.split('.')[0]
    return c[:3] + c[-1] if len(c) == 5 else c


def _scale_check_bbo(date_str, bbo, contract, ticks_dir):
    tp = os.path.join(ticks_dir, f'{date_str}.parquet')
    mp = os.path.join(ticks_dir, f'{date_str}.meta.json')
    if not (os.path.exists(tp) and os.path.exists(mp)):
        return {'scale_check': 'NO_TICKS'}
    y, m, dd = map(int, date_str.split('-'))
    s_us = int(datetime.datetime(y, m, dd, 9, 30, tzinfo=ET).timestamp() * 1e6)
    e_us = int(datetime.datetime(y, m, dd, 16, 0, tzinfo=ET).timestamp() * 1e6)
    ts = bbo['ts_us']
    i0, i1 = int(np.searchsorted(ts, s_us)), int(np.searchsorted(ts, e_us))
    if i1 - i0 < 1000:
        i0, i1 = 0, len(ts)
    mid = (bbo['bid_px'][i0:i1] + bbo['ask_px'][i0:i1]) / 2.0
    mid = mid[np.isfinite(mid) & (mid > 0)]
    tick_med = float(np.median(pq.read_table(tp, columns=['price'])['price'].to_numpy()))
    book_med = float(np.median(mid)) if len(mid) else float('nan')
    ratio = book_med / tick_med if tick_med > 0 else float('nan')
    with open(mp) as f:
        tick_code = json.load(f).get('code')
    d_code = _contract_code(contract)
    status = 'CONTRACT_MISMATCH' if d_code != tick_code else ('OK' if (np.isfinite(ratio) and 0.98 <= ratio <= 1.02) else 'FAIL')
    return {
        'scale_check': status,
        'depth_code': d_code,
        'tick_code': tick_code,
        'book_mid_median': round(book_med, 2) if np.isfinite(book_med) else None,
        'tick_median': round(tick_med, 2),
        'ratio': round(ratio, 5) if np.isfinite(ratio) else None,
    }


def _scan_depth_metadata(install, filepath):
    """Outcome-blind scan of one .depth file for RTH coverage & record counts."""
    base = os.path.basename(filepath)
    parts = base.rsplit('.', 2)
    if len(parts) != 3 or parts[2] != 'depth':
        return None
    contract, date_str = parts[0], parts[1]
    target_date = datetime.date.fromisoformat(date_str)
    t_0930 = datetime.time(9, 30, 0)
    t_1600 = datetime.time(16, 0, 0)
    t_1800 = datetime.time(18, 0, 0)

    n_records = 0
    rth_records = 0
    rth_gaps_gt_60s = 0
    globex_records = 0
    prev_rth_ts = None
    first_rth_ts = None
    last_rth_ts = None
    error = ''
    try:
        for rec in read_depth_records(filepath):
            n_records += 1
            ts_et = rec.ts_et
            if ts_et.date() == target_date:
                tm = ts_et.time()
                if t_0930 <= tm < t_1600:
                    rth_records += 1
                    if first_rth_ts is None:
                        first_rth_ts = ts_et
                    if prev_rth_ts is not None:
                        gap = (ts_et - prev_rth_ts).total_seconds()
                        if gap > 60.0:
                            rth_gaps_gt_60s += 1
                    prev_rth_ts = ts_et
                    last_rth_ts = ts_et
                elif tm < t_0930 or tm >= t_1800:
                    globex_records += 1
    except Exception as exc:
        error = str(exc)

    rth_open_dt = datetime.datetime.combine(target_date, t_0930, tzinfo=first_rth_ts.tzinfo) if first_rth_ts else None
    rth_close_dt = datetime.datetime.combine(target_date, t_1600, tzinfo=last_rth_ts.tzinfo) if last_rth_ts else None
    miss_open = (first_rth_ts - rth_open_dt).total_seconds() if first_rth_ts else None
    miss_close = (rth_close_dt - last_rth_ts).total_seconds() if last_rth_ts else None

    return {
        'date': date_str,
        'contract': contract,
        'install': install,
        'filepath': filepath,
        'size_bytes': os.path.getsize(filepath),
        'n_records': n_records,
        'has_rth': rth_records > 0,
        'has_globex': globex_records > 0,
        'rth_gaps_gt_60s': rth_gaps_gt_60s,
        'rth_missing_open_s': round(miss_open, 3) if miss_open is not None else None,
        'rth_missing_close_s': round(miss_close, 3) if miss_close is not None else None,
        'error': error,
    }


def _select_best_depth_for_date(date_str, paths, installs=DEPTH_INSTALLS):
    """Select the deterministic best NQ .depth file for `date_str` matching inventory_depth.py."""
    now_et = datetime.datetime.now(ET)
    today_et = now_et.date().isoformat()
    if date_str > today_et:
        return None
    if date_str == today_et and (now_et.hour * 100 + now_et.minute) < 1705:
        return None

    candidates = []
    for install, ddir in installs:
        if not os.path.isdir(ddir):
            continue
        for fp in sorted(glob.glob(os.path.join(ddir, f'NQ*.{date_str}.depth'))):
            if time.time() - os.path.getmtime(fp) < 120:
                continue
            meta = _scan_depth_metadata(install, fp)
            if meta and not meta['error'] and meta['n_records'] >= 1000:
                candidates.append(meta)
    if not candidates:
        return None

    mp = os.path.join(paths['ticks_dir'], f'{date_str}.meta.json')
    preferred_codes = set()
    if os.path.exists(mp):
        with open(mp) as f:
            tm = json.load(f)
        for k in ('code', 'mapped_contract'):
            if tm.get(k):
                preferred_codes.add(tm[k])

    def _score(x):
        c_base = x['contract'].split('.')[0]
        cm = 1 if (not preferred_codes or c_base in preferred_codes) else 0
        both = 1 if (x['has_rth'] and x['has_globex']) else 0
        rth = 1 if x['has_rth'] else 0
        inst = 1 if x['install'] == 'SierraChart' else 0
        return (cm, both, rth, -x['rth_gaps_gt_60s'], x['n_records'], inst)

    return max(candidates, key=_score)


def build_bbo_and_features_for_date(date_str, paths, installs=DEPTH_INSTALLS, overwrite=False):
    """Build BBO + guarded 1 s features for `date_str` (outcome-blind). Returns status dict."""
    assert_forward_date(date_str)
    os.makedirs(paths['bbo_dir'], exist_ok=True)
    os.makedirs(paths['feat_dir'], exist_ok=True)

    bbo_p = os.path.join(paths['bbo_dir'], f'bbo_{date_str}.parquet')
    ofi_p = os.path.join(paths['bbo_dir'], f'ofi_{date_str}.parquet')
    build_p = os.path.join(paths['bbo_dir'], f'build_{date_str}.json')
    feat_p = os.path.join(paths['feat_dir'], f'feat_{date_str}.parquet')
    stat_p = os.path.join(paths['feat_dir'], f'stats_{date_str}.json')
    tick_p = os.path.join(paths['ticks_dir'], f'{date_str}.parquet')

    if not os.path.exists(tick_p):
        return {'date': date_str, 'status': 'NO_TICKS'}

    if not overwrite and os.path.exists(build_p) and os.path.exists(feat_p) and os.path.exists(stat_p):
        with open(build_p) as f:
            bj = json.load(f)
        with open(stat_p) as f:
            sj = json.load(f)
        return {
            'date': date_str,
            'status': 'CACHED',
            'scale_check': bj.get('scale_check'),
            'has_rth': bj.get('has_rth'),
            'rows': sj.get('rows'),
            'no_valid_state_secs': sj.get('no_valid_state_secs'),
        }

    sel = _select_best_depth_for_date(date_str, paths, installs=installs)
    if sel is None:
        return {'date': date_str, 'status': 'NO_CLEAN_DEPTH'}

    if not (
        sel['has_rth']
        and sel['rth_gaps_gt_60s'] <= E1A.CONFIG['max_gaps_gt_60s']
        and sel['rth_missing_open_s'] is not None
        and sel['rth_missing_open_s'] <= E1A.CONFIG['max_missing_open_s']
        and sel['rth_missing_close_s'] is not None
        and sel['rth_missing_close_s'] <= E1A.CONFIG['max_missing_close_s']
    ):
        return {'date': date_str, 'status': 'COVERAGE_FAIL', 'meta': sel}

    if overwrite or not (os.path.exists(build_p) and os.path.exists(bbo_p)):
        from reconstruct_stage0 import build_bbo_and_ofi  # noqa: E402
        bbo, ofi, stats = build_bbo_and_ofi(sel['filepath'])
        pq.write_table(pa.table(bbo), bbo_p + '.tmp', compression='snappy')
        pq.write_table(pa.table(ofi), ofi_p + '.tmp', compression='snappy')
        os.replace(bbo_p + '.tmp', bbo_p)
        os.replace(ofi_p + '.tmp', ofi_p)
        chk = _scale_check_bbo(date_str, bbo, sel['contract'], paths['ticks_dir'])
        bj = {
            'date': date_str,
            'contract': sel['contract'],
            'install': sel['install'],
            'src': sel['filepath'],
            'has_rth': sel['has_rth'],
            'rth_gaps_gt_60s': sel['rth_gaps_gt_60s'],
            'rth_missing_open_s': sel['rth_missing_open_s'],
            'rth_missing_close_s': sel['rth_missing_close_s'],
            'price_scale': detect_price_scale(sel['filepath']),
            **chk,
            **stats,
        }
        store.atomic_write(build_p, lambda tmp: json.dump(bj, open(tmp, 'w'), indent=1))
        del bbo, ofi
    else:
        with open(build_p) as f:
            bj = json.load(f)

    if bj.get('scale_check') != 'OK':
        return {'date': date_str, 'status': f"SCALE_{bj.get('scale_check')}", 'scale_check': bj.get('scale_check')}

    if overwrite or not (os.path.exists(feat_p) and os.path.exists(stat_p)):
        bbo_tbl = pq.read_table(bbo_p)
        tr_tbl = pq.read_table(tick_p, columns=['ts_us', 'price'])
        df_feat, stats_s1 = fs1.compute_features_and_stats(bbo_tbl, tr_tbl, date_str)
        pq.write_table(pa.Table.from_pandas(df_feat, preserve_index=False), feat_p + '.tmp', compression='snappy')
        os.replace(feat_p + '.tmp', feat_p)
        store.atomic_write(stat_p, lambda tmp: json.dump(stats_s1, open(tmp, 'w'), indent=1))
    else:
        with open(stat_p) as f:
            stats_s1 = json.load(f)

    return {
        'date': date_str,
        'status': 'BUILT',
        'scale_check': bj.get('scale_check'),
        'has_rth': bj.get('has_rth'),
        'rows': stats_s1.get('rows'),
        'no_valid_state_secs': stats_s1.get('no_valid_state_secs'),
    }


def list_candidate_forward_dates(paths, installs=DEPTH_INSTALLS):
    """Discover all dates >= FORWARD_START that have either built feat1s or a tick+depth file."""
    dates = set()
    for p in glob.glob(os.path.join(paths['feat_dir'], 'feat_*.parquet')):
        d = os.path.basename(p)[5:15]
        if d >= FORWARD_START:
            dates.add(d)
    for _, ddir in installs:
        if not os.path.isdir(ddir):
            continue
        for fp in glob.glob(os.path.join(ddir, 'NQ*.depth')):
            parts = os.path.basename(fp).rsplit('.', 2)
            if len(parts) == 3 and parts[2] == 'depth':
                d = parts[1]
                if d >= FORWARD_START:
                    dates.add(d)
    return sorted(dates)


def select_clean_forward_dates(paths, dates=None):
    """Outcome-blind clean forward date filter (prereg section 2)."""
    mn = pd.read_parquet(paths['minutes_parquet'])
    bad, unsafe, roll, thin = E1.exclusions(mn)
    excl = bad | unsafe | roll | thin

    cand = sorted(d for d in (dates if dates is not None else list_candidate_forward_dates(paths)) if d >= FORWARD_START)
    clean = []
    skipped = {}
    for d in cand:
        if SEALED_START <= d <= SEALED_END:
            skipped[d] = 'SEALED'
            continue
        if d in excl:
            skipped[d] = 'EXCL_MSM'
            continue
        bp = os.path.join(paths['bbo_dir'], f'build_{d}.json')
        fp = os.path.join(paths['feat_dir'], f'feat_{d}.parquet')
        sp = os.path.join(paths['feat_dir'], f'stats_{d}.json')
        tp = os.path.join(paths['ticks_dir'], f'{d}.parquet')
        if not (os.path.exists(bp) and os.path.exists(fp) and os.path.exists(sp) and os.path.exists(tp)):
            skipped[d] = 'MISSING_FILES'
            continue
        with open(bp) as f:
            bj = json.load(f)
        if not (bj.get('has_rth') is True and bj.get('scale_check') == 'OK'):
            skipped[d] = f"BBO_{bj.get('scale_check')}"
            continue
        if (
            bj.get('rth_gaps_gt_60s', 0) > E1A.CONFIG['max_gaps_gt_60s']
            or (bj.get('rth_missing_open_s') is not None and bj['rth_missing_open_s'] > E1A.CONFIG['max_missing_open_s'])
            or (bj.get('rth_missing_close_s') is not None and bj['rth_missing_close_s'] > E1A.CONFIG['max_missing_close_s'])
        ):
            skipped[d] = 'COVERAGE'
            continue
        with open(sp) as f:
            sj = json.load(f)
        if sj.get('rows') != E1A.CONFIG['expected_feat_rows'] or sj.get('no_valid_state_secs') != 0:
            skipped[d] = 'INVALID_FEAT1S'
            continue
        clean.append(d)
    return clean, skipped


# ---------------------------------------------------------------------------
# Self-retraining model: Gen 0 fixed-sign prior + Weekly Expanding Ridge
# ---------------------------------------------------------------------------
def _default_model_state():
    return {
        'gen': 0,
        'trained_through': None,
        'n_train_days': 0,
        'updated_at_utc': None,
        'models': {
            '60': {'alpha': None, 'rms': list(PRIOR_FALLBACK_RMS), 'coef': [1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0]},
            '300': {'alpha': None, 'rms': list(PRIOR_FALLBACK_RMS), 'coef': [1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0]},
        },
    }


def load_current_model(paths):
    mp = os.path.join(paths['models_dir'], 'current_model.json')
    if os.path.exists(mp):
        with open(mp) as f:
            return json.load(f)
    return _default_model_state()


def predict_from_model_spec(spec, X):
    """Zero-intercept linear prediction on RMS-scaled X: exact mirror oddness f(-X) = -f(X)."""
    rms = np.maximum(np.asarray(spec['rms'], dtype=np.float64), 1e-6)
    coef = np.asarray(spec['coef'], dtype=np.float64)
    out = np.full(len(X), np.nan, dtype=np.float64)
    ok = np.all(np.isfinite(X), axis=1)
    if np.any(ok):
        out[ok] = (X[ok] / rms) @ coef
    return out


def _causal_prior_rms(prior_pred_dfs, horizon_s):
    """Outcome-blind RMS scale over prior scored days' feature values (fallback PRIOR_FALLBACK_RMS)."""
    if not prior_pred_dfs:
        return list(PRIOR_FALLBACK_RMS)
    col_valid = f'valid_{horizon_s}'
    chunks = []
    for df in prior_pred_dfs[-E1A.CONFIG['ofi_lookback_days']:]:
        m = df[col_valid].to_numpy(dtype=bool)
        if np.any(m):
            chunks.append(df.loc[m, FEATURE_COLS].to_numpy(dtype=np.float64))
    if not chunks:
        return list(PRIOR_FALLBACK_RMS)
    arr = np.vstack(chunks)
    ok = np.all(np.isfinite(arr), axis=1)
    if not np.any(ok):
        return list(PRIOR_FALLBACK_RMS)
    rms = np.sqrt(np.mean(arr[ok] ** 2, axis=0))
    return [float(max(v, 1e-6)) for v in rms]


def fit_ridge_horizon(joined_pairs, horizon_s):
    """Fit zero-intercept Ridge via date-grouped inner CV on expanding 2026-11-18+ joined sessions."""
    frames = []
    y_col = f'delta_mid_{horizon_s}'
    v_col = f'valid_{horizon_s}'
    for pred_df, out_df in joined_pairs:
        m = pred_df[v_col].to_numpy(dtype=bool) & np.isfinite(out_df[y_col].to_numpy(dtype=np.float64))
        for c in FEATURE_COLS:
            m &= np.isfinite(pred_df[c].to_numpy(dtype=np.float64))
        if not np.any(m):
            continue
        sub = pred_df.loc[m, ['date'] + FEATURE_COLS].copy()
        sub['y'] = out_df.loc[m, y_col].to_numpy(dtype=np.float64)
        frames.append(sub)

    if not frames:
        raise ValueError(f'No valid training rows for T={horizon_s}')
    T = pd.concat(frames, ignore_index=True)
    dates = sorted(T['date'].unique())
    X = T[FEATURE_COLS].to_numpy(dtype=np.float64)
    y = T['y'].to_numpy(dtype=np.float64)
    rms = np.maximum(np.sqrt(np.mean(X ** 2, axis=0)), 1e-6)
    Xs = X / rms

    k_folds = 3 if len(dates) < 10 else 5
    splits = []
    for test_dates, emb_dates in cv.outer_folds(dates, k=min(k_folds, len(dates))):
        te = T['date'].isin(test_dates).to_numpy()
        trn = ~T['date'].isin(test_dates | emb_dates).to_numpy()
        if np.any(trn) and np.any(te):
            splits.append((trn, te))

    best_alpha = RIDGE_ALPHAS[1]
    if splits:
        best_loss = np.inf
        for alpha in RIDGE_ALPHAS:
            sse, n_tot = 0.0, 0
            for trn, te in splits:
                m = Ridge(alpha=alpha, fit_intercept=False).fit(Xs[trn], y[trn])
                pred = m.predict(Xs[te])
                sse += float(np.sum((pred - y[te]) ** 2))
                n_tot += int(te.sum())
            mse = sse / max(n_tot, 1)
            if mse < best_loss:
                best_loss = mse
                best_alpha = float(alpha)

    final_m = Ridge(alpha=best_alpha, fit_intercept=False).fit(Xs, y)
    return {
        'alpha': float(best_alpha),
        'rms': [float(v) for v in rms],
        'coef': [float(v) for v in final_m.coef_],
    }


def maybe_refit_model(paths, force=False):
    """Weekly expanding refit on joined 2026-11-18+ sessions only. Returns (model_state, did_refit)."""
    os.makedirs(paths['models_dir'], exist_ok=True)
    cur = load_current_model(paths)
    pred_files = sorted(glob.glob(os.path.join(paths['out_dir'], 'pred_*.parquet')))
    joined = []
    for pf in pred_files:
        d = os.path.basename(pf)[5:15]
        assert_forward_date(d)
        of = os.path.join(paths['out_dir'], f'outcomes_{d}.parquet')
        if os.path.exists(of):
            joined.append((d, pq.read_table(pf).to_pandas(), pq.read_table(of).to_pandas()))

    n_joined = len(joined)
    if n_joined < REFIT_MIN_DAYS:
        return cur, False
    if not force and (n_joined - int(cur.get('n_train_days', 0))) < REFIT_STEP_DAYS:
        return cur, False

    new_gen = int(cur.get('gen', 0)) + 1
    trained_through = joined[-1][0]
    pairs = [(p, o) for _, p, o in joined]
    m60 = fit_ridge_horizon(pairs, 60)
    m300 = fit_ridge_horizon(pairs, 300)

    new_state = {
        'gen': new_gen,
        'trained_through': trained_through,
        'n_train_days': n_joined,
        'updated_at_utc': datetime.datetime.now(UTC).isoformat(timespec='seconds'),
        'models': {'60': m60, '300': m300},
    }

    gen_p = os.path.join(paths['models_dir'], f'model_gen_{new_gen}.json')
    cur_p = os.path.join(paths['models_dir'], 'current_model.json')
    hist_p = os.path.join(paths['models_dir'], 'history.json')
    store.atomic_write(gen_p, lambda tmp: json.dump(new_state, open(tmp, 'w'), indent=2))
    store.atomic_write(cur_p, lambda tmp: json.dump(new_state, open(tmp, 'w'), indent=2))

    hist = []
    if os.path.exists(hist_p):
        with open(hist_p) as f:
            hist = json.load(f)
    hist.append(new_state)
    store.atomic_write(hist_p, lambda tmp: json.dump(hist, open(tmp, 'w'), indent=2))
    return new_state, True


# ---------------------------------------------------------------------------
# Outcome-blind scoring -> pred_<date>.parquet
# ---------------------------------------------------------------------------
def _causal_decile_thresholds(prior_scores_list):
    """Causal P10 / P90 from trailing up to 20 prior days' scores (min 3 prior days)."""
    win = [np.asarray(a, dtype=np.float64) for a in prior_scores_list[-DECILE_LOOKBACK_DAYS:]]
    win = [a[np.isfinite(a)] for a in win if np.any(np.isfinite(a))]
    if len(win) < DECILE_MIN_PRIOR_DAYS:
        return float('nan'), float('nan')
    pool = np.concatenate(win)
    return float(np.percentile(pool, 10)), float(np.percentile(pool, 90))


def _assign_decile_sides(scores, p10, p90):
    s = np.asarray(scores, dtype=np.float64)
    if not (np.isfinite(p10) and np.isfinite(p90)):
        return np.zeros(len(s), dtype=np.int8)
    side = np.where(s >= p90, 1, np.where(s <= p10, -1, 0))
    side[~np.isfinite(s)] = 0
    return side.astype(np.int8)


def score_forward_dates(clean_dates, paths, target_dates=None, overwrite=False):
    """Score unscored clean forward dates outcome-blindly using CURRENT model.

    Strictly loads ONLY BLIND_FEAT_COLS (never bid_px/ask_px).
    """
    os.makedirs(paths['out_dir'], exist_ok=True)
    clean_dates = sorted(clean_dates)
    assert all(d >= FORWARD_START for d in clean_dates)

    todo = []
    for d in clean_dates:
        if target_dates is not None and d not in target_dates:
            continue
        pf = os.path.join(paths['out_dir'], f'pred_{d}.parquet')
        if overwrite or not os.path.exists(pf):
            todo.append(d)
    if not todo:
        return []

    g = E1A.full_grid()
    n60 = E1A.grid_len(60)
    n300 = E1A.grid_len(300)

    # Load outcome-blind inputs up to max(todo) for causal OFI_30s normalization
    max_d = max(todo)
    dates_needed = [d for d in clean_dates if d <= max_d]
    raw_list, sf_list, rth_starts, tr_list = [], [], [], []
    for d in dates_needed:
        ft = pq.read_table(os.path.join(paths['feat_dir'], f'feat_{d}.parquet'), columns=BLIND_FEAT_COLS).to_pandas()
        assert len(ft) == E1A.CONFIG['expected_feat_rows'], f'{d}: {len(ft)} rows'
        rth_starts.append(int(ft['sec_utc'].iloc[0]))
        r = E1A.compute_raw_day_features(ft)
        raw_list.append(r)
        sf_list.append(r['stall_free_30'])
        tk = pq.read_table(os.path.join(paths['ticks_dir'], f'{d}.parquet'), columns=['ts_us', 'size', 'side']).to_pandas()
        tr_list.append(E1A.compute_tr_imb_30s(tk, rth_starts[-1], g))
        del ft, tk

    ofi_30_all = E1A.normalize_ofi_causal(dates_needed, [r['ofi_30_raw'] for r in raw_list], sf_list, g, win_s=30)

    # Pre-load prior prediction files in chronological order for causal RMS + P10/P90 thresholds
    prior_dfs = {}
    for pf in sorted(glob.glob(os.path.join(paths['out_dir'], 'pred_*.parquet'))):
        pd_date = os.path.basename(pf)[5:15]
        if pd_date < max_d:
            prior_dfs[pd_date] = pq.read_table(pf).to_pandas()

    cur_model = load_current_model(paths)
    written = []
    date_to_idx = {d: idx for idx, d in enumerate(dates_needed)}

    for d in todo:
        assert_forward_date(d)
        tt = cur_model.get('trained_through')
        if tt is not None and tt >= d:
            raise RuntimeError(f'CAUSALITY REFUSED: model trained_through={tt} cannot score date={d}')

        di = date_to_idx[d]
        sf_g = raw_list[di]['stall_free_30'][g]
        ofi = np.where(sf_g, ofi_30_all[di], np.nan)
        mp_mid = np.where(sf_g, raw_list[di]['mp_mid_30s'][g], np.nan)
        mp_last = np.where(sf_g, raw_list[di]['mp_last_30s'][g], np.nan)
        tr_imb = tr_list[di]

        ok_base = np.isfinite(ofi) & np.isfinite(mp_mid) & np.isfinite(mp_last) & np.isfinite(tr_imb)
        valid_60 = ok_base & (np.arange(len(g)) < n60)
        valid_300 = ok_base & (np.arange(len(g)) < n300)

        if int(valid_60.sum()) < E1A.CONFIG['min_valid_pts_per_day']:
            raise RuntimeError(f'{d}: only {int(valid_60.sum())} valid pts < {E1A.CONFIG["min_valid_pts_per_day"]}')

        X = np.column_stack([ofi, mp_mid, mp_last])
        prior_list = [prior_dfs[pd_d] for pd_d in sorted(prior_dfs) if pd_d < d]

        spec60 = dict(cur_model['models']['60'])
        spec300 = dict(cur_model['models']['300'])
        if cur_model['gen'] == 0:
            spec60['rms'] = _causal_prior_rms(prior_list, 60)
            spec300['rms'] = _causal_prior_rms(prior_list, 300)

        sc60 = np.where(valid_60, predict_from_model_spec(spec60, X), np.nan)
        sc300 = np.where(valid_300, predict_from_model_spec(spec300, X), np.nan)

        p10_60, p90_60 = _causal_decile_thresholds([df.loc[df['valid_60'], 'score_60'].to_numpy() for df in prior_list])
        p10_300, p90_300 = _causal_decile_thresholds([df.loc[df['valid_300'], 'score_300'].to_numpy() for df in prior_list])
        side_60 = _assign_decile_sides(sc60, p10_60, p90_60)
        side_300 = _assign_decile_sides(sc300, p10_300, p90_300)

        out_df = pd.DataFrame({
            'date': d,
            'grid_idx': g,
            'sec_utc': rth_starts[di] + g,
            'OFI_30s': ofi,
            'mp_mid_30s': mp_mid,
            'mp_last_30s': mp_last,
            'tr_imb_30s': tr_imb,
            'valid_60': valid_60,
            'valid_300': valid_300,
            'score_60': sc60,
            'score_300': sc300,
            'p10_60': np.full(len(g), p10_60, dtype=np.float64),
            'p90_60': np.full(len(g), p90_60, dtype=np.float64),
            'side_60': side_60,
            'p10_300': np.full(len(g), p10_300, dtype=np.float64),
            'p90_300': np.full(len(g), p90_300, dtype=np.float64),
            'side_300': side_300,
            'model_gen': int(cur_model['gen']),
            'trained_through': cur_model.get('trained_through') or '',
            'predicted_at_utc': datetime.datetime.now(UTC).isoformat(timespec='seconds'),
        })

        pf = os.path.join(paths['out_dir'], f'pred_{d}.parquet')
        pq.write_table(pa.Table.from_pandas(out_df, preserve_index=False), pf + '.tmp', compression='snappy')
        os.replace(pf + '.tmp', pf)
        prior_dfs[d] = out_df
        written.append(d)

    return written


# ---------------------------------------------------------------------------
# Next-night separate outcome join -> outcomes_<date>.parquet
# ---------------------------------------------------------------------------
def join_outcomes_before(paths, before_date, overwrite=False, exclude_dates=None):
    """Separate next-night step: join future mid-price outcomes ONLY for existing pred_<d>.parquet with d < before_date."""
    g = E1A.full_grid()
    n60 = E1A.grid_len(60)
    n300 = E1A.grid_len(300)
    joined = []
    excl_set = set(exclude_dates or ())

    for pf in sorted(glob.glob(os.path.join(paths['out_dir'], 'pred_*.parquet'))):
        d = os.path.basename(pf)[5:15]
        assert_forward_date(d)
        if d in excl_set:
            continue
        if before_date is not None and d >= before_date:
            continue
        of = os.path.join(paths['out_dir'], f'outcomes_{d}.parquet')
        if not overwrite and os.path.exists(of):
            continue
        fp = os.path.join(paths['feat_dir'], f'feat_{d}.parquet')
        if not os.path.exists(fp):
            continue

        bbo_df = pq.read_table(fp, columns=['bid_px', 'ask_px']).to_pandas()
        bp = bbo_df['bid_px'].to_numpy(dtype=np.float64)
        ap = bbo_df['ask_px'].to_numpy(dtype=np.float64)
        mid = E1A.mid_series_from_bbo(bbo_df)
        spread_1s = ap - bp

        r30 = E1A.compute_mid_returns(mid, g, E1A.CONFIG['control_ret_short_s'])
        r300 = E1A.compute_mid_returns(mid, g, E1A.CONFIG['control_ret_long_s'])

        dm60 = np.full(len(g), np.nan, dtype=np.float64)
        dm60[:n60] = E1A.compute_delta_mid(mid, g[:n60], DELAY_S, 60)

        dm300 = np.full(len(g), np.nan, dtype=np.float64)
        dm300[:n300] = E1A.compute_delta_mid(mid, g[:n300], DELAY_S, 300)

        sp_ent = spread_1s[g + DELAY_S - 1]
        sp_ex60 = np.full(len(g), np.nan, dtype=np.float64)
        sp_ex60[:n60] = spread_1s[g[:n60] + DELAY_S + 60 - 1]
        sp_ex300 = np.full(len(g), np.nan, dtype=np.float64)
        sp_ex300[:n300] = spread_1s[g[:n300] + DELAY_S + 300 - 1]

        fin_mid = mid[1:][np.isfinite(mid[1:])]
        rth_range_pts = float(np.max(fin_mid) - np.min(fin_mid)) if len(fin_mid) else np.nan

        out_df = pd.DataFrame({
            'date': d,
            'grid_idx': g,
            'r_mid_30s': r30,
            'r_mid_300s': r300,
            'delta_mid_60': dm60,
            'delta_mid_300': dm300,
            'spread_entry_pts': sp_ent,
            'spread_exit_60_pts': sp_ex60,
            'spread_exit_300_pts': sp_ex300,
            'rth_range_pts': np.full(len(g), rth_range_pts, dtype=np.float64),
            'joined_at_utc': datetime.datetime.now(UTC).isoformat(timespec='seconds'),
        })
        pq.write_table(pa.Table.from_pandas(out_df, preserve_index=False), of + '.tmp', compression='snappy')
        os.replace(of + '.tmp', of)
        joined.append(d)
    return joined


# ---------------------------------------------------------------------------
# Blind counts & learning-curve status (ZERO OOS IC or P&L before --read)
# ---------------------------------------------------------------------------
def build_blind_counts(paths, read_verdict=None):
    """Build strictly outcome-blind counts + learning-curve generation status."""
    pred_files = sorted(glob.glob(os.path.join(paths['out_dir'], 'pred_*.parquet')))
    n_sessions = len(pred_files)
    n_joined = sum(
        1 for pf in pred_files
        if os.path.exists(os.path.join(paths['out_dir'], f'outcomes_{os.path.basename(pf)[5:15]}.parquet'))
    )
    total_preds = 0
    gens_seen = []
    last_session = None
    for pf in pred_files:
        d = os.path.basename(pf)[5:15]
        last_session = d
        tbl = pq.read_table(pf, columns=['valid_60', 'model_gen'])
        v = tbl['valid_60'].to_numpy()
        total_preds += int(np.sum(v))
        g_vals = tbl['model_gen'].to_numpy()
        if len(g_vals):
            gens_seen.append(int(g_vals[0]))

    cur = load_current_model(paths)
    gen = int(cur.get('gen', 0))
    trained_days = int(cur.get('n_train_days', 0))
    next_refit_at = REFIT_MIN_DAYS if gen == 0 else trained_days + REFIT_STEP_DAYS
    ready_for_read = bool(n_sessions >= TARGET_SESSIONS or (last_session is not None and last_session >= CAP_DATE))

    if read_verdict is not None:
        lc_status = f'READ DONE: {read_verdict}'
    elif n_sessions == 0:
        lc_status = 'awaiting first forward session'
    elif gen == 0:
        lc_status = f'gen 0 prior ({n_joined}/{REFIT_MIN_DAYS} joined for 1st refit)'
    else:
        lc_status = f'gen {gen} (refit @{trained_days}d, next @{next_refit_at}d)'

    entry = {
        'prereg': PREREG_REL,
        'since': FORWARD_START,
        'cap_date': CAP_DATE,
        'sessions': n_sessions,
        'joined_sessions': n_joined,
        'target_sessions': TARGET_SESSIONS,
        'predictions': total_preds,
        'refit_gen': gen,
        'trained_days': trained_days,
        'trained_through': cur.get('trained_through'),
        'next_refit_at': next_refit_at,
        'generations_scored': sorted(set(gens_seen)),
        'learning_curve_status': lc_status,
        'last_session': last_session,
        'ready_for_read': ready_for_read,
        'read_verdict': read_verdict,
        'updated': datetime.datetime.now(UTC).isoformat(timespec='seconds'),
    }

    os.makedirs(paths['out_dir'], exist_ok=True)
    store.atomic_write(paths['blind_counts_path'], lambda tmp: json.dump(entry, open(tmp, 'w'), indent=2))

    cp = paths['counts_path']
    os.makedirs(os.path.dirname(os.path.abspath(cp)), exist_ok=True)
    payload = {}
    if os.path.exists(cp):
        with open(cp) as f:
            try:
                payload = json.load(f)
            except Exception:
                payload = {}
        if not isinstance(payload, dict):
            payload = {}
    payload['msmHead2Forward'] = entry
    store.atomic_write(cp, lambda tmp: json.dump(payload, open(tmp, 'w'), indent=1))
    return entry


# ---------------------------------------------------------------------------
# Cost-aware paper P&L, learning curve, MDE & PASS/RETIRE evaluation
# ---------------------------------------------------------------------------
def compute_cost_aware_pnl(
    scores_days,
    delta_days,
    sides_days,
    grid_idx,
    T_s,
    spread_entry_days=None,
    spread_exit_days=None,
    band=LIVE_BAND_15S,
    n_boot=10000,
    seed=20261118,
):
    """Compute 1 MNQ cost-aware paper P&L ($2 RT + LIVE slippage band) on causal top/bottom decile signals.

    Also computes chronological halves, non-overlapping 1-at-a-time trade replay,
    and NQ BBO-crossing sensitivity.
    """
    n_days = len(scores_days)
    slip_pts = band.slip(True)  # 1 tick = 0.25 pt per side -> 0.50 pt RT = $1.00/RT + $2.00 comm = $3.00/RT
    daily_means = np.full(n_days, np.nan, dtype=np.float64)
    daily_nonov = np.full(n_days, np.nan, dtype=np.float64)
    daily_bbo = np.full(n_days, np.nan, dtype=np.float64)
    daily_counts = np.zeros(n_days, dtype=np.int64)
    daily_nonov_counts = np.zeros(n_days, dtype=np.int64)
    min_step_s = int(band.delay_s) + int(T_s)

    for d in range(n_days):
        s = np.asarray(sides_days[d], dtype=np.int8)
        dm = np.asarray(delta_days[d], dtype=np.float64)
        ok = (s != 0) & np.isfinite(dm)
        if not np.any(ok):
            continue
        s_ok = s[ok].astype(np.float64)
        dm_ok = dm[ok]
        # LIVE band: entry_px = mid_entry + side * slip_pts, exit_px = mid_exit - side * slip_pts
        net_usd = (
            s_ok * dm_ok * fills.DOLLARS_PER_POINT
            - 2.0 * slip_pts * fills.DOLLARS_PER_POINT
            - fills.COMMISSION_RT
        )
        daily_means[d] = float(np.mean(net_usd))
        daily_counts[d] = int(len(net_usd))

        # Non-overlapping 1-at-a-time trade replay
        g_ok = grid_idx[ok]
        last_exit_s = -10**9
        nov_pnls = []
        for idx_k, sec_k in enumerate(g_ok):
            if int(sec_k) >= last_exit_s:
                nov_pnls.append(net_usd[idx_k])
                last_exit_s = int(sec_k) + min_step_s
        if nov_pnls:
            daily_nonov[d] = float(np.mean(nov_pnls))
            daily_nonov_counts[d] = len(nov_pnls)

        if spread_entry_days is not None and spread_exit_days is not None:
            sp_e = np.asarray(spread_entry_days[d], dtype=np.float64)[ok]
            sp_x = np.asarray(spread_exit_days[d], dtype=np.float64)[ok]
            ok_sp = np.isfinite(sp_e) & np.isfinite(sp_x)
            if np.any(ok_sp):
                bbo_usd = s_ok[ok_sp] * dm_ok[ok_sp] * fills.DOLLARS_PER_POINT - 0.5 * (sp_e[ok_sp] + sp_x[ok_sp]) * fills.DOLLARS_PER_POINT - fills.COMMISSION_RT
                daily_bbo[d] = float(np.mean(bbo_usd))

    half = n_days // 2
    m_h1 = np.zeros(n_days, dtype=bool)
    m_h1[:half] = True
    m_h2 = ~m_h1

    def _boot_stat(vec):
        ok_v = np.isfinite(vec)
        if ok_v.sum() < 2:
            m = float(np.nanmean(vec)) if np.any(ok_v) else float('nan')
            return {'mean': m, 'ci95': [float('nan'), float('nan')], 'se': float('nan'), 'n_days': int(ok_v.sum())}
        vals = vec[ok_v]
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, len(vals), size=(n_boot, len(vals)))
        bs = vals[idx].mean(axis=1)
        return {
            'mean': float(np.mean(vals)),
            'ci95': [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
            'se': float(np.std(bs, ddof=1)),
            'n_days': int(len(vals)),
        }

    overall = _boot_stat(daily_means)
    h1_vals = daily_means[m_h1]
    h2_vals = daily_means[m_h2]
    h1_mean = float(np.nanmean(h1_vals)) if np.any(np.isfinite(h1_vals)) else float('nan')
    h2_mean = float(np.nanmean(h2_vals)) if np.any(np.isfinite(h2_vals)) else float('nan')

    return {
        'mean_usd': overall['mean'],
        'ci95_usd': overall['ci95'],
        'se_usd': overall['se'],
        'n_active_days': overall['n_days'],
        'n_signals': int(daily_counts.sum()),
        'half1_usd': h1_mean,
        'half2_usd': h2_mean,
        'daily_means': [None if not np.isfinite(x) else float(x) for x in daily_means],
        'nonoverlap': {
            **_boot_stat(daily_nonov),
            'n_trades': int(daily_nonov_counts.sum()),
        },
        'bbo_spread_sensitivity': _boot_stat(daily_bbo) if spread_entry_days is not None else None,
        'friction_rt_usd': float(2.0 * slip_pts * fills.DOLLARS_PER_POINT + fills.COMMISSION_RT),
    }


def _causal_sides_for_feature(feat_days):
    """Compute causal prior-day P10/P90 trade sides for a single raw feature series."""
    sides = []
    hist = []
    for f in feat_days:
        p10, p90 = _causal_decile_thresholds(hist)
        sides.append(_assign_decile_sides(f, p10, p90))
        hist.append(f[np.isfinite(f)])
    return sides


def compute_learning_curve(dates, gens, rho_day_vec, pnl_daily_vec, n_boot=2000, seed=20261118):
    """IC and cost-aware P&L grouped by refit generation so improvement as data grows is explicit."""
    out = []
    gens_arr = np.asarray(gens, dtype=int)
    rho_arr = np.asarray(rho_day_vec, dtype=np.float64)
    pnl_arr = np.asarray([np.nan if v is None else float(v) for v in pnl_daily_vec], dtype=np.float64)

    for g in sorted(set(int(x) for x in gens_arr)):
        m = gens_arr == g
        gd = [d for d, flag in zip(dates, m) if flag]
        r_vals = rho_arr[m]
        r_fin = r_vals[np.isfinite(r_vals)]
        p_vals = pnl_arr[m]
        p_fin = p_vals[np.isfinite(p_vals)]
        if len(r_fin) >= 2:
            rng = np.random.default_rng(seed + g)
            idx = rng.integers(0, len(r_fin), size=(n_boot, len(r_fin)))
            bs = r_fin[idx].mean(axis=1)
            se = float(np.std(bs, ddof=1))
            ci = [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]
        else:
            se, ci = float('nan'), [float('nan'), float('nan')]
        out.append({
            'gen': g,
            'n_days': int(m.sum()),
            'date_from': gd[0],
            'date_to': gd[-1],
            'rho_day': float(np.mean(r_fin)) if len(r_fin) else float('nan'),
            'rho_se': se,
            'rho_ci95': ci,
            'pnl_net_usd': float(np.mean(p_fin)) if len(p_fin) else float('nan'),
            'n_pnl_days': int(len(p_fin)),
        })
    return out


def pass_check_forward(cell_res):
    """Prereg section 7 PASS rule: day-block CI of IC > 0 (Holm < 0.05) AND cost-aware P&L > 0 in both halves."""
    b1 = cell_res['boot_1d']
    sg = cell_res['subgroups']
    pc = cell_res['placebo_circ']
    pnl = cell_res['cost_pnl']

    def _pos(v):
        return bool(v is not None and np.isfinite(v) and v > 0.0)

    g1 = bool(cell_res['p_holm'] is not None and cell_res['p_holm'] < 0.05 and _pos(b1['rho_day']['ci95'][0]))
    g2 = bool(_pos(pnl['mean_usd']) and _pos(pnl['half1_usd']) and _pos(pnl['half2_usd']))
    g3_partial = bool(_pos(b1['rho_pday']['ci95'][0]))
    g3_halves = bool(_pos(sg['rho_half1']) and _pos(sg['rho_half2']))
    if pc is None:
        g4_placebo = None
    else:
        thr = max(pc['rho_day_q95'], pc['rho_day_mean'] + 2.0 * pc['rho_day_sd'])
        g4_placebo = bool(np.isfinite(thr) and b1['rho_day']['obs'] > thr)

    gates = {
        'G1_holm_ic': g1,
        'G2_cost_pnl_both_halves': g2,
        'G3_ic_halves': g3_halves,
        'G3_partial_ic': g3_partial,
        'G4_placebo': g4_placebo,
    }
    passed = all(v for v in gates.values() if v is not None)
    return passed, gates


def evaluate_forward_dataset(
    dates,
    pred_dfs,
    out_dfs,
    n_boot=10000,
    run_placebo=True,
    n_placebo=200,
):
    """Evaluate all 8 registered cells, cost-aware P&L, learning curve, MDE, and co-025 verdict."""
    g = E1A.full_grid()
    cells = {}
    raw_p = []
    keys = []
    price_scales = {d: 1.0 for d in dates}

    adr_vals = [float(o['rth_range_pts'].iloc[0]) for o in out_dfs if 'rth_range_pts' in o and np.isfinite(o['rth_range_pts'].iloc[0])]
    adr20 = float(np.median(adr_vals[-20:])) if adr_vals else float('nan')
    co025_bar_pts = 0.015 * adr20 if np.isfinite(adr20) else float('nan')

    for T in HORIZONS_S:
        n_T = E1A.grid_len(T)
        g_T = g[:n_T]
        v_col = f'valid_{T}'
        y_col = f'delta_mid_{T}'
        sc_col = f'score_{T}'
        side_col = f'side_{T}'
        sp_exit_col = f'spread_exit_{T}_pts'

        y_days, Z_days, gens_days = [], [], []
        sp_e_days, sp_x_days = [], []
        feat_map = {fn: [] for fn in FEATURE_COLS + ['H2_MODEL']}
        model_sides = []

        for p_df, o_df in zip(pred_dfs, out_dfs):
            v = p_df[v_col].to_numpy(dtype=bool)[:n_T]
            y = np.where(v, o_df[y_col].to_numpy(dtype=np.float64)[:n_T], np.nan)
            Z = np.column_stack([
                o_df['r_mid_30s'].to_numpy(dtype=np.float64)[:n_T],
                o_df['r_mid_300s'].to_numpy(dtype=np.float64)[:n_T],
                p_df['tr_imb_30s'].to_numpy(dtype=np.float64)[:n_T],
            ])
            y_days.append(y)
            Z_days.append(Z)
            gens_days.append(int(p_df['model_gen'].iloc[0]))
            sp_e_days.append(o_df['spread_entry_pts'].to_numpy(dtype=np.float64)[:n_T] if 'spread_entry_pts' in o_df else np.full(n_T, np.nan))
            sp_x_days.append(o_df[sp_exit_col].to_numpy(dtype=np.float64)[:n_T] if sp_exit_col in o_df else np.full(n_T, np.nan))
            for fn in FEATURE_COLS:
                feat_map[fn].append(np.where(v, p_df[fn].to_numpy(dtype=np.float64)[:n_T], np.nan))
            feat_map['H2_MODEL'].append(np.where(v, p_df[sc_col].to_numpy(dtype=np.float64)[:n_T], np.nan))
            model_sides.append(np.where(v, p_df[side_col].to_numpy(dtype=np.int8)[:n_T], 0))

        for feat in FEATURE_COLS + ['H2_MODEL']:
            f_days = feat_map[feat]
            sides_days = model_sides if feat == 'H2_MODEL' else _causal_sides_for_feature(f_days)
            pre = E1A.compute_cell_precomputed(f_days, y_days, Z_days)
            b1 = E1A.circular_block_bootstrap(pre, nb=n_boot, block_days=1, seed=E1A.CONFIG['boot_seed'])
            b5 = E1A.circular_block_bootstrap(pre, nb=n_boot, block_days=5, seed=E1A.CONFIG['boot5_seed'])
            pc = None
            if run_placebo:
                pc = E1A.placebo_circular_shift(
                    f_days, y_days, Z_days,
                    grid_step_s=E1A.CONFIG['grid_step_s'],
                    min_shift_s=E1A.CONFIG['placebo_min_shift_s'],
                    M=n_placebo, seed=E1A.CONFIG['placebo_circ_seed'], nb=min(n_boot, 2000),
                )
            sg = E1A.compute_subgroup_diagnostics(dates, price_scales, pre['rho_day_vec'])
            dec = E1A.compute_decile_spread(f_days, y_days)
            cost_pnl = compute_cost_aware_pnl(
                f_days, y_days, sides_days, g_T, T,
                spread_entry_days=sp_e_days, spread_exit_days=sp_x_days,
                n_boot=n_boot, seed=E1A.CONFIG['boot_seed'],
            )
            lc = compute_learning_curve(dates, gens_days, pre['rho_day_vec'], cost_pnl['daily_means']) if feat == 'H2_MODEL' else None

            cells[(feat, T)] = {
                'feature': feat,
                'T': T,
                'n_days': len(dates),
                'n_obs': pre['n_obs'],
                'boot_1d': b1,
                'boot_5d': b5,
                'placebo_circ': pc,
                'subgroups': sg,
                'decile': dec,
                'cost_pnl': cost_pnl,
                'learning_curve': lc,
            }
            raw_p.append(b1['rho_day']['p_one'])
            keys.append((feat, T))

    holm = E1A.holm_adjust(raw_p)
    any_pass = False
    min_mde_pts = float('inf')
    for k, ph in zip(keys, holm):
        cells[k]['p_holm'] = float(ph)
        passed, gates = pass_check_forward(cells[k])
        cells[k]['passed'] = passed
        cells[k]['gates'] = gates
        any_pass = any_pass or passed
        mde = cells[k]['decile'].get('mde_pts')
        if mde is not None and np.isfinite(mde):
            min_mde_pts = min(min_mde_pts, float(mde))

    if any_pass:
        verdict = 'PASS'
    elif np.isfinite(co025_bar_pts) and np.isfinite(min_mde_pts) and min_mde_pts <= co025_bar_pts:
        verdict = 'RETIRED (co-025 powered null #2)'
    else:
        verdict = 'PARKED (underpowered)'

    return {
        'n_days': len(dates),
        'date_from': dates[0] if dates else None,
        'date_to': dates[-1] if dates else None,
        'adr20_pts': adr20,
        'co025_bar_pts': co025_bar_pts,
        'co025_bar_usd': co025_bar_pts * fills.DOLLARS_PER_POINT if np.isfinite(co025_bar_pts) else float('nan'),
        'min_decile_mde_pts': min_mde_pts if np.isfinite(min_mde_pts) else float('nan'),
        'verdict': verdict,
        'passed': any_pass,
        'cells': cells,
    }


def log_forward_look(dates, paths):
    """Log the ONE counted FORWARD look via scripts/msm/log_look.mjs BEFORE reading real outcomes."""
    payload = {
        'family': LOOK_FAMILY,
        'dataWindow': f'head2_forward {dates[0]}..{dates[-1]} ({len(dates)} clean RTH sessions; NQ .depth + ticks)',
        'kind': 'FORWARD',
        'tests': 8,
        'label': CLAIM_SLUG,
        'claimSlug': CLAIM_SLUG,
        'script': 'scripts/msm/head2_forward.py',
        'prereg': PREREG_REL,
    }
    res = subprocess.run(
        ['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(payload)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if res.returncode != 0:
        sys.exit('LOOK NOT LOGGED, stopping: ' + res.stderr.strip())
    return json.loads(res.stdout.strip().splitlines()[-1])['id']


# ---------------------------------------------------------------------------
# Synthetic Noise & Planted Harness (zero 2026-11-18+ outcomes touched)
# ---------------------------------------------------------------------------
def _make_synth_eval_dates(n_days):
    base = datetime.date(2026, 11, 18)
    out = []
    cur = base
    while len(out) < n_days:
        if cur.weekday() < 5:
            out.append(cur.isoformat())
        cur += datetime.timedelta(days=1)
    return out


def run_synthetic_episode(inp_stage1a, day_indices, synth_dates, sigma_base, planted_rho, seed, n_boot=500, run_placebo=False):
    """Simulate full sequential forward loop (Gen 0 -> score -> next-night join -> weekly refit -> read)."""
    g = E1A.full_grid()
    n60 = E1A.grid_len(60)
    n300 = E1A.grid_len(300)

    # Compute causal OFI_30s on the chosen Stage 1a feature-valid inputs
    raw_sub = [inp_stage1a['raw'][idx] for idx in day_indices]
    ofi_30_all = E1A.normalize_ofi_causal(
        synth_dates,
        [r['ofi_30_raw'] for r in raw_sub],
        [r['stall_free_30'] for r in raw_sub],
        g, win_s=30,
    )

    mids = []
    for k in range(len(synth_dates)):
        cfg_s = dict(E1A.CONFIG, synth_sigma_base=sigma_base)
        mids.append(E1A.synth_mid_path(E1A.CONFIG['expected_feat_rows'], seed * 100003 + k, cfg=cfg_s))

    cur_model = _default_model_state()
    pred_dfs, out_dfs = [], []
    joined_pairs = []
    last_refit_n = 0

    for k, d in enumerate(synth_dates):
        idx = day_indices[k]
        sf_g = raw_sub[k]['stall_free_30'][g]
        ofi = np.where(sf_g, ofi_30_all[k], np.nan)
        mp_mid = np.where(sf_g, raw_sub[k]['mp_mid_30s'][g], np.nan)
        mp_last = np.where(sf_g, raw_sub[k]['mp_last_30s'][g], np.nan)
        tr_imb = inp_stage1a['tr_full'][idx]

        ok_base = np.isfinite(ofi) & np.isfinite(mp_mid) & np.isfinite(mp_last) & np.isfinite(tr_imb)
        valid_60 = ok_base & (np.arange(len(g)) < n60)
        valid_300 = ok_base & (np.arange(len(g)) < n300)
        X = np.column_stack([ofi, mp_mid, mp_last])

        spec60 = dict(cur_model['models']['60'])
        spec300 = dict(cur_model['models']['300'])
        if cur_model['gen'] == 0:
            spec60['rms'] = _causal_prior_rms(pred_dfs, 60)
            spec300['rms'] = _causal_prior_rms(pred_dfs, 300)

        sc60 = np.where(valid_60, predict_from_model_spec(spec60, X), np.nan)
        sc300 = np.where(valid_300, predict_from_model_spec(spec300, X), np.nan)
        p10_60, p90_60 = _causal_decile_thresholds([df.loc[df['valid_60'], 'score_60'].to_numpy() for df in pred_dfs])
        p10_300, p90_300 = _causal_decile_thresholds([df.loc[df['valid_300'], 'score_300'].to_numpy() for df in pred_dfs])

        p_df = pd.DataFrame({
            'date': d, 'grid_idx': g,
            'OFI_30s': ofi, 'mp_mid_30s': mp_mid, 'mp_last_30s': mp_last, 'tr_imb_30s': tr_imb,
            'valid_60': valid_60, 'valid_300': valid_300,
            'score_60': sc60, 'score_300': sc300,
            'side_60': _assign_decile_sides(sc60, p10_60, p90_60),
            'side_300': _assign_decile_sides(sc300, p10_300, p90_300),
            'model_gen': int(cur_model['gen']),
        })

        mid = mids[k]
        r30 = E1A.compute_mid_returns(mid, g, E1A.CONFIG['control_ret_short_s'])
        r300 = E1A.compute_mid_returns(mid, g, E1A.CONFIG['control_ret_long_s'])
        dm60 = np.full(len(g), np.nan, dtype=np.float64)
        dm60[:n60] = E1A.compute_delta_mid(mid, g[:n60], DELAY_S, 60)
        if planted_rho is not None:
            resid = E1A.planted_resid(ofi[:n60], tr_imb[:n60])
            r_p = 2.0 * np.sin(np.pi * planted_rho / 6.0)
            ok_y = np.isfinite(dm60[:n60]) & (resid != 0)
            kappa = r_p / np.sqrt(1.0 - r_p ** 2) * (np.std(dm60[:n60][ok_y]) if ok_y.sum() > 1 else 0.0)
            dm60[:n60] = dm60[:n60] + kappa * resid
        dm300 = np.full(len(g), np.nan, dtype=np.float64)
        dm300[:n300] = E1A.compute_delta_mid(mid, g[:n300], DELAY_S, 300)

        fin_mid = mid[1:][np.isfinite(mid[1:])]
        rth_rng = float(np.max(fin_mid) - np.min(fin_mid)) if len(fin_mid) else np.nan
        o_df = pd.DataFrame({
            'date': d, 'grid_idx': g, 'r_mid_30s': r30, 'r_mid_300s': r300,
            'delta_mid_60': dm60, 'delta_mid_300': dm300,
            'rth_range_pts': np.full(len(g), rth_rng, dtype=np.float64),
        })

        pred_dfs.append(p_df)
        out_dfs.append(o_df)
        joined_pairs.append((p_df, o_df))

        # Weekly expanding refit for subsequent days
        if len(joined_pairs) >= REFIT_MIN_DAYS and (len(joined_pairs) - last_refit_n) >= REFIT_STEP_DAYS:
            cur_model = {
                'gen': int(cur_model['gen']) + 1,
                'trained_through': d,
                'n_train_days': len(joined_pairs),
                'models': {
                    '60': fit_ridge_horizon(joined_pairs, 60),
                    '300': fit_ridge_horizon(joined_pairs, 300),
                },
            }
            last_refit_n = len(joined_pairs)

    return evaluate_forward_dataset(
        synth_dates, pred_dfs, out_dfs,
        n_boot=n_boot, run_placebo=run_placebo, n_placebo=100 if run_placebo else 0,
    )


def run_synthetic_mode(mode, seeds_spec, n_days=30):
    """Run --synthetic noise or --synthetic planted using real Stage 1a feat1s inputs (zero 11-18+ outcomes)."""
    cfg_s1a = dict(E1A.CONFIG)
    cfg_s1a['bbo_dir'] = os.path.join(DATA_ROOT, 'scratch', 'msm', 'head2', 'stage1', 'bbo')
    cfg_s1a['feat_dir'] = os.path.join(DATA_ROOT, 'scratch', 'msm', 'head2', 'stage1', 'feat1s')
    cfg_s1a['ticks_dir'] = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks', 'NQ')
    cfg_s1a['minutes_parquet'] = os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')
    cfg_s1a['depth_selected_csv'] = os.path.join(DATA_ROOT, 'scratch', 'hydrogen_msm', 'head2', 'depth_selected.csv')

    sel = E1A.select_clean_dates(cfg_s1a)
    ready = sel['ready_dates']
    if len(ready) < n_days:
        sys.exit(f'Need >= {n_days} ready Stage 1a dates, found {len(ready)}')
    use_dates = ready[-n_days:]
    inp = E1A.prepare_inputs(use_dates, cfg=cfg_s1a, descriptive=False)
    day_idx = list(range(len(use_dates)))
    synth_dates = _make_synth_eval_dates(len(use_dates))

    if mode == 'noise':
        a, b = map(int, seeds_spec.split('-'))
        seeds = list(range(a, b + 1))
        recs, stage_passes = [], []
        for sd in seeds:
            res = run_synthetic_episode(inp, day_idx, synth_dates, sigma_base=2.5, planted_rho=None, seed=sd, n_boot=500, run_placebo=(sd in (0, 1)))
            stage_passes.append(res['passed'])
            for (feat, T), c in res['cells'].items():
                b1 = c['boot_1d']['rho_day']
                z = b1['obs'] / b1['se'] if (np.isfinite(b1['se']) and b1['se'] > 0) else np.nan
                recs.append({'seed': sd, 'feat': feat, 'T': T, 'p_one': b1['p_one'], 'z_day': z})
            print(f'noise seed {sd}: passed={res["passed"]} verdict={res["verdict"]}', flush=True)
        df = pd.DataFrame(recs)
        rej = float((df['p_one'] < 0.05).mean())
        sd_z = float(df['z_day'].std(ddof=1))
        sp_cnt = int(sum(stage_passes))
        ok = (rej <= 0.09) and (0.75 <= sd_z <= 1.35) and (sp_cnt <= max(2, int(0.10 * len(seeds))))
        summ = {
            'mode': 'noise', 'n_seeds': len(seeds), 'n_days': n_days,
            'rej_rate_p_lt_005': round(rej, 4), 'sd_z_day': round(sd_z, 4),
            'stage_pass_count': sp_cnt, 'HARNESS_NOISE_PASS': bool(ok),
        }
        print(json.dumps(summ, indent=2))
        if not ok:
            sys.exit(1)
        return

    # Planted mode: Strength A (pass both IC & cost-aware P&L) and Strength B (IC pass, cost fail)
    res_a = run_synthetic_episode(inp, day_idx, synth_dates, sigma_base=2.5, planted_rho=0.14, seed=7, n_boot=1000, run_placebo=True)
    res_b = run_synthetic_episode(inp, day_idx, synth_dates, sigma_base=0.5, planted_rho=0.06, seed=7, n_boot=1000, run_placebo=True)
    c_a = res_a['cells'][('H2_MODEL', 60)]
    c_b = res_b['cells'][('H2_MODEL', 60)]
    pass_a = bool(c_a['passed'])
    pass_b = bool((not res_b['passed']) and c_b['gates']['G1_holm_ic'] and (not c_b['gates']['G2_cost_pnl_both_halves']))
    out = {
        'mode': 'planted',
        'strength_A_model60': {
            'rho_day': c_a['boot_1d']['rho_day']['obs'],
            'ci95': c_a['boot_1d']['rho_day']['ci95'],
            'p_holm': c_a['p_holm'],
            'cost_pnl_usd': c_a['cost_pnl']['mean_usd'],
            'half1_usd': c_a['cost_pnl']['half1_usd'],
            'half2_usd': c_a['cost_pnl']['half2_usd'],
            'learning_curve': c_a['learning_curve'],
            'gates': c_a['gates'],
            'passed': pass_a,
        },
        'strength_B_cost_gate': {
            'rho_day': c_b['boot_1d']['rho_day']['obs'],
            'p_holm': c_b['p_holm'],
            'cost_pnl_usd': c_b['cost_pnl']['mean_usd'],
            'gates': c_b['gates'],
            'cost_gate_rejected': pass_b,
        },
        'HARNESS_PLANTED_PASS': bool(pass_a and pass_b),
    }
    print(json.dumps(E1A._jsonable(out), indent=2))
    if not out['HARNESS_PLANTED_PASS']:
        sys.exit(1)


# ---------------------------------------------------------------------------
# Nightly & CLI
# ---------------------------------------------------------------------------
def run_nightly(paths):
    """Non-fatal nightly sequence: build features -> step-by-step chronological (join prior -> score -> refit) -> blind counts."""
    # Claude 2026-11-26: the first run on main crashed writing forward_inventory.json because out_dir did not exist yet
    # (the worktree had it); create the output dirs up front so a fresh checkout never fails silently every night (hr-001).
    os.makedirs(paths['out_dir'], exist_ok=True)
    os.makedirs(paths['models_dir'], exist_ok=True)
    now_et = datetime.datetime.now(ET)
    today_et = now_et.date().isoformat()
    cand = list_candidate_forward_dates(paths)
    built = {}
    for d in cand:
        if d > today_et:
            continue
        if d == today_et and (now_et.hour * 100 + now_et.minute) < 1705:
            continue
        built[d] = build_bbo_and_features_for_date(d, paths)

    clean, skipped = select_clean_forward_dates(paths, dates=cand)
    store.atomic_write(paths['inventory_path'], lambda tmp: json.dump({'clean': clean, 'skipped': skipped, 'build': built}, open(tmp, 'w'), indent=1))

    # Process unscored clean dates chronologically one day at a time so:
    #   (1) pred_<d>.parquet is ALWAYS written before outcomes_<d>.parquet exists,
    #   (2) outcomes for prior days (< d) are joined in a separate step before weekly refit & scoring d.
    scored_all = []
    joined_all = []
    refits = 0
    for d in clean:
        joined_all.extend(join_outcomes_before(paths, before_date=d))
        _, did_refit = maybe_refit_model(paths)
        if did_refit:
            refits += 1
        scored_all.extend(score_forward_dates(clean, paths, target_dates={d}))

    # Also join any prior pred_<d'> with d' < today_et written on an earlier night (never joining same-run predictions!)
    joined_all.extend(join_outcomes_before(paths, before_date=today_et, exclude_dates=set(scored_all)))
    _, did_refit = maybe_refit_model(paths)
    if did_refit:
        refits += 1

    counts = build_blind_counts(paths)
    print(f"head2_forward nightly: clean={len(clean)} scored={len(scored_all)} joined={len(joined_all)} refits={refits} gen={counts['refit_gen']} sessions={counts['sessions']}/{counts['target_sessions']}")
    return counts


def run_futility_check(paths):
    """Blind 6-week cap futility check (Lan-Wittes CP_obs < 0.10). Prints category ONLY, zero P&L/IC."""
    pred_files = sorted(glob.glob(os.path.join(paths['out_dir'], 'pred_*.parquet')))
    pairs = []
    for pf in pred_files:
        d = os.path.basename(pf)[5:15]
        of = os.path.join(paths['out_dir'], f'outcomes_{d}.parquet')
        if os.path.exists(of):
            pairs.append((d, pq.read_table(pf).to_pandas(), pq.read_table(of).to_pandas()))
    n_days = len(pairs)
    if n_days < CAP_MIN_SESSIONS:
        print(f'FUTILITY: TOO FEW SESSIONS ({n_days} < {CAP_MIN_SESSIONS})')
        return 'TOO FEW SESSIONS'

    dates = [d for d, _, _ in pairs]
    ev = evaluate_forward_dataset(dates, [p for _, p, _ in pairs], [o for _, _, o in pairs], n_boot=2000, run_placebo=False)
    t_frac = min(0.99, n_days / float(TARGET_SESSIONS))
    from scipy.stats import norm
    best_cp = 0.0
    for T in HORIZONS_S:
        c = ev['cells'][('H2_MODEL', T)]
        b1 = c['boot_1d']['rho_day']
        z = b1['obs'] / b1['se'] if (np.isfinite(b1['se']) and b1['se'] > 0) else -9.0
        cp = float(1.0 - norm.cdf((1.960 - z * np.sqrt(t_frac)) / np.sqrt(1.0 - t_frac))) if t_frac < 1.0 else (1.0 if z >= 1.96 else 0.0)
        best_cp = max(best_cp, cp)
    status = 'STOPPED FOR FUTILITY' if best_cp < 0.10 else 'CONTINUE'
    print(f'FUTILITY ({n_days}/{TARGET_SESSIONS} sessions): {status}')
    return status


def run_read(paths, allow_early=False, log_look=True):
    """Counted forward read: verifies prereg exists, logs ONE FORWARD look, then evaluates all 8 cells + MDE + learning curve."""
    if not os.path.exists(paths['prereg_path']):
        sys.exit(f"REFUSED: prereg missing at {paths['prereg_path']}")
    prereg_sha = hashlib.sha256(open(paths['prereg_path'], 'rb').read()).hexdigest()

    pred_files = sorted(glob.glob(os.path.join(paths['out_dir'], 'pred_*.parquet')))
    pairs = []
    for pf in pred_files:
        d = os.path.basename(pf)[5:15]
        assert_forward_date(d)
        of = os.path.join(paths['out_dir'], f'outcomes_{d}.parquet')
        if os.path.exists(of):
            pairs.append((d, pq.read_table(pf).to_pandas(), pq.read_table(of).to_pandas()))
    if len(pairs) < CAP_MIN_SESSIONS:
        sys.exit(f'REFUSED: only {len(pairs)} joined forward sessions (need >= {CAP_MIN_SESSIONS})')
    last_d = pairs[-1][0]
    if not allow_early and len(pairs) < TARGET_SESSIONS and last_d < CAP_DATE:
        sys.exit(f'REFUSED: only {len(pairs)}/{TARGET_SESSIONS} sessions and last_date={last_d} < cap {CAP_DATE}')

    dates = [d for d, _, _ in pairs]
    look_id = log_forward_look(dates, paths) if log_look else None
    ev = evaluate_forward_dataset(dates, [p for _, p, _ in pairs], [o for _, _, o in pairs], n_boot=10000, run_placebo=True)
    ev['look_id'] = look_id
    ev['prereg_sha256'] = prereg_sha

    res_p = os.path.join(paths['out_dir'], 'read_result.json')
    store.atomic_write(res_p, lambda tmp: json.dump(E1A._jsonable(ev), open(tmp, 'w'), indent=1))
    build_blind_counts(paths, read_verdict=ev['verdict'])

    print(f"HEAD2 FORWARD READ: look={look_id} days={ev['n_days']} ({ev['date_from']}..{ev['date_to']}) "
          f"ADR20={ev['adr20_pts']:.1f}pt co025_bar={ev['co025_bar_pts']:.2f}pt min_MDE={ev['min_decile_mde_pts']:.2f}pt VERDICT={ev['verdict']}")
    for (feat, T), c in ev['cells'].items():
        b1 = c['boot_1d']['rho_day']
        cp = c['cost_pnl']
        print(f"  ({feat}, T={T}s): rho_day={b1['obs']:+.5f} CI=[{b1['ci95'][0]:+.5f},{b1['ci95'][1]:+.5f}] p_holm={c['p_holm']:.4f} "
              f"net_pnl=${cp['mean_usd']:+.2f}/sig (H1=${cp['half1_usd']:+.2f}, H2=${cp['half2_usd']:+.2f}) "
              f"MDE={c['decile']['mde_pts']:.2f}pt PASS={c['passed']}")
    return ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--nightly', action='store_true')
    ap.add_argument('--build-features', action='store_true')
    ap.add_argument('--score', action='store_true')
    ap.add_argument('--join-outcomes', action='store_true')
    ap.add_argument('--before-date', default=None, help='Exclusive upper date YYYY-MM-DD for --join-outcomes')
    ap.add_argument('--refit', action='store_true')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--blind-count', action='store_true')
    ap.add_argument('--futility-check', action='store_true')
    ap.add_argument('--read', action='store_true')
    ap.add_argument('--allow-early', action='store_true')
    ap.add_argument('--synthetic', choices=['noise', 'planted'], default=None)
    ap.add_argument('--seeds', default='0-29')
    ap.add_argument('--days', type=int, default=30)
    ap.add_argument('--out-dir', default=None)
    ap.add_argument('--counts-path', default=None)
    args = ap.parse_args()

    if args.synthetic is not None:
        run_synthetic_mode(args.synthetic, args.seeds, n_days=args.days)
        return

    paths = default_paths(out_dir=args.out_dir, counts_path=args.counts_path)
    if args.nightly:
        run_nightly(paths)
    elif args.build_features:
        for d in list_candidate_forward_dates(paths):
            print(build_bbo_and_features_for_date(d, paths))
    elif args.join_outcomes:
        bd = args.before_date or datetime.datetime.now(ET).date().isoformat()
        print('joined:', join_outcomes_before(paths, before_date=bd))
    elif args.score:
        clean, _ = select_clean_forward_dates(paths)
        print('scored:', score_forward_dates(clean, paths))
    elif args.refit:
        st, did = maybe_refit_model(paths, force=args.force)
        print('refit:', did, 'gen=', st['gen'], 'n_train_days=', st['n_train_days'])
    elif args.blind_count:
        print(json.dumps(build_blind_counts(paths), indent=2))
    elif args.futility_check:
        run_futility_check(paths)
    elif args.read:
        run_read(paths, allow_early=args.allow_early)
    else:
        ap.print_help()


if __name__ == '__main__':
    main()
