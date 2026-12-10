"""J286: ONE 2021-2025 confirmation of unfinished overnight-high break (row 437, addendum 2).
FROZEN prereg: docs/UNFINISHED_BREAK_TIMEFRAMES_PREREG_20261210.md (Addendum 2, family unfinished_break_timeframes_20261210).
Confirm window: NQ 2021-01-01..2025-05-16 ONLY (nothing after 2025-05-16 is ever read; nothing before 2021-01-01 enters the test).

Reuses (hr-022):
  unfinished_break_timeframes (label_trade_on_ticks, exclude_reasons_summary,
                               pairwise_agreement, build_agreement_table, SCALES, THRESH_ALT),
  tilt_unfinished_break (build_break_meta, guard_window, match_range_extreme_bars,
                         compute_power_mde, summarize_dry_test, eval_diff,
                         HALF_TICK, ON_END_SEC, IB_END_SEC, UNF_UNMATCHED_MAX, SEED),
  footprint_unfinished (extract_bar_extremes, VB),
  squeeze_flip_cvd (g_events, check_subset, look_plan, resolve_look, close_look, ord_date, years_of),
  globex_break_run (trades, F), opening_half_hour_vault (STITCHED, frame_from),
  next_move_seq (day_ord, ST, REPO, BARS500, ROLL_NQ).

Stages (argv[1]):
  selftest   synthetic checks only, no market data
  dry        real inputs, OUTCOME-FREE: replay check, counts, labels, power, writes dry_counts.json
  run        logs ONE CONFIRM look (1 test) BEFORE reading outcomes, runs CONF_ON_5M, writes result.json
"""
import json
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import binom

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import footprint_unfinished as FU  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import next_move_seq as NM  # noqa: E402
import opening_half_hour_vault as OHV  # noqa: E402
import range_traverse as RT  # noqa: E402
import squeeze_flip_cvd as SFC  # noqa: E402
import tilt_unfinished_break as TUB  # noqa: E402
import unfinished_break_timeframes as UBT  # noqa: E402

ST = NM.ST
REPO = NM.REPO

FAMILY = UBT.FAMILY
PREREG = UBT.PREREG
SCRIPT = 'scripts/edge_plan/unfinished_break_confirm.py'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'unfinished_break_confirm')
BAR_EXTREMES_CACHE = os.path.join(OUTD, 'bar_extremes.parquet')
DRY_JSON = os.path.join(OUTD, 'dry_counts.json')
RESULT_JSON = os.path.join(OUTD, 'result.json')

# AMBIG: 1m frame starts 2020-11-01 solely as a 20-day ADR warmup for early Jan 2021 (matching how
# SFC.frame_g() starts 2016-09-09 for 2016-10-03); events/trades/days are strictly filtered to 2021-01-01..2025-05-16.
WARMUP_FIRST = '2020-11-01'
CONFIRM_FIRST = '2021-01-01'
CONFIRM_LAST = '2025-05-16'
CONFIRM_ALPHA = 0.05
CONFIRM_WINDOW_STR = '2021-01-01..2025-05-16 NQ CONFIRM (row 437 addendum 2)'
LOOK_LABEL = (
    'row 437 addendum 2: CONF_ON_5M (ON-range break-and-run longs through unfinished vs finished high '
    'on 5m clock bars from 18:00 ET, 2021-01-01..2025-05-16); one-sided day-block bootstrap, alpha 0.05'
)
USAGE = (
    'usage: unfinished_break_confirm.py <selftest | dry | run>\n'
    '  selftest   synthetic checks only\n'
    '  dry        real inputs, outcome-free\n'
    '  run        logs 1 CONFIRM look first, then reads outcomes (refuses second run)'
)


def parse_cli(argv):
    """Strict CLI parser: refuses unknown stages or unexpected arguments."""
    if len(argv) != 1 or argv[0] not in ('selftest', 'dry', 'run'):
        sys.exit(USAGE)
    return argv[0]


# ------------------------------------------------------------------ 1. Window-parameterised wrappers
def guard_date_win(d, first_date=CONFIRM_FIRST, last_date=CONFIRM_LAST, what='date'):
    """Window-parameterised wrapper around NM.guard_date (which hardcodes <= 2020-12-31)."""
    ds = str(d)[:10]
    if ds < first_date or ds > last_date:
        sys.exit(f'{what} {ds} outside {first_date}..{last_date}: refused')
    return ds


