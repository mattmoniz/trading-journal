"""Row 278: fill-delay curve of the stat models' already-scored trades (prereg docs/FILL_DELAY_CURVE_PREREG_20261204.md; family
stat_fill_delay_20261204). Spent data only. Every trade is re-simulated with labels_v2.label_session (the exact label code, hr-022) with only
the entry delay changed; the 15 s row must reproduce the stored R_REALISTIC (original cost formula) before anything else is reported.
Usage: python3 scripts/stat_model/fill_delay_curve.py --run --user-go "<words>" [--workers 4]"""
import argparse
import json
import os
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import labels as LB  # noqa: E402
import labels_v2 as LV  # noqa: E402
import train_v2 as V2  # noqa: E402  (adr_cost, W, POINT_USD)
from labels import fills  # noqa: E402
import validate as VAL  # noqa: E402

FAMILY = 'stat_fill_delay_20261204'
PREREG = 'docs/FILL_DELAY_CURVE_PREREG_20261204.md'
OUTD = os.path.join(ROOT, 'scratch', 'stat_model', 'fill_delay')
DELAYS = (2, 5, 15, 30, 60, 90)
LV.GROSS = {f'D{d}': fills.Band(f'D{d}_GROSS', float(d), 0, 0, fills.REALISTIC.through_ticks) for d in DELAYS}   # gross, REALISTIC through
LUCID_FEE_RT = 1.0                                   # evaluate.instrument(root, 'PROP') fee, $ per round trip (MES and MNQ)
SETS = {'P_v2_ES_GLOBEX': ('ES', 'v2_trades_ES_skill.parquet', 'GLOBEX'),
        'S1_v3_ES_ALL': ('ES', os.path.join('v3', 'v3_trades_ES_skill_full.parquet'), 'ALL'),
        'S2_v3_NQ_ALL': ('NQ', os.path.join('v3', 'v3_trades_NQ_describe_full.parquet'), 'ALL')}


def simulate(name, workers):
    root, f, session = SETS[name]
    T = pd.read_parquet(os.path.join(LB.SM, f))
    ev = pd.read_parquet(os.path.join(LB.SM, f'events_{root}.parquet'))
    ev['eid'] = np.arange(len(ev))
    adr_c = V2.adr_cost(ev)
    E = ev.set_index('eid').loc[T.eid.unique(), ['decision_ts', 'adr20', 'trade_date']].reset_index()
    E['d'] = pd.to_datetime(E.trade_date).dt.strftime('%Y-%m-%d')
    shape = {'w': V2.W, 'h': 120, 'session': session, 'sym': root}
    rows = []
    with Pool(workers) as pool:
        for d, rr in pool.imap_unordered(LV.label_session, [(d, g, shape) for d, g in E.groupby('d')], chunksize=4):
            if rr:
                rows.extend(rr)
    cols = ['eid', 'side', 'band', 'outcome', 'gross_pts', 't_entry_us', 't_exit_us', 'mfe_pts', 'mae_pts'] + \
        (['rth_entry', 'rth_exit', 'cap_us'] if session == 'ALL' else [])
    L = pd.DataFrame(rows, columns=cols)
    L = L.merge(T[['eid', 'side', 'trade_date', 'R_REALISTIC']], on=['eid', 'side'], how='inner')     # the trade's own side only
    L = L.merge(E[['eid', 'adr20']], on='eid', how='left')
    L['R_gross'] = L.gross_pts.astype(float) / (V2.W * L.adr20)
    usd = V2.POINT_USD[root]
    rth_e = L.rth_entry.to_numpy(bool) if session == 'ALL' else np.zeros(len(L), bool)
    rth_x = L.rth_exit.to_numpy(bool) if session == 'ALL' else np.zeros(len(L), bool)
    tgt = (L.outcome == 'TARGET_HIT').to_numpy()
    rb = fills.REALISTIC
    c_orig = np.where(rth_e, rb.slip(True), rb.slip(False)) + np.where(tgt, 0.0, np.where(rth_x, rb.slip(True), rb.slip(False))) \
        + fills.COMMISSION_RT / usd                                    # = labels.cost_pts (v2) and train_v3.net_R (v3) at REALISTIC
    L['R_orig_cost'] = L.R_gross - c_orig / (V2.W * adr_c)
    c_lucid = fills.TICK + np.where(tgt, 0.0, fills.TICK) + LUCID_FEE_RT / usd   # 1 tick entry + 1 tick exit unless target + Lucid fee
    L['R_lucid'] = L.R_gross - c_lucid / (V2.W * adr_c)
    L['usd_lucid'] = (L.gross_pts.astype(float) - c_lucid) * usd
    return L, adr_c, len(T)


