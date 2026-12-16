#!/usr/bin/env python
"""Row 587: are volatility-scaled (k x ADR20) or tighter stops better than the stored stop on real level / mechanics fires?
Tick replay through the house engine (scripts/fire_sim/simulate_fires.py), every arm in ONE pass, entry identical in all arms (only the stop moves).
Prereg docs/LEVEL_STOP_VOL_PREREG_20261215.md. Usage: level_stop_vol.py --selftest | --run [--look-id N]"""
import os, sys, json, argparse, datetime
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
import store, simulate_fires as SF
from fills import live_band
from fire_sim import session_close_sec

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'level_stop_vol')
FIXED = [15, 20, 25, 30, 40, 50, 60]                      # stop distance from the level, points
KS = [0.03, 0.04, 0.05, 0.06, 0.08, 0.10, 0.125]          # stop distance from the level, share of ADR20
FIT, JUDGE, EARLY = ('2026-10-13', '2026-11-13'), ('2026-11-14', '2026-12-14'), ('2026-07-09', '2026-10-10')
REPS, SEED, MIN_WIN = 2000, 587, 10
FAMS = ('LEVEL_RTH', 'LEVEL_GLOBEX', 'MECH')


def adr20_table(path=None):
    """ADR20(d) = mean cash-hours range of the 20 sessions BEFORE d (never d itself)."""
    R = pd.DataFrame(json.load(open(path or os.path.join(OUT, 'rth_range.json')))); R['rng'] = R.hi.astype(float) - R.lo.astype(float)
    R = R.sort_values('dte').reset_index(drop=True); R['adr'] = R.rng.rolling(20).mean().shift(1)
    return R[['dte', 'rng', 'adr']]


def adr_for(days, T):
    """ADR20 for any session date: the value of the first cash session on or after it (so a holiday / Sunday session date still reads only earlier days)."""
    dd = T.dte.to_numpy(); a = T.adr.to_numpy(); i = np.searchsorted(dd, np.asarray(days, dtype=object).astype(str), side='left')
    out = np.full(len(days), np.nan); ok = i < len(dd); out[ok] = a[i[ok]]
    last = T.rng.to_numpy()[-20:].mean(); out[~ok] = last
    return out


def family(F):
    lvl = F.kind == 'LEVEL'; mech = F.kind.isin(['MARKET_MECHANICS', 'STRUCTURE'])
    return np.where(lvl & (F.session == 'RTH'), 'LEVEL_RTH', np.where(lvl, 'LEVEL_GLOBEX', np.where(mech, 'MECH', 'OTHER')))


def load():
    F = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')); O = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')).set_index('id')
    F = F[(F.sim_exit_model == 'STOP_TARGET_EXPIRY') & F.is_cluster_primary.astype(bool)].copy(); F['d'] = F.session_date.astype(str)
    F = F[F.id.isin(O.index[O.valid_geometry.astype(bool) & O.filled_LIVE.astype(bool)])]
    F = F[((F.d >= EARLY[0]) & (F.d <= EARLY[1])) | ((F.d >= FIT[0]) & (F.d <= JUDGE[1]))]
    ft = pd.to_datetime(F.fired_at, format='mixed'); hm = ft.dt.hour * 60 + ft.dt.minute
    flood = (F.d <= '2026-09-16') & (hm >= 960) & (hm < 1080)                       # cv-051
    F = F[~flood].copy(); F['fam'] = family(F); F = F[F.fam != 'OTHER']
    F['adr'] = adr_for(F.d.to_numpy(), adr20_table()); F['ref'] = F.entry_zone_low.astype(float); F['side'] = np.where(F.is_long.astype(int) == 1, 1, -1)
    F['d0'] = (F.stop_level.astype(float) - F.ref).abs(); F['t0'] = (F.t1_level.astype(float) - F.ref).abs()
    return F, O


def sim(tk, r, band, stop, t1=None):
    sec, px, size, open_us, close_s = tk
    t_dec = SF._ts_to_session_sec(r.fired_at, open_us); t_exp = SF._ts_to_session_sec(r.expires_at, open_us); rth = str(r.session) == 'RTH'
    t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(close_s))
    lo, hi = SF.entry_bounds(r.setup_type, r.entry_zone_low, r.entry_zone_high, r.wants_market_entry)
    return SF.simulate_fire_by_model(sec, px, size, t_dec, t_close, int(r.side), lo, hi, float(stop), float(r.t1_level if t1 is None else t1), band, 'STOP_TARGET_EXPIRY', rth=rth)


