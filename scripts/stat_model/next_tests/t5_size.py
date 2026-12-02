"""T5 C (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md, register row 233): forecast how big the next 120 minutes will be, not which way.
Target per v2 Globex event: log( (max high - min low of the 1-minute bars that START at or after the decision time and before decision + 120 min) / ADR20 ),
bars from stitched_1m_<root>.parquet (cv-118: the bar starting at decision_ts opens after the decision); a window that leaves the event's trade date or
contract, or has fewer than 60 bars, is dropped.
Baselines (Amendment 1, M8): REFERENCE = per-fold OLS on x1, x2 (reported only); STRONG (the one to beat) = per-fold OLS on x1, x2, log rv_15,
log rv_60, log range_sess_adr, log vix (prior close), a CPI / NFP / FOMC release within the next 120 minutes, and session-phase dummies, where
  x1 = log of the median, over the PRIOR 20 sessions (at least 10 present: half-day tolerant, cv-134), of the same target at the same session minute
       (minutes since 18:00 ET);
  x2 = log(range of the last 60 bars before the decision / ADR20) minus the log of ITS same-minute prior-20-session median.
Model: LightGBM regression (train_v2.LGB settings, 400 trees) on the frozen v2 feature list PLUS x1, x2 (nested), train_v2's walk-forward folds,
trained only on events whose target window ended before the fold start.
PRIMARY (ES, Holm key 'primary'): Diebold-Mariano on the daily mean loss difference (strong baseline SE minus model SE) with a Newey-West HAC
variance (lag 20 trading days), one-sided > 0. PASS also needs a relative MSE reduction >= 2 percent, a rank-IC gain >= 0.01, and both holding in
both calendar halves (2020-2022 / 2023-2026).
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t5_size.py --root ES|NQ [--dry]   (--dry: target coverage only, prints no outcome summary)"""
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

H_FWD, H_BACK, MIN_BARS, REF_SESS, REF_MIN = 120, 60, 60, 20, 10


def minute_grid(root, min_date=None, max_date=None, bars_df=None):
    """Dense per-bar forward-120 / back-60 ranges inside each (trade_date, contract), keyed by session minute (minutes since 18:00 ET)."""
    if bars_df is None:
        b = pd.read_parquet(os.path.join(C.SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'high', 'low', 'trade_date'])
    else:
        b = bars_df[['contract', 'high', 'low', 'trade_date']].copy()
    if min_date is not None:
        b = b[b.trade_date >= pd.Timestamp(min_date)]
    if max_date is not None:
        b = b[b.trade_date <= pd.Timestamp(max_date)]
    b = b.reset_index().rename(columns={'ts_utc': 'ts'})
    b['ts'] = b.ts.dt.as_unit('us')
    out = []
    for (td, ct), g in b.groupby(['trade_date', 'contract'], sort=True):
        g = g.sort_values('ts')
        idx = pd.date_range(g.ts.iloc[0], g.ts.iloc[-1], freq='1min')
        x = g.set_index('ts').reindex(idx)
        hi, lo = x.high.to_numpy(), x.low.to_numpy()
        n = len(x)
        fh = pd.Series(hi[::-1]).rolling(H_FWD, min_periods=1).max().to_numpy()[::-1]
        fl = pd.Series(lo[::-1]).rolling(H_FWD, min_periods=1).min().to_numpy()[::-1]
        fc = pd.Series(np.isfinite(hi[::-1]).astype(float)).rolling(H_FWD, min_periods=1).sum().to_numpy()[::-1]
        full = (np.arange(n) + H_FWD) <= n                              # the whole forward window lies inside this trade date + contract
        bh = pd.Series(hi).shift(1).rolling(H_BACK, min_periods=30).max().to_numpy()   # bars strictly before this minute
        bl = pd.Series(lo).shift(1).rolling(H_BACK, min_periods=30).min().to_numpy()
        et = idx.tz_convert('America/New_York')
        smin = ((et.hour * 60 + et.minute) - 18 * 60) % 1440
        out.append(pd.DataFrame({'ts': idx, 'trade_date': td, 'contract': ct, 'smin': smin,
                                 'fwd': np.where(full & (fc >= MIN_BARS), fh - fl, np.nan), 'back': bh - bl}))
    return pd.concat(out, ignore_index=True)