def filter_events_window(E, first_date=CONFIRM_FIRST, last_date=CONFIRM_LAST):
    """Exclude events before first_date and refuse any event after last_date."""
    if len(E):
        td = pd.to_datetime(E['trade_date'])
        if td.max() > pd.Timestamp(last_date):
            sys.exit(f'events max trade_date {td.max().strftime("%Y-%m-%d")} > {last_date}: refused')
        E = E[(td >= pd.Timestamp(first_date)) & (td <= pd.Timestamp(last_date))].reset_index(drop=True)
    return E


def frame_g_win(warmup_first=WARMUP_FIRST, first_date=CONFIRM_FIRST, last_date=CONFIRM_LAST):
    """Window-parameterised wrapper around SFC.frame_g / SFC.g_events (which hardcode <= 2020-12-31)."""
    a, b = pd.Timestamp(warmup_first), pd.Timestamp(last_date)
    d = pd.read_parquet(
        os.path.join(OHV.STITCHED, 'stitched_1m_NQ.parquet'),
        columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date'],
        filters=[('trade_date', '>=', a), ('trade_date', '<=', b)],
    )
    td = pd.to_datetime(d.trade_date)
    assert len(d) and td.min() >= a and td.max() <= b, f'1m frame range {td.min()}..{td.max()} outside {a}..{b}'
    cal = pd.read_parquet(
        os.path.join(OHV.STITCHED, 'roll_NQ.parquet'),
        columns=['trade_date', 'thin_front'],
        filters=[('trade_date', '<=', b)],
    )
    assert pd.to_datetime(cal.trade_date).max() <= b
    Bf = OHV.frame_from(d, cal[cal.thin_front.astype(bool)].trade_date)
    assert pd.to_datetime(Bf.trade_date).max() <= b
    E, _ = RT.events(Bf, P={})
    E = E[E.cell.isin(('ON_BO', 'IB_BO'))].reset_index(drop=True)
    E = filter_events_window(E, first_date, last_date)
    return Bf, E


def saved_break_win(cols, first_date=CONFIRM_FIRST, last_date=CONFIRM_LAST):
    """Window-parameterised wrapper around SFC.saved_break (which hardcodes <= 2020-12-31)."""
    a, b = pd.Timestamp(first_date), pd.Timestamp(last_date)
    s = pq.read_table(
        os.path.join(REPO, 'scratch', 'edge_plan', 'older_years_checks', 'calib_trades_NQ.parquet'),
        columns=cols,
        filters=[('trade_date', '>=', a), ('trade_date', '<=', b)],
    ).to_pandas()
    if len(s):
        td = pd.to_datetime(s.trade_date)
        assert td.min() >= a and td.max() <= b, f'saved_break range {td.min()}..{td.max()} outside {a}..{b}'
    return s


def bars_500v_win(first_date=CONFIRM_FIRST, last_date=CONFIRM_LAST):
    """Window-parameterised wrapper around NM.bars_500v (which hardcodes <= 2020-12-31)."""
    t = pq.read_table(
        NM.BARS500,
        filters=[('date', '>=', first_date), ('date', '<=', last_date)],
    ).to_pandas()
    assert len(t), f'empty 500V bars in {first_date}..{last_date}'
    t = t.sort_values(['date', 'sec'], kind='stable')
    assert t.date.min() >= first_date and t.date.max() <= last_date, f'500V range {t.date.min()}..{t.date.max()}'
    ft = pd.read_parquet(
        NM.ROLL_NQ,
        columns=['trade_date', 'contract'],
        filters=[('trade_date', '<=', pd.Timestamp(last_date))],
    )
    cm = dict(zip(ft.trade_date.dt.strftime('%Y-%m-%d'), ft.contract))
    cid = pd.factorize(t.date.map(lambda x: cm.get(x, 'UNK_' + x)))[0]
    dd = t.date.map(NM.day_ord).to_numpy(np.int32)
    TUB.guard_window(dd, first_date, last_date, '500V bars')
    return dict(
        dm=dd,
        m_start=((t.sec - t.dur).to_numpy() / 60.0).astype(np.float32),
        m_end=(t.sec.to_numpy() / 60.0).astype(np.float32),
        sec_end=t.sec.to_numpy(),
        o=t.o.to_numpy(), h=t.h.to_numpy(), l=t.l.to_numpy(), c=t.c.to_numpy(),
        dur=t.dur.to_numpy(), buy=t.buy.to_numpy(),
        code_id=cid.astype(np.int16), tf=np.zeros(len(t), np.int32), v=np.full(len(t), float(NM.VB)),
    )


