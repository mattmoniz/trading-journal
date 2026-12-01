"""v3 DRY round-2 PROBE (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md 7 D / 7 E): which of the two allowed round-2 changes would help, judged
on round 1's SYNTHETIC runs (shuffled / planted NQ labels; no real outcome statistic). No model is retrained: round 1's saved out-of-sample
scores are re-fired under each option and re-scored with v3's own evaluate(). Thresholds are recomputed from the test rows only (each fold's
first weeks lack the warm-up rows), so every option, including the round-1 rule itself ('current'), is scored the same approximate way.
Options (7 E): raw_s = v2's raw |s| threshold; demean = s minus the running mean of s over the events of the previous 1,380 TRADED minutes
(stitched-bar positions, excluding the event itself), then v3's market-state threshold. The chosen option is written into the prereg BEFORE
round 2 runs on fresh seeds.
Usage: scratch/.venv/bin/python scripts/stat_model/v3_round2_probe.py"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import train_v3 as V3  # noqa: E402
V = V3.V


def demean(P, pos):
    """s minus the mean s of earlier events whose bar position is within the previous 1,380 traded minutes (causal)."""
    P = P.sort_values('decision_ts').reset_index(drop=True)
    p = pos.reindex(P.eid).to_numpy()
    cs = np.concatenate([[0.0], np.cumsum(P.s.to_numpy())])
    lo = np.searchsorted(p, p - 1380, side='left')
    i = np.arange(len(P))
    n = i - lo
    m = np.where(n > 0, (cs[i] - cs[lo]) / np.maximum(n, 1), 0.0)
    return P.assign(s=P.s.to_numpy() - m)


def refire(P, F, option, pos):
    Q = demean(P, pos) if option == 'demean' else P.sort_values('decision_ts').reset_index(drop=True)
    V3.STATE['arm'] = 'raw_s' if option == 'raw_s' else 'full'
    parts = []
    sessions = np.array(sorted(F.trade_date.unique()))
    for f, g in Q.groupby('fold'):
        g = g.copy()
        g['is_test'] = True
        g['thr'] = V3.ms_threshold(g, sessions)
        parts.append(g)
    V3.STATE['arm'] = 'full'
    return pd.concat(parts, ignore_index=True)


def main():
    ev, F = V3.load('NQ')
    st = pd.read_parquet(os.path.join(V.SM, 'stitched_1m_NQ.parquet'), columns=['close'])
    pos = pd.Series(np.searchsorted(st.index.values, pd.DatetimeIndex(ev.bar_ts).values), index=ev.eid.values)
    L0 = V3.load_labels('NQ', ev, V.adr_cost(ev))
    V3.STATE['rv'] = F.set_index('eid').rv_60
    V3.STATE['rvF'] = F[['trade_date', 'rv_60']]
    out = {}
    for kind, plant, rule, seed in V3.DRY_PLAN:
        if kind == 'plant05':
            continue
        tag = f'NQ_dry_{kind}_s{seed}'
        P = pd.read_parquet(os.path.join(V3.OUT, f'v3_preds_{tag}.parquet'))
        L = V3.shuffle_within_hour(L0, F, plant, rule, seed)
        for opt in ('current', 'raw_s', 'demean'):
            Q = refire(P, F, opt, pos)
            _, r = V3.evaluate(Q, L, F, V.fire(Q, L))
            out[f'{tag}|{opt}'] = dict(kind=kind, opt=opt, PASS=r['PASS_allhours'], p_gateA=r['p_gateA'], p_gateB=r['p_gateB'], ic=r['ic_hour'],
                                       gain=r['gain_fwd'], trades=r['summary']['trades'], ic_fresh=r['ic_hour_fresh'], gain_fresh=r['gain_fwd_fresh'])
            print(tag, opt, {k: round(v, 4) if isinstance(v, float) else v for k, v in out[f'{tag}|{opt}'].items() if k in ('PASS', 'p_gateA', 'p_gateB', 'gain', 'trades')}, flush=True)
    summ = {}
    for opt in ('current', 'raw_s', 'demean'):
        for kind in ('shuffle', 'plant', 'slowplant'):
            xs = [v for v in out.values() if v['opt'] == opt and v['kind'] == kind]
            summ[f'{opt}|{kind}'] = dict(passes=sum(x['PASS'] for x in xs), n=len(xs), mean_gain=float(np.mean([x['gain'] for x in xs])),
                                         mean_ic=float(np.mean([x['ic'] for x in xs])))
    json.dump(dict(runs=out, summary=summ), open(os.path.join(V3.OUT, 'round2_probe.json'), 'w'), indent=1, default=float)
    print(json.dumps(summ, indent=1))


if __name__ == '__main__':
    main()
