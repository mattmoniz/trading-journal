"""Head 1 forecast at the exact time of each setup fire (step 3 and the live sidecar use this). OUTCOME-BLIND: reads fire geometry only.
Decision time t of a fire = its fired_at floored to the minute (the last 1-minute bar that CLOSED by the fire started at t - 60; cv-010, cv-118). Inputs by the SAME code as research
(features.build + features2.build_step2); the forecast = the live learning-policy track (scripts/msm/learning_policy.py) of the RANDOM-time population (fires happen at arbitrary times, not at CUSUM
events; the random-time model passed the sealed spend at +3.2%), i.e. that day's live model + its bias correction.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/score_fires.py  -> scratch/msm/step3/active_fires_scored.parquet"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault('MSM_TAG', '_fwd')
import store, features as F, features2 as F2, learning_policy as LP
ROOT = store.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'step3'); TO = os.environ.get('MSM_SCORE_TO', '2026-11-16')      # data cap (env, no hardcoded read date)


def fire_events(fires):
    """fires: DataFrame with d (trade date), f ('YYYY-MM-DD HH:MM:SS' naive ET). Returns events (date, dec_sec, kind, cusum_dir, sigma, close) at each fire's decision minute."""
    params = json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json'))); lam = 1 - 2 / (params['span'] + 1)
    sig = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_fwd.parquet')).set_index(['date', 'sec'])
    rows = []
    for x in fires.itertuples():
        ts = pd.Timestamp(x.f).floor('min'); open18 = pd.Timestamp(x.d) - pd.Timedelta(hours=6)          # 18:00 ET of the previous calendar day (naive ET; no DST change inside a session)
        t = float((ts - open18).total_seconds()); key = (x.d, t - 60)
        if key not in sig.index: rows.append(dict(id=x.id, date=x.d, dec_sec=t, ok=False)); continue
        s = sig.loc[key]; sa = float(np.sqrt(lam * s.sigma ** 2 + (1 - lam) * s.r ** 2))
        rows.append(dict(id=x.id, date=x.d, dec_sec=t, kind='FIRE', cusum_dir=0, sigma=sa, close=float(s.close), ok=True))
    return pd.DataFrame(rows)


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    fires = pd.DataFrame(json.load(open(os.path.join(OUT, 'active_fires_geometry.json'))))
    ev = fire_events(fires); good = ev[ev.ok].drop(columns='ok')
    print('fires', len(fires), 'with a decision minute', len(good))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')); mn = mn[mn.date <= TO]
    f1 = F.build(good[['date', 'dec_sec', 'kind', 'cusum_dir', 'sigma', 'close']].drop_duplicates(['date', 'dec_sec']), mn)
    f2 = F2.build_step2(ev=good[['date', 'dec_sec', 'kind', 'cusum_dir', 'sigma', 'close']].drop_duplicates(['date', 'dec_sec']), workers=2, era_to=TO)
    X = good.merge(f1.drop(columns=['kind']), on=['date', 'dec_sec'], how='left').merge(f2, on=['date', 'dec_sec'], how='left')
    rows = LP.load_rows(to=TO, kind='RANDOM'); P = LP.Policy(rows); live = P.walk('2026-06-15', TO)
    X = X.reset_index(drop=True); X['pred_y60'] = P.predict(live, X)
    X['forecast_range_pts'] = np.exp(X.pred_y60) * X.close
    S = X.merge(fires[['id', 'st', 'bc', 'lo', 'hi', 'stop', 't1']], on='id', how='left')
    S['entry'] = (S.lo + S.hi) / 2; S['target_dist'] = (S.t1 - S.entry).abs(); S['stop_dist'] = (S.stop - S.entry).abs(); S['ratio'] = S.target_dist / S.forecast_range_pts
    S.to_parquet(os.path.join(OUT, 'active_fires_scored.parquet'))
    print('scored', S.pred_y60.notna().sum(), 'drift refits on the RANDOM track:', live[live.drift].date.tolist())
    print('target / forecast-range ratio quantiles:', S.ratio.quantile([0.5, 0.75, 0.8, 0.85, 0.9]).round(3).to_dict())
