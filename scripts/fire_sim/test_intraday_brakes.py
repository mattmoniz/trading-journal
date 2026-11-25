"""Unit tests on synthetic sessions for intraday_brakes.py."""
import os
import sys
import unittest

import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import intraday_brakes as ib


def _make_fires(rows):
    """Helper to build a synthetic fire_sim DataFrame."""
    records = []
    for r in rows:
        records.append({
            'id': r['id'],
            'fired_at': r['fired_at'],
            'session_date': r.get('session_date', ib.effective_session_date(r['fired_at'])),
            'setup_type': r.get('setup_type', 'SETUP_A'),
            'base_level': r.get('base_level', 'PD_VAH'),
            'session': r.get('session', 'RTH'),
            'filled_LIVE': r.get('filled_LIVE', True),
            'outcome_LIVE': r.get('outcome_LIVE', 'STOP_HIT' if r['dollars_LIVE'] < 0 else 'TARGET_HIT'),
            'dollars_LIVE': float(r['dollars_LIVE']),
            't_exit_LIVE': float(r['t_exit_LIVE']),
        })
    return pd.DataFrame(records)


class TestIntradayBrakes(unittest.TestCase):
    def test_causal_resolution_ordering_and_open_trades_untouched(self):
        # Session 2026-08-03 (18:00 ET prior day = 2026-08-02 18:00:00)
        # Fire 1: 09:30:00 (t_dec=55800), exits at 56400 (09:40:00), -$100
        # Fire 2: 09:32:00 (t_dec=55920), exits at 56500 (09:41:40), -$100 (open while Fire 3 fires!)
        # Fire 3: 09:35:00 (t_dec=56100), exits at 56200, -$100 -> Fire 1 & 2 NOT both resolved yet! Only Fire 1? No, Fire 1 exits at 56400 > 56100 too!
        # Let's make Fire 1 exit at 55900 (before Fire 2), Fire 2 exit at 56200 (AFTER Fire 3 at 56100),
        # so at Fire 3 (t_dec=56100) only 1 loss is resolved -> Fire 3 is NOT blocked by B2, and open Fire 2 is untouched.
        # Then Fire 4 at 09:45:00 (t_dec=56700) sees Fire 1 + Fire 2 + Fire 3 all resolved -> blocked by B2 ($0)!
        df = _make_fires([
            {'id': 1, 'fired_at': '2026-08-03 09:30:00', 't_exit_LIVE': 55900, 'dollars_LIVE': -100},
            {'id': 2, 'fired_at': '2026-08-03 09:32:00', 't_exit_LIVE': 56200, 'dollars_LIVE': -100},
            {'id': 3, 'fired_at': '2026-08-03 09:35:00', 't_exit_LIVE': 56300, 'dollars_LIVE': -100},
            {'id': 4, 'fired_at': '2026-08-03 09:45:00', 't_exit_LIVE': 56800, 'dollars_LIVE': 250},
        ])
        out = ib.simulate_intraday_brakes(df, {'setup_loss_limit': 2})
        self.assertEqual(out['sim_blocked'].tolist(), [False, False, False, True])
        self.assertEqual(out['sim_dollars'].tolist(), [-100.0, -100.0, -100.0, 0.0])

    def test_blocked_fire_scores_zero_and_does_not_mutate_state(self):
        # Fire 1 & 2 lose on SETUP_A -> Fire 3 on SETUP_A is blocked ($0, even though raw is +$500)
        # Fire 4 on SETUP_B still allowed because B2 is per setup_type.
        df = _make_fires([
            {'id': 1, 'fired_at': '2026-08-03 09:30:00', 't_exit_LIVE': 55850, 'dollars_LIVE': -50, 'setup_type': 'SETUP_A'},
            {'id': 2, 'fired_at': '2026-08-03 09:32:00', 't_exit_LIVE': 55950, 'dollars_LIVE': -50, 'setup_type': 'SETUP_A'},
            {'id': 3, 'fired_at': '2026-08-03 09:35:00', 't_exit_LIVE': 56150, 'dollars_LIVE': 500, 'setup_type': 'SETUP_A'},
            {'id': 4, 'fired_at': '2026-08-03 09:40:00', 't_exit_LIVE': 56450, 'dollars_LIVE': 100, 'setup_type': 'SETUP_B'},
        ])
        out = ib.simulate_intraday_brakes(df, {'setup_loss_limit': 2})
        self.assertEqual(out['sim_blocked'].tolist(), [False, False, True, False])
        self.assertEqual(out['sim_dollars'].tolist(), [-50.0, -50.0, 0.0, 100.0])

    def test_reset_at_1800_et_boundary(self):
        # 2026-08-03 15:50 -> session 2026-08-03 (2 losses -> blocks 15:55)
        # 2026-08-03 18:05 -> session 2026-08-04 (reset! allowed!)
        df = _make_fires([
            {'id': 1, 'fired_at': '2026-08-03 15:00:00', 't_exit_LIVE': 75650, 'dollars_LIVE': -50},
            {'id': 2, 'fired_at': '2026-08-03 15:10:00', 't_exit_LIVE': 76250, 'dollars_LIVE': -50},
            {'id': 3, 'fired_at': '2026-08-03 15:55:00', 't_exit_LIVE': 78950, 'dollars_LIVE': 100},
            {'id': 4, 'fired_at': '2026-08-03 18:05:00', 't_exit_LIVE': 350, 'dollars_LIVE': 100, 'session': 'GLOBEX'},
        ])
        self.assertEqual(ib.effective_session_date('2026-08-03 18:05:00'), '2026-08-04')
        out = ib.simulate_intraday_brakes(df, {'setup_loss_limit': 2})
        self.assertEqual(out['sim_blocked'].tolist(), [False, False, True, False])
        self.assertEqual(out['sim_dollars'].tolist(), [-50.0, -50.0, 0.0, 100.0])

    def test_l2_and_l2p_paid_level_bonus(self):
        # Level PD_VAH hits a target (+100) then loses twice (-50, -50).
        # L2 blocks 4th fire; L2P allows 1 extra loss (so 4th fire allowed, 5th blocked).
        df = _make_fires([
            {'id': 1, 'fired_at': '2026-08-03 09:30:00', 't_exit_LIVE': 55850, 'dollars_LIVE': 100, 'outcome_LIVE': 'TARGET_HIT', 'base_level': 'PD_VAH'},
            {'id': 2, 'fired_at': '2026-08-03 09:35:00', 't_exit_LIVE': 56150, 'dollars_LIVE': -50, 'outcome_LIVE': 'STOP_HIT', 'base_level': 'PD_VAH'},
            {'id': 3, 'fired_at': '2026-08-03 09:40:00', 't_exit_LIVE': 56450, 'dollars_LIVE': -50, 'outcome_LIVE': 'STOP_HIT', 'base_level': 'PD_VAH'},
            {'id': 4, 'fired_at': '2026-08-03 09:45:00', 't_exit_LIVE': 56750, 'dollars_LIVE': -50, 'outcome_LIVE': 'STOP_HIT', 'base_level': 'PD_VAH'},
            {'id': 5, 'fired_at': '2026-08-03 09:50:00', 't_exit_LIVE': 57050, 'dollars_LIVE': 100, 'outcome_LIVE': 'TARGET_HIT', 'base_level': 'PD_VAH'},
        ])
        out_l2 = ib.simulate_intraday_brakes(df, {'level_loss_limit': 2, 'level_paid_bonus': 0})
        out_l2p = ib.simulate_intraday_brakes(df, {'level_loss_limit': 2, 'level_paid_bonus': 1})
        self.assertEqual(out_l2['sim_blocked'].tolist(), [False, False, False, True, True])
        self.assertEqual(out_l2p['sim_blocked'].tolist(), [False, False, False, False, True])

    def test_d1_daily_loss_limit(self):
        limits = {'2026-08-03': {'d1_limit': -100.0, 'd2_thresh': None}}
        df = _make_fires([
            {'id': 1, 'fired_at': '2026-08-03 09:30:00', 't_exit_LIVE': 55850, 'dollars_LIVE': -100},
            {'id': 2, 'fired_at': '2026-08-03 09:35:00', 't_exit_LIVE': 56150, 'dollars_LIVE': 200},
        ])
        out = ib.simulate_intraday_brakes(df, {'use_d1': True}, daily_limits=limits)
        self.assertEqual(out['sim_blocked'].tolist(), [False, True])
        self.assertEqual(out['sim_dollars'].tolist(), [-100.0, 0.0])

    def test_d2_trailing_giveback_floor(self):
        # D2 threshold = 200. Floor = 65% of peak realized P&L once armed.
        # Fire 1: +200 -> peak=200, armed! floor=130. Realized=200 >= 130 -> Fire 2 allowed.
        # Fire 2: +100 -> peak=300, floor=195. Realized=300 >= 195 -> Fire 3 allowed.
        # Fire 3: -120 -> realized=180 < 195 -> Fire 4 blocked!
        limits = {'2026-08-03': {'d1_limit': None, 'd2_thresh': 200.0}}
        df = _make_fires([
            {'id': 1, 'fired_at': '2026-08-03 09:30:00', 't_exit_LIVE': 55850, 'dollars_LIVE': 200},
            {'id': 2, 'fired_at': '2026-08-03 09:35:00', 't_exit_LIVE': 56150, 'dollars_LIVE': 100},
            {'id': 3, 'fired_at': '2026-08-03 09:40:00', 't_exit_LIVE': 56450, 'dollars_LIVE': -120},
            {'id': 4, 'fired_at': '2026-08-03 09:45:00', 't_exit_LIVE': 56750, 'dollars_LIVE': 150},
        ])
        out = ib.simulate_intraday_brakes(df, {'use_d2': True}, daily_limits=limits)
        self.assertEqual(out['sim_blocked'].tolist(), [False, False, False, True])
        self.assertEqual(out['sim_dollars'].tolist(), [200.0, 100.0, -120.0, 0.0])

    def test_v_vix_top_tercile_switches_b3_to_b2(self):
        # 2026-08-03 is top-tercile -> B2 (blocks 3rd fire after 2 losses)
        # 2026-08-04 is not top-tercile -> B3 (allows 3rd fire after 2 losses, blocks 4th)
        df = _make_fires([
            {'id': 1, 'fired_at': '2026-08-03 09:30:00', 't_exit_LIVE': 55850, 'dollars_LIVE': -50},
            {'id': 2, 'fired_at': '2026-08-03 09:35:00', 't_exit_LIVE': 56150, 'dollars_LIVE': -50},
            {'id': 3, 'fired_at': '2026-08-03 09:40:00', 't_exit_LIVE': 56450, 'dollars_LIVE': -50},
            {'id': 4, 'fired_at': '2026-08-04 09:30:00', 't_exit_LIVE': 55850, 'dollars_LIVE': -50},
            {'id': 5, 'fired_at': '2026-08-04 09:35:00', 't_exit_LIVE': 56150, 'dollars_LIVE': -50},
            {'id': 6, 'fired_at': '2026-08-04 09:40:00', 't_exit_LIVE': 56450, 'dollars_LIVE': -50},
            {'id': 7, 'fired_at': '2026-08-04 09:45:00', 't_exit_LIVE': 56750, 'dollars_LIVE': 100},
        ])
        out = ib.simulate_intraday_brakes(df, {'vix_adaptive_setup': True}, vix_top_tercile_dates={'2026-08-03'})
        self.assertEqual(out['sim_blocked'].tolist(), [False, False, True, False, False, False, True])


if __name__ == '__main__':
    unittest.main(verbosity=2)
