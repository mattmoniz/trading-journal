"""
ENTRY FIX (Claude, 2026-11-23): simulate_fire is called with an open entry zone (-1e9, 1e9) = a MARKET entry at the live-lag arrival tick.
The J36/J38 originals passed entry_lo = entry_hi = the signal close, which fire_sim treats as a LIMIT at that price: running breakouts never
filled and the fills that did happen were the adverse pullbacks. Bar parity (market at the next open) was always market.
J38 Runner: MM4 2026 check + T3 hold-to-15:55 + MM4 x ONVA regime
(docs/MM4_AND_FOLLOWUPS_2026_PREREG_20261123.md).

Usage (from worktree root):
  scripts/msm/guard.sh 1500 /home/mmoniz/trading-journal/scratch/.venv/bin/python -W ignore scripts/msm/run_mm4_followups_2026.py
"""
import json
import math
import os
import sys
import time
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes')) else MAIN_ROOT

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import store
store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')
import fills
import fire_sim as FS
import mm_candidates as MM

P2_START = '2026-06-15'
P2_END = '2026-11-20'
H1_END = '2026-10-10'
H2_START = '2026-10-13'

N_BOOT = 10000
SEED = 20261123
ALPHA_ONE_SIDED = 0.025
M_TESTS = 3
# Normal quantiles for Holm step-1 (alpha = 0.025 / 3 = 0.008333) + 80% power
# norm.ppf(1 - 0.025/3) = 2.39398, norm.ppf(0.80) = 0.84162 -> 3.2356
Z_MDE_M3 = 3.2356
TICK = 0.25


def assert_only_2026_judging_block(dates_iter, label='data'):
    """Assert zero sealed dates (2025-05-17..2026-06-14) and zero explore dates (2023..2025-05-16)."""
    MM.assert_no_sealed(dates_iter, label=label)
    for d in dates_iter:
        ds = str(d)
        if ds < P2_START or ds > P2_END:
            raise RuntimeError(f'Out-of-judging-block date in {label}: {ds} (expected {P2_START}..{P2_END})')


def load_live_acd_delay():
    p = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'live_lag.json')
    with open(p) as f:
        d = json.load(f)
    return float(d['by_source']['acd']['p50'])


def compute_onva_profile(sec, h, l, v):
    """Exact port of server/services/developingValueService.js computeProfile() over 18:00-09:29 ET."""
    mask = (sec >= 0) & (sec < MM.RTH_OPEN_S)
    idxs = np.flatnonzero(mask)
    if len(idxs) < 300:
        return None
    vol_map = defaultdict(float)
    for i in idxs:
        hi = float(h[i])
        lo = float(l[i])
        vol = float(v[i])
        if not (hi >= lo):
            continue
        levels = max(1, int(round((hi - lo) / TICK)) + 1)
        vpl = vol / levels
        p = lo
        while p <= hi + TICK / 2.0:
            lvl = round(p * 4.0) / 4.0
            vol_map[lvl] += vpl
            p += TICK
    if len(vol_map) < 3:
        return None
    entries = sorted(vol_map.items(), key=lambda kv: kv[0])
    prices = [kv[0] for kv in entries]
    vols = [kv[1] for kv in entries]
    total_vol = sum(vols)
    if total_vol <= 0:
        return None
    max_vol = max(vols)
    poc_idx = vols.index(max_vol)
    va_vol = vols[poc_idx]
    up_i = poc_idx + 1
    dn_i = poc_idx - 1
    n_ent = len(entries)
    while va_vol < total_vol * 0.70 and (up_i < n_ent or dn_i >= 0):
        up_add = vols[up_i] if up_i < n_ent else 0.0
        dn_add = vols[dn_i] if dn_i >= 0 else 0.0
        if up_add >= dn_add and up_i < n_ent:
            va_vol += up_add
            up_i += 1
        elif dn_i >= 0:
            va_vol += dn_add
            dn_i -= 1
        else:
            va_vol += up_add
            up_i += 1
    vah = prices[up_i - 1] if (up_i - 1) >= 0 and (up_i - 1) < n_ent else prices[poc_idx]
    val = prices[dn_i + 1] if (dn_i + 1) >= 0 and (dn_i + 1) < n_ent else prices[poc_idx]
    return {'poc': prices[poc_idx], 'vah': vah, 'val': val}


