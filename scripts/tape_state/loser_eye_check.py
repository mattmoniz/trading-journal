"""Loser-chart eye check (prereg docs/LOSER_EYE_CHECK_PREREG_20261211.md): stretch / with-against morning / range position,
scored over ALL row-457 morning S trades before the sealed window. One look. Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/loser_eye_check.py"""
import json, os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import trade_examples_export as E, validate as V  # noqa: E402
SEALED = '2025-05-17'; OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'loser_eye_check'); os.makedirs(OUT, exist_ok=True)

def feats(days, r):
    D = days.get(r.td)
    if D is None: return None
    sec, c, o, h, l = D['sec'], D['c'], D['o'], D['h'], D['l']
    a = int(np.searchsorted(sec, r.entry_s))            # bars [:a] closed before the entry minute
    r0 = int(np.searchsorted(sec, E.RTH0))
    if a - 16 < 0 or a <= r0 or sec[a - 1] != r.entry_s - 60: return None
    wd = int(r.win_dir)
    hi, lo = h[r0:a].max(), l[r0:a].min(); rng = hi - lo
    pos = ((c[a - 1] - lo) / rng if wd > 0 else (hi - c[a - 1]) / rng) if rng > 0 else 0.5
    return {'stretch': wd * (c[a - 1] - c[a - 16]) / r.adr, 'morning': wd * (c[a - 1] - o[r0]) / r.adr, 'rangepos': pos}

def boot_diff(td, x, grp, reps=4000, seed=20261211):
    df = pd.DataFrame({'td': td, 'x': x, 'g': grp})
    g = df.groupby(['td', 'g']).x.agg(['sum', 'count']).unstack(fill_value=0).sort_index()
    St, Nt, Sb, Nb = g['sum'][2].to_numpy(), g['count'][2].to_numpy(), g['sum'][0].to_numpy(), g['count'][0].to_numpy()
    d = St.sum() / Nt.sum() - Sb.sum() / Nb.sum()
    idx = V._stationary_idx(len(St), 5, reps, np.random.default_rng(seed))
    bd = St[idx].sum(1) / Nt[idx].sum(1) - Sb[idx].sum(1) / Nb[idx].sum(1)
    p = 2 * min(((bd - d) >= abs(d)).mean(), ((bd - d) <= -abs(d)).mean())
    return round(float(d), 3), round(float(np.quantile(bd, .05)), 3), round(float(np.quantile(bd, .95)), 3), float(min(1.0, p))

def main():
    look = {'family': 'loser_eye_check_20261211', 'dataWindow': 'row-457 morning S trades, learn period, dates < 2025-05-17', 'kind': 'EXPLORE', 'tests': 3,
            'label': 'Loser-chart eye check: stretch / with-against morning / range position terciles over all morning trades (one look)',
            'script': 'scripts/tape_state/loser_eye_check.py', 'prereg': 'docs/LOSER_EYE_CHECK_PREREG_20261211.md', 'claimSlug': 'loser_eye_check_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1])
    X, morn, pool, days = E.load_pool()
    M = morn[morn.td < SEALED]
    rows = []
    for r in M.itertuples():
        f = feats(days, r)
        if f is None: continue
        rows.append({'td': r.td, 'net': float(r.X_T1), 'stop': r.X_T1_kind == 'STOP', **f})
    A = pd.DataFrame(rows); A.to_parquet(os.path.join(OUT, 'trades.parquet'))
    res = {'n': len(A), 'days': int(A.td.nunique()), 'dropped': int(len(M) - len(A)), 'all_net': round(A.net.mean(), 2), 'all_stop': round(A.stop.mean() * 100, 1), 'features': {}}
    ps = []
    for f in ['stretch', 'morning', 'rangepos']:
        q = pd.qcut(A[f].rank(method='first'), 3, labels=[0, 1, 2]).astype(int)
        terc = [{'tercile': ['low', 'mid', 'high'][k], 'range': [round(A[f][q == k].min(), 3), round(A[f][q == k].max(), 3)], 'n': int((q == k).sum()),
                 'stop_pct': round(A.stop[q == k].mean() * 100, 1), 'net': round(A.net[q == k].mean(), 2)} for k in range(3)]
        d = boot_diff(A.td.values, A.net.values, q.values); ps.append(d[3])
        res['features'][f] = {'terciles': terc, 'high_minus_low': d[:3], 'p': round(d[3], 4)}
    order = np.argsort(ps); m = len(ps); adj = [0] * m; run = 0
    for i, k in enumerate(order): run = max(run, min(1, (m - i) * ps[k])); adj[k] = run
    for f, a in zip(['stretch', 'morning', 'rangepos'], adj):
        res['features'][f]['p_holm'] = round(a, 4); fe = res['features'][f]
        fe['separates'] = bool(a <= 0.10 and (fe['high_minus_low'][1] > 0 or fe['high_minus_low'][2] < 0))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))

if __name__ == '__main__':
    main()
