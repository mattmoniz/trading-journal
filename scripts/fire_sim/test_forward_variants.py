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


def _mock_amt_tell_cfg():
    return {'barRule': 'split', 'book': 'V1', 'expiresAtET': '15:57:00', 't1PlaceholderDist': 5000}


def _make_tell_row(
    tid,
    trade_date,
    entry_at,
    tell_direction=1,
    tell_entry_price=20000.0,
    tell_stop_price=19970.0,
    order_state='LINKED',
    bar_rule='split',
    book='V1',
    active_setup_id=None,
    a_setup_type=None,
    a_origin_status=None,
    a_stop_level=None,
    a_expires_at=None,
):
    return {
        'id': int(tid),
        'trade_date': str(trade_date),
        'bar_rule': bar_rule,
        'book': book,
        'tell_direction': int(tell_direction),
        'tell_fired_at': str(entry_at),
        'entry_at': str(entry_at),
        'tell_entry_price': float(tell_entry_price),
        'tell_stop_price': float(tell_stop_price),
        'order_state': order_state,
        'active_setup_id': active_setup_id,
        'a_setup_type': a_setup_type,
        'a_origin_status': a_origin_status,
        'a_stop_level': a_stop_level,
        'a_expires_at': a_expires_at,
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

        # Fires on 2026-11-20 and 2026-11-22 (before 2026-11-23), plus tells and vacuum events before 2026-11-23
        rows = [
            _make_fire_row(1, '2026-11-20', '2026-11-20 10:00:00', '2026-11-20 12:00:00', 'AMT_TELL_LONG', sim_exit_model='TIMED_STOP_120M'),
            _make_fire_row(2, '2026-11-22', '2026-11-22 20:00:00', '2026-11-22 22:00:00', 'VACUUM_EXP_LONG', session='GLOBEX', sim_exit_model='TIMED_VOLBAR_30'),
            _make_fire_row(3, '2026-11-20', '2026-11-20 10:00:00', '2026-11-20 12:00:00', 'FAILED_AUCTION_LONG', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(4, '2026-11-20', '2026-11-20 10:15:00', '2026-11-20 12:00:00', 'FAILED_SWEEP_REVERSAL_LONG', sim_exit_model='STOP_TARGET_EXPIRY'),
        ]
        df = pd.DataFrame(rows)
        df.to_parquet(sim_p, index=False)
        df.to_parquet(fires_p, index=False)

        pre_tells = [
            _make_tell_row(10, '2026-11-20', '2026-11-20 10:05:00', order_state='LINKED', active_setup_id=1),
            _make_tell_row(11, '2026-11-22', '2026-11-22 10:05:00', order_state='SKIPPED_LONG_OFF'),
        ]
        pre_vac = [
            {'id': 50, 'trade_date': '2026-11-20', 'fired_at': '2026-11-20 11:00:00', 'taken': True, 'active_setup_id': None, 'joined_setup_id': None},
        ]

        counts = FV.run_forward_variants(
            sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
            minutes_path=None, live_dir=live_dir, out_path=out_p,
            counts_out_path=cnt_p, watermark_path=wm_p,
            now_utc_us=store.session_close_utc_us('2026-11-25') + 1000,
            tick_loader=lambda d: pd.DataFrame({'sec': [57600.0], 'price': [20001.0], 'size': [10]}),
            excluded_dates=set(),
            amt_tell_cfg=_mock_amt_tell_cfg(),
            tell_loader=lambda fs, cfg: pre_tells,
            vacuum_skipped_loader=lambda fs: pre_vac,
            vx_tag_loader=lambda ids: {int(i): 'CONTANGO' for i in ids},
        )
        out_df = pd.read_parquet(out_p)
        check('pre_start_zero_rows', len(out_df) == 0, len(out_df))
        check('pre_start_zero_counts', counts['later_entry']['cohorts']['AMT_TELL']['progress']['fires'] == 0
              and counts['later_entry']['cohorts']['AMT_TELL']['by_direction']['LONG']['fires'] == 0
              and counts['later_entry']['cohorts']['AMT_TELL']['by_direction']['SHORT']['fires'] == 0
              and counts['later_entry']['cohorts']['VACUUM_EXP']['progress']['fires'] == 0
              and counts['later_entry']['cohorts']['VACUUM_EXP']['skipped_taken_no_setup'] == 0
              and counts['trun']['read_trigger']['fires'] == 0
              and counts['vacuum_tight_stop']['arms']['BASE']['fires'] == 0
              and counts['vacuum_tight_stop']['arms']['TIGHT_075']['fires'] == 0
              and counts['vacuum_tight_stop']['by_session']['GLOBEX']['fires'] == 0
              and counts['vacuum_tight_stop']['by_session']['GLOBEX']['nights'] == 0
              and counts['vacuum_tight_stop']['by_session']['GLOBEX']['progress']['fires_progress'] == '0 / 60'
              and counts['vacuum_tight_stop']['by_session']['GLOBEX']['progress']['nights_progress'] == '0 / 20'
              and counts['vacuum_tight_stop']['by_session']['RTH']['fires'] == 0
              and (not counts['vacuum_tight_stop']['read_trigger']['ready_for_read'])
              and counts['fsr_contango']['fires'] == 0
              and counts['fsr_contango']['days'] == 0
              and counts['fsr_contango']['contango_tagged'] == 0
              and counts['fsr_contango']['skipped'] == 0
              and counts['fsr_contango']['unknown'] == 0
              and counts['fsr_contango']['progress']['fires_progress'] == '0 / 150'
              and counts['fsr_contango']['progress']['days_progress'] == '0 / 40'
              and counts['fsr_contango']['interim_looks']['look_1']['status'] == 'not reached'
              and counts['fsr_contango']['interim_looks']['look_2']['status'] == 'not reached'
              and (not counts['fsr_contango']['read_trigger']['ready_for_read']), counts)
        _assert_no_forbidden_keys_or_values(counts)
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
        # 4) Excluded fires in sim.parquet:
        #    - AMT_TELL_LONG in sim.parquet (id=1010) must NOT be simulated from active_setups (Amendment A1 uses amt_tell_trades only)
        #    - VACUUM_EXP_TURN_LONG (wrong setup_type)
        #    - STOP_SWEEP_LONG (blind SIM_FORWARD_TEST)
        #    - FAILED_AUCTION_LONG at 15:05:00 (outside 09:35..15:00 ET)
        rows = [
            _make_fire_row(1010, d, f'{d} 10:00:00', f'{d} 15:57:00', 'AMT_TELL_LONG', sim_exit_model='TIMED_STOP_120M',
                           entry_lo=20000.0, entry_hi=20000.0, stop=19970.0, t1=25000.0, session='RTH', origin_status='ACTIVE'),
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

        tells = [
            _make_tell_row(101, d, f'{d} 10:00:00', tell_direction=1, tell_entry_price=20000.0,
                           tell_stop_price=19970.0, order_state='LINKED', active_setup_id=1010,
                           a_setup_type='AMT_TELL_LONG', a_origin_status='ACTIVE', a_stop_level=19970.0,
                           a_expires_at=f'{d} 15:57:00'),
        ]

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
                amt_tell_cfg=_mock_amt_tell_cfg(),
                tell_loader=lambda fs, cfg: tells,
                vacuum_skipped_loader=lambda fs: [],
            )
        stdout_text = buf.getvalue().lower()
        check('stdout_no_pnl', 'dollar' not in stdout_text and '$' not in stdout_text and 'mean' not in stdout_text, stdout_text)

        out_df = pd.read_parquet(out_p)
        # Expected rows: id=101 (2 arms), id=102 (2 later_entry + 2 vacuum_tight_stop arms), id=103 (3 arms) => 9 rows
        check('eligible_row_count', len(out_df) == 9, out_df[['prereg', 'cohort', 'arm', 'id']])
        check('excluded_ids_absent', set(out_df['id']) == {101, 102, 103}, set(out_df['id']))

        # Check AMT_TELL hand-traced values
        r101_b = out_df[(out_df['id'] == 101) & (out_df['arm'] == 'LIVE_BASELINE')].iloc[0]
        r101_d = out_df[(out_df['id'] == 101) & (out_df['arm'] == 'LATER_90')].iloc[0]
        check('amt_baseline_exact', r101_b['delay_s'] == 12.83 and r101_b['dollars'] == 17.0 and r101_b['entry'] == 20000.25, r101_b.to_dict())
        check('amt_later90_exact', r101_d['delay_s'] == 90.0 and r101_d['dollars'] == 27.0 and r101_d['entry'] == 19995.25, r101_d.to_dict())
        check('amt_same_exit', r101_b['t_exit'] == r101_d['t_exit'] and r101_b['exit'] == r101_d['exit'], (r101_b.to_dict(), r101_d.to_dict()))

        # Check VACUUM_EXP hand-traced values (and BASE reuse parity with later_entry LIVE_BASELINE)
        r102_b = out_df[(out_df['id'] == 102) & (out_df['prereg'] == 'later_entry') & (out_df['arm'] == 'LIVE_BASELINE')].iloc[0]
        r102_d = out_df[(out_df['id'] == 102) & (out_df['prereg'] == 'later_entry') & (out_df['arm'] == 'LATER_60')].iloc[0]
        r102_vt_b = out_df[(out_df['id'] == 102) & (out_df['prereg'] == 'vacuum_tight_stop') & (out_df['arm'] == 'BASE')].iloc[0]
        check('vac_baseline_exact', r102_b['delay_s'] == 11.63 and r102_b['filled'] and r102_b['dollars'] == 11.0, r102_b.to_dict())
        check('vac_tight_base_matches_le', r102_vt_b['delay_s'] == r102_b['delay_s'] and r102_vt_b['entry'] == r102_b['entry'] and r102_vt_b['dollars'] == r102_b['dollars'], r102_vt_b.to_dict())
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
            amt_tell_cfg=_mock_amt_tell_cfg(),
            tell_loader=lambda fs, cfg: tells,
            vacuum_skipped_loader=lambda fs: [],
        )
        df_inc = pd.read_parquet(out_p)
        check('idempotent_incremental', len(df_inc) == 9 and np.array_equal(df_inc['dollars'].values, out_df['dollars'].values), len(df_inc))

        FV.run_forward_variants(
            sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
            minutes_path=None, live_dir=live_dir, out_path=out_p,
            counts_out_path=cnt_p, watermark_path=wm_p,
            backfill_from=d,
            now_utc_us=store.session_close_utc_us(d) + 1000,
            tick_loader=lambda _d: ticks,
            excluded_dates=set(),
            amt_tell_cfg=_mock_amt_tell_cfg(),
            tell_loader=lambda fs, cfg: tells,
            vacuum_skipped_loader=lambda fs: [],
        )
        df_bf = pd.read_parquet(out_p)
        check('idempotent_backfill', len(df_bf) == 9 and np.array_equal(df_bf['dollars'].values, out_df['dollars'].values), len(df_bf))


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
            _make_fire_row(202, d1, f'{d1} 10:30:00', f'{d1} 11:30:00', 'FAILED_AUCTION_LONG', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(203, d2, f'{d2} 10:30:00', f'{d2} 11:30:00', 'FAILED_AUCTION_LONG', sim_exit_model='STOP_TARGET_EXPIRY'),
        ]
        df = pd.DataFrame(rows)
        df.to_parquet(sim_p, index=False)
        df.to_parquet(fires_p, index=False)

        tells = [
            _make_tell_row(201, d1, f'{d1} 10:00:00', tell_direction=1, tell_entry_price=20000.0,
                           tell_stop_price=19980.0, order_state='SKIPPED_LONG_OFF'),
        ]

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
            amt_tell_cfg=_mock_amt_tell_cfg(),
            tell_loader=lambda fs, cfg: tells,
            vacuum_skipped_loader=lambda fs: [],
        )
        out_df = pd.read_parquet(out_p)
        check('excl_later_entry_kept', (out_df['id'] == 201).sum() == 2, out_df)
        check('excl_trun_d1_skipped', (out_df['id'] == 202).sum() == 0, out_df)
        d2_trun = out_df[out_df['id'] == 203]
        check('missing_jsonl_normal_exit', len(d2_trun) == 3 and (d2_trun['outcome'] == 'TARGET_HIT').all()
              and not d2_trun['runner_activated'].any(), d2_trun[['arm', 'outcome', 'runner_activated']])
        check('excl_clean_rth_sessions', counts['trun']['read_trigger']['clean_rth_sessions'] == 1
              and counts['later_entry']['read_trigger']['trading_sessions'] == 2, counts)


