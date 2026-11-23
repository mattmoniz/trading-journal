"""Unit, hand-traced tick, causality, and statistical tests for scripts/fire_sim/limit_vs_market_entry.py (Job J28).

Tests:
  1. Hand-traced fire: limit fills by conservative 1-tick trade-through (touch alone does NOT fill;
     1-tick through fills at limit price, NOT improved price, then hits target).
  2. Hand-traced fire: limit never fills because setup stop level is traded first (cancelled, $0),
     including when price is already at/beyond stop at order placement time.
  3. Hand-traced fire: limit cancelled at setup expiry (unfilled, $0).
  4. Hand-traced fire: L2 cancels at 5 minutes (300 s after placement) if unfilled, while L1 rests
     to fill later; AND L2 fills if trade-through occurs within 5 minutes and exits at setup target
     even after 5 minutes.
  5. Sealed-window assertion rejects 2025-05-17..2026-06-14; blind SIM_FORWARD_TEST rows excluded.
  6. Look is logged BEFORE outcome columns (dollars_LIVE) are read, and Holm/holds_up requires
     H1 lift > 0 AND H2 lift > 0 AND Holm-adjusted 95% LB > 0.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/test_limit_entries.py
"""
import os
import sys
import tempfile
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = ROOT if os.path.exists(os.path.join(ROOT, '.env')) else '/home/mmoniz/trading-journal'
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import limit_vs_market_entry as LME


def test_hand_traced_limit_trade_through_fill():
    """Touch at exact limit does NOT fill; 1-tick trade-through fills at limit price and hits target."""
    # LONG limit=20000.0, stop=19980.0, t1=20020.0, t_dec=0, delay=90s -> t_place=90s
    # t=90: 20002.0 (above limit)
    # t=120: 20000.0 (exact touch -> must NOT fill under conservative 1-tick through)
    # t=150: 19999.75 (1 tick through -> FILLS at limit 20000.0, NOT 19999.75!)
    # t=200: 20020.0 (exact target touch -> must NOT exit yet, needs 1-tick through = 20020.25)
    # t=220: 20020.25 -> TARGET_HIT at 20020.0 -> (20020 - 20000)*2 - 2 = +$38.00
    sec = np.array([0.0, 90.0, 120.0, 150.0, 200.0, 220.0, 500.0], dtype=float)
    px = np.array([20005.0, 20002.0, 20000.0, 19999.75, 20020.0, 20020.25, 20025.0], dtype=float)
    r = LME.simulate_limit_fire(
        sec, px, t_dec=0.0, t_close=600.0, side=+1,
        entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=20020.0,
        delay_s=90.0, cancel_after_s=None,
    )
    assert r['filled'] is True, r
    assert r['entry'] == 20000.0, r
    assert r['t_entry'] == 150.0, r
    assert r['outcome'] == 'TARGET_HIT', r
    assert r['exit'] == 20020.0, r
    assert r['dollars'] == 38.0, r

    # Verify exact-touch-only (no 19999.75) stays unfilled
    px_touch_only = np.array([20005.0, 20002.0, 20000.0, 20001.0, 20020.25, 20025.0, 20025.0], dtype=float)
    r_no = LME.simulate_limit_fire(
        sec, px_touch_only, t_dec=0.0, t_close=600.0, side=+1,
        entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=20020.0,
        delay_s=90.0, cancel_after_s=None,
    )
    assert r_no['filled'] is False and r_no['dollars'] == 0.0, r_no

    # SHORT side check: limit=20000.0, needs >= 20000.25 to fill, fill price=20000.0, t1=19980.0 (needs <= 19979.75)
    sec_s = np.array([0.0, 90.0, 120.0, 150.0, 220.0], dtype=float)
    px_s = np.array([19995.0, 19998.0, 20000.0, 20000.25, 19979.75], dtype=float)
    r_s = LME.simulate_limit_fire(
        sec_s, px_s, t_dec=0.0, t_close=600.0, side=-1,
        entry_lo=20000.0, entry_hi=20000.0, stop=20020.0, t1=19980.0,
        delay_s=90.0, cancel_after_s=None,
    )
    assert r_s['filled'] is True and r_s['entry'] == 20000.0 and r_s['dollars'] == 38.0, r_s
    print('PASS test_hand_traced_limit_trade_through_fill')


