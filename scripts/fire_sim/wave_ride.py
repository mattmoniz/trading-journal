#!/usr/bin/env python3
"""J148: Wave Ride — One-time post-T1 trailing profit lock on same-direction B0 riders.

Prereg: docs/WAVE_RIDE_PREREG_20261127.md (including Amendment 1)
Family: wave_ride_20261127 (Register row 208)

Safety & Causality:
  - Sealed window 2025-05-17..2026-06-14 is NEVER read.
  - Dates >= 2026-11-27 are NEVER read.
  - Blind forward streams are masked via tournament.compute_blind_mask().
  - Tick parquets are loaded one session at a time (hr-028).
  - Read-only DB SELECTs only (except explicit --log-look).
  - Reuses TickSessionCache, flip_stale_engine.simulate_session,
    profit_capture.simulate_timed_profit_lock, profit_capture.compute_causal_adr20_map,
    tournament.vix1d_high_latest_by_session, and pass_race.race.
"""
import argparse
import datetime as dt
import json
import math
import os
import subprocess
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')) else MAIN_ROOT

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'lib')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import fills as FILLS  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import ovn_orderflow_full_review as OVN  # noqa: E402
import profit_capture as PC  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402
import pass_race as PR  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
FAMILY = 'wave_ride_20261127'
PREREG_PATH = 'docs/WAVE_RIDE_PREREG_20261127.md'

Q_GRID = (0.75, 1.00)
F_VARIANTS = (
    ('f50', 0.50, False),
    ('f75', 0.75, False),
    ('t1_floor', 0.75, True),
)
N_PLACEBO = 200
N_BOOT = 2000
SEED = 20261127
MIN_RISK_PTS = 10.0
ADR_FLOOR_MULT = 0.05

# Counted primary RTH cells: 4 (flag, q) x 3 (override) = 12 cells
COUNTED_CELLS = [
    f'RTH|{flag}|q={q:.2f}|{vname}'
    for flag in ('F2', 'F3')
    for q in Q_GRID
    for vname, _, _ in F_VARIANTS
]


def compute_session_anchor_maps(ctx_bars):
    """Build causal 18:00 ET Globex open and 09:30 ET RTH open per eff_session_date.

    Returns dict[eff_session_date] -> {
        'glx_open': float, 'glx_open_ts_ns': int,
        'rth_open': float, 'rth_open_ts_ns': int,
    }
    """
    b = ctx_bars.sort_values('ts', kind='mergesort').reset_index(drop=True)
    ts = pd.to_datetime(b['ts'])
    ts_ns = ts.values.astype('datetime64[ns]').astype(np.int64)
    opens = b['open'].values.astype(float)
    hm = (ts.dt.hour * 60 + ts.dt.minute).values

    # Assign eff_session_date: bars >= 18:00 ET belong to next trading/calendar session?
    # Better: use exact store.session_open_utc_us / session_close_utc_us per trading date,
    # or match 18:00 ET boundary via session_dates present in RTH bars.
    rth_mask = (hm >= 570) & (hm < 960)
    rth_dates = sorted(ts[rth_mask].dt.date.astype(str).unique().tolist())

    anchors = {}
    for d in rth_dates:
        open_us = store.session_open_utc_us(d)
        # Convert open_us (18:00 ET) to naive ET timestamp
        d_glx_naive = dt.datetime.fromtimestamp(open_us / 1e6, tz=FSE.ET).replace(tzinfo=None)
        glx_ns = int(pd.Timestamp(d_glx_naive).value)
        d_rth_naive = dt.datetime.fromisoformat(f'{d} 09:30:00')
        rth_ns = int(pd.Timestamp(d_rth_naive).value)
        d_end_naive = dt.datetime.fromisoformat(f'{d} 17:00:00')
        end_ns = int(pd.Timestamp(d_end_naive).value)

        i_glx = int(np.searchsorted(ts_ns, glx_ns, side='left'))
        i_rth = int(np.searchsorted(ts_ns, rth_ns, side='left'))
        glx_open = float(opens[i_glx]) if (i_glx < len(ts_ns) and ts_ns[i_glx] < end_ns) else float('nan')
        glx_ts = int(ts_ns[i_glx]) if (i_glx < len(ts_ns) and ts_ns[i_glx] < end_ns) else -1
        rth_open = float(opens[i_rth]) if (i_rth < len(ts_ns) and ts_ns[i_rth] < end_ns) else float('nan')
        rth_ts = int(ts_ns[i_rth]) if (i_rth < len(ts_ns) and ts_ns[i_rth] < end_ns) else -1
        anchors[d] = {
            'glx_open': glx_open,
            'glx_open_ts_ns': glx_ts,
            'rth_open': rth_open,
            'rth_open_ts_ns': rth_ts,
        }
    return anchors


