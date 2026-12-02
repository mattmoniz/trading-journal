"""Unit tests for scripts/stat_model/t5a_live.py: atomic JSON writer and stale-history fail-closed path."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import t5a_live as TL  # noqa: E402


class TestAtomicJsonWriter(unittest.TestCase):
    def test_atomic_write_creates_valid_json(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, 'v3', 'live', 'NQ_t5a_live.json')
            payload = {
                'state': 'OK',
                'reason': None,
                'generatedAt': '2026-12-02T10:00:00-05:00',
                'trade_date': '2026-12-02',
                'latest': {
                    'decision_ts': '2026-12-02T09:42:00-05:00',
                    'forecast_log': -1.2,
                    'pred_pts': 90.3,
                    'usual_pts': 80.1,
                    'ratio_vs_usual': 1.127,
                    'pct60': 0.65,
                    'adr20': 300.0,
                },
                'events': [{'time': '09:42', 'pred_pts': 90.3, 'pct60': 0.65}],
                'drivers': [{'feature': 'rv_30', 'label': '30-min realized vol', 'gain': 100.0, 'value': 0.12, 'pct60': 0.7}],
            }
            TL.atomic_write_json(out, payload)
            self.assertTrue(os.path.exists(out))
            # No leftover temp files
            self.assertEqual(os.listdir(os.path.dirname(out)), ['NQ_t5a_live.json'])
            loaded = json.load(open(out))
            self.assertEqual(loaded['state'], 'OK')
            self.assertEqual(loaded['latest']['adr20'], 300.0)
            self.assertEqual(len(loaded['events']), 1)

    def test_refuses_symlink_target(self):
        with tempfile.TemporaryDirectory() as td:
            real_target = os.path.join(td, 'real.json')
            with open(real_target, 'w') as f:
                f.write('{"untouched": true}')
            link_path = os.path.join(td, 'link.json')
            os.symlink(real_target, link_path)
            with self.assertRaises(RuntimeError):
                TL.atomic_write_json(link_path, {'state': 'STALE_HISTORY'})
            self.assertEqual(json.load(open(real_target)), {'untouched': True})


class TestStaleHistoryFailClosed(unittest.TestCase):
    def test_missing_history_files_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(TL, 'prev_trading_day', return_value='2026-12-01'):
                day = TL.DayState('2026-12-02', data_dir=td)
            self.assertTrue(day.stale)
            self.assertIn('missing history file', day.stale_reason)
            payload, evd = day.evaluate(None, 3600)
            self.assertEqual(payload['state'], 'STALE_HISTORY')
            self.assertIsNone(payload['latest'])
            self.assertEqual(payload['events'], [])
            self.assertEqual(len(evd), 0)

    def test_old_history_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            # Create minimal history ending on 2026-11-27 when prev_trading_day is 2026-12-01
            idx = pd.date_range('2026-11-27 14:30', periods=5, freq='1min', tz='UTC')
            st = pd.DataFrame({
                'contract': 'NQZ26', 'open': 25000.0, 'high': 25010.0, 'low': 24990.0,
                'close': 25005.0, 'volume': 100, 'bid_volume': 50, 'ask_volume': 50,
                'trades': 50, 'trade_date': pd.Timestamp('2026-11-27'), 'roll': False,
            }, index=idx)
            st.index.name = 'ts_utc'
            st.to_parquet(os.path.join(td, 'stitched_1m_NQ.parquet'))

            ev = pd.DataFrame({
                'decision_ts': idx + pd.Timedelta(seconds=60),
                'bar_ts': idx,
                'trade_date': pd.Timestamp('2026-11-27'),
                'contract': 'NQZ26',
                'session': 'RTH',
                'cusum_side': np.int8(1),
                'close': 25005.0,
                'adr20': 300.0,
            })
            ev.to_parquet(os.path.join(td, 'events_NQ.parquet'), index=False)
            pd.DataFrame({'decision_ts': ev['decision_ts'], 'rv_30': 0.1}).to_parquet(
                os.path.join(td, 'features_bars_NQ_v3.parquet'), index=False,
            )
            pd.DataFrame({'decision_ts': ev['decision_ts'], 'min_to_halt': 100.0}).to_parquet(
                os.path.join(td, 'features_htf_NQ.parquet'), index=False,
            )

            with mock.patch.object(TL, 'prev_trading_day', return_value='2026-12-01'):
                day = TL.DayState('2026-12-02', data_dir=td)
            self.assertTrue(day.stale)
            self.assertIn('STALE_HISTORY', day.stale_reason)
            self.assertEqual(day.history_last, '2026-11-27')
            payload, evd = day.evaluate(None, 3600)
            self.assertEqual(payload['state'], 'STALE_HISTORY')
            self.assertIsNone(payload['latest'])
            self.assertEqual(payload['events'], [])
            self.assertEqual(len(evd), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
