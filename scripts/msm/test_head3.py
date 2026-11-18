"""Unit and smoke tests for MSM Head 3 (labels_head3.py, features_head3.py, eval_head3.py).
Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/test_head3.py
"""
import os
import sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store
import fills
import features as F
import features_head3 as FH3
import eval_head3 as EH3
from labels_head3 import simulate_setup

ZERO = fills.Band('ZERO', 0.0, 0, 0, 1)
ok = 0


def check(name, got, want):
    global ok
    assert got == want, f'{name}: got {got}, want {want}'
    ok += 1


def test_labels_hand_traced():
    sec = np.arange(56000.0, 80000.0, 10.0)
    base = np.full(len(sec), 20000.0)
    t_dec = 57000.0
    t_exp = 60600.0

    # 1) Immediate LONG target hit (1-tick through = 20020.25)
    p = base.copy()
    p[sec >= 57500.0] = 20020.25
    r = simulate_setup(sec, p, t_dec, t_exp, +1, 19999.0, 20001.0, 19990.0, 20020.0, ZERO, rth=True)
    check('imm_long_target', (r['filled'], r['outcome'], r['entry'], r['exit'], r['dollars']), (True, 'TARGET_HIT', 20000.0, 20020.0, 38.0))

    # 2) Exact target without through -> does NOT fill target, then gap-through stop at 19980.0 (cv-030)
    p = base.copy()
    p[sec >= 57500.0] = 20020.0
    p[sec >= 57600.0] = 19980.0
    r = simulate_setup(sec, p, t_dec, t_exp, +1, 19999.0, 20001.0, 19990.0, 20020.0, ZERO, rth=True)
    check('no_through_then_gap_stop', (r['filled'], r['outcome'], r['exit'], r['dollars']), (True, 'STOP_HIT', 19980.0, -42.0))

    # 3) Immediate LONG stop hit with REALISTIC slip (15s delay, 1-tick slip = 0.25)
    p = base.copy()
    p[sec >= 57020.0] = 20000.5
    p[sec >= 57200.0] = 19990.0
    r = simulate_setup(sec, p, t_dec, t_exp, +1, 19999.0, 20001.0, 19990.0, 20020.0, fills.REALISTIC, rth=True)
    check('imm_long_stop_realistic', (r['filled'], r['outcome'], r['entry'], r['exit'], r['dollars']),
          (True, 'STOP_HIT', 20000.75, 19989.75, fills.dollars(+1, 20000.75, 19989.75)))

    # 4) SHORT gap-through stop with REALISTIC slip
    p = base.copy()
    p[sec >= 57200.0] = 20015.0
    r = simulate_setup(sec, p, t_dec, t_exp, -1, 19999.0, 20001.0, 20010.0, 19980.0, fills.REALISTIC, rth=True)
    check('imm_short_gap_stop', (r['filled'], r['outcome'], r['entry'], r['exit']),
          (True, 'STOP_HIT', 19999.75, 20015.25))

    # 5) Time expiry capped at min(expires_at, 16:00 ET = 79200)
    p = base.copy()
    p[sec >= 79200.0] = 20005.0
    r = simulate_setup(sec, p, 75000.0, 82000.0, +1, 19999.0, 20001.0, 19990.0, 20020.0, ZERO, rth=True)
    check('expiry_rth_cap', (r['filled'], r['outcome'], r['exit'], r['t_exit']), (True, 'TIME_EXPIRED', 20005.0, 79200.0))

    # 6) Resting limit LONG: price starts at 20005 (> entry_hi 20001), pulls back to 20000.75 (1-tick through), fills at 20001, then hits target
    p = np.full(len(sec), 20005.0)
    p[sec >= 57300.0] = 20000.75
    p[sec >= 57600.0] = 20020.25
    r = simulate_setup(sec, p, t_dec, t_exp, +1, 19999.0, 20001.0, 19990.0, 20020.0, ZERO, rth=True)
    check('limit_long_fill_target', (r['filled'], r['fill_mode'], r['outcome'], r['entry'], r['exit'], r['dollars']),
          (True, 'LIMIT', 'TARGET_HIT', 20001.0, 20020.0, 36.0))

    # 7) Resting limit UNFILLED -> $0.0 in both arms
    p = np.full(len(sec), 20005.0)
    r = simulate_setup(sec, p, t_dec, t_exp, +1, 19999.0, 20001.0, 19990.0, 20020.0, fills.REALISTIC, rth=True)
    check('limit_unfilled', (r['filled'], r['outcome'], r['dollars']), (False, 'UNFILLED', 0.0))


