"""T1 REASSESS PART 1 (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md section T1 + Amendment 1; register row 229): does a losing start carry
information about the rest of the session?
PRIMARY population: v2 ES and NQ (sessions = root x trade_date; ES and NQ resampled together by trade date). A BAD START = the session's first k
v2 trades (k = 2 primary) all lost (STRESS net R < 0). LATER = every later threshold CROSSING (|s| >= thr in the saved walk-forward preds) whose
decision time is at or after the k-th trade's exit, scored on both sides from labels_v2 (train_v2.load_labels: STRESS net R at the 250-session ADR).
Estimators are session-weighted; 5-day moving-block bootstraps over trade dates.
  primary (Holm key 'primary'): mean FLIPPED later R after a bad start minus mean FLIPPED later R without one (one-sided > 0)
  switch_beats_stop: mean FLIPPED later R after a bad start > 0 (with its 90% bound); halves 2020-2022 / 2023-2026 must agree
  reported: H1 (later R, bad minus no bad), R minus hour-matched random (S1), trailing 5-session model R as a covariate (S2), k = 1 / 3.
REPLICATION: v1 OOS trades (later TRADES), fold '2018' excluded by fold, 16:00-17:00 ET trades dropped, R and usd_today; and again without trades
whose booked outcome shows the old fill-beyond-barrier defect (TARGET_HIT at a loss / STOP_HIT at a gain; S3).
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t1_reassess.py [--dry]   (--dry: structure only, reads no outcome)"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402
import train_v2 as V  # noqa: E402

K_PRIMARY = 2
CUT = '2023-01-01'
SELFTEST = None          # --selftest: every outcome is permuted (labels in 5-day blocks via train_v2.shuffle_labels, trade R across trades); no look


def v2_root(root, k, L, F, label_cols=True):
    """Later crossings of one root with bad-start flags. Returns (crossings, sessions)."""
    tag = 'ES_skill' if root == 'ES' else 'NQ_describe'
    T = pd.read_parquet(os.path.join(C.SM, f'v2_trades_{tag}.parquet'))
    P = pd.read_parquet(os.path.join(C.SM, f'v2_preds_{tag}.parquet'))
    S = L[L.band == 'STRESS'].set_index(['eid', 'side'])
    T['t_exit_us'] = S.t_exit_us.reindex(list(zip(T.eid, T.side))).to_numpy()
    if SELFTEST is not None:
        T['R_STRESS'] = np.random.default_rng(SELFTEST).permutation(T.R_STRESS.to_numpy())
    T['td'] = pd.to_datetime(T.trade_date).dt.strftime('%Y-%m-%d')
    T = T.sort_values('decision_ts')
    T['pos'] = T.groupby('td').cumcount()
    g = T[T.pos < k].groupby('td')
    sess = pd.DataFrame({'n_first': g.size(), 'all_lost': g.R_STRESS.apply(lambda x: bool((x < 0).all())) if label_cols else False,
                         'kth_exit': g.t_exit_us.max()})
    sess = sess[sess.n_first == k]
    sess['bad'] = sess.all_lost
    P = P[P.s.abs() >= P.thr].copy()
    P['td'] = pd.to_datetime(P.trade_date).dt.strftime('%Y-%m-%d')
    P['dec_us'] = P.decision_ts.dt.tz_convert('UTC').dt.as_unit('us').astype('int64')
    P = P.merge(sess[['kth_exit', 'bad']], left_on='td', right_index=True, how='inner')
    P = P[P.dec_us >= P.kth_exit].copy()                                     # causal: only after the k-th trade has exited (S12)
    P['side'] = np.where(P.s >= 0, 1, -1)
    P['root'] = root
    P['unit'] = root + '|' + P.td
    return P, sess


def trailing_model_r(root):
    tag = 'ES_skill' if root == 'ES' else 'NQ_describe'
    T = pd.read_parquet(os.path.join(C.SM, f'v2_trades_{tag}.parquet'))
    if SELFTEST is not None:
        T['R_STRESS'] = np.random.default_rng(SELFTEST + 1).permutation(T.R_STRESS.to_numpy())
    d = T.groupby(pd.to_datetime(T.trade_date).dt.strftime('%Y-%m-%d')).R_STRESS.mean().sort_index()
    return d.rolling(5, min_periods=3).mean().shift(1)                   # prior 5 trading sessions with trades, causal


def score(P, L, F):
    """Both-side STRESS labels + hour-matched random baselines for the chosen and the flipped side (train_v2.add_baselines, hr-022)."""
    S0 = L[L.band == 'STRESS'].set_index(['eid', 'side']).R
    have = S0.reindex(list(zip(P.eid, P.side))).notna().to_numpy() & S0.reindex(list(zip(P.eid, -P.side))).notna().to_numpy()
    P = P[have].reset_index(drop=True)                                     # both sides labelled: each crossing's own label is in its pool
    X = P[['eid', 'side', 'trade_date', 'decision_ts']].copy()
    X = V.add_baselines(X, L, F)                                            # R_random_hour for the chosen side, R_flipped
    Y = V.add_baselines(X[['eid', 'trade_date', 'decision_ts']].assign(side=-X.side), L, F)
    S = L[L.band == 'STRESS'].set_index(['eid', 'side']).R
    P = P.copy()
    P['R'] = S.reindex(list(zip(P.eid, P.side))).to_numpy()
    P['R_flip'] = S.reindex(list(zip(P.eid, -P.side))).to_numpy()
    G = L[L.band == 'STRESS'].set_index(['eid', 'side']).R_gross
    P['R_flip_gross'] = G.reindex(list(zip(P.eid, -P.side))).to_numpy()
    P['R_rand'] = X.R_random_hour.to_numpy()
    P['R_flip_rand'] = Y.R_random_hour.to_numpy()
    return P.dropna(subset=['R', 'R_flip'])


def contrast(P, col):
    b, nb = P[P.bad], P[~P.bad]
    return C.diff_ci((b[col], b.td, b.unit), (nb[col], nb.td, nb.unit))


def covariate_coef(P, trail, n=C.N_BOOT, seed=C.SEED):
    """S2: session-level OLS of the session's mean flipped later R on [1, bad, trailing 5-session model R]; block bootstrap of the 'bad' coefficient."""
    s = P.groupby('unit').agg(y=('R_flip', 'mean'), bad=('bad', 'first'), td=('td', 'first'), root=('root', 'first'))
    s['trail'] = [trail[r].get(t, np.nan) for r, t in zip(s.root, s.td)]
    s = s.dropna()
    if len(s) < 30:
        return dict(n=len(s), coef=np.nan)
    X = np.column_stack([np.ones(len(s)), s.bad.astype(float), s.trail]); y = s.y.to_numpy()
    coef = float(np.linalg.lstsq(X, y, rcond=None)[0][1])
    days = np.array(sorted(s.td.unique())); di = {d: i for i, d in enumerate(days)}; k = s.td.map(di).to_numpy()
    rows_by_day = [np.flatnonzero(k == i) for i in range(len(days))]
    idx = C._block_index(len(days), n, C.BLOCK, np.random.default_rng(seed))
    boots = []
    for r in idx[:2000]:
        rows = np.concatenate([rows_by_day[i] for i in r])
        try:
            boots.append(np.linalg.lstsq(X[rows], y[rows], rcond=None)[0][1])
        except np.linalg.LinAlgError:
            pass
    boots = np.array(boots)
    return dict(n=int(len(s)), coef_bad=coef, **C._p_and_bounds(boots, coef))


