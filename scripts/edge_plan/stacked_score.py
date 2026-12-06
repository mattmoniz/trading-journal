"""Row 327: the stacked score (docs/STACKED_SCORE_PREREG_20261205.md). Do 28 weak signals, added into one forecast by a ridge regression and read at
09:35 / 10:00 / 10:30 / 12:00 / 14:00, pay after costs on NQ 2016-09-09..2025-05-16, and more than a yardstick holding the leans we already trade?
  Test 1: the score as its own trade (top third of forecast sizes, flat otherwise), walk-forward, dollars a session on one MNQ at ADR20 910.4.
  Test 2: the same signals read at each break trade's entry (row 325's trades), TAKEN (forecast at or above the training median) minus SKIPPED.
Session minutes count from 18:00 ET by bar START (18:00 = 0, 09:30 = 930, 15:59 = 1319). A decision at minute t uses bars 0..t-1 only.
Stages: selftest | power (spreads only, no forecast scored) | run (the one scoring) | extras (described: trees, late entry, shuffled labels)
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import busy_night_big_day as BN  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import overnight_busy_quiet as OBQ  # noqa: E402

sys.path.insert(0, os.path.join(V.ROOT, 'scripts', 'quant'))
import validate as VAL  # noqa: E402

Q, NAN = V.Q, float('nan')
FAMILY = CLAIM = 'stacked_score_20261205'; PREREG = 'docs/STACKED_SCORE_PREREG_20261205.md'; SCRIPT = 'scripts/edge_plan/stacked_score.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'stacked_score'); TRADES = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'older_years_checks', 'calib_trades_NQ.parquet')
ADR_NOW, HALF, LATE = 910.4, V.HALVES_AT['calib'], '2023-01-01'
NS, S930, S1030, SEND = 1320, 930, 990, 1319
DEC = (935, 960, 990, 1080, 1200); DEC_NAME = ('09:35', '10:00', '10:30', '12:00', '14:00')
LAMS = (10, 30, 100, 300, 1000, 3000, 10000); PEN_SEG, CLIP, TOP, NF, MIN_TRAIN, REF_N, REF_MIN = 3.0, 4.0, 2 / 3, 9, 200, 60, 30
SIGNED = ['night', 'cash', 'last30', 'prev_cash', 'prev5', 'es_rel', 'flow_cash', 'flow_night', 'flow30', 'eff_cash', 'p_on', 'p_pd', 'p_ib', 'out_on', 'out_pd', 'out_ib',
          'p_vwap', 'p_day', 'p_pdc', 'effXvol', 'nightXvol', 'cashXadr', 'outonXvol', 'last30Xrng']
STATE = ['v_night', 'v_cash', 'r_day', 'r_adr']
FEATS = SIGNED[:19] + STATE + SIGNED[19:]; KNOWN = ['eff_cash', 'cash', 'out_on', 'out_ib']; EXTRA = ['is_ib', 'dist', 'late']
assert len(FEATS) == 28


# ---------------------------------------------------------------- bars -> per-session tables (no outcome)
def dense(B, days):
    """Per session, by start minute since 18:00: O / H / L / C (a missing minute sits flat at the last close) and V / AV / BV (zero when missing)."""
    idx = days.get_indexer(pd.DatetimeIndex(B.trade_date)); s = (B.clock.to_numpy().astype(int) - 1081) % 1440; ok = (idx >= 0) & (s < NS); n = len(days)
    D = {k: np.full((n, NS), np.nan) for k in 'OHLC'}; D.update({k: np.zeros((n, NS)) for k in ('V', 'AV', 'BV')})
    for k, col in (('O', 'open'), ('H', 'high'), ('L', 'low'), ('C', 'close'), ('V', 'volume'), ('AV', 'askv'), ('BV', 'bidv')):
        D[k][idx[ok], s[ok]] = np.nan_to_num(B[col].to_numpy(float)[ok]) if k in ('V', 'AV', 'BV') else B[col].to_numpy(float)[ok]
    D['C'] = pd.DataFrame(D['C']).ffill(axis=1).to_numpy(); prev = np.c_[np.full(n, np.nan), D['C'][:, :-1]]
    for k in 'OHL':
        D[k] = np.where(np.isnan(D[k]), prev, D[k])
    return D


def finish(D):
    """Running sums and per-session constants. cX[:, t] = the sum over bars 0..t-1; hc / lc[:, j] = the cash high / low over bars 930..930+j."""
    O, H, L, C, n = D['O'], D['H'], D['L'], D['C'], len(D['C']); z = np.zeros((n, 1)); cs = lambda X: np.c_[z, np.cumsum(np.nan_to_num(X), axis=1)]   # noqa: E731
    am = np.abs(C - np.c_[np.full(n, np.nan), C[:, :-1]]); am[:, S930] = np.abs(C[:, S930] - O[:, S930])
    D.update(cV=cs(D['V']), cAV=cs(D['AV']), cBV=cs(D['BV']), cAbs=cs(am), cPV=cs((H + L + C) / 3 * D['V']))
    D['hc'] = np.maximum.accumulate(np.nan_to_num(H[:, S930:], nan=-np.inf), axis=1); D['lc'] = np.minimum.accumulate(np.nan_to_num(L[:, S930:], nan=np.inf), axis=1)
    nmax = lambda X: np.where(np.isfinite(X).any(1), np.nanmax(np.nan_to_num(X, nan=-np.inf), 1), np.nan)   # noqa: E731
    nmin = lambda X: np.where(np.isfinite(X).any(1), np.nanmin(np.nan_to_num(X, nan=np.inf), 1), np.nan)    # noqa: E731
    D['onH'], D['onL'], D['ibH'], D['ibL'] = nmax(H[:, :S930]), nmin(L[:, :S930]), nmax(H[:, S930:S1030]), nmin(L[:, S930:S1030])
    D['o18'] = pd.DataFrame(O[:, :S930]).bfill(axis=1).iloc[:, 0].to_numpy(); D['o930'] = O[:, S930]; c1559 = C[:, SEND]
    sh = lambda x, k=1: np.r_[np.full(k, np.nan), x[:-k]]                                                  # noqa: E731  the session k rows earlier
    D['pdH'], D['pdL'], D['pdC'], D['pdO'], D['pd5'] = sh(nmax(H[:, S930:])), sh(nmin(L[:, S930:])), sh(c1559), sh(D['o930']), sh(c1559, 6)
    D['adr_med'] = pd.Series(D['adr']).shift(1).rolling(250, min_periods=60).median().to_numpy()
    D['valid'] = ~D['thin'] & (D['cV'][:, NS] - D['cV'][:, S930] > 0)
    return D


def load(root):
    B = V.frame(root, 'calib'); T = BN.days_table(B); days = pd.DatetimeIndex(np.sort(B.trade_date.unique())); D = dense(B, days); D['days'] = days
    D['adr'] = Q.adr20(B).reindex(days).to_numpy(float); D['thin'] = B.groupby('trade_date', sort=True).thin.first().to_numpy(bool)
    j = days.get_indexer(pd.DatetimeIndex(T.trade_date)); D['rank'] = np.full(len(days), np.nan); D['rank'][j] = T['rank'].to_numpy(float)
    D['elig'] = np.zeros(len(days), bool); D['elig'][j] = True
    assert np.allclose(D['adr'][j], T.adr.to_numpy(float)), 'ADR20 differs from the session table'
    return finish(D)


def link(D, Do):
    """The other market's session move at the same date and minute (for es_rel); NaN when it has no such session."""
    j = Do['days'].get_indexer(D['days'])

    def rel(i, t):
        jj = j[i]; ok = jj >= 0; out = np.full(len(i), np.nan); out[ok] = (Do['C'][jj[ok], t[ok] - 1] - Do['o18'][jj[ok]]) / Do['adr'][jj[ok]]; return out
    D['rel'] = rel; return D


