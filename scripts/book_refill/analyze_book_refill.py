"""Order-Book Resilience ("Refill Speed After Sweeps") Explore Study (J124).

Pre-registration: docs/BOOK_REFILL_PREREG_20261126.md
Ledger family:    book_refill_20261126 (ONE EXPLORE look, tests = 14)

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/book_refill/analyze_book_refill.py
"""
import argparse
import datetime
import gc
import json
import math
import os
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes')) else MAIN_ROOT

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'fire_sim')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import leaderboard as LB  # noqa: E402
if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')):
    LB.ROOT = MAIN_ROOT
if not os.path.exists(os.path.join(LB.REPO_ROOT, 'server', 'config', 'setupTypes.js')):
    LB.REPO_ROOT = MAIN_ROOT

import session_replay as SR  # noqa: E402

ET = ZoneInfo('America/New_York')
UTC = ZoneInfo('UTC')

LOOK_FAMILY = 'book_refill_20261126'
PREREG_REL = 'docs/BOOK_REFILL_PREREG_20261126.md'
BOOT_REPS = 2000
BOOT_SEED = 20261126
PLACEBO_REPS = 100
PLACEBO_SEED = 20261127
DISCOVERY_END = '2026-09-10'  # First 43 clean dates (2026-07-10..2026-09-10) vs Confirm 44 dates (2026-09-11..2026-11-16)


def verify_or_log_look():
    """Ensure ONE EXPLORE look exists in research_looks for family book_refill_20261126 before reading outcomes."""
    node_cwd = MAIN_ROOT if os.path.exists(os.path.join(MAIN_ROOT, 'node_modules')) else ROOT
    check_js = (
        "import { query } from './server/db.js';"
        "const r = await query('SELECT id, family, window_kind, tests FROM research_looks WHERE family = $1 ORDER BY id DESC LIMIT 1', [process.argv[1]]);"
        "console.log(JSON.stringify(r.rows[0] || null));"
        "process.exit(0);"
    )
    r = subprocess.run(['node', '--input-type=module', '-e', check_js, LOOK_FAMILY], capture_output=True, text=True, cwd=node_cwd)
    if r.returncode != 0:
        raise RuntimeError(f'look check failed: {r.stderr or r.stdout}')
    row = json.loads(r.stdout.strip().splitlines()[-1])
    if row is not None:
        return row

    payload = {
        'family': LOOK_FAMILY,
        'dataWindow': '2026-07-10..2026-11-16 (87 clean depth-era explore sessions; RTH+Globex)',
        'kind': 'EXPLORE',
        'tests': 14,
        'label': 'J124 order-book refill speed after sweeps (asymmetry, continuation, 15m range, 2m setup outcomes)',
        'script': 'scripts/book_refill/analyze_book_refill.py',
        'prereg': PREREG_REL,
        'ref': 'book_refill_20261126_explore_v1',
    }
    log_js = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r2 = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=node_cwd)
    if r2.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r2.stderr or r2.stdout}')
    r3 = subprocess.run(['node', '--input-type=module', '-e', check_js, LOOK_FAMILY], capture_output=True, text=True, cwd=node_cwd)
    row = json.loads(r3.stdout.strip().splitlines()[-1])
    if not row:
        raise RuntimeError('Look missing after log_look.mjs')
    return row


def extract_or_load_session(date_str, by_date, cache_dir):
    os.makedirs(cache_dir, exist_ok=True)
    cp = os.path.join(cache_dir, f'{date_str}.npz')
    if os.path.exists(cp):
        z = np.load(cp)
        sweeps = {k[3:]: z[k] for k in z.files if k.startswith('sw_')}
        grid = {k[3:]: z[k] for k in z.files if k.startswith('gr_')}
        return sweeps, grid

    sweeps, grid, _meta = SR.extract_one_session(date_str, by_date)
    save_dict = {f'sw_{k}': v for k, v in sweeps.items()}
    save_dict.update({f'gr_{k}': v for k, v in grid.items()})
    tmp = cp + '.tmp.npz'
    np.savez_compressed(tmp, **save_dict)
    os.replace(tmp, cp)
    return sweeps, grid


def day_block_diff_stats(day_vals, reps=BOOT_REPS, seed=BOOT_SEED, block_days=1):
    """Equal-weight daily-mean bootstrap across days. day_vals = list of (date, diff_val, n_a, n_b)."""
    valid = [(d, float(v), int(na), int(nb)) for d, v, na, nb in day_vals if np.isfinite(v)]
    g = len(valid)
    n_a_tot = sum(x[2] for x in valid)
    n_b_tot = sum(x[3] for x in valid)
    if g < 2:
        mean_v = float(valid[0][1]) if g == 1 else None
        return {
            'days': g, 'n_a': n_a_tot, 'n_b': n_b_tot,
            'mean_day': round(mean_v, 4) if mean_v is not None else None,
            'se_day': None, 'ci95': None, 'p_two': None,
        }
    vals = np.array([x[1] for x in valid], dtype=np.float64)
    mean_v = float(np.mean(vals))
    rng = np.random.default_rng(seed)
    if block_days == 1:
        idx = rng.integers(0, g, size=(reps, g))
        boot = vals[idx].mean(axis=1)
    else:
        n_blocks = int(math.ceil(g / block_days))
        starts = rng.integers(0, g, size=(reps, n_blocks))
        offs = np.arange(block_days)[None, None, :]
        idx = (starts[:, :, None] + offs) % g
        idx = idx.reshape(reps, n_blocks * block_days)[:, :g]
        boot = vals[idx].mean(axis=1)
    se = float(np.std(boot, ddof=1))
    lo, hi = np.quantile(boot, [0.025, 0.975])
    p_pos = float(np.mean(boot <= 0.0))
    p_neg = float(np.mean(boot >= 0.0))
    p_two = float(min(1.0, 2.0 * min(p_pos, p_neg)))
    return {
        'days': g, 'n_a': n_a_tot, 'n_b': n_b_tot,
        'mean_day': round(mean_v, 4),
        'se_day': round(se, 4),
        'ci95': [round(float(lo), 4), round(float(hi), 4)],
        'p_two': round(p_two, 5),
    }


