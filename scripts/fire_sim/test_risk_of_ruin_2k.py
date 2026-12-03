"""Synthetic unit tests for risk_of_ruin_2k (prereg row 243 Amendment 5.7). No data. Run:
scratch/.venv/bin/python -m unittest scripts/fire_sim/test_risk_of_ruin_2k.py"""
import os, sys, unittest
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import risk_of_ruin_2k as R

MIN = 60_000_000_000
T0 = pd.Timestamp('2026-07-09 10:00').value


def trade(sd, a_min, b_min, net, risk=100.0, mae=None, mtm=None):
    ta, tb = T0 + a_min * MIN, T0 + b_min * MIN
    mt = np.arange(ta, tb, MIN, dtype=np.int64) if mtm is not None else np.array([ta], np.int64)
    mv = np.asarray(mtm, float) if mtm is not None else np.array([-2.0])
    return dict(sd=sd, t_entry_ns=ta, t_exit_ns=tb, net=float(net), risk=risk, mae_usd=float(mae if mae is not None else max(2.0, -net)), mtm_t=mt, mtm_v=mv)


def table(trs, days):
    return R.build_tables(pd.DataFrame(trs), days)


class RaceTests(unittest.TestCase):
    def one(self, T, rule='R0', bound='c', horizon=1, demean=0.0, day_map=None):
        return R.run_cell(T, rule, bound, demean, n_paths=4, horizon=horizon, mean_block=1e9, day_map=day_map)

    def test_pass_and_bust(self):
        self.assertEqual(self.one(table([trade('d1', 0, 10, 3100)], ['d1']))['p_pass'], 1.0)
        self.assertEqual(self.one(table([trade('d1', 0, 10, -2000)], ['d1']))['p_bust'], 1.0)

    def test_realized_lands_at_exit_only(self):
        # A: 10:00-12:00 +3,100; B: 10:30-11:00 -100. Exits: B (-100) then A (+3,000) -> pass while flat at A's exit.
        T = table([trade('d1', 0, 120, 3100), trade('d1', 30, 60, -100)], ['d1'])
        self.assertEqual(self.one(T, bound='a')['p_pass'], 1.0)
        # B's exit alone (-100) never passes, and nothing passes while A is still open
        T2 = table([trade('d1', 0, 120, 2900), trade('d1', 30, 60, 3200)], ['d1'])
        r = self.one(T2, bound='a')
        self.assertEqual(r['p_pass'], 1.0)          # passes at A's exit (6,100 flat), not at B's exit while A is open

    def test_bound_ordering(self):
        # two overlapping trades dipping -1,100 at DIFFERENT minutes; MAEs 1,100 each; both close +50
        A = trade('d1', 0, 4, 50, mae=1100, mtm=[-50, -1100, -50, 40])
        B = trade('d1', 0, 4, 50, mae=1100, mtm=[-50, -50, -1100, 40])
        T = table([A, B], ['d1'])
        busts = {b: self.one(T, bound=b)['p_bust'] for b in 'abc'}
        self.assertEqual(busts['a'], 0.0); self.assertEqual(busts['c'], 0.0); self.assertEqual(busts['b'], 1.0)
        # synchronous dip (same minute) busts under (c) too
        B2 = trade('d1', 0, 4, 50, mae=1100, mtm=[-50, -1100, -50, 40])
        T2 = table([A, B2], ['d1'])
        self.assertEqual(self.one(T2, bound='c')['p_bust'], 1.0)
        self.assertEqual(self.one(T2, bound='a')['p_bust'], 0.0)

    def test_p1_latches(self):
        # start cushion 2,000 -> latch after a realized day loss >= 500; the next entry is skipped
        T = table([trade('d1', 0, 10, -600), trade('d1', 20, 30, -100)], ['d1'])
        self.assertAlmostEqual(self.one(T, rule='P1')['take_share'], 0.5)
        self.assertAlmostEqual(self.one(T, rule='R0')['take_share'], 1.0)

    def test_p2_risk_cap(self):
        T = table([trade('d1', 0, 10, 10, risk=400.0), trade('d1', 20, 30, 10, risk=200.0)], ['d1'])
        self.assertAlmostEqual(self.one(T, rule='P2')['take_share'], 0.5)       # cap = 0.15 x 2,000 = 300

    def test_p3_freezes(self):
        T = table([trade('d1', 0, 10, -1500)], ['d1'])                           # after day 1 the cushion is 500 < 600: frozen for good
        r = self.one(T, rule='P3', horizon=5)
        self.assertAlmostEqual(r['take_share'], 1.0); self.assertEqual(r['p_unres'], 1.0)
        r0 = self.one(T, rule='R0', horizon=5)
        self.assertEqual(r0['p_bust'], 1.0)

    def test_own_demean_centres(self):
        T = table([trade('d1', 0, 10, 30), trade('d2', 0, 10, -10)], ['d1', 'd2'])
        m = R.own_demean(T, 'R0', 'c', 100, 5.0)
        self.assertAlmostEqual(m, 10.0)
        self.assertAlmostEqual(float((T['g_net'] - m).mean()), 0.0)

    def test_crn_same_paths_across_rules(self):
        T = table([trade('d1', 0, 10, 300), trade('d2', 0, 10, -250), trade('d3', 0, 10, 100)], ['d1', 'd2', 'd3'])
        a = R.run_cell(T, 'R0', 'c', 0.0, 500, horizon=300, mean_block=5.0)
        b = R.run_cell(T, 'R0', 'a', 0.0, 500, horizon=300, mean_block=5.0)
        self.assertEqual(a['p_pass'], b['p_pass'])                               # no MTM dips: (a) == (c) on common paths


if __name__ == '__main__':
    unittest.main()
