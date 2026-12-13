"""Row 467: order flow INSIDE the tussle (prereg docs/TUSSLE_INSIDE_FLOW_PREREG_20261211.md).
First in-box minute where OI_EP, ROUNDS and EDGE agree in sign and each is in its own top third of |value| (feature-only quantiles):
P1 = share of later breaks on the read side vs 50%; 8 money cells (read / against x B1 / B2 x RTH / GLX), stop past the far box edge.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_inside_flow.py [--selftest]"""
import os, sys, json, subprocess, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, tussle_scaled_bracket as TS, validate as V  # noqa: E402
OUT = os.path.join(T.OUT, 'tussle_inside_flow'); FL = ['OI_EP', 'ROUNDS', 'EDGE']; Q = 2 / 3
BR = {'B1': (0.10, 'hold90'), 'B2': (0.30, 'cut')}

def load(win):
    H = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_hazard.parquet'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'H', 'b', 'adr', 't', 'y'] + FL)
    if win == 'discover': H = H[(H.td < TS.SEALED[0]) | (H.td > TS.SEALED[1])]
    H = H.copy(); H['win'] = win; return H

def events(H, q):
    sg = np.sign(H[FL].to_numpy()); ok = (sg[:, 0] != 0) & (sg[:, 0] == sg[:, 1]) & (sg[:, 1] == sg[:, 2])
    strong = np.ones(len(H), bool)
    for f in FL: strong &= (H[f].abs().to_numpy() >= H.sess.map(q[f]).to_numpy())
    H = H.assign(read=sg[:, 0].astype(int), hit=ok & strong)
    ends = H.groupby('ep').y.max().rename('end')
    E = H[H.hit].sort_values(['ep', 't']).groupby('ep').head(1).join(ends, on='ep')
    E['brk'] = np.where(E.end == 1, 1, np.where(E.end == 2, -1, 0)); return E

def trade(D, e, side, lo, hi, b, E, kt, mode):
    px = D['o'][e]; stop = lo - b if side > 0 else hi + b
    x, why = TS.walk(D, e, side, stop, px + side * kt * E, mode)
    return side * (x - (px + side * T.TICK)) - TS.COST, why

def boot_mean(td, x, reps=4000, seed=20261211):
    df = pd.DataFrame({'td': td, 'x': np.asarray(x, float)}); g = df.groupby('td').x.agg(['sum', 'count']).sort_index()
    S, N = g['sum'].to_numpy(), g['count'].to_numpy(); m = S.sum() / N.sum()
    bm = (S[(idx := V._stationary_idx(len(S), 5, reps, np.random.default_rng(seed)))].sum(1)) / N[idx].sum(1)
    return float(m), bm

def selftest():
    H = pd.DataFrame({'ep': ['a'] * 3 + ['b'] * 2, 'sess': ['RTH'] * 5, 't': [1, 2, 3, 1, 2], 'y': [0, 0, 2, 0, 0],
                      'OI_EP': [.1, .5, .6, -.5, -.6], 'ROUNDS': [.1, .5, .6, -.5, -.6], 'EDGE': [.1, -.5, .6, -.5, -.6]})
    q = {f: {'RTH': 0.4} for f in FL}; E = events(H, q); ok = []
    ok.append(list(E.ep) == ['a', 'b'] and list(E.t) == [3, 1])          # a: t=2 fails sign agreement, t=3 first strong; b: first row
    ok.append(list(E.read) == [1, -1] and list(E.brk) == [-1, 0])
    D = {'o': np.array([100., 100, 100]), 'h': np.array([100., 101, 112]), 'l': np.array([100., 99, 100]), 'c': np.array([100., 100, 111]), 'sec': np.array([55800, 55860, 55920])}
    n, why = trade(D, 1, 1, 98, 102, 0.5, 100, 0.10, 'hold90'); ok.append(why == 'TGT' and abs(n - (10 - 0.25 - 1)) < 1e-9)
    n, why = trade(D, 1, -1, 98, 102, 0.5, 100, 0.10, 'hold90'); ok.append(why == 'STOP')
    print('selftest', sum(ok), '/', len(ok)); return all(ok)

