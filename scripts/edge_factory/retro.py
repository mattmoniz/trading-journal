#!/usr/bin/env python3
"""Edge Factory 10-year walk-forward retro harness (DESIGN sections 8, 9 B-D, 10 A-D).

Implements:
  (a) Causal F2 cross-market state builder (NQ / ES / ZN 1-min, VIX / VX daily, COT;
      RTH & GLX separately at 09:25 / 17:55 ET + 240m blocks; RTY/DX slots None until supplied).
  (b) Simulated setup universe 2016-10..2026-11 from backtest_unified.js's real exported
      detectors (hr-022) at LIVE-like 1m fills, grouped into macro-units (style x dir x sess)
      plus coverage-by-year table and unsimulated live family inventory.
  (c) F1 macro-unit trailing P&L + causal stationary-bootstrap CUSUM stop/restart (RIDE & FADE).
  (d) Non-causal ex-post episode-level report (episodes ridden, hit rate, entry/exit lag,
      P&L per episode, give-back < 50% share).
  (e) Split machinery: screen 2016-2022 + ONE confirmation read 2023-2026 + BH q=0.10.
      REFUSES to run outcomes unless --prereg <file> containing "Status: FROZEN" is passed.

Modes:
  --dry   Counts-only check (simulated fires per year/unit, detector coverage table, F2 decision
          points per session, disagreement rates vs always-on & vs S2 for each grid arm).
          NO real trade or target outcomes are computed in --dry.
  --run   Requires --prereg <path_with_Status_FROZEN> (and --look-id). Not run in J178.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/edge_factory/retro.py --dry
"""
import argparse
import json
import os
import re
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (
    HERE,
    os.path.join(ROOT, 'scripts', 'fire_sim'),
    os.path.join(ROOT, 'scripts', 'stat_model'),
    os.path.join(ROOT, 'scripts', 'stat_model', 'next_tests'),
    os.path.join(ROOT, 'scripts', 'lib'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import adaptive_switch as AS  # noqa: E402
import common as NC  # noqa: E402
import episodes as EP  # noqa: E402
import f1_cusum as F1  # noqa: E402
import f2_state as F2  # noqa: E402
import features_bars as FB  # noqa: E402
import seq_scorer as SS  # noqa: E402

SCREEN_START = '2016-10-01'
SCREEN_END = '2022-12-31'
CONFIRM_START = '2023-01-01'
CONFIRM_END = '2026-11-30'
BH_Q_ALPHA = 0.10
F3_M_MIN = 2  # section 9 D minimum resolved-fire floor before overriding neutral state

WORK_DIR = os.path.join(ROOT, 'scratch', 'edge_factory')
NODE_SIM = os.path.join(HERE, 'sim_universe.mjs')

# Mirror of sim_universe.mjs coverage & unsimulated live families
DETECTOR_COVERAGE_SPEC = [
    {'detector': 'detectLevelFades', 'style_group': 'FADE', 'covers': 'RTH level fades across prior-day/week/month VA+H/L/C, Floor & Camarilla pivots, OR5, IB, ONH/ONL, Opens'},
    {'detector': 'detectIB', 'style_group': 'CONT', 'covers': 'Initial Balance 30-min breakout (IB_BULLISH / IB_BEARISH)'},
    {'detector': 'detectCStandalone', 'style_group': 'CONT', 'covers': 'First OR5 breakout with no prior A-signal (C_STANDALONE_UP / DOWN)'},
    {'detector': 'detectVAResp', 'style_group': 'FADE', 'covers': 'Inside-value non-open-drive PD_VAH/VAL fade (VALUE_AREA_RESPONSIVE_LONG / SHORT)'},
    {'detector': 'detectTRT', 'style_group': 'FADE', 'covers': 'Failed A+C reversal back through OR5 (TRT_LONG / SHORT)'},
    {'detector': 'detectBracketBreakout', 'style_group': 'CONT', 'covers': '5-day bracket breakout gated by NL30 (BRACKET_BREAKOUT_LONG / SHORT)'},
    {'detector': 'detectVwapMagnet', 'style_group': 'FADE', 'covers': 'RTH >= 1.5 sigma VWAP extension fade (VWAP_MAGNET_LONG / SHORT)'},
    {'detector': 'detectStopSweep', 'style_group': 'FADE', 'covers': 'Unconfluenced key-level sweep-and-reverse (STOP_SWEEP_RAW_LONG / SHORT)'},
    {'detector': 'detectCoilSurge', 'style_group': 'FADE', 'covers': 'Tight 15-bar low-vol coil + volume surge mean-reversion to VWAP (COIL_SURGE_LONG / SHORT)'},
    {'detector': 'detectRsiDiv', 'style_group': 'FADE', 'covers': '15-min RSI swing divergence reversal (RSI_DIV_BULLISH / BEARISH)'},
]

UNSIMULATED_LIVE_FAMILIES = [
    {'family': 'AMT_TELL', 'reason': 'Requires live 500V / auction-market-theory absorption & defended-level orderflow telemetry unavailable in 1-min OHLCV bars'},
    {'family': 'OVERNIGHT_ORDERFLOW', 'reason': 'Requires Globex tick-level cumulative delta / orderflow & profit-lock tick replay; backtest_unified.js detectors are RTH-only'},
    {'family': '500V_TICK_SETUPS', 'reason': 'Requires 500-volume bar / sub-minute tick-speed & footprint features (VACUUM_EXP_*, GRIND_UP_*, etc.)'},
    {'family': 'GLOBEX_LEVEL_FADES', 'reason': 'backtest_unified.js detectors gate to RTH [09:30..16:00 ET); GLX simulated fires are 0 in this RTH detector universe'},
]


def _assert_worktree_path(path):
    real_root = os.path.realpath(ROOT)
    real_out = os.path.realpath(path)
    if not (real_out == real_root or real_out.startswith(real_root + os.sep)):
        raise RuntimeError(f'Refusing to write outside worktree: {path} -> {real_out}')


def require_frozen_prereg(prereg_path):
    """Refuse-to-run guard (section 8 / 3e): requires an existing prereg file with 'Status: FROZEN'."""
    if not prereg_path:
        raise RuntimeError('Refusing to run outcome screen/retro without --prereg <file> containing "Status: FROZEN"')
    if not os.path.exists(prereg_path):
        raise FileNotFoundError(f'Prereg file not found: {prereg_path}')
    with open(prereg_path, 'r', encoding='utf-8') as fh:
        txt = fh.read()
    if not re.search(r'^Status:\s*FROZEN\b', txt, flags=re.MULTILINE):
        raise RuntimeError(f'Refusing to run: prereg {prereg_path} does not declare "Status: FROZEN"')
    return txt


def export_nq_sessions_for_sim(st_nq, out_jsonl, start_date='2016-09-09', end_date='2026-11-30'):
    """Export stitched NQ 1-min bars grouped by trade_date for sim_universe.mjs (no outcomes)."""
    _assert_worktree_path(out_jsonl)
    os.makedirs(os.path.dirname(out_jsonl), exist_ok=True)

    cal = pd.read_parquet(os.path.join(FB.SM, 'roll_NQ.parquet'), columns=['trade_date', 'thin_front'])
    good_tds = set(cal.loc[~cal['thin_front'], 'trade_date'])
    df = st_nq[st_nq['trade_date'].isin(good_tds)].copy()
    df['d_str'] = pd.DatetimeIndex(df['trade_date']).strftime('%Y-%m-%d')
    df = df[(df['d_str'] >= start_date) & (df['d_str'] <= end_date)]

    et = df.index.tz_convert(F2.ET)
    df['tod'] = et.hour * 60 + et.minute
    df['is_rth'] = (df['tod'] >= 570) & (df['tod'] < 960)

    # Session contract & roll flag
    sess_meta = df.groupby('d_str', sort=True).agg(
        contract=('contract', 'first'),
        roll=('roll', 'any'),
    )
    prev_ct = sess_meta['contract'].shift(1)
    sess_meta['prevContractSame'] = (sess_meta['contract'] == prev_ct) & (~sess_meta['roll'])

    # Overnight high/low [18:00..09:29 ET] strictly prior to RTH open
    on_hl = df[~df['is_rth']].groupby('d_str').agg(onh=('high', 'max'), onl=('low', 'min'))

    rth = df[df['is_rth']]
    n_sessions = 0
    with open(out_jsonl, 'w', encoding='utf-8') as fh:
        for d_str, g in rth.groupby('d_str', sort=True):
            if len(g) < 30:
                continue
            sm = sess_meta.loc[d_str]
            ohl = on_hl.loc[d_str] if d_str in on_hl.index else None
            rth_bars = [
                {
                    'tod': int(tod),
                    'open': float(op),
                    'high': float(hi),
                    'low': float(lo),
                    'close': float(cl),
                    'vol': int(vol),
                    'bid_vol': int(bv),
                    'ask_vol': int(av),
                }
                for tod, op, hi, lo, cl, vol, bv, av in zip(
                    g['tod'].to_numpy(), g['open'].to_numpy(), g['high'].to_numpy(),
                    g['low'].to_numpy(), g['close'].to_numpy(), g['volume'].to_numpy(),
                    g['bid_volume'].to_numpy(), g['ask_volume'].to_numpy(),
                )
            ]
            rec = {
                'date': d_str,
                'prevContractSame': bool(sm['prevContractSame']),
                'onh': float(ohl['onh']) if ohl is not None else None,
                'onl': float(ohl['onl']) if ohl is not None else None,
                'dailyOpen': float(rth_bars[0]['open']),
                'rth': rth_bars,
            }
            fh.write(json.dumps(rec, separators=(',', ':')) + '\n')
            n_sessions += 1
    return n_sessions


def build_simulated_universe(
    st_nq,
    resolve_outcomes=False,
    start_date='2016-10-01',
    end_date='2026-11-30',
    work_dir=WORK_DIR,
):
    """Run real backtest_unified.js detectors via sim_universe.mjs over 10-year stitched NQ."""
    bars_jsonl = os.path.join(work_dir, '_sim_bars_nq.jsonl')
    fires_jsonl = os.path.join(work_dir, '_sim_fires_nq.jsonl')
    _assert_worktree_path(bars_jsonl)
    _assert_worktree_path(fires_jsonl)

    # Export from 2016-09-09 so 20-day rolling windows are warmed up by 2016-10-01
    export_nq_sessions_for_sim(st_nq, bars_jsonl, start_date='2016-09-09', end_date=end_date)
    cmd = ['node', NODE_SIM, '--in', bars_jsonl, '--out', fires_jsonl, '--resolve' if resolve_outcomes else '--detect-only']
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True)
    meta = json.loads(proc.stdout.strip().splitlines()[-1])

    rows = []
    with open(fires_jsonl, 'r', encoding='utf-8') as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    fires = pd.DataFrame(rows)
    if len(fires):
        fires = fires[(fires['date'] >= start_date) & (fires['date'] <= end_date)].sort_values(['date', 'tod', 'setup_type']).reset_index(drop=True)
        fires['year'] = fires['date'].str.slice(0, 4)
        fires['eff_session_date'] = fires['date']
        fires['sess_dir'] = fires['direction'] + '|' + fires['sess']
    return fires, meta


def compute_f3_causal_tape_bias(fires_df, m_min=F3_M_MIN):
    """Section 9 D: causal intraday setup tape ('how setups are shaping up').

    Reads ONLY candidate fires in the same session whose realized resolution timestamp
    strictly satisfies exit_tod < current fire tod (hr-020), requiring >= m_min resolved
    fires before overriding NEUTRAL.
    Returns array of ('BULL' | 'BEAR' | 'NEUTRAL') per fire.
    """
    n = len(fires_df)
    if n == 0 or 'pnl' not in fires_df.columns or 'exit_tod' not in fires_df.columns:
        return np.full(n, 'NEUTRAL', dtype=object)

    bias = np.full(n, 'NEUTRAL', dtype=object)
    dates = fires_df['date'].astype(str).to_numpy()
    tods = fires_df['tod'].to_numpy(int)
    dirs = fires_df['direction'].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)
    exit_tods = pd.to_numeric(fires_df['exit_tod'], errors='coerce').to_numpy(float)

    for _, idx_arr in pd.Series(np.arange(n)).groupby(dates, sort=False):
        idxs = idx_arr.to_numpy(int)
        for i in idxs:
            t_cur = tods[i]
            resolved = [j for j in idxs if np.isfinite(exit_tods[j]) and int(exit_tods[j]) < t_cur]
            if len(resolved) < m_min:
                continue
            long_pnl = sum(pnls[j] for j in resolved if dirs[j] == 'LONG')
            short_pnl = sum(pnls[j] for j in resolved if dirs[j] == 'SHORT')
            if long_pnl > short_pnl and long_pnl > 0:
                bias[i] = 'BULL'
            elif short_pnl > long_pnl and short_pnl > 0:
                bias[i] = 'BEAR'
    return bias


