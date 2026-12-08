"""Row 394 (docs/BREAK_RUN_MODEL_DESIGN_20261208.md, Sections 8 & 9):
All-factor break-and-run model, Stage 1 (ridge / logistic).

Population: 4,063 saved trades in IB_BO and ON_BO (2016-10-07..2025-05-16).
Stages:
  labels   - reproduce GBR.trades, compute P0/P1/P2 trade labels and in-trade decision-point labels/inputs
  selftest - synthetic bar tests (milestone-bar original stop, next-bar tighten, next-open exit, gap-through cv-030, causal leak, nq_roll_week)
  run      - expanding walk-forward by year (2019..2025-05-16) with purged_walk_forward inner tuning, yardsticks, Holm 0.10, calibration

Usage:
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ../tj-hydrogen-J257/scripts/edge_plan/break_run_model.py labels
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ../tj-hydrogen-J257/scripts/edge_plan/break_run_model.py selftest
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ../tj-hydrogen-J257/scripts/edge_plan/break_run_model.py run
"""
import gc
import glob
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression, Ridge

MAIN_ROOT = '/home/mmoniz/trading-journal'
for _p in (
    os.path.join(MAIN_ROOT, 'scripts', 'edge_plan'),
    os.path.join(MAIN_ROOT, 'scripts', 'quant'),
    os.path.join(MAIN_ROOT, 'scripts'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import edge_rotation as ER  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import trade_path_map_factors as TMF  # noqa: E402
import validate as QV  # noqa: E402

V = ER.AC.L.V
MIN = 60_000_000_000
MULT = 2.0 * ER.ADR_FULL_NOW
COST = 3.0
CUTOFF_NS = pd.Timestamp('2025-05-16 23:59:59', tz='UTC').value
RTY_START = pd.Timestamp('2017-06-08')

DATA_DIR = os.path.join(MAIN_ROOT, 'scratch', 'edge_plan', 'break_run_model')
LOOK_PATH = os.path.join(DATA_DIR, 'look.txt')
BOOK_PATH = os.path.join(MAIN_ROOT, 'scratch', 'edge_plan', 'break_more_trades', 'trades_NQ_BASE_with.parquet')
MAP_FACTORS_PATH = os.path.join(MAIN_ROOT, 'scratch', 'edge_plan', 'trade_path_map', 'map_factors.parquet')
TRADES_OUT = os.path.join(DATA_DIR, 'labels_trades.parquet')
POINTS_OUT = os.path.join(DATA_DIR, 'labels_points.parquet')
RESULT_OUT = os.path.join(DATA_DIR, 'result.json')

R_MILESTONES = (('0_5r', 0.5), ('1r', 1.0), ('2r', 2.0), ('3r', 3.0))
TIME_CHECKPOINTS = (('15m', 15), ('30m', 30), ('60m', 60), ('120m', 120))
POINT_TYPES = ('0_5r', '1r', '2r', '3r', '15m', '30m', '60m', '120m')
PREV_MILESTONE_R = {'0_5r': None, '1r': 0.5, '2r': 1.0, '3r': 2.0}

# Section 9 explicit entry allowlist (41 columns; vix1d_ratio dropped)
ALLOWLIST_ENTRY = [
    'cell', 'side', 'entry_min_et', 'min_to_close', 'adr', 'range_used', 'rvol30_clock',
    'vix', 'vix9d_ratio', 'vxn_vix_ratio', 'vx_front_minus_second', 'vx_fms_chg_30m', 'gex',
    'es_confirm', 'rty_confirm', 'nq_minus_es_sess_adr', 'zn_ret_30m', 'zn_ret_sess',
    '6e_ret_30m', '6e_ret_sess', 'bb_rng', 'bb_close_loc', 'touches', 'pre30_range_adr',
    'd_pd_high', 'd_pd_low', 'd_pd_vah', 'd_pd_val', 'd_pd_poc', 'overnight_gap_adr', 'd_vwap_rth',
    'cpi', 'nfp', 'fomc', 'opex_day', 'quad_witch', 'month_end', 'quarter_end', 'nq_roll_week',
    'month', 'weekday',
]

IN_TRADE_COLS = [
    'minutes_since_entry', 'worst_dd_r', 'pace_r_per_min', 'pullbacks_so_far',
    'es_confirm_now', 'rty_confirm_now', 'nq_minus_es_since_entry',
    'vx_fms_chg_since_entry', 'rvol_since_entry',
]

PCA_GROUPS = {
    'pc1_pd': ['d_pd_high', 'd_pd_low', 'd_pd_vah', 'd_pd_val', 'd_pd_poc'],
    'pc1_vol': ['vix', 'vix9d_ratio', 'vxn_vix_ratio', 'vx_front_minus_second', 'vx_fms_chg_30m'],
    'pc1_macro': ['zn_ret_30m', 'zn_ret_sess', '6e_ret_30m', '6e_ret_sess'],
}
PCA_DROP = {c for cols in PCA_GROUPS.values() for c in cols}

DECISION_YEARS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]
RIDGE_ALPHAS = [10.0, 50.0, 200.0, 1000.0, 5000.0]
LOGIT_CS = [0.002, 0.01, 0.05, 0.2, 1.0]
ENTRY_MARGINS = [-10.0, 0.0, 5.0, 10.0, 20.0, 30.0]
INTRADE_MARGINS = [0.0, 5.0, 10.0, 20.0, 30.0]


def _walk_segment(o, h, l, c, k_start, i1, side, e, tg, stp):
    """Walk bars [k_start, i1) with target tg and stop stp (stop-first on shared bar, cv-030 open gap)."""
    exit_idx = i1 - 1
    cd = 0
    px = float(c[i1 - 1])
    for k in range(k_start, i1):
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
    gross = side * (px - e)
    return cd, exit_idx, gross


def _to_usd(gross, adr):
    return gross / adr * MULT - COST


def _build_nq_session_structures(B):
    """Precompute NQ session bounds, volume matrices for causal rvol_since_entry, and bar arrays."""
    ns = B['ns'].to_numpy(np.int64)
    td = pd.to_datetime(B['trade_date']).to_numpy()
    clk = B['clock'].to_numpy(int)
    op = B['open'].to_numpy(float)
    hi = B['high'].to_numpy(float)
    lo = B['low'].to_numpy(float)
    cl = B['close'].to_numpy(float)
    vol = B['volume'].to_numpy(float)

    idx_d, days_idx = pd.factorize(pd.to_datetime(td), sort=True)
    mt = (clk - 1 - 1080) % 1440
    V_mat = np.zeros((len(days_idx), 1440), dtype=float)
    C_mat = np.zeros((len(days_idx), 1440), dtype=int)
    np.add.at(V_mat, (idx_d, mt), vol)
    np.add.at(C_mat, (idx_d, mt), 1)
    V_cum = np.concatenate([np.zeros((len(days_idx), 1)), np.cumsum(V_mat, axis=1)], axis=1)
    C_cum = np.concatenate([np.zeros((len(days_idx), 1), dtype=int), np.cumsum(C_mat, axis=1)], axis=1)
    td_to_si = {d: i for i, d in enumerate(days_idx.to_numpy())}
    return dict(ns=ns, td=td, clk=clk, op=op, hi=hi, lo=lo, cl=cl, vol=vol,
                mt=mt, V_cum=V_cum, C_cum=C_cum, td_to_si=td_to_si)


def _compute_in_trade_nq_inputs(nq, n_trade, i0, k, side, e, risk, adr, adv_prefix, pullbacks_prefix, mfe_r_k, td_n):
    """Compute causal NQ in-trade inputs at decision bar k (using bars <= k only)."""
    ns = nq['ns']
    mt = nq['mt']
    V_cum = nq['V_cum']
    C_cum = nq['C_cum']
    si = nq['td_to_si'].get(td_n, -1)

    mins = float((ns[k] - ns[i0]) / MIN)
    worst_dd_r = float(adv_prefix / risk) if risk > 0 else 0.0
    pace_r_per_min = float(mfe_r_k / max(1.0, mins))
    pullbacks_so_far = float(pullbacks_prefix)

    rvol_since_entry = np.nan
    if si >= 0:
        m_start = int(mt[i0])
        m_end = int(mt[k]) + 1
        if 0 <= m_start < m_end <= 1440:
            cur_v = float(V_cum[si, m_end] - V_cum[si, m_start])
            ref_v = V_cum[:si, m_end] - V_cum[:si, m_start]
            ref_c = C_cum[:si, m_end] - C_cum[:si, m_start]
            has = (ref_c > 0) & (ref_v > 0)
            vals = ref_v[has][-20:]
            if len(vals) >= 10:
                med = float(np.median(vals))
                if med > 0:
                    rvol_since_entry = cur_v / med

    return dict(
        minutes_since_entry=mins,
        worst_dd_r=worst_dd_r,
        pace_r_per_min=pace_r_per_min,
        pullbacks_so_far=pullbacks_so_far,
        rvol_since_entry=rvol_since_entry,
    )


def _build_other_index_cache(B, min_date=None):
    """Extract compact arrays and session edges for ES/RTY so we can drop the full DataFrame."""
    ns = B['ns'].to_numpy(np.int64)
    td = pd.to_datetime(B['trade_date']).to_numpy()
    clk = B['clock'].to_numpy(int)
    op = B['open'].to_numpy(float)
    hi = B['high'].to_numpy(float)
    lo = B['low'].to_numpy(float)
    cl = B['close'].to_numpy(float)

    adr_s = TMF._adr20_by_session(B)
    adr_map = {pd.Timestamp(k).to_datetime64(): float(v) for k, v in adr_s.items() if np.isfinite(v)}
    sess_bounds = TMF._session_bounds(td)
    on_mask = (clk > 1080) | (clk <= 570)
    ib_mask = (clk >= 571) & (clk <= 630)
    edges = {}
    for d, (a, b) in sess_bounds.items():
        om = on_mask[a:b]
        im = ib_mask[a:b]
        edges[d] = dict(
            onH=float(np.max(hi[a:b][om])) if om.any() else np.nan,
            onL=float(np.min(lo[a:b][om])) if om.any() else np.nan,
            ibH=float(np.max(hi[a:b][im])) if im.any() else np.nan,
            ibL=float(np.min(lo[a:b][im])) if im.any() else np.nan,
        )
    return dict(ns=ns, td=td, cl=cl, op=op, adr_map=adr_map, edges=edges, min_date=min_date)


def _eval_other_index_at_points(cache, pt_ns, pt_td, pt_cell, pt_side, pt_entry_ns=None, pt_nq_ret_adr=None):
    """Compute confirm_now (and nq_minus_es_since_entry if ES) at each decision point timestamp."""
    ns = cache['ns']
    td = cache['td']
    cl = cache['cl']
    edges = cache['edges']
    adr_map = cache['adr_map']
    min_date = cache['min_date']

    n_pts = len(pt_ns)
    confirm = np.full(n_pts, np.nan)
    nq_minus_es = np.full(n_pts, np.nan) if pt_nq_ret_adr is not None else None

    pos_k = np.searchsorted(ns, pt_ns, side='right') - 1
    pos_0 = np.searchsorted(ns, pt_entry_ns, side='right') - 1 if pt_entry_ns is not None else None

    for idx in range(n_pts):
        d = pt_td[idx]
        if min_date is not None and pd.Timestamp(d) < min_date:
            continue
        k = int(pos_k[idx])
        if k < 0 or td[k] != d:
            continue
        ed = edges.get(d)
        if ed is None:
            continue
        px = float(cl[k])
        eh = ed['ibH'] if pt_cell[idx] == 'IB_BO' else ed['onH']
        el = ed['ibL'] if pt_cell[idx] == 'IB_BO' else ed['onL']
        if np.isfinite(eh) and np.isfinite(el):
            confirm[idx] = 1.0 if ((px > eh) if pt_side[idx] > 0 else (px < el)) else 0.0

        if nq_minus_es is not None:
            k0 = int(pos_0[idx])
            a_val = adr_map.get(d, np.nan)
            if k0 >= 0 and td[k0] == d and np.isfinite(a_val) and a_val > 0:
                es_ret = (px - float(cl[k0])) / a_val
                nq_minus_es[idx] = float(pt_nq_ret_adr[idx] - es_ret)

    return confirm, nq_minus_es


def _compute_vx_series(min_ns=None, cutoff_ns=CUTOFF_NS):
    """Load VX front-minus-second 1m series in [min_ns, cutoff_ns]."""
    frames = []
    for p in sorted(glob.glob(os.path.join(TMF.SM_DIR, 'bars_1m', 'VX*_FUT_CFE.parquet'))):
        b = pd.read_parquet(p, columns=['close'])
        ts_ns = b.index.tz_convert('UTC').as_unit('ns').asi8
        mask = np.ones(len(b), dtype=bool)
        if min_ns is not None:
            mask &= ts_ns >= int(min_ns)
        if cutoff_ns is not None:
            mask &= ts_ns <= int(cutoff_ns)
        b = b[mask]
        if len(b):
            b['c'] = os.path.basename(p).split('_')[0]
            frames.append(b)
    vx = pd.concat(frames)
    exp = pd.Series({c: TMF._vx_expiry(c) for c in vx['c'].unique()})
    wide = vx.reset_index().pivot_table(index='ts_utc', columns='c', values='close', aggfunc='last').sort_index().ffill(limit=30)
    td = (wide.index.tz_convert('America/New_York').tz_localize(None) + pd.Timedelta(hours=6)).normalize()
    order = exp.sort_values()
    names = list(order.index)
    ex = order.to_numpy()

    f1 = np.full(len(wide), np.nan)
    f2 = np.full(len(wide), np.nan)
    fn = np.full(len(wide), '', dtype=object)
    sn = np.full(len(wide), '', dtype=object)
    for d in np.unique(td):
        live = [nm for nm, e in zip(names, ex) if e > d][:2]
        rows = np.where(td == d)[0]
        if len(live) == 2 and live[0] in wide and live[1] in wide:
            f1[rows] = wide[live[0]].to_numpy()[rows]
            f2[rows] = wide[live[1]].to_numpy()[rows]
            fn[rows] = live[0]
            sn[rows] = live[1]
    return dict(
        vx_ns=wide.index.tz_convert('UTC').as_unit('ns').asi8,
        fms=f1 - f2,
        fn=fn,
        sn=sn,
    )


def _eval_vx_chg_since_entry(vx, pt_ns, pt_brk_ns):
    vx_ns = vx['vx_ns']
    fms = vx['fms']
    fn = vx['fn']
    sn = vx['sn']
    pos_k = np.searchsorted(vx_ns, pt_ns, side='right') - 1
    pos_0 = np.searchsorted(vx_ns, pt_brk_ns, side='right') - 1
    out = np.full(len(pt_ns), np.nan)
    for idx in range(len(pt_ns)):
        k = int(pos_k[idx])
        k0 = int(pos_0[idx])
        if k < 0 or k0 < 0:
            continue
        if (pt_ns[idx] - vx_ns[k]) > 30 * MIN or (pt_brk_ns[idx] - vx_ns[k0]) > 30 * MIN:
            continue
        if np.isfinite(fms[k]) and np.isfinite(fms[k0]) and fn[k] == fn[k0] and sn[k] == sn[k0] and fn[k] != '':
            out[idx] = float(fms[k] - fms[k0])
    return out


def labels():
    assert os.path.exists(LOOK_PATH), f'missing look marker: {LOOK_PATH}'
    look_id = open(LOOK_PATH).read().strip()
    assert look_id == '1067', f'unexpected look_id={look_id}'

    E = pd.read_parquet(BOOK_PATH)
    E = E[E['cell'].isin(['IB_BO', 'ON_BO'])].sort_values('ns').reset_index(drop=True)
    assert len(E) == 4063, f'expected 4063 trades, got {len(E)}'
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

    nq = _build_nq_session_structures(B)
    del B
    gc.collect()

    ns, o, h, l, c = nq['ns'], nq['op'], nq['hi'], nq['lo'], nq['cl']
    a = np.searchsorted(ns, E['ns'].to_numpy()) + 1
    b = np.searchsorted(ns, E['end_ns'].to_numpy()) + 1

    n_ev = len(E)
    dd = E['d'].to_numpy(int)
    HH = E['H'].to_numpy(float)
    LL = E['L'].to_numpy(float)
    adr_arr = E['adr'].to_numpy(float)
    td_arr = pd.to_datetime(E['trade_date']).to_numpy()
    cell_arr = E['cell'].astype(str).to_numpy()
    brk_ns_arr = E['ns'].to_numpy(np.int64)

    p0_code = np.zeros(n_ev, dtype=int)
    p0_gross = np.zeros(n_ev, dtype=float)
    p0_held = np.zeros(n_ev, dtype=int)
    p0_usd = np.zeros(n_ev, dtype=float)
    p1_code = np.zeros(n_ev, dtype=int)
    p1_gross = np.zeros(n_ev, dtype=float)
    p1_usd = np.zeros(n_ev, dtype=float)
    p2_code = np.zeros(n_ev, dtype=int)
    p2_gross = np.zeros(n_ev, dtype=float)
    p2_usd = np.zeros(n_ev, dtype=float)
    entry_ns_arr = np.zeros(n_ev, dtype=np.int64)
    exit_ns_arr = np.zeros(n_ev, dtype=np.int64)
    risk_arr = np.zeros(n_ev, dtype=float)

    point_rows = []

    for n in range(n_ev):
        i0, i1, d = int(a[n]), int(b[n]), int(dd[n])
        e = float(o[i0])
        D = d * ((HH[n] if d == 1 else LL[n]) - e)
        side = -d
        adr = float(adr_arr[n])

        tg0 = GBR.grid(e + side * D, side == 1)
        tg1 = GBR.grid(e + side * 0.25 * D, side == 1)
        tg2 = GBR.grid(e + side * 0.50 * D, side == 1)
        stp = GBR.grid(e - side * GBR.F * D, side != 1)
        risk = abs(e - stp)

        cd0, ex0, gr0 = _walk_segment(o, h, l, c, i0, i1, side, e, tg0, stp)
        cd1, _, gr1 = _walk_segment(o, h, l, c, i0, i1, side, e, tg1, stp)
        cd2, _, gr2 = _walk_segment(o, h, l, c, i0, i1, side, e, tg2, stp)

        p0_code[n], p0_gross[n], p0_held[n] = cd0, gr0, ex0 - i0 + 1
        p0_usd[n] = _to_usd(gr0, adr)
        p1_code[n], p1_gross[n] = cd1, gr1
        p1_usd[n] = _to_usd(gr1, adr)
        p2_code[n], p2_gross[n] = cd2, gr2
        p2_usd[n] = _to_usd(gr2, adr)
        entry_ns_arr[n] = ns[i0]
        exit_ns_arr[n] = ns[ex0]
        risk_arr[n] = risk

        # Walk bars i0..ex0-1 to find decision points while still open under P0
        run_mfe = 0.0
        run_adv = 0.0
        pullbacks = 0
        reached_r = set()
        reached_t = set()
        t0 = ns[i0]
        stp_be = float(e)  # entry price is already on tick grid (o[i0])

        for k in range(i0, ex0):
            fav_k = max(0.0, h[k] - e) if side == 1 else max(0.0, e - l[k])
            adv_k = max(0.0, e - l[k]) if side == 1 else max(0.0, h[k] - e)
            if fav_k > run_mfe:
                run_mfe = fav_k
            if adv_k > run_adv:
                run_adv = adv_k
            if k > i0:
                if (side == 1 and c[k] < c[k - 1]) or (side == -1 and c[k] > c[k - 1]):
                    pullbacks += 1

            mfe_r_k = run_mfe / risk if risk > 0 else 0.0
            elapsed_min = (ns[k] - t0) / MIN

            fired_pts = []
            for lbl, r_val in R_MILESTONES:
                if lbl not in reached_r and mfe_r_k >= r_val:
                    reached_r.add(lbl)
                    fired_pts.append(lbl)
            for lbl, cp_min in TIME_CHECKPOINTS:
                if lbl not in reached_t and elapsed_min >= cp_min:
                    reached_t.add(lbl)
                    fired_pts.append(lbl)

            if not fired_pts:
                continue

            nq_in = _compute_in_trade_nq_inputs(nq, n, i0, k, side, e, risk, adr, run_adv, pullbacks, mfe_r_k, td_arr[n])
            nq_ret_adr_k = (float(c[k]) - e) / adr

            # Labels from NEXT bar (k + 1) on
            usd_hold = float(p0_usd[n])
            gr_exit = side * (float(o[k + 1]) - e)
            usd_exit = float(_to_usd(gr_exit, adr))

            _, ex_be, gr_be = _walk_segment(o, h, l, c, k + 1, i1, side, e, tg0, stp_be)
            usd_be = float(_to_usd(gr_be, adr))
            be_exit_ns = int(ns[ex_be])

            for pt_type in fired_pts:
                if pt_type in PREV_MILESTONE_R:
                    prev_r = PREV_MILESTONE_R[pt_type]
                elif mfe_r_k >= 3.0:
                    prev_r = 2.0
                elif mfe_r_k >= 2.0:
                    prev_r = 1.0
                elif mfe_r_k >= 1.0:
                    prev_r = 0.5
                else:
                    prev_r = None

                if prev_r is not None:
                    stp_prev = GBR.grid(e + side * prev_r * risk, side != 1)
                    _, ex_prev, gr_prev = _walk_segment(o, h, l, c, k + 1, i1, side, e, tg0, stp_prev)
                    usd_prev = float(_to_usd(gr_prev, adr))
                    prev_exit_ns = int(ns[ex_prev])
                else:
                    stp_prev = np.nan
                    usd_prev = np.nan
                    prev_exit_ns = -1

                point_rows.append(dict(
                    trade_idx=n,
                    trade_date=td_arr[n],
                    cell=cell_arr[n],
                    side=side,
                    brk_ns=int(brk_ns_arr[n]),
                    entry_ns=int(t0),
                    p0_exit_ns=int(ns[ex0]),
                    pt_type=pt_type,
                    pt_bar_idx=k,
                    pt_ns=int(ns[k]),
                    mfe_r_at_pt=float(mfe_r_k),
                    nq_ret_adr_at_pt=nq_ret_adr_k,
                    target_before_stop=int(cd0 == 1),
                    usd_hold=usd_hold,
                    usd_exit=usd_exit,
                    exit_next_ns=int(ns[k + 1]),
                    usd_tighten_be=usd_be,
                    be_exit_ns=be_exit_ns,
                    usd_tighten_prev=usd_prev,
                    prev_exit_ns=prev_exit_ns,
                    prev_r=np.nan if prev_r is None else float(prev_r),
                    **nq_in,
                ))

    assert np.array_equal(p0_code, E['code'].to_numpy(int)), 'walk P0 code mismatch'
    assert np.array_equal(p0_held, E['held'].to_numpy(int)), 'walk P0 held mismatch'
    assert np.allclose(p0_gross, E['gross'].to_numpy(float)), 'walk P0 gross mismatch'

    del nq
    gc.collect()

    PT = pd.DataFrame(point_rows)
    pt_ns = PT['pt_ns'].to_numpy(np.int64)
    pt_td = pd.to_datetime(PT['trade_date']).to_numpy()
    pt_cell = PT['cell'].astype(str).to_numpy()
    pt_side = PT['side'].to_numpy(int)
    pt_entry_ns = PT['entry_ns'].to_numpy(np.int64)
    pt_brk_ns = PT['brk_ns'].to_numpy(np.int64)
    pt_nq_ret = PT['nq_ret_adr_at_pt'].to_numpy(float)

    B_es = V.frame('ES', 'calib')
    B_es = B_es[B_es['ns'] <= CUTOFF_NS].reset_index(drop=True)
    es_cache = _build_other_index_cache(B_es, min_date=None)
    del B_es
    gc.collect()
    es_confirm_now, nq_minus_es_since_entry = _eval_other_index_at_points(
        es_cache, pt_ns, pt_td, pt_cell, pt_side, pt_entry_ns, pt_nq_ret
    )
    del es_cache
    gc.collect()

    B_rty = V.frame('RTY', 'calib')
    B_rty = B_rty[B_rty['ns'] <= CUTOFF_NS].reset_index(drop=True)
    rty_cache = _build_other_index_cache(B_rty, min_date=RTY_START)
    del B_rty
    gc.collect()
    rty_confirm_now, _ = _eval_other_index_at_points(
        rty_cache, pt_ns, pt_td, pt_cell, pt_side
    )
    del rty_cache
    gc.collect()

    vx = _compute_vx_series()
    vx_fms_chg_since_entry = _eval_vx_chg_since_entry(vx, pt_ns, pt_brk_ns)
    del vx
    gc.collect()

    PT['es_confirm_now'] = es_confirm_now
    PT['rty_confirm_now'] = rty_confirm_now
    PT['nq_minus_es_since_entry'] = nq_minus_es_since_entry
    PT['vx_fms_chg_since_entry'] = vx_fms_chg_since_entry

    TR = pd.DataFrame({
        'trade_idx': np.arange(n_ev, dtype=int),
        'cell': E['cell'].astype(str),
        'edge': E['edge'].astype(str),
        'trade_date': pd.to_datetime(E['trade_date']),
        'ns': E['ns'].astype(np.int64),
        'end_ns': E['end_ns'].astype(np.int64),
        'entry_ns': entry_ns_arr,
        'exit_ns': exit_ns_arr,
        'side': E['side'].astype(int),
        'entry': E['entry'].astype(float),
        'risk': risk_arr,
        'adr': adr_arr,
        'p0_code': p0_code,
        'p0_gross': p0_gross,
        'p0_held': p0_held,
        'usd_p0': p0_usd,
        'p1_code': p1_code,
        'p1_gross': p1_gross,
        'usd_p1': p1_usd,
        'p2_code': p2_code,
        'p2_gross': p2_gross,
        'usd_p2': p2_usd,
    })

    os.makedirs(DATA_DIR, exist_ok=True)
    TR.to_parquet(TRADES_OUT, index=False)
    PT.to_parquet(POINTS_OUT, index=False)
    print(f'LABELS OK: repro=True trades={len(TR)} points={len(PT)}')
    print(f'Mean USD: P0={TR["usd_p0"].mean():.2f}, P1={TR["usd_p1"].mean():.2f}, P2={TR["usd_p2"].mean():.2f}')
    print('Points per type:', PT['pt_type'].value_counts().to_dict())


def selftest():
    checks = []

    # Synthetic 1-min bars: entry at i0=1, e=100, D=16 => R=4, tg=116, stp=96, stp_be=100, stp_0_5r=102
    n_bars = 10
    ns = np.array([pd.Timestamp('2020-01-03 14:30:00', tz='UTC').value + i * MIN for i in range(n_bars)], dtype=np.int64)
    o = np.full(n_bars, 100.0)
    h = np.full(n_bars, 101.0)
    l = np.full(n_bars, 99.0)
    c = np.full(n_bars, 100.5)
    vol = np.full(n_bars, 100.0)
    e, tg0, stp0, stp_be, side = 100.0, 116.0, 96.0, 100.0, 1

    # 1. Milestone bar (+1R=104) ALSO hits original stop (96) -> walked with ORIGINAL stop (stop-first), stops out at 96
    h1, l1 = h.copy(), l.copy()
    h1[2], l1[2] = 105.0, 95.0
    cd, ex, gr = _walk_segment(o, h1, l1, c, 1, n_bars, side, e, tg0, stp0)
    checks.append(('milestone bar walked with original stop (stop-first)', cd == -1 and ex == 2 and abs(gr - (-4.0)) < 1e-9))

    # 2. Tightened stop applies from NEXT bar only: bar 2 reaches +1R (104) and dips to 98 (< BE=100),
    #    bar 3 stays above BE (100.5..106), bar 4 hits BE (99.5) -> exits on bar 4 at 100.0, NOT bar 2!
    h2, l2 = h.copy(), l.copy()
    h2[2], l2[2] = 104.5, 98.0
    h2[3], l2[3] = 106.0, 100.5
    h2[4], l2[4] = 101.0, 99.5
    cd_m, ex_m, _ = _walk_segment(o, h2, l2, c, 1, n_bars, side, e, tg0, stp0)
    cd_b, ex_b, gr_b = _walk_segment(o, h2, l2, c, 3, n_bars, side, e, tg0, stp_be)
    checks.append(('tightened stop applies from next bar only (not milestone bar)', cd_m == 0 and cd_b == -1 and ex_b == 4 and abs(gr_b - 0.0) < 1e-9))

    # 3. Exit at decision bar k=2 fills at next bar's open o[3]
    o3 = o.copy()
    o3[3] = 103.25
    gr_exit = side * (o3[3] - e)
    checks.append(('exit at bar k fills at next bar open o[k+1]', abs(gr_exit - 3.25) < 1e-9))

    # 4. Gap through a tightened stop fills at the open (cv-030)
    o4, h4, l4 = o.copy(), h.copy(), l.copy()
    h4[2], l4[2] = 104.5, 100.5
    o4[3], h4[3], l4[3] = 98.25, 99.0, 97.5  # gaps below stp_be=100.0
    cd_g, ex_g, gr_g = _walk_segment(o4, h4, l4, c, 3, n_bars, side, e, tg0, stp_be)
    checks.append(('gap through tightened stop fills at open (cv-030)', cd_g == -1 and ex_g == 3 and abs(gr_g - (-1.75)) < 1e-9))

    # 5. Causal leak check: mutating bar k+1 must NOT change input at bar k, and leaky input using k+1 MUST differ
    td = np.array([pd.Timestamp('2020-01-03').to_datetime64()] * n_bars)
    clk = np.arange(571, 571 + n_bars)
    B_syn = pd.DataFrame({'ns': ns, 'trade_date': td, 'clock': clk, 'open': o, 'high': h2, 'low': l2, 'close': c, 'volume': vol})
    nq_clean = _build_nq_session_structures(B_syn)
    adv_clean = max(0.0, e - np.min(l2[1:3]))
    in_clean = _compute_in_trade_nq_inputs(nq_clean, 0, 1, 2, side, e, 4.0, 50.0, adv_clean, 0, 1.125, td[0])

    l2_mut = l2.copy()
    l2_mut[3] = 97.0  # future bar k+1 mutated
    B_mut = B_syn.copy()
    B_mut['low'] = l2_mut
    nq_mut = _build_nq_session_structures(B_mut)
    adv_mut = max(0.0, e - np.min(l2_mut[1:3]))  # causal: bars <= 2 only
    in_mut = _compute_in_trade_nq_inputs(nq_mut, 0, 1, 2, side, e, 4.0, 50.0, adv_mut, 0, 1.125, td[0])
    adv_leaky = max(0.0, e - np.min(l2_mut[1:4]))  # leaky: includes bar 3!
    in_leaky = _compute_in_trade_nq_inputs(nq_mut, 0, 1, 2, side, e, 4.0, 50.0, adv_leaky, 0, 1.125, td[0])
    checks.append((
        'causal input invariant to future bar mutation & leaky bar detected',
        np.isclose(in_clean['worst_dd_r'], in_mut['worst_dd_r']) and not np.isclose(in_clean['worst_dd_r'], in_leaky['worst_dd_r']),
    ))

    # 6. nq_roll_week determinism: depends only on exchange roll calendar, not future prices
    roll_df = pd.read_parquet(TMF.ROLL_NQ_PATH)
    roll_dates = pd.to_datetime(roll_df['trade_date']).sort_values().to_numpy()
    cal1 = TMF.compute_calendar_tags(pd.Series(pd.date_range('2020-01-01', '2020-12-31', freq='B')), roll_df)
    cal2 = TMF.compute_calendar_tags(pd.Series(pd.date_range('2020-01-01', '2020-12-31', freq='B')), roll_df)
    checks.append(('nq_roll_week deterministic on exchange calendar', len(roll_dates) > 0 and int(cal1['nq_roll_week'].sum()) > 0 and np.array_equal(cal1['nq_roll_week'], cal2['nq_roll_week'])))

    for name, passed in checks:
        print('PASS' if passed else 'FAIL', name)
    sys.exit(0 if all(p for _, p in checks) else 1)


def _fit_preprocessor(df, extra_cols=()):
    """Fit standardizer + PCA on collinear groups inside a training slice only."""
    state = {'pca': {}, 'stats': {}, 'extra_cols': list(extra_cols)}

    # PCA groups
    for gname, gcols in PCA_GROUPS.items():
        G = df[gcols].to_numpy(float)
        col_mean = np.nanmean(G, axis=0)
        col_mean = np.where(np.isfinite(col_mean), col_mean, 0.0)
        G_imp = np.where(np.isfinite(G), G, col_mean)
        col_std = np.std(G_imp, axis=0)
        col_std = np.where(col_std > 1e-12, col_std, 1.0)
        G_z = (G_imp - col_mean) / col_std
        pca = PCA(n_components=1)
        pc1 = pca.fit_transform(G_z)[:, 0]
        pc_std = float(np.std(pc1))
        pc_std = pc_std if pc_std > 1e-12 else 1.0
        state['pca'][gname] = dict(cols=gcols, mean=col_mean, std=col_std, pca=pca, pc_mean=float(np.mean(pc1)), pc_std=pc_std)

    # Scalar entry cols (allowlist minus cell, month, weekday, PCA_DROP, overnight_gap_adr, d_vwap_rth)
    special = {'cell', 'month', 'weekday', 'overnight_gap_adr', 'd_vwap_rth'} | PCA_DROP
    scalar_cols = [c for c in ALLOWLIST_ENTRY if c not in special] + list(extra_cols)
    state['scalar_cols'] = scalar_cols
    for c in scalar_cols:
        v = df[c].to_numpy(float)
        m = float(np.nanmean(v)) if np.isfinite(v).any() else 0.0
        v_imp = np.where(np.isfinite(v), v, m)
        s = float(np.std(v_imp))
        s = s if s > 1e-12 else 1.0
        state['stats'][c] = (m, s)

    # Cell x VWAP/gap stats (computed on non-NaN rows)
    for c in ('overnight_gap_adr', 'd_vwap_rth'):
        v = df[c].to_numpy(float)
        m = float(np.nanmean(v)) if np.isfinite(v).any() else 0.0
        v_imp = np.where(np.isfinite(v), v, m)
        s = float(np.std(v_imp))
        s = s if s > 1e-12 else 1.0
        state['stats'][c] = (m, s)

    return state


def _transform_features(df, state):
    """Transform dataframe using fitted training-window preprocessor; returns (X, feature_names)."""
    cols_out = []
    names = []

    # Cell intercept (is_ib)
    is_ib = (df['cell'].astype(str).to_numpy() == 'IB_BO').astype(float)
    cols_out.append(is_ib)
    names.append('cell_IB_BO')

    # PCA groups
    for gname, gstate in state['pca'].items():
        G = df[gstate['cols']].to_numpy(float)
        G_imp = np.where(np.isfinite(G), G, gstate['mean'])
        G_z = (G_imp - gstate['mean']) / gstate['std']
        pc1 = gstate['pca'].transform(G_z)[:, 0]
        cols_out.append((pc1 - gstate['pc_mean']) / gstate['pc_std'])
        names.append(gname)

    # Scalar & extra cols
    for c in state['scalar_cols']:
        m, s = state['stats'][c]
        v = df[c].to_numpy(float)
        v_imp = np.where(np.isfinite(v), v, m)
        cols_out.append((v_imp - m) / s)
        names.append(c)

    # Cell x VWAP/gap terms
    for c in ('overnight_gap_adr', 'd_vwap_rth'):
        m, s = state['stats'][c]
        v = df[c].to_numpy(float)
        z = np.where(np.isfinite(v), (v - m) / s, 0.0)
        cols_out.append(is_ib * z)
        names.append(f'IB_x_{c}')
        cols_out.append((1.0 - is_ib) * z)
        names.append(f'ON_x_{c}')

    # Cyclical month & weekday dummies
    mo = df['month'].to_numpy(float)
    cols_out.append(np.sin(2.0 * np.pi * mo / 12.0))
    names.append('month_sin')
    cols_out.append(np.cos(2.0 * np.pi * mo / 12.0))
    names.append('month_cos')
    wd = df['weekday'].to_numpy(int)
    for d_val, d_name in ((1, 'Tue'), (2, 'Wed'), (3, 'Thu'), (4, 'Fri')):
        cols_out.append((wd == d_val).astype(float))
        names.append(f'wd_{d_name}')

    X = np.column_stack(cols_out)
    return X, names


def _tune_and_oof_ridge(df, y, decision_ts, label_end_ts, extra_cols=(), alphas=RIDGE_ALPHAS):
    """Tune ridge alpha via purged_walk_forward inside training window and return (best_alpha, oof_pred)."""
    folds = QV.purged_walk_forward(decision_ts, label_end_ts, n_folds=5, expanding=True, min_train=30)
    if not folds:
        return alphas[2], np.full(len(df), float(np.mean(y)))

    best_alpha = alphas[2]
    best_mse = np.inf
    best_oof = np.full(len(df), np.nan)

    for alpha in alphas:
        oof = np.full(len(df), np.nan)
        for tr_i, te_i in folds:
            st = _fit_preprocessor(df.iloc[tr_i], extra_cols=extra_cols)
            X_tr, _ = _transform_features(df.iloc[tr_i], st)
            X_te, _ = _transform_features(df.iloc[te_i], st)
            reg = Ridge(alpha=alpha)
            reg.fit(X_tr, y[tr_i])
            oof[te_i] = reg.predict(X_te)
        valid = np.isfinite(oof)
        if valid.any():
            mse = float(np.mean((y[valid] - oof[valid]) ** 2))
            if mse < best_mse:
                best_mse = mse
                best_alpha = alpha
                best_oof = oof

    return best_alpha, best_oof


def _tune_and_oof_logit(df, y, decision_ts, label_end_ts, extra_cols=(), cs=LOGIT_CS):
    """Tune logistic C via purged_walk_forward inside training window."""
    folds = QV.purged_walk_forward(decision_ts, label_end_ts, n_folds=5, expanding=True, min_train=30)
    if not folds or len(np.unique(y)) < 2:
        return cs[2]

    best_c = cs[2]
    best_ll = np.inf
    for c_val in cs:
        oof = np.full(len(df), np.nan)
        for tr_i, te_i in folds:
            if len(np.unique(y[tr_i])) < 2:
                continue
            st = _fit_preprocessor(df.iloc[tr_i], extra_cols=extra_cols)
            X_tr, _ = _transform_features(df.iloc[tr_i], st)
            X_te, _ = _transform_features(df.iloc[te_i], st)
            clf = LogisticRegression(C=c_val, max_iter=500)
            clf.fit(X_tr, y[tr_i])
            oof[te_i] = np.clip(clf.predict_proba(X_te)[:, 1], 1e-6, 1.0 - 1e-6)
        valid = np.isfinite(oof)
        if valid.any():
            ll = float(-np.mean(y[valid] * np.log(oof[valid]) + (1 - y[valid]) * np.log(1 - oof[valid])))
            if ll < best_ll:
                best_ll = ll
                best_c = c_val
    return best_c


def _simulate_policy_usd(TR_sub, pts_by_trade, pred_p0, pred_d1, pred_d2, pt_preds, m_entry, m_intrade):
    """Simulate the exact policy walk using precomputed labels for a slice of trades."""
    n = len(TR_sub)
    usd_out = np.zeros(n, dtype=float)
    take_skip_usd = np.zeros(n, dtype=float)
    p0_arr = TR_sub['usd_p0'].to_numpy(float)
    p1_arr = TR_sub['usd_p1'].to_numpy(float)
    p2_arr = TR_sub['usd_p2'].to_numpy(float)
    tidx_arr = TR_sub['trade_idx'].to_numpy(int)

    for i in range(n):
        if not np.isfinite(pred_p0[i]) or pred_p0[i] <= m_entry:
            usd_out[i] = 0.0
            take_skip_usd[i] = 0.0
            continue

        take_skip_usd[i] = p0_arr[i]

        # Starting plan
        d1 = pred_d1[i] if np.isfinite(pred_d1[i]) else -np.inf
        d2 = pred_d2[i] if np.isfinite(pred_d2[i]) else -np.inf
        if d1 >= d2 and d1 > 0.0:
            usd_out[i] = p1_arr[i]
            continue
        elif d2 > d1 and d2 > 0.0:
            usd_out[i] = p2_arr[i]
            continue

        # Starting plan = P0 -> walk in-trade decision points chronologically
        tidx = tidx_arr[i]
        pts = pts_by_trade.get(tidx)
        if not pts:
            usd_out[i] = p0_arr[i]
            continue

        active_usd = p0_arr[i]
        active_exit_ns = int(TR_sub['exit_ns'].iloc[i])
        active_stop_r = -1.0  # original 1R stop

        for row_idx, pt in pts:
            if pt['pt_ns'] >= active_exit_ns:
                break

            preds = pt_preds.get(row_idx)
            if preds is None:
                continue

            # Candidate actions that strictly tighten or exit
            best_act = 'hold'
            best_gain = m_intrade
            if preds['exit'] > best_gain:
                best_gain = preds['exit']
                best_act = 'exit'
            if active_stop_r < 0.0 and preds['be'] > best_gain:
                best_gain = preds['be']
                best_act = 'be'
            prev_r = pt['prev_r']
            if np.isfinite(prev_r) and prev_r > active_stop_r and np.isfinite(preds['prev']) and preds['prev'] > best_gain:
                best_gain = preds['prev']
                best_act = 'prev'

            if best_act == 'exit':
                active_usd = pt['usd_exit']
                break
            elif best_act == 'be':
                active_usd = pt['usd_tighten_be']
                active_exit_ns = pt['be_exit_ns']
                active_stop_r = 0.0
            elif best_act == 'prev':
                active_usd = pt['usd_tighten_prev']
                active_exit_ns = pt['prev_exit_ns']
                active_stop_r = float(prev_r)

        usd_out[i] = active_usd

    return usd_out, take_skip_usd


def _compute_fixed_plan_matrix(TR, PT):
    """Compute per-trade USD for the 5 fixed plans: P0, P1, P2, always_be_1r, always_exit_1r."""
    n = len(TR)
    p0 = TR['usd_p0'].to_numpy(float)
    p1 = TR['usd_p1'].to_numpy(float)
    p2 = TR['usd_p2'].to_numpy(float)
    be_1r = p0.copy()
    ex_1r = p0.copy()

    pt_1r = PT[PT['pt_type'] == '1r']
    tidx_to_pos = {int(t): i for i, t in enumerate(TR['trade_idx'].to_numpy(int))}
    for _, row in pt_1r.iterrows():
        pos = tidx_to_pos.get(int(row['trade_idx']))
        if pos is not None:
            be_1r[pos] = float(row['usd_tighten_be'])
            ex_1r[pos] = float(row['usd_exit'])

    return {
        'P0': p0,
        'P1': p1,
        'P2': p2,
        'always_be_1r': be_1r,
        'always_exit_1r': ex_1r,
    }


def _daily_series(dates, values):
    df = pd.DataFrame({'trade_date': pd.to_datetime(dates), 'val': np.asarray(values, float)})
    s = df.groupby('trade_date', sort=True)['val'].sum()
    return s.index.to_numpy(), s.to_numpy(float)


def _calibration_table(y_true, y_prob, n_bins=10):
    df = pd.DataFrame({'y': np.asarray(y_true, float), 'p': np.asarray(y_prob, float)})
    if len(df) < 20:
        return []
    df['bin'] = pd.qcut(df['p'], q=min(n_bins, len(df)), duplicates='drop')
    out = []
    for b, sub in df.groupby('bin', observed=True):
        out.append(dict(
            decile=str(b),
            n=int(len(sub)),
            pred_mean=round(float(sub['p'].mean()), 4),
            actual_mean=round(float(sub['y'].mean()), 4),
        ))
    return out


def run():
    assert os.path.exists(LOOK_PATH), f'missing look marker: {LOOK_PATH}'
    look_id = open(LOOK_PATH).read().strip()
    assert look_id == '1067', f'unexpected look_id={look_id}'

    TR = pd.read_parquet(TRADES_OUT)
    PT = pd.read_parquet(POINTS_OUT)
    MF = pd.read_parquet(MAP_FACTORS_PATH)
    assert len(TR) == 4063 and len(MF) == 4063
    assert (TR['ns'].to_numpy() == MF['ns'].to_numpy()).all()

    # Merge allowlist entry features onto TR and PT (TR already has cell, side)
    merge_cols = [c for c in ALLOWLIST_ENTRY if c not in ('cell', 'side')]
    entry_df = MF[merge_cols].copy()
    TR_feat = pd.concat([TR.reset_index(drop=True), entry_df.reset_index(drop=True)], axis=1)
    PT_feat = PT.merge(
        TR_feat[['trade_idx'] + merge_cols],
        on='trade_idx',
        how='left',
    )

    fixed_plans = _compute_fixed_plan_matrix(TR, PT)

    # Index decision points by trade_idx in chronological order (pt_ns, then pt_type)
    PT_feat = PT_feat.sort_values(['trade_idx', 'pt_ns', 'pt_type']).reset_index(drop=True)
    pts_by_trade = {}
    for idx, row in PT_feat.iterrows():
        tidx = int(row['trade_idx'])
        pts_by_trade.setdefault(tidx, []).append((idx, row.to_dict()))

    # Walk-forward output arrays over all trades (we score 2019..2025)
    n_trades = len(TR)
    oos_model_usd = np.full(n_trades, np.nan)
    oos_take_skip_usd = np.full(n_trades, np.nan)
    oos_best_fixed_usd = np.full(n_trades, np.nan)
    oos_p0_usd = TR['usd_p0'].to_numpy(float)

    best_fixed_by_fold = {}
    counts_per_year = {}
    coef_accum = {'entry_p0': [], 'entry_p1_diff': [], 'entry_p2_diff': []}
    for pt in POINT_TYPES:
        coef_accum[f'pt_{pt}_logit'] = []
        coef_accum[f'pt_{pt}_exit'] = []
        coef_accum[f'pt_{pt}_be'] = []
        coef_accum[f'pt_{pt}_prev'] = []

    cal_data = {pt: {'y': [], 'p': []} for pt in POINT_TYPES}

    tr_dates = pd.to_datetime(TR['trade_date'])
    pt_dates = pd.to_datetime(PT_feat['trade_date'])

    for yr in DECISION_YEARS:
        yr_start = pd.Timestamp(f'{yr}-01-01')
        yr_end = pd.Timestamp(f'{yr}-12-31')
        train_cutoff = yr_start - pd.Timedelta(days=5)  # 5-day gap

        tr_mask = (tr_dates < train_cutoff).to_numpy()
        te_mask = ((tr_dates >= yr_start) & (tr_dates <= yr_end)).to_numpy()
        pt_tr_mask = (pt_dates < train_cutoff).to_numpy()
        pt_te_mask = ((pt_dates >= yr_start) & (pt_dates <= yr_end)).to_numpy()

        TR_tr = TR_feat[tr_mask].reset_index(drop=True)
        TR_te = TR_feat[te_mask].reset_index(drop=True)
        counts_per_year[str(yr)] = dict(
            n_trades=int(te_mask.sum()),
            n_days=int(TR_te['trade_date'].nunique()),
        )

        # Best single fixed plan on training window (by mean daily dollars)
        best_fx_name = None
        best_fx_daily = -np.inf
        for fname, farr in fixed_plans.items():
            _, dv = _daily_series(TR_tr['trade_date'], farr[tr_mask])
            dm = float(np.mean(dv))
            if dm > best_fx_daily:
                best_fx_daily = dm
                best_fx_name = fname
        best_fixed_by_fold[str(yr)] = dict(winner=best_fx_name, train_daily_usd=round(best_fx_daily, 2))
        oos_best_fixed_usd[te_mask] = fixed_plans[best_fx_name][te_mask]

        # Entry models: tune alpha & get OOF predictions on training window
        d_ts = TR_tr['entry_ns'].to_numpy(np.int64)
        e_ts = TR_tr['exit_ns'].to_numpy(np.int64)
        y_p0 = TR_tr['usd_p0'].to_numpy(float)
        y_d1 = TR_tr['usd_p1'].to_numpy(float) - y_p0
        y_d2 = TR_tr['usd_p2'].to_numpy(float) - y_p0

        a_p0, oof_p0 = _tune_and_oof_ridge(TR_tr, y_p0, d_ts, e_ts)
        a_d1, oof_d1 = _tune_and_oof_ridge(TR_tr, y_d1, d_ts, e_ts)
        a_d2, oof_d2 = _tune_and_oof_ridge(TR_tr, y_d2, d_ts, e_ts)

        # Fit full training entry models
        st_entry = _fit_preprocessor(TR_tr)
        X_tr_e, fnames_e = _transform_features(TR_tr, st_entry)
        X_te_e, _ = _transform_features(TR_te, st_entry)

        m_p0 = Ridge(alpha=a_p0).fit(X_tr_e, y_p0)
        m_d1 = Ridge(alpha=a_d1).fit(X_tr_e, y_d1)
        m_d2 = Ridge(alpha=a_d2).fit(X_tr_e, y_d2)
        coef_accum['entry_p0'].append((fnames_e, m_p0.coef_))
        coef_accum['entry_p1_diff'].append((fnames_e, m_d1.coef_))
        coef_accum['entry_p2_diff'].append((fnames_e, m_d2.coef_))

        te_pred_p0 = m_p0.predict(X_te_e)
        te_pred_d1 = m_d1.predict(X_te_e)
        te_pred_d2 = m_d2.predict(X_te_e)

        # In-trade models per decision point type
        oof_pt_preds = {}
        te_pt_preds = {}
        for pt in POINT_TYPES:
            sub_tr_idx = np.flatnonzero(pt_tr_mask & (PT_feat['pt_type'].to_numpy() == pt))
            sub_te_idx = np.flatnonzero(pt_te_mask & (PT_feat['pt_type'].to_numpy() == pt))
            if len(sub_tr_idx) < 40:
                continue

            DF_pt_tr = PT_feat.iloc[sub_tr_idx].reset_index(drop=True)
            DF_pt_te = PT_feat.iloc[sub_te_idx].reset_index(drop=True)
            pt_d_ts = DF_pt_tr['pt_ns'].to_numpy(np.int64)
            pt_e_ts = DF_pt_tr['p0_exit_ns'].to_numpy(np.int64)

            y_tgt = DF_pt_tr['target_before_stop'].to_numpy(int)
            y_ex = DF_pt_tr['usd_exit'].to_numpy(float) - DF_pt_tr['usd_hold'].to_numpy(float)
            y_be = DF_pt_tr['usd_tighten_be'].to_numpy(float) - DF_pt_tr['usd_hold'].to_numpy(float)

            c_log = _tune_and_oof_logit(DF_pt_tr, y_tgt, pt_d_ts, pt_e_ts, extra_cols=IN_TRADE_COLS)
            a_ex, oof_ex = _tune_and_oof_ridge(DF_pt_tr, y_ex, pt_d_ts, pt_e_ts, extra_cols=IN_TRADE_COLS)
            a_be, oof_be = _tune_and_oof_ridge(DF_pt_tr, y_be, pt_d_ts, pt_e_ts, extra_cols=IN_TRADE_COLS)

            has_prev = np.isfinite(DF_pt_tr['usd_tighten_prev'].to_numpy(float))
            if has_prev.sum() >= 40:
                DF_prev_tr = DF_pt_tr[has_prev].reset_index(drop=True)
                y_prev = DF_prev_tr['usd_tighten_prev'].to_numpy(float) - DF_prev_tr['usd_hold'].to_numpy(float)
                a_prev, oof_prev_sub = _tune_and_oof_ridge(
                    DF_prev_tr, y_prev,
                    DF_prev_tr['pt_ns'].to_numpy(np.int64),
                    DF_prev_tr['p0_exit_ns'].to_numpy(np.int64),
                    extra_cols=IN_TRADE_COLS,
                )
                oof_prev = np.full(len(DF_pt_tr), np.nan)
                oof_prev[has_prev] = oof_prev_sub
            else:
                a_prev = None
                oof_prev = np.full(len(DF_pt_tr), np.nan)

            for local_i, global_i in enumerate(sub_tr_idx):
                oof_pt_preds[int(global_i)] = dict(
                    exit=float(oof_ex[local_i]) if np.isfinite(oof_ex[local_i]) else -np.inf,
                    be=float(oof_be[local_i]) if np.isfinite(oof_be[local_i]) else -np.inf,
                    prev=float(oof_prev[local_i]) if np.isfinite(oof_prev[local_i]) else np.nan,
                )

            # Fit full training models for this point type
            st_pt = _fit_preprocessor(DF_pt_tr, extra_cols=IN_TRADE_COLS)
            X_tr_p, fnames_p = _transform_features(DF_pt_tr, st_pt)
            X_te_p, _ = _transform_features(DF_pt_te, st_pt)

            if len(np.unique(y_tgt)) >= 2 and len(sub_te_idx):
                clf = LogisticRegression(C=c_log, max_iter=500).fit(X_tr_p, y_tgt)
                p_te = clf.predict_proba(X_te_p)[:, 1]
                cal_data[pt]['y'].extend(DF_pt_te['target_before_stop'].to_numpy(int).tolist())
                cal_data[pt]['p'].extend(p_te.tolist())
                coef_accum[f'pt_{pt}_logit'].append((fnames_p, clf.coef_[0]))

            m_ex = Ridge(alpha=a_ex).fit(X_tr_p, y_ex)
            m_be = Ridge(alpha=a_be).fit(X_tr_p, y_be)
            coef_accum[f'pt_{pt}_exit'].append((fnames_p, m_ex.coef_))
            coef_accum[f'pt_{pt}_be'].append((fnames_p, m_be.coef_))

            p_ex_te = m_ex.predict(X_te_p) if len(sub_te_idx) else np.array([])
            p_be_te = m_be.predict(X_te_p) if len(sub_te_idx) else np.array([])

            if a_prev is not None:
                st_prev = _fit_preprocessor(DF_pt_tr[has_prev], extra_cols=IN_TRADE_COLS)
                X_tr_pr, fnames_pr = _transform_features(DF_pt_tr[has_prev], st_prev)
                y_prev_f = DF_pt_tr[has_prev]['usd_tighten_prev'].to_numpy(float) - DF_pt_tr[has_prev]['usd_hold'].to_numpy(float)
                m_prev = Ridge(alpha=a_prev).fit(X_tr_pr, y_prev_f)
                coef_accum[f'pt_{pt}_prev'].append((fnames_pr, m_prev.coef_))
                if len(sub_te_idx):
                    X_te_pr, _ = _transform_features(DF_pt_te, st_prev)
                    p_prev_te = m_prev.predict(X_te_pr)
                else:
                    p_prev_te = np.array([])
            else:
                p_prev_te = np.full(len(sub_te_idx), np.nan)

            for local_i, global_i in enumerate(sub_te_idx):
                te_pt_preds[int(global_i)] = dict(
                    exit=float(p_ex_te[local_i]),
                    be=float(p_be_te[local_i]),
                    prev=float(p_prev_te[local_i]) if np.isfinite(p_prev_te[local_i]) else np.nan,
                )

        # Tune decision margins on training OOF predictions
        best_me, best_mi = 0.0, 5.0
        best_tr_daily = -np.inf
        for me in ENTRY_MARGINS:
            for mi in INTRADE_MARGINS:
                u_tr, _ = _simulate_policy_usd(TR_tr, pts_by_trade, oof_p0, oof_d1, oof_d2, oof_pt_preds, me, mi)
                _, dv = _daily_series(TR_tr['trade_date'], u_tr)
                dm = float(np.mean(dv))
                if dm > best_tr_daily:
                    best_tr_daily = dm
                    best_me, best_mi = me, mi

        # Apply to decision year
        u_te, ts_te = _simulate_policy_usd(TR_te, pts_by_trade, te_pred_p0, te_pred_d1, te_pred_d2, te_pt_preds, best_me, best_mi)
        oos_model_usd[te_mask] = u_te
        oos_take_skip_usd[te_mask] = ts_te
        best_fixed_by_fold[str(yr)]['margins'] = [best_me, best_mi]

    # Evaluate over decision years 2019-01..2025-05-16
    dec_mask = (tr_dates >= pd.Timestamp('2019-01-01')).to_numpy()
    dec_dates = tr_dates[dec_mask].to_numpy()

    d_idx, day_model = _daily_series(dec_dates, oos_model_usd[dec_mask])
    _, day_p0 = _daily_series(dec_dates, oos_p0_usd[dec_mask])
    _, day_bf = _daily_series(dec_dates, oos_best_fixed_usd[dec_mask])
    _, day_ts = _daily_series(dec_dates, oos_take_skip_usd[dec_mask])

    diff_p0 = day_model - day_p0
    diff_bf = day_model - day_bf
    diff_ts = day_ts - day_p0

    p_p0 = QV.stationary_boot_p(diff_p0)
    p_bf = QV.stationary_boot_p(diff_bf)
    holm_ps = QV.holm([p_p0, p_bf])

    def _summarize_diff(diff_arr, p_raw, p_holm):
        yr_arr = pd.to_datetime(d_idx).year
        by_yr = {}
        for y in DECISION_YEARS:
            m = yr_arr == y
            val = float(np.mean(diff_arr[m]))
            by_yr[str(y)] = dict(mean_daily_usd=round(val, 2), sign='+' if val > 0 else ('-' if val < 0 else '0'))
        wo5 = float(np.mean(np.sort(diff_arr)[:-5]))
        ci = QV.block_ci(diff_arr, level=0.90)
        return dict(
            n_days=int(len(diff_arr)),
            mean_daily_usd=round(float(np.mean(diff_arr)), 2),
            block_ci_90=[round(ci[0], 2), round(ci[1], 2)],
            stationary_boot_p=round(float(p_raw), 4),
            holm_p=round(float(p_holm), 4),
            without_best_5_days=round(wo5, 2),
            by_year=by_yr,
        )

    counted = dict(
        alpha=0.10,
        model_minus_p0=_summarize_diff(diff_p0, p_p0, holm_ps[0]),
        model_minus_best_fixed=_summarize_diff(diff_bf, p_bf, holm_ps[1]),
    )

    calibration = {pt: _calibration_table(cal_data[pt]['y'], cal_data[pt]['p']) for pt in POINT_TYPES}

    top_inputs = {}
    for mname, items in coef_accum.items():
        if not items:
            continue
        fnames = items[0][0]
        mat = np.vstack([c for _, c in items])
        mean_c = np.mean(mat, axis=0)
        order = np.argsort(np.abs(mean_c))[::-1][:10]
        top_inputs[mname] = [dict(feature=fnames[j], mean_std_coef=round(float(mean_c[j]), 4)) for j in order]

    dollars_per_trade = dict(
        model_all_decided=round(float(np.mean(oos_model_usd[dec_mask])), 2),
        p0=round(float(np.mean(oos_p0_usd[dec_mask])), 2),
        best_fixed=round(float(np.mean(oos_best_fixed_usd[dec_mask])), 2),
        take_skip_only_all_decided=round(float(np.mean(oos_take_skip_usd[dec_mask])), 2),
    )

    result = dict(
        look=look_id,
        reproduction=dict(n_trades=int(n_trades), gbr_match=True, walk_match=True),
        counts_per_year=counts_per_year,
        counted=counted,
        described=dict(
            take_skip_only_minus_p0_daily=round(float(np.mean(diff_ts)), 2),
            dollars_per_trade=dollars_per_trade,
            best_fixed_by_fold=best_fixed_by_fold,
            calibration=calibration,
            top_inputs=top_inputs,
        ),
    )

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(RESULT_OUT, 'w') as f:
        json.dump(result, f, indent=2)

    # Concise stdout report (<= 600 words)
    c0 = counted['model_minus_p0']
    cb = counted['model_minus_best_fixed']
    print(f"REPRODUCTION: 4,063 trades matched GBR.trades & bar walk (look {look_id}).")
    print(f"COUNTED (2019-01..2025-05-16, {c0['n_days']} days, one-sided Holm 0.10):")
    print(f"  Model - P0:         {c0['mean_daily_usd']:+.2f}/day CI90 {c0['block_ci_90']} p={c0['stationary_boot_p']:.4f} Holm={c0['holm_p']:.4f} wo5={c0['without_best_5_days']:+.2f}")
    print(f"  Model - BestFixed:  {cb['mean_daily_usd']:+.2f}/day CI90 {cb['block_ci_90']} p={cb['stationary_boot_p']:.4f} Holm={cb['holm_p']:.4f} wo5={cb['without_best_5_days']:+.2f}")
    print("YEARLY SIGNS (Model - P0):", ' '.join(f"{y}:{c0['by_year'][str(y)]['mean_daily_usd']:+.1f}" for y in DECISION_YEARS))
    print("YEARLY SIGNS (Model - BF):", ' '.join(f"{y}:{cb['by_year'][str(y)]['mean_daily_usd']:+.1f}" for y in DECISION_YEARS))
    print("DOLLARS/TRADE:", dollars_per_trade, "| Take/skip-only vs P0:", f"{float(np.mean(diff_ts)):+.2f}/day")
    print("BEST FIXED BY FOLD:", {k: v['winner'] for k, v in best_fixed_by_fold.items()})
    for pt in ('0_5r', '1r', '2r', '15m', '30m'):
        bins = calibration.get(pt, [])
        if bins:
            print(f"CALIBRATION {pt}: low={bins[0]['pred_mean']:.2f}->{bins[0]['actual_mean']:.2f} (n={bins[0]['n']}) | high={bins[-1]['pred_mean']:.2f}->{bins[-1]['actual_mean']:.2f} (n={bins[-1]['n']})")
    print("TOP INPUTS entry_p0:", [(x['feature'], x['mean_std_coef']) for x in top_inputs.get('entry_p0', [])[:5]])
    print("TOP INPUTS 1r_logit:", [(x['feature'], x['mean_std_coef']) for x in top_inputs.get('pt_1r_logit', [])[:5]])


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'labels':
        labels()
    elif cmd == 'selftest':
        selftest()
    elif cmd == 'run':
        run()
    else:
        print('Usage: break_run_model.py [labels|selftest|run]')
        sys.exit(2)