def ticks(d):
    s = store.load_session(d, 'NQ')
    return s['sec'].values, s['price'].values, s['size'].values, store.session_open_utc_us(d), session_close_sec(d)


def replay(F, O, adr_ref, p90=None):
    """One pass per session date. p90 None: BASE + FIXED + K + SCALE arms. p90 dict {setup_type: points}: the P90 arm only."""
    rows = []
    for d, g in F.groupby('d', sort=True):
        try: tk = ticks(d)
        except Exception as e:
            print('skip day', d, repr(e)[:80]); continue
        for r in g.itertuples():
            band = live_band(O.delay_s_LIVE[r.id]); rec = dict(id=r.id)
            if p90 is not None:
                if r.setup_type in p90: rec['P90'] = float(sim(tk, r, band, r.ref - r.side * p90[r.setup_type])['dollars']); rows.append(rec)
                continue
            b = sim(tk, r, band, r.stop_level); rec.update(BASE=float(b['dollars']), filled=bool(b['filled']), outcome=b['outcome'], mae=float(b['mae_pts']) if b['filled'] else np.nan)
            if b['filled']:
                for c in FIXED: rec[f'F{c}'] = float(sim(tk, r, band, r.ref - r.side * c)['dollars'])
                for k in KS: rec[f'K{k}'] = float(sim(tk, r, band, r.ref - r.side * k * r.adr)['dollars'])
                q = r.adr / adr_ref
                rec['SCALE_STOP'] = float(sim(tk, r, band, r.ref - r.side * r.d0 * q)['dollars'])
                rec['SCALE_BOTH'] = float(sim(tk, r, band, r.ref - r.side * r.d0 * q, r.ref + r.side * r.t0 * q)['dollars'])
            rows.append(rec)
    return pd.DataFrame(rows)


def day_boot(diff, day, reps=REPS, seed=SEED):
    """Mean daily sum of the per-fire difference; whole days resampled. One-sided p = share of resamples <= 0."""
    s = pd.Series(np.asarray(diff, float)).groupby(np.asarray(day)).sum().to_numpy(); n = len(s)
    if n < 5: return dict(days=int(n), usd_day=None, p=None, lo=None, hi=None)
    rng = np.random.default_rng(seed); b = s[rng.integers(0, n, (reps, n))].mean(axis=1)
    return dict(days=int(n), usd_day=round(float(s.mean()), 2), p=round(float((b <= 0).mean()), 4), lo=round(float(np.quantile(b, .05)), 2), hi=round(float(np.quantile(b, .95)), 2), day_sd=round(float(s.std(ddof=1)), 1))


def cmp(X, a, b):
    d = X[a] - X[b]; r = day_boot(d, X.d); r.update(n=int(len(X)), usd_trade=round(float(d.sum() / max(len(X), 1)), 2), total=round(float(d.sum()), 0), share_days_better=round(float((d.groupby(X.d).sum() > 0).mean()), 2)); return r


def holm(ps):
    o = np.argsort(ps); m = len(ps); adj = np.empty(m); run = 0.0
    for j, i in enumerate(o): run = max(run, (m - j) * ps[i]); adj[i] = min(1.0, run)
    return adj


def window(X, w): return X[(X.d >= w[0]) & (X.d <= w[1])]


def grid_table(X):
    return {c: dict(total=round(float(X[c].sum()), 0), usd_trade=round(float(X[c].mean()), 2), stop_rate=None) for c in ['BASE'] + [f'F{c}' for c in FIXED] + [f'K{k}' for k in KS] + ['SCALE_STOP', 'SCALE_BOTH']}


