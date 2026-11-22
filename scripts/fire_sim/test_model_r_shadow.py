"""Unit and integration tests for scripts/fire_sim/model_r_shadow.py (ALL synthetic fires).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/test_model_r_shadow.py
"""
import os
import sys
import json
import math
import tempfile
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for p in (HERE, MSM_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import fills
import model_r_shadow as MR

ok = 0


def check(name, cond, msg=''):
    global ok
    assert cond, f'{name} FAILED: {msg}'
    ok += 1


def _make_fire_row(
    fid,
    session_date,
    fired_at,
    setup_type='PD_VAH_FADE_SHORT',
    bet_class='VALUE_FADE',
    base_level='PD_VAH',
    session='RTH',
    is_long=0,
    entry_lo=20000.0,
    entry_hi=20002.0,
    stop=20020.0,
    t1=19980.0,
    dollars_R=25.0,
    mae_pts_R=5.0,
    outcome_R='TARGET_HIT',
    filled_R=True,
    sim_exit_model='STOP_TARGET_EXPIRY',
    expires_at=None,
):
    if expires_at is None:
        expires_at = f'{session_date} 15:55:00' if session == 'RTH' else f'{session_date} 09:00:00'
    return dict(
        id=int(fid),
        trade_date=session_date,
        session_date=session_date,
        fired_at=fired_at,
        expires_at=expires_at,
        create_lag_min=0.1,
        setup_type=setup_type,
        origin_status='SHADOW',
        is_cluster_primary=True,
        pass_real=True,
        pass_mtm=True,
        bet_class=bet_class,
        strategy_family='MEAN_REVERSION',
        base_level=base_level,
        direction='LONG' if is_long == 1 else 'SHORT',
        is_long=is_long,
        entry_zone_low=entry_lo,
        entry_zone_high=entry_hi,
        stop_level=stop,
        t1_level=t1,
        price_at_detection=entry_lo,
        session=session,
        entry_kind='INSIDE',
        is_sim_forward=False,
        sim_forward_added_date=None,
        sim_forward_read_at=np.nan,
        sim_forward_prereg=None,
        sim_exit_model=sim_exit_model,
        valid_geometry=True,
        filled_R=filled_R,
        outcome_R=outcome_R,
        dollars_R=float(dollars_R),
        mae_pts_R=float(mae_pts_R),
        mfe_pts_R=10.0,
    )


def _make_synthetic_minutes(dates, base_price=20000.0, step_ret=0.0005):
    """Build deterministic 1-min bars across RTH+Globex for EWMA sigma & kill_buffer."""
    rows = []
    # RTH open = 55800 s, close = 79200 s; Globex 0..55800
    secs = np.arange(0, 79200, 60, dtype=np.int64)
    for di, d in enumerate(dates):
        sign = 1.0
        px = base_price + di * 2.0
        for si, s in enumerate(secs):
            sign = -sign
            delta = px * step_ret * sign
            o = px
            c = px + delta
            h = max(o, c) + 2.0
            l = min(o, c) - 2.0
            rows.append({
                'date': d,
                'sec': int(s),
                'o': o,
                'h': h,
                'l': l,
                'c': c,
                'v': 100,
                'buy': 50,
                'sell': 50,
                'n': 10,
                'evening_missing': False,
                'code': 'NQZ6',
            })
            px = c
    return pd.DataFrame(rows)


def _write_parquets(tmp, rows):
    df = pd.DataFrame(rows)
    fires_cols = [
        'id', 'trade_date', 'session_date', 'fired_at', 'expires_at', 'create_lag_min',
        'setup_type', 'origin_status', 'is_cluster_primary', 'pass_real', 'pass_mtm',
        'bet_class', 'strategy_family', 'base_level', 'direction', 'is_long',
        'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'price_at_detection',
        'session', 'entry_kind', 'is_sim_forward', 'sim_forward_added_date',
        'sim_forward_read_at', 'sim_forward_prereg', 'sim_exit_model',
    ]
    fires_p = os.path.join(tmp, 'fires.parquet')
    sim_p = os.path.join(tmp, 'fire_sim_outcomes.parquet')
    df[fires_cols].to_parquet(fires_p, index=False)
    df.to_parquet(sim_p, index=False)
    return fires_p, sim_p


def test_j1_hand_examples_cushion_150_900_2000():
    # J1 numbers: VaR_hold = 120, c_max = 0.15, strong EV/sd so f_risk clips at c_max = 0.15
    ev = 50.0
    tsd = 20.0  # 0.25 * 50 * 120 / 400 = 3.75 -> clipped to c_max = 0.15
    r150 = MR.size_fire(150.0, 0.0, False, 120.0, ev, tsd, c_max=0.15, k_cap=10)
    check('j1_c150_veto', r150['K_shadow'] == 0 and r150['K_taken'] == 0 and r150['decision'] == 'VAR_VETO' and r150['reason'] == 'cushion' and not r150['halted_after'], r150)

    r900 = MR.size_fire(900.0, 0.0, False, 120.0, ev, tsd, c_max=0.15, k_cap=10)
    check('j1_c900_k1', r900['K_shadow'] == 1 and r900['K_taken'] == 1 and r900['decision'] == 'TAKEN', r900)

    r2000 = MR.size_fire(2000.0, 0.0, False, 120.0, ev, tsd, c_max=0.15, k_cap=10)
    check('j1_c2000_k2', r2000['K_shadow'] == 2 and r2000['K_taken'] == 2 and r2000['decision'] == 'TAKEN', r2000)

    # K_CAP=1 ladder cap: K_shadow=2 logged, K_taken=1 traded
    r2000_cap1 = MR.size_fire(2000.0, 0.0, False, 120.0, ev, tsd, c_max=0.15, k_cap=1)
    check('j1_c2000_kcap1', r2000_cap1['K_shadow'] == 2 and r2000_cap1['K_taken'] == 1 and r2000_cap1['decision'] == 'TAKEN', r2000_cap1)


def test_portfolio_budget_blocks_second_leg():
    # At cushion=1200, c_max=0.15 -> budget = 180. Leg 1 takes K=1 (open VaR = 120).
    # Leg 2 with VaR_hold=120 only has 60 remaining -> budget_full -> VAR_VETO!
    r1 = MR.size_fire(1200.0, 0.0, False, 120.0, 50.0, 20.0, c_max=0.15, k_cap=5)
    check('budget_leg1_taken', r1['K_shadow'] == 1 and r1['decision'] == 'TAKEN', r1)

    r2 = MR.size_fire(1200.0, 120.0, False, 120.0, 50.0, 20.0, c_max=0.15, k_cap=5)
    check('budget_leg2_blocked', r2['K_shadow'] == 0 and r2['K_taken'] == 0 and r2['decision'] == 'VAR_VETO' and r2['reason'] == 'budget_full', r2)


def test_division_guards_and_ev_veto():
    for bad_var in (0.0, -5.0, None, float('nan')):
        rv = MR.size_fire(2000.0, 0.0, False, bad_var, 50.0, 20.0, c_max=0.15, k_cap=1)
        check(f'guard_var_{bad_var}', rv['K_shadow'] == 0 and rv['decision'] == 'VAR_VETO' and rv['reason'] == 'var_missing', rv)

    for bad_tsd in (0.0, -10.0, None, float('nan')):
        rt = MR.size_fire(2000.0, 0.0, False, 120.0, 50.0, bad_tsd, c_max=0.15, k_cap=1)
        check(f'guard_tsd_{bad_tsd}', rt['K_shadow'] == 0 and rt['decision'] == 'VAR_VETO' and rt['reason'] == 'trade_sd_missing', rt)

    for bad_ev in (0.0, -12.0, None, float('nan')):
        re = MR.size_fire(2000.0, 0.0, False, 120.0, bad_ev, 20.0, c_max=0.15, k_cap=1)
        check(f'guard_ev_{bad_ev}', re['K_shadow'] == 0 and re['decision'] == 'VAR_VETO' and re['reason'] == 'ev_non_positive', re)


def test_evaluation_halt_absorbing_until_reset():
    # Cushion 100 < VaR_hold 120 triggers EVALUATION_HALT, which absorbs subsequent healthy fires until reset
    r_halt = MR.size_fire(100.0, 0.0, False, 120.0, 50.0, 20.0, c_max=0.15, k_cap=1)
    check('halt_triggers', r_halt['decision'] == 'EVALUATION_HALT' and r_halt['halted_after'] is True and r_halt['K_shadow'] == 0, r_halt)

    # Even with cushion=2000, halted=True absorbs it
    r_absorb = MR.size_fire(2000.0, 0.0, True, 120.0, 50.0, 20.0, c_max=0.15, k_cap=1)
    check('halt_absorbs', r_absorb['decision'] == 'EVALUATION_HALT' and r_absorb['halted_after'] is True and r_absorb['K_taken'] == 0, r_absorb)

    # Manual reset in EvaluationAccount clears halt
    acc = MR.EvaluationAccount()
    acc.halted = True
    acc.reset_halt()
    r_resumed = MR.size_fire(2000.0, 0.0, acc.halted, 120.0, 50.0, 20.0, c_max=0.15, k_cap=1)
    check('halt_resumes_after_reset', r_resumed['decision'] == 'TAKEN' and r_resumed['K_taken'] == 1, r_resumed)


def test_floor_stops_trailing_at_3000():
    acc = MR.EvaluationAccount()
    check('floor_init', acc.floor == -2000.0, acc.floor)

    acc.realized_equity = 1500.0
    acc.end_of_session()
    check('floor_at_1500', acc.floor == -500.0 and acc.best_eod_equity == 1500.0, (acc.floor, acc.best_eod_equity))

    acc.realized_equity = 3000.0
    acc.end_of_session()
    check('floor_at_3000', acc.floor == 1000.0 and acc.best_eod_equity == 3000.0, (acc.floor, acc.best_eod_equity))

    # Stops trailing once equity reached +3000 (stays at +1000 even at +5000 EOD)
    acc.realized_equity = 5000.0
    acc.end_of_session()
    check('floor_locked_at_5000', acc.floor == 1000.0 and acc.best_eod_equity == 5000.0, (acc.floor, acc.best_eod_equity))

    # Pullback to 2500 EOD does not lower best_eod_equity or floor
    acc.realized_equity = 2500.0
    acc.end_of_session()
    check('floor_stays_locked_on_pullback', acc.floor == 1000.0 and acc.best_eod_equity == 5000.0, (acc.floor, acc.best_eod_equity))


def test_intraday_breach_from_dip_and_recover_mtm_and_kill():
    # 1) MTM path dips below floor (-2000) intraday and recovers to +200 -> breach MUST be detected
    acc = MR.EvaluationAccount()
    leg = MR.OpenLeg(
        fire_id=1, k_taken=1, var_hold=120.0,
        t_entry=56000.0, t_exit=57000.0, dollars_1ct=200.0,
        mtm_path=[(56000.0, 0.0), (56200.0, -2050.0), (57000.0, 202.0)],
        rth=True,
    )
    acc.add_leg(leg)
    acc.end_of_session(kill_buffer_per_contract=0.0)
    check('mtm_dip_recover_breach', acc.breached is True and acc.breach_count == 1 and acc.intraday_kill_count == 0 and acc.halted is True, (acc.breached, acc.breach_count, acc.intraday_kill_count))

    # 2) Intraday kill saves account BEFORE floor touch when kill_buffer=100 (-1950 <= -2000 + 100)
    acc2 = MR.EvaluationAccount()
    leg2 = MR.OpenLeg(
        fire_id=2, k_taken=1, var_hold=120.0,
        t_entry=56000.0, t_exit=57000.0, dollars_1ct=-2200.0,
        mtm_path=[(56000.0, 0.0), (56200.0, -1950.0), (57000.0, -2200.0)],
        rth=True,
    )
    acc2.add_leg(leg2)
    acc2.end_of_session(kill_buffer_per_contract=100.0)
    # Flattened at -1950 - 0.50 (1 tick RTH) - 2.00 (comm) = -1952.50 > -2000 -> killed, NOT breached
    check('intraday_kill_before_breach', acc2.intraday_kill_count == 1 and acc2.breached is False and abs(acc2.realized_equity - (-1952.50)) < 1e-9, (acc2.intraday_kill_count, acc2.breached, acc2.realized_equity))


def test_end_to_end_forward_start_no_future_leak_budget_and_a3():
    with tempfile.TemporaryDirectory() as tmp:
        train_dates = [f'2026-10-{d:02d}' for d in range(1, 26)]
        pre_fwd_date = '2026-11-20'   # < FORWARD_START ('2026-11-23')
        fwd_d1 = '2026-11-23'
        fwd_d2 = '2026-11-24'
        all_dates = train_dates + [pre_fwd_date, fwd_d1, fwd_d2]
        mn_df = _make_synthetic_minutes(all_dates)

        rows = []
        fid = 1
        # 25 training fires on 25 days for PD_VAH_FADE_SHORT (healthy positive EV, moderate SD, moderate MAE)
        for idx, d in enumerate(train_dates):
            pnl = 45.0 if idx % 3 != 0 else -15.0
            rows.append(_make_fire_row(
                fid, d, f'{d} 10:00:00',
                setup_type='PD_VAH_FADE_SHORT', bet_class='VALUE_FADE', base_level='PD_VAH',
                dollars_R=pnl, mae_pts_R=4.0 + (idx % 5), outcome_R='TARGET_HIT' if pnl > 0 else 'STOP_HIT',
            ))
            fid += 1

        # Single n=1 setup in same bet_class/base_level to verify A3 trade_sd fallback (n < 2 -> parent)
        rows.append(_make_fire_row(
            fid, '2026-10-25', '2026-10-25 11:00:00',
            setup_type='PD_VAH_FADE_LONG', bet_class='VALUE_FADE', base_level='PD_VAH',
            is_long=1, dollars_R=40.0, mae_pts_R=5.0, outcome_R='TARGET_HIT',
        ))
        fid += 1

        # Pre-FORWARD_START fire (2026-11-20) -> MUST NOT be sized or scored (even with huge P&L, cushion on 11-23 stays 2000.0)
        pre_id = fid
        rows.append(_make_fire_row(
            pre_id, pre_fwd_date, f'{pre_fwd_date} 10:00:00',
            setup_type='PRE_ONLY_SETUP', bet_class='PRE_ONLY', base_level='PRE_ONLY',
            dollars_R=2500.0, mae_pts_R=5.0, outcome_R='TARGET_HIT',
        ))
        fid += 1

        # Forward fires on 2026-11-23 (>= FORWARD_START): two concurrent fires (10:00 and 10:05)
        f1_id = fid
        rows.append(_make_fire_row(
            f1_id, fwd_d1, f'{fwd_d1} 10:00:00',
            setup_type='PD_VAH_FADE_SHORT', bet_class='VALUE_FADE', base_level='PD_VAH',
            dollars_R=30.0, mae_pts_R=4.0, outcome_R='TARGET_HIT',
        ))
        fid += 1

        f2_id = fid
        rows.append(_make_fire_row(
            f2_id, fwd_d1, f'{fwd_d1} 10:05:00',
            setup_type='PD_VAH_FADE_LONG', bet_class='VALUE_FADE', base_level='PD_VAH',
            is_long=1, dollars_R=30.0, mae_pts_R=4.0, outcome_R='TARGET_HIT',
        ))
        fid += 1

        # Forward fire on 2026-11-24 (evening Globex belonging to session_date=2026-11-24)
        f3_id = fid
        rows.append(_make_fire_row(
            f3_id, fwd_d2, '2026-11-23 20:00:00',
            setup_type='PD_VAH_FADE_SHORT', bet_class='VALUE_FADE', base_level='PD_VAH',
            session='GLOBEX', dollars_R=30.0, mae_pts_R=4.0, outcome_R='TARGET_HIT',
        ))
        fid += 1

        fires_p, sim_p = _write_parquets(tmp, rows)
        mtm_ov = {
            f1_id: {'filled': True, 'dollars': 30.0, 't_entry': 57615.0, 't_exit': 58200.0, 'mtm_path': [(57615.0, 0.0), (58200.0, 32.0)]},
            f2_id: {'filled': True, 'dollars': 30.0, 't_entry': 57915.0, 't_exit': 58500.0, 'mtm_path': [(57915.0, 0.0), (58500.0, 32.0)]},
            f3_id: {'filled': True, 'dollars': 30.0, 't_entry': 7215.0, 't_exit': 7800.0, 'mtm_path': [(7215.0, 0.0), (7800.0, 32.0)]},
        }
        out_p = os.path.join(tmp, 'model_r_shadow.json')
        res_clean = MR.run_model_r_shadow(
            sim_p, fires_path=fires_p, out_path=out_p,
            minutes_df=mn_df, mtm_overrides=mtm_ov, kill_buffer_override=50.0,
            c_max=0.10, k_cap=1,
        )

        # 1) Pre-FORWARD_START fire must never be in rows or summary
        row_ids = [r['id'] for r in res_clean['rows']]
        check('no_pre_forward_start', pre_id not in row_ids and res_clean['summary']['fires'] == 3 and row_ids == [f1_id, f2_id, f3_id], row_ids)

        # 2) Verify A3 fallback allowed f2_id (n=1 setup PD_VAH_FADE_LONG) to resolve trade_sd & size
        r_f1, r_f2, r_f3 = res_clean['rows']
        check('f1_taken', r_f1['decision'] == 'TAKEN' and r_f1['K_taken'] == 1 and r_f1['sigma'] > 0 and r_f1['VaR_hold'] > 0 and r_f1['cushion_before'] == 2000.0, r_f1)
        check('f2_a3_fallback_sized', r_f2['VaR_hold'] is not None and r_f2['decision'] == 'TAKEN', r_f2)
        check('f3_globex_sigma_present', r_f3['sigma'] is not None and r_f3['sigma'] > 0 and r_f3['VaR_hold'] > 0, r_f3)

        # 3) Counts-only check: no cumulative P&L / P(pass) / 1-MNQ comparison keys anywhere
        disk_json = open(out_p).read()
        for forbidden in ('cum_pnl', 'p_pass', 'fixed_1_mnq', 'total_pnl'):
            check(f'counts_only_no_{forbidden}', forbidden not in disk_json.lower(), forbidden)

        # 4) Poisoned future fire leak test: add monstrously poisoned fires on fwd_d1 (session_date == fwd_d1)
        #    and fwd_d2 -> MUST NOT change f1_id or f2_id on fwd_d1!
        poison_rows = list(rows) + [
            _make_fire_row(
                9001, fwd_d1, f'{fwd_d1} 14:00:00',
                setup_type='PD_VAH_FADE_SHORT', bet_class='VALUE_FADE', base_level='PD_VAH',
                dollars_R=-99999.0, mae_pts_R=99999.0, outcome_R='STOP_HIT',
            ),
            _make_fire_row(
                9002, fwd_d2, f'{fwd_d2} 14:00:00',
                setup_type='PD_VAH_FADE_SHORT', bet_class='VALUE_FADE', base_level='PD_VAH',
                dollars_R=99999.0, mae_pts_R=99999.0, outcome_R='STOP_HIT',
            ),
        ]
        fires_p2, sim_p2 = _write_parquets(tmp, poison_rows)
        mtm_ov2 = dict(mtm_ov)
        mtm_ov2[9001] = {'filled': True, 'dollars': -10.0, 't_entry': 72015.0, 't_exit': 72300.0, 'mtm_path': [(72015.0, 0.0), (72300.0, -8.0)]}
        mtm_ov2[9002] = {'filled': True, 'dollars': -10.0, 't_entry': 72015.0, 't_exit': 72300.0, 'mtm_path': [(72015.0, 0.0), (72300.0, -8.0)]}
        res_poison = MR.run_model_r_shadow(
            sim_p2, fires_path=fires_p2,
            minutes_df=mn_df, mtm_overrides=mtm_ov2, kill_buffer_override=50.0,
            c_max=0.10, k_cap=1,
        )
        p_by_id = {r['id']: r for r in res_poison['rows']}
        for fid_chk, orig in ((f1_id, r_f1), (f2_id, r_f2)):
            got = p_by_id[fid_chk]
            check(
                f'no_future_leak_{fid_chk}',
                got['VaR_hold'] == orig['VaR_hold']
                and got['f_risk'] == orig['f_risk']
                and got['K_shadow'] == orig['K_shadow']
                and got['K_taken'] == orig['K_taken']
                and got['decision'] == orig['decision'],
                (orig, got),
            )

        # 5) End-to-end EVALUATION_HALT absorption & --reset-session recovery in run_model_r_shadow
        #    Force f1_id to lose -$1995 (floor=-2000, f2=+10 -> cushion=15 < VaR_hold=18.5) -> halt until reset on fwd_d2
        halt_rows = [r for r in rows if r['id'] != pre_id]
        f1_after_id = 8001
        halt_rows.append(_make_fire_row(
            f1_after_id, fwd_d1, f'{fwd_d1} 11:00:00',
            setup_type='PD_VAH_FADE_SHORT', bet_class='VALUE_FADE', base_level='PD_VAH',
            dollars_R=30.0, mae_pts_R=4.0, outcome_R='TARGET_HIT',
        ))
        fires_h, sim_h = _write_parquets(tmp, halt_rows)
        mtm_halt = {
            f1_id: {'filled': True, 'dollars': -1995.0, 't_entry': 57615.0, 't_exit': 58200.0, 'mtm_path': [(57615.0, 0.0), (58200.0, -1993.0)]},
            f2_id: {'filled': True, 'dollars': 10.0, 't_entry': 57915.0, 't_exit': 58000.0, 'mtm_path': [(57915.0, 0.0), (58000.0, 12.0)]},
            f1_after_id: {'filled': True, 'dollars': 30.0, 't_entry': 61215.0, 't_exit': 61500.0, 'mtm_path': [(61215.0, 0.0), (61500.0, 32.0)]},
            f3_id: {'filled': True, 'dollars': 30.0, 't_entry': 7215.0, 't_exit': 7800.0, 'mtm_path': [(7215.0, 0.0), (7800.0, 32.0)]},
        }
        # Without reset: f1_after_id triggers EVALUATION_HALT (cushion=15 < VaR_hold=18.5) and f3_id stays halted
        res_no_reset = MR.run_model_r_shadow(
            sim_h, fires_path=fires_h, minutes_df=mn_df, mtm_overrides=mtm_halt,
            kill_buffer_override=0.0, c_max=0.10, k_cap=1,
        )
        by_id_nr = {r['id']: r for r in res_no_reset['rows']}
        check('e2e_halt_triggered', by_id_nr[f1_after_id]['decision'] == 'EVALUATION_HALT' and by_id_nr[f3_id]['decision'] == 'EVALUATION_HALT', by_id_nr)

        # With reset on fwd_d2: prior halt flag is cleared (so f3 re-evaluates cushion_below_var instead of 'halted')
        res_with_reset = MR.run_model_r_shadow(
            sim_h, fires_path=fires_h, minutes_df=mn_df, mtm_overrides=mtm_halt,
            kill_buffer_override=0.0, c_max=0.10, k_cap=1, reset_sessions={fwd_d2},
        )
        by_id_wr = {r['id']: r for r in res_with_reset['rows']}
        check(
            'e2e_reset_clears_prior_halt',
            by_id_nr[f3_id]['reason'] == 'halted' and by_id_wr[f3_id]['reason'] == 'cushion_below_var',
            (by_id_nr[f3_id], by_id_wr[f3_id]),
        )


def test_var_hold_family_to_kind_fallback():
    # Family A has 5 fires (<20) with small MAE; Kind 'LEVEL' has 25 fires with larger MAE -> falls back to kind
    rows = []
    for i in range(5):
        rows.append(dict(filled_R=True, sigma_at_fire=0.001, mae_pts_R=1.0, outcome_R='TARGET_HIT', session='RTH', family='FAM_TINY', kind='LEVEL'))
    for i in range(25):
        rows.append(dict(filled_R=True, sigma_at_fire=0.001, mae_pts_R=10.0, outcome_R='STOP_HIT', session='RTH', family='FAM_BIG', kind='LEVEL'))
    tdf = pd.DataFrame(rows)

    vh_big, src_big = MR.fit_var_hold(tdf, 'FAM_BIG', 'LEVEL', 0.001, min_var_samples=20)
    vh_tiny, src_tiny = MR.fit_var_hold(tdf, 'FAM_TINY', 'LEVEL', 0.001, min_var_samples=20)
    # 10.0 * 2 + 0.50 (1 tick) + 2.00 (comm) = 22.50
    check('var_family_used', src_big == 'family' and abs(vh_big - 22.50) < 1e-9, (vh_big, src_big))
    check('var_kind_fallback', src_tiny == 'kind' and abs(vh_tiny - 22.50) < 1e-9, (vh_tiny, src_tiny))

    vh_none, src_none = MR.fit_var_hold(tdf, 'FAM_NONE', 'OTHER', 0.001, min_var_samples=20)
    check('var_missing_small_kind', vh_none is None and src_none == 'var_missing', (vh_none, src_none))


def test_a3_trade_sd_fallback_hierarchy_and_sigma_causality():
    # A3: trade_sd with n < 2 falls back setup -> level -> family -> kind; None if no ancestor has n >= 2
    lb_mock = {
        'level': {
            'grand_mean': 15.0,
            'families': [{'family': 'VALUE_FADE', 'bet_class': 'VALUE_FADE', 'n': 10, 'shrunk_mean': 18.0, 'trade_sd': 40.0}],
            'levels': [{'bet_class': 'VALUE_FADE', 'base_level': 'PD_VAH', 'n': 5, 'shrunk_mean': 20.0, 'trade_sd': 30.0}],
            'setups': [
                {'setup_type': 'S_N1', 'bet_class': 'VALUE_FADE', 'base_level': 'PD_VAH', 'n': 1, 'shrunk_mean': 20.0, 'trade_sd': None},
                {'setup_type': 'S_ORPHAN', 'bet_class': 'OTHER_BC', 'base_level': 'OTHER_LVL', 'n': 1, 'shrunk_mean': 15.0, 'trade_sd': None},
            ],
        },
        'market_mechanics': {
            'grand_mean': 22.0,
            'families': [{'family': 'VACUUM_EXP', 'n': 8, 'shrunk_mean': 25.0, 'trade_sd': 35.0}],
            'setups': [{'setup_type': 'VACUUM_EXP_LONG', 'n': 1, 'shrunk_mean': 25.0, 'trade_sd': None}],
        },
    }
    ev1, tsd1 = MR.lookup_ev_and_trade_sd(lb_mock, {'LEVEL': 55.0}, 'S_N1', 'LEVEL', 'VALUE_FADE', 'PD_VAH')
    check('a3_level_fallback', ev1 == 20.0 and tsd1 == 30.0, (ev1, tsd1))

    ev2, tsd2 = MR.lookup_ev_and_trade_sd(lb_mock, {'LEVEL': 55.0}, 'S_ORPHAN', 'LEVEL', 'OTHER_BC', 'OTHER_LVL')
    check('a3_kind_fallback', ev2 == 15.0 and tsd2 == 55.0, (ev2, tsd2))

    ev3, tsd3 = MR.lookup_ev_and_trade_sd(lb_mock, {'LEVEL': None}, 'S_ORPHAN', 'LEVEL', 'OTHER_BC', 'OTHER_LVL')
    check('a3_none_when_no_ancestor', ev3 == 15.0 and tsd3 is None, (ev3, tsd3))

    ev4, tsd4 = MR.lookup_ev_and_trade_sd(lb_mock, {'MARKET_MECHANICS': 60.0}, 'VACUUM_EXP_LONG', 'MARKET_MECHANICS', 'VACUUM_EXP', 'VACUUM_EXP')
    check('a3_mm_family_fallback', ev4 == 25.0 and tsd4 == 35.0, (ev4, tsd4))

    # cv-118 sigma causality: future bars (>= cutoff + 60) poisoned to 99999 must not alter sigma_at_fire
    dates = ['2026-11-22', '2026-11-23']
    mn_clean = _make_synthetic_minutes(dates)
    mn_poison = mn_clean.copy()
    # Fire at 2026-11-23 10:00:30 ET -> t_dec = 57630s -> cutoff_bar_sec = 57540s (09:59)
    # Bar at 10:00 (sec = 57600) is NOT closed at 10:00:30 -> poison sec >= 57600!
    mask_future = (mn_poison['date'] == '2026-11-23') & (mn_poison['sec'] >= 57600)
    mn_poison.loc[mask_future, 'c'] = 35000.0

    class _Row:
        session_date = '2026-11-23'
        fired_at = '2026-11-23 10:00:30'
        sigma_at_fire = None

    lut_clean = MR.build_ewma_sigma_lut(mn_clean, 30)
    lut_poison = MR.build_ewma_sigma_lut(mn_poison, 30)
    s_clean = MR.lookup_sigma_at_fire(_Row(), lut_clean, 30)
    s_poison = MR.lookup_sigma_at_fire(_Row(), lut_poison, 30)
    check('cv118_sigma_causal', s_clean is not None and s_clean == s_poison, (s_clean, s_poison))


if __name__ == '__main__':
    test_j1_hand_examples_cushion_150_900_2000()
    test_portfolio_budget_blocks_second_leg()
    test_division_guards_and_ev_veto()
    test_evaluation_halt_absorbing_until_reset()
    test_floor_stops_trailing_at_3000()
    test_intraday_breach_from_dip_and_recover_mtm_and_kill()
    test_end_to_end_forward_start_no_future_leak_budget_and_a3()
    test_var_hold_family_to_kind_fallback()
    test_a3_trade_sd_fallback_hierarchy_and_sigma_causality()
    print(f'ALL {ok} MODEL_R_SHADOW TESTS PASSED')