def test_amendment_a1_tell_population_and_vacuum_counts():
    """Amendment A1: SKIPPED_LONG_OFF enters, SKIPPED_PRICE excluded, LINKED_C flipped, LONG/SHORT/pooled + vac skipped."""
    cfg = FV.load_amt_tell_orders_config()
    check('amt_tell_cfg_loaded', cfg['barRule'] == 'split' and cfg['book'] == 'V1' and cfg['expiresAtET'] == '15:57:00', cfg)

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

        # Empty sim.parquet on 2026-11-23 so we also verify a session with ONLY amt_tell_trades still runs!
        empty_df = pd.DataFrame([
            _make_fire_row(1, '2026-11-20', '2026-11-20 10:00:00', '2026-11-20 11:00:00', 'FAILED_AUCTION_LONG'),
        ])
        empty_df.to_parquet(sim_p, index=False)
        empty_df.to_parquet(fires_p, index=False)

        d = '2026-11-23'
        tells = [
            # 1) SKIPPED_LONG_OFF: enters as LONG (book A tell as fired, origin_status='SHADOW')
            _make_tell_row(901, d, f'{d} 10:00:00', tell_direction=1, tell_entry_price=20000.0,
                           tell_stop_price=19970.0, order_state='SKIPPED_LONG_OFF'),
            # 2) SKIPPED_PRICE: MUST NOT enter
            _make_tell_row(902, d, f'{d} 10:05:00', tell_direction=1, tell_entry_price=20000.0,
                           tell_stop_price=19970.0, order_state='SKIPPED_PRICE'),
            # 3) SKIPPED_BUSY, wrong bar_rule, wrong book, pre-2026-11-23: MUST NOT enter
            _make_tell_row(903, d, f'{d} 10:06:00', order_state='SKIPPED_BUSY'),
            _make_tell_row(904, d, f'{d} 10:07:00', order_state='LINKED', bar_rule='full'),
            _make_tell_row(905, d, f'{d} 10:08:00', order_state='LINKED', book='V2'),
            _make_tell_row(906, '2026-11-22', '2026-11-22 10:09:00', order_state='SKIPPED_LONG_OFF'),
            # 4) LINKED_C: tell fired LONG (dir=1, stop=19970.0), but book C flipped to SHORT with stop=20010.0!
            #    Ticks at 10:32 (59520 s) hit 20012.0 -> stops out the flipped SHORT at 20010.0 (proves flipped dir+stop used).
            _make_tell_row(907, d, f'{d} 10:30:00', tell_direction=1, tell_entry_price=20000.0,
                           tell_stop_price=19970.0, order_state='LINKED_C', active_setup_id=5001,
                           a_setup_type='AMT_TELL_SHORT', a_origin_status='ACTIVE', a_stop_level=20010.0,
                           a_expires_at=f'{d} 15:57:00'),
            # 5) LINKED_B: uses linked active_setups stop (20015.0)
            _make_tell_row(908, d, f'{d} 11:00:00', tell_direction=-1, tell_entry_price=20000.0,
                           tell_stop_price=20050.0, order_state='LINKED_B', active_setup_id=5002,
                           a_setup_type='AMT_TELL_SHORT', a_origin_status='ACTIVE', a_stop_level=20015.0,
                           a_expires_at=f'{d} 15:57:00'),
            # 6) LINKED (book A SHORT): enters as SHORT
            _make_tell_row(909, d, f'{d} 11:30:00', tell_direction=-1, tell_entry_price=20000.0,
                           tell_stop_price=20040.0, order_state='LINKED', active_setup_id=5003,
                           a_setup_type='AMT_TELL_SHORT', a_origin_status='ACTIVE', a_stop_level=20040.0,
                           a_expires_at=f'{d} 15:57:00'),
        ]

        vac_skipped = [
            {'id': 1, 'trade_date': d, 'fired_at': f'{d} 10:15:00', 'taken': True, 'active_setup_id': None, 'joined_setup_id': None},
            {'id': 2, 'trade_date': d, 'fired_at': f'{d} 10:45:00', 'taken': True, 'active_setup_id': None, 'joined_setup_id': None},
            # Excluded cases: pre-2026-11-23, taken=False, already linked, future unended session
            {'id': 3, 'trade_date': '2026-11-20', 'fired_at': '2026-11-20 10:15:00', 'taken': True, 'active_setup_id': None, 'joined_setup_id': None},
            {'id': 4, 'trade_date': d, 'fired_at': f'{d} 11:15:00', 'taken': False, 'active_setup_id': None, 'joined_setup_id': None},
            {'id': 5, 'trade_date': d, 'fired_at': f'{d} 11:20:00', 'taken': True, 'active_setup_id': 777, 'joined_setup_id': 777},
            {'id': 6, 'trade_date': '2026-11-24', 'fired_at': '2026-11-24 10:00:00', 'taken': True, 'active_setup_id': None, 'joined_setup_id': None},
        ]

        ticks = pd.DataFrame([
            # 10:00:00 = 57600 s (id=901 LONG)
            {'sec': 57615.0, 'price': 20000.0, 'size': 100},
            {'sec': 57690.0, 'price': 19996.0, 'size': 100},
            # 10:30:00 = 59400 s (id=907 LINKED_C flipped SHORT, stop=20010.0)
            {'sec': 59415.0, 'price': 20000.0, 'size': 100},
            {'sec': 59490.0, 'price': 20000.0, 'size': 100},
            {'sec': 59520.0, 'price': 20012.0, 'size': 100},
            # 11:00:00 = 61200 s (id=908 LINKED_B SHORT, stop=20015.0)
            {'sec': 61215.0, 'price': 20000.0, 'size': 100},
            {'sec': 61290.0, 'price': 20000.0, 'size': 100},
            {'sec': 61320.0, 'price': 20016.0, 'size': 100},
            # 11:30:00 = 63000 s (id=909 LINKED SHORT, stop=20040.0)
            {'sec': 63015.0, 'price': 20000.0, 'size': 100},
            {'sec': 63090.0, 'price': 20000.0, 'size': 100},
            {'sec': 70200.0, 'price': 19990.0, 'size': 100},
        ])

        counts = FV.run_forward_variants(
            sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
            minutes_path=None, live_dir=live_dir, out_path=out_p,
            counts_out_path=cnt_p, watermark_path=wm_p,
            now_utc_us=store.session_close_utc_us(d) + 1000,
            tick_loader=lambda _d: ticks,
            excluded_dates=set(),
            amt_tell_cfg=cfg,
            tell_loader=lambda fs, _cfg: tells,
            vacuum_skipped_loader=lambda fs: vac_skipped,
        )

        out_df = pd.read_parquet(out_p)
        kept_ids = set(out_df['id'])
        check('a1_included_ids', kept_ids == {901, 907, 908, 909}, kept_ids)
        check('a1_excluded_ids', not (kept_ids & {902, 903, 904, 905, 906}), kept_ids)

        r901 = out_df[(out_df['id'] == 901) & (out_df['arm'] == 'LIVE_BASELINE')].iloc[0]
        check('a1_skipped_long_off_enters_long', r901['setup_type'] == 'AMT_TELL_LONG' and r901['direction'] == 'LONG' and r901['origin_status'] == 'SHADOW', r901.to_dict())

        r907 = out_df[(out_df['id'] == 907) & (out_df['arm'] == 'LIVE_BASELINE')].iloc[0]
        check('a1_linked_c_flipped_short_stop', r907['setup_type'] == 'AMT_TELL_SHORT' and r907['direction'] == 'SHORT' and r907['outcome'] == 'STOP_HIT', r907.to_dict())

        r908 = out_df[(out_df['id'] == 908) & (out_df['arm'] == 'LIVE_BASELINE')].iloc[0]
        check('a1_linked_b_uses_book_b_stop', r908['setup_type'] == 'AMT_TELL_SHORT' and r908['outcome'] == 'STOP_HIT', r908.to_dict())

        r909 = out_df[(out_df['id'] == 909) & (out_df['arm'] == 'LIVE_BASELINE')].iloc[0]
        check('a1_linked_short', r909['setup_type'] == 'AMT_TELL_SHORT' and r909['direction'] == 'SHORT', r909.to_dict())

        disk_counts = json.load(open(cnt_p))
        _assert_no_forbidden_keys_or_values(disk_counts)
        amt_c = disk_counts['later_entry']['cohorts']['AMT_TELL']
        check('a1_split_long', amt_c['by_direction']['LONG']['fires'] == 1 and amt_c['by_direction']['LONG']['arms']['LATER_90']['fires'] == 1, amt_c)
        check('a1_split_short', amt_c['by_direction']['SHORT']['fires'] == 3 and amt_c['by_direction']['SHORT']['arms']['LATER_90']['fires'] == 3, amt_c)
        check('a1_split_pooled', amt_c['by_direction']['pooled']['fires'] == 4 and amt_c['progress']['fires'] == 4, amt_c)

        vac_c = disk_counts['later_entry']['cohorts']['VACUUM_EXP']
        check('a1_vacuum_skipped_count', vac_c['skipped_taken_no_setup'] == 2 and vac_c['skipped_taken_no_setup_days'] == 1, vac_c)

        # Verify read-only DB helpers execute cleanly on >= 2026-11-23 without error
        db_tells = FV.load_amt_tell_trades_db('2026-11-23', cfg)
        db_vac = FV.load_vacuum_skipped_db('2026-11-23')
        check('a1_db_readonly_smoke', isinstance(db_tells, list) and isinstance(db_vac, list), (type(db_tells), type(db_vac)))


