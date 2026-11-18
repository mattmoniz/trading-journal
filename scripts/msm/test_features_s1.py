"""Tests for scripts/msm/features_s1.py.

Tests:
  (a) Exact OFI parity against stage0 ofi_<date>.parquet on all 5 pilot dates.
  (b) Hand-built synthetic BBO sequence with known CKS e_n, locked, crossed,
      snapshot, 6 s stall, backwards timestamp, valid-time-only TW means, and
      1 ms trade jitter margin.
  (c) Prefix invariance at 3 cut points on a real date (2026-06-15).
  (d) Mirror symmetry (P -> 2*p0 - P, bid <-> ask) on synthetic & real data.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/test_features_s1.py
"""
import gc
import os
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)

import features_s1 as fs1  # noqa: E402

STAGE0_DIR = os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage0')
STAGE0_DATES = ['2026-07-15', '2026-08-20', '2026-09-22', '2026-10-23', '2026-11-13']


def test_ofi_parity(dates=None):
    cols = ['sec_utc', 'ofi', 'n_bbo_changes', 'mean_bid_qty', 'mean_ask_qty', 'snapshot_flag']
    for d in (dates or STAGE0_DATES):
        bbo = pq.read_table(os.path.join(STAGE0_DIR, f'bbo_{d}.parquet'))
        ref = pq.read_table(os.path.join(STAGE0_DIR, f'ofi_{d}.parquet'))
        got = fs1.ofi_reference(bbo)
        for c in cols:
            a = got[c]
            b = ref[c].to_numpy(zero_copy_only=False)
            if len(a) != len(b):
                print(f'FAIL ofi_parity {d} col={c}: len {len(a)} != {len(b)}')
                return False
            if a.dtype.kind == 'f':
                ok = np.array_equal(a, b, equal_nan=True)
            else:
                ok = np.array_equal(a, b)
            if not ok:
                diff = np.flatnonzero(~(np.isnan(a) & np.isnan(b)) & (a != b))
                i0 = int(diff[0])
                print(f'FAIL ofi_parity {d} col={c}: {len(diff)} diffs, first at idx={i0} got={a[i0]} ref={b[i0]}')
                return False
        print(f'PASS ofi_parity {d} ({len(got["sec_utc"])} secs, all 6 cols exact)')
        del bbo, ref, got
        gc.collect()
        pa.default_memory_pool().release_unused()
    return True


