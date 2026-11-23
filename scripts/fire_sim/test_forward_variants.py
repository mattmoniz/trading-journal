"""Unit and integration tests for scripts/fire_sim/forward_variants.py.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/test_forward_variants.py
"""
import os
import sys
import json
import math
import tempfile
import contextlib
import io
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store
import fills
import forward_variants as FV

ok = 0


def check(name, cond, msg=''):
    global ok
    assert cond, f'{name} FAILED: {msg}'
    ok += 1


def _make_fire_row(
    fid,
    session_date,
    fired_at,
    expires_at,
    setup_type,
    is_long=1,
    entry_lo=20000.0,
    entry_hi=20002.0,
    stop=19980.0,
    t1=20020.0,
    session='RTH',
    sim_exit_model='STOP_TARGET_EXPIRY',
    origin_status='SHADOW',
    is_cluster_primary=True,
    pass_real=True,
    create_lag_min=0.1,
    is_sim_forward=False,
    sim_forward_added_date=None,
):
    return dict(
        id=int(fid),
        trade_date=session_date,
        session_date=session_date,
        fired_at=fired_at,
        expires_at=expires_at,
        create_lag_min=create_lag_min,
        setup_type=setup_type,
        origin_status=origin_status,
        is_cluster_primary=is_cluster_primary,
        pass_real=pass_real,
        pass_mtm=True,
        bet_class='CONTINUATION_LEGACY',
        strategy_family='CONTINUATION',
        base_level='TEST',
        direction='LONG' if is_long == 1 else 'SHORT',
        is_long=is_long,
        entry_zone_low=float(entry_lo),
        entry_zone_high=float(entry_hi),
        stop_level=float(stop),
        t1_level=float(t1),
        price_at_detection=float(entry_lo),
        session=session,
        entry_kind='INSIDE',
        is_sim_forward=is_sim_forward,
        sim_forward_added_date=sim_forward_added_date,
        sim_forward_read_at=np.nan,
        sim_forward_prereg=None,
        sim_exit_model=sim_exit_model,
        valid_geometry=True,
        filled_R=True,
        dollars_R=0.0,
    )


def _mock_live_lag():
    return {
        'minFamilyN': 10,
        'by_source': {
            'sidecar': {'n': 150, 'p25': 7.5, 'p50': 11.63, 'p75': 16.0},
            'acd': {'n': 80, 'p25': 30.0, 'p50': 90.19, 'p75': 100.0},
        },
        'families': {
            'AMT_TELL': {'n': 62, 'p25': 8.0, 'p50': 12.83, 'p75': 17.0, 'source': 'sidecar', 'fallback': False},
            'VACUUM_EXP': {'n': 128, 'p25': 7.75, 'p50': 11.63, 'p75': 15.73, 'source': 'sidecar', 'fallback': False},
            'FAILED_AUCTION': {'n': 15, 'p25': 85.0, 'p50': 90.0, 'p75': 95.0, 'source': 'acd', 'fallback': False},
        },
    }


def _assert_no_forbidden_keys_or_values(obj, path=''):
    forbidden_substrings = ('dollar', 'pnl', 'mean', 'avg', 'median', 'std', 'sharpe', 'profit', 'loss', '$')
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            for sub in forbidden_substrings:
                assert sub not in kl, f'Forbidden key {path}.{k} contains {sub!r}'
            _assert_no_forbidden_keys_or_values(v, f'{path}.{k}')
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _assert_no_forbidden_keys_or_values(item, f'{path}[{idx}]')


