"""Register row 464: does our HAR size forecast beat VIX1D (the options market's 1-day forecast) on ES? Direction-free.
Prereg docs/VOL_EDGE_VS_VIX1D_PREREG_20261211.md (frozen 19:22 EST). Usage: scratch/.venv/bin/python -W ignore scripts/quant/vol_edge_vix1d.py --selftest | --run
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import panel as P, validate as V                                                       # noqa: E402
FAMILY = 'vol_edge_vs_vix1d_20261211'; OUT = os.path.join(ROOT, 'scratch', 'quant', 'vol_edge_vix1d')
SD_FACTOR = np.sqrt(390 / 102060); STRADDLE = np.sqrt(2 / np.pi); COST = 0.04; FIT_END = '2022-05-12'; RANK_WIN, RANK_MIN, SEED = 120, 60, 464


def log_look():
    look = {'family': FAMILY, 'dataWindow': 'ES panel 2022-05-13..2026-12-10 excl. sealed 2025-05-17..2026-06-14; HAR fit 2016-09..2022-05-12', 'kind': 'EXPLORE', 'tests': 2,
            'label': 'Row 464: HAR forecast vs VIX1D, P1 HIGH-LOW normalized move, P2 forecast coefficient beyond VIX1D; premium + money described',
            'script': 'scripts/quant/vol_edge_vix1d.py', 'prereg': 'docs/VOL_EDGE_VS_VIX1D_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def daily_rv(h):
    """RV(trade date) = sum of squared hourly log returns over bars that START before 16:00 ET (the forecast is made at the 16:15 close)."""
    et = h.index.tz_convert('America/New_York'); keep = ~((et.hour >= 16) & (et.hour < 18)) & h.ret_log.notna() & ~h.thin_front
    x = h[keep]; return (x.ret_log ** 2).groupby(x.trade_date).sum().rename('rv')


def har_frame(rv):
    D = pd.DataFrame({'rv': rv}); D = D[D.rv > 0]; L = np.log(D.rv)
    D['x_d'] = L.shift(1); D['x_w'] = np.log(D.rv.shift(1).rolling(5).mean()); D['x_m'] = np.log(D.rv.shift(1).rolling(22).mean()); D['y'] = L
    return D.dropna()


def fit_har(F):
    X = np.c_[np.ones(len(F)), F[['x_d', 'x_w', 'x_m']].to_numpy()]; b, *_ = np.linalg.lstsq(X, F.y.to_numpy(), rcond=None); return b


def causal_tercile(s):
    """Rank of s(t) among the previous RANK_WIN values plus itself (min RANK_MIN): 0 LOW, 1 MID, 2 HIGH, NaN before enough history."""
    v = s.to_numpy(); out = np.full(len(v), np.nan)
    for i in range(len(v)):
        w = v[max(0, i - RANK_WIN):i]
        if len(w) < RANK_MIN or not np.isfinite(v[i]): continue
        q = (w < v[i]).mean(); out[i] = 0 if q < 1 / 3 else (2 if q >= 2 / 3 else 1)
    return pd.Series(out, index=s.index)


def build():
    h = P.load('ES', 'hourly'); d = P.load('ES', 'daily')
    F = har_frame(daily_rv(h)); b = fit_har(F[F.index <= pd.Timestamp(FIT_END)])
    F['fsd'] = np.exp((np.c_[np.ones(len(F)), F[['x_d', 'x_w', 'x_m']].to_numpy()] @ b) / 2)
    iv = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', 'iv_daily_VIX1D.csv'), parse_dates=['trade_date']).set_index('trade_date').close.sort_index()
    T = pd.DataFrame({'y': d.ret_log[~d.thin_front & d.ret_log.notna()]})
    T['vix1d_prev'] = [iv[iv.index < t].iloc[-1] if (iv.index < t).any() else np.nan for t in T.index]
    T = T[T.index > iv.index.min()].join(F[['fsd']], how='inner').dropna()
    T['sig_imp'] = T.vix1d_prev / 100 * SD_FACTOR; T['u'] = T.y.abs() / T.sig_imp; T['s'] = np.log(T.fsd) - np.log(T.sig_imp)
    T['terc'] = causal_tercile(T.s)
    return T, b


def boot_diff(T, reps=4000):
    """P1: mean u HIGH minus mean u LOW, days resampled in stationary blocks (mean 5) over the date order: [diff, lo90, hi90, one-sided p]."""
    Z = T.dropna(subset=['terc']); u = Z.u.to_numpy(); g = Z.terc.to_numpy(); m = u[g == 2].mean() - u[g == 0].mean()
    idx = V._stationary_idx(len(Z), 5, reps, np.random.default_rng(SEED)); bs = []
    for row in idx:
        uu, gg = u[row], g[row]; bs.append(uu[gg == 2].mean() - uu[gg == 0].mean())
    bs = np.array(bs); return [round(float(m), 4), round(float(np.quantile(bs, .05)), 4), round(float(np.quantile(bs, .95)), 4), round(float(((bs - m) >= m).mean()) if m > 0 else 1.0, 4)]


def boot_coef(T, reps=4000):
    """P2: OLS log|y| = a + b1 log sig_imp + b2 log fsd; block-bootstrap CI of b2 (and b1)."""
    y = np.log(np.maximum(T.y.abs().to_numpy(), 1e-5)); X = np.c_[np.ones(len(T)), np.log(T.sig_imp), np.log(T.fsd)]
    b, *_ = np.linalg.lstsq(X, y, rcond=None); idx = V._stationary_idx(len(T), 5, reps, np.random.default_rng(SEED + 1))
    bs = np.array([np.linalg.lstsq(X[r], y[r], rcond=None)[0] for r in idx])
    return {'b_vix1d': [round(float(b[1]), 3), *[round(float(q), 3) for q in np.quantile(bs[:, 1], [.05, .95])]],
            'b_ours': [round(float(b[2]), 3), *[round(float(q), 3) for q in np.quantile(bs[:, 2], [.05, .95])]]}


def money(Z, c):
    """Premium-unit P&L after COST: long straddle on HIGH, short on LOW; and short every day (the premium)."""
    long_ = Z.u / (c * STRADDLE) - 1 - COST; short = -(Z.u / (c * STRADDLE) - 1) - COST
    pair = pd.concat([long_[Z.terc == 2], short[Z.terc == 0]]).sort_index()
    return pair, short


def run():
    print('look', log_look(), flush=True)
    T, b = build(); os.makedirs(OUT, exist_ok=True); T.to_parquet(os.path.join(OUT, 'days.parquet')); Z = T.dropna(subset=['terc'])
    res = {'har_coef': [round(float(x), 4) for x in b], 'n_days': len(T), 'n_ranked': len(Z), 'span': [str(T.index.min().date()), str(T.index.max().date())],
           'mean_u_all': round(float(T.u.mean()), 4), 'fair_u': round(float(STRADDLE), 4),
           'mean_u_by_terc': {int(k): [int(len(g)), round(float(g.u.mean()), 4)] for k, g in Z.groupby('terc')},
           'P1': boot_diff(T), 'P2': boot_coef(T)}
    half = Z.index <= Z.index[len(Z) // 2]
    res['P1_halves'] = [round(float(Z[half & (Z.terc == 2)].u.mean() - Z[half & (Z.terc == 0)].u.mean()), 4),
                        round(float(Z[~half & (Z.terc == 2)].u.mean() - Z[~half & (Z.terc == 0)].u.mean()), 4)]
    res['money'] = {}
    for c in (1.0, 0.9):
        pair, short = money(Z, c); sh_all = -(T.u / (c * STRADDLE) - 1) - COST
        res['money'][str(c)] = {'pair_mean': round(float(pair.mean()), 4), 'pair_n': int(len(pair)), 'pair_by_year': {int(k): round(float(v), 4) for k, v in pair.groupby(pair.index.year).mean().items()},
                                'pair_halves': [round(float(pair[pair.index <= pair.index[len(pair) // 2]].mean()), 4), round(float(pair[pair.index > pair.index[len(pair) // 2]].mean()), 4)],
                                'short_every_day_mean': round(float(sh_all.mean()), 4), 'short_by_year': {int(k): round(float(v), 4) for k, v in sh_all.groupby(sh_all.index.year).mean().items()},
                                'short_worst_day': round(float(sh_all.min()), 2), 'short_5pct_day': round(float(sh_all.quantile(.05)), 2)}
    res['passing'] = bool(res['P1'][3] < .05 and min(res['P1_halves']) > 0 and res['P2']['b_ours'][1] > 0)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def selftest():
    ok = []
    s = pd.Series(np.arange(200, dtype=float)); t = causal_tercile(s)
    ok.append(('rising series -> HIGH once ranked, NaN before 60', t.iloc[:60].isna().all() and (t.iloc[60:] == 2).all()))
    rng = np.random.default_rng(0); rv = pd.Series(np.exp(rng.normal(-9, .5, 300)), index=pd.bdate_range('2020-01-01', periods=300))
    F = har_frame(rv); ok.append(('HAR frame uses only past rv', np.allclose(F.x_d.to_numpy(), np.log(rv.shift(1)).reindex(F.index).to_numpy())))
    ok.append(('sqrt(390/102060) about 0.0618', abs(SD_FACTOR - 0.061817) < 1e-5))
    # P1 on synthetic: u larger on HIGH days -> positive diff
    idx = pd.bdate_range('2023-01-01', periods=400); T = pd.DataFrame({'terc': np.tile([0., 1., 2.], 134)[:400]}, index=idx); T['u'] = 0.6 + 0.3 * (T.terc == 2) + rng.normal(0, .1, 400)
    ok.append(('P1 detects a planted gap', boot_diff(T, 500)[0] > 0.25))
    for n, v in ok: print(('PASS ' if v else 'FAIL ') + n)
    print(f'selftest {sum(v for _, v in ok)}/{len(ok)}'); assert all(v for _, v in ok)


if __name__ == '__main__':
    {'--selftest': selftest, '--run': run}[sys.argv[1] if len(sys.argv) > 1 else '--selftest']()
