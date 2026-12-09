"""Register row 405 (docs/BREADTH_Q6_MODEL_ABLATION_PREREG_20261209.md; family breadth_q6_model_ablation_20261209): does the breadth group make the
market-state model better? BASE (v3 no_htf columns) vs BASE+B (+ the 30-column MODEL_GROUP) vs PLACEBO (the group from a different session, same
clock minute), all fitted in ONE pass on the cash-session NQ events 2016-10-03..2025-05-16. Reuses the real fitting / statistic code
(train_v2.run_folds, rank_ic, train_v3.columns / load_labels, t5_size targets + dm; hr-022). Folds are hard-capped at 2025-05-16.
  power          section 6: detectable gains from the saved no_htf / T5A out-of-sample predictions (no breadth read; look with tests = 0)
  check          outcome-blind: population, breadth coverage, placebo map never crosses a fold edge and never maps a session to itself
  freeze         write the prereg hash
  run --dry N    the whole pipeline on labels shuffled within the hour (synthetic outcomes, no look)
  run --go       THE look (tests = 2), refused unless the prereg hash matches the freeze
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_q6.py power|check|freeze|run --dry 1|run --go"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm, spearmanr

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'stat_model')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'stat_model', 'next_tests'))
import breadth_features as BF  # noqa: E402
import train_v3 as V3  # noqa: E402
import t5_size as T5  # noqa: E402
V = V3.V
CAP = pd.Timestamp('2025-05-16'); V.FREEZE = CAP            # Amendment 1.8: the folds, the loaders and the cost ADR all stop here
V3.STATE['arm'] = 'no_htf'
FAMILY, PREREG = 'breadth_q6_model_ablation_20261209', 'docs/BREADTH_Q6_MODEL_ABLATION_PREREG_20261209.md'
OUTD = os.path.join(BF.BD, 'q6'); FREEZE_FILE = os.path.join(OUTD, 'freeze_hash.txt'); ROOT = 'NQ'
SPLIT = pd.Timestamp('2022-12-14'); SEEDS = (11, 12, 13, 14, 15); NBOOT, BLOCK = 2000, 5; MDE_RULE = 0.010; RHO_RULE = 0.90


def doc_hash():
    return hashlib.sha256(open(os.path.join(REPO, PREREG), 'rb').read()).hexdigest()


def log_look(tests, label):
    payload = {'family': FAMILY, 'dataWindow': '2016-10-03..2025-05-16 NQ cash-session v3 events, breadth v3 (MODEL_GROUP 30)', 'kind': 'EXPLORE', 'tests': tests, 'label': label,
               'script': 'scripts/edge_plan/breadth_q6.py', 'prereg': PREREG, 'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def load_capped():
    """train_v3.load's merge with the cap applied BEFORE the tick re-check samples its three sessions (the held-back months are never recomputed)."""
    ev = pd.read_parquet(os.path.join(V.SM, f'events_{ROOT}.parquet')); ev['eid'] = np.arange(len(ev), dtype=np.int64)
    fb = pd.read_parquet(os.path.join(V.SM, f'features_bars_{ROOT}_v3.parquet')); fh = pd.read_parquet(os.path.join(V.SM, f'features_htf_{ROOT}.parquet'))
    for name, x in (('features_bars', fb), ('features_htf', fh)):
        if len(x) != len(ev) or not (x.decision_ts.values == ev.decision_ts.values).all():
            sys.exit(f'{name}_{ROOT} is not aligned with events_{ROOT}')
    fb['eid'] = ev.eid.values; ft = pd.read_parquet(os.path.join(V.SM, f'features_ticks_{ROOT}.parquet'))
    import features_ticks as FT
    FT.SYM = ROOT; evc = ev[ev.trade_date <= CAP]; days = np.array(sorted(evc.loc[evc.eid.isin(ft.eid), 'trade_date'].dt.strftime('%Y-%m-%d').unique())); fi = ft.set_index('eid')
    for ds in days[np.random.default_rng(42).choice(len(days), size=3, replace=False)]:
        rec = pd.DataFrame(FT.session_features((ds, evc[evc.trade_date.dt.strftime('%Y-%m-%d') == ds])), columns=['eid'] + FT.COLS).set_index('eid')
        if not np.allclose(rec.to_numpy(float), fi.reindex(rec.index)[FT.COLS].to_numpy(float), atol=1e-5, equal_nan=True):
            sys.exit(f'features_ticks EID DRIFT on {ds}')
    F = fb.merge(ft, on='eid', how='left').join(fh.drop(columns=['decision_ts']))
    em = F.decision_ts.dt.tz_convert('America/New_York'); clk = (em.dt.hour * 60 + em.dt.minute).to_numpy()
    F['v2pop'] = (F.session == 'GLOBEX').to_numpy() & ~((clk >= 960) & (clk < 1020))
    day = em.dt.tz_localize(None).dt.normalize(); close = day.map(BF.session_close_clock()).to_numpy()
    pop = (F.trade_date >= BF.START).to_numpy() & (F.trade_date <= CAP).to_numpy() & (clk >= 571) & (clk < close) & (day == F.trade_date).to_numpy()
    return ev[ev.trade_date <= CAP].reset_index(drop=True), F[pop].reset_index(drop=True)


