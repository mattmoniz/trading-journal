"""Causal landmark state & simulation helpers for J113 (Time-in-Trade Deep Dive).

Reuses flip_stale_engine.py, tournament.py, intraday_brakes.py, and simulate_fires.py (hr-022).
Strict causality:
  - 1-min NQ bar features at landmark t_L use ONLY bar.ts <= floor_min(t_L) - 1 min (cv-118).
  - MFE so far uses ONLY 1-min bars with et_entry_ns <= bar.ts <= floor_min(t_L) - 1 min.
  - Close-now exits target next bar's open (floor_min(t_L) + 1 min, cv-030) via TickSessionCache.
  - AMT_TELL stays strictly on its frozen rules and is isolated from pooled verdicts.
"""
import heapq
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flip_stale_engine as FSE  # noqa: E402
import intraday_brakes as ib  # noqa: E402
from fills import live_band  # noqa: E402
from simulate_fires import simulate_fire_by_model  # noqa: E402
import store  # noqa: E402
import tournament as T  # noqa: E402

LANDMARKS_MIN = (5, 15, 30, 60, 120)
RULE_LANDMARKS_MIN = (15, 30, 60, 120)
RULE_TRIGGERS = ('NO_FAV_010', 'NO_FAV_025', 'UNDERWATER')
MIN_CELL_N = 20
N_BOOT = 2000
BOOT_SEED = 20261126
N_PLACEBO_SEEDS = 200
PLACEBO_SEED = 20261126


def build_ohlc_bar_index(bars_df):
    """Build sorted int64 ns OHLC index over 1-min NQ bars (compatible with FSE.causal_bar_close)."""
    if bars_df is None or len(bars_df) == 0:
        empty_f = np.zeros(0, dtype=float)
        return {'ts_ns': np.zeros(0, dtype=np.int64), 'open': empty_f, 'high': empty_f, 'low': empty_f, 'close': empty_f}
    b = bars_df.sort_values('ts', kind='mergesort').reset_index(drop=True)
    ts_ns = pd.to_datetime(b['ts']).values.astype('datetime64[ns]').astype(np.int64)
    close_arr = b['close'].values.astype(float)
    open_arr = b['open'].values.astype(float) if 'open' in b.columns else close_arr
    high_arr = b['high'].values.astype(float) if 'high' in b.columns else close_arr
    low_arr = b['low'].values.astype(float) if 'low' in b.columns else close_arr
    return {'ts_ns': ts_ns, 'open': open_arr, 'high': high_arr, 'low': low_arr, 'close': close_arr}


