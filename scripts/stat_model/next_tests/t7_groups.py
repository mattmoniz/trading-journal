"""T7 WHICH INPUT GROUPS CARRY v2's SKILL (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md Addenda A-C + Amendment 1 M10-M13; register row 235).
Groups: scratch/stat_model/next_tests/t7_groups.json (10 groups, every frozen input exactly once, asserted here).
  --nq     NQ (spent; one EXPLORE look): full v2 on seeds 101-103 and 104-106 (seed-noise floor = the 10 splits of the 6 full seeds into two
           triples, 95th percentile of |pooled IC difference|), each group-ablated arm on seeds 101-103; s averaged over an arm's seeds.
           Paired statistic per group = hour-cell rank IC (ablated) minus (full 101-103) from per-session contributions, 5-day blocks.
           CANDIDATE iff: 90% lower bound > 0 AND gain > noise floor AND same sign in >= 5 of 7 test years; PICK = the largest pooled gain.
           Writes t7_nq.json and t7_selection.json (the pick or 'none'). Commit t7_selection.json BEFORE --es.
  --shap ROOT  TreeSHAP of s per fold model (seed 101, fold models retrained; parity vs saved v2 s reported): phi_s = (phi_long - phi_short) / 2,
           group value = mean over events of |sum of phi_s in the group|, shares per test year, stability, fired-only view, group phi correlations.
           Label-free (no outcome statistic); ES SHAP is allowed before the ES look (M10) and is logged as a tests=0 look because training reads labels.
  --es     the ONE ES confirmation (refuses unless t7_selection.json is committed and unchanged; its commit hash goes into the look): full vs
           ablated on seeds 101-103, paired hour-cell IC difference (ablated minus full), one-sided > 0 (Holm key 'primary'); R reported only.
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t7_groups.py --nq | --shap NQ|ES | --es"""
import argparse
import itertools
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402
import train_v2 as V  # noqa: E402

SEEDS_A, SEEDS_B = (101, 102, 103), (104, 105, 106)
SEL = os.path.join(C.OUT, 't7_selection.json')


def setup(root):
    ev, F = V.load(root)
    cols = [c for c in F.columns if c not in V.EXCLUDE]
    if json.load(open(V.feature_list_path(root)))['columns'] != cols:
        sys.exit('v2 feature columns differ from the frozen list')
    groups = json.load(open(os.path.join(C.OUT, 't7_groups.json')))['groups'][root]
    flat = [n for g in groups.values() for n in g]
    assert sorted(flat) == sorted(cols) and len(flat) == len(set(flat)), 'group map does not cover the frozen list exactly once'
    return ev, F, cols, groups


def labels_and_weights(root, ev, F):
    L = V.load_labels(root, ev, V.adr_cost(ev), V.POINT_USD[root])
    Lw = L[L.band == 'STRESS'].assign(session='GLOBEX', w_adr=V.W, h_min=120).reset_index(drop=True)
    uw = V.T1.uniqueness(Lw)
    wts = {s: pd.Series(uw[(Lw.side == s).to_numpy()], index=Lw.eid[Lw.side == s].to_numpy()) for s in (1, -1)}
    return L, wts


def run_arm(F, L, cols, wts, seeds):
    """s per test event averaged over seeds (train_v2.run_folds with only random_state changed; hr-022)."""
    keep = V.LGB['random_state']; out = None
    try:
        for sd in seeds:
            V.LGB['random_state'] = sd
            P, _ = V.run_folds(F, L, cols, wts)
            P = P[['eid', 'trade_date', 'decision_ts', 'fold', 's', 'thr']].set_index('eid')
            out = P.rename(columns={'s': f's_{sd}', 'thr': f'thr_{sd}'}) if out is None else out.join(P[['s', 'thr']].rename(columns={'s': f's_{sd}', 'thr': f'thr_{sd}'}), how='inner')
    finally:
        V.LGB['random_state'] = keep
    out['s'] = out[[f's_{sd}' for sd in seeds]].mean(1)
    return out.reset_index()


