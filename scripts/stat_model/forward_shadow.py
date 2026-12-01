"""Statistical Edge Model v2 NQ FORWARD SHADOW (prereg docs/STAT_MODEL_V2_GLOBEX_WIDE_PREREG_20261130.md Revision 1 MF6). NO ORDERS, ever.
For every completed NQ Globex session from FORWARD_START on that is not yet in the forward log:
  1. its events and v2 bar features come from the nightly-rebuilt events_NQ / features_bars_NQ_v2 files (matched by decision time, not row id);
  2. its tick features and labels are computed with the SAME functions (features_ticks.session_features, labels_v2.label_session; hr-022);
  3. s = (pred_long - pred_short) / 2 from the saved model of the window containing the date (forward_model.py; retrained each Dec 14);
  4. it fires when |s| >= the 0.85 quantile of |s| over the trailing 60 sessions + earlier events of the session, all scored by that model, and the
     one-position rule allows it (state carried across sessions in the log).
Appends scratch/stat_model/forward/forward_log.parquet (every event: s, threshold, fired, side; fired rows: STRESS / REALISTIC net R) and writes
forward/forward_summary.json (counts, mean net R, kill check at 100 trades: mean net R < -0.10, forward rank IC once there are 60 sessions).
--replay FROM TO: re-run the same logic over already-read history into a scratch log (parity test against v2_trades_NQ_describe), never the live log.
Usage: scratch/.venv/bin/python scripts/stat_model/forward_shadow.py [--replay 2026-09-01 2026-11-27]"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import train_v2 as V  # noqa: E402
import features_ticks as FT  # noqa: E402
import labels_v2 as LV  # noqa: E402

FWD = os.path.join(V.SM, 'forward')
FORWARD_START = pd.Timestamp('2026-12-01')
KILL_N, KILL_R = 100, -0.10
ET = 'America/New_York'


def window_for(d):
    y = d.year if (d.month, d.day) >= (12, 14) else d.year - 1
    return f'{y + 1}'


def load_model(name):
    import lightgbm as lgb
    p = {sd: os.path.join(FWD, f'model_{name}_{tag}.txt') for sd, tag in ((1, 'long'), (-1, 'short'))}
    if not all(os.path.exists(x) for x in p.values()):
        sys.exit(f'no saved forward model for window {name}: run scripts/stat_model/forward_model.py (retrain on Dec 14)')
    return {sd: lgb.Booster(model_file=x) for sd, x in p.items()}


def session_inputs(d, evd, F):
    """Features (bars from the rebuilt file + ticks computed now) and STRESS / REALISTIC labels for one session's Globex events."""
    FT.SYM = 'NQ'
    LV.SYM = 'NQ'
    tk = pd.DataFrame(FT.session_features((d, evd)), columns=['eid'] + FT.COLS)
    _, lab = LV.label_session((d, evd))
    lab = pd.DataFrame(lab or [], columns=['eid', 'side', 'band', 'outcome', 'gross_pts', 't_entry_us', 't_exit_us', 'mfe_pts', 'mae_pts'])
    X = F.set_index('eid').loc[evd.eid].join(tk.set_index('eid').astype('float32'))
    return X, lab


def net_R(lab, adr, adr_c):
    if lab.empty:
        return lab
    c = np.zeros(len(lab))
    for b, band in V.BANDS.items():
        m = (lab.band == b).to_numpy()
        c[m] = V.LB.cost_pts(lab.outcome.to_numpy()[m], False, band) - V.fills.COMMISSION_RT / 2.0 + V.fills.COMMISSION_RT / V.POINT_USD['NQ']
    width = V.W * adr.reindex(lab.eid).to_numpy()
    lab = lab.copy()
    lab['R_gross'] = lab.gross_pts.astype(float) / width
    lab['R'] = lab.R_gross - c / (V.W * adr_c)
    return lab