def build_session_cum_range_context(bars_df):
    """Precompute cumulative session H-L range at every minute per eff_session_date (matching J108 Part C)."""
    if bars_df is None or len(bars_df) == 0:
        return {'sess_cum': {}, 'all_days': [], 'day_pos': {}}
    bars = bars_df.copy()
    bars['eff_d'] = [ib.effective_session_date(str(ts)) for ts in bars['ts']]
    sd_b = pd.to_datetime(bars['eff_d'])
    bars['sess_sec'] = (bars['ts'] - (sd_b - pd.Timedelta(hours=6))).dt.total_seconds()
    bars = bars[(bars['sess_sec'] >= 0) & (bars['sess_sec'] < 86400)].copy()
    bars['sess_min'] = (bars['sess_sec'] // 60).astype(int)

    sess_cum = {}
    for d, bg in bars.groupby('eff_d', sort=True):
        bg_s = bg.sort_values('sess_min')
        mins = bg_s['sess_min'].values
        cum_hi = np.maximum.accumulate(bg_s['high'].values)
        cum_lo = np.minimum.accumulate(bg_s['low'].values)
        rng_arr = cum_hi - cum_lo
        grid = np.full(1440, np.nan, dtype=float)
        grid[np.clip(mins, 0, 1439)] = rng_arr
        sess_cum[str(d)] = pd.Series(grid).ffill().values
    all_days = sorted(sess_cum.keys())
    return {'sess_cum': sess_cum, 'all_days': all_days, 'day_pos': {d: i for i, d in enumerate(all_days)}}


def causal_range_so_far_z(range_ctx, eff_d, t_ns):
    """Causal intraday range_so_far_z up to floor_min(t_ns) - 1 min vs trailing 20 sessions (J108 Part C)."""
    sess_cum = range_ctx['sess_cum']
    if eff_d not in sess_cum:
        return 'UNKNOWN'
    sd_dt = pd.Timestamp(eff_d)
    t_floor = pd.Timestamp(FSE.floor_min_ns(t_ns), unit='ns')
    s_min_cut = int((t_floor - (sd_dt - pd.Timedelta(hours=6))).total_seconds() // 60) - 1
    if s_min_cut < 0:
        return 'UNKNOWN'
    s_min_cut = min(s_min_cut, 1439)
    cur_rng = sess_cum[eff_d][s_min_cut]
    if not np.isfinite(cur_rng):
        return 'UNKNOWN'
    idx_d = range_ctx['day_pos'][eff_d]
    prev_days = range_ctx['all_days'][max(0, idx_d - 20):idx_d]
    hist_vals = [sess_cum[pd_][s_min_cut] for pd_ in prev_days if np.isfinite(sess_cum[pd_][s_min_cut])]
    if len(hist_vals) < 10:
        return 'UNKNOWN'
    mu = float(np.mean(hist_vals))
    sd_v = float(np.std(hist_vals, ddof=1))
    if sd_v <= 0.0:
        return 'UNKNOWN'
    z = (cur_rng - mu) / sd_v
    if z < -0.5:
        return 'LOW_LT_N05'
    if z <= 0.5:
        return 'NORMAL'
    return 'HIGH_GT_P05'


def tod_bucket_at_ns(t_ns, is_rth):
    """J108 Part C time-of-day bucket evaluated at timestamp t_ns."""
    ts = pd.Timestamp(int(t_ns), unit='ns')
    hm = int(ts.hour) * 60 + int(ts.minute)
    if is_rth:
        if hm < 630:
            return 'RTH_OPEN_IB'
        if hm < 720:
            return 'RTH_MID_AM'
        if hm < 840:
            return 'RTH_MIDDAY'
        return 'RTH_PM'
    if hm >= 1080 or hm < 120:
        return 'GLX_ASIA'
    if hm < 480:
        return 'GLX_EUROPE'
    return 'GLX_PRE_RTH'


def resim_exit_with_mae(tick_cache, mae_cache, rec, exit_bar_ns):
    """Re-simulate fire rec with t_close clamped to exit_bar_ns, returning mae_pts too."""
    orig_y = rec['orig_y']
    orig_et_exit_ns = rec['et_exit_ns']
    orig_book_exit_ns = rec['orig_book_exit_ns']
    orig_outcome = rec['orig_outcome']
    orig_mae = rec.get('orig_mae_pts', 0.0)

    if not rec['filled'] or not math.isfinite(rec['t_entry_s']) or not math.isfinite(rec['t_exit_s']):
        return orig_y, orig_et_exit_ns, orig_book_exit_ns, orig_outcome, orig_mae, False

    open_us = store.session_open_utc_us(rec['session_date'])
    exit_bar_s = FSE.ts_ns_to_session_sec(exit_bar_ns, open_us)
    if exit_bar_s >= rec['t_exit_s'] or exit_bar_s >= rec['t_close_orig']:
        return orig_y, orig_et_exit_ns, orig_book_exit_ns, orig_outcome, orig_mae, False

    ckey = (rec['id'], round(exit_bar_s, 3))
    if ckey in mae_cache:
        return mae_cache[ckey]

    tsess = tick_cache.get_session(rec['session_date'])
    if tsess is None:
        return orig_y, orig_et_exit_ns, orig_book_exit_ns, orig_outcome, orig_mae, False

    res = simulate_fire_by_model(
        tsess['sec'],
        tsess['px'],
        tsess['size'],
        rec['t_dec_s'],
        min(rec['t_close_orig'], exit_bar_s),
        rec['side'],
        rec['entry_lo'],
        rec['entry_hi'],
        rec['stop_level'],
        rec['t1_level'],
        live_band(rec['delay_s']),
        rec['exit_model'],
        rth=rec['is_rth'],
    )
    if not res['filled']:
        out = (orig_y, orig_et_exit_ns, orig_book_exit_ns, orig_outcome, orig_mae, False)
    else:
        t_ex_s = float(res['t_exit'])
        et_ex_ns = FSE.sec_to_et_ns(open_us, t_ex_s)
        out = (float(res['dollars']), et_ex_ns, et_ex_ns, str(res['outcome']), float(res.get('mae_pts', 0.0) or 0.0), True)
    mae_cache[ckey] = out
    return out


def compute_landmark_state(rec, l_min, bar_idx, range_ctx):
    """Compute strictly causal state features at landmark t_L = et_entry + l_min minutes."""
    t_l_ns = rec['et_entry_ns'] + int(l_min) * FSE.NS_PER_MIN
    cutoff_ns = FSE.floor_min_ns(t_l_ns) - FSE.NS_PER_MIN
    px_l = FSE.causal_bar_close(bar_idx, t_l_ns)

    entry_px = rec['entry_px']
    side = rec['side']
    dir_sign = rec['dir_sign']
    risk_pts = dir_sign * (entry_px - rec['stop_level']) if (math.isfinite(entry_px) and math.isfinite(rec['stop_level'])) else float('nan')
    valid_risk = math.isfinite(risk_pts) and risk_pts > 0.0

    open_pts = dir_sign * (px_l - entry_px) if (px_l is not None and math.isfinite(entry_px)) else float('nan')
    open_mtm = open_pts * FSE.DOLLARS_PER_POINT if math.isfinite(open_pts) else float('nan')
    r_open = (open_pts / risk_pts) if (valid_risk and math.isfinite(open_pts)) else float('nan')

    # Progress toward target vs stop
    reward_pts = (
        dir_sign * (rec['t1_level'] - entry_px)
        if (rec['exit_model'] == 'STOP_TARGET_EXPIRY' and math.isfinite(entry_px) and math.isfinite(rec['t1_level']))
        else float('nan')
    )
    if valid_risk and math.isfinite(reward_pts) and reward_pts > 0.0 and math.isfinite(open_pts):
        progress = (open_pts / reward_pts) if open_pts >= 0.0 else (open_pts / risk_pts)
    else:
        progress = float('nan')

    # Causal MFE so far: bars strictly after entry and <= floor_min(t_L) - 1 min
    ts_arr = bar_idx['ts_ns']
    if len(ts_arr) > 0 and math.isfinite(entry_px):
        i0 = int(np.searchsorted(ts_arr, rec['et_entry_ns'], side='left'))
        i1 = int(np.searchsorted(ts_arr, cutoff_ns, side='right'))
        if i1 > i0:
            if side > 0:
                mfe_pts = max(0.0, float(np.max(bar_idx['high'][i0:i1])) - entry_px)
            else:
                mfe_pts = max(0.0, entry_px - float(np.min(bar_idx['low'][i0:i1])))
        elif math.isfinite(open_pts):
            mfe_pts = max(0.0, open_pts)
        else:
            mfe_pts = float('nan')
    else:
        mfe_pts = float('nan')

    r_mfe = (mfe_pts / risk_pts) if (valid_risk and math.isfinite(mfe_pts)) else float('nan')

    return {
        't_l_ns': t_l_ns,
        'px_l': px_l,
        'open_pts': open_pts,
        'open_mtm': open_mtm,
        'risk_pts': risk_pts,
        'r_open': r_open,
        'progress': progress,
        'mfe_pts': mfe_pts,
        'r_mfe': r_mfe,
        'tod_bucket': tod_bucket_at_ns(t_l_ns, rec['is_rth']),
        'range_so_far_z': causal_range_so_far_z(range_ctx, rec['eff_d'], t_l_ns),
    }


def state_buckets_for_row(st):
    """Map numeric causal state into pre-registered Q2 categorical buckets."""
    om = st['open_mtm']
    ro = st['r_open']
    pr = st['progress']
    rm = st['r_mfe']

    if not math.isfinite(om):
        open_sign = 'UNKNOWN'
    elif om < 0.0:
        open_sign = 'UNDERWATER'
    else:
        open_sign = 'FLAT_OR_PROFIT'

    if not math.isfinite(ro):
        r_open_bkt = 'UNKNOWN'
    elif ro <= -0.50:
        r_open_bkt = 'DEEP_LOSS_LE_N050'
    elif ro < -0.10:
        r_open_bkt = 'MOD_LOSS_N050_N010'
    elif ro <= 0.10:
        r_open_bkt = 'FLAT_N010_P010'
    elif ro < 0.50:
        r_open_bkt = 'MOD_PROFIT_P010_P050'
    else:
        r_open_bkt = 'STRONG_PROFIT_GE_P050'

    if not math.isfinite(pr):
        prog_bkt = 'NO_TARGET'
    elif pr <= -0.50:
        prog_bkt = 'NEAR_STOP_LE_N050'
    elif pr < 0.0:
        prog_bkt = 'TOWARD_STOP_N050_0'
    elif pr < 0.50:
        prog_bkt = 'TOWARD_TARGET_0_P050'
    else:
        prog_bkt = 'NEAR_TARGET_GE_P050'

    if not math.isfinite(rm):
        mfe_any = 'UNKNOWN'
        mfe_bkt = 'UNKNOWN'
    else:
        mfe_any = 'NO_FAV_0' if rm <= 0.0 else 'ANY_FAV_GT0'
        if rm < 0.10:
            mfe_bkt = 'NO_FAV_LT010'
        elif rm < 0.25:
            mfe_bkt = 'SMALL_FAV_010_025'
        elif rm < 0.50:
            mfe_bkt = 'MOD_FAV_025_050'
        else:
            mfe_bkt = 'STRONG_FAV_GE050'

    return {
        'open_sign': open_sign,
        'r_open_bucket': r_open_bkt,
        'progress_bucket': prog_bkt,
        'mfe_any': mfe_any,
        'mfe_bucket': mfe_bkt,
        'tod_bucket': st['tod_bucket'],
        'range_so_far_z': st['range_so_far_z'],
    }


def eval_trigger(st, trigger):
    """Evaluate a pre-registered Q3 causal exit trigger at landmark state st."""
    if trigger == 'NO_FAV_010':
        return math.isfinite(st['r_mfe']) and st['r_mfe'] < 0.10
    if trigger == 'NO_FAV_025':
        return math.isfinite(st['r_mfe']) and st['r_mfe'] < 0.25
    if trigger == 'UNDERWATER':
        return math.isfinite(st['r_open']) and st['r_open'] < 0.0
    raise ValueError(f'Unknown trigger: {trigger}')


def day_blocked_mean_stats(eff_dates, vh_vals, close_vals, hold_vals, thirds, n_boot=N_BOOT, seed=BOOT_SEED):
    """Compute exact sum/N mean, day-blocked ratio bootstrap CI80, jackknife, day clustering & thirds (hr-062)."""
    n = int(len(vh_vals))
    if n == 0:
        return None
    d_arr = np.asarray(eff_dates, dtype=str)
    vh = np.asarray(vh_vals, dtype=float)
    cl = np.asarray(close_vals, dtype=float)
    hd = np.asarray(hold_vals, dtype=float)

    tot_vh = float(vh.sum())
    mean_vh = tot_vh / n
    pct_hold_better = float(np.mean(vh > 0.0) * 100.0)

    # Group by day once for day-blocked ratio bootstrap & clustering
    by_day = defaultdict(lambda: [0.0, 0])
    for d, v in zip(d_arr, vh):
        by_day[d][0] += float(v)
        by_day[d][1] += 1
    days_sorted = sorted(by_day.keys())
    g = len(days_sorted)
    day_sums = np.array([by_day[d][0] for d in days_sorted], dtype=float)
    day_cnts = np.array([by_day[d][1] for d in days_sorted], dtype=float)

    abs_tot = float(np.abs(day_sums).sum())
    top1_abs_share = float(np.max(np.abs(day_sums)) / abs_tot) if abs_tot > 0 else 0.0
    top5_abs_share = float(np.sort(np.abs(day_sums))[-min(5, g):].sum() / abs_tot) if abs_tot > 0 else 0.0

    best_idx = int(np.argmax(day_sums))
    worst_idx = int(np.argmin(day_sums))
    jk_drop_best = tot_vh - float(day_sums[best_idx])
    jk_drop_worst = tot_vh - float(day_sums[worst_idx])

    if g >= 2:
        rng = np.random.default_rng(int(seed))
        idx = rng.integers(0, g, size=(n_boot, g))
        b_sums = day_sums[idx].sum(axis=1)
        b_cnts = day_cnts[idx].sum(axis=1)
        b_means = b_sums / np.maximum(b_cnts, 1.0)
        ci80_tot = [round(float(x), 2) for x in np.quantile(b_sums, [0.10, 0.90])]
        ci80_mean = [round(float(x), 2) for x in np.quantile(b_means, [0.10, 0.90])]
    else:
        ci80_tot = None
        ci80_mean = None

    thirds_out = {}
    for tk, t_set in thirds.items():
        m = np.array([d in t_set for d in d_arr], dtype=bool)
        nt = int(m.sum())
        thirds_out[tk] = {
            'n': nt,
            'total_vh': round(float(vh[m].sum()), 2) if nt else 0.0,
            'mean_vh': round(float(vh[m].mean()), 2) if nt else None,
        }
    t_means = [thirds_out[k]['mean_vh'] for k in ('T1', 'T2', 'T3') if thirds_out[k]['n'] >= 5 and thirds_out[k]['mean_vh'] is not None]
    same_sign = (len(t_means) >= 2) and (all(x > 0.0 for x in t_means) or all(x < 0.0 for x in t_means))

    return {
        'n': n,
        'days': g,
        'total_vh': round(tot_vh, 2),
        'mean_vh': round(mean_vh, 2),
        'mean_close_now': round(float(cl.mean()), 2),
        'mean_hold': round(float(hd.mean()), 2),
        'pct_hold_better': round(pct_hold_better, 1),
        'ci80_mean': ci80_mean,
        'ci80_total': ci80_tot,
        'jk_drop_best_total': round(jk_drop_best, 2),
        'jk_drop_worst_total': round(jk_drop_worst, 2),
        'best_day': days_sorted[best_idx],
        'best_day_vh': round(float(day_sums[best_idx]), 2),
        'worst_day': days_sorted[worst_idx],
        'worst_day_vh': round(float(day_sums[worst_idx]), 2),
        'top1_abs_day_share': round(top1_abs_share, 3),
        'top5_abs_day_share': round(top5_abs_share, 3),
        'thirds': thirds_out,
        'thirds_same_sign': bool(same_sign),
    }


def simulate_book_landmark(
    records,
    day_mask,
    day_reasons,
    blind_mask,
    sig_cls,
    early_exit_map=None,
    dll=T.DAILY_LOSS_LIMIT_USD,
):
    """Run exact B0 causal session simulation with optional pre-resolved early_exit_map {idx: (ex_bar_ns, y, et_ex, bk_ex, mae)}."""
    n = len(records)
    taken = np.zeros(n, dtype=bool)
    eff_pnl = np.zeros(n, dtype=float)
    reasons = np.full(n, 'TAKEN', dtype=object)
    eff_exit_et = np.zeros(n, dtype=np.int64)
    eff_mae_pts = np.zeros(n, dtype=float)
    for k in range(n):
        eff_exit_et[k] = records[k]['et_exit_ns']
        eff_mae_pts[k] = records[k].get('orig_mae_pts', 0.0)

    exit_events = []
    stats = {
        'exits': 0,
        'later_winners_cut': 0,
        'later_winners_cut_cost': 0.0,
        'later_losers_saved': 0,
        'later_losers_saved_gain': 0.0,
        'hold_min_saved_total': 0.0,
    }

    for eff_d, s_i, e_i in FSE.session_slices(records):
        sess_heap = []
        sess_realized = 0.0
        unit_pending = defaultdict(list)
        unit_resolved = defaultdict(list)

        for i in range(s_i, e_i):
            rec = records[i]
            t_f = rec['fired_ns']
            u = rec['unit_dir']

            while sess_heap and sess_heap[0][0] < t_f:
                _, _, p_pnl, _ = heapq.heappop(sess_heap)
                sess_realized += p_pnl

            if unit_pending[u]:
                still, newly = [], []
                for item in unit_pending[u]:
                    if item[0] < t_f:
                        newly.append(item)
                    else:
                        still.append(item)
                unit_pending[u] = still
                if newly:
                    newly.sort(key=lambda x: (x[0], x[1]))
                    for _, _, sc, _ in newly:
                        if sc != 'NEUTRAL':
                            unit_resolved[u].append(sc)

            if blind_mask[i]:
                reasons[i] = 'MASKED_BLIND'
                continue
            if rec['is_demoted']:
                reasons[i] = 'DEMOTED'
                continue
            if rec['is_exempt_tell']:
                if dll is not None and sess_realized <= -float(dll):
                    reasons[i] = 'DLL_1K'
                    continue
                taken[i] = True
                eff_pnl[i] = rec['orig_y']
                reasons[i] = 'EXEMPT_FROZEN'
                heapq.heappush(sess_heap, (rec['orig_book_exit_ns'], rec['id'], rec['orig_y'], i))
                continue

            if not bool(day_mask[i]):
                reasons[i] = str(day_reasons[i])
                continue
            res_u = unit_resolved[u]
            n_loss = sum(1 for sc in res_u if sc in ('FAIR-FIGHT', 'RUN_OVER'))
            if n_loss >= 2 or ('RUN_OVER' in res_u[:2]):
                reasons[i] = 'OFF_FOR_DAY'
                continue
            if dll is not None and sess_realized <= -float(dll):
                reasons[i] = 'DLL_1K'
                continue

            y_i = rec['orig_y']
            et_ex_i = rec['et_exit_ns']
            bk_ex_i = rec['orig_book_exit_ns']
            mae_i = rec.get('orig_mae_pts', 0.0)
            modified_i = False

            if early_exit_map and i in early_exit_map:
                new_y, new_et_ex, new_bk_ex, new_mae, mod = early_exit_map[i]
                if mod:
                    y_i, et_ex_i, bk_ex_i, mae_i, modified_i = new_y, new_et_ex, new_bk_ex, new_mae, True
                    saved_m = max(0.0, (rec['et_exit_ns'] - et_ex_i) / float(FSE.NS_PER_MIN))
                    stats['exits'] += 1
                    stats['hold_min_saved_total'] += saved_m
                    if rec['orig_y'] > 0.0:
                        stats['later_winners_cut'] += 1
                        stats['later_winners_cut_cost'] += (rec['orig_y'] - new_y)
                    elif rec['orig_y'] < 0.0:
                        stats['later_losers_saved'] += 1
                        stats['later_losers_saved_gain'] += (new_y - rec['orig_y'])
                    exit_events.append({
                        'idx': i,
                        'eff_d': eff_d,
                        'sess': rec['sess'],
                        'orig_y': rec['orig_y'],
                        'new_y': new_y,
                        'delta': new_y - rec['orig_y'],
                        'hold_saved_min': saved_m,
                    })

            taken[i] = True
            eff_pnl[i] = y_i
            eff_exit_et[i] = et_ex_i
            eff_mae_pts[i] = mae_i
            eff_sc = FSE._effective_sig_class(sig_cls[i], rec['orig_y'], y_i, modified_i)
            heapq.heappush(sess_heap, (bk_ex_i, rec['id'], y_i, i))
            unit_pending[u].append((bk_ex_i, rec['id'], eff_sc, i))

    return {
        'taken': taken,
        'eff_pnl': eff_pnl,
        'reasons': reasons,
        'eff_exit_et': eff_exit_et,
        'eff_mae_pts': eff_mae_pts,
        'events': exit_events,
        'stats': stats,
    }
