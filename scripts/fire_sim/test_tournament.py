"""Unit tests for tournament.py v2 (J103 + J106):
- Reason codes + cascade flag + compact disagreement details
- Tightened promote rule (n_disagreed_sessions >= 10, jackknife, Holm across concurrent challengers)
- B_RAND reproducibility & per-unit take-rate parity
- B_PROP_EVAL ($2k EOD trailing DD / $3k target) bust & pass logic
- B0 Sim1 exemption/demotion parity (AMT_TELL_* EXEMPT_FROZEN under DLL, VACUUM_EXP_* DEMOTED, blind masked)
- Tier causality & poison, 4-slot init & placeholder queue skipping, one-in-one-out
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import tournament as T  # noqa: E402


def _make_fire_df(specs):
    """Build synthetic fire DataFrame from list of tuples:
    (date, f_hm, e_hm, y, unit_dir, env_pct[, setup_type[, sig_class_mix[, mae_pts]]]).
    """
    rows = []
    for idx, sp in enumerate(specs, start=1):
        d, f_hm, e_hm, y, udir, ep = sp[:6]
        stype = sp[6] if len(sp) > 6 else ('PD_VAH_FADE_SHORT' if '|SHORT|' in udir else 'PD_VAL_FADE_LONG')
        scls = sp[7] if len(sp) > 7 else ('FAIR-FIGHT' if y < 0 else 'WORKED')
        mae_pts = float(sp[8]) if len(sp) > 8 else 0.0
        sess = 'RTH' if udir.endswith('|RTH') else 'GLX'
        rows.append({
            'id': idx,
            'eff_session_date': d,
            'session_date': d,
            'trade_date': d,
            'sess': sess,
            'style_group': 'FADE',
            'unit_dir': udir,
            'setup_type': stype,
            'fired_ts': pd.Timestamp(f'{d} {f_hm}:00'),
            'exit_abs': pd.Timestamp(f'{d} {e_hm}:00'),
            'y': float(y),
            'env_pct': float(ep),
            'sig_class_mix': scls,
            'mae_pts_LIVE': mae_pts,
        })
    return pd.DataFrame(rows).sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)


class TestTournamentV2(unittest.TestCase):
    def test_disagreed_fire_pairing_ignores_agreed_fires(self):
        df = _make_fire_df([
            ('2026-11-27', '09:35', '09:40', 900.0, 'U|LONG|RTH', 0.8),
            ('2026-11-27', '10:00', '10:05', 100.0, 'U|LONG|RTH', 0.8),
            ('2026-11-30', '09:35', '09:40', -900.0, 'U|LONG|RTH', 0.8),
            ('2026-11-30', '10:00', '10:05', -60.0, 'U|LONG|RTH', 0.8),
        ])
        mask_champ = np.array([True, False, True, True], dtype=bool)
        mask_chal = np.array([True, True, True, False], dtype=bool)
        comp = T.score_challenger_vs_champion(df, mask_chal, mask_champ, champ_dd=200.0, chal_dd=150.0)
        self.assertEqual(comp['n_disagreed'], 2)
        self.assertEqual(comp['n_disagreed_sessions'], 2)
        self.assertAlmostEqual(comp['delta'], 160.0, places=6)
        self.assertEqual(comp['dd_diff'], -50.0)
        self.assertIsNotNone(comp['ci80'])
        self.assertAlmostEqual(comp['jackknife_delta'], 60.0, places=6)
        self.assertTrue(comp['jackknife_pass'])

    def test_direction_split_on_disagreed_delta(self):
        # challenger skips a -$300 fire on an up day and a +$200 fire on a down day: delta up +300, down -200 -> fails
        df = _make_fire_df([
            ('2026-11-23', '09:35', '09:40', -300.0, 'U|LONG|RTH', 0.8),
            ('2026-11-24', '09:35', '09:40', 200.0, 'U|LONG|RTH', 0.8),
            ('2026-11-25', '09:35', '09:40', 50.0, 'U|LONG|RTH', 0.8),
            ('2026-11-27', '09:35', '09:40', 10.0, 'U|LONG|RTH', 0.8),
        ])
        champ = np.array([True, True, True, True]); chal = np.array([False, False, True, True])
        moves = {'2026-11-23': 120.0, '2026-11-24': -80.0, '2026-11-25': 30.0, '2026-11-27': -10.0}
        comp = T.score_challenger_vs_champion(df, chal, champ, 0.0, 0.0, nq_moves=moves)
        self.assertEqual(comp['up_down_delta']['up_total'], 300.0)
        self.assertEqual(comp['up_down_delta']['down_total'], -200.0)
        self.assertFalse(comp['passes_both_directions'])
        self.assertIsNone(T.score_challenger_vs_champion(df, chal, champ, 0.0, 0.0)['passes_both_directions'])

    def test_tightened_promote_rule_jackknife_and_holm(self):
        # 1. Fails when n_disagreed_sessions < 10 (even if 9 disagreed days & great CI80)
        st_few_days, _ = T.evaluate_challenger_status({
            'n_disagreed': 26, 'n_sessions': 15, 'n_disagreed_sessions': 9,
            'delta': 800.0, 'se_delta': 150.0, 'z_score': 5.3, 'ci80': [600.0, 1000.0],
            'dd_diff': -50.0, 'jackknife_delta': 500.0, 'jackknife_pass': True, 'holm_pass': True,
        })
        self.assertEqual(st_few_days, 'RUNNING')

        # 2. Fails when jackknife_pass is False (one lucky day accounts for all gains)
        st_jk, _ = T.evaluate_challenger_status({
            'n_disagreed': 26, 'n_sessions': 15, 'n_disagreed_sessions': 10,
            'delta': 800.0, 'se_delta': 150.0, 'z_score': 5.3, 'ci80': [200.0, 1200.0],
            'dd_diff': 0.0, 'jackknife_delta': -100.0, 'jackknife_pass': False, 'holm_pass': True,
        })
        self.assertEqual(st_jk, 'RUNNING')

        # 3. Holm step-down across 4 concurrent challengers: p_boot=0.04 passes alpha=0.10 individually
        #    but fails Holm threshold 0.10/4 = 0.025 (p_holm = 0.16 > 0.10)
        comps = [
            {'n_disagreed': 30, 'n_sessions': 16, 'n_disagreed_sessions': 12, 'delta': 500.0, 'z_score': 2.0,
             'ci80': [50.0, 950.0], 'dd_diff': 0.0, 'jackknife_delta': 250.0, 'jackknife_pass': True, 'p_boot': 0.04},
            {'n_disagreed': 30, 'n_sessions': 16, 'n_disagreed_sessions': 12, 'delta': 100.0, 'z_score': 0.5,
             'ci80': [-100.0, 300.0], 'dd_diff': 0.0, 'jackknife_delta': 10.0, 'jackknife_pass': True, 'p_boot': 0.30},
            {'n_disagreed': 30, 'n_sessions': 16, 'n_disagreed_sessions': 12, 'delta': -50.0, 'z_score': -0.2,
             'ci80': [-300.0, 200.0], 'dd_diff': 0.0, 'jackknife_delta': -80.0, 'jackknife_pass': False, 'p_boot': 0.60},
            {'n_disagreed': 0, 'n_sessions': 16, 'n_disagreed_sessions': 0, 'delta': 0.0, 'z_score': None,
             'ci80': None, 'dd_diff': 0.0, 'jackknife_delta': None, 'jackknife_pass': False, 'p_boot': None},
        ]
        T.apply_holm_stepdown(comps, alpha=0.10)
        self.assertAlmostEqual(comps[0]['p_holm'], 0.16, places=4)
        self.assertFalse(comps[0]['holm_pass'])
        self.assertEqual(T.evaluate_challenger_status(comps[0])[0], 'RUNNING')

        # 4. Strong p_boot=0.01 passes Holm (4 * 0.01 = 0.04 <= 0.10) and meets all thresholds -> PROMOTE_READY
        comps[0]['p_boot'] = 0.01
        T.apply_holm_stepdown(comps, alpha=0.10)
        self.assertTrue(comps[0]['holm_pass'])
        # 4b. E1 direction check (decision alpha_gate_up_down_split_20261127): no split -> not promoted; one side <= 0 -> not promoted
        comps[0]['passes_both_directions'] = None
        self.assertEqual(T.evaluate_challenger_status(comps[0]), ('RUNNING', 'DIRECTION_CHECK_MISSING'))
        comps[0]['passes_both_directions'] = False
        self.assertEqual(T.evaluate_challenger_status(comps[0]), ('RUNNING', 'FAILS_UP_OR_DOWN_DAYS'))
        comps[0]['passes_both_directions'] = True
        st_ok, reason_ok = T.evaluate_challenger_status(comps[0])
        self.assertEqual(st_ok, 'PROMOTE_READY')
        self.assertEqual(reason_ok, 'BEATS_B0_FORWARD')

        # 5. Kill thresholds unchanged
        st_kz, r_kz = T.evaluate_challenger_status({
            'n_disagreed': 12, 'n_sessions': 6, 'n_disagreed_sessions': 5,
            'delta': -400.0, 'se_delta': 200.0, 'z_score': -2.0, 'ci80': [-650.0, -150.0], 'dd_diff': 100.0,
        })
        self.assertEqual(st_kz, 'KILL')
        self.assertEqual(r_kz, 'DELTA_LT_NEG_1_5_SIGMA')

    def test_reason_codes_and_cascade_flag(self):
        # Session 1 (2026-11-24): prior day sets causal median hold = 20 min for U|LONG|RTH
        # Session 2 (2026-11-27):
        #   fire 1 (09:35..09:45, -$600, U|LONG|RTH, FAIR-FIGHT): both B0 and B4 take
        #   fire 2 (09:40..09:50, -$500, U|LONG|RTH, RUN_OVER): B0 takes, B4 skips -> REFIRE_COOLDOWN (cascade=False)
        #   fire 3 (10:00..10:05, +$120, V|LONG|RTH, WORKED): B0 hit DLL (-1100 <= -1000) -> DLL_1K, B4 takes -> TAKEN (cascade=True!)
        #   fire 4 (10:10..10:15, +$80, U|LONG|RTH, WORKED): B0 has U off-for-day -> OFF_FOR_DAY, B4 had U at only 1 loss -> TAKEN (cascade=True!)
        df = _make_fire_df([
            ('2026-11-24', '09:35', '09:55', 50.0, 'U|LONG|RTH', 0.8),
            ('2026-11-27', '09:35', '09:45', -600.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'FAIR-FIGHT'),
            ('2026-11-27', '09:40', '09:50', -500.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'RUN_OVER'),
            ('2026-11-27', '10:00', '10:05', 120.0, 'V|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'WORKED'),
            ('2026-11-27', '10:10', '10:15', 80.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'WORKED'),
        ])
        days = ['2026-11-24', '2026-11-27']
        st = T.compute_causal_unit_stats_by_day(df, days)
        b0_spec = {'day_switch': 'none', 'intraday_brake': 'off_for_day', 'dll': 1000.0}
        b4_spec = {'day_switch': 'none', 'intraday_brake': 'off_for_day', 'refire_cooldown': {'min_unit_samples': 1}, 'dll': 1000.0}
        b3_spec = {'day_switch': 'none', 'intraday_brake': 'none', 'dll': 1000.0}

        m0, r0 = T.simulate_book(df, days, b0_spec, st, return_reasons=True)
        m4, r4 = T.simulate_book(df, days, b4_spec, st, return_reasons=True)

        self.assertEqual(r0[1:].tolist(), ['TAKEN', 'TAKEN', 'DLL_1K', 'OFF_FOR_DAY'])
        self.assertEqual(r4[1:].tolist(), ['TAKEN', 'REFIRE_COOLDOWN', 'TAKEN', 'TAKEN'])
        self.assertEqual(m4[1:].tolist(), [True, False, True, True])

        t2i = {'PD_VAL_FADE_LONG': 0}
        u2i = {'U|LONG|RTH': 0, 'V|LONG|RTH': 1}
        det = T.build_disagreement_detail(
            df, m4, m0, r4, r0, b0_spec, b4_spec, t2i, u2i, inline_last_n_sessions=20, include_fires=True
        )
        self.assertEqual(len(det['fires']), 3)
        # Fire 2: B0 TAKEN -> B4 REFIRE_COOLDOWN, cascade=0, delta = +500
        self.assertEqual(det['fires'][0][5], T.REASON_TO_IDX['TAKEN'])
        self.assertEqual(det['fires'][0][6], T.REASON_TO_IDX['REFIRE_COOLDOWN'])
        self.assertEqual(det['fires'][0][7], 0)
        self.assertAlmostEqual(det['fires'][0][9], 500.0)
        # Fire 3: B0 DLL_1K -> B4 TAKEN, cascade=1, delta = +120, cum_delta = +620
        self.assertEqual(det['fires'][1][5], T.REASON_TO_IDX['DLL_1K'])
        self.assertEqual(det['fires'][1][6], T.REASON_TO_IDX['TAKEN'])
        self.assertEqual(det['fires'][1][7], 1)
        self.assertAlmostEqual(det['fires'][1][9], 120.0)
        self.assertAlmostEqual(det['fires'][1][10], 620.0)
        # Fire 4: B0 OFF_FOR_DAY -> B4 TAKEN (both share off_for_day -> cascade=1!), delta = +80, cum_delta = +700
        self.assertEqual(det['fires'][2][5], T.REASON_TO_IDX['OFF_FOR_DAY'])
        self.assertEqual(det['fires'][2][6], T.REASON_TO_IDX['TAKEN'])
        self.assertEqual(det['fires'][2][7], 1)
        self.assertAlmostEqual(det['fires'][2][9], 80.0)
        self.assertAlmostEqual(det['fires'][2][10], 700.0)

        # Replay mode never includes fire rows
        det_rep = T.build_disagreement_detail(
            df, m4, m0, r4, r0, b0_spec, b4_spec, t2i, u2i, inline_last_n_sessions=0, include_fires=False
        )
        self.assertEqual(det_rep['fires'], [])
        self.assertGreater(len(det_rep['by_unit']), 0)
        self.assertGreater(len(det_rep['by_reason']), 0)

        # Direct OFF_FOR_DAY disagreement in B3 (different intraday_brake) is NOT cascade
        self.assertFalse(T.is_cascade_disagreement('OFF_FOR_DAY', 'TAKEN', b0_spec, b3_spec))

        # Test ZERO_TUITION_BENCH, PROP_RISK_CAP, DAY_BENCHED, E1_WAIT reason codes
        e1_days = pd.bdate_range('2026-10-01', periods=7).strftime('%Y-%m-%d').tolist()
        e1_specs = [(d, '09:35', '09:40', -200.0, 'U|LONG|RTH', 0.8) for d in e1_days[:5]]
        e1_specs.append((e1_days[5], '09:35', '09:40', 300.0, 'U|LONG|RTH', 0.8))  # earned? let's check E1_WAIT via env_pct=0.2
        e1_df = _make_fire_df(e1_specs + [(e1_days[6], '09:35', '09:40', 100.0, 'U|LONG|RTH', 0.2)])
        e1_st = T.compute_causal_unit_stats_by_day(e1_df, e1_days)
        _, r_zt = T.simulate_book(e1_df, e1_days, {'day_switch': 's2_zero_tuition', 'intraday_brake': None, 'dll': None}, e1_st, return_reasons=True)
        self.assertEqual(r_zt[0], 'ZERO_TUITION_BENCH')
        _, r_p95 = T.simulate_book(e1_df, e1_days, {'day_switch': 'none', 'prop_risk_limit': 150.0, 'intraday_brake': None, 'dll': None}, e1_st, return_reasons=True)
        self.assertIn('PROP_RISK_CAP', r_p95.tolist())
        _, r_e1 = T.simulate_book(e1_df, e1_days, {'day_switch': 'none', 'env_gate': {'type': 'e1', 'q_clear': 0.6}, 'intraday_brake': None, 'dll': None}, e1_st, return_reasons=True)
        self.assertEqual(r_e1[-1], 'E1_WAIT')

    def test_b0_exemption_demotion_and_blind_parity(self):
        # Day 1..6: bench U|LONG|RTH via S2 (all losses), while AMT_TELL_LONG & VACUUM_EXP_LONG fire on Day 7
        days = pd.bdate_range('2026-10-01', periods=7).strftime('%Y-%m-%d').tolist()
        specs = []
        for d in days[:6]:
            specs.append((d, '09:35', '09:40', -200.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG'))
        # Day 7:
        #   1) U|LONG|RTH -> DAY_BENCHED
        #   2) AMT_TELL_SHORT (y=-1100) -> EXEMPT_FROZEN (taken! trips $1k DLL!)
        #   3) VACUUM_EXP_LONG -> DEMOTED (not taken in B0)
        #   4) VACUUM_EXP_TURN_LONG -> DEMOTED (not taken in B0)
        #   5) AMT_TELL_SHORT -> DLL_1K (blocked because the first tell realized -$1100 <= -$1000!)
        #   6) ODTE_ORB_LONG on 2026-11-26 -> MASKED_BLIND
        specs.extend([
            (days[6], '09:35', '09:40', 50.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG'),
            (days[6], '09:45', '09:50', -1100.0, 'AMT_TELL|SHORT|RTH', 0.8, 'AMT_TELL_SHORT'),   # (was AMT_TELL_LONG: tell LONG orders paused live since 2026-11-22 -> demoted)
            (days[6], '09:55', '10:00', 300.0, 'VACUUM_EXP|LONG|RTH', 0.8, 'VACUUM_EXP_LONG'),
            (days[6], '10:05', '10:10', 200.0, 'VACUUM_EXP|LONG|RTH', 0.8, 'VACUUM_EXP_TURN_LONG'),
            (days[6], '10:15', '10:20', 400.0, 'AMT_TELL|SHORT|RTH', 0.8, 'AMT_TELL_SHORT'),
            ('2026-11-26', '09:35', '09:40', 100.0, 'ODTE_ORB|LONG|RTH', 0.8, 'ODTE_ORB_LONG'),
        ])
        df = _make_fire_df(specs)
        all_days = sorted(df['eff_session_date'].unique().tolist())
        st = T.compute_causal_unit_stats_by_day(df, all_days)

        m0, r0 = T.simulate_book(df, all_days, T.DEFAULT_CHAMPION_SPEC, st, return_reasons=True)
        tail_reasons = r0[-6:].tolist()
        self.assertEqual(tail_reasons, ['DAY_BENCHED', 'EXEMPT_FROZEN', 'DEMOTED', 'DEMOTED', 'DLL_1K', 'MASKED_BLIND'])
        self.assertEqual(m0[-6:].tolist(), [False, True, False, False, False, False])
        self.assertTrue(T.is_demoted_setup('AMT_TELL_LONG'))   # live tell LONG pause parity (Opus 3-day review E2)
        self.assertFalse(T.is_demoted_setup('AMT_TELL_SHORT'))

        # B_ALLON with allow_demoted=True takes VACUUM_EXP_* (unless DLL tripped), still masks blind
        allon_spec = {
            'day_switch': 'none', 'intraday_brake': 'none', 'dll': 1000.0,
            'allow_demoted': True, 'exempt_frozen': False,
        }
        ma, ra = T.simulate_book(df, all_days, allon_spec, st, return_reasons=True)
        self.assertEqual(ra[-6:].tolist(), ['TAKEN', 'TAKEN', 'DLL_1K', 'DLL_1K', 'DLL_1K', 'MASKED_BLIND'])
        self.assertEqual(ma[-6:].tolist(), [True, True, False, False, False, False])

        # Phase 2 skip reason code test (v1 and v2 isolation)
        p2_spec = dict(T.DEFAULT_CHAMPION_SPEC, signal_skip={'model': 'p2_gbm'})
        p2_ids = {int(df.iloc[0]['id'])}
        mp2, rp2 = T.simulate_book(df, all_days, p2_spec, st, p2_skip_set=p2_ids, return_reasons=True)
        self.assertEqual(rp2[0], 'SIGNAL_SKIP_P2')
        self.assertFalse(bool(mp2[0]))

        p2_v2_spec = dict(T.DEFAULT_CHAMPION_SPEC, signal_skip={'model': 'p2_gbm_v2'})
        p2_v2_ids = {int(df.iloc[1]['id'])}
        mp2v2, rp2v2 = T.simulate_book(
            df, all_days, p2_v2_spec, st, p2_skip_set=p2_ids, p2_v2_skip_set=p2_v2_ids, return_reasons=True
        )
        self.assertTrue(bool(mp2v2[0]))
        self.assertEqual(rp2v2[1], 'SIGNAL_SKIP_P2')
        self.assertFalse(bool(mp2v2[1]))

        # Queue entry uses model p2_gbm_v2; unblocked (implemented: true) after Claude's J114 audit 2026-11-26
        qcfg = T.load_queue_config()
        p2_q = next(q for q in qcfg['queue'] if q['id'] == 'phase2_signal_skip_gbm')
        self.assertTrue(p2_q['implemented'])
        self.assertEqual(p2_q['params']['model'], 'p2_gbm_v2')

    def test_b_rand_reproducibility(self):
        days = pd.bdate_range('2026-10-01', periods=12).strftime('%Y-%m-%d').tolist()
        specs = []
        for idx, d in enumerate(days):
            specs.append((d, '09:35', '09:40', 100.0 if idx % 2 == 0 else -120.0, 'U|LONG|RTH', 0.8))
            specs.append((d, '10:35', '10:40', -80.0 if idx % 3 == 0 else 60.0, 'V|SHORT|GLX', 0.7))
        df = _make_fire_df(specs)
        rng_m = np.array([i % 2 == 0 for i in range(len(df))], dtype=bool)
        r1 = T.simulate_random_placebo(df, rng_m, n_seeds=200, seed_base=T.RAND_SEED)
        r2 = T.simulate_random_placebo(df, rng_m, n_seeds=200, seed_base=T.RAND_SEED)
        self.assertEqual(r1, r2)
        self.assertEqual(r1['trades'], int(rng_m.sum()))
        self.assertLessEqual(r1['net_p10'], r1['net'])
        self.assertLessEqual(r1['net'], r1['net_p90'])
        self.assertEqual(len(r1['curve']), len(days))

    def test_prop_eval_bust_and_pass_logic(self):
        # Attempt 1: Day 1 +$1,500 (EOD best=1500, floor=-500); Day 2 -$2,100 -> BUST in 2 days!
        # Attempt 2: Day 3 +$1,000; Day 4 +$2,200 (realized +3,200 >= 3,000) -> PASS in 2 days!
        # Attempt 3: Day 5 +$100 with intraday mae_pts_LIVE = 1100 ($2,200 adverse >= $2,000 DD) -> intraday BUST in 1 day!
        df = _make_fire_df([
            ('2026-10-01', '09:35', '09:40', 1500.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'WORKED', 50.0),
            ('2026-10-02', '09:35', '09:40', -2100.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'RUN_OVER', 1050.0),
            ('2026-10-05', '09:35', '09:40', 1000.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'WORKED', 50.0),
            ('2026-10-06', '09:35', '09:40', 2200.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'WORKED', 50.0),
            ('2026-10-07', '09:35', '09:40', 100.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG', 'WORKED', 1100.0),
        ])
        mask = np.ones(len(df), dtype=bool)
        pe = T.simulate_prop_eval(df, mask)
        self.assertEqual(pe['busts'], 2)
        self.assertEqual(pe['passes'], 1)
        self.assertEqual(pe['days_to_bust'], [2, 1])
        self.assertEqual(pe['days_to_pass'], [2])

    def test_tier_rule_causality_and_lookahead_poison(self):
        days = pd.bdate_range('2026-10-01', periods=10).strftime('%Y-%m-%d').tolist()
        base = []
        for d in days[:9]:
            base.append((d, '09:35', '09:45', 80.0, 'A|LONG|RTH', 0.7))
            base.append((d, '10:35', '10:45', -50.0, 'A|LONG|RTH', 0.7))
            base.append((d, '09:35', '09:50', 600.0, 'B|LONG|RTH', 0.7))
            base.append((d, '10:35', '10:50', -450.0, 'B|LONG|RTH', 0.7))
            base.append((d, '09:35', '09:45', -100.0, 'C|LONG|RTH', 0.7))

        df_clean = _make_fire_df(base + [
            (days[9], '09:35', '09:45', 50.0, 'A|LONG|RTH', 0.7),
            (days[9], '09:35', '09:45', 50.0, 'B|LONG|RTH', 0.7),
            (days[9], '09:35', '09:45', 50.0, 'C|LONG|RTH', 0.7),
        ])
        poison_specs = list(base)
        poison_specs[-3] = (days[8], '15:50', '09:25', -5000.0, 'A|LONG|RTH', 0.7)
        df_poison = _make_fire_df(poison_specs + [
            (days[9], '09:35', '09:45', -99999.0, 'A|LONG|RTH', 0.7),
            (days[9], '09:35', '09:45', -99999.0, 'B|LONG|RTH', 0.7),
            (days[9], '09:35', '09:45', 99999.0, 'C|LONG|RTH', 0.7),
        ])
        df_poison.loc[(df_poison['eff_session_date'] == days[8]) & (df_poison['unit_dir'] == 'A|LONG|RTH'), 'exit_abs'] = pd.Timestamp(f'{days[9]} 10:00:00')

        st1 = T.compute_causal_unit_stats_by_day(df_clean, days)
        st2 = T.compute_causal_unit_stats_by_day(df_poison, days)

        for d in days[:8]:
            for u in ('A|LONG|RTH', 'B|LONG|RTH', 'C|LONG|RTH'):
                self.assertEqual(st1[(u, d)], st2[(u, d)])

        self.assertEqual(st1[('A|LONG|RTH', days[8])]['tier'], 1)
        self.assertEqual(st1[('B|LONG|RTH', days[8])]['tier'], 2)
        self.assertEqual(st1[('C|LONG|RTH', days[8])]['tier'], 3)

        m_b1 = T.simulate_book(df_clean, days, {'day_switch': 's2_zero_tuition', 'prop_risk_limit': None, 'intraday_brake': None, 'dll': None}, st1)
        m_b2 = T.simulate_book(df_clean, days, {'day_switch': 's2_zero_tuition', 'prop_risk_limit': 400.0, 'intraday_brake': None, 'dll': None}, st1)
        idx_b_d8 = df_clean.index[(df_clean['eff_session_date'] == days[8]) & (df_clean['unit_dir'] == 'B|LONG|RTH')]
        self.assertTrue(bool(m_b1[idx_b_d8].all()))
        self.assertFalse(bool(m_b2[idx_b_d8].any()))

    def test_vix1d_standdown_gate_blocks_high_days_only(self):
        df = _make_fire_df([
            ('2026-11-27', '09:35', '09:40', -200.0, 'U|LONG|RTH', 0.8),
            ('2026-11-30', '09:35', '09:40', 150.0, 'U|LONG|RTH', 0.8),
        ])
        df['vix1d_high_latest'] = [1.0, 0.0]
        days = ['2026-11-27', '2026-11-30']
        st = T.compute_causal_unit_stats_by_day(df, days)
        spec = T.build_challenger_book_spec(T.DEFAULT_CHAMPION_SPEC, {'id': 'vx', 'name': 'vx', 'replaces_layer': 'env_gate', 'params': {'env_type': 'vix1d_standdown'}})
        base = dict(spec, day_switch='none')
        m, r = T.simulate_book(df, days, base, st, return_reasons=True)
        self.assertEqual(list(m), [False, True])
        self.assertEqual(r[0], 'REGIME_STANDDOWN')

    def test_tier_select_keeps_env_gates_j109(self):
        df = _make_fire_df([('2026-11-27', '09:35', '09:40', -200.0, 'U|LONG|RTH', 0.8)])
        days = ['2026-11-27']
        st = {('U|LONG|RTH', '2026-11-27'): {'tier': 1, 'p95_loss': 0.0, 'cooldown_min': 0.0}}
        base = dict(T.DEFAULT_CHAMPION_SPEC, day_switch='tier_select', intraday_brake='none', dll=None)
        df['vix1d_high_latest'] = [1.0]
        m, r = T.simulate_book(df, days, dict(base, env_gate={'type': 'vix1d_standdown'}), st, return_reasons=True)
        self.assertEqual((bool(m[0]), r[0]), (False, 'REGIME_STANDDOWN'))
        df['vix1d_high_latest'] = [0.0]
        df['env_pct'] = [0.2]
        m, r = T.simulate_book(df, days, dict(base, env_gate={'type': 'e1', 'q_clear': 0.6}), st, return_reasons=True)
        self.assertEqual((bool(m[0]), r[0]), (False, 'E1_WAIT'))
        df['env_pct'] = [0.9]
        m, r = T.simulate_book(df, days, dict(base, env_gate={'type': 'e1', 'q_clear': 0.6}), st, return_reasons=True)
        self.assertTrue(bool(m[0]))

    def test_b_rand_matches_b0_trade_count_j109(self):
        specs = []
        for i, d in enumerate(pd.bdate_range('2026-10-01', periods=10).strftime('%Y-%m-%d')):
            n = 1 if i % 2 else 5   # uneven fires per day: truncation used to drop trades
            for j in range(n):
                specs.append((d, f'10:{10 + j:02d}', f'10:{15 + j:02d}', 10.0 * (j + 1), 'U|LONG|RTH', 0.8))
        df = _make_fire_df(specs)
        m0 = np.zeros(len(df), dtype=bool)
        first_day = df['eff_session_date'].astype(str).values == df['eff_session_date'].astype(str).iloc[0]
        m0[first_day] = True   # B0 takes all 5 fires of one day
        out = T.simulate_random_placebo(df, m0, n_seeds=50, seed_base=7)
        self.assertEqual(out['trades'], int(m0.sum()))

    def test_4_slots_and_placeholder_queue_and_one_in_one_out(self):
        qcfg = T.load_queue_config()
        state = T.init_or_load_state(state_path='/tmp/nonexistent_tournament_v2_state.json', queue_cfg=qcfg, persist=False)
        self.assertEqual(tuple(state['slots'].keys()), T.ACTIVE_SLOTS)   # B2..B8 (B6 / B7 Amendments 6 / 7, B8 Amendment 9 on 2026-12-04)
        self.assertEqual(tuple(state['slots'].keys()), ('B2', 'B3', 'B4', 'B5', 'B6', 'B7', 'B8'))
        self.assertEqual(state['slots']['B8']['challenger']['id'], 'quiet_wakeup_ride')
        self.assertEqual(state['slots']['B8']['clock'], 'slow')
        self.assertEqual(state['slots']['B2']['clock'], 'fast')
        self.assertEqual(state['slots']['B5']['challenger']['id'], 'vix1d_regime_standdown')   # Amendment 4

        # Amendment 6 queue: tier_select (fast), phase2 (blocked until v2 refit), bar_duration (slow); E1 parked.
        # Promote the stand-down (slow slot) -> pulls the slow-clock bar_duration first
        state, promo = T.apply_promotion(state, 'B5', '2026-12-18', queue_cfg=qcfg)
        self.assertEqual(promo['promoted_id'], 'vix1d_regime_standdown')
        self.assertEqual(state['champion']['env_gate'], {'type': 'vix1d_standdown'})
        self.assertEqual(state['slots']['B5']['challenger']['id'], 'bar_duration_large_trade')

        # Promote bar_duration -> signal_skip layer; next slow-clock pull = C2 mechanics_dims (Amendment 8, 2026-11-27)
        state, promo2 = T.apply_promotion(state, 'B5', '2026-12-28', queue_cfg=qcfg)
        self.assertEqual(promo2['promoted_id'], 'bar_duration_large_trade')
        self.assertEqual(state['champion']['signal_skip']['model'], 'bar_duration_stress')
        self.assertEqual(state['slots']['B5']['challenger']['id'], 'low_participation_velocity_fade_skip')

        # Promote C2 -> replaces the signal_skip layer (one-in-one-out); next slow pull = s2_no_earnback_lowrate (queued 2026-11-30, row 217)
        state, promo2b = T.apply_promotion(state, 'B5', '2027-01-04', queue_cfg=qcfg)
        self.assertEqual(promo2b['promoted_id'], 'low_participation_velocity_fade_skip')
        self.assertEqual(state['champion']['signal_skip']['model'], 'mechanics_dims')
        self.assertEqual(state['slots']['B5']['challenger']['id'], 's2_no_earnback_lowrate')

        # Promote it -> day switch replaced; no implemented slow item left (grind_up_candidate implemented=false) -> falls back to tier_select
        state, promo2c = T.apply_promotion(state, 'B5', '2027-01-06', queue_cfg=qcfg)
        self.assertEqual(promo2c['promoted_id'], 's2_no_earnback_lowrate')
        self.assertEqual(state['champion']['day_switch'], 's2_no_earnback_lowrate')
        self.assertEqual(state['slots']['B5']['challenger']['id'], 'tier_select_slow_units')

        # Promote tier_select -> day switch replaced; pulls phase2 (p2_gbm_v2, unblocked after the J114 audit)
        state, promo3 = T.apply_promotion(state, 'B5', '2027-01-08', queue_cfg=qcfg)
        self.assertEqual(promo3['promoted_id'], 'tier_select_slow_units')
        self.assertEqual(state['champion']['day_switch'], 'tier_select')
        self.assertEqual(state['slots']['B5']['challenger']['id'], 'phase2_signal_skip_gbm')

        # Promote phase2 v2 -> signal_skip = p2_gbm_v2; queue exhausted (E1 parked) -> slot OPEN
        state, promo4 = T.apply_promotion(state, 'B5', '2027-01-20', queue_cfg=qcfg)
        self.assertEqual(promo4['promoted_id'], 'phase2_signal_skip_gbm')
        self.assertEqual(state['champion']['signal_skip']['model'], 'p2_gbm_v2')
        # complexity cap: env_gate / refire_cooldown / signal_skip share ONE layer, so each later filter replaced the earlier one
        self.assertIsNone(state['champion']['env_gate'])
        self.assertEqual(state['champion']['signal_skip']['model'], 'p2_gbm_v2')
        self.assertEqual(state['slots']['B5']['status'], 'OPEN')
        self.assertIsNone(state['slots']['B5']['challenger'])

        # Replay isolation
        rep_specs = []
        for d in pd.bdate_range('2026-10-01', periods=20).strftime('%Y-%m-%d').tolist():
            rep_specs.append((d, '09:35', '09:40', -200.0, 'U|LONG|RTH', 0.8))
            rep_specs.append((d, '09:42', '09:47', -200.0, 'U|LONG|RTH', 0.8))
        df_rep = _make_fire_df(rep_specs)
        state2 = T.init_or_load_state(state_path='/tmp/nonexistent_tournament_v2_state2.json', queue_cfg=qcfg, persist=False)
        res = T.run_tournament_from_frames(df_rep, state2, queue_cfg=qcfg, forward_start='2026-11-26', apply_kills=True, n_rand_seeds=20)
        self.assertEqual(len(res['autopsies']), 0)
        # 2026-12-04: B2-B6 + B8 run (B7 Swing10 stays blind until its day-40 checkpoint, Amendment 7, so it is left out of challengers)
        self.assertEqual(len(res['challengers']), len(T.ACTIVE_SLOTS) - 1)
        self.assertEqual(sorted(c['slot'] for c in res['challengers']), ['B2', 'B3', 'B4', 'B5', 'B6', 'B8'])
        # tier_select + phase2 v2 + bar_duration + C2 mechanics_dims + s2_no_earnback_lowrate (grind_up_candidate implemented=false; E1 parked)
        self.assertEqual(res['queueRemaining'], 5)
        self.assertEqual(res['queuePlaceholders'], 1)   # grind_up_candidate (implemented=false since 2026-11-30)
        for ch in res['challengers']:
            self.assertEqual(ch['status'], 'RUNNING')
            self.assertEqual(ch['forward']['n_disagreed'], 0)

    def test_bar_duration_stress_challenger_reason_and_exemption(self):
        df = _make_fire_df([
            ('2026-11-27', '09:35', '09:40', -200.0, 'U|LONG|RTH', 0.8, 'PD_VAL_FADE_LONG'),
            ('2026-11-27', '10:00', '10:05', 150.0, 'AMT_TELL|SHORT|RTH', 0.8, 'AMT_TELL_SHORT'),
        ])
        df['dur_min30_z'] = [-2.0, -2.0]
        df['big_print_share5_z'] = [1.5, 1.5]
        df['dur_z'] = [-1.8, -1.8]
        df['dur_accel_3'] = [-0.5, -0.5]
        df['dur_accel_6'] = [-0.5, -0.5]
        df['big_print_share15_z'] = [1.5, 1.5]
        qcfg = T.load_queue_config()
        bd_cfg = next(q for q in qcfg['queue'] if q['id'] == 'bar_duration_large_trade')
        spec = T.build_challenger_book_spec(T.DEFAULT_CHAMPION_SPEC, bd_cfg)
        self.assertEqual(spec['signal_skip']['model'], 'bar_duration_stress')
        st = T.compute_causal_unit_stats_by_day(df, ['2026-11-27'])
        m, r = T.simulate_book(df, ['2026-11-27'], spec, st, return_reasons=True)
        # First row is a FADE skipped by SIGNAL_SKIP_BAR_DUR; second row is AMT_TELL_SHORT (EXEMPT_FROZEN)
        self.assertFalse(bool(m[0]))
        self.assertEqual(r[0], 'SIGNAL_SKIP_BAR_DUR')
        self.assertTrue(bool(m[1]))
        self.assertEqual(r[1], 'EXEMPT_FROZEN')


class TestMechanicsLeads20261127(unittest.TestCase):
    def test_mechanics_dims_skip_set_and_bar_dur_session_filter(self):
        """C2 mechanics_dims skip set (prereg docs/MECHANICS_LEADS_TOURNAMENT_PREREG_20261127.md) and the bar-duration gate's session filter."""
        import tempfile
        import bar_duration_features as BDF
        fires = pd.DataFrame({'id': [1, 2, 3, 4, 5], 'style_group': ['FADE', 'FADE', 'CONT', 'FADE', 'FADE']})
        dims = pd.DataFrame({'id': [1, 2, 3, 4], 'sess': ['RTH', 'GLX', 'RTH', 'RTH'],
                             'volume_rel_z': ['VOL_LOW_LT_N05', 'VOL_NORMAL', 'VOL_LOW_LT_N05', 'UNKNOWN'],
                             'velocity_30m_z': ['VEL_NORMAL', 'VEL_LOW_LT_N05', 'VEL_LOW_LT_N05', 'VEL_NORMAL']})
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, 'd.parquet'); dims.to_parquet(fp, index=False)
            cfg = {'skip_if': {'volume_rel_z': ['VOL_LOW_LT_N05'], 'velocity_30m_z': ['VEL_LOW_LT_N05']}, 'fades_only': True}
            assert T.load_mechanics_dims_skip_set(fires, cfg, path=fp) == {1, 2}            # 3 = CONT, 4 = UNKNOWN, 5 = no dims row
            assert T.load_mechanics_dims_skip_set(fires, dict(cfg, session='RTH'), path=fp) == {1}
            assert T.load_mechanics_dims_skip_set(fires, cfg, path=os.path.join(td, 'missing.parquet')) == set()
        df = pd.DataFrame({'dur_z': [-1.2, -1.2, -0.5], 'style_group': ['FADE', 'FADE', 'FADE'], 'sess': ['RTH', 'GLX', 'RTH']})
        p = {'speed_col': 'dur_z', 'k_fast': 1.0, 'bp_mode': 'none', 'accel_mode': 'none', 'fades_only': True}
        assert list(BDF.evaluate_stress_gate(df, dict(p, session='RTH'))) == [True, False, False]
        assert list(BDF.evaluate_stress_gate(df, dict(p, session='GLX'))) == [False, True, False]
        assert list(BDF.evaluate_stress_gate(df, p)) == [True, True, False]                 # default 'all' unchanged
        assert list(BDF.evaluate_stress_gate(df.drop(columns=['sess']), dict(p, session='RTH'))) == [False, False, False]


if __name__ == '__main__':
    unittest.main()