def default_grid_arms():
    """Pre-registered v1 Edge Factory retro grid (F1 + F2 + F3 + Combined)."""
    return [
        {'id': 'F1_RIDE_L5',       'family': 'F1', 'variant': 'RIDE', 'lookback': 5,  'restart': 'cusum_sym'},
        {'id': 'F1_RIDE_L10',      'family': 'F1', 'variant': 'RIDE', 'lookback': 10, 'restart': 'cusum_sym'},
        {'id': 'F1_RIDE_L20',      'family': 'F1', 'variant': 'RIDE', 'lookback': 20, 'restart': 'cusum_sym'},
        {'id': 'F1_RIDE_L10_CD',   'family': 'F1', 'variant': 'RIDE', 'lookback': 10, 'restart': 'cooldown_pos'},
        {'id': 'F1_FADE_L10',      'family': 'F1', 'variant': 'FADE', 'lookback': 10, 'restart': 'cusum_sym'},
        {'id': 'F2_COMPOSITE',     'family': 'F2', 'signal': 'f2_bias'},
        {'id': 'F2_ES_NQ_REL',     'family': 'F2', 'signal': 'sig_es_nq_rel'},
        {'id': 'F2_VX_SLOPE',      'family': 'F2', 'signal': 'sig_vx_contango'},
        {'id': 'F2_HTF_TREND',     'family': 'F2', 'signal': 'sig_htf_trend'},
        {'id': 'F3_TAPE_M2',       'family': 'F3', 'm_min': 2},
        {'id': 'COMB_F1_AND_F2',   'family': 'COMBINED', 'mode': 'f1_and_f2'},
        {'id': 'COMB_F1_F2_F3',    'family': 'COMBINED', 'mode': 'f1_f2_f3'},
        {'id': 'COMB_F2_SW_F1',    'family': 'COMBINED', 'mode': 'f2_switch_f1'},
    ]