def main():
    a = argparse.ArgumentParser(); a.add_argument('--selftest', action='store_true'); a = a.parse_args()
    if not selftest() or a.selftest: return
    os.makedirs(OUT, exist_ok=True)
    look = {'family': 'tussle_inside_flow_20261211', 'dataWindow': 'row-453 in-box minutes CONFIRM 2016-09..2022-12 + DISCOVER 2023-03..2026-12 minus sealed', 'kind': 'EXPLORE', 'tests': 10,
            'label': 'Row 467: inside-the-tussle flow (OI_EP/ROUNDS/EDGE agree, top third): P1 break side vs 50% per session + 8 money cells, one look',
            'script': 'scripts/tape_state/tussle_inside_flow.py', 'prereg': 'docs/TUSSLE_INSIDE_FLOW_PREREG_20261211.md', 'claimSlug': 'tussle_inside_flow_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    Hs = [load('confirm'), load('discover')]; P = pd.concat(Hs, ignore_index=True)
    q = {f: P[f].abs().groupby(P.sess).quantile(Q).to_dict() for f in FL}
    rows = []
    for H in Hs:
        win = H.win.iloc[0]; E = events(H, q)
        M = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_minutes.parquet')); Dd = TS.mk_days(M[M.td.isin(set(E.td))])
        for r in E.itertuples():
            D = Dd.get(r.td); e = int(r.t) + 1
            if D is None or e >= TS.NS or D['sec'][e] > T.cut_sec(D['sec'][int(r.t)]) or not (r.lo <= D['o'][e] <= r.hi) or not r.adr > 0: continue
            rec = {'win': win, 'td': r.td, 'ep': r.ep, 'sess': r.sess, 'read': int(r.read), 'brk': int(r.brk), 'adr': r.adr, 'H': r.H}
            for b, (kt, mode) in BR.items():
                for nm, sd in (('read', int(r.read)), ('against', -int(r.read))):
                    rec[f'{b}_{nm}'], rec[f'{b}_{nm}_why'] = trade(D, e, sd, r.lo, r.hi, r.b, r.adr, kt, mode)
            rows.append(rec)
    A = pd.DataFrame(rows); A.to_parquet(os.path.join(OUT, 'events.parquet'))
    res = {'events': int(len(A)), 'quantiles': {f: {k: round(v, 4) for k, v in q[f].items()} for f in FL}, 'P1': {}, 'cells': {}}
    for s in ('RTH', 'GLX'):
        X = A[(A.sess == s) & (A.brk != 0)]; m, bm = boot_mean(X.td.values, (X.read == X.brk).astype(float).values); d = abs(m - .5)
        p = float(min(1.0, 2 * min(((bm - m) >= d).mean(), ((bm - m) <= -d).mean())))
        res['P1'][s] = {'events': int((A.sess == s).sum()), 'broke': int(len(X)), 'read_side_pct': round(100 * m, 1), 'ci90': [round(100 * float(np.quantile(bm, .05)), 1), round(100 * float(np.quantile(bm, .95)), 1)],
                        'p_two_sided': round(p, 4), 'by_window': {w: round(100 * float((g.read == g.brk).mean()), 1) for w, g in X.groupby('win')}}
        for b in BR:
            for nm in ('read', 'against'):
                Y = A[A.sess == s]; col = f'{b}_{nm}'; m, bm = boot_mean(Y.td.values, Y[col].values); lo, hi = np.quantile(bm, [.05, .95])
                res['cells'][f'{s}|{b}|{nm}'] = {'n': int(len(Y)), 'days': int(Y.td.nunique()), 'net': round(m, 3), 'ci90': [round(float(lo), 3), round(float(hi), 3)],
                    'p': round(float(((bm - m) >= m).mean()) if m > 0 else 1.0, 4), 'other_side_net': round(float(Y[f"{b}_{'against' if nm == 'read' else 'read'}"].mean()), 3),
                    'by_window': {w: round(float(g[col].mean()), 2) for w, g in Y.groupby('win')}, 'target_pct': round(100 * float((Y[col + '_why'] == 'TGT').mean()), 1),
                    'stop_pct': round(100 * float((Y[col + '_why'] == 'STOP').mean()), 1), 'mde_adr20': round(2.49 * (hi - lo) / 3.29 / float(Y.adr.median()), 4)}
    keys = list(res['cells']); ps = [res['cells'][k]['p'] for k in keys]; run = 0
    for i, k in enumerate(np.argsort(ps)):
        run = max(run, min(1.0, (len(ps) - i) * ps[k])); res['cells'][keys[k]]['p_holm'] = round(run, 4)
    for c in res['cells'].values():
        both = len(c['by_window']) == 2 and all(v > 0 for v in c['by_window'].values())
        c['PASS'] = bool(c['p_holm'] <= 0.10 and both and c['net'] > c['other_side_net']); c['WATCH'] = bool(not c['PASS'] and c['net'] > 0 and both)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def geometry():
    """Amendment G (describe only): is the read-side break rate just price sitting near that edge (cv-137)?"""
    look = {'family': 'tussle_inside_flow_20261211', 'dataWindow': 'same as look 1297', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Row 467 amendment G: geometry control for P1 (break-side rate by box position) + RTH money anatomy; describe only',
            'script': 'scripts/tape_state/tussle_inside_flow.py', 'prereg': 'docs/TUSSLE_INSIDE_FLOW_PREREG_20261211.md', 'claimSlug': 'tussle_inside_flow_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    Hs = []
    for w in ('confirm', 'discover'):
        H = pd.read_parquet(os.path.join(TS.BB, f'{w}_v2_hazard.parquet'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'b', 'adr', 't', 'y', 'POS'] + FL)
        if w == 'discover': H = H[(H.td < TS.SEALED[0]) | (H.td > TS.SEALED[1])]
        Hs.append(H)
    P = pd.concat(Hs, ignore_index=True); q = {f: P[f].abs().groupby(P.sess).quantile(Q).to_dict() for f in FL}   # same quantiles as main()
    E = events(P, q); E = E[E.brk != 0]
    ends = P.groupby('ep').y.max(); P['brk'] = P.ep.map(ends).map({1: 1, 2: -1}).fillna(0).astype(int); B = P[(P.brk != 0) & P.POS.notna() & (P.POS != 0)].copy()
    B['near'] = np.sign(B.POS).astype(int); B['apos'] = B.POS.abs()
    A = pd.read_parquet(os.path.join(OUT, 'events.parquet')); out = {}
    for s in ('RTH', 'GLX'):
        Bs = B[B.sess == s]; cuts = np.quantile(Bs.apos, np.linspace(0, 1, 11)); cuts[-1] += 1e-9
        dec = np.clip(np.searchsorted(cuts, Bs.apos, 'right') - 1, 0, 9); rate = pd.Series((Bs.near == Bs.brk).to_numpy()).groupby(dec).mean().reindex(range(10)).to_numpy()
        Es = E[(E.sess == s) & E.ep.isin(set(A.ep))].copy()
        sp = Es.POS.to_numpy() * Es.read.to_numpy(); d = np.clip(np.searchsorted(cuts, np.abs(sp), 'right') - 1, 0, 9)
        exp_ = np.where(sp >= 0, rate[d], 1 - rate[d]); obs = (Es.read == Es.brk).astype(float).to_numpy()
        m, bm = boot_mean(Es.td.values, obs - exp_)
        Y = A[A.sess == s]; anat = {}
        for b in BR:
            col = f'{b}_read'; anat[b] = {k: {'share_pct': round(100 * float((Y[col + '_why'] == k).mean()), 1), 'mean_pts': round(float(Y.loc[Y[col + '_why'] == k, col].mean()), 2)} for k in ('TGT', 'STOP', 'TIME')}
        out[s] = {'events_broke': int(len(Es)), 'observed_pct': round(100 * float(obs.mean()), 1), 'geometry_expected_pct': round(100 * float(exp_.mean()), 1),
                  'excess_pts': round(100 * m, 1), 'excess_ci90': [round(100 * float(np.quantile(bm, .05)), 1), round(100 * float(np.quantile(bm, .95)), 1)],
                  'events_on_read_side_of_centre_pct': round(100 * float((sp > 0).mean()), 1), 'median_signed_pos': round(float(np.median(sp)), 3),
                  'near_side_rate_by_pos_decile': [round(100 * x, 1) for x in rate], 'money_anatomy_read': anat}
    json.dump(out, open(os.path.join(OUT, 'geometry.json'), 'w'), indent=1); print(json.dumps(out, indent=1))


if __name__ == '__main__':
    geometry() if '--geometry' in sys.argv else main()