def holm_adjust(pvals):
    """Return Holm-Bonferroni adjusted p-values preserving order (None stays None)."""
    indexed = [(i, p) for i, p in enumerate(pvals) if p is not None and np.isfinite(p)]
    out = [None] * len(pvals)
    if not indexed:
        return out
    indexed.sort(key=lambda x: x[1])
    m = len(indexed)
    running_max = 0.0
    for rank, (orig_i, p) in enumerate(indexed):
        adj = min(1.0, p * (m - rank))
        running_max = max(running_max, adj)
        out[orig_i] = round(float(running_max), 5)
    return out


def compute_15m_ranges(grid):
    """Compute exact forward 15-min [s+1..s+901) mid range at every second s of the grid using sliding deque / pandas rolling."""
    hi = pd.Series(grid['mid_high'])
    lo = pd.Series(grid['mid_low'])
    # For row s, window is [s+1 .. s+900] -> reverse, rolling(900).max() shifted!
    hi_f = hi.iloc[::-1].rolling(900, min_periods=900).max().iloc[::-1].shift(-1).to_numpy()
    lo_f = lo.iloc[::-1].rolling(900, min_periods=900).min().iloc[::-1].shift(-1).to_numpy()
    return hi_f - lo_f


def parse_fired_at_to_utc_us(series):
    """Convert naive ET fired_at strings/timestamps to UTC microseconds."""
    dt = pd.to_datetime(series, format='ISO8601')
    if dt.dt.tz is None:
        dt = dt.dt.tz_localize(ET, ambiguous='infer', nonexistent='shift_forward')
    dt_utc = dt.dt.tz_convert(UTC).dt.as_unit('us')
    return dt_utc.astype('int64').to_numpy(np.int64)


