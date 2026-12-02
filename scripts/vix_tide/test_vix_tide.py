#!/usr/bin/env python3
"""Unit tests for scripts/vix_tide/ (events, outcomes, run guards). Zero real outcomes."""
import os
import sys
import tempfile
import unittest
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import events as EV  # noqa: E402
import outcomes as OUTC  # noqa: E402
import run as RUN  # noqa: E402


class TestVixTide(unittest.TestCase):
    def test_s4_pullback_reset(self):
        # 10 bars, same segment, adr=10, med=0.5 -> pb_req = 5.0
        n = 10
        seg = np.ones(n, dtype=np.int64)
        ts = np.arange(n, dtype=np.int64) * 3600  # >= cooldown on every step
        adr = np.full(n, 10.0)
        med = np.full(n, 0.5)
        mx = np.full(n, 99.0)
        mn = np.full(n, 50.0)
        rng = np.full(n, 0.6)
        # Bar 0: close=100 (>99, fires high #1, peak=100, hi_armed=False)
        # Bar 1: close=101 (grind up, peak=101, no 5pt pullback -> blocked)
        # Bar 2: close=96 (101-96=5 >= 5 -> hi_armed=True, close<=99 so no fire)
        # Bar 3: close=102 (>99, hi_armed=True -> fires high #2)
        cls = np.array([100.0, 101.0, 96.0, 102.0, 103.0, 103.0, 103.0, 103.0, 103.0, 103.0])
        sig = EV.extract_swings_s4(seg, ts, cls, adr, mx, mn, rng, med, med, cooldown_s=3600)
        self.assertEqual(sig.tolist(), [1, 0, 0, 1, 0, 0, 0, 0, 0, 0])

    def test_news_mask_excludes_scheduled_keeps_unsched(self):
        cal = pd.DataFrame({
            'event_date': ['2020-03-03', '2020-03-18'],
            'event_type': ['FOMC_UNSCHED', 'CPI'],
            'event_time_et': ['10:00', '08:30'],
            'ts': pd.to_datetime(['2020-03-03 15:00:00+00:00', '2020-03-18 12:30:00+00:00']),
            'kind': ['FOMC', 'CPI'],
        })
        idx = pd.DatetimeIndex([
            '2020-03-03 15:05:00+00:00',  # +5m after unscheduled FOMC -> KEPT (False)
            '2020-03-18 12:25:00+00:00',  # -5m before CPI -> EXCLUDED (True)
            '2020-03-18 13:30:00+00:00',  # +60m after CPI -> EXCLUDED (True)
            '2020-03-18 13:31:00+00:00',  # +61m after CPI -> KEPT (False)
        ])
        m = EV.compute_news_mask(idx, cal=cal, pre_min=5.0, post_min=60.0)
        self.assertEqual(m.tolist(), [False, True, True, False])

    def test_stratified_evaluator_and_jackknife(self):
        # 20 days, 40 events (1 NC and 1 C per day, alternating sides)
        n_days = 20
        td = np.repeat(np.arange(n_days), 2)
        side = np.tile([1, 1], n_days)
        vol = np.zeros(2 * n_days, dtype=np.int8)
        blk = np.zeros(2 * n_days, dtype=np.int32)
        nc = np.tile([1, 0], n_days)
        # Constant +0.50 difference in NC vs C with small day noise
        rng = np.random.default_rng(42)
        day_noise = rng.normal(0.0, 0.05, size=n_days)
        R = np.repeat(day_noise, 2) + np.where(nc == 1, 0.50, 0.0)
        ev = OUTC.ArmEvaluator(td, side, vol, blk, nc, n_days, G_jk=20, use_blk2h=False, require_min_side_nc=100)
        res = ev.evaluate(R)
        self.assertEqual(res['status'], 'OK')
        self.assertAlmostEqual(res['obs'], 0.50, places=6)
        self.assertTrue(res['halves_pos'])
        self.assertTrue(res['lwso_pos'])
        self.assertLess(res['p_one'], 0.001)

    def test_bh_and_holm(self):
        p = {'a': 0.005, 'b': 0.04, 'c': np.nan}
        bh = OUTC.bh_fdr(p, alpha=0.10)
        self.assertAlmostEqual(bh['a'][1], 0.015, places=6)
        self.assertTrue(bh['a'][2])
        self.assertAlmostEqual(bh['b'][1], 0.06, places=6)
        self.assertTrue(bh['b'][2])
        self.assertAlmostEqual(bh['c'][1], 1.0, places=6)
        self.assertFalse(bh['c'][2])

        hm = OUTC.holm_bonferroni({'a': 0.005, 'b': 0.06}, alpha=0.10)
        self.assertAlmostEqual(hm['a'][1], 0.01, places=6)
        self.assertTrue(hm['a'][2])
        self.assertAlmostEqual(hm['b'][1], 0.06, places=6)
        self.assertTrue(hm['b'][2])

    def test_one_shot_guards_and_worktree_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = os.path.join(tmp, 'draft.md')
            frozen = os.path.join(tmp, 'frozen.md')
            with open(draft, 'w') as f:
                f.write('Status: DRAFT\n')
            with open(frozen, 'w') as f:
                f.write('Status: FROZEN\n')

            stub = RUN.StubLedger()
            # Missing --i-am-claude
            with self.assertRaises(RuntimeError):
                RUN.guard_and_log_one_shot_look(
                    i_am_claude=False, prereg_path=frozen, family='f', data_window='w1',
                    ref='r1', tests=13, label='l', require_clean_tree=False, ledger=stub,
                )
            # Draft prereg refused
            with self.assertRaises(RuntimeError):
                RUN.guard_and_log_one_shot_look(
                    i_am_claude=True, prereg_path=draft, family='f', data_window='w1',
                    ref='r1', tests=13, label='l', require_clean_tree=False, ledger=stub,
                )
            # Frozen succeeds once, duplicate refused
            meta = RUN.guard_and_log_one_shot_look(
                i_am_claude=True, prereg_path=frozen, family='f', data_window='w1',
                ref='r1', tests=13, label='l', require_clean_tree=False, ledger=stub,
            )
            self.assertEqual(meta['look_id'], 1)
            with self.assertRaises(RuntimeError):
                RUN.guard_and_log_one_shot_look(
                    i_am_claude=True, prereg_path=frozen, family='f', data_window='w1',
                    ref='r2', tests=13, label='l', require_clean_tree=False, ledger=stub,
                )
        # Path outside worktree refused
        with self.assertRaises(RuntimeError):
            RUN._assert_worktree_path('/tmp/outside_worktree.json')


    def test_nan_outcomes_reweight_not_blank(self):
        """J191 fix 2: missing outcomes drop those events and re-weight; they never turn the whole arm into NaN."""
        rng = np.random.default_rng(7)
        n_days, E = 400, 3000
        td = np.sort(rng.integers(0, n_days, E)).astype(np.int32)
        side = rng.choice([-1, 1], E).astype(np.int8)
        vol = rng.integers(0, 3, E).astype(np.int8)
        nc = (rng.random(E) < 0.2).astype(np.int8)
        ev = OUTC.ArmEvaluator(td, side, vol, np.zeros(E, np.int32), nc, n_days, G_jk=20, use_blk2h=False)
        R = rng.normal(0, 1, E)
        R_nan = R.copy()
        R_nan[[5, 50, 500]] = np.nan
        r = ev.evaluate(R_nan)
        self.assertTrue(np.isfinite(r['obs']) and np.isfinite(r['p_one']))
        self.assertEqual(r['n_dropped_missing_outcome'], 3)
        keep = np.isfinite(R_nan)
        r2 = ev.subset(keep).evaluate(R[keep])
        self.assertAlmostEqual(r['obs'], r2['obs'], places=12)

    def test_daily_calendar_skip_gives_nan(self):
        """J191 fix 2: NQ missing a session the ES window calendar has -> NaN, not a silently longer window."""
        cal = ['2020-03-12', '2020-03-13', '2020-03-16', '2020-03-17']
        rows = []
        for i, d in enumerate([c for c in cal if c != '2020-03-16']):
            for etm in (570, 959):
                rows.append(dict(td_str=d, etmin=etm, adj_open=100.0 + i, adj_close=101.0 + i, adr20=10.0))
        inst = pd.DataFrame(rows)
        r_cal = OUTC.compute_daily_reversal_returns(['2020-03-13'], [1], inst, 1, '2020-12-31', cal=cal)
        r_nocal = OUTC.compute_daily_reversal_returns(['2020-03-13'], [1], inst, 1, '2020-12-31')
        self.assertTrue(np.isnan(r_cal[0]))
        self.assertTrue(np.isfinite(r_nocal[0]))


    def test_precheck_reads_rows_not_dict(self):
        """The pre-look ledger check must read countLooks()'s rows field (a dict compared with != 0 refused every run, 2026-12-02)."""
        import inspect
        src = inspect.getsource(RUN.main)
        self.assertNotIn("_ledger_count_looks(LOOK_FAMILY, dw) != 0", src)
        self.assertIn("_ledger_count_looks(LOOK_FAMILY, dw).get('rows', 0) > 0", src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
