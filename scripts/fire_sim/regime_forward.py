#!/usr/bin/env python3
"""Nightly forward-logging tracker for Part 3 regime & big-day arming (J159).

Prereg: docs/SETUP_CAPTURE_AND_BIG_DAY_PREREG_20261127.md (Amendment 3)
Writes: public/regime_forward.json (atomic merge write, idempotent)

For every fire_sim cluster-primary fire with session_date >= 2026-11-27:
  - Causal va_ib regime + direction-vs-expansion at fire time (ts < floor_min(fired_at))
  - T0 (pre-open) and T1 (10:00 ET) OLS forecasts + terciles (frozen DISCOVERY-only fit)
  - Which arm (A / B / C) WOULD stand it down
  - Per-arm running counts and realized $ of would-stand-down vs kept fires
    (outcomes joined ONLY from existing nightly fire_sim_outcomes.parquet).
"""
import argparse
import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import setup_capture_arming as SCA  # noqa: E402
import setup_capture_landing as SCL  # noqa: E402
import switch_day_replay as SD  # noqa: E402

ET = ZoneInfo('America/New_York')
FORWARD_START = '2026-11-27'
DEFAULT_OUT = os.path.join(ROOT, 'public', 'regime_forward.json')


def _assert_not_sealed(dates):
    s = pd.Series(list(dates)).astype(str).str.slice(0, 10)
    bad = s[(s >= SCL.SEALED_START) & (s <= SCL.SEALED_END)]
    if len(bad) > 0:
        raise ValueError(f'SEALED WINDOW VIOLATION: {bad.iloc[0]}')


def compute_forward_day_scores(ctx, models, target_dates):
    """Causally score T0 (<09:30 ET) and T1 (<10:00 ET) for forward dates using DISCOVERY-frozen models."""
    bars_by_day = ctx['bars_by_day']
    causal = SCL.compute_session_stats_and_causal_adr(bars_by_day, ctx['early_close_map'])
    # Same feature producer the DISCOVERY models were fit on (J125 minute_features, hr-022; Opus audit MF-3): sess_min 929 = T0, 959 = T1
    import store
    _sd = os.path.join(ROOT, 'scripts', 'situation_discovery')
    if _sd not in sys.path:
        sys.path.insert(0, _sd)
    import build_minute_states as BMS
    t_days = sorted(set(str(x)[:10] for x in target_dates))
    if not t_days:
        return pd.DataFrame(columns=['eff_session_date', 't0_pred', 't0_tercile', 't1_pred', 't1_tercile'])
    BMS.MAX_DATE = max(BMS.MAX_DATE, t_days[-1])   # its post-cutoff guard reads this module global at call time
    hist_start = (dt.date.fromisoformat(t_days[0]) - dt.timedelta(days=45)).isoformat()
    iv_dates, iv_vals = BMS.load_vix1d_vix_pct_v2_map()
    mf, _skipped = BMS.process_block(store.trading_days(hist_start, t_days[-1]), t_days[0], iv_dates, iv_vals, 'REGIME_FORWARD')
    t0s = mf[mf['sess_min'] == 929].drop_duplicates('eff_session_date').set_index('eff_session_date') if len(mf) else pd.DataFrame(columns=['vix1d_vix_pct_v2', 'volume_rel_z'])
    t1s = mf[mf['sess_min'] == 959].drop_duplicates('eff_session_date').set_index('eff_session_date') if len(mf) else pd.DataFrame(columns=['volume_rel_z'])
    vix_map = t0s['vix1d_vix_pct_v2'].to_dict()
    ovn_rvol_map = t0s['volume_rel_z'].to_dict()
    early_rvol_map = t1s['volume_rel_z'].to_dict()

    rows = []
    for d in t_days:
        if d in ctx['early_close_map']:   # build_part2_day_factors never scores early-close days
            continue
        c = causal.get(d, {})
        adr_rth = c.get('adr20_rth', np.nan)
        b = bars_by_day.get(d)
        or_size_adr = np.nan
        if b is not None and np.isfinite(adr_rth) and adr_rth > 0:
            em = b['et_min']
            m_or = (em >= 570) & (em < 600)
            if m_or.sum() > 0:
                or_size_adr = float(b['high'][m_or].max() - b['low'][m_or].min()) / float(adr_rth)
        rows.append({
            'eff_session_date': d,
            'vix1d_vix_pct_v2': vix_map.get(d, np.nan),
            'ovn_rvol_z': ovn_rvol_map.get(d, np.nan),
            'or_size_adr': or_size_adr,
            'early_rvol_z': early_rvol_map.get(d, np.nan),
        })
    if not rows:
        return pd.DataFrame(columns=['eff_session_date', 't0_pred', 't0_tercile', 't1_pred', 't1_tercile'])
    df = pd.DataFrame(rows)
    return SCL.score_t0_t1_days(df, models)