def test_no_fires_before_20261123():
    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        fires_p = os.path.join(tmp, 'fires.parquet')
        lag_p = os.path.join(tmp, 'live_lag.json')
        live_dir = os.path.join(tmp, 'live')
        out_p = os.path.join(tmp, 'forward_variants.parquet')
        cnt_p = os.path.join(tmp, 'forward_variants_counts.json')
        wm_p = os.path.join(tmp, 'wm.txt')
        os.makedirs(live_dir, exist_ok=True)
        with open(lag_p, 'w') as f:
            json.dump(_mock_live_lag(), f)

        # Fires on 2026-11-20 and 2026-11-22 (before 2026-11-23), plus 1 fire on 2026-11-23
        rows = [
            _make_fire_row(1, '2026-11-20', '2026-11-20 10:00:00', '2026-11-20 12:00:00', 'AMT_TELL_LONG', sim_exit_model='TIMED_STOP_120M'),
            _make_fire_row(2, '2026-11-22', '2026-11-22 20:00:00', '2026-11-22 22:00:00', 'VACUUM_EXP_LONG', session='GLOBEX', sim_exit_model='TIMED_VOLBAR_30'),
            _make_fire_row(3, '2026-11-20', '2026-11-20 10:00:00', '2026-11-20 12:00:00', 'FAILED_AUCTION_LONG', sim_exit_model='STOP_TARGET_EXPIRY'),
        ]
        df = pd.DataFrame(rows)
        df.to_parquet(sim_p, index=False)
        df.to_parquet(fires_p, index=False)

        counts = FV.run_forward_variants(
            sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
            minutes_path=None, live_dir=live_dir, out_path=out_p,
            counts_out_path=cnt_p, watermark_path=wm_p,
            now_utc_us=store.session_close_utc_us('2026-11-25') + 1000,
            tick_loader=lambda d: pd.DataFrame({'sec': [57600.0], 'price': [20001.0], 'size': [10]}),
            excluded_dates=set(),
        )
        out_df = pd.read_parquet(out_p)
        check('pre_start_zero_rows', len(out_df) == 0, len(out_df))
        check('pre_start_zero_counts', counts['later_entry']['cohorts']['AMT_TELL']['progress']['fires'] == 0
              and counts['later_entry']['cohorts']['VACUUM_EXP']['progress']['fires'] == 0
              and counts['trun']['read_trigger']['fires'] == 0, counts)
        check('pre_start_no_wm', not os.path.exists(wm_p), 'watermark should not advance when 0 sessions >= 2026-11-23')


