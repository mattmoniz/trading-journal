"""Statistical Edge Model: walk-forward training, out-of-sample firing and the gates of docs/STAT_MODEL_ENGINE_PREREG_20261130.md.
  --freeze            write scratch/stat_model/feature_list_frozen.json (no label read)
  --phase discovery   ONE explore look first; folds 2018-2022 (out of sample); picks tau per session; gates; writes reports/stat_model_discovery.json
  --phase seen        ONE look; needs the discovery report (frozen tau); folds 2022-12-14..FREEZE; SEEN confirmation; writes reports/stat_model_seen.json
Both phases write the out-of-sample trades (scratch/stat_model/trades_<phase>.parquet) for the results page.
Usage: scratch/.venv/bin/python scripts/stat_model/train.py --freeze | --phase discovery | --phase seen"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import fills  # noqa: E402

PREREG = 'docs/STAT_MODEL_ENGINE_PREREG_20261130.md'
FAMILY = 'stat_edge_model_20261130'
FREEZE = pd.Timestamp('2026-11-30')
DISC_END = pd.Timestamp('2022-12-13')
FEATURE_LIST = os.path.join(SM, 'feature_list_frozen.json')
EXCLUDE = {'eid', 'decision_ts', 'trade_date', 'session', 'adr20', 'vx_front', 'vx_second'}
TAUS = (0.0, 0.025, 0.05, 0.10, 0.15, 0.20)
MIN_TRADES_PER_YEAR = 50
SEED = 20261130
LGB_PARAMS = dict(objective='regression', num_leaves=31, learning_rate=0.03, n_estimators=400, min_child_samples=200, subsample=0.7,
                  subsample_freq=1, colsample_bytree=0.7, reg_lambda=1.0, random_state=SEED, verbose=-1, n_jobs=12)
POINT_USD = 2.0


def folds():
    """(name, phase, test_start, test_end) one-year windows starting Dec 14; 2016-10..2017-12-13 is training only."""
    out = []
    for y in range(2017, 2026):
        s, e = pd.Timestamp(f'{y}-12-14'), min(pd.Timestamp(f'{y + 1}-12-13'), FREEZE)
        out.append((f'{y + 1}', 'discovery' if e <= DISC_END else 'seen', s, e))
    return out


def load():
    ev = pd.read_parquet(os.path.join(SM, 'events_NQ.parquet'))
    ev['eid'] = np.arange(len(ev), dtype=np.int64)
    fb = pd.read_parquet(os.path.join(SM, 'features_bars_NQ.parquet'))
    if len(fb) != len(ev) or not (fb.decision_ts.values == ev.decision_ts.values).all():
        sys.exit('features_bars_NQ.parquet is not aligned with events_NQ.parquet: rebuild features')
    fb['eid'] = ev.eid.values
    ft = pd.read_parquet(os.path.join(SM, 'features_ticks_NQ.parquet'))
    F = fb.merge(ft, on='eid', how='left')
    F = F[F.trade_date <= FREEZE].reset_index(drop=True)
    return ev, F


def feature_columns(F):
    return [c for c in F.columns if c not in EXCLUDE] + ['w_adr', 'h_min']


def adr_today(ev):
    a = ev[ev.trade_date <= FREEZE].groupby('trade_date').adr20.first()
    return float(a.iloc[-20:].median())


def cost_pts(outcome, rth):
    slip = np.where(rth, fills.STRESS.slip(True), fills.STRESS.slip(False))
    return fills.COMMISSION_RT / POINT_USD + slip + np.where(outcome == 'TARGET_HIT', 0.0, slip)


def load_labels(ev, adr_t):
    L = pd.read_parquet(os.path.join(SM, 'labels_NQ.parquet'))
    L = L[L.outcome != 'UNFILLED'].merge(ev[['eid', 'adr20', 'session', 'trade_date', 'decision_ts']], on='eid', how='inner')
    L = L[L.trade_date <= FREEZE]
    rth = (L.session == 'RTH').to_numpy()
    c = cost_pts(L.outcome.to_numpy(), rth)
    width_evt = L.w_adr.astype(float) * L.adr20
    L['R'] = L.gross_pts.astype(float) / width_evt - c / (L.w_adr.astype(float) * adr_t)          # primary: today's cost
    L['R_hist'] = (L.gross_pts.astype(float) - c) / width_evt                                     # sensitivity: the cost of the day
    L['usd_today'] = L.R * L.w_adr.astype(float) * adr_t * POINT_USD                                # 1 MNQ at today's ADR
    L['usd_hist'] = (L.gross_pts.astype(float) - c) * POINT_USD                                     # 1 MNQ as it was
    dry = os.environ.get('STAT_DRY')
    if dry:                                     # synthetic outcomes: the real R is overwritten before anything reads it (no look)
        rng = np.random.default_rng(SEED)
        noise = rng.normal(0, 0.6, len(L))
        if dry == 'plant':                      # a planted edge: longs win and shorts lose when the 15-min aggressor delta is positive (RTH only)
            fb = pd.read_parquet(os.path.join(SM, 'features_bars_NQ.parquet'), columns=['delta_15'])
            sig = np.sign(fb.delta_15.to_numpy()[L.eid.to_numpy()])
            noise = noise + 0.15 * sig * L.side.to_numpy() * (L.session == 'RTH').to_numpy()
        L['R'] = noise
        L['R_hist'] = noise
        L['usd_today'] = noise * L.w_adr.astype(float) * adr_t * POINT_USD
        L['usd_hist'] = L.usd_today
    return L


def uniqueness(L):
    """AFML ch. 4 average uniqueness per label within its (session, side, w, h) group, from minute-grid concurrency of [entry, exit]."""
    w = np.ones(len(L))
    s_min = (L.t_entry_us.to_numpy() // 60_000_000).astype(np.int64)
    e_min = (L.t_exit_us.to_numpy() // 60_000_000).astype(np.int64)
    base = s_min.min()
    s0, e0 = s_min - base, np.maximum(e_min - base, s_min - base)
    n = int(e0.max()) + 2
    for _, idx in L.groupby(['session', 'side', 'w_adr', 'h_min']).indices.items():
        conc = np.zeros(n, np.int32)
        np.add.at(conc, s0[idx], 1)
        np.add.at(conc, e0[idx] + 1, -1)
        conc = np.cumsum(conc)
        inv = np.where(conc > 0, 1.0 / np.maximum(conc, 1), 0.0)
        cs = np.concatenate([[0.0], np.cumsum(inv)])
        w[idx] = (cs[e0[idx] + 1] - cs[s0[idx]]) / (e0[idx] - s0[idx] + 1)
    return w


def log_look(phase, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': 2,
               'label': f'Statistical Edge Model walk-forward, phase {phase} (out-of-sample net R, gates per session)',
               'script': 'scripts/stat_model/train.py', 'prereg': PREREG}
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ---------- fitting ----------
def design(L, F, cols):
    feat = [c for c in cols if c not in ('w_adr', 'h_min')]
    D = L.merge(F[['eid'] + feat], on='eid', how='left')
    D['w_adr'] = D.w_adr.astype('float32')
    D['h_min'] = D.h_min.astype('float32')
    return D


def linear_model():
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    return Pipeline([('imp', SimpleImputer(strategy='median', add_indicator=True, keep_empty_features=True)), ('sc', StandardScaler()), ('rd', Ridge(alpha=1.0))])


def run_folds(D, cols, wts, which):
    """Out-of-sample predictions for every fold of `which` phase. Returns (pred frame, importance rows)."""
    import lightgbm as lgb
    sessions = sorted(D.trade_date.unique())
    pt = np.full(len(D), np.nan); pl = np.full(len(D), np.nan); fold_of = np.empty(len(D), dtype=object)
    imp = []
    td = D.trade_date.to_numpy()
    for name, phase, s, e in folds():
        if phase != which:
            continue
        i_s = int(np.searchsorted(sessions, np.datetime64(s), side='left'))
        embargo_cut = sessions[max(0, i_s - 1)]                       # the last session before the test window is embargoed
        s_us = int(pd.Timestamp(s).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000   # test session opens 18:00 ET the day before
        tr = (td < np.datetime64(embargo_cut)) & (D.t_exit_us.to_numpy() < s_us)
        te = (td >= np.datetime64(s)) & (td <= np.datetime64(e))
        for sess in ('RTH', 'GLOBEX'):
            for side in (1, -1):
                m_tr = tr & (D.session.to_numpy() == sess) & (D.side.to_numpy() == side)
                m_te = te & (D.session.to_numpy() == sess) & (D.side.to_numpy() == side)
                if m_tr.sum() < 1000 or m_te.sum() == 0:
                    continue
                Xtr, ytr, wtr = D.loc[m_tr, cols], D.R.to_numpy()[m_tr], wts[m_tr]
                Xte = D.loc[m_te, cols]
                g = lgb.LGBMRegressor(**LGB_PARAMS).fit(Xtr, ytr, sample_weight=wtr)
                pt[m_te] = g.predict(Xte)
                lm = linear_model().fit(Xtr, ytr, rd__sample_weight=wtr)
                pl[m_te] = lm.predict(Xte)
                fold_of[m_te] = name
                k = min(3000, int(m_te.sum()))
                sub = Xte.sample(k, random_state=SEED) if k < m_te.sum() else Xte
                contrib = np.abs(g.predict(sub, pred_contrib=True)[:, :-1]).mean(axis=0)
                gain = g.booster_.feature_importance('gain')
                for c, gi, sh in zip(cols, gain, contrib):
                    imp.append((name, sess, side, c, float(gi), float(sh)))
                print(f'  fold {name} {sess} side {side:+d}: train {int(m_tr.sum())} rows, test {int(m_te.sum())}', flush=True)
    P = D[['eid', 'side', 'w_adr', 'h_min', 'session', 'trade_date', 'decision_ts', 't_entry_us', 't_exit_us', 'outcome', 'R', 'R_hist', 'usd_today', 'usd_hist']].copy()
    P['pred_tree'], P['pred_lin'], P['fold'] = pt, pl, fold_of
    P = P[P.pred_tree.notna()].reset_index(drop=True)
    I = pd.DataFrame(imp, columns=['fold', 'session', 'side', 'feature', 'gain', 'mean_abs_shap'])
    return P, I


# ---------- firing ----------
def best_per_event(P, col):
    i = P.groupby('eid')[col].idxmax()
    return P.loc[i.values].sort_values('decision_ts').reset_index(drop=True)


def simulate(B, tau, col):
    """One position at a time across both sessions: at each event, if flat and the best option clears its session's tau, take that label."""
    dec = B.decision_ts.astype('int64').to_numpy() // 1000 if B.decision_ts.dt.tz is None else B.decision_ts.dt.tz_convert('UTC').dt.as_unit('us').astype('int64').to_numpy()
    pred, sess, t_exit = B[col].to_numpy(), B.session.to_numpy(), B.t_exit_us.to_numpy()
    th = np.where(sess == 'RTH', tau['RTH'], tau['GLOBEX'])
    take = np.zeros(len(B), bool)
    busy = -1
    for i in range(len(B)):
        if dec[i] >= busy and pred[i] > th[i]:
            take[i] = True
            busy = t_exit[i]
    return B[take].reset_index(drop=True)