def _align_f2_to_fires(fires_df, f2_df):
    """Strictly causal backward merge_asof from F2 decision_ts to fire timestamp (cv-118)."""
    if len(fires_df) == 0 or len(f2_df) == 0:
        return pd.DataFrame(index=fires_df.index)
    fire_ts = pd.to_datetime(fires_df['date']) + pd.to_timedelta(fires_df['tod'].astype(int), unit='m')
    fire_utc = fire_ts.dt.tz_localize(F2.ET).dt.tz_convert('UTC').dt.as_unit('us')
    left = pd.DataFrame({'fts': fire_utc, '_ord': np.arange(len(fires_df))}).sort_values('fts')
    right = f2_df.sort_values('decision_ts').copy()
    right['decision_ts'] = pd.to_datetime(right['decision_ts'], utc=True).dt.as_unit('us')
    m = pd.merge_asof(left, right, left_on='fts', right_on='decision_ts', direction='backward').sort_values('_ord')
    return m.drop(columns=['fts', '_ord']).reset_index(drop=True)


def _s2_baseline_mask(fires_df):
    """Run repo's real S2 day switch (adaptive_switch.run_s2_day_switch, hr-022) on fires_df."""
    if len(fires_df) == 0:
        return np.zeros(0, dtype=bool)
    all_days = sorted(fires_df['eff_session_date'].astype(str).unique().tolist())
    df = fires_df.copy()
    df['y'] = df['pnl'].astype(float)
    df['fired_ts'] = pd.to_datetime(df['date']) + pd.to_timedelta(df['tod'].astype(int), unit='m')
    df['exit_abs'] = df['fired_ts'] + pd.to_timedelta(df.get('bars_held', pd.Series(10, index=df.index)).fillna(10).astype(int), unit='m')
    return AS.run_s2_day_switch(df, all_days, k_scale=0.75, cap_at_s1=True)


