"""Unit and causality tests for scripts/fire_sim/mm_context_alignment.py (Job J22).

Tests:
  1. 4H bar builder & strict causality poisoning: poisoning unclosed / future 4H bars never
     changes past 4H trend, EMA20 slope, or 20-bar range location; boundary check at 10:00:00.
  2. Exact hand-verified 4H EMA20 slope sign & 20-bar high/low range location.
  3. Level side logic on hand examples (against vs behind vs at level, LONG vs SHORT,
     within vs outside 0.3 x expected_range, session-touched vs untouched, causal touch check).
  4. Gate logic (G1, G2, G3) and sealed-window assertion.
  5. Holm m=3 + day-block within-(session, family) permutation placebo sanity check.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/test_mm_context_alignment.py
"""
import os
import sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store
import mm_context_alignment as MCA


def _make_synthetic_minutes(dates, base_px=20000.0, step_per_bar=5.0):
    """Build 1-min bars across full 23h sessions [0, 82800) with 1 bar/minute."""
    rows = []
    px = float(base_px)
    for d in dates:
        for slot in range(6):
            s0 = slot * 14400
            s1 = min(82800, (slot + 1) * 14400)
            for sec in range(s0, s1, 60):
                o = px
                c = px + step_per_bar / 23.0 / 60.0
                h = max(o, c) + 1.0
                l = min(o, c) - 1.0
                rows.append({'date': d, 'sec': sec, 'o': o, 'h': h, 'l': l, 'c': c, 'v': 100})
                px = c
    return pd.DataFrame(rows)


def test_4h_causality_poisoning():
    dates = ['2026-07-06', '2026-07-07', '2026-07-08', '2026-07-09', '2026-07-10']
    mn_clean = _make_synthetic_minutes(dates, base_px=20000.0, step_per_bar=40.0)
    bars_clean = MCA.build_4h_bars(mn_clean)
    close_arr_clean = bars_clean['close_utc_us'].values.astype(np.int64)

    # Fire at 2026-07-09 11:30:00 ET (inside slot 4 [10:00, 14:00))
    # Closed 4H bars must end at 2026-07-09 slot 3 (10:00:00 ET = sec 57600).
    fired_ts = '2026-07-09 11:30:00'
    fired_utc = MCA.fired_at_to_utc_us(fired_ts)
    open_09 = store.session_open_utc_us('2026-07-09')
    res_clean = MCA.compute_4h_features_at_time(bars_clean, close_arr_clean, fired_utc, ref_px=20100.0)
    assert res_clean['n_closed_4h'] == 3 * 6 + 4, f"Expected 22 closed 4H bars, got {res_clean['n_closed_4h']}"
    assert res_clean['last_4h_close_utc_us'] == open_09 + 57600 * 1_000_000

    # Poison: corrupt ALL bars in the unclosed 10:00..14:00 bar (slot 4 on 2026-07-09) and ALL future bars!
    mn_poison = mn_clean.copy()
    mask_future = (mn_poison['date'] > '2026-07-09') | ((mn_poison['date'] == '2026-07-09') & (mn_poison['sec'] >= 57600))
    mn_poison.loc[mask_future, ['o', 'h', 'l', 'c']] += 15000.0
    bars_poison = MCA.build_4h_bars(mn_poison)
    close_arr_poison = bars_poison['close_utc_us'].values.astype(np.int64)
    res_poison = MCA.compute_4h_features_at_time(bars_poison, close_arr_poison, fired_utc, ref_px=20100.0)

    assert res_clean == res_poison, f'Causality leak! clean={res_clean} vs poison={res_poison}'

    # Boundary test: at 09:59:59 slot 3 (06:00..10:00) is UNCLOSED; at 10:00:00 it IS CLOSED
    t_before = MCA.fired_at_to_utc_us('2026-07-09 09:59:59')
    t_exact = MCA.fired_at_to_utc_us('2026-07-09 10:00:00')
    r_before = MCA.compute_4h_features_at_time(bars_clean, close_arr_clean, t_before, ref_px=20100.0)
    r_exact = MCA.compute_4h_features_at_time(bars_clean, close_arr_clean, t_exact, ref_px=20100.0)
    assert r_before['n_closed_4h'] == 21 and r_before['last_4h_close_utc_us'] == open_09 + 43200 * 1_000_000
    assert r_exact['n_closed_4h'] == 22 and r_exact['last_4h_close_utc_us'] == open_09 + 57600 * 1_000_000
    print('PASS test_4h_causality_poisoning')


