#!/usr/bin/env python3
"""Sealed confirmation of the OVN profit lock (docs/PROFIT_CAPTURE_PREREG_20261127.md Amendment 4).

Two separate commands (cv-111, never chained):
  --explore-check            run the exact sealed pipeline on the EXPLORE nights (J119's 65 non-sealed nights);
                             must reproduce J138's primary cell (k=1.5, f=0.75) delta +3256.5.
  --sealed --look-id N       the ONE sealed look, after spendSealedLook() returned id N
                             (family long_hold_profit_lock_sealed_20261127, window 2025-05-17..2026-06-14).
Reuses (hr-022): ovn_orderflow_full_review (J119 rule, now with sealed_confirm mode), profit_capture
(simulate_timed_profit_lock, run_part_b_population incl. the random post-trigger exit placebo, ADR20 map).
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ovn_orderflow_full_review as O  # noqa: E402
import profit_capture as PC  # noqa: E402

PRIMARY = ('k=1.5_f=0.75', 1.5, 0.75)
SECONDARY = (('k=1.5_f=0.5', 1.5, 0.50), ('k=2.0_f=0.75', 2.0, 0.75))
EXPECTED_EXPLORE_PRIMARY_DELTA = 3256.5
MIN_TRIGGERED = 5


def specs_from(rec):
    out = []
    for r in rec.itertuples():
        side = int(r.dir_sign)
        out.append({
            'session_date': str(r.eff_session_date), 'eff_d': str(r.eff_session_date),
            't_dec': 6.0 * 3600.0, 't_close': 20.5 * 3600.0, 'side': side,
            'entry_lo': -1e9, 'entry_hi': 1e9, 'entry_px_raw': float(r.entry_px),
            'stop': float(r.entry_px) + side * PC.FILLS.TICK - side * O.STOP_PTS_CALIBRATED,
            'delay_s': 0.0, 'rth': False, 'risk_pts': O.STOP_PTS_CALIBRATED, 'era': str(r.era),
        })
    return out


def per_trade(specs, k, f):
    band = PC.FILLS.live_band(0.0)
    rows = []
    for s in specs:
        t = PC.store.load_session(s['session_date'], 'NQ')
        if t is None or len(t) == 0:
            rows.append({'date': s['eff_d'], 'missing_ticks': True})
            continue
        sec, px = t['sec'].values, t['price'].values
        b = PC.simulate_timed_profit_lock(sec, px, s['t_dec'], s['t_close'], s['side'], -1e9, 1e9, s['stop'], band, rth=False, mode='BASELINE')
        L = PC.simulate_timed_profit_lock(sec, px, s['t_dec'], s['t_close'], s['side'], -1e9, 1e9, s['stop'], band, rth=False,
                                          mode='TRAIL_LOCK', trigger_pts=k * s['risk_pts'], lock_frac=f, risk_pts=s['risk_pts'])
        rows.append({'date': s['eff_d'], 'side': 'LONG' if s['side'] == 1 else 'SHORT', 'filled': bool(b['filled']),
                     'hold': round(float(b['dollars']), 2) if b['filled'] else None,
                     'lock': round(float(L['dollars']), 2) if L['filled'] else None,
                     'triggered': bool(L.get('triggered')), 'outcome': str(L.get('outcome'))})
    return rows


def main():
    sealed = '--sealed' in sys.argv
    if sealed:
        if '--look-id' not in sys.argv:
            sys.exit('refusing: --sealed needs --look-id from spendSealedLook() (hr-023)')
        look_id = int(sys.argv[sys.argv.index('--look-id') + 1])
        ctx = O.load_causal_context_tables(sealed_confirm=True)
        rec = O.reconstruct_non_sealed_ovn_orderflow(ctx, None, sealed_confirm=True)
        label = 'SEALED_2025-05-17..2026-06-14'
    elif '--explore-check' in sys.argv:
        look_id = None
        ctx = O.load_causal_context_tables()
        rec = O.reconstruct_non_sealed_ovn_orderflow(ctx, O.build_causal_lookup_maps(ctx))
        label = 'EXPLORE_J119_65'
    else:
        sys.exit('usage: --explore-check | --sealed --look-id N')
    adr_map = PC.compute_causal_adr20_map(ctx['bars'])
    specs = specs_from(rec)
    print(f'{label}: nights {len(specs)}', flush=True)
    res = PC.run_part_b_population(label, specs, adr_map, sorted(adr_map.keys()), run_placebos=True)
    cells = {c['rule']: c for c in res['cells']}
    prim = cells[PRIMARY[0]]
    trades = per_trade(specs, PRIMARY[1], PRIMARY[2])
    n_trig = int(prim['n_triggered'])
    if n_trig < MIN_TRIGGERED:
        verdict = 'INCONCLUSIVE'
    else:
        verdict = 'PASS' if (prim['delta_total'] > 0 and prim['p_rand_post_trigger'] is not None and prim['p_rand_post_trigger'] <= 0.10) else 'FAIL'
    deltas = [t['lock'] - t['hold'] for t in trades if t.get('hold') is not None and t.get('lock') is not None]
    jk = round(sum(deltas) - max(deltas), 2) if deltas else None
    out = {'label': label, 'look_id': look_id, 'nights': len(specs), 'primary': prim,
           'secondary': {r: cells.get(r) for r, _, _ in SECONDARY}, 'dir_placebo': res.get('dir_placebo'),
           'jackknife_drop_best_trade': jk, 'verdict': verdict if sealed else None, 'per_trade': trades}
    path = os.path.join(os.path.dirname(HERE), '..', 'reports', f"ovn_lock_{'sealed' if sealed else 'explore_check'}_2026-11-27.json")
    with open(os.path.abspath(path), 'w') as fh:
        json.dump(out, fh, indent=2, default=str)
    print(json.dumps({k: out[k] for k in ('label', 'nights', 'jackknife_drop_best_trade', 'verdict')}))
    print('PRIMARY', {k: prim[k] for k in ('n_filled', 'n_triggered', 'base_total', 'lock_total', 'delta_total', 'p_rand_post_trigger')})
    for r, _, _ in SECONDARY:
        c = cells.get(r)
        if c:
            print('SECONDARY', r, {k: c[k] for k in ('n_triggered', 'delta_total', 'p_rand_post_trigger')})
    if not sealed:
        ok = abs(prim['delta_total'] - EXPECTED_EXPLORE_PRIMARY_DELTA) < 0.01
        print('EXPLORE CHECK', 'PASS' if ok else f"FAIL (got {prim['delta_total']}, expected {EXPECTED_EXPLORE_PRIMARY_DELTA})")
        sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
