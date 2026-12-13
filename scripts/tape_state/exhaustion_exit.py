"""Register row 461: THE EXHAUSTION EXIT MODEL (user 2026-12-11: 'study the shape of when the market stops moving that direction ... if price
lingers too much'; 'build it into the model, the exit model'). Prereg docs/EXHAUSTION_EXIT_PREREG_20261211.md (frozen 16:11 ET).
Fixed entries (row 460). At each minute with best run >= 0.5 R a model predicts EXIT_GAIN = exit at the next open - the HOLD result.
P1 model exit, P2 late ADR-scaled protection, P3 both; HOLD baseline; random-direction guard.
Usage: scratch/.venv/bin/python scripts/tape_state/exhaustion_exit.py --selftest | --build | --learn | --gate
"""
import os, sys, json, subprocess, hashlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, level_fight_hold as H, level_fight_models as M   # noqa: E402
import validate as V                                             # noqa: E402
FAMILY = 'exhaustion_exit_model_20261211'; OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'exhaustion_exit')
FEE, SLIP, TICK, SEED = 1.0, 0.25, 0.25, 461; MIN_RUN_R = 0.5; BE_ADR, LOCK_ADR = 0.30, 0.60
FEATS = ['RUN_R', 'RUN_ADR', 'CUR_R', 'GIVE_FRAC', 'MIN_SINCE_BEST', 'STALL_RANGE_ADR', 'STALL_VOLR', 'STALL_DELTA', 'LEG_DELTA', 'SPEED', 'VOL5R',
         'MIN_IN_TRADE', 'CLOCK', 'SESS_RTH', 'R_ADR', 'DIST_STOP_R']


def log_look(label, tests, window):
    look = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/tape_state/exhaustion_exit.py',
            'prereg': 'docs/EXHAUSTION_EXIT_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def walk(D, e, wd, entry, stop0, R, adr, rth):
    """One trade. HOLD = original stop to the cut; P2 = late protection; decision rows at the close of each minute with best >= 0.5 R
    (exit filled at the next minute's open). Stops are checked first in a bar (a gap fills at the open); best updates after."""
    sec, o, h, l, c, v = D['sec'], D['o'], D['h'], D['l'], D['c'], D['v']; dl = D['buy'] - D['sell']
    last = T.cut_sec(sec[e]); n = len(sec); best = 0.0; jb = e; j = e; rows = []
    hold = p2 = None; p2_bar = None; s2 = stop0; end = 'CLOSE'
    while j < n and sec[j] <= last:
        adverse = l[j] if wd > 0 else h[j]
        if p2 is None and wd * (adverse - s2) <= 0:
            p2 = wd * ((o[j] if wd * (o[j] - s2) <= 0 else s2) - entry) - FEE - SLIP; p2_bar = j
        if wd * (adverse - stop0) <= 0:
            hold = wd * ((o[j] if wd * (o[j] - stop0) <= 0 else stop0) - entry) - FEE - SLIP; end = 'STOP'; break
        f = wd * ((h[j] if wd > 0 else l[j]) - entry)
        if f > best: best, jb = f, j
        if p2 is None:
            if best >= LOCK_ADR * adr: s2_new = entry + wd * BE_ADR * adr
            elif best >= BE_ADR * adr: s2_new = entry + wd * 1.0
            else: s2_new = s2
            if wd * (s2_new - s2) > 0: s2 = s2_new
        if best >= MIN_RUN_R * R and j + 1 < n and sec[j + 1] <= last:
            leg = slice(e, jb + 1); st = slice(jb + 1, j + 1); lv = max(v[leg].mean(), 1e-9); cur = wd * (c[j] - entry)
            rows.append({'j': j, 'exit_now': wd * (o[j + 1] - entry) - FEE - SLIP, 'RUN_R': best / R, 'RUN_ADR': best / adr, 'CUR_R': cur / R,
                         'GIVE_FRAC': (best - cur) / best if best > 0 else 0.0, 'MIN_SINCE_BEST': j - jb,
                         'STALL_RANGE_ADR': (h[st].max() - l[st].min()) / adr if j > jb else 0.0, 'STALL_VOLR': v[st].mean() / lv if j > jb else 1.0,
                         'STALL_DELTA': wd * dl[st].sum() / max(v[st].sum(), 1) if j > jb else 0.0, 'LEG_DELTA': wd * dl[leg].sum() / max(v[leg].sum(), 1),
                         'SPEED': best / adr / max((jb - e + 1) / 60, 1 / 60), 'VOL5R': v[max(e, j - 4):j + 1].mean() / lv, 'MIN_IN_TRADE': j - e,
                         'CLOCK': float(sec[j]), 'SESS_RTH': float(rth), 'R_ADR': R / adr, 'DIST_STOP_R': wd * (c[j] - stop0) / R})
        j += 1
    if hold is None: hold = wd * (c[max(e, min(j, n) - 1)] - entry) - FEE - SLIP
    if p2 is None: p2 = hold; p2_bar = 10 ** 9
    return hold, p2, p2_bar, best, end, rows


