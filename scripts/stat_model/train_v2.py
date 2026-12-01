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
FIRE_RATE = 0.15                        # MF1/MF2 (Opus v2 critique): fire on the top 15% of |s| over the trailing 60 sessions of the same model
TRAIL_SESSIONS = 60
POINT_USD = {'NQ': 2.0, 'ES': 5.0}      # 1 MNQ / 1 MES (ES net R is reported only; MES is not in server/config/instruments.js, hr-005)
SEED = 20261130
N_RANDOM = 200
LGB = dict(objective='regression', learning_rate=0.03, num_leaves=15, min_child_samples=300, subsample=0.7, subsample_freq=1,
           colsample_bytree=0.7, reg_lambda=5.0, n_estimators=400, random_state=SEED, verbose=-1, n_jobs=6)   # MF1: fixed 400, no early stopping
EXCLUDE = {'eid', 'decision_ts', 'trade_date', 'session', 'adr20', 'vx_front', 'vx_second'}
# VARIANTS (2026-12-01, docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md Amendment 1 M6 / M15): T3 (other bracket) and T8 (RTH) reuse this pipeline with
# ONE parameter set. With no tag everything below is exactly v2 (the forward shadow imports this module). Any change needs a tag, the outputs then
# carry the tag and no v2 file name can be written.
VARIANT = {'tag': None, 'h': 120, 'session': 'GLOBEX', 'labels_tag': None, 'family': FAMILY, 'prereg': PREREG}
NEXT_FAMILY, NEXT_PREREG = 'stat_model_next_20261201', 'docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md'
RTH_FIRST_MIN, RTH_LAST_MIN = 9 * 60 + 35, 14 * 60          # T8: no decision before 09:35:00 ET (cv-057), none after 14:00 ET (Amendment 1 S7)


def set_variant(tag, w=None, h=None, session=None, labels_tag=None):
    global W
    changed = (w is not None and w != W) or (h is not None and h != 120) or (session not in (None, 'GLOBEX')) or bool(labels_tag)
    if changed and not tag:
        sys.exit('a v2 variant needs --tag (never write v2 file names)')
    if tag:
        VARIANT.update(tag=tag, h=h or 120, session=session or 'GLOBEX', labels_tag=labels_tag, family=NEXT_FAMILY, prereg=NEXT_PREREG)
        W = w if w is not None else W
BANDS = {'STRESS': fills.STRESS, 'REALISTIC': fills.REALISTIC}


def folds():
    out = []
    for y in range(FIRST_TEST, 2026):
        s, e = pd.Timestamp(f'{y}-12-14'), min(pd.Timestamp(f'{y + 1}-12-13'), FREEZE)
        out.append((str(y + 1), s, e))
    return out


def feature_list_path(root):
    if VARIANT['session'] == 'RTH':
        return os.path.join(SM, f'feature_list_v2_{root}_RTH_frozen.json')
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
    em = F.decision_ts.dt.tz_convert('America/New_York')
    em = em.dt.hour * 60 + em.dt.minute
    if VARIANT['session'] == 'RTH':
        F = F[(F.session == 'RTH') & (F.trade_date <= FREEZE) & ((em >= RTH_FIRST_MIN) & (em < RTH_LAST_MIN)).to_numpy()].reset_index(drop=True)
        return ev, F
    F = F[(F.session == 'GLOBEX') & (F.trade_date <= FREEZE) & ~((em >= 960) & (em < 1020)).to_numpy()].reset_index(drop=True)   # no 16:00-17:00 (cv-058)
    return ev, F


def adr_cost(ev):
    a = ev[ev.trade_date <= FREEZE].groupby('trade_date').adr20.first()
    return float(a.iloc[-250:].median())                                 # M2: 250-session median, not the last 20


def load_labels(root, ev, adr_c, point_usd=2.0):
    lt = VARIANT['labels_tag']
    if VARIANT['tag'] and not lt and (W != 0.40 or VARIANT['h'] != 120 or VARIANT['session'] != 'GLOBEX'):
        sys.exit('a tagged variant with a non-v2 shape needs --labels-tag (would silently read the 0.40/120 Globex labels)')
    L = pd.read_parquet(os.path.join(SM, f'labels_v2_{root}' + (f'_{lt}' if lt else '') + '.parquet'))
    for c, want in (('w_adr', W), ('h_min', VARIANT['h']), ('session', VARIANT['session'])):
        if c in L.columns and not (L[c] == want).all():
            sys.exit(f'label file shape {c} != {want}: wrong label file for this variant')
    if lt and not {'w_adr', 'h_min', 'session'} <= set(L.columns):
        sys.exit('a tagged label file must carry w_adr / h_min / session columns')
    L = L.merge(ev[['eid', 'adr20', 'trade_date', 'decision_ts']], on='eid', how='inner')
    L = L[L.trade_date <= FREEZE].reset_index(drop=True)
    width = W * L.adr20
    L['R_gross'] = L.gross_pts.astype(float) / width
    c = np.zeros(len(L))
    for b, band in BANDS.items():
        m = (L.band == b).to_numpy()
        c[m] = LB.cost_pts(L.outcome.to_numpy()[m], VARIANT['session'] == 'RTH', band) - fills.COMMISSION_RT / 2.0 + fills.COMMISSION_RT / point_usd   # commission in this root's points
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
        add = plant * np.where(fav == X.side.to_numpy(), 1.0, -1.0) * (fav != 0)     # MF4: symmetric (+a favoured side, -a the other)
        X['R_gross'] = X.R_gross + add
        X['R'] = X.R + add
        X['R_hist'] = X.R_hist + add
    return X


