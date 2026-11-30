"""Offline day-level come-and-go switch replay on fire_sim history (explore only).

Prereg: docs/ENGINE_B_DAY_SWITCH_PREREG_20261125.md
Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/switch_day_replay.py
"""
import json
import math
import os
import re
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))

import intraday_brakes as ib
import leaderboard as LB

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-23'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
Z80 = 1.2815515655446004
S2_K_SCALE = 0.75
S2_CAP_AT_S1 = True

HYSTERESIS_GRID = [
    ('DAY_HYS_W5_C5_U5', 5, 5, 5),
    ('DAY_HYS_W5_C5_U7', 5, 5, 7),
    ('DAY_HYS_W5_C5_U10', 5, 5, 10),
    ('DAY_HYS_W7_C5_U5', 7, 5, 5),
    ('DAY_HYS_W7_C5_U7', 7, 5, 7),
    ('DAY_HYS_W7_C5_U10', 7, 5, 10),
]


def resolve_data_path(rel_path):
    """Return path in ROOT if present, else fallback to MAIN_ROOT (for gitignored scratch/ in worktrees)."""
    p1 = os.path.join(ROOT, rel_path)
    if os.path.exists(p1):
        return p1
    p2 = os.path.join(MAIN_ROOT, rel_path)
    if os.path.exists(p2):
        return p2
    return p1


def load_level_formation_and_lock_keys(setup_types):
    """Query server/config/setupTypes.js + setupDefinitions.js once for formation & levelLockKey."""
    uniq = sorted({str(s) for s in setup_types if pd.notna(s)})
    if not uniq:
        return {}
    js = (
        "import { classifyLevelFormation } from './server/config/setupTypes.js';"
        "import { stripToBaseLevel } from './server/config/setupDefinitions.js';"
        "const ts = JSON.parse(process.argv[1]);"
        "function levelKey(t) {"
        "  if (t.includes('_FADE_') || t.endsWith('_OVERNIGHT')) return stripToBaseLevel(t);"
        "  if (/^VWAP_MAGNET_(LONG|SHORT)$/.test(t)) return 'RTH_VWAP';"
        "  if (/^GLOBEX_VWAP_MAGNET_(LONG|SHORT)$/.test(t)) return 'GLOBEX_VWAP';"
        "  return null;"
        "}"
        "console.log(JSON.stringify(Object.fromEntries(ts.map(t => [t, { formation: classifyLevelFormation(t), level_key: levelKey(t) }]))));"
    )
    r = subprocess.run(
        ['node', '--input-type=module', '-e', js, json.dumps(uniq)],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'Failed to load setupTypes/setupDefinitions: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def prepare_fires(sim_path=None, fires_path=None):
    """Load clean simulable fires in 2026-07-09..2026-11-23 with causal timestamps and revised units."""
    sp = sim_path or resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
    fp = fires_path or resolve_data_path('scratch/fire_sim/fires.parquet')
    d = LB.load_clean_sim_data(sp, fires_path=fp)['simulable_df'].copy()
    d['eff_session_date'] = [
        ib.effective_session_date(fa, fallback=sd)
        for fa, sd in zip(d['fired_at'], d['session_date'])
    ]
    d = d[(d['eff_session_date'].astype(str) >= WINDOW_START) & (d['eff_session_date'].astype(str) <= WINDOW_END)].copy()
    d['fired_ts'] = pd.to_datetime(d['fired_at'], format='mixed')
    sd_dt = pd.to_datetime(d['eff_session_date'].astype(str))
    d['y'] = d['dollars_LIVE'].astype(float).fillna(0.0)
    filled = d['filled_LIVE'].fillna(False).astype(bool)
    t_exit = pd.to_numeric(d['t_exit_LIVE'], errors='coerce')
    exit_abs = sd_dt - pd.Timedelta(hours=6) + pd.to_timedelta(t_exit.fillna(0.0), unit='s')
    d['exit_abs'] = np.where(filled & t_exit.notna(), exit_abs, d['fired_ts'])
    d['exit_abs'] = pd.to_datetime(d['exit_abs'])
    d['sess'] = np.where(d['session'].astype(str) == 'RTH', 'RTH', 'GLX')

    # Revised switching family: mm_family for MARKET_MECHANICS, kind|bet_class for LEVEL/STRUCTURE
    is_mm = (d['kind'].astype(str) == 'MARKET_MECHANICS') & d['mm_family'].notna() & (d['mm_family'].astype(str) != '')
    d['switching_family'] = np.where(
        is_mm,
        d['mm_family'].astype(str),
        d['kind'].astype(str) + '|' + d['bet_class'].fillna('UNKNOWN').astype(str),
    )
    d['unit'] = d['switching_family'] + '|' + d['sess']

    meta_map = load_level_formation_and_lock_keys(d['setup_type'].unique())
    d['formation'] = d['setup_type'].astype(str).map(lambda s: (meta_map.get(s) or {}).get('formation', 'OTHER'))
    d['level_lock_key'] = d['setup_type'].astype(str).map(lambda s: (meta_map.get(s) or {}).get('level_key'))
    return d.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)


