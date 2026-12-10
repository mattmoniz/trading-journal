"""Register row 436 (Addendum 3): forward paper flag for break-and-run through an unfinished high/low.
FROZEN prereg: docs/MODEL_TILT_AND_UNFINISHED_BREAK_PREREG_20261210.md (Addendum 3 + Addendum 1).
Paper only. Blind stream: log, dry, and show NEVER compute, print, or store break-and-run dollars.

Stages:
  selftest  synthetic checks only (including causality: ticks >= entry_ns cannot change any label)
  dry       wiring check on completed sessions 2026-12-01..2026-12-09 + parity on 10 2019-2020 longs -> dry_counts.json
  log       completed sessions from FORWARD_FROM = 2026-12-11 on -> trades.parquet + board.json (counts only)
  show      counts only from saved trades.parquet
  read      the ONE pre-registered read (40 unfinished longs or 52 weeks); logs FORWARD look first
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/unfinished_break_forward.py <selftest|dry|log|show|read>"""
import datetime
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts'), os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import break_run_forward as BRF  # noqa: E402
import footprint_unfinished as FU  # noqa: E402
import next_move_seq as NM  # noqa: E402
import squeeze_flip_cvd as SFC  # noqa: E402
import store as ST  # noqa: E402
import tilt_unfinished_break as TUB  # noqa: E402

SYM = BRF.SYM
FORWARD_FROM = '2026-12-11'
READ_UNF_LONGS = 40
READ_WEEKS = 52
READ_BY = (datetime.date.fromisoformat(FORWARD_FROM) + datetime.timedelta(weeks=READ_WEEKS)).isoformat()
READ_RULE = '40 unfinished longs or 52 weeks'
DRY_START, DRY_END = '2026-12-01', '2026-12-09'
PARITY_N = 10

FAMILY = TUB.FAMILY
PREREG = TUB.PREREG
SCRIPT = 'scripts/edge_plan/unfinished_break_forward.py'
OUTD = os.path.join(ROOT, 'scratch', 'edge_plan', 'unfinished_break_forward')
LOG_PARQUET = os.path.join(OUTD, 'trades.parquet')
BOARD_JSON = os.path.join(OUTD, 'board.json')
DRY_JSON = os.path.join(OUTD, 'dry_counts.json')
READ_JSON = os.path.join(OUTD, 'read.json')
FORBIDDEN_BLIND_KEYS = {'gross', 'gross_pts', 'usd', 'net_usd', 'pnl', 'mean_usd', 'sum_usd'}
USAGE = __doc__.splitlines()[-1]


def parse_cli(argv):
    """Strict CLI parser: unknown stages or extra arguments print usage and exit."""
    if len(argv) != 1 or argv[0] not in ('selftest', 'dry', 'log', 'show', 'read'):
        sys.exit(USAGE)
    return argv[0]


def load_session_ticks(date_str):
    """Load one session's ticks from scratch/stat_model/ticks/NQ via store.load_session."""
    orig_ticks = ST.TICKS
    ST.TICKS = os.path.join(NM.SM, 'ticks')
    try:
        sess = ST.load_session(date_str, SYM)
    finally:
        ST.TICKS = orig_ticks
    if sess is None or len(sess) == 0:
        return None
    return sess


