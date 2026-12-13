"""Register row 457 amendment M: THE TAPE AT THE SECOND ATTEMPT. Attempt-2 events (amendment L) are run as stage-1-style episodes through the SAME stage-2
input code (level_fight_inputs.prepare / day_rows / ep_rows, hr-022), then WHO WINS attempt 2 (held label) is fit: FULL+SEQ vs GEOM+SEQ, real vs fake.
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment M.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_attempt2.py --phase build | fit"""
import os, sys, json
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M
L = F.L; T = F.T
SEQ = ['A1_OVER', 'A2_RECOIL', 'A2_GAP', 'A2_SPEED_RATIO']
RES = {'BREAK2': 'BREAK', 'REJECT2': 'REJECT', 'NONE2': 'NONE'}


def attempt2_eps():
    """Attempt-2 episodes per (group, day) with the stage-1 zone facts (names, touch_n, n_zones_near, stage-1 res) joined on the zone itself."""
    X = pd.read_parquet(os.path.join(M.OUT, 'second_learn.parquet')); X = X[X.kind == 'ATTEMPT2'].copy()
    Z = pd.concat([pd.read_parquet(os.path.join(M.OUT, f'{tg}_episodes.parquet'), columns=['td', 't', 'lo', 'hi', 'side', 'names', 'touch_n', 'n_zones_near', 't_res'])
                   .assign(grp='REAL' if tg == 'learn' else 'FAKE') for tg in ('learn', 'learn_fake+0.37', 'learn_fake-0.37')], ignore_index=True)
    Z = Z.drop_duplicates(['grp', 'td', 't', 'lo', 'hi', 'side'])
    X = X.merge(Z, on=['grp', 'td', 't', 'lo', 'hi', 'side'], how='left', validate='many_to_one')
    X['a2'] = (X.t + X.bk_min + X.gap).astype(int); out = {}
    for r in X.itertuples():
        tr = int(r.a2 + r.dur2) if r.res2 in ('BREAK2', 'REJECT2') else None; res = RES[r.res2]
        ep = {'td': r.td, 't': int(r.a2), 'lo': r.lo, 'hi': r.hi, 'side': int(r.side), 'names': r.names, 'sess': T.sess_of(int(r.a2) * 60), 'touch_n': int(r.touch_n) + 1,
              'prior_outcome': (r.res1 if r.res1 in FI.PRIOR else 'NONE') if (r.t_res == r.t_res and r.t_res < r.a2) else 'NONE',    # stage-1 outcome only if KNOWN before attempt 2 (look 1248 leak fix)
              'n_zones_near': int(r.n_zones_near), 'res': res, 't_res': tr, 'adr': r.adr,
              'win_dir': (-int(r.side) if res == 'BREAK' else int(r.side)) if tr is not None else None, 'duration': (tr - int(r.a2)) if tr is not None else None,
              'held2': r.held2, 'A1_OVER': r.over, 'A2_RECOIL': r.recoil, 'A2_GAP': r.gap, 'A2_SPEED_RATIO': (r.sp2 / r.SP10) if r.SP10 and r.SP10 > 0 else np.nan, 't1': int(r.t)}
        out.setdefault((r.grp, r.td), []).append(ep)
    for k, v in out.items():                                                               # same zone, overlapping attempts: a later one would read the earlier one's
        v.sort(key=lambda e: e['t']); keep, end = [], {}                                   # final BOUNCE (PREV_*) before it is known, so drop the later one
        for e in v:
            key = ','.join(sorted(e['names'].split(',')))
            if key in end and end[key] >= e['t']: continue
            keep.append(e); end[key] = e['t_res'] if e['t_res'] is not None else e['t'] + F.HOLD
        out[k] = keep
    return out


def build():
    print('look', F.log_look('Row 457 amendment M build: attempt-2 episodes (amendment L) through the stage-2 input code (per-minute fight inputs + held who-wins labels)',
                             'NQ+ES ticks 2023-03-07..2025-06-30 (LEARN)', 0), flush=True)
    a, z = FI.ERAS['learn']; EP = attempt2_eps(); print('attempt-2 episodes', {g: sum(len(v) for (gg, _), v in EP.items() if gg == g) for g in ('REAL', 'FAKE')}, flush=True)
    path, B, Ls, args = FI.prepare(a, z, 4, 0.0); print('days prepared', len(args), flush=True)
    for grp in ('REAL', 'FAKE'):
        jobs = [(d, bars, EP[(grp, d)], cx) for d, bars, _, cx in args if (grp, d) in EP]
        H, Rz = [], []
        with Pool(4, initializer=L._init, initargs=(path,)) as P:
            for n, (h_, r_) in enumerate(P.imap(FI.day_rows, jobs, chunksize=2)):
                H += h_; Rz += r_
                if n % 100 == 0: print(grp, 'days', n, 'rows', len(H), flush=True)
        H = pd.DataFrame(H); E = pd.DataFrame([e for (g, _), v in EP.items() if g == grp for e in v])
        H = H.merge(E[['td', 't', 'held2', 'res'] + SEQ].rename(columns={'t': 'ep_t'}), on=['td', 'ep_t'], how='left')
        H.to_parquet(os.path.join(M.OUT, f'a2_{grp.lower()}_hazard.parquet')); print(grp, 'saved', len(H), 'rows', H.groupby(['td', 'ep_t']).ngroups, 'episodes', flush=True)


