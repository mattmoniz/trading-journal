"""Row 238 (Bigger-Picture Lean) FORWARD SHADOW, NQ and ES (docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md sections 6, 7, 8 G;
family `stat_htf_direction_20261201`). NO ORDERS, ever.

For every completed session from FORWARD_START = 2026-12-02 not yet logged:
  1. Rebuild block inputs from the stitched 1m file via htf_direction.block_frame(..., extra=root) (hr-022).
  2. Assert history blocks are unchanged vs blocks_<root>.parquet and input columns match feature_list_frozen.json.
  3. Compute pred from the saved window model (htf_forward_model.py) and s_lean = htf_direction.lean() over the 60-session warm frame
     plus this session (exact walk_forward semantics).
  4. Append decision_ts, trade_date, et_hour, window, pred, s_lean, and the five rule signs (htf_direction.rules) to
     scratch/stat_model/htf_dir/forward/<root>_forward_log.parquet.
  5. Once a block's 1,380-bar target window has completed, compute y (targets_at) and y_c (causal centre over history + forward
     targets) and update the log (tests = 0 look).
  6. Kill (section 8 G): ONE check at the 250th scored forward session per root: centred daily mean < -0.08 ADR20 -> kill_flag = PARKED.
  7. Write <root>_forward_summary.json with COUNTS ONLY (no outcome statistics before the read).

Usage:
  scratch/.venv/bin/python scripts/stat_model/htf_forward.py [--root NQ|ES]
  scratch/.venv/bin/python scripts/stat_model/htf_forward.py --replay NQ 2026-09-01 2026-11-26"""
import argparse
import json
import os
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'next_tests'))
import common as NC  # noqa: E402
import forward_model as FM  # noqa: E402
import htf_direction as HD  # noqa: E402

FWD = os.path.join(HD.OUT, 'forward')
FORWARD_START = pd.Timestamp('2026-12-02')
RETRY_DAYS = 3
KILL_SESSIONS = 250
KILL_MEAN = -0.08
RULE_COLS = ['R1_trend', 'R2_reversal', 'R3_stretch', 'R4_structure', 'R5_coil_break']


def atomic_parquet(path, df):
    assert not os.path.islink(path), f'refusing to write through symlink: {path}'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    df.to_parquet(tmp, index=False)
    os.replace(tmp, path)


def atomic_json(path, obj):
    assert not os.path.islink(path), f'refusing to write through symlink: {path}'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, indent=1, default=str)
    os.replace(tmp, path)


def load_model(root, name):
    mp = os.path.join(FWD, f'model_{root}_{name}.txt')
    jp = os.path.join(FWD, f'meta_{root}_{name}.json')
    if not (os.path.exists(mp) and os.path.exists(jp)):
        sys.exit(f'no saved htf forward model {root} window {name}: run scripts/stat_model/htf_forward_model.py')
    return lgb.Booster(model_file=mp), json.load(open(jp))


class StallError(RuntimeError):
    """Raised when history drift, feature drift, or missing model stalls HTF forward logging."""


def assert_history_and_frozen(root, B):
    """Assert frozen input columns and that all history rows up to blocks_<root>.parquet's last date are unchanged."""
    cols = HD.input_columns(B)
    frozen = json.load(open(HD.FROZEN))['columns']
    if cols != frozen:
        raise StallError(f'FEATURE DRIFT {root}: input columns differ from {HD.FROZEN}')

    hp = os.path.join(HD.OUT, f'blocks_{root}.parquet')
    B_hist = pd.read_parquet(hp)
    last_hist = B_hist.trade_date.max()
    B_sub = B[B.trade_date <= last_hist].reset_index(drop=True)
    if len(B_sub) != len(B_hist):
        raise StallError(f'HISTORY DRIFT {root}: rebuilt {len(B_sub)} rows <= {last_hist} vs {len(B_hist)} in {hp}')
    if not (pd.DatetimeIndex(B_sub.decision_ts) == pd.DatetimeIndex(B_hist.decision_ts)).all():
        raise StallError(f'HISTORY DRIFT {root}: decision_ts set differs from {hp}')
    for c in B_hist.columns:
        if pd.api.types.is_float_dtype(B_hist[c]):
            a, b = B_sub[c].to_numpy(float), B_hist[c].to_numpy(float)
            if not np.allclose(a, b, atol=1e-12, rtol=0.0, equal_nan=True):
                diff = float(np.nanmax(np.abs(a - b)))
                raise StallError(f'HISTORY DRIFT {root}: column {c} max diff {diff} > 1e-12')
        elif pd.api.types.is_datetime64_any_dtype(B_hist[c]):
            if not (pd.DatetimeIndex(B_sub[c]) == pd.DatetimeIndex(B_hist[c])).all():
                raise StallError(f'HISTORY DRIFT {root}: datetime column {c} differs')
        else:
            if not (B_sub[c].to_numpy() == B_hist[c].to_numpy()).all():
                raise StallError(f'HISTORY DRIFT {root}: column {c} differs')
    return cols, B_hist