def v1_replication(k=K_PRIMARY):
    T = pd.concat([pd.read_parquet(os.path.join(C.SM, f)) for f in ('trades_discovery.parquet', 'trades_seen.parquet')], ignore_index=True)
    T = T[T.fold.astype(str) != '2018'].copy()
    et = T.decision_ts.dt.tz_convert('America/New_York')
    T = T[~((et.dt.hour == 16))].copy()                                     # 16:00-17:00 ET: truncated labels (S3)
    T['td'] = pd.to_datetime(T.trade_date).dt.strftime('%Y-%m-%d')
    out = {}
    for name, X in (('all', T), ('no_fill_beyond_barrier', T[~(((T.outcome == 'TARGET_HIT') & (T.R < 0)) | ((T.outcome == 'STOP_HIT') & (T.R > 0)))])):
        X = X.sort_values('decision_ts').copy()
        X['unit'] = X.session + '|' + X.td
        X['pos'] = X.groupby('unit').cumcount()
        first = X[X.pos < k].groupby('unit').R.agg(['size', lambda x: bool((x < 0).all())])
        first.columns = ['n', 'lost']
        bad = set(first[(first.n == k) & first.lost].index); have = set(first[first.n == k].index)
        L = X[(X.pos >= k) & X.unit.isin(have)].copy(); L['bad'] = L.unit.isin(bad)
        out[name] = dict(sessions_k=len(have), sessions_bad=len(bad), later=len(L),
                         primary_like=contrast(L.rename(columns={'R_placebo': 'R_flip'}), 'R_flip'),
                         switch_beats_stop=C.mean_ci(L[L.bad].R_placebo, L[L.bad].td, L[L.bad].unit),
                         H1=contrast(L, 'R'), H1_usd=contrast(L, 'usd_today'),
                         halves_flip_bad=C.halves_cal(L[L.bad], 'R_placebo', '2022-12-14', 'td', units='unit'))
    return out