def label_trade_from_ticks(sess, date_str, cell, m_break, level, is_long, entry_ns):
    """Label one break trade using ONLY ticks strictly before entry_ns.
    Reuses footprint_unfinished.extract_bar_extremes and tilt_unfinished_break.match_range_extreme_bars."""
    if sess is None or len(sess) == 0:
        return dict(matched=False, label='UNMATCHED', unfinished_t5=False,
                    matched_sec_end=float('nan'), extreme_bid=float('nan'), extreme_ask=float('nan'))
    ts_us = sess['ts_us'].to_numpy(np.int64)
    sub = sess[ts_us * 1000 < int(entry_ns)]
    if len(sub) == 0:
        return dict(matched=False, label='UNMATCHED', unfinished_t5=False,
                    matched_sec_end=float('nan'), extreme_bid=float('nan'), extreme_ask=float('nan'))

    ts = sub['sec'].to_numpy(np.float64)
    px = sub['price'].to_numpy(np.float64)
    sz = sub['size'].to_numpy(np.float64)
    sd = np.nan_to_num(sub['side'].to_numpy(np.float64), nan=0.0)
    sec_end, hi, lo, hb, ha, lb, la, _ = FU.extract_bar_extremes(ts, px, sz, sd, float(NM.VB))
    if len(sec_end) == 0:
        return dict(matched=False, label='UNMATCHED', unfinished_t5=False,
                    matched_sec_end=float('nan'), extreme_bid=float('nan'), extreme_ask=float('nan'))

    dur = np.diff(sec_end, prepend=ts[0])
    dm_val = NM.day_ord(date_str)
    b5_day = dict(
        dm=np.full(len(sec_end), dm_val, np.int32),
        sec_end=sec_end,
        dur=dur,
        h=hi,
        l=lo,
    )
    mat, unf, unf5, mix = TUB.match_range_extreme_bars(
        np.array([dm_val], np.int32),
        np.array([str(cell)], dtype=object),
        np.array([int(m_break)], np.int32),
        np.array([float(level)], np.float64),
        b5_day, hb, ha, lb, la, is_long=bool(is_long),
    )
    if not mat[0]:
        return dict(matched=False, label='UNMATCHED', unfinished_t5=False,
                    matched_sec_end=float('nan'), extreme_bid=float('nan'), extreme_ask=float('nan'))
    j = int(mix[0])
    bid_v = float(hb[j] if is_long else lb[j])
    ask_v = float(ha[j] if is_long else la[j])
    return dict(
        matched=True,
        label='UNFINISHED' if unf[0] else 'FINISHED',
        unfinished_t5=bool(unf5[0]),
        matched_sec_end=float(sec_end[j]),
        extreme_bid=bid_v,
        extreme_ask=ask_v,
    )


def label_trades(Tr):
    """Label every trade in break_run_forward's book dataframe Tr. Outcome-free (no gross/dollars)."""
    cols = ['trade_date', 'cell', 'side', 'entry_ns', 'entry_et', 'break_ns', 'm_break', 'm_in',
            'range_extreme', 'matched', 'matched_sec_end', 'extreme_bid', 'extreme_ask',
            'label', 'unfinished_t5', 'evening_missing']
    if not len(Tr):
        return pd.DataFrame(columns=cols)

    tick_cache = {}
    rows = []
    td_ser = pd.to_datetime(Tr['trade_date'])
    m_brk_arr = SFC.ns_minute(td_ser, Tr['ns'].to_numpy(np.int64))
    entry_ns_arr = Tr['ns'].to_numpy(np.int64) + BRF.V.NS
    m_in_arr = SFC.ns_minute(td_ser, entry_ns_arr)

    for idx, z in enumerate(Tr.itertuples(index=False)):
        ds = pd.Timestamp(z.trade_date).date().isoformat()
        if ds not in tick_cache:
            tick_cache[ds] = load_session_ticks(ds)
        sess = tick_cache[ds]
        is_long = int(z.side) == 1
        level = float(z.H) if is_long else float(z.L)
        ens = int(entry_ns_arr[idx])
        res = label_trade_from_ticks(sess, ds, z.cell, int(m_brk_arr[idx]), level, is_long, ens)
        et_str = pd.Timestamp(ens, tz='UTC').tz_convert('America/New_York').strftime('%Y-%m-%d %H:%M')
        ev_miss = bool(sess.attrs.get('evening_missing', True)) if sess is not None else True
        rows.append(dict(
            trade_date=ds,
            cell=str(z.cell),
            side=int(z.side),
            entry_ns=ens,
            entry_et=et_str,
            break_ns=int(z.ns),
            m_break=int(m_brk_arr[idx]),
            m_in=int(m_in_arr[idx]),
            range_extreme=level,
            matched=bool(res['matched']),
            matched_sec_end=float(res['matched_sec_end']),
            extreme_bid=float(res['extreme_bid']),
            extreme_ask=float(res['extreme_ask']),
            label=str(res['label']),
            unfinished_t5=bool(res['unfinished_t5']),
            evening_missing=ev_miss,
        ))
    df = pd.DataFrame(rows, columns=cols)
    assert not (set(df.columns) & FORBIDDEN_BLIND_KEYS), 'refused: outcome column in blind log'
    return df


def compute_counts(df):
    """Side-by-label counts only (blind)."""
    out = {}
    for side_name, side_val in (('long', 1), ('short', -1)):
        sub = df[df['side'] == side_val] if len(df) else df
        out[side_name] = {
            'unfinished': int((sub['label'] == 'UNFINISHED').sum()) if len(sub) else 0,
            'finished': int((sub['label'] == 'FINISHED').sum()) if len(sub) else 0,
            'unmatched': int((sub['label'] == 'UNMATCHED').sum()) if len(sub) else 0,
        }
    return out


