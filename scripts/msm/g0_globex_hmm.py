"""Model G Stage 2G G0 EXPLORE validation on raw Globex 1-minute bars (2023-03-07..2025-05-16 ONLY).
Logs ONE EXPLORE look FIRST via scripts/msm/log_look.mjs (tests=0, hr-057/hr-053).
Never reads 2025-05-17..2026-06-14 (sealed), never reads active_setups or any setup P&L.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/g0_globex_hmm.py
"""
import os
import sys
import json
import subprocess
import datetime
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = ROOT if os.path.exists(os.path.join(ROOT, '.env')) else '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes')) else MAIN_ROOT

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import store
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import features_2g as F2G
import hmm_filter as HF
import events as EV
import features2 as F2

ERA_TO = '2025-05-16'
SEED = 20261122
WF_START_MONTH = '2023-09'
EVAL_MAX_SEC = 52200.0  # 08:30 ET -> [t, t+3600) is strictly inside Globex (< 09:30 ET = 55800)
ROLLING_P67_DAYS = 60
NB_BOOT = 2000


def log_explore_look():
    """Log ONE EXPLORE look (tests=0) before computing any forward-horizon targets."""
    payload = {
        'family': 'msm_g0_globex_hmm_explore_20261122',
        'dataWindow': 'explore raw Globex bars 2023-03-07..2025-05-16 (NQ_minutes)',
        'kind': 'EXPLORE',
        'tests': 0,
        'label': 'J3 G0 raw-bar explore: FFD(A1.6)+GARCH+3-state HMM stability, segment occupancy, next-60m Globex range/sigma separation vs EWMA P67 baseline',
        'script': 'scripts/msm/g0_globex_hmm.py',
        'prereg': 'docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md',
        'ref': 'msm_g0_globex_hmm_explore_20261122',
    }
    log_script = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r = subprocess.run(['node', log_script, json.dumps(payload)], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    res = json.loads(r.stdout.strip().splitlines()[-1])
    if res.get('id') is None:
        # Look already logged under idempotent ref; fetch id read-only
        from ml_meta_labeling.db import get_connection
        c = get_connection()
        try:
            cur = c.cursor()
            cur.execute("SELECT id FROM research_looks WHERE ref = %s", (payload['ref'],))
            row = cur.fetchone()
            res['id'] = row[0] if row else None
        finally:
            c.close()
    return res['id']


def build_next60_globex_targets(mn, sessions_meta):
    """For each Globex minute (date, dec_sec <= 52200), compute next-60-min Globex realised range and sigma.
    Uses ONLY bars in [dec_sec, dec_sec + 3600) strictly < 55800 (pure Globex).
    """
    by_date = {d: g[g['sec'] < F2G.GLOBEX_END_S].sort_values('sec') for d, g in mn.groupby('date', sort=True)}
    ret_map = {}
    for d, grid, c, r, _ in sessions_meta:
        m = grid < F2G.GLOBEX_END_S
        ret_map[d] = (grid[m], r[m])

    rows = []
    t_grid = np.arange(60, int(EVAL_MAX_SEC) + 1, 60, dtype=np.int64)
    for d, g in by_date.items():
        if len(g) == 0:
            continue
        secs = g['sec'].values.astype(np.int64)
        hs = g['h'].values.astype(np.float64)
        ls = g['l'].values.astype(np.float64)
        cs = g['c'].values.astype(np.float64)
        r_grid, r_vals = ret_map[d]

        # Build dense 1-min bar arrays up to 55740 for fast sliding window
        full_sec = np.arange(0, F2G.GLOBEX_END_S, 60, dtype=np.int64)
        n_full = len(full_sec)
        h_full = np.full(n_full, np.nan)
        l_full = np.full(n_full, np.nan)
        r_full = np.zeros(n_full, dtype=np.float64)

        idx_s = secs // 60
        ok_s = (idx_s >= 0) & (idx_s < n_full)
        h_full[idx_s[ok_s]] = hs[ok_s]
        l_full[idx_s[ok_s]] = ls[ok_s]

        idx_r = r_grid // 60
        ok_r = (idx_r >= 0) & (idx_r < n_full)
        r_full[idx_r[ok_r]] = r_vals[ok_r]

        # Track whether at least 30 real traded bars exist in the next 60 mins
        has_bar = np.zeros(n_full, dtype=np.int32)
        has_bar[idx_s[ok_s]] = 1
        csum_bar = np.concatenate([[0], np.cumsum(has_bar)])
        csum_r2 = np.concatenate([[0.0], np.cumsum(r_full * r_full)])

        for t in t_grid:
            k0 = int(t // 60)
            k1 = k0 + 60
            if k1 > n_full:
                continue
            nb = int(csum_bar[k1] - csum_bar[k0])
            if nb < 20:
                continue
            hw = h_full[k0:k1]
            lw = l_full[k0:k1]
            rng_pts = float(np.nanmax(hw) - np.nanmin(lw))
            rms_bps = float(np.sqrt((csum_r2[k1] - csum_r2[k0]) / 60.0) * 1e4)
            rows.append((d, float(t), rng_pts, rms_bps))
    return pd.DataFrame(rows, columns=['date', 'dec_sec', 'next60_range_pts', 'next60_sigma_bps'])


def day_block_ci_diff(df, group_col, g_hi, g_lo, val_col, stat='median', nb=NB_BOOT, seed=SEED):
    """Day-block bootstrap (block_days=1) 80% CI [P10, P90] of stat(g_hi) - stat(g_lo)."""
    sub = df[df[group_col].isin([g_hi, g_lo]) & df[val_col].notna()][['date', group_col, val_col]]
    dates = sorted(sub['date'].unique())
    if len(dates) < 10:
        return np.nan, [np.nan, np.nan]
    obs_hi = sub.loc[sub[group_col] == g_hi, val_col].values
    obs_lo = sub.loc[sub[group_col] == g_lo, val_col].values
    if len(obs_hi) == 0 or len(obs_lo) == 0:
        return np.nan, [np.nan, np.nan]
    fn = np.median if stat == 'median' else np.mean
    obs_diff = float(fn(obs_hi) - fn(obs_lo))

    by_d_hi = {d: g[val_col].values for d, g in sub[sub[group_col] == g_hi].groupby('date')}
    by_d_lo = {d: g[val_col].values for d, g in sub[sub[group_col] == g_lo].groupby('date')}
    arr_hi = [by_d_hi.get(d, np.empty(0)) for d in dates]
    arr_lo = [by_d_lo.get(d, np.empty(0)) for d in dates]

    rng = np.random.default_rng(seed)
    n = len(dates)
    boots = np.empty(nb, dtype=np.float64)
    for b in range(nb):
        idx = rng.integers(0, n, n)
        vh = np.concatenate([arr_hi[i] for i in idx])
        vl = np.concatenate([arr_lo[i] for i in idx])
        if len(vh) == 0 or len(vl) == 0:
            boots[b] = np.nan
        else:
            boots[b] = fn(vh) - fn(vl)
    boots = boots[np.isfinite(boots)]
    if len(boots) == 0:
        return obs_diff, [np.nan, np.nan]
    return obs_diff, [float(np.percentile(boots, 10)), float(np.percentile(boots, 90))]


def summarize_groups(df, group_col, groups, label_map=None):
    """Compute N minutes, N dates, median and IQR for next60_range_pts, next60_range_adr, next60_sigma_bps."""
    out = []
    for g in groups:
        s = df[df[group_col] == g]
        row = {
            'group': label_map[g] if label_map else str(g),
            'n_min': int(len(s)),
            'n_dates': int(s['date'].nunique()),
        }
        for col in ('next60_range_pts', 'next60_range_adr', 'next60_sigma_bps'):
            v = s[col].dropna().values
            if len(v):
                q25, q50, q75 = np.percentile(v, [25, 50, 75])
                row[f'{col}_med'] = float(q50)
                row[f'{col}_iqr'] = float(q75 - q25)
                row[f'{col}_p25'] = float(q25)
                row[f'{col}_p75'] = float(q75)
            else:
                row[f'{col}_med'] = row[f'{col}_iqr'] = row[f'{col}_p25'] = row[f'{col}_p75'] = np.nan
        out.append(row)
    return out


def main():
    look_id = log_explore_look()
    print(f'EXPLORE LOOK LOGGED: id={look_id}', flush=True)

    mn = F2G.load_minutes(era_to=ERA_TO)
    assert mn['date'].max() <= ERA_TO, f'Sealed window guard tripped: max date {mn.date.max()}'
    bad_dates = F2G.load_bad_dates()
    va_list = F2G.load_prior_va_map(max_date=ERA_TO)
    span = F2G.load_ewma_span()

    # Build base causal Globex features (without FFD first, since FFD d* is chosen per training fold!)
    dt = F2.daily_table(mn)
    adr20_ser = (dt['rth_h'] - dt['rth_l']).shift(1).rolling(20, min_periods=15).mean()
    sessions_meta = F2G.prepare_sessions(mn, bad_dates=bad_dates)
    raw_sessions = [(d, g, c, r) for d, g, c, r, _ in sessions_meta]
    ewma_lut = F2G.compute_ewma_lut(raw_sessions, span)
    garch_lut, params_by_date = F2G.build_causal_garch_by_session(
        sessions_meta, bad_dates=bad_dates, refit_monthly=True, min_sessions=15
    )

    tds = store.trading_days(sessions_meta[0][0], sessions_meta[-1][0])
    td_index = {d: i for i, d in enumerate(tds)}
    dec_secs = np.arange(60, F2G.GLOBEX_END_S, 60, dtype=np.float64)
    va_dates = [x[0] for x in va_list]
    by_date = {d: g for d, g in mn.groupby('date', sort=True)}

    base_rows = []
    for d, _, _, _, code in sessions_meta:
        vi = int(np.searchsorted(va_dates, d, side='left')) - 1
        pvah, pval, ppoc = (va_list[vi][1], va_list[vi][2], va_list[vi][3]) if vi >= 0 else (np.nan, np.nan, np.nan)
        prior_ctx = dict(adr20=float(adr20_ser.get(d, np.nan)), pvah=pvah, pval=pval, ppoc=ppoc)
        rows = F2G.session_features(
            d=d, mb=by_date[d], prior_ctx=prior_ctx, dec_secs=dec_secs,
            ewma_entry=ewma_lut.get(d), span=span,
            garch_entry=garch_lut.get(d), garch_params=params_by_date.get(d),
            ffd_map={},
        )
        for r in rows:
            r['code'] = code
        base_rows.extend(rows)
    base_df = pd.DataFrame(base_rows)
    base_df['month'] = base_df['date'].str[:7]
    base_df['is_bad'] = base_df['date'].isin(bad_dates)

    # Identify segment breaks on the minute grid (for HMM forward_filter reset_mask)
    date_order = [s[0] for s in sessions_meta]
    break_dates = set()
    prev_d = prev_code = None
    for d, _, _, _, code in sessions_meta:
        if F2G.is_segment_break(prev_d, d, prev_code, code, bad_dates, td_index):
            break_dates.add(d)
        prev_d, prev_code = d, code
    is_first_min = base_df['dec_sec'] == 60.0
    base_df['reset_here'] = is_first_min & base_df['date'].isin(break_dates)

    # Map segment ids per date for CausalGaussianHMM.fit
    seg_counter = 0
    date_seg = {}
    for d in date_order:
        if d in break_dates:
            seg_counter += 1
        date_seg[d] = seg_counter
    base_df['ffd_seg'] = base_df['date'].map(date_seg)

    months = sorted(m for m in base_df['month'].unique() if m >= WF_START_MONTH)
    print(f'Explore sessions: {len(date_order)} ({date_order[0]}..{date_order[-1]}), OOS months: {months[0]}..{months[-1]} ({len(months)})', flush=True)

    oos_parts = []
    refit_stability = []
    fold_ffd_d = {}
    prev_model = None
    prev_df_upto = None
    prev_states_upto = None

    for mo in months:
        mo_start = mo + '-01'
        train_sess = [s for s in sessions_meta if s[0] < mo_start]
        # 1. Select FFD d* strictly on training fold (< mo_start)
        d_star, _ = F2G.select_ffd_d(train_sess, thresh=1e-4, bad_dates=bad_dates, td_index=td_index)
        fold_ffd_d[mo] = d_star

        # 2. Compute FFD causally up through month mo
        sess_upto = [s for s in sessions_meta if s[0][:7] <= mo]
        ffd_map, _ = F2G.compute_ffd_by_session(sess_upto, d_ffd=d_star, thresh=1e-4, bad_dates=bad_dates, td_index=td_index)

        df_upto = base_df[base_df['month'] <= mo].copy()
        c_secs = (df_upto['dec_sec'].values.astype(np.int64) - 60)
        df_upto['ffd_close'] = [ffd_map.get((d, int(cs)), np.nan) for d, cs in zip(df_upto['date'].values, c_secs)]

        # 3. Fit CausalGaussianHMM strictly on clean training rows (< mo_start)
        tr_df = df_upto[(df_upto['date'] < mo_start) & (~df_upto['is_bad'])].reset_index(drop=True)
        hmm = HF.CausalGaussianHMM(
            n_states=3,
            feature_cols=F2G.HMM_FEATURE_COLS,
            vol_col='log_ewma_sigma',
            covariance_type='diag',
            n_iter=200,
            tol=1e-4,
            random_state=SEED,
        ).fit(tr_df, segment_col='ffd_seg')

        # 4. Run explicit O(T) forward filter causally across df_upto
        alphas, states = hmm.predict_states(df_upto, reset_mask=df_upto['reset_here'].values)
        df_upto['hmm_state'] = states
        df_upto['hmm_p0'] = alphas[:, 0]
        df_upto['hmm_p1'] = alphas[:, 1]
        df_upto['hmm_p2'] = alphas[:, 2]

        # (a) Refit stability: compare states on shared history (< prev_month_end) when ONLY the refit changed
        if prev_model is not None and prev_df_upto is not None:
            n_shared = len(prev_df_upto)
            new_on_shared = states[:n_shared]
            old_on_shared = prev_states_upto
            valid_shared = (~prev_df_upto['is_bad'].values) & (prev_df_upto['month'].values >= WF_START_MONTH)
            flip_all = float(np.mean(new_on_shared != old_on_shared))
            last_mo = months[months.index(mo) - 1]
            m_last = prev_df_upto['month'].values == last_mo
            flip_last_mo = float(np.mean(new_on_shared[m_last] != old_on_shared[m_last])) if m_last.any() else np.nan
            refit_stability.append({
                'refit_month': mo,
                'n_shared': int(n_shared),
                'flip_share_all_shared': flip_all,
                'flip_share_prev_month': flip_last_mo,
                'd_ffd_prev': fold_ffd_d[last_mo],
                'd_ffd_new': d_star,
            })

        prev_model = hmm
        prev_df_upto = df_upto
        prev_states_upto = states

        te_df = df_upto[(df_upto['month'] == mo) & (~df_upto['is_bad'])].copy()
        oos_parts.append(te_df)
        print(f'  WF {mo}: d*={d_star:.2f}, train_n={len(tr_df)}, test_n={len(te_df)}, vol_means={np.round(hmm.means_[:, 0], 3).tolist()}', flush=True)

    oos = pd.concat(oos_parts, ignore_index=True)

    # Causal rolling P67 / P33 baseline of ewma_sigma (prior 60 clean sessions strictly < date)
    clean_base = base_df[~base_df['is_bad'] & base_df['ewma_sigma'].notna()]
    sig_by_date = {d: g['ewma_sigma'].values for d, g in clean_base.groupby('date', sort=True)}
    clean_dates = sorted(sig_by_date.keys())
    p67_map = {}
    p33_map = {}
    for i, d in enumerate(clean_dates):
        hist_d = clean_dates[max(0, i - ROLLING_P67_DAYS):i]
        if len(hist_d) >= 20:
            pool = np.concatenate([sig_by_date[x] for x in hist_d])
            p33_map[d], p67_map[d] = np.percentile(pool, [33.3333, 66.6667])
        else:
            p33_map[d] = p67_map[d] = np.nan

    oos['ewma_p67'] = oos['date'].map(p67_map)
    oos['ewma_p33'] = oos['date'].map(p33_map)
    oos['ewma_hi'] = (oos['ewma_sigma'] >= oos['ewma_p67']).astype(int)
    oos['ewma_terc'] = np.where(
        oos['ewma_sigma'] >= oos['ewma_p67'], 2,
        np.where(oos['ewma_sigma'] >= oos['ewma_p33'], 1, 0)
    )

    # (a) Refit stability summary
    stab_df = pd.DataFrame(refit_stability)
    print('\n=== (a) REFIT STABILITY (monthly expanding refits) ===')
    print(f"Refits compared: {len(stab_df)}")
    print(f"Flip share across all shared history: mean={stab_df['flip_share_all_shared'].mean():.4f}, median={stab_df['flip_share_all_shared'].median():.4f}, max={stab_df['flip_share_all_shared'].max():.4f}")
    print(f"Flip share on immediately preceding month: mean={stab_df['flip_share_prev_month'].mean():.4f}, median={stab_df['flip_share_prev_month'].median():.4f}, max={stab_df['flip_share_prev_month'].max():.4f}")
    print('FFD d* by month:', {k: round(v, 2) for k, v in fold_ffd_d.items()})

    # (b) State occupancy by segment
    print('\n=== (b) STATE OCCUPANCY BY SEGMENT (OOS 2023-09..2025-05-16, all Globex 18:01..09:29 ET) ===')
    occ = pd.crosstab(oos['segment'], oos['hmm_state'], normalize='index')
    occ_cnt = pd.crosstab(oos['segment'], oos['hmm_state'])
    for seg in ['early', 'asia', 'london', 'pre_rth']:
        if seg in occ.index:
            r = occ.loc[seg]
            c = occ_cnt.loc[seg]
            print(f"  {seg:8s}: N={int(c.sum()):6d} | S0(quiet)={r.get(0,0):.3f} ({c.get(0,0):6d}) | S1(mid)={r.get(1,0):.3f} ({c.get(1,0):6d}) | S2(shock)={r.get(2,0):.3f} ({c.get(2,0):6d})")
    overall_occ = oos['hmm_state'].value_counts(normalize=True).sort_index()
    print(f"  OVERALL : N={len(oos):6d} | S0={overall_occ.get(0,0):.3f} | S1={overall_occ.get(1,0):.3f} | S2={overall_occ.get(2,0):.3f}")

    # Join next-60-min Globex realised range and sigma (for dec_sec <= 52200, pure Globex window)
    tgts = build_next60_globex_targets(mn, sessions_meta)
    ev = oos[oos['dec_sec'] <= EVAL_MAX_SEC].merge(tgts, on=['date', 'dec_sec'], how='inner')
    ev['next60_range_adr'] = np.where(ev['adr20'] > 0, ev['next60_range_pts'] / ev['adr20'], np.nan)
    ev = ev.dropna(subset=['next60_range_pts', 'next60_range_adr', 'next60_sigma_bps', 'ewma_p67']).reset_index(drop=True)

    # (c) HMM separation
    print(f'\n=== (c) HMM NEXT-60-MIN GLOBEX SEPARATION (N={len(ev)}, dates={ev.date.nunique()}, 18:01..08:30 ET) ===')
    hmm_rows = summarize_groups(ev, 'hmm_state', [0, 1, 2], {0: 'S0_quiet', 1: 'S1_mid', 2: 'S2_shock'})
    for r in hmm_rows:
        print(f"  {r['group']:8s}: N={r['n_min']:6d} ({r['n_dates']:3d}d) | range_pts med={r['next60_range_pts_med']:.2f} IQR={r['next60_range_pts_iqr']:.2f} | range_adr med={r['next60_range_adr_med']:.4f} IQR={r['next60_range_adr_iqr']:.4f} | sigma_bps med={r['next60_sigma_bps_med']:.2f} IQR={r['next60_sigma_bps_iqr']:.2f}")

    hmm_ci = {}
    for metric in ('next60_range_pts', 'next60_range_adr', 'next60_sigma_bps'):
        d_20, ci_20 = day_block_ci_diff(ev, 'hmm_state', 2, 0, metric, stat='median')
        ev['hmm_s2_vs_01'] = (ev['hmm_state'] == 2).astype(int)
        d_2_rest, ci_2_rest = day_block_ci_diff(ev, 'hmm_s2_vs_01', 1, 0, metric, stat='median')
        hmm_ci[metric] = {'s2_minus_s0': [d_20, ci_20], 's2_minus_s01': [d_2_rest, ci_2_rest]}
        print(f"  DIFF {metric:17s}: S2 - S0 = {d_20:+.4f} 80% CI [{ci_20[0]:+.4f}, {ci_20[1]:+.4f}] | S2 - S01 = {d_2_rest:+.4f} 80% CI [{ci_2_rest[0]:+.4f}, {ci_2_rest[1]:+.4f}]")

    # (d) EWMA >= rolling P67 baseline separation
    print('\n=== (d) EWMA >= ROLLING P67 BASELINE SEPARATION (60-session causal) ===')
    ew_bin_rows = summarize_groups(ev, 'ewma_hi', [0, 1], {0: 'EWMA<P67', 1: 'EWMA>=P67'})
    for r in ew_bin_rows:
        print(f"  {r['group']:10s}: N={r['n_min']:6d} ({r['n_dates']:3d}d) | range_pts med={r['next60_range_pts_med']:.2f} IQR={r['next60_range_pts_iqr']:.2f} | range_adr med={r['next60_range_adr_med']:.4f} IQR={r['next60_range_adr_iqr']:.4f} | sigma_bps med={r['next60_sigma_bps_med']:.2f} IQR={r['next60_sigma_bps_iqr']:.2f}")

    ew_terc_rows = summarize_groups(ev, 'ewma_terc', [0, 1, 2], {0: 'EWMA<P33', 1: 'EWMA_mid', 2: 'EWMA>=P67'})
    for r in ew_terc_rows:
        print(f"  {r['group']:10s}: N={r['n_min']:6d} ({r['n_dates']:3d}d) | range_pts med={r['next60_range_pts_med']:.2f} IQR={r['next60_range_pts_iqr']:.2f} | range_adr med={r['next60_range_adr_med']:.4f} IQR={r['next60_range_adr_iqr']:.4f} | sigma_bps med={r['next60_sigma_bps_med']:.2f} IQR={r['next60_sigma_bps_iqr']:.2f}")

    ew_ci = {}
    for metric in ('next60_range_pts', 'next60_range_adr', 'next60_sigma_bps'):
        d_bin, ci_bin = day_block_ci_diff(ev, 'ewma_hi', 1, 0, metric, stat='median')
        d_terc, ci_terc = day_block_ci_diff(ev, 'ewma_terc', 2, 0, metric, stat='median')
        ew_ci[metric] = {'hi_minus_lo': [d_bin, ci_bin], 'p67_minus_p33': [d_terc, ci_terc]}
        print(f"  DIFF {metric:17s}: >=P67 - <P67 = {d_bin:+.4f} 80% CI [{ci_bin[0]:+.4f}, {ci_bin[1]:+.4f}] | >=P67 - <P33 = {d_terc:+.4f} 80% CI [{ci_terc[0]:+.4f}, {ci_terc[1]:+.4f}]")

    # Conditional separation: HMM within EWMA strata (< P67 and >= P67) + agreement rate
    print('\n=== INCREMENTAL CHECK: HMM STATE WITHIN EWMA P67 STRATA ===')
    agree = float(np.mean((ev['hmm_state'] == 2) == (ev['ewma_hi'] == 1)))
    corr_s2_ew = float(np.corrcoef((ev['hmm_state'] == 2).astype(float), ev['ewma_hi'].astype(float))[0, 1])
    print(f"  Agreement P(HMM==2 vs EWMA>=P67) = {agree:.4f}, corr = {corr_s2_ew:.4f}")
    cond_results = {}
    for ew_val, ew_lbl in [(0, 'EWMA<P67'), (1, 'EWMA>=P67')]:
        sub = ev[ev['ewma_hi'] == ew_val]
        print(f"  Stratum {ew_lbl} (N={len(sub)}, dates={sub.date.nunique()}):")
        srows = summarize_groups(sub, 'hmm_state', [0, 1, 2], {0: 'S0', 1: 'S1', 2: 'S2'})
        for r in srows:
            print(f"    {r['group']}: N={r['n_min']:6d} ({r['n_dates']:3d}d) | range_pts med={r['next60_range_pts_med']:.2f} | range_adr med={r['next60_range_adr_med']:.4f} | sigma_bps med={r['next60_sigma_bps_med']:.2f}")
        sci = {}
        for metric in ('next60_range_pts', 'next60_range_adr', 'next60_sigma_bps'):
            d_20, ci_20 = day_block_ci_diff(sub, 'hmm_state', 2, 0, metric, stat='median')
            sci[metric] = [d_20, ci_20]
            print(f"    DIFF {metric:17s} (S2 - S0 | {ew_lbl}): {d_20:+.4f} 80% CI [{ci_20[0]:+.4f}, {ci_20[1]:+.4f}]")
        cond_results[ew_lbl] = {'rows': srows, 's2_minus_s0': sci}

    # Within-segment comparison: HMM (S2 - S0) vs EWMA (>=P67 - <P33)
    print('\n=== WITHIN-SEGMENT COMPARISON: HMM (S2-S0) vs EWMA (>=P67-<P33) ===')
    seg_comp = {}
    for seg in ['early', 'asia', 'london', 'pre_rth']:
        sub = ev[ev['segment'] == seg]
        if len(sub) < 100:
            continue
        d_h_adr, ci_h_adr = day_block_ci_diff(sub, 'hmm_state', 2, 0, 'next60_range_adr', stat='median')
        d_e_adr, ci_e_adr = day_block_ci_diff(sub, 'ewma_terc', 2, 0, 'next60_range_adr', stat='median')
        d_h_sig, ci_h_sig = day_block_ci_diff(sub, 'hmm_state', 2, 0, 'next60_sigma_bps', stat='median')
        d_e_sig, ci_e_sig = day_block_ci_diff(sub, 'ewma_terc', 2, 0, 'next60_sigma_bps', stat='median')
        seg_comp[seg] = {
            'n': int(len(sub)),
            'hmm_adr': [d_h_adr, ci_h_adr], 'ewma_adr': [d_e_adr, ci_e_adr],
            'hmm_sig': [d_h_sig, ci_h_sig], 'ewma_sig': [d_e_sig, ci_e_sig],
        }
        print(f"  {seg:8s} (N={len(sub):6d}): range_adr HMM S2-S0={d_h_adr:+.4f} [{ci_h_adr[0]:+.4f},{ci_h_adr[1]:+.4f}] vs EWMA P67-P33={d_e_adr:+.4f} [{ci_e_adr[0]:+.4f},{ci_e_adr[1]:+.4f}] | sigma_bps HMM={d_h_sig:+.3f} vs EWMA={d_e_sig:+.3f}")

    # Within EWMA tercile comparison: does HMM still separate inside <P33, P33..P67, >=P67?
    print('\n=== WITHIN EWMA TERCILE: HMM (S2 - S0) ===')
    terc_cond = {}
    for tv, tlbl in [(0, 'EWMA<P33'), (1, 'EWMA_mid'), (2, 'EWMA>=P67')]:
        sub = ev[ev['ewma_terc'] == tv]
        d_adr, ci_adr = day_block_ci_diff(sub, 'hmm_state', 2, 0, 'next60_range_adr', stat='median')
        d_sig, ci_sig = day_block_ci_diff(sub, 'hmm_state', 2, 0, 'next60_sigma_bps', stat='median')
        n0 = int((sub['hmm_state'] == 0).sum()); n1 = int((sub['hmm_state'] == 1).sum()); n2 = int((sub['hmm_state'] == 2).sum())
        terc_cond[tlbl] = {'n_by_state': [n0, n1, n2], 's2_minus_s0_adr': [d_adr, ci_adr], 's2_minus_s0_sig': [d_sig, ci_sig]}
        print(f"  {tlbl:10s} (S0={n0:6d}, S1={n1:6d}, S2={n2:6d}): range_adr S2-S0={d_adr:+.4f} [{ci_adr[0]:+.4f},{ci_adr[1]:+.4f}] | sigma_bps S2-S0={d_sig:+.3f} [{ci_sig[0]:+.3f},{ci_sig[1]:+.3f}]")

    out_dir = os.path.join(ROOT, 'scratch', 'model_v3')
    os.makedirs(out_dir, exist_ok=True)
    summary = {
        'look_id': look_id,
        'era': f'2023-03-07..{ERA_TO}',
        'oos_months': months,
        'ffd_d_by_month': fold_ffd_d,
        'refit_stability': {
            'n_refits': len(stab_df),
            'flip_all_shared_mean': float(stab_df['flip_share_all_shared'].mean()),
            'flip_all_shared_median': float(stab_df['flip_share_all_shared'].median()),
            'flip_all_shared_max': float(stab_df['flip_share_all_shared'].max()),
            'flip_prev_month_mean': float(stab_df['flip_share_prev_month'].mean()),
            'flip_prev_month_median': float(stab_df['flip_share_prev_month'].median()),
            'flip_prev_month_max': float(stab_df['flip_share_prev_month'].max()),
            'per_refit': refit_stability,
        },
        'occupancy_by_segment': {
            seg: {str(k): int(occ_cnt.loc[seg].get(k, 0)) for k in (0, 1, 2)}
            for seg in ['early', 'asia', 'london', 'pre_rth'] if seg in occ_cnt.index
        },
        'hmm_separation': {'rows': hmm_rows, 'diffs': hmm_ci},
        'ewma_p67_separation': {'bin_rows': ew_bin_rows, 'terc_rows': ew_terc_rows, 'diffs': ew_ci},
        'conditional_within_ewma': cond_results,
        'within_segment_comparison': seg_comp,
        'within_ewma_tercile': terc_cond,
        'agreement_s2_vs_ewma_p67': agree,
        'corr_s2_vs_ewma_p67': corr_s2_ew,
    }
    out_path = os.path.join(out_dir, 'g0_results.json')
    store.atomic_write(out_path, lambda p: json.dump(summary, open(p, 'w'), indent=2))
    print(f'\nSaved G0 summary -> {out_path}', flush=True)


if __name__ == '__main__':
    main()
