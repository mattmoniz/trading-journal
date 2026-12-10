"""Row 437: break-and-run longs through an unfinished high on 5-minute and 1-hour bars.
FROZEN prereg: docs/UNFINISHED_BREAK_TIMEFRAMES_PREREG_20261210.md (family unfinished_break_timeframes_20261210).
Explore only: NQ 2016-10-03..2020-12-31 (never read anything outside this window).

Reuses (hr-022):
  tilt_unfinished_break (build_break_meta, guard_window, load_500v_and_extremes,
                         match_range_extreme_bars, compute_power_mde, summarize_dry_test,
                         eval_diff, T2_FIRST, LAST_OK, HALF_TICK, ON_END_SEC, IB_END_SEC,
                         UNF_UNMATCHED_MAX, HOLM_ALPHA, SEED),
  squeeze_flip_cvd (frame_g, g_events, check_subset, saved_break, look_plan, resolve_look,
                    close_look, parse_run_args),
  globex_break_run (trades, F), next_move_seq (day_ord, guard_date, ST, SM, REPO),
  level_absorb (V).

Stages (argv[1]):
  selftest                  synthetic checks only, no market data
  dry                       real inputs, OUTCOME-FREE: prints counts, power, 500V/5m/60m agreement
  run [--rerun-look <lbl>]  logs ONE EXPLORE look (2 tests) BEFORE reading outcomes, writes result.json
"""
import json
import os
import subprocess
import sys
import time

import numpy as np
from scipy.stats import binom

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import globex_break_run as GBR  # noqa: E402
import level_absorb as LA  # noqa: E402
import next_move_seq as NM  # noqa: E402
import squeeze_flip_cvd as SFC  # noqa: E402
import tilt_unfinished_break as TUB  # noqa: E402

V = LA.V
ST = NM.ST
REPO = NM.REPO

FAMILY = 'unfinished_break_timeframes_20261210'
PREREG = 'docs/UNFINISHED_BREAK_TIMEFRAMES_PREREG_20261210.md'
SCRIPT = 'scripts/edge_plan/unfinished_break_timeframes.py'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'unfinished_break_timeframes')
DRY_JSON = os.path.join(OUTD, 'dry_counts.json')
RESULT_JSON = os.path.join(OUTD, 'result.json')
ROW436_RESULT_JSON = os.path.join(REPO, 'scratch', 'edge_plan', 'tilt_unfinished_break', 'result.json')

SCALES = (('5m', 300.0, 'UNF_5M'), ('60m', 3600.0, 'UNF_60M'))
THRESH_ALT = 5.0
USAGE = (
    'usage: unfinished_break_timeframes.py <selftest | dry | run [--rerun-look <label>]>\n'
    '  selftest                  synthetic checks only\n'
    '  dry                       real inputs, outcome-free\n'
    '  run [--rerun-look <lbl>]  logs ledger look first, then reads outcomes'
)
LOOK_LABEL = (
    'row 437: UNF_5M + UNF_60M (break-and-run longs through unfinished vs finished high '
    'on 5m and 60m clock bars from 18:00 ET, 2016-10-03..2020-12-31); '
    'one-sided day-block bootstrap, Holm 0.10 over 2 (3-way Holm with row 436 500V)'
)


def parse_cli(argv):
    """Strict CLI parser: refuses unknown stages or unexpected arguments."""
    if not argv:
        sys.exit(USAGE)
    stage = argv[0]
    if stage in ('selftest', 'dry'):
        if len(argv) != 1:
            sys.exit(USAGE)
        return stage, None
    if stage == 'run':
        return stage, SFC.parse_run_args(argv[1:])
    sys.exit(USAGE)


def log_look(tests, label, window):
    """Log EXPLORE look to the look ledger before reading any outcomes."""
    payload = {
        'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests,
        'label': label, 'script': SCRIPT, 'prereg': PREREG,
        'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip(),
    }
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)],
                       cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ------------------------------------------------------------------ 1. Causal time-bar label
def span_bounds(cell):
    """Return [span_lo, span_hi) in seconds since 18:00 ET for ON_BO or IB_BO."""
    c = str(cell)
    if c == 'ON_BO':
        return 0.0, TUB.ON_END_SEC
    if c == 'IB_BO':
        return TUB.ON_END_SEC, TUB.IB_END_SEC
    raise ValueError(f'unexpected cell for range match: {c}')