def pick_tau(B, col, years):
    best = None
    for tr in TAUS:
        for tg in TAUS:
            T = simulate(B, {'RTH': tr, 'GLOBEX': tg}, col)
            ok = all((T.session == s).sum() / years >= MIN_TRADES_PER_YEAR for s in ('RTH', 'GLOBEX'))
            key = (ok, float(T.R.sum()), tr + tg)
            if best is None or key > best[0]:
                best = (key, {'RTH': tr, 'GLOBEX': tg})
    return best[1]


TAU_FIRST = {'RTH': 0.05, 'GLOBEX': 0.05}       # the first out-of-sample year has no earlier year to choose from: the grid middle


def simulate_nested(B, col):
    """Amendment 1: out-of-sample firing with tau chosen per fold from the EARLIER folds only (no selection on the judged year)."""
    parts, used = [], {}
    names = [f for f in sorted(B.fold.dropna().unique())]
    for i, f in enumerate(names):
        prior = B[B.fold.isin(names[:i])]
        if i == 0 or len(prior) == 0:
            tau = dict(TAU_FIRST)
        else:
            yrs = prior.trade_date.nunique() / 252
            tau = pick_tau(prior, col, yrs)
        used[f] = tau
        parts.append(simulate(B[B.fold == f], tau, col))
    return pd.concat(parts, ignore_index=True), used


