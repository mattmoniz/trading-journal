"""T5A Move-Size Forecast forward logger, step 2: nightly after forward_shadow_v3 (docs/SETUP_FIRES_V3_T5A_TAG_PREREG_20261201.md; register row 240).
NO ORDERS, ever. For each completed session not yet logged (from FORWARD_START on), for every v3 event (NQ and ES):
  - builds causal inputs using forward_shadow_v3's 122-session history (events, features_bars_v3, features_htf, ticks) + causal x1, x2 from t5_size.build_causal_x1_x2 (no y needed);
  - predicts forecast with the saved window model (model_t5a_<root>_<window>.txt);
  - computes pct60 = forecast percentile within the trailing 60 completed sessions' events of the same root plus earlier same-session events (causal);
  - applies the same data-health / short-session skip rules as forward_shadow_v3.
Appends scratch/stat_model/v3/forward/<root>_t5a_forecast.parquet.
--replay ROOT START END writes scratch/stat_model/v3/forward/<root>_t5a_forecast_replay.parquet.
Usage: scratch/.venv/bin/python scripts/stat_model/forward_size_t5a.py [--root NQ|ES] | --replay NQ 2026-09-01 2026-11-27"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'next_tests'))
import train_v3 as V3  # noqa: E402
import forward_model as FM  # noqa: E402
import forward_shadow as FS2  # noqa: E402
import forward_shadow_v3 as FSV3  # noqa: E402
import features_ticks as FT  # noqa: E402
import t5_size as T5  # noqa: E402
V = V3.V

FWD = FSV3.FWD
FORWARD_START = FSV3.FORWARD_START
RETRY_DAYS = FSV3.RETRY_DAYS
ET = FSV3.ET


def load_t5a_model(root, name):
    import lightgbm as lgb
    mp = os.path.join(FWD, f'model_t5a_{root}_{name}.txt')
    meta_p = os.path.join(FWD, f'meta_t5a_{root}_{name}.json')
    if not (os.path.exists(mp) and os.path.exists(meta_p)):
        sys.exit(f'no saved T5A model {root} window {name}: run scripts/stat_model/forward_model_t5a.py')
    return lgb.Booster(model_file=mp), json.load(open(meta_p))


def _is_structural_missing(decision_ts):
    et_ts = pd.to_datetime(decision_ts, utc=True).dt.tz_convert(ET)
    hm = et_ts.dt.hour * 60 + et_ts.dt.minute
    return ((hm >= 900) & (hm < 1020)) | ((hm >= 1080) & (hm < 1110))


def _load_hist_preds(root, ev):
    pp = os.path.join(V3.OUT, f't5a_preds_{root}.parquet')
    if not os.path.exists(pp):
        return pd.Series(dtype=float)
    P = pd.read_parquet(pp, columns=['eid', 'trade_date', 'pred_model'])
    ev_idx = ev.set_index('eid')
    if (pd.to_datetime(ev_idx.loc[P.eid, 'trade_date']).to_numpy() != pd.to_datetime(P.trade_date).to_numpy()).any():
        sys.exit(f'EID DRIFT {root}: t5a_preds_{root} trade_date does not match events_{root} by eid')
    ts = ev_idx.loc[P.eid, 'decision_ts'].to_numpy()
    return pd.Series(P.pred_model.to_numpy(float), index=pd.DatetimeIndex(ts))


def run(root, start, end, log_path, live):
    ev, X = FSV3.inputs(root)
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
    hist_preds = _load_hist_preds(root, ev)
    log = pd.read_parquet(log_path) if os.path.exists(log_path) else pd.DataFrame()
    done = set(log.trade_date.astype(str)) if len(log) else set()
    sessions_all = np.array(sorted(ev.trade_date.unique()))
    todo = [d for d in sessions_all if start <= d <= end and str(pd.Timestamp(d).date()) not in done]
    if not todo:
        run.skipped = []
        return log

    i_first = int(np.searchsorted(sessions_all, np.datetime64(todo[0])))
    min_hist_idx = max(0, i_first - 2 * V.TRAIL_SESSIONS - 2 - T5.REF_SESS - 5)
    min_date = pd.Timestamp(sessions_all[min_hist_idx])
    ev_sub = ev[(ev.trade_date >= min_date) & (ev.trade_date <= end)].copy()
    x12 = T5.build_causal_x1_x2(root, ev_sub, min_date=min_date, max_date=end).set_index('eid')

    # As-of forecast cache keyed by decision_ts: already-logged forward rows first, then t5a_preds_<root>.pred_model (never re-predicted)
    asof_fc = {}
    if len(log):
        for ts, fc in zip(pd.to_datetime(log['decision_ts'], utc=True), log['forecast']):
            asof_fc[ts] = float(fc) if np.isfinite(fc) else np.nan
    for ts, fc in hist_preds.items():
        ts_u = pd.Timestamp(ts).tz_convert('UTC') if pd.Timestamp(ts).tzinfo else pd.Timestamp(ts, tz='UTC')
        if ts_u not in asof_fc:
            asof_fc[ts_u] = float(fc) if np.isfinite(fc) else np.nan

    models_cache = {}
    new, skipped = [], []
    warmup_path = os.path.join(os.path.dirname(log_path), f'{root}_t5a_warmup{"" if live else "_replay"}.parquet')
    wrote_warmup = False
    for d in todo:
        d = pd.Timestamp(d)
        ds = d.strftime('%Y-%m-%d')
        evd = ev[ev.trade_date == d]
        last_et = end_by_td.get(ds)
        short = bool(last_et is not None and str(last_et) < '16:58' and ds not in sched_early)
        if live and short:
            print(f'  DATA WARNING {root} {ds}: unscheduled short session (last bar {last_et} ET < 16:58): session SKIPPED', flush=True)
            if (pd.Timestamp.now(tz=ET).tz_localize(None).normalize() - d).days < RETRY_DAYS:
                skipped.append(ds)
                continue

        # Fallback: compute ticks for session d if forward_shadow_v3 hasn't cached them yet
        if not evd.decision_ts.isin(TK.index).all():
            FT.SYM = root
            tk_s = pd.DataFrame(FT.session_features((ds, evd)), columns=['eid'] + FT.COLS)
            tkn = tk_s.merge(evd[['eid', 'decision_ts']], on='eid', how='inner').drop(columns='eid')
            TK = pd.concat([TK.reset_index(), tkn], ignore_index=True).drop_duplicates('decision_ts', keep='last').set_index('decision_ts').astype('float32')

        name = FM.window_for(d)[0]
        if name not in models_cache:
            models_cache[name] = load_t5a_model(root, name)
        M, meta = models_cache[name]
        mcols = meta['features']

        i = int(np.searchsorted(sessions_all, np.datetime64(d)))
        hist = ev[(ev.trade_date >= sessions_all[max(0, i - 2 * V.TRAIL_SESSIONS - 2)]) & (ev.trade_date <= d)].sort_values(['trade_date', 'decision_ts'])

        # Predict current session d with its in-force model M (and any uncached gap session with its own in-force model)
        pred_h = np.full(len(hist), np.nan, float)
        need_idx = []
        for idx_h, (ts_h, td_h) in enumerate(zip(hist.decision_ts, hist.trade_date)):
            ts_u = pd.Timestamp(ts_h).tz_convert('UTC') if pd.Timestamp(ts_h).tzinfo else pd.Timestamp(ts_h, tz='UTC')
            if pd.Timestamp(td_h) != d and ts_u in asof_fc:
                pred_h[idx_h] = asof_fc[ts_u]
            else:
                need_idx.append(idx_h)

        if need_idx:
            h_need = hist.iloc[need_idx]
            TK, _ = FSV3.fill_ticks(root, h_need, TK, pd.DataFrame(columns=['decision_ts'] + FT.COLS))   # MF2 (v3 persists the same rows)
            Hn = Xts.loc[h_need.decision_ts].join(TK, how='left')
            Hn['x1'] = x12['x1'].reindex(h_need.eid).to_numpy(float)
            Hn['x2'] = x12['x2'].reindex(h_need.eid).to_numpy(float)
            ok_n = np.isfinite(Hn.x1.to_numpy(float)) & np.isfinite(Hn.x2.to_numpy(float))
            for td_g, grp_pos in h_need.groupby('trade_date').groups.items():
                w_g = FM.window_for(pd.Timestamp(td_g))[0]
                if w_g not in models_cache:
                    models_cache[w_g] = load_t5a_model(root, w_g)
                Mg, metag = models_cache[w_g]
                pos_arr = np.array([h_need.index.get_loc(ix) for ix in grp_pos], dtype=int)
                ok_g = ok_n[pos_arr]
                if ok_g.any():
                    preds_g = Mg.predict(Hn.iloc[pos_arr[ok_g]][metag['features']])
                    for k_pos, p_val in zip(pos_arr[ok_g], preds_g):
                        orig_idx = need_idx[k_pos]
                        pred_h[orig_idx] = float(p_val)
            for k_pos, orig_idx in enumerate(need_idx):
                ts_u = pd.Timestamp(hist.decision_ts.iloc[orig_idx])
                ts_u = ts_u.tz_convert('UTC') if ts_u.tzinfo else ts_u.tz_localize('UTC')
                asof_fc[ts_u] = pred_h[orig_idx]

        sidx = np.searchsorted(np.asarray(sessions_all, dtype='datetime64[ns]'), hist.trade_date.to_numpy().astype('datetime64[ns]'))
        lo_all = np.searchsorted(sidx, sidx - V.TRAIL_SESSIONS, side='left')
        is_d = (hist.trade_date == d).to_numpy()
        is_struct = _is_structural_missing(hist.decision_ts).to_numpy()
        eids = hist.eid.to_numpy()
        d_ts = hist.decision_ts.to_numpy()

        # S4: persist trailing-window (warm-up) pre-forward forecasts (all events with finite x1/x2, whatever y is)
        if not wrote_warmup and (not live or not os.path.exists(warmup_path)):
            pre_idx = np.flatnonzero((hist.trade_date < start).to_numpy())
            if len(pre_idx):
                w_rows = []
                td_strs = pd.to_datetime(hist.trade_date).dt.strftime('%Y-%m-%d').to_numpy()
                for j in pre_idx:
                    fc = float(pred_h[j]) if np.isfinite(pred_h[j]) else np.nan
                    if np.isfinite(fc):
                        w = pred_h[lo_all[j]:j]
                        w = w[np.isfinite(w)]
                        pct = float(np.sum(w < fc) / len(w)) if len(w) > 0 else np.nan
                    else:
                        pct = np.nan
                    w_rows.append(dict(trade_date=td_strs[j], decision_ts=d_ts[j], eid=int(eids[j]), forecast=fc, pct60=pct))
                w_df = pd.DataFrame(w_rows)
                os.makedirs(os.path.dirname(warmup_path), exist_ok=True)
                assert not os.path.islink(warmup_path), f'refusing to write through symlink: {warmup_path}'
                V.LB.store.atomic_write(warmup_path, lambda t: w_df.to_parquet(t, index=False))
            wrote_warmup = True

        for j in np.flatnonzero(is_d):
            fc = float(pred_h[j]) if np.isfinite(pred_h[j]) else np.nan
            if np.isfinite(fc):
                w = pred_h[lo_all[j]:j]
                w = w[np.isfinite(w)]
                pct = float(np.sum(w < fc) / len(w)) if len(w) > 0 else np.nan
                reason = None
            else:
                pct = np.nan
                reason = 'structural' if is_struct[j] else 'data'
            new.append(dict(trade_date=ds, decision_ts=d_ts[j], eid=int(eids[j]),
                            forecast=fc, pct60=pct, t5a_window=str(name), short_session=short,
                            forecast_reason=reason))
        print(f'  {root} {ds}: {int(is_d.sum())} events, forecast finite {int(np.isfinite(pred_h[is_d]).sum())}', flush=True)

    if new:
        log = pd.concat([log, pd.DataFrame(new)], ignore_index=True)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        assert not os.path.islink(log_path), f'refusing to write through symlink: {log_path}'
        V.LB.store.atomic_write(log_path, lambda t: log.to_parquet(t, index=False))
    run.skipped = skipped
    return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', choices=['NQ', 'ES'])
    ap.add_argument('--replay', nargs=3, metavar=('ROOT', 'FROM', 'TO'))
    a = ap.parse_args()
    if a.replay:
        root = a.replay[0]
        lp = os.path.join(FWD, f'{root}_t5a_forecast_replay.parquet')
        wp = os.path.join(FWD, f'{root}_t5a_warmup_replay.parquet')
        for p in (lp, wp):
            if os.path.exists(p):
                assert not os.path.islink(p), f'refusing to remove symlink: {p}'
                os.remove(p)
        log = run(root, pd.Timestamp(a.replay[1]), pd.Timestamp(a.replay[2]), lp, live=False)
        print(json.dumps({'root': root, 'replay': [a.replay[1], a.replay[2]],
                          'sessions': int(log.trade_date.nunique()) if len(log) else 0,
                          'events': int(len(log)),
                          'finite_forecast': int(np.isfinite(log.forecast).sum()) if len(log) else 0}))
        return
    last = pd.Timestamp.now(tz=ET).tz_localize(None).normalize() - pd.Timedelta(days=1)
    for root in ([a.root] if a.root else ['NQ', 'ES']):
        lp = os.path.join(FWD, f'{root}_t5a_forecast.parquet')
        log = run(root, FORWARD_START, last, lp, live=True)
        warnings = FS2.data_health()
        for w in warnings:
            print(f'DATA WARNING {root}:', w, flush=True)
        print(json.dumps({'root': root,
                          'sessions': int(log.trade_date.nunique()) if len(log) else 0,
                          'events': int(len(log)),
                          'skipped_sessions': list(getattr(run, 'skipped', [])),
                          'data_warnings': warnings}))


if __name__ == '__main__':
    main()