def test_4h_hand_math():
    # Build 22 synthetic 4H bars directly via 1-min bars with exact closes [100, 101, ..., 121]
    dates = ['2026-07-06', '2026-07-07', '2026-07-08', '2026-07-09']
    rows = []
    bar_idx = 0
    closes = []
    highs = []
    lows = []
    for d in dates:
        for slot in range(6):
            if bar_idx >= 22:
                break
            c_val = 100.0 + bar_idx
            h_val = c_val + 2.0
            l_val = c_val - 2.0
            closes.append(c_val)
            highs.append(h_val)
            lows.append(l_val)
            s0 = slot * 14400
            for k in range(60):
                sec = s0 + k * 60
                rows.append({'date': d, 'sec': sec, 'o': c_val, 'h': h_val, 'l': l_val, 'c': c_val, 'v': 10})
            bar_idx += 1

    mn = pd.DataFrame(rows)
    bars = MCA.build_4h_bars(mn)
    assert len(bars) == 22
    close_arr = bars['close_utc_us'].values.astype(np.int64)
    # Query after all 22 bars closed (bar 21 is 2026-07-09 slot 3, closes 10:00 ET)
    t_q = MCA.fired_at_to_utc_us('2026-07-09 10:05:00')
    f = MCA.compute_4h_features_at_time(bars, close_arr, t_q, ref_px=115.0)

    # Hand EMA20
    alpha = 2.0 / 21.0
    ema = closes[0]
    for c in closes[1:-1]:
        ema = alpha * c + (1.0 - alpha) * ema
    ema_prev = ema
    ema_curr = alpha * closes[-1] + (1.0 - alpha) * ema_prev
    assert abs(f['ema20_4h'] - ema_curr) < 1e-9
    assert abs(f['ema20_4h_slope'] - (ema_curr - ema_prev)) < 1e-9
    assert f['trend_4h_sign'] == 1

    # Hand 20-bar range over bars [2..21]
    lo20 = min(lows[2:22])  # 102 - 2 = 100
    hi20 = max(highs[2:22]) # 121 + 2 = 123
    expected_loc = (115.0 - lo20) / (hi20 - lo20)
    assert abs(f['lo20_4h'] - 100.0) < 1e-9
    assert abs(f['hi20_4h'] - 123.0) < 1e-9
    assert abs(f['loc_4h'] - expected_loc) < 1e-9
    print('PASS test_4h_hand_math')


