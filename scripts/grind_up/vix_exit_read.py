"""Grind-up x VIX state, and grind-up exits (docs/GRIND_UP_VIX_EXIT_PREREG_20261130.md). LEADS ONLY: the 563 research grind entries'
outcomes were already read (looks 651 / 656). Counted mode logs TWO ledger looks first (hr-023: family grind_up_vix_20261130 tests 4,
family grind_up_exit_20261130 tests 3), then reads prices after T through scripts/grind_up/read.py attach_outcomes (the research's own
outcome code, hr-022) and cross-checks that it reproduces looks 651 / 656 exactly. --dry: random outcomes for the VIX part (no look).
Usage: scratch/.venv/bin/python scripts/grind_up/vix_exit_read.py [--dry] [--seed 1]"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
spec = importlib.util.spec_from_file_location('gu_read', os.path.join(HERE, 'read.py'))
RD = importlib.util.module_from_spec(spec)
sys.modules['gu_read'] = RD
spec.loader.exec_module(RD)
spec2 = importlib.util.spec_from_file_location('gu_build', os.path.join(HERE, 'build_events.py'))
GB = importlib.util.module_from_spec(spec2)
sys.modules['gu_build'] = GB
spec2.loader.exec_module(GB)

PREREG = 'docs/GRIND_UP_VIX_EXIT_PREREG_20261130.md'
WIN = {'explore': ('2023-03-07', '2025-05-16'), 'sealed': ('2025-05-17', '2026-06-14')}
REPRO = {'explore': 0.22630339346724654, 'sealed': 0.20117300922158368}       # looks 651 / 656 PRIMARY means
NB, SEED = 5000, 642
FLAGS = ['V1_vix_trend_down', 'V2_vix_open_down', 'V3_vix9d_below_vix', 'V4_vxn_low']
EXITS = ['E1_grind_breaks', 'E2_time_1500', 'E3_highs_stop_rising']
OUT = os.path.join(ROOT, 'scratch', 'grind_up')


def vix_flags(dates, since='2022-06-01'):
    """Causal daily VIX-family flags per trade date (opens are the 09:30 prints, known before any 10:00 entry)."""
    from ml_meta_labeling.db import get_connection
    cur = get_connection().cursor()
    cur.execute("SELECT symbol, trade_date::text, open::float, close::float FROM iv_daily_history WHERE symbol IN ('VIX','VIX9D','VXN','VIX1D','VVIX') AND trade_date >= %s ORDER BY 1, 2", (since,))
    iv = pd.DataFrame(cur.fetchall(), columns=['sym', 'date', 'o', 'c'])
    P = {s: g.set_index('date').sort_index() for s, g in iv.groupby('sym')}
    vix, v9, vxn = P['VIX'], P['VIX9D'], P['VXN']
    rows = []
    for d in dates:
        r = dict(date=d)
        pv = vix[vix.index < d]
        if d in vix.index and len(pv) >= 5:
            prev_c = pv.c.iloc[-1]
            r['V1_vix_trend_down'] = float(prev_c < pv.c.iloc[-5:].mean())
            r['V2_vix_open_down'] = float(vix.at[d, 'o'] < prev_c)
            r['vix_open'] = vix.at[d, 'o']
        if d in vix.index and d in v9.index:
            r['V3_vix9d_below_vix'] = float(v9.at[d, 'o'] < vix.at[d, 'o'])
        px = vxn[vxn.index < d]
        if d in vxn.index and len(px) >= 60:
            r['V4_vxn_low'] = float(vxn.at[d, 'o'] < px.c.iloc[-60:].median())
        if 'VIX1D' in P and d in P['VIX1D'].index and d in vix.index:
            r['vix1d_over_vix_open'] = P['VIX1D'].at[d, 'o'] / vix.at[d, 'o']
        rows.append(r)
    return pd.DataFrame(rows)


def boot_mean(v, day, rng):
    ok = np.isfinite(v)
    v, day = v[ok], day[ok]
    days = np.unique(day)
    ix = {d: np.flatnonzero(day == d) for d in days}
    bs = np.array([v[np.concatenate([ix[d] for d in rng.choice(days, len(days))])].mean() for _ in range(NB)])
    return dict(n=int(len(v)), days=int(len(days)), mean=float(v.mean()), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                p_two=float(2 * min((bs <= 0).mean(), (bs >= 0).mean())))


def holm(ps):
    order = np.argsort(ps)
    adj = np.empty(len(ps))
    run = 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i]))
        adj[i] = run
    return adj.tolist()


def exit_moves(E):
    """E1 / E2 / E3 exit prices walked forward with the research's own zigzag state (GrindWalker over all bars, the batch build)."""
    mn = GB.load_minutes('2026-06-14')
    sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_sealed.parquet'), columns=['date', 'sec', 'sigma'])
    sig = mn[['date', 'sec']].merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)
    W = GB.GrindWalker()
    rows = []
    for date, sec, c, h, l, code, s, ts in zip(mn.date.to_numpy(object), mn.sec.to_numpy(np.int64), mn.c.to_numpy(float), mn.h.to_numpy(float),
                                               mn.l.to_numpy(float), mn.code.to_numpy(object), sig, mn.t_start.to_numpy(np.int64)):
        rows.extend(W.step(date, int(sec), float(c), float(h), float(l), code, float(s), int(ts)))
    R = pd.DataFrame(rows)
    R = R[(R['T'] > GB.T_FROM) & (R['T'] <= RD.RTH1)]
    by = {d: g.sort_values('T') for d, g in R.groupby('date')}
    rth = mn[(mn.sec >= RD.RTH0) & (mn.sec < RD.RTH1)]
    c1500 = rth[rth.sec == RD.RTH0 + 5.5 * 3600 - 60].set_index('date').c
    out = []
    for d, T in zip(E.date, E['T']):
        g = by.get(d)
        g = g[g['T'] > T] if g is not None else pd.DataFrame(columns=R.columns)
        e1 = g[(g.side == 1) & (g.swing <= g.prev)].head(1)
        e3 = g[(g.side == -1) & (g.swing < g.prev)].head(1)
        out.append(dict(e1_px=float(e1.px_T.iloc[0]) if len(e1) else np.nan, e1_T=float(e1['T'].iloc[0]) if len(e1) else np.nan,
                        e3_px=float(e3.px_T.iloc[0]) if len(e3) else np.nan, e3_T=float(e3['T'].iloc[0]) if len(e3) else np.nan,
                        e2_px=float(c1500.get(d, np.nan)) if T <= RD.RTH0 + 5.5 * 3600 else np.nan))   # an entry at 15:00 exits at once (move 0)
    return pd.DataFrame(out, index=E.index)


