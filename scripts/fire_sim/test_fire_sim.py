"""Unit and integration tests for scripts/msm/fire_sim.py and scripts/fire_sim/.
Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/test_fire_sim.py
"""
import os
import sys
import json
import tempfile
import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
FS_DIR = os.path.join(ROOT, 'scripts', 'fire_sim')
for d in (MSM_DIR, FS_DIR):
    if d not in sys.path:
        sys.path.insert(0, d)

import store
import fills
from fire_sim import (
    simulate_fire, simulate_timed_fire, simulate_volbar_timed_fire,
    simulate_runner_fire, simulate_runner_plain, simulate_runner_snap,
    RUNNER_PLAIN, RUNNER_SNAP, GLOBEX_CLOSE_S,
)
from labels_head3 import simulate_setup, _session_sec
from simulate_fires import run_sim, backfill_live_band, parse_bands_arg, load_lag_classification
from leaderboard import (
    build_leaderboard, leaderboard_as_of, load_sim_forward_test, load_setup_classification,
    compute_hierarchical_eb, compute_market_mechanics_eb, _eb_shrink,
)
from cum_pnl import build_cum_pnl
import level_context as LC
import level_reportcard as LRC
import globex_exit_variants as GEV
import globex_targets_vacuum as GTV

ZERO = fills.Band('ZERO', 0.0, 0, 0, 1)
ok = 0


def check(name, cond, msg=''):
    global ok
    assert cond, f'{name} FAILED: {msg}'
    ok += 1


def test_globex_hand_traced():
    sec = np.arange(0.0, 84000.0, 10.0)
    base = np.full(len(sec), 20000.0)
    t_dec = 3600.0  # 19:00 ET
    t_close = 21600.0  # 00:00 ET

    # 1) Globex target hit (LONG, ZERO band)
    p = base.copy()
    p[sec >= 4000.0] = 20015.25  # 1-tick through 20015.0
    r = simulate_fire(sec, p, t_dec, t_close, +1, 19999.0, 20001.0, 19990.0, 20015.0, ZERO, rth=False)
    check('gbx_target', r['filled'] and r['outcome'] == 'TARGET_HIT' and r['dollars'] == 28.0, r)

    # 2) Globex stop with STRESS band (4-tick Globex slip = 1.00 pt, vs 3-tick RTH slip = 0.75 pt)
    p = base.copy()
    p[sec >= 3700.0] = 20000.0
    p[sec >= 4000.0] = 19990.0
    r = simulate_fire(sec, p, t_dec, t_close, +1, 19999.0, 20001.0, 19990.0, 20015.0, fills.STRESS, rth=False)
    # entry = 20000 + 1.0 = 20001.0; exit = 19990 - 1.0 = 19989.0; dollars = (19989 - 20001)*2 - 2 = -26.0
    check('gbx_stop_stress_slip', r['filled'] and r['outcome'] == 'STOP_HIT' and r['entry'] == 20001.0 and r['exit'] == 19989.0 and r['dollars'] == -26.0, r)

    # 3) Globex expiry capped at 17:00 ET (GLOBEX_CLOSE_S = 82800.0)
    p = base.copy()
    p[sec >= GLOBEX_CLOSE_S] = 20004.0
    r = simulate_fire(sec, p, 80000.0, GLOBEX_CLOSE_S, +1, 19999.0, 20001.0, 19990.0, 20020.0, ZERO, rth=False)
    check('gbx_expiry_1700', r['filled'] and r['outcome'] == 'TIME_EXPIRED' and r['t_exit'] == GLOBEX_CLOSE_S and r['exit'] == 20004.0, r)

    # 4) Globex gap stop (SHORT, gap past stop 20010 to 20025 -> fills at 20025 + slip)
    p = base.copy()
    p[sec >= 4000.0] = 20025.0
    r = simulate_fire(sec, p, t_dec, t_close, -1, 19999.0, 20001.0, 20010.0, 19980.0, fills.REALISTIC, rth=False)
    check('gbx_gap_stop', r['filled'] and r['outcome'] == 'STOP_HIT' and r['entry'] == 19999.75 and r['exit'] == 20025.25, r)


def test_labels_head3_bit_identical():
    setups_path = os.path.join(ROOT, 'scratch', 'msm', 'head3', 'setups_rth.parquet')
    labels_path = os.path.join(ROOT, 'scratch', 'msm', 'head3', 'labels_head3_rth.parquet')
    setups = pd.read_parquet(setups_path)
    want = pd.read_parquet(labels_path).sort_values('id').reset_index(drop=True)

    rows = []
    for d, g in setups.groupby('date', sort=True):
        s = store.load_session(d, 'NQ')
        if s is None or len(s) == 0:
            continue
        sec = s['sec'].values
        px = s['price'].values
        open18 = pd.Timestamp(d) - pd.Timedelta(hours=6)
        for r in g.itertuples():
            t_dec = _session_sec(r.fired_at, open18)
            t_exp = _session_sec(r.expires_at, open18)
            side = 1 if int(r.is_long) == 1 else -1
            res_r = simulate_setup(sec, px, t_dec, t_exp, side, float(r.entry_zone_low), float(r.entry_zone_high), float(r.stop_level), float(r.t1_level), fills.REALISTIC, rth=True)
            res_s = simulate_setup(sec, px, t_dec, t_exp, side, float(r.entry_zone_low), float(r.entry_zone_high), float(r.stop_level), float(r.t1_level), fills.STRESS, rth=True)
            rows.append({'id': int(r.id), 'outcome_R': res_r['outcome'], 'dollars_R': float(res_r['dollars']), 'dollars_S': float(res_s['dollars'])})

    got = pd.DataFrame(rows).sort_values('id').reset_index(drop=True)
    check('head3_len', len(got) == len(want), f'{len(got)} vs {len(want)}')
    check('head3_ids', np.array_equal(got['id'].values, want['id'].values), 'id mismatch')
    check('head3_outcome_R', np.array_equal(got['outcome_R'].values, want['outcome_R'].values), 'outcome_R mismatch')
    check('head3_dollars_R', np.array_equal(got['dollars_R'].values, want['dollars_R'].values), 'dollars_R bit-identity mismatch')
    check('head3_dollars_S', np.array_equal(got['dollars_S'].values, want['dollars_S'].values), 'dollars_S bit-identity mismatch')


def test_watermark_idempotency():
    with tempfile.TemporaryDirectory() as tmp:
        fires_p = os.path.join(tmp, 'fires.parquet')
        out_p = os.path.join(tmp, 'out.parquet')
        wm_p = os.path.join(tmp, 'wm.txt')
        df = pd.DataFrame([
            dict(
                id=900001, trade_date='2026-11-16', session_date='2026-11-16',
                fired_at='2026-11-16 10:00:00', expires_at='2026-11-16 11:00:00',
                create_lag_min=0.1, setup_type='TEST_A', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, pass_mtm=True,
                bet_class='VALUE_FADE', strategy_family='MEAN_REVERSION', base_level='TEST',
                direction='LONG', is_long=1, entry_zone_low=25000.0, entry_zone_high=25005.0,
                stop_level=24980.0, t1_level=25025.0, price_at_detection=25002.0,
                session='RTH', entry_kind='INSIDE', is_sim_forward=False,
                sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            ),
            dict(
                id=900002, trade_date='2026-11-17', session_date='2026-11-17',
                fired_at='2026-11-17 10:00:00', expires_at='2026-11-17 11:00:00',
                create_lag_min=0.1, setup_type='TEST_A', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, pass_mtm=True,
                bet_class='VALUE_FADE', strategy_family='MEAN_REVERSION', base_level='TEST',
                direction='LONG', is_long=1, entry_zone_low=25000.0, entry_zone_high=25005.0,
                stop_level=24980.0, t1_level=25025.0, price_at_detection=25002.0,
                session='RTH', entry_kind='INSIDE', is_sim_forward=False,
                sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            ),
        ])
        df.to_parquet(fires_p, index=False)

        r1 = run_sim(fires_p, out_p, wm_p, backfill_from='2026-11-16', log_look=False, bands=('R', 'S'))
        check('wm_r1_rows', r1['simulated_rows'] == 2 and r1['watermark'] == '2026-11-17', r1)

        # Incremental run should find 0 new sessions
        r2 = run_sim(fires_p, out_p, wm_p, backfill_from=None, log_look=False, bands=('R', 'S'))
        check('wm_r2_noop', r2['simulated_rows'] == 0 and r2['watermark'] == '2026-11-17', r2)

        # Re-running backfill from 2026-11-16 must be idempotent (still 2 rows, identical dollars)
        d1 = pd.read_parquet(out_p)
        r3 = run_sim(fires_p, out_p, wm_p, backfill_from='2026-11-16', log_look=False, bands=('R', 'S'))
        d3 = pd.read_parquet(out_p)
        check('wm_r3_idemp', len(d3) == 2 and np.array_equal(d1['dollars_R'].values, d3['dollars_R'].values), r3)


def test_blind_mask_and_shrinkage():
    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        rows = []
        rng = np.random.default_rng(42)

        # Blind SIM_FORWARD_TEST type with extreme forward P&L (+9999.0) on 2026-11-13 (>= addedDate 2026-11-12)
        for i in range(5):
            rows.append(dict(
                id=1000 + i, trade_date='2026-11-13', session_date='2026-11-13',
                fired_at='2026-11-13 10:00:00', create_lag_min=0.1,
                setup_type='IB_HIGH_FADE_SHORT', origin_status='ACTIVE',
                is_cluster_primary=True, pass_real=True, valid_geometry=True,
                bet_class='VALUE_FADE', base_level='IB_HIGH', session='RTH', entry_kind='INSIDE',
                is_sim_forward=True, sim_forward_added_date='2026-11-12', sim_forward_read_at=60, sim_forward_prereg='A30',
                filled_R=True, dollars_R=9999.0,
            ))

        # 300-trade setup with mean ~ +20 across 60 days
        for i in range(300):
            d = f'2026-08-{(i % 20) + 1:02d}' if i < 150 else f'2026-09-{(i % 20) + 1:02d}'
            rows.append(dict(
                id=2000 + i, trade_date=d, session_date=d,
                fired_at=f'{d} 10:00:00', create_lag_min=0.1,
                setup_type='BIG_SETUP_300', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, valid_geometry=True,
                bet_class='VALUE_FADE', base_level='PD_VAH', session='RTH', entry_kind='INSIDE',
                is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                filled_R=True, dollars_R=20.0 + float(rng.normal(0, 15.0)),
            ))

        # 3-trade setup in same parent with extreme raw mean +200 across 3 days (noisy)
        for i, val in enumerate([100.0, 200.0, 300.0]):
            d = f'2026-09-{i + 1:02d}'
            rows.append(dict(
                id=3000 + i, trade_date=d, session_date=d,
                fired_at=f'{d} 10:00:00', create_lag_min=0.1,
                setup_type='TINY_SETUP_3', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, valid_geometry=True,
                bet_class='VALUE_FADE', base_level='PD_VAH', session='RTH', entry_kind='INSIDE',
                is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                filled_R=True, dollars_R=val,
            ))

        # Extra setup in another base level so tau2_level & tau2_setup are well-posed
        for i in range(60):
            d = f'2026-08-{(i % 20) + 1:02d}'
            rows.append(dict(
                id=4000 + i, trade_date=d, session_date=d,
                fired_at=f'{d} 10:00:00', create_lag_min=0.1,
                setup_type='OTHER_SETUP_60', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, valid_geometry=True,
                bet_class='VALUE_FADE', base_level='PD_VAL', session='RTH', entry_kind='INSIDE',
                is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                sim_exit_model='STOP_TARGET_EXPIRY',
                filled_R=True, dollars_R=-15.0 + float(rng.normal(0, 10.0)),
            ))

        # Non-simulable TIMEOUT_DESIGNED and PLACEHOLDER_TARGET rows with extreme P&L (-5000 / +5000)
        # Must be EXCLUDED from every leaderboard statistic and listed in excluded_non_simulable.
        for i in range(4):
            d = f'2026-09-{(i % 4) + 1:02d}'
            rows.append(dict(
                id=5000 + i, trade_date=d, session_date=d,
                fired_at=f'{d} 10:00:00', create_lag_min=0.1,
                setup_type='AMT_TELL_LONG', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, valid_geometry=True,
                bet_class='UNCLASSIFIED', base_level='AMT_TELL', session='RTH', entry_kind='INSIDE',
                is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                sim_exit_model='TIMEOUT_DESIGNED',
                filled_R=True, dollars_R=-5000.0,
            ))
        for i in range(3):
            d = f'2026-09-{(i % 3) + 1:02d}'
            rows.append(dict(
                id=5100 + i, trade_date=d, session_date=d,
                fired_at=f'{d} 19:00:00', create_lag_min=0.1,
                setup_type='HUGE_PLACEHOLDER_LONG', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, valid_geometry=True,
                bet_class='UNCLASSIFIED', base_level='HUGE_PLACEHOLDER', session='GLOBEX', entry_kind='INSIDE',
                is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                sim_exit_model='PLACEHOLDER_TARGET',
                filled_R=True, dollars_R=5000.0,
            ))

        # Mock live_gap.json where median_gap != mean_gap to verify BOTH sign (+) and median usage
        gap_p = os.path.join(tmp, 'live_gap.json')
        mock_gap = {
            'overall': {'n': 100, 'mean_gap': 50.0, 'median_gap': 2.5},
            'by_session': {'RTH': {'n': 100, 'mean_gap': 50.0, 'median_gap': 2.5}},
            'by_session_entry_kind': {'RTH|market-like': {'n': 100, 'mean_gap': 50.0, 'median_gap': 2.5}},
        }
        with open(gap_p, 'w') as gf:
            json.dump(mock_gap, gf)

        pd.DataFrame(rows).to_parquet(sim_p, index=False)
        lb = build_leaderboard(sim_p, live_gap_path=gap_p)

        # Blind mask + all 12 SIM_FORWARD_TEST streams always listed
        setup_names = {s['setup_type'] for s in lb['all']['setups']}
        check('blind_excluded_from_setups', 'IB_HIGH_FADE_SHORT' not in setup_names, setup_names)
        reg_names = {st for st, _ in load_sim_forward_test()}
        # was a literal 12; the registry grew to 13 (cv-129). Compare against the live SIM_FORWARD_TEST registry, never a hand-typed count.
        check('blind_streams_always_match_registry', len(reg_names) >= 12 and len(lb['blind_streams']) == len(reg_names), (len(lb['blind_streams']), len(reg_names)))
        by_blind = {b['setup_type']: b for b in lb['blind_streams']}
        check('blind_all_names_present', set(by_blind.keys()) == reg_names, set(by_blind.keys()) ^ reg_names)
        check('blind_counts_only_5_and_0', by_blind['IB_HIGH_FADE_SHORT']['forward_fires'] == 5 and by_blind['STOP_SWEEP_LONG']['forward_fires'] == 0, by_blind)
        check('blind_no_pnl_fields', all('dollars' not in k and 'pnl' not in k for b in lb['blind_streams'] for k in b.keys()), lb['blind_streams'][0])
        check('blind_no_9999_leak', lb['all']['grand_mean'] < 50.0, lb['all']['grand_mean'])

        # Non-simulable exclusion checks (TIMEOUT_DESIGNED + PLACEHOLDER_TARGET)
        check('nonsim_excluded_all', 'AMT_TELL_LONG' not in setup_names and 'HUGE_PLACEHOLDER_LONG' not in setup_names, setup_names)
        check('nonsim_excluded_globex_empty', lb['globex']['n_fires'] == 0 and lb['globex']['n_setups'] == 0, lb['globex'])
        check('nonsim_excluded_rth_clean', lb['rth']['n_fires'] == 363 and lb['all']['n_fires'] == 363, lb['counts'])
        excl_map = {(e['setup_type'], e['sim_exit_model']): e['n'] for e in lb['excluded_non_simulable']}
        check('nonsim_listed_counts', excl_map == {('AMT_TELL_LONG', 'TIMEOUT_DESIGNED'): 4, ('HUGE_PLACEHOLDER_LONG', 'PLACEHOLDER_TARGET'): 3}, excl_map)

        # Family raw day-block CI + note checks
        fam0 = lb['all']['families'][0]
        check('family_raw_day_ci', isinstance(fam0['raw_day_block_ci'], list) and len(fam0['raw_day_block_ci']) == 2, fam0)
        check('family_shrinkage_note', 'tau2 = 0' in lb['all']['family_shrinkage_note'], lb['all']['family_shrinkage_note'])

        # Shrinkage sanity checks
        by_name = {s['setup_type']: s for s in lb['all']['setups']}
        s3 = by_name['TINY_SETUP_3']
        s300 = by_name['BIG_SETUP_300']
        check('shrink_3_pulled', abs(s3['shrunk_mean'] - s3['parent_mean']) < 0.5 * abs(s3['raw_mean'] - s3['parent_mean']), s3)
        check('shrink_300_barely_moves', abs(s300['shrunk_mean'] - s300['raw_mean']) < 2.0, s300)

        # Friction adjustment sign (+ median_gap, NOT - mean_gap) & non-replacement check
        check('friction_uses_median_gap', s300['pooled_gap'] == 2.5, s300)
        check('friction_sign_plus_not_minus', s300['friction_adj_mean'] == round(s300['shrunk_mean'] + 2.5, 2), s300)
        check('friction_does_not_replace_shrunk', s300['shrunk_mean'] != s300['friction_adj_mean'], s300)


