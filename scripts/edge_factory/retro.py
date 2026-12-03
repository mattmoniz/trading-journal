#!/usr/bin/env python3
"""Edge Factory 10-year walk-forward retro harness (prereg row 245, Amendments A & B).

Precedence: Prereg Section 9 (Amendment B) > Section 8 (Amendment A) > Sections 1-7.
Key guarantees:
  - Three BH screen families: A (m=13 LEAD), B (m<=4 fresh RTY/DX), C (m=2 direct F2T).
  - Confirmation Holm (alpha=0.10): one over A+B survivors, one over C survivors;
    --run-confirm refuses on 0 survivors and NEVER scores non-survivors on 2023-2026.
  - Baselines (B2): F1 & Combined replace S2 (paired vs S2, must beat Always-On, Combined
    must beat F1_RIDE_L10); F2 & F3 vetoes apply on top of S2 (S2 & veto vs S2, plus
    Always-On & veto vs Always-On > 0).
  - Amendment A: A1 own P&L > 0 (p_one < 0.05) else 'loss_reducer'; A2 benchmarks
    B_TREND, B_HTF, B_LONG_ONLY, B_NQ (causal from NQ bars); A4 side-by-side table.
  - Retro jackknife G = 20 for N >= 300 (B3).
  - Placebo (B4): mean_d, F1 full-calendar forward-fill, F3 1m (session, tod) grid,
    joint shift for Combined arms, 200 shifts, fixed seed 245001.
  - --exclude-coil-surge primary (B5); episodes on unmasked unit P&L (B10);
    F2T centered scoring + naive persistence (B6, A3); Arm 16 veto_style_only=False (B10).
  - One-shot ledger guards (B9): --i-am-claude, Status: FROZEN, clean git tree,
    deterministic refs, countLooks==0 check + log-first before any outcomes.

Modes:
  --dry              Counts-only dry run + coverage gate + MDE proxy (zero real outcomes).
  --coverage-gate    Counts-only RTY / DX / 6E coverage gate check (zero real outcomes).
  --run-screen       Look 1 (2016-10-01..2022-12-31; 2017-09-01..2022-12-31 for RTY arms).
  --run-confirm      Look 2 (2023-01-01..2026-11-30) on --survivors <manifest.json>.
  --synthetic-check  End-to-end synthetic pass of screen + confirm with zero ledger writes.
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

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
import beta_split as BS  # noqa: E402
import common as NC  # noqa: E402
import episodes as EP  # noqa: E402
import f1_cusum as F1  # noqa: E402
import f2_state as F2  # noqa: E402
import features_bars as FB  # noqa: E402
import htf_direction as HTFD  # noqa: E402
import orderflow_universe as OU  # noqa: E402
import seq_scorer as SS  # noqa: E402
import va_ib_regime as VAIB  # noqa: E402

if not os.path.exists(os.path.join(FB.SM, 'stitched_1m_NQ.parquet')):
    FB.SM = os.path.join(OU.DATA_ROOT, 'scratch', 'stat_model')
if not os.path.exists(os.path.join(FB.ROOT, 'scratch', 'iv', 'iv_daily_VIX.csv')):
    FB.ROOT = OU.DATA_ROOT

SCREEN_START = '2016-10-01'
RTY_SCREEN_START = '2017-09-01'
SCREEN_END = '2022-12-31'
CONFIRM_START = '2023-01-01'
CONFIRM_END = '2026-11-30'

BH_Q_ALPHA = 0.10
HOLM_ALPHA = 0.10
F3_M_MIN = 2
PLACEBO_SHIFTS = 200
PLACEBO_SEED = 245001
RETRO_JK_G = 20
RETRO_MIN_N = 300
COVERAGE_MIN_RATE = 0.90

LOOK_FAMILY = 'edge_factory_retro_20261202'
REF_SCREEN = 'edge_factory_retro_20261202_screen'
REF_CONFIRM = 'edge_factory_retro_20261202_confirm'
DEFAULT_PREREG = os.path.join(ROOT, 'docs', 'EDGE_FACTORY_RETRO_PREREG_20261202.md')

ORDERFLOW_LOOK_FAMILY = 'orderflow_edge_grid_20261202'
ORDERFLOW_REF_SCREEN = 'orderflow_edge_grid_20261202_screen'
ORDERFLOW_REF_CONFIRM = 'orderflow_edge_grid_20261202_confirm'
ORDERFLOW_DEFAULT_PREREG = os.path.join(ROOT, 'docs', 'ORDERFLOW_EDGE_GRID_PREREG_20261202.md')
ORDERFLOW_WARMUP_START = '2016-10-01'
ORDERFLOW_SCREEN_START = '2017-01-01'
ORDERFLOW_RTY_SCREEN_START = '2017-09-01'
ORDERFLOW_SCREEN_END = '2022-12-31'
ORDERFLOW_SEALED_START = '2025-05-17'
ORDERFLOW_SEALED_END = '2026-06-14'
ORDERFLOW_PLACEBO_SEED = 248001
ORDERFLOW_JK_G = 8

MNQ_PT = 2.0
MNQ_COMM = 2.0

WORK_DIR = os.path.join(ROOT, 'scratch', 'edge_factory')
NODE_SIM = os.path.join(HERE, 'sim_universe.mjs')

DETECTOR_COVERAGE_SPEC = [
    {'detector': 'detectLevelFades', 'style_group': 'FADE', 'covers': 'RTH level fades across prior-day/week/month VA+H/L/C, Floor & Camarilla pivots, OR5, IB, ONH/ONL, Opens'},
    {'detector': 'detectIB', 'style_group': 'CONT', 'covers': 'Initial Balance 30-min breakout (IB_BULLISH / IB_BEARISH)'},
    {'detector': 'detectCStandalone', 'style_group': 'CONT', 'covers': 'First OR5 breakout with no prior A-signal (C_STANDALONE_UP / DOWN)'},
    {'detector': 'detectVAResp', 'style_group': 'FADE', 'covers': 'Inside-value non-open-drive PD_VAH/VAL fade (VALUE_AREA_RESPONSIVE_LONG / SHORT)'},
    {'detector': 'detectTRT', 'style_group': 'FADE', 'covers': 'Failed A+C reversal back through OR5 (TRT_LONG / SHORT)'},
    {'detector': 'detectBracketBreakout', 'style_group': 'CONT', 'covers': '5-day bracket breakout gated by NL30 (BRACKET_BREAKOUT_LONG / SHORT)'},
    {'detector': 'detectVwapMagnet', 'style_group': 'FADE', 'covers': 'RTH >= 1.5 sigma VWAP extension fade (VWAP_MAGNET_LONG / SHORT)'},
    {'detector': 'detectStopSweep', 'style_group': 'FADE', 'covers': 'Unconfluenced key-level sweep-and-reverse (STOP_SWEEP_RAW_LONG / SHORT)'},
    {'detector': 'detectCoilSurge', 'style_group': 'FADE', 'covers': 'Tight 15-bar low-vol coil + volume surge mean-reversion to VWAP (COIL_SURGE_LONG / SHORT; excluded in primary)'},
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
    """Refuse-to-run guard: requires an existing prereg file with 'Status: FROZEN'."""
    if not prereg_path:
        raise RuntimeError('Refusing to run outcome screen/confirm without --prereg <file> containing "Status: FROZEN"')
    if not os.path.exists(prereg_path):
        raise FileNotFoundError(f'Prereg file not found: {prereg_path}')
    with open(prereg_path, 'r', encoding='utf-8') as fh:
        txt = fh.read()
    if not re.search(r'^Status:\s*FROZEN\b', txt, flags=re.MULTILINE):
        raise RuntimeError(f'Refusing to run: prereg {prereg_path} does not declare "Status: FROZEN"')
    return txt


def _prereg_sha256(prereg_path):
    with open(prereg_path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _git_head():
    return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def require_clean_git_tree():
    st = subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    if st:
        raise RuntimeError(f'Refusing to run ledgered look on dirty git working tree:\n{st}')


def _ledger_count_looks(family, data_window, exclude_aborted=False):
    js = (
        "import { countLooks } from './scripts/lib/look_ledger.mjs';"
        "const o = JSON.parse(process.argv[1]);"
        "const r = await countLooks(o);"
        "console.log(JSON.stringify(r));"
        "process.exit(0);"
    )
    proc = subprocess.run(
        ['node', '-e', js, json.dumps({'family': family, 'dataWindow': data_window, 'excludeAborted': bool(exclude_aborted)})],
        cwd=ROOT, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'countLooks failed: {proc.stderr.strip()}')
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _ledger_log_look(payload):
    proc = subprocess.run(
        ['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'log_look failed: {proc.stderr.strip()}')
    res = json.loads(proc.stdout.strip().splitlines()[-1])
    if res.get('id') is None:
        raise RuntimeError(f"Refusing to run: look ref {payload.get('ref')} already exists in research_looks")
    return res['id']


def _ledger_spend_sealed_look(payload):
    js = (
        "import { spendSealedLook } from './scripts/lib/look_ledger.mjs';"
        "const o = JSON.parse(process.argv[1]);"
        "const id = await spendSealedLook(o);"
        "console.log(JSON.stringify({id}));"
        "process.exit(0);"
    )
    proc = subprocess.run(
        ['node', '-e', js, json.dumps(payload)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'spendSealedLook failed: {proc.stderr.strip()}')
    res = json.loads(proc.stdout.strip().splitlines()[-1])
    if res.get('id') is None:
        raise RuntimeError(f"Refusing to run: sealed look ref {payload.get('ref')} already spent in research_looks")
    return res['id']


class StubLedger:
    """In-memory one-shot ledger stub for unit tests and --synthetic-check (zero DB writes)."""
    def __init__(self):
        self.rows = []

    def count_looks(self, family, data_window):
        m = [r for r in self.rows if r['family'] == family and r['dataWindow'] == data_window]
        return {'rows': len(m), 'tests': sum(r.get('tests', 0) for r in m)}

    def log_look(self, payload):
        if any(r['ref'] == payload['ref'] for r in self.rows):
            raise RuntimeError(f"Refusing to run: look ref {payload['ref']} already exists")
        if any(r['family'] == payload['family'] and r['dataWindow'] == payload['dataWindow'] for r in self.rows):
            raise RuntimeError(f"Refusing to run: look already exists for ({payload['family']}, {payload['dataWindow']})")
        lid = len(self.rows) + 1
        self.rows.append({**payload, 'id': lid})
        return lid


def guard_and_log_one_shot_look(
    *,
    i_am_claude,
    prereg_path,
    family,
    data_window,
    ref,
    tests,
    label,
    require_clean_tree=True,
    ledger=None,
    extra_notes=None,
    sealed=False,
):
    """Enforce B9 preflight guards and log the one-shot look BEFORE computing any outcomes."""
    if not i_am_claude:
        raise RuntimeError('Refusing to run outcome screen/confirm without --i-am-claude')
    require_frozen_prereg(prereg_path)
    if require_clean_tree:
        require_clean_git_tree()
    prereg_sha = _prereg_sha256(prereg_path)
    git_head = _git_head()

    count_fn = ledger.count_looks if ledger is not None else _ledger_count_looks
    if ledger is not None:
        log_fn = ledger.log_look
    else:
        log_fn = _ledger_spend_sealed_look if sealed else _ledger_log_look

    if ledger is not None:
        cnt = count_fn(family, data_window)
        n_aborted = 0
    else:
        # A row annotated ABORTED_BEFORE_OUTCOME (crashed after logging, before any outcome existed; 2026-12-02 look 784) does not block
        # the rerun; the rerun gets its own ref (refs are unique). Every other row still refuses.
        cnt = count_fn(family, data_window, exclude_aborted=True)
        n_aborted = int(_ledger_count_looks(family, data_window).get('aborted', 0))
    if cnt.get('rows', 0) > 0:
        raise RuntimeError(f'Refusing to run: look already exists for family={family} dataWindow={data_window} (rows={cnt["rows"]})')
    if n_aborted:
        ref = f'{ref}_rerun{n_aborted}'

    notes = {'git_head': git_head, 'prereg_sha256': prereg_sha, **(extra_notes or {})}
    payload = {
        'family': family,
        'dataWindow': data_window,
        'kind': 'SEALED' if (sealed and ledger is not None) else 'EXPLORE',
        'tests': int(tests),
        'label': label,
        'script': 'scripts/edge_factory/retro.py',
        'prereg': os.path.relpath(os.path.abspath(prereg_path), ROOT) if os.path.isabs(prereg_path) else prereg_path,
        'ref': ref,
        'notes': notes,
    }
    look_id = log_fn(payload)
    return {'look_id': look_id, 'ref': ref, 'git_head': git_head, 'prereg_sha256': prereg_sha}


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

    sess_meta = df.groupby('d_str', sort=True).agg(
        contract=('contract', 'first'),
        roll=('roll', 'any'),
    )
    prev_ct = sess_meta['contract'].shift(1)
    sess_meta['prevContractSame'] = (sess_meta['contract'] == prev_ct) & (~sess_meta['roll'])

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
    exclude_coil_surge=True,
):
    """Run real backtest_unified.js detectors via sim_universe.mjs over 10-year stitched NQ."""
    bars_jsonl = os.path.join(work_dir, '_sim_bars_nq.jsonl')
    fires_jsonl = os.path.join(work_dir, '_sim_fires_nq.jsonl')
    _assert_worktree_path(bars_jsonl)
    _assert_worktree_path(fires_jsonl)

    export_nq_sessions_for_sim(st_nq, bars_jsonl, start_date='2016-09-09', end_date=end_date)
    cmd = ['node', NODE_SIM, '--in', bars_jsonl, '--out', fires_jsonl, '--resolve' if resolve_outcomes else '--detect-only']
    if exclude_coil_surge:
        cmd.append('--exclude-coil-surge')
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


def _fire_utc_series(fires_df, tod_col='tod'):
    """Convert (eff_session_date/date, tod) to UTC timestamp, handling evening GLX (tod >= 1080 on prev day)."""
    tods = pd.to_numeric(fires_df[tod_col], errors='coerce')
    valid = tods.notna()
    out = pd.Series(pd.NaT, index=fires_df.index, dtype='datetime64[ns, UTC]')
    if not valid.any():
        return out
    d_col = 'eff_session_date' if 'eff_session_date' in fires_df.columns else 'date'
    base_d = pd.to_datetime(fires_df.loc[valid, d_col].astype(str))
    t_int = tods.loc[valid].astype(int)
    day_shift = pd.to_timedelta(np.where(t_int >= 1080, -1, 0), unit='D')
    ts_et = (base_d + day_shift + pd.to_timedelta(t_int, unit='m')).dt.tz_localize(F2.ET, ambiguous='infer', nonexistent='shift_forward')
    out.loc[valid] = ts_et.dt.tz_convert('UTC')
    return out


def compute_f3_causal_tape_bias(fires_df, m_min=F3_M_MIN):
    """Causal intraday setup tape using UTC exit_ts < fire_utc_ts (B8, hr-020)."""
    n = len(fires_df)
    if n == 0 or 'pnl' not in fires_df.columns or ('exit_tod' not in fires_df.columns and 'exit_utc' not in fires_df.columns):
        return np.full(n, 'NEUTRAL', dtype=object)

    bias = np.full(n, 'NEUTRAL', dtype=object)
    d_col = 'eff_session_date' if 'eff_session_date' in fires_df.columns else 'date'
    dates = fires_df[d_col].astype(str).to_numpy()
    fire_s = pd.to_datetime(fires_df['fire_utc'], utc=True) if 'fire_utc' in fires_df.columns else _fire_utc_series(fires_df, 'tod')
    fire_ns = fire_s.dt.as_unit('ns').astype('int64').to_numpy()
    exit_s = pd.to_datetime(fires_df['exit_utc'], utc=True) if 'exit_utc' in fires_df.columns else _fire_utc_series(fires_df, 'exit_tod')
    exit_ok = exit_s.notna().to_numpy()
    exit_ns = np.where(exit_ok, exit_s.dt.as_unit('ns').astype('int64').to_numpy(), np.iinfo(np.int64).max)
    dirs = fires_df['direction'].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)

    for _, idx_arr in pd.Series(np.arange(n)).groupby(dates, sort=False):
        idxs = idx_arr.to_numpy(int)
        for i in idxs:
            t_cur = fire_ns[i]
            resolved = [j for j in idxs if exit_ok[j] and exit_ns[j] < t_cur]
            if len(resolved) < m_min:
                continue
            long_pnl = sum(pnls[j] for j in resolved if dirs[j] == 'LONG')
            short_pnl = sum(pnls[j] for j in resolved if dirs[j] == 'SHORT')
            if long_pnl > short_pnl and long_pnl > 0:
                bias[i] = 'BULL'
            elif short_pnl > long_pnl and short_pnl > 0:
                bias[i] = 'BEAR'
    return bias


def default_grid_arms(include_rty=False, include_fx=False, fx_mode='DX'):
    """Pre-registered retro grid across three BH families A (13), B (<=4), C (2) (B1, B7, B10)."""
    arms = [
        # Family A: LEAD / Simulated-Universe Setup Book (m_A = 13)
        {'num': 1,  'id': 'F1_RIDE_L5',     'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 5,  'restart': 'cusum_sym',    'screen_start': SCREEN_START},
        {'num': 2,  'id': 'F1_RIDE_L10',    'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 10, 'restart': 'cusum_sym',    'screen_start': SCREEN_START},
        {'num': 3,  'id': 'F1_RIDE_L20',    'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 20, 'restart': 'cusum_sym',    'screen_start': SCREEN_START},
        {'num': 4,  'id': 'F1_RIDE_L10_CD', 'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 10, 'restart': 'cooldown_pos', 'screen_start': SCREEN_START},
        {'num': 5,  'id': 'F1_FADE_L10',    'bh_family': 'A', 'family': 'F1',       'variant': 'FADE', 'lookback': 10, 'restart': 'cusum_sym',    'screen_start': SCREEN_START},
        {'num': 6,  'id': 'F2_COMPOSITE',   'bh_family': 'A', 'family': 'F2',       'signal': 'f2_bias',         'screen_start': SCREEN_START},
        {'num': 7,  'id': 'F2_ES_NQ_REL',   'bh_family': 'A', 'family': 'F2',       'signal': 'sig_es_nq_rel',   'screen_start': SCREEN_START},
        {'num': 8,  'id': 'F2_VX_SLOPE',    'bh_family': 'A', 'family': 'F2',       'signal': 'sig_vx_contango', 'screen_start': SCREEN_START},
        {'num': 9,  'id': 'F2_HTF_TREND',   'bh_family': 'A', 'family': 'F2',       'signal': 'sig_htf_trend',   'screen_start': SCREEN_START},
        {'num': 13, 'id': 'F3_TAPE_M2',     'bh_family': 'A', 'family': 'F3',       'm_min': 2,                  'screen_start': SCREEN_START},
        {'num': 14, 'id': 'COMB_F1_AND_F2', 'bh_family': 'A', 'family': 'COMBINED', 'mode': 'f1_and_f2',         'screen_start': SCREEN_START},
        {'num': 15, 'id': 'COMB_F1_F2_F3',  'bh_family': 'A', 'family': 'COMBINED', 'mode': 'f1_f2_f3',          'screen_start': SCREEN_START},
        {'num': 16, 'id': 'COMB_F2_SW_F1',  'bh_family': 'A', 'family': 'COMBINED', 'mode': 'f2_switch_f1',      'screen_start': SCREEN_START},
    ]
    # Family B: Fresh-Input Setup Book (m_B <= 4)
    if include_rty:
        arms.append({'num': 10, 'id': 'F2_RTY_REL', 'bh_family': 'B', 'family': 'F2', 'signal': 'sig_rty_rel', 'screen_start': RTY_SCREEN_START})
    if include_fx:
        fx_id = 'F2_6E' if fx_mode == '6E' else 'F2_DX'
        arms.append({'num': 11, 'id': fx_id, 'bh_family': 'B', 'family': 'F2', 'signal': 'sig_fx', 'screen_start': SCREEN_START})
    if include_rty or include_fx:
        b_start = RTY_SCREEN_START if include_rty else SCREEN_START
        arms.append({'num': 12, 'id': 'F2_COMPOSITE_X', 'bh_family': 'B', 'family': 'F2', 'signal': 'f2_bias_x', 'screen_start': b_start})
        arms.append({'num': 17, 'id': 'COMB_F1_AND_F2X', 'bh_family': 'B', 'family': 'COMBINED', 'mode': 'f1_and_f2x', 'screen_start': b_start})
    # Family C: Direct Market Direction Diagnostic (m_C = 2)
    c_start = RTY_SCREEN_START if include_rty else SCREEN_START
    arms.extend([
        {'num': 18, 'id': 'F2T_RTH', 'bh_family': 'C', 'family': 'F2T', 'kind': 'OPEN_0925', 'bias_col': 'f2_bias_x', 'screen_start': c_start},
        {'num': 19, 'id': 'F2T_GLX', 'bh_family': 'C', 'family': 'F2T', 'kind': 'OPEN_1755', 'bias_col': 'f2_bias_x', 'screen_start': c_start},
    ])
    return sorted(arms, key=lambda a: a['num'])


def orderflow_grid_arms():
    """Pre-registered order-flow grid (row 248, Section 5): one BH family A, m = 12."""
    return [
        {'num': 1,  'id': 'F1_RIDE_L5',      'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 5,  'restart': 'cusum_sym',    'unit_col': 'unit_dir', 'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 2,  'id': 'F1_RIDE_L10',     'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 10, 'restart': 'cusum_sym',    'unit_col': 'unit_dir', 'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 3,  'id': 'F1_RIDE_L20',     'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 20, 'restart': 'cusum_sym',    'unit_col': 'unit_dir', 'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 4,  'id': 'F1_RIDE_L10_CD',  'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 10, 'restart': 'cooldown_pos', 'unit_col': 'unit_dir', 'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 5,  'id': 'F1_FADE_L10',     'bh_family': 'A', 'family': 'F1',       'variant': 'FADE', 'lookback': 10, 'restart': 'cusum_sym',    'unit_col': 'unit_dir', 'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 6,  'id': 'F1_RIDE_L10_DIR', 'bh_family': 'A', 'family': 'F1',       'variant': 'RIDE', 'lookback': 10, 'restart': 'cusum_sym',    'unit_col': 'sess_dir', 'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 7,  'id': 'F2_HTF_TREND',    'bh_family': 'A', 'family': 'F2',       'signal': 'sig_htf_trend',   'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 8,  'id': 'F2_COMPOSITE',    'bh_family': 'A', 'family': 'F2',       'signal': 'f2_bias',         'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 9,  'id': 'F2_COMPOSITE_X',  'bh_family': 'A', 'family': 'F2',       'signal': 'f2_bias_x',       'screen_start': ORDERFLOW_RTY_SCREEN_START},
        {'num': 10, 'id': 'F3_TAPE_M2',      'bh_family': 'A', 'family': 'F3',       'm_min': 2,                  'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 11, 'id': 'COMB_F1_AND_F2',  'bh_family': 'A', 'family': 'COMBINED', 'mode': 'f1_and_f2',         'screen_start': ORDERFLOW_SCREEN_START},
        {'num': 12, 'id': 'COMB_F2_SW_F1',   'bh_family': 'A', 'family': 'COMBINED', 'mode': 'f2_switch_f1',      'screen_start': ORDERFLOW_SCREEN_START},
    ]


def _align_f2_to_fires(fires_df, f2_df):
    """Strictly causal backward merge_asof from F2 decision_ts to fire UTC timestamp (cv-118, B8)."""
    if len(fires_df) == 0 or len(f2_df) == 0:
        return pd.DataFrame(index=fires_df.index)
    fire_utc = _fire_utc_series(fires_df, 'tod').dt.as_unit('us')
    left = pd.DataFrame({'fts': fire_utc, '_ord': np.arange(len(fires_df))}).sort_values('fts')
    right = f2_df.sort_values('decision_ts').copy()
    right['decision_ts'] = pd.to_datetime(right['decision_ts'], utc=True).dt.as_unit('us')
    m = pd.merge_asof(left, right, left_on='fts', right_on='decision_ts', direction='backward').sort_values('_ord')
    return m.drop(columns=['fts', '_ord']).reset_index(drop=True)


def _attach_s2_timestamps(df, use_utc=False):
    if not use_utc:
        df['fired_ts'] = pd.to_datetime(df['date']) + pd.to_timedelta(df['tod'].astype(int), unit='m')
        df['exit_abs'] = df['fired_ts'] + pd.to_timedelta(df.get('bars_held', pd.Series(10, index=df.index)).fillna(10).astype(int), unit='m')
        return df
    f_utc = pd.to_datetime(df['fire_utc'], utc=True) if 'fire_utc' in df.columns else _fire_utc_series(df, 'tod')
    if 'exit_utc' in df.columns:
        e_utc = pd.to_datetime(df['exit_utc'], utc=True)
    elif 'exit_tod' in df.columns:
        e_utc = _fire_utc_series(df, 'exit_tod')
    else:
        e_utc = f_utc + pd.to_timedelta(df.get('bars_held', pd.Series(10, index=df.index)).fillna(10).astype(int), unit='m')
    df['fired_ts'] = f_utc.dt.tz_convert(F2.ET).dt.tz_localize(None)
    df['exit_abs'] = e_utc.dt.tz_convert(F2.ET).dt.tz_localize(None)
    return df


def _s2_baseline_mask(fires_df, use_utc=False):
    """Run repo's real S2 day switch (adaptive_switch.run_s2_day_switch, hr-022) on fires_df."""
    if len(fires_df) == 0:
        return np.zeros(0, dtype=bool)
    all_days = sorted(fires_df['eff_session_date'].astype(str).unique().tolist())
    df = fires_df.copy()
    df['y'] = df['pnl'].astype(float)
    df = _attach_s2_timestamps(df, use_utc=use_utc)
    return AS.run_s2_day_switch(df, all_days, k_scale=0.75, cap_at_s1=True)


