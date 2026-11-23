"""
ENTRY FIX (Claude, 2026-11-23): simulate_fire is called with an open entry zone (-1e9, 1e9) = a MARKET entry at the live-lag arrival tick.
The J36/J38 originals passed entry_lo = entry_hi = the signal close, which fire_sim treats as a LIMIT at that price: running breakouts never
filled and the fills that did happen were the adverse pullbacks. Bar parity (market at the next open) was always market.
J36 Runner: Market-Mechanics Candidates MM1..MM6 (docs/MM_CANDIDATES_PREREG_20261123.md).

Usage:
  scripts/msm/guard.sh 1500 /home/mmoniz/trading-journal/scratch/.venv/bin/python -W ignore scripts/msm/run_mm_candidates.py
"""
import gc
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = ROOT if os.path.exists(os.path.join(ROOT, '.env')) else '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes')) else MAIN_ROOT

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import store
store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')
import fills
import fire_sim as FS
import mm_candidates as MM

ET = ZoneInfo('America/New_York')

EXPLORE_START = '2023-03-07'
EXPLORE_SCORE_START = '2023-03-09'
EXPLORE_END = '2025-05-16'
HALF_A_END = '2024-04-12'
HALF_B_START = '2024-04-15'

P2_START = '2026-06-15'
P2_END = '2026-11-20'
H1_END = '2026-10-10'
H2_START = '2026-10-13'

N_BOOT = 10000
SEED = 20261123
ALPHA_ONE_SIDED = 0.025

PREREG_SPECS = {
    'MM1': {'name': 'MM1_ON_IB_BUILD_BREAKOUT', 'sd': 56.62, 'deff': 1.25, 'cooldown': 1200, 'rth': True},
    'MM2': {'name': 'MM2_SESSION_EXTREME_SWEEP_RECLAIM', 'sd': 50.19, 'deff': 1.25, 'cooldown': 900, 'rth': True},
    'MM3': {'name': 'MM3_VOL_SQUEEZE_VOLUME_BREAK', 'sd': 56.62, 'deff': 1.25, 'cooldown': 1200, 'rth': True},
    'MM4': {'name': 'MM4_MORNING_IMPULSE_PULLBACK_RESUME', 'sd': 57.26, 'deff': 1.05, 'cooldown': 99999, 'rth': True},
    'MM5': {'name': 'MM5_AFTERNOON_EXHAUSTION_SNAPBACK', 'sd': 50.19, 'deff': 1.25, 'cooldown': 1200, 'rth': True},
    'MM6': {'name': 'MM6_DELTA_ABSORPTION_TRAP', 'sd': 50.19, 'deff': 1.25, 'cooldown': 900, 'rth': True},
}

GBX_SPECS = {
    'MM1_GBX_CONT': {'base': 'MM1', 'flip': 1, 'sd': 21.49, 'deff': 1.25, 'cooldown': 1200},
    'MM1_GBX_REV':  {'base': 'MM1', 'flip': -1, 'sd': 21.49, 'deff': 1.25, 'cooldown': 1200},
    'MM2_GBX':      {'base': 'MM2', 'flip': 1, 'sd': 19.16, 'deff': 1.25, 'cooldown': 900},
    'MM3_GBX_CONT': {'base': 'MM3', 'flip': 1, 'sd': 21.49, 'deff': 1.25, 'cooldown': 1200},
    'MM3_GBX_REV':  {'base': 'MM3', 'flip': -1, 'sd': 21.49, 'deff': 1.25, 'cooldown': 1200},
    'MM5_GBX':      {'base': 'MM5', 'flip': 1, 'sd': 19.16, 'deff': 1.25, 'cooldown': 1200},
    'MM6_GBX':      {'base': 'MM6', 'flip': 1, 'sd': 19.16, 'deff': 1.25, 'cooldown': 900},
}


def load_live_acd_delay():
    p = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'live_lag.json')
    with open(p) as f:
        d = json.load(f)
    return float(d['by_source']['acd']['p50'])


def load_minutes_window(start_date, end_date):
    path = os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')
    df = pd.read_parquet(path)
    df = df[(df['date'] >= start_date) & (df['date'] <= end_date)].copy()
    MM.assert_no_sealed(df['date'].unique(), label=f'minutes_{start_date}_{end_date}')
    roll_mask = df['date'].map(MM.is_inside_nq_roll_week)
    df = df[~roll_mask].sort_values(['date', 'sec']).reset_index(drop=True)
    return df