def prior_rank(D, stat, i, t):
    """stat at (session, minute) ranked among the same minute of the prior 60 valid sessions (ties half); NaN under 30."""
    valid = np.flatnonzero(D['valid']); out = np.full(len(i), np.nan)
    for n, (a, b) in enumerate(zip(i, t)):
        p = np.searchsorted(valid, a); j = valid[max(0, p - REF_N):p]
        if len(j) < REF_MIN:
            continue
        ref = stat(j, b); ref = ref[np.isfinite(ref)]; w = stat(np.array([a]), b)[0]
        if len(ref) >= REF_MIN and np.isfinite(w):
            out[n] = ((ref < w).sum() + 0.5 * (ref == w).sum()) / len(ref)
    return out


def feats(D, i, t):
    """The 28 signals for sessions i at decision minutes t (bars before t only). Prices in units of the session's ADR20."""
    i = np.asarray(i, int); t = np.broadcast_to(np.asarray(t, int), i.shape).copy(); assert (t > S930).all() and (t <= SEND).all()
    A = D['adr'][i]; px = D['C'][i, t - 1]; o930 = D['o930'][i]; cum = lambda k, a, b: D[k][i, b] - D[k][i, a]                       # noqa: E731
    r = lambda a, b: np.divide(a, b, out=np.full(len(i), np.nan), where=np.isfinite(b) & (b != 0))                                 # noqa: E731
    pos = lambda hi, lo: np.clip(r(px - (hi + lo) / 2, hi - lo), -2, 2)                                                            # noqa: E731
    out = lambda hi, lo: np.where(np.isfinite(hi + lo + px), np.where(px > hi, 1.0, np.where(px < lo, -1.0, 0.0)), np.nan)          # noqa: E731
    fl = lambda a, b: r(cum('cAV', a, b) - cum('cBV', a, b), cum('cAV', a, b) + cum('cBV', a, b))                                   # noqa: E731
    F = dict(night=(D['C'][i, S930 - 1] - D['o18'][i]) / A, cash=(px - o930) / A, last30=(px - D['C'][i, t - 31]) / A,
             prev_cash=(D['pdC'][i] - D['pdO'][i]) / A, prev5=(D['pdC'][i] - D['pd5'][i]) / A,
             es_rel=(px - D['o18'][i]) / A - D['rel'](i, t) if 'rel' in D else np.full(len(i), np.nan),
             flow_cash=fl(S930, t), flow_night=fl(0, S930), flow30=fl(t - 30, t), eff_cash=r(px - o930, cum('cAbs', S930, t)),
             p_on=pos(D['onH'][i], D['onL'][i]), p_pd=pos(D['pdH'][i], D['pdL'][i]), out_on=out(D['onH'][i], D['onL'][i]), out_pd=out(D['pdH'][i], D['pdL'][i]))
    ib = t >= S1030; F['p_ib'] = np.where(ib, pos(D['ibH'][i], D['ibL'][i]), 0.0); F['out_ib'] = np.where(ib, out(D['ibH'][i], D['ibL'][i]), 0.0)
    F['p_vwap'] = (px - r(cum('cPV', S930, t), cum('cV', S930, t))) / A
    dh, dl = D['hc'][i, t - 1 - S930], D['lc'][i, t - 1 - S930]; F['p_day'] = r(px - (dh + dl) / 2, np.where(np.isfinite(dh - dl), dh - dl, np.nan))
    F['p_pdc'] = (px - D['pdC'][i]) / A; F['v_night'] = D['rank'][i] - 0.5
    F['v_cash'] = prior_rank(D, lambda j, b: D['cV'][j, b] - D['cV'][j, S930], i, t) - 0.5
    F['r_day'] = prior_rank(D, lambda j, b: np.where(np.isfinite(D['hc'][j, b - 1 - S930] - D['lc'][j, b - 1 - S930]), D['hc'][j, b - 1 - S930] - D['lc'][j, b - 1 - S930], np.nan), i, t) - 0.5
    F['r_adr'] = A / D['adr_med'][i] - 1
    F['effXvol'] = F['eff_cash'] * F['v_cash']; F['nightXvol'] = F['night'] * F['v_night']; F['cashXadr'] = F['cash'] * F['r_adr']
    F['outonXvol'] = F['out_on'] * F['v_night']; F['last30Xrng'] = F['last30'] * F['r_day']
    return pd.DataFrame(F)[FEATS]


