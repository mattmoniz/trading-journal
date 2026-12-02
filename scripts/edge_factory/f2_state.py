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


def load_clean_stitched(root):
    """Load stitched 1-min bars for root, masking thin_front sessions from roll_<root>.parquet (B7)."""
    st = FB.load_stitched(root)
    roll_p = os.path.join(FB.SM, f'roll_{root}.parquet')
    if os.path.exists(roll_p):
        cal = pd.read_parquet(roll_p, columns=['trade_date', 'thin_front'])
        good_tds = set(cal.loc[~cal['thin_front'], 'trade_date'])
        st = st[st['trade_date'].isin(good_tds)].copy()
    return st


def _root_ret_frame(st, prefix, offs=None, tol_min=120):
    """Compute causal roll-adjusted 4h and 1d returns in ADR20 units by timestamp lookup (B7).

    Uses causal backward merge_asof at (ts - 4h_traded) and (ts - 1d_session) with tol=120m
    instead of shift(HTF.D1) bar counts so sparse-tick roots (DX, early RTY, 6E) measure
    true elapsed 4h / 1d moves while skipping daily halts and weekends.
    """
    st_s = st[~st.index.duplicated(keep='last')].sort_index()
    if offs is None:
        offs = HTF.roll_offsets(st_s) if os.path.exists(os.path.join(FB.SM, 'bars_1m')) else {}
    c, _, _ = HTF.adjusted(st_s, offs)
    a = st_s.adr20.to_numpy(float)

    ts_utc = pd.DatetimeIndex(st_s.index).tz_convert('UTC')
    et = ts_utc.tz_convert(ET)
    tds = pd.DatetimeIndex(st_s['trade_date']).normalize()
    uniq_tds = np.sort(tds.unique())
    prev_map = {uniq_tds[i]: (uniq_tds[i - 1] if i > 0 else uniq_tds[0] - pd.Timedelta(days=1)) for i in range(len(uniq_tds))}
    prev_tds = pd.DatetimeIndex([prev_map[d] for d in tds])
    td_gap = tds - prev_tds  # 1d Tue-Fri, 3d Mon, 4d post-holiday Tue

    msess = ((et.tz_localize(None) + pd.Timedelta(hours=6)) - tds).total_seconds() / 60.0
    # When msess < 240 (18:00..21:59 ET), 4h traded crosses the 17:00-18:00 halt + any weekend gap
    extra_4h = np.where(msess < 240.0, pd.Timedelta(hours=1) + (td_gap - pd.Timedelta(days=1)), pd.Timedelta(0))
    t_4h = (ts_utc - pd.Timedelta(hours=4) - pd.to_timedelta(extra_4h)).as_unit('us')
    t_1d = (ts_utc - td_gap).as_unit('us')

    ref = pd.DataFrame({
        'ts_ref': ts_utc.as_unit('us'),
        'adj_c_ref': c,
    }).sort_values('ts_ref')

    def _lookup(target_ts):
        left = pd.DataFrame({'target': target_ts, '_ord': np.arange(len(target_ts))}).sort_values('target')
        m = pd.merge_asof(
            left, ref,
            left_on='target', right_on='ts_ref',
            direction='backward',
            tolerance=pd.Timedelta(minutes=tol_min),
        ).sort_values('_ord')
        return m['adj_c_ref'].to_numpy(float)

    c_4h = _lookup(t_4h)
    c_1d = _lookup(t_1d)

    out = pd.DataFrame(index=st_s.index)
    out[f'{prefix}_ret_4h'] = (c - c_4h) / (a + EPS)
    out[f'{prefix}_ret_1d'] = (c - c_1d) / (a + EPS)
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