def generate_triggers_for_window(df, score_start_date):
    """Build causal ClockQuantileStore day-by-day and collect blind triggers + controls."""
    qstore = MM.ClockQuantileStore(window_sessions=20, min_sessions=10, min_obs=20)
    rth_trigs = defaultdict(list)
    rth_ctrls = defaultdict(list)
    gbx_trigs = defaultdict(list)
    sessions_arr = {}
    session_meta = {}

    prior_rth_hi = None
    prior_rth_lo = None

    for d, g in df.groupby('date', sort=True):
        MM.assert_no_sealed([d], label='generate_triggers')
        ev_missing = bool(g['evening_missing'].iloc[0]) if 'evening_missing' in g.columns else False
        arr = MM._session_arrays(g)
        sessions_arr[d] = arr
        session_meta[d] = {'evening_missing': ev_missing}

        if d >= score_start_date:
            t1, c1 = MM.detect_mm1_triggers(arr, qstore, evening_missing=ev_missing, mode='RTH')
            t2, c2 = MM.detect_mm2_triggers(arr, mode='RTH')
            t3, c3 = MM.detect_mm3_triggers(arr, qstore, mode='RTH')
            t4, c4 = MM.detect_mm4_triggers(arr, qstore)
            t5, c5 = MM.detect_mm5_triggers(arr, qstore, mode='RTH')
            t6, c6 = MM.detect_mm6_triggers(arr, qstore, mode='RTH')

            for k, tl, cl in (
                ('MM1', t1, c1), ('MM2', t2, c2), ('MM3', t3, c3),
                ('MM4', t4, c4), ('MM5', t5, c5), ('MM6', t6, c6),
            ):
                for t in tl:
                    t['date'] = d
                    rth_trigs[k].append(t)
                for c in cl:
                    c['date'] = d
                    rth_ctrls[k].append(c)

            # Globex arms
            tg1, _ = MM.detect_mm1_triggers(arr, qstore, evening_missing=ev_missing, mode='GBX', pd_high=prior_rth_hi, pd_low=prior_rth_lo)
            tg2, _ = MM.detect_mm2_triggers(arr, mode='GBX')
            tg3, _ = MM.detect_mm3_triggers(arr, qstore, mode='GBX')
            tg5, _ = MM.detect_mm5_triggers(arr, qstore, mode='GBX')
            tg6, _ = MM.detect_mm6_triggers(arr, qstore, mode='GBX')
            for gk, tl in (('MM1', tg1), ('MM2', tg2), ('MM3', tg3), ('MM5', tg5), ('MM6', tg6)):
                for t in tl:
                    t['date'] = d
                    gbx_trigs[gk].append(t)

        # Update quantiles strictly AFTER session d completes
        mets = MM.compute_session_metrics_for_quantiles(arr)
        cb = mets['cb']
        for mname in ('vol1', 'bar_range', 'range15', 'absdelta3', 'vol3', 'rth_range', 'disp930', 'gbx_range'):
            qstore.add_session_metric(mname, d, cb, mets[mname])

        # Update prior RTH high/low for next session's Globex MM1
        rth_mask = (arr['sec'] >= MM.RTH_OPEN_S) & (arr['sec'] < MM.RTH_CLOSE_S)
        if np.any(rth_mask):
            prior_rth_hi = float(np.max(arr['h'][rth_mask]))
            prior_rth_lo = float(np.min(arr['l'][rth_mask]))

    return rth_trigs, rth_ctrls, gbx_trigs, sessions_arr


def compute_blind_power(trigs, sd, deff, half_split_date=HALF_A_END):
    """Compute outcome-blind N, active days, N_eff (Kish), Half A/B, and MDE80."""
    n = len(trigs)
    if n == 0:
        return {'n': 0, 'days': 0, 'n_eff': 0.0, 'half_a': 0, 'half_b': 0, 'mde80_deff': None, 'mde80_neff': None}
    day_cnts = defaultdict(int)
    ha = hb = 0
    for t in trigs:
        day_cnts[t['date']] += 1
        if t['date'] <= half_split_date:
            ha += 1
        else:
            hb += 1
    cnts = np.array(list(day_cnts.values()), dtype=float)
    n_eff = float((cnts.sum() ** 2) / np.sum(cnts ** 2))
    z_mde = 3.480
    mde_deff = round(z_mde * sd * np.sqrt(deff / n), 2)
    mde_neff = round(z_mde * sd / np.sqrt(n_eff), 2)
    return {
        'n': n,
        'days': len(day_cnts),
        'n_eff': round(n_eff, 1),
        'half_a': ha,
        'half_b': hb,
        'sd': sd,
        'deff': deff,
        'mde80_deff': mde_deff,
        'mde80_neff': mde_neff,
    }