def build_or_load_extremes_win(B5, first_date=CONFIRM_FIRST, last_date=CONFIRM_LAST):
    """Window-parameterised 500V bar_extremes cache in OUTD (never writes into footprint_unfinished's folder)."""
    n = len(B5['dm'])
    if os.path.exists(BAR_EXTREMES_CACHE):
        be = pq.read_table(BAR_EXTREMES_CACHE).to_pandas()
        if len(be) == n:
            be_dm = np.array([NM.day_ord(d) for d in be['date']], dtype=np.int32)
            TUB.guard_window(be_dm, first_date, last_date, 'bar_extremes.parquet')
            if np.array_equal(be_dm, B5['dm']) and np.allclose(be['sec_end'].to_numpy(float), B5['sec_end'].astype(float), atol=1e-6):
                return be

    orig_ticks = ST.TICKS
    ST.TICKS = os.path.join(NM.SM, 'ticks')
    SFC.need_sorted(B5['dm'], '500V bars (trade date)', strict=False)
    st = SFC.day_starts(B5['dm'])
    parts = []
    try:
        for a, b in zip(st[:-1], st[1:]):
            d_ord = int(B5['dm'][a])
            ds = guard_date_win(SFC.ord_date(d_ord), first_date, last_date, 'tick session (500V)')
            sess = ST.load_session(ds, 'NQ')
            nb_b5 = int(b - a)
            if sess is None or len(sess) == 0:
                sys.exit(f'missing tick file for {ds} while {nb_b5} 500V bars exist')
            ts = sess['sec'].to_numpy(np.float64)
            px = sess['price'].to_numpy(np.float64)
            sz = sess['size'].to_numpy(np.float64)
            sd = np.nan_to_num(sess['side'].to_numpy(np.float64), nan=0.0)
            se, _hi, _lo, hb, ha, lb, la, ns = FU.extract_bar_extremes(ts, px, sz, sd, FU.VB)
            if len(se) != nb_b5 or np.max(np.abs(se - B5['sec_end'][a:b])) > 1e-6:
                sys.exit(f'500V bar mismatch on {ds}: ticks gave {len(se)} bars vs {nb_b5} in bars500.parquet')
            parts.append(pd.DataFrame({
                'date': ds,
                'bar_idx': np.arange(nb_b5, dtype=np.int32),
                'sec_end': se,
                'hi_bid': hb, 'hi_ask': ha, 'lo_bid': lb, 'lo_ask': la, 'noside_vol': ns,
            }))
            del sess, ts, px, sz, sd
    finally:
        ST.TICKS = orig_ticks
    df = pd.concat(parts, ignore_index=True)
    os.makedirs(OUTD, exist_ok=True)
    df.to_parquet(BAR_EXTREMES_CACHE, index=False)
    return df


def label_all_trades_one_day_at_a_time_win(brk, first_date=CONFIRM_FIRST, last_date=CONFIRM_LAST):
    """Window-parameterised wrapper around UBT.label_all_trades_one_day_at_a_time (which calls NM.guard_date)."""
    TUB.guard_window(brk['dm'], first_date, last_date, 'break trades (tick labeler)')
    n = len(brk['dm'])
    out = {}
    for sname, _, _ in UBT.SCALES:
        out[sname] = dict(
            matched=np.zeros(n, dtype=bool),
            unfinished=np.zeros(n, dtype=bool),
            unfinished_t5=np.zeros(n, dtype=bool),
            reasons=np.full(n, '', dtype=object),
        )

    day_indices = {}
    for idx, d in enumerate(brk['dm']):
        day_indices.setdefault(int(d), []).append(idx)

    orig_ticks = ST.TICKS
    ST.TICKS = os.path.join(NM.SM, 'ticks')
    try:
        for d_ord in sorted(day_indices):
            ds = guard_date_win(SFC.ord_date(d_ord), first_date, last_date, 'tick session')
            idxs = day_indices[d_ord]
            sess = ST.load_session(ds, 'NQ')
            if sess is None or len(sess) == 0:
                for sname, _, _ in UBT.SCALES:
                    for i in idxs:
                        out[sname]['reasons'][i] = 'missing_tick_session'
                continue
            ts = sess['sec'].to_numpy(np.float64)
            px = sess['price'].to_numpy(np.float64)
            sz = sess['size'].to_numpy(np.float64)
            sd = np.nan_to_num(sess['side'].to_numpy(np.float64), nan=0.0)
            for i in idxs:
                level = float(brk['H'][i] if brk['side'][i] == 1 else brk['L'][i])
                for sname, bar_sec, _ in UBT.SCALES:
                    r = UBT.label_trade_on_ticks(ts, px, sz, sd, brk['cell'][i], brk['m_break'][i], level, bar_sec)
                    out[sname]['matched'][i] = r['matched']
                    out[sname]['unfinished'][i] = r['unfinished']
                    out[sname]['unfinished_t5'][i] = r['unfinished_t5']
                    out[sname]['reasons'][i] = r['reason']
            del sess, ts, px, sz, sd
    finally:
        ST.TICKS = orig_ticks
    return out