def log_look(root, phase, window):
    vt = VARIANT['tag']
    payload = {'family': VARIANT['family'], 'dataWindow': window, 'kind': 'EXPLORE', 'tests': (1 if vt else 2) if phase == 'skill' else 0,
               'label': (f'Stat model v2 VARIANT {vt} (W {W}, H {VARIANT["h"]}, {VARIANT["session"]}) {root}, phase {phase}' if vt else
                         f'Stat model v2 {root} Globex wide-shape, phase {phase} ({"skill test" if phase == "skill" else "description, NQ spent"})'),
               'script': 'scripts/stat_model/train_v2.py', 'prereg': VARIANT['prereg'],
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()}   # MF5
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ---------- fitting ----------
def run_folds(F, L, cols, wts):
    """Out-of-sample s = (pred_long - pred_short) / 2 for every test event, plus the same fold model's scores on the last TRAIL_SESSIONS training
    sessions (warm-up for the rolling firing threshold, MF1). Purge on label end, one-session embargo, fixed 400 trees per side."""
    import lightgbm as lgb
    t_dec_all = F.decision_ts.dt.tz_convert('UTC').dt.as_unit('us').astype('int64').to_numpy()
    lab = {s_: L[(L.band == 'STRESS') & (L.side == s_)].set_index('eid') for s_ in (1, -1)}
    sessions = np.array(sorted(F.trade_date.unique()))
    parts, imp = [], []
    for name, s0, e0 in folds():
        i_s = int(np.searchsorted(sessions, np.datetime64(s0), side='left'))
        if i_s == 0:
            continue
        emb = sessions[i_s - 1]
        s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
        te = ((F.trade_date >= s0) & (F.trade_date <= e0)).to_numpy()
        warm = ((F.trade_date >= sessions[max(0, i_s - 1 - TRAIL_SESSIONS)]) & (F.trade_date < emb)).to_numpy()
        if not te.any():
            continue
        pr = {}
        for sd in (1, -1):
            ok = F.eid.isin(lab[sd].index).to_numpy() & (F.trade_date < emb).to_numpy()
            ex = lab[sd].reindex(F.eid).t_exit_us.to_numpy()
            ok &= ex < s_us
            m = lgb.LGBMRegressor(**LGB).fit(F.loc[ok, cols], lab[sd].reindex(F.eid[ok]).R_gross.to_numpy(), sample_weight=wts[sd].reindex(F.eid[ok]).to_numpy())
            pr[sd] = m.predict(F.loc[te | warm, cols])
            for c, g in zip(cols, m.booster_.feature_importance('gain')):
                imp.append((name, sd, c, float(g)))
        Q = F.loc[te | warm, ['eid', 'trade_date', 'decision_ts']].copy()
        Q['pred_long'], Q['pred_short'] = pr[1], pr[-1]
        Q['s'] = (Q.pred_long - Q.pred_short) / 2.0
        Q['fold'], Q['is_test'] = name, te[te | warm]
        Q['thr'] = rolling_threshold(Q, sessions)
        parts.append(Q[Q.is_test])
        print(f'  fold {name}: train {int(ok.sum())} events, test {int(te.sum())}, crossings {int((Q[Q.is_test].s.abs() >= Q[Q.is_test].thr).sum())}', flush=True)
    P = pd.concat(parts, ignore_index=True)
    return P, pd.DataFrame(imp, columns=['fold', 'side', 'feature', 'gain'])


def rolling_threshold(Q, sessions):
    """For each event: the (1 - FIRE_RATE) quantile of |s| over the trailing TRAIL_SESSIONS sessions plus the earlier events of its own session,
    all scored by the same fold model (warm-up = the last training sessions). Uses no label."""
    Q = Q.sort_values('decision_ts')
    a = Q.s.abs().to_numpy()
    sidx = np.searchsorted(np.asarray(sessions, dtype='datetime64[ns]'), Q.trade_date.to_numpy().astype('datetime64[ns]'))
    lo = np.searchsorted(sidx, sidx - TRAIL_SESSIONS, side='left')
    thr = np.array([np.quantile(a[lo[i]:i], 1 - FIRE_RATE) if i - lo[i] >= 200 else np.nan for i in range(len(a))])
    return pd.Series(thr, index=Q.index)                       # aligned by index on assignment