def decision_time_for_session(eff_session_date, sess):
    """Pre-open decision timestamp: 09:25 ET for RTH, 17:55 ET prior calendar day for GLX."""
    sd = pd.Timestamp(eff_session_date)
    if sess == 'RTH':
        return sd + pd.Timedelta(hours=9, minutes=25)
    return sd - pd.Timedelta(hours=6, minutes=5)


def causal_scaled_floor(hist_counts, window_len, k_scale=S2_K_SCALE, cap_val=None):
    """Compute causal rate-scaled fire floor from trailing up-to-60 prior active days (J95 S2)."""
    tail60 = hist_counts[-60:]
    if not tail60:
        return window_len
    if len(tail60) >= window_len:
        roll_sums = [sum(tail60[j:j + window_len]) for j in range(len(tail60) - window_len + 1)]
        med = float(np.median(roll_sums))
    else:
        med = float(window_len) * float(np.median(tail60))
    fl = max(window_len, int(round(k_scale * med)))
    if cap_val is not None:
        fl = min(cap_val, fl)
    return fl


def simulate_day_switch(
    unit_df,
    w_down=5,
    c_min=5,
    w_up=7,
    all_trading_days=None,
    rate_scaled=False,
    k_scale=S2_K_SCALE,
    cap_at_s1=S2_CAP_AT_S1,
    no_earnback_days=None,
):
    """Run strictly causal day-level hysteresis on a single (unit, sess) DataFrame.
    no_earnback_days (default None = unchanged): eff dates on which a bench is LOCKED (no earn-back for the rest of the run);
    the 's2_no_earnback_lowrate' tournament challenger passes the dates the unit was a causal low-rate unit
    (docs/S2_NO_EARNBACK_LOWRATE_PREREG_20261130.md).

    Only prior active days d_prev < d whose fires have exit_abs < decision_time(d, sess)
    enter the trailing window. When rate_scaled=True (J95 S2), floors scale causally to the
    trailing-60-day median rolling fire rate (capped at S1 15/20 when cap_at_s1=True).
    Returns (day_df, fire_on_mask) where day_df has one row per
    active day: [eff_session_date, day_pnl, n_fires, on, switched_pnl].
    """
    if len(unit_df) == 0:
        return pd.DataFrame(columns=['eff_session_date', 'day_pnl', 'n_fires', 'on', 'switched_pnl']), np.zeros(0, dtype=bool)

    sess = str(unit_df['sess'].iloc[0])
    active_days = sorted(unit_df['eff_session_date'].astype(str).unique())
    if all_trading_days is None:
        all_days = active_days
    else:
        all_days = sorted(set(all_trading_days) | set(active_days))
    di = {d: i for i, d in enumerate(all_days)}

    # Pre-extract per-day fire arrays for fast causal exit_abs < dec_t filtering
    day_fires = {}
    for d, g in unit_df.groupby(unit_df['eff_session_date'].astype(str), sort=True):
        day_fires[d] = (g['exit_abs'].values, g['y'].values.astype(float))

    on = True
    bench_day = None
    bench_active_len = 0
    bench_locked = False
    day_rows = []
    day_on_map = {}

    for d in active_days:
        dec_t = decision_time_for_session(d, sess).to_datetime64()
        # Build causal history of prior active days strictly resolved before dec_t
        hist = []
        for d_prev in active_days:
            if d_prev >= d:
                break
            ex_arr, y_arr = day_fires[d_prev]
            resolved_mask = ex_arr < dec_t
            n_res = int(resolved_mask.sum())
            if n_res > 0:
                hist.append((d_prev, float(y_arr[resolved_mask].sum()), n_res))

        if rate_scaled:
            hist_counts = [x[2] for x in hist]
            floor_down = causal_scaled_floor(hist_counts, w_down, k_scale, cap_val=15 if cap_at_s1 else None)
            floor_up = causal_scaled_floor(hist_counts, w_up, k_scale, cap_val=20 if cap_at_s1 else None)
        else:
            floor_down = 15
            floor_up = 20

        if on:
            if len(hist) >= w_down:
                tail = hist[-w_down:]
                tot_fires = sum(x[2] for x in tail)
                pnls = np.array([x[1] for x in tail], dtype=float)
                cond_a = False
                if tot_fires >= floor_down and pnls.sum() < 0:
                    losing_frac = float((pnls < 0).mean())
                    sd_w = float(pnls.std(ddof=1)) if len(pnls) > 1 else 0.0
                    ci80_ub = float(pnls.mean() + Z80 * sd_w / math.sqrt(len(pnls)))
                    cond_a = (losing_frac >= 0.70) or (ci80_ub < 0)

                cond_b = False
                if len(hist) >= 3 and hist[-1][1] < 0 and hist[-2][1] < 0 and hist[-3][1] < 0:
                    cum3_loss = -(hist[-1][1] + hist[-2][1] + hist[-3][1])
                    prior_losses = [-x[1] for x in hist[-60:] if x[1] < 0]
                    if len(prior_losses) >= 5:
                        med_loss = float(np.median(prior_losses))
                        cond_b = cum3_loss > med_loss

                if cond_a or cond_b:
                    on = False
                    bench_day = d
                    bench_active_len = len(hist)
                    bench_locked = bool(no_earnback_days is not None and d in no_earnback_days)
        elif bench_locked:
            pass
        else:
            trading_days_since = di[d] - di[bench_day]
            active_days_since = len(hist) - bench_active_len
            if trading_days_since >= c_min and active_days_since >= 3 and len(hist) >= w_up:
                tail = hist[-w_up:]
                tot_fires = sum(x[2] for x in tail)
                pnls = np.array([x[1] for x in tail], dtype=float)
                half = w_up // 2
                sd_w = float(pnls.std(ddof=1)) if len(pnls) > 1 else 0.0
                ci80_lb = float(pnls.mean() - Z80 * sd_w / math.sqrt(len(pnls)))
                if (
                    tot_fires >= floor_up
                    and pnls.mean() > 0
                    and ci80_lb > 0
                    and pnls[:half].sum() > 0
                    and pnls[half:].sum() > 0
                ):
                    on = True

        day_on_map[d] = on
        _, y_cur = day_fires[d]
        d_pnl = float(y_cur.sum())
        day_rows.append({
            'eff_session_date': d,
            'day_pnl': d_pnl,
            'n_fires': len(y_cur),
            'on': on,
            'switched_pnl': d_pnl if on else 0.0,
        })

    day_df = pd.DataFrame(day_rows)
    fire_on_mask = unit_df['eff_session_date'].astype(str).map(day_on_map).values.astype(bool)
    return day_df, fire_on_mask


