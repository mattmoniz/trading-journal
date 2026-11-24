"""Amendment A2 (J44): 2-Year History Backtest of Model R Forecast Sizing (ARM_2 IV_RIDGE_MAX & ARM_3 GARCH_MAX).

Spec: docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md (Amendment A2).
Population: J33 market-mechanics explore replays (2023-03-09..2025-05-16; sealed
2025-05-17..2026-06-14 never read; market entries cv-126).

Reuses existing helpers (hr-022):
  - scripts/fire_sim/model_r_shadow.py
  - scripts/fire_sim/model_r_forecast_sizing.py
  - scripts/fire_sim/leaderboard.py
  - scripts/msm/store.py, fills.py
"""
import argparse
import json
import math
import os
import sys
import time
import numpy as np
import pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = (
    ROOT
    if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes'))
    else os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))
)

MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
LIB_DIR = os.path.join(ROOT, 'scripts', 'lib')
for _p in (HERE, MSM_DIR, LIB_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_ENV_PATH = os.path.join(MAIN_ROOT, '.env')
if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH, 'r', encoding='utf-8') as _ef:
        for _line in _ef:
            _line = _line.strip()
            if _line and not _line.startswith('#') and '=' in _line:
                _k, _v = _line.split('=', 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

import fills
import store
import leaderboard as LB
import model_r_shadow as MRS
import model_r_forecast_sizing as MRFS

EXPLORE_FROM = '2023-03-09'
EXPLORE_TO = '2025-05-16'
HALF_A_END = '2024-04-12'
HALF_B_START = '2024-04-15'

PREREG_FAMILY_A2 = 'model_r_forecast_sizing_history_20261123'
PREREG_DOC = 'docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md'
N_TESTS_A2 = 2


def load_or_build_iv_oof_ridge(cache_path):
    """Load or compute walk-forward OOF Ridge predictions strictly on Explore (<= 2025-05-16)."""
    if os.path.exists(cache_path):
        with open(cache_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        MRFS.assert_no_sealed(list(data['oof_ridge'].keys()), 'iv_oof_cache')
        return data['oof_ridge']

    scratch_dir = os.path.join(MAIN_ROOT, 'scratch')
    if scratch_dir not in sys.path:
        sys.path.insert(0, scratch_dir)
    import explore_nq_es_iv_mine as iv_mine
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import RobustScaler

    nq, es, iv, roll_sessions = iv_mine.load_data()
    MRFS.assert_no_sealed(nq['ts'].dt.strftime('%Y-%m-%d').unique(), 'iv_mine_nq')
    MRFS.assert_no_sealed(es['ts'].dt.strftime('%Y-%m-%d').unique(), 'iv_mine_es')
    MRFS.assert_no_sealed(iv['trade_date'].unique(), 'iv_mine_iv')

    daily, _, _, _, _, _ = iv_mine.build_session_table(nq, es, iv, roll_sessions)
    feat_cols = [
        'adr20_pct', 'iv_exp_move_pct', 'iv_term_ratio', 'iv_term_ratio_pct_roll60',
        'vxn_vix_spread', 'iv_slope_9d_30d', 'vvix_pct_roll60', 'vrp_z',
        'glx_nq_range_ratio', 'glx_es_range_ratio', 'glx_nq_es_div_z',
        'glx_nq_close_pos', 'glx_end_ewma_bp', 'glx_vol_ratio', 'prev_rth_range_ratio',
        'glx_vs_iv_exp',
    ]
    mat = daily.dropna(subset=feat_cols + ['log_rth_range', 'rth_trend_ratio']).copy()
    mat = mat[~mat['is_roll_session']].copy()

    min_tr = 150
    X_all = mat[feat_cols].values
    y_rng = mat['log_rth_range'].values
    pred_ridge = np.full(len(mat), np.nan)
    for t in range(min_tr, len(mat)):
        sc = RobustScaler().fit(X_all[:t])
        m_r = Ridge(alpha=20.0).fit(sc.transform(X_all[:t]), y_rng[:t])
        pred_ridge[t] = float(m_r.predict(sc.transform(X_all[t:t + 1]))[0])

    oof = mat.iloc[min_tr:].copy()
    oof_dates = [str(d)[:10] for d in oof.index]
    MRFS.assert_no_sealed(oof_dates, 'iv_oof_dates')
    oof_ridge = {str(d)[:10]: float(p) for d, p in zip(oof.index, pred_ridge[min_tr:])}

    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, 'w', encoding='utf-8') as f:
        json.dump({
            'oof_n': len(oof_ridge),
            'oof_span': f'{min(oof_dates)}..{max(oof_dates)}',
            'oof_ridge': oof_ridge,
        }, f, indent=2)
    return oof_ridge


def _causal_mm_eb_stats(train_df):
    """Compute causal (family -> (shrunk_mean, trade_sd)) and grand fallback from train_df."""
    if train_df is None or len(train_df) == 0:
        return {}, None, None
    pooled_sd = LB.per_trade_sd(train_df, col='dollars_R')
    fam_rows = []
    for fam, grp in train_df.groupby('family'):
        n, n_filled, g, raw_mean, day_se = LB.day_clustered_stats(
            grp, col='dollars_R', pooled_sd=pooled_sd, filled_col='filled_R',
        )
        tsd = LB.per_trade_sd(grp, col='dollars_R')
        fam_rows.append({
            'family': fam,
            'n': n,
            'n_filled': n_filled,
            'days': g,
            'raw_mean': raw_mean,
            'day_se': day_se,
            'trade_sd': tsd,
        })
    mu0, v0, tau2_fam = LB._grand_mean_and_tau2(fam_rows, train_df['dollars_R'].astype(float).values, pooled_sd)
    fam_map = {}
    for r in fam_rows:
        sm, _, _ = LB._eb_shrink(r['raw_mean'], r['day_se'], mu0, tau2_fam, parent_var=v0)
        tsd = r['trade_sd'] if (r['trade_sd'] is not None and r['trade_sd'] > 0) else pooled_sd
        fam_map[r['family']] = (float(sm), float(tsd) if tsd is not None else None)
    return fam_map, float(mu0), (float(pooled_sd) if pooled_sd is not None else None)


def _build_1m_mtm_path(min_grp, entry_price, side, t_entry, t_exit, open_us):
    """Build 1-minute MTM path [(t_sec, open_pnl_1ct), ...] strictly between t_entry and t_exit."""
    if min_grp is None or len(min_grp) == 0:
        return []
    secs = min_grp['sec'].values
    closes = min_grp['c'].values
    lo = int(np.searchsorted(secs, t_entry, side='right'))
    hi = int(np.searchsorted(secs, t_exit, side='left'))
    if hi <= lo:
        return []
    path = []
    for k in range(lo, hi):
        pnl_1ct = (float(closes[k]) - float(entry_price)) * side * fills.DOLLARS_PER_POINT
        path.append((float(secs[k]), float(pnl_1ct)))
    return path


def prepare_j44_records(events_path, oof_ridge):
    """Load J33 explore events + NQ 1m bars + GARCH + OOF IV Ridge and build causal records_by_day."""
    with open(events_path, 'r', encoding='utf-8') as f:
        raw = json.load(f)
    events = raw['events']
    MRFS.assert_no_sealed([e['sessionDate'] for e in events], 'j44_events_sessionDate')
    MRFS.assert_no_sealed([e['entryTs'] for e in events], 'j44_events_entryTs')
    MRFS.assert_no_sealed([e['exitTs'] for e in events], 'j44_events_exitTs')

    nq_min_path = os.path.join(MAIN_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')
    minutes_df = pd.read_parquet(nq_min_path)
    minutes_df = minutes_df[minutes_df['date'].astype(str) <= EXPLORE_TO].copy()
    MRFS.assert_no_sealed(minutes_df['date'].unique(), 'nq_minutes_explore')

    span = MRS._load_ewma_span()
    ewma_lut = MRS.build_ewma_sigma_lut(minutes_df, span)

    garch_by_date = MRFS.load_garch_vol_scale_by_date(max_date=EXPLORE_TO)
    MRFS.assert_no_sealed(list(garch_by_date.keys()), 'garch_by_date')
    garch_sorted = sorted(garch_by_date.keys())

    # Pre-group 1m bars by session date for fast MTM path construction
    min_by_date = {str(d): grp.sort_values('sec') for d, grp in minutes_df.groupby('date')}

    # Build events DataFrame for causal fit_var_hold + EB stats
    rows = []
    for idx, e in enumerate(events):
        d = str(e['sessionDate'])
        sd_eff = MRFS.effective_session_date(e['entryTs'])
        open_us = store.session_open_utc_us(sd_eff)
        t_dec = MRS._ts_to_session_sec(e['entryTs'], open_us)
        t_entry = MRS._ts_to_session_sec(e.get('actualEntryTs') or e['entryTs'], open_us)
        t_exit = MRS._ts_to_session_sec(e.get('actualExitTs') or e['exitTs'], open_us)
        entry_rec = ewma_lut.get(sd_eff)
        sigma_ewma = None
        if entry_rec is not None:
            import features_2g as F2G
            c_sec = F2G.cutoff_bar_sec(t_dec)
            val = F2G.lookup_decayed_ewma(entry_rec, c_sec, span)
            if val is not None and math.isfinite(val) and val > 0:
                sigma_ewma = float(val)

        is_rth = (str(e['sessionType']) == 'RTH')
        side = 1.0 if str(e['direction']) == 'LONG' else -1.0
        exit_how = str(e.get('exitHow', 'TIME'))
        outcome_r = 'TARGET_HIT' if exit_how == 'TARGET' else exit_how
        slip_d = 0.0 if outcome_r == 'TARGET_HIT' else float(fills.REALISTIC.slip(is_rth) * fills.DOLLARS_PER_POINT)

        rows.append({
            'id': idx + 1,
            'session_date': d,
            'session': str(e['sessionType']),
            'rth': is_rth,
            'family': str(e['family']),
            'kind': 'MARKET_MECHANICS',
            'filled_R': True,
            'sigma_at_fire': sigma_ewma,
            'mae_pts_R': float(e['maePts']),
            'dollars_R': float(e['pnlLag']),
            'outcome_R': outcome_r,
            'exit_slip_dollars': slip_d,
            't_dec': float(t_dec),
            't_entry': float(t_entry),
            't_exit': float(t_exit),
            'sd_eff': sd_eff,
            'entry_price': float(e['entryPrice']),
            'side': side,
            'half': str(e['half']),
        })

    ev_df = pd.DataFrame(rows).sort_values(['session_date', 't_dec', 'id']).reset_index(drop=True)

    garch_missing_sessions = 0
    garch_total_sessions = 0
    iv_covered_rth_fires = 0
    total_rth_fires = 0

    records_by_day = {}
    for d, day_df in ev_df.groupby('session_date', sort=True):
        garch_total_sessions += 1
        train_df = ev_df[ev_df['session_date'] < d]
        fam_map, mu0, pooled_sd = _causal_mm_eb_stats(train_df)
        kill_buf_1ct = MRS.compute_kill_buffer_per_contract(minutes_df, d)

        sigma_garch_d = MRFS.lookup_garch_forecast_for_session(d, garch_by_date, garch_sorted, kappa_g=MRFS.KAPPA_G)
        if sigma_garch_d is None:
            garch_missing_sessions += 1

        y_iv = oof_ridge.get(d)
        sigma_iv_d = MRFS.compute_sigma_iv(y_iv, kappa_iv=MRFS.KAPPA_IV) if y_iv is not None else None

        day_recs = []
        for r in day_df.itertuples():
            min_grp = min_by_date.get(r.sd_eff)
            open_us = store.session_open_utc_us(r.sd_eff)
            is_rth = bool(r.rth)
            if is_rth:
                total_rth_fires += 1
                if sigma_iv_d is not None:
                    iv_covered_rth_fires += 1

            sigma_ewma = float(r.sigma_at_fire) if (r.sigma_at_fire is not None and pd.notna(r.sigma_at_fire)) else None
            sigma_iv = sigma_iv_d if is_rth else None
            sigma_garch = sigma_garch_d

            sigma_eff = {
                'BASELINE_EWMA': MRFS.apply_safety_floor(sigma_ewma, None),
                'IV_RIDGE_MAX': MRFS.apply_safety_floor(sigma_ewma, sigma_iv),
                'GARCH_MAX': MRFS.apply_safety_floor(sigma_ewma, sigma_garch),
            }

            var_holds = {}
            for arm in ('BASELINE_EWMA', 'IV_RIDGE_MAX', 'GARCH_MAX'):
                vh, _ = MRS.fit_var_hold(
                    train_df, r.family, 'MARKET_MECHANICS', sigma_eff[arm],
                    min_var_samples=MRS.MIN_VAR_SAMPLES_DEFAULT,
                )
                var_holds[arm] = vh

            shrunk_mean, trade_sd = fam_map.get(r.family, (mu0, pooled_sd))
            mtm_path = _build_1m_mtm_path(min_grp, r.entry_price, r.side, r.t_entry, r.t_exit, open_us)

            day_recs.append({
                'id': int(r.id),
                'session_date': d,
                'rth': is_rth,
                't_dec': float(r.t_dec),
                'sigma_ewma': sigma_ewma,
                'sigma_iv': sigma_iv,
                'sigma_garch': sigma_garch,
                'sigma_eff': sigma_eff,
                'var_hold': var_holds,
                'shrunk_mean': shrunk_mean,
                'trade_sd': trade_sd,
                'filled': True,
                't_entry': float(r.t_entry),
                't_exit': float(r.t_exit),
                'dollars_1ct': float(r.dollars_R),
                'mtm_path': mtm_path,
            })

        records_by_day[d] = {
            'kill_buf_1ct': kill_buf_1ct,
            'fires': day_recs,
        }

    meta = {
        'total_events': int(len(ev_df)),
        'total_sessions': int(len(records_by_day)),
        'garch_total_sessions': garch_total_sessions,
        'garch_missing_sessions': garch_missing_sessions,
        'total_rth_fires': total_rth_fires,
        'iv_covered_rth_fires': iv_covered_rth_fires,
        'oof_iv_sessions': len(oof_ridge),
    }
    return records_by_day, meta


def evaluate_two_arm_day_block_mc(
    records_by_day,
    cand_arm,
    k_cap,
    b_outer=250,
    m_inner=200,
    horizon_days=250,
    b_full=1000,
    seed=20261124,
    label='window',
):
    """Run paired outer day-block bootstrap (B_outer x M_inner) + full-sample B_full MC for BASELINE_EWMA vs cand_arm."""
    arms = ('BASELINE_EWMA', cand_arm)
    dates = sorted(records_by_day.keys())
    g = len(dates)
    if g < 2:
        return {'error': 'insufficient_sessions', 'sessions': g}

    day_list = []
    for d in dates:
        day = records_by_day[d]
        eligible = [
            rec for rec in day['fires']
            if (
                rec['shrunk_mean'] is not None and rec['shrunk_mean'] > 0
                and rec['trade_sd'] is not None and rec['trade_sd'] > 0
                and any(rec['var_hold'][a] is not None and rec['var_hold'][a] > 0 for a in arms)
            )
        ]
        day_list.append((day['kill_buf_1ct'], eligible))

    rng = np.random.default_rng(seed)

    # 1. Full-sample B_full MC point estimates (paired across arms)
    full_idx_mat = rng.integers(0, g, size=(b_full, horizon_days))
    full_summary = {}
    for arm in arms:
        st_counts = {'BREACH': 0, 'PASS': 0, 'HALTED': 0, 'UNDECIDED': 0}
        kills = 0
        k_sum = 0
        k_n = 0
        for m_i in range(b_full):
            st, k_cnt, kt_sum, kt_n, _ = MRFS._replay_mc_attempt(
                day_list, full_idx_mat[m_i], arm, k_cap, MRS.C_MAX_DEFAULT, MRS.KELLY_FRAC_DEFAULT,
            )
            st_counts[st] += 1
            kills += k_cnt
            k_sum += kt_sum
            k_n += kt_n
            if (m_i + 1) % max(1, b_full // 10) == 0:
                print(f'[{label} k_cap={k_cap}] {arm} full_mc {m_i + 1}/{b_full} ({100*(m_i+1)//b_full}%)', flush=True)
        full_summary[arm] = {
            'p_breach': round(st_counts['BREACH'] / b_full, 4),
            'p_pass': round(st_counts['PASS'] / b_full, 4),
            'p_halted': round(st_counts['HALTED'] / b_full, 4),
            'p_undecided': round(st_counts['UNDECIDED'] / b_full, 4),
            'mean_kills': round(kills / b_full, 4),
            'mean_k_taken': round(k_sum / k_n, 4) if k_n > 0 else 0.0,
        }

    # 2. Outer day-block bootstrap (B_outer x M_inner) paired across arms
    outer_p_breach = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_p_pass = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_p_halted = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_p_undecided = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_kills = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_mean_k = {a: np.zeros(b_outer, dtype=float) for a in arms}

    t0 = time.time()
    for b_i in range(b_outer):
        block_days = rng.integers(0, g, size=g)
        inner_pos = rng.integers(0, g, size=(m_inner, horizon_days))
        inner_idx_mat = block_days[inner_pos]
        for arm in arms:
            br = pa = ha = un = ki = kt_s = kt_c = 0
            for m_i in range(m_inner):
                st, k_cnt, kt_sum, kt_n, _ = MRFS._replay_mc_attempt(
                    day_list, inner_idx_mat[m_i], arm, k_cap, MRS.C_MAX_DEFAULT, MRS.KELLY_FRAC_DEFAULT,
                )
                if st == 'BREACH':
                    br += 1
                elif st == 'PASS':
                    pa += 1
                elif st == 'HALTED':
                    ha += 1
                else:
                    un += 1
                ki += k_cnt
                kt_s += kt_sum
                kt_c += kt_n
            outer_p_breach[arm][b_i] = br / m_inner
            outer_p_pass[arm][b_i] = pa / m_inner
            outer_p_halted[arm][b_i] = ha / m_inner
            outer_p_undecided[arm][b_i] = un / m_inner
            outer_kills[arm][b_i] = ki / m_inner
            outer_mean_k[arm][b_i] = (kt_s / kt_c) if kt_c > 0 else 0.0
        if (b_i + 1) % max(1, b_outer // 10) == 0 or (b_i + 1) == b_outer:
            el = time.time() - t0
            print(f'[{label} k_cap={k_cap}] day_block {b_i + 1}/{b_outer} ({100*(b_i+1)//b_outer}%) elapsed={el:.1f}s', flush=True)

    arm_stats = {}
    for arm in arms:
        arm_stats[arm] = {
            'p_breach': round(float(outer_p_breach[arm].mean()), 4),
            'p_pass': round(float(outer_p_pass[arm].mean()), 4),
            'p_halted': round(float(outer_p_halted[arm].mean()), 4),
            'p_undecided': round(float(outer_p_undecided[arm].mean()), 4),
            'mean_kills': round(float(outer_kills[arm].mean()), 4),
            'mean_k_taken': round(float(outer_mean_k[arm].mean()), 4),
        }

    db = outer_p_breach[cand_arm] - outer_p_breach['BASELINE_EWMA']
    dp = outer_p_pass[cand_arm] - outer_p_pass['BASELINE_EWMA']
    dk = outer_kills[cand_arm] - outer_kills['BASELINE_EWMA']

    db_mean = float(db.mean())
    db_se = float(np.std(db, ddof=1)) if b_outer > 1 else 0.0
    db_ci = [float(np.quantile(db, 0.025)), float(np.quantile(db, 0.975))]
    if db_se > 0:
        p_one = float(stats.norm.cdf(db_mean / db_se))
    else:
        p_one = 1.0 if db_mean >= 0 else 0.0

    dp_mean = float(dp.mean())
    dp_ci = [float(np.quantile(dp, 0.025)), float(np.quantile(dp, 0.975))]
    z_mde = float(stats.norm.ppf(1.0 - 0.05 / N_TESTS_A2) + stats.norm.ppf(0.80))

    paired = {
        'delta_p_breach': round(db_mean, 4),
        'delta_p_breach_se': round(db_se, 4),
        'delta_p_breach_ci95': [round(db_ci[0], 4), round(db_ci[1], 4)],
        'p_one_sided': round(p_one, 6),
        'delta_p_pass': round(dp_mean, 4),
        'delta_p_pass_ci95': [round(dp_ci[0], 4), round(dp_ci[1], 4)],
        'delta_mean_kills': round(float(dk.mean()), 4),
        'mde_80_holm': round(z_mde * db_se, 4),
    }

    chrono = {
        arm: MRFS.run_chronological_pass(records_by_day, arm, k_cap)
        for arm in arms
    }

    return {
        'sessions': g,
        'b_outer': b_outer,
        'm_inner': m_inner,
        'horizon_days': horizon_days,
        'full_mc_1000': full_summary,
        'day_block': arm_stats,
        'paired_vs_baseline': paired,
        'chronological': chrono,
    }


def _subset_days(records_by_day, date_pred):
    return {d: v for d, v in records_by_day.items() if date_pred(d)}


def main():
    p = argparse.ArgumentParser(description='J44 Amendment A2 2-Year History Backtest')
    p.add_argument('--events', default=os.path.join(ROOT, 'scratch', 'j44_explore_primary.json'))
    p.add_argument('--iv-cache', default=os.path.join(ROOT, 'scratch', 'j44_iv_oof_ridge.json'))
    p.add_argument('--out', default=os.path.join(ROOT, 'reports', 'model_r_forecast_sizing_history_20261123.json'))
    p.add_argument('--b-outer', type=int, default=250)
    p.add_argument('--m-inner', type=int, default=200)
    p.add_argument('--b-full', type=int, default=1000)
    p.add_argument('--horizon', type=int, default=250)
    p.add_argument('--seed', type=int, default=20261124)
    args = p.parse_args()

    look_info = MRFS.log_look_via_node(
        family=PREREG_FAMILY_A2,
        data_window=f'{EXPLORE_FROM}..{EXPLORE_TO}',
        kind='EXPLORE',
        tests=N_TESTS_A2,
        label='J44 Model R forecast sizing 2yr history backtest (A2)',
        script_rel='scripts/fire_sim/model_r_forecast_sizing_history.py',
        prereg_rel=PREREG_DOC,
    )
    print(f'[J44] look_id={look_info}', flush=True)

    oof_ridge = load_or_build_iv_oof_ridge(args.iv_cache)
    print(f'[J44] loaded OOF IV Ridge predictions: {len(oof_ridge)} sessions', flush=True)

    records_by_day, meta = prepare_j44_records(args.events, oof_ridge)
    print(f'[J44] prepared records: {meta}', flush=True)

    oof_dates_set = set(oof_ridge.keys())
    rec_garch_full = records_by_day
    rec_garch_h1 = _subset_days(records_by_day, lambda d: d <= HALF_A_END)
    rec_garch_h2 = _subset_days(records_by_day, lambda d: d >= HALF_B_START)

    rec_iv_oof = _subset_days(records_by_day, lambda d: d in oof_dates_set)
    rec_iv_h2 = _subset_days(records_by_day, lambda d: d in oof_dates_set and d >= HALF_B_START)

    results = {
        'look_id': look_info,
        'meta': meta,
        'config': {
            'b_outer': args.b_outer,
            'm_inner': args.m_inner,
            'b_full': args.b_full,
            'horizon': args.horizon,
            'seed': args.seed,
            'c_max': MRS.C_MAX_DEFAULT,
            'kelly_frac': MRS.KELLY_FRAC_DEFAULT,
        },
        'GARCH_MAX': {},
        'IV_RIDGE_MAX': {},
    }

    for k_cap in (10, 1):
        print(f'\n=== Running GARCH_MAX (ARM_3) full explore, k_cap={k_cap} ===', flush=True)
        results['GARCH_MAX'][f'k_cap_{k_cap}'] = {
            'full': evaluate_two_arm_day_block_mc(
                rec_garch_full, 'GARCH_MAX', k_cap,
                b_outer=args.b_outer, m_inner=args.m_inner, horizon_days=args.horizon,
                b_full=args.b_full, seed=args.seed, label='GARCH_FULL',
            ),
            'half_A': evaluate_two_arm_day_block_mc(
                rec_garch_h1, 'GARCH_MAX', k_cap,
                b_outer=args.b_outer, m_inner=args.m_inner, horizon_days=args.horizon,
                b_full=args.b_full, seed=args.seed + 1, label='GARCH_H1',
            ),
            'half_B': evaluate_two_arm_day_block_mc(
                rec_garch_h2, 'GARCH_MAX', k_cap,
                b_outer=args.b_outer, m_inner=args.m_inner, horizon_days=args.horizon,
                b_full=args.b_full, seed=args.seed + 2, label='GARCH_H2',
            ),
        }

        print(f'\n=== Running IV_RIDGE_MAX (ARM_2) OOF window, k_cap={k_cap} ===', flush=True)
        results['IV_RIDGE_MAX'][f'k_cap_{k_cap}'] = {
            'full_oof': evaluate_two_arm_day_block_mc(
                rec_iv_oof, 'IV_RIDGE_MAX', k_cap,
                b_outer=args.b_outer, m_inner=args.m_inner, horizon_days=args.horizon,
                b_full=args.b_full, seed=args.seed + 10, label='IV_OOF',
            ),
            'half_B': evaluate_two_arm_day_block_mc(
                rec_iv_h2, 'IV_RIDGE_MAX', k_cap,
                b_outer=args.b_outer, m_inner=args.m_inner, horizon_days=args.horizon,
                b_full=args.b_full, seed=args.seed + 12, label='IV_H2',
            ),
        }

    # Holm step-down across m = 2 (ARM_2 on OOF window, ARM_3 on full explore, k_cap = 10)
    raw_p = {
        'GARCH_MAX': results['GARCH_MAX']['k_cap_10']['full']['paired_vs_baseline']['p_one_sided'],
        'IV_RIDGE_MAX': results['IV_RIDGE_MAX']['k_cap_10']['full_oof']['paired_vs_baseline']['p_one_sided'],
    }
    ordered = sorted(raw_p.items(), key=lambda kv: kv[1])
    holm_p = {}
    prev_adj = 0.0
    for rank, (arm, pv) in enumerate(ordered):
        adj = min(1.0, max(prev_adj, pv * (N_TESTS_A2 - rank)))
        prev_adj = adj
        holm_p[arm] = round(adj, 6)

    # Pass / Fail verdicts per Amendment A2
    verdicts = {}
    for arm, key_full, halves in (
        ('GARCH_MAX', 'full', ('half_A', 'half_B')),
        ('IV_RIDGE_MAX', 'full_oof', ('half_B',)),
    ):
        r10 = results[arm]['k_cap_10'][key_full]
        r1 = results[arm]['k_cap_1'][key_full]
        p_info = r10['paired_vs_baseline']
        db_ci_hi = p_info['delta_p_breach_ci95'][1]
        dp = p_info['delta_p_pass']
        dp_ci_lo = p_info['delta_p_pass_ci95'][0]
        kills_ok = r10['day_block'][arm]['mean_kills'] <= r10['day_block']['BASELINE_EWMA']['mean_kills']
        halves_ok = all(results[arm]['k_cap_10'][h]['paired_vs_baseline']['delta_p_breach'] <= 0.0 for h in halves)
        k1_ok = r1['day_block'][arm]['p_breach'] <= r1['day_block']['BASELINE_EWMA']['p_breach']
        holm_ok = holm_p[arm] < 0.05 and db_ci_hi < 0.0
        pass_ok = holm_ok and (dp >= -0.02) and (dp_ci_lo >= -0.05) and kills_ok and halves_ok and k1_ok
        mde = p_info['mde_80_holm']
        if pass_ok:
            status = 'PASS_CONTINUE_FORWARD'
        elif mde <= 0.05:
            status = 'FAIL_DROP_POWERED_NULL'
        else:
            status = 'FAIL_DROP_UNDERPOWERED_OR_HARMFUL'
        verdicts[arm] = {
            'p_one_sided': raw_p[arm],
            'p_holm': holm_p[arm],
            'mde_80_holm': mde,
            'holm_ok': holm_ok,
            'non_inferior_pass_ok': bool(dp >= -0.02 and dp_ci_lo >= -0.05),
            'kills_ok': bool(kills_ok),
            'halves_ok': bool(halves_ok),
            'k_cap_1_ok': bool(k1_ok),
            'passed': bool(pass_ok),
            'verdict': status,
        }

    results['holm_p'] = holm_p
    results['verdicts'] = verdicts

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2)
    print(f'\n[J44] Wrote results to {args.out}', flush=True)
    print(json.dumps({'holm_p': holm_p, 'verdicts': verdicts}, indent=2), flush=True)


if __name__ == '__main__':
    main()
