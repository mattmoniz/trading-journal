#!/usr/bin/env python3
"""Shadow Self-Improvement Tournament ("The Tournament", JOB J103).

Prereg: docs/SHADOW_TOURNAMENT_PREREG_20261125.md
Family: shadow_tournament_20261125 (Register row 187)
Scope: STRICTLY SHADOW-ONLY. Controls zero live or Sim1 orders.

Evaluates 5 books on the exact same clean candidate fire pool as unified_account.py:
  B0 (Champion):     S2 rate-scaled day switch (k=0.75, cap 15/20) + off-for-the-day + $1,000 DLL replay
  B1 (Zero-tuition): Units start BENCHED until causal prior-window shadow P&L > 0 + off-for-the-day + $1,000 DLL
  B2 (Prop-sized):   B1 minus units whose causal trailing-60d p95 single-trade loss > PROP_RISK_LIMIT_USD ($400)
  B3 (Challenger 1): Starts as B0 + Environment All-Clear E1 (J96, env_allclear.py, q_clear=0.60)
  B4 (Challenger 2): Starts as B0 + Causal Refire Cooldown (1 fire per unit per N_u(d) min, N derived from data)

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/tournament.py
"""
import argparse
import datetime as dt
import heapq
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim')) else MAIN_ROOT

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import adaptive_switch as AS  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import env_allclear as EA  # noqa: E402
import first_two_tell as FT  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import onoff_shadow_journal as OSJ  # noqa: E402
import switch_day_replay as SD  # noqa: E402

# Named Business Parameters (external prop/account rules, prereg Section 2)
DAILY_LOSS_LIMIT_USD = 1000.0
PROP_RISK_LIMIT_USD = 400.0
PROP_DD_WEIGHT = 1.5
MAX_GATING_LAYERS = 3

# Frozen Strategy & Tournament Parameters (prereg Sections 1, 3, 4, 5)
FORWARD_START = '2026-11-26'
S2_K_SCALE = 0.75
S2_CAP_AT_S1 = True
E1_Q_CLEAR = 0.60
TIER_WINDOW_DAYS = 60
P95_MIN_CLOSED_TRADES = 5
P95_MIN_LOSSES = 3
COOLDOWN_MIN_UNIT_SAMPLES = 10

KILL_MIN_DISAGREED = 12
KILL_Z_THRESH = -1.5
KILL_DD_WORSE_USD = 500.0
PROMOTE_MIN_DISAGREED = 25
PROMOTE_MIN_SESSIONS = 15
N_BOOT = 2000
BOOT_SEED = 20261125

QUEUE_PATH = os.path.join(HERE, 'tournament_queue.json')
OUT_PATH = os.path.join(ROOT, 'scratch', 'onoff_journal', 'tournament.json')
STATE_PATH = os.path.join(ROOT, 'scratch', 'onoff_journal', 'tournament_state.json')

DEFAULT_CHAMPION_SPEC = {
    'id': 'b0_s2_offday_dll1k',
    'name': 'B0 Champion (S2 + Off-day + $1k DLL)',
    'day_switch': 's2',
    'prop_risk_limit': None,
    'env_gate': None,
    'intraday_brake': 'off_for_day',
    'refire_cooldown': None,
    'dll': DAILY_LOSS_LIMIT_USD,
}


def load_queue_config(queue_path=QUEUE_PATH):
    with open(queue_path, 'r', encoding='utf-8') as fh:
        return json.load(fh)


def _active_layer_count(spec):
    """Count live gating layers in a book spec (complexity cap <= 3)."""
    n = 0
    if spec.get('day_switch') not in (None, 'none'):
        n += 1
    if spec.get('intraday_brake') not in (None, 'none') or spec.get('dll') is not None:
        n += 1
    if spec.get('env_gate') is not None or spec.get('refire_cooldown') is not None:
        n += 1
    return n


def build_challenger_book_spec(champion_spec, challenger_cfg):
    """Overlay a challenger config onto champion_spec, enforcing one-in-one-out."""
    spec = dict(champion_spec)
    replaces = challenger_cfg.get('replaces_layer') or challenger_cfg.get('layer_type')
    params = dict(challenger_cfg.get('params') or {})
    if replaces == 'env_gate':
        spec['refire_cooldown'] = None
        spec['env_gate'] = {'type': 'e1', 'q_clear': float(params.get('q_clear', E1_Q_CLEAR))}
    elif replaces == 'refire_cooldown':
        spec['env_gate'] = None
        spec['refire_cooldown'] = {'min_unit_samples': int(params.get('min_unit_samples', COOLDOWN_MIN_UNIT_SAMPLES))}
    elif replaces == 'day_switch':
        spec['day_switch'] = params.get('day_switch', 's2')
    elif replaces == 'intraday_brake':
        spec['intraday_brake'] = params.get('intraday_brake', 'off_for_day')
    else:
        raise ValueError(f'Unknown replaces_layer: {replaces}')
    if _active_layer_count(spec) > MAX_GATING_LAYERS:
        raise ValueError(f'Complexity cap exceeded: {_active_layer_count(spec)} > {MAX_GATING_LAYERS}')
    spec['id'] = challenger_cfg['id']
    spec['name'] = challenger_cfg['name']
    return spec