def test_hand_traced_arms_and_eligibility():
    """Hand-traced fires verifying each arm differs ONLY in the tested variable (delay or T-run exit)."""
    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        fires_p = os.path.join(tmp, 'fires.parquet')
        lag_p = os.path.join(tmp, 'live_lag.json')
        live_dir = os.path.join(tmp, 'live')
        out_p = os.path.join(tmp, 'forward_variants.parquet')
        cnt_p = os.path.join(tmp, 'forward_variants_counts.json')
        wm_p = os.path.join(tmp, 'wm.txt')
        os.makedirs(live_dir, exist_ok=True)
        with open(lag_p, 'w') as f:
            json.dump(_mock_live_lag(), f)

        d = '2026-11-23'
        # 1) AMT_TELL_LONG at 10:00:00 (t_dec = 57600.0)
        #    At t_dec+12.83 = 57612.83 -> tick at 57615.0 px=20000.0 (entry=20000.25)
        #    At t_dec+90.0  = 57690.0  -> tick at 57690.0 px=19995.0 (entry=19995.25, improved!)
        #    Expiry at 12:00:00 (t_close = 64800.0) -> tick at 64800.0 px=20010.0 (exit=20009.75)
        #    Baseline dollars: (20009.75 - 20000.25)*2 - 2 = +17.0
        #    LATER_90 dollars: (20009.75 - 19995.25)*2 - 2 = +27.0
        # 2) VACUUM_EXP_LONG at 20:00:00 on 2026-11-22 evening (belongs to session_date=2026-11-23, t_dec = 7200.0)
        #    At t_dec+11.63 = 7211.63 -> tick at 7212.0 px=20001.0 (entry=20001.25)
        #    At t_dec+60.0  = 7260.0  -> tick at 7260.0 px=20010.0 (outside [20000,20002], LIMIT wait -> never fills -> UNFILLED, $0.0)
        #    Volbar completes 30*500=15000 at 7300.0 px=20008.0 (exit=20007.75 for baseline: (20007.75-20001.25)*2-2 = +11.0)
        # 3) T-run FAILED_AUCTION_LONG at 10:30:00 (t_dec = 59400.0), live lag for FAILED_AUCTION = 90.0 s -> t_ent = 59490.0
        #    Fill at 59490.0 px=20000.0 (entry=20000.25)
        #    Touches t1=20020.0 at t_touch=59580.0 (px=20020.25, m_touch=59580 > m_fire=59400, fc_touch=350 > fc_fire=300 -> expanding=True!)
        #    Dips to 20019.0 at t=59640.0 -> RUNNER_SNAP stops at t1 floor (exit=20019.0 - 0.25 = 20018.75 -> dollars=(20018.75-20000.25)*2-2 = 35.0)
        #    RUNNER_PLAIN survives dip (orig stop 19980.0) and rides to t_close=63000.0 (px=20040.0 -> exit=20039.75 -> dollars=(20039.75-20000.25)*2-2 = 77.0)
        #    DESIGNED exits at t1=20020.0 at t_touch=59580.0 -> dollars=(20020.0-20000.25)*2-2 = 37.5
        # 4) Excluded fires:
        #    - VACUUM_EXP_TURN_LONG (wrong setup_type)
        #    - STOP_SWEEP_LONG (blind SIM_FORWARD_TEST)
        #    - FAILED_AUCTION_LONG at 15:05:00 (outside 09:35..15:00 ET)
        rows = [
            _make_fire_row(101, d, f'{d} 10:00:00', f'{d} 12:00:00', 'AMT_TELL_LONG', sim_exit_model='TIMED_STOP_120M',
                           entry_lo=20000.0, entry_hi=20002.0, stop=19970.0, t1=20050.0, session='RTH'),
            _make_fire_row(102, d, '2026-11-22 20:00:00', f'{d} 02:00:00', 'VACUUM_EXP_LONG', sim_exit_model='TIMED_VOLBAR_30',
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20050.0, session='GLOBEX'),
            _make_fire_row(103, d, f'{d} 10:30:00', f'{d} 11:30:00', 'FAILED_AUCTION_LONG', sim_exit_model='STOP_TARGET_EXPIRY',
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0, session='RTH'),
            _make_fire_row(104, d, f'{d} 10:30:00', f'{d} 11:30:00', 'VACUUM_EXP_TURN_LONG', sim_exit_model='TIMED_VOLBAR_30',
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20050.0, session='RTH'),
            _make_fire_row(105, d, f'{d} 10:30:00', f'{d} 11:30:00', 'STOP_SWEEP_LONG', sim_exit_model='STOP_TARGET_EXPIRY',
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0, session='RTH',
                           is_sim_forward=True, sim_forward_added_date='2026-11-12'),
            _make_fire_row(106, d, f'{d} 15:05:00', f'{d} 15:55:00', 'FAILED_AUCTION_LONG', sim_exit_model='STOP_TARGET_EXPIRY',
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0, session='RTH'),
        ]
        df = pd.DataFrame(rows)
        df.to_parquet(sim_p, index=False)
        df.to_parquet(fires_p, index=False)

        ticks = pd.DataFrame([
            # Globex ticks for VACUUM_EXP (id=102)
            {'sec': 7212.0, 'price': 20001.0, 'size': 1000},
            {'sec': 7260.0, 'price': 20010.0, 'size': 1000},
            {'sec': 7300.0, 'price': 20008.0, 'size': 15000},
            # RTH ticks for AMT_TELL (id=101)
            {'sec': 57615.0, 'price': 20000.0, 'size': 100},
            {'sec': 57690.0, 'price': 19995.0, 'size': 100},
            # RTH ticks for T-run (id=103)
            {'sec': 59490.0, 'price': 20000.0, 'size': 100},
            {'sec': 59580.0, 'price': 20020.25, 'size': 100},
            {'sec': 59640.0, 'price': 20019.0, 'size': 100},
            {'sec': 63000.0, 'price': 20040.0, 'size': 100},
            # RTH expiry tick for AMT_TELL (id=101)
            {'sec': 64800.0, 'price': 20010.0, 'size': 100},
        ])

        with open(os.path.join(live_dir, f'{d}.jsonl'), 'w') as jf:
            jf.write(json.dumps({'date': d, 'dec_sec': 59400.0, 'forecast_range_pts': 300.0}) + '\n')
            jf.write(json.dumps({'date': d, 'dec_sec': 59580.0, 'forecast_range_pts': 350.0}) + '\n')

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            counts = FV.run_forward_variants(
                sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
                minutes_path=None, live_dir=live_dir, out_path=out_p,
                counts_out_path=cnt_p, watermark_path=wm_p,
                now_utc_us=store.session_close_utc_us(d) + 1000,
                tick_loader=lambda _d: ticks,
                excluded_dates=set(),
            )
        stdout_text = buf.getvalue().lower()
        check('stdout_no_pnl', 'dollar' not in stdout_text and '$' not in stdout_text and 'mean' not in stdout_text, stdout_text)

        out_df = pd.read_parquet(out_p)
        # Expected rows: id=101 (2 arms), id=102 (2 arms), id=103 (3 arms) => 7 rows
        check('eligible_row_count', len(out_df) == 7, out_df[['prereg', 'cohort', 'arm', 'id']])
        check('excluded_ids_absent', set(out_df['id']) == {101, 102, 103}, set(out_df['id']))

        # Check AMT_TELL hand-traced values
        r101_b = out_df[(out_df['id'] == 101) & (out_df['arm'] == 'LIVE_BASELINE')].iloc[0]
        r101_d = out_df[(out_df['id'] == 101) & (out_df['arm'] == 'LATER_90')].iloc[0]
        check('amt_baseline_exact', r101_b['delay_s'] == 12.83 and r101_b['dollars'] == 17.0 and r101_b['entry'] == 20000.25, r101_b.to_dict())
        check('amt_later90_exact', r101_d['delay_s'] == 90.0 and r101_d['dollars'] == 27.0 and r101_d['entry'] == 19995.25, r101_d.to_dict())
        check('amt_same_exit', r101_b['t_exit'] == r101_d['t_exit'] and r101_b['exit'] == r101_d['exit'], (r101_b.to_dict(), r101_d.to_dict()))

        # Check VACUUM_EXP hand-traced values
        r102_b = out_df[(out_df['id'] == 102) & (out_df['arm'] == 'LIVE_BASELINE')].iloc[0]
        r102_d = out_df[(out_df['id'] == 102) & (out_df['arm'] == 'LATER_60')].iloc[0]
        check('vac_baseline_exact', r102_b['delay_s'] == 11.63 and r102_b['filled'] and r102_b['dollars'] == 11.0, r102_b.to_dict())
        check('vac_later60_unfilled', r102_d['delay_s'] == 60.0 and (not r102_d['filled']) and r102_d['outcome'] == 'UNFILLED' and r102_d['dollars'] == 0.0, r102_d.to_dict())

        # Check T-run hand-traced values: identical entry across all 3 arms; only post-touch exit differs
        r103_des = out_df[(out_df['id'] == 103) & (out_df['arm'] == 'DESIGNED')].iloc[0]
        r103_pln = out_df[(out_df['id'] == 103) & (out_df['arm'] == 'RUNNER_PLAIN')].iloc[0]
        r103_snp = out_df[(out_df['id'] == 103) & (out_df['arm'] == 'RUNNER_SNAP')].iloc[0]
        check('trun_identical_entry', r103_des['entry'] == r103_pln['entry'] == r103_snp['entry'] == 20000.25
              and r103_des['t_entry'] == r103_pln['t_entry'] == r103_snp['t_entry'] == 59490.0, (r103_des.to_dict(), r103_pln.to_dict(), r103_snp.to_dict()))
        check('trun_designed_exact', r103_des['outcome'] == 'TARGET_HIT' and r103_des['dollars'] == 37.5 and (not r103_des['runner_activated']), r103_des.to_dict())
        check('trun_plain_exact', r103_pln['outcome'] == 'RUNNER_TIME_EXPIRED' and r103_pln['runner_activated'] and r103_pln['dollars'] == 77.0, r103_pln.to_dict())
        check('trun_snap_exact', r103_snp['outcome'] == 'RUNNER_SNAP_STOP_HIT' and r103_snp['runner_activated'] and r103_snp['dollars'] == 35.0, r103_snp.to_dict())
        check('trun_mtm_present', bool(json.loads(r103_pln['mtm_path_json'])), r103_pln['mtm_path_json'])

        # Check blind counts file has ZERO dollar/P&L keys and exact counts
        disk_counts = json.load(open(cnt_p))
        _assert_no_forbidden_keys_or_values(disk_counts)
        check('counts_amt_fires', disk_counts['later_entry']['cohorts']['AMT_TELL']['arms']['LIVE_BASELINE']['fires'] == 1
              and disk_counts['later_entry']['cohorts']['AMT_TELL']['arms']['LATER_90']['unfilled'] == 0, disk_counts)
        check('counts_vac_unfilled', disk_counts['later_entry']['cohorts']['VACUUM_EXP']['arms']['LIVE_BASELINE']['unfilled'] == 0
              and disk_counts['later_entry']['cohorts']['VACUUM_EXP']['arms']['LATER_60']['unfilled'] == 1, disk_counts)
        check('counts_trun_activated', disk_counts['trun']['arms']['DESIGNED']['activated_runners'] == 0
              and disk_counts['trun']['arms']['RUNNER_PLAIN']['activated_runners'] == 1
              and disk_counts['trun']['arms']['RUNNER_SNAP']['activated_runners'] == 1
              and disk_counts['trun']['read_trigger']['activated_progress'] == '1 / 60', disk_counts['trun'])

        # Check idempotent re-run (incremental no-op AND explicit backfill re-run)
        FV.run_forward_variants(
            sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
            minutes_path=None, live_dir=live_dir, out_path=out_p,
            counts_out_path=cnt_p, watermark_path=wm_p,
            now_utc_us=store.session_close_utc_us(d) + 1000,
            tick_loader=lambda _d: ticks,
            excluded_dates=set(),
        )
        df_inc = pd.read_parquet(out_p)
        check('idempotent_incremental', len(df_inc) == 7 and np.array_equal(df_inc['dollars'].values, out_df['dollars'].values), len(df_inc))

        FV.run_forward_variants(
            sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
            minutes_path=None, live_dir=live_dir, out_path=out_p,
            counts_out_path=cnt_p, watermark_path=wm_p,
            backfill_from=d,
            now_utc_us=store.session_close_utc_us(d) + 1000,
            tick_loader=lambda _d: ticks,
            excluded_dates=set(),
        )
        df_bf = pd.read_parquet(out_p)
        check('idempotent_backfill', len(df_bf) == 7 and np.array_equal(df_bf['dollars'].values, out_df['dollars'].values), len(df_bf))


