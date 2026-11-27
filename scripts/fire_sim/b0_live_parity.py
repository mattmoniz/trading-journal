"""B0 Champion <-> live Sim1 parity for the 2026-11-27 live change (user go: "Yes do the lock", "Yea build it").

Live Sim1 since 2026-11-27 15:53 ET:
  - OVERNIGHT_ORDERFLOW_LONG is demoted (SIM1_STEPDOWN, user removal 2026-11-23) -> tournament.is_demoted_setup().
  - OVERNIGHT_ORDERFLOW_SHORT trades with the profit lock (server/services/sierraChart/ovnProfitLock.js):
    trigger = open profit >= 1.5 x planned risk (risk floor 10 pt), lock = 75% of the peak open profit,
    floor-preserving ratchet, causal 1-min checkpoints.
This module replaces the simulated outcome (y / dollars_LIVE / exit_abs) of filled OVERNIGHT_ORDERFLOW_SHORT fires with
the same rule simulated by the verified tick engine (profit_capture.simulate_timed_profit_lock, J138; hr-022), so
simulate_book's DLL / off-for-the-day cascades see the locked exits. Applied to the WHOLE replay window like the other
parity rules (VACUUM_EXP demoted): the replay before 2026-11-27 is a what-if of today's live rules.
A fire is only changed when the BASELINE re-simulation reproduces its stored dollars_LIVE (within $0.01); otherwise it
is left as is and reported (never silently mixed engines).
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import profit_capture as PC  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import switch_day_replay as SD  # noqa: E402

GEOM_COLS = ['id', 'is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level']

OVN_LOCK_TRIGGER_R = 1.5   # live ovnProfitLock.js
OVN_LOCK_FRAC = 0.75       # live ovnProfitLock.js
OVN_LOCK_MIN_RISK_PTS = 10.0
OVN_LOCK_PREFIX = 'OVERNIGHT_ORDERFLOW_SHORT'


def apply_ovn_profit_lock(fires):
    """Return (fires_copy, report). fires must carry the fire_sim columns used by PC.build_firesim_timed_specs."""
    f = fires.copy()
    mask = (f['setup_type'].astype(str).str.startswith(OVN_LOCK_PREFIX)
            & (f['sim_exit_model'].astype(str) == 'TIMED_STOP_EXPIRY')
            & (f['filled_LIVE'].fillna(False).astype(bool)))
    sub = f[mask]
    # Trade geometry the spec builder needs (same join as flip_and_stale_exit.load_j110_dataset, hr-022); only on these rows.
    if len(sub) and any(c not in sub.columns for c in GEOM_COLS[1:]):
        geom = pd.read_parquet(SD.resolve_data_path('scratch/fire_sim/fires.parquet'), columns=GEOM_COLS)
        keep = [c for c in sub.columns if c not in GEOM_COLS[1:]]
        sub = sub[keep].reset_index().merge(geom, on='id', how='left').set_index('index')
    report = {'n_candidates': int(len(sub)), 'changed': [], 'unchanged': 0, 'parity_mismatch': [], 'missing_ticks': []}
    if len(sub) == 0:
        return f, report
    specs = PC.build_firesim_timed_specs(sub)
    for sp in specs:
        idx = sp['fire_idx']
        t = PC.store.load_session(sp['session_date'], 'NQ')
        if t is None or len(t) == 0:
            report['missing_ticks'].append(sp['fire_id'])
            continue
        sec, px = t['sec'].values, t['price'].values
        band = PC.FILLS.live_band(sp['delay_s'])
        common = (sec, px, sp['t_dec'], sp['t_close'], sp['side'], sp['entry_lo'], sp['entry_hi'], sp['stop'], band)
        base = PC.simulate_timed_profit_lock(*common, rth=sp['rth'], contracts=1, mode='BASELINE')
        stored = float(f.at[idx, 'dollars_LIVE']) if pd.notna(f.at[idx, 'dollars_LIVE']) else None
        if not base.get('filled') or stored is None or abs(float(base['dollars']) - stored) > 0.01:
            report['parity_mismatch'].append({'id': sp['fire_id'], 'stored': stored, 'resim': base.get('dollars')})
            continue
        risk = max(float(sp['risk_pts']), OVN_LOCK_MIN_RISK_PTS)
        lock = PC.simulate_timed_profit_lock(*common, rth=sp['rth'], contracts=1, mode='TRAIL_LOCK',
                                             trigger_pts=OVN_LOCK_TRIGGER_R * risk, lock_frac=OVN_LOCK_FRAC, risk_pts=risk)
        if not lock.get('triggered') or abs(float(lock['dollars']) - stored) < 0.005:
            report['unchanged'] += 1
            continue
        open_us = PC.store.session_open_utc_us(sp['session_date'])
        new_exit = pd.Timestamp(FSE.sec_to_et_ns(open_us, float(lock['t_exit'])))
        f.at[idx, 'dollars_LIVE'] = float(lock['dollars'])
        if 'y' in f.columns:
            f.at[idx, 'y'] = float(lock['dollars'])
        if 'exit_abs' in f.columns:
            f.at[idx, 'exit_abs'] = new_exit
        report['changed'].append({'id': sp['fire_id'], 'date': sp['eff_d'], 'hold': round(stored, 2),
                                  'lock': round(float(lock['dollars']), 2), 'delta': round(float(lock['dollars']) - stored, 2),
                                  'exit': str(new_exit)})
    report['delta_total'] = round(sum(c['delta'] for c in report['changed']), 2)
    return f, report
