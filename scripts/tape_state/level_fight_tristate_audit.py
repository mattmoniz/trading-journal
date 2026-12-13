"""Row 457 amendment J follow-up AUDIT of T1 (held break vs held reject): halves, fake zones, fight minute, leave-one-group-out. Prereg amendment J follow-up."""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight_models as M


def held_rows(H, lab):
    W = M.who_rows(H); W = W[W.eid.isin(lab.index)].copy(); W['ret'] = lab.reindex(W.eid).to_numpy(); W = W[W.ret == 0].copy()
    W['w'] = 1.0 / W.groupby('eid')['u'].transform('size'); return W.reset_index(drop=True)


def gain(W, pa, pb, mask=None):
    m = np.ones(len(W), bool) if mask is None else np.asarray(mask); y, w = W.yb.to_numpy()[m], W.w.to_numpy()[m]
    _, La, Wd = M.day_sums(W.td[m], M.logloss(y, pa[m]), w); _, Lb, _ = M.day_sums(W.td[m], M.logloss(y, pb[m]), w); r = M.block_ci(La, Lb, Wd)
    return {'skill_pct': round(100 * r['skill'], 3), 'ci_pct': [round(100 * x, 3) for x in r['skill_ci']], 'days': r['days']}


def main():
    print('look', M.log_look('Row 457 amendment J follow-up AUDIT of T1: halves, fake zones, fight minute, leave-one-group-out (described, no new counted test)', 0), flush=True)
    S = pd.read_parquet(os.path.join(M.OUT, 'skid_learn.parquet')); S = S[S.ret30.notna()]; out = {}
    R = S[S.grp == 'REAL']; lab_r = pd.Series(R.ret30.to_numpy(), index=R.td + '#' + R.t.astype(int).astype(str))
    H, _, _ = M.load('learn'); months = sorted(set(x[:7] for x in H.td)); W = held_rows(H, lab_r)
    P = {nm: M.oof_who('tree', H, W, M.SETS[nm], months) for nm in ('FULL', 'GEOM')}
    W['p_full'], W['p_geom'] = P['FULL'], P['GEOM']; W.to_parquet(os.path.join(M.OUT, 'learn_tristate_t1_oof.parquet'))
    days = sorted(W.td.unique()); mid = days[len(days) // 2]; m_ = (W.u - W.eid.str.split('#').str[1].astype(int)).to_numpy()
    out['all'] = gain(W, P['FULL'], P['GEOM']); out['half1'] = gain(W, P['FULL'], P['GEOM'], W.td < mid); out['half2'] = gain(W, P['FULL'], P['GEOM'], W.td >= mid)
    for lab_, mk in (('min0-2', m_ <= 2), ('min3-9', (m_ >= 3) & (m_ <= 9)), ('min10+', m_ >= 10)): out[lab_] = gain(W, P['FULL'], P['GEOM'], mk)
    for s in ('RTH', 'GLX'): out[s] = gain(W, P['FULL'], P['GEOM'], W.sess == s)
    print('REAL', json.dumps(out), flush=True)
    for g, gc in M.GROUPS.items():
        p = M.oof_who('tree', H, W, [c for c in M.FULL if c not in gc], months); out[f'no{g}'] = gain(W, P['FULL'], p); print(g, out[f'no{g}'], flush=True)
    Fk = S[S.grp == 'FAKE']; Fk = Fk[~Fk.duplicated(['td', 't'], keep=False)]; lab_f = pd.Series(Fk.ret30.to_numpy(), index=Fk.td + '#' + Fk.t.astype(int).astype(str))
    Hs = []
    for sh in ('+0.37', '-0.37'):
        H_, _, _ = M.load(f'learn_fake{sh}'); Hs.append(H_)
    HF = pd.concat(Hs, ignore_index=True)                                                  # ambiguous keys already dropped from lab_f
    HF = HF[HF.eid.isin(lab_f.index)]
    two = HF.groupby('eid').u.apply(lambda x: x.duplicated().any()); HF = HF[~HF.eid.isin(two[two].index)]        # an eid present in both shifts -> drop
    WF = held_rows(HF, lab_f); PF = {nm: M.oof_who('tree', HF, WF, M.SETS[nm], months) for nm in ('FULL', 'GEOM')}
    out['FAKE_all'] = gain(WF, PF['FULL'], PF['GEOM']); out['FAKE_episodes'] = int(WF.eid.nunique()); print('FAKE', out['FAKE_all'], out['FAKE_episodes'], flush=True)
    json.dump(out, open(os.path.join(M.OUT, 'learn_tristate_audit.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
