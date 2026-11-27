#!/usr/bin/env python3
"""CONFIRM-half evaluation for J125 Data-Driven Situation Discovery.

Prereg: docs/SITUATION_DISCOVERY_PREREG_20261126.md §4
Logs ONE EXPLORE look (family='situation_discovery_20261126') BEFORE reading any
CONFIRM outcome targets or fire_sim P&L.
Evaluates:
  (a) Next 15m & 60m range and direction persistence vs TOD-matched random-minute placebo
      (and same-day baseline), day-blocked bootstrap, sub-era checks, BH FDR q=0.10.
  (b) fire_sim LIVE (ACTIVE+SHADOW cluster primaries, 2026-07-09..2026-11-25, blind-masked)
      by cluster, unit_dir x cluster, setup_type x cluster (N >= 20 only), day-clustering,
      chronological thirds, and BH FDR q=0.10.
"""
import argparse
import datetime as dt
import json
import math
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ')) else MAIN_ROOT

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'fire_sim')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_minute_states as BMS  # noqa: E402
import setup_priority_conflicts as SPC  # noqa: E402
import store  # noqa: E402

LOOK_FAMILY = 'situation_discovery_20261126'
PREREG_REL = 'docs/SITUATION_DISCOVERY_PREREG_20261126.md'
SCRIPT_REL = 'scripts/situation_discovery/evaluate_confirm.py'
N_BOOT = 2000
N_PLACEBO = 200
SEED = 20261126
BH_Q = 0.10
MIN_CELL_N = 20
TARGETS = ('range_15m', 'range_60m', 'persist_15m', 'persist_60m')


def log_explore_look(tests, label):
    """Log ONE EXPLORE look through scripts/msm/log_look.mjs BEFORE reading any outcomes."""
    log_js = os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs')
    payload = {
        'family': LOOK_FAMILY,
        'dataWindow': 'CONFIRM half: 2024-07..2025-05 + 2026-07-09..2026-11-25 (fire_sim LIVE 2026-07-09..11-25)',
        'kind': 'EXPLORE',
        'tests': int(tests),
        'label': label,
        'script': SCRIPT_REL,
        'prereg': PREREG_REL,
        'ref': f'j125_{LOOK_FAMILY}_k{tests}',
    }
    r = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    out = json.loads(r.stdout.strip().splitlines()[-1])
    if out.get('id') is not None:
        return int(out['id'])
    # Idempotent lookup if ref already logged
    import psycopg2
    import engine_b_ml as EB
    e = EB.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        cur = conn.cursor()
        cur.execute('SELECT id FROM research_looks WHERE ref = %s ORDER BY id DESC LIMIT 1', (payload['ref'],))
        row = cur.fetchone()
        return int(row[0]) if row else None
    finally:
        conn.close()


def benjamini_hochberg(p_values, q=BH_Q):
    """Return list of (bh_q_adj, bh_pass) matching Benjamini-Hochberg at FDR level q."""
    m = len(p_values)
    if m == 0:
        return []
    arr = np.asarray([1.0 if (p is None or not np.isfinite(p)) else float(p) for p in p_values], dtype=float)
    order = np.argsort(arr, kind='mergesort')
    sorted_p = arr[order]
    ranks = np.arange(1, m + 1, dtype=float)
    raw_adj = sorted_p * m / ranks
    # Step-up monotonicity from largest rank down
    adj = np.minimum.accumulate(raw_adj[::-1])[::-1]
    adj = np.clip(adj, 0.0, 1.0)
    pass_sorted = sorted_p <= (ranks / m) * q
    # All hypotheses up to max k where p_(k) <= (k/m)*q pass
    if np.any(pass_sorted):
        max_k = int(np.flatnonzero(pass_sorted)[-1])
        pass_mask_sorted = np.zeros(m, dtype=bool)
        pass_mask_sorted[:max_k + 1] = True
    else:
        pass_mask_sorted = np.zeros(m, dtype=bool)

    out = [None] * m
    for idx_s, orig_i in enumerate(order):
        out[orig_i] = (round(float(adj[idx_s]), 4), bool(pass_mask_sorted[idx_s]))
    return out