def _s2_calendar_unit_states(fires_df, all_days, use_utc=False):
    """Compute S2's causal unit ON state over full session calendar all_days (for unmasked episodes)."""
    all_days = list(all_days)
    if len(fires_df) == 0:
        return {}
    df = fires_df.copy()
    df['y'] = df['pnl'].astype(float)
    df = _attach_s2_timestamps(df, use_utc=use_utc)
    day_idx_map = {d: i for i, d in enumerate(all_days)}
    n_days = len(all_days)
    all_days_full = sorted(df['eff_session_date'].astype(str).unique().tolist())
    win_set = set(all_days)
    out = {}
    for u, g in df.groupby('unit_dir', sort=True):
        taken_u = AS.simulate_rate_scaled_unit(g.reset_index(drop=True), all_days_full, k_scale=0.75, cap_at_s1=True)
        u_dates = g['eff_session_date'].astype(str).to_numpy()
        active_on = pd.Series(taken_u).groupby(u_dates, sort=True).any()
        act_dict = active_on.to_dict()
        cal = np.ones(n_days, dtype=bool)
        cur = True
        first_d = all_days[0] if n_days else ''
        for d_prev in sorted(act_dict):
            if d_prev < first_d:
                cur = bool(act_dict[d_prev])
            else:
                break
        for t, d in enumerate(all_days):
            if d in act_dict:
                cur = bool(act_dict[d])
            cal[t] = cur
        out[u] = cal
    return out


def _f1_calendar_unit_states(unit_logs, all_days, variant='RIDE'):
    """Forward-fill F1 unit causal state onto full session calendar all_days (B4)."""
    all_days = list(all_days)
    n_days = len(all_days)
    init_state = (variant == 'RIDE')
    first_d = all_days[0] if n_days else ''
    out = {}
    for u, df_log in unit_logs.items():
        d_arr = df_log['date'].astype(str).to_numpy()
        on_arr = df_log['on'].to_numpy(bool)
        after_arr = df_log['state_after'].to_numpy(bool) if 'state_after' in df_log.columns else np.concatenate([on_arr[1:], [on_arr[-1]]])
        by_d = {d_arr[i]: (bool(on_arr[i]), bool(after_arr[i])) for i in range(len(d_arr))}
        cal = np.empty(n_days, dtype=bool)
        cur = init_state
        for i in range(len(d_arr)):
            if d_arr[i] < first_d:
                cur = bool(after_arr[i])
            else:
                break
        for t, d in enumerate(all_days):
            if d in by_d:
                cal[t] = by_d[d][0]
                cur = by_d[d][1]
            else:
                cal[t] = cur
        out[u] = cal
    return out


def compute_arm_masks(fires_df, f2_df, arms, veto_style_only=True, veto_base='S2', use_utc=False):
    """Compute effective per-fire boolean ON masks (B2: S2 & veto for F2/F3, override for F1/COMB; or ALWAYS-ON for orderflow)."""
    n = len(fires_df)
    s2_mask = _s2_baseline_mask(fires_df, use_utc=use_utc)
    base_veto_mask = np.ones(n, dtype=bool) if veto_base == 'ALWAYS_ON' else s2_mask
    f2_aligned = _align_f2_to_fires(fires_df, f2_df)
    f3_bias = compute_f3_causal_tape_bias(fires_df, m_min=F3_M_MIN)

    dirs = fires_df['direction'].astype(str).to_numpy()
    styles = fires_df['style_group'].astype(str).to_numpy()

    def veto_from_bias(bias_arr, style_only=True):
        ok = np.ones(n, dtype=bool)
        if style_only:
            ok &= ~((bias_arr == 'BULL') & (styles == 'FADE') & (dirs == 'SHORT'))
            ok &= ~((bias_arr == 'BEAR') & (styles == 'FADE') & (dirs == 'LONG'))
        else:
            ok &= ~((bias_arr == 'BULL') & (dirs == 'SHORT'))
            ok &= ~((bias_arr == 'BEAR') & (dirs == 'LONG'))
        return ok

    def veto_from_sign(sig_arr, style_only=True):
        b = np.where(sig_arr > 0, 'BULL', np.where(sig_arr < 0, 'BEAR', 'NEUTRAL'))
        return veto_from_bias(b, style_only=style_only)

    f1_cache = {}
    def get_f1(variant, lookback, restart, unit_col='unit_dir'):
        key = (variant, lookback, restart, unit_col)
        if key not in f1_cache:
            f1_cache[key] = F1.build_f1_macro_masks(
                fires_df, unit_col=unit_col, variant=variant, lookback=lookback, restart_rule=restart
            )
        return f1_cache[key]

    f2_bias_arr = f2_aligned['f2_bias'].fillna('NEUTRAL').to_numpy() if 'f2_bias' in f2_aligned.columns else np.full(n, 'NEUTRAL', dtype=object)
    f2_biasx_arr = f2_aligned['f2_bias_x'].fillna('NEUTRAL').to_numpy() if 'f2_bias_x' in f2_aligned.columns else f2_bias_arr
    f2_comp_veto = veto_from_bias(f2_bias_arr, style_only=veto_style_only)
    f2_compx_veto = veto_from_bias(f2_biasx_arr, style_only=veto_style_only)
    f2_dir_switch = veto_from_bias(f2_bias_arr, style_only=False)  # Arm 16: veto_style_only=False (B10)
    f3_veto = veto_from_bias(f3_bias, style_only=False)

    arm_masks = {}
    veto_masks = {}
    arm_logs = {}
    for arm in arms:
        aid = arm['id']
        fam = arm['family']
        if fam == 'F2T':
            continue
        if fam == 'F1':
            m, logs = get_f1(arm.get('variant', 'RIDE'), arm.get('lookback', 10), arm.get('restart', 'cusum_sym'), unit_col=arm.get('unit_col', 'unit_dir'))
            arm_masks[aid] = m
            arm_logs[aid] = logs
        elif fam == 'F2':
            sig_col = arm['signal']
            if sig_col == 'f2_bias':
                vm = f2_comp_veto.copy()
            elif sig_col == 'f2_bias_x':
                vm = f2_compx_veto.copy()
            else:
                vals = f2_aligned[sig_col].fillna(0).to_numpy(int) if sig_col in f2_aligned.columns else np.zeros(n, dtype=int)
                vm = veto_from_sign(vals, style_only=veto_style_only)
            veto_masks[aid] = vm
            arm_masks[aid] = base_veto_mask & vm
        elif fam == 'F3':
            veto_masks[aid] = f3_veto.copy()
            arm_masks[aid] = base_veto_mask & f3_veto
        elif fam == 'COMBINED':
            f1_m, logs = get_f1('RIDE', 10, 'cusum_sym')
            mode = arm['mode']
            if mode == 'f1_and_f2':
                arm_masks[aid] = f1_m & f2_comp_veto
                veto_masks[aid] = f2_comp_veto
                arm_logs[aid] = logs
            elif mode == 'f1_and_f2x':
                arm_masks[aid] = f1_m & f2_compx_veto
                veto_masks[aid] = f2_compx_veto
                arm_logs[aid] = logs
            elif mode == 'f1_f2_f3':
                arm_masks[aid] = f1_m & f2_comp_veto & f3_veto
                veto_masks[aid] = f2_comp_veto & f3_veto
                arm_logs[aid] = logs
            elif mode == 'f2_switch_f1':
                f1_dir_m, dir_logs = get_f1('RIDE', 10, 'cusum_sym', unit_col='sess_dir')
                arm_masks[aid] = f1_dir_m & f2_dir_switch
                veto_masks[aid] = f2_dir_switch
                arm_logs[aid] = dir_logs
            else:
                raise ValueError(f'Unknown combined mode: {mode}')
        else:
            raise ValueError(f'Unknown family: {fam}')

    f1_l10_m, _ = get_f1('RIDE', 10, 'cusum_sym')
    return {
        's2_mask': s2_mask,
        'f1_l10_mask': f1_l10_m,
        'arm_masks': arm_masks,
        'veto_masks': veto_masks,
        'arm_logs': arm_logs,
        'f2_aligned': f2_aligned,
        'f3_bias': f3_bias,
    }


def compute_benchmarks(fires_df, f2_df, f2_aligned, st_nq=None, nq_moves=None):
    """Compute causal Amendment A benchmarks B_TREND, B_HTF, B_LONG_ONLY, and raw NQ RTH session P&L."""
    dirs = fires_df['direction'].astype(str).to_numpy() if len(fires_df) else np.empty(0, dtype=object)

    # 1. RTH session open-to-close NQ moves (pts) from st_nq (or nq_moves fallback for synthetic tests)
    rth_pts = {}
    if st_nq is not None and len(st_nq):
        et = st_nq.index.tz_convert(F2.ET)
        etm = et.hour * 60 + et.minute
        rth = st_nq[(etm >= 570) & (etm < 960)].copy()
        rth['d_str'] = pd.DatetimeIndex(rth['trade_date']).strftime('%Y-%m-%d')
        for d_s, g in rth.groupby('d_str', sort=True):
            if len(g):
                rth_pts[d_s] = float(g['close'].iloc[-1] - g['open'].iloc[0])
    elif nq_moves is not None:
        rth_pts = {str(k): float(v) for k, v in nq_moves.items()}

    # J181 fix 2: Globex session [18:00..09:29 ET) moves (pts) per trade_date, so F2T_GLX's up / down
    # split is judged on Globex moves, never RTH ones (hr-002, hr-039). Synthetic fallback: rth_pts.
    glx_pts = {}
    if st_nq is not None and len(st_nq):
        glx = st_nq[(etm >= 1080) | (etm < 570)].copy()
        glx['d_str'] = pd.DatetimeIndex(glx['trade_date']).strftime('%Y-%m-%d')
        for d_s, g in glx.groupby('d_str', sort=True):
            if len(g):
                glx_pts[d_s] = float(g['close'].iloc[-1] - g['open'].iloc[0])
    else:
        glx_pts = dict(rth_pts)

    # B_TREND: prior session direction -> take only fires matching prior session sign
    sorted_rth_days = sorted(rth_pts)
    prior_dir_by_day = {}
    for i, d_s in enumerate(sorted_rth_days):
        if i == 0:
            prior_dir_by_day[d_s] = 0
        else:
            mv = rth_pts[sorted_rth_days[i - 1]]
            prior_dir_by_day[d_s] = 1 if mv > 0 else (-1 if mv < 0 else 0)

    if len(fires_df):
        f_dates = fires_df['eff_session_date'].astype(str).to_numpy()
        p_dirs = np.array([prior_dir_by_day.get(d, 0) for d in f_dates], dtype=int)
        b_trend_mask = ((p_dirs == 1) & (dirs == 'LONG')) | ((p_dirs == -1) & (dirs == 'SHORT'))

        htf_sig = f2_aligned['sig_htf_trend'].fillna(0).to_numpy(int) if 'sig_htf_trend' in f2_aligned.columns else np.zeros(len(fires_df), dtype=int)
        b_htf_mask = ((htf_sig == 1) & (dirs == 'LONG')) | ((htf_sig == -1) & (dirs == 'SHORT'))

        b_long_mask = (dirs == 'LONG')
    else:
        b_trend_mask = np.zeros(0, dtype=bool)
        b_htf_mask = np.zeros(0, dtype=bool)
        b_long_mask = np.zeros(0, dtype=bool)

    return {
        'b_trend_mask': b_trend_mask,
        'b_htf_mask': b_htf_mask,
        'b_long_mask': b_long_mask,
        'rth_pts': rth_pts,
        'glx_pts': glx_pts,
    }


