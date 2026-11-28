"""Forward SHADOW journal for the come-and-go switch (Engine B, day level) and the level lock (Engine A). NO orders, NO live change.
Runs nightly after simulate_fires.py (scripts/msm/nightly.sh). Plan: docs/FLUID_EDGE_PLAN_20261125.md; design: scratch/hydrogen_queue_reports/J81.md;
rules reused from scripts/fire_sim/switch_day_replay.py (J82) and intraday_brakes.py (J79), hr-022.
FROZEN choices (Claude 2026-11-24, before any forward outcome): ONE day-switch arm W_down=5, C_min=5, W_up=7 (middle of J82's grid; no best-of-6 picking);
level lock = L2 (2 resolved losses per level per session); a seeded RANDOM-SKIP arm per session with the same count as the lock blocks (placebo).
Writes (append-only, idempotent by key):
  scratch/onoff_journal/decisions.jsonl     one row per (unit, next session date): state ON / BENCHED + the inputs (last 7 day P&Ls on fire_sim LIVE)
  scratch/onoff_journal/level_lock_tags.jsonl one row per clean fire of the latest completed session: would_lock (L2), random_skip (placebo)
Scoring happens later (forward read at >= 30 sessions); this file never prints P&L summaries."""
import os, sys, json, datetime as dt, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import switch_day_replay as SD
import first_two_tell as FT
OUT = os.path.join(ROOT, 'scratch', 'onoff_journal'); os.makedirs(OUT, exist_ok=True)
# Half-day policy (2026-11-27): skip only dates with NO Globex session; one source of truth = server/services/marketCalendar.js
# (sim1SwitchGate.isTradingSessionDate reads the same list). The old hardcoded set skipped CME holiday halt sessions and
# disagreed with the live calendar (e.g. it lacked 2026-09-07 / 2026-07-03).
def _load_full_closed():
    import subprocess
    cal = 'file://' + os.path.join(ROOT, 'server', 'services', 'marketCalendar.js')
    js = f"import({json.dumps(cal)}).then(m => console.log(JSON.stringify(m.fullClosedDates())))"
    out = subprocess.run(['node', '-e', js], capture_output=True, text=True, timeout=60, check=True).stdout
    return set(json.loads(out))
HOLIDAYS = _load_full_closed()
W_DOWN, C_MIN, W_UP = 5, 5, 7
K_SCALE, CAP_AT_S1 = SD.S2_K_SCALE, SD.S2_CAP_AT_S1

def next_trading_day(after):
    d = pd.Timestamp(after) + pd.Timedelta(days=1)
    while d.weekday() >= 5 or str(d.date()) in HOLIDAYS: d += pd.Timedelta(days=1)
    return str(d.date())

def load_keys(path, keyf):
    if not os.path.exists(path): return set()
    return {keyf(json.loads(l)) for l in open(path) if l.strip()}