def t1_table(D, lag=0):
    """Eligible sessions: X[n, k, :] = the signals at decision k; R[n, k] = the move from that bar's open to the next decision's open (the last to the 15:59
    close), over ADR20. lag = minutes late on every entry and exit but the close."""
    e = np.flatnonzero(D['elig']); X = np.stack([feats(D, e, tk).to_numpy(float) for tk in DEC], 1); R = np.empty((len(e), len(DEC)))
    for k, tk in enumerate(DEC):
        R[:, k] = ((D['O'][e, DEC[k + 1] + lag] if k + 1 < len(DEC) else D['C'][e, SEND]) - D['O'][e, tk + lag]) / D['adr'][e]
    return e, X, R


# ---------------------------------------------------------------- the model
def ridge(M, y, lam):
    return np.linalg.solve(M.T @ M + lam * np.eye(M.shape[1]), M.T @ y)


def pick_lam(M, y, cut):
    """Fit on the first rows, squared error on the rest; the lowest error, ties to the larger penalty."""
    G = M[:cut].T @ M[:cut]; g = M[:cut].T @ y[:cut]; eye = np.eye(M.shape[1]); best, err = LAMS[0], np.inf
    for lam in LAMS:
        e = float(np.mean((y[cut:] - M[cut:] @ np.linalg.solve(G + lam * eye, g)) ** 2))
        if e <= err:
            best, err = lam, e
    return best


def fit_t1(X, R, tr, cols):
    """Shared weights plus a set per decision time penalized PEN_SEG times as hard (columns scaled by 1 / sqrt(PEN_SEG)); a mean per decision time."""
    K = R.shape[1]; Xs = X[tr][:, :, cols]; mu = np.nanmean(Xs, 0); sd = np.nanstd(Xs, 0); sd = np.where(sd > 0, sd, 1.0); sy = R[tr].std(0); my = (R[tr] / sy).mean(0)

    def design(Xa):
        Z = np.clip(np.nan_to_num((Xa[:, :, cols] - mu) / sd), -CLIP, CLIP); n, _, p = Z.shape; M = np.zeros((n, K, p * (K + 1))); M[:, :, :p] = Z
        for k in range(K):
            M[:, k, p * (k + 1):p * (k + 2)] = Z[:, k] / np.sqrt(PEN_SEG)
        return M.reshape(n * K, -1)
    M = design(X[tr]); y = (R[tr] / sy - my).reshape(-1); lam = pick_lam(M, y, int(0.7 * len(tr)) * K); beta = ridge(M, y, lam)
    fit = np.abs((M @ beta).reshape(len(tr), K) + my); p = len(cols)
    return dict(design=design, beta=beta, my=my, lam=lam, q=np.quantile(fit, TOP, axis=0), q10=np.quantile(fit, 0.9, axis=0),
                shared=beta[:p], total=np.stack([beta[:p] + beta[p * (k + 1):p * (k + 2)] / np.sqrt(PEN_SEG) for k in range(K)]))


def day_net(pos, R):
    """Daily net in ADR units: positions over the segments, flat before the first and after the last; 0.5 point for each unit of position change."""
    path = np.c_[np.zeros(len(pos)), pos, np.zeros(len(pos))]; return (pos * R).sum(1) - 0.5 * np.abs(np.diff(path, axis=1)).sum(1) / ADR_NOW


def walk_t1(X, R, cols, perm=None):
    """Walk-forward by session. perm moves whole days of labels (the shuffled-label rerun). Returns forecasts, the three position sets and fold facts."""
    n, K = R.shape; dn = np.arange(n); Ry = R if perm is None else R[perm]; F = np.full((n, K), np.nan); P = {k: np.zeros((n, K)) for k in ('top3', 'always', 'top10')}; folds = []
    for tr, te in VAL.purged_walk_forward(dn, dn, n_folds=NF, expanding=True, min_train=MIN_TRAIN):
        assert tr.max() < te.min(); m = fit_t1(X, Ry, tr, cols); f = (m['design'](X[te]) @ m['beta']).reshape(len(te), K) + m['my']; F[te] = f
        P['top3'][te] = np.sign(f) * (np.abs(f) >= m['q']); P['always'][te] = np.sign(f); P['top10'][te] = np.sign(f) * (np.abs(f) >= m['q10'])
        folds.append(dict(first=int(te.min()), last=int(te.max()), n_train=int(len(tr)), lam=m['lam'], shared=m['shared'], total=m['total']))
    oos = np.isfinite(F[:, 0]); return dict(F=F, P=P, oos=oos, folds=folds, net={k: day_net(P[k], Ry) for k in P}, Ry=Ry)