def simulate_all_outcomes(rth_trigs, rth_ctrls, gbx_trigs, sessions_arr, live_delay_s, run_keys=None, include_gbx=True):
    """Simulate tick-level (REALISTIC, STRESS, LIVE) and bar-level (realistic()) outcomes.

    Enforces max 1 open position + cooldown per candidate track causally.
    """
    live_band = fills.live_band(live_delay_s)
    if run_keys is None:
        run_keys = list(PREREG_SPECS.keys())

    # Organize triggers by date for single-pass tick loading
    by_date_rth = defaultdict(lambda: defaultdict(list))
    by_date_ctrl = defaultdict(lambda: defaultdict(list))
    by_date_gbx = defaultdict(lambda: defaultdict(list))

    all_dates = set()
    for k in run_keys:
        for t in rth_trigs[k]:
            by_date_rth[t['date']][k].append(t)
            all_dates.add(t['date'])
        for c in rth_ctrls[k]:
            by_date_ctrl[c['date']][k].append(c)
            all_dates.add(c['date'])
    if include_gbx:
        for gk in ('MM1', 'MM2', 'MM3', 'MM5', 'MM6'):
            for t in gbx_trigs[gk]:
                by_date_gbx[t['date']][gk].append(t)
                all_dates.add(t['date'])

    rth_rows = defaultdict(list)
    ctrl_rows = defaultdict(list)
    gbx_rows = defaultdict(list)

    sorted_dates = sorted(all_dates)
    MM.assert_no_sealed(sorted_dates, label='simulate_all_outcomes')

    for idx_d, d in enumerate(sorted_dates):
        if (idx_d + 1) % 100 == 0:
            print(f'  ...simulating date {idx_d + 1}/{len(sorted_dates)} ({d})', flush=True)
        sess_ticks = store.load_session(d, 'NQ')
        if sess_ticks is None or len(sess_ticks) == 0:
            continue
        t_sec = sess_ticks['sec'].values.astype(float)
        t_px = sess_ticks['price'].values.astype(float)
        arr = sessions_arr[d]

        # RTH candidates
        for k in run_keys:
            cooldown_s = PREREG_SPECS[k]['cooldown']
            last_exit_s = -1e9
            for t in sorted(by_date_rth[d][k], key=lambda x: x['sec']):
                t_dec = float(t['sec'] + 60.0)
                if t_dec < last_exit_s + cooldown_s:
                    continue
                t_close = min(t_dec + t['max_hold_s'], float(t['close_cut_s']))
                entry_ref = t['entry_ref']
                side = t['side']
                r_pts = t['r_pts']
                stop = entry_ref - side * r_pts
                t1 = entry_ref + side * t['tgt_mult'] * r_pts
                stop_f = entry_ref + side * r_pts
                t1_f = entry_ref - side * t['tgt_mult'] * r_pts

                res_r = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, fills.REALISTIC, rth=True)
                res_rf = FS.simulate_fire(t_sec, t_px, t_dec, t_close, -side, -1e9, 1e9, stop_f, t1_f, fills.REALISTIC, rth=True)
                res_s = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, fills.STRESS, rth=True)
                res_sf = FS.simulate_fire(t_sec, t_px, t_dec, t_close, -side, -1e9, 1e9, stop_f, t1_f, fills.STRESS, rth=True)
                res_l = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, live_band, rth=True)
                res_lf = FS.simulate_fire(t_sec, t_px, t_dec, t_close, -side, -1e9, 1e9, stop_f, t1_f, live_band, rth=True)

                bar_r = MM.realistic_bar_replay(
                    arr['o'], arr['h'], arr['l'], arr['c'], arr['sec'],
                    t['i'], side, entry_ref, r_pts, t['tgt_mult'] * r_pts, t['max_hold_s'], t['close_cut_s']
                )

                if res_r['filled']:
                    last_exit_s = float(res_r['t_exit'])
                else:
                    last_exit_s = t_dec

                dol_r = float(res_r['dollars'])
                dol_l = float(res_l['dollars'])
                dol_rf = float(res_rf['dollars'])
                dol_lf = float(res_lf['dollars'])
                rth_rows[k].append({
                    'date': d,
                    'sec': t['sec'],
                    'side': side,
                    'r_pts': r_pts,
                    'pnl_real': dol_r,
                    'pnl_real_flip': dol_rf,
                    's1_real': (dol_r - dol_rf) / 2.0,
                    'pnl_stress': float(res_s['dollars']),
                    'pnl_stress_flip': float(res_sf['dollars']),
                    's1_stress': (float(res_s['dollars']) - float(res_sf['dollars'])) / 2.0,
                    'pnl_live': dol_l,
                    's1_live': (dol_l - dol_lf) / 2.0,
                    'pnl_min_rl': min(dol_r, dol_l),
                    'pnl_bar': float(bar_r['pnl']) if bar_r else 0.0,
                    'filled_real': bool(res_r['filled']),
                    'outcome_real': res_r['outcome'],
                })

            # Same-day controls (no overlap restriction beyond 15m spacing)
            last_c_exit = -1e9
            for c in sorted(by_date_ctrl[d][k], key=lambda x: x['sec']):
                t_dec = float(c['sec'] + 60.0)
                if t_dec < last_c_exit + cooldown_s:
                    continue
                t_close = min(t_dec + c['max_hold_s'], float(c['close_cut_s']))
                entry_ref = c['entry_ref']
                side = c['side']
                r_pts = c['r_pts']
                stop = entry_ref - side * r_pts
                t1 = entry_ref + side * c['tgt_mult'] * r_pts
                res_c = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, fills.REALISTIC, rth=True)
                last_c_exit = float(res_c['t_exit']) if res_c['filled'] else t_dec
                ctrl_rows[k].append({'date': d, 'sec': c['sec'], 'pnl_real': float(res_c['dollars'])})

        # Globex secondary arms
        if include_gbx:
            for gname, gspec in GBX_SPECS.items():
                bk = gspec['base']
                flip = gspec['flip']
                cooldown_s = gspec['cooldown']
                last_exit_s = -1e9
                for t in sorted(by_date_gbx[d][bk], key=lambda x: x['sec']):
                    t_dec = float(t['sec'] + 60.0)
                    if t_dec < last_exit_s + cooldown_s:
                        continue
                    t_close = min(t_dec + t['max_hold_s'], float(t['close_cut_s']))
                    entry_ref = t['entry_ref']
                    side = t['side'] * flip
                    r_pts = t['r_pts']
                    stop = entry_ref - side * r_pts
                    t1 = entry_ref + side * t['tgt_mult'] * r_pts
                    stop_f = entry_ref + side * r_pts
                    t1_f = entry_ref - side * t['tgt_mult'] * r_pts

                    res_r = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, fills.REALISTIC, rth=False)
                    res_rf = FS.simulate_fire(t_sec, t_px, t_dec, t_close, -side, -1e9, 1e9, stop_f, t1_f, fills.REALISTIC, rth=False)
                    res_s = FS.simulate_fire(t_sec, t_px, t_dec, t_close, side, -1e9, 1e9, stop, t1, fills.STRESS, rth=False)
                    res_sf = FS.simulate_fire(t_sec, t_px, t_dec, t_close, -side, -1e9, 1e9, stop_f, t1_f, fills.STRESS, rth=False)

                    last_exit_s = float(res_r['t_exit']) if res_r['filled'] else t_dec
                    dol_r = float(res_r['dollars'])
                    dol_rf = float(res_rf['dollars'])
                    gbx_rows[gname].append({
                        'date': d,
                        'sec': t['sec'],
                        'pnl_real': dol_r,
                        's1_real': (dol_r - dol_rf) / 2.0,
                        'pnl_stress': float(res_s['dollars']),
                        's1_stress': (float(res_s['dollars']) - float(res_sf['dollars'])) / 2.0,
                    })

        del sess_ticks
        if (idx_d + 1) % 100 == 0:
            gc.collect()

    return (
        {k: pd.DataFrame(v) for k, v in rth_rows.items()},
        {k: pd.DataFrame(v) for k, v in ctrl_rows.items()},
        {k: pd.DataFrame(v) for k, v in gbx_rows.items()},
    )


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


