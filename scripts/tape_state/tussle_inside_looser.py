"""Register row 474: the inside-the-tussle entry with adjusted readings (prereg docs/TUSSLE_INSIDE_LOOSER_READINGS_PREREG_20261212.md).
20 rules: k of 3 readings strong (3/2/1/0) x strength bar (2/3, 1/2, 1/3 quantile of |value|) x clock (all RTH / 10:00-10:59). All three signs must agree.
  pick   step 1: every rule on 2016-09..2022-12 only (look 1321); highest day-blocked t per family above its floor (400 / 80 trades) -> picks.json (frozen)
  check  step 2: the two picks unchanged on 2023-03..2026-12 minus sealed / picker days (logs its own look); ES described
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_inside_looser.py selftest|pick|check"""
import os, sys, json, subprocess, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'msm')): sys.path.insert(0, p)
import tussle_10am_es as X, tussle_inside_flow as TI, tussle_scaled_bracket as TS  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_inside_looser'); PICKS = os.path.join(OUT, 'picks.json'); STEP1_LOOK = 1321
LEVELS = {'2/3': 2 / 3, '1/2': 1 / 2, '1/3': 1 / 3}; KS = [3, 2, 1]; FLOOR = {'all': 400, '10am': 80}; HOUR = X.HOUR
FAMILY = 'tussle_inside_looser_readings_20261212'; PREREG = 'docs/TUSSLE_INSIDE_LOOSER_READINGS_PREREG_20261212.md'


def rules():
    return [(k, lv) for k in KS for lv in LEVELS] + [(0, None)]


def name(k, lv): return 'signs agree only' if k == 0 else f'{k} of 3 strong, bar {lv}'


def qtabs(mkt):
    P = pd.concat([pd.read_parquet(X.path(mkt, w, 'hazard'), columns=['td', 'sess'] + TI.FL) for w in X.BE.WINS], ignore_index=True); P = X.unsealed(P)
    return {lv: {f: P[f].abs().groupby(P.sess).quantile(qv).to_dict() for f in TI.FL} for lv, qv in LEVELS.items()}


def events(H, qt, k, lv):
    sg = np.sign(H[TI.FL].to_numpy()); agree = (sg[:, 0] != 0) & (sg[:, 0] == sg[:, 1]) & (sg[:, 1] == sg[:, 2])
    if k == 0: hit = agree
    else:
        n = np.zeros(len(H), int)
        for f in TI.FL: n += (H[f].abs().to_numpy() >= H.sess.map(qt[lv][f]).to_numpy())
        hit = agree & (n >= k)
    H = H.assign(read=sg[:, 0].astype(int), hit=hit)
    return H[H.hit].sort_values(['ep', 't']).groupby('ep').head(1)


def load(mkt, win, rp):
    H = X.unsealed(pd.read_parquet(X.path(mkt, win, 'hazard'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'H', 'b', 'adr', 't', 'y'] + TI.FL)); H = H[~H.td.isin(rp)]
    M = pd.read_parquet(X.path(mkt, win, 'minutes')); return H, TS.mk_days(M[M.td.isin(set(H.td))])


def rule_trades(mkt, wins, qt, k, lv, rp, cache):
    out = []
    for w in wins:
        if (mkt, w) not in cache: cache[(mkt, w)] = load(mkt, w, rp)
        H, Dd = cache[(mkt, w)]
        out.append(X.trades_from(H, Dd, None, X.MKT[mkt]['cost'], w, E=events(H, qt, k, lv)))
    return pd.concat(out, ignore_index=True)


def tstat(A):
    if len(A) < 5: return None, None
    m, bm = TI.boot_mean(A.td, A.net / A.adr, reps=2000, seed=20261212); sd = float(np.std(bm))
    return float(m), (float(m / sd) if sd > 0 else None)


def fam(A, f): return A if f == 'all' else A[(A.em >= HOUR[0]) & (A.em < HOUR[1])]


def selftest():
    ok = []
    H = pd.DataFrame({'ep': ['a'] * 3 + ['b'] * 2, 'sess': ['RTH'] * 5, 't': [1, 2, 3, 1, 2], 'OI_EP': [.1, .5, .6, -.05, -.6], 'ROUNDS': [.1, .5, .6, -.05, -.6], 'EDGE': [.1, -.5, .05, -.05, -.6]})
    qt = {'x': {f: {'RTH': 0.4} for f in TI.FL}}
    e3 = events(H, qt, 3, 'x'); e2 = events(H, qt, 2, 'x'); e0 = events(H, qt, 0, None)
    ok.append(('k=3: a has no minute with all three strong and agreeing; b at t=2', list(e3.ep) == ['b'] and list(e3.t) == [2]))
    ok.append(('k=2: a at t=3 (two strong, signs agree), b at t=2', list(e2.ep) == ['a', 'b'] and list(e2.t) == [3, 2]))
    ok.append(('k=0: first sign agreement, a t=1, b t=1', list(e0.t) == [1, 1] and list(e0.read) == [1, -1]))
    ok.append(('20 rules', len(rules()) * 2 == 20))
    for n, v in ok: print('PASS' if v else 'FAIL', n)
    print(f'{sum(v for _, v in ok)}/{len(ok)}'); return all(v for _, v in ok)


