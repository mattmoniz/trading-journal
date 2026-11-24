"""Unit tests for PropRiskAccount (docs/PROP_RISK_LAYER_TEST_PREREG_20261124.md)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import model_r_shadow as MRS
import prop_risk_layer as PRL


def _make_leg(fire_id, stop_dollars, t_entry, t_exit, dollars_1ct, mtm_path, rth=True):
    leg = MRS.OpenLeg(
        fire_id=fire_id,
        k_taken=1,
        var_hold=stop_dollars,
        t_entry=t_entry,
        t_exit=t_exit,
        dollars_1ct=dollars_1ct,
        mtm_path=mtm_path,
        rth=rth,
    )
    leg.kill_slip_dollars = 1.0
    return leg


class TestPropRiskLayer(unittest.TestCase):
    def test_bust_on_intraday_dip_that_recovers(self):
        """Account starts at 0 (floor -2000), dips to -2050 intraday, then recovers to +500 -> MUST BUST."""
        acct = PRL.PropRiskAccount(arm='NONE', f_base=0.25)
        acct.start_session(kill_buffer_1ct=50.0)
        leg = _make_leg(
            fire_id=1,
            stop_dollars=200.0,
            t_entry=100.0,
            t_exit=300.0,
            dollars_1ct=500.0,
            mtm_path=[(150.0, -2050.0), (250.0, 500.0)],
        )
        acct.add_leg(leg)
        acct.end_of_session(kill_buffer_per_contract=50.0)
        self.assertTrue(acct.breached)
        self.assertFalse(acct.passed)
        self.assertEqual(acct.breach_count, 1)

    def test_l1_refuses_trade_exceeding_allowance_including_open_stops(self):
        """L1 cap = f * cushion = 0.25 * 2000 = 500. Open leg stop 300 + new stop 250 = 550 > 500 -> refused."""
        acct = PRL.PropRiskAccount(arm='L1', f_base=0.25)
        acct.start_session(kill_buffer_1ct=50.0)
        ok1, _ = acct.can_enter(planned_stop_dollars=300.0)
        self.assertTrue(ok1)
        acct.add_leg(_make_leg(1, 300.0, 100.0, 500.0, 100.0, [(200.0, 50.0)]))

        # 300 (open) + 250 (new) = 550 > 500 -> refused
        ok2, reason2 = acct.can_enter(planned_stop_dollars=250.0)
        self.assertFalse(ok2)
        self.assertEqual(reason2, 'l1_cap')

        # 300 (open) + 180 (new) = 480 <= 500 -> allowed
        ok3, _ = acct.can_enter(planned_stop_dollars=180.0)
        self.assertTrue(ok3)

        # Next session: not a freeze trap after a refused day
        acct.end_of_session()
        acct.start_session(kill_buffer_1ct=50.0)
        ok4, _ = acct.can_enter(planned_stop_dollars=250.0)
        self.assertTrue(ok4)

    def test_kill_flattens_at_floor_plus_buffer_and_blocks_until_next_session(self):
        """Kill triggers when equity <= floor + kill_buffer (e.g. -2000 + 80 = -1920), flattens & blocks today."""
        acct = PRL.PropRiskAccount(arm='L1_L2_KILL', f_base=0.25)
        acct.start_session(kill_buffer_1ct=80.0)
        leg = _make_leg(
            fire_id=1,
            stop_dollars=100.0,
            t_entry=100.0,
            t_exit=500.0,
            dollars_1ct=400.0,
            mtm_path=[(200.0, -1930.0), (400.0, 400.0)],
        )
        acct.add_leg(leg)
        acct.advance_to(300.0, kill_buffer_per_contract=80.0)

        self.assertFalse(acct.breached)
        self.assertEqual(acct.intraday_kill_count, 1)
        self.assertEqual(len(acct.open_legs), 0)
        self.assertTrue(acct.session_killed)
        # Blocked for rest of session
        ok_today, reason_today = acct.can_enter(planned_stop_dollars=50.0)
        self.assertFalse(ok_today)
        self.assertEqual(reason_today, 'session_killed')

        # Next session: cushion = -1931 - (-2000) = 69 <= kill_buffer (80) + stop (50) -> blocked
        acct.end_of_session(kill_buffer_per_contract=80.0)
        acct.start_session(kill_buffer_1ct=80.0)
        ok_next, reason_next = acct.can_enter(planned_stop_dollars=50.0)
        self.assertFalse(ok_next)
        self.assertEqual(reason_next, 'cushion_below_kill_plus_stop')

    def test_floor_locks_at_1000_after_3000(self):
        """Once best_eod_equity >= +3000, floor locks at +1000 and does not rise further."""
        acct = PRL.PropRiskAccount(arm='NONE', f_base=0.25)
        acct.start_session()
        acct.add_leg(_make_leg(1, 100.0, 100.0, 200.0, 3000.0, [(150.0, 3000.0)]))
        acct.end_of_session()
        self.assertEqual(acct.best_eod_equity, 3000.0)
        self.assertEqual(acct.floor, 1000.0)
        self.assertTrue(acct.passed)

        # Even if EOD climbs to 4500, floor stays locked at 1000
        acct.start_session()
        acct.realized_equity = 4500.0
        acct.end_of_session()
        self.assertEqual(acct.floor, 1000.0)

    def test_flat_at_3k_stops_trading_at_pass(self):
        """ALL_FLAT3K flattens immediately when intraday equity >= +3000 and refuses further entries."""
        acct = PRL.PropRiskAccount(arm='ALL_FLAT3K', f_base=0.25)
        acct.start_session(kill_buffer_1ct=50.0)
        # Trade hits +3050 at t=200, would have reversed to -500 at t=400
        leg = _make_leg(
            fire_id=1,
            stop_dollars=100.0,
            t_entry=100.0,
            t_exit=500.0,
            dollars_1ct=-500.0,
            mtm_path=[(200.0, 3050.0), (400.0, -500.0)],
        )
        acct.add_leg(leg)
        acct.advance_to(300.0, kill_buffer_per_contract=50.0)
        self.assertTrue(acct.passed)
        self.assertFalse(acct.breached)
        self.assertEqual(len(acct.open_legs), 0)
        self.assertGreater(acct.realized_equity, 3000.0)
        ok_after, reason_after = acct.can_enter(planned_stop_dollars=50.0)
        self.assertFalse(ok_after)
        self.assertEqual(reason_after, 'terminal')

    def test_fast_matches_prop_risk_account(self):
        """Fast replay path is bit-identical to PropRiskAccount across all 5 arms."""
        import numpy as np
        rng = np.random.default_rng(42)
        day_list = []
        for d in range(12):
            fires = []
            for f_i in range(6):
                t0 = 100.0 + f_i * 80.0
                pnl = float(rng.normal(20.0, 220.0))
                dip = float(-abs(rng.normal(0.0, 250.0)))
                fires.append({
                    'id': d * 10 + f_i,
                    'session_date': f'2026-08-{10 + d:02d}',
                    'rth': True,
                    't_dec': t0,
                    'stop_dollars': 150.0 + 30.0 * (f_i % 3),
                    'l2_scale': 0.7 if (d % 3 == 0) else 1.0,
                    'kill_slip_dollars': 1.0,
                    'filled': True,
                    't_entry': t0 + 5.0,
                    't_exit': t0 + 120.0,
                    'dollars_1ct': pnl,
                    'mtm_path': [(t0 + 20.0, dip), (t0 + 60.0, pnl * 0.5), (t0 + 115.0, pnl)],
                })
            day_list.append((65.0, fires))
        packed = PRL.pack_day_list_c(day_list)
        code_map = {0: 'UNDECIDED', 1: 'BUST', 2: 'PASS'}
        for arm in PRL.ARMS:
            seqs = np.array([rng.integers(0, len(day_list), size=40) for _ in range(15)], dtype=np.int32)
            out_o, out_s = PRL.simulate_paths_c(packed, seqs, arm, f_base=0.25)
            for p_i in range(15):
                o1, s1 = PRL.replay_account_attempt(day_list, seqs[p_i], arm, f_base=0.25)
                o2, s2 = PRL.replay_account_attempt_fast(day_list, seqs[p_i], arm, f_base=0.25)
                self.assertEqual((o1, s1), (o2, s2), msg=f'Py fast mismatch on arm={arm}, path={p_i}')
                self.assertEqual((o1, s1), (code_map[int(out_o[p_i])], int(out_s[p_i])), msg=f'C mismatch on arm={arm}, path={p_i}')


if __name__ == '__main__':
    unittest.main()