def eval_wave_flag_at_time(bar_idx, anchors, adr_map, sorted_adr_dates, eff_d, t_ns, q, anchor_type='glx_open'):
    """Evaluate causal wave direction (+1, -1, or 0) at timestamp t_ns (cv-118).

    Uses ONLY bars with bar.ts <= floor(t_ns) - 1 min and strictly prior ADR20(t-1).
    """
    anc = anchors.get(str(eff_d))
    if anc is None:
        return 0, float('nan'), float('nan'), float('nan')
    open_px = anc[anchor_type]
    open_ts_ns = anc[f'{anchor_type}_ts_ns']
    if not (math.isfinite(open_px) and open_ts_ns >= 0):
        return 0, float('nan'), float('nan'), float('nan')

    cutoff_ns = FSE.floor_min_ns(t_ns) - FSE.NS_PER_MIN
    if open_ts_ns > cutoff_ns:
        return 0, float('nan'), float('nan'), float('nan')

    close_last = FSE.causal_bar_close(bar_idx, t_ns)
    if close_last is None or not math.isfinite(close_last):
        return 0, float('nan'), float('nan'), float('nan')

    adr20 = PC.adr20_for_session(adr_map, sorted_adr_dates, str(eff_d))
    if not math.isfinite(adr20) or adr20 <= 0.0:
        return 0, close_last, open_px, float('nan')

    move = close_last - open_px
    thresh = float(q) * float(adr20)
    if move >= thresh:
        return 1, close_last, open_px, adr20
    if move <= -thresh:
        return -1, close_last, open_px, adr20
    return 0, close_last, open_px, adr20


def compute_ex_ante_geometry(fires, adr_map, sorted_adr_dates):
    """Compute ex-ante risk_pts, t1_dist, adr20, and hr-044 floor eligibility."""
    n = len(fires)
    risk_pts = np.full(n, np.nan, dtype=float)
    t1_dist = np.full(n, np.nan, dtype=float)
    adr20_arr = np.full(n, np.nan, dtype=float)
    floor_ok = np.zeros(n, dtype=bool)

    e_lo = pd.to_numeric(fires['entry_zone_low'], errors='coerce').values
    e_hi = pd.to_numeric(fires['entry_zone_high'], errors='coerce').values
    p_det = pd.to_numeric(fires['price_at_detection'], errors='coerce').values
    stops = pd.to_numeric(fires['stop_level'], errors='coerce').values
    t1s = pd.to_numeric(fires['t1_level'], errors='coerce').values
    eff_ds = fires['eff_session_date'].astype(str).values
    exit_models = fires['sim_exit_model'].astype(str).values

    for i in range(n):
        if np.isfinite(e_lo[i]) and np.isfinite(e_hi[i]):
            ref = 0.5 * (e_lo[i] + e_hi[i])
        else:
            ref = p_det[i]
        a20 = PC.adr20_for_session(adr_map, sorted_adr_dates, eff_ds[i])
        adr20_arr[i] = a20
        if np.isfinite(ref) and np.isfinite(stops[i]):
            rk = abs(ref - stops[i])
            risk_pts[i] = rk
        else:
            rk = float('nan')
        if np.isfinite(ref) and np.isfinite(t1s[i]):
            td = abs(t1s[i] - ref)
            t1_dist[i] = td
        else:
            td = float('nan')
        if exit_models[i] == 'STOP_TARGET_EXPIRY' and np.isfinite(rk) and np.isfinite(td) and np.isfinite(a20):
            min_t1 = max(MIN_RISK_PTS, ADR_FLOOR_MULT * a20)
            if rk >= MIN_RISK_PTS and td >= min_t1:
                floor_ok[i] = True
    return risk_pts, t1_dist, adr20_arr, floor_ok


def run_parity_checks(data, records, tick_cache):
    """Verify 0 mismatches vs fire_sim_outcomes.parquet and unified_account B0."""
    fires = data['fires']
    all_days = data['all_days']
    bm = data['bm']
    scm = data['scm']

    p_out = SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
    fso = pd.read_parquet(p_out, columns=['id', 'dollars_LIVE'])
    m = fires[['id', 'dollars_LIVE']].merge(fso, on='id', how='inner', suffixes=('_f', '_p'))
    diff_fso = int((np.abs(m['dollars_LIVE_f'].fillna(0.0) - m['dollars_LIVE_p'].fillna(0.0)) > 1e-6).sum())

    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    sig_cls = [scm.get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]
    res_b0 = FSE.simulate_book_with_exits(
        fires, records, day_mask, day_reasons, bm, sig_cls,
        tick_cache, None, mode='BASELINE',
        use_offday=True, allow_demoted=False, exempt_frozen=True,
        dll=T.DAILY_LOSS_LIMIT_USD,
    )
    diff_b0_taken = int((fires['b0_taken'].values != res_b0['taken']).sum())
    b0_t_pnl = np.where(fires['b0_taken'].values, fires['y'].values, 0.0)
    diff_b0_pnl = int((np.abs(b0_t_pnl - res_b0['eff_pnl']) > 1e-6).sum())

    # Also verify simulate_timed_profit_lock BASELINE == orig_y on a sample or all B0 STOP_TARGET_EXPIRY
    diff_sim_base = 0
    for rec in records:
        if not fires['b0_taken'].values[rec['idx']]:
            continue
        if rec['exit_model'] != 'STOP_TARGET_EXPIRY':
            continue
        tsess = tick_cache.get_session(rec['session_date'])
        if tsess is None:
            continue
        band = FILLS.live_band(rec['delay_s'])
        r_sim = PC.simulate_timed_profit_lock(
            tsess['sec'], tsess['px'],
            rec['t_dec_s'], rec['t_close_orig'], rec['side'],
            rec['entry_lo'], rec['entry_hi'], rec['stop_level'], band,
            rth=rec['is_rth'], t1=rec['t1_level'], mode='BASELINE',
        )
        if abs(float(r_sim['dollars']) - rec['orig_y']) > 1e-6:
            diff_sim_base += 1

    print(
        f'PARITY: fire_sim_outcomes_diffs={diff_fso}, '
        f'unified_b0_taken_diffs={diff_b0_taken}, '
        f'unified_b0_pnl_diffs={diff_b0_pnl}, '
        f'tick_baseline_stop_target_diffs={diff_sim_base}'
    )
    if diff_fso or diff_b0_taken or diff_b0_pnl or diff_sim_base:
        raise RuntimeError('Parity check failed!')
    return {'diff_fso': diff_fso, 'diff_b0_taken': diff_b0_taken, 'diff_b0_pnl': diff_b0_pnl, 'diff_sim_base': diff_sim_base}


