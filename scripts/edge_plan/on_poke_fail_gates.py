#!/usr/bin/env python3
"""Register row 667 (explore, SIX counted tests; prereg docs/ON_POKE_FAIL_GATES_EXPLORE_20261217.md, look 1750): which pre-set reading picks the poke-and-fail trades
worth taking. Events = row 666's (scratch/edge_plan/on_poke_fail_all_day/events.parquet); readings rebuilt from the same NQ frame (failed_breaks / grind_shakeout).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/on_poke_fail_gates.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import failed_breaks as FB  # noqa: E402
OUT = os.path.join(FB.V.ROOT, 'scratch', 'edge_plan', 'on_poke_fail_gates'); EV = os.path.join(FB.V.ROOT, 'scratch', 'edge_plan', 'on_poke_fail_all_day', 'events.parquet')
GATES = [('rel_volume', 'low'), ('poke_depth_adr', 'low'), ('vix9d_vix', 'low'), ('adr_over_price', 'low'), ('on_width_adr', 'high'), ('prior_tests', 'low')]


def vix_ratio():
    import psycopg2
    env = {}
    for line in open(os.path.join(FB.V.ROOT, '.env')):
        if '=' in line and not line.strip().startswith('#'): k, v = line.strip().split('=', 1); env[k] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=env.get('DB_HOST', 'localhost'), port=int(env.get('DB_PORT', 5432)), dbname=env['DB_NAME'], user=env['DB_USER'], password=env['DB_PASSWORD'])
    X = pd.read_sql("SELECT trade_date, symbol, close::float AS c FROM iv_daily_history WHERE symbol IN ('VIX','VIX9D') AND trade_date >= '2016-01-01' AND trade_date <= '2025-05-16'", c); c.close()
    P = X.pivot_table(index='trade_date', columns='symbol', values='c'); P.index = pd.to_datetime(P.index); return (P.VIX9D / P.VIX).dropna().sort_index()


def readings(Ev):
    FB.WIN['S1'] = (570, 900)
    B = FB.L.load('NQ', FB.LO, FB.HI); Vv = FB.GS.volumes('NQ', FB.LO, FB.HI)
    Z = FB.GS.cash(B, Vv); T = FB.L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); R = FB.refs(B, Z, T); del B
    P = Z.pivot_table(index='trade_date', columns='et', values='vol', aggfunc='sum').sort_index(); base = P.rolling(20, min_periods=15).mean().shift(1)
    et, vol, hi, lo = Z.et.to_numpy(), Z.vol.to_numpy(), Z.high.to_numpy(), Z.low.to_numpy(); vr = vix_ratio(); out = []
    for r in Ev.itertuples():
        td = pd.Timestamp(r.trade_date); rr = R.get(td) or R.get(r.trade_date); ik, ij = int(r.ik), int(r.ij)
        mins = et[ik:ij + 1]; b = base.loc[td, mins].to_numpy(float) if td in base.index else np.full(len(mins), np.nan)
        rel = float(vol[ik:ij + 1].sum() / np.nansum(b)) if np.isfinite(b).all() and np.nansum(b) > 0 else np.nan
        depth = (r.level - (r.stop + 1)) / r.adr
        prior = vr[vr.index < td]; v = float(prior.iloc[-1]) if len(prior) else np.nan
        onw = (rr['onh'] - rr['onl']) / r.adr if rr and rr.get('onh') is not None else np.nan
        near = 0.05 * r.adr; i0 = rr['i0'] if rr else ik
        tests = int((lo[i0:ik] <= rr['onl'] + near).sum()) if r.f == 1 else int((hi[i0:ik] >= rr['onh'] - near).sum())
        out.append(dict(rel_volume=rel, poke_depth_adr=depth, vix9d_vix=v, adr_over_price=r.adr / abs(r.level), on_width_adr=onw, prior_tests=tests))
    return pd.concat([Ev.reset_index(drop=True), pd.DataFrame(out)], axis=1)


def split(X, g, good):
    q = X[g].rank(pct=True, method='first'); hi, lo = X[q > 2 / 3], X[q <= 1 / 3]
    return (lo, hi) if good == 'low' else (hi, lo)


def run():
    os.makedirs(OUT, exist_ok=True)
    Ev = readings(pd.read_parquet(EV)); Ev.to_parquet(os.path.join(OUT, 'events_readings.parquet'))
    h = Ev.trade_date < pd.Timestamp(FB.HALF); res, ps = {}, []
    for g, good in GATES:
        X = Ev.dropna(subset=[g]); G, Bd = split(X, g, good)
        p, ci, d = FB.L.diff_boot(G.gross.to_numpy(), G.trade_date.to_numpy(), Bd.gross.to_numpy(), Bd.trade_date.to_numpy())
        hv = []
        for m in (X.trade_date < pd.Timestamp(FB.HALF), X.trade_date >= pd.Timestamp(FB.HALF)):
            g2, b2 = split(X[m], g, good); hv.append(float(g2.gross.mean() - b2.gross.mean()))
        res[g] = dict(good=good, n=int(len(X)), gap=float(d), ci90=[float(c) for c in ci], p=float(p), halves=hv, good_after_cost=float(G.gross.mean() - FB.COST_NOW),
                      good_usd_at_910=float((G.gross.mean() - FB.COST_NOW) * FB.ADR_NOW * 2), bad_usd_at_910=float((Bd.gross.mean() - FB.COST_NOW) * FB.ADR_NOW * 2), cuts=[float(X[g].quantile(1 / 3)), float(X[g].quantile(2 / 3))])
        ps.append(float(p))
    order, run_ = np.argsort(ps), 0.0
    for rank, i in enumerate(order):
        run_ = max(run_, min(1.0, (len(ps) - rank) * ps[i])); res[GATES[i][0]]['holm'] = run_
    # scan null: permute the six readings together across events; standardized gaps; largest vs observed
    M = Ev[[g for g, _ in GATES]].to_numpy(float); y = Ev.gross.to_numpy(float); rng = np.random.default_rng(667)
    def gaps(Mx):
        out = []
        for j, (g, good) in enumerate(GATES):
            col = Mx[:, j]; ok = np.isfinite(col); q = pd.Series(col[ok]).rank(pct=True, method='first').to_numpy(); yy = y[ok]
            a, b = yy[q <= 1 / 3].mean(), yy[q > 2 / 3].mean(); out.append((a - b) if good == 'low' else (b - a))
        return np.array(out)
    obs = gaps(M); perms = np.array([gaps(M[rng.permutation(len(M))]) for _ in range(1000)]); sd = perms.std(0); zmax = (obs / sd).max(); fam_p = float(((perms / sd).max(1) >= zmax).mean())
    for (g, good) in GATES:
        t = res[g]; t['passed'] = bool(t['holm'] <= 0.05 and min(t['halves']) > 0 and t['good_after_cost'] > 0 and fam_p <= 0.10)
        print(f"COUNTED {g} ({good} good): gap {t['gap']:+.4f} ADR (90% {t['ci90'][0]:+.4f}..{t['ci90'][1]:+.4f}) p {t['p']:.3f} Holm {t['holm']:.3f}; halves {t['halves'][0]:+.4f}/{t['halves'][1]:+.4f}; good third ~${t['good_usd_at_910']:+.2f} vs bad ${t['bad_usd_at_910']:+.2f}; cuts {t['cuts'][0]:.3f}/{t['cuts'][1]:.3f} -> {'PASS' if t['passed'] else 'NOT SHOWN'}")
    print(f"scan null: largest standardized gap {zmax:.2f}, family p {fam_p:.3f}")
    J = Ev[Ev.arm == 'joined']; jd = {}
    for g, good in GATES:
        X = J.dropna(subset=[g]); G, Bd = split(X, g, good); jd[g] = dict(n=int(len(X)), good_usd=round(float((G.gross.mean() - FB.COST_NOW) * FB.ADR_NOW * 2), 2), bad_usd=round(float((Bd.gross.mean() - FB.COST_NOW) * FB.ADR_NOW * 2), 2))
    print('  described inside ES-joined', json.dumps(jd))
    json.dump(dict(gates=res, family_p=fam_p, zmax=float(zmax), joined=jd), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps({g: res[g]['passed'] for g, _ in GATES}))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