def _asof_join_grid(feat_df, grid, open_tol_min=4320, block_tol_min=120):
    """Join feat_df onto grid['cutoff_bar_ts'] using 4320m tol for OPEN_0925/OPEN_1755 and 120m for BLOCK_240M (B8)."""
    f = feat_df[~feat_df.index.duplicated(keep='last')].sort_index()
    cutoff_ts = grid['cutoff_bar_ts']
    left = pd.DataFrame({
        'cutoff': pd.DatetimeIndex(cutoff_ts),
        '_ord': np.arange(len(cutoff_ts)),
        '_is_block': (grid['kind'].to_numpy() == 'BLOCK_240M'),
    }).sort_values('cutoff')
    right = f.rename_axis('fts').reset_index()
    right['fts'] = pd.to_datetime(right['fts'], utc=True).dt.as_unit('us')
    left['cutoff'] = pd.to_datetime(left['cutoff'], utc=True).dt.as_unit('us')
    m = pd.merge_asof(
        left, right,
        left_on='cutoff', right_on='fts',
        direction='backward',
        tolerance=pd.Timedelta(minutes=open_tol_min),
    ).sort_values('_ord')
    too_old = m['_is_block'] & ((m['cutoff'] - m['fts']) > pd.Timedelta(minutes=block_tol_min))
    feat_cols = [c for c in f.columns]
    if too_old.any():
        m.loc[too_old, feat_cols] = np.nan
    return m[feat_cols].reset_index(drop=True)


