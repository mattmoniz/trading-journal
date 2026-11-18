"""Outcome-blind, strictly causal key-level context builder for MARKET_MECHANICS fires.

Reuses the app's canonical level definitions and sources:
  - server/config/setupTypes.js (setupKind, classifyLevelFormation, MARKET_MECHANICS_PREFIXES)
  - server/config/setupDefinitions.js (LEVEL_FADE_DEFINITIONS, WINDOW_RULES, getLevelFadeDefinition)
  - scripts/compute_levels.js (level_prices conventions & PD/Pivot/Camarilla formulas)
  - server/services/detectionInputs.js (PD2_VAH/VAL & real-time OR/IB gating; never full-day RTH_VWAP)
  - server/services/globexFlushDetector.js (cv-015 >=/ASC weekend/holiday checkpoint lookup)
  - server/services/queries.js (cv-016 RTH-bars-inside-subquery convention)
  - scripts/backtest_confluence.js (computeVWAP typical-price cumulative formula)
  - scratch/msm/head3/features_head3_rth.parquet (causal prequential Head 1 forecast_range_pts)

NEVER reads fire_sim_outcomes.parquet or any outcome column (hr-020).
Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/level_context.py
"""
import os
import sys
import json
import math
import argparse
import subprocess
import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
if MSM_DIR not in sys.path:
    sys.path.insert(0, MSM_DIR)

import store

HELPER_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'level_defs_helper.mjs')
RTH_OPEN_S = float(store.RTH_OPEN_S)   # 55800 (09:30 ET)
RTH_CLOSE_S = float(store.RTH_CLOSE_S) # 79200 (16:00 ET)

FORBIDDEN_OUTCOME_COLS = {
    'actual_pnl', 'actual_outcome', 'resolution', 'resolution_method', 'resolved_at',
    'resolution_bar_time', 'replay_resolution', 'price_at_resolution',
    'mae_points', 'mfe_points', 'bars_to_resolution', 'broker_pnl', 'pnl_source',
    'filled_R', 'outcome_R', 'dollars_R', 'entry_R', 'exit_R', 't_entry_R', 't_exit_R',
    'mae_pts_R', 'mfe_pts_R', 'filled_S', 'outcome_S', 'dollars_S', 'entry_S', 'exit_S',
    't_entry_S', 't_exit_S', 'mae_pts_S', 'mfe_pts_S',
}

# Levels whose value in level_prices is same-day-forming, overnight-forming, or full-day RTH VWAP
# and therefore MUST NOT be read statically from level_prices before their causal completion time.
DYNAMIC_OR_SAME_DAY_LEVELS = {
    'RTH_VWAP', 'DAILY_OPEN', 'ONH', 'ONL',
    'OR5_HIGH', 'OR5_LOW', 'OR5_MID',
    'OR10_HIGH', 'OR10_LOW', 'OR10_MID',
    'OR15_HIGH', 'OR15_LOW', 'OR15_MID',
    'OR30_HIGH', 'OR30_LOW', 'OR30_MID',
    'IB_HIGH', 'IB_LOW', 'IB_MID',
}

SAME_DAY_FORMATION_WINDOWS = [
    ('OR5', 56100.0),   # 09:35 ET (formationGate 575)
    ('OR10', 56400.0),  # 09:40 ET (formationGate 580)
    ('OR15', 56700.0),  # 09:45 ET (formationGate 585)
    ('OR30', 57600.0),  # 10:00 ET (formationGate 600)
    ('IB', 59400.0),    # 10:30 ET (formationGate 630)
]


