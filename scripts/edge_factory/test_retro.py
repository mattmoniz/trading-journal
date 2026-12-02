"""Unit tests for Edge Factory 10-year retro harness (CUSUM, F2 causality, episodes, prereg guard)."""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'stat_model')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import episodes as EP  # noqa: E402
import f1_cusum as F1  # noqa: E402
import f2_state as F2  # noqa: E402
import retro as R  # noqa: E402


class TestCusumStopRestart(unittest.TestCase):
    def test_null_false_stop_rate_meets_target(self):
        """On stationary zero-mean noise, empirical false-stop rate per W=20 sessions meets alpha_stop=0.05."""
        alpha_stop = 0.05
        w_hor = 20
        n_total = 300
        n_seeds = 40
        stops = []
        for s in range(n_seeds):
            rng = np.random.default_rng(1000 + s)
            p = rng.standard_t(4, size=n_total) * 100.0
            res = F1.run_unit_cusum_rule(
                p, variant='RIDE', lookback=10, restart_rule='cusum_sym',
                alpha_stop=alpha_stop, w_horizon=w_hor, n_boot=300, boot_refresh_every=10, seed=500 + s,
            )
            # Count stops after warmup (t >= 20) normalized per W=20 active sessions
            eval_res = res.iloc[20:]
            n_on = max(1, int(eval_res['on'].sum()))
            n_stop = int(eval_res['stop_triggered'].sum())
            stops.append(n_stop / (n_on / float(w_hor)))
        mean_rate = float(np.mean(stops))
        # Binomial upper tolerance around alpha_stop=0.05 across 40 x ~14 windows
        self.assertLessEqual(mean_rate, 0.10, f'False stop rate per W=20 too high: {mean_rate:.4f}')

    def test_planted_regime_switch_stop_and_restart(self):
        """CUSUM detects planted downturn switch promptly and restarts on recovery (both restart rules)."""
        rng = np.random.default_rng(2026)
        p = np.concatenate([
            120.0 + rng.normal(0, 60, 70),   # 0..69: healthy positive regime
            -280.0 + rng.normal(0, 50, 25),  # 70..94: planted breakdown
            180.0 + rng.normal(0, 50, 45),   # 95..139: planted recovery
        ])
        for restart_rule in ('cusum_sym', 'cooldown_pos'):
            res = F1.run_unit_cusum_rule(
                p, variant='RIDE', lookback=10, restart_rule=restart_rule,
                alpha_stop=0.05, n_boot=300, boot_refresh_every=5, seed=77,
            )
            # Must stay ON during healthy regime, turn OFF during downturn [70..94], and restart during [95..139]
            self.assertTrue(res.loc[25:69, 'on'].mean() > 0.85, f'{restart_rule} stopped prematurely in good regime')
            self.assertTrue(res.loc[70:94, 'stop_triggered'].any(), f'{restart_rule} missed planted breakdown')
            self.assertFalse(res.loc[94, 'on'], f'{restart_rule} did not turn OFF before downturn ended')
            self.assertTrue(res.loc[95:139, 'restart_triggered'].any(), f'{restart_rule} failed to restart on recovery')
            self.assertTrue(res.loc[135:139, 'on'].all(), f'{restart_rule} not back ON after recovery')

    def test_fade_variant_turns_on_during_downturn(self):
        rng = np.random.default_rng(11)
        p = np.concatenate([
            80.0 + rng.normal(0, 40, 60),
            -250.0 + rng.normal(0, 40, 20),
            120.0 + rng.normal(0, 40, 30),
        ])
        res = F1.run_unit_cusum_rule(p, variant='FADE', lookback=10, restart_rule='cusum_sym', n_boot=250, seed=9)
        self.assertFalse(res.loc[20:59, 'on'].any())
        self.assertTrue(res.loc[60:85, 'on'].any())