# ---------- statistics ----------
def daily(T, days):
    return T.groupby('trade_date').R.sum().reindex(days, fill_value=0.0).to_numpy()


def stationary_boot_p(x, mean_block=5, n=10000, seed=SEED):
    """One-sided p for mean(x) > 0: Politis-Romano stationary bootstrap of the centred series (null mean 0)."""
    rng = np.random.default_rng(seed)
    x = np.asarray(x, float)
    m = len(x)
    if m < 10:
        return float('nan')
    xc = x - x.mean()
    obs = x.mean()
    cnt = 0
    p_new = 1.0 / mean_block
    k = np.arange(m)
    for _ in range(n):
        jumps = rng.random(m) < p_new
        jumps[0] = True
        starts = rng.integers(m, size=m)
        seg = np.cumsum(jumps) - 1
        seg_pos = np.flatnonzero(jumps)                        # position where each block starts
        idx = (starts[seg_pos][seg] + (k - seg_pos[seg])) % m  # block start drawn at random, then consecutive days (wrapping)
        cnt += xc[idx].mean() >= obs
    return (cnt + 1) / (n + 1)


def day_block_paired_p(T, diff_col, n=5000, seed=SEED):
    d = T.groupby('trade_date')[diff_col].sum().to_numpy()
    if len(d) < 10:
        return float('nan')
    rng = np.random.default_rng(seed)
    dc = d - d.mean()
    boots = np.array([dc[rng.integers(len(d), size=len(d))].mean() for _ in range(n)])
    return float((np.sum(boots >= d.mean()) + 1) / (n + 1))


