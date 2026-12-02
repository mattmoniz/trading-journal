"""Statistical Edge Model v3 FORWARD SHADOW, NQ and ES, all hours (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md section 6 + 7 F; register
row 237). NO ORDERS, ever. For every COMPLETED session (trade date before today; an all-hours session ends at 17:00 ET) from FORWARD_START on:
  1. events, v2 bar features and features_htf come from the nightly-rebuilt files (matched by decision time); tick features and labels are computed
     with the SAME functions (features_ticks.session_features, labels_v2.label_session in ALL mode; hr-022); costs = train_v3.net_R;
  2. s = (pred_long - pred_short) / 2 from the saved window model (forward_model_v3.py; retrained each Dec 14);
  3. the firing rule of that window's meta (7 G market-state z by default; the DRY may change it): the threshold is computed by train_v3's own
     ms_threshold over the trailing 60 sessions + the session's earlier events, rv_60 deciles cut on the window's training years;
  4. one position at a time, carried across sessions in the log.
Appends scratch/stat_model/v3/forward/<ROOT>_forward_log.parquet (every event; fired rows carry STRESS / REALISTIC net R) and writes
<ROOT>_forward_summary.json: counts, mean net R, the kill check (100 trades, mean net R < -0.10) and, from 60 sessions, the forward Gate A IC
(ET-hour cells). Forward Gate B (forward pool) is computed only at the 2-year read (it needs later events). Nothing is decided in between (cv-006).
A session whose STRESS labels cover < 90 percent of its events is skipped and retried for RETRY_DAYS, then scored with low_label_cover = True.
Likewise an unscheduled short session (not a published early close) is skipped for RETRY_DAYS, then scored with short_session = True.
--replay ROOT FROM TO: the same logic over already-read history into a scratch log (parity against the v3 walk-forward trades).
Usage: scratch/.venv/bin/python scripts/stat_model/forward_shadow_v3.py [--root NQ|ES] | --replay NQ 2026-06-01 2026-11-27"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import train_v3 as V3  # noqa: E402
import forward_model as FM  # noqa: E402
import forward_shadow as FS2  # noqa: E402
import features_ticks as FT  # noqa: E402
import labels_v2 as LV  # noqa: E402
V = V3.V

FWD = os.path.join(V3.OUT, 'forward')
FORWARD_START = pd.Timestamp('2026-12-02')                 # the first session after the freeze (2026-12-01)
KILL_N, KILL_R = 100, -0.10
MIN_LABEL_COVER, RETRY_DAYS = 0.90, 3
ET = 'America/New_York'
LAB_COLS = ['eid', 'side', 'band', 'outcome', 'gross_pts', 't_entry_us', 't_exit_us', 'mfe_pts', 'mae_pts', 'rth_entry', 'rth_exit', 'cap_us']


def load_model(root, name):
    import lightgbm as lgb
    p = {sd: os.path.join(FWD, f'model_{root}_{name}_{t}.txt') for sd, t in ((1, 'long'), (-1, 'short'))}
    if not all(os.path.exists(x) for x in p.values()):
        sys.exit(f'no saved v3 forward model {root} window {name}: run scripts/stat_model/forward_model_v3.py')
    return {sd: lgb.Booster(model_file=x) for sd, x in p.items()}, json.load(open(os.path.join(FWD, f'meta_{root}_{name}.json')))


def inputs(root):
    ev = pd.read_parquet(os.path.join(V.SM, f'events_{root}.parquet'))
    ev['eid'] = np.arange(len(ev), dtype=np.int64)
    fb = pd.read_parquet(os.path.join(V.SM, f'features_bars_{root}_v3.parquet'))
    fh = pd.read_parquet(os.path.join(V.SM, f'features_htf_{root}.parquet'))
    for nm, x in (('features_bars', fb), ('features_htf', fh)):
        if len(x) != len(ev) or not (x.decision_ts.values == ev.decision_ts.values).all():
            sys.exit(f'{nm}_{root} is not aligned with events_{root}: rebuild features')
    X = fb.join(fh.drop(columns=['decision_ts']))
    X['eid'] = ev.eid.values
    return ev, X


def session_labels_ticks(root, ds, evd):
    FT.SYM = root
    tk = pd.DataFrame(FT.session_features((ds, evd)), columns=['eid'] + FT.COLS)
    _, lab = LV.label_session((ds, evd, {'w': V.W, 'h': 120, 'session': 'ALL', 'sym': root}))
    return tk, pd.DataFrame(lab or [], columns=LAB_COLS)


def run(root, start, end, log_path, live):
    ev, X = inputs(root)
    V3.STATE['pos'] = V3.bar_positions(root, ev)
    ref_p = os.path.join(V3.OUT, f'v3_preds_{root}_{"describe" if root == "NQ" else "skill"}_full.parquet')
    if os.path.exists(ref_p):
        Pr = pd.read_parquet(ref_p, columns=['eid', 'decision_ts'])
        if (ev.decision_ts.reindex(Pr.eid).to_numpy() != Pr.decision_ts.to_numpy()).any():
            sys.exit(f'EID DRIFT {root}: events_{root} no longer matches walk-forward events by eid; tick features would misalign')
    fr_p = os.path.join(V3.OUT, 'fire_rule.json')
    active_rule = json.load(open(fr_p))['rule'] if os.path.exists(fr_p) else 'ms_z'
    cal_p = os.path.join(V.SM, f'halt_calendar_{root}.csv')
    cal = pd.read_csv(cal_p) if os.path.exists(cal_p) else pd.DataFrame()
    sched_early = set(cal.loc[cal['kind'] == 'EARLY_CLOSE', 'trade_date'].astype(str)) if len(cal) and 'kind' in cal.columns else set()
    end_by_td = cal[cal['kind'] != 'DAILY_1615_HALT'].set_index('trade_date')['last_bar_or_halt_et'].to_dict() if len(cal) and 'kind' in cal.columns else {}
    tk_hist = pd.read_parquet(os.path.join(V.SM, f'features_ticks_{root}.parquet'))
    tk_hist = tk_hist.assign(decision_ts=ev.decision_ts.reindex(tk_hist.eid).to_numpy()).drop(columns='eid')
    tk_p = os.path.join(os.path.dirname(log_path), f'{root}_ticks_{"fwd" if live else "replay"}.parquet')
    tk_fwd = pd.read_parquet(tk_p) if os.path.exists(tk_p) else pd.DataFrame(columns=['decision_ts'] + FT.COLS)
    TK = pd.concat([tk_hist, tk_fwd], ignore_index=True).drop_duplicates('decision_ts', keep='last').set_index('decision_ts').astype('float32')
    Xts = X.set_index('decision_ts')
    log = pd.read_parquet(log_path) if os.path.exists(log_path) else pd.DataFrame()
    done = set(log.trade_date.astype(str)) if len(log) else set()
    busy = int(log.loc[log.fired, 't_exit_us'].max()) if len(log) and log.fired.any() else -1
    sessions_all = np.array(sorted(ev.trade_date.unique()))
    todo = [d for d in sessions_all if start <= d <= end and str(pd.Timestamp(d).date()) not in done]
    new, skipped = [], []
    for d in todo:
        d = pd.Timestamp(d); ds = d.strftime('%Y-%m-%d')
        evd = ev[ev.trade_date == d]
        last_et = end_by_td.get(ds)
        short = bool(last_et is not None and str(last_et) < '16:58' and ds not in sched_early)   # Opus S5: flagged in the log row when scored
        if live and short:
            print(f'  DATA WARNING {root} {ds}: unscheduled short session (last bar {last_et} ET < 16:58): session SKIPPED', flush=True)
            if (pd.Timestamp.now(tz=ET).tz_localize(None).normalize() - d).days < RETRY_DAYS:
                skipped.append(ds); continue
        tk, lab = session_labels_ticks(root, ds, evd)
        if len(lab):
            # A-S2(a) / A-M1: entry-lag EID alignment guard (works for both NQ and ES)
            lab_chk = lab.merge(evd[['eid', 'decision_ts']], on='eid', how='inner')
            if len(lab_chk) != len(lab):
                sys.exit(f'EID DRIFT {root} {ds}: label eid missing from session events')
            dec_us = pd.DatetimeIndex(lab_chk.decision_ts).as_unit('us').asi8
            lag_s = (lab_chk.t_entry_us.to_numpy(np.int64) - dec_us) / 1e6
            for b, band in V.BANDS.items():
                m = (lab_chk.band == b).to_numpy()
                if m.any() and ((lag_s[m] < band.delay_s - 1e-6) | (lag_s[m] > band.delay_s + V.LB.MAX_ENTRY_GAP_S + 1e-6)).any():
                    sys.exit(f'EID DRIFT {root} {ds} ({b}): label entry lag outside [{band.delay_s}, {band.delay_s + V.LB.MAX_ENTRY_GAP_S}]s')
        cover = lab[lab.band == 'STRESS'].eid.nunique() / max(len(evd), 1)
        low = cover < MIN_LABEL_COVER
        if low and live and (pd.Timestamp.now(tz=ET).tz_localize(None).normalize() - d).days < RETRY_DAYS:
            print(f'  DATA WARNING {root} {ds}: STRESS labels for {cover:.0%} of {len(evd)} events: session SKIPPED, retried next run', flush=True)
            skipped.append(ds); continue
        name = FM.window_for(d)[0]
        M, meta = load_model(root, name)
        if meta['fire_rule'] != active_rule:
            sys.exit(f'FIRE RULE DRIFT {root} {name}: meta has {meta["fire_rule"]}, fire_rule.json has {active_rule}')
        cols = meta['features']
        adr = ev.set_index('eid').adr20
        lab = V3.net_R(lab.assign(adr20=adr.reindex(lab.eid).to_numpy()), root, meta['adr_cost']) if len(lab) else lab
        tkn = tk.merge(evd[['eid', 'decision_ts']], on='eid', how='inner').drop(columns='eid')
        TK = pd.concat([TK.reset_index(), tkn], ignore_index=True).drop_duplicates('decision_ts', keep='last').set_index('decision_ts').astype('float32')
        tk_fwd = pd.concat([tk_fwd, tkn], ignore_index=True).drop_duplicates('decision_ts', keep='last')
        i = int(np.searchsorted(sessions_all, np.datetime64(d)))
        hist = ev[(ev.trade_date >= sessions_all[max(0, i - 2 * V.TRAIL_SESSIONS - 2)]) & (ev.trade_date <= d)]
        H = Xts.loc[hist.decision_ts].join(TK, how='left')
        s = (M[1].predict(H[cols]) - M[-1].predict(H[cols])) / 2.0
        Q = pd.DataFrame({'eid': hist.eid.to_numpy(), 'trade_date': hist.trade_date.to_numpy(), 'decision_ts': hist.decision_ts.to_numpy(), 's': s,
                          'is_test': (hist.trade_date == d).to_numpy()})
        V3.STATE['arm'] = 'raw_s' if meta['fire_rule'] == 'raw_s' else 'full'
        V3.STATE['rule'] = meta['fire_rule']                                       # 'demean' (section 8) demeans Q.s in place
        V3.STATE['rv'] = pd.Series(H.rv_60.to_numpy(float), index=hist.eid.to_numpy())
        V3.STATE['cuts'] = np.array(meta['rv_cuts'])
        Q['thr'] = V3.ms_threshold(Q, sessions_all)
        Qd = Q[Q.is_test].sort_values('decision_ts')
        S = lab[lab.band == 'STRESS'].set_index(['eid', 'side']) if len(lab) else pd.DataFrame()
        nf = 0
        for e in Qd.itertuples():
            side = 1 if e.s >= 0 else -1
            dec = int(pd.Timestamp(e.decision_ts).value // 1000)
            row = dict(trade_date=ds, decision_ts=e.decision_ts, eid=int(e.eid), s=float(e.s), thr=float(e.thr), side=side, fired=False, window=name,
                       fire_rule=meta['fire_rule'], t_exit_us=np.nan, low_label_cover=bool(low), short_session=short)
            if dec >= busy and np.isfinite(e.thr) and abs(e.s) >= e.thr and len(S) and (e.eid, side) in S.index:
                row['fired'] = True; nf += 1
                busy = int(S.loc[(e.eid, side)].t_exit_us); row['t_exit_us'] = busy
                for b in V.BANDS:
                    x = lab[(lab.band == b) & (lab.eid == e.eid) & (lab.side == side)]
                    row[f'R_{b}'] = float(x.R.iloc[0]) if len(x) else np.nan
                    row[f'outcome_{b}'] = x.outcome.iloc[0] if len(x) else None
            gl = lab[(lab.band == 'STRESS') & (lab.eid == e.eid) & (lab.side == 1)] if len(lab) else lab
            row['R_gross_long'] = float(gl.R_gross.iloc[0]) if len(gl) else np.nan
            new.append(row)
        print(f'  {root} {ds}: {len(Qd)} events, fired {nf}', flush=True)
    if new:
        V.LB.store.atomic_write(tk_p, lambda t: tk_fwd.to_parquet(t, index=False))
        log = pd.concat([log, pd.DataFrame(new)], ignore_index=True)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        V.LB.store.atomic_write(log_path, lambda t: log.to_parquet(t, index=False))
    run.skipped = skipped
    return log


def summarise(root, log, read=False):
    f = log[log.fired] if len(log) else log
    n = int(len(f))
    out = dict(root=root, generated_at=pd.Timestamp.now(tz=ET).isoformat(timespec='seconds'), forward_start=str(FORWARD_START.date()),
               sessions=int(log.trade_date.nunique()) if len(log) else 0, events=int(len(log)), trades=n,
               mean_R_STRESS=float(f.R_STRESS.mean()) if (read and n) else None,
               mean_R_REALISTIC=float(f.R_REALISTIC.mean()) if (read and n) else None,
               total_R_STRESS=float(f.R_STRESS.sum()) if (read and n) else None,
               kill=bool(n >= KILL_N and f.R_STRESS.mean() < KILL_R),
               kill_rule=f'stop at {KILL_N} trades if mean net R < {KILL_R}', skipped_sessions=list(getattr(run, 'skipped', [])),
               data_warnings=FS2.data_health(),
               full_read='ONE read at 2 years (prereg 7 F): forward Gate A IC (ET-hour cells) > 0 at p < 0.05 on each root AND NQ 90% lower bound '
                         'of mean net R > -0.03; forward Gate B (forward pool) reported')
    if read:
        d = log[np.isfinite(log.R_gross_long.astype(float))].reset_index(drop=True) if len(log) else log
        if len(d) and d.trade_date.nunique() >= 60:
            P = pd.DataFrame({'eid': np.arange(len(d)), 's': d.s.astype(float), 'trade_date': d.trade_date, 'decision_ts': pd.to_datetime(d.decision_ts, utc=True)})
            L = pd.DataFrame({'eid': P.eid, 'band': 'STRESS', 'side': 1, 'R_gross': d.R_gross_long.astype(float)})
            out['forward_ic_hour'], out['forward_ic_p'] = V.rank_ic(P, L, V.cells_hour(P))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', choices=['NQ', 'ES']); ap.add_argument('--replay', nargs=3, metavar=('ROOT', 'FROM', 'TO'))
    a = ap.parse_args()
    if a.replay:
        root = a.replay[0]
        if root == 'ES' and not os.path.exists(os.path.join(V3.OUT, 'v3_ES_skill_full.json')):
            sys.exit('refusing --replay ES before the ES skill look (v3_ES_skill_full.json missing)')
        V3.log_look(root, f'forward_shadow_v3 replay {a.replay[1]}..{a.replay[2]} (parity on spent history)', 0, script='scripts/stat_model/forward_shadow_v3.py')   # hr-023
        lp = os.path.join(FWD, f'{root}_replay_log.parquet')
        if os.path.exists(lp):
            os.remove(lp)
        log = run(root, pd.Timestamp(a.replay[1]), pd.Timestamp(a.replay[2]), lp, live=False)
        print(json.dumps(summarise(root, log, read=True), default=float))
        return
    last = pd.Timestamp.now(tz=ET).tz_localize(None).normalize() - pd.Timedelta(days=1)          # completed all-hours sessions only
    for root in ([a.root] if a.root else ['NQ', 'ES']):
        log = run(root, FORWARD_START, last, os.path.join(FWD, f'{root}_forward_log.parquet'), live=True)
        S = summarise(root, log, read=False)
        for w in S['data_warnings']:
            print(f'DATA WARNING {root}:', w, flush=True)
        json.dump(S, open(os.path.join(FWD, f'{root}_forward_summary.json'), 'w'), indent=1, default=float)
        print(json.dumps({k: S[k] for k in ('root', 'sessions', 'events', 'trades', 'kill')}, default=float))


if __name__ == '__main__':
    main()
