"""The ONE sealed-year spend for Head 1 (docs/MSM_HEAD1_SEALED_PREREG_20261117.md). Two phases so the freeze is real:
  predict : fit FLEX-BASE, CAND (and the reported ridge arms) on EXPLORE, predict the sealed events' inputs, write scratch/msm/sealed/predictions.parquet + its sha256 to freeze.json. Reads NO sealed label.
  spend   : checks the prereg and predictions hashes, spends the sealed look ONCE (spendSealedLook via log_look.mjs kind SEALED), computes the sealed labels and every statistic.
  --dry   : the whole pipeline on an EXPLORE split (train < 2024-09-01, 'sealed' = 2024-09-01..2025-05-16) under a zero-test EXPLORE look; writes to scratch/msm/sealed/dry/.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/eval_sealed.py predict|spend [--dry]"""
import os, sys, json, hashlib, subprocess, argparse, datetime
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, cv, eval_head1 as E1, eval_step2 as E2
ROOT = store.ROOT; PREREG = os.path.join(ROOT, 'docs', 'MSM_HEAD1_SEALED_PREREG_20261117.md')
EXPLORE = ('2023-03-07', '2025-05-16'); SEALED = ('2025-05-17', '2026-06-14'); DRY_SPLIT = '2024-09-01'
CELLS = {'CUSUM_y60': ('CUSUM', 'y60', 'reg', 60), 'CUSUM_to60': ('CUSUM', 'to60', 'clf', 60), 'CUSUM_y15': ('CUSUM', 'y15', 'reg', 15), 'CUSUM_to15': ('CUSUM', 'to15', 'clf', 15),
         'RANDOM_y60': ('RANDOM', 'y60', 'reg', 60)}
RIDGE_B = E2.F.B_COLS; LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)


def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def look(kind, tests, label, dry):
    o = dict(family='msm_head1_sealed_20261117' + ('_dry' if dry else ''), dataWindow=('explore 2024-09-01..2025-05-16 DRY harness' if dry else 'sealed_2025-05-17_2026-06-14'), kind=kind, tests=tests, label=label,
             script='scripts/msm/eval_sealed.py', prereg='docs/MSM_HEAD1_SEALED_PREREG_20261117.md')
    r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0: sys.exit('LOOK NOT LOGGED / SEALED ALREADY SPENT: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def frame(dry):
    """Events with all inputs (tagged _sealed files: explore + sealed), the exclusions applied, split into train (explore) and test ('sealed')."""
    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth_sealed.parquet')); f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth_sealed.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth_sealed.parquet'))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')); mn = mn[mn.date <= SEALED[1]]
    bad, unsafe, roll, thin = E1.exclusions(mn)
    df = f1.merge(f2, on=['date', 'dec_sec'], how='inner').merge(ev[['date', 'dec_sec', 'kind', 'sigma', 'close']], on=['date', 'dec_sec', 'kind'], how='inner')
    df = df[~df.date.isin(bad | unsafe | roll | thin)]
    if dry: tr = df[(df.date >= EXPLORE[0]) & (df.date < DRY_SPLIT)]; te = df[(df.date >= DRY_SPLIT) & (df.date <= EXPLORE[1])]
    else: tr = df[(df.date >= EXPLORE[0]) & (df.date <= EXPLORE[1])]; te = df[(df.date >= SEALED[0]) & (df.date <= SEALED[1])]
    return tr.sort_values(['date', 'dec_sec']).reset_index(drop=True), te.sort_values(['date', 'dec_sec']).reset_index(drop=True)


def explore_labels():
    return pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'step2', 'labels.parquet'))[['date', 'dec_sec', 'kind', 'y60', 'to60', 'y15', 'to15']]


def label_frame(te):
    jobs = [(d, list(zip(g.dec_sec, g.kind, g.sigma, g.close))) for d, g in te.groupby('date')]
    with Pool(2) as pool: lab = pd.DataFrame([x for rows in pool.imap(E2.labels_for, jobs) for x in rows])
    return lab[['date', 'dec_sec', 'kind', 'y60', 'to60', 'y15', 'to15']]



def _wy(df, H):
    df = df.copy(); df['w'] = cv.uniqueness(df, H); return df