def _history_missing_baseline(B_hist, cols):
    """Per-column max session missing rate post-2016 warmup, plus overall 99th-percentile session missing rate."""
    post = B_hist[B_hist.trade_date >= '2017-01-01']
    col_max = post.groupby('trade_date')[cols].apply(lambda g: g.isna().mean()).max().to_dict()
    sess_tot = post.groupby('trade_date')[cols].apply(lambda g: float(g.isna().to_numpy().mean()))
    tot_p99 = float(sess_tot.quantile(0.99))
    return col_max, tot_p99


def _session_health(root, ds, st_d, Bd, cols, col_max, tot_p99, sched_early, end_by_td):
    """Return None if healthy, else a short reason string for data-health skip."""
    last_et = end_by_td.get(ds)
    if last_et is not None and str(last_et) < '16:58' and ds not in sched_early:
        return f'unscheduled short session (last bar {last_et} ET < 16:58)'
    if len(st_d) == 0:
        return 'no stitched bars in session'
    if ds not in sched_early and len(st_d) < 1200:
        return f'stitched bar gap ({len(st_d)} bars < 1200)'
    max_gap_s = st_d.index.to_series().diff().dt.total_seconds().max()
    if pd.notna(max_gap_s) and max_gap_s > 1200 and ds not in sched_early:
        return f'stitched bar gap (max gap {int(max_gap_s // 60)} min)'
    if len(Bd) == 0:
        return 'no 240-bar blocks completed in session'
    miss_rates = Bd[cols].isna().mean()
    bad_cols = [c for c in cols if float(miss_rates[c]) > float(col_max.get(c, 0.0)) + 1e-12]
    if bad_cols:
        return f'missing inputs beyond history ({", ".join(bad_cols[:4])})'
    tot_miss = float(Bd[cols].isna().to_numpy().mean())
    if tot_miss > tot_p99 + 1e-12:
        return f'overall missing input rate {tot_miss:.3f} > history p99 {tot_p99:.3f}'
    return None


