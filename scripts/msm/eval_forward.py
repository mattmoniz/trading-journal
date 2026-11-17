"""Head 1 forward reads (docs/MSM_HEAD1_FORWARD_PREREG_20261117.md). Phases (same freeze discipline as eval_sealed.py, whose helpers are reused):
  predict : fit DEPLOY (explore + sealed) CAND / FLEX-BASE / ridge arms and load the FROZEN-EXPLORE predictions route; predict every forward-era event's inputs; hash to scratch/msm/forward/freeze.json. No forward label read.
  read R1 : check hashes, log ONE counted FORWARD look, compute the forward labels for 2026-06-15..2026-11-16, and the R1 statistics.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/eval_forward.py predict|r1"""
import os, sys, json, hashlib, subprocess, argparse, datetime, pickle
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, cv, eval_head1 as E1, eval_step2 as E2, eval_sealed as ES
ROOT = store.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'forward'); PREREG = os.path.join(ROOT, 'docs', 'MSM_HEAD1_FORWARD_PREREG_20261117.md')
TRAIN = ('2023-03-07', '2026-06-14'); R1 = ('2026-06-15', '2026-11-16'); LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)


def frame():
    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth_fwd.parquet')); f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth_fwd.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth_fwd.parquet'))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')); mn = mn[mn.date <= R1[1]]
    bad, unsafe, roll, thin = E1.exclusions(mn)
    df = f1.merge(f2, on=['date', 'dec_sec'], how='inner').merge(ev[['date', 'dec_sec', 'kind', 'sigma', 'close']], on=['date', 'dec_sec', 'kind'], how='inner')
    df = df[~df.date.isin(bad | unsafe | roll | thin)]
    tr = df[(df.date >= TRAIN[0]) & (df.date <= TRAIN[1])]; te = df[(df.date >= R1[0]) & (df.date <= R1[1])]
    return tr.sort_values(['date', 'dec_sec']).reset_index(drop=True), te.sort_values(['date', 'dec_sec']).reset_index(drop=True)


def train_labels():
    a = ES.explore_labels(); b = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'sealed', 'labels.parquet'))[['date', 'dec_sec', 'kind', 'y60', 'to60', 'y15', 'to15']]
    return pd.concat([a, b], ignore_index=True).drop_duplicates(['date', 'dec_sec', 'kind'])


def predict():
    os.makedirs(os.path.join(OUT, 'models'), exist_ok=True); tr, te = frame(); tr = tr.merge(train_labels(), on=['date', 'dec_sec', 'kind'], how='inner')
    say('train events', len(tr), tr.date.nunique(), 'dates (explore + sealed); forward events', len(te), te.date.nunique(), 'dates (no forward label read)'); rows = []
    for key, (pop, ycol, kind, H) in ES.CELLS.items():
        T = tr[tr.kind == pop].dropna(subset=[ycol]).reset_index(drop=True); T['w'] = cv.uniqueness(T, H); S = te[te.kind == pop].reset_index(drop=True)
        TX = T[T.date <= '2025-05-16'].reset_index(drop=True)                     # FROZEN-EXPLORE refit (deterministic: the sealed spend showed the refit reproduces the frozen predictions)
        MF = cv.FittedModel(T, E2.BASE, E2.BASE, ycol, 'w', kind); MC = cv.FittedModel(T, E2.BASE, E2.CAND, ycol, 'w', kind); MB = cv.FittedModel(T, ES.RIDGE_B, ES.RIDGE_B, ycol, 'w', kind, classes=('ridge',))
        for nm, m in (('flex', MF), ('cand', MC), ('ridge_b', MB)): pickle.dump(m, open(os.path.join(OUT, 'models', f'{key}_{nm}.pkl'), 'wb'))      # frozen DEPLOY models for R2 and the live sidecar
        p_flex, c1, p_rbs = MF.predict(S), MF.cls, MF.base_predict(S); p_cand, c2 = MC.predict(S), MC.cls; p_rb = MB.base_predict(S)
        x_flex = cv.fit_predict(TX, S, E2.BASE, E2.BASE, ycol, 'w', kind)[0]; x_cand = cv.fit_predict(TX, S, E2.BASE, E2.CAND, ycol, 'w', kind)[0]
        say(f'{key}: DEPLOY classes FLEX {c1}, CAND {c2}')
        rows.append(pd.DataFrame({'cell': key, 'date': S.date, 'dec_sec': S.dec_sec, 'kind': S.kind, 'p_flex': p_flex, 'p_cand': p_cand, 'p_ridge_bs': p_rbs, 'p_ridge_b': p_rb, 'x_flex': x_flex, 'x_cand': x_cand}))
    P = pd.concat(rows, ignore_index=True); pf = os.path.join(OUT, 'predictions_r1.parquet'); P.to_parquet(pf)
    miss = te[E2.CAND].isna().mean(); models = {f: ES.sha(os.path.join(OUT, 'models', f)) for f in sorted(os.listdir(os.path.join(OUT, 'models')))}
    fz = dict(prereg_sha256=ES.sha(PREREG), predictions_sha256=ES.sha(pf), model_sha256=models, commit=subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, cwd=ROOT).stdout.strip(),
                                              frozen_at=datetime.datetime.now().isoformat(timespec='seconds'), forward_missing_inputs_over_5pct={k: float(v) for k, v in miss[miss > 0.05].items()})
    json.dump(fz, open(os.path.join(OUT, 'freeze.json'), 'w'), indent=1); say('FROZEN', fz)


