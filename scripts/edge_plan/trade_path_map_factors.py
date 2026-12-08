"""Row 393 Amendment A (docs/TRADE_PATH_MAP_PREREG_20261208.md): extra factors on the trade-path map (DESCRIBE ONLY).
Reads scratch/edge_plan/trade_path_map/map.parquet (J253, 4,063 trades, 2016-10-07..2025-05-16) and writes
map_factors.parquet and summary_factors.json.
Stages: selftest | run
Usage:
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/trade_path_map_factors.py selftest
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/trade_path_map_factors.py run
"""
import gc
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN_ROOT = '/home/mmoniz/trading-journal'
for _p in (
    HERE,
    os.path.join(MAIN_ROOT, 'scripts', 'edge_plan'),
    os.path.join(MAIN_ROOT, 'scripts', 'msm'),
    os.path.join(MAIN_ROOT, 'scripts'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import edge_rotation as ER  # noqa: E402
from audit_value_area import compute_profile  # noqa: E402  (house computeProfile, hr-021 / hr-022)

V = ER.AC.L.V
MIN = 60_000_000_000
CUTOFF_DATE = pd.Timestamp('2025-05-16')
CUTOFF_NS = pd.Timestamp('2025-05-16 23:59:59', tz='UTC').value
RTY_START = pd.Timestamp('2017-06-08')
VIX1D_START = pd.Timestamp('2022-05-13')

DATA_DIR = os.path.join(MAIN_ROOT, 'scratch', 'edge_plan', 'trade_path_map')
LOOK_PATH = os.path.join(DATA_DIR, 'look.txt')
MAP_PATH = os.path.join(DATA_DIR, 'map.parquet')
MAP_FACTORS_PATH = os.path.join(DATA_DIR, 'map_factors.parquet')
SUMMARY_FACTORS_PATH = os.path.join(DATA_DIR, 'summary_factors.json')

SM_DIR = os.path.join(MAIN_ROOT, 'scratch', 'stat_model')
IV_DIR = os.path.join(MAIN_ROOT, 'scratch', 'iv')
GEX_CSV = os.path.join(MAIN_ROOT, 'data', 'external', 'squeezemetrics_DIX.csv')
ROLL_NQ_PATH = os.path.join(SM_DIR, 'roll_NQ.parquet')

CHECKPOINTS = (5, 15, 30, 60, 120)
R_LEVELS = (('0_5r', 0.5), ('1r', 1.0), ('1_5r', 1.5), ('2r', 2.0), ('3r', 3.0))
TOUCH_TOL = 0.01
VX_MONTHS = {c: i + 1 for i, c in enumerate('FGHJKMNQUVXZ')}


def _session_bounds(td_arr):
    cuts = np.flatnonzero(np.r_[True, td_arr[1:] != td_arr[:-1], True])
    return {td_arr[a]: (int(a), int(b)) for a, b in zip(cuts[:-1], cuts[1:])}


def _adr20_by_session(df):
    rng = df.groupby('trade_date', sort=True).agg(h=('high', 'max'), l=('low', 'min'))
    return (rng['h'] - rng['l']).shift(1).rolling(20, min_periods=20).mean()


def compute_nq_break_and_structure(B, E, i0_arr, i_exit_arr):
    """Compute NQ break-bar tags, structure tags, RVOL30_clock, session return, and MAE-before-MFE.
    All break-bar and structure tags use only bars with bar_ns <= E.ns (strictly before entry_ns).
    """
    ns = B['ns'].to_numpy(np.int64)
    td = pd.to_datetime(B['trade_date']).to_numpy()
    clk = B['clock'].to_numpy(int)
    op = B['open'].to_numpy(float)
    hi = B['high'].to_numpy(float)
    lo = B['low'].to_numpy(float)
    cl = B['close'].to_numpy(float)
    vol = B['volume'].to_numpy(float)
    ct = B['contract'].astype(str).to_numpy()

    etmin = (clk - 1) % 1440
    rth_mask = (etmin >= 570) & (etmin < 960)
    sess_bounds = _session_bounds(td)

    on_mask = (clk > 1080) | (clk <= 570)
    ib_mask = (clk >= 571) & (clk <= 630)
    sess_edges = {}
    for d, (a, b) in sess_bounds.items():
        om = on_mask[a:b]
        im = ib_mask[a:b]
        sess_edges[d] = dict(
            onH=float(np.max(hi[a:b][om])) if om.any() else np.nan,
            onL=float(np.min(lo[a:b][om])) if om.any() else np.nan,
            ibH=float(np.max(hi[a:b][im])) if im.any() else np.nan,
            ibL=float(np.min(lo[a:b][im])) if im.any() else np.nan,
        )

    # Prior RTH session high, low, close, VAH, VAL, POC (via compute_profile) and current RTH open
    rth_stats = {}
    for d, (a, b) in sess_bounds.items():
        rm = rth_mask[a:b]
        if rm.any():
            ra = np.flatnonzero(rm) + a
            prof = compute_profile(hi[ra], lo[ra], vol[ra])
            rth_stats[d] = dict(
                contract=ct[ra[-1]],
                high=float(np.max(hi[ra])),
                low=float(np.min(lo[ra])),
                close=float(cl[ra[-1]]),
                open=float(op[ra[0]]),
                poc=float(prof[0]) if prof else np.nan,
                vah=float(prof[1]) if prof else np.nan,
                val=float(prof[2]) if prof else np.nan,
            )
    sorted_days = sorted(sess_bounds.keys())
    prior_rth = {}
    prev_d = None
    for d in sorted_days:
        if prev_d is not None and prev_d in rth_stats:
            prior_rth[d] = rth_stats[prev_d]
        if d in rth_stats:
            prev_d = d

    # Precompute RVOL30_clock volume matrices: mt in 0..1439 where 18:00 ET = 0
    idx_d, days_idx = pd.factorize(pd.to_datetime(td), sort=True)
    mt = (clk - 1 - 1080) % 1440
    V_mat = np.zeros((len(days_idx), 1440), dtype=float)
    C_mat = np.zeros((len(days_idx), 1440), dtype=int)
    np.add.at(V_mat, (idx_d, mt), vol)
    np.add.at(C_mat, (idx_d, mt), 1)
    V_cum = np.concatenate([np.zeros((len(days_idx), 1)), np.cumsum(V_mat, axis=1)], axis=1)
    C_cum = np.concatenate([np.zeros((len(days_idx), 1), dtype=int), np.cumsum(C_mat, axis=1)], axis=1)
    mt_930 = (570 - 1080) % 1440  # 930

    n_ev = len(E)
    e_ns = E['ns'].to_numpy(np.int64)
    e_td = pd.to_datetime(E['trade_date']).to_numpy()
    e_side = E['side'].to_numpy(float)
    e_adr = E['adr'].to_numpy(float)
    e_cell = E['cell'].astype(str).to_numpy()
    e_entry = E['entry'].to_numpy(float)

    i_brk = np.searchsorted(ns, e_ns, side='right') - 1
    assert np.all((i_brk >= 0) & (ns[i_brk] == e_ns)), 'break bar ns not found in NQ bars'

    bb_rng = np.full(n_ev, np.nan)
    bb_close_loc = np.full(n_ev, np.nan)
    touches = np.full(n_ev, np.nan)
    pre30_range_adr = np.full(n_ev, np.nan)
    rvol30_clock = np.full(n_ev, np.nan)
    rvol30_shorter_window = np.zeros(n_ev, dtype=bool)

    d_pd_high = np.full(n_ev, np.nan)
    d_pd_low = np.full(n_ev, np.nan)
    d_pd_vah = np.full(n_ev, np.nan)
    d_pd_val = np.full(n_ev, np.nan)
    d_pd_poc = np.full(n_ev, np.nan)
    overnight_gap_adr = np.full(n_ev, np.nan)
    d_vwap_rth = np.full(n_ev, np.nan)
    nq_sess_ret_adr = np.full(n_ev, np.nan)
    mae_before_mfe_pts = np.full(n_ev, np.nan)

    td_to_si = {d: i for i, d in enumerate(days_idx.to_numpy())}

    for n in range(n_ev):
        kb = int(i_brk[n])
        d = e_td[n]
        a, _ = sess_bounds[d]
        adr = float(e_adr[n])
        sd = float(e_side[n])
        c_b = float(cl[kb])
        h_b = float(hi[kb])
        l_b = float(lo[kb])
        rng_b = h_b - l_b

        # Break bar quality
        bb_rng[n] = rng_b / adr
        loc_raw = (c_b - l_b) / rng_b if rng_b > 0 else 0.5
        bb_close_loc[n] = loc_raw if sd > 0 else (1.0 - loc_raw)

        # Earlier touches of same edge that day (since 09:30 for ON_BO, 10:30 for IB_BO, strictly before kb)
        start_et = 630 if e_cell[n] == 'IB_BO' else 570
        ed_px = sess_edges[d]['ibH' if sd > 0 else 'ibL'] if e_cell[n] == 'IB_BO' else sess_edges[d]['onH' if sd > 0 else 'onL']
        sl_sess = slice(a, kb)
        m_win = etmin[sl_sess] >= start_et
        if m_win.any() and np.isfinite(ed_px):
            ext = hi[sl_sess][m_win] if sd > 0 else lo[sl_sess][m_win]
            touches[n] = float(np.sum(np.abs(ext - ed_px) <= TOUCH_TOL * adr))
        else:
            touches[n] = 0.0

        # 30 minutes strictly before break bar: [e_ns - 30m, e_ns) within same session
        t_lo = e_ns[n] - 30 * MIN
        m_pre = (ns[a:kb] >= t_lo) & (ns[a:kb] < e_ns[n])
        if m_pre.any():
            pre30_range_adr[n] = float(np.max(hi[a:kb][m_pre]) - np.min(lo[a:kb][m_pre])) / adr

        # rvol30_clock: 30 bars before break bar, never crossing 09:30
        si = td_to_si.get(d, -1)
        m_b = int(mt[kb])
        if si >= 0 and m_b > 0:
            if m_b >= mt_930:
                m_start = max(mt_930, m_b - 30)
                if m_b - m_start < 30:
                    rvol30_shorter_window[n] = True
            else:
                m_start = max(0, m_b - 30)
            if m_b > m_start:
                cur_v = V_cum[si, m_b] - V_cum[si, m_start]
                ref_v = V_cum[:si, m_b] - V_cum[:si, m_start]
                ref_c = C_cum[:si, m_b] - C_cum[:si, m_start]
                has = (ref_c > 0) & (ref_v > 0)
                vals = ref_v[has][-20:]
                if len(vals) >= 10:
                    med = float(np.median(vals))
                    if med > 0:
                        rvol30_clock[n] = float(cur_v / med)

        # Structure: prior RTH levels (same contract)
        pr = prior_rth.get(d)
        if pr is not None and pr['contract'] == ct[kb]:
            d_pd_high[n] = (c_b - pr['high']) / adr
            d_pd_low[n] = (c_b - pr['low']) / adr
            d_pd_vah[n] = (c_b - pr['vah']) / adr if np.isfinite(pr['vah']) else np.nan
            d_pd_val[n] = (c_b - pr['val']) / adr if np.isfinite(pr['val']) else np.nan
            d_pd_poc[n] = (c_b - pr['poc']) / adr if np.isfinite(pr['poc']) else np.nan
            if etmin[kb] >= 570 and d in rth_stats:
                overnight_gap_adr[n] = (rth_stats[d]['open'] - pr['close']) / adr

        # RTH VWAP stretch at break bar (NaN before 09:30)
        if etmin[kb] >= 570:
            sl_to_b = slice(a, kb + 1)
            rm_b = rth_mask[sl_to_b]
            if rm_b.any():
                v_r = vol[sl_to_b][rm_b]
                v_sum = float(np.sum(v_r))
                if v_sum > 0:
                    tp = (hi[sl_to_b][rm_b] + lo[sl_to_b][rm_b] + cl[sl_to_b][rm_b]) / 3.0
                    vwap = float(np.sum(tp * v_r)) / v_sum
                    d_vwap_rth[n] = (c_b - vwap) / adr

        # NQ session return in ADR units
        nq_sess_ret_adr[n] = (c_b - float(op[a])) / adr

        # MAE before MFE (points) over [i0, i_exit]
        i0 = int(i0_arr[n])
        ix = int(i_exit_arr[n])
        sl_tr = slice(i0, ix + 1)
        epx = float(e_entry[n])
        if sd > 0:
            fav = np.maximum(0.0, hi[sl_tr] - epx)
            adv = np.maximum(0.0, epx - lo[sl_tr])
        else:
            fav = np.maximum(0.0, epx - lo[sl_tr])
            adv = np.maximum(0.0, hi[sl_tr] - epx)
        k_mfe = int(np.argmax(fav))
        mae_before_mfe_pts[n] = float(np.max(adv[:k_mfe + 1]))

    return dict(
        bb_rng=bb_rng,
        bb_close_loc=bb_close_loc,
        touches=touches,
        pre30_range_adr=pre30_range_adr,
        rvol30_clock=rvol30_clock,
        rvol30_shorter_window=rvol30_shorter_window,
        d_pd_high=d_pd_high,
        d_pd_low=d_pd_low,
        d_pd_vah=d_pd_vah,
        d_pd_val=d_pd_val,
        d_pd_poc=d_pd_poc,
        overnight_gap_adr=overnight_gap_adr,
        d_vwap_rth=d_vwap_rth,
        nq_sess_ret_adr=nq_sess_ret_adr,
        mae_before_mfe_pts=mae_before_mfe_pts,
    )


def compute_other_index_tags(B, E, min_date=None):
    """Compute same-day ON/IB confirmation (yes/no as 1.0/0.0) and session return in ADR units for ES or RTY."""
    ns = B['ns'].to_numpy(np.int64)
    td = pd.to_datetime(B['trade_date']).to_numpy()
    clk = B['clock'].to_numpy(int)
    op = B['open'].to_numpy(float)
    hi = B['high'].to_numpy(float)
    lo = B['low'].to_numpy(float)
    cl = B['close'].to_numpy(float)

    adr_s = _adr20_by_session(B)
    adr_map = {pd.Timestamp(k).to_datetime64(): float(v) for k, v in adr_s.items() if np.isfinite(v)}
    sess_bounds = _session_bounds(td)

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
            o18=float(op[a]),
        )

    n_ev = len(E)
    e_ns = E['ns'].to_numpy(np.int64)
    e_td = pd.to_datetime(E['trade_date']).to_numpy()
    e_side = E['side'].to_numpy(float)
    e_cell = E['cell'].astype(str).to_numpy()

    confirm = np.full(n_ev, np.nan)
    sess_ret_adr = np.full(n_ev, np.nan)

    pos = np.searchsorted(ns, e_ns, side='right') - 1
    for n in range(n_ev):
        d = e_td[n]
        if min_date is not None and pd.Timestamp(d) < min_date:
            continue
        k = int(pos[n])
        if k < 0 or td[k] != d:
            continue
        ed = edges.get(d)
        if ed is None:
            continue
        px = float(cl[k])
        eh = ed['ibH'] if e_cell[n] == 'IB_BO' else ed['onH']
        el = ed['ibL'] if e_cell[n] == 'IB_BO' else ed['onL']
        if np.isfinite(eh) and np.isfinite(el):
            confirm[n] = 1.0 if ((px > eh) if e_side[n] > 0 else (px < el)) else 0.0
        a_val = adr_map.get(d, np.nan)
        if np.isfinite(a_val) and a_val > 0:
            sess_ret_adr[n] = (px - ed['o18']) / a_val

    return confirm, sess_ret_adr


def compute_macro_returns(B, E, prefix):
    """Compute 30-minute and session returns in ADR20 units for ZN or 6E at E.ns (causal, same contract)."""
    ns = B.index.tz_convert('UTC').as_unit('ns').asi8
    td = pd.to_datetime(B['trade_date']).to_numpy()
    op = B['open'].to_numpy(float)
    cl = B['close'].to_numpy(float)
    ct = B['contract'].astype(str).to_numpy()

    adr_s = _adr20_by_session(B)
    adr_map = {pd.Timestamp(k).to_datetime64(): float(v) for k, v in adr_s.items() if np.isfinite(v)}
    sess_bounds = _session_bounds(td)

    n_ev = len(E)
    e_ns = E['ns'].to_numpy(np.int64)
    e_td = pd.to_datetime(E['trade_date']).to_numpy()
    ret_30m = np.full(n_ev, np.nan)
    ret_sess = np.full(n_ev, np.nan)

    pos_now = np.searchsorted(ns, e_ns, side='right') - 1
    pos_30 = np.searchsorted(ns, e_ns - 30 * MIN, side='right') - 1

    for n in range(n_ev):
        d = e_td[n]
        k = int(pos_now[n])
        if k < 0 or td[k] != d:
            continue
        a_val = adr_map.get(d, np.nan)
        if not (np.isfinite(a_val) and a_val > 0):
            continue
        a, _ = sess_bounds[d]
        if ct[k] == ct[a]:
            ret_sess[n] = (float(cl[k]) - float(op[a])) / a_val
        k30 = int(pos_30[n])
        if k30 >= 0 and td[k30] == d and ct[k30] == ct[k] and (e_ns[n] - 30 * MIN - ns[k30]) <= 5 * MIN:
            ret_30m[n] = (float(cl[k]) - float(cl[k30])) / a_val

    return {f'{prefix}_ret_30m': ret_30m, f'{prefix}_ret_sess': ret_sess}


def _third_friday(y, m):
    d = pd.Timestamp(y, m, 1)
    return d + pd.Timedelta(days=(4 - d.dayofweek) % 7 + 14)


def _vx_expiry(code):
    m, y = VX_MONTHS[code[2]], 2000 + int(code[3:5])
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return (_third_friday(ny, nm) - pd.Timedelta(days=30)).normalize()


def compute_vx_tags(E, min_ns=None, cutoff_ns=CUTOFF_NS):
    """VX front minus second month and its 30-minute change at the break bar E.ns."""
    frames = []
    for p in sorted(glob.glob(os.path.join(SM_DIR, 'bars_1m', 'VX*_FUT_CFE.parquet'))):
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
    exp = pd.Series({c: _vx_expiry(c) for c in vx['c'].unique()})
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

    fms = f1 - f2
    vx_ns = wide.index.tz_convert('UTC').as_unit('ns').asi8
    e_ns = E['ns'].to_numpy(np.int64)
    pos = np.searchsorted(vx_ns, e_ns, side='right') - 1
    pos_30 = np.searchsorted(vx_ns, e_ns - 30 * MIN, side='right') - 1

    vx_fms = np.full(len(E), np.nan)
    vx_fms_chg_30m = np.full(len(E), np.nan)
    for n in range(len(E)):
        k = int(pos[n])
        if k < 0 or (e_ns[n] - vx_ns[k]) > 30 * MIN or not np.isfinite(fms[k]):
            continue
        vx_fms[n] = float(fms[k])
        k30 = int(pos_30[n])
        if k30 >= 0 and (e_ns[n] - 30 * MIN - vx_ns[k30]) <= 30 * MIN and np.isfinite(fms[k30]):
            if fn[k] == fn[k30] and sn[k] == sn[k30] and fn[k] != '':
                vx_fms_chg_30m[n] = float(fms[k] - fms[k30])

    return dict(vx_front_minus_second=vx_fms, vx_fms_chg_30m=vx_fms_chg_30m)


def compute_daily_vol_tags(trade_dates, gex_df, vxn_df, vix_df, cutoff_date=CUTOFF_DATE):
    """Causal daily tags: latest value with date < trade_date."""
    td_np = pd.to_datetime(trade_dates).to_numpy()

    def _prior(df, dcol, vcol):
        if df is None or not len(df):
            return np.full(len(td_np), np.nan)
        s = df[[dcol, vcol]].dropna().copy()
        s[dcol] = pd.to_datetime(s[dcol])
        if cutoff_date is not None:
            s = s[s[dcol] <= cutoff_date]
        s = s.sort_values(dcol).drop_duplicates(dcol, keep='last')
        idx_d = s[dcol].to_numpy()
        vals = s[vcol].to_numpy(float)
        pos = np.searchsorted(idx_d, td_np, side='left') - 1
        return np.where(pos >= 0, vals[np.clip(pos, 0, None)], np.nan)

    gex = _prior(gex_df, 'date', 'gex')

    vxn_s = vxn_df[['trade_date', 'close']].dropna().copy()
    vxn_s['trade_date'] = pd.to_datetime(vxn_s['trade_date'])
    if cutoff_date is not None:
        vxn_s = vxn_s[vxn_s['trade_date'] <= cutoff_date]
    vxn_s = vxn_s.set_index('trade_date')['close'].astype(float)

    vix_s = vix_df[['trade_date', 'close']].dropna().copy()
    vix_s['trade_date'] = pd.to_datetime(vix_s['trade_date'])
    if cutoff_date is not None:
        vix_s = vix_s[vix_s['trade_date'] <= cutoff_date]
    vix_s = vix_s.set_index('trade_date')['close'].astype(float)

    ratio_df = pd.DataFrame({'vxn': vxn_s, 'vix': vix_s}).dropna()
    ratio_df['ratio'] = ratio_df['vxn'] / ratio_df['vix']
    ratio_df = ratio_df.reset_index()
    vxn_vix_ratio = _prior(ratio_df, 'trade_date', 'ratio')
    return dict(gex=gex, vxn_vix_ratio=vxn_vix_ratio)


def compute_calendar_tags(trade_dates, roll_df, cutoff_date=CUTOFF_DATE):
    """Deterministic calendar tags: opex_day, quad_witch, month_end, quarter_end, nq_roll_week."""
    import exchange_calendars as xc
    cal = xc.get_calendar('XNYS')
    td = pd.DatetimeIndex(pd.to_datetime(trade_dates))
    S = cal.sessions_in_range(td.min() - pd.Timedelta(days=10), td.max() + pd.Timedelta(days=40))
    S = pd.DatetimeIndex(S).tz_localize(None) if S.tz is not None else pd.DatetimeIndex(S)
    ym = S.to_period('M')
    last_of_m = set(S[pd.Series(S, index=S).groupby(ym).transform('max').to_numpy() == S.to_numpy()])

    tf = pd.DatetimeIndex([_third_friday(d.year, d.month) for d in td])
    opex_day = (td == tf).astype(bool)
    quad_witch = ((td == tf) & td.month.isin([3, 6, 9, 12])).astype(bool)
    month_end = td.isin(last_of_m).astype(bool)
    quarter_end = (month_end & td.month.isin([3, 6, 9, 12])).astype(bool)

    r = roll_df.copy()
    r['trade_date'] = pd.to_datetime(r['trade_date'])
    if cutoff_date is not None:
        r = r[r['trade_date'] <= cutoff_date]
    roll_weeks = set(r.loc[r['roll'].astype(bool), 'trade_date'].dt.to_period('W-SUN'))
    nq_roll_week = td.to_period('W-SUN').isin(roll_weeks).astype(bool)

    return dict(
        opex_day=opex_day,
        quad_witch=quad_witch,
        month_end=month_end,
        quarter_end=quarter_end,
        nq_roll_week=nq_roll_week,
    )


def compute_plan_fixes(df, mae_before_mfe_pts):
    """Minutes left to 16:00 at entry, valid checkpoint MFE, R milestones, and MAE before MFE."""
    entry_et = pd.to_datetime(df['entry_ns'], unit='ns', utc=True).dt.tz_convert('America/New_York')
    entry_etmin = entry_et.dt.hour.to_numpy(int) * 60 + entry_et.dt.minute.to_numpy(int)
    min_to_close = (960 - entry_etmin).astype(int)

    out = {'min_to_close': min_to_close, 'mae_before_mfe_pts': mae_before_mfe_pts}
    for cp in CHECKPOINTS:
        valid = min_to_close >= cp
        out[f'mfe_{cp}_pts'] = np.where(valid, df[f'mfe_{cp}_pts'].to_numpy(float), np.nan)
        out[f'mfe_{cp}_adr'] = np.where(valid, df[f'mfe_{cp}_adr'].to_numpy(float), np.nan)

    risk = df['risk'].to_numpy(float)
    mfe_pts = df['mfe_pts'].to_numpy(float)
    code = df['code'].to_numpy(int)
    mfe_r = np.where(risk > 0, mfe_pts / risk, np.nan)
    out['mfe_r'] = mfe_r
    for lbl, r_val in R_LEVELS:
        reached = mfe_r >= r_val
        out[f'reached_{lbl}'] = reached
        out[f'ran_{lbl}_stopped'] = (code == -1) & reached
    return out


def bucket_stats(df, mask):
    sub = df[mask]
    n_trades = int(len(sub))
    n_days = int(sub['trade_date'].nunique()) if n_trades else 0
    if n_trades == 0:
        return dict(
            n_trades=0, n_days=0, mean_usd=None, share_target=None,
            share_ran_1r_stopped=None, share_ran_2r_stopped=None, median_mfe_adr=None,
        )
    return dict(
        n_trades=n_trades,
        n_days=n_days,
        mean_usd=round(float(sub['usd'].mean()), 2),
        share_target=round(float((sub['code'] == 1).mean()), 4),
        share_ran_1r_stopped=round(float(sub['ran_1r_stopped'].mean()), 4),
        share_ran_2r_stopped=round(float(sub['ran_2r_stopped'].mean()), 4),
        median_mfe_adr=round(float(sub['mfe_adr'].median()), 4),
    )


def summarize_tag_by_cell_side(df, col, kind='tercile', subset_mask=None):
    base = df if subset_mask is None else df[subset_mask]
    vals_all = base[col].to_numpy(float)
    cov_n = int(np.isfinite(vals_all).sum())
    res = dict(
        coverage_n=cov_n,
        coverage_total=int(len(base)),
        coverage_share=round(cov_n / max(len(base), 1), 4),
        by_cell_side={},
    )
    for cl in ('ON_BO', 'IB_BO'):
        for sd_val, sd_lbl in ((1, 'long'), (-1, 'short')):
            key = f'{cl}|{sd_lbl}'
            sub = base[(base['cell'] == cl) & (base['side'] == sd_val)]
            v = sub[col].to_numpy(float)
            fin = np.isfinite(v)
            if kind == 'yes_no':
                out = {
                    'yes': bucket_stats(sub, fin & (v == 1.0)),
                    'no': bucket_stats(sub, fin & (v == 0.0)),
                }
            else:
                if fin.sum() < 3:
                    out = {}
                else:
                    q33, q67 = np.nanpercentile(v[fin], [100.0 / 3.0, 200.0 / 3.0])
                    masks = [
                        ('T1_low', fin & (v <= q33)),
                        ('T2_mid', fin & (v > q33) & (v < q67)),
                        ('T3_high', fin & (v >= q67)),
                    ]
                    out = {}
                    for lbl, m in masks:
                        st = bucket_stats(sub, m)
                        if m.any():
                            st['range'] = [round(float(np.min(v[m])), 4), round(float(np.max(v[m])), 4)]
                        out[lbl] = st
            res['by_cell_side'][key] = out
    return res


def selftest():
    ok = []
    # 1. Synthetic NQ session: 2024-01-03 (prior session 2024-01-02 RTH)
    # Build 22 sessions so rvol30_clock has >=10 prior sessions.
    # Each session: 18:00..18:39 ET (40 bars) + 09:30..10:29 ET (60 bars).
    rows = []
    base_d = pd.Timestamp('2023-12-10')
    for s in range(25):
        td = base_d + pd.Timedelta(days=s)
        # 18:00..18:39 ET (clock 1081..1120)
        t_glx = (td - pd.Timedelta(days=1)).tz_localize('America/New_York').tz_convert('UTC').value + 18 * 3600 * 1_000_000_000
        for m in range(40):
            rows.append((td, t_glx + m * MIN, 1081 + m, 100.0, 102.0, 99.0, 101.0, 10.0, 'NQH24'))
        # 09:30..10:29 ET (clock 571..630)
        t_rth = td.tz_localize('America/New_York').tz_convert('UTC').value + 9 * 3600 * 1_000_000_000 + 1800 * 1_000_000_000
        for m in range(60):
            rows.append((td, t_rth + m * MIN, 571 + m, 100.0 + m * 0.1, 102.0 + m * 0.1, 99.0 + m * 0.1, 101.0 + m * 0.1, 20.0, 'NQH24'))

    B = pd.DataFrame(rows, columns=['trade_date', 'ns', 'clock', 'open', 'high', 'low', 'close', 'volume', 'contract'])
    # Break bar on last session at 09:40 ET (clock 581), entry bar at 09:41 ET (clock 582), exit at 09:50 ET
    last_td = base_d + pd.Timedelta(days=24)
    i_brk = int(B.index[(B['trade_date'] == last_td) & (B['clock'] == 581)][0])
    i0 = i_brk + 1
    i_exit = i0 + 9
    # Path: MAE=3 at i0+1, MFE=12 at i0+5, then stops at i_exit
    B.loc[i0 + 1, 'low'] = B.loc[i0, 'open'] - 3.0
    B.loc[i0 + 5, 'high'] = B.loc[i0, 'open'] + 12.0

    E = pd.DataFrame({
        'cell': ['ON_BO'],
        'trade_date': [last_td],
        'ns': [B.loc[i_brk, 'ns']],
        'entry_ns': [B.loc[i0, 'ns']],
        'side': [1],
        'entry': [B.loc[i0, 'open']],
        'code': [-1],
        'adr': [100.0],
        'risk': [5.0],
        'edge': ['H'],
        'mfe_pts': [12.0],
        'mfe_5_pts': [1.0], 'mfe_5_adr': [0.01],
        'mfe_15_pts': [12.0], 'mfe_15_adr': [0.12],
        'mfe_30_pts': [12.0], 'mfe_30_adr': [0.12],
        'mfe_60_pts': [12.0], 'mfe_60_adr': [0.12],
        'mfe_120_pts': [12.0], 'mfe_120_adr': [0.12],
    })

    clean = compute_nq_break_and_structure(B, E, np.array([i0]), np.array([i_exit]))

    # Mutate entry bar i0 and later bars -> all causal tags MUST be identical
    B_mut = B.copy()
    B_mut.loc[i0:, 'high'] = 9999.0
    B_mut.loc[i0:, 'low'] = 1.0
    B_mut.loc[i0:, 'close'] = 9999.0
    B_mut.loc[i0:, 'volume'] = 999999.0
    mut = compute_nq_break_and_structure(B_mut, E, np.array([i0]), np.array([i_exit]))

    causal_keys = ('bb_rng', 'bb_close_loc', 'touches', 'pre30_range_adr', 'rvol30_clock',
                   'd_pd_high', 'd_pd_low', 'd_pd_vah', 'd_pd_val', 'd_pd_poc',
                   'overnight_gap_adr', 'd_vwap_rth', 'nq_sess_ret_adr')
    inv_ok = all(np.isclose(clean[k][0], mut[k][0], equal_nan=True) for k in causal_keys)
    ok.append(('causal NQ break/structure/rvol30_clock invariant to entry/future bars', inv_ok))

    # Non-causal leak check: reading entry bar i0 instead of i_brk MUST fail
    E_leaky = E.copy()
    E_leaky['ns'] = B.loc[i0, 'ns']
    leaky = compute_nq_break_and_structure(B_mut, E_leaky, np.array([i0]), np.array([i_exit]))
    ok.append(('leaky tag built with entry bar detected as non-causal', not np.isclose(leaky['bb_rng'][0], clean['bb_rng'][0])))

    # rvol30_clock at 09:40 ET must use shorter window (10 bars 09:30..09:39) and never cross 09:30
    ok.append(('rvol30_clock shorter window after 09:30 flagged and finite', bool(clean['rvol30_shorter_window'][0]) and np.isfinite(clean['rvol30_clock'][0])))

    # MAE before MFE: 3.0 pts (occurred at i0+1 before MFE at i0+5)
    ok.append(('mae_before_mfe_pts exact on synthetic path', np.isclose(clean['mae_before_mfe_pts'][0], 3.0)))

    # Daily causal check: gex and vxn_vix_ratio ignore same-day and future
    gex_df = pd.DataFrame({'date': ['2024-01-02', '2024-01-03', '2024-01-04'], 'gex': [1.5e9, 9.9e9, 8.8e9]})
    vxn_df = pd.DataFrame({'trade_date': ['2024-01-02', '2024-01-03'], 'close': [20.0, 99.0]})
    vix_df = pd.DataFrame({'trade_date': ['2024-01-02', '2024-01-03'], 'close': [10.0, 10.0]})
    dv = compute_daily_vol_tags([pd.Timestamp('2024-01-03')], gex_df, vxn_df, vix_df)
    ok.append(('causal daily gex and vxn/vix ignore same-day/future', np.isclose(dv['gex'][0], 1.5e9) and np.isclose(dv['vxn_vix_ratio'][0], 2.0)))

    # Plan fixes: entry at 15:40 ET -> min_to_close = 20 -> mfe_30/60/120 NaN, mfe_5/15 finite
    t_1540 = pd.Timestamp('2024-01-03 15:40:00', tz='America/New_York').tz_convert('UTC').value
    E_late = E.copy()
    E_late['entry_ns'] = t_1540
    pf = compute_plan_fixes(E_late, np.array([3.0]))
    pf_ok = (
        pf['min_to_close'][0] == 20
        and np.isfinite(pf['mfe_15_pts'][0])
        and np.isnan(pf['mfe_30_pts'][0])
        and np.isnan(pf['mfe_60_pts'][0])
        and np.isnan(pf['mfe_120_pts'][0])
        and bool(pf['ran_2r_stopped'][0]) is True
        and bool(pf['ran_3r_stopped'][0]) is False
    )
    ok.append(('plan fixes min_to_close, checkpoint NaN masking, R milestones', pf_ok))

    # Calendar check: 2024-03-15 is quad witching, 2024-03-28 is month/quarter end (Good Friday 03-29 closed)
    roll_df = pd.DataFrame({'trade_date': ['2024-03-11'], 'roll': [True]})
    cal = compute_calendar_tags([pd.Timestamp('2024-03-15'), pd.Timestamp('2024-03-28')], roll_df)
    cal_ok = (
        bool(cal['opex_day'][0]) and bool(cal['quad_witch'][0]) and bool(cal['nq_roll_week'][0])
        and bool(cal['month_end'][1]) and bool(cal['quarter_end'][1]) and not bool(cal['nq_roll_week'][1])
    )
    ok.append(('calendar opex, quad_witch, month_end, quarter_end, nq_roll_week', cal_ok))

    for name, passed in ok:
        print('PASS' if passed else 'FAIL', name)
    sys.exit(0 if all(p for _, p in ok) else 1)


def run():
    assert os.path.exists(LOOK_PATH), f'missing look marker: {LOOK_PATH}'
    look_id = open(LOOK_PATH).read().strip()
    assert look_id, 'look.txt is empty'

    M = pd.read_parquet(MAP_PATH)
    assert len(M) == 4063, f'expected 4063 rows, got {len(M)}'
    assert M['trade_date'].min() >= pd.Timestamp('2016-10-07')
    assert M['trade_date'].max() <= CUTOFF_DATE

    # 1. NQ break-bar, structure, rvol30_clock, MAE-before-MFE
    B_nq = V.frame('NQ', 'calib')
    B_nq = B_nq[B_nq['ns'] <= CUTOFF_NS].reset_index(drop=True)
    nq_ns = B_nq['ns'].to_numpy(np.int64)
    i0_arr = np.searchsorted(nq_ns, M['entry_ns'].to_numpy(np.int64))
    i_exit_arr = np.searchsorted(nq_ns, M['exit_ns'].to_numpy(np.int64))
    assert np.all(nq_ns[i0_arr] == M['entry_ns'].to_numpy(np.int64))
    assert np.all(nq_ns[i_exit_arr] == M['exit_ns'].to_numpy(np.int64))
    nq_tags = compute_nq_break_and_structure(B_nq, M, i0_arr, i_exit_arr)
    del B_nq
    gc.collect()

    # 2. ES confirmation and NQ minus ES session return
    B_es = V.frame('ES', 'calib')
    B_es = B_es[B_es['ns'] <= CUTOFF_NS].reset_index(drop=True)
    es_confirm, es_sess_ret_adr = compute_other_index_tags(B_es, M)
    del B_es
    gc.collect()

    # 3. RTY confirmation (from 2017-06-08)
    B_rty = V.frame('RTY', 'calib')
    B_rty = B_rty[B_rty['ns'] <= CUTOFF_NS].reset_index(drop=True)
    rty_confirm, _ = compute_other_index_tags(B_rty, M, min_date=RTY_START)
    del B_rty
    gc.collect()

    # 4. ZN and 6E 30m and session returns
    B_zn = pd.read_parquet(os.path.join(SM_DIR, 'stitched_1m_ZN.parquet'),
                           columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'])
    B_zn = B_zn[pd.to_datetime(B_zn['trade_date']) <= CUTOFF_DATE]
    zn_tags = compute_macro_returns(B_zn, M, 'zn')
    del B_zn
    gc.collect()

    B_6e = pd.read_parquet(os.path.join(SM_DIR, 'stitched_1m_6E.parquet'),
                           columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'])
    B_6e = B_6e[pd.to_datetime(B_6e['trade_date']) <= CUTOFF_DATE]
    e6_tags = compute_macro_returns(B_6e, M, '6e')
    del B_6e
    gc.collect()

    # 5. VX term structure
    vx_tags = compute_vx_tags(M)
    gc.collect()

    # 6. Daily volatility (GEX, VXN/VIX) and Calendar
    gex_df = pd.read_csv(GEX_CSV, usecols=['date', 'gex'])
    vxn_df = pd.read_csv(os.path.join(IV_DIR, 'iv_daily_VXN.csv'), usecols=['trade_date', 'close'])
    vix_df = pd.read_csv(os.path.join(IV_DIR, 'iv_daily_VIX.csv'), usecols=['trade_date', 'close'])
    daily_vol = compute_daily_vol_tags(M['trade_date'], gex_df, vxn_df, vix_df)

    roll_df = pd.read_parquet(ROLL_NQ_PATH, columns=['trade_date', 'roll'])
    cal_tags = compute_calendar_tags(M['trade_date'], roll_df)

    # 7. Plan fixes
    plan_fixes = compute_plan_fixes(M, nq_tags.pop('mae_before_mfe_pts'))

    # Assemble map_factors.parquet
    MF = M.copy()
    MF['es_confirm'] = es_confirm
    MF['rty_confirm'] = rty_confirm
    MF['nq_minus_es_sess_adr'] = nq_tags.pop('nq_sess_ret_adr') - es_sess_ret_adr
    for d_dict in (zn_tags, e6_tags, nq_tags, vx_tags, daily_vol, cal_tags, plan_fixes):
        for k, v in d_dict.items():
            MF[k] = v

    MF.to_parquet(MAP_FACTORS_PATH, index=False)

    # Build summary_factors.json (split by cell and side, no p-values, no verdict words)
    tercile_tags = [
        'nq_minus_es_sess_adr', 'zn_ret_30m', 'zn_ret_sess', '6e_ret_30m', '6e_ret_sess',
        'bb_rng', 'bb_close_loc', 'touches', 'pre30_range_adr',
        'd_pd_high', 'd_pd_low', 'd_pd_vah', 'd_pd_val', 'd_pd_poc',
        'overnight_gap_adr', 'd_vwap_rth',
        'vx_front_minus_second', 'vx_fms_chg_30m', 'gex', 'vxn_vix_ratio',
        'min_to_close', 'rvol30_clock', 'mae_before_mfe_pts',
    ]
    yes_no_tags = ['es_confirm', 'rty_confirm', 'opex_day', 'quad_witch', 'month_end', 'quarter_end', 'nq_roll_week']

    tags_summary = {}
    for col in tercile_tags:
        tags_summary[col] = summarize_tag_by_cell_side(MF, col, kind='tercile')
    for col in yes_no_tags:
        tags_summary[col] = summarize_tag_by_cell_side(MF, col, kind='yes_no')
    # VIX1D/VIX only for trades from 2022-05-13
    vix1d_sub = pd.to_datetime(MF['trade_date']) >= VIX1D_START
    tags_summary['vix1d_ratio'] = summarize_tag_by_cell_side(MF, 'vix1d_ratio', kind='tercile', subset_mask=vix1d_sub)

    # Plan fixes summary: R milestones, checkpoint valid counts, rvol30_clock shorter window
    r_summary = {'overall': {}, 'by_cell_side': {}}
    for lbl, _ in R_LEVELS:
        r_summary['overall'][lbl] = dict(
            share_reached=round(float(MF[f'reached_{lbl}'].mean()), 4),
            share_ran_stopped=round(float(MF[f'ran_{lbl}_stopped'].mean()), 4),
        )
    for cl in ('ON_BO', 'IB_BO'):
        for sd_val, sd_lbl in ((1, 'long'), (-1, 'short')):
            sub = MF[(MF['cell'] == cl) & (MF['side'] == sd_val)]
            r_summary['by_cell_side'][f'{cl}|{sd_lbl}'] = {
                lbl: dict(
                    share_reached=round(float(sub[f'reached_{lbl}'].mean()), 4),
                    share_ran_stopped=round(float(sub[f'ran_{lbl}_stopped'].mean()), 4),
                )
                for lbl, _ in R_LEVELS
            }

    cp_valid = {str(cp): int(np.isfinite(MF[f'mfe_{cp}_pts']).sum()) for cp in CHECKPOINTS}
    shorter_cnt = int(MF['rvol30_shorter_window'].sum())

    summary = dict(
        look=look_id,
        trade_count=int(len(MF)),
        day_count=int(MF['trade_date'].nunique()),
        structure_profile_function='scripts/msm/audit_value_area.py:compute_profile (hr-021/hr-022)',
        rvol30_clock_shorter_window_count=shorter_cnt,
        checkpoint_valid_counts=cp_valid,
        r_milestones=r_summary,
        tags=tags_summary,
    )
    with open(SUMMARY_FACTORS_PATH, 'w') as fh:
        json.dump(summary, fh, indent=2)

    print(f'look={look_id} | rows={len(MF)} | rvol30_shorter_window={shorter_cnt} | cp_valid={cp_valid}')
    for col in tercile_tags + yes_no_tags + ['vix1d_ratio']:
        t = tags_summary[col]
        print(f"  {col:24s} cov={t['coverage_n']}/{t['coverage_total']} ({t['coverage_share']:.3f})")


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'selftest':
        selftest()
    elif stage == 'run':
        run()
    else:
        print('Usage: trade_path_map_factors.py <selftest|run>')
        sys.exit(2)