def test_vacuum_tight_stop_prereg():
    """Hand-traced VACUUM_EXP tight-stop tests (prereg docs/VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md):
    1) Tighter stop hit while designed stop survives
    2) Both survive -> identical BASE and TIGHT_075 results
    3) Stop distance floor at 1 tick (0.25 pt) from entry
    4) VACUUM_EXP_TURN_* and pre-2026-11-23 excluded
    5) BASE simulation reused from later_entry LIVE_BASELINE (3 calls/fire, not 4; identical rows)
    6) Blind counts JSON (per-session RTH/Globex, LONG/SHORT/pooled, progress n/60 & nights/20, zero dollar keys).
    """
    # Direct 1-tick floor checks on compute_tight_stop
    check('tight_stop_long_floor_1tick', FV.compute_tight_stop(20000.25, 20000.0, +1) == 20000.0,
          FV.compute_tight_stop(20000.25, 20000.0, +1))
    check('tight_stop_short_floor_1tick', FV.compute_tight_stop(19999.75, 20000.0, -1) == 20000.0,
          FV.compute_tight_stop(19999.75, 20000.0, -1))
    check('tight_stop_long_through_floor', FV.compute_tight_stop(19999.0, 20000.0, +1) == 19998.75,
          FV.compute_tight_stop(19999.0, 20000.0, +1))
    check('tight_stop_short_through_floor', FV.compute_tight_stop(20001.0, 20000.0, -1) == 20001.25,
          FV.compute_tight_stop(20001.0, 20000.0, -1))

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
        rows = [
            # 301: Globex LONG where TIGHT_075 stops out and BASE survives
            _make_fire_row(301, d, '2026-11-22 20:00:00', f'{d} 02:00:00', 'VACUUM_EXP_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=25000.0,
                           session='GLOBEX', sim_exit_model='TIMED_VOLBAR_30'),
            # 302: RTH SHORT where BOTH survive -> identical BASE and TIGHT_075
            _make_fire_row(302, d, f'{d} 10:00:00', f'{d} 12:00:00', 'VACUUM_EXP_SHORT', is_long=0,
                           entry_lo=20000.0, entry_hi=20000.0, stop=20020.0, t1=15000.0,
                           session='RTH', sim_exit_model='TIMED_VOLBAR_30'),
            # 303: Globex LONG with 0.25 pt (1-tick) stop distance -> floored at 1 tick (20000.0 from entry 20000.25)
            _make_fire_row(303, d, '2026-11-22 21:00:00', f'{d} 03:00:00', 'VACUUM_EXP_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20000.0, stop=20000.0, t1=25000.0,
                           session='GLOBEX', sim_exit_model='TIMED_VOLBAR_30'),
            # Excluded: VACUUM_EXP_TURN_LONG on 2026-11-23 and VACUUM_EXP_LONG before 2026-11-23
            _make_fire_row(304, d, '2026-11-22 20:30:00', f'{d} 02:30:00', 'VACUUM_EXP_TURN_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=25000.0,
                           session='GLOBEX', sim_exit_model='TIMED_VOLBAR_30'),
            _make_fire_row(305, '2026-11-20', '2026-11-20 01:00:00', '2026-11-20 03:00:00', 'VACUUM_EXP_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20000.0, stop=19980.0, t1=25000.0,
                           session='GLOBEX', sim_exit_model='TIMED_VOLBAR_30'),
        ]
        df = pd.DataFrame(rows)
        df.to_parquet(sim_p, index=False)
        df.to_parquet(fires_p, index=False)

        ticks = pd.DataFrame([
            # Fire 301 (t_dec=7200.0, lag 11.63 -> 7211.63): fill at 7212.0 px=20000.0 -> entry=20000.25
            # BASE stop=19980.0, TIGHT_075 stop=20000.25 - 0.75*20.25 = 19985.0625
            # Dip to 19984.0 at 7240.0 stops TIGHT_075 (exit=19983.75, dollars=-35.0); BASE survives to 7280.0 px=20010.0 (exit=20009.75, dollars=+17.0)
            {'sec': 7212.0, 'price': 20000.0, 'size': 100},
            {'sec': 7240.0, 'price': 19984.0, 'size': 5000},
            {'sec': 7260.0, 'price': 20002.0, 'size': 100},
            {'sec': 7280.0, 'price': 20010.0, 'size': 10000},
            # Fire 303 (t_dec=10800.0, lag 11.63 -> 10811.63): fill at 10812.0 px=20000.0 -> entry=20000.25
            # stop_designed=20000.0 -> orig_dist=0.25 -> floored at 1 tick (0.25) -> tight_stop=20000.0
            # Tick at 10820.0 px=20000.25 does NOT stop out; tick at 10840.0 px=20000.0 DOES stop out at 10840.0 (exit=19999.75, dollars=-3.0)
            {'sec': 10812.0, 'price': 20000.0, 'size': 100},
            {'sec': 10820.0, 'price': 20000.25, 'size': 5000},
            {'sec': 10840.0, 'price': 20000.0, 'size': 5000},
            {'sec': 10860.0, 'price': 20005.0, 'size': 10000},
            # Fire 302 (RTH 10:00:00 = 57600.0, lag 11.63 -> 57611.63): fill at 57612.0 px=20000.0 -> entry=19999.75
            # BASE stop=20020.0, TIGHT_075 stop=19999.75 + 0.75*20.25 = 20014.9375
            # Max adverse excursion is 20010.0 (< 20014.9375) -> BOTH survive to 57680.0 px=19990.0 (exit=19990.25, dollars=+17.0)
            {'sec': 57612.0, 'price': 20000.0, 'size': 100},
            {'sec': 57640.0, 'price': 20010.0, 'size': 5000},
            {'sec': 57660.0, 'price': 19998.0, 'size': 100},
            {'sec': 57680.0, 'price': 19990.0, 'size': 10000},
        ])

        orig_sim = FV.simulate_volbar_timed_fire
        sim_calls = []

        def counting_sim(*args, **kwargs):
            sim_calls.append((args[3], args[8], args[9].name, args[9].delay_s))
            return orig_sim(*args, **kwargs)

        buf = io.StringIO()
        FV.simulate_volbar_timed_fire = counting_sim
        try:
            with contextlib.redirect_stdout(buf):
                counts = FV.run_forward_variants(
                    sim_path=sim_p, fires_path=fires_p, live_lag_path=lag_p,
                    minutes_path=None, live_dir=live_dir, out_path=out_p,
                    counts_out_path=cnt_p, watermark_path=wm_p,
                    now_utc_us=store.session_close_utc_us(d) + 1000,
                    tick_loader=lambda _d: ticks,
                    excluded_dates=set(),
                    amt_tell_cfg=_mock_amt_tell_cfg(),
                    tell_loader=lambda fs, cfg: [],
                    vacuum_skipped_loader=lambda fs: [],
                )
        finally:
            FV.simulate_volbar_timed_fire = orig_sim

        # 3 eligible VACUUM_EXP fires * 3 distinct simulations (BASE shared, LATER_60, TIGHT_075) = 9 (NOT 12)
        check('vac_tight_reuses_base_call_count', len(sim_calls) == 9, f'expected 9 calls, got {len(sim_calls)}: {sim_calls}')

        stdout_text = buf.getvalue().lower()
        check('vac_tight_stdout_no_pnl', 'dollar' not in stdout_text and '$' not in stdout_text and 'mean' not in stdout_text, stdout_text)

        out_df = pd.read_parquet(out_p)
        vt_df = out_df[out_df['prereg'] == FV.PREREG_VACUUM_TIGHT_STOP]
        le_df = out_df[out_df['prereg'] == FV.PREREG_LATER_ENTRY]
        check('vac_tight_excluded_turn_and_pre', set(vt_df['id']) == {301, 302, 303}, set(vt_df['id']))
        check('vac_tight_row_count', len(vt_df) == 6, len(vt_df))

        # Verify BASE row identity against later_entry LIVE_BASELINE for every fire
        id_cols = ['filled', 'fill_mode', 'outcome', 'dollars', 'entry', 'exit', 't_entry', 't_exit', 'mae_pts', 'mfe_pts']
        for fid in (301, 302, 303):
            b_vt = vt_df[(vt_df['id'] == fid) & (vt_df['arm'] == 'BASE')].iloc[0]
            b_le = le_df[(le_df['id'] == fid) & (le_df['arm'] == 'LIVE_BASELINE')].iloc[0]
            for c in id_cols:
                check(f'base_reuse_identity_{fid}_{c}', b_vt[c] == b_le[c], (fid, c, b_vt[c], b_le[c]))

        # Fire 301: tighter stop hit, designed survives
        r301_b = vt_df[(vt_df['id'] == 301) & (vt_df['arm'] == 'BASE')].iloc[0]
        r301_t = vt_df[(vt_df['id'] == 301) & (vt_df['arm'] == 'TIGHT_075')].iloc[0]
        check('vac_tight_301_same_entry', r301_b['entry'] == r301_t['entry'] == 20000.25 and r301_b['t_entry'] == r301_t['t_entry'] == 7212.0,
              (r301_b.to_dict(), r301_t.to_dict()))
        check('vac_tight_301_base_survives', r301_b['outcome'] == 'TIME_EXPIRED' and r301_b['t_exit'] == 7280.0 and r301_b['dollars'] == 17.0,
              r301_b.to_dict())
        check('vac_tight_301_tight_stops', r301_t['outcome'] == 'STOP_HIT' and r301_t['t_exit'] == 7240.0 and r301_t['exit'] == 19983.75 and r301_t['dollars'] == -35.0,
              r301_t.to_dict())

        # Fire 302: both survive -> identical result
        r302_b = vt_df[(vt_df['id'] == 302) & (vt_df['arm'] == 'BASE')].iloc[0]
        r302_t = vt_df[(vt_df['id'] == 302) & (vt_df['arm'] == 'TIGHT_075')].iloc[0]
        for c in id_cols:
            check(f'vac_tight_302_identical_{c}', r302_b[c] == r302_t[c], (c, r302_b[c], r302_t[c]))
        check('vac_tight_302_exact', r302_b['outcome'] == 'TIME_EXPIRED' and r302_b['entry'] == 19999.75 and r302_b['dollars'] == 17.0,
              r302_b.to_dict())

        # Fire 303: 1-tick floor stops at 10840.0 (not 10820.0)
        r303_t = vt_df[(vt_df['id'] == 303) & (vt_df['arm'] == 'TIGHT_075')].iloc[0]
        check('vac_tight_303_1tick_floor_exit', r303_t['outcome'] == 'STOP_HIT' and r303_t['t_exit'] == 10840.0 and r303_t['exit'] == 19999.75 and r303_t['dollars'] == -3.0,
              r303_t.to_dict())

        # Counts JSON: zero dollar keys, exact per-session and per-direction counts & progress
        disk_counts = json.load(open(cnt_p))
        _assert_no_forbidden_keys_or_values(disk_counts)
        vt_c = disk_counts['vacuum_tight_stop']
        check('vac_tight_counts_gbx',
              vt_c['by_session']['GLOBEX']['fires'] == 2
              and vt_c['by_session']['GLOBEX']['nights'] == 1
              and vt_c['by_session']['GLOBEX']['by_direction']['LONG']['fires'] == 2
              and vt_c['by_session']['GLOBEX']['by_direction']['SHORT']['fires'] == 0
              and vt_c['by_session']['GLOBEX']['by_direction']['pooled']['fires'] == 2
              and vt_c['by_session']['GLOBEX']['progress']['fires_progress'] == '2 / 60'
              and vt_c['by_session']['GLOBEX']['progress']['nights_progress'] == '1 / 20',
              vt_c['by_session']['GLOBEX'])
        check('vac_tight_counts_rth',
              vt_c['by_session']['RTH']['fires'] == 1
              and vt_c['by_session']['RTH']['days'] == 1
              and vt_c['by_session']['RTH']['by_direction']['LONG']['fires'] == 0
              and vt_c['by_session']['RTH']['by_direction']['SHORT']['fires'] == 1
              and vt_c['by_session']['RTH']['by_direction']['pooled']['fires'] == 1,
              vt_c['by_session']['RTH'])
        check('vac_tight_counts_pooled_and_trig',
              vt_c['by_direction']['LONG']['fires'] == 2
              and vt_c['by_direction']['SHORT']['fires'] == 1
              and vt_c['by_direction']['pooled']['fires'] == 3
              and vt_c['read_trigger']['globex_fires_progress'] == '2 / 60'
              and vt_c['read_trigger']['globex_nights_progress'] == '1 / 20'
              and (not vt_c['read_trigger']['ready_for_read']),
              vt_c)