class TestF2CausalityAndSlots(unittest.TestCase):
    def _synth_bars(self, n_days=40, base=20000.0, seed=1):
        rng = np.random.default_rng(seed)
        rows = []
        tds = pd.bdate_range('2024-01-02', periods=n_days)
        for td in tds:
            prev_d = td - pd.Timedelta(days=1)
            # Create bars from 18:00 prev_d to 15:59 td (1320 mins)
            idx = pd.date_range(f"{prev_d.strftime('%Y-%m-%d')} 18:00:00", periods=1320, freq='1min', tz='America/New_York').tz_convert('UTC')
            dclose = rng.normal(0, 4.0, len(idx))
            c = base + np.cumsum(dclose)
            base = float(c[-1])
            f = pd.DataFrame({
                'open': c - 1.0, 'high': c + 3.0, 'low': c - 3.0, 'close': c,
                'volume': rng.integers(50, 300, len(idx)),
                'bid_volume': rng.integers(20, 150, len(idx)),
                'ask_volume': rng.integers(20, 150, len(idx)),
                'trades': rng.integers(10, 80, len(idx)),
                'contract': 'NQH24',
                'trade_date': td,
                'roll': False,
            }, index=idx)
            rows.append(f)
        st = pd.concat(rows)
        st.index.name = 'ts_utc'
        st = st.join(F2.FB.adr20_by_session(st), on='trade_date')
        return st

    def test_f2_causality_poison_and_rty_dx_slots(self):
        st_nq = self._synth_bars(40, 20000.0, seed=1)
        st_es = self._synth_bars(40, 5000.0, seed=2)
        st_zn = self._synth_bars(40, 110.0, seed=3)

        f2_clean = F2.build_f2_state(
            start_date='2024-02-01', end_date='2024-02-29',
            st_nq=st_nq, st_es=st_es, st_zn=st_zn,
            rty_bars=None, dx_bars=None, include_vx=False, include_cot=False,
        )
        self.assertFalse(bool(f2_clean['rty_supplied'].iloc[0]))
        self.assertTrue(f2_clean['rty_ret_4h'].isna().all())
        self.assertTrue(f2_clean['dx_ret_4h'].isna().all())
        self.assertIn('RTH', set(f2_clean['sess']))
        self.assertIn('GLX', set(f2_clean['sess']))
        self.assertIn('OPEN_0925', set(f2_clean['kind']))
        self.assertIn('OPEN_1755', set(f2_clean['kind']))
        self.assertIn('BLOCK_240M', set(f2_clean['kind']))

        # Poison all bars after 2024-02-15 09:25 ET; rows <= 2024-02-15 09:25 ET must stay identical
        cutoff = pd.Timestamp('2024-02-15 09:25:00', tz='America/New_York').tz_convert('UTC')
        st_nq_p = st_nq.copy()
        st_nq_p.loc[st_nq_p.index >= cutoff, ['open', 'high', 'low', 'close']] += 9999.0
        f2_poison = F2.build_f2_state(
            start_date='2024-02-01', end_date='2024-02-29',
            st_nq=st_nq_p, st_es=st_es, st_zn=st_zn,
            rty_bars=None, dx_bars=None, include_vx=False, include_cot=False,
        )
        m_pre = f2_clean['decision_ts'] <= cutoff
        cols = ['htf_ret_4h', 'htf_ret_1d', 'es_minus_nq_4h', 'zn_ret_1d', 'f2_bias']
        pd.testing.assert_frame_equal(f2_clean.loc[m_pre, cols], f2_poison.loc[m_pre, cols])

        # Supplying RTY / DX populates slots
        st_rty = self._synth_bars(40, 2000.0, seed=4)
        st_dx = self._synth_bars(40, 104.0, seed=5)
        f2_rx = F2.build_f2_state(
            start_date='2024-02-01', end_date='2024-02-29',
            st_nq=st_nq, st_es=st_es, st_zn=st_zn,
            rty_bars=st_rty, dx_bars=st_dx, include_vx=False, include_cot=False,
        )
        self.assertTrue(bool(f2_rx['rty_supplied'].iloc[0]))
        self.assertTrue(bool(f2_rx['dx_supplied'].iloc[0]))
        self.assertTrue(f2_rx['rty_ret_4h'].notna().any())
        self.assertTrue(f2_rx['dx_ret_4h'].notna().any())


