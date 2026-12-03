"""Tests for scripts/mining/outcome_gate.py. Run: python -m unittest scripts.mining.test_outcome_gate"""
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence as E  # noqa: E402
import outcome_gate as G  # noqa: E402


def fake_lookup(look_id):
    return {7: dict(family='famA', kind='FORWARD')}.get(look_id)


class TestOutcomeGate(unittest.TestCase):
    def test_real_needs_look(self):
        with self.assertRaises(PermissionError):
            G.OutcomeSeries(np.zeros(10), 'famA', _lookup=fake_lookup)

    def test_wrong_family_or_missing_look_refused(self):
        with self.assertRaises(PermissionError):
            G.OutcomeSeries(np.zeros(10), 'famB', look_id=7, _lookup=fake_lookup)
        with self.assertRaises(PermissionError):
            G.OutcomeSeries(np.zeros(10), 'famA', look_id=99, _lookup=fake_lookup)

    def test_raw_array_refused(self):
        with self.assertRaises(TypeError):
            G.score_arm(np.zeros(100), 'left', 80, 300)

    def test_returns_verdict_only_and_hides_path(self):
        rng = np.random.default_rng(1)
        x, nf = E.synth_day_sums(rng, 1, 600, 6.0, 80.0, 30.0)
        s = G.OutcomeSeries(x[0], 'famSyn', is_synthetic=True, fires=nf[0])
        with tempfile.TemporaryDirectory() as d:
            out = G.score_arm(s, 'symmetric_or_right', 80, 1000, hidden_dir=d)
            self.assertEqual(out['verdict'], 'PASSED')
            self.assertFalse(any('e' == k or 'path' in k or 'evidence' in k for k in out))
            p = os.path.join(d, 'famSyn.json')
            self.assertTrue(os.path.exists(p))
            self.assertEqual(oct(os.stat(p).st_mode & 0o777), '0o600')

    def test_parks_at_n_max_and_placebo_required(self):
        rng = np.random.default_rng(2)
        x, _ = E.synth_day_sums(rng, 1, 400, 6.0, 80.0, 0.0)
        s = G.OutcomeSeries(x[0], 'famSyn', is_synthetic=True)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(G.score_arm(s, 'left', 80, 300, hidden_dir=d)['verdict'], 'PARKED')
            y, _ = E.synth_day_sums(rng, 1, 600, 6.0, 80.0, 30.0)
            real = G.OutcomeSeries(y[0], 'famSyn', is_synthetic=True)
            twin = G.OutcomeSeries(y[0].copy(), 'famSyn', is_synthetic=True)     # placebo identical -> difference 0 -> cannot pass
            self.assertNotEqual(G.score_arm(real, 'symmetric_or_right', 80, 1000, placebo=twin, hidden_dir=d)['verdict'], 'PASSED')


if __name__ == '__main__':
    unittest.main()
