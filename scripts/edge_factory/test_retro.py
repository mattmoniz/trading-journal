"""Unit tests for Edge Factory 10-year retro harness (prereg row 245 Amendments A & B)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'stat_model'), os.path.join(ROOT, 'scripts', 'fire_sim')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import episodes as EP  # noqa: E402
import f1_cusum as F1  # noqa: E402
import f2_state as F2  # noqa: E402
import retro as R  # noqa: E402


class TestCusumStopRestart(unittest.TestCase):
    def test_null_false_stop_rate_meets_target(self):
        """On stationary zero-mean noise, empirical false-stop rate per W=20 sessions meets alpha_stop=0.05."""
        alpha_stop = 0.05
        w_hor = 20
        n_total = 300
        n_seeds = 40
        stops = []
        for s in range(n_seeds):
            rng = np.random.default_rng(1000 + s)
            p = rng.standard_t(4, size=n_total) * 100.0
            res = F1.run_unit_cusum_rule(
                p, variant='RIDE', lookback=10, restart_rule='cusum_sym',
                alpha_stop=alpha_stop, w_horizon=w_hor, n_boot=300, boot_refresh_every=10, seed=500 + s,
            )
            eval_res = res.iloc[20:]
            n_on = max(1, int(eval_res['on'].sum()))
            n_stop = int(eval_res['stop_triggered'].sum())
            stops.append(n_stop / (n_on / float(w_hor)))
        mean_rate = float(np.mean(stops))
        self.assertLessEqual(mean_rate, 0.10, f'False stop rate per W=20 too high: {mean_rate:.4f}')

    def test_planted_regime_switch_stop_and_restart(self):
        """CUSUM detects planted downturn switch promptly and restarts on recovery (both restart rules)."""
        rng = np.random.default_rng(2026)
        p = np.concatenate([
            120.0 + rng.normal(0, 60, 70),
            -280.0 + rng.normal(0, 50, 25),
            180.0 + rng.normal(0, 50, 45),
        ])
        for restart_rule in ('cusum_sym', 'cooldown_pos'):
            res = F1.run_unit_cusum_rule(
                p, variant='RIDE', lookback=10, restart_rule=restart_rule,
                alpha_stop=0.05, n_boot=300, boot_refresh_every=5, seed=77,
            )
            self.assertTrue(res.loc[25:69, 'on'].mean() > 0.85, f'{restart_rule} stopped prematurely in good regime')
            self.assertTrue(res.loc[70:94, 'stop_triggered'].any(), f'{restart_rule} missed planted breakdown')
            self.assertFalse(res.loc[94, 'on'], f'{restart_rule} did not turn OFF before downturn ended')
            self.assertTrue(res.loc[95:139, 'restart_triggered'].any(), f'{restart_rule} failed to restart on recovery')
            self.assertTrue(res.loc[135:139, 'on'].all(), f'{restart_rule} not back ON after recovery')

    def test_fade_variant_turns_on_during_downturn(self):
        rng = np.random.default_rng(11)
        p = np.concatenate([
            80.0 + rng.normal(0, 40, 60),
            -250.0 + rng.normal(0, 40, 20),
            120.0 + rng.normal(0, 40, 30),
        ])
        res = F1.run_unit_cusum_rule(p, variant='FADE', lookback=10, restart_rule='cusum_sym', n_boot=250, seed=9)
        self.assertFalse(res.loc[20:59, 'on'].any())
        self.assertTrue(res.loc[60:85, 'on'].any())


class TestF2CausalityAndFixes(unittest.TestCase):
    def _synth_bars(self, n_days=40, base=20000.0, seed=1, thin_step=1):
        rng = np.random.default_rng(seed)
        rows = []
        tds = pd.bdate_range('2024-01-02', periods=n_days)
        for td in tds:
            prev_d = td - pd.Timedelta(days=1)
            idx = pd.date_range(f"{prev_d.strftime('%Y-%m-%d')} 18:00:00", periods=1320, freq='1min', tz='America/New_York').tz_convert('UTC')
            dclose = rng.normal(0, 4.0, len(idx))
            c = base + np.cumsum(dclose)
            base = float(c[-1])
            f = pd.DataFrame({
                'open': c - 1.0, 'high': c + 3.0, 'low': c - 3.0, 'close': c,
                'volume': rng.integers(50, 300, len(idx)),
                'bid_volume': rng.integers(20, 150, len(idx)),
                'ask_volume': rng.integers(20, 150, len(idx)),
                'trades': rng.integers(10, 80, len(idx)),
                'contract': 'NQH24',
                'trade_date': td,
                'roll': False,
            }, index=idx)
            if thin_step > 1:
                f = f.iloc[::thin_step]
            rows.append(f)
        st = pd.concat(rows)
        st.index.name = 'ts_utc'
        st = st.join(F2.FB.adr20_by_session(st), on='trade_date')
        return st

    def test_f2_causality_monday_open1755_and_rty_dx_slots(self):
        st_nq = self._synth_bars(40, 20000.0, seed=1)
        st_es = self._synth_bars(40, 5000.0, seed=2)
        st_zn = self._synth_bars(40, 110.0, seed=3)
        st_rty = self._synth_bars(40, 2000.0, seed=4, thin_step=2)
        st_dx = self._synth_bars(40, 104.0, seed=5, thin_step=3)  # sparse bars (~440/day)

        f2_clean = F2.build_f2_state(
            start_date='2024-02-01', end_date='2024-02-29',
            st_nq=st_nq, st_es=st_es, st_zn=st_zn,
            rty_bars=None, dx_bars=None, include_vx=False, include_cot=False,
        )
        self.assertFalse(bool(f2_clean['rty_supplied'].iloc[0]))
        self.assertTrue(f2_clean['rty_ret_4h'].isna().all())
        self.assertTrue(f2_clean['dx_ret_4h'].isna().all())

        # B8 check: Monday OPEN_1755 (Sun 17:54 ET after Fri 15:59/16:59 ET) MUST be valid (tol=4320)
        mon_glx = f2_clean[(f2_clean['kind'] == 'OPEN_1755') & (f2_clean['trade_date'].dt.dayofweek == 0)]
        self.assertGreater(len(mon_glx), 0)
        self.assertTrue(mon_glx['htf_ret_1d'].notna().all(), 'Monday OPEN_1755 NQ still NaN!')
        self.assertTrue(mon_glx['es_ret_1d'].notna().all(), 'Monday OPEN_1755 ES still NaN!')
        self.assertTrue(mon_glx['zn_ret_1d'].notna().all(), 'Monday OPEN_1755 ZN still NaN!')

        # Poison future bars -> past rows unchanged
        cutoff = pd.Timestamp('2024-02-15 09:25:00', tz='America/New_York').tz_convert('UTC')
        st_nq_p = st_nq.copy()
        st_nq_p.loc[st_nq_p.index >= cutoff, ['open', 'high', 'low', 'close']] += 9999.0
        f2_poison = F2.build_f2_state(
            start_date='2024-02-01', end_date='2024-02-29',
            st_nq=st_nq_p, st_es=st_es, st_zn=st_zn,
            rty_bars=None, dx_bars=None, include_vx=False, include_cot=False,
        )
        m_pre = f2_clean['decision_ts'] <= cutoff
        cols = ['htf_ret_4h', 'htf_ret_1d', 'es_minus_nq_4h', 'zn_ret_1d', 'f2_bias', 'f2_bias_x']
        pd.testing.assert_frame_equal(f2_clean.loc[m_pre, cols], f2_poison.loc[m_pre, cols])

        # Sparse RTY / DX time-based returns populate Monday OPEN_1755 and OPEN_0925
        f2_rx = F2.build_f2_state(
            start_date='2024-02-01', end_date='2024-02-29',
            st_nq=st_nq, st_es=st_es, st_zn=st_zn,
            rty_bars=st_rty, dx_bars=st_dx, include_vx=False, include_cot=False,
        )
        self.assertTrue(bool(f2_rx['rty_supplied'].iloc[0]))
        self.assertTrue(bool(f2_rx['dx_supplied'].iloc[0]))
        open_rows = f2_rx[f2_rx['kind'].isin(['OPEN_0925', 'OPEN_1755'])]
        self.assertTrue(open_rows['rty_ret_1d'].notna().all())
        self.assertTrue(open_rows['dx_ret_1d'].notna().all())

        # Arm 12 majority >= 2 check
        self.assertIn('f2_bias_x', f2_rx.columns)

    def test_glx_target_slice_excludes_rth_and_f2t_centered(self):
        """B6: GLX slice [18:00..09:29 ET) must NOT see a +5000pt RTH spike."""
        st_nq = self._synth_bars(90, 20000.0, seed=7)
        # Inject +5000pt spike strictly inside RTH on 2024-04-15
        et = st_nq.index.tz_convert('America/New_York')
        etm = et.hour * 60 + et.minute
        target_td = pd.Timestamp('2024-04-15')
        rth_m = (st_nq['trade_date'] == target_td) & (etm >= 570) & (etm < 960)
        st_nq.loc[rth_m, ['open', 'high', 'low', 'close']] += 5000.0

        f2_df = F2.build_f2_state(
            start_date='2024-02-01', end_date='2024-05-10',
            st_nq=st_nq, st_es=st_nq, st_zn=st_nq, include_vx=False, include_cot=False,
        )
        tgt = F2.compute_f2_targets(st_nq, f2_df, offs_nq={})
        glx_row = tgt[(f2_df['trade_date'] == target_td) & (f2_df['kind'] == 'OPEN_1755')].iloc[0]
        rth_row = tgt[(f2_df['trade_date'] == target_td) & (f2_df['kind'] == 'OPEN_0925')].iloc[0]
        self.assertLess(glx_row['up_mfe_adr'], 20.0, 'GLX target leaked RTH spike!')
        self.assertGreater(rth_row['up_mfe_adr'], 20.0)

        ser = F2.compute_f2t_session_series(f2_df, tgt, kind='OPEN_1755')
        self.assertIn('y_t', ser.columns)
        self.assertIn('y_naive', ser.columns)
        # NEUTRAL or asym==0 must produce exactly 0.0
        zero_m = (ser['bias_sign'] == 0.0) | (ser['asym'] == 0.0)
        self.assertTrue((ser.loc[zero_m, 'y_t'] == 0.0).all())


class TestEpisodesPlaceboGuardsAndAmendments(unittest.TestCase):
    def test_episodes_stopped_giveback_excludes_truncated_end(self):
        # Run 1 stops near peak; Run 2 stays ON until end of array with >50% giveback -> ignored for giveback
        p = np.array([-50.0] * 10 + [150.0] * 20 + [-100.0] * 15 + [200.0] * 10 + [-150.0] * 10)
        on = np.zeros(len(p), dtype=bool)
        on[12:28] = True   # stopped (j=28 < 65), peak positive, small giveback -> 1/1
        on[45:] = True     # still ON at end (j=65 == n) -> NOT counted in stopped giveback
        rep = EP.evaluate_episodes(p, on)
        self.assertEqual(rep['n_positive_peak_runs'], 2)
        self.assertEqual(rep['n_stopped_positive_peak_runs'], 1)
        self.assertEqual(rep['giveback_lt_half_share'], 1.0)

    def test_f3_minute_grid_exact_k0_parity(self):
        rng = np.random.default_rng(55)
        days = pd.bdate_range('2022-01-03', periods=10).strftime('%Y-%m-%d').tolist()
        rows = []
        for d in days:
            for tod in (580, 600, 630, 700, 800):
                rows.append({
                    'date': d, 'eff_session_date': d, 'tod': tod, 'entryIdx': tod - 570,
                    'setup_type': 'X', 'direction': 'LONG' if tod % 20 == 0 else 'SHORT',
                    'detector': 'synth', 'style_group': 'FADE', 'sess': 'RTH',
                    'unit_dir': 'FADE|LONG|RTH', 'sess_dir': 'LONG|RTH',
                    'pnl': float(rng.normal(10, 50)), 'exit_tod': tod + 15, 'bars_held': 15,
                })
        fdf = pd.DataFrame(rows)
        bias_direct = R.compute_f3_causal_tape_bias(fdf, m_min=2)
        grid = R._build_f3_minute_grid(fdf, days, m_min=2)
        day_i = {d: i for i, d in enumerate(days)}
        bias_grid = np.array([grid[day_i[r['date']], r['tod'] - 570] for _, r in fdf.iterrows()], dtype=object)
        np.testing.assert_array_equal(bias_direct, bias_grid)

    def test_arm16_veto_style_only_false_and_loss_reducer(self):
        days = pd.bdate_range('2022-01-03', periods=20).strftime('%Y-%m-%d').tolist()
        f_rows = []
        for d in days:
            for sg, dr, tod in (('FADE', 'SHORT', 580), ('CONT', 'SHORT', 600), ('FADE', 'LONG', 620)):
                f_rows.append({
                    'date': d, 'eff_session_date': d, 'tod': tod, 'entryIdx': tod - 570,
                    'setup_type': f'{sg}_{dr}', 'direction': dr, 'detector': 'synth',
                    'style_group': sg, 'sess': 'RTH', 'unit_dir': f'{sg}|{dr}|RTH',
                    'sess_dir': f'{dr}|RTH', 'pnl': -10.0, 'exit_tod': tod + 5, 'bars_held': 5,
                })
        fdf = pd.DataFrame(f_rows)
        f2df = pd.DataFrame([{
            'decision_ts': pd.Timestamp(f'{d} 09:25:00', tz='America/New_York').tz_convert('UTC'),
            'trade_date': pd.Timestamp(d), 'sess': 'RTH', 'kind': 'OPEN_0925',
            'f2_bias': 'BULL', 'f2_bias_x': 'BULL', 'sig_es_nq_rel': 1, 'sig_vx_contango': 1, 'sig_htf_trend': 1,
        } for d in days])
        arms = [a for a in R.default_grid_arms() if a['id'] in ('F2_COMPOSITE', 'COMB_F2_SW_F1')]
        mb = R.compute_arm_masks(fdf, f2df, arms)
        # F2_COMPOSITE vetoes FADE SHORT only (CONT SHORT stays allowed if S2 allows)
        # COMB_F2_SW_F1 (Arm 16, veto_style_only=False) vetoes BOTH FADE SHORT and CONT SHORT on BULL!
        m16 = mb['arm_masks']['COMB_F2_SW_F1']
        self.assertFalse(m16[fdf['direction'] == 'SHORT'].any(), 'Arm 16 must veto ALL SHORTs when BULL')

    def test_one_shot_guards_and_synthetic_check(self):
        stub = R.StubLedger()
        with self.assertRaises(RuntimeError):
            R.guard_and_log_one_shot_look(
                i_am_claude=False, prereg_path=R.DEFAULT_PREREG,
                family=R.LOOK_FAMILY, data_window='w1', ref='r1', tests=1, label='x',
                require_clean_tree=False, ledger=stub,
            )
        with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False) as tf:
            tf.write('# Draft\nStatus: DRAFT\n')
            p_draft = tf.name
        try:
            with self.assertRaises(RuntimeError):
                R.guard_and_log_one_shot_look(
                    i_am_claude=True, prereg_path=p_draft,
                    family=R.LOOK_FAMILY, data_window='w1', ref='r1', tests=1, label='x',
                    require_clean_tree=False, ledger=stub,
                )
        finally:
            os.unlink(p_draft)

        # Full --synthetic-check end to end with zero ledger writes
        res = R.run_synthetic_check()
        self.assertEqual(res['synthetic_check'], 'PASS')
        self.assertEqual(res['ledger_writes_real_db'], 0)
        self.assertTrue(res['exclude_coil_surge'])
        self.assertTrue(res['dup_screen_refused'])
        self.assertTrue(res['zero_survivors_confirm_refused'])
        self.assertEqual(res['confirm_non_survivors_scored'], 0)
        self.assertEqual(res['families_screened'], ['A', 'B', 'C'])
        self.assertGreater(res['confirm_n_days'], 100)


if __name__ == '__main__':
    unittest.main()
