"""Row 241 historical test (docs/SETUP_SIZE_FORECAST_HISTORY_PREREG_20261202.md, Section 7 A-K):
Does the T5A Move-Size Forecast tell which of the user's setup fires pay?

Modes:
  --dry        Population counts, blind-fire assert, forecast coverage/age, pct_hour/pct60,
               BIG/QUIET counts, fixed stratum set, fold check, causality asserts. NO dollars.
  --calibrate  Section 7 F calibration selftest on SYNTHETIC outcomes (tests=0).
               Writes scratch/stat_model/next_tests/setup_size_forecast_calibration.json.
  --test       Unit tests: causality, stratified parity vs t4_judge, synthetic planted-shift
               detection, and B0-replay stand-down identities on SYNTHETIC labels (NO dollars).
  --look       Requires --i-am-claude and Status: FROZEN in prereg. Logs tests=1 FIRST,
               computes PRIMARY + all Section 3 & 7 reported items + combined B0 replay.
               Writes scratch/stat_model/next_tests/setup_size_forecast_look.json.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/stat_model/next_tests/setup_size_forecast.py --dry
"""
import argparse
from bisect import bisect_left
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402
import t4_judge as T4  # noqa: E402

PREREG_REL = 'docs/SETUP_SIZE_FORECAST_HISTORY_PREREG_20261202.md'
PREREG_PATH = os.path.join(C.ROOT, PREREG_REL)
FAMILY = 'setup_size_forecast_20261202'
WINDOW = '2026-07-09..2026-11-30'
OUT_CAL = os.path.join(C.OUT, 'setup_size_forecast_calibration.json')
OUT_LOOK = os.path.join(C.OUT, 'setup_size_forecast_look.json')

MAX_AGE_MIN = 120
REF_SESSIONS = 60
MIN_REF_EVENTS = 30
CALIB_SEEDS = 1000
CALIB_MAX_REJ = 66
CALIB_PHIS = (0.0, 0.5, 0.8)
CALIB_SHARES = (0.02, 0.05, 0.10)
POWER_DELTAS = (0.05, 0.10, 0.15)
JK_G = 20

OPUS_JK_REF = {
    550000: (0.0815129064, 0.0852870194, 0.3512029048),
    550001: (0.0502146587, 0.0809210497, 0.5422756059),
    550002: (0.0028292069, 0.0657773819, 0.9661408947),
}


def _assert_worktree_path(path):
    """Ensure any written path resolves inside the current repo/worktree root, never via symlink to main."""
    real_root = os.path.realpath(C.ROOT)
    real_out = os.path.realpath(path)
    if not (real_out == real_root or real_out.startswith(real_root + os.sep)):
        raise RuntimeError(f'Refusing to write outside worktree: {path} -> {real_out} (root={real_root})')


def _build_base_fires():
    sys.path.insert(0, os.path.join(C.ROOT, 'scripts', 'fire_sim'))
    import unified_account as UA
    return UA.build('2026-12-01')