def summarize(L, n_trades, seed):
    out = {}
    for b in [f'D{d}' for d in DELAYS]:
        x = L[L.band == b]
        dx = x.groupby('trade_date').R_lucid.mean()
        out[b] = {'n': int(len(x)), 'coverage': round(len(x) / n_trades, 4), 'mean_R_gross': float(x.R_gross.mean()),
                  'mean_R_lucid': float(x.R_lucid.mean()), 'usd_per_trade': float(x.usd_lucid.mean()),
                  'p_boot_day_block5': VAL.stationary_boot_p(dx.to_numpy(float), mean_block=5, reps=10000, seed=seed),
                  'long_R_lucid': float(x[x.side == 1].R_lucid.mean()), 'short_R_lucid': float(x[x.side == -1].R_lucid.mean())}
    x5 = L[L.band == 'D5']
    out['by_year_D5'] = {int(k): round(float(v), 4) for k, v in x5.R_lucid.groupby(pd.to_datetime(x5.trade_date).dt.year).mean().items()}
    return out


def run(user_go, workers):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, 'result.json')
    if os.path.exists(out_p):
        sys.exit(f'already run ({out_p})')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    lk = dict(family=FAMILY, dataWindow='2019-12..2026-11 stat-model v2 ES Globex + v3 ES / NQ all-hours OOS trades (SPENT, re-simulated)',
              kind='EXPLORE', tests=1, label='Row 278: fill-delay curve 2/5/15/30/60/90 s of the stat models\' scored trades at the Lucid cost',
              script='scripts/stat_model/fill_delay_curve.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_go': user_go})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    res = {'look_id': json.loads(r.stdout.strip().splitlines()[-1])['id'], 'prereg': PREREG, 'sets': {}}
    for k, name in enumerate(SETS):
        L, adr_c, n = simulate(name, workers)
        x15 = L[L.band == 'D15']
        both = x15.R_REALISTIC.notna()
        diff = float(np.max(np.abs(x15.R_orig_cost[both] - x15.R_REALISTIC[both]))) if both.any() else np.inf
        res_par = {'stored_without_15s_row': int(n - len(x15)), 'rows_15s_without_stored': int((~both).sum())}
        print(json.dumps({'set': name, 'parity_15s_max_abs_diff': diff, 'n_trades': n, 'n_15s': int(len(x15)), **res_par}), flush=True)
        if not diff < 1e-6:
            json.dump({'STOP': 'parity failed', 'set': name, 'diff': diff}, open(os.path.join(OUTD, 'parity_fail.json'), 'w'))
            sys.exit(f'PARITY FAILED on {name}: {diff}')
        L.to_parquet(os.path.join(OUTD, f'{name}.parquet'), index=False)
        res['sets'][name] = {'adr_c': adr_c, 'n_trades': n, 'parity_15s_max_abs_diff': diff, **res_par, **summarize(L, n, 278_000 + k)}
    P, S1, S2 = (res['sets'][n]['D5'] for n in SETS)
    if P['mean_R_lucid'] > 0 and P['p_boot_day_block5'] <= 0.10 and S1['mean_R_lucid'] > 0 and S2['mean_R_lucid'] > 0:
        res['verdict'] = 'ALIVE'
    elif P['mean_R_lucid'] <= 0:
        res['verdict'] = 'DEAD'
    else:
        res['verdict'] = 'WEAK'
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', action='store_true'); ap.add_argument('--user-go', default=None); ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    if not a.run:
        ap.error('give --run --user-go "<words>"')
    run(a.user_go, a.workers)
