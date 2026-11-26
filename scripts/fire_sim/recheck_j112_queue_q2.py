#!/usr/bin/env python3
"""J112 Q2 Replay & Interaction Analysis for Tournament Queue Ordering.

Evaluates replay context (2026-07-09..2026-11-25, non-sealed, non-blind) for:
  - B0 champion
  - B5 active (vix1d_regime_standdown)
  - Queued: e1_allclear_q060 (now v2), phase2_signal_skip_gbm, tier_select_slow_units, bar_duration_large_trade
  - Key interactions: tier_select + vix1d_standdown, tier_select + e1_allclear_q060 (J109 fix),
    tier_select + phase2_signal_skip_gbm, tier_select + bar_duration_large_trade
"""
import os
import sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bar_duration_features as BDF  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import env_allclear as EA  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'


def main():
    SD.WINDOW_END = WINDOW_END
    df = EB.prepare_all_fires(window_end=WINDOW_END)
    EB.assert_no_sealed_dates(df['eff_session_date'], label='q2 eff_session_date')
    df = df[
        (df['eff_session_date'].astype(str) >= WINDOW_START)
        & (df['eff_session_date'].astype(str) <= WINDOW_END)
    ].copy()
    blind = T.compute_blind_mask(df)
    df = df[~blind].copy()
    df['y'] = df['dollars_LIVE'].astype(float).fillna(0.0)
    df['style_group'] = np.where(df['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT')
    df = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    # Attach causal E1 v2 env_pct + vix1d_high_latest + p2 + bar_dur
    env_src = EA.load_env_sources('2026-06-15', '2026-12-01')
    env_df = EA.build_env_features(df, env_src)
    sc_df = EA.compute_causal_env_scores(df, env_df)
    df['env_pct'] = sc_df['env_pct'].values
    vix_arr = T.vix1d_high_latest_by_session(df['eff_session_date'])
    df['vix1d_high_latest'] = vix_arr

    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
    unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_map = T.build_sig_class_mix_map(df)
    p2_set = T.load_p2_skip_set()
    bd_set = BDF.load_bar_duration_skip_set(df)

    m0, r0 = T.simulate_book(df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, sig_class_map=sig_map, p2_skip_set=p2_set, bar_dur_skip_set=bd_set, return_reasons=True)
    b0_met = T.compute_book_metrics(df, m0)
    print(f"B0 Champion: trades={b0_met['trades']} net=${b0_met['net']:+.2f} dd=${b0_met['max_trailing_dd']:.2f} prop=${b0_met['prop_score']:+.2f}")

    configs = [
        ('B5_vix1d_standdown', dict(T.DEFAULT_CHAMPION_SPEC, env_gate={'type': 'vix1d_standdown'})),
        ('Q1_e1_allclear_q060_v2', dict(T.DEFAULT_CHAMPION_SPEC, env_gate={'type': 'e1', 'q_clear': 0.60})),
        ('Q2_phase2_signal_skip_gbm', dict(T.DEFAULT_CHAMPION_SPEC, signal_skip={'model': 'p2_gbm'})),
        ('Q3_tier_select_slow_units', dict(T.DEFAULT_CHAMPION_SPEC, day_switch='tier_select')),
        ('Q4_bar_duration_large_trade', dict(T.DEFAULT_CHAMPION_SPEC, signal_skip=dict(BDF.DEFAULT_STRESS_GATE_PARAMS))),
        ('INT_tier_select+vix_standdown', dict(T.DEFAULT_CHAMPION_SPEC, day_switch='tier_select', env_gate={'type': 'vix1d_standdown'})),
        ('INT_tier_select+e1_allclear_v2', dict(T.DEFAULT_CHAMPION_SPEC, day_switch='tier_select', env_gate={'type': 'e1', 'q_clear': 0.60})),
        ('INT_tier_select+p2_gbm', dict(T.DEFAULT_CHAMPION_SPEC, day_switch='tier_select', signal_skip={'model': 'p2_gbm'})),
        ('INT_tier_select+bar_dur', dict(T.DEFAULT_CHAMPION_SPEC, day_switch='tier_select', signal_skip=dict(BDF.DEFAULT_STRESS_GATE_PARAMS))),
    ]

    dates = df['eff_session_date'].astype(str).values
    is_rth = (df['sess'].astype(str).values == 'RTH')
    t1_end = all_days[len(all_days) // 3 - 1]
    t2_end = all_days[(2 * len(all_days)) // 3 - 1]

    print(f"\nReplay ({WINDOW_START}..{WINDOW_END}, {len(all_days)} sessions; thirds <= {t1_end}, <= {t2_end}):")
    for name, spec in configs:
        mk, rk = T.simulate_book(df, all_days, spec, unit_stats, sig_class_map=sig_map, p2_skip_set=p2_set, bar_dur_skip_set=bd_set, return_reasons=True)
        met = T.compute_book_metrics(df, mk)
        comp = T.score_challenger_vs_champion(df, mk, m0, b0_met['max_trailing_dd'], met['max_trailing_dd'])
        dis = (mk != m0)
        d_arr = np.where(mk, df['y'].values, 0.0) - np.where(m0, df['y'].values, 0.0)
        rth_d = float(d_arr[is_rth].sum())
        glx_d = float(d_arr[~is_rth].sum())
        th1 = float(d_arr[dates <= t1_end].sum())
        th2 = float(d_arr[(dates > t1_end) & (dates <= t2_end)].sum())
        th3 = float(d_arr[dates > t2_end].sum())
        rate = comp['n_disagreed'] / len(all_days)
        print(
            f"  {name:32s} tr={met['trades']:4d} net=${met['net']:+8.2f} dd=${met['max_trailing_dd']:8.2f} (dd_diff=${comp['dd_diff']:+7.2f}) "
            f"dis={comp['n_disagreed']:4d} ({rate:4.2f}/d, {comp['n_disagreed_sessions']:2d}d) delta=${comp['delta']:+8.2f} "
            f"CI80={comp['ci80']} jk=${comp['jackknife_delta']} p={comp['p_boot']} RTH/GLX=${rth_d:+.0f}/${glx_d:+.0f} 3rds={th1:+.0f}/{th2:+.0f}/{th3:+.0f}"
        )

    # Extra E1 v2 disagreement breakdown
    mk_e1, rk_e1 = T.simulate_book(df, all_days, dict(T.DEFAULT_CHAMPION_SPEC, env_gate={'type': 'e1', 'q_clear': 0.60}), unit_stats, sig_class_map=sig_map, return_reasons=True)
    dis_e1 = np.flatnonzero(mk_e1 != m0)
    print(f"\nE1 v2 disagreed fires detail ({len(dis_e1)} fires):")
    rows = []
    for i in dis_e1:
        y_val = float(df.iloc[i]['y'])
        d_val = (y_val if mk_e1[i] else 0.0) - (y_val if m0[i] else 0.0)
        rows.append({'d': str(df.iloc[i]['eff_session_date']), 'sess': str(df.iloc[i]['sess']), 'unit': str(df.iloc[i]['unit_dir']), 'r0': r0[i], 'rk': rk_e1[i], 'y': y_val, 'delta': d_val})
    edf = pd.DataFrame(rows)
    if len(edf):
        print("  By session date:")
        for d, g in edf.groupby('d'):
            print(f"    {d}: n={len(g):2d} delta=${g['delta'].sum():+7.2f}")


if __name__ == '__main__':
    main()
