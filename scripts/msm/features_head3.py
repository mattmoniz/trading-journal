"""Causal feature builder for MSM Head 3 (reuses features.py, features2.py, learning_policy.py).
Uses f_kyle*_sf (never raw f_kyle*), omits KDE and Hurst, uses prequential RANDOM-track Head 1
forecasts (never refit on dates >= d), adds is_long-signed flow/momentum/ES terms, coarse
bet_class one-hot, and scale-free geometry.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/features_head3.py
"""
import os
import sys
import json
import pickle
import argparse
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store
import cv
import events as EV
import features as F
import features2 as F2
import eval_head1 as E1
import learning_policy as LP

ROOT = store.ROOT
OUT = os.path.join(ROOT, 'scratch', 'msm', 'head3')

FORBIDDEN_COLS = {
    'touch_quality_vol_z', 'actual_pnl', 'actual_outcome', 'resolution', 'resolution_method',
    'resolved_at', 'resolution_bar_time', 'replay_resolution', 'price_at_resolution',
    'mae_points', 'mfe_points', 'bars_to_resolution', 'broker_pnl', 'pnl_source',
    'late_backfill_min', 'origin_status', 'status', 'suppression_reason', 'size_multiplier',
    'setup_type', 'f_kyle30', 'f_kyle120',
}

STATIC_COLS = [
    'is_long', 'bc_value_fade', 'bc_cont_legacy', 'bc_other',
    'g_target_over_F', 'g_stop_over_F', 'g_rr', 'g_max_hold_min',
]

F2_SF_COLS = [c + '_sf' if c in ('f_kyle30', 'f_kyle120') else c for c in F2.ALL]
DIR_COLS = ['dir_p_r5', 'dir_p_r30', 'dir_f_imb5', 'dir_f_imb30', 'dir_e_div30']
HEAD1_COLS = ['pred_y60', 'pred_base_y60', 'forecast_range_pts', 'to60_cal']
STATE_COLS = F.B_COLS + F.X_COLS + F2_SF_COLS + HEAD1_COLS + DIR_COLS
FULL_COLS = STATIC_COLS + STATE_COLS

TO60_MODEL_PATH = os.path.join(ROOT, 'scratch', 'msm', 'forward', 'models', 'CUSUM_to60_cand.pkl')
TO60_RECAL_A = 0.1766
TO60_RECAL_B = 0.8133


def assert_no_forbidden(df, cols=None):
    check = set(df.columns) if cols is None else set(cols)
    bad = FORBIDDEN_COLS & check
    assert not bad, f'Forbidden columns present: {sorted(bad)}'