def log_look(tests, label, window):
    """Log CONFIRM look to the look ledger before reading any outcomes."""
    payload = {
        'family': FAMILY, 'dataWindow': window, 'kind': 'CONFIRM', 'tests': tests,
        'label': label, 'script': SCRIPT, 'prereg': PREREG,
        'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip(),
    }
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)],
                       cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ------------------------------------------------------------------ 2. Outcome-free preparation
def select_arm(brk, mask, matched, unf, unf_t5=None, reasons=None):
    """Slice break-trade metadata for a subset mask and matched flag."""
    keep = mask & matched
    arm = dict(
        n_subset=int(mask.sum()),
        n_matched=int(keep.sum()),
        excluded=int((mask & ~matched).sum()),
        dm=brk['dm'][keep],
        m_in=brk['m_in'][keep],
        unf=unf[keep],
        cell=brk['cell'][keep],
        entry_ns=brk['entry_ns'][keep],
        side=brk['side'][keep],
        risk_pts=brk['risk_pts'][keep],
        setup=brk['setup'][keep],
    )
    if unf_t5 is not None:
        arm['unf_t5'] = unf_t5[keep]
    if reasons is not None:
        arm['excluded_reasons'] = UBT.exclude_reasons_summary(matched[mask], reasons[mask])
    return arm


def summarize_arm(test_id, arm, days):
    """Outcome-free summary + power line (2x stop spread) for one arm."""
    s = TUB.summarize_dry_test(
        test_id, arm['dm'], arm['m_in'], arm['unf'],
        2.0 * arm['risk_pts'], arm['setup'],
        'unfinished', 'finished', arm['excluded'], days,
    )
    s['n_subset_total'] = arm['n_subset']
    s['unmatched_rate'] = float(arm['excluded'] / arm['n_subset']) if arm['n_subset'] else 0.0
    if 'excluded_reasons' in arm:
        s['excluded_reasons'] = arm['excluded_reasons']
    if 'unf_t5' in arm:
        t5_n = int(arm['unf_t5'].sum())
        s['threshold_5'] = dict(
            n_flag=t5_n, n_matched=arm['n_matched'],
            share=(float(t5_n / arm['n_matched']) if arm['n_matched'] else 0.0),
        )
    return s