def apply_promotion(state, slot, promotion_date, queue_cfg=None):
    """One-in-one-out promotion: challenger replaces champion's layer and frees slot."""
    slot_state = state['slots'][slot]
    chal_cfg = slot_state.get('challenger')
    if not chal_cfg:
        raise ValueError(f'Slot {slot} has no active challenger to promote')
    old_champ = dict(state['champion'])
    new_champ = build_challenger_book_spec(old_champ, chal_cfg)
    new_champ['id'] = f"champ_{chal_cfg['id']}"
    new_champ['name'] = f"Champion ({chal_cfg['name']})"

    promo_rec = {
        'slot': slot,
        'promoted_id': chal_cfg['id'],
        'promoted_name': chal_cfg['name'],
        'replaces_layer': chal_cfg.get('replaces_layer'),
        'previous_champion_id': old_champ.get('id'),
        'new_champion_id': new_champ['id'],
        'promoted_on': str(promotion_date),
    }
    state['champion'] = new_champ
    state.setdefault('promotions', []).append(promo_rec)

    # Reset forward comparison clock for all remaining slots against the new champion
    next_sess = OSJ.next_trading_day(str(promotion_date))
    for s_key, s_obj in state['slots'].items():
        if s_key == slot:
            nxt = _pop_next_queued(state, queue_cfg)
            if nxt is not None:
                s_obj['challenger'] = nxt
                s_obj['slot_start_date'] = next_sess
                s_obj['status'] = 'RUNNING'
            else:
                s_obj['challenger'] = None
                s_obj['slot_start_date'] = next_sess
                s_obj['status'] = 'OPEN'
        elif s_obj.get('challenger') is not None:
            s_obj['slot_start_date'] = next_sess
            s_obj['status'] = 'RUNNING'
    return state, promo_rec


def _pop_next_queued(state, queue_cfg):
    """Return the first unconsumed entry from queue_cfg['queue'] and mark it consumed."""
    if not queue_cfg:
        return None
    used = set(state.get('consumed_queue_ids', []))
    for item in queue_cfg.get('queue', []):
        cid = item.get('id')
        if cid and cid not in used:
            state.setdefault('consumed_queue_ids', []).append(cid)
            return dict(item)
    return None


def init_or_load_state(state_path=STATE_PATH, queue_cfg=None, persist=True):
    if os.path.exists(state_path):
        with open(state_path, 'r', encoding='utf-8') as fh:
            return json.load(fh)
    qcfg = queue_cfg or load_queue_config()
    defaults = qcfg.get('default_slots', {})
    state = {
        'version': 1,
        'forward_start': FORWARD_START,
        'champion': dict(DEFAULT_CHAMPION_SPEC),
        'slots': {
            'B3': {
                'challenger': dict(defaults['B3']),
                'slot_start_date': FORWARD_START,
                'status': 'RUNNING',
            },
            'B4': {
                'challenger': dict(defaults['B4']),
                'slot_start_date': FORWARD_START,
                'status': 'RUNNING',
            },
        },
        'autopsies': [],
        'promotions': [],
        'consumed_queue_ids': [],
    }
    if persist:
        save_state(state, state_path)
    return state


def save_state(state, state_path=STATE_PATH):
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    tmp = state_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, state_path)


def compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=PROP_RISK_LIMIT_USD, window_days=TIER_WINDOW_DAYS):
    """For each (unit_dir, eff_session_date), compute strictly causal closed stats prior to dec_t(d, sess).

    Returns dict[(unit_dir, d)] -> {
        'n_closed': int,
        'shadow_net': float,
        'p95_loss': float,
        'floor_down': int,
        'prop_excluded': bool,
        'tier': int,
        'tier_label': str,
        'cooldown_min': float,
    }
    """
    out = {}
    if len(df) == 0:
        return out

    hold_mins_all = np.maximum(
        0.0,
        (pd.to_datetime(df['exit_abs']) - pd.to_datetime(df['fired_ts'])).dt.total_seconds().values / 60.0,
    )
    work = df.copy()
    work['_hold_min'] = hold_mins_all
    work['_exit_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    work['_sg'] = work['style_group'].astype(str) if 'style_group' in work.columns else 'ALL'
    work['_grp_key'] = work['_sg'] + '|' + work['sess'].astype(str)

    # Pre-index group and global closed trades by exit_ns for causal cooldown fallback
    grp_ex = {}
    grp_hm = {}
    for gk, gg in work.groupby('_grp_key', sort=False):
        gs = gg.sort_values('_exit_ns')
        grp_ex[gk] = gs['_exit_ns'].values
        grp_hm[gk] = gs['_hold_min'].values
    glob_s = work.sort_values('_exit_ns')
    glob_ex = glob_s['_exit_ns'].values
    glob_hm = glob_s['_hold_min'].values

    for udir, ug in work.groupby('unit_dir', sort=False):
        sess = str(ug['sess'].iloc[0])
        gk = str(ug['_grp_key'].iloc[0])
        active_days = sorted(ug['eff_session_date'].astype(str).unique())
        day_groups = {}
        for d, dg in ug.groupby(ug['eff_session_date'].astype(str), sort=True):
            day_groups[d] = (
                dg['_exit_ns'].values,
                dg['y'].values.astype(float),
                dg['_hold_min'].values,
            )

        target_days = sorted(set(active_days) | set(all_days))
        for d in target_days:
            dec_t_ns = int(SD.decision_time_for_session(d, sess).to_datetime64().astype('datetime64[ns]').astype(np.int64))
            # Collect closed fires across strictly prior active days within trailing window_days
            prior_days_closed = []
            closed_y_list = []
            closed_hm_list = []
            for d_prev in active_days:
                if d_prev >= d:
                    break
                ex_arr, y_arr, hm_arr = day_groups[d_prev]
                m = ex_arr < dec_t_ns
                if m.any():
                    prior_days_closed.append((d_prev, int(m.sum()), y_arr[m], hm_arr[m]))

            tail_days = prior_days_closed[-window_days:]
            hist_counts = [x[1] for x in tail_days]
            floor_down = int(AS._causal_scaled_floor(hist_counts, 5, S2_K_SCALE, cap_val=15 if S2_CAP_AT_S1 else None))

            if tail_days:
                y_cat = np.concatenate([x[2] for x in tail_days])
                hm_cat = np.concatenate([x[3] for x in tail_days])
            else:
                y_cat = np.zeros(0, dtype=float)
                hm_cat = np.zeros(0, dtype=float)

            n_closed = int(len(y_cat))
            shadow_net = float(y_cat.sum()) if n_closed > 0 else 0.0
            losses = -y_cat[y_cat < 0.0]
            if n_closed >= P95_MIN_CLOSED_TRADES and len(losses) >= P95_MIN_LOSSES:
                p95_loss = float(np.quantile(losses, 0.95))
            else:
                p95_loss = 0.0
            prop_excluded = bool(p95_loss > prop_risk_limit)

            if n_closed < floor_down or shadow_net <= 0.0:
                tier, tier_label = 3, 'quarantine'
            elif prop_excluded:
                tier, tier_label = 2, 'sim1_only'
            else:
                tier, tier_label = 1, 'prop_ready'

            # Causal median hold duration (minutes) for B4 refire cooldown
            if len(hm_cat) >= COOLDOWN_MIN_UNIT_SAMPLES:
                cd_min = float(np.median(hm_cat))
            else:
                g_ex = grp_ex.get(gk)
                g_idx = int(np.searchsorted(g_ex, dec_t_ns, side='left')) if g_ex is not None else 0
                if g_idx >= COOLDOWN_MIN_UNIT_SAMPLES:
                    cd_min = float(np.median(grp_hm[gk][:g_idx]))
                else:
                    gl_idx = int(np.searchsorted(glob_ex, dec_t_ns, side='left'))
                    cd_min = float(np.median(glob_hm[:gl_idx])) if gl_idx > 0 else 0.0

            out[(udir, d)] = {
                'n_closed': n_closed,
                'shadow_net': round(shadow_net, 2),
                'p95_loss': round(p95_loss, 2),
                'floor_down': floor_down,
                'prop_excluded': prop_excluded,
                'tier': tier,
                'tier_label': tier_label,
                'cooldown_min': round(cd_min, 2),
            }
    return out


def simulate_zero_tuition_unit(unit_df, all_days, k_scale=S2_K_SCALE, cap_at_s1=S2_CAP_AT_S1, w_down=5, c_min=5, w_up=7):
    """Strictly causal S2 unit switch where units start BENCHED until prior-window shadow P&L > 0."""
    if len(unit_df) == 0:
        return np.zeros(0, dtype=bool)
    sess = str(unit_df['sess'].iloc[0])
    active_days = sorted(unit_df['eff_session_date'].astype(str).unique())
    all_set = sorted(set(all_days) | set(active_days))
    di = {d: i for i, d in enumerate(all_set)}
    day_fires = {
        d: (g['exit_abs'].values, g['y'].values.astype(float))
        for d, g in unit_df.groupby(unit_df['eff_session_date'].astype(str), sort=True)
    }

    on = False
    graduated = False
    bench_day = active_days[0]
    bench_active_len = 0
    day_on_map = {}

    for d in active_days:
        dec_t = SD.decision_time_for_session(d, sess).to_datetime64()
        hist = []
        for d_prev in active_days:
            if d_prev >= d:
                break
            ex_arr, y_arr = day_fires[d_prev]
            res = ex_arr < dec_t
            n_res = int(res.sum())
            if n_res > 0:
                hist.append((d_prev, float(y_arr[res].sum()), n_res))

        if not graduated:
            if len(hist) >= w_up:
                hist_counts = [x[2] for x in hist]
                floor_up = AS._causal_scaled_floor(hist_counts, w_up, k_scale, cap_val=20 if cap_at_s1 else None)
                tail = hist[-w_up:]
                tot_fires = sum(x[2] for x in tail)
                win_pnl = sum(x[1] for x in tail)
                if tot_fires >= floor_up and win_pnl > 0.0:
                    on = True
                    graduated = True
        else:
            if on:
                if EA._e0_bench_triggered(hist, k_scale, cap_at_s1, w_down=w_down):
                    on = False
                    bench_day = d
                    bench_active_len = len(hist)
            else:
                if EA._e0_earned(hist, d, di, bench_day, bench_active_len, k_scale, cap_at_s1, c_min=c_min, w_up=w_up):
                    on = True
        day_on_map[d] = on

    return unit_df['eff_session_date'].astype(str).map(day_on_map).values.astype(bool)


def build_sig_class_mix_map(fires_df=None):
    """Build {fire_id: sig_class_mix} reusing first_two_tell causal classifier + trailing P90 big loss (hr-022)."""
    e = FT.classify_signals_causally(FT.load_enriched_fires())
    e['eff_session_date'] = e['eff_session_date'].astype(str)
    if fires_df is not None and len(fires_df) > 0:
        e = e[e['eff_session_date'] <= str(fires_df['eff_session_date'].max())].copy()
    e = e.sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)
    e['is_loss'] = e['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])
    big = np.zeros(len(e), dtype=bool)
    for _, g in e.groupby('dist_pool'):
        for sd_ in sorted(g['eff_session_date'].astype(str).unique()):
            prior = g[(g['eff_session_date'].astype(str) < sd_) & g['is_loss']]['y']
            if len(prior) < 15:
                continue
            thr = float(np.quantile(-prior.values, 0.90))
            idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['is_loss'] & (-g['y'] > thr)]
            big[idx] = True
    e['sig_class_mix'] = np.where(big, 'RUN_OVER', e['sig_class_2d'])
    return dict(zip(e['id'].astype(int), e['sig_class_mix'].astype(str)))