def onva_side(rth_open, prof):
    if prof is None:
        return None
    if rth_open > prof['vah']:
        return 1
    if rth_open < prof['val']:
        return -1
    return 0


def compute_rth_abs_disp(arr):
    """Compute RTH minute closes and |close - open_0930| dispersion array for one session."""
    sec = arr['sec']
    rth_mask = (sec >= MM.RTH_OPEN_S) & (sec < MM.RTH_CLOSE_S)
    rth_idxs = np.flatnonzero(rth_mask)
    if len(rth_idxs) < 380:
        return None, None, None, None
    rth_mins = np.arange(570, 960)  # 09:30..15:59 ET
    m_vals = (sec[rth_idxs] // 60).astype(int) - 360  # sec 55800 -> m=570
    c_series = pd.Series(arr['c'][rth_idxs], index=m_vals).reindex(rth_mins).ffill()
    open_0930 = float(arr['o'][rth_idxs[0]])
    cur_abs_disp = (c_series - open_0930).abs().values
    return rth_idxs, m_vals, c_series, cur_abs_disp


def detect_t2_trigger_for_session(date_str, arr, abs_disp_hist):
    """Detect T2 (look-279 T3 open-noise-band breakout, 09:30-11:00 ET, max 1/day) for one session.

    Causal (cv-118): uses only abs_disp_hist from strictly prior sessions.
    Returns (trig_dict_or_none, cur_abs_disp_or_none).
    """
    rth_idxs, m_vals, c_series, cur_abs_disp = compute_rth_abs_disp(arr)
    if rth_idxs is None:
        return None, None
    if len(abs_disp_hist) < 20:
        return None, cur_abs_disp

    sec = arr['sec']
    rth_mins = np.arange(570, 960)
    open_0930 = float(arr['o'][rth_idxs[0]])
    band = np.nanmean(np.vstack(abs_disp_hist[-20:]), axis=0)
    m_to_arr_idx = {int(m_vals[k]): int(rth_idxs[k]) for k in range(len(rth_idxs))}

    # Confined to 09:30-11:00 ET (m in 570..659 -> j in 0..89, closes 09:31..11:00 ET)
    for j in range(0, 90):
        m_val = int(rth_mins[j])
        if m_val not in m_to_arr_idx or np.isnan(band[j]):
            continue
        c_val = float(c_series.iloc[j])
        idx_a = m_to_arr_idx[m_val]
        atr_val = float(arr['atr15'][idx_a])
        if atr_val <= 0:
            continue
        side = 0
        if c_val > open_0930 + band[j]:
            side = 1
        elif c_val < open_0930 - band[j]:
            side = -1
        if side != 0:
            return {
                'date': date_str,
                'i': idx_a,
                'sec': int(sec[idx_a]),
                'side': side,
                'entry_ref': float(arr['c'][idx_a]),
                'r_pts': float(1.5 * atr_val),
                'band_pts': float(band[j]),
                'atr15': atr_val,
                'close_cut_s': MM.RTH_FLAT_S,  # 15:55 ET = 78900s
            }, cur_abs_disp
    return None, cur_abs_disp


def build_blind_triggers(df):
    """Build causal triggers for T1 (MM4), T2 (T3 09:30-11:00), and T3 (MM4 x ONVA)."""
    qstore = MM.ClockQuantileStore(window_sessions=20, min_sessions=10, min_obs=20)
    sessions_arr = {}
    session_onva = {}

    mm4_trigs = []
    t2_trigs = []

    # Trailing-20-day |close - open_0930| array for T2 (look-279 T3 logic)
    abs_disp_hist = []  # list of 390-length arrays

    for d, g in df.groupby('date', sort=True):
        assert_only_2026_judging_block([d], label='build_blind_triggers')
        arr = MM._session_arrays(g)
        sessions_arr[d] = arr

        # Causal ONVA from 18:00-09:29 ET bars + 09:30 open
        sec = arr['sec']
        rth_mask = (sec >= MM.RTH_OPEN_S) & (sec < MM.RTH_CLOSE_S)
        rth_idxs = np.flatnonzero(rth_mask)
        prof = compute_onva_profile(sec, arr['h'], arr['l'], arr['v'])
        if len(rth_idxs) > 0 and prof is not None:
            rth_open_px = float(arr['o'][rth_idxs[0]])
            ov_side = onva_side(rth_open_px, prof)
        else:
            rth_open_px = None
            ov_side = None
        session_onva[d] = {'onva_side': ov_side, 'prof': prof, 'rth_open': rth_open_px}

        # T1 & T3: MM4 (exact J36 detect_mm4_triggers)
        t4, _ = MM.detect_mm4_triggers(arr, qstore)
        for t in t4:
            t['date'] = d
            t['onva_side'] = ov_side
            mm4_trigs.append(t)

        # T2: look-279 T3 open-noise-band breakout confined to 09:30-11:00 ET
        t2_trig, cur_abs_disp = detect_t2_trigger_for_session(d, arr, abs_disp_hist)
        if t2_trig is not None:
            t2_trigs.append(t2_trig)
        if cur_abs_disp is not None:
            abs_disp_hist.append(cur_abs_disp)

        # Update MM4 quantile store strictly AFTER session d completes
        mets = MM.compute_session_metrics_for_quantiles(arr)
        cb = mets['cb']
        for mname in ('vol1', 'bar_range', 'range15', 'absdelta3', 'vol3', 'rth_range', 'disp930', 'gbx_range'):
            qstore.add_session_metric(mname, d, cb, mets[mname])

    return mm4_trigs, t2_trigs, sessions_arr, session_onva


def compute_blind_power(trigs, sd, deff):
    n = len(trigs)
    if n == 0:
        return {'n': 0, 'days': 0, 'n_eff': 0.0, 'h1': 0, 'h2': 0, 'mde80_deff': None, 'mde80_neff': None}
    day_cnts = defaultdict(int)
    h1 = h2 = 0
    for t in trigs:
        day_cnts[t['date']] += 1
        if t['date'] <= H1_END:
            h1 += 1
        elif t['date'] >= H2_START:
            h2 += 1
    cnts = np.array(list(day_cnts.values()), dtype=float)
    n_eff = float((cnts.sum() ** 2) / np.sum(cnts ** 2))
    mde_deff = round(Z_MDE_M3 * sd * math.sqrt(deff / n), 2)
    mde_neff = round(Z_MDE_M3 * sd / math.sqrt(n_eff), 2)
    return {
        'n': n,
        'days': len(day_cnts),
        'n_eff': round(n_eff, 1),
        'h1': h1,
        'h2': h2,
        'sd_assumed': sd,
        'deff': deff,
        'mde80_deff': mde_deff,
        'mde80_neff': mde_neff,
    }


def simulate_single_trig(d, t, arr, t_sec, t_px, live_band, has_target=True):
    """Simulate a single trigger at the LIVE, REALISTIC, STRESS, and BarParity bands."""
    t_dec = float(t['sec'] + 60.0)
    if has_target:
        t_close = min(t_dec + t['max_hold_s'], float(t['close_cut_s']))
        tgt_pts = t['tgt_mult'] * t['r_pts']
        max_hold_s = t['max_hold_s']
    else:
        t_close = float(t['close_cut_s'])  # hold to 15:55 ET
        tgt_pts = 1e6
        max_hold_s = float(t['close_cut_s']) - t_dec

    entry_ref = t['entry_ref']
    side = t['side']
    r_pts = t['r_pts']
    stop = entry_ref - side * r_pts
    t1 = entry_ref + side * tgt_pts
    stop_f = entry_ref + side * r_pts
    t1_f = entry_ref - side * tgt_pts

    res_l = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, live_band, rth=True)
    res_lf = FS.simulate_fire(t_sec, t_px, t_dec, t_close, -side, -1e9, 1e9, stop_f, t1_f, live_band, rth=True)
    res_r = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, fills.REALISTIC, rth=True)
    res_rf = FS.simulate_fire(t_sec, t_px, t_dec, t_close, -side, -1e9, 1e9, stop_f, t1_f, fills.REALISTIC, rth=True)
    res_s = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, fills.STRESS, rth=True)

    bar_r = MM.realistic_bar_replay(
        arr['o'], arr['h'], arr['l'], arr['c'], arr['sec'],
        t['i'], side, entry_ref, r_pts, tgt_pts, max_hold_s, t['close_cut_s']
    )

    dol_l = float(res_l['dollars'])
    dol_lf = float(res_lf['dollars'])
    dol_r = float(res_r['dollars'])
    dol_rf = float(res_rf['dollars'])

    return {
        'date': d,
        'sec': t['sec'],
        'side': side,
        'r_pts': round(r_pts, 2),
        'onva_side': t.get('onva_side'),
        'pnl_live': dol_l,
        'pnl_live_flip': dol_lf,
        's1_live': (dol_l - dol_lf) / 2.0,
        'pnl_real': dol_r,
        's1_real': (dol_r - dol_rf) / 2.0,
        'pnl_stress': float(res_s['dollars']),
        'pnl_bar': float(bar_r['pnl']) if bar_r else 0.0,
        'outcome_live': res_l['outcome'],
        'filled_live': bool(res_l['filled']),
    }


