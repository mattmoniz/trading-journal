"""Row 436: 4h-model size tilt (TILT_4H) + break-and-run longs through an unfinished high (BRK_UNF).
FROZEN prereg: docs/MODEL_TILT_AND_UNFINISHED_BREAK_PREREG_20261210.md (family model_tilt_unfinished_break_20261210).
Explore only: NQ <= 2020-12-31 (Test 1: 2017-01-01..2020-12-31; Test 2: 2016-10-03..2020-12-31).

Reuses (hr-022):
  squeeze_flip_cvd (g_events, g_signal_times, arm_from_replay, diff_stats, day_vec, ctx_days,
                    need_sorted, look_plan, resolve_look, close_look, parse_run_args,
                    check_subset, saved_break, saved_open, frame_g, ns_minute, years_of),
  next_move_seq (load_tf, stride_for, folds, sample_set, cell_outcomes, run_fold,
                 Calibrator, conf_dir, fires_of, bars_500v, day_ord, lgb_learner),
  next_move_seq_nn (train_net, predict_logits, softmax_np, torch),
  globex_break_run (trades, grid, F), opening_half_hour_vault (rule_events, NS),
  level_absorb (net_usd, SLIP_BASE, SLIP_STRESS, TICK, REPS), validate (holm).

Stages (argv[1]):
  selftest                  synthetic checks only, no market data
  dry                       real inputs, OUTCOME-FREE: fits/caches 4h fold directions, prints counts & power
  run [--rerun-look <lbl>]  logs ONE EXPLORE look (2 tests) BEFORE reading outcomes, runs tests, writes result.json
"""
import json
import os
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import binom, norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import globex_break_run as GBR  # noqa: E402
import level_absorb as LA  # noqa: E402
import next_move_seq as NM  # noqa: E402
import opening_half_hour_vault as OHV  # noqa: E402
import squeeze_flip_cvd as SFC  # noqa: E402

V = LA.V
REPO = NM.REPO

FAMILY = 'model_tilt_unfinished_break_20261210'
PREREG = 'docs/MODEL_TILT_AND_UNFINISHED_BREAK_PREREG_20261210.md'
SCRIPT = 'scripts/edge_plan/tilt_unfinished_break.py'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'tilt_unfinished_break')
FOLD_DIR_CACHE = os.path.join(OUTD, 'fold_4h_dirs.npz')
DRY_JSON = os.path.join(OUTD, 'dry_counts.json')
RESULT_JSON = os.path.join(OUTD, 'result.json')
BAR_EXTREMES_PARQUET = os.path.join(REPO, 'scratch', 'edge_plan', 'footprint_unfinished', 'bar_extremes.parquet')
ROW429_RES_B = os.path.join(NM.OUTD, 'result_learner_B.json')