def test_level_side_logic_hand_examples():
    major = {'PD_HIGH': 20020.0, 'PD_LOW': 19980.0, 'PW_POC': 20050.0}
    scale = 100.0  # 0.3 * scale = 30.0 pts

    # 1. No closed bars yet (untouched). LONG at 20000:
    #    PD_HIGH=20020 (+20, +0.20 range) -> AGAINST (must break)
    #    PD_LOW=19980 (-20, -0.20 range)  -> BEHIND (supporting)
    #    PW_POC=20050 (+50, +0.50 range)  -> outside 0.30
    r_long = MCA.evaluate_untouched_major_levels(20000.0, +1.0, scale, major, None)
    assert r_long['untouched_against'] is True
    assert r_long['untouched_against_name'] == 'PD_HIGH'
    assert abs(r_long['untouched_against_dist_range'] - 0.2) < 1e-6
    assert r_long['untouched_behind'] is True
    assert r_long['untouched_behind_name'] == 'PD_LOW'
    assert abs(r_long['untouched_behind_dist_range'] - (-0.2)) < 1e-6

    # 2. SHORT at 20000: flips sides!
    #    PD_LOW=19980 (+20 toward SHORT) -> AGAINST (must break)
    #    PD_HIGH=20020 (-20 away from SHORT) -> BEHIND
    r_short = MCA.evaluate_untouched_major_levels(20000.0, -1.0, scale, major, None)
    assert r_short['untouched_against'] is True
    assert r_short['untouched_against_name'] == 'PD_LOW'
    assert r_short['untouched_behind'] is True
    assert r_short['untouched_behind_name'] == 'PD_HIGH'

    # 3. Session touch removes PD_HIGH when closed bar [19995, 20025] spans 20020
    mn_closed = pd.DataFrame([{'sec': 600.0, 'h': 20025.0, 'l': 19995.0}])
    r_touched = MCA.evaluate_untouched_major_levels(20000.0, +1.0, scale, major, mn_closed)
    assert r_touched['untouched_against'] is False
    assert r_touched['untouched_behind'] is True  # PD_LOW=19980 still untouched

    # 4. Exact boundary: dist = 0.30 * scale = 30.0 is INCLUDED; 30.25 is EXCLUDED
    r_edge = MCA.evaluate_untouched_major_levels(19990.0, +1.0, scale, {'PD_HIGH': 20020.0}, None)
    assert r_edge['untouched_against'] is True
    r_out = MCA.evaluate_untouched_major_levels(19989.75, +1.0, scale, {'PD_HIGH': 20020.0}, None)
    assert r_out['untouched_against'] is False

    # 5. At-level (ref_px == L) is neither against nor behind (toward_pts == 0)
    r_at = MCA.evaluate_untouched_major_levels(20020.0, +1.0, scale, {'PD_HIGH': 20020.0}, None)
    assert r_at['untouched_against'] is False and r_at['untouched_behind'] is False and r_at['untouched_at'] is True
    print('PASS test_level_side_logic_hand_examples')


def test_end_to_end_compute_context_poisoning():
    """End-to-end compute_context_features check: unclosed 1m touches and future 4H bars never leak into G1/G2/G3."""
    dates = ['2026-07-06', '2026-07-07', '2026-07-08', '2026-07-09']
    mn_clean = _make_synthetic_minutes(dates, base_px=20000.0, step_per_bar=40.0)
    # Set price on 2026-07-09 RTH open (09:30 ET = sec 55800) around 20120, and never touch 20140 before 10:05 ET
    # At 10:05 ET = sec 57900: bar starting at sec 57840 closes at 57900 (<= t_dec); bar at sec 57900 closes at 57960 (> t_dec)
    fires_df = pd.DataFrame([
        {
            'id': 1, 'trade_date': '2026-07-09', 'session_date': '2026-07-09',
            'fired_at': '2026-07-09 10:05:00', 'session': 'RTH',
            'setup_type': 'STOP_SWEEP_LONG', 'direction': 'LONG',
            'price_at_detection': 20145.0, 'entry_zone_low': 20143.0, 'entry_zone_high': 20147.0,
        },
        {
            'id': 2, 'trade_date': '2026-07-09', 'session_date': '2026-07-09',
            'fired_at': '2026-07-09 10:05:00', 'session': 'RTH',
            'setup_type': 'STOP_SWEEP_SHORT', 'direction': 'SHORT',
            'price_at_detection': 20145.0, 'entry_zone_low': 20143.0, 'entry_zone_high': 20147.0,
        },
    ])
    lp_df = pd.DataFrame([
        {'trade_date': '2026-07-09', 'level_name': 'PD_HIGH', 'price': 20160.0, 'category': 'PRIOR_DAY'},
        {'trade_date': '2026-07-09', 'level_name': 'PD_LOW', 'price': 20050.0, 'category': 'PRIOR_DAY'},
        {'trade_date': '2026-07-09', 'level_name': 'PW_POC', 'price': 20110.0, 'category': 'WEEKLY'},
    ])
    dvl_df = pd.DataFrame(columns=['trade_date', 'poc', 'vah', 'val', 'session_high', 'session_low', 'session_close'])
    acd_df = pd.DataFrame(columns=['trade_date', 'or_high', 'or_low'])
    h3_df = pd.DataFrame([
        {'id': 1, 'date': '2026-07-09', 'forecast_range_pts': 150.0},
        {'id': 2, 'date': '2026-07-09', 'forecast_range_pts': 150.0},
    ])

    ctx_clean = MCA.compute_context_features(fires_df, mn_clean, lp_df, dvl_df, acd_df, h3_df)

    # Poison 1-min bar at sec=57900 (closes at 57960 > 57900) to touch PD_HIGH=20140 and corrupt slot 4/5 4H bars
    mn_poison = mn_clean.copy()
    mask_unclosed = (mn_poison['date'] == '2026-07-09') & (mn_poison['sec'] >= 57900)
    mn_poison.loc[mask_unclosed, 'h'] = 25000.0
    mn_poison.loc[mask_unclosed, 'l'] = 15000.0
    mn_poison.loc[mask_unclosed, 'c'] = 25000.0
    ctx_poison = MCA.compute_context_features(fires_df, mn_poison, lp_df, dvl_df, acd_df, h3_df)

    pd.testing.assert_frame_equal(ctx_clean, ctx_poison)
    # Rising synthetic series -> trend_4h_sign == +1 -> LONG G1_take=True, SHORT G1_take=False
    assert bool(ctx_clean.loc[0, 'G1_take']) is True
    assert bool(ctx_clean.loc[1, 'G1_take']) is False
    # LONG has untouched PD_HIGH=20160 (+15 pts <= 0.3 * 150 = 45) -> G3_take=False (skip)
    assert bool(ctx_clean.loc[0, 'G3_take']) is False
    # SHORT has untouched PW_POC=20110 (+35 pts toward SHORT <= 45) -> G3_take=False (skip)
    assert bool(ctx_clean.loc[1, 'G3_take']) is False
    print('PASS test_end_to_end_compute_context_poisoning')