def load_app_level_defs():
    """Load canonical LEVEL_FADE_DEFINITIONS + formation metadata from setupDefinitions.js/setupTypes.js."""
    r = subprocess.run(['node', HELPER_JS, '--defs'], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'level_defs_helper --defs failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def classify_setup_types(setup_types):
    """Classify setup_type strings via server/config/setupTypes.js setupKind & MARKET_MECHANICS_PREFIXES."""
    uniq = sorted({str(s) for s in setup_types if pd.notna(s)})
    if not uniq:
        return {}
    r = subprocess.run(['node', HELPER_JS, '--classify', json.dumps(uniq)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'level_defs_helper --classify failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def load_db_tables(min_date='2026-01-01'):
    """Load read-only level_prices, developing_value_log, acd_daily_log from PostgreSQL."""
    import psycopg2
    conn = psycopg2.connect(
        host=os.environ.get('PGHOST', 'localhost'),
        port=int(os.environ.get('PGPORT', 5432)),
        dbname=os.environ.get('PGDATABASE', 'trading_journal'),
        user=os.environ.get('PGUSER', 'gemini_readonly'),
        password=os.environ.get('PGPASSWORD', 'gemini_ro_2026'),
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT trade_date::text, level_name, price::float, category
                   FROM level_prices
                   WHERE trade_date >= %s AND price IS NOT NULL
                   ORDER BY trade_date, level_name""",
                (min_date,),
            )
            lp_df = pd.DataFrame(cur.fetchall(), columns=['trade_date', 'level_name', 'price', 'category'])

            cur.execute(
                """SELECT trade_date::text, poc::float, vah::float, val::float,
                          session_high::float, session_low::float, session_close::float
                   FROM developing_value_log
                   WHERE trade_date >= %s
                   ORDER BY trade_date""",
                (min_date,),
            )
            dvl_df = pd.DataFrame(
                cur.fetchall(),
                columns=['trade_date', 'poc', 'vah', 'val', 'session_high', 'session_low', 'session_close'],
            )

            cur.execute(
                """SELECT trade_date::text, or_high::float, or_low::float
                   FROM acd_daily_log
                   WHERE trade_date >= %s AND or_high IS NOT NULL AND or_low IS NOT NULL
                   ORDER BY trade_date""",
                (min_date,),
            )
            acd_df = pd.DataFrame(cur.fetchall(), columns=['trade_date', 'or_high', 'or_low'])
    finally:
        conn.close()
    return lp_df, dvl_df, acd_df


def compute_atr60_scales(minutes_df):
    """Causal 20-session rolling 60-min bar-window range (separate RTH / Globex) and full RTH ATR20.
    Strictly shifted by 1 session (uses only dates < session_date, zero lookahead).
    """
    if minutes_df is None or len(minutes_df) == 0:
        return {}, {}, {}
    mn = minutes_df[['date', 'sec', 'h', 'l']].copy()
    mn['bucket60'] = (mn['sec'] // 3600).astype(np.int64)
    mn['is_rth'] = (mn['sec'] >= RTH_OPEN_S) & (mn['sec'] < RTH_CLOSE_S)
    b = mn.groupby(['date', 'is_rth', 'bucket60'], sort=True).agg(
        h=('h', 'max'), l=('l', 'min'), n=('h', 'size'),
    ).reset_index()
    b = b[b['n'] >= 20]
    b['rng60'] = b['h'] - b['l']
    daily60 = b.groupby(['date', 'is_rth'])['rng60'].mean().unstack('is_rth')
    all_dates = sorted(mn['date'].unique())
    daily60 = daily60.reindex(all_dates)

    rth_atr60 = daily60[True].ffill().shift(1).rolling(20, min_periods=3).mean() if True in daily60.columns else pd.Series(dtype=float)
    gbx_atr60 = daily60[False].ffill().shift(1).rolling(20, min_periods=3).mean() if False in daily60.columns else pd.Series(dtype=float)

    rth_full = mn[mn['is_rth']].groupby('date').agg(h=('h', 'max'), l=('l', 'min'))
    rth_full['rng'] = rth_full['h'] - rth_full['l']
    atr20_rth = rth_full['rng'].reindex(all_dates).ffill().shift(1).rolling(20, min_periods=3).mean()

    return (
        {d: float(v) for d, v in rth_atr60.dropna().items()},
        {d: float(v) for d, v in gbx_atr60.dropna().items()},
        {d: float(v) for d, v in atr20_rth.dropna().items()},
    )


def _round_tick(x):
    return round(float(x) * 4.0) / 4.0


def _reconstruct_prior_levels_causal(d_sess, dvl_df, acd_df, rth_mn_by_date):
    """Causal reconstruction of prior-period levels strictly from dates < d_sess when level_prices lacks d_sess."""
    out = {}
    dvl_prior = dvl_df[dvl_df['trade_date'] < d_sess] if len(dvl_df) else dvl_df
    if len(dvl_prior) > 0:
        pd_row = dvl_prior.iloc[-1]
        for k, col in [('PD_VAH', 'vah'), ('PD_VAL', 'val'), ('PD_POC', 'poc'),
                       ('PD_HIGH', 'session_high'), ('PD_LOW', 'session_low'), ('PD_CLOSE', 'session_close')]:
            v = pd_row[col]
            if pd.notna(v):
                out[k] = (float(v), 'PRIOR_DAY')
        h, l, c = pd_row['session_high'], pd_row['session_low'], pd_row['session_close']
        if pd.notna(h) and pd.notna(l):
            out['PD_SESSION_MID'] = ((float(h) + float(l)) / 2.0, 'PRIOR_DAY')
        if pd.notna(h) and pd.notna(l) and pd.notna(c):
            h, l, c = float(h), float(l), float(c)
            piv = (h + l + c) / 3.0
            rng = h - l
            out['FLOOR_PIVOT'] = (_round_tick(piv), 'PIVOT')
            out['FLOOR_R1'] = (_round_tick(2 * piv - l), 'PIVOT')
            out['FLOOR_R2'] = (_round_tick(piv + rng), 'PIVOT')
            out['FLOOR_R3'] = (_round_tick(h + 2 * (piv - l)), 'PIVOT')
            out['FLOOR_S1'] = (_round_tick(2 * piv - h), 'PIVOT')
            out['FLOOR_S2'] = (_round_tick(piv - rng), 'PIVOT')
            out['FLOOR_S3'] = (_round_tick(l - 2 * (h - piv)), 'PIVOT')
            cam = rng * 1.1
            out['CAM_R1'] = (_round_tick(c + cam / 12.0), 'CAMARILLA')
            out['CAM_R2'] = (_round_tick(c + cam / 6.0), 'CAMARILLA')
            out['CAM_R3'] = (_round_tick(c + cam / 4.0), 'CAMARILLA')
            out['CAM_R4'] = (_round_tick(c + cam / 2.0), 'CAMARILLA')
            out['CAM_S1'] = (_round_tick(c - cam / 12.0), 'CAMARILLA')
            out['CAM_S2'] = (_round_tick(c - cam / 6.0), 'CAMARILLA')
            out['CAM_S3'] = (_round_tick(c - cam / 4.0), 'CAMARILLA')
            out['CAM_S4'] = (_round_tick(c - cam / 2.0), 'CAMARILLA')

    acd_prior = acd_df[acd_df['trade_date'] < d_sess] if len(acd_df) else acd_df
    if len(acd_prior) > 0:
        last_or = acd_prior.iloc[-1]
        out['PD_OR_MID'] = ((float(last_or['or_high']) + float(last_or['or_low'])) / 2.0, 'PRIOR')
        last5 = acd_prior.tail(5)
        out['5D_OR_MID'] = ((float(last5['or_high'].max()) + float(last5['or_low'].min())) / 2.0, 'CURRENT')

    # Prior-day IB & 10D IB mid strictly from dates < d_sess that actually have RTH bars (cv-016)
    prior_rth_dates = sorted(d for d in rth_mn_by_date.keys() if d < d_sess)
    if prior_rth_dates:
        last_d = prior_rth_dates[-1]
        ib_bars = rth_mn_by_date[last_d]
        ib_bars = ib_bars[ib_bars['sec'] < RTH_OPEN_S + 3600.0]
        if len(ib_bars) > 0:
            ibh, ibl = float(ib_bars['h'].max()), float(ib_bars['l'].min())
            out['PD_IB_HIGH'] = (ibh, 'PRIOR_DAY')
            out['PD_IB_LOW'] = (ibl, 'PRIOR_DAY')
            out['PD_IB_MID'] = ((ibh + ibl) / 2.0, 'PRIOR_DAY')
        ib_mids = []
        for pd_d in prior_rth_dates[-10:]:
            b = rth_mn_by_date[pd_d]
            b = b[b['sec'] < RTH_OPEN_S + 1800.0]
            if len(b) > 0:
                ib_mids.append((float(b['h'].max()) + float(b['l'].min())) / 2.0)
        if len(ib_mids) >= 5:
            out['10D_IB_MID'] = (float(np.mean(ib_mids)), 'CURRENT')

        # Prior week H/L/Pivots (Mon-Fri week before d_sess's week)
        dt = pd.Timestamp(d_sess)
        mon = dt - pd.Timedelta(days=dt.dayofweek)
        pw_mon = (mon - pd.Timedelta(days=7)).strftime('%Y-%m-%d')
        pw_fri = (mon - pd.Timedelta(days=3)).strftime('%Y-%m-%d')
        pw_days = [d for d in prior_rth_dates if pw_mon <= d <= pw_fri]
        if pw_days:
            pw_frames = [rth_mn_by_date[d] for d in pw_days]
            pw_h = max(float(x['h'].max()) for x in pw_frames)
            pw_l = min(float(x['l'].min()) for x in pw_frames)
            pw_c = float(pw_frames[-1]['c'].iloc[-1])
            out['PW_HIGH'] = (pw_h, 'WEEKLY')
            out['PW_LOW'] = (pw_l, 'WEEKLY')
            out['PW_MID'] = ((pw_h + pw_l) / 2.0, 'WEEKLY')
            wpp = (pw_h + pw_l + pw_c) / 3.0
            wr = pw_h - pw_l
            out['WPP'] = (_round_tick(wpp), 'WEEKLY_PIVOT')
            out['WR1'] = (_round_tick(2 * wpp - pw_l), 'WEEKLY_PIVOT')
            out['WR2'] = (_round_tick(wpp + wr), 'WEEKLY_PIVOT')
            out['WS1'] = (_round_tick(2 * wpp - pw_h), 'WEEKLY_PIVOT')
            out['WS2'] = (_round_tick(wpp - wr), 'WEEKLY_PIVOT')

        # Prior month H/L/Pivots
        pm_end = dt.replace(day=1) - pd.Timedelta(days=1)
        pm_start = pm_end.replace(day=1)
        pm_days = [d for d in prior_rth_dates if pm_start.strftime('%Y-%m-%d') <= d <= pm_end.strftime('%Y-%m-%d')]
        if pm_days:
            pm_frames = [rth_mn_by_date[d] for d in pm_days]
            pm_h = max(float(x['h'].max()) for x in pm_frames)
            pm_l = min(float(x['l'].min()) for x in pm_frames)
            pm_c = float(pm_frames[-1]['c'].iloc[-1])
            out['PM_HIGH'] = (pm_h, 'MONTHLY')
            out['PM_LOW'] = (pm_l, 'MONTHLY')
            mpp = (pm_h + pm_l + pm_c) / 3.0
            mr = pm_h - pm_l
            out['MPP'] = (_round_tick(mpp), 'MONTHLY_PIVOT')
            out['MR1'] = (_round_tick(2 * mpp - pm_l), 'MONTHLY_PIVOT')
            out['MR2'] = (_round_tick(mpp + mr), 'MONTHLY_PIVOT')
            out['MS1'] = (_round_tick(2 * mpp - pm_h), 'MONTHLY_PIVOT')
            out['MS2'] = (_round_tick(mpp - mr), 'MONTHLY_PIVOT')

    return out


def build_session_static_levels(d_sess, lp_by_date, lp_dates_sorted, dvl_df, acd_df, rth_mn_by_date):
    """Return dict {level_name: (price, category)} of prior-period static levels known for session d_sess.
    Follows cv-015 (>=/ASC only across weekend/holiday closures with no RTH session in between;
    never jumps forward past an intervening RTH session, reconstructing causally instead).
    """
    static = {}
    chosen_lp = None
    if d_sess in lp_by_date:
        chosen_lp = lp_by_date[d_sess]
    else:
        # cv-015: search >= d_sess ASC only if no completed RTH session lies strictly in [d_sess, next_lp_date)
        next_dates = [d for d in lp_dates_sorted if d >= d_sess]
        if next_dates:
            cand_d = next_dates[0]
            intervening_rth = [d for d in rth_mn_by_date.keys() if d_sess <= d < cand_d]
            if len(dvl_df):
                intervening_dvl = dvl_df[(dvl_df['trade_date'] >= d_sess) & (dvl_df['trade_date'] < cand_d)]
                has_intervening = len(intervening_rth) > 0 or len(intervening_dvl) > 0
            else:
                has_intervening = len(intervening_rth) > 0
            if not has_intervening:
                chosen_lp = lp_by_date[cand_d]

    if chosen_lp is not None:
        for name, (price, cat) in chosen_lp.items():
            if name not in DYNAMIC_OR_SAME_DAY_LEVELS and np.isfinite(price):
                static[name] = (float(price), cat)
    else:
        static.update(_reconstruct_prior_levels_causal(d_sess, dvl_df, acd_df, rth_mn_by_date))

    # Add PD2_VAH / PD2_VAL from developing_value_log (detectionInputs.js:101-108), strictly < d_sess
    if len(dvl_df):
        dvl_prior = dvl_df[dvl_df['trade_date'] < d_sess]
        if len(dvl_prior) >= 2:
            r2 = dvl_prior.iloc[-2]
            if pd.notna(r2['vah']) and 'PD2_VAH' not in static:
                static['PD2_VAH'] = (float(r2['vah']), 'PRIOR_DAY_2')
            if pd.notna(r2['val']) and 'PD2_VAL' not in static:
                static['PD2_VAL'] = (float(r2['val']), 'PRIOR_DAY_2')

    # Determine if d_sess is the first RTH trading day of its calendar month (for MONTHLY_OPEN causality)
    ym = d_sess[:7]
    prior_rth_in_month = any(d.startswith(ym) and d < d_sess for d in rth_mn_by_date.keys())
    if not prior_rth_in_month and len(dvl_df):
        prior_rth_in_month = bool(((dvl_df['trade_date'].str.startswith(ym)) & (dvl_df['trade_date'] < d_sess)).any())
    is_first_rth_of_month = not prior_rth_in_month

    return static, chosen_lp, is_first_rth_of_month


def active_levels_at_time(d_sess, t_sec, static_levels, lp_raw, is_first_rth_of_month, mn_sess):
    """Return dict {level_name: (price, category)} of ALL key levels causally known before t_sec.
    1-minute bars are stamped at start `sec` and usable iff sec + 60 <= t_sec (cv-118).
    """
    active = {}
    for name, (price, cat) in static_levels.items():
        if name == 'WEEKLY_OPEN' and t_sec < 60.0:
            continue
        if name == 'MONTHLY_OPEN' and is_first_rth_of_month and t_sec < RTH_OPEN_S + 60.0:
            continue
        active[name] = (price, cat)

    if mn_sess is not None and len(mn_sess) > 0:
        closed = mn_sess[mn_sess['sec'] + 60.0 <= t_sec]
    else:
        closed = None

    # Overnight range (ONH/ONL): finalized at 09:30 ET (t_sec >= RTH_OPEN_S = 55800) per setupDefinitions.js:41
    if t_sec >= RTH_OPEN_S:
        if lp_raw is not None and 'ONH' in lp_raw and 'ONL' in lp_raw:
            active['ONH'] = (float(lp_raw['ONH'][0]), 'OVERNIGHT')
            active['ONL'] = (float(lp_raw['ONL'][0]), 'OVERNIGHT')
        elif closed is not None:
            on_bars = closed[closed['sec'] < RTH_OPEN_S]
            if len(on_bars) > 0:
                active['ONH'] = (float(on_bars['h'].max()), 'OVERNIGHT')
                active['ONL'] = (float(on_bars['l'].min()), 'OVERNIGHT')

    # Same-day RTH levels (DAILY_OPEN, OR5/10/15/30, IB, developing RTH_VWAP)
    if t_sec >= RTH_OPEN_S + 60.0:
        rth_closed = closed[closed['sec'] >= RTH_OPEN_S] if closed is not None else None
        if rth_closed is not None and len(rth_closed) > 0:
            open_bar = rth_closed[rth_closed['sec'] == RTH_OPEN_S]
            if len(open_bar) > 0:
                active['DAILY_OPEN'] = (float(open_bar['o'].iloc[0]), 'OPENS')
            elif lp_raw is not None and 'DAILY_OPEN' in lp_raw:
                active['DAILY_OPEN'] = (float(lp_raw['DAILY_OPEN'][0]), 'OPENS')

            if is_first_rth_of_month and 'MONTHLY_OPEN' not in active and 'DAILY_OPEN' in active:
                active['MONTHLY_OPEN'] = (active['DAILY_OPEN'][0], 'OPENS')

            for prefix, gate_sec in SAME_DAY_FORMATION_WINDOWS:
                if t_sec >= gate_sec:
                    win = rth_closed[rth_closed['sec'] < gate_sec]
                    if len(win) > 0:
                        hi, lo = float(win['h'].max()), float(win['l'].min())
                        active[f'{prefix}_HIGH'] = (hi, 'CURRENT')
                        active[f'{prefix}_LOW'] = (lo, 'CURRENT')
                        active[f'{prefix}_MID'] = ((hi + lo) / 2.0, 'CURRENT')

            # Developing RTH VWAP (computeVWAP typical price, scripts/backtest_confluence.js:185)
            vol = rth_closed['v'].astype(float).values
            tot_v = float(np.sum(vol))
            if tot_v > 0:
                tp = (rth_closed['h'].astype(float).values + rth_closed['l'].astype(float).values + rth_closed['c'].astype(float).values) / 3.0
                active['RTH_VWAP'] = (float(np.sum(tp * vol) / tot_v), 'VWAP')
        elif lp_raw is not None:
            # Fallback if session minutes are unavailable (e.g., partial live day)
            if 'DAILY_OPEN' in lp_raw:
                active['DAILY_OPEN'] = (float(lp_raw['DAILY_OPEN'][0]), 'OPENS')
            for prefix, gate_sec in SAME_DAY_FORMATION_WINDOWS:
                if t_sec >= gate_sec:
                    for suf in ('HIGH', 'LOW', 'MID'):
                        k = f'{prefix}_{suf}'
                        if k in lp_raw:
                            active[k] = (float(lp_raw[k][0]), 'CURRENT')

    # Developing 24hr/Globex VWAP during Globex (0 <= sec, sec + 60 <= t_sec < RTH_OPEN_S)
    if 60.0 <= t_sec < RTH_OPEN_S and closed is not None and len(closed) > 0:
        gbx_closed = closed[closed['sec'] >= 0.0]
        if len(gbx_closed) > 0:
            vol = gbx_closed['v'].astype(float).values
            tot_v = float(np.sum(vol))
            if tot_v > 0:
                tp = (gbx_closed['h'].astype(float).values + gbx_closed['l'].astype(float).values + gbx_closed['c'].astype(float).values) / 3.0
                active['GLOBEX_VWAP'] = (float(np.sum(tp * vol) / tot_v), 'VWAP')

    return active


def _ref_price(row):
    pad = row['price_at_detection'] if 'price_at_detection' in row else np.nan
    if pd.notna(pad) and np.isfinite(float(pad)):
        return float(pad)
    lo, hi = row['entry_zone_low'], row['entry_zone_high']
    if pd.notna(lo) and pd.notna(hi) and np.isfinite(float(lo)) and np.isfinite(float(hi)):
        return 0.5 * (float(lo) + float(hi))
    return np.nan


def _formation_of(level_name, level_defs):
    info = (level_defs.get('levels') or {}).get(level_name)
    if info:
        return info.get('formationClass') or 'OTHER'
    return 'PRIOR_DAY_OR_DEVELOPING'


def compute_level_context(fires_df, minutes_df, lp_df, dvl_df, acd_df, h3_df, level_defs, cls_map):
    """Pure causal computation of level context for all MARKET_MECHANICS fires in fires_df."""
    bad_in = FORBIDDEN_OUTCOME_COLS & set(fires_df.columns)
    assert not bad_in, f'Outcome-blindness violated on input fires_df: {sorted(bad_in)}'

    work = fires_df.copy()
    work['kind_live'] = work['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('kind', 'OTHER'))
    work['mm_family'] = work['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('mm_family'))

    mm = work[work['kind_live'] == 'MARKET_MECHANICS'].copy()
    lvl_fires = work[work['kind_live'] == 'LEVEL'].copy()

    # Precompute LEVEL-kind fire lookup arrays (causal: created_at <= mm_fired_at, fired_at in [t-30m, t))
    if len(lvl_fires) > 0:
        lvl_fires = lvl_fires.copy()
        lvl_fires['fired_ts'] = pd.to_datetime(lvl_fires['fired_at'], format='mixed')
        lag_min = pd.to_numeric(lvl_fires['create_lag_min'], errors='coerce').fillna(0.0).clip(lower=0.0)
        lvl_fires['created_ts'] = lvl_fires['fired_ts'] + pd.to_timedelta(lag_min, unit='m')
        lvl_fires['ref_px'] = [
            _ref_price({'price_at_detection': p, 'entry_zone_low': lo, 'entry_zone_high': hi})
            for p, lo, hi in zip(lvl_fires['price_at_detection'], lvl_fires['entry_zone_low'], lvl_fires['entry_zone_high'])
        ]
        lvl_fires = lvl_fires.dropna(subset=['ref_px', 'direction']).sort_values('fired_ts').reset_index(drop=True)
        lvl_fired_ns = lvl_fires['fired_ts'].values.astype('datetime64[s]').astype(np.int64)
        lvl_created_ns = lvl_fires['created_ts'].values.astype('datetime64[s]').astype(np.int64)
        lvl_px = lvl_fires['ref_px'].values.astype(float)
        lvl_dir = lvl_fires['direction'].astype(str).values
        lvl_id = lvl_fires['id'].values.astype(np.int64)
        lvl_st = lvl_fires['setup_type'].astype(str).values
    else:
        lvl_fired_ns = np.empty(0, dtype=np.int64)
        lvl_created_ns = np.empty(0, dtype=np.int64)
        lvl_px = np.empty(0, dtype=float)
        lvl_dir = np.empty(0, dtype=object)
        lvl_id = np.empty(0, dtype=np.int64)
        lvl_st = np.empty(0, dtype=object)

    # Index Head 1 causal forecast_range_pts by fire id (and check date matches session_date)
    h1_map = {}
    if h3_df is not None and len(h3_df) > 0:
        for r in h3_df[['id', 'date', 'forecast_range_pts']].dropna().itertuples():
            if np.isfinite(r.forecast_range_pts) and r.forecast_range_pts > 0:
                h1_map[int(r.id)] = (str(r.date), float(r.forecast_range_pts))

    # Index level_prices and minutes
    lp_by_date = {}
    if lp_df is not None and len(lp_df) > 0:
        for d, g in lp_df.groupby('trade_date', sort=True):
            lp_by_date[str(d)] = {str(r.level_name): (float(r.price), str(r.category)) for r in g.itertuples() if pd.notna(r.price)}
    lp_dates_sorted = sorted(lp_by_date.keys())

    mn_by_date = {}
    rth_mn_by_date = {}
    if minutes_df is not None and len(minutes_df) > 0:
        for d, g in minutes_df.groupby('date', sort=True):
            gs = g.sort_values('sec')
            mn_by_date[str(d)] = gs
            rth_part = gs[(gs['sec'] >= RTH_OPEN_S) & (gs['sec'] < RTH_CLOSE_S)]
            if len(rth_part) > 0:
                rth_mn_by_date[str(d)] = rth_part

    rth_atr60, gbx_atr60, atr20_rth = compute_atr60_scales(minutes_df)
    fallback_rth_atr60 = float(np.median(list(rth_atr60.values()))) if rth_atr60 else 150.0
    fallback_gbx_atr60 = float(np.median(list(gbx_atr60.values()))) if gbx_atr60 else 90.0

    # Cache static levels per session_date
    static_cache = {}
    out_rows = []

    for row in mm.itertuples():
        fid = int(row.id)
        d_sess = str(row.session_date)
        fired_at = str(row.fired_at)
        session = str(row.session)
        direction = str(row.direction) if pd.notna(row.direction) else None
        dir_sign = 1.0 if direction == 'LONG' else (-1.0 if direction == 'SHORT' else np.nan)

        ref_px = _ref_price({'price_at_detection': row.price_at_detection, 'entry_zone_low': row.entry_zone_low, 'entry_zone_high': row.entry_zone_high})

        # Causal scale: Head 1 forecast_range_pts if causally present, else causal 20-day rolling 60m ATR
        h1_hit = h1_map.get(fid)
        if h1_hit is not None and h1_hit[0] == d_sess:
            scale_pts = h1_hit[1]
            scale_src = 'HEAD1_FORECAST'
        elif session == 'RTH':
            if d_sess in rth_atr60:
                scale_pts = rth_atr60[d_sess]
                scale_src = 'ATR60_RTH_20D'
            elif d_sess in atr20_rth:
                scale_pts = 0.35 * atr20_rth[d_sess]
                scale_src = 'ATR20_SCALED_FALLBACK'
            else:
                # For a date beyond minutes_df max (e.g. today's open), use latest strictly < d_sess
                prior_keys = [k for k in rth_atr60.keys() if k < d_sess]
                scale_pts = rth_atr60[max(prior_keys)] if prior_keys else fallback_rth_atr60
                scale_src = 'ATR60_RTH_20D'
        else:
            if d_sess in gbx_atr60:
                scale_pts = gbx_atr60[d_sess]
                scale_src = 'ATR60_GBX_20D'
            else:
                prior_keys = [k for k in gbx_atr60.keys() if k < d_sess]
                scale_pts = gbx_atr60[max(prior_keys)] if prior_keys else fallback_gbx_atr60
                scale_src = 'ATR60_GBX_20D'

        if d_sess not in static_cache:
            static_cache[d_sess] = build_session_static_levels(d_sess, lp_by_date, lp_dates_sorted, dvl_df, acd_df, rth_mn_by_date)
        static_lvls, lp_raw, is_first_rth_of_month = static_cache[d_sess]

        open18 = pd.Timestamp(d_sess) - pd.Timedelta(hours=6)
        t_sec = float((pd.Timestamp(fired_at) - open18).total_seconds())
        active_lvls = active_levels_at_time(d_sess, t_sec, static_lvls, lp_raw, is_first_rth_of_month, mn_by_date.get(d_sess))

        if active_lvls and np.isfinite(ref_px) and np.isfinite(scale_pts) and scale_pts > 0:
            items = sorted(active_lvls.items(), key=lambda kv: (abs(ref_px - kv[1][0]), kv[0]))
            n_name, (n_price, n_cat) = items[0]
            sdist_pts = ref_px - n_price
            sdist_rng = sdist_pts / scale_pts
            adist_pts = abs(sdist_pts)
            adist_rng = adist_pts / scale_pts
            if adist_rng <= 0.1:
                prox = 'AT_LEVEL'
            elif adist_rng <= 0.3:
                prox = 'NEAR'
            else:
                prox = 'OPEN'

            if np.isfinite(dir_sign):
                toward_pts = dir_sign * (n_price - ref_px)
                toward_rng = toward_pts / scale_pts
                side = 'TOWARD' if toward_pts > 0 else ('AWAY' if toward_pts < 0 else 'AT')
            else:
                toward_rng = np.nan
                side = None

            conf_names = sorted(k for k, (p, _) in active_lvls.items() if abs(ref_px - p) <= 0.1 * scale_pts)
            conf_cnt = len(conf_names)
            conf_bucket = '0' if conf_cnt == 0 else ('1' if conf_cnt == 1 else '2+')
            n_form = _formation_of(n_name, level_defs)
            found = True
        else:
            found = False
            n_name, n_price, n_cat, n_form = None, np.nan, None, None
            sdist_pts, sdist_rng, adist_pts, adist_rng = np.nan, np.nan, np.nan, np.nan
            prox, side, toward_rng = 'NONE', None, np.nan
            conf_cnt, conf_bucket, conf_names = 0, '0', []

        # Prior 30-min LEVEL-kind fire within 0.1 x range (strictly causal: fired < t_mm and created <= t_mm)
        prior_cnt = 0
        prior_agree = 'NONE'
        prior_setup = None
        prior_lag = np.nan
        if len(lvl_fired_ns) > 0 and np.isfinite(ref_px) and np.isfinite(scale_pts) and scale_pts > 0:
            t_mm_s = int(pd.Timestamp(fired_at).as_unit('s').timestamp())
            lo_idx = int(np.searchsorted(lvl_fired_ns, t_mm_s - 1800, side='left'))
            hi_idx = int(np.searchsorted(lvl_fired_ns, t_mm_s, side='left'))
            if hi_idx > lo_idx:
                best_j = None
                best_key = None
                max_dist = 0.1 * scale_pts
                for j in range(lo_idx, hi_idx):
                    if lvl_id[j] == fid:
                        continue
                    if lvl_created_ns[j] > t_mm_s:
                        continue
                    d_px = abs(lvl_px[j] - ref_px)
                    if d_px <= max_dist:
                        prior_cnt += 1
                        key = (int(lvl_fired_ns[j]), -d_px, int(lvl_id[j]))
                        if best_key is None or key > best_key:
                            best_key = key
                            best_j = j
                if best_j is not None:
                    prior_setup = str(lvl_st[best_j])
                    prior_lag = round((t_mm_s - int(lvl_fired_ns[best_j])) / 60.0, 2)
                    if direction in ('LONG', 'SHORT'):
                        prior_agree = 'YES' if lvl_dir[best_j] == direction else 'NO'

        out_rows.append({
            'id': fid,
            'trade_date': str(row.trade_date),
            'session_date': d_sess,
            'fired_at': fired_at,
            'setup_type': str(row.setup_type),
            'mm_family': str(row.mm_family or row.setup_type),
            'session': session,
            'direction': direction,
            'ref_price': ref_px,
            'range_scale_pts': round(float(scale_pts), 4) if np.isfinite(scale_pts) else np.nan,
            'range_scale_source': scale_src,
            'level_found': bool(found),
            'n_active_levels': int(len(active_lvls)),
            'nearest_level_name': n_name,
            'nearest_level_price': n_price,
            'nearest_level_formation': n_form,
            'nearest_level_category': n_cat,
            'signed_dist_pts': round(float(sdist_pts), 4) if np.isfinite(sdist_pts) else np.nan,
            'signed_dist_range': round(float(sdist_rng), 6) if np.isfinite(sdist_rng) else np.nan,
            'abs_dist_pts': round(float(adist_pts), 4) if np.isfinite(adist_pts) else np.nan,
            'abs_dist_range': round(float(adist_rng), 6) if np.isfinite(adist_rng) else np.nan,
            'proximity_bucket': prox,
            'side': side,
            'toward_dist_range': round(float(toward_rng), 6) if np.isfinite(toward_rng) else np.nan,
            'confluence_count': int(conf_cnt),
            'confluence_bucket': conf_bucket,
            'confluence_levels': ','.join(conf_names),
            'prior_level_fire_30m': bool(prior_cnt > 0),
            'prior_level_fire_count_30m': int(prior_cnt),
            'prior_level_fire_agree': prior_agree,
            'prior_level_fire_setup': prior_setup,
            'prior_level_fire_lag_min': prior_lag,
        })

    out_df = pd.DataFrame(out_rows)
    bad_out = FORBIDDEN_OUTCOME_COLS & set(out_df.columns)
    assert not bad_out, f'Outcome-blindness violated on output: {sorted(bad_out)}'
    return out_df


def coverage_table(ctx_df):
    rows = []
    for fam, g in ctx_df.groupby('mm_family', sort=True):
        rows.append({
            'mm_family': fam,
            'n': int(len(g)),
            'level_found': int(g['level_found'].sum()),
            'coverage': round(float(g['level_found'].mean()), 4),
            'at_level': int((g['proximity_bucket'] == 'AT_LEVEL').sum()),
            'near': int((g['proximity_bucket'] == 'NEAR').sum()),
            'open': int((g['proximity_bucket'] == 'OPEN').sum()),
            'head1_scale_n': int((g['range_scale_source'] == 'HEAD1_FORECAST').sum()),
            'prior_lvl_30m_n': int(g['prior_level_fire_30m'].sum()),
        })
    rows.sort(key=lambda r: (-r['n'], r['mm_family']))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fires', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--minutes', default=os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ap.add_argument('--head3', default=os.path.join(ROOT, 'scratch', 'msm', 'head3', 'features_head3_rth.parquet'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'level_context.parquet'))
    args = ap.parse_args()

    fires_df = pd.read_parquet(args.fires)
    minutes_df = pd.read_parquet(args.minutes)
    h3_df = pd.read_parquet(args.head3) if os.path.exists(args.head3) else None

    level_defs = load_app_level_defs()
    cls_map = classify_setup_types(fires_df['setup_type'].unique())
    lp_df, dvl_df, acd_df = load_db_tables(min_date='2026-01-01')

    ctx_df = compute_level_context(fires_df, minutes_df, lp_df, dvl_df, acd_df, h3_df, level_defs, cls_map)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    store.atomic_write(args.out, lambda t: ctx_df.to_parquet(t, index=False))

    cov = coverage_table(ctx_df)
    print(f"Wrote {len(ctx_df)} MARKET_MECHANICS rows -> {args.out}")
    print(f"Overall level_found: {int(ctx_df['level_found'].sum())}/{len(ctx_df)} ({ctx_df['level_found'].mean():.1%})")
    print("Scale sources:", ctx_df['range_scale_source'].value_counts().to_dict())
    print("Proximity:", ctx_df['proximity_bucket'].value_counts().to_dict())
    print("Confluence:", ctx_df['confluence_bucket'].value_counts().to_dict())
    print("Prior 30m LEVEL fire agree:", ctx_df['prior_level_fire_agree'].value_counts().to_dict())
    print("\nCoverage by mm_family:")
    for r in cov:
        print(f"  {r['mm_family']:<28} n={r['n']:>4} found={r['level_found']:>4} ({r['coverage']*100:5.1f}%) at={r['at_level']:>3} near={r['near']:>3} open={r['open']:>3} h1={r['head1_scale_n']:>3} lvl30m={r['prior_lvl_30m_n']:>3}")


if __name__ == '__main__':
    main()