def build_tag(tag, ids=None):
    E = H.episodes(tag)
    if ids is not None: E = E[E.eid.isin(ids)]
    days, _ = T.load_days(); rng = np.random.default_rng(SEED); tr, rw = [], []
    for r in E.sort_values(['td', 't_res']).itertuples():
        rd = int(rng.choice([-1, 1])); D = days.get(r.td)
        if D is None: continue
        e = int(np.searchsorted(D['sec'], (int(r.t_res) + 1) * 60))
        if e >= len(D['sec']) or D['sec'][e] != (int(r.t_res) + 1) * 60: continue
        R, adr, rth = float(r.stop_pts), float(r.adr), r.sess == 'RTH'
        for kind, wd, ent in (('real', int(r.win_dir), float(r.entry)), ('rand', rd, D['o'][e] + rd * TICK)):
            st0 = float(r.stop) if kind == 'real' else ent - rd * R
            hold, p2, p2b, best, end, rows = walk(D, e, wd, ent, st0, R, adr, rth)
            tid = f'{r.eid}|{kind}'; tr.append({'tid': tid, 'eid': r.eid, 'kind': kind, 'td': r.td, 'sess': r.sess, 'R': R, 'hold': hold, 'p2': p2, 'p2_bar': p2b, 'run': best, 'end': end})
            for x in rows: x['tid'] = tid; x['gain'] = x['exit_now'] - hold; rw.append(x)
    return pd.DataFrame(tr), pd.DataFrame(rw)


def policies(Tr, Rw, pred):
    """Per trade: P1 = first row with pred > 0 (exit at the next open), P3 = earlier of P1 and P2."""
    Rw = Rw.assign(pred=pred); hit = Rw[Rw.pred > 0].sort_values(['tid', 'j']).groupby('tid').first()[['j', 'exit_now']]
    X = Tr.set_index('tid').join(hit.rename(columns={'j': 'p1_j', 'exit_now': 'p1_px'}))
    X['P1'] = X.p1_px.fillna(X.hold); X['P2'] = X.p2
    p1_first = X.p1_j.notna() & (X.p1_j + 1 <= X.p2_bar)          # P1 fills at the open of j+1; P2 fills inside its bar
    X['P3'] = np.where(p1_first, X.p1_px, np.where(X.p2_bar < 10 ** 9, X.p2, X.hold)); X['HOLD'] = X.hold
    return X.reset_index()


def paired(d):
    d = np.asarray(d, float)
    return [round(float(d.mean()), 3), *[round(float(q), 3) for q in V.block_ci(d, mean_block=5)], round(float(V.stationary_boot_p(d, mean_block=5)), 4)]


