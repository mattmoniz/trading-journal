#!/usr/bin/env python3
"""Tests for J117 live log-only volatility-clock (B_K20_M010) watcher & publisher:
  (a) Live-vs-backtest parity (cv-031): minute-by-minute replay of 2026-10-13..2026-11-25
      through watcher.evaluate_open_trade vs sigma_time_engine.find_vol_clock_crossings.
  (b) Freshness guard (hr-014, cv-118): >2m closed-bar age -> STALE, decides nothing.
  (c) No-order guarantee: AST/grep scan confirming zero order imports and zero writes outside
      vol_clock_shadow_events.
  (d) Exclusions & stacked positions: AMT_TELL_*, ODTE_ORB_*, VACUUM_EXP_*, SIM_FORWARD_TEST
      excluded; stacked same-direction position_slot trades evaluated independently.
  (e) Restart idempotence, refusal when table absent, blindness of counts JSON, and
      publish_denoms causal/sealed guards.
"""
import ast
import datetime as dt
import json
import math
import os
import re
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import common as VC  # noqa: E402
import flip_and_stale_exit as FSE_RUN  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import publish_denoms as PD  # noqa: E402
import sigma_time_engine as STE  # noqa: E402
import store  # noqa: E402
import tournament as T  # noqa: E402
import watcher as W  # noqa: E402


class FakeCursor:
    """In-memory DB cursor simulating active_setups, order_placements, price_bars_primary, and vol_clock_shadow_events."""

    def __init__(self, state):
        self.state = state
        self._rows = []
        self.description = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        q = ' '.join(sql.split())
        self._rows = []
        self.description = []

        if "SELECT to_regclass('public.vol_clock_shadow_events')" in q:
            self._rows = [('public.vol_clock_shadow_events' if self.state['table_exists'] else None,)]
            return

        if 'FROM vol_clock_shadow_events' in q and 'DISTINCT ON (setup_id)' in q:
            by_sid = {}
            for ev in self.state['events']:
                sid = ev['setup_id']
                prev = by_sid.get(sid)
                key = (ev['decision_minute'], ev['id'])
                if prev is None or key > (prev['decision_minute'], prev['id']):
                    by_sid[sid] = ev
            self._rows = [
                (
                    ev['setup_id'], ev['state'], ev['setup_type'], ev['unit_dir'],
                    ev['session_date'], ev['session_track'], ev['direction'],
                    ev['fill_ts'], ev['fill_price'], ev['stop_level'], ev['risk_pts'],
                    ev['order_placement_id'], ev['position_slot'],
                )
                for ev in by_sid.values()
            ]
            return

        if 'FROM vol_clock_shadow_events' in q and "state IN ('WOULD_CLOSE', 'MISSED_WHILE_STALE', 'CLOSED_BY_SYSTEM')" in q:
            seen = set()
            for ev in self.state['events']:
                if ev['state'] in ('WOULD_CLOSE', 'MISSED_WHILE_STALE', 'CLOSED_BY_SYSTEM'):
                    seen.add((ev['setup_id'], ev['state']))
            self._rows = sorted(seen)
            return

        if 'SELECT decision_latency_sec::float FROM vol_clock_shadow_events' in q:
            lats = [
                (ev['decision_latency_sec'],)
                for ev in reversed(self.state['events'])
                if ev.get('decision_latency_sec') is not None and ev['state'] != 'STALE'
            ][:500]
            self._rows = lats
            return

        if 'FROM vol_clock_shadow_events' in q and 'COUNT(DISTINCT setup_id)' in q:
            since = str(params[0])
            evs = [e for e in self.state['events'] if str(e['session_date']) >= since]
            self._rows = [(
                len({e['setup_id'] for e in evs}),
                sum(1 for e in evs if e['state'] == 'WOULD_CLOSE'),
                len({e['setup_id'] for e in evs if e['state'] == 'NO_DENOM'}),
                len({str(e['session_date']) for e in evs}),
                sum(1 for e in evs if e['state'] == 'MISSED_WHILE_STALE'),
                len({e['setup_id'] for e in evs if e['state'] == 'NO_RISK'}),
            )]
            return

        if 'FROM active_setups a JOIN order_placements e' in q:
            rows = []
            for tr in self.state['trades']:
                if (
                    tr['origin_status'] == 'ACTIVE'
                    and tr['status'] == 'ACTIVE'
                    and tr['resolved_at'] is None
                    and (tr['filled_quantity'] or 0) > 0
                    and tr.get('position_open', True) is True
                ):
                    rows.append((
                        tr['setup_id'], tr['setup_type'], tr['trade_date'], tr['fired_at'],
                        tr['is_rth'], tr['stop_level'], tr.get('t1_level'), tr['order_placement_id'],
                        tr.get('entry_side', 'BUY'), tr['entry_status'], tr['filled_quantity'],
                        tr['avg_fill_price'], tr['fill_ts'], tr['position_slot'],
                        tr.get('stop_order_price'), tr.get('stop_order_status'),
                    ))
            self.description = [
                ('setup_id',), ('setup_type',), ('trade_date',), ('fired_at',),
                ('is_rth',), ('stop_level',), ('t1_level',), ('order_placement_id',),
                ('entry_side',), ('entry_status',), ('filled_quantity',), ('avg_fill_price',),
                ('fill_ts',), ('position_slot',), ('stop_order_price',), ('stop_order_status',),
            ]
            self._rows = rows
            return

        if 'FROM active_setups a LEFT JOIN order_placements e' in q:
            wanted = set(params[0])
            self._rows = [
                (tr['setup_id'], tr['status'], tr['resolved_at'], tr.get('position_open', True))
                for tr in self.state['trades'] if tr['setup_id'] in wanted
            ]
            return

        if 'FROM price_bars_primary' in q:
            lo, hi = pd.Timestamp(params[0]), pd.Timestamp(params[1])
            b = self.state['bars']
            sub = b[(b['ts'] >= lo) & (b['ts'] <= hi)].sort_values('ts')
            self._rows = [
                (r.ts.to_pydatetime(), float(r.open), float(r.high), float(r.low), float(r.close))
                for r in sub.itertuples()
            ]
            return

        if q.startswith('INSERT INTO vol_clock_shadow_events'):
            cols = [
                'setup_id', 'order_placement_id', 'position_slot', 'setup_type', 'unit_dir',
                'session_date', 'session_track', 'direction', 'fill_ts', 'fill_price', 'stop_level', 'risk_pts',
                'state', 'decision_minute', 'last_bar_ts', 'crossing_bar_ts', 'price_at_decision',
                's_pts', 'd_pts', 'm_min', 'denom_src', 'denom_n', 'sigma_elapsed', 'mfe_pts', 'mfe_r',
                'elapsed_min', 'stale_minutes', 'decision_latency_sec', 'reason', 'rule_name', 'code_version', 'observed_at',
            ]
            ev = dict(zip(cols, params))
            # Enforce DB partial unique indexes (would_close, missed_while_stale, closed_by_system, setup+min+state)
            for existing in self.state['events']:
                if ev['state'] == 'WOULD_CLOSE' and existing['setup_id'] == ev['setup_id'] and existing['state'] == 'WOULD_CLOSE':
                    return
                if ev['state'] == 'MISSED_WHILE_STALE' and existing['setup_id'] == ev['setup_id'] and existing['state'] == 'MISSED_WHILE_STALE':
                    return
                if ev['state'] == 'CLOSED_BY_SYSTEM' and existing['setup_id'] == ev['setup_id'] and existing['state'] == 'CLOSED_BY_SYSTEM':
                    return
                if (
                    existing['setup_id'] == ev['setup_id']
                    and existing['decision_minute'] == ev['decision_minute']
                    and existing['state'] == ev['state']
                ):
                    return
            ev['id'] = len(self.state['events']) + 1
            self.state['events'].append(ev)
            return

        raise AssertionError(f'Unexpected SQL in FakeCursor: {q}')

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class FakeConn:
    def __init__(self, state):
        self.state = state
        self.closed = False

    def cursor(self):
        return FakeCursor(self.state)