def rows(grp, held=True):
    H = pd.read_parquet(os.path.join(M.OUT, f'a2_{grp.lower()}_hazard.parquet')); H['eid'] = H.td + '#' + H.ep_t.astype(int).astype(str)
    if H.duplicated(['eid', 'u']).any():                                                     # two episodes sharing a start minute (fakes of both shifts): drop them
        bad = H[H.duplicated(['eid', 'u'], keep=False)].eid.unique(); H = H[~H.eid.isin(bad)]
    W = M.who_rows(H)
    if held: W = W[W.held2 == 1].copy()
    W['w'] = 1.0 / W.groupby('eid')['u'].transform('size'); return H, W.reset_index(drop=True)


def fit():
    print('look', M.log_look('Row 457 amendment M fit: WHO WINS the second attempt from the tape, FULL+SEQ vs GEOM+SEQ, held (M1) and raw (M2), real vs fake', 2), flush=True)
    out = {}; sets = {'FULL+SEQ': M.FULL + SEQ, 'GEOM+SEQ': M.GEOM + SEQ}
    for tgt, held in (('M1', True), ('M2', False)):
        per = {}
        for grp in ('REAL', 'FAKE'):
            H, W = rows(grp, held); months = sorted(set(x[:7] for x in H.td))
            P = {nm: M.oof_who('tree', H, W, cols, months) for nm, cols in sets.items()}
            y, w = W.yb.to_numpy(), W.w.to_numpy()
            _, La, Wd = M.day_sums(W.td, M.logloss(y, P['FULL+SEQ']), w); _, Lb, _ = M.day_sums(W.td, M.logloss(y, P['GEOM+SEQ']), w)
            r = M.block_ci(La, Lb, Wd); per[grp] = (W, P)
            out[f'{tgt}_{grp}'] = {'episodes': int(W.eid.nunique()), 'break_share': float(W.groupby('eid').yb.first().mean()), 'skill_pct': round(100 * r['skill'], 3),
                                  'ci_pct': [round(100 * x, 3) for x in r['skill_ci']]}
            days = sorted(W.td.unique()); mid = days[len(days) // 2]
            for lab, mk in (('half1', W.td < mid), ('half2', W.td >= mid)):
                m = mk.to_numpy(); _, A_, Wd_ = M.day_sums(W.td[m], M.logloss(y[m], P['FULL+SEQ'][m]), w[m]); _, B_, _ = M.day_sums(W.td[m], M.logloss(y[m], P['GEOM+SEQ'][m]), w[m])
                rr = M.block_ci(A_, B_, Wd_); out[f'{tgt}_{grp}'][lab] = [round(100 * rr['skill'], 3)] + [round(100 * x, 3) for x in rr['skill_ci']]
            print(tgt, grp, json.dumps(out[f'{tgt}_{grp}']), flush=True)
        (Wr, Pr), (Wf, Pf) = per['REAL'], per['FAKE']; days = np.array(sorted(set(Wr.td) | set(Wf.td)))
        def pd_(W, p, ww): d = pd.DataFrame({'td': W.td, 'l': M.logloss(W.yb.to_numpy(), p) * ww}).groupby('td').l.sum(); return d.reindex(days).fillna(0).to_numpy()
        rA, rB = pd_(Wr, Pr['FULL+SEQ'], Wr.w.to_numpy()), pd_(Wr, Pr['GEOM+SEQ'], Wr.w.to_numpy()); fA, fB = pd_(Wf, Pf['FULL+SEQ'], Wf.w.to_numpy()), pd_(Wf, Pf['GEOM+SEQ'], Wf.w.to_numpy())
        rng = np.random.default_rng(M.SEED); st = np.arange(0, len(days), 5); bs = []
        for _ in range(2000):
            ix = np.concatenate([np.arange(x, min(x + 5, len(days))) for x in rng.choice(st, len(st))]); bs.append((1 - rA[ix].sum() / rB[ix].sum()) - (1 - fA[ix].sum() / fB[ix].sum()))
        out[f'{tgt}_real_minus_fake'] = {'diff_pct': round(100 * ((1 - rA.sum() / rB.sum()) - (1 - fA.sum() / fB.sum())), 3), 'ci_pct': [round(100 * np.percentile(bs, 2.5), 3), round(100 * np.percentile(bs, 97.5), 3)]}
        print(tgt, 'real - fake', out[f'{tgt}_real_minus_fake'], flush=True)
        if tgt == 'M1':
            H, W = rows('REAL', True); months = sorted(set(x[:7] for x in H.td)); base = per['REAL'][1]['FULL+SEQ']
            for g, gc in list(M.GROUPS.items()) + [('SEQ', SEQ)]:
                p = M.oof_who('tree', H, W, [c for c in M.FULL + SEQ if c not in gc], months); y, w = W.yb.to_numpy(), W.w.to_numpy()
                _, La, Wd = M.day_sums(W.td, M.logloss(y, base), w); _, Lb, _ = M.day_sums(W.td, M.logloss(y, p), w); rr = M.block_ci(La, Lb, Wd)
                out[f'M1_no{g}'] = [round(100 * rr['skill'], 3)] + [round(100 * x, 3) for x in rr['skill_ci']]; print('M1 leave out', g, out[f'M1_no{g}'], flush=True)
    json.dump(out, open(os.path.join(M.OUT, 'a2_fit.json'), 'w'), indent=1)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['build', 'fit']); a = ap.parse_args()
    build() if a.phase == 'build' else fit()