def t2_table(D, Tr):
    """Row 325's break trades: the signals at the entry bar (the break bar has closed), the signed ones turned to the trade's side, plus is_ib / dist / late."""
    Tr = Tr[np.isfinite(Tr.gross)].sort_values(['trade_date', 'ns']).reset_index(drop=True); i = D['days'].get_indexer(pd.DatetimeIndex(Tr.trade_date)); assert (i >= 0).all()
    t = (Tr.m.to_numpy(int) - 1080) % 1440 + 1; side = Tr.side.to_numpy(float); Xf = feats(D, i, t); Xf[SIGNED] = Xf[SIGNED].to_numpy(float) * side[:, None]
    Xf['is_ib'] = (Tr.cell == 'IB_BO').to_numpy(float); Xf['dist'] = (Tr.dist / Tr.adr).to_numpy(float); Xf['late'] = (t - S930) / 390.0
    return Tr, Xf[FEATS + EXTRA].to_numpy(float), (Tr.gross / Tr.adr).to_numpy(float) - Q.COST / ADR_NOW


def walk_t2(X, y, dates, perm=None):
    """Plain ridge by walk-forward over sessions; TAKEN = forecast at or above the training median of fitted forecasts."""
    dn = pd.DatetimeIndex(dates).asi8; yy = y if perm is None else y[perm]; F = np.full(len(y), np.nan); T = np.zeros(len(y), bool); folds = []
    for tr, te in VAL.purged_walk_forward(dn, dn, n_folds=NF, expanding=True, min_train=MIN_TRAIN):
        assert dn[tr].max() < dn[te].min(); mu = np.nanmean(X[tr], 0); sd = np.nanstd(X[tr], 0); sd = np.where(sd > 0, sd, 1.0)
        z = lambda A: np.clip(np.nan_to_num((A - mu) / sd), -CLIP, CLIP)                                                            # noqa: E731
        M = z(X[tr]); my = yy[tr].mean(); lam = pick_lam(M, yy[tr] - my, int(0.7 * len(tr))); b = ridge(M, yy[tr] - my, lam)
        F[te] = z(X[te]) @ b + my; T[te] = F[te] >= np.median(M @ b + my); folds.append(dict(n_train=int(len(tr)), lam=lam, beta=b))
    return dict(F=F, T=T, oos=np.isfinite(F), folds=folds, y=yy)


# ---------------------------------------------------------------- statistics and verdicts
def usd(x):
    return float(2 * ADR_NOW * np.mean(x)) if len(x) else NAN


def stat_days(x, days):
    x = np.asarray(x, float); d = pd.to_datetime(pd.Series(np.asarray(days))); p, ci, mde = V.p_one(x, d.to_numpy()); sd = float(2 * ADR_NOW * x.std()); yr = d.dt.year.to_numpy()
    a, b, c = (d < HALF).to_numpy(), (d >= HALF).to_numpy(), (d >= LATE).to_numpy()
    return dict(n=int(len(x)), usd=usd(x), ci90=[2 * ADR_NOW * v for v in ci], p_one=float(p), found_80pct_usd=float(2 * ADR_NOW * mde), halves=[usd(x[a]), usd(x[b])], late=usd(x[c]),
                sd_usd=sd, usd_over_sd=usd(x) / sd if sd > 0 else NAN, by_year={int(v): round(usd(x[yr == v]), 2) for v in np.unique(yr)})


def diff_one(y, a, b, days):
    """TAKEN minus SKIPPED in dollars a trade; one-sided p from the two-sided block p of OBQ.diff_test."""
    if a.sum() < 5 or b.sum() < 5:
        return dict(diff_usd=NAN, p_one=1.0, n=[int(a.sum()), int(b.sum())])
    r = OBQ.diff_test(y, a, b, days); p = r['p_two'] / 2 if r['diff'] > 0 else 1 - r['p_two'] / 2
    return dict(diff_usd=2 * ADR_NOW * r['diff'], ci90=[2 * ADR_NOW * v for v in r['ci90']], p_one=float(p), n=r['n'], taken_usd=usd(y[a]), skipped_usd=usd(y[b]))


def holm_pass(p, other, alpha=0.05):
    return bool(p < alpha / 2 or (p < alpha and other < alpha / 2))


def verdict_t1(res, es_usd, p_other):
    s, inc = res['score'], res['increment']; base = holm_pass(s['p_one'], p_other) and s['usd'] > 0 and min(s['halves']) > 0 and es_usd > 0
    return ('SHOWN' if inc['usd'] > 0 and inc['p_one'] < 0.05 else 'NOTHING NEW') if base else 'NOT SHOWN'


def verdict_t2(res, p_other):
    return 'SHOWN' if holm_pass(res['all']['p_one'], p_other) and res['all']['diff_usd'] > 0 and min(res['halves']) > 0 and res['late'] > 0 else 'NOT SHOWN'