def day_placebo_pct(day_pnls, day_on, n_draws=1000, seed=20261125):
    """Markov run-length-matched random day-bench placebo percentile (1,000 draws)."""
    day_pnls = np.asarray(day_pnls, dtype=float)
    day_on = np.asarray(day_on, dtype=bool)
    share = float(day_on.mean()) if len(day_on) else 0.0
    if share <= 0.0 or share >= 1.0:
        return None
    delta = float((day_pnls * day_on).sum() - day_pnls.sum())
    runs = np.diff(np.flatnonzero(np.diff(np.r_[-1, day_on.astype(int), -1]) != 0))
    mrun = max(float(runs.mean()), 1.0)
    p_switch = 1.0 / mrun

    rng = np.random.default_rng(seed)
    m = len(day_pnls)
    res = np.empty(n_draws, dtype=float)
    total = float(day_pnls.sum())
    for k in range(n_draws):
        s = rng.random() < share
        seq = np.empty(m, dtype=bool)
        r_init = rng.random(m)
        r_state = rng.random(m)
        for i in range(m):
            seq[i] = s
            if r_init[i] < p_switch:
                s = r_state[i] < share
        res[k] = float((day_pnls * seq).sum()) - total
    return round(float((res < delta).mean() * 100.0), 1)


def apply_l2_on_unit(unit_df):
    """Apply Engine A (L2) to a unit's fires using intraday_brakes.simulate_intraday_brakes.

    Only setups with non-null level_lock_key participate in L2; non-level MM setups are untouched.
    """
    if len(unit_df) == 0:
        return np.zeros(0, dtype=bool), np.zeros(0, dtype=float)
    has_lkey = unit_df['level_lock_key'].notna() & (unit_df['level_lock_key'].astype(str) != '')
    if not has_lkey.any():
        return np.zeros(len(unit_df), dtype=bool), unit_df['y'].values.astype(float)

    work = unit_df.copy()
    work['_orig_idx'] = np.arange(len(work))
    sub = work[has_lkey].copy()
    sub['base_level'] = sub['level_lock_key'].astype(str)
    sim_sub = ib.simulate_intraday_brakes(sub, {'level_loss_limit': 2, 'level_paid_bonus': 0})

    blocked = np.zeros(len(work), dtype=bool)
    dollars = work['y'].values.astype(float).copy()
    orig_idx = sim_sub['_orig_idx'].values
    blocked[orig_idx] = sim_sub['sim_blocked'].values.astype(bool)
    dollars[orig_idx] = sim_sub['sim_dollars'].values.astype(float)
    return blocked, dollars