def test_timed_exits_hand_traced():
    sec = np.arange(0.0, 20000.0, 10.0)
    base = np.full(len(sec), 20000.0)
    t_dec = 1000.0
    t_close = 4600.0  # +60m

    # 1) Timed stop+expiry: price rallies +50 (no target!), then expires at +10
    p = base.copy()
    p[(sec >= 2000.0) & (sec < 4600.0)] = 20050.0
    p[sec >= 4600.0] = 20010.0
    r = simulate_timed_fire(sec, p, t_dec, t_close, +1, 20000.0, 20000.0, 19980.0, ZERO, rth=True)
    check('timed_no_target_expiry', r['filled'] and r['outcome'] == 'TIME_EXPIRED' and r['exit'] == 20010.0 and r['dollars'] == 18.0, r)

    # 2) Timed stop+expiry: stop hit before expiry
    p = base.copy()
    p[sec >= 1500.0] = 19979.0
    r = simulate_timed_fire(sec, p, t_dec, t_close, +1, 20000.0, 20000.0, 19980.0, ZERO, rth=True)
    check('timed_stop_hit', r['filled'] and r['outcome'] == 'STOP_HIT' and r['exit'] == 19979.0 and r['dollars'] == -44.0, r)

    # 3) Volbar 30x500V exit: 100 vol per 10s tick -> 150 ticks = 1500s -> exits at t = 1000 + 1500 = 2500s
    size = np.full(len(sec), 100.0)
    p = base.copy()
    p[sec >= 2500.0] = 20012.0
    p[sec >= 2600.0] = 19950.0  # after 30-bar exit, must be ignored!
    r = simulate_volbar_timed_fire(sec, p, size, t_dec, t_close, +1, 20000.0, 20000.0, 19980.0, ZERO, vol_per_bar=500, hold_bars=30, rth=True)
    check('volbar_30_exit', r['filled'] and r['outcome'] == 'TIME_EXPIRED' and r['t_exit'] == 2500.0 and r['exit'] == 20012.0, r)

    # 4) Volbar clamped at hard flat t_close when volume hasn't reached 15000
    size_low = np.full(len(sec), 10.0)
    p = base.copy()
    p[sec >= 1800.0] = 20006.0
    r = simulate_volbar_timed_fire(sec, p, size_low, t_dec, 1800.0, +1, 20000.0, 20000.0, 19980.0, ZERO, vol_per_bar=500, hold_bars=30, rth=True)
    check('volbar_hard_flat_clamp', r['filled'] and r['outcome'] == 'TIME_EXPIRED' and r['t_exit'] == 1800.0 and r['exit'] == 20006.0, r)


def test_kind_split():
    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        rows = []
        for i in range(10):
            rows.append(dict(
                id=100 + i, trade_date=f'2026-10-{10 + i:02d}', session_date=f'2026-10-{10 + i:02d}',
                fired_at=f'2026-10-{10 + i:02d} 10:00:00', expires_at=f'2026-10-{10 + i:02d} 11:00:00',
                create_lag_min=0.1, setup_type='POC_ROTATION_JOIN_LONG', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, pass_mtm=True,
                bet_class='CONTINUATION_LEGACY', strategy_family='CONTINUATION', base_level='POC_ROTATION_JOIN',
                direction='LONG', session='RTH', entry_kind='INSIDE',
                is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                sim_exit_model='TIMED_STOP_EXPIRY', valid_geometry=True,
                filled_R=True, dollars_R=10.0,
            ))
            rows.append(dict(
                id=200 + i, trade_date=f'2026-10-{10 + i:02d}', session_date=f'2026-10-{10 + i:02d}',
                fired_at=f'2026-10-{10 + i:02d} 10:30:00', expires_at=f'2026-10-{10 + i:02d} 11:30:00',
                create_lag_min=0.1, setup_type='PD_VAH_FADE_SHORT', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, pass_mtm=True,
                bet_class='VALUE_FADE', strategy_family='MEAN_REVERSION', base_level='PD_VAH',
                direction='SHORT', session='RTH', entry_kind='OUTSIDE',
                is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                sim_exit_model='STOP_TARGET_EXPIRY', valid_geometry=True,
                filled_R=True, dollars_R=-5.0,
            ))
            rows.append(dict(
                id=300 + i, trade_date=f'2026-10-{10 + i:02d}', session_date=f'2026-10-{10 + i:02d}',
                fired_at=f'2026-10-{10 + i:02d} 11:00:00', expires_at=f'2026-10-{10 + i:02d} 12:00:00',
                create_lag_min=0.1, setup_type='IB_BEARISH', origin_status='SHADOW',
                is_cluster_primary=True, pass_real=True, pass_mtm=True,
                bet_class='CONTINUATION_LEGACY', strategy_family='CONTINUATION', base_level='IB_BEARISH',
                direction='SHORT', session='RTH', entry_kind='INSIDE',
                is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                sim_exit_model='STOP_TARGET_EXPIRY', valid_geometry=True,
                filled_R=True, dollars_R=2.0,
            ))
        pd.DataFrame(rows).to_parquet(sim_p, index=False)
        lb = build_leaderboard(sim_p)
        check('kind_mm_count', lb['market_mechanics']['n_fires'] == 10 and lb['market_mechanics']['setups'][0]['setup_type'] == 'POC_ROTATION_JOIN_LONG', lb['market_mechanics'])
        check('kind_mm_hierarchy', lb['market_mechanics']['hierarchy'] == 'kind -> setup_family -> setup_type' and set(lb['market_mechanics']['tau2'].keys()) == {'family', 'setup'}, lb['market_mechanics']['tau2'])
        check('kind_mm_approx_poc', lb['market_mechanics']['families'][0].get('approximate') is True and '0.464' in lb['market_mechanics']['families'][0].get('approximate_reason', ''), lb['market_mechanics']['families'][0])
        check('kind_level_count', lb['level']['n_fires'] == 10 and lb['level']['setups'][0]['setup_type'] == 'PD_VAH_FADE_SHORT', lb['level'])
        check('kind_level_hierarchy', lb['level']['hierarchy'] == 'bet_class -> base_level -> setup_type' and set(lb['level']['tau2'].keys()) == {'family', 'level', 'setup'}, lb['level']['tau2'])
        check('kind_structure_count', lb['structure']['n_fires'] == 10 and lb['structure']['setups'][0]['setup_type'] == 'IB_BEARISH', lb['structure'])
        check('kind_other_empty', lb['other']['n_fires'] == 0 and lb['other_types'] == [], lb['other'])


def test_posterior_variance_and_hierarchy():
    rng = np.random.default_rng(7)

    # 1) Direct _eb_shrink check: when tau2 = 0, child inherits parent_mean AND parent_var (> 0)
    sm0, pv0, b0 = _eb_shrink(raw_mean=120.0, se=15.0, parent_mean=10.0, tau2=0.0, parent_var=25.0)
    check('eb_tau0_inherits_parent', sm0 == 10.0 and pv0 == 25.0 and b0 == 1.0, (sm0, pv0, b0))

    # 2) End-to-end tau2_setup = 0: every setup CI has positive width equal to its parent's
    # Two families (OPEN_DRIVE, STOP_SWEEP), one variant per family -> len(setups) == len(families) -> tau2_setup = 0.0
    rows_tau0 = []
    for i in range(20):
        d = f'2026-09-{(i % 20) + 1:02d}'
        rows_tau0.append(dict(
            id=7000 + i, trade_date=d, session_date=d, fired_at=f'{d} 10:00:00',
            create_lag_min=0.1, setup_type='OPEN_DRIVE_LONG', origin_status='SHADOW',
            is_cluster_primary=True, pass_real=True, valid_geometry=True,
            bet_class='CONTINUATION_LEGACY', base_level='OPEN_DRIVE_LONG',
            session='RTH', entry_kind='INSIDE', is_sim_forward=False,
            sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=30.0 + float(rng.normal(0, 12.0)),
        ))
        rows_tau0.append(dict(
            id=7100 + i, trade_date=d, session_date=d, fired_at=f'{d} 10:30:00',
            create_lag_min=0.1, setup_type='STOP_SWEEP_LONG', origin_status='SHADOW',
            is_cluster_primary=True, pass_real=True, valid_geometry=True,
            bet_class='VALUE_FADE', base_level='STOP_SWEEP_LONG',
            session='RTH', entry_kind='OUTSIDE', is_sim_forward=False,
            sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=-10.0 + float(rng.normal(0, 12.0)),
        ))
    mm_tau0 = compute_market_mechanics_eb(pd.DataFrame(rows_tau0))
    check('tau0_setup_zero', mm_tau0['tau2']['setup'] == 0.0, mm_tau0['tau2'])
    fam_by_name = {f['family']: f for f in mm_tau0['families']}
    for s in mm_tau0['setups']:
        par = fam_by_name[s['family']]
        w_setup = round(s['ci80'][1] - s['ci80'][0], 2)
        w_parent = round(par['ci80'][1] - par['ci80'][0], 2)
        check('tau0_positive_ci_equals_parent', w_setup > 0 and w_setup == w_parent and s['shrunk_mean'] == par['shrunk_mean'], (s, par))

    # 3) Large tau2: 300-trade setup stays near its raw mean
    rows_big = []
    for i in range(300):
        d = f'2026-08-{(i % 20) + 1:02d}' if i < 150 else f'2026-09-{(i % 20) + 1:02d}'
        rows_big.append(dict(
            id=8000 + i, trade_date=d, session_date=d, fired_at=f'{d} 10:00:00',
            create_lag_min=0.1, setup_type='OPEN_DRIVE_LONG', origin_status='SHADOW',
            is_cluster_primary=True, pass_real=True, valid_geometry=True,
            bet_class='CONTINUATION_LEGACY', base_level='OPEN_DRIVE_LONG',
            session='RTH', entry_kind='INSIDE', is_sim_forward=False,
            sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=80.0 + float(rng.normal(0, 10.0)),
        ))
        rows_big.append(dict(
            id=8500 + i, trade_date=d, session_date=d, fired_at=f'{d} 10:15:00',
            create_lag_min=0.1, setup_type='OPEN_DRIVE_SHORT', origin_status='SHADOW',
            is_cluster_primary=True, pass_real=True, valid_geometry=True,
            bet_class='CONTINUATION_LEGACY', base_level='OPEN_DRIVE_SHORT',
            session='RTH', entry_kind='INSIDE', is_sim_forward=False,
            sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=-80.0 + float(rng.normal(0, 10.0)),
        ))
    for i in range(20):
        d = f'2026-09-{(i % 20) + 1:02d}'
        rows_big.append(dict(
            id=8900 + i, trade_date=d, session_date=d, fired_at=f'{d} 11:00:00',
            create_lag_min=0.1, setup_type='CAM_S2_SWEEP_REVERSAL_LONG_OVERNIGHT', origin_status='SHADOW',
            is_cluster_primary=True, pass_real=True, valid_geometry=True,
            bet_class='VALUE_FADE', base_level='CAM_S2',
            session='GLOBEX', entry_kind='OUTSIDE', is_sim_forward=False,
            sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=5.0 + float(rng.normal(0, 8.0)),
        ))
        rows_big.append(dict(
            id=8950 + i, trade_date=d, session_date=d, fired_at=f'{d} 11:30:00',
            create_lag_min=0.1, setup_type='FAILED_SWEEP_REVERSAL_LONG', origin_status='SHADOW',
            is_cluster_primary=True, pass_real=True, valid_geometry=True,
            bet_class='FAILED_SWEEP_REVERSAL', base_level='FAILED_SWEEP_REVERSAL_LONG',
            session='RTH', entry_kind='INSIDE', is_sim_forward=False,
            sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=15.0 + float(rng.normal(0, 8.0)),
        ))
    mm_big = compute_market_mechanics_eb(pd.DataFrame(rows_big))
    check('large_tau2_setup', mm_big['tau2']['setup'] > 1000.0, mm_big['tau2'])
    by_st = {s['setup_type']: s for s in mm_big['setups']}
    check('large_tau2_300_near_raw', abs(by_st['OPEN_DRIVE_LONG']['shrunk_mean'] - by_st['OPEN_DRIVE_LONG']['raw_mean']) < 1.0, by_st['OPEN_DRIVE_LONG'])
    check('mm_sweep_reversal_family', by_st['CAM_S2_SWEEP_REVERSAL_LONG_OVERNIGHT']['family'] == 'SWEEP_REVERSAL_OVERNIGHT', by_st['CAM_S2_SWEEP_REVERSAL_LONG_OVERNIGHT'])
    check('mm_failed_sweep_family', by_st['FAILED_SWEEP_REVERSAL_LONG']['family'] == 'FAILED_SWEEP_REVERSAL', by_st['FAILED_SWEEP_REVERSAL_LONG'])


def test_setup_kind_mapping():
    expected = {
        # New MARKET_MECHANICS prefixes
        'FAILED_AUCTION_LONG': ('MARKET_MECHANICS', 'FAILED_AUCTION'),
        'BRACKET_BREAKOUT_SHORT': ('MARKET_MECHANICS', 'BRACKET_BREAKOUT'),
        'STACK_VOL_BREAK_LIVE_LONG': ('MARKET_MECHANICS', 'STACK_VOL_BREAK'),
        'VWAP_RECLAIM_SHORT': ('MARKET_MECHANICS', 'VWAP_RECLAIM'),
        'VALUE_AREA_RESPONSIVE_LONG': ('MARKET_MECHANICS', 'VALUE_AREA_RESPONSIVE'),
        # LEVEL types (*_FADE* + VWAP_MAGNET_ / GLOBEX_VWAP_MAGNET_)
        'PD_VAH_FADE_SHORT': ('LEVEL', None),
        'ZONE_EDGE_FADE': ('LEVEL', None),
        'VWAP_MAGNET_LONG': ('LEVEL', None),
        'GLOBEX_VWAP_MAGNET_SHORT': ('LEVEL', None),
        # STRUCTURE types (IB_BULLISH / IB_BEARISH / A_* / C_* / TRT*)
        'IB_BULLISH': ('STRUCTURE', None),
        'IB_BEARISH': ('STRUCTURE', None),
        'A_UP_STRONG': ('STRUCTURE', None),
        'A_DOWN_WEAK': ('STRUCTURE', None),
        'C_PAIRED_LONG': ('STRUCTURE', None),
        'C_STANDALONE_UP': ('STRUCTURE', None),
        'TRT_LONG': ('STRUCTURE', None),
        'TRT_LONG_V2': ('STRUCTURE', None),
        'TRT_MAH_SHORT': ('STRUCTURE', None),
        # OTHER
        'GAP_FILL_SHORT': ('OTHER', None),
    }
    got = load_setup_classification(list(expected.keys()))
    for st, (want_kind, want_fam) in expected.items():
        check(f'kind_map_{st}', got[st]['kind'] == want_kind and got[st]['mm_family'] == want_fam, got[st])


