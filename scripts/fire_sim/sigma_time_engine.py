"""Core causal simulation helpers for J115 (Triggered Standard-Deviation Time Exits).

Implements both pre-registered interpretations (docs/SIGMA_TIME_EXIT_PREREG_20261126.md):
  A. Sigma of Log Hold Time (A1 unconditional, A2 R_mfe < 0.10; k in {1.0, 1.5, 2.0}).
  B. Volatility Clock / sigma-time: sigma_elapsed(t) = S(t) / D(u, d), where S(t) is
     the cumulative sum of |1-min close-to-close moves| from entry to floor(t) - 1 min
     and D(u, d) is the causal median such sum for the same unit over its historical
     median hold M_{u,d}. Triggers when sigma_elapsed >= k and R_mfe < m.

Strictly reuses time_in_trade_engine.py, flip_stale_engine.py, switch_day_replay.py,
and tournament.py (hr-022). Zero lookahead (cv-118), next-bar-open exits (cv-030),
rate-scaled minimum unit sample floors (hr-072), and AMT_TELL strictly isolated.
"""
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flip_stale_engine as FSE  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import time_in_trade_engine as TITE  # noqa: E402

K_VALUES = (1.0, 1.5, 2.0)
M_VALUES = (0.10, 0.25)
HOLD_FLOOR_MIN = 1.0 / 60.0  # 1 second floor for ln(hold_min)
SIGMA_WINDOW_DAYS = FSE.STALE_WINDOW_DAYS  # 60 active prior days
MIN_FALLBACK_STYLE = FSE.STALE_MIN_UNIT_FLOOR_BASE  # 10
MIN_FALLBACK_SESS = 5


def build_vol_clock_bar_index(bars_df):
    """Extend OHLC bar index with consecutive 1-min |close-to-close| prefix sums.

    Only adjacent bars separated by exactly 60s (1 min) contribute to abs_move so
    daily 17:00->18:00 maintenance halts and weekend gaps contribute 0.0.
    """
    idx = TITE.build_ohlc_bar_index(bars_df)
    ts_ns = idx['ts_ns']
    close_arr = idx['close']
    n = len(ts_ns)
    abs_move = np.zeros(n, dtype=float)
    if n >= 2:
        dt_ns = np.diff(ts_ns)
        dc = np.abs(np.diff(close_arr))
        valid = (dt_ns == FSE.NS_PER_MIN) & np.isfinite(dc)
        abs_move[1:] = np.where(valid, dc, 0.0)
    cum_abs = np.zeros(n + 1, dtype=float)
    if n > 0:
        cum_abs[1:] = np.cumsum(abs_move)
    idx['abs_move'] = abs_move
    idx['cum_abs_move'] = cum_abs
    return idx