def load_odte_guard_ids():
    """ids of active_setups rows the live ODTE regime gate refused; None if the DB is unreadable (read-only SELECT)."""
    try:
        from ml_meta_labeling.db import get_connection
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT id FROM active_setups WHERE setup_type LIKE 'ODTE\\_ORB\\_%%' AND suppression_reason = 'GUARD_ODTE_BALANCE'")
            return {int(r[0]) for r in cur.fetchall()}
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001
        print(f'[regime_forward] ODTE guard ids unavailable ({e}); using the regime predicate')
        return None


def tag_forward_fires(fires_df, ctx, models, outcomes_df=None):
    """Tag forward fires (>= 2026-11-27) with causal va_ib, T0/T1 terciles, Arm A/B/C flags, and outcomes."""
    if len(fires_df) == 0:
        return []
    df = fires_df.copy()
    df['eff_session_date'] = df['session_date'].fillna(df['trade_date']).astype(str).str.slice(0, 10)
    _assert_not_sealed(df['eff_session_date'])
    df = df[df['eff_session_date'] >= FORWARD_START].copy()
    if 'origin_status' in df.columns:
        df = df[df['origin_status'].isin(['ACTIVE', 'SHADOW'])].copy()
    if 'is_cluster_primary' in df.columns:
        df = df[df['is_cluster_primary'].fillna(False).astype(bool)].copy()
    if len(df) == 0:
        return []

    if 'fired_ts' not in df.columns and 'fired_at' in df.columns:
        df['fired_ts'] = df['fired_at']
    if 'dir' not in df.columns and 'is_long' in df.columns:
        df['dir'] = np.where(df['is_long'].fillna(True).astype(bool), 1, -1)

    day_scores = compute_forward_day_scores(ctx, models, df['eff_session_date'].tolist())
    tagged = SCA.tag_fires_causal(df.reset_index(drop=True), ctx, day_scores)

    # strict intraday T0/T1 causality is enforced inside SCA.tag_fires_causal (Opus 3-day review E5)

    sd_a = SCA.arm_a_stand_down(tagged)
    sd_b = SCA.arm_b_stand_down(tagged)
    sd_c = SCA.arm_c_stand_down(tagged)
    sd_l1 = SCA.lead_l1_stand_down(tagged)   # Amendment 4 lead L1 (also the live Sim1 gate)
    sd_l2 = SCA.lead_l2_stand_down(tagged)   # Amendment 4 lead L2 (forward-tracked only)
    sd_rt = SCA.router_stand_down(tagged)    # regime router (b)+(c), docs/REGIME_ROUTER_PREREG_20261129.md
    # live ODTE regime gate (2026-11-29, user go): the rows it ACTUALLY refused (suppression_reason GUARD_ODTE_BALANCE), not every
    # BALANCE ODTE fire (Opus review S1: non-flagged days and over-cap skips never reach the gate). Falls back to the predicate.
    guard_ids = load_odte_guard_ids()
    sd_od = (tagged['id'].astype(int).isin(guard_ids).to_numpy(dtype=bool) if guard_ids is not None
             else SCA.live_odte_gate_stand_down(tagged))

    out_map = {}
    if outcomes_df is not None and len(outcomes_df) > 0:
        for r in outcomes_df.drop_duplicates(subset=['id']).itertuples():
            out_map[int(r.id)] = {
                'filled_LIVE': bool(r.filled_LIVE) if pd.notna(r.filled_LIVE) else None,
                'outcome_LIVE': str(r.outcome_LIVE) if pd.notna(r.outcome_LIVE) else None,
                'dollars_LIVE': round(float(r.dollars_LIVE), 2) if pd.notna(r.dollars_LIVE) else None,
            }

    records = []
    for i, r in enumerate(tagged.itertuples()):
        fid = int(r.id)
        arms = []
        if sd_a[i]:
            arms.append('A')
        if sd_b[i]:
            arms.append('B')
        if sd_c[i]:
            arms.append('C')
        if sd_l1[i]:
            arms.append('L1')
        if sd_l2[i]:
            arms.append('L2')
        if sd_rt[i]:
            arms.append('ROUTER')
        if sd_od[i]:
            arms.append('ODTE_GATE')
        if r.va_ib_regime == 'MISSING':
            dve = 'MISSING'
        elif r.va_ib_regime != 'EXPANSION':
            dve = 'BALANCE'
        elif r.against_expansion:
            dve = 'AGAINST_EXPANSION'
        elif r.with_expansion:
            dve = 'WITH_EXPANSION'
        else:
            dve = 'BALANCE'

        om = out_map.get(fid, {})
        records.append({
            'fire_id': fid,
            'session_date': str(r.eff_session_date),
            'fired_at': str(r.fired_ts),
            'session': str(r.session),
            'et_min': int(r.et_min),
            'origin_status': str(r.origin_status),
            'setup_type': str(r.setup_type),
            'bet_class': str(r.bet_class),
            'sim_exit_model': str(r.sim_exit_model),
            'dir_sign': int(r.dir_sign),
            'va_ib_regime': str(r.va_ib_regime),
            'va_ib_sub': str(r.va_ib_sub),
            'direction_vs_expansion': dve,
            't0_pred': round(float(r.t0_pred), 4) if pd.notna(r.t0_pred) else None,
            't0_tercile': int(r.t0_tercile) if pd.notna(r.t0_tercile) else None,
            't1_pred': round(float(r.t1_pred), 4) if pd.notna(r.t1_pred) else None,
            't1_tercile': int(r.t1_tercile) if pd.notna(r.t1_tercile) else None,
            'would_stand_down_A': bool(sd_a[i]),
            'would_stand_down_B': bool(sd_b[i]),
            'would_stand_down_C': bool(sd_c[i]),
            'would_stand_down_L1': bool(sd_l1[i]),
            'would_stand_down_L2': bool(sd_l2[i]),
            'would_stand_down_ROUTER': bool(sd_rt[i]),
            'would_stand_down_ODTE_GATE': bool(sd_od[i]),
            'arms_triggered': arms,
            'filled_LIVE': om.get('filled_LIVE'),
            'outcome_LIVE': om.get('outcome_LIVE'),
            'dollars_LIVE': om.get('dollars_LIVE'),
        })
    return records