def compute_switch_thresholds(e2, target, trail_sessions=FT.TRAILING_SESSIONS, min_prior_losses=FT.MIN_PRIOR_LOSSES):
    """Export per-dist_pool trailing-60 RUN_OVER cutoffs and all-prior P90 big-loss $ thresholds for session `target`."""
    hist_df = e2[e2['eff_session_date'].astype(str) < str(target)].copy()
    all_sess = sorted(hist_df['eff_session_date'].astype(str).unique().tolist())
    trail_set = set(all_sess[-trail_sessions:])
    pools = {}
    for pool, g in hist_df.groupby('dist_pool'):
        g_loss = g[g['base_class'] == 'LOSS']
        g_trail = g_loss[g_loss['eff_session_date'].astype(str).isin(trail_set)]
        loss_mfes = pd.to_numeric(g_trail['mfe_R'], errors='coerce').dropna().values.astype(float)
        stop_dts = pd.to_numeric(
            g_trail.loc[g_trail['outcome_LIVE'].astype(str) == 'STOP_HIT', 'dt_sec'],
            errors='coerce',
        ).dropna().values.astype(float)
        ro_p50_mfe_r = round(float(np.percentile(loss_mfes, 50)), 6) if len(loss_mfes) >= min_prior_losses else None
        ro_p33_dt_sec = round(float(np.percentile(stop_dts, 33)), 3) if (len(loss_mfes) >= min_prior_losses and len(stop_dts) >= 1) else None
        prior_losses = g[g['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])]['y'].astype(float).values
        big_loss_usd = round(float(np.quantile(-prior_losses, 0.90)), 4) if len(prior_losses) >= min_prior_losses else None
        pools[str(pool)] = {
            'ro_p50_mfe_r': ro_p50_mfe_r,
            'ro_p33_dt_sec': ro_p33_dt_sec,
            'n_losses_trail': int(len(loss_mfes)),
            'n_stops_trail': int(len(stop_dts)),
            'big_loss_usd': big_loss_usd,
            'n_losses_all_prior': int(len(prior_losses)),
        }
    return {
        'generatedAt': dt.datetime.now().isoformat(timespec='seconds'),
        'targetSession': str(target),
        'trailSessions': int(trail_sessions),
        'minPriorLosses': int(min_prior_losses),
        'rule': 'RO_2D (mfe_R < ro_p50_mfe_r and dt_sec <= ro_p33_dt_sec) OR big_loss (-pnl > big_loss_usd); min 15 prior losses',
        'pools': pools,
    }


def export_switch_thresholds(e2, target, out_path=None):
    out_path = out_path or os.path.join(OUT, 'sim1_switch_thresholds.json')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    payload = compute_switch_thresholds(e2, target)
    tmp = f'{out_path}.tmp'
    with open(tmp, 'w') as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, out_path)
    return out_path, payload


def main():
    today = dt.date.today().isoformat()
    SD.WINDOW_END = today
    d = SD.prepare_fires()
    if len(d) == 0: print('no fires'); return
    last_sd = str(d['eff_session_date'].astype(str).max())
    target = next_trading_day(max(last_sd, today) if dt.datetime.now().hour >= 16 else last_sd)
    all_days = sorted(d['eff_session_date'].astype(str).unique()) + [target]
    dec_path = os.path.join(OUT, 'decisions.jsonl'); have = load_keys(dec_path, lambda r: (r['unit'], r['session_date']))
    n_dec = 0
    with open(dec_path, 'a') as fh:
        for unit, g in d.groupby('unit'):
            recent = g[g['eff_session_date'].astype(str) >= str((pd.Timestamp(target) - pd.Timedelta(days=45)).date())]
            if len(recent) == 0 or (unit, target) in have: continue
            dummy = g.iloc[[-1]].copy(); dummy['eff_session_date'] = target; dummy['y'] = 0.0
            dummy['exit_abs'] = pd.Timestamp('2100-01-01'); dummy['id'] = -1
            gg = pd.concat([g, dummy], ignore_index=True)
            day_df, _ = SD.simulate_day_switch(
                gg, w_down=W_DOWN, c_min=C_MIN, w_up=W_UP, all_trading_days=all_days,
                rate_scaled=True, k_scale=K_SCALE, cap_at_s1=CAP_AT_S1,
            )
            st = day_df[day_df['eff_session_date'] == target]
            if len(st) == 0: continue
            hist = day_df[day_df['eff_session_date'] < target].tail(7)
            rec = {'session_date': target, 'unit': unit, 'state': 'ON' if bool(st['on'].iloc[0]) else 'BENCHED',
                   'rule': f'day_hys_scaled W{W_DOWN} C{C_MIN} U{W_UP} k{K_SCALE}',
                   'inputs_last7_day_pnl': [round(float(x), 2) for x in hist['day_pnl']], 'inputs_last7_dates': list(hist['eff_session_date']),
                   'decided_at': dt.datetime.now().isoformat(timespec='seconds'), 'source': 'fire_sim LIVE band (shadow; no orders)'}
            fh.write(json.dumps(rec) + '\n'); n_dec += 1
    # level-lock + random-skip tags for the latest completed session
    tag_path = os.path.join(OUT, 'level_lock_tags.jsonl'); have_t = load_keys(tag_path, lambda r: r['id'])
    x = d[d['eff_session_date'].astype(str) == last_sd].copy(); n_tag = 0
    if len(x):
        rng = np.random.default_rng(int(last_sd.replace('-', '')))
        with open(tag_path, 'a') as fh:
            for unit, g in x.groupby('unit'):
                blocked, _ = SD.apply_l2_on_unit(g.reset_index(drop=True))
                k = int(blocked.sum()); rnd = np.zeros(len(g), bool)
                if k: rnd[rng.choice(len(g), k, replace=False)] = True
                for (fid, st, b, r) in zip(g['id'], g['setup_type'], blocked, rnd):
                    if int(fid) in have_t: continue
                    fh.write(json.dumps({'id': int(fid), 'session_date': last_sd, 'unit': unit, 'setup_type': st, 'would_lock': bool(b), 'random_skip': bool(r)}) + '\n'); n_tag += 1

    # 2026-11-25 addition (register row 179, J85 lead): the user's 'run over the first / second time' family rule for RTH level fades,
    # tagged on every fire of the latest completed session (BASE_2LOSS vs BASE_PLUS_RO1 vs BASE_PLUS_FF1 would-block flags). Separate file so
    # level_lock_tags.jsonl (row 177) stays frozen.
    ft_path = os.path.join(OUT, 'first_two_tags.jsonl'); have_f = load_keys(ft_path, lambda r: r['id']); n_ft = 0
    try:
        FT.sdr.WINDOW_END = today
        e = FT.classify_signals_causally(FT.load_enriched_fires())
        e['unit_session_b'] = e['switching_family'].astype(str) + '|' + e['eff_session_date'].astype(str) + '|' + e['sess'].astype(str)
        sub = e[(e['unit'] == 'LEVEL|VALUE_FADE|RTH')].copy()
        if len(sub):
            sim = FT.simulate_unit_session_arms(sub, 'unit_session_b', sig_class_col='sig_class_2d')
            sim = sim[sim['eff_session_date'].astype(str) == last_sd]
            with open(ft_path, 'a') as fh:
                for r in sim.itertuples():
                    if int(r.id) in have_f: continue
                    fh.write(json.dumps({'id': int(r.id), 'session_date': last_sd, 'unit': 'LEVEL|VALUE_FADE|RTH', 'sig_class': str(r.sig_class_2d),
                                         'block_base2': bool(r.blocked_BASE_2LOSS), 'block_base_plus_ro1': bool(r.blocked_BASE_PLUS_RO1), 'block_base_plus_ff1': bool(r.blocked_BASE_PLUS_FF1)}) + '\n'); n_ft += 1
    except Exception as ex:
        print('first-two tags FAILED (non-fatal):', ex)
    print(f'first-two tags: {n_ft} for {last_sd}')

    # 2026-11-25 07:30 ET addition 2 (user: "lets do that [split by direction] but again if a setup is getting run through once or twice, or in a big way,
    # we turn it off"): separate file so rows 177 / 179 stay frozen. Units = family x DIRECTION x session.
    #  (a) day-level come-and-go call per (family, direction) for the next session (J95 S2 rate-scaled W5/C5/U7, k=0.75, capped 15/20);
    #  (b) the user's in-day rule per (family, direction, session): off for the rest of the session after 1 RUN_OVER (J84 RO_2D) OR 2 losses OR 1 BIG loss
    #      (loss larger than the trailing P90 of that pool's prior losses, causal, >= 15 prior losses), via first_two_tell's BASE_PLUS_RO1 arm with
    #      big losses counted as run-over triggers. Tags only; no orders.
    dd_path = os.path.join(OUT, 'decisions_by_direction.jsonl'); have_dd = load_keys(dd_path, lambda r: (r['unit'], r['session_date'])); n_dd = 0
    d['dir'] = np.where(d['setup_type'].astype(str).str.contains('_LONG'), 'LONG', np.where(d['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'))
    d['unit_dir'] = d['switching_family'].astype(str) + '|' + d['dir'] + '|' + d['sess'].astype(str)
    with open(dd_path, 'a') as fh:
        for unit, g in d.groupby('unit_dir'):
            recent = g[g['eff_session_date'].astype(str) >= str((pd.Timestamp(target) - pd.Timedelta(days=45)).date())]
            if len(recent) == 0 or (unit, target) in have_dd: continue
            dummy = g.iloc[[-1]].copy(); dummy['eff_session_date'] = target; dummy['y'] = 0.0; dummy['exit_abs'] = pd.Timestamp('2100-01-01'); dummy['id'] = -1
            day_df, _ = SD.simulate_day_switch(
                pd.concat([g, dummy], ignore_index=True),
                w_down=W_DOWN, c_min=C_MIN, w_up=W_UP, all_trading_days=all_days,
                rate_scaled=True, k_scale=K_SCALE, cap_at_s1=CAP_AT_S1,
            )
            st = day_df[day_df['eff_session_date'] == target]
            if len(st) == 0: continue
            hist = day_df[day_df['eff_session_date'] < target].tail(7)
            fh.write(json.dumps({'session_date': target, 'unit': unit, 'state': 'ON' if bool(st['on'].iloc[0]) else 'BENCHED',
                                 'rule': f'day_hys_scaled W{W_DOWN} C{C_MIN} U{W_UP} k{K_SCALE} by direction',
                                 'inputs_last7_day_pnl': [round(float(v), 2) for v in hist['day_pnl']], 'decided_at': dt.datetime.now().isoformat(timespec='seconds')}) + '\n'); n_dd += 1
    ib_path = os.path.join(OUT, 'inday_rule_tags.jsonl'); have_ib = load_keys(ib_path, lambda r: r['id']); n_ib = 0
    try:
        e2 = FT.classify_signals_causally(FT.load_enriched_fires())
        e2['dir'] = np.where(e2['setup_type'].astype(str).str.contains('_LONG'), 'LONG', np.where(e2['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'))
        e2 = e2.sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)
        # BIG loss: loss larger than the trailing P90 of prior losses in the same distribution pool (causal: prior sessions only, >= 15 prior losses)
        e2['is_loss'] = e2['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])
        big = np.zeros(len(e2), bool)
        for pool, g in e2.groupby('dist_pool'):
            sess_sorted = sorted(g['eff_session_date'].astype(str).unique())
            for sd_ in sess_sorted:
                prior = g[(g['eff_session_date'].astype(str) < sd_) & g['is_loss']]['y']
                if len(prior) < 15: continue
                thr = np.quantile(-prior.values, 0.90)
                idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['is_loss'] & (-g['y'] > thr)]
                big[idx] = True
        e2['big_loss'] = big
        thr_path, thr_payload = export_switch_thresholds(e2, target)
        print(f'sim1 switch thresholds: {len(thr_payload["pools"])} pools for {target} -> {thr_path}')
        e2['sig_class_mix'] = np.where(e2['big_loss'], 'RUN_OVER', e2['sig_class_2d'])
        e2['unit_session_dir'] = e2['switching_family'].astype(str) + '|' + e2['dir'] + '|' + e2['eff_session_date'].astype(str) + '|' + e2['sess'].astype(str)
        sim = FT.simulate_unit_session_arms(e2[e2['eff_session_date'].astype(str) == last_sd].copy(), 'unit_session_dir', sig_class_col='sig_class_mix')
        rng2 = np.random.default_rng(int(last_sd.replace('-', '')) + 7)
        with open(ib_path, 'a') as fh:
            for us, g in sim.groupby('unit_session_dir'):
                k = int(g['blocked_BASE_PLUS_RO1'].sum()); rnd = np.zeros(len(g), bool)
                if k: rnd[rng2.choice(len(g), k, replace=False)] = True
                for (r, rs) in zip(g.itertuples(), rnd):
                    if int(r.id) in have_ib: continue
                    fh.write(json.dumps({'id': int(r.id), 'session_date': last_sd, 'unit': us.rsplit('|', 2)[0] + '|' + us.rsplit('|', 1)[1], 'sig_class': str(r.sig_class_2d), 'big_loss': bool(r.big_loss),
                                         'would_turn_off': bool(r.blocked_BASE_PLUS_RO1), 'random_skip': bool(rs)}) + '\n'); n_ib += 1
    except Exception as ex:
        print('in-day rule tags FAILED (non-fatal):', ex)
    print(f'by-direction decisions: {n_dd} for {target}; in-day rule tags: {n_ib} for {last_sd}')
    print(f'onoff journal: {n_dec} decisions for {target}; {n_tag} level-lock tags for {last_sd}')

if __name__ == '__main__':
    main()