def test_fsr_contango_skip_prereg():
    """Hand-traced FAILED_SWEEP_REVERSAL contango-skip tests (docs/FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md):
    1) CONTANGO fire contributes $0 in SKIP_CONTANGO and its own P&L in TAKE_ALL (frozen lag 90.19 s)
    2) UNKNOWN regime fire is kept and NEVER skipped (identical P&L in TAKE_ALL & SKIP_CONTANGO)
    3) STRESS regime fire is kept and NEVER skipped
    4) *_SWEEP_REVERSAL_*_OVERNIGHT, Globex FSR, pre-2026-11-23 FSR, and FSR missing fire_vx_tags are excluded
    5) Counts JSON has LONG/SHORT/pooled, contango_tagged/skipped, unknown, progress n/150 & days/40, interim placeholders 'not reached', zero dollar keys
    6) Existing cohorts (later_entry, trun, vacuum_tight_stop) are bit-identical on a shared fixture.
    """
    frozen_lag_p = os.path.join(ROOT, 'scripts', 'lib', 'data', 'live_lag_frozen_20261122.json')
    check('frozen_lag_exists', os.path.exists(frozen_lag_p), frozen_lag_p)

    with tempfile.TemporaryDirectory() as tmp:
        sim_p = os.path.join(tmp, 'sim.parquet')
        fires_p = os.path.join(tmp, 'fires.parquet')
        live_dir = os.path.join(tmp, 'live')
        out_p = os.path.join(tmp, 'forward_variants.parquet')
        cnt_p = os.path.join(tmp, 'forward_variants_counts.json')
        wm_p = os.path.join(tmp, 'wm.txt')
        os.makedirs(live_dir, exist_ok=True)

        d = '2026-11-23'
        # Baseline existing-cohort fixture fires on d (plus a 15:05 FSR fire excluded from T-run so we can verify bit-identical existing cohorts)
        base_rows = [
            _make_fire_row(501, d, '2026-11-22 20:00:00', f'{d} 02:00:00', 'VACUUM_EXP_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20050.0,
                           session='GLOBEX', sim_exit_model='TIMED_VOLBAR_30'),
            _make_fire_row(502, d, f'{d} 10:30:00', f'{d} 11:30:00', 'FAILED_AUCTION_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0,
                           session='RTH', sim_exit_model='STOP_TARGET_EXPIRY'),
        ]
        base_tells = [
            _make_tell_row(511, d, f'{d} 10:00:00', tell_direction=1, tell_entry_price=20000.0,
                           tell_stop_price=19970.0, order_state='SKIPPED_LONG_OFF'),
        ]

        # FSR candidate fires (placed at 15:05..15:25 ET for the bit-identity check so T-run is unaffected,
        # plus we explicitly test RTH window inside and outside 09:35..15:00):
        # 401: FAILED_SWEEP_REVERSAL_LONG at 15:05:00 (t_dec=75900.0, lag 90.19 -> 75990.19), CONTANGO
        #      Tick at 75991.0 px=20000.0 -> LONG entry=20000.25; tick at 76020.0 px=20020.25 -> TARGET_HIT at 20020.0 (+$37.5)
        # 402: FAILED_SWEEP_REVERSAL_SHORT at 15:15:00 (t_dec=76500.0, lag 90.19 -> 76590.19), UNKNOWN
        #      Tick at 76591.0 px=20001.0 -> SHORT entry=20000.75; tick at 76620.0 px=19979.75 -> TARGET_HIT at 19980.0 (+$39.5)
        # 403: FAILED_SWEEP_REVERSAL_LONG at 15:25:00 (t_dec=77100.0, lag 90.19 -> 77190.19), STRESS
        #      Tick at 77191.0 px=20000.0 -> LONG entry=20000.25; tick at 77220.0 px=19979.0 -> STOP_HIT at 19978.75 (-$45.0)
        # Excluded fires:
        # 404: FLOOR_PIVOT_SWEEP_REVERSAL_LONG_OVERNIGHT (overnight sweep-reversal type -> MUST be excluded)
        # 405: PD_HIGH_SWEEP_REVERSAL_SHORT_OVERNIGHT (overnight sweep-reversal type -> MUST be excluded)
        # 406: FAILED_SWEEP_REVERSAL_LONG in GLOBEX -> MUST be excluded (RTH only)
        # 407: FAILED_SWEEP_REVERSAL_LONG on 2026-11-20 -> MUST be excluded (< 2026-11-23)
        # 408: FAILED_SWEEP_REVERSAL_LONG RTH on 2026-11-23 with NO fire_vx_tags row -> MUST be excluded
        fsr_rows = [
            _make_fire_row(401, d, f'{d} 15:05:00', f'{d} 15:55:00', 'FAILED_SWEEP_REVERSAL_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0,
                           session='RTH', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(402, d, f'{d} 15:15:00', f'{d} 15:55:00', 'FAILED_SWEEP_REVERSAL_SHORT', is_long=0,
                           entry_lo=20000.0, entry_hi=20002.0, stop=20020.0, t1=19980.0,
                           session='RTH', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(403, d, f'{d} 15:25:00', f'{d} 15:55:00', 'FAILED_SWEEP_REVERSAL_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0,
                           session='RTH', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(404, d, f'{d} 15:30:00', f'{d} 15:55:00', 'FLOOR_PIVOT_SWEEP_REVERSAL_LONG_OVERNIGHT', is_long=1,
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0,
                           session='RTH', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(405, d, f'{d} 15:35:00', f'{d} 15:55:00', 'PD_HIGH_SWEEP_REVERSAL_SHORT_OVERNIGHT', is_long=0,
                           entry_lo=20000.0, entry_hi=20002.0, stop=20020.0, t1=19980.0,
                           session='RTH', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(406, d, '2026-11-22 21:00:00', f'{d} 02:00:00', 'FAILED_SWEEP_REVERSAL_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0,
                           session='GLOBEX', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(407, '2026-11-20', '2026-11-20 10:00:00', '2026-11-20 12:00:00', 'FAILED_SWEEP_REVERSAL_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0,
                           session='RTH', sim_exit_model='STOP_TARGET_EXPIRY'),
            _make_fire_row(408, d, f'{d} 15:40:00', f'{d} 15:55:00', 'FAILED_SWEEP_REVERSAL_LONG', is_long=1,
                           entry_lo=20000.0, entry_hi=20002.0, stop=19980.0, t1=20020.0,
                           session='RTH', sim_exit_model='STOP_TARGET_EXPIRY'),
        ]

        ticks = pd.DataFrame([
            # Globex VACUUM_EXP (501)
            {'sec': 7212.0, 'price': 20001.0, 'size': 1000},
            {'sec': 7300.0, 'price': 20008.0, 'size': 15000},
            # AMT_TELL (511)
            {'sec': 57615.0, 'price': 20000.0, 'size': 100},
            {'sec': 57690.0, 'price': 19996.0, 'size': 100},
            # T-run FAILED_AUCTION (502)
            {'sec': 59490.0, 'price': 20000.0, 'size': 100},
            {'sec': 59580.0, 'price': 20020.25, 'size': 100},
            {'sec': 64800.0, 'price': 20005.0, 'size': 100},
            # FSR 401 (CONTANGO, LONG)
            {'sec': 75991.0, 'price': 20000.0, 'size': 100},
            {'sec': 76020.0, 'price': 20020.25, 'size': 100},
            # FSR 402 (UNKNOWN, SHORT)
            {'sec': 76591.0, 'price': 20001.0, 'size': 100},
            {'sec': 76620.0, 'price': 19979.75, 'size': 100},
            # FSR 403 (STRESS, LONG)
            {'sec': 77191.0, 'price': 20000.0, 'size': 100},
            {'sec': 77220.0, 'price': 19979.0, 'size': 100},
        ])

        # 1) Run baseline fixture WITHOUT FSR fires to snapshot existing cohort counts
        base_sim_p = os.path.join(tmp, 'base_sim.parquet')
        base_fires_p = os.path.join(tmp, 'base_fires.parquet')
        base_out_p = os.path.join(tmp, 'base_out.parquet')
        base_cnt_p = os.path.join(tmp, 'base_cnt.json')
        base_wm_p = os.path.join(tmp, 'base_wm.txt')
        pd.DataFrame(base_rows).to_parquet(base_sim_p, index=False)
        pd.DataFrame(base_rows).to_parquet(base_fires_p, index=False)
        base_counts = FV.run_forward_variants(
            sim_path=base_sim_p, fires_path=base_fires_p, live_lag_path=frozen_lag_p,
            minutes_path=None, live_dir=live_dir, out_path=base_out_p,
            counts_out_path=base_cnt_p, watermark_path=base_wm_p,
            now_utc_us=store.session_close_utc_us(d) + 1000,
            tick_loader=lambda _d: ticks,
            excluded_dates=set(),
            amt_tell_cfg=_mock_amt_tell_cfg(),
            tell_loader=lambda fs, cfg: base_tells,
            vacuum_skipped_loader=lambda fs: [],
            vx_tag_loader=lambda ids: {},
        )

        # 2) Run full fixture WITH FSR + excluded fires
        full_df = pd.DataFrame(base_rows + fsr_rows)
        full_df.to_parquet(sim_p, index=False)
        full_df.to_parquet(fires_p, index=False)

        vx_map = {
            401: 'CONTANGO',
            402: 'UNKNOWN',
            403: 'STRESS',
            404: 'CONTANGO',  # overnight type: must still be excluded
            405: 'CONTANGO',  # overnight type: must still be excluded
            406: 'CONTANGO',  # GLOBEX: must still be excluded
            407: 'CONTANGO',  # pre-2026-11-23: must still be excluded
            # 408 intentionally absent (missing fire_vx_tags row)
        }
        seen_vx_query_ids = []

        def _mock_vx_loader(ids):
            seen_vx_query_ids.extend(ids)
            return {int(i): vx_map[int(i)] for i in ids if int(i) in vx_map}

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            counts = FV.run_forward_variants(
                sim_path=sim_p, fires_path=fires_p, live_lag_path=frozen_lag_p,
                minutes_path=None, live_dir=live_dir, out_path=out_p,
                counts_out_path=cnt_p, watermark_path=wm_p,
                now_utc_us=store.session_close_utc_us(d) + 1000,
                tick_loader=lambda _d: ticks,
                excluded_dates=set(),
                amt_tell_cfg=_mock_amt_tell_cfg(),
                tell_loader=lambda fs, cfg: base_tells,
                vacuum_skipped_loader=lambda fs: [],
                vx_tag_loader=_mock_vx_loader,
            )

        stdout_text = buf.getvalue().lower()
        check('fsr_stdout_no_pnl', 'dollar' not in stdout_text and '$' not in stdout_text and 'mean' not in stdout_text, stdout_text)

        # Excluded IDs (404, 405, 406, 407) must never even be queried in fire_vx_tags
        check('fsr_vx_query_filtered', set(seen_vx_query_ids) == {401, 402, 403, 408}, seen_vx_query_ids)

        out_df = pd.read_parquet(out_p)
        fsr_out = out_df[out_df['prereg'] == FV.PREREG_FSR_CONTANGO]
        check('fsr_included_ids', set(fsr_out['id']) == {401, 402, 403}, set(fsr_out['id']))
        check('fsr_row_count', len(fsr_out) == 6, len(fsr_out))

        # 401 CONTANGO: TAKE_ALL = +37.5, SKIP_CONTANGO = 0.0
        r401_take = fsr_out[(fsr_out['id'] == 401) & (fsr_out['arm'] == 'TAKE_ALL')].iloc[0]
        r401_skip = fsr_out[(fsr_out['id'] == 401) & (fsr_out['arm'] == 'SKIP_CONTANGO')].iloc[0]
        check('fsr_401_take_all_exact', r401_take['delay_s'] == 90.19 and r401_take['filled'] and r401_take['outcome'] == 'TARGET_HIT'
              and r401_take['dollars'] == 37.5 and r401_take['vx_regime'] == 'CONTANGO', r401_take.to_dict())
        check('fsr_401_skip_contango_zero', r401_skip['delay_s'] == 90.19 and (not r401_skip['filled'])
              and r401_skip['outcome'] == 'SKIPPED_CONTANGO' and r401_skip['dollars'] == 0.0 and r401_skip['vx_regime'] == 'CONTANGO',
              r401_skip.to_dict())

        # 402 UNKNOWN: never skipped -> identical +39.5 in both arms
        r402_take = fsr_out[(fsr_out['id'] == 402) & (fsr_out['arm'] == 'TAKE_ALL')].iloc[0]
        r402_skip = fsr_out[(fsr_out['id'] == 402) & (fsr_out['arm'] == 'SKIP_CONTANGO')].iloc[0]
        check('fsr_402_unknown_never_skipped', r402_take['filled'] and r402_skip['filled']
              and r402_take['dollars'] == 39.5 and r402_skip['dollars'] == 39.5
              and r402_take['outcome'] == r402_skip['outcome'] == 'TARGET_HIT'
              and r402_take['vx_regime'] == r402_skip['vx_regime'] == 'UNKNOWN',
              (r402_take.to_dict(), r402_skip.to_dict()))

        # 403 STRESS: never skipped -> identical -45.0 in both arms
        r403_take = fsr_out[(fsr_out['id'] == 403) & (fsr_out['arm'] == 'TAKE_ALL')].iloc[0]
        r403_skip = fsr_out[(fsr_out['id'] == 403) & (fsr_out['arm'] == 'SKIP_CONTANGO')].iloc[0]
        check('fsr_403_stress_identical', r403_take['dollars'] == -45.0 and r403_skip['dollars'] == -45.0
              and r403_take['vx_regime'] == r403_skip['vx_regime'] == 'STRESS',
              (r403_take.to_dict(), r403_skip.to_dict()))

        # Blind counts file assertions
        disk_counts = json.load(open(cnt_p))
        _assert_no_forbidden_keys_or_values(disk_counts)
        fc = disk_counts['fsr_contango']
        check('fsr_counts_pooled', fc['fires'] == 3 and fc['days'] == 1 and fc['contango_tagged'] == 1
              and fc['skipped'] == 1 and fc['unknown'] == 1
              and fc['arms']['TAKE_ALL']['skipped'] == 0 and fc['arms']['SKIP_CONTANGO']['skipped'] == 1
              and fc['arms']['TAKE_ALL']['filled'] == 3 and fc['arms']['SKIP_CONTANGO']['filled'] == 2, fc)
        check('fsr_counts_directions', fc['by_direction']['LONG']['fires'] == 2
              and fc['by_direction']['LONG']['contango_tagged'] == 1
              and fc['by_direction']['LONG']['skipped'] == 1
              and fc['by_direction']['LONG']['unknown'] == 0
              and fc['by_direction']['SHORT']['fires'] == 1
              and fc['by_direction']['SHORT']['contango_tagged'] == 0
              and fc['by_direction']['SHORT']['skipped'] == 0
              and fc['by_direction']['SHORT']['unknown'] == 1
              and fc['by_direction']['pooled']['fires'] == 3, fc['by_direction'])
        check('fsr_counts_progress_and_interim', fc['progress']['fires_progress'] == '3 / 150'
              and fc['progress']['days_progress'] == '1 / 40'
              and fc['interim_looks']['look_1']['status'] == 'not reached'
              and fc['interim_looks']['look_2']['status'] == 'not reached'
              and (not fc['read_trigger']['ready_for_read']), fc)

        # Existing cohorts bit-identical on the shared fixture
        for existing_key in ('later_entry', 'trun', 'vacuum_tight_stop'):
            s_base = json.dumps(base_counts[existing_key], sort_keys=True)
            s_full = json.dumps(disk_counts[existing_key], sort_keys=True)
            check(f'existing_cohort_bit_identical_{existing_key}', s_base == s_full, (s_base, s_full))

        # Verify read-only DB helper load_fire_vx_tags_db executes cleanly without error
        check('fsr_db_readonly_empty', FV.load_fire_vx_tags_db([]) == {}, 'empty list')
        db_vx = FV.load_fire_vx_tags_db([1])
        check('fsr_db_readonly_smoke', isinstance(db_vx, dict), type(db_vx))

        # Verify backward-compatible read when an older parquet lacks vx_regime column
        legacy_p = os.path.join(tmp, 'legacy.parquet')
        legacy_cnt_p = os.path.join(tmp, 'legacy_cnt.json')
        legacy_df = pd.read_parquet(base_out_p).drop(columns=['vx_regime'])
        legacy_df.to_parquet(legacy_p, index=False)
        legacy_counts = FV.build_blind_counts(legacy_p, legacy_cnt_p, watermark=d, excluded_dates=set())
        check('legacy_parquet_compat', legacy_counts['fsr_contango']['fires'] == 0
              and json.dumps(legacy_counts['later_entry'], sort_keys=True) == json.dumps(base_counts['later_entry'], sort_keys=True),
              legacy_counts['fsr_contango'])


if __name__ == '__main__':
    test_no_fires_before_20261123()
    test_hand_traced_arms_and_eligibility()
    test_predicate_causal_poisoned_future_forecast()
    test_trun_exclusions_and_missing_jsonl()
    test_amendment_a1_tell_population_and_vacuum_counts()
    test_vacuum_tight_stop_prereg()
    test_fsr_contango_skip_prereg()
    print(f'ALL {ok} FORWARD_VARIANTS TESTS PASSED')