def summarize_forward_records(records):
    """Compute per-arm running counts and realized $ of would-stand-down vs kept fires."""
    arms = {}
    for arm_key, flag_key in (('A', 'would_stand_down_A'), ('B', 'would_stand_down_B'), ('C', 'would_stand_down_C'),
                              ('L1', 'would_stand_down_L1'), ('L2', 'would_stand_down_L2'), ('ROUTER', 'would_stand_down_ROUTER'),
                              ('ODTE_GATE', 'would_stand_down_ODTE_GATE')):
        sd_recs = [r for r in records if r.get(flag_key)]
        kept_recs = [r for r in records if not r.get(flag_key)]
        sd_out = [r['dollars_LIVE'] for r in sd_recs if r.get('dollars_LIVE') is not None]
        kept_out = [r['dollars_LIVE'] for r in kept_recs if r.get('dollars_LIVE') is not None]
        acted = [r for r in sd_recs if r.get('origin_status') == 'ACTIVE']   # J162: a real Sim1 order (= B0 forward) the arm would have refused
        acted_out = [r['dollars_LIVE'] for r in acted if r.get('dollars_LIVE') is not None]
        arms[arm_key] = {
            'n_acted_would_stand_down': len(acted),
            'realized_acted_would_stand_down_usd': round(float(sum(acted_out)), 2),
            'acted_note': ('live gate: its refused rows are SHADOW, so acted counts only orders it let through (should be 0)'
                           if arm_key in ('L1', 'ODTE_GATE') else 'acted = Sim1 ACTIVE order the arm would have refused (read trigger)'),
            'n_would_stand_down': len(sd_recs),
            'n_kept': len(kept_recs),
            'n_sd_with_outcome': len(sd_out),
            'n_kept_with_outcome': len(kept_out),
            'realized_would_stand_down_usd': round(float(sum(sd_out)), 2),
            'realized_kept_usd': round(float(sum(kept_out)), 2),
        }
    # L2 per setup_type (Amendment 4): which continuation setups carry or drag the lead
    by_type = {}
    for r in records:
        if r.get('would_stand_down_L2'):
            t = by_type.setdefault(r.get('setup_type') or '?', {'n': 0, 'n_with_outcome': 0, 'realized_usd': 0.0})
            t['n'] += 1
            if r.get('dollars_LIVE') is not None:
                t['n_with_outcome'] += 1
                t['realized_usd'] = round(t['realized_usd'] + float(r['dollars_LIVE']), 2)
    arms['L2']['by_setup_type'] = by_type
    # Responsive ODTE (2026-11-29, register row 214, docs/ODTE_RESPONSIVE_FORWARD_PREREG_20261129.md): ODTE_ORB by direction vs
    # the va_ib expansion (AGAINST = a break back toward prior value after the open held outside it). Counts + realized $ only.
    odte = {}
    for r in records:
        if str(r.get('setup_type') or '').startswith('ODTE_ORB_'):
            k = r.get('direction_vs_expansion') or 'MISSING'
            b = odte.setdefault(k, {'n': 0, 'n_with_outcome': 0, 'realized_usd': 0.0})
            b['n'] += 1
            if r.get('dollars_LIVE') is not None:
                b['n_with_outcome'] += 1
                b['realized_usd'] = round(b['realized_usd'] + float(r['dollars_LIVE']), 2)
    arms['ODTE_BY_DIRECTION_VS_EXPANSION'] = odte
    return arms


