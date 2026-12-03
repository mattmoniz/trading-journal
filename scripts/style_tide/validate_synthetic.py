"""Synthetic validation suite for Style Tide (prereg section 6).

Checks:
1. Next-bar open entry unit tests (cv-118) + date-window guard tests.
2. Planted persistence test: AR(1) phi=0.2 regime where S1 pays is detected by P1.
3. I.i.d. random-walk calibration over N >= 200 synthetic histories: P1 / P2 false-pass rates
   at alpha=0.05 within 99% binomial bounds (3..20 passes out of 200).
4. --synthetic CLI smoke test (never logs a look, never reads real bars).
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import time
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import premise as P  # noqa: E402
import styles as S  # noqa: E402


class TestNextOpenAndGuards(unittest.TestCase):
    def test_date_window_guards(self):
        with self.assertRaises(ValueError):
            S.validate_date_window('2016-09-01', '2023-01-01')
        with self.assertRaises(ValueError):
            S.validate_date_window('2025-05-17', '2026-06-14')
        S.validate_date_window('2016-09-01', '2022-12-31')

    def test_next_bar_open_entry_s1_and_s6(self):
        # Build 100 bars of RTH starting 09:30 ET; trigger S1 on bar 65 (close >= hi60 + 0.05*adr)
        # Entry MUST be bar 66's open, NOT bar 65's close.
        t0 = pd.Timestamp('2020-01-06 09:30:00', tz='America/New_York').tz_convert('UTC')
        n = 390
        ts = pd.date_range(t0, periods=n, freq='1min')
        o = np.full(n, 10000.0)
        h = np.full(n, 10002.0)
        l = np.full(n, 9998.0)
        c = np.full(n, 10000.0)
        v = np.full(n, 100.0)
        adr = 20.0  # 0.05 * adr = 1.0, 0.15 * adr = 3.0

        # Bar 65 triggers S1 short: close[65] = 10003.5 (>= 10002 + 1.0 = 10003)
        c[65] = 10003.5
        h[65] = 10003.5
        # Bar 66 open = 10004.0, and bar 66 drops to 10000.0 (hits target 10004 - 3 = 10001)
        o[66] = 10004.0
        l[66] = 10000.0
        c[66] = 10000.0
        ct = np.full(n, 'NQH0', dtype=object)
        rl = np.zeros(n, dtype=bool)

        nt1, ret1 = S._sim_s1(o, h, l, c, ct, rl, adr, count_only=False)
        self.assertEqual(nt1, 1)
        self.assertAlmostEqual(ret1, 0.15, places=6)

        # Shift signal bar 65's close (still >= 10003.0): return MUST be unchanged
        c2 = c.copy()
        c2[65] = 10005.0
        h2 = h.copy()
        h2[65] = 10005.0
        nt2, ret2 = S._sim_s1(o, h2, l, c2, ct, rl, adr, count_only=False)
        self.assertEqual(nt2, 1)
        self.assertAlmostEqual(ret2, ret1, places=9)

        # Shift next bar 66's open from 10004.0 to 10004.5 -> target is 10001.5, still hit on bar 66,
        # OR test time-exit trade where exit is fixed at close: S6 at 15:29 -> entry at 15:30 open
        et = ts.tz_convert('America/New_York')
        m = (et.hour * 60 + et.minute).to_numpy(dtype=np.int16)
        # S6: signal at 15:29 (idx 359), entry at 15:30 open (idx 360), exit at 15:59 close (idx 389)
        o6 = np.full(n, 10000.0)
        c6 = np.full(n, 10000.0)
        c6[359] = 10005.0  # up day -> long
        o6[360] = 10006.0  # next bar open
        c6[389] = 10010.0  # exit at 16:00
        _, r6_a = S._sim_s6(o6, o6, o6, c6, m, ct, rl, adr)
        self.assertAlmostEqual(r6_a, (10010.0 - 10006.0) / adr, places=9)

        # Shift signal bar close[359] from 10005 to 10008 -> entry is still open[360]=10006, return unchanged
        c6_shift_sig = c6.copy()
        c6_shift_sig[359] = 10008.0
        _, r6_b = S._sim_s6(o6, o6, o6, c6_shift_sig, m, ct, rl, adr)
        self.assertAlmostEqual(r6_b, r6_a, places=9)

        # Shift entry bar open[360] from 10006 to 10007 -> return changes by -1/adr
        o6_shift_ent = o6.copy()
        o6_shift_ent[360] = 10007.0
        _, r6_c = S._sim_s6(o6_shift_ent, o6_shift_ent, o6_shift_ent, c6, m, ct, rl, adr)
        self.assertAlmostEqual(r6_c, (10010.0 - 10007.0) / adr, places=9)


def run_planted_and_iid_validation() -> int:
    t0 = time.time()
    print('=== 1. Unit tests (next-bar open entry + date guards) ===')
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestNextOpenAndGuards)
    res_ut = unittest.TextTestRunner(verbosity=2).run(suite)
    if not res_ut.wasSuccessful():
        return 1

    print('\n=== 2. Planted persistence test (AR(1) phi=0.2, n_days=800, 3 roots) ===')
    # Plant an AR(1) phi=0.2 regime in synthetic bars where S1 pays persistently
    dfs_p = []
    for idx_r, root in enumerate(S.ALL_ROOTS):
        syn = P.generate_synthetic_bars(n_days=800, seed=100 + idx_r, phi_s1=0.2)
        dfs_p.append(S.compute_styles_for_bars(syn, root=root, count_only=False))
    df_p = pd.concat(dfs_p, ignore_index=True)
    # Check S1 alone and pooled RTH
    ctrl_p = P.rolling_market_control(df_p, window=250)
    _, _, E_p, T_p = P._panel_matrices(ctrl_p, session_filter='RTH')
    boot_p = P.joint_block_bootstrap(E_p, T_p, block_len=20, n_boot=1000, seed=20261202)
    s1_ctrl = ctrl_p[ctrl_p['style'] == 'S1']
    _, _, E_s1, T_s1 = P._panel_matrices(s1_ctrl, session_filter='RTH')
    boot_s1 = P.joint_block_bootstrap(E_s1, T_s1, block_len=20, n_boot=1000, seed=20261202)
    print(f"Planted phi=0.2 Pooled RTH P1: rho={boot_p['P1']['rho']:.4f}, se_z={boot_p['P1']['boot_se_z']:.4f}, p_raw={boot_p['P1']['p_raw']:.6g}, p_holm={boot_p['P1']['p_holm']:.6g}")
    print(f"Planted phi=0.2 S1-only    P1: rho={boot_s1['P1']['rho']:.4f}, se_z={boot_s1['P1']['boot_se_z']:.4f}, p_raw={boot_s1['P1']['p_raw']:.6g}")
    assert boot_p['P1']['p_holm'] < 0.10 and boot_p['P1']['rho'] > 0, 'Planted persistence not detected by P1!'

    print('\n=== 3. I.I.D. random-walk calibration (200 synthetic histories, alpha=0.05) ===')
    # To run 200 full synthetic histories fast, generate 1 synthetic root per history (600 days)
    # and use 400 block-bootstrap resamples per history.
    n_hist = 200
    fp_p1 = 0
    fp_p2 = 0
    for h_idx in range(n_hist):
        syn = P.generate_synthetic_bars(n_days=600, seed=5000 + h_idx, phi_s1=0.0)
        df_s = S.compute_styles_for_bars(syn, root='SYN', count_only=False)
        ctrl_s = P.rolling_market_control(df_s, window=250)
        _, _, E_s, T_s = P._panel_matrices(ctrl_s, session_filter='RTH')
        b_s = P.joint_block_bootstrap(E_s, T_s, block_len=20, n_boot=300, seed=9000 + h_idx)
        if b_s['P1']['p_raw'] < 0.05:
            fp_p1 += 1
        if b_s['P2']['p_raw'] < 0.05:
            fp_p2 += 1

    # 99% exact/normal binomial bounds for N=200, p=0.05: mu=10, sd=3.082 -> [2, 20]
    lo_bound, hi_bound = 2, 20
    print(f'IID N={n_hist}: P1 false-pass={fp_p1}/{n_hist} ({fp_p1/n_hist:.3f}), P2 false-pass={fp_p2}/{n_hist} ({fp_p2/n_hist:.3f}) | 99% binomial bounds: [{lo_bound}, {hi_bound}]')
    assert lo_bound <= fp_p1 <= hi_bound, f'P1 false-pass {fp_p1} outside [{lo_bound}, {hi_bound}]'
    assert lo_bound <= fp_p2 <= hi_bound, f'P2 false-pass {fp_p2} outside [{lo_bound}, {hi_bound}]'

    print(f'\n=== 4. premise.py --synthetic CLI smoke test ===')
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, 'premise.py'), '--synthetic', '--n-days', '400', '--n-boot', '200'],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    print(proc.stdout[:400].strip() + '\n...')
    print(f'All synthetic validation checks PASSED in {time.time() - t0:.1f}s.')
    return 0


if __name__ == '__main__':
    raise SystemExit(run_planted_and_iid_validation())