def prepare_outcome_free(verbose=True, enforce_unmatched_limit=True):
    """Build outcome-free 2021-01-01..2025-05-16 break trades, 5m/60m/500V labels, counts, and power."""
    os.makedirs(OUTD, exist_ok=True)
    Bf, E = frame_g_win()
    sb = SFC.check_subset(
        E, saved_break_win(['cell', 'ns', 'trade_date', 'H', 'L', 'W', 'adr', 'd', 'm']),
        ['cell', 'ns', 'trade_date'], ['H', 'L', 'W', 'adr', 'd', 'm'],
    )
    assert sb['equal'] == sb['saved'], f'replay check failed: {sb}'

    brk = TUB.build_break_meta(Bf, E)
    TUB.guard_window(brk['dm'], CONFIRM_FIRST, CONFIRM_LAST, 'break trades')

    bf_dm = np.array([NM.day_ord(str(d)[:10]) for d in Bf.trade_date.unique()], dtype=np.int32)
    c_lo, c_hi = NM.day_ord(CONFIRM_FIRST), NM.day_ord(CONFIRM_LAST)
    days = np.sort(bf_dm[(bf_dm >= c_lo) & (bf_dm <= c_hi)])
    TUB.guard_window(days, CONFIRM_FIRST, CONFIRM_LAST, 'trading days')

    # Time-bar labels (one day of ticks in memory at a time)
    t_all = label_all_trades_one_day_at_a_time_win(brk)

    # 500V labels (one day at a time into OUTD/bar_extremes.parquet)
    B5 = bars_500v_win()
    be = build_or_load_extremes_win(B5)
    hb, ha = be['hi_bid'].to_numpy(float), be['hi_ask'].to_numpy(float)
    lb, la = be['lo_bid'].to_numpy(float), be['lo_ask'].to_numpy(float)

    m_long = brk['side'] == 1
    m_short = brk['side'] == -1
    m_on = brk['cell'] == 'ON_BO'
    m_ib = brk['cell'] == 'IB_BO'

    mat_500v_all = np.zeros(len(brk['dm']), dtype=bool)
    unf_500v_all = np.zeros(len(brk['dm']), dtype=bool)
    unf_500v_t5_all = np.zeros(len(brk['dm']), dtype=bool)
    if m_long.any():
        ml, ul, ul5, _ = TUB.match_range_extreme_bars(
            brk['dm'][m_long], brk['cell'][m_long], brk['m_break'][m_long], brk['H'][m_long],
            B5, hb, ha, lb, la, is_long=True,
        )
        mat_500v_all[m_long] = ml
        unf_500v_all[m_long] = ul
        unf_500v_t5_all[m_long] = ul5
    if m_short.any():
        ms, us, us5, _ = TUB.match_range_extreme_bars(
            brk['dm'][m_short], brk['cell'][m_short], brk['m_break'][m_short], brk['L'][m_short],
            B5, hb, ha, lb, la, is_long=False,
        )
        mat_500v_all[m_short] = ms
        unf_500v_all[m_short] = us
        unf_500v_t5_all[m_short] = us5

    # Counted test: CONF_ON_5M (ON-range break-and-run longs, 5m label)
    m_on_long = m_on & m_long
    conf_arm = select_arm(
        brk, m_on_long,
        t_all['5m']['matched'], t_all['5m']['unfinished'],
        t_all['5m']['unfinished_t5'], t_all['5m']['reasons'],
    )
    conf_sum = summarize_arm('CONF_ON_5M', conf_arm, days)
    conf_refused = conf_sum['unmatched_rate'] >= TUB.UNF_UNMATCHED_MAX
    conf_sum['prereg_refused'] = bool(conf_refused)
    if enforce_unmatched_limit and conf_refused:
        sys.exit(f"CONF_ON_5M unmatched rate {conf_sum['unmatched_rate']:.4f} >= {TUB.UNF_UNMATCHED_MAX:.2f}: refused")

    # Reported-only sets: 500V & 60m on ON longs; IB longs; all longs; mirror shorts
    reported_specs = [
        ('ON_LONGS_500V', m_on_long, mat_500v_all, unf_500v_all, unf_500v_t5_all, None),
        ('ON_LONGS_60M', m_on_long, t_all['60m']['matched'], t_all['60m']['unfinished'], t_all['60m']['unfinished_t5'], t_all['60m']['reasons']),
        ('IB_LONGS_5M', m_ib & m_long, t_all['5m']['matched'], t_all['5m']['unfinished'], t_all['5m']['unfinished_t5'], t_all['5m']['reasons']),
        ('IB_LONGS_60M', m_ib & m_long, t_all['60m']['matched'], t_all['60m']['unfinished'], t_all['60m']['unfinished_t5'], t_all['60m']['reasons']),
        ('IB_LONGS_500V', m_ib & m_long, mat_500v_all, unf_500v_all, unf_500v_t5_all, None),
        ('ALL_LONGS_5M', m_long, t_all['5m']['matched'], t_all['5m']['unfinished'], t_all['5m']['unfinished_t5'], t_all['5m']['reasons']),
        ('ALL_LONGS_60M', m_long, t_all['60m']['matched'], t_all['60m']['unfinished'], t_all['60m']['unfinished_t5'], t_all['60m']['reasons']),
        ('ALL_LONGS_500V', m_long, mat_500v_all, unf_500v_all, unf_500v_t5_all, None),
        ('SHORTS_5M', m_short, t_all['5m']['matched'], t_all['5m']['unfinished'], t_all['5m']['unfinished_t5'], t_all['5m']['reasons']),
        ('SHORTS_60M', m_short, t_all['60m']['matched'], t_all['60m']['unfinished'], t_all['60m']['unfinished_t5'], t_all['60m']['reasons']),
        ('SHORTS_500V', m_short, mat_500v_all, unf_500v_all, unf_500v_t5_all, None),
    ]
    reported_arms = {}
    reported_sums = {}
    for rid, rmask, rmat, runf, rt5, rrsn in reported_specs:
        arm = select_arm(brk, rmask, rmat, runf, rt5, rrsn)
        reported_arms[rid] = arm
        reported_sums[rid] = summarize_arm(rid, arm, days)

    on_agreement = UBT.build_agreement_table(
        mat_500v_all[m_on_long], unf_500v_all[m_on_long],
        {s: dict(matched=t_all[s]['matched'][m_on_long], unfinished=t_all[s]['unfinished'][m_on_long]) for s in ('5m', '60m')},
    )

    if verbose:
        print(f'REPLAY CHECK (2021-01-01..2025-05-16, event/reading cols only): break={sb}')
        s = conf_sum
        print(f"\n[CONF_ON_5M | COUNTED] total={s['n_subset_total']}, matched={s['n_total']}, "
              f"days={s['n_days']}, excluded={s['excluded']} ({s['unmatched_rate']:.4%}) "
              f"reasons={s.get('excluded_reasons', {})}")
        if s['prereg_refused']:
            print(f"  PREREG REFUSAL: unmatched rate {s['unmatched_rate']:.4f} >= {TUB.UNF_UNMATCHED_MAX:.2f}")
        print(f"  unfinished_share={s['share']:.4f} ({s['n_flag']}/{s['n_total']}); "
              f"threshold_5_share={s['threshold_5']['share']:.4f} ({s['threshold_5']['n_flag']}/{s['n_total']})")
        print('  by_year:', {y: f"{v['flagged']}/{v['n']} ({v['share']:.3f})" for y, v in s['by_year'].items()})
        print(f"  POWER: n_unf={s['n_flag']}, n_fin={s['n_rest']}, days={s['n_days']}, share={s['share']:.4f}, "
              f"MDE(80% power, 1-sided 0.05; 2x stop spread)=${s['mde_usd']:.2f}/trade [{s['power_status']}]")
        print('\n[REPORTED-ONLY COUNTS]')
        for rid, rs in reported_sums.items():
            print(f"  {rid}: total={rs['n_subset_total']}, matched={rs['n_total']}, excl={rs['excluded']} ({rs['unmatched_rate']:.2%}), "
                  f"unf={rs['n_flag']}/{rs['n_total']} ({rs['share']:.4f}), t5={rs['threshold_5']['n_flag']}/{rs['n_total']} ({rs['threshold_5']['share']:.4f}), "
                  f"MDE=${rs['mde_usd']:.2f} [{rs['power_status']}]")
        print('\n[ON_LONGS AGREEMENT 500V / 5m / 60m]')
        for pk, pv in on_agreement['pairs'].items():
            print(f"  {pk}: agree={pv['agree']}/{pv['n_both']} ({pv['agree_rate']:.4f})")
        a3 = on_agreement['all_three']
        print(f"  all_three: agree={a3['all_agree']}/{a3['n_matched_all3']} ({a3['all_agree_rate']:.4f})")

    return dict(
        Bf=Bf, E=E, sb=sb, days=days,
        conf_arm=conf_arm, conf_sum=conf_sum,
        reported_arms=reported_arms, reported_sums=reported_sums,
        on_agreement=on_agreement,
    )