def _extract_filled_trade_meta(df, tick_cache):
    """Extract causal entry/exit timestamps and hold minutes for filled_LIVE rows."""
    filled_m = df['filled_LIVE'].fillna(False).astype(bool).values
    work = df[filled_m].copy()
    if len(work) == 0:
        return work

    # Resolve exact ET entry_ns via store.session_open_utc_us (matches prepare_fire_records)
    et_entry_ns = np.zeros(len(work), dtype=np.int64)
    open_us_cache = {}
    t_ent_arr = pd.to_numeric(work['t_entry_LIVE'], errors='coerce').values
    t_ex_arr = pd.to_numeric(work['t_exit_LIVE'], errors='coerce').values
    sd_arr = work['session_date'].astype(str).values
    for idx_w in range(len(work)):
        d_s = sd_arr[idx_w]
        if d_s not in open_us_cache:
            tsess = tick_cache.get_session(d_s)
            open_us_cache[d_s] = tsess['open_us'] if tsess is not None else FSE.store.session_open_utc_us(d_s)
        open_us = open_us_cache[d_s]
        te = float(t_ent_arr[idx_w])
        et_entry_ns[idx_w] = FSE.sec_to_et_ns(open_us, te) if math.isfinite(te) else int(
            pd.Timestamp(work['fired_ts'].iloc[idx_w]).value
        )

    hold_min = np.maximum(0.0, np.nan_to_num(t_ex_arr - t_ent_arr, nan=0.0) / 60.0)
    work['_et_entry_ns'] = et_entry_ns
    work['_exit_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    work['_hold_min'] = hold_min
    work['_log_hold'] = np.log(np.maximum(hold_min, HOLD_FLOOR_MIN))
    work['_sg'] = work['style_group'].astype(str) if 'style_group' in work.columns else 'ALL'
    work['_grp_key'] = work['_sg'] + '|' + work['sess'].astype(str)
    return work


def _build_causal_pools_by_day(df, all_days, tick_cache, window_days=SIGMA_WINDOW_DAYS):
    """Build causal trailing prior-closed-trade pools per (unit_dir, eff_session_date).

    Uses hr-072 rate-scaled unit floor (SD.causal_scaled_floor) with causal fallback
    to (style_group, sess) >= 10 then (sess) >= 5. Strictly exit_abs < dec_t(d, sess).
    """
    work = _extract_filled_trade_meta(df, tick_cache)
    if len(work) == 0:
        return {}

    cols = ['_exit_ns', '_hold_min', '_log_hold', '_et_entry_ns']
    grp_pools = {}
    for gk, gg in work.groupby('_grp_key', sort=False):
        gs = gg.sort_values('_exit_ns')
        grp_pools[gk] = tuple(gs[c].values for c in cols)

    sess_pools = {}
    for sk, sg in work.groupby('sess', sort=False):
        ss = sg.sort_values('_exit_ns')
        sess_pools[str(sk)] = tuple(ss[c].values for c in cols)

    pools = {}
    for udir, ug in work.groupby('unit_dir', sort=False):
        sess = str(ug['sess'].iloc[0])
        gk = str(ug['_grp_key'].iloc[0])
        active_days = sorted(ug['eff_session_date'].astype(str).unique())
        day_groups = {}
        for d, dg in ug.groupby(ug['eff_session_date'].astype(str), sort=True):
            day_groups[d] = tuple(dg[c].values for c in cols)

        target_days = sorted(set(active_days) | set(all_days))
        for d in target_days:
            dec_t_ns = int(SD.decision_time_for_session(d, sess).to_datetime64().astype('datetime64[ns]').astype(np.int64))
            prior_days = []
            for d_prev in active_days:
                if d_prev >= d:
                    break
                ex_arr, hm_arr, lh_arr, ent_arr = day_groups[d_prev]
                m = ex_arr < dec_t_ns
                if m.any():
                    prior_days.append((int(m.sum()), hm_arr[m], lh_arr[m], ent_arr[m], ex_arr[m]))

            tail_days = prior_days[-window_days:]
            hist_counts = [x[0] for x in tail_days]
            unit_floor = int(SD.causal_scaled_floor(
                hist_counts,
                FSE.STALE_MIN_UNIT_FLOOR_BASE,
                k_scale=FSE.STALE_K_SCALE,
                cap_val=FSE.STALE_MIN_UNIT_FLOOR_CAP,
            ))
            n_unit = int(sum(hist_counts))

            if n_unit >= unit_floor:
                src = 'unit'
                hm_s = np.concatenate([x[1] for x in tail_days])
                lh_s = np.concatenate([x[2] for x in tail_days])
                ent_s = np.concatenate([x[3] for x in tail_days])
                ex_s = np.concatenate([x[4] for x in tail_days])
            else:
                g_ex, g_hm, g_lh, g_ent = grp_pools.get(gk, (np.zeros(0, dtype=np.int64),) * 4)
                g_idx = int(np.searchsorted(g_ex, dec_t_ns, side='left'))
                if g_idx >= MIN_FALLBACK_STYLE:
                    src = 'style_sess'
                    hm_s, lh_s, ent_s, ex_s = g_hm[:g_idx], g_lh[:g_idx], g_ent[:g_idx], g_ex[:g_idx]
                else:
                    s_ex, s_hm, s_lh, s_ent = sess_pools.get(sess, (np.zeros(0, dtype=np.int64),) * 4)
                    s_idx = int(np.searchsorted(s_ex, dec_t_ns, side='left'))
                    if s_idx >= MIN_FALLBACK_SESS:
                        src = 'sess'
                        hm_s, lh_s, ent_s, ex_s = s_hm[:s_idx], s_lh[:s_idx], s_ent[:s_idx], s_ex[:s_idx]
                    else:
                        src = None
                        hm_s = lh_s = ent_s = ex_s = np.zeros(0)

            pools[(str(udir), str(d))] = {
                'src': src,
                'n_unit': n_unit,
                'unit_floor': unit_floor,
                'n_pool': int(len(hm_s)),
                'dec_t_ns': dec_t_ns,
                'hold_min': hm_s,
                'log_hold': lh_s,
                'et_entry_ns': ent_s,
                'exit_ns': ex_s,
            }
    return pools


def compute_causal_sigma_hold_by_day(
    df,
    all_days,
    tick_cache,
    k_values=K_VALUES,
    window_days=SIGMA_WINDOW_DAYS,
    pools=None,
):
    """Interpretation A: causal exp(mean(ln_hold) + k * sd(ln_hold)) per (unit_dir, d, k)."""
    if pools is None:
        pools = _build_causal_pools_by_day(df, all_days, tick_cache, window_days=window_days)
    out = {}
    for (udir, d), p in pools.items():
        lh = p['log_hold']
        if p['src'] is None or len(lh) < 2:
            for k in k_values:
                out[(udir, d, float(k))] = (None, p['src'], p['n_unit'], p['unit_floor'])
            continue
        mu = float(np.mean(lh))
        sd = float(np.std(lh, ddof=1))
        if not (math.isfinite(mu) and math.isfinite(sd) and sd > 0.0):
            for k in k_values:
                out[(udir, d, float(k))] = (None, p['src'], p['n_unit'], p['unit_floor'])
            continue
        for k in k_values:
            x_min = math.exp(mu + float(k) * sd)
            out[(udir, d, float(k))] = (x_min, p['src'], p['n_unit'], p['unit_floor'])
    return out


def compute_causal_vol_clock_denom_by_day(
    df,
    all_days,
    tick_cache,
    bar_idx,
    window_days=SIGMA_WINDOW_DAYS,
    pools=None,
):
    """Interpretation B denominator D(u, d): causal median 1-min path sum over unit's median hold M_{u,d}.

    Strictly causal: only trades with exit_abs < dec_t(d, sess) and bars with bar.ts < dec_t(d, sess)
    enter D(u, d). Returns {(unit_dir, d): {'d_pts': float|None, 'm_min': int|None, 'src': str|None, ...}}.
    """
    if pools is None:
        pools = _build_causal_pools_by_day(df, all_days, tick_cache, window_days=window_days)
    ts_arr = bar_idx['ts_ns']
    cum_abs = bar_idx['cum_abs_move']
    n_bars = len(ts_arr)

    out = {}
    for (udir, d), p in pools.items():
        hm = p['hold_min']
        ent_s = p['et_entry_ns']
        dec_t_ns = p['dec_t_ns']
        if p['src'] is None or len(hm) < 2 or n_bars == 0:
            out[(udir, d)] = {'d_pts': None, 'm_min': None, 'src': p['src'], 'n_unit': p['n_unit'], 'unit_floor': p['unit_floor']}
            continue

        med_hm = float(np.median(hm))
        m_min = max(1, int(round(med_hm)))
        m_ns = m_min * FSE.NS_PER_MIN
        end_targets = np.array([FSE.floor_min_ns(int(e) + m_ns) - FSE.NS_PER_MIN for e in ent_s], dtype=np.int64)
        untruncated = end_targets < dec_t_ns
        if int(untruncated.sum()) >= 3:
            use_ent = ent_s[untruncated]
            use_end = end_targets[untruncated]
        else:
            use_ent = ent_s
            use_end = np.minimum(end_targets, dec_t_ns - FSE.NS_PER_MIN)

        i0_arr = np.searchsorted(ts_arr, use_ent, side='left')
        i1_arr = np.searchsorted(ts_arr, use_end, side='right')
        valid = i1_arr > i0_arr
        if not valid.any():
            out[(udir, d)] = {'d_pts': None, 'm_min': m_min, 'src': p['src'], 'n_unit': p['n_unit'], 'unit_floor': p['unit_floor']}
            continue
        s_vals = np.where(valid, cum_abs[i1_arr] - cum_abs[i0_arr], 0.0)
        pos_vals = s_vals[valid]
        d_pts = float(np.median(pos_vals))
        out[(udir, d)] = {
            'd_pts': d_pts if (math.isfinite(d_pts) and d_pts > 0.0) else None,
            'm_min': m_min,
            'src': p['src'],
            'n_unit': p['n_unit'],
            'unit_floor': p['unit_floor'],
            'n_denom_samples': int(len(pos_vals)),
        }
    return out


def causal_mfe_and_open_at_ns(rec, t_ns, bar_idx):
    """Strictly causal R_mfe and R_open at timestamp t_ns (bars <= floor_min(t_ns) - 1 min, cv-118)."""
    cutoff_ns = FSE.floor_min_ns(t_ns) - FSE.NS_PER_MIN
    px_l = FSE.causal_bar_close(bar_idx, t_ns)
    entry_px = rec['entry_px']
    side = rec['side']
    dir_sign = rec['dir_sign']
    risk_pts = dir_sign * (entry_px - rec['stop_level']) if (math.isfinite(entry_px) and math.isfinite(rec['stop_level'])) else float('nan')
    valid_risk = math.isfinite(risk_pts) and risk_pts > 0.0

    open_pts = dir_sign * (px_l - entry_px) if (px_l is not None and math.isfinite(entry_px)) else float('nan')
    r_open = (open_pts / risk_pts) if (valid_risk and math.isfinite(open_pts)) else float('nan')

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
        't_ns': int(t_ns),
        'px': px_l,
        'risk_pts': risk_pts,
        'r_open': r_open,
        'mfe_pts': mfe_pts,
        'r_mfe': r_mfe,
        'elapsed_min': max(0.0, (int(t_ns) - rec['et_entry_ns']) / float(FSE.NS_PER_MIN)),
    }