def compute_arm_masks(fires_df, f2_df, arms):
    """Compute per-fire boolean ON masks for S2 and every arm in the grid."""
    n = len(fires_df)
    s2_mask = _s2_baseline_mask(fires_df)
    f2_aligned = _align_f2_to_fires(fires_df, f2_df)
    f3_bias = compute_f3_causal_tape_bias(fires_df, m_min=F3_M_MIN)

    dirs = fires_df['direction'].astype(str).to_numpy()
    styles = fires_df['style_group'].astype(str).to_numpy()

    def veto_from_bias(bias_arr, veto_style_only=True):
        # Section 9 C: BULL vetoes FADE SHORT; BEAR vetoes FADE LONG
        ok = np.ones(n, dtype=bool)
        if veto_style_only:
            ok &= ~((bias_arr == 'BULL') & (styles == 'FADE') & (dirs == 'SHORT'))
            ok &= ~((bias_arr == 'BEAR') & (styles == 'FADE') & (dirs == 'LONG'))
        else:
            ok &= ~((bias_arr == 'BULL') & (dirs == 'SHORT'))
            ok &= ~((bias_arr == 'BEAR') & (dirs == 'LONG'))
        return ok

    def veto_from_sign(sig_arr):
        b = np.where(sig_arr > 0, 'BULL', np.where(sig_arr < 0, 'BEAR', 'NEUTRAL'))
        return veto_from_bias(b, veto_style_only=True)

    f1_cache = {}
    def get_f1(variant, lookback, restart, unit_col='unit_dir'):
        key = (variant, lookback, restart, unit_col)
        if key not in f1_cache:
            f1_cache[key] = F1.build_f1_macro_masks(
                fires_df, unit_col=unit_col, variant=variant, lookback=lookback, restart_rule=restart
            )
        return f1_cache[key]

    f2_bias_arr = f2_aligned['f2_bias'].fillna('NEUTRAL').to_numpy() if 'f2_bias' in f2_aligned.columns else np.full(n, 'NEUTRAL', dtype=object)
    f2_comp_mask = veto_from_bias(f2_bias_arr, veto_style_only=True)
    f3_mask = veto_from_bias(f3_bias, veto_style_only=False)

    arm_masks = {}
    arm_logs = {}
    for arm in arms:
        aid = arm['id']
        fam = arm['family']
        if fam == 'F1':
            m, logs = get_f1(arm.get('variant', 'RIDE'), arm.get('lookback', 10), arm.get('restart', 'cusum_sym'))
            arm_masks[aid] = m
            arm_logs[aid] = logs
        elif fam == 'F2':
            sig_col = arm['signal']
            if sig_col == 'f2_bias':
                arm_masks[aid] = f2_comp_mask.copy()
            else:
                vals = f2_aligned[sig_col].fillna(0).to_numpy(int) if sig_col in f2_aligned.columns else np.zeros(n, dtype=int)
                arm_masks[aid] = veto_from_sign(vals)
        elif fam == 'F3':
            arm_masks[aid] = f3_mask.copy()
        elif fam == 'COMBINED':
            f1_m, logs = get_f1('RIDE', 10, 'cusum_sym')
            mode = arm['mode']
            if mode == 'f1_and_f2':
                arm_masks[aid] = f1_m & f2_comp_mask
            elif mode == 'f1_f2_f3':
                arm_masks[aid] = f1_m & f2_comp_mask & f3_mask
            elif mode == 'f2_switch_f1':
                f1_dir_m, _ = get_f1('RIDE', 10, 'cusum_sym', unit_col='sess_dir')
                arm_masks[aid] = f1_dir_m & f2_comp_mask
            else:
                raise ValueError(f'Unknown combined mode: {mode}')
            arm_logs[aid] = logs
        else:
            raise ValueError(f'Unknown family: {fam}')

    return s2_mask, arm_masks, arm_logs


