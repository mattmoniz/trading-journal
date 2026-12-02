#!/usr/bin/env python3
"""Unit tests for orderflow_universe.py and retro.py --universe orderflow (row 248)."""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import orderflow_universe as OU  # noqa: E402
import retro as R  # noqa: E402


def _make_synth_orderflow_fires(n_days=140, seed=777):
    """Build synthetic order-flow fires spanning Globex (>18:00, <09:30) and RTH."""
    rng = np.random.default_rng(seed)
    tds = pd.bdate_range('2021-10-01', periods=n_days)
    rows = []
    # Fixed intra-session times: 18:30 (1110), 01:15 (75), 08:45 (525), 10:30 (630), 13:15 (795)
    slots = [
        (1110, 1800.0, 'GBX', 'VAC', 'VACUUM_EXP'),
        (75, 26100.0, 'GBX', 'TURN', 'VACUUM_EXP_TURN'),
        (525, 53100.0, 'GBX', 'VAC', 'VACUUM_EXP'),
        (630, 59400.0, 'RTH', 'TELL', 'AMT_TELL_V1'),
        (795, 69300.0, 'RTH', 'VAC', 'VACUUM_EXP'),
    ]
    for td in tds:
        d_str = td.strftime('%Y-%m-%d')
        for tod, sig_sec, sess, style, det in slots:
            dr = int(rng.choice([1, -1]))
            dstr = 'LONG' if dr == 1 else 'SHORT'
            unit = f'{style}|ALL|{sess}' if style == 'TURN' else f'{style}|{dstr}|{sess}'
            pnl = float(rng.standard_t(4) * 35.0)
            rows.append({
                'date': d_str,
                'eff_session_date': d_str,
                'tod': tod,
                'sig_end_sec': sig_sec,
                'bar_idx': int(tod),
                'entry_idx': int(tod) + 1,
                'dir': dr,
                'direction': dstr,
                'sess': sess,
                'style_group': style,
                'unit_dir': unit,
                'sess_dir': f'{dstr}|{sess}',
                'scale_pts': 15.0,
                'etr': 10.0,
                'detector': det,
                'pnl': pnl,
                'pnl_stress': pnl - 0.50,
                'bars_held': 20,
            })
    df = pd.DataFrame(rows)
    df['fire_utc'] = OU._session_sec_to_utc(df['date'].tolist(), df['sig_end_sec'].tolist())
    exit_sec = df['sig_end_sec'].to_numpy(float) + 900.0
    df['exit_tod'] = OU._sec_to_tod(exit_sec)
    df['exit_utc'] = OU._session_sec_to_utc(df['date'].tolist(), exit_sec.tolist())
    df['year'] = df['date'].str.slice(0, 4)
    df = df.sort_values(['fire_utc', 'style_group', 'detector', 'bar_idx']).reset_index(drop=True)
    return df, [td.strftime('%Y-%m-%d') for td in tds]


def _make_synth_f2(tds, seed=888):
    rng = np.random.default_rng(seed)
    rows = []
    for d_str in tds:
        ts_td = pd.Timestamp(d_str)
        prev_d = (ts_td - pd.Timedelta(days=1)).strftime('%Y-%m-%d')
        for kind, ts_s, sess in (('OPEN_1755', f'{prev_d} 17:55:00', 'GLX'), ('OPEN_0925', f'{d_str} 09:25:00', 'RTH')):
            dec_ts = pd.Timestamp(ts_s, tz='America/New_York').tz_convert('UTC')
            b = str(rng.choice(['BULL', 'BEAR', 'NEUTRAL']))
            htf = int(rng.choice([-1, 0, 1]))
            rows.append({
                'decision_ts': dec_ts,
                'trade_date': ts_td,
                'kind': kind,
                'sess': sess,
                'f2_bias': b,
                'f2_bias_x': b,
                'sig_htf_trend': htf,
                'sig_es_nq_rel': int(rng.choice([-1, 0, 1])),
                'sig_vx_contango': int(rng.choice([-1, 0, 1])),
                'sig_rty_rel': int(rng.choice([-1, 0, 1])),
                'sig_fx': int(rng.choice([-1, 0, 1])),
                'htf_ret_20d': float(rng.normal(0, 0.02)),
            })
    return pd.DataFrame(rows).sort_values('decision_ts').reset_index(drop=True)


