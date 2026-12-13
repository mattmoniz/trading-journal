"""Row 466: the user's tussle sequence as ONE setup (prereg docs/TUSSLE_SCALED_BRACKET_PREREG_20261211.md).
Row-453 contested boxes (stored), entry the minute after price leaves the box, side = the side it left, three fixed order-flow agreement
filters, bracket sized to ADR20 (B1 0.10/0.10 E 90 min, B2 0.10/0.30 E to the session cut), opposite-side control, violence vs today's earlier boxes.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_scaled_bracket.py [--selftest]"""
import os, sys, json, subprocess, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, validate as V  # noqa: E402
BB = os.path.join(T.OUT, 'back_break'); OUT = os.path.join(T.OUT, 'tussle_scaled_bracket'); NS = 1380
SEALED = ('2025-05-17', '2026-06-14'); FLOWS = ['OI_EP', 'ROUNDS', 'EDGE']; BRACKETS = {'B1': (0.10, 0.10, 'hold90'), 'B2': (0.10, 0.30, 'cut')}
COST = 1.0   # $2 round trip on MNQ = 1 pt; entry pays 1 tick

def mk_days(M):
    return {td: {'o': g.o.to_numpy(), 'h': g.h.to_numpy(), 'l': g.l.to_numpy(), 'c': g.c.to_numpy(), 'sec': (g.slot.to_numpy() * 60).astype(np.int64)} for td, g in M.groupby('td')}

def walk(D, e, side, stop, tgt, mode):
    s0 = D['sec'][e]; last = T.cut_sec(s0) if mode == 'cut' else min(s0 + (T.HOLD_MIN - 1) * 60, T.cut_sec(s0)); j = e; n = len(D['sec'])
    while j < n and D['sec'][j] <= last:
        o, h, l = D['o'][j], D['h'][j], D['l'][j]
        if side > 0:
            if l <= stop: return (o if o < stop else stop), 'STOP'
            if h >= tgt: return (o if o > tgt else tgt), 'TGT'
        else:
            if h >= stop: return (o if o > stop else stop), 'STOP'
            if l <= tgt: return (o if o < tgt else tgt), 'TGT'
        j += 1
    return D['c'][max(e, j - 1)], 'TIME'

def trade(D, e, side, E, ks, kt, mode):
    px = D['o'][e]; entry = px + side * T.TICK
    x, why = walk(D, e, side, px - side * ks * E, px + side * kt * E, mode)
    return side * (x - entry) - COST, why

def violence(K):
    K = K.sort_values(['td', 'sess', 'j']).copy(); v = []
    for _, g in K.groupby(['td', 'sess'], sort=False):
        H = g.H.to_numpy()
        v += [np.nan if i == 0 else H[i] / np.median(H[:i]) for i in range(len(H))]
    K['VIOL'] = v; return K

def rows_for(win):
    K = pd.read_parquet(os.path.join(BB, f'{win}_v2_breaks.parquet')); M = pd.read_parquet(os.path.join(BB, f'{win}_v2_minutes.parquet'))
    if win == 'discover':
        K = K[(K.td < SEALED[0]) | (K.td > SEALED[1])]; M = M[(M.td < SEALED[0]) | (M.td > SEALED[1])]
    Dd = mk_days(M); K = violence(K); out = []
    for r in K.itertuples():
        D = Dd.get(r.td); e = int(r.j) + 1
        if D is None or e >= NS or D['sec'][e] > T.cut_sec(D['sec'][int(r.j)]) or not np.isfinite(D['o'][e]) or not r.adr > 0: continue
        rec = {'win': win, 'td': r.td, 'sess': r.sess, 'side': int(r.dir), 'adr': r.adr, 'VIOL': r.VIOL, **{f: getattr(r, f) for f in FLOWS}}
        for b, (ks, kt, mode) in BRACKETS.items():
            rec[b], rec[b + '_why'] = trade(D, e, int(r.dir), r.adr, ks, kt, mode)
            rec[b + '_opp'], _ = trade(D, e, -int(r.dir), r.adr, ks, kt, mode)
        out.append(rec)
    return pd.DataFrame(out)

def boot(td, x, reps=4000, seed=20261211):
    df = pd.DataFrame({'td': td, 'x': np.asarray(x, float)}); g = df.groupby('td').x.agg(['sum', 'count']).sort_index()
    S, N = g['sum'].to_numpy(), g['count'].to_numpy(); m = S.sum() / N.sum()
    idx = V._stationary_idx(len(S), 5, reps, np.random.default_rng(seed)); bm = S[idx].sum(1) / N[idx].sum(1)
    p = float(((bm - m) >= m).mean()) if m > 0 else 1.0
    lo, hi = np.quantile(bm, [.05, .95]); return round(float(m), 3), round(float(lo), 3), round(float(hi), 3), p, float((hi - lo) / 3.29)