def simulate_trigs(trigs, sessions_arr, live_band, has_target=True):
    rows = []
    by_date = defaultdict(list)
    for t in trigs:
        by_date[t['date']].append(t)

    for d in sorted(by_date.keys()):
        assert_only_2026_judging_block([d], label='simulate_trigs')
        sess_ticks = store.load_session(d, 'NQ')
        if sess_ticks is None or len(sess_ticks) == 0:
            continue
        t_sec = sess_ticks['sec'].values.astype(float)
        t_px = sess_ticks['price'].values.astype(float)
        arr = sessions_arr[d]

        for t in by_date[d]:
            rows.append(simulate_single_trig(d, t, arr, t_sec, t_px, live_band, has_target=has_target))
    return pd.DataFrame(rows)


def day_block_boot(df, col, n_boot=N_BOOT, seed=SEED):
    if len(df) == 0 or df['date'].nunique() < 2:
        m = float(df[col].mean()) if len(df) else None
        return {'n': int(len(df)), 'days': int(df['date'].nunique()) if len(df) else 0, 'mean': m, 'ci95': None, 'p_one': None, 'boot': None}
    obs = float(df[col].mean())
    grp = df.groupby('date', sort=True)[col]
    sums = grp.sum().values.astype(float)
    cnts = grp.count().values.astype(float)
    g = len(sums)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(n_boot, g))
    boot = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    q025, q975 = np.quantile(boot, [0.025, 0.975])
    p_one = float((np.sum(boot <= 0.0) + 1.0) / (n_boot + 1.0))
    return {
        'n': int(len(df)),
        'days': int(g),
        'mean': round(obs, 2),
        'total': round(float(df[col].sum()), 2),
        'ci95': [round(float(q025), 2), round(float(q975), 2)],
        'p_one': round(p_one, 5),
        'boot': boot,
    }


