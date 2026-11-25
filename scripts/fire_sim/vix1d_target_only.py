"""Door 2D: target-only widening on high-0DTE days. Prereg: docs/VIX1D_TARGET_ONLY_2D_PREREG_20261124.md. Built from vix1d_exit_width.py (door 2C, after its J70 fixes).
Usage: scripts/msm/guard.sh 3000 scratch/.venv/bin/python -W ignore scripts/fire_sim/vix1d_target_only.py"""
import os, sys, json, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vx_flow'))
import globex_exit_variants as GV          # sets up store / fills / fire_sim / leaderboard paths (J20)
from globex_exit_variants import store, fills, FS, LB, load_lag_classification, _ts_to_session_sec, assert_no_sealed
from simulate_fires import _resolve_fire_live_delay   # amendment 1 (J70): per-fire create_lag_min provenance
import daily_doors as DD

DATE_START, DATE_END = '2026-07-09', '2026-11-20'
H1_END, H2_START = '2026-10-10', '2026-10-13'
SIM = os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'); FIRES = os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')
LAG = os.path.join(ROOT, 'scratch', 'fire_sim', 'live_lag.json')
N_BOOT, N_PERM, SEED = 5000, 2000, 20261124

def day_factors():
    """Per session date: tercile label and causal factor m for LOW/MID/HIGH, for O1 (RTH) and O3 (Globex)."""
    D = DD.prepare(); D['r1d'] = D['VIX1D'] / D['VIX']; D['pct'] = DD.pct_trailing(D['r1d'])
    D['terc'] = np.where(D.pct >= 2 / 3, 'HIGH', np.where(D.pct < 1 / 3, 'LOW', np.where(D.pct.notna(), 'MID', None)))
    out = {}
    idx = list(D.index)
    for i, d in enumerate(idx):
        if d < pd.Timestamp(DATE_START) - pd.Timedelta(days=5) or d > pd.Timestamp(DATE_END): continue
        P = D.iloc[:i]; P = P[(P.index < pd.Timestamp('2025-05-17')) | (P.index >= pd.Timestamp('2026-06-15'))]   # amendment 1 (J70): calibration never reads the sealed window
        W = P.iloc[-250:]
        rec = {'terc': D['terc'].iloc[i]}
        for y in ('o1', 'o3'):
            w = W.dropna(subset=[y, 'terc']); base = w[y].mean()
            rec[y] = {t: float(np.clip(w[w.terc == t][y].mean() / base, 0.5, 2.0)) if (w.terc == t).sum() >= 20 and base > 0 else 1.0 for t in ('LOW', 'MID', 'HIGH')}
        out[str(d.date())] = rec
    return out