def day_blocked_stats_two_sided(dates, vals, n_boot=N_BOOT, seed=SEED):
    """Day-blocked bootstrap returning mean, sum, CI80, CI95, and two-sided p_boot vs 0."""
    arr = np.asarray(vals, dtype=float)
    d_arr = np.asarray(dates, dtype=str)
    valid = np.isfinite(arr)
    arr, d_arr = arr[valid], d_arr[valid]
    n = int(len(arr))
    if n == 0:
        return {'n': 0, 'days': 0, 'mean': None, 'sum': 0.0, 'ci80': None, 'ci95': None, 'p_two_sided': None}
    s_vals = pd.Series(arr)
    day_sums = s_vals.groupby(d_arr, sort=True).sum().values.astype(float)
    day_cnts = pd.Series(np.ones(n)).groupby(d_arr, sort=True).sum().values.astype(float)
    g = len(day_sums)
    if g < 2:
        return {
            'n': n, 'days': g, 'mean': round(float(arr.mean()), 3), 'sum': round(float(arr.sum()), 2),
            'ci80': None, 'ci95': None, 'p_two_sided': None,
        }
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, g, size=(n_boot, g))
    b_sums = day_sums[idx].sum(axis=1)
    b_means = b_sums / np.maximum(day_cnts[idx].sum(axis=1), 1.0)
    p_lo = (1.0 + float(np.sum(b_means <= 0.0))) / (n_boot + 1.0)
    p_hi = (1.0 + float(np.sum(b_means >= 0.0))) / (n_boot + 1.0)
    p2 = min(1.0, 2.0 * min(p_lo, p_hi))
    return {
        'n': n,
        'days': int(g),
        'mean': round(float(arr.mean()), 3),
        'sum': round(float(arr.sum()), 2),
        'ci80': [round(float(x), 3) for x in np.quantile(b_means, [0.10, 0.90])],
        'ci95': [round(float(x), 3) for x in np.quantile(b_means, [0.025, 0.975])],
        'p_two_sided': round(float(p2), 4),
    }


