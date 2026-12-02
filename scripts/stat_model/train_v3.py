"""Statistical Edge Model v3: ONE all-hours model (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md incl. section 7; register row 237;
family stat_edge_model_v3_20261201). Reuses v2's fitting code (train_v2.run_folds, rank_ic, block_p, add_baselines; hr-022) without
changing train_v2 (the v2 forward shadow imports it). What v3 changes:
  - events at EVERY hour (no session filter; the only gaps are halts, labels cut at the first halt: halt_calendar.py, labels tag all_w040h120)
  - inputs = v2's 123 + the higher-timeframe and rolling inputs of features_htf.py (+ min_to_halt), frozen by --freeze
  - costs per row: entry slip by the fill's time, exit slip by the exit's time (7 K / S8)
  - firing score = market-state z (7 G): s / trailing-60-session sd of s among events in the same rv_60 decile (cut on training years);
    fires on the top 15 percent of |z| over the trailing 60 sessions; one position at a time. --arm raw_s = v2's raw |s| rule (reported)
  - Gate A = ET-hour-cell rank IC (p < 0.05); Gate B = beats the FORWARD random pool (7 A; next_tests/v2_gateb_audit.forward_pool), p < 0.10
  - FRESH split (7 B): v2's population = session tag GLOBEX and decision not 16:00-17:00 ET; everything else is fresh; fresh-events Gate A IC
    and Gate B gain are reported (and are PASS conditions on ES)
  - DRY (7 D): labels shuffled between permuted 5-day blocks WITHIN the same ET hour; plants on sign(delta_15) (+0.03 / +0.05) or sign(htf_ret_5d)
  - arms (7 I, NQ only): no_htf, no_htf_v2md, no_clock, rolling_only, raw_s
Usage:
  train_v3.py --freeze                          freeze the v3 feature lists (NQ, ES); no label read
  train_v3.py --rwcheck                         7 A random-walk check of the fire rule + Gate B (synthetic; no data)
  train_v3.py --root NQ --dry shuffle|plant|plant05|slowplant --seed N
  train_v3.py --root NQ --phase describe [--arm X]
  train_v3.py --root ES --phase skill           THE ES look (refused unless the NQ DRY is ACCEPTED: scratch/stat_model/v3/dry.json)"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'next_tests'))
import train_v2 as V  # noqa: E402
import v2_gateb_audit as GB  # noqa: E402  (the ONE forward-pool implementation)
from labels import fills  # noqa: E402

PREREG = 'docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md'
FAMILY = 'stat_edge_model_v3_20261201'
LABELS_TAG = 'all_w040h120'
OUT = os.path.join(V.SM, 'v3')
FRESH_SPLIT = 'v2 population = session GLOBEX and decision not in 16:00-17:00 ET; fresh = the rest'
CLOCK = ['msess', 'min_since_rth_open', 'dow', 'phase']
V2_MULTIDAY = ['d_week_open', 'd_month_open', 'd_pw_high', 'd_pw_low']
SESSION_ANCHORED = ['rv_sess', 'range_sess_adr', 'rvol_sess', 'cum_delta_sess', 'd_pd_rth_high', 'd_pd_rth_low', 'd_pd_rth_close', 'd_pd_poc',
                    'd_pd_vah', 'd_pd_val', 'd_ib_high', 'd_ib_low', 'ib_range_adr', 'd_on_high', 'd_on_low', 'on_range_adr', 'd_sess_high',
                    'd_sess_low', 'gap_adr', 'open_vs_prior_value', 'd_rth_open', 'd_sess_open', 'd_vwap_sess', 'z_vwap_sess', 'vwap_sess_slope_15',
                    'd_vwap_rth', 'z_vwap_rth', 'va_width_prior_adr', 'ext_beyond_ib', 'NQ_ret_sess', 'ES_ret_sess', 'ZN_ret_sess',
                    'self_minus_x_sess', 'msess', 'min_since_rth_open', 'phase', 'd_week_open', 'd_month_open', 'd_pw_high', 'd_pw_low']
EXCLUDE = V.EXCLUDE | {'v2pop', 'bar_ts'}
STATE = {'arm': 'full', 'rv': None, 'cuts': None, 'rule': 'ms_z', 'pos': None}


def feature_list_path(root):
    return os.path.join(V.SM, f'feature_list_v3_{root}_frozen.json')


def load(root):
    """All events through the freeze; v3-fixed bar + tick inputs plus features_htf (alignment asserted, 7 K / A-M1)."""
    ev = pd.read_parquet(os.path.join(V.SM, f'events_{root}.parquet'))
    ev['eid'] = np.arange(len(ev), dtype=np.int64)
    fb = pd.read_parquet(os.path.join(V.SM, f'features_bars_{root}_v3.parquet'))
    fh = pd.read_parquet(os.path.join(V.SM, f'features_htf_{root}.parquet'))
    for name, x in (('features_bars', fb), ('features_htf', fh)):
        if len(x) != len(ev) or not (x.decision_ts.values == ev.decision_ts.values).all():
            sys.exit(f'{name}_{root} is not aligned with events_{root}')
    fb['eid'] = ev.eid.values
    ft = pd.read_parquet(os.path.join(V.SM, f'features_ticks_{root}.parquet'))
    # A-M1: verify eid -> decision_ts alignment on features_ticks by recomputing 3 deterministic sessions
    import features_ticks as FT
    FT.SYM = root
    ft_days = np.array(sorted(ev.loc[ev.eid.isin(ft.eid), 'trade_date'].dt.strftime('%Y-%m-%d').unique()))
    sample_days = ft_days[np.random.default_rng(42).choice(len(ft_days), size=min(3, len(ft_days)), replace=False)]
    ft_idx = ft.set_index('eid')
    for ds in sample_days:
        evd = ev[ev.trade_date.dt.strftime('%Y-%m-%d') == ds]
        rec = pd.DataFrame(FT.session_features((ds, evd)), columns=['eid'] + FT.COLS).set_index('eid')
        saved = ft_idx.reindex(rec.index)[FT.COLS]
        if not np.allclose(rec.to_numpy(float), saved.to_numpy(float), atol=1e-5, equal_nan=True):
            sys.exit(f'features_ticks_{root} EID DRIFT on session {ds}: recomputed tick features do not match saved by eid')
    F = fb.merge(ft, on='eid', how='left').join(fh.drop(columns=['decision_ts']))
    em = F.decision_ts.dt.tz_convert('America/New_York')
    em = (em.dt.hour * 60 + em.dt.minute).to_numpy()
    F['v2pop'] = ((F.session == 'GLOBEX').to_numpy() & ~((em >= 960) & (em < 1020)))
    STATE['pos'] = bar_positions(root, ev)
    F = F[(F.trade_date <= V.FREEZE)].reset_index(drop=True)
    return ev, F


def bar_positions(root, ev):
    """eid -> position of the event's bar in the stitched 1-minute series (traded minutes; for the 7 E / section 8 day-level demeaning)."""
    st = pd.read_parquet(os.path.join(V.SM, f'stitched_1m_{root}.parquet'), columns=['close'])
    return pd.Series(np.searchsorted(st.index.values, pd.DatetimeIndex(ev.bar_ts).values), index=ev.eid.values)


