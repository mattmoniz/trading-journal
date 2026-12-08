"""Row 393 (docs/TRADE_PATH_MAP_PREREG_20261208.md): trade-path map for break and run (DESCRIBE ONLY).
Population: scratch/edge_plan/break_more_trades/trades_NQ_BASE_with.parquet, cells IB_BO and ON_BO (2016-10-07..2025-05-16).
Stages: selftest | run
Usage:
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/trade_path_map.py selftest
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/trade_path_map.py run
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN_ROOT = '/home/mmoniz/trading-journal'
for _p in (HERE, os.path.join(MAIN_ROOT, 'scripts', 'edge_plan'), os.path.join(MAIN_ROOT, 'scripts')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bad_days as BD  # noqa: E402
import edge_rotation as ER  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import signal_bench as SB  # noqa: E402

V = ER.AC.L.V
MIN = 60_000_000_000
MULT = 2 * ER.ADR_FULL_NOW
COST = 3.0
CUTOFF_NS = pd.Timestamp('2025-05-16 23:59:59', tz='UTC').value
VIX1D_START = pd.Timestamp('2022-05-13')

DATA_DIR = os.path.join(MAIN_ROOT, 'scratch', 'edge_plan', 'trade_path_map')
BOOK_PATH = os.path.join(MAIN_ROOT, 'scratch', 'edge_plan', 'break_more_trades', 'trades_NQ_BASE_with.parquet')
VIX_PATH = os.path.join(DATA_DIR, 'vix_daily.parquet')
LOOK_PATH = os.path.join(DATA_DIR, 'look.txt')
MAP_PATH = os.path.join(DATA_DIR, 'map.parquet')
SUMMARY_PATH = os.path.join(DATA_DIR, 'summary.json')

CHECKPOINTS = (5, 15, 30, 60, 120)
WEEKDAY_NAMES = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')


def walk_trade_paths(ns, o, h, l, c, E, f=GBR.F):
    """Walk each trade from entry bar i0 to exit bar i_exit (inclusive), matching GBR.trades(B, E, f, True).
    Returns dict of per-trade path arrays.
    """
    a = np.searchsorted(ns, E['ns'].to_numpy()) + 1
    b = np.searchsorted(ns, E['end_ns'].to_numpy()) + 1
    n_ev = len(E)

    dd = E['d'].to_numpy(int)
    HH = E['H'].to_numpy(float)
    LL = E['L'].to_numpy(float)
    dist_arr = E['dist'].to_numpy(float)
    adr_arr = E['adr'].to_numpy(float)

    walk_code = np.full(n_ev, np.nan)
    walk_held = np.full(n_ev, np.nan)
    walk_gross = np.full(n_ev, np.nan)
    walk_entry = np.full(n_ev, np.nan)
    i0_arr = np.full(n_ev, -1, dtype=np.int64)
    i_exit_arr = np.full(n_ev, -1, dtype=np.int64)

    mfe_pts = np.full(n_ev, np.nan)
    mae_pts = np.full(n_ev, np.nan)
    mfe_min = np.full(n_ev, np.nan)
    mae_min = np.full(n_ev, np.nan)
    mfe_cp = {cp: np.full(n_ev, np.nan) for cp in CHECKPOINTS}
    mfe_target_share = np.full(n_ev, np.nan)

    for n in range(n_ev):
        i0, i1, d = int(a[n]), int(b[n]), int(dd[n])
        if i0 >= i1:
            continue
        e = float(o[i0])
        D = d * ((HH[n] if d == 1 else LL[n]) - e)
        if D <= 0:
            continue
        side = -d
        tg = GBR.grid(e + side * D, side == 1)
        stp = GBR.grid(e - side * f * D, side != 1)

        exit_idx = i1 - 1
        cd = 0
        px = float(c[i1 - 1])
        for k in range(i0, i1):
            hit_s = (l[k] <= stp) if side == 1 else (h[k] >= stp)
            hit_t = (h[k] >= tg) if side == 1 else (l[k] <= tg)
            if hit_s:
                cd = -1
                px = min(stp, float(o[k])) if side == 1 else max(stp, float(o[k]))
                exit_idx = k
                break
            if hit_t:
                cd = 1
                px = max(tg, float(o[k])) if side == 1 else min(tg, float(o[k]))
                exit_idx = k
                break

        walk_code[n] = cd
        walk_held[n] = exit_idx - i0 + 1
        walk_gross[n] = side * (px - e)
        walk_entry[n] = e
        i0_arr[n] = i0
        i_exit_arr[n] = exit_idx

        sl = slice(i0, exit_idx + 1)
        if side == 1:
            fav = np.maximum(0.0, h[sl] - e)
            adv = np.maximum(0.0, e - l[sl])
        else:
            fav = np.maximum(0.0, e - l[sl])
            adv = np.maximum(0.0, h[sl] - e)

        k_mfe = int(np.argmax(fav))
        k_mae = int(np.argmax(adv))
        mfe_val = float(fav[k_mfe])
        mae_val = float(adv[k_mae])
        mfe_pts[n] = mfe_val
        mae_pts[n] = mae_val
        t_rel = (ns[sl] - ns[i0]) // MIN
        mfe_min[n] = int(t_rel[k_mfe])
        mae_min[n] = int(t_rel[k_mae])

        ns_sl = ns[sl]
        t0 = ns[i0]
        for cp in CHECKPOINTS:
            mask_cp = ns_sl < (t0 + cp * MIN)
            mfe_cp[cp][n] = float(np.max(fav[mask_cp])) if mask_cp.any() else 0.0

        tdist = float(dist_arr[n])
        mfe_target_share[n] = mfe_val / tdist if tdist > 0 else np.nan

    out = dict(
        walk_code=walk_code,
        walk_held=walk_held,
        walk_gross=walk_gross,
        walk_entry=walk_entry,
        i0=i0_arr,
        i_exit=i_exit_arr,
        mfe_pts=mfe_pts,
        mae_pts=mae_pts,
        mfe_min=mfe_min,
        mae_min=mae_min,
        mfe_adr=mfe_pts / adr_arr,
        mae_adr=mae_pts / adr_arr,
        mfe_target_share=mfe_target_share,
        ran_then_stopped_25=(walk_code == -1) & (mfe_target_share >= 0.25),
        ran_then_stopped_50=(walk_code == -1) & (mfe_target_share >= 0.50),
        ran_then_stopped_75=(walk_code == -1) & (mfe_target_share >= 0.75),
    )
    for cp in CHECKPOINTS:
        out[f'mfe_{cp}_pts'] = mfe_cp[cp]
        out[f'mfe_{cp}_adr'] = mfe_cp[cp] / adr_arr
    return out


def compute_vix_tags(trade_dates, vix_df):
    """Causal VIX tags: latest vix_daily close with vix_trade_date < trade_date."""
    vx = vix_df.copy()
    vx['trade_date'] = pd.to_datetime(vx['trade_date'])
    piv = vx.pivot(index='trade_date', columns='symbol', values='close').sort_index()
    td_s = pd.to_datetime(trade_dates)

    def prior_val(sym, min_valid_date=None):
        if sym not in piv.columns:
            return np.full(len(td_s), np.nan)
        s = piv[sym].dropna()
        idx_d = s.index.to_numpy()
        vals = s.to_numpy(float)
        pos = np.searchsorted(idx_d, td_s.to_numpy(), side='left') - 1
        res = np.where(pos >= 0, vals[np.clip(pos, 0, None)], np.nan)
        if min_valid_date is not None:
            res = np.where(td_s.to_numpy() >= np.datetime64(min_valid_date), res, np.nan)
        return res

    vix = prior_val('VIX')
    vix9d = prior_val('VIX9D')
    vix1d = prior_val('VIX1D', min_valid_date=VIX1D_START)
    return dict(
        vix=vix,
        vix9d_ratio=np.where(vix > 0, vix9d / vix, np.nan),
        vix1d_ratio=np.where(vix > 0, vix1d / vix, np.nan),
    )


def compute_range_used(B_td, B_ns, B_high, B_low, trade_dates, i0_arr, adr_arr):
    """Causal session range before entry bar: (high - low of bars in B with B.trade_date == td and B.ns < ns[i0]) / adr.
    Session definition (GBR / good_list.sessions): all bars with B.trade_date == td (18:00 ET prior day .. 16:59 ET td).
    """
    n_ev = len(i0_arr)
    out = np.full(n_ev, np.nan)
    cuts = np.flatnonzero(np.r_[True, B_td[1:] != B_td[:-1], True])
    sess_bounds = {B_td[a]: (int(a), int(b)) for a, b in zip(cuts[:-1], cuts[1:])}
    td_np = pd.to_datetime(trade_dates).to_numpy()
    for n in range(n_ev):
        i0 = int(i0_arr[n])
        td = td_np[n]
        a, _ = sess_bounds[td]
        if i0 > a:
            # Strictly before entry bar i0 within the same session
            assert B_ns[i0 - 1] < B_ns[i0]
            hi = float(np.max(B_high[a:i0]))
            lo = float(np.min(B_low[a:i0]))
            out[n] = (hi - lo) / float(adr_arr[n])
    return out


def compute_rvol30(B_td, B_clock, B_vol, trade_dates, i0_arr):
    """Volume of 30 clock minutes strictly before entry bar / median of same 30 clock minutes
    over the prior 20 sessions that have them (NaN if fewer than 10).
    """
    idx, days = pd.factorize(pd.to_datetime(B_td), sort=True)
    mt = (B_clock.astype(int) - 1 - 1080) % 1440  # 0..1439, 18:00 ET = 0
    V_mat = np.zeros((len(days), 1440), dtype=float)
    C_mat = np.zeros((len(days), 1440), dtype=int)
    np.add.at(V_mat, (idx, mt), B_vol.astype(float))
    np.add.at(C_mat, (idx, mt), 1)
    V_cum = np.concatenate([np.zeros((len(days), 1)), np.cumsum(V_mat, axis=1)], axis=1)
    C_cum = np.concatenate([np.zeros((len(days), 1), dtype=int), np.cumsum(C_mat, axis=1)], axis=1)

    mt_e = mt[i0_arr]
    td_idx = days.get_indexer(pd.to_datetime(trade_dates))
    rvol = np.full(len(i0_arr), np.nan)
    for n in range(len(i0_arr)):
        si, m = int(td_idx[n]), int(mt_e[n])
        if si < 0 or m < 30:
            continue
        cur_v = V_cum[si, m] - V_cum[si, m - 30]
        ref_v = V_cum[:si, m] - V_cum[:si, m - 30]
        ref_c = C_cum[:si, m] - C_cum[:si, m - 30]
        has = (ref_c > 0) & (ref_v > 0)
        vals = ref_v[has][-20:]
        if len(vals) >= 10:
            med = float(np.median(vals))
            if med > 0:
                rvol[n] = float(cur_v / med)
    return rvol


def bucket_stats(df, mask):
    sub = df[mask]
    n_trades = int(len(sub))
    n_days = int(sub['trade_date'].nunique()) if n_trades else 0
    if n_trades == 0:
        return dict(n_trades=0, n_days=0, mean_usd=None, share_target=None, share_ran_50_stopped=None, median_mfe_adr=None)
    return dict(
        n_trades=n_trades,
        n_days=n_days,
        mean_usd=round(float(sub['usd'].mean()), 2),
        share_target=round(float((sub['code'] == 1).mean()), 4),
        share_ran_50_stopped=round(float(sub['ran_then_stopped_50'].mean()), 4),
        median_mfe_adr=round(float(sub['mfe_adr'].median()), 4),
    )


def shape_stats(df, mask):
    sub = df[mask]
    n_trades = int(len(sub))
    n_days = int(sub['trade_date'].nunique()) if n_trades else 0
    qs = np.nanpercentile(sub['mfe_adr'].to_numpy(float), [10, 25, 50, 75, 90])
    return dict(
        n_trades=n_trades,
        n_days=n_days,
        share_target=round(float((sub['code'] == 1).mean()), 4),
        share_stopped=round(float((sub['code'] == -1).mean()), 4),
        share_time=round(float((sub['code'] == 0).mean()), 4),
        share_ran_25_stopped=round(float(sub['ran_then_stopped_25'].mean()), 4),
        share_ran_50_stopped=round(float(sub['ran_then_stopped_50'].mean()), 4),
        share_ran_75_stopped=round(float(sub['ran_then_stopped_75'].mean()), 4),
        mfe_adr_quantiles={k: round(float(v), 4) for k, v in zip(('q10', 'q25', 'q50', 'q75', 'q90'), qs)},
    )


def tercile_summary(df, col):
    vals = df[col].to_numpy(float)
    fin = np.isfinite(vals)
    q33, q67 = np.nanpercentile(vals[fin], [100.0 / 3.0, 200.0 / 3.0])
    masks = [
        ('T1_low', fin & (vals <= q33)),
        ('T2_mid', fin & (vals > q33) & (vals < q67)),
        ('T3_high', fin & (vals >= q67)),
    ]
    out = {}
    for label, m in masks:
        st = bucket_stats(df, m)
        if m.any():
            st['range'] = [round(float(np.min(vals[m])), 4), round(float(np.max(vals[m])), 4)]
        out[label] = st
    if (~fin).any():
        out['missing'] = bucket_stats(df, ~fin)
    return out


def selftest():
    ok = []
    # Synthetic 40 bars: 18:00..18:39 ET on 2024-01-03 (trade_date)
    n_bars = 40
    t0 = pd.Timestamp('2024-01-02 23:00:00', tz='UTC').value
    ns = t0 + np.arange(n_bars, dtype=np.int64) * MIN
    o = np.full(n_bars, 100.0)
    h = np.full(n_bars, 101.0)
    l = np.full(n_bars, 99.0)
    c = np.full(n_bars, 100.0)

    # Trade 1 (long): break bar 2 (ns[2]), entry bar 3 (o[3]=100), end_ns=ns[30].
    # D = 20 (H=100, L=80, d=-1, side=+1), tg=120, stp=95.
    # Dip to 96 at bar 5 (2 min after entry -> MAE=4, mae_min=2).
    # Run to 112 at bar 13 (10 min after entry -> MFE=12, mfe_min=10, 60% of target).
    # Stop at 94 on bar 23 (20 min after entry).
    l[5] = 96.0
    h[13] = 112.0
    l[23] = 95.0

    # Trade 2 (short): break bar 2, entry bar 3 (o[3]=200), end_ns=ns[30].
    # Use separate array for Trade 2 & 3 so bars don't collide.
    E1 = pd.DataFrame({
        'ns': [ns[2]],
        'end_ns': [ns[30]],
        'd': [-1],
        'H': [100.0],
        'L': [80.0],
        'dist': [20.0],
        'adr': [100.0],
    })
    w1 = walk_trade_paths(ns, o, h, l, c, E1, f=0.25)
    t1_ok = (
        w1['walk_code'][0] == -1
        and w1['walk_held'][0] == 21
        and np.isclose(w1['walk_gross'][0], -5.0)
        and np.isclose(w1['mfe_pts'][0], 12.0)
        and w1['mfe_min'][0] == 10
        and np.isclose(w1['mae_pts'][0], 5.0)
        and w1['mae_min'][0] == 20
        and np.isclose(w1['mfe_5_pts'][0], 1.0)
        and np.isclose(w1['mfe_15_pts'][0], 12.0)
        and np.isclose(w1['mfe_target_share'][0], 0.60)
        and bool(w1['ran_then_stopped_25'][0]) is True
        and bool(w1['ran_then_stopped_50'][0]) is True
        and bool(w1['ran_then_stopped_75'][0]) is False
    )
    ok.append(('synthetic long ran-60%-then-stopped path walk', bool(t1_ok)))

    # Trade 2 (short): entry o[3]=200, D=16 (L=200, H=216, d=+1, side=-1), tg=184, stp=204.
    o2 = np.full(n_bars, 200.0)
    h2 = np.full(n_bars, 201.0)
    l2 = np.full(n_bars, 199.0)
    c2 = np.full(n_bars, 200.0)
    h2[5] = 202.0   # MAE = 2 at min 2
    l2[11] = 183.0  # hits target 184 at bar 11 (min 8)
    E2 = pd.DataFrame({
        'ns': [ns[2]],
        'end_ns': [ns[30]],
        'd': [1],
        'H': [216.0],
        'L': [200.0],
        'dist': [16.0],
        'adr': [80.0],
    })
    w2 = walk_trade_paths(ns, o2, h2, l2, c2, E2, f=0.25)
    t2_ok = (
        w2['walk_code'][0] == 1
        and w2['walk_held'][0] == 9
        and np.isclose(w2['walk_gross'][0], 16.0)
        and np.isclose(w2['mfe_pts'][0], 17.0)
        and w2['mfe_min'][0] == 8
        and np.isclose(w2['mae_pts'][0], 2.0)
        and w2['mae_min'][0] == 2
        and bool(w2['ran_then_stopped_50'][0]) is False
    )
    ok.append(('synthetic short target-hit path walk', bool(t2_ok)))

    # Trade 3 (long, time exit): entry o[3]=100, D=20 (tg=120, stp=95), no hit -> code=0 at bar 30
    o3 = np.full(n_bars, 100.0)
    h3 = np.full(n_bars, 104.0)
    l3 = np.full(n_bars, 97.0)
    c3 = np.full(n_bars, 102.0)
    w3 = walk_trade_paths(ns, o3, h3, l3, c3, E1, f=0.25)
    t3_ok = w3['walk_code'][0] == 0 and w3['walk_held'][0] == 28 and np.isclose(w3['walk_gross'][0], 2.0)
    ok.append(('synthetic long time-exit path walk', bool(t3_ok)))

    # Causal check 1: VIX strictly before trade_date (future/same-day VIX ignored)
    vix_df = pd.DataFrame({
        'trade_date': ['2024-01-02', '2024-01-03', '2024-01-04'],
        'symbol': ['VIX', 'VIX', 'VIX'],
        'close': [14.0, 99.0, 88.0],
    })
    vt = compute_vix_tags([pd.Timestamp('2024-01-03')], vix_df)
    ok.append(('causal VIX ignores same-day and future closes', np.isclose(vt['vix'][0], 14.0)))

    # Causal check 2: range_used & rvol30 must not change if entry bar or later bars are mutated
    n_sess = 12
    bars_list = []
    base_td = pd.Timestamp('2024-01-02')
    for s_idx in range(n_sess):
        td = base_td + pd.Timedelta(days=s_idx)
        t_start = (td - pd.Timedelta(days=1)).tz_localize('UTC').value + 23 * 3600 * 1_000_000_000
        # 60 bars starting at 18:00 ET (clock 1081..1140)
        b_ns = t_start + np.arange(60, dtype=np.int64) * MIN
        b_clk = 1081 + np.arange(60, dtype=int)
        bars_list.append(pd.DataFrame({
            'trade_date': td,
            'ns': b_ns,
            'clock': b_clk,
            'high': np.full(60, 105.0),
            'low': np.full(60, 100.0),
            'volume': np.full(60, 10.0),
        }))
    Bs = pd.concat(bars_list, ignore_index=True)
    i0_test = np.array([len(Bs) - 15], dtype=np.int64)  # bar 45 of last session
    td_test = [Bs['trade_date'].iloc[i0_test[0]]]
    ru_clean = compute_range_used(Bs['trade_date'].to_numpy(), Bs['ns'].to_numpy(), Bs['high'].to_numpy(), Bs['low'].to_numpy(), td_test, i0_test, np.array([50.0]))
    rv_clean = compute_rvol30(Bs['trade_date'].to_numpy(), Bs['clock'].to_numpy(), Bs['volume'].to_numpy(), td_test, i0_test)

    # Mutate entry bar i0 and after -> causal functions must return identical values
    Bs_mut = Bs.copy()
    Bs_mut.loc[i0_test[0]:, 'high'] = 999.0
    Bs_mut.loc[i0_test[0]:, 'volume'] = 99999.0
    ru_mut = compute_range_used(Bs_mut['trade_date'].to_numpy(), Bs_mut['ns'].to_numpy(), Bs_mut['high'].to_numpy(), Bs_mut['low'].to_numpy(), td_test, i0_test, np.array([50.0]))
    rv_mut = compute_rvol30(Bs_mut['trade_date'].to_numpy(), Bs_mut['clock'].to_numpy(), Bs_mut['volume'].to_numpy(), td_test, i0_test)
    ok.append(('causal range_used invariant to entry/future bar mutation', np.isclose(ru_clean[0], ru_mut[0])))
    ok.append(('causal rvol30 invariant to entry/future bar mutation', np.isclose(rv_clean[0], rv_mut[0])))

    # Non-causal leak detector: including entry bar i0 in range_used or rvol30 MUST fail parity with clean
    ru_leaky = (float(np.max(Bs_mut['high'].to_numpy()[len(Bs) - 60:i0_test[0] + 1])) - float(np.min(Bs_mut['low'].to_numpy()[len(Bs) - 60:i0_test[0] + 1]))) / 50.0
    ok.append(('leaky range_used (including entry bar) detected as non-causal', not np.isclose(ru_leaky, ru_clean[0])))

    for name, passed in ok:
        print('PASS' if passed else 'FAIL', name)
    sys.exit(0 if all(p for _, p in ok) else 1)


def run():
    assert os.path.exists(LOOK_PATH), f'missing look marker: {LOOK_PATH}'
    look_id = open(LOOK_PATH).read().strip()
    assert look_id, 'look.txt is empty'

    E = pd.read_parquet(BOOK_PATH)
    E = E[E['cell'].isin(['IB_BO', 'ON_BO'])].sort_values('ns').reset_index(drop=True)
    assert E['trade_date'].min() >= pd.Timestamp('2016-10-07')
    assert E['trade_date'].max() <= pd.Timestamp('2025-05-16')

    B = V.frame('NQ', 'calib')
    B = B[B['ns'] <= CUTOFF_NS].reset_index(drop=True)

    Z = GBR.trades(
        B,
        E[['cell', 'edge', 'trade_date', 'ns', 'end_ns', 'H', 'L', 'W', 'adr', 'd', 'm', 'contract']],
        GBR.F,
        True,
    )
    repro_ok = (
        len(Z) == len(E)
        and bool(np.allclose(Z['entry'], E['entry']))
        and bool(np.array_equal(Z['code'], E['code']))
        and bool(np.allclose(Z['gross'], E['gross']))
    )
    assert repro_ok, 'GBR.trades reproduction failed'

    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close'))
    walk = walk_trade_paths(ns, o, h, l, c, E, GBR.F)

    code_mismatches = int(np.sum(walk['walk_code'] != E['code'].to_numpy()))
    held_mismatches = int(np.sum(walk['walk_held'] != E['held'].to_numpy()))
    gross_mismatches = int(np.sum(~np.isclose(walk['walk_gross'], E['gross'].to_numpy())))
    if code_mismatches or held_mismatches or gross_mismatches:
        print(f'MISMATCH: code={code_mismatches} held={held_mismatches} gross={gross_mismatches}')
        sys.exit(1)

    i0 = walk['i0']
    B_td = B['trade_date'].to_numpy()
    B_clk = B['clock'].to_numpy()
    B_vol = B['volume'].to_numpy()

    vix_df = pd.read_parquet(VIX_PATH)
    vix_tags = compute_vix_tags(E['trade_date'], vix_df)
    range_used = compute_range_used(B_td, ns, h, l, E['trade_date'], i0, E['adr'].to_numpy(float))
    rvol30 = compute_rvol30(B_td, B_clk, B_vol, E['trade_date'], i0)

    cpi_set, nfp_set, _ = BD.release_days()
    fomc_set = set(pd.read_csv(SB.FOMC, parse_dates=['event_date']).event_date.dt.strftime('%Y-%m-%d'))
    td_str = pd.to_datetime(E['trade_date']).dt.strftime('%Y-%m-%d')
    cpi = td_str.isin(cpi_set).to_numpy(bool)
    nfp = td_str.isin(nfp_set).to_numpy(bool)
    fomc = td_str.isin(fomc_set).to_numpy(bool)

    entry_sm = (B_clk[i0].astype(int) - 1) % 1440
    td_dt = pd.to_datetime(E['trade_date'])
    usd = E['gross'].to_numpy(float) / E['adr'].to_numpy(float) * MULT - COST

    M = pd.DataFrame({
        'cell': E['cell'],
        'edge': E['edge'],
        'trade_date': td_dt,
        'ns': E['ns'].astype(np.int64),
        'end_ns': E['end_ns'].astype(np.int64),
        'entry_ns': ns[i0].astype(np.int64),
        'exit_ns': ns[walk['i_exit']].astype(np.int64),
        'side': E['side'].astype(int),
        'entry': E['entry'].astype(float),
        'code': E['code'].astype(int),
        'gross': E['gross'].astype(float),
        'dist': E['dist'].astype(float),
        'held': E['held'].astype(int),
        'risk': E['risk'].astype(float),
        'adr': E['adr'].astype(float),
        'usd': usd,
        'mfe_pts': walk['mfe_pts'],
        'mae_pts': walk['mae_pts'],
        'mfe_min': walk['mfe_min'].astype(int),
        'mae_min': walk['mae_min'].astype(int),
        'mfe_adr': walk['mfe_adr'],
        'mae_adr': walk['mae_adr'],
        'mfe_target_share': walk['mfe_target_share'],
        'ran_then_stopped_25': walk['ran_then_stopped_25'],
        'ran_then_stopped_50': walk['ran_then_stopped_50'],
        'ran_then_stopped_75': walk['ran_then_stopped_75'],
        'vix': vix_tags['vix'],
        'vix9d_ratio': vix_tags['vix9d_ratio'],
        'vix1d_ratio': vix_tags['vix1d_ratio'],
        'range_used': range_used,
        'rvol30': rvol30,
        'cpi': cpi,
        'nfp': nfp,
        'fomc': fomc,
        'month': td_dt.dt.month.astype(int),
        'weekday': td_dt.dt.weekday.astype(int),
        'entry_min_et': entry_sm.astype(int),
    })
    for cp in CHECKPOINTS:
        M[f'mfe_{cp}_pts'] = walk[f'mfe_{cp}_pts']
        M[f'mfe_{cp}_adr'] = walk[f'mfe_{cp}_adr']

    M.to_parquet(MAP_PATH, index=False)

    out_mask = np.isfinite(rvol30) & ((rvol30 < 0.1) | (rvol30 > 10.0))
    rvol_outliers = [
        dict(trade_date=td_str.iloc[k], cell=str(M['cell'].iloc[k]), rvol30=round(float(rvol30[k]), 4))
        for k in np.flatnonzero(out_mask)
    ]

    shapes = {'overall': shape_stats(M, np.ones(len(M), dtype=bool)), 'by_cell_side': {}}
    for cl in ('IB_BO', 'ON_BO'):
        for sd_val, sd_lbl in ((1, 'long'), (-1, 'short')):
            shapes['by_cell_side'][f'{cl}|{sd_lbl}'] = shape_stats(M, (M['cell'] == cl) & (M['side'] == sd_val))

    tags = {}
    for col in ('vix', 'vix9d_ratio', 'vix1d_ratio', 'adr', 'range_used', 'rvol30', 'entry_min_et'):
        tags[col] = tercile_summary(M, col)
    for col in ('cpi', 'nfp', 'fomc'):
        tags[col] = {
            'yes': bucket_stats(M, M[col].to_numpy(bool)),
            'no': bucket_stats(M, ~M[col].to_numpy(bool)),
        }
    tags['month'] = {str(m): bucket_stats(M, M['month'] == m) for m in range(1, 13)}
    tags['weekday'] = {WEEKDAY_NAMES[w]: bucket_stats(M, M['weekday'] == w) for w in sorted(M['weekday'].unique())}
    tags['cell'] = {cl: bucket_stats(M, M['cell'] == cl) for cl in ('IB_BO', 'ON_BO')}
    tags['side'] = {lbl: bucket_stats(M, M['side'] == val) for val, lbl in ((1, 'long'), (-1, 'short'))}

    summary = dict(
        look=look_id,
        reproduction=dict(
            n_book=int(len(E)),
            n_reproduced=int(len(Z)),
            all_match=True,
            walk_code_mismatches=code_mismatches,
            walk_held_mismatches=held_mismatches,
            walk_gross_mismatches=gross_mismatches,
        ),
        trade_count=int(len(M)),
        day_count=int(M['trade_date'].nunique()),
        usd_params=dict(mult=float(MULT), cost=float(COST)),
        session_definition='GBR / good_list.sessions: all bars in B with B.trade_date == trade_date (18:00 ET prior day through 16:59 ET trade_date), strictly before entry bar ns',
        rvol30_outside_01_10=dict(count=len(rvol_outliers), trades=rvol_outliers),
        shapes=shapes,
        tags=tags,
    )
    with open(SUMMARY_PATH, 'w') as fh:
        json.dump(summary, fh, indent=2)

    print(f"look={look_id} | repro=PASS ({len(M)} trades, {M['trade_date'].nunique()} days) | rvol30_outliers={len(rvol_outliers)}")
    ov = shapes['overall']
    print(f"OVERALL: n={ov['n_trades']} days={ov['n_days']} target={ov['share_target']:.3f} stop={ov['share_stopped']:.3f} "
          f"ran25={ov['share_ran_25_stopped']:.3f} ran50={ov['share_ran_50_stopped']:.3f} ran75={ov['share_ran_75_stopped']:.3f} "
          f"mfe_adr_q={ov['mfe_adr_quantiles']}")
    for k, v in shapes['by_cell_side'].items():
        print(f"  {k}: n={v['n_trades']} target={v['share_target']:.3f} stop={v['share_stopped']:.3f} "
              f"ran25={v['share_ran_25_stopped']:.3f} ran50={v['share_ran_50_stopped']:.3f} ran75={v['share_ran_75_stopped']:.3f} "
              f"q50={v['mfe_adr_quantiles']['q50']:.3f}")


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'selftest':
        selftest()
    elif stage == 'run':
        run()
    else:
        print('Usage: trade_path_map.py <selftest|run>')
        sys.exit(2)