def compute_confirm_minute_targets(confirm_df):
    """Compute forward 15m/60m range & direction persistence strictly on CONFIRM sessions."""
    BMS.assert_no_sealed_or_future(confirm_df['eff_session_date'], label='confirm_df')
    store.ROOT = DATA_ROOT
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

    confirm_days = sorted(confirm_df['eff_session_date'].unique())
    day_to_targets = {}
    for d_str in confirm_days:
        s_nq = store.load_session(d_str, sym='NQ')
        if s_nq is None or len(s_nq) == 0:
            continue
        mb = store.minute_bars(s_nq)
        m_idx = (mb.index.values // 60).astype(np.int64)
        valid_m = (m_idx >= 0) & (m_idx < 1320)
        m_idx = m_idx[valid_m]

        hi = np.full(1320, np.nan, dtype=float)
        lo = np.full(1320, np.nan, dtype=float)
        cl = np.full(1320, np.nan, dtype=float)
        pres = np.zeros(1320, dtype=bool)
        hi[m_idx] = mb['h'].values[valid_m]
        lo[m_idx] = mb['l'].values[valid_m]
        cl[m_idx] = mb['c'].values[valid_m]
        pres[m_idx] = True

        r15 = np.full(1320, np.nan, dtype=float)
        r60 = np.full(1320, np.nan, dtype=float)
        p15 = np.full(1320, np.nan, dtype=float)
        p60 = np.full(1320, np.nan, dtype=float)

        for m in range(1320):
            is_rth = m >= 930
            t_start = 930 if is_rth else 0
            t_end = 1320 if is_rth else 930
            if not pres[m]:
                continue
            if m + 15 <= t_end and pres[m + 14] and int(pres[m:m + 15].sum()) >= 12:
                r15[m] = float(np.nanmax(hi[m:m + 15]) - np.nanmin(lo[m:m + 15]))
            if m + 60 <= t_end and pres[m + 59] and int(pres[m:m + 60].sum()) >= 45:
                r60[m] = float(np.nanmax(hi[m:m + 60]) - np.nanmin(lo[m:m + 60]))
            if m >= t_start + 16 and m + 15 <= t_end and pres[m - 16] and pres[m - 1] and pres[m + 14]:
                rp = cl[m - 1] - cl[m - 16]
                if rp != 0.0:
                    p15[m] = float(np.sign(rp) * (cl[m + 14] - cl[m - 1]))
            if m >= t_start + 31 and m + 60 <= t_end and pres[m - 31] and pres[m - 1] and pres[m + 59]:
                rp = cl[m - 1] - cl[m - 31]
                if rp != 0.0:
                    p60[m] = float(np.sign(rp) * (cl[m + 59] - cl[m - 1]))

        day_to_targets[d_str] = (r15, r60, p15, p60)

    n = len(confirm_df)
    r15_c = np.full(n, np.nan, dtype=float)
    r60_c = np.full(n, np.nan, dtype=float)
    p15_c = np.full(n, np.nan, dtype=float)
    p60_c = np.full(n, np.nan, dtype=float)

    ds = confirm_df['eff_session_date'].values
    ms = confirm_df['sess_min'].values.astype(int)
    for i in range(n):
        tup = day_to_targets.get(ds[i])
        if tup is not None:
            m = ms[i]
            r15_c[i] = tup[0][m]
            r60_c[i] = tup[1][m]
            p15_c[i] = tup[2][m]
            p60_c[i] = tup[3][m]

    out = confirm_df.copy()
    out['range_15m'] = r15_c
    out['range_60m'] = r60_c
    out['persist_15m'] = p15_c
    out['persist_60m'] = p60_c
    out['tod_30m'] = (out['sess_min'].astype(int) // 30).astype(int)
    out['era'] = np.where(out['eff_session_date'].astype(str) < '2026-01-01', 'ERA1_2024_25', 'ERA2_2026')
    return out


def evaluate_part_a_markets(cdf, profiles_by_sess):
    """Evaluate all clusters x 4 market targets on CONFIRM vs TOD-matched & same-day placebos."""
    results = []
    rng = np.random.default_rng(SEED)

    for sess in ('RTH', 'GLX'):
        sub = cdf[cdf['sess'] == sess].copy().reset_index(drop=True)
        prof_map = {p['cluster_label']: p for p in profiles_by_sess[sess]}
        clusters = sorted(prof_map.keys())
        era1_mask = (sub['era'] == 'ERA1_2024_25').values
        era2_mask = (sub['era'] == 'ERA2_2026').values

        for tgt in TARGETS:
            vals = sub[tgt].values.astype(float)
            fin = np.isfinite(vals)
            valid_sub = sub[fin].copy().reset_index(drop=True)
            v_vals = valid_sub[tgt].values.astype(float)
            v_days = valid_sub['eff_session_date'].astype(str).values
            v_tods = valid_sub['tod_30m'].values.astype(int)
            v_eras = valid_sub['era'].values

            # Leave-one-day-out TOD baseline and same-day baseline
            tod_tot_sum = valid_sub.groupby('tod_30m')[tgt].sum().to_dict()
            tod_tot_cnt = valid_sub.groupby('tod_30m')[tgt].count().to_dict()
            dt_sum = valid_sub.groupby(['eff_session_date', 'tod_30m'])[tgt].sum().to_dict()
            dt_cnt = valid_sub.groupby(['eff_session_date', 'tod_30m'])[tgt].count().to_dict()
            day_mean = valid_sub.groupby('eff_session_date')[tgt].mean().to_dict()

            # Pre-index (day, tod_30m) -> day-level means for fast 200-seed donor-day placebo
            tod_day_means = {}
            for (d_k, t_k), grp_m in valid_sub.groupby(['eff_session_date', 'tod_30m'])[tgt]:
                tod_day_means.setdefault(int(t_k), []).append(float(grp_m.mean()))
            tod_day_means = {k: np.array(v, dtype=float) for k, v in tod_day_means.items()}

            lodo_base = np.full(len(valid_sub), np.nan, dtype=float)
            sameday_base = np.full(len(valid_sub), np.nan, dtype=float)
            for i in range(len(valid_sub)):
                d_k = v_days[i]
                t_k = int(v_tods[i])
                s_other = tod_tot_sum[t_k] - dt_sum[(d_k, t_k)]
                c_other = tod_tot_cnt[t_k] - dt_cnt[(d_k, t_k)]
                if c_other > 0:
                    lodo_base[i] = s_other / c_other
                sameday_base[i] = day_mean[d_k]

            excess_tod = v_vals - lodo_base
            excess_sameday = v_vals - sameday_base

            for clab in clusters:
                cmask = (valid_sub['cluster_label'] == clab).values
                st_raw = day_blocked_stats_two_sided(v_days[cmask], v_vals[cmask], seed=SEED + len(results))
                st_tod = day_blocked_stats_two_sided(v_days[cmask], excess_tod[cmask], seed=SEED + 100 + len(results))
                st_sday = day_blocked_stats_two_sided(v_days[cmask], excess_sameday[cmask], seed=SEED + 200 + len(results))

                e1_m = cmask & (v_eras == 'ERA1_2024_25')
                e2_m = cmask & (v_eras == 'ERA2_2026')
                st_e1 = day_blocked_stats_two_sided(v_days[e1_m], excess_tod[e1_m], seed=SEED + 300 + len(results))
                st_e2 = day_blocked_stats_two_sided(v_days[e2_m], excess_tod[e2_m], seed=SEED + 400 + len(results))

                # 200-seed donor-day TOD-matched random placebo
                c_sub = valid_sub[cmask]
                tod_counts = c_sub.groupby('tod_30m').size().to_dict()
                tot_c = sum(tod_counts.values())
                plac_means = np.zeros(N_PLACEBO, dtype=float)
                if tot_c > 0:
                    for b in range(N_PLACEBO):
                        acc = 0.0
                        for t_k, cnt_t in tod_counts.items():
                            arr_d = tod_day_means.get(int(t_k))
                            if arr_d is not None and len(arr_d) > 0:
                                picks = rng.choice(arr_d, size=int(cnt_t), replace=True)
                                acc += float(picks.sum())
                        plac_means[b] = acc / tot_c
                    raw_m = float(v_vals[cmask].mean())
                    plac_med = float(np.median(plac_means))
                    plac_pct = float(np.mean(plac_means <= raw_m) * 100.0)
                else:
                    plac_med = None
                    plac_pct = None

                results.append({
                    'sess': sess,
                    'cluster_label': clab,
                    'description': prof_map[clab]['description'],
                    'target': tgt,
                    'n_minutes': st_tod['n'],
                    'days': st_tod['days'],
                    'raw_mean': st_raw['mean'],
                    'placebo_tod_median': round(plac_med, 3) if plac_med is not None else None,
                    'placebo_tod_pct': round(plac_pct, 1) if plac_pct is not None else None,
                    'excess_tod_mean': st_tod['mean'],
                    'excess_tod_ci80': st_tod['ci80'],
                    'excess_tod_ci95': st_tod['ci95'],
                    'p_two_sided': st_tod['p_two_sided'],
                    'excess_sameday_mean': st_sday['mean'],
                    'excess_sameday_ci80': st_sday['ci80'],
                    'era1_2024_25_excess': st_e1['mean'],
                    'era1_ci80': st_e1['ci80'],
                    'era2_2026_excess': st_e2['mean'],
                    'era2_ci80': st_e2['ci80'],
                })

    # BH FDR q=0.10 across all cluster x target tests
    bh = benjamini_hochberg([r['p_two_sided'] for r in results], q=BH_Q)
    for r, (q_adj, passed) in zip(results, bh):
        r['bh_q_adj'] = q_adj
        r['bh_pass_q10'] = passed
        e1 = r['era1_2024_25_excess']
        e2 = r['era2_2026_excess']
        r['eras_same_sign'] = bool(
            e1 is not None and e2 is not None and ((e1 > 0 and e2 > 0) or (e1 < 0 and e2 < 0))
        )
    return results


def _fire_cell_stats(sub_df, thirds, baseline_mean=None, seed=SEED):
    n = int(len(sub_df))
    if n < MIN_CELL_N:
        return None
    ys = sub_df['y'].values.astype(float)
    ds = sub_df['eff_d'].values.astype(str)
    wins = int((ys > 0).sum())
    net = float(ys.sum())
    ev = float(ys.mean())
    st = day_blocked_stats_two_sided(ds, ys, seed=seed)

    daily = pd.Series(ys).groupby(ds, sort=True).sum()
    abs_tot = float(np.abs(daily.values).sum())
    top5_abs = float(np.sort(np.abs(daily.values))[-5:].sum() / abs_tot) if abs_tot > 0 else 0.0

    t_stats = {}
    for tn, tset in thirds.items():
        tg = sub_df[sub_df['eff_d'].isin(tset)]
        t_stats[tn] = {
            'n': int(len(tg)),
            'mean': round(float(tg['y'].mean()), 2) if len(tg) else None,
        }
    t_means = [t_stats[k]['mean'] for k in ('T1', 'T2', 'T3') if t_stats[k]['n'] >= 5 and t_stats[k]['mean'] is not None]
    same_sign = (len(t_means) >= 2) and (all(m > 0 for m in t_means) or all(m < 0 for m in t_means))

    out = {
        'n': n,
        'days': int(len(daily)),
        'net': round(net, 2),
        'dollars_per_trade': round(ev, 2),
        'win_pct': round(100.0 * wins / n, 1),
        'ci80': st['ci80'],
        'ci95': st['ci95'],
        'p_two_sided': st['p_two_sided'],
        'top5_abs_day_share': round(top5_abs, 3),
        'thirds': t_stats,
        'thirds_same_sign': bool(same_sign),
    }
    if baseline_mean is not None:
        out['baseline_ev'] = round(float(baseline_mean), 2)
        out['delta_vs_baseline'] = round(ev - float(baseline_mean), 2)
    return out


def evaluate_part_b_setups(clusters_df, profiles_by_sess):
    """Map fire_sim LIVE clean primary fires (2026-07-09..11-25, blind-masked) onto frozen clusters."""
    all_df, meta = SPC.load_all_clean_fires('2026-07-09', '2026-11-25')
    BMS.assert_no_sealed_or_future(all_df['eff_session_date'], label='fire_sim_eff_d')
    prim = all_df[all_df['is_cluster_primary'] == True].copy().reset_index(drop=True)
    prim['eff_d'] = prim['eff_session_date'].astype(str)

    # Pre-decision minute m = floor_minute(fired_ts)
    sd_dt = pd.to_datetime(prim['eff_d'])
    sess_open = sd_dt - pd.Timedelta(hours=6)
    t_floor = pd.to_datetime(prim['fired_ts']).dt.floor('min')
    prim['sess_min'] = ((t_floor - sess_open).dt.total_seconds() // 60).astype(int)

    # Map (eff_session_date, sess, sess_min) -> cluster_label
    cl_lookup = {
        (str(r.eff_session_date), str(r.sess), int(r.sess_min)): str(r.cluster_label)
        for r in clusters_df[clusters_df['eff_session_date'] >= '2026-07-09'].itertuples()
    }
    labels = []
    exact_hits = 0
    fallback_hits = 0
    for r in prim.itertuples():
        key = (r.eff_d, str(r.sess), int(r.sess_min))
        lbl = cl_lookup.get(key)
        if lbl is not None:
            exact_hits += 1
        else:
            # Try -1/+1 minute only strictly earlier (m-1) if m had <7 finite features (never m+1)
            lbl = cl_lookup.get((r.eff_d, str(r.sess), int(r.sess_min) - 1))
            if lbl is not None:
                fallback_hits += 1
        labels.append(lbl if lbl is not None else 'UNMATCHED')
    prim['cluster_label'] = labels

    matched = prim[prim['cluster_label'] != 'UNMATCHED'].copy().reset_index(drop=True)
    all_days = sorted(matched['eff_d'].unique())
    n_d = len(all_days)
    thirds = {
        'T1': set(all_days[:n_d // 3]),
        'T2': set(all_days[n_d // 3:(2 * n_d) // 3]),
        'T3': set(all_days[(2 * n_d) // 3:]),
    }

    prof_desc = {
        p['cluster_label']: p['description']
        for sess in ('RTH', 'GLX')
        for p in profiles_by_sess[sess]
    }

    # 1) Cluster aggregates (all setups per cluster, RTH & GLX separate)
    cluster_rows = []
    for (sess, clab), grp in matched.groupby(['sess', 'cluster_label'], sort=True):
        sess_base = float(matched.loc[matched['sess'] == sess, 'y'].mean())
        st = _fire_cell_stats(grp, thirds, baseline_mean=sess_base, seed=SEED + len(cluster_rows))
        if st is not None:
            st['sess'] = str(sess)
            st['cluster_label'] = str(clab)
            st['description'] = prof_desc.get(str(clab), '')
            cluster_rows.append(st)
    bh_cl = benjamini_hochberg([r['p_two_sided'] for r in cluster_rows], q=BH_Q)
    for r, (q_adj, passed) in zip(cluster_rows, bh_cl):
        r['bh_q_adj'] = q_adj
        r['bh_pass_q10'] = passed
    cluster_rows.sort(key=lambda r: -r['dollars_per_trade'])

    # 2) unit_dir x cluster (N >= 20)
    unit_base = matched.groupby('unit_dir')['y'].mean().to_dict()
    unit_cells = []
    unit_tested_total = 0
    for (udir, clab), grp in matched.groupby(['unit_dir', 'cluster_label'], sort=True):
        unit_tested_total += 1
        st = _fire_cell_stats(grp, thirds, baseline_mean=unit_base.get(udir), seed=SEED + 1000 + len(unit_cells))
        if st is not None:
            st['unit_dir'] = str(udir)
            st['sess'] = str(grp['sess'].iloc[0])
            st['cluster_label'] = str(clab)
            st['description'] = prof_desc.get(str(clab), '')
            # Day-blocked contrast vs same unit_dir OUTSIDE this cluster
            same_u = matched[matched['unit_dir'] == udir].copy()
            in_c = (same_u['cluster_label'] == clab).values
            if (~in_c).sum() >= 10:
                d_in = same_u[in_c].groupby('eff_d')['y'].mean()
                d_out = same_u[~in_c].groupby('eff_d')['y'].mean()
                common_d = sorted(set(d_in.index) & set(d_out.index))
                if len(common_d) >= 5:
                    diffs = np.array([float(d_in[d] - d_out[d]) for d in common_d], dtype=float)
                    st_diff = day_blocked_stats_two_sided(np.array(common_d), diffs, seed=SEED + 2000 + len(unit_cells))
                    st['paired_in_minus_out_day_mean'] = st_diff['mean']
                    st['paired_in_minus_out_p'] = st_diff['p_two_sided']
            unit_cells.append(st)

    bh_u = benjamini_hochberg([r['p_two_sided'] for r in unit_cells], q=BH_Q)
    for r, (q_adj, passed) in zip(unit_cells, bh_u):
        r['bh_q_adj'] = q_adj
        r['bh_pass_q10'] = passed
    unit_cells.sort(key=lambda r: -(r['dollars_per_trade'] if r['dollars_per_trade'] is not None else -1e9))

    # 3) setup_type x cluster (N >= 20)
    setup_base = matched.groupby(['setup_type', 'sess'])['y'].mean().to_dict()
    setup_cells = []
    setup_tested_total = 0
    for (stype, sess, clab), grp in matched.groupby(['setup_type', 'sess', 'cluster_label'], sort=True):
        setup_tested_total += 1
        st = _fire_cell_stats(grp, thirds, baseline_mean=setup_base.get((stype, sess)), seed=SEED + 3000 + len(setup_cells))
        if st is not None:
            st['setup_type'] = str(stype)
            st['sess'] = str(sess)
            st['cluster_label'] = str(clab)
            st['description'] = prof_desc.get(str(clab), '')
            setup_cells.append(st)

    bh_s = benjamini_hochberg([r['p_two_sided'] for r in setup_cells], q=BH_Q)
    for r, (q_adj, passed) in zip(setup_cells, bh_s):
        r['bh_q_adj'] = q_adj
        r['bh_pass_q10'] = passed
    setup_cells.sort(key=lambda r: -(r['dollars_per_trade'] if r['dollars_per_trade'] is not None else -1e9))

    return {
        'fire_meta': meta,
        'primary_total': int(len(prim)),
        'matched_exact': exact_hits,
        'matched_m_minus_1': fallback_hits,
        'unmatched': int((prim['cluster_label'] == 'UNMATCHED').sum()),
        'thirds_windows': {
            k: [min(v), max(v)] if v else None for k, v in thirds.items()
        },
        'multiplicity': {
            'cluster_aggregate_n_ge_20': len(cluster_rows),
            'unit_dir_cells_evaluated': unit_tested_total,
            'unit_dir_cells_n_ge_20': len(unit_cells),
            'setup_type_cells_evaluated': setup_tested_total,
            'setup_type_cells_n_ge_20': len(setup_cells),
        },
        'cluster_scorecard': cluster_rows,
        'unit_cluster_cells_n_ge_20': unit_cells,
        'setup_cluster_cells_n_ge_20': setup_cells,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--clusters-parquet', default=os.path.join(ROOT, 'scratch', 'situation_discovery', 'minute_clusters.parquet'))
    ap.add_argument('--discovery-json', default=os.path.join(ROOT, 'scratch', 'situation_discovery', 'discovery_summary.json'))
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'reports', 'situation_discovery_2026-11-26.json'))
    ap.add_argument('--no-log-look', action='store_true')
    args = ap.parse_args()

    disc = json.load(open(args.discovery_json))
    k_rth = int(disc['rth_winner']['k'])
    k_glx = int(disc['glx_winner']['k'])
    n_market_tests = (k_rth + k_glx) * len(TARGETS)

    look_id = None
    if not args.no_log_look:
        look_id = log_explore_look(
            n_market_tests,
            f'J125 situation discovery CONFIRM eval: RTH K={k_rth} + GLX K={k_glx} x 4 targets ({n_market_tests} tests) + fire_sim LIVE setup scorecard (implemented: false)',
        )
        print(f'Logged ONE EXPLORE look: id={look_id}, family={LOOK_FAMILY}, tests={n_market_tests}')

    cl_df = pd.read_parquet(args.clusters_parquet)
    BMS.assert_no_sealed_or_future(cl_df['eff_session_date'], label='minute_clusters')

    conf_df = cl_df[cl_df['split'] == 'CONFIRM'].copy().reset_index(drop=True)
    print(f'Evaluating Part (a) on CONFIRM half: {len(conf_df)} minutes across {conf_df["eff_session_date"].nunique()} days...')
    conf_targets = compute_confirm_minute_targets(conf_df)
    profiles_by_sess = {'RTH': disc['rth_profiles'], 'GLX': disc['glx_profiles']}
    part_a = evaluate_part_a_markets(conf_targets, profiles_by_sess)

    print('Evaluating Part (b) on fire_sim LIVE (2026-07-09..2026-11-25, blind-masked)...')
    part_b = evaluate_part_b_setups(cl_df, profiles_by_sess)

    payload = {
        'generated_at': dt.datetime.now().isoformat(timespec='seconds'),
        'prereg': PREREG_REL,
        'look_id': look_id,
        'look_family': LOOK_FAMILY,
        'market_tests_count': n_market_tests,
        'bh_q': BH_Q,
        'discovery': disc,
        'part_a_confirm_market_targets': part_a,
        'part_b_fire_sim_setup_scorecard': part_b,
    }

    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    tmp = args.out_json + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, args.out_json)
    print(f'Wrote {args.out_json}')


if __name__ == '__main__':
    main()