class TestEpisodesAndPreregGuard(unittest.TestCase):
    def test_episodes_report_metrics(self):
        p = np.array([-50.0] * 10 + [150.0] * 20 + [-100.0] * 15 + [120.0] * 15 + [-40.0] * 10)
        on = np.zeros(len(p), dtype=bool)
        on[12:28] = True  # rides ep1 with +2 entry lag, -2 exit lag, stops near peak
        on[48:65] = True  # rides ep2
        rep = EP.evaluate_episodes(p, on)
        self.assertTrue(rep['non_causal_descriptive_only'])
        self.assertEqual(rep['n_true_episodes'], 2)
        self.assertEqual(rep['episodes_ridden'], 2)
        self.assertEqual(rep['entry_hit_rate_pnl'], 1.0)
        self.assertEqual(rep['giveback_lt_half_share'], 1.0)
        self.assertIsNotNone(rep['median_entry_lag_sessions'])
        self.assertIsNotNone(rep['median_exit_lag_sessions'])

    def test_refuse_to_run_without_frozen_prereg(self):
        with self.assertRaises(RuntimeError):
            R.require_frozen_prereg(None)
        with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False) as tf:
            tf.write('# Draft\nStatus: DRAFT\n')
            p_draft = tf.name
        try:
            with self.assertRaises(RuntimeError):
                R.require_frozen_prereg(p_draft)
        finally:
            os.unlink(p_draft)

        with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False) as tf:
            tf.write('# Frozen\nStatus: FROZEN\n')
            p_frozen = tf.name
        try:
            txt = R.require_frozen_prereg(p_frozen)
            self.assertIn('Status: FROZEN', txt)
        finally:
            os.unlink(p_frozen)

    def test_sim_universe_resolve_and_split_retro_synthetic(self):
        """Exercise sim_universe.mjs --resolve LIVE-like 1m fills & run_split_retro on synthetic data."""
        import json
        import subprocess
        # Build synthetic session where PD_VAL / OR5 / VWAP triggers & resolves with 1-tick slip/through
        bars = []
        px = 20000.0
        for tod in range(570, 960):
            # Sharp dip after 10:00 then bounce
            if 600 <= tod <= 610:
                px -= 10.0
            elif 611 <= tod <= 640:
                px += 5.0
            bars.append({'tod': tod, 'open': px - 1.0, 'high': px + 2.0, 'low': px - 2.0, 'close': px, 'vol': 100, 'bid_vol': 50, 'ask_vol': 50})
        sessions = []
        for i, d in enumerate(pd.bdate_range('2023-01-02', periods=25).strftime('%Y-%m-%d')):
            sessions.append({'date': d, 'prevContractSame': True, 'onh': 20030.0, 'onl': 19950.0, 'dailyOpen': 20000.0, 'rth': bars})
        with tempfile.TemporaryDirectory() as td:
            in_p = os.path.join(td, 'in.jsonl')
            out_p = os.path.join(td, 'out.jsonl')
            with open(in_p, 'w') as fh:
                for s in sessions:
                    fh.write(json.dumps(s) + '\n')
            proc = subprocess.run(['node', R.NODE_SIM, '--in', in_p, '--out', out_p, '--resolve'], cwd=R.ROOT, capture_output=True, text=True, check=True)
            meta = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertTrue(meta['resolve_outcomes'])
            rows = [json.loads(l) for l in open(out_p) if l.strip()]
            self.assertGreater(len(rows), 0)
            self.assertIn('pnl', rows[0])
            self.assertIn('outcome', rows[0])

        # Synthetic split retro test across screen (2016-2022) and confirm (2023-2026)
        rng = np.random.default_rng(321)
        scr_dates = pd.bdate_range('2021-01-04', periods=80).strftime('%Y-%m-%d').tolist()
        cnf_dates = pd.bdate_range('2023-01-02', periods=80).strftime('%Y-%m-%d').tolist()
        all_d = scr_dates + cnf_dates
        f_rows = []
        for d in all_d:
            for tod, sg, dr in ((580, 'FADE', 'LONG'), (610, 'FADE', 'SHORT'), (650, 'CONT', 'LONG')):
                f_rows.append({
                    'date': d, 'eff_session_date': d, 'tod': tod, 'entryIdx': tod - 570,
                    'setup_type': f'{sg}_{dr}', 'direction': dr, 'detector': 'synth',
                    'style_group': sg, 'sess': 'RTH', 'unit_dir': f'{sg}|{dr}|RTH',
                    'sess_dir': f'{dr}|RTH', 'pnl': float(rng.normal(20, 80)), 'exit_tod': tod + 10, 'bars_held': 10,
                })
        fdf = pd.DataFrame(f_rows)
        f2_rows = [{
            'decision_ts': pd.Timestamp(f'{d} 09:25:00', tz='America/New_York').tz_convert('UTC'),
            'trade_date': pd.Timestamp(d), 'sess': 'RTH', 'kind': 'OPEN_0925',
            'f2_bias': 'NEUTRAL', 'sig_es_nq_rel': 0, 'sig_vx_contango': 0, 'sig_htf_trend': 0,
        } for d in all_d]
        f2df = pd.DataFrame(f2_rows)
        split_res = R.run_split_retro(fdf, f2df, arms=[{'id': 'F1_RIDE_L10', 'family': 'F1', 'variant': 'RIDE', 'lookback': 10, 'restart': 'cusum_sym'}])
        self.assertIn('screen', split_res)
        self.assertIn('confirmation', split_res)
        self.assertEqual(len(split_res['screen']), 1)
        self.assertIn('episodes', split_res['screen'][0])


if __name__ == '__main__':
    unittest.main()
