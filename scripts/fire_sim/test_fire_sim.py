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
from fire_sim import simulate_fire, GLOBEX_CLOSE_S
from labels_head3 import simulate_setup, _session_sec
from simulate_fires import run_sim
from leaderboard import build_leaderboard, load_sim_forward_test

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

        r1 = run_sim(fires_p, out_p, wm_p, backfill_from='2026-11-16', log_look=False)
        check('wm_r1_rows', r1['simulated_rows'] == 2 and r1['watermark'] == '2026-11-17', r1)

        # Incremental run should find 0 new sessions
        r2 = run_sim(fires_p, out_p, wm_p, backfill_from=None, log_look=False)
        check('wm_r2_noop', r2['simulated_rows'] == 0 and r2['watermark'] == '2026-11-17', r2)

        # Re-running backfill from 2026-11-16 must be idempotent (still 2 rows, identical dollars)
        d1 = pd.read_parquet(out_p)
        r3 = run_sim(fires_p, out_p, wm_p, backfill_from='2026-11-16', log_look=False)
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
        check('blind_12_streams_always', len(reg_names) == 12 and len(lb['blind_streams']) == 12, len(lb['blind_streams']))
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


if __name__ == '__main__':
    test_globex_hand_traced()
    test_labels_head3_bit_identical()
    test_watermark_idempotency()
    test_blind_mask_and_shrinkage()
    print(f'ALL {ok} FIRE_SIM TESTS PASSED')