def run(look_id=None):
    F, O = load(); adr_ref = float(np.median(window(F, FIT).drop_duplicates('d').adr))
    print('fires', len(F), F.groupby('fam').size().to_dict(), 'ADR20 fit median', round(adr_ref, 1))
    A = replay(F, O, adr_ref); X = F.merge(A, on='id'); X = X[X.filled]
    st = O.dollars_LIVE.reindex(X.id).to_numpy(); mism = float((np.abs(X.BASE.to_numpy() - st) > 1e-6).mean())
    print('parity vs stored LIVE dollars: mismatch share', round(mism, 5), 'n', len(X)); assert mism < 0.005, 'parity gate failed'
    res = dict(look_id=look_id, n=int(len(X)), parity_mismatch=mism, adr_ref=adr_ref, fams={}, windows=dict(fit=FIT, judge=JUDGE, early=EARLY))
    # P90 arm: per type, the 90th percentile dip of fit-window winners (from the entry), needs MIN_WIN winners
    W = window(X, FIT); W = W[W.outcome == 'TARGET_HIT']; g = W.groupby('setup_type').mae
    p90 = {k: max(2.0, float(v.quantile(.9))) for k, v in g if len(v) >= MIN_WIN}
    B = replay(F[F.setup_type.isin(p90) & ~((F.d >= FIT[0]) & (F.d <= FIT[1]))], O, adr_ref, p90=p90); X = X.merge(B, on='id', how='left')
    tests = []
    for fam in FAMS:
        Xf = X[X.fam == fam]; fit, jud, ear = window(Xf, FIT), window(Xf, JUDGE), window(Xf, EARLY)
        kb = max(KS, key=lambda k: fit[f'K{k}'].sum()); cb = max(FIXED, key=lambda c: fit[f'F{c}'].sum()); K, C = f'K{kb}', f'F{cb}'
        r = dict(k_star=kb, c_star=cb, n=dict(fit=len(fit), judge=len(jud), early=len(ear)), stored_stop_med=round(float(Xf.d0.median()), 1), stored_stop_over_adr=[round(float(x), 3) for x in (Xf.d0 / Xf.adr).quantile([.1, .5, .9])],
                 grid=dict(fit=grid_table(fit), judge=grid_table(jud), early=grid_table(ear)),
                 judge=dict(adr_vs_base=cmp(jud, K, 'BASE'), adr_vs_fixed=cmp(jud, K, C), fixed_vs_base=cmp(jud, C, 'BASE'), scale_stop_vs_base=cmp(jud, 'SCALE_STOP', 'BASE'), scale_both_vs_base=cmp(jud, 'SCALE_BOTH', 'BASE')),
                 early=dict(adr_vs_base=cmp(ear, K, 'BASE'), adr_vs_fixed=cmp(ear, K, C), fixed_vs_base=cmp(ear, C, 'BASE'), scale_stop_vs_base=cmp(ear, 'SCALE_STOP', 'BASE'), scale_both_vs_base=cmp(ear, 'SCALE_BOTH', 'BASE')),
                 fit=dict(adr_vs_base=cmp(fit, K, 'BASE'), fixed_vs_base=cmp(fit, C, 'BASE')))
        # ADR tercile of the judge + fit window (described): does the ADR arm help where ADR is high?
        P = window(Xf, (FIT[0], JUDGE[1])); q = P.adr.rank(pct=True); r['by_adr_third'] = {nm: dict(n=int(m.sum()), adr=round(float(P.adr[m].mean()), 0), base=round(float(P.BASE[m].mean()), 2), adr_arm=round(float(P[K][m].mean()), 2), fixed_arm=round(float(P[C][m].mean()), 2)) for nm, m in (('low', q <= 1 / 3), ('mid', (q > 1 / 3) & (q <= 2 / 3)), ('high', q > 2 / 3))}
        res['fams'][fam] = r; tests += [(fam, 'adr_vs_base'), (fam, 'adr_vs_fixed')]
    Pj = window(X, JUDGE); Pj = Pj[Pj.P90.notna()]; Pe = window(X, EARLY); Pe = Pe[Pe.P90.notna()]
    res['p90'] = dict(types=len(p90), judge=cmp(Pj, 'P90', 'BASE'), early=cmp(Pe, 'P90', 'BASE'), judge_by_fam={f: cmp(Pj[Pj.fam == f], 'P90', 'BASE') for f in FAMS}, early_by_fam={f: cmp(Pe[Pe.fam == f], 'P90', 'BASE') for f in FAMS})
    ps = [res['fams'][f]['judge'][t]['p'] for f, t in tests] + [res['p90']['judge']['p']]; ps = [1.0 if p is None else p for p in ps]; adj = holm(np.array(ps))
    res['holm'] = [dict(test=f'{f}:{t}', p=p, holm=round(float(a), 4)) for (f, t), p, a in zip(tests + [('ALL', 'p90_vs_base')], ps, adj)]
    # per-type table (described): judge window, the family's frozen arms + P90
    tt = []
    for (fam, stp), g in window(X, JUDGE).groupby(['fam', 'setup_type']):
        if len(g) < 20: continue
        K, C = f"K{res['fams'][fam]['k_star']}", f"F{res['fams'][fam]['c_star']}"
        tt.append(dict(fam=fam, setup=stp, n=int(len(g)), days=int(g.d.nunique()), base=round(float(g.BASE.sum()), 0), adr=round(float(g[K].sum()), 0), fixed=round(float(g[C].sum()), 0), p90=None if g.P90.isna().all() else round(float(g.P90.sum()), 0), stop_med=round(float(g.d0.median()), 1)))
    res['per_type_judge'] = tt
    X.to_parquet(os.path.join(OUT, 'arms.parquet')); json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); json.dump(p90, open(os.path.join(OUT, 'p90_stops.json'), 'w'), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ('per_type_judge',)}, indent=1, default=str)[:200]); print('saved', OUT)