def test_hand_traced_stop_hit_first_cancels():
    """Never fills when stop level trades at/before fill (including gap or pre-stopped at placement)."""
    # Case A: SHORT limit=20000, stop=20020; at t=90 price is already 20022 (past stop!) -> cancel, no trade
    sec = np.array([0.0, 90.0, 150.0, 200.0], dtype=float)
    px = np.array([19998.0, 20022.0, 19990.0, 19980.0], dtype=float)
    r_a = LME.simulate_limit_fire(
        sec, px, t_dec=0.0, t_close=600.0, side=-1,
        entry_lo=20000.0, entry_hi=20000.0, stop=20020.0, t1=19980.0,
        delay_s=90.0, cancel_after_s=None,
    )
    assert r_a['filled'] is False and r_a['dollars'] == 0.0 and r_a['cancel_reason'] == 'STOP_BEFORE_FILL', r_a

    # Case B: LONG limit=20000, stop=19980; price at t=90 is 20005, then gaps straight to 19980 at t=120 -> cancel
    px_b = np.array([20005.0, 20005.0, 19980.0, 20030.0], dtype=float)
    r_b = LME.simulate_limit_fire(
        sec, px_b, t_dec=0.0, t_close=600.0, side=+1,
        entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=20020.0,
        delay_s=90.0, cancel_after_s=None,
    )
    assert r_b['filled'] is False and r_b['dollars'] == 0.0 and r_b['cancel_reason'] == 'STOP_BEFORE_FILL', r_b
    print('PASS test_hand_traced_stop_hit_first_cancels')


def test_hand_traced_cancelled_at_expiry():
    """Resting limit that never hits trade-through before t_close is cancelled at expiry ($0)."""
    sec = np.array([0.0, 90.0, 200.0, 500.0, 600.0, 610.0], dtype=float)
    px = np.array([20002.0, 20004.0, 20008.0, 20001.0, 19995.0, 20025.0], dtype=float)
    # Note: at t=600 (= t_close), price is 19995.0, but resting window is strictly < t_close!
    r = LME.simulate_limit_fire(
        sec, px, t_dec=0.0, t_close=600.0, side=+1,
        entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=20020.0,
        delay_s=90.0, cancel_after_s=None,
    )
    assert r['filled'] is False and r['dollars'] == 0.0 and r['cancel_reason'] == 'EXPIRY', r
    print('PASS test_hand_traced_cancelled_at_expiry')


def test_hand_traced_l2_5min_cancel():
    """L2 cancels 300 s after placement (t_dec + delay_s + 300), while L1 fills later; also fills <300s run past 300s."""
    # Placement at t = 0 + 90 = 90s. L2 deadline = 90 + 300 = 390s.
    # Case A: trade-through happens at t=400s (> 390s) -> L2 misses ($0, TIMEOUT_5M), L1 fills and hits target at t=500 (+$38)
    sec_a = np.array([0.0, 90.0, 380.0, 400.0, 500.0, 600.0], dtype=float)
    px_a = np.array([20005.0, 20005.0, 20002.0, 19999.75, 20020.25, 20021.0], dtype=float)
    r_l1 = LME.simulate_limit_fire(
        sec_a, px_a, t_dec=0.0, t_close=1200.0, side=+1,
        entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=20020.0,
        delay_s=90.0, cancel_after_s=None,
    )
    r_l2 = LME.simulate_limit_fire(
        sec_a, px_a, t_dec=0.0, t_close=1200.0, side=+1,
        entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=20020.0,
        delay_s=90.0, cancel_after_s=300.0,
    )
    assert r_l1['filled'] is True and r_l1['dollars'] == 38.0, r_l1
    assert r_l2['filled'] is False and r_l2['dollars'] == 0.0 and r_l2['cancel_reason'] == 'TIMEOUT_5M', r_l2

    # Case B: trade-through happens at t=389s (< 390s) -> L2 fills and runs past 390s to hit target at t=500s!
    sec_b = np.array([0.0, 90.0, 389.0, 500.0, 600.0], dtype=float)
    px_b = np.array([20005.0, 20005.0, 19999.75, 20020.25, 20021.0], dtype=float)
    r_l2_b = LME.simulate_limit_fire(
        sec_b, px_b, t_dec=0.0, t_close=1200.0, side=+1,
        entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=20020.0,
        delay_s=90.0, cancel_after_s=300.0,
    )
    assert r_l2_b['filled'] is True and r_l2_b['t_entry'] == 389.0 and r_l2_b['dollars'] == 38.0, r_l2_b
    print('PASS test_hand_traced_l2_5min_cancel')


