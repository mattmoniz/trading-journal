"""Unit tests for env_allclear.py: strict causality, lookahead poison, E1/E2/E4 state machines."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import adaptive_switch as AS  # noqa: E402
import env_allclear as EA  # noqa: E402


def _make_unit_df(specs, sess='RTH'):
    rows = []
    for idx, (d, hm_f, hm_e, y, ep, udir) in enumerate(specs):
        rows.append({
            'id': idx + 1,
            'eff_session_date': d,
            'session_date': d,
            'sess': sess,
            'unit_dir': udir,
            'style_group': 'FADE',
            'fired_ts': pd.Timestamp(f'{d} {hm_f}:00'),
            'exit_abs': pd.Timestamp(f'{d} {hm_e}:00'),
            'y': float(y),
            'env_pct': float(ep),
        })
    return pd.DataFrame(rows)


def _benched_then_recovering_specs(recover_days=7, rec_pnl=50.0, ep_list=None):
    """Build synthetic unit: 6 prior small losses -> 3 big consecutive losses (benched) -> recover_days wins."""
    specs = []
    base_days = ['2026-07-20', '2026-07-21', '2026-07-22', '2026-07-23', '2026-07-24', '2026-07-27']
    for d in base_days:
        specs.append((d, '10:00', '10:05', 30.0, 0.5, 'U|LONG|RTH'))
        specs.append((d, '11:00', '11:05', -40.0, 0.5, 'U|LONG|RTH'))
    # 3 consecutive losing days > median prior loss -> bench on 2026-07-31
    for d in ['2026-07-28', '2026-07-29', '2026-07-30']:
        specs.append((d, '10:00', '10:05', -50.0, 0.5, 'U|LONG|RTH'))
        specs.append((d, '11:00', '11:05', -50.0, 0.5, 'U|LONG|RTH'))
    rec_dates = pd.bdate_range('2026-07-31', periods=recover_days + 4).strftime('%Y-%m-%d').tolist()
    for i in range(recover_days):
        ep = ep_list[i] if ep_list is not None else 0.5
        specs.append((rec_dates[i], '10:00', '10:05', rec_pnl + i, ep, 'U|LONG|RTH'))
        specs.append((rec_dates[i], '11:00', '11:05', rec_pnl + i, ep, 'U|LONG|RTH'))
    return specs, rec_dates


class TestEnvAllClear(unittest.TestCase):
    def test_causal_env_scorer_lookahead_poison(self):
        # Poisoning future trades & features must not alter earlier session scores
        rng = np.random.default_rng(7)
        dates = pd.bdate_range('2026-07-09', periods=25).strftime('%Y-%m-%d').tolist()
        rows = []
        env_rows = []
        fid = 1
        for d_i, d in enumerate(dates):
            for hm_f, hm_e in (('09:40', '09:50'), ('11:10', '11:20')):
                y_val = 60.0 if (d_i % 2 == 0) else -40.0
                rows.append({
                    'id': fid,
                    'eff_session_date': d,
                    'sess': 'RTH',
                    'unit_dir': 'U|LONG|RTH',
                    'style_group': 'FADE',
                    'fired_ts': pd.Timestamp(f'{d} {hm_f}:00'),
                    'exit_abs': pd.Timestamp(f'{d} {hm_e}:00'),
                    'y': y_val,
                })
                ev = {c: float(rng.normal()) for c in EA.ENV_FEAT_COLS}
                ev['id'] = fid
                ev['tod_bucket'] = 570 if hm_f == '09:40' else 660
                env_rows.append(ev)
                fid += 1
        df1 = pd.DataFrame(rows)
        env1 = pd.DataFrame(env_rows)

        df2 = df1.copy()
        env2 = env1.copy()
        # Poison last 5 sessions
        df2.loc[df2.index >= 40, 'y'] = -99999.0
        env2.loc[env2.index >= 40, 'rv_15m_sigma'] = 4.0

        s1 = EA.compute_causal_env_scores(df1, env1)
        s2 = EA.compute_causal_env_scores(df2, env2)
        np.testing.assert_allclose(s1['env_score'].iloc[:40], s2['env_score'].iloc[:40], atol=1e-12)
        np.testing.assert_allclose(s1['env_pct'].iloc[:40], s2['env_pct'].iloc[:40], atol=1e-12)

    def test_e1_waits_for_allclear_after_earned(self):
        specs, rec_dates = _benched_then_recovering_specs(recover_days=7, rec_pnl=50.0, ep_list=[0.5] * 7)
        # Day after 7 winning recovery days: EARNED is True, but fire 1 has env_pct=0.20 (NOT clear), fire 2 has 0.80 (ALL-CLEAR)
        d_test = rec_dates[7]
        specs.append((d_test, '10:00', '10:05', 40.0, 0.20, 'U|LONG|RTH'))
        specs.append((d_test, '11:00', '11:05', 40.0, 0.80, 'U|LONG|RTH'))
        df = _make_unit_df(specs)
        all_days = sorted(df['eff_session_date'].unique())
        m_e0 = AS.run_s2_day_switch(df, all_days, k_scale=0.75, cap_at_s1=False)
        m_e1 = EA.simulate_e1_dataset(df, all_days, {}, {'k_scale': 0.75, 'cap_at_s1': False}, q_clear=0.67)
        self.assertTrue(bool(m_e0[-2]))   # E0 takes fire 1 on d_test
        self.assertFalse(bool(m_e1[-2]))  # E1 skips fire 1 (env_pct=0.20 < 0.67)
        self.assertTrue(bool(m_e1[-1]))   # E1 flips ON at fire 2 (env_pct=0.80 >= 0.67)

    def test_e2_modulates_earned_faster_good_slower_bad(self):
        # After 5 winning recovery days (< W_up=7): E0 is still BENCHED, but E2 with good env (0.80) unbenches faster (delta_w=2 -> W_up=5)
        specs, rec_dates = _benched_then_recovering_specs(recover_days=5, rec_pnl=50.0, ep_list=[0.5] * 5)
        d_fast = rec_dates[5]
        specs.append((d_fast, '10:00', '10:05', 40.0, 0.85, 'U|LONG|RTH'))
        df = _make_unit_df(specs)
        all_days = sorted(df['eff_session_date'].unique())
        m_e0 = AS.run_s2_day_switch(df, all_days, k_scale=0.75, cap_at_s1=False)
        m_e2 = EA.simulate_e2_dataset(df, all_days, {}, {'k_scale': 0.75, 'cap_at_s1': False}, q_clear=0.67, delta_w=2)
        self.assertFalse(bool(m_e0[-1]))  # E0 requires 7 days
        self.assertTrue(bool(m_e2[-1]))   # E2 forgives at 5 days in good env

    def test_e4_probation_survive_and_fail_streak(self):
        # Case A: Survives probation after 2 good-env winning trades (k_prob=2), then takes bad-env trade too
        specs, rec_dates = _benched_then_recovering_specs(recover_days=7, rec_pnl=50.0, ep_list=[0.5] * 7)
        d1, d2 = rec_dates[7], rec_dates[8]
        specs.extend([
            (d1, '10:00', '10:05', 40.0, 0.20, 'U|LONG|RTH'),  # skipped in probation (0.20 < 0.67)
            (d1, '11:00', '11:05', 40.0, 0.80, 'U|LONG|RTH'),  # taken in probation (#1 closed win)
            (d1, '13:00', '13:05', 40.0, 0.80, 'U|LONG|RTH'),  # taken in probation (#2 closed win)
            (d2, '10:00', '10:05', 40.0, 0.20, 'U|LONG|RTH'),  # now full ON -> taken despite 0.20!
        ])
        df = _make_unit_df(specs)
        all_days = sorted(df['eff_session_date'].unique())
        m_a, eps_a = EA.simulate_e4_dataset(df, all_days, {}, {'k_scale': 0.75, 'cap_at_s1': False}, k_prob=2, q_prob=0.67)
        self.assertFalse(bool(m_a[-4]))
        self.assertTrue(bool(m_a[-3]))
        self.assertTrue(bool(m_a[-2]))
        self.assertTrue(bool(m_a[-1]))
        self.assertEqual(eps_a[0]['outcome'], 'SURVIVED')

        # Case B: Two consecutive probation losses send unit back to BENCHED
        specs_b, rec_dates_b = _benched_then_recovering_specs(recover_days=7, rec_pnl=50.0, ep_list=[0.5] * 7)
        db1 = rec_dates_b[7]
        specs_b.extend([
            (db1, '10:00', '10:05', -30.0, 0.80, 'U|LONG|RTH'),  # prob loss #1
            (db1, '11:00', '11:05', -30.0, 0.80, 'U|LONG|RTH'),  # prob loss #2 -> streak=2
            (db1, '13:00', '13:05', 50.0, 0.90, 'U|LONG|RTH'),   # must be skipped (back to BENCHED!)
        ])
        df_b = _make_unit_df(specs_b)
        m_b, eps_b = EA.simulate_e4_dataset(df_b, sorted(df_b['eff_session_date'].unique()), {}, {'k_scale': 0.75, 'cap_at_s1': False}, k_prob=2, q_prob=0.67)
        self.assertTrue(bool(m_b[-3]))
        self.assertTrue(bool(m_b[-2]))
        self.assertFalse(bool(m_b[-1]))
        self.assertEqual(eps_b[0]['outcome'], 'FAILED_STREAK')


if __name__ == '__main__':
    unittest.main()