def selftest():
    ok = 0
    # 1 the stop arithmetic through the real engine: a long at 100 that dips 10 then reaches the target 120
    sec = np.arange(0, 400, 1.0); px = np.concatenate([np.full(50, 101.0), np.linspace(101, 100, 10), np.linspace(100, 90, 40), np.linspace(90, 121, 150), np.full(150, 121.0)]); size = np.ones(len(sec))
    band = live_band(0.0)
    def one(side, stop, t1, p):
        return SF.simulate_fire_by_model(sec, p, size, 5.0, 390.0, side, 100.0, 100.0, stop, t1, band, 'STOP_TARGET_EXPIRY', rth=True)
    a, b = one(1, 100 - 5, 120, px), one(1, 100 - 15, 120, px); assert a['filled'] and b['filled'] and a['outcome'] == 'STOP_HIT' and b['outcome'] == 'TARGET_HIT' and b['dollars'] > 0 > a['dollars'], (a, b); ok += 1
    pm = 200 - px; a, b = one(-1, 100 + 5, 80, pm), one(-1, 100 + 15, 80, pm); assert a['outcome'] == 'STOP_HIT' and b['outcome'] == 'TARGET_HIT', (a, b); ok += 1
    # 2 ADR20 never reads its own day
    T = adr20_table(); R = json.load(open(os.path.join(OUT, 'rth_range.json'))); R[-1] = dict(R[-1], hi=float(R[-1]['hi']) + 5000); p = os.path.join(OUT, '_st.json'); json.dump(R, open(p, 'w')); T2 = adr20_table(p); os.remove(p)
    assert abs(T.adr.iloc[-1] - T2.adr.iloc[-1]) < 1e-9 and abs(T.adr.iloc[-1] - T.rng.iloc[-21:-1].mean()) < 1e-9; ok += 1
    # 3 adr_for on a non-session date reads the next session's value (built only from earlier days)
    assert abs(adr_for(['2026-12-13'], T)[0] - T.adr[T.dte == '2026-12-14'].iloc[0]) < 1e-9; ok += 1
    # 4 bootstrap: a sure gain gives p 0, a sure loss p 1, the daily sum is right; holm monotone
    rng = np.random.default_rng(1); day = np.repeat(np.arange(30), 10)
    assert day_boot(np.full(300, 2.0), day)['p'] == 0.0 and day_boot(np.full(300, -2.0), day)['p'] == 1.0 and abs(day_boot(np.full(300, 2.0), day)['usd_day'] - 20.0) < 1e-9; h = holm(np.array([.01, .04, .03])); assert abs(h[0] - .03) < 1e-9 and abs(h[2] - .06) < 1e-9 and abs(h[1] - .06) < 1e-9; ok += 1
    print(f'selftest {ok}/5 passed')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--selftest', action='store_true'); ap.add_argument('--run', action='store_true'); ap.add_argument('--look-id', type=int); a = ap.parse_args()
    if a.selftest: selftest()
    elif a.run: run(a.look_id)