def build_f2_state(
    start_date='2016-10-01',
    end_date='2026-11-30',
    st_nq=None,
    st_es=None,
    st_zn=None,
    rty_bars=None,
    dx_bars=None,
    e6_bars=None,
    fx_mode=None,
    include_vx=True,
    include_cot=True,
):
    """Build causal F2 cross-market state table for RTH and GLX (no target outcomes touched).

    Parameters:
      rty_bars, dx_bars, e6_bars: optional stitched 1-min DataFrames (same schema as
        stitched_1m_NQ: ts_utc index, close/high/low, trade_date, contract). None until supplied.
      fx_mode: 'DX' (default when dx_bars supplied) or '6E' (pre-freeze reserve substitute).
    """
    if st_nq is None:
        st_nq = load_clean_stitched('NQ')
    if st_es is None:
        st_es = load_clean_stitched('ES')
    if st_zn is None:
        st_zn = load_clean_stitched('ZN')

    offs_nq = HTF.roll_offsets(st_nq) if os.path.exists(os.path.join(FB.SM, 'bars_1m')) else {}
    grid = _build_decision_grid(st_nq)
    td_str = grid['trade_date'].dt.strftime('%Y-%m-%d')
    grid = grid[(td_str >= start_date) & (td_str <= end_date)].reset_index(drop=True)

    # 1. NQ HTF state at cutoff_bar_ts (tol=4320m for OPEN_0925/OPEN_1755, 120m for BLOCK_240M)
    htf_nq = HTF.compute(st_nq, offs_nq)[[
        'htf_ret_4h', 'htf_ret_1d', 'htf_ret_5d', 'htf_ret_20d',
        'htf_z_vwap20d', 'htf_hh_hl', 'htf_lh_ll', 'htf_range_5d_20d',
        'htf_range_4h_rel', 'roll_vwap240_z', 'roll_delta_240',
    ]].astype('float32')
    htf_nq['adr20'] = st_nq['adr20'].astype('float32')
    nq_joined = _asof_join_grid(htf_nq, grid)

    # 2. ES & ZN cross-market returns (time-based + 4320m OPEN tol)
    es_ret = _root_ret_frame(st_es, 'es').astype('float32')
    es_joined = _asof_join_grid(es_ret, grid)
    zn_ret = _root_ret_frame(st_zn, 'zn').astype('float32')
    zn_joined = _asof_join_grid(zn_ret, grid)

    # 3. RTY, DX & reserve 6E optional slots (uses roll_offsets & time-based 4h/1d returns)
    if rty_bars is not None:
        if 'adr20' not in rty_bars.columns:
            rty_bars = rty_bars.join(FB.adr20_by_session(rty_bars), on='trade_date')
        rty_ret = _root_ret_frame(rty_bars, 'rty', offs=None).astype('float32')
        rty_joined = _asof_join_grid(rty_ret, grid)
    else:
        rty_joined = pd.DataFrame({
            'rty_ret_4h': np.full(len(grid), np.nan, dtype='float32'),
            'rty_ret_1d': np.full(len(grid), np.nan, dtype='float32'),
        })

    if dx_bars is not None:
        if 'adr20' not in dx_bars.columns:
            dx_bars = dx_bars.join(FB.adr20_by_session(dx_bars), on='trade_date')
        dx_ret = _root_ret_frame(dx_bars, 'dx', offs=None).astype('float32')
        dx_joined = _asof_join_grid(dx_ret, grid)
    else:
        dx_joined = pd.DataFrame({
            'dx_ret_4h': np.full(len(grid), np.nan, dtype='float32'),
            'dx_ret_1d': np.full(len(grid), np.nan, dtype='float32'),
        })

    if e6_bars is not None:
        if 'adr20' not in e6_bars.columns:
            e6_bars = e6_bars.join(FB.adr20_by_session(e6_bars), on='trade_date')
        e6_ret = _root_ret_frame(e6_bars, 'e6', offs=None).astype('float32')
        e6_joined = _asof_join_grid(e6_ret, grid)
    else:
        e6_joined = pd.DataFrame({
            'e6_ret_4h': np.full(len(grid), np.nan, dtype='float32'),
            'e6_ret_1d': np.full(len(grid), np.nan, dtype='float32'),
        })

    # 4. VX 1-min term structure + VIX daily + slow_extra + COT
    out = pd.concat([grid, nq_joined, es_joined, zn_joined, rty_joined, dx_joined, e6_joined], axis=1)
    out['es_minus_nq_4h'] = out['es_ret_4h'] - out['htf_ret_4h']
    out['es_minus_nq_1d'] = out['es_ret_1d'] - out['htf_ret_1d']
    out['rty_minus_nq_1d'] = out['rty_ret_1d'] - out['htf_ret_1d']

    if include_vx and os.path.exists(os.path.join(FB.SM, 'bars_1m')):
        vx_df = FB.vx_term_structure()[['vx_front', 'vx_second', 'vx_spread', 'vx_slope']].astype('float32')
        vx_joined = _asof_join_grid(vx_df, grid)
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
    out['sig_rty_rel'] = np.sign(out['rty_minus_nq_1d'].fillna(0.0)).astype('int8')
    out['sig_dx'] = np.sign(-out['dx_ret_1d'].fillna(0.0)).astype('int8')
    out['sig_e6'] = np.sign(out['e6_ret_1d'].fillna(0.0)).astype('int8')

    if fx_mode is None:
        fx_mode = '6E' if (dx_bars is None and e6_bars is not None) else 'DX'
    out['sig_fx'] = out['sig_e6'] if fx_mode == '6E' else out['sig_dx']

    vote_cols = ['sig_htf_trend', 'sig_es_nq_rel', 'sig_zn_riskon', 'sig_vx_contango', 'sig_rebal_lean']
    vote_sum = out[vote_cols].sum(axis=1)
    out['f2_bias'] = np.where(vote_sum >= 2, 'BULL', np.where(vote_sum <= -2, 'BEAR', 'NEUTRAL'))

    # Arm 12: F2_COMPOSITE_X (7 votes when both RTY and DX/6E active; BULL if >= 2, BEAR if <= -2)
    vote_cols_x = list(vote_cols)
    if rty_bars is not None:
        vote_cols_x.append('sig_rty_rel')
    if (dx_bars is not None) or (e6_bars is not None):
        vote_cols_x.append('sig_fx')
    vote_sum_x = out[vote_cols_x].sum(axis=1)
    out['f2_bias_x'] = np.where(vote_sum_x >= 2, 'BULL', np.where(vote_sum_x <= -2, 'BEAR', 'NEUTRAL'))

    out['rty_supplied'] = bool(rty_bars is not None)
    out['dx_supplied'] = bool(dx_bars is not None)
    out['e6_supplied'] = bool(e6_bars is not None)
    out['fx_mode'] = fx_mode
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
    glx_mask = (etmin >= 1080) | (etmin < 570)  # strictly 18:00..09:29 ET overnight Globex (B6)
    td_str = pd.DatetimeIndex(st_nq.trade_date).strftime('%Y-%m-%d').to_numpy()
    adr = st_nq.adr20.to_numpy(float)

    # Pre-index session bar ranges
    sess_slices = {}
    for d_s, idx_arr in pd.Series(np.arange(len(st_nq))).groupby(td_str):
        arr = idx_arr.to_numpy(int)
        r_idx = arr[rth_mask[arr]]
        g_idx = arr[glx_mask[arr]]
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