def test_cum_pnl_filters_and_blind_mask():
    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        out_p = os.path.join(tmp, 'cum_pnl.json')
        base = dict(
            fired_at='2026-11-10 10:00:00', expires_at='2026-11-10 11:00:00',
            create_lag_min=0.2, origin_status='SHADOW',
            is_cluster_primary=True, pass_real=True, pass_mtm=True,
            bet_class='VALUE_FADE', strategy_family='MEAN_REVERSION', base_level='TEST',
            direction='LONG', session='RTH', entry_kind='INSIDE',
            is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY', valid_geometry=True,
            filled_R=True, filled_S=True,
        )
        rows = [
            # Included day 1 (2026-11-10): MARKET_MECHANICS +50R / +30S, LEVEL -10R / -20S
            {**base, 'id': 1, 'trade_date': '2026-11-10', 'session_date': '2026-11-10', 'setup_type': 'FAILED_AUCTION_LONG', 'dollars_R': 50.0, 'dollars_S': 30.0},
            {**base, 'id': 2, 'trade_date': '2026-11-10', 'session_date': '2026-11-10', 'setup_type': 'VWAP_MAGNET_LONG', 'dollars_R': -10.0, 'dollars_S': -20.0},
            # Included day 1 pre-addedDate SIM_FORWARD_TEST row (IB_HIGH_FADE_SHORT addedDate 2026-11-12): MUST be included
            {**base, 'id': 3, 'trade_date': '2026-11-10', 'session_date': '2026-11-10', 'setup_type': 'IB_HIGH_FADE_SHORT',
             'is_sim_forward': True, 'sim_forward_added_date': '2026-11-12', 'sim_forward_read_at': 60, 'sim_forward_prereg': 'A30',
             'dollars_R': 20.0, 'dollars_S': 15.0},
            # Included day 2 (2026-11-11): STRUCTURE +15R / +5S
            {**base, 'id': 4, 'trade_date': '2026-11-11', 'session_date': '2026-11-11', 'setup_type': 'IB_BULLISH', 'dollars_R': 15.0, 'dollars_S': 5.0},
            # Excluded: non-primary, pass_real=False, lag > 5m, invalid geometry, non-simulable
            {**base, 'id': 10, 'trade_date': '2026-11-11', 'session_date': '2026-11-11', 'setup_type': 'FAILED_AUCTION_LONG', 'is_cluster_primary': False, 'dollars_R': 999.0, 'dollars_S': 999.0},
            {**base, 'id': 11, 'trade_date': '2026-11-11', 'session_date': '2026-11-11', 'setup_type': 'FAILED_AUCTION_LONG', 'pass_real': False, 'dollars_R': 999.0, 'dollars_S': 999.0},
            {**base, 'id': 12, 'trade_date': '2026-11-11', 'session_date': '2026-11-11', 'setup_type': 'FAILED_AUCTION_LONG', 'create_lag_min': 5.5, 'dollars_R': 999.0, 'dollars_S': 999.0},
            {**base, 'id': 13, 'trade_date': '2026-11-11', 'session_date': '2026-11-11', 'setup_type': 'FAILED_AUCTION_LONG', 'valid_geometry': False, 'dollars_R': 999.0, 'dollars_S': 999.0},
            {**base, 'id': 14, 'trade_date': '2026-11-11', 'session_date': '2026-11-11', 'setup_type': 'FAILED_AUCTION_LONG', 'sim_exit_model': 'TIMEOUT_DESIGNED', 'dollars_R': 999.0, 'dollars_S': 999.0},
            # Excluded: blind SIM_FORWARD_TEST forward row on 2026-11-13 (>= addedDate 2026-11-12) MUST NEVER appear in cum_pnl.json!
            {**base, 'id': 15, 'trade_date': '2026-11-13', 'session_date': '2026-11-13', 'setup_type': 'STOP_SWEEP_LONG',
             'is_sim_forward': True, 'sim_forward_added_date': '2026-11-12', 'sim_forward_read_at': 60, 'sim_forward_prereg': 'A30',
             'dollars_R': 8888.0, 'dollars_S': 8888.0},
            # Excluded even if is_sim_forward flag wasn't set, via SIM_FORWARD_TEST registry guard
            {**base, 'id': 16, 'trade_date': '2026-11-13', 'session_date': '2026-11-13', 'setup_type': 'IB_HIGH_FADE_SHORT',
             'is_sim_forward': False, 'sim_forward_added_date': None,
             'dollars_R': 7777.0, 'dollars_S': 7777.0},
        ]
        pd.DataFrame(rows).to_parquet(sim_p, index=False)
        res = build_cum_pnl(sim_p, out_path=out_p)
        loaded = json.load(open(out_p))

        check('cum_blind_date_excluded', '2026-11-13' not in loaded['dates'] and loaded['dates'] == ['2026-11-10', '2026-11-11'], loaded['dates'])
        check('cum_blind_setup_never_in', 'STOP_SWEEP_LONG' not in loaded['realistic']['setups'] and 'STOP_SWEEP' not in loaded['realistic']['families'], loaded['realistic']['setups'])
        check('cum_counts', loaded['counts']['n_fires'] == 4 and loaded['counts']['blind_masked'] == 2, loaded['counts'])
        check('cum_realistic_all', loaded['realistic']['all'] == [60.0, 75.0], loaded['realistic']['all'])
        check('cum_stress_all', loaded['stress']['all'] == [25.0, 30.0], loaded['stress']['all'])
        check('cum_kinds_R', loaded['realistic']['kinds'] == {
            'MARKET_MECHANICS': [50.0, 50.0],
            'LEVEL': [10.0, 10.0],
            'STRUCTURE': [0.0, 15.0],
        }, loaded['realistic']['kinds'])
        check('cum_families_R', loaded['realistic']['families'] == {'FAILED_AUCTION': [50.0, 50.0]}, loaded['realistic']['families'])
        check('cum_setups_R', loaded['realistic']['setups'] == {
            'FAILED_AUCTION_LONG': [50.0, 50.0],
            'IB_BULLISH': [0.0, 15.0],
            'IB_HIGH_FADE_SHORT': [20.0, 20.0],
            'VWAP_MAGNET_LONG': [-10.0, -10.0],
        }, loaded['realistic']['setups'])


def test_level_context_causality_and_distance_sign():
    level_defs = LC.load_app_level_defs()
    d = '2026-10-15'
    # Build synthetic prior + same-day 1m bars for 2026-10-15 (and 20 prior sessions for ATR60)
    mn_rows = []
    for k in range(25):
        dd = (pd.Timestamp('2026-09-10') + pd.Timedelta(days=k)).strftime('%Y-%m-%d')
        for s in range(0, 82800, 60):
            mn_rows.append({'date': dd, 'sec': float(s), 'o': 20000.0, 'h': 20050.0, 'l': 19950.0, 'c': 20000.0, 'v': 100.0})
    # Session d: Globex 0..55740 around 20080 (ONH = 20090), OR5 55800..56040 around 20005, IB 56100..59340 spikes to 20001 low / 20015 high
    for s in range(0, 55800, 60):
        hi = 20090.0 if s == 600 else 20080.0
        mn_rows.append({'date': d, 'sec': float(s), 'o': 20075.0, 'h': hi, 'l': 20070.0, 'c': 20075.0, 'v': 100.0})
    for s in range(55800, 56100, 60):  # OR5: 20005..20020
        mn_rows.append({'date': d, 'sec': float(s), 'o': 20010.0, 'h': 20020.0, 'l': 20005.0, 'c': 20012.0, 'v': 100.0})
    for s in range(56100, 59400, 60):  # rest of IB: drops to 20001.0 (IB_LOW = 20001.0)
        lo = 20001.0 if s == 59040 else 20006.0
        mn_rows.append({'date': d, 'sec': float(s), 'o': 20008.0, 'h': 20015.0, 'l': lo, 'c': 20008.0, 'v': 100.0})
    mn_df = pd.DataFrame(mn_rows)

    # level_prices tries to sneak in IB_LOW=20001.0, OR5_LOW=20005.0, ONH=20090.0, RTH_VWAP=20001.0 for whole day d!
    lp_df = pd.DataFrame([
        {'trade_date': d, 'level_name': 'PD_VAH', 'price': 20000.0, 'category': 'PRIOR_DAY'},
        {'trade_date': d, 'level_name': 'ONH', 'price': 20090.0, 'category': 'OVERNIGHT'},
        {'trade_date': d, 'level_name': 'ONL', 'price': 20070.0, 'category': 'OVERNIGHT'},
        {'trade_date': d, 'level_name': 'OR5_LOW', 'price': 20005.0, 'category': 'CURRENT'},
        {'trade_date': d, 'level_name': 'IB_LOW', 'price': 20001.0, 'category': 'CURRENT'},
        {'trade_date': d, 'level_name': 'RTH_VWAP', 'price': 20001.0, 'category': 'VWAP'},
    ])
    dvl_df = pd.DataFrame(columns=['trade_date', 'poc', 'vah', 'val', 'session_high', 'session_low', 'session_close'])
    acd_df = pd.DataFrame(columns=['trade_date', 'or_high', 'or_low'])

    base_fire = dict(
        trade_date=d, session_date=d, create_lag_min=0.1, origin_status='SHADOW',
        is_cluster_primary=True, pass_real=True, pass_mtm=True,
        entry_zone_low=20000.0, entry_zone_high=20002.0, stop_level=19980.0, t1_level=20040.0,
    )
    fires_df = pd.DataFrame([
        # 1) Globex fire at 02:00 at price 20090.0: ONH=20090 must NOT be known yet; nearest must be PD_VAH=20000.0!
        {**base_fire, 'id': 1, 'fired_at': f'{d} 02:00:00', 'setup_type': 'GLOBEX_FLUSH_LONG', 'direction': 'LONG', 'session': 'GLOBEX', 'price_at_detection': 20090.0},
        # 2) RTH fire at 09:32 at price 20005.0: OR5_LOW=20005 & IB_LOW=20001 must NOT be known yet; PD_VAH=20000 (not RTH_VWAP=20001!)
        {**base_fire, 'id': 2, 'fired_at': f'{d} 09:32:00', 'setup_type': 'STOP_SWEEP_LONG', 'direction': 'LONG', 'session': 'RTH', 'price_at_detection': 20005.0},
        # 3) RTH fire at 10:15 at price 20001.5: IB_LOW=20001 must NOT be known yet; OR5_LOW=20005 or PD_VAH=20000 (dist 1.5 vs 0.5)
        {**base_fire, 'id': 3, 'fired_at': f'{d} 10:15:00', 'setup_type': 'STOP_SWEEP_SHORT', 'direction': 'SHORT', 'session': 'RTH', 'price_at_detection': 20001.5},
        # 4) RTH fire at 10:35 at price 20001.5: IB_LOW=20001 IS now formed and nearest!
        {**base_fire, 'id': 4, 'fired_at': f'{d} 10:35:00', 'setup_type': 'STOP_SWEEP_LONG', 'direction': 'LONG', 'session': 'RTH', 'price_at_detection': 20001.5},
        # Causal vs non-causal LEVEL-kind fires before 10:15:
        # 5) Created 120m late (12:05 > 10:15) -> must be IGNORED by fire 3!
        {**base_fire, 'id': 5, 'fired_at': f'{d} 10:05:00', 'create_lag_min': 120.0, 'setup_type': 'PD_VAH_FADE_LONG', 'direction': 'LONG', 'session': 'RTH', 'price_at_detection': 20001.0},
        # 6) Created at 10:11 (<= 10:15) -> MUST be seen by fire 3 (LONG vs SHORT -> NO) and fire 4 (LONG vs LONG -> YES)!
        {**base_fire, 'id': 6, 'fired_at': f'{d} 10:10:00', 'create_lag_min': 1.0, 'setup_type': 'PD_VAH_FADE_LONG', 'direction': 'LONG', 'session': 'RTH', 'price_at_detection': 20001.0},
        # Distance sign checks at ref=20010 vs PD_VAH=20000 (LONG=AWAY, SHORT=TOWARD) and ref=19990 vs PD_VAH=20000 (LONG=TOWARD, SHORT=AWAY) and AT (ref=20000)
        {**base_fire, 'id': 7, 'fired_at': f'{d} 02:05:00', 'setup_type': 'GLOBEX_FLUSH_LONG', 'direction': 'LONG', 'session': 'GLOBEX', 'price_at_detection': 20010.0},
        {**base_fire, 'id': 8, 'fired_at': f'{d} 02:06:00', 'setup_type': 'GLOBEX_FLUSH_SHORT', 'direction': 'SHORT', 'session': 'GLOBEX', 'price_at_detection': 20010.0},
        {**base_fire, 'id': 9, 'fired_at': f'{d} 02:07:00', 'setup_type': 'GLOBEX_FLUSH_LONG', 'direction': 'LONG', 'session': 'GLOBEX', 'price_at_detection': 19990.0},
        {**base_fire, 'id': 10, 'fired_at': f'{d} 02:08:00', 'setup_type': 'GLOBEX_FLUSH_SHORT', 'direction': 'SHORT', 'session': 'GLOBEX', 'price_at_detection': 19990.0},
        {**base_fire, 'id': 11, 'fired_at': f'{d} 02:09:00', 'setup_type': 'GLOBEX_FLUSH_LONG', 'direction': 'LONG', 'session': 'GLOBEX', 'price_at_detection': 20000.0},
    ])
    cls_map = LC.classify_setup_types(fires_df['setup_type'].unique())
    ctx = LC.compute_level_context(fires_df, mn_df, lp_df, dvl_df, acd_df, None, level_defs, cls_map).set_index('id')

    check('causal_gbx_no_onh_no_ib', ctx.loc[1, 'nearest_level_name'] not in ('ONH', 'ONL', 'OR5_LOW', 'IB_LOW', 'DAILY_OPEN', 'RTH_VWAP') and ctx.loc[1, 'nearest_level_price'] != 20090.0, ctx.loc[1].to_dict())
    check('causal_0932_no_or5_no_ib_no_static_vwap', ctx.loc[2, 'nearest_level_name'] not in ('OR5_LOW', 'IB_LOW') and ctx.loc[2, 'nearest_level_price'] != 20001.0, ctx.loc[2].to_dict())
    check('causal_1015_no_ib', ctx.loc[3, 'nearest_level_name'] != 'IB_LOW', ctx.loc[3].to_dict())
    check('causal_1035_has_ib', ctx.loc[4, 'nearest_level_name'] == 'IB_LOW' and ctx.loc[4, 'nearest_level_price'] == 20001.0, ctx.loc[4].to_dict())
    check('causal_lvl30m_ignores_late_backfill_and_matches_causal', ctx.loc[3, 'prior_level_fire_count_30m'] == 1 and ctx.loc[3, 'prior_level_fire_agree'] == 'NO', ctx.loc[3].to_dict())
    check('causal_lvl30m_agrees_same_dir', ctx.loc[4, 'prior_level_fire_count_30m'] == 1 and ctx.loc[4, 'prior_level_fire_agree'] == 'YES', ctx.loc[4].to_dict())

    # cv-015 weekend lookup: Sunday session_date missing from lp_df -> resolves >= ASC (Monday's row, not Friday's stale row)
    lp_wknd = pd.DataFrame([
        {'trade_date': '2026-10-16', 'level_name': 'PD_VAH', 'price': 19500.0, 'category': 'PRIOR_DAY'},
        {'trade_date': '2026-10-19', 'level_name': 'PD_VAH', 'price': 20500.0, 'category': 'PRIOR_DAY'},
    ])
    wknd_fire = pd.DataFrame([
        {**base_fire, 'id': 12, 'trade_date': '2026-10-18', 'session_date': '2026-10-18', 'fired_at': '2026-10-18 19:00:00',
         'setup_type': 'GLOBEX_FLUSH_LONG', 'direction': 'LONG', 'session': 'GLOBEX', 'price_at_detection': 20502.0},
    ])
    ctx_wk = LC.compute_level_context(wknd_fire, mn_df, lp_wknd, dvl_df, acd_df, None, level_defs, cls_map).set_index('id')
    check('cv015_weekend_asc_not_stale_fri', ctx_wk.loc[12, 'nearest_level_name'] == 'PD_VAH' and ctx_wk.loc[12, 'nearest_level_price'] == 20500.0, ctx_wk.loc[12].to_dict())

    # Distance sign checks
    check('sign_above_long_away', ctx.loc[7, 'signed_dist_pts'] == 10.0 and ctx.loc[7, 'side'] == 'AWAY' and ctx.loc[7, 'toward_dist_range'] < 0, ctx.loc[7].to_dict())
    check('sign_above_short_toward', ctx.loc[8, 'signed_dist_pts'] == 10.0 and ctx.loc[8, 'side'] == 'TOWARD' and ctx.loc[8, 'toward_dist_range'] > 0, ctx.loc[8].to_dict())
    check('sign_below_long_toward', ctx.loc[9, 'signed_dist_pts'] == -10.0 and ctx.loc[9, 'side'] == 'TOWARD' and ctx.loc[9, 'toward_dist_range'] > 0, ctx.loc[9].to_dict())
    check('sign_below_short_away', ctx.loc[10, 'signed_dist_pts'] == -10.0 and ctx.loc[10, 'side'] == 'AWAY' and ctx.loc[10, 'toward_dist_range'] < 0, ctx.loc[10].to_dict())
    check('sign_at_level', ctx.loc[11, 'signed_dist_pts'] == 0.0 and ctx.loc[11, 'side'] == 'AT', ctx.loc[11].to_dict())


