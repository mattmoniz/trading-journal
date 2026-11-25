"""Unit tests for tournament.py: disagreed-fire pairing, kill/promote, tier causality & poison, one-in-one-out, DLL & cooldown."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import tournament as T  # noqa: E402


def _make_fire_df(specs):
    """Build synthetic fire DataFrame from list of dicts or tuples (date, f_hm, e_hm, y, unit_dir, env_pct)."""
    rows = []
    for idx, sp in enumerate(specs, start=1):
        d, f_hm, e_hm, y, udir, ep = sp
        sess = 'RTH' if udir.endswith('|RTH') else 'GLX'
        rows.append({
            'id': idx,
            'eff_session_date': d,
            'session_date': d,
            'sess': sess,
            'style_group': 'FADE',
            'unit_dir': udir,
            'setup_type': 'PD_VAH_FADE_SHORT' if '|SHORT|' in udir else 'PD_VAL_FADE_LONG',
            'fired_ts': pd.Timestamp(f'{d} {f_hm}:00'),
            'exit_abs': pd.Timestamp(f'{d} {e_hm}:00'),
            'y': float(y),
            'env_pct': float(ep),
            'sig_class_mix': 'FAIR-FIGHT' if y < 0 else 'WORKED',
        })
    return pd.DataFrame(rows).sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)


class TestTournament(unittest.TestCase):
    def test_disagreed_fire_pairing_ignores_agreed_fires(self):
        # 4 fires: 2 agreed (huge +900 / -900 noise) and 2 disagreed across 2 days (+100, +60).
        df = _make_fire_df([
            ('2026-11-27', '09:35', '09:40', 900.0, 'U|LONG|RTH', 0.8),
            ('2026-11-27', '10:00', '10:05', 100.0, 'U|LONG|RTH', 0.8),
            ('2026-11-30', '09:35', '09:40', -900.0, 'U|LONG|RTH', 0.8),
            ('2026-11-30', '10:00', '10:05', -60.0, 'U|LONG|RTH', 0.8),
        ])
        mask_champ = np.array([True, False, True, True], dtype=bool)
        mask_chal = np.array([True, True, True, False], dtype=bool)
        # Disagreed: idx 1 (chal took +100 -> +100), idx 3 (champ took -60, chal skipped -> +60). Sum = +160.
        comp = T.score_challenger_vs_champion(df, mask_chal, mask_champ, champ_dd=200.0, chal_dd=150.0)
        self.assertEqual(comp['n_disagreed'], 2)
        self.assertEqual(comp['n_disagreed_sessions'], 2)
        self.assertAlmostEqual(comp['delta'], 160.0, places=6)
        self.assertEqual(comp['dd_diff'], -50.0)
        self.assertIsNotNone(comp['ci80'])

    def test_kill_and_promote_thresholds(self):
        # Too few disagreed fires (<12) -> RUNNING even if very negative
        st_thin, _ = T.evaluate_challenger_status({
            'n_disagreed': 10, 'n_sessions': 5, 'n_disagreed_sessions': 4,
            'delta': -600.0, 'se_delta': 100.0, 'z_score': -6.0, 'ci80': [-750.0, -450.0], 'dd_diff': 600.0,
        })
        self.assertEqual(st_thin, 'RUNNING')

        # Kill by z < -1.5 with n_disagreed >= 12
        st_kz, r_kz = T.evaluate_challenger_status({
            'n_disagreed': 12, 'n_sessions': 6, 'n_disagreed_sessions': 5,
            'delta': -400.0, 'se_delta': 200.0, 'z_score': -2.0, 'ci80': [-650.0, -150.0], 'dd_diff': 100.0,
        })
        self.assertEqual(st_kz, 'KILL')
        self.assertEqual(r_kz, 'DELTA_LT_NEG_1_5_SIGMA')

        # Kill by DD worse by > $500 with n_disagreed >= 12
        st_kdd, r_kdd = T.evaluate_challenger_status({
            'n_disagreed': 12, 'n_sessions': 6, 'n_disagreed_sessions': 5,
            'delta': 50.0, 'se_delta': 200.0, 'z_score': 0.25, 'ci80': [-200.0, 300.0], 'dd_diff': 550.0,
        })
        self.assertEqual(st_kdd, 'KILL')
        self.assertEqual(r_kdd, 'DD_WORSE_GT_500')

        # Promote gate: needs >= 25 disagreed, >= 15 sessions, delta > 0, ci80[0] > 0, dd_diff <= 0
        st_no_sess, _ = T.evaluate_challenger_status({
            'n_disagreed': 26, 'n_sessions': 14, 'n_disagreed_sessions': 10,
            'delta': 800.0, 'se_delta': 200.0, 'z_score': 4.0, 'ci80': [500.0, 1100.0], 'dd_diff': -100.0,
        })
        self.assertEqual(st_no_sess, 'RUNNING')

        st_no_ci, _ = T.evaluate_challenger_status({
            'n_disagreed': 26, 'n_sessions': 15, 'n_disagreed_sessions': 10,
            'delta': 200.0, 'se_delta': 200.0, 'z_score': 1.0, 'ci80': [-50.0, 450.0], 'dd_diff': -10.0,
        })
        self.assertEqual(st_no_ci, 'RUNNING')

        st_no_dd, _ = T.evaluate_challenger_status({
            'n_disagreed': 26, 'n_sessions': 15, 'n_disagreed_sessions': 10,
            'delta': 500.0, 'se_delta': 150.0, 'z_score': 3.3, 'ci80': [300.0, 700.0], 'dd_diff': 50.0,
        })
        self.assertEqual(st_no_dd, 'RUNNING')

        st_prom, r_prom = T.evaluate_challenger_status({
            'n_disagreed': 25, 'n_sessions': 15, 'n_disagreed_sessions': 10,
            'delta': 500.0, 'se_delta': 150.0, 'z_score': 3.3, 'ci80': [300.0, 700.0], 'dd_diff': 0.0,
        })
        self.assertEqual(st_prom, 'PROMOTE_READY')
        self.assertEqual(r_prom, 'BEATS_B0_FORWARD')

    def test_tier_rule_causality_and_lookahead_poison(self):
        days = pd.bdate_range('2026-10-01', periods=10).strftime('%Y-%m-%d').tolist()
        base = []
        for d in days[:9]:
            # Unit A: steady small wins and tiny losses -> Tier 1 (prop_ready)
            base.append((d, '09:35', '09:45', 80.0, 'A|LONG|RTH', 0.7))
            base.append((d, '10:35', '10:45', -50.0, 'A|LONG|RTH', 0.7))
            # Unit B: net positive, but huge losses > $400 -> Tier 2 (sim1_only)
            base.append((d, '09:35', '09:50', 600.0, 'B|LONG|RTH', 0.7))
            base.append((d, '10:35', '10:50', -450.0, 'B|LONG|RTH', 0.7))
            # Unit C: net negative -> Tier 3 (quarantine)
            base.append((d, '09:35', '09:45', -100.0, 'C|LONG|RTH', 0.7))

        df_clean = _make_fire_df(base + [
            (days[9], '09:35', '09:45', 50.0, 'A|LONG|RTH', 0.7),
            (days[9], '09:35', '09:45', 50.0, 'B|LONG|RTH', 0.7),
            (days[9], '09:35', '09:45', 50.0, 'C|LONG|RTH', 0.7),
        ])
        # Poison day 9 & unclosed day 8 (exit on day 9 11:00 > day 9 09:25)
        poison_specs = list(base)
        poison_specs[0] = (days[0], '09:35', '09:45', 80.0, 'A|LONG|RTH', 0.7)
        # Replace last day 8 fire of Unit A with huge unclosed loss exiting AFTER day 9 09:25
        poison_specs[-3] = (days[8], '15:50', '09:25', -5000.0, 'A|LONG|RTH', 0.7)  # wait: exit_abs on days[9] 10:00!
        df_poison = _make_fire_df(poison_specs + [
            (days[9], '09:35', '09:45', -99999.0, 'A|LONG|RTH', 0.7),
            (days[9], '09:35', '09:45', -99999.0, 'B|LONG|RTH', 0.7),
            (days[9], '09:35', '09:45', 99999.0, 'C|LONG|RTH', 0.7),
        ])
        df_poison.loc[(df_poison['eff_session_date'] == days[8]) & (df_poison['unit_dir'] == 'A|LONG|RTH'), 'exit_abs'] = pd.Timestamp(f'{days[9]} 10:00:00')

        st1 = T.compute_causal_unit_stats_by_day(df_clean, days)
        st2 = T.compute_causal_unit_stats_by_day(df_poison, days)

        # Days 0..8 must be bit-for-bit identical despite poisoned day 9
        for d in days[:8]:
            for u in ('A|LONG|RTH', 'B|LONG|RTH', 'C|LONG|RTH'):
                self.assertEqual(st1[(u, d)], st2[(u, d)])

        # On day 8 (after 8 prior closed days), verify Tier 1 / 2 / 3 assignments
        self.assertEqual(st1[('A|LONG|RTH', days[8])]['tier'], 1)
        self.assertEqual(st1[('B|LONG|RTH', days[8])]['tier'], 2)
        self.assertEqual(st1[('C|LONG|RTH', days[8])]['tier'], 3)

        # Verify B2 excludes Tier 2 unit B while B1 keeps it on day 8
        m_b1 = T.simulate_book(df_clean, days, {'day_switch': 's2_zero_tuition', 'prop_risk_limit': None, 'intraday_brake': None, 'dll': None}, st1)
        m_b2 = T.simulate_book(df_clean, days, {'day_switch': 's2_zero_tuition', 'prop_risk_limit': 400.0, 'intraday_brake': None, 'dll': None}, st1)
        idx_b_d8 = df_clean.index[(df_clean['eff_session_date'] == days[8]) & (df_clean['unit_dir'] == 'B|LONG|RTH')]
        self.assertTrue(bool(m_b1[idx_b_d8].all()))
        self.assertFalse(bool(m_b2[idx_b_d8].any()))

    def test_one_in_one_out_and_kill_autopsy_queue(self):
        qcfg = {
            'default_slots': {
                'B3': {'id': 'e1_allclear_q060', 'name': 'B0 + E1', 'layer_type': 'env_gate', 'replaces_layer': 'env_gate', 'params': {'q_clear': 0.60}},
                'B4': {'id': 'refire_cd', 'name': 'B0 + Cooldown', 'layer_type': 'refire_cooldown', 'replaces_layer': 'refire_cooldown', 'params': {'min_unit_samples': 10}},
            },
            'queue': [
                {'id': 'next_idea_1', 'name': 'Next Queued Idea', 'layer_type': 'env_gate', 'replaces_layer': 'env_gate', 'params': {'q_clear': 0.50}},
            ],
        }
        state = T.init_or_load_state(state_path='/tmp/nonexistent_tournament_state_test.json', queue_cfg=qcfg, persist=False)
        # Promote B3 -> replaces env_gate on champion, pulls next_idea_1 into B3, resets B4 clock
        state, promo = T.apply_promotion(state, 'B3', '2026-12-18', queue_cfg=qcfg)
        self.assertEqual(promo['promoted_id'], 'e1_allclear_q060')
        self.assertIsNotNone(state['champion']['env_gate'])
        self.assertIsNone(state['champion']['refire_cooldown'])
        self.assertEqual(T._active_layer_count(state['champion']), 3)
        self.assertEqual(state['slots']['B3']['challenger']['id'], 'next_idea_1')
        self.assertEqual(state['slots']['B3']['slot_start_date'], '2026-12-21')  # skips weekend
        self.assertEqual(state['slots']['B4']['slot_start_date'], '2026-12-21')

        # Promote B4 (replaces_layer='refire_cooldown') -> ONE-IN-ONE-OUT removes old env_gate layer! Queue now empty -> slot OPEN
        state, promo2 = T.apply_promotion(state, 'B4', '2026-12-28', queue_cfg=qcfg)
        self.assertIsNone(state['champion']['env_gate'])
        self.assertIsNotNone(state['champion']['refire_cooldown'])
        self.assertEqual(T._active_layer_count(state['champion']), 3)
        self.assertEqual(state['slots']['B4']['status'], 'OPEN')
        self.assertIsNone(state['slots']['B4']['challenger'])

        # Kill autopsy on B3 frees slot (OPEN since queue empty) and logs autopsy
        autopsy = T.process_kill_autopsy(
            state, 'B3',
            {'n_disagreed': 13, 'delta': -450.0, 'z_score': -1.9, 'ci80': [-700.0, -200.0], 'status_reason': 'DELTA_LT_NEG_1_5_SIGMA'},
            {'max_trailing_dd': 300.0}, {'max_trailing_dd': 500.0, 'prop_score': -1200.0},
            '2026-12-30', queue_cfg=qcfg,
        )
        self.assertEqual(autopsy['challenger_id'], 'next_idea_1')
        self.assertEqual(len(state['autopsies']), 1)
        self.assertEqual(state['slots']['B3']['status'], 'OPEN')

    def test_dll_and_refire_cooldown_and_replay_isolation(self):
        # Hand-worked DLL & cooldown:
        # Prior day gives causal hold duration = 20 min.
        # On 2026-11-27: fire 1 (09:35..09:45, -$600), fire 2 (09:40..09:50, -$500), fire 3 (10:00..10:05, -$100).
        # At 09:40, fire 1 hasn't closed yet -> DLL NOT tripped yet; fire 2 IS skipped by cooldown in B4 (5m < 20m)!
        # At 10:00, both fire 1 & 2 closed in B0 (-$1,100 <= -$1,000) -> DLL blocks fire 3 in B0, but B4 only took fire 1 (-$600 > -$1,000) so B4 takes fire 3!
        df = _make_fire_df([
            ('2026-11-24', '09:35', '09:55', 50.0, 'U|LONG|RTH', 0.8),
            ('2026-11-27', '09:35', '09:45', -600.0, 'U|LONG|RTH', 0.8),
            ('2026-11-27', '09:40', '09:50', -500.0, 'U|LONG|RTH', 0.8),
            ('2026-11-27', '10:00', '10:05', -100.0, 'U|LONG|RTH', 0.8),
        ])
        days = ['2026-11-24', '2026-11-27']
        st = T.compute_causal_unit_stats_by_day(df, days)
        self.assertAlmostEqual(st[('U|LONG|RTH', '2026-11-27')]['cooldown_min'], 20.0, places=2)

        m_b0 = T.simulate_book(df, days, {'day_switch': 'none', 'intraday_brake': None, 'dll': 1000.0}, st)
        m_b4 = T.simulate_book(df, days, {'day_switch': 'none', 'intraday_brake': None, 'refire_cooldown': {'min_unit_samples': 1}, 'dll': 1000.0}, st)
        self.assertEqual(m_b0[1:].tolist(), [True, True, False])   # fire 3 blocked by $1k DLL
        self.assertEqual(m_b4[1:].tolist(), [True, False, True])   # fire 2 blocked by 20m cooldown; fire 3 taken!

        # Replay data (< 2026-11-26) with massive losses must NEVER trigger kill in forward challenger evaluation
        rep_specs = []
        for i, d in enumerate(pd.bdate_range('2026-10-01', periods=20).strftime('%Y-%m-%d').tolist()):
            rep_specs.append((d, '09:35', '09:40', -200.0, 'U|LONG|RTH', 0.8))
            rep_specs.append((d, '09:42', '09:47', -200.0, 'U|LONG|RTH', 0.8))
        df_rep = _make_fire_df(rep_specs)
        qcfg = T.load_queue_config()
        state = T.init_or_load_state(state_path='/tmp/nonexistent_tournament_state_test2.json', queue_cfg=qcfg, persist=False)
        res = T.run_tournament_from_frames(df_rep, state, queue_cfg=qcfg, forward_start='2026-11-26', apply_kills=True)
        self.assertEqual(len(res['autopsies']), 0)
        for ch in res['challengers']:
            self.assertEqual(ch['status'], 'RUNNING')
            self.assertEqual(ch['forward']['n_disagreed'], 0)


if __name__ == '__main__':
    unittest.main()
