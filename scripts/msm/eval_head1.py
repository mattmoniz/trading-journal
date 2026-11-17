"""Evaluation of docs/MSM_HEAD1_PREREG_20261116.md (frozen). EXPLORE only. Logs the ledger look FIRST (through scripts/msm/log_look.mjs) and refuses to run if that fails or the prereg is not frozen.
Usage: scratch/.venv/bin/python scripts/msm/eval_head1.py [--placebo-draws 20] -> scratch/msm/head1/{labels.parquet, oof.parquet, results.json, output.txt}"""
import os, sys, json, hashlib, subprocess, argparse, datetime
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'lib'))
import store, features as F
from labels import activity_label
from sklearn.linear_model import Ridge, LogisticRegression
import lightgbm as lgb
import nq_roll_stitch as NRS
ROOT = store.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'head1'); PREREG = os.path.join(ROOT, 'docs', 'MSM_HEAD1_PREREG_20261116.md')
EXPLORE = ('2023-03-07', '2025-05-16'); HS = (60, 15); K = 6; NB = 10000; SEED = 20261116
LGB = dict(objective=None, num_leaves=15, learning_rate=0.03, min_data_in_leaf=200, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, seed=SEED, num_threads=8)


def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)


def log_look(tests, label):
    o = dict(family='msm_head1_20261116', dataWindow='explore 2023-03-07..2025-05-16 (msm tick store)', kind='EXPLORE', tests=tests, label=label, script='scripts/msm/eval_head1.py', prereg='docs/MSM_HEAD1_PREREG_20261116.md')
    r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0: sys.exit('LOOK NOT LOGGED, stopping: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def labels_for(args):
    d, evs = args; s = store.load_session(d)
    if s is None: return []
    sec = s.sec.values; px = s.price.values; out = []
    for e in evs:
        row = dict(date=d, dec_sec=e[0], kind=e[1])
        for H in HS:
            u = e[2] * np.sqrt(H) * e[3]; y, up, dn, to = activity_label(sec, px, e[0], H, u)
            row[f'y{H}'] = y; row[f'to{H}'] = int(to)
        out.append(row)
    return out


def uniqueness(df, H):
    w = np.ones(len(df))
    for d, g in df.groupby('date'):
        a = (g.dec_sec.values // 60).astype(int); b = a + H; lo = a.min(); c = np.zeros(b.max() - lo + 1)
        for x, y in zip(a, b): c[x - lo:y - lo] += 1
        w[df.index.get_indexer(g.index)] = [np.mean(1.0 / c[x - lo:y - lo]) for x, y in zip(a, b)]
    return w


def folds(dates):
    blocks = np.array_split(np.array(dates), K); out = []
    for i, tb in enumerate(blocks):
        test = set(tb); emb = set()
        if i + 1 < K: emb = set(blocks[i + 1][:1])          # embargo: the first session after the test block
        out.append((test, emb))
    return out


def fit_linear(Xtr, ytr, wtr, Xte, kind):
    med = np.nanmedian(Xtr, axis=0); Xtr = np.where(np.isnan(Xtr), med, Xtr); Xte = np.where(np.isnan(Xte), med, Xte)
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-12; Xtr = (Xtr - mu) / sd; Xte = (Xte - mu) / sd
    n = len(ytr); cut = [int(n * q) for q in (0.25, 0.5, 0.75, 1.0)]; best = None
    for a in ([0.1, 1, 10, 100, 1000] if kind == 'reg' else [0.01, 0.1, 1, 10]):
        sc = []
        for j in range(3):                                   # inner time-ordered 3-fold on the training fold: train on the first part, score the next quarter
            tr, te = slice(0, cut[j]), slice(cut[j], cut[j + 1])
            m = Ridge(alpha=a) if kind == 'reg' else LogisticRegression(C=a, max_iter=2000)
            m.fit(Xtr[tr], ytr[tr], sample_weight=wtr[tr])
            if kind == 'reg': sc.append(np.mean((m.predict(Xtr[te]) - ytr[te]) ** 2))
            else: p = np.clip(m.predict_proba(Xtr[te])[:, 1], 1e-6, 1 - 1e-6); sc.append(-np.mean(ytr[te] * np.log(p) + (1 - ytr[te]) * np.log(1 - p)))
        if best is None or np.mean(sc) < best[0]: best = (np.mean(sc), a)
    m = Ridge(alpha=best[1]) if kind == 'reg' else LogisticRegression(C=best[1], max_iter=2000)
    m.fit(Xtr, ytr, sample_weight=wtr)
    return m.predict(Xte) if kind == 'reg' else m.predict_proba(Xte)[:, 1]


def fit_lgb(tr, te, cols, ycol, kind, wcol):
    dates = sorted(tr.date.unique()); cut = dates[int(len(dates) * 0.8)]
    a, v = tr[tr.date < cut], tr[tr.date >= cut]
    p = dict(LGB, objective='regression' if kind == 'reg' else 'binary')
    ds = lgb.Dataset(a[cols].values, a[ycol].values, weight=a[wcol].values); dv = lgb.Dataset(v[cols].values, v[ycol].values, weight=v[wcol].values)
    m = lgb.train(p, ds, 2000, valid_sets=[dv], callbacks=[lgb.early_stopping(100, verbose=False)])
    best = m.best_iteration or 2000
    m2 = lgb.train(p, lgb.Dataset(tr[cols].values, tr[ycol].values, weight=tr[wcol].values), best)       # refit on the whole training fold at the early-stopped size
    return m2.predict(te[cols].values), best


def run_cv(df, ycol, kind, xcols, wcol):
    dates = sorted(df.date.unique()); oof_b = np.full(len(df), np.nan); oof_m = np.full(len(df), np.nan); its = []
    for test, emb in folds(dates):
        te = df.date.isin(test).values; tr = ~df.date.isin(test | emb).values
        T, S = df[tr], df[te]
        oof_b[te] = fit_linear(T[F.B_COLS].values, T[ycol].values, T[wcol].values, S[F.B_COLS].values, kind)
        pm, it = fit_lgb(T, S, F.B_COLS + xcols, ycol, kind, wcol); oof_m[te] = pm; its.append(it)
    return oof_b, oof_m, its


def loss(y, p, kind):
    if kind == 'reg': return (p - y) ** 2
    p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def gain_ci(df, y, pb, pm, kind, w):
    lb = loss(y, pb, kind) * w; lm = loss(y, pm, kind) * w
    g = df.assign(lb=lb, lm=lm, w=w).groupby('date')[['lb', 'lm', 'w']].sum().values
    obs = 1 - g[:, 1].sum() / g[:, 0].sum(); rng = np.random.default_rng(SEED); n = len(g); bs = np.empty(NB)
    for i in range(NB):
        k = np.bincount(rng.integers(0, n, n), minlength=n); bs[i] = 1 - (k @ g[:, 1]) / (k @ g[:, 0])
    return float(obs), [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], float((bs <= 0).mean())


def walk_forward(df, ycol, kind, xcols, wcol, its):
    months = sorted(df.date.str[:7].unique()); months = [m for m in months if m >= '2023-09']; pb = np.full(len(df), np.nan); pm = np.full(len(df), np.nan)
    nround = int(np.median(its))
    for mo in months:
        te = (df.date.str[:7] == mo).values; tr = (df.date < mo + '-01').values
        if tr.sum() < 2000: continue
        T, S = df[tr], df[te]
        pb[te] = fit_linear(T[F.B_COLS].values, T[ycol].values, T[wcol].values, S[F.B_COLS].values, kind)
        p = dict(LGB, objective='regression' if kind == 'reg' else 'binary')
        pm[te] = lgb.train(p, lgb.Dataset(T[F.B_COLS + xcols].values, T[ycol].values, weight=T[wcol].values), nround).predict(S[F.B_COLS + xcols].values)
    ok = ~np.isnan(pb)
    return float(1 - np.sum(loss(df[ycol].values[ok], pm[ok], kind) * df[wcol].values[ok]) / np.sum(loss(df[ycol].values[ok], pb[ok], kind) * df[wcol].values[ok]))


def exclusions(minutes):
    val = pd.read_csv(os.path.join(ROOT, 'scratch', 'msm', 'validation', 'NQ_ticks_vs_db.csv'))
    bad = set(val[val.status != 'OK'].date)
    unsafe = NRS.unsafe_dates(NRS.load(), 1, 1)
    codes = minutes.drop_duplicates('date').set_index('date').code; prevc = codes.shift(1); roll = set(codes[(codes != prevc) & prevc.notna()].index)
    rthn = minutes[(minutes.sec >= store.RTH_OPEN_S) & (minutes.sec < store.RTH_CLOSE_S)].groupby('date').size(); thin = set(rthn[rthn < 380].index)
    return bad, unsafe, roll, thin


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--placebo-draws', type=int, default=20); A = ap.parse_args(); LOG = []; os.makedirs(OUT, exist_ok=True)
    fz = json.load(open(os.path.join(OUT, 'freeze.json')))
    sha = hashlib.sha256(open(PREREG, 'rb').read()).hexdigest()
    if sha != fz['prereg_sha256']: sys.exit('prereg changed since the freeze (sha mismatch): stopping')
    look = log_look(4, 'Head 1 activity vertical slice: 4 counted cells (H 60 / 15 x log range / TIME-OUT), CUSUM events vs the in-fold hard baseline; placebos and random-clock control uncounted')
    say('look logged', look, 'prereg sha', sha[:16], 'at', datetime.datetime.now().isoformat(timespec='seconds'))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet'))
    ft = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet'))
    bad, unsafe, roll, thin = exclusions(mn)
    ev = ev[(ev.date >= EXPLORE[0]) & (ev.date <= EXPLORE[1])]
    keep = ~ev.date.isin(bad | unsafe | roll | thin); say(f'events {len(ev)} on {ev.date.nunique()} dates; excluded dates: validation {len(bad & set(ev.date))}, stitch/bad {len(unsafe & set(ev.date))}, roll {len(roll & set(ev.date))}, thin RTH {len(thin & set(ev.date))}')
    ev = ev[keep]
    lf = os.path.join(OUT, 'labels.parquet')
    jobs = [(d, list(zip(g.dec_sec, g.kind, g.sigma, g.close))) for d, g in ev.groupby('date')]
    with Pool(8) as pool: lab = pd.DataFrame([r for rows in pool.imap(labels_for, jobs) for r in rows])
    lab.to_parquet(lf)
    df0 = ft.merge(lab, on=['date', 'dec_sec', 'kind'], how='inner'); say('labelled rows', len(df0), df0.groupby('kind').size().to_dict())
    res = {'look': look, 'prereg_sha256': sha, 'cells': {}}
    for kindpop in ('CUSUM', 'RANDOM'):
        D = df0[df0.kind == kindpop].sort_values(['date', 'dec_sec']).reset_index(drop=True)
        dates = sorted(D.date.unique()); half = dates[len(dates) // 2]
        for H in HS:
            D[f'w{H}'] = uniqueness(D, H)
            for tgt, kind in ((f'y{H}', 'reg'), (f'to{H}', 'clf')):
                d2 = D.dropna(subset=[tgt]).reset_index(drop=True)
                pb, pm, its = run_cv(d2, tgt, kind, F.X_COLS, f'w{H}')
                obs, ci, p = gain_ci(d2, d2[tgt].values, pb, pm, kind, d2[f'w{H}'].values)
                h1 = d2.date < half
                g_h = [float(1 - np.sum(loss(d2[tgt].values[m], pm[m], kind) * d2[f'w{H}'].values[m]) / np.sum(loss(d2[tgt].values[m], pb[m], kind) * d2[f'w{H}'].values[m])) for m in (h1.values, ~h1.values)]
                wf = walk_forward(d2, tgt, kind, F.X_COLS, f'w{H}', its)
                red = d2.assign(r=(loss(d2[tgt].values, pb, kind) - loss(d2[tgt].values, pm, kind)) * d2[f'w{H}'].values).groupby('date').r.sum()
                top5 = float(red.nlargest(5).sum() / red.sum()) if red.sum() > 0 else None
                key = f'{kindpop}_{tgt}'; res['cells'][key] = dict(n=len(d2), dates=d2.date.nunique(), gain=obs, ci95=ci, p_one_sided=p, halves=g_h, walk_forward=wf, top5_day_share=top5, rounds=its,
                                                                 base_rate=float(d2[tgt].mean()) if kind == 'clf' else None)
                say(f'{key}: N {len(d2)} on {d2.date.nunique()} dates, gain {obs:+.4f} [{ci[0]:+.4f}, {ci[1]:+.4f}] p {p:.4f}; halves {g_h[0]:+.4f} / {g_h[1]:+.4f}; walk-forward {wf:+.4f}; top-5-day share {top5}')
                pd.DataFrame({'date': d2.date, 'dec_sec': d2.dec_sec, 'y': d2[tgt], 'pb': pb, 'pm': pm}).to_parquet(os.path.join(OUT, f'oof_{key}.parquet'))
    cus = [k for k in res['cells'] if k.startswith('CUSUM')]; ps = sorted((res['cells'][k]['p_one_sided'], k) for k in cus); run = 0
    for r, (p, k) in enumerate(ps): run = max(run, min(1.0, p * (len(ps) - r))); res['cells'][k]['holm'] = run
    for k in cus: say(f"{k}: Holm {res['cells'][k]['holm']:.4f}")
    # placebos on the PRIMARY cell (CUSUM, y60): label permutation within date, and the random-column null for the X group
    D = df0[df0.kind == 'CUSUM'].dropna(subset=['y60']).sort_values(['date', 'dec_sec']).reset_index(drop=True); D['w60'] = uniqueness(D, 60)
    rng = np.random.default_rng(SEED + 1)
    P = D.copy(); P['y60'] = P.groupby('date').y60.transform(lambda s: s.sample(frac=1, random_state=int(rng.integers(1e9))).values)
    pb, pm, _ = run_cv(P, 'y60', 'reg', F.X_COLS, 'w60'); ob, ci, p = gain_ci(P, P.y60.values, pb, pm, 'reg', P.w60.values)
    res['placebo_label_perm_within_date'] = dict(gain=ob, ci95=ci); say(f'placebo label permutation within date: gain {ob:+.4f} [{ci[0]:+.4f}, {ci[1]:+.4f}]')
    null = []
    for i in range(A.placebo_draws):
        Q = D.copy(); perm = rng.permutation(len(Q)); Q[F.X_COLS] = Q[F.X_COLS].values[perm]
        pb, pm, _ = run_cv(Q, 'y60', 'reg', F.X_COLS, 'w60'); null.append(1 - np.sum(loss(Q.y60.values, pm, 'reg') * Q.w60.values) / np.sum(loss(Q.y60.values, pb, 'reg') * Q.w60.values))
    real = res['cells']['CUSUM_y60']['gain']; res['placebo_random_columns'] = dict(null=[float(x) for x in null], mean=float(np.mean(null)), sd=float(np.std(null, ddof=1)), real=real, beats_2sd=bool(real > np.mean(null) + 2 * np.std(null, ddof=1)))
    say(f"random-column null ({A.placebo_draws} draws): mean {np.mean(null):+.4f} sd {np.std(null, ddof=1):.4f}; real {real:+.4f}; beats null + 2 SD: {res['placebo_random_columns']['beats_2sd']}")
    m = lgb.train(dict(LGB, objective='regression'), lgb.Dataset(D[F.B_COLS + F.X_COLS].values, D.y60.values, weight=D.w60.values), int(np.median(res['cells']['CUSUM_y60']['rounds'])))
    imp = dict(zip(F.B_COLS + F.X_COLS, m.feature_importance('gain'))); tot = sum(imp.values()); res['importance_gain_share'] = {k: float(v / tot) for k, v in sorted(imp.items(), key=lambda x: -x[1])}
    say('descriptive gain importance (full-sample fit):', {k: round(v, 3) for k, v in res['importance_gain_share'].items()})
    c = res['cells']['CUSUM_y60']; pl = res['placebo_label_perm_within_date']
    res['PASS'] = bool(c['holm'] < 0.05 and c['ci95'][0] > 0 and min(c['halves']) > 0 and c['walk_forward'] > 0 and pl['ci95'][0] <= 0 <= pl['ci95'][1] and res['placebo_random_columns']['beats_2sd'])
    say('STEP 1 GATE (prereg section 6):', 'PASS' if res['PASS'] else 'NOT PASSED')
    json.dump(res, open(os.path.join(OUT, 'results.json'), 'w'), indent=1); open(os.path.join(OUT, 'output.txt'), 'w').write('\n'.join(LOG) + '\n')