def test_sealed_blind_look_order_and_holm():
    """Verify sealed-window guard, blind SIM_FORWARD_TEST masking, look logged before outcomes, and Holm holds_up."""
    try:
        LME.assert_no_sealed(['2026-07-10', '2026-06-14'], label='test')
        raise AssertionError('Expected sealed window assertion to raise')
    except RuntimeError as e:
        assert 'Sealed window violation' in str(e)

    # Verify look logging happens strictly BEFORE pd.read_parquet(sim_path)
    with tempfile.TemporaryDirectory() as tmp:
        fires_p = os.path.join(tmp, 'fires.parquet')
        sim_p = os.path.join(tmp, 'sim.parquet')
        lag_p = os.path.join(tmp, 'lag.json')

        # Build 2 synthetic days (2026-11-16, 2026-11-17) with real ticks + 1 blind SIM_FORWARD_TEST row
        rows_f = [
            {
                'id': 1, 'trade_date': '2026-11-16', 'session_date': '2026-11-16',
                'fired_at': '2026-11-16 10:00:00', 'expires_at': '2026-11-16 11:00:00',
                'create_lag_min': 1.0, 'setup_type': 'FAILED_SWEEP_REVERSAL_LONG', 'origin_status': 'SHADOW',
                'is_cluster_primary': True, 'pass_real': True, 'pass_mtm': True,
                'bet_class': 'MARKET_MECHANICS', 'strategy_family': 'FAILED_SWEEP_REVERSAL', 'base_level': 'FAILED_SWEEP_REVERSAL',
                'kind': 'MARKET_MECHANICS', 'direction': 'LONG', 'is_long': 1,
                'entry_zone_low': 25000.0, 'entry_zone_high': 25000.0,
                'stop_level': 24970.0, 't1_level': 25030.0, 'price_at_detection': 25000.0,
                'session': 'RTH', 'entry_kind': 'INSIDE',
                'is_sim_forward': False, 'sim_forward_added_date': None,
                'sim_forward_read_at': np.nan, 'sim_forward_prereg': None,
                'sim_exit_model': 'STOP_TARGET_EXPIRY',
            },
            {
                'id': 2, 'trade_date': '2026-11-16', 'session_date': '2026-11-16',
                'fired_at': '2026-11-16 10:05:00', 'expires_at': '2026-11-16 11:05:00',
                'create_lag_min': 1.0, 'setup_type': 'STOP_SWEEP_LONG', 'origin_status': 'ACTIVE',
                'is_cluster_primary': True, 'pass_real': True, 'pass_mtm': True,
                'bet_class': 'MARKET_MECHANICS', 'strategy_family': 'STOP_SWEEP', 'base_level': 'STOP_SWEEP',
                'kind': 'MARKET_MECHANICS', 'direction': 'LONG', 'is_long': 1,
                'entry_zone_low': 25000.0, 'entry_zone_high': 25000.0,
                'stop_level': 24970.0, 't1_level': 25030.0, 'price_at_detection': 25000.0,
                'session': 'RTH', 'entry_kind': 'INSIDE',
                'is_sim_forward': True, 'sim_forward_added_date': '2026-11-12',
                'sim_forward_read_at': 60, 'sim_forward_prereg': 'A30',
                'sim_exit_model': 'STOP_TARGET_EXPIRY',
            },
        ]
        pd.DataFrame(rows_f).to_parquet(fires_p, index=False)
        pd.DataFrame([
            {'id': 1, 'session_date': '2026-11-16', 'dollars_LIVE': 10.0, 'filled_LIVE': True, 'delay_s_LIVE': 90.19, 'outcome_LIVE': 'TARGET_HIT', 'fill_mode_LIVE': 'IMMEDIATE'},
            {'id': 2, 'session_date': '2026-11-16', 'dollars_LIVE': -999.0, 'filled_LIVE': True, 'delay_s_LIVE': 90.19, 'outcome_LIVE': 'STOP_HIT', 'fill_mode_LIVE': 'IMMEDIATE'},
        ]).to_parquet(sim_p, index=False)

        pop, blind_mm, _ = LME.load_outcome_blind_population(fires_p, sim1_exclusions=(set(), ()))
        assert len(pop) == 1 and int(pop['id'].iloc[0]) == 1, pop

        # Spy on execution order: log_explore_look MUST run before pd.read_parquet(sim_p)
        events = []
        orig_log = LME.log_explore_look
        orig_read = pd.read_parquet

        def spy_log(m, fams):
            events.append(('log_look', m))
            return 999999

        def spy_read(path, *args, **kwargs):
            if os.path.abspath(str(path)) == os.path.abspath(sim_p):
                events.append(('read_outcomes', str(path)))
                assert ('log_look', 0) in events, f'Outcome parquet read BEFORE log_look: {events}'
            return orig_read(path, *args, **kwargs)

        import json as _json
        with open(lag_p, 'w') as f:
            _json.dump({'minFamilyN': 10, 'by_source': {'acd': {'n': 50, 'p50': 90.19}, 'sidecar': {'n': 50, 'p50': 11.64}}, 'families': {}}, f)

        LME.log_explore_look = spy_log
        pd.read_parquet = spy_read
        try:
            res_out = LME.run_study(
                sim_path=sim_p, fires_path=fires_p, frozen_lag_path=lag_p,
                out_json=None, out_md=None, require_look=True, sim1_exclusions=(set(), ()),
            )
        finally:
            LME.log_explore_look = orig_log
            pd.read_parquet = orig_read

        assert events[0][0] == 'log_look' and events[1][0] == 'read_outcomes', events
        assert res_out['look']['id'] == 999999

    # Test Holm holds_up gate: Fam1 wins in BOTH H1 & H2 (+20), Fam2 wins only H1 (+30 H1, -5 H2) -> only Fam1 holds up
    rng = np.random.default_rng(20261123)
    syn_rows = []
    h1_days = [f'2026-07-{10 + i:02d}' for i in range(25)]
    h2_days = [f'2026-10-{14 + i:02d}' for i in range(25)]
    fid = 1
    for period, days in (('H1', h1_days), ('H2', h2_days)):
        for d in days:
            # Fam1: consistent +20 lift on L1, 0 on L2
            syn_rows.append({
                'id': fid, 'session_date': d, 'session': 'RTH', 'mm_family': 'FAM_A',
                'delay_s_frozen': 90.19,
                'dollars_M0': 10.0, 'filled_M0': True,
                'dollars_L1': 30.0 + float(rng.normal(0, 1)), 'filled_L1': True, 'cancel_L1': 'FILLED',
                'dollars_L2': 10.0 + float(rng.normal(0, 1)), 'filled_L2': True, 'cancel_L2': 'FILLED',
            })
            fid += 1
            # Fam2: +30 in H1, -5 in H2 (fails H2 > 0 even if pooled > 0)
            l1_v = (40.0 if period == 'H1' else 5.0) + float(rng.normal(0, 1))
            syn_rows.append({
                'id': fid, 'session_date': d, 'session': 'RTH', 'mm_family': 'FAM_B',
                'delay_s_frozen': 90.19,
                'dollars_M0': 10.0, 'filled_M0': True,
                'dollars_L1': l1_v, 'filled_L1': True, 'cancel_L1': 'FILLED',
                'dollars_L2': 10.0, 'filled_L2': True, 'cancel_L2': 'FILLED',
            })
            fid += 1
    coh_res = LME.evaluate_cohort(pd.DataFrame(syn_rows), 'test_coh')
    assert coh_res['holm']['m'] == 4, coh_res['holm']
    by_key = {(r['label'], r['arm']): r for r in coh_res['holm']['results']}
    assert by_key[('FAM_A|RTH', 'L1')]['holds_up'] is True, by_key[('FAM_A|RTH', 'L1')]
    assert by_key[('FAM_B|RTH', 'L1')]['holds_up'] is False, by_key[('FAM_B|RTH', 'L1')]
    print('PASS test_sealed_blind_look_order_and_holm')


if __name__ == '__main__':
    test_hand_traced_limit_trade_through_fill()
    test_hand_traced_stop_hit_first_cancels()
    test_hand_traced_cancelled_at_expiry()
    test_hand_traced_l2_5min_cancel()
    test_sealed_blind_look_order_and_holm()
    print('ALL J28 LIMIT ENTRY TESTS PASSED')
