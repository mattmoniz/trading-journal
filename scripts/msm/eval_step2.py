"""Evaluation of docs/MSM_STEP2_PREREG_20261116.md (frozen; sha checked against scratch/msm/step2/freeze.json). EXPLORE only. Logs the ledger look FIRST (scripts/msm/log_look.mjs).
Usage: scratch/.venv/bin/python scripts/msm/eval_step2.py [--null-draws 10] -> scratch/msm/step2/{labels.parquet, results.json, output.txt, oof_*.parquet}"""
import os, sys, json, hashlib, argparse, datetime
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, cv, features as F, features2 as F2, eval_head1 as E1
from labels import activity_label, trade_label
from fills import REALISTIC, STRESS
ROOT = store.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'step2'); PREREG = os.path.join(ROOT, 'docs', 'MSM_STEP2_PREREG_20261116.md')
BASE = F.B_COLS + ['x_sigma']; CAND = BASE + [c for c in F.X_COLS if c != 'x_sigma'] + F2.ALL
LOG = []


QUIET = '--dry' in sys.argv


def say(*a):
    s = ' '.join(str(x) for x in a); LOG.append(s)
    if not QUIET: print(s, flush=True)


def labels_for(args):
    d, evs = args; s = store.load_session(d)
    if s is None: return []
    sec, px = s.sec.values, s.price.values; out = []
    for t, kind, sigma, close in evs:
        row = dict(date=d, dec_sec=t, kind=kind)
        for H in (60, 15):
            u = sigma * np.sqrt(H) * close; y, up, dn, to = activity_label(sec, px, t, H, u); row[f'y{H}'] = y; row[f'to{H}'] = int(to)
        u = sigma * np.sqrt(60) * close
        for band in (REALISTIC, STRESS):
            for side, nm in ((1, 'L'), (-1, 'S')):
                r = trade_label(sec, px, t, 60, u, side, 2.0, band, True); row[f'd_{band.name[0]}{nm}'] = r['dollars'] if r else np.nan
        out.append(row)
    return out