def spearman(a, b):
    ok = np.isfinite(a) & np.isfinite(b); return float(np.corrcoef(pd.Series(a[ok]).rank(), pd.Series(b[ok]).rank())[0, 1]) if ok.sum() > 30 else NAN


def t1_report(days, R, W, Wk):
    o = W['oos']; d = days[o]; full, yard = W['net']['top3'][o], Wk['net']['top3'][o]; P = W['P']['top3'][o]; K = R.shape[1]
    res = dict(score=stat_days(full, d), yardstick=stat_days(yard, d), increment=stat_days(full - yard, d), always=stat_days(W['net']['always'][o], d), top10=stat_days(W['net']['top10'][o], d),
               first_day=str(pd.Timestamp(d.min()).date()), last_day=str(pd.Timestamp(d.max()).date()), share_days_traded=float((np.abs(P).sum(1) > 0).mean()),
               segments_a_day=float(np.abs(P).sum(1).mean()), round_trips_a_day=float(np.abs(np.diff(np.c_[np.zeros(len(P)), P, np.zeros(len(P))], axis=1)).sum(1).mean() / 2),
               lams=[f['lam'] for f in W['folds']], n_train=[f['n_train'] for f in W['folds']])
    res['by_decision'] = {DEC_NAME[k]: dict(in_position=float((P[:, k] != 0).mean()), gross_usd_a_session=usd(P[:, k] * W['Ry'][o][:, k]),
                                           wins=float((P[:, k] * W['Ry'][o][:, k] > 0).sum() / max((P[:, k] != 0).sum(), 1)), rank_corr=spearman(W['F'][o][:, k], W['Ry'][o][:, k])) for k in range(K)}
    return res


def t2_report(Tr, y, W):
    o = W['oos']; d = pd.to_datetime(Tr.trade_date.to_numpy())[o]; yo, T = W['y'][o], W['T'][o]; a, b, c = (d < HALF), (d >= HALF), (d >= LATE)
    res = dict(all=diff_one(yo, T, ~T, d), halves=[diff_one(yo[m], T[m], ~T[m], d[m])['diff_usd'] for m in (a, b)], late=diff_one(yo[c], T[c], ~T[c], d[c])['diff_usd'],
               book_usd=usd(yo), rank_corr=spearman(W['F'][o], yo), lams=[f['lam'] for f in W['folds']], first_day=str(d.min().date()), last_day=str(d.max().date()))
    for nm, m in (('book', np.ones(len(yo), bool)), ('taken', T)):                                                                  # per session: every OOS session of the book counts
        s = pd.Series(np.where(m, yo, 0.0)).groupby(d.to_numpy()).sum().to_numpy() * 2 * ADR_NOW
        res[nm + '_daily'] = dict(usd=float(s.mean()), sd=float(s.std()), usd_over_sd=float(s.mean() / s.std()), usd_over_var_x1000=float(1000 * s.mean() / s.var()))
    return res