# ---------- firing, baselines, gates ----------
def fire(P, L):
    """At each event the side with the higher prediction is the candidate; it fires if >= the fold threshold; one position at a time (Globex only)."""
    S = L[L.band == 'STRESS'].set_index(['eid', 'side'])
    P = P.sort_values('decision_ts').reset_index(drop=True)
    side = np.where(P.s >= 0, 1, -1)
    best = P.s.abs().to_numpy()
    dec = P.decision_ts.dt.tz_convert('UTC').dt.as_unit('us').astype('int64').to_numpy()
    rows, busy = [], -1
    for i in range(len(P)):
        if dec[i] < busy or not best[i] >= P.thr.iat[i]:      # NaN threshold (too little history) never fires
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


def rank_ic(P, L, cells, n=10000, block=5, seed=SEED):
    """Gate A (MF3): rank IC of s vs STRESS GROSS long R over ALL out-of-sample events, ranks taken and demeaned within `cells`; one-sided p from a
    5-day block bootstrap of per-session contributions (the Opus v2 critique's calibrated statistic, scratchpad opus_v2/b6_rates_ic.py)."""
    y = L[(L.band == 'STRESS') & (L.side == 1)].set_index('eid').R_gross.reindex(P.eid).to_numpy()
    ok = np.isfinite(y) & np.isfinite(P.s.to_numpy())
    s_, y_, g_sess, g = P.s.to_numpy()[ok], y[ok], P.trade_date.to_numpy()[ok], np.asarray(cells)[ok]
    a = pd.Series(s_).groupby(g).rank(pct=True); b = pd.Series(y_).groupby(g).rank(pct=True)
    a = a - a.groupby(g).transform('mean'); b = b - b.groupby(g).transform('mean')
    xp = a * b
    den = np.sqrt((a * a).sum() * (b * b).sum())
    ic = float(xp.sum() / den)
    daily = (xp.groupby(g_sess).sum() / den * len(np.unique(g_sess))).sort_index().to_numpy()
    rng = np.random.default_rng(seed)
    m = len(daily); k = int(np.ceil(m / block)); dc = daily - daily.mean()
    st = rng.integers(0, m - block + 1, size=(n, k)); idx = (st[:, :, None] + np.arange(block)).reshape(n, -1)[:, :m]
    bm = dc[idx].mean(1)
    return ic, float((np.sum(bm >= daily.mean()) + 1) / (n + 1))


def cells_hour(P):
    """ET-hour-only cells (prereg Amendment 2 of v2: month x hour cells are look-ahead biased toward faders). Used by every tagged variant."""
    return P.decision_ts.dt.tz_convert('America/New_York').dt.hour.astype(str).to_numpy()


def cells_month_hour(P):
    et = P.decision_ts.dt.tz_convert('America/New_York')
    return (et.dt.strftime('%Y-%m') + '_' + et.dt.hour.astype(str)).to_numpy()


def deciles(P, L):
    """All out-of-sample events: realised STRESS net R of the preferred side (sign of s), by decile of |s| (report)."""
    S = L[L.band == 'STRESS'].set_index(['eid', 'side']).R
    side = np.where(P.s >= 0, 1, -1)
    r = S.reindex(list(zip(P.eid, side))).to_numpy()
    b = P.s.abs().to_numpy()
    ok = np.isfinite(r)
    q = pd.qcut(b[ok], 10, labels=False, duplicates='drop')
    return {int(k): round(float(v), 4) for k, v in pd.Series(r[ok]).groupby(q).mean().items()}


