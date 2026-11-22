"""EXPLORE entry-delay sensitivity sweep (15 / 45 / 60 / 75 / 90 / 120 s + LIVE band)
on the clean leaderboard population filtered to MARKET-entry setups (orderSweep.js wantsMarketEntry).

Logs look BEFORE reading any outcome rows via node scripts/msm/log_look.mjs
(family='fire_sim_delay_sensitivity_20261122', kind='EXPLORE', tests=0).
Streams session-by-session (hr-028), reuses fire_sim / fills / leaderboard / level_reportcard.
No rule is selected.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/delay_sensitivity.py
"""
import os
import sys
import json
import time
import argparse
import datetime
import subprocess
import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
FS_DIR = os.path.dirname(os.path.abspath(__file__))
for d in (MSM_DIR, FS_DIR):
    if d not in sys.path:
        sys.path.insert(0, d)

import store
from fills import Band, REALISTIC, live_band, resolve_live_delay
from fire_sim import session_close_sec
from simulate_fires import (
    SEALED_START, SEALED_END, _ts_to_session_sec,
    load_lag_classification, simulate_fire_by_model,
)
from leaderboard import load_clean_sim_data
from level_reportcard import day_block_ci80

DELAYS_S = (15, 45, 60, 75, 90, 120)
HIGHLIGHT_FAMILIES = (
    'STOP_SWEEP',
    'OPEN_DRIVE',
    'FAILED_SWEEP_REVERSAL',
    'VALUE_AREA_RESPONSIVE',
    'RTH_FLUSH',
    'GLOBEX_FLUSH',
)


