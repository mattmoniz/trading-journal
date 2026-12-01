"""Statistical Edge Model v2 NQ FORWARD SHADOW (prereg docs/STAT_MODEL_V2_GLOBEX_WIDE_PREREG_20261130.md Revision 1 MF6). NO ORDERS, ever.
For every completed NQ Globex session from FORWARD_START on that is not yet in the forward log:
  1. its events and v2 bar features come from the nightly-rebuilt events_NQ / features_bars_NQ_v2 files (matched by decision time, not row id);
  2. its tick features and labels are computed with the SAME functions (features_ticks.session_features, labels_v2.label_session; hr-022);
  3. s = (pred_long - pred_short) / 2 from the saved model of the window containing the date (forward_model.py; retrained each Dec 14);
  4. it fires when |s| >= the 0.85 quantile of |s| over the trailing 60 sessions + earlier events of the session, all scored by that model, and the
     one-position rule allows it (state carried across sessions in the log).
Appends scratch/stat_model/forward/forward_log.parquet (every event: s, threshold, fired, side; fired rows: STRESS / REALISTIC net R) and writes
forward/forward_summary.json (counts, mean net R, kill check at 100 trades: mean net R < -0.10, forward rank IC once there are 60 sessions).
Opus final review 2026-12-01: a session whose STRESS labels cover < 90% of its events (missing / failed tick file) is SKIPPED and retried for up
to RETRY_DAYS (the nightly tick store rewrites the last 3 days), then scored with low_label_cover = True, never silently booked as zero trades (S2;
roll-week Tuesdays are naturally 46-89% covered: 26 of 1,749 walk-forward sessions, so they must still be scored); eids must still match the walk-forward events (S3); the one-position rule looks only at earlier sessions'
trades (S5); every scored event's feature vector is kept in forward/features_fwd.parquet (S4); the summary carries the forward rank IC with
hour-only cells (MF-A / S6), the hour buckets and DATA WARNINGS (VIX / COT staleness, next NQ / ES / ZN / VX contract files Sierra must record).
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
MIN_LABEL_COVER = 0.90                                    # history: 99.6% of NQ Globex events have STRESS labels
RETRY_DAYS = 3
SIERRA_DATA = '/mnt/c/SierraChart-DTC/Data'
QMONTHS = {3: 'H', 6: 'M', 9: 'U', 12: 'Z'}
VXM = 'FGHJKMNQUVXZ'
HOUR_BUCKETS = (('18-02', 18 * 60, 2 * 60), ('02-07', 2 * 60, 7 * 60), ('07-09:30', 7 * 60, 9 * 60 + 30))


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
    P = pd.read_parquet(os.path.join(V.SM, 'v2_preds_NQ_describe.parquet'))
    if (ev.decision_ts.reindex(P.eid).to_numpy() != P.decision_ts.to_numpy()).any():     # S3: tick features / labels are keyed by eid
        sys.exit('EID DRIFT: events_NQ no longer matches the walk-forward events by eid; tick features would misalign')
    em = ev.decision_ts.dt.tz_convert(ET)
    em = em.dt.hour * 60 + em.dt.minute
    G = ev[(ev.session == 'GLOBEX') & ~((em >= 960) & (em < 1020))]           # the train_v2 population (no 16:00-17:00)
    cols = json.load(open(V.feature_list_path('NQ')))['columns']
    adr_c = float(json.load(open(os.path.join(FWD, f'meta_{window_for(FORWARD_START)}.json')))['adr_cost'])
    adr = ev.set_index('eid').adr20
    log = pd.read_parquet(log_path) if os.path.exists(log_path) else pd.DataFrame()
    done = set(log.trade_date.astype(str)) if len(log) else set()
    fired_prev = list(zip(log.loc[log.fired, 'trade_date'].astype(str), log.loc[log.fired, 't_exit_us'].astype('int64'))) if len(log) and log.fired.any() else []
    fx_p = os.path.join(os.path.dirname(log_path), 'features_fwd.parquet' if live else 'features_replay.parquet')
    fx_new, skipped = [], []
    warn_now = '; '.join(data_health()) if live else ''                              # Amendment 2 rule 5: warnings active when each session was scored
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
        cover = lab[lab.band == 'STRESS'].eid.nunique() / max(len(evd), 1)
        low = cover < MIN_LABEL_COVER
        if low and live and (pd.Timestamp.now(tz=ET).tz_localize(None).normalize() - d).days < RETRY_DAYS:   # S2: missing ticks -> retry
            print(f'  DATA WARNING {ds}: STRESS labels for {cover:.0%} of {len(evd)} events (tick file missing?): session SKIPPED, retried next run', flush=True)
            skipped.append(ds)
            continue
        if low:
            print(f'  DATA WARNING {ds}: scored with STRESS labels for only {cover:.0%} of {len(evd)} events (roll week or tick gap)', flush=True)
        lab = net_R(lab, adr, adr_c)
        busy = max([x for td, x in fired_prev if td < ds] + [-1])                    # S5: only earlier sessions' trades can block this one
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
        fx_new.append(X[cols].assign(decision_ts=evd.decision_ts.to_numpy(), trade_date=ds).reset_index(drop=True))
        S = lab[lab.band == 'STRESS'].set_index(['eid', 'side'])
        for k, e in enumerate(evd.itertuples()):
            a = abs(s_new[k])
            thr = float(np.quantile(hist, 1 - V.FIRE_RATE)) if len(hist) >= 200 else np.nan
            side = 1 if s_new[k] >= 0 else -1
            dec = int(e.decision_ts.value // 1000)
            row = {'trade_date': ds, 'decision_ts': e.decision_ts, 's': float(s_new[k]), 'thr': thr, 'side': side, 'fired': False,
                   'window': window_for(d), 't_exit_us': np.nan, 'low_label_cover': bool(low), 'data_warn': warn_now}
            if dec >= busy and np.isfinite(thr) and a >= thr and (e.eid, side) in S.index:
                row['fired'] = True
                busy = int(S.loc[(e.eid, side)].t_exit_us)
                row['t_exit_us'] = busy
                fired_prev.append((ds, busy))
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
        fx = pd.concat(([pd.read_parquet(fx_p)] if os.path.exists(fx_p) else []) + fx_new, ignore_index=True).drop_duplicates('decision_ts', keep='last')
        V.LB.store.atomic_write(fx_p, lambda t: fx.to_parquet(t, index=False))
        V.LB.store.atomic_write(tk_cache_p, lambda t: tk_fwd.to_parquet(t, index=False))
        log = pd.concat([log, pd.DataFrame(new)], ignore_index=True)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        V.LB.store.atomic_write(log_path, lambda t: log.to_parquet(t, index=False))
    run.skipped = skipped
    return log


def data_health(now=None):
    """DATA WARNINGS for the forward inputs (Opus final review MF-B / MF-C / MF-D): the forward is comparable to history only while these are clean."""
    now = (now or pd.Timestamp.now(tz=ET)).tz_localize(None).normalize()
    w = []
    v = pd.read_csv(os.path.join(V.ROOT, 'scratch', 'iv', 'iv_daily_VIX.csv'), usecols=['trade_date']).trade_date.max()
    if pd.Timestamp(v) < now - pd.offsets.BDay(1):
        w.append(f'VIX file ends {v} (CBOE ingest stale)')
    c = pd.read_parquet(os.path.join(V.SM, 'cot_tff_2016_2026.parquet'), columns=['as_of_date']).as_of_date.max()
    if (now - pd.Timestamp(c)).days > 10:
        w.append(f'COT newest report {c} is {(now - pd.Timestamp(c)).days} days old')
    try:                                                                            # MF-E: scheduled releases must be known 45 days ahead
        import importlib.util
        spec = importlib.util.spec_from_file_location('sm_fb', os.path.join(HERE, 'features_bars.py'))
        fbm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fbm)
        hz = fbm.load_calendar().ts.max().tz_convert(ET).tz_localize(None).normalize()
        if hz < now + pd.Timedelta(days=45):
            w.append(f'event calendar ends {hz.date()} (load the next year of BLS / Fed dates)')
    except Exception as e:
        w.append(f'event calendar check failed ({type(e).__name__})')
    q = min(m for m in (3, 6, 9, 12, 15) if m >= now.month)                       # this quarter's contract month (15 = next March)
    nq = q + 3
    ny = now.year + (nq - 1) // 12
    need = [f'{r}{QMONTHS[(nq - 1) % 12 + 1]}{ny % 100:02d}.scid' for r in ('NQ', 'ES', 'ZN')]
    for k in (1, 2):
        m = now.month + k
        need.append(f'VX{VXM[(m - 1) % 12]}{(now.year + (m - 1) // 12) % 100:02d}_FUT_CFE.scid')
    miss = [f for f in need if not os.path.exists(os.path.join(SIERRA_DATA, f))]
    if miss:
        w.append('Sierra is not recording ' + ', '.join(f.replace('.scid', '').replace('_FUT_CFE', '') for f in miss) + ' (add them in Sierra before the roll)')
    return w


def forward_ic(log):
    """Forward rank IC of s vs STRESS gross long R, ranks within ET-hour cells (MF-A: never month cells), 5-day block p (train_v2.rank_ic)."""
    d = log[np.isfinite(log.R_gross_long.astype(float))].reset_index(drop=True)
    if d.trade_date.nunique() < 60:
        return None, None
    P = pd.DataFrame({'eid': np.arange(len(d)), 's': d.s.astype(float), 'trade_date': d.trade_date, 'decision_ts': pd.to_datetime(d.decision_ts)})
    L = pd.DataFrame({'eid': P.eid, 'band': 'STRESS', 'side': 1, 'R_gross': d.R_gross_long.astype(float)})
    hr = P.decision_ts.dt.tz_convert(ET).dt.hour.astype(str).to_numpy()
    ic, p = V.rank_ic(P, L, hr)
    return float(ic), float(p)


def hour_buckets(f):
    if not len(f):
        return {}
    m = pd.to_datetime(f.decision_ts).dt.tz_convert(ET)
    m = (m.dt.hour * 60 + m.dt.minute).to_numpy()
    out = {}
    for name, a, b in HOUR_BUCKETS:
        k = ((m >= a) | (m < b)) if a > b else ((m >= a) & (m < b))
        out[name] = {'trades': int(k.sum()), 'mean_R_STRESS': float(f.R_STRESS[k].mean()) if k.any() else None}
    return out


def summarise(log):
    f = log[log.fired] if len(log) else log
    n = int(len(f))
    out = {'generated_at': pd.Timestamp.now(tz=ET).isoformat(timespec='seconds'), 'forward_start': str(FORWARD_START.date()),
           'sessions': int(log.trade_date.nunique()) if len(log) else 0, 'events': int(len(log)), 'trades': n,
           'mean_R_STRESS': float(f.R_STRESS.mean()) if n else None, 'mean_R_REALISTIC': float(f.R_REALISTIC.mean()) if n else None,
           'total_R_STRESS': float(f.R_STRESS.sum()) if n else 0.0,
           'kill': bool(n >= KILL_N and f.R_STRESS.mean() < KILL_R), 'kill_rule': f'stop at {KILL_N} trades if mean net R < {KILL_R}',
           'full_read': 'after 2 years: forward rank IC (ET-hour cells, Amendment 2) > 0 at p < 0.05 AND 90% lower bound of mean net R > -0.03'}
    out['forward_ic_hour_cells'], out['forward_ic_p'] = forward_ic(log) if len(log) else (None, None)
    out['hour_buckets'] = hour_buckets(f) if n else {}
    out['skipped_sessions'] = list(getattr(run, 'skipped', []))
    out['data_warnings'] = data_health()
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
    for w in S['data_warnings']:
        print('DATA WARNING:', w, flush=True)
    json.dump(S, open(os.path.join(FWD, 'forward_summary.json'), 'w'), indent=1, default=float)
    print(json.dumps(S, default=float))


if __name__ == '__main__':
    main()
