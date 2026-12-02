"""Statistical Edge Model v3 gated by the Move-Size Forecast (row 239): FORWARD-ONLY scorer + read()
(docs/STAT_MODEL_V3_SIZE_GATE_FORWARD_PREREG_20261201.md section 9; BINDING). NO ORDERS, ever.

Reads forward_shadow_v3's log + per-session labels (<root>_forward_log.parquet, <root>_forward_labels.parquet)
and forward_size_t5a's forecast log (<root>_t5a_forecast.parquet). Never recomputes pct60.
Runs all 7 arms as independent 1-position-at-a-time streams (occupancy follows STRESS exit; carries across sessions):
  G  = gate pct60 >= 0.5 (fires with no forecast are not gated and do not occupy)
  U  = 7 F (asserted nightly to reproduce forward_log.fired exactly)
  U* = U fires that have a finite forecast
  C  = 200 seeded hour-matched random-keep draws
  P  = 200 seeded direction-placebo draws on G's candidates (long share matched per calendar month)
  S  = same gate with a same-ET-hour trailing-60-session reference
  B  = bracket arm on all candidates: W = 0.40 * ADR20 * clip(exp(f - m), 0.5, 2), else 0.40 * ADR20

BLINDNESS (9 E): nightly writes COUNTS, gated share by hour, and the kill flag (PARKED / NOT_PARKED) ONLY
to scratch/stat_model/v3/forward/size_gate_summary.json. Spent-history replays print flags and counts only.
read() refuses before 2028-12-01 and is unit-tested only on synthetic data (--test-read).

Usage:
  scratch/.venv/bin/python scripts/stat_model/forward_size_gate_v3.py
  scratch/.venv/bin/python scripts/stat_model/forward_size_gate_v3.py --replay 2026-09-01 2026-11-27
  scratch/.venv/bin/python scripts/stat_model/forward_size_gate_v3.py --test-read"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'next_tests'))
import train_v3 as V3  # noqa: E402
import forward_model as FM  # noqa: E402
import forward_shadow_v3 as FSV3  # noqa: E402
import forward_size_t5a as FST5  # noqa: E402
import labels_v2 as LV  # noqa: E402
import common as NC  # noqa: E402

V = V3.V
FWD = FSV3.FWD
ET = FSV3.ET
READ_DATE = pd.Timestamp('2028-12-01')
N_DRAWS = 200
SEED_C = 23901
SEED_P = 23902
KILL_POINTS = (100, 300)
KILL_R = -0.10


def _et_hour(decision_ts):
    return pd.to_datetime(decision_ts, utc=True).dt.tz_convert(ET).dt.hour.to_numpy(int)


def _is_structural(decision_ts):
    et_ts = pd.to_datetime(decision_ts, utc=True).dt.tz_convert(ET)
    hm = et_ts.dt.hour * 60 + et_ts.dt.minute
    return (((hm >= 900) & (hm < 1020)) | ((hm >= 1080) & (hm < 1110))).to_numpy(bool)


def _load_hist_t5a(root, ev, live=True):
    """Load persisted trailing-window (warm-up) T5A forecasts from forward_size_t5a (S4) for m_ref / S / C."""
    wp = os.path.join(FWD, f'{root}_t5a_warmup{"" if live else "_replay"}.parquet')
    if os.path.exists(wp):
        W = pd.read_parquet(wp)
        return pd.DataFrame({
            'trade_date': pd.to_datetime(W.trade_date).dt.strftime('%Y-%m-%d').to_numpy(),
            'decision_ts': pd.to_datetime(W.decision_ts, utc=True).to_numpy(),
            'forecast': W.forecast.to_numpy(float),
            'pct60': W.pct60.to_numpy(float) if 'pct60' in W.columns else np.nan,
        })
    pp = os.path.join(V3.OUT, f't5a_preds_{root}.parquet')
    if not os.path.exists(pp):
        return pd.DataFrame(columns=['trade_date', 'decision_ts', 'forecast', 'pct60'])
    P = pd.read_parquet(pp, columns=['eid', 'trade_date', 'pred_model'])
    ev_idx = ev.set_index('eid')
    return pd.DataFrame({
        'trade_date': pd.to_datetime(P.trade_date).dt.strftime('%Y-%m-%d').to_numpy(),
        'decision_ts': pd.to_datetime(ev_idx.loc[P.eid, 'decision_ts'], utc=True).to_numpy(),
        'forecast': P.pred_model.to_numpy(float),
        'pct60': np.nan,
    })


def _attach_ref_and_s(df, hist_fc_df):
    """Return (m_ref, pass_S) arrays aligned to `df`."""
    first_td = str(df.trade_date.min())
    hist_pre = hist_fc_df[hist_fc_df.trade_date < first_td].copy() if len(hist_fc_df) else pd.DataFrame(columns=['trade_date', 'decision_ts', 'forecast'])
    cur = df[['trade_date', 'decision_ts', 'forecast']].copy()
    cur['trade_date'] = cur.trade_date.astype(str)
    cur['decision_ts'] = pd.to_datetime(cur.decision_ts, utc=True)
    comb = pd.concat([hist_pre, cur], ignore_index=True).sort_values(['trade_date', 'decision_ts']).reset_index(drop=True)
    comb['hour_et'] = _et_hour(comb.decision_ts)

    sessions = np.array(sorted(comb.trade_date.unique()))
    sidx = np.searchsorted(sessions, comb.trade_date.to_numpy())
    lo_all = np.searchsorted(sidx, sidx - V.TRAIL_SESSIONS, side='left')

    fc_arr = comb.forecast.to_numpy(float)
    hr_arr = comb.hour_et.to_numpy(int)
    n = len(comb)
    m_ref = np.full(n, np.nan, float)
    pass_s = np.zeros(n, dtype=bool)

    for j in range(n):
        fc = fc_arr[j]
        if not np.isfinite(fc):
            continue
        lo = lo_all[j]
        w = fc_arr[lo:j]
        wf = w[np.isfinite(w)]
        if len(wf) > 0:
            m_ref[j] = float(np.median(wf))
        wh = w[(hr_arr[lo:j] == hr_arr[j]) & np.isfinite(w)]
        if len(wh) > 0:
            pass_s[j] = bool((np.sum(wh < fc) / len(wh)) >= 0.5)

    comb['m_ref'] = m_ref
    comb['pass_S'] = pass_s
    comb_idx = comb.drop_duplicates('decision_ts', keep='last').set_index('decision_ts')
    ts_df = pd.to_datetime(df.decision_ts, utc=True)
    return comb_idx.reindex(ts_df)['m_ref'].to_numpy(float), comb_idx.reindex(ts_df)['pass_S'].to_numpy(bool)


def _c_keep_probs(df, hist_c_df=None):
    """Causal trailing-60-session pass share of G among candidates of the same ET hour (0 where structurally undefined or no history)."""
    cols = ['trade_date', 'decision_ts', 'hour_et', 'is_structural', 'thr', 's', 'keep_G']
    cur = df[cols].copy()
    cur['trade_date'] = cur.trade_date.astype(str)
    cur['decision_ts'] = pd.to_datetime(cur.decision_ts, utc=True)
    cur['_is_cur'] = True

    first_td = str(cur.trade_date.min())
    if hist_c_df is not None and len(hist_c_df):
        hist_pre = hist_c_df[hist_c_df.trade_date.astype(str) < first_td][cols].copy()
        hist_pre['trade_date'] = hist_pre.trade_date.astype(str)
        hist_pre['decision_ts'] = pd.to_datetime(hist_pre.decision_ts, utc=True)
        hist_pre['_is_cur'] = False
        comb = pd.concat([hist_pre, cur], ignore_index=True).sort_values(['trade_date', 'decision_ts']).reset_index(drop=True)
    else:
        comb = cur.reset_index(drop=True)

    sessions = np.array(sorted(comb.trade_date.unique()))
    sidx = np.searchsorted(sessions, comb.trade_date.to_numpy())

    is_cand = np.isfinite(comb.thr.to_numpy(float)) & (np.abs(comb.s.to_numpy(float)) >= comb.thr.to_numpy(float))
    is_g = comb.keep_G.to_numpy(bool)
    hr = comb.hour_et.to_numpy(int)
    is_struct = comb.is_structural.to_numpy(bool)
    is_cur = comb._is_cur.to_numpy(bool)

    # Precompute per (session_idx, hour) counts of candidates and gated candidates
    n_sess = len(sessions)
    cand_sh = np.zeros((n_sess, 24), dtype=float)
    gate_sh = np.zeros((n_sess, 24), dtype=float)
    for i in range(len(comb)):
        if is_cand[i]:
            cand_sh[sidx[i], hr[i]] += 1.0
            if is_g[i]:
                gate_sh[sidx[i], hr[i]] += 1.0

    # Prefix sums over sessions
    cand_cs = np.vstack([np.zeros((1, 24)), np.cumsum(cand_sh, axis=0)])
    gate_cs = np.vstack([np.zeros((1, 24)), np.cumsum(gate_sh, axis=0)])

    probs_comb = np.zeros(len(comb), dtype=float)
    no_keep_cnt = 0
    no_keep_hrs = set()
    for i in range(len(comb)):
        if not is_cur[i] or is_struct[i] or not is_cand[i]:
            continue
        si = sidx[i]
        s_lo = max(0, si - V.TRAIL_SESSIONS)
        c_cnt = cand_cs[si, hr[i]] - cand_cs[s_lo, hr[i]]
        g_cnt = gate_cs[si, hr[i]] - gate_cs[s_lo, hr[i]]
        if c_cnt > 0:
            probs_comb[i] = g_cnt / c_cnt
        else:
            # S4: no typed 0.5 fallback (hr-003); record "no keep share" and keep nothing
            probs_comb[i] = 0.0
            no_keep_cnt += 1
            no_keep_hrs.add(f'{int(hr[i]):02d}')

    comb['_prob'] = probs_comb
    cur_probs = comb.loc[comb._is_cur].set_index('decision_ts')['_prob'].reindex(pd.to_datetime(df.decision_ts, utc=True)).to_numpy(float)
    return cur_probs, {'candidates': int(no_keep_cnt), 'hours': sorted(no_keep_hrs)}


def _build_bracket_labels(root, df, ev, m_ref, b_lab_path, live):
    """Build or load per-event bracket labels (arm B) via labels_v2.label_session with w_col."""
    fc = df.forecast.to_numpy(float)
    ok = np.isfinite(fc) & np.isfinite(m_ref)
    w_ev = np.where(ok, V.W * np.clip(np.exp(np.where(ok, fc - m_ref, 0.0)), 0.5, 2.0), V.W)
    df_w = df[['trade_date', 'eid', 'decision_ts', 'window']].copy()
    df_w['w_bracket'] = w_ev

    existing = pd.read_parquet(b_lab_path) if os.path.exists(b_lab_path) else pd.DataFrame()
    done = set(existing.trade_date.astype(str)) if len(existing) else set()
    todo_tds = sorted(set(df_w.trade_date.astype(str)) - done)

    if todo_tds:
        ev_td = ev.copy()
        ev_td['decision_ts'] = pd.to_datetime(ev_td.decision_ts, utc=True)
        df_w['decision_ts'] = pd.to_datetime(df_w.decision_ts, utc=True)
        ev_sub = ev_td[ev_td.trade_date.dt.strftime('%Y-%m-%d').isin(todo_tds)].merge(
            df_w[['decision_ts', 'w_bracket']], on='decision_ts', how='inner',
        )
        adr_map = ev.set_index('eid').adr20
        meta_cache = {}
        new_parts = []
        for ds, evd in ev_sub.groupby(ev_sub.trade_date.dt.strftime('%Y-%m-%d')):
            _, lab = LV.label_session((ds, evd, {'w': V.W, 'h': 120, 'session': 'ALL', 'sym': root, 'w_col': 'w_bracket'}))
            if not lab:
                continue
            ldf = pd.DataFrame(lab, columns=FSV3.LAB_COLS)
            wname = FM.window_for(pd.Timestamp(ds))[0]
            if wname not in meta_cache:
                _, meta_cache[wname] = FSV3.load_model(root, wname)
            ldf = V3.net_R(ldf.assign(adr20=adr_map.reindex(ldf.eid).to_numpy()), root, meta_cache[wname]['adr_cost'])
            ldf = ldf.merge(evd[['eid', 'decision_ts']], on='eid', how='left')
            ldf['trade_date'] = ds
            new_parts.append(ldf)
        if new_parts:
            nl = pd.concat(new_parts, ignore_index=True)
            if len(existing):
                existing = existing[~existing.trade_date.astype(str).isin(set(todo_tds))]
            existing = pd.concat([existing, nl], ignore_index=True) if len(existing) else nl
            assert not os.path.islink(b_lab_path), f'refusing to write through symlink: {b_lab_path}'
            V.LB.store.atomic_write(b_lab_path, lambda t: existing.to_parquet(t, index=False))
    return existing


def _stream_outcomes(fired_mask, df, lab_map, side_arr=None):
    """Extract REALISTIC and STRESS net R arrays for fired events."""
    idx = np.flatnonzero(fired_mask)
    if not len(idx):
        return pd.DataFrame(columns=['trade_date', 'decision_ts', 'eid', 'side', 'R_REALISTIC', 'R_STRESS', 'R_gross_REALISTIC', 'cost_pts_REALISTIC'])
    dec_us = df.dec_us.to_numpy(np.int64)[idx]
    sides = side_arr[idx] if side_arr is not None else df.side.to_numpy(int)[idx]
    rows = []
    for k, d_us, sd in zip(idx, dec_us, sides):
        r_real = lab_map.get(('REALISTIC', int(d_us), int(sd)), (np.nan, np.nan, np.nan))
        r_strs = lab_map.get(('STRESS', int(d_us), int(sd)), (np.nan, np.nan, np.nan))
        rows.append((df.trade_date.iloc[k], df.decision_ts.iloc[k], int(df.eid.iloc[k]), int(sd),
                     r_real[0], r_strs[0], r_real[1], r_real[2]))
    return pd.DataFrame(rows, columns=['trade_date', 'decision_ts', 'eid', 'side', 'R_REALISTIC', 'R_STRESS', 'R_gross_REALISTIC', 'cost_pts_REALISTIC'])


def score_root(root, live=True, start=None, end=None):
    tag = 'forward' if live else 'replay'
    log_p = os.path.join(FWD, f'{root}_{tag}_log.parquet')
    lab_p = os.path.join(FWD, f'{root}_{tag}_labels.parquet')
    t5a_p = os.path.join(FWD, f'{root}_t5a_forecast{"" if live else "_replay"}.parquet')
    b_lab_p = os.path.join(FWD, f'{root}_bracket_{tag}_labels.parquet')

    missing = [os.path.basename(p) for p in (log_p, lab_p, t5a_p) if not os.path.exists(p)]
    if missing:
        return {
            'root': root,
            'generated_at': pd.Timestamp.now(tz=ET).isoformat(timespec='seconds'),
            'missing': missing,
            'status': 'MISSING_INPUTS',
        }

    if not live:
        V3.log_look(root, f'forward_size_gate_v3 replay {start}..{end} (counts and parity on spent history)', 0, script='scripts/stat_model/forward_size_gate_v3.py')
        if os.path.exists(b_lab_p):
            assert not os.path.islink(b_lab_p), f'refusing to remove symlink: {b_lab_p}'
            os.remove(b_lab_p)

    log = pd.read_parquet(log_p)
    lab = pd.read_parquet(lab_p)
    t5a = pd.read_parquet(t5a_p)
    if start and end:
        log = log[(log.trade_date.astype(str) >= start) & (log.trade_date.astype(str) <= end)].copy()
        lab = lab[(lab.trade_date.astype(str) >= start) & (lab.trade_date.astype(str) <= end)].copy()
        t5a = t5a[(t5a.trade_date.astype(str) >= start) & (t5a.trade_date.astype(str) <= end)].copy()

    log = log.sort_values(['trade_date', 'decision_ts']).reset_index(drop=True)
    log['decision_ts'] = pd.to_datetime(log.decision_ts, utc=True)
    t5a['decision_ts'] = pd.to_datetime(t5a.decision_ts, utc=True)
    lab['decision_ts'] = pd.to_datetime(lab.decision_ts, utc=True)

    # Check data-missing-forecast sessions (9 B): drop from ALL arms and count
    sessions_7f = sorted(log.trade_date.astype(str).unique())
    t5a_sessions = set(t5a.trade_date.astype(str).unique())
    dropped_sessions = []
    t5a_by_td = t5a.groupby(t5a.trade_date.astype(str))
    for td in sessions_7f:
        if td not in t5a_sessions:
            dropped_sessions.append(td)
            continue
        g = t5a_by_td.get_group(td)
        # Drop if all eligible (non-structural) events lack a forecast
        is_st = _is_structural(g.decision_ts)
        if (~is_st).any() and not np.isfinite(g.loc[~is_st, 'forecast'].to_numpy(float)).any():
            dropped_sessions.append(td)

    if dropped_sessions:
        drop_set = set(dropped_sessions)
        log = log[~log.trade_date.astype(str).isin(drop_set)].reset_index(drop=True)
        lab = lab[~lab.trade_date.astype(str).isin(drop_set)].reset_index(drop=True)
        t5a = t5a[~t5a.trade_date.astype(str).isin(drop_set)].reset_index(drop=True)

    # Merge forecast and pct60 (READ ONLY — never recomputed!)
    df = log.merge(
        t5a[['decision_ts', 'forecast', 'pct60', 't5a_window'] + (['forecast_reason'] if 'forecast_reason' in t5a.columns else [])],
        on='decision_ts', how='left',
    )
    df['dec_us'] = pd.DatetimeIndex(df.decision_ts).as_unit('us').asi8
    df['hour_et'] = _et_hour(df.decision_ts)
    df['is_structural'] = _is_structural(df.decision_ts)
    df['has_fc'] = np.isfinite(df.forecast.to_numpy(float)) & np.isfinite(df.pct60.to_numpy(float))
    df['keep_G'] = df.has_fc & (df.pct60.to_numpy(float) >= 0.5)

    # Build stress exit map and full label map
    S_lab = lab[lab.band == 'STRESS']
    stress_exits = {(int(pd.Timestamp(ts).value // 1000), int(sd)): int(ex)
                    for ts, sd, ex in zip(S_lab.decision_ts, S_lab.side, S_lab.t_exit_us)}
    cp_col = lab['cost_pts'] if 'cost_pts' in lab.columns else pd.Series(np.nan, index=lab.index)
    lab_map = {(str(b), int(pd.Timestamp(ts).value // 1000), int(sd)): (float(r), float(rg), float(cp))
               for b, ts, sd, r, rg, cp in zip(lab.band, lab.decision_ts, lab.side, lab.R, lab.R_gross, cp_col)}

    dec_arr = df.dec_us.to_numpy(np.int64)
    s_arr = df.s.to_numpy(float)
    thr_arr = df.thr.to_numpy(float)

    # Nightly assert: mask = all reproduces 7 F's fired set exactly (9 B)
    fired_U, _, _ = FSV3.run_stream(dec_arr, s_arr, thr_arr, np.ones(len(df), dtype=bool), stress_exits)
    assert np.array_equal(fired_U, df.fired.to_numpy(bool)), f'{root}: stream(mask=all) != 7F fired set'
    fired_U_star = fired_U & df.has_fc.to_numpy(bool)

    # Arm G
    fired_G, _, _ = FSV3.run_stream(dec_arr, s_arr, thr_arr, df.keep_G.to_numpy(bool), stress_exits)

    # Arm S + m_ref for B
    ev = pd.read_parquet(os.path.join(V.SM, f'events_{root}.parquet'))
    ev['eid'] = np.arange(len(ev), dtype=np.int64)
    hist_fc_df = _load_hist_t5a(root, ev, live=live)
    m_ref, pass_S = _attach_ref_and_s(df, hist_fc_df)
    keep_S = df.has_fc.to_numpy(bool) & pass_S
    fired_S, _, _ = FSV3.run_stream(dec_arr, s_arr, thr_arr, keep_S, stress_exits)

    # Arm B (bracket)
    b_lab = _build_bracket_labels(root, df, ev, m_ref, b_lab_p, live=live)
    b_stress = b_lab[b_lab.band == 'STRESS'] if len(b_lab) else pd.DataFrame()
    b_stress_exits = {(int(pd.Timestamp(ts).value // 1000), int(sd)): int(ex)
                      for ts, sd, ex in zip(b_stress.decision_ts, b_stress.side, b_stress.t_exit_us)} if len(b_stress) else {}
    fired_B, _, _ = FSV3.run_stream(dec_arr, s_arr, thr_arr, np.ones(len(df), dtype=bool), b_stress_exits)

    # Arm C: 200 seeded hour-matched random-keep draws (S4: warm-up history, no 0.5 fallback)
    v3_p = os.path.join(V3.OUT, f'v3_preds_{root}_{"describe" if root == "NQ" else "skill"}_full.parquet')
    if len(hist_fc_df) and os.path.exists(v3_p):
        v3_ref = pd.read_parquet(v3_p, columns=['decision_ts', 's', 'thr'])
        v3_ref['decision_ts'] = pd.to_datetime(v3_ref.decision_ts, utc=True)
        hist_c_df = hist_fc_df.copy()
        hist_c_df['decision_ts'] = pd.to_datetime(hist_c_df.decision_ts, utc=True)
        hist_c_df = hist_c_df.merge(v3_ref.drop_duplicates('decision_ts', keep='last'), on='decision_ts', how='left')
        hist_c_df['hour_et'] = _et_hour(hist_c_df.decision_ts)
        hist_c_df['is_structural'] = _is_structural(hist_c_df.decision_ts)
        has_fc_h = np.isfinite(hist_c_df.forecast.to_numpy(float)) & np.isfinite(hist_c_df.pct60.to_numpy(float))
        hist_c_df['keep_G'] = has_fc_h & (hist_c_df.pct60.to_numpy(float) >= 0.5)
    else:
        hist_c_df = None
    c_probs, c_no_keep = _c_keep_probs(df, hist_c_df)
    rng_c = np.random.default_rng(SEED_C)
    c_counts = []
    for _ in range(N_DRAWS):
        km = rng_c.random(len(df)) < c_probs
        f_c, _, _ = FSV3.run_stream(dec_arr, s_arr, thr_arr, km, stress_exits)
        c_counts.append(int(f_c.sum()))

    # Arm P: 200 seeded direction-placebo draws on G's candidates, long share matched per calendar month
    g_ym = pd.to_datetime(df.trade_date).dt.to_period('M').astype(str).to_numpy()
    g_realised = df.loc[fired_G, ['trade_date', 'side']].copy()
    g_realised['ym'] = pd.to_datetime(g_realised.trade_date).dt.to_period('M').astype(str)
    long_share_ym = g_realised.groupby('ym').side.apply(lambda x: float((x == 1).mean())).to_dict()
    fallback_long = float((df.loc[df.keep_G, 'side'] == 1).mean()) if df.keep_G.any() else 0.5
    p_long_arr = np.array([long_share_ym.get(ym, fallback_long) for ym in g_ym], dtype=float)
    rng_p = np.random.default_rng(SEED_P)
    p_counts = []
    for _ in range(N_DRAWS):
        rand_sd = np.where(rng_p.random(len(df)) < p_long_arr, 1, -1)
        f_p, _, _ = FSV3.run_stream(dec_arr, s_arr, thr_arr, df.keep_G.to_numpy(bool), stress_exits, side_override=rand_sd)
        p_counts.append(int(f_p.sum()))

    # Kill check (9 F): NQ only, checked once at 100th and once at 300th gated fire; stored as PARKED / OK / NOT_CHECKED only
    out_G = _stream_outcomes(fired_G, df, lab_map)
    kill_info = {'at_100': 'NOT_CHECKED', 'at_300': 'NOT_CHECKED', 'status': 'NOT_PARKED'}
    if root == 'NQ':
        r_g = out_G.R_REALISTIC.dropna().to_numpy(float)
        for kp in KILL_POINTS:
            if len(r_g) >= kp:
                V3.log_look(root, f'forward_size_gate_v3 kill check at {kp} gated fires ({"live" if live else "replay"})', 0, script='scripts/stat_model/forward_size_gate_v3.py')
                parked = bool(np.mean(r_g[:kp]) < KILL_R)
                kill_info[f'at_{kp}'] = 'PARKED' if parked else 'OK'
                if parked:
                    kill_info['status'] = 'PARKED'

    # Gated share by hour (among candidates with finite thr and |s| >= thr)
    cand_mask = np.isfinite(thr_arr) & (np.abs(s_arr) >= thr_arr)
    by_hour = {}
    for hr in range(24):
        m_h = cand_mask & (df.hour_et.to_numpy(int) == hr)
        nc_h = int(m_h.sum())
        ng_h = int((m_h & df.keep_G.to_numpy(bool)).sum())
        if nc_h > 0:
            by_hour[f'{hr:02d}'] = {'candidates': nc_h, 'gated': ng_h, 'share': round(ng_h / nc_h, 4)}

    hr_g = df.loc[fired_G, 'hour_et'].to_numpy(int)
    hr_u = df.loc[fired_U, 'hour_et'].to_numpy(int)
    day_share_G = round(float(((hr_g >= 8) & (hr_g < 15)).mean()), 4) if len(hr_g) else None
    day_share_U = round(float(((hr_u >= 8) & (hr_u < 15)).mean()), 4) if len(hr_u) else None

    # Counts-only summary (9 E Blindness)
    return {
        'root': root,
        'generated_at': pd.Timestamp.now(tz=ET).isoformat(timespec='seconds'),
        'sessions_7f': len(sessions_7f),
        'sessions_scored': int(df.trade_date.nunique()),
        'dropped_data_missing_sessions': len(dropped_sessions),
        'events': int(len(df)),
        'candidates': int(cand_mask.sum()),
        'candidates_with_forecast': int((cand_mask & df.has_fc.to_numpy(bool)).sum()),
        'candidates_gated': int((cand_mask & df.keep_G.to_numpy(bool)).sum()),
        'fires': {
            'G': int(fired_G.sum()),
            'U': int(fired_U.sum()),
            'U_star': int(fired_U_star.sum()),
            'S': int(fired_S.sum()),
            'B': int(fired_B.sum()),
            'C_mean': round(float(np.mean(c_counts)), 1),
            'P_mean': round(float(np.mean(p_counts)), 1),
        },
        'c_no_keep_share': c_no_keep,
        'day_session_share_08_14': {'G': day_share_G, 'U': day_share_U},
        'gated_share_by_hour': by_hour,
        'kill': kill_info,
    }


def evaluate_read(g_df, u_star_df, c_draw_means, v3_nq_p, extra_u_df=None):
    """Pure evaluation implementing Section 9 C & E (used by read() at >= 2028-12-01 and unit-tested on synthetic data)."""
    # (i) common.mean_ci on G per fire (block 5, n 5000, seed 1201)
    ci_i = NC.mean_ci(g_df['R_REALISTIC'].to_numpy(float), g_df['trade_date'].to_numpy(), block=5, n=5000, seed=1201)
    usd_r = NC.mnq_usd_per_R(0.40)
    ci_i['mean_R_dollars'] = float(ci_i['mean'] * usd_r) if np.isfinite(ci_i['mean']) else np.nan
    ci_i['lo90_R_dollars'] = float(ci_i['lo90'] * usd_r) if np.isfinite(ci_i.get('lo90', np.nan)) else np.nan
    if 'R_gross_REALISTIC' in g_df.columns and 'cost_pts_REALISTIC' in g_df.columns and 'adr20' in g_df.columns:
        gross_pts = g_df['R_gross_REALISTIC'].to_numpy(float) * (0.40 * g_df['adr20'].to_numpy(float))
        ci_i['real_mnq_usd_mean'] = float(np.mean((gross_pts - g_df['cost_pts_REALISTIC'].to_numpy(float)) * 2.0))

    # (ii) common.diff_ci(G, U*)
    diff_ii = NC.diff_ci(
        (g_df['R_REALISTIC'].to_numpy(float), g_df['trade_date'].to_numpy(), None),
        (u_star_df['R_REALISTIC'].to_numpy(float), u_star_df['trade_date'].to_numpy(), None),
        block=5, n=5000, seed=1201,
    )

    # Holm m = 2 with 7 F's NQ primary p
    holm_res = NC.holm({'size_gate_G': ci_i['p'], 'v3_NQ_primary': v3_nq_p}, alpha=0.10)
    passed = bool(holm_res['size_gate_G'][2] and np.isfinite(diff_ii['diff']) and diff_ii['diff'] > 0)

    # C attribution: SIZE vs SESSION
    c_arr = np.asarray(c_draw_means, float)
    c_med = float(np.nanmedian(c_arr))
    g_mean = float(ci_i['mean'])
    attribution = 'SIZE' if g_mean > c_med else 'SESSION'
    p_rand = float((1 + np.sum(c_arr >= g_mean)) / (len(c_arr) + 1))
    size_attributable = bool(p_rand < 0.10)

    # STRESS check (9 E)
    stress_mean = float(g_df['R_STRESS'].mean()) if 'R_STRESS' in g_df.columns and len(g_df) else np.nan
    fill_sensitive = bool(passed and np.isfinite(stress_mean) and stress_mean <= 0)

    # 9 E items on U's own fires if provided
    u_pass_minus_fail = None
    u_pct60_slope = None
    if extra_u_df is not None and len(extra_u_df) and 'pct60' in extra_u_df.columns:
        up = extra_u_df[extra_u_df.pct60 >= 0.5]
        uf = extra_u_df[extra_u_df.pct60 < 0.5]
        if len(up) and len(uf):
            u_pass_minus_fail = NC.diff_ci(
                (up['R_REALISTIC'].to_numpy(float), up['trade_date'].to_numpy(), None),
                (uf['R_REALISTIC'].to_numpy(float), uf['trade_date'].to_numpy(), None),
                block=5, n=5000, seed=1201,
            )
        ok_s = np.isfinite(extra_u_df.pct60) & np.isfinite(extra_u_df.R_REALISTIC)
        if ok_s.sum() >= 3:
            u_pct60_slope = float(np.polyfit(extra_u_df.loc[ok_s, 'pct60'].to_numpy(float),
                                             extra_u_df.loc[ok_s, 'R_REALISTIC'].to_numpy(float), 1)[0])

    return {
        'criterion_i': ci_i,
        'criterion_ii': diff_ii,
        'holm_m2': {k: {'p': v[0], 'p_adj': v[1], 'reject': v[2]} for k, v in holm_res.items()},
        'PASS': passed,
        'attribution': attribution,
        'c_median': c_med,
        'p_rand': p_rand,
        'size_attributable': size_attributable,
        'stress_mean_R': stress_mean,
        'fill_sensitive': fill_sensitive,
        'u_pass_minus_fail': u_pass_minus_fail,
        'u_pct60_slope': u_pct60_slope,
    }


def read():
    """Pre-registered 2-year read (Section 9 C). Refuses before 2028-12-01."""
    now_et = pd.Timestamp.now(tz=ET).tz_localize(None).normalize()
    if now_et < READ_DATE:
        raise RuntimeError(f'read() refuses before {READ_DATE.date()} (today is {now_et.date()}); forward outcomes stay blind')
    raise NotImplementedError('Forward read() will run on 2028-12-01+')


def test_read_synthetic():
    """Unit test for read() / evaluate_read() on synthetic data only (never touches real forward outcomes)."""
    # 1. Verify read() refuses before 2028-12-01
    try:
        read()
        raise AssertionError('read() should have refused before 2028-12-01')
    except RuntimeError:
        pass

    rng = np.random.default_rng(1201)
    dates = pd.bdate_range('2027-01-04', periods=250).strftime('%Y-%m-%d').to_numpy()
    g_dates = rng.choice(dates, size=300, replace=True)
    u_dates = rng.choice(dates, size=600, replace=True)
    g_df = pd.DataFrame({
        'trade_date': g_dates,
        'R_REALISTIC': rng.normal(0.08, 0.55, size=300),
        'R_STRESS': rng.normal(0.03, 0.55, size=300),
    })
    u_star_df = pd.DataFrame({
        'trade_date': u_dates,
        'R_REALISTIC': rng.normal(0.01, 0.55, size=600),
        'pct60': rng.uniform(0, 1, size=600),
    })
    c_draws = rng.normal(0.01, 0.02, size=200)
    res = evaluate_read(g_df, u_star_df, c_draws, v3_nq_p=0.04, extra_u_df=u_star_df)
    assert res['PASS'] is True, f'Expected synthetic PASS, got {res}'
    assert res['attribution'] == 'SIZE', f'Expected SIZE attribution, got {res}'
    assert res['size_attributable'] is True
    assert res['fill_sensitive'] is False
    print(json.dumps({'test_read_synthetic': 'OK', 'PASS': res['PASS'], 'p_i': res['criterion_i']['p'],
                      'diff_ii': res['criterion_ii']['diff'], 'attribution': res['attribution'], 'p_rand': res['p_rand']}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--replay', nargs=2, metavar=('FROM', 'TO'))
    ap.add_argument('--test-read', action='store_true')
    a = ap.parse_args()

    if a.test_read:
        test_read_synthetic()
        return

    if a.replay:
        out = {
            'mode': 'replay',
            'window': [a.replay[0], a.replay[1]],
            'roots': {r: score_root(r, live=False, start=a.replay[0], end=a.replay[1]) for r in ('NQ', 'ES')},
        }
        print(json.dumps(out, indent=1))
        return

    summary = {
        'generated_at': pd.Timestamp.now(tz=ET).isoformat(timespec='seconds'),
        'forward_start': str(FSV3.FORWARD_START.date()),
        'prereg': 'docs/STAT_MODEL_V3_SIZE_GATE_FORWARD_PREREG_20261201.md',
        'register_row': 239,
        'blindness': 'COUNTS_AND_FLAGS_ONLY',
        'roots': {r: score_root(r, live=True) for r in ('NQ', 'ES')},
    }
    sum_p = os.path.join(FWD, 'size_gate_summary.json')
    assert not os.path.islink(sum_p), f'refusing to write through symlink: {sum_p}'
    with open(sum_p + '.tmp', 'w') as fh:
        json.dump(summary, fh, indent=1)
    os.replace(sum_p + '.tmp', sum_p)
    print(json.dumps({
        'roots': {
            r: ({'missing': v['missing']} if 'missing' in v else {'fires': v['fires'], 'kill': v['kill']})
            for r, v in summary['roots'].items()
        }
    }))


if __name__ == '__main__':
    main()
