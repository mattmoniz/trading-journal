#!/usr/bin/env python3
"""Phase 2: In-the-moment per-signal skip model v2 on corrected _v2 VIX inputs (J114, shadow-only).

Prereg: docs/PHASE2_SKIP_V2_PREREG_20261126.md
Legacy model (scripts/fire_sim/signal_skip_ml.py, scratch/fire_sim/signal_skip_oos_rows.parquet,
scratch/onoff_journal/signal_skip_tags.jsonl) is kept strictly untouched as a running shadow record.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/signal_skip_ml_v2.py --run-explore
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/signal_skip_ml_v2.py --shadow-latest
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import psycopg2
from sklearn.inspection import permutation_importance

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))

import engine_b_ml as eb  # noqa: E402
import first_two_tell as FT  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import onoff_shadow_journal as OSJ  # noqa: E402
import signal_skip_ml as ssm  # noqa: E402
import switch_day_replay as SD  # noqa: E402

FAMILY_V2 = 'phase2_skip_v2_20261126'
MODEL_ID_V2 = 'p2_gbm_v2'
REF_V2 = 'phase2_skip_v2_20261126_explore'

VIX_V1_TO_V2 = {
    'vix_level': 'vix_level_v2',
    'vix_z20': 'vix_z20_v2',
    'vix_chg_1d': 'vix_chg_1d_v2',
    'vix1d_vix_pct60': 'vix1d_vix_pct60_v2',
}
VIX_V2_COLS = list(VIX_V1_TO_V2.values())
VIX_V1_COLS = list(VIX_V1_TO_V2.keys())
PREOPEN_FEATURE_COLS_V2 = [VIX_V1_TO_V2.get(c, c) for c in ssm.PREOPEN_FEATURE_COLS]

OOS_PARQUET_V2_REL = os.path.join('scratch', 'fire_sim', 'signal_skip_oos_rows_v2.parquet')
TAGS_JSONL_V2_REL = os.path.join('scratch', 'onoff_journal', 'signal_skip_tags_v2.jsonl')


def attach_v2_macro_features(feat_df, sources):
    """Attach J111 _v2 IV/VIX columns from engine_b_ml.build_macro_features_for_session (hr-022, hr-040)."""
    out = feat_df.copy()
    if len(out) == 0:
        for c in (*VIX_V2_COLS, 'vix1d_vix_ratio_v2', 'vix1d_high_v2'):
            out[c] = np.array([], dtype=float)
        return out

    macro_v2_cache = {}
    for d_str, sess in sorted({(str(r.eff_session_date)[:10], str(r.sess)) for r in out.itertuples()}):
        macro_v2_cache[(d_str, sess)] = eb.build_macro_features_for_session(d_str, sess, sources)

    keys = list(zip(out['eff_session_date'].astype(str).str.slice(0, 10), out['sess'].astype(str)))
    for col in (*VIX_V2_COLS, 'vix1d_vix_ratio_v2', 'vix1d_high_v2'):
        out[col] = [float(macro_v2_cache[k][col]) for k in keys]
    return out


def build_fire_feature_table_v2(fires_df, sources):
    """Build causal per-fire feature matrix reusing legacy table + attaching J111 _v2 VIX inputs."""
    base = ssm.build_fire_feature_table(fires_df, sources)
    return attach_v2_macro_features(base, sources)


def get_feature_sets_v2(df):
    """Return the exact 4 feature sets with only the 4 VIX inputs swapped to _v2."""
    fam_cols = [c for c in df.columns if c.startswith('fam_')]
    full_cols = ssm.INTRADAY_FEATURE_COLS + PREOPEN_FEATURE_COLS_V2 + ssm.RATIO_FEATURE_COLS + fam_cols
    no_fam_cols = ssm.INTRADAY_FEATURE_COLS + PREOPEN_FEATURE_COLS_V2 + ssm.RATIO_FEATURE_COLS
    no_ratio_cols = ssm.INTRADAY_FEATURE_COLS + PREOPEN_FEATURE_COLS_V2 + fam_cols
    intraday_only_cols = ssm.INTRADAY_FEATURE_COLS + ssm.RATIO_FEATURE_COLS + fam_cols
    return {
        'FULL': full_cols,
        'NO_FAM': no_fam_cols,
        'NO_RATIO': no_ratio_cols,
        'INTRADAY_ONLY': intraday_only_cols,
    }


def _extract_vix_importances(m_log, m_gbm, full_cols, X_te_full, y_te, vix_cols):
    """Extract logistic coefs and GBM permutation importance for the specified VIX columns."""
    coefs = m_log.named_steps['clf'].coef_[0]
    coef_map = {f: float(c) for f, c in zip(full_cols, coefs)}
    perm = permutation_importance(m_gbm, X_te_full, y_te, n_repeats=10, random_state=42)
    perm_map = {f: float(imp) for f, imp in zip(full_cols, perm.importances_mean)}
    return {
        'log_coefs': {c: round(coef_map.get(c, 0.0), 5) for c in vix_cols},
        'gbm_perm': {c: round(perm_map.get(c, 0.0), 6) for c in vix_cols},
        'top_log': sorted(
            [{'feature': f, 'coef': round(float(c), 4)} for f, c in zip(full_cols, coefs)],
            key=lambda x: abs(x['coef']), reverse=True,
        )[:15],
        'top_gbm': sorted(
            [{'feature': f, 'importance': round(float(imp), 5)} for f, imp in zip(full_cols, perm.importances_mean)],
            key=lambda x: x['importance'], reverse=True,
        )[:15],
    }


def run_walk_forward_parametric(feat_df, fsets, warmup_sessions=ssm.WARMUP_SESSIONS, suffix='', vix_cols=None):
    """Weekly expanding-window walk-forward with exact legacy folds/models/seeds for a given feature set dict."""
    eb.assert_no_sealed_dates(feat_df['eff_session_date'], label='wf panel v2')
    all_dates = sorted(feat_df['eff_session_date'].astype(str).unique())
    if len(all_dates) <= warmup_sessions:
        raise ValueError(f'Not enough sessions ({len(all_dates)}) for warmup={warmup_sessions}')
    oos_dates = all_dates[warmup_sessions:]
    eb.assert_no_backfill_in_oos(oos_dates, label='wf OOS v2')

    weeks = []
    cur_wk = None
    cur_list = []
    for d in oos_dates:
        iso = pd.Timestamp(d).isocalendar()
        wk = (int(iso.year), int(iso.week))
        if wk != cur_wk:
            if cur_list:
                weeks.append(cur_list)
            cur_wk = wk
            cur_list = [d]
        else:
            cur_list.append(d)
    if cur_list:
        weeks.append(cur_list)

    vix_cols = list(vix_cols or VIX_V2_COLS)
    oos_frames = []
    fold_vix_imps = []
    last_artifacts = {}
    for wk_dates in weeks:
        wk_start = wk_dates[0]
        train_cutoff = SD.decision_time_for_session(wk_start, 'GLX')
        tr = feat_df[
            (feat_df['eff_session_date'].astype(str) < wk_start)
            & (feat_df['exit_abs'] < train_cutoff)
        ].reset_index(drop=True)
        te = feat_df[feat_df['eff_session_date'].astype(str).isin(wk_dates)].copy().reset_index(drop=True)
        if len(tr) < 50 or tr['y_skip'].nunique() < 2 or len(te) == 0:
            continue

        y_tr = tr['y_skip'].values
        groups_tr = tr['eff_session_date'].astype(str).values
        dol_tr = tr['dollars_LIVE'].values.astype(float)
        p01, p99 = np.quantile(dol_tr, [0.01, 0.99])
        dol_tr_win = np.clip(dol_tr, p01, p99)

        X_tr_full = tr[fsets['FULL']].values
        X_te_full = te[fsets['FULL']].values
        day_cv = list(ssm.DayBlockedTimeSeriesSplit(n_splits=3).split(X_tr_full, y_tr, groups_tr))

        m_log = ssm.make_p2_logistic(cv=day_cv)
        m_log.fit(X_tr_full, y_tr)
        p_tr_log = m_log.predict_proba(X_tr_full)[:, 1]
        p_te_log = m_log.predict_proba(X_te_full)[:, 1]
        thr_log = ssm.within_unit_quantile_thresholds(tr, p_tr_log, te, q=ssm.PRIMARY_Q)
        thr_log_90 = ssm.within_unit_quantile_thresholds(tr, p_tr_log, te, q=ssm.SENSITIVITY_Q)

        m_gbm = ssm.make_p2_gbm()
        m_gbm.fit(X_tr_full, y_tr)
        p_tr_gbm = m_gbm.predict_proba(X_tr_full)[:, 1]
        p_te_gbm = m_gbm.predict_proba(X_te_full)[:, 1]
        thr_gbm = ssm.within_unit_quantile_thresholds(tr, p_tr_gbm, te, q=ssm.PRIMARY_Q)
        thr_gbm_90 = ssm.within_unit_quantile_thresholds(tr, p_tr_gbm, te, q=ssm.SENSITIVITY_Q)

        ed_tr_log, ed_te_log = ssm.compute_edol_scores(tr, p_tr_log, te, p_te_log)
        thr_ed_log = ssm.within_unit_quantile_thresholds(tr, ed_tr_log, te, q=1.0 - ssm.PRIMARY_Q)
        ed_tr_gbm, ed_te_gbm = ssm.compute_edol_scores(tr, p_tr_gbm, te, p_te_gbm)
        thr_ed_gbm = ssm.within_unit_quantile_thresholds(tr, ed_tr_gbm, te, q=1.0 - ssm.PRIMARY_Q)

        m_dol = ssm.make_p2_gbm_dollars()
        m_dol.fit(X_tr_full, dol_tr_win)
        d_tr_pred = m_dol.predict(X_tr_full)
        d_te_pred = m_dol.predict(X_te_full)
        thr_dol = ssm.within_unit_quantile_thresholds(tr, d_tr_pred, te, q=1.0 - ssm.PRIMARY_Q)

        m_nf = ssm.make_p2_gbm()
        m_nf.fit(tr[fsets['NO_FAM']].values, y_tr)
        p_tr_nf = m_nf.predict_proba(tr[fsets['NO_FAM']].values)[:, 1]
        p_te_nf = m_nf.predict_proba(te[fsets['NO_FAM']].values)[:, 1]
        thr_nf = ssm.within_unit_quantile_thresholds(tr, p_tr_nf, te, q=ssm.PRIMARY_Q)

        m_nr_gbm = ssm.make_p2_gbm()
        m_nr_gbm.fit(tr[fsets['NO_RATIO']].values, y_tr)
        p_tr_nr_gbm = m_nr_gbm.predict_proba(tr[fsets['NO_RATIO']].values)[:, 1]
        p_te_nr_gbm = m_nr_gbm.predict_proba(te[fsets['NO_RATIO']].values)[:, 1]
        thr_nr_gbm = ssm.within_unit_quantile_thresholds(tr, p_tr_nr_gbm, te, q=ssm.PRIMARY_Q)

        m_nr_log = ssm.make_p2_logistic(cv=day_cv)
        m_nr_log.fit(tr[fsets['NO_RATIO']].values, y_tr)
        p_tr_nr_log = m_nr_log.predict_proba(tr[fsets['NO_RATIO']].values)[:, 1]
        p_te_nr_log = m_nr_log.predict_proba(te[fsets['NO_RATIO']].values)[:, 1]
        thr_nr_log = ssm.within_unit_quantile_thresholds(tr, p_tr_nr_log, te, q=ssm.PRIMARY_Q)

        m_io = ssm.make_p2_gbm()
        m_io.fit(tr[fsets['INTRADAY_ONLY']].values, y_tr)
        p_tr_io = m_io.predict_proba(tr[fsets['INTRADAY_ONLY']].values)[:, 1]
        p_te_io = m_io.predict_proba(te[fsets['INTRADAY_ONLY']].values)[:, 1]
        thr_io = ssm.within_unit_quantile_thresholds(tr, p_tr_io, te, q=ssm.PRIMARY_Q)

        sfx = suffix
        te[f'p_log{sfx}'] = p_te_log
        te[f'thr_log{sfx}'] = thr_log
        te[f'skip_P2_LOGISTIC{sfx}'] = p_te_log >= thr_log
        te[f'skip_P2_LOGISTIC_Q90{sfx}'] = p_te_log >= thr_log_90

        te[f'p_gbm{sfx}'] = p_te_gbm
        te[f'thr_gbm{sfx}'] = thr_gbm
        te[f'skip_P2_GBM{sfx}'] = p_te_gbm >= thr_gbm
        te[f'skip_P2_GBM_Q90{sfx}'] = p_te_gbm >= thr_gbm_90

        te[f'skip_P2_LOGISTIC_EDOL{sfx}'] = ed_te_log <= thr_ed_log
        te[f'skip_P2_GBM_EDOL{sfx}'] = ed_te_gbm <= thr_ed_gbm
        te[f'skip_P2_GBM_DOLLARS{sfx}'] = d_te_pred <= thr_dol
        te[f'skip_P2_GBM_NO_FAM_FEATS{sfx}'] = p_te_nf >= thr_nf
        te[f'skip_P2_GBM_NO_RATIO{sfx}'] = p_te_nr_gbm >= thr_nr_gbm
        te[f'skip_P2_LOGISTIC_NO_RATIO{sfx}'] = p_te_nr_log >= thr_nr_log
        te[f'skip_P2_GBM_INTRADAY_ONLY{sfx}'] = p_te_io >= thr_io

        imp_wk = _extract_vix_importances(m_log, m_gbm, fsets['FULL'], X_te_full, te['y_skip'].values, vix_cols)
        imp_wk['week_start'] = wk_start
        imp_wk['n_te'] = int(len(te))
        fold_vix_imps.append(imp_wk)

        oos_frames.append(te)
        last_artifacts = {
            'm_log': m_log, 'm_gbm': m_gbm,
            'full_cols': fsets['FULL'],
            'X_te_full': X_te_full, 'y_te': te['y_skip'].values,
            'fold_vix_imps': fold_vix_imps,
            'last_imp': imp_wk,
        }

    oos = pd.concat(oos_frames, ignore_index=True).sort_values(
        ['eff_session_date', 'fired_ts', 'id'], kind='mergesort'
    ).reset_index(drop=True)
    return oos, last_artifacts


def run_walk_forward_v2(feat_df, warmup_sessions=ssm.WARMUP_SESSIONS):
    """Run weekly expanding-window walk-forward on _v2 VIX features."""
    fsets_v2 = get_feature_sets_v2(feat_df)
    return run_walk_forward_parametric(
        feat_df, fsets_v2, warmup_sessions=warmup_sessions, suffix='_V2', vix_cols=VIX_V2_COLS
    )


def log_explore_look_v2(tests_count=ssm.COUNTED_TESTS):
    """Log ONE EXPLORE look via scripts/msm/log_look.mjs in MAIN_ROOT (idempotent by ref)."""
    e = eb.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM research_looks WHERE ref = %s ORDER BY id DESC LIMIT 1", (REF_V2,))
        row = cur.fetchone()
        if row:
            return {'id': int(row[0]), 'reused': True}
    finally:
        conn.close()

    payload = {
        'family': FAMILY_V2,
        'dataWindow': f'{ssm.WINDOW_START}..{ssm.WINDOW_END}',
        'kind': 'EXPLORE',
        'tests': int(tests_count),
        'label': 'J114 Phase 2 per-signal skip model v2 refit on corrected _v2 VIX inputs vs legacy parity',
        'script': 'scripts/fire_sim/signal_skip_ml_v2.py',
        'prereg': 'docs/PHASE2_SKIP_V2_PREREG_20261126.md',
        'ref': REF_V2,
    }
    log_js = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def _chronological_thirds_delta(dates_s, arm_dol, base_dol):
    """Split sorted unique sessions into 3 chronological thirds and report delta sums."""
    u_days = sorted(set(str(x) for x in dates_s))
    chunks = np.array_split(np.array(u_days), 3)
    out = []
    d_arr = np.asarray(dates_s).astype(str)
    for idx, ch in enumerate(chunks, start=1):
        ch_set = set(ch.tolist())
        m = np.isin(d_arr, list(ch_set))
        out.append({
            'third': f'T{idx}',
            'window': f'{ch[0]}..{ch[-1]}' if len(ch) else '',
            'sessions': int(len(ch)),
            'fires': int(m.sum()),
            'delta': round(float(arm_dol[m].sum() - base_dol[m].sum()), 2),
        })
    return out


def _session_breakdown(oos_df, skip_m):
    """Compare skip arm vs ALWAYS_ON by session (RTH / GLX) and chronological thirds."""
    dol = oos_df['dollars_LIVE'].values.astype(float)
    arm_dol = np.where(skip_m, 0.0, dol)
    dates = oos_df['eff_session_date'].astype(str).values
    by_sess = {}
    for s_name in ('RTH', 'GLX'):
        m = oos_df['sess'].astype(str).values == s_name
        sk_s = skip_m[m]
        a_s = arm_dol[m]
        b_s = dol[m]
        sub_df = oos_df.loc[m].reset_index(drop=True)
        ci = ssm.cluster_collapsed_day_bootstrap_ci(sub_df, a_s, b_s) if len(sub_df) else {'daily_ci95': [0.0, 0.0], 'p_one_sided': 1.0}
        by_sess[s_name] = {
            'fires': int(m.sum()),
            'skipped_n': int(sk_s.sum()),
            'skipped_pct': round(float(sk_s.mean() * 100.0), 1) if m.any() else 0.0,
            'a0_net': round(float(b_s.sum()), 2),
            'arm_net': round(float(a_s.sum()), 2),
            'delta_vs_a0': round(float(a_s.sum() - b_s.sum()), 2),
            'ci95_daily': ci['daily_ci95'],
            'p_one_sided': ci['p_one_sided'],
            'thirds': _chronological_thirds_delta(dates[m], a_s, b_s),
        }
    return {
        'by_session': by_sess,
        'thirds': _chronological_thirds_delta(dates, arm_dol, dol),
    }


def _skip_overlap(df, sk1, sk2):
    """Compute overlap stats between two boolean skip masks."""
    n1 = int(sk1.sum())
    n2 = int(sk2.sum())
    both = int((sk1 & sk2).sum())
    only1 = int((sk1 & ~sk2).sum())
    only2 = int((~sk1 & sk2).sum())
    union = int((sk1 | sk2).sum())
    return {
        'n_v1': n1,
        'n_v2': n2,
        'both': both,
        'only_v1': only1,
        'only_v2': only2,
        'disagreed': only1 + only2,
        'jaccard': round(both / union, 4) if union > 0 else 1.0,
        'agree_pct': round(float((sk1 == sk2).mean() * 100.0), 2) if len(df) else 100.0,
    }


def _evaluate_b0_comparison(oos_ids, v1_skip_ids, v2_skip_ids):
    """Compare B0 vs B0+p2_gbm (v1) vs B0+p2_gbm_v2 on tournament candidate pool over OOS window & full replay."""
    import tournament as T

    SD.WINDOW_END = ssm.WINDOW_END
    FT.WINDOW_END = ssm.WINDOW_END
    fires = eb.prepare_all_fires(window_end=ssm.WINDOW_END)
    eb.assert_no_sealed_dates(fires['eff_session_date'], label='b0 comparison fires')
    fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    fires['style_group'] = np.where(
        fires['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT'
    )
    fires = fires.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    all_days = sorted(fires['eff_session_date'].astype(str).unique())
    unit_stats = T.compute_causal_unit_stats_by_day(fires, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_class_map = T.build_sig_class_mix_map(fires)
    blind_mask = T.compute_blind_mask(fires)

    spec_b0 = dict(T.DEFAULT_CHAMPION_SPEC)
    spec_v1 = T.build_challenger_book_spec(
        T.DEFAULT_CHAMPION_SPEC,
        {'id': 'p2_v1', 'name': 'B0 + P2_GBM (v1)', 'replaces_layer': 'signal_skip', 'params': {'model': 'p2_gbm'}},
    )
    spec_v2 = T.build_challenger_book_spec(
        T.DEFAULT_CHAMPION_SPEC,
        {'id': 'p2_v2', 'name': 'B0 + P2_GBM_V2 (v2)', 'replaces_layer': 'signal_skip', 'params': {'model': 'p2_gbm_v2'}},
    )

    m_b0, r_b0 = T.simulate_book(
        fires, all_days, spec_b0, unit_stats, sig_class_map=sig_class_map, blind_mask=blind_mask, return_reasons=True
    )
    m_v1, r_v1 = T.simulate_book(
        fires, all_days, spec_v1, unit_stats, sig_class_map=sig_class_map, p2_skip_set=v1_skip_ids,
        blind_mask=blind_mask, return_reasons=True
    )
    m_v2, r_v2 = T.simulate_book(
        fires, all_days, spec_v2, unit_stats, sig_class_map=sig_class_map, p2_v2_skip_set=v2_skip_ids,
        blind_mask=blind_mask, return_reasons=True
    )

    oos_min = '2026-09-03'
    oos_m = (fires['eff_session_date'].astype(str).values >= oos_min)

    def _slice_stats(idx_m, name_tag):
        sub = fires[idx_m].reset_index(drop=True)
        mb0 = m_b0[idx_m]
        mv1 = m_v1[idx_m]
        mv2 = m_v2[idx_m]
        rb0 = r_b0[idx_m]
        rv1 = r_v1[idx_m]
        rv2 = r_v2[idx_m]

        met_b0 = T.compute_book_metrics(sub, mb0)
        met_v1 = T.compute_book_metrics(sub, mv1)
        met_v2 = T.compute_book_metrics(sub, mv2)

        c_v1 = T.score_challenger_vs_champion(sub, mv1, mb0, met_b0['max_trailing_dd'], met_v1['max_trailing_dd'])
        c_v2 = T.score_challenger_vs_champion(sub, mv2, mb0, met_b0['max_trailing_dd'], met_v2['max_trailing_dd'])
        c_v2_vs_v1 = T.score_challenger_vs_champion(sub, mv2, mv1, met_v1['max_trailing_dd'], met_v2['max_trailing_dd'])

        def _by_sess_and_thirds(m_arm, m_ref):
            y_arr = sub['y'].values.astype(float)
            arm_d = np.where(m_arm, y_arr, 0.0)
            ref_d = np.where(m_ref, y_arr, 0.0)
            out_s = {}
            for sn in ('RTH', 'GLX'):
                sm = sub['sess'].astype(str).values == sn
                dis = (m_arm[sm] != m_ref[sm]).sum()
                out_s[sn] = {
                    'disagreed': int(dis),
                    'delta_vs_ref': round(float(arm_d[sm].sum() - ref_d[sm].sum()), 2),
                    'arm_net': round(float(arm_d[sm].sum()), 2),
                    'ref_net': round(float(ref_d[sm].sum()), 2),
                }
            return {
                'by_session': out_s,
                'thirds': _chronological_thirds_delta(sub['eff_session_date'].astype(str).values, arm_d, ref_d),
            }

        return {
            'slice': name_tag,
            'window': f"{sub['eff_session_date'].min()}..{sub['eff_session_date'].max()}",
            'fires': int(len(sub)),
            'sessions': int(sub['eff_session_date'].nunique()),
            'B0': {k: v for k, v in met_b0.items() if k != 'curve'},
            'B0_plus_p2_v1': {
                **{k: v for k, v in met_v1.items() if k != 'curve'},
                'direct_signal_skips': int((rv1 == 'SIGNAL_SKIP_P2').sum()),
                'vs_b0': c_v1,
                **_by_sess_and_thirds(mv1, mb0),
            },
            'B0_plus_p2_v2': {
                **{k: v for k, v in met_v2.items() if k != 'curve'},
                'direct_signal_skips': int((rv2 == 'SIGNAL_SKIP_P2').sum()),
                'vs_b0': c_v2,
                **_by_sess_and_thirds(mv2, mb0),
            },
            'v2_vs_v1_on_B0': {
                'vs_v1': c_v2_vs_v1,
                **_by_sess_and_thirds(mv2, mv1),
            },
            'b0_taken_overlap': {
                'both_taken': int((mv1 & mv2).sum()),
                'only_v1_taken': int((mv1 & ~mv2).sum()),
                'only_v2_taken': int((~mv1 & mv2).sum()),
                'direct_p2_skip_overlap': _skip_overlap(sub, rv1 == 'SIGNAL_SKIP_P2', rv2 == 'SIGNAL_SKIP_P2'),
            },
            'b0_reason_counts': {k: int((rb0 == k).sum()) for k in sorted(set(rb0.tolist()))},
        }

    return {
        'oos_window': _slice_stats(oos_m, 'OOS_2026-09-03..2026-11-24'),
        'full_replay': _slice_stats(np.ones(len(fires), dtype=bool), 'REPLAY_2026-07-09..2026-11-24'),
    }


def _agg_fold_vix_imps(fold_imps, vix_cols):
    out = {}
    for c in vix_cols:
        lc = [f['log_coefs'][c] for f in fold_imps]
        gp = [f['gbm_perm'][c] for f in fold_imps]
        out[c] = {
            'final_week_log_coef': lc[-1] if lc else 0.0,
            'mean_fold_log_coef': round(float(np.mean(lc)), 5) if lc else 0.0,
            'final_week_gbm_perm': gp[-1] if gp else 0.0,
            'mean_fold_gbm_perm': round(float(np.mean(gp)), 6) if gp else 0.0,
            'nonzero_perm_folds': int(sum(1 for x in gp if abs(x) > 1e-9)),
            'total_folds': len(gp),
        }
    return out


def run_explore():
    """Log ONE EXPLORE look, run legacy & v2 walk-forward on exact same panel, compare & save v2 OOS rows."""
    look_res = log_explore_look_v2(ssm.COUNTED_TESTS)
    fires = ssm.prepare_clean_fires(window_end=ssm.WINDOW_END)
    sources = ssm.load_all_sources(bar_start=ssm.BACKFILL_MIN, bar_end='2026-12-01', load_depth=True)
    feat_df = build_fire_feature_table_v2(fires, sources)

    # Run legacy feature sets (in-memory only, zero legacy file writes) and v2 feature sets on exact same panel
    fsets_v1 = ssm.get_feature_sets(feat_df)
    oos_v1, art_v1 = run_walk_forward_parametric(
        feat_df, fsets_v1, warmup_sessions=ssm.WARMUP_SESSIONS, suffix='', vix_cols=VIX_V1_COLS
    )
    oos_v2, art_v2 = run_walk_forward_v2(feat_df, warmup_sessions=ssm.WARMUP_SESSIONS)

    assert len(oos_v1) == len(oos_v2) and (oos_v1['id'].values == oos_v2['id'].values).all(), 'OOS IDs must align 1:1'
    assert (oos_v2.index.values == np.arange(len(oos_v2))).all(), 'oos_v2 index must be 0..n-1'

    # Save v2 OOS rows parquet with new column & file names (legacy files strictly untouched)
    sv_cols = (
        [c for c in oos_v2.columns if c.startswith('skip_') and c.endswith('_V2')]
        + [c for c in oos_v2.columns if (c.startswith('p_') or c.startswith('thr_')) and c.endswith('_V2')]
        + ['id', 'eff_session_date', 'unit_dir', 'sess', 'fired_ts', 'exit_abs', 'sig_class_mix', 'dollars_LIVE']
    )
    out_pq = os.path.join(ROOT, OOS_PARQUET_V2_REL)
    os.makedirs(os.path.dirname(out_pq), exist_ok=True)
    oos_v2[[c for c in dict.fromkeys(sv_cols) if c in oos_v2.columns]].to_parquet(out_pq)

    arm_cols_v1 = [
        ('P2_LOGISTIC', 'skip_P2_LOGISTIC'),
        ('P2_GBM', 'skip_P2_GBM'),
        ('P2_LOGISTIC_EDOL', 'skip_P2_LOGISTIC_EDOL'),
        ('P2_GBM_EDOL', 'skip_P2_GBM_EDOL'),
        ('P2_GBM_DOLLARS', 'skip_P2_GBM_DOLLARS'),
        ('P2_GBM_NO_FAM_FEATS', 'skip_P2_GBM_NO_FAM_FEATS'),
        ('P2_GBM_NO_RATIO', 'skip_P2_GBM_NO_RATIO'),
        ('P2_LOGISTIC_NO_RATIO', 'skip_P2_LOGISTIC_NO_RATIO'),
        ('P2_GBM_INTRADAY_ONLY', 'skip_P2_GBM_INTRADAY_ONLY'),
        ('P2_LOGISTIC_Q90_SENS', 'skip_P2_LOGISTIC_Q90'),
        ('P2_GBM_Q90_SENS', 'skip_P2_GBM_Q90'),
    ]
    arm_cols_v2 = [(f'{name}_V2', f'{col}_V2') for name, col in arm_cols_v1]

    main_v1, stacked_v1 = ssm.evaluate_all_arms(oos_v1, arm_cols_v1)
    main_v2, stacked_v2 = ssm.evaluate_all_arms(oos_v2, arm_cols_v2)
    unit_v2, cal_v2 = ssm.summarize_per_unit_and_calibration(oos_v2, 'skip_P2_GBM_V2', 'p_gbm_V2')

    # Check feature shift rates on OOS window (RTH vs GLX)
    vix_shift_stats = {}
    for c1, c2 in VIX_V1_TO_V2.items():
        diff = np.abs(oos_v2[c1].values.astype(float) - oos_v2[c2].values.astype(float))
        finite = np.isfinite(diff)
        rth_m = (oos_v2['sess'].astype(str).values == 'RTH') & finite
        glx_m = (oos_v2['sess'].astype(str).values == 'GLX') & finite
        vix_shift_stats[c1] = {
            'all_changed_n': int((diff[finite] > 1e-9).sum()),
            'all_n': int(finite.sum()),
            'rth_changed_n': int((diff[rth_m] > 1e-9).sum()),
            'rth_n': int(rth_m.sum()),
            'glx_changed_n': int((diff[glx_m] > 1e-9).sum()),
            'glx_n': int(glx_m.sum()),
            'glx_max_abs_diff': round(float(diff[glx_m].max()), 4) if glx_m.any() else 0.0,
        }

    # Skip-set overlap (overall & RTH/GLX)
    sk_gbm_v1 = oos_v1['skip_P2_GBM'].values.astype(bool)
    sk_gbm_v2 = oos_v2['skip_P2_GBM_V2'].values.astype(bool)
    sk_log_v1 = oos_v1['skip_P2_LOGISTIC'].values.astype(bool)
    sk_log_v2 = oos_v2['skip_P2_LOGISTIC_V2'].values.astype(bool)

    rth_idx = oos_v2['sess'].astype(str).values == 'RTH'
    glx_idx = oos_v2['sess'].astype(str).values == 'GLX'
    overlap = {
        'P2_GBM_all': _skip_overlap(oos_v2, sk_gbm_v1, sk_gbm_v2),
        'P2_GBM_RTH': _skip_overlap(oos_v2.loc[rth_idx], sk_gbm_v1[rth_idx], sk_gbm_v2[rth_idx]),
        'P2_GBM_GLX': _skip_overlap(oos_v2.loc[glx_idx], sk_gbm_v1[glx_idx], sk_gbm_v2[glx_idx]),
        'P2_LOGISTIC_all': _skip_overlap(oos_v2, sk_log_v1, sk_log_v2),
        'P2_LOGISTIC_RTH': _skip_overlap(oos_v2.loc[rth_idx], sk_log_v1[rth_idx], sk_log_v2[rth_idx]),
        'P2_LOGISTIC_GLX': _skip_overlap(oos_v2.loc[glx_idx], sk_log_v1[glx_idx], sk_log_v2[glx_idx]),
    }

    # Direct unified-pool paired comparison (P2_GBM_V2 vs P2_GBM and vs ALWAYS_ON)
    dol = oos_v2['dollars_LIVE'].values.astype(float)
    d_v1 = np.where(sk_gbm_v1, 0.0, dol)
    d_v2 = np.where(sk_gbm_v2, 0.0, dol)
    ci_v2_vs_v1 = ssm.cluster_collapsed_day_bootstrap_ci(oos_v2, d_v2, d_v1)

    rule_blk, plus_v1 = ssm.simulate_model_plus_rule(oos_v1, sk_gbm_v1)
    _, plus_v2 = ssm.simulate_model_plus_rule(oos_v2, sk_gbm_v2)
    dp_v1 = np.where(plus_v1, 0.0, dol)
    dp_v2 = np.where(plus_v2, 0.0, dol)
    ci_plus_v2_vs_v1 = ssm.cluster_collapsed_day_bootstrap_ci(oos_v2, dp_v2, dp_v1)

    unified_breakdown = {
        'P2_GBM_v1': _session_breakdown(oos_v1, sk_gbm_v1),
        'P2_GBM_v2': _session_breakdown(oos_v2, sk_gbm_v2),
        'P2_GBM_v2_vs_v1_standalone': {
            'delta_dollars': round(float(d_v2.sum() - d_v1.sum()), 2),
            'ci95_daily': ci_v2_vs_v1['daily_ci95'],
            'p_one_sided': ci_v2_vs_v1['p_one_sided'],
            'rth_delta': round(float(d_v2[rth_idx].sum() - d_v1[rth_idx].sum()), 2),
            'glx_delta': round(float(d_v2[glx_idx].sum() - d_v1[glx_idx].sum()), 2),
            'thirds': _chronological_thirds_delta(oos_v2['eff_session_date'].astype(str).values, d_v2, d_v1),
        },
        'P2_GBM_v2_vs_v1_plus_rule': {
            'delta_dollars': round(float(dp_v2.sum() - dp_v1.sum()), 2),
            'ci95_daily': ci_plus_v2_vs_v1['daily_ci95'],
            'p_one_sided': ci_plus_v2_vs_v1['p_one_sided'],
            'rth_delta': round(float(dp_v2[rth_idx].sum() - dp_v1[rth_idx].sum()), 2),
            'glx_delta': round(float(dp_v2[glx_idx].sum() - dp_v1[glx_idx].sum()), 2),
            'thirds': _chronological_thirds_delta(oos_v2['eff_session_date'].astype(str).values, dp_v2, dp_v1),
        },
    }

    # Tournament B0 book comparison
    v1_skip_ids = set(int(x) for x in oos_v1.loc[sk_gbm_v1, 'id'])
    v2_skip_ids = set(int(x) for x in oos_v2.loc[sk_gbm_v2, 'id'])
    b0_comparison = _evaluate_b0_comparison(set(int(x) for x in oos_v2['id']), v1_skip_ids, v2_skip_ids)

    vix_importances = {
        'v1': _agg_fold_vix_imps(art_v1['fold_vix_imps'], VIX_V1_COLS),
        'v2': _agg_fold_vix_imps(art_v2['fold_vix_imps'], VIX_V2_COLS),
        'v1_top_logistic_coefs_final': art_v1['last_imp']['top_log'],
        'v2_top_logistic_coefs_final': art_v2['last_imp']['top_log'],
        'v1_top_gbm_perm_final': art_v1['last_imp']['top_gbm'],
        'v2_top_gbm_perm_final': art_v2['last_imp']['top_gbm'],
    }

    out = {
        'look': look_res,
        'model_id': MODEL_ID_V2,
        'window': f'{ssm.WINDOW_START}..{ssm.WINDOW_END}',
        'oos_window': f"{oos_v2['eff_session_date'].min()}..{oos_v2['eff_session_date'].max()}",
        'oos_sessions': int(oos_v2['eff_session_date'].nunique()),
        'oos_fires': int(len(oos_v2)),
        'oos_parquet_v2': OOS_PARQUET_V2_REL,
        'vix_feature_shift_stats': vix_shift_stats,
        'skip_overlap': overlap,
        'main_table_v1': main_v1,
        'stacked_table_v1': stacked_v1,
        'main_table_v2': main_v2,
        'stacked_table_v2': stacked_v2,
        'unified_breakdown': unified_breakdown,
        'b0_comparison': b0_comparison,
        'per_unit_table_v2': unit_v2,
        'calibration_deciles_gbm_v2': cal_v2,
        'vix_importances': vix_importances,
    }
    rep_dir = os.path.join(ROOT, 'reports')
    os.makedirs(rep_dir, exist_ok=True)
    rep_path = os.path.join(rep_dir, f'phase2_skip_v2_explore_{dt.date.today().isoformat()}.json')
    with open(rep_path, 'w') as fh:
        json.dump(out, fh, indent=2)
    print(f'EXPLORE V2 DONE look_id={look_res.get("id")} report={rep_path} parquet={out_pq}')
    for r in main_v2:
        print(
            f"  {r['arm']:26s} | skip={r['skipped_n']:4d} ({r['skipped_pct']:4.1f}%) | "
            f"net=${r['net_dollars']:8.2f} | dA0=${r['delta_vs_a0']:+8.2f} | "
            f"H1=${r['h1_delta']:+7.2f} H2=${r['h2_delta']:+7.2f} | "
            f"pDay={r['day_placebo_pct']:5.1f} pUD={r['unit_day_placebo_pct']:5.1f} | {r['bucket']}"
        )
    return out


def write_shadow_tags_for_session(feat_df, target_sd, tag_path=None):
    """Fit causal v2 models on < target_sd (exit_abs < GLX dec_t) and append shadow tags for target_sd."""
    fsets_v2 = get_feature_sets_v2(feat_df)
    train_cutoff = SD.decision_time_for_session(target_sd, 'GLX')
    tr = feat_df[
        (feat_df['eff_session_date'].astype(str) < target_sd)
        & (feat_df['exit_abs'] < train_cutoff)
    ].reset_index(drop=True)
    te = feat_df[feat_df['eff_session_date'].astype(str) == target_sd].copy().reset_index(drop=True)
    if len(tr) < 50 or len(te) == 0:
        print(f'signal_skip_tags_v2: insufficient data for {target_sd}')
        return 0

    X_tr = tr[fsets_v2['FULL']].values
    y_tr = tr['y_skip'].values
    X_te = te[fsets_v2['FULL']].values

    day_cv = list(ssm.DayBlockedTimeSeriesSplit(n_splits=3).split(X_tr, y_tr, tr['eff_session_date'].astype(str).values))
    m_log = ssm.make_p2_logistic(cv=day_cv)
    m_log.fit(X_tr, y_tr)
    p_tr_log = m_log.predict_proba(X_tr)[:, 1]
    p_te_log = m_log.predict_proba(X_te)[:, 1]
    thr_log = ssm.within_unit_quantile_thresholds(tr, p_tr_log, te, q=ssm.PRIMARY_Q)

    m_gbm = ssm.make_p2_gbm()
    m_gbm.fit(X_tr, y_tr)
    p_tr_gbm = m_gbm.predict_proba(X_tr)[:, 1]
    p_te_gbm = m_gbm.predict_proba(X_te)[:, 1]
    thr_gbm = ssm.within_unit_quantile_thresholds(tr, p_tr_gbm, te, q=ssm.PRIMARY_Q)

    inday_path = SD.resolve_data_path('scratch/onoff_journal/inday_rule_tags.jsonl')
    rule_map = {}
    if os.path.exists(inday_path):
        with open(inday_path) as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    rule_map[int(rec['id'])] = bool(rec.get('rule_would_turn_off', False))

    if tag_path is None:
        tag_path = os.path.join(ROOT, TAGS_JSONL_V2_REL)
    os.makedirs(os.path.dirname(tag_path), exist_ok=True)
    have_ids = OSJ.load_keys(tag_path, lambda r: int(r['id']))

    sk_gbm = p_te_gbm >= thr_gbm
    rng = np.random.default_rng(int(target_sd.replace('-', '')))
    rand_day = np.zeros(len(te), dtype=bool)
    k_day = int(sk_gbm.sum())
    if k_day > 0:
        rand_day[rng.choice(len(te), size=min(k_day, len(te)), replace=False)] = True
    rand_ud = np.zeros(len(te), dtype=bool)
    for _, grp in te.groupby('unit_dir', sort=False):
        idxs = grp.index.values
        ku = int(sk_gbm[idxs].sum())
        if ku > 0:
            rand_ud[rng.choice(idxs, size=min(ku, len(idxs)), replace=False)] = True

    n_written = 0
    now_iso = dt.datetime.now().isoformat(timespec='seconds')
    with open(tag_path, 'a') as fh:
        for i, r in enumerate(te.itertuples()):
            fid = int(r.id)
            if fid in have_ids:
                continue
            r_off = rule_map.get(fid, False)
            w_gbm = bool(sk_gbm[i])
            w_log = bool(p_te_log[i] >= thr_log[i])
            rec = {
                'id': fid,
                'session_date': target_sd,
                'fired_at': pd.Timestamp(r.fired_ts).isoformat(),
                'unit_dir': str(r.unit_dir),
                'p_skip_gbm': round(float(p_te_gbm[i]), 4),
                'p_skip_log': round(float(p_te_log[i]), 4),
                'q_thr_gbm': round(float(thr_gbm[i]), 4),
                'q_thr_log': round(float(thr_log[i]), 4),
                'would_skip_gbm': w_gbm,
                'would_skip_log': w_log,
                'rule_would_turn_off': r_off,
                'model_plus_rule_would_skip': bool(w_gbm or r_off),
                'random_skip': bool(rand_day[i]),
                'within_unit_random_skip': bool(rand_ud[i]),
                'bar_lag_min': None if not np.isfinite(r.bar_lag_min) else round(float(r.bar_lag_min), 2),
                'has_depth': int(r.has_depth),
                'model': MODEL_ID_V2,
                'vix_version': 'v2',
                'decided_at': now_iso,
                'source': 'signal_skip_ml_v2 --shadow-latest (shadow; no orders; no P&L)',
            }
            fh.write(json.dumps(rec) + '\n')
            n_written += 1
    print(f'signal_skip_tags_v2: wrote {n_written} rows for {target_sd} (total_fires={len(te)}, gbm_skip={k_day}) -> {tag_path}')
    return n_written


def run_shadow_latest(target_dates=None):
    """Write shadow-only per-fire v2 tags for the last completed session (or specified dates) to ROOT/scratch/onoff_journal/signal_skip_tags_v2.jsonl."""
    today = dt.date.today().isoformat()
    fires = ssm.prepare_clean_fires(window_end=today)
    if len(fires) == 0:
        print('signal_skip_tags_v2: no fires')
        return
    last_sd = str(fires['eff_session_date'].astype(str).max())
    dates_to_write = list(target_dates) if target_dates else [last_sd]
    max_sd = max(dates_to_write)
    sources = ssm.load_all_sources(
        bar_start=ssm.BACKFILL_MIN,
        bar_end=str((pd.Timestamp(max_sd) + pd.Timedelta(days=2)).date()),
        load_depth=True,
    )
    feat_df = build_fire_feature_table_v2(fires, sources)
    for sd in dates_to_write:
        write_shadow_tags_for_session(feat_df, sd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-explore', action='store_true', help='Log ONE EXPLORE look and run walk-forward v2 explore + parity comparison')
    ap.add_argument('--shadow-latest', action='store_true', help='Write v2 shadow tags for last completed session (no P&L)')
    ap.add_argument('--shadow-dates', nargs='*', default=None, help='Optional specific session dates YYYY-MM-DD for v2 shadow tags')
    args = ap.parse_args()
    if args.run_explore:
        run_explore()
    elif args.shadow_latest:
        run_shadow_latest(target_dates=args.shadow_dates)
    else:
        ap.print_help()


if __name__ == '__main__':
    main()