def _arm_bnq_daily_pnl(arm, sub_days, rth_pts, f2_df, arm_logs=None, fires_df=None):
    """Causal B_NQ daily P&L: hold 1 MNQ in the rule's pre-session net bias (+1 if no bias) (A2)."""
    days = list(sub_days)
    # Build OPEN_0925 F2 lookup by date
    f2_open = f2_df[f2_df['kind'] == 'OPEN_0925'].copy() if len(f2_df) else pd.DataFrame()
    if len(f2_open):
        f2_open['d_str'] = pd.to_datetime(f2_open['trade_date']).dt.strftime('%Y-%m-%d')
        f2_open = f2_open.drop_duplicates(subset=['d_str'], keep='last').set_index('d_str')

    bias_by_day = {d: 1 for d in days}  # default: long 1 MNQ when veto/rule has no pre-session bias
    fam = arm['family']
    if fam == 'F2' and len(f2_open):
        sig = arm['signal']
        for d in days:
            if d in f2_open.index:
                val = f2_open.loc[d, sig] if sig in f2_open.columns else 0
                if sig in ('f2_bias', 'f2_bias_x'):
                    bias_by_day[d] = 1 if val == 'BULL' else (-1 if val == 'BEAR' else 1)
                else:
                    v = float(val) if pd.notna(val) else 0.0
                    bias_by_day[d] = 1 if v > 0 else (-1 if v < 0 else 1)
    elif fam in ('F1', 'COMBINED') and arm_logs:
        f1_cal = _f1_calendar_unit_states(arm_logs, days, variant=arm.get('variant', 'RIDE'))
        for t, d in enumerate(days):
            n_l = sum(1 for u, arr in f1_cal.items() if 'LONG' in u and arr[t])
            n_s = sum(1 for u, arr in f1_cal.items() if 'SHORT' in u and arr[t])
            if n_l > n_s:
                s = 1
            elif n_s > n_l:
                s = -1
            else:
                s = 1
            if fam == 'COMBINED' and len(f2_open) and d in f2_open.index:
                bcol = 'f2_bias_x' if arm.get('mode') == 'f1_and_f2x' else 'f2_bias'
                fb = f2_open.loc[d, bcol] if bcol in f2_open.columns else 'NEUTRAL'
                if fb == 'BULL':
                    s = 1
                elif fb == 'BEAR':
                    s = -1
            bias_by_day[d] = s

    vals = []
    for d in days:
        pts = rth_pts.get(d, 0.0)
        if d not in rth_pts:
            vals.append(0.0)
        else:
            vals.append(bias_by_day[d] * pts * MNQ_PT - MNQ_COMM)
    return pd.Series(vals, index=days, dtype=float)