def _make_bars(start_ts_str, minutes, close_fn):
    t0 = pd.Timestamp(start_ts_str)
    rows = []
    for i in range(minutes):
        ts = t0 + pd.Timedelta(minutes=i)
        c = float(close_fn(i))
        rows.append({'ts': ts, 'open': c, 'high': c + 0.5, 'low': c - 0.5, 'close': c})
    return pd.DataFrame(rows)


class TestVolClockLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.classifier = VC.SetupClassifier()
        cls.classifier.preload(['PD_VAL_FADE_LONG', 'OVERNIGHT_ORDERFLOW_LONG', 'AMT_TELL_LONG', 'ODTE_ORB_LONG', 'VACUUM_EXP_LONG'])
        cls.calendar = VC.MarketCalendarCache()

    def test_a_live_vs_backtest_parity_h2(self):
        """(a) Replay 2026-10-13..2026-11-25 minute-by-minute through watcher.evaluate_open_trade vs sigma_time_engine."""
        df = FSE_RUN.load_j110_dataset(window_start='2026-07-09', window_end='2026-11-25')
        bars_df = PD.load_bars_for_denoms('2026-06-15', '2026-11-26 23:59:59')
        bar_idx = STE.build_vol_clock_bar_index(bars_df)
        tick_cache = FSE.TickSessionCache(loader_fn=lambda d: {
            'open_us': store.session_open_utc_us(d),
            'sess_close_s': float((store.session_close_utc_us(d) - store.session_open_utc_us(d)) / 1e6),
        })

        all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
        unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
        sig_class_map = T.build_sig_class_mix_map(df)
        b0_taken, _ = T.simulate_book(
            df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, sig_class_map=sig_class_map, return_reasons=True,
        )
        records = FSE.prepare_fire_records(df, tick_cache)
        b_denom_map = STE.compute_causal_vol_clock_denom_by_day(df, all_days, tick_cache, bar_idx)

        self.classifier.preload(df['setup_type'].unique().tolist())

        # Reference H2 B_K20_M010 exits from sigma_time_engine.find_vol_clock_crossings
        ref_exits = {}
        watcher_exits = {}
        h2_b0_checked = 0
        mismatches = []

        ts_all = bar_idx['ts_ns']
        for idx, rec in enumerate(records):
            if not bool(b0_taken[idx]) or not rec['filled'] or rec['is_exempt_tell'] or rec['is_demoted']:
                continue
            if rec['eff_d'] < '2026-10-13' or rec['eff_d'] > '2026-11-25':
                continue

            h2_b0_checked += 1
            u = rec['unit_dir']
            d = rec['eff_d']
            d_rec = b_denom_map.get((u, d))
            d_pts = d_rec['d_pts'] if d_rec else None

            # Verify watcher unit_dir matches fire_sim unit_dir
            w_udir = self.classifier.unit_dir_for(rec['setup_type'], rec['is_rth'])
            if w_udir != u:
                mismatches.append(f"id={rec['id']}: unit_dir mismatch watcher={w_udir} vs ref={u}")

            crossings = STE.find_vol_clock_crossings(rec, d_pts, bar_idx, k_values=(2.0,))
            cr = crossings.get(2.0)
            if cr is not None and math.isfinite(cr['r_mfe']) and cr['r_mfe'] < 0.10:
                ref_exits[rec['id']] = {
                    't_ns': int(cr['t_ns']),
                    'sigma_elapsed': float(cr['sigma_elapsed']),
                    'r_mfe': float(cr['r_mfe']),
                    's_pts': float(cr['s_pts']),
                    'd_pts': float(cr['d_pts']),
                }

            # Minute-by-minute replay through watcher.evaluate_open_trade
            fill_dt = pd.Timestamp(rec['et_entry_ns'], unit='ns').to_pydatetime().replace(tzinfo=None)
            exit_dt = pd.Timestamp(rec['et_exit_ns'], unit='ns').to_pydatetime().replace(tzinfo=None)
            # Slice trade's bar history [fill_ts - 60m .. exit_dt] matching live fetch_bars
            lo_dt = fill_dt - dt.timedelta(minutes=60)
            i_lo = int(np.searchsorted(ts_all, int(pd.Timestamp(lo_dt).value), side='left'))
            i_hi = int(np.searchsorted(ts_all, rec['et_exit_ns'], side='right'))
            trade_bars = bars_df.iloc[i_lo:i_hi].reset_index(drop=True)

            denoms_payload = {
                'sessionDate': d,
                'units': {u: d_rec} if (d_rec and d_rec.get('d_pts')) else {},
            }
            trade_row = {
                'setup_id': rec['id'],
                'setup_type': rec['setup_type'],
                'is_rth': rec['is_rth'],
                'stop_level': rec['stop_level'],
                'avg_fill_price': rec['entry_px'],
                'fill_ts': fill_dt,
            }

            first_min = W.floor_minute_et(fill_dt) + dt.timedelta(minutes=1)
            # Only decision instants strictly before et_exit_ns (t_trig = bar.ts + 1 min < et_exit_ns)
            cur_min = first_min
            while cur_min < exit_dt:
                now_eval = cur_min + dt.timedelta(seconds=6)
                cutoff_dt = cur_min - dt.timedelta(minutes=1)
                sub_bars = trade_bars[trade_bars['ts'] <= pd.Timestamp(cutoff_dt)]
                # Only evaluate minutes where the market actually has a bar at cutoff_dt (skip 17:00-18:00 gap)
                if len(sub_bars) > 0 and sub_bars['ts'].iloc[-1] == pd.Timestamp(cutoff_dt):
                    sub_idx = STE.build_vol_clock_bar_index(sub_bars)
                    res = W.evaluate_open_trade(
                        trade=trade_row,
                        denoms_payload=denoms_payload,
                        bar_idx=sub_idx,
                        bars_df=sub_bars,
                        now_et=now_eval,
                        session_date=d,
                        classifier=self.classifier,
                    )
                    if res['state'] == 'WOULD_CLOSE':
                        watcher_exits[rec['id']] = {
                            't_ns': int(pd.Timestamp(cur_min).value),
                            'sigma_elapsed': float(res['sigma_elapsed']),
                            'r_mfe': float(res['mfe_r']),
                            's_pts': float(res['s_pts']),
                            'd_pts': float(res['d_pts']),
                        }
                        break
                cur_min += dt.timedelta(minutes=1)

        ref_ids = set(ref_exits)
        w_ids = set(watcher_exits)
        for sid in sorted(ref_ids ^ w_ids):
            mismatches.append(f'id={sid}: set mismatch in_ref={sid in ref_ids} in_watcher={sid in w_ids}')
        for sid in sorted(ref_ids & w_ids):
            r_ev, w_ev = ref_exits[sid], watcher_exits[sid]
            if r_ev['t_ns'] != w_ev['t_ns']:
                mismatches.append(f"id={sid}: t_ns mismatch ref={pd.Timestamp(r_ev['t_ns'])} watcher={pd.Timestamp(w_ev['t_ns'])}")
            if abs(r_ev['sigma_elapsed'] - w_ev['sigma_elapsed']) > 1e-6 or abs(r_ev['r_mfe'] - w_ev['r_mfe']) > 1e-6:
                mismatches.append(f"id={sid}: metric mismatch ref={r_ev} watcher={w_ev}")

        print(
            f"[PARITY_H2] checked_b0_trades={h2_b0_checked} ref_exits={len(ref_ids)} "
            f"watcher_exits={len(w_ids)} mismatches={len(mismatches)}",
            flush=True,
        )
        for sid in sorted(ref_ids & w_ids)[:5]:
            print(f"  sample_match id={sid} trig={pd.Timestamp(ref_exits[sid]['t_ns'])} sigma={ref_exits[sid]['sigma_elapsed']:.3f} r_mfe={ref_exits[sid]['r_mfe']:.4f}", flush=True)
        self.assertGreaterEqual(len(ref_ids), 15)
        self.assertEqual(mismatches, [])

    def test_b_freshness_guard(self):
        """(b) Bars older than 2 min (or absent/future-only) -> STALE and decide nothing."""
        bars = _make_bars('2026-11-27 09:50:00', 25, lambda i: 20000.0 + (2.0 if i % 2 == 0 else 0.0))
        denoms = {
            'sessionDate': '2026-11-27',
            'units': {'LEVEL|VALUE_FADE|LONG|RTH': {'d_pts': 20.0, 'm_min': 10, 'src': 'unit', 'n_unit': 20}},
        }
        trade = {
            'setup_id': 9001, 'setup_type': 'PD_VAL_FADE_LONG', 'is_rth': True,
            'stop_level': 19960.0, 'avg_fill_price': 20000.0,
            'fill_ts': dt.datetime(2026, 11, 27, 9, 55, 0),
        }
        # Bars run 09:50..10:14 (latest closed at 10:15:00); crossing happens right on 10:14:00 (S=40.0, D=20.0)
        bar_idx = STE.build_vol_clock_bar_index(bars)

        # 1) now = 10:15:06 -> 10:14 bar closed 0.1m ago -> FRESH -> WOULD_CLOSE
        res_ok = W.evaluate_open_trade(trade, denoms, bar_idx, bars, dt.datetime(2026, 11, 27, 10, 15, 6), '2026-11-27', self.classifier)
        self.assertEqual(res_ok['state'], 'WOULD_CLOSE')

        # 2) now = 10:16:06 -> 10:14 bar closed 1.1m ago (1-bar ingest lag) -> still FRESH
        res_lag1 = W.evaluate_open_trade(trade, denoms, bar_idx, bars, dt.datetime(2026, 11, 27, 10, 16, 6), '2026-11-27', self.classifier)
        self.assertEqual(res_lag1['state'], 'WOULD_CLOSE')

        # 3) now = 10:17:06 -> 10:14 bar closed 2.1m ago (> 2.0m) -> STALE, decides nothing!
        res_stale = W.evaluate_open_trade(trade, denoms, bar_idx, bars, dt.datetime(2026, 11, 27, 10, 17, 6), '2026-11-27', self.classifier)
        self.assertEqual(res_stale['state'], 'STALE')
        self.assertGreater(res_stale['stale_minutes'], 2.0)

        # 4) Empty bars -> STALE
        empty_df = pd.DataFrame(columns=['ts', 'open', 'high', 'low', 'close'])
        res_empty = W.evaluate_open_trade(trade, denoms, STE.build_vol_clock_bar_index(empty_df), empty_df, dt.datetime(2026, 11, 27, 10, 15, 6), '2026-11-27', self.classifier)
        self.assertEqual(res_empty['state'], 'STALE')

        # 5) Future bar only -> ignored by cv-118 -> STALE
        fut_bars = _make_bars('2026-11-27 10:15:00', 3, lambda i: 20000.0)
        res_fut = W.evaluate_open_trade(trade, denoms, STE.build_vol_clock_bar_index(fut_bars), fut_bars, dt.datetime(2026, 11, 27, 10, 15, 6), '2026-11-27', self.classifier)
        self.assertEqual(res_fut['state'], 'STALE')

    def test_c_no_order_guarantee(self):
        """(c) Grep/AST guarantee: watcher imports zero order modules and writes ONLY vol_clock_shadow_events."""
        forbidden_imports = (
            'sierraChart', 'orderSweep', 'reconciliation', 'dtcClient',
            'amtTellOrders', 'vacuumLiveOrders', 'turnSignalOrders', 'odteOrbOrders',
        )
        write_re = re.compile(r'\b(INSERT\s+INTO|UPDATE\s+|DELETE\s+FROM|DROP\s+|ALTER\s+|TRUNCATE\s+)\s*([a-zA-Z0-9_.]+)?', re.IGNORECASE)
        for fname in ('watcher.py', 'common.py', 'publish_denoms.py'):
            fpath = os.path.join(HERE, fname)
            with open(fpath, 'r', encoding='utf-8') as fh:
                src = fh.read()
            for mod in forbidden_imports:
                self.assertNotIn(mod, src, f'{fname} must not reference order module {mod}')
            tree = ast.parse(src, filename=fpath)
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for m in write_re.finditer(node.value):
                        verb = m.group(1).upper()
                        tbl = (m.group(2) or '').lower()
                        self.assertTrue(
                            verb.startswith('INSERT') and tbl == 'vol_clock_shadow_events',
                            f'Forbidden SQL write in {fname}: {m.group(0)}',
                        )

    def test_d_exclusions_and_stacked_positions(self):
        """(d) Excludes AMT_TELL_*, ODTE_ORB_*, VACUUM_EXP_*, SIM_FORWARD_TEST; handles stacked slots."""
        # Dynamically load SIM_FORWARD_TEST from JS
        sft = VC._node_eval("import { SIM_FORWARD_TEST } from './server/services/setupEligibility.js'; console.log(JSON.stringify([...SIM_FORWARD_TEST.keys()]));")
        self.assertGreaterEqual(len(sft), 12)
        self.classifier.preload(sft)

        excluded_cases = [
            ('AMT_TELL_LONG', 'AMT_TELL'),
            ('AMT_TELL_SHORT', 'AMT_TELL'),
            ('ODTE_ORB_LONG', 'ODTE_ORB'),
            ('ODTE_ORB_SHORT', 'ODTE_ORB'),
            ('VACUUM_EXP_LONG', 'VACUUM_EXP'),
            ('VACUUM_EXP_TURN_SHORT', 'VACUUM_EXP'),
        ] + [(st, 'SIM_FORWARD_TEST') for st in sft]

        bars = _make_bars('2026-11-27 09:50:00', 25, lambda i: 20000.0)
        b_idx = STE.build_vol_clock_bar_index(bars)
        denoms = {'sessionDate': '2026-11-27', 'units': {}}
        now_et = dt.datetime(2026, 11, 27, 10, 14, 6)

        for st, expected_reason in excluded_cases:
            res = W.evaluate_open_trade(
                {'setup_id': 1, 'setup_type': st, 'is_rth': True, 'stop_level': 19980.0, 'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 10, 0, 0)},
                denoms, b_idx, bars, now_et, '2026-11-27', self.classifier,
            )
            self.assertEqual(res['state'], 'EXCLUDED', f'{st} must be excluded')
            self.assertEqual(res['reason'], expected_reason)

        # Stacked same-direction positions (slot 1 entered earlier -> WOULD_CLOSE on 10:13; slot 2 entered later -> NOT_YET)
        osc_bars = _make_bars('2026-11-27 09:50:00', 25, lambda i: 20000.0 + (1.0 if i % 2 == 0 else 0.0))
        osc_idx = STE.build_vol_clock_bar_index(osc_bars)
        denoms_stk = {
            'sessionDate': '2026-11-27',
            'units': {'LEVEL|VALUE_FADE|LONG|RTH': {'d_pts': 7.0, 'm_min': 10, 'src': 'unit', 'n_unit': 20}},
        }
        t1 = {'setup_id': 101, 'setup_type': 'PD_VAL_FADE_LONG', 'is_rth': True, 'stop_level': 19960.0, 'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 10, 0, 0), 'position_slot': 1}
        t2 = {'setup_id': 102, 'setup_type': 'PD_VAL_FADE_LONG', 'is_rth': True, 'stop_level': 19960.0, 'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 10, 10, 0), 'position_slot': 2}
        r1 = W.evaluate_open_trade(t1, denoms_stk, osc_idx, osc_bars, now_et, '2026-11-27', self.classifier)
        r2 = W.evaluate_open_trade(t2, denoms_stk, osc_idx, osc_bars, now_et, '2026-11-27', self.classifier)
        self.assertEqual(r1['state'], 'WOULD_CLOSE')
        self.assertEqual(r2['state'], 'NOT_YET')

    def test_e_restart_idempotence_blindness_and_refuse_missing_table(self):
        """(e) Restart idempotence (no duplicate WOULD_CLOSE), missing-table refusal, and blind counts JSON."""
        with tempfile.TemporaryDirectory() as tmp:
            denoms_path = os.path.join(tmp, 'denoms.json')
            hb_path = os.path.join(tmp, 'hb.json')
            counts_path = os.path.join(tmp, 'forward_shadow_counts.json')
            cache_path = os.path.join(tmp, 'state_cache.json')

            # Seed existing sibling key to verify cv-130 merge preservation
            with open(counts_path, 'w', encoding='utf-8') as fh:
                json.dump({'tellBarSpeed': {'flagged': 3}}, fh)

            with open(denoms_path, 'w', encoding='utf-8') as fh:
                json.dump({
                    'sessionDate': '2026-11-27',
                    'units': {'LEVEL|VALUE_FADE|LONG|RTH': {'d_pts': 4.0, 'm_min': 8, 'src': 'unit', 'n_unit': 25, 'n_denom_samples': 25}},
                }, fh)

            bars = _make_bars('2026-11-27 09:50:00', 30, lambda i: 20000.0 + (1.0 if i % 2 == 0 else 0.0))
            state = {
                'table_exists': False,
                'events': [],
                'bars': bars,
                'trades': [
                    {
                        'setup_id': 5001, 'setup_type': 'PD_VAL_FADE_LONG', 'trade_date': '2026-11-27',
                        'fired_at': dt.datetime(2026, 11, 27, 9, 59, 0), 'is_rth': True, 'stop_level': 19980.0,
                        'origin_status': 'ACTIVE', 'status': 'ACTIVE', 'resolved_at': None,
                        'order_placement_id': 7001, 'entry_status': 'FILLED', 'filled_quantity': 1,
                        'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 10, 0, 0),
                        'position_slot': 1, 'position_open': True,
                    },
                    {
                        # Excluded SIM_FORWARD_TEST trade must never be logged
                        'setup_id': 5002, 'setup_type': 'STOP_SWEEP_LONG', 'trade_date': '2026-11-27',
                        'fired_at': dt.datetime(2026, 11, 27, 9, 59, 0), 'is_rth': True, 'stop_level': 19980.0,
                        'origin_status': 'ACTIVE', 'status': 'ACTIVE', 'resolved_at': None,
                        'order_placement_id': 7002, 'entry_status': 'FILLED', 'filled_quantity': 1,
                        'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 10, 0, 0),
                        'position_slot': 2, 'position_open': True,
                    },
                ],
            }
            conn = FakeConn(state)
            w1 = W.VolClockWatcher(conn=conn, denoms_path=denoms_path, heartbeat_path=hb_path, counts_path=counts_path, state_cache_path=cache_path, classifier=self.classifier, calendar=self.calendar)

            # 1) Refuses when table missing
            with self.assertRaises(RuntimeError) as ctx:
                w1.ensure_table_exists()
            self.assertIn('vol_clock_shadow_events', str(ctx.exception))

            state['table_exists'] = True
            w1.ensure_table_exists()
            w1.hydrate_from_db()

            # 2) Cycle at 10:02:06 (S=2, D=4 -> sigma=0.5) -> NOT_YET
            w1.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 2, 6, tzinfo=VC.ET))
            self.assertEqual([e['state'] for e in state['events']], ['NOT_YET'])

            # 3) Cycle at 10:03:06 -> still NOT_YET -> no duplicate NOT_YET row
            w1.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 3, 6, tzinfo=VC.ET))
            self.assertEqual(len(state['events']), 1)

            # 4) Cycle at 10:08:06 (8 bars, S=8, D=4 -> sigma=2.0, mfe=0.5/20=0.025 < 0.10) -> WOULD_CLOSE
            w1.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 8, 6, tzinfo=VC.ET))
            self.assertEqual([e['state'] for e in state['events']], ['NOT_YET', 'WOULD_CLOSE'])
            wc = state['events'][1]
            self.assertAlmostEqual(wc['sigma_elapsed'], 2.0, places=6)
            self.assertAlmostEqual(wc['mfe_r'], 0.075, places=6)
            self.assertIsNotNone(wc['price_at_decision'])

            # 5) Simulate restart: new VolClockWatcher hydrated from DB runs again -> ZERO duplicate WOULD_CLOSE!
            w2 = W.VolClockWatcher(conn=conn, denoms_path=denoms_path, heartbeat_path=hb_path, counts_path=counts_path, state_cache_path=cache_path, classifier=self.classifier, calendar=self.calendar)
            w2.hydrate_from_db()
            w2.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 9, 6, tzinfo=VC.ET))
            w2.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 25, 6, tzinfo=VC.ET))  # even if stale later!
            self.assertEqual([e['state'] for e in state['events']], ['NOT_YET', 'WOULD_CLOSE'])

            # 6) System resolves trade -> emits CLOSED_BY_SYSTEM once, idempotent across subsequent cycle
            state['trades'][0]['status'] = 'RESOLVED'
            state['trades'][0]['resolved_at'] = dt.datetime(2026, 11, 27, 10, 26, 0)
            w2.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 26, 6, tzinfo=VC.ET))
            w2.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 27, 6, tzinfo=VC.ET))
            self.assertEqual([e['state'] for e in state['events']], ['NOT_YET', 'WOULD_CLOSE', 'CLOSED_BY_SYSTEM'])

            # 7) Counts JSON preserves tellBarSpeed and contains ZERO P&L / price fields
            merged = json.load(open(counts_path, 'r', encoding='utf-8'))
            self.assertEqual(merged['tellBarSpeed']['flagged'], 3)
            vc_block = merged['volClockLive']
            self.assertEqual(vc_block['trades_watched'], 1)
            self.assertEqual(vc_block['would_close'], 1)
            for forbidden_k in ('pnl', 'actual_pnl', 'broker_pnl', 'price', 'price_at_decision', 'fill_price'):
                self.assertNotIn(forbidden_k, vc_block)

    def test_f_publisher_sealed_guard(self):
        """(f) Publisher refuses sealed dates 2025-05-17..2026-06-14."""
        bad_df = pd.DataFrame([{'eff_session_date': '2026-05-20', 'session_date': '2026-05-20'}])
        with self.assertRaises(ValueError):
            PD.build_denoms_payload(target_session='2026-05-21', fires_df=bad_df, bars_df=pd.DataFrame())

    def test_g_regression_1_stop_order_risk_and_no_risk(self):
        """Regression #1 (J118): filled past stop_level uses STOP order price; no STOP row logs NO_RISK & counts in openWatched."""
        with tempfile.TemporaryDirectory() as tmp:
            denoms_path = os.path.join(tmp, 'denoms.json')
            hb_path = os.path.join(tmp, 'hb.json')
            counts_path = os.path.join(tmp, 'counts.json')
            cache_path = os.path.join(tmp, 'cache.json')
            with open(denoms_path, 'w', encoding='utf-8') as fh:
                json.dump({
                    'sessionDate': '2026-11-27',
                    'units': {'LEVEL|VALUE_FADE|LONG|RTH': {'d_pts': 20.0, 'm_min': 8, 'src': 'unit', 'n_unit': 25}},
                }, fh)

            bars = _make_bars('2026-11-27 10:20:00', 20, lambda i: 29788.0 + (0.5 if i % 2 == 0 else 0.0))
            state = {
                'table_exists': True,
                'events': [],
                'bars': bars,
                'trades': [
                    # 1) Filled past active_setups.stop_level (29792.0 > 29787.75), WITH live STOP row at 29772.75 -> risk=15.0
                    {
                        'setup_id': 136194, 'setup_type': 'PD_VAL_FADE_LONG', 'trade_date': '2026-11-27',
                        'fired_at': dt.datetime(2026, 11, 27, 10, 31, 0), 'is_rth': True, 'stop_level': 29792.0,
                        'origin_status': 'ACTIVE', 'status': 'ACTIVE', 'resolved_at': None,
                        'order_placement_id': 2112, 'entry_side': 'BUY', 'entry_status': 'FILLED', 'filled_quantity': 1,
                        'avg_fill_price': 29787.75, 'fill_ts': dt.datetime(2026, 11, 27, 10, 32, 20),
                        'position_slot': 1, 'position_open': True,
                        'stop_order_price': 29772.75, 'stop_order_status': 'OPEN',
                    },
                    # 2) Filled past stop_level with NO STOP row -> logs NO_RISK (never silently dropped)
                    {
                        'setup_id': 136195, 'setup_type': 'PD_VAL_FADE_LONG', 'trade_date': '2026-11-27',
                        'fired_at': dt.datetime(2026, 11, 27, 10, 31, 0), 'is_rth': True, 'stop_level': 29792.0,
                        'origin_status': 'ACTIVE', 'status': 'ACTIVE', 'resolved_at': None,
                        'order_placement_id': 2113, 'entry_side': 'BUY', 'entry_status': 'FILLED', 'filled_quantity': 1,
                        'avg_fill_price': 29787.75, 'fill_ts': dt.datetime(2026, 11, 27, 10, 32, 20),
                        'position_slot': 2, 'position_open': True,
                        'stop_order_price': None, 'stop_order_status': None,
                    },
                ],
            }
            w = W.VolClockWatcher(conn=FakeConn(state), denoms_path=denoms_path, heartbeat_path=hb_path, counts_path=counts_path, state_cache_path=cache_path, classifier=self.classifier, calendar=self.calendar)
            hb1 = w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 35, 15, tzinfo=VC.ET))
            self.assertEqual(len(state['events']), 2)
            by_sid = {e['setup_id']: e for e in state['events']}
            self.assertEqual(by_sid[136194]['state'], 'NOT_YET')
            self.assertAlmostEqual(by_sid[136194]['risk_pts'], 15.0, places=4)
            self.assertAlmostEqual(by_sid[136194]['stop_level'], 29772.75, places=4)
            self.assertEqual(by_sid[136195]['state'], 'NO_RISK')
            self.assertEqual(by_sid[136195]['reason'], 'NON_POSITIVE_RISK')
            self.assertEqual(hb1['evaluatedWatched'], 1)
            self.assertEqual(hb1['noRiskCount'], 1)
            self.assertEqual(hb1['openWatched'], 2)
            self.assertEqual(hb1['openWatched'], hb1['evaluatedWatched'] + hb1['noRiskCount'])

            # When protection.js subsequently places STOP order for 136195, next 15s poll transitions NO_RISK -> NOT_YET
            state['trades'][1]['stop_order_price'] = 29772.75
            state['trades'][1]['stop_order_status'] = 'OPEN'
            hb2 = w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 35, 30, tzinfo=VC.ET))
            self.assertEqual([e['state'] for e in state['events'] if e['setup_id'] == 136195], ['NO_RISK', 'NOT_YET'])
            self.assertEqual(hb2['evaluatedWatched'], 2)
            self.assertEqual(hb2['noRiskCount'], 0)
            self.assertEqual(hb2['openWatched'], 2)

    def test_h_regression_2_missed_while_stale_synthetic(self):
        """Regression #2 (J118): retrospective crossing during STALE/downtime logs MISSED_WHILE_STALE once (with current r_mfe) and never WOULD_CLOSE."""
        with tempfile.TemporaryDirectory() as tmp:
            denoms_path = os.path.join(tmp, 'denoms.json')
            hb_path = os.path.join(tmp, 'hb.json')
            counts_path = os.path.join(tmp, 'counts.json')
            cache_path = os.path.join(tmp, 'cache.json')
            with open(denoms_path, 'w', encoding='utf-8') as fh:
                json.dump({
                    'sessionDate': '2026-11-27',
                    'units': {'LEVEL|VALUE_FADE|LONG|RTH': {'d_pts': 4.0, 'm_min': 8, 'src': 'unit', 'n_unit': 25}},
                }, fh)

            # Reproduce J118 #2: fill at 09:55, risk=20 (stop=19980, fill=20000), crossing at 10:02 with r_mfe=0.075 < 0.10,
            # followed by rally to +16 pts (0.80R) by 10:11 (evaluated at 10:12:06 after STALE spell/downtime).
            rows = []
            t0 = pd.Timestamp('2026-11-27 09:50:00')
            for i in range(25):  # 09:50..10:14
                ts = t0 + pd.Timedelta(minutes=i)
                if i <= 12:  # 09:50..10:02 -> oscillates by 1pt, high=20001.5 (r_mfe = 1.5/20 = 0.075)
                    c = 20000.0 + (1.0 if i % 2 == 0 else 0.0)
                    hi = 20001.5 if i == 12 else c + 0.5
                    lo = c - 0.5
                else:  # 10:03..10:14 -> rallies to +16 pts (0.80R)
                    c = 20015.0
                    hi = 20016.0
                    lo = 20001.0
                rows.append({'ts': ts, 'open': c, 'high': hi, 'low': lo, 'close': c})
            bars = pd.DataFrame(rows)

            state = {
                'table_exists': True,
                'events': [],
                'bars': bars,
                'trades': [{
                    'setup_id': 6001, 'setup_type': 'PD_VAL_FADE_LONG', 'trade_date': '2026-11-27',
                    'fired_at': dt.datetime(2026, 11, 27, 9, 54, 0), 'is_rth': True, 'stop_level': 19980.0,
                    'origin_status': 'ACTIVE', 'status': 'ACTIVE', 'resolved_at': None,
                    'order_placement_id': 8001, 'entry_side': 'BUY', 'entry_status': 'FILLED', 'filled_quantity': 1,
                    'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 9, 55, 0),
                    'position_slot': 1, 'position_open': True,
                }],
            }
            conn = FakeConn(state)
            w1 = W.VolClockWatcher(conn=conn, denoms_path=denoms_path, heartbeat_path=hb_path, counts_path=counts_path, state_cache_path=cache_path, classifier=self.classifier, calendar=self.calendar)
            # First run happens at 10:12:06 (after STALE spell or restart downtime covering 10:03..10:11)
            hb = w1.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 12, 6, tzinfo=VC.ET))
            self.assertEqual([e['state'] for e in state['events']], ['MISSED_WHILE_STALE'])
            ev = state['events'][0]
            self.assertEqual(ev['crossing_bar_ts'], dt.datetime(2026, 11, 27, 10, 2, 0))
            self.assertAlmostEqual(ev['mfe_r'], 0.80, places=4)
            self.assertEqual(hb['wouldClose'], 0)
            self.assertEqual(hb['missedWhileStale'], 1)

            # Subsequent cycles & restart never emit duplicate MISSED_WHILE_STALE and never emit WOULD_CLOSE
            w2 = W.VolClockWatcher(conn=conn, denoms_path=denoms_path, heartbeat_path=hb_path, counts_path=counts_path, state_cache_path=cache_path, classifier=self.classifier, calendar=self.calendar)
            w2.hydrate_from_db()
            w2.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 13, 6, tzinfo=VC.ET))
            w2.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 14, 6, tzinfo=VC.ET))
            self.assertEqual([e['state'] for e in state['events']], ['MISSED_WHILE_STALE'])

            # Still transitions cleanly to CLOSED_BY_SYSTEM on resolve
            state['trades'][0]['status'] = 'RESOLVED'
            state['trades'][0]['resolved_at'] = dt.datetime(2026, 11, 27, 10, 15, 0)
            w2.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 15, 15, tzinfo=VC.ET))
            self.assertEqual([e['state'] for e in state['events']], ['MISSED_WHILE_STALE', 'CLOSED_BY_SYSTEM'])

    def test_i_regression_3_event_driven_15s_and_decision_latency(self):
        """Regression #3 (J118): 15s polling evaluates when latest bar advances; records decision latency per event & median in heartbeat."""
        with tempfile.TemporaryDirectory() as tmp:
            denoms_path = os.path.join(tmp, 'denoms.json')
            hb_path = os.path.join(tmp, 'hb.json')
            counts_path = os.path.join(tmp, 'counts.json')
            cache_path = os.path.join(tmp, 'cache.json')
            with open(denoms_path, 'w', encoding='utf-8') as fh:
                json.dump({
                    'sessionDate': '2026-11-27',
                    'units': {'LEVEL|VALUE_FADE|LONG|RTH': {'d_pts': 4.0, 'm_min': 8, 'src': 'unit', 'n_unit': 25}},
                }, fh)

            # Bars 09:50..10:06 initially available; 10:07 arrives at 10:08:45 (45s latency)
            all_bars = _make_bars('2026-11-27 09:50:00', 20, lambda i: 20000.0 + (1.0 if i % 2 == 0 else 0.0))
            state = {
                'table_exists': True,
                'events': [],
                'bars': all_bars[all_bars['ts'] <= pd.Timestamp('2026-11-27 10:06:00')].copy(),
                'trades': [{
                    'setup_id': 7001, 'setup_type': 'PD_VAL_FADE_LONG', 'trade_date': '2026-11-27',
                    'fired_at': dt.datetime(2026, 11, 27, 9, 59, 0), 'is_rth': True, 'stop_level': 19980.0,
                    'origin_status': 'ACTIVE', 'status': 'ACTIVE', 'resolved_at': None,
                    'order_placement_id': 9001, 'entry_side': 'BUY', 'entry_status': 'FILLED', 'filled_quantity': 1,
                    'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 10, 0, 0),
                    'position_slot': 1, 'position_open': True,
                }],
            }
            w = W.VolClockWatcher(conn=FakeConn(state), denoms_path=denoms_path, heartbeat_path=hb_path, counts_path=counts_path, state_cache_path=cache_path, classifier=self.classifier, calendar=self.calendar)

            eval_calls = 0
            orig_eval = W.evaluate_open_trade

            def _counting_eval(*args, **kwargs):
                nonlocal eval_calls
                eval_calls += 1
                return orig_eval(*args, **kwargs)

            W.evaluate_open_trade = _counting_eval
            try:
                # 10:08:00 -> latest bar is 10:06:00 (closed 10:07:00, latency = 60.0s) -> evaluates NOT_YET
                hb0 = w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 8, 0, tzinfo=VC.ET))
                self.assertEqual(eval_calls, 1)
                self.assertEqual(state['events'][0]['state'], 'NOT_YET')
                self.assertAlmostEqual(state['events'][0]['decision_latency_sec'], 60.0, places=3)
                self.assertAlmostEqual(hb0['medianDecisionLatencySec'], 60.0, places=3)

                # 10:08:15 & 10:08:30 -> latest bar STILL 10:06:00 -> skipped by event-driven guard!
                w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 8, 15, tzinfo=VC.ET))
                w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 8, 30, tzinfo=VC.ET))
                self.assertEqual(eval_calls, 1)

                # Bar 10:07:00 ingested at ~10:08:42; 10:08:45 poll catches bar advance immediately (45.0s latency)!
                state['bars'] = all_bars[all_bars['ts'] <= pd.Timestamp('2026-11-27 10:07:00')].copy()
                hb1 = w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 8, 45, tzinfo=VC.ET))
                self.assertEqual(eval_calls, 2)
                self.assertEqual([e['state'] for e in state['events']], ['NOT_YET', 'WOULD_CLOSE'])
                self.assertAlmostEqual(state['events'][1]['decision_latency_sec'], 45.0, places=3)
                self.assertAlmostEqual(hb1['medianDecisionLatencySec'], 52.5, places=3)
            finally:
                W.evaluate_open_trade = orig_eval

    def test_j_regression_4_recent_errors_and_healthy_clear(self):
        """Regression #4 (J118): heartbeat errors reflect last 10 minutes + lastErrorTs; healthy cycle resets consecutiveErrors and ages out after 10m."""
        with tempfile.TemporaryDirectory() as tmp:
            denoms_path = os.path.join(tmp, 'denoms.json')
            hb_path = os.path.join(tmp, 'hb.json')
            counts_path = os.path.join(tmp, 'counts.json')
            cache_path = os.path.join(tmp, 'cache.json')
            with open(denoms_path, 'w', encoding='utf-8') as fh:
                json.dump({'sessionDate': '2026-11-27', 'units': {}}, fh)
            state = {'table_exists': True, 'events': [], 'bars': pd.DataFrame(columns=['ts', 'open', 'high', 'low', 'close']), 'trades': []}
            w = W.VolClockWatcher(conn=FakeConn(state), denoms_path=denoms_path, heartbeat_path=hb_path, counts_path=counts_path, state_cache_path=cache_path, classifier=self.classifier, calendar=self.calendar)

            t_err = dt.datetime(2026, 11, 27, 10, 0, 0, tzinfo=VC.ET)
            w.record_error(RuntimeError('transient DB glitch'), now_et=t_err)
            self.assertEqual(w.errors, 1)
            self.assertEqual(w.consecutive_errors, 1)
            self.assertIsNotNone(w.last_error_ts)

            # 15s later: healthy cycle resets consecutiveErrors=0 while keeping recent 10m error count & lastErrorTs
            hb_rec = w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 0, 15, tzinfo=VC.ET))
            self.assertTrue(hb_rec['ok'])
            self.assertEqual(hb_rec['consecutiveErrors'], 0)
            self.assertEqual(hb_rec['errors'], 1)
            self.assertIsNotNone(hb_rec['lastErrorTs'])

            # >10 min later: recent 10m error window clears to 0
            hb_clean = w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 10, 30, tzinfo=VC.ET))
            self.assertEqual(hb_clean['errors'], 0)
            self.assertEqual(hb_clean['consecutiveErrors'], 0)

    def test_k_regression_6_canceled_partial_contextual_dir_and_offhours_stale(self):
        """Regression #6 (J118): CANCELED partial fills included; ZONE_EDGE_FADE matches publisher unit key or NO_DENOM; no STALE outside LIVE."""
        with tempfile.TemporaryDirectory() as tmp:
            denoms_path = os.path.join(tmp, 'denoms.json')
            hb_path = os.path.join(tmp, 'hb.json')
            counts_path = os.path.join(tmp, 'counts.json')
            cache_path = os.path.join(tmp, 'cache.json')
            with open(denoms_path, 'w', encoding='utf-8') as fh:
                json.dump({
                    'sessionDate': '2026-11-27',
                    'units': {'LEVEL|VALUE_FADE|LONG|RTH': {'d_pts': 20.0, 'm_min': 8, 'src': 'unit', 'n_unit': 25}},
                }, fh)

            bars = _make_bars('2026-11-27 10:00:00', 15, lambda i: 20000.0 + (0.5 if i % 2 == 0 else 0.0))
            state = {
                'table_exists': True,
                'events': [],
                'bars': bars,
                'trades': [
                    # 1) CANCELED ENTRY with filled_quantity > 0 and position_open=True + ZONE_EDGE_FADE BUY -> matches LEVEL|VALUE_FADE|LONG|RTH
                    {
                        'setup_id': 8101, 'setup_type': 'ZONE_EDGE_FADE', 'trade_date': '2026-11-27',
                        'fired_at': dt.datetime(2026, 11, 27, 10, 5, 0), 'is_rth': True, 'stop_level': 19980.0, 't1_level': 20040.0,
                        'origin_status': 'ACTIVE', 'status': 'ACTIVE', 'resolved_at': None,
                        'order_placement_id': 9101, 'entry_side': 'BUY', 'entry_status': 'CANCELED', 'filled_quantity': 1,
                        'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 10, 6, 0),
                        'position_slot': 1, 'position_open': True,
                    },
                    # 2) ZONE_EDGE_FADE SELL -> LEVEL|VALUE_FADE|SHORT|RTH (absent from denoms -> NO_DENOM explicitly)
                    {
                        'setup_id': 8102, 'setup_type': 'ZONE_EDGE_FADE', 'trade_date': '2026-11-27',
                        'fired_at': dt.datetime(2026, 11, 27, 10, 5, 0), 'is_rth': True, 'stop_level': 20020.0, 't1_level': 19960.0,
                        'origin_status': 'ACTIVE', 'status': 'ACTIVE', 'resolved_at': None,
                        'order_placement_id': 9102, 'entry_side': 'SELL', 'entry_status': 'FILLED', 'filled_quantity': 1,
                        'avg_fill_price': 20000.0, 'fill_ts': dt.datetime(2026, 11, 27, 10, 6, 0),
                        'position_slot': 2, 'position_open': True,
                    },
                ],
            }
            w = W.VolClockWatcher(conn=FakeConn(state), denoms_path=denoms_path, heartbeat_path=hb_path, counts_path=counts_path, state_cache_path=cache_path, classifier=self.classifier, calendar=self.calendar)
            w.run_cycle(now_et=dt.datetime(2026, 11, 27, 10, 15, 0, tzinfo=VC.ET))
            by_sid = {e['setup_id']: e for e in state['events']}
            self.assertEqual(by_sid[8101]['state'], 'NOT_YET')
            self.assertEqual(by_sid[8101]['unit_dir'], 'LEVEL|VALUE_FADE|LONG|RTH')
            self.assertEqual(by_sid[8102]['state'], 'NO_DENOM')
            self.assertEqual(by_sid[8102]['unit_dir'], 'LEVEL|VALUE_FADE|SHORT|RTH')

            # Outside LIVE sessions (EARLY_CLOSE after close, 17:00-18:00 GAP, weekend, holiday): ZERO STALE rows inserted!
            off_hours_times = [
                dt.datetime(2026, 11, 27, 13, 20, 0, tzinfo=VC.ET),  # EARLY_CLOSE (day after Thanksgiving, 13:15 close)
                dt.datetime(2026, 11, 27, 17, 30, 0, tzinfo=VC.ET),  # 17:00-18:00 GAP
                dt.datetime(2026, 11, 28, 12, 0, 0, tzinfo=VC.ET),   # Weekend
                dt.datetime(2026, 11, 26, 10, 0, 0, tzinfo=VC.ET),   # Thanksgiving holiday
            ]
            for off_t in off_hours_times:
                hb_off = w.run_cycle(now_et=off_t)
                self.assertIn(hb_off['state'], ('EARLY_CLOSE', 'GAP', 'CLOSED', 'HOLIDAY'))
            self.assertEqual([e for e in state['events'] if e['state'] == 'STALE'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
