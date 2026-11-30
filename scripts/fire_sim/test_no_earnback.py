"""Tests for the s2_no_earnback_lowrate challenger pieces (docs/S2_NO_EARNBACK_LOWRATE_PREREG_20261130.md)."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import switch_day_replay as sdr  # noqa: E402
import tournament as T  # noqa: E402
from test_switch_day_replay import _make_unit_df  # noqa: E402


def _days(n, start='2026-01-05'):
    return [d.strftime('%Y-%m-%d') for d in pd.bdate_range(start, periods=n)]


class TestNoEarnback(unittest.TestCase):
    def _unit(self):
        ds = _days(30)
        spec = [(d, -100.0, 5, 3600, 'U_LONG', 'k') for d in ds[:8]] + [(d, +150.0, 5, 3600, 'U_LONG', 'k') for d in ds[8:]]   # 5 fires/day: the non-scaled earn-back floor is 20 fires in w_up
        return _make_unit_df(spec, sess='RTH'), ds

    def test_default_unchanged_and_earns_back(self):
        df, ds = self._unit()
        a, m_a = sdr.simulate_day_switch(df, w_down=5, c_min=5, w_up=5, all_trading_days=ds)
        b, m_b = sdr.simulate_day_switch(df, w_down=5, c_min=5, w_up=5, all_trading_days=ds, no_earnback_days=set())
        self.assertTrue((m_a == m_b).all())
        self.assertFalse(a['on'].all())
        on = a['on'].values
        first_off = int(np.argmin(on))
        self.assertTrue(on[first_off:].any() and on[-1])      # benched, then earns back on the winning run

    def test_locked_bench_never_returns(self):
        df, ds = self._unit()
        _, m = sdr.simulate_day_switch(df, w_down=5, c_min=5, w_up=5, all_trading_days=ds, no_earnback_days=set(ds))
        day = df.assign(m=m).groupby('eff_session_date')['m'].max().reindex(ds).values
        first_off = int(np.argmin(day))
        self.assertFalse(day[first_off:].any())

    def test_low_rate_days_are_causal(self):
        ds = _days(80)
        rows = []
        for i, d in enumerate(ds):
            rows.append({'unit_dir': 'HI', 'eff_session_date': d})
            rows.append({'unit_dir': 'MID', 'eff_session_date': d})
            if i % 10 == 0:
                rows.append({'unit_dir': 'LO', 'eff_session_date': d})
        df = pd.DataFrame(rows)
        low = T.causal_low_rate_days(df, ds)
        self.assertIn(ds[70], low['LO'])
        self.assertNotIn(ds[70], low['HI'])
        df2 = pd.concat([df, pd.DataFrame([{'unit_dir': 'LO', 'eff_session_date': ds[70]}] * 50)], ignore_index=True)
        self.assertIn(ds[70], T.causal_low_rate_days(df2, ds)['LO'])   # fires ON the date itself do not count (only earlier dates)


if __name__ == '__main__':
    unittest.main()