def label_trade_on_ticks(ts, px, sz, sd, cell, m_break, level, bar_sec):
    """Label one break trade on clock-aligned `bar_sec` bars from 18:00 ET.
    Finds the bar containing the LAST tick at `level` (within HALF_TICK) inside the range's span,
    then sums bid/ask volume at `level` inside that bar strictly before min(bar_end, break_bar_start).
    """
    span_lo, span_hi = span_bounds(cell)
    at_px = np.abs(px - float(level)) <= TUB.HALF_TICK
    in_span = at_px & (ts >= span_lo) & (ts < span_hi)
    if not in_span.any():
        return dict(matched=False, reason='no_tick_at_level_in_span', unfinished=False,
                    unfinished_t5=False, bar_idx=-1, bid_vol=0.0, ask_vol=0.0)

    last_t = float(np.max(ts[in_span]))
    bar_idx = int(np.floor(last_t / bar_sec))
    bar_start = bar_idx * bar_sec
    bar_end = (bar_idx + 1) * bar_sec
    brk_start_sec = float(m_break) * 60.0
    cut_sec = min(bar_end, brk_start_sec)

    in_bar = at_px & (ts >= bar_start) & (ts < cut_sec) & (sz > 0.0)
    if not in_bar.any():
        return dict(matched=False, reason='no_volume_before_cut', unfinished=False,
                    unfinished_t5=False, bar_idx=bar_idx, bid_vol=0.0, ask_vol=0.0)

    sz_b = sz[in_bar]
    sd_b = sd[in_bar]
    bid_vol = float(np.sum(sz_b[sd_b < 0.0]))
    ask_vol = float(np.sum(sz_b[sd_b > 0.0]))
    return dict(
        matched=True,
        reason='ok',
        unfinished=(bid_vol > 0.0) and (ask_vol > 0.0),
        unfinished_t5=(bid_vol >= THRESH_ALT) and (ask_vol >= THRESH_ALT),
        bar_idx=bar_idx,
        bid_vol=bid_vol,
        ask_vol=ask_vol,
    )


def label_all_trades_one_day_at_a_time(brk):
    """Stream tick sessions one day at a time (hr-028) and label all break trades on 5m and 60m."""
    n = len(brk['dm'])
    out = {}
    for sname, _, _ in SCALES:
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
            ds = SFC.ord_date(d_ord)
            NM.guard_date(ds)
            idxs = day_indices[d_ord]
            sess = ST.load_session(ds, 'NQ')
            if sess is None or len(sess) == 0:
                for sname, _, _ in SCALES:
                    for i in idxs:
                        out[sname]['reasons'][i] = 'missing_tick_session'
                continue
            ts = sess['sec'].to_numpy(np.float64)
            px = sess['price'].to_numpy(np.float64)
            sz = sess['size'].to_numpy(np.float64)
            sd = np.nan_to_num(sess['side'].to_numpy(np.float64), nan=0.0)
            for i in idxs:
                level = float(brk['H'][i] if brk['side'][i] == 1 else brk['L'][i])
                for sname, bar_sec, _ in SCALES:
                    r = label_trade_on_ticks(ts, px, sz, sd, brk['cell'][i], brk['m_break'][i], level, bar_sec)
                    out[sname]['matched'][i] = r['matched']
                    out[sname]['unfinished'][i] = r['unfinished']
                    out[sname]['unfinished_t5'][i] = r['unfinished_t5']
                    out[sname]['reasons'][i] = r['reason']
            del sess, ts, px, sz, sd
    finally:
        ST.TICKS = orig_ticks
    return out


# ------------------------------------------------------------------ 2. Agreement & outcome-free preparation
def pairwise_agreement(mat_a, unf_a, mat_b, unf_b):
    """Contingency counts and agreement rate over trades matched in both scales."""
    both = mat_a & mat_b
    n_both = int(both.sum())
    if n_both == 0:
        return dict(n_both=0, agree=0, agree_rate=None, both_unf=0, a_only_unf=0, b_only_unf=0, both_fin=0)
    ua, ub = unf_a[both], unf_b[both]
    both_unf = int((ua & ub).sum())
    a_only = int((ua & ~ub).sum())
    b_only = int((~ua & ub).sum())
    both_fin = int((~ua & ~ub).sum())
    agree = both_unf + both_fin
    return dict(
        n_both=n_both, agree=agree, agree_rate=float(agree / n_both),
        both_unf=both_unf, a_only_unf=a_only, b_only_unf=b_only, both_fin=both_fin,
    )


