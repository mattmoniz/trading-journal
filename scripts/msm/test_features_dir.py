"""Tests for features_dir.py (outcome-blind). 1) Zigzag on a hand-checkable series. 2) PREFIX test: for sampled real
events, every C9 / C10 value recomputed with all bars that had not CLOSED by the decision deleted equals the full build
(no lookahead, cv-118). 3) C8 uses only trade_date < session date.
Usage: scratch/.venv/bin/python scripts/msm/test_features_dir.py"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import features_dir as FD  # noqa: E402
import store  # noqa: E402


class TestZigzag(unittest.TestCase):
    def test_hand_series(self):
        z = FD.Zigzag(1.0)
        closes = [100, 101, 103, 105, 104, 102.5, 101, 103, 104.5, 106, 105.5]
        for i, c in enumerate(closes):
            z.update(c, 2.0, i * 60)
        # up from 100 -> confirmed low 100 at bar 2 (103 >= 100+2); peak 105 at bar 3, confirmed high when 102.5 <= 103
        self.assertEqual(z.sh[0], 105)
        self.assertEqual(z.sh[1], 3 * 60)
        # trough 101 at bar 6, confirmed low when 103 >= 103 (bar 7); now in an up leg with extreme 106
        self.assertEqual(z.psl[0], 100)
        self.assertEqual(z.sl[0], 101)
        self.assertEqual(z.dir, 1)
        self.assertEqual(z.ext, 106)
        snap = z.snapshot(105.5, 1.0, 11 * 60)
        self.assertAlmostEqual(snap['dist_sh'], 0.5)
        self.assertIsNone(z.psh)
        self.assertTrue(np.isnan(snap['hh']))   # only one confirmed high so far
        self.assertEqual(snap['ll'], 0.0)   # 101 is a HIGHER low than 100


class TestPrefix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ev = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet'), columns=['date', 'dec_sec'])
        cls.full = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'features', 'dir_new_rth.parquet'))
        cls.mn, cls.sig, cls.era_to = FD.load_inputs('')

    def test_prefix_no_lookahead(self):
        rng = np.random.default_rng(1130)
        idx = rng.choice(len(self.ev), size=60, replace=False)
        va_map = FD.load_va_map(self.era_to)
        va_dates = sorted(va_map)
        cols_sw = [c for c in self.full.columns if c.startswith('c10_')]
        cols_st = [c for c in self.full.columns if c.startswith('c9_')]
        bad = []
        for i in idx:
            d, dec = self.ev.date.iloc[i], int(self.ev.dec_sec.iloc[i])
            T = store.session_open_utc_us(d) // 1_000_000 + dec
            keep = (self.mn['t_start'].to_numpy() + 60) <= T
            mn_p = self.mn[keep].reset_index(drop=True)
            sig_p = self.sig[keep]
            sw = FD.swing_features(mn_p, sig_p, np.array([T]), np.array([0]))[0]
            bars = FD.day_bars_from_minutes(mn_p[mn_p.date == d].sort_values('sec'), d)
            st = FD.state_features(bars, FD.VA.get_prior_va(va_map, va_dates, d), d, dec, 'RTH')
            row = self.full[(self.full.date == d) & (self.full.dec_sec == self.ev.dec_sec.iloc[i])].iloc[0]
            for c in cols_sw:
                a, b = sw[c], row[c]
                if not ((a != a and b != b) or abs(a - b) < 1e-9):
                    bad.append((d, dec, c, a, b))
            for c in cols_st:
                a, b = st[c], row[c]
                if not ((a != a and b != b) or abs(a - b) < 1e-9):
                    bad.append((d, dec, c, a, b))
        self.assertEqual(bad, [], f'{len(bad)} prefix mismatches, first: {bad[:3]}')

    def test_vix_strictly_prior(self):
        vix = FD.load_vix(self.era_to)
        ds, vs = vix['VIX']
        d = '2024-08-06'   # the day after the 2024-08-05 VIX spike: must read 08-05's close, not 08-06's
        f = FD.vix_features([d], vix)[d]
        k = int(np.searchsorted(ds, d, side='left')) - 1
        self.assertEqual(ds[k], '2024-08-05')
        self.assertEqual(f['c8_vix'], vs[k])


if __name__ == '__main__':
    unittest.main()