def load_population_and_forecasts():
    """Load B0 fire universe, apply Section 1 & 7 A filters, attach causal T5A forecasts & Section 7 ranks.
    Does NOT read or return any setup dollar outcomes."""
    f_raw, all_days = _build_base_fires()
    n_raw = len(f_raw)

    f = f_raw[(f_raw['b0_reason'] != 'DEMOTED') & f_raw['direction'].isin(['LONG', 'SHORT'])].copy()
    f['sd'] = f['eff_session_date'].astype(str)
    f = f[(f['sd'] >= '2026-07-09') & (f['sd'] <= '2026-11-30') & f['session'].isin(['RTH', 'GLOBEX'])].copy()
    n_after_demote_date = len(f)

    t_et = pd.to_datetime(f['fired_at'], format='ISO8601')
    f = f[~t_et.dt.hour.isin([16, 17])].copy()
    n_after_16_17 = len(f)

    t_et = pd.to_datetime(f['fired_at'], format='ISO8601')
    hm = t_et.dt.hour * 60 + t_et.dt.minute
    f = f[~((hm >= 570) & (hm < 575))].copy()
    n_after_0930_0934 = len(f)

    blind_types = json.load(open(os.path.join(C.ROOT, 'scratch', 'onoff_journal', 'unified_account.json'))).get('blindTypes', {})
    f['blind'] = [st in blind_types and d >= blind_types[st] for st, d in zip(f['setup_type'], f['sd'])]
    n_blind = int(f['blind'].sum())
    assert n_blind == 0, f'Expected 0 blind fires after start date, got {n_blind}'

    # Risk points (for dollars per point of initial risk)
    need = [c for c in ('entry_zone_low', 'entry_zone_high', 'stop_level') if c not in f.columns]
    if need:
        fz = pd.read_parquet(os.path.join(C.ROOT, 'scratch', 'fire_sim', 'fires.parquet'), columns=['id'] + need)
        f = f.merge(fz, on='id', how='left')
    f['risk_pts'] = ((f['entry_zone_low'] + f['entry_zone_high']) / 2.0 - f['stop_level']).abs()

    # Load T5A predictions & events_NQ
    p = pd.read_parquet(
        os.path.join(C.SM, 'v3', 't5a_preds_NQ.parquet'),
        columns=['eid', 'trade_date', 'y', 'session', 'pred_model', 'pred_base', 'fold'],
    )
    ev = pd.read_parquet(
        os.path.join(C.SM, 'events_NQ.parquet'),
        columns=['trade_date', 'decision_ts', 'session', 'adr20'],
    )

    # Section 7 B asserts: eid -> trade_date / session alignment with events_NQ
    ev_sub = ev.loc[p['eid']]
    td_mis = int((pd.to_datetime(ev_sub['trade_date']).to_numpy() != pd.to_datetime(p['trade_date']).to_numpy()).sum())
    sess_mis = int((ev_sub['session'].astype(str).to_numpy() != p['session'].astype(str).to_numpy()).sum())
    assert td_mis == 0, f'eid->trade_date mismatches: {td_mis}'
    assert sess_mis == 0, f'eid->session mismatches: {sess_mis}'

    p26 = p[p['fold'].astype(str) == '2026'].copy()
    assert (pd.to_datetime(p26['trade_date']) >= pd.Timestamp('2025-12-15')).all(), 'Fold 2026 must start >= 2025-12-15'
    assert p26['pred_model'].notna().all(), 'Fold 2026 has NaN pred_model'

    ev_w = ev[(ev['trade_date'] >= '2026-07-09') & (ev['trade_date'] <= '2026-11-30')]
    ev_et = ev_w['decision_ts'].dt.tz_convert('America/New_York')
    ev_hm = ev_et.dt.hour * 60 + ev_et.dt.minute
    struct_missing = ((ev_hm >= 900) & (ev_hm < 1020)) | ((ev_hm >= 1080) & (ev_hm < 1110))
    n_missing_preds = int((~ev_w.index.isin(p26['eid']) & ~struct_missing).sum())
    assert n_missing_preds <= 10, f'Too many events without t5a_preds outside struct windows: {n_missing_preds}'

    # Attach decision_ts and adr20 to p26
    p26['decision_ts'] = ev.loc[p26['eid'], 'decision_ts'].to_numpy()
    p26['adr20'] = ev.loc[p26['eid'], 'adr20'].to_numpy(float)
    p26['t_ev'] = pd.to_datetime(p26['decision_ts'], utc=True).dt.as_unit('us')
    p26['td_str'] = pd.to_datetime(p26['trade_date']).dt.strftime('%Y-%m-%d')
    p26_et = p26['t_ev'].dt.tz_convert('America/New_York')
    p26['ev_hour'] = p26_et.dt.hour.to_numpy(int)
    p26['ev_smin'] = ((p26_et.dt.hour.to_numpy(int) * 60 + p26_et.dt.minute.to_numpy(int)) - 18 * 60) % 1440
    p26['pts_model'] = np.exp(p26['pred_model'].to_numpy(float)) * p26['adr20'].to_numpy(float)
    p26 = p26.sort_values('t_ev').reset_index(drop=True)

    # Fire timestamps (ET -> UTC, floored to 1 min)
    f['t_utc'] = pd.to_datetime(f['fired_at'], format='ISO8601').dt.tz_localize('America/New_York').dt.tz_convert('UTC').dt.as_unit('us')
    f['t_floor'] = f['t_utc'].dt.floor('1min')
    f_et = f['t_floor'].dt.tz_convert('America/New_York')
    f['fire_smin'] = ((f_et.dt.hour.to_numpy(int) * 60 + f_et.dt.minute.to_numpy(int)) - 18 * 60) % 1440
    f = f.sort_values('t_floor').reset_index(drop=True)

    # Join latest fold-2026 t5a_preds_NQ row with decision_ts <= floor(fired_at, 1 min), within 120 min
    right = p26[['t_ev', 'eid', 'td_str', 'ev_hour', 'pred_model', 'pred_base', 'y', 'adr20', 'pts_model', 'fold']].rename(
        columns={'td_str': 'ev_td', 'y': 'ev_y', 'fold': 'ev_fold'}
    )
    m = pd.merge_asof(f, right, left_on='t_floor', right_on='t_ev', direction='backward', tolerance=pd.Timedelta(minutes=MAX_AGE_MIN))

    same_td = (m['ev_td'] == m['sd']).fillna(False).to_numpy()
    for col in ('eid', 'ev_td', 'ev_hour', 'pred_model', 'pred_base', 'ev_y', 'adr20', 'pts_model', 'ev_fold'):
        m.loc[~same_td, col] = np.nan
    m.loc[~same_td, 't_ev'] = pd.NaT

    m['age_min'] = (m['t_floor'] - m['t_ev']).dt.total_seconds() / 60.0
    m['has_event_match'] = m['pred_model'].notna()

    # Pre-index p26 by (td_str, ev_hour) and by td_str for fast 60-session lookups
    all_td = sorted(p26['td_str'].unique())
    td_to_idx = {d: i for i, d in enumerate(all_td)}
    by_td_hr = {}
    by_td = {}
    for (td, hr), g in p26.groupby(['td_str', 'ev_hour'], sort=False):
        by_td_hr[(td, int(hr))] = (
            g['pred_model'].to_numpy(float),
            g['pred_base'].to_numpy(float),
            g['y'].to_numpy(float),
            g['pts_model'].to_numpy(float),
        )
    for td, g in p26.groupby('td_str', sort=False):
        by_td[td] = (
            g['pred_model'].to_numpy(float),
            g['ev_smin'].to_numpy(int),
            g['ev_hour'].to_numpy(int),
        )

    # Prior session majority label (for H(2) extra stratification)
    maj_by_td = {}
    for i, td in enumerate(all_td):
        if i == 0:
            maj_by_td[td] = 'NONE'
            continue
        ref_tds = all_td[max(0, i - REF_SESSIONS):i]
        g = p26[p26['td_str'] == td]
        big_cnt = 0
        tot_cnt = 0
        for hr, gh in g.groupby('ev_hour'):
            refs = [by_td_hr[(rd, int(hr))][0] for rd in ref_tds if (rd, int(hr)) in by_td_hr]
            if not refs:
                continue
            ref_arr = np.concatenate(refs)
            if len(ref_arr) < MIN_REF_EVENTS:
                continue
            vals = gh['pred_model'].to_numpy(float)
            pcts = np.array([np.sum(ref_arr < v) / len(ref_arr) for v in vals])
            big_cnt += int(np.sum(pcts >= 0.5))
            tot_cnt += len(pcts)
        maj_by_td[td] = ('BIG' if big_cnt >= 0.5 * tot_cnt else 'QUIET') if tot_cnt > 0 else 'NONE'

    # Compute pct_hour, pct60, pred_base rank, oracle rank, points rank, and day-level placebo
    n = len(m)
    pct_hour = np.full(n, np.nan)
    pct60 = np.full(n, np.nan)
    pct_base = np.full(n, np.nan)
    pct_oracle = np.full(n, np.nan)
    pct_pts = np.full(n, np.nan)
    pct_placebo = np.full(n, np.nan)
    ref_n_hour = np.zeros(n, dtype=int)
    prev_maj_label = np.full(n, 'NONE', dtype=object)
    ref_min_td = np.full(n, '', dtype=object)
    ref_max_td = np.full(n, '', dtype=object)

    # Cache (sd, ev_hour) reference arrays so we don't re-concatenate per fire
    ref_cache_hr = {}
    ref_cache_all = {}

    sds = m['sd'].to_numpy()
    ev_hrs = m['ev_hour'].to_numpy()
    f_mod = m['pred_model'].to_numpy(float)
    f_bas = m['pred_base'].to_numpy(float)
    f_y = m['ev_y'].to_numpy(float)
    f_pts = m['pts_model'].to_numpy(float)
    f_smin = m['fire_smin'].to_numpy(int)
    matched = m['has_event_match'].to_numpy(bool)

    for i in range(n):
        sd = sds[i]
        idx_td = td_to_idx[sd] if sd in td_to_idx else bisect_left(all_td, sd)
        prev_td = all_td[idx_td - 1] if idx_td > 0 else None
        prev_maj_label[i] = maj_by_td.get(prev_td, 'NONE') if prev_td else 'NONE'
        if not matched[i]:
            continue
        hr = int(ev_hrs[i])
        ref_tds = all_td[max(0, idx_td - REF_SESSIONS):idx_td]
        if ref_tds:
            ref_min_td[i] = ref_tds[0]
            ref_max_td[i] = ref_tds[-1]

        key_hr = (sd, hr)
        if key_hr not in ref_cache_hr:
            parts = [by_td_hr[(rd, hr)] for rd in ref_tds if (rd, hr) in by_td_hr]
            if parts:
                ref_cache_hr[key_hr] = tuple(np.concatenate([p_[k] for p_ in parts]) for k in range(4))
            else:
                ref_cache_hr[key_hr] = (np.array([]), np.array([]), np.array([]), np.array([]))
        rm, rb, ry, rp = ref_cache_hr[key_hr]
        ref_n_hour[i] = len(rm)

        if len(rm) >= MIN_REF_EVENTS:
            pct_hour[i] = float(np.sum(rm < f_mod[i]) / len(rm))
            pct_base[i] = float(np.sum(rb < f_bas[i]) / len(rb))
            pct_oracle[i] = float(np.sum(ry < f_y[i]) / len(ry))
            pct_pts[i] = float(np.sum(rp < f_pts[i]) / len(rp))

            if prev_td and prev_td in by_td:
                pm, psmin, _ = by_td[prev_td]
                ok_p = psmin <= f_smin[i]
                if ok_p.any():
                    # Latest event on previous trade date at or before same ET session minute
                    cand_idx = np.where(ok_p)[0]
                    f_prime = float(pm[cand_idx[np.argmax(psmin[cand_idx])]])
                    pct_placebo[i] = float(np.sum(rm < f_prime) / len(rm))

        if sd not in ref_cache_all:
            parts60 = [by_td[rd][0] for rd in ref_tds if rd in by_td]
            ref_cache_all[sd] = np.concatenate(parts60) if parts60 else np.array([])
        r60 = ref_cache_all[sd]
        if len(r60) >= MIN_REF_EVENTS:
            pct60[i] = float(np.sum(r60 < f_mod[i]) / len(r60))

    m['pct_hour'] = pct_hour
    m['pct60'] = pct60
    m['pct_base'] = pct_base
    m['pct_oracle'] = pct_oracle
    m['pct_pts'] = pct_pts
    m['pct_placebo'] = pct_placebo
    m['ref_n_hour'] = ref_n_hour
    m['ref_min_td'] = ref_min_td
    m['ref_max_td'] = ref_max_td
    m['prev_maj_label'] = prev_maj_label

    m['scored'] = np.isfinite(m['pct_hour'])
    m['arm'] = np.where(m['scored'], np.where(m['pct_hour'] >= 0.5, 1, 0), np.nan)
    m['label'] = np.where(m['scored'], np.where(m['pct_hour'] >= 0.5, 'BIG', 'QUIET'), 'NO_FORECAST')

    m['month'] = m['sd'].str.slice(0, 7)
    m['stratum'] = m['setup_type'].astype(str) + '|' + m['direction'].astype(str) + '|' + m['session'].astype(str) + '|' + m['month']
    m['stratum_nomonth'] = m['setup_type'].astype(str) + '|' + m['direction'].astype(str) + '|' + m['session'].astype(str)
    m['stratum_prevmaj'] = m['stratum'] + '|' + m['prev_maj_label'].astype(str)

    # Causality assertions (verified on every load)
    sc = m[m['scored']]
    assert (sc['t_ev'] <= sc['t_floor']).all(), 'Causality violation: decision_ts > floor(fired_at)'
    assert (sc['ev_td'] == sc['sd']).all(), 'Causality violation: ev_td != eff_session_date'
    assert ((sc['age_min'] >= 0) & (sc['age_min'] <= MAX_AGE_MIN)).all(), 'Causality violation: age out of [0, 120]'
    assert (sc['ev_fold'].astype(str) == '2026').all(), 'Fold violation: non-2026 fold used'
    assert (sc['ref_max_td'].astype(str) < sc['sd'].astype(str)).all(), 'Causality violation: reference date >= fire date'

    meta = {
        'n_raw_ua': n_raw,
        'n_after_demote_dir_date': n_after_demote_date,
        'n_after_16_17_drop': n_after_16_17,
        'n_after_0930_0934_drop': n_after_0930_0934,
        'n_blind': n_blind,
        'n_missing_t5a_outside_struct': n_missing_preds,
        'eid_td_mismatches': td_mis,
        'eid_sess_mismatches': sess_mis,
        'all_td_count_fold2026': len(all_td),
        'fold2026_td_min': all_td[0],
        'fold2026_td_max': all_td[-1],
    }
    return m, meta, f_raw, all_days