def log_look(family, tests, label):
    o = dict(family=family, dataWindow='2023-03-07..2026-06-12 (the 563 grind entries: explore + the spent sealed year; leads only)', kind='EXPLORE',
             tests=tests, label=label, script='scripts/grind_up/vix_exit_read.py', prereg=PREREG)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    A = ap.parse_args()
    ev = pd.read_parquet(os.path.join(OUT, 'events.parquet'))
    G = ev[(ev.side == 1) & (ev.k >= 2) & (ev.quiet == True)].copy()  # noqa: E712
    G['era'] = np.where(G.date <= WIN['explore'][1], 'explore', 'sealed')
    G = G.merge(vix_flags(sorted(G.date.unique())), on='date', how='left').reset_index(drop=True)
    rng = np.random.default_rng(A.seed if A.dry else SEED)
    res = dict(mode='DRY' if A.dry else 'COUNTED', n_entries=len(G), by_era=G.era.value_counts().to_dict(),
               flag_counts={f: dict(yes=int((G[f] == 1).sum()), no=int((G[f] == 0).sum()), missing=int(G[f].isna().sum())) for f in FLAGS})
    if A.dry:
        G['ex'] = rng.normal(0, 1, len(G)) * np.sqrt((RD.RTH1 - G['T']) / 3600.0)
        res['looks'] = None
    else:
        res['looks'] = dict(vix=log_look('grind_up_vix_20261130', 4, 'Grind up x VIX state at entry (VIX trend, VIX open, VIX9D vs VIX, VXN level)'),
                            exit=log_look('grind_up_exit_20261130', 3, 'Grind up exits vs hold to close: grind breaks, 15:00, highs stop rising'))
        parts = []
        for era, (d0, d1) in WIN.items():
            g = G[G.era == era].copy()
            g = RD.attach_outcomes(g, d0, d1)
            g['ex'] = g.m_day - g.base_day
            res[f'repro_{era}'] = dict(mean=float(g.ex.mean()), expected=REPRO[era], match=bool(abs(g.ex.mean() - REPRO[era]) < 1e-12))
            parts.append(g)
        G = pd.concat(parts).sort_index()
        if not all(res[f'repro_{e}']['match'] for e in WIN):
            json.dump(res, open(os.path.join(OUT, 'vix_exit_COUNTED.json'), 'w'), indent=1, default=float)
            sys.exit('REPRO MISMATCH: outcome code does not reproduce looks 651 / 656; nothing reported')
    day = G.date.to_numpy(object)
    ex = G.ex.to_numpy(float)
    V = {}
    for f in FLAGS:
        yes, no = (G[f] == 1).to_numpy(), (G[f] == 0).to_numpy()
        diff = _block_diff(ex[yes], day[yes], ex[no], day[no], rng)
        diff['yes_mean'], diff['no_mean'] = float(ex[yes].mean()), float(ex[no].mean())
        diff['by_era'] = {e: float(ex[yes & (G.era == e).to_numpy()].mean() - ex[no & (G.era == e).to_numpy()].mean()) for e in WIN}
        V[f] = diff
    adj = holm([V[f]['p_two'] for f in FLAGS])
    for f, a in zip(FLAGS, adj):
        V[f]['p_holm'] = a
        V[f]['lead'] = bool(a < 0.05 and V[f]['diff'] > 0 and min(V[f]['by_era'].values()) > 0)
    res['VIX'] = V
    if not A.dry:
        X = exit_moves(G)
        u = G.u_T.to_numpy(float)
        pT = G.px_T.to_numpy(float)
        e0 = G.m_day.to_numpy(float)
        Ex = {}
        for name, col, tcol in (('E1_grind_breaks', 'e1_px', 'e1_T'), ('E2_time_1500', 'e2_px', None), ('E3_highs_stop_rising', 'e3_px', 'e3_T')):
            px = X[col].to_numpy(float)
            trig = np.isfinite(px)
            mv = np.where(trig, (px - pT) / u, e0)
            pdiff = mv - e0
            b = boot_mean(pdiff, day, rng)
            b.update(rule_mean_move=float(np.nanmean(mv)), hold_mean_move=float(np.nanmean(e0)), triggered=float(trig.mean()),
                     usd_rule=float(np.nanmean(np.where(trig, px - pT, G.usd_day.to_numpy(float)) * 2 - 2)), usd_hold=float(np.nanmean(G.usd_day.to_numpy(float) * 2 - 2)),
                     by_era={e: float(np.nanmean(pdiff[(G.era == e).to_numpy()])) for e in WIN})
            if tcol:
                held = (X[tcol].to_numpy(float) - G['T'].to_numpy(float)) / 60.0
                b['median_minutes_held_when_triggered'] = float(np.nanmedian(held[trig])) if trig.any() else None
            Ex[name] = b
        adj = holm([Ex[k]['p_two'] for k in EXITS])
        for k, a in zip(EXITS, adj):
            Ex[k]['p_holm'] = a
            Ex[k]['lead'] = bool(a < 0.05 and Ex[k]['mean'] > 0 and min(Ex[k]['by_era'].values()) > 0)
        res['EXITS'] = Ex
        res['context_vix1d_over_vix'] = dict(corr_with_excess=float(pd.Series(ex).corr(G.vix1d_over_vix_open)), n=int(G.vix1d_over_vix_open.notna().sum()))
    out = os.path.join(OUT, f"vix_exit_{res['mode']}{'_seed' + str(A.seed) if A.dry else ''}.json")
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


def _block_diff(a, ga, b, gb, rng):
    days = np.unique(np.concatenate([ga, gb]))
    ia = {d: np.flatnonzero(ga == d) for d in days}
    ib = {d: np.flatnonzero(gb == d) for d in days}
    bs = []
    for _ in range(NB):
        dd = rng.choice(days, len(days))
        xa, xb = np.concatenate([ia[d] for d in dd]), np.concatenate([ib[d] for d in dd])
        if len(xa) and len(xb):
            bs.append(a[xa].mean() - b[xb].mean())
    bs = np.array(bs)
    return dict(diff=float(a.mean() - b.mean()), n_yes=int(len(a)), n_no=int(len(b)), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                p_two=float(2 * min((bs <= 0).mean(), (bs >= 0).mean())), p_le0=float((bs <= 0).mean()))


if __name__ == '__main__':
    main()