T1_FIRST, T2_FIRST, LAST_OK = '2017-01-01', '2016-10-03', '2020-12-31'
T1_YEARS = (2017, 2018, 2019, 2020)
TICK = LA.TICK
HALF_TICK = 0.5 * TICK
ON_END_SEC = 930 * 60.0    # 09:30 ET in seconds since 18:00 ET
IB_END_SEC = 990 * 60.0    # 10:30 ET in seconds since 18:00 ET
UNF_UNMATCHED_MAX = 0.02
POWER_ALPHA = 0.05
POWER_TARGET = 0.80
MAX_MDE_USD = 15.0
HOLM_ALPHA = 0.10
EVAL_LIMIT_USD = 2000.0
SEED = NM.SEED
USAGE = (
    'usage: tilt_unfinished_break.py <selftest | dry | run [--rerun-look <label>]>\n'
    '  selftest                  synthetic checks only\n'
    '  dry                       real inputs, outcome-free\n'
    '  run [--rerun-look <lbl>]  logs ledger look first, then reads outcomes'
)
LOOK_LABEL = (
    'row 436: TILT_4H (4h learner B agrees vs disagrees, break+open pooled 2017-2020) + '
    'BRK_UNF (break-and-run longs through unfinished vs finished high 2016-10-03..2020-12-31); '
    'one-sided day-block bootstrap, Holm 0.10 over 2'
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


def guard_window(dm, first_date=T2_FIRST, last_date=LAST_OK, what='dates'):
    """Hard date guard: nothing before first_date and nothing after 2020-12-31."""
    if len(dm):
        lo, hi = int(np.min(dm)), int(np.max(dm))
        if lo < NM.day_ord(first_date) or hi > NM.day_ord(last_date):
            sys.exit(f'{what}: [{SFC.ord_date(lo)}..{SFC.ord_date(hi)}] outside {first_date}..{last_date}: refused')


def log_look(tests, label, window):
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


# ------------------------------------------------------------------ 1. 4h fold models (row 429 learner B, folds 2017..2020)
def fit_fold_learner_b(B4h, R4h, pos, rank, st, fl, year, N=None):
    """Fit row 429 learner B on 4h fold `year` via NM.run_fold.
    Fitting reads labels from before test year `year` only (row 429's own fit/calib data,
    already read under looks 1175/1176; allowed and not an outcome of this question)."""
    if N is None:
        import next_move_seq_nn as N  # noqa: PLC0415
    fc = fl[year]
    cap = {}

    def learner(B_, fit, es, yv, ca, te):
        N.torch.use_deterministic_algorithms(True)
        model, info = N.train_net(B_, fit, es, yv(fit), yv(es))
        Pca = N.softmax_np(N.predict_logits(model, B_, ca))
        Pte = N.softmax_np(N.predict_logits(model, B_, te))
        cal = NM.Calibrator(Pca, yv(ca))
        cc, _ = NM.conf_dir(cal(Pca))
        cap.update(tau=float(np.quantile(cc, 1 - NM.TOP)), info=info)
        return Pca, Pte, info

    fr = NM.run_fold(B4h, R4h, pos, year, rank, st, fc, learner=learner)
    assert 'skipped' not in fr and fr['tau'] == cap['tau'], f'fold {year} skipped or tau mismatch'
    fires = int(NM.fires_of(fr)[0].sum())
    dm = fr['T']['dm'].astype(np.int32)
    m_end = fr['T']['m_end'].astype(np.int32)
    SFC.need_sorted(dm.astype(np.int64) * 10000 + m_end.astype(np.int64), f'4h fold {year} bars')
    return dict(year=int(year), dm=dm, m_end=m_end, d=fr['d'].astype(np.int8), conf=fr['conf'].astype(np.float32),
                tau=float(fr['tau']), fires=fires, best_iter=int(fr['best_iter']))


def load_or_fit_4h_folds():
    """Load cached learner-B 4h fold directions or fit folds 2017..2020 deterministically and verify fold 2020."""
    if os.path.exists(FOLD_DIR_CACHE):
        z = np.load(FOLD_DIR_CACHE)
        folds = {}
        for y in T1_YEARS:
            folds[y] = dict(year=y, dm=z[f'dm_{y}'], m_end=z[f'm_end_{y}'], d=z[f'd_{y}'],
                            conf=z[f'conf_{y}'], tau=float(z[f'tau_{y}']), fires=int(z[f'fires_{y}']),
                            best_iter=int(z[f'best_iter_{y}']))
        verify_fold2020(folds[2020])
        return folds

    import next_move_seq_nn as N  # noqa: PLC0415
    B4h = NM.load_tf('4h')
    assert B4h is not None, 'missing tf_4h.npz'
    SFC.guard_ord(B4h['dm'])
    st = NM.stride_for(B4h)
    fl = NM.folds()
    sel, rank = NM.sample_set(B4h, st, min(f['calib'][0] for f in fl.values()))
    R4h = NM.cell_outcomes('4h', B4h, None, sel)
    pos = np.full(len(B4h['c']), -1, np.int64)
    pos[sel] = np.arange(len(sel))

    folds = {}
    arrs = {}
    for y in T1_YEARS:
        f = fit_fold_learner_b(B4h, R4h, pos, rank, st, fl, y, N=N)
        folds[y] = f
        arrs[f'dm_{y}'] = f['dm']
        arrs[f'm_end_{y}'] = f['m_end']
        arrs[f'd_{y}'] = f['d']
        arrs[f'conf_{y}'] = f['conf']
        arrs[f'tau_{y}'] = np.array(f['tau'], np.float64)
        arrs[f'fires_{y}'] = np.array(f['fires'], np.int64)
        arrs[f'best_iter_{y}'] = np.array(f['best_iter'], np.int64)
    verify_fold2020(folds[2020])
    os.makedirs(OUTD, exist_ok=True)
    np.savez(FOLD_DIR_CACHE, **arrs)
    return folds


def verify_fold2020(fold2020):
    """Refuse if fold 2020's tau or test fires differ from row 429's result_learner_B.json."""
    ref = next(c for c in json.load(open(ROW429_RES_B))['cells'] if c['cell'] == '4h')
    rf = next(f for f in ref['folds'] if f['year'] == '2020')
    if fold2020['tau'] != rf['tau'] or fold2020['fires'] != rf['fires']:
        sys.exit(
            f"fold 2020 verification failed: got tau={fold2020['tau']} fires={fold2020['fires']}, "
            f"expected tau={rf['tau']} fires={rf['fires']}"
        )


def align_4h_to_trades(tr_dm, tr_m_in, folds):
    """For each trade (dm, m_in), find the LAST 4h bar in that trade's test year Y whose close <= m_in.
    Clock alignment: both 4h B['m_end'] and trade entry m_in are integer minutes since 18:00 ET on trade_date dm.
    Returns (valid_mask, model_dir) where valid_mask is False if no closed 4h bar exists in year Y at/before entry."""
    n = len(tr_dm)
    valid = np.zeros(n, dtype=bool)
    mdir = np.zeros(n, dtype=np.int8)
    tr_yr = SFC.years_of(tr_dm)
    for y, f in folds.items():
        m_y = tr_yr == y
        if not m_y.any():
            continue
        bkey = f['dm'].astype(np.int64) * 10000 + f['m_end'].astype(np.int64)
        SFC.need_sorted(bkey, f'4h fold {y} bar keys')
        tkey = tr_dm[m_y].astype(np.int64) * 10000 + tr_m_in[m_y].astype(np.int64)
        j = np.searchsorted(bkey, tkey, 'right') - 1
        ok = j >= 0
        idx_m = np.flatnonzero(m_y)[ok]
        valid[idx_m] = True
        mdir[idx_m] = f['d'][j[ok]]
    return valid, mdir


# ------------------------------------------------------------------ 2. Outcome-free replay trade builders
def build_break_meta(Bf, E):
    """Outcome-free break-and-run trade metadata matching globex_break_run.trades(Bf, E, GBR.F, True)
    row-for-row without reading any price bar after entry."""
    ns_b = Bf['ns'].to_numpy()
    o_b = Bf['open'].to_numpy(float)
    e_ns = E.ns.to_numpy()
    e_end = E.end_ns.to_numpy()
    a = np.searchsorted(ns_b, e_ns) + 1
    b = np.searchsorted(ns_b, e_end) + 1
    dd = E.d.to_numpy()
    HH = E.H.to_numpy(float)
    LL = E.L.to_numpy(float)
    td_s = E.trade_date.dt.strftime('%Y-%m-%d').to_numpy()
    cells = E.cell.to_numpy()
    m_brk = E.m.to_numpy(np.int32)

    kept_idx, entry_ns, dm_l, m_in_l, side_l, risk_l = [], [], [], [], [], []
    for n in range(len(E)):
        i0, i1, d = int(a[n]), int(b[n]), int(dd[n])
        if i0 >= i1:
            continue
        e = float(o_b[i0])
        D = d * ((HH[n] if d == 1 else LL[n]) - e)
        if D <= 0:
            continue
        side = -d
        stp = GBR.grid(e - side * GBR.F * D, side != 1)
        kept_idx.append(n)
        entry_ns.append(int(ns_b[i0]))
        dm_l.append(NM.day_ord(td_s[n]))
        side_l.append(side)
        risk_l.append(abs(e - stp))

    ens = np.asarray(entry_ns, np.int64)
    kix = np.asarray(kept_idx, np.int64)
    m_in = SFC.ns_minute(E.trade_date.iloc[kix], ens).astype(np.int32)
    m_brk_18 = SFC.ns_minute(E.trade_date.iloc[kix], e_ns[kix]).astype(np.int32)
    return dict(
        setup=np.array(['BRK_' + str(cells[i]) for i in kix], dtype=object),
        cell=cells[kix],
        dm=np.asarray(dm_l, np.int32),
        m_in=m_in,
        m_break=m_brk_18,
        entry_ns=ens,
        break_ns=e_ns[kix].astype(np.int64),
        side=np.asarray(side_l, np.int8),
        risk_pts=np.asarray(risk_l, np.float64),
        H=HH[kix],
        L=LL[kix],
    )


def build_open_meta(Bf, O, spec):
    """Outcome-free strong-open trade metadata matching opening_half_hour_vault.rule_events(Bf, spec)
    without reading any price bar after entry."""
    ns_b = Bf['ns'].to_numpy()
    kk_b = Bf['contract'].to_numpy()
    start = O.ns.to_numpy(np.int64) + (1 + spec['delay']) * OHV.NS
    o_ser = pd.Series(Bf.open.to_numpy(float), index=ns_b)
    entry = o_ser.reindex(start).to_numpy(float)
    adr = O.adr.to_numpy(float)
    i0 = np.searchsorted(ns_b, start, 'left')
    i1 = np.searchsorted(ns_b, start + spec['horizon'] * OHV.NS, 'left')
    has_path = np.zeros(len(O), dtype=bool)
    for n in range(len(O)):
        s, e = int(i0[n]), int(i1[n])
        if e > s and kk_b[s] == kk_b[s]:
            has_path[n] = True
    ok = np.isfinite(entry) & np.isfinite(adr) & (adr > 0) & has_path
    Ok = O[ok].reset_index(drop=True)
    st_k = start[ok]
    dm = np.array([NM.day_ord(str(d)[:10]) for d in Ok.trade_date], dtype=np.int32)
    m_in = SFC.ns_minute(Ok.trade_date, st_k).astype(np.int32)
    return dict(
        setup=np.full(len(Ok), 'STRONG_OPEN', dtype=object),
        dm=dm,
        m_in=m_in,
        entry_ns=st_k,
        side=Ok.s.to_numpy(np.int8),
        risk_pts=(spec['k'] * Ok.adr.to_numpy(float)),
    )


# ------------------------------------------------------------------ 3. Footprint unfinished high/low matching
def load_500v_and_extremes():
    """Load 500V bars (<= 2020-12-31, >= 2016-10-03) and bar_extremes.parquet; assert 1:1 alignment."""
    B5 = NM.bars_500v()
    assert B5 is not None and len(B5['dm']), 'empty 500V bars'
    guard_window(B5['dm'], T2_FIRST, LAST_OK, '500V bars')
    be = pq.read_table(BAR_EXTREMES_PARQUET).to_pandas()
    be_dm = np.array([NM.day_ord(d) for d in be['date']], dtype=np.int32)
    guard_window(be_dm, T2_FIRST, LAST_OK, 'bar_extremes.parquet')
    assert len(be) == len(B5['dm']), f'length mismatch: bar_extremes {len(be)} vs 500V {len(B5["dm"])}'
    assert np.array_equal(be_dm, B5['dm']), 'date mismatch between bar_extremes and 500V'
    assert np.allclose(be['sec_end'].to_numpy(float), B5['sec_end'].astype(float), atol=1e-6), 'sec_end mismatch'
    SFC.need_sorted(B5['dm'].astype(np.int64) * 100000 + np.round(B5['sec_end']).astype(np.int64), '500V bars', strict=False)
    return B5, be


def match_range_extreme_bars(dm, cell, m_break, level, B5, hi_bid, hi_ask, lo_bid, lo_ask, is_long=True):
    """Match each break trade's range extreme (H for long, L for short) to the LAST 500V bar
    before the break bar on the range's own span whose high/low is within HALF_TICK of `level`.
    AMBIG: span check uses `sec_start < span_hi` and `sec_end > span_lo` (bar overlaps the span,
    catching 500V bars that start in ON/IB and close just across the boundary) and `sec_end <= (m_break + 1) * 60`
    (closed by the break bar's close, before the entry; addendum 1)."""
    b_dm = B5['dm']
    b_sec = B5['sec_end']
    b_start = b_sec - B5['dur']
    b_px = B5['h'] if is_long else B5['l']
    bid_arr = hi_bid if is_long else lo_bid
    ask_arr = hi_ask if is_long else lo_ask

    # Index slices per trade date for O(log N) lookup
    u_dm, starts, counts = np.unique(b_dm, return_index=True, return_counts=True)
    day_slice = {int(d): (int(s), int(s + c)) for d, s, c in zip(u_dm, starts, counts)}

    n = len(dm)
    matched = np.zeros(n, dtype=bool)
    unfinished = np.zeros(n, dtype=bool)
    unfinished_t5 = np.zeros(n, dtype=bool)
    matched_idx = np.full(n, -1, dtype=np.int64)

    for i in range(n):
        sl = day_slice.get(int(dm[i]))
        if sl is None:
            continue
        s0, s1 = sl
        c_i = str(cell[i])
        if c_i == 'ON_BO':
            span_lo, span_hi = 0.0, ON_END_SEC
        elif c_i == 'IB_BO':
            span_lo, span_hi = ON_END_SEC, IB_END_SEC
        else:
            raise ValueError(f'unexpected cell for range match: {c_i}')
        brk_sec = (float(m_break[i]) + 1.0) * 60.0   # addendum 1 (Claude): the bar must close by the BREAK BAR'S CLOSE (m_break = its start minute); the entry comes after that close, so the label is still known before entry
        sec = b_sec[s0:s1]
        s_st = b_start[s0:s1]
        px = b_px[s0:s1]
        cand = np.flatnonzero((s_st < span_hi) & (sec > span_lo) & (sec <= brk_sec) & (np.abs(px - level[i]) <= HALF_TICK))
        if not len(cand):
            continue
        j = s0 + int(cand[-1])
        matched[i] = True
        matched_idx[i] = j
        hb, ha = float(bid_arr[j]), float(ask_arr[j])
        unfinished[i] = (hb > 0.0) and (ha > 0.0)
        unfinished_t5[i] = (hb >= 5.0) and (ha >= 5.0)

    return matched, unfinished, unfinished_t5, matched_idx


# ------------------------------------------------------------------ 4. Outcome-free power & dry summary
GEOM_SD_FACTOR = 2.0


def compute_power_mde(stop_usd_a, stop_usd_b, alpha=POWER_ALPHA, power=POWER_TARGET):
    """Smallest detectable difference ($/trade) at `power` (one-sided `alpha`),
    using each trade's stop distance in dollars as its per-trade spread:
    SE = sqrt(mean(stop_A^2) / n_A + mean(stop_B^2) / n_B), MDE = (z_alpha + z_power) * SE."""
    na, nb = len(stop_usd_a), len(stop_usd_b)
    if na == 0 or nb == 0:
        return float('nan'), 'UNDERPOWERED'
    z_a = float(norm.ppf(1.0 - alpha))
    z_p = float(norm.ppf(power))
    # addendum 1 (Claude): break and run risks 0.25 D to make D, so a trade's spread is about the binary-geometry SD sqrt(p(1-p)) x (stop + target) with p = 0.2, i.e. 2 x the stop (GEOM_SD_FACTOR)
    se = GEOM_SD_FACTOR * float(np.sqrt(np.mean(np.square(stop_usd_a)) / na + np.mean(np.square(stop_usd_b)) / nb))
    mde = (z_a + z_p) * se
    status = 'UNDERPOWERED' if mde > MAX_MDE_USD else 'POWERED'
    return mde, status


def summarize_dry_test(name, dm, m_in, flag, stop_usd, setup_arr, flag_label, rest_label, excluded_count, days):
    yr = SFC.years_of(dm)
    by_year = {}
    for y in sorted(set(yr.tolist())):
        my = yr == y
        ny = int(my.sum())
        fy = int((my & flag).sum())
        by_year[int(y)] = dict(n=ny, flagged=fy, share=(fy / ny if ny else 0.0))
    by_setup = {}
    for s in sorted(set(setup_arr.tolist())):
        ms = setup_arr == s
        by_setup[str(s)] = {int(y): int((ms & (yr == y)).sum()) for y in sorted(set(yr.tolist()))}
    na, nb = int(flag.sum()), int((~flag).sum())
    share = na / len(dm) if len(dm) else 0.0
    mde, pstatus = compute_power_mde(stop_usd[flag], stop_usd[~flag])
    return dict(
        test=name, n_total=int(len(dm)), n_days=int(len(days)), excluded=int(excluded_count),
        flag_label=flag_label, rest_label=rest_label, n_flag=na, n_rest=nb, share=float(share),
        by_year=by_year, by_setup=by_setup, mde_usd=float(mde), power_status=pstatus,
    )


def prepare_outcome_free(verbose=True, enforce_unmatched_limit=True):
    """Build all outcome-free inputs for Test 1 and Test 2, verify replay & fold 2020."""
    os.makedirs(OUTD, exist_ok=True)
    Bf = SFC.frame_g()
    E, O, spec = SFC.g_events(Bf)

    # Outcome-free replay check against saved runs
    sb = SFC.check_subset(E, SFC.saved_break(['cell', 'ns', 'trade_date', 'H', 'L', 'W', 'adr', 'd', 'm']),
                          ['cell', 'ns', 'trade_date'], ['H', 'L', 'W', 'adr', 'd', 'm'])
    so = SFC.check_subset(O, SFC.saved_open(['ns', 'trade_date', 's', 'p', 'fifth', 'adr']).query('fifth'),
                          ['ns', 'trade_date'], ['s', 'p', 'adr'])
    assert sb['equal'] == sb['saved'] and so['equal'] == so['saved'], f'replay check failed: {sb}, {so}'

    brk = build_break_meta(Bf, E)
    opn = build_open_meta(Bf, O, spec)
    guard_window(brk['dm'], T2_FIRST, LAST_OK, 'break trades')
    guard_window(opn['dm'], T2_FIRST, LAST_OK, 'open trades')

    # --- Test 1 (TILT_4H): 2017-01-01..2020-12-31, break + strong open pooled
    folds = load_or_fit_4h_folds()
    t1_lo, t1_hi = NM.day_ord(T1_FIRST), NM.day_ord(LAST_OK)
    mb1 = (brk['dm'] >= t1_lo) & (brk['dm'] <= t1_hi)
    mo1 = (opn['dm'] >= t1_lo) & (opn['dm'] <= t1_hi)

    t1_dm = np.concatenate([brk['dm'][mb1], opn['dm'][mo1]])
    t1_m_in = np.concatenate([brk['m_in'][mb1], opn['m_in'][mo1]])
    t1_side = np.concatenate([brk['side'][mb1], opn['side'][mo1]])
    t1_risk_usd = 2.0 * np.concatenate([brk['risk_pts'][mb1], opn['risk_pts'][mo1]])
    t1_setup = np.concatenate([brk['setup'][mb1], opn['setup'][mo1]])
    t1_ens = np.concatenate([brk['entry_ns'][mb1], opn['entry_ns'][mo1]])

    v1, mdir1 = align_4h_to_trades(t1_dm, t1_m_in, folds)
    t1_excl = int((~v1).sum())
    t1_agree = mdir1[v1] == t1_side[v1]

    # Trading days in Bf within window
    bf_dm = np.array([NM.day_ord(str(d)[:10]) for d in Bf.trade_date.unique()], dtype=np.int32)
    t1_days = np.sort(bf_dm[(bf_dm >= t1_lo) & (bf_dm <= t1_hi)])
    t2_lo = NM.day_ord(T2_FIRST)
    t2_days = np.sort(bf_dm[(bf_dm >= t2_lo) & (bf_dm <= t1_hi)])

    # --- Test 2 (BRK_UNF): 2016-10-03..2020-12-31, break-and-run longs
    B5, be = load_500v_and_extremes()
    hi_bid = be['hi_bid'].to_numpy(float)
    hi_ask = be['hi_ask'].to_numpy(float)
    lo_bid = be['lo_bid'].to_numpy(float)
    lo_ask = be['lo_ask'].to_numpy(float)

    m_long = brk['side'] == 1
    matched_l, unf_l, unf_l_t5, _ = match_range_extreme_bars(
        brk['dm'][m_long], brk['cell'][m_long], brk['m_break'][m_long], brk['H'][m_long],
        B5, hi_bid, hi_ask, lo_bid, lo_ask, is_long=True
    )
    t2_excl = int((~matched_l).sum())
    unmatched_rate = t2_excl / len(matched_l) if len(matched_l) else 0.0
    brk_unf_refused = unmatched_rate >= UNF_UNMATCHED_MAX
    if enforce_unmatched_limit and brk_unf_refused:
        sys.exit(f'BRK_UNF unmatched rate {unmatched_rate:.4f} >= {UNF_UNMATCHED_MAX:.2f}: refused')

    # Mirror shorts (reported only)
    m_short = brk['side'] == -1
    matched_s, unf_s, unf_s_t5, _ = match_range_extreme_bars(
        brk['dm'][m_short], brk['cell'][m_short], brk['m_break'][m_short], brk['L'][m_short],
        B5, hi_bid, hi_ask, lo_bid, lo_ask, is_long=False
    )

    t1_sum = summarize_dry_test(
        'TILT_4H', t1_dm[v1], t1_m_in[v1], t1_agree, t1_risk_usd[v1], t1_setup[v1],
        'agree', 'disagree', t1_excl, t1_days
    )
    t2_sum = summarize_dry_test(
        'BRK_UNF', brk['dm'][m_long][matched_l], brk['m_in'][m_long][matched_l],
        unf_l[matched_l], 2.0 * brk['risk_pts'][m_long][matched_l], brk['setup'][m_long][matched_l],
        'unfinished', 'finished', t2_excl, t2_days
    )
    t2_sum['unmatched_rate'] = float(unmatched_rate)
    t2_sum['prereg_refused'] = bool(brk_unf_refused)

    if verbose:
        print(f'REPLAY CHECK (event/reading cols only): break={sb}; strong_open={so}')
        print(f'FOLD 2020 VERIFIED: tau={folds[2020]["tau"]:.12f}, fires={folds[2020]["fires"]}')
        for s in (t1_sum, t2_sum):
            print(f"\n[{s['test']}] total={s['n_total']}, days={s['n_days']}, excluded={s['excluded']}")
            if s.get('prereg_refused'):
                print(f"  PREREG REFUSAL: unmatched rate {s['unmatched_rate']:.4f} >= {UNF_UNMATCHED_MAX:.2f} (run stage will refuse)")
            print('  by_setup_and_year:', s['by_setup'])
            print(f"  {s['flag_label']}_share={s['share']:.4f} ({s['n_flag']}/{s['n_total']})")
            print('  by_year:', {y: f"{v['flagged']}/{v['n']} ({v['share']:.3f})" for y, v in s['by_year'].items()})
            print(
                f"  POWER: n_{s['flag_label']}={s['n_flag']}, n_{s['rest_label']}={s['n_rest']}, "
                f"days={s['n_days']}, share={s['share']:.4f}, "
                f"MDE(80% power, 1-sided 0.05; SE=sqrt(mean(stop_A^2)/n_A + mean(stop_B^2)/n_B))="
                f"${s['mde_usd']:.2f}/trade [{s['power_status']}]"
            )

    return dict(
        Bf=Bf, E=E, O=O, spec=spec, sb=sb, so=so, folds=folds,
        t1=dict(dm=t1_dm[v1], m_in=t1_m_in[v1], side=t1_side[v1], agree=t1_agree,
                setup=t1_setup[v1], entry_ns=t1_ens[v1], days=t1_days, summary=t1_sum),
        t2=dict(dm=brk['dm'][m_long][matched_l], m_in=brk['m_in'][m_long][matched_l],
                unf=unf_l[matched_l], unf_t5=unf_l_t5[matched_l],
                cell=brk['cell'][m_long][matched_l], entry_ns=brk['entry_ns'][m_long][matched_l],
                days=t2_days, summary=t2_sum),
        t2_shorts=dict(dm=brk['dm'][m_short][matched_s], m_in=brk['m_in'][m_short][matched_s],
                       unf=unf_s[matched_s], entry_ns=brk['entry_ns'][m_short][matched_s], days=t2_days),
    )


def dry():
    t0 = time.time()
    prep = prepare_outcome_free(verbose=True, enforce_unmatched_limit=False)
    out = dict(
        replay_check=dict(brk=prep['sb'], open=prep['so']),
        fold2020=dict(tau=prep['folds'][2020]['tau'], fires=prep['folds'][2020]['fires']),
        TILT_4H=prep['t1']['summary'],
        BRK_UNF=prep['t2']['summary'],
        elapsed_s=round(time.time() - t0, 1),
    )
    with open(DRY_JSON, 'w') as f:
        json.dump(out, f, indent=1)
    print(f'\nwrote {DRY_JSON} ({out["elapsed_s"]}s)')


# ------------------------------------------------------------------ 5. Stage run (logs look FIRST, then reads outcomes)
def eval_diff(dm, m_in, gross, flag, days):
    """Run SFC.diff_stats on flagged vs rest arms + halves + stress."""
    mid = int((days[0] + days[-1]) // 2)
    A = SFC.arm_from_replay(dm[flag], m_in[flag], gross[flag])
    B = SFC.arm_from_replay(dm[~flag], m_in[~flag], gross[~flag])
    ds = SFC.diff_stats(A, B, days, mid)
    return ds


def eval_fit_by_year(dm, gross, agree):
    """Tilt's own $ (1 contract always, 2 when agree) vs 1 always; worst EOD trailing DD by year."""
    net1 = LA.net_usd(gross, 1, LA.SLIP_BASE)
    q = np.where(agree, 2, 1)
    net_tilt = np.where(agree, LA.net_usd(gross, 2, LA.SLIP_BASE), net1)
    yr = SFC.years_of(dm)
    out = {}
    for y in sorted(set(yr.tolist())):
        my = yr == y
        df = pd.DataFrame(dict(dm=dm[my], n1=net1[my], nt=net_tilt[my])).groupby('dm', sort=True).sum()
        res_y = {}
        for k, col in (('flat_1', 'n1'), ('tilt_1_2', 'nt')):
            cum = np.cumsum(df[col].to_numpy(float))
            hwm = np.maximum(0.0, np.maximum.accumulate(cum))
            dd = float((hwm - cum).max()) if len(cum) else 0.0
            res_y[k] = dict(total_usd=float(cum[-1]) if len(cum) else 0.0, worst_eod_dd_usd=dd,
                            within_2k_limit=bool(dd <= EVAL_LIMIT_USD))
        out[int(y)] = res_y
    return out


def alt_4h_models(t1_dm, t1_m_in, t1_side, t1_gross, t1_days):
    """Reported only: row 429 learner A 4h and row 432 4h NQ tree."""
    import context_model as CM  # noqa: PLC0415
    out = {}
    # Learner A 4h
    B4h = NM.load_tf('4h')
    st = NM.stride_for(B4h)
    fl = NM.folds()
    sel, rank = NM.sample_set(B4h, st, min(f['calib'][0] for f in fl.values()))
    R4h = NM.cell_outcomes('4h', B4h, None, sel)
    pos = np.full(len(B4h['c']), -1, np.int64)
    pos[sel] = np.arange(len(sel))
    folds_a = {}
    for y in T1_YEARS:
        fr = NM.run_fold(B4h, R4h, pos, y, rank, st, fl[y])
        folds_a[y] = dict(dm=fr['T']['dm'].astype(np.int32), m_end=fr['T']['m_end'].astype(np.int32), d=fr['d'].astype(np.int8))
    va, ma = align_4h_to_trades(t1_dm, t1_m_in, folds_a)
    out['learner_A_4h'] = eval_diff(t1_dm[va], t1_m_in[va], t1_gross[va], ma[va] == t1_side[va], t1_days)

    # Row 432 4h NQ tree
    P4 = np.load(os.path.join(CM.OUT, 'pool_4h.npz'))
    P4d = {k: P4[k] for k in P4.files}
    R4c = np.load(os.path.join(CM.OUT, 'lab_4h.npz'))
    R4cd = {k: R4c[k] for k in R4c.files}
    pos_c = np.full(len(P4d['c']), -1, np.int64)
    sel_c = np.flatnonzero(P4d['valid'])
    pos_c[sel_c] = np.arange(len(sel_c))
    st_c = CM.stride_for_pool(P4d)
    rank_c = np.arange(len(P4d['c']))
    folds_c = {}
    cols_c = CM.lgb_cols(P4d)
    for y in T1_YEARS:
        res_y, _ = CM.run_fold_ctx(P4d, R4cd, pos_c, rank_c, st_c, fl[y], CM.lgb_learner(cols_c), ('NQ',))
        fr = res_y['NQ']
        folds_c[y] = dict(dm=fr['T']['dm'].astype(np.int32), m_end=fr['T']['m_end'].astype(np.int32), d=fr['d'].astype(np.int8))
    vc, mc = align_4h_to_trades(t1_dm, t1_m_in, folds_c)
    out['row432_4h_nq_tree'] = eval_diff(t1_dm[vc], t1_m_in[vc], t1_gross[vc], mc[vc] == t1_side[vc], t1_days)
    return out


def run_stage(rerun):
    os.makedirs(OUTD, exist_ok=True)
    SFC.look_plan(OUTD, rerun)
    prep = prepare_outcome_free(verbose=False)
    win_str = f'{T2_FIRST}..{LAST_OK} NQ explore (TILT_4H 2017..2020; BRK_UNF 2016-10-03..2020-12-31)'
    look_id, how = SFC.resolve_look(OUTD, rerun, logger=log_look, window=win_str)

    Bf, E, O, spec = prep['Bf'], prep['E'], prep['O'], prep['spec']
    Zb = GBR.trades(Bf, E, GBR.F, True)
    X = OHV.rule_events(Bf, spec)
    X = X[X.fifth & (X.trade_date >= pd.Timestamp(T2_FIRST))].reset_index(drop=True)

    # Map (entry_ns, side) -> gross points from the official replays
    ns_b = Bf['ns'].to_numpy()
    zb_a = np.searchsorted(ns_b, Zb.ns.to_numpy()) + 1
    zb_ens = ns_b[zb_a].astype(np.int64)
    brk_gross_map = {(int(ens), int(sd)): float(gr) for ens, sd, gr in zip(zb_ens, Zb.side.to_numpy(int), Zb.gross.to_numpy(float))}
    opn_gross_map = {(int(ens), int(sd)): float(gr) for ens, sd, gr in zip(X.start_ns.to_numpy(np.int64), X.s.to_numpy(int), X.gross.to_numpy(float))}

    t1 = prep['t1']
    t1_gross = np.array([
        opn_gross_map[(int(ens), int(sd))] if st == 'STRONG_OPEN' else brk_gross_map[(int(ens), int(sd))]
        for ens, sd, st in zip(t1['entry_ns'], t1['side'], t1['setup'])
    ], dtype=float)
    t1_res = eval_diff(t1['dm'], t1['m_in'], t1_gross, t1['agree'], t1['days'])
    t1_by_setup = {}
    for st_name in ('BRK_ON_BO', 'BRK_IB_BO', 'STRONG_OPEN'):
        ms = t1['setup'] == st_name
        if ms.any():
            t1_by_setup[st_name] = eval_diff(t1['dm'][ms], t1['m_in'][ms], t1_gross[ms], t1['agree'][ms], t1['days'])
    t1_eval = eval_fit_by_year(t1['dm'], t1_gross, t1['agree'])
    t1_alt = alt_4h_models(t1['dm'], t1['m_in'], t1['side'], t1_gross, t1['days'])

    t2 = prep['t2']
    t2_gross = np.array([brk_gross_map[(int(ens), 1)] for ens in t2['entry_ns']], dtype=float)
    t2_res = eval_diff(t2['dm'], t2['m_in'], t2_gross, t2['unf'], t2['days'])
    t2_t5 = eval_diff(t2['dm'], t2['m_in'], t2_gross, t2['unf_t5'], t2['days'])
    t2_by_cell = {
        c: eval_diff(t2['dm'][t2['cell'] == c], t2['m_in'][t2['cell'] == c],
                     t2_gross[t2['cell'] == c], t2['unf'][t2['cell'] == c], t2['days'])
        for c in ('ON_BO', 'IB_BO')
    }
    t2s = prep['t2_shorts']
    t2s_gross = np.array([brk_gross_map[(int(ens), -1)] for ens in t2s['entry_ns']], dtype=float)
    t2_shorts_res = eval_diff(t2s['dm'], t2s['m_in'], t2s_gross, t2s['unf'], t2s['days'])

    # Holm over the 2 counted tests at family alpha 0.10
    ps = [float(t1_res['p_diff']), float(t2_res['p_diff'])]
    holm_ps = [float(x) for x in V.holm(ps)]
    verdicts = {}
    for nm, res, hp in (('TILT_4H', t1_res, holm_ps[0]), ('BRK_UNF', t2_res, holm_ps[1])):
        h1, h2 = res['diff_halves']['first'], res['diff_halves']['second']
        fav = res['arm_flagged']['mean_net_base']
        ok = (hp < HOLM_ALPHA) and (h1 is not None and h1 > 0) and (h2 is not None and h2 > 0) and (fav is not None and fav > 0)
        verdicts[nm] = dict(PASS=bool(ok), p=float(res['p_diff']), holm_p=hp, diff=float(res['diff']),
                            halves=[h1, h2], favoured_net=fav)

    out = dict(
        look_id=look_id, look_how=how, verdicts=verdicts,
        TILT_4H=dict(counted=t1_res, by_setup=t1_by_setup, eval_fit=t1_eval, alt_models=t1_alt),
        BRK_UNF=dict(counted=t2_res, by_cell=t2_by_cell, threshold_5=t2_t5, mirror_shorts=t2_shorts_res),
    )
    with open(RESULT_JSON, 'w') as f:
        json.dump(out, f, indent=1)
    SFC.close_look(OUTD)
    print(json.dumps(verdicts, indent=1))


# ------------------------------------------------------------------ 6. Selftest (synthetic only; must be able to FAIL)
def selftest():
    checks = []

    def chk(name, cond):
        checks.append((name, bool(cond)))

    # 1. 4h-bar-to-entry alignment (causal: bar closing 1m after entry NOT used; closing AT entry IS used)
    d18 = NM.day_ord('2018-03-15')
    d17 = NM.day_ord('2017-03-15')
    folds = {
        2017: dict(dm=np.array([d17], np.int32), m_end=np.array([960], np.int32), d=np.array([-1], np.int8)),
        2018: dict(dm=np.array([d18, d18], np.int32), m_end=np.array([720, 960], np.int32), d=np.array([1, -1], np.int8)),
    }
    # Entry at 959 (1m before 960): must get bar 720 (+1), NOT bar 960 (-1)
    # Entry at 960 (AT 960): may use bar 960 (-1)
    # Entry at 719 (before first 2018 bar): excluded (valid=False)
    # Entry in 2018 uses ONLY fold 2018 (even if 2017 exists)
    v, md = align_4h_to_trades(
        np.array([d18, d18, d18], np.int32),
        np.array([959, 960, 719], np.int32),
        folds,
    )
    chk('align_before_next_close', v[0] and md[0] == 1)
    chk('align_at_exact_close', v[1] and md[1] == -1)
    chk('align_no_prior_bar_excluded', not v[2])

    # 2. Fold choice: 2018 trade uses only fold 2018 (if fold 2018 absent, excluded even with fold 2017 present)
    v2, _ = align_4h_to_trades(np.array([d18], np.int32), np.array([960], np.int32), {2017: folds[2017]})
    chk('fold_year_isolated', not v2[0])

    # 3. Range-high bar match on hand-made 500V bars: latest matching bar, half-tick tolerance, wrong span refused
    # ON span: (0, 55800]; IB span: (55800, 59400]; break at m=1000 (60000s)
    B5_syn = dict(
        dm=np.array([d18] * 5, np.int32),
        sec_end=np.array([10000.0, 20000.0, 56000.0, 58000.0, 60000.0]),
        dur=np.array([100.0, 100.0, 100.0, 100.0, 100.0]),
        h=np.array([100.0, 100.125, 100.0, 105.0, 100.0]),
        l=np.array([99.0, 99.0, 99.0, 99.0, 99.0]),
    )
    hb = np.array([0.0, 6.0, 0.0, 0.0, 10.0])
    ha = np.array([5.0, 6.0, 5.0, 5.0, 10.0])
    lb = np.zeros(5)
    la = np.zeros(5)
    # Trade 0: ON_BO, H=100.0 -> bar 0 (100.0, finished) and bar 1 (100.125 within half-tick, unfinished, latest!)
    #   bar 2 is at 56000 (IB span, wrong span for ON_BO) and bar 4 is at 60000 (break bar, not before)
    # Trade 1: IB_BO, H=105.0 -> bar 3 (58000, finished)
    # Trade 2: ON_BO, H=105.0 -> unmatched (105.0 is only in IB span, wrong span refused)
    mat, unf, unf5, mix = match_range_extreme_bars(
        np.array([d18, d18, d18], np.int32),
        np.array(['ON_BO', 'IB_BO', 'ON_BO'], dtype=object),
        np.array([1000, 1000, 935], np.int32),
        np.array([100.0, 105.0, 105.0]),
        B5_syn, hb, ha, lb, la, is_long=True,
    )
    chk('match_latest_half_tick_unfinished', mat[0] and mix[0] == 1 and unf[0] and unf5[0])
    chk('match_ib_finished', mat[1] and mix[1] == 3 and (not unf[1]))
    chk('match_wrong_span_refused', not mat[2])

    # 4. Planted difference detected & null false-positive rate inside binomial bound (cv-120)
    rng = np.random.default_rng(SEED)
    days = np.arange(d18, d18 + 200, dtype=np.int32)
    dm_p = np.repeat(days, 2)
    m_p = np.tile([600, 959], 200).astype(np.int32)
    fl_p = np.tile([True, False], 200)
    gross_planted = rng.normal(0.0, 10.0, 400) + np.where(fl_p, 15.0, 0.0)
    res_p = eval_diff(dm_p, m_p, gross_planted, fl_p, days)
    chk('planted_diff_detected', res_p['p_diff'] < 0.05 and res_p['diff'] > 10.0)

    n_null, alpha_null = 25, 0.10
    fp = 0
    for k in range(n_null):
        rng_k = np.random.default_rng(SEED + 100 + k)
        g_null = rng_k.normal(0.0, 10.0, 400)
        r_null = eval_diff(dm_p, m_p, g_null, fl_p, days)
        if r_null['p_diff'] < alpha_null:
            fp += 1
    hi_bound = int(binom.ppf(0.999, n_null, alpha_null))
    chk(f'null_fp_binomial_bound ({fp}/{n_null} <= {hi_bound})', fp <= hi_bound)

    # 5. Argument refusal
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