def walk(tr, te, lab, dry):
    """Expanding monthly walk-forward over the TEST months: each month's FLEX-BASE and CAND fitted on explore + the earlier test months (choices inside each window); CUSUM y60."""
    A = pd.concat([tr.merge(explore_labels(), on=['date', 'dec_sec', 'kind']), te.merge(lab, on=['date', 'dec_sec', 'kind'])], ignore_index=True)
    A = A[A.kind == 'CUSUM'].dropna(subset=['y60']).sort_values(['date', 'dec_sec']).reset_index(drop=True); A = _wy(A, 60)
    test_months = sorted(te.date.str[:7].unique()); yy, pf, pc, ww = [], [], [], []
    for mo in test_months:
        T = A[A.date < mo + '-01']; S = A[A.date.str[:7] == mo]
        if not len(S): continue
        pf.append(cv.fit_predict(T, S, E2.BASE, E2.BASE, 'y60', 'w', 'reg')[0]); pc.append(cv.fit_predict(T, S, E2.BASE, E2.CAND, 'y60', 'w', 'reg')[0]); yy.append(S.y60.values); ww.append(S.w.values)
    return gain(np.concatenate(yy), np.concatenate(pf), np.concatenate(pc), 'reg', np.concatenate(ww))


def null_b(tr, te, D, draws=20):
    """Random-column null with the FROZEN CAND model: all CAND-only inputs jointly row-permuted across the test events; one explore fit predicts the original and every permuted copy."""
    T = _wy(tr.merge(explore_labels(), on=['date', 'dec_sec', 'kind']).query("kind == 'CUSUM'").dropna(subset=['y60']).sort_values(['date', 'dec_sec']).reset_index(drop=True), 60)
    S0 = te[te.kind == 'CUSUM'].merge(D[['date', 'dec_sec', 'y60', 'w', 'p_flex', 'p_cand']], on=['date', 'dec_sec']).reset_index(drop=True)
    extra = [c for c in E2.CAND if c not in E2.BASE]; rng = np.random.default_rng(cv.SEED + 33); parts = [S0.assign(draw=-1)]
    for i in range(draws):
        Q = S0.copy(); Q[extra] = Q[extra].values[rng.permutation(len(Q))]; parts.append(Q.assign(draw=i))
    S = pd.concat(parts, ignore_index=True); pred = cv.fit_predict(T, S, E2.BASE, E2.CAND, 'y60', 'w', 'reg')[0]; S['pc'] = pred
    o = S[S.draw == -1]; real = gain(o.y60.values, o.p_flex.values, o.pc.values, 'reg', o.w.values); refit_matches = bool(np.allclose(o.pc.values, o.p_cand.values, atol=1e-9))
    nulls = [gain(g.y60.values, g.p_flex.values, g.pc.values, 'reg', g.w.values) for i, g in S[S.draw >= 0].groupby('draw')]
    return dict(real=real, draws=nulls, mean=float(np.mean(nulls)), sd=float(np.std(nulls, ddof=1)), beats_2sd=bool(real > np.mean(nulls) + 2 * np.std(nulls, ddof=1)), refit_reproduces_frozen=refit_matches)


def secondary(te, lab):
    """Hydrogen's design, reported: 6-fold CV INSIDE the test year (FLEX-BASE and CAND both re-chosen per fold), CUSUM y60."""
    D = _wy(te.merge(lab, on=['date', 'dec_sec', 'kind']).query("kind == 'CUSUM'").dropna(subset=['y60']).sort_values(['date', 'dec_sec']).reset_index(drop=True), 60)
    _, pf, _ = cv.run_outer(D, E2.BASE, E2.BASE, 'y60', 'w', 'reg'); _, pc, _ = cv.run_outer(D, E2.BASE, E2.CAND, 'y60', 'w', 'reg')
    g, ci, p = cv.gain_ci(D, D.y60.values, pf, pc, 'reg', D.w.values); return dict(gain=g, ci95=ci, p=p)