def holm_adjust(items_dict):
    m = len(items_dict)
    ordered = sorted(items_dict.items(), key=lambda kv: kv[1]['p_one'] if kv[1]['p_one'] is not None else 1.0)
    running_max = 0.0
    out = {}
    for rank, (name, res) in enumerate(ordered):
        mult = m - rank
        p_raw = res['p_one'] if res['p_one'] is not None else 1.0
        p_holm = min(1.0, max(running_max, mult * p_raw))
        running_max = p_holm
        alpha_adj = ALPHA_ONE_SIDED / mult
        b = res.get('boot')
        holm_lb = round(float(np.quantile(b, alpha_adj)), 2) if b is not None else None
        out[name] = {
            'rank': rank + 1,
            'mult': mult,
            'p_raw': p_raw,
            'p_holm': round(p_holm, 5),
            'holm_95_lb': holm_lb,
        }
    return out


def top_k_day_share(df, col, k=5):
    if len(df) == 0:
        return None
    daily = df.groupby('date')[col].sum()
    tot = float(daily.sum())
    if tot <= 0:
        return None
    return round(float(daily.nlargest(k).sum()) / tot, 4)


def main():
    t0 = time.time()
    print('=== J38: MM4 2026 CHECK + T3 HOLD-TO-15:55 + MM4 x ONVA (2026-06-15..2026-11-20) ===')
    live_delay_s = load_live_acd_delay()
    live_band = fills.live_band(live_delay_s)
    print(f'LIVE acd p50 delay: {live_delay_s:.2f}s | Sealed 2025-05-17..2026-06-14 & Explore 2023..2025 excluded.')

    df_2026 = MM.load_minutes_window if hasattr(MM, 'load_minutes_window') else None
    path = os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')
    df = pd.read_parquet(path)
    df = df[(df['date'] >= P2_START) & (df['date'] <= P2_END)].copy()
    assert_only_2026_judging_block(df['date'].unique(), label='parquet_load')
    roll_mask = df['date'].map(MM.is_inside_nq_roll_week)
    df = df[~roll_mask].sort_values(['date', 'sec']).reset_index(drop=True)
    n_clean_days = df['date'].nunique()
    print(f'Loaded {n_clean_days} clean RTH sessions ({P2_START}..{P2_END}, ex roll weeks).')

    mm4_trigs, t2_trigs, sessions_arr, session_onva = build_blind_triggers(df)
    t3_trigs = [t for t in mm4_trigs if t['onva_side'] in (1, -1)]
    mm4_inside_trigs = [t for t in mm4_trigs if t['onva_side'] == 0]

    # STEP 1: Print MDE80 BEFORE any outcome is simulated
    blind_power = {
        'T1_MM4': compute_blind_power(mm4_trigs, sd=57.26, deff=1.05),
        'T2_T3_HOLD1555': compute_blind_power(t2_trigs, sd=70.00, deff=1.00),
        'T3_MM4_OUTSIDE_ONVA': compute_blind_power(t3_trigs, sd=57.26, deff=1.05),
    }
    print('\n--- PRE-RESULT BLIND MDE80 (Holm m = 3, alpha_1 = 0.00833, 80% power, z_MDE = 3.236) ---')
    for k, bp in blind_power.items():
        print(f"  {k}: N={bp['n']} ({bp['days']}d, H1={bp['h1']}/H2={bp['h2']}) | SD_ref=${bp['sd_assumed']:.2f} | MDE80(DEFF)=${bp['mde80_deff']} | MDE80(N_eff)=${bp['mde80_neff']}")
    print(f"  (Informational: MM4 inside-ONVA blind N={len(mm4_inside_trigs)})")

    # STEP 2: Simulate outcomes
    print('\n--- SIMULATING 2026 OUTCOMES (LIVE 90.8s, REALISTIC, STRESS, BarParity) ---')
    df_t1 = simulate_trigs(mm4_trigs, sessions_arr, live_band, has_target=True)
    df_t2 = simulate_trigs(t2_trigs, sessions_arr, live_band, has_target=False)
    df_t3 = df_t1[df_t1['onva_side'].isin([1, -1])].copy()
    df_t3_in = df_t1[df_t1['onva_side'] == 0].copy()

    dfs = {'T1_MM4': df_t1, 'T2_T3_HOLD1555': df_t2, 'T3_MM4_OUTSIDE_ONVA': df_t3}
    boot_live = {k: day_block_boot(d, 'pnl_live') for k, d in dfs.items()}
    boot_s1 = {k: day_block_boot(d, 's1_live') for k, d in dfs.items()}
    holm_live = holm_adjust(boot_live)
    holm_s1 = holm_adjust(boot_s1)

    results = {}
    print('\n--- PRIMARY RESULTS (2026-06-15..2026-11-20, Holm m = 3) ---')
    for k, d in dfs.items():
        d_h1 = d[d['date'] <= H1_END]
        d_h2 = d[d['date'] >= H2_START]
        bl = boot_live[k]
        bs = boot_s1[k]
        hl = holm_live[k]
        hs = holm_s1[k]

        h1_live = round(float(d_h1['pnl_live'].mean()), 2) if len(d_h1) else None
        h2_live = round(float(d_h2['pnl_live'].mean()), 2) if len(d_h2) else None
        h1_s1 = round(float(d_h1['s1_live'].mean()), 2) if len(d_h1) else None
        h2_s1 = round(float(d_h2['s1_live'].mean()), 2) if len(d_h2) else None

        holds_up = bool(
            hl['holm_95_lb'] is not None and hl['holm_95_lb'] > 0.0
            and h1_live is not None and h1_live > 0.0
            and h2_live is not None and h2_live > 0.0
            and bs['mean'] is not None and bs['mean'] > 0.0
        )
        lead_pos_both = bool(
            bl['mean'] is not None and bl['mean'] > 0.0
            and h1_live is not None and h1_live > 0.0
            and h2_live is not None and h2_live > 0.0
            and bs['mean'] is not None and bs['mean'] > 0.0
        )

        results[k] = {
            'n': int(len(d)),
            'days': int(d['date'].nunique()) if len(d) else 0,
            'pnl_live': {x: y for x, y in bl.items() if x != 'boot'},
            's1_live': {x: y for x, y in bs.items() if x != 'boot'},
            'holm_live': hl,
            'holm_s1': hs,
            'pnl_real_mean': round(float(d['pnl_real'].mean()), 2) if len(d) else None,
            's1_real_mean': round(float(d['s1_real'].mean()), 2) if len(d) else None,
            'pnl_stress_mean': round(float(d['pnl_stress'].mean()), 2) if len(d) else None,
            'pnl_bar_mean': round(float(d['pnl_bar'].mean()), 2) if len(d) else None,
            'h1': {'n': int(len(d_h1)), 'pnl_live': h1_live, 's1_live': h1_s1},
            'h2': {'n': int(len(d_h2)), 'pnl_live': h2_live, 's1_live': h2_s1},
            'top5_day_share': top_k_day_share(d, 'pnl_live', 5),
            'holds_up': holds_up,
            'lead_positive_both_halves': lead_pos_both,
        }
        print(
            f"  {k}: N={len(d)} | LIVE=${bl['mean']:+.2f}/fire (95% CI {bl['ci95']}, Holm95LB={hl['holm_95_lb']:+.2f}, p_holm={hl['p_holm']:.4f}) | "
            f"S1_live=${bs['mean']:+.2f} (Holm95LB={hs['holm_95_lb']:+.2f}) | "
            f"H1=${h1_live:+.2f} (n={len(d_h1)}) / H2=${h2_live:+.2f} (n={len(d_h2)}) | "
            f"REAL=${results[k]['pnl_real_mean']:+.2f} STRESS=${results[k]['pnl_stress_mean']:+.2f} Bar=${results[k]['pnl_bar_mean']:+.2f} | "
            f"HOLDS_UP={holds_up}"
        )

    # Informational ONVA contrast: outside minus inside
    in_mean = round(float(df_t3_in['pnl_live'].mean()), 2) if len(df_t3_in) else None
    out_mean = results['T3_MM4_OUTSIDE_ONVA']['pnl_live']['mean']
    contrast = round(out_mean - in_mean, 2) if (out_mean is not None and in_mean is not None) else None
    onva_info = {
        'outside_n': int(len(df_t3)),
        'outside_pnl_live': out_mean,
        'inside_n': int(len(df_t3_in)),
        'inside_pnl_live': in_mean,
        'outside_minus_inside_live': contrast,
        'sessions_outside': sum(1 for v in session_onva.values() if v['onva_side'] in (1, -1)),
        'sessions_inside': sum(1 for v in session_onva.values() if v['onva_side'] == 0),
        'sessions_missing': sum(1 for v in session_onva.values() if v['onva_side'] is None),
    }
    print(f"\n--- INFORMATIONAL ONVA CONTRAST (MM4) ---")
    print(f"  Outside ONVA: N={onva_info['outside_n']}, LIVE=${out_mean:+.2f} | Inside ONVA: N={onva_info['inside_n']}, LIVE=${in_mean:+.2f} | Diff (Out - In)=${contrast:+.2f}")
    print(f"  Session ONVA counts: outside={onva_info['sessions_outside']}, inside={onva_info['sessions_inside']}, missing={onva_info['sessions_missing']}")

    os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
    out_json = os.path.join(ROOT, 'reports', 'mm4_followups_2026_2026-11-23.json')
    payload = {
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S'),
        'look_id': 473,
        'window': f'{P2_START}..{P2_END}',
        'clean_sessions': int(n_clean_days),
        'live_acd_p50_delay_s': live_delay_s,
        'blind_power': blind_power,
        'results': results,
        'onva_contrast_info': onva_info,
        'elapsed_s': round(time.time() - t0, 1),
    }
    with open(out_json, 'w') as f:
        json.dump(payload, f, indent=2)
    print(f"\nWrote {out_json} in {time.time() - t0:.1f}s")


if __name__ == '__main__':
    main()