def dry():
    t0 = time.time()
    prep = prepare_outcome_free(verbose=True, enforce_unmatched_limit=False)
    out = dict(
        window=f'{CONFIRM_FIRST}..{CONFIRM_LAST}',
        replay_check=dict(brk=prep['sb']),
        CONF_ON_5M=prep['conf_sum'],
        reported_only=prep['reported_sums'],
        on_agreement=prep['on_agreement'],
        elapsed_s=round(time.time() - t0, 1),
    )
    with open(DRY_JSON, 'w') as f:
        json.dump(out, f, indent=1)
    print(f'\nwrote {DRY_JSON} ({out["elapsed_s"]}s)')


# ------------------------------------------------------------------ 3. Stage run (logs look FIRST, then reads outcomes)
def compute_verdict(res):
    """Addendum 2 verdict: CONFIRMED iff p < 0.05, both halves > 0, and unfinished arm mean net > 0."""
    p = float(res['p_diff'])
    h1 = res['diff_halves']['first']
    h2 = res['diff_halves']['second']
    fav = res['arm_flagged']['mean_net_base']
    failed = []
    if not (p < CONFIRM_ALPHA):
        failed.append(f'p={p:.4f} >= {CONFIRM_ALPHA}')
    if h1 is None or h1 <= 0:
        failed.append(f'first_half={h1}')
    if h2 is None or h2 <= 0:
        failed.append(f'second_half={h2}')
    if fav is None or fav <= 0:
        failed.append(f'unfinished_arm_net={fav}')
    verdict = 'CONFIRMED' if not failed else 'NOT CONFIRMED'
    return dict(
        verdict=verdict,
        CONFIRMED=(verdict == 'CONFIRMED'),
        failed_parts=failed,
        p=p,
        diff=float(res['diff']),
        halves=[h1, h2],
        unfinished_arm_net=fav,
    )