def ic_contrib(P, y):
    """Hour-cell rank IC and its per-session contributions (train_v2.rank_ic's formula with ET-hour cells)."""
    yy = y.reindex(P.eid).to_numpy(); ok = np.isfinite(yy) & np.isfinite(P.s.to_numpy())
    s_, y_, sess, g = P.s.to_numpy()[ok], yy[ok], P.trade_date.astype(str).to_numpy()[ok], V.cells_hour(P)[ok]
    a = pd.Series(s_).groupby(g).rank(pct=True); b = pd.Series(y_).groupby(g).rank(pct=True)
    a = a - a.groupby(g).transform('mean'); b = b - b.groupby(g).transform('mean')
    xp = a * b; den = np.sqrt((a * a).sum() * (b * b).sum())
    daily = (xp.groupby(sess).sum() / den * len(np.unique(sess))).sort_index()
    return float(xp.sum() / den), daily


def paired(Pa, Pb, y):
    """IC(a) - IC(b) on the same events, per-session contributions, 5-day blocks: point, 90% lower bound, one-sided p (> 0), per test year."""
    common_e = np.intersect1d(Pa.eid, Pb.eid)
    Pa, Pb = Pa[Pa.eid.isin(common_e)].sort_values('eid').reset_index(drop=True), Pb[Pb.eid.isin(common_e)].sort_values('eid').reset_index(drop=True)
    ia, da = ic_contrib(Pa, y); ib, db = ic_contrib(Pb, y)
    d = (da - db).dropna()
    r = C.mean_ci(d.to_numpy(), d.index.to_numpy())
    years = {}
    for f in sorted(Pa.fold.astype(str).unique()):
        m = Pa.fold.astype(str) == f
        years[f] = ic_contrib(Pa[m.to_numpy()], y)[0] - ic_contrib(Pb[(Pb.fold.astype(str) == f).to_numpy()], y)[0]
    return dict(ic_a=ia, ic_b=ib, gain=ia - ib, lo90=r['lo90'], p=r['p'], by_year=years)


def r_change(F, L, cols_abl, cols_full, wts):
    """Reported only (prereg T7): mean STRESS net R of the fired trades, ablated minus full, both single-seed (101) with their own thresholds."""
    keep = V.LGB['random_state']; out = {}
    try:
        V.LGB['random_state'] = 101
        for k, cc in (('abl', cols_abl), ('full', cols_full)):
            P, _ = V.run_folds(F, L, cc, wts)
            T = V.fire(P, L); out[k] = float(T.R_STRESS.mean()) if len(T) else np.nan; out[k + '_n'] = len(T)
    finally:
        V.LGB['random_state'] = keep
    out['diff'] = out['abl'] - out['full']
    return out