def news_lead(P, lab):
    """Reported (prereg section 4): FOMC / NFP window residuals of the frozen ridge(B + sigma) y60 forecast on the test-period CUSUM events."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts')); from ml_meta_labeling.db import get_connection
    c = get_connection(); cur = c.cursor(); cur.execute("SELECT event_date::text, event_type FROM event_calendar WHERE event_type IN ('FOMC_DECISION', 'NFP')"); ev = cur.fetchall(); c.close()
    fomc = {d for d, t in ev if t == 'FOMC_DECISION'}; nfp = {d for d, t in ev if t == 'NFP'}
    D = P[P.cell == 'CUSUM_y60'].merge(lab, on=['date', 'dec_sec', 'kind']).dropna(subset=['y60']); D['res'] = D.y60 - D.p_ridge_bs; T = 72000; out = {}
    for nm, days, lo, hi in (('fomc_contains_1300_1359', fomc, T - 3600, T), ('fomc_pre_lull_before_1300', fomc, 0, T - 3600), ('fomc_after_1400_1459', fomc, T, T + 3600), ('nfp_0930_1029', nfp, 55800, 59400)):
        x = D[D.date.isin(days) & (D.dec_sec >= lo) & (D.dec_sec < hi)]
        if not len(x): out[nm] = dict(n=0); continue
        dm = x.groupby('date').res.mean(); out[nm] = dict(n=len(x), days=int(x.date.nunique()), multiplier=float(np.exp(x.res.mean())), days_positive=int((dm > 0).sum()), days_negative=int((dm < 0).sum()))
    return out


def predict(dry):
    out = os.path.join(ROOT, 'scratch', 'msm', 'sealed', 'dry' if dry else ''); os.makedirs(out, exist_ok=True)
    tr, te = frame(dry); lab = explore_labels(); tr = tr.merge(lab, on=['date', 'dec_sec', 'kind'], how='inner')
    say('train events', len(tr), tr.date.nunique(), 'dates; test events', len(te), te.date.nunique(), 'dates (no test label read)')
    rows = []
    for key, (pop, ycol, kind, H) in CELLS.items():
        T = tr[tr.kind == pop].dropna(subset=[ycol]).reset_index(drop=True); T['w'] = cv.uniqueness(T, H); S = te[te.kind == pop].reset_index(drop=True)
        p_flex, c_flex, _, p_rb = cv.fit_predict(T, S, E2.BASE, E2.BASE, ycol, 'w', kind)
        p_cand, c_cand, _, _ = cv.fit_predict(T, S, E2.BASE, E2.CAND, ycol, 'w', kind)
        _, _, _, p_rb0 = cv.fit_predict(T, S, RIDGE_B, RIDGE_B, ycol, 'w', kind, classes=('ridge',))      # reported: ridge(B), to check ridge(B + sigma) vs ridge(B) on the sealed year
        say(f'{key}: FLEX-BASE class {c_flex}, CAND class {c_cand}')
        rows.append(pd.DataFrame({'cell': key, 'date': S.date, 'dec_sec': S.dec_sec, 'kind': S.kind, 'p_flex': p_flex, 'p_cand': p_cand, 'p_ridge_bs': p_rb, 'p_ridge_b': p_rb0}))
    P = pd.concat(rows, ignore_index=True); pf = os.path.join(out, 'predictions.parquet'); P.to_parquet(pf)
    fz = dict(prereg_sha256=sha(PREREG), predictions_sha256=sha(pf), commit=subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, cwd=ROOT).stdout.strip(), frozen_at=datetime.datetime.now().isoformat(timespec='seconds'))
    json.dump(fz, open(os.path.join(out, 'freeze.json'), 'w'), indent=1); say('FROZEN', fz)


def gain(y, a, b, kind, w):
    return float(1 - np.sum(cv.loss(y, b, kind) * w) / np.sum(cv.loss(y, a, kind) * w))


def spend(dry):
    out = os.path.join(ROOT, 'scratch', 'msm', 'sealed', 'dry' if dry else ''); fz = json.load(open(os.path.join(out, 'freeze.json')))
    if sha(PREREG) != fz['prereg_sha256'] or sha(os.path.join(out, 'predictions.parquet')) != fz['predictions_sha256']: sys.exit('prereg or predictions changed since the freeze: stopping')
    lid = look('EXPLORE' if dry else 'SEALED', 0 if dry else 4, ('DRY harness of ' if dry else '') + 'Head 1 sealed spend: CAND vs FLEX-BASE, frozen explore models, 4 CUSUM cells + checks', dry)
    say('look', lid, 'at', datetime.datetime.now().isoformat(timespec='seconds'))
    tr, te = frame(dry); lab = label_frame(te); lab.to_parquet(os.path.join(out, 'labels.parquet'))
    P = pd.read_parquet(os.path.join(out, 'predictions.parquet')); res = dict(look=lid, freeze=fz, cells={})
    for key, (pop, ycol, kind, H) in CELLS.items():
        D = P[P.cell == key].merge(lab, on=['date', 'dec_sec', 'kind'], how='inner').dropna(subset=[ycol]).sort_values(['date', 'dec_sec']).reset_index(drop=True); D['w'] = cv.uniqueness(D, H)
        y, w = D[ycol].values, D.w.values; g, ci, p = cv.gain_ci(D, y, D.p_flex.values, D.p_cand.values, kind, w)
        dts = sorted(D.date.unique()); h = (D.date < dts[len(dts) // 2]).values
        c = dict(n=len(D), dates=D.date.nunique(), gain=g, ci95=ci, p_one_sided=p, halves=[gain(y[m], D.p_flex.values[m], D.p_cand.values[m], kind, w[m]) for m in (h, ~h)],
                 ridge_bsigma_vs_ridge_b=gain(y, D.p_ridge_b.values, D.p_ridge_bs.values, kind, w), cand_vs_ridge_bsigma=gain(y, D.p_ridge_bs.values, D.p_cand.values, kind, w))
        res['cells'][key] = c; say(f"{key}: N {c['n']} / {c['dates']} dates, CAND vs FLEX-BASE {g:+.4f} [{ci[0]:+.4f}, {ci[1]:+.4f}] p {p:.4f}; halves {c['halves'][0]:+.4f} / {c['halves'][1]:+.4f}; reported: ridge(B+sigma) vs ridge(B) {c['ridge_bsigma_vs_ridge_b']:+.4f}, CAND vs ridge(B+sigma) {c['cand_vs_ridge_bsigma']:+.4f}")
    run = 0; holm = {}
    for r_, (p, k) in enumerate(sorted((res['cells'][k]['p_one_sided'], k) for k in res['cells'] if k.startswith('CUSUM'))): run = max(run, min(1.0, p * (4 - r_))); holm[k] = run
    res['holm'] = holm; say('Holm', holm)
    # placebo (a): sealed y60 permuted ACROSS dates within 30-minute RTH clock buckets, frozen predictions
    D = P[P.cell == 'CUSUM_y60'].merge(lab, on=['date', 'dec_sec', 'kind']).dropna(subset=['y60']).sort_values(['date', 'dec_sec']).reset_index(drop=True); D['w'] = cv.uniqueness(D, 60)
    D['bk'] = np.minimum(((D.dec_sec - store.RTH_OPEN_S) // 1800).astype(int), 10); rng = np.random.default_rng(cv.SEED + 21); pa = []
    for i in range(10):
        Q = D.copy(); Q['y60'] = Q.groupby('bk').y60.transform(lambda x: x.sample(frac=1, random_state=int(rng.integers(1e9))).values)
        pa.append(cv.gain_ci(Q, Q.y60.values, Q.p_flex.values, Q.p_cand.values, 'reg', Q.w.values, nb=2000))
    gains = [x[0] for x in pa]; res['placebo_across_dates'] = dict(gains=gains, mean=float(np.mean(gains)), ci95_lower_mean=float(np.mean([x[1][0] for x in pa])))
    say('placebo (a) across-date permutation within 30-min buckets: mean gain', round(np.mean(gains), 4), 'mean CI lower', round(res['placebo_across_dates']['ci95_lower_mean'], 4))
    res['walk_forward'] = walk(tr, te, lab, dry); say('walk-forward over the test months (CAND vs FLEX-BASE, CUSUM y60):', res['walk_forward'])
    res['null'] = null_b(tr, te, D); say('placebo (b) random-column null:', {k: v for k, v in res['null'].items() if k != 'draws'})
    pd.DataFrame(res['cells']).to_json(os.path.join(out, 'cells.json'))
    c = res['cells']['CUSUM_y60']
    res['PASS'] = bool(holm['CUSUM_y60'] < 0.05 and c['ci95'][0] > 0 and min(c['halves']) > 0 and res['walk_forward'] > 0 and res['cells']['RANDOM_y60']['gain'] > 0
                       and res['placebo_across_dates']['ci95_lower_mean'] <= 0 and res['null']['beats_2sd'])
    say('SEALED HEAD 1:', 'PASS' if res['PASS'] else 'NOT PASSED')
    dump = lambda: (json.dump(res, open(os.path.join(out, 'results.json'), 'w'), indent=1, default=float), open(os.path.join(out, 'output.txt'), 'w').write('\n'.join(LOG) + '\n'))
    dump()                                                       # checkpoint: the gating result is saved before the reported extras run (Hydrogen pre-spend review)
    try: res['news_lead'] = news_lead(P, lab)
    except Exception as e: res['news_lead'] = dict(error=str(e)[:300])
    say('news-timing lead (reported):', res['news_lead']); dump()
    res['secondary_within_test_cv'] = secondary(te, lab); say('secondary (6-fold CV inside the test year, CAND vs FLEX-BASE, CUSUM y60):', res['secondary_within_test_cv'])
    json.dump(res, open(os.path.join(out, 'results.json'), 'w'), indent=1, default=float); open(os.path.join(out, 'output.txt'), 'w').write('\n'.join(LOG) + '\n')



if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('phase', choices=['predict', 'spend']); ap.add_argument('--dry', action='store_true'); A = ap.parse_args()
    predict(A.dry) if A.phase == 'predict' else spend(A.dry)