def run(start, end, log_path, live):
    ev = pd.read_parquet(os.path.join(V.SM, 'events_NQ.parquet'))
    ev['eid'] = np.arange(len(ev), dtype=np.int64)
    fb = pd.read_parquet(os.path.join(V.SM, 'features_bars_NQ_v2.parquet'))
    if len(fb) != len(ev) or not (fb.decision_ts.values == ev.decision_ts.values).all():
        sys.exit('features_bars_NQ_v2 is not aligned with events_NQ: rebuild features')
    fb['eid'] = ev.eid.values
    em = ev.decision_ts.dt.tz_convert(ET)
    em = em.dt.hour * 60 + em.dt.minute
    G = ev[(ev.session == 'GLOBEX') & ~((em >= 960) & (em < 1020))]           # the train_v2 population (no 16:00-17:00)
    cols = json.load(open(V.feature_list_path('NQ')))['columns']
    adr_c = float(json.load(open(os.path.join(FWD, f'meta_{window_for(FORWARD_START)}.json')))['adr_cost'])
    adr = ev.set_index('eid').adr20
    log = pd.read_parquet(log_path) if os.path.exists(log_path) else pd.DataFrame()
    done = set(log.trade_date.astype(str)) if len(log) else set()
    busy = int(log.loc[log.fired, 't_exit_us'].max()) if len(log) and log.fired.any() else -1
    sessions_all = np.array(sorted(G.trade_date.unique()))
    # tick features keyed by decision time: history file (by eid -> decision_ts) + the forward cache written by this script
    tk_cache_p = os.path.join(os.path.dirname(log_path), ('ticks_fwd.parquet' if live else 'ticks_replay.parquet'))
    tk_hist = pd.read_parquet(os.path.join(V.SM, 'features_ticks_NQ.parquet'))
    tk_hist = tk_hist.assign(decision_ts=ev.decision_ts.reindex(tk_hist.eid).to_numpy()).drop(columns='eid')
    tk_fwd = pd.read_parquet(tk_cache_p) if os.path.exists(tk_cache_p) else pd.DataFrame(columns=['decision_ts'] + FT.COLS)
    TK = pd.concat([tk_hist, tk_fwd], ignore_index=True).drop_duplicates('decision_ts', keep='last').set_index('decision_ts')
    TK = TK.astype({c: 'float32' for c in FT.COLS})
    fb_ts = fb.set_index('decision_ts')
    todo = [d for d in sessions_all if start <= d <= end and str(pd.Timestamp(d).date()) not in done]
    new = []
    for d in todo:
        d = pd.Timestamp(d)
        ds = d.strftime('%Y-%m-%d')
        evd = G[G.trade_date == d]
        X, lab = session_inputs(ds, evd, fb)
        lab = net_R(lab, adr, adr_c)
        M = load_model(window_for(d))
        i = int(np.searchsorted(sessions_all, np.datetime64(d)))
        trail = G[(G.trade_date >= sessions_all[max(0, i - V.TRAIL_SESSIONS)]) & (G.trade_date < d)]
        Xt = fb_ts.loc[trail.decision_ts].join(TK, how='left')
        s_trail = (M[1].predict(Xt[cols]) - M[-1].predict(Xt[cols])) / 2.0
        s_new = (M[1].predict(X[cols]) - M[-1].predict(X[cols])) / 2.0
        hist = list(np.abs(s_trail))
        tkn = X[FT.COLS].assign(decision_ts=evd.decision_ts.to_numpy()).reset_index(drop=True)
        TK = pd.concat([TK.reset_index(), tkn], ignore_index=True).drop_duplicates('decision_ts', keep='last').set_index('decision_ts').astype({c: 'float32' for c in FT.COLS})
        tk_fwd = pd.concat([tk_fwd, tkn], ignore_index=True).drop_duplicates('decision_ts', keep='last')
        S = lab[lab.band == 'STRESS'].set_index(['eid', 'side'])
        for k, e in enumerate(evd.itertuples()):
            a = abs(s_new[k])
            thr = float(np.quantile(hist, 1 - V.FIRE_RATE)) if len(hist) >= 200 else np.nan
            side = 1 if s_new[k] >= 0 else -1
            dec = int(e.decision_ts.value // 1000)
            row = {'trade_date': ds, 'decision_ts': e.decision_ts, 's': float(s_new[k]), 'thr': thr, 'side': side, 'fired': False,
                   'window': window_for(d), 't_exit_us': np.nan}
            if dec >= busy and np.isfinite(thr) and a >= thr and (e.eid, side) in S.index:
                row['fired'] = True
                busy = int(S.loc[(e.eid, side)].t_exit_us)
                row['t_exit_us'] = busy
                for b in V.BANDS:
                    x = lab[(lab.band == b) & (lab.eid == e.eid) & (lab.side == side)]
                    row[f'R_{b}'] = float(x.R.iloc[0]) if len(x) else np.nan
                    row[f'outcome_{b}'] = x.outcome.iloc[0] if len(x) else None
            gl = lab[(lab.band == 'STRESS') & (lab.eid == e.eid) & (lab.side == 1)]
            row['R_gross_long'] = float(gl.R_gross.iloc[0]) if len(gl) else np.nan          # for the forward rank IC
            new.append(row)
            hist.append(a)
        print(f'  {ds}: {len(evd)} events, fired {sum(r["fired"] for r in new if r["trade_date"] == ds)}', flush=True)
    if new:
        V.LB.store.atomic_write(tk_cache_p, lambda t: tk_fwd.to_parquet(t, index=False))
        log = pd.concat([log, pd.DataFrame(new)], ignore_index=True)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        V.LB.store.atomic_write(log_path, lambda t: log.to_parquet(t, index=False))
    return log


def summarise(log):
    f = log[log.fired] if len(log) else log
    n = int(len(f))
    out = {'generated_at': pd.Timestamp.now(tz=ET).isoformat(timespec='seconds'), 'forward_start': str(FORWARD_START.date()),
           'sessions': int(log.trade_date.nunique()) if len(log) else 0, 'events': int(len(log)), 'trades': n,
           'mean_R_STRESS': float(f.R_STRESS.mean()) if n else None, 'mean_R_REALISTIC': float(f.R_REALISTIC.mean()) if n else None,
           'total_R_STRESS': float(f.R_STRESS.sum()) if n else 0.0,
           'kill': bool(n >= KILL_N and f.R_STRESS.mean() < KILL_R), 'kill_rule': f'stop at {KILL_N} trades if mean net R < {KILL_R}',
           'full_read': 'after 2 years: forward rank IC > 0 at p < 0.05 AND 90% lower bound of mean net R > -0.03'}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--replay', nargs=2, metavar=('FROM', 'TO'))
    a = ap.parse_args()
    if a.replay:
        log = run(pd.Timestamp(a.replay[0]), pd.Timestamp(a.replay[1]), os.path.join(FWD, 'replay_log.parquet'), live=False)
        print(json.dumps(summarise(log), default=float))
        return
    now = pd.Timestamp.now(tz=ET)
    last = now.tz_localize(None).normalize() - (pd.Timedelta(0) if now.hour * 60 + now.minute >= 16 * 60 + 5 else pd.Timedelta(days=1))
    log = run(FORWARD_START, last, os.path.join(FWD, 'forward_log.parquet'), live=True)
    S = summarise(log)
    json.dump(S, open(os.path.join(FWD, 'forward_summary.json'), 'w'), indent=1, default=float)
    print(json.dumps(S, default=float))


if __name__ == '__main__':
    main()