def evaluate_unit(unit_name, unit_df, all_trading_days):
    """Evaluate all 6 hysteresis arms + L2_PLUS_DAY_SWITCH combo on one unit."""
    n_fires = len(unit_df)
    h1_mask = (unit_df['eff_session_date'].astype(str) <= H1_END).values
    h2_mask = (unit_df['eff_session_date'].astype(str) >= H2_START).values
    h1_n = int(h1_mask.sum())
    h2_n = int(h2_mask.sum())
    y = unit_df['y'].values.astype(float)
    always_on = round(float(y.sum()), 2)

    day_series = unit_df.groupby(unit_df['eff_session_date'].astype(str), sort=True)['y'].sum()
    day_ac1 = round(float(day_series.autocorr(1)), 3) if len(day_series) > 20 else None
    a0_stats = ib._equity_stats(day_series)

    if n_fires < 60 or h1_n < 20 or h2_n < 20:
        return {
            'unit': unit_name,
            'n': n_fires,
            'h1_n': h1_n,
            'h2_n': h2_n,
            'n_days': int(len(day_series)),
            'always_on': always_on,
            'a0_max_dd': a0_stats['max_drawdown'],
            'day_ac1': day_ac1,
            'bucket': "CAN'T TELL YET",
            'reason': f'n={n_fires} (H1={h1_n}, H2={h2_n})',
            'best_arm': None,
            'arms': {},
        }

    arms = {}
    best_arm = None
    best_works_arm = None

    for arm_name, wd, cm, wu in HYSTERESIS_GRID:
        day_df, fire_on = simulate_day_switch(unit_df, w_down=wd, c_min=cm, w_up=wu, all_trading_days=all_trading_days)
        sw_pnl = float((y * fire_on).sum())
        delta = round(sw_pnl - always_on, 2)
        dh1 = round(float((y[h1_mask] * fire_on[h1_mask]).sum() - y[h1_mask].sum()), 2)
        dh2 = round(float((y[h2_mask] * fire_on[h2_mask]).sum() - y[h2_mask].sum()), 2)
        sw_stats = ib._equity_stats(day_df.set_index('eff_session_date')['switched_pnl'])
        dd_red_pct = round((a0_stats['max_drawdown'] - sw_stats['max_drawdown']) / a0_stats['max_drawdown'] * 100.0, 1) if a0_stats['max_drawdown'] > 0 else 0.0
        pct = day_placebo_pct(day_df['day_pnl'].values, day_df['on'].values)
        on_share = round(float(day_df['on'].mean()), 2)

        works = (
            (delta > 0 or (always_on > 0 and sw_pnl >= 0.80 * always_on and dd_red_pct >= 25.0))
            and dh1 > 0
            and dh2 > 0
            and pct is not None
            and pct >= 90.0
        )
        arms[arm_name] = {
            'switched': round(sw_pnl, 2),
            'delta': delta,
            'halves': [dh1, dh2],
            'placebo_pct': pct,
            'on_share': on_share,
            'max_dd': sw_stats['max_drawdown'],
            'dd_red_pct': dd_red_pct,
            'works': works,
        }
        if best_arm is None or delta > arms[best_arm]['delta']:
            best_arm = arm_name
        if works and (best_works_arm is None or delta > arms[best_works_arm]['delta']):
            best_works_arm = arm_name

    # Arm 7: L2_PLUS_DAY_SWITCH on top of the selected day-switch arm
    sel_arm = best_works_arm or best_arm
    _, wd_s, cm_s, wu_s = next(x for x in HYSTERESIS_GRID if x[0] == sel_arm)
    day_df_s, fire_on_s = simulate_day_switch(unit_df, w_down=wd_s, c_min=cm_s, w_up=wu_s, all_trading_days=all_trading_days)
    _, l2_dollars = apply_l2_on_unit(unit_df)
    combo_y = np.where(fire_on_s, l2_dollars, 0.0)
    combo_pnl = round(float(combo_y.sum()), 2)
    combo_delta = round(combo_pnl - always_on, 2)
    combo_h1 = round(float(combo_y[h1_mask].sum() - y[h1_mask].sum()), 2)
    combo_h2 = round(float(combo_y[h2_mask].sum() - y[h2_mask].sum()), 2)
    combo_day_series = pd.Series(combo_y).groupby(unit_df['eff_session_date'].astype(str).values).sum()
    combo_stats = ib._equity_stats(combo_day_series)
    combo_dd_red = round((a0_stats['max_drawdown'] - combo_stats['max_drawdown']) / a0_stats['max_drawdown'] * 100.0, 1) if a0_stats['max_drawdown'] > 0 else 0.0
    arms['L2_PLUS_DAY_SWITCH'] = {
        'base_arm': sel_arm,
        'switched': combo_pnl,
        'delta': combo_delta,
        'halves': [combo_h1, combo_h2],
        'placebo_pct': arms[sel_arm]['placebo_pct'],
        'on_share': arms[sel_arm]['on_share'],
        'max_dd': combo_stats['max_drawdown'],
        'dd_red_pct': combo_dd_red,
    }

    chosen = best_works_arm or best_arm
    bucket = 'WORKS' if best_works_arm is not None else "DOESN'T WORK (ENOUGH DATA)"
    return {
        'unit': unit_name,
        'n': n_fires,
        'h1_n': h1_n,
        'h2_n': h2_n,
        'n_days': int(len(day_series)),
        'always_on': always_on,
        'a0_max_dd': a0_stats['max_drawdown'],
        'day_ac1': day_ac1,
        'bucket': bucket,
        'best_arm': chosen,
        'arms': arms,
    }