def read_r1():
    fz = json.load(open(os.path.join(OUT, 'freeze.json')))
    if ES.sha(PREREG) != fz['prereg_sha256'] or ES.sha(os.path.join(OUT, 'predictions_r1.parquet')) != fz['predictions_sha256']: sys.exit('prereg or predictions changed since the freeze')
    o = dict(family='msm_head1_forward_r1_20261117', dataWindow='forward 2026-06-15..2026-11-16 (replay read R1)', kind='FORWARD', tests=1, label='Head 1 R1 replay read: DEPLOY CAND vs FLEX-BASE, CUSUM y60', script='scripts/msm/eval_forward.py', prereg='docs/MSM_HEAD1_FORWARD_PREREG_20261117.md')
    r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0: sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    say('look', json.loads(r.stdout.strip().splitlines()[-1])['id'], datetime.datetime.now().isoformat(timespec='seconds'))
    tr, te = frame(); lab = ES.label_frame(te); lab.to_parquet(os.path.join(OUT, 'labels_r1.parquet')); P = pd.read_parquet(os.path.join(OUT, 'predictions_r1.parquet')); res = dict(freeze=fz, cells={})
    for key, (pop, ycol, kind, H) in ES.CELLS.items():
        D = P[P.cell == key].merge(lab, on=['date', 'dec_sec', 'kind']).dropna(subset=[ycol]).sort_values(['date', 'dec_sec']).reset_index(drop=True); D['w'] = cv.uniqueness(D, H)
        y, w = D[ycol].values, D.w.values; g, ci, p = cv.gain_ci(D, y, D.p_flex.values, D.p_cand.values, kind, w)
        dts = sorted(D.date.unique()); h = (D.date < dts[len(dts) // 2]).values
        c = dict(n=len(D), dates=D.date.nunique(), gain=g, ci95=ci, p_one_sided=p, halves=[ES.gain(y[m], D.p_flex.values[m], D.p_cand.values[m], kind, w[m]) for m in (h, ~h)],
                 ridge_bsigma_vs_ridge_b=ES.gain(y, D.p_ridge_b.values, D.p_ridge_bs.values, kind, w), frozen_explore_gain=ES.gain(y, D.x_flex.values, D.x_cand.values, kind, w),
                 deploy_cand_vs_frozen_cand=ES.gain(y, D.x_cand.values, D.p_cand.values, kind, w))
        if key == 'CUSUM_y60':
            D['res'] = y - D.p_cand.values; c['calibration_by_month'] = {k: float(v) for k, v in D.groupby(D.date.str[:7]).res.mean().items()}
            D['sig_t'] = pd.qcut(D.merge(te[['date', 'dec_sec', 'kind', 'x_sigma']], on=['date', 'dec_sec', 'kind'], how='left').x_sigma.values, 3, labels=['low', 'mid', 'high'])
            c['calibration_by_sigma_tercile'] = {str(k): float(v) for k, v in D.groupby('sig_t', observed=True).res.mean().items()}
            c['split_2026_10_12'] = [ES.gain(y[m], D.p_flex.values[m], D.p_cand.values[m], kind, w[m]) for m in ((D.date < '2026-10-12').values, (D.date >= '2026-10-12').values)]
        res['cells'][key] = c; say(f"{key}: N {c['n']} / {c['dates']} dates, DEPLOY CAND vs FLEX-BASE {g:+.4f} [{ci[0]:+.4f}, {ci[1]:+.4f}] halves {c['halves'][0]:+.4f} / {c['halves'][1]:+.4f}; ridge(B+sigma) vs ridge(B) {c['ridge_bsigma_vs_ridge_b']:+.4f}; FROZEN-EXPLORE {c['frozen_explore_gain']:+.4f}; DEPLOY vs FROZEN CAND {c['deploy_cand_vs_frozen_cand']:+.4f}")
    tr_all, _ = frame(); sealed_rows = tr_all[tr_all.date >= '2025-05-17']
    res['missing_inputs'] = {k: dict(forward=float(te[k].isna().mean()), sealed=float(sealed_rows[k].isna().mean())) for k in E2.CAND if te[k].isna().mean() > 0.02 or sealed_rows[k].isna().mean() > 0.02}
    say('missing inputs forward vs sealed (> 2%):', {k: (round(v['forward'], 3), round(v['sealed'], 3)) for k, v in res['missing_inputs'].items()})
    c = res['cells']['CUSUM_y60']; res['R1_PASS'] = bool(c['gain'] > 0 and c['ci95'][0] > 0 and min(c['halves']) > 0); say('R1:', 'PASS' if res['R1_PASS'] else 'NOT PASSED')
    say('calibration by sigma tercile:', {k: round(v, 3) for k, v in c['calibration_by_sigma_tercile'].items()}); say('calibration by month (mean residual of DEPLOY CAND, log units):', {k: round(v, 3) for k, v in c['calibration_by_month'].items()}, '| split at 2026-10-12:', [round(x, 4) for x in c['split_2026_10_12']])
    try: res['news_lead'] = ES.news_lead(P, lab)
    except Exception as e: res['news_lead'] = dict(error=str(e)[:300])
    say('news-timing (reported):', res['news_lead'])
    json.dump(res, open(os.path.join(OUT, 'results_r1.json'), 'w'), indent=1, default=float); open(os.path.join(OUT, 'output_r1.txt'), 'w').write('\n'.join(LOG) + '\n')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('phase', choices=['predict', 'r1']); A = ap.parse_args()
    predict() if A.phase == 'predict' else read_r1()