def build_board(counts, sessions, status='ok', error=None, today_iso=None):
    """Construct board.json dict with exact schema."""
    if today_iso is None:
        today_iso = datetime.date.today().isoformat()
    due = (counts['long']['unfinished'] >= READ_UNF_LONGS) or (today_iso >= READ_BY)
    return {
        'updated': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        'forward_from': FORWARD_FROM,
        'sessions': int(sessions),
        'counts': counts,
        'read_rule': READ_RULE,
        'read_due': bool(due),
        'status': str(status),
        'error': error,
    }


def write_board(board, path=BOARD_JSON):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ST.atomic_write(path, lambda tmp: json.dump(board, open(tmp, 'w'), indent=1))


def log_stage():
    """Rebuild forward log deterministically for completed sessions >= FORWARD_FROM."""
    os.makedirs(OUTD, exist_ok=True)
    try:
        today_str = datetime.date.today().isoformat()
        B, N = BRF.tables(BRF.HIST_FROM, today_str)
        comp = BRF.completed(B)
        sessions = int((comp >= pd.Timestamp(FORWARD_FROM)).sum())
        Tr = BRF.book_trades(B, N, FORWARD_FROM)
        df = label_trades(Tr)
        ST.atomic_write(LOG_PARQUET, lambda tmp: df.to_parquet(tmp, index=False))
        counts = compute_counts(df)
        board = build_board(counts, sessions, status='ok', error=None, today_iso=today_str)
        write_board(board)
        print(json.dumps(dict(sessions=sessions, trades=int(len(df)), counts=counts, read_due=board['read_due'])))
    except Exception as e:
        empty_counts = compute_counts(pd.DataFrame(columns=['side', 'label']))
        board = build_board(empty_counts, 0, status='error', error=f'{type(e).__name__}: {e}')
        write_board(board)
        sys.exit(f'log failed: {type(e).__name__}: {e}')


def _select_parity_longs(prep):
    """Select 10 break-and-run longs from 2019-2020 labelled by tilt_unfinished_break.py."""
    t2 = prep['t2']
    yr = SFC.years_of(t2['dm'])
    m1920 = (yr == 2019) | (yr == 2020)
    idx_unf = np.flatnonzero(m1920 & t2['unf'])[:5]
    idx_fin = np.flatnonzero(m1920 & (~t2['unf']))[:5]
    sel = np.sort(np.concatenate([idx_unf, idx_fin]))
    if len(sel) < PARITY_N:
        sel = np.flatnonzero(m1920)[:PARITY_N]
    assert len(sel) == PARITY_N, f'expected {PARITY_N} 2019-2020 longs, got {len(sel)}'

    brk = TUB.build_break_meta(prep['Bf'], prep['E'])
    brk_lookup = {
        (int(ens), int(sd)): (int(mb), float(lv))
        for ens, sd, mb, lv in zip(brk['entry_ns'], brk['side'], brk['m_break'], brk['H'])
        if int(sd) == 1
    }
    rows = []
    for k in sel:
        ens = int(t2['entry_ns'][k])
        ds = SFC.ord_date(int(t2['dm'][k]))
        cell = str(t2['cell'][k])
        ref_label = 'UNFINISHED' if bool(t2['unf'][k]) else 'FINISHED'
        m_break, level = brk_lookup[(ens, 1)]
        rows.append(dict(date=ds, cell=cell, entry_ns=ens, m_break=m_break, level=level, ref_label=ref_label))
    return rows


def run_parity():
    """Verify live-day tick-store label equals row 436's label on 10 2019-2020 longs."""
    prep = TUB.prepare_outcome_free(verbose=False, enforce_unmatched_limit=False)
    sample = _select_parity_longs(prep)
    tick_cache = {}
    results = []
    all_eq = True
    print(f'PARITY (10 break-and-run longs, 2019-2020):')
    for r in sample:
        ds = r['date']
        if ds not in tick_cache:
            tick_cache[ds] = load_session_ticks(ds)
        res = label_trade_from_ticks(tick_cache[ds], ds, r['cell'], r['m_break'], r['level'], True, r['entry_ns'])
        eq = (res['label'] == r['ref_label'])
        all_eq &= eq
        status = 'equal' if eq else 'not equal'
        print(f"  {ds} {r['cell']} entry_ns={r['entry_ns']} ref={r['ref_label']} live={res['label']} -> {status}")
        results.append(dict(date=ds, cell=r['cell'], ref=r['ref_label'], live=res['label'], equal=eq))
    assert all_eq, 'parity failure: live-day label differed from row 436'
    return results


