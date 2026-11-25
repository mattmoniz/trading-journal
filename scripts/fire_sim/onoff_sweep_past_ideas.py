"""J83: Replay past ideas with saved per-event results through the on/off lens (explore only).

Reuses Q10, Q20, HYS, windows, and placebo_pct from scripts/fire_sim/switch_benefit_replay.py,
and applies the J82 day-level come-and-go switch (DAY_HYS_W5_C5_U7) with Markov day placebo.

Usage:
  scripts/msm/guard.sh 1500 /home/mmoniz/trading-journal/scratch/.venv/bin/python -W ignore scripts/fire_sim/onoff_sweep_past_ideas.py
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))

import switch_benefit_replay as SBR

SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
Z80 = 1.2815515655446004


def resolve_path(rel_path):
    p1 = os.path.join(ROOT, rel_path)
    if os.path.exists(p1):
        return p1
    p2 = os.path.join(MAIN_ROOT, rel_path)
    if os.path.exists(p2):
        return p2
    return p1


def get_db_conn():
    env_path = resolve_path('.env')
    env = {}
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, v = line.split('=', 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    if 'DATABASE_URL' in env:
        return psycopg2.connect(env['DATABASE_URL'])
    return psycopg2.connect(
        host=env.get('DB_HOST', 'localhost'),
        port=env.get('DB_PORT', 5432),
        dbname=env.get('DB_NAME', 'trading_journal'),
        user=env.get('DB_USER', 'postgres'),
        password=env.get('DB_PASSWORD', ''),
    )


def filter_non_sealed(df, date_col='sd'):
    ds = df[date_col].astype(str).str[:10]
    mask = (ds < SEALED_START) | (ds > SEALED_END)
    return df[mask].copy()


def split_midpoint_halves(sd_series):
    """Split at the stream's own midpoint date, choosing <= vs < to balance half counts."""
    ds = sd_series.astype(str).str[:10].values
    s_sorted = np.sort(ds)
    mid = s_sorted[len(s_sorted) // 2]
    h1_le = ds <= mid
    h2_gt = ds > mid
    h1_lt = ds < mid
    h2_ge = ds >= mid
    if min(h1_le.sum(), h2_gt.sum()) >= min(h1_lt.sum(), h2_ge.sum()):
        return h1_le, h2_gt, str(mid)
    return h1_lt, h2_ge, str(mid)


def decision_time_for_session(eff_session_date, sess):
    sd = pd.Timestamp(eff_session_date)
    if sess == 'RTH':
        return sd + pd.Timedelta(hours=9, minutes=25)
    return sd - pd.Timedelta(hours=6, minutes=5)


def simulate_day_switch(df, w_down=5, c_min=5, w_up=7):
    """Causal J82 day-level hysteresis on a single event stream DataFrame."""
    if len(df) == 0:
        return pd.DataFrame(), np.zeros(0, dtype=bool)
    sess = str(df['sess'].iloc[0]) if 'sess' in df.columns else 'RTH'
    active_days = sorted(df['sd_str'].unique())
    di = {d: i for i, d in enumerate(active_days)}

    day_events = {}
    for d, g in df.groupby('sd_str', sort=True):
        day_events[d] = (g['exit_abs'].values, g['y'].values.astype(float))

    on = True
    bench_day = None
    bench_active_len = 0
    day_rows = []
    day_on_map = {}

    for d in active_days:
        dec_t = decision_time_for_session(d, sess).to_datetime64()
        hist = []
        for d_prev in active_days:
            if d_prev >= d:
                break
            ex_arr, y_arr = day_events[d_prev]
            res_mask = ex_arr < dec_t
            n_res = int(res_mask.sum())
            if n_res > 0:
                hist.append((d_prev, float(y_arr[res_mask].sum()), n_res))

        if on:
            if len(hist) >= w_down:
                tail = hist[-w_down:]
                tot_fires = sum(x[2] for x in tail)
                pnls = np.array([x[1] for x in tail], dtype=float)
                cond_a = False
                if tot_fires >= 15 and pnls.sum() < 0:
                    losing_frac = float((pnls < 0).mean())
                    sd_w = float(pnls.std(ddof=1)) if len(pnls) > 1 else 0.0
                    ci80_ub = float(pnls.mean() + Z80 * sd_w / math.sqrt(len(pnls)))
                    cond_a = (losing_frac >= 0.70) or (ci80_ub < 0)
                cond_b = False
                if len(hist) >= 3 and hist[-1][1] < 0 and hist[-2][1] < 0 and hist[-3][1] < 0:
                    cum3_loss = -(hist[-1][1] + hist[-2][1] + hist[-3][1])
                    prior_losses = [-x[1] for x in hist[-60:] if x[1] < 0]
                    if len(prior_losses) >= 5:
                        cond_b = cum3_loss > float(np.median(prior_losses))
                if cond_a or cond_b:
                    on = False
                    bench_day = d
                    bench_active_len = len(hist)
        else:
            trading_days_since = di[d] - di[bench_day]
            active_days_since = len(hist) - bench_active_len
            if trading_days_since >= c_min and active_days_since >= 3 and len(hist) >= w_up:
                tail = hist[-w_up:]
                tot_fires = sum(x[2] for x in tail)
                pnls = np.array([x[1] for x in tail], dtype=float)
                half = w_up // 2
                sd_w = float(pnls.std(ddof=1)) if len(pnls) > 1 else 0.0
                ci80_lb = float(pnls.mean() - Z80 * sd_w / math.sqrt(len(pnls)))
                if (
                    tot_fires >= 20
                    and pnls.mean() > 0
                    and ci80_lb > 0
                    and pnls[:half].sum() > 0
                    and pnls[half:].sum() > 0
                ):
                    on = True

        day_on_map[d] = on
        _, y_cur = day_events[d]
        d_pnl = float(y_cur.sum())
        day_rows.append({'sd_str': d, 'day_pnl': d_pnl, 'on': on})

    day_df = pd.DataFrame(day_rows)
    fire_on_mask = df['sd_str'].map(day_on_map).values.astype(bool)
    return day_df, fire_on_mask


def day_placebo_pct(day_pnls, day_on, n_draws=1000, seed=20261125):
    day_pnls = np.asarray(day_pnls, dtype=float)
    day_on = np.asarray(day_on, dtype=bool)
    share = float(day_on.mean()) if len(day_on) else 0.0
    if share <= 0.0 or share >= 1.0:
        return None
    delta = float((day_pnls * day_on).sum() - day_pnls.sum())
    runs = np.diff(np.flatnonzero(np.diff(np.r_[-1, day_on.astype(int), -1]) != 0))
    mrun = max(float(runs.mean()), 1.0)
    p_switch = 1.0 / mrun
    rng = np.random.default_rng(seed)
    m = len(day_pnls)
    total = float(day_pnls.sum())
    res = np.empty(n_draws, dtype=float)
    for k in range(n_draws):
        s = rng.random() < share
        seq = np.empty(m, dtype=bool)
        r_init = rng.random(m)
        r_state = rng.random(m)
        for i in range(m):
            seq[i] = s
            if r_init[i] < p_switch:
                s = r_state[i] < share
        res[k] = float((day_pnls * seq).sum()) - total
    return round(float((res < delta).mean() * 100.0), 1)


def prepare_stream_df(df, date_col, pnl_col, ts_col=None, exit_col=None,
                      sec_col=None, exit_sec_col=None, mult=1.0, comm=0.0, sess='RTH'):
    d = df.copy()
    d = d[d[pnl_col].notna() & d[date_col].notna()].copy()
    d['sd_str'] = d[date_col].astype(str).str[:10]
    d = filter_non_sealed(d, 'sd_str')
    if len(d) == 0:
        return d
    d['sd'] = pd.to_datetime(d['sd_str'], errors='coerce')
    d = d[d['sd'].notna()].copy()
    d['y'] = pd.to_numeric(d[pnl_col], errors='coerce').fillna(0.0) * mult - comm

    if ts_col and ts_col in d.columns and d[ts_col].notna().any():
        d['t'] = pd.to_datetime(d[ts_col], format='mixed', errors='coerce')
        d['t'] = d['t'].fillna(d['sd'] + pd.Timedelta(hours=12))
    elif sec_col and sec_col in d.columns and d[sec_col].notna().any():
        secs = pd.to_numeric(d[sec_col], errors='coerce').fillna(36000)
        d['t'] = d['sd'] + pd.to_timedelta(secs, unit='s')
    else:
        # Preserve intra-day file order with 1-second spacing starting 09:30
        d['_seq'] = d.groupby('sd_str').cumcount()
        d['t'] = d['sd'] + pd.Timedelta(hours=9, minutes=30) + pd.to_timedelta(d['_seq'], unit='s')

    if exit_col and exit_col in d.columns and d[exit_col].notna().any():
        d['exit_abs'] = pd.to_datetime(d[exit_col], format='mixed', errors='coerce')
        d['exit_abs'] = d['exit_abs'].fillna(d['sd'] + pd.Timedelta(hours=16))
    elif exit_sec_col and exit_sec_col in d.columns and d[exit_sec_col].notna().any():
        esecs = pd.to_numeric(d[exit_sec_col], errors='coerce').fillna(57600)
        d['exit_abs'] = d['sd'] + pd.to_timedelta(esecs, unit='s')
    else:
        # Conservative causal bound: unresolved until end of session
        d['exit_abs'] = d['sd'] + pd.Timedelta(hours=23, minutes=59)

    d['counts'] = True
    d['sess'] = sess
    d['_orig_idx'] = np.arange(len(d))
    return d.sort_values(['t', '_orig_idx'], kind='mergesort').reset_index(drop=True)


def evaluate_stream(name, register_row, source, df, outcome_desc):
    n = len(df)
    if n == 0:
        return dict(stream=name, register_row=register_row, source=source, outcome=outcome_desc,
                    n=0, window='', bucket="CAN'T TELL YET (0 events)")
    w_min = str(df['sd_str'].min())
    w_max = str(df['sd_str'].max())
    window = f"{w_min}..{w_max}"
    if n < 60:
        return dict(stream=name, register_row=register_row, source=source, outcome=outcome_desc,
                    n=n, window=window, always_on=round(float(df['y'].sum()), 1),
                    bucket=f"CAN'T TELL YET (< 60 events: n={n})")

    h1, h2, mid_date = split_midpoint_halves(df['sd_str'])
    h1_n, h2_n = int(h1.sum()), int(h2.sum())
    y = df['y'].values.astype(float)
    always_on = float(y.sum())
    per_event = float(y.mean())

    wins = SBR.windows(df)
    days = df['sd'].dt.date.values
    day_df, day_on_mask = simulate_day_switch(df, w_down=5, c_min=5, w_up=7)

    rules = {
        'Q10': (SBR.rule_q(wins, 10), 'event'),
        'Q20': (SBR.rule_q(wins, 20), 'event'),
        'HYS': (SBR.rule_hys(wins, days), 'event'),
        'DAY_HYS': (day_on_mask, 'day'),
    }

    res = dict(
        stream=name,
        register_row=register_row,
        source=source,
        outcome=outcome_desc,
        n=n,
        n_days=int(df['sd_str'].nunique()),
        window=window,
        midpoint_date=mid_date,
        h1_n=h1_n,
        h2_n=h2_n,
        always_on=round(always_on, 1),
        per_event=round(per_event, 2),
    )

    best_qual = None
    best_any = None
    for rname, (on_mask, ptype) in rules.items():
        sw = float((y * on_mask).sum())
        delta = sw - always_on
        dh1 = float((y[h1] * on_mask[h1]).sum() - y[h1].sum())
        dh2 = float((y[h2] * on_mask[h2]).sum() - y[h2].sum())
        on_share = float(on_mask.mean())
        if ptype == 'day':
            pct = day_placebo_pct(day_df['day_pnl'].values, day_df['on'].values, n_draws=1000)
        else:
            pct = SBR.placebo_pct(y, on_mask, n=1000)
        res[rname] = dict(
            switched=round(sw, 1),
            delta=round(delta, 1),
            halves=[round(dh1, 1), round(dh2, 1)],
            placebo_pct=pct,
            on_share=round(on_share, 2),
        )
        if best_any is None or delta > res[best_any]['delta']:
            best_any = rname
        qual = (
            h1_n >= 20 and h2_n >= 20
            and sw > 0 and delta > 0
            and dh1 > 0 and dh2 > 0
            and pct is not None and pct >= 90.0
        )
        if qual and (best_qual is None or delta > res[best_qual]['delta']):
            best_qual = rname

    res['best_rule'] = best_qual or best_any
    br = res[res['best_rule']]
    res['best_switched'] = br['switched']
    res['best_delta'] = br['delta']
    res['best_halves'] = br['halves']
    res['best_placebo_pct'] = br['placebo_pct']
    res['best_on_share'] = br['on_share']

    if h1_n < 20 or h2_n < 20:
        res['bucket'] = f"CAN'T TELL YET (half < 20: {h1_n}/{h2_n})"
    elif best_qual:
        res['bucket'] = f"WOULD HAVE BENEFITED ({best_qual})"
    else:
        res['bucket'] = "DID NOT MATTER"
    return res


def load_all_streams():
    streams = []
    conn = get_db_conn()

    # 1. PRIORITY: Live Sim1 VACUUM_EXP_* broker fills (2026-11-09..today)
    q_vac_live = """
      SELECT a.id, a.setup_type, a.created_at, a.resolved_at,
        MAX(CASE WHEN o.purpose='ENTRY' AND o.status='FILLED' THEN o.avg_fill_price END)::float AS entry_px,
        MAX(CASE WHEN o.purpose IN ('EXIT','STOP') AND o.status='FILLED' THEN o.avg_fill_price END)::float AS exit_px,
        MAX(CASE WHEN o.purpose IN ('EXIT','STOP') AND o.status='FILLED' THEN o.last_update_at END) AS exit_at
      FROM active_setups a
      JOIN order_placements o ON o.setup_id = a.id
      WHERE a.setup_type LIKE 'VACUUM_EXP%%' AND a.created_at >= '2026-11-09' AND a.status = 'RESOLVED'
      GROUP BY a.id, a.setup_type, a.created_at, a.resolved_at
      ORDER BY a.created_at
    """
    df_vl = pd.read_sql(q_vac_live, conn)
    df_vl = df_vl.dropna(subset=['entry_px', 'exit_px']).copy()
    df_vl['dir'] = np.where(df_vl['setup_type'].str.contains('LONG'), 1.0, -1.0)
    df_vl['broker_pnl'] = (df_vl['exit_px'] - df_vl['entry_px']) * df_vl['dir'] * 2.0 - 2.0
    df_vl['sd_dt'] = pd.to_datetime(df_vl['created_at']).dt.date.astype(str)
    df_vl['exit_ts'] = df_vl['exit_at'].fillna(df_vl['resolved_at'])
    streams.append(('VACUUM_EXP_LIVE_ALL', '20/143', 'DB order_placements+active_setups', 'broker_pnl ($)',
                    prepare_stream_df(df_vl, 'sd_dt', 'broker_pnl', ts_col='created_at', exit_col='exit_ts', sess='RTH')))
    for side_lbl, pat in [('VACUUM_EXP_LIVE_LONG', 'LONG'), ('VACUUM_EXP_LIVE_SHORT', 'SHORT')]:
        sub = df_vl[df_vl['setup_type'] == f'VACUUM_EXP_{pat}'].copy()
        streams.append((side_lbl, '20/143', 'DB order_placements+active_setups', 'broker_pnl ($)',
                        prepare_stream_df(sub, 'sd_dt', 'broker_pnl', ts_col='created_at', exit_col='exit_ts', sess='RTH')))

    # 2. PRIORITY: vacuum_live_events (both tracks: RTH, GBX)
    df_vle = pd.read_sql("SELECT trade_date, track, fired_at, outcome_at, sh_at, sh_net, net_stop25 FROM vacuum_live_events ORDER BY fired_at", conn)
    for trk in ['RTH', 'GBX']:
        sub = df_vle[df_vle['track'] == trk].copy()
        streams.append((f'vacuum_live_events_{trk}_sh', '20/28', f'DB vacuum_live_events ({trk})', 'sh_net ($)',
                        prepare_stream_df(sub, 'trade_date', 'sh_net', ts_col='fired_at', exit_col='sh_at', sess=trk)))
        streams.append((f'vacuum_live_events_{trk}_s25', '20/28', f'DB vacuum_live_events ({trk})', 'net_stop25 ($)',
                        prepare_stream_df(sub, 'trade_date', 'net_stop25', ts_col='fired_at', exit_col='outcome_at', sess=trk)))

    # 3. PRIORITY: turn_signal_events
    df_ts = pd.read_sql("SELECT trade_date, track, fired_at, outcome_at, net_stop25 FROM turn_signal_events WHERE net_stop25 IS NOT NULL ORDER BY fired_at", conn)
    streams.append(('turn_signal_events_ALL', '32', 'DB turn_signal_events (qualified)', 'net_stop25 ($)',
                    prepare_stream_df(df_ts, 'trade_date', 'net_stop25', ts_col='fired_at', exit_col='outcome_at', sess='RTH')))

    # 4. Other DB streams (amt_tell_trades, tell_shadow_trades, argon_vacuum_shadow, vacuum_roc3_events, capitulation_exit_shadow)
    df_att = pd.read_sql("SELECT trade_date, book, fired_at, exit_bar_start, net_dollars FROM amt_tell_trades WHERE (trade_date < '2025-05-17' OR trade_date > '2026-06-14') AND net_dollars IS NOT NULL ORDER BY fired_at", conn)
    for bk in ['V1', 'V3', 'V1P']:
        sub = df_att[df_att['book'] == bk].copy()
        streams.append((f'amt_tell_trades_{bk}', '1/9f', f'DB amt_tell_trades ({bk})', 'net_dollars ($)',
                        prepare_stream_df(sub, 'trade_date', 'net_dollars', ts_col='fired_at', exit_col='exit_bar_start', sess='RTH')))

    df_tst = pd.read_sql("SELECT trade_date, book, net_dollars FROM tell_shadow_trades WHERE (trade_date < '2025-05-17' OR trade_date > '2026-06-14') AND net_dollars IS NOT NULL ORDER BY trade_date, tell_trade_id", conn)
    for bk in ['A', 'C', 'E']:
        sub = df_tst[df_tst['book'] == bk].copy()
        streams.append((f'tell_shadow_{bk}', '2/10', f'DB tell_shadow_trades ({bk})', 'net_dollars ($)',
                        prepare_stream_df(sub, 'trade_date', 'net_dollars', sess='RTH')))

    df_arg = pd.read_sql("SELECT trade_date, arm, fired_at, outcome_at, fwd_30 FROM argon_vacuum_shadow WHERE arm='FFC' AND (trade_date < '2025-05-17' OR trade_date > '2026-06-14') AND fwd_30 IS NOT NULL ORDER BY fired_at", conn)
    streams.append(('argon_vacuum_shadow_FFC', '19', 'DB argon_vacuum_shadow (FFC)', 'fwd_30 ($)',
                    prepare_stream_df(df_arg, 'trade_date', 'fwd_30', ts_col='fired_at', exit_col='outcome_at', mult=2.0, comm=2.0, sess='RTH')))

    df_roc3 = pd.read_sql("SELECT trade_date, fired_at, outcome_at, net_stop25 FROM vacuum_roc3_events WHERE (trade_date < '2025-05-17' OR trade_date > '2026-06-14') AND net_stop25 IS NOT NULL ORDER BY fired_at", conn)
    streams.append(('vacuum_roc3_events_GBX', '36/37', 'DB vacuum_roc3_events (GBX)', 'net_stop25 ($)',
                    prepare_stream_df(df_roc3, 'trade_date', 'net_stop25', ts_col='fired_at', exit_col='outcome_at', sess='GLX')))

    df_cap = pd.read_sql("SELECT fired_at, resolved_at, delta_pnl FROM capitulation_exit_shadow WHERE delta_pnl IS NOT NULL AND (fired_at::date < '2025-05-17' OR fired_at::date > '2026-06-14') ORDER BY fired_at", conn)
    df_cap['sd_dt'] = pd.to_datetime(df_cap['fired_at']).dt.date.astype(str)
    streams.append(('capitulation_exit_shadow', '30/42', 'DB capitulation_exit_shadow', 'delta_pnl ($)',
                    prepare_stream_df(df_cap, 'sd_dt', 'delta_pnl', ts_col='fired_at', exit_col='resolved_at', sess='RTH')))

    conn.close()

    # 5. CSV streams from IMPROVEMENT_REGISTER rows 1-176 (non-sealed only)
    csv_specs = [
        ('tell_v1_explore', '1', 'scratch/tell_context_20261103/watcher_stop_rows.csv', 'date', 'csv_net', None, None, 'end_sec', None, 1.0, 0.0, 'RTH'),
        ('tell_stop_k4_explore', '10', 'scratch/tell_context_20261103/tell_stop_placement_rows.csv', 'date', 'k4_net', None, None, 'end_sec', None, 1.0, 0.0, 'RTH'),
        ('tell_risk_cap100_explore', '12', 'scratch/tell_context_20261103/tell_risk_cap_rows.csv', 'date', 'c100_net', None, None, 'end_sec', None, 1.0, 0.0, 'RTH'),
        ('tell_scale_trend_explore', '47/48', 'scratch/tell_scale_trend_20261110/t1.csv', 'date', 'EXP_net', None, None, 'end_sec', None, 1.0, 0.0, 'RTH'),
        ('tell_delayed_90s_explore', '133', 'scratch/fable_review_20261112/tell_delayed_events.csv', 'date', 'A_net', None, None, 'end_sec', 'A_exit_sec', 1.0, 0.0, 'RTH'),
        ('ovn_flow_explore', '5', 'scratch/fable_review_20261112/globex_flow_with_events.csv', 'date', 'net', None, None, None, None, 1.0, 0.0, 'GLX'),
        ('vac_orig_500v_explore', '20', 'scratch/vacuum_take_look_20261110/trades.csv', 'date', 'r_net', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('vac_pullback_explore', '19/20', 'scratch/fable_review_20261111/pullback_events.csv', 'date', 'pb_net', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('vac_thin_crowded_explore', '53', 'scratch/vacuum_thin_crowded_20261110/events.csv', 'date', 'r_net', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('vac_globex_m4_explore', '38', 'scratch/globex_m4_20261110/events.csv', 'date', 'net', None, None, None, None, 1.0, 0.0, 'GLX'),
        ('vac_globex_roc3_explore', '36/37', 'scratch/globex_roc3_20261110/events.csv', 'date', 'net_stop', None, None, None, None, 1.0, 0.0, 'GLX'),
        ('vac_globex_windows_explore', '40', 'scratch/globex_windows_20261110/events.csv', 'date', 'net_stop', None, None, None, None, 1.0, 0.0, 'GLX'),
        ('vac_row34_onsets_explore', '34', 'scratch/row34_20261112/row34_vac_onsets.csv', 'date', 'net', 'ts', None, None, None, 1.0, 0.0, 'RTH'),
        ('vac_j53_onsets', '143/152', 'scratch/j53_onsets_dump.csv', 'date', 'dollar', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('vac_extreme_events', '152-154', 'scratch/vacuum_extreme_events.csv', 'date', 'dollar', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('cap_reengage_explore', '42', 'scratch/capitulation_reengage_20261110/outcomes.csv', 'date', 'net_stop', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('cap_speed_explore', '44', 'scratch/capitulation_speed_20261110/events_speed.csv', 'date', 'net_stop', None, None, 'end_sec', None, 1.0, 0.0, 'RTH'),
        ('es_shared_causal_explore', '61/62', 'scratch/fable_review_20261112/es_shared_events_causal.csv', 'date', 'net', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('daylow_explore', '57', 'scratch/fable_review_20261112/daylow_explore_events.csv', 'date', 'net', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('thrust_size_fresh', '59', 'scratch/fable_review_20261112/thrust_size_fresh_events.csv', 'date', 'net', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('globex_l100_fresh', '39', 'scratch/fable_review_20261112/globex_l100_fresh_events.csv', 'date', 'net', None, None, None, None, 1.0, 0.0, 'GLX'),
        ('poc_rot_vbp_nonsealed', '116', 'reports/poc_rotation_vbp_trades.csv', 'trade_date', 'pnl', 'entry_time', 'exit_time', None, None, 1.0, 0.0, 'RTH'),
        ('globex_rot_fade_audit_nonsealed', '8', 'reports/globex_rotation_fade_audit_2026-10-12.csv', 'date', 'pnl', 'ts', None, None, None, 1.0, 0.0, 'GLX'),
        ('defended_pivot_fade_nonsealed', '8', 'reports/defended_pivot_fade_20260909.csv', 'entryDate', 'pnlPts', None, None, None, None, 2.0, 2.0, 'RTH'),
        ('adx_target_reset_nonsealed', '8', 'reports/adx_target_reset_2026-09-04.csv', 'date', 'adx_pnl', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('ema_band_reversion_nonsealed', '8', 'scratch/ema_band_reversion_trades.csv', 'date', 'pnl_dollars', 'entry_time', 'exit_time', None, None, 1.0, 0.0, 'RTH'),
        ('imbalance_breakout_explore', '15', 'scratch/watcher_marks_20261104/imbalance_events.csv', 'date', 'net3', None, None, None, None, 1.0, 0.0, 'RTH'),
        ('tick_trend_fade', '127', 'scratch/tick_trend_fade_outcomes.csv', 'fired_at_et', 'actual_pnl', 'fired_at_et', None, None, None, 1.0, 0.0, 'RTH'),
    ]

    for sname, rrow, relp, dcol, pcol, tcol, ecol, scol, escol, mult, comm, sess in csv_specs:
        fullp = resolve_path(relp)
        if not os.path.exists(fullp):
            continue
        raw = pd.read_csv(fullp)
        streams.append((sname, rrow, relp, pcol,
                        prepare_stream_df(raw, dcol, pcol, ts_col=tcol, exit_col=ecol,
                                          sec_col=scol, exit_sec_col=escol, mult=mult, comm=comm, sess=sess)))

    return streams


def main():
    streams = load_all_streams()
    results = []
    for sname, rrow, src, odesc, df in streams:
        results.append(evaluate_stream(sname, rrow, src, df, odesc))

    out_dir = os.path.join(ROOT, 'reports')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'onoff_sweep_past_ideas_2026-11-25.json')
    with open(out_path, 'w') as f:
        json.dump(results, f, indent=1)

    R = pd.DataFrame(results)
    print(f"Total streams evaluated: {len(R)}")
    print(R['bucket'].value_counts().to_string())
    print("\n--- WOULD HAVE BENEFITED ---")
    ben = R[R['bucket'].str.startswith('WOULD')]
    for r in ben.itertuples():
        print(f"  {r.stream:32s} row={r.register_row:6s} n={r.n:5d} aon={r.always_on:9.1f} best={r.best_rule:7s} sw={r.best_switched:9.1f} delta={r.best_delta:8.1f} halves={r.best_halves} pct={r.best_placebo_pct} on={r.best_on_share}")
    print("\n--- PRIORITY LIQUIDITY PULL & TURN SIGNAL ---")
    prio = R[R['stream'].str.startswith(('VACUUM_EXP_LIVE', 'vacuum_live_events', 'turn_signal_events'))]
    for r in prio.itertuples():
        print(f"  {r.stream:32s} n={r.n:5d} aon={r.always_on:8.1f} best={r.best_rule:7s} sw={r.best_switched:8.1f} delta={r.best_delta:8.1f} halves={r.best_halves} pct={r.best_placebo_pct} bucket={r.bucket}")


if __name__ == '__main__':
    main()