def test_predicate_causal_poisoned_future_forecast():
    """cv-118 causality: poisoned future forecast rows (> t_touch) MUST be ignored by head1_range_expanding."""
    t_dec = 59400.0   # m_fire = 59400 (10:30 ET)
    t_touch = 59580.0  # m_touch = 59580 (10:33 ET)
    sec_to_touch = np.array([59490.0, 59580.0], dtype=float)
    px_to_touch = np.array([20000.0, 20020.25], dtype=float)

    # 1) Contracting at m_touch (250 < 300), poisoned huge future forecast at 59640 (> t_touch) -> MUST still return False!
    forecasts_contract = {
        59400: 300.0,
        59580: 250.0,
        59640: 999999.0,
        59700: float('nan'),
    }
    pred_c = FV.make_head1_range_expanding(t_dec, forecasts_contract)
    check('pred_ignores_poisoned_future_true', pred_c(sec_to_touch, px_to_touch, t_touch) is False, 'poisoned future leaked True')

    # 2) Expanding at m_touch (350 > 300), poisoned NaN/zero at 59640 (> t_touch) -> MUST still return True!
    forecasts_expand = {
        59400: 300.0,
        59580: 350.0,
        59640: float('nan'),
        59700: 0.0,
    }
    pred_e = FV.make_head1_range_expanding(t_dec, forecasts_expand)
    check('pred_ignores_poisoned_future_nan', pred_e(sec_to_touch, px_to_touch, t_touch) is True, 'poisoned future leaked NaN')

    # 3) Missing m_touch in JSONL even when future rows exist -> MUST return False (normal exit)
    with tempfile.TemporaryDirectory() as tmp:
        jp = os.path.join(tmp, '2026-11-23.jsonl')
        with open(jp, 'w') as f:
            f.write(json.dumps({'date': '2026-11-23', 'dec_sec': 59400.0, 'forecast_range_pts': 300.0}) + '\n')
            # 59580 missing! Poisoned future row at 59640:
            f.write(json.dumps({'date': '2026-11-23', 'dec_sec': 59640.0, 'forecast_range_pts': 999999.0}) + '\n')
        fc_loaded = FV.load_head1_forecasts(jp, expected_date='2026-11-23')
        pred_m = FV.make_head1_range_expanding(t_dec, fc_loaded)
        check('pred_missing_touch_returns_false', pred_m(sec_to_touch, px_to_touch, t_touch) is False, fc_loaded)

    # 4) Same-minute touch (m_touch <= m_fire) or out-of-window (m_touch > 75600 / m_fire < 56100) -> False
    check('pred_same_min_false', pred_e(np.array([59430.0]), np.array([20020.0]), 59430.0) is False, 'same minute should be False')
    fc_edge = {56040: 100.0, 56100: 200.0, 75600: 300.0, 75660: 400.0}
    check('pred_before_0935_false', FV.make_head1_range_expanding(56040.0, fc_edge)(np.array([56100.0]), np.array([20020.0]), 56100.0) is False, 'before 09:35')
    check('pred_after_1500_false', FV.make_head1_range_expanding(75540.0, fc_edge)(np.array([75660.0]), np.array([20020.0]), 75660.0) is False, 'after 15:00')