def test_level_context_prefix_invariance():
    """Prefix-invariance on 3 real hand-picked fires (early RTH, post-IB RTH, Globex):
    truncating all future bars/dates/fires after each fire's fired_at yields bit-identical context.
    """
    fires_df = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    mn_df = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    h3_p = os.path.join(ROOT, 'scratch', 'msm', 'head3', 'features_head3_rth.parquet')
    h3_df = pd.read_parquet(h3_p) if os.path.exists(h3_p) else None
    full_ctx = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'level_context.parquet')).set_index('id')

    level_defs = LC.load_app_level_defs()
    cls_map = LC.classify_setup_types(fires_df['setup_type'].unique())
    lp_df, dvl_df, acd_df = LC.load_db_tables(min_date='2026-01-01')

    # Pick 3 deterministic real fires: 1 early RTH (<10:30), 1 post-IB RTH (>=10:30), 1 Globex
    hm = full_ctx['fired_at'].str.slice(11, 13).astype(int) * 60 + full_ctx['fired_at'].str.slice(14, 16).astype(int)
    id_early = int(full_ctx[(full_ctx['session'] == 'RTH') & (hm < 630)].index[0])
    id_post_ib = int(full_ctx[(full_ctx['session'] == 'RTH') & (hm >= 630) & (full_ctx['prior_level_fire_30m'])].index[0])
    id_gbx = int(full_ctx[(full_ctx['session'] == 'GLOBEX') & (hm < 570)].index[0])

    compare_cols = [
        'range_scale_pts', 'range_scale_source', 'nearest_level_name', 'nearest_level_price',
        'signed_dist_pts', 'signed_dist_range', 'side', 'confluence_count',
        'prior_level_fire_30m', 'prior_level_fire_agree',
    ]

    for fid in (id_early, id_post_ib, id_gbx):
        row = full_ctx.loc[fid]
        d_sess = str(row['session_date'])
        open18 = pd.Timestamp(d_sess) - pd.Timedelta(hours=6)
        t_sec = float((pd.Timestamp(str(row['fired_at'])) - open18).total_seconds())
        t_fire_ts = pd.Timestamp(str(row['fired_at']))

        # Strictly truncate every table to <= this fire's own moment / session_date
        mn_pref = mn_df[(mn_df['date'] < d_sess) | ((mn_df['date'] == d_sess) & (mn_df['sec'] + 60.0 <= t_sec))].copy()
        lp_pref = lp_df[lp_df['trade_date'] <= d_sess].copy()
        dvl_pref = dvl_df[dvl_df['trade_date'] < d_sess].copy()
        acd_pref = acd_df[acd_df['trade_date'] < d_sess].copy()
        f_ts = pd.to_datetime(fires_df['fired_at'], format='mixed')
        fires_pref = fires_df[(fires_df['id'] == fid) | (f_ts < t_fire_ts)].copy()
        h3_pref = h3_df[h3_df['id'] == fid].copy() if h3_df is not None else None

        got = LC.compute_level_context(fires_pref, mn_pref, lp_pref, dvl_pref, acd_pref, h3_pref, level_defs, cls_map).set_index('id').loc[fid]
        for col in compare_cols:
            a, b = got[col], row[col]
            same = (pd.isna(a) and pd.isna(b)) or (a == b)
            check(f'prefix_inv_{fid}_{col}', same, f'{a} != {b}')


def test_reportcard_blind_and_look_order():
    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        ctx_p = os.path.join(tmp, 'ctx.parquet')

        # 1) Look MUST be logged BEFORE opening sim_path (missing sim_path must fail in look_fn first!)
        call_order = []
        def failing_look():
            call_order.append('look_called')
            raise RuntimeError('look failed before outcome read')

        caught = False
        try:
            LRC.build_reportcard('/nonexistent/sim.parquet', ctx_p, require_look=True, look_fn=failing_look)
        except RuntimeError as e:
            caught = 'look failed before outcome read' in str(e)
        check('rc_look_before_outcome_read', caught and call_order == ['look_called'], call_order)

        # 2) Blind exclusion + 80% CI + thin flag (<20)
        sim_rows = []
        ctx_rows = []
        for i in range(25):
            d = f'2026-09-{(i % 10) + 1:02d}'
            sim_rows.append(dict(
                id=100 + i, trade_date=d, session_date=d, fired_at=f'{d} 10:00:00', create_lag_min=0.1,
                setup_type='STOP_SWEEP_LONG', origin_status='SHADOW', is_cluster_primary=True, pass_real=True,
                valid_geometry=True, bet_class='VALUE_FADE', base_level='STOP_SWEEP', session='RTH',
                entry_kind='INSIDE', is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan,
                sim_forward_prereg=None, sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=10.0,
            ))
            ctx_rows.append(dict(
                id=100 + i, range_scale_pts=100.0, range_scale_source='HEAD1_FORECAST', level_found=True,
                nearest_level_name='PD_VAH', nearest_level_formation='PRIOR_DAY_OR_DEVELOPING',
                abs_dist_pts=2.0, abs_dist_range=0.02, proximity_bucket='AT_LEVEL', side='AWAY',
                toward_dist_range=-0.02, confluence_count=2, confluence_bucket='2+',
                prior_level_fire_30m=True, prior_level_fire_agree='YES',
            ))
        # Blind forward row on 2026-11-13 (>= addedDate 2026-11-12) with +9999.0 MUST be masked!
        for i in range(3):
            sim_rows.append(dict(
                id=900 + i, trade_date='2026-11-13', session_date='2026-11-13', fired_at='2026-11-13 10:00:00',
                create_lag_min=0.1, setup_type='STOP_SWEEP_LONG', origin_status='ACTIVE', is_cluster_primary=True,
                pass_real=True, valid_geometry=True, bet_class='VALUE_FADE', base_level='STOP_SWEEP', session='RTH',
                entry_kind='INSIDE', is_sim_forward=True, sim_forward_added_date='2026-11-12', sim_forward_read_at=60,
                sim_forward_prereg='A30', sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=9999.0,
            ))
            ctx_rows.append(dict(
                id=900 + i, range_scale_pts=100.0, range_scale_source='HEAD1_FORECAST', level_found=True,
                nearest_level_name='PD_VAH', nearest_level_formation='PRIOR_DAY_OR_DEVELOPING',
                abs_dist_pts=2.0, abs_dist_range=0.02, proximity_bucket='AT_LEVEL', side='AWAY',
                toward_dist_range=-0.02, confluence_count=2, confluence_bucket='2+',
                prior_level_fire_30m=True, prior_level_fire_agree='YES',
            ))
        pd.DataFrame(sim_rows).to_parquet(sim_p, index=False)
        pd.DataFrame(ctx_rows).to_parquet(ctx_p, index=False)

        rc = LRC.build_reportcard(sim_p, ctx_p, require_look=True, look_fn=lambda: 777)
        check('rc_look_id', rc['look']['id'] == 777, rc['look'])
        check('rc_blind_masked_count', rc['counts']['n_mm'] == 25 and rc['counts']['blind_masked_mm'] == 3, rc['counts'])
        check('rc_no_9999_leak', rc['pooled']['overall']['mean'] == 10.0 and not rc['pooled']['overall']['thin'], rc['pooled']['overall'])
        check('rc_thin_flag', rc['pooled']['proximity']['NEAR']['n'] == 0 and rc['pooled']['proximity']['NEAR']['thin'] is True, rc['pooled']['proximity'])


def test_mtm_path_and_commission_k():
    # 1) Default return_mtm=False must NOT emit mtm_path
    sec = np.array([10.0, 25.0, 45.0, 125.0, 185.0], dtype=float)
    px = np.array([20000.0, 19995.0, 19992.0, 20006.0, 20020.0], dtype=float)
    r_def = simulate_fire(sec, px, 0.0, 500.0, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, rth=True)
    check('mtm_default_off', 'mtm_path' not in r_def, r_def.keys())
    r_unf_def = simulate_fire(sec, px, 600.0, 700.0, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, rth=True)
    check('mtm_unfilled_default_off', 'mtm_path' not in r_unf_def, r_unf_def.keys())
    r_unf_on = simulate_fire(sec, px, 600.0, 700.0, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, rth=True, return_mtm=True)
    check('mtm_unfilled_empty', r_unf_on.get('mtm_path') == [], r_unf_on)

    # 2) return_mtm=True: 60s checkpoints (causal: 60.0 and 120.0 see px[2]=19992.0, NOT px[3]=20006.0!),
    #    adverse extremes (25.0 -> -10, 45.0 -> -16), monotone in time, min == -mae_pts * DOLLARS_PER_POINT
    r_mtm = simulate_fire(sec, px, 0.0, 500.0, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, rth=True, return_mtm=True)
    path = r_mtm['mtm_path']
    ts = [t for t, _ in path]
    pnls = [p for _, p in path]
    check('mtm_monotone_time', all(ts[i] <= ts[i + 1] for i in range(len(ts) - 1)), ts)
    check('mtm_min_equals_mae', min(pnls) == -r_mtm['mae_pts'] * fills.DOLLARS_PER_POINT and r_mtm['mae_pts'] == 8.0, (min(pnls), r_mtm['mae_pts']))
    by_t = dict(path)
    check('mtm_60s_120s_causal', by_t.get(60.0) == -16.0 and by_t.get(120.0) == -16.0 and 180.0 in by_t and by_t[180.0] == 12.0, path)

    # 3) SHORT + REALISTIC slip + timed/volbar MTM paths also satisfy monotone & min == -mae
    sec_s = np.arange(0.0, 300.0, 15.0)
    px_s = np.full(len(sec_s), 20000.0)
    px_s[sec_s >= 45.0] = 20007.0   # adverse for SHORT
    px_s[sec_s >= 150.0] = 19985.0
    r_short = simulate_fire(sec_s, px_s, 0.0, 300.0, -1, 19999.0, 20001.0, 20020.0, 19985.0, fills.REALISTIC, rth=True, return_mtm=True)
    ts_s = [t for t, _ in r_short['mtm_path']]
    pnls_s = [p for _, p in r_short['mtm_path']]
    check('mtm_short_monotone', all(ts_s[i] <= ts_s[i + 1] for i in range(len(ts_s) - 1)), ts_s)
    check('mtm_short_min_mae', abs(min(pnls_s) - (-r_short['mae_pts'] * fills.DOLLARS_PER_POINT)) < 1e-12, (min(pnls_s), r_short['mae_pts']))

    r_timed = simulate_timed_fire(sec_s, px_s, 0.0, 200.0, -1, 19999.0, 20001.0, 20020.0, fills.REALISTIC, rth=True, return_mtm=True)
    check('mtm_timed_min_mae', abs(min(p for _, p in r_timed['mtm_path']) - (-r_timed['mae_pts'] * fills.DOLLARS_PER_POINT)) < 1e-12, r_timed)

    # 4) Commission scales with contracts: COMMISSION_RT * K (and MTM remains per-contract)
    r_k1 = simulate_fire(sec, px, 0.0, 500.0, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, rth=True, contracts=1, return_mtm=True)
    r_k3 = simulate_fire(sec, px, 0.0, 500.0, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, rth=True, contracts=3, return_mtm=True)
    r_k0 = simulate_fire(sec, px, 0.0, 500.0, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, rth=True, contracts=0)
    # Gross = (20015 - 20000) * 2 = 30 per contract; net K=1 -> 28; net K=3 -> 90 - 3 * COMMISSION_RT = 84
    expected_k3 = (20015.0 - 20000.0) * fills.DOLLARS_PER_POINT * 3 - fills.COMMISSION_RT * 3
    check('comm_k3_scales', r_k1['dollars'] == 28.0 and r_k3['dollars'] == expected_k3 and r_k3['dollars'] == 3 * r_k1['dollars'], (r_k1['dollars'], r_k3['dollars'], expected_k3))
    check('comm_k0_zero', r_k0['dollars'] == 0.0, r_k0['dollars'])
    check('mtm_per_contract_independent_of_k', r_k3['mtm_path'] == r_k1['mtm_path'], (r_k3['mtm_path'], r_k1['mtm_path']))
    # Zero-point flat trade verifies pure commission scaling: -COMMISSION_RT * K
    px_flat = np.full(len(sec), 20000.0)
    r_flat_k4 = simulate_timed_fire(sec, px_flat, 0.0, 500.0, +1, 19999.0, 20001.0, 19980.0, ZERO, rth=True, contracts=4)
    check('comm_flat_k4', r_flat_k4['dollars'] == -fills.COMMISSION_RT * 4, r_flat_k4['dollars'])


def test_runner_variants_and_causality():
    t_dec = 100.0
    t_close = 1000.0

    # Hand-traced path: entry at t=100 (20000), touches t1=20015 at t=200 (20015.25),
    # dips to 20014.5 at t=300 (below t1=20015, above orig stop=19980), then rallies to runner_target=20030 at t=400.
    sec = np.array([100.0, 150.0, 200.0, 300.0, 400.0, 500.0], dtype=float)
    px = np.array([20000.0, 20005.0, 20015.25, 20014.5, 20030.25, 20040.0], dtype=float)

    # 1) No-cancel (predicate returns False) -> identical to simulate_fire TARGET_HIT
    base_res = simulate_fire(sec, px, t_dec, t_close, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, rth=True)
    nocancel = simulate_runner_plain(sec, px, t_dec, t_close, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, predicate=lambda s, p, tt: False, runner_target=20030.0, rth=True)
    check('runner_nocancel_matches_base', nocancel['outcome'] == 'TARGET_HIT' and not nocancel['runner_activated'] and nocancel['exit'] == base_res['exit'] and nocancel['dollars'] == base_res['dollars'] and nocancel['t_exit'] == 200.0, nocancel)

    # 2) Plain runner cancels at t=200, survives dip to 20014.5, hits runner_target=20030 at t=400
    plain_win = simulate_runner_plain(sec, px, t_dec, t_close, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, predicate=lambda s, p, tt: True, runner_target=20030.0, rth=True)
    check('runner_plain_hits_opp_level', plain_win['runner_activated'] and plain_win['outcome'] == 'RUNNER_TARGET_HIT' and plain_win['exit'] == 20030.0 and plain_win['t_exit'] == 400.0 and plain_win['dollars'] == 58.0, plain_win)

    # 3) Snap arm (cv-035) on the SAME path snaps stop to t1=20015.0 -> stopped at t=300 (px=20014.5)
    snap_stop = simulate_runner_snap(sec, px, t_dec, t_close, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, predicate=lambda s, p, tt: True, runner_target=20030.0, rth=True)
    check('runner_snap_stops_at_floor', snap_stop['runner_activated'] and snap_stop['variant'] == RUNNER_SNAP and snap_stop['outcome'] == 'RUNNER_SNAP_STOP_HIT' and snap_stop['exit'] == 20014.5 and snap_stop['t_exit'] == 300.0 and snap_stop['dollars'] == 27.0, snap_stop)

    # 4) Plain runner reverses after t1 touch all the way to original stop=19980 (loses banked win) vs snap preserves floor
    px_rev = np.array([20000.0, 20000.0, 20015.25, 20015.0, 19979.0, 19970.0], dtype=float)
    plain_loss = simulate_runner_fire(sec, px_rev, t_dec, t_close, +1, 19999.0, 20001.0, 19980.0, 20015.0, fills.REALISTIC, predicate=lambda s, p, tt: True, variant=RUNNER_PLAIN, runner_target=20030.0, rth=True)
    snap_save = simulate_runner_fire(sec, px_rev, t_dec, t_close, +1, 19999.0, 20001.0, 19980.0, 20015.0, fills.REALISTIC, predicate=lambda s, p, tt: True, variant=RUNNER_SNAP, runner_target=20030.0, rth=True)
    # REALISTIC: entry = 20000.25; plain stop at t=400 (19979 - 0.25 = 19978.75); snap stop at t=300 (20015.0 - 0.25 = 20014.75)
    check('runner_plain_reverses_to_stop', plain_loss['outcome'] == 'RUNNER_STOP_HIT' and plain_loss['exit'] == 19978.75 and plain_loss['dollars'] < 0, plain_loss)
    check('runner_snap_preserves_floor', snap_save['outcome'] == 'RUNNER_SNAP_STOP_HIT' and snap_save['exit'] == 20014.75 and snap_save['dollars'] > 0, snap_save)

    # 5) Designed expiry exit when runner_target=None and neither stop nor target hits
    px_exp = np.array([20000.0, 20005.0, 20015.25, 20018.0, 20022.0, 20025.0], dtype=float)
    plain_exp = simulate_runner_plain(sec, px_exp, t_dec, 450.0, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, predicate=lambda s, p, tt: True, runner_target=None, rth=True)
    check('runner_expiry_exit', plain_exp['outcome'] == 'RUNNER_TIME_EXPIRED' and plain_exp['t_exit'] == 500.0 and plain_exp['exit'] == 20025.0, plain_exp)

    # 6) SHORT snap arm + custom snap_level + never loosens original stop
    px_sh = np.array([20000.0, 19995.0, 19984.75, 19986.0, 19970.0, 19965.0], dtype=float)
    sh_snap = simulate_runner_snap(sec, px_sh, t_dec, t_close, -1, 19999.0, 20001.0, 20020.0, 19985.0, ZERO, predicate=lambda s, p, tt: True, runner_target=19970.0, snap_level=19985.0, rth=True)
    check('runner_short_snap', sh_snap['outcome'] == 'RUNNER_SNAP_STOP_HIT' and sh_snap['exit'] == 19986.0 and sh_snap['dollars'] == 26.0, sh_snap)
    sh_noloosen = simulate_runner_snap(sec, px_sh, t_dec, t_close, -1, 19999.0, 20001.0, 20020.0, 19985.0, ZERO, predicate=lambda s, p, tt: True, runner_target=19970.0, snap_level=20050.0, rth=True)
    check('runner_snap_never_loosens', sh_noloosen['outcome'] == 'RUNNER_TARGET_HIT' and sh_noloosen['exit'] == 19970.0, sh_noloosen)

    # 7) Stop before target touch: predicate must NEVER be called
    calls = []
    px_pre_stop = np.array([20000.0, 19979.0, 20016.0, 20020.0, 20030.0, 20040.0], dtype=float)
    pre_stop = simulate_runner_plain(sec, px_pre_stop, t_dec, t_close, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, predicate=lambda s, p, tt: calls.append(tt) or True, runner_target=20030.0, rth=True)
    check('runner_pre_stop_no_predicate', pre_stop['outcome'] == 'STOP_HIT' and not pre_stop['runner_activated'] and len(calls) == 0, (pre_stop, calls))

    # 8) Poisoned future tick causality check (cv-118): predicate must NEVER see any tick > t_touch
    sec_p = np.array([100.0, 150.0, 200.0, 200.001, 250.0, 400.0], dtype=float)
    px_p = np.array([20000.0, 20005.0, 20015.25, 999999.0, float('nan'), 20030.25], dtype=float)
    seen = {}
    def causal_pred(sec_slice, px_slice, t_touch):
        seen['max_sec'] = float(sec_slice.max())
        seen['len'] = len(sec_slice)
        seen['t_touch'] = t_touch
        seen['has_poison'] = bool(np.any(px_slice == 999999.0) or np.any(np.isnan(px_slice)))
        seen['has_base'] = sec_slice.base is not None or px_slice.base is not None
        seen['writeable'] = sec_slice.flags.writeable or px_slice.flags.writeable
        assert not seen['has_poison'], 'Poisoned future tick leaked to predicate!'
        assert np.all(sec_slice <= t_touch), 'Timestamp > t_touch leaked to predicate!'
        return True

    r_causal = simulate_runner_plain(sec_p, px_p, t_dec, t_close, +1, 19999.0, 20001.0, 19980.0, 20015.0, ZERO, predicate=causal_pred, runner_target=20030.0, rth=True, return_mtm=True)
    check('runner_predicate_strictly_causal', seen == {'max_sec': 200.0, 'len': 3, 't_touch': 200.0, 'has_poison': False, 'has_base': False, 'writeable': False}, seen)
    check('runner_mtm_min_mae', abs(min(p for _, p in r_causal['mtm_path']) - (-r_causal['mae_pts'] * fills.DOLLARS_PER_POINT)) < 1e-12, r_causal)


