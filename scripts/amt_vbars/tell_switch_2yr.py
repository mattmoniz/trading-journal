#!/usr/bin/env python3
"""2-year EXPLORE backtest of day switch + off-for-the-day on AMT 500-vol tell trades.

Prereg: docs/TELL_SWITCH_2YR_PREREG_20261125.md
Data: scripts/amt_vbars/trades_V1_explore.csv (2023-04-04..2025-05-16, RTH only, 1 MNQ, $2 RT)

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/amt_vbars/tell_switch_2yr.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))

import switch_day_replay as SD  # noqa: E402
import first_two_tell as FT     # noqa: E402

DATA_CSV = os.path.join(HERE, 'trades_V1_explore.csv')
OUT_JSON = os.path.join(ROOT, 'reports', 'tell_switch_2yr_20261125.json')
SEED = 20261125
N_PLACEBO = 1000
N_BOOT = 2000


def load_tell_trades(csv_path=DATA_CSV):
    raw = pd.read_csv(csv_path)
    raw = raw.sort_values(['date', 'ei', 'xj'], kind='mergesort').reset_index(drop=True)
    raw['id'] = np.arange(len(raw), dtype=int)
    raw['eff_session_date'] = raw['date'].astype(str)
    raw['sess'] = 'RTH'
    raw['y'] = raw['net'].astype(float)
    raw['unit_dir'] = np.where(raw['dir'].astype(int) == 1, 'AMT_TELL|LONG|RTH', 'AMT_TELL|SHORT|RTH')
    raw['dist_pool'] = raw['unit_dir']

    # Timestamps: map bar indices ei/xj within RTH session so:
    # 1) exit_abs < fired_ts iff xj < ei (exact bar-index causality within day)
    # 2) exit_abs on d_prev < decision_time(d, 'RTH') = 09:25 ET for all d_prev < d
    base_dt = pd.to_datetime(raw['eff_session_date']) + pd.Timedelta(hours=10)
    raw['fired_ts'] = base_dt + pd.to_timedelta(raw['ei'].astype(int), unit='s')
    raw['exit_abs'] = base_dt + pd.to_timedelta(raw['xj'].astype(int), unit='s')

    # Columns for first_two_tell.compute_payoff_geometry
    raw['is_long'] = np.where(raw['dir'].astype(int) == 1, 1, 0)
    raw['price_at_detection'] = raw['entry'].astype(float)
    raw['stop_level'] = raw['stop'].astype(float)
    raw['entry_zone_low'] = raw['entry'].astype(float)
    raw['entry_zone_high'] = raw['entry'].astype(float)
    raw['mfe_pts_LIVE'] = raw['mfe'].astype(float)
    raw['entry_LIVE'] = raw['entry'].astype(float)
    raw['exit_LIVE'] = raw['entry'].astype(float) + raw['dir'].astype(float) * raw['pts'].astype(float)
    raw['t_entry_LIVE'] = raw['ei'].astype(float)
    raw['t_exit_LIVE'] = raw['xj'].astype(float)
    raw['filled_LIVE'] = True
    raw['outcome_LIVE'] = np.where(raw['reason'].astype(str) == 'STOP', 'STOP_HIT', 'TIME_EXPIRED')
    return raw


def max_drawdown(series):
    arr = np.asarray(series, dtype=float)
    if len(arr) == 0:
        return 0.0
    cum = np.cumsum(arr)
    peak = np.maximum.accumulate(np.r_[0.0, cum])[1:]
    dd = peak - cum
    return float(dd.max()) if len(dd) else 0.0


def summarize_mask(df, mask, extra_cost_per_trade=0.0):
    taken = mask.astype(bool)
    n_trades = int(taken.sum())
    pnl_trade = np.where(taken, df['y'].values - extra_cost_per_trade, 0.0)
    net = float(pnl_trade.sum())
    per_trade = net / n_trades if n_trades > 0 else 0.0
    trade_dd = max_drawdown(pnl_trade[taken]) if n_trades > 0 else 0.0

    day_s = pd.Series(pnl_trade).groupby(df['eff_session_date'].values).sum()
    daily_dd = max_drawdown(day_s.values)

    return {
        'trades': n_trades,
        'net': round(net, 2),
        'per_trade': round(per_trade, 2),
        'trade_max_dd': round(trade_dd, 2),
        'daily_max_dd': round(daily_dd, 2),
    }


def breakdown_summary(df, mask, h1_dates, extra_cost_per_trade=0.0):
    out = {'overall': summarize_mask(df, mask, extra_cost_per_trade)}
    years = df['eff_session_date'].str[:4]
    out['by_year'] = {}
    for yr in sorted(years.unique()):
        sub_m = (years == yr).values
        out['by_year'][yr] = summarize_mask(df.loc[sub_m], mask[sub_m], extra_cost_per_trade)
    is_h1 = df['eff_session_date'].isin(h1_dates).values
    out['by_half'] = {
        'H1': summarize_mask(df.loc[is_h1], mask[is_h1], extra_cost_per_trade),
        'H2': summarize_mask(df.loc[~is_h1], mask[~is_h1], extra_cost_per_trade),
    }
    return out


def run():
    raw = load_tell_trades()
    all_days = sorted(raw['eff_session_date'].unique().tolist())
    mid = len(all_days) // 2
    h1_dates = set(all_days[:mid])

    # 1. A1: Day switch per unit_dir (W5/C5/U7, causal prior days only)
    on_map = {}
    unit_day_stats = {}
    for udir, g in raw.groupby('unit_dir', sort=True):
        day_df, _ = SD.simulate_day_switch(g.reset_index(drop=True), w_down=5, c_min=5, w_up=7, all_trading_days=all_days)
        for r in day_df.itertuples():
            on_map[(udir, str(r.eff_session_date))] = bool(r.on)
        unit_day_stats[udir] = {
            'active_days': int(len(day_df)),
            'on_days': int(day_df['on'].sum()),
            'benched_days': int((~day_df['on']).sum()),
            'day_df': day_df,
        }

    # 2. A2: Off-for-the-day (causal trailing P90 big-loss + run-over + 2-loss via first_two_tell)
    e = FT.compute_payoff_geometry(raw)
    assert len(e) == len(raw), f'Expected all trades valid, got {len(e)} vs {len(raw)}'
    e = FT.classify_signals_causally(e, all_sessions=all_days, min_prior_losses=15, trail_sessions=60)
    e = e.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    e['is_loss'] = e['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])

    big = np.zeros(len(e), dtype=bool)
    for _, g in e.groupby('dist_pool'):
        for sd_ in sorted(g['eff_session_date'].astype(str).unique()):
            prior = g[(g['eff_session_date'].astype(str) < sd_) & g['is_loss']]['y']
            if len(prior) < 15:
                continue
            thr = float(np.quantile(-prior.values, 0.90))
            idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['is_loss'] & (-g['y'] > thr)]
            big[idx] = True
    e['sig_class_mix'] = np.where(big, 'RUN_OVER', e['sig_class_2d'])
    e['unit_session_dir'] = e['unit_dir'] + '|' + e['eff_session_date'].astype(str)
    sim = FT.simulate_unit_session_arms(e, 'unit_session_dir', sig_class_col='sig_class_mix')
    off_ids = set(sim.loc[sim['blocked_BASE_PLUS_RO1'].astype(bool), 'id'].astype(int))

    # Align masks back to raw order
    day_on = np.array([on_map[(u, d)] for u, d in zip(raw['unit_dir'], raw['eff_session_date'])], dtype=bool)
    off_mask = raw['id'].isin(off_ids).values.astype(bool)

    masks = {
        'A0_always_on': np.ones(len(raw), dtype=bool),
        'A1_day_switch': day_on,
        'A2_off_for_day': ~off_mask,
        'A3_switch_plus_off': day_on & (~off_mask),
        'SHORTS_ONLY': (raw['dir'].values == -1),
        'LONGS_ONLY': (raw['dir'].values == 1),
    }

    arms = {}
    for name, m in masks.items():
        arms[name] = breakdown_summary(raw, m, h1_dates, extra_cost_per_trade=0.0)
    arms['A4_slippage'] = breakdown_summary(raw, masks['A3_switch_plus_off'], h1_dates, extra_cost_per_trade=1.0)

    # Per-unit breakdown for A0..A3
    per_unit = {}
    for udir in sorted(raw['unit_dir'].unique()):
        um = (raw['unit_dir'] == udir).values
        per_unit[udir] = {
            'active_days': unit_day_stats[udir]['active_days'],
            'benched_days': unit_day_stats[udir]['benched_days'],
            'on_days': unit_day_stats[udir]['on_days'],
            'A0': summarize_mask(raw.loc[um], masks['A0_always_on'][um]),
            'A1': summarize_mask(raw.loc[um], masks['A1_day_switch'][um]),
            'A2': summarize_mask(raw.loc[um], masks['A2_off_for_day'][um]),
            'A3': summarize_mask(raw.loc[um], masks['A3_switch_plus_off'][um]),
        }

    # 3. Day-block bootstrap CI90 of A3 - A0 (clustered by date)
    y_all = raw['y'].values
    y_a3 = np.where(masks['A3_switch_plus_off'], y_all, 0.0)
    diff_trade = y_a3 - y_all
    day_diff = pd.Series(diff_trade).groupby(raw['eff_session_date'].values).sum().reindex(all_days, fill_value=0.0).values
    rng = np.random.default_rng(SEED)
    n_days = len(day_diff)
    boot_totals = np.empty(N_BOOT, dtype=float)
    for b in range(N_BOOT):
        idx = rng.integers(0, n_days, size=n_days)
        boot_totals[b] = float(day_diff[idx].sum())
    ci90_lo, ci90_hi = float(np.percentile(boot_totals, 5)), float(np.percentile(boot_totals, 95))

    # 4. Random day-bench placebo per unit with exact same number of benched days (1,000 draws)
    # Precompute daily PnL per unit for A0 (all trades) and A2 (not off-for-day)
    unit_day_a0 = {}
    unit_day_a2 = {}
    for udir in sorted(raw['unit_dir'].unique()):
        sub = raw[raw['unit_dir'] == udir]
        m2 = masks['A2_off_for_day'][raw['unit_dir'] == udir]
        ud_all = sub.groupby('eff_session_date')['y'].sum()
        ud_a2 = pd.Series(np.where(m2, sub['y'].values, 0.0)).groupby(sub['eff_session_date'].values).sum()
        days_u = sorted(ud_all.index.tolist())
        unit_day_a0[udir] = ud_all.reindex(days_u, fill_value=0.0).values
        unit_day_a2[udir] = ud_a2.reindex(days_u, fill_value=0.0).values

    rng_p = np.random.default_rng(SEED)
    plac_a1 = np.zeros(N_PLACEBO, dtype=float)
    plac_a3 = np.zeros(N_PLACEBO, dtype=float)
    for k in range(N_PLACEBO):
        tot1 = 0.0
        tot3 = 0.0
        for udir in sorted(unit_day_a0.keys()):
            arr0 = unit_day_a0[udir]
            arr2 = unit_day_a2[udir]
            n_u = len(arr0)
            n_bench = unit_day_stats[udir]['benched_days']
            bench_idx = rng_p.choice(n_u, size=n_bench, replace=False)
            keep = np.ones(n_u, dtype=bool)
            keep[bench_idx] = False
            tot1 += float(arr0[keep].sum())
            tot3 += float(arr2[keep].sum())
        plac_a1[k] = tot1
        plac_a3[k] = tot3

    a1_net = arms['A1_day_switch']['overall']['net']
    a3_net = arms['A3_switch_plus_off']['overall']['net']
    a1_pct = round(float((plac_a1 < a1_net).mean() * 100.0), 1)
    a3_pct = round(float((plac_a3 < a3_net).mean() * 100.0), 1)

    # 5. Top-5 days' share of A3 - A0 gain and A3 net
    day_a3 = pd.Series(y_a3).groupby(raw['eff_session_date'].values).sum().reindex(all_days, fill_value=0.0)
    day_a0 = pd.Series(y_all).groupby(raw['eff_session_date'].values).sum().reindex(all_days, fill_value=0.0)
    day_gain = (day_a3 - day_a0).sort_values(ascending=False)
    top5_gain_days = [{'date': str(d), 'gain': round(float(v), 2)} for d, v in day_gain.head(5).items()]
    total_gain = float((day_a3 - day_a0).sum())
    top5_gain_sum = float(day_gain.head(5).sum())
    top5_gain_share = round(top5_gain_sum / total_gain * 100.0, 1) if total_gain != 0 else None

    day_a3_sorted = day_a3.sort_values(ascending=False)
    top5_a3_sum = float(day_a3_sorted.head(5).sum())
    top5_a3_share = round(top5_a3_sum / a3_net * 100.0, 1) if a3_net != 0 else None

    result = {
        'window': {'start': all_days[0], 'end': all_days[-1], 'active_dates': len(all_days), 'h1_end': all_days[mid - 1], 'h2_start': all_days[mid], 'total_trades': int(len(raw))},
        'arms': arms,
        'per_unit': per_unit,
        'a3_minus_a0': {
            'net_diff': round(total_gain, 2),
            'ci90': [round(ci90_lo, 2), round(ci90_hi, 2)],
        },
        'placebo': {
            'n_draws': N_PLACEBO,
            'a1_net': a1_net,
            'a1_pct': a1_pct,
            'a1_plac_p50': round(float(np.median(plac_a1)), 2),
            'a1_plac_p95': round(float(np.percentile(plac_a1, 95)), 2),
            'a3_net': a3_net,
            'a3_pct': a3_pct,
            'a3_plac_p50': round(float(np.median(plac_a3)), 2),
            'a3_plac_p95': round(float(np.percentile(plac_a3, 95)), 2),
        },
        'top5': {
            'top5_gain_sum': round(top5_gain_sum, 2),
            'total_gain': round(total_gain, 2),
            'top5_gain_share_pct': top5_gain_share,
            'top5_gain_days': top5_gain_days,
            'top5_a3_sum': round(top5_a3_sum, 2),
            'top5_a3_share_pct': top5_a3_share,
        },
    }

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, 'w') as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    run()