def _make_synthetic():
    date_str = '2026-06-15'
    rth_s, _ = fs1.rth_bounds_utc_s(date_str)
    s0 = rth_s * 1_000_000

    # Build a synthetic sequence starting in second 0 (09:30:00 ET)
    # Sec 0:
    #   0.000s: valid (100.00 x 10, 100.50 x 5) -> baseline set, no e_n
    #   0.500s: valid (100.25 x 8, 100.50 x 5) -> bid up: e_n = +8
    # Sec 1:
    #   1.200s: locked (100.50 x 4, 100.50 x 4) -> INVALID (n_invalid=1), no e_n, baseline reset
    #   1.600s: valid (100.25 x 6, 100.75 x 6) -> first valid after invalid, no e_n, baseline=(100.25,6,100.75,6)
    # Sec 2:
    #   2.100s: crossed (101.00 x 3, 100.75 x 3) -> INVALID, no e_n, baseline reset
    #   2.400s: valid (100.25 x 6, 100.75 x 4) -> first valid after invalid, no e_n
    #   2.800s: valid (100.25 x 9, 100.75 x 4) -> bid same, qty 6->9: e_n = 9 - 6 = +3
    # Sec 3:
    #   3.300s: snapshot valid (100.00 x 12, 100.50 x 8) -> snapshot_flag=True, no e_n, baseline=(100.00,12,100.50,8)
    #   3.700s: valid (100.00 x 12, 100.25 x 5) -> ask down: e_n = -5
    # Sec 4..9: 6-second stall! Last update was at 3.700s, next update at 9.700s (dt = 6.0s >= 5.0s)
    #   9.700s: valid (100.00 x 15, 100.50 x 5) -> gap >= 5s, no e_n, baseline=(100.00,15,100.50,5)
    #   9.900s: valid (100.00 x 15, 100.50 x 2) -> ask same, qty 5->2: e_n = -2 + 5 = +3
    # Sec 10:
    #   10.200s: backwards timestamp! stamped 10.100s after 10.200s -> clamped to 10.200s
    #   10.200s: valid (100.00 x 15, 100.50 x 2) -> wait, let's change qty to 4: ask 2->4: e_n = -4 + 2 = -2
    #   10.100s (clamped to 10.200s): valid (100.00 x 10, 100.50 x 4) -> bid 15->10: e_n = 10 - 15 = -5
    rows = [
        (s0 + 0, 100.00, 10, 100.50, 5, False),
        (s0 + 500_000, 100.25, 8, 100.50, 5, False),
        (s0 + 1_200_000, 100.50, 4, 100.50, 4, False),
        (s0 + 1_600_000, 100.25, 6, 100.75, 6, False),
        (s0 + 2_100_000, 101.00, 3, 100.75, 3, False),
        (s0 + 2_400_000, 100.25, 6, 100.75, 4, False),
        (s0 + 2_800_000, 100.25, 9, 100.75, 4, False),
        (s0 + 3_300_000, 100.00, 12, 100.50, 8, True),
        (s0 + 3_700_000, 100.00, 12, 100.25, 5, False),
        (s0 + 9_700_000, 100.00, 15, 100.50, 5, False),
        (s0 + 9_900_000, 100.00, 15, 100.50, 2, False),
        (s0 + 10_200_000, 100.00, 15, 100.50, 4, False),
        (s0 + 10_100_000, 100.00, 10, 100.50, 4, False),
    ]
    bbo = {
        'ts_us': np.array([r[0] for r in rows], dtype=np.int64),
        'bid_px': np.array([r[1] for r in rows], dtype=np.float64),
        'bid_qty': np.array([r[2] for r in rows], dtype=np.int64),
        'ask_px': np.array([r[3] for r in rows], dtype=np.float64),
        'ask_qty': np.array([r[4] for r in rows], dtype=np.int64),
        'in_snapshot': np.array([r[5] for r in rows], dtype=bool),
    }
    # Trades:
    # - at s0 + 0_999_000 (exact 1 ms before sec 0 end s0 + 1_000_000 -> MUST BE EXCLUDED by < second_end - 1000!)
    # - at s0 + 0_998_999 (1001 us before sec 0 end -> INCLUDED for sec 0!)
    # - at s0 + 10_500_000 -> INCLUDED for sec 10
    trades = {
        'ts_us': np.array([s0 + 998_999, s0 + 999_000, s0 + 10_500_000], dtype=np.int64),
        'price': np.array([100.25, 100.50, 100.25], dtype=np.float64),
    }
    return date_str, bbo, trades