def run(root, start, end, log_path, live):
    st = HD.FB.load_stitched(root)
    offs = HD.HTF.roll_offsets(st)
    ends = HD.block_ends(st)
    B = HD.block_frame(st, offs, ends, extra=root)
    cols, B_hist = assert_history_and_frozen(root, B)
    col_max, tot_p99 = _history_missing_baseline(B_hist, cols)

    R = HD.rules(B)
    for k in RULE_COLS:
        B[k] = R[k]

    cal_p = os.path.join(HD.FB.SM, f'halt_calendar_{root}.csv')
    cal = pd.read_csv(cal_p) if os.path.exists(cal_p) else pd.DataFrame()
    sched_early = set(cal.loc[cal['kind'] == 'EARLY_CLOSE', 'trade_date'].astype(str)) if len(cal) and 'kind' in cal.columns else set()
    end_by_td = cal[cal['kind'] != 'DAILY_1615_HALT'].set_index('trade_date')['last_bar_or_halt_et'].to_dict() if len(cal) and 'kind' in cal.columns else {}

    log = pd.read_parquet(log_path) if os.path.exists(log_path) else pd.DataFrame()
    done = set(log.trade_date.astype(str)) if len(log) else set()
    sess_all = np.array(sorted(B.trade_date.unique()))
    now_day = pd.Timestamp.now(tz=HD.ET).tz_localize(None).normalize()

    todo = [d for d in sess_all if start <= pd.Timestamp(d) <= end and str(pd.Timestamp(d).date()) not in done]
    new_rows, skipped = [], []
    models_cache = {}

    for d in todo:
        d_ts = pd.Timestamp(d)
        ds = d_ts.strftime('%Y-%m-%d')
        st_d = st[st.trade_date == d_ts]
        Bd = B[B.trade_date == d_ts]
        reason = None
        if live:
            reason = _session_health(root, ds, st_d, Bd, cols, col_max, tot_p99, sched_early, end_by_td)
            if reason is not None:
                print(f'  DATA WARNING {root} {ds}: {reason}', flush=True)
                skipped.append({'trade_date': ds, 'reason': reason})
                if (now_day - d_ts).days < RETRY_DAYS:
                    continue

        wname = FM.window_for(d_ts)[0]
        if wname not in models_cache:
            models_cache[wname] = load_model(root, wname)
        model, meta = models_cache[wname]
        if meta['features'] != cols:
            raise StallError(f'FEATURE DRIFT {root} {wname}: meta features differ from frozen list')

        i_d = int(np.searchsorted(sess_all, np.datetime64(d), side='left'))
        warm_start = sess_all[max(0, i_d - HD.LEAN_SESS)]
        B_w = B[(B.trade_date >= warm_start) & (B.trade_date <= d_ts)]
        pred_w = model.predict(B_w[cols])
        s_lean_w = HD.lean(pred_w, B_w.sess_idx.to_numpy())
        mask_d = (B_w.trade_date == d_ts).to_numpy()

        B_d_rows = B_w[mask_d]
        pred_d = pred_w[mask_d]
        s_lean_d = s_lean_w[mask_d]
        for idx, (_, row) in enumerate(B_d_rows.iterrows()):
            rec = {
                'decision_ts': row.decision_ts,
                'trade_date': ds,
                'et_hour': int(row.et_hour),
                'window': wname,
                'pred': float(pred_d[idx]),
                's_lean': float(s_lean_d[idx]),
            }
            for k in RULE_COLS:
                rec[k] = float(row[k])
            rec['y'] = np.nan
            rec['y_c'] = np.nan
            rec['t_end_us'] = np.int64(-1)
            rec['data_health_reason'] = reason
            new_rows.append(rec)

    if new_rows:
        log = pd.concat([log, pd.DataFrame(new_rows)], ignore_index=True)

    # Scoring: once a block's 1,380-bar target window has completed, compute y and y_c (causal over history + forward)
    if len(log):
        if 'y' not in log.columns:
            log['y'] = np.nan
            log['y_c'] = np.nan
            log['t_end_us'] = np.int64(-1)
        need_score = log['y'].isna().to_numpy()
        if need_score.any():
            # Check if any un-scored logged block has a completed 1,380-bar window in st
            dec_map = {pd.Timestamp(ts): i for i, ts in enumerate(B.decision_ts)}
            ready_indices = [dec_map[pd.Timestamp(ts)] for ts in log.loc[need_score, 'decision_ts'] if pd.Timestamp(ts) in dec_map]
            has_ready = any(idx + HD.D1 < len(st) for idx in ready_indices)
            if has_ready:
                NC.log_look(
                    'htf_direction',
                    f'{root} htf_forward score completed targets ({"live" if live else "replay"})',
                    'forward',
                    tests=0,
                    extra={'family': HD.FAMILY, 'prereg': HD.PREREG},
                )
                T = HD.targets_at(st, ends, offs)
                dec_us = pd.DatetimeIndex(B.decision_ts).as_unit('us').asi8
                y_c_all = HD.centre(dec_us, T['t_end_us'], T['y'], B.sess_idx.to_numpy())
                t_df = pd.DataFrame({
                    'decision_ts': B.decision_ts.to_numpy(),
                    'y': T['y'],
                    'y_c': y_c_all,
                    't_end_us': T['t_end_us'],
                }).set_index('decision_ts')
                log_dts = pd.DatetimeIndex(log['decision_ts'])
                matched = t_df.reindex(log_dts)
                fill_mask = need_score & (matched['t_end_us'].to_numpy(np.int64) > 0)
                if fill_mask.any():
                    log.loc[fill_mask, 'y'] = matched['y'].to_numpy(float)[fill_mask]
                    log.loc[fill_mask, 'y_c'] = matched['y_c'].to_numpy(float)[fill_mask]
                    log.loc[fill_mask, 't_end_us'] = matched['t_end_us'].to_numpy(np.int64)[fill_mask]

    if len(log) and (new_rows or not os.path.exists(log_path)):
        atomic_parquet(log_path, log)
    elif len(log):
        # Also persist if scoring updated y / y_c
        atomic_parquet(log_path, log)

    return log, skipped