def build_agreement_table(mat_500v, unf_500v, labels_time):
    """Agreement table across 500V, 5m, and 60m on the same BRK_UNF long trades."""
    mat_5m, unf_5m = labels_time['5m']['matched'], labels_time['5m']['unfinished']
    mat_60m, unf_60m = labels_time['60m']['matched'], labels_time['60m']['unfinished']
    all3 = mat_500v & mat_5m & mat_60m
    n3 = int(all3.sum())
    all_unf = int((unf_500v[all3] & unf_5m[all3] & unf_60m[all3]).sum())
    all_fin = int(((~unf_500v[all3]) & (~unf_5m[all3]) & (~unf_60m[all3])).sum())
    return dict(
        n_total_longs=int(len(mat_500v)),
        matched_counts={'500V': int(mat_500v.sum()), '5m': int(mat_5m.sum()), '60m': int(mat_60m.sum())},
        pairs={
            '500V_vs_5m': pairwise_agreement(mat_500v, unf_500v, mat_5m, unf_5m),
            '500V_vs_60m': pairwise_agreement(mat_500v, unf_500v, mat_60m, unf_60m),
            '5m_vs_60m': pairwise_agreement(mat_5m, unf_5m, mat_60m, unf_60m),
        },
        all_three=dict(
            n_matched_all3=n3, all_unfinished=all_unf, all_finished=all_fin,
            all_agree=(all_unf + all_fin),
            all_agree_rate=(float((all_unf + all_fin) / n3) if n3 else None),
        ),
    )


def exclude_reasons_summary(matched, reasons):
    """Count excluded trades by reason."""
    out = {}
    for r in reasons[~matched]:
        key = str(r) or 'unknown'
        out[key] = out.get(key, 0) + 1
    return out


