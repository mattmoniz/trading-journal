"""T5 C (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md, register row 233): forecast how big the next 120 minutes will be, not which way.
Target per v2 Globex event: log( (max high - min low of the 1-minute bars that START at or after the decision time and before decision + 120 min) / ADR20 ),
bars from stitched_1m_<root>.parquet (cv-118: the bar starting at decision_ts opens after the decision); a window that leaves the event's trade date or
contract, or has fewer than 60 bars, is dropped.
Baseline (persistence + clock), per fold an OLS of the log target on:
  x1 = log of the median, over the PRIOR 20 sessions (at least 10 present: half-day tolerant, cv-134), of the same target at the same session minute
       (minutes since 18:00 ET);
  x2 = log(range of the last 60 bars before the decision / ADR20) minus the log of ITS same-minute prior-20-session median.
Model: LightGBM regression (train_v2.LGB settings, 400 trees) on the frozen v2 feature list, train_v2's walk-forward folds, trained only on events whose
target window ended before the fold start. Primary (ES): mean over days of (baseline squared error - model squared error), day-block one-sided > 0.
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


def minute_grid(root):
    """Dense per-bar forward-120 / back-60 ranges inside each (trade_date, contract), keyed by session minute (minutes since 18:00 ET)."""
    b = pd.read_parquet(os.path.join(C.SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'high', 'low', 'trade_date'])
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
    med = pv.rolling(REF_SESS, min_periods=REF_MIN).median().shift(1)
    return med.stack(future_stack=True).rename(f'{col}_ref').reset_index()


def build_targets(root, ev):
    G = minute_grid(root)
    adr = ev.drop_duplicates('trade_date').set_index('trade_date').adr20
    G['adr'] = G.trade_date.map(adr)
    G['fwd_n'], G['back_n'] = G.fwd / G.adr, G.back / G.adr
    G = G.merge(ref_median(G, 'fwd_n'), on=['trade_date', 'smin'], how='left').merge(ref_median(G, 'back_n'), on=['trade_date', 'smin'], how='left')
    e = ev[['eid', 'decision_ts', 'trade_date', 'contract']].copy()
    e['ts'] = e.decision_ts.dt.as_unit('us')
    m = e.merge(G[['ts', 'trade_date', 'contract', 'fwd_n', 'back_n', 'fwd_n_ref', 'back_n_ref']], on=['ts', 'trade_date', 'contract'], how='left')
    with np.errstate(divide='ignore', invalid='ignore'):
        m['y'] = np.log(m.fwd_n)
        m['x1'] = np.log(m.fwd_n_ref)
        m['x2'] = np.log(m.back_n) - np.log(m.back_n_ref)
    m['t_end_us'] = (m.ts + pd.Timedelta(minutes=H_FWD)).astype('int64')
    return m[['eid', 'y', 'x1', 'x2', 't_end_us']]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True, choices=['ES', 'NQ']); ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    ev, F = V.load(a.root)
    cols = [c for c in F.columns if c not in V.EXCLUDE]
    if json.load(open(V.feature_list_path(a.root)))['columns'] != cols:
        sys.exit('v2 feature columns differ from the frozen list')
    fl = V.folds()
    window = f'{fl[0][1].date()}..{fl[-1][2].date()} {a.root} Globex out-of-sample'
    if not a.dry:
        look = C.log_look('T5', f'C: next-120-min range / ADR20 forecast vs persistence + clock, {a.root}', window, tests=1 if a.root == 'ES' else 0)
    Y = build_targets(a.root, ev)
    D = F.merge(Y, on='eid', how='inner')
    ok = np.isfinite(D.y) & np.isfinite(D.x1) & np.isfinite(D.x2)
    print(a.root, 'events', len(F), 'with target + baseline inputs', int(ok.sum()))
    if a.dry:
        return
    D = D[ok].reset_index(drop=True)
    import lightgbm as lgb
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
        m = lgb.LGBMRegressor(**V.LGB).fit(D.loc[tr, cols], D.y[tr])
        Xb = np.column_stack([np.ones(tr.sum()), D.x1[tr], D.x2[tr]])
        beta = np.linalg.lstsq(Xb, D.y[tr].to_numpy(), rcond=None)[0]
        Q = D.loc[te, ['eid', 'trade_date', 'y']].copy()
        Q['pred_model'] = m.predict(D.loc[te, cols])
        Q['pred_base'] = np.column_stack([np.ones(te.sum()), D.x1[te], D.x2[te]]) @ beta
        Q['fold'] = name
        parts.append(Q)
        print(f'  fold {name}: train {int(tr.sum())}, test {int(te.sum())}, baseline beta {np.round(beta, 3).tolist()}', flush=True)
    Q = pd.concat(parts, ignore_index=True)
    Q['se_model'], Q['se_base'] = (Q.y - Q.pred_model) ** 2, (Q.y - Q.pred_base) ** 2
    Q['gain'] = Q.se_base - Q.se_model
    from scipy.stats import spearmanr

    def r2(p):
        return float(1 - ((Q.y - Q[p]) ** 2).sum() / ((Q.y - Q.y.mean()) ** 2).sum())
    res = dict(look=look, root=a.root, window=window, events=len(Q), days=int(Q.trade_date.nunique()),
               primary_gain_se=C.day_block(Q.gain, Q.trade_date), halves=C.halves(Q, 'gain'),
               r2_model=r2('pred_model'), r2_base=r2('pred_base'),
               ic_model=float(spearmanr(Q.y, Q.pred_model).correlation), ic_base=float(spearmanr(Q.y, Q.pred_base).correlation),
               by_fold={k: dict(n=len(g), gain=float(g.gain.mean())) for k, g in Q.groupby('fold')})
    os.makedirs(C.OUT, exist_ok=True)
    Q.to_parquet(os.path.join(C.OUT, f't5_preds_{a.root}.parquet'), index=False)
    p = os.path.join(C.OUT, f't5_size_{a.root}.json')
    json.dump(res, open(p, 'w'), indent=1, default=float)
    print('wrote', p, 'look', look)


if __name__ == '__main__':
    main()