def test_synthetic():
    date_str, bbo, trades = _make_synthetic()
    df, stats = fs1.compute_features_and_stats(bbo, trades, date_str)
    assert len(df) == 23400, f'Expected 23400 rows, got {len(df)}'
    assert stats['backwards_clamps_total'] == 1, f'Expected 1 backwards clamp, got {stats["backwards_clamps_total"]}'
    assert stats['n_invalid_rth'] == 2, f'Expected 2 invalid updates, got {stats["n_invalid_rth"]}'

    # Check OFI per second
    expected_ofi = {0: 8, 1: 0, 2: 3, 3: -5, 4: 0, 9: 3, 10: -7}
    for s, exp in expected_ofi.items():
        got = int(df['ofi_1s'].iloc[s])
        assert got == exp, f'sec {s}: ofi_1s got {got} != {exp}'

    # Check n_valid / n_invalid / snapshot_flag
    assert int(df['n_valid'].iloc[1]) == 1 and int(df['n_invalid'].iloc[1]) == 1
    assert int(df['n_valid'].iloc[2]) == 2 and int(df['n_invalid'].iloc[2]) == 1
    assert bool(df['snapshot_flag'].iloc[3]) is True
    assert bool(df['snapshot_flag'].iloc[2]) is False

    # Check stall_flag: gap is [3.700s, 9.700s + 60s) = [3.7s, 69.7s) -> secs 3..69 inclusive
    stall = df['stall_flag'].to_numpy()
    assert not np.any(stall[:3]), 'stall_flag should be False for secs 0..2'
    assert np.all(stall[3:70]), 'stall_flag should be True for secs 3..69'
    assert not np.any(stall[70:]), 'stall_flag should be False for secs 70+'

    # Check valid-time-only TW spread in sec 0:
    # [0.0, 0.5): spread = 0.50 = 2 ticks; [0.5, 1.0): spread = 0.25 = 1 tick -> avg = 1.5 ticks
    assert np.isclose(df['tw_spread_ticks'].iloc[0], 1.5, atol=1e-12)
    # Sec 1: [1.0, 1.2) valid (0.25=1 tick, 0.2s), [1.2, 1.6) invalid (excluded!), [1.6, 2.0) valid (0.50=2 ticks, 0.4s)
    # TW spread = (0.2*1 + 0.4*2) / 0.6 = 1.0 / 0.6 = 5/3
    assert np.isclose(df['tw_spread_ticks'].iloc[1], 5.0 / 3.0, atol=1e-12)

    # Check 1 ms jitter margin in sec 0:
    # End of sec 0 valid state: bid=100.25 (qty 8), ask=100.50 (qty 5)
    # micro_end = (100.25*5 + 100.50*8) / 13 = 1305.25 / 13
    # Included trade is 100.25 at +998_999 us (NOT 100.50 at +999_000 us!)
    micro0 = (100.25 * 5 + 100.50 * 8) / 13.0
    exp_mdl0 = np.clip((micro0 - 100.25) / 0.125, -1.0, 1.0)
    assert np.isclose(df['mp_div_last_end'].iloc[0], exp_mdl0, atol=1e-12)
    assert np.isclose(df['last_age_s'].iloc[0], (1_000_000 - 998_999) / 1e6, atol=1e-12)

    print('PASS synthetic (CKS OFI, locked/crossed, snapshot, 6s stall, backwards clamp, TW valid-only, 1ms margin)')
    return True


def test_prefix_invariance():
    date_str = '2026-06-15'
    bbo_p = os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage1', 'bbo', f'bbo_{date_str}.parquet')
    tr_p = os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ', f'{date_str}.parquet')
    bbo = pq.read_table(bbo_p)
    trades = pq.read_table(tr_p, columns=['ts_us', 'price'])

    full = fs1.features_1s(bbo, trades, date_str)
    rth_s, _ = fs1.rth_bounds_utc_s(date_str)

    b_ts = bbo['ts_us'].to_numpy(zero_copy_only=False)
    t_ts = trades['ts_us'].to_numpy(zero_copy_only=False)

    # 3 cut points: 10:00:00 ET (+1800s), 12:30:00 ET (+10800s), 14:45:00 ET (+18900s)
    cuts = [1800, 10800, 18900]
    for k in cuts:
        T_s = rth_s + k
        T_us = T_s * 1_000_000
        bm = b_ts < T_us
        tm = t_ts < T_us
        b_sub = {c: bbo[c].to_numpy(zero_copy_only=False)[bm] for c in bbo.column_names}
        t_sub = {c: trades[c].to_numpy(zero_copy_only=False)[tm] for c in trades.column_names}
        sub = fs1.features_1s(b_sub, t_sub, date_str)

        f_head = full.iloc[:k]
        s_head = sub.iloc[:k]
        for c in full.columns:
            a = f_head[c].to_numpy()
            b = s_head[c].to_numpy()
            if a.dtype.kind == 'f':
                ok = np.array_equal(a, b, equal_nan=True)
            else:
                ok = np.array_equal(a, b)
            if not ok:
                print(f'FAIL prefix_invariance cut=+{k}s col={c}')
                return False
        print(f'PASS prefix_invariance {date_str} cut=+{k}s (all {len(full.columns)} cols exact)')
        del b_sub, t_sub, sub
        gc.collect()
        pa.default_memory_pool().release_unused()
    return True


