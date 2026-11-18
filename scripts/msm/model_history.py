"""Cumulative-P&L history of the already-read model tests, for the Monitor & Learning chart (user 2026-11-18: "compared to other metrics on a line chart").
Reads ONLY results already read in their counted looks (H60 scale-free look 414, Head 3 DEV look 420); prints no new statistic; logs one tests=0 EXPLORE look.
Blind forward tests (H60 watch log, U1, Sim1 forward test) are NOT included. Output: public/model_history.json (daily cumulative REALISTIC $ per line)."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, eval_head2 as E2
ROOT = store.ROOT

def cum(df, col):
    d = df.groupby('date')[col].sum().sort_index()
    return [{'date': k, 'v': round(float(v), 2)} for k, v in d.cumsum().items()]

def h60():
    o = pd.read_parquet(os.path.join(ROOT, 'scratch/msm/head2/oof_stage2_scalefree_H60_k3.parquet'))
    lab = pd.read_parquet(os.path.join(ROOT, 'scratch/msm/head2/labels_h2_rth.parquet'), columns=['date', 'dec_sec', 'kind', 'd_R60_3L', 'd_R60_3S'])
    D = o.merge(lab[lab.kind == 'CUSUM'], on=['date', 'dec_sec']).dropna(subset=['d_R60_3L', 'd_R60_3S']).sort_values(['date', 'dec_sec']).reset_index(drop=True)
    out, lines = pd.DataFrame({'date': D.date}), {}
    names = {'wf_M_full_sf': 'Full model (scale-free)', 'wf_M_mom': 'Momentum only', 'wf_M_flow_es_sf': 'Full model without volume profile'}
    evald = None
    for col, nm in names.items():
        p = D[col].values.astype(float); th = E2.thresholds(D, p); side = E2.fires(D, p, th)
        out[nm] = np.where(side > 0, D.d_R60_3L, np.where(side < 0, D.d_R60_3S, 0.0))
        if col == 'wf_M_full_sf': evald = sorted(d for d, t in th.items() if np.isfinite(t[0]))
    out = out[out.date.isin(set(evald))]
    return {'title': '60-minute model (Gate A, look 414): walk-forward history', 'verdict': 'NOT PASSED: first half negative', 'unit': '$ cumulative, REALISTIC fills, 1 MNQ',
            'lines': {k: cum(out, k) for k in names.values()} | {'Random side (expected)': [{'date': d, 'v': 0.0} for d in sorted(out.date.unique())]}}

def head3():
    sys.path.insert(0, HERE)
    import eval_head3 as EH3, features_head3 as FH3
    df = pd.read_parquet(os.path.join(ROOT, 'scratch/msm/head3/features_head3_rth.parquet'))
    labs = pd.read_parquet(os.path.join(ROOT, 'scratch/msm/head3/labels_head3_rth.parquet'), columns=['id', 'dollars_R'])
    m = df.merge(labs, on='id'); m['y_target'] = m['dollars_R']
    P = {nm: EH3.expanding_wf(m, cols, ycol='y_target', wcol='w')[0] for nm, cols in (('Head 3 (full)', FH3.FULL_COLS), ('Family + distances only', FH3.STATIC_COLS), ('Market state only', FH3.STATE_COLS))}
    oos = ~np.isnan(P['Head 3 (full)']); o = m[oos].copy()
    o['Take every fire'] = o['dollars_R']
    for nm, p in P.items(): o[nm] = np.where(p[oos] > 0, o['dollars_R'], 0.0)
    keys = ['Take every fire', 'Head 3 (full)', 'Family + distances only', 'Market state only']
    return {'title': 'Head 3 take / skip (DEV gate, look 420): walk-forward history', 'verdict': 'NOT PASSED: no gain over family + distances', 'unit': '$ cumulative, REALISTIC fills, 1 MNQ', 'lines': {k: cum(o, k) for k in keys}}

if __name__ == '__main__':
    r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps({'family': 'model_history_charts_20261118', 'dataWindow': 'H60 explore WF (look 414) + Head 3 DEV WF (look 420), already read', 'kind': 'EXPLORE', 'tests': 0, 'label': 'Cumulative P&L history charts of already-read model tests (display, no statistic)', 'script': 'scripts/msm/model_history.py'})], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0: sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    out = {'generatedAt': pd.Timestamp.now(tz='UTC').isoformat(), 'note': 'History of tests already read (no live or blind forward data).', 'charts': [h60(), head3()]}
    p = os.path.join(ROOT, 'public', 'model_history.json'); store.atomic_write(p, lambda t: json.dump(out, open(t, 'w')))
    for c in out['charts']: print(c['title'], {k: (len(v), v[-1]['v'] if v else None) for k, v in c['lines'].items()})