def test_trun_exclusions_and_missing_jsonl():
    """eval_head1.exclusions sessions are excluded from T-run while still simulated for Later-Entry; missing jsonl -> normal exit."""
    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        fires_p = os.path.join(tmp, 'fires.parquet')
        lag_p = os.path.join(tmp, 'live_lag.json')
        live_dir = os.path.join(tmp, 'live')
        out_p = os.path.join(tmp, 'forward_variants.parquet')
        cnt_p = os.path.join(tmp, 'forward_variants_counts.json')
        wm_p = os.path.join(tmp, 'wm.txt')
        os.makedirs(live_dir, exist_ok=True)
        with open(lag_p, 'w') as f:
            json.dump(_mock_live_lag(), f)

        d1 = '2026-11-23'  # excluded by eval_head1.exclusions
        d2 = '2026-11-24'  # clean session, but NO jsonl file on disk -> T-run runs & exits normally at t1
        rows = [
            _make_fire_row(201, d1, f'{d1} 10:00:00', f'{d1} 12:00:00', 'AMT_TELL_LONG', sim_exit_model='TIMED_STOP_120M'),
            _make_fire_row(202, d1, f'{d1} 10:30:00', f'{d1} 11:30:00', 'FAILED_AUCTION_LONG', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(203, d2, f'{d2} 10:30:00', f'{d2} 11:30:00', 'FAILED_AUCTION_LONG', sim_exit_model='STOP_TARGET_EXPIRY'),
        ]
        df = pd.DataFrame(rows)
        df.to_parquet(sim_p, index=False)
        df.to_parquet(fires_p, index=False)

        ticks = pd.DataFrame([
            {'sec': 57620.0, 'price': 20001.0, 'size': 100},
            {'sec': 57700.0, 'price': 20002.0, 'size': 100},
            {'sec': 59490.0, 'price': 20001.0, 'size': 100},
            {'sec': 59580.0, 'price': 20020.25, 'size': 100},
            {'sec': 64800.0, 'price': 20005.0, 'size': 100},
        ])
        counts = FV.run_forward_variants(
            sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
            minutes_path=None, live_dir=live_dir, out_path=out_p,
            counts_out_path=cnt_p, watermark_path=wm_p,
            now_utc_us=store.session_close_utc_us(d2) + 1000,
            tick_loader=lambda _d: ticks,
            excluded_dates={d1},
        )
        out_df = pd.read_parquet(out_p)
        check('excl_later_entry_kept', (out_df['id'] == 201).sum() == 2, out_df)
        check('excl_trun_d1_skipped', (out_df['id'] == 202).sum() == 0, out_df)
        d2_trun = out_df[out_df['id'] == 203]
        check('missing_jsonl_normal_exit', len(d2_trun) == 3 and (d2_trun['outcome'] == 'TARGET_HIT').all()
              and not d2_trun['runner_activated'].any(), d2_trun[['arm', 'outcome', 'runner_activated']])
        check('excl_clean_rth_sessions', counts['trun']['read_trigger']['clean_rth_sessions'] == 1
              and counts['later_entry']['read_trigger']['trading_sessions'] == 2, counts)


if __name__ == '__main__':
    test_no_fires_before_20261123()
    test_hand_traced_arms_and_eligibility()
    test_predicate_causal_poisoned_future_forecast()
    test_trun_exclusions_and_missing_jsonl()
    print(f'ALL {ok} FORWARD_VARIANTS TESTS PASSED')
