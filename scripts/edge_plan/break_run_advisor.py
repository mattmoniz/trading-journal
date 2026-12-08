"""Row 396 (docs/BREAK_RUN_MODEL_DESIGN_20261208.md, Section 10):
Break-and-run PAPER ADVISOR (explore-data build).

Stages:
  walker-check - verify single-trade trade_walk() against saved labels_trades.parquet & labels_points.parquet
  fit          - fit frozen Stage-1 ridge/logistic advisor once on all 4,063 trades + decision points
  selftest     - synthetic bar tests via trade_walk(), advise() parity on 50 rows, all-NaN resilience, reload sha256
  inventory    - metadata-only audit of live source availability for all 43 entry + 9 in-trade inputs

Usage:
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ../tj-hydrogen-j260/scripts/edge_plan/break_run_advisor.py <stage>
"""
import gc
import glob
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.linear_model import LogisticRegression, Ridge

MAIN_ROOT = '/home/mmoniz/trading-journal'
for _p in (
    os.path.join(MAIN_ROOT, 'scripts', 'edge_plan'),
    os.path.join(MAIN_ROOT, 'scripts', 'quant'),
    os.path.join(MAIN_ROOT, 'scripts'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import break_run_model as BRM  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import long_breaks_prior_close_vault as LBPC  # noqa: E402
import trade_path_map_factors as TMF  # noqa: E402
import validate as QV  # noqa: E402

ADVISOR_DIR = os.path.join(MAIN_ROOT, 'scratch', 'edge_plan', 'break_run_advisor')
LOOK_PATH = os.path.join(ADVISOR_DIR, 'look.txt')
MODEL_OUT = os.path.join(ADVISOR_DIR, 'model.json')
SHA_OUT = os.path.join(ADVISOR_DIR, 'model.sha256')
FIT_RESULT_OUT = os.path.join(ADVISOR_DIR, 'fit_result.json')
INVENTORY_OUT = os.path.join(ADVISOR_DIR, 'inventory.json')

EXTRA_ENTRY_COLS = ['d_over_adr', 'edge_vs_pclose_adr']
ALL_ENTRY_INPUTS = list(BRM.ALLOWLIST_ENTRY) + EXTRA_ENTRY_COLS
ALL_INTRADE_INPUTS = list(BRM.IN_TRADE_COLS)


def _require_look():
    assert os.path.exists(LOOK_PATH), f'missing look marker: {LOOK_PATH}'
    look_id = open(LOOK_PATH).read().strip()
    assert look_id, 'look.txt is empty'
    return look_id


def _grid(x, up, tick=0.25):
    if tick == GBR.TICK:
        return GBR.grid(x, up)
    k = x / tick
    return float(tick * (np.ceil(k - 1e-9) if up else np.floor(k + 1e-9)))


def trade_walk(ns, o, h, l, c, i_entry, i_end, side, entry, stop, target, adr, tick=0.25):
    """Walk one trade from i_entry to i_end (exclusive) on plain session bar arrays.

    Returns P0/P1/P2 plan results and one record per decision point reached while open under P0.
    """
    ns = np.asarray(ns, dtype=np.int64)
    o = np.asarray(o, dtype=float)
    h = np.asarray(h, dtype=float)
    l = np.asarray(l, dtype=float)
    c = np.asarray(c, dtype=float)

    i0 = int(i_entry)
    i1 = int(i_end)
    side = int(side)
    e = float(entry)
    stp = float(stop)
    tg0 = float(target)
    adr = float(adr)

    D = abs(tg0 - e)
    risk = abs(e - stp)
    tg1 = _grid(e + side * 0.25 * D, side == 1, tick)
    tg2 = _grid(e + side * 0.50 * D, side == 1, tick)

    cd0, ex0, gr0 = BRM._walk_segment(o, h, l, c, i0, i1, side, e, tg0, stp)
    cd1, ex1, gr1 = BRM._walk_segment(o, h, l, c, i0, i1, side, e, tg1, stp)
    cd2, ex2, gr2 = BRM._walk_segment(o, h, l, c, i0, i1, side, e, tg2, stp)

    usd_p0 = float(BRM._to_usd(gr0, adr))
    usd_p1 = float(BRM._to_usd(gr1, adr))
    usd_p2 = float(BRM._to_usd(gr2, adr))

    run_mfe = 0.0
    run_adv = 0.0
    pullbacks = 0
    reached_r = set()
    reached_t = set()
    t0 = ns[i0]
    stp_be = float(e)
    points = []

    for k in range(i0, ex0):
        fav_k = max(0.0, float(h[k]) - e) if side == 1 else max(0.0, e - float(l[k]))
        adv_k = max(0.0, e - float(l[k])) if side == 1 else max(0.0, float(h[k]) - e)
        if fav_k > run_mfe:
            run_mfe = fav_k
        if adv_k > run_adv:
            run_adv = adv_k
        if k > i0:
            if (side == 1 and c[k] < c[k - 1]) or (side == -1 and c[k] > c[k - 1]):
                pullbacks += 1

        mfe_r_k = run_mfe / risk if risk > 0 else 0.0
        elapsed_min = float((ns[k] - t0) / BRM.MIN)

        fired_pts = []
        for lbl, r_val in BRM.R_MILESTONES:
            if lbl not in reached_r and mfe_r_k >= r_val:
                reached_r.add(lbl)
                fired_pts.append(lbl)
        for lbl, cp_min in BRM.TIME_CHECKPOINTS:
            if lbl not in reached_t and elapsed_min >= cp_min:
                reached_t.add(lbl)
                fired_pts.append(lbl)

        if not fired_pts:
            continue

        worst_dd_r = float(run_adv / risk) if risk > 0 else 0.0
        pace_r_per_min = float(mfe_r_k / max(1.0, elapsed_min))
        pullbacks_so_far = float(pullbacks)
        nq_ret_adr_at_pt = float((float(c[k]) - e) / adr)

        usd_hold = usd_p0
        gr_exit = side * (float(o[k + 1]) - e)
        usd_exit = float(BRM._to_usd(gr_exit, adr))

        _, _, gr_be = BRM._walk_segment(o, h, l, c, k + 1, i1, side, e, tg0, stp_be)
        usd_be = float(BRM._to_usd(gr_be, adr))

        for pt_type in fired_pts:
            if pt_type in BRM.PREV_MILESTONE_R:
                prev_r = BRM.PREV_MILESTONE_R[pt_type]
            elif mfe_r_k >= 3.0:
                prev_r = 2.0
            elif mfe_r_k >= 2.0:
                prev_r = 1.0
            elif mfe_r_k >= 1.0:
                prev_r = 0.5
            else:
                prev_r = None

            if prev_r is not None:
                stp_prev = _grid(e + side * prev_r * risk, side != 1, tick)
                _, _, gr_prev = BRM._walk_segment(o, h, l, c, k + 1, i1, side, e, tg0, stp_prev)
                usd_prev = float(BRM._to_usd(gr_prev, adr))
            else:
                usd_prev = float('nan')

            points.append(dict(
                pt_type=pt_type,
                pt_bar_idx=int(k),
                mfe_r_at_pt=float(mfe_r_k),
                usd_hold=usd_hold,
                usd_exit=usd_exit,
                usd_tighten_be=usd_be,
                usd_tighten_prev=usd_prev,
                target_before_stop=int(cd0 == 1),
                minutes_since_entry=elapsed_min,
                worst_dd_r=worst_dd_r,
                pace_r_per_min=pace_r_per_min,
                pullbacks_so_far=pullbacks_so_far,
                nq_ret_adr_at_pt=nq_ret_adr_at_pt,
            ))

    return {
        'plans': {
            'P0': {'code': int(cd0), 'gross': float(gr0), 'exit_bar_idx': int(ex0), 'usd': usd_p0},
            'P1': {'code': int(cd1), 'gross': float(gr1), 'exit_bar_idx': int(ex1), 'usd': usd_p1},
            'P2': {'code': int(cd2), 'gross': float(gr2), 'exit_bar_idx': int(ex2), 'usd': usd_p2},
        },
        'points': points,
    }


def _load_saved_book():
    E = pd.read_parquet(BRM.BOOK_PATH)
    E = E[E['cell'].isin(['IB_BO', 'ON_BO'])].sort_values('ns').reset_index(drop=True)
    assert len(E) == 4063, f'expected 4063 trades, got {len(E)}'
    assert E['trade_date'].min() >= pd.Timestamp('2016-10-07')
    assert E['trade_date'].max() <= pd.Timestamp('2025-05-16')
    return E


def walker_check():
    look_id = _require_look()
    E = _load_saved_book()
    TR_saved = pd.read_parquet(BRM.TRADES_OUT)
    PT_saved = pd.read_parquet(BRM.POINTS_OUT)
    assert len(TR_saved) == 4063 and len(PT_saved) == 14683

    B = BRM.V.frame('NQ', 'calib')
    B = B[B['ns'] <= BRM.CUTOFF_NS].reset_index(drop=True)
    ns = B['ns'].to_numpy(np.int64)
    o = B['open'].to_numpy(float)
    h = B['high'].to_numpy(float)
    l = B['low'].to_numpy(float)
    c = B['close'].to_numpy(float)
    del B
    gc.collect()

    a = np.searchsorted(ns, E['ns'].to_numpy()) + 1
    b = np.searchsorted(ns, E['end_ns'].to_numpy()) + 1
    dd = E['d'].to_numpy(int)
    HH = E['H'].to_numpy(float)
    LL = E['L'].to_numpy(float)
    adr_arr = E['adr'].to_numpy(float)

    tr_mismatches = {k: 0 for k in (
        'p0_code', 'p0_gross', 'p0_usd', 'p0_exit_ns',
        'p1_code', 'p1_gross', 'p1_usd',
        'p2_code', 'p2_gross', 'p2_usd',
    )}
    all_pts = []
    for n in range(len(E)):
        i0, i1, d = int(a[n]), int(b[n]), int(dd[n])
        e = float(o[i0])
        D = d * ((HH[n] if d == 1 else LL[n]) - e)
        side = -d
        tg0 = GBR.grid(e + side * D, side == 1)
        stp = GBR.grid(e - side * GBR.F * D, side != 1)
        res = trade_walk(ns, o, h, l, c, i0, i1, side, e, stp, tg0, float(adr_arr[n]))

        for p_idx, pname in enumerate(('P0', 'P1', 'P2')):
            pl = res['plans'][pname]
            pref = f'p{p_idx}'
            if pl['code'] != int(TR_saved[f'{pref}_code'].iloc[n]):
                tr_mismatches[f'{pref}_code'] += 1
            if not np.isclose(pl['gross'], float(TR_saved[f'{pref}_gross'].iloc[n]), atol=1e-9, rtol=0.0):
                tr_mismatches[f'{pref}_gross'] += 1
            if not np.isclose(pl['usd'], float(TR_saved[f'usd_{pref}'].iloc[n]), atol=1e-9, rtol=0.0):
                tr_mismatches[f'{pref}_usd'] += 1
        if int(ns[res['plans']['P0']['exit_bar_idx']]) != int(TR_saved['exit_ns'].iloc[n]):
            tr_mismatches['p0_exit_ns'] += 1

        for pt in res['points']:
            pt['trade_idx'] = n
            all_pts.append(pt)

    assert len(all_pts) == len(PT_saved), f'point count mismatch: {len(all_pts)} vs {len(PT_saved)}'
    PT_new = pd.DataFrame(all_pts)

    pt_cols_int = ['trade_idx', 'pt_bar_idx', 'target_before_stop']
    pt_cols_str = ['pt_type']
    pt_cols_flt = [
        'mfe_r_at_pt', 'usd_hold', 'usd_exit', 'usd_tighten_be', 'usd_tighten_prev',
        'minutes_since_entry', 'worst_dd_r', 'pace_r_per_min', 'pullbacks_so_far', 'nq_ret_adr_at_pt',
    ]
    pt_mismatches = {}
    for col in pt_cols_str:
        pt_mismatches[col] = int(np.sum(PT_new[col].astype(str).to_numpy() != PT_saved[col].astype(str).to_numpy()))
    for col in pt_cols_int:
        pt_mismatches[col] = int(np.sum(PT_new[col].to_numpy(int) != PT_saved[col].to_numpy(int)))
    for col in pt_cols_flt:
        v1 = PT_new[col].to_numpy(float)
        v2 = PT_saved[col].to_numpy(float)
        pt_mismatches[col] = int(np.sum(~np.isclose(v1, v2, atol=1e-9, rtol=0.0, equal_nan=True)))

    print(f'WALKER-CHECK (look {look_id}): trades_compared={len(E)} points_compared={len(PT_new)}')
    print('  trade_mismatches:', tr_mismatches)
    print('  point_mismatches:', pt_mismatches)
    total_mm = sum(tr_mismatches.values()) + sum(pt_mismatches.values())
    assert total_mm == 0, f'walker-check failed with {total_mm} mismatches'
    print('WALKER-CHECK PASS: 0 mismatches')


def _compute_extra_entry_features(TR, E, B):
    """Compute d_over_adr and edge_vs_pclose_adr; verify long rows match LBPC.place(E, B)."""
    d_over_adr = 4.0 * TR['risk'].to_numpy(float) / TR['adr'].to_numpy(float)

    dc = B.groupby('trade_date').close.last()
    dc.index = pd.to_datetime(dc.index)
    td_vals = pd.to_datetime(E['trade_date']).values
    pos = dc.index.searchsorted(td_vals)
    assert (dc.index[pos] == td_vals).all(), 'a break date has no bars'
    prev = np.where(pos >= 1, dc.to_numpy()[np.clip(pos - 1, 0, None)], np.nan)

    side = E['side'].to_numpy(int)
    edge_px = np.where(side == 1, E['H'].to_numpy(float), E['L'].to_numpy(float))
    edge_vs_pclose_adr = side * (edge_px - prev) / E['adr'].to_numpy(float)

    long_mask = side == 1
    p_long = LBPC.place(E[long_mask].reset_index(drop=True), B)
    assert np.allclose(edge_vs_pclose_adr[long_mask], p_long, atol=1e-12, rtol=0.0, equal_nan=True), (
        'edge_vs_pclose_adr on long rows does not match long_breaks_prior_close_vault.place(E, B)'
    )
    return d_over_adr, edge_vs_pclose_adr


def _oof_logit_probs(df, y, decision_ts, label_end_ts, c_val, extra_cols):
    folds = QV.purged_walk_forward(decision_ts, label_end_ts, n_folds=5, expanding=True, min_train=30)
    oof = np.full(len(df), np.nan)
    if not folds or len(np.unique(y)) < 2:
        return oof
    for tr_i, te_i in folds:
        if len(np.unique(y[tr_i])) < 2:
            continue
        st = BRM._fit_preprocessor(df.iloc[tr_i], extra_cols=extra_cols)
        X_tr, _ = BRM._transform_features(df.iloc[tr_i], st)
        X_te, _ = BRM._transform_features(df.iloc[te_i], st)
        clf = LogisticRegression(C=c_val, max_iter=500).fit(X_tr, y[tr_i])
        oof[te_i] = np.clip(clf.predict_proba(X_te)[:, 1], 1e-6, 1.0 - 1e-6)
    return oof


def _serialize_preprocessor(st):
    pca_out = {}
    for gname, gs in st['pca'].items():
        pca_out[gname] = {
            'cols': list(gs['cols']),
            'mean': [float(x) for x in gs['mean']],
            'std': [float(x) for x in gs['std']],
            'pca_mean': [float(x) for x in gs['pca'].mean_],
            'pca_components': [[float(x) for x in row] for row in gs['pca'].components_],
            'pc_mean': float(gs['pc_mean']),
            'pc_std': float(gs['pc_std']),
        }
    stats_out = {c: [float(m), float(s)] for c, (m, s) in st['stats'].items()}
    return {
        'pca': pca_out,
        'stats': stats_out,
        'scalar_cols': list(st['scalar_cols']),
        'extra_cols': list(st['extra_cols']),
    }


def _top_weights(fnames, coef, k=10):
    c = np.asarray(coef, float)
    order = np.argsort(np.abs(c))[::-1][:k]
    return [dict(rank=i + 1, feature=fnames[j], std_coef=round(float(c[j]), 4)) for i, j in enumerate(order)]


def _medians_dict(df, cols):
    out = {}
    for c in cols:
        if c == 'cell':
            vc = df[c].astype(str).value_counts()
            out[c] = str(vc.index[0]) if len(vc) else 'ON_BO'
        else:
            v = df[c].to_numpy(float)
            out[c] = float(np.nanmedian(v)) if np.isfinite(v).any() else 0.0
    return out


def _transform_single_from_model(inputs_dict, pre_state, medians_dict, count_cols):
    """Impute missing/NaN inputs with training medians, count n_missing, and transform to feature vector."""
    n_missing = 0
    clean = {}
    for col in count_cols:
        val = inputs_dict.get(col, np.nan)
        if col == 'cell':
            if isinstance(val, str) and val in ('IB_BO', 'ON_BO'):
                clean[col] = val
            else:
                n_missing += 1
                clean[col] = medians_dict['cell']
        else:
            try:
                fval = float(val)
            except (TypeError, ValueError):
                fval = np.nan
            if np.isfinite(fval):
                clean[col] = fval
            else:
                n_missing += 1
                clean[col] = float(medians_dict[col])

    is_ib = 1.0 if clean['cell'] == 'IB_BO' else 0.0
    feats = [is_ib]

    for gname in BRM.PCA_GROUPS:
        gs = pre_state['pca'][gname]
        g_vec = np.array([clean[col] for col in gs['cols']], dtype=float)
        g_z = (g_vec - np.asarray(gs['mean'], float)) / np.asarray(gs['std'], float)
        pca_mean = np.asarray(gs['pca_mean'], float)
        pca_comp = np.asarray(gs['pca_components'], float)
        pc1 = float(((g_z - pca_mean) @ pca_comp.T)[0])
        feats.append((pc1 - gs['pc_mean']) / gs['pc_std'])

    for col in pre_state['scalar_cols']:
        m, s = pre_state['stats'][col]
        feats.append((clean[col] - m) / s)

    for col in ('overnight_gap_adr', 'd_vwap_rth'):
        m, s = pre_state['stats'][col]
        z = (clean[col] - m) / s
        feats.append(is_ib * z)
        feats.append((1.0 - is_ib) * z)

    mo = clean['month']
    feats.append(float(np.sin(2.0 * np.pi * mo / 12.0)))
    feats.append(float(np.cos(2.0 * np.pi * mo / 12.0)))
    wd = int(round(clean['weekday']))
    for d_val in (1, 2, 3, 4):
        feats.append(1.0 if wd == d_val else 0.0)

    return np.asarray(feats, dtype=float), n_missing


def _predict_linear(x, mdl_dict):
    return float(np.dot(x, np.asarray(mdl_dict['coef'], float)) + float(mdl_dict['intercept']))


def _predict_logit_prob(x, mdl_dict):
    z = _predict_linear(x, mdl_dict)
    if z >= 0:
        ez = np.exp(-z)
        return float(1.0 / (1.0 + ez))
    ez = np.exp(z)
    return float(ez / (1.0 + ez))


def advise(model, entry_inputs, point_inputs=None, pt_type=None):
    """Pure inference from frozen model.json (no bars, no book).

    At entry (point_inputs is None): returns predicted P0, P1-P0, P2-P0, call in {take, skip}, plan, n_missing.
    At a decision point: returns p_target_first, p_hold_beats_exit, p_ends_loser, pred_*_diff, call, n_missing.
    """
    if point_inputs is None or pt_type is None:
        em = model['entry']
        x, n_missing = _transform_single_from_model(
            entry_inputs, em['preprocessor'], model['medians']['entry'], ALL_ENTRY_INPUTS
        )
        p0 = _predict_linear(x, em['models']['p0'])
        d1 = _predict_linear(x, em['models']['d1'])
        d2 = _predict_linear(x, em['models']['d2'])
        m_entry = float(model['margins']['entry'])
        if not np.isfinite(p0) or p0 <= m_entry:
            call = 'skip'
            plan = 'none'
        else:
            call = 'take'
            if d1 >= d2 and d1 > 0.0:
                plan = 'P1'
            elif d2 > d1 and d2 > 0.0:
                plan = 'P2'
            else:
                plan = 'P0'
        return {
            'pred_p0': float(p0),
            'pred_p1_diff': float(d1),
            'pred_p2_diff': float(d2),
            'call': call,
            'plan': plan,
            'n_missing': int(n_missing),
        }

    pm = model['points'][pt_type]
    combined = dict(entry_inputs)
    combined.update(point_inputs)
    meds = dict(model['medians']['entry'])
    meds.update(model['medians']['points'][pt_type])
    all_cols = ALL_ENTRY_INPUTS + ALL_INTRADE_INPUTS

    x, n_missing = _transform_single_from_model(combined, pm['preprocessor'], meds, all_cols)
    p_tgt = _predict_logit_prob(x, pm['models']['target_before_stop'])
    p_hbe = _predict_logit_prob(x, pm['models']['hold_beats_exit'])
    p_los = _predict_logit_prob(x, pm['models']['ends_loser'])
    pred_ex = _predict_linear(x, pm['models']['exit'])
    pred_be = _predict_linear(x, pm['models']['be'])

    if 'prev' in pm['models']:
        if pm['prev_preprocessor'] is not None:
            x_prev, _ = _transform_single_from_model(combined, pm['prev_preprocessor'], meds, all_cols)
        else:
            x_prev = x
        pred_prev = _predict_linear(x_prev, pm['models']['prev'])
    else:
        pred_prev = float('nan')

    m_intrade = float(model['margins']['intrade'])
    best_act = 'hold'
    best_gain = m_intrade
    if pred_ex > best_gain:
        best_gain = pred_ex
        best_act = 'bank'
    if pred_be > best_gain:
        best_gain = pred_be
        best_act = 'breakeven'
    if np.isfinite(pred_prev) and pred_prev > best_gain:
        best_gain = pred_prev
        best_act = 'trail'

    return {
        'pt_type': str(pt_type),
        'p_target_first': float(p_tgt),
        'p_hold_beats_exit': float(p_hbe),
        'p_ends_loser': float(p_los),
        'pred_exit_diff': float(pred_ex),
        'pred_be_diff': float(pred_be),
        'pred_prev_diff': float(pred_prev),
        'call': best_act,
        'n_missing': int(n_missing),
    }


def _load_fit_frames():
    E = _load_saved_book()
    TR = pd.read_parquet(BRM.TRADES_OUT)
    PT = pd.read_parquet(BRM.POINTS_OUT)
    MF = pd.read_parquet(BRM.MAP_FACTORS_PATH)
    assert len(TR) == 4063 and len(MF) == 4063 and len(PT) == 14683
    assert (TR['ns'].to_numpy() == MF['ns'].to_numpy()).all()

    B = BRM.V.frame('NQ', 'calib')
    B = B[B['ns'] <= BRM.CUTOFF_NS].reset_index(drop=True)
    d_over_adr, edge_vs_pclose_adr = _compute_extra_entry_features(TR, E, B)
    del B
    gc.collect()

    merge_cols = [c for c in BRM.ALLOWLIST_ENTRY if c not in ('cell', 'side', 'adr')]
    entry_df = MF[merge_cols].copy()
    TR_feat = pd.concat([TR.reset_index(drop=True), entry_df.reset_index(drop=True)], axis=1)
    TR_feat['d_over_adr'] = d_over_adr
    TR_feat['edge_vs_pclose_adr'] = edge_vs_pclose_adr
    assert not TR_feat.columns.duplicated().any(), f'duplicate cols in TR_feat: {TR_feat.columns[TR_feat.columns.duplicated()].tolist()}'

    PT_feat = PT.merge(
        TR_feat[['trade_idx', 'adr'] + merge_cols + EXTRA_ENTRY_COLS],
        on='trade_idx',
        how='left',
    ).sort_values(['trade_idx', 'pt_ns', 'pt_type']).reset_index(drop=True)
    assert not PT_feat.columns.duplicated().any(), f'duplicate cols in PT_feat: {PT_feat.columns[PT_feat.columns.duplicated()].tolist()}'
    return TR_feat, PT_feat


def fit():
    look_id = _require_look()
    TR_feat, PT_feat = _load_fit_frames()

    # 1. Entry models (all 4,063 trades)
    d_ts = TR_feat['entry_ns'].to_numpy(np.int64)
    e_ts = TR_feat['exit_ns'].to_numpy(np.int64)
    y_p0 = TR_feat['usd_p0'].to_numpy(float)
    y_d1 = TR_feat['usd_p1'].to_numpy(float) - y_p0
    y_d2 = TR_feat['usd_p2'].to_numpy(float) - y_p0

    a_p0, oof_p0 = BRM._tune_and_oof_ridge(TR_feat, y_p0, d_ts, e_ts, extra_cols=EXTRA_ENTRY_COLS)
    a_d1, oof_d1 = BRM._tune_and_oof_ridge(TR_feat, y_d1, d_ts, e_ts, extra_cols=EXTRA_ENTRY_COLS)
    a_d2, oof_d2 = BRM._tune_and_oof_ridge(TR_feat, y_d2, d_ts, e_ts, extra_cols=EXTRA_ENTRY_COLS)

    st_entry = BRM._fit_preprocessor(TR_feat, extra_cols=EXTRA_ENTRY_COLS)
    X_e, fnames_e = BRM._transform_features(TR_feat, st_entry)
    m_p0 = Ridge(alpha=a_p0).fit(X_e, y_p0)
    m_d1 = Ridge(alpha=a_d1).fit(X_e, y_d1)
    m_d2 = Ridge(alpha=a_d2).fit(X_e, y_d2)

    penalties = {'entry': {'p0_alpha': a_p0, 'd1_alpha': a_d1, 'd2_alpha': a_d2}, 'points': {}}
    top_weights = {
        'entry_p0': _top_weights(fnames_e, m_p0.coef_, 10),
        'entry_d1': _top_weights(fnames_e, m_d1.coef_, 10),
        'entry_d2': _top_weights(fnames_e, m_d2.coef_, 10),
    }

    # 2. In-trade point models
    extra_pt = EXTRA_ENTRY_COLS + ALL_INTRADE_INPUTS
    pts_by_trade = {}
    for idx, row in PT_feat.iterrows():
        pts_by_trade.setdefault(int(row['trade_idx']), []).append((idx, row.to_dict()))

    oof_pt_preds = {}
    point_models_json = {}
    point_medians_json = {}
    cal_tables = {'hold_beats_exit': {}, 'ends_loser': {}, 'target_before_stop': {}}
    pt_counts = {}

    for pt in BRM.POINT_TYPES:
        sub_idx = np.flatnonzero(PT_feat['pt_type'].to_numpy() == pt)
        DF_pt = PT_feat.iloc[sub_idx].reset_index(drop=True)
        pt_counts[pt] = int(len(DF_pt))
        pt_d_ts = DF_pt['pt_ns'].to_numpy(np.int64)
        pt_e_ts = DF_pt['p0_exit_ns'].to_numpy(np.int64)

        y_tgt = DF_pt['target_before_stop'].to_numpy(int)
        y_hbe = (DF_pt['usd_hold'].to_numpy(float) > DF_pt['usd_exit'].to_numpy(float)).astype(int)
        y_los = (DF_pt['usd_hold'].to_numpy(float) < 0.0).astype(int)
        y_ex = DF_pt['usd_exit'].to_numpy(float) - DF_pt['usd_hold'].to_numpy(float)
        y_be = DF_pt['usd_tighten_be'].to_numpy(float) - DF_pt['usd_hold'].to_numpy(float)

        c_tgt = BRM._tune_and_oof_logit(DF_pt, y_tgt, pt_d_ts, pt_e_ts, extra_cols=extra_pt)
        c_hbe = BRM._tune_and_oof_logit(DF_pt, y_hbe, pt_d_ts, pt_e_ts, extra_cols=extra_pt)
        c_los = BRM._tune_and_oof_logit(DF_pt, y_los, pt_d_ts, pt_e_ts, extra_cols=extra_pt)

        oof_tgt = _oof_logit_probs(DF_pt, y_tgt, pt_d_ts, pt_e_ts, c_tgt, extra_pt)
        oof_hbe = _oof_logit_probs(DF_pt, y_hbe, pt_d_ts, pt_e_ts, c_hbe, extra_pt)
        oof_los = _oof_logit_probs(DF_pt, y_los, pt_d_ts, pt_e_ts, c_los, extra_pt)

        for cname, y_arr, p_arr in (
            ('target_before_stop', y_tgt, oof_tgt),
            ('hold_beats_exit', y_hbe, oof_hbe),
            ('ends_loser', y_los, oof_los),
        ):
            v = np.isfinite(p_arr)
            cal_tables[cname][pt] = BRM._calibration_table(y_arr[v], p_arr[v]) if v.any() else []

        a_ex, oof_ex = BRM._tune_and_oof_ridge(DF_pt, y_ex, pt_d_ts, pt_e_ts, extra_cols=extra_pt)
        a_be, oof_be = BRM._tune_and_oof_ridge(DF_pt, y_be, pt_d_ts, pt_e_ts, extra_cols=extra_pt)

        has_prev = np.isfinite(DF_pt['usd_tighten_prev'].to_numpy(float))
        if has_prev.sum() >= 40:
            DF_prev = DF_pt[has_prev].reset_index(drop=True)
            y_prev = DF_prev['usd_tighten_prev'].to_numpy(float) - DF_prev['usd_hold'].to_numpy(float)
            a_prev, oof_prev_sub = BRM._tune_and_oof_ridge(
                DF_prev, y_prev,
                DF_prev['pt_ns'].to_numpy(np.int64),
                DF_prev['p0_exit_ns'].to_numpy(np.int64),
                extra_cols=extra_pt,
            )
            oof_prev = np.full(len(DF_pt), np.nan)
            oof_prev[has_prev] = oof_prev_sub
        else:
            a_prev = None
            oof_prev = np.full(len(DF_pt), np.nan)

        for local_i, global_i in enumerate(sub_idx):
            oof_pt_preds[int(global_i)] = dict(
                exit=float(oof_ex[local_i]) if np.isfinite(oof_ex[local_i]) else -np.inf,
                be=float(oof_be[local_i]) if np.isfinite(oof_be[local_i]) else -np.inf,
                prev=float(oof_prev[local_i]) if np.isfinite(oof_prev[local_i]) else np.nan,
            )

        st_pt = BRM._fit_preprocessor(DF_pt, extra_cols=extra_pt)
        X_pt, fnames_pt = BRM._transform_features(DF_pt, st_pt)
        clf_tgt = LogisticRegression(C=c_tgt, max_iter=500).fit(X_pt, y_tgt)
        clf_hbe = LogisticRegression(C=c_hbe, max_iter=500).fit(X_pt, y_hbe)
        clf_los = LogisticRegression(C=c_los, max_iter=500).fit(X_pt, y_los)
        m_ex = Ridge(alpha=a_ex).fit(X_pt, y_ex)
        m_be = Ridge(alpha=a_be).fit(X_pt, y_be)

        models_pt = {
            'target_before_stop': {'coef': clf_tgt.coef_[0].tolist(), 'intercept': float(clf_tgt.intercept_[0])},
            'hold_beats_exit': {'coef': clf_hbe.coef_[0].tolist(), 'intercept': float(clf_hbe.intercept_[0])},
            'ends_loser': {'coef': clf_los.coef_[0].tolist(), 'intercept': float(clf_los.intercept_[0])},
            'exit': {'coef': m_ex.coef_.tolist(), 'intercept': float(m_ex.intercept_)},
            'be': {'coef': m_be.coef_.tolist(), 'intercept': float(m_be.intercept_)},
        }
        prev_pre_json = None
        if a_prev is not None:
            st_prev = BRM._fit_preprocessor(DF_pt[has_prev], extra_cols=extra_pt)
            X_prev, fnames_prev = BRM._transform_features(DF_pt[has_prev], st_prev)
            y_prev_f = DF_pt[has_prev]['usd_tighten_prev'].to_numpy(float) - DF_pt[has_prev]['usd_hold'].to_numpy(float)
            m_prev = Ridge(alpha=a_prev).fit(X_prev, y_prev_f)
            models_pt['prev'] = {'coef': m_prev.coef_.tolist(), 'intercept': float(m_prev.intercept_)}
            prev_pre_json = _serialize_preprocessor(st_prev)
            top_weights[f'pt_{pt}_prev'] = _top_weights(fnames_prev, m_prev.coef_, 10)

        penalties['points'][pt] = {
            'target_before_stop_C': c_tgt,
            'hold_beats_exit_C': c_hbe,
            'ends_loser_C': c_los,
            'exit_alpha': a_ex,
            'be_alpha': a_be,
            'prev_alpha': a_prev,
        }
        top_weights[f'pt_{pt}_target_before_stop'] = _top_weights(fnames_pt, clf_tgt.coef_[0], 10)
        top_weights[f'pt_{pt}_hold_beats_exit'] = _top_weights(fnames_pt, clf_hbe.coef_[0], 10)
        top_weights[f'pt_{pt}_ends_loser'] = _top_weights(fnames_pt, clf_los.coef_[0], 10)
        top_weights[f'pt_{pt}_exit'] = _top_weights(fnames_pt, m_ex.coef_, 10)
        top_weights[f'pt_{pt}_be'] = _top_weights(fnames_pt, m_be.coef_, 10)

        point_models_json[pt] = {
            'preprocessor': _serialize_preprocessor(st_pt),
            'prev_preprocessor': prev_pre_json,
            'feature_names': fnames_pt,
            'models': models_pt,
        }
        point_medians_json[pt] = _medians_dict(DF_pt, ALL_INTRADE_INPUTS)

    # 3. Tune decision margins on full-window OOF predictions (exact run() grid)
    best_me, best_mi = 0.0, 5.0
    best_daily = -np.inf
    for me in BRM.ENTRY_MARGINS:
        for mi in BRM.INTRADE_MARGINS:
            u_tr, _ = BRM._simulate_policy_usd(TR_feat, pts_by_trade, oof_p0, oof_d1, oof_d2, oof_pt_preds, me, mi)
            _, dv = BRM._daily_series(TR_feat['trade_date'], u_tr)
            dm = float(np.mean(dv))
            if dm > best_daily:
                best_daily = dm
                best_me, best_mi = float(me), float(mi)

    model_obj = {
        'version': 'row396_stage1_v1',
        'look': look_id,
        'n_trades': int(len(TR_feat)),
        'n_points': int(len(PT_feat)),
        'entry_inputs': ALL_ENTRY_INPUTS,
        'intrade_inputs': ALL_INTRADE_INPUTS,
        'penalties': penalties,
        'margins': {'entry': best_me, 'intrade': best_mi, 'oof_daily_usd': round(best_daily, 2)},
        'medians': {
            'entry': _medians_dict(TR_feat, ALL_ENTRY_INPUTS),
            'points': point_medians_json,
        },
        'entry': {
            'preprocessor': _serialize_preprocessor(st_entry),
            'feature_names': fnames_e,
            'models': {
                'p0': {'coef': m_p0.coef_.tolist(), 'intercept': float(m_p0.intercept_)},
                'd1': {'coef': m_d1.coef_.tolist(), 'intercept': float(m_d1.intercept_)},
                'd2': {'coef': m_d2.coef_.tolist(), 'intercept': float(m_d2.intercept_)},
            },
        },
        'points': point_models_json,
    }

    os.makedirs(ADVISOR_DIR, exist_ok=True)
    with open(MODEL_OUT, 'w') as f:
        json.dump(model_obj, f, indent=2)
    sha = hashlib.sha256(open(MODEL_OUT, 'rb').read()).hexdigest()
    with open(SHA_OUT, 'w') as f:
        f.write(f'{sha}\n')

    fit_result = {
        'look': look_id,
        'model_sha256': sha,
        'counts': {'trades': int(len(TR_feat)), 'points_total': int(len(PT_feat)), 'points_by_type': pt_counts},
        'penalties': penalties,
        'margins': model_obj['margins'],
        'calibration': cal_tables,
        'top_weights': top_weights,
    }
    with open(FIT_RESULT_OUT, 'w') as f:
        json.dump(fit_result, f, indent=2)

    print(f'FIT OK (look {look_id}): trades={len(TR_feat)} points={len(PT_feat)} sha256={sha[:16]}...')
    print('PENALTIES entry:', penalties['entry'], 'margins:', model_obj['margins'])
    for pt in BRM.POINT_TYPES:
        print(f'PENALTIES {pt}:', penalties['points'][pt])
    for cname in ('hold_beats_exit', 'ends_loser'):
        print(f'CALIBRATION {cname} at 1r (OOF):')
        for row in cal_tables[cname].get('1r', []):
            print(f"  {row['decile']}: n={row['n']} pred={row['pred_mean']:.4f} actual={row['actual_mean']:.4f}")
        for pt in BRM.POINT_TYPES:
            if pt == '1r':
                continue
            bins = cal_tables[cname].get(pt, [])
            if bins:
                print(f"  {cname} {pt}: low={bins[0]['pred_mean']:.3f}->{bins[0]['actual_mean']:.3f} (n={bins[0]['n']}) | high={bins[-1]['pred_mean']:.3f}->{bins[-1]['actual_mean']:.3f} (n={bins[-1]['n']})")
    print('TOP 5 entry_p0:', [(x['feature'], x['std_coef']) for x in top_weights['entry_p0'][:5]])
    for key in ('pt_1r_hold_beats_exit', 'pt_1r_ends_loser', 'pt_1r_exit', 'pt_1r_be', 'pt_1r_prev'):
        print(f'TOP 5 {key}:', [(x['feature'], x['std_coef']) for x in top_weights.get(key, [])[:5]])


def selftest():
    checks = []

    # 1-4. Synthetic bar tests routed through trade_walk()
    n_bars = 10
    ns = np.array([pd.Timestamp('2020-01-03 14:30:00', tz='UTC').value + i * BRM.MIN for i in range(n_bars)], dtype=np.int64)
    o = np.full(n_bars, 100.0)
    h = np.full(n_bars, 101.0)
    l = np.full(n_bars, 99.0)
    c = np.full(n_bars, 100.5)
    vol = np.full(n_bars, 100.0)
    e, tg0, stp0, side, adr = 100.0, 116.0, 96.0, 1, 50.0

    # 1. Milestone bar (+1R=104) also hits original stop (96) -> stop-first at 96
    h1, l1 = h.copy(), l.copy()
    h1[2], l1[2] = 105.0, 95.0
    r1 = trade_walk(ns, o, h1, l1, c, 1, n_bars, side, e, stp0, tg0, adr)
    p0_1 = r1['plans']['P0']
    checks.append(('trade_walk: milestone bar walked with original stop (stop-first)', p0_1['code'] == -1 and p0_1['exit_bar_idx'] == 2 and abs(p0_1['gross'] - (-4.0)) < 1e-9))

    # 2. Tightened stop applies from NEXT bar only: bar 2 reaches +1R (104) and dips to 98 (< BE=100),
    #    bar 3 stays above BE, bar 4 hits BE (99.5) -> tighten_be exits at 100.0, NOT bar 2!
    h2, l2 = h.copy(), l.copy()
    h2[2], l2[2] = 104.5, 98.0
    h2[3], l2[3] = 106.0, 100.5
    h2[4], l2[4] = 101.0, 99.5
    r2 = trade_walk(ns, o, h2, l2, c, 1, n_bars, side, e, stp0, tg0, adr)
    pt_1r_2 = [p for p in r2['points'] if p['pt_type'] == '1r'][0]
    checks.append(('trade_walk: tightened stop applies from next bar only', r2['plans']['P0']['code'] == 0 and pt_1r_2['pt_bar_idx'] == 2 and abs(pt_1r_2['usd_tighten_be'] - BRM._to_usd(0.0, adr)) < 1e-9))

    # 3. Exit at decision bar k=2 fills at next bar open o[3]
    o3 = o.copy()
    o3[3] = 103.25
    r3 = trade_walk(ns, o3, h2, l2, c, 1, n_bars, side, e, stp0, tg0, adr)
    pt_1r_3 = [p for p in r3['points'] if p['pt_type'] == '1r'][0]
    checks.append(('trade_walk: exit at bar k fills at next bar open o[k+1]', abs(pt_1r_3['usd_exit'] - BRM._to_usd(3.25, adr)) < 1e-9))

    # 4. Gap through tightened stop fills at open (cv-030)
    o4, h4, l4 = o.copy(), h.copy(), l.copy()
    h4[2], l4[2] = 104.5, 100.5
    o4[3], h4[3], l4[3] = 98.25, 99.0, 97.5
    r4 = trade_walk(ns, o4, h4, l4, c, 1, n_bars, side, e, stp0, tg0, adr)
    pt_1r_4 = [p for p in r4['points'] if p['pt_type'] == '1r'][0]
    checks.append(('trade_walk: gap through tightened stop fills at open (cv-030)', abs(pt_1r_4['usd_tighten_be'] - BRM._to_usd(-1.75, adr)) < 1e-9))

    # 5. Causal leak check
    td = np.array([pd.Timestamp('2020-01-03').to_datetime64()] * n_bars)
    clk = np.arange(571, 571 + n_bars)
    B_syn = pd.DataFrame({'ns': ns, 'trade_date': td, 'clock': clk, 'open': o, 'high': h2, 'low': l2, 'close': c, 'volume': vol})
    nq_clean = BRM._build_nq_session_structures(B_syn)
    adv_clean = max(0.0, e - np.min(l2[1:3]))
    in_clean = BRM._compute_in_trade_nq_inputs(nq_clean, 0, 1, 2, side, e, 4.0, adr, adv_clean, 0, 1.125, td[0])
    l2_mut = l2.copy()
    l2_mut[3] = 97.0
    B_mut = B_syn.copy()
    B_mut['low'] = l2_mut
    nq_mut = BRM._build_nq_session_structures(B_mut)
    in_mut = BRM._compute_in_trade_nq_inputs(nq_mut, 0, 1, 2, side, e, 4.0, adr, max(0.0, e - np.min(l2_mut[1:3])), 0, 1.125, td[0])
    in_leaky = BRM._compute_in_trade_nq_inputs(nq_mut, 0, 1, 2, side, e, 4.0, adr, max(0.0, e - np.min(l2_mut[1:4])), 0, 1.125, td[0])
    checks.append(('causal input invariant to future bar & leaky bar detected', np.isclose(in_clean['worst_dd_r'], in_mut['worst_dd_r']) and not np.isclose(in_clean['worst_dd_r'], in_leaky['worst_dd_r'])))

    # 6. advise() on 50 complete training rows matches fitted sklearn pipeline within 1e-9
    assert os.path.exists(MODEL_OUT) and os.path.exists(SHA_OUT), 'run fit before selftest'
    sha_saved = open(SHA_OUT).read().strip()
    sha_disk = hashlib.sha256(open(MODEL_OUT, 'rb').read()).hexdigest()
    model = json.load(open(MODEL_OUT))

    TR_feat, PT_feat = _load_fit_frames()
    tr_complete = TR_feat.dropna(subset=ALL_ENTRY_INPUTS).tail(50).reset_index(drop=True)
    assert len(tr_complete) == 50
    st_e = BRM._fit_preprocessor(TR_feat, extra_cols=EXTRA_ENTRY_COLS)
    X_e_all, _ = BRM._transform_features(TR_feat, st_e)
    X_e_50, _ = BRM._transform_features(tr_complete, st_e)
    y_p0 = TR_feat['usd_p0'].to_numpy(float)
    y_d1 = TR_feat['usd_p1'].to_numpy(float) - y_p0
    y_d2 = TR_feat['usd_p2'].to_numpy(float) - y_p0
    m_p0 = Ridge(alpha=model['penalties']['entry']['p0_alpha']).fit(X_e_all, y_p0)
    m_d1 = Ridge(alpha=model['penalties']['entry']['d1_alpha']).fit(X_e_all, y_d1)
    m_d2 = Ridge(alpha=model['penalties']['entry']['d2_alpha']).fit(X_e_all, y_d2)
    sk_p0, sk_d1, sk_d2 = m_p0.predict(X_e_50), m_d1.predict(X_e_50), m_d2.predict(X_e_50)

    max_err_entry = 0.0
    for i in range(50):
        row = {c: tr_complete.iloc[i][c] for c in ALL_ENTRY_INPUTS}
        adv = advise(model, row)
        max_err_entry = max(max_err_entry, abs(adv['pred_p0'] - sk_p0[i]), abs(adv['pred_p1_diff'] - sk_d1[i]), abs(adv['pred_p2_diff'] - sk_d2[i]))
        assert adv['n_missing'] == 0
    checks.append((f'advise() entry 50 rows == sklearn pipeline (max_err={max_err_entry:.2e})', max_err_entry < 1e-9))

    pt_1r = PT_feat[PT_feat['pt_type'] == '1r'].reset_index(drop=True)
    pt_complete = pt_1r.dropna(subset=ALL_ENTRY_INPUTS + ALL_INTRADE_INPUTS + ['usd_tighten_prev']).tail(50).reset_index(drop=True)
    assert len(pt_complete) == 50
    extra_pt = EXTRA_ENTRY_COLS + ALL_INTRADE_INPUTS
    st_pt = BRM._fit_preprocessor(pt_1r, extra_cols=extra_pt)
    X_pt_all, _ = BRM._transform_features(pt_1r, st_pt)
    X_pt_50, _ = BRM._transform_features(pt_complete, st_pt)
    p1r = model['penalties']['points']['1r']
    clf_tgt = LogisticRegression(C=p1r['target_before_stop_C'], max_iter=500).fit(X_pt_all, pt_1r['target_before_stop'].to_numpy(int))
    clf_hbe = LogisticRegression(C=p1r['hold_beats_exit_C'], max_iter=500).fit(X_pt_all, (pt_1r['usd_hold'].to_numpy(float) > pt_1r['usd_exit'].to_numpy(float)).astype(int))
    clf_los = LogisticRegression(C=p1r['ends_loser_C'], max_iter=500).fit(X_pt_all, (pt_1r['usd_hold'].to_numpy(float) < 0.0).astype(int))
    m_ex = Ridge(alpha=p1r['exit_alpha']).fit(X_pt_all, pt_1r['usd_exit'].to_numpy(float) - pt_1r['usd_hold'].to_numpy(float))
    m_be = Ridge(alpha=p1r['be_alpha']).fit(X_pt_all, pt_1r['usd_tighten_be'].to_numpy(float) - pt_1r['usd_hold'].to_numpy(float))

    has_prev = np.isfinite(pt_1r['usd_tighten_prev'].to_numpy(float))
    st_prev = BRM._fit_preprocessor(pt_1r[has_prev], extra_cols=extra_pt)
    X_prev_all, _ = BRM._transform_features(pt_1r[has_prev], st_prev)
    X_prev_50, _ = BRM._transform_features(pt_complete, st_prev)
    m_prev = Ridge(alpha=p1r['prev_alpha']).fit(X_prev_all, pt_1r[has_prev]['usd_tighten_prev'].to_numpy(float) - pt_1r[has_prev]['usd_hold'].to_numpy(float))

    sk_pt = (
        clf_tgt.predict_proba(X_pt_50)[:, 1],
        clf_hbe.predict_proba(X_pt_50)[:, 1],
        clf_los.predict_proba(X_pt_50)[:, 1],
        m_ex.predict(X_pt_50),
        m_be.predict(X_pt_50),
        m_prev.predict(X_prev_50),
    )
    max_err_pt = 0.0
    for i in range(50):
        erow = {c: pt_complete.iloc[i][c] for c in ALL_ENTRY_INPUTS}
        prow = {c: pt_complete.iloc[i][c] for c in ALL_INTRADE_INPUTS}
        adv = advise(model, erow, prow, '1r')
        max_err_pt = max(
            max_err_pt,
            abs(adv['p_target_first'] - sk_pt[0][i]),
            abs(adv['p_hold_beats_exit'] - sk_pt[1][i]),
            abs(adv['p_ends_loser'] - sk_pt[2][i]),
            abs(adv['pred_exit_diff'] - sk_pt[3][i]),
            abs(adv['pred_be_diff'] - sk_pt[4][i]),
            abs(adv['pred_prev_diff'] - sk_pt[5][i]),
        )
        assert adv['n_missing'] == 0
    checks.append((f'advise() 1r point 50 rows == sklearn pipeline (max_err={max_err_pt:.2e})', max_err_pt < 1e-9))

    # 7. All-NaN inputs
    nan_e = {c: np.nan for c in ALL_ENTRY_INPUTS}
    nan_p = {c: np.nan for c in ALL_INTRADE_INPUTS}
    res_nan_e = advise(model, nan_e)
    res_nan_p = advise(model, nan_e, nan_p, '1r')
    checks.append(('advise() all-NaN entry & point returns valid calls with exact n_missing', res_nan_e['n_missing'] == len(ALL_ENTRY_INPUTS) and res_nan_p['n_missing'] == len(ALL_ENTRY_INPUTS) + len(ALL_INTRADE_INPUTS) and np.isfinite(res_nan_e['pred_p0']) and np.isfinite(res_nan_p['p_hold_beats_exit'])))

    # 8. Reload sha256 & identical predictions
    sha_reload = hashlib.sha256(open(MODEL_OUT, 'rb').read()).hexdigest()
    model_reload = json.load(open(MODEL_OUT))
    erow0 = {c: tr_complete.iloc[0][c] for c in ALL_ENTRY_INPUTS}
    checks.append(('model.json reload sha256 & predictions identical', sha_saved == sha_disk == sha_reload and advise(model, erow0) == advise(model_reload, erow0)))

    for name, passed in checks:
        print('PASS' if passed else 'FAIL', name)
    sys.exit(0 if all(p for _, p in checks) else 1)


def _parquet_footer_meta(path):
    """Read ONLY parquet footer metadata (schema, num_rows, row_group min/max stats) — zero data rows."""
    if not os.path.exists(path):
        return {'exists': False}
    st = os.stat(path)
    mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    pf = pq.ParquetFile(path)
    meta = pf.metadata
    names = pf.schema_arrow.names
    date_col = None
    for cand in ('trade_date', 'ts_utc', 'date', 'ns'):
        if cand in names:
            date_col = cand
            break
    min_val, max_val = None, None
    if date_col is not None and meta.num_row_groups > 0:
        col_idx = names.index(date_col)
        mins, maxs = [], []
        for rg in range(meta.num_row_groups):
            s = meta.row_group(rg).column(col_idx).statistics
            if s is not None and s.has_min_max:
                mins.append(s.min)
                maxs.append(s.max)
        if mins:
            min_val = str(min(mins))
            max_val = str(max(maxs))
    return {
        'exists': True,
        'mtime_utc': mtime,
        'num_rows': int(meta.num_rows),
        'date_col': date_col,
        'min_stat': min_val,
        'max_stat': max_val,
    }


def _file_stat_meta(path):
    if not os.path.exists(path):
        return {'exists': False}
    st = os.stat(path)
    return {
        'exists': True,
        'size_bytes': int(st.st_size),
        'mtime_utc': datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
    }


def _check_source(kind, path):
    if kind == 'parquet':
        m = _parquet_footer_meta(path)
        if not m['exists']:
            return 'absent', 'file missing', m
        mx = m.get('max_stat')
        if mx is not None:
            if mx > '2025-05-16':
                return 'live source present', f"parquet footer max({m['date_col']})={mx}", m
            return 'absent', f"parquet footer max({m['date_col']})={mx} <= 2025-05-16", m
        return 'unknown: needs a look by Claude', f"parquet footer has no min/max stats (mtime={m['mtime_utc']})", m
    if kind == 'parquet_glob':
        paths = sorted(glob.glob(path))
        if not paths:
            return 'absent', 'no matching files', {'count': 0}
        latest = max(paths, key=lambda p: os.stat(p).st_mtime)
        m = _parquet_footer_meta(latest)
        mx = m.get('max_stat')
        if mx is not None and mx > '2025-05-16':
            return 'live source present', f"{len(paths)} files; latest {os.path.basename(latest)} max={mx}", m
        return 'unknown: needs a look by Claude', f"{len(paths)} files; latest {os.path.basename(latest)} mtime={m.get('mtime_utc')} (footer max={mx})", m
    if kind == 'csv':
        m = _file_stat_meta(path)
        if not m['exists']:
            return 'absent', 'file missing', m
        bname = os.path.basename(path)
        if '20250516' in bname or '2016_2025' in bname or '2010_2025' in bname:
            return 'unknown: needs a look by Claude', f"filename {bname} suggests 2025 cutoff; mtime={m['mtime_utc']}", m
        return 'unknown: needs a look by Claude', f"CSV metadata only (no row read); mtime={m['mtime_utc']}", m
    if kind == 'calendar':
        return 'live source present', 'deterministic exchange/calendar rule (exchange_calendars XNYS / 3rd Friday)', {'deterministic': True}
    if kind == 'live_trade':
        return 'live source present', 'computed from live trade/bar stream', {'live_stream': True}
    return 'unknown: needs a look by Claude', 'unclassified source', {}


def inventory():
    sm_dir = TMF.SM_DIR
    iv_dir = TMF.IV_DIR
    stitched_dir = os.path.join(MAIN_ROOT, 'scratch', 'quant', 'roll')
    tpm_dir = os.path.join(MAIN_ROOT, 'scratch', 'edge_plan', 'trade_path_map')
    q_data = os.path.join(MAIN_ROOT, 'scripts', 'quant', 'data')

    nq_stitched = os.path.join(stitched_dir, 'stitched_1m_NQ.parquet')
    es_stitched = os.path.join(stitched_dir, 'stitched_1m_ES.parquet')
    rty_stitched = os.path.join(stitched_dir, 'stitched_1m_RTY.parquet')
    zn_stitched = os.path.join(sm_dir, 'stitched_1m_ZN.parquet')
    e6_stitched = os.path.join(sm_dir, 'stitched_1m_6E.parquet')
    vx_glob = os.path.join(sm_dir, 'bars_1m', 'VX*_FUT_CFE.parquet')
    vix_pq = os.path.join(tpm_dir, 'vix_daily.parquet')
    gex_csv = TMF.GEX_CSV
    vxn_csv = os.path.join(iv_dir, 'iv_daily_VXN.csv')
    vix_csv = os.path.join(iv_dir, 'iv_daily_VIX.csv')
    roll_nq = TMF.ROLL_NQ_PATH
    fomc_csv = os.path.join(q_data, 'fomc_scheduled_2010_2025.csv')
    cpi_nfp_csv = os.path.join(q_data, 'us_cpi_empsit_release_dates_2016_2025.csv')

    specs = [
        # 41 allowlist + 2 extra entry inputs
        ('cell', 'entry', 'trade_path_map.py:run / live detector', 'live_trade', 'live break event (IB_BO/ON_BO)'),
        ('side', 'entry', 'trade_path_map.py:run / live detector', 'live_trade', 'live break event (+1/-1)'),
        ('entry_min_et', 'entry', 'trade_path_map.py:run', 'parquet', nq_stitched),
        ('min_to_close', 'entry', 'trade_path_map_factors.py:compute_plan_fixes', 'live_trade', '960 - entry_min_et'),
        ('adr', 'entry', 'trade_path_map.py:run / _adr20_by_session', 'parquet', nq_stitched),
        ('range_used', 'entry', 'trade_path_map.py:compute_range_used', 'parquet', nq_stitched),
        ('rvol30_clock', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('vix', 'entry', 'trade_path_map.py:compute_vix_tags', 'parquet', vix_pq),
        ('vix9d_ratio', 'entry', 'trade_path_map.py:compute_vix_tags', 'parquet', vix_pq),
        ('vxn_vix_ratio', 'entry', 'trade_path_map_factors.py:compute_daily_vol_tags', 'csv', vxn_csv),
        ('vx_front_minus_second', 'entry', 'trade_path_map_factors.py:compute_vx_tags', 'parquet_glob', vx_glob),
        ('vx_fms_chg_30m', 'entry', 'trade_path_map_factors.py:compute_vx_tags', 'parquet_glob', vx_glob),
        ('gex', 'entry', 'trade_path_map_factors.py:compute_daily_vol_tags', 'csv', gex_csv),
        ('es_confirm', 'entry', 'trade_path_map_factors.py:compute_other_index_tags', 'parquet', es_stitched),
        ('rty_confirm', 'entry', 'trade_path_map_factors.py:compute_other_index_tags', 'parquet', rty_stitched),
        ('nq_minus_es_sess_adr', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure+compute_other_index_tags', 'parquet', es_stitched),
        ('zn_ret_30m', 'entry', 'trade_path_map_factors.py:compute_macro_returns', 'parquet', zn_stitched),
        ('zn_ret_sess', 'entry', 'trade_path_map_factors.py:compute_macro_returns', 'parquet', zn_stitched),
        ('6e_ret_30m', 'entry', 'trade_path_map_factors.py:compute_macro_returns', 'parquet', e6_stitched),
        ('6e_ret_sess', 'entry', 'trade_path_map_factors.py:compute_macro_returns', 'parquet', e6_stitched),
        ('bb_rng', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('bb_close_loc', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('touches', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('pre30_range_adr', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('d_pd_high', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('d_pd_low', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('d_pd_vah', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('d_pd_val', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('d_pd_poc', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('overnight_gap_adr', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('d_vwap_rth', 'entry', 'trade_path_map_factors.py:compute_nq_break_and_structure', 'parquet', nq_stitched),
        ('cpi', 'entry', 'trade_path_map.py:run / bad_days.release_days', 'csv', cpi_nfp_csv),
        ('nfp', 'entry', 'trade_path_map.py:run / bad_days.release_days', 'csv', cpi_nfp_csv),
        ('fomc', 'entry', 'trade_path_map.py:run', 'csv', fomc_csv),
        ('opex_day', 'entry', 'trade_path_map_factors.py:compute_calendar_tags', 'calendar', 'exchange_calendars XNYS + 3rd Friday'),
        ('quad_witch', 'entry', 'trade_path_map_factors.py:compute_calendar_tags', 'calendar', 'exchange_calendars XNYS + 3rd Friday'),
        ('month_end', 'entry', 'trade_path_map_factors.py:compute_calendar_tags', 'calendar', 'exchange_calendars XNYS'),
        ('quarter_end', 'entry', 'trade_path_map_factors.py:compute_calendar_tags', 'calendar', 'exchange_calendars XNYS'),
        ('nq_roll_week', 'entry', 'trade_path_map_factors.py:compute_calendar_tags', 'parquet', roll_nq),
        ('month', 'entry', 'trade_path_map.py:run', 'calendar', 'trade_date.month'),
        ('weekday', 'entry', 'trade_path_map.py:run', 'calendar', 'trade_date.weekday'),
        ('d_over_adr', 'entry', 'break_run_advisor.py:_compute_extra_entry_features', 'live_trade', '4 * risk / adr'),
        ('edge_vs_pclose_adr', 'entry', 'break_run_advisor.py:_compute_extra_entry_features', 'parquet', nq_stitched),
        # 9 in-trade inputs
        ('minutes_since_entry', 'in_trade', 'break_run_model.py:_compute_in_trade_nq_inputs / trade_walk', 'live_trade', 'live NQ 1m bars'),
        ('worst_dd_r', 'in_trade', 'break_run_model.py:_compute_in_trade_nq_inputs / trade_walk', 'live_trade', 'live NQ 1m bars'),
        ('pace_r_per_min', 'in_trade', 'break_run_model.py:_compute_in_trade_nq_inputs / trade_walk', 'live_trade', 'live NQ 1m bars'),
        ('pullbacks_so_far', 'in_trade', 'break_run_model.py:_compute_in_trade_nq_inputs / trade_walk', 'live_trade', 'live NQ 1m bars'),
        ('es_confirm_now', 'in_trade', 'break_run_model.py:_eval_other_index_at_points', 'parquet', es_stitched),
        ('rty_confirm_now', 'in_trade', 'break_run_model.py:_eval_other_index_at_points', 'parquet', rty_stitched),
        ('nq_minus_es_since_entry', 'in_trade', 'break_run_model.py:_eval_other_index_at_points', 'parquet', es_stitched),
        ('vx_fms_chg_since_entry', 'in_trade', 'break_run_model.py:_eval_vx_chg_since_entry', 'parquet_glob', vx_glob),
        ('rvol_since_entry', 'in_trade', 'break_run_model.py:_compute_in_trade_nq_inputs', 'parquet', nq_stitched),
    ]

    cache = {}
    rows = []
    for name, grp, fn, kind, src in specs:
        key = (kind, src)
        if key not in cache:
            cache[key] = _check_source(kind, src)
        status, detail, meta = cache[key]
        rows.append({
            'input': name,
            'group': grp,
            'builder': fn,
            'source': src,
            'status': status,
            'detail': detail,
            'metadata': meta,
        })

    # Also record vix_csv metadata note for vxn_vix_ratio
    _ = _file_stat_meta(vix_csv)

    os.makedirs(ADVISOR_DIR, exist_ok=True)
    with open(INVENTORY_OUT, 'w') as f:
        json.dump(rows, f, indent=2)

    counts = {}
    for r in rows:
        counts[r['status']] = counts.get(r['status'], 0) + 1
    print('INVENTORY SUMMARY:', counts)
    print(f"{'INPUT':<26} {'GRP':<8} {'STATUS':<28} {'SOURCE'}")
    for r in rows:
        src_short = r['source'].replace(MAIN_ROOT + '/', '')
        print(f"{r['input']:<26} {r['group']:<8} {r['status']:<28} {src_short}")


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'walker-check':
        walker_check()
    elif cmd == 'fit':
        fit()
    elif cmd == 'selftest':
        selftest()
    elif cmd == 'inventory':
        inventory()
    else:
        print('Usage: break_run_advisor.py [walker-check|fit|selftest|inventory]')
        sys.exit(2)