def _block_weights(n_days, n_boot, block, seed):
    """Build (n_boot, n_days) day-multiplicity matrix using common._block_index."""
    idx = C._block_index(n_days, n_boot, block, np.random.default_rng(seed))
    W = np.zeros((n_boot, n_days), dtype=np.float64)
    rows = np.repeat(np.arange(n_boot)[:, None], n_days, axis=1)
    np.add.at(W, (rows, idx), 1.0)
    return W


def _stratified_from_tensors(S, N, W):
    """Vectorized harmonic-weighted stratified BIG - QUIET across (K, 2, D) tensors and (B, D) weights."""
    S_tot = S.sum(axis=2)
    N_tot = N.sum(axis=2)
    with np.errstate(invalid='ignore', divide='ignore'):
        ma = S_tot[:, 1] / N_tot[:, 1]
        md = S_tot[:, 0] / N_tot[:, 0]
        w = 2.0 * N_tot[:, 1] * N_tot[:, 0] / (N_tot[:, 1] + N_tot[:, 0])
    ok = (N_tot[:, 1] > 0) & (N_tot[:, 0] > 0)
    if not ok.any():
        return np.nan, np.full(W.shape[0], np.nan), 0
    obs = float(np.sum(w[ok] * (ma[ok] - md[ok])) / np.sum(w[ok]))

    K, _, D = S.shape
    WT = W.T  # (D, B)
    S1 = S[:, 1, :] @ WT  # (K, B)
    S0 = S[:, 0, :] @ WT
    N1 = N[:, 1, :] @ WT
    N0 = N[:, 0, :] @ WT

    with np.errstate(invalid='ignore', divide='ignore'):
        b_ma = S1 / N1
        b_md = S0 / N0
        b_w = 2.0 * N1 * N0 / (N1 + N0)
    b_ok = (N1 > 0) & (N0 > 0)
    num = np.where(b_ok, b_w * (b_ma - b_md), 0.0).sum(axis=0)
    den = np.where(b_ok, b_w, 0.0).sum(axis=0)
    with np.errstate(invalid='ignore', divide='ignore'):
        boots = np.where(den > 0, num / den, np.nan)
    return obs, boots, int(ok.sum())


def stratified_stat(df, val_col, arm_col='arm', stratum_col='stratum', day_col='sd', block=5, n_boot=C.N_BOOT, seed=C.SEED, W=None):
    """Harmonic-weighted within-stratum BIG (1) - QUIET (0) with two-sided moving-block bootstrap p."""
    sub = df[df[arm_col].notna() & df[val_col].notna()].copy()
    if len(sub) == 0:
        return dict(diff=np.nan, p=np.nan, se=np.nan, lo95=np.nan, hi95=np.nan, strata_used=0, strata=0, fires=0, n_big=0, n_quiet=0)
    days = np.array(sorted(sub[day_col].unique()))
    di = {d: i for i, d in enumerate(days)}
    strata = sorted(sub[stratum_col].unique())
    si = {s: i for i, s in enumerate(strata)}

    S = np.zeros((len(strata), 2, len(days)), dtype=np.float64)
    N = np.zeros((len(strata), 2, len(days)), dtype=np.float64)
    s_idx = sub[stratum_col].map(si).to_numpy(int)
    a_idx = sub[arm_col].to_numpy(int)
    d_idx = sub[day_col].map(di).to_numpy(int)
    vals = sub[val_col].to_numpy(float)
    np.add.at(S, (s_idx, a_idx, d_idx), vals)
    np.add.at(N, (s_idx, a_idx, d_idx), 1.0)

    if W is None:
        W = _block_weights(len(days), n_boot, block, seed)
    obs, boots, n_strata = _stratified_from_tensors(S, N, W)
    valid = boots[np.isfinite(boots)]
    p = float((np.sum(np.abs(valid - obs) >= np.abs(obs)) + 1) / (len(valid) + 1)) if np.isfinite(obs) and len(valid) else np.nan
    se = float(np.std(valid, ddof=1)) if len(valid) > 1 else np.nan
    lo95 = float(np.quantile(valid, 0.025)) if len(valid) else np.nan
    hi95 = float(np.quantile(valid, 0.975)) if len(valid) else np.nan
    return dict(
        diff=obs,
        p=p,
        se=se,
        lo95=lo95,
        hi95=hi95,
        strata_used=n_strata,
        strata=len(strata),
        fires=int(len(sub)),
        n_big=int((a_idx == 1).sum()),
        n_quiet=int((a_idx == 0).sum()),
        days=int(len(days)),
    )


def _jackknife_blocks(n_days, G, first_block_len=None):
    """Split sorted session indices 0..n_days-1 into G contiguous blocks."""
    idx = np.arange(n_days)
    if first_block_len is not None:
        if first_block_len <= 0 or first_block_len >= n_days or G < 2:
            raise ValueError(f'Invalid first_block_len={first_block_len} for n_days={n_days}, G={G}')
        return [idx[:first_block_len]] + np.array_split(idx[first_block_len:], G - 1)
    return np.array_split(idx, G)


