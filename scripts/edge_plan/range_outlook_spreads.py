#!/usr/bin/env python3
"""Register row 683 (docs/RANGE_OUTLOOK_SPREADS_PREREG_20261217.md): do the volatility curve, credit spread and yield curve improve an
out-of-sample forecast of the next 21 / 63 sessions' mean daily range over recent range alone? Size only, never direction.
Stages: selftest (synthetic only) | counts (row counts, no errors read) | run --look N (N = the ledger look id, logged first, hr-023).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/range_outlook_spreads.py <stage>"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import validate as V  # noqa: E402
FAMILY = 'range_outlook_spreads_20261217'; START, END = '2016-09-09', '2025-05-16'
HS = (21, 63); NF = 12; MIN_TRAIN = 500
RAW = os.path.join(REPO, 'scratch', 'macro_spreads', 'raw'); IVD = os.path.join(REPO, 'scratch', 'iv')
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'range_outlook_spreads')
IMP = dict(NQ='VXN', ES='VIX', RTY='RVX')
MODELS = dict(M0=['a20', 'a63'], M1=['a20', 'a63', 'imp'], M2=['a20', 'a63', 'imp', 'c9', 'vxc'], M3=['a20', 'a63', 'cr', 'dcr'],
              M4=['a20', 'a63', 'c2', 'c3'], M5=['a20', 'a63', 'imp', 'cr', 'dcr'], M6=['a20', 'a63', 'imp', 'c2', 'c3'])
PRIMARY = [('M1', 'M0'), ('M2', 'M1'), ('M3', 'M0'), ('M4', 'M0')]; BESIDE = [('M5', 'M1'), ('M6', 'M1')]
ALLF = sorted({f for m in MODELS.values() for f in m})


def fred_prev(name, idx, lag=1):
    """FRED series as known the NEXT day: the value on session t is the previous published observation (lag 1), filled at most 5."""
    df = pd.read_csv(os.path.join(RAW, name + '.csv'), na_values=['.', ''])
    s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors='coerce').values, index=pd.to_datetime(df.iloc[:, 0])).dropna().sort_index()
    return s, s.shift(lag).reindex(idx, method='ffill', limit=5)


def iv_close(sym, idx):
    d = pd.read_csv(os.path.join(IVD, f'iv_daily_{sym}.csv'))
    s = pd.Series(d['close'].values, index=pd.to_datetime(d['trade_date'])).dropna().sort_index()
    return s.reindex(idx, method='ffill', limit=3)


def targets(r, h):
    """log mean range of sessions t+1..t+h (NaN where the window is incomplete) and the trailing-h naive forecast."""
    fwd = r.rolling(h).mean().shift(-h); return np.log(fwd), np.log(r.rolling(h).mean())


def build(root):
    import panel as P
    d = P.load(root, 'daily'); d = d[(d.index >= START) & (d.index <= END)].sort_index()
    idx = pd.DatetimeIndex(d.index).tz_localize(None).normalize(); d.index = idx
    r = (d.sess_high - d.sess_low) / d.sess_open
    X = pd.DataFrame(index=idx); X['r'] = r
    X['a20'] = np.log(r.rolling(20).mean()); X['a63'] = np.log(r.rolling(63).mean())
    X['imp'] = np.log(iv_close(IMP[root], idx)); X['c9'] = np.log(iv_close('VIX9D', idx) / iv_close('VIX', idx))
    vx = P.load('VX', 'daily'); vx = vx[vx.vx_pair_valid]; vi = pd.DatetimeIndex(vx.index).tz_localize(None).normalize()
    X['vxc'] = pd.Series(np.log(vx['mark'].values / vx['vx2_mark'].values), index=vi).sort_index().reindex(idx, method='ffill', limit=3)
    raw, X['cr'] = fred_prev('BAA10Y', idx); X['dcr'] = (raw - raw.shift(20)).shift(1).reindex(idx, method='ffill', limit=5)
    _, X['c2'] = fred_prev('T10Y2Y', idx); _, X['c3'] = fred_prev('T10Y3M', idx)
    return X


def ols_fit_predict(Xtr, ytr, Xte):
    A = np.column_stack([np.ones(len(Xtr)), Xtr]); b, *_ = np.linalg.lstsq(A, ytr, rcond=None)
    return np.column_stack([np.ones(len(Xte)), Xte]) @ b


def evaluate(X, h, models, feats=None):
    """Purged expanding walk-forward. Returns dict(dates, y, naive, pred{model}) on the scored rows (same rows for every model)."""
    feats = feats or sorted({f for m in models.values() for f in m})
    y, nv = targets(X['r'], h); pos = np.arange(len(X))
    ok = (np.isfinite(y) & np.isfinite(nv) & np.isfinite(X[feats]).all(axis=1)).values
    p = pos[ok]; folds = V.purged_walk_forward(p, p + h, n_folds=NF, expanding=True, min_train=MIN_TRAIN)
    yv = y.values; out = dict(dates=[], y=[], naive=[], pred={m: [] for m in models}, n_ok=int(ok.sum()))
    for tr, te in folds:
        itr, ite = p[tr], p[te]
        assert (itr + h).max() < ite.min(), 'purge broken: a training target overlaps the test block'
        out['dates'].extend(X.index[ite]); out['y'].extend(yv[ite]); out['naive'].extend(nv.values[ite])
        for m, f in models.items():
            out['pred'][m].extend(ols_fit_predict(X[f].values[itr], yv[itr], X[f].values[ite]))
    for k in ('y', 'naive'): out[k] = np.asarray(out[k])
    out['pred'] = {m: np.asarray(v) for m, v in out['pred'].items()}
    return out


def compare(ev, model, base, h):
    lb = (ev['y'] - (ev['naive'] if base == 'NAIVE' else ev['pred'][base])) ** 2; lm = (ev['y'] - ev['pred'][model]) ** 2
    d = lb - lm; n = len(d); half = n // 2; dm = V.dm_test(lb, lm, lag=h)
    return dict(model=model, base=base, h=h, n=n, rmse_base=float(np.sqrt(lb.mean())), rmse_model=float(np.sqrt(lm.mean())),
                gain_pct=float(100 * (1 - np.sqrt(lm.mean() / lb.mean()))), p=V.stationary_boot_p(d, mean_block=2 * h), dm_t=dm['t'],
                half1=float(d[:half].mean()), half2=float(d[half:].mean()))


def word(c, holm_p):
    both = c['half1'] > 0 and c['half2'] > 0
    return 'ADD' if (holm_p < 0.10 and both) else 'LEAN' if (c['p'] < 0.10 and both) else 'NOT SHOWN'


# ------------------------------------------------------------------------------------------------------------------ selftest (synthetic)
def synth(rng, n=2180, good_noise=0.25):
    """Latent log-range level v (slow AR(1)); daily range = exp(v + day noise). `good` sees v with a small error (what an implied
    volatility would be); `junk` is an independent AR(1) with the same persistence (the hard null for a slow spread)."""
    v = np.zeros(n); j = np.zeros(n); e = rng.normal(0, 0.06, n); e2 = rng.normal(0, 0.06, n)
    for t in range(1, n): v[t] = 0.985 * v[t - 1] + e[t]; j[t] = 0.985 * j[t - 1] + e2[t]
    r = np.exp(-4.3 + v + rng.normal(0, 0.45, n)); idx = pd.bdate_range('2016-09-09', periods=n)
    X = pd.DataFrame(dict(r=r), index=idx); rs = X['r']
    X['a20'] = np.log(rs.rolling(20).mean()); X['a63'] = np.log(rs.rolling(63).mean())
    X['good'] = v + rng.normal(0, good_noise, n); X['junk'] = j
    return X


def selftest():
    ok = True
    def chk(name, cond, detail=''):
        nonlocal ok; ok &= bool(cond); print(('PASS' if cond else 'FAIL'), name, detail)
    # 1 target uses only t+1..t+h
    r = pd.Series(np.arange(1.0, 101.0)); y, nv = targets(r, 5)
    chk('target = mean of the NEXT h only', abs(np.exp(y[10]) - np.mean(r[11:16])) < 1e-12 and np.isnan(y.iloc[-1]) and np.isnan(y.iloc[-5]))
    chk('naive = mean of the LAST h incl. today', abs(np.exp(nv[10]) - np.mean(r[6:11])) < 1e-12)
    # 2 changing a future range changes no input and no earlier target outside its window
    r2 = r.copy(); r2[50] = 999.0; y2, nv2 = targets(r2, 5)
    chk('a future value moves only targets t in [45, 49]', all(y2[t] == y[t] for t in range(0, 45)) and all(y2[t] != y[t] for t in range(45, 50)))
    chk('a future value moves no earlier naive input', all(nv2[t] == nv[t] for t in range(5, 50)))
    # 3 FRED lag: value on a published day = the previous observation
    idx = pd.DatetimeIndex(['2020-03-10', '2020-03-11', '2020-03-12'])
    raw, sh = fred_prev('BAA10Y', idx)
    chk('FRED input is the previous published value', all(abs(sh[d] - raw[raw.index < d].iloc[-1]) < 1e-12 for d in idx))
    # 4 OLS exact
    A = np.array([[0.0], [1.0], [2.0], [3.0]]); chk('OLS exact on a line', np.allclose(ols_fit_predict(A, 2 + 3 * A[:, 0], np.array([[10.0]])), [32.0]))
    # 5 planted input found, junk input not added, at the real sample size
    S = 60; rng = np.random.default_rng(20261217); res = {h: dict(good=0, junk=0) for h in HS}
    models = dict(M0=['a20', 'a63'], G=['a20', 'a63', 'good'], J=['a20', 'a63', 'junk'])
    for _ in range(S):
        X = synth(rng)
        for h in HS:
            ev = evaluate(X, h, models)
            for tag, m in (('good', 'G'), ('junk', 'J')):
                c = compare(ev, m, 'M0', h); res[h][tag] += int(c['p'] < 0.10 and c['half1'] > 0 and c['half2'] > 0)
    for h in HS:
        print(f'  h={h}: planted input found {res[h]["good"]}/{S}; junk input passed {res[h]["junk"]}/{S}')
        chk(f'h={h} junk false pass within the 0.10 design (<= 11 of 60, binomial 95% bound)', res[h]['junk'] <= 11)
    chk('h=21 planted input found at least 48 of 60', res[21]['good'] >= 48)
    print(f'  (h=63 planted detection {res[63]["good"]}/{S} is the POWER at 3 months; printed, not a pass/fail line)')
    json.dump(dict(S=S, res={str(h): v for h, v in res.items()}), open(os.path.join(OUT, 'selftest.json'), 'w'))
    print('SELFTEST', 'PASS' if ok else 'FAIL'); return ok


def counts():
    for root in ('NQ', 'ES', 'RTY'):
        X = build(root); print(root, 'sessions', len(X), X.index[0].date(), X.index[-1].date(), 'rows with every input', int(np.isfinite(X[ALLF]).all(axis=1).sum()))
        print('   missing by input', {f: int((~np.isfinite(X[f])).sum()) for f in ALLF})
        for h in HS:
            ev = evaluate(X, h, MODELS); n = len(ev['y'])
            print(f'   h={h}: scored rows {n}, first {pd.Timestamp(ev["dates"][0]).date()}, last {pd.Timestamp(ev["dates"][-1]).date()}, independent blocks about {n // h}')


def run(look):
    res = dict(look=look, family=FAMILY, window=[START, END], roots={})
    for root in ('NQ', 'ES', 'RTY'):
        X = build(root); res['roots'][root] = {}
        for h in HS:
            ev = evaluate(X, h, MODELS)
            cs = [compare(ev, m, b, h) for m, b in PRIMARY]; bs = [compare(ev, m, b, h) for m, b in BESIDE] + [compare(ev, 'M0', 'NAIVE', h)]
            res['roots'][root][str(h)] = dict(primary=cs, beside=bs, n=len(ev['y']), typical_err_pct_M0=float(100 * (np.exp(cs[0]['rmse_base']) - 1)),
                                              typical_err_pct_M1=float(100 * (np.exp(cs[0]['rmse_model']) - 1)))
    nq = [c for h in HS for c in res['roots']['NQ'][str(h)]['primary']]; hp = V.holm([c['p'] for c in nq])
    for c, a in zip(nq, hp): c['holm'] = float(a); c['word'] = word(c, a)
    for root in ('ES', 'RTY'):
        for h in HS:
            for c in res['roots'][root][str(h)]['primary']: c['word_described'] = word(c, 1.0)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for root in ('NQ', 'ES', 'RTY'):
        for h in HS:
            b = res['roots'][root][str(h)]; print(f'\n{root} h={h}  scored rows {b["n"]}  typical error M0 {b["typical_err_pct_M0"]:.1f}%  M1 {b["typical_err_pct_M1"]:.1f}%')
            for c in b['primary'] + b['beside']:
                tail = f" holm {c['holm']:.3f} {c['word']}" if 'holm' in c else (' ' + c.get('word_described', 'described'))
                print(f"  {c['model']:>2s} vs {c['base']:<5s} gain {c['gain_pct']:+6.2f}%  p {c['p']:.3f}  dm t {c['dm_t']:+.2f}  halves {c['half1']:+.4f} / {c['half2']:+.4f}{tail}")


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True); st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'selftest': sys.exit(0 if selftest() else 1)
    elif st == 'counts': counts()
    elif st == 'run':
        if '--look' not in sys.argv: sys.exit('run needs --look N (log the look first, hr-023)')
        run(int(sys.argv[sys.argv.index('--look') + 1]))
    else: sys.exit('stage: selftest | counts | run --look N')
