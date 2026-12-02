"""F2 Cross-Market Causal State & Target Builder (DESIGN sections 8, 9 C).

Reuses scripts/stat_model/features_bars.py, features_htf.py, features_v3_fix.py,
htf_direction.py, and events.py (hr-022).

Strictly causal (cv-118):
  - Decision points: RTH pre-open (09:25 ET), GLX pre-open (17:55 ET prior calendar day),
    and 240-minute traded blocks (htf_direction.block_ends), tagged separately as sess='RTH' / 'GLX'.
  - Every minute-bar feature at decision_ts uses only bars with bar_ts <= decision_ts - 60s
    (meaning that 1-min bar closed at or before decision_ts).
  - Daily series (VIX family, rebal_gap_20d, vrp_20d) use strictly prior session closes.
  - COT uses features_v3_fix.f_cot_v3 (available_from_et <= decision_ts).
  - Explicit RTY / DX input slots (None until supplied -> NaN columns).
  - Target builder (directional expansion / fade run-over asymmetry) is separated from
    build_f2_state() and NEVER invoked in --dry mode.
"""
import os
import sys
import zoneinfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SM_DIR = os.path.join(ROOT, 'scripts', 'stat_model')
for _p in (SM_DIR, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import features_bars as FB  # noqa: E402
import features_htf as HTF  # noqa: E402
import features_v3_fix as FX  # noqa: E402
import htf_direction as HTFD  # noqa: E402

ET = zoneinfo.ZoneInfo('America/New_York')
EPS = 1e-9


def _build_decision_grid(st_nq):
    """Build sorted causal decision grid: 09:25 ET (RTH), 17:55 ET (GLX), and 240m blocks."""
    et = st_nq.index.tz_convert(ET)
    etmin = et.hour * 60 + et.minute
    rth_mask = (etmin >= 570) & (etmin < 960)

    # All sessions with valid adr20
    valid_tds = sorted(st_nq.loc[st_nq.adr20.notna(), 'trade_date'].unique())
    rth_tds = set(st_nq.loc[rth_mask & st_nq.adr20.notna(), 'trade_date'].unique())
    glx_tds = set(st_nq.loc[(~rth_mask) & st_nq.adr20.notna(), 'trade_date'].unique())

    rows = []
    # 1. 09:25 ET RTH open decision & 17:55 ET (prev day) GLX open decision
    for td in valid_tds:
        ts_td = pd.Timestamp(td)
        d_str = ts_td.strftime('%Y-%m-%d')
        if td in rth_tds:
            dec_rth = pd.Timestamp(f'{d_str} 09:25:00', tz=ET).tz_convert('UTC')
            rows.append({
                'decision_ts': dec_rth,
                'cutoff_bar_ts': dec_rth - pd.Timedelta(seconds=60),
                'trade_date': ts_td,
                'sess': 'RTH',
                'kind': 'OPEN_0925',
            })
        if td in glx_tds:
            prev_d_str = (ts_td - pd.Timedelta(days=1)).strftime('%Y-%m-%d')
            dec_glx = pd.Timestamp(f'{prev_d_str} 17:55:00', tz=ET).tz_convert('UTC')
            rows.append({
                'decision_ts': dec_glx,
                'cutoff_bar_ts': dec_glx - pd.Timedelta(seconds=60),
                'trade_date': ts_td,
                'sess': 'GLX',
                'kind': 'OPEN_1755',
            })

    # 2. 240-minute traded blocks (reusing htf_direction.block_ends)
    ends = HTFD.block_ends(st_nq)
    bar_ts_arr = st_nq.index
    td_arr = st_nq.trade_date.to_numpy()
    adr_arr = st_nq.adr20.to_numpy(float)
    etm_arr = etmin.to_numpy()
    for pos in ends:
        if not np.isfinite(adr_arr[pos]):
            continue
        bts = bar_ts_arr[pos]
        sess = 'RTH' if (570 <= etm_arr[pos] < 960) else 'GLX'
        rows.append({
            'decision_ts': bts + pd.Timedelta(seconds=60),
            'cutoff_bar_ts': bts,
            'trade_date': pd.Timestamp(td_arr[pos]),
            'sess': sess,
            'kind': 'BLOCK_240M',
        })

    grid = pd.DataFrame(rows)
    grid['decision_ts'] = pd.to_datetime(grid['decision_ts'], utc=True)
    grid['cutoff_bar_ts'] = pd.to_datetime(grid['cutoff_bar_ts'], utc=True)
    grid = grid.sort_values(['decision_ts', 'kind']).reset_index(drop=True)
    return grid


def _root_ret_frame(st, prefix, offs=None):
    """Compute causal roll-adjusted 4h and 1d returns in ADR20 units for an auxiliary root."""
    if offs is None:
        offs = HTF.roll_offsets(st) if 'bars_1m' in os.listdir(FB.SM) else {}
    c, _, _ = HTF.adjusted(st, offs)
    cs = pd.Series(c, index=st.index)
    a = st.adr20.to_numpy(float)
    out = pd.DataFrame(index=st.index)
    out[f'{prefix}_ret_4h'] = (c - cs.shift(HTF.H4).to_numpy()) / (a + EPS)
    out[f'{prefix}_ret_1d'] = (c - cs.shift(HTF.D1).to_numpy()) / (a + EPS)
    return out


def _asof_join_bars(feat_df, cutoff_ts, tol_min=30):
    """Strictly causal backward merge_asof on bar_ts <= cutoff_bar_ts (cv-118)."""
    f = feat_df[~feat_df.index.duplicated(keep='last')].sort_index()
    left = pd.DataFrame({'cutoff': pd.DatetimeIndex(cutoff_ts), '_ord': np.arange(len(cutoff_ts))}).sort_values('cutoff')
    right = f.rename_axis('fts').reset_index()
    right['fts'] = pd.to_datetime(right['fts'], utc=True).dt.as_unit('us')
    left['cutoff'] = pd.to_datetime(left['cutoff'], utc=True).dt.as_unit('us')
    m = pd.merge_asof(
        left, right,
        left_on='cutoff', right_on='fts',
        direction='backward',
        tolerance=pd.Timedelta(minutes=tol_min) if tol_min is not None else None,
    ).sort_values('_ord')
    return m.drop(columns=['cutoff', 'fts', '_ord']).reset_index(drop=True)


def build_f2_state(
    start_date='2016-10-01',
    end_date='2026-11-30',
    st_nq=None,
    st_es=None,
    st_zn=None,
    rty_bars=None,
    dx_bars=None,
    include_vx=True,
    include_cot=True,
):
    """Build causal F2 cross-market state table for RTH and GLX (no target outcomes touched).

    Parameters:
      rty_bars, dx_bars: optional stitched 1-min DataFrames (same schema as stitched_1m_NQ:
                         ts_utc index, close/high/low, trade_date, contract). None until supplied.
    """
    if st_nq is None:
        st_nq = FB.load_stitched('NQ')
    if st_es is None:
        st_es = FB.load_stitched('ES')
    if st_zn is None:
        st_zn = FB.load_stitched('ZN')

    offs_nq = HTF.roll_offsets(st_nq) if os.path.exists(os.path.join(FB.SM, 'bars_1m')) else {}
    grid = _build_decision_grid(st_nq)
    td_str = grid['trade_date'].dt.strftime('%Y-%m-%d')
    grid = grid[(td_str >= start_date) & (td_str <= end_date)].reset_index(drop=True)
    cutoff_ts = grid['cutoff_bar_ts']

    # 1. NQ HTF state at cutoff_bar_ts (tol=120m so 17:55 ET picks up 16:59 ET prior close!)
    htf_nq = HTF.compute(st_nq, offs_nq)[[
        'htf_ret_4h', 'htf_ret_1d', 'htf_ret_5d', 'htf_ret_20d',
        'htf_z_vwap20d', 'htf_hh_hl', 'htf_lh_ll', 'htf_range_5d_20d',
        'htf_range_4h_rel', 'roll_vwap240_z', 'roll_delta_240',
    ]].astype('float32')
    htf_nq['adr20'] = st_nq['adr20'].astype('float32')
    nq_joined = _asof_join_bars(htf_nq, cutoff_ts, tol_min=120)

    # 2. ES & ZN cross-market returns
    es_ret = _root_ret_frame(st_es, 'es').astype('float32')
    es_joined = _asof_join_bars(es_ret, cutoff_ts, tol_min=120)
    zn_ret = _root_ret_frame(st_zn, 'zn').astype('float32')
    zn_joined = _asof_join_bars(zn_ret, cutoff_ts, tol_min=120)

    # 3. RTY & DX optional slots (None until supplied -> NaN columns)
    if rty_bars is not None:
        if 'adr20' not in rty_bars.columns:
            rty_bars = rty_bars.join(FB.adr20_by_session(rty_bars), on='trade_date')
        rty_ret = _root_ret_frame(rty_bars, 'rty', offs={}).astype('float32')
        rty_joined = _asof_join_bars(rty_ret, cutoff_ts, tol_min=120)
    else:
        rty_joined = pd.DataFrame({
            'rty_ret_4h': np.full(len(grid), np.nan, dtype='float32'),
            'rty_ret_1d': np.full(len(grid), np.nan, dtype='float32'),
        })

    if dx_bars is not None:
        if 'adr20' not in dx_bars.columns:
            dx_bars = dx_bars.join(FB.adr20_by_session(dx_bars), on='trade_date')
        dx_ret = _root_ret_frame(dx_bars, 'dx', offs={}).astype('float32')
        dx_joined = _asof_join_bars(dx_ret, cutoff_ts, tol_min=120)
    else:
        dx_joined = pd.DataFrame({
            'dx_ret_4h': np.full(len(grid), np.nan, dtype='float32'),
            'dx_ret_1d': np.full(len(grid), np.nan, dtype='float32'),
        })

    # 4. VX 1-min term structure + VIX daily + slow_extra + COT
    out = pd.concat([grid, nq_joined, es_joined, zn_joined, rty_joined, dx_joined], axis=1)
    out['es_minus_nq_4h'] = out['es_ret_4h'] - out['htf_ret_4h']
    out['es_minus_nq_1d'] = out['es_ret_1d'] - out['htf_ret_1d']
    out['rty_minus_nq_1d'] = out['rty_ret_1d'] - out['htf_ret_1d']

    if include_vx and os.path.exists(os.path.join(FB.SM, 'bars_1m')):
        vx_df = FB.vx_term_structure()[['vx_front', 'vx_second', 'vx_spread', 'vx_slope']].astype('float32')
        vx_joined = _asof_join_bars(vx_df, cutoff_ts, tol_min=120)
        out = pd.concat([out, vx_joined], axis=1)
    else:
        for c in ('vx_front', 'vx_second', 'vx_spread', 'vx_slope'):
            out[c] = np.nan

    if os.path.exists(os.path.join(FB.ROOT, 'scratch', 'iv', 'iv_daily_VIX.csv')):
        vix_d = FB.f_vix_daily(out['trade_date']).astype('float32')
        out = out.join(vix_d, on='trade_date')
        out['vx_basis'] = out['vx_front'] - out['vix']
    else:
        for c in ('vix', 'vix_chg1', 'vix_chg5', 'vix_trend_down', 'vix_pct_252', 'vix9d_vix', 'vix_vxn', 'vvix', 'vx_basis'):
            out[c] = np.nan

    if os.path.exists(os.path.join(FB.SM, 'stitched_1m_ES.parquet')) and os.path.exists(os.path.join(FB.ROOT, 'scratch', 'iv', 'iv_daily_VXN.csv')):
        slow_d = HTFD.slow_extra('NQ').astype('float32')
        out = out.join(slow_d, on='trade_date')
    else:
        out['rebal_gap_20d'] = np.nan
        out['vrp_20d'] = np.nan

    if include_cot and os.path.exists(os.path.join(FB.SM, 'cot_tff_2016_2026.parquet')):
        cot_df = FX.f_cot_v3(out[['decision_ts', 'trade_date']]).astype('float32')
        out = pd.concat([out, cot_df], axis=1)

    # Causal discrete directional state dials (-1 / 0 / +1, zero threshold fitting)
    out['sig_htf_trend'] = np.sign(out['htf_ret_20d'].fillna(0.0)).astype('int8')
    out['sig_es_nq_rel'] = np.sign(out['es_minus_nq_4h'].fillna(0.0)).astype('int8')
    out['sig_zn_riskon'] = np.sign(-out['zn_ret_1d'].fillna(0.0)).astype('int8')
    out['sig_vx_contango'] = np.where(out['vx_slope'].notna(), np.where(out['vx_slope'] > 0, 1, -1), 0).astype('int8')
    out['sig_rebal_lean'] = np.sign(-out['rebal_gap_20d'].fillna(0.0)).astype('int8')
    out['sig_vrp'] = np.sign(out['vrp_20d'].fillna(0.0)).astype('int8')

    vote_cols = ['sig_htf_trend', 'sig_es_nq_rel', 'sig_zn_riskon', 'sig_vx_contango', 'sig_rebal_lean']
    vote_sum = out[vote_cols].sum(axis=1)
    out['f2_bias'] = np.where(vote_sum >= 2, 'BULL', np.where(vote_sum <= -2, 'BEAR', 'NEUTRAL'))
    out['rty_supplied'] = bool(rty_bars is not None)
    out['dx_supplied'] = bool(dx_bars is not None)
    return out


def compute_f2_targets(st_nq, f2_df, offs_nq=None, asym_thresh_adr=0.50):
    """Compute causal-horizon F2 targets: directional expansion / fade run-over asymmetry (section 9 C).

    ONLY called when --run --prereg <FROZEN> is invoked or in synthetic unit tests; NEVER in --dry.
    For OPEN_0925 -> upcoming RTH session [09:30..16:00 ET).
    For OPEN_1755 -> upcoming GLX session [18:00..09:30 ET).
    For BLOCK_240M -> next 240 traded 1-min bars.
    Drops any window crossing an unmeasured roll switch.
    """
    if offs_nq is None:
        offs_nq = HTF.roll_offsets(st_nq) if os.path.exists(os.path.join(FB.SM, 'bars_1m')) else {}
    adj_c, adj_h, adj_l = HTF.adjusted(st_nq, offs_nq)
    bad_sw = set(int(i) for i in HTFD.unmeasured_switches(st_nq, offs_nq))

    bar_ts = st_nq.index
    et = bar_ts.tz_convert(ET)
    etmin = et.hour * 60 + et.minute
    rth_mask = (etmin >= 570) & (etmin < 960)
    td_str = pd.DatetimeIndex(st_nq.trade_date).strftime('%Y-%m-%d').to_numpy()
    adr = st_nq.adr20.to_numpy(float)

    # Pre-index session bar ranges
    sess_slices = {}
    for d_s, idx_arr in pd.Series(np.arange(len(st_nq))).groupby(td_str):
        arr = idx_arr.to_numpy(int)
        r_idx = arr[rth_mask[arr]]
        g_idx = arr[~rth_mask[arr]]
        sess_slices[(d_s, 'RTH')] = (int(r_idx[0]), int(r_idx[-1]) + 1) if len(r_idx) else None
        sess_slices[(d_s, 'GLX')] = (int(g_idx[0]), int(g_idx[-1]) + 1) if len(g_idx) else None

    ts_ns = pd.DatetimeIndex(bar_ts).as_unit('ns').asi8
    n = len(f2_df)
    up_mfe = np.full(n, np.nan)
    dn_mfe = np.full(n, np.nan)
    exp_asym = np.full(n, np.nan)
    runover_asym = np.full(n, np.nan)
    t_end_ts = pd.Series(pd.NaT, index=f2_df.index, dtype='datetime64[ns, UTC]')

    cut_ns = pd.to_datetime(f2_df['cutoff_bar_ts'], utc=True).dt.as_unit('ns').astype('int64').to_numpy()
    tds = pd.to_datetime(f2_df['trade_date']).dt.strftime('%Y-%m-%d').to_numpy()
    kinds = f2_df['kind'].to_numpy()
    sesses = f2_df['sess'].to_numpy()

    for i in range(n):
        pos_c = int(np.searchsorted(ts_ns, cut_ns[i], side='right')) - 1
        if pos_c < 0 or not np.isfinite(adr[pos_c]) or adr[pos_c] <= 0:
            continue
        ref_px = adj_c[pos_c]
        a_val = adr[pos_c]

        if kinds[i] in ('OPEN_0925', 'OPEN_1755'):
            sl = sess_slices.get((tds[i], sesses[i]))
            if sl is None:
                continue
            lo_i, hi_i = sl
        else:
            lo_i = pos_c + 1
            hi_i = min(len(st_nq), pos_c + 1 + HTF.H4)
            if hi_i - lo_i < HTF.H4:
                continue

        if any(lo_i <= sw < hi_i for sw in bad_sw):
            continue
        hi_px = float(np.max(adj_h[lo_i:hi_i]))
        lo_px = float(np.min(adj_l[lo_i:hi_i]))
        u = (hi_px - ref_px) / a_val
        d = (ref_px - lo_px) / a_val
        up_mfe[i] = u
        dn_mfe[i] = d
        exp_asym[i] = u - d
        # Asymmetric tail / fade run-over indicator: +1 if upside ran over threshold while downside didn't, -1 opposite
        runover_asym[i] = float(u > asym_thresh_adr) - float(d > asym_thresh_adr)
        t_end_ts.iloc[i] = bar_ts[hi_i - 1] + pd.Timedelta(seconds=60)

    return pd.DataFrame({
        'up_mfe_adr': up_mfe,
        'dn_mfe_adr': dn_mfe,
        'exp_asym_adr': exp_asym,
        'fade_runover_asym': runover_asym,
        'target_end_ts': t_end_ts,
    }, index=f2_df.index)