def build_sigma_lookup(mn, span):
    """Causal one-step-ahead EWMA sigma lookup (date, sec) -> (sigma_after_bar, close)."""
    lam = 1.0 - 2.0 / (span + 1.0)
    lut = {}
    for d, grid, c, r, s in EV.sigma_series(EV.build_all(mn), span):
        for k, cl, ret, sg in zip(grid, c, r, s):
            sa = float(np.sqrt(lam * sg * sg + (1.0 - lam) * ret * ret))
            lut[(d, int(k))] = (sa, float(cl))
    return lut


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--setups', default=os.path.join(OUT, 'setups_rth.parquet'))
    ap.add_argument('--out', default=os.path.join(OUT, 'features_head3_rth.parquet'))
    ap.add_argument('--workers', type=int, default=2)
    args = ap.parse_args()

    setups = pd.read_parquet(args.setups)
    assert_no_forbidden(setups)
    to = str(setups['date'].max())

    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    mn = mn[mn['date'] <= to].copy()

    bad, unsafe, roll, thin = E1.exclusions(mn)
    excl = bad | unsafe | roll | thin
    n_before = len(setups)
    d_before = setups['date'].nunique()
    setups = setups[~setups['date'].isin(excl)].copy()
    print(
        f'Exclusions: {n_before} -> {len(setups)} fires ({d_before} -> {setups.date.nunique()} dates); '
        f'dropped {n_before - len(setups)} fires on excluded dates'
    )

    if len(setups) == 0:   # job 32 MUST 2: an excluded day (half day / roll) with fires must not crash nightly scoring
        empty = pd.DataFrame(columns=['id', 'date', 'dec_sec', 'bet_class', 'bet_class_coarse', 'is_long', 'is_active', 'is_edge_attributable', 'w'] + FULL_COLS)
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        store.atomic_write(args.out, lambda t: empty.to_parquet(t, index=False))
        print(f'Wrote 0 feature rows -> {args.out}')
        return
    params = json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json')))
    sig_lut = build_sigma_lookup(mn, params['span'])

    ev_rows = []
    for r in setups.itertuples():
        ts = pd.Timestamp(r.fired_at).floor('min')
        open18 = pd.Timestamp(r.date) - pd.Timedelta(hours=6)
        dec_sec = float((ts - open18).total_seconds())
        key = (r.date, int(dec_sec - 60))
        if key not in sig_lut:
            ev_rows.append(dict(id=int(r.id), date=r.date, dec_sec=dec_sec, ok=False))
            continue
        sa, cl = sig_lut[key]
        ev_rows.append(dict(id=int(r.id), date=r.date, dec_sec=dec_sec, kind='FIRE', cusum_dir=0, sigma=sa, close=cl, ok=True))

    ev_df = pd.DataFrame(ev_rows)
    good_ev = ev_df[ev_df['ok']].drop(columns=['ok']).copy()
    if len(good_ev) == 0:
        empty = pd.DataFrame(columns=['id', 'date', 'dec_sec', 'bet_class', 'bet_class_coarse', 'is_long', 'is_active', 'is_edge_attributable', 'w'] + FULL_COLS)
        store.atomic_write(args.out, lambda t: empty.to_parquet(t, index=False))
        print(f'Wrote 0 feature rows (no decision minute matched) -> {args.out}')
        return
    print(f'Decision minutes matched: {len(good_ev)} / {len(setups)}')

    uniq_ev = good_ev[['date', 'dec_sec', 'kind', 'cusum_dir', 'sigma', 'close']].drop_duplicates(['date', 'dec_sec'])
    f1 = F.build(uniq_ev, mn).drop(columns=['kind'])
    f2 = F2.build_step2(ev=uniq_ev, workers=args.workers, era_to=to)
    for col in F2.ALL:
        if col not in f2.columns:
            f2[col] = np.nan

    X = good_ev.merge(f1, on=['date', 'dec_sec'], how='left').merge(f2, on=['date', 'dec_sec'], how='left')

    # Nested prequential Head 1 (RANDOM track, never refit on dates >= d)
    lp_rows = LP.load_rows(to=to, kind='RANDOM')
    P = LP.Policy(lp_rows, cache_dir=os.path.join(LP.OUT, 'models'), tag='RANDOM_')
    lp_max = str(lp_rows['date'].max())
    extra_dates = [d for d in sorted(X['date'].unique()) if d > lp_max]
    live = P.walk('2026-06-15', min(to, lp_max), extra=extra_dates)
    live_map = live.set_index('date')

    to60_model = pickle.load(open(TO60_MODEL_PATH, 'rb'))

    pred_y60 = np.full(len(X), np.nan)
    pred_base_y60 = np.full(len(X), np.nan)
    to60_cal = np.full(len(X), np.nan)

    for d, g in X.groupby('date'):
        if d not in live_map.index:
            continue
        cutoff = live_map.loc[d, 'cutoff']
        c_d = float(live_map.loc[d, 'c_d'])
        cand, flex = P.model(cutoff)
        idx = X.index.get_indexer(g.index)
        pred_y60[idx] = cand.predict(g) + c_d
        pred_base_y60[idx] = flex.predict(g)
        p60 = np.clip(to60_model.predict(g), 1e-6, 1.0 - 1e-6)
        z60 = TO60_RECAL_A + TO60_RECAL_B * np.log(p60 / (1.0 - p60))
        to60_cal[idx] = 1.0 / (1.0 + np.exp(-z60))

    X['pred_y60'] = pred_y60
    X['pred_base_y60'] = pred_base_y60
    X['forecast_range_pts'] = np.exp(X['pred_y60']) * X['close']
    X['to60_cal'] = to60_cal
    # Drop raw f_kyle* immediately after frozen Head 1 / to60 scoring
    X = X.drop(columns=[c for c in ('f_kyle30', 'f_kyle120') if c in X.columns])

    meta_cols = [
        'id', 'bet_class', 'bet_class_coarse', 'is_long',
        'is_active', 'is_edge_attributable', 'target_dist', 'stop_dist', 'rr_ratio', 'max_hold_min',
    ]
    df = X.merge(setups[meta_cols], on='id', how='inner')

    # Direction-aligned state inputs
    dir_sign = np.where(df['is_long'] == 1, 1.0, -1.0)
    df['dir_p_r5'] = dir_sign * df['p_r5']
    df['dir_p_r30'] = dir_sign * df['p_r30']
    df['dir_f_imb5'] = dir_sign * df['f_imb5']
    df['dir_f_imb30'] = dir_sign * df['f_imb30']
    df['dir_e_div30'] = dir_sign * df['e_div30']

    # Coarse bet_class one-hot
    df['bc_value_fade'] = (df['bet_class_coarse'] == 'VALUE_FADE').astype(float)
    df['bc_cont_legacy'] = (df['bet_class_coarse'] == 'CONTINUATION_LEGACY').astype(float)
    df['bc_other'] = (df['bet_class_coarse'] == 'OTHER').astype(float)

    # Scale-free geometry
    df['g_target_over_F'] = df['target_dist'] / df['forecast_range_pts']
    df['g_stop_over_F'] = df['stop_dist'] / df['forecast_range_pts']
    df['g_rr'] = df['rr_ratio']
    df['g_max_hold_min'] = df['max_hold_min']

    # Outcome-blind overlap weights (fired_at only)
    df = df.sort_values(['date', 'dec_sec', 'id']).reset_index(drop=True)
    df['w'] = cv.uniqueness(df, 60)

    assert_no_forbidden(df)
    assert_no_forbidden(df, FULL_COLS)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    store.atomic_write(args.out, lambda t: df.to_parquet(t, index=False))
    print(f'Wrote {len(df)} feature rows across {df.date.nunique()} dates -> {args.out}')
    print('Missing share (top 10):', df[FULL_COLS].isna().mean().sort_values(ascending=False).head(10).round(4).to_dict())
    print('Feature summary (selected):')
    for col in ['forecast_range_pts', 'g_target_over_F', 'g_stop_over_F', 'f_kyle30_sf', 'dir_f_imb30', 'to60_cal']:
        s = df[col].dropna()
        print(f'  {col:<20} n={len(s)} mean={s.mean():.4f} std={s.std():.4f} p50={s.median():.4f}')


if __name__ == '__main__':
    main()