def simulate_book(df, all_days, spec, unit_stats, sig_class_map=None):
    """Run one tournament book causally across df (sorted by eff_session_date, fired_ts, id).

    Returns boolean taken mask aligned with df.
    """
    n = len(df)
    if n == 0:
        return np.zeros(0, dtype=bool)

    # 1. Pre-open / env gate mask
    ds_mode = spec.get('day_switch', 's2')
    env_gate = spec.get('env_gate')

    if env_gate and env_gate.get('type') == 'e1':
        q_clear = float(env_gate.get('q_clear', E1_Q_CLEAR))
        day_mask = EA.simulate_e1_dataset(
            df, all_days, {}, {'k_scale': S2_K_SCALE, 'cap_at_s1': S2_CAP_AT_S1}, q_clear=q_clear
        )
    elif ds_mode == 's2':
        day_mask = AS.run_s2_day_switch(df, all_days, k_scale=S2_K_SCALE, cap_at_s1=S2_CAP_AT_S1)
    elif ds_mode == 's2_zero_tuition':
        day_mask = np.zeros(n, dtype=bool)
        for _, g in df.groupby('unit_dir', sort=False):
            m = simulate_zero_tuition_unit(g.reset_index(drop=True), all_days=all_days)
            day_mask[g.index.values] = m
    elif ds_mode in (None, 'none'):
        day_mask = np.ones(n, dtype=bool)
    else:
        raise ValueError(f'Unknown day_switch mode: {ds_mode}')

    # Optional prop-risk cap (B2)
    prop_lim = spec.get('prop_risk_limit')
    if prop_lim is not None:
        udirs_arr = df['unit_dir'].astype(str).values
        dates_arr = df['eff_session_date'].astype(str).values
        for i in range(n):
            if day_mask[i]:
                st = unit_stats.get((udirs_arr[i], dates_arr[i]))
                if st and st['p95_loss'] > float(prop_lim):
                    day_mask[i] = False

    # 2. Intraday causal gates: off-for-the-day + refire cooldown + $1,000 DLL
    use_offday = spec.get('intraday_brake') == 'off_for_day'
    cd_cfg = spec.get('refire_cooldown')
    dll = float(spec['dll']) if spec.get('dll') is not None else None

    ids = df['id'].astype(int).values
    dates = df['eff_session_date'].astype(str).values
    udirs = df['unit_dir'].astype(str).values
    fired_ns = pd.to_datetime(df['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    exit_ns = pd.to_datetime(df['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    ys = df['y'].values.astype(float)

    sig_cls = [
        (sig_class_map.get(int(fid), 'NEUTRAL') if sig_class_map else 'NEUTRAL')
        for fid in ids
    ]
    if 'sig_class_mix' in df.columns and sig_class_map is None:
        sig_cls = df['sig_class_mix'].astype(str).values.tolist()

    taken = np.zeros(n, dtype=bool)
    start_i = 0
    while start_i < n:
        cur_d = dates[start_i]
        end_i = start_i + 1
        while end_i < n and dates[end_i] == cur_d:
            end_i += 1

        sess_heap = []
        sess_realized = 0.0
        unit_pending = defaultdict(list)
        unit_resolved = defaultdict(list)
        last_taken_ns = {}

        for i in range(start_i, end_i):
            t_f = int(fired_ns[i])
            u = udirs[i]

            while sess_heap and sess_heap[0][0] < t_f:
                _, _, p_pnl = heapq.heappop(sess_heap)
                sess_realized += p_pnl

            if use_offday and unit_pending[u]:
                still = []
                newly = []
                for item in unit_pending[u]:
                    if item[0] < t_f:
                        newly.append(item)
                    else:
                        still.append(item)
                unit_pending[u] = still
                if newly:
                    newly.sort(key=lambda x: (x[0], x[1]))
                    for _, _, sc in newly:
                        if sc != 'NEUTRAL':
                            unit_resolved[u].append(sc)

            if not day_mask[i]:
                continue

            if use_offday:
                res_u = unit_resolved[u]
                first_two = res_u[:2]
                n_loss = sum(1 for sc in res_u if sc in ('FAIR-FIGHT', 'RUN_OVER'))
                if n_loss >= 2 or ('RUN_OVER' in first_two):
                    continue

            if cd_cfg is not None:
                prev_ns = last_taken_ns.get(u)
                if prev_ns is not None:
                    cd_min = float((unit_stats.get((u, cur_d)) or {}).get('cooldown_min', 0.0))
                    if (t_f - prev_ns) < cd_min * 60e9:
                        continue

            if dll is not None and sess_realized <= -dll:
                continue

            taken[i] = True
            last_taken_ns[u] = t_f
            heapq.heappush(sess_heap, (int(exit_ns[i]), int(ids[i]), float(ys[i])))
            if use_offday:
                unit_pending[u].append((int(exit_ns[i]), int(ids[i]), sig_cls[i]))

        start_i = end_i

    return taken


def compute_book_metrics(df, mask):
    """Compute net, max trailing DD, Prop Score = net - 1.5 * DD, trades, fires, sessions."""
    if len(df) == 0:
        return {'net': 0.0, 'max_trailing_dd': 0.0, 'prop_score': 0.0, 'trades': 0, 'fires': 0, 'sessions': 0}
    m = np.asarray(mask, dtype=bool)
    pnl = np.where(m, df['y'].values.astype(float), 0.0)
    dates = df['eff_session_date'].astype(str).values
    daily = pd.Series(pnl).groupby(dates, sort=True).sum()
    stats = ib._equity_stats(daily)
    net = float(stats['net_dollars'])
    dd = float(stats['max_drawdown'])
    prop_score = round(net - PROP_DD_WEIGHT * dd, 2)
    return {
        'net': round(net, 2),
        'max_trailing_dd': round(dd, 2),
        'prop_score': prop_score,
        'trades': int(m.sum()),
        'fires': int(len(df)),
        'sessions': int(len(daily)),
        # 2026-11-26 (user: chart the competition books like the unified chart): cumulative daily $ per session
        'curve': [[str(k), round(float(v), 2)] for k, v in daily.cumsum().items()],
    }


def score_challenger_vs_champion(df, mask_chal, mask_champ, champ_dd, chal_dd, n_boot=N_BOOT, seed=BOOT_SEED):
    """Paired delta ONLY on disagreed fires, day-clustered SE/z-score, and day-block CI80."""
    if len(df) == 0:
        return {
            'n_disagreed': 0, 'n_disagreed_sessions': 0, 'n_sessions': 0,
            'delta': 0.0, 'se_delta': None, 'z_score': None, 'ci80': None,
            'dd_diff': round(float(chal_dd - champ_dd), 2),
        }
    m0 = np.asarray(mask_champ, dtype=bool)
    mk = np.asarray(mask_chal, dtype=bool)
    dis = (mk != m0)
    n_dis = int(dis.sum())
    n_sessions = int(df['eff_session_date'].astype(str).nunique())
    dd_diff = round(float(chal_dd - champ_dd), 2)
    if n_dis == 0:
        return {
            'n_disagreed': 0, 'n_disagreed_sessions': 0, 'n_sessions': n_sessions,
            'delta': 0.0, 'se_delta': None, 'z_score': None, 'ci80': None,
            'dd_diff': dd_diff,
        }

    y_dis = df['y'].values.astype(float)[dis]
    d_dis = np.where(mk[dis], y_dis, 0.0) - np.where(m0[dis], y_dis, 0.0)
    dates_dis = df['eff_session_date'].astype(str).values[dis]
    day_deltas = pd.Series(d_dis).groupby(dates_dis, sort=True).sum().values.astype(float)
    g_days = int(len(day_deltas))
    delta = float(day_deltas.sum())

    if g_days >= 2:
        se_delta = float(math.sqrt(g_days * float(np.var(day_deltas, ddof=1))))
        z_score = round(delta / se_delta, 3) if se_delta > 0 else None
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, g_days, size=(n_boot, g_days))
        boot_sums = day_deltas[idx].sum(axis=1)
        lo, hi = np.percentile(boot_sums, [10.0, 90.0])
        ci80 = [round(float(lo), 2), round(float(hi), 2)]
        se_out = round(se_delta, 2)
    else:
        se_out, z_score, ci80 = None, None, None

    return {
        'n_disagreed': n_dis,
        'n_disagreed_sessions': g_days,
        'n_sessions': n_sessions,
        'delta': round(delta, 2),
        'se_delta': se_out,
        'z_score': z_score,
        'ci80': ci80,
        'dd_diff': dd_diff,
    }


def evaluate_challenger_status(comp):
    """Apply preregistered KILL / PROMOTE flags to a forward disagreed-fire comparison dict."""
    n_dis = int(comp.get('n_disagreed', 0))
    n_sess = int(comp.get('n_sessions', 0))
    n_dis_sess = int(comp.get('n_disagreed_sessions', 0))
    delta = float(comp.get('delta', 0.0))
    z = comp.get('z_score')
    ci80 = comp.get('ci80')
    dd_diff = float(comp.get('dd_diff', 0.0))

    if n_dis >= KILL_MIN_DISAGREED:
        if (z is not None and z < KILL_Z_THRESH) or (dd_diff > KILL_DD_WORSE_USD):
            reason = 'DD_WORSE_GT_500' if dd_diff > KILL_DD_WORSE_USD else 'DELTA_LT_NEG_1_5_SIGMA'
            return 'KILL', reason

    if (
        n_dis >= PROMOTE_MIN_DISAGREED
        and n_sess >= PROMOTE_MIN_SESSIONS
        and n_dis_sess >= 2
        and delta > 0.0
        and ci80 is not None
        and ci80[0] > 0.0
        and dd_diff <= 0.0
    ):
        return 'PROMOTE_READY', 'BEATS_B0_FORWARD'

    return 'RUNNING', None


def process_kill_autopsy(state, slot, comp, champ_metrics, chal_metrics, kill_date, queue_cfg=None):
    """Log autopsy for a killed challenger, free the slot, and pull next queued idea if available."""
    slot_state = state['slots'][slot]
    chal = slot_state.get('challenger')
    autopsy = {
        'slot': slot,
        'challenger_id': chal['id'] if chal else None,
        'challenger_name': chal['name'] if chal else None,
        'start_date': slot_state.get('slot_start_date'),
        'kill_date': str(kill_date),
        'reason': comp.get('status_reason'),
        'n_disagreed': comp.get('n_disagreed'),
        'delta': comp.get('delta'),
        'z_score': comp.get('z_score'),
        'ci80': comp.get('ci80'),
        'dd': chal_metrics.get('max_trailing_dd'),
        'champion_dd': champ_metrics.get('max_trailing_dd'),
        'prop_score': chal_metrics.get('prop_score'),
    }
    state.setdefault('autopsies', []).append(autopsy)
    next_sess = OSJ.next_trading_day(str(kill_date))
    nxt = _pop_next_queued(state, queue_cfg)
    if nxt is not None:
        slot_state['challenger'] = nxt
        slot_state['slot_start_date'] = next_sess
        slot_state['status'] = 'RUNNING'
    else:
        slot_state['challenger'] = None
        slot_state['slot_start_date'] = next_sess
        slot_state['status'] = 'OPEN'
    return autopsy


def run_tournament_from_frames(df, state, sig_class_map=None, queue_cfg=None, forward_start=FORWARD_START, apply_kills=True):
    """Pure end-to-end tournament computation on prepared fires DataFrame (unit-testable without DB)."""
    work = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    all_days = sorted(work['eff_session_date'].astype(str).unique().tolist())
    last_sd = all_days[-1] if all_days else None
    target_sd = OSJ.next_trading_day(last_sd) if last_sd else forward_start
    tier_days = all_days + ([target_sd] if target_sd not in all_days else [])

    unit_stats = compute_causal_unit_stats_by_day(work, tier_days, prop_risk_limit=PROP_RISK_LIMIT_USD)

    b1_spec = {
        'id': 'b1_zero_tuition',
        'name': 'B1 Zero-Tuition',
        'day_switch': 's2_zero_tuition',
        'prop_risk_limit': None,
        'env_gate': None,
        'intraday_brake': 'off_for_day',
        'refire_cooldown': None,
        'dll': DAILY_LOSS_LIMIT_USD,
    }
    b2_spec = {
        'id': 'b2_prop_core',
        'name': 'B2 Prop Core ($400 cap)',
        'day_switch': 's2_zero_tuition',
        'prop_risk_limit': PROP_RISK_LIMIT_USD,
        'env_gate': None,
        'intraday_brake': 'off_for_day',
        'refire_cooldown': None,
        'dll': DAILY_LOSS_LIMIT_USD,
    }

    books_spec = {
        'B0': state['champion'],
        'B1': b1_spec,
        'B2': b2_spec,
    }
    for slot in ('B3', 'B4'):
        s_cfg = state['slots'][slot]
        if s_cfg.get('challenger') is not None:
            books_spec[slot] = build_challenger_book_spec(state['champion'], s_cfg['challenger'])
        else:
            books_spec[slot] = None

    masks = {}
    for bkey, bspec in books_spec.items():
        if bspec is not None:
            masks[bkey] = simulate_book(work, all_days, bspec, unit_stats, sig_class_map=sig_class_map)
        else:
            masks[bkey] = None

    dates_s = work['eff_session_date'].astype(str)
    rep_idx = (dates_s < forward_start).values
    fwd_idx = (dates_s >= forward_start).values
    df_rep = work[rep_idx].reset_index(drop=True)
    df_fwd = work[fwd_idx].reset_index(drop=True)

    books_out = []
    for bkey in ('B0', 'B1', 'B2', 'B3', 'B4'):
        bspec = books_spec[bkey]
        if bspec is None:
            books_out.append({
                'book': bkey,
                'role': 'challenger',
                'name': f'{bkey} (slot open)',
                'id': None,
                'status': 'OPEN',
                'forward': compute_book_metrics(df_fwd, np.zeros(len(df_fwd), dtype=bool)),
                'replay': None,
            })
            continue

        m_all = masks[bkey]
        fwd_m = compute_book_metrics(df_fwd, m_all[fwd_idx])
        rep_m = compute_book_metrics(df_rep, m_all[rep_idx])
        role = 'champion' if bkey == 'B0' else ('benchmark' if bkey in ('B1', 'B2') else 'challenger')
        books_out.append({
            'book': bkey,
            'role': role,
            'id': bspec['id'],
            'name': bspec['name'],
            'forward': fwd_m,
            'replay': rep_m,
        })

    champ_fwd = next(b['forward'] for b in books_out if b['book'] == 'B0')
    champ_rep = next(b['replay'] for b in books_out if b['book'] == 'B0')

    challengers_out = []
    for slot in ('B3', 'B4'):
        s_cfg = state['slots'][slot]
        c_obj = s_cfg.get('challenger')
        if c_obj is None:
            challengers_out.append({
                'slot': slot, 'id': None, 'name': 'Open slot (awaiting queue)',
                'status': 'OPEN', 'slot_start_date': s_cfg.get('slot_start_date'),
                'forward': None, 'replay': None,
            })
            continue

        slot_start = s_cfg.get('slot_start_date', forward_start)
        eff_fwd_mask = (dates_s >= max(forward_start, slot_start)).values
        df_slot_fwd = work[eff_fwd_mask].reset_index(drop=True)
        m0_sf = masks['B0'][eff_fwd_mask]
        mk_sf = masks[slot][eff_fwd_mask]
        sf_b0_m = compute_book_metrics(df_slot_fwd, m0_sf)
        sf_bk_m = compute_book_metrics(df_slot_fwd, mk_sf)

        fwd_comp = score_challenger_vs_champion(
            df_slot_fwd, mk_sf, m0_sf, sf_b0_m['max_trailing_dd'], sf_bk_m['max_trailing_dd']
        )
        status, reason = evaluate_challenger_status(fwd_comp)
        fwd_comp['status'] = status
        fwd_comp['status_reason'] = reason

        # Replay context (NEVER used for promote/kill)
        bk_rep = next(b['replay'] for b in books_out if b['book'] == slot)
        rep_comp = score_challenger_vs_champion(
            df_rep, masks[slot][rep_idx], masks['B0'][rep_idx],
            champ_rep['max_trailing_dd'], bk_rep['max_trailing_dd']
        )

        if apply_kills and status == 'KILL' and len(df_slot_fwd) > 0:
            process_kill_autopsy(state, slot, fwd_comp, sf_b0_m, sf_bk_m, last_sd, queue_cfg=queue_cfg)

        challengers_out.append({
            'slot': slot,
            'id': c_obj['id'],
            'name': c_obj['name'],
            'replaces_layer': c_obj.get('replaces_layer'),
            'description': c_obj.get('description'),
            'slot_start_date': slot_start,
            'status': status,
            'status_reason': reason,
            'forward': fwd_comp,
            'replay': rep_comp,
        })

    # Nightly causal tier table for target_sd
    active_units = sorted(work['unit_dir'].astype(str).unique().tolist())
    tier_rows = []
    for u in active_units:
        st = unit_stats.get((u, target_sd))
        if st:
            tier_rows.append({'unit': u, **st})
    tier_rows.sort(key=lambda r: (r['tier'], -r['shadow_net'], r['unit']))
    tier_counts = {
        'tier1_prop_ready': sum(1 for r in tier_rows if r['tier'] == 1),
        'tier2_sim1_only': sum(1 for r in tier_rows if r['tier'] == 2),
        'tier3_quarantine': sum(1 for r in tier_rows if r['tier'] == 3),
        'total_units': len(tier_rows),
    }

    return {
        'generatedAt': dt.datetime.now().isoformat(timespec='seconds'),
        'prereg': 'docs/SHADOW_TOURNAMENT_PREREG_20261125.md',
        'forwardStart': forward_start,
        'replayWindow': f"{all_days[0]}..{df_rep['eff_session_date'].max()}" if len(df_rep) else None,
        'forwardWindow': f"{df_fwd['eff_session_date'].min()}..{df_fwd['eff_session_date'].max()}" if len(df_fwd) else None,
        'targetSession': target_sd,
        'parameters': {
            'dailyLossLimitUsd': DAILY_LOSS_LIMIT_USD,
            'propRiskLimitUsd': PROP_RISK_LIMIT_USD,
            'propDdWeight': PROP_DD_WEIGHT,
            'maxGatingLayers': MAX_GATING_LAYERS,
            'killMinDisagreed': KILL_MIN_DISAGREED,
            'killZThresh': KILL_Z_THRESH,
            'killDdWorseUsd': KILL_DD_WORSE_USD,
            'promoteMinDisagreed': PROMOTE_MIN_DISAGREED,
            'promoteMinSessions': PROMOTE_MIN_SESSIONS,
        },
        'champion': state['champion'],
        'books': books_out,
        'challengers': challengers_out,
        'tiers': {
            'session': target_sd,
            'counts': tier_counts,
            'units': tier_rows,
        },
        'autopsies': state.get('autopsies', []),
        'promotions': state.get('promotions', []),
        'queueRemaining': len([q for q in (queue_cfg or {}).get('queue', []) if q.get('id') not in set(state.get('consumed_queue_ids', []))]),
        'note': (
            f'Shadow-only 5-book tournament on the clean unified candidate pool (1 MNQ, $2 RT, blind forward-test types masked). '
            f'Forward clock starts {forward_start}. Pre-{forward_start} REPLAY is context only and never used for kill/promote.'
        ),
    }


def build(window_end, out_path=OUT_PATH, state_path=STATE_PATH, queue_path=QUEUE_PATH):
    SD.WINDOW_END = window_end
    FT.WINDOW_END = window_end
    fires = EB.prepare_all_fires(window_end=window_end)
    EB.assert_no_sealed_dates(fires['eff_session_date'], label='tournament fires')
    fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    fires['style_group'] = np.where(
        fires['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT'
    )
    fires = fires.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    # Compute causal J96 E1 env_pct for all fires
    bar_end = (pd.Timestamp(window_end) + pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    sources = EA.load_env_sources(bar_start='2026-06-15', bar_end=bar_end)
    env_df = EA.build_env_features(fires, sources)
    sc_df = EA.compute_causal_env_scores(fires, env_df)
    fires['env_pct'] = sc_df['env_pct'].values

    sig_class_map = build_sig_class_mix_map(fires)
    queue_cfg = load_queue_config(queue_path)
    state = init_or_load_state(state_path, queue_cfg=queue_cfg, persist=True)

    result = run_tournament_from_frames(
        fires, state, sig_class_map=sig_class_map, queue_cfg=queue_cfg, forward_start=FORWARD_START, apply_kills=True
    )
    save_state(state, state_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(result, fh, separators=(',', ':'))
    os.replace(tmp, out_path)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-end', default=(dt.date.today() + dt.timedelta(days=1)).isoformat())
    ap.add_argument('--out', default=OUT_PATH)
    ap.add_argument('--state', default=STATE_PATH)
    ap.add_argument('--queue', default=QUEUE_PATH)
    a = ap.parse_args()
    res = build(a.window_end, out_path=a.out, state_path=a.state, queue_path=a.queue)
    print(f"tournament: replay={res['replayWindow']} forward={res['forwardWindow']} target={res['targetSession']} tiers={res['tiers']['counts']} -> {a.out}")
    for b in res['books']:
        r = b['replay'] or {}
        f = b['forward'] or {}
        print(f"  {b['book']} ({b['name']}): fwd[tr={f.get('trades')} net=${f.get('net')} dd=${f.get('max_trailing_dd')} ps=${f.get('prop_score')}] replay[tr={r.get('trades')} net=${r.get('net')} dd=${r.get('max_trailing_dd')} ps=${r.get('prop_score')}]")
    for c in res['challengers']:
        fc = c['forward'] or {}
        rc = c['replay'] or {}
        print(f"  {c['slot']} [{c['status']}]: fwd dis={fc.get('n_disagreed')} d=${fc.get('delta')} | replay dis={rc.get('n_disagreed')} d=${rc.get('delta')} ci80={rc.get('ci80')}")


if __name__ == '__main__':
    main()