def top_k_day_share(df, col, k=5):
    if len(df) == 0:
        return None
    daily = df.groupby('date')[col].sum()
    tot = float(daily.sum())
    if tot <= 0:
        return None
    top_k = float(daily.nlargest(k).sum())
    return round(top_k / tot, 4)


def holm_adjust(items_dict):
    """Apply Holm-Bonferroni over a dict of {name: boot_result}."""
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


def compute_overlap_with_active_setups(rth_trigs_p1, rth_trigs_p2=None):
    """Outcome-blind trigger timestamp overlap (+/- 5 min) against active_setups."""
    import psycopg2
    conn = psycopg2.connect(
        host='localhost', port=5432, dbname='trading_journal',
        user='gemini_readonly', password=os.environ.get('PG_RO_PW', 'gemini_ro_2026'),
    )
    try:
        conn.set_session(readonly=True)
        q = """
            SELECT setup_type, fired_at
            FROM active_setups
            WHERE fired_at IS NOT NULL
              AND (fired_at::date <= %s OR fired_at::date >= %s)
        """
        df_as = pd.read_sql(q, conn, params=(EXPLORE_END, P2_START))
    finally:
        conn.close()

    df_as['fired_et'] = pd.to_datetime(df_as['fired_at'], utc=True).dt.tz_convert('America/New_York')
    df_as['date'] = df_as['fired_et'].dt.strftime('%Y-%m-%d')
    MM.assert_no_sealed(df_as['date'].unique(), label='active_setups_overlap')

    # Compute seconds since 18:00 ET prior day: if hour >= 18, sec = (h-18)*3600 + m*60 + s; else (h+6)*3600 + ...
    # Note: active_setups fired_et on trade_date d at 09:30 -> (9+6)*3600 + 1800 = 55800!
    hr = df_as['fired_et'].dt.hour
    mn = df_as['fired_et'].dt.minute
    sc = df_as['fired_et'].dt.second
    df_as['sec'] = np.where(hr >= 18, (hr - 18) * 3600 + mn * 60 + sc, (hr + 6) * 3600 + mn * 60 + sc)
    # Adjust session_date for >= 18:00 ET fires to next calendar date if needed, or match on RTH (hr < 17)
    rth_as = df_as[hr < 17].copy()

    def _calc_share(trigs, setup_filter_fn=None, date_min=None):
        sub_as = rth_as if setup_filter_fn is None else rth_as[rth_as['setup_type'].map(setup_filter_fn)]
        if date_min is not None:
            trigs = [t for t in trigs if t['date'] >= date_min]
            sub_as = sub_as[sub_as['date'] >= date_min]
        if not trigs or len(sub_as) == 0:
            return {'n_cand': len(trigs), 'n_as': len(sub_as), 'overlap_n': 0, 'share': 0.0}
        by_d = defaultdict(list)
        for d_s, s_val in zip(sub_as['date'], sub_as['sec']):
            by_d[d_s].append(float(s_val))
        hits = 0
        for t in trigs:
            t_sec = float(t['sec'] + 60.0)
            cands = by_d.get(t['date'])
            if cands and any(abs(t_sec - cs) <= 300.0 for cs in cands):
                hits += 1
        return {'n_cand': len(trigs), 'n_as': int(len(sub_as)), 'overlap_n': hits, 'share': round(hits / len(trigs), 4)}

    overlap = {}
    # Explore overlap (where active_setups starts 2023-11-15)
    for k in ('MM1', 'MM2', 'MM3', 'MM4', 'MM5', 'MM6'):
        overlap[k] = {
            'explore_all_setups': _calc_share(rth_trigs_p1[k], None, date_min='2023-11-15'),
        }
    overlap['MM1']['explore_open_drive'] = _calc_share(
        rth_trigs_p1['MM1'], lambda s: 'OPEN_DRIVE' in s or 'OPENING_DRIVE' in s or 'OPEN_TEST_DRIVE' in s, date_min='2023-11-15'
    )
    if rth_trigs_p2 is not None:
        overlap['MM1']['p2_orb15_drive'] = _calc_share(
            rth_trigs_p2['MM1'], lambda s: 'OPENING_DRIVE_15MIN' in s or 'OPEN_DRIVE' in s
        )
        overlap['MM2']['p2_stop_sweep_fsr'] = _calc_share(
            rth_trigs_p2['MM2'], lambda s: s.startswith('STOP_SWEEP') or s.startswith('FAILED_SWEEP_REVERSAL')
        )
        overlap['MM5']['p2_flush'] = _calc_share(
            rth_trigs_p2['MM5'], lambda s: 'FLUSH' in s
        )
    return overlap