def main():
    global SELFTEST
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); ap.add_argument('--selftest', type=int, default=None); a = ap.parse_args()
    SELFTEST = a.selftest
    if SELFTEST is not None:
        _ll = V.load_labels
        def _shuf(root, ev, adr_c, pu):
            Ls = V.shuffle_labels(_ll(root, ev, adr_c, pu), data[root][1], 0.0, SELFTEST)
            Ls = Ls.drop(columns=[c for c in ('decision_ts', 'trade_date') if c in Ls.columns]).merge(ev[['eid', 'trade_date', 'decision_ts']], on='eid')
            return Ls[Ls.trade_date <= V.FREEZE].reset_index(drop=True)
        V.load_labels = _shuf
    data = {}
    for root in ('ES', 'NQ'):
        ev, F = V.load(root)
        data[root] = (ev, F)
        if a.dry:
            P = pd.read_parquet(os.path.join(C.SM, 'v2_preds_ES_skill.parquet' if root == 'ES' else 'v2_preds_NQ_describe.parquet'))
            T = pd.read_parquet(os.path.join(C.SM, 'v2_trades_ES_skill.parquet' if root == 'ES' else 'v2_trades_NQ_describe.parquet'))
            n_k = int((T.groupby('trade_date').size() >= K_PRIMARY).sum())
            print(root, 'sessions with >= k trades', n_k, '| crossings', int((P.s.abs() >= P.thr).sum()))
    if a.dry:
        return
    look = None if SELFTEST is not None else C.log_look('T1', 'reassess part 1 (Amendment 1): v2 ES+NQ later crossings after a losing start; v1 replication', '2019-12-14..2026-11-30', tests=1)
    res = dict(look=look, generated_at=pd.Timestamp.now(tz='America/New_York').isoformat(timespec='seconds'), k_primary=K_PRIMARY)
    trail = {r: trailing_model_r(r) for r in ('ES', 'NQ')}
    for k in (1, 2, 3):
        parts, sess_n = [], {}
        for root in ('ES', 'NQ'):
            ev, F = data[root]
            L = V.load_labels(root, ev, V.adr_cost(ev), V.POINT_USD[root])
            P, sess = v2_root(root, k, L, F)
            sess_n[root] = dict(sessions_k=len(sess), sessions_bad=int(sess.bad.sum()))
            parts.append(score(P, L, F))
        P = pd.concat(parts, ignore_index=True)
        b = P[P.bad]
        r = dict(sessions=sess_n, later_crossings=len(P), later_after_bad=len(b),
                 primary=contrast(P, 'R_flip'),
                 switch_beats_stop=C.mean_ci(b.R_flip, b.td, b.unit),
                 switch_beats_stop_20d=C.mean_ci(b.R_flip, b.td, b.unit, block=20),
                 primary_direction_part=contrast(P, 'R_flip_gross'), primary_cost_part=contrast(P.assign(x=P.R_flip - P.R_flip_gross), 'x'),
                 H1_later_R=contrast(P, 'R'),
                 S1_flip_minus_random=contrast(P.assign(x=P.R_flip - P.R_flip_rand), 'x'),
                 S1_R_minus_random=contrast(P.assign(x=P.R - P.R_rand), 'x'),
                 halves_flip_bad=C.halves_cal(b, 'R_flip', CUT, 'td', units='unit'),
                 halves_contrast={h: contrast(x, 'R_flip')['diff'] for h, x in (('first', P[P.td < CUT]), ('second', P[P.td >= CUT]))},
                 by_root={rt: contrast(P[P.root == rt], 'R_flip') for rt in ('ES', 'NQ')},
                 S2_bad_coef_with_trailing_R=covariate_coef(P, trail),
                 by_year_flip_after_bad=C.by_year(b, 'R_flip', 'td', units='unit', group_col='fold'),
                 slices_flip_after_bad=C.slice_table(b.assign(trade_date=b.td), 'R_flip') if k == K_PRIMARY else None,   # Addendum E                       # Addendum D (reported only)
                 by_year_contrast={int(y): contrast(P[pd.to_datetime(P.td).dt.year == y], 'R_flip')['diff'] for y in sorted(pd.to_datetime(P.td).dt.year.unique())})
        yc = r['by_year_contrast']; ys = np.array(sorted(yc)); vs = np.array([yc[y] for y in ys]); ok = np.isfinite(vs)
        r['by_year_contrast_slope_point'] = float(np.polyfit(ys[ok] - ys[ok].mean(), vs[ok], 1)[0]) if ok.sum() >= 3 else None   # point only (Addendum D)
        res[f'k{k}'] = r
        if k == K_PRIMARY:
            res['primary'] = r['primary']
    res['v1_replication'] = v1_replication() if SELFTEST is None else 'skipped in selftest'
    p = res['primary']
    res['verdict'] = dict(information_p=p['p'], switch_mean=res[f'k{K_PRIMARY}']['switch_beats_stop']['mean'],
                          halves=res[f'k{K_PRIMARY}']['halves_flip_bad'], note='PASS also needs Holm (family.py), switch mean > 0 and both halves > 0')
    os.makedirs(C.OUT, exist_ok=True)
    out = os.path.join(C.OUT, 't1_reassess.json' if SELFTEST is None else f't1_selftest_{SELFTEST}.json')
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print('wrote', out, 'look', look)


if __name__ == '__main__':
    main()
