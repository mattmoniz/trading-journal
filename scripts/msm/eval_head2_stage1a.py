"""Evaluation of docs/MSM_HEAD2_STAGE1A_PREREG_20261118.md (MSM Head 2 Stage 1a: order-book direction primary, RTH).

Modes:
  --synthetic noise --seed N   synthetic 1 s U-shaped mid-price paths (zero real future prices read)
  --synthetic planted          synthetic 1 s mid paths with planted OFI_30s signal (zero real future prices read)
  (default, real mode)         verifies stage1a_freeze.json SHA-256, checks all clean feat1s exist,
                               logs the ledger look via scripts/msm/log_look.mjs, then evaluates real outcomes.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/eval_head2_stage1a.py --synthetic noise --seed 1
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/eval_head2_stage1a.py --synthetic planted
"""
import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import rankdata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import eval_head1 as E1  # noqa: E402
import features_s1 as fs1  # noqa: E402

# ---------------------------------------------------------------------------
# CONFIG: every preregistered parameter in one block
# ---------------------------------------------------------------------------
CONFIG = {
    'prereg_path': os.path.join(ROOT, 'docs', 'MSM_HEAD2_STAGE1A_PREREG_20261118.md'),
    'freeze_path': os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage1', 'stage1a_freeze.json'),
    'out_dir': os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage1', 'eval1a'),
    'depth_selected_csv': os.path.join(ROOT, 'scratch', 'hydrogen_msm', 'head2', 'depth_selected.csv'),
    'bbo_dir': os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage1', 'bbo'),
    'feat_dir': os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage1', 'feat1s'),
    'ticks_dir': os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ'),
    'minutes_parquet': os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'),
    'events_live_parquet': os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth_live.parquet'),

    # Section 2: Clean-date selection
    'date_start': '2026-06-15',
    'date_end': '2026-11-16',
    'split_oct20_date': '2026-10-20',
    'max_gaps_gt_60s': 0,
    'max_missing_open_s': 60.0,
    'max_missing_close_s': 60.0,
    'expected_feat_rows': 23400,

    # Section 3: Grid & mask
    'grid_start_s': 305,        # v3 (job 26 MUST 1): i - 301 >= 4 for the 5 min control
    'grid_step_s': 5,
    'rth_end_guard_s': 23100,   # 15:55:00 ET
    'decay_common_end_s': 22980,  # 15:53:00 ET
    'stall_window_s': 30,

    # Section 4: Features
    'feat_window_s': 30,
    'min_finite_mp_30s': 25,
    'min_finite_mp_5s': 4,
    'ofi_lookback_days': 20,
    'ofi_min_prior_days': 5,
    'ofi_clock_half_win_s': 150,
    'ofi_fallback_win_s': 3600,
    'ofi_fallback_min_secs': 60,
    'ofi_min_scale': 1e-6,
    'ofi_min_ref_n': 60,        # v3: |R_{d,i}| >= 60 feature-valid 1 s values, else fallback
    'ofi_fallback_floor': 1.0,
    'registered_features': ('OFI_30s', 'mp_mid_30s', 'mp_last_30s'),
    'descriptive_features': ('OFI_5s', 'OFI_60s', 'mp_mid_inst', 'mp_mid_5s',
                             'mp_last_inst', 'mp_last_5s', 'd_mp_mid_30s'),

    # Section 5: Outcomes & decay curve
    'registered_delay_s': 15,
    'registered_horizons_s': (60, 300),
    'descriptive_horizons_s': (900,),
    'min_valid_pts_per_day': 100,  # v3 (job 26 SHOULD 4)
    'decay_delays_s': (0, 1, 5, 15, 60),
    'decay_horizon_s': 60,
    'decay_features': ('OFI_30s', 'mp_mid_30s', 'mp_last_30s', 'mp_mid_inst', 'mp_last_inst'),

    # Section 6: Controls, bootstrap, Holm, placebos
    'control_ret_short_s': 30,
    'control_ret_long_s': 300,
    'control_tr_win_s': 30,
    'trade_jitter_margin_us': 1000,
    'control_names': ('r_mid_30s', 'r_mid_300s', 'tr_imb_30s'),
    'n_boot': 10000,
    'boot_seed': 20261118,      # 1-day bootstrap + decile bootstrap (v3 seeds)
    'boot5_seed': 20261119,     # 5-day block bootstrap (reported only)
    'block_days_primary': 1,
    'block_days_sens': 5,
    'n_placebo': 200,
    'placebo_min_shift_s': 1800,
    'placebo_circ_seed': 20261120,
    'placebo_other_seed': 20261121,
    'holm_alpha': 0.05,
    'top_k_days': 5,
    'n_deciles': 10,
    'mnq_usd_per_pt': 2.0,

    # Section 10: Synthetic harness
    'synth_base_mid': 25000.0,   # v3: mid_synth[0]
    'synth_sigma_base': 0.5,     # v3: sigma_s = 0.5 * (1 + 2 * (s / 23400 - 0.5)^2)
    'synth_u_amp': 2.0,
    'synth_planted_rho': (0.06, 0.022),  # v3 strengths A (plumbing) and B (worst-Holm MDE), target cell (OFI_30s, T=60)
    'synth_noise_n_boot': 2000,  # v3: B per noise seed (real run B = 10,000)
    'synth_noise_seeds': 50,
    'synth_noise_placebo_seeds': (0, 1),

    # Section 11: Ledger look
    'look_family': 'msm_head2_stage1a_20261118',
    'look_data_window': 'depth_explore 2026-07-10..2026-11-16 (87 clean RTH sessions; NQ .depth + ticks)',
    'look_kind': 'EXPLORE',
    'look_tests': 6,
    'look_claim_slug': 'msm_head2_stage1a_book_ic_20261118',
}


# ---------------------------------------------------------------------------
# Section 2: Clean-date selection & safety gates
# ---------------------------------------------------------------------------
def select_clean_dates(cfg=CONFIG):
    """Apply prereg section 2 outcome-blind clean-date rules.

    Returns dict with:
      clean_eligible: sorted list of dates passing all metadata/coverage/exclusions/bbo-parity checks
      ready_dates: subset of clean_eligible whose feat1s, stats (no_valid_state_secs==0), and ticks exist
      missing_feat_dates: clean_eligible dates missing feat1s, stats, build json, or ticks
      price_scales: dict date -> float (100.0 or 1.0, or NaN if build json missing)
      counts: summary counts for logging
    """
    mn = pd.read_parquet(cfg['minutes_parquet'])
    bad, unsafe, roll, thin = E1.exclusions(mn)
    excl = bad | unsafe | roll | thin

    ds = pd.read_csv(cfg['depth_selected_csv'])
    ds = ds[(ds['date'] >= cfg['date_start']) & (ds['date'] <= cfg['date_end'])].sort_values('date')
    ds_rth = ds[ds['error'].isna() & (ds['has_rth'] == True)]
    cov_ok = ds_rth[
        (ds_rth['rth_gaps_gt_60s'] <= cfg['max_gaps_gt_60s'])
        & (ds_rth['rth_missing_open_s'] <= cfg['max_missing_open_s'])
        & (ds_rth['rth_missing_close_s'] <= cfg['max_missing_close_s'])
    ]

    clean_eligible = []
    ready_dates = []
    missing_feat_dates = []
    price_scales = {}
    excluded_bbo = []

    for d in cov_ok['date'].tolist():
        if d in excl:
            continue
        bf = os.path.join(cfg['bbo_dir'], f'build_{d}.json')
        if os.path.exists(bf):
            with open(bf) as f:
                bj = json.load(f)
            if not (bj.get('has_rth') is True and bj.get('scale_check') == 'OK'):
                excluded_bbo.append((d, bj.get('scale_check')))
                continue
            price_scales[d] = float(bj.get('price_scale', np.nan))
        else:
            price_scales[d] = np.nan

        clean_eligible.append(d)

        ff = os.path.join(cfg['feat_dir'], f'feat_{d}.parquet')
        sf = os.path.join(cfg['feat_dir'], f'stats_{d}.json')
        tf = os.path.join(cfg['ticks_dir'], f'{d}.parquet')
        if not (os.path.exists(bf) and os.path.exists(ff) and os.path.exists(sf) and os.path.exists(tf)):
            missing_feat_dates.append(d)
            continue
        with open(sf) as f:
            sj = json.load(f)
        if sj.get('rows') != cfg['expected_feat_rows'] or sj.get('no_valid_state_secs') != 0:
            missing_feat_dates.append(d)
            continue
        ready_dates.append(d)

    return {
        'clean_eligible': clean_eligible,
        'ready_dates': ready_dates,
        'missing_feat_dates': missing_feat_dates,
        'price_scales': price_scales,
        'counts': {
            'has_rth': len(ds_rth),
            'cov_ok': len(cov_ok),
            'excluded_bbo_parity': len(excluded_bbo),
            'clean_eligible': len(clean_eligible),
            'ready': len(ready_dates),
            'missing_feat': len(missing_feat_dates),
        },
    }


