"""Incremental tick-level simulator for every fire in active_setups (ACTIVE + SHADOW, RTH + Globex).
Reads a watermark (last fully simulated session date), simulates only ended sessions after it whose
tick parquet exists, and idempotently appends to scratch/fire_sim/fire_sim_outcomes.parquet.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/simulate_fires.py --backfill-from 2026-06-15
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/simulate_fires.py
"""
import os
import sys
import time
import json
import datetime
import argparse
import subprocess
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
if MSM_DIR not in sys.path:
    sys.path.insert(0, MSM_DIR)

import store
from fills import REALISTIC, STRESS, live_band, resolve_live_delay
from fire_sim import simulate_fire, simulate_timed_fire, simulate_volbar_timed_fire, session_close_sec

ET = ZoneInfo('America/New_York')
SIM_VERSION = 'fire_sim_v1'
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
BACKFILL_MIN = '2026-06-15'
DEFAULT_LIVE_LAG = os.path.join(ROOT, 'scratch', 'fire_sim', 'live_lag.json')
# 2026-11-26 sim-fidelity fix (J128 finding + user "fix the simulator"): rows are overwritten in place under the same SIM_VERSION (the outcomes
# parquet and the DB table fire_sim_outcomes are keyed by (id, sim_version); a bump would double every fire). SIM_FIDELITY marks which rules priced a row.
#  (1) MARKET entries: a fire live sends at MARKET (orderSweep.wantsMarketEntry, carried as fires.wants_market_entry) fills at the arrival tick + slip,
#      not as a resting LIMIT that waits for a free pullback (J128: 82% of the -$10.69/trade 'market slippage' was this modelling gap).
#  (2) AMT_TELL exits: TELL_DETECTOR_EXIT exits at the tell detector's own decision time (fires.tell_exit_at; fade / 120-min no-break / 15:55),
#      not a flat 120 minutes that cut the trades the tell holds after a break (11-25: sim -$453 vs real +$155).
#  (3) TARGET ALREADY THROUGH AT THE FILL (2026-12-01, user go, flag fire_sim_marketable_target_fix_20261130): live has no resting target order;
#      resolveSetupsByPrice compares t1 with the REAL fill and skips the row when the fill is at/through t1, so only the stop or the clock closes
#      it (fire_sim._target_dead_at_fill). Before: t1 booked on the next print, a loss behind the entry (LIVE 73 fires, -$3,591). Applied with each
#      fire's STORED delay_s_LIVE (no re-estimated delays). Pre-fix outcomes: scratch/fire_sim/fire_sim_outcomes_pre_mkt_target_20261201.parquet;
#      'exit at once' alternative (a possible LIVE change, not live behaviour): fire_sim_outcomes_variant_instant_exit_20261201.parquet.
SIM_FIDELITY = 'mkt_entry+tell_exit_20261126+dead_target_20261201'
MARKET_OPEN_ZONE = (-1e9, 1e9)   # cv-126: an open zone = a MARKET fill at the arrival tick


def entry_bounds(setup_type, entry_zone_low, entry_zone_high, wants_market_entry=None):
    """Entry zone the simulator should use: open (MARKET) for ODTE_ORB_ and any fire live sends at MARKET, else the fire's own zone."""
    if str(setup_type).startswith('ODTE_ORB_'):
        return MARKET_OPEN_ZONE
    if wants_market_entry is not None and not (isinstance(wants_market_entry, float) and np.isnan(wants_market_entry)) and bool(int(wants_market_entry)):
        return MARKET_OPEN_ZONE
    return float(entry_zone_low), float(entry_zone_high)


_FIRE_FLAGS = None