def fold_edges():
    return [s for _, s, _ in V.folds() if s <= CAP]


def placebo_map(days, seed):
    """Each session -> a DIFFERENT session of its own 20-session block (random cyclic shift); blocks never straddle a fold edge."""
    rng = np.random.default_rng(seed); days = pd.DatetimeIndex(sorted(days)); seg = np.searchsorted(pd.DatetimeIndex(fold_edges()).values, days.values, side='right'); mp = {}
    for s in np.unique(seg):
        d = days[seg == s]
        for k in range(0, len(d), 20):
            b = d[k:k + 20]
            if len(b) == 1:
                b = d[max(0, k - 1):k + 1]                      # a 1-session tail joins its neighbour
            sh = int(rng.integers(1, len(b))); mp.update(dict(zip(b, np.roll(b, sh))))
    return mp


def breadth_cols(F, Fb, mp=None):
    t = F.decision_ts.dt.tz_convert('America/New_York').dt.tz_localize(None)
    if mp is not None:
        t = pd.to_datetime(F.trade_date.map(mp)) + (t - F.trade_date)
    return BF.asof_join(pd.Series(t.to_numpy()), Fb)[BF.MODEL_GROUP].reset_index(drop=True)


def ic_daily(P, L):
    """Per-session contributions of train_v2.rank_ic's hour-cell rank IC (their mean IS the IC); asserted equal to the real function."""
    y = L[(L.band == 'STRESS') & (L.side == 1)].set_index('eid').R_gross.reindex(P.eid).to_numpy(); g = np.asarray(V.cells_hour(P))
    ok = np.isfinite(y) & np.isfinite(P.s.to_numpy()); s_, y_, gs, g = P.s.to_numpy()[ok], y[ok], P.trade_date.to_numpy()[ok], g[ok]
    a = pd.Series(s_).groupby(g).rank(pct=True); b = pd.Series(y_).groupby(g).rank(pct=True); a = a - a.groupby(g).transform('mean'); b = b - b.groupby(g).transform('mean')
    xp = a * b; den = np.sqrt((a * a).sum() * (b * b).sum()); d = (xp.groupby(gs).sum() / den * len(np.unique(gs))).sort_index()
    assert abs(float(d.mean()) - V.rank_ic(P, L, V.cells_hour(P), n=10)[0]) < 1e-12, 'ic_daily drifted from train_v2.rank_ic'
    return d


def boot_p(d, seed=V.SEED):
    """One-sided p for mean(d) > 0: 5-session block bootstrap of the per-session series, centred under the null."""
    d = np.asarray(d, float); rng = np.random.default_rng(seed); m = len(d); k = int(np.ceil(m / BLOCK)); dc = d - d.mean()
    st = rng.integers(0, m - BLOCK + 1, size=(NBOOT, k)); bm = dc[(st[:, :, None] + np.arange(BLOCK)).reshape(NBOOT, -1)[:, :m]].mean(1)
    return float((np.sum(bm >= d.mean()) + 1) / (NBOOT + 1)), float(bm.std())