def nq():
    ev, F, cols, groups = setup('NQ')
    look = C.log_look('T7', 'group ablation on NQ (spent): 10 groups x 3 seeds, full x 6 seeds (noise floor)', '2019-12-14..2026-11-30 NQ Globex', tests=0)
    L, wts = labels_and_weights('NQ', ev, F)
    y = L[(L.band == 'STRESS') & (L.side == 1)].set_index('eid').R_gross
    full_seeds = {sd: run_arm(F, L, cols, wts, (sd,)) for sd in SEEDS_A + SEEDS_B}
    b0 = full_seeds[SEEDS_A[0]]
    full_a = b0[['eid', 'trade_date', 'decision_ts', 'fold', 'thr']].assign(
        s=np.mean([full_seeds[sd].set_index('eid').s.reindex(b0.eid).to_numpy() for sd in SEEDS_A], 0))
    noise = []
    six = SEEDS_A + SEEDS_B
    for tri in itertools.combinations(six, 3):
        if 101 not in tri:
            continue                                                       # each split once
        rest = tuple(s for s in six if s not in tri)
        pa = full_seeds[tri[0]][['eid', 'trade_date', 'decision_ts', 'fold']].assign(s=np.mean([full_seeds[s].set_index('eid').s.reindex(full_seeds[tri[0]].eid).to_numpy() for s in tri], 0))
        pb = full_seeds[rest[0]][['eid', 'trade_date', 'decision_ts', 'fold']].assign(s=np.mean([full_seeds[s].set_index('eid').s.reindex(full_seeds[rest[0]].eid).to_numpy() for s in rest], 0))
        noise.append(abs(ic_contrib(pa, y)[0] - ic_contrib(pb, y)[0]))
    floor = float(np.quantile(noise, 0.95))
    res = dict(look=look, noise_floor_95=floor, noise_diffs=noise, ic_full=ic_contrib(full_a, y)[0], groups={})
    for g, names in groups.items():
        arm = run_arm(F, L, [c for c in cols if c not in names], wts, SEEDS_A)
        r = paired(arm, full_a, y)
        r['mean_R_change_seed101'] = r_change(F, L, [c for c in cols if c not in names], cols, wts)
        pos_years = sum(1 for v in r['by_year'].values() if np.sign(v) == np.sign(r['gain']) and v != 0)
        r['candidate'] = bool(r['lo90'] > 0 and r['gain'] > floor and pos_years >= 5)
        r['same_sign_years'] = pos_years
        res['groups'][g] = r
        print(g, json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items() if k != 'by_year'}), flush=True)
    cands = {g: r['gain'] for g, r in res['groups'].items() if r['candidate']}
    pick = max(cands, key=cands.get) if cands else None
    json.dump(res, open(os.path.join(C.OUT, 't7_nq.json'), 'w'), indent=1, default=float)
    json.dump(dict(pick=pick, candidates=cands, rule='Amendment 1 M11', nq_look=look), open(SEL, 'w'), indent=1)
    print('PICK', pick, '-> commit it BEFORE --es (scratch/ is gitignored): git add -f', os.path.relpath(SEL, C.ROOT), 'scratch/stat_model/next_tests/t7_groups.json')


def shap(root):
    import lightgbm
    ev, F, cols, groups = setup(root)
    look = C.log_look('T7', f'SHAP shares {root} (label-free diagnostic; training reads labels)', '2019-12-14..2026-11-30 ' + root, tests=0)
    L, wts = labels_and_weights(root, ev, F)
    stash = []
    base = lightgbm.LGBMRegressor

    class Rec(base):
        def predict(self, X, *a, **k):
            stash.append((X.index.to_numpy(), super().predict(X, pred_contrib=True)))
            return super().predict(X, *a, **k)
    lightgbm.LGBMRegressor = Rec
    try:
        P, _ = V.run_folds(F, L, cols, wts)                                  # v2's own seed, so the parity gate can hold
    finally:
        lightgbm.LGBMRegressor = base
    saved = pd.read_parquet(os.path.join(C.SM, 'v2_preds_ES_skill.parquet' if root == 'ES' else 'v2_preds_NQ_describe.parquet'))
    mm = P.merge(saved[['eid', 's']], on='eid', suffixes=('', '_v2'))
    parity = dict(corr=float(np.corrcoef(mm.s, mm.s_v2)[0, 1]), side_agree=float((np.sign(mm.s) == np.sign(mm.s_v2)).mean()))
    phi, base_s = {}, {}
    for i in range(0, len(stash), 2):                                        # run_folds fits side +1 then side -1 per fold, folds in order
        (ix, cl), (_, cs) = stash[i], stash[i + 1]
        ps = (cl[:, :-1] - cs[:, :-1]) / 2.0; bs = (cl[:, -1] - cs[:, -1]) / 2.0
        for j, e in enumerate(F.eid.to_numpy()[ix]):
            if e not in phi:                                                 # MF2: a warm-up row is an EARLIER fold's test event: keep that fold's
                phi[e], base_s[e] = ps[j], bs[j]                             # out-of-sample attribution, never a later in-sample one
    eids = P.eid.to_numpy()
    M = np.vstack([phi[e] for e in eids]); col_ix = {c: i for i, c in enumerate(cols)}
    add_err = float(np.max(np.abs(M.sum(1) + np.array([base_s[e] for e in eids]) - P.s.to_numpy())))
    if add_err > 1e-6:
        sys.exit(f'SHAP additivity failed (max |sum phi_s + base - s| = {add_err}): attributions are not of the scored model')
    G = pd.DataFrame({g: np.abs(M[:, [col_ix[n] for n in names]].sum(1)) for g, names in groups.items()})
    G['fold'] = P.fold.astype(str).to_numpy(); G['fired'] = (P.s.abs() >= P.thr).to_numpy()

    def shares(X):
        t = X.drop(columns=['fold', 'fired']).groupby(X.fold).mean()
        return t.div(t.sum(1), axis=0)
    sh, shf = shares(G), shares(G[G.fired])
    stab = {g: dict(mean_share=float(sh[g].mean()), min_over_mean=float(sh[g].min() / sh[g].mean()), years_top3=int((sh.rank(1, ascending=False)[g] <= 3).sum()))
            for g in groups}
    gphi = pd.DataFrame({g: M[:, [col_ix[n] for n in names]].sum(1) for g, names in groups.items()})
    res = dict(look=look, root=root, parity_vs_saved_v2=parity, additivity_max_err=add_err, shares_by_year=sh.round(4).to_dict(), shares_fired_by_year=shf.round(4).to_dict(),
               stability=stab, group_phi_corr=gphi.corr().round(3).to_dict(), note='reliance, not skill: SHAP never nominates a drop (M13 d)')
    json.dump(res, open(os.path.join(C.OUT, f't7_shap_{root}.json'), 'w'), indent=1, default=float)
    print(json.dumps(dict(parity=parity, mean_shares={g: round(v['mean_share'], 3) for g, v in stab.items()}), default=float))