def fire_flags(fires_path=None):
    """{id: (wants_market_entry, tell_exit_at)} from fires.parquet, loaded once: for consumers whose rows do not carry the columns."""
    global _FIRE_FLAGS
    if _FIRE_FLAGS is None:
        fp = fires_path or os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')
        import pyarrow.parquet as pq
        cols = [c for c in ('id', 'wants_market_entry', 'tell_exit_at') if c in pq.read_schema(fp).names] if os.path.exists(fp) else []
        if 'wants_market_entry' not in cols:
            raise RuntimeError(f'{fp} has no wants_market_entry column: re-run scripts/fire_sim/extract_fires.mjs (2026-11-26 sim-fidelity fix)')
        f = pd.read_parquet(fp, columns=cols).drop_duplicates(subset=['id'])
        te = f['tell_exit_at'] if 'tell_exit_at' in f.columns else pd.Series([None] * len(f))
        _FIRE_FLAGS = {int(i): (w, t) for i, w, t in zip(f['id'], f['wants_market_entry'], te)}
    return _FIRE_FLAGS


def entry_bounds_for_row(row):
    """entry_bounds() for any row with id / setup_type / entry_zone_low / entry_zone_high; the market flag comes from the row or fires.parquet."""
    g = (lambda k: row.get(k)) if hasattr(row, 'get') else (lambda k: getattr(row, k, None))
    w = g('wants_market_entry')
    if w is None or (isinstance(w, float) and np.isnan(w)):
        w = fire_flags().get(int(g('id')), (None, None))[0]
    return entry_bounds(g('setup_type'), g('entry_zone_low'), g('entry_zone_high'), w)


def tell_exit_for_row(row, open_us):
    g = (lambda k: row.get(k)) if hasattr(row, 'get') else (lambda k: getattr(row, k, None))
    t = g('tell_exit_at')
    if t is None or (isinstance(t, float) and np.isnan(t)):
        t = fire_flags().get(int(g('id')), (None, None))[1]
    return tell_exit_session_sec(t, open_us)


def tell_exit_session_sec(tell_exit_at, open_us):
    """Session-seconds of the tell detector's exit decision, or None when unknown (open / unlinked row -> falls back to the row's expiry)."""
    if tell_exit_at is None or (isinstance(tell_exit_at, float) and np.isnan(tell_exit_at)) or str(tell_exit_at) in ('', 'nan', 'None', 'NaT'):
        return None
    return _ts_to_session_sec(str(tell_exit_at), open_us)

BAND_ALIASES = {
    'R': 'R',
    'REALISTIC': 'R',
    'S': 'S',
    'STRESS': 'S',
    'L': 'LIVE',
    'LIVE': 'LIVE',
}


def parse_bands_arg(bands):
    """Normalize a comma-separated string or iterable of band names into canonical tags ('R', 'S', 'LIVE')."""
    tokens = [t.strip() for t in bands.split(',')] if isinstance(bands, str) else [str(t).strip() for t in bands]
    out = []
    for tok in tokens:
        if not tok:
            continue
        key = tok.upper()
        if key not in BAND_ALIASES:
            raise ValueError(f'Unknown band {tok!r}; expected one of R/REALISTIC, S/STRESS, LIVE')
        tag = BAND_ALIASES[key]
        if tag not in out:
            out.append(tag)
    if not out:
        raise ValueError('At least one band must be selected')
    return tuple(out)


def load_lag_classification(setup_types):
    """Classify setup_type strings into {setup_type: {family, source}} via scripts/fire_sim/lag_classify.mjs."""
    uniq = sorted({str(s) for s in setup_types if pd.notna(s)})
    if not uniq:
        return {}
    classify_js = os.path.join(ROOT, 'scripts', 'fire_sim', 'lag_classify.mjs')
    r = subprocess.run(
        ['node', classify_js, '--classify', json.dumps(uniq)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'Failed to classify lag families: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def simulate_fire_by_model(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band, exit_model, rth=True, tell_exit_s=None):
    """Dispatch a single fire to the appropriate fire_sim engine for its sim_exit_model."""
    if exit_model == 'TELL_DETECTOR_EXIT':
        t_end = t_close if tell_exit_s is None else max(t_dec, min(t_close, float(tell_exit_s)))
        return simulate_timed_fire(sec, px, t_dec, t_end, side, entry_lo, entry_hi, stop, band, rth=rth)
    if exit_model == 'TIMED_STOP_EXPIRY':
        return simulate_timed_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, band, rth=rth)
    if exit_model == 'TIMED_STOP_120M':
        return simulate_timed_fire(sec, px, t_dec, min(t_close, t_dec + 7200.0), side, entry_lo, entry_hi, stop, band, rth=rth)
    if exit_model == 'TIMED_VOLBAR_30':
        return simulate_volbar_timed_fire(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop, band, vol_per_bar=500, hold_bars=30, rth=rth)
    return simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band, rth=rth)