def cell(A, b):
    m, lo, hi, p, se = boot(A.td.values, A[b].values)
    w = {k: round(float(g[b].mean()), 2) for k, g in A.groupby('win')}
    vio = {k: {'n': int(len(g)), 'net': round(float(g[b].mean()), 2)} for k, g in
           [('first box today', A[A.VIOL.isna()]), ('more violent', A[A.VIOL > 1]), ('less violent', A[A.VIOL <= 1])]}
    return {'n': int(len(A)), 'days': int(A.td.nunique()), 'net': m, 'ci90': [lo, hi], 'p': round(p, 4), 'opp_net': round(float(A[b + '_opp'].mean()), 2),
            'by_window': w, 'target_pct': round(100 * float((A[b + '_why'] == 'TGT').mean()), 1), 'stop_pct': round(100 * float((A[b + '_why'] == 'STOP').mean()), 1),
            'mde_pts': round(2.49 * se, 2), 'mde_adr20': round(2.49 * se / float(A.adr.median()), 4), 'violence': vio}

def selftest():
    D = {'o': np.array([100., 100, 100, 100]), 'h': np.array([100., 103, 101, 100]), 'l': np.array([100., 99, 96, 100]), 'c': np.array([100., 101, 97, 100]), 'sec': np.array([55800, 55860, 55920, 55980])}
    ok = []
    ok.append(walk(D, 1, 1, 97, 103, 'hold90') == (103, 'TGT'))
    ok.append(walk(D, 1, 1, 99, 110, 'hold90') == (99, 'STOP'))                 # stop counts first when a bar touches both
    ok.append(walk(D, 1, -1, 104, 96, 'hold90')[1] == 'TGT')
    n, why = trade(D, 1, 1, 30, .1, .1, 'hold90'); ok.append(why == 'TGT' and abs(n - (3 - 0.25 - 1)) < 1e-9)
    K = pd.DataFrame({'td': ['a'] * 3, 'sess': ['RTH'] * 3, 'j': [1, 2, 3], 'H': [4., 8., 2.]}); v = violence(K).VIOL.tolist()
    ok.append(np.isnan(v[0]) and v[1] == 2.0 and v[2] == 2 / 6)
    print('selftest', sum(ok), '/', len(ok)); return all(ok)

def main():
    a = argparse.ArgumentParser(); a.add_argument('--selftest', action='store_true'); a = a.parse_args()
    if not selftest() or a.selftest: return
    os.makedirs(OUT, exist_ok=True)
    look = {'family': 'tussle_scaled_bracket_20261211', 'dataWindow': 'row-453 boxes CONFIRM 2016-09..2022-12 + DISCOVER 2023-03..2026-12 minus sealed 2025-05-17..2026-06-14',
            'kind': 'EXPLORE', 'tests': 12, 'label': 'Row 466: user tussle sequence (box, leave, flow agrees, ADR-scaled bracket B1/B2) vs opposite side, one look',
            'script': 'scripts/tape_state/tussle_scaled_bracket.py', 'prereg': 'docs/TUSSLE_SCALED_BRACKET_PREREG_20261211.md', 'claimSlug': 'tussle_scaled_bracket_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    A = pd.concat([rows_for('confirm'), rows_for('discover')], ignore_index=True); A.to_parquet(os.path.join(OUT, 'trades.parquet'))
    res = {'trades': int(len(A)), 'baseline': {}, 'cells': {}}
    for s in ('RTH', 'GLX'):
        for b in BRACKETS:
            res['baseline'][f'{s}|{b}'] = cell(A[A.sess == s], b)
            for f in FLOWS: res['cells'][f'{s}|{b}|{f}'] = cell(A[(A.sess == s) & (A[f] > 0)], b)
    keys = list(res['cells']); ps = [res['cells'][k]['p'] for k in keys]; order = np.argsort(ps); run = 0; m = len(ps)
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * ps[k])); c = res['cells'][keys[k]]; c['p_holm'] = round(run, 4)
    for k, c in res['cells'].items():
        both = all(v > 0 for v in c['by_window'].values()) and len(c['by_window']) == 2
        c['PASS'] = bool(c['p_holm'] <= 0.10 and both and c['net'] > c['opp_net']); c['WATCH'] = bool(not c['PASS'] and c['net'] > 0 and both)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))

if __name__ == '__main__':
    main()