def describe(X):
    out = {}
    for p in ('HOLD', 'P1', 'P2', 'P3'):
        v = X[p]; full = v <= -(0.8 * X.R)
        out[p] = {'net': round(float(v.mean()), 2), 'win_share': round(float((v > 0).mean()) * 100, 1), 'avg_win': round(float(v[v > 0].mean()), 1), 'avg_loss': round(float(v[v <= 0].mean()), 1),
                  'RTH': round(float(v[X.sess == 'RTH'].mean()), 2), 'GLX': round(float(v[X.sess == 'GLX'].mean()), 2),
                  **{f'ran{k}_full_loss_pct_all': round(float(((X.run >= k) & full).mean()) * 100, 1) for k in (50, 100, 200)},
                  'runs100_kept_ge50_pct': round(float((v[X.run >= 100] >= 50).mean()) * 100, 1)}
    return out


def lgb_reg(Xa, ya, va, obj='huber'):
    import lightgbm as lgb
    dt = lgb.Dataset(Xa[~va], ya[~va]); dv = lgb.Dataset(Xa[va], ya[va], reference=dt)
    return lgb.train({**M.LGB, 'objective': obj, 'alpha': 30.0, 'seed': SEED}, dt, 1000, valid_sets=[dv], callbacks=[lgb.early_stopping(50, verbose=False)])


OBJ = 'regression' if '--l2' in sys.argv else 'huber'


