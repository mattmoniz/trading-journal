"""Unit & integration tests for Model R Forecast-Volatility Sizing (J41).

Covers all required tests in docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md §8.2:
  1. Unit conversion & floor invariant (H1, IV Ridge, Globex fallback)
  2. Causality (cv-118): poisoned future live JSONL, future IV history, future 1-min bars
  3. Sealed-window (2025-05-17..2026-06-14) & blind SIM_FORWARD_TEST guards
  4. Same-fires & paired EvaluationAccount MC identity when forecasts <= sigma_ewma
  5. Counts-only forward leak test (zero forbidden outcome keys)
"""
import json
import math
import os
import sys
import tempfile
import unittest
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import model_r_forecast_sizing as MRFS
import model_r_shadow as MRS
import leaderboard as LB


class TestModelRForecastSizing(unittest.TestCase):
    def test_unit_conversion_and_floor_invariant(self):
        fc, px = 340.0, 25000.0
        expected_h1 = (fc / px) / (1.4333 * math.sqrt(60.0))
        self.assertAlmostEqual(MRFS.compute_sigma_h1(fc, px), expected_h1, places=15)

        y_hat = 0.25
        expected_iv = (math.exp(y_hat) / 100.0) / (1.7800 * math.sqrt(390.0))
        self.assertAlmostEqual(MRFS.compute_sigma_iv(y_hat), expected_iv, places=15)

        garch_scale = 0.92
        expected_g = garch_scale / (MRFS.KAPPA_G * math.sqrt(1380.0))
        self.assertAlmostEqual(MRFS.compute_sigma_garch(garch_scale), expected_g, places=15)
        self.assertEqual(MRFS.N_TESTS_HOLM, 3)
        self.assertEqual(MRFS.ARMS, ('BASELINE_EWMA', 'H1_MAX', 'IV_RIDGE_MAX', 'GARCH_MAX'))

        sigma_ewma = 0.0010
        self.assertEqual(MRFS.apply_safety_floor(sigma_ewma, 0.0005), sigma_ewma)
        self.assertEqual(MRFS.apply_safety_floor(sigma_ewma, 0.0015), 0.0015)
        self.assertGreaterEqual(MRFS.apply_safety_floor(sigma_ewma, 0.0005), sigma_ewma)
        self.assertGreaterEqual(MRFS.apply_safety_floor(sigma_ewma, 0.0015), sigma_ewma)

        # Globex fires always keep sigma_ewma (lookup_h1_forecast_at_fire returns None)
        live_map = {56100: (500.0, 25000.0)}
        self.assertIsNone(MRFS.lookup_h1_forecast_at_fire(56100, session_is_rth=False, session_excluded=False, live_map=live_map))
        self.assertIsNotNone(MRFS.lookup_h1_forecast_at_fire(56100, session_is_rth=True, session_excluded=False, live_map=live_map))

    def test_causality_poisoned_future_inputs(self):
        # 1. Poisoned live JSONL with dec_sec > m_fire (m_fire + 60)
        with tempfile.TemporaryDirectory() as tmp:
            jp = os.path.join(tmp, '2026-11-20.jsonl')
            clean_rec = {'date': '2026-11-20', 'dec_sec': 56100.0, 'forecast_range_pts': 300.0, 'price': 25000.0}
            poison_rec = {'date': '2026-11-20', 'dec_sec': 56160.0, 'forecast_range_pts': 99999.0, 'price': 25000.0}
            with open(jp, 'w', encoding='utf-8') as f:
                f.write(json.dumps(clean_rec) + '\n')
                f.write(json.dumps(poison_rec) + '\n')

            m_clean = MRFS.load_head1_live_forecasts_with_price(jp, expected_date='2026-11-20', max_dec_sec=56100.0)
            self.assertIn(56100, m_clean)
            self.assertNotIn(56160, m_clean)
            s_h1 = MRFS.lookup_h1_forecast_at_fire(56100, True, False, m_clean)
            self.assertAlmostEqual(s_h1, MRFS.compute_sigma_h1(300.0, 25000.0), places=15)

        # 2. Poisoned iv_daily_history with trade_date >= session_date
        dates = pd.date_range('2026-07-01', '2026-08-10', freq='B').strftime('%Y-%m-%d').tolist()
        nq_rows = []
        es_rows = []
        iv_rows = []
        es_cal_rows = []
        for idx, d in enumerate(dates):
            es_cal_rows.append({'sd': d, 'contract': 'ESU6'})
            for mod in (500, 569, 570, 600, 959):
                ts = f'{d} {mod // 60:02d}:{mod % 60:02d}:00'
                px = 20000.0 + idx * 10.0 + (mod - 500) * 0.1
                nq_rows.append({'ts': ts, 'open': px, 'high': px + 2.0, 'low': px - 2.0, 'close': px, 'vol': 100.0})
                es_rows.append({'es_sd': d, 'contract': 'ESU6', 'ts': ts, 'open': px / 4, 'high': px / 4 + 1, 'low': px / 4 - 1, 'close': px / 4, 'vol': 50.0})
            for sym, val in (('VXN', 20.0), ('VIX', 15.0), ('VIX1D', 14.0), ('VIX9D', 14.5), ('VVIX', 90.0)):
                iv_rows.append({'symbol': sym, 'trade_date': d, 'close': val + (idx % 3) * 0.2})

        nq_df = pd.DataFrame(nq_rows)
        es_df = pd.DataFrame(es_rows)
        es_cal_df = pd.DataFrame(es_cal_rows)
        iv_df = pd.DataFrame(iv_rows)
        target_sd = dates[-1]

        f_clean = MRFS.compute_iv_ridge_features_from_frames(nq_df, es_df, es_cal_df, iv_df, set(), target_dates=[target_sd])
        iv_poison = iv_df.copy()
        iv_poison.loc[iv_poison['trade_date'] == target_sd, 'close'] = 9999.0
        f_poison = MRFS.compute_iv_ridge_features_from_frames(nq_df, es_df, es_cal_df, iv_poison, set(), target_dates=[target_sd])
        pd.testing.assert_frame_equal(f_clean, f_poison)

        # 3. Poisoned future NQ_minutes bar >= m_fire leaves EWMA sigma, VaR_hold, K_shadow bit-identical
        prior_bars = [
            {'date': '2026-08-07', 'sec': 54000 + i * 60, 'o': 20000.0, 'h': 20005.0, 'l': 19995.0, 'c': 20000.0 + (i % 2) * 2.0, 'v': 100.0, 'code': 'NQ'}
            for i in range(40)
        ]
        cur_bars = [
            {'date': '2026-08-10', 'sec': 55800 + i * 60, 'o': 20000.0, 'h': 20005.0, 'l': 19995.0, 'c': 20000.0 + (i % 2) * 2.0, 'v': 100.0, 'code': 'NQ'}
            for i in range(20)
        ]
        mn_clean = pd.DataFrame(prior_bars + cur_bars)
        mn_poison = mn_clean.copy()
        mn_poison.loc[(mn_poison['date'] == '2026-08-10') & (mn_poison['sec'] >= 56100), 'c'] = 35000.0
        lut_c = MRS.build_ewma_sigma_lut(mn_clean, 30)
        lut_p = MRS.build_ewma_sigma_lut(mn_poison, 30)

        row_stub = pd.Series({'session_date': '2026-08-10', 'fired_at': '2026-08-10 09:35:05-04:00', 'sigma_at_fire': None})
        s_c = MRS.lookup_sigma_at_fire(row_stub, lut_c, 30)
        s_p = MRS.lookup_sigma_at_fire(row_stub, lut_p, 30)
        self.assertEqual(s_c, s_p)

        train_df = pd.DataFrame({
            'family': ['FAM'] * 25,
            'kind': ['LEVEL'] * 25,
            'filled_R': [True] * 25,
            'mae_pts_R': [5.0 + i * 0.2 for i in range(25)],
            'sigma_at_fire': [0.001] * 25,
            'exit_slip_dollars': [1.0] * 25,
        })
        vh_c, _ = MRS.fit_var_hold(train_df, 'FAM', 'LEVEL', s_c, min_var_samples=20)
        vh_p, _ = MRS.fit_var_hold(train_df, 'FAM', 'LEVEL', s_p, min_var_samples=20)
        self.assertEqual(vh_c, vh_p)
        sz_c = MRS.size_fire(2000.0, 0.0, False, vh_c, 30.0, 120.0, c_max=0.10, k_cap=10, kelly_frac=0.25)
        sz_p = MRS.size_fire(2000.0, 0.0, False, vh_p, 30.0, 120.0, c_max=0.10, k_cap=10, kelly_frac=0.25)
        self.assertEqual(sz_c['K_shadow'], sz_p['K_shadow'])

    def test_sealed_window_and_blind_stream_guards(self):
        with self.assertRaises(RuntimeError):
            MRFS.assert_no_sealed(['2025-05-16', '2025-05-17'], 'test_sealed')
        with self.assertRaises(RuntimeError):
            MRFS.assert_no_sealed(['2026-06-14'], 'test_sealed_end')
        MRFS.assert_no_sealed(['2025-05-16', '2026-06-15'], 'test_ok')

        # Verify blind SIM_FORWARD_TEST masking in leaderboard.load_clean_sim_data
        sim_path = os.path.join(MRFS.DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
        fires_path = os.path.join(MRFS.DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet')
        if os.path.exists(sim_path) and os.path.exists(fires_path):
            loaded = LB.load_clean_sim_data(sim_path, fires_path=fires_path)
            self.assertGreater(len(loaded['blind_df']), 0)
            masked_set = set(loaded['blind_df']['id'].astype(int))
            sim_ids = set(loaded['simulable_df']['id'].astype(int))
            self.assertTrue(sim_ids.isdisjoint(masked_set))

    def test_same_fires_paired_mc_identity_when_forecasts_below_ewma(self):
        # Construct 6 synthetic days where sigma_h1 <= sigma_ewma and sigma_iv <= sigma_ewma
        records_by_day = {}
        for d_idx in range(6):
            d = f'2026-09-0{d_idx + 1}'
            fires = []
            for f_idx in range(4):
                sigma_ewma = 0.0020
                sigma_h1 = 0.0010    # strictly <= sigma_ewma
                sigma_iv = 0.0012    # strictly <= sigma_ewma
                sigma_garch = 0.0011  # strictly <= sigma_ewma
                seff = {
                    'BASELINE_EWMA': MRFS.apply_safety_floor(sigma_ewma, None),
                    'H1_MAX': MRFS.apply_safety_floor(sigma_ewma, sigma_h1),
                    'IV_RIDGE_MAX': MRFS.apply_safety_floor(sigma_ewma, sigma_iv),
                    'GARCH_MAX': MRFS.apply_safety_floor(sigma_ewma, sigma_garch),
                }
                vh = {a: 120.0 * (seff[a] / sigma_ewma) for a in MRFS.ARMS}
                pnl = -350.0 if (d_idx % 2 == 1 and f_idx == 1) else 180.0
                fires.append({
                    'id': d_idx * 10 + f_idx,
                    'session_date': d,
                    'rth': (f_idx % 2 == 0),
                    't_dec': 56100.0 + f_idx * 300.0,
                    'sigma_ewma': sigma_ewma,
                    'sigma_h1': sigma_h1,
                    'sigma_iv': sigma_iv,
                    'sigma_garch': sigma_garch,
                    'sigma_eff': seff,
                    'var_hold': vh,
                    'shrunk_mean': 40.0,
                    'trade_sd': 150.0,
                    'filled': True,
                    't_entry': 56105.0 + f_idx * 300.0,
                    't_exit': 56250.0 + f_idx * 300.0,
                    'dollars_1ct': pnl,
                    'mtm_path': [(56160.0 + f_idx * 300.0, pnl * 0.5)],
                })
            records_by_day[d] = {'kill_buf_1ct': 50.0, 'fires': fires}

        mc = MRFS.evaluate_paired_day_block_mc(
            records_by_day, k_cap=10, b_outer=20, m_inner=20, horizon_days=30, b_full=50, seed=12345,
        )
        base = mc['day_block']['BASELINE_EWMA']
        for arm in MRFS.CANDIDATE_ARMS:
            self.assertEqual(mc['day_block'][arm]['p_breach'], base['p_breach'])
            self.assertEqual(mc['day_block'][arm]['p_pass'], base['p_pass'])
            self.assertEqual(mc['day_block'][arm]['mean_kills'], base['mean_kills'])
            self.assertEqual(mc['day_block'][arm]['mean_k_taken'], base['mean_k_taken'])
            self.assertEqual(mc['paired_vs_baseline'][arm]['delta_p_breach'], 0.0)
            self.assertEqual(mc['paired_vs_baseline'][arm]['delta_p_pass'], 0.0)

    def test_garch_causal_lookup_poisoned_same_day_and_globex_next_session(self):
        # Clean prior close on 2026-09-01; poisoned same-day row on 2026-09-02
        garch_clean = {'2026-09-01': 0.85}
        garch_poison = {'2026-09-01': 0.85, '2026-09-02': 9999.0, '2026-09-03': 8888.0}

        # Globex fire after 18:00 ET on 2026-09-01 belongs to session 2026-09-02
        sd_glx_eve = MRFS.effective_session_date('2026-09-01 19:15:00')
        sd_glx_morn = MRFS.effective_session_date('2026-09-02 08:30:00')
        sd_rth = MRFS.effective_session_date('2026-09-02 10:00:00')
        self.assertEqual(sd_glx_eve, '2026-09-02')
        self.assertEqual(sd_glx_morn, '2026-09-02')
        self.assertEqual(sd_rth, '2026-09-02')

        s_clean = MRFS.lookup_garch_forecast_for_session(sd_glx_eve, garch_clean)
        s_poison = MRFS.lookup_garch_forecast_for_session(sd_glx_eve, garch_poison)
        self.assertAlmostEqual(s_clean, MRFS.compute_sigma_garch(0.85), places=15)
        self.assertEqual(s_clean, s_poison)

        # Missing row before earliest GARCH date falls back to None -> sigma_ewma
        self.assertIsNone(MRFS.lookup_garch_forecast_for_session('2026-09-01', garch_clean))
        self.assertEqual(MRFS.apply_safety_floor(0.0015, None), 0.0015)

    def test_kappa_g_uses_no_data_after_2025_05_16(self):
        garch_base = {
            '2023-08-02': 0.80,
            '2023-08-03': 0.90,
            '2025-05-15': 1.00,
        }
        ewma_base = {
            '2023-08-03': (np.array([0, 60]), np.array([0.0005, 0.0005])),
            '2025-05-16': (np.array([0, 60]), np.array([0.0006, 0.0006])),
        }
        k_clean = MRFS.compute_kappa_g_from_inputs(garch_base, ewma_base, '2023-08-03', '2025-05-16')

        garch_extra = dict(garch_base, **{'2026-07-10': 99999.0, '2026-11-20': 99999.0})
        ewma_extra = dict(ewma_base, **{'2026-07-11': (np.array([0, 60]), np.array([0.0001, 0.0001]))})
        k_extra = MRFS.compute_kappa_g_from_inputs(garch_extra, ewma_extra, '2023-08-03', '2025-05-16')
        self.assertEqual(k_clean, k_extra)

        with self.assertRaises(RuntimeError):
            MRFS.compute_kappa_g_from_inputs(garch_base, ewma_base, '2023-08-03', '2025-05-17')

    def test_counts_only_forward_leak_guard(self):
        payload = MRFS.build_counts_only_payload({}, '2026-11-24', watermark=None)
        for arm in MRFS.ARMS:
            self.assertIn(arm, payload['arms'])
        serialized = json.dumps(payload).lower()
        for key in MRFS.FORBIDDEN_COUNT_KEYS:
            self.assertNotIn(key, serialized, f'Forbidden outcome key {key} leaked into counts JSON')


if __name__ == '__main__':
    unittest.main(verbosity=2)