class TestOrderflowRetro(unittest.TestCase):
    def test_globex_session_sort_and_s2_utc_timestamps(self):
        df, _ = _make_synth_orderflow_fires(n_days=5)
        one_day = df[df['date'] == df['date'].iloc[0]].copy()
        tods = one_day['tod'].tolist()
        # 18:30 (1110) MUST precede 01:15 (75) and 08:45 (525) and 10:30 (630)
        self.assertEqual(tods, [1110, 75, 525, 630, 795])
        s2_df = R._attach_s2_timestamps(one_day.copy(), use_utc=True)
        self.assertTrue(s2_df['fired_ts'].is_monotonic_increasing)
        self.assertTrue((s2_df['exit_abs'] > s2_df['fired_ts']).all())

    def test_f3_same_session_globex_resolution_and_grid(self):
        # Construct 1 session with 2 early Globex winners (LONG) resolving before a later Globex & RTH fire
        d_str = '2022-06-15'
        rows = [
            {'date': d_str, 'eff_session_date': d_str, 'tod': 1100, 'sig_end_sec': 1200.0, 'exit_tod': 1115, 'exit_sec': 2100.0, 'direction': 'LONG', 'pnl': 100.0},
            {'date': d_str, 'eff_session_date': d_str, 'tod': 1140, 'sig_end_sec': 3600.0, 'exit_tod': 1155, 'exit_sec': 4500.0, 'direction': 'LONG', 'pnl': 80.0},
            {'date': d_str, 'eff_session_date': d_str, 'tod': 60, 'sig_end_sec': 25200.0, 'exit_tod': 75, 'exit_sec': 26100.0, 'direction': 'SHORT', 'pnl': -20.0},
            {'date': d_str, 'eff_session_date': d_str, 'tod': 600, 'sig_end_sec': 57600.0, 'exit_tod': 615, 'exit_sec': 58500.0, 'direction': 'SHORT', 'pnl': -10.0},
        ]
        fdf = pd.DataFrame(rows)
        fdf['fire_utc'] = OU._session_sec_to_utc(fdf['date'].tolist(), fdf['sig_end_sec'].tolist())
        fdf['exit_utc'] = OU._session_sec_to_utc(fdf['date'].tolist(), fdf['exit_sec'].tolist())
        bias = R.compute_f3_causal_tape_bias(fdf, m_min=2)
        self.assertEqual(list(bias), ['NEUTRAL', 'NEUTRAL', 'BULL', 'BULL'])

        grid = R._build_f3_minute_grid(fdf, [d_str], m_min=2, full_session=True)
        self.assertEqual(grid.shape, (1, 1320))
        # At tod=1140 (slot 60), only 1 resolved so NEUTRAL; at tod=60 (slot 420), 2 resolved -> BULL
        self.assertEqual(grid[0, (1140 - 1080) % 1440], 'NEUTRAL')
        self.assertEqual(grid[0, (60 - 1080) % 1440], 'BULL')
        self.assertEqual(grid[0, (600 - 1080) % 1440], 'BULL')

    def test_f2_full_session_grid_and_veto_style_only_false(self):
        df, tds = _make_synth_orderflow_fires(n_days=10)
        f2_df = _make_synth_f2(tds)
        grid = R._build_f2_minute_grid(f2_df, df, tds, full_session=True)
        self.assertEqual(grid['f2_bias'].shape, (10, 1320))
        # Parity with _align_f2_to_fires at Globex tod=1110 and RTH tod=630
        aligned = R._align_f2_to_fires(df, f2_df)
        d_map = {d: i for i, d in enumerate(tds)}
        for idx, row in df.iterrows():
            si = d_map[row['date']]
            slot = (int(row['tod']) - 1080) % 1440
            self.assertEqual(grid['f2_bias'][si, slot], aligned['f2_bias'].iloc[idx])

        # Force BULL on all F2 rows -> veto_style_only=False must veto ALL SHORT fires across TELL/VAC/TURN
        f2_bull = f2_df.copy()
        f2_bull['f2_bias'] = 'BULL'
        f2_bull['sig_htf_trend'] = 1
        arms = R.orderflow_grid_arms()
        mb = R.compute_arm_masks(df, f2_bull, arms, veto_style_only=False, veto_base='ALWAYS_ON', use_utc=True)
        short_m = (df['direction'] == 'SHORT').to_numpy()
        self.assertTrue((~mb['arm_masks']['F2_COMPOSITE'][short_m]).all())
        self.assertTrue((mb['arm_masks']['F2_COMPOSITE'][~short_m]).all())
        self.assertTrue((~mb['arm_masks']['F2_HTF_TREND'][short_m]).all())

    def test_jackknife_g8_enforced_for_all_n(self):
        rng = np.random.default_rng(123)
        for n in (150, 500, 1523):
            jk = R._retro_jackknife(rng.normal(0, 1, n), jk_g=R.ORDERFLOW_JK_G)
            self.assertEqual(jk['G'], 8)

    def test_orderflow_screen_confirm_placebo_and_carry_forward(self):
        df, tds = _make_synth_orderflow_fires(n_days=160)
        f2_df = _make_synth_f2(tds)
        nq_moves = {d: float(i % 5 - 2) * 10.0 for i, d in enumerate(tds)}
        arms = R.orderflow_grid_arms()
        # Split 100 screen days / 60 confirm days (>= 56 so G=8)
        scr_end = tds[99]
        cnf_start = tds[100]
        cnf_end = tds[-1]

        scr = R.run_screen(
            df, f2_df, None, nq_moves=nq_moves, arms=arms, n_placebo=20,
            universe='orderflow', screen_start=tds[0], screen_end=scr_end, all_days_override=tds[:100],
        )
        self.assertEqual(len(scr['rows']), 12)
        for r in scr['rows']:
            self.assertEqual(r['bh_family_m'], 12)
            self.assertEqual(r['G'], 8)
            self.assertIsNotNone(r['placebo_p95_mean_d'])
            self.assertIsNotNone(r['delta_vs_always_on_stress'])

        # Confirm with causal F1 carry-forward on 2 surviving arms without scoring pre-confirm days
        cnf = R.run_confirm(
            df, f2_df, None, survivors=['F1_RIDE_L10', 'COMB_F2_SW_F1'], nq_moves=nq_moves, arms=arms,
            universe='orderflow', confirm_start=cnf_start, confirm_end=cnf_end, all_days_override=tds, is_sealed=True,
        )
        self.assertEqual(cnf['n_survivors_scored'], 2)
        self.assertEqual(cnf['non_survivors_scored'], 0)
        for r in cnf['rows']:
            self.assertEqual(r['n_days'], 60)
            self.assertEqual(r['G'], 8)

        # StubLedger records SEALED kind when sealed=True
        stub = R.StubLedger()
        with tempfile.TemporaryDirectory() as td:
            prereg_p = os.path.join(td, 'PREREG.md')
            with open(prereg_p, 'w', encoding='utf-8') as fh:
                fh.write('# Test\nStatus: FROZEN\n')
            R.guard_and_log_one_shot_look(
                i_am_claude=True, prereg_path=prereg_p,
                family=R.ORDERFLOW_LOOK_FAMILY, data_window='2025-05-17..2026-06-14',
                ref=R.ORDERFLOW_REF_CONFIRM, tests=2, label='sealed test',
                require_clean_tree=False, ledger=stub, sealed=True,
            )
        self.assertEqual(stub.rows[0]['kind'], 'SEALED')

    def test_orderflow_universe_guards_and_busy_lock(self):
        df, _ = _make_synth_orderflow_fires(n_days=2)
        with self.assertRaises(RuntimeError):
            OU.attach_real_outcomes(df, look_logged=False)
        sealed_df = df.head(1).copy()
        sealed_df['date'] = '2025-06-01'
        with self.assertRaises(RuntimeError):
            OU.attach_real_outcomes(sealed_df, look_logged=True, allow_sealed=False)

        # Busy lock: open LONG TELL blocks opposite SHORT VAC, allows same LONG VAC, never blocks TELL
        d_str = '2022-06-15'
        b_df = pd.DataFrame([
            {'date': d_str, 'sig_end_sec': 58000.0, 'exit_sec': 59000.0, 'dir': 1, 'style_group': 'TELL'},
            {'date': d_str, 'sig_end_sec': 58100.0, 'exit_sec': 58500.0, 'dir': -1, 'style_group': 'VAC'},   # blocked
            {'date': d_str, 'sig_end_sec': 58200.0, 'exit_sec': 58600.0, 'dir': 1, 'style_group': 'VAC'},    # allowed
            {'date': d_str, 'sig_end_sec': 58300.0, 'exit_sec': 58700.0, 'dir': -1, 'style_group': 'TELL'},  # TELL never blocked by VAC/TELL
        ])
        b_df['fire_utc'] = OU._session_sec_to_utc(b_df['date'].tolist(), b_df['sig_end_sec'].tolist())
        b_df['exit_utc'] = OU._session_sec_to_utc(b_df['date'].tolist(), b_df['exit_sec'].tolist())
        mask = OU.compute_busy_lock_mask(b_df)
        self.assertEqual(list(mask), [True, False, True, True])


if __name__ == '__main__':
    unittest.main()