def _mirror_inputs(bbo, trades, p0):
    b_m = {
        'ts_us': bbo['ts_us'],
        'bid_px': 2.0 * p0 - bbo['ask_px'],
        'ask_px': 2.0 * p0 - bbo['bid_px'],
        'bid_qty': bbo['ask_qty'],
        'ask_qty': bbo['bid_qty'],
        'in_snapshot': bbo['in_snapshot'],
    }
    t_m = {
        'ts_us': trades['ts_us'],
        'price': 2.0 * p0 - trades['price'],
    }
    return b_m, t_m


def test_mirror():
    # 1. Synthetic
    date_str, bbo, trades = _make_synthetic()
    df1 = fs1.features_1s(bbo, trades, date_str)
    bm, tm = _mirror_inputs(bbo, trades, p0=100.50)
    df2 = fs1.features_1s(bm, tm, date_str)

    for c in ['ofi_1s']:
        assert np.array_equal(df1[c].to_numpy(), -df2[c].to_numpy()), f'mirror {c} mismatch'
    for c in ['tw_mp_mid', 'mp_mid_end', 'mp_div_last_end']:
        a, b = df1[c].to_numpy(), -df2[c].to_numpy()
        assert np.allclose(a, b, atol=1e-12, rtol=0, equal_nan=True), f'mirror {c} mismatch'
    for c in ['spread_ticks_end', 'tw_spread_ticks', 'tw_depth']:
        a, b = df1[c].to_numpy(), df2[c].to_numpy()
        assert np.allclose(a, b, atol=1e-12, rtol=0, equal_nan=True), f'mirror {c} unchanged mismatch'

    # 2. Real date (2026-06-15)
    d_real = '2026-06-15'
    bbo_t = pq.read_table(os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage1', 'bbo', f'bbo_{d_real}.parquet'))
    tr_t = pq.read_table(os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ', f'{d_real}.parquet'), columns=['ts_us', 'price'])
    b_dict = {c: bbo_t[c].to_numpy(zero_copy_only=False) for c in bbo_t.column_names}
    t_dict = {c: tr_t[c].to_numpy(zero_copy_only=False) for c in tr_t.column_names}

    r1 = fs1.features_1s(b_dict, t_dict, d_real)
    bm_r, tm_r = _mirror_inputs(b_dict, t_dict, p0=30500.0)
    r2 = fs1.features_1s(bm_r, tm_r, d_real)

    assert np.array_equal(r1['ofi_1s'].to_numpy(), -r2['ofi_1s'].to_numpy()), 'real mirror ofi_1s mismatch'
    for c in ['tw_mp_mid', 'mp_mid_end', 'mp_div_last_end']:
        assert np.allclose(r1[c].to_numpy(), -r2[c].to_numpy(), atol=1e-12, rtol=0, equal_nan=True), f'real mirror {c} mismatch'
    for c in ['spread_ticks_end', 'tw_spread_ticks', 'tw_depth']:
        assert np.allclose(r1[c].to_numpy(), r2[c].to_numpy(), atol=1e-12, rtol=0, equal_nan=True), f'real mirror {c} unchanged mismatch'

    print('PASS mirror_symmetry (synthetic + real date 2026-06-15: negated & unchanged cols exact)')
    return True


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', choices=['ofi', 'synthetic', 'prefix', 'mirror'], default=None)
    ap.add_argument('--ofi-date', default=None)
    args = ap.parse_args()
    tests = {
        'ofi': lambda: test_ofi_parity([args.ofi_date] if args.ofi_date else None),
        'synthetic': test_synthetic,
        'prefix': test_prefix_invariance,
        'mirror': test_mirror,
    }
    run_list = [args.only] if args.only else ['ofi', 'synthetic', 'prefix', 'mirror']
    ok = True
    for name in run_list:
        ok = tests[name]() and ok
        gc.collect()
        pa.default_memory_pool().release_unused()
    if not ok:
        print('OVERALL: FAIL')
        sys.exit(1)
    print('OVERALL: PASS')