def run_stage():
    os.makedirs(OUTD, exist_ok=True)
    SFC.look_plan(OUTD, None)  # refuses second run once result.json exists
    prep = prepare_outcome_free(verbose=False, enforce_unmatched_limit=True)
    look_id, how = SFC.resolve_look(
        OUTD, None,
        logger=lambda _n, _lbl, win: log_look(1, LOOK_LABEL, win),
        window=CONFIRM_WINDOW_STR,
    )

    Bf, E, days = prep['Bf'], prep['E'], prep['days']
    Zb = GBR.trades(Bf, E, GBR.F, True)
    ns_b = Bf['ns'].to_numpy()
    zb_a = np.searchsorted(ns_b, Zb.ns.to_numpy()) + 1
    zb_ens = ns_b[zb_a].astype(np.int64)
    brk_gross_map = {(int(ens), int(sd)): float(gr)
                     for ens, sd, gr in zip(zb_ens, Zb.side.to_numpy(int), Zb.gross.to_numpy(float))}

    ca = prep['conf_arm']
    conf_gross = np.array([brk_gross_map[(int(ens), 1)] for ens in ca['entry_ns']], dtype=float)
    conf_res = TUB.eval_diff(ca['dm'], ca['m_in'], conf_gross, ca['unf'], days)
    conf_t5 = TUB.eval_diff(ca['dm'], ca['m_in'], conf_gross, ca['unf_t5'], days)
    verdict = compute_verdict(conf_res)

    yr_arr = SFC.years_of(ca['dm'])
    by_year = {}
    for y in sorted(set(yr_arr.tolist())):
        my = yr_arr == y
        y_days = days[SFC.years_of(days) == y]
        by_year[int(y)] = dict(
            share=prep['conf_sum']['by_year'].get(int(y), {}),
            eval=TUB.eval_diff(ca['dm'][my], ca['m_in'][my], conf_gross[my], ca['unf'][my], y_days) if len(y_days) else None,
        )

    reported_res = {}
    for rid, rarm in prep['reported_arms'].items():
        rgross = np.array([brk_gross_map[(int(ens), int(sd))] for ens, sd in zip(rarm['entry_ns'], rarm['side'])], dtype=float)
        reported_res[rid] = TUB.eval_diff(rarm['dm'], rarm['m_in'], rgross, rarm['unf'], days)

    out = dict(
        look_id=look_id,
        look_how=how,
        window=CONFIRM_WINDOW_STR,
        verdict=verdict,
        CONF_ON_5M=dict(counted=conf_res, threshold_5=conf_t5, by_year=by_year),
        reported_only=reported_res,
        on_agreement=prep['on_agreement'],
    )
    with open(RESULT_JSON, 'w') as f:
        json.dump(out, f, indent=1)
    SFC.close_look(OUTD)
    print(json.dumps(verdict, indent=1))