def _compute_conditional_tags(fires_df, f2_df, st_nq=None, target_dates=None):
    """Compute causal conditioning columns for Family A LEAD reporting: s_lean, vix1d_high, va_ib (B1)."""
    n = len(fires_df)
    if n == 0:
        return pd.DataFrame(index=fires_df.index)
    f_dates = fires_df['eff_session_date'].astype(str).to_numpy()
    want_set = set(target_dates) if target_dates is not None else set(f_dates)

    # 1. s_lean: prefer htf_dir/preds_NQ.parquet if available, else causal HTFD.lean on f2_df htf_ret_20d
    s_lean_by_day = {}
    preds_p = os.path.join(FB.SM, 'htf_dir', 'preds_NQ.parquet')
    if os.path.exists(preds_p):
        try:
            pr = pd.read_parquet(preds_p, columns=['decision_ts', 'trade_date', 's_lean'])
            pr['d_str'] = pd.to_datetime(pr['trade_date']).dt.strftime('%Y-%m-%d')
            # J181 fix 3 (cv-118): only blocks decided at or before that session's 09:30 ET open, so the
            # 10:00 / 14:00 ET blocks never leak onto morning RTH fires.
            open_utc = (pd.to_datetime(pr['d_str']) + pd.Timedelta(minutes=570)).dt.tz_localize(F2.ET).dt.tz_convert('UTC')
            dts = pd.to_datetime(pr['decision_ts'], utc=True)
            pr = pr[dts.dt.as_unit('ns') <= open_utc.dt.as_unit('ns')].assign(_ts=dts).sort_values('_ts')
            s_lean_by_day = pr.groupby('d_str')['s_lean'].last().to_dict()
        except Exception:
            s_lean_by_day = {}
    if not s_lean_by_day and len(f2_df) and 'htf_ret_20d' in f2_df.columns:
        f2_open = f2_df[f2_df['kind'] == 'OPEN_0925'].sort_values('trade_date').copy()
        if len(f2_open):
            sess = np.arange(len(f2_open))
            sl = HTFD.lean(f2_open['htf_ret_20d'].to_numpy(float), sess)
            s_lean_by_day = dict(zip(pd.to_datetime(f2_open['trade_date']).dt.strftime('%Y-%m-%d'), sl))
    s_lean_arr = np.array([s_lean_by_day.get(d, np.nan) for d in f_dates], dtype=float)
    s_lean_tag = np.where(np.isfinite(s_lean_arr), np.where(s_lean_arr > 0, 'pos', 'nonpos'), 'unavail')

    # 2. vix1d_high: causal 60-day >=2/3 rank of prior-session VIX1D/VIX from scratch/iv CSVs
    vix1d_by_day = {}
    iv_base = FB.ROOT if os.path.exists(os.path.join(FB.ROOT, 'scratch', 'iv', 'iv_daily_VIX1D.csv')) else OU.DATA_ROOT
    v1_p = os.path.join(iv_base, 'scratch', 'iv', 'iv_daily_VIX1D.csv')
    vx_p = os.path.join(iv_base, 'scratch', 'iv', 'iv_daily_VIX.csv')
    if os.path.exists(v1_p) and os.path.exists(vx_p):
        d1 = pd.read_csv(v1_p, usecols=['trade_date', 'close']).rename(columns={'close': 'v1'})
        dv = pd.read_csv(vx_p, usecols=['trade_date', 'close']).rename(columns={'close': 'vx'})
        m = d1.merge(dv, on='trade_date', how='inner').sort_values('trade_date')
        m = m[(m['v1'] > 0) & (m['vx'] > 0)].reset_index(drop=True)
        dates_v = m['trade_date'].astype(str).tolist()
        ratios = (m['v1'] / m['vx']).to_numpy(float)
        flags = {dates_v[i]: ('high' if float((ratios[i - 60:i] < ratios[i]).mean()) >= 2.0 / 3.0 else 'normal') for i in range(60, len(dates_v))}
        for d in sorted(set(f_dates)):
            k = int(np.searchsorted(dates_v, d, side='left')) - 1
            vix1d_by_day[d] = flags.get(dates_v[k], 'unavail') if k >= 60 else 'unavail'
    vix1d_tag = np.array([vix1d_by_day.get(d, 'unavail') for d in f_dates], dtype=object)

    # 3. va_ib: causal VA_IB regime from st_nq + prior_rth_levels via va_ib_regime.py
    va_ib_tag = np.full(n, 'unavail', dtype=object)
    if st_nq is not None and len(st_nq):
        st_lv = st_nq
        if 'rth' not in st_lv.columns or 'etmin' not in st_lv.columns:
            st_lv = st_nq.copy()
            et_lv = st_lv.index.tz_convert(F2.ET)
            st_lv['etmin'] = et_lv.hour * 60 + et_lv.minute
            st_lv['rth'] = (st_lv['etmin'] >= 570) & (st_lv['etmin'] < 960)
        lv = FB.prior_rth_levels(st_lv)
        va_map = {}
        for td_idx, r in lv.iterrows():
            if pd.notna(r.get('pd_vah')) and pd.notna(r.get('pd_val')):
                va_map[pd.Timestamp(td_idx).strftime('%Y-%m-%d')] = {
                    'poc': float(r['pd_poc']) if pd.notna(r.get('pd_poc')) else 0.0,
                    'vah': float(r['pd_vah']),
                    'val': float(r['pd_val']),
                    'pdh': float(r['pd_rth_high']),
                    'pdl': float(r['pd_rth_low']),
                    'pdc': float(r['pd_rth_close']),
                }
        sorted_va_dates = sorted(va_map.keys())
        sub_st = st_nq.copy()
        sub_st['d_str'] = pd.DatetimeIndex(sub_st['trade_date']).strftime('%Y-%m-%d')
        want_days = want_set
        sub_st = sub_st[sub_st['d_str'].isin(want_days)]
        bars_by_day = {}
        for d_s, g in sub_st.groupby('d_str', sort=True):
            ge = g.index.tz_convert(F2.ET)
            bars_by_day[d_s] = {
                'ts_sec': (g.index.as_unit('ns').asi8 // 1_000_000_000).astype(np.int64),
                'et_min': (ge.hour * 60 + ge.minute).astype(np.int32),
                'open': g['open'].to_numpy(float),
                'high': g['high'].to_numpy(float),
                'low': g['low'].to_numpy(float),
                'close': g['close'].to_numpy(float),
                'vol': g['volume'].to_numpy(float),
            }
        fire_sec = (_fire_utc_series(fires_df, 'tod').dt.as_unit('ns').astype('int64') // 1_000_000_000).to_numpy()
        for i in range(n):
            d_s = f_dates[i]
            if d_s not in want_days:
                continue
            db = bars_by_day.get(d_s)
            pv = va_map.get(d_s)
            if db is not None and pv is not None:
                reg, _, _ = VAIB.compute_causal_va_ib(db, pv, int(fire_sec[i]), 'RTH')
                va_ib_tag[i] = reg

    return pd.DataFrame({
        'cond_s_lean': s_lean_tag,
        'cond_vix1d': vix1d_tag,
        'cond_va_ib': va_ib_tag,
    }, index=fires_df.index)


def _retro_jackknife(d, jk_g=None):
    arr = np.asarray(d, dtype=float)
    n = len(arr)
    if jk_g is not None:
        g = int(jk_g)
        req = min(g, max(2, n // 7))
        return SS.jackknife_daily_diff(arr, G=g, adaptive_G=(n < g * 7), require_min_g=req)
    g = RETRO_JK_G if n >= RETRO_MIN_N else SS.SEQ_JK_G
    req = RETRO_JK_G if n >= RETRO_MIN_N else min(8, max(2, n // 7))
    return SS.jackknife_daily_diff(arr, G=g, adaptive_G=(n < RETRO_MIN_N), require_min_g=req)


def _build_f2_minute_grid(f2_df, fires_df, scr_days, full_session=False):
    """Map causal F2 decisions onto uniform (N, 390) RTH or (N, 1320) full CME session grid."""
    n_days = len(scr_days)
    n_mins = 1320 if full_session else 390
    cols = ['f2_bias', 'f2_bias_x', 'sig_es_nq_rel', 'sig_vx_contango', 'sig_htf_trend', 'sig_rty_rel', 'sig_fx']
    grids = {c: np.full((n_days, n_mins), 'NEUTRAL' if 'bias' in c else 0, dtype=object if 'bias' in c else np.int8) for c in cols}

    if len(f2_df) == 0:
        return grids
    d_rep = np.repeat(np.array(scr_days, dtype=object), n_mins)
    tod_tile = (np.arange(1320, dtype=int) + 1080) % 1440 if full_session else np.arange(570, 960, dtype=int)
    t_rep = np.tile(tod_tile, n_days)
    probe = pd.DataFrame({'date': d_rep, 'eff_session_date': d_rep, 'tod': t_rep})
    aligned = _align_f2_to_fires(probe, f2_df)
    for c in cols:
        if c in aligned.columns:
            if 'bias' in c:
                vals = aligned[c].fillna('NEUTRAL').to_numpy(object).reshape(n_days, n_mins)
            else:
                vals = aligned[c].fillna(0).to_numpy(np.int8).reshape(n_days, n_mins)
            grids[c] = vals
    return grids


def _build_f3_minute_grid(fires_df, scr_days, m_min=F3_M_MIN, full_session=False):
    """Build exact causal F3 (N, 390) or (N, 1320) minute grid step-held from exit_tod + 1 (B4)."""
    n_days = len(scr_days)
    n_mins = 1320 if full_session else 390
    grid = np.full((n_days, n_mins), 'NEUTRAL', dtype=object)
    if len(fires_df) == 0 or 'pnl' not in fires_df.columns or 'exit_tod' not in fires_df.columns:
        return grid

    day_idx = {d: i for i, d in enumerate(scr_days)}
    d_col = 'eff_session_date' if 'eff_session_date' in fires_df.columns else 'date'
    dates = fires_df[d_col].astype(str).to_numpy()
    dirs = fires_df['direction'].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)
    exit_tods = pd.to_numeric(fires_df['exit_tod'], errors='coerce').to_numpy(float)

    for d_s, idx_arr in pd.Series(np.arange(len(fires_df))).groupby(dates, sort=False):
        s_i = day_idx.get(d_s)
        if s_i is None:
            continue
        idxs = idx_arr.to_numpy(int)
        events = []
        for j in idxs:
            if np.isfinite(exit_tods[j]):
                et_j = int(exit_tods[j])
                slot = ((et_j - 1080) % 1440) + 1 if full_session else (et_j + 1)
                events.append((slot, dirs[j], pnls[j]))
        if len(events) < m_min:
            continue
        events.sort(key=lambda x: x[0])
        cnt = 0
        lp = 0.0
        sp = 0.0
        ev_ptr = 0
        m_range = range(0, 1320) if full_session else range(570, 960)
        for m in m_range:
            while ev_ptr < len(events) and events[ev_ptr][0] <= m:
                _, dr, pv = events[ev_ptr]
                cnt += 1
                if dr == 'LONG':
                    lp += pv
                else:
                    sp += pv
                ev_ptr += 1
            if cnt >= m_min:
                col_i = m if full_session else (m - 570)
                if lp > sp and lp > 0.0:
                    grid[s_i, col_i] = 'BULL'
                elif sp > lp and sp > 0.0:
                    grid[s_i, col_i] = 'BEAR'
    return grid


def run_placebo_screen(
    fires_df,
    f2_df,
    arms,
    s2_mask,
    arm_logs,
    f2t_series_by_arm=None,
    n_shifts=PLACEBO_SHIFTS,
    seed=PLACEBO_SEED,
    veto_style_only=True,
    veto_base='S2',
    full_session=False,
    all_days_override=None,
    screen_end=None,
):
    """Circular-shift placebo on mean_d per B4 (200 shifts in [60, N-60]). screen_end: the screen's own end (default SCREEN_END, the
    simulated universe's; the order-flow pipeline check runs on 2023-2025 and got 0 placebo days from the hard-coded end, 2026-12-02)."""
    screen_end = screen_end or SCREEN_END
    all_days = sorted(all_days_override) if all_days_override is not None else sorted(fires_df['eff_session_date'].astype(str).unique().tolist())
    pnls = fires_df['pnl'].to_numpy(float) if len(fires_df) else np.empty(0, dtype=float)
    dirs = fires_df['direction'].astype(str).to_numpy() if len(fires_df) else np.empty(0, dtype=object)
    styles = fires_df['style_group'].astype(str).to_numpy() if len(fires_df) else np.empty(0, dtype=object)
    f_dates = fires_df['eff_session_date'].astype(str).to_numpy() if len(fires_df) else np.empty(0, dtype=object)
    if len(fires_df):
        raw_tods = fires_df['tod'].to_numpy(int)
        f_tods = np.clip((raw_tods - 1080) % 1440, 0, 1319) if full_session else np.clip(raw_tods - 570, 0, 389)
    else:
        f_tods = np.empty(0, dtype=int)
    f_units = fires_df['unit_dir'].astype(str).to_numpy() if len(fires_df) else np.empty(0, dtype=object)
    f_sdirs = fires_df['sess_dir'].astype(str).to_numpy() if len(fires_df) else np.empty(0, dtype=object)

    def _placebo_stats(null_means):
        if not null_means:
            return {'placebo_p95_mean_d': np.nan, 'placebo_median_mean_d': np.nan, 'placebo_sd_mean_d': np.nan, 'n_shifts': 0}
        arr = np.asarray(null_means, dtype=float)
        return {
            'placebo_p95_mean_d': float(np.quantile(arr, 0.95)),
            'placebo_median_mean_d': float(np.median(arr)),
            'placebo_sd_mean_d': float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0,
            'n_shifts': int(len(arr)),
        }

    out = {}
    # Group arms by screen_start so shifts are generated deterministically per screen calendar
    windows = sorted(set(a.get('screen_start', SCREEN_START) for a in arms))
    for w_start in windows:
        w_days = [d for d in all_days if w_start <= d <= screen_end]
        n_w = len(w_days)
        if n_w < 130:
            # Too short for [60, N-60] (synthetic small tests): scale bounds gracefully
            lo_k = max(1, min(60, n_w // 4))
            hi_k = max(lo_k + 1, n_w - lo_k)
        else:
            lo_k, hi_k = 60, n_w - 60

        rng = np.random.default_rng(seed)
        pool_k = np.arange(lo_k, hi_k + 1)
        shifts = rng.choice(pool_k, size=min(n_shifts, len(pool_k)), replace=False) if len(pool_k) >= n_shifts else rng.choice(pool_k, size=n_shifts, replace=True)

        w_set = set(w_days)
        w_idx_map = {d: i for i, d in enumerate(w_days)}
        in_w = np.array([d in w_set for d in f_dates], dtype=bool)
        fire_w_pos = np.flatnonzero(in_w)
        fire_day_i = np.array([w_idx_map[f_dates[p]] for p in fire_w_pos], dtype=int)
        fire_tod_i = f_tods[fire_w_pos]
        fire_pnl = pnls[fire_w_pos]
        fire_dir = dirs[fire_w_pos]
        fire_style = styles[fire_w_pos]
        fire_s2 = s2_mask[fire_w_pos]
        fire_unit = f_units[fire_w_pos]
        fire_sdir = f_sdirs[fire_w_pos]

        s2_daily = np.bincount(fire_day_i[fire_s2], weights=fire_pnl[fire_s2], minlength=n_w) if len(fire_w_pos) else np.zeros(n_w)
        allon_daily = np.bincount(fire_day_i, weights=fire_pnl, minlength=n_w) if len(fire_w_pos) else np.zeros(n_w)
        comp_daily = allon_daily if veto_base == 'ALWAYS_ON' else s2_daily

        f2_grids = _build_f2_minute_grid(f2_df, fires_df, w_days, full_session=full_session)
        f3_grid = _build_f3_minute_grid(fires_df[in_w], w_days, m_min=F3_M_MIN, full_session=full_session)

        def _veto_from_bias_fire(b_arr, style_only=True):
            ok = np.ones(len(fire_w_pos), dtype=bool)
            if style_only:
                ok &= ~((b_arr == 'BULL') & (fire_style == 'FADE') & (fire_dir == 'SHORT'))
                ok &= ~((b_arr == 'BEAR') & (fire_style == 'FADE') & (fire_dir == 'LONG'))
            else:
                ok &= ~((b_arr == 'BULL') & (fire_dir == 'SHORT'))
                ok &= ~((b_arr == 'BEAR') & (fire_dir == 'LONG'))
            return ok

        w_arms = [a for a in arms if a.get('screen_start', SCREEN_START) == w_start]
        for arm in w_arms:
            aid = arm['id']
            fam = arm['family']
            if fam == 'F2T':
                ser = (f2t_series_by_arm or {}).get(aid)
                if ser is None or len(ser) == 0:
                    out[aid] = {'placebo_p95_mean_d': np.nan, 'n_shifts': 0}
                    continue
                sub_s = ser.reindex(w_days)
                b_sign = sub_s['bias_sign'].fillna(0.0).to_numpy(float)
                asym = sub_s['asym'].to_numpy(float)
                mu = sub_s['mu_asym_250'].to_numpy(float)
                valid = np.isfinite(asym) & (asym != 0.0) & np.isfinite(mu)
                centered = np.where(valid, asym - mu, 0.0)
                null_means = [float(np.mean(np.roll(b_sign, int(k)) * centered)) for k in shifts]
                out[aid] = _placebo_stats(null_means)
                continue

            if fam == 'F1':
                f1_cal = _f1_calendar_unit_states(arm_logs[aid], w_days, variant=arm.get('variant', 'RIDE'))
                u_idx_map = {u: idx for idx, u in enumerate(sorted(f1_cal))}
                cal_mat = np.array([f1_cal[u] for u in sorted(f1_cal)], dtype=bool) if f1_cal else np.zeros((0, n_w), dtype=bool)
                key_col = fire_sdir if arm.get('unit_col') == 'sess_dir' else fire_unit
                f_u_i = np.array([u_idx_map.get(u, -1) for u in key_col], dtype=int)
                null_means = []
                for k in shifts:
                    sh = np.roll(cal_mat, int(k), axis=1)
                    m_f = np.array([sh[f_u_i[p], fire_day_i[p]] if f_u_i[p] >= 0 else True for p in range(len(fire_w_pos))], dtype=bool)
                    arm_d = np.bincount(fire_day_i[m_f], weights=fire_pnl[m_f], minlength=n_w)
                    null_means.append(float(np.mean(arm_d - comp_daily)))
                out[aid] = _placebo_stats(null_means)
            elif fam == 'F2':
                sig = arm['signal']
                g_arr = f2_grids[sig]
                is_bias = 'bias' in sig
                null_means = []
                for k in shifts:
                    sh = np.roll(g_arr, int(k), axis=0)
                    vals = sh[fire_day_i, fire_tod_i]
                    if not is_bias:
                        vals = np.where(vals > 0, 'BULL', np.where(vals < 0, 'BEAR', 'NEUTRAL'))
                    v_m = _veto_from_bias_fire(vals, style_only=veto_style_only)
                    m_f = v_m if veto_base == 'ALWAYS_ON' else (fire_s2 & v_m)
                    arm_d = np.bincount(fire_day_i[m_f], weights=fire_pnl[m_f], minlength=n_w)
                    null_means.append(float(np.mean(arm_d - comp_daily)))
                out[aid] = _placebo_stats(null_means)
            elif fam == 'F3':
                null_means = []
                for k in shifts:
                    sh = np.roll(f3_grid, int(k), axis=0)
                    vals = sh[fire_day_i, fire_tod_i]
                    v_m = _veto_from_bias_fire(vals, style_only=False)
                    m_f = v_m if veto_base == 'ALWAYS_ON' else (fire_s2 & v_m)
                    arm_d = np.bincount(fire_day_i[m_f], weights=fire_pnl[m_f], minlength=n_w)
                    null_means.append(float(np.mean(arm_d - comp_daily)))
                out[aid] = _placebo_stats(null_means)
            elif fam == 'COMBINED':
                mode = arm['mode']
                f1_cal = _f1_calendar_unit_states(arm_logs[aid], w_days, variant='RIDE')
                key_col = fire_sdir if mode == 'f2_switch_f1' else fire_unit
                u_names = sorted(f1_cal)
                u_idx_map = {u: idx for idx, u in enumerate(u_names)}
                cal_mat = np.array([f1_cal[u] for u in u_names], dtype=bool) if u_names else np.zeros((0, n_w), dtype=bool)
                f_u_i = np.array([u_idx_map.get(u, -1) for u in key_col], dtype=int)
                f2_col = 'f2_bias_x' if mode == 'f1_and_f2x' else 'f2_bias'
                f2_g = f2_grids[f2_col]
                null_means = []
                for k in shifts:
                    kk = int(k)
                    sh_f1 = np.roll(cal_mat, kk, axis=1)
                    m_f1 = np.array([sh_f1[f_u_i[p], fire_day_i[p]] if f_u_i[p] >= 0 else True for p in range(len(fire_w_pos))], dtype=bool)
                    sh_f2 = np.roll(f2_g, kk, axis=0)
                    v_f2 = sh_f2[fire_day_i, fire_tod_i]
                    if mode == 'f2_switch_f1':
                        m_f = m_f1 & _veto_from_bias_fire(v_f2, style_only=False)
                    elif mode == 'f1_f2_f3':
                        sh_f3 = np.roll(f3_grid, kk, axis=0)
                        v_f3 = sh_f3[fire_day_i, fire_tod_i]
                        m_f = m_f1 & _veto_from_bias_fire(v_f2, style_only=veto_style_only) & _veto_from_bias_fire(v_f3, style_only=False)
                    else:
                        m_f = m_f1 & _veto_from_bias_fire(v_f2, style_only=veto_style_only)
                    arm_d = np.bincount(fire_day_i[m_f], weights=fire_pnl[m_f], minlength=n_w)
                    null_means.append(float(np.mean(arm_d - comp_daily)))
                out[aid] = _placebo_stats(null_means)
    return out


def _evaluate_arm_episodes(arm, fires_df, win_days, arm_mask, s2_cal, f1_cals, f2_df, veto_style_only=True, veto_base='S2'):
    """B10: Evaluate episodes per macro-unit on the UNMASKED unit P&L with the arm's causal ON mask."""
    win_days = list(win_days)
    n_days = len(win_days)
    day_idx = {d: i for i, d in enumerate(win_days)}
    in_w = fires_df['eff_session_date'].astype(str).isin(day_idx).to_numpy()
    sub = fires_df.loc[in_w]
    sub_mask = arm_mask[in_w]
    aid = arm['id']
    fam = arm['family']

    # Build OPEN_0925 F2 veto per day & unit for calendar fill on inactive days
    f2_open = f2_df[f2_df['kind'] == 'OPEN_0925'].copy() if len(f2_df) else pd.DataFrame()
    if len(f2_open):
        f2_open['d_str'] = pd.to_datetime(f2_open['trade_date']).dt.strftime('%Y-%m-%d')
        f2_open = f2_open.drop_duplicates(subset=['d_str'], keep='last').set_index('d_str')

    def _f2_allows_unit(d, unit_str, sig_col='f2_bias', style_only=True):
        if not len(f2_open) or d not in f2_open.index or sig_col not in f2_open.columns:
            return True
        val = f2_open.loc[d, sig_col]
        b = val if 'bias' in sig_col else ('BULL' if (pd.notna(val) and float(val) > 0) else ('BEAR' if (pd.notna(val) and float(val) < 0) else 'NEUTRAL'))
        parts = unit_str.split('|')
        style, dr = (parts[0], parts[1]) if len(parts) == 3 else ('ALL', parts[0])
        if style_only and style != 'FADE':
            return True
        if b == 'BULL' and dr == 'SHORT':
            return False
        if b == 'BEAR' and dr == 'LONG':
            return False
        return True

    per_unit = {}
    all_units = sorted(sub['unit_dir'].astype(str).unique().tolist())
    for u in all_units:
        u_m = (sub['unit_dir'].astype(str).to_numpy() == u)
        u_dates = sub.loc[u_m, 'eff_session_date'].astype(str).to_numpy()
        u_pnls = sub.loc[u_m, 'pnl'].to_numpy(float)
        u_arm_m = sub_mask[u_m]

        unmasked_u = pd.Series(u_pnls).groupby(u_dates).sum().reindex(win_days, fill_value=0.0).to_numpy(float)
        # Unit ON mask over win_days (using causal state on inactive days so runs aren't fragmented)
        if fam == 'F1':
            key_u = '|'.join(u.split('|')[1:]) if arm.get('unit_col') == 'sess_dir' else u
            on_u = f1_cals[aid].get(key_u, np.ones(n_days, dtype=bool))
        elif fam == 'F2':
            base_u = np.ones(n_days, dtype=bool) if veto_base == 'ALWAYS_ON' else s2_cal.get(u, np.ones(n_days, dtype=bool))
            sig = arm['signal']
            f2_u = np.array([_f2_allows_unit(d, u, sig_col=sig, style_only=veto_style_only) for d in win_days], dtype=bool)
            on_u = base_u & f2_u
            # Override active days with actual fire-level mask (if fires exist & any allowed)
            act_any = pd.Series(u_arm_m).groupby(u_dates).any().to_dict()
            for t, d in enumerate(win_days):
                if d in act_any:
                    on_u[t] = bool(act_any[d])
        elif fam == 'F3':
            on_u = np.ones(n_days, dtype=bool) if veto_base == 'ALWAYS_ON' else s2_cal.get(u, np.ones(n_days, dtype=bool)).copy()
            act_any = pd.Series(u_arm_m).groupby(u_dates).any().to_dict()
            for t, d in enumerate(win_days):
                if d in act_any:
                    on_u[t] = bool(act_any[d])
        else:  # COMBINED
            mode = arm['mode']
            if mode == 'f2_switch_f1':
                sd_key = '|'.join(u.split('|')[1:])
                f1_u = f1_cals[aid].get(sd_key, np.ones(n_days, dtype=bool))
                f2_u = np.array([_f2_allows_unit(d, u, sig_col='f2_bias', style_only=False) for d in win_days], dtype=bool)
            else:
                f1_u = f1_cals[aid].get(u, np.ones(n_days, dtype=bool))
                sig = 'f2_bias_x' if mode == 'f1_and_f2x' else 'f2_bias'
                f2_u = np.array([_f2_allows_unit(d, u, sig_col=sig, style_only=veto_style_only) for d in win_days], dtype=bool)
            on_u = f1_u & f2_u
            act_any = pd.Series(u_arm_m).groupby(u_dates).any().to_dict()
            for t, d in enumerate(win_days):
                if d in act_any:
                    on_u[t] = bool(act_any[d])

        per_unit[u] = EP.evaluate_episodes(unmasked_u, on_u)

    # Book summary across units (weighted/summed counts)
    n_true = sum(v['n_true_episodes'] for v in per_unit.values())
    ridden = sum(v['episodes_ridden'] for v in per_unit.values())
    n_pos_pk = sum(v['n_positive_peak_runs'] for v in per_unit.values())
    n_stop_pk = sum(v['n_stopped_positive_peak_runs'] for v in per_unit.values())
    n_lt_half = sum(
        round((v['giveback_lt_half_share'] or 0.0) * v['n_stopped_positive_peak_runs'])
        for v in per_unit.values() if v['n_stopped_positive_peak_runs'] > 0
    )
    ep_pnls = [v['mean_pnl_per_ridden_episode'] for v in per_unit.values() if v['mean_pnl_per_ridden_episode'] is not None]
    return {
        'non_causal_descriptive_only': True,
        'n_true_episodes': int(n_true),
        'episodes_ridden': int(ridden),
        'episodes_ridden_share': round(ridden / n_true, 4) if n_true else None,
        'n_positive_peak_runs': int(n_pos_pk),
        'n_stopped_positive_peak_runs': int(n_stop_pk),
        'giveback_lt_half_share': round(n_lt_half / n_stop_pk, 4) if n_stop_pk else None,
        'mean_unit_ep_pnl': round(float(np.mean(ep_pnls)), 2) if ep_pnls else None,
        'per_unit': per_unit,
    }


def _apply_holm_one_sided(rows, alpha=HOLM_ALPHA):
    """Apply Holm step-down (one-sided p_one <= alpha) across a list of survivor dicts in-place."""
    m = len(rows)
    if m == 0:
        return rows
    pvals = [float(r['p_one']) if (r.get('p_one') is not None and np.isfinite(r['p_one'])) else 1.0 for r in rows]
    order = sorted(range(m), key=lambda i: pvals[i])
    running_max = 0.0
    for rank, idx in enumerate(order):
        adj = min(1.0, (m - rank) * pvals[idx])
        running_max = max(running_max, adj)
        rows[idx]['p_holm'] = round(float(running_max), 6)
        rows[idx]['holm_pass'] = bool(running_max <= alpha)
    return rows


def _score_setup_arm_on_window(
    arm,
    win_days,
    fires_df,
    f2_df,
    masks_bundle,
    bench_bundle,
    cond_df,
    s2_cal,
    f1_cals,
    placebo_info=None,
    is_confirm=False,
    primary_baseline='S2',
    jk_g=None,
    veto_style_only=True,
    veto_base='S2',
):
    """Score one setup-book arm against S2 or ALWAYS-ON (orderflow), plus A1/A2/STRESS."""
    aid = arm['id']
    win_days = list(win_days)
    win_set = set(win_days)
    in_w = fires_df['eff_session_date'].astype(str).isin(win_set).to_numpy()
    dates = fires_df['eff_session_date'].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)

    def daily_for_mask(m, val_arr=pnls):
        p = np.where(m & in_w, val_arr, 0.0)
        return pd.Series(p).groupby(dates).sum().reindex(win_days, fill_value=0.0)

    s2_daily = daily_for_mask(masks_bundle['s2_mask'])
    allon_daily = daily_for_mask(np.ones(len(fires_df), dtype=bool))
    b_trend_daily = daily_for_mask(bench_bundle['b_trend_mask'])
    b_htf_daily = daily_for_mask(bench_bundle['b_htf_mask'])
    b_long_daily = daily_for_mask(bench_bundle['b_long_mask'])
    b_nq_daily = _arm_bnq_daily_pnl(arm, win_days, bench_bundle['rth_pts'], f2_df, arm_logs=masks_bundle['arm_logs'].get(aid), fires_df=fires_df)

    arm_m = masks_bundle['arm_masks'][aid]
    arm_daily = daily_for_mask(arm_m)
    diff_s2 = (arm_daily - s2_daily).to_numpy(float)
    diff_allon = (arm_daily - allon_daily).to_numpy(float)
    diff_primary = diff_allon if primary_baseline == 'ALWAYS_ON' else diff_s2
    jk_primary = _retro_jackknife(diff_primary, jk_g=jk_g)

    mid = len(diff_primary) // 2
    h1_mean = float(np.mean(diff_primary[:mid])) if mid > 0 else np.nan
    h2_mean = float(np.mean(diff_primary[mid:])) if mid < len(diff_primary) else np.nan
    both_halves_pos = bool(np.isfinite(h1_mean) and np.isfinite(h2_mean) and h1_mean > 0 and h2_mean > 0)

    # A1: Own absolute P&L after costs
    arm_arr = arm_daily.to_numpy(float)
    jk_own = _retro_jackknife(arm_arr, jk_g=jk_g)
    own_total = float(np.sum(arm_arr))
    own_p_one = float(jk_own['p_one_pos']) if np.isfinite(jk_own.get('p_one_pos', np.nan)) else 1.0
    a1_pass = bool(own_total > 0.0 and own_p_one < 0.05)

    # B2 baselines: Always-On & (for F2/F3 veto) Always-On & veto, & (for COMB) F1_RIDE_L10
    delta_vs_allon = float(np.sum(diff_allon))
    delta_raw_veto_vs_allon = None
    if arm['family'] in ('F2', 'F3'):
        vm = masks_bundle['veto_masks'][aid]
        allon_veto_daily = daily_for_mask(vm)
        delta_raw_veto_vs_allon = round(float(np.sum(allon_veto_daily.to_numpy(float) - allon_daily.to_numpy(float))), 2)
        b2_allon_ok = bool(delta_raw_veto_vs_allon > 0.0)
    else:
        b2_allon_ok = bool(delta_vs_allon > 0.0)

    delta_vs_f1_l10 = None
    b2_comb_ok = True
    if arm['family'] == 'COMBINED':
        f1_l10_daily = daily_for_mask(masks_bundle['f1_l10_mask'])
        delta_vs_f1_l10 = round(float(np.sum(arm_arr - f1_l10_daily.to_numpy(float))), 2)
        b2_comb_ok = bool(delta_vs_f1_l10 > 0.0)

    # STRESS fill sensitivity (if pnl_stress present)
    delta_vs_allon_stress = None
    stress_pass = True
    if 'pnl_stress' in fires_df.columns:
        st_pnls = fires_df['pnl_stress'].to_numpy(float)
        arm_st = daily_for_mask(arm_m, st_pnls).to_numpy(float)
        allon_st = daily_for_mask(np.ones(len(fires_df), dtype=bool), st_pnls).to_numpy(float)
        delta_vs_allon_stress = round(float(np.sum(arm_st - allon_st)), 2)
        stress_pass = bool(delta_vs_allon_stress > 0.0)

    # A2: 4 market-direction benchmarks
    bench_cmp = {}
    for bname, bser in (
        ('B_TREND', b_trend_daily),
        ('B_HTF', b_htf_daily),
        ('B_LONG_ONLY', b_long_daily),
        ('B_NQ', b_nq_daily),
    ):
        b_arr = bser.to_numpy(float)
        bd = arm_arr - b_arr
        bjk = _retro_jackknife(bd, jk_g=jk_g)
        bp = float(bjk['p_one_pos']) if np.isfinite(bjk.get('p_one_pos', np.nan)) else 1.0
        bench_cmp[bname] = {
            'bench_total': round(float(np.sum(b_arr)), 2),
            'bench_mean_d': round(float(np.mean(b_arr)), 4),
            'bench_max_dd': round(SS.max_drawdown(b_arr), 2),
            'delta_arm_minus_bench': round(float(np.sum(bd)), 2),
            'p_one': round(bp, 6),
            'beat_p05': bool(float(np.sum(bd)) > 0.0 and bp < 0.05),
        }
    a2_all_pass = all(v['beat_p05'] for v in bench_cmp.values())

    # Confirmation extra guards
    best_day = float(np.max(diff_primary)) if len(diff_primary) else 0.0
    jk_delta = round(float(np.sum(diff_primary)) - best_day, 2)
    dd_arm = SS.max_drawdown(arm_arr)
    dd_s2 = SS.max_drawdown(s2_daily.to_numpy(float))
    dd_allon = SS.max_drawdown(allon_daily.to_numpy(float))
    dd_ok = bool(dd_arm <= dd_s2)
    dd_le_allon = bool(dd_arm <= dd_allon)
    comp_ser = (arm_daily - allon_daily) if primary_baseline == 'ALWAYS_ON' else (arm_daily - s2_daily)
    ud = BS.up_down_split(comp_ser, bench_bundle['rth_pts'])
    both_dirs = BS.passes_both_directions(ud) if ud.get('n_days', 0) >= 3 else False

    # Conditional incremental delta for Family A (s_lean, vix1d_high, va_ib)
    cond_rep = None
    if arm['bh_family'] == 'A' and len(cond_df):
        cond_rep = {}
        for ccol in ('cond_s_lean', 'cond_vix1d', 'cond_va_ib'):
            vals = cond_df[ccol].to_numpy()
            sub_rep = {}
            for lev in sorted(set(vals)):
                if lev == 'unavail':
                    continue
                lm = in_w & (vals == lev)
                if not lm.any():
                    continue
                p_a = np.where(arm_m & lm, pnls, 0.0)
                p_s = np.where(masks_bundle['s2_mask'] & lm, pnls, 0.0)
                d_l = pd.Series(p_a - p_s).groupby(dates).sum().reindex(win_days, fill_value=0.0).to_numpy(float)
                sub_rep[str(lev)] = {'n_fires': int(lm.sum()), 'delta_vs_s2': round(float(np.sum(d_l)), 2)}
            cond_rep[ccol] = sub_rep

    ep_rep = _evaluate_arm_episodes(arm, fires_df, win_days, arm_m, s2_cal, f1_cals, f2_df, veto_style_only=veto_style_only, veto_base=veto_base)

    mean_d_val = float(jk_primary['diff']) if np.isfinite(jk_primary.get('diff', np.nan)) else np.nan
    p_one_val = float(jk_primary['p_one_pos']) if np.isfinite(jk_primary.get('p_one_pos', np.nan)) else 1.0
    p_two_val = float(jk_primary['p']) if np.isfinite(jk_primary.get('p', np.nan)) else 1.0

    plc_p95 = placebo_info.get('placebo_p95_mean_d') if placebo_info else None
    plc_pass = bool(plc_p95 is not None and np.isfinite(plc_p95) and np.isfinite(mean_d_val) and mean_d_val > plc_p95)

    is_loss_reducer = bool(np.sum(diff_primary) > 0.0 and not a1_pass)
    b2_pass = bool(delta_vs_allon > 0.0 and np.sum(diff_s2) >= 0.0) if primary_baseline == 'ALWAYS_ON' else bool(b2_allon_ok and b2_comb_ok and np.sum(diff_s2) > 0.0)

    row = {
        'num': arm['num'],
        'arm_id': aid,
        'bh_family': arm['bh_family'],
        'family': arm['family'],
        'window': f'{win_days[0]}..{win_days[-1]}' if win_days else '',
        'n_days': len(win_days),
        'own_total_pnl': round(own_total, 2),
        'own_mean_d': round(float(np.mean(arm_arr)), 4),
        'own_max_dd': round(dd_arm, 2),
        'own_p_one': round(own_p_one, 6),
        'a1_own_pnl_pass': a1_pass,
        'classification': 'loss_reducer' if is_loss_reducer else ('candidate' if own_total > 0 else 'negative'),
        's2_total_pnl': round(float(s2_daily.sum()), 2),
        's2_max_dd': round(dd_s2, 2),
        'allon_total_pnl': round(float(allon_daily.sum()), 2),
        'allon_max_dd': round(dd_allon, 2),
        'delta_vs_s2': round(float(np.sum(diff_s2)), 2),
        'delta_vs_always_on': round(delta_vs_allon, 2),
        'delta_vs_always_on_stress': delta_vs_allon_stress,
        'stress_pass': stress_pass,
        'delta_raw_veto_vs_always_on': delta_raw_veto_vs_allon,
        'delta_vs_f1_l10': delta_vs_f1_l10,
        'b2_baselines_pass': b2_pass,
        'mean_d': round(mean_d_val, 4) if np.isfinite(mean_d_val) else None,
        't_stat': round(float(jk_primary['t']), 4) if np.isfinite(jk_primary.get('t', np.nan)) else None,
        'G': int(jk_primary.get('G', 0)),
        'p_one': round(p_one_val, 6),
        'p_two': round(p_two_val, 6),
        'both_halves_positive': both_halves_pos,
        'placebo_p95_mean_d': round(float(plc_p95), 4) if (plc_p95 is not None and np.isfinite(plc_p95)) else None,
        'placebo_pass': plc_pass if not is_confirm else None,
        'jackknife_delta': jk_delta,
        'dd_le_s2': dd_ok,
        'dd_le_allon': dd_le_allon,
        'passes_both_directions': both_dirs,
        'up_down_split': ud,
        'benchmarks': bench_cmp,
        'a2_all_benchmarks_pass': a2_all_pass,
        'conditional_lead_report': cond_rep,
        'episodes': ep_rep,
    }
    return row


def _score_f2t_arm_on_window(
    arm,
    win_days,
    f2t_ser,
    rth_pts,
    placebo_info=None,
):
    """Score Family C direct direction arm (F2T_RTH / F2T_GLX) per B6 & A3."""
    aid = arm['id']
    win_days = list(win_days)
    sub = f2t_ser.reindex(win_days)
    y_arr = sub['y_t'].fillna(0.0).to_numpy(float)
    yn_arr = sub['y_naive'].fillna(0.0).to_numpy(float)
    diff_naive = y_arr - yn_arr

    jk = _retro_jackknife(y_arr)
    jk_naive = _retro_jackknife(diff_naive)

    mid = len(y_arr) // 2
    both_halves = bool(mid > 0 and np.mean(y_arr[:mid]) > 0 and np.mean(y_arr[mid:]) > 0)
    mean_y = float(jk['diff']) if np.isfinite(jk.get('diff', np.nan)) else np.nan
    p_one = float(jk['p_one_pos']) if np.isfinite(jk.get('p_one_pos', np.nan)) else 1.0
    p_two = float(jk['p']) if np.isfinite(jk.get('p', np.nan)) else 1.0
    p_naive = float(jk_naive['p_one_pos']) if np.isfinite(jk_naive.get('p_one_pos', np.nan)) else 1.0

    # A3 conditional hit rates & base rates
    ch = sub['cond_hit'].dropna()
    nh = sub['naive_hit'].dropna()
    up = sub['up_flag'].dropna()
    cond_hit_rate = round(float(ch.mean()), 4) if len(ch) else None
    naive_rate = round(float(nh.mean()), 4) if len(nh) else None
    up_rate = round(float(up.mean()), 4) if len(up) else None
    beats_persist = bool(
        np.mean(diff_naive) > 0.0
        and cond_hit_rate is not None
        and (naive_rate is None or cond_hit_rate > naive_rate)
        and (up_rate is None or cond_hit_rate > up_rate)
    )

    plc_p95 = placebo_info.get('placebo_p95_mean_d') if placebo_info else None
    plc_pass = bool(plc_p95 is not None and np.isfinite(plc_p95) and np.isfinite(mean_y) and mean_y > plc_p95)

    best_day = float(np.max(y_arr)) if len(y_arr) else 0.0
    jk_delta = round(float(np.sum(y_arr)) - best_day, 4)
    ud = BS.up_down_split(pd.Series(y_arr, index=win_days), rth_pts)
    both_dirs = BS.passes_both_directions(ud) if ud.get('n_days', 0) >= 3 else False

    return {
        'num': arm['num'],
        'arm_id': aid,
        'bh_family': 'C',
        'family': 'F2T',
        'window': f'{win_days[0]}..{win_days[-1]}' if win_days else '',
        'n_days': len(win_days),
        'total_score': round(float(np.sum(y_arr)), 4),
        'mean_d': round(mean_y, 6) if np.isfinite(mean_y) else None,
        't_stat': round(float(jk['t']), 4) if np.isfinite(jk.get('t', np.nan)) else None,
        'G': int(jk.get('G', 0)),
        'p_one': round(p_one, 6),
        'p_two': round(p_two, 6),
        'both_halves_positive': both_halves,
        'placebo_p95_mean_d': round(float(plc_p95), 6) if (plc_p95 is not None and np.isfinite(plc_p95)) else None,
        'placebo_pass': plc_pass,
        'naive_mean_d': round(float(np.mean(yn_arr)), 6),
        'diff_vs_naive_mean': round(float(np.mean(diff_naive)), 6),
        'diff_vs_naive_p_one': round(p_naive, 6),
        'cond_hit_rate': cond_hit_rate,
        'naive_persist_rate': naive_rate,
        'up_day_base_rate': up_rate,
        'beats_naive_persistence': beats_persist,
        'jackknife_delta': jk_delta,
        'passes_both_directions': both_dirs,
        'up_down_split': ud,
    }


def run_screen(
    fires_df,
    f2_df,
    f2_targets,
    st_nq=None,
    nq_moves=None,
    arms=None,
    q_alpha=BH_Q_ALPHA,
    n_placebo=PLACEBO_SHIFTS,
    universe='simulated',
    screen_start=None,
    screen_end=SCREEN_END,
    all_days_override=None,
):
    """Execute Look 1 (Screen) with BH families (simulated: 3 families; orderflow: 1 family m=12)."""
    is_of = (universe == 'orderflow')
    arms = arms or (orderflow_grid_arms() if is_of else default_grid_arms())
    scr_start_def = screen_start or (ORDERFLOW_SCREEN_START if is_of else SCREEN_START)
    all_days = sorted(all_days_override) if all_days_override is not None else sorted(fires_df['eff_session_date'].astype(str).unique().tolist())

    scr_fires = fires_df[fires_df['eff_session_date'].astype(str) <= screen_end].copy()
    scr_f2 = f2_df[pd.to_datetime(f2_df['trade_date']).dt.strftime('%Y-%m-%d') <= screen_end].copy()
    scr_tgt = f2_targets.loc[scr_f2.index] if f2_targets is not None and len(f2_targets) else None

    veto_style_only = not is_of
    veto_base = 'ALWAYS_ON' if is_of else 'S2'
    use_utc = is_of
    jk_g = ORDERFLOW_JK_G if is_of else None
    primary_baseline = 'ALWAYS_ON' if is_of else 'S2'
    plc_seed = ORDERFLOW_PLACEBO_SEED if is_of else PLACEBO_SEED

    masks_bundle = compute_arm_masks(scr_fires, scr_f2, arms, veto_style_only=veto_style_only, veto_base=veto_base, use_utc=use_utc)
    bench_bundle = compute_benchmarks(scr_fires, scr_f2, masks_bundle['f2_aligned'], st_nq=st_nq, nq_moves=nq_moves)
    cond_df = _compute_conditional_tags(scr_fires, scr_f2, st_nq=st_nq)

    f2t_series = {}
    if scr_tgt is not None and len(scr_tgt):
        for arm in arms:
            if arm['family'] == 'F2T':
                f2t_series[arm['id']] = F2.compute_f2t_session_series(scr_f2, scr_tgt, kind=arm['kind'], bias_col=arm.get('bias_col', 'f2_bias_x'))

    placebo = run_placebo_screen(
        scr_fires, scr_f2, arms,
        masks_bundle['s2_mask'], masks_bundle['arm_logs'],
        f2t_series_by_arm=f2t_series, n_shifts=n_placebo, seed=plc_seed,
        veto_style_only=veto_style_only, veto_base=veto_base, full_session=is_of,
        all_days_override=all_days, screen_end=screen_end,
    )

    scr_all_days = [d for d in all_days if d <= screen_end]
    s2_cal_cache = {}
    f1_cal_cache = {}

    rows = []
    for arm in arms:
        aid = arm['id']
        w_start = arm.get('screen_start', scr_start_def)
        w_days = [d for d in scr_all_days if w_start <= d <= screen_end]
        if arm['family'] == 'F2T':
            ser = f2t_series.get(aid)
            if ser is None:
                continue
            r = _score_f2t_arm_on_window(arm, w_days, ser, bench_bundle['glx_pts' if arm.get('kind') == 'OPEN_1755' else 'rth_pts'], placebo_info=placebo.get(aid))
        else:
            w_key = w_start
            if w_key not in s2_cal_cache:
                s2_cal_cache[w_key] = _s2_calendar_unit_states(scr_fires[scr_fires['eff_session_date'].astype(str) >= w_start], w_days, use_utc=use_utc)
            if aid in masks_bundle['arm_logs']:
                f1_cal_cache[aid] = _f1_calendar_unit_states(masks_bundle['arm_logs'][aid], w_days, variant=arm.get('variant', 'RIDE'))
            r = _score_setup_arm_on_window(
                arm, w_days, scr_fires, scr_f2, masks_bundle, bench_bundle, cond_df,
                s2_cal_cache[w_key], f1_cal_cache, placebo_info=placebo.get(aid), is_confirm=False,
                primary_baseline=primary_baseline, jk_g=jk_g, veto_style_only=veto_style_only, veto_base=veto_base,
            )
        rows.append(r)

    # Apply BH q=0.10 SEPARATELY within Family A, Family B, and Family C (B1)
    for fam_code in ('A', 'B', 'C'):
        f_rows = [r for r in rows if r['bh_family'] == fam_code]
        if not f_rows:
            continue
        q_vals = NC.bh_q([r['p_one'] for r in f_rows])
        for r, qq in zip(f_rows, q_vals):
            r['bh_q'] = round(float(qq), 6) if np.isfinite(qq) else 1.0
            r['bh_family_m'] = len(f_rows)
            if fam_code == 'C':
                r['screen_pass'] = bool(
                    r['bh_q'] <= q_alpha
                    and (r.get('total_score') or 0.0) > 0.0
                    and r['both_halves_positive']
                    and r['placebo_pass']
                    and r['beats_naive_persistence']
                )
            else:
                r['screen_pass'] = bool(
                    r['bh_q'] <= q_alpha
                    and r['b2_baselines_pass']
                    and r['both_halves_positive']
                    and r['placebo_pass']
                    and r['a1_own_pnl_pass']
                    and (r.get('stress_pass', True) if is_of else True)
                )

    survivors = [r['arm_id'] for r in rows if r.get('screen_pass')]
    survivors_by_fam = {
        fam: [r['arm_id'] for r in rows if r['bh_family'] == fam and r.get('screen_pass')]
        for fam in ('A', 'B', 'C')
    }
    return {
        'mode': 'SCREEN',
        'universe': universe,
        'screen_window': f'{scr_start_def}..{screen_end}',
        'rty_screen_window': f'{RTY_SCREEN_START}..{screen_end}',
        'bh_q_alpha': q_alpha,
        'rows': rows,
        'survivors': survivors,
        'survivors_by_family': survivors_by_fam,
    }


def run_confirm(
    fires_df,
    f2_df,
    f2_targets,
    survivors,
    st_nq=None,
    nq_moves=None,
    arms=None,
    holm_alpha=HOLM_ALPHA,
    universe='simulated',
    confirm_start=CONFIRM_START,
    confirm_end=CONFIRM_END,
    all_days_override=None,
    is_sealed=False,
):
    """Execute ONE confirmation read strictly on surviving arms only (B1, B9).

    Non-survivors are NEVER scored on confirmation data. Pre-confirmation fires are
    used ONLY for causal S2/F1 state carryover.
    """
    survivor_set = set(survivors or [])
    if len(survivor_set) == 0:
        raise RuntimeError('Refusing --run-confirm: 0 survivors passed Look 1 (Look 2 NOT spent)')

    is_of = (universe == 'orderflow')
    arms = arms or (orderflow_grid_arms() if is_of else default_grid_arms())
    surv_arms = [a for a in arms if a['id'] in survivor_set]
    if not surv_arms:
        raise RuntimeError(f'No matching arms found for survivors={sorted(survivor_set)}')

    veto_style_only = not is_of
    veto_base = 'ALWAYS_ON' if is_of else 'S2'
    use_utc = is_of
    jk_g = ORDERFLOW_JK_G if is_of else None
    primary_baseline = 'ALWAYS_ON' if is_of else 'S2'

    # Pre-confirmation fires carry causal state into confirm_start ONLY for surviving arms (+ S2 baseline)
    masks_bundle = compute_arm_masks(fires_df, f2_df, surv_arms, veto_style_only=veto_style_only, veto_base=veto_base, use_utc=use_utc)
    bench_bundle = compute_benchmarks(fires_df, f2_df, masks_bundle['f2_aligned'], st_nq=st_nq, nq_moves=nq_moves)
    day_src = all_days_override if all_days_override is not None else fires_df['eff_session_date'].astype(str).unique().tolist()
    cnf_days = sorted(d for d in day_src if confirm_start <= d <= confirm_end)
    cond_df = _compute_conditional_tags(fires_df, f2_df, st_nq=st_nq, target_dates=cnf_days)

    f2t_series = {}
    if f2_targets is not None and len(f2_targets):
        for arm in surv_arms:
            if arm['family'] == 'F2T':
                f2t_series[arm['id']] = F2.compute_f2t_session_series(f2_df, f2_targets, kind=arm['kind'], bias_col=arm.get('bias_col', 'f2_bias_x'))

    s2_cal = _s2_calendar_unit_states(fires_df, cnf_days, use_utc=use_utc)
    arm_by_id = {a['id']: a for a in surv_arms}
    f1_cals = {
        aid: _f1_calendar_unit_states(logs, cnf_days, variant=arm_by_id[aid].get('variant', 'RIDE'))
        for aid, logs in masks_bundle['arm_logs'].items()
    }

    rows = []
    for arm in surv_arms:
        aid = arm['id']
        if arm['family'] == 'F2T':
            ser = f2t_series.get(aid)
            if ser is None:
                continue
            r = _score_f2t_arm_on_window(arm, cnf_days, ser, bench_bundle['glx_pts' if arm.get('kind') == 'OPEN_1755' else 'rth_pts'], placebo_info=None)
        else:
            r = _score_setup_arm_on_window(
                arm, cnf_days, fires_df, f2_df, masks_bundle, bench_bundle, cond_df,
                s2_cal, f1_cals, placebo_info=None, is_confirm=True,
                primary_baseline=primary_baseline, jk_g=jk_g, veto_style_only=veto_style_only, veto_base=veto_base,
            )
        rows.append(r)

    # B1: One Holm 0.10 over A+B survivors, separate Holm 0.10 over C survivors
    ab_rows = [r for r in rows if r['bh_family'] in ('A', 'B')]
    c_rows = [r for r in rows if r['bh_family'] == 'C']
    _apply_holm_one_sided(ab_rows, alpha=holm_alpha)
    _apply_holm_one_sided(c_rows, alpha=holm_alpha)

    for r in ab_rows:
        r['holm_family'] = 'A+B'
        if is_of:
            r['confirm_pass'] = bool(
                r['holm_pass']
                and r['delta_vs_always_on'] > 0.0
                and r['jackknife_delta'] > 0.0
                and r['passes_both_directions']
                and r['dd_le_allon']
                and r.get('stress_pass', True)
                and r['own_total_pnl'] > 0.0          # J192 Q1 (prereg amendment before freeze): beating a losing ALWAYS-ON is not enough
            )
            r['label'] = ('proven' if is_sealed else 'historically proven on read data') if r['confirm_pass'] else ('loss_reducer' if r['classification'] == 'loss_reducer' else 'parked')
        else:
            r['confirm_pass'] = bool(
                r['holm_pass']
                and r['b2_baselines_pass']
                and r['jackknife_delta'] > 0.0
                and r['passes_both_directions']
                and r['dd_le_s2']
                and r['a1_own_pnl_pass']
                and r['a2_all_benchmarks_pass']
            )
            r['label'] = 'historically proven on read data' if r['confirm_pass'] else ('loss_reducer' if r['classification'] == 'loss_reducer' else 'parked')

    for r in c_rows:
        r['holm_family'] = 'C'
        r['confirm_pass'] = bool(
            r['holm_pass']
            and (r.get('total_score') or 0.0) > 0.0
            and r['jackknife_delta'] > 0.0
            and r['passes_both_directions']
            and r['beats_naive_persistence']
            and r['diff_vs_naive_p_one'] < 0.05
        )
        r['label'] = 'historically proven on read data' if r['confirm_pass'] else 'parked'

    return {
        'mode': 'CONFIRMATION',
        'universe': universe,
        'confirm_window': f'{confirm_start}..{confirm_end}',
        'holm_alpha': holm_alpha,
        'n_survivors_scored': len(rows),
        'non_survivors_scored': 0,
        'rows': rows,
        'proven_arms': [r['arm_id'] for r in rows if r['confirm_pass']],
    }


def compute_coverage_gate(f2_df, fires_df, include_rty=True, include_dx=True, include_6e=True):
    """Counts-only coverage gate check at OPEN_0925, OPEN_1755, and RTH fire times (no outcomes, B7)."""
    if len(f2_df) == 0:
        return {}
    f2_d = pd.to_datetime(f2_df['trade_date']).dt.strftime('%Y-%m-%d')
    f_aligned = _align_f2_to_fires(fires_df, f2_df) if len(fires_df) else pd.DataFrame()
    f_d = fires_df['eff_session_date'].astype(str) if len(fires_df) else pd.Series([], dtype=str)

    inputs = []
    if include_rty and 'rty_ret_1d' in f2_df.columns:
        inputs.append(('RTY', 'rty_ret_1d', RTY_SCREEN_START))
    if include_dx and 'dx_ret_1d' in f2_df.columns:
        inputs.append(('DX', 'dx_ret_1d', SCREEN_START))
    if include_6e and 'e6_ret_1d' in f2_df.columns:
        inputs.append(('6E', 'e6_ret_1d', SCREEN_START))

    report = {}
    for sym, col, scr_start in inputs:
        res_sym = {'screen_window': f'{scr_start}..{SCREEN_END}', 'confirm_window': f'{CONFIRM_START}..{CONFIRM_END}', 'windows': {}}
        all_ok = True
        for wname, ws, we in (('screen', scr_start, SCREEN_END), ('confirm', CONFIRM_START, CONFIRM_END)):
            w_m = (f2_d >= ws) & (f2_d <= we)
            w_sub = f2_df.loc[w_m]
            w_res = {}
            for kind in ('OPEN_0925', 'OPEN_1755'):
                ks = w_sub[w_sub['kind'] == kind]
                tot = int(len(ks))
                val = int(ks[col].notna().sum()) if tot else 0
                rate = round(val / tot, 4) if tot else 0.0
                w_res[kind] = {'valid': val, 'total': tot, 'rate': rate, 'pass_90': bool(tot > 0 and rate >= COVERAGE_MIN_RATE)}
                if not w_res[kind]['pass_90']:
                    all_ok = False
            if len(f_aligned) and col in f_aligned.columns:
                fm = (f_d >= ws) & (f_d <= we)
                ft = int(fm.sum())
                fv = int(f_aligned.loc[fm, col].notna().sum()) if ft else 0
                frate = round(fv / ft, 4) if ft else 0.0
                w_res['RTH_FIRES'] = {'valid': fv, 'total': ft, 'rate': frate, 'pass_90': bool(ft > 0 and frate >= COVERAGE_MIN_RATE)}
                if not w_res['RTH_FIRES']['pass_90']:
                    all_ok = False
            res_sym['windows'][wname] = w_res
        res_sym['gate_pass'] = all_ok
        report[sym] = res_sym
    return report


def compute_pre_freeze_mde(n_screen=1550, n_rty_screen=1340, n_confirm=970, fires_per_day=30.0):
    """Outcome-free MDE in sigma_d units and nominal bracket-SD $/day proxy for Section 6 (B9)."""
    df_t = RETRO_JK_G - 1  # 19
    t_80 = float(scipy_stats.t.ppf(0.80, df=df_t))
    # Outcome-free nominal bracket geometry SD: ~50 pt weighted nominal bracket * $2/pt = $100/trade
    nominal_trade_sd_usd = 100.0
    daily_proxy_sd_usd = nominal_trade_sd_usd * math.sqrt(max(1.0, float(fires_per_day)))
    # Typical switch disagreement ~ 15% of fires -> sqrt(0.15) daily diff SD proxy
    diff_proxy_sd_usd = daily_proxy_sd_usd * math.sqrt(0.15)

    out = {'df': df_t, 'G': RETRO_JK_G, 'power': 0.80, 'alpha_family': 0.10, 'nominal_diff_sd_usd_proxy': round(diff_proxy_sd_usd, 2), 'cells': []}
    for fam, m, n_scr in (('A', 13, n_screen), ('B', 4, n_rty_screen), ('C', 2, n_rty_screen)):
        t_scr = float(scipy_stats.t.ppf(1.0 - 0.10 / m, df=df_t))
        mde_sig_scr = (t_scr + t_80) / math.sqrt(n_scr)
        # At confirm, worst-case Holm rank-1 over |S|<=4 or |S|=1
        t_cnf_1 = float(scipy_stats.t.ppf(1.0 - 0.10, df=df_t))
        t_cnf_m = float(scipy_stats.t.ppf(1.0 - 0.10 / max(1, min(m, 4)), df=df_t))
        mde_sig_cnf_1 = (t_cnf_1 + t_80) / math.sqrt(n_confirm)
        mde_sig_cnf_m = (t_cnf_m + t_80) / math.sqrt(n_confirm)
        out['cells'].append({
            'family': fam,
            'm': m,
            'n_screen': n_scr,
            'mde_sigma_screen': round(mde_sig_scr, 4),
            'mde_usd_day_proxy_screen': round(mde_sig_scr * diff_proxy_sd_usd, 2),
            'n_confirm': n_confirm,
            'mde_sigma_confirm_s1': round(mde_sig_cnf_1, 4),
            'mde_usd_day_proxy_confirm_s1': round(mde_sig_cnf_1 * diff_proxy_sd_usd, 2),
            'mde_sigma_confirm_sm': round(mde_sig_cnf_m, 4),
            'mde_usd_day_proxy_confirm_sm': round(mde_sig_cnf_m * diff_proxy_sd_usd, 2),
        })
    return out


def _try_load_optional_root(root):
    p = os.path.join(FB.SM, f'stitched_1m_{root}.parquet')
    if not os.path.exists(p):
        return None
    return F2.load_clean_stitched(root)


def run_dry(start_date=SCREEN_START, end_date=CONFIRM_END, out_path=None, exclude_coil_surge=True):
    """Counts-only dry run: ZERO real trade or target outcomes computed or aggregated."""
    st_nq = F2.load_clean_stitched('NQ')
    rty_bars = _try_load_optional_root('RTY')
    dx_bars = _try_load_optional_root('DX')
    e6_bars = _try_load_optional_root('6E')

    fires, sim_meta = build_simulated_universe(
        st_nq, resolve_outcomes=False, start_date=start_date, end_date=end_date, exclude_coil_surge=exclude_coil_surge,
    )
    f2_df = F2.build_f2_state(
        start_date=start_date, end_date=end_date, st_nq=st_nq,
        rty_bars=rty_bars, dx_bars=dx_bars, e6_bars=e6_bars,
    )
    cov_gate = compute_coverage_gate(f2_df, fires, include_rty=(rty_bars is not None), include_dx=(dx_bars is not None), include_6e=(e6_bars is not None))

    rty_ok = bool(cov_gate.get('RTY', {}).get('gate_pass', False))
    dx_ok = bool(cov_gate.get('DX', {}).get('gate_pass', False))
    e6_ok = bool(cov_gate.get('6E', {}).get('gate_pass', False))
    fx_mode = 'DX' if dx_ok else ('6E' if e6_ok else 'DX')
    fx_ok = dx_ok or e6_ok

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
        'e6_slot_supplied': bool(f2_df['e6_supplied'].iloc[0]) if len(f2_df) else False,
    }

    rng = np.random.default_rng(20261202)
    dry_fires = fires.copy()
    dry_fires['pnl'] = rng.standard_t(4, size=len(dry_fires)) * 100.0
    dry_fires['exit_tod'] = np.minimum(959, dry_fires['tod'].to_numpy(int) + 15)
    dry_fires['bars_held'] = 15

    arms = [a for a in default_grid_arms(include_rty=rty_ok, include_fx=fx_ok, fx_mode=fx_mode) if a['family'] != 'F2T']
    mb = compute_arm_masks(dry_fires, f2_df, arms)
    s2_mask = mb['s2_mask']
    n_f = len(dry_fires)
    dis_rows = []
    for arm in arms:
        aid = arm['id']
        m = mb['arm_masks'][aid]
        dis_allon = int((~m).sum())
        dis_s2 = int((m != s2_mask).sum())
        dis_rows.append({
            'arm_id': aid,
            'bh_family': arm['bh_family'],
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
    scr_days_n = int(fires.loc[fires['date'] <= SCREEN_END, 'date'].nunique()) if len(fires) else 1550
    rty_scr_n = int(fires.loc[(fires['date'] >= RTY_SCREEN_START) & (fires['date'] <= SCREEN_END), 'date'].nunique()) if len(fires) else 1340
    cnf_days_n = int(fires.loc[fires['date'] >= CONFIRM_START, 'date'].nunique()) if len(fires) else 970
    mde_info = compute_pre_freeze_mde(
        n_screen=max(1, scr_days_n), n_rty_screen=max(1, rty_scr_n),
        n_confirm=max(1, cnf_days_n), fires_per_day=len(fires) / max(1, fires['date'].nunique()) if len(fires) else 30.0,
    )

    out = {
        'mode': 'DRY_COUNTS_ONLY',
        'real_outcomes_computed': False,
        'exclude_coil_surge': bool(exclude_coil_surge),
        'window': f'{start_date}..{end_date}',
        'sim_universe_coverage': cov,
        'f2_decision_points': f2_counts,
        'coverage_gate': cov_gate,
        'mde_pre_freeze': mde_info,
        'grid_disagreements': dis_rows,
        's2_dry_on_rate': round(float(s2_mask.mean()), 4) if n_f else 0.0,
    }
    if out_path:
        _assert_worktree_path(out_path)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, indent=2)
    return out


def _markov_zero_mask(rng, n, p_zero, mean_run=15.0):
    """Generate boolean active-day mask (True = non-zero) with Markov-clustered zeros."""
    if p_zero <= 0.0:
        return np.ones(n, dtype=bool)
    if p_zero < 0.15:
        return rng.random(n) >= p_zero
    p_stay_zero = max(0.0, 1.0 - 1.0 / float(mean_run))
    p_enter_zero = (p_zero * (1.0 - p_stay_zero)) / max(1e-9, 1.0 - p_zero)
    p_enter_zero = min(0.99, p_enter_zero)
    is_zero = np.zeros(n, dtype=bool)
    cur = bool(rng.random() < p_zero)
    for t in range(n):
        is_zero[t] = cur
        if cur:
            cur = bool(rng.random() < p_stay_zero)
        else:
            cur = bool(rng.random() < p_enter_zero)
    return ~is_zero


def run_orderflow_calibration(seeds=1000, max_rej=66, base_seed=248001):
    """Section 6 calibration gate: G=8, N in {1523, 710, 265}, p0 up to 0.85, Markov zeros."""
    ns = (1523, 710, 265)
    p0s = (0.05, 0.55, 0.75, 0.85)
    phis = (0.0, 0.4, 0.7)
    cells = []
    all_pass = True
    seed_i = 0
    for n in ns:
        for p0 in p0s:
            for phi in phis:
                rng = np.random.default_rng(base_seed + seed_i)
                seed_i += 1
                rej_two = 0
                rej_one = 0
                for _ in range(seeds):
                    # AR(1) + t(4) daily innovation
                    eps = rng.standard_t(4, size=n) / math.sqrt(2.0)
                    x = np.empty(n, dtype=float)
                    x[0] = eps[0]
                    scale = math.sqrt(max(1e-9, 1.0 - phi * phi))
                    for t in range(1, n):
                        x[t] = phi * x[t - 1] + scale * eps[t]
                    act = _markov_zero_mask(rng, n, p0, mean_run=15.0)
                    d = np.where(act, x, 0.0)
                    jk = _retro_jackknife(d, jk_g=ORDERFLOW_JK_G)
                    if np.isfinite(jk.get('p', np.nan)) and jk['p'] < 0.05:
                        rej_two += 1
                    if np.isfinite(jk.get('p_one_pos', np.nan)) and jk['p_one_pos'] < 0.05:
                        rej_one += 1
                ok = bool(rej_two <= max_rej and rej_one <= max_rej)
                if not ok:
                    all_pass = False
                cells.append({
                    'N': n,
                    'p0': p0,
                    'phi': phi,
                    'G': ORDERFLOW_JK_G,
                    'seeds': seeds,
                    'rej_two': rej_two,
                    'rej_one': rej_one,
                    'pass': ok,
                })
    return {
        'mode': 'ORDERFLOW_CALIBRATION_GATE',
        'G': ORDERFLOW_JK_G,
        'seeds_per_cell': seeds,
        'max_rej_allowed': max_rej,
        'n_cells': len(cells),
        'max_rej_two': max(c['rej_two'] for c in cells) if cells else 0,
        'max_rej_one': max(c['rej_one'] for c in cells) if cells else 0,
        'all_pass': all_pass,
        'cells': cells,
    }


def compute_orderflow_mde(allon_sd_usd, f1_diff_sd_usd, n_screen=1523, n_rty_screen=1353, n_confirm_sealed=265, n_confirm_unsealed=710):
    """Recompute Section 7 80%-power MDE table for G=8 (df=7, family alpha=0.10)."""
    df_t = ORDERFLOW_JK_G - 1  # 7
    t_80 = float(scipy_stats.t.ppf(0.80, df=df_t))
    rows = []
    specs = [
        ('Screen 2017-01..2022-12', n_screen, 12, 'BH q=0.10', 12),
        ('Arm 9 Screen 2017-09..2022-12', n_rty_screen, 12, 'BH q=0.10', 12),
        ('Confirm unsealed (N=710, |S|=1)', n_confirm_unsealed, 1, 'Holm alpha=0.10', 1),
        ('Confirm unsealed (N=710, |S|=4)', n_confirm_unsealed, 4, 'Holm alpha=0.10', 4),
        ('Confirm sealed (N=265, |S|=1)', n_confirm_sealed, 1, 'Holm alpha=0.10', 1),
        ('Confirm sealed (N=265, |S|=4)', n_confirm_sealed, 4, 'Holm alpha=0.10', 4),
    ]
    for label, n_days, m_eff, test_lbl, _ in specs:
        t_crit = float(scipy_stats.t.ppf(1.0 - 0.10 / m_eff, df=df_t))
        mde_sig = (t_crit + t_80) / math.sqrt(max(1, n_days))
        rows.append({
            'window': label,
            'N': n_days,
            'test': test_lbl,
            't_crit': round(t_crit, 4),
            'mde_sigma_d': round(mde_sig, 4),
            'mde_usd_day_f1_sd': round(mde_sig * f1_diff_sd_usd, 2),
            'mde_usd_day_allon_sd': round(mde_sig * allon_sd_usd, 2),
        })
    return {
        'G': ORDERFLOW_JK_G,
        'df': df_t,
        't_80': round(t_80, 4),
        'allon_daily_sd_usd': round(allon_sd_usd, 2),
        'f1_l10_diff_sd_usd': round(f1_diff_sd_usd, 2),
        'rows': rows,
    }


def run_orderflow_dry(out_path=None):
    """Outcome-blind dry run on the real order-flow fire calendar (zero real outcomes)."""
    fires_raw, meta = OU.load_orderflow_candidates(start_date=ORDERFLOW_WARMUP_START, end_date=CONFIRM_END, exclude_sealed=True)
    dry_fires = OU.attach_dry_outcomes(fires_raw, seed=20261202)

    st_nq, rty_bars, dx_bars, e6_bars = _load_real_inputs()
    f2_df = F2.build_f2_state(
        start_date=ORDERFLOW_WARMUP_START, end_date=CONFIRM_END,
        st_nq=st_nq, rty_bars=rty_bars, dx_bars=dx_bars, e6_bars=e6_bars, fx_mode='6E',
    )

    arms = orderflow_grid_arms()
    mb = compute_arm_masks(dry_fires, f2_df, arms, veto_style_only=False, veto_base='ALWAYS_ON', use_utc=True)
    s2_mask = mb['s2_mask']

    man, _ = OU.load_manifest()
    lc_dates = sorted(man.loc[man['live_comparable'], 'date'].tolist())
    scr_days = [d for d in lc_dates if ORDERFLOW_SCREEN_START <= d <= ORDERFLOW_SCREEN_END]
    rty_scr_days = [d for d in lc_dates if ORDERFLOW_RTY_SCREEN_START <= d <= ORDERFLOW_SCREEN_END]
    unsealed_cnf_days = [d for d in lc_dates if CONFIRM_START <= d <= CONFIRM_END and not (ORDERFLOW_SEALED_START <= d <= ORDERFLOW_SEALED_END)]

    f_dates = dry_fires['eff_session_date'].astype(str).to_numpy()
    pnls = dry_fires['pnl'].to_numpy(float)

    dis_rows = []
    allon_sd = 0.0
    f1_diff_sd = 0.0
    for arm in arms:
        aid = arm['id']
        w_start = arm.get('screen_start', ORDERFLOW_SCREEN_START)
        w_days = rty_scr_days if w_start == ORDERFLOW_RTY_SCREEN_START else scr_days
        in_w = (f_dates >= w_start) & (f_dates <= ORDERFLOW_SCREEN_END)
        n_w = int(in_w.sum())
        m_w = mb['arm_masks'][aid][in_w]
        s2_w = s2_mask[in_w]
        dis_allon = int((~m_w).sum())
        dis_s2 = int((m_w != s2_w).sum())

        allon_d = pd.Series(pnls[in_w]).groupby(f_dates[in_w]).sum().reindex(w_days, fill_value=0.0).to_numpy(float)
        arm_d = pd.Series(np.where(m_w, pnls[in_w], 0.0)).groupby(f_dates[in_w]).sum().reindex(w_days, fill_value=0.0).to_numpy(float)
        diff_d = arm_d - allon_d
        zero_d_share = float(np.mean(diff_d == 0.0)) if len(diff_d) else 0.0
        sd_d = float(np.std(diff_d, ddof=1)) if len(diff_d) > 1 else 0.0
        if aid == 'F1_RIDE_L10':
            allon_sd = float(np.std(allon_d, ddof=1)) if len(allon_d) > 1 else 0.0
            f1_diff_sd = sd_d

        dis_rows.append({
            'arm_id': aid,
            'num': arm['num'],
            'family': arm['family'],
            'screen_window': f'{w_start}..{ORDERFLOW_SCREEN_END}',
            'n_days': len(w_days),
            'n_fires': n_w,
            'on_rate': round(float(m_w.mean()), 4) if n_w else 0.0,
            'disagree_vs_allon': dis_allon,
            'disagree_rate_vs_allon': round(dis_allon / max(1, n_w), 4),
            'disagree_vs_s2': dis_s2,
            'disagree_rate_vs_s2': round(dis_s2 / max(1, n_w), 4),
            'zero_d_share': round(zero_d_share, 4),
            'diff_daily_sd_usd': round(sd_d, 2),
        })

    mde = compute_orderflow_mde(
        allon_sd_usd=allon_sd,
        f1_diff_sd_usd=f1_diff_sd,
        n_screen=len(scr_days),
        n_rty_screen=len(rty_scr_days),
        n_confirm_sealed=265,
        n_confirm_unsealed=len(unsealed_cnf_days),
    )

    out = {
        'mode': 'ORDERFLOW_DRY_COUNTS_ONLY',
        'real_outcomes_computed': False,
        'universe_meta': meta,
        'screen_sessions': len(scr_days),
        'rty_screen_sessions': len(rty_scr_days),
        'unsealed_confirm_sessions': len(unsealed_cnf_days),
        's2_dry_on_rate_screen': round(float(s2_mask[(f_dates >= ORDERFLOW_SCREEN_START) & (f_dates <= ORDERFLOW_SCREEN_END)].mean()), 4),
        'grid_disagreements': dis_rows,
        'mde_table': mde,
    }
    if out_path:
        _assert_worktree_path(out_path)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, indent=2)
    return out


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


def format_side_by_side_table(rows):
    """Format Amendment A4 side-by-side comparison table across arm, S2, Always-On, and 4 benchmarks."""
    lines = [
        f"{'ARM':<18} {'FAM':>3} {'N':>5} {'ARM$':>10} {'S2$':>10} {'ALLON$':>10} {'B_TRD$':>10} {'B_HTF$':>10} {'B_LNG$':>10} {'B_NQ$':>10} {'dS2$':>9} {'p1':>8} {'PASS':>5}",
    ]
    for r in rows:
        if r['bh_family'] == 'C':
            lines.append(
                f"{r['arm_id']:<18} {r['bh_family']:>3} {r['n_days']:>5} {str(r.get('total_score')):>10} {'-':>10} {'-':>10} {'-':>10} {'-':>10} {'-':>10} {'-':>10} {str(r.get('mean_d')):>9} {r['p_one']:>8.5f} {str(r.get('screen_pass', r.get('confirm_pass', False))):>5}"
            )
            continue
        bm = r['benchmarks']
        lines.append(
            f"{r['arm_id']:<18} {r['bh_family']:>3} {r['n_days']:>5} "
            f"{r['own_total_pnl']:>10.1f} {r['s2_total_pnl']:>10.1f} {r['allon_total_pnl']:>10.1f} "
            f"{bm['B_TREND']['bench_total']:>10.1f} {bm['B_HTF']['bench_total']:>10.1f} "
            f"{bm['B_LONG_ONLY']['bench_total']:>10.1f} {bm['B_NQ']['bench_total']:>10.1f} "
            f"{r['delta_vs_s2']:>9.1f} {r['p_one']:>8.5f} {str(r.get('screen_pass', r.get('confirm_pass', False))):>5}"
        )
    return '\n'.join(lines)


def _make_synth_st(n_days=220, base=20000.0, seed=101, start='2021-01-04'):
    rng = np.random.default_rng(seed)
    tds = pd.bdate_range(start, periods=n_days)
    rows = []
    for td in tds:
        prev_d = td - pd.Timedelta(days=1)
        idx = pd.date_range(f"{prev_d.strftime('%Y-%m-%d')} 18:00:00", periods=1320, freq='1min', tz='America/New_York').tz_convert('UTC')
        c = base + np.cumsum(rng.normal(0.02, 2.5, len(idx)))
        base = float(c[-1])
        rows.append(pd.DataFrame({
            'open': c - 0.5, 'high': c + 2.5, 'low': c - 2.5, 'close': c,
            'volume': rng.integers(50, 250, len(idx)),
            'bid_volume': rng.integers(20, 120, len(idx)),
            'ask_volume': rng.integers(20, 120, len(idx)),
            'trades': rng.integers(10, 60, len(idx)),
            'contract': 'NQH23', 'trade_date': td, 'roll': False,
        }, index=idx))
    st = pd.concat(rows)
    st.index.name = 'ts_utc'
    st = st.join(FB.adr20_by_session(st), on='trade_date')
    return st


def run_synthetic_check():
    """End-to-end synthetic check of --run-screen and --run-confirm with ZERO ledger writes (cv-111)."""
    stub = StubLedger()
    with tempfile.TemporaryDirectory() as td:
        prereg_p = os.path.join(td, 'PREREG_SYNTH.md')
        with open(prereg_p, 'w', encoding='utf-8') as fh:
            fh.write('# Synthetic Prereg\nStatus: FROZEN\n')

        # Build synthetic 1-min bars spanning screen (2022) and confirmation (2023)
        st_nq = _make_synth_st(n_days=420, base=15000.0, seed=11, start='2021-12-01')
        st_es = _make_synth_st(n_days=420, base=4200.0, seed=12, start='2021-12-01')
        st_zn = _make_synth_st(n_days=420, base=115.0, seed=13, start='2021-12-01')
        st_rty = _make_synth_st(n_days=420, base=2000.0, seed=14, start='2021-12-01')
        st_dx = _make_synth_st(n_days=420, base=102.0, seed=15, start='2021-12-01')

        f2_df = F2.build_f2_state(
            start_date='2021-10-01', end_date='2024-06-30',
            st_nq=st_nq, st_es=st_es, st_zn=st_zn, rty_bars=st_rty, dx_bars=st_dx,
            include_vx=False, include_cot=False,
        )
        f2_tgt = F2.compute_f2_targets(st_nq, f2_df, offs_nq={})

        # Build synthetic RTH fires via real sim_universe.mjs --resolve --exclude-coil-surge
        et = st_nq.index.tz_convert(F2.ET)
        etm = et.hour * 60 + et.minute
        rth = st_nq[(etm >= 570) & (etm < 960)].copy()
        rth['d_str'] = pd.DatetimeIndex(rth['trade_date']).strftime('%Y-%m-%d')
        rth['tod'] = etm[(etm >= 570) & (etm < 960)]
        in_p = os.path.join(td, 'bars.jsonl')
        out_p = os.path.join(td, 'fires.jsonl')
        with open(in_p, 'w', encoding='utf-8') as fh:
            for d_s, g in rth.groupby('d_str', sort=True):
                if len(g) < 30:
                    continue
                r_bars = [
                    {'tod': int(t), 'open': float(o), 'high': float(h), 'low': float(l), 'close': float(c), 'vol': int(v), 'bid_vol': int(bv), 'ask_vol': int(av)}
                    for t, o, h, l, c, v, bv, av in zip(g['tod'], g['open'], g['high'], g['low'], g['close'], g['volume'], g['bid_volume'], g['ask_volume'])
                ]
                fh.write(json.dumps({'date': d_s, 'prevContractSame': True, 'onh': float(g['high'].max() + 5), 'onl': float(g['low'].min() - 5), 'dailyOpen': float(r_bars[0]['open']), 'rth': r_bars}) + '\n')
        proc = subprocess.run(['node', NODE_SIM, '--in', in_p, '--out', out_p, '--resolve', '--exclude-coil-surge'], cwd=ROOT, capture_output=True, text=True, check=True)
        sim_meta = json.loads(proc.stdout.strip().splitlines()[-1])
        fires = pd.DataFrame([json.loads(l) for l in open(out_p) if l.strip()])
        fires['eff_session_date'] = fires['date']
        fires['sess_dir'] = fires['direction'] + '|' + fires['sess']

        arms = default_grid_arms(include_rty=True, include_fx=True, fx_mode='DX')
        # 1. Screen one-shot look (stubbed)
        look1 = guard_and_log_one_shot_look(
            i_am_claude=True, prereg_path=prereg_p,
            family=LOOK_FAMILY, data_window=f'{SCREEN_START}..{SCREEN_END}',
            ref=REF_SCREEN, tests=len(arms), label='synthetic screen',
            require_clean_tree=False, ledger=stub,
        )
        scr = run_screen(fires, f2_df, f2_tgt, st_nq=st_nq, arms=arms, n_placebo=30)

        # Verify duplicate screen look is refused
        dup_refused = False
        try:
            guard_and_log_one_shot_look(
                i_am_claude=True, prereg_path=prereg_p,
                family=LOOK_FAMILY, data_window=f'{SCREEN_START}..{SCREEN_END}',
                ref=REF_SCREEN, tests=len(arms), label='dup',
                require_clean_tree=False, ledger=stub,
            )
        except RuntimeError:
            dup_refused = True

        # Verify 0-survivor confirm refuses WITHOUT spending Look 2
        zero_refused = False
        try:
            run_confirm(fires, f2_df, f2_tgt, survivors=[], st_nq=st_nq, arms=arms)
        except RuntimeError:
            zero_refused = True

        # 2. Confirm one-shot look (force 2 synthetic survivors if none passed random walk)
        surv = scr['survivors'] if scr['survivors'] else ['F1_RIDE_L10', 'F2T_RTH']
        look2 = guard_and_log_one_shot_look(
            i_am_claude=True, prereg_path=prereg_p,
            family=LOOK_FAMILY, data_window=f'{CONFIRM_START}..{CONFIRM_END}',
            ref=REF_CONFIRM, tests=len(surv), label='synthetic confirm',
            require_clean_tree=False, ledger=stub,
        )
        cnf = run_confirm(fires, f2_df, f2_tgt, survivors=surv, st_nq=st_nq, arms=arms)

    return {
        'synthetic_check': 'PASS',
        'ledger_writes_real_db': 0,
        'stub_ledger_rows': len(stub.rows),
        'sim_fires': int(len(fires)),
        'exclude_coil_surge': bool(sim_meta.get('exclude_coil_surge')),
        'arms_screened': len(scr['rows']),
        'families_screened': sorted(set(r['bh_family'] for r in scr['rows'])),
        'dup_screen_refused': dup_refused,
        'zero_survivors_confirm_refused': zero_refused,
        'confirm_survivors_scored': cnf['n_survivors_scored'],
        'confirm_non_survivors_scored': cnf['non_survivors_scored'],
        'confirm_n_days': cnf['rows'][0]['n_days'] if cnf['rows'] else 0,
        'look1_id_stub': look1['look_id'],
        'look2_id_stub': look2['look_id'],
        'screen_table': format_side_by_side_table(scr['rows']),
        'confirm_table': format_side_by_side_table(cnf['rows']),
    }


def _load_real_inputs():
    st_nq = F2.load_clean_stitched('NQ')
    rty_bars = _try_load_optional_root('RTY')
    dx_bars = _try_load_optional_root('DX')
    e6_bars = _try_load_optional_root('6E')
    return st_nq, rty_bars, dx_bars, e6_bars


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', choices=['simulated', 'orderflow'], default='simulated')
    ap.add_argument('--dry', action='store_true', help='Counts-only dry run + coverage gate + MDE (no outcomes)')
    ap.add_argument('--coverage-gate', action='store_true', help='Counts-only RTY/DX/6E coverage gate table')
    ap.add_argument('--calibrate-orderflow', action='store_true', help='Section 6 G=8 calibration gate (N in {1523,710,265}, p0<=0.85)')
    ap.add_argument('--run-screen', action='store_true', help='One-shot Look 1 with BH families')
    ap.add_argument('--pipeline-check', action='store_true', help='orderflow: the full screen code path on the ALREADY-READ 2023-03-07..2025-05-16 window (0-test look, cv-111)')
    ap.add_argument('--run-confirm', action='store_true', help='One-shot Look 2 on --survivors only')
    ap.add_argument('--synthetic-check', action='store_true', help='End-to-end synthetic check (zero ledger writes)')
    ap.add_argument('--prereg', default=None, help='Path to frozen prereg markdown')
    ap.add_argument('--survivors', default=None, help='Path to committed survivor manifest JSON for --run-confirm')
    ap.add_argument('--survivors-out', default=None)
    ap.add_argument('--i-am-claude', action='store_true', help='Required confirmation flag for ledgered looks')
    ap.add_argument('--include-coil-surge', action='store_true', help='Sensitivity only: include detectCoilSurge (primary excludes it)')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()

    if a.prereg is None:
        a.prereg = ORDERFLOW_DEFAULT_PREREG if a.universe == 'orderflow' else DEFAULT_PREREG
    if a.survivors_out is None:
        fname = 'orderflow_retro_survivors_20261202.json' if a.universe == 'orderflow' else 'edge_factory_retro_survivors_20261202.json'
        a.survivors_out = os.path.join(ROOT, 'reports', fname)

    exclude_coil = not a.include_coil_surge

    if a.calibrate_orderflow:
        cal = run_orderflow_calibration()
        out_p = a.out or os.path.join(WORK_DIR, 'orderflow_calibration_gate.json')
        _assert_worktree_path(out_p)
        os.makedirs(os.path.dirname(out_p), exist_ok=True)
        with open(out_p, 'w', encoding='utf-8') as fh:
            json.dump(cal, fh, indent=2)
        print(f"ORDERFLOW_CALIBRATION_GATE all_pass={cal['all_pass']} G={cal['G']} cells={cal['n_cells']} max_two={cal['max_rej_two']}/1000 max_one={cal['max_rej_one']}/1000")
        print(f"{'N':>6} {'p0':>6} {'phi':>5} {'G':>3} {'two':>6} {'one':>6} {'PASS':>6}")
        for c in cal['cells']:
            print(f"{c['N']:>6} {c['p0']:>6.2f} {c['phi']:>5.1f} {c['G']:>3} {c['rej_two']:>6} {c['rej_one']:>6} {str(c['pass']):>6}")
        if not cal['all_pass']:
            sys.exit(1)
        return

    if a.synthetic_check:
        res = run_synthetic_check()
        print(f"SYNTHETIC_CHECK={res['synthetic_check']} ledger_writes_real_db={res['ledger_writes_real_db']} stub_rows={res['stub_ledger_rows']}")
        print(f"  sim_fires={res['sim_fires']} exclude_coil_surge={res['exclude_coil_surge']} arms_screened={res['arms_screened']} families={res['families_screened']}")
        print(f"  dup_screen_refused={res['dup_screen_refused']} zero_survivors_confirm_refused={res['zero_survivors_confirm_refused']}")
        print(f"  confirm_survivors_scored={res['confirm_survivors_scored']} confirm_non_survivors_scored={res['confirm_non_survivors_scored']}")
        print("\n[SYNTHETIC SCREEN TABLE]\n" + res['screen_table'])
        print("\n[SYNTHETIC CONFIRM TABLE]\n" + res['confirm_table'])
        return

    if a.universe == 'orderflow':
        if a.pipeline_check:
            # cv-111 (prereg section 8 item 4): the screen code path end to end on read data, before freeze. Fires ONLY from this window
            # (F1 cold-starts here), so no 2017-2022 screen outcome is touched; F2 market state is built from 2022-06 for warm-up.
            if not a.i_am_claude:
                raise RuntimeError('Refusing --pipeline-check without --i-am-claude')
            p0, p1 = '2023-03-07', '2025-05-16'
            arms = [dict(x, screen_start=p0) for x in orderflow_grid_arms()]
            st_nq, rty_bars, dx_bars, e6_bars = _load_real_inputs()
            st_nq_p = st_nq[pd.DatetimeIndex(st_nq['trade_date']).strftime('%Y-%m-%d') <= p1]
            f2_p = F2.build_f2_state(start_date='2022-06-01', end_date=p1, st_nq=st_nq_p, rty_bars=rty_bars, dx_bars=dx_bars,
                                     e6_bars=e6_bars, fx_mode='6E')
            f2_tgt = None  # J192: orderflow has no F2T arms; never compute NQ outcome targets (before a look or at all)
            fires_raw, _ = OU.load_orderflow_candidates(start_date=p0, end_date=p1, exclude_sealed=True)
            man, _ = OU.load_manifest()
            lc_days = sorted(man.loc[man['live_comparable'], 'date'].tolist())
            out_p = a.out or os.path.join(WORK_DIR, 'orderflow_pipeline_check.json')
            _assert_worktree_path(out_p)
            look_id = _ledger_log_look(dict(family=ORDERFLOW_LOOK_FAMILY, dataWindow=f'{p0}..{p1} (already read; pipeline check)', kind='EXPLORE',
                                            tests=0, label='Order-flow grid: screen code path on the already-read 2023-03..2025-05 window before freeze (cv-111), no new test',
                                            script='scripts/edge_factory/retro.py', prereg=os.path.relpath(a.prereg, ROOT)))
            fires = OU.attach_real_outcomes(fires_raw, look_logged=True, allow_sealed=False)
            res = run_screen(fires, f2_p, f2_tgt, st_nq=st_nq_p, arms=arms, universe='orderflow', screen_start=p0, screen_end=p1,
                             all_days_override=lc_days)
            res['look'] = {'look_id': look_id, 'pipeline_check': True}
            os.makedirs(os.path.dirname(out_p), exist_ok=True)
            with open(out_p, 'w', encoding='utf-8') as fh:
                json.dump(res, fh, indent=2, default=float)
            print(format_side_by_side_table(res['rows']))
            print(f'orderflow --pipeline-check complete (look {look_id}) -> {out_p}')
            return
        if a.run_screen:
            arms = orderflow_grid_arms()
            st_nq, rty_bars, dx_bars, e6_bars = _load_real_inputs()
            st_nq_scr = st_nq[pd.DatetimeIndex(st_nq['trade_date']).strftime('%Y-%m-%d') <= ORDERFLOW_SCREEN_END]
            f2_scr = F2.build_f2_state(
                start_date=ORDERFLOW_WARMUP_START, end_date=ORDERFLOW_SCREEN_END,
                st_nq=st_nq_scr, rty_bars=rty_bars, dx_bars=dx_bars, e6_bars=e6_bars, fx_mode='6E',
            )
            f2_tgt = None  # J192: orderflow has no F2T arms; never compute NQ outcome targets (before a look or at all)
            fires_raw, _ = OU.load_orderflow_candidates(start_date=ORDERFLOW_WARMUP_START, end_date=ORDERFLOW_SCREEN_END, exclude_sealed=True)
            out_p = a.out or os.path.join(WORK_DIR, 'orderflow_screen.json')
            _assert_worktree_path(a.survivors_out)                  # Claude audit of J190: every outcome-blind input and check BEFORE the look
            _assert_worktree_path(out_p)
            man, _ = OU.load_manifest()
            lc_days = sorted(man.loc[man['live_comparable'], 'date'].tolist())
            look_meta = guard_and_log_one_shot_look(
                i_am_claude=a.i_am_claude,
                prereg_path=a.prereg,
                family=ORDERFLOW_LOOK_FAMILY,
                data_window=f'{ORDERFLOW_SCREEN_START}..{ORDERFLOW_SCREEN_END}',
                ref=ORDERFLOW_REF_SCREEN,
                tests=len(arms),
                label='Order-Flow Edge Grid Look 1 (Screen 2017-2022)',
                require_clean_tree=True,
                extra_notes={'warmup': f'{ORDERFLOW_WARMUP_START}..2016-12-31'},
            )
            fires = OU.attach_real_outcomes(fires_raw, look_logged=True, allow_sealed=False)
            res = run_screen(
                fires, f2_scr, f2_tgt, st_nq=st_nq_scr, arms=arms,
                universe='orderflow', screen_start=ORDERFLOW_SCREEN_START, screen_end=ORDERFLOW_SCREEN_END,
                all_days_override=lc_days,
            )
            res['look'] = look_meta
            manifest = {
                'survivors': res['survivors'],
                'survivors_by_family': res['survivors_by_family'],
                'look_1_id': look_meta['look_id'],
                'look_1_ref': look_meta['ref'],
                'prereg_sha256': look_meta['prereg_sha256'],
                'git_head': look_meta['git_head'],
            }
            _assert_worktree_path(a.survivors_out)
            os.makedirs(os.path.dirname(os.path.abspath(a.survivors_out)), exist_ok=True)
            with open(a.survivors_out, 'w', encoding='utf-8') as fh:
                json.dump(manifest, fh, indent=2, default=float)
            os.makedirs(os.path.dirname(os.path.abspath(out_p)), exist_ok=True)
            with open(out_p, 'w', encoding='utf-8') as fh:
                json.dump(res, fh, indent=2, default=float)
            print(format_side_by_side_table(res['rows']))
            print(f"\norderflow --run-screen complete -> {out_p} | survivors ({len(res['survivors'])}) -> {a.survivors_out}")
            return

        if a.run_confirm:
            if not a.survivors or not os.path.exists(a.survivors):
                raise RuntimeError(f'Refusing --run-confirm: missing --survivors manifest {a.survivors}')
            with open(a.survivors, 'r', encoding='utf-8') as fh:
                manifest = json.load(fh)
            survivors = manifest.get('survivors', [])
            if len(survivors) == 0:
                raise RuntimeError('Refusing --run-confirm: 0 survivors in manifest (Look 2 NOT spent)')
            # Claude audit of J190: the sealed year has no bars, fires or manifest days yet (scratch/volbars500_10y skipped it). Spending the
            # sealed look now would score an empty window. Building them inside the spend is a separate, reviewed step (prereg section 8);
            # until it exists, refuse BEFORE the look.
            _sf, _ = OU.load_orderflow_candidates(start_date=ORDERFLOW_SEALED_START, end_date=ORDERFLOW_SEALED_END, exclude_sealed=False)
            _man, _ = OU.load_manifest()
            if len(_sf) == 0 or not _man['date'].between(ORDERFLOW_SEALED_START, ORDERFLOW_SEALED_END).any():
                raise RuntimeError('Refusing --run-confirm: no sealed-year bars / fires / manifest days built yet; build them inside the spend first (Look 2 NOT spent)')
            look_meta = guard_and_log_one_shot_look(
                i_am_claude=a.i_am_claude,
                prereg_path=a.prereg,
                family=ORDERFLOW_LOOK_FAMILY,
                data_window=f'{ORDERFLOW_SEALED_START}..{ORDERFLOW_SEALED_END}',
                ref=ORDERFLOW_REF_CONFIRM,
                tests=len(survivors),
                label='Order-Flow Edge Grid Look 2 (Sealed Confirmation 2025-05-17..2026-06-14)',
                require_clean_tree=True,
                extra_notes={'look_1_id': manifest.get('look_1_id'), 'survivors': survivors},
                sealed=True,
            )
            st_nq_all, rty_bars, dx_bars, e6_bars = _load_real_inputs()
            st_nq = st_nq_all[pd.DatetimeIndex(st_nq_all['trade_date']).strftime('%Y-%m-%d') <= ORDERFLOW_SEALED_END]   # J192: no post-sealed bars in memory
            f2_df = F2.build_f2_state(
                start_date=ORDERFLOW_WARMUP_START, end_date=ORDERFLOW_SEALED_END,
                st_nq=st_nq, rty_bars=rty_bars, dx_bars=dx_bars, e6_bars=e6_bars, fx_mode='6E',
            )
            f2_tgt = None  # J192: orderflow has no F2T arms; never compute NQ outcome targets (before a look or at all)
            fires_raw, _ = OU.load_orderflow_candidates(start_date=ORDERFLOW_WARMUP_START, end_date=ORDERFLOW_SEALED_END, exclude_sealed=False)
            fires = OU.attach_real_outcomes(fires_raw, look_logged=True, allow_sealed=True)
            man, _ = OU.load_manifest()
            lc_days = sorted(man.loc[man['live_comparable'], 'date'].tolist())
            res = run_confirm(
                fires, f2_df, f2_tgt, survivors=survivors, st_nq=st_nq, arms=orderflow_grid_arms(),
                universe='orderflow', confirm_start=ORDERFLOW_SEALED_START, confirm_end=ORDERFLOW_SEALED_END,
                all_days_override=lc_days, is_sealed=True,
            )
            res['look'] = look_meta
            out_p = a.out or os.path.join(WORK_DIR, 'orderflow_confirm.json')
            _assert_worktree_path(out_p)
            os.makedirs(os.path.dirname(os.path.abspath(out_p)), exist_ok=True)
            with open(out_p, 'w', encoding='utf-8') as fh:
                json.dump(res, fh, indent=2, default=float)
            print(format_side_by_side_table(res['rows']))
            print(f"\norderflow --run-confirm complete -> {out_p} | proven={res['proven_arms']}")
            return

        # Orderflow --dry
        out_p = a.out or os.path.join(WORK_DIR, 'orderflow_dry.json')
        res = run_orderflow_dry(out_path=out_p)
        um = res['universe_meta']
        print(f"orderflow --dry: {um['kept_fires']} kept fires ({um['excluded_non_live_comparable_fires']} non-live_comparable excluded), real_outcomes={res['real_outcomes_computed']}")
        print(f"  screen_sessions={res['screen_sessions']} rty_screen_sessions={res['rty_screen_sessions']} unsealed_confirm_sessions={res['unsealed_confirm_sessions']} s2_dry_on={res['s2_dry_on_rate_screen']}")
        print(f"  by_style={um['by_style']} | vac_turn_overlap={um['vac_turn_overlap_same_bar_dir']} | vac_gbx_gap_fail={um['vac_gbx_gap_fail_count']}")
        print("\nPer-arm ON share & disagreement (Screen 2017-01..2022-12, Arm 9 from 2017-09):")
        print(f"  {'#':>2} {'ARM':<18} {'TYPE':<8} {'N_DAYS':>6} {'N_FIRE':>7} {'ON%':>7} {'DIS_ALLON':>10} {'RATE':>7} {'DIS_S2':>8} {'RATE':>7} {'ZERO_D%':>8} {'DIFF_SD$':>9}")
        for g in res['grid_disagreements']:
            print(f"  {g['num']:>2} {g['arm_id']:<18} {g['family']:<8} {g['n_days']:>6} {g['n_fires']:>7} {g['on_rate']:>7.4f} {g['disagree_vs_allon']:>10} {g['disagree_rate_vs_allon']:>7.4f} {g['disagree_vs_s2']:>8} {g['disagree_rate_vs_s2']:>7.4f} {g['zero_d_share']:>8.4f} {g['diff_daily_sd_usd']:>9.2f}")
        mde = res['mde_table']
        print(f"\nMDE table (G={mde['G']}, df={mde['df']}, t_80={mde['t_80']}, ALLON_SD=${mde['allon_daily_sd_usd']}/day, F1_DIFF_SD=${mde['f1_l10_diff_sd_usd']}/day):")
        print(f"  {'WINDOW':<34} {'N':>5} {'TEST':<16} {'t_crit':>7} {'MDE_sig':>8} {'MDE_F1$':>9} {'MDE_ALL$':>9}")
        for r in mde['rows']:
            print(f"  {r['window']:<34} {r['N']:>5} {r['test']:<16} {r['t_crit']:>7.4f} {r['mde_sigma_d']:>8.4f} {r['mde_usd_day_f1_sd']:>9.2f} {r['mde_usd_day_allon_sd']:>9.2f}")
        return

    if a.coverage_gate:
        st_nq, rty_bars, dx_bars, e6_bars = _load_real_inputs()
        fires, _ = build_simulated_universe(st_nq, resolve_outcomes=False, start_date=SCREEN_START, end_date=CONFIRM_END, exclude_coil_surge=exclude_coil)
        f2_df = F2.build_f2_state(start_date=SCREEN_START, end_date=CONFIRM_END, st_nq=st_nq, rty_bars=rty_bars, dx_bars=dx_bars, e6_bars=e6_bars)
        cov_gate = compute_coverage_gate(f2_df, fires, include_rty=(rty_bars is not None), include_dx=(dx_bars is not None), include_6e=(e6_bars is not None))
        out_p = a.out or os.path.join(WORK_DIR, 'retro_coverage_gate.json')
        _assert_worktree_path(out_p)
        os.makedirs(os.path.dirname(out_p), exist_ok=True)
        with open(out_p, 'w', encoding='utf-8') as fh:
            json.dump(cov_gate, fh, indent=2)
        print(json.dumps(cov_gate, indent=2))
        return

    if a.run_screen:
        if a.include_coil_surge:
            raise RuntimeError('Refusing: --include-coil-surge is a sensitivity run and must never spend the primary Look 1 ref (J181)')
        st_nq, rty_bars, dx_bars, e6_bars = _load_real_inputs()
        # Check coverage gate first (zero outcomes) to determine Family B arms
        fires_det, _ = build_simulated_universe(st_nq, resolve_outcomes=False, start_date=SCREEN_START, end_date=CONFIRM_END, exclude_coil_surge=exclude_coil)
        f2_df = F2.build_f2_state(start_date=SCREEN_START, end_date=CONFIRM_END, st_nq=st_nq, rty_bars=rty_bars, dx_bars=dx_bars, e6_bars=e6_bars)
        cov_gate = compute_coverage_gate(f2_df, fires_det, include_rty=(rty_bars is not None), include_dx=(dx_bars is not None), include_6e=(e6_bars is not None))
        rty_ok = bool(cov_gate.get('RTY', {}).get('gate_pass', False))
        dx_ok = bool(cov_gate.get('DX', {}).get('gate_pass', False))
        e6_ok = bool(cov_gate.get('6E', {}).get('gate_pass', False))
        fx_mode = 'DX' if dx_ok else ('6E' if e6_ok else 'DX')
        arms = default_grid_arms(include_rty=rty_ok, include_fx=(dx_ok or e6_ok), fx_mode=fx_mode)
        # J181 fix 4: rebuild F2 with the gate-chosen fx_mode so sig_fx always matches the arm's name
        f2_df = F2.build_f2_state(start_date=SCREEN_START, end_date=CONFIRM_END, st_nq=st_nq, rty_bars=rty_bars, dx_bars=dx_bars, e6_bars=e6_bars, fx_mode=fx_mode)

        look_meta = guard_and_log_one_shot_look(
            i_am_claude=a.i_am_claude,
            prereg_path=a.prereg,
            family=LOOK_FAMILY,
            data_window=f'{SCREEN_START}..{SCREEN_END}',
            ref=REF_SCREEN,
            tests=len(arms),
            label='Edge Factory 10yr retro Look 1 (Screen 2016-2022)',
            require_clean_tree=True,
            extra_notes={'exclude_coil_surge': exclude_coil, 'rty_ok': rty_ok, 'dx_ok': dx_ok, 'e6_ok': e6_ok, 'fx_mode': fx_mode},
        )
        fires, _ = build_simulated_universe(st_nq, resolve_outcomes=True, start_date=SCREEN_START, end_date=SCREEN_END, exclude_coil_surge=exclude_coil)
        f2_scr = f2_df[pd.to_datetime(f2_df['trade_date']).dt.strftime('%Y-%m-%d') <= SCREEN_END].copy()
        st_nq_scr = st_nq[pd.DatetimeIndex(st_nq['trade_date']).strftime('%Y-%m-%d') <= SCREEN_END]  # J181: no 2023+ NQ bars in memory for outcomes
        f2_tgt = F2.compute_f2_targets(st_nq_scr, f2_scr)
        res = run_screen(fires, f2_scr, f2_tgt, st_nq=st_nq_scr, arms=arms)
        res['look'] = look_meta

        manifest = {
            'survivors': res['survivors'],
            'survivors_by_family': res['survivors_by_family'],
            'look_1_id': look_meta['look_id'],
            'look_1_ref': look_meta['ref'],
            'prereg_sha256': look_meta['prereg_sha256'],
            'git_head': look_meta['git_head'],
            'exclude_coil_surge': exclude_coil,
            'rty_ok': rty_ok,
            'dx_ok': dx_ok,
            'e6_ok': e6_ok,
            'fx_mode': fx_mode,
        }
        _assert_worktree_path(a.survivors_out)
        os.makedirs(os.path.dirname(a.survivors_out), exist_ok=True)
        with open(a.survivors_out, 'w', encoding='utf-8') as fh:
            json.dump(manifest, fh, indent=2)

        out_p = a.out or os.path.join(WORK_DIR, 'retro_screen.json')
        _assert_worktree_path(out_p)
        os.makedirs(os.path.dirname(out_p), exist_ok=True)
        with open(out_p, 'w', encoding='utf-8') as fh:
            json.dump(res, fh, indent=2)
        print(format_side_by_side_table(res['rows']))
        print(f"\nretro --run-screen complete -> {out_p} | survivors ({len(res['survivors'])}) -> {a.survivors_out}")
        return

    if a.run_confirm:
        if a.include_coil_surge:
            raise RuntimeError('Refusing: --include-coil-surge must never spend the primary Look 2 ref (J181)')
        if not a.survivors or not os.path.exists(a.survivors):
            raise RuntimeError(f'Refusing --run-confirm: missing --survivors manifest {a.survivors}')
        with open(a.survivors, 'r', encoding='utf-8') as fh:
            manifest = json.load(fh)
        survivors = manifest.get('survivors', [])
        if len(survivors) == 0:
            raise RuntimeError('Refusing --run-confirm: 0 survivors in manifest (Look 2 NOT spent)')

        arms = default_grid_arms(
            include_rty=bool(manifest.get('rty_ok', False)),
            include_fx=bool(manifest.get('dx_ok', False) or manifest.get('e6_ok', False)),
            fx_mode=manifest.get('fx_mode', 'DX'),
        )
        look_meta = guard_and_log_one_shot_look(
            i_am_claude=a.i_am_claude,
            prereg_path=a.prereg,
            family=LOOK_FAMILY,
            data_window=f'{CONFIRM_START}..{CONFIRM_END}',
            ref=REF_CONFIRM,
            tests=len(survivors),
            label='Edge Factory 10yr retro Look 2 (Confirmation 2023-2026)',
            require_clean_tree=True,
            extra_notes={'look_1_id': manifest.get('look_1_id'), 'survivors': survivors},
        )
        st_nq, rty_bars, dx_bars, e6_bars = _load_real_inputs()
        fires, _ = build_simulated_universe(st_nq, resolve_outcomes=True, start_date=SCREEN_START, end_date=CONFIRM_END, exclude_coil_surge=exclude_coil)
        f2_df = F2.build_f2_state(start_date=SCREEN_START, end_date=CONFIRM_END, st_nq=st_nq, rty_bars=rty_bars, dx_bars=dx_bars, e6_bars=e6_bars, fx_mode=manifest.get('fx_mode', 'DX'))
        f2_tgt = F2.compute_f2_targets(st_nq, f2_df)
        res = run_confirm(fires, f2_df, f2_tgt, survivors=survivors, st_nq=st_nq, arms=arms)
        res['look'] = look_meta

        out_p = a.out or os.path.join(WORK_DIR, 'retro_confirm.json')
        _assert_worktree_path(out_p)
        os.makedirs(os.path.dirname(out_p), exist_ok=True)
        with open(out_p, 'w', encoding='utf-8') as fh:
            json.dump(res, fh, indent=2)
        print(format_side_by_side_table(res['rows']))
        print(f"\nretro --run-confirm complete -> {out_p} | proven={res['proven_arms']}")
        return

    # Default / --dry
    out_p = a.out or os.path.join(WORK_DIR, 'retro_dry.json')
    res = run_dry(out_path=out_p, exclude_coil_surge=exclude_coil)
    cov = res['sim_universe_coverage']
    print(f"retro --dry: {cov['total_simulated_fires']} simulated fires ({cov['date_range']}, {cov['n_sessions_with_fires']} sessions), exclude_coil_surge={res['exclude_coil_surge']}, real_outcomes={res['real_outcomes_computed']}")
    print("F2 decision points:", json.dumps(res['f2_decision_points']))
    if res['coverage_gate']:
        print("Coverage gate:", json.dumps(res['coverage_gate']))
    print("Pre-freeze MDE:", json.dumps(res['mde_pre_freeze']))
    print("\nDetector coverage:")
    for d in cov['detectors']:
        print(f"  {d['detector']:<24} [{d['style_group']}] total={d['total_fires']:>6} | by_year={d['by_year']}")
    print("\nMacro-unit totals:", json.dumps(cov['by_unit_total']))
    print("Unsimulated live families:", [x['family'] for x in cov['unsimulated_live_families']])
    print("\nGrid disagreement rates (dry):")
    print(f"  {'ARM':<18} {'FAM':>3} {'TYPE':<8} {'ON%':>7} {'DIS_ALLON':>10} {'RATE':>7} {'DIS_S2':>8} {'RATE':>7} {'SOURCE'}")
    for g in res['grid_disagreements']:
        print(f"  {g['arm_id']:<18} {g['bh_family']:>3} {g['family']:<8} {g['on_rate']:>7.4f} {g['disagree_vs_allon']:>10} {g['disagree_rate_vs_allon']:>7.4f} {g['disagree_vs_s2']:>8} {g['disagree_rate_vs_s2']:>7.4f} {g['mask_input_source']}")


if __name__ == '__main__':
    main()
