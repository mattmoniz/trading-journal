"""Register row 457 amendment J follow-up: re-run WHO WINS on the skid-aware label (HELD_BREAK / HELD_REJECT / SKID).
T1 = P(HELD_BREAK) among held episodes; T2 = P(SKID) among resolved. Tree, blocked month CV, FULL / CTX vs GEOM (stage-3 machinery, hr-022).
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment J follow-up. Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_tristate.py"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight_models as M


def main():
    print('look', M.log_look('Row 457 amendment J follow-up: WHO WINS on the skid-aware label (T1 held break vs held reject, T2 skid vs held), tree FULL / CTX vs GEOM', 2), flush=True)
    H, Rz, E = M.load('learn'); S = pd.read_parquet(os.path.join(M.OUT, 'skid_learn.parquet')); S = S[(S.grp == 'REAL') & S.ret30.notna()]
    S['eid'] = S.td + '#' + S.t.astype(int).astype(str); lab = S.set_index('eid')
    W0 = M.who_rows(H); W0 = W0[W0.eid.isin(lab.index)].copy(); W0['ret'] = lab.ret30.reindex(W0.eid).to_numpy()
    months = sorted(set(x[:7] for x in H.td)); out = {}
    for tgt in ('T1', 'T2'):
        if tgt == 'T1': W = W0[W0.ret == 0].copy()                                         # yb (BREAK) unchanged: held break vs held reject
        else: W = W0.copy(); W['yb'] = W.ret.astype(int)
        W['w'] = 1.0 / W.groupby('eid')['u'].transform('size'); W = W.reset_index(drop=True)
        P = {nm: M.oof_who('tree', H, W, M.SETS[nm], months) for nm in ('FULL', 'CTX', 'GEOM')}
        y, w = W.yb.to_numpy(), W.w.to_numpy(); r = {'episodes': int(W.eid.nunique()), 'rows': int(len(W)), 'y_share': float(W.groupby('eid').yb.first().mean())}
        for a, b in (('FULL', 'GEOM'), ('CTX', 'GEOM'), ('FULL', 'CTX')):
            _, La, Wd = M.day_sums(W.td, M.logloss(y, P[a]), w); _, Lb, _ = M.day_sums(W.td, M.logloss(y, P[b]), w); r[f'{a}_vs_{b}'] = M.block_ci(La, Lb, Wd)
        cst = np.full(len(W), np.nan)                                                      # constant = the training folds' episode share (no skill)
        f = M.fold_of(W.td.to_numpy(), months)
        for k in range(M.NFOLD): cst[f == k] = W[f != k].groupby('eid').yb.first().mean()
        _, La, Wd = M.day_sums(W.td, M.logloss(y, P['GEOM']), w); _, Lb, _ = M.day_sums(W.td, M.logloss(y, cst), w); r['GEOM_vs_CONST'] = M.block_ci(La, Lb, Wd)
        out[tgt] = r; print(tgt, json.dumps(r), flush=True)
    json.dump(out, open(os.path.join(M.OUT, 'learn_tristate.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