def learn():
    print('look', log_look(f'Row 461 exhaustion exit LEARN ({OBJ}): OOF model exit (P1), late protection (P2), both (P3) vs HOLD, random-direction guard', 3 if OBJ == 'huber' else 2,
                           'NQ minutes LEARN 2023-04..2025-06 (S trades)'), flush=True)
    Tr = pd.read_parquet(os.path.join(OUT, 'learn_trades.parquet')); Rw = pd.read_parquet(os.path.join(OUT, 'learn_rows.parquet'))
    Rw = Rw.merge(Tr[['tid', 'td', 'kind']], on='tid'); months = sorted(set(Tr.td.str[:7])); f = M.fold_of(Rw.td.to_numpy(), months); pred = np.full(len(Rw), np.nan)
    for k in range(M.NFOLD):
        trn = (f != k) & (Rw.kind == 'real').to_numpy(); tst = f == k; A = Rw[trn]
        m = lgb_reg(A[FEATS].to_numpy(float), A.gain.to_numpy(), M.inner_valid(A.td.to_numpy()), OBJ); pred[tst] = m.predict(Rw.loc[tst, FEATS].to_numpy(float), num_iteration=m.best_iteration)
        print('fold', k, 'trees', m.best_iteration, flush=True)
    X = policies(Tr, Rw.drop(columns=['td', 'kind']), pred); Xr, Xn = X[X.kind == 'real'].sort_values('td'), X[X.kind == 'rand'].set_index('eid')
    res = {'n_trades': len(Xr), 'n_rows': int((Rw.kind == 'real').sum()), 'describe_real': describe(Xr), 'describe_random': describe(Xn.reset_index()), 'Y1': {}, 'Y2': {}}
    for p in ('P1', 'P2', 'P3'):
        dr = (Xr[p] - Xr.HOLD).to_numpy(); res['Y1'][p] = paired(dr)
        rn = Xn.loc[Xr.eid, p].to_numpy() - Xn.loc[Xr.eid, 'HOLD'].to_numpy(); res['Y2'][p] = paired(dr - rn)
    fam = ('P1', 'P2', 'P3') if OBJ == 'huber' else ('P1', 'P3')
    res['Y1_holm'] = dict(zip(fam, [round(float(x), 4) for x in V.holm([res['Y1'][p][3] for p in fam])])); res['objective'] = OBJ
    half = Xr.td <= sorted(Xr.td.unique())[Xr.td.nunique() // 2]
    res['halves_minus_hold'] = {p: [round(float((Xr[p] - Xr.HOLD)[half].mean()), 3), round(float((Xr[p] - Xr.HOLD)[~half].mean()), 3)] for p in ('P1', 'P2', 'P3')}
    res['p1_exit_share'] = round(float(Xr.p1_j.notna().mean()), 3)
    passing = [p for p in fam if res['Y1_holm'][p] < 0.10 and res['Y1'][p][0] > 0 and res['Y2'][p][0] > 0]
    res['passing'] = passing; res['pick'] = max(passing, key=lambda p: res['Y1'][p][0]) if passing else None
    json.dump(res, open(os.path.join(OUT, f'learn_{OBJ}.json'), 'w'), indent=1); print(json.dumps({k: res[k] for k in ('Y1', 'Y2', 'Y1_holm', 'halves_minus_hold', 'p1_exit_share', 'passing', 'pick')}, indent=1))
    print(json.dumps({p: res['describe_real'][p] for p in ('HOLD', 'P1', 'P3')}, indent=1))


def build():
    ids = set(pd.read_parquet(os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight', 'hold_learn.parquet'), columns=['eid']).eid)
    Tr, Rw = build_tag('learn', ids); os.makedirs(OUT, exist_ok=True)
    Tr.to_parquet(os.path.join(OUT, 'learn_trades.parquet')); Rw.to_parquet(os.path.join(OUT, 'learn_rows.parquet')); print('learn trades', len(Tr), 'rows', len(Rw))


def selftest():
    ok = 0; sec = np.arange(0, 60 * 60, 60) + T.RTH0; adr = 100.0
    # long from 100, R = 10, runs to 140 (0.40 ADR -> P2 breakeven at 0.30 ADR), then falls to the original stop at 90
    path = [100, 110, 120, 130, 140, 135, 125, 115, 105, 99, 92, 89] + [89] * 48; c = np.array(path, float); o = np.r_[100, c[:-1]]
    D = {'sec': sec, 'o': o, 'h': np.maximum(o, c) + .5, 'l': np.minimum(o, c) - .5, 'c': c, 'v': np.full(60, 100.0), 'buy': np.full(60, 50.0), 'sell': np.full(60, 50.0)}
    hold, p2, p2b, best, end, rows = walk(D, 0, 1, 100.0, 90.0, 10.0, adr, True)
    ok += end == 'STOP' and abs(hold - (90 - 100 - FEE - SLIP)) < 1e-9
    ok += abs(p2 - (1.0 - FEE - SLIP)) < 1e-9 and p2b < 11                 # breakeven + 1 pt hit on the way down, before the full stop
    ok += len(rows) > 0 and all(r['exit_now'] == 1 * (o[r['j'] + 1] - 100) - FEE - SLIP for r in rows)
    # causality: scrambling bars after j leaves row j's inputs unchanged (except exit_now, which is the next open)
    D2 = {k: (x.copy() if isinstance(x, np.ndarray) else x) for k, x in D.items()}; jj = rows[3]['j']
    for k in ('h', 'l', 'c', 'v', 'buy', 'sell'): D2[k][jj + 1:] = D2[k][jj + 1:] * 1.0 + 7.0
    D2['o'][jj + 2:] += 7.0; _, _, _, _, _, rows2 = walk(D2, 0, 1, 100.0, 90.0, 10.0, adr, True)
    r1 = next(r for r in rows if r['j'] == jj); r2 = next(r for r in rows2 if r['j'] == jj); ok += all(np.isclose(r1[k], r2[k]) for k in FEATS)
    # policies: a positive prediction at a row makes P1 take that row's exit
    Tr = pd.DataFrame([{'tid': 'a', 'eid': 'a', 'kind': 'real', 'td': 'x', 'sess': 'RTH', 'R': 10.0, 'hold': hold, 'p2': p2, 'p2_bar': p2b, 'run': best, 'end': end}])
    Rw = pd.DataFrame(rows).assign(tid='a'); pr = np.where(Rw.j == rows[2]['j'], 1.0, -1.0); X = policies(Tr, Rw, pr)
    ok += abs(X.P1.iloc[0] - rows[2]['exit_now']) < 1e-9 and abs(X.P3.iloc[0] - rows[2]['exit_now']) < 1e-9
    print(f'selftest {ok}/5'); return ok == 5


if __name__ == '__main__':
    if '--selftest' in sys.argv: sys.exit(0 if selftest() else 1)
    if '--build' in sys.argv: build()
    if '--learn' in sys.argv: learn()
