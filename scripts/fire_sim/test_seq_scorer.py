"""Unit tests for scripts/fire_sim/seq_scorer.py (section 9 E)."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'lib')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import jackknife as JK  # noqa: E402
import seq_scorer as SS  # noqa: E402


class TestSeqScorer(unittest.TestCase):
    def test_ld_obf_boundaries_120(self):
        b = SS.ld_obf_boundaries((0.5, 1.0), alpha=0.05)
        self.assertAlmostEqual(b[0.5]['z'], 2.5380, places=3)
        self.assertAlmostEqual(b[1.0]['z'], 1.6621, places=3)

    def test_jackknife_shared_core_parity(self):
        rng = np.random.default_rng(7)
        d = rng.standard_normal(120) * 50.0 + 10.0
        r_seq = SS.jackknife_daily_diff(d, G=8, adaptive_G=False, require_min_g=8)
        r_lib = JK.jackknife_daily_mean(d, G=8, adaptive_G=False, require_min_g=8)
        for k in ('diff', 'se', 't', 'p', 'lo95', 'hi95', 'mde', 'max_influence', 'G', 'df', 'status'):
            self.assertAlmostEqual(r_seq[k], r_lib[k], places=12) if isinstance(r_seq[k], float) else self.assertEqual(r_seq[k], r_lib[k])

    def test_disagreed_floors_and_holm_and_s3_guards(self):
        days = pd.bdate_range('2026-01-01', periods=120).strftime('%Y-%m-%d').tolist()
        nq_moves = {d: (100.0 if i % 2 == 0 else -100.0) for i, d in enumerate(days)}
        # B0 has realistic drawdown ($400); winner outperforms without exceeding B0 drawdown
        b0 = pd.Series([-200.0 if i % 6 == 0 else 40.0 for i in range(120)], index=days)

        # Arm 1: strong winner on both up & down NQ days, spreads across > 20 days, dd_arm <= dd_b0
        rng = np.random.default_rng(101)
        d1 = np.array([150.0 if i % 3 == 0 else 20.0 for i in range(120)], dtype=float) + rng.normal(0.0, 15.0, 120)
        p1 = SS.paired_daily_diff(daily_arm=b0 + pd.Series(d1, index=days), daily_b0=b0, all_days=days)

        # Arm 2: winner only on 15 disagreed days (< 20 floor at Read 2) -> BELOW_DISAGREED_FLOOR
        d2 = np.zeros(120, dtype=float)
        d2[:15] = 200.0
        p2 = SS.paired_daily_diff(daily_arm=b0 + pd.Series(d2, index=days), daily_b0=b0, all_days=days)

        # Arm 3: passes boundary overall, but 100% from 1 outlier day -> fails jackknife_delta > 0
        d3 = np.full(120, -1.0, dtype=float)
        d3[0] = 5000.0
        d3[1:25] = 10.0
        p3 = SS.paired_daily_diff(daily_arm=pd.Series(d3, index=days), daily_b0=b0, all_days=days)

        # Arm 4: positive only on down NQ days, negative on up NQ days -> fails passes_both_directions
        d4 = np.array([-50.0 if nq_moves[d] > 0 else 180.0 for d in days], dtype=float)
        p4 = SS.paired_daily_diff(daily_arm=pd.Series(d4, index=days), daily_b0=b0, all_days=days)

        res = SS.evaluate_arms([
            {'arm_id': 'winner', 'paired': p1},
            {'arm_id': 'below_floor', 'paired': p2},
            {'arm_id': 'one_day_jk', 'paired': p3},
            {'arm_id': 'one_dir_only', 'paired': p4},
        ], nq_moves=nq_moves, alpha_holm=0.10)
        by_id = {r['arm_id']: r for r in res}

        self.assertEqual(by_id['winner']['status'], 'PROMOTE_READY')
        self.assertTrue(by_id['winner']['holm_pass'])
        self.assertTrue(by_id['winner']['jackknife_pass'])
        self.assertTrue(by_id['winner']['passes_both_directions'])

        self.assertEqual(by_id['below_floor']['status_reason'], 'BELOW_DISAGREED_FLOOR')
        self.assertFalse(by_id['below_floor']['holm_pass'])

        self.assertFalse(by_id['one_day_jk']['jackknife_pass'])
        self.assertNotEqual(by_id['one_day_jk']['status'], 'PROMOTE_READY')

        self.assertFalse(by_id['one_dir_only']['passes_both_directions'])
        self.assertNotEqual(by_id['one_dir_only']['status'], 'PROMOTE_READY')

    def test_harm_and_futility_at_30_and_60(self):
        days30 = pd.bdate_range('2026-01-01', periods=30).strftime('%Y-%m-%d').tolist()
        b0 = pd.Series(np.zeros(30), index=days30)
        # Consistent loss at 30d -> HARMFUL
        rng = np.random.default_rng(42)
        arm_bad = pd.Series(-200.0 + rng.normal(0, 40, 30), index=days30)
        p_bad = SS.paired_daily_diff(daily_arm=arm_bad, daily_b0=b0, all_days=days30)
        r_bad = SS.evaluate_arms([{'arm_id': 'bad30', 'paired': p_bad}])[0]
        self.assertEqual(r_bad['status'], 'HARMFUL')
        self.assertTrue(r_bad['harm_check']['triggered'])

        # DD excess > $1,000 at 30d -> HARMFUL (DD_EXCESS_GT_1000)
        arm_dd = pd.Series([-150.0] * 10 + [100.0] * 20, index=days30)
        p_dd = SS.paired_daily_diff(daily_arm=arm_dd, daily_b0=b0, all_days=days30)
        r_dd = SS.evaluate_arms([{'arm_id': 'dd30', 'paired': p_dd}])[0]
        self.assertEqual(r_dd['status'], 'HARMFUL')
        self.assertEqual(r_dd['status_reason'], 'DD_EXCESS_GT_1000')

        # Between reads (45d): WAIT_NEXT_READ, harm NOT evaluated
        days45 = pd.bdate_range('2026-01-01', periods=45).strftime('%Y-%m-%d').tolist()
        p45 = SS.paired_daily_diff(daily_arm=pd.Series(-200.0 * np.ones(45), index=days45), daily_b0=pd.Series(np.zeros(45), index=days45))
        r45 = SS.evaluate_arms([{'arm_id': 'mid45', 'paired': p45}])[0]
        self.assertEqual(r45['status'], 'WAIT_NEXT_READ')
        self.assertFalse(r45['harm_check']['evaluated'])


if __name__ == '__main__':
    unittest.main()