def run_study(cache_dir, out_json, out_md, limit_days=None):
    t0_all = time.time()
    look = verify_or_log_look()

    clean_sessions, by_date = SR.select_explore_sessions()
    if limit_days is not None:
        clean_sessions = clean_sessions[:limit_days]
    dates = [s['date'] for s in clean_sessions]
    print(f'Look #{look["id"]} verified. Processing {len(dates)} clean explore sessions ({dates[0]}..{dates[-1]})...', flush=True)

    # Load clean non-blind fire_sim primaries
    loaded_sim = LB.load_clean_sim_data(
        os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'),
        os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet'),
    )
    sim_df = loaded_sim['simulable_df'].copy()
    sim_df = sim_df[
        sim_df['session_date'].isin(set(dates))
        & sim_df['origin_status'].isin(['ACTIVE', 'SHADOW'])
        & sim_df['dollars_LIVE'].notna()
    ].copy()
    sim_df['fired_utc_us'] = parse_fired_at_to_utc_us(sim_df['fired_at'])
    sim_df['setup_dir'] = np.where(sim_df['direction'].astype(str).str.upper() == 'LONG', 1, -1)
    sim_by_date = {d: g.copy() for d, g in sim_df.groupby('session_date')}

    # Rolling trailing history per (track, tod_bucket): list of up to 20 days of arrays
    # track 0 = Globex, 1 = RTH
    hist_y = {(tr, b): [] for tr in (0, 1) for b in range(48)}
    hist_v = {(tr, b): [] for tr in (0, 1) for b in range(48)}
    hist_rng = {(tr, b): [] for tr in (0, 1) for b in range(48)}

    per_day_records = []
    setup_matches = []
    asymmetry_daily = {0: [], 1: []}

    # Store compact per-day data needed for discovery/confirm/placebo/partial checks
    rng_placebo = np.random.default_rng(PLACEBO_SEED)

    for idx_d, d in enumerate(dates):
        t_d = time.time()
        sw, gr = extract_or_load_session(d, by_date, cache_dir)
        sess_open_us = int(gr['sess_open_us'])
        rth_s = int(gr['rth_start_sec'])
        rth_e = int(gr['rth_end_sec'])
        n_secs = len(gr['mid_end'])

        sw_ts = sw['ts_us']
        sw_dir = sw['dir'].astype(np.int8)
        sw_rth = sw['is_rth'].astype(np.int8)
        sw_v = sw['v_exec'].astype(np.int32)
        sw_mid_pre = sw['mid_pre'].astype(np.float64)
        rp0_s = np.where(sw['refill_p0_s'] >= 0.0, sw['refill_p0_s'], 5.0)
        rpair_s = np.where(sw['refill_pair_s'] >= 0.0, sw['refill_pair_s'], 5.0)
        y_ref = np.log1p(rp0_s * 1000.0)
        y_pair = np.log1p(rpair_s * 1000.0)

        # TOD bucket (0..47) in 30-min intervals since 18:00 ET
        sw_sec = ((sw_ts - sess_open_us) // 1_000_000).astype(np.int64)
        sw_tod = np.clip((sw_sec // 1800).astype(np.int32), 0, 47)

        # Causal normalization from trailing <= 20 clean sessions (strictly prior dates)
        n_sw = len(sw_ts)
        z_ref = np.full(n_sw, np.nan, np.float64)
        is_slow = np.zeros(n_sw, dtype=bool)
        is_fast = np.zeros(n_sw, dtype=bool)
        is_heavy = np.zeros(n_sw, dtype=bool)

        # Cache reference stats per (tr, tod) for today
        ref_cache = {}
        for tr in (0, 1):
            for tod in np.unique(sw_tod[sw_rth == tr]):
                tod_i = int(tod)
                arr_y = np.concatenate(hist_y[(tr, tod_i)]) if hist_y[(tr, tod_i)] else np.empty(0, np.float64)
                arr_v = np.concatenate(hist_v[(tr, tod_i)]) if hist_v[(tr, tod_i)] else np.empty(0, np.int32)
                if len(arr_y) < 60:
                    parts_y = []
                    parts_v = []
                    for dtod in (-1, 0, 1):
                        tt = tod_i + dtod
                        if 0 <= tt < 48 and hist_y[(tr, tt)]:
                            parts_y.extend(hist_y[(tr, tt)])
                            parts_v.extend(hist_v[(tr, tt)])
                    arr_y = np.concatenate(parts_y) if parts_y else np.empty(0, np.float64)
                    arr_v = np.concatenate(parts_v) if parts_v else np.empty(0, np.int32)
                if len(arr_y) >= 60:
                    mu = float(np.mean(arr_y))
                    sd = max(0.1, float(np.std(arr_y, ddof=1)))
                    q25, q75 = np.quantile(arr_y, [0.25, 0.75])
                    vq75 = float(np.quantile(arr_v, 0.75))
                    ref_cache[(tr, tod_i)] = (mu, sd, float(q25), float(q75), vq75)

        for k in range(n_sw):
            tr = int(sw_rth[k])
            tod_i = int(sw_tod[k])
            rc = ref_cache.get((tr, tod_i))
            if rc is not None:
                mu, sd, q25, q75, vq75 = rc
            else:
                # Cold-start within-session causal trailing 60-min fallback
                t_k = sw_sec[k]
                m_fb = (sw_rth[:k] == tr) & (sw_sec[:k] >= t_k - 3600) & (sw_sec[:k] < t_k)
                if int(m_fb.sum()) >= 20:
                    ay = y_ref[:k][m_fb]
                    av = sw_v[:k][m_fb]
                    mu = float(np.mean(ay))
                    sd = max(0.1, float(np.std(ay, ddof=1)))
                    q25, q75 = np.quantile(ay, [0.25, 0.75])
                    vq75 = float(np.quantile(av, 0.75))
                else:
                    continue
            yk = y_ref[k]
            z_ref[k] = (yk - mu) / sd
            is_slow[k] = (yk >= q75)
            is_fast[k] = (yk <= q25)
            is_heavy[k] = (sw_v[k] > vq75)

        # Q0: Bid vs Ask asymmetry per track
        for tr in (1, 0):
            m_tr = (sw_rth == tr)
            m_bid = m_tr & (sw_dir == -1)
            m_ask = m_tr & (sw_dir == 1)
            if int(m_bid.sum()) >= 5 and int(m_ask.sum()) >= 5:
                asymmetry_daily[tr].append((
                    d,
                    float(np.mean(y_ref[m_bid]) - np.mean(y_ref[m_ask])),
                    int(m_bid.sum()), int(m_ask.sum()),
                    float(np.median(rp0_s[m_bid])), float(np.median(rp0_s[m_ask])),
                    float(np.mean(sw['refill_p0_s'][m_bid] < 0)), float(np.mean(sw['refill_p0_s'][m_ask] < 0)),
                    float(np.mean(y_pair[m_bid]) - np.mean(y_pair[m_ask])),
                ))

        # Outcomes strictly after t_obs = t_sweep + 5s -> s_dec = floor((t_obs - sess_open_us)/1e6)
        s_dec = ((sw_ts + 5_000_000 - sess_open_us) // 1_000_000).astype(np.int64)
        mid_end = gr['mid_end']
        stall = gr['stall']
        rng_15m = compute_15m_ranges(gr)

        # Causal TOD 15m range expectation from trailing sessions
        mu_rng_by_tod = {}
        for tr in (0, 1):
            for tod_i in range(48):
                if hist_rng[(tr, tod_i)]:
                    arr_r = np.array(hist_rng[(tr, tod_i)], dtype=np.float64)
                    mu_rng_by_tod[(tr, tod_i)] = float(np.mean(arr_r))

        # Evaluate per-sweep outcomes (strictly bounded within track)
        cont_30 = np.full(n_sw, np.nan, np.float64)
        cont_120 = np.full(n_sw, np.nan, np.float64)
        cont_300 = np.full(n_sw, np.nan, np.float64)
        r_during = np.full(n_sw, np.nan, np.float64)
        rng15_exc = np.full(n_sw, np.nan, np.float64)

        for tr in (0, 1):
            t_lo = rth_s if tr == 1 else 0
            t_hi = rth_e if tr == 1 else rth_s
            m_tr = (sw_rth == tr) & (s_dec >= t_lo) & (s_dec < t_hi)
            idxs = np.flatnonzero(m_tr)
            if len(idxs) == 0:
                continue
            sd_i = s_dec[idxs]
            ok_dec = (stall[sd_i] == 0) & np.isfinite(mid_end[sd_i])
            r_during[idxs[ok_dec]] = sw_dir[idxs[ok_dec]] * (mid_end[sd_i[ok_dec]] - sw_mid_pre[idxs[ok_dec]])

            for H, out_arr in ((30, cont_30), (120, cont_120), (300, cont_300)):
                ok_h = ok_dec & ((sd_i + H) < t_hi) & np.isfinite(mid_end[np.minimum(sd_i + H, n_secs - 1)])
                ii = idxs[ok_h]
                ss = sd_i[ok_h]
                out_arr[ii] = sw_dir[ii] * (mid_end[ss + H] - mid_end[ss])

            ok_r = ok_dec & ((sd_i + 900) < t_hi) & np.isfinite(rng_15m[sd_i])
            for ii, ss, tod_i in zip(idxs[ok_r], sd_i[ok_r], sw_tod[idxs[ok_r]]):
                mr = mu_rng_by_tod.get((tr, int(tod_i)))
                if mr is not None:
                    rng15_exc[ii] = rng_15m[ss] - mr

        # Build compact summary + daily arrays for (a), (b), and Placebos P1/P2
        day_obj = {'date': d, 'tracks': {}}
        for tr in (1, 0):
            t_lo = rth_s if tr == 1 else 0
            t_hi = rth_e if tr == 1 else rth_s
            m_valid = (sw_rth == tr) & np.isfinite(z_ref)
            m_slow = m_valid & is_slow
            m_fast = m_valid & is_fast

            tr_stats = {'n_total': int((sw_rth == tr).sum()), 'n_slow': int(m_slow.sum()), 'n_fast': int(m_fast.sum())}

            # Observed daily diffs
            for H, arr in (('30', cont_30), ('120', cont_120), ('300', cont_300)):
                ms = m_slow & np.isfinite(arr)
                mf = m_fast & np.isfinite(arr)
                tr_stats[f'cont_{H}'] = (
                    float(np.mean(arr[ms]) - np.mean(arr[mf])) if (ms.any() and mf.any()) else np.nan,
                    int(ms.sum()), int(mf.sum()),
                    float(np.mean(arr[ms])) if ms.any() else np.nan,
                    float(np.mean(arr[mf])) if mf.any() else np.nan,
                )
                # Heavy-sweep subset
                msh = ms & is_heavy
                mfh = mf & is_heavy
                tr_stats[f'heavy_cont_{H}'] = (
                    float(np.mean(arr[msh]) - np.mean(arr[mfh])) if (msh.any() and mfh.any()) else np.nan,
                    int(msh.sum()), int(mfh.sum()),
                )
                # Controlled for r_during (within-day OLS residual)
                mc = m_valid & np.isfinite(arr) & np.isfinite(r_during) & (is_slow | is_fast)
                if int(mc.sum()) >= 20 and np.std(r_during[mc]) > 1e-9:
                    x_d = r_during[mc]
                    y_c = arr[mc]
                    beta = float(np.cov(x_d, y_c, ddof=1)[0, 1] / np.var(x_d, ddof=1))
                    resid = arr - beta * r_during
                    msr = m_slow & np.isfinite(resid)
                    mfr = m_fast & np.isfinite(resid)
                    tr_stats[f'resid_cont_{H}'] = float(np.mean(resid[msr]) - np.mean(resid[mfr])) if (msr.any() and mfr.any()) else np.nan
                else:
                    tr_stats[f'resid_cont_{H}'] = np.nan

                # Continuous z_refill Spearman/Pearson correlation
                m_corr = m_valid & np.isfinite(arr)
                if int(m_corr.sum()) >= 20:
                    tr_stats[f'corr_{H}'] = float(pd.Series(z_ref[m_corr]).corr(pd.Series(arr[m_corr]), method='spearman'))
                else:
                    tr_stats[f'corr_{H}'] = np.nan

            msr = m_slow & np.isfinite(rng15_exc)
            mfr = m_fast & np.isfinite(rng15_exc)
            tr_stats['range_15m'] = (
                float(np.mean(rng15_exc[msr]) - np.mean(rng15_exc[mfr])) if (msr.any() and mfr.any()) else np.nan,
                int(msr.sum()), int(mfr.sum()),
                float(np.mean(rng15_exc[msr])) if msr.any() else np.nan,
                float(np.mean(rng15_exc[mfr])) if mfr.any() else np.nan,
            )

            # Placebo P1 (random valid timestamps in same track, matched counts) & P2 (within-TOD perm)
            valid_grid_secs = np.flatnonzero((np.arange(n_secs) >= t_lo) & (np.arange(n_secs) < t_hi - 305) & (stall == 0) & np.isfinite(mid_end))
            p1_diffs = {'30': np.full(PLACEBO_REPS, np.nan), '120': np.full(PLACEBO_REPS, np.nan), '300': np.full(PLACEBO_REPS, np.nan), 'range_15m': np.full(PLACEBO_REPS, np.nan)}
            p2_diffs = {'30': np.full(PLACEBO_REPS, np.nan), '120': np.full(PLACEBO_REPS, np.nan), '300': np.full(PLACEBO_REPS, np.nan), 'range_15m': np.full(PLACEBO_REPS, np.nan)}

            m_sf = m_valid & (is_slow | is_fast)
            if len(valid_grid_secs) > 50 and int(m_sf.sum()) >= 20:
                sf_slow = is_slow[m_sf]
                sf_fast = is_fast[m_sf]
                sf_dir = sw_dir[m_sf]
                n_sf = len(sf_slow)
                valid_rng_secs = np.flatnonzero((np.arange(n_secs) >= t_lo) & (np.arange(n_secs) < t_hi - 905) & (stall == 0) & np.isfinite(rng_15m))

                for rep in range(PLACEBO_REPS):
                    # P1: random timestamps
                    rs = rng_placebo.choice(valid_grid_secs, size=n_sf, replace=True)
                    for H_i, H_k in ((30, '30'), (120, '120'), (300, '300')):
                        mv = sf_dir * (mid_end[rs + H_i] - mid_end[rs])
                        ok = np.isfinite(mv)
                        ms_r = ok & sf_slow
                        mf_r = ok & sf_fast
                        if ms_r.any() and mf_r.any():
                            p1_diffs[H_k][rep] = float(np.mean(mv[ms_r]) - np.mean(mv[mf_r]))
                    if len(valid_rng_secs) > 50:
                        rs_r = rng_placebo.choice(valid_rng_secs, size=n_sf, replace=True)
                        tods_r = np.clip((rs_r // 1800).astype(np.int32), 0, 47)
                        exc_r = np.array([rng_15m[s_] - mu_rng_by_tod.get((tr, int(td_)), np.nan) for s_, td_ in zip(rs_r, tods_r)], dtype=np.float64)
                        ok = np.isfinite(exc_r)
                        if (ok & sf_slow).any() and (ok & sf_fast).any():
                            p1_diffs['range_15m'][rep] = float(np.mean(exc_r[ok & sf_slow]) - np.mean(exc_r[ok & sf_fast]))

                    # P2: within-TOD permutation of slow/fast labels
                    sf_tods = sw_tod[m_sf]
                    perm_slow = sf_slow.copy()
                    perm_fast = sf_fast.copy()
                    for td_ in np.unique(sf_tods):
                        mt = np.flatnonzero(sf_tods == td_)
                        if len(mt) > 1:
                            p_mt = rng_placebo.permutation(mt)
                            perm_slow[mt] = sf_slow[p_mt]
                            perm_fast[mt] = sf_fast[p_mt]
                    for H_k, arr in (('30', cont_30[m_sf]), ('120', cont_120[m_sf]), ('300', cont_300[m_sf])):
                        ok = np.isfinite(arr)
                        if (ok & perm_slow).any() and (ok & perm_fast).any():
                            p2_diffs[H_k][rep] = float(np.mean(arr[ok & perm_slow]) - np.mean(arr[ok & perm_fast]))
                    arr_r = rng15_exc[m_sf]
                    ok = np.isfinite(arr_r)
                    if (ok & perm_slow).any() and (ok & perm_fast).any():
                        p2_diffs['range_15m'][rep] = float(np.mean(arr_r[ok & perm_slow]) - np.mean(arr_r[ok & perm_fast]))

            tr_stats['p1_diffs'] = p1_diffs
            tr_stats['p2_diffs'] = p2_diffs
            day_obj['tracks'][tr] = tr_stats

        per_day_records.append(day_obj)

        # (c) Match clean fire_sim setups firing within (5s .. 120s] after sweep (and [0..120s] sensitivity)
        fday = sim_by_date.get(d)
        if fday is not None and len(sw_ts) > 0:
            for _, frow in fday.iterrows():
                tf = int(frow['fired_utc_us'])
                f_tr = 1 if str(frow['session']) == 'RTH' else 0
                f_dir = int(frow['setup_dir'])
                # Primary: sweeps strictly in [tf - 120s, tf - 5s] (full 5s refill causally observed)
                m_cand = (sw_rth == f_tr) & (sw_ts <= tf - 5_000_000) & (sw_ts >= tf - 120_000_000) & np.isfinite(z_ref)
                idx_c = np.flatnonzero(m_cand)
                if len(idx_c) > 0:
                    last_i = int(idx_c[-1])
                    setup_matches.append({
                        'session_date': d,
                        'tr': f_tr,
                        'origin_status': str(frow['origin_status']),
                        'setup_type': str(frow['setup_type']),
                        'dollars_LIVE': float(frow['dollars_LIVE']),
                        'filled_LIVE': bool(frow['filled_LIVE']),
                        'aligned': int(f_dir == int(sw_dir[last_i])),
                        'is_slow': bool(is_slow[last_i]),
                        'is_fast': bool(is_fast[last_i]),
                        'z_refill': float(z_ref[last_i]),
                        'dt_s': float((tf - sw_ts[last_i]) / 1e6),
                        'fired_sec': int((tf - sess_open_us) // 1_000_000),
                    })

        # Append today's data to trailing rolling history (strictly AFTER today's evaluation!)
        for tr in (0, 1):
            t_lo = rth_s if tr == 1 else 0
            t_hi = rth_e if tr == 1 else rth_s
            for tod_i in range(48):
                m_rt = (sw_rth == tr) & (sw_tod == tod_i)
                if m_rt.any():
                    hist_y[(tr, tod_i)].append(y_ref[m_rt])
                    if len(hist_y[(tr, tod_i)]) > 20:
                        hist_y[(tr, tod_i)].pop(0)
                    hist_v[(tr, tod_i)].append(sw_v[m_rt])
                    if len(hist_v[(tr, tod_i)]) > 20:
                        hist_v[(tr, tod_i)].pop(0)
                # Sample 1-minute grid points inside (tr, tod_i) for causal 15m range norm
                s_lo_b = max(t_lo, tod_i * 1800)
                s_hi_b = min(t_hi - 901, (tod_i + 1) * 1800)
                if s_hi_b > s_lo_b:
                    pts = np.arange(s_lo_b, s_hi_b, 60)
                    vals = rng_15m[pts]
                    vals = vals[(stall[pts] == 0) & np.isfinite(vals)]
                    if len(vals) > 0:
                        hist_rng[(tr, tod_i)].append(float(np.mean(vals)))
                        if len(hist_rng[(tr, tod_i)]) > 20:
                            hist_rng[(tr, tod_i)].pop(0)

        if (idx_d + 1) % 10 == 0 or (idx_d + 1) == len(dates):
            print(f'  [{idx_d+1}/{len(dates)}] {d}: {n_sw} sweeps ({time.time()-t_d:.2f}s)', flush=True)
        del sw, gr
        gc.collect()

    # -----------------------------------------------------------------------
    # Aggregate registered tests (14 primary tests) + Splits + Placebos
    # -----------------------------------------------------------------------
    primary_cells = []

    def add_primary(name, kind, track_lbl, day_tuples, p1_mat=None, p2_mat=None):
        full = day_block_diff_stats(day_tuples, block_days=1)
        b5 = day_block_diff_stats(day_tuples, block_days=5)
        h1 = day_block_diff_stats([x for x in day_tuples if x[0] <= DISCOVERY_END], block_days=1)
        h2 = day_block_diff_stats([x for x in day_tuples if x[0] > DISCOVERY_END], block_days=1)
        p1_info = None
        if p1_mat is not None and len(p1_mat) > 0:
            p1_means = np.nanmean(p1_mat, axis=0)
            p1_means = p1_means[np.isfinite(p1_means)]
            if len(p1_means) > 0 and full['mean_day'] is not None:
                p1_info = {
                    'placebo_mean': round(float(np.mean(p1_means)), 4),
                    'placebo_p95': round(float(np.quantile(p1_means, 0.95)), 4),
                    'obs_pct': round(float(np.mean(p1_means <= full['mean_day']) * 100.0), 1),
                    'obs_abs_pct': round(float(np.mean(np.abs(p1_means) <= abs(full['mean_day'])) * 100.0), 1),
                }
        p2_info = None
        if p2_mat is not None and len(p2_mat) > 0:
            p2_means = np.nanmean(p2_mat, axis=0)
            p2_means = p2_means[np.isfinite(p2_means)]
            if len(p2_means) > 0 and full['mean_day'] is not None:
                p2_info = {
                    'placebo_mean': round(float(np.mean(p2_means)), 4),
                    'placebo_p95': round(float(np.quantile(p2_means, 0.95)), 4),
                    'obs_pct': round(float(np.mean(p2_means <= full['mean_day']) * 100.0), 1),
                    'obs_abs_pct': round(float(np.mean(np.abs(p2_means) <= abs(full['mean_day'])) * 100.0), 1),
                }
        primary_cells.append({
            'name': name, 'group': kind, 'session': track_lbl,
            'full': full, 'block5': b5, 'discovery_h1': h1, 'confirm_h2': h2,
            'placebo_p1_random_ts': p1_info, 'placebo_p2_tod_perm': p2_info,
        })

    # Q0: Bid - Ask asymmetry (2 tests)
    for tr, tr_lbl in ((1, 'RTH'), (0, 'Globex')):
        tups = [(x[0], x[1], x[2], x[3]) for x in asymmetry_daily[tr]]
        add_primary(f'Q0_asymmetry_bid_minus_ask_{tr_lbl}', 'Q0_asymmetry', tr_lbl, tups)

    # (a) Continuation Slow - Fast (6 tests)
    for H in ('30', '120', '300'):
        for tr, tr_lbl in ((1, 'RTH'), (0, 'Globex')):
            tups = []
            p1_rows = []
            p2_rows = []
            for r in per_day_records:
                ts = r['tracks'][tr]
                v, na, nb, _ms, _mf = ts[f'cont_{H}']
                if np.isfinite(v):
                    tups.append((r['date'], v, na, nb))
                    p1_rows.append(ts['p1_diffs'][H])
                    p2_rows.append(ts['p2_diffs'][H])
            add_primary(
                f'Q_a_cont_{H}s_slow_minus_fast_{tr_lbl}', 'Q_a_continuation', tr_lbl, tups,
                p1_mat=np.vstack(p1_rows) if p1_rows else None,
                p2_mat=np.vstack(p2_rows) if p2_rows else None,
            )

    # (b) 15-min Range Expansion Slow - Fast (2 tests)
    for tr, tr_lbl in ((1, 'RTH'), (0, 'Globex')):
        tups = []
        p1_rows = []
        p2_rows = []
        for r in per_day_records:
            ts = r['tracks'][tr]
            v, na, nb, _ms, _mf = ts['range_15m']
            if np.isfinite(v):
                tups.append((r['date'], v, na, nb))
                p1_rows.append(ts['p1_diffs']['range_15m'])
                p2_rows.append(ts['p2_diffs']['range_15m'])
        add_primary(
            f'Q_b_range_15m_excess_slow_minus_fast_{tr_lbl}', 'Q_b_range_15m', tr_lbl, tups,
            p1_mat=np.vstack(p1_rows) if p1_rows else None,
            p2_mat=np.vstack(p2_rows) if p2_rows else None,
        )

    # (c) Setups within 2m after sweep (4 tests: With-Sweep / Against-Sweep x RTH / Globex)
    sm_df = pd.DataFrame(setup_matches)
    for aligned, al_lbl in ((1, 'with_sweep'), (0, 'against_sweep')):
        for tr, tr_lbl in ((1, 'RTH'), (0, 'Globex')):
            tups = []
            if len(sm_df) > 0:
                sub = sm_df[(sm_df['aligned'] == aligned) & (sm_df['tr'] == tr)]
                for d_s, g in sub.groupby('session_date', sort=True):
                    gs = g[g['is_slow']]
                    gf = g[g['is_fast']]
                    if len(gs) > 0 and len(gf) > 0:
                        tups.append((d_s, float(gs['dollars_LIVE'].mean() - gf['dollars_LIVE'].mean()), len(gs), len(gf)))
            add_primary(f'Q_c_setups_2m_{al_lbl}_slow_minus_fast_{tr_lbl}', 'Q_c_setups_2m', tr_lbl, tups)

    # Apply Holm-Bonferroni across all 14 primary tests
    p_holm = holm_adjust([c['full']['p_two'] for c in primary_cells])
    for c, ph in zip(primary_cells, p_holm):
        c['p_holm'] = ph
        f_ci = c['full']['ci95']
        h1_m = c['discovery_h1']['mean_day']
        h2_m = c['confirm_h2']['mean_day']
        enough_n = (c['full']['n_a'] >= 20) and (c['full']['n_b'] >= 20)
        ci_excl_0 = (f_ci is not None) and ((f_ci[0] > 0) or (f_ci[1] < 0))
        same_halves = (h1_m is not None) and (h2_m is not None) and (h1_m * h2_m > 0)
        p1_ok = (c['placebo_p1_random_ts'] is None) or (c['placebo_p1_random_ts']['obs_abs_pct'] >= 95.0)
        p2_ok = (c['placebo_p2_tod_perm'] is None) or (c['placebo_p2_tod_perm']['obs_abs_pct'] >= 95.0)
        is_lead = bool(enough_n and (ph is not None and ph < 0.10) and ci_excl_0 and same_halves and p1_ok and p2_ok)
        c['n_ge_20'] = enough_n
        c['same_sign_halves'] = same_halves
        c['verdict'] = 'LEAD' if is_lead else ('THIN_N_LT_20' if not enough_n else 'NOT_SHOWN')

    # Diagnostics: r_during-controlled continuation, Heavy Sweeps, Spearman corr, Q0 summary, setup details
    diag_a = {}
    for H in ('30', '120', '300'):
        for tr, tr_lbl in ((1, 'RTH'), (0, 'Globex')):
            resid_tups = [(r['date'], r['tracks'][tr][f'resid_cont_{H}'], 1, 1) for r in per_day_records if np.isfinite(r['tracks'][tr][f'resid_cont_{H}'])]
            heavy_tups = [(r['date'], r['tracks'][tr][f'heavy_cont_{H}'][0], r['tracks'][tr][f'heavy_cont_{H}'][1], r['tracks'][tr][f'heavy_cont_{H}'][2]) for r in per_day_records if np.isfinite(r['tracks'][tr][f'heavy_cont_{H}'][0])]
            corr_tups = [(r['date'], r['tracks'][tr][f'corr_{H}'], 1, 1) for r in per_day_records if np.isfinite(r['tracks'][tr][f'corr_{H}'])]
            diag_a[f'{tr_lbl}_{H}s'] = {
                'resid_on_r_during': day_block_diff_stats(resid_tups),
                'heavy_sweeps_only': day_block_diff_stats(heavy_tups),
                'spearman_z_vs_cont': day_block_diff_stats(corr_tups),
            }

    diag_q0 = {}
    for tr, tr_lbl in ((1, 'RTH'), (0, 'Globex')):
        rows_q0 = asymmetry_daily[tr]
        diag_q0[tr_lbl] = {
            'days': len(rows_q0),
            'n_bid_sweeps': sum(x[2] for x in rows_q0),
            'n_ask_sweeps': sum(x[3] for x in rows_q0),
            'median_of_daily_med_bid_s': round(float(np.median([x[4] for x in rows_q0])), 4) if rows_q0 else None,
            'median_of_daily_med_ask_s': round(float(np.median([x[5] for x in rows_q0])), 4) if rows_q0 else None,
            'mean_bid_censored_5s_pct': round(float(np.mean([x[6] for x in rows_q0]) * 100.0), 2) if rows_q0 else None,
            'mean_ask_censored_5s_pct': round(float(np.mean([x[7] for x in rows_q0]) * 100.0), 2) if rows_q0 else None,
            'pair_bid_minus_ask_logms': day_block_diff_stats([(x[0], x[8], x[2], x[3]) for x in rows_q0]),
        }

    diag_c = {}
    if len(sm_df) > 0:
        for aligned, al_lbl in ((1, 'with_sweep'), (0, 'against_sweep')):
            for tr, tr_lbl in ((1, 'RTH'), (0, 'Globex')):
                sub = sm_df[(sm_df['aligned'] == aligned) & (sm_df['tr'] == tr)]
                gs = sub[sub['is_slow']]
                gf = sub[sub['is_fast']]
                diag_c[f'{al_lbl}_{tr_lbl}'] = {
                    'n_total_matched': int(len(sub)),
                    'n_slow': int(len(gs)),
                    'n_fast': int(len(gf)),
                    'slow_pooled_mean_usd': round(float(gs['dollars_LIVE'].mean()), 2) if len(gs) else None,
                    'fast_pooled_mean_usd': round(float(gf['dollars_LIVE'].mean()), 2) if len(gf) else None,
                    'slow_active_n': int((gs['origin_status'] == 'ACTIVE').sum()),
                    'fast_active_n': int((gf['origin_status'] == 'ACTIVE').sum()),
                    'slow_wr_pct': round(float((gs['dollars_LIVE'] > 0).mean() * 100.0), 1) if len(gs) else None,
                    'fast_wr_pct': round(float((gf['dollars_LIVE'] > 0).mean() * 100.0), 1) if len(gf) else None,
                }

    out = {
        'generated_at': datetime.datetime.now(UTC).isoformat(timespec='seconds'),
        'elapsed_s': round(time.time() - t0_all, 1),
        'look': look,
        'prereg': PREREG_REL,
        'sample': {
            'era': f'{dates[0]}..{dates[-1]}',
            'n_sessions': len(dates),
            'discovery_h1': f'{dates[0]}..{max(d for d in dates if d <= DISCOVERY_END)} ({sum(d <= DISCOVERY_END for d in dates)} sessions)',
            'confirm_h2': f'{min(d for d in dates if d > DISCOVERY_END)}..{dates[-1]} ({sum(d > DISCOVERY_END for d in dates)} sessions)',
            'sealed_excluded': '2025-05-17..2026-06-14',
            'forward_excluded': '>= 2026-11-17',
        },
        'primary_cells': primary_cells,
        'diagnostics': {
            'Q0_asymmetry_details': diag_q0,
            'Q_a_controls_and_heavy': diag_a,
            'Q_c_setup_details': diag_c,
        },
    }

    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json + '.tmp', 'w') as f:
        json.dump(out, f, indent=2)
    os.replace(out_json + '.tmp', out_json)

    md_text = render_markdown(out)
    with open(out_md + '.tmp', 'w') as f:
        f.write(md_text)
    os.replace(out_md + '.tmp', out_md)
    print(f'Done in {out["elapsed_s"]}s. Wrote {out_json} and {out_md}.', flush=True)
    return out


def render_markdown(out):
    leads = [c for c in out['primary_cells'] if c['verdict'] == 'LEAD']
    lines = [
        '# Order-Book Resilience — Refill Speed After Sweeps (J124, Explore)',
        '',
        f"- **Look ID:** #{out['look']['id']} (`{out['look']['family']}`, `EXPLORE`, `tests={out['look']['tests']}`)",
        f"- **Prereg:** `{out['prereg']}`",
        f"- **Sample:** `{out['sample']['n_sessions']}` clean explore sessions `{out['sample']['era']}` (Discovery H1: `{out['sample']['discovery_h1']}`; Confirm H2: `{out['sample']['confirm_h2']}`). Sealed `2025-05-17..2026-06-14` and forward `>= 2026-11-17` never read.",
        f"- **Summary Verdict:** **{len(leads)} / {len(out['primary_cells'])} primary cells cleared LEAD bar** (explore-era only -> LEAD for future forward test, never live).",
        '',
        '## 14 Primary Registered Cells (1-Day Block Bootstrap + Holm-Bonferroni)',
        '| Cell | Days | N_A / N_B | Mean Diff | 95% CI (1-day) | 5-day CI | H1 (Disc) | H2 (Conf) | Holm p | P1 RandTS % | P2 TOD % | Verdict |',
        '|---|---:|---:|---:|---|---|---|---|---:|---:|---:|---|',
    ]
    for c in out['primary_cells']:
        f = c['full']
        b5 = c['block5']
        h1 = c['discovery_h1']
        h2 = c['confirm_h2']
        p1 = c['placebo_p1_random_ts']['obs_abs_pct'] if c['placebo_p1_random_ts'] else '-'
        p2 = c['placebo_p2_tod_perm']['obs_abs_pct'] if c['placebo_p2_tod_perm'] else '-'
        lines.append(
            f"| `{c['name']}` | {f['days']} | {f['n_a']} / {f['n_b']} | {f['mean_day']} | {f['ci95']} | {b5['ci95']} | {h1['mean_day']} | {h2['mean_day']} | {c['p_holm']} | {p1} | {p2} | **{c['verdict']}** |"
        )

    lines += ['', '## Q0: Bid vs Ask Refill Profile']
    for tr_lbl, d in out['diagnostics']['Q0_asymmetry_details'].items():
        lines.append(
            f"- **{tr_lbl} (`{d['days']}` days):** Bid N={d['n_bid_sweeps']} (med `{d['median_of_daily_med_bid_s']} s`, >5s `{d['mean_bid_censored_5s_pct']}%`) vs Ask N={d['n_ask_sweeps']} (med `{d['median_of_daily_med_ask_s']} s`, >5s `{d['mean_ask_censored_5s_pct']}%`); pair Bid-Ask log-ms `{d['pair_bid_minus_ask_logms']['mean_day']}` CI95 `{d['pair_bid_minus_ask_logms']['ci95']}`."
        )

    lines += ['', '## Diagnostics: `r_during`-Controlled Continuation, Heavy Sweeps & Continuous Correlation']
    for k, d in out['diagnostics']['Q_a_controls_and_heavy'].items():
        lines.append(
            f"- **`{k}`:** resid_on_r_during `{d['resid_on_r_during']['mean_day']}` {d['resid_on_r_during']['ci95']} | heavy_only `{d['heavy_sweeps_only']['mean_day']}` {d['heavy_sweeps_only']['ci95']} (N={d['heavy_sweeps_only']['n_a']}/{d['heavy_sweeps_only']['n_b']}) | spearman `{d['spearman_z_vs_cont']['mean_day']}` {d['spearman_z_vs_cont']['ci95']}"
        )

    lines += ['', '## Diagnostics: Setups Within 2 min After Sweep (`fire_sim LIVE`, `ACTIVE+SHADOW`)']
    for k, d in out['diagnostics']['Q_c_setup_details'].items():
        lines.append(
            f"- **`{k}`:** matched={d['n_total_matched']} | Slow N={d['n_slow']} (ACTIVE {d['slow_active_n']}, mean `${d['slow_pooled_mean_usd']}`, WR {d['slow_wr_pct']}%) vs Fast N={d['n_fast']} (ACTIVE {d['fast_active_n']}, mean `${d['fast_pooled_mean_usd']}`, WR {d['fast_wr_pct']}%)"
        )
    lines.append('')
    return '\n'.join(lines)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache-dir', default=os.path.join(ROOT, 'scratch', 'book_refill_cache_20261126'))
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'reports', 'book_refill_2026-11-26.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'reports', 'book_refill_2026-11-26.md'))
    ap.add_argument('--limit-days', type=int, default=None)
    args = ap.parse_args()
    run_study(args.cache_dir, args.out_json, args.out_md, limit_days=args.limit_days)
