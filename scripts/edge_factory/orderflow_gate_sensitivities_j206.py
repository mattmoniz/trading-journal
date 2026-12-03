#!/usr/bin/env python3
"""J206: Row 248 gate sensitivities (0-test descriptive on already-read 2017-2022 screen).

Reuses scripts/edge_factory/orderflow_universe.py and retro.py masks/windows
to reproduce Look 786 (Variant A) exactly and report Variants B, C, D, E for
ALWAYS-ON, F1_RIDE_L5, F1_RIDE_L10, and F3_TAPE_M2, plus per-unit/session
kept-vs-removed breakdowns.

No p-values, no hypothesis tests, no sealed or forward data.
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import orderflow_universe as OU  # noqa: E402
import retro  # noqa: E402
import f1_cusum as F1  # noqa: E402

WARMUP_START = retro.ORDERFLOW_WARMUP_START  # '2016-10-01'
SCREEN_START = retro.ORDERFLOW_SCREEN_START  # '2017-01-01'
SCREEN_END = retro.ORDERFLOW_SCREEN_END      # '2022-12-31'

ARMS = [
    'ALWAYS-ON',
    'F1_RIDE_L5',
    'F1_RIDE_L10',
    'F3_TAPE_M2',
]


def _assert_worktree_path(path):
    real_root = os.path.realpath(ROOT)
    real_out = os.path.realpath(path)
    if not (real_out == real_root or real_out.startswith(real_root + os.sep)):
        raise RuntimeError(f'Refusing to write outside worktree: {path} -> {real_out}')


def compute_vac_turn_dedup_minute_mask(df):
    """Variant B: drop TURN if a VAC taken fire exists in the same minute & direction.

    Minute key: (eff_session_date, sess, floor_minute(fire_utc), dir).
    """
    n = len(df)
    keep = np.ones(n, dtype=bool)
    styles = df['style_group'].astype(str).to_numpy()
    dates = df['eff_session_date'].astype(str).to_numpy()
    sess = df['sess'].astype(str).to_numpy()
    dirs = df['dir'].to_numpy(int)
    f_min = pd.to_datetime(df['fire_utc'], utc=True).dt.floor('min').astype('int64').to_numpy()

    vac_min_keys = set()
    for i in range(n):
        if styles[i] == 'VAC':
            vac_min_keys.add((dates[i], sess[i], int(f_min[i]), int(dirs[i])))

    for i in range(n):
        if styles[i] == 'TURN':
            if (dates[i], sess[i], int(f_min[i]), int(dirs[i])) in vac_min_keys:
                keep[i] = False
    return keep


def compute_strict_busy_lock_mask(df):
    """Variant C: one position at a time across ALL order-flow units in time order.

    A fire whose entry (fire_utc) is strictly before the previous taken fire's exit
    (exit_utc) is skipped. Matches single-position isBusy() semantics.
    """
    n = len(df)
    keep = np.zeros(n, dtype=bool)
    if n == 0:
        return keep
    f_ns = pd.to_datetime(df['fire_utc'], utc=True).dt.as_unit('ns').astype('int64').to_numpy()
    e_ns = pd.to_datetime(df['exit_utc'], utc=True).dt.as_unit('ns').astype('int64').to_numpy()

    cur_exit = np.iinfo(np.int64).min
    for i in range(n):
        if f_ns[i] < cur_exit:
            continue
        keep[i] = True
        if e_ns[i] > cur_exit:
            cur_exit = e_ns[i]
    return keep


def compute_arm_masks_on_universe(df_sub):
    """Compute ALWAYS-ON, F1_RIDE_L5, F1_RIDE_L10, F3_TAPE_M2 masks on df_sub (with 2016 warmup)."""
    n = len(df_sub)
    masks = {
        'ALWAYS-ON': np.ones(n, dtype=bool),
    }
    m_l5, _ = F1.build_f1_macro_masks(df_sub, unit_col='unit_dir', variant='RIDE', lookback=5, restart_rule='cusum_sym')
    m_l10, _ = F1.build_f1_macro_masks(df_sub, unit_col='unit_dir', variant='RIDE', lookback=10, restart_rule='cusum_sym')
    masks['F1_RIDE_L5'] = m_l5
    masks['F1_RIDE_L10'] = m_l10

    f3_bias = retro.compute_f3_causal_tape_bias(df_sub, m_min=retro.F3_M_MIN)
    dirs = df_sub['direction'].astype(str).to_numpy()
    f3_mask = np.ones(n, dtype=bool)
    f3_mask &= ~((f3_bias == 'BULL') & (dirs == 'SHORT'))
    f3_mask &= ~((f3_bias == 'BEAR') & (dirs == 'LONG'))
    masks['F3_TAPE_M2'] = f3_mask
    return masks


def summarize_arm(df_sub, mask, win_days):
    """Compute net $/fire, net $/day, fires, days, and per-year net on win_days."""
    win_set = set(win_days)
    in_w = df_sub['eff_session_date'].astype(str).isin(win_set).to_numpy()
    taken = mask & in_w
    sub = df_sub.loc[taken]
    fires = int(len(sub))
    n_days = int(len(win_days))
    active_days = int(sub['eff_session_date'].nunique()) if fires else 0
    total_net = float(sub['pnl'].sum()) if fires else 0.0
    per_fire = total_net / fires if fires > 0 else 0.0
    per_day = total_net / n_days if n_days > 0 else 0.0

    yearly = {}
    for yr in ('2017', '2018', '2019', '2020', '2021', '2022'):
        ysub = sub[sub['year'] == yr]
        yf = int(len(ysub))
        ynet = float(ysub['pnl'].sum()) if yf else 0.0
        yearly[yr] = {
            'fires': yf,
            'net': round(ynet, 2),
            'per_fire': round(ynet / yf, 2) if yf > 0 else 0.0,
        }

    return {
        'fires': fires,
        'days': n_days,
        'active_days': active_days,
        'total_net': round(total_net, 2),
        'net_per_fire': round(per_fire, 2),
        'net_per_day': round(per_day, 2),
        'yearly': yearly,
    }


def gate_removal_breakdown(df_scr, keep_mask):
    """Share of fires removed and kept vs removed net $/fire, per unit type and RTH/GBX."""
    rows = []
    buckets = [
        ('ALL', None, None),
        ('TELL', 'RTH', ('TELL', 'RTH')),
        ('VAC', 'RTH', ('VAC', 'RTH')),
        ('VAC', 'GBX', ('VAC', 'GBX')),
        ('TURN', 'RTH', ('TURN', 'RTH')),
        ('TURN', 'GBX', ('TURN', 'GBX')),
    ]
    for st, se, key in buckets:
        if key is None:
            m_b = np.ones(len(df_scr), dtype=bool)
            label = 'ALL'
        else:
            m_b = (df_scr['style_group'].astype(str).to_numpy() == st) & (df_scr['sess'].astype(str).to_numpy() == se)
            label = f'{st}|{se}'
        n_tot = int(m_b.sum())
        m_keep = m_b & keep_mask
        m_rem = m_b & (~keep_mask)
        n_keep = int(m_keep.sum())
        n_rem = int(m_rem.sum())
        net_keep = float(df_scr.loc[m_keep, 'pnl'].sum()) if n_keep else 0.0
        net_rem = float(df_scr.loc[m_rem, 'pnl'].sum()) if n_rem else 0.0
        rows.append({
            'bucket': label,
            'total_fires': n_tot,
            'kept_fires': n_keep,
            'removed_fires': n_rem,
            'removed_pct': round(100.0 * n_rem / n_tot, 2) if n_tot > 0 else 0.0,
            'kept_net': round(net_keep, 2),
            'kept_per_fire': round(net_keep / n_keep, 2) if n_keep > 0 else None,
            'removed_net': round(net_rem, 2),
            'removed_per_fire': round(net_rem / n_rem, 2) if n_rem > 0 else None,
        })
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--look-id', type=int, required=True, help='Logged EXPLORE look ID from scripts/msm/log_look.mjs')
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'edge_factory', 'j206_gate_sensitivities.json'))
    a = ap.parse_args()

    _assert_worktree_path(a.out)

    man, _ = OU.load_manifest()
    lc_days = sorted(man.loc[man['live_comparable'], 'date'].tolist())
    win_days = [d for d in lc_days if SCREEN_START <= d <= SCREEN_END]

    fires_raw, meta = OU.load_orderflow_candidates(
        start_date=WARMUP_START,
        end_date=SCREEN_END,
        exclude_sealed=True,
        compute_gap_flag=True,
    )
    fires = OU.attach_real_outcomes(fires_raw, look_logged=True, allow_sealed=False)

    # Gate masks on full warmup+screen dataframe (chronologically sorted)
    m_dedup_min = compute_vac_turn_dedup_minute_mask(fires)
    m_dedup_bar = fires['sens_vac_turn_dedup'].to_numpy(bool)
    m_gap = fires['sens_vac_gbx_gap'].to_numpy(bool)
    m_busy_strict = compute_strict_busy_lock_mask(fires)
    m_busy_opp = fires['sens_busy_lock'].to_numpy(bool)

    # Variant E: B + D first, then strict C on remaining fires
    m_bd = m_dedup_min & m_gap
    fires_bd = fires.loc[m_bd].reset_index(drop=True)
    m_c_on_bd = compute_strict_busy_lock_mask(fires_bd)
    m_combined = np.zeros(len(fires), dtype=bool)
    bd_indices = np.flatnonzero(m_bd)
    m_combined[bd_indices[m_c_on_bd]] = True

    variants = {
        'A_AS_SCREENED': np.ones(len(fires), dtype=bool),
        'B_VAC_TURN_DEDUP': m_dedup_min,
        'C_BUSY_LOCK': m_busy_strict,
        'D_VAC_GBX_GAP': m_gap,
        'E_COMBINED_BCD': m_combined,
    }

    results = {}
    for vname, vmask in variants.items():
        df_v = fires.loc[vmask].reset_index(drop=True)
        arm_masks = compute_arm_masks_on_universe(df_v)
        arm_stats = {}
        for aid in ARMS:
            arm_stats[aid] = summarize_arm(df_v, arm_masks[aid], win_days)
        results[vname] = arm_stats

    # Check Look 786 exact parity on Variant A
    look786_check = {}
    look786_path = '/home/mmoniz/trading-journal/scratch/edge_factory/orderflow_screen_look786.json'
    if os.path.exists(look786_path):
        l786 = json.load(open(look786_path, 'r', encoding='utf-8'))
        by_id = {r['arm_id']: r for r in l786.get('rows', [])}
        a_res = results['A_AS_SCREENED']
        look786_check = {
            'ALWAYS-ON': {
                'j206_total': a_res['ALWAYS-ON']['total_net'],
                'look786_total': by_id['F1_RIDE_L5']['allon_total_pnl'],
                'diff': round(a_res['ALWAYS-ON']['total_net'] - by_id['F1_RIDE_L5']['allon_total_pnl'], 4),
            },
            'F1_RIDE_L5': {
                'j206_total': a_res['F1_RIDE_L5']['total_net'],
                'look786_total': by_id['F1_RIDE_L5']['own_total_pnl'],
                'diff': round(a_res['F1_RIDE_L5']['total_net'] - by_id['F1_RIDE_L5']['own_total_pnl'], 4),
            },
            'F1_RIDE_L10': {
                'j206_total': a_res['F1_RIDE_L10']['total_net'],
                'look786_total': by_id['F1_RIDE_L10']['own_total_pnl'],
                'diff': round(a_res['F1_RIDE_L10']['total_net'] - by_id['F1_RIDE_L10']['own_total_pnl'], 4),
            },
            'F3_TAPE_M2': {
                'j206_total': a_res['F3_TAPE_M2']['total_net'],
                'look786_total': by_id['F3_TAPE_M2']['own_total_pnl'],
                'diff': round(a_res['F3_TAPE_M2']['total_net'] - by_id['F3_TAPE_M2']['own_total_pnl'], 4),
            },
        }

    # Screen-window mask for gate removal breakdowns
    in_scr = (fires['eff_session_date'].astype(str) >= SCREEN_START) & (fires['eff_session_date'].astype(str) <= SCREEN_END)
    fires_scr = fires.loc[in_scr].reset_index(drop=True)
    in_scr_np = in_scr.to_numpy()

    breakdowns = {
        'B_VAC_TURN_DEDUP': gate_removal_breakdown(fires_scr, m_dedup_min[in_scr_np]),
        'C_BUSY_LOCK': gate_removal_breakdown(fires_scr, m_busy_strict[in_scr_np]),
        'D_VAC_GBX_GAP': gate_removal_breakdown(fires_scr, m_gap[in_scr_np]),
        'E_COMBINED_BCD': gate_removal_breakdown(fires_scr, m_combined[in_scr_np]),
    }

    # Diagnostic notes on dedup (minute vs bar) and busy lock (strict vs opposite-direction)
    diag = {
        'screen_fires_total': int(len(fires_scr)),
        'screen_days': int(len(win_days)),
        'dedup_minute_removed': int((~m_dedup_min[in_scr_np]).sum()),
        'dedup_bar_removed': int((~m_dedup_bar[in_scr_np]).sum()),
        'dedup_minute_vs_bar_diff': int((m_dedup_min[in_scr_np] != m_dedup_bar[in_scr_np]).sum()),
        'busy_strict_removed': int((~m_busy_strict[in_scr_np]).sum()),
        'busy_opposite_dir_removed': int((~m_busy_opp[in_scr_np]).sum()),
        'vac_gbx_gap_removed': int((~m_gap[in_scr_np]).sum()),
    }

    out_obj = {
        'look_id': a.look_id,
        'window': f'{SCREEN_START}..{SCREEN_END}',
        'n_days': len(win_days),
        'look786_parity': look786_check,
        'diagnostics': diag,
        'variants': results,
        'gate_removal_breakdowns': breakdowns,
    }

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(out_obj, fh, indent=2, default=float)
    print(json.dumps(out_obj, indent=2, default=float))


if __name__ == '__main__':
    main()