def test_leaderboard_trade_sd_and_as_of_cutoff():
    # 1) Synthetic cutoff_date test: fires on or after cutoff (incl. evening fire with trade_date < cutoff, session_date == cutoff)
    #    must NEVER leak into leaderboard_as_of(cutoff_date)
    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        rows = [
            # Before cutoff (2026-09-01)
            dict(id=1, trade_date='2026-09-01', session_date='2026-09-01', fired_at='2026-09-01 10:00:00',
                 create_lag_min=0.1, setup_type='PD_VAH_FADE_SHORT', origin_status='SHADOW',
                 is_cluster_primary=True, pass_real=True, valid_geometry=True, bet_class='VALUE_FADE',
                 base_level='PD_VAH', session='RTH', entry_kind='INSIDE', is_sim_forward=False,
                 sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                 sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=10.0),
            dict(id=2, trade_date='2026-09-01', session_date='2026-09-01', fired_at='2026-09-01 11:00:00',
                 create_lag_min=0.1, setup_type='PD_VAH_FADE_SHORT', origin_status='SHADOW',
                 is_cluster_primary=True, pass_real=True, valid_geometry=True, bet_class='VALUE_FADE',
                 base_level='PD_VAH', session='RTH', entry_kind='INSIDE', is_sim_forward=False,
                 sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                 sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=30.0),
            # Evening fire on 2026-09-01 belonging to session_date 2026-09-02 (== cutoff) -> MUST be excluded!
            dict(id=3, trade_date='2026-09-01', session_date='2026-09-02', fired_at='2026-09-01 21:00:00',
                 create_lag_min=0.1, setup_type='PD_VAH_FADE_SHORT', origin_status='SHADOW',
                 is_cluster_primary=True, pass_real=True, valid_geometry=True, bet_class='VALUE_FADE',
                 base_level='PD_VAH', session='GLOBEX', entry_kind='INSIDE', is_sim_forward=False,
                 sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                 sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=99999.0),
            # Fire after cutoff (2026-09-03) -> MUST be excluded!
            dict(id=4, trade_date='2026-09-03', session_date='2026-09-03', fired_at='2026-09-03 10:00:00',
                 create_lag_min=0.1, setup_type='PD_VAH_FADE_SHORT', origin_status='SHADOW',
                 is_cluster_primary=True, pass_real=True, valid_geometry=True, bet_class='VALUE_FADE',
                 base_level='PD_VAH', session='RTH', entry_kind='INSIDE', is_sim_forward=False,
                 sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
                 sim_exit_model='STOP_TARGET_EXPIRY', filled_R=True, dollars_R=-99999.0),
        ]
        pd.DataFrame(rows).to_parquet(sim_p, index=False)
        lb_cut = leaderboard_as_of('2026-09-02', sim_path=sim_p)
        check('asof_cutoff_field', lb_cut.get('cutoff_date') == '2026-09-02', lb_cut.get('cutoff_date'))
        check('asof_counts_strictly_before', lb_cut['counts']['total_simulated'] == 2 and lb_cut['counts']['session_max'] == '2026-09-01', lb_cut['counts'])
        check('asof_no_future_leak', lb_cut['all']['grand_mean'] == 20.0, lb_cut['all'])
        expected_sd = round(float(np.std([10.0, 30.0], ddof=1)), 2)
        check('asof_trade_sd_exact', lb_cut['all']['setups'][0]['trade_sd'] == expected_sd and lb_cut['all']['families'][0]['trade_sd'] == expected_sd, lb_cut['all']['setups'][0])

    # 2) Nightly full-sample output bit-identical to pre-change baseline apart from trade_sd and generatedAt
    baseline_p = os.path.join(ROOT, 'scratch', 'fire_sim', 'leaderboard_baseline.json')
    sim_real_p = os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
    fires_real_p = os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')
    gap_real_p = os.path.join(ROOT, 'scratch', 'fire_sim', 'live_gap.json')
    if not (os.path.exists(baseline_p) and os.path.exists(sim_real_p)):
        print('SKIP nightly_bit_identical_except_trade_sd: one-time J5 migration check (no baseline on disk); done by Claude 2026-11-22 by diffing old vs new leaderboard.py on the same inputs: identical apart from trade_sd')
    if os.path.exists(baseline_p) and os.path.exists(sim_real_p):
        baseline = json.load(open(baseline_p))
        with tempfile.TemporaryDirectory() as tmp:
            new_p = os.path.join(tmp, 'leaderboard_new.json')
            new_lb = build_leaderboard(sim_real_p, live_gap_path=gap_real_p, out_path=new_p, fires_path=fires_real_p)
            new_disk = json.load(open(new_p))

        def _strip_volatile(obj):
            c = json.loads(json.dumps(obj))
            c.pop('generatedAt', None)
            for board in ('market_mechanics', 'level', 'structure', 'other', 'all', 'rth', 'globex'):
                for k in ('families', 'levels', 'setups'):
                    for node in c[board][k]:
                        node.pop('trade_sd', None)
            return c

        # Verify trade_sd exists on every node and matches n >= 2 vs n < 2 rule
        for board in ('market_mechanics', 'level', 'structure', 'other', 'all', 'rth', 'globex'):
            for k in ('families', 'levels', 'setups'):
                for node in new_lb[board][k]:
                    check('nightly_has_trade_sd_key', 'trade_sd' in node, (board, k, node))
                    if node['n'] >= 2:
                        check('nightly_trade_sd_nonnull', node['trade_sd'] is not None and node['trade_sd'] >= 0.0, node)
                    else:
                        check('nightly_trade_sd_n1_none', node['trade_sd'] is None, node)

        check('nightly_bit_identical_except_trade_sd', _strip_volatile(new_disk) == _strip_volatile(baseline), 'diff vs baseline')


def test_cv051_flood_exclusion():
    import leaderboard as _LB
    df = pd.DataFrame({'fired_at': ['2026-08-19 16:22:00', '2026-08-19 15:59:00', '2026-08-19 18:00:00',
                                    '2026-09-17 16:30:00', '2026-07-08 16:30:00', '2026-07-09 17:59:59.5']})
    got = list(_LB.is_cv051_flood(df))
    check('cv051_flood_mask', got == [True, False, False, False, False, True], got)


def test_live_band_delay_fallback_and_bit_identity():
    # 1) live_band preserves REALISTIC 1-tick slip & through_ticks, and REALISTIC / STRESS constants are unchanged
    check('realistic_unchanged', fills.REALISTIC == fills.Band('REALISTIC', 15.0, 1, 1, 1), fills.REALISTIC)
    check('stress_unchanged', fills.STRESS == fills.Band('STRESS', 90.0, 3, 4, 2), fills.STRESS)
    lb_12 = fills.live_band(12.5)
    check('live_band_slip', lb_12.name == 'LIVE' and lb_12.delay_s == 12.5 and lb_12.slip(True) == 0.25 and lb_12.slip(False) == 0.25 and lb_12.through_ticks == 1, lb_12)
    check('parse_bands_default', parse_bands_arg('R,S') == ('R', 'S'), parse_bands_arg('R,S'))
    check('parse_bands_live', parse_bands_arg('realistic,stress,live') == ('R', 'S', 'LIVE'), parse_bands_arg('realistic,stress,live'))

    # 2) Family/source classification and n < 10 fallback to source distribution (incl. now_stamped)
    lag_cls = load_lag_classification([
        'VACUUM_EXP_LONG', 'AMT_TELL_SHORT', 'STACK_VOL_BREAK_LIVE_LONG',
        'STOP_SWEEP_LONG', 'OPEN_DRIVE_LONG', 'FAILED_AUCTION_LONG',
        'POC_ROTATION_JOIN_SHORT', 'TRT_LONG', 'FAILED_SWEEP_REVERSAL_LONG',
        'GLOBEX_VWAP_FADE_SHORT', 'GLOBEX_VWAP_MAGNET_LONG', 'RTH_VWAP_FADE_LONG', 'VWAP_MAGNET_LONG',
    ])
    check('lag_cls_sidecar', lag_cls['VACUUM_EXP_LONG'] == {'family': 'VACUUM_EXP', 'source': 'sidecar'}
          and lag_cls['AMT_TELL_SHORT'] == {'family': 'AMT_TELL', 'source': 'sidecar'}
          and lag_cls['STACK_VOL_BREAK_LIVE_LONG'] == {'family': 'STACK_VOL_BREAK', 'source': 'sidecar'}, lag_cls)
    check('lag_cls_now_vs_acd', lag_cls['GLOBEX_VWAP_FADE_SHORT'] == {'family': 'GLOBEX_VWAP', 'source': 'now_stamped'}
          and lag_cls['GLOBEX_VWAP_MAGNET_LONG'] == {'family': 'GLOBEX_VWAP_MAGNET', 'source': 'now_stamped'}
          and lag_cls['RTH_VWAP_FADE_LONG'] == {'family': 'RTH_VWAP', 'source': 'acd'}
          and lag_cls['VWAP_MAGNET_LONG'] == {'family': 'VWAP_MAGNET', 'source': 'acd'}, lag_cls)
    check('lag_cls_acd', lag_cls['STOP_SWEEP_LONG'] == {'family': 'STOP_SWEEP', 'source': 'acd'}
          and lag_cls['TRT_LONG'] == {'family': 'TRT', 'source': 'acd'}
          and lag_cls['FAILED_SWEEP_REVERSAL_LONG'] == {'family': 'FAILED_SWEEP_REVERSAL', 'source': 'acd'}, lag_cls)

    # 2b) live_lag.mjs excludes client_order_id LIKE '%M' and separates now_stamped from acd
    import subprocess
    lag_js = (
        "import { buildLiveLag } from './scripts/fire_sim/live_lag.mjs';"
        "const rows = ["
        "  { client_order_id: 'E1M', setup_type: 'STOP_SWEEP_LONG', is_now_stamped: false, lag_s: 150.0 },"
        "  { client_order_id: 'E2M', setup_type: 'OR5_HIGH_FADE_LONG', is_now_stamped: true, lag_s: 98.0 },"
        "  { client_order_id: 'E3', setup_type: 'STOP_SWEEP_LONG', is_now_stamped: false, lag_s: 91.0 },"
        "  { client_order_id: 'E4', setup_type: 'GLOBEX_VWAP_FADE_SHORT', is_now_stamped: true, lag_s: 0.7 },"
        "  { client_order_id: 'E5', setup_type: 'RTH_VWAP_FADE_LONG', is_now_stamped: true, lag_s: 2.0 },"
        "  { client_order_id: 'E6', setup_type: 'RTH_VWAP_FADE_LONG', is_now_stamped: false, lag_s: 73.0 },"
        "  { client_order_id: 'E7', setup_type: 'STACK_VOL_BREAK_LIVE_LONG', is_now_stamped: true, lag_s: 1.0 }"
        "];"
        "console.log(JSON.stringify(buildLiveLag(rows)));"
    )
    lag_proc = subprocess.run(['node', '--input-type=module', '-e', lag_js], capture_output=True, text=True, cwd=ROOT)
    check('live_lag_js_rc', lag_proc.returncode == 0, lag_proc.stderr)
    lag_out = json.loads(lag_proc.stdout.strip().splitlines()[-1])
    check('live_lag_excludes_m', lag_out['counts']['excluded_escalation_m'] == 2 and lag_out['counts']['kept'] == 5, lag_out['counts'])
    check('live_lag_sources_split', lag_out['by_source']['acd']['n'] == 2 and lag_out['by_source']['acd']['p50'] == 82.0
          and lag_out['by_source']['now_stamped']['n'] == 2 and lag_out['by_source']['now_stamped']['p50'] == 1.35
          and lag_out['by_source']['sidecar']['n'] == 1 and lag_out['by_source']['sidecar']['p50'] == 1.0, lag_out['by_source'])
    check('live_lag_rth_vwap_unpolluted', lag_out['families']['RTH_VWAP']['n'] == 1 and lag_out['families']['RTH_VWAP']['raw']['p50'] == 73.0
          and lag_out['families']['RTH_VWAP']['source'] == 'acd' and lag_out['families']['RTH_VWAP']['p50'] == 82.0, lag_out['families']['RTH_VWAP'])
    check('live_lag_globex_vwap_now', lag_out['families']['GLOBEX_VWAP']['source'] == 'now_stamped' and lag_out['families']['GLOBEX_VWAP']['p50'] == 1.35, lag_out['families']['GLOBEX_VWAP'])

    mock_lag = {
        'minFamilyN': 10,
        'by_source': {
            'sidecar': {'n': 150, 'p25': 7.5, 'p50': 11.64, 'p75': 16.0},
            'now_stamped': {'n': 20, 'p25': 0.72, 'p50': 1.0, 'p75': 1.92},
            'acd': {'n': 80, 'p25': 83.75, 'p50': 90.19, 'p75': 99.18},
        },
        'families': {
            'VACUUM_EXP': {'n': 128, 'p25': 7.75, 'p50': 11.63, 'p75': 15.73, 'source': 'sidecar', 'fallback': False},
            'AMT_TELL': {'n': 5, 'p25': 7.5, 'p50': 11.64, 'p75': 16.0, 'source': 'sidecar', 'fallback': True},
            'STOP_SWEEP': {'n': 7, 'p25': 83.75, 'p50': 90.19, 'p75': 99.18, 'source': 'acd', 'fallback': True},
            'POC_ROTATION_JOIN': {'n': 14, 'p25': 100.0, 'p50': 110.1, 'p75': 120.0, 'source': 'acd', 'fallback': False},
            'GLOBEX_VWAP': {'n': 9, 'p25': 0.72, 'p50': 1.0, 'p75': 1.92, 'source': 'now_stamped', 'fallback': True},
            'RTH_VWAP': {'n': 2, 'p25': 83.75, 'p50': 90.19, 'p75': 99.18, 'source': 'acd', 'fallback': True},
        },
    }
    d_vac, fb_vac = fills.resolve_live_delay('VACUUM_EXP', 'sidecar', mock_lag)
    d_amt, fb_amt = fills.resolve_live_delay('AMT_TELL', 'sidecar', mock_lag)
    d_swp, fb_swp = fills.resolve_live_delay('STOP_SWEEP', 'acd', mock_lag)
    d_fsr, fb_fsr = fills.resolve_live_delay('FAILED_SWEEP_REVERSAL', 'acd', mock_lag)
    d_poc, fb_poc = fills.resolve_live_delay('POC_ROTATION_JOIN', 'acd', mock_lag)
    d_gvf, fb_gvf = fills.resolve_live_delay('GLOBEX_VWAP', 'now_stamped', mock_lag)
    d_rvf, fb_rvf = fills.resolve_live_delay('RTH_VWAP', 'acd', mock_lag)
    check('live_delay_family_direct', d_vac == 11.63 and not fb_vac and d_poc == 110.1 and not fb_poc, (d_vac, fb_vac, d_poc, fb_poc))
    check('live_delay_fallback_n_lt_10', d_amt == 11.64 and fb_amt and d_swp == 90.19 and fb_swp, (d_amt, fb_amt, d_swp, fb_swp))
    check('live_delay_now_stamped_fallback', d_gvf == 1.0 and fb_gvf and d_rvf == 90.19 and fb_rvf, (d_gvf, fb_gvf, d_rvf, fb_rvf))
    check('live_delay_fallback_missing', d_fsr == 90.19 and fb_fsr, (d_fsr, fb_fsr))

    # 3) Hand-traced fires where later delay changes fill and outcome
    # Case A: entry escapes above entry_zone before 90.19s -> REALISTIC (15s) fills & hits target; LIVE (90.19s) is UNFILLED
    sec_a = np.array([0.0, 15.0, 60.0, 95.0, 150.0, 300.0], dtype=float)
    px_a = np.array([20000.0, 20001.0, 20006.0, 20008.0, 20020.25, 20025.0], dtype=float)
    r_a_real = simulate_fire(sec_a, px_a, 0.0, 400.0, +1, 20000.0, 20002.0, 19990.0, 20020.0, fills.REALISTIC, rth=True)
    r_a_live = simulate_fire(sec_a, px_a, 0.0, 400.0, +1, 20000.0, 20002.0, 19990.0, 20020.0, fills.live_band(d_swp), rth=True)
    # REALISTIC: entry = 20001.25, exit = 20020.0 -> (20020 - 20001.25)*2 - 2 = 35.5
    check('hand_traced_delay_misses_fill', r_a_real['filled'] and r_a_real['outcome'] == 'TARGET_HIT' and r_a_real['dollars'] == 35.5
          and (not r_a_live['filled']) and r_a_live['outcome'] == 'UNFILLED' and r_a_live['dollars'] == 0.0, (r_a_real, r_a_live))

    # Case B: later delay misses target rally at t=50, fills worse at t=95, and gets stopped at t=120
    sec_b = np.array([0.0, 15.0, 50.0, 95.0, 120.0, 200.0], dtype=float)
    px_b = np.array([19996.0, 19996.0, 20020.25, 20004.0, 19990.0, 20000.0], dtype=float)
    r_b_real = simulate_fire(sec_b, px_b, 0.0, 400.0, +1, 19995.0, 20005.0, 19990.0, 20020.0, fills.REALISTIC, rth=True)
    r_b_live = simulate_fire(sec_b, px_b, 0.0, 400.0, +1, 19995.0, 20005.0, 19990.0, 20020.0, fills.live_band(d_swp), rth=True)
    # REALISTIC: fills at t=15 (19996.25), hits t1=20020 at t=50 -> (20020 - 19996.25)*2 - 2 = 45.5
    # LIVE (90.19s): fills at t=95 (20004.25), hits stop=19990 at t=120 -> exit 19989.75 -> (19989.75 - 20004.25)*2 - 2 = -31.0
    check('hand_traced_delay_flips_outcome', r_b_real['outcome'] == 'TARGET_HIT' and r_b_real['dollars'] == 45.5
          and r_b_live['outcome'] == 'STOP_HIT' and r_b_live['dollars'] == -31.0, (r_b_real, r_b_live))

    # 4) End-to-end run_sim with --bands R,S vs R,S,LIVE on real 2026-11-16 ticks: R & S stay bit-identical
    with tempfile.TemporaryDirectory() as tmp:
        fires_p = os.path.join(tmp, 'fires.parquet')
        lag_p = os.path.join(tmp, 'live_lag.json')
        out_rs = os.path.join(tmp, 'out_rs.parquet')
        out_live = os.path.join(tmp, 'out_live.parquet')
        wm_rs = os.path.join(tmp, 'wm_rs.txt')
        wm_live = os.path.join(tmp, 'wm_live.txt')
        with open(lag_p, 'w') as f:
            json.dump(mock_lag, f)

        base_f = dict(
            trade_date='2026-11-16', session_date='2026-11-16',
            fired_at='2026-11-16 10:00:00', expires_at='2026-11-16 11:00:00',
            create_lag_min=0.1, origin_status='SHADOW', is_cluster_primary=True,
            pass_real=True, pass_mtm=True, bet_class='CONTINUATION_LEGACY',
            strategy_family='CONTINUATION', base_level='TEST', direction='LONG',
            is_long=1, entry_zone_low=25000.0, entry_zone_high=25005.0,
            stop_level=24980.0, t1_level=25025.0, price_at_detection=25002.0,
            session='RTH', entry_kind='INSIDE', is_sim_forward=False,
            sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY',
        )
        pd.DataFrame([
            {**base_f, 'id': 910001, 'setup_type': 'VACUUM_EXP_LONG', 'sim_exit_model': 'TIMED_VOLBAR_30'},
            {**base_f, 'id': 910002, 'setup_type': 'AMT_TELL_LONG', 'sim_exit_model': 'TIMED_STOP_120M'},
            {**base_f, 'id': 910003, 'setup_type': 'STOP_SWEEP_LONG', 'sim_exit_model': 'STOP_TARGET_EXPIRY'},
            {**base_f, 'id': 910004, 'setup_type': 'GLOBEX_VWAP_FADE_SHORT', 'create_lag_min': 0.0, 'session': 'GLOBEX', 'sim_exit_model': 'STOP_TARGET_EXPIRY'},
            {**base_f, 'id': 910005, 'setup_type': 'VWAP_MAGNET_LONG', 'create_lag_min': 1.5, 'sim_exit_model': 'STOP_TARGET_EXPIRY'},
        ]).to_parquet(fires_p, index=False)

        run_sim(fires_p, out_rs, wm_rs, backfill_from='2026-11-16', log_look=False, bands=('R', 'S'))
        run_sim(fires_p, out_live, wm_live, backfill_from='2026-11-16', log_look=False, live_lag_path=lag_p)  # default bands=('R','S','LIVE')
        df_rs = pd.read_parquet(out_rs).sort_values('id').reset_index(drop=True)
        df_live = pd.read_parquet(out_live).sort_values('id').reset_index(drop=True)

        check('rs_no_live_col', 'dollars_LIVE' not in df_rs.columns and 'dollars_LIVE' in df_live.columns, df_rs.columns.tolist())
        check('live_delays_assigned', list(df_live['delay_s_LIVE']) == [11.63, 11.64, 90.19, 1.0, 90.19], list(df_live['delay_s_LIVE']))
        for col in [c for c in df_rs.columns if c.endswith('_R') or c.endswith('_S')]:
            a = df_rs[col].values
            b = df_live[col].values
            if df_rs[col].dtype.kind in ('f', 'i', 'b'):
                same = np.array_equal(a, b, equal_nan=True) if df_rs[col].dtype.kind == 'f' else np.array_equal(a, b)
            else:
                same = list(a) == list(b)
            check(f'rs_bit_identical_{col}', same, (a, b))