def ref_median(G, col):
    """Per (trade_date, smin): median of `col` at the same session minute over the prior REF_SESS sessions (>= REF_MIN present), causal."""
    pv = G.pivot_table(index='trade_date', columns='smin', values=col, aggfunc='first').sort_index()
    # Causal forward path (J166 audit): a session whose `col` is all NaN (the masked current session) is dropped by pivot_table; re-append
    # ONLY dates after the last kept one, so it still gets its reference. History is untouched: all-NaN sessions in the middle stay out of the
    # rolling window exactly as when t5a_preds_* were made (dropna=False shifted that window and broke parity, max |d pred| 0.15).
    # Only the grid's LAST date is re-appended (the masked session is always last); a dropped holiday just before it (Thanksgiving 11-26)
    # must stay out, as in history, or the last row's reference shifts (J166 audit, 11-27 replay x1 off by 0.09).
    last = pd.Timestamp(G.trade_date.max())
    if len(pv) and last not in pv.index and last > pv.index.max():
        pv = pv.reindex(pv.index.append(pd.DatetimeIndex([last]).as_unit(pv.index.unit)).rename('trade_date'))
    med = pv.rolling(REF_SESS, min_periods=REF_MIN).median().shift(1)
    return med.stack(future_stack=True).rename(f'{col}_ref').reset_index()


def _build_grid_features(root, ev, include_y=True, min_date=None, max_date=None, bars_df=None):
    G = minute_grid(root, min_date=min_date, max_date=max_date, bars_df=bars_df)
    if not include_y and max_date is not None:
        G.loc[G.trade_date >= pd.Timestamp(max_date), 'fwd'] = np.nan
    adr = ev.drop_duplicates('trade_date').set_index('trade_date').adr20
    G['adr'] = G.trade_date.map(adr)
    G['fwd_n'], G['back_n'] = G.fwd / G.adr, G.back / G.adr
    G = G.merge(ref_median(G, 'fwd_n'), on=['trade_date', 'smin'], how='left').merge(ref_median(G, 'back_n'), on=['trade_date', 'smin'], how='left')
    e = ev[['eid', 'decision_ts', 'trade_date', 'contract']].copy()
    e['ts'] = e.decision_ts.dt.as_unit('us')
    m = e.merge(G[['ts', 'trade_date', 'contract', 'fwd_n', 'back_n', 'fwd_n_ref', 'back_n_ref']], on=['ts', 'trade_date', 'contract'], how='left')
    with np.errstate(divide='ignore', invalid='ignore'):
        if include_y:
            m['y'] = np.log(m.fwd_n)
        m['x1'] = np.log(m.fwd_n_ref)
        m['x2'] = np.log(m.back_n) - np.log(m.back_n_ref)
    if include_y:
        m['t_end_us'] = (m.ts + pd.Timedelta(minutes=H_FWD)).astype('int64')
        return m[['eid', 'y', 'x1', 'x2', 't_end_us']]
    return m[['eid', 'x1', 'x2']]


def build_causal_x1_x2(root, ev, min_date=None, max_date=None, bars_df=None):
    """Causal x1, x2 from the minute grid without computing or returning the future-range target y."""
    return _build_grid_features(root, ev, include_y=False, min_date=min_date, max_date=max_date, bars_df=bars_df)


def build_targets(root, ev):
    return _build_grid_features(root, ev, include_y=True)


