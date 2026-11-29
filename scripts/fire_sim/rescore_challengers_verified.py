#!/usr/bin/env python3
"""E3 (Opus 3-day review, user go 2026-11-28): re-score the shadow tournament's challengers on the VERIFIED live-like
engine (j146 run_live_like_book: S2 day switch, off-for-the-day, $1k DLL, NO opposite-direction stacking, OVN SHORT
profit lock, OVN LONG / VACUUM_EXP / AMT_TELL_LONG demoted), instead of tournament.simulate_book (no opposite block).

One implementation of each challenger (hr-022 / cv-079): its pre-trade DAY gate and SIGNAL-SKIP sets come from
tournament.compute_book_day_gate / compute_book_skip_ids (lifted out of simulate_book, identical tournament output);
the verified engine applies them as gates (hr-073) and runs the intraday rules itself. B4 (refire cooldown) has no
verified-engine equivalent and is reported as not re-scorable. Engine B-ML GBM v2 replaces the day switch on its
out-of-sample days (compared on those days only).
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/rescore_challengers_verified.py --look-id N
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import j146_ovn_combined_replay as J146  # noqa: E402
import tournament as T  # noqa: E402
import beta_split as BS  # noqa: E402
import setup_capture_landing as SCL  # noqa: E402

WINDOW_END = '2026-11-25'
EXPECTED_B0 = 857.55   # verified live-like B0 with tell-long parity (look 622)


def book(C, day_gate, skip_mask, use_offday):
    a = J146.run_live_like_book(C, stand_down_mask=skip_mask, stand_down_reason='SIGNAL_SKIP', day_gate=day_gate, use_offday=use_offday)
    daily = pd.Series(a['eff_pnl']).groupby(C['fires']['eff_session_date'].astype(str).values).sum().reindex(C['all_days'], fill_value=0.0)
    return daily, int(np.asarray(a['taken']).sum()), float(a['summary']['max_drawdown'])


def ml_day_gate(C, on_map, oos_days):
    """An ML day map {(unit_dir, eff_d): on} replaces B0's S2 day switch on its out-of-sample days (B0's gate elsewhere).
    Shared by the E3 re-score and J160 (scripts/fire_sim/j160_regime_ml.py)."""
    f = C['fires']
    oos = set(oos_days)
    udirs, dates = f['unit_dir'].astype(str).values, f['eff_session_date'].astype(str).values
    dm = np.asarray(C['day_mask'], dtype=bool).copy()
    dr = np.asarray(C['day_reasons'], dtype=object).copy()
    for i in range(len(f)):
        if dates[i] in oos:
            on = on_map.get((udirs[i], dates[i]), True)
            dm[i] = on
            dr[i] = 'TAKEN' if on else 'ML_BENCHED'
    return dm, dr


def spec_gate(C, spec, p2v1, p2v2):
    f, days, us = C['fires'], C['all_days'], C['data']['us']
    dm, dr, prop = T.compute_book_day_gate(f, days, spec, us)
    dm = np.asarray(dm, dtype=bool).copy()
    dr = np.asarray(dr, dtype=object).copy()
    hit = prop & dm
    dm[hit] = False
    dr[hit] = 'PROP_RISK_CAP'
    use_p2, p2_ids, use_bd, bd_ids, _model = T.compute_book_skip_ids(f, spec, p2v1, p2v2, None)
    ids = f['id'].astype(int).values
    skip = np.zeros(len(f), dtype=bool)
    if use_p2:
        skip |= np.isin(ids, list(p2_ids))
    if use_bd:
        skip |= np.isin(ids, list(bd_ids))
    return (dm, dr), skip, spec.get('intraday_brake') == 'off_for_day'


def summarize(name, daily, base_daily, taken, dd, moves, days_mask=None):
    d = daily if days_mask is None else daily[days_mask]
    b = base_daily if days_mask is None else base_daily[days_mask]
    delta = d - b
    mid = len(delta) // 2
    ud = BS.up_down_split(delta, moves)
    return {'book': name, 'net': round(float(d.sum()), 2), 'b0_net': round(float(b.sum()), 2), 'delta': round(float(delta.sum()), 2),
            'h1': round(float(delta.iloc[:mid].sum()), 2), 'h2': round(float(delta.iloc[mid:].sum()), 2),
            'drop_best_day': round(float(delta.sum() - delta.max()), 2) if len(delta) else 0.0,
            'trades': taken, 'max_dd': round(dd, 2), 'days': int(len(d)),
            'up_down_delta': ud, 'passes_both_directions': BS.passes_both_directions(ud)}


def main():
    if '--look-id' not in sys.argv:
        sys.exit('refusing: log the research look first (hr-023) and pass --look-id')
    look_id = int(sys.argv[sys.argv.index('--look-id') + 1])
    C = J146.build_live_like_context(WINDOW_END)
    f, days = C['fires'], C['all_days']
    # the tournament's environment columns (same producers as tournament.build)
    if 'vix1d_high_latest' not in f.columns:
        f['vix1d_high_latest'] = T.vix1d_high_latest_by_session(f['eff_session_date'])
    ctx = SCL.load_causal_tables(forward_cutoff=SCL.FORWARD_CUTOFF)
    moves = BS.nq_session_moves(ctx['bars_by_day'])
    p2v1, p2v2 = T.load_p2_skip_set(version='v1'), T.load_p2_skip_set(version='v2')
    q = json.load(open(T.QUEUE_PATH))
    champ = dict(T.DEFAULT_CHAMPION_SPEC)

    b0_gate, b0_skip, b0_off = spec_gate(C, champ, p2v1, p2v2)
    base_daily, base_taken, base_dd = book(C, b0_gate, b0_skip if b0_skip.any() else None, b0_off)
    assert abs(base_daily.sum() - EXPECTED_B0) < 0.01, f'B0 via the shared gate {base_daily.sum():.2f} != verified {EXPECTED_B0}'
    out = {'look_id': look_id, 'window': f'{days[0]}..{days[-1]}', 'b0': {'net': round(float(base_daily.sum()), 2), 'trades': base_taken, 'max_dd': round(base_dd, 2),
                                                                       'up_down': BS.up_down_split(base_daily, moves)}, 'books': []}

    b1 = {**champ, 'id': 'b1_zero_tuition', 'day_switch': 's2_zero_tuition', 'prop_risk_limit': None}
    entries = [('B1 zero-tuition (benchmark)', b1)]
    for slot, cfg in q['default_slots'].items():
        entries.append((f'{slot} {cfg["name"]}', T.build_challenger_book_spec(champ, cfg)))
    for cfg in q.get('queue', []):
        entries.append((f'QUEUED {cfg["name"] if "name" in cfg else cfg["id"]}', T.build_challenger_book_spec(champ, cfg)))
    for name, spec in entries:
        if (spec.get('signal_skip') or {}).get('model') == 'p2_gbm_v2' and not p2v2:
            # J162 should-fix: an empty v2 skip set means the v2 replay parquet is missing, not 'no skips' (silent dead end)
            out['books'].append({'book': name, 'not_rescorable': 'Phase-2 v2 skip set empty: scratch/fire_sim/signal_skip_oos_rows_v2.parquet missing'})
            continue
        if spec.get('refire_cooldown'):
            out['books'].append({'book': name, 'not_rescorable': 'refire cooldown has no verified-engine equivalent (intraday per-unit state)'})
            continue
        gate, skip, use_off = spec_gate(C, spec, p2v1, p2v2)
        daily, taken, dd = book(C, gate, skip if skip.any() else None, use_off)
        out['books'].append(summarize(name, daily, base_daily, taken, dd, moves))
        print(json.dumps(out['books'][-1]), flush=True)

    # Engine B-ML GBM v2: its day map replaces the day switch on its out-of-sample days
    import engine_b_ml as EB
    sources = EB.load_macro_sources(bar_start=EB.BACKFILL_MIN, bar_end='2026-12-01')
    fires_eb = EB.prepare_all_fires(window_end=WINDOW_END)
    panel = EB.build_unit_day_panel(fires_eb, sources)
    oos_v2, _ = EB.run_walk_forward(panel, warmup_sessions=EB.WARMUP_SESSIONS, feature_cols=EB.FEATURE_COLS_V2)
    on_map = {(r.unit_dir, str(r.eff_session_date)): bool(r.gbm_on) for r in oos_v2.itertuples()}
    oos_days = sorted(set(str(x) for x in oos_v2['eff_session_date']))
    daily, taken, dd = book(C, ml_day_gate(C, on_map, oos_days), None, True)
    mask = pd.Series([d in set(oos_days) for d in days], index=days)
    out['books'].append(summarize('Engine B-ML GBM v2 (day switch replaced on its OOS days)', daily, base_daily, taken, dd, moves, days_mask=mask.values))
    print(json.dumps(out['books'][-1]), flush=True)

    path = os.path.join(HERE, '..', '..', 'reports', 'tournament_rescore_verified_2026-11-29.json')
    json.dump(out, open(os.path.abspath(path), 'w'), indent=2, default=str)
    print('wrote', os.path.abspath(path))


if __name__ == '__main__':
    main()