def test_globex_a1_vol_scaling_hand_traced():
    # 1) Ratio computation, clamping [0.5, 2.0], and stop/target ratio preservation (cv-002) for LONG and SHORT
    s_15, t_15, r_15 = GEV.compute_a1_scaled_geometry(20000.0, 20000.0, 19980.0, 20030.0, +1, 0.00015, 0.00010)
    check('a1_long_15', abs(s_15 - 19970.0) < 1e-9 and abs(t_15 - 20045.0) < 1e-9 and abs(r_15 - 1.5) < 1e-12, (s_15, t_15, r_15))
    check('a1_cv002_ratio_15', abs((t_15 - 20000.0) / (20000.0 - s_15) - 1.5) < 1e-12, (s_15, t_15))

    s_hi, t_hi, r_hi = GEV.compute_a1_scaled_geometry(20000.0, 20000.0, 19980.0, 20030.0, +1, 0.00050, 0.00010)
    check('a1_clip_hi', (s_hi, t_hi, r_hi) == (19960.0, 20060.0, 2.0), (s_hi, t_hi, r_hi))

    s_lo, t_lo, r_lo = GEV.compute_a1_scaled_geometry(20000.0, 20000.0, 19980.0, 20030.0, +1, 0.00002, 0.00010)
    check('a1_clip_lo', (s_lo, t_lo, r_lo) == (19990.0, 20015.0, 0.5), (s_lo, t_lo, r_lo))

    s_sh, t_sh, r_sh = GEV.compute_a1_scaled_geometry(20000.0, 20000.0, 20020.0, 19970.0, -1, 0.00015, 0.00010)
    check('a1_short_15', abs(s_sh - 20030.0) < 1e-9 and abs(t_sh - 19955.0) < 1e-9 and abs(r_sh - 1.5) < 1e-12, (s_sh, t_sh, r_sh))

    # 2) Hand-traced Globex (rth=False) high-vol widening survives adverse dip and hits scaled target
    sec = np.array([3600.0, 3660.0, 3720.0, 3780.0], dtype=float)
    px_hi = np.array([20000.0, 19975.0, 20045.25, 20050.0], dtype=float)
    r_a0_hi = simulate_fire(sec, px_hi, 3600.0, 7200.0, +1, 20000.0, 20000.0, 19980.0, 20030.0, ZERO, rth=False)
    r_a1_hi = simulate_fire(sec, px_hi, 3600.0, 7200.0, +1, 20000.0, 20000.0, s_15, t_15, ZERO, rth=False)
    check('a1_hi_a0_stops', r_a0_hi['outcome'] == 'STOP_HIT' and r_a0_hi['dollars'] == -52.0, r_a0_hi)
    check('a1_hi_a1_wins', r_a1_hi['outcome'] == 'TARGET_HIT' and r_a1_hi['exit'] == 20045.0 and r_a1_hi['dollars'] == 88.0, r_a1_hi)

    # 3) Hand-traced Globex low-vol tightening (r=0.5) takes profit at 20015 before reversal stops A0
    px_lo = np.array([20000.0, 20015.25, 19975.0, 19970.0], dtype=float)
    r_a0_lo = simulate_fire(sec, px_lo, 3600.0, 7200.0, +1, 20000.0, 20000.0, 19980.0, 20030.0, ZERO, rth=False)
    r_a1_lo = simulate_fire(sec, px_lo, 3600.0, 7200.0, +1, 20000.0, 20000.0, s_lo, t_lo, ZERO, rth=False)
    check('a1_lo_a0_stops', r_a0_lo['outcome'] == 'STOP_HIT' and r_a0_lo['dollars'] == -52.0, r_a0_lo)
    check('a1_lo_a1_wins', r_a1_lo['outcome'] == 'TARGET_HIT' and r_a1_lo['exit'] == 20015.0 and r_a1_lo['dollars'] == 28.0, r_a1_lo)

    # 4) Causal cv-118 + sealed guard on synthetic NQ_minutes
    days = [f'2026-08-{i:02d}' for i in range(1, 21)]
    rows = []
    for di, d in enumerate(days):
        base_p = 20000.0 + di * 5.0
        for m_sec in range(0, 55800, 60):
            drift = 2.0 * ((m_sec // 60) % 5 - 2)
            rows.append({'date': d, 'sec': m_sec, 'o': base_p, 'h': base_p + 2.0, 'l': base_p - 2.0, 'c': base_p + drift, 'v': 10, 'code': 'NQU6'})
    mn = pd.DataFrame(rows)
    ctx_clean = GEV.build_globex_ewma_context(mn, span=30, rolling_sessions=60, min_sessions=15)
    target_d = days[-1]
    sig_clean = GEV.lookup_causal_sigma(ctx_clean, target_d, 7500.0)
    med_clean = ctx_clean['seg_median'][target_d]['asia']
    check('a1_ctx_populated', sig_clean is not None and med_clean is not None and med_clean > 0, (sig_clean, med_clean))

    # Poison current bar (sec=7500, unclosed at t_dec=7500) and future bar (sec=7560) on target_d
    mn_poison = mn.copy()
    mask_future = (mn_poison['date'] == target_d) & (mn_poison['sec'] >= 7500)
    mn_poison.loc[mask_future, 'c'] = 25000.0
    ctx_poison = GEV.build_globex_ewma_context(mn_poison, span=30, rolling_sessions=60, min_sessions=15)
    sig_poison = GEV.lookup_causal_sigma(ctx_poison, target_d, 7500.0)
    med_poison = ctx_poison['seg_median'][target_d]['asia']
    check('a1_cv118_causal_sigma', abs(sig_clean - sig_poison) < 1e-12, (sig_clean, sig_poison))
    check('a1_cv118_causal_median', abs(med_clean - med_poison) < 1e-12, (med_clean, med_poison))

    # Sealed window guard
    sealed_caught = False
    try:
        GEV.assert_no_sealed(['2026-06-14'], label='test')
    except RuntimeError:
        sealed_caught = True
    check('a1_sealed_guard', sealed_caught, 'failed to reject 2026-06-14')


def test_globex_a2_runner_snap_hand_traced():
    # Synthetic EWMA LUT for session '2026-09-10':
    #   bar 3540 (closed before t_dec=3600) -> sigma_fire = 0.0005
    #   bar 3660 (closed before t_touch=3720) -> 0.0008 (expanding) or 0.0004 (contracting)
    #   bar 3720 (NOT closed at t_touch=3720!) -> poisoned 999.0 to verify cv-118 causality
    grid = np.array([3540, 3600, 3660, 3720, 3780], dtype=np.int64)
    ctx_exp = {'span': 30, 'ewma_lut': {'2026-09-10': (grid, np.array([0.0005, 0.0005, 0.0008, 999.0, 999.0]))}, 'seg_median': {}, 'p67': {}}
    ctx_con = {'span': 30, 'ewma_lut': {'2026-09-10': (grid, np.array([0.0005, 0.0005, 0.0004, 999.0, 999.0]))}, 'seg_median': {}, 'p67': {}}

    t_dec = 3600.0
    sig_fire = GEV.lookup_causal_sigma(ctx_exp, '2026-09-10', t_dec)
    check('a2_sig_fire', abs(sig_fire - 0.0005) < 1e-12, sig_fire)

    band = fills.live_band(10.0)  # delay 10s, Globex 1-tick slip = 0.25, 1-tick through = 0.25
    pred_exp = GEV.make_globex_ewma_expanding_predicate(ctx_exp, '2026-09-10', t_dec, sig_fire)
    pred_con = GEV.make_globex_ewma_expanding_predicate(ctx_con, '2026-09-10', t_dec, sig_fire)

    # 1) Expanding EWMA at touch (t=3720), then reversal to 20019.50 at t=3780 and collapse to 19975 at t=3840:
    #    A0 exits at t1=20020.0 -> (20020.0 - 20000.25)*2 - 2 = 37.5
    #    A2 snaps stop to t1=20020.0 (cv-035), stops at t=3780 (exit = 20019.50 - 0.25 = 20019.25) -> (20019.25 - 20000.25)*2 - 2 = 36.0
    sec_1 = np.array([3600.0, 3610.0, 3720.0, 3780.0, 3840.0], dtype=float)
    px_rev = np.array([20000.0, 20000.0, 20020.25, 20019.50, 19975.0], dtype=float)
    r_a0 = simulate_fire(sec_1, px_rev, t_dec, 4000.0, +1, 20000.0, 20000.0, 19980.0, 20020.0, band, rth=False)
    r_a2_rev = simulate_runner_snap(sec_1, px_rev, t_dec, 4000.0, +1, 20000.0, 20000.0, 19980.0, 20020.0, band, predicate=pred_exp, rth=False)
    check('a2_a0_base', r_a0['outcome'] == 'TARGET_HIT' and r_a0['dollars'] == 37.5, r_a0)
    check('a2_snap_preserves_floor', r_a2_rev['runner_activated'] and r_a2_rev['outcome'] == 'RUNNER_SNAP_STOP_HIT' and r_a2_rev['exit'] == 20019.25 and r_a2_rev['dollars'] == 36.0, r_a2_rev)

    # 2) Expanding EWMA at touch (t=3720), price runs to expiry t_close=3840 (px=20040.0 -> exit=20039.75 -> dollars=77.0)
    px_run = np.array([20000.0, 20000.0, 20020.25, 20030.0, 20040.0], dtype=float)
    r_a2_run = simulate_runner_snap(sec_1, px_run, t_dec, 3840.0, +1, 20000.0, 20000.0, 19980.0, 20020.0, band, predicate=pred_exp, rth=False)
    check('a2_runner_expiry_win', r_a2_run['runner_activated'] and r_a2_run['outcome'] == 'RUNNER_TIME_EXPIRED' and r_a2_run['t_exit'] == 3840.0 and r_a2_run['exit'] == 20039.75 and r_a2_run['dollars'] == 77.0, r_a2_run)

    # 3) Contracting EWMA at touch (0.0004 <= 0.0005) -> exits at TARGET_HIT bit-identical to A0
    r_a2_con = simulate_runner_snap(sec_1, px_run, t_dec, 3840.0, +1, 20000.0, 20000.0, 19980.0, 20020.0, band, predicate=pred_con, rth=False)
    check('a2_contracting_matches_a0', (not r_a2_con['runner_activated']) and r_a2_con['outcome'] == 'TARGET_HIT' and r_a2_con['dollars'] == 37.5, r_a2_con)

    # 4) Same-minute touch (t_touch=3640 -> c_touch=3540 == c_fire) must return False even if bar 3600 has huge sigma
    ctx_same = {'span': 30, 'ewma_lut': {'2026-09-10': (grid, np.array([0.0005, 999.0, 999.0, 999.0, 999.0]))}, 'seg_median': {}, 'p67': {}}
    pred_same = GEV.make_globex_ewma_expanding_predicate(ctx_same, '2026-09-10', t_dec, 0.0005)
    check('a2_same_minute_false', pred_same(np.array([3600.0, 3640.0]), np.array([20000.0, 20020.25]), 3640.0) is False, 'same minute should not trigger')


def test_globex_b1_b3_and_v1_v4_hand_traced():
    # 1) B1 (2R from LIVE fill, stop unchanged):
    #    entry_zone=[20000, 20002], stop=19990, designed T1=20015 (1.5R from 20000).
    #    band = live_band(10.0) -> Globex 1-tick slip = 0.25, through = 0.25.
    #    At t_ent=3610, p0=20001.0 (inside zone) -> LIVE entry = 20001.25!
    #    R from LIVE fill = 20001.25 - 19990.0 = 11.25 pts -> 2R target = 20001.25 + 22.50 = 20023.75!
    #    (Notice 2R from entry_ref=20001 would be 20023.00, NOT 20023.75!)
    #    Tick path hits 20023.25 at t=3700 (does NOT fill 20023.75+0.25), then hits 20024.00 at t=3800 -> B1 TARGET_HIT at 20023.75.
    band = fills.live_band(10.0)
    sec = np.array([3600.0, 3610.0, 3700.0, 3800.0, 3900.0], dtype=float)
    px = np.array([20000.0, 20001.0, 20023.25, 20024.00, 20010.0], dtype=float)
    ent = fills.live_band(10.0)
    t1_b1, ok_r = GTV.compute_r_target(20001.25, 19990.0, 20015.0, +1, 2.0)
    check('b1_target_from_live_fill', ok_r and abs(t1_b1 - 20023.75) < 1e-9, (t1_b1, ok_r))
    r_b0 = simulate_fire(sec, px, 3600.0, 4000.0, +1, 20000.0, 20002.0, 19990.0, 20015.0, ent, rth=False)
    r_b1 = simulate_fire(sec, px, 3600.0, 4000.0, +1, 20000.0, 20002.0, 19990.0, t1_b1, ent, rth=False)
    # B0 fills target 20015.0 at t=3700 -> (20015 - 20001.25)*2 - 2 = 25.5
    # B1 fills target 20023.75 at t=3800 -> (20023.75 - 20001.25)*2 - 2 = 43.0
    check('b1_hand_traced_live_fill_2r', r_b0['outcome'] == 'TARGET_HIT' and r_b0['dollars'] == 25.5
          and r_b1['outcome'] == 'TARGET_HIT' and r_b1['t_exit'] == 3800.0 and r_b1['exit'] == 20023.75 and r_b1['dollars'] == 43.0, (r_b0, r_b1))

    # 2) B3 (next structural level beyond T1 in trade direction chosen causally from level_context):
    #    Causal active_levels_at_time test: PD_HIGH=20020 (static), GLOBEX_VWAP computed from closed bars strictly <= t_dec.
    #    Unclosed bar at sec=3600 (at t_dec=3600) has poisoned price 20018.0 -> must NOT leak into GLOBEX_VWAP!
    #    Closed bar at sec=3540 sets GLOBEX_VWAP = 20000.0 (below T1=20015.0).
    #    Static levels: PD_HIGH=20020.0 (within 3R=20035.0), PW_HIGH=20050.0 (beyond 3R=20035.0 -> excluded).
    #    So B3 must pick PD_HIGH=20020.0; if only PW_HIGH=20050.0 exists (> 3R), B3 falls back to designed T1=20015.0.
    mn_sess = pd.DataFrame([
        {'date': '2026-09-10', 'sec': 3540.0, 'o': 20000.0, 'h': 20000.0, 'l': 20000.0, 'c': 20000.0, 'v': 100},
        {'date': '2026-09-10', 'sec': 3600.0, 'o': 20018.0, 'h': 20018.0, 'l': 20018.0, 'c': 20018.0, 'v': 100000},
    ])
    act = LC.active_levels_at_time('2026-09-10', 3600.0, {'PD_HIGH': (20020.0, 'PRIOR_DAY'), 'PW_HIGH': (20050.0, 'WEEKLY')}, None, False, mn_sess)
    check('b3_causal_vwap_no_unclosed', abs(act['GLOBEX_VWAP'][0] - 20000.0) < 1e-9, act['GLOBEX_VWAP'])
    t1_b3, lvl_b3, used_b3 = GTV.choose_b3_target(20001.25, 19990.0, 20015.0, +1, act)
    check('b3_picks_pd_high_within_3r', used_b3 and lvl_b3 == 'PD_HIGH' and t1_b3 == 20020.0, (t1_b3, lvl_b3, used_b3))

    # Fallback when nearest level beyond T1 exceeds 3R (3R from 20001.25 with stop 19990 -> 20035.0)
    t1_b3_fb, lvl_b3_fb, used_b3_fb = GTV.choose_b3_target(20001.25, 19990.0, 20015.0, +1, {'PW_HIGH': (20050.0, 'WEEKLY')})
    check('b3_fallback_beyond_3r', (not used_b3_fb) and lvl_b3_fb is None and t1_b3_fb == 20015.0, (t1_b3_fb, lvl_b3_fb, used_b3_fb))

    # Causal prefix test: when a closed bar at sec=3540 puts GLOBEX_VWAP=20018.0 (between T1=20015 and PD_HIGH=20020),
    # B3 switches to GLOBEX_VWAP=20018.0; when that bar is at sec=3600 (unclosed at t_dec=3600), it stays PD_HIGH=20020.0.
    mn_closed_vwap = pd.DataFrame([
        {'date': '2026-09-10', 'sec': 3540.0, 'o': 20018.0, 'h': 20018.0, 'l': 20018.0, 'c': 20018.0, 'v': 100},
    ])
    act_closed = LC.active_levels_at_time('2026-09-10', 3600.0, {'PD_HIGH': (20020.0, 'PRIOR_DAY')}, None, False, mn_closed_vwap)
    t1_b3_vwap, lvl_b3_vwap, used_b3_vwap = GTV.choose_b3_target(20001.25, 19990.0, 20015.0, +1, act_closed)
    check('b3_picks_causal_closed_vwap', used_b3_vwap and lvl_b3_vwap == 'GLOBEX_VWAP' and abs(t1_b3_vwap - 20018.0) < 1e-9, (t1_b3_vwap, lvl_b3_vwap))

    # 3) V1 (hold 20 x 500V bars) and V4 (stop x 1.50, hold 30 x 500V bars) hand-traced:
    #    t_dec=3600, entry=20000 (ZERO band), stop_designed=19980 (dist=20 -> V4 stop=19970).
    #    Volume ticks after t_dec: 5000 vol every 60s (= 10 x 500V bars per tick):
    #      t=3610 (vol 100, px=20000, fill tick)
    #      t=3660 (cum after t_dec = 10,000 = 20 x 500V bars, px=20010 -> V1 exits TIME_EXPIRED at 20010, +$18.0)
    #      t=3720 (cum = 15,000 = 30 bars, px=19975 -> breaches V0 stop 19980 -> V0 STOP_HIT at 19975, -$52.0; V4 survives stop 19970 and exits TIME_EXPIRED at 19975, -$52.0? Make t=3720 px=19975 then t=3780 px=20020!)
    #    Let's put bar 25 (cum 12,500) at t=3690 px=19975 (stops V0 at 19975, V4 holds above 19970) and bar 30 (cum 15,000) at t=3720 px=20015 (V4 exits TIME_EXPIRED +$28.0)!
    sec_v = np.array([3600.0, 3610.0, 3660.0, 3690.0, 3720.0, 3780.0], dtype=float)
    px_v = np.array([20000.0, 20000.0, 20010.0, 19975.0, 20015.0, 20030.0], dtype=float)
    size_v = np.array([100, 5000, 5000, 2500, 2500, 7500], dtype=np.int64)
    # Cum after t_dec=3600:
    #   t=3610: 5,000 (10 bars)
    #   t=3660: 10,000 (20 bars) -> V1 t_end = 3660.0 -> exits 20010.0 (+$18.0)
    #   t=3690: 12,500 (25 bars) -> px=19975 <= 19980 (V0 stop!) -> V0 STOP_HIT at 19975.0 (-$52.0)
    #   t=3720: 15,000 (30 bars) -> V4 t_end = 3720.0 -> stop_v4=19970 untouched -> V4 TIME_EXPIRED at 20015.0 (+$28.0)
    stop_v4 = GTV.compute_vacuum_scaled_stop(20000.0, 20000.0, 19980.0, +1, 1.50)
    check('v4_stop_150x', abs(stop_v4 - 19970.0) < 1e-9, stop_v4)
    r_v0 = simulate_volbar_timed_fire(sec_v, px_v, size_v, 3600.0, 4000.0, +1, 20000.0, 20000.0, 19980.0, ZERO, vol_per_bar=500, hold_bars=30, rth=False)
    r_v1 = simulate_volbar_timed_fire(sec_v, px_v, size_v, 3600.0, 4000.0, +1, 20000.0, 20000.0, 19980.0, ZERO, vol_per_bar=500, hold_bars=20, rth=False)
    r_v4 = simulate_volbar_timed_fire(sec_v, px_v, size_v, 3600.0, 4000.0, +1, 20000.0, 20000.0, stop_v4, ZERO, vol_per_bar=500, hold_bars=30, rth=False)
    check('v0_stops_before_30bars', r_v0['outcome'] == 'STOP_HIT' and r_v0['t_exit'] == 3690.0 and r_v0['dollars'] == -52.0, r_v0)
    check('v1_exits_at_20bars', r_v1['outcome'] == 'TIME_EXPIRED' and r_v1['t_exit'] == 3660.0 and r_v1['exit'] == 20010.0 and r_v1['dollars'] == 18.0, r_v1)
    check('v4_survives_and_wins_30bars', r_v4['outcome'] == 'TIME_EXPIRED' and r_v4['t_exit'] == 3720.0 and r_v4['exit'] == 20015.0 and r_v4['dollars'] == 28.0, r_v4)
def test_live_headline_and_rs_bit_identity():
    with tempfile.TemporaryDirectory() as tmp:
        sim_live_p = os.path.join(tmp, 'sim_live.parquet')
        sim_rs_p = os.path.join(tmp, 'sim_rs.parquet')
        cum_live_p = os.path.join(tmp, 'cum_live.json')
        cum_rs_p = os.path.join(tmp, 'cum_rs.json')

        base = dict(
            fired_at='2026-11-10 10:00:00', expires_at='2026-11-10 11:00:00',
            create_lag_min=0.2, origin_status='SHADOW',
            is_cluster_primary=True, pass_real=True, pass_mtm=True,
            bet_class='VALUE_FADE', strategy_family='MEAN_REVERSION', base_level='TEST',
            direction='LONG', session='RTH', entry_kind='INSIDE',
            is_sim_forward=False, sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            sim_exit_model='STOP_TARGET_EXPIRY', valid_geometry=True,
            filled_R=True, filled_S=True, filled_LIVE=True,
        )
        rows = []
        for i in range(10):
            d = f'2026-11-{10 + (i % 2):02d}'
            rows.append({**base, 'id': 10 + i, 'trade_date': d, 'session_date': d,
                         'setup_type': 'STOP_SWEEP_LONG', 'dollars_LIVE': -12.0, 'dollars_R': 20.0, 'dollars_S': -24.0})
            rows.append({**base, 'id': 30 + i, 'trade_date': d, 'session_date': d,
                         'setup_type': 'VACUUM_EXP_LONG', 'sim_exit_model': 'TIMED_VOLBAR_30',
                         'dollars_LIVE': 32.0, 'dollars_R': 30.0, 'dollars_S': 14.0})
            rows.append({**base, 'id': 50 + i, 'trade_date': d, 'session_date': d,
                         'setup_type': 'PD_VAH_FADE_SHORT', 'dollars_LIVE': 4.0, 'dollars_R': 6.0, 'dollars_S': -2.0})
        # Blind SIM_FORWARD_TEST row (>= addedDate 2026-11-12) MUST remain masked across LIVE/R/S
        rows.append({
            **base, 'id': 999, 'trade_date': '2026-11-13', 'session_date': '2026-11-13',
            'setup_type': 'IB_HIGH_FADE_SHORT', 'is_sim_forward': True,
            'sim_forward_added_date': '2026-11-12', 'sim_forward_read_at': 60, 'sim_forward_prereg': 'A30',
            'dollars_LIVE': 9999.0, 'dollars_R': 9999.0, 'dollars_S': 9999.0,
        })
        df_live = pd.DataFrame(rows)
        df_rs = df_live.drop(columns=['filled_LIVE', 'dollars_LIVE'])
        df_live.to_parquet(sim_live_p, index=False)
        df_rs.to_parquet(sim_rs_p, index=False)

        lb_live = build_leaderboard(sim_live_p)
        lb_rs = build_leaderboard(sim_rs_p)
        check('lb_headline_is_live', lb_live['headline_band'] == 'LIVE' and lb_rs['headline_band'] == 'STRESS (LIVE missing)', (lb_live['headline_band'], lb_rs['headline_band']))
        check('lb_rs_fallback_is_stress', lb_rs['headline_fallback']['band'] == 'STRESS' and lb_rs['market_mechanics']['grand_mean'] == lb_rs['market_mechanics']['bands']['stress']['grand_mean'], (lb_rs['headline_fallback'], lb_rs['market_mechanics']))
        check('lb_live_differs_from_r', lb_live['market_mechanics']['grand_mean'] != lb_rs['market_mechanics']['bands']['realistic']['grand_mean'], (lb_live['market_mechanics']['grand_mean'], lb_rs['market_mechanics']['bands']))
        check('lb_fast_fill_matches_r_exact', lb_live['market_mechanics']['bands']['realistic']['grand_mean'] == lb_rs['market_mechanics']['bands']['realistic']['grand_mean'], (lb_live['market_mechanics']['bands'], lb_rs['market_mechanics']['bands']))
        check('lb_slow_fill_matches_s_exact', lb_live['market_mechanics']['bands']['stress']['grand_mean'] == lb_rs['market_mechanics']['grand_mean'], lb_live['market_mechanics']['bands'])
        for fam_l in lb_live['market_mechanics']['families']:
            fam_r = next(x for x in lb_rs['market_mechanics']['families'] if x['family'] == fam_l['family'])
            check(f'lb_fam_fast_fill_{fam_l["family"]}', fam_l['fast_fill']['shrunk_mean'] == fam_r['fast_fill']['shrunk_mean'] and fam_l['fast_fill']['ci80'] == fam_r['fast_fill']['ci80'], (fam_l, fam_r))
            check(f'lb_fam_slow_fill_{fam_l["family"]}', fam_l['slow_fill']['shrunk_mean'] == fam_r['shrunk_mean'], (fam_l, fam_r))
        check('lb_blind_still_masked', lb_live['counts']['blind_masked'] == 1 and 'IB_HIGH_FADE_SHORT' not in {s['setup_type'] for s in lb_live['all']['setups']}, lb_live['counts'])

        cp_live = build_cum_pnl(sim_live_p, out_path=cum_live_p)
        cp_rs = build_cum_pnl(sim_rs_p, out_path=cum_rs_p)
        check('cum_headline_is_live', cp_live['headline_band'] == 'live' and 'live' in cp_live and cp_rs['headline_band'] == 'stress' and 'live' not in cp_rs and cp_rs['headline_label'] == 'STRESS (LIVE missing)', (cp_live['headline_band'], cp_rs['headline_band'], cp_rs.get('headline_label')))
        check('cum_blind_masked_all_bands', '2026-11-13' not in cp_live['dates'] and cp_live['counts']['blind_masked'] == 1, cp_live['dates'])
        check('cum_r_bit_identical', cp_live['realistic'] == cp_rs['realistic'], (cp_live['realistic'], cp_rs['realistic']))
        check('cum_s_bit_identical', cp_live['stress'] == cp_rs['stress'], (cp_live['stress'], cp_rs['stress']))
        check('cum_live_exact_final', cp_live['live']['all'][-1] == 240.0 and cp_live['realistic']['all'][-1] == 560.0 and cp_live['stress']['all'][-1] == -120.0, (cp_live['live']['all'], cp_live['realistic']['all'], cp_live['stress']['all']))

        # Partial _L missing: rows lacking dollars_LIVE fall back to S and are explicitly labelled
        sim_part_p = os.path.join(tmp, 'sim_part.parquet')
        df_part = df_live.copy()
        df_part['filled_LIVE'] = df_part['filled_LIVE'].astype('boolean')
        df_part.loc[df_part['trade_date'] == '2026-11-10', 'dollars_LIVE'] = np.nan
        df_part.loc[df_part['trade_date'] == '2026-11-10', 'filled_LIVE'] = pd.NA
        df_part.to_parquet(sim_part_p, index=False)
        lb_part = build_leaderboard(sim_part_p)
        cp_part = build_cum_pnl(sim_part_p)
        check('lb_partial_fallback_labelled', 'fallback S' in lb_part['headline_band'] and lb_part['headline_fallback']['band'] == 'STRESS' and lb_part['headline_fallback']['n_missing'] == 15, (lb_part['headline_band'], lb_part['headline_fallback']))
        check('lb_partial_no_nan_mean', lb_part['market_mechanics']['grand_mean'] is not None and np.isfinite(lb_part['market_mechanics']['grand_mean']), lb_part['market_mechanics'])
        check('cum_partial_fallback_labelled', cp_part['headline_band'] == 'live' and cp_part['live_fallback']['band'] == 'stress' and cp_part['live_fallback']['n_missing'] == 15, cp_part['live_fallback'])
        # 2026-11-10 uses S (-24+14-2)*5 = -60; 2026-11-11 uses LIVE (-12+32+4)*5 = +120 -> cumulative = +60.0
        check('cum_partial_exact_final', cp_part['live']['all'][-1] == 60.0, cp_part['live']['all'])


def test_backfill_band_live_resumable_and_touches_only_live_cols():
    mock_lag = {
        'minFamilyN': 10,
        'by_source': {
            'sidecar': {'n': 150, 'p25': 7.5, 'p50': 11.64, 'p75': 16.0},
            'now_stamped': {'n': 20, 'p25': 0.72, 'p50': 1.0, 'p75': 1.92},
            'acd': {'n': 80, 'p25': 83.75, 'p50': 90.19, 'p75': 99.18},
        },
        'families': {
            'VACUUM_EXP': {'n': 128, 'p25': 7.75, 'p50': 11.63, 'p75': 15.73, 'source': 'sidecar', 'fallback': False},
            'STOP_SWEEP': {'n': 7, 'p25': 83.75, 'p50': 90.19, 'p75': 99.18, 'source': 'acd', 'fallback': True},
        },
    }
    with tempfile.TemporaryDirectory() as tmp:
        fires_p = os.path.join(tmp, 'fires.parquet')
        out_rs_p = os.path.join(tmp, 'out_rs.parquet')
        out_bf_p = os.path.join(tmp, 'out_bf.parquet')
        out_full_p = os.path.join(tmp, 'out_full.parquet')
        wm_rs_p = os.path.join(tmp, 'wm_rs.txt')
        wm_full_p = os.path.join(tmp, 'wm_full.txt')
        lag_p = os.path.join(tmp, 'live_lag.json')
        with open(lag_p, 'w') as f:
            json.dump(mock_lag, f)

        base_f = dict(
            origin_status='SHADOW', is_cluster_primary=True, pass_real=True, pass_mtm=True,
            bet_class='CONTINUATION_LEGACY', strategy_family='CONTINUATION', base_level='TEST',
            direction='LONG', is_long=1, entry_zone_low=25000.0, entry_zone_high=25005.0,
            stop_level=24980.0, t1_level=25025.0, price_at_detection=25002.0,
            session='RTH', entry_kind='INSIDE', is_sim_forward=False,
            sim_forward_added_date=None, sim_forward_read_at=np.nan, sim_forward_prereg=None,
            create_lag_min=0.1,
        )
        pd.DataFrame([
            {**base_f, 'id': 920001, 'trade_date': '2026-11-16', 'session_date': '2026-11-16',
             'fired_at': '2026-11-16 10:00:00', 'expires_at': '2026-11-16 11:00:00',
             'setup_type': 'VACUUM_EXP_LONG', 'sim_exit_model': 'TIMED_VOLBAR_30'},
            {**base_f, 'id': 920002, 'trade_date': '2026-11-17', 'session_date': '2026-11-17',
             'fired_at': '2026-11-17 10:00:00', 'expires_at': '2026-11-17 11:00:00',
             'setup_type': 'STOP_SWEEP_LONG', 'sim_exit_model': 'STOP_TARGET_EXPIRY'},
        ]).to_parquet(fires_p, index=False)

        run_sim(fires_p, out_rs_p, wm_rs_p, backfill_from='2026-11-16', log_look=False, bands=('R', 'S'))
        run_sim(fires_p, out_full_p, wm_full_p, backfill_from='2026-11-16', log_look=False, bands=('R', 'S', 'LIVE'), live_lag_path=lag_p)
        df_rs = pd.read_parquet(out_rs_p).sort_values('id').reset_index(drop=True)
        df_rs.to_parquet(out_bf_p, index=False)
        df_full = pd.read_parquet(out_full_p).sort_values('id').reset_index(drop=True)

        # Step 1: 1-session capped backfill -> only 2026-11-16 populated, 2026-11-17 remains NaN
        r_step1 = backfill_live_band(fires_p, out_bf_p, live_lag_path=lag_p, log_look=False, max_sessions=1)
        check('bf_step1_counts', r_step1['sessions'] == 1 and r_step1['backfilled_rows'] == 1 and r_step1['remaining_missing'] == 1, r_step1)
        df_mid = pd.read_parquet(out_bf_p).sort_values('id').reset_index(drop=True)
        check('bf_step1_partial_mask', pd.notna(df_mid.loc[0, 'dollars_LIVE']) and pd.isna(df_mid.loc[1, 'dollars_LIVE']), df_mid[['id', 'dollars_LIVE']])

        # Step 2: resume backfill -> completes remaining 2026-11-17 session
        r_step2 = backfill_live_band(fires_p, out_bf_p, live_lag_path=lag_p, log_look=False)
        check('bf_step2_counts', r_step2['sessions'] == 1 and r_step2['backfilled_rows'] == 1 and r_step2['remaining_missing'] == 0, r_step2)

        # Step 3: idempotent no-op when all rows already have LIVE
        r_step3 = backfill_live_band(fires_p, out_bf_p, live_lag_path=lag_p, log_look=False)
        check('bf_step3_noop', r_step3['sessions'] == 0 and r_step3['backfilled_rows'] == 0, r_step3)

        df_bf = pd.read_parquet(out_bf_p).sort_values('id').reset_index(drop=True)
        # Non-LIVE columns (R, S, simulated_at, metadata) must be bit-identical to pre-backfill out_rs
        for col in df_rs.columns:
            a = df_rs[col].values
            b = df_bf[col].values
            same = np.array_equal(a, b, equal_nan=True) if df_rs[col].dtype.kind == 'f' else (
                np.array_equal(a, b) if df_rs[col].dtype.kind in ('i', 'b') else list(a) == list(b)
            )
            check(f'bf_untouched_{col}', same, (a, b))
        # LIVE columns must match full R,S,LIVE run exactly
        for col in [c for c in df_full.columns if c.endswith('_LIVE')]:
            a = df_full[col].values
            b = df_bf[col].values
            same = np.array_equal(a, b, equal_nan=True) if df_full[col].dtype.kind == 'f' else (
                np.array_equal(a, b) if df_full[col].dtype.kind in ('i', 'b') else list(a) == list(b)
            )
            check(f'bf_matches_full_{col}', same, (a, b))


def test_market_entry_and_tell_detector_exit_20261126():
    """2026-11-26 sim-fidelity fix: (1) a MARKET-entry fire fills at the arrival tick even when price ran away from its zone
    (the old LIMIT treatment waited for a free pullback or skipped the trade); (2) TELL_DETECTOR_EXIT exits at the tell's own decision time."""
    from simulate_fires import entry_bounds, simulate_fire_by_model, MARKET_OPEN_ZONE
    check('entry_bounds_limit', entry_bounds('PD_VAH_FADE_SHORT', 100.0, 101.0, 0) == (100.0, 101.0))
    check('entry_bounds_market', entry_bounds('AMT_TELL_SHORT', 100.0, 101.0, 1) == MARKET_OPEN_ZONE)
    check('entry_bounds_odte', entry_bounds('ODTE_ORB_LONG', 100.0, 101.0, None) == MARKET_OPEN_ZONE)
    check('entry_bounds_nan_flag', entry_bounds('X_LONG', 100.0, 101.0, float('nan')) == (100.0, 101.0))
    sec = np.arange(0.0, 20000.0, 10.0)
    # SHORT at zone 20000; price runs DOWN (favorable... no: away for a LONG). Use a LONG at 20000 whose price is 20010 at arrival and never returns.
    p = np.full(len(sec), 20010.0)
    p[sec >= 9000.0] = 20060.0
    lim = simulate_fire_by_model(sec, p, np.ones(len(sec)), 1000.0, 15000.0, +1, 20000.0, 20000.0, 19950.0, 25000.0, ZERO, 'TIMED_STOP_EXPIRY', rth=True)
    check('limit_never_returns_unfilled', not lim['filled'], lim)
    mkt = simulate_fire_by_model(sec, p, np.ones(len(sec)), 1000.0, 15000.0, +1, *MARKET_OPEN_ZONE, 19950.0, 25000.0, ZERO, 'TIMED_STOP_EXPIRY', rth=True)
    check('market_fills_at_arrival', mkt['filled'] and mkt['entry'] == 20010.0 and mkt['t_entry'] == 1000.0, mkt)
    # Tell exit: decision at 5000 s -> exits at 5000 (price 20010) even though it would run to 20060 later; None -> runs to t_close
    te = simulate_fire_by_model(sec, p, np.ones(len(sec)), 1000.0, 15000.0, +1, *MARKET_OPEN_ZONE, 19950.0, 25000.0, ZERO, 'TELL_DETECTOR_EXIT', rth=True, tell_exit_s=5000.0)
    check('tell_exit_at_decision', te['filled'] and te['t_exit'] == 5000.0 and te['exit'] == 20010.0, te)
    tn = simulate_fire_by_model(sec, p, np.ones(len(sec)), 1000.0, 15000.0, +1, *MARKET_OPEN_ZONE, 19950.0, 25000.0, ZERO, 'TELL_DETECTOR_EXIT', rth=True, tell_exit_s=None)
    check('tell_exit_unknown_falls_back_to_expiry', tn['filled'] and tn['t_exit'] == 15000.0 and tn['exit'] == 20060.0, tn)
    # held past 120 min after a break (the case the old flat 120-min model cut): decision at 12000 s, > t_dec + 7200
    tl = simulate_fire_by_model(sec, p, np.ones(len(sec)), 1000.0, 15000.0, +1, *MARKET_OPEN_ZONE, 19950.0, 25000.0, ZERO, 'TELL_DETECTOR_EXIT', rth=True, tell_exit_s=12000.0)
    old = simulate_fire_by_model(sec, p, np.ones(len(sec)), 1000.0, 15000.0, +1, *MARKET_OPEN_ZONE, 19950.0, 25000.0, ZERO, 'TIMED_STOP_120M', rth=True)
    check('tell_holds_past_120m', tl['exit'] == 20060.0 and old['t_exit'] == 8200.0, (tl, old))
    # stop still wins before the decision
    ps = p.copy(); ps[(sec >= 3000.0) & (sec < 3010.0)] = 19940.0
    st = simulate_fire_by_model(sec, ps, np.ones(len(sec)), 1000.0, 15000.0, +1, *MARKET_OPEN_ZONE, 19950.0, 25000.0, ZERO, 'TELL_DETECTOR_EXIT', rth=True, tell_exit_s=12000.0)
    check('tell_stop_before_decision', st['outcome'] == 'STOP_HIT' and st['t_exit'] == 3000.0, st)


def test_marketable_target_20261201():
    """Fix 2026-12-01 (flag fire_sim_marketable_target_fix_20261130): a fill already at/through t1 gets NO target exit (live
    resolveSetupsByPrice skips a filled row whose t1 is not ahead of the real fill), only the stop or the clock; before, the engine
    booked t1 on the next print, a loss behind the entry. Hand-traced, 1-tick slip, 30 s delay, t_close 15000 s."""
    from fire_sim import simulate_fire_anchored
    B = fills.Band('T', 30.0, 1, 1, 1)
    sec = np.arange(0.0, 20000.0, 10.0); base = np.full(len(sec), 20000.0); t_dec, t_close = 1000.0, 15000.0
    # 1) LONG: price runs to 20012 before the 1030 s fill (entry 20012.25 >= t1 20010) -> target dead -> clock exit 20011.75 at 15000 s
    p = base.copy(); p[sec >= 1010.0] = 20012.0
    r = simulate_fire(sec, p, t_dec, t_close, +1, -1e9, 1e9, 19990.0, 20010.0, B, rth=True)
    check('dead_long_time_exit', r['outcome'] == 'TIME_EXPIRED' and r['entry'] == 20012.25 and r['exit'] == 20011.75 and r['dollars'] == -3.0 and r['t_exit'] == 15000.0, r)
    # 2) LONG: market exactly at t1, entry 20010.25 (fill incl. slip, what live compares) -> dead; later print through t1 ignored
    p2 = base.copy(); p2[sec >= 1010.0] = 20010.0; p2[sec >= 5000.0] = 20020.0
    r2 = simulate_fire(sec, p2, t_dec, t_close, +1, -1e9, 1e9, 19990.0, 20010.0, B, rth=True)
    check('dead_long_ignores_later_touch', r2['outcome'] == 'TIME_EXPIRED' and r2['exit'] == 20019.75 and r2['dollars'] == 17.0, r2)
    # 3) LONG not through t1 (fill 20005.25, t1 touched later) -> unchanged: books t1 at the later print
    p3 = base.copy(); p3[sec >= 1010.0] = 20005.0; p3[sec >= 3000.0] = 20010.25
    r3 = simulate_fire(sec, p3, t_dec, t_close, +1, -1e9, 1e9, 19990.0, 20010.0, B, rth=True)
    check('alive_target_unchanged', r3['outcome'] == 'TARGET_HIT' and r3['exit'] == 20010.0 and r3['t_exit'] == 3000.0 and r3['dollars'] == 7.5, r3)
    # 4) SHORT mirror: fill 19987.75 <= t1 19990 -> dead -> clock exit 19988.25
    p4 = base.copy(); p4[sec >= 1010.0] = 19988.0
    r4 = simulate_fire(sec, p4, t_dec, t_close, -1, -1e9, 1e9, 20010.0, 19990.0, B, rth=True)
    check('dead_short_time_exit', r4['outcome'] == 'TIME_EXPIRED' and r4['entry'] == 19987.75 and r4['exit'] == 19988.25 and r4['dollars'] == -3.0, r4)
    # 5) dead target, then the stop trades -> STOP_HIT (the broker stop still rests)
    p5 = p.copy(); p5[sec >= 6000.0] = 19985.0
    r5 = simulate_fire(sec, p5, t_dec, t_close, +1, -1e9, 1e9, 19990.0, 20010.0, B, rth=True)
    check('dead_then_stop', r5['outcome'] == 'STOP_HIT' and r5['t_exit'] == 6000.0 and r5['exit'] == 19984.75, r5)
    # 6) runner: no target touch exists, the predicate is never called, clock exit
    seen = []
    r6 = simulate_runner_fire(sec, p, t_dec, t_close, +1, -1e9, 1e9, 19990.0, 20010.0, B, lambda *a: seen.append(1) or True, variant=RUNNER_PLAIN)
    check('dead_runner_no_predicate', r6['outcome'] == 'TIME_EXPIRED' and not r6['runner_activated'] and not seen, r6)
    # 7) fill-anchored barriers (stat model): target = fill print + 10 > fill + slip, never dead -> a later touch books it
    p7 = base.copy(); p7[sec >= 1010.0] = 20012.0; p7[sec >= 4000.0] = 20022.25
    r7 = simulate_fire_anchored(sec, p7, t_dec, t_close, +1, 10.0, 10.0, B, rth=True)
    check('anchored_unaffected', r7['outcome'] == 'TARGET_HIT' and r7['exit'] == 20022.0 and r7['t_exit'] == 4000.0, r7)


if __name__ == '__main__':
    test_globex_hand_traced()
    test_labels_head3_bit_identical()
    test_watermark_idempotency()
    test_blind_mask_and_shrinkage()
    test_timed_exits_hand_traced()
    test_kind_split()
    test_posterior_variance_and_hierarchy()
    test_setup_kind_mapping()
    test_cum_pnl_filters_and_blind_mask()
    test_level_context_causality_and_distance_sign()
    test_level_context_prefix_invariance()
    test_reportcard_blind_and_look_order()
    test_mtm_path_and_commission_k()
    test_runner_variants_and_causality()
    test_leaderboard_trade_sd_and_as_of_cutoff()
    test_cv051_flood_exclusion()
    test_live_band_delay_fallback_and_bit_identity()
    test_globex_a1_vol_scaling_hand_traced()
    test_globex_a2_runner_snap_hand_traced()
    test_globex_b1_b3_and_v1_v4_hand_traced()
    test_live_headline_and_rs_bit_identity()
    test_backfill_band_live_resumable_and_touches_only_live_cols()
    test_market_entry_and_tell_detector_exit_20261126()
    test_marketable_target_20261201()
    print(f'ALL {ok} FIRE_SIM TESTS PASSED')
