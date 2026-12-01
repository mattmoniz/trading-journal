"""Statistical Edge Model v2 (docs/STAT_MODEL_V2_GLOBEX_WIDE_PREREG_20261130.md): Globex only, one wide shape, trees per side on GROSS R,
early stopping on the last 20% of training (purged), firing threshold = a firing-rate quantile of out-of-fold training predictions (S3),
burn-in folds (first test window after >= 3 years of training), skill gates vs hour-matched random timing and vs the flipped trade.
  --root ES --phase skill        THE ES skill test (ONE logged look)
  --root NQ --phase describe     NQ description of the same years (NQ is spent: logged as a look, never a test)
  --root NQ --dry shuffle|plant  labels day-block shuffled (plus a planted edge): no look, synthetic outcomes
Usage: scratch/.venv/bin/python scripts/stat_model/train_v2.py --root ES --phase skill | --root NQ --dry plant [--freeze]"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import labels as LB  # noqa: E402  (one cost formula, S8)
from labels import fills  # noqa: E402
import train as T1  # noqa: E402  (uniqueness weights, stationary bootstrap, deflated Sharpe: v1 helpers, hr-022)

SM = LB.SM
PREREG = 'docs/STAT_MODEL_V2_GLOBEX_WIDE_PREREG_20261130.md'
FAMILY = 'stat_edge_model_v2_20261130'
FREEZE = pd.Timestamp('2026-11-30')
W = 0.40
FIRST_TEST = 2019                       # first test window 2019-12-14 .. 2020-12-13: >= 3 years of training (burn-in, Opus item 7)
TRADES_PER_YEAR = 150
SEED = 20261130
N_RANDOM = 200
LGB = dict(objective='regression', learning_rate=0.03, num_leaves=15, min_child_samples=300, subsample=0.7, subsample_freq=1,
           colsample_bytree=0.7, reg_lambda=5.0, n_estimators=800, random_state=SEED, verbose=-1, n_jobs=6)
EXCLUDE = {'eid', 'decision_ts', 'trade_date', 'session', 'adr20', 'vx_front', 'vx_second'}
BANDS = {'STRESS': fills.STRESS, 'REALISTIC': fills.REALISTIC}


def folds():
    out = []
    for y in range(FIRST_TEST, 2026):
        s, e = pd.Timestamp(f'{y}-12-14'), min(pd.Timestamp(f'{y + 1}-12-13'), FREEZE)
        out.append((str(y + 1), s, e))
    return out


def feature_list_path(root):
    return os.path.join(SM, f'feature_list_v2_{root}_frozen.json')


def load(root):
    ev = pd.read_parquet(os.path.join(SM, f'events_{root}.parquet'))
    ev['eid'] = np.arange(len(ev), dtype=np.int64)
    fb = pd.read_parquet(os.path.join(SM, f'features_bars_{root}_v2.parquet'))
    if len(fb) != len(ev) or not (fb.decision_ts.values == ev.decision_ts.values).all():
        sys.exit(f'features_bars_{root}_v2 is not aligned with events_{root}')
    fb['eid'] = ev.eid.values
    ft = pd.read_parquet(os.path.join(SM, f'features_ticks_{root}.parquet'))
    F = fb.merge(ft, on='eid', how='left')
    F = F[(F.session == 'GLOBEX') & (F.trade_date <= FREEZE)].reset_index(drop=True)
    return ev, F


def adr_cost(ev):
    a = ev[ev.trade_date <= FREEZE].groupby('trade_date').adr20.first()
    return float(a.iloc[-250:].median())                                 # M2: 250-session median, not the last 20


def load_labels(root, ev, adr_c):
    L = pd.read_parquet(os.path.join(SM, f'labels_v2_{root}.parquet'))
    L = L.merge(ev[['eid', 'adr20', 'trade_date', 'decision_ts']], on='eid', how='inner')
    L = L[L.trade_date <= FREEZE].reset_index(drop=True)
    width = W * L.adr20
    L['R_gross'] = L.gross_pts.astype(float) / width
    c = np.zeros(len(L))
    for b, band in BANDS.items():
        m = (L.band == b).to_numpy()
        c[m] = LB.cost_pts(L.outcome.to_numpy()[m], False, band)
    L['R'] = L.R_gross - c / (W * adr_c)                                   # net R at the 250-session ADR (primary)
    L['R_hist'] = (L.gross_pts.astype(float) - c) / width
    return L


def shuffle_labels(L, F, plant=0.0, seed=SEED):
    """DRY (S5): give each event the labels of an event in a randomly permuted 5-day block (pairs of sides kept together), then optionally plant
    `plant` R of gross on the side picked by the pre-chosen rule sign(delta_15) (long if buyers led the last 15 minutes)."""
    rng = np.random.default_rng(seed)
    ev_dates = F.set_index('eid').trade_date
    days = np.array(sorted(ev_dates.unique()))
    blk = {d: i // 5 for i, d in enumerate(days)}
    blocks = sorted(set(blk.values()))
    perm = dict(zip(blocks, rng.permutation(blocks)))
    eids = F.eid.to_numpy()
    b_of = np.array([blk[d] for d in F.trade_date])
    by_block = {b: eids[b_of == b] for b in blocks}
    src = np.empty(len(eids), np.int64)
    for b in blocks:
        tgt, pool = by_block[b], by_block[perm[b]]
        src[b_of == b] = pool[np.arange(len(tgt)) % len(pool)]
    m = dict(zip(eids, src))
    S = L.set_index(['eid', 'side', 'band'])
    rows = []
    for e in eids:
        try:
            part = S.loc[m[e]].reset_index()
        except KeyError:
            continue
        part['eid'] = e
        rows.append(part)
    X = pd.concat(rows, ignore_index=True)
    keep = L[['eid', 'side', 'band', 'adr20', 'trade_date', 'decision_ts', 't_entry_us', 't_exit_us']]
    X = X.drop(columns=['adr20', 'trade_date', 'decision_ts', 't_entry_us', 't_exit_us'], errors='ignore').merge(keep, on=['eid', 'side', 'band'], how='inner')
    if plant:
        d15 = F.set_index('eid').delta_15
        fav = np.sign(d15.reindex(X.eid).to_numpy())
        add = plant * (fav == X.side.to_numpy())
        X['R_gross'] = X.R_gross + add
        X['R'] = X.R + add
        X['R_hist'] = X.R_hist + add
    return X


def log_look(root, phase, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': 2 if phase == 'skill' else 0,
               'label': f'Stat model v2 {root} Globex wide-shape, phase {phase} ({"skill test" if phase == "skill" else "description, NQ spent"})',
               'script': 'scripts/stat_model/train_v2.py', 'prereg': PREREG}
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ---------- fitting ----------
def fit_side(X, y, w, t_dec, t_exit):
    """LightGBM with early stopping on the last 20% (by decision time) of the training rows; training rows whose label ends at or after the
    validation start are purged. Returns (model, best_iteration)."""
    import lightgbm as lgb
    cut = np.quantile(t_dec, 0.8)
    va = t_dec >= cut
    tr = (~va) & (t_exit < cut)
    m = lgb.LGBMRegressor(**LGB).fit(X[tr], y[tr], sample_weight=w[tr], eval_set=[(X[va], y[va])], eval_sample_weight=[w[va]],
                                     callbacks=[lgb.early_stopping(50, verbose=False)])
    return m, max(1, int(m.best_iteration_ or LGB['n_estimators']))


def oof_threshold(Xs, ys, ws, t_dec, t_exit, n_iter, q):
    """S3: the q-quantile of out-of-fold predictions of max(long, short) over the training window: 4 contiguous time blocks, each predicted by
    models trained on the other blocks with labels overlapping the block purged."""
    import lightgbm as lgb
    edges = np.quantile(t_dec, [0, 0.25, 0.5, 0.75, 1.0])
    best = np.full(len(t_dec), -np.inf)
    for k in range(4):
        lo, hi = edges[k], edges[k + 1]
        blk = (t_dec >= lo) & ((t_dec < hi) if k < 3 else (t_dec <= hi))
        tr = ~blk & ((t_exit < lo) | (t_dec > hi))
        for s in (1, -1):
            p = dict(LGB, n_estimators=n_iter[s])
            m = lgb.LGBMRegressor(**p).fit(Xs[s][tr], ys[s][tr], sample_weight=ws[s][tr])
            best[blk] = np.maximum(best[blk], m.predict(Xs[s][blk]))
    return float(np.quantile(best[np.isfinite(best)], q))


def run_folds(F, L, cols, wts):
    """Out-of-sample predictions (long and short) for every Globex test event, plus the fold threshold."""
    t_dec_all = F.decision_ts.dt.tz_convert('UTC').dt.as_unit('us').astype('int64').to_numpy()
    lab = {s: L[(L.band == 'STRESS') & (L.side == s)].set_index('eid') for s in (1, -1)}
    pred = {1: np.full(len(F), np.nan), -1: np.full(len(F), np.nan)}
    thr = np.full(len(F), np.nan)
    fold_of = np.empty(len(F), dtype=object)
    imp = []
    sessions = np.array(sorted(F.trade_date.unique()))
    for name, s0, e0 in folds():
        i_s = int(np.searchsorted(sessions, np.datetime64(s0), side='left'))
        if i_s == 0:
            continue
        emb = sessions[i_s - 1]
        s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
        te = ((F.trade_date >= s0) & (F.trade_date <= e0)).to_numpy()
        if not te.any():
            continue
        Xs, ys, ws, tds, txs, its, models = {}, {}, {}, {}, {}, {}, {}
        for s in (1, -1):
            ok = F.eid.isin(lab[s].index).to_numpy() & (F.trade_date < emb).to_numpy()
            ex = lab[s].reindex(F.eid).t_exit_us.to_numpy()
            ok &= ex < s_us
            Xs[s], ys[s] = F.loc[ok, cols].reset_index(drop=True), lab[s].reindex(F.eid[ok]).R_gross.to_numpy()
            ws[s], tds[s], txs[s] = wts[s].reindex(F.eid[ok]).to_numpy(), t_dec_all[ok], ex[ok]
            models[s], its[s] = fit_side(Xs[s], ys[s], ws[s], tds[s], txs[s])
            pred[s][te] = models[s].predict(F.loc[te, cols])
            for c, g in zip(cols, models[s].booster_.feature_importance('gain')):
                imp.append((name, s, c, float(g)))
        # threshold on the common training rows (events with both sides labelled)
        common = np.intersect1d(tds[1], tds[-1])
        sel = {s: np.isin(tds[s], common) for s in (1, -1)}
        n_years = len(np.unique(F.trade_date[(F.trade_date < emb).to_numpy()])) / 252
        q = 1 - TRADES_PER_YEAR / (len(common) / max(n_years, 1e-9))
        thr[te] = oof_threshold({s: Xs[s][sel[s]].reset_index(drop=True) for s in (1, -1)}, {s: ys[s][sel[s]] for s in (1, -1)},
                                {s: ws[s][sel[s]] for s in (1, -1)}, tds[1][sel[1]], np.maximum(txs[1][sel[1]], txs[-1][sel[-1]]), its, q)
        fold_of[te] = name
        print(f'  fold {name}: train {len(common)} events ({n_years:.1f} y), q {q:.4f}, iters L{its[1]} S{its[-1]}, test {int(te.sum())}', flush=True)
    P = F[['eid', 'trade_date', 'decision_ts']].copy()
    P['pred_long'], P['pred_short'], P['thr'], P['fold'] = pred[1], pred[-1], thr, fold_of
    return P[P.fold.notna()].reset_index(drop=True), pd.DataFrame(imp, columns=['fold', 'side', 'feature', 'gain'])


# ---------- firing, baselines, gates ----------
def fire(P, L):
    """At each event the side with the higher prediction is the candidate; it fires if >= the fold threshold; one position at a time (Globex only)."""
    S = L[L.band == 'STRESS'].set_index(['eid', 'side'])
    P = P.sort_values('decision_ts').reset_index(drop=True)
    side = np.where(P.pred_long >= P.pred_short, 1, -1)
    best = np.maximum(P.pred_long, P.pred_short).to_numpy()
    dec = P.decision_ts.dt.tz_convert('UTC').dt.as_unit('us').astype('int64').to_numpy()
    rows, busy = [], -1
    for i in range(len(P)):
        if dec[i] < busy or not best[i] >= P.thr.iat[i]:
            continue
        k = (int(P.eid.iat[i]), int(side[i]))
        if k not in S.index:
            continue
        busy = int(S.loc[k].t_exit_us)
        rows.append((P.eid.iat[i], side[i], best[i], P.fold.iat[i]))
    T = pd.DataFrame(rows, columns=['eid', 'side', 'pred', 'fold'])
    for b in BANDS:
        x = L[L.band == b].set_index(['eid', 'side'])
        T[f'R_{b}'] = x.R.reindex(list(zip(T.eid, T.side))).to_numpy()
        T[f'Rh_{b}'] = x.R_hist.reindex(list(zip(T.eid, T.side))).to_numpy()
    meta = L.drop_duplicates('eid').set_index('eid')
    T['trade_date'] = meta.trade_date.reindex(T.eid).to_numpy()
    T['decision_ts'] = meta.decision_ts.reindex(T.eid).to_numpy()
    return T


def add_baselines(T, L, F, seed=SEED):
    """Hour-matched random timing (same month, ET hour, side; Globex), same-day random (report only), and the flipped trade, all STRESS net R."""
    rng = np.random.default_rng(seed)
    S = L[L.band == 'STRESS'].copy()
    et = S.decision_ts.dt.tz_convert('America/New_York')
    S['ym'], S['hr'] = et.dt.to_period('M'), et.dt.hour
    pool_h = {k: g.R.to_numpy() for k, g in S.groupby(['ym', 'hr', 'side'])}
    pool_d = {k: g.R.to_numpy() for k, g in S.groupby(['trade_date', 'side'])}
    tet = pd.to_datetime(T.decision_ts).dt.tz_convert('America/New_York') if pd.to_datetime(T.decision_ts).dt.tz is not None else pd.to_datetime(T.decision_ts).dt.tz_localize('UTC').dt.tz_convert('America/New_York')
    T['R_random_hour'] = [rng.choice(pool_h[(ym, hr, sd)], N_RANDOM).mean() for ym, hr, sd in zip(tet.dt.to_period('M'), tet.dt.hour, T.side)]
    T['R_random_day'] = [rng.choice(pool_d[(d, sd)], N_RANDOM).mean() for d, sd in zip(T.trade_date, T.side)]
    flip = S.set_index(['eid', 'side']).R
    T['R_flipped'] = flip.reindex(list(zip(T.eid, -T.side))).to_numpy()
    return T


def block_p(T, col_a, col_b, n=10000, block=5, seed=SEED):
    """One-sided p for mean(a - b) > 0: day-block bootstrap (5-day blocks of the daily sums), centred under the null."""
    d = (T[col_a] - T[col_b]).groupby(T.trade_date).sum().sort_index().to_numpy()
    d = d[np.isfinite(d)]
    if len(d) < 20:
        return float('nan')
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(d) / block))
    dc = d - d.mean()
    starts = rng.integers(0, len(d) - block + 1, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)).reshape(n, -1)[:, :len(d)]
    boots = dc[idx].mean(axis=1)
    return float((np.sum(boots >= d.mean()) + 1) / (n + 1))


def deciles(P, L):
    """All out-of-sample events: realised STRESS net R of the predicted-better side, by decile of that prediction (report)."""
    S = L[L.band == 'STRESS'].set_index(['eid', 'side']).R
    side = np.where(P.pred_long >= P.pred_short, 1, -1)
    r = S.reindex(list(zip(P.eid, side))).to_numpy()
    b = np.maximum(P.pred_long, P.pred_short).to_numpy()
    ok = np.isfinite(r)
    q = pd.qcut(b[ok], 10, labels=False, duplicates='drop')
    return {int(k): round(float(v), 4) for k, v in pd.Series(r[ok]).groupby(q).mean().items()}


def summary(T):
    out = {'trades': int(len(T)), 'trades_per_year': round(len(T) / max(1e-9, T.trade_date.nunique() / 252), 1) if len(T) else 0}
    for b in BANDS:
        x = T[f'R_{b}']
        out[b] = {'mean_R': round(float(x.mean()), 4), 'total_R': round(float(x.sum()), 2), 'mean_R_hist_cost': round(float(T[f'Rh_{b}'].mean()), 4),
                  'win_rate': round(float((x > 0).mean()), 4), 'p_mean': T1.stationary_boot_p(x.groupby(T.trade_date).sum().to_numpy(), 5)}
    out['by_year_R_STRESS'] = {int(k): round(float(v), 2) for k, v in T.R_STRESS.groupby(pd.to_datetime(T.trade_date).dt.year).sum().items()}
    out['by_side_R_STRESS'] = {int(k): round(float(v), 2) for k, v in T.R_STRESS.groupby(T.side).sum().items()}
    out['mean_R_random_hour'] = round(float(T.R_random_hour.mean()), 4)
    out['mean_R_random_day'] = round(float(T.R_random_day.mean()), 4)
    out['mean_R_flipped'] = round(float(T.R_flipped.mean()), 4)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True)
    ap.add_argument('--phase', choices=['skill', 'describe'])
    ap.add_argument('--dry', choices=['shuffle', 'plant'])
    ap.add_argument('--plant', type=float, default=0.03)
    ap.add_argument('--freeze', action='store_true')
    a = ap.parse_args()
    ev, F = load(a.root)
    cols = [c for c in F.columns if c not in EXCLUDE]
    if a.freeze:
        json.dump({'prereg': PREREG, 'root': a.root, 'columns': cols}, open(feature_list_path(a.root), 'w'), indent=1)
        print(len(cols), 'v2 feature columns frozen for', a.root)
        return
    frozen = json.load(open(feature_list_path(a.root)))['columns']
    if frozen != cols:
        sys.exit(f'v2 feature columns differ from the frozen list: {sorted(set(cols) ^ set(frozen))}')
    if not a.dry and a.phase is None:
        sys.exit('give --phase or --dry')
    if a.dry and a.root != 'NQ':
        sys.exit('DRY runs only on NQ (spent); ES labels stay unread until the skill look')
    fl = folds()
    window = f'{fl[0][1].date()}..{fl[-1][2].date()} {a.root} Globex out-of-sample'
    look = None if a.dry else log_look(a.root, a.phase, window)
    adr_c = adr_cost(ev)
    L = load_labels(a.root, ev, adr_c)
    if a.dry:
        L = shuffle_labels(L, F, plant=(a.plant if a.dry == 'plant' else 0.0))
    Lw = L[L.band == 'STRESS'].assign(session='GLOBEX', w_adr=W, h_min=120).reset_index(drop=True)
    uw = T1.uniqueness(Lw)
    wts = {s: pd.Series(uw[(Lw.side == s).to_numpy()], index=Lw.eid[Lw.side == s].to_numpy()) for s in (1, -1)}
    P, I = run_folds(F, L, cols, wts)
    T = add_baselines(fire(P, L), L, F)
    res = {'look_id': look, 'root': a.root, 'phase': a.phase, 'dry': a.dry, 'plant': a.plant if a.dry == 'plant' else 0.0, 'window': window,
           'prereg': PREREG, 'adr_cost': round(adr_c, 1), 'summary': summary(T),
           'p_vs_random_hour': block_p(T, 'R_STRESS', 'R_random_hour'), 'p_vs_flipped': block_p(T, 'R_STRESS', 'R_flipped'),
           'p_vs_random_day': block_p(T, 'R_STRESS', 'R_random_day'), 'deciles_STRESS': deciles(P, L),
           'top_features': I.groupby('feature').gain.mean().sort_values(ascending=False).head(15).round(1).to_dict()}
    res['PASS'] = bool(res['p_vs_random_hour'] < 0.05 and res['p_vs_flipped'] < 0.05)
    tag = f'{a.root}_{a.phase}' if not a.dry else f'{a.root}_dry_{a.dry}'
    T.to_parquet(os.path.join(SM, f'v2_trades_{tag}.parquet'), index=False)
    P.to_parquet(os.path.join(SM, f'v2_preds_{tag}.parquet'), index=False)
    out = os.path.join(ROOT, 'reports', f'stat_model_v2_{tag}.json') if not a.dry else os.path.join(SM, f'stat_model_v2_{tag}.json')
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ('look_id', 'PASS', 'p_vs_random_hour', 'p_vs_flipped', 'p_vs_random_day')}, default=float))
    print(json.dumps(res['summary'], default=float))


if __name__ == '__main__':
    main()