def dry_stage():
    """Wiring check on completed sessions 2026-12-01..2026-12-09 + parity on 10 2019-2020 longs."""
    os.makedirs(OUTD, exist_ok=True)
    B, N = BRF.tables(BRF.HIST_FROM, DRY_END)
    comp = BRF.completed(B)
    dry_comp = comp[(comp >= pd.Timestamp(DRY_START)) & (comp <= pd.Timestamp(DRY_END))]
    Tr = BRF.book_trades(B, N, DRY_START, DRY_END)
    df = label_trades(Tr)
    counts = compute_counts(df)
    print(f'DRY ({DRY_START}..{DRY_END}): completed_sessions={len(dry_comp)}, trades={len(df)}')
    print(f'DRY counts: {json.dumps(counts)}')
    for r in df.itertuples(index=False):
        side_s = 'LONG ' if r.side == 1 else 'SHORT'
        print(f'  {r.trade_date} {r.cell:5s} {side_s} entry={r.entry_et} extreme={r.range_extreme:.2f} '
              f'label={r.label} t5={r.unfinished_t5}')

    parity_res = run_parity()
    out = dict(
        window=f'{DRY_START}..{DRY_END}',
        completed_sessions=int(len(dry_comp)),
        trades=int(len(df)),
        counts=counts,
        labels=df[['trade_date', 'cell', 'side', 'entry_et', 'range_extreme', 'label', 'unfinished_t5']].to_dict('records'),
        parity=parity_res,
    )
    ST.atomic_write(DRY_JSON, lambda tmp: json.dump(out, open(tmp, 'w'), indent=1))
    print(f'wrote {DRY_JSON}')


def show_stage():
    """Print saved blind counts only."""
    assert os.path.exists(LOG_PARQUET), f'no log yet: {LOG_PARQUET}'
    df = pd.read_parquet(LOG_PARQUET)
    assert not (set(df.columns) & FORBIDDEN_BLIND_KEYS), 'refused: outcome column in blind log'
    counts = compute_counts(df)
    board = json.load(open(BOARD_JSON)) if os.path.exists(BOARD_JSON) else {}
    print(json.dumps(dict(
        sessions=board.get('sessions', int(df['trade_date'].nunique()) if len(df) else 0),
        trades=int(len(df)),
        counts=counts,
        read_due=board.get('read_due', False),
        status=board.get('status', 'unknown'),
    )))