# ------------------------------------------------------------------ 4. Selftest (synthetic only; must be able to FAIL)
def selftest():
    checks = []

    def chk(name, cond):
        checks.append((name, bool(cond)))

    # 1. Window guard: 2025-05-17 tick or trade refused; 2020-12-31 trade refused by guard & excluded by filter
    refused_post = False
    try:
        guard_date_win('2025-05-17', CONFIRM_FIRST, CONFIRM_LAST, 'tick')
    except SystemExit:
        refused_post = True
    chk('window_guard_refuses_2025_05_17_tick', refused_post)

    refused_trade_post = False
    try:
        TUB.guard_window(np.array([NM.day_ord('2025-05-17')], np.int32), CONFIRM_FIRST, CONFIRM_LAST, 'trade')
    except SystemExit:
        refused_trade_post = True
    chk('window_guard_refuses_2025_05_17_trade', refused_trade_post)

    refused_pre = False
    try:
        TUB.guard_window(np.array([NM.day_ord('2020-12-31')], np.int32), CONFIRM_FIRST, CONFIRM_LAST, 'trade')
    except SystemExit:
        refused_pre = True
    chk('window_guard_refuses_2020_12_31_trade', refused_pre)

    E_syn = pd.DataFrame(dict(
        trade_date=[pd.Timestamp('2020-12-31'), pd.Timestamp('2021-01-04'), pd.Timestamp('2025-05-16')],
        cell=['ON_BO', 'ON_BO', 'IB_BO'],
    ))
    E_filt = filter_events_window(E_syn, CONFIRM_FIRST, CONFIRM_LAST)
    chk('filter_excludes_2020_12_31', len(E_filt) == 2 and str(E_filt['trade_date'].min())[:10] == '2021-01-04')

    # 2. ON-only selection
    d21 = NM.day_ord('2021-01-04')
    brk_syn = dict(
        dm=np.array([d21, d21, d21], np.int32),
        m_in=np.array([600, 650, 700], np.int32),
        cell=np.array(['ON_BO', 'IB_BO', 'ON_BO'], dtype=object),
        entry_ns=np.array([1, 2, 3], np.int64),
        side=np.array([1, 1, -1], np.int8),
        risk_pts=np.array([5.0, 5.0, 5.0]),
        setup=np.array(['BRK_ON_BO', 'BRK_IB_BO', 'BRK_ON_BO'], dtype=object),
    )
    m_on_long = (brk_syn['cell'] == 'ON_BO') & (brk_syn['side'] == 1)
    arm_on = select_arm(brk_syn, m_on_long, np.array([True, True, True]), np.array([True, False, False]))
    chk('on_only_selection', arm_on['n_matched'] == 1 and int(arm_on['entry_ns'][0]) == 1 and arm_on['cell'][0] == 'ON_BO')

    # 3. Label reuse equals row 437's function on hand-made ticks
    ts_h = np.array([100.0, 120.0, 55700.0, 55710.0, 55800.0, 56000.0])
    px_h = np.array([100.0, 100.0, 101.0, 101.0, 101.0, 102.0])
    sz_h = np.array([4.0, 6.0, 3.0, 3.0, 10.0, 5.0])
    sd_h = np.array([1.0, -1.0, 1.0, 1.0, -1.0, 1.0])
    r_on_5m = UBT.label_trade_on_ticks(ts_h, px_h, sz_h, sd_h, 'ON_BO', 930, 101.0, 300.0)
    r_on_5m_hit = UBT.label_trade_on_ticks(ts_h, px_h, sz_h, sd_h, 'ON_BO', 930, 100.0, 300.0)
    chk('label_reuse_matches_row437', (not r_on_5m['unfinished']) and r_on_5m['matched'] and r_on_5m_hit['unfinished'] and r_on_5m_hit['bid_vol'] == 6.0)

    # 4. Planted difference detected, verdict logic, and null within binomial bound (cv-120)
    rng = np.random.default_rng(TUB.SEED)
    days_s = np.arange(d21, d21 + 200, dtype=np.int32)
    dm_p = np.repeat(days_s, 2)
    m_p = np.tile([600, 959], 200).astype(np.int32)
    fl_p = np.tile([True, False], 200)
    gross_planted = rng.normal(4.0, 10.0, 400) + np.where(fl_p, 15.0, 0.0)
    res_p = TUB.eval_diff(dm_p, m_p, gross_planted, fl_p, days_s)
    v_pass = compute_verdict(res_p)
    chk('planted_diff_detected_confirmed', res_p['p_diff'] < CONFIRM_ALPHA and res_p['diff'] > 10.0 and v_pass['CONFIRMED'])

    res_fail_half = dict(res_p, diff_halves=dict(first=10.0, second=-1.0))
    v_fail = compute_verdict(res_fail_half)
    chk('verdict_names_failed_part', (not v_fail['CONFIRMED']) and any('second_half' in x for x in v_fail['failed_parts']))

    n_null, alpha_null = 25, CONFIRM_ALPHA
    fp = 0
    for k in range(n_null):
        rng_k = np.random.default_rng(TUB.SEED + 200 + k)
        g_null = rng_k.normal(0.0, 10.0, 400)
        r_null = TUB.eval_diff(dm_p, m_p, g_null, fl_p, days_s)
        if r_null['p_diff'] < alpha_null:
            fp += 1
    hi_bound = int(binom.ppf(0.999, n_null, alpha_null))
    chk(f'null_fp_binomial_bound ({fp}/{n_null} <= {hi_bound})', fp <= hi_bound)

    # 5. Second-run refusal (once result.json exists)
    second_refused = False
    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, 'result.json'), 'w') as f:
            json.dump({'ok': True}, f)
        try:
            SFC.look_plan(td, None)
        except SystemExit:
            second_refused = True
    chk('second_run_refusal', second_refused)

    # 6. Argument refusal
    bad_args_refused = True
    for bad in ([], ['bogus'], ['dry', '--extra'], ['run', '--rerun-look', 'x'], ['run', '--bad']):
        try:
            parse_cli(bad)
            bad_args_refused = False
        except SystemExit:
            pass
    chk('argument_refusal', bad_args_refused)

    for nm, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {nm}")
    n_pass = sum(int(ok) for _, ok in checks)
    print(f'SELFTEST: {n_pass}/{len(checks)} passed')
    sys.exit(0 if n_pass == len(checks) else 1)


def main():
    stage = parse_cli(sys.argv[1:])
    if stage == 'selftest':
        selftest()
    elif stage == 'dry':
        dry()
    elif stage == 'run':
        run_stage()


if __name__ == '__main__':
    main()