def compute_f2t_session_series(
    f2_df,
    f2_targets,
    kind,
    bias_col='f2_bias_x',
    centre_window=250,
    min_periods=60,
):
    """Causal centered session score & naive persistence benchmark for F2T_RTH / F2T_GLX (B6, A3).

    Returns DataFrame indexed by YYYY-MM-DD session string with:
      bias_sign, asym, mu_asym_250, y_t, naive_sign, y_naive, diff_vs_naive,
      cond_hit, naive_hit, up_flag
    """
    m_k = (f2_df['kind'] == kind).to_numpy()
    sub = f2_df.loc[m_k].copy()
    tgt = f2_targets.loc[m_k].copy()
    sub['asym'] = tgt['fade_runover_asym'].to_numpy(float)
    sub['target_end_ts'] = tgt['target_end_ts'].to_numpy()
    sub['d_str'] = pd.to_datetime(sub['trade_date']).dt.strftime('%Y-%m-%d')
    sub = sub.sort_values('d_str').drop_duplicates(subset=['d_str'], keep='last').reset_index(drop=True)

    n = len(sub)
    bcol = bias_col if bias_col in sub.columns else 'f2_bias'
    biases = sub[bcol].fillna('NEUTRAL').astype(str).to_numpy()
    bias_sign = np.where(biases == 'BULL', 1.0, np.where(biases == 'BEAR', -1.0, 0.0))
    asym = sub['asym'].to_numpy(float)

    dec_ns = pd.to_datetime(sub['decision_ts'], utc=True).dt.as_unit('ns').astype('int64').to_numpy()
    end_ts = pd.to_datetime(sub['target_end_ts'], utc=True)
    end_ns = np.where(end_ts.notna(), end_ts.dt.as_unit('ns').astype('int64').to_numpy(), np.iinfo(np.int64).max)

    mu_asym = np.full(n, np.nan)
    naive_sign = np.zeros(n, dtype=float)
    y_t = np.zeros(n, dtype=float)
    y_naive = np.zeros(n, dtype=float)

    for i in range(n):
        # Strictly prior resolved targets whose window ended <= decision_ts[i].
        # J181 fix 1: centre over NON-ZERO asym sessions only, the same population y_t scores
        # (asym == 0 days score 0), else p0 * (p+ - p-) of the bull drift stays uncentred.
        resolved_idx = [
            j for j in range(max(0, i - centre_window), i)
            if np.isfinite(asym[j]) and asym[j] != 0.0 and end_ns[j] <= dec_ns[i]
        ]
        if len(resolved_idx) >= min_periods:
            mu_val = float(np.mean(asym[resolved_idx]))
            mu_asym[i] = mu_val
        # Naive persistence: yesterday's resolved asymmetry sign persists
        if i > 0 and np.isfinite(asym[i - 1]) and end_ns[i - 1] <= dec_ns[i]:
            naive_sign[i] = float(np.sign(asym[i - 1]))
        if np.isfinite(asym[i]) and asym[i] != 0.0 and np.isfinite(mu_asym[i]):
            if bias_sign[i] != 0.0:
                y_t[i] = bias_sign[i] * (asym[i] - mu_asym[i])
            if naive_sign[i] != 0.0:
                y_naive[i] = naive_sign[i] * (asym[i] - mu_asym[i])

    valid_dir = (bias_sign != 0.0) & np.isfinite(asym) & (asym != 0.0)
    valid_naive = (naive_sign != 0.0) & np.isfinite(asym) & (asym != 0.0)
    valid_asym = np.isfinite(asym) & (asym != 0.0)

    return pd.DataFrame({
        'date': sub['d_str'],
        'bias_sign': bias_sign,
        'asym': asym,
        'mu_asym_250': mu_asym,
        'y_t': y_t,
        'naive_sign': naive_sign,
        'y_naive': y_naive,
        'diff_vs_naive': y_t - y_naive,
        'valid_dir': valid_dir,
        'cond_hit': np.where(valid_dir, (bias_sign == np.sign(asym)).astype(float), np.nan),
        'valid_naive': valid_naive,
        'naive_hit': np.where(valid_naive, (naive_sign == np.sign(asym)).astype(float), np.nan),
        'valid_asym': valid_asym,
        'up_flag': np.where(valid_asym, (asym > 0.0).astype(float), np.nan),
    }).set_index('date')