def prepare_outcome_free(verbose=True, enforce_unmatched_limit=True):
    """Build outcome-free BRK_UNF trades, time-bar labels, 500V agreement, and power."""
    os.makedirs(OUTD, exist_ok=True)
    Bf = SFC.frame_g()
    E, _, _ = SFC.g_events(Bf)
    sb = SFC.check_subset(E, SFC.saved_break(['cell', 'ns', 'trade_date', 'H', 'L', 'W', 'adr', 'd', 'm']),
                          ['cell', 'ns', 'trade_date'], ['H', 'L', 'W', 'adr', 'd', 'm'])
    assert sb['equal'] == sb['saved'], f'replay check failed: {sb}'

    brk = TUB.build_break_meta(Bf, E)
    TUB.guard_window(brk['dm'], TUB.T2_FIRST, TUB.LAST_OK, 'break trades')
    bf_dm = np.array([NM.day_ord(str(d)[:10]) for d in Bf.trade_date.unique()], dtype=np.int32)
    t2_lo, t2_hi = NM.day_ord(TUB.T2_FIRST), NM.day_ord(TUB.LAST_OK)
    days = np.sort(bf_dm[(bf_dm >= t2_lo) & (bf_dm <= t2_hi)])

    # Time-bar labels (one day of ticks in memory at a time)
    t_all = label_all_trades_one_day_at_a_time(brk)

    # 500V labels for the same longs (agreement table)
    B5, be = TUB.load_500v_and_extremes()
    m_long = brk['side'] == 1
    m_short = brk['side'] == -1
    mat_500v, unf_500v, _, _ = TUB.match_range_extreme_bars(
        brk['dm'][m_long], brk['cell'][m_long], brk['m_break'][m_long], brk['H'][m_long],
        B5, be['hi_bid'].to_numpy(float), be['hi_ask'].to_numpy(float),
        be['lo_bid'].to_numpy(float), be['lo_ask'].to_numpy(float), is_long=True,
    )

    n_longs = int(m_long.sum())
    summaries = {}
    long_arms = {}
    short_arms = {}
    long_time_labels = {}

    for sname, _, test_id in SCALES:
        mat_l = t_all[sname]['matched'][m_long]
        unf_l = t_all[sname]['unfinished'][m_long]
        unf_l_t5 = t_all[sname]['unfinished_t5'][m_long]
        rsn_l = t_all[sname]['reasons'][m_long]
        long_time_labels[sname] = dict(matched=mat_l, unfinished=unf_l)

        excl = int((~mat_l).sum())
        unmatched_rate = excl / n_longs if n_longs else 0.0
        refused = unmatched_rate >= TUB.UNF_UNMATCHED_MAX
        if enforce_unmatched_limit and refused:
            sys.exit(f'{test_id} unmatched rate {unmatched_rate:.4f} >= {TUB.UNF_UNMATCHED_MAX:.2f}: refused')

        summ = TUB.summarize_dry_test(
            test_id, brk['dm'][m_long][mat_l], brk['m_in'][m_long][mat_l],
            unf_l[mat_l], 2.0 * brk['risk_pts'][m_long][mat_l], brk['setup'][m_long][mat_l],
            'unfinished', 'finished', excl, days,
        )
        t5_n = int(unf_l_t5[mat_l].sum())
        summ['n_longs_total'] = n_longs
        summ['unmatched_rate'] = float(unmatched_rate)
        summ['excluded_reasons'] = exclude_reasons_summary(mat_l, rsn_l)
        summ['prereg_refused'] = bool(refused)
        summ['threshold_5'] = dict(n_flag=t5_n, n_matched=int(mat_l.sum()),
                                   share=(float(t5_n / mat_l.sum()) if mat_l.any() else 0.0))
        summaries[sname] = summ

        long_arms[sname] = dict(
            dm=brk['dm'][m_long][mat_l], m_in=brk['m_in'][m_long][mat_l],
            unf=unf_l[mat_l], unf_t5=unf_l_t5[mat_l],
            cell=brk['cell'][m_long][mat_l], entry_ns=brk['entry_ns'][m_long][mat_l],
        )
        mat_s = t_all[sname]['matched'][m_short]
        short_arms[sname] = dict(
            dm=brk['dm'][m_short][mat_s], m_in=brk['m_in'][m_short][mat_s],
            unf=t_all[sname]['unfinished'][m_short][mat_s],
            entry_ns=brk['entry_ns'][m_short][mat_s],
        )

    agreement = build_agreement_table(mat_500v, unf_500v, long_time_labels)

    if verbose:
        print(f'REPLAY CHECK (event/reading cols only): break={sb}')
        for sname, _, _ in SCALES:
            s = summaries[sname]
            print(f"\n[{s['test']} | {sname}] longs_total={s['n_longs_total']}, matched={s['n_total']}, "
                  f"days={s['n_days']}, excluded={s['excluded']} ({s['unmatched_rate']:.4%}) "
                  f"reasons={s['excluded_reasons']}")
            if s['prereg_refused']:
                print(f"  PREREG REFUSAL: unmatched rate {s['unmatched_rate']:.4f} >= {TUB.UNF_UNMATCHED_MAX:.2f}")
            print(f"  unfinished_share={s['share']:.4f} ({s['n_flag']}/{s['n_total']}); "
                  f"threshold_5_share={s['threshold_5']['share']:.4f} ({s['threshold_5']['n_flag']}/{s['n_total']})")
            print('  by_year:', {y: f"{v['flagged']}/{v['n']} ({v['share']:.3f})" for y, v in s['by_year'].items()})
            print(f"  POWER: n_unf={s['n_flag']}, n_fin={s['n_rest']}, days={s['n_days']}, share={s['share']:.4f}, "
                  f"MDE(80% power, 1-sided 0.05; 2x stop spread)=${s['mde_usd']:.2f}/trade [{s['power_status']}]")
        print('\n[AGREEMENT 500V / 5m / 60m]')
        print('  matched:', agreement['matched_counts'])
        for pk, pv in agreement['pairs'].items():
            print(f"  {pk}: agree={pv['agree']}/{pv['n_both']} ({pv['agree_rate']:.4f}) "
                  f"[both_unf={pv['both_unf']}, a_only={pv['a_only_unf']}, b_only={pv['b_only_unf']}, both_fin={pv['both_fin']}]")
        a3 = agreement['all_three']
        print(f"  all_three: agree={a3['all_agree']}/{a3['n_matched_all3']} ({a3['all_agree_rate']:.4f}) "
              f"[all_unf={a3['all_unfinished']}, all_fin={a3['all_finished']}]")

    return dict(
        Bf=Bf, E=E, sb=sb, days=days, summaries=summaries,
        long_arms=long_arms, short_arms=short_arms, agreement=agreement,
    )


