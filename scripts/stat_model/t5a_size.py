"""T5A: the move-size forecast on ALL-HOURS events (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md section 5 + 7 C; register row 237).
Same target, baselines and criteria as T5 (next_tests/t5_size.py: target = log next-120-min range / ADR20; STRONG baseline OLS; LightGBM nested on
the inputs + x1, x2; walk-forward folds; training only on windows that ended before the fold start), with v3's events and frozen 149 inputs.
PRIMARY (Holm with v3, m = 2): DM-HAC (lag 20) p on the FRESH DAY-SESSION events only (session tag RTH, i.e. never v2's Globex population, whose
size was already read by T5, look 677) with a full 120-minute window. PASS = that p plus T5's criteria (>= 2 percent MSE reduction, >= 0.01 IC
gain, both calendar halves) on those events. Reported: all-hours and Globex-population blocks.
Usage: scratch/.venv/bin/python scripts/stat_model/t5a_size.py --root ES|NQ [--selftest SEED]  (selftest: target permuted, no look)"""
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
import t5_size as T5  # noqa: E402  (the ONE target / dm / block implementation)
V = V3.V


def strong_design(D, phase_levels=None):
    """Build REFERENCE (intercept, x1, x2) and STRONG (REFERENCE + rv/range/vix/rel_120/phase) design matrices."""
    lg = lambda x: np.log(np.maximum(np.asarray(x, float), 1e-6))
    rel = np.zeros(len(D), bool)
    for c in ('min_to_cpi', 'min_to_nfp', 'min_to_fomc'):
        rel |= ((D[c] >= 0) & (D[c] <= 120)).to_numpy()
    cats = sorted(D.phase.astype(int).unique().tolist()) if phase_levels is None else list(phase_levels)
    ph = pd.get_dummies(pd.Categorical(D.phase.astype(int), categories=cats), prefix='ph', drop_first=True).to_numpy(float)
    XREF = np.column_stack([np.ones(len(D)), D.x1, D.x2])
    XSTRONG = np.column_stack([XREF, lg(D.rv_15), lg(D.rv_60), lg(D.range_sess_adr), lg(D.vix), rel.astype(float), ph])
    strong_cols = ['intercept', 'x1', 'x2', 'log_rv_15', 'log_rv_60', 'log_range_sess_adr', 'log_vix', 'rel_120'] + [f'ph_{k}' for k in cats[1:]]
    return XREF, XSTRONG, cats, strong_cols


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True, choices=['ES', 'NQ'])
    ap.add_argument('--selftest', type=int, default=None); a = ap.parse_args()
    if a.root == 'ES' and a.selftest is None:
        dp = os.path.join(V3.OUT, 'dry_round2.json') if os.path.exists(os.path.join(V3.OUT, 'dry_round2.json')) else os.path.join(V3.OUT, 'dry.json')
        d = json.load(open(dp)) if os.path.exists(dp) else {}
        fr = os.path.join(V3.OUT, 'fire_rule.json')
        rule = json.load(open(fr))['rule'] if os.path.exists(fr) else 'ms_z'
        if not d.get('ACCEPT') or d.get('rule') != rule or not os.path.exists(os.path.join(V3.OUT, 't5a_selftest_ES.json')):
            sys.exit('T5A ES runs with the v3 ES look only: needs an ACCEPTED v3 DRY (matching fire_rule) and the ES permutation selftest first')
    ev, F = V3.load(a.root)
    cols = V3.columns(F)
    if json.load(open(V3.feature_list_path(a.root)))['columns'] != cols:
        sys.exit('v3 columns differ from the frozen list')
    look = None
    if a.selftest is None:
        look = V3.log_look(a.root, 'T5A size forecast (next-120-min range / ADR20) vs strong baseline', 1 if a.root == 'ES' else 0, script='scripts/stat_model/t5a_size.py')
    Y = T5.build_targets(a.root, ev)
    D = F.merge(Y, on='eid', how='inner')
    ok = np.isfinite(D.y) & np.isfinite(D.x1) & np.isfinite(D.x2)
    print(a.root, 'events', len(F), 'with target + baseline inputs', int(ok.sum()), flush=True)
    D = D[ok].reset_index(drop=True)
    if a.selftest is not None:
        D['y'] = np.random.default_rng(a.selftest).permutation(D.y.to_numpy())
    import lightgbm as lgb
    XREF, XSTRONG, _, _ = strong_design(D)
    sessions = np.array(sorted(F.trade_date.unique()))
    parts = []
    for name, s0, e0 in V.folds():
        i_s = int(np.searchsorted(sessions, np.datetime64(s0), side='left'))
        if i_s == 0:
            continue
        emb = sessions[i_s - 1]
        s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
        tr = ((D.trade_date < emb) & (D.t_end_us < s_us)).to_numpy()
        te = ((D.trade_date >= s0) & (D.trade_date <= e0)).to_numpy()
        if not te.any():
            continue
        mcols = cols + ['x1', 'x2']
        m = lgb.LGBMRegressor(**V.LGB).fit(D.loc[tr, mcols], D.y[tr])
        Q = D.loc[te, ['eid', 'trade_date', 'y', 'session', 'v2pop']].copy()
        Q['pred_model'] = m.predict(D.loc[te, mcols])
        for nm, XB in (('pred_ref', XREF), ('pred_base', XSTRONG)):
            beta = np.linalg.lstsq(XB[tr], D.y[tr].to_numpy(), rcond=None)[0]
            Q[nm] = XB[te] @ beta
        Q['fold'] = name
        parts.append(Q)
        print(f'  fold {name}: train {int(tr.sum())}, test {int(te.sum())}', flush=True)
    Q = pd.concat(parts, ignore_index=True)
    Q['se_model'], Q['se_base'], Q['se_ref'] = (Q.y - Q.pred_model) ** 2, (Q.y - Q.pred_base) ** 2, (Q.y - Q.pred_ref) ** 2
    Q['gain'] = Q.se_base - Q.se_model
    fresh_day = Q[(Q.session == 'RTH') & ~Q.v2pop.astype(bool)]

    def scored(q):
        d0 = pd.to_datetime(q.trade_date)
        halves = {h: T5.block(q[m_]) for h, m_ in (('2020_2022', d0 < '2023-01-01'), ('2023_2026', d0 >= '2023-01-01'))}
        allb = T5.block(q)
        crit = dict(rel_mse_ge_2pct=all(h['rel_mse_reduction'] >= 0.02 for h in [allb] + list(halves.values())),
                    ic_gain_ge_001=all(h['ic_gain'] >= 0.01 for h in [allb] + list(halves.values())))
        return dict(primary=T5.dm(q), all=allb, halves=halves, criteria=crit)
    res = dict(look=look, root=a.root, prereg=V3.PREREG, events=len(Q), fresh_day_events=len(fresh_day), **scored(fresh_day),
               all_hours=scored(Q), globex_v2pop=scored(Q[Q.v2pop.astype(bool)]),
               by_fold_fresh_day={k: T5.block(g) for k, g in fresh_day.groupby('fold')})
    res['PASS'] = bool(res['primary']['p'] < 0.10 and all(res['criteria'].values()))       # Holm-adjusted in the v3 family step
    os.makedirs(V3.OUT, exist_ok=True)
    p = os.path.join(V3.OUT, f't5a_size_{a.root}.json' if a.selftest is None else f't5a_selftest_{a.root}.json')
    if a.selftest is None:
        Q.to_parquet(os.path.join(V3.OUT, f't5a_preds_{a.root}.parquet'), index=False)
    json.dump(res, open(p, 'w'), indent=1, default=float)
    print('wrote', p, 'look', look, '| fresh-day primary', {k: round(v, 4) for k, v in res['primary'].items()})


if __name__ == '__main__':
    main()