def verify_freeze_sha(cfg=CONFIG):
    """Verify frozen prereg SHA-256 against stage1a_freeze.json. Exits on missing or mismatch."""
    fp = cfg['freeze_path']
    if not os.path.exists(fp):
        sys.exit(f'REFUSED: freeze file does not exist: {fp}')
    with open(fp) as f:
        fz = json.load(f)
    with open(cfg['prereg_path'], 'rb') as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    if sha != fz.get('prereg_sha256'):
        sys.exit(f'REFUSED: prereg sha256 mismatch (current {sha[:12]} != frozen {str(fz.get("prereg_sha256"))[:12]})')
    return sha


def log_stage1a_look(cfg=CONFIG):
    """Log the counted EXPLORE look via scripts/msm/log_look.mjs BEFORE any real outcome read."""
    payload = {
        'family': cfg['look_family'],
        'dataWindow': cfg['look_data_window'],
        'kind': cfg['look_kind'],
        'tests': cfg['look_tests'],
        'label': cfg['look_claim_slug'],
        'claimSlug': cfg['look_claim_slug'],
        'script': 'scripts/msm/eval_head2_stage1a.py',
        'prereg': 'docs/MSM_HEAD2_STAGE1A_PREREG_20261118.md',
    }
    res = subprocess.run(
        ['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(payload)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if res.returncode != 0:
        sys.exit('LOOK NOT LOGGED, stopping: ' + res.stderr.strip())
    return json.loads(res.stdout.strip().splitlines()[-1])['id']


# ---------------------------------------------------------------------------
# Section 3-6: Grid, features, controls, outcomes
# ---------------------------------------------------------------------------
def build_grid_indices(delay_s, T_s, common_end_s=None, cfg=CONFIG):
    """Return 1D int64 array of grid indices i_k in [305, i_max] step 5."""
    end_s = common_end_s if common_end_s is not None else (cfg['rth_end_guard_s'] - delay_s - T_s)
    g = np.arange(cfg['grid_start_s'], end_s + 1, cfg['grid_step_s'], dtype=np.int64)
    assert g[0] - 301 >= 0, 'grid would read row -1 for the 5 min control (prereg v3 section 3)'
    return g


def _rolling_sum_1d(arr, win):
    """For index s >= win, sum(arr[s - win : s]). Returns float64 array of same length (NaN for s < win)."""
    n = len(arr)
    out = np.full(n, np.nan, dtype=np.float64)
    cs = np.empty(n + 1, dtype=np.float64)
    cs[0] = 0.0
    np.cumsum(arr.astype(np.float64), out=cs[1:])
    out[win:] = cs[win:n] - cs[:n - win]
    return out


def _rolling_nanmean_min_count(arr, win, min_count):
    """For index s >= win, nanmean(arr[s - win : s]) if finite count >= min_count, else NaN."""
    n = len(arr)
    out = np.full(n, np.nan, dtype=np.float64)
    fin = np.isfinite(arr)
    val = np.where(fin, arr, 0.0)
    cs_v = np.empty(n + 1, dtype=np.float64)
    cs_c = np.empty(n + 1, dtype=np.int64)
    cs_v[0] = 0.0
    cs_c[0] = 0
    np.cumsum(val, out=cs_v[1:])
    np.cumsum(fin.astype(np.int64), out=cs_c[1:])
    cnt = cs_c[win:n] - cs_c[:n - win]
    s_v = cs_v[win:n] - cs_v[:n - win]
    ok = cnt >= min_count
    tmp = np.full(n - win, np.nan, dtype=np.float64)
    tmp[ok] = s_v[ok] / cnt[ok]
    out[win:] = tmp
    return out


def _stall_free_mask(stall_flag, win):
    """True at s >= win iff stall_flag[s - win : s] has zero True values."""
    n = len(stall_flag)
    out = np.zeros(n, dtype=bool)
    cs = np.empty(n + 1, dtype=np.int64)
    cs[0] = 0
    np.cumsum(stall_flag.astype(np.int64), out=cs[1:])
    out[win:] = (cs[win:n] - cs[:n - win]) == 0
    return out


def compute_raw_day_features(feat_df, cfg=CONFIG):
    """Compute unnormalized OFI raw sums + micro-price divergence features on the 23,400-s array.

    Reads ONLY outcome-blind columns (ofi_1s, stall_flag, tw_mp_mid, mp_mid_end, mp_div_last_end, tw_spread_ticks).
    """
    ofi_1s = feat_df['ofi_1s'].to_numpy(dtype=np.float64)
    stall = feat_df['stall_flag'].to_numpy(dtype=bool)
    tw_mp = feat_df['tw_mp_mid'].to_numpy(dtype=np.float64)
    mp_end = feat_df['mp_mid_end'].to_numpy(dtype=np.float64)
    mdl_end = feat_df['mp_div_last_end'].to_numpy(dtype=np.float64)
    tw_sp = feat_df['tw_spread_ticks'].to_numpy(dtype=np.float64)

    stall_free_30 = _stall_free_mask(stall, cfg['stall_window_s'])
    ofi_30_raw = _rolling_sum_1d(ofi_1s, 30)
    ofi_5_raw = _rolling_sum_1d(ofi_1s, 5)
    ofi_60_raw = _rolling_sum_1d(ofi_1s, 60)

    mp_mid_30s = _rolling_nanmean_min_count(tw_mp, 30, cfg['min_finite_mp_30s'])
    mp_mid_5s = _rolling_nanmean_min_count(tw_mp, 5, cfg['min_finite_mp_5s'])
    mp_last_30s = _rolling_nanmean_min_count(mdl_end, 30, cfg['min_finite_mp_30s'])
    mp_last_5s = _rolling_nanmean_min_count(mdl_end, 5, cfg['min_finite_mp_5s'])

    mp_mid_inst = np.empty_like(mp_end)
    mp_mid_inst[0] = np.nan
    mp_mid_inst[1:] = mp_end[:-1]

    mp_last_inst = np.empty_like(mdl_end)
    mp_last_inst[0] = np.nan
    mp_last_inst[1:] = mdl_end[:-1]

    d_mp_mid_30s = np.full_like(mp_end, np.nan)
    d_mp_mid_30s[31:] = mp_end[30:-1] - mp_end[:-31]

    return {
        'stall_free_30': stall_free_30,
        'ofi_30_raw': ofi_30_raw,
        'ofi_5_raw': ofi_5_raw,
        'ofi_60_raw': ofi_60_raw,
        'mp_mid_30s': mp_mid_30s,
        'mp_mid_5s': mp_mid_5s,
        'mp_mid_inst': mp_mid_inst,
        'mp_last_30s': mp_last_30s,
        'mp_last_5s': mp_last_5s,
        'mp_last_inst': mp_last_inst,
        'd_mp_mid_30s': d_mp_mid_30s,
        'median_tw_spread_ticks': float(np.nanmedian(tw_sp)),
    }


def normalize_ofi_causal(dates, raw_1s_list, stall_free_list, grid_idx, win_s=30, cfg=CONFIG, stats=None):
    """Causal OFI normalization per prereg section 4 (v3, job 26 MUST 3).

    For date d and grid index i:
      - if >= 5 prior clean dates exist (the up to 20 most recent d' < d in `dates`, which must be the
        chronologically sorted clean sample) and the reference set R_{d,i} = feature-valid 1 s values
        ofi_raw[d', j], j in [max(win_s, i - 150), min(23399, i + 150)], has >= 60 values:
        scale = raw MAD(R_{d,i}) (no 1.4826 factor);
      - else, or if that scale <= 0: trailing 60-min within-session raw MAD of feature-valid 1 s ofi_raw
        over s in [max(win_s, i - 3600), i), requiring >= 60 values; if fewer or MAD <= 0, floor at 1.0.
    `stats` (dict, optional) receives counts of each path. Returns list of 1D arrays (len(grid_idx)) per date.
    """
    assert list(dates) == sorted(dates), 'dates must be chronological'
    n_days = len(dates)
    n_grid = len(grid_idx)
    hw = cfg['ofi_clock_half_win_s']
    n_secs = len(raw_1s_list[0])
    # feature-valid 1 s values (NaN elsewhere) for every date
    valid_1s = [np.where(sf & np.isfinite(r), r, np.nan) for r, sf in zip(raw_1s_list, stall_free_list)]
    if stats is not None:
        stats.update({'prior': 0, 'fallback_window': 0, 'fallback_floor': 0})

    out = []
    for d_idx in range(n_days):
        raw_1s = raw_1s_list[d_idx]
        raw_g = raw_1s[grid_idx]
        scale_g = np.full(n_grid, np.nan, dtype=np.float64)

        n_prior = min(d_idx, cfg['ofi_lookback_days'])
        if n_prior >= cfg['ofi_min_prior_days']:
            prior_block = np.vstack(valid_1s[d_idx - n_prior:d_idx])  # (n_prior, n_secs)
            for k in range(n_grid):
                i = int(grid_idx[k])
                lo = max(win_s, i - hw)
                hi = min(n_secs - 1, i + hw)
                ref = prior_block[:, lo:hi + 1].ravel()
                ref = ref[np.isfinite(ref)]
                if len(ref) >= cfg['ofi_min_ref_n']:
                    med = np.median(ref)
                    mad = np.median(np.abs(ref - med))
                    if mad > 0:
                        scale_g[k] = mad
        if stats is not None:
            stats['prior'] += int(np.isfinite(scale_g).sum())

        need_fb = ~np.isfinite(scale_g)
        for k in np.flatnonzero(need_fb):
            i = int(grid_idx[k])
            s0 = max(win_s, i - cfg['ofi_fallback_win_s'])
            vals = valid_1s[d_idx][s0:i]
            vals = vals[np.isfinite(vals)]
            mad = 0.0
            if len(vals) >= cfg['ofi_fallback_min_secs']:
                med = np.median(vals)
                mad = np.median(np.abs(vals - med))
            if mad > 0:
                scale_g[k] = mad
                if stats is not None:
                    stats['fallback_window'] += 1
            else:
                scale_g[k] = cfg['ofi_fallback_floor']
                if stats is not None:
                    stats['fallback_floor'] += 1

        out.append(raw_g / np.maximum(scale_g, cfg['ofi_min_scale']))
        if stats is not None:
            stats.setdefault('scales', []).append(scale_g)
    return out


def compute_tr_imb_30s(ticks_df, rth_start_s, grid_idx, cfg=CONFIG):
    """Compute trailing 30 s trade-side aggressor imbalance at grid_idx with 1 ms margin.

    Window for decision time t_us = (rth_start_s + i) * 1e6:
      [t_us - 30_000_000, t_us - 1_000).
    Returns 1D float64 array of length len(grid_idx) (0.0 when denominator == 0).
    """
    ts_raw = ticks_df['ts_us'].to_numpy(dtype=np.int64)
    if len(ts_raw) == 0:
        return np.zeros(len(grid_idx), dtype=np.float64)
    ts = np.maximum.accumulate(ts_raw)
    sz = ticks_df['size'].to_numpy(dtype=np.float64)
    sd = ticks_df['side'].to_numpy(dtype=np.float64)
    signed_sz = sd * sz

    cs_sz = np.empty(len(sz) + 1, dtype=np.float64)
    cs_ss = np.empty(len(sz) + 1, dtype=np.float64)
    cs_sz[0] = 0.0
    cs_ss[0] = 0.0
    np.cumsum(sz, out=cs_sz[1:])
    np.cumsum(signed_sz, out=cs_ss[1:])

    t_us = (rth_start_s + grid_idx) * 1_000_000
    lo_us = t_us - cfg['control_tr_win_s'] * 1_000_000
    hi_us = t_us - cfg['trade_jitter_margin_us']

    i_lo = np.searchsorted(ts, lo_us, side='left')
    i_hi = np.searchsorted(ts, hi_us, side='left')

    tot = cs_sz[i_hi] - cs_sz[i_lo]
    num = cs_ss[i_hi] - cs_ss[i_lo]
    out = np.zeros(len(grid_idx), dtype=np.float64)
    nz = tot > 0
    out[nz] = num[nz] / tot[nz]
    return out


def mid_series_from_bbo(feat_df):
    """Extract 1 s observable mid(u) for u = 0..23400 where mid(u) = 0.5*(bid_px[u-1] + ask_px[u-1]).

    ONLY called in real mode AFTER freeze + log_look! mid[0] is NaN.
    """
    bp = feat_df['bid_px'].to_numpy(dtype=np.float64)
    ap = feat_df['ask_px'].to_numpy(dtype=np.float64)
    mid = np.empty(len(bp) + 1, dtype=np.float64)
    mid[0] = np.nan
    mid[1:] = 0.5 * (bp + ap)
    return mid


def compute_mid_returns(mid, grid_idx, win_s):
    """Trailing return (mid(i) - mid(i - win_s)) / mid(i - win_s) at grid_idx."""
    assert int(np.min(grid_idx)) - win_s >= 1, 'control would read before row 0'
    m0 = mid[grid_idx - win_s]
    m1 = mid[grid_idx]
    out = np.full(len(grid_idx), np.nan, dtype=np.float64)
    ok = np.isfinite(m0) & np.isfinite(m1) & (m0 > 0)
    out[ok] = (m1[ok] - m0[ok]) / m0[ok]
    return out


def compute_delta_mid(mid, grid_idx, delay_s, T_s):
    """Outcome mid(i + delay_s + T_s) - mid(i + delay_s) at grid_idx."""
    return mid[grid_idx + delay_s + T_s] - mid[grid_idx + delay_s]


# ---------------------------------------------------------------------------
# Section 10: Synthetic 1-second mid paths
# ---------------------------------------------------------------------------
def synth_mid_path(n_secs, seed, cfg=CONFIG):
    """Synthetic 1 s mid path (length n_secs + 1), prereg v3 section 10:
    sigma_s = 0.5 * (1 + 2 * (s / 23400 - 0.5)^2), mid[0] = 25000, mid[u] = mid[0] + sum_{s<u} eps_s.
    Planted signals are added to Delta_mid afterwards (evaluate_stage1a), never to this path."""
    rng = np.random.default_rng(seed)
    u = np.arange(n_secs, dtype=np.float64)
    sigma = cfg['synth_sigma_base'] * (1.0 + cfg['synth_u_amp'] * (u / n_secs - 0.5) ** 2)
    eps = rng.normal(0.0, sigma)
    mid = np.empty(n_secs + 1, dtype=np.float64)
    mid[0] = cfg['synth_base_mid']
    mid[1:] = cfg['synth_base_mid'] + np.cumsum(eps)
    return mid


# ---------------------------------------------------------------------------
# Section 6: Statistics (one function per statistic)
# ---------------------------------------------------------------------------
def _spearman_1d(x, y):
    """Exact Spearman rank correlation between 1D arrays x and y (assumed finite)."""
    if len(x) < 3:
        return np.nan
    rx = rankdata(x, method='average')
    ry = rankdata(y, method='average')
    ux = rx - rx.mean()
    vy = ry - ry.mean()
    denom = np.sqrt(np.dot(ux, ux) * np.dot(vy, vy))
    return float(np.dot(ux, vy) / denom) if denom > 0 else 0.0


def _ols_residuals(target, Z):
    """OLS residuals of target on [1, Z]."""
    X = np.column_stack([np.ones(len(target), dtype=np.float64), Z])
    beta, _, _, _ = np.linalg.lstsq(X, target, rcond=None)
    return target - X @ beta


def _partial_spearman_1d(f, y, Z):
    """Exact partial Spearman: rank f, y, each col of Z -> OLS residuals -> Pearson corr."""
    n = len(f)
    if n < Z.shape[1] + 3:
        return np.nan
    rf = rankdata(f, method='average') / (n + 1.0)
    ry = rankdata(y, method='average') / (n + 1.0)
    rZ = np.column_stack([rankdata(Z[:, j], method='average') / (n + 1.0) for j in range(Z.shape[1])])
    tf = _ols_residuals(rf, rZ)
    ty = _ols_residuals(ry, rZ)
    tf -= tf.mean()
    ty -= ty.mean()
    denom = np.sqrt(np.dot(tf, tf) * np.dot(ty, ty))
    return float(np.dot(tf, ty) / denom) if denom > 0 else 0.0


def _day_corr_suff_stats(u, v):
    """Sufficient statistics (n, sum_u, sum_v, sum_uu, sum_vv, sum_uv) for Pearson corr on pre-ranked vectors."""
    return np.array([
        float(len(u)),
        float(np.sum(u)),
        float(np.sum(v)),
        float(np.dot(u, u)),
        float(np.dot(v, v)),
        float(np.dot(u, v)),
    ], dtype=np.float64)


def compute_cell_precomputed(f_days, y_days, Z_days):
    """Precompute daily correlations and pooled sufficient statistics for one (feature, T) cell.

    Exact for:
      - daily-mean Spearman (rho_day_vec)
      - daily-mean partial Spearman (rho_partial_day_vec)
      - pooled Spearman & pooled partial Spearman point estimates
    Fast approximation for pooled bootstrap:
      - freezes the global pooled rank map and global pooled OLS beta at the observed sample,
        then recombines per-day sufficient statistics (n, sum_u, sum_v, sum_uu, sum_vv, sum_uv)
        under day weights w_boot. Documented and unit-tested against exact re-ranking.
    """
    n_days = len(f_days)
    rho_day_vec = np.full(n_days, np.nan, dtype=np.float64)
    rho_pday_vec = np.full(n_days, np.nan, dtype=np.float64)

    valid_f = []
    valid_y = []
    valid_Z = []
    day_sizes = np.zeros(n_days, dtype=np.int64)

    for d in range(n_days):
        f = f_days[d]
        y = y_days[d]
        Z = Z_days[d]
        ok = np.isfinite(f) & np.isfinite(y) & np.all(np.isfinite(Z), axis=1)
        fd, yd, Zd = f[ok], y[ok], Z[ok]
        day_sizes[d] = len(fd)
        rho_day_vec[d] = _spearman_1d(fd, yd)
        rho_pday_vec[d] = _partial_spearman_1d(fd, yd, Zd)
        if len(fd) > 0:
            valid_f.append(fd)
            valid_y.append(yd)
            valid_Z.append(Zd)

    if not valid_f:
        return None

    f_pool = np.concatenate(valid_f)
    y_pool = np.concatenate(valid_y)
    Z_pool = np.vstack(valid_Z)
    N = len(f_pool)

    # Pooled Spearman ranks
    rf_p = rankdata(f_pool, method='average') / (N + 1.0)
    ry_p = rankdata(y_pool, method='average') / (N + 1.0)
    rZ_p = np.column_stack([rankdata(Z_pool[:, j], method='average') / (N + 1.0) for j in range(Z_pool.shape[1])])

    tf_p = _ols_residuals(rf_p, rZ_p)
    ty_p = _ols_residuals(ry_p, rZ_p)

    # Per-day sufficient stats for pooled Spearman & pooled partial Spearman
    ss_pool = np.zeros((n_days, 6), dtype=np.float64)
    ss_ppool = np.zeros((n_days, 6), dtype=np.float64)
    pos = 0
    for d in range(n_days):
        m = day_sizes[d]
        if m > 0:
            ss_pool[d] = _day_corr_suff_stats(rf_p[pos:pos + m], ry_p[pos:pos + m])
            ss_ppool[d] = _day_corr_suff_stats(tf_p[pos:pos + m], ty_p[pos:pos + m])
            pos += m

    rho_pool = _corr_from_suff(ss_pool.sum(axis=0))
    rho_ppool = _corr_from_suff(ss_ppool.sum(axis=0))

    return {
        'n_days': n_days,
        'n_obs': N,
        'rho_day_vec': rho_day_vec,
        'rho_pday_vec': rho_pday_vec,
        'rho_day': float(np.nanmean(rho_day_vec)),
        'rho_pday': float(np.nanmean(rho_pday_vec)),
        'rho_pool': float(rho_pool),
        'rho_ppool': float(rho_ppool),
        'ss_pool': ss_pool,
        'ss_ppool': ss_ppool,
        'day_sizes': day_sizes,
    }


def _corr_from_suff(s):
    """Pearson correlation from sufficient statistics [n, su, sv, suu, svv, suv]."""
    n, su, sv, suu, svv, suv = s[0], s[1], s[2], s[3], s[4], s[5]
    if n < 3:
        return np.nan
    num = n * suv - su * sv
    du = n * suu - su * su
    dv = n * svv - sv * sv
    denom = np.sqrt(max(du, 0.0) * max(dv, 0.0))
    return float(num / denom) if denom > 0 else 0.0


def _corr_from_suff_batch(S):
    """Vectorized Pearson correlation for (B, 6) sufficient statistics array."""
    n = S[:, 0]
    su, sv, suu, svv, suv = S[:, 1], S[:, 2], S[:, 3], S[:, 4], S[:, 5]
    num = n * suv - su * sv
    du = np.maximum(n * suu - su * su, 0.0)
    dv = np.maximum(n * svv - sv * sv, 0.0)
    denom = np.sqrt(du * dv)
    out = np.zeros(len(n), dtype=np.float64)
    ok = (n >= 3) & (denom > 0)
    out[ok] = num[ok] / denom[ok]
    return out


def circular_block_bootstrap(pre, nb=10000, block_days=1, seed=20261118):
    """Vectorized 1-day or 5-day circular block bootstrap over clean days.

    Returns dict with boot distributions & summaries for rho_day, rho_pool, rho_pday, rho_ppool.
    """
    n = pre['n_days']
    if n < 2:
        nan_ci = [np.nan, np.nan]
        return {
            'rho_day': {'obs': pre['rho_day'], 'ci95': nan_ci, 'se': np.nan, 'p_one': 1.0},
            'rho_pool': {'obs': pre['rho_pool'], 'ci95': nan_ci, 'se': np.nan, 'p_one': 1.0},
            'rho_pday': {'obs': pre['rho_pday'], 'ci95': nan_ci, 'se': np.nan, 'p_one': 1.0},
            'rho_ppool': {'obs': pre['rho_ppool'], 'ci95': nan_ci, 'se': np.nan, 'p_one': 1.0},
        }

    rng = np.random.default_rng(seed)
    nblk = int(np.ceil(n / block_days))
    starts = rng.integers(0, n, size=(nb, nblk))
    offsets = np.arange(block_days)[None, None, :]
    idx = ((starts[:, :, None] + offsets).reshape(nb, -1)[:, :n]) % n  # (nb, n)

    # Weight matrix W of shape (nb, n) via bincount per row
    W = np.zeros((nb, n), dtype=np.float64)
    rows = np.repeat(np.arange(nb), n)
    np.add.at(W, (rows, idx.ravel()), 1.0)

    # Daily-mean exact recombination (handle any NaN days cleanly)
    ok_d = np.isfinite(pre['rho_day_vec'])
    w_d = W[:, ok_d]
    den_d = np.maximum(w_d.sum(axis=1), 1.0)
    bs_day = (w_d @ pre['rho_day_vec'][ok_d]) / den_d

    ok_pd = np.isfinite(pre['rho_pday_vec'])
    w_pd = W[:, ok_pd]
    den_pd = np.maximum(w_pd.sum(axis=1), 1.0)
    bs_pday = (w_pd @ pre['rho_pday_vec'][ok_pd]) / den_pd

    # Pooled fast recombination
    bs_pool = _corr_from_suff_batch(W @ pre['ss_pool'])
    bs_ppool = _corr_from_suff_batch(W @ pre['ss_ppool'])

    def _summarize(obs, bs):
        return {
            'obs': float(obs),
            'ci95': [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
            'se': float(np.std(bs, ddof=1)),
            'p_one': float(((bs <= 0).sum() + 1) / (nb + 1)),
        }

    return {
        'rho_day': _summarize(pre['rho_day'], bs_day),
        'rho_pool': _summarize(pre['rho_pool'], bs_pool),
        'rho_pday': _summarize(pre['rho_pday'], bs_pday),
        'rho_ppool': _summarize(pre['rho_ppool'], bs_ppool),
    }


def holm_adjust(p_values):
    """Holm step-down adjusted p-values for a list/array of raw p-values."""
    p = np.asarray(p_values, dtype=np.float64)
    m = len(p)
    order = np.argsort(p)
    sorted_p = p[order]
    adj_sorted = np.empty(m, dtype=np.float64)
    running_max = 0.0
    for k in range(m):
        val = min(1.0, (m - k) * sorted_p[k])
        running_max = max(running_max, val)
        adj_sorted[k] = running_max
    adj = np.empty(m, dtype=np.float64)
    adj[order] = adj_sorted
    return adj


def placebo_circular_shift(f_days, y_days, Z_days, grid_step_s=5, min_shift_s=1800, M=200, seed=20261120, nb=10000):
    """M = 200 circular within-day shift placebos (offset >= 30 min = 360 grid steps).

    Returns summary dict for rho_day & rho_pool + 1 fixed-seed draw indices/arrays for bootstrap.
    """
    rng = np.random.default_rng(seed)
    min_k = min_shift_s // grid_step_s
    n_days = len(f_days)
    rho_day_draws = np.empty(M, dtype=np.float64)
    rho_pool_draws = np.empty(M, dtype=np.float64)
    first_draw_f = None

    # Pre-rank y_days once for fast daily Spearman across M draws
    for m in range(M):
        shifted_f = []
        daily_rhos = np.empty(n_days, dtype=np.float64)
        vf, vy = [], []
        for d in range(n_days):
            fd = f_days[d]
            nd = len(fd)
            hi_k = nd - min_k
            if hi_k < min_k:
                k = nd // 2
            else:
                k = int(rng.integers(min_k, hi_k + 1))
            f_roll = np.roll(fd, k)
            shifted_f.append(f_roll)
            ok = np.isfinite(f_roll) & np.isfinite(y_days[d])
            daily_rhos[d] = _spearman_1d(f_roll[ok], y_days[d][ok])
            if np.any(ok):
                vf.append(f_roll[ok])
                vy.append(y_days[d][ok])
        rho_day_draws[m] = float(np.nanmean(daily_rhos))
        rho_pool_draws[m] = _spearman_1d(np.concatenate(vf), np.concatenate(vy)) if vf else np.nan
        if m == 0:
            first_draw_f = shifted_f

    boot_first = circular_block_bootstrap(
        compute_cell_precomputed(first_draw_f, y_days, Z_days),
        nb=nb, block_days=CONFIG['block_days_primary'], seed=seed,
    )  # draw 0 through the 1-day bootstrap: descriptive only, never gated
    return {
        'rho_day_mean': float(np.mean(rho_day_draws)),
        'rho_day_sd': float(np.std(rho_day_draws, ddof=1)),
        'rho_day_q95': float(np.percentile(rho_day_draws, 95)),
        'rho_pool_mean': float(np.mean(rho_pool_draws)),
        'rho_pool_sd': float(np.std(rho_pool_draws, ddof=1)),
        'rho_pool_q95': float(np.percentile(rho_pool_draws, 95)),
        'first_draw_boot': boot_first['rho_day'],
    }


def _random_derangement(n, rng):
    """Uniform random derangement of 0..n-1 (pi(d) != d for all d)."""
    if n < 2:
        raise ValueError('Derangement requires n >= 2')
    while True:
        p = rng.permutation(n)
        if np.all(p != np.arange(n)):
            return p


def placebo_other_day(f_days, y_days, Z_days, M=200, seed=20261121, nb=10000):
    """M = 200 random-other-day derangement placebos pairing f_{d,i} with y_{pi(d), i}."""
    n_days = len(f_days)
    if n_days < 2:
        return {
            'rho_day_mean': np.nan, 'rho_day_sd': np.nan, 'rho_day_q95': np.nan,
            'rho_pool_mean': np.nan, 'rho_pool_sd': np.nan, 'rho_pool_q95': np.nan,
            'first_draw_boot': {'obs': np.nan, 'ci95': [np.nan, np.nan], 'se': np.nan, 'p_one': 1.0},
        }
    rng = np.random.default_rng(seed)
    rho_day_draws = np.empty(M, dtype=np.float64)
    rho_pool_draws = np.empty(M, dtype=np.float64)
    first_draw_y = None

    for m in range(M):
        pi = _random_derangement(n_days, rng)
        paired_y = [y_days[pi[d]] for d in range(n_days)]
        daily_rhos = np.empty(n_days, dtype=np.float64)
        vf, vy = [], []
        for d in range(n_days):
            n_min = min(len(f_days[d]), len(paired_y[d]))
            fd = f_days[d][:n_min]
            yd = paired_y[d][:n_min]
            ok = np.isfinite(fd) & np.isfinite(yd)
            daily_rhos[d] = _spearman_1d(fd[ok], yd[ok])
            if np.any(ok):
                vf.append(fd[ok])
                vy.append(yd[ok])
        rho_day_draws[m] = float(np.nanmean(daily_rhos))
        rho_pool_draws[m] = _spearman_1d(np.concatenate(vf), np.concatenate(vy)) if vf else np.nan
        if m == 0:
            first_draw_y = paired_y

    boot_first = circular_block_bootstrap(
        compute_cell_precomputed(f_days, first_draw_y, Z_days),
        nb=nb, block_days=CONFIG['block_days_primary'], seed=seed,
    )
    return {
        'rho_day_mean': float(np.mean(rho_day_draws)),
        'rho_day_sd': float(np.std(rho_day_draws, ddof=1)),
        'rho_day_q95': float(np.percentile(rho_day_draws, 95)),
        'rho_pool_mean': float(np.mean(rho_pool_draws)),
        'rho_pool_sd': float(np.std(rho_pool_draws, ddof=1)),
        'rho_pool_q95': float(np.percentile(rho_pool_draws, 95)),
        'first_draw_boot': boot_first['rho_day'],
    }


def compute_subgroup_diagnostics(dates, price_scales, rho_day_vec, cfg=CONFIG):
    """Compute chronological halves, scale halves, <=2026-10-20 vs >2026-10-20, top-5 share, leave-top-5-out."""
    n = len(dates)
    half = n // 2
    dates_arr = np.array(dates)
    scales_arr = np.array([price_scales[d] for d in dates], dtype=np.float64)

    def _mean(mask):
        vals = rho_day_vec[mask]
        vals = vals[np.isfinite(vals)]
        return float(np.mean(vals)) if len(vals) > 0 else np.nan

    k = cfg['top_k_days']
    fin = rho_day_vec[np.isfinite(rho_day_vec)]
    if len(fin) > k:
        s_desc = np.sort(fin)[::-1]
        tot = float(np.sum(fin))
        top5_share = float(np.sum(s_desc[:k]) / tot) if tot > 0 else None  # v3: None when sum <= 0, reported only
        leave_top5 = float(np.mean(s_desc[k:]))
    else:
        top5_share = None
        leave_top5 = np.nan

    m_h1 = np.zeros(n, dtype=bool); m_h1[:half] = True
    m_h2 = ~m_h1
    m_pre = dates_arr <= cfg['split_oct20_date']
    m_post = dates_arr > cfg['split_oct20_date']
    m_s100 = scales_arr == 100.0
    m_s1 = scales_arr == 1.0

    return {
        'rho_half1': _mean(m_h1),
        'rho_half2': _mean(m_h2),
        'rho_pre_oct20': _mean(m_pre),
        'rho_post_oct20': _mean(m_post),
        'rho_scale100': _mean(m_s100),
        'rho_scale1': _mean(m_s1),
        'top5_share': top5_share,
        'rho_leave_top5': leave_top5,
    }


def compute_decile_spread(f_days, y_days, cfg=CONFIG):
    """Within-day top-minus-bottom decile mean Delta_mid in points and MNQ USD, plus 1-day block SE & MDE."""
    n_dec = cfg['n_deciles']
    daily_spreads = []
    for fd, yd in zip(f_days, y_days):
        ok = np.isfinite(fd) & np.isfinite(yd)
        if ok.sum() < n_dec * 2:
            daily_spreads.append(np.nan)
            continue
        f_ok, y_ok = fd[ok], yd[ok]
        r = rankdata(f_ok, method='ordinal')  # v3: tie-safe (order of occurrence; pandas calls it 'first')
        dec = np.floor(n_dec * (r - 1.0) / len(f_ok)).astype(int)
        dec = np.clip(dec, 0, n_dec - 1)
        top = np.mean(y_ok[dec == n_dec - 1])
        bot = np.mean(y_ok[dec == 0])
        daily_spreads.append(float(top - bot))

    arr = np.asarray(daily_spreads, dtype=np.float64)
    ok = np.isfinite(arr)
    if ok.sum() < 2:
        return {'spread_pts': float(np.nanmean(arr)), 'spread_usd': np.nan, 'se_pts': np.nan, 'mde_pts': np.nan, 'mde_usd': np.nan}

    vals = arr[ok]
    rng = np.random.default_rng(cfg['boot_seed'])
    idx = rng.integers(0, len(vals), size=(cfg['n_boot'], len(vals)))
    bs_mean = vals[idx].mean(axis=1)
    se_pts = float(np.std(bs_mean, ddof=1))
    mde_pts = 2.49 * se_pts  # one-sided alpha = 0.05, 80% power
    mean_pts = float(np.mean(vals))
    return {
        'spread_pts': mean_pts,
        'spread_usd': mean_pts * cfg['mnq_usd_per_pt'],
        'se_pts': se_pts,
        'mde_pts': mde_pts,
        'mde_usd': mde_pts * cfg['mnq_usd_per_pt'],
        'mde_holm_pts': 3.24 * se_pts,  # worst Holm step, reported only
        'n_days': int(ok.sum()),
    }


def pass_check(cell_result, cfg=CONFIG):
    """Mechanical Stage 1a cell PASS check per prereg section 7 (5 gates).

    Returns (passed: bool, gates: dict[str, bool]).
    """
    b1 = cell_result['boot_1d']
    pc = cell_result['placebo_circ']
    po = cell_result['placebo_other']
    sg = cell_result['subgroups']

    def _pos(v):
        return bool(np.isfinite(v) and v > 0.0)

    g1 = bool(np.isfinite(cell_result['p_holm']) and cell_result['p_holm'] < cfg['holm_alpha'] and _pos(b1['rho_day']['ci95'][0]))
    g2 = bool(_pos(b1['rho_pool']['obs']) and _pos(b1['rho_pool']['ci95'][0]))
    g3 = bool(_pos(b1['rho_pday']['ci95'][0]) and _pos(b1['rho_ppool']['obs']))

    if pc is None or po is None:
        g4 = None  # placebos not run (noise seeds other than 0 and 1): harness checks Gates 1-3 + 5 only
    else:
        circ_thr = max(pc['rho_day_q95'], pc['rho_day_mean'] + 2.0 * pc['rho_day_sd'])
        other_thr = max(po['rho_day_q95'], po['rho_day_mean'] + 2.0 * po['rho_day_sd'])
        g4 = bool(
            np.isfinite(circ_thr) and np.isfinite(other_thr)
            and b1['rho_day']['obs'] > circ_thr
            and b1['rho_day']['obs'] > other_thr
        )

    g5 = bool(
        _pos(sg['rho_half1']) and _pos(sg['rho_half2'])
        and _pos(sg['rho_scale100']) and _pos(sg['rho_scale1'])
        and _pos(sg['rho_pre_oct20']) and _pos(sg['rho_post_oct20'])
        and _pos(sg['rho_leave_top5'])
    )  # v3 (job 26 MUST 2): top-5-day share is reported, not gated

    gates = {
        'G1_holm_primary': g1,
        'G2_pooled_consistency': g2,
        'G3_partial_ic': g3,
        'G4_placebo_clearance': g4,
        'G5_subsample_stability': g5,
    }
    return all(v for v in gates.values() if v is not None), gates


# ---------------------------------------------------------------------------
# End-to-end runner (synthetic or real)
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Runner (v3, Claude 2026-11-17): outcome-blind inputs load ONCE; outcomes (real or synthetic) per run
# ---------------------------------------------------------------------------
import store  # noqa: E402
RTH_OPEN_ET_S = store.RTH_OPEN_S  # 09:30 ET in the events' dec_sec convention = seconds since the 18:00 ET session open (55800).
# FIX 2026-11-17 after look 415: was 34200 (seconds after midnight), which put the descriptive event-time check on the wrong clock; registered cells unaffected.


def full_grid(cfg=CONFIG):
    """The T = 60 s grid [305, 23025]; every other registered / descriptive grid is a PREFIX of it."""
    return build_grid_indices(cfg['registered_delay_s'], 60, cfg=cfg)


def grid_len(T_s, delay_s=None, common_end_s=None, cfg=CONFIG):
    g = full_grid(cfg)
    end = common_end_s if common_end_s is not None else cfg['rth_end_guard_s'] - (cfg['registered_delay_s'] if delay_s is None else delay_s) - T_s
    return int(np.searchsorted(g, end, side='right'))


def prepare_inputs(dates, cfg=CONFIG, descriptive=True, events=None):
    """Outcome-blind inputs: feat1s feature columns, stall flags, tick-side imbalance, causal OFI scales.
    Never reads bid_px / ask_px."""
    g = full_grid(cfg)
    blind_cols = ['sec_utc', 'ofi_1s', 'stall_flag', 'tw_mp_mid', 'mp_mid_end', 'mp_div_last_end', 'tw_spread_ticks']
    raw, rth_starts, stall_1s, tr_full, ev_idx, tr_ev = [], [], [], [], [], []
    for d in dates:
        ft = pq.read_table(os.path.join(cfg['feat_dir'], f'feat_{d}.parquet'), columns=blind_cols).to_pandas()
        assert len(ft) == cfg['expected_feat_rows'], f'{d}: {len(ft)} rows'
        rth_starts.append(int(ft['sec_utc'].iloc[0]))
        raw.append(compute_raw_day_features(ft, cfg))
        stall_1s.append(ft['stall_flag'].to_numpy(dtype=bool))
        tk = pq.read_table(os.path.join(cfg['ticks_dir'], f'{d}.parquet'), columns=['ts_us', 'size', 'side']).to_pandas()
        tr_full.append(compute_tr_imb_30s(tk, rth_starts[-1], g, cfg=cfg))
        if events is not None:
            ei = events.get(d, np.zeros(0, dtype=np.int64))
            ev_idx.append(ei)
            tr_ev.append(compute_tr_imb_30s(tk, rth_starts[-1], ei, cfg=cfg) if len(ei) else np.zeros(0))
        del tk, ft
    ofi_stats = {}
    inp = {
        'dates': list(dates), 'grid': g, 'raw': raw, 'rth_starts': rth_starts, 'stall_1s': stall_1s, 'tr_full': tr_full,
        'ofi': {'OFI_30s': normalize_ofi_causal(dates, [r['ofi_30_raw'] for r in raw], [r['stall_free_30'] for r in raw], g, 30, cfg, stats=ofi_stats)},
        'ofi_stats': ofi_stats, 'ev_idx': ev_idx, 'tr_ev': tr_ev,
    }
    if descriptive:
        for name, key, w in (('OFI_5s', 'ofi_5_raw', 5), ('OFI_60s', 'ofi_60_raw', 60)):
            inp['ofi'][name] = normalize_ofi_causal(dates, [r[key] for r in raw], [r['stall_free_30'] for r in raw], g, w, cfg)
    return inp


def feature_on_grid(inp, d, name, n):
    """Feature `name` for day index d on the first n full-grid points, NaN where the 30 s window has a stall."""
    g = inp['grid'][:n]
    sf = inp['raw'][d]['stall_free_30'][g]
    v = inp['ofi'][name][d][:n] if name in inp['ofi'] else inp['raw'][d][name][g]
    return np.where(sf, v, np.nan)


def registered_features(inp, d, n):
    """The 3 registered features, jointly masked (a point enters only if all 3 are finite, section 3)."""
    f = {k: feature_on_grid(inp, d, k, n) for k in CONFIG['registered_features']}
    ok = np.isfinite(f['OFI_30s']) & np.isfinite(f['mp_mid_30s']) & np.isfinite(f['mp_last_30s'])
    return {k: np.where(ok, v, np.nan) for k, v in f.items()}


def feature_valid_counts(inp, cfg=CONFIG):
    """Outcome-blind per-day count of feature-valid points on each registered grid (checked BEFORE the look)."""
    out = {}
    for T in cfg['registered_horizons_s']:
        n = grid_len(T, cfg=cfg)
        out[T] = [int(np.isfinite(registered_features(inp, d, n)['OFI_30s']).sum()) for d in range(len(inp['dates']))]
    return out


def load_real_mids(dates, cfg=CONFIG):
    """REAL prices: only after the freeze check and the logged look."""
    return [mid_series_from_bbo(pq.read_table(os.path.join(cfg['feat_dir'], f'feat_{d}.parquet'), columns=['bid_px', 'ask_px']).to_pandas())
            for d in dates]


def synth_mids(n_days, seed, cfg=CONFIG):
    return [synth_mid_path(cfg['expected_feat_rows'], seed * 100003 + d_idx, cfg=cfg) for d_idx in range(n_days)]


def _rank01(x):
    return rankdata(x, method='average') / (len(x) + 1.0)


def planted_resid(f_ofi, tr):
    """OFI_30s rank-residualized within day on tr_imb_30s (rank OLS), standardized; 0 where invalid."""
    out = np.zeros(len(f_ofi))
    ok = np.isfinite(f_ofi) & np.isfinite(tr)
    if ok.sum() < 10:
        return out
    r = _ols_residuals(_rank01(f_ofi[ok]), _rank01(tr[ok])[:, None])
    sd = np.std(r)
    out[ok] = (r - r.mean()) / (sd if sd > 0 else 1.0)
    return out


def cell_data(inp, mids, T, delay=None, planted_rho=None, cfg=CONFIG):
    """Per-day features (dict), outcomes, controls on the grid of horizon T. Planted signal (v3 pin): kappa * resid
    is added to Delta_mid of the T = 60 s cell only, AFTER the controls are computed from the pure-noise path."""
    delay = cfg['registered_delay_s'] if delay is None else delay
    n = grid_len(T, delay_s=delay, cfg=cfg)
    g = inp['grid'][:n]
    feats, ys, Zs = {k: [] for k in cfg['registered_features']}, [], []
    for d in range(len(inp['dates'])):
        f = registered_features(inp, d, n)
        for k in feats:
            feats[k].append(f[k])
        r30 = compute_mid_returns(mids[d], g, cfg['control_ret_short_s'])
        r300 = compute_mid_returns(mids[d], g, cfg['control_ret_long_s'])
        tr = inp['tr_full'][d][:n]
        Zs.append(np.column_stack([r30, r300, tr]))
        y = compute_delta_mid(mids[d], g, delay, T)
        if planted_rho is not None and T == 60:
            resid = planted_resid(f['OFI_30s'], tr)
            r_p = 2.0 * np.sin(np.pi * planted_rho / 6.0)  # Pearson r giving Spearman rho for a bivariate normal
            ok = np.isfinite(y) & (resid != 0)
            kappa = r_p / np.sqrt(1.0 - r_p ** 2) * (np.std(y[ok]) if ok.sum() > 1 else 0.0)
            y = y + kappa * resid
        ys.append(y)
    return n, g, feats, ys, Zs


def run_cells(inp, mids, price_scales, nb, run_placebo, planted_rho=None, cfg=CONFIG):
    """The 6 registered cells: bootstrap, Holm, placebos (optional), subgroups, deciles, pass_check."""
    cells, raw_p, keys = {}, [], []
    for T in cfg['registered_horizons_s']:
        n, g, feats, ys, Zs = cell_data(inp, mids, T, planted_rho=planted_rho, cfg=cfg)
        for feat in cfg['registered_features']:
            f_days = feats[feat]
            pre = compute_cell_precomputed(f_days, ys, Zs)
            b1 = circular_block_bootstrap(pre, nb=nb, block_days=cfg['block_days_primary'], seed=cfg['boot_seed'])
            b5 = circular_block_bootstrap(pre, nb=nb, block_days=cfg['block_days_sens'], seed=cfg['boot5_seed'])
            pc = po = None
            if run_placebo:
                pc = placebo_circular_shift(f_days, ys, Zs, grid_step_s=cfg['grid_step_s'], min_shift_s=cfg['placebo_min_shift_s'],
                                            M=cfg['n_placebo'], seed=cfg['placebo_circ_seed'], nb=nb)
                po = placebo_other_day(f_days, ys, Zs, M=cfg['n_placebo'], seed=cfg['placebo_other_seed'], nb=nb)
            cells[(feat, T)] = {
                'feature': feat, 'T': T, 'n_obs': pre['n_obs'], 'min_day_pts': int(pre['day_sizes'].min()),
                'boot_1d': b1, 'boot_5d': b5, 'placebo_circ': pc, 'placebo_other': po,
                'subgroups': compute_subgroup_diagnostics(inp['dates'], price_scales, pre['rho_day_vec'], cfg=cfg),
                'decile': compute_decile_spread(f_days, ys, cfg=cfg),
            }
            raw_p.append(b1['rho_day']['p_one'])
            keys.append((feat, T))
    holm = holm_adjust(raw_p)
    stage_pass = False
    for k, ph in zip(keys, holm):
        cells[k]['p_holm'] = float(ph)
        cells[k]['passed'], cells[k]['gates'] = pass_check(cells[k], cfg=cfg)
        stage_pass = stage_pass or cells[k]['passed']
    return cells, stage_pass


def load_events(dates, cfg=CONFIG):
    """CUSUM / RANDOM decision seconds on clean dates (descriptive event-time check, section 6.5)."""
    if not os.path.exists(cfg['events_live_parquet']):
        return None, None
    ev = pd.read_parquet(cfg['events_live_parquet'], columns=['date', 'dec_sec', 'kind'])
    ev = ev[ev['date'].isin(set(dates)) & ev['kind'].isin(['CUSUM', 'RANDOM'])].copy()
    ev['i'] = np.round(ev['dec_sec']).astype(np.int64) - RTH_OPEN_ET_S
    ev = ev[(ev['i'] >= CONFIG['grid_start_s']) & (ev['i'] + CONFIG['registered_delay_s'] + 300 <= CONFIG['rth_end_guard_s'])]
    idx = {d: g['i'].to_numpy() for d, g in ev.groupby('date')}
    kinds = {d: g['kind'].to_numpy() for d, g in ev.groupby('date')}
    return idx, kinds


def _rho_day_ci(f_days, ys, Zs, nb, cfg=CONFIG):
    pre = compute_cell_precomputed(f_days, ys, Zs)
    if pre is None:
        return None
    b = circular_block_bootstrap(pre, nb=nb, block_days=1, seed=cfg['boot_seed'])
    return {'rho_day': b['rho_day']['obs'], 'ci95': b['rho_day']['ci95'], 'rho_pool': pre['rho_pool'], 'rho_pday': pre['rho_pday'], 'n_obs': pre['n_obs']}


def run_descriptive(inp, mids, nb, ev_kinds=None, cfg=CONFIG):
    """Uncounted descriptive outputs (sections 3, 5, 6.5). Never gated, never licenses Stage 1b."""
    out = {}
    D = len(inp['dates'])
    # stall drops on the T = 60 grid (accepted 5 s stall-flag lookahead, section 3)
    n60 = grid_len(60, cfg=cfg)
    out['stall_dropped_grid_pts'] = int(sum((~inp['raw'][d]['stall_free_30'][inp['grid'][:n60]]).sum() for d in range(D)))
    out['ofi_scale_paths'] = {k: v for k, v in inp['ofi_stats'].items() if k != 'scales'}
    # outcome-stall sensitivity: drop points whose outcome endpoint row is inside a stall
    sens = {}
    for T in cfg['registered_horizons_s']:
        n, g, feats, ys, Zs = cell_data(inp, mids, T, cfg=cfg)
        dl = cfg['registered_delay_s']
        ys_m = [np.where(inp['stall_1s'][d][g + dl - 1] | inp['stall_1s'][d][g + dl + T - 1], np.nan, ys[d]) for d in range(D)]
        for feat in cfg['registered_features']:
            pre = compute_cell_precomputed(feats[feat], ys_m, Zs)
            sens[f'{feat}|T={T}'] = {'rho_day': pre['rho_day'], 'rho_pool': pre['rho_pool'], 'n_obs': pre['n_obs']}
    out['outcome_stall_sensitivity'] = sens
    # T = 900 s for the registered features
    n, g, feats, ys, Zs = cell_data(inp, mids, 900, cfg=cfg)
    out['T900'] = {feat: _rho_day_ci(feats[feat], ys, Zs, nb, cfg) for feat in cfg['registered_features']}
    # descriptive feature variants at T = 60 and 300
    dv = {}
    for T in cfg['registered_horizons_s']:
        n, g, feats, ys, Zs = cell_data(inp, mids, T, cfg=cfg)
        for name in cfg['descriptive_features']:
            f_days = [feature_on_grid(inp, d, name, n) for d in range(D)]
            dv[f'{name}|T={T}'] = _rho_day_ci(f_days, ys, Zs, nb, cfg)
    out['descriptive_features'] = dv
    # delay decay curve on the common grid [305, 22980] at T = 60 s
    nd = grid_len(None, common_end_s=cfg['decay_common_end_s'], cfg=cfg)
    gd = inp['grid'][:nd]
    decay = {}
    for dly in cfg['decay_delays_s']:
        y_dec = [compute_delta_mid(mids[d], gd, dly, cfg['decay_horizon_s']) for d in range(D)]
        for feat in cfg['decay_features']:
            rhos = []
            for d in range(D):
                f = feature_on_grid(inp, d, feat, nd)
                ok = np.isfinite(f) & np.isfinite(y_dec[d])
                rhos.append(_spearman_1d(f[ok], y_dec[d][ok]) if ok.sum() >= 3 else np.nan)
            r = np.asarray(rhos)
            decay[f'{feat}|delay={dly}'] = {'rho_day': float(np.nanmean(r)), 'se_naive': float(np.nanstd(r, ddof=1) / np.sqrt(np.isfinite(r).sum()))}
    out['decay_curve'] = decay
    # outcome-blind collinearity of the 3 features + 3 controls (T = 60 grid, pooled ranks)
    n, g, feats, ys, Zs = cell_data(inp, mids, 60, cfg=cfg)
    M = np.column_stack([np.concatenate(feats[k]) for k in cfg['registered_features']] + [np.vstack(Zs)])
    M = M[np.all(np.isfinite(M), axis=1)]
    R = np.column_stack([_rank01(M[:, j]) for j in range(M.shape[1])])
    names = list(cfg['registered_features']) + list(cfg['control_names'])
    C = np.corrcoef(R, rowvar=False)
    out['collinearity'] = {'names': names, 'spearman': C.round(4).tolist(),
                           'partial_r2': {k: float(1.0 - np.var(_ols_residuals(R[:, j], R[:, 3:])) / np.var(R[:, j])) for j, k in enumerate(cfg['registered_features'])}}
    # event-time consistency on CUSUM / RANDOM decision seconds
    if ev_kinds is not None and inp['ev_idx']:
        evr = {}
        for T in cfg['registered_horizons_s']:
            rows = {k: [] for k in ('CUSUM', 'RANDOM')}
            for d in range(D):
                ei = inp['ev_idx'][d]
                if len(ei) == 0:
                    continue
                kinds = ev_kinds[inp['dates'][d]]
                sf = inp['raw'][d]['stall_free_30'][ei]
                k_grid = np.clip((ei - cfg['grid_start_s']) // cfg['grid_step_s'], 0, len(inp['grid']) - 1)
                scale = inp['ofi_stats']['scales'][d][k_grid]  # scale at the last grid point <= i (causal)
                fv = {'OFI_30s': inp['raw'][d]['ofi_30_raw'][ei] / np.maximum(scale, cfg['ofi_min_scale']),
                      'mp_mid_30s': inp['raw'][d]['mp_mid_30s'][ei], 'mp_last_30s': inp['raw'][d]['mp_last_30s'][ei]}
                y = compute_delta_mid(mids[d], ei, cfg['registered_delay_s'], T)
                for j in range(len(ei)):
                    if sf[j]:
                        rows[kinds[j]].append([fv['OFI_30s'][j], fv['mp_mid_30s'][j], fv['mp_last_30s'][j], y[j]])
            for kind, rr in rows.items():
                A = np.asarray(rr, dtype=np.float64).reshape(-1, 4)
                for jf, feat in enumerate(cfg['registered_features']):
                    ok = np.isfinite(A[:, jf]) & np.isfinite(A[:, 3])
                    evr[f'{kind}|{feat}|T={T}'] = {'rho_pool': _spearman_1d(A[ok, jf], A[ok, 3]) if ok.sum() >= 3 else np.nan, 'n': int(ok.sum())}
        out['event_time'] = evr
    return out


def _jsonable(o):
    if isinstance(o, dict):
        return {(k if isinstance(k, str) else '|'.join(map(str, k))): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.ndarray):
        return _jsonable(o.tolist())
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def write_json(obj, name, cfg=CONFIG):
    os.makedirs(cfg['out_dir'], exist_ok=True)
    p = os.path.join(cfg['out_dir'], name)
    with open(p + '.tmp', 'w') as f:
        json.dump(_jsonable(obj), f, indent=1)
    os.replace(p + '.tmp', p)
    return p


def format_summary(cells, stage_pass, header):
    lines = [f'{header} STAGE_PASS={stage_pass}']
    for (feat, T), c in cells.items():
        b1 = c['boot_1d']['rho_day']
        z = b1['obs'] / b1['se'] if (np.isfinite(b1['se']) and b1['se'] > 0) else np.nan
        pc = c['placebo_circ']
        lines.append(
            f"  CELL ({feat}, T={T}s): rho_day={b1['obs']:+.5f} CI=[{b1['ci95'][0]:+.5f},{b1['ci95'][1]:+.5f}] SE={b1['se']:.5f} z={z:+.2f} "
            f"CI5=[{c['boot_5d']['rho_day']['ci95'][0]:+.5f},{c['boot_5d']['rho_day']['ci95'][1]:+.5f}] p_holm={c['p_holm']:.4f} rho_pool={c['boot_1d']['rho_pool']['obs']:+.5f} rho_pday={c['boot_1d']['rho_pday']['obs']:+.5f} "
            f"circ_mean={(pc['rho_day_mean'] if pc else float('nan')):+.5f} min_day_pts={c['min_day_pts']} "
            f"dec_pts={c['decile']['spread_pts']:+.3f} mde_pts={c['decile']['mde_pts']:.3f} PASS={c['passed']} gates={c['gates']}")
    return '\n'.join(lines)


def harness_noise(inp, price_scales, seeds, cfg=CONFIG):
    """v3 section 10.1: 50 noise seeds, B = 2,000, full placebos on seeds 0 and 1 only."""
    recs, stage_passes = [], []
    for sd in seeds:
        t0 = time.time()
        mids = synth_mids(len(inp['dates']), sd, cfg)
        cells, sp = run_cells(inp, mids, price_scales, nb=cfg['synth_noise_n_boot'], run_placebo=(sd in cfg['synth_noise_placebo_seeds']), cfg=cfg)
        stage_passes.append(sp)
        for (feat, T), c in cells.items():
            b = c['boot_1d']
            recs.append({'seed': sd, 'feat': feat, 'T': T, 'p_raw': b['rho_day']['p_one'],
                         'z_day': b['rho_day']['obs'] / b['rho_day']['se'], 'z_pday': b['rho_pday']['obs'] / b['rho_pday']['se'],
                         'z_pool': b['rho_pool']['obs'] / b['rho_pool']['se'], 'gates': c['gates']})
        print(f'noise seed {sd}: stage_pass={sp} placebos={sd in cfg["synth_noise_placebo_seeds"]} {time.time() - t0:.1f}s', flush=True)
    df = pd.DataFrame(recs)
    n_rej = int((df['p_raw'] < 0.05).sum())
    summ = {'seeds': list(seeds), 'cell_draws': len(df), 'rej_p_lt_0.05': n_rej, 'rej_rate': n_rej / len(df),
            'sd_z_day': float(df['z_day'].std(ddof=1)), 'sd_z_pday': float(df['z_pday'].std(ddof=1)), 'sd_z_pool': float(df['z_pool'].std(ddof=1)),
            'mean_z_day': float(df['z_day'].mean()), 'stage_pass_count': int(sum(stage_passes))}
    summ['criteria'] = {
        'rej_rate_le_9pct': summ['rej_rate'] <= 0.09,
        'sd_z_day_in_0.80_1.25': 0.80 <= summ['sd_z_day'] <= 1.25,
        'sd_z_pday_in_0.75_1.35': 0.75 <= summ['sd_z_pday'] <= 1.35,
        'sd_z_pool_in_0.75_1.35': 0.75 <= summ['sd_z_pool'] <= 1.35,
        'stage_pass_le_5': summ['stage_pass_count'] <= 5,  # Amendment H1 (Gates 1-3 + 5 on seeds 2-49, all 5 on seeds 0-1)
    }
    summ['HARNESS_NOISE_PASS'] = all(summ['criteria'].values())
    return summ, df


def harness_planted(inp, price_scales, seed=1, cfg=CONFIG):
    """v3 section 10.2: strength A (rho ~ 0.06, all 5 gates) and B (rho ~ 0.022, SE band + Gate 1; other gates recorded)."""
    out = {}
    for label, rho in zip(('A', 'B'), cfg['synth_planted_rho']):
        mids = synth_mids(len(inp['dates']), seed, cfg)
        cells, sp = run_cells(inp, mids, price_scales, nb=cfg['n_boot'], run_placebo=True, planted_rho=rho, cfg=cfg)
        c = cells[('OFI_30s', 60)]
        b = c['boot_1d']['rho_day']
        others_pass = [k for k, v in cells.items() if v['passed'] and k != ('OFI_30s', 60)]
        rec = {'target_rho': rho, 'rho_day': b['obs'], 'se': b['se'], 'gates': c['gates'], 'passed': c['passed'],
               'circ_mean': c['placebo_circ']['rho_day_mean'], 'other_mean': c['placebo_other']['rho_day_mean'],
               'other_cells_passing': [f'{f}|{T}' for f, T in others_pass]}
        if label == 'A':
            rec['criteria'] = {'target_all_5_gates': c['passed'], 'placebo_means_within_0.005': abs(rec['circ_mean']) <= 0.005 and abs(rec['other_mean']) <= 0.005}
        else:
            rec['criteria'] = {'target_all_5_gates': bool(c['passed'])}  # Amendment H1: SE reported next to the section 9 guess, not gated
            rec['se_vs_guess_band'] = [0.0045, 0.0080]
        rec['PASS'] = all(rec['criteria'].values())
        out[label] = rec
        print(format_summary(cells, sp, f'PLANTED {label} rho={rho}'), flush=True)
    out['HARNESS_PLANTED_PASS'] = out['A']['PASS'] and out['B']['PASS']
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--synthetic', choices=['noise', 'planted'], default=None)
    ap.add_argument('--seeds', default='0-49', help='noise mode seed range a-b (v3: 0-49)')
    ap.add_argument('--seed', type=int, default=1, help='planted mode seed')
    ap.add_argument('--allow-partial', action='store_true', help='synthetic only: run on the dates built so far')
    args = ap.parse_args()

    sel = select_clean_dates(CONFIG)
    cnt = sel['counts']
    print(f"Clean dates: eligible={cnt['clean_eligible']} ready={cnt['ready']} missing_feat={cnt['missing_feat']} "
          f"({sel['clean_eligible'][0]}..{sel['clean_eligible'][-1]})", flush=True)

    if args.synthetic is None:
        # REAL MODE: freeze + completeness + outcome-blind point counts BEFORE the look; prices only after it
        sha = verify_freeze_sha(CONFIG)
        if sel['missing_feat_dates']:
            sys.exit(f"REFUSED (real mode): {len(sel['missing_feat_dates'])} clean dates missing: " + ', '.join(sel['missing_feat_dates'][:10]))
        dates = sel['clean_eligible']
        ev_idx, ev_kinds = load_events(dates)
        inp = prepare_inputs(dates, descriptive=True, events=ev_idx)
        fv = feature_valid_counts(inp)
        low = {T: [(d, n) for d, n in zip(dates, c) if n < CONFIG['min_valid_pts_per_day']] for T, c in fv.items()}
        if any(low.values()):
            sys.exit(f'REFUSED (real mode, before the look): days with < {CONFIG["min_valid_pts_per_day"]} feature-valid points: {low}')
        look_id = log_stage1a_look(CONFIG)
        print(f'Real mode: freeze sha={sha[:12]} look_id={look_id}', flush=True)
        mids = load_real_mids(dates)
        cells, sp = run_cells(inp, mids, sel['price_scales'], nb=CONFIG['n_boot'], run_placebo=True)
        desc = run_descriptive(inp, mids, nb=CONFIG['n_boot'], ev_kinds=ev_kinds)
        res = {'mode': 'real', 'look_id': look_id, 'prereg_sha256': sha, 'dates': dates, 'stage_pass': sp, 'cells': cells,
               'descriptive': desc, 'median_tw_spread_ticks': float(np.nanmedian([r['median_tw_spread_ticks'] for r in inp['raw']]))}
        print(format_summary(cells, sp, f'STAGE1A REAL days={len(dates)}'), flush=True)
        print('wrote', write_json(res, 'stage1a_real_result.json'), flush=True)
        return

    if sel['missing_feat_dates'] and not args.allow_partial:
        sys.exit(f"{len(sel['missing_feat_dates'])} clean dates not built yet; the harness must run on all 87 (or pass --allow-partial for a smoke test)")
    dates = sel['ready_dates']
    os.makedirs(CONFIG['out_dir'], exist_ok=True)
    inp = prepare_inputs(dates, descriptive=False)
    print(f"inputs ready: {len(dates)} days, OFI scale paths {({k: v for k, v in inp['ofi_stats'].items() if k != 'scales'})}", flush=True)
    tag = '' if not sel['missing_feat_dates'] else f'_partial{len(dates)}'
    if args.synthetic == 'noise':
        a, b = map(int, args.seeds.split('-'))
        summ, df = harness_noise(inp, sel['price_scales'], list(range(a, b + 1)))
        df.to_csv(os.path.join(CONFIG['out_dir'], f'harness_noise_cells{tag}.csv'), index=False)
        print(json.dumps(_jsonable(summ), indent=1), flush=True)
        print('wrote', write_json(summ, f'harness_noise{tag}.json'), flush=True)
    else:
        out = harness_planted(inp, sel['price_scales'], seed=args.seed)
        print(json.dumps(_jsonable({k: v for k, v in out.items()}), indent=1), flush=True)
        print('wrote', write_json(out, f'harness_planted{tag}.json'), flush=True)


if __name__ == '__main__':
    main()