def _ts_to_session_sec(ts_str, open_utc_us):
    dt = datetime.datetime.fromisoformat(str(ts_str))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ET)
    else:
        dt = dt.astimezone(ET)
    return (dt.timestamp() * 1_000_000 - open_utc_us) / 1e6


def log_explore_look(data_window):
    payload = {
        'family': 'fire_sim_telemetry_20261118',
        'dataWindow': data_window,
        'kind': 'EXPLORE',
        'tests': 0,
        'label': 'every-fire tick simulation (telemetry, no test)',
        'script': 'scripts/fire_sim/simulate_fires.py',
    }
    r = subprocess.run(
        ['node', os.path.join(MSM_DIR, 'log_look.mjs'), json.dumps(payload)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'log_look failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def read_watermark(path):
    if not os.path.exists(path):
        return None
    val = open(path).read().strip()
    return val or None


def write_watermark(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    store.atomic_write(path, lambda t: open(t, 'w').write(d + '\n'))


def _resolve_fire_live_delay(setup_type, create_lag_min, lag_cls, live_lag):
    """Resolve causal p50 submit delay (seconds) for a single fire using setup family + timestamp provenance."""
    info = lag_cls[str(setup_type)]
    if info['source'] == 'sidecar':
        fire_source = 'sidecar'
    elif pd.notna(create_lag_min) and abs(float(create_lag_min)) < 1e-6:
        fire_source = 'now_stamped'
    elif pd.notna(create_lag_min):
        fire_source = 'acd'
    else:
        fire_source = info['source']
    live_delay_s, _ = resolve_live_delay(info['family'], fire_source, live_lag)
    return float(live_delay_s)


def _load_live_lag_and_cls(setup_types, live_lag_path=None):
    lag_p = live_lag_path or DEFAULT_LIVE_LAG
    if not os.path.exists(lag_p):
        raise RuntimeError(f'LIVE band requested but live_lag.json not found at {lag_p}')
    with open(lag_p) as f:
        live_lag = json.load(f)
    lag_cls = load_lag_classification(setup_types)
    return live_lag, lag_cls


def run_sim(
    fires_path,
    out_path,
    watermark_path,
    backfill_from=None,
    log_look=True,
    print_globex_sample=False,
    now_utc_us=None,
    bands=('R', 'S', 'LIVE'),
    live_lag_path=None,
):
    t0 = time.monotonic()
    bands_norm = parse_bands_arg(bands)
    if backfill_from is not None:
        if backfill_from < BACKFILL_MIN or (SEALED_START <= backfill_from <= SEALED_END):
            raise RuntimeError(f'Refusing sealed/pre-backfill date {backfill_from}; must be >= {BACKFILL_MIN}')

    fires = pd.read_parquet(fires_path)
    if len(fires) == 0:
        print('No fires in input parquet; exiting.')
        return {'simulated_rows': 0, 'sessions': 0, 'elapsed_s': round(time.monotonic() - t0, 3)}

    # Guard against sealed window rows ever sneaking in
    bad_dates = fires[(fires['session_date'] >= SEALED_START) & (fires['session_date'] <= SEALED_END)]
    if len(bad_dates) > 0:
        raise RuntimeError(f'Found {len(bad_dates)} rows in sealed window {SEALED_START}..{SEALED_END}')

    live_lag = None
    lag_cls = None
    if 'LIVE' in bands_norm:
        live_lag, lag_cls = _load_live_lag_and_cls(fires['setup_type'].unique(), live_lag_path)

    wm = read_watermark(watermark_path)
    if backfill_from is not None:
        cand_dates = sorted(d for d in fires['session_date'].dropna().unique() if d >= backfill_from)
    else:
        if wm is None:
            raise RuntimeError(f'Watermark not found at {watermark_path}; run with --backfill-from {BACKFILL_MIN} first.')
        cand_dates = sorted(d for d in fires['session_date'].dropna().unique() if d > wm)

    if now_utc_us is None:
        now_utc_us = int(time.time() * 1_000_000)

    target_dates = []
    skipped_unended = []
    skipped_no_ticks = []
    for d in cand_dates:
        if now_utc_us < store.session_close_utc_us(d):
            skipped_unended.append(d)
            continue
        tick_path = os.path.join(store.TICKS, 'NQ', f'{d}.parquet')
        if not os.path.exists(tick_path):
            skipped_no_ticks.append(d)
            continue
        target_dates.append(d)

    if not target_dates:
        elapsed = round(time.monotonic() - t0, 3)
        print(f'Incremental: 0 new ended sessions with ticks (watermark={wm}, skipped_unended={skipped_unended}, skipped_no_ticks={len(skipped_no_ticks)}), elapsed={elapsed}s')
        return {'simulated_rows': 0, 'sessions': 0, 'elapsed_s': elapsed, 'watermark': wm}

    if log_look:
        look_id = log_explore_look(f'{target_dates[0]}..{target_dates[-1]}')
        print(f'Logged look id={look_id} for {target_dates[0]}..{target_dates[-1]}')

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    sim_rows = []
    globex_samples = []
    static_bands = {'R': REALISTIC, 'S': STRESS}

    for d in target_dates:
        s = store.load_session(d, 'NQ')
        if s is None or len(s) == 0:
            continue
        sec = s['sec'].values
        px = s['price'].values
        size = s['size'].values
        open_us = store.session_open_utc_us(d)
        sess_close_s = session_close_sec(d)

        g = fires[fires['session_date'] == d]
        for r in g.itertuples():
            valid_geom = (
                pd.notna(r.entry_zone_low) and pd.notna(r.entry_zone_high)
                and pd.notna(r.stop_level) and pd.notna(r.t1_level)
                and pd.notna(r.expires_at) and pd.notna(r.is_long)
                and float(r.entry_zone_low) <= float(r.entry_zone_high)
            )
            rec = {
                'id': int(r.id),
                'trade_date': str(r.trade_date),
                'session_date': str(r.session_date),
                'fired_at': str(r.fired_at),
                'expires_at': str(r.expires_at) if pd.notna(r.expires_at) else None,
                'create_lag_min': float(r.create_lag_min) if pd.notna(r.create_lag_min) else np.nan,
                'setup_type': str(r.setup_type),
                'origin_status': str(r.origin_status),
                'is_cluster_primary': bool(r.is_cluster_primary),
                'pass_real': bool(r.pass_real),
                'pass_mtm': bool(r.pass_mtm),
                'bet_class': str(r.bet_class),
                'strategy_family': str(r.strategy_family),
                'base_level': str(r.base_level),
                'direction': str(r.direction) if pd.notna(r.direction) else None,
                'session': str(r.session),
                'entry_kind': str(r.entry_kind),
                'is_sim_forward': bool(r.is_sim_forward),
                'sim_forward_added_date': str(r.sim_forward_added_date) if pd.notna(r.sim_forward_added_date) else None,
                'sim_forward_read_at': int(r.sim_forward_read_at) if pd.notna(r.sim_forward_read_at) else np.nan,
                'sim_forward_prereg': str(r.sim_forward_prereg) if pd.notna(r.sim_forward_prereg) else None,
                'sim_exit_model': str(r.sim_exit_model) if hasattr(r, 'sim_exit_model') and pd.notna(r.sim_exit_model) else 'STOP_TARGET_EXPIRY',
                'valid_geometry': bool(valid_geom),
                'sim_version': SIM_VERSION,
                'sim_fidelity': SIM_FIDELITY,
                'simulated_at': now_iso,
            }

            live_delay_s = np.nan
            if 'LIVE' in bands_norm:
                live_delay_s = _resolve_fire_live_delay(r.setup_type, r.create_lag_min, lag_cls, live_lag)
                rec['delay_s_LIVE'] = live_delay_s

            if not valid_geom:
                for tag in bands_norm:
                    rec[f'filled_{tag}'] = False
                    rec[f'fill_mode_{tag}'] = 'INVALID_GEOM'
                    rec[f'outcome_{tag}'] = 'INVALID_GEOM'
                    rec[f'dollars_{tag}'] = 0.0
                    rec[f'entry_{tag}'] = np.nan
                    rec[f'exit_{tag}'] = np.nan
                    rec[f't_entry_{tag}'] = np.nan
                    rec[f't_exit_{tag}'] = np.nan
                    rec[f'mae_pts_{tag}'] = 0.0
                    rec[f'mfe_pts_{tag}'] = 0.0
            else:
                t_dec = _ts_to_session_sec(r.fired_at, open_us)
                t_exp = _ts_to_session_sec(r.expires_at, open_us)
                rth = (str(r.session) == 'RTH')
                t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(sess_close_s))
                side = 1 if int(r.is_long) == 1 else -1
                exit_model = rec['sim_exit_model']

                entry_lo, entry_hi = entry_bounds(r.setup_type, r.entry_zone_low, r.entry_zone_high, getattr(r, 'wants_market_entry', None))
                tell_exit_s = tell_exit_session_sec(getattr(r, 'tell_exit_at', None), open_us)

                for tag in bands_norm:
                    band = live_band(live_delay_s) if tag == 'LIVE' else static_bands[tag]
                    res = simulate_fire_by_model(
                        sec, px, size, t_dec, t_close, side,
                        entry_lo, entry_hi,
                        float(r.stop_level), float(r.t1_level),
                        band, exit_model, rth=rth, tell_exit_s=tell_exit_s,
                    )
                    rec[f'filled_{tag}'] = bool(res['filled'])
                    rec[f'fill_mode_{tag}'] = res['fill_mode']
                    rec[f'outcome_{tag}'] = res['outcome']
                    rec[f'dollars_{tag}'] = float(res['dollars'])
                    rec[f'entry_{tag}'] = float(res['entry']) if np.isfinite(res['entry']) else np.nan
                    rec[f'exit_{tag}'] = float(res['exit']) if np.isfinite(res['exit']) else np.nan
                    rec[f't_entry_{tag}'] = float(res['t_entry']) if np.isfinite(res['t_entry']) else np.nan
                    rec[f't_exit_{tag}'] = float(res['t_exit']) if np.isfinite(res['t_exit']) else np.nan
                    rec[f'mae_pts_{tag}'] = float(res['mae_pts'])
                    rec[f'mfe_pts_{tag}'] = float(res['mfe_pts'])

                if print_globex_sample and not rth and len(globex_samples) < 5 and rec.get('filled_R'):
                    globex_samples.append({
                        'id': rec['id'], 'trade_date': rec['trade_date'], 'session_date': rec['session_date'],
                        'fired_at': rec['fired_at'], 'expires_at': rec['expires_at'],
                        't_dec': round(t_dec, 1), 't_close': round(t_close, 1),
                        'setup_type': rec['setup_type'], 'direction': rec['direction'],
                        'outcome_R': rec['outcome_R'], 'entry_R': rec['entry_R'], 'exit_R': rec['exit_R'],
                        'dollars_R': rec['dollars_R'],
                    })

            sim_rows.append(rec)

    df_new = pd.DataFrame(sim_rows)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if os.path.exists(out_path):
        df_old = pd.read_parquet(out_path)
        new_ids = set(df_new['id'].astype(int).tolist())
        keep_mask = ~((df_old['id'].astype(int).isin(new_ids)) & (df_old['sim_version'] == SIM_VERSION))
        df_all = pd.concat([df_old[keep_mask], df_new], ignore_index=True)
    else:
        df_all = df_new

    df_all = df_all.sort_values(['fired_at', 'id']).reset_index(drop=True)
    store.atomic_write(out_path, lambda t: df_all.to_parquet(t, index=False))

    new_wm = max(target_dates)
    if wm is None or new_wm > wm:
        write_watermark(watermark_path, new_wm)

    elapsed = round(time.monotonic() - t0, 3)
    print(f'Simulated {len(df_new)} fires across {len(target_dates)} sessions ({target_dates[0]}..{target_dates[-1]}) bands={bands_norm} in {elapsed}s; total stored={len(df_all)}; watermark={max(wm or "", new_wm)}')
    if print_globex_sample and globex_samples:
        print('5 hand-picked Globex fires (session mapping check):')
        for g in globex_samples:
            print(' ', json.dumps(g))

    return {
        'simulated_rows': len(df_new),
        'total_rows': len(df_all),
        'sessions': len(target_dates),
        'bands': bands_norm,
        'elapsed_s': elapsed,
        'watermark': max(wm or '', new_wm),
    }


LIVE_BAND_COLS = (
    ('delay_s_LIVE', 'float64', np.nan),
    ('filled_LIVE', 'boolean', pd.NA),
    ('fill_mode_LIVE', 'object', None),
    ('outcome_LIVE', 'object', None),
    ('dollars_LIVE', 'float64', np.nan),
    ('entry_LIVE', 'float64', np.nan),
    ('exit_LIVE', 'float64', np.nan),
    ('t_entry_LIVE', 'float64', np.nan),
    ('t_exit_LIVE', 'float64', np.nan),
    ('mae_pts_LIVE', 'float64', np.nan),
    ('mfe_pts_LIVE', 'float64', np.nan),
)


def backfill_live_band(
    fires_path,
    out_path,
    live_lag_path=None,
    log_look=True,
    now_utc_us=None,
    max_sessions=None,
    flush_every=1,
):
    """One-time resumable streaming back-fill of ONLY the LIVE band columns for existing rows lacking dollars_LIVE.

    Streams one session's ticks at a time (hr-028), touches ONLY *_LIVE columns (never *_R, *_S,
    simulated_at, or watermark), and atomically writes out_path every flush_every sessions so the run
    is safely resumable if interrupted.
    """
    t0 = time.monotonic()
    if not os.path.exists(out_path):
        raise RuntimeError(f'Outcomes parquet not found at {out_path}; run full simulation first.')
    if not os.path.exists(fires_path):
        raise RuntimeError(f'Fires parquet not found at {fires_path}.')

    df_out = pd.read_parquet(out_path)
    if len(df_out) == 0:
        print('No rows in outcomes parquet; nothing to backfill.')
        return {'backfilled_rows': 0, 'sessions': 0, 'elapsed_s': round(time.monotonic() - t0, 3)}

    bad_out = df_out[(df_out['session_date'] >= SEALED_START) & (df_out['session_date'] <= SEALED_END)]
    if len(bad_out) > 0:
        raise RuntimeError(f'Found {len(bad_out)} rows in sealed window {SEALED_START}..{SEALED_END}')

    fires = pd.read_parquet(fires_path)
    bad_fires = fires[(fires['session_date'] >= SEALED_START) & (fires['session_date'] <= SEALED_END)]
    if len(bad_fires) > 0:
        raise RuntimeError(f'Found {len(bad_fires)} fires in sealed window {SEALED_START}..{SEALED_END}')

    for col_name, dtype_name, fill_val in LIVE_BAND_COLS:
        if col_name not in df_out.columns:
            df_out[col_name] = pd.Series(fill_val, index=df_out.index, dtype=dtype_name)
        elif dtype_name == 'boolean' and df_out[col_name].dtype != pd.BooleanDtype():
            df_out[col_name] = df_out[col_name].astype('boolean')
        elif dtype_name == 'object' and df_out[col_name].dtype != object:
            df_out[col_name] = df_out[col_name].astype(object)

    missing_mask = (df_out['sim_version'] == SIM_VERSION) & df_out['dollars_LIVE'].isna()
    if not bool(missing_mask.any()):
        elapsed = round(time.monotonic() - t0, 3)
        print(f'Backfill LIVE: 0 rows missing dollars_LIVE across {len(df_out)} outcomes; elapsed={elapsed}s')
        return {'backfilled_rows': 0, 'sessions': 0, 'remaining_missing': 0, 'elapsed_s': elapsed}

    if now_utc_us is None:
        now_utc_us = int(time.time() * 1_000_000)

    cand_dates = sorted(df_out.loc[missing_mask, 'session_date'].dropna().astype(str).unique().tolist())
    target_dates = []
    skipped_unended = []
    skipped_no_ticks = []
    for d in cand_dates:
        if now_utc_us < store.session_close_utc_us(d):
            skipped_unended.append(d)
            continue
        tick_path = os.path.join(store.TICKS, 'NQ', f'{d}.parquet')
        if not os.path.exists(tick_path):
            skipped_no_ticks.append(d)
            continue
        target_dates.append(d)

    if max_sessions is not None and max_sessions > 0:
        target_dates = target_dates[:int(max_sessions)]

    if not target_dates:
        elapsed = round(time.monotonic() - t0, 3)
        print(f'Backfill LIVE: 0 eligible sessions with ticks (skipped_unended={skipped_unended}, skipped_no_ticks={len(skipped_no_ticks)}), elapsed={elapsed}s')
        return {'backfilled_rows': 0, 'sessions': 0, 'remaining_missing': int(missing_mask.sum()), 'elapsed_s': elapsed}

    live_lag, lag_cls = _load_live_lag_and_cls(df_out.loc[missing_mask, 'setup_type'].unique(), live_lag_path)

    if log_look:
        look_id = log_explore_look(f'{target_dates[0]}..{target_dates[-1]}')
        print(f'Logged look id={look_id} for LIVE backfill {target_dates[0]}..{target_dates[-1]}')

    fires_by_id = fires.drop_duplicates(subset=['id']).set_index('id')
    backfilled_rows = 0
    sessions_done = 0

    for idx_s, d in enumerate(target_dates, 1):
        s = store.load_session(d, 'NQ')
        if s is None or len(s) == 0:
            continue
        sec = s['sec'].values
        px = s['price'].values
        size = s['size'].values
        open_us = store.session_open_utc_us(d)
        sess_close_s = session_close_sec(d)

        row_idxs = df_out.index[missing_mask & (df_out['session_date'].astype(str) == d)].tolist()
        for row_idx in row_idxs:
            row = df_out.loc[row_idx]
            fid = int(row['id'])
            f_row = fires_by_id.loc[fid] if fid in fires_by_id.index else None
            c_lag = row['create_lag_min'] if pd.notna(row['create_lag_min']) else (f_row['create_lag_min'] if f_row is not None else np.nan)
            live_delay_s = _resolve_fire_live_delay(row['setup_type'], c_lag, lag_cls, live_lag)
            df_out.at[row_idx, 'delay_s_LIVE'] = live_delay_s

            valid_geom = bool(row['valid_geometry'])
            if not valid_geom:
                df_out.at[row_idx, 'filled_LIVE'] = False
                df_out.at[row_idx, 'fill_mode_LIVE'] = 'INVALID_GEOM'
                df_out.at[row_idx, 'outcome_LIVE'] = 'INVALID_GEOM'
                df_out.at[row_idx, 'dollars_LIVE'] = 0.0
                df_out.at[row_idx, 'entry_LIVE'] = np.nan
                df_out.at[row_idx, 'exit_LIVE'] = np.nan
                df_out.at[row_idx, 't_entry_LIVE'] = np.nan
                df_out.at[row_idx, 't_exit_LIVE'] = np.nan
                df_out.at[row_idx, 'mae_pts_LIVE'] = 0.0
                df_out.at[row_idx, 'mfe_pts_LIVE'] = 0.0
            else:
                if f_row is None:
                    raise RuntimeError(f'Missing geometry in {fires_path} for outcome id={fid} ({d})')
                t_dec = _ts_to_session_sec(row['fired_at'], open_us)
                t_exp = _ts_to_session_sec(row['expires_at'], open_us)
                rth = (str(row['session']) == 'RTH')
                t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(sess_close_s))
                side = 1 if int(f_row['is_long']) == 1 else -1
                exit_model = str(row['sim_exit_model']) if pd.notna(row['sim_exit_model']) else 'STOP_TARGET_EXPIRY'
                b_lo, b_hi = entry_bounds(row['setup_type'], f_row['entry_zone_low'], f_row['entry_zone_high'], f_row.get('wants_market_entry'))
                res = simulate_fire_by_model(
                    sec, px, size, t_dec, t_close, side,
                    b_lo, b_hi,
                    float(f_row['stop_level']), float(f_row['t1_level']),
                    live_band(live_delay_s), exit_model, rth=rth,
                    tell_exit_s=tell_exit_session_sec(f_row.get('tell_exit_at'), open_us),
                )
                df_out.at[row_idx, 'filled_LIVE'] = bool(res['filled'])
                df_out.at[row_idx, 'fill_mode_LIVE'] = res['fill_mode']
                df_out.at[row_idx, 'outcome_LIVE'] = res['outcome']
                df_out.at[row_idx, 'dollars_LIVE'] = float(res['dollars'])
                df_out.at[row_idx, 'entry_LIVE'] = float(res['entry']) if np.isfinite(res['entry']) else np.nan
                df_out.at[row_idx, 'exit_LIVE'] = float(res['exit']) if np.isfinite(res['exit']) else np.nan
                df_out.at[row_idx, 't_entry_LIVE'] = float(res['t_entry']) if np.isfinite(res['t_entry']) else np.nan
                df_out.at[row_idx, 't_exit_LIVE'] = float(res['t_exit']) if np.isfinite(res['t_exit']) else np.nan
                df_out.at[row_idx, 'mae_pts_LIVE'] = float(res['mae_pts'])
                df_out.at[row_idx, 'mfe_pts_LIVE'] = float(res['mfe_pts'])
            backfilled_rows += 1

        sessions_done += 1
        del s, sec, px, size
        if flush_every and (idx_s % flush_every == 0 or idx_s == len(target_dates)):
            if not bool(df_out['filled_LIVE'].isna().any()):
                df_out['filled_LIVE'] = df_out['filled_LIVE'].astype(bool)
            store.atomic_write(out_path, lambda t: df_out.to_parquet(t, index=False))

    remaining = int(((df_out['sim_version'] == SIM_VERSION) & df_out['dollars_LIVE'].isna()).sum())
    elapsed = round(time.monotonic() - t0, 3)
    print(f'Backfilled LIVE for {backfilled_rows} fires across {sessions_done} sessions ({target_dates[0]}..{target_dates[-1]}) in {elapsed}s; remaining_missing={remaining}')
    return {
        'backfilled_rows': backfilled_rows,
        'sessions': sessions_done,
        'remaining_missing': remaining,
        'total_rows': len(df_out),
        'elapsed_s': elapsed,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fires', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--watermark', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'watermark.txt'))
    ap.add_argument('--backfill-from', default=None)
    ap.add_argument('--backfill-band', default=None, help='One-time resumable streaming backfill of a single missing band (only LIVE supported)')
    ap.add_argument('--max-sessions', type=int, default=None, help='Optional session cap for --backfill-band')
    ap.add_argument('--bands', default='R,S,LIVE', help='Comma-separated bands to simulate (default: R,S,LIVE)')
    ap.add_argument('--live-lag', default=DEFAULT_LIVE_LAG, help='Path to live_lag.json when LIVE band is enabled')
    ap.add_argument('--no-log-look', action='store_true')
    ap.add_argument('--print-globex-sample', action='store_true')
    args = ap.parse_args()
    if args.backfill_band:
        if args.backfill_from is not None:
            raise ValueError('Cannot combine --backfill-band with --backfill-from')
        if parse_bands_arg(args.backfill_band) != ('LIVE',):
            raise ValueError(f'--backfill-band currently supports only LIVE, got {args.backfill_band!r}')
        backfill_live_band(
            fires_path=args.fires,
            out_path=args.out,
            live_lag_path=args.live_lag,
            log_look=not args.no_log_look,
            max_sessions=args.max_sessions,
        )
        return
    run_sim(
        fires_path=args.fires,
        out_path=args.out,
        watermark_path=args.watermark,
        backfill_from=args.backfill_from,
        log_look=not args.no_log_look,
        print_globex_sample=args.print_globex_sample,
        bands=args.bands,
        live_lag_path=args.live_lag,
    )


if __name__ == '__main__':
    main()
