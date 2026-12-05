#!/usr/bin/env python3
"""J146 R7: Combined B0 cascade replay (hr-073) on 2026-07-09..2026-11-25.

Compares three Sim1 configurations using the exact J138 / flip_stale_engine cascade machinery:
  1. CURRENT_OVN_DEMOTED: both OVERNIGHT_ORDERFLOW_LONG & _SHORT demoted (since 2026-11-23).
  2. OVN_SHORT_READD_NO_LOCK: OVERNIGHT_ORDERFLOW_SHORT re-added (LONG stays demoted), hold to 14:30 / 400pt stop.
  3. OVN_SHORT_READD_WITH_LOCK: OVERNIGHT_ORDERFLOW_SHORT re-added with live profit lock (k=1.5, f=0.75, causal 1m).

Reports both:
  - Standard B0 cascade (`no_opp_stacking=False`, matching J138)
  - Live opposite-direction block cascade (`no_opp_stacking=True`, matching live checkEntryGates/isOppositeDirectionOpen)
Plus DLL budget impact ($802 stop vs $1k DLL), open-position hours blocking opposite-direction entries,
and gate overlap (DLL_1K / OFF_FOR_DAY / DAY_BENCHED / BUSY_OPPOSITE).
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'lib'), os.path.join(ROOT, 'scripts')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
if not os.path.exists(store.TICKS):
    _main_ticks = os.path.join(MAIN_ROOT, 'scratch', 'msm', 'ticks')
    if os.path.exists(_main_ticks):
        store.TICKS = _main_ticks

import fills as FILLS  # noqa: E402
import fire_sim as MFS  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import pass_race as PR  # noqa: E402
import profit_capture as PC  # noqa: E402
import tournament as T  # noqa: E402

WINDOW_END = '2026-11-25'


def SD_resolve(rel):
    import switch_day_replay as _SD
    return _SD.resolve_data_path(rel)
TRIGGER_R = 1.5
LOCK_FRAC = 0.75
SEED = 20261127


def max_drawdown(daily_series):
    eq = np.cumsum(np.asarray(daily_series, dtype=float))
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    dd = peak - eq
    return float(np.max(dd)) if len(dd) else 0.0


def simulate_arm(
    fires,
    records,
    all_days,
    day_mask,
    day_reasons,
    bm,
    sig_cls,
    tick_cache,
    demote_long=True,
    demote_short=True,
    ovn_override_map=None,
    no_opp_stacking=False,
    use_offday=True,
    allow_types=None,
    override_tell_exempt=False,
    dll=None,
):
    # dll: daily loss limit passthrough (row 243 E1 / E2, prereg Amendment 5.2); None = the live $1k (T.DAILY_LOSS_LIMIT_USD), unchanged.
    dll = T.DAILY_LOSS_LIMIT_USD if dll is None else float(dll)
    parsed_allow = T.parse_allow_types(allow_types)
    mod_records = []
    for rec in records:
        r = dict(rec)
        st = r['setup_type']
        if T.is_type_allowed(st, parsed_allow):
            r['is_demoted'] = False
        elif st == 'OVERNIGHT_ORDERFLOW_LONG' and demote_long:
            r['is_demoted'] = True
        elif st == 'OVERNIGHT_ORDERFLOW_SHORT' and demote_short:
            r['is_demoted'] = True
        if ovn_override_map and r['id'] in ovn_override_map:
            ny, net_ns, n_outcome = ovn_override_map[r['id']]
            r['orig_y'] = ny
            r['et_exit_ns'] = net_ns
            r['orig_book_exit_ns'] = net_ns
            r['orig_outcome'] = n_outcome
        mod_records.append(r)

    n = len(mod_records)
    taken = np.zeros(n, dtype=bool)
    eff_pnl = np.zeros(n, dtype=float)
    reasons = np.full(n, 'TAKEN', dtype=object)
    eff_exit_et = np.zeros(n, dtype=np.int64)

    exempt_frozen = not bool(override_tell_exempt)
    for _, s_i, e_i in FSE.session_slices(mod_records):
        tk, ep, rs, ex_et, _, _ = FSE.simulate_session(
            mod_records, s_i, e_i, day_mask, day_reasons, bm, sig_cls,
            tick_cache, None, mode='BASELINE',
            use_offday=use_offday, allow_demoted=False, exempt_frozen=exempt_frozen,
            dll=dll,
            no_opp_stacking=no_opp_stacking,
        )
        taken[s_i:e_i] = tk
        eff_pnl[s_i:e_i] = ep
        reasons[s_i:e_i] = rs
        eff_exit_et[s_i:e_i] = ex_et

    daily = pd.Series(eff_pnl).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)
    pr = PR.race(daily.values, n_paths=10000, horizon_days=250, block_days=5,
                 floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED)

    reason_counts = pd.Series(reasons).value_counts().to_dict()
    return {
        'taken': taken,
        'eff_pnl': eff_pnl,
        'reasons': reasons,
        'eff_exit_et': eff_exit_et,
        'summary': {
            'book_pnl': round(float(eff_pnl.sum()), 2),
            'max_drawdown': round(max_drawdown(daily.values), 2),
            'n_trades': int(taken.sum()),
            'pass_race_p_pass': round(float(pr['p_pass']), 4),
            'pass_race_p_bust': round(float(pr['p_bust']), 4),
            'reason_counts': {str(k): int(v) for k, v in reason_counts.items()},
        },
    }


def build_live_like_context(window_end=WINDOW_END):
    """Shared (J146 verified engine): fires, FSE records, S2 day gate (+ prop risk cap), sig classes, OVN SHORT lock overrides.
    Used by j146 main and by setup_capture_arming (J159, hr-022). Research path: forward dates refused."""
    data = PC.load_all_context(window_end=window_end)
    return live_like_context_from_universe(data)


def live_like_context_from_universe(data):
    """The same live-like context from an already-loaded universe dict {fires, all_days, us, bm, scm} (the B0 card loads it
    with forward dates allowed). OVN SHORT nights without tick data yet keep their stored outcome (no lock override)."""
    fires = data['fires']
    all_days = data['all_days']
    if 't1_level' not in fires.columns:
        fp = SD_resolve('scratch/fire_sim/fires.parquet')
        fires = fires.merge(pd.read_parquet(fp, columns=['id', 't1_level']).drop_duplicates(subset=['id']), on='id', how='left')
        data['fires'] = fires
    tick_cache = FSE.TickSessionCache()
    records = FSE.prepare_fire_records(fires, tick_cache)
    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    prop_lim = T.DEFAULT_CHAMPION_SPEC.get('prop_risk_limit')
    if prop_lim is not None:
        udirs = fires['unit_dir'].astype(str).values
        dates = fires['eff_session_date'].astype(str).values
        for i in range(len(fires)):
            st = data['us'].get((udirs[i], dates[i]))
            if st and st['p95_loss'] > float(prop_lim) and day_mask[i]:
                day_mask[i] = False
                day_reasons[i] = 'PROP_RISK_CAP'
    sig_cls = [data['scm'].get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]

    # Build profit-lock overrides for OVERNIGHT_ORDERFLOW_SHORT in fires.parquet
    ovn_short_mask = fires['setup_type'].astype(str) == 'OVERNIGHT_ORDERFLOW_SHORT'
    ovn_short_df = fires[ovn_short_mask].copy()
    ovn_override_map = {}
    ovn_per_trade = []
    for r in ovn_short_df.itertuples():
        d = str(r.session_date)
        open_us = store.session_open_utc_us(d)
        t_dec_s = FSE._ts_to_session_sec(r.fired_at, open_us)
        t_exp_s = FSE._ts_to_session_sec(r.expires_at, open_us) if pd.notna(r.expires_at) else MFS.session_close_sec(d)
        t_close_s = min(t_exp_s, float(MFS.session_close_sec(d)))
        e_lo, e_hi = FSE.entry_bounds_for_row(r)
        side = -1
        delay_s = float(r.delay_s_LIVE) if pd.notna(r.delay_s_LIVE) else 15.0
        risk_pts = max(abs(float(r.entry_LIVE) - float(r.stop_level)), float(PC.MIN_RISK_PTS))
        tsess = store.load_session(d, 'NQ')
        if tsess is None or len(tsess) == 0:
            continue   # forward night whose ticks are not on disk yet: keep the stored outcome
        sec, px = tsess['sec'].values, tsess['price'].values
        band = FILLS.live_band(delay_s)

        r_base = PC.simulate_timed_profit_lock(sec, px, t_dec_s, t_close_s, side, e_lo, e_hi, float(r.stop_level), band, rth=False, mode='BASELINE')
        r_lock = PC.simulate_timed_profit_lock(sec, px, t_dec_s, t_close_s, side, e_lo, e_hi, float(r.stop_level), band, rth=False, trigger_pts=TRIGGER_R * risk_pts, lock_frac=LOCK_FRAC, mode='TRAIL_LOCK')

        t_ent_ns = FSE.sec_to_et_ns(open_us, float(r_base['t_entry']))
        t_ex_base_ns = FSE.sec_to_et_ns(open_us, float(r_base['t_exit']))
        t_ex_lock_ns = FSE.sec_to_et_ns(open_us, float(r_lock['t_exit']))
        ovn_override_map[int(r.id)] = (float(r_lock['dollars']), t_ex_lock_ns, str(r_lock['outcome']))

        ovn_per_trade.append({
            'id': int(r.id),
            'eff_session_date': str(r.eff_session_date),
            'b0_day_ok': bool(day_mask[int(r.Index)]),
            'b0_day_reason': str(day_reasons[int(r.Index)]),
            'risk_pts': round(risk_pts, 2),
            'base_outcome': str(r_base['outcome']),
            'base_dollars': round(float(r_base['dollars']), 2),
            'base_hold_hours': round((t_ex_base_ns - t_ent_ns) / 3.6e12, 2),
            'lock_triggered': bool(r_lock['triggered']),
            'lock_outcome': str(r_lock['outcome']),
            'lock_dollars': round(float(r_lock['dollars']), 2),
            'lock_hold_hours': round((t_ex_lock_ns - t_ent_ns) / 3.6e12, 2),
            'delta_dollars': round(float(r_lock['dollars']) - float(r_base['dollars']), 2),
            'peak_fav_pts': round(float(r_lock.get('peak_fav_pts', 0.0)), 2),
        })

    return {'data': data, 'fires': fires, 'all_days': all_days, 'tick_cache': tick_cache, 'records': records,
            'day_mask': day_mask, 'day_reasons': day_reasons, 'sig_cls': sig_cls,
            'ovn_override_map': ovn_override_map, 'ovn_per_trade': ovn_per_trade}


def build_context(window_end=WINDOW_END, allow_forward=False):
    """Shared context builder reused across arms (section 9 A).
    allow_forward=False refuses forward dates (research path); allow_forward=True is used by the card / forward scorer."""
    if allow_forward:
        import switch_day_replay as SD
        import first_two_tell as FT
        import ovn_orderflow_full_review as OVN
        SD.WINDOW_END = window_end
        FT.WINDOW_END = window_end
        fires, all_days, us, bm, scm = OVN.load_fire_sim_universe(window_end=window_end, allow_forward=True)
        return live_like_context_from_universe({'fires': fires, 'all_days': all_days, 'us': us, 'bm': bm, 'scm': scm})
    return build_live_like_context(window_end=window_end)


def run_live_like_book(
    C,
    stand_down_mask=None,
    stand_down_reason='ARM_STAND_DOWN',
    day_gate=None,
    use_offday=True,
    allow_types=None,
    override_tell_exempt=False,
    dll=None,
):
    """B0 exactly as Sim1 trades it (S2 day gate, off-for-the-day, $1k DLL, no opposite-direction stacking, OVN SHORT
    profit lock, OVN LONG demoted). A stand-down is a GATE like every live gate (hr-073): the fire stays in the candidate
    set and is refused an order. Shared by setup_capture_arming, the B0 card (unified_account.py) and the tournament
    re-score (rescore_challengers_verified.py):
      - day_gate: (mask, reasons) tuple or boolean mask replacing B0's S2 day_mask;
      - use_offday=False: drops off-for-the-day (the B3 challenger);
      - allow_types: iterable of setup_type names (or 'PREFIX_*') lifting DEMOTED suppression;
      - override_tell_exempt: explicit flag (default False; AMT_TELL stays EXEMPT_FROZEN unless True)."""
    if day_gate is None:
        dm = np.array(C['day_mask'], dtype=bool).copy()
        dr = np.array(C['day_reasons'], dtype=object).copy()
    elif isinstance(day_gate, tuple):
        dm = np.array(day_gate[0], dtype=bool).copy()
        dr = np.array(day_gate[1], dtype=object).copy()
    else:
        dm = np.array(day_gate, dtype=bool).copy()
        dr = np.where(dm, 'TAKEN', 'DAY_BENCHED').astype(object)
    if stand_down_mask is not None:
        sd = np.asarray(stand_down_mask, dtype=bool)
        sr = np.asarray(stand_down_reason, dtype=object) if not isinstance(stand_down_reason, str) else np.full(len(dm), stand_down_reason, dtype=object)
        hit = sd & dm
        # 2026-12-05 (register row 319): a tell fire is exempt from the day switch, so a bench is not what stops it. When Sim1's order path refuses it (step-down demotion,
        # the trade roster) that refusal is its reason even on a benched day; flip_stale_engine.TELL_REFUSAL_REASONS is what the engine then honours.
        if not override_tell_exempt:
            is_tell = np.array([T.is_exempt_frozen_setup(x) for x in C['fires']['setup_type'].astype(str).to_numpy()], dtype=bool)
            hit = hit | (sd & ~dm & is_tell & np.isin(sr, FSE.TELL_REFUSAL_REASONS))
        dm[hit] = False
        # stand_down_reason: one string, or a per-fire array when several gates stand down at once (L1 + ODTE regime gate)
        dr[hit] = sr[hit]
    return simulate_arm(
        C['fires'], C['records'], C['all_days'], dm, dr, C['data']['bm'], C['sig_cls'], C['tick_cache'],
        demote_long=True, demote_short=False, ovn_override_map=C['ovn_override_map'], no_opp_stacking=True,
        use_offday=use_offday, allow_types=allow_types, override_tell_exempt=override_tell_exempt, dll=dll,
    )


def main():
    C = build_live_like_context(WINDOW_END)
    data, fires, all_days, tick_cache, records = C['data'], C['fires'], C['all_days'], C['tick_cache'], C['records']
    day_mask, day_reasons, sig_cls = C['day_mask'], C['day_reasons'], C['sig_cls']
    ovn_override_map, ovn_per_trade = C['ovn_override_map'], C['ovn_per_trade']
    out = {'window': f'{all_days[0]}..{all_days[-1]}', 'n_days': len(all_days), 'n_ovn_short_fires': len(ovn_per_trade), 'ovn_short_trades': ovn_per_trade, 'modes': {}}
    for no_opp in (False, True):
        mode_key = 'no_opp_stacking' if no_opp else 'standard_b0'
        a_cur = simulate_arm(fires, records, all_days, day_mask, day_reasons, data['bm'], sig_cls, tick_cache, demote_long=True, demote_short=True, no_opp_stacking=no_opp)
        a_nolock = simulate_arm(fires, records, all_days, day_mask, day_reasons, data['bm'], sig_cls, tick_cache, demote_long=True, demote_short=False, no_opp_stacking=no_opp)
        a_lock = simulate_arm(fires, records, all_days, day_mask, day_reasons, data['bm'], sig_cls, tick_cache, demote_long=True, demote_short=False, ovn_override_map=ovn_override_map, no_opp_stacking=no_opp)

        # Gate overlap & opposite-direction / DLL diff on OVN SHORT session dates
        ovn_dates = set(t['eff_session_date'] for t in ovn_per_trade)
        on_ovn_days = fires['eff_session_date'].astype(str).isin(ovn_dates).values
        non_ovn = ~fires['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW').values
        mask_d = on_ovn_days & non_ovn

        def _gate_diff(a_ref, a_new):
            changed_idx = np.where(mask_d & (a_ref['taken'] != a_new['taken']))[0]
            dropped = []
            added = []
            for idx in changed_idx:
                item = {
                    'id': int(fires.iloc[idx]['id']),
                    'date': str(fires.iloc[idx]['eff_session_date']),
                    'setup_type': str(fires.iloc[idx]['setup_type']),
                    'y': round(float(fires.iloc[idx]['y']), 2),
                    'ref_reason': str(a_ref['reasons'][idx]),
                    'new_reason': str(a_new['reasons'][idx]),
                }
                if a_ref['taken'][idx]:
                    dropped.append(item)
                else:
                    added.append(item)
            return {
                'dropped_count': len(dropped),
                'dropped_pnl': round(sum(x['y'] for x in dropped), 2),
                'added_count': len(added),
                'added_pnl': round(sum(x['y'] for x in added), 2),
                'dropped_by_reason': pd.Series([x['new_reason'] for x in dropped]).value_counts().to_dict() if dropped else {},
                'dropped': dropped,
                'added': added,
            }

        out['modes'][mode_key] = {
            'current_ovn_demoted': a_cur['summary'],
            'ovn_short_no_lock': a_nolock['summary'],
            'ovn_short_with_lock': a_lock['summary'],
            'cascade_nolock_vs_current': _gate_diff(a_cur, a_nolock),
            'cascade_lock_vs_current': _gate_diff(a_cur, a_lock),
            'cascade_lock_vs_nolock': _gate_diff(a_nolock, a_lock),
        }

    # Open OVN SHORT hours & DLL headroom stats
    open_hours_nolock = sum(t['base_hold_hours'] for t in ovn_per_trade)
    open_hours_lock = sum(t['lock_hold_hours'] for t in ovn_per_trade)
    stopouts_nolock = [t for t in ovn_per_trade if t['base_outcome'] == 'STOP_HIT']
    stopouts_lock = [t for t in ovn_per_trade if t['lock_outcome'] == 'STOP_HIT']
    out['ovn_hours_and_dll'] = {
        'total_open_hours_no_lock': round(open_hours_nolock, 2),
        'total_open_hours_with_lock': round(open_hours_lock, 2),
        'hours_freed_by_lock': round(open_hours_nolock - open_hours_lock, 2),
        'stopouts_no_lock': len(stopouts_nolock),
        'stopouts_with_lock': len(stopouts_lock),
        'stopout_dll_budget_pct': round(802.0 / 1000.0 * 100.0, 1),
        'remaining_dll_after_802_loss_usd': 198.0,
    }

    out_path = os.path.join(ROOT, 'scratch', 'j146_combined_replay_2026-11-27.json')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w') as f:
        json.dump(out, f, indent=2)
    print(json.dumps({
        'window': out['window'],
        'ovn_hours_and_dll': out['ovn_hours_and_dll'],
        'ovn_short_trades': out['ovn_short_trades'],
        'standard_b0': {k: v for k, v in out['modes']['standard_b0'].items() if k in ('current_ovn_demoted', 'ovn_short_no_lock', 'ovn_short_with_lock')},
        'no_opp_stacking': {k: v for k, v in out['modes']['no_opp_stacking'].items() if k in ('current_ovn_demoted', 'ovn_short_no_lock', 'ovn_short_with_lock')},
        'cascade_no_opp_lock_vs_nolock': {k: v for k, v in out['modes']['no_opp_stacking']['cascade_lock_vs_nolock'].items() if k != 'dropped' and k != 'added'},
        'cascade_no_opp_nolock_vs_current': {k: v for k, v in out['modes']['no_opp_stacking']['cascade_nolock_vs_current'].items() if k != 'dropped' and k != 'added'},
        'cascade_std_nolock_vs_current': {k: v for k, v in out['modes']['standard_b0']['cascade_nolock_vs_current'].items() if k != 'dropped' and k != 'added'},
    }, indent=2))


if __name__ == '__main__':
    main()