def main():
    d = prepare_fires()
    all_trading_days = sorted(d['eff_session_date'].astype(str).unique())

    results = []
    for unit_name, g in d.groupby('unit', sort=True):
        results.append(evaluate_unit(unit_name, g.reset_index(drop=True), all_trading_days))

    # Optional formation sub-split ablation for LEVEL|VALUE_FADE|RTH
    vf_rth = d[d['unit'] == 'LEVEL|VALUE_FADE|RTH']
    subsplit_results = []
    for form_name, g in vf_rth.groupby('formation', sort=True):
        sub_unit = f'LEVEL|VALUE_FADE|{form_name}|RTH'
        subsplit_results.append(evaluate_unit(sub_unit, g.reset_index(drop=True), all_trading_days))

    out_dir = os.path.join(ROOT, 'reports')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'engine_b_day_switch_explore_2026-11-25.json')
    payload = {
        'prereg': 'docs/ENGINE_B_DAY_SWITCH_PREREG_20261125.md',
        'window': f'{WINDOW_START}..{WINDOW_END}',
        'h1_end': H1_END,
        'h2_start': H2_START,
        'n_clean_fires': int(len(d)),
        'n_sessions': int(len(all_trading_days)),
        'units': results,
        'value_fade_rth_subsplit': subsplit_results,
    }
    with open(out_path, 'w') as f:
        json.dump(payload, f, indent=2)

    print(f'Wrote {out_path} ({len(d)} clean fires, {len(all_trading_days)} sessions, {len(results)} units)')
    for r in sorted(results, key=lambda x: (x['bucket'], -x['n'])):
        if r['best_arm']:
            a = r['arms'][r['best_arm']]
            c = r['arms']['L2_PLUS_DAY_SWITCH']
            print(
                f"[{r['bucket']:25s}] {r['unit']:36s} n={r['n']:4d} a0={r['always_on']:8.0f} "
                f"{r['best_arm']} sw={a['switched']:8.0f} d={a['delta']:+7.0f} "
                f"halves={a['halves']} pct={a['placebo_pct']} on={a['on_share']} ac1={r['day_ac1']} "
                f"| L2+B d={c['delta']:+7.0f} dd_red={c['dd_red_pct']}%"
            )
        else:
            print(f"[{r['bucket']:25s}] {r['unit']:36s} n={r['n']:4d} a0={r['always_on']:8.0f} ({r['reason']})")

    print('\n--- VALUE_FADE|RTH Formation Sub-Split ---')
    for r in subsplit_results:
        if r['best_arm']:
            a = r['arms'][r['best_arm']]
            c = r['arms']['L2_PLUS_DAY_SWITCH']
            print(
                f"[{r['bucket']:25s}] {r['unit']:44s} n={r['n']:4d} a0={r['always_on']:8.0f} "
                f"{r['best_arm']} sw={a['switched']:8.0f} d={a['delta']:+7.0f} "
                f"halves={a['halves']} pct={a['placebo_pct']} on={a['on_share']} ac1={r['day_ac1']} "
                f"| L2+B d={c['delta']:+7.0f} dd_red={c['dd_red_pct']}%"
            )
        else:
            print(f"[{r['bucket']:25s}] {r['unit']:44s} n={r['n']:4d} a0={r['always_on']:8.0f} ({r['reason']})")


if __name__ == '__main__':
    main()