def demean_s(Q):
    """Section 8 (round 2 = 7 E option 2): s minus the mean s of the EARLIER events within the previous 1,380 traded minutes (causal; the
    event itself excluded). Q sorted by decision_ts; returns the new s array."""
    p = STATE['pos'].reindex(Q.eid).to_numpy()
    cs = np.concatenate([[0.0], np.cumsum(Q.s.to_numpy(float))])
    lo = np.searchsorted(p, p - 1380, side='left')
    i = np.arange(len(Q))
    n = i - lo
    return Q.s.to_numpy(float) - np.where(n > 0, (cs[i] - cs[lo]) / np.maximum(n, 1), 0.0)


def columns(F):
    cols = [c for c in F.columns if c not in EXCLUDE]
    arm = STATE['arm']
    drop = {'no_htf': [c for c in cols if c.startswith(('htf_', 'roll_'))],
            'no_htf_v2md': [c for c in cols if c.startswith(('htf_', 'roll_'))] + V2_MULTIDAY,
            'no_clock': CLOCK, 'rolling_only': SESSION_ANCHORED}.get(arm, [])
    return [c for c in cols if c not in set(drop)]


def load_labels(root, ev, adr_c):
    L = pd.read_parquet(os.path.join(V.SM, f'labels_v2_{root}_{LABELS_TAG}.parquet'))
    for c, want in (('w_adr', V.W), ('h_min', 120), ('session', 'ALL')):
        if c not in L.columns or not (L[c] == want).all():
            sys.exit(f'label file {c} != {want}: not the v3 all-hours labels')
    L = L.merge(ev[['eid', 'adr20', 'trade_date', 'decision_ts']], on='eid', how='inner')
    # A-M1: assert label t_entry_us minus decision_ts lies within [band.delay_s, band.delay_s + MAX_ENTRY_GAP_S]
    dec_us = pd.DatetimeIndex(L.decision_ts).as_unit('us').asi8
    lag_s = (L.t_entry_us.to_numpy(np.int64) - dec_us) / 1e6
    for b, band in V.BANDS.items():
        m = (L.band == b).to_numpy()
        if m.any():
            bad = (lag_s[m] < band.delay_s - 1e-6) | (lag_s[m] > band.delay_s + V.LB.MAX_ENTRY_GAP_S + 1e-6)
            if bad.any():
                sys.exit(f'labels_{root} EID DRIFT ({b}): {int(bad.sum())} rows have entry lag outside [{band.delay_s}, {band.delay_s + V.LB.MAX_ENTRY_GAP_S}]s')
    L = L[L.trade_date <= V.FREEZE].reset_index(drop=True)
    return net_R(L, root, adr_c)