def read_stage():
    """Pre-registered forward read (Addendum 3): logs FORWARD look first, then evaluates longs."""
    assert os.path.exists(LOG_PARQUET), f'no log yet: {LOG_PARQUET}'
    if os.path.exists(READ_JSON):
        sys.exit(f'refused: read already done ({READ_JSON})')
    df = pd.read_parquet(LOG_PARQUET)
    counts = compute_counts(df)
    today_str = datetime.date.today().isoformat()
    read_due = (counts['long']['unfinished'] >= READ_UNF_LONGS) or (today_str >= READ_BY)
    if not read_due:
        sys.exit(f"refused: {counts['long']['unfinished']} unfinished longs and date {today_str} < {READ_BY}")

    lk = dict(
        family=FAMILY,
        dataWindow=f'FORWARD {FORWARD_FROM}..{today_str} NQ break-and-run unfinished high/low',
        kind='FORWARD',
        tests=1,
        label='Row 436 Addendum 3 forward read: unfinished vs finished longs mean net ($4 RT), one-sided day-block bootstrap',
        script=SCRIPT,
        prereg=PREREG,
        notes=dict(counts=counts),
    )
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(lk)],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    look_id = json.loads(r.stdout.strip().splitlines()[-1])['id']

    B, N = BRF.tables(BRF.HIST_FROM, today_str)
    Tr = BRF.book_trades(B, N, FORWARD_FROM)
    gross_map = {(pd.Timestamp(z.trade_date).date().isoformat(), str(z.cell), int(z.side)): float(z.gross)
                 for z in Tr.itertuples(index=False)}
    df = df.copy()
    df['gross'] = [gross_map[(r.trade_date, r.cell, int(r.side))] for r in df.itertuples(index=False)]
    df['dm'] = [NM.day_ord(d) for d in df['trade_date']]
    days_fwd = np.array(sorted({NM.day_ord(str(d)[:10]) for d in BRF.completed(B) if pd.Timestamp(d) >= pd.Timestamp(FORWARD_FROM)}), np.int32)

    longs = df[(df['side'] == 1) & df['matched']].reset_index(drop=True)
    fwd_res = TUB.eval_diff(longs['dm'].to_numpy(np.int32), longs['m_in'].to_numpy(np.int32),
                            longs['gross'].to_numpy(float), (longs['label'] == 'UNFINISHED').to_numpy(bool), days_fwd)
    passed = bool(fwd_res['p_diff'] < 0.10 and fwd_res['arm_flagged']['mean_net_base'] is not None
                  and fwd_res['arm_flagged']['mean_net_base'] > 0)

    shorts = df[(df['side'] == -1) & df['matched']].reset_index(drop=True)
    shorts_res = TUB.eval_diff(shorts['dm'].to_numpy(np.int32), shorts['m_in'].to_numpy(np.int32),
                               shorts['gross'].to_numpy(float), (shorts['label'] == 'UNFINISHED').to_numpy(bool), days_fwd) if len(shorts) else None

    # Pooled history (2016-10-03..2020-12-31) + forward (reported only)
    prep = TUB.prepare_outcome_free(verbose=False, enforce_unmatched_limit=False)
    Zb = TUB.GBR.trades(prep['Bf'], prep['E'], TUB.GBR.F, True)
    ns_b = prep['Bf']['ns'].to_numpy()
    zb_ens = ns_b[np.searchsorted(ns_b, Zb.ns.to_numpy()) + 1].astype(np.int64)
    hist_gmap = {(int(ens), int(sd)): float(gr) for ens, sd, gr in zip(zb_ens, Zb.side.to_numpy(int), Zb.gross.to_numpy(float))}
    t2 = prep['t2']
    hist_g = np.array([hist_gmap[(int(ens), 1)] for ens in t2['entry_ns']], dtype=float)
    pooled_days = np.concatenate([t2['days'], days_fwd])
    pooled_res = TUB.eval_diff(
        np.concatenate([t2['dm'], longs['dm'].to_numpy(np.int32)]),
        np.concatenate([t2['m_in'], longs['m_in'].to_numpy(np.int32)]),
        np.concatenate([hist_g, longs['gross'].to_numpy(float)]),
        np.concatenate([t2['unf'], (longs['label'] == 'UNFINISHED').to_numpy(bool)]),
        pooled_days,
    )
    out = dict(look_id=look_id, read_on=today_str, passed=passed, forward_longs=fwd_res,
               pooled_history_plus_forward=pooled_res, mirror_shorts=shorts_res)
    ST.atomic_write(READ_JSON, lambda tmp: json.dump(out, open(tmp, 'w'), indent=1))
    print(json.dumps(dict(look_id=look_id, passed=passed, p_diff=fwd_res['p_diff'], diff=fwd_res['diff'])))