def look(name, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ + ES 1-min bars (explore history; no bar after 2025-05-16, none of 2010-2016)', kind='EXPLORE', tests=tests,
                                                label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def tables():
    N, E = load('NQ'), load('ES'); link(N, E); link(E, N); return N, E


def jd(o):
    return json.dumps(o, indent=1, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else float(v))


# ---------------------------------------------------------------- stages
def score_all(N, E, seed=None):
    """Both tests end to end. seed: labels moved by whole days first (the dry run and the shuffled-label reruns); None = the real scoring."""
    out, raw = {}, {}; allc = list(range(len(FEATS))); kn = [FEATS.index(c) for c in KNOWN]
    for nm, D in (('NQ', N), ('ES', E)):
        e, X, R = t1_table(D); perm = None if seed is None else np.random.default_rng(seed).permutation(len(R)); W, Wk = walk_t1(X, R, allc, perm), walk_t1(X, R, kn, perm)
        out[nm] = t1_report(D['days'][e], R, W, Wk); out[nm]['weights'] = dict(zip(FEATS, np.mean([f['shared'] for f in W['folds']], 0).round(4).tolist()))
        out[nm]['signal_rank_corr'] = {c: round(float(np.nanmean([spearman(X[:, k, j], W['Ry'][:, k]) for k in range(len(DEC))])), 4) for j, c in enumerate(FEATS)}
        raw[nm] = (e, X, R, W, Wk)
    Tr, X2, y2 = t2_table(N, pd.read_parquet(TRADES)); assert abs(usd(y2) - 25.03) < 0.02, usd(y2)                                 # row 325's saved 2016-2025 book figure
    perm = None if seed is None else np.random.default_rng(seed + 1).permutation(len(y2)); W2 = walk_t2(X2, y2, Tr.trade_date.to_numpy(), perm); out['T2'] = t2_report(Tr, y2, W2)
    out['T2']['weights'] = dict(zip(FEATS + EXTRA, np.mean([f['beta'] for f in W2['folds']], 0).round(5).tolist())); raw['T2'] = (Tr, X2, y2, W2)
    p1, p2 = out['NQ']['score']['p_one'], out['T2']['all']['p_one']
    out['verdict_t1'] = verdict_t1(out['NQ'], out['ES']['score']['usd'], p2); out['verdict_t2'] = verdict_t2(out['T2'], p1); return out, raw


def show(out):
    for nm in ('NQ', 'ES'):
        r = out[nm]; print(f"\n{nm} {r['first_day']}..{r['last_day']}  days traded {r['share_days_traded']:.2f}  segments a day {r['segments_a_day']:.2f}  round trips a day {r['round_trips_a_day']:.2f}  penalties {r['lams']}")
        for k in ('score', 'yardstick', 'increment', 'always', 'top10'):
            s = r[k]; print(f"  {k:10s} n {s['n']}  ${s['usd']:+.2f} a session [{s['ci90'][0]:+.2f}, {s['ci90'][1]:+.2f}]  p {s['p_one']:.4f}  halves {s['halves'][0]:+.2f} / {s['halves'][1]:+.2f}  2023-25 {s['late']:+.2f}  spread {s['sd_usd']:.0f}  $/spread {s['usd_over_sd']:+.4f}")
        print('  by year', r['score']['by_year']); print('  by decision', json.dumps(r['by_decision'], default=float))
        w = sorted(r['weights'].items(), key=lambda kv: -abs(kv[1])); print('  weights (shared, mean of folds)', w[:12]); print('  signal rank corr', sorted(r['signal_rank_corr'].items(), key=lambda kv: -abs(kv[1]))[:12])
    t = out['T2']; a = t['all']; print(f"\nT2 {t['first_day']}..{t['last_day']}  book ${t['book_usd']:+.2f}  TAKEN ${a.get('taken_usd', NAN):+.2f} (n {a['n'][0]})  SKIPPED ${a.get('skipped_usd', NAN):+.2f} (n {a['n'][1]})  diff ${a['diff_usd']:+.2f} {a.get('ci90')}  p {a['p_one']:.4f}"
                                      f"  halves {t['halves']}  2023-25 {t['late']}  rank corr {t['rank_corr']:+.4f}\n  per session: book {t['book_daily']}\n  per session: taken {t['taken_daily']}")
    print('  weights', sorted(t['weights'].items(), key=lambda kv: -abs(kv[1]))[:12]); print('\nVERDICT test 1:', out['verdict_t1'], '| test 2:', out['verdict_t2'], flush=True)


def power():
    from math import erf, sqrt
    lk = look('power', 0, 'Row 327 power: the spreads of the segment moves and of the saved break trades only; no forecast is scored', {'no_forecast_scored': True})
    D = load('NQ'); e, X, R = t1_table(D); n = len(e); n_oos = n - len(np.array_split(np.arange(n), NF)[0]); sd = 2 * ADR_NOW * float(np.sqrt(((1 - TOP) * R.std(0) ** 2).sum())); se = sd / np.sqrt(n_oos)
    Tr = pd.read_parquet(TRADES); Tr = Tr[np.isfinite(Tr.gross)]; y = (Tr.gross / Tr.adr).to_numpy(float) - Q.COST / ADR_NOW; n2 = int(len(y) * (NF - 1) / NF); sd2 = 2 * ADR_NOW * float(y.std()); se2 = 1.1 * sd2 * np.sqrt(4 / n2)
    pw = lambda s, effs: {str(v): round(float(0.5 * (1 + erf((v / s - 1.96) / sqrt(2)))), 3) for v in effs}                         # noqa: E731  one-sided 0.025 (the Holm bar)
    r = dict(look=lk, sessions=n, oos_sessions=n_oos, segment_sd_adr=R.std(0).round(4).tolist(), t1_daily_sd_usd=sd, t1_se_usd=float(se), t1_power=pw(se, (10, 20, 30, 40, 60)),
             t2_trades=int(len(y)), t2_oos_trades=n2, t2_trade_sd_usd=sd2, t2_se_diff_usd=float(se2), t2_power=pw(se2, (25, 50, 75, 100)))
    open(os.path.join(OUT, 'power.json'), 'w').write(jd(r)); print(jd(r))


def dry():
    """The real-data code path end to end with labels moved by whole days first (cv-111): no real forecast is scored against its own outcome."""
    N, E = tables(); out, _ = score_all(N, E, seed=327_000); print('dry ok: NQ shuffled-label score', round(out['NQ']['score']['usd'], 2), 'T2 shuffled diff', round(out['T2']['all']['diff_usd'], 2), out['verdict_t1'], out['verdict_t2'])


def run():
    res_p = os.path.join(OUT, 'result.json')
    if os.path.exists(res_p):
        sys.exit('already scored once: ' + res_p)
    lk = look('run', 2, 'Row 327: the stacked score. Test 1 the score as its own trade (walk-forward, top third of forecast sizes, dollars a session, one-sided); Test 2 TAKEN minus SKIPPED break trades. Holm 0.05',
              {'signals': len(FEATS), 'decisions': list(DEC_NAME), 'folds': NF})
    N, E = tables(); out, raw = score_all(N, E); out['look'] = lk
    for nm in ('NQ', 'ES'):
        e, X, R, W, Wk = raw[nm]; d = {'trade_date': N['days'][e] if nm == 'NQ' else E['days'][e], 'oos': W['oos'], 'net': W['net']['top3'], 'net_yard': Wk['net']['top3'], 'net_always': W['net']['always']}
        d.update({f'f{k}': W['F'][:, k] for k in range(len(DEC))}); d.update({f'p{k}': W['P']['top3'][:, k] for k in range(len(DEC))}); d.update({f'r{k}': R[:, k] for k in range(len(DEC))})
        pd.DataFrame(d).to_parquet(os.path.join(OUT, f'forecasts_{nm}.parquet'))
    Tr, X2, y2, W2 = raw['T2']; pd.DataFrame(dict(trade_date=Tr.trade_date, ns=Tr.ns, cell=Tr.cell, side=Tr.side, net=y2, f=W2['F'], taken=W2['T'], oos=W2['oos'])).to_parquet(os.path.join(OUT, 'picker_NQ.parquet'))
    open(res_p, 'w').write(jd(out)); show(out)


def extras():
    """Described only, after the run: one minute late, the recipe on labels shuffled by day (200 times, both tests), shallow boosted trees in place of the ridge."""
    import lightgbm as lgb
    assert os.path.exists(os.path.join(OUT, 'result.json')), 'run first'
    lk = look('extras', 0, 'Row 327 described extras: entry one minute late, shuffled labels x200, shallow boosted trees (no verdict)', {'described_only': True})
    N, E = tables(); e, X, R = t1_table(N); allc = list(range(len(FEATS))); days = N['days'][e]; W = walk_t1(X, R, allc); o = W['oos']; base = usd(W['net']['top3'][o]); out = dict(look=lk)
    _, X1, R1 = t1_table(N, lag=1); out['late_1min'] = stat_days(walk_t1(X1, R1, allc)['net']['top3'][o], days[o])
    rng = np.random.default_rng(327_100); null = np.array([usd(walk_t1(X, R, allc, rng.permutation(len(R)))['net']['top3'][o]) for _ in range(200)])
    out['shuffled_t1'] = dict(real=base, null_mean=float(null.mean()), null_sd=float(null.std()), share_at_or_above=float((null >= base).mean()))
    Tr, X2, y2 = t2_table(N, pd.read_parquet(TRADES)); dts = Tr.trade_date.to_numpy(); gap = lambda w: usd(w['y'][w['oos'] & w['T']]) - usd(w['y'][w['oos'] & ~w['T']])   # noqa: E731
    real2 = gap(walk_t2(X2, y2, dts)); null2 = np.array([gap(walk_t2(X2, y2, dts, rng.permutation(len(y2)))) for _ in range(200)])
    out['shuffled_t2'] = dict(real=real2, null_mean=float(null2.mean()), null_sd=float(null2.std()), share_at_or_above=float((null2 >= real2).mean()))
    n, K = R.shape; P = np.zeros((n, K)); dn = np.arange(n)
    for tr, te in VAL.purged_walk_forward(dn, dn, n_folds=NF, expanding=True, min_train=MIN_TRAIN):
        sy = R[tr].std(0); my = (R[tr] / sy).mean(0); mk = lambda ix: np.c_[X[ix].reshape(len(ix) * K, -1), np.tile(np.arange(K), len(ix))]                     # noqa: E731
        m = lgb.LGBMRegressor(n_estimators=200, max_depth=3, num_leaves=8, learning_rate=0.02, subsample=0.7, subsample_freq=1, colsample_bytree=0.7, min_child_samples=50, reg_lambda=10.0,
                              random_state=327, verbose=-1, n_jobs=2).fit(mk(tr), (R[tr] / sy - my).reshape(-1))
        q = np.quantile(np.abs(m.predict(mk(tr)).reshape(len(tr), K) + my), TOP, axis=0); f = m.predict(mk(te)).reshape(len(te), K) + my; P[te] = np.sign(f) * (np.abs(f) >= q)
    out['trees'] = stat_days(day_net(P, R)[o], days[o]); open(os.path.join(OUT, 'extras.json'), 'w').write(jd(out)); print(jd(out))


# ---------------------------------------------------------------- self-test (synthetic; no market data)
def synth(n=140, seed=0):
    rng = np.random.default_rng(seed); base = 1000 + np.cumsum(rng.normal(0, 5, n))[:, None]; C = base + np.cumsum(rng.normal(0, 1.0, (n, NS)), axis=1); O = np.c_[base[:, 0], C[:, :-1]]
    vol = rng.integers(1, 500, (n, NS)).astype(float); av = vol * rng.random((n, NS))
    return dict(O=O, H=np.maximum(O, C) + rng.random((n, NS)), L=np.minimum(O, C) - rng.random((n, NS)), C=C, V=vol, AV=av, BV=vol - av, adr=60.0 * (1 + 0.1 * rng.random(n)), thin=np.zeros(n, bool),
                rank=rng.random(n), elig=np.r_[np.zeros(70, bool), np.ones(n - 70, bool)], days=pd.bdate_range('2020-01-01', periods=n))


def selftest():
    ok = []; cp = lambda D: {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in D.items()}                              # noqa: E731
    chk = lambda name, cond: (ok.append(bool(cond)), print(('PASS ' if cond else 'FAIL ') + name))                                # noqa: E731
    base = synth(); D1 = finish(cp(base)); D1['rel'] = lambda i, t: np.zeros(len(i)); rng = np.random.default_rng(5); same, teeth, full = True, True, True
    for t in DEC + (931, 1250):
        j = np.array([100, 120]); f1 = feats(D1, j, t).to_numpy(float); full &= bool(np.isfinite(f1).all())
        b2 = cp(base)
        for k in ('O', 'H', 'L', 'C', 'V', 'AV', 'BV'):
            b2[k][j, t:] = b2[k][j, t:] * 1.5 + rng.random((2, NS - t)) * 50                                                      # every bar from t on is changed
        D2 = finish(b2); D2['rel'] = D1['rel']; same &= bool(np.allclose(f1, feats(D2, j, t).to_numpy(float), equal_nan=True))
        b3 = cp(base); b3['C'][j, t - 1] += 7.0; b3['V'][j, t - 1] += 900; D3 = finish(b3); D3['rel'] = D1['rel']; teeth &= not np.allclose(f1, feats(D3, j, t).to_numpy(float), equal_nan=True)
    chk('signals at t do not move when every bar from t on is changed', same); chk('signals at t do move when the bar before t is changed', teeth); chk('all 28 signals are finite on full synthetic sessions', full)
    e, X, R = t1_table(D1); chk('segment moves chain: their sum is the 09:35 open to the 15:59 close', np.allclose(R.sum(1), (D1['C'][e, SEND] - D1['O'][e, DEC[0]]) / D1['adr'][e]))
    chk('two round trips cost two points', np.isclose(day_net(np.array([[1., 1, 0, -1, -1]]), np.array([[.01, .02, .5, -.03, .01]]))[0], 0.01 + 0.02 + 0.03 - 0.01 - 2.0 / ADR_NOW))
    n, K, p = 1500, len(DEC), len(FEATS); Xs = rng.normal(0, 1, (n, K, p)); noise = rng.normal(0, 0.2, (n, K)); allc = list(range(p))
    Wp = walk_t1(Xs, 0.03 * Xs[:, :, 0] + noise, allc); Wn = walk_t1(Xs, noise, allc); o = Wp['oos']; d = pd.bdate_range('2015-01-01', periods=n).to_numpy()
    sp, sn = stat_days(Wp['net']['top3'][o], d[o]), stat_days(Wn['net']['top3'][o], d[o])
    chk('a planted signal is found out of sample (p under 0.01)', sp['p_one'] < 0.01 and sp['usd'] > 0); chk('pure noise is not (p over 0.05)', sn['p_one'] > 0.05)
    b0 = np.array_split(np.arange(n), NF)[2][0]; chk('no session is forecast before 200 sessions of training exist (two blocks here), every later one is', (~o[:b0]).all() and o[b0:].all() and b0 >= MIN_TRAIN)
    chk('about a third of segments are traded', 0.25 < float((Wn['P']['top3'][o] != 0).mean()) < 0.42)
    y3 = noise.copy(); y3[:, 2] += 0.05 * Xs[:, 2, 1]; m = fit_t1(Xs, y3, np.arange(1000), allc); chk('an effect at one decision time lands in that time\'s weights', np.argmax(np.abs(m['total'][:, 1])) == 2)
    wk = walk_t1(Xs, 0.03 * Xs[:, :, 0] + noise, [1, 2, 3, 4]); chk('a yardstick without the planted signal does not find it', stat_days(wk['net']['top3'][o], d[o])['p_one'] > 0.05)
    perm = rng.permutation(n); Ws = walk_t1(Xs, 0.03 * Xs[:, :, 0] + noise, allc, perm); chk('labels moved by whole days kill the planted signal', stat_days(Ws['net']['top3'][o], d[o])['p_one'] > 0.05)
    n2 = 3000; X2 = rng.normal(0, 1, (n2, p + 3)); dts = np.repeat(pd.bdate_range('2015-01-01', periods=n2 // 2).to_numpy(), 2); e2 = rng.normal(0, 0.2, n2)
    w2 = walk_t2(X2, 0.03 * X2[:, 3] + e2, dts); o2 = w2['oos']; r2 = diff_one(w2['y'][o2], w2['T'][o2], ~w2['T'][o2], pd.to_datetime(dts)[o2]); w0 = walk_t2(X2, e2, dts); r0 = diff_one(w0['y'][o2], w0['T'][o2], ~w0['T'][o2], pd.to_datetime(dts)[o2])
    chk('the picker finds a planted ranking (p under 0.01)', r2['p_one'] < 0.01 and r2['diff_usd'] > 0); chk('and nothing in noise (p over 0.05)', r0['p_one'] > 0.05)
    Tr = pd.DataFrame(dict(trade_date=D1['days'][[100, 100, 120]], ns=[1, 2, 3], cell=['ON_BO', 'IB_BO', 'IB_BO'], m=[575, 640, 700], side=[1.0, -1.0, 1.0], gross=[5.0, -3.0, 2.0], dist=[30.0, 20.0, 25.0], adr=[60.0, 60.0, 60.0]))
    _, Xa, ya = t2_table(D1, Tr); _, Xb, _ = t2_table(D1, Tr.assign(side=-Tr.side)); sg = [FEATS.index(c) for c in SIGNED]; st = [FEATS.index(c) for c in STATE]
    chk('turning the trade side flips the signed signals and leaves the state ones', np.allclose(Xa[:, sg], -Xb[:, sg], equal_nan=True) and np.allclose(Xa[:, st], Xb[:, st], equal_nan=True))
    f0 = feats(D1, [100], 936).to_numpy(float)[0]; chk('the picker reads the signals at the bar after the break bar (break 09:35 -> minute 936)', np.allclose(Xa[0, sg], f0[sg], equal_nan=True) and np.isclose(ya[0], 5.0 / 60 - Q.COST / ADR_NOW))
    chk('Holm: 0.02 with 0.2 passes, 0.03 with 0.2 fails, 0.03 with 0.01 passes', holm_pass(0.02, 0.2) and not holm_pass(0.03, 0.2) and holm_pass(0.03, 0.01))
    print(f'{sum(ok)} of {len(ok)} checks pass'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'power': power, 'dry': dry, 'run': run, 'extras': extras}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