def pick():
    if os.path.exists(PICKS): sys.exit('picks.json exists: step 1 is spent (look 1321)')
    os.makedirs(OUT, exist_ok=True); rp = X.BE.picker_days(); qt = qtabs('NQ'); cache = {}
    S = rule_trades('NQ', X.BE.WINS, qt, 3, '2/3', rp, cache)                 # parity with the published rule (both windows; already seen)
    assert len(S) == 313 and abs(S.net.mean() - 2.958) < 0.01, f'parity failed: {len(S)} {S.net.mean():.3f}'
    print('parity ok: 313 trades, +2.958', flush=True)
    grid = []
    for k, lv in rules():
        A = rule_trades('NQ', ['confirm'], qt, k, lv, rp, cache)
        for f in ('all', '10am'):
            B = fam(A, f); m, t = tstat(B)
            grid.append({'rule': name(k, lv), 'k': k, 'lv': lv, 'family': f, 'n': int(len(B)), 'mean_adr': m, 't': t,
                         'mean_pts': float(B.net.mean()) if len(B) else None, 'win': float((B.net > 0).mean()) if len(B) else None, 'meets_floor': len(B) >= FLOOR[f]})
    G = pd.DataFrame(grid); picks = {}
    for f in ('all', '10am'):
        g = G[(G.family == f) & G.meets_floor & G.t.notna()]
        picks[f] = None if not len(g) else g.sort_values('t', ascending=False).iloc[0][['rule', 'k', 'lv', 'n', 'mean_adr', 't', 'mean_pts']].to_dict()
    json.dump({'frozen': datetime.datetime.now().isoformat(timespec='minutes'), 'look': STEP1_LOOK, 'picks': picks, 'grid': grid}, open(PICKS, 'w'), indent=1, default=float)
    print(G.round(3).to_string()); print('PICKS', json.dumps(picks, default=float))


def check():
    if not os.path.exists(PICKS): sys.exit('run pick first')
    resf = os.path.join(OUT, 'check.json')
    if os.path.exists(resf): sys.exit('check.json exists: step 2 is spent')
    P = json.load(open(PICKS))['picks']; todo = {f: p for f, p in P.items() if p}
    look = {'family': FAMILY, 'dataWindow': 'row-453 v2 NQ boxes 2023-03..2026-12 minus sealed, minus picker days (DISCOVER window)', 'kind': 'EXPLORE', 'tests': len(todo),
            'label': 'Row 474 step 2 (check): the picked rules ' + '; '.join(f'{f}: {p["rule"]}' for f, p in todo.items()) + ' unchanged on 2023-26, one-sided Holm 0.05; ES described',
            'script': 'scripts/tape_state/tussle_inside_looser.py', 'prereg': PREREG, 'claimSlug': FAMILY}
    lid = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1]
    print('look', lid, flush=True)
    rp = X.BE.picker_days(); qt = qtabs('NQ'); qe = qtabs('ES'); cache = {}; res = {'look': lid, 'picks': todo}; ps = {}
    for f, p in todo.items():
        k, lv = int(p['k']), p['lv']; A = fam(rule_trades('NQ', ['discover'], qt, k, lv, rp, cache), f)
        m, bm = TI.boot_mean(A.td, A.net, reps=4000, seed=20261212); ps[f] = float(np.mean(bm <= 0))
        yrs = A.td.str[:4]; years = (A.td.nunique() and (pd.to_datetime(A.td).max() - pd.to_datetime(A.td).min()).days / 365.25) or 1
        E = fam(rule_trades('ES', X.BE.WINS, qe, k, lv, rp, cache), f)
        res[f] = {'n': int(len(A)), 'days': int(A.td.nunique()), 'mean_pts': m, 'ci90': [float(np.quantile(bm, .05)), float(np.quantile(bm, .95))], 'p_one_sided': ps[f],
                  'win': float((A.net > 0).mean()), 'tgt_rate': float((A.why == 'TGT').mean()), 'mean_adr': float((A.net / A.adr).mean()), 'total_pts': float(A.net.sum()),
                  'by_year': {y: [int(len(g)), float(g.net.mean())] for y, g in A.groupby(yrs)},
                  'ES_both_windows': {'n': int(len(E)), 'mean_adr': float((E.net / E.adr).mean()) if len(E) else None, 'win': float((E.net > 0).mean()) if len(E) else None}}
    order = sorted(ps, key=ps.get); ok = {f: False for f in ps}
    for i, f in enumerate(order):
        if ps[f] <= 0.05 / (len(order) - i): ok[f] = True
        else: break
    for f in ps: res[f]['pass_holm'] = ok[f]
    json.dump(res, open(resf, 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'selftest': sys.exit(0 if selftest() else 1)
    elif cmd == 'pick': selftest() and pick()
    elif cmd == 'check': selftest() and check()
    else: sys.exit(__doc__)