def log_phase2_look(passers):
    payload = {
        'family': 'mm_candidates_phase2_20261123',
        'dataWindow': f'{P2_START}..{P2_END} (post-seal validation block, Phase 1 passers only)',
        'kind': 'EXPLORE',
        'tests': len(passers),
        'label': f'J36 Phase 2 validation for Phase 1 passers: {",".join(passers)}',
        'script': 'scripts/msm/run_mm_candidates.py',
        'prereg': 'docs/MM_CANDIDATES_PREREG_20261123.md',
        'ref': 'mm_candidates_phase2_20261123',
    }
    log_js = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def main():
    t0 = time.time()
    print('=== J36 Market-Mechanics Candidates (MM1..MM6) ===')
    print(f'Explore window: {EXPLORE_SCORE_START}..{EXPLORE_END} (warm-up from {EXPLORE_START}; sealed {MM.SEALED_START}..{MM.SEALED_END} NEVER read)')

    live_delay_s = load_live_acd_delay()
    print(f'LIVE acd p50 delay: {live_delay_s:.2f}s')

    df_p1 = load_minutes_window(EXPLORE_START, EXPLORE_END)
    print(f'Loaded {len(df_p1)} minute bars across {df_p1["date"].nunique()} clean sessions.')

    rth_trigs, rth_ctrls, gbx_trigs, sessions_arr = generate_triggers_for_window(df_p1, EXPLORE_SCORE_START)

    # STEP 0: Print every MDE80 BEFORE any outcome is computed
    print('\n--- BLIND POWER & MDE80 (PRINTED BEFORE ANY OUTCOMES) ---')
    blind_rth = {}
    for k, spec in PREREG_SPECS.items():
        bp = compute_blind_power(rth_trigs[k], spec['sd'], spec['deff'])
        blind_rth[k] = bp
        print(f"  {k} ({spec['name']}): N={bp['n']}, days={bp['days']}, N_eff={bp['n_eff']}, HalfA/B={bp['half_a']}/{bp['half_b']}, SD=${bp['sd']:.2f}, MDE80(DEFF)=${bp['mde80_deff']}, MDE80(N_eff)=${bp['mde80_neff']}")

    blind_gbx = {}
    for gk, gspec in GBX_SPECS.items():
        bp = compute_blind_power(gbx_trigs[gspec['base']], gspec['sd'], gspec['deff'])
        blind_gbx[gk] = bp
        print(f"  {gk}: N={bp['n']}, days={bp['days']}, N_eff={bp['n_eff']}, MDE80(N_eff)=${bp['mde80_neff']}")

    # STEP 1: Simulate Phase 1 Explore outcomes
    print('\n--- PHASE 1: SIMULATING EXPLORE OUTCOMES (tick-exact fire_sim + bar-level realistic) ---')
    rth_dfs, ctrl_dfs, gbx_dfs = simulate_all_outcomes(rth_trigs, rth_ctrls, gbx_trigs, sessions_arr, live_delay_s)

    # Inference on RTH primary family (m = 6)
    boot_s1 = {}
    boot_abs = {}
    p1_results = {}
    for k in PREREG_SPECS:
        df_k = rth_dfs[k]
        df_c = ctrl_dfs[k]
        b_s1 = day_block_boot(df_k, 's1_real')
        b_abs = day_block_boot(df_k, 'pnl_real')
        b_ctrl = day_block_boot(df_c, 'pnl_real')
        boot_s1[k] = b_s1
        boot_abs[k] = b_abs

        df_ha = df_k[df_k['date'] <= HALF_A_END]
        df_hb = df_k[df_k['date'] >= HALF_B_START]

        p1_results[k] = {
            'n': int(len(df_k)),
            'days': int(df_k['date'].nunique()) if len(df_k) else 0,
            's1_real': {x: y for x, y in b_s1.items() if x != 'boot'},
            'pnl_real': {x: y for x, y in b_abs.items() if x != 'boot'},
            'ctrl_real': {x: y for x, y in b_ctrl.items() if x != 'boot'},
            's1_stress_mean': round(float(df_k['s1_stress'].mean()), 2) if len(df_k) else None,
            'pnl_stress_mean': round(float(df_k['pnl_stress'].mean()), 2) if len(df_k) else None,
            's1_live_mean': round(float(df_k['s1_live'].mean()), 2) if len(df_k) else None,
            'pnl_live_mean': round(float(df_k['pnl_live'].mean()), 2) if len(df_k) else None,
            'pnl_min_rl_mean': round(float(df_k['pnl_min_rl'].mean()), 2) if len(df_k) else None,
            'pnl_bar_mean': round(float(df_k['pnl_bar'].mean()), 2) if len(df_k) else None,
            'half_a_s1': round(float(df_ha['s1_real'].mean()), 2) if len(df_ha) else None,
            'half_a_pnl': round(float(df_ha['pnl_real'].mean()), 2) if len(df_ha) else None,
            'half_b_s1': round(float(df_hb['s1_real'].mean()), 2) if len(df_hb) else None,
            'half_b_pnl': round(float(df_hb['pnl_real'].mean()), 2) if len(df_hb) else None,
            'top5_day_share': top_k_day_share(df_k, 'pnl_real', 5),
        }

    holm_s1 = holm_adjust(boot_s1)
    holm_abs = holm_adjust(boot_abs)

    passers = []
    print('\n--- PHASE 1 RTH PRIMARY RESULTS (Holm m = 6) ---')
    for k in PREREG_SPECS:
        r = p1_results[k]
        hs1 = holm_s1[k]
        habs = holm_abs[k]
        r['holm_s1'] = hs1
        r['holm_abs'] = habs

        ctrl_m = r['ctrl_real']['mean'] if r['ctrl_real']['mean'] is not None else 0.0
        passed = bool(
            hs1['holm_95_lb'] is not None and hs1['holm_95_lb'] > 0.0
            and habs['holm_95_lb'] is not None and habs['holm_95_lb'] > 0.0
            and r['pnl_real']['mean'] > ctrl_m
            and r['s1_stress_mean'] is not None and r['s1_stress_mean'] > 0.0
            and r['pnl_stress_mean'] is not None and r['pnl_stress_mean'] > 0.0
            and r['half_a_s1'] is not None and r['half_a_s1'] > 0.0
            and r['half_b_s1'] is not None and r['half_b_s1'] > 0.0
            and r['half_a_pnl'] is not None and r['half_a_pnl'] > 0.0
            and r['half_b_pnl'] is not None and r['half_b_pnl'] > 0.0
        )
        r['phase1_pass'] = passed
        if passed:
            passers.append(k)
        print(
            f"  {k}: N={r['n']} ({r['days']}d) | S1_real={r['s1_real']['mean']:+.2f} (Holm95LB={hs1['holm_95_lb']:+.2f}, p_holm={hs1['p_holm']:.4f}) | "
            f"PnL_real={r['pnl_real']['mean']:+.2f} (Holm95LB={habs['holm_95_lb']:+.2f}) vs Ctrl={ctrl_m:+.2f} | "
            f"STRESS: S1={r['s1_stress_mean']:+.2f}, PnL={r['pnl_stress_mean']:+.2f} | LIVE(90.8s): PnL={r['pnl_live_mean']:+.2f} | "
            f"BarParity={r['pnl_bar_mean']:+.2f} | Halves S1=({r['half_a_s1']:+.2f}/{r['half_b_s1']:+.2f}) | PASS={passed}"
        )

    # Globex exploratory secondary family (m = 7)
    gbx_boot_s1 = {}
    gbx_boot_abs = {}
    gbx_results = {}
    for gk in GBX_SPECS:
        df_g = gbx_dfs[gk]
        bs1 = day_block_boot(df_g, 's1_real')
        babs = day_block_boot(df_g, 'pnl_real')
        gbx_boot_s1[gk] = bs1
        gbx_boot_abs[gk] = babs
        gbx_results[gk] = {
            'n': int(len(df_g)),
            'days': int(df_g['date'].nunique()) if len(df_g) else 0,
            's1_real': {x: y for x, y in bs1.items() if x != 'boot'},
            'pnl_real': {x: y for x, y in babs.items() if x != 'boot'},
            's1_stress_mean': round(float(df_g['s1_stress'].mean()), 2) if len(df_g) else None,
            'pnl_stress_mean': round(float(df_g['pnl_stress'].mean()), 2) if len(df_g) else None,
        }
    gholm_s1 = holm_adjust(gbx_boot_s1)
    gholm_abs = holm_adjust(gbx_boot_abs)
    print(f'\n--- GLOBEX SECONDARY EXPLORATORY ARMS (Holm m = {len(GBX_SPECS)}) ---')
    for gk in GBX_SPECS:
        gr = gbx_results[gk]
        gr['holm_s1'] = gholm_s1[gk]
        gr['holm_abs'] = gholm_abs[gk]
        print(
            f"  {gk}: N={gr['n']} ({gr['days']}d) | S1_real={gr['s1_real']['mean']:+.2f} (Holm95LB={gholm_s1[gk]['holm_95_lb']:+.2f}, p_holm={gholm_s1[gk]['p_holm']:.4f}) | "
            f"PnL_real={gr['pnl_real']['mean']:+.2f} (Holm95LB={gholm_abs[gk]['holm_95_lb']:+.2f}) | "
            f"STRESS: S1={gr['s1_stress_mean']:+.2f}, PnL={gr['pnl_stress_mean']:+.2f}"
        )

    # STEP 2: Phase 2 ONLY for Phase 1 passers
    p2_results = None
    p2_look = None
    rth_trigs_p2_blind = None
    df_p2 = load_minutes_window(P2_START, P2_END)
    rth_trigs_p2, rth_ctrls_p2, gbx_trigs_p2, sessions_arr_p2 = generate_triggers_for_window(df_p2, P2_START)
    rth_trigs_p2_blind = rth_trigs_p2

    if passers:
        print(f'\n--- PHASE 2 (2026-06-15..2026-11-20) FOR PASSERS: {passers} ---')
        p2_look = log_phase2_look(passers)
        print(f'Logged Phase 2 EXPLORE look: {p2_look}')
        rth_dfs_p2, ctrl_dfs_p2, _ = simulate_all_outcomes(
            rth_trigs_p2, rth_ctrls_p2, gbx_trigs_p2, sessions_arr_p2, live_delay_s, run_keys=passers, include_gbx=False
        )
        p2_results = {}
        for k in passers:
            df2 = rth_dfs_p2[k]
            df2_h1 = df2[df2['date'] <= H1_END]
            df2_h2 = df2[df2['date'] >= H2_START]
            p2_results[k] = {
                'pooled': {
                    'n': int(len(df2)),
                    's1_real': {x: y for x, y in day_block_boot(df2, 's1_real').items() if x != 'boot'},
                    'pnl_real': {x: y for x, y in day_block_boot(df2, 'pnl_real').items() if x != 'boot'},
                    's1_stress_mean': round(float(df2['s1_stress'].mean()), 2) if len(df2) else None,
                    'pnl_stress_mean': round(float(df2['pnl_stress'].mean()), 2) if len(df2) else None,
                    'top5_day_share': top_k_day_share(df2, 'pnl_real', 5),
                },
                'h1': {
                    'n': int(len(df2_h1)),
                    's1_real_mean': round(float(df2_h1['s1_real'].mean()), 2) if len(df2_h1) else None,
                    'pnl_real_mean': round(float(df2_h1['pnl_real'].mean()), 2) if len(df2_h1) else None,
                },
                'h2': {
                    'n': int(len(df2_h2)),
                    's1_real_mean': round(float(df2_h2['s1_real'].mean()), 2) if len(df2_h2) else None,
                    'pnl_real_mean': round(float(df2_h2['pnl_real'].mean()), 2) if len(df2_h2) else None,
                },
                'note_2026_10_12': '2026-10-12 excluded from H1/H2 split (hr-061) and included in pooled 2026 block.',
            }
            print(f"  {k} Phase 2: N={len(df2)} | S1_real={p2_results[k]['pooled']['s1_real']['mean']} | PnL_real={p2_results[k]['pooled']['pnl_real']['mean']} | H1={p2_results[k]['h1']['pnl_real_mean']} | H2={p2_results[k]['h2']['pnl_real_mean']}")
    else:
        print('\n--- PHASE 2 SKIPPED: 0 candidates passed Phase 1 ---')

    # STEP 3: Outcome-blind overlap with existing setups
    print('\n--- TRIGGER OVERLAP WITH EXISTING SETUPS (+/- 5 min) ---')
    overlap = compute_overlap_with_active_setups(rth_trigs, rth_trigs_p2_blind)
    print(json.dumps(overlap, indent=2))

    # Save report JSON
    os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
    out_json = os.path.join(ROOT, 'reports', 'mm_candidates_j36_2026-11-23.json')
    payload = {
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S'),
        'live_acd_p50_delay_s': live_delay_s,
        'blind_power_rth': blind_rth,
        'blind_power_gbx': blind_gbx,
        'phase1_rth': p1_results,
        'phase1_passers': passers,
        'globex_exploratory': gbx_results,
        'phase2_look': p2_look,
        'phase2_passers': p2_results,
        'overlap': overlap,
        'elapsed_s': round(time.time() - t0, 1),
    }
    with open(out_json, 'w') as f:
        json.dump(payload, f, indent=2)
    print(f'\nWrote {out_json} in {time.time() - t0:.1f}s')


if __name__ == '__main__':
    main()
