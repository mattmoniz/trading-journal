"""Tests for the tell bar-speed forward shadow log (prereg docs/TELL_BAR_SPEED_SKIP_FORWARD_PREREG_20261126.md)."""
import json, os, sys, tempfile, unittest
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bar_speed_shadow_tag as B


class TestTellBarSpeed(unittest.TestCase):
    def test_frozen_rule_is_j107_primary(self):
        df = pd.DataFrame({'dur_z': [-1.6, -1.6, -1.4, None], 'dur_accel_3': [-0.1, 0.1, -0.5, -0.5]})
        self.assertEqual(B.BDF.evaluate_stress_gate(df, params=B.GATE_PARAMS).tolist(), [True, False, False, False])

    def test_counts_are_blind(self):
        tags = {1: {'trade_date': '2026-11-27', 'status': 'TAGGED', 'would_skip': True},
                2: {'trade_date': '2026-11-27', 'status': 'TAGGED', 'would_skip': False},
                3: {'trade_date': '2026-11-30', 'status': 'NO_FEATURES', 'would_skip': False}}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.json')
            json.dump({'other': {'n': 5}}, open(p, 'w'))
            b = B.write_counts(tags, counts_path=p)
            allc = json.load(open(p))
        self.assertEqual(allc['other'], {'n': 5})                       # other keys preserved
        self.assertEqual((b['fires'], b['tagged'], b['flagged'], b['sessions']), (3, 2, 1, 2))
        s = json.dumps(b).lower()
        for w in ('net', 'pnl', 'dollar', 'dur_z'):
            self.assertNotIn(w, s)

    def test_tagger_selects_no_outcome_column(self):
        src = open(B.__file__).read()
        q = src[src.index('def load_tell_fires'):src.index('def load_tags')]
        for col in ('net_dollars', 'exit_points', 'mfe_points', 'exit_reason'):
            self.assertNotIn(col, q)


if __name__ == '__main__':
    unittest.main()