def summarise(root, log, skipped, status='OK', reason=None, since=None):
    """Counts-only summary (no outcome statistics before the read; kill flag is PARKED / not)."""
    n_blocks = int(len(log))
    if n_blocks:
        scored_mask = np.isfinite(log['y_c'].to_numpy(float))
        n_scored = int(scored_mask.sum())
        n_sess_logged = int(log['trade_date'].nunique())
        n_sess_scored = int(log.loc[scored_mask, 'trade_date'].nunique()) if n_scored else 0
        dr = HD.daily_return(log['s_lean'].to_numpy(float), log['y_c'].to_numpy(float), log['trade_date'].to_numpy())
        kill_checked = len(dr) >= KILL_SESSIONS
        parked = bool(kill_checked and float(dr.iloc[:KILL_SESSIONS].mean()) < KILL_MEAN)
    else:
        n_scored = 0
        n_sess_logged = 0
        n_sess_scored = 0
        kill_checked = False
        parked = False

    if status == 'OK' and skipped:
        status = 'DATA_HEALTH_SKIP'
        reason = skipped[-1].get('reason')
        since = skipped[0].get('trade_date')

    return {
        'root': root,
        'generated_at': pd.Timestamp.now(tz=HD.ET).isoformat(timespec='seconds'),
        'forward_start': str(FORWARD_START.date()),
        'status': status,
        'reason': reason,
        'since': since,
        'sessions_logged': n_sess_logged,
        'sessions_scored': n_sess_scored,
        'blocks_logged': n_blocks,
        'blocks_scored': n_scored,
        'kill_checked': kill_checked,
        'kill_flag': 'PARKED' if parked else 'OK',
        'skipped_sessions': skipped,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', choices=['NQ', 'ES'])
    ap.add_argument('--replay', nargs=3, metavar=('ROOT', 'FROM', 'TO'))
    a = ap.parse_args()

    if a.replay:
        root, s_from, s_to = a.replay
        lp = os.path.join(FWD, f'{root}_replay_log.parquet')
        if os.path.exists(lp):
            assert not os.path.islink(lp), f'refusing to remove symlink: {lp}'
            os.remove(lp)
        log, skipped = run(root, pd.Timestamp(s_from), pd.Timestamp(s_to), lp, live=False)
        S = summarise(root, log, skipped)
        print(json.dumps(S, default=str))
        return

    last = pd.Timestamp.now(tz=HD.ET).tz_localize(None).normalize() - pd.Timedelta(days=1)
    for root in ([a.root] if a.root else ['NQ', 'ES']):
        lp = os.path.join(FWD, f'{root}_forward_log.parquet')
        sp = os.path.join(FWD, f'{root}_forward_summary.json')
        try:
            log, skipped = run(root, FORWARD_START, last, lp, live=True)
            S = summarise(root, log, skipped)
        except StallError as exc:
            existing_log = pd.read_parquet(lp) if os.path.exists(lp) else pd.DataFrame()
            prev_sum = json.load(open(sp)) if os.path.exists(sp) else {}
            since = prev_sum.get('since') if prev_sum.get('status') == 'STALLED' and prev_sum.get('since') else str(pd.Timestamp.now(tz=HD.ET).date())
            S = summarise(root, existing_log, [], status='STALLED', reason=str(exc), since=since)
            print(f'DATA WARNING {root}: {exc}', flush=True)
        atomic_json(sp, S)
        print(json.dumps({k: S[k] for k in ('root', 'status', 'reason', 'since', 'sessions_logged', 'sessions_scored', 'blocks_logged', 'blocks_scored', 'kill_flag')}, default=str))


if __name__ == '__main__':
    main()