def build_coverage_report(fires_df):
    """Build per-detector & per-year simulated coverage table + unsimulated live families."""
    if len(fires_df) == 0:
        return {'detectors': DETECTOR_COVERAGE_SPEC, 'by_year': {}, 'by_unit': {}, 'unsimulated_live_families': UNSIMULATED_LIVE_FAMILIES}
    by_det_yr = fires_df.groupby(['detector', 'year']).size().unstack(fill_value=0).to_dict(orient='index')
    by_unit_yr = fires_df.groupby(['unit_dir', 'year']).size().unstack(fill_value=0).to_dict(orient='index')
    by_unit_tot = fires_df['unit_dir'].value_counts().to_dict()
    by_det_tot = fires_df['detector'].value_counts().to_dict()
    det_rows = []
    for spec in DETECTOR_COVERAGE_SPEC:
        d = spec['detector']
        det_rows.append({
            **spec,
            'total_fires': int(by_det_tot.get(d, 0)),
            'by_year': {str(k): int(v) for k, v in sorted(by_det_yr.get(d, {}).items())},
        })
    return {
        'total_simulated_fires': int(len(fires_df)),
        'date_range': f"{fires_df['date'].min()}..{fires_df['date'].max()}",
        'n_sessions_with_fires': int(fires_df['date'].nunique()),
        'detectors': det_rows,
        'by_unit_total': {str(k): int(v) for k, v in sorted(by_unit_tot.items())},
        'by_unit_by_year': {str(u): {str(y): int(c) for y, c in sorted(ym.items())} for u, ym in sorted(by_unit_yr.items())},
        'unsimulated_live_families': UNSIMULATED_LIVE_FAMILIES,
    }