def jackknife_stat(df, val_col, arm_col='arm', stratum_col='stratum', day_col='sd', G=JK_G, adaptive_G=True, first_block_len=None):
    """Section 8 B-C: Harmonic-weighted stratified BIG - QUIET with delete-a-block jackknife SE and t_{G-1} inference."""
    sub = df[df[arm_col].notna() & df[val_col].notna()].copy()
    if len(sub) == 0:
        return dict(
            diff=np.nan, se=np.nan, t=np.nan, p=np.nan, lo95=np.nan, hi95=np.nan, mde=np.nan,
            max_influence=np.nan, G=0, df=0, status='NOT_SHOWN',
            strata_used=0, strata=0, fires=0, n_big=0, n_quiet=0, days=0,
        )
    days = np.array(sorted(sub[day_col].unique()))
    n_days = len(days)
    di = {d: i for i, d in enumerate(days)}
    strata = sorted(sub[stratum_col].unique())
    si = {s: i for i, s in enumerate(strata)}

    S = np.zeros((len(strata), 2, n_days), dtype=np.float64)
    N = np.zeros((len(strata), 2, n_days), dtype=np.float64)
    s_idx = sub[stratum_col].map(si).to_numpy(int)
    a_idx = sub[arm_col].to_numpy(int)
    d_idx = sub[day_col].map(di).to_numpy(int)
    vals = sub[val_col].to_numpy(float)
    np.add.at(S, (s_idx, a_idx, d_idx), vals)
    np.add.at(N, (s_idx, a_idx, d_idx), 1.0)

    S_tot = S.sum(axis=2)
    N_tot = N.sum(axis=2)
    ok = (N_tot[:, 1] > 0) & (N_tot[:, 0] > 0)
    n_strata_used = int(ok.sum())
    base_meta = dict(
        strata_used=n_strata_used,
        strata=len(strata),
        fires=int(len(sub)),
        n_big=int((a_idx == 1).sum()),
        n_quiet=int((a_idx == 0).sum()),
        days=int(n_days),
    )
    if not ok.any():
        return dict(
            diff=np.nan, se=np.nan, t=np.nan, p=np.nan, lo95=np.nan, hi95=np.nan, mde=np.nan,
            max_influence=np.nan, G=0, df=0, status='NOT_SHOWN', **base_meta,
        )

    with np.errstate(invalid='ignore', divide='ignore'):
        ma = S_tot[ok, 1] / N_tot[ok, 1]
        md = S_tot[ok, 0] / N_tot[ok, 0]
        w = 2.0 * N_tot[ok, 1] * N_tot[ok, 0] / (N_tot[ok, 1] + N_tot[ok, 0])
    obs = float(np.sum(w * (ma - md)) / np.sum(w))

    G_eff = min(G, n_days // 5) if adaptive_G else min(G, n_days)
    if G_eff < 2:
        return dict(
            diff=obs, se=np.nan, t=np.nan, p=np.nan, lo95=np.nan, hi95=np.nan, mde=np.nan,
            max_influence=np.nan, G=int(G_eff), df=0, status='uncalibrated, no p', **base_meta,
        )

    blocks = _jackknife_blocks(n_days, G_eff, first_block_len=first_block_len)
    S_blk = np.stack([S[:, :, b].sum(axis=2) for b in blocks], axis=2)
    N_blk = np.stack([N[:, :, b].sum(axis=2) for b in blocks], axis=2)
    S_loo = S_tot[:, :, None] - S_blk
    N_loo = N_tot[:, :, None] - N_blk
    N1 = N_loo[:, 1, :]
    N0 = N_loo[:, 0, :]
    S1 = S_loo[:, 1, :]
    S0 = S_loo[:, 0, :]
    ok_g = (N1 > 0) & (N0 > 0)
    with np.errstate(invalid='ignore', divide='ignore'):
        w_g = np.where(ok_g, 2.0 * N1 * N0 / (N1 + N0), 0.0)
        diff_g = np.where(ok_g, S1 / N1 - S0 / N0, 0.0)
    num = np.sum(w_g * diff_g, axis=0)
    den = np.sum(w_g, axis=0)
    with np.errstate(invalid='ignore', divide='ignore'):
        T_loo = np.where(den > 0, num / den, np.nan)

    if np.any(~np.isfinite(T_loo)):
        return dict(
            diff=np.nan, se=np.nan, t=np.nan, p=np.nan, lo95=np.nan, hi95=np.nan, mde=np.nan,
            max_influence=np.nan, G=int(G_eff), df=int(G_eff - 1), status='NOT_SHOWN', **base_meta,
        )

    T_mean = float(np.mean(T_loo))
    V = ((G_eff - 1.0) / G_eff) * float(np.sum((T_loo - T_mean) ** 2))
    se = float(np.sqrt(V))
    if not np.isfinite(se) or se == 0.0:
        return dict(
            diff=np.nan, se=np.nan, t=np.nan, p=np.nan, lo95=np.nan, hi95=np.nan, mde=np.nan,
            max_influence=np.nan, G=int(G_eff), df=int(G_eff - 1), status='NOT_SHOWN', **base_meta,
        )

    if G_eff < 8:
        return dict(
            diff=obs, se=se, t=np.nan, p=np.nan, lo95=np.nan, hi95=np.nan, mde=np.nan,
            max_influence=float(np.max(np.abs(T_loo - obs)) / se),
            G=int(G_eff), df=int(G_eff - 1), status='uncalibrated, no p', **base_meta,
        )

    df_t = G_eff - 1
    t_stat = obs / se
    p = float(2.0 * scipy_stats.t.sf(abs(t_stat), df=df_t))
    t_crit = float(scipy_stats.t.ppf(0.975, df=df_t))
    t_80 = float(scipy_stats.t.ppf(0.80, df=df_t))
    lo95 = obs - t_crit * se
    hi95 = obs + t_crit * se
    mde = (t_crit + t_80) * se
    max_inf = float(np.max(np.abs(T_loo - obs)) / se)
    return dict(
        diff=obs, se=se, t=t_stat, p=p, lo95=lo95, hi95=hi95, mde=mde,
        max_influence=max_inf, G=int(G_eff), df=int(df_t), status='OK', **base_meta,
    )


def sim_y(d_idx, n_fires, n_days, phi, share, seed):
    """J171 synthetic DGP: y_i = a_{d(i)} + e_i, e_i ~ t(4), a_t AR(1) with day variance share."""
    rng = np.random.default_rng(seed)
    e = rng.standard_t(4, size=n_fires)  # Var(e) = 2.0
    sig_a = np.sqrt(2.0 * share / (1.0 - share))
    a = np.empty(n_days, dtype=np.float64)
    a[0] = sig_a * rng.standard_normal()
    innov_sd = sig_a * np.sqrt(max(0.0, 1.0 - phi * phi))
    for t in range(1, n_days):
        a[t] = phi * a[t - 1] + innov_sd * rng.standard_normal()
    return a[d_idx] + e


def run_dry(m, meta):
    """Section 7 A-D dry run: counts and coverage only, zero dollar columns touched."""
    sc = m[m['scored']]
    no_fc = m[~m['scored']]
    strata_counts = sc.groupby('stratum')['arm'].agg(lambda x: x.nunique())
    strata_both = int((strata_counts == 2).sum())
    strata_total = int(m['stratum'].nunique())
    strata_scored_total = int(sc['stratum'].nunique())

    # Stratum BIG/QUIET table summary
    st_tab = sc.groupby('stratum').agg(
        n=('arm', 'size'),
        n_big=('arm', lambda x: int((x == 1).sum())),
        n_quiet=('arm', lambda x: int((x == 0).sum())),
    )

    out = {
        'population': {
            'raw_ua_build': meta['n_raw_ua'],
            'after_demote_dir_date': meta['n_after_demote_dir_date'],
            'after_16_17_drop': meta['n_after_16_17_drop'],
            'after_0930_0934_drop': meta['n_after_0930_0934_drop'],
            'blind_count': meta['n_blind'],
            'by_session': m['session'].value_counts().to_dict(),
            'by_family': m['strategy_family'].value_counts().to_dict(),
            'by_origin': m['origin_status'].value_counts().to_dict(),
            'by_month': m['month'].value_counts().sort_index().to_dict(),
        },
        'forecast_coverage': {
            'total_fires': int(len(m)),
            'matched_event_120m': int(m['has_event_match'].sum()),
            'scored_ref_ge_30': int(len(sc)),
            'no_forecast': int(len(no_fc)),
            'no_forecast_no_event': int((~m['has_event_match']).sum()),
            'no_forecast_ref_lt_30': int((m['has_event_match'] & ~m['scored']).sum()),
            'by_session_scored': sc['session'].value_counts().to_dict(),
            'age_min_quantiles': {
                k: round(float(sc['age_min'].quantile(q)), 2)
                for k, q in (('p0', 0.0), ('p25', 0.25), ('p50', 0.50), ('p75', 0.75), ('p95', 0.95), ('p100', 1.0))
            },
            'fold_2026_only': bool((sc['ev_fold'].astype(str) == '2026').all()),
            'fold_2026_td_range': f"{meta['fold2026_td_min']}..{meta['fold2026_td_max']}",
            'eid_td_mismatches': meta['eid_td_mismatches'],
            'eid_sess_mismatches': meta['eid_sess_mismatches'],
            'missing_t5a_outside_struct': meta['n_missing_t5a_outside_struct'],
        },
        'pct_hour_dist': {
            'n_big': int((sc['arm'] == 1).sum()),
            'n_quiet': int((sc['arm'] == 0).sum()),
            'big_share': round(float((sc['arm'] == 1).mean()), 4),
            'quantiles': {k: round(float(sc['pct_hour'].quantile(q)), 4) for k, q in (('p10', 0.1), ('p25', 0.25), ('p50', 0.5), ('p75', 0.75), ('p90', 0.9))},
        },
        'pct60_dist': {
            'n_valid': int(sc['pct60'].notna().sum()),
            'big_share': round(float((sc.loc[sc['pct60'].notna(), 'pct60'] >= 0.5).mean()), 4),
            'quantiles': {k: round(float(sc['pct60'].dropna().quantile(q)), 4) for k, q in (('p10', 0.1), ('p25', 0.25), ('p50', 0.5), ('p75', 0.75), ('p90', 0.9))},
        },
        'strata': {
            'total_strata_all_fires': strata_total,
            'total_strata_scored': strata_scored_total,
            'strata_with_both_arms': strata_both,
            'fires_in_both_arm_strata': int(st_tab[(st_tab['n_big'] > 0) & (st_tab['n_quiet'] > 0)]['n'].sum()),
            'median_fires_per_both_arm_stratum': int(st_tab[(st_tab['n_big'] > 0) & (st_tab['n_quiet'] > 0)]['n'].median()),
            'min_big_in_both_arm': int(st_tab[(st_tab['n_big'] > 0) & (st_tab['n_quiet'] > 0)]['n_big'].min()),
            'min_quiet_in_both_arm': int(st_tab[(st_tab['n_big'] > 0) & (st_tab['n_quiet'] > 0)]['n_quiet'].min()),
        },
        'causality_asserts': 'PASSED',
    }
    print(json.dumps(out, indent=2))
    return out


def run_calibrate(m):
    """Section 8 D: 9 grid cells + 3 stress cells x 1,000 fresh seeds, delete-a-block jackknife G=20, plus planted-shift power."""
    _assert_worktree_path(OUT_CAL)
    sc = m[m['scored']].copy().reset_index(drop=True)
    days = np.array(sorted(sc['sd'].unique()))
    di = {d: i for i, d in enumerate(days)}
    strata = sorted(sc['stratum'].unique())
    si = {s: i for i, s in enumerate(strata)}

    n_fires = len(sc)
    n_days = len(days)
    n_strata = len(strata)
    if (n_fires, n_days, n_strata) != (9276, 101, 886):
        raise RuntimeError(f'Population mismatch: got ({n_fires}, {n_days}, {n_strata}), expected (9276, 101, 886)')

    look_id = C.log_look(
        'setup_size_forecast',
        'J172 jackknife calibration (synthetic outcomes)',
        'selftest',
        tests=0,
        extra={'family': FAMILY, 'prereg': PREREG_REL},
    )

    s_idx = sc['stratum'].map(si).to_numpy(int)
    a_idx = sc['arm'].to_numpy(int)
    d_idx = sc['sd'].map(di).to_numpy(int)
    is_cont = (sc['strategy_family'] == 'CONTINUATION').to_numpy(bool)

    G = JK_G
    df_t = G - 1
    t_crit = float(scipy_stats.t.ppf(0.975, df=df_t))
    blocks = _jackknife_blocks(n_days, G)
    B_mat = np.zeros((n_days, G), dtype=np.float64)
    for g, b in enumerate(blocks):
        B_mat[b, g] = 1.0

    # Pre-build N tensor (constant across all synthetic outcomes)
    N_tensor = np.zeros((n_strata, 2, n_days), dtype=np.float64)
    np.add.at(N_tensor, (s_idx, a_idx, d_idx), 1.0)
    N_tot = N_tensor.sum(axis=2)
    with np.errstate(invalid='ignore', divide='ignore'):
        w_obs = 2.0 * N_tot[:, 1] * N_tot[:, 0] / (N_tot[:, 1] + N_tot[:, 0])
    ok_obs = (N_tot[:, 1] > 0) & (N_tot[:, 0] > 0)
    w_obs_ok = w_obs[ok_obs]
    w_obs_sum = float(np.sum(w_obs_ok))

    N_blk = (N_tensor.reshape(n_strata * 2, n_days) @ B_mat).reshape(n_strata, 2, G)
    N_loo = N_tot[:, :, None] - N_blk
    N1 = N_loo[:, 1, :]
    N0 = N_loo[:, 0, :]
    ok_g = (N1 > 0) & (N0 > 0)
    with np.errstate(invalid='ignore', divide='ignore'):
        w_g = np.where(ok_g, 2.0 * N1 * N0 / (N1 + N0), 0.0)
    den_g = np.sum(w_g, axis=0)
    assert np.all(den_g > 0), 'Undefined jackknife block in calibration population'

    def eval_y_jk(y):
        S = np.zeros((n_strata, 2, n_days), dtype=np.float64)
        np.add.at(S, (s_idx, a_idx, d_idx), y)
        S_tot = S.sum(axis=2)
        ma = S_tot[ok_obs, 1] / N_tot[ok_obs, 1]
        md = S_tot[ok_obs, 0] / N_tot[ok_obs, 0]
        obs = float(np.sum(w_obs_ok * (ma - md)) / w_obs_sum)

        S_blk = (S.reshape(n_strata * 2, n_days) @ B_mat).reshape(n_strata, 2, G)
        S_loo = S_tot[:, :, None] - S_blk
        with np.errstate(invalid='ignore', divide='ignore'):
            diff_g = np.where(ok_g, S_loo[:, 1, :] / N1 - S_loo[:, 0, :] / N0, 0.0)
        T_loo = np.sum(w_g * diff_g, axis=0) / den_g
        T_mean = float(np.mean(T_loo))
        se = float(np.sqrt(((G - 1.0) / G) * float(np.sum((T_loo - T_mean) ** 2))))
        if not np.isfinite(se) or se == 0.0:
            return np.nan, obs, se
        t_stat = obs / se
        p = float(2.0 * scipy_stats.t.sf(abs(t_stat), df=df_t))
        return p, obs, se

    def sim_stress(k, seed):
        rng = np.random.default_rng(seed)
        e = rng.standard_t(4, size=n_fires)
        if k in (1, 2):
            phi, share = 0.5, 0.05
        else:
            phi, share = 0.8, 0.10
        sig_a = np.sqrt(2.0 * share / (1.0 - share))
        a = np.empty(n_days, dtype=np.float64)
        a[0] = sig_a * rng.standard_normal()
        innov_sd = sig_a * np.sqrt(max(0.0, 1.0 - phi * phi))
        for t in range(1, n_days):
            a[t] = phi * a[t - 1] + innov_sd * rng.standard_normal()
        if k == 1:
            z_s = rng.standard_normal(n_strata)
            return a[d_idx] + e * np.exp(0.7 * z_s[s_idx])
        if k == 2:
            var_base = 2.0 / (1.0 - share)
            sd_u = np.sqrt((0.10 / 0.90) * var_base)
            u = sd_u * rng.standard_normal((n_strata, n_days))
            return a[d_idx] + u[s_idx, d_idx] + e
        # k == 3: day effect sign-flipped for CONTINUATION fires
        return np.where(is_cont, -a[d_idx], a[d_idx]) + e

    cells = {}
    for phi in CALIB_PHIS:
        for share in CALIB_SHARES:
            rej = 0
            for s in range(CALIB_SEEDS):
                seed = 3_000_000 + int(round(phi * 100)) * 10000 + int(round(share * 1000)) * 1000 + s
                y = sim_y(d_idx, n_fires, n_days, phi, share, seed)
                p, _, _ = eval_y_jk(y)
                if np.isfinite(p) and p < 0.05:
                    rej += 1
            key = f'phi={phi}_share={share:.2f}'
            cells[key] = rej

    stress_names = {
        1: 'stress1_heteroskedastic_phi0.5_share0.05',
        2: 'stress2_stratum_session_phi0.5_share0.05',
        3: 'stress3_cont_signflip_phi0.8_share0.10',
    }
    for k in (1, 2, 3):
        rej = 0
        for s in range(CALIB_SEEDS):
            seed = 4_000_000 + 10_000 * k + s
            y = sim_stress(k, seed)
            p, _, _ = eval_y_jk(y)
            if np.isfinite(p) and p < 0.05:
                rej += 1
        cells[stress_names[k]] = rej

    all_ok = all(v <= CALIB_MAX_REJ for v in cells.values())
    conservative_cells = [k for k, v in cells.items() if v < 30]
    verdict = 'ACCEPT' if all_ok else 'REJECT'

    # Planted-shift power in phi=0.5, share=0.05 cell (fresh seeds 3,000,000 + ...)
    sd_y_05 = float(np.sqrt(2.0 / (1.0 - 0.05)))
    power = {}
    for delta in POWER_DELTAS:
        rej = 0
        for s in range(CALIB_SEEDS):
            seed = 3_000_000 + 50 * 10000 + 50 * 1000 + s
            y = sim_y(d_idx, n_fires, n_days, 0.5, 0.05, seed) + (delta * sd_y_05) * (a_idx == 1)
            p, _, _ = eval_y_jk(y)
            if np.isfinite(p) and p < 0.05:
                rej += 1
        power[f'delta={delta:.2f}sd'] = {'rejections': rej, 'seeds': CALIB_SEEDS, 'power': round(rej / CALIB_SEEDS, 4)}

    res = {
        'look_id': look_id,
        'method': 'jackknife_G20',
        'G': G,
        'df': df_t,
        't_crit_0975': round(t_crit, 6),
        'seeds_per_cell': CALIB_SEEDS,
        'max_rejections_allowed': CALIB_MAX_REJ,
        'verdict': verdict,
        'calibration_passed': all_ok,
        'cells': cells,
        'conservative_cells_lt_30': conservative_cells,
        'power_phi0.5_share0.05': power,
    }
    os.makedirs(C.OUT, exist_ok=True)
    with open(OUT_CAL, 'w') as fh:
        json.dump(res, fh, indent=2)
    print(json.dumps(res, indent=2))
    print('wrote', OUT_CAL)
    return res


def run_b0_replay(stand_down_ids, reason_label='GUARD_SIZE_FORECAST'):
    """Run UA.build's verified live-like engine (J146 + live L1 gate) with one additional stand-down."""
    sys.path.insert(0, os.path.join(C.ROOT, 'scripts', 'fire_sim'))
    import unified_account as UA
    import ovn_orderflow_full_review as OVN
    import j146_ovn_combined_replay as J146
    import setup_capture_landing as SCL

    fires, all_days, us, bm, scm = OVN.load_fire_sim_universe(window_end='2026-12-01', allow_forward=True)
    ctx_b0 = J146.live_like_context_from_universe({'fires': fires, 'all_days': all_days, 'us': us, 'bm': bm, 'scm': scm})
    fires = ctx_b0['fires']
    l1_on = UA._live_flag('SIM1_EXPANSION_FADE_GATE')
    l1_mask = np.zeros(len(fires), dtype=bool)
    if l1_on:
        import setup_capture_arming as SCA
        ctx = SCL.load_causal_tables(forward_cutoff=None)
        ds = pd.DataFrame({'eff_session_date': sorted(fires['eff_session_date'].astype(str).unique()),
                           't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
        tagged = SCA.tag_fires_causal(fires, ctx, ds)
        l1_mask = SCA.live_l1_gate_stand_down(tagged)

    extra_mask = fires['id'].isin(stand_down_ids).to_numpy(dtype=bool)
    combined_mask = l1_mask | extra_mask
    combined_reason = np.where(l1_mask, 'GUARD_EXPANSION_FADE', reason_label)
    res = J146.run_live_like_book(ctx_b0, stand_down_mask=combined_mask, stand_down_reason=combined_reason)
    return res, fires, all_days


def run_tests(m):
    """Unit tests on SYNTHETIC labels only (never reads real setup dollars by arm)."""
    print('Running unit tests...')

    # 1. Causality asserts (already checked in load_population_and_forecasts, verify explicitly)
    sc = m[m['scored']]
    assert (sc['t_ev'] <= sc['t_floor']).all()
    assert (sc['ev_td'] == sc['sd']).all()
    assert ((sc['age_min'] >= 0) & (sc['age_min'] <= MAX_AGE_MIN)).all()
    assert (sc['ev_fold'].astype(str) == '2026').all()
    assert (sc['ref_max_td'].astype(str) < sc['sd'].astype(str)).all()
    print('  [PASS] Causality asserts: decision_ts <= floor(fired_at), same trade_date, <=120m, fold 2026, ref < fire date.')

    # 2. Stratified statistic parity vs t4_judge.stratified on synthetic outcomes
    rng = np.random.default_rng(42)
    syn = sc[['stratum', 'arm', 'sd']].copy().reset_index(drop=True)
    syn['agree'] = syn['arm'].astype(int)
    syn['usd'] = rng.normal(0.0, 50.0, size=len(syn))
    ref = T4.stratified(syn, col='usd', n=200, seed=C.SEED)
    fast = stratified_stat(syn, 'usd', n_boot=200, seed=C.SEED)
    assert abs(ref['diff'] - fast['diff']) < 1e-10, f"diff mismatch: {ref['diff']} vs {fast['diff']}"
    assert ref['strata_used'] == fast['strata_used']
    print(f"  [PASS] Stratified parity vs t4_judge: diff={fast['diff']:.6f} (|delta|={abs(ref['diff'] - fast['diff']):.2e}), strata_used={fast['strata_used']}.")

    # 3. Planted BIG-minus-QUIET difference detection on synthetic outcomes (jackknife_stat)
    syn_pos = syn.copy()
    syn_pos['usd'] = syn_pos['usd'] + 20.0 * (syn_pos['agree'] == 1)
    r_pos = jackknife_stat(syn_pos, 'usd')
    assert r_pos['diff'] > 0 and r_pos['p'] < 0.05, f"Expected positive detection, got {r_pos}"

    syn_neg = syn.copy()
    syn_neg['usd'] = syn_neg['usd'] - 20.0 * (syn_neg['agree'] == 1)
    r_neg = jackknife_stat(syn_neg, 'usd')
    assert r_neg['diff'] < 0 and r_neg['p'] < 0.05, f"Expected negative detection, got {r_neg}"
    print(f"  [PASS] Synthetic planted shift (jackknife): +20 -> diff={r_pos['diff']:.2f} (p={r_pos['p']:.4e}); -20 -> diff={r_neg['diff']:.2f} (p={r_neg['p']:.4e}).")

    # 3b. Section 8 D Opus reference check (seeds 550000-550002 on 9276/101/886 population)
    sc_idx = sc.reset_index(drop=True)
    days_ref = np.array(sorted(sc_idx['sd'].unique()))
    strata_ref = sorted(sc_idx['stratum'].unique())
    assert (len(sc_idx), len(days_ref), len(strata_ref)) == (9276, 101, 886), (
        f"Population mismatch: {(len(sc_idx), len(days_ref), len(strata_ref))} != (9276, 101, 886)"
    )
    di_ref = {d: i for i, d in enumerate(days_ref)}
    d_idx_ref = sc_idx['sd'].map(di_ref).to_numpy(int)

    print('  Opus Section 8 reference check (sim_y(0.5, 0.05, seed), jackknife G=20):')
    print('    seed   | ours_T       | opus_T       | ours_SE      | opus_SE      | ours_p       | opus_p       | max_diff')
    max_abs_diff = 0.0
    for seed, (opus_t, opus_se, opus_p) in OPUS_JK_REF.items():
        syn_ref = sc_idx[['stratum', 'arm', 'sd']].copy()
        syn_ref['y_syn'] = sim_y(d_idx_ref, len(sc_idx), len(days_ref), 0.5, 0.05, seed)
        jk = jackknife_stat(syn_ref, 'y_syn')
        d_t = abs(jk['diff'] - opus_t)
        d_se = abs(jk['se'] - opus_se)
        d_p = abs(jk['p'] - opus_p)
        row_max = max(d_t, d_se, d_p)
        max_abs_diff = max(max_abs_diff, row_max)
        print(f"    {seed} | {jk['diff']:12.10f} | {opus_t:12.10f} | {jk['se']:12.10f} | {opus_se:12.10f} | {jk['p']:12.10f} | {opus_p:12.10f} | {row_max:.2e}")
    assert max_abs_diff < 1e-8, f"Opus reference check failed: max_abs_diff={max_abs_diff:.2e} >= 1e-8"
    print(f"  [PASS] Opus reference check: max_abs_diff={max_abs_diff:.2e} (< 1e-8).")

    # 4. B0-replay stand-down identities (synthetic labels only)
    f_ua, _ = _build_base_fires()
    res_empty, fires_b0, _ = run_b0_replay(set())
    assert len(fires_b0) == len(f_ua)
    assert (res_empty['taken'] == f_ua['taken'].to_numpy(bool)).all(), 'Empty stand-down taken != UA.build'
    assert (res_empty['reasons'].astype(str) == f_ua['b0_reason'].astype(str).to_numpy()).all(), 'Empty stand-down reasons != UA.build'
    assert np.allclose(res_empty['eff_pnl'], f_ua['pnl_unified'].to_numpy(float)), 'Empty stand-down eff_pnl != UA.build'

    # Dummy label: pick first 5 TAKEN fires (from base UA, no forecast read)
    taken_ids = set(f_ua.loc[f_ua['taken'], 'id'].head(5).astype(int).tolist())
    res_dummy, _, _ = run_b0_replay(taken_ids, reason_label='GUARD_SIZE_FORECAST')
    idx_dummy = fires_b0['id'].isin(taken_ids).to_numpy(bool)
    assert not res_dummy['taken'][idx_dummy].any(), 'Dummy stand-down fires must not be taken'
    assert (res_dummy['reasons'][idx_dummy] == 'GUARD_SIZE_FORECAST').all(), 'Dummy stand-down fires must get GUARD_SIZE_FORECAST'
    print(f"  [PASS] B0 replay identities: empty stand-down == UA.build ({len(fires_b0)} fires); dummy 5-fire stand-down removed all 5 with GUARD_SIZE_FORECAST.")


def _b0_book_summary(res, fires, all_days, block=5, seed=C.SEED):
    daily = pd.Series(res['eff_pnl']).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)
    vals = daily.to_numpy(float)
    eq = np.cumsum(vals)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    max_dd = float(np.max(peak - eq)) if len(eq) else 0.0
    worst_day = float(np.min(vals)) if len(vals) else 0.0
    total_pnl = float(np.sum(vals))
    W = _block_weights(len(all_days), C.N_BOOT, block, seed)
    boot_totals = W @ vals
    return {
        'total_pnl': round(total_pnl, 2),
        'trades': int(np.sum(res['taken'])),
        'max_drawdown': round(max_dd, 2),
        'worst_day': round(worst_day, 2),
        'ci95_total': [round(float(np.quantile(boot_totals, 0.025)), 2), round(float(np.quantile(boot_totals, 0.975)), 2)],
        'reason_counts': pd.Series(res['reasons']).value_counts().to_dict(),
    }


def run_look(m, meta):
    """Section 7 K: requires Status: FROZEN and --i-am-claude; logs tests=1 FIRST before reading any dollars."""
    _assert_worktree_path(OUT_LOOK)
    with open(PREREG_PATH, encoding='utf-8') as fh:
        lines = [ln.strip() for ln in fh.readlines()[:15]]
    if not any(ln.startswith('Status: FROZEN') for ln in lines):
        sys.exit(f'Refusing --look: {PREREG_REL} does not have a line starting with "Status: FROZEN"')
    if not os.path.exists(OUT_CAL):
        sys.exit(f'Refusing --look: missing calibration file {OUT_CAL}; run --calibrate first')

    cal = json.load(open(OUT_CAL))
    cal_passed = bool(cal.get('calibration_passed') and cal.get('verdict') == 'ACCEPT' and cal.get('method') == 'jackknife_G20')
    if not cal_passed:
        sys.exit(f"Refusing --look: calibration in {OUT_CAL} is not ACCEPT with method='jackknife_G20' (got verdict={cal.get('verdict')}, method={cal.get('method')})")
    L_b0 = 5  # Section 8 C: combined B0 replay keeps its 5-day MBB (a daily series)

    # Log tests=1 BEFORE reading any dollar column (Section 7 K)
    look_id = C.log_look(
        'setup_size_forecast',
        'Row 241 historical test: T5A move-size forecast vs setup fires',
        WINDOW,
        tests=1,
        extra={'family': FAMILY, 'prereg': PREREG_REL},
    )

    m = m.copy()
    m['usd'] = m['pnl'].astype(float)
    m['usd_per_pt'] = m['usd'] / m['risk_pts'].where(m['risk_pts'] > 0)
    sc = m[m['scored']].copy()

    # Tag causal va_ib_regime for Section 7 H(6)
    sys.path.insert(0, os.path.join(C.ROOT, 'scripts', 'fire_sim'))
    import setup_capture_landing as SCL
    import setup_capture_arming as SCA
    ctx = SCL.load_causal_tables(forward_cutoff=None)
    ds = pd.DataFrame({'eff_session_date': sorted(sc['eff_session_date'].astype(str).unique()),
                       't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
    sc_tagged = SCA.tag_fires_causal(sc, ctx, ds)
    sc['va_ib_regime'] = sc_tagged['va_ib_regime'].to_numpy()

    primary = jackknife_stat(sc, 'usd')
    primary_mbb_5d = stratified_stat(sc, 'usd', block=5, n_boot=C.N_BOOT, seed=C.SEED)
    primary_mbb_5d['label'] = 'miscalibrated, look 765'
    primary_jk_G25 = jackknife_stat(sc, 'usd', G=25, adaptive_G=False)
    primary_jk_shifted_G20 = jackknife_stat(sc, 'usd', G=20, adaptive_G=False, first_block_len=8)
    med_adr20 = float(sc['adr20'].median())
    mde_usd = primary['mde']
    mde_adr20 = mde_usd / (med_adr20 * 2.0) if np.isfinite(mde_usd) and med_adr20 > 0 else np.nan
    powered_null = bool(np.isfinite(mde_usd) and mde_usd <= 0.015 * med_adr20 * 2.0)

    # Month-stratified & raw per-fire arm means (Section 7 E & G)
    big_df = sc[sc['arm'] == 1]
    qui_df = sc[sc['arm'] == 0]
    raw_arm_means = {'BIG': float(big_df['usd'].mean()), 'QUIET': float(qui_df['usd'].mean())}

    # Month-stratified per-fire arm means (equal-fire-weighted across months or harmonic? Section 7 E: "Arm means are per fire (sum / N, hr-062), month-stratified where stated, never day-weighted.")
    # In the month-stratified PRIMARY population, per-fire mean of each arm:
    skip_arm_name = 'QUIET' if primary['diff'] > 0 else 'BIG'
    skip_arm_mean = raw_arm_means[skip_arm_name]

    # Section 7 G classification + combined B0 replay
    separates = bool(cal_passed and primary.get('status') == 'OK' and np.isfinite(primary['p']) and primary['p'] < 0.05)
    stand_down_arm = 0 if primary['diff'] > 0 else 1
    stand_down_ids = set(sc.loc[sc['arm'] == stand_down_arm, 'id'].astype(int).tolist()) if separates else set()

    res_base, fires_b0, all_days_b0 = run_b0_replay(set())
    b0_base = _b0_book_summary(res_base, fires_b0, all_days_b0, block=L_b0, seed=C.SEED)
    if separates:
        res_rule, _, _ = run_b0_replay(stand_down_ids, reason_label='GUARD_SIZE_FORECAST')
        b0_rule = _b0_book_summary(res_rule, fires_b0, all_days_b0, block=L_b0, seed=C.SEED)
        b0_improves = bool(b0_rule['total_pnl'] > b0_base['total_pnl'])
        overlap = pd.Series(res_base['reasons'][fires_b0['id'].isin(stand_down_ids).to_numpy()]).value_counts().to_dict()
    else:
        b0_rule = b0_base
        b0_improves = False
        overlap = {}

    if not cal_passed:
        verdict = 'CALIBRATION_FAILED'
    elif not separates:
        verdict = 'NOT_SHOWN'
    elif (skip_arm_mean < 0) and b0_improves:
        verdict = 'ACTIONABLE'
    else:
        verdict = 'SEPARATES'

    # Additional reported items (Section 3, 7 H & 8 C)
    sc['arm_pct60'] = np.where(sc['pct60'].notna(), np.where(sc['pct60'] >= 0.5, 1.0, 0.0), np.nan)
    sc['arm_base'] = np.where(sc['pct_base'].notna(), np.where(sc['pct_base'] >= 0.5, 1.0, 0.0), np.nan)
    sc['arm_oracle'] = np.where(sc['pct_oracle'].notna(), np.where(sc['pct_oracle'] >= 0.5, 1.0, 0.0), np.nan)
    sc['arm_pts'] = np.where(sc['pct_pts'].notna(), np.where(sc['pct_pts'] >= 0.5, 1.0, 0.0), np.nan)
    sc['arm_placebo'] = np.where(sc['pct_placebo'].notna(), np.where(sc['pct_placebo'] >= 0.5, 1.0, 0.0), np.nan)

    placebo_res = jackknife_stat(sc, 'usd', arm_col='arm_placebo')
    day_effect_flag = bool(
        np.isfinite(placebo_res['diff'])
        and np.isfinite(primary['diff'])
        and np.sign(placebo_res['diff']) == np.sign(primary['diff'])
        and abs(placebo_res['diff']) >= (2.0 / 3.0) * abs(primary['diff'])
    )

    sc['pct_tercile'] = pd.qcut(sc['pct_hour'], 3, labels=['low', 'mid', 'high'])
    sc['age_tercile'] = pd.qcut(sc['age_min'].rank(method='first'), 3, labels=['t1_fresh', 't2_mid', 't3_old'])

    res = {
        'look_id': look_id,
        'window': WINDOW,
        'method': 'jackknife_G20',
        'calibration_passed': cal_passed,
        'verdict': verdict,
        'primary': primary,
        'primary_sensitivity': {
            'mbb_5d': primary_mbb_5d,
            'jk_G25': primary_jk_G25,
            'jk_shifted_G20_first8': primary_jk_shifted_G20,
            'max_influence': primary['max_influence'],
        },
        'mde': {
            'mde_usd': round(mde_usd, 2) if np.isfinite(mde_usd) else None,
            'median_adr20': round(med_adr20, 2),
            'mde_adr20_units': round(mde_adr20, 5) if np.isfinite(mde_adr20) else None,
            'powered_null_threshold_usd': round(0.015 * med_adr20 * 2.0, 2),
            'meets_co025_powered_null': powered_null,
        },
        'raw_arm_means': raw_arm_means,
        'raw_split': C.diff_ci((big_df['usd'], big_df['sd'], None), (qui_df['usd'], qui_df['sd'], None), block=L_b0),
        'no_month_strata': jackknife_stat(sc, 'usd', stratum_col='stratum_nomonth'),
        'by_strategy_family': {
            str(k): jackknife_stat(g, 'usd')
            for k, g in sc.groupby('strategy_family')
        },
        'by_session': {
            str(k): jackknife_stat(g, 'usd')
            for k, g in sc.groupby('session')
        },
        'by_origin': {
            str(k): jackknife_stat(g, 'usd')
            for k, g in sc.groupby('origin_status')
        },
        'halves_hr061': {
            'to_1010': jackknife_stat(sc[sc['sd'] <= '2026-10-10'], 'usd'),
            'from_1013': jackknife_stat(sc[sc['sd'] >= '2026-10-13'], 'usd'),
        },
        'pct_hour_terciles': {
            str(k): {'n': int(len(g)), 'mean_usd': float(g['usd'].mean())}
            for k, g in sc.groupby('pct_tercile', observed=False)
        },
        'top5_day_share': {
            'BIG': C.top5_share(big_df, 'usd', date_col='sd'),
            'QUIET': C.top5_share(qui_df, 'usd', date_col='sd'),
        },
        'usd_per_pt_risk': jackknife_stat(sc.dropna(subset=['usd_per_pt']), 'usd_per_pt'),
        'pooled_pct60': jackknife_stat(sc, 'usd', arm_col='arm_pct60'),
        'H1_pred_base': jackknife_stat(sc, 'usd', arm_col='arm_base'),
        'H2_day_placebo': placebo_res,
        'H2_day_effect_flag': day_effect_flag,
        'H2_within_prev_maj': jackknife_stat(sc, 'usd', stratum_col='stratum_prevmaj'),
        'H3_oracle': jackknife_stat(sc, 'usd', arm_col='arm_oracle'),
        'H4_age_terciles': {
            str(k): jackknife_stat(g, 'usd')
            for k, g in sc.groupby('age_tercile', observed=False)
        },
        'H4_age_le_30m': jackknife_stat(sc[sc['age_min'] <= 30.0], 'usd'),
        'H5_fill_rate': {
            'BIG': float(big_df['filled_LIVE'].fillna(False).astype(bool).mean()),
            'QUIET': float(qui_df['filled_LIVE'].fillna(False).astype(bool).mean()),
        },
        'H5_filled_only': jackknife_stat(sc[sc['filled_LIVE'].fillna(False).astype(bool)], 'usd'),
        'H6_no_guard_exp_fade': jackknife_stat(sc[sc['b0_reason'] != 'GUARD_EXPANSION_FADE'], 'usd'),
        'H6_by_va_ib_regime': {
            str(k): jackknife_stat(g, 'usd')
            for k, g in sc.groupby('va_ib_regime')
        },
        'H7_b0_taken_subset': jackknife_stat(sc[sc['b0_reason'].isin(['TAKEN', 'EXEMPT_FROZEN'])], 'usd'),
        'H8_by_month': {
            str(k): jackknife_stat(g, 'usd')
            for k, g in sc.groupby('month')
        },
        'H8_monthly_mix': {
            str(k): g['setup_type'].value_counts().head(5).to_dict()
            for k, g in sc.groupby('month')
        },
        'H8_big_share_month_session': {
            f'{mo}|{sess}': round(float((g['arm'] == 1).mean()), 4)
            for (mo, sess), g in sc.groupby(['month', 'session'])
        },
        'H9_points_version': jackknife_stat(sc, 'usd', arm_col='arm_pts'),
        'G_b0_replay_base': b0_base,
        'G_b0_replay_with_rule': b0_rule,
        'G_b0_improves': b0_improves,
        'G_stand_down_arm': skip_arm_name if separates else None,
        'G_stand_down_count': len(stand_down_ids),
        'G_overlap_with_base_reasons': overlap,
    }

    os.makedirs(C.OUT, exist_ok=True)
    with open(OUT_LOOK, 'w') as fh:
        json.dump(res, fh, indent=2, default=float)
    print('wrote', OUT_LOOK, 'look', look_id, 'verdict', verdict)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--calibrate', action='store_true')
    ap.add_argument('--test', action='store_true')
    ap.add_argument('--look', action='store_true')
    ap.add_argument('--i-am-claude', action='store_true')
    args = ap.parse_args()

    if not any((args.dry, args.calibrate, args.test, args.look)):
        ap.error('Specify one of --dry, --calibrate, --test, or --look --i-am-claude')

    if args.look and not args.i_am_claude:
        sys.exit('Refusing --look without --i-am-claude (Hydrogen must never run --look).')

    m, meta, _, _ = load_population_and_forecasts()
    if args.dry:
        run_dry(m, meta)
    if args.calibrate:
        run_calibrate(m)
    if args.test:
        run_tests(m)
    if args.look:
        run_look(m, meta)


if __name__ == '__main__':
    main()