def add_baselines(T, P, draws=200, seed=SEED):
    """Same-direction random-time baseline (same session type, calendar month, side and shape) and the direction placebo (same event, opposite side)."""
    rng = np.random.default_rng(seed)
    P = P.assign(ym=P.trade_date.dt.to_period('M'))
    pool = {k: g.R.to_numpy() for k, g in P.groupby(['session', 'ym', 'side', 'w_adr', 'h_min'])}
    T = T.assign(ym=T.trade_date.dt.to_period('M'))
    T['R_random'] = [rng.choice(pool[(s, ym, sd, w, h)], size=draws).mean() for s, ym, sd, w, h in zip(T.session, T.ym, T.side, T.w_adr, T.h_min)]
    opp = P.set_index(['eid', 'side', 'w_adr', 'h_min']).R
    T['R_placebo'] = opp.reindex(list(zip(T.eid, -T.side, T.w_adr, T.h_min))).to_numpy()
    T['d_random'] = T.R - T.R_random
    T['d_placebo'] = T.R - T.R_placebo
    return T.drop(columns='ym')


def deflated_sharpe(x, n_trials):
    from scipy.stats import norm, skew, kurtosis
    x = np.asarray(x, float)
    sr = x.mean() / (x.std(ddof=1) + 1e-12)
    g3, g4 = skew(x), kurtosis(x, fisher=False)
    emc = 0.5772156649
    sr0 = np.sqrt(1.0 / len(x)) * ((1 - emc) * norm.ppf(1 - 1.0 / n_trials) + emc * norm.ppf(1 - 1.0 / (n_trials * np.e)))
    z = (sr - sr0) * np.sqrt(len(x) - 1) / np.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    return float(norm.cdf(z))