def find_vol_clock_crossings(rec, d_pts, bar_idx, k_values=K_VALUES):
    """Find first causal crossing t_trig for each k in k_values where sigma_elapsed(t) >= k.

    For completed 1-min bar p (bar.ts >= et_entry_ns), decision instant is t_trig = bar.ts + 1 min,
    so floor_min(t_trig) - 1 min == bar.ts (strictly causal, cv-118).
    Returns {float(k): state_dict} for crossings strictly before rec['et_exit_ns'].
    """
    out = {}
    if d_pts is None or not math.isfinite(d_pts) or d_pts <= 0.0 or not rec['filled']:
        return out
    entry_px = rec['entry_px']
    if not math.isfinite(entry_px):
        return out

    ts_arr = bar_idx['ts_ns']
    cum_abs = bar_idx['cum_abs_move']
    hi_arr = bar_idx['high']
    lo_arr = bar_idx['low']
    cl_arr = bar_idx['close']
    if len(ts_arr) == 0:
        return out

    side = rec['side']
    dir_sign = rec['dir_sign']
    risk_pts = dir_sign * (entry_px - rec['stop_level']) if math.isfinite(rec['stop_level']) else float('nan')
    valid_risk = math.isfinite(risk_pts) and risk_pts > 0.0

    i0 = int(np.searchsorted(ts_arr, rec['et_entry_ns'], side='left'))
    # Only bars finishing strictly before et_exit_ns can yield t_trig = bar.ts + 1 min < et_exit_ns
    i_end = int(np.searchsorted(ts_arr, rec['et_exit_ns'] - FSE.NS_PER_MIN, side='left'))
    if i_end <= i0:
        return out

    ks = sorted(float(k) for k in k_values)
    k_idx = 0
    n_ks = len(ks)
    base_cum = cum_abs[i0]
    s_slice = cum_abs[i0 + 1:i_end + 1] - base_cum
    sigma_slice = s_slice / float(d_pts)

    # Running MFE across [i0, i_end)
    if side > 0:
        run_ext = np.maximum.accumulate(hi_arr[i0:i_end])
        mfe_slice = np.maximum(0.0, run_ext - entry_px)
    else:
        run_ext = np.minimum.accumulate(lo_arr[i0:i_end])
        mfe_slice = np.maximum(0.0, entry_px - run_ext)

    for k in ks:
        pos_rel = int(np.searchsorted(sigma_slice, k, side='left'))
        if pos_rel >= len(sigma_slice):
            break
        p = i0 + pos_rel
        t_trig = int(ts_arr[p]) + FSE.NS_PER_MIN
        if t_trig >= rec['et_exit_ns']:
            break
        mfe_pts = float(mfe_slice[pos_rel])
        r_mfe = (mfe_pts / risk_pts) if valid_risk else float('nan')
        px_p = float(cl_arr[p])
        open_pts = dir_sign * (px_p - entry_px) if math.isfinite(px_p) else float('nan')
        r_open = (open_pts / risk_pts) if (valid_risk and math.isfinite(open_pts)) else float('nan')
        out[float(k)] = {
            't_ns': t_trig,
            'sigma_elapsed': float(sigma_slice[pos_rel]),
            's_pts': float(s_slice[pos_rel]),
            'd_pts': float(d_pts),
            'mfe_pts': mfe_pts,
            'r_mfe': r_mfe,
            'r_open': r_open,
            'risk_pts': risk_pts,
            'elapsed_min': max(0.0, (t_trig - rec['et_entry_ns']) / float(FSE.NS_PER_MIN)),
        }
        k_idx += 1
    return out
