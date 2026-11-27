"""B0 <-> live Sim1 parity guards (2026-11-27): the replay's OVN lock constants and demotions must match the live server."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b0_live_parity as BLP  # noqa: E402
import tournament as T  # noqa: E402

LIVE_JS = os.path.join(HERE, '..', '..', 'server', 'services', 'sierraChart', 'ovnProfitLock.js')


def _js_const(name):
    src = open(LIVE_JS, encoding='utf-8').read()
    m = re.search(r'export const ' + name + r'\s*=\s*([0-9.]+)', src)
    return float(m.group(1)) if m else None


class TestB0LiveParity(unittest.TestCase):
    def test_lock_constants_match_live_server(self):
        self.assertEqual(BLP.OVN_LOCK_TRIGGER_R, _js_const('OVN_LOCK_TRIGGER_R'))
        self.assertEqual(BLP.OVN_LOCK_FRAC, _js_const('OVN_LOCK_FRAC'))

    def test_demotions_match_live_sim1(self):
        self.assertTrue(T.is_demoted_setup('OVERNIGHT_ORDERFLOW_LONG'))
        self.assertFalse(T.is_demoted_setup('OVERNIGHT_ORDERFLOW_SHORT'))
        self.assertTrue(T.is_demoted_setup('VACUUM_EXP_LONG'))
        self.assertFalse(T.is_demoted_setup('AMT_TELL_SHORT'))

    def test_no_candidates_is_a_noop(self):
        import pandas as pd
        df = pd.DataFrame({'setup_type': ['IB_HIGH_FADE_SHORT'], 'sim_exit_model': ['STOP_TARGET_EXPIRY'],
                           'filled_LIVE': [True], 'dollars_LIVE': [10.0], 'y': [10.0]})
        out, rep = BLP.apply_ovn_profit_lock(df)
        self.assertEqual(rep['n_candidates'], 0)
        self.assertEqual(float(out['y'].iloc[0]), 10.0)


if __name__ == '__main__':
    unittest.main()