def run_dry(start_date=SCREEN_START, end_date=CONFIRM_END, out_path=None):
    """Counts-only dry run: ZERO real trade or target outcomes computed or aggregated."""
    st_nq = FB.load_stitched('NQ')
    fires, sim_meta = build_simulated_universe(st_nq, resolve_outcomes=False, start_date=start_date, end_date=end_date)
    f2_df = F2.build_f2_state(start_date=start_date, end_date=end_date, st_nq=st_nq)

    # F2 decision points per session
    f2_counts = {
        'total_decision_points': int(len(f2_df)),
        'by_sess': {str(k): int(v) for k, v in f2_df['sess'].value_counts().items()},
        'by_kind': {str(k): int(v) for k, v in f2_df['kind'].value_counts().items()},
        'sessions': int(f2_df['trade_date'].nunique()),
        'per_session_mean': round(float(len(f2_df) / max(1, f2_df['trade_date'].nunique())), 2),
        'per_session_rth': round(float((f2_df['sess'] == 'RTH').sum() / max(1, f2_df.loc[f2_df['sess'] == 'RTH', 'trade_date'].nunique())), 2),
        'per_session_glx': round(float((f2_df['sess'] == 'GLX').sum() / max(1, f2_df.loc[f2_df['sess'] == 'GLX', 'trade_date'].nunique())), 2),
        'rty_slot_supplied': bool(f2_df['rty_supplied'].iloc[0]) if len(f2_df) else False,
        'dx_slot_supplied': bool(f2_df['dx_supplied'].iloc[0]) if len(f2_df) else False,
    }

    # For --dry disagreement rates, inject synthetic zero-mean null fire outcomes (zero real outcomes touched)
    rng = np.random.default_rng(20261202)
    dry_fires = fires.copy()
    dry_fires['pnl'] = rng.standard_t(4, size=len(dry_fires)) * 100.0
    dry_fires['exit_tod'] = np.minimum(959, dry_fires['tod'].to_numpy(int) + 15)
    dry_fires['bars_held'] = 15

    arms = default_grid_arms()
    s2_mask, arm_masks, _ = compute_arm_masks(dry_fires, f2_df, arms)
    n_f = len(dry_fires)
    dis_rows = []
    for arm in arms:
        aid = arm['id']
        m = arm_masks[aid]
        dis_allon = int((~m).sum())
        dis_s2 = int((m != s2_mask).sum())
        dis_rows.append({
            'arm_id': aid,
            'family': arm['family'],
            'uses_real_outcomes': False,
            'mask_input_source': 'real_bars_causal' if arm['family'] == 'F2' else 'synthetic_null_for_dry_only',
            'n_fires': n_f,
            'on_rate': round(float(m.mean()), 4) if n_f else 0.0,
            'disagree_vs_allon': dis_allon,
            'disagree_rate_vs_allon': round(dis_allon / max(1, n_f), 4),
            'disagree_vs_s2': dis_s2,
            'disagree_rate_vs_s2': round(dis_s2 / max(1, n_f), 4),
        })

    cov = build_coverage_report(fires)
    out = {
        'mode': 'DRY_COUNTS_ONLY',
        'real_outcomes_computed': False,
        'window': f'{start_date}..{end_date}',
        'sim_universe_coverage': cov,
        'f2_decision_points': f2_counts,
        'grid_disagreements': dis_rows,
        's2_dry_on_rate': round(float(s2_mask.mean()), 4) if n_f else 0.0,
    }
    if out_path:
        _assert_worktree_path(out_path)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, indent=2)
    return out