def log_delay_explore_look(data_window):
    payload = {
        'family': 'fire_sim_delay_sensitivity_20261122',
        'dataWindow': data_window,
        'kind': 'EXPLORE',
        'tests': 0,
        'label': 'Entry delay sensitivity (15/45/60/75/90/120s + LIVE) on clean MARKET-entry setups',
        'script': 'scripts/fire_sim/delay_sensitivity.py',
    }
    r = subprocess.run(
        ['node', os.path.join(MSM_DIR, 'log_look.mjs'), json.dumps(payload)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'log_look failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def load_wants_market_entry_map(pairs):
    """Call server/services/sierraChart/orderSweep.js wantsMarketEntry for each unique (setup_type, session)."""
    uniq = sorted({(str(st), str(ses)) for st, ses in pairs})
    if not uniq:
        return {}
    js = (
        "import { wantsMarketEntry } from './server/services/sierraChart/orderSweep.js';"
        "const pairs = JSON.parse(process.argv[1]);"
        "const out = {};"
        "for (const [st, ses] of pairs) {"
        "  out[`${st}|${ses}`] = wantsMarketEntry({ setup_type: st, is_rth: ses === 'RTH' });"
        "}"
        "console.log(JSON.stringify(out));"
    )
    r = subprocess.run(
        ['node', '--input-type=module', '-e', js, json.dumps(uniq)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'wantsMarketEntry lookup failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def summarize_group(df_group, delay_cols, live_col='dollars_LIVE'):
    """Compute n, days, per-delay mean + 80% day-block CI + fill rate, LIVE band, and $/trade change per +15s."""
    n = int(len(df_group))
    days = int(df_group['session_date'].nunique()) if n > 0 else 0
    if n == 0:
        return {
            'n': 0, 'days': 0, 'thin': True,
            'delays': {}, 'live': None,
            'slope_per_15s': None, 'avg_step_15_to_120_per_15s': None, 'delta_live_vs_15': None,
        }

    delays_out = {}
    xs = []
    ys = []
    for d in DELAYS_S:
        col = delay_cols[d]
        fcol = f'filled_D{d}'
        vals = df_group[col].astype(float).values
        mean_v = round(float(np.mean(vals)), 2)
        ci80 = day_block_ci80(df_group, col=col)
        n_fill = int(df_group[fcol].sum())
        delays_out[str(d)] = {
            'mean': mean_v,
            'ci80': ci80,
            'n_filled': n_fill,
            'fill_rate': round(n_fill / n, 3),
        }
        xs.append(float(d))
        ys.append(float(np.mean(vals)))

    x_arr = np.array(xs, dtype=float)
    y_arr = np.array(ys, dtype=float)
    x_dev = x_arr - x_arr.mean()
    slope_per_s = float(np.sum(x_dev * (y_arr - y_arr.mean())) / np.sum(x_dev ** 2))
    slope_per_15s = round(slope_per_s * 15.0, 2)
    avg_step_15_to_120 = round((y_arr[-1] - y_arr[0]) / ((DELAYS_S[-1] - DELAYS_S[0]) / 15.0), 2)

    live_vals = df_group[live_col].astype(float).values
    live_mean = round(float(np.mean(live_vals)), 2)
    live_ci80 = day_block_ci80(df_group, col=live_col)
    live_fill = int(df_group['filled_LIVE'].sum())
    live_delays = df_group['delay_s_LIVE'].astype(float).values

    return {
        'n': n,
        'days': days,
        'thin': n < 20,
        'delays': delays_out,
        'live': {
            'mean': live_mean,
            'ci80': live_ci80,
            'n_filled': live_fill,
            'fill_rate': round(live_fill / n, 3),
            'delay_s_p50': round(float(np.median(live_delays)), 2),
            'delay_s_min': round(float(np.min(live_delays)), 2),
            'delay_s_max': round(float(np.max(live_delays)), 2),
        },
        'slope_per_15s': slope_per_15s,
        'avg_step_15_to_120_per_15s': avg_step_15_to_120,
        'delta_live_vs_15': round(float(np.mean(live_vals) - y_arr[0]), 2),
    }


def run_delay_sensitivity(sim_path, fires_path, live_lag_path, out_path, require_look=True):
    t0 = time.monotonic()

    # Outcome-blind pre-check of fires.parquet to determine dataWindow and assert no sealed rows
    fires_meta = pd.read_parquet(fires_path, columns=['id', 'session_date', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'expires_at', 'is_long'])
    bad_sealed = fires_meta[(fires_meta['session_date'] >= SEALED_START) & (fires_meta['session_date'] <= SEALED_END)]
    if len(bad_sealed) > 0:
        raise RuntimeError(f'Sealed window violation in {fires_path}: {len(bad_sealed)} rows')

    data_window = f"{fires_meta['session_date'].min()}..{fires_meta['session_date'].max()}"
    look_id = log_delay_explore_look(data_window) if require_look else None
    if look_id is not None:
        print(f'Logged EXPLORE look id={look_id} family=fire_sim_delay_sensitivity_20261122 window={data_window}')

    loaded = load_clean_sim_data(sim_path, fires_path=fires_path)
    sdf = loaded['simulable_df'].copy()
    bad_sim = sdf[(sdf['session_date'] >= SEALED_START) & (sdf['session_date'] <= SEALED_END)]
    if len(bad_sim) > 0:
        raise RuntimeError(f'Sealed window violation in {sim_path}: {len(bad_sim)} rows')

    mkt_map = load_wants_market_entry_map(zip(sdf['setup_type'], sdf['session']))
    sdf['wants_market_entry'] = [
        mkt_map[f'{st}|{ses}'] for st, ses in zip(sdf['setup_type'], sdf['session'])
    ]

    non_mkt_mm = sorted(sdf[(sdf['kind'] == 'MARKET_MECHANICS') & (~sdf['wants_market_entry'])]['mm_family'].dropna().unique().tolist())
    non_mkt_mm_counts = sdf[(sdf['kind'] == 'MARKET_MECHANICS') & (~sdf['wants_market_entry'])].groupby('mm_family').size().to_dict()

    mdf = sdf[sdf['wants_market_entry']].copy()
    geom_cols = [c for c in ('entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'expires_at', 'is_long') if c not in mdf.columns]
    if geom_cols:
        mdf = mdf.merge(
            fires_meta[['id', *geom_cols]],
            on='id', how='left', validate='one_to_one',
        )

    with open(live_lag_path) as f:
        live_lag = json.load(f)
    lag_cls = load_lag_classification(mdf['setup_type'].unique())

    delay_bands = {
        d: Band(f'D{d}', float(d), REALISTIC.slip_ticks_rth, REALISTIC.slip_ticks_gbx, REALISTIC.through_ticks)
        for d in DELAYS_S
    }

    sim_records = []
    max_d15_diff = 0.0
    for sess_date, g in mdf.groupby('session_date', sort=True):
        s = store.load_session(sess_date, 'NQ')
        if s is None or len(s) == 0:
            raise RuntimeError(f'Missing tick parquet for session {sess_date}')
        sec = s['sec'].values
        px = s['price'].values
        size = s['size'].values
        open_us = store.session_open_utc_us(sess_date)
        sess_close_s = session_close_sec(sess_date)

        for r in g.itertuples():
            t_dec = _ts_to_session_sec(r.fired_at, open_us)
            t_exp = _ts_to_session_sec(r.expires_at, open_us)
            rth = (str(r.session) == 'RTH')
            t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(sess_close_s))
            side = 1 if int(r.is_long) == 1 else -1
            exit_model = str(r.sim_exit_model)

            info = lag_cls[str(r.setup_type)]
            live_delay_s, used_fb = resolve_live_delay(info['family'], info['source'], live_lag)

            rec = {
                'id': int(r.id),
                'session_date': str(r.session_date),
                'session': str(r.session),
                'setup_type': str(r.setup_type),
                'kind': str(r.kind),
                'mm_family': str(r.mm_family) if pd.notna(r.mm_family) else None,
                'lag_family': info['family'],
                'lag_source': info['source'],
                'live_fallback': used_fb,
                'delay_s_LIVE': float(live_delay_s),
            }

            for d, band in delay_bands.items():
                res = simulate_fire_by_model(
                    sec, px, size, t_dec, t_close, side,
                    float(r.entry_zone_low), float(r.entry_zone_high),
                    float(r.stop_level), float(r.t1_level),
                    band, exit_model, rth=rth,
                )
                rec[f'dollars_D{d}'] = float(res['dollars'])
                rec[f'filled_D{d}'] = bool(res['filled'])

            if 'dollars_R' in mdf.columns and pd.notna(r.dollars_R):
                max_d15_diff = max(max_d15_diff, abs(rec['dollars_D15'] - float(r.dollars_R)))

            res_live = simulate_fire_by_model(
                sec, px, size, t_dec, t_close, side,
                float(r.entry_zone_low), float(r.entry_zone_high),
                float(r.stop_level), float(r.t1_level),
                live_band(live_delay_s), exit_model, rth=rth,
            )
            rec['dollars_LIVE'] = float(res_live['dollars'])
            rec['filled_LIVE'] = bool(res_live['filled'])
            sim_records.append(rec)

    if max_d15_diff > 1e-9:
        raise RuntimeError(f'D15 mismatch vs dollars_R: max_diff={max_d15_diff}')

    res_df = pd.DataFrame(sim_records)
    delay_cols = {d: f'dollars_D{d}' for d in DELAYS_S}

    mm_df = res_df[res_df['kind'] == 'MARKET_MECHANICS']
    lvl_df = res_df[res_df['kind'] == 'LEVEL']
    str_df = res_df[res_df['kind'] == 'STRUCTURE']

    by_mm_family = {}
    for fam, fg in mm_df.groupby('mm_family', sort=True):
        by_mm_family[str(fam)] = summarize_group(fg, delay_cols)

    # Sort MM families by n descending for readability
    by_mm_family_sorted = dict(sorted(by_mm_family.items(), key=lambda kv: (-kv[1]['n'], kv[0])))

    highlights = {}
    for fam in HIGHLIGHT_FAMILIES:
        if fam in by_mm_family:
            highlights[fam] = {'market_entry': True, **by_mm_family[fam]}
        else:
            highlights[fam] = {
                'market_entry': False,
                'excluded_limit_entry_n': int(non_mkt_mm_counts.get(fam, 0)),
                'note': 'Excluded by wantsMarketEntry filter (LIMIT entry, not MARKET entry).',
            }

    out = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'look': {
            'id': look_id,
            'family': 'fire_sim_delay_sensitivity_20261122',
            'kind': 'EXPLORE',
            'tests': 0,
            'dataWindow': data_window,
        },
        'population': {
            'clean_simulable_total': int(len(sdf)),
            'blind_masked': int(len(loaded['blind_df'])),
            'excluded_non_simulable': int(len(loaded['non_simulable_df'])),
            'market_entry_total': int(len(res_df)),
            'market_entry_by_kind': {
                'MARKET_MECHANICS': int(len(mm_df)),
                'LEVEL': int(len(lvl_df)),
                'STRUCTURE': int(len(str_df)),
            },
            'excluded_non_market_mm_families': {str(k): int(v) for k, v in non_mkt_mm_counts.items()},
            'session_min': str(res_df['session_date'].min()) if len(res_df) else None,
            'session_max': str(res_df['session_date'].max()) if len(res_df) else None,
            'd15_vs_dollars_R_max_abs_diff': round(max_d15_diff, 12),
        },
        'delays_s': list(DELAYS_S),
        'pooled': {
            'market_mechanics': summarize_group(mm_df, delay_cols),
            'all_market_entry': summarize_group(res_df, delay_cols),
            'level_market_entry': summarize_group(lvl_df, delay_cols),
            'structure_market_entry': summarize_group(str_df, delay_cols),
        },
        'highlights': highlights,
        'market_mechanics_families': by_mm_family_sorted,
        'elapsed_s': round(time.monotonic() - t0, 3),
    }

    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        store.atomic_write(out_path, lambda t: json.dump(out, open(t, 'w'), indent=2))
    print(f'Wrote {out_path} (n_mkt={len(res_df)}, n_mm={len(mm_df)}, d15_diff={max_d15_diff:.2e}, elapsed={out["elapsed_s"]}s)')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--live-lag', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'live_lag.json'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'delay_sensitivity.json'))
    ap.add_argument('--no-log-look', action='store_true')
    args = ap.parse_args()
    run_delay_sensitivity(
        sim_path=args.sim,
        fires_path=args.fires,
        live_lag_path=args.live_lag,
        out_path=args.out,
        require_look=not args.no_log_look,
    )


if __name__ == '__main__':
    main()