def dry():
    t0 = time.time()
    prep = prepare_outcome_free(verbose=True, enforce_unmatched_limit=False)
    out = dict(
        replay_check=dict(brk=prep['sb']),
        scales=prep['summaries'],
        agreement=prep['agreement'],
        elapsed_s=round(time.time() - t0, 1),
    )
    with open(DRY_JSON, 'w') as f:
        json.dump(out, f, indent=1)
    print(f'\nwrote {DRY_JSON} ({out["elapsed_s"]}s)')


# ------------------------------------------------------------------ 3. Stage run (logs look FIRST, then reads outcomes)
def verdict_word(pass_2way, holm_3way_p):
    """Prereg verdict: PASS (survives 2-way and 3-way Holm), LEAN (2-way only), else NOT SHOWN."""
    if not pass_2way:
        return 'NOT SHOWN'
    if holm_3way_p < TUB.HOLM_ALPHA:
        return 'PASS'
    return 'LEAN'


def run_stage(rerun):
    os.makedirs(OUTD, exist_ok=True)
    SFC.look_plan(OUTD, rerun)
    prep = prepare_outcome_free(verbose=False, enforce_unmatched_limit=True)
    win_str = f'{TUB.T2_FIRST}..{TUB.LAST_OK} NQ explore (BRK_UNF 5m & 60m)'
    look_id, how = SFC.resolve_look(
        OUTD, rerun,
        logger=lambda _n, _lbl, win: log_look(2, LOOK_LABEL + (f' | RERUN: {rerun}' if rerun else ''), win),
        window=win_str,
    )

    Bf, E, days = prep['Bf'], prep['E'], prep['days']
    Zb = GBR.trades(Bf, E, GBR.F, True)
    ns_b = Bf['ns'].to_numpy()
    zb_a = np.searchsorted(ns_b, Zb.ns.to_numpy()) + 1
    zb_ens = ns_b[zb_a].astype(np.int64)
    brk_gross_map = {(int(ens), int(sd)): float(gr)
                     for ens, sd, gr in zip(zb_ens, Zb.side.to_numpy(int), Zb.gross.to_numpy(float))}

    row436_p = float(json.load(open(ROW436_RESULT_JSON))['BRK_UNF']['counted']['p_diff'])

    counted_res = {}
    scale_reports = {}
    for sname, _, test_id in SCALES:
        la = prep['long_arms'][sname]
        sa = prep['short_arms'][sname]
        gross_l = np.array([brk_gross_map[(int(ens), 1)] for ens in la['entry_ns']], dtype=float)
        gross_s = np.array([brk_gross_map[(int(ens), -1)] for ens in sa['entry_ns']], dtype=float)

        res = TUB.eval_diff(la['dm'], la['m_in'], gross_l, la['unf'], days)
        t5_res = TUB.eval_diff(la['dm'], la['m_in'], gross_l, la['unf_t5'], days)
        by_cell = {
            c: TUB.eval_diff(la['dm'][la['cell'] == c], la['m_in'][la['cell'] == c],
                             gross_l[la['cell'] == c], la['unf'][la['cell'] == c], days)
            for c in ('ON_BO', 'IB_BO')
        }
        shorts_res = TUB.eval_diff(sa['dm'], sa['m_in'], gross_s, sa['unf'], days)
        counted_res[test_id] = res
        scale_reports[test_id] = dict(
            scale=sname,
            counted=res,
            by_cell=by_cell,
            threshold_5=t5_res,
            mirror_shorts=shorts_res,
            unfinished_share_by_year=prep['summaries'][sname]['by_year'],
        )

    ps_2 = [float(counted_res['UNF_5M']['p_diff']), float(counted_res['UNF_60M']['p_diff'])]
    holm_2 = [float(x) for x in V.holm(ps_2)]
    holm_3 = [float(x) for x in V.holm([row436_p, ps_2[0], ps_2[1]])]

    verdicts = {}
    for idx, (_, _, test_id) in enumerate(SCALES):
        res = counted_res[test_id]
        h1, h2 = res['diff_halves']['first'], res['diff_halves']['second']
        fav = res['arm_flagged']['mean_net_base']
        hp2, hp3 = holm_2[idx], holm_3[idx + 1]
        pass_2way = (hp2 < TUB.HOLM_ALPHA) and (h1 is not None and h1 > 0) and (h2 is not None and h2 > 0) and (fav is not None and fav > 0)
        vw = verdict_word(pass_2way, hp3)
        verdicts[test_id] = dict(
            verdict=vw, PASS=(vw == 'PASS'), p=float(res['p_diff']),
            holm_p_2way=hp2, holm_p_3way=hp3, diff=float(res['diff']),
            halves=[h1, h2], favoured_net=fav,
        )

    out = dict(
        look_id=look_id, look_how=how,
        three_scale_holm=dict(row436_500V_p=row436_p, holm_p_500V=holm_3[0],
                              holm_p_5m=holm_3[1], holm_p_60m=holm_3[2]),
        verdicts=verdicts,
        scales=scale_reports,
        agreement=prep['agreement'],
    )
    with open(RESULT_JSON, 'w') as f:
        json.dump(out, f, indent=1)
    SFC.close_look(OUTD)
    print(json.dumps(verdicts, indent=1))