def build_wave_flags_table(fires, records, bar_idx, anchors, adr_map, sorted_adr_dates):
    """Attach causal F2/F3 wave flags (18:00 GLX open + 09:30 RTH open) and ex-ante geometry."""
    n = len(fires)
    risk_pts, t1_dist, adr20_arr, floor_ok = compute_ex_ante_geometry(fires, adr_map, sorted_adr_dates)
    vix_hi = (fires['vix1d_high_latest'].values == 1.0)

    cols = {
        'risk_pts': risk_pts,
        't1_dist': t1_dist,
        'adr20': adr20_arr,
        'hr044_floor_ok': floor_ok,
        'vix_hi': vix_hi,
    }
    for q in Q_GRID:
        qtag = f'q{int(round(q * 100))}'
        f2_same = np.zeros(n, dtype=bool)
        f2_opp = np.zeros(n, dtype=bool)
        f2_rth_same = np.zeros(n, dtype=bool)
        wdir_glx = np.zeros(n, dtype=int)
        for i, rec in enumerate(records):
            wd, _, _, _ = eval_wave_flag_at_time(
                bar_idx, anchors, adr_map, sorted_adr_dates,
                rec['eff_d'], rec['fired_ns'], q, anchor_type='glx_open',
            )
            wdir_glx[i] = wd
            if wd != 0:
                if wd == rec['side']:
                    f2_same[i] = True
                elif wd == -rec['side']:
                    f2_opp[i] = True
            if rec['is_rth']:
                wd_r, _, _, _ = eval_wave_flag_at_time(
                    bar_idx, anchors, adr_map, sorted_adr_dates,
                    rec['eff_d'], rec['fired_ns'], q, anchor_type='rth_open',
                )
                if wd_r != 0 and wd_r == rec['side']:
                    f2_rth_same[i] = True
        cols[f'wdir_{qtag}'] = wdir_glx
        cols[f'f2_{qtag}_same'] = f2_same
        cols[f'f2_{qtag}_opp'] = f2_opp
        cols[f'f3_{qtag}_same'] = f2_same & vix_hi
        cols[f'f3_{qtag}_opp'] = f2_opp & vix_hi
        cols[f'f2_rth0930_{qtag}_same'] = f2_rth_same
    return pd.DataFrame(cols, index=fires.index)


def print_pre_outcome_table(fires, flag_df):
    """Order step 1: print Flag + rider counts BEFORE outcomes."""
    b0_st = fires['b0_taken'].values & (fires['sim_exit_model'].astype(str).values == 'STOP_TARGET_EXPIRY')
    elig = b0_st & flag_df['hr044_floor_ok'].values
    is_rth = (fires['session'].astype(str).values == 'RTH')

    print('\n=== PRE-OUTCOME FLAG & RIDER TABLE (2026-07-09..2026-11-25, blind-masked) ===')
    print(f'B0 total taken={int(fires["b0_taken"].sum())}, B0 STOP_TARGET_EXPIRY={int(b0_st.sum())}, hr-044 floored={int(elig.sum())} '
          f'(RTH={int((elig & is_rth).sum())}, GLX={int((elig & ~is_rth).sum())})')
    print(f'{"Flag":<24} {"RawB0":>6} {"Floored":>7} {"RTH":>5} {"GLX":>5} {"FADE":>5} {"CONT":>5} {"Days":>5}')
    for label, col in [
        ('F2 GLX_1800 q=0.75', 'f2_q75_same'),
        ('F2 GLX_1800 q=1.00', 'f2_q100_same'),
        ('F3 GLX_1800 q=0.75', 'f3_q75_same'),
        ('F3 GLX_1800 q=1.00', 'f3_q100_same'),
        ('F2 RTH_0930 q=0.75', 'f2_rth0930_q75_same'),
        ('F2 RTH_0930 q=1.00', 'f2_rth0930_q100_same'),
        ('F2_OFF (q=0.75 False)', None),
    ]:
        if col is None:
            m_raw = b0_st & (~flag_df['f2_q75_same'].values)
            m_fl = elig & (~flag_df['f2_q75_same'].values)
        else:
            m_raw = b0_st & flag_df[col].values
            m_fl = elig & flag_df[col].values
        n_rth = int((m_fl & is_rth).sum())
        n_glx = int((m_fl & ~is_rth).sum())
        n_fade = int((m_fl & (fires['style_group'].values == 'FADE')).sum())
        n_cont = int((m_fl & (fires['style_group'].values == 'CONT')).sum())
        n_days = int(fires.loc[m_fl, 'eff_session_date'].nunique())
        print(f'{label:<24} {int(m_raw.sum()):>6} {int(m_fl.sum()):>7} {n_rth:>5} {n_glx:>5} {n_fade:>5} {n_cont:>5} {n_days:>5}')

    print('\n--- Per bet_class & flagged setups (RTH floored, F2 q=0.75) ---')
    m75_rth = elig & is_rth & flag_df['f2_q75_same'].values
    for bc, g in fires.loc[m75_rth].groupby('bet_class', sort=True):
        print(f'  bet_class {bc:<22}: N={len(g)}')
    for tag, pat in [
        ('STACK_VOL_BREAK_LIVE_* (own extendTarget)', 'STACK_VOL_BREAK_LIVE_'),
        ('MAJOR_PIVOT_* (J142)', 'MAJOR_PIVOT_'),
        ('RTH_FLUSH_* (0.37R target)', 'RTH_FLUSH_'),
    ]:
        cnt = int(fires.loc[m75_rth, 'setup_type'].astype(str).str.startswith(pat).sum())
        print(f'  flagged {tag:<42}: N={cnt}')