def summary(T, n_sessions):
    out = {'trades': int(len(T)), 'oos_sessions': int(n_sessions), 'trades_per_year': round(len(T) / max(1e-9, n_sessions / 252), 1)}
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
    ap.add_argument('--seed', type=int, default=SEED)
    ap.add_argument('--tag', default=None, help='variant tag (T3 / T8 of docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md); required for any change below')
    ap.add_argument('--w', type=float, default=None, help='bracket width in ADR20 (v2 0.40)')
    ap.add_argument('--h', type=int, default=None, help='time barrier minutes (v2 120)')
    ap.add_argument('--session', choices=['GLOBEX', 'RTH'], default=None)
    ap.add_argument('--labels-tag', default=None, help='labels_v2_<root>_<labels-tag>.parquet')
    a = ap.parse_args()
    set_variant(a.tag, a.w, a.h, a.session, a.labels_tag)
    ev, F = load(a.root)
    cols = [c for c in F.columns if c not in EXCLUDE]
    if a.freeze and VARIANT['tag'] and VARIANT['session'] == 'GLOBEX':
        sys.exit('a tagged Globex variant uses the frozen v2 list: never re-freeze it')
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
    tagged = VARIANT['tag'] is not None
    fl = folds()
    window = f'{fl[0][1].date()}..{fl[-1][2].date()} {a.root} {"RTH" if VARIANT["session"] == "RTH" else "Globex"} out-of-sample'
    look = None if a.dry else log_look(a.root, a.phase, window)
    adr_c = adr_cost(ev)
    L = load_labels(a.root, ev, adr_c, POINT_USD[a.root])
    if tagged:
        L = L[L.eid.isin(F.eid)].reset_index(drop=True)                 # baselines' random pools from the same eligible events (M15)
    if a.dry:
        L = shuffle_labels(L, F, plant=(a.plant if a.dry == 'plant' else 0.0), seed=a.seed)
    Lw = L[L.band == 'STRESS'].assign(session=VARIANT['session'], w_adr=W, h_min=VARIANT['h']).reset_index(drop=True)
    uw = T1.uniqueness(Lw)
    wts = {s: pd.Series(uw[(Lw.side == s).to_numpy()], index=Lw.eid[Lw.side == s].to_numpy()) for s in (1, -1)}
    P, I = run_folds(F, L, cols, wts)
    T = add_baselines(fire(P, L), L, F)
    res = {'look_id': look, 'root': a.root, 'phase': a.phase, 'dry': a.dry, 'plant': a.plant if a.dry == 'plant' else 0.0, 'window': window,
           'prereg': PREREG, 'adr_cost': round(adr_c, 1), 'summary': summary(T, P.trade_date.nunique()),
           'p_vs_random_hour': block_p(T, 'R_STRESS', 'R_random_hour'), 'p_vs_flipped': block_p(T, 'R_STRESS', 'R_flipped'),
           'p_vs_random_day': block_p(T, 'R_STRESS', 'R_random_day'), 'deciles_STRESS': deciles(P, L),
           'gain_vs_random_hour': float((T.R_STRESS - T.R_random_hour).mean()), 'gain_vs_flipped': float((T.R_STRESS - T.R_flipped).mean()),
           'crossings': int((P.s.abs() >= P.thr).sum()), 'trades_by_fold': T.fold.value_counts().sort_index().to_dict(),
           'top_features': I.groupby('feature').gain.mean().sort_values(ascending=False).head(15).round(1).to_dict()}
    res['ic_month_hour'], res['p_gateA'] = rank_ic(P, L, cells_month_hour(P))
    if tagged:                                                            # variants use the unbiased ET-hour cells for Gate A (M15)
        res['ic_hour'], res['p_gateA'] = rank_ic(P, L, cells_hour(P))
        res['variant'] = dict(VARIANT, w=W)
    res['ic_within_session'], res['p_ic_within_session'] = rank_ic(P, L, P.trade_date.astype(str).to_numpy())
    res['ic_pooled'], res['p_ic_pooled'] = rank_ic(P, L, np.zeros(len(P)))
    res['p_gateB'] = res['p_vs_random_hour']
    res['gateA'] = bool(res['p_gateA'] < 0.05)
    res['gateB'] = bool(res['p_gateB'] < 0.10)
    res['PASS'] = bool(res['gateA'] and res['gateB'])
    tag = f'{a.root}_{a.phase}' if not a.dry else f'{a.root}_dry_{a.dry}_{a.plant if a.dry == "plant" else 0}_s{a.seed}'
    if tagged:
        tag = f'{VARIANT["tag"]}_{tag}'
        d = os.path.join(SM, 'next_tests'); os.makedirs(d, exist_ok=True)
        tp, pp = os.path.join(d, f'v2var_trades_{tag}.parquet'), os.path.join(d, f'v2var_preds_{tag}.parquet')
        out = os.path.join(d, f'v2var_{tag}.json')
    else:
        tp, pp = os.path.join(SM, f'v2_trades_{tag}.parquet'), os.path.join(SM, f'v2_preds_{tag}.parquet')
        out = os.path.join(ROOT, 'reports', f'stat_model_v2_{tag}.json') if not a.dry else os.path.join(SM, f'stat_model_v2_{tag}.json')
    if tagged and any(os.path.basename(x).startswith(('v2_trades_', 'v2_preds_', 'stat_model_v2_')) for x in (tp, pp, out)):
        sys.exit('refusing to write a v2 file name from a variant run')
    T.to_parquet(tp, index=False)
    P.to_parquet(pp, index=False)
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ('look_id', 'PASS', 'ic_month_hour', 'p_gateA', 'p_gateB', 'gain_vs_random_hour', 'p_vs_flipped', 'crossings')}, default=float))
    print(json.dumps(res['summary'], default=float))


if __name__ == '__main__':
    main()