def dm(q):
    """Diebold-Mariano on the daily mean loss difference (gain = strong-baseline SE - model SE), Newey-West HAC lag 20, one-sided > 0."""
    from scipy.stats import norm
    d = q.groupby('trade_date').gain.mean().sort_index().to_numpy()
    n, mu = len(d), d.mean(); e = d - mu; L_ = 20
    v = e @ e / n + 2 * sum((1 - l / (L_ + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L_ + 1))
    z = mu / np.sqrt(v / n)
    return dict(days=n, mean_daily_gain=float(mu), z=float(z), p=float(1 - norm.cdf(z)))


def block(q):
    from scipy.stats import spearmanr
    rel_mse = float(1 - q.se_model.mean() / q.se_base.mean())
    ic_m, ic_b = spearmanr(q.y, q.pred_model).correlation, spearmanr(q.y, q.pred_base).correlation
    return dict(n=len(q), rel_mse_reduction=rel_mse, ic_model=float(ic_m), ic_base=float(ic_b), ic_gain=float(ic_m - ic_b),
                rel_mse_vs_ref=float(1 - q.se_model.mean() / q.se_ref.mean()), ic_ref=float(spearmanr(q.y, q.pred_ref).correlation))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True, choices=['ES', 'NQ']); ap.add_argument('--dry', action='store_true')
    ap.add_argument('--selftest', type=int, default=None, help='permute the target across events (no look, output t5_selftest_<root>.json)')
    ap.add_argument('--session', choices=['GLOBEX', 'RTH'], default='GLOBEX', help='RTH = T5R (Addendum F): train_v2 RTH variant events + frozen RTH list')
    a = ap.parse_args()
    if a.session == 'RTH':
        V.set_variant('t5r', session='RTH', labels_tag='rth')         # events / feature list only; T5 reads no v2 labels
    sfx = '_RTH' if a.session == 'RTH' else ''
    ev, F = V.load(a.root)
    cols = [c for c in F.columns if c not in V.EXCLUDE]
    if json.load(open(V.feature_list_path(a.root)))['columns'] != cols:
        sys.exit('v2 feature columns differ from the frozen list')
    fl = V.folds()
    window = f'{fl[0][1].date()}..{fl[-1][2].date()} {a.root} {a.session} out-of-sample'
    look = None
    if not a.dry and a.selftest is None:
        look = C.log_look('T5R' if sfx else 'T5', f'C: next-120-min range / ADR20 forecast vs a strong baseline, {a.root} {a.session}', window, tests=1 if a.root == 'ES' else 0)
    Y = build_targets(a.root, ev)
    D = F.merge(Y, on='eid', how='inner')
    ok = np.isfinite(D.y) & np.isfinite(D.x1) & np.isfinite(D.x2)
    print(a.root, 'events', len(F), 'with target + baseline inputs', int(ok.sum()))
    if a.dry:
        return
    D = D[ok].reset_index(drop=True)
    if a.selftest is not None:
        D['y'] = np.random.default_rng(a.selftest).permutation(D.y.to_numpy())
    import lightgbm as lgb
    lg = lambda x: np.log(np.maximum(np.asarray(x, float), 1e-6))
    rel = np.zeros(len(D), bool)
    for c in ('min_to_cpi', 'min_to_nfp', 'min_to_fomc'):
        rel |= ((D[c] >= 0) & (D[c] <= 120)).to_numpy()
    ph = pd.get_dummies(D.phase.astype(int), prefix='ph', drop_first=True).to_numpy(float)
    XREF = np.column_stack([np.ones(len(D)), D.x1, D.x2])
    XSTRONG = np.column_stack([XREF, lg(D.rv_15), lg(D.rv_60), lg(D.range_sess_adr), lg(D.vix), rel.astype(float), ph])
    sessions = np.array(sorted(F.trade_date.unique()))
    parts = []
    for name, s0, e0 in fl:
        i_s = int(np.searchsorted(sessions, np.datetime64(s0), side='left'))
        if i_s == 0:
            continue
        emb = sessions[i_s - 1]
        s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
        tr = ((D.trade_date < emb) & (D.t_end_us < s_us)).to_numpy()
        te = ((D.trade_date >= s0) & (D.trade_date <= e0)).to_numpy()
        if not te.any():
            continue
        mcols = cols + ['x1', 'x2']
        m = lgb.LGBMRegressor(**V.LGB).fit(D.loc[tr, mcols], D.y[tr])
        Q = D.loc[te, ['eid', 'trade_date', 'y']].copy()
        Q['pred_model'] = m.predict(D.loc[te, mcols])
        for nm, XB in (('pred_ref', XREF), ('pred_base', XSTRONG)):
            beta = np.linalg.lstsq(XB[tr], D.y[tr].to_numpy(), rcond=None)[0]
            Q[nm] = XB[te] @ beta
        Q['fold'] = name
        parts.append(Q)
        print(f'  fold {name}: train {int(tr.sum())}, test {int(te.sum())}', flush=True)
    Q = pd.concat(parts, ignore_index=True)
    Q['se_model'], Q['se_base'], Q['se_ref'] = (Q.y - Q.pred_model) ** 2, (Q.y - Q.pred_base) ** 2, (Q.y - Q.pred_ref) ** 2
    Q['gain'] = Q.se_base - Q.se_model
    d0 = pd.to_datetime(Q.trade_date)
    halves = {h: block(Q[m_]) for h, m_ in (('2020_2022', d0 < '2023-01-01'), ('2023_2026', d0 >= '2023-01-01'))}
    allb = block(Q)
    crit = dict(rel_mse_ge_2pct=all(h['rel_mse_reduction'] >= 0.02 for h in [allb] + list(halves.values())),
                ic_gain_ge_001=all(h['ic_gain'] >= 0.01 for h in [allb] + list(halves.values())))
    res = dict(look=look, root=a.root, window=window, events=len(Q), days=int(Q.trade_date.nunique()),
               primary=dm(Q), all=allb, halves=halves, criteria=crit,
               block20_gain=C.mean_ci(Q.groupby('trade_date').gain.mean(), Q.groupby('trade_date').gain.mean().index, block=20),
               by_fold={k: block(g) for k, g in Q.groupby('fold')})
    yrs = sorted(res['by_fold']); vals = [res['by_fold'][k]['rel_mse_reduction'] for k in yrs]
    res['decay'] = dict(slope_rel_mse_per_year=float(np.polyfit(np.arange(len(vals)) - (len(vals) - 1) / 2, vals, 1)[0]) if len(vals) >= 3 else None)
    os.makedirs(C.OUT, exist_ok=True)
    if a.selftest is None:
        Q.to_parquet(os.path.join(C.OUT, f't5_preds_{a.root}{sfx}.parquet'), index=False)
    p = os.path.join(C.OUT, f't5_size_{a.root}{sfx}.json' if a.selftest is None else f't5_selftest_{a.root}{sfx}.json')
    json.dump(res, open(p, 'w'), indent=1, default=float)
    print('wrote', p, 'look', look)


if __name__ == '__main__':
    main()