def run_split_retro(
    fires_df,
    f2_df,
    arms=None,
    screen_start=SCREEN_START,
    screen_end=SCREEN_END,
    confirm_start=CONFIRM_START,
    confirm_end=CONFIRM_END,
    q_alpha=BH_Q_ALPHA,
):
    """Execute the split screen (2016-2022) + ONE confirmation read (2023-2026) + BH q=0.10 + episode report.

    Used by --run (after frozen prereg check) and by synthetic unit tests.
    """
    arms = arms or default_grid_arms()
    s2_mask, arm_masks, _ = compute_arm_masks(fires_df, f2_df, arms)
    all_days = sorted(fires_df['eff_session_date'].astype(str).unique().tolist())
    dates = fires_df['date'].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)

    scr_days = [d for d in all_days if screen_start <= d <= screen_end]
    cnf_days = [d for d in all_days if confirm_start <= d <= confirm_end]

    def daily_for_mask(m, sub_days):
        sub_m = (fires_df['date'].astype(str).isin(sub_days)).to_numpy()
        p = np.where(m & sub_m, pnls, 0.0)
        return pd.Series(p).groupby(dates).sum().reindex(sub_days, fill_value=0.0)

    s2_scr = daily_for_mask(s2_mask, scr_days)
    s2_cnf = daily_for_mask(s2_mask, cnf_days)

    screen_rows = []
    for arm in arms:
        aid = arm['id']
        m = arm_masks[aid]
        d_arm = daily_for_mask(m, scr_days)
        diff = (d_arm - s2_scr).to_numpy(float)
        jk = SS.jackknife_daily_diff(diff, G=SS.SEQ_JK_G, adaptive_G=True, require_min_g=8)
        mid = len(diff) // 2
        h1_mean = float(np.mean(diff[:mid])) if mid > 0 else np.nan
        h2_mean = float(np.mean(diff[mid:])) if mid < len(diff) else np.nan
        same_sign = bool(np.isfinite(h1_mean) and np.isfinite(h2_mean) and h1_mean > 0 and h2_mean > 0)
        ep_rep = EP.evaluate_episodes(d_arm.to_numpy(float), (d_arm != 0.0).to_numpy(bool))
        screen_rows.append({
            'arm_id': aid,
            'family': arm['family'],
            'n_days': len(scr_days),
            'delta_vs_s2': round(float(np.sum(diff)), 2),
            'mean_d': round(float(jk['diff']), 4) if np.isfinite(jk['diff']) else None,
            't_stat': round(float(jk['t']), 4) if np.isfinite(jk['t']) else None,
            'p_one': float(jk['p_one_pos']) if np.isfinite(jk.get('p_one_pos', np.nan)) else 1.0,
            'same_sign_halves': same_sign,
            'episodes': ep_rep,
        })

    q_vals = NC.bh_q([r['p_one'] for r in screen_rows])
    survivors = []
    for r, qq in zip(screen_rows, q_vals):
        r['bh_q'] = round(float(qq), 6) if np.isfinite(qq) else 1.0
        r['screen_pass'] = bool(r['bh_q'] <= q_alpha and r['same_sign_halves'] and r['delta_vs_s2'] > 0)
        if r['screen_pass']:
            survivors.append(r['arm_id'])

    # ONE confirmation read on 2023-2026
    confirm_rows = []
    for arm in arms:
        aid = arm['id']
        m = arm_masks[aid]
        d_arm = daily_for_mask(m, cnf_days)
        diff = (d_arm - s2_cnf).to_numpy(float)
        jk = SS.jackknife_daily_diff(diff, G=SS.SEQ_JK_G, adaptive_G=True, require_min_g=8)
        ep_rep = EP.evaluate_episodes(d_arm.to_numpy(float), (d_arm != 0.0).to_numpy(bool))
        confirm_rows.append({
            'arm_id': aid,
            'screen_survived': aid in survivors,
            'n_days': len(cnf_days),
            'delta_vs_s2': round(float(np.sum(diff)), 2),
            'p_one': float(jk['p_one_pos']) if np.isfinite(jk.get('p_one_pos', np.nan)) else 1.0,
            'confirm_pass': bool((aid in survivors) and np.isfinite(jk.get('p_one_pos', np.nan)) and jk['p_one_pos'] < 0.05 and np.sum(diff) > 0),
            'label': 'historically proven on read data' if (aid in survivors and np.sum(diff) > 0 and jk.get('p_one_pos', 1.0) < 0.05) else 'parked',
            'episodes': ep_rep,
        })

    return {
        'screen_window': f'{screen_start}..{screen_end}',
        'confirm_window': f'{confirm_start}..{confirm_end}',
        'bh_q_alpha': q_alpha,
        'screen': screen_rows,
        'survivors': survivors,
        'confirmation': confirm_rows,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true', help='Counts-only dry run (no outcomes computed)')
    ap.add_argument('--run', action='store_true', help='Full screen + confirmation retro (requires frozen prereg)')
    ap.add_argument('--prereg', default=None, help='Path to frozen prereg markdown containing "Status: FROZEN"')
    ap.add_argument('--out', default=os.path.join(WORK_DIR, 'retro_dry.json'))
    a = ap.parse_args()

    if a.run:
        require_frozen_prereg(a.prereg)
        st_nq = FB.load_stitched('NQ')
        fires, _ = build_simulated_universe(st_nq, resolve_outcomes=True, start_date=SCREEN_START, end_date=CONFIRM_END)
        f2_df = F2.build_f2_state(start_date=SCREEN_START, end_date=CONFIRM_END, st_nq=st_nq)
        res = run_split_retro(fires, f2_df)
        _assert_worktree_path(a.out)
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, 'w', encoding='utf-8') as fh:
            json.dump(res, fh, indent=2)
        print(f"retro --run complete -> {a.out}")
        return

    # Default / --dry
    res = run_dry(out_path=a.out)
    cov = res['sim_universe_coverage']
    print(f"retro --dry: {cov['total_simulated_fires']} simulated fires ({cov['date_range']}, {cov['n_sessions_with_fires']} sessions), real_outcomes={res['real_outcomes_computed']}")
    print("F2 decision points:", json.dumps(res['f2_decision_points']))
    print("\nDetector coverage:")
    for d in cov['detectors']:
        print(f"  {d['detector']:<24} [{d['style_group']}] total={d['total_fires']:>6} | by_year={d['by_year']}")
    print("\nMacro-unit totals:", json.dumps(cov['by_unit_total']))
    print("Unsimulated live families:", [x['family'] for x in cov['unsimulated_live_families']])
    print("\nGrid disagreement rates (dry):")
    print(f"  {'ARM':<18} {'FAM':<8} {'ON%':>7} {'DIS_ALLON':>10} {'RATE':>7} {'DIS_S2':>8} {'RATE':>7} {'SOURCE'}")
    for g in res['grid_disagreements']:
        print(f"  {g['arm_id']:<18} {g['family']:<8} {g['on_rate']:>7.4f} {g['disagree_vs_allon']:>10} {g['disagree_rate_vs_allon']:>7.4f} {g['disagree_vs_s2']:>8} {g['disagree_rate_vs_s2']:>7.4f} {g['mask_input_source']}")


if __name__ == '__main__':
    main()