def log_explore_look():
    """Order step 3: Log ONE EXPLORE look for family wave_ride_20261127 BEFORE outcomes."""
    payload = {
        'family': FAMILY,
        'dataWindow': f'{WINDOW_START}..{WINDOW_END}',
        'kind': 'EXPLORE',
        'tests': len(COUNTED_CELLS),
        'label': f'J148 wave ride explore: 12 counted RTH cells ({", ".join(COUNTED_CELLS)})',
        'script': 'scripts/fire_sim/wave_ride.py',
        'prereg': PREREG_PATH,
        'ref': f'j148_wave_ride_explore_{WINDOW_START}_{WINDOW_END}',
        'notes': {'counted_cells': COUNTED_CELLS, 'controls': ['FLAG_OFF', 'RAND_PLACEBO_200', 'COUNTER_DIR_200', 'RTH_0930_DESC', 'GLX_DESC', 'B0_COMBINED_REPLAY']},
    }
    r = subprocess.run(
        ['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'log_look failed: {r.stderr or r.stdout}')
    out = json.loads(r.stdout.strip().splitlines()[-1])
    print(f'LOGGED EXPLORE LOOK: id={out.get("id")}, tests={len(COUNTED_CELLS)}, family={FAMILY}')
    return out


def verify_explore_look_logged():
    """Guard: refuse to compute outcomes unless the 12-test EXPLORE look is in research_looks."""
    js = (
        "import { query } from './server/db.js';"
        f"const r = await query(\"SELECT id, tests FROM research_looks WHERE family=$1 AND tests >= {len(COUNTED_CELLS)} ORDER BY id DESC LIMIT 1\", ['{FAMILY}']);"
        "console.log(JSON.stringify(r.rows)); process.exit(0);"
    )
    res = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, cwd=ROOT, check=True)
    rows = json.loads(res.stdout.strip().splitlines()[-1])
    if not rows:
        raise RuntimeError(f'Missing {len(COUNTED_CELLS)}-test EXPLORE look in research_looks for {FAMILY}. Run --log-look first!')
    return rows[0]['id']


def simulate_all_eligible_variants(fires, records, flag_df, tick_cache):
    """Simulate BASELINE and the 3 post-T1 lock variants for all B0 hr-044-eligible STOP_TARGET_EXPIRY fires."""
    elig_mask = (
        fires['b0_taken'].values
        & (fires['sim_exit_model'].astype(str).values == 'STOP_TARGET_EXPIRY')
        & flag_df['hr044_floor_ok'].values
    )
    elig_idxs = np.flatnonzero(elig_mask)

    base_rows = {}
    var_rows = {v[0]: {} for v in F_VARIANTS}
    entry_diffs = 0

    for idx in elig_idxs:
        rec = records[idx]
        tsess = tick_cache.get_session(rec['session_date'])
        if tsess is None:
            continue
        band = FILLS.live_band(rec['delay_s'])
        open_us = tsess['open_us']

        rb = PC.simulate_timed_profit_lock(
            tsess['sec'], tsess['px'],
            rec['t_dec_s'], rec['t_close_orig'], rec['side'],
            rec['entry_lo'], rec['entry_hi'], rec['stop_level'], band,
            rth=rec['is_rth'], t1=rec['t1_level'], mode='BASELINE',
        )
        t1_hit_base = (rb['outcome'] == 'TARGET_HIT')
        bars_to_t1 = int(math.ceil(max(1e-9, float(rb['t_exit']) - float(rb['t_entry'])) / 60.0)) if t1_hit_base else -1
        base_rows[idx] = {
            'dollars': float(rb['dollars']),
            'outcome': str(rb['outcome']),
            'entry': float(rb['entry']),
            't_entry': float(rb['t_entry']),
            't_exit': float(rb['t_exit']),
            't1_hit': t1_hit_base,
            'bars_to_t1': bars_to_t1,
        }

        for vname, lock_frac, t1_floor in F_VARIANTS:
            rv = PC.simulate_timed_profit_lock(
                tsess['sec'], tsess['px'],
                rec['t_dec_s'], rec['t_close_orig'], rec['side'],
                rec['entry_lo'], rec['entry_hi'], rec['stop_level'], band,
                rth=rec['is_rth'], t1=rec['t1_level'], mode='TRAIL_LOCK',
                lock_frac=lock_frac, post_t1_override=True, t1_floor=t1_floor,
            )
            if rb['filled'] and rv['filled']:
                if abs(float(rb['entry']) - float(rv['entry'])) > 1e-9 or abs(float(rb['t_entry']) - float(rv['t_entry'])) > 1e-9:
                    entry_diffs += 1
            t_ex_s = float(rv['t_exit'])
            et_ex_ns = FSE.sec_to_et_ns(open_us, t_ex_s) if rv['filled'] else rec['et_exit_ns']
            mod = abs(float(rv['dollars']) - rec['orig_y']) > 1e-9 or (rv['filled'] and abs(t_ex_s - rec['t_exit_s']) > 1e-6)
            var_rows[vname][idx] = {
                'dollars': float(rv['dollars']),
                'delta': float(rv['dollars']) - float(rb['dollars']),
                'outcome': str(rv['outcome']),
                't1_reached': bool(rv.get('t1_reached', False)),
                'et_exit_ns': et_ex_ns,
                'modified': mod,
            }

    if entry_diffs != 0:
        raise RuntimeError(f'Entry parity violation: {entry_diffs} entry diffs!')
    print(f'ENTRY PARITY ASSERTION: 0 direct entry diffs across {len(elig_idxs)} x {len(F_VARIANTS)} sims.')
    return elig_idxs, base_rows, var_rows


def summarize_cell(idxs, dates, deltas, base_rows, var_map):
    """Compute day-blocked stats, jackknife, H1/H2, and N_acted for a subset of fire indices."""
    if len(idxs) == 0:
        return {'n': 0, 'n_acted': 0, 'total_delta': 0.0}
    d_arr = [dates[i] for i in idxs]
    v_arr = np.array([deltas[i] for i in idxs], dtype=float)
    acted = np.array([1 if var_map[i]['t1_reached'] else 0 for i in idxs], dtype=int)
    n_acted = int(acted.sum())
    stats = PC.day_blocked_stats(d_arr, v_arr, n_boot=N_BOOT, seed=SEED)

    # Jackknife: remove best trade & best day
    best_tr_i = int(np.argmax(v_arr))
    jk_no_best_trade = round(float(v_arr.sum() - v_arr[best_tr_i]), 2)
    day_s = pd.Series(v_arr).groupby(pd.Series(d_arr)).sum()
    jk_no_best_day = round(float(v_arr.sum() - day_s.max()), 2) if len(day_s) > 0 else 0.0

    # H1 / H2
    d_s = pd.Series(d_arr)
    h1_m = (d_s <= H1_END).values
    h2_m = (d_s >= H2_START).values
    h1_sum = round(float(v_arr[h1_m].sum()), 2)
    h2_sum = round(float(v_arr[h2_m].sum()), 2)
    h1_n = int(h1_m.sum())
    h2_n = int(h2_m.sum())

    # Acted-only stats
    acted_v = v_arr[acted == 1]
    acted_mean = round(float(acted_v.mean()), 2) if len(acted_v) > 0 else 0.0
    beat_t1_pct = round(100.0 * float((acted_v > 0).mean()), 1) if len(acted_v) > 0 else 0.0

    stats.update({
        'n_acted': n_acted,
        'acted_mean_delta': acted_mean,
        'acted_beat_t1_pct': beat_t1_pct,
        'jk_no_best_trade': jk_no_best_trade,
        'jk_no_best_day': jk_no_best_day,
        'h1_n': h1_n,
        'h1_total': h1_sum,
        'h2_n': h2_n,
        'h2_total': h2_sum,
    })
    return stats


def run_placebo_distributions(pool_idxs, n_draw, deltas, rng):
    """200-draw matched-count random placebo on pool_idxs."""
    if len(pool_idxs) < n_draw or n_draw == 0:
        return {'n_draws': 0, 'median': 0.0, 'p10': 0.0, 'p90': 0.0, 'p_val_vs_placebo': 1.0, 'obs_pct': 0.0}
    pool = np.asarray(pool_idxs, dtype=int)
    vals = np.array([deltas[i] for i in pool], dtype=float)
    draws = np.empty(N_PLACEBO, dtype=float)
    for b in range(N_PLACEBO):
        sel = rng.choice(len(pool), size=n_draw, replace=False)
        draws[b] = float(vals[sel].sum())
    return draws


def run_combined_b0_replay(fires, records, flag_df, var_rows, tick_cache, data):
    """Order step 4: Combined B0 replay via flip_stale_engine.simulate_session (as-is + live-like)."""
    all_days = data['all_days']
    bm = data['bm']
    scm = data['scm']
    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    sig_cls = [scm.get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]
    eff_dates = fires['eff_session_date'].astype(str).values
    is_rth = (fires['session'].astype(str).values == 'RTH')

    # Ordered list of unique session dates for pass_race
    cal_days = sorted(fires['eff_session_date'].astype(str).unique().tolist())

    def _eval_book(override_exits, no_opp_stacking, max_concurrent):
        res = FSE.simulate_book_with_exits(
            fires, records, day_mask, day_reasons, bm, sig_cls,
            tick_cache, None, mode='BASELINE',
            use_offday=True, allow_demoted=False, exempt_frozen=True,
            dll=T.DAILY_LOSS_LIMIT_USD,
            no_opp_stacking=no_opp_stacking,
            max_concurrent=max_concurrent,
            override_exits=override_exits,
        )
        pnl = res['eff_pnl']
        tk = res['taken']
        rs = res['reasons']
        day_df = pd.DataFrame({'d': eff_dates, 'pnl': pnl}).groupby('d', sort=True)['pnl'].sum().reindex(cal_days, fill_value=0.0)
        day_arr = day_df.values.astype(float)
        eq = np.cumsum(day_arr)
        peak = np.maximum(0.0, np.maximum.accumulate(eq))
        max_dd = float((eq - peak).min()) if len(eq) else 0.0
        pr = PR.race(day_arr, n_paths=5000, horizon_days=250, block_days=5,
                     floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED)
        return {
            'total_pnl': round(float(pnl.sum()), 2),
            'n_taken': int(tk.sum()),
            'max_dd': round(max_dd, 2),
            'max_same_dir': int(res['stats']['max_same_dir']),
            'max_total_open': int(res['stats']['max_total_open']),
            'dll_blocks': int((rs == 'DLL_1K').sum()),
            'offday_blocks': int((rs == 'OFF_FOR_DAY').sum()),
            'daybench_blocks': int((rs == 'DAY_BENCHED').sum()),
            'busy_opp_blocks': int((rs == 'BUSY_OPPOSITE').sum()),
            'max_conc_blocks': int((rs == 'MAX_CONCURRENT_10').sum()),
            'pass_race_p_pass': round(float(pr['p_pass']), 4),
            'pass_race_p_bust': round(float(pr['p_bust']), 4),
            'day_arr': day_arr,
            'taken_mask': tk,
        }

    replay_out = {}
    for cfg_name, no_opp, max_c in [('b0_asis', False, None), ('b0_livelike', True, 10)]:
        base_r = _eval_book(None, no_opp, max_c)
        cfg_res = {'baseline': {k: v for k, v in base_r.items() if k not in ('day_arr', 'taken_mask')}, 'arms': {}}
        for flag_name, flag_col in [('F2_q75', 'f2_q75_same'), ('F2_q100', 'f2_q100_same'), ('F3_q75', 'f3_q75_same')]:
            for vname, _, _ in F_VARIANTS:
                ov = {}
                vmap = var_rows[vname]
                fmask = flag_df[flag_col].values & is_rth
                for idx, vr in vmap.items():
                    if fmask[idx] and vr['modified']:
                        ov[idx] = (vr['dollars'], vr['et_exit_ns'], vr['et_exit_ns'], True)
                ar = _eval_book(ov, no_opp, max_c)
                diff_arr = ar['day_arr'] - base_r['day_arr']
                ci_day = PC.day_blocked_stats(cal_days, diff_arr, n_boot=N_BOOT, seed=SEED)
                cfg_res['arms'][f'{flag_name}|{vname}'] = {
                    **{k: v for k, v in ar.items() if k not in ('day_arr', 'taken_mask')},
                    'delta_pnl': round(ar['total_pnl'] - base_r['total_pnl'], 2),
                    'delta_dd': round(ar['max_dd'] - base_r['max_dd'], 2),
                    'ci80_day_delta': ci_day['ci80_day'],
                    'p_two_day_delta': ci_day['p_two'],
                    'taken_changed': int((ar['taken_mask'] != base_r['taken_mask']).sum()),
                }
        replay_out[cfg_name] = cfg_res
    return replay_out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--parity', action='store_true')
    parser.add_argument('--pre-outcome', action='store_true')
    parser.add_argument('--log-look', action='store_true')
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()

    print('Loading fire_sim context (2026-07-09..2026-11-25, blind-masked)...')
    data = PC.load_all_context(window_end=WINDOW_END)
    fires = data['fires']
    PC.assert_non_sealed_and_pre_forward(fires['eff_session_date'], label='wave_ride_fires')

    tick_cache = FSE.TickSessionCache()
    records = FSE.prepare_fire_records(fires, tick_cache)
    bar_idx = FSE.build_bar_index(data['ctx']['bars'])
    anchors = compute_session_anchor_maps(data['ctx']['bars'])
    flag_df = build_wave_flags_table(fires, records, bar_idx, anchors, data['adr_map'], data['sorted_adr_dates'])

    if args.parity or args.pre_outcome or args.run:
        run_parity_checks(data, records, tick_cache)

    if args.pre_outcome or args.run:
        print_pre_outcome_table(fires, flag_df)

    if args.log_look:
        log_explore_look()

    if not args.run:
        return

    look_id = verify_explore_look_logged()
    print(f'\nVerified EXPLORE look id={look_id} for {FAMILY}. Running outcome simulations...')

    elig_idxs, base_rows, var_rows = simulate_all_eligible_variants(fires, records, flag_df, tick_cache)
    dates = fires['eff_session_date'].astype(str).values
    is_rth = (fires['session'].astype(str).values == 'RTH')
    style_g = fires['style_group'].astype(str).values
    bet_c = fires['bet_class'].astype(str).values
    setup_t = fires['setup_type'].astype(str).values

    rng = np.random.default_rng(SEED)
    results = {'look_id': look_id, 'counted_rth': [], 'controls': {}, 'placebos': {}, 'splits': {}, 'glx_desc': [], 'rth_0930_desc': []}

    # 1. Counted 12 RTH cells + Holm correction
    raw_pvals = []
    for flag_name, fcol_prefix in [('F2', 'f2'), ('F3', 'f3')]:
        for q in Q_GRID:
            qtag = f'q{int(round(q * 100))}'
            fcol = f'{fcol_prefix}_{qtag}_same'
            sel_idxs = [i for i in elig_idxs if is_rth[i] and flag_df[fcol].values[i] and i in base_rows]
            for vname, _, _ in F_VARIANTS:
                deltas = {i: var_rows[vname][i]['delta'] for i in elig_idxs if i in var_rows[vname]}
                st = summarize_cell(sel_idxs, dates, deltas, base_rows, var_rows[vname])
                cell_id = f'RTH|{flag_name}|q={q:.2f}|{vname}'
                st['cell'] = cell_id
                results['counted_rth'].append(st)
                raw_pvals.append(st['p_two'])

    holm_p = PC.holm_adjust(raw_pvals)
    for c, hp in zip(results['counted_rth'], holm_p):
        c['p_holm'] = hp

    # 2. Controls: FLAG_OFF (F2 q=0.75 False, RTH), Random placebo (200), Counter-direction placebo
    rth_elig = [i for i in elig_idxs if is_rth[i] and i in base_rows]
    rth_f2_off = [i for i in rth_elig if not flag_df['f2_q75_same'].values[i]]
    rth_f2_on75 = [i for i in rth_elig if flag_df['f2_q75_same'].values[i]]
    rth_f2_opp75 = [i for i in rth_elig if flag_df['f2_q75_opp'].values[i]]
    rth_f2_on100 = [i for i in rth_elig if flag_df['f2_q100_same'].values[i]]

    for vname, _, _ in F_VARIANTS:
        deltas = {i: var_rows[vname][i]['delta'] for i in elig_idxs if i in var_rows[vname]}
        st_off = summarize_cell(rth_f2_off, dates, deltas, base_rows, var_rows[vname])
        st_opp = summarize_cell(rth_f2_opp75, dates, deltas, base_rows, var_rows[vname])
        draws_rand75 = run_placebo_distributions(rth_elig, len(rth_f2_on75), deltas, rng)
        obs75 = float(sum(deltas[i] for i in rth_f2_on75))
        p_rand75 = float((1 + (draws_rand75 >= obs75).sum()) / (N_PLACEBO + 1)) if isinstance(draws_rand75, np.ndarray) else 1.0
        pct_rand75 = round(100.0 * float((draws_rand75 <= obs75).mean()), 1) if isinstance(draws_rand75, np.ndarray) else 0.0

        draws_opp_pool = run_placebo_distributions(rth_f2_opp75, min(len(rth_f2_on75), len(rth_f2_opp75)), deltas, rng)
        results['controls'][vname] = {
            'flag_off_rth': st_off,
            'counter_dir_q75_rth': st_opp,
            'rand_placebo_q75': {
                'obs_total': round(obs75, 2),
                'med': round(float(np.median(draws_rand75)), 2),
                'p10': round(float(np.percentile(draws_rand75, 10)), 2),
                'p90': round(float(np.percentile(draws_rand75, 90)), 2),
                'obs_pct': pct_rand75,
                'p_one': round(p_rand75, 4),
            },
        }

    # 3. Descriptive: RTH 09:30-anchor & GLX (N < 20)
    for q in Q_GRID:
        qtag = f'q{int(round(q * 100))}'
        sel_0930 = [i for i in elig_idxs if is_rth[i] and flag_df[f'f2_rth0930_{qtag}_same'].values[i] and i in base_rows]
        sel_glx = [i for i in elig_idxs if (not is_rth[i]) and flag_df[f'f2_{qtag}_same'].values[i] and i in base_rows]
        for vname, _, _ in F_VARIANTS:
            deltas = {i: var_rows[vname][i]['delta'] for i in elig_idxs if i in var_rows[vname]}
            st_0930 = summarize_cell(sel_0930, dates, deltas, base_rows, var_rows[vname])
            st_0930['cell'] = f'RTH_0930|F2|q={q:.2f}|{vname}'
            results['rth_0930_desc'].append(st_0930)
            st_glx = summarize_cell(sel_glx, dates, deltas, base_rows, var_rows[vname])
            st_glx['cell'] = f'GLX|F2|q={q:.2f}|{vname}'
            results['glx_desc'].append(st_glx)

    # 4. Splits on RTH F2 q=0.75 (f50, f75, t1_floor): style_group, bet_class, bars_to_T1 <= 4 vs > 4, flagged setups
    for vname in ('f50', 'f75', 't1_floor'):
        deltas = {i: var_rows[vname][i]['delta'] for i in elig_idxs if i in var_rows[vname]}
        sp = {}
        for grp in ('FADE', 'CONT'):
            sub = [i for i in rth_f2_on75 if style_g[i] == grp]
            sp[f'style_{grp}'] = summarize_cell(sub, dates, deltas, base_rows, var_rows[vname])
        for bc in sorted(set(bet_c[rth_f2_on75])):
            sub = [i for i in rth_f2_on75 if bet_c[i] == bc]
            sp[f'bet_class_{bc}'] = summarize_cell(sub, dates, deltas, base_rows, var_rows[vname])
        sub_fast = [i for i in rth_f2_on75 if base_rows[i]['t1_hit'] and 0 <= base_rows[i]['bars_to_t1'] <= 4]
        sub_slow = [i for i in rth_f2_on75 if base_rows[i]['t1_hit'] and base_rows[i]['bars_to_t1'] > 4]
        sp['bars_to_T1_le4'] = summarize_cell(sub_fast, dates, deltas, base_rows, var_rows[vname])
        sp['bars_to_T1_gt4'] = summarize_cell(sub_slow, dates, deltas, base_rows, var_rows[vname])
        for tag, pat in [('STACK_VOL_BREAK_LIVE', 'STACK_VOL_BREAK_LIVE_'), ('MAJOR_PIVOT', 'MAJOR_PIVOT_'), ('RTH_FLUSH', 'RTH_FLUSH_')]:
            sub = [i for i in rth_f2_on75 if setup_t[i].startswith(pat)]
            sp[f'flagged_{tag}'] = summarize_cell(sub, dates, deltas, base_rows, var_rows[vname])
        results['splits'][vname] = sp

    # 5. Combined B0 replay
    print('\nRunning combined B0 replay (as-is and live-like no_opp_stacking + cap=10)...')
    results['combined_replay'] = run_combined_b0_replay(fires, records, flag_df, var_rows, tick_cache, data)

    out_path = os.path.join(DATA_ROOT, 'reports', 'wave_ride_2026-11-27.json')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w') as fh:
        json.dump(results, fh, indent=2, default=str)
    print(f'\nWrote full results to {out_path}')

    # Print concise tables
    print('\n=== COUNTED RTH CELLS (12 cells, Holm alpha=0.10) ===')
    print(f'{"Cell":<26} {"N":>4} {"Act":>4} {"Tot$":>9} {"$/tr":>7} {"CI80_tr":>18} {"p_two":>7} {"p_holm":>7} {"H1$":>8} {"H2$":>8} {"JK_tr":>8} {"JK_d":>8}')
    for c in results['counted_rth']:
        print(f'{c["cell"]:<26} {c["n_trades"]:>4} {c["n_acted"]:>4} {c["total"]:>9.2f} {c["mean_per_trade"]:>7.2f} '
              f'{str(c["ci80_trade"]):>18} {c["p_two"]:>7.4f} {c["p_holm"]:>7.4f} '
              f'{c["h1_total"]:>8.2f} {c["h2_total"]:>8.2f} {c["jk_no_best_trade"]:>8.2f} {c["jk_no_best_day"]:>8.2f}')

    print('\n=== CONTROLS (RTH) ===')
    for vname, cv in results['controls'].items():
        fo = cv['flag_off_rth']
        cd = cv['counter_dir_q75_rth']
        rp = cv['rand_placebo_q75']
        print(f'{vname:<10} | FLAG_OFF: N={fo["n_trades"]} act={fo["n_acted"]} tot={fo["total"]:+.2f} ($/tr={fo["mean_per_trade"]:+.2f}) '
              f'| COUNTER_DIR: N={cd["n_trades"]} act={cd["n_acted"]} tot={cd["total"]:+.2f} ($/tr={cd["mean_per_trade"]:+.2f}) '
              f'| RAND200: obs={rp["obs_total"]:+.2f} med={rp["med"]:+.2f} [{rp["p10"]:+.2f},{rp["p90"]:+.2f}] pct={rp["obs_pct"]}%')

    print('\n=== COMBINED B0 REPLAY ===')
    for cfg_name, cr in results['combined_replay'].items():
        b = cr['baseline']
        print(f'[{cfg_name}] BASE: pnl={b["total_pnl"]:+.2f} n={b["n_taken"]} dd={b["max_dd"]:.2f} '
              f'max_same={b["max_same_dir"]} max_open={b["max_total_open"]} p_pass={b["pass_race_p_pass"]:.3f} '
              f'(DLL={b["dll_blocks"]} OFF={b["offday_blocks"]} BENCH={b["daybench_blocks"]} OPP={b["busy_opp_blocks"]} CAP10={b["max_conc_blocks"]})')
        for arm_k, ar in cr['arms'].items():
            print(f'  {arm_k:<20}: pnl={ar["total_pnl"]:+.2f} (d={ar["delta_pnl"]:+.2f}) dd={ar["max_dd"]:.2f} '
                  f'CI80_d={ar["ci80_day_delta"]} p={ar["p_two_day_delta"]:.4f} p_pass={ar["pass_race_p_pass"]:.3f} '
                  f'chg={ar["taken_changed"]} max_same={ar["max_same_dir"]}')


if __name__ == '__main__':
    main()