def hac_p(d, lag=20):
    d = np.asarray(d, float); n, mu = len(d), d.mean(); e = d - mu
    v = e @ e / n + 2 * sum((1 - l / (lag + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, lag + 1)); z = mu / np.sqrt(v / n)
    return float(z), float(norm.sf(z)), float(np.sqrt(v / n))


def power():
    look = log_look(0, 'Row 405 power (section 6): detectable gains from the saved no_htf / T5A predictions; no breadth read')
    ev, F = load_capped(); L = V3.load_labels(ROOT, ev, V.adr_cost(ev)); pop = set(F.eid)
    P = pd.read_parquet(os.path.join(V3.OUT, 'v3_preds_NQ_describe_no_htf.parquet')); P = P[P.eid.isin(pop) & (P.trade_date <= CAP)].reset_index(drop=True)
    d = ic_daily(P, L); _, se = boot_p(d.to_numpy()); res = dict(look=look, e1=dict(test_events=len(P), sessions=len(d), ic=float(d.mean()), se_ic=se, mde={}))
    for rho in (0.80, 0.90, 0.95):
        sd = se * np.sqrt(2 * (1 - rho)); res['e1']['mde'][str(rho)] = {f'alpha_{a}': float((norm.ppf(1 - a) + norm.ppf(0.8)) * sd) for a in (0.025, 0.05)}
    Q = pd.read_parquet(os.path.join(V3.OUT, 't5a_preds_NQ.parquet')); Q = Q[Q.eid.isin(pop) & (Q.trade_date <= CAP)]
    dq = Q.groupby('trade_date').se_model.mean().sort_index().to_numpy(); _, _, seq = hac_p(dq - dq.mean() + 1e-12); res['e2'] = dict(test_events=len(Q), sessions=len(dq), mse=float(Q.se_model.mean()), mde_pct={})
    for rho in (0.90, 0.95, 0.98):
        sd = seq * np.sqrt(2 * (1 - rho)); res['e2']['mde_pct'][str(rho)] = {f'alpha_{a}': float(100 * (norm.ppf(1 - a) + norm.ppf(0.8)) * sd / Q.se_model.mean()) for a in (0.025, 0.05)}
    res['holm_set'] = 'E2 alone (m = 1); E1 diagnostic' if res['e1']['mde'][str(RHO_RULE)]['alpha_0.025'] > MDE_RULE else 'E1 + E2 (m = 2)'
    os.makedirs(OUTD, exist_ok=True); json.dump(res, open(os.path.join(OUTD, 'power.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def check():
    ev, F = load_capped(); Fb = pd.read_parquet(BF.OUT, columns=['minute_et', 'avail_et', 'trade_date', 'clock'] + BF.MODEL_GROUP); B = breadth_cols(F, Fb)
    days = F.trade_date.unique(); mp = placebo_map(days, SEEDS[0]); e = pd.DatetimeIndex(fold_edges()).values
    cross = sum(np.searchsorted(e, np.datetime64(a), side='right') != np.searchsorted(e, np.datetime64(b), side='right') for a, b in mp.items())
    Bp = breadth_cols(F, Fb, mp); cols = V3.columns(F)
    print(json.dumps(dict(events=len(F), sessions=len(days), first=str(F.trade_date.min().date()), last=str(F.trade_date.max().date()), base_columns=len(cols), breadth_columns=len(BF.MODEL_GROUP),
                          breadth_row_found=float(B.notna().any(axis=1).mean()), breadth_nan_share=float(B.isna().mean().mean()), placebo_row_found=float(Bp.notna().any(axis=1).mean()),
                          placebo_self_maps=int(sum(a == b for a, b in mp.items())), placebo_crosses_fold_edge=int(cross), folds=[(n, str(s.date()), str(min(e_, CAP).date())) for n, s, e_ in V.folds() if s <= CAP],
                          overlap_with_base=sorted(set(cols) & set(BF.MODEL_GROUP)))))


def e2_fit(D, cols):
    import lightgbm as lgb
    sessions = np.array(sorted(D.trade_date.unique())); parts = []
    for name, s0, e0 in V.folds():
        i_s = int(np.searchsorted(sessions, np.datetime64(s0), side='left'))
        if i_s == 0:
            continue
        emb = sessions[i_s - 1]; s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
        tr = ((D.trade_date < emb) & (D.t_end_us < s_us)).to_numpy(); te = ((D.trade_date >= s0) & (D.trade_date <= e0)).to_numpy()
        if te.any():
            m = lgb.LGBMRegressor(**V.LGB).fit(D.loc[tr, cols], D.y[tr]); parts.append(pd.Series(m.predict(D.loc[te, cols]), index=D.index[te]))
    return pd.concat(parts).sort_index()


def run(dry, go):
    if (dry is None) == (not go):
        sys.exit('pass exactly one of --dry N or --go')
    if go and (not os.path.exists(FREEZE_FILE) or open(FREEZE_FILE).read().strip() != doc_hash()):
        sys.exit('refused: the prereg hash does not match the freeze')
    ev, F = load_capped(); Fb = pd.read_parquet(BF.OUT, columns=['minute_et', 'avail_et', 'trade_date', 'clock'] + BF.MODEL_GROUP)
    # v3's firing state, exactly as train_v3.main / run set it (the active rule demeans s before Gate A; run_folds calls it through V.rolling_threshold)
    fr = os.path.join(V3.OUT, 'fire_rule.json'); V3.STATE['rule'] = json.load(open(fr))['rule'] if os.path.exists(fr) else V3.STATE['rule']
    V3.STATE['rv'] = F.set_index('eid').rv_60; V3.STATE['rvF'] = F[['trade_date', 'rv_60']]
    bar_idx = pd.read_parquet(os.path.join(V.SM, f'stitched_1m_{ROOT}.parquet'), columns=[]).index          # timestamps only: no price of any bar is read here
    V3.STATE['pos'] = pd.Series(np.searchsorted(bar_idx.values, pd.DatetimeIndex(ev.bar_ts).values), index=ev.eid.values)   # = train_v3.bar_positions
    look = log_look(2, 'Row 405 RUN: BASE vs BASE+breadth vs PLACEBO; E1 hour-cell rank IC, E2 T5A squared error') if go else None
    L = V3.load_labels(ROOT, ev, V.adr_cost(ev)); L = L[L.eid.isin(set(F.eid))].reset_index(drop=True)
    if dry is not None:
        L = V3.shuffle_within_hour(L, F, plant=0.0, seed=1000 + dry)
    base = V3.columns(F); bcols = [f'b_{c}' for c in BF.MODEL_GROUP]; Lw = L[L.band == 'STRESS'].reset_index(drop=True); uw = V.T1.uniqueness(Lw)
    wts = {s_: pd.Series(uw[(Lw.side == s_).to_numpy()], index=Lw.eid[Lw.side == s_].to_numpy()) for s_ in (1, -1)}
    arms = {'BASE': (None, base), 'B': (breadth_cols(F, Fb), base + bcols)}
    for sd in (SEEDS[:1] if dry is not None else SEEDS):
        arms[f'PL{sd}'] = (breadth_cols(F, Fb, placebo_map(F.trade_date.unique(), sd)), base + bcols)
    Y = T5._build_grid_features(ROOT, ev, include_y=True, max_date=CAP); P, S, imp = {}, {}, None
    for name, (Bx, cols) in arms.items():
        Fx = F if Bx is None else pd.concat([F, Bx.set_axis(bcols, axis=1)], axis=1)
        print(f'--- arm {name}: {len(cols)} columns', flush=True); P[name], I = V.run_folds(Fx, L, cols, wts)
        if name == 'B':
            imp = I.groupby('feature').gain.mean().sort_values(ascending=False)
        D = Fx.merge(Y, on='eid', how='inner'); D = D[np.isfinite(D.y) & np.isfinite(D.x1) & np.isfinite(D.x2)].reset_index(drop=True)
        if dry is not None:
            D['y'] = np.random.default_rng(2000 + dry).permutation(D.y.to_numpy())
        pr = e2_fit(D, cols + ['x1', 'x2']); S[name] = pd.DataFrame({'eid': D.eid[pr.index].to_numpy(), 'trade_date': D.trade_date[pr.index].to_numpy(), 'y': D.y[pr.index].to_numpy(), 'pred': pr.to_numpy(),
                                                                     'late': (D.min_since_rth_open[pr.index] > 271).to_numpy() if 'min_since_rth_open' in D else False})
        S[name]['se'] = (S[name].y - S[name].pred) ** 2
    pls = [k for k in arms if k.startswith('PL')]
    # ----- E1: paired per-session IC contributions
    dI = {k: ic_daily(P[k], L) for k in arms}; dB = dI['B'] - dI['BASE']; dP = dI['B'] - sum(dI[k] for k in pls) / len(pls); dPB = sum(dI[k] for k in pls) / len(pls) - dI['BASE']
    sub = lambda Pk, m: V.rank_ic(Pk[m].reset_index(drop=True), L, V.cells_hour(Pk[m].reset_index(drop=True)), n=10)[0]
    halves = {h: sub(P['B'], m(P['B'])) - sub(P['BASE'], m(P['BASE'])) for h, m in (('first', lambda q: (q.trade_date < SPLIT).to_numpy()), ('second', lambda q: (q.trade_date >= SPLIT).to_numpy()))}
    years = {f: sub(P['B'], (P['B'].fold == f).to_numpy()) - sub(P['BASE'], (P['BASE'].fold == f).to_numpy()) for f in sorted(P['B'].fold.unique())}
    hr = P['B'].decision_ts.dt.tz_convert('America/New_York').dt.hour; hrb = P['BASE'].decision_ts.dt.tz_convert('America/New_York').dt.hour
    by_hour = {int(h): round(sub(P['B'], (hr == h).to_numpy()) - sub(P['BASE'], (hrb == h).to_numpy()), 4) for h in sorted(hr.unique())}
    E1 = dict(ic_base=float(dI['BASE'].mean()), ic_b=float(dI['B'].mean()), ic_placebo=float(np.mean([dI[k].mean() for k in pls])), gain=float(dB.mean()), p=boot_p(dB.to_numpy())[0], se=boot_p(dB.to_numpy())[1],
              gain_vs_placebo=float(dP.mean()), p_vs_placebo=boot_p(dP.to_numpy())[0], placebo_minus_base=float(dPB.mean()), halves=halves, years=years, years_positive=int(sum(v > 0 for v in years.values())), by_hour=by_hour)
    # ----- E2: daily mean squared-error gain (BASE - B), DM-HAC lag 20
    M = S['BASE'][['eid', 'trade_date', 'y', 'late', 'se', 'pred']].merge(S['B'][['eid', 'se', 'pred']], on='eid', suffixes=('_base', '_b'))
    for k in pls:
        M = M.merge(S[k][['eid', 'se']].rename(columns={'se': f'se_{k}'}), on='eid')
    M['se_pl'] = M[[f'se_{k}' for k in pls]].mean(axis=1); M['gain'] = M.se_base - M.se_b; M['gain_pl'] = M.se_pl - M.se_b
    z, p, _ = hac_p(M.groupby('trade_date').gain.mean().sort_index().to_numpy()); zp, pp, _ = hac_p(M.groupby('trade_date').gain_pl.mean().sort_index().to_numpy())
    blk = lambda q: dict(n=len(q), rel_mse_reduction=float(1 - q.se_b.mean() / q.se_base.mean()), ic_gain=float(spearmanr(q.y, q.pred_b).correlation - spearmanr(q.y, q.pred_base).correlation))
    E2 = dict(z=z, p=p, z_vs_placebo=zp, p_vs_placebo=pp, placebo_minus_base_pct=float(100 * (1 - M.se_pl.mean() / M.se_base.mean())), all=blk(M), first=blk(M[M.trade_date < SPLIT]), second=blk(M[M.trade_date >= SPLIT]),
              early_0931_1400=blk(M[~M.late.astype(bool)]), late_1401_close=blk(M[M.late.astype(bool)]))
    pw = json.load(open(os.path.join(OUTD, 'power.json'))) if os.path.exists(os.path.join(OUTD, 'power.json')) else {'holm_set': 'E1 + E2 (m = 2)'}
    m1 = pw['holm_set'].startswith('E2 alone'); gates1 = bool(E1['gain_vs_placebo'] > 0 and E1['p_vs_placebo'] < 0.10 and min(halves.values()) > 0 and E1['years_positive'] >= 4)
    gates2 = bool(E2['p_vs_placebo'] < 0.10 and E2['first']['rel_mse_reduction'] > 0 and E2['second']['rel_mse_reduction'] > 0)
    if m1:
        E1['PASS'] = None; E2['holm_alpha'] = 0.05; E2['PASS'] = bool(p < 0.05 and gates2)
    else:
        o = sorted([('E1', E1['p']), ('E2', p)], key=lambda x: x[1]); al = {o[0][0]: 0.025, o[1][0]: 0.05 if o[0][1] < 0.025 else 0.0}
        E1['holm_alpha'], E2['holm_alpha'] = al['E1'], al['E2']; E1['PASS'] = bool(E1['p'] < al['E1'] and gates1); E2['PASS'] = bool(p < al['E2'] and gates2)
    res = dict(look=look, dry=dry, prereg_sha256=doc_hash(), holm_set=pw['holm_set'], events=len(F), test_events=len(P['BASE']), E1=E1, E2=E2, top_features_B=imp.head(25).round(1).to_dict(),
               breadth_gain_share=float(imp[imp.index.str.startswith('b_')].sum() / imp.sum()))
    os.makedirs(OUTD, exist_ok=True); json.dump(res, open(os.path.join(OUTD, 'result.json' if go else f'dry_{dry}.json'), 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))
    if go:
        for k in ('BASE', 'B'):
            P[k].to_parquet(os.path.join(OUTD, f'preds_{k}.parquet'), index=False)
        M.to_parquet(os.path.join(OUTD, 'e2_errors.parquet'), index=False)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'power':
        power()
    elif cmd == 'check':
        check()
    elif cmd == 'freeze':
        os.makedirs(OUTD, exist_ok=True); open(FREEZE_FILE, 'w').write(doc_hash()); print('frozen', doc_hash())
    elif cmd == 'run':
        run(int(sys.argv[sys.argv.index('--dry') + 1]) if '--dry' in sys.argv else None, '--go' in sys.argv)
    else:
        print('commands: power | check | freeze | run --dry N | run --go')