def test_gate_rules_and_sealed_assert():
    # Verify sealed window assertion catches any date in 2025-05-17..2026-06-14
    try:
        MCA.assert_no_sealed(['2026-06-14'], label='test')
        raise AssertionError('Expected RuntimeError for sealed date 2026-06-14')
    except RuntimeError as e:
        assert 'Sealed window violation' in str(e)

    # Verify Holm m=3 + placebo + verdict logic on synthetic strong signal vs null
    rng = np.random.default_rng(42)
    dates = [f'2026-07-{10 + i:02d}' for i in range(20)] + [f'2026-10-{14 + i:02d}' for i in range(20)]
    rows = []
    for i, d in enumerate(dates):
        for fam in ('FAM_A', 'FAM_B'):
            # G1_take true gets +100, false gets -100 -> huge true lift
            g1 = bool(i % 2 == 0)
            y = (100.0 if g1 else -100.0) + float(rng.normal(0, 5))
            rows.append({
                'id': len(rows) + 1,
                'session_date': d,
                'fired_at': f'{d} 10:00:00',
                'session': 'RTH',
                'mm_family': fam,
                'direction': 'LONG',
                'dollars_S': y,
                'G1_take': g1,
                'G2_take': bool(rng.random() < 0.5),
                'G3_take': True,
            })
    df = pd.DataFrame(rows)
    # Add extra variable-count day in FAM_A (m_dest=6 vs m_src=1..2) to exercise uneven day-block placebo tiling
    for k in range(5):
        rows.append({
            'id': len(rows) + 1,
            'session_date': dates[0],
            'fired_at': f'{dates[0]} 11:{10 + k:02d}:00',
            'session': 'RTH',
            'mm_family': 'FAM_A',
            'direction': 'LONG',
            'dollars_S': 100.0 + float(rng.normal(0, 5)),
            'G1_take': True,
            'G2_take': bool(k % 2 == 0),
            'G3_take': True,
        })
    df = pd.DataFrame(rows)
    res = MCA.evaluate_cohort(df, pnl_col='dollars_S', include_placebo=True, include_direction_split=False)
    assert res['holm_m3_portfolio_lift']['G1']['holds_up'] is True
    assert res['holm_m3_portfolio_lift']['G2']['holds_up'] is False
    assert res['holm_m3_portfolio_lift']['G3']['holds_up'] is False
    print('PASS test_gate_rules_and_sealed_assert')


if __name__ == '__main__':
    test_4h_causality_poisoning()
    test_4h_hand_math()
    test_level_side_logic_hand_examples()
    test_end_to_end_compute_context_poisoning()
    test_gate_rules_and_sealed_assert()
    print('ALL J22 TESTS PASSED')