def net_R(L, root, adr_c):
    """THE v3 cost formula (training and the forward shadow): entry slip by the fill's time, exit slip by the exit's time (7 K / S8), commission in
    this root's points; R at the 250-session ADR (primary) and R_hist at the event's own ADR20. L needs adr20, gross_pts, outcome, band, rth_*."""
    L = L.copy()
    width = V.W * L.adr20
    L['R_gross'] = L.gross_pts.astype(float) / width
    c = np.zeros(len(L))
    for b, band in V.BANDS.items():
        m = (L.band == b).to_numpy()
        se = np.where(L.rth_entry.to_numpy(bool)[m], band.slip(True), band.slip(False))
        sx = np.where(L.rth_exit.to_numpy(bool)[m], band.slip(True), band.slip(False))
        c[m] = se + np.where(L.outcome.to_numpy()[m] == 'TARGET_HIT', 0.0, sx) + fills.COMMISSION_RT / V.POINT_USD[root]
    L['R'] = L.R_gross - c / (V.W * adr_c)
    L['R_hist'] = (L.gross_pts.astype(float) - c) / width
    return L


def shuffle_within_hour(L, F, plant=0.0, rule='delta_15', seed=V.SEED):
    """7 D: each event takes the labels (both sides, both bands) of an event of the SAME ET hour in a randomly permuted 5-day block; then an
    optional symmetric plant of `plant` R on the side sign(F[rule]) favours."""
    rng = np.random.default_rng(seed)
    days = np.array(sorted(F.trade_date.unique()))
    blk = pd.Series(np.arange(len(days)) // 5, index=days)
    blocks = np.unique(blk.values)
    perm = dict(zip(blocks, rng.permutation(blocks)))
    hr = F.decision_ts.dt.tz_convert('America/New_York').dt.hour.to_numpy()
    b_of = blk.reindex(F.trade_date).to_numpy()
    eids = F.eid.to_numpy()
    src = np.full(len(eids), -1, np.int64)
    for h in np.unique(hr):
        mh = hr == h
        e_h, b_h = eids[mh], b_of[mh]
        by_b = {b: e_h[b_h == b] for b in np.unique(b_h)}
        s_h = np.full(len(e_h), -1, np.int64)
        for b, tgt_idx in pd.Series(np.arange(len(e_h))).groupby(b_h).groups.items():
            pool = by_b.get(perm[b], np.array([], np.int64))
            if len(pool):
                s_h[np.asarray(tgt_idx)] = pool[np.arange(len(tgt_idx)) % len(pool)]
        src[mh] = s_h
    mp = pd.DataFrame({'src': src, 'tgt': eids})
    mp = mp[mp.src >= 0]
    keep = L[['eid', 'side', 'band', 'adr20', 'trade_date', 'decision_ts', 't_entry_us', 't_exit_us']]
    X = L.drop(columns=['adr20', 'trade_date', 'decision_ts', 't_entry_us', 't_exit_us']).merge(mp, left_on='eid', right_on='src')
    X = X.drop(columns=['eid', 'src']).rename(columns={'tgt': 'eid'}).merge(keep, on=['eid', 'side', 'band'], how='inner')
    if plant:
        fav = np.sign(F.set_index('eid')[rule].reindex(X.eid).to_numpy())
        add = plant * np.where(fav == X.side.to_numpy(), 1.0, -1.0) * (fav != 0)
        for c in ('R_gross', 'R', 'R_hist'):
            X[c] = X[c] + add
    return X


# ---------- firing: market-state score (7 G) ----------
RAW_THR = V.rolling_threshold


def ms_threshold(Q, sessions):
    """Threshold in s units per event so that |s| >= thr  <=>  |z| >= the trailing 85th percentile of |z|, z = s / sd_k(t): sd of s over the
    earlier events of the same rv_60 decile k in the trailing 60 sessions (>= 30 of them); deciles cut on rv_60 of the fold's training years.
    Uses no label. --arm raw_s falls back to v2's raw |s| rule."""
    if STATE['rule'] == 'demean':                           # section 8: the caller's frame gets the demeaned s (fired, Gate A, logged)
        order = Q.sort_values('decision_ts').index
        Q.loc[order, 's_raw'] = Q.loc[order, 's']
        Q.loc[order, 's'] = demean_s(Q.loc[order])
    if STATE['arm'] == 'raw_s':
        return RAW_THR(Q, sessions)
    Q = Q.sort_values('decision_ts')
    if STATE.get('cuts') is not None:                       # the forward shadow passes its window's saved training-year cuts
        cuts = STATE['cuts']
    else:
        start = Q.loc[Q.is_test, 'trade_date'].min()
        tr = STATE['rvF']
        cuts = np.nanquantile(tr[tr.trade_date < start].rv_60.to_numpy(float), np.linspace(0.1, 0.9, 9))
    rv = STATE['rv'].reindex(Q.eid).to_numpy(float)
    dec = np.where(np.isfinite(rv), np.searchsorted(cuts, rv, side='right'), -1)
    s = Q.s.to_numpy(float)
    sidx = np.searchsorted(np.asarray(sessions, dtype='datetime64[ns]'), Q.trade_date.to_numpy().astype('datetime64[ns]'))
    sd = np.full(len(s), np.nan)
    for k in np.unique(dec):
        idx = np.flatnonzero(dec == k)
        si = sidx[idx]
        lo = np.searchsorted(si, si - V.TRAIL_SESSIONS, side='left')
        for p_, i in enumerate(idx):
            if p_ - lo[p_] >= 30:
                sd[i] = s[idx[lo[p_]:p_]].std()
    z = np.abs(s / sd)
    lo_all = np.searchsorted(sidx, sidx - V.TRAIL_SESSIONS, side='left')
    thr = np.full(len(s), np.nan)
    for i in range(len(s)):
        w = z[lo_all[i]:i]
        w = w[np.isfinite(w)]
        if len(w) >= 200 and np.isfinite(sd[i]) and sd[i] > 1e-12:
            thr[i] = np.quantile(w, 1 - V.FIRE_RATE) * sd[i]
    return pd.Series(thr, index=Q.index)


V.rolling_threshold = ms_threshold                         # run_folds looks the name up at call time


# ---------- evaluation ----------
def evaluate(P, L, F, T):
    T = V.add_baselines(T, L, F)                           # month pool (reported only), random day, flipped
    S = L[L.band == 'STRESS'][['decision_ts', 'side', 'R', 'trade_date']].copy()
    S['decision_ts'] = pd.to_datetime(S.decision_ts, utc=True)
    T['R_random_fwd'], T['R_random_far'] = GB.forward_pool(T, S)
    v2pop = F.set_index('eid').v2pop
    T['fresh'] = ~v2pop.reindex(T.eid).to_numpy(bool)
    pf = ~v2pop.reindex(P.eid).to_numpy(bool)
    r = {}
    r['ic_hour'], r['p_gateA'] = V.rank_ic(P, L, V.cells_hour(P))
    r['ic_hour_fresh'], r['p_gateA_fresh'] = V.rank_ic(P[pf], L, V.cells_hour(P[pf]))
    g = T.R_STRESS - T.R_random_fwd
    r['gain_fwd'], r['p_gateB'] = float(np.nanmean(g)), V.block_p(T, 'R_STRESS', 'R_random_fwd')
    Tf = T[T.fresh]
    r['gain_fwd_fresh'] = float(np.nanmean(Tf.R_STRESS - Tf.R_random_fwd)) if len(Tf) else None
    r['p_gateB_fresh'] = V.block_p(Tf, 'R_STRESS', 'R_random_fwd') if len(Tf) else None
    r['share_gain_from_v2pop'] = float(np.nansum(g[~T.fresh]) / np.nansum(g)) if np.nansum(g) else None
    r['gain_month_pool'], r['p_month_pool'] = float((T.R_STRESS - T.R_random_hour).mean()), V.block_p(T, 'R_STRESS', 'R_random_hour')
    r['gain_far_pool'], r['p_far_pool'] = float(np.nanmean(T.R_STRESS - T.R_random_far)), V.block_p(T, 'R_STRESS', 'R_random_far')
    r['gateA'], r['gateB'] = bool(r['p_gateA'] < 0.05), bool(r['p_gateB'] < 0.10)
    r['PASS_allhours'] = bool(r['gateA'] and r['gateB'])
    r['PASS_v3'] = bool(r['PASS_allhours'] and (r['ic_hour_fresh'] or -1) > 0 and (r['gain_fwd_fresh'] or -1) > 0)    # 7 B
    r['p_holm_input'] = float(max(r['p_gateA'], r['p_gateB']))                                                        # 7 C
    r['summary'] = V.summary(T, P.trade_date.nunique())
    r['trades_fresh'], r['trades_v2pop'] = int(T.fresh.sum()), int((~T.fresh).sum())
    for b in ('STRESS', 'REALISTIC'):
        r[f'mean_R_{b}_fresh'] = float(Tf[f'R_{b}'].mean()) if len(Tf) else None
    et = pd.to_datetime(T.decision_ts, utc=True).dt.tz_convert('America/New_York')
    m = (et.dt.hour * 60 + et.dt.minute).to_numpy()
    r['fire_share_by_hour'] = {int(k): round(float(v), 4) for k, v in et.dt.hour.value_counts(normalize=True).sort_index().items()}
    fomc = F.set_index('eid').fomc_day.reindex(T.eid).to_numpy() > 0
    special = {'16:00-17:00 (untradeable live, cv-058)': (m >= 960) & (m < 1020), '18:00-18:05': (m >= 1080) & (m < 1085),
               '08:30-08:35': (m >= 510) & (m < 515), '09:30-09:35': (m >= 570) & (m < 575), '14:00-14:05 FOMC days': (m >= 840) & (m < 845) & fomc}
    r['special_minutes'] = {k: dict(trades=int(v.sum()), mean_R_STRESS=float(T.R_STRESS[v].mean()) if v.any() else None,
                                    share_gain=float(np.nansum(g[v]) / np.nansum(g)) if v.any() and np.nansum(g) else None) for k, v in special.items()}
    sm = P.groupby('trade_date').s.transform('mean')
    r['between_session_var_share'] = float(sm.var() / P.s.var())
    r['halves'] = {h: float(T.R_STRESS[(pd.to_datetime(T.trade_date) < '2023-01-01') == (h == 'first')].mean()) for h in ('first', 'second')}
    r['by_year_mean_R_STRESS'] = {int(k): round(float(v), 4) for k, v in T.R_STRESS.groupby(pd.to_datetime(T.trade_date).dt.year).mean().items()}
    r['deciles_STRESS'] = V.deciles(P, L)
    return T, r


def log_look(root, phase, tests, script='scripts/stat_model/train_v3.py'):
    payload = {'family': FAMILY, 'dataWindow': f'2019-12-14..2026-11-30 {root} all hours out-of-sample', 'kind': 'EXPLORE', 'tests': tests,
               'label': f'Stat model v3 all-hours {root}, {phase} (arm {STATE["arm"]})', 'script': script, 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=V.ROOT, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(V.ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=V.ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run(root, F, L, tag):
    cols = columns(F)
    frozen = json.load(open(feature_list_path(root)))['columns']
    if STATE['arm'] == 'full' and cols != frozen or not set(cols) <= set(frozen):
        sys.exit(f'v3 columns differ from the frozen list: {sorted(set(cols) ^ set(frozen))[:20]}')
    STATE['rv'] = F.set_index('eid').rv_60
    STATE['rvF'] = F[['trade_date', 'rv_60']]
    Lw = L[L.band == 'STRESS'].reset_index(drop=True)
    uw = V.T1.uniqueness(Lw)
    wts = {s_: pd.Series(uw[(Lw.side == s_).to_numpy()], index=Lw.eid[Lw.side == s_].to_numpy()) for s_ in (1, -1)}
    P, I = V.run_folds(F, L, cols, wts)
    T, r = evaluate(P, L, F, V.fire(P, L))
    r.update(root=root, tag=tag, arm=STATE['arm'], fire_rule=STATE['rule'], n_features=len(cols), fresh_split=FRESH_SPLIT, prereg=PREREG,
             top_features=I.groupby('feature').gain.mean().sort_values(ascending=False).head(20).round(1).to_dict(),
             warmup_thr_first60_vs_fold_mean={f: [float(np.nanmean(g.thr.iloc[:int(len(g) * 60 / max(1, g.trade_date.nunique()))])), float(np.nanmean(g.thr))]
                                         for f, g in P.sort_values('decision_ts').groupby('fold')})
    os.makedirs(OUT, exist_ok=True)
    for fn in (f'v3_trades_{tag}.parquet', f'v3_preds_{tag}.parquet', f'v3_{tag}.json'):
        assert not os.path.islink(os.path.join(OUT, fn)), f'refusing to write through symlink: {fn}'
    T.to_parquet(os.path.join(OUT, f'v3_trades_{tag}.parquet'), index=False)
    P.to_parquet(os.path.join(OUT, f'v3_preds_{tag}.parquet'), index=False)
    json.dump(r, open(os.path.join(OUT, f'v3_{tag}.json'), 'w'), indent=1, default=float)
    return r


# ---------- 7 A random-walk check, freeze, DRY, main ----------
def _rw_case(seeds, sessions, per, drift=0.0, vol_rth=1.0):
    M = 1380
    res = {}
    for name in ('fade20', 'mom20', 'noise'):
        bias = []
        for sd_ in range(seeds):
            rng = np.random.default_rng(1000 + sd_)
            vol = np.repeat(rng.lognormal(0, 0.3, sessions), M)                      # day-to-day volatility changes (rv deciles)
            if vol_rth != 1.0:
                tod = np.tile(np.arange(M), sessions)
                vol = np.where((tod >= 930) & (tod < 1320), vol * vol_rth, vol)      # 1.4x RTH vs Globex volatility regime
            steps = rng.normal(size=sessions * M) * vol + (drift * 30.0 / 120.0)
            p = np.cumsum(steps)
            idx = np.arange(20 * M, sessions * M - 121, M // per)
            adr = 30.0
            fwd = (p[idx + 120] - p[idx]) / adr
            ps = pd.Series(p)
            hi, lo = ps.rolling(20 * M).max().to_numpy()[idx], ps.rolling(20 * M).min().to_numpy()[idx]
            pos = (p[idx] - lo) / (hi - lo) - 0.5
            s = {'fade20': -pos, 'mom20': pos, 'noise': rng.normal(size=len(idx))}[name] * 0.01
            rv = pd.Series(np.abs(np.diff(p, prepend=p[0]))).rolling(60).mean().to_numpy()[idx]
            open0 = pd.Timestamp('2010-01-03 18:00', tz='America/New_York').tz_convert('UTC')
            dts = open0 + pd.to_timedelta(idx // M, unit='D') + pd.to_timedelta(idx % M, unit='m')
            td = pd.Timestamp('2010-01-04') + pd.to_timedelta(idx // M, unit='D')
            eid = np.arange(len(idx))
            Q = pd.DataFrame(dict(eid=eid, trade_date=td, decision_ts=dts, s=s, is_test=td >= td[0] + pd.Timedelta(days=120), fold='rw'))
            STATE['pos'] = pd.Series(idx, index=eid)
            STATE['rv'] = pd.Series(rv, index=eid); STATE['rvF'] = pd.DataFrame(dict(trade_date=td, rv_60=rv))
            Q['thr'] = ms_threshold(Q, np.array(sorted(np.unique(td))))
            P = Q[Q.is_test].reset_index(drop=True)
            texit = (dts + pd.Timedelta(minutes=120)).as_unit('us').asi8
            L = pd.concat([pd.DataFrame(dict(eid=eid, side=sd, band=b, R=sd * fwd, R_hist=sd * fwd, R_gross=sd * fwd, t_exit_us=texit,
                                             trade_date=td, decision_ts=dts)) for sd in (1, -1) for b in ('STRESS', 'REALISTIC')], ignore_index=True)
            T = V.fire(P, L)
            S = L[L.band == 'STRESS'][['decision_ts', 'side', 'R', 'trade_date']]
            f, _ = GB.forward_pool(T, S)
            # Under drift, 7 A (gain - own mean R) equals -pool_mean ~ -drift*(long-short); judge mean(gain) directly per A-S1
            val = float(np.nanmean(T.R_STRESS - f)) if drift != 0.0 else float(np.nanmean(T.R_STRESS - f) - T.R_STRESS.mean())
            bias.append(val)
        b = np.array(bias)
        se = b.std(ddof=1) / np.sqrt(len(b))
        res[name] = dict(mean_bias=float(b.mean()), se=float(se), per_seed=[round(x, 4) for x in b],
                         ok=bool(abs(b.mean()) < 0.004 and abs(b.mean()) <= 2 * se + 1e-12))
    res['ACCEPT'] = bool(all(v['ok'] for v in res.values()))
    return res


def rwcheck(seeds=10, sessions=700, per=46):
    """Synthetic random walk (no data read): fade / momentum / noise scores through v3's firing rule and forward-pool Gate B.
    Tests baseline driftless, 1.4x day/night vol regime, drift=0.02, and sparse-hour fallback. Writes rwcheck_<rule>.json."""
    rule = STATE['rule']
    cases = {
        'baseline': _rw_case(seeds, sessions, per, drift=0.0, vol_rth=1.0),
        'vol_14x': _rw_case(seeds, sessions, per, drift=0.0, vol_rth=1.4),
        'drift_002': _rw_case(seeds, sessions, per, drift=0.02, vol_rth=1.0),
        'sparse_hr': _rw_case(seeds, sessions, 8, drift=0.0, vol_rth=1.0),
    }
    out = dict(rule=rule, cases=cases, ACCEPT=bool(all(c['ACCEPT'] for c in cases.values())))
    os.makedirs(OUT, exist_ok=True)
    out_p = os.path.join(OUT, f'rwcheck_{rule}.json')
    assert not os.path.islink(out_p), f'refusing to write through symlink: {out_p}'
    json.dump(out, open(out_p, 'w'), indent=1)
    print(json.dumps(out, indent=1))
    return out


def freeze():
    for root in ('NQ', 'ES'):
        p = feature_list_path(root)
        if os.path.exists(p):
            sys.exit(f'{p} exists: the v3 list is frozen (delete only by a prereg amendment)')
        _, F = load(root)
        cols = columns(F)
        json.dump({'prereg': PREREG, 'root': root, 'columns': cols, 'htf_rolling': [c for c in cols if c.startswith(('htf_', 'roll_'))] + ['min_to_halt'],
                   'session_anchored': SESSION_ANCHORED, 'clock': CLOCK, 'v2_multiday': V2_MULTIDAY,
                   'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=V.ROOT, capture_output=True, text=True).stdout.strip()}, open(p, 'w'), indent=1)
        print(root, len(cols), 'v3 columns frozen ->', p)


DRY_PLAN_R2 = ([('shuffle', 0.0, 'delta_15', s) for s in range(326, 336)] + [('plant', 0.03, 'delta_15', s) for s in range(336, 341)] +
               [('plant05', 0.05, 'delta_15', s) for s in range(341, 346)] + [('slowplant', 0.03, 'htf_ret_5d', s) for s in range(346, 351)])
DRY_PLAN = ([('shuffle', 0.0, 'delta_15', s) for s in range(301, 311)] + [('plant', 0.03, 'delta_15', s) for s in range(311, 316)] +
            [('plant05', 0.05, 'delta_15', s) for s in range(316, 321)] + [('slowplant', 0.03, 'htf_ret_5d', s) for s in range(321, 326)])


def dry_all(rnd=1):
    """7 D on NQ (spent): ACCEPT iff <= 2 of 10 shuffles and >= 4 of 5 +0.03 delta_15 plants pass both all-hours gates; the rest reported.
    Round 2 (section 8): fresh seeds, rule 'demean'; writes dry_round2.json."""
    if rnd == 2:
        STATE['rule'] = 'demean'
    rwp = os.path.join(OUT, f'rwcheck_{STATE["rule"]}.json')
    if not os.path.exists(rwp):
        rwp = os.path.join(OUT, 'rwcheck.json')
    rw = json.load(open(rwp)) if os.path.exists(rwp) else {}
    if not rw.get('ACCEPT'):
        sys.exit('7 A: the random-walk check of the fire rule + Gate B has not passed: no DRY')
    look = log_look('NQ', f'DRY round {rnd} batch (shuffled / planted labels, synthetic outcomes, rule {STATE["rule"]})', 0)
    ev, F = load('NQ')
    L0 = load_labels('NQ', ev, V.adr_cost(ev))
    runs = {}
    for kind, plant, rule, seed in (DRY_PLAN_R2 if rnd == 2 else DRY_PLAN):
        tag = f'NQ_dry{"_r2" if rnd == 2 else ""}_{kind}_s{seed}'
        if os.path.exists(os.path.join(OUT, f'v3_{tag}.json')):
            r = json.load(open(os.path.join(OUT, f'v3_{tag}.json')))
        else:
            r = run('NQ', F, shuffle_within_hour(L0, F, plant, rule, seed), tag)
        runs[tag] = dict(kind=kind, PASS=r['PASS_allhours'], p_gateA=r['p_gateA'], p_gateB=r['p_gateB'], ic_hour=r['ic_hour'], gain_fwd=r['gain_fwd'],
                         ic_fresh=r['ic_hour_fresh'], gain_fresh=r['gain_fwd_fresh'], trades=r['summary']['trades'],
                         between_var=r['between_session_var_share'], fire_by_hour=r['fire_share_by_hour'])
        print(tag, {k: runs[tag][k] for k in ('PASS', 'p_gateA', 'p_gateB', 'trades')}, flush=True)
    n = lambda k: sum(v['PASS'] for v in runs.values() if v['kind'] == k)
    res = dict(look=look, runs=runs, shuffles_pass=n('shuffle'), plants_pass=n('plant'), plants05_pass=n('plant05'), slow_pass=n('slowplant'),
               ACCEPT=bool(n('shuffle') <= 2 and n('plant') >= 4), round=rnd, rule=STATE['rule'])
    json.dump(res, open(os.path.join(OUT, 'dry.json' if rnd == 1 else 'dry_round2.json'), 'w'), indent=1, default=float)
    if rnd == 2:
        json.dump(dict(rule='demean', round2_accepted=res['ACCEPT'], source='prereg section 8: round 2 rule, kept for the forward test either way'), open(os.path.join(OUT, 'fire_rule.json'), 'w'))
    print({k: res[k] for k in ('shuffles_pass', 'plants_pass', 'plants05_pass', 'slow_pass', 'ACCEPT')})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root'); ap.add_argument('--phase', choices=['describe', 'skill'])
    ap.add_argument('--arm', default='full', choices=['full', 'no_htf', 'no_htf_v2md', 'no_clock', 'rolling_only', 'raw_s'])
    for f in ('freeze', 'rwcheck', 'dryall'):
        ap.add_argument(f'--{f}', action='store_true')
    ap.add_argument('--round', type=int, default=1)
    a = ap.parse_args()
    STATE['arm'] = a.arm
    fr = os.path.join(OUT, 'fire_rule.json')
    if os.path.exists(fr):
        STATE['rule'] = json.load(open(fr))['rule']                     # section 8: the firing rule the DRY settled on
    if a.freeze:
        return freeze()
    if a.rwcheck:
        return rwcheck()
    if a.dryall:
        return dry_all(a.round)
    if a.phase == 'skill':
        if a.root != 'ES' or a.arm != 'full':
            sys.exit('the skill look is ES, full model only (arms are NQ only, 7 I)')
        dp = os.path.join(OUT, 'dry_round2.json') if os.path.exists(os.path.join(OUT, 'dry_round2.json')) else os.path.join(OUT, 'dry.json')
        d = json.load(open(dp)) if os.path.exists(dp) else {}
        if not d.get('ACCEPT') or d.get('rule') != STATE['rule']:
            sys.exit(f'7 D: the NQ DRY is not ACCEPTED for active rule {STATE["rule"]}: no ES look (round 2 or the forward test, per the prereg)')
        if not os.path.exists(os.path.join(V.SM, 'next_tests', 'v2_gateb_audit_ES.json')):
            sys.exit('7 L: v2_gateb_audit_ES.json must exist before the ES look')
    if a.phase == 'describe' and a.root != 'NQ':
        sys.exit('describe is NQ only')
    if a.phase is None:
        sys.exit('give --phase, --dryall, --rwcheck or --freeze')
    ev, F = load(a.root)                                    # inputs + alignment asserts first: a failure here must not spend the look (Opus J164 S1)
    look = log_look(a.root, a.phase, 2 if a.phase == 'skill' else 0)   # then the look, BEFORE any outcome is read (hr-023)
    L = load_labels(a.root, ev, V.adr_cost(ev))
    r = run(a.root, F, L, f'{a.root}_{a.phase}_{a.arm}')
    r['look'] = look
    json.dump(r, open(os.path.join(OUT, f'v3_{a.root}_{a.phase}_{a.arm}.json'), 'w'), indent=1, default=float)
    if a.arm == 'full':                                                  # the comparison chart (results_page NEXT_TESTS ids v3_NQ / v3_ES)
        sys.path.insert(0, os.path.join(HERE, 'next_tests')); import common as C
        T = pd.read_parquet(os.path.join(OUT, f'v3_trades_{a.root}_{a.phase}_full.parquet'))
        C.write_series(f'v3_{a.root}', f'v3 all hours, {a.root} ({"description, spent data" if a.root == "NQ" else "the one look"})', 'READ',
                       T.trade_date, T.R_STRESS * C.mnq_usd_per_R(V.W), f'{a.root} trades, STRESS, $ per MNQ-equivalent; rule {STATE["rule"]}')
    print(json.dumps({k: r[k] for k in ('PASS_v3', 'PASS_allhours', 'ic_hour', 'p_gateA', 'gain_fwd', 'p_gateB', 'ic_hour_fresh', 'gain_fwd_fresh')}, default=float))


if __name__ == '__main__':
    main()