def test_prefix_invariance():
    # Build synthetic 1-minute bars for 25 sessions; mutate bars >= t_dec on last session and verify identical features
    dates = [f'2026-01-{i + 1:02d}' for i in range(25)]
    rng = np.random.default_rng(123)
    rows = []
    for d in dates:
        px = 20000.0
        for s in range(store.RTH_OPEN_S, store.RTH_CLOSE_S, 60):
            o = px
            c = o + rng.normal(0, 2.0)
            h = max(o, c) + 1.0
            l = min(o, c) - 1.0
            v = int(rng.integers(50, 500))
            rows.append(dict(date=d, sec=float(s), o=o, h=h, l=l, c=c, v=v, buy=v // 2, sell=v - v // 2, n=20, code='NQH26'))
            px = c
    mn1 = pd.DataFrame(rows)
    mn2 = mn1.copy()
    t_dec = float(store.RTH_OPEN_S + 3600)  # 10:30 ET
    mask_future = (mn2['date'] == dates[-1]) & (mn2['sec'] >= t_dec)
    mn2.loc[mask_future, ['o', 'h', 'l', 'c']] += 500.0
    mn2.loc[mask_future, ['v', 'buy', 'sell']] += 10000

    ev = pd.DataFrame([dict(date=dates[-1], dec_sec=t_dec, kind='FIRE', cusum_dir=0, sigma=0.0005, close=20000.0)])
    f1 = F.build(ev, mn1)
    f2 = F.build(ev, mn2)
    for col in F.B_COLS + F.X_COLS:
        v1, v2 = f1[col].iloc[0], f2[col].iloc[0]
        if np.isnan(v1) and np.isnan(v2):
            continue
        assert np.isclose(v1, v2, atol=1e-12), f'prefix invariance failed for {col}: {v1} vs {v2}'
    global ok
    ok += 1


def test_forbidden_columns():
    clean_df = pd.DataFrame(columns=['id', 'date', 'dec_sec'] + FH3.FULL_COLS)
    FH3.assert_no_forbidden(clean_df)
    for bad_col in ('touch_quality_vol_z', 'actual_pnl', 'resolution', 'setup_type', 'origin_status', 'f_kyle30', 'f_kyle120'):
        bad_df = clean_df.copy()
        bad_df[bad_col] = 0.0
        raised = False
        try:
            FH3.assert_no_forbidden(bad_df)
        except AssertionError:
            raised = True
        assert raised, f'Expected AssertionError for forbidden column {bad_col}'
    global ok
    ok += 1


def test_synthetic_smoke():
    rng = np.random.default_rng(7)
    dates = [f'2026-07-{i + 1:02d}' for i in range(60)]
    rows = []
    for d in dates:
        for k in range(30):
            rows.append(dict(id=len(rows) + 1, date=d, dec_sec=56400.0 + k * 300.0, is_active=(k % 5 == 0), is_edge_attributable=True, bet_class_coarse='VALUE_FADE', w=1.0))
    df = pd.DataFrame(rows)
    for c in FH3.FULL_COLS:
        df[c] = rng.normal(0.0, 1.0, len(df))
    df['is_long'] = rng.integers(0, 2, len(df))

    # Noise smoke
    yr_n, _ = EH3.make_synthetic(df, 'noise', rng)
    df['y_target'] = yr_n
    pn, _ = EH3.expanding_wf(df, FH3.FULL_COLS, ycol='y_target', wcol='w', min_days=40, step=10, embargo=1)
    oos = ~np.isnan(pn)
    assert oos.sum() > 0

    # Planted smoke: must recover positive delta on planted +$25 * z(dir_f_imb30)
    yr_p, ys_p = EH3.make_synthetic(df, 'planted', rng)
    df['y_target'] = yr_p
    pp, _ = EH3.expanding_wf(df, FH3.FULL_COLS, ycol='y_target', wcol='w', min_days=40, step=10, embargo=1)
    ps, _ = EH3.expanding_wf(df, FH3.STATIC_COLS, ycol='y_target', wcol='w', min_days=40, step=10, embargo=1)
    ev = EH3.evaluate_policy(df[oos], pp[oos], yr_p[oos], ys_p[oos], p_static=ps[oos], nb=200, seed=7)
    assert ev['delta_realistic'] > 0.0, f'Planted smoke failed: delta={ev["delta_realistic"]}'
    global ok
    ok += 1


def test_pass_check():
    base_ev = dict(
        skip_rate=0.35,
        boot_1d=dict(ci95=[1.0, 5.0]),
        boot_5d=dict(ci95=[0.5, 5.5]),
        delta_stress=1.2,
        static_comp=dict(delta_full_minus_static=2.0, boot_1d_diff=dict(ci95=[0.5, 3.5]), delta_full_minus_static_value_fade=1.8),
        pooled_within_bc_delta=1.5,
        quintile_spearman=0.9,
        q5_minus_q1=10.0,
        halves=[2.0, 1.5],
        delta_active=0.5,
    )

    # Checkpoint 25 (harm-only: never PASS)
    ev25_ok = dict(base_ev, boot_1d=dict(ci95=[-1.0, 2.0]))
    r25 = EH3.pass_check(ev25_ok, 25, max_drift=0.8)
    check('cp25_continue', (r25['status'], r25['abort'], r25['passed']), ('CONTINUE', False, False))

    r25_harm = EH3.pass_check(dict(ev25_ok, boot_1d=dict(ci95=[-5.0, -0.1])), 25, max_drift=0.8)
    check('cp25_abort_ci', (r25_harm['status'], r25_harm['gates']['ci1_upper_lt_0']), ('ABORT', True))

    r25_skip_lo = EH3.pass_check(dict(ev25_ok, skip_rate=0.04), 25, max_drift=0.8)
    check('cp25_abort_skip_lo', (r25_skip_lo['status'], r25_skip_lo['gates']['skip_outside_05_70']), ('ABORT', True))

    r25_skip_hi = EH3.pass_check(dict(ev25_ok, skip_rate=0.71), 25, max_drift=0.8)
    check('cp25_abort_skip_hi', (r25_skip_hi['status'], r25_skip_hi['gates']['skip_outside_05_70']), ('ABORT', True))

    r25_drift = EH3.pass_check(ev25_ok, 25, max_drift=1.6)
    check('cp25_abort_drift', (r25_drift['status'], r25_drift['gates']['drift_gt_1_5']), ('ABORT', True))

    # Checkpoint 60 (primary)
    r60_pass = EH3.pass_check(base_ev, 60)
    check('cp60_pass', (r60_pass['status'], r60_pass['passed'], all(r60_pass['gates'].values())), ('PASS', True, True))

    r60_g1 = EH3.pass_check(dict(base_ev, boot_5d=dict(ci95=[-0.1, 4.0])), 60)
    check('cp60_fail_g1_5d', (r60_g1['status'], r60_g1['gates']['g1_ci_1d_5d']), ('FAIL', False))

    r60_g2 = EH3.pass_check(dict(base_ev, delta_stress=-0.1), 60)
    check('cp60_fail_g2_stress', (r60_g2['status'], r60_g2['gates']['g2_delta_stress']), ('FAIL', False))

    r60_g3a = EH3.pass_check(dict(base_ev, static_comp=dict(delta_full_minus_static=1.0, boot_1d_diff=dict(ci95=[-0.3, 2.3]), delta_full_minus_static_value_fade=1.0)), 60)   # A1: positive point, CI includes 0 -> FAIL
    check('cp60_fail_g3_static', (r60_g3a['status'], r60_g3a['gates']['g3_full_gt_static_and_within_bc']), ('FAIL', False))

    r60_g3b = EH3.pass_check(dict(base_ev, static_comp=dict(delta_full_minus_static=2.0, boot_1d_diff=dict(ci95=[0.5, 3.5]), delta_full_minus_static_value_fade=-0.1)), 60)   # A1: VALUE_FADE gain <= 0 -> FAIL
    check('cp60_fail_g3_bc', (r60_g3b['status'], r60_g3b['gates']['g3_full_gt_static_and_within_bc']), ('FAIL', False))

    r60_g4 = EH3.pass_check(dict(base_ev, quintile_spearman=-0.2), 60)
    check('cp60_fail_g4_rho', (r60_g4['status'], r60_g4['gates']['g4_quintile_spearman_and_q5_q1']), ('FAIL', False))

    r60_g5a = EH3.pass_check(dict(base_ev, halves=[2.0, -0.1]), 60)
    check('cp60_fail_g5_half', (r60_g5a['status'], r60_g5a['gates']['g5_both_halves_and_active']), ('FAIL', False))

    r60_g5b = EH3.pass_check(dict(base_ev, delta_active=-0.01), 60)
    check('cp60_fail_g5_active', (r60_g5b['status'], r60_g5b['gates']['g5_both_halves_and_active']), ('FAIL', False))


if __name__ == '__main__':
    test_labels_hand_traced()
    test_prefix_invariance()
    test_forbidden_columns()
    test_synthetic_smoke()
    test_pass_check()
    print(f'ALL {ok} HEAD 3 UNIT & SMOKE TESTS PASSED')