# ------------------------------------------------------------------ 4. Selftest (synthetic only; must be able to FAIL)
def selftest():
    checks = []

    def chk(name, cond):
        checks.append((name, bool(cond)))

    # 1. Time-bar assignment on hand-made ticks (5m and 60m edges at 18:00=0, 09:00=54000, 10:00=57600)
    ts_edge = np.array([0.0, 299.9, 300.0, 53999.9, 54000.0, 57599.9, 57600.0], dtype=np.float64)
    b5 = np.floor(ts_edge / 300.0).astype(np.int64)
    b60 = np.floor(ts_edge / 3600.0).astype(np.int64)
    chk('time_bar_edges_5m', np.array_equal(b5, [0, 0, 1, 179, 180, 191, 192]))
    chk('time_bar_edges_60m', np.array_equal(b60, [0, 0, 0, 14, 15, 15, 16]))

    # 2. Last-tick-at-price bar choice (picks later bar at H, not earlier bar)
    # IB span [55800, 59400); H = 100.0; break at m=1000 (60000s)
    # 5m bar 186 [55800, 56100): ask-only at 100.0 -> would be FINISHED
    # 5m bar 188 [56400, 56700): bid+ask (>=5) at 100.0 -> UNFINISHED
    ts2 = np.array([55810.0, 56410.0, 56420.0])
    px2 = np.array([100.0, 100.0, 100.0])
    sz2 = np.array([10.0, 6.0, 7.0])
    sd2 = np.array([1.0, 1.0, -1.0])
    r2 = label_trade_on_ticks(ts2, px2, sz2, sd2, 'IB_BO', 1000, 100.0, 300.0)
    chk('last_tick_bar_choice', r2['matched'] and r2['bar_idx'] == 188 and r2['unfinished'] and r2['unfinished_t5'])

    # 3. Bid/ask at price only before the cut (tick at/after break bar's start ignored; before cut counted; other price ignored)
    # 60m bar 16 [57600, 61200); IB high 105.0 at 10:15 (58500) ask-only; break bar starts at 10:35 (m=995 -> 59700)
    ts3a = np.array([58500.0, 58560.0, 59700.0, 59760.0])
    px3a = np.array([105.0, 104.5, 105.0, 105.0])
    sz3a = np.array([10.0, 10.0, 10.0, 10.0])
    sd3a = np.array([1.0, -1.0, -1.0, -1.0])
    r3a = label_trade_on_ticks(ts3a, px3a, sz3a, sd3a, 'IB_BO', 995, 105.0, 3600.0)
    chk('cut_ignores_at_and_after_break_bar_start', r3a['matched'] and (not r3a['unfinished']) and r3a['bid_vol'] == 0.0 and r3a['ask_vol'] == 10.0)

    # Same 60m bar, bid tick at 105.0 arrives at 10:34:59 (59699.0 < 59700.0) -> counted -> UNFINISHED
    ts3b = np.append(ts3a, 59699.0)
    px3b = np.append(px3a, 105.0)
    sz3b = np.append(sz3a, 5.0)
    sd3b = np.append(sd3a, -1.0)
    r3b = label_trade_on_ticks(ts3b, px3b, sz3b, sd3b, 'IB_BO', 995, 105.0, 3600.0)
    chk('cut_counts_before_break_bar_start', r3b['matched'] and r3b['unfinished'] and r3b['unfinished_t5'] and r3b['bid_vol'] == 5.0)

    # 4. Span rule: tick at H outside span ignored
    # ON_BO [0, 55800): tick at 105.0 only at 55800.0 (IB) -> unmatched
    r4_on = label_trade_on_ticks(np.array([55800.0]), np.array([105.0]), np.array([5.0]), np.array([1.0]), 'ON_BO', 960, 105.0, 300.0)
    # IB_BO [55800, 59400): tick at 105.0 only at 55799.0 (ON) -> unmatched
    r4_ib = label_trade_on_ticks(np.array([55799.0]), np.array([105.0]), np.array([5.0]), np.array([1.0]), 'IB_BO', 1000, 105.0, 300.0)
    chk('span_rule_ignores_outside', (not r4_on['matched']) and (not r4_ib['matched']))

    # 5. Causality proof: changing every tick at or after break bar's start changes NO label
    base_ts = np.array([100.0, 120.0, 55900.0, 56000.0, 58500.0, 59500.0, 59700.0, 60100.0])
    base_px = np.array([99.0, 99.0, 105.0, 105.0, 105.0, 105.0, 105.25, 106.0])
    base_sz = np.array([3.0, 4.0, 2.0, 3.0, 8.0, 1.0, 50.0, 50.0])
    base_sd = np.array([1.0, -1.0, 1.0, -1.0, 1.0, -1.0, -1.0, -1.0])
    cases = [('ON_BO', 930, 99.0), ('IB_BO', 995, 105.0)]
    causality_ok = True
    for cell_c, mbrk_c, lvl_c in cases:
        brk_s = float(mbrk_c) * 60.0
        for bsec in (300.0, 3600.0):
            r_orig = label_trade_on_ticks(base_ts, base_px, base_sz, base_sd, cell_c, mbrk_c, lvl_c, bsec)
            mut_mask = base_ts >= brk_s
            mut_px = np.where(mut_mask, lvl_c, base_px)
            mut_sz = np.where(mut_mask, 999.0, base_sz)
            mut_sd = np.where(mut_mask, -base_sd, base_sd)
            ts_aug = np.concatenate([base_ts, [brk_s, brk_s + 1.0, brk_s + 120.0]])
            px_aug = np.concatenate([mut_px, [lvl_c, lvl_c, lvl_c]])
            sz_aug = np.concatenate([mut_sz, [100.0, 100.0, 100.0]])
            sd_aug = np.concatenate([mut_sd, [1.0, -1.0, -1.0]])
            r_mut = label_trade_on_ticks(ts_aug, px_aug, sz_aug, sd_aug, cell_c, mbrk_c, lvl_c, bsec)
            if r_orig != r_mut:
                causality_ok = False
    chk('causality_at_or_after_break_start', causality_ok)

    # 6. Planted difference detected & null inside binomial bound at test's alpha (cv-120)
    d18 = NM.day_ord('2018-03-15')
    rng = np.random.default_rng(TUB.SEED)
    days = np.arange(d18, d18 + 200, dtype=np.int32)
    dm_p = np.repeat(days, 2)
    m_p = np.tile([600, 959], 200).astype(np.int32)
    fl_p = np.tile([True, False], 200)
    gross_planted = rng.normal(0.0, 10.0, 400) + np.where(fl_p, 15.0, 0.0)
    res_p = TUB.eval_diff(dm_p, m_p, gross_planted, fl_p, days)
    chk('planted_diff_detected', res_p['p_diff'] < 0.05 and res_p['diff'] > 10.0)

    n_null, alpha_null = 25, TUB.HOLM_ALPHA
    fp = 0
    for k in range(n_null):
        rng_k = np.random.default_rng(TUB.SEED + 100 + k)
        g_null = rng_k.normal(0.0, 10.0, 400)
        r_null = TUB.eval_diff(dm_p, m_p, g_null, fl_p, days)
        if r_null['p_diff'] < alpha_null:
            fp += 1
    hi_bound = int(binom.ppf(0.999, n_null, alpha_null))
    chk(f'null_fp_binomial_bound ({fp}/{n_null} <= {hi_bound})', fp <= hi_bound)

    # 7. Argument refusal
    bad_args_refused = True
    for bad in ([], ['bogus'], ['dry', '--extra'], ['run', '--bad-flag']):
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
    stage, rerun = parse_cli(sys.argv[1:])
    if stage == 'selftest':
        selftest()
    elif stage == 'dry':
        dry()
    elif stage == 'run':
        run_stage(rerun)


if __name__ == '__main__':
    main()