def main():
    fac = day_factors()
    loaded = LB.load_clean_sim_data(SIM, fires_path=FIRES); sdf = loaded['simulable_df'].copy()
    fdf = pd.read_parquet(FIRES, columns=['id', 'is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'expires_at'])
    sdf = sdf.drop(columns=[c for c in ('expires_at',) if c in sdf.columns]).merge(fdf, on='id', how='left')
    sdf = sdf[(sdf.sim_exit_model == 'STOP_TARGET_EXPIRY') & (sdf.session_date.astype(str) >= DATE_START) & (sdf.session_date.astype(str) <= DATE_END)].copy()
    assert_no_sealed(sdf['session_date'], label='2D fires')
    sdf = sdf.dropna(subset=['entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level']).sort_values(['session_date', 'fired_at', 'id'])
    live_lag = json.load(open(LAG)); lag_cls = load_lag_classification(sdf['setup_type'].unique())
    rows = []
    for d, grp in sdf.groupby('session_date', sort=True):
        d = str(d)
        if d not in fac or fac[d]['terc'] is None: continue
        s = store.load_session(d, 'NQ')
        if s is None or len(s) == 0: continue
        sec, px = s['sec'].values, s['price'].values; open_us = store.session_open_utc_us(d); close_s = FS.session_close_sec(d)
        for r in grp.itertuples():
            rth = str(r.session) == 'RTH'; y = 'o1' if rth else 'o3'
            delay_s = _resolve_fire_live_delay(r.setup_type, r.create_lag_min, lag_cls, live_lag); band = fills.live_band(delay_s)   # amendment 1 (J70)
            t_exp = _ts_to_session_sec(r.expires_at, open_us)
            t_dec = _ts_to_session_sec(r.fired_at, open_us); t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(close_s))   # amendment 1 (J70): RTH ends 16:00
            side = 1 if int(r.is_long) == 1 else -1
            lo_, hi_, st, t1 = float(r.entry_zone_low), float(r.entry_zone_high), float(r.stop_level), float(r.t1_level)
            res_a0 = FS.simulate_fire(sec, px, t_dec, t_close, side, lo_, hi_, st, t1, band, rth=rth)['dollars']
            mh = max(1.0, fac[d][y]['HIGH']); entry_ref = 0.5 * (lo_ + hi_)
            t1_w = entry_ref + side * abs(t1 - entry_ref) * mh            # target only; designed stop kept
            res_t = FS.simulate_fire(sec, px, t_dec, t_close, side, lo_, hi_, st, t1_w, band, rth=rth)['dollars']
            rows.append(dict(id=int(r.id), session_date=d, sess='RTH' if rth else 'GLX', terc=fac[d]['terc'], m=mh, fam=str(r.strategy_family),
                             A0=float(res_a0), TW=float(res_t)))
        print(d, len(rows), flush=True)
    df = pd.DataFrame(rows); df['dT'] = df.TW - df.A0          # target widened (by the day's HIGH factor) minus designed
    df.to_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'vix1d_target_only_rows.parquet'))
    rng = np.random.default_rng(SEED); res = {'n': len(df), 'cells': []}
    def dayboot(x, col='dT'):
        g = x.groupby('session_date')[col]; sums, cnts = g.sum().values, g.count().values; k = len(sums)
        idx = rng.integers(0, k, (N_BOOT, k)); bs = sums[idx].sum(1) / cnts[idx].sum(1)
        return float(x[col].mean()), [round(float(np.quantile(bs, .05)), 2), round(float(np.quantile(bs, .95)), 2)], max(float(2 * min((bs <= 0).mean(), (bs >= 0).mean())), 1 / N_BOOT), k
    for s_ in ('RTH', 'GLX'):
        x = df[df.sess == s_]; h = x[x.terc == 'HIGH']
        obs, ci, p, k = dayboot(h)
        days = x.groupby('session_date').terc.first(); nh = int((days == 'HIGH').sum()); dlist = days.index.values; nulls = []
        dmean = x.groupby('session_date').dT.agg(['sum', 'count'])
        for _ in range(N_PERM):
            pick = rng.choice(dlist, nh, replace=False); sub = dmean.loc[pick]; nulls.append(float(sub['sum'].sum() / sub['count'].sum()))
        nulls = np.array(nulls); mu = nulls.mean(); p_perm = float(((np.abs(nulls - mu) >= abs(obs - mu)).sum() + 1) / (N_PERM + 1))
        h1 = h[h.session_date <= H1_END]['dT'].mean(); h2 = h[h.session_date >= H2_START]['dT'].mean()
        cell = {'cell': f'{s_} target-only HIGH days T - A0', 'tier': 'primary', 'n': len(h), 'days': k, 'mean_diff': round(obs, 2), 'ci90': ci, 'p': round(p, 4),
                'p_perm_centred': round(p_perm, 4), 'null_mean': round(float(mu), 2), 'halves': [round(float(h1), 2), round(float(h2), 2)],
                'A0_mean_HIGH': round(float(h.A0.mean()), 2), 'T_mean_HIGH': round(float(h.TW.mean()), 2), 'm_HIGH_mean': round(float(h.m.mean()), 3),
                'by_family': {f: {'n': int((h.fam == f).sum()), 'mean_diff': round(float(h[h.fam == f].dT.mean()), 2) if (h.fam == f).any() else None} for f in ('MEAN_REVERSION', 'CONTINUATION')},
                'all_days_target_widened_mean_diff': round(float(x.dT.mean()), 2)}
        res['cells'].append(cell); print(json.dumps(cell), flush=True)
    prim = sorted(res['cells'], key=lambda c: c['p'])
    for i, c in enumerate(prim):
        c['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
        c['PASS'] = bool(c['holm_pass'] and c['p_perm_centred'] <= 0.10 and c['halves'][0] > 0 and c['halves'][1] > 0)
    print('VERDICT', [(c['cell'], c['mean_diff'], c['p'], c['p_perm_centred'], c['holm_pass'], c['PASS']) for c in prim])
    json.dump(res, open(os.path.join(ROOT, 'reports', 'vix1d_target_only_explore_2026-11-24.json'), 'w'), indent=1, default=str)

if __name__ == '__main__':
    main()