def cell(D, ycol, kind, wcol, wf=False):
    pb, pm, ch = cv.run_outer(D, BASE, CAND, ycol, wcol, kind)
    y, w = D[ycol].values, D[wcol].values; g, ci, p = cv.gain_ci(D, y, pb, pm, kind, w)
    ci5 = cv.gain_ci(D, y, pb, pm, kind, w, nb=4000, block_days=5)[1]; ci10 = cv.gain_ci(D, y, pb, pm, kind, w, nb=4000, block_days=10)[1]
    dates = sorted(D.date.unique()); h = (D.date < dates[len(dates) // 2]).values
    halves = [float(1 - np.sum(cv.loss(y[m], pm[m], kind) * w[m]) / np.sum(cv.loss(y[m], pb[m], kind) * w[m])) for m in (h, ~h)]
    red = D.assign(r=(cv.loss(y, pb, kind) - cv.loss(y, pm, kind)) * w).groupby('date').r.sum(); top5 = float(red.nlargest(5).sum() / red.sum()) if red.sum() > 0 else None
    out = dict(n=len(D), dates=D.date.nunique(), gain=g, ci95=ci, ci95_block5=ci5, ci95_block10=ci10, p_one_sided=p, halves=halves, top5_day_share=top5, classes=ch)
    wfp = None
    if wf: out['walk_forward'], wb, wfp = cv.walk_forward(D, BASE, CAND, ycol, wcol, kind)
    return out, pb, pm, wfp


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--null-draws', type=int, default=10); ap.add_argument('--dry', action='store_true'); A = ap.parse_args(); os.makedirs(OUT, exist_ok=True)
    if A.dry: OUT = os.path.join(OUT, 'dry'); os.makedirs(OUT, exist_ok=True); A.null_draws = 1      # harness check only: 40 dates, nothing reported
    fz = json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'step2', 'freeze.json'))); sha = hashlib.sha256(open(PREREG, 'rb').read()).hexdigest()
    if sha != fz['prereg_sha256']: sys.exit('step-2 prereg changed since the freeze: stopping')
    import subprocess
    o = dict(family='msm_step2_20261116', dataWindow='explore 2023-03-07..2025-05-16 (msm tick store)' + (' DRY harness 40 dates' if A.dry else ''), kind='EXPLORE', tests=0 if A.dry else 5, label='Step 2: wider library beyond ridge(B + sigma) (5 Q1 cells) + compression x ES-divergence (Q2)', script='scripts/msm/eval_step2.py', prereg='docs/MSM_STEP2_PREREG_20261116.md')
    r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0: sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']; say('look', look, 'prereg sha', sha[:16], datetime.datetime.now().isoformat(timespec='seconds'))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet')); ev = ev[(ev.date >= '2023-03-07') & (ev.date <= '2025-05-16')]
    bad, unsafe, roll, thin = E1.exclusions(mn); ev = ev[~ev.date.isin(bad | unsafe | roll | thin)]
    if A.dry: ev = ev[ev.date.isin(sorted(ev.date.unique())[22:62])]
    jobs = [(d, list(zip(g.dec_sec, g.kind, g.sigma, g.close))) for d, g in ev.groupby('date')]
    with Pool(8) as pool: lab = pd.DataFrame([x for rows in pool.imap(labels_for, jobs) for x in rows])
    lab.to_parquet(os.path.join(OUT, 'labels.parquet'))
    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet')); f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
    df0 = f1.merge(f2, on=['date', 'dec_sec'], how='inner').merge(lab, on=['date', 'dec_sec', 'kind'], how='inner'); say('rows', len(df0), df0.groupby('kind').size().to_dict())
    res = dict(look=look, prereg_sha256=sha, cells={}); oof = {}
    pops = {k: df0[df0.kind == k].sort_values(['date', 'dec_sec']).reset_index(drop=True) for k in ('CUSUM', 'RANDOM')}
    for k, D in pops.items():
        for H in (60, 15): D[f'w{H}'] = cv.uniqueness(D, H)
    for key, (pop, ycol, kind, H, wf) in {'CUSUM_y60': ('CUSUM', 'y60', 'reg', 60, True), 'CUSUM_to60': ('CUSUM', 'to60', 'clf', 60, False), 'CUSUM_y15': ('CUSUM', 'y15', 'reg', 15, False),
                                         'CUSUM_to15': ('CUSUM', 'to15', 'clf', 15, False), 'RANDOM_y60': ('RANDOM', 'y60', 'reg', 60, False), 'RANDOM_to60': ('RANDOM', 'to60', 'clf', 60, False)}.items():
        D = pops[pop].dropna(subset=[ycol]).reset_index(drop=True); c, pb, pm, wfp = cell(D, ycol, kind, f'w{H}', wf); res['cells'][key] = c; oof[key] = (D, pb, pm, wfp)
        pd.DataFrame({'date': D.date, 'dec_sec': D.dec_sec, 'y': D[ycol], 'pb': pb, 'pm': pm}).to_parquet(os.path.join(OUT, f'oof_{key}.parquet'))
        say(f"{key}: N {c['n']} / {c['dates']} dates, gain {c['gain']:+.4f} [{c['ci95'][0]:+.4f}, {c['ci95'][1]:+.4f}] p {c['p_one_sided']:.4f}; 5d-block {c['ci95_block5']}, 10d-block {c['ci95_block10']}; halves {c['halves'][0]:+.4f} / {c['halves'][1]:+.4f}"
            + (f"; walk-forward {c['walk_forward']:+.4f}" if wf else '') + f"; classes {c['classes']}; top5 {c['top5_day_share']}")
    # Q2: compression x ES divergence at untested extremes
    D, pb, pm, wfp = oof['CUSUM_y60']; D = D.assign(pred=wfp)       # WALK-FORWARD predictions (causal), not the k-fold OOF (Hydrogen)
    D = D[np.isfinite(D.pred)].reset_index(drop=True)
    daily_pred = D.groupby('date').pred.apply(list); dl = sorted(daily_pred.index); pct = np.full(len(D), np.nan)
    for i, d in enumerate(dl):
        if i < 60: continue
        hist = np.concatenate([daily_pred[x] for x in dl[:i]]); m = (D.date == d).values; pct[m] = np.searchsorted(np.sort(hist), D.pred.values[m]) / len(hist)
    D['pct'] = pct
    rth = mn[(mn.sec >= store.RTH_OPEN_S) & (mn.sec < store.RTH_CLOSE_S)]
    def untested_near(row):
        g = rth[(rth.date == row.date) & (rth.sec + 60 <= row.dec_sec)]; hi, lo = (g.h.max(), g.l.min()) if len(g) else (np.nan, np.nan)
        for c in ('s_pdh', 's_pdl', 's_onh', 's_onl'):                     # IB extremes dropped: they ARE today's range (prereg section 5)
            v = getattr(row, c)
            if np.isfinite(v) and abs(v) <= 0.5:
                L = row.price_now + v * row.U
                if not (lo <= L <= hi): return True
        return False
    evx = ev[ev.kind == 'CUSUM'][['date', 'dec_sec', 'close', 'sigma']]
    D = D.merge(evx, on=['date', 'dec_sec'], how='left'); D['price_now'] = D.close; D['U'] = D.close * D.sigma * np.sqrt(60)
    cand = D[(D.pct > 0.8) & (np.sign(D.e_div30.fillna(0)) != 0)]
    cand = cand[np.array([untested_near(r) for r in cand.itertuples()], dtype=bool)] if len(cand) else cand
    s = np.sign(cand.e_div30.values)
    q2 = {}
    for band in ('R', 'S'):
        L, S_ = cand[f'd_{band}L'].values, cand[f'd_{band}S'].values; dd = np.where(s > 0, L - S_, S_ - L); ok = np.isfinite(dd)
        if ok.sum() < 2: q2[band] = dict(n=int(ok.sum()), mean_diff=None, ci95=[None, None], p_two_sided=1.0, halves=[None, None], side_dollars=None); continue
        g = pd.DataFrame({'date': cand.date.values[ok], 'x': dd[ok]}).groupby('date').x.agg(['sum', 'count']).values
        obs = g[:, 0].sum() / g[:, 1].sum(); rng = np.random.default_rng(cv.SEED); n = len(g); bs = np.empty(10000)
        for i in range(10000): k = np.bincount(rng.integers(0, n, n), minlength=n); bs[i] = (k @ g[:, 0]) / (k @ g[:, 1])
        dts = sorted(cand.date.unique()); hh = cand.date.values[ok] < dts[len(dts) // 2]
        q2[band] = dict(n=int(ok.sum()), dates=int(n), mean_diff=float(obs), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], p_two_sided=float(min(1.0, 2 * (min((bs <= 0).sum(), (bs >= 0).sum()) + 1) / (len(bs) + 1))),
                        halves=[float(dd[ok][hh].mean()) if hh.any() else None, float(dd[ok][~hh].mean()) if (~hh).any() else None], side_dollars=float(np.where(s > 0, L, S_)[ok].mean()))
    res['Q2'] = q2; say('Q2 (REALISTIC):', q2['R']); say('Q2 (STRESS):', q2['S'])
    # Holm over the 4 counted Q1 tests (CUSUM cells); Q2 is its own family at alpha 0.05; RANDOM y60 is a sign check
    tests = {k: res['cells'][k]['p_one_sided'] for k in res['cells'] if k.startswith('CUSUM')}
    run = 0; holm = {}
    for r_, (p, k) in enumerate(sorted((v, k) for k, v in tests.items())): run = max(run, min(1.0, p * (len(tests) - r_))); holm[k] = run
    res['holm'] = holm; say('Holm:', {k: round(v, 4) for k, v in holm.items()})
    # placebos on the primary cell
    D0 = pops['CUSUM'].dropna(subset=['y60']).reset_index(drop=True); rng = np.random.default_rng(cv.SEED + 7)
    P = D0.copy(); P['y60'] = P.groupby('date').y60.transform(lambda x: x.sample(frac=1, random_state=int(rng.integers(1e9))).values)
    pb, pm, _ = cv.run_outer(P, BASE, CAND, 'y60', 'w60', 'reg'); res['placebo_perm'] = dict(zip(['gain', 'ci95', 'p'], cv.gain_ci(P, P.y60.values, pb, pm, 'reg', P.w60.values, nb=4000)))
    say('placebo within-date permutation:', res['placebo_perm'])
    extra = [c for c in CAND if c not in BASE]; null = []
    for i in range(A.null_draws):
        Q = D0.copy(); Q[extra] = Q[extra].values[rng.permutation(len(Q))]
        pb, pm, _ = cv.run_outer(Q, BASE, CAND, 'y60', 'w60', 'reg'); null.append(1 - np.sum(cv.loss(Q.y60.values, pm, 'reg') * Q.w60.values) / np.sum(cv.loss(Q.y60.values, pb, 'reg') * Q.w60.values)); say(f'null draw {i}: {null[-1]:+.4f}')
    real = res['cells']['CUSUM_y60']['gain']; res['null'] = dict(draws=null, mean=float(np.mean(null)), sd=float(np.std(null, ddof=1)), beats_2sd=bool(real > np.mean(null) + 2 * np.std(null, ddof=1)))
    say('random-column null:', res['null'])
    c = res['cells']['CUSUM_y60']; rr = res['cells']['RANDOM_y60']; pp = res['placebo_perm']
    res['Q1_PASS'] = bool(holm['CUSUM_y60'] < 0.05 and c['ci95'][0] > 0 and min(c['halves']) > 0 and c['walk_forward'] > 0 and rr['gain'] > 0 and pp['ci95'][0] <= 0 and res['null']['beats_2sd'])
    q = q2['R']; res['Q2_PASS'] = bool(q['mean_diff'] is not None and q['p_two_sided'] < 0.05 and (q['ci95'][0] > 0 or q['ci95'][1] < 0) and q['halves'][0] is not None and q['halves'][1] is not None and np.sign(q['halves'][0]) == np.sign(q['halves'][1]) == np.sign(q['mean_diff']))
    say('Q1:', 'PASS' if res['Q1_PASS'] else 'NOT PASSED', '| Q2:', 'PASS' if res['Q2_PASS'] else 'NOT PASSED')
    json.dump(res, open(os.path.join(OUT, 'results.json'), 'w'), indent=1, default=float); open(os.path.join(OUT, 'output.txt'), 'w').write('\n'.join(LOG) + '\n')
    # descriptive: drop-group ablation on the primary cell
    D = pops['CUSUM'].dropna(subset=['y60']).reset_index(drop=True); abl = {}
    for gname, cols in list(F2.GROUPS.items()) + [('X_step1_extras', [c for c in F.X_COLS if c != 'x_sigma'])]:
        keep = [c for c in CAND if c not in cols]; pb, pm, _ = cv.run_outer(D, BASE, keep, 'y60', 'w60', 'reg')
        abl[gname] = float(1 - np.sum(cv.loss(D.y60.values, pm, 'reg') * D.w60.values) / np.sum(cv.loss(D.y60.values, pb, 'reg') * D.w60.values)); say(f'without {gname}: gain {abl[gname]:+.4f} (full {real:+.4f})')
    res['ablation_without_group'] = abl
    json.dump(res, open(os.path.join(OUT, 'results.json'), 'w'), indent=1, default=float); open(os.path.join(OUT, 'output.txt'), 'w').write('\n'.join(LOG) + '\n')
