#!/usr/bin/env python3
"""Forward SHADOW scorer for order-flow timing rules (prereg row 251).

Reuses the frozen row-248 pipeline:
  - 500V split bars: scripts/fire_sim/build_volbars_500.py (--ticks-store stat_model)
  - TELL V1 extractor: scripts/amt_vbars/history_10y_fires.py
  - VAC / TURN extractor: scripts/vacuum_sim/history_10y_fires.py (vacuum_live/shadow.py)
  - Universe & outcomes: scripts/edge_factory/orderflow_universe.py
  - Timing arms: F1_RIDE_L5, F1_RIDE_L10, F3_TAPE_M2 via retro.py (frozen),
    plus F1_ZERO (per-fire one-sided CUSUM against ZERO, calibrated outcome-blind)
    and ALWAYS_ON.

Blind output (hr-019 / cv-006):
  - scratch/edge_factory/forward/orderflow_forward_summary.json holds COUNTS ONLY.
  - --read refuses before 2027-06-03 (or < 400 ALWAYS_ON fires) unless --force-read,
    and always logs a FORWARD look via scripts/msm/log_look.mjs first.
"""
import argparse
import datetime
import glob
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'volbars500_10y')) else '/home/mmoniz/trading-journal'

for _p in (
    HERE,
    os.path.join(ROOT, 'scripts', 'amt_vbars'),
    os.path.join(ROOT, 'scripts', 'amt_tell_live'),
    os.path.join(ROOT, 'scripts', 'fire_sim'),
    os.path.join(ROOT, 'scripts', 'msm'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
import vbars as V  # noqa: E402
import build_volbars_500 as B500  # noqa: E402

_tell_spec = importlib.util.spec_from_file_location(
    'amt_tell_history_10y_fires', os.path.join(ROOT, 'scripts', 'amt_vbars', 'history_10y_fires.py')
)
TELL_HIST = importlib.util.module_from_spec(_tell_spec)
_tell_spec.loader.exec_module(TELL_HIST)  # noqa: E402
import f1_cusum as F1  # noqa: E402
import orderflow_universe as OU  # noqa: E402
import retro as R  # noqa: E402

FORWARD_START = '2026-12-03'
READ_EARLIEST_DATE = '2027-06-03'
READ_MIN_FIRES = 400
FAMILY = 'orderflow_timing_forward_20261202'
PREREG = 'docs/ORDERFLOW_TIMING_SHADOW_FORWARD_PREREG_20261202.md'
HOLM_ALPHA = 0.10
JK_G = 8

TIMING_ARMS = ['F1_RIDE_L5', 'F1_RIDE_L10', 'F3_TAPE_M2', 'F1_ZERO']
ALL_REPORTED_ARMS = ['ALWAYS_ON'] + TIMING_ARMS
FIRE_KEY_COLS = ['unit_dir', 'fire_utc', 'style_group', 'bar_idx', 'dir']
F1_ZERO_TARGET_FALSE_STOP_PER_100 = 0.35
COMPLETE_CUTOFF_NORMAL = (16, 55)
COMPLETE_CUTOFF_EARLY = (13, 10)
RETRY_WINDOW_DAYS = 7

FWD_DIR = os.path.join(ROOT, 'scratch', 'edge_factory', 'forward')
FIRES_PATH = os.path.join(FWD_DIR, 'orderflow_forward_fires.parquet')
STATES_PATH = os.path.join(FWD_DIR, 'orderflow_forward_states.parquet')
SUMMARY_PATH = os.path.join(FWD_DIR, 'orderflow_forward_summary.json')
CALIB_PATH = os.path.join(FWD_DIR, 'f1_zero_calibration.json')
FWD_BARS_DIR = os.path.join(FWD_DIR, 'volbars500')
MANIFEST_PATH = os.path.join(FWD_BARS_DIR, 'manifest.csv')
S1_CKPT_PATH = os.path.join(FWD_DIR, 'turn_s1_hist_checkpoint.json')


def _assert_worktree_path(path):
    real_root = os.path.realpath(ROOT)
    real_out = os.path.realpath(path)
    if not (real_out == real_root or real_out.startswith(real_root + os.sep)):
        raise RuntimeError(f'Refusing to write outside worktree: {path} -> {real_out}')


def _today_et():
    return datetime.datetime.now(store.ET).date().isoformat()


def _yesterday_et():
    return (datetime.datetime.now(store.ET).date() - datetime.timedelta(days=1)).isoformat()


def _load_vac_shadow():
    if 'vac_shadow_fwd' in sys.modules:
        return sys.modules['vac_shadow_fwd']
    spec = importlib.util.spec_from_file_location(
        'vac_shadow_fwd', os.path.join(ROOT, 'scripts', 'vacuum_live', 'shadow.py')
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules['vac_shadow_fwd'] = mod
    spec.loader.exec_module(mod)

    class _JsonNumpySafe:
        @staticmethod
        def dumps(o, **k):
            return json.dumps(o, default=lambda x: x.item() if hasattr(x, 'item') else str(x), **k)

    mod.json = _JsonNumpySafe
    return mod


def calibrate_f1_zero(
    out_path=CALIB_PATH,
    n_seeds=10,
    seed_base=20261202,
    lookback=10,
    target_false_stop_per_100=F1_ZERO_TARGET_FALSE_STOP_PER_100,
):
    """Calibrate F1_ZERO h_stop/h_start OUTCOME-BLIND on 2017-22 synthetic zero-mean fires."""
    _assert_worktree_path(out_path)
    df, _ = OU.load_orderflow_candidates(
        start_date='2017-01-01',
        end_date='2022-12-31',
        exclude_sealed=True,
        data_root=DATA_ROOT,
        compute_gap_flag=False,
    )
    if len(df) == 0:
        raise RuntimeError('No 2017-22 candidates found for F1_ZERO calibration')

    units = sorted(df['unit_dir'].unique().tolist())
    dry_sds = {u: [] for u in units}
    unit_pnls_by_seed = []
    total_fires = len(df) * n_seeds

    for s in range(n_seeds):
        dry = OU.attach_dry_outcomes(df, seed=seed_base + s)
        u_dict = {}
        for u, grp in dry.groupby('unit_dir', sort=True):
            p = grp['pnl'].to_numpy(float)
            dry_sds[u].append(float(np.std(p, ddof=1)))
            u_dict[u] = p
        unit_pnls_by_seed.append(u_dict)

    sigma_blind = {u: round(float(np.mean(v)), 4) for u, v in dry_sds.items()}
    target_rate = float(target_false_stop_per_100)

    def _eval_rate(h_stop, h_start):
        stops = 0
        for u_dict in unit_pnls_by_seed:
            for u, p in u_dict.items():
                res = F1.run_f1_zero_unit(p, sigma_blind[u], h_stop=h_stop, h_start=h_start, lookback=lookback)
                stops += int(res['stop_triggered'].sum())
        return stops / float(total_fires) * 100.0

    lo, hi = 5.0, 60.0
    for _ in range(25):
        mid = 0.5 * (lo + hi)
        r_mid = _eval_rate(mid, 0.85 * mid)
        if r_mid > target_rate:
            lo = mid
        else:
            hi = mid
    h_stop = round(0.5 * (lo + hi), 4)
    h_start = round(0.85 * h_stop, 4)
    achieved_rate = _eval_rate(h_stop, h_start)

    calib = {
        'method': 'outcome_blind_dry_random_walk_2017_2022',
        'target_source': 'direct_null_false_stop_rate',
        'n_seeds': int(n_seeds),
        'seed_base': int(seed_base),
        'fires_per_seed': int(len(df)),
        'lookback': int(lookback),
        'h_start_ratio': 0.85,
        'h_stop': h_stop,
        'h_start': h_start,
        'target_false_stop_per_100': round(target_rate, 6),
        'achieved_false_stop_per_100': round(achieved_rate, 6),
        'sigma_blind': sigma_blind,
        'unit_fire_counts_2017_2022': {u: int((df['unit_dir'] == u).sum()) for u in units},
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(calib, fh, indent=2)
    os.replace(tmp, out_path)
    return calib


def load_or_create_calibration(calib_path=CALIB_PATH):
    if os.path.exists(calib_path):
        with open(calib_path, 'r', encoding='utf-8') as fh:
            return json.load(fh)
    return calibrate_f1_zero(calib_path)


def _available_tick_dates(ticks_dir, start_date, end_date):
    files = sorted(glob.glob(os.path.join(ticks_dir, '*.parquet')))
    out = []
    for p in files:
        d = os.path.basename(p)[:10]
        if start_date <= d <= end_date and datetime.date.fromisoformat(d).weekday() < 5:
            out.append(d)
    return out


def _load_early_close_dates(end_date, data_root=DATA_ROOT):
    early = set()
    early_json = os.path.join(data_root, 'scratch', 'early_close_dates_20261108.json')
    if os.path.exists(early_json):
        with open(early_json, 'r', encoding='utf-8') as fh:
            early = set(json.load(fh))
    import pandas_market_calendars as pmc
    first_json = min(early) if early else '9999'
    max_json = max(early) if early else ''
    _sch = pmc.get_calendar('NYSE').schedule(start_date='2016-01-01', end_date=end_date)
    _cl = _sch.market_close.dt.tz_convert('America/New_York')
    early |= {
        dt.date().isoformat()
        for dt, c in _cl.items()
        if (c.hour, c.minute) < (16, 0) and (dt.date().isoformat() < first_json or dt.date().isoformat() > max_json)
    }
    return early


def _is_tick_session_complete(d, ticks_dir, early_dates):
    pq_p = os.path.join(ticks_dir, f'{d}.parquet')
    meta_p = os.path.join(ticks_dir, f'{d}.meta.json')
    if not os.path.exists(pq_p):
        return False, 'missing_parquet'
    if not os.path.exists(meta_p):
        return False, 'missing_meta'
    try:
        with open(meta_p, 'r', encoding='utf-8') as fh:
            meta = json.load(fh)
    except Exception:
        return False, 'bad_meta'
    if int(meta.get('n_trades', 0) or 0) <= 0 or not meta.get('code'):
        return False, 'empty_or_no_contract'
    last_ts_us = meta.get('last_ts_us')
    if last_ts_us is None:
        return False, 'missing_last_ts'
    last_dt = datetime.datetime.fromtimestamp(float(last_ts_us) / 1e6, tz=store.ET)
    last_d = last_dt.date().isoformat()
    if last_d < d:
        return False, f'last_ts_before_date_{last_d}'
    if last_d == d:
        cutoff = COMPLETE_CUTOFF_EARLY if d in early_dates else COMPLETE_CUTOFF_NORMAL
        if (last_dt.hour, last_dt.minute) < cutoff:
            return False, f'partial_last_ts_{last_dt.strftime("%H:%M")}'
    return True, 'ok'


def _load_fwd_manifest(manifest_path):
    if not os.path.exists(manifest_path):
        return {}
    df = pd.read_csv(manifest_path)
    out = {}
    for _, row in df.iterrows():
        d = str(row['date'])
        out[d] = {
            'date': d,
            'live_comparable': bool(row['live_comparable']),
            'code': str(row['code']) if pd.notna(row.get('code')) else '',
            'evening_other_contract': bool(row.get('evening_other_contract', False)),
            'evening_missing': bool(row.get('evening_missing', False)),
        }
    return out


def _save_fwd_manifest(manifest_path, rows_dict):
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    cols = ['date', 'live_comparable', 'code', 'evening_other_contract', 'evening_missing']
    rows = [rows_dict[d] for d in sorted(rows_dict)]
    df = pd.DataFrame(rows, columns=cols)
    tmp = manifest_path + '.tmp'
    df.to_csv(tmp, index=False)
    os.replace(tmp, manifest_path)


def _prepare_work_bars_dir(work_bars_dir, base_bars_dir, target_dates, ticks_store='stat_model'):
    """Prepare work_bars_dir with symlinks to recent base bars and newly built 500V bars for target_dates."""
    _assert_worktree_path(work_bars_dir)
    os.makedirs(work_bars_dir, exist_ok=True)
    if not target_dates:
        return {}, [], []

    min_t = min(target_dates)
    max_t = max(target_dates)
    base_files = sorted(glob.glob(os.path.join(base_bars_dir, '*.bars.tsv')))
    base_dates = [os.path.basename(p)[:10] for p in base_files if os.path.basename(p)[:10] < min_t]
    prior_seed_dates = base_dates[-35:]
    for d in prior_seed_dates:
        for ext in ('.bars.tsv', '.vap.tsv'):
            src = os.path.join(base_bars_dir, f'{d}{ext}')
            dst = os.path.join(work_bars_dir, f'{d}{ext}')
            if os.path.exists(src) and not os.path.exists(dst):
                os.symlink(os.path.abspath(src), dst)

    man_path = os.path.join(base_bars_dir, 'manifest.csv')
    comp_map = {}
    if os.path.exists(man_path):
        man = pd.read_csv(man_path)
        comp_map = dict(zip(man['date'].astype(str), man['live_comparable'].astype(bool)))

    fwd_man_path = os.path.join(work_bars_dir, 'manifest.csv')
    fwd_man = _load_fwd_manifest(fwd_man_path)
    for d, r in fwd_man.items():
        comp_map[d] = bool(r['live_comparable'])

    # Build bars for any dates after max(base_dates) up to max_t (including bridging dates like 2026-12-02)
    last_base = base_dates[-1] if base_dates else ''
    ticks_dir = os.path.join(DATA_ROOT, 'scratch', ticks_store, 'ticks', 'NQ')
    avail_after_base = [d for d in _available_tick_dates(ticks_dir, last_base, max_t) if d > last_base]
    all_needed = sorted(set(target_dates) | set(avail_after_base))
    early_dates = _load_early_close_dates(max_t, data_root=DATA_ROOT)

    # Guard against scoring past a recent missing-tick NYSE trading day pending backfill
    import pandas_market_calendars as pmc
    today_d = datetime.date.fromisoformat(_today_et())
    retry_cutoff = (today_d - datetime.timedelta(days=RETRY_WINDOW_DAYS)).isoformat()
    avail_set = set(avail_after_base) | set(target_dates)
    pending_missing_day = None
    sched_start = max(last_base or min_t, retry_cutoff)
    if sched_start <= max_t:
        nyse_sched = pmc.get_calendar('NYSE').schedule(start_date=sched_start, end_date=max_t)
        nyse_days = [dt.date().isoformat() for dt in nyse_sched.index]
        for nd in nyse_days:
            if nd > last_base and nd >= retry_cutoff and nd not in avail_set and nd not in fwd_man:
                if not os.path.exists(os.path.join(ticks_dir, f'{nd}.parquet')):
                    pending_missing_day = nd
                    break

    built_complete = []
    incomplete_dates = []
    man_dirty = False
    for d in all_needed:
        if pending_missing_day is not None and d >= pending_missing_day:
            incomplete_dates.append(d)
            continue
        bars_p = os.path.join(work_bars_dir, f'{d}.bars.tsv')
        vap_p = os.path.join(work_bars_dir, f'{d}.vap.tsv')
        if d in comp_map and os.path.exists(bars_p) and os.path.exists(vap_p):
            built_complete.append(d)
            continue
        ok_comp, _reason = _is_tick_session_complete(d, ticks_dir, early_dates)
        if not ok_comp:
            incomplete_dates.append(d)
            break
        info = {}
        bars = B500.build_bars_from_ticks(d, data_root=DATA_ROOT, ticks_store=ticks_store, info=info)
        if not bars or (info.get('evening_missing') and not info.get('evening_other_contract')):
            incomplete_dates.append(d)
            break
        B500.write_session_files(bars, bars_p, vap_p)
        lr = B500.live_rule_contract(d)
        is_comp = bool(
            info.get('code') == lr
            and not info.get('evening_other_contract')
            and not info.get('evening_missing')
        )
        comp_map[d] = is_comp
        fwd_man[d] = {
            'date': d,
            'live_comparable': is_comp,
            'code': str(info.get('code') or ''),
            'evening_other_contract': bool(info.get('evening_other_contract', False)),
            'evening_missing': bool(info.get('evening_missing', False)),
        }
        man_dirty = True
        built_complete.append(d)

    if man_dirty:
        _save_fwd_manifest(fwd_man_path, fwd_man)

    return comp_map, built_complete, incomplete_dates


def _seed_turn_s1_hist(min_date, data_root=DATA_ROOT):
    turn_p = os.path.join(data_root, 'scratch', 'vacuum_10y', 'turn_fires.parquet')
    s1_hist = {'RTH': [], 'GBX': []}
    if not os.path.exists(turn_p):
        return s1_hist
    tu = pd.read_parquet(turn_p, columns=['date', 'track', 'kind', 'ext_adr'])
    tu = tu[(tu['date'].astype(str) < min_date) & (tu['kind'].isin(['S1_CLUSTER', 'S1_SPIKE'])) & tu['ext_adr'].notna()]
    for tr in ('RTH', 'GBX'):
        vals = tu.loc[tu['track'] == tr, 'ext_adr'].astype(float).tolist()
        s1_hist[tr] = vals[-600:]
    return s1_hist


def _load_vac_etr_medians(data_root=DATA_ROOT):
    vac_p = os.path.join(data_root, 'scratch', 'vacuum_10y', 'expansion_fires.parquet')
    med = {'RTH': 25.0, 'GBX': 25.0}
    if os.path.exists(vac_p):
        vac = pd.read_parquet(vac_p, columns=['taken', 'track', 'etr'])
        vac = vac[vac['taken']]
        for tr in ('RTH', 'GBX'):
            s = vac.loc[vac['track'] == tr, 'etr'].dropna()
            if len(s):
                med[tr] = float(2.5 * s.median())
    return med


def extract_and_score_dates(
    target_dates,
    *,
    work_bars_dir=FWD_BARS_DIR,
    base_bars_dir=None,
    ticks_store='stat_model',
    look_logged=True,
    allow_sealed=False,
    s1_checkpoint_path=None,
):
    """Run 500V bar builder + TELL/VAC/TURN extractors + universe + outcome attacher on target_dates."""
    if not target_dates:
        return pd.DataFrame(), {}
    base_bars_dir = base_bars_dir or os.path.join(DATA_ROOT, 'scratch', 'volbars500_10y')
    comp_map, built_dates, _incomplete = _prepare_work_bars_dir(
        work_bars_dir, base_bars_dir, target_dates, ticks_store=ticks_store
    )
    built_set = set(built_dates)
    active_targets = [d for d in sorted(target_dates) if d in built_set]
    if not active_targets:
        return pd.DataFrame(), comp_map

    all_bar_files = sorted(glob.glob(os.path.join(work_bars_dir, '*.bars.tsv')))
    all_bar_dates = [os.path.basename(p)[:10] for p in all_bar_files]
    date_pos = {d: i for i, d in enumerate(all_bar_dates)}

    # Setup TELL
    V.ROOT = work_bars_dir
    tell_core = TELL_HIST.core

    # Setup VAC / TURN
    SH = _load_vac_shadow()
    Fm = SH.Fm
    SH.PRI = work_bars_dir
    Fm.EARLY = _load_early_close_dates(max(active_targets), data_root=DATA_ROOT)

    prior67 = json.load(open(os.path.join(DATA_ROOT, 'scratch', 'vacuum_sim_20261108', 'turn_ext_prior.json'), 'r', encoding='utf-8'))['pct67']
    first_target = min(active_targets)
    ckpt = None
    if s1_checkpoint_path and os.path.exists(s1_checkpoint_path):
        try:
            with open(s1_checkpoint_path, 'r', encoding='utf-8') as fh:
                cand = json.load(fh)
            if cand.get('last_date') and str(cand['last_date']) < first_target and isinstance(cand.get('s1_hist'), dict):
                ckpt = cand
        except Exception:
            ckpt = None

    if ckpt is not None:
        ckpt_last = str(ckpt['last_date'])
        s1_hist = {
            'RTH': [float(x) for x in ckpt['s1_hist'].get('RTH', [])][-600:],
            'GBX': [float(x) for x in ckpt['s1_hist'].get('GBX', [])][-600:],
        }
        eval_dates = sorted(set(active_targets) | {d for d in built_dates if ckpt_last < d < first_target})
    else:
        s1_hist = _seed_turn_s1_hist(first_target, data_root=DATA_ROOT)
        eval_dates = sorted(set(active_targets) | {d for d in built_dates if d < first_target})

    vac_etr_med = _load_vac_etr_medians(data_root=DATA_ROOT)

    class _LS:
        def __init__(self, bar_end_utc):
            self.bar_end_utc = bar_end_utc

    o = SH.Live.__new__(SH.Live)
    o.once_date = None
    o.dry_out = 'batch'
    o.dry = []
    o.conn = None
    o.tstored, o.tqual, o.stored3 = {}, set(), {}
    o.prior67 = prior67
    o.first_eval = True
    o.ext_cut = lambda tr: (
        (float(np.percentile(s1_hist[tr][-600:], 67)), 'rolling')
        if len(s1_hist[tr]) >= 60
        else (o.prior67.get(tr), 'explore-prior')
    )

    tell_rows, vac_rows, turn_rows = [], [], []
    target_set = set(active_targets)

    for d in eval_dates:
        if not os.path.exists(os.path.join(work_bars_dir, f'{d}.bars.tsv')):
            continue
        pos = date_pos.get(d)
        is_target = d in target_set
        is_comp = bool(comp_map.get(d, False))

        # 1. TELL V1 (only on target_dates)
        if is_target and pos is not None and pos >= tell_core.PRIOR_N:
            prior_dates = all_bar_dates[pos - tell_core.PRIOR_N:pos]
            span_ok = (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(prior_dates[0])).days <= TELL_HIST.MAX_PRIOR_SPAN_DAYS
            if span_ok:
                prior_stats = [V.session_stats(V.load_session(pd_)) for pd_ in prior_dates]
                S_tell = V.load_session(d)
                res_t = TELL_HIST.fires_for_session(S_tell, prior_stats)
                if res_t:
                    for r in res_t:
                        if r['book'] == 'V1':
                            r['live_comparable'] = is_comp
                            tell_rows.append(r)

        # 2. VAC & TURN (run on bridging dates too so s1_hist updates)
        prior_files = [x for x in all_bar_files if os.path.basename(x)[:10] < d][-24:]
        if len(prior_files) == 24 and (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(os.path.basename(prior_files[0])[:10])).days <= 50:
            S_vac = Fm.load_full(os.path.join(work_bars_dir, f'{d}.bars.tsv'))
            if S_vac is not None:
                o.d = d
                o.tstored, o.tqual, o.dry = {}, set(), []
                SH.Live.load_history(o, d)
                o.arrays = (lambda S_=S_vac: S_)
                r = SH.Live.analyse(o)
                if r is not None:
                    P, n0 = r['P'], r['n0']
                    if is_target:
                        for e in r['ev']:
                            if bool(e['taken']):
                                i = e['a']
                                vac_rows.append({
                                    'date': d,
                                    'track': e['tr'],
                                    'bar_idx': e['k'],
                                    'dir': e['dr'],
                                    'taken': True,
                                    'bar_end_sec': float(P['en'][i]),
                                    'etr': float(r['etr'][i]),
                                    'live_comparable': is_comp,
                                })
                    open_s = store.session_open_utc_us(d) / 1e6
                    o.ls = _LS([datetime.datetime.fromtimestamp(open_s + float(x), tz=datetime.timezone.utc) for x in S_vac['en']])
                    SH.Live.evaluate_turn(o, r)
                    for t in o.dry:
                        if not t.get('turn'):
                            continue
                        if is_target and t['kind'] == 'S2_IGNITION' and bool(t['taken']):
                            turn_rows.append({
                                'date': d,
                                'track': t['track'],
                                'bar_idx': t['bar'],
                                'dir': t['dir'],
                                't': t['t'],
                                'live_comparable': is_comp,
                            })
                        if t['kind'] in ('S1_CLUSTER', 'S1_SPIKE') and t['ext'] is not None:
                            s1_hist[t['track']].append(float(t['ext']))

    if s1_checkpoint_path and eval_dates:
        _assert_worktree_path(s1_checkpoint_path)
        os.makedirs(os.path.dirname(s1_checkpoint_path), exist_ok=True)
        ckpt_out = {
            'last_date': max(eval_dates),
            's1_hist': {tr: [float(x) for x in s1_hist[tr][-600:]] for tr in ('RTH', 'GBX')},
        }
        tmp_c = s1_checkpoint_path + '.tmp'
        with open(tmp_c, 'w', encoding='utf-8') as fh:
            json.dump(ckpt_out, fh)
        os.replace(tmp_c, s1_checkpoint_path)

    # Map to orderflow_universe Section-3 schema
    rows = []
    if tell_rows:
        tdf = pd.DataFrame(tell_rows)
        d_arr = tdf['date'].astype(str).to_numpy()
        sec_arr = tdf['sig_end_sec'].to_numpy(float)
        dir_arr = tdf['dir'].to_numpy(int)
        dstr_arr = np.where(dir_arr == 1, 'LONG', 'SHORT')
        rows.append(pd.DataFrame({
            'date': d_arr,
            'eff_session_date': d_arr,
            'tod': OU._sec_to_tod(sec_arr),
            'sig_end_sec': sec_arr,
            'bar_idx': tdf['sig_idx'].to_numpy(int),
            'entry_idx': tdf['entry_idx'].to_numpy(int),
            'dir': dir_arr,
            'direction': dstr_arr,
            'sess': 'RTH',
            'style_group': 'TELL',
            'unit_dir': np.char.add('TELL|', np.char.add(dstr_arr.astype(str), '|RTH')),
            'sess_dir': np.char.add(dstr_arr.astype(str), '|RTH'),
            'scale_pts': tdf['risk_points'].to_numpy(float),
            'etr': np.nan,
            'detector': 'AMT_TELL_V1',
            'live_comparable_row': tdf['live_comparable'].to_numpy(bool),
        }))

    vac_keys = set()
    if vac_rows:
        vdf = pd.DataFrame(vac_rows)
        d_arr = vdf['date'].astype(str).to_numpy()
        tr_arr = vdf['track'].astype(str).to_numpy()
        b_arr = vdf['bar_idx'].to_numpy(int)
        dir_arr = vdf['dir'].to_numpy(int)
        sec_arr = vdf['bar_end_sec'].to_numpy(float)
        dstr_arr = np.where(dir_arr == 1, 'LONG', 'SHORT')
        for dd, tr, bi, dr in zip(d_arr, tr_arr, b_arr, dir_arr):
            vac_keys.add((str(dd), str(tr), int(bi), int(dr)))
        rows.append(pd.DataFrame({
            'date': d_arr,
            'eff_session_date': d_arr,
            'tod': OU._sec_to_tod(sec_arr),
            'sig_end_sec': sec_arr,
            'bar_idx': b_arr,
            'entry_idx': b_arr + 1,
            'dir': dir_arr,
            'direction': dstr_arr,
            'sess': tr_arr,
            'style_group': 'VAC',
            'unit_dir': np.array([f'VAC|{ds}|{tr}' for ds, tr in zip(dstr_arr, tr_arr)], dtype=object),
            'sess_dir': np.array([f'{ds}|{tr}' for ds, tr in zip(dstr_arr, tr_arr)], dtype=object),
            'scale_pts': 2.5 * vdf['etr'].to_numpy(float),
            'etr': vdf['etr'].to_numpy(float),
            'detector': 'VACUUM_EXP',
            'live_comparable_row': vdf['live_comparable'].to_numpy(bool),
        }))

    if turn_rows:
        udf = pd.DataFrame(turn_rows)
        d_arr = udf['date'].astype(str).to_numpy()
        tr_arr = udf['track'].astype(str).to_numpy()
        b_arr = udf['bar_idx'].to_numpy(int)
        dir_arr = udf['dir'].to_numpy(int)
        sec_arr = np.array([OU._turn_t_to_sec(t) for t in udf['t']], dtype=float)
        dstr_arr = np.where(dir_arr == 1, 'LONG', 'SHORT')
        rows.append(pd.DataFrame({
            'date': d_arr,
            'eff_session_date': d_arr,
            'tod': OU._sec_to_tod(sec_arr),
            'sig_end_sec': sec_arr,
            'bar_idx': b_arr,
            'entry_idx': b_arr + 1,
            'dir': dir_arr,
            'direction': dstr_arr,
            'sess': tr_arr,
            'style_group': 'TURN',
            'unit_dir': np.array([f'TURN|ALL|{tr}' for tr in tr_arr], dtype=object),
            'sess_dir': np.array([f'{ds}|{tr}' for ds, tr in zip(dstr_arr, tr_arr)], dtype=object),
            'scale_pts': np.array([vac_etr_med.get(tr, 25.0) for tr in tr_arr], dtype=float),
            'etr': np.nan,
            'detector': 'VACUUM_EXP_TURN',
            'live_comparable_row': udf['live_comparable'].to_numpy(bool),
        }))

    if not rows:
        return pd.DataFrame(), comp_map

    df = pd.concat(rows, ignore_index=True)
    df = df[df['live_comparable_row']].drop(columns=['live_comparable_row']).reset_index(drop=True)
    if len(df) == 0:
        return df, comp_map

    df['fire_utc'] = OU._session_sec_to_utc(df['date'].tolist(), df['sig_end_sec'].tolist())
    df['year'] = df['date'].str.slice(0, 4)

    dedup = np.ones(len(df), dtype=bool)
    styles = df['style_group'].to_numpy()
    dates = df['date'].to_numpy()
    sess = df['sess'].to_numpy()
    bidx = df['bar_idx'].to_numpy(int)
    dirs = df['dir'].to_numpy(int)
    for i in range(len(df)):
        if styles[i] == 'TURN' and (str(dates[i]), str(sess[i]), int(bidx[i]), int(dirs[i])) in vac_keys:
            dedup[i] = False
    df['sens_vac_turn_dedup'] = dedup
    df['sens_vac_gbx_gap'] = True
    df = df.sort_values(['fire_utc', 'style_group', 'detector', 'bar_idx']).reset_index(drop=True)

    df = OU.attach_real_outcomes(df, look_logged=look_logged, allow_sealed=allow_sealed, data_root=DATA_ROOT, bars_dir=work_bars_dir)
    return df, comp_map


def compute_forward_arm_masks_and_states(fires_df, all_sessions, calib):
    """Compute ALWAYS_ON, F1_RIDE_L5, F1_RIDE_L10, F3_TAPE_M2, and F1_ZERO masks & per-session states."""
    df = fires_df.copy()
    n = len(df)
    all_sessions = sorted(str(d) for d in all_sessions)

    if n > 0:
        df = df.sort_values(['fire_utc', 'style_group', 'detector', 'bar_idx']).reset_index(drop=True)
        arms_spec = [a for a in R.orderflow_grid_arms() if a['id'] in ('F1_RIDE_L5', 'F1_RIDE_L10', 'F3_TAPE_M2')]
        mb = R.compute_arm_masks(df, pd.DataFrame(), arms_spec, veto_style_only=False, veto_base='ALWAYS_ON', use_utc=True)
        f1_zero_mask, f1_zero_logs = F1.build_f1_zero_masks(df, calib, unit_col='unit_dir')

        df['arm_ALWAYS_ON'] = True
        df['arm_F1_RIDE_L5'] = mb['arm_masks']['F1_RIDE_L5']
        df['arm_F1_RIDE_L10'] = mb['arm_masks']['F1_RIDE_L10']
        df['arm_F3_TAPE_M2'] = mb['arm_masks']['F3_TAPE_M2']
        df['arm_F1_ZERO'] = f1_zero_mask
    else:
        mb = {'arm_logs': {}}
        f1_zero_logs = {}

    units = sorted(calib.get('sigma_blind', {}).keys())
    if n > 0:
        units = sorted(set(units) | set(df['unit_dir'].astype(str).unique().tolist()))

    # Build per-session arm states (starting RIDE initial ON at FORWARD_START)
    state_rows = []
    for d in all_sessions:
        day_df = df[df['date'].astype(str) == d] if n > 0 else pd.DataFrame()
        for arm_id in ('F1_RIDE_L5', 'F1_RIDE_L10'):
            logs = mb['arm_logs'].get(arm_id, {})
            for u in units:
                u_log = logs.get(u)
                on_start = True
                on_end = True
                if u_log is not None and len(u_log):
                    prev = u_log[u_log['date'].astype(str) < d]
                    if len(prev):
                        on_start = bool(prev['state_after'].iloc[-1])
                        on_end = on_start
                    cur = u_log[u_log['date'].astype(str) == d]
                    if len(cur):
                        on_start = bool(cur['on'].iloc[0])
                        on_end = bool(cur['state_after'].iloc[-1])
                n_fires_u = int((day_df['unit_dir'].astype(str) == u).sum()) if len(day_df) else 0
                n_on_u = int(((day_df['unit_dir'].astype(str) == u) & day_df[f'arm_{arm_id}']).sum()) if len(day_df) else 0
                state_rows.append({
                    'date': d, 'arm': arm_id, 'unit_dir': u,
                    'on_start': on_start, 'on_end': on_end,
                    'fires': n_fires_u, 'fires_on': n_on_u,
                })

        # F1_ZERO per-session unit state
        for u in units:
            u_log = f1_zero_logs.get(u)
            on_start = True
            on_end = True
            if u_log is not None and len(u_log):
                prev = u_log[u_log['date'].astype(str) < d]
                if len(prev):
                    on_start = bool(prev['state_after'].iloc[-1])
                    on_end = on_start
                cur = u_log[u_log['date'].astype(str) == d]
                if len(cur):
                    on_start = bool(cur['on'].iloc[0])
                    on_end = bool(cur['state_after'].iloc[-1])
            n_fires_u = int((day_df['unit_dir'].astype(str) == u).sum()) if len(day_df) else 0
            n_on_u = int(((day_df['unit_dir'].astype(str) == u) & day_df['arm_F1_ZERO']).sum()) if len(day_df) else 0
            state_rows.append({
                'date': d, 'arm': 'F1_ZERO', 'unit_dir': u,
                'on_start': on_start, 'on_end': on_end,
                'fires': n_fires_u, 'fires_on': n_on_u,
            })

        # ALWAYS_ON and F3_TAPE_M2 session-level summaries (ALL units pooled)
        for arm_id in ('ALWAYS_ON', 'F3_TAPE_M2'):
            n_f = int(len(day_df))
            n_on = int(day_df[f'arm_{arm_id}'].sum()) if n_f else 0
            state_rows.append({
                'date': d, 'arm': arm_id, 'unit_dir': 'ALL',
                'on_start': True, 'on_end': True,
                'fires': n_f, 'fires_on': n_on,
            })

    states_df = pd.DataFrame(state_rows, columns=['date', 'arm', 'unit_dir', 'on_start', 'on_end', 'fires', 'fires_on'])
    return df, states_df


def build_blind_summary(fires_df, states_df, comp_map, forward_start=FORWARD_START):
    """Build COUNTS-ONLY summary JSON (zero P&L anywhere)."""
    all_sessions = sorted(states_df['date'].astype(str).unique().tolist()) if len(states_df) else []
    fwd_man_dates = sorted(d for d in comp_map if str(d) >= forward_start)
    if fwd_man_dates:
        n_comp = sum(1 for d in fwd_man_dates if comp_map.get(d, False))
        n_excl = len(fwd_man_dates) - n_comp
        n_sessions = len(fwd_man_dates)
        through_date = fwd_man_dates[-1]
    else:
        n_sessions = len(all_sessions)
        n_comp = sum(1 for d in all_sessions if comp_map.get(d, True))
        n_excl = n_sessions - n_comp
        through_date = all_sessions[-1] if all_sessions else None

    fires_per_unit = {}
    if len(fires_df):
        fires_per_unit = {str(k): int(v) for k, v in fires_df['unit_dir'].value_counts().sort_index().items()}

    arms_summary = {}
    for arm_id in ALL_REPORTED_ARMS:
        col = f'arm_{arm_id}'
        if len(fires_df) and col in fires_df.columns:
            on_mask = fires_df[col].to_numpy(bool)
            fires_on = int(on_mask.sum())
            days_with_on_fire = int(fires_df.loc[on_mask, 'date'].nunique())
        else:
            fires_on = 0
            days_with_on_fire = 0
        sub_s = states_df[states_df['arm'] == arm_id] if len(states_df) else pd.DataFrame()
        if len(sub_s):
            days_arm_on = int(sub_s.groupby('date')['on_start'].any().sum())
        else:
            days_arm_on = 0
        arms_summary[arm_id] = {
            'fires_on': fires_on,
            'days_on': days_arm_on,
            'days_with_on_fire': days_with_on_fire,
        }

    n_always = int(len(fires_df))
    today_et = _today_et()
    ready = bool(today_et >= READ_EARLIEST_DATE and n_always >= READ_MIN_FIRES)
    return {
        'family': FAMILY,
        'prereg': PREREG,
        'forward_start': forward_start,
        'through_date': through_date,
        'updated_at_et': datetime.datetime.now(store.ET).isoformat(),
        'sessions_total': int(n_sessions),
        'sessions_live_comparable': int(n_comp),
        'sessions_excluded': int(n_excl),
        'fires_total': n_always,
        'fires_per_unit': fires_per_unit,
        'arms': arms_summary,
        'read_gate': {
            'earliest_date': READ_EARLIEST_DATE,
            'min_always_on_fires': READ_MIN_FIRES,
            'today_et': today_et,
            'always_on_fires': n_always,
            'ready': ready,
        },
    }


def _log_forward_look(data_window):
    cnt = R._ledger_count_looks(FAMILY, data_window, exclude_aborted=True)
    if cnt.get('rows', 0) > 0:
        raise RuntimeError(f'Refusing to run: look already exists for family={FAMILY} dataWindow={data_window} (rows={cnt["rows"]})')
    ref = f'{FAMILY}_{data_window.replace("..", "_")}'
    payload = {
        'family': FAMILY,
        'dataWindow': data_window,
        'ref': ref,
        'kind': 'FORWARD',
        'tests': len(TIMING_ARMS),
        'label': 'Row 251 order-flow timing forward shadow read',
        'script': 'scripts/edge_factory/orderflow_timing_forward.py',
        'prereg': PREREG,
    }
    cmd = ['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed ({proc.returncode}): {proc.stderr or proc.stdout}')
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _f1_zero_placebo(fires_df, states_df, all_days, base_daily, n_shifts=200, seed=251001):
    """Per-unit calendar circular-shift placebo for F1_ZERO over all_days."""
    n_days = len(all_days)
    if n_days < 4 or len(fires_df) == 0:
        return {'placebo_p95_delta_day': np.nan, 'placebo_median_delta_day': np.nan, 'placebo_sd_delta_day': np.nan, 'n_shifts': 0}

    if n_days < 130:
        lo_k = max(1, min(60, n_days // 4))
        hi_k = max(lo_k + 1, n_days - lo_k)
    else:
        lo_k, hi_k = 60, n_days - 60

    rng = np.random.default_rng(seed)
    pool_k = np.arange(lo_k, hi_k + 1)
    if len(pool_k) == 0:
        return {'placebo_p95_delta_day': np.nan, 'placebo_median_delta_day': np.nan, 'placebo_sd_delta_day': np.nan, 'n_shifts': 0}
    shifts = rng.choice(pool_k, size=min(n_shifts, len(pool_k)), replace=(len(pool_k) < n_shifts))

    sub_s = states_df[states_df['arm'] == 'F1_ZERO'] if len(states_df) else pd.DataFrame()
    units = sorted(set(fires_df['unit_dir'].astype(str).unique().tolist()) | (set(sub_s['unit_dir'].astype(str).unique().tolist()) if len(sub_s) else set()))
    u_idx_map = {u: i for i, u in enumerate(units)}
    day_idx = {d: i for i, d in enumerate(all_days)}
    cal_mat = np.ones((len(units), n_days), dtype=bool)
    if len(sub_s):
        for _, row in sub_s.iterrows():
            ui = u_idx_map.get(str(row['unit_dir']))
            di = day_idx.get(str(row['date']))
            if ui is not None and di is not None:
                cal_mat[ui, di] = bool(row['on_start'])

    f_dates = fires_df['date'].astype(str).to_numpy()
    f_units = fires_df['unit_dir'].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)
    valid_idx = np.array([d in day_idx for d in f_dates], dtype=bool)
    f_day_i = np.array([day_idx[d] for d in f_dates[valid_idx]], dtype=int)
    f_u_i = np.array([u_idx_map.get(u, -1) for u in f_units[valid_idx]], dtype=int)
    f_pnl = pnls[valid_idx]

    null_means = []
    for k in shifts:
        sh = np.roll(cal_mat, int(k), axis=1)
        m_f = np.array([sh[f_u_i[p], f_day_i[p]] if f_u_i[p] >= 0 else True for p in range(len(f_day_i))], dtype=bool)
        arm_d = np.bincount(f_day_i[m_f], weights=f_pnl[m_f], minlength=n_days)
        null_means.append(float(np.mean(arm_d - base_daily)))

    arr = np.asarray(null_means, dtype=float)
    return {
        'placebo_p95_delta_day': float(np.quantile(arr, 0.95)),
        'placebo_median_delta_day': float(np.median(arr)),
        'placebo_sd_delta_day': float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0,
        'n_shifts': int(len(arr)),
    }


def run_prereg_read(fires_df, states_df, force_read=False):
    """Compute prereg Section 4 read; refuses before 2027-06-03 unless --force-read."""
    today_et = _today_et()
    n_always = int(len(fires_df))
    if not force_read and (today_et < READ_EARLIEST_DATE or n_always < READ_MIN_FIRES):
        raise RuntimeError(
            f'REFUSED: Section-4 read requires date >= {READ_EARLIEST_DATE} (today={today_et}) '
            f'and >= {READ_MIN_FIRES} ALWAYS_ON fires (have={n_always}). Pass --force-read to override.'
        )

    all_days = sorted(states_df['date'].astype(str).unique().tolist()) if len(states_df) else []
    n_days = len(all_days)
    if not all_days or n_always == 0:
        raise RuntimeError('No forward sessions/fires available to read.')
    if not force_read:
        R.require_frozen_prereg(os.path.join(ROOT, PREREG))
        if n_days < 120:
            raise RuntimeError(f'REFUSED: Section-4 read requires >= 120 live_comparable sessions (have={n_days}). Pass --force-read to override.')

    look_res = _log_forward_look(f'{all_days[0]}..{all_days[-1]}')
    day_idx = {d: i for i, d in enumerate(all_days)}
    dates = fires_df['date'].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)

    base_daily = np.zeros(n_days, dtype=float)
    for dt, p in zip(dates, pnls):
        if dt in day_idx:
            base_daily[day_idx[dt]] += p

    # Reuse retro.run_placebo_screen for F1_RIDE_L5 / F1_RIDE_L10 / F3_TAPE_M2 (full-session, ALWAYS_ON base)
    df_for_retro = fires_df.copy()
    if 'eff_session_date' not in df_for_retro.columns:
        df_for_retro['eff_session_date'] = df_for_retro['date'].astype(str)
    arms_spec = [
        dict(a, screen_start=all_days[0])
        for a in R.orderflow_grid_arms()
        if a['id'] in ('F1_RIDE_L5', 'F1_RIDE_L10', 'F3_TAPE_M2')
    ]
    mb_retro = R.compute_arm_masks(
        df_for_retro, pd.DataFrame(), arms_spec, veto_style_only=False, veto_base='ALWAYS_ON', use_utc=True
    )
    plac_retro = R.run_placebo_screen(
        df_for_retro,
        pd.DataFrame(),
        arms_spec,
        np.ones(len(df_for_retro), dtype=bool),
        mb_retro['arm_logs'],
        n_shifts=200,
        seed=251001,
        veto_style_only=False,
        veto_base='ALWAYS_ON',
        full_session=True,
        all_days_override=all_days,
        screen_end=all_days[-1],
    )
    plac_f1_zero = _f1_zero_placebo(df_for_retro, states_df, all_days, base_daily, n_shifts=200, seed=251001)

    arm_rows = []
    for aid in TIMING_ARMS:
        mask = fires_df[f'arm_{aid}'].to_numpy(bool)
        arm_daily = np.zeros(n_days, dtype=float)
        for dt, p, m in zip(dates, pnls, mask):
            if m and dt in day_idx:
                arm_daily[day_idx[dt]] += p
        d_daily = arm_daily - base_daily
        jk_own = R._retro_jackknife(arm_daily, jk_g=JK_G)
        jk_del = R._retro_jackknife(d_daily, jk_g=JK_G)

        if aid == 'F1_ZERO':
            p_p95 = plac_f1_zero['placebo_p95_delta_day']
            p_med = plac_f1_zero['placebo_median_delta_day']
            p_sd = plac_f1_zero['placebo_sd_delta_day']
        else:
            pr = plac_retro.get(aid, {})
            p_p95 = pr.get('placebo_p95_mean_d', float('nan'))
            p_med = pr.get('placebo_median_mean_d', float('nan'))
            p_sd = pr.get('placebo_sd_mean_d', float('nan'))

        arm_rows.append({
            'arm': aid,
            'fires_on': int(mask.sum()),
            'own_mean_day': round(float(np.mean(arm_daily)), 4),
            'own_total_usd': round(float(np.sum(arm_daily)), 2),
            'p_one': jk_own.get('p_one_pos'),
            'delta_vs_always_on_day': round(float(np.mean(d_daily)), 4),
            'delta_p_one': jk_del.get('p_one_pos'),
            'placebo_median_delta_day': round(float(p_med), 4) if np.isfinite(p_med) else None,
            'placebo_sd_delta_day': round(float(p_sd), 4) if np.isfinite(p_sd) else None,
            'placebo_p95_delta_day': round(float(p_p95), 4) if np.isfinite(p_p95) else None,
        })

    R._apply_holm_one_sided(arm_rows, alpha=HOLM_ALPHA)
    for r in arm_rows:
        p95_val = r['placebo_p95_delta_day']
        beats_plac = bool(p95_val is not None and np.isfinite(p95_val) and r['delta_vs_always_on_day'] > p95_val)
        r['pass'] = bool(r['holm_pass'] and r['own_mean_day'] > 0 and r['delta_vs_always_on_day'] > 0 and beats_plac)

    return {
        'look_id': look_res.get('id'),
        'data_window': f'{all_days[0]}..{all_days[-1]}',
        'n_sessions': n_days,
        'always_on_fires': n_always,
        'always_on_mean_day': round(float(np.mean(base_daily)), 4),
        'arms': arm_rows,
    }


def run_parity_check(dates=('2022-11-01', '2022-11-02', '2022-11-03')):
    """Verify forward extractor + bar builder + outcome attacher matches row-248 universe on 2017-22 dates."""
    dates = list(dates)
    ref_raw, _ = OU.load_orderflow_candidates(
        start_date=min(dates), end_date=max(dates), exclude_sealed=True, data_root=DATA_ROOT, compute_gap_flag=False
    )
    ref_raw = ref_raw[ref_raw['date'].isin(dates)].reset_index(drop=True)
    ref_df = OU.attach_real_outcomes(ref_raw, look_logged=True, allow_sealed=False, data_root=DATA_ROOT)

    tmp_bars = os.path.join(FWD_DIR, '_parity_tmp_bars')
    _assert_worktree_path(tmp_bars)
    if os.path.exists(tmp_bars):
        import shutil
        shutil.rmtree(tmp_bars)
    try:
        fwd_df, _ = extract_and_score_dates(
            dates,
            work_bars_dir=tmp_bars,
            base_bars_dir=os.path.join(DATA_ROOT, 'scratch', 'volbars500_10y'),
            ticks_store='stat_model',
            look_logged=True,
            allow_sealed=False,
        )
    finally:
        if os.path.exists(tmp_bars):
            import shutil
            shutil.rmtree(tmp_bars)

    key = ['date', 'style_group', 'detector', 'bar_idx', 'dir']
    m = ref_df.merge(fwd_df, on=key, suffixes=('_ref', '_fwd'), how='outer', indicator=True)
    both = m[m['_merge'] == 'both']
    max_pnl_diff = float(np.max(np.abs(both['pnl_ref'] - both['pnl_fwd']))) if len(both) else float('nan')
    max_str_diff = float(np.max(np.abs(both['pnl_stress_ref'] - both['pnl_stress_fwd']))) if len(both) else float('nan')
    max_bh_diff = int(np.max(np.abs(both['bars_held_ref'] - both['bars_held_fwd']))) if len(both) else -1
    exit_eq = bool((both['exit_utc_ref'] == both['exit_utc_fwd']).all()) if len(both) else False

    out = {
        'dates': dates,
        'ref_rows': int(len(ref_df)),
        'fwd_rows': int(len(fwd_df)),
        'matched': int(len(both)),
        'only_ref': int((m['_merge'] == 'left_only').sum()),
        'only_fwd': int((m['_merge'] == 'right_only').sum()),
        'max_abs_pnl_diff': max_pnl_diff,
        'max_abs_stress_diff': max_str_diff,
        'max_bars_held_diff': max_bh_diff,
        'exit_utc_equal': exit_eq,
        'identical': bool(
            len(both) == len(ref_df) == len(fwd_df)
            and max_pnl_diff < 1e-9
            and max_str_diff < 1e-9
            and max_bh_diff == 0
            and exit_eq
        ),
    }
    return out


def update_forward(from_date=FORWARD_START, to_date=None):
    """Incremental forward update: extract new sessions, attach outcomes, update arm masks, write blind summary."""
    for p in (FIRES_PATH, STATES_PATH, SUMMARY_PATH, CALIB_PATH, FWD_BARS_DIR, MANIFEST_PATH, S1_CKPT_PATH):
        _assert_worktree_path(p)
    os.makedirs(FWD_DIR, exist_ok=True)
    calib = load_or_create_calibration(CALIB_PATH)

    now_et = datetime.datetime.now(store.ET)
    today_et = now_et.date().isoformat()
    to_date = to_date or _yesterday_et()
    if to_date >= today_et and (now_et.hour, now_et.minute) < (17, 5):
        to_date = _yesterday_et()

    ticks_dir = os.path.join(DATA_ROOT, 'scratch', 'stat_model', 'ticks', 'NQ')
    completed = _available_tick_dates(ticks_dir, from_date, to_date) if to_date >= from_date else []

    existing_fires = pd.read_parquet(FIRES_PATH) if os.path.exists(FIRES_PATH) else pd.DataFrame()
    existing_states = pd.read_parquet(STATES_PATH) if os.path.exists(STATES_PATH) else pd.DataFrame()
    done_sessions = set(existing_states['date'].astype(str).tolist()) if len(existing_states) else set()

    persisted_man = _load_fwd_manifest(MANIFEST_PATH)
    comp_map = {d: bool(r['live_comparable']) for d, r in persisted_man.items()}
    processed_sessions = done_sessions | {d for d in comp_map if d >= from_date}

    new_dates = [d for d in completed if d not in processed_sessions]
    scored_new = []
    if new_dates:
        new_fires, new_comp_map = extract_and_score_dates(
            new_dates, work_bars_dir=FWD_BARS_DIR, look_logged=True, s1_checkpoint_path=S1_CKPT_PATH
        )
        comp_map.update(new_comp_map)
        scored_new = [d for d in new_dates if d in new_comp_map]
        if len(existing_fires) and len(new_fires):
            combined = pd.concat([existing_fires, new_fires], ignore_index=True)
        elif len(new_fires):
            combined = new_fires
        else:
            combined = existing_fires
        if len(combined):
            combined = combined.drop_duplicates(subset=FIRE_KEY_COLS, keep='first')
            combined = combined.sort_values(['fire_utc', 'style_group', 'detector', 'bar_idx']).reset_index(drop=True)
    else:
        combined = existing_fires

    all_sessions = sorted(d for d in (done_sessions | set(scored_new)) if comp_map.get(d, True))
    scored_fires, states_df = compute_forward_arm_masks_and_states(combined, all_sessions, calib)

    if len(scored_fires):
        tmp_f = FIRES_PATH + '.tmp'
        scored_fires.to_parquet(tmp_f, index=False)
        os.replace(tmp_f, FIRES_PATH)
    if len(states_df) or not os.path.exists(STATES_PATH):
        tmp_s = STATES_PATH + '.tmp'
        states_df.to_parquet(tmp_s, index=False)
        os.replace(tmp_s, STATES_PATH)

    summary = build_blind_summary(scored_fires, states_df, comp_map, forward_start=from_date)
    tmp_j = SUMMARY_PATH + '.tmp'
    with open(tmp_j, 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, indent=2)
    os.replace(tmp_j, SUMMARY_PATH)
    return summary


def main():
    ap = argparse.ArgumentParser(description='Order-flow timing rules forward SHADOW scorer (row 251)')
    ap.add_argument('--from', dest='d_from', default=FORWARD_START)
    ap.add_argument('--to', dest='d_to', default=None)
    ap.add_argument('--calibrate-f1-zero', action='store_true')
    ap.add_argument('--parity-check', action='store_true')
    ap.add_argument('--read', action='store_true')
    ap.add_argument('--force-read', action='store_true')
    a = ap.parse_args()

    if a.calibrate_f1_zero:
        cal = calibrate_f1_zero(CALIB_PATH)
        print(json.dumps({
            'calibrated': True,
            'h_stop': cal['h_stop'],
            'h_start': cal['h_start'],
            'target_false_stop_per_100': cal['target_false_stop_per_100'],
            'achieved_false_stop_per_100': cal['achieved_false_stop_per_100'],
        }, indent=2))
        return

    if a.parity_check:
        res = run_parity_check()
        print(json.dumps(res, indent=2))
        if not res['identical']:
            sys.exit(1)
        return

    if a.read:
        fires_df = pd.read_parquet(FIRES_PATH) if os.path.exists(FIRES_PATH) else pd.DataFrame()
        states_df = pd.read_parquet(STATES_PATH) if os.path.exists(STATES_PATH) else pd.DataFrame()
        res = run_prereg_read(fires_df, states_df, force_read=a.force_read)
        print(json.dumps(res, indent=2))
        return

    summary = update_forward(from_date=a.d_from, to_date=a.d_to)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
