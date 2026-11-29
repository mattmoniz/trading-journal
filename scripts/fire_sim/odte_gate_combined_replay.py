#!/usr/bin/env python3
"""ODTE_ORB only in EXPANSION on the COMBINED B0 live-like book (hr-073, docs/TRADE_PREVENTION_REGISTER.md), 2026-11-29.
Same verified engine as the card (j146 run_live_like_book; unified_account.build): every live gate (S2 day switch,
off-for-the-day, $1k DLL, no opposite stacking, OVN lock, L1 Globex expansion-fade gate) with and without the ODTE gate
(setup_capture_arming.live_odte_gate_stand_down). Reports book delta, ODTE fires by regime, knock-on (fires whose decision
changed other than the stood-down ODTE ones), halves, up/down days (E1). Logs ONE explore look first (hr-023)."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
WINDOW_END = '2026-11-28'


def log_look():
    payload = {'family': 'odte_expansion_only_20261129', 'dataWindow': f'2026-07-09..{WINDOW_END} fire_sim universe (forward included)',
               'kind': 'EXPLORE', 'tests': 1, 'label': 'ODTE regime gate on the combined B0 live-like book (hr-073) before going live',
               'script': 'scripts/fire_sim/odte_gate_combined_replay.py', 'prereg': 'docs/ODTE_EXPANSION_ONLY_PREREG_20261129.md'}
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def main():
    look = log_look()
    import switch_day_replay as SD
    import first_two_tell as FT
    import ovn_orderflow_full_review as OVN
    import j146_ovn_combined_replay as J146
    import setup_capture_landing as SCL
    import setup_capture_arming as SCA
    import beta_split as BS
    SD.WINDOW_END = WINDOW_END
    FT.WINDOW_END = WINDOW_END
    fires, all_days, us, bm, scm = OVN.load_fire_sim_universe(window_end=WINDOW_END, allow_forward=True)
    C = J146.live_like_context_from_universe({'fires': fires, 'all_days': all_days, 'us': us, 'bm': bm, 'scm': scm})
    fires = C['fires']
    ctx = SCL.load_causal_tables(forward_cutoff=None)
    ds = pd.DataFrame({'eff_session_date': sorted(fires['eff_session_date'].astype(str).unique()),
                       't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
    tagged = SCA.tag_fires_causal(fires, ctx, ds)
    l1 = SCA.live_l1_gate_stand_down(tagged)
    od = SCA.live_odte_gate_stand_down(tagged)
    base = J146.run_live_like_book(C, stand_down_mask=l1, stand_down_reason='GUARD_EXPANSION_FADE')
    reasons = np.where(od, 'GUARD_ODTE_BALANCE', 'GUARD_EXPANSION_FADE').astype(object)
    gated = J146.run_live_like_book(C, stand_down_mask=l1 | od, stand_down_reason=reasons)

    def pnl(a):
        return np.where(np.asarray(a['taken'], bool), np.asarray(a['eff_pnl'], float), 0.0)
    pb, pg = pnl(base), pnl(gated)
    d = pd.DataFrame({'date': fires['eff_session_date'].astype(str).values, 'setup': fires['setup_type'].astype(str).values,
                      'reg': tagged['va_ib_regime'].astype(str).values, 'pb': pb, 'pg': pg,
                      'tb': np.asarray(base['taken'], bool), 'tg': np.asarray(gated['taken'], bool), 'od': od})
    odte = d[d.setup.str.startswith('ODTE_ORB_')]
    by_reg = odte.groupby('reg').agg(n=('pb', 'size'), taken_b0=('tb', 'sum'), pnl_b0=('pb', 'sum')).reset_index().to_dict('records')
    days = sorted(d.date.unique())
    half = days[len(days) // 2]
    moves = BS.nq_session_moves(ctx['bars_by_day'])
    d['up'] = d.date.map(lambda x: (moves.get(x) or 0) > 0)
    knock = d[(~d.od) & ((d.tb != d.tg) | (np.abs(d.pb - d.pg) > 1e-9))]
    out = {
        'look_id': look, 'window': f'{days[0]}..{days[-1]}', 'days': len(days),
        'b0_live_now': round(float(pb.sum()), 2), 'b0_with_odte_gate': round(float(pg.sum()), 2), 'delta': round(float(pg.sum() - pb.sum()), 2),
        'odte_by_regime': [{k: (round(float(v), 2) if isinstance(v, (float, np.floating)) else (int(v) if isinstance(v, (np.integer,)) else v)) for k, v in r.items()} for r in by_reg],
        'stood_down_odte': int(od.sum()), 'stood_down_odte_that_b0_took': int((d.od & d.tb).sum()),
        'delta_H1': round(float((d[d.date < half].pg - d[d.date < half].pb).sum()), 2),
        'delta_H2': round(float((d[d.date >= half].pg - d[d.date >= half].pb).sum()), 2),
        'delta_up_days': round(float((d[d.up].pg - d[d.up].pb).sum()), 2),
        'delta_down_days': round(float((d[~d.up].pg - d[~d.up].pb).sum()), 2),
        'knock_on_fires': int(len(knock)), 'knock_on_pnl': round(float((knock.pg - knock.pb).sum()), 2),
    }
    os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
    with open(os.path.join(ROOT, 'reports', 'odte_gate_combined_replay_2026-11-29.json'), 'w') as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