def es():
    if not os.path.exists(SEL):
        sys.exit('t7_selection.json missing: run --nq first')
    rel = os.path.relpath(SEL, C.ROOT)
    h = subprocess.run(['git', 'log', '-1', '--format=%H', '--', rel], cwd=C.ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', rel], cwd=C.ROOT).returncode
    if not h or dirty:
        sys.exit('t7_selection.json is not committed (or changed since its commit): commit it before the ES look')
    sel = json.load(open(SEL))
    if not sel.get('pick'):
        json.dump(dict(primary=dict(p=1.0), note='no NQ candidate: no ES look (counts as p = 1 in the family)'), open(os.path.join(C.OUT, 't7_es_confirm.json'), 'w'), indent=1)
        print('no candidate: nothing to confirm'); return
    ev, F, cols, groups = setup('ES')
    look = C.log_look('T7', f"ES confirmation of dropping {sel['pick']}", '2019-12-14..2026-11-30 ES Globex', tests=1, extra={'selectionCommit': h})
    L, wts = labels_and_weights('ES', ev, F)
    y = L[(L.band == 'STRESS') & (L.side == 1)].set_index('eid').R_gross
    full = run_arm(F, L, cols, wts, SEEDS_A)
    abl = run_arm(F, L, [c for c in cols if c not in groups[sel['pick']]], wts, SEEDS_A)
    r = paired(abl, full, y)
    json.dump(dict(look=look, pick=sel['pick'], selection_commit=h, primary=dict(p=r['p'], gain=r['gain'], lo90=r['lo90']), detail=r),
              open(os.path.join(C.OUT, 't7_es_confirm.json'), 'w'), indent=1, default=float)
    print(json.dumps(r, default=float))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--nq', action='store_true'); ap.add_argument('--shap', choices=['NQ', 'ES']); ap.add_argument('--es', action='store_true')
    a = ap.parse_args()
    if a.nq:
        nq()
    if a.shap:
        shap(a.shap)
    if a.es:
        es()


if __name__ == '__main__':
    main()