def pbo_cscv(M, blocks=16):
    """Probability of backtest overfitting (Bailey et al.): M = days x configs of daily net R."""
    from itertools import combinations
    n = M.shape[0] // blocks * blocks
    Bk = np.array_split(M[:n], blocks)
    logits = []
    for S in combinations(range(blocks), blocks // 2):
        IS = np.vstack([Bk[i] for i in S]); OS = np.vstack([Bk[i] for i in range(blocks) if i not in S])
        best = int(np.argmax(IS.mean(axis=0)))
        rank = (OS.mean(axis=0) < OS.mean(axis=0)[best]).mean()
        w = min(max(rank, 1e-6), 1 - 1e-6)
        logits.append(np.log(w / (1 - w)))
    return float(np.mean(np.array(logits) <= 0))


def summarise(T, days, label):
    out = {}
    for s in ('RTH', 'GLOBEX', 'ALL'):
        t = T if s == 'ALL' else T[T.session == s]
        if len(t) == 0:
            out[s] = {'trades': 0}
            continue
        d = daily(t, days)
        eq = np.cumsum(t.usd_today.to_numpy())
        yr = t.groupby(t.trade_date.dt.year).R.sum()
        out[s] = {'trades': int(len(t)), 'trades_per_year': round(len(t) / (len(days) / 252), 1), 'mean_R': round(float(t.R.mean()), 4),
                  'total_R': round(float(t.R.sum()), 2), 'win_rate': round(float((t.R > 0).mean()), 4),
                  'profit_factor': round(float(t.R[t.R > 0].sum() / max(1e-9, -t.R[t.R < 0].sum())), 3),
                  't_daily': round(float(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)) + 1e-12)), 2),
                  'usd_today_total': round(float(t.usd_today.sum()), 0), 'usd_hist_total': round(float(t.usd_hist.sum()), 0),
                  'mean_R_hist_cost': round(float(t.R_hist.mean()), 4),
                  'max_dd_usd_today': round(float((np.maximum.accumulate(eq) - eq).max()), 0),
                  'worst_day_usd_today': round(float(t.groupby('trade_date').usd_today.sum().min()), 0),
                  'by_year_R': {int(k): round(float(v), 2) for k, v in yr.items()},
                  'max_year_share': round(float(yr.max() / t.R.sum()), 3) if t.R.sum() > 0 else None,
                  'by_side_R': {int(k): round(float(v), 2) for k, v in t.groupby('side').R.sum().items()},
                  'by_shape_trades': {f'{w}/{h}': int(v) for (w, h), v in t.groupby(['w_adr', 'h_min']).size().items()},
                  'mean_R_random_baseline': round(float(t.R_random.mean()), 4), 'mean_R_placebo': round(float(t.R_placebo.mean()), 4)}
    return out


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--freeze', action='store_true')
    ap.add_argument('--phase', choices=['discovery', 'seen'])
    a = ap.parse_args()
    ev, F = load()
    cols = feature_columns(F)
    if a.freeze:
        json.dump({'prereg': PREREG, 'columns': cols}, open(FEATURE_LIST, 'w'), indent=1)
        print(len(cols), 'feature columns frozen ->', FEATURE_LIST)
        return
    frozen = json.load(open(FEATURE_LIST))['columns']
    if frozen != cols:
        sys.exit(f'feature columns differ from the frozen list: {sorted(set(cols) ^ set(frozen))}')
    if a.phase == 'seen' and not os.path.exists(os.path.join(ROOT, 'reports', 'stat_model_discovery.json')):
        sys.exit('run --phase discovery first (tau is frozen there)')
    fl = [f for f in folds() if f[1] == a.phase]
    window = f'{fl[0][2].date()}..{fl[-1][3].date()} NQ out-of-sample ({a.phase})'
    dry = os.environ.get('STAT_DRY')
    look = None if dry else log_look(a.phase, window)                  # before any label is read (hr-023); DRY reads none
    import time
    t0 = time.time()
    adr_t = adr_today(ev)
    L = load_labels(ev, adr_t)
    print(f'labels {len(L)} rows ({time.time() - t0:.0f} s)', flush=True)
    w = uniqueness(L)
    print(f'uniqueness done ({time.time() - t0:.0f} s)', flush=True)
    D = design(L, F, cols)
    del L
    print(f'design {D.shape} ({time.time() - t0:.0f} s)', flush=True)
    P, I = run_folds(D, cols, w, a.phase)
    days = sorted(P.trade_date.unique())
    years = len(days) / 252
    if a.phase == 'discovery':
        # Amendment 1 (DRY noise run, before any real read): tau is chosen NESTED, each out-of-sample year using only earlier years
        Tt, nested_t = simulate_nested(best_per_event(P, 'pred_tree'), 'pred_tree')
        TL, nested_l = simulate_nested(best_per_event(P, 'pred_lin'), 'pred_lin')
        tau_t = pick_tau(best_per_event(P, 'pred_tree'), 'pred_tree', years)       # from ALL discovery years: frozen for SEEN
        tau_l = pick_tau(best_per_event(P, 'pred_lin'), 'pred_lin', years)
    else:
        prev = json.load(open(os.path.join(ROOT, 'reports', 'stat_model_discovery.json')))
        tau_t, tau_l = prev['tau_tree'], prev['tau_linear']
        nested_t = nested_l = None
        Tt = simulate(best_per_event(P, 'pred_tree'), tau_t, 'pred_tree')
        TL = simulate(best_per_event(P, 'pred_lin'), tau_l, 'pred_lin')
    T = add_baselines(Tt, P)
    res = {'look_id': look, 'phase': a.phase, 'window': window, 'prereg': PREREG, 'adr_today': round(adr_t, 1), 'tau_tree': tau_t, 'tau_linear': tau_l, 'tau_nested_tree': nested_t, 'tau_nested_linear': nested_l,
           'summary': summarise(T, days, 'trees'), 'linear_total_R': {s: round(float(TL[TL.session == s].R.sum()), 2) for s in ('RTH', 'GLOBEX')}}
    gates = {}
    for s in ('RTH', 'GLOBEX'):
        t = T[T.session == s]
        d = daily(t, days)
        g = {'p_mean': stationary_boot_p(d, 5), 'p_mean_block3': stationary_boot_p(d, 3), 'p_mean_block10': stationary_boot_p(d, 10),
             'p_vs_random': day_block_paired_p(t, 'd_random') if len(t) else float('nan'),
             'p_vs_placebo': day_block_paired_p(t.dropna(subset=['d_placebo']), 'd_placebo') if len(t) else float('nan'),
             'mean_R': float(t.R.mean()) if len(t) else float('nan'),
             'max_year_share': res['summary'][s].get('max_year_share'),
             'trees_minus_linear_R': float(t.R.sum() - TL[TL.session == s].R.sum())}
        g['deflated_sharpe_prob'] = deflated_sharpe(d, n_trials=len(TAUS) ** 2 * 2) if len(t) else float('nan')
        gates[s] = g
    ps = sorted((gates[s]['p_mean'], s) for s in gates)
    for k, (p, s) in enumerate(ps, 1):
        gates[s]['bh_pass'] = bool(all(pp <= kk / len(ps) * 0.10 for kk, (pp, _) in enumerate(ps[:k], 1)))
    for s, g in gates.items():
        base = g['p_vs_random'] < 0.10 and g['p_vs_placebo'] < 0.10 and g['mean_R'] > 0
        if a.phase == 'discovery':
            g['PASS'] = bool(g['bh_pass'] and base and (g['max_year_share'] is not None and g['max_year_share'] <= 0.5) and g['trees_minus_linear_R'] > 0)
        else:
            g['SEEN_CONFIRMS'] = bool(base)
    res['gates'] = gates
    cfg = []
    for col, BB in (('pred_tree', best_per_event(P, 'pred_tree')), ('pred_lin', best_per_event(P, 'pred_lin'))):
        for tr in TAUS:
            for tg in TAUS:
                cfg.append(daily(simulate(BB, {'RTH': tr, 'GLOBEX': tg}, col), days))
    res['pbo'] = pbo_cscv(np.column_stack(cfg))
    imp = I.groupby('feature')[['gain', 'mean_abs_shap']].mean().sort_values('mean_abs_shap', ascending=False)
    res['top_features'] = [(f, round(float(r.mean_abs_shap), 5)) for f, r in imp.head(30).iterrows()]
    tag = f'{a.phase}_dry_{dry}' if dry else a.phase
    T.to_parquet(os.path.join(SM, f'trades_{tag}.parquet'), index=False)
    TL.to_parquet(os.path.join(SM, f'trades_{tag}_linear.parquet'), index=False)
    I.to_parquet(os.path.join(SM, f'importance_{tag}.parquet'), index=False)
    P.to_parquet(os.path.join(SM, f'preds_{tag}.parquet'), index=False)
    out = os.path.join(SM if dry else os.path.join(ROOT, 'reports'), f'stat_model_{tag}.json')
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ('look_id', 'tau_tree', 'gates', 'pbo')}, indent=1, default=float))


if __name__ == '__main__':
    main()