def selftest():
    """Synthetic checks only: label logic, strict causality (< entry_ns), board schema, CLI refusal."""
    checks = []

    def chk(name, cond):
        checks.append((name, bool(cond)))

    ds = '2026-12-03'
    # Synthetic session: 500V bar 0 closes at 36000s (10h into session) with high=100.0 traded on BOTH bid and ask (UNFINISHED)
    # 500V bar 1 closes at 57000s (IB span) with high=105.0 traded on ask ONLY (FINISHED)
    # Ticks at/after entry_ns (bar 2+) have wild prices and bid/ask at 100.0 and 105.0
    open_us = ST.session_open_utc_us(ds)
    entry_sec_on = 56100.0  # 09:35 ET (m_break=934 -> brk_sec=56100)
    entry_ns_on = open_us * 1000 + int(entry_sec_on * 1e9)

    ticks_base = pd.DataFrame({
        'ts_us': [
            open_us + 35000_000_000, open_us + 35500_000_000, open_us + 36000_000_000,  # bar 0 (ON, hi=100.0, hb=100, ha=100)
            open_us + 55850_000_000, open_us + 55900_000_000,                            # bar 1 (filler closing > ON_END_SEC)
            open_us + 56500_000_000, open_us + 57000_000_000,                            # bar 2 (strictly IB, hi=105.0, hb=0, ha=500)
        ],
        'sec': [35000.0, 35500.0, 36000.0, 55850.0, 55900.0, 56500.0, 57000.0],
        'price': [99.0, 100.0, 100.0, 101.0, 101.0, 104.0, 105.0],
        'size': [300.0, 100.0, 100.0, 250.0, 250.0, 200.0, 300.0],
        'side': [-1.0, -1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
    })
    r_unf = label_trade_from_ticks(ticks_base, ds, 'ON_BO', 934, 100.0, True, entry_ns_on)
    chk('synthetic_unfinished_high', r_unf['matched'] and r_unf['label'] == 'UNFINISHED' and r_unf['unfinished_t5'])

    # Causality proof: mutate every tick at or after entry_ns_on (and add extra ticks at entry_ns_on)
    ticks_mut = ticks_base.copy()
    mask_after = ticks_mut['ts_us'].to_numpy(np.int64) * 1000 >= entry_ns_on
    ticks_mut.loc[mask_after, 'price'] = 100.0
    ticks_mut.loc[mask_after, 'side'] = -1.0
    extra = pd.DataFrame({
        'ts_us': [open_us + int(entry_sec_on * 1e6), open_us + int((entry_sec_on + 60) * 1e6)],
        'sec': [entry_sec_on, entry_sec_on + 60.0],
        'price': [100.0, 100.0],
        'size': [500.0, 500.0],
        'side': [1.0, -1.0],
    })
    ticks_mut = pd.concat([ticks_mut, extra], ignore_index=True)
    r_mut = label_trade_from_ticks(ticks_mut, ds, 'ON_BO', 934, 100.0, True, entry_ns_on)
    chk('causality_ticks_at_or_after_entry_ignored', r_mut == r_unf)

    # Finished IB high + unmatched wrong span
    entry_ns_ib = open_us * 1000 + int(60000.0 * 1e9)
    r_fin = label_trade_from_ticks(ticks_base, ds, 'IB_BO', 999, 105.0, True, entry_ns_ib)
    chk('synthetic_finished_ib_high', r_fin['matched'] and r_fin['label'] == 'FINISHED' and not r_fin['unfinished_t5'])
    r_unm = label_trade_from_ticks(ticks_base, ds, 'ON_BO', 999, 105.0, True, entry_ns_ib)
    chk('synthetic_wrong_span_unmatched', (not r_unm['matched']) and r_unm['label'] == 'UNMATCHED')

    # Board schema + error state + read_due rule
    b_ok = build_board({'long': {'unfinished': 39, 'finished': 10, 'unmatched': 1},
                        'short': {'unfinished': 5, 'finished': 8, 'unmatched': 0}}, 12, 'ok', None, '2027-12-09')
    b_due_n = build_board({'long': {'unfinished': 40, 'finished': 10, 'unmatched': 1},
                           'short': {'unfinished': 5, 'finished': 8, 'unmatched': 0}}, 12, 'ok', None, '2027-01-01')
    b_due_t = build_board({'long': {'unfinished': 1, 'finished': 0, 'unmatched': 0},
                           'short': {'unfinished': 0, 'finished': 0, 'unmatched': 0}}, 1, 'ok', None, '2027-12-10')
    b_err = build_board({'long': {'unfinished': 0, 'finished': 0, 'unmatched': 0},
                         'short': {'unfinished': 0, 'finished': 0, 'unmatched': 0}}, 0, 'error', 'boom', '2026-12-12')
    chk('board_read_due_thresholds', (not b_ok['read_due']) and b_due_n['read_due'] and b_due_t['read_due'])
    chk('board_error_status', b_err['status'] == 'error' and b_err['error'] == 'boom')

    # CLI refusal
    bad_refused = True
    for bad in ([], ['bogus'], ['dry', 'extra']):
        try:
            parse_cli(bad)
            bad_refused = False
        except SystemExit:
            pass
    chk('cli_argument_refusal', bad_refused)

    for nm, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {nm}")
    n_pass = sum(int(ok) for _, ok in checks)
    print(f'SELFTEST: {n_pass}/{len(checks)} passed')
    sys.exit(0 if n_pass == len(checks) else 1)


def main():
    stage = parse_cli(sys.argv[1:])
    {'selftest': selftest, 'dry': dry_stage, 'log': log_stage, 'show': show_stage, 'read': read_stage}[stage]()


if __name__ == '__main__':
    main()