def merge_and_write_forward_json(new_records, models, out_path=DEFAULT_OUT):
    """Idempotent atomic merge write of public/regime_forward.json keyed by fire_id."""
    existing_by_id = {}
    if os.path.exists(out_path):
        try:
            with open(out_path, encoding='utf-8') as fh:
                prev = json.load(fh)
            for r in prev.get('fires', []):
                if 'fire_id' in r:
                    existing_by_id[int(r['fire_id'])] = r
        except Exception:
            existing_by_id = {}

    for r in new_records:
        fid = int(r['fire_id'])
        prev = existing_by_id.get(fid)
        if prev is not None and r.get('dollars_LIVE') is None and prev.get('dollars_LIVE') is not None:
            r['filled_LIVE'] = prev.get('filled_LIVE')
            r['outcome_LIVE'] = prev.get('outcome_LIVE')
            r['dollars_LIVE'] = prev.get('dollars_LIVE')
        existing_by_id[fid] = r

    merged = sorted(existing_by_id.values(), key=lambda x: (x['session_date'], x['fired_at'], int(x['fire_id'])))
    payload = {
        'schema_version': 1,
        'prereg': 'docs/SETUP_CAPTURE_AND_BIG_DAY_PREREG_20261127.md',
        'forward_start': FORWARD_START,
        'updated_at': dt.datetime.now(ET).isoformat(timespec='seconds'),
        'discovery_cutpoints': {
            't0_q33': round(float(models['t0']['q33']), 6),
            't0_q67': round(float(models['t0']['q67']), 6),
            't1_q33': round(float(models['t1']['q33']), 6),
            't1_q67': round(float(models['t1']['q67']), 6),
            't0_n_disc': int(models['t0']['n_disc']),
            't1_n_disc': int(models['t1']['n_disc']),
        },
        'n_fires': len(merged),
        'arms': summarize_forward_records(merged),
        'fires': merged,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, out_path)
    return payload


def main():
    ap = argparse.ArgumentParser(description='Nightly regime & arming forward tracker (J159)')
    ap.add_argument('--out', default=DEFAULT_OUT)
    args = ap.parse_args()

    # 1. Fit frozen T0/T1 models + tercile cut points strictly on DISCOVERY days (< 2026-11-27)
    ctx_disc = SCL.load_causal_tables(forward_cutoff=SCL.FORWARD_CUTOFF)
    causal_disc = SCL.compute_session_stats_and_causal_adr(ctx_disc['bars_by_day'], ctx_disc['early_close_map'])
    day_df_disc = SCL.build_part2_day_factors(ctx_disc, causal=causal_disc)
    models = SCL.fit_t0_t1_models(day_df_disc)

    # 2. Load non-sealed bars/VA/IV including forward dates >= 2026-11-27
    ctx_fwd = SCL.load_causal_tables(forward_cutoff=None)

    fires_path = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
    out_parq_path = SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
    fires_df = pd.read_parquet(fires_path)
    outcomes_df = pd.read_parquet(out_parq_path, columns=['id', 'filled_LIVE', 'outcome_LIVE', 'dollars_LIVE']) if os.path.exists(out_parq_path) else None

    new_records = tag_forward_fires(fires_df, ctx_fwd, models, outcomes_df=outcomes_df)
    payload = merge_and_write_forward_json(new_records, models, out_path=args.out)
    print(f"[regime_forward] wrote {args.out}: n_fires={payload['n_fires']}, arms={json.dumps(payload['arms'])}")


if __name__ == '__main__':
    main()
