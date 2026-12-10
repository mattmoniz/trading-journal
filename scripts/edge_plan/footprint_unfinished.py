"""Row 435: Footprint unfinished auction — does an unfinished auction at a 500V swing extreme get revisited?
FROZEN prereg: docs/FOOTPRINT_UNFINISHED_AUCTION_PREREG_20261210.md (family footprint_unfinished_auction_20261210).
Explore only: NQ 2016-10-03..2020-12-31 (nothing outside this window is ever read).
Reuses (hr-022): next_move_seq (bars_500v, day_ord, guard_date, sequence, X_STOP/X_TGT/X_TIME/X_NONE),
level_absorb (net_usd, boot_p, SLIP_BASE, SLIP_STRESS, REPS), squeeze_flip_cvd (need_sorted, guard_ord,
ord_date, time_order, take, years_of, look_plan, resolve_look, close_look), store (load_session),
and validate (holm, _stationary_idx).

Stages (argv[1]):
  selftest                  synthetic checks only, no market data
  dry                       real inputs, OUTCOME-FREE: caches bar extremes, prints counts & power, writes dry_counts.json
  run [--rerun-look <lbl>]  logs ONE EXPLORE look (2 tests) BEFORE reading outcomes, runs tests, writes result.json
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/footprint_unfinished.py <stage>"""
import json
import os
import subprocess
import sys
import time

import numba as nb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import binom, norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import level_absorb as LA  # noqa: E402
import next_move_seq as NM  # noqa: E402
import squeeze_flip_cvd as SFC  # noqa: E402

V = LA.V
ST = NM.ST
REPO = NM.REPO

FAMILY = 'footprint_unfinished_auction_20261210'
PREREG = 'docs/FOOTPRINT_UNFINISHED_AUCTION_PREREG_20261210.md'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'footprint_unfinished')
CACHE_PARQUET = os.path.join(OUTD, 'bar_extremes.parquet')
DRY_JSON = os.path.join(OUTD, 'dry_counts.json')
RESULT_JSON = os.path.join(OUTD, 'result.json')

FIRST_DATE, LAST_DATE = '2016-10-03', '2020-12-31'
VB = float(NM.VB)
TICK = LA.TICK                     # 0.25 NQ points
SWING_LOOKBACK = 20                # strictly above/below the 20 prior bars in the same session
MIN_D_TICKS = 8                    # 8-tick floor = 2.0 NQ points
MIN_D_PTS = MIN_D_TICKS * TICK
LATENCY_S = LA.LAT_PRIMARY         # 2.0 seconds after bar t+1 closes
TIME_EXIT_BARS = 20                # 20 more 500V bars after bar t+1
FLAT_EOD_S = (22 * 60 + 58) * 60.0 # 16:58 ET in seconds since 18:00 ET (82680.0)
THRESH_ALT = 5                     # threshold-5 variant (reported, not counted)

# Session boundaries in seconds since 18:00 ET:
# AMBIG: Globex = [18:05, 09:25] inclusive (300..55500 s); RTH = [09:35, 15:45) (56100..78300 s, signals >= 15:45 not taken).
GLX_A, GLX_B = 5 * 60.0, (15 * 60 + 25) * 60.0
RTH_A, RTH_B = (15 * 60 + 35) * 60.0, (21 * 60 + 45) * 60.0
SESS_GLOBEX, SESS_RTH = 1, 2

# Power & bootstrap parameters
# AMBIG: outcome-free design effect DEFF = 1 + RHO_PRIOR * (m_eff - 1), where m_eff = sum(m_d^2) / sum(m_d)
# on event counts per trading day and RHO_PRIOR = 0.05 (small within-day ICC for 500V swing events).
RHO_PRIOR = 0.05
POWER_ALPHA = 0.05
POWER_TARGET = 0.80
MAX_MDG_PCT = 5.0
MIN_ARM_SHARE = 0.10
HOLM_ALPHA = 0.10
SEED = NM.SEED
TEST_IDS = ['U_RTH', 'U_GLOBEX']
LOOK_LABEL = ('row 435: footprint unfinished auction at 500V 20-bar swing extremes (U_RTH, U_GLOBEX); '
              'revisit rate UNFINISHED minus FINISHED, one-sided day-block p = max(plain, d-matched), Holm 0.10 over 2')


def guard_window_ord(dm):
    """Hard guard on trade-date ordinals: nothing before 2016-10-03 or after 2020-12-31."""
    if len(dm):
        lo, hi = int(np.min(dm)), int(np.max(dm))
        if lo < NM.day_ord(FIRST_DATE) or hi > NM.day_ord(LAST_DATE):
            sys.exit(f'date ordinal range [{SFC.ord_date(lo)}..{SFC.ord_date(hi)}] outside {FIRST_DATE}..{LAST_DATE}: refused')


def log_look(tests, label, window):
    payload = {
        'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests,
        'label': label, 'script': 'scripts/edge_plan/footprint_unfinished.py', 'prereg': PREREG,
        'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip(),
    }
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)],
                       cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ------------------------------------------------------------------ 1. Per-500V-bar extreme bid/ask/no-side extraction
@nb.njit(cache=False)
def extract_bar_extremes(ts, px, sz, side, vb=500.0):
    """Stream one session's ticks into 500-volume bars (splitting overflowing trades proportionally, matching
    tape_burst.day_bars). Returns (sec_end, hi, lo, hi_bid, hi_ask, lo_bid, lo_ask, noside_vol) for nb complete bars."""
    n = len(px)
    total_v = 0.0
    for i in range(n):
        if sz[i] > 0:
            total_v += sz[i]
    nb_max = int(total_v // vb)
    sec_end = np.empty(nb_max, np.float64)
    hi = np.empty(nb_max, np.float64)
    lo = np.empty(nb_max, np.float64)
    hi_bid = np.empty(nb_max, np.float64)
    hi_ask = np.empty(nb_max, np.float64)
    lo_bid = np.empty(nb_max, np.float64)
    lo_ask = np.empty(nb_max, np.float64)
    noside = np.empty(nb_max, np.float64)
    if nb_max == 0:
        return sec_end, hi, lo, hi_bid, hi_ask, lo_bid, lo_ask, noside

    bar = 0
    rem = vb
    cur_hi = -1e18
    cur_lo = 1e18
    hb = ha = lb = la = ns = 0.0

    for i in range(n):
        v = sz[i]
        if v <= 0.0:
            continue
        p = px[i]
        s = side[i]
        t = ts[i]
        is_ask = s > 0.0
        is_bid = s < 0.0
        while v > 0.0 and bar < nb_max:
            take = v if v < rem else rem
            if p > cur_hi + 1e-9:
                cur_hi = p
                hb = 0.0
                ha = 0.0
            if abs(p - cur_hi) <= 1e-9:
                if is_ask:
                    ha += take
                elif is_bid:
                    hb += take
            if p < cur_lo - 1e-9:
                cur_lo = p
                lb = 0.0
                la = 0.0
            if abs(p - cur_lo) <= 1e-9:
                if is_ask:
                    la += take
                elif is_bid:
                    lb += take
            if not (is_ask or is_bid):
                ns += take
            v -= take
            rem -= take
            if rem <= 1e-9:
                sec_end[bar] = t
                hi[bar] = cur_hi
                lo[bar] = cur_lo
                hi_bid[bar] = hb
                hi_ask[bar] = ha
                lo_bid[bar] = lb
                lo_ask[bar] = la
                noside[bar] = ns
                bar += 1
                rem = vb
                cur_hi = -1e18
                cur_lo = 1e18
                hb = ha = lb = la = ns = 0.0
    return sec_end[:bar], hi[:bar], lo[:bar], hi_bid[:bar], hi_ask[:bar], lo_bid[:bar], lo_ask[:bar], noside[:bar]


def build_or_load_extremes(B5):
    """Build or load cached per-500V-bar extreme bid/ask/no-side parquet aligned 1:1 with B5."""
    n = len(B5['dm'])
    if os.path.exists(CACHE_PARQUET):
        df = pd.read_parquet(CACHE_PARQUET)
        if len(df) == n:
            dm_c = df['date'].map(NM.day_ord).to_numpy(np.int32)
            if np.array_equal(dm_c, B5['dm']) and np.max(np.abs(df['sec_end'].to_numpy(float) - B5['sec_end'])) < 1e-6:
                return df
    ST.TICKS = os.path.join(NM.SM, 'ticks')
    SFC.need_sorted(B5['dm'], '500V bars (trade date)', strict=False)
    st = SFC.day_starts(B5['dm'])
    parts = []
    for a, b in zip(st[:-1], st[1:]):
        d_ord = int(B5['dm'][a])
        ds = SFC.ord_date(d_ord)
        NM.guard_date(ds)
        sess = ST.load_session(ds, 'NQ')
        nb_b5 = int(b - a)
        if sess is None or len(sess) == 0:
            sys.exit(f'missing tick file for {ds} while {nb_b5} 500V bars exist')
        ts = sess['sec'].to_numpy(np.float64)
        px = sess['price'].to_numpy(np.float64)
        sz = sess['size'].to_numpy(np.float64)
        sd = np.nan_to_num(sess['side'].to_numpy(np.float64), nan=0.0)
        se, hi, lo, hb, ha, lb, la, ns = extract_bar_extremes(ts, px, sz, sd, VB)
        if len(se) != nb_b5 or np.max(np.abs(se - B5['sec_end'][a:b])) > 1e-6:
            sys.exit(f'500V bar mismatch on {ds}: ticks gave {len(se)} bars vs {nb_b5} in bars500.parquet')
        parts.append(pd.DataFrame({
            'date': ds,
            'bar_idx': np.arange(nb_b5, dtype=np.int32),
            'sec_end': se,
            'hi_bid': hb,
            'hi_ask': ha,
            'lo_bid': lb,
            'lo_ask': la,
            'noside_vol': ns,
        }))
    df = pd.concat(parts, ignore_index=True)
    os.makedirs(OUTD, exist_ok=True)
    df.to_parquet(CACHE_PARQUET, index=False)
    return df


# ------------------------------------------------------------------ 2. Sessions, events, labels, geometry
def classify_sessions(sec_end):
    """Return per-bar session code: SESS_GLOBEX (1), SESS_RTH (2), or 0 (outside both)."""
    s = np.asarray(sec_end, np.float64)
    out = np.zeros(len(s), np.int8)
    out[(s >= GLX_A) & (s <= GLX_B)] = SESS_GLOBEX
    out[(s >= RTH_A) & (s < RTH_B)] = SESS_RTH
    return out


@nb.njit(cache=False)
def _find_swings(dm, sess, h, l, c, hb, ha, lb, la, lookback, tick, min_d):
    """Find 20-bar strict swing highs and lows where all 22 bars (t-20..t+1) belong to the same (dm, sess) block.
    Returns arrays for all candidate events (before 8-tick floor) plus kept mask."""
    n = len(dm)
    max_ev = 2 * n
    ev_dm = np.empty(max_ev, np.int32)
    ev_sess = np.empty(max_ev, np.int8)
    ev_t = np.empty(max_ev, np.int64)
    ev_tp1 = np.empty(max_ev, np.int64)
    ev_side = np.empty(max_ev, np.int8)       # +1 = swing high (long toward high+tick), -1 = swing low (short toward low-tick)
    ev_tgt = np.empty(max_ev, np.float64)
    ev_stop = np.empty(max_ev, np.float64)
    ev_d = np.empty(max_ev, np.float64)
    ev_unf = np.empty(max_ev, np.bool_)
    ev_unf5 = np.empty(max_ev, np.bool_)
    ev_keep = np.empty(max_ev, np.bool_)
    k = 0

    run_len = 0
    for i in range(n):
        if sess[i] == 0:
            run_len = 0
            continue
        if i == 0 or dm[i] != dm[i - 1] or sess[i] != sess[i - 1]:
            run_len = 1
        else:
            run_len += 1
        # Need t = i - 1 to have `lookback` prior bars in the same (dm, sess), so i = t+1 needs run_len >= lookback + 2
        if run_len < lookback + 2:
            continue
        t = i - 1
        # Swing high: h[t] strictly > max(h[t-lookback : t]) and h[t+1] < h[t]
        is_hi = h[i] < h[t] - 1e-9
        if is_hi:
            for j in range(t - lookback, t):
                if h[j] >= h[t] - 1e-9:
                    is_hi = False
                    break
        if is_hi:
            tgt = h[t] + tick
            d = tgt - c[i]
            ev_dm[k] = dm[i]
            ev_sess[k] = sess[i]
            ev_t[k] = t
            ev_tp1[k] = i
            ev_side[k] = 1
            ev_tgt[k] = tgt
            ev_stop[k] = c[i] - d
            ev_d[k] = d
            ev_unf[k] = (hb[t] > 0.0) and (ha[t] > 0.0)
            ev_unf5[k] = (hb[t] >= THRESH_ALT) and (ha[t] >= THRESH_ALT)
            ev_keep[k] = d >= min_d - 1e-9
            k += 1

        # Swing low: l[t] strictly < min(l[t-lookback : t]) and l[t+1] > l[t]
        is_lo = l[i] > l[t] + 1e-9
        if is_lo:
            for j in range(t - lookback, t):
                if l[j] <= l[t] + 1e-9:
                    is_lo = False
                    break
        if is_lo:
            tgt = l[t] - tick
            d = c[i] - tgt
            ev_dm[k] = dm[i]
            ev_sess[k] = sess[i]
            ev_t[k] = t
            ev_tp1[k] = i
            ev_side[k] = -1
            ev_tgt[k] = tgt
            ev_stop[k] = c[i] + d
            ev_d[k] = d
            ev_unf[k] = (lb[t] > 0.0) and (la[t] > 0.0)
            ev_unf5[k] = (lb[t] >= THRESH_ALT) and (la[t] >= THRESH_ALT)
            ev_keep[k] = d >= min_d - 1e-9
            k += 1

    return (ev_dm[:k], ev_sess[:k], ev_t[:k], ev_tp1[:k], ev_side[:k],
            ev_tgt[:k], ev_stop[:k], ev_d[:k], ev_unf[:k], ev_unf5[:k], ev_keep[:k])


def build_events(dm, sec_end, h, l, c, hb, ha, lb, la):
    """Outcome-free event builder. Returns dict of kept events and per-session drop counts."""
    sess = classify_sessions(sec_end)
    raw = _find_swings(
        np.asarray(dm, np.int32), sess,
        np.asarray(h, np.float64), np.asarray(l, np.float64), np.asarray(c, np.float64),
        np.asarray(hb, np.float64), np.asarray(ha, np.float64),
        np.asarray(lb, np.float64), np.asarray(la, np.float64),
        SWING_LOOKBACK, TICK, MIN_D_PTS,
    )
    ev_dm, ev_sess, ev_t, ev_tp1, ev_side, ev_tgt, ev_stop, ev_d, ev_unf, ev_unf5, ev_keep = raw
    drop_stats = {}
    for sid, sname in ((SESS_RTH, 'RTH'), (SESS_GLOBEX, 'GLOBEX')):
        m = ev_sess == sid
        n_tot = int(m.sum())
        n_drop = int((m & ~ev_keep).sum())
        drop_stats[sname] = dict(total_raw=n_tot, dropped_lt_8t=n_drop, kept=n_tot - n_drop,
                                 drop_share=float(n_drop / n_tot) if n_tot else 0.0)
    k = ev_keep
    ev = dict(
        dm=ev_dm[k],
        sess=ev_sess[k],
        t=ev_t[k],
        tp1=ev_tp1[k],
        sec_end=np.asarray(sec_end, np.float64)[ev_tp1[k]],
        m_in=(np.asarray(sec_end, np.float64)[ev_tp1[k]] / 60.0),
        side=ev_side[k],
        tgt=ev_tgt[k],
        stop=ev_stop[k],
        d=ev_d[k],
        unf=ev_unf[k],
        unf5=ev_unf5[k],
    )
    order = np.lexsort((ev['side'], ev['sec_end'], ev['dm']))
    ev = {kk: vv[order] for kk, vv in ev.items()}
    return ev, drop_stats


# ------------------------------------------------------------------ 3. Tick walk (only called in `run` or `selftest`)
@nb.njit(cache=False)
def walk_one_tick_level(ts, px, e, hend, tgt, stop, lat, side):
    """Paper trade toward extreme: entry at first tick >= e + lat.
    Target = fixed `tgt` price, stop = fixed `stop` price, time exit at last tick <= hend.
    Already-through stop at entry fills at market (en, 0 pts, X_STOP); same-tick tie checks stop first.
    Returns (gross_pts, exit_sec, exit_code)."""
    n = len(ts)
    i0 = np.searchsorted(ts, e + lat, side='left')
    if i0 >= n or ts[i0] >= hend:
        return 0.0, -1.0, NM.X_NONE
    en = px[i0]
    if side * (en - stop) <= 0.0:
        return 0.0, ts[i0], NM.X_STOP
    if side * (en - tgt) >= 0.0:
        return 0.0, ts[i0], NM.X_TGT
    i = i0 + 1
    last = i0
    while i < n and ts[i] <= hend:
        p = px[i]
        if side * (p - stop) <= 0.0:
            return side * (p - en), ts[i], NM.X_STOP
        if side * (p - tgt) >= 0.0:
            return side * (tgt - en), ts[i], NM.X_TGT
        last = i
        i += 1
    return side * (px[last] - en), ts[last], NM.X_TIME


@nb.njit(cache=False)
def batch_walk_levels(ts, px, e, hend, tgt, stop, lat, side, gross, t_ex, x_code):
    for k in range(len(e)):
        gross[k], t_ex[k], x_code[k] = walk_one_tick_level(ts, px, e[k], hend[k], tgt[k], stop[k], lat, side[k])


def compute_hend(B5, tp1):
    """Time exit = min(sec_end of bar t+1+20 if same trade date, 16:58 ET). Only used in `run`."""
    dm = B5['dm']
    se = B5['sec_end']
    n = len(dm)
    idx20 = np.minimum(tp1 + TIME_EXIT_BARS, n - 1)
    same = (tp1 + TIME_EXIT_BARS < n) & (dm[idx20] == dm[tp1])
    return np.where(same, np.minimum(se[idx20], FLAT_EOD_S), FLAT_EOD_S)


def walk_events(ev, hend):
    """Stream tick files one day at a time (hr-028) and walk every event."""
    ST.TICKS = os.path.join(NM.SM, 'ticks')
    SFC.need_sorted(ev['dm'], 'events (trade date)', strict=False)
    n = len(ev['dm'])
    gross = np.zeros(n, np.float64)
    t_ex = np.full(n, -1.0, np.float64)
    x_code = np.zeros(n, np.int8)
    nofile = 0
    for d in np.unique(ev['dm']):
        ds = SFC.ord_date(int(d))
        NM.guard_date(ds)
        a = int(np.searchsorted(ev['dm'], d, 'left'))
        b = int(np.searchsorted(ev['dm'], d, 'right'))
        sess = ST.load_session(ds, 'NQ')
        if sess is None or len(sess) == 0:
            nofile += (b - a)
            continue
        ts = sess['sec'].to_numpy(np.float64)
        px = sess['price'].to_numpy(np.float64)
        batch_walk_levels(ts, px, ev['sec_end'][a:b], hend[a:b], ev['tgt'][a:b], ev['stop'][a:b],
                          LATENCY_S, ev['side'][a:b], gross[a:b], t_ex[a:b], x_code[a:b])
    ex_min = np.where(x_code > 0, t_ex / 60.0, -1.0)
    return dict(gross=gross, t_ex=t_ex, ex_min=ex_min, x=x_code), nofile


# ------------------------------------------------------------------ 4. Power & Dry (outcome-free)
def power_stats(dm_ev, unf_ev, n_days):
    """Compute day-cluster design effect and smallest detectable revisit-rate gap at 80% power (one-sided 0.05).
    Formula (AMBIG): DEFF = 1 + RHO_PRIOR * (m_eff - 1), m_eff = sum(m_d^2) / sum(m_d) on event counts per day."""
    n_tot = int(len(dm_ev))
    n_unf = int(unf_ev.sum())
    n_fin = n_tot - n_unf
    if n_unf == 0 or n_fin == 0 or n_tot == 0:
        return dict(n_tot=n_tot, n_unf=n_unf, n_fin=n_fin, n_days=int(n_days), n_event_days=0,
                    m_eff=0.0, deff=1.0, mdg_pct=100.0, underpowered=True,
                    underpowered_reasons=['empty_arm'])
    _, counts = np.unique(dm_ev, return_counts=True)
    m_eff = float(np.sum(counts ** 2) / np.sum(counts))
    deff = 1.0 + RHO_PRIOR * max(m_eff - 1.0, 0.0)
    se0 = float(np.sqrt(0.25 * (1.0 / n_unf + 1.0 / n_fin)))
    z_sum = float(norm.ppf(1.0 - POWER_ALPHA) + norm.ppf(POWER_TARGET))
    mdg_pct = 100.0 * z_sum * se0 * float(np.sqrt(deff))
    arm_share = min(n_unf, n_fin) / n_tot
    reasons = []
    if mdg_pct > MAX_MDG_PCT:
        reasons.append(f'mdg_pct {mdg_pct:.2f}% > {MAX_MDG_PCT:.1f}%')
    if arm_share < MIN_ARM_SHARE:
        reasons.append(f'min_arm_share {arm_share:.3f} < {MIN_ARM_SHARE:.2f}')
    return dict(
        n_tot=n_tot, n_unf=n_unf, n_fin=n_fin,
        unf_share=float(n_unf / n_tot),
        n_days=int(n_days), n_event_days=int(len(counts)),
        m_eff=m_eff, deff=deff, rho_prior=RHO_PRIOR,
        mdg_pct=mdg_pct,
        underpowered=bool(reasons),
        underpowered_reasons=reasons,
    )


def d_tercile_edges(d):
    """Cut d into 3 equal-count tercile bins on pooled session events; returns [q0, q33, q67, q100]."""
    if len(d) < 3:
        return [float(np.min(d)), float(np.max(d))] if len(d) else []
    return [float(x) for x in np.quantile(d, [0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0])]


def assign_terciles(d, edges):
    """Assign each d value to tercile 0, 1, or 2 using pooled edges."""
    if len(edges) != 4:
        return np.zeros(len(d), np.int64)
    return np.clip(np.searchsorted(edges[1:3], d, side='right'), 0, 2)


def dry():
    t0 = time.time()
    os.makedirs(OUTD, exist_ok=True)
    B5 = NM.bars_500v()
    guard_window_ord(B5['dm'])
    ext = build_or_load_extremes(B5)
    days = np.unique(B5['dm'])

    # No-side volume share by year
    yrs = SFC.years_of(B5['dm'])
    noside_by_year = {}
    ns_arr = ext['noside_vol'].to_numpy(float)
    for y in sorted(set(yrs.tolist())):
        m = yrs == y
        noside_by_year[int(y)] = dict(bars=int(m.sum()), noside_share=float(ns_arr[m].sum() / (m.sum() * VB)))
    noside_overall = float(ns_arr.sum() / (len(ns_arr) * VB))

    ev, drop_stats = build_events(
        B5['dm'], B5['sec_end'], B5['h'], B5['l'], B5['c'],
        ext['hi_bid'].to_numpy(float), ext['hi_ask'].to_numpy(float),
        ext['lo_bid'].to_numpy(float), ext['lo_ask'].to_numpy(float),
    )

    out_sessions = {}
    print(f'500V bars: {len(B5["dm"]):,} across {len(days)} trading days ({FIRST_DATE}..{LAST_DATE})')
    print(f'no-side volume share overall: {noside_overall:.4%}')
    for y, info in noside_by_year.items():
        print(f'  year {y}: bars {info["bars"]:,}, no-side share {info["noside_share"]:.4%}')

    for sid, sname in ((SESS_RTH, 'RTH'), (SESS_GLOBEX, 'GLOBEX')):
        m = ev['sess'] == sid
        dm_s = ev['dm'][m]
        d_s = ev['d'][m]
        unf_s = ev['unf'][m]
        unf5_s = ev['unf5'][m]
        pw = power_stats(dm_s, unf_s, len(days))
        edges = d_tercile_edges(d_s)
        tbin = assign_terciles(d_s, edges)
        terciles = []
        for k in range(3):
            mk = tbin == k
            terciles.append(dict(bin=k, lo=float(edges[k]), hi=float(edges[k + 1]),
                                 n=int(mk.sum()), n_unf=int((mk & unf_s).sum()), n_fin=int((mk & ~unf_s).sum())))
        yr_ev = SFC.years_of(dm_s)
        by_year = {int(y): dict(total=int((yr_ev == y).sum()),
                                unf=int(((yr_ev == y) & unf_s).sum()),
                                fin=int(((yr_ev == y) & ~unf_s).sum()))
                   for y in sorted(set(yr_ev.tolist()))}
        thresh5 = dict(n_unf=int(unf5_s.sum()), n_fin=int((~unf5_s).sum()),
                       unf_share=float(unf5_s.mean()) if len(unf5_s) else 0.0)

        out_sessions[sname] = dict(
            drop_lt_8t=drop_stats[sname],
            power=pw,
            terciles=terciles,
            by_year=by_year,
            thresh5=thresh5,
        )
        ds_info = drop_stats[sname]
        status = 'UNDERPOWERED' if pw['underpowered'] else 'POWERED'
        print(f'\n--- {sname} [{status}] ---')
        print(f'  raw events: {ds_info["total_raw"]:,}, dropped (<8 ticks): {ds_info["dropped_lt_8t"]:,} ({ds_info["drop_share"]:.2%}), kept: {ds_info["kept"]:,}')
        print(f'  UNFINISHED: {pw["n_unf"]:,} ({pw["unf_share"]:.2%}), FINISHED: {pw["n_fin"]:,}, trading days: {pw["n_days"]} (with events: {pw["n_event_days"]})')
        print(f'  threshold-5 variant: UNFINISHED_5 {thresh5["n_unf"]:,} ({thresh5["unf_share"]:.2%}), FINISHED_5 {thresh5["n_fin"]:,}')
        print(f'  power (80%, 1-sided 0.05; DEFF=1+{RHO_PRIOR}*(m_eff-1)): m_eff={pw["m_eff"]:.2f}, DEFF={pw["deff"]:.3f}, MDG={pw["mdg_pct"]:.2f} pp'
              + (f' | reasons: {pw["underpowered_reasons"]}' if pw['underpowered'] else ''))
        print('  d terciles (pooled): ' + ' | '.join(f'T{t["bin"]} [{t["lo"]:.2f},{t["hi"]:.2f}]: {t["n"]:,} (U {t["n_unf"]:,}/F {t["n_fin"]:,})' for t in terciles))
        print('  by year: ' + ' '.join(f'{y}:{v["total"]}(U:{v["unf"]},F:{v["fin"]})' for y, v in by_year.items()))

    payload = dict(
        window=f'{FIRST_DATE}..{LAST_DATE}',
        n_bars=int(len(B5['dm'])),
        n_days=int(len(days)),
        noside_overall=noside_overall,
        noside_by_year=noside_by_year,
        sessions=out_sessions,
        deff_formula='1 + rho_prior * (sum(m_d^2)/sum(m_d) - 1) with rho_prior=0.05',
    )
    with open(DRY_JSON, 'w') as f:
        json.dump(payload, f, indent=1)
    print(f'\nDRY complete in {time.time() - t0:.1f}s -> {DRY_JSON}')


# ------------------------------------------------------------------ 5. Statistics & Run stage
def take_trades(ev, R, mask):
    """Filter events by `mask`, sequence one position at a time, return trade dict."""
    idx = np.flatnonzero(mask)
    if not len(idx):
        return dict(dm=np.array([], np.int32), m_in=np.array([], np.float64), gross=np.array([], np.float64),
                    x=np.array([], np.int8), side=np.array([], np.int8), d=np.array([], np.float64),
                    tbin=np.array([], np.int64), net=np.array([], np.float64), net7=np.array([], np.float64),
                    hit=np.array([], np.float64))
    dm = ev['dm'][idx]
    m_in = ev['m_in'][idx]
    ex_m = R['ex_min'][idx]
    keep = NM.sequence(np.ones(len(idx), np.bool_), dm.astype(np.int32), m_in.astype(np.float64), ex_m.astype(np.float64))
    sel = idx[keep]
    g = R['gross'][sel]
    x = R['x'][sel]
    return dict(
        dm=ev['dm'][sel],
        m_in=ev['m_in'][sel],
        gross=g,
        x=x,
        side=ev['side'][sel],
        d=ev['d'][sel],
        tbin=ev['tbin'][sel],
        net=LA.net_usd(g, 1, LA.SLIP_BASE),
        net7=LA.net_usd(g, 1, LA.SLIP_STRESS),
        hit=(x == NM.X_TGT).astype(np.float64),
    )


def day_hit_vec(tr, days):
    """Per-day hit sum and trade count over `days`."""
    if len(tr['dm']) and not bool(np.isin(tr['dm'], days).all()):
        sys.exit('trade outside day list: refused')
    return LA.day_vec(pd.DataFrame(dict(date=tr['dm'], net=tr['hit'])), days)


def boot_revisit_plain_p(sa, ca, sb, cb, reps=LA.REPS, seed=SEED):
    """One-sided day-block bootstrap p for revisit_rate(A) - revisit_rate(B) > 0."""
    return SFC.boot_diff_p(sa, ca, sb, cb, reps=reps, seed=seed)


def boot_revisit_matched_p(sa, ca, ua_t, sb_t, cb_t, reps=LA.REPS, seed=SEED):
    """One-sided day-block bootstrap p for d-matched revisit-rate difference > 0 (3 terciles).
    Days are resampled once per draw for both arms and tercile weights."""
    return SFC.boot_matched_p(sa, ca, ua_t, sb_t, cb_t, reps=reps, seed=seed)


def tercile_arrays(tr, days, K=3):
    """[K, len(days)] hit sums, trade counts per tercile."""
    pos = np.searchsorted(days, tr['dm'])
    s_t = np.stack([np.bincount(pos[tr['tbin'] == k], weights=tr['hit'][tr['tbin'] == k], minlength=len(days)).astype(float) for k in range(K)])
    c_t = np.stack([np.bincount(pos[tr['tbin'] == k], minlength=len(days)).astype(float) for k in range(K)])
    return s_t, c_t


def arm_summary(tr, days):
    n = int(len(tr['dm']))
    if not n:
        return dict(n=0, revisit_rate=None, time_exit_share=None, mean_net_base=None, mean_net_stress=None, p_net_gt0=1.0)
    s_net, c_net = SFC.day_vec(tr, days)
    return dict(
        n=n,
        revisit_rate=float(tr['hit'].mean()),
        time_exit_share=float((tr['x'] == NM.X_TIME).mean()),
        stop_share=float((tr['x'] == NM.X_STOP).mean()),
        mean_net_base=float(tr['net'].mean()),
        mean_net_stress=float(tr['net7'].mean()),
        p_net_gt0=float(LA.boot_p(s_net, c_net, 1, reps=LA.REPS)),
    )


def eval_pair(tr_u, tr_f, days, mid, reps=LA.REPS):
    """Evaluate UNFINISHED vs FINISHED pair: plain diff, d-matched diff, max p, halves, terciles, by year."""
    su, cu = day_hit_vec(tr_u, days)
    sf, cf = day_hit_vec(tr_f, days)
    p_plain, diff_plain = boot_revisit_plain_p(su, cu, sf, cf, reps=reps) if len(tr_u['dm']) and len(tr_f['dm']) else (1.0, float('nan'))

    _, ua_t = tercile_arrays(tr_u, days, 3)
    sb_t, cb_t = tercile_arrays(tr_f, days, 3)
    # Check all terciles with U trades have F trades
    w_u = np.array([(tr_u['tbin'] == k).mean() if len(tr_u['dm']) else 0.0 for k in range(3)])
    can_match = len(tr_u['dm']) > 0 and len(tr_f['dm']) > 0 and all((tr_f['tbin'] == k).any() for k in range(3) if w_u[k] > 0)
    if can_match:
        p_match, diff_match = boot_revisit_matched_p(su, cu, ua_t, sb_t, cb_t, reps=reps)
    else:
        p_match, diff_match = 1.0, float('nan')

    p_counted = max(float(p_plain), float(p_match))

    # Halves
    def half_diff(mask_u, mask_f):
        if not mask_u.any() or not mask_f.any():
            return None
        return float(tr_u['hit'][mask_u].mean() - tr_f['hit'][mask_f].mean())

    hu1 = tr_u['dm'] <= mid
    hf1 = tr_f['dm'] <= mid
    halves = [half_diff(hu1, hf1), half_diff(~hu1, ~hf1)]
    both_halves_pos = all(h is not None and h > 0 for h in halves)

    # Tercile breakdown
    tercile_rows = []
    for k in range(3):
        mu = tr_u['tbin'] == k
        mf = tr_f['tbin'] == k
        ru = float(tr_u['hit'][mu].mean()) if mu.any() else None
        rf = float(tr_f['hit'][mf].mean()) if mf.any() else None
        tercile_rows.append(dict(bin=k, n_unf=int(mu.sum()), n_fin=int(mf.sum()),
                                 w_unf=float(w_u[k]), rev_unf=ru, rev_fin=rf,
                                 diff=(ru - rf) if (ru is not None and rf is not None) else None))

    # By year
    yu = SFC.years_of(tr_u['dm']) if len(tr_u['dm']) else np.array([], int)
    yf = SFC.years_of(tr_f['dm']) if len(tr_f['dm']) else np.array([], int)
    by_year = {}
    for y in sorted(set(yu.tolist()) | set(yf.tolist())):
        mu = yu == y
        mf = yf == y
        ru = float(tr_u['hit'][mu].mean()) if mu.any() else None
        rf = float(tr_f['hit'][mf].mean()) if mf.any() else None
        by_year[int(y)] = dict(
            n_unf=int(mu.sum()), n_fin=int(mf.sum()),
            rev_unf=ru, rev_fin=rf,
            net_unf=float(tr_u['net'][mu].mean()) if mu.any() else None,
            net_fin=float(tr_f['net'][mf].mean()) if mf.any() else None,
        )

    return dict(
        arm_unf=arm_summary(tr_u, days),
        arm_fin=arm_summary(tr_f, days),
        diff_plain=float(diff_plain),
        p_plain=float(p_plain),
        diff_matched=float(diff_match),
        p_matched=float(p_match),
        p_counted=float(p_counted),
        halves=halves,
        both_halves_pos=both_halves_pos,
        terciles=tercile_rows,
        by_year=by_year,
    )


def compute_verdict(counted_res, dry_sessions):
    """Verdict string using the prereg's exact verdict words."""
    holm_pass_ids = [tid for tid in TEST_IDS
                     if counted_res[tid]['holm_p'] < HOLM_ALPHA and counted_res[tid]['both_halves_pos']]
    if not holm_pass_ids:
        any_up = any(dry_sessions[s]['power']['underpowered'] for s in ('RTH', 'GLOBEX'))
        all_up = all(dry_sessions[s]['power']['underpowered'] for s in ('RTH', 'GLOBEX'))
        if all_up:
            return 'NOT SHOWN (underpowered: both sessions are underpowered; no verdict on the idea).'
        note = ' (one session underpowered)' if any_up else ''
        return f'NOT SHOWN: no revisit gap passes Holm 0.10 with both halves positive{note}.'
    tradeable_ids = [
        tid for tid in holm_pass_ids
        if counted_res[tid]['arm_unf']['mean_net_base'] is not None
        and counted_res[tid]['arm_unf']['mean_net_base'] > 0
        and counted_res[tid]['arm_unf']['p_net_gt0'] < HOLM_ALPHA
    ]
    if tradeable_ids:
        return (f'TRADEABLE LEAD: {tradeable_ids} pass Holm 0.10 with both halves positive and '
                f'UNFINISHED net > $0 after $4 (p < 0.10). Earns one look on 2021-01..2025-05-16 with user go.')
    return (f'MECHANISM SHOWN: {holm_pass_ids} pass Holm 0.10 with both halves positive, '
            f'but revisit gap is too small to pay $4 after costs (not tradeable on its own).')


def run_stage(argv=()):
    rerun = SFC.parse_run_args(list(argv))
    os.makedirs(OUTD, exist_ok=True)
    SFC.look_plan(OUTD, rerun)

    t0 = time.time()
    B5 = NM.bars_500v()
    guard_window_ord(B5['dm'])
    ext = build_or_load_extremes(B5)
    days = np.unique(B5['dm'])
    mid = days[len(days) // 2]

    ev, drop_stats = build_events(
        B5['dm'], B5['sec_end'], B5['h'], B5['l'], B5['c'],
        ext['hi_bid'].to_numpy(float), ext['hi_ask'].to_numpy(float),
        ext['lo_bid'].to_numpy(float), ext['lo_ask'].to_numpy(float),
    )
    # Assign pooled d-terciles per session before outcomes
    tbin = np.zeros(len(ev['dm']), np.int64)
    dry_sessions = {}
    for sid, sname in ((SESS_RTH, 'RTH'), (SESS_GLOBEX, 'GLOBEX')):
        m = ev['sess'] == sid
        edges = d_tercile_edges(ev['d'][m])
        tbin[m] = assign_terciles(ev['d'][m], edges)
        dry_sessions[sname] = dict(power=power_stats(ev['dm'][m], ev['unf'][m], len(days)), drop_lt_8t=drop_stats[sname])
    ev['tbin'] = tbin

    # Resolve look BEFORE reading any outcomes
    look, how = SFC.resolve_look(OUTD, rerun, logger=lambda n, lbl, win: log_look(n, lbl, win),
                                 window=f'{FIRST_DATE}..{LAST_DATE} NQ explore')
    print(f'look {look} ({how}' + (f': {rerun}' if rerun else '') + ')', flush=True)

    hend = compute_hend(B5, ev['tp1'])
    R, nofile = walk_events(ev, hend)

    counted = {}
    reported = {}
    for tid, sid, sname in (('U_RTH', SESS_RTH, 'RTH'), ('U_GLOBEX', SESS_GLOBEX, 'GLOBEX')):
        ms = ev['sess'] == sid
        tr_u = take_trades(ev, R, ms & ev['unf'])
        tr_f = take_trades(ev, R, ms & ~ev['unf'])
        res = eval_pair(tr_u, tr_f, days, mid)
        res['underpowered'] = dry_sessions[sname]['power']['underpowered']
        res['underpowered_reasons'] = dry_sessions[sname]['power']['underpowered_reasons']
        counted[tid] = res

        # Reported, not counted
        tr_u5 = take_trades(ev, R, ms & ev['unf5'])
        tr_f5 = take_trades(ev, R, ms & ~ev['unf5'])
        tr_uh = take_trades(ev, R, ms & ev['unf'] & (ev['side'] == 1))
        tr_fh = take_trades(ev, R, ms & ~ev['unf'] & (ev['side'] == 1))
        tr_ul = take_trades(ev, R, ms & ev['unf'] & (ev['side'] == -1))
        tr_fl = take_trades(ev, R, ms & ~ev['unf'] & (ev['side'] == -1))
        reported[sname] = dict(
            thresh5=eval_pair(tr_u5, tr_f5, days, mid),
            highs_only=eval_pair(tr_uh, tr_fh, days, mid),
            lows_only=eval_pair(tr_ul, tr_fl, days, mid),
        )

    adj = V.holm([counted[tid]['p_counted'] for tid in TEST_IDS])
    for tid, a in zip(TEST_IDS, adj):
        counted[tid]['holm_p'] = float(a)

    verdict_str = compute_verdict(counted, dry_sessions)
    out = dict(
        look=look,
        look_kind=how,
        rerun_label=rerun,
        family=FAMILY,
        window=f'{FIRST_DATE}..{LAST_DATE}',
        nofile_events=int(nofile),
        counted=counted,
        reported_not_counted=reported,
        verdict=verdict_str,
    )
    with open(RESULT_JSON, 'w') as f:
        json.dump(out, f, indent=1, default=float)
    SFC.close_look(OUTD)
    print(verdict_str)
    print(f'done {time.time() - t0:.1f}s -> {RESULT_JSON}')


# ------------------------------------------------------------------ 6. Selftest (synthetic only, no market data)
def brute_walk_one(ts, px, e, hend, tgt, stop, lat, side):
    """Independent pure-Python brute-force reference for walk_one_tick_level."""
    i0 = None
    for idx, t in enumerate(ts):
        if t >= e + lat:
            i0 = idx
            break
    if i0 is None or ts[i0] >= hend:
        return 0.0, -1.0, NM.X_NONE
    en = px[i0]
    if (side == 1 and en <= stop) or (side == -1 and en >= stop):
        return 0.0, float(ts[i0]), NM.X_STOP
    if (side == 1 and en >= tgt) or (side == -1 and en <= tgt):
        return 0.0, float(ts[i0]), NM.X_TGT
    last = i0
    for i in range(i0 + 1, len(ts)):
        if ts[i] > hend:
            break
        p = px[i]
        if (side == 1 and p <= stop) or (side == -1 and p >= stop):
            return float(side * (p - en)), float(ts[i]), NM.X_STOP
        if (side == 1 and p >= tgt) or (side == -1 and p <= tgt):
            return float(side * (tgt - en)), float(ts[i]), NM.X_TGT
        last = i
    return float(side * (px[last] - en)), float(ts[last]), NM.X_TIME


def selftest():
    res = []

    def chk(name, ok):
        res.append(bool(ok))
        print(('PASS ' if ok else 'FAIL ') + name)

    # 1. Data window guard
    def refuses_date(d):
        try:
            guard_window_ord(np.array([NM.day_ord(d)]))
            return False
        except SystemExit:
            return True
    chk('guard: refuses < 2016-10-03 and > 2020-12-31, accepts boundaries',
        refuses_date('2016-10-02') and refuses_date('2021-01-01') and not refuses_date('2016-10-03') and not refuses_date('2020-12-31'))

    # 2. Bid/ask-at-extreme extraction on hand-made ticks (unfinished, finished, no-side, split trade)
    # Bar 0 (500 vol): 300 @ 100 (ask), 100 @ 101 (ask), 50 @ 101 (bid), 50 @ 100.5 (no-side) -> hi=101 (ask=100, bid=50 -> UNFINISHED), lo=100 (ask=300, bid=0 -> FINISHED), noside=50
    # Bar 1 (500 vol): split trade 300 @ 99 (bid) where 100 finishes bar 1? Let's make bar 0 exact 500, and bar 1 have a split trade of 600 @ 102 (ask) -> 500 in bar 1, 100 in bar 2!
    ts_m = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    px_m = np.array([100.0, 101.0, 101.0, 100.5, 102.0, 99.0])
    sz_m = np.array([300.0, 100.0, 50.0, 50.0, 600.0, 400.0])
    sd_m = np.array([1.0, 1.0, -1.0, 0.0, 1.0, -1.0])
    se, hi, lo, hb, ha, lb, la, ns = extract_bar_extremes(ts_m, px_m, sz_m, sd_m, 500.0)
    chk('extreme extraction: bar 0 unfinished high (bid 50, ask 100), finished low (bid 0, ask 300), no-side 50; split 600-lot fills bar 1 (500 ask @ 102) and opens bar 2 (100 ask @ 102, 400 bid @ 99)',
        len(se) == 3 and hb[0] == 50.0 and ha[0] == 100.0 and lb[0] == 0.0 and la[0] == 300.0 and ns[0] == 50.0
        and hi[1] == 102.0 and ha[1] == 500.0 and hb[1] == 0.0 and hi[2] == 102.0 and ha[2] == 100.0 and lo[2] == 99.0 and lb[2] == 400.0)

    # 3. Event rule: 20-bar strict high, next bar lower, session boundary, 8-tick floor
    n_b = 50
    dm_b = np.full(n_b, NM.day_ord('2018-01-02'), np.int32)
    se_b = np.full(n_b, RTH_A + 60.0) + np.arange(n_b) * 60.0
    h_b = np.full(n_b, 100.0)
    l_b = np.full(n_b, 95.0)
    c_b = np.full(n_b, 97.0)
    hb_b = np.zeros(n_b)
    ha_b = np.zeros(n_b)
    lb_b = np.zeros(n_b)
    la_b = np.zeros(n_b)
    # Bar 10: < 20 prior bars -> NOT a swing
    h_b[10] = 110.0
    # Bar 25: 20 prior bars all <= 100 except bar 10 (15 bars ago! Wait: 25-20=5..24 includes bar 10). Let's make bar 10 = 105 and bar 35 = 110!
    h_b[35] = 110.0; hb_b[35] = 3.0; ha_b[35] = 2.0  # UNFINISHED (threshold 0), NOT UNFINISHED_5
    # Bar 36 is t+1: h=109 < 110, c=105 -> d = (110 + 0.25) - 105 = 5.25 >= 2.0 -> KEPT
    h_b[36] = 109.0; c_b[36] = 105.0
    # Bar 40: tie with bar 35 (h=110) -> NOT strict high
    h_b[40] = 110.0; h_b[41] = 108.0
    # Bar 45: h=112, bar 46 h=111, c=111 -> d = 112.25 - 111 = 1.25 < 2.0 -> DROPPED by 8-tick floor
    h_b[45] = 112.0; h_b[46] = 111.0; c_b[46] = 111.0
    ev_s, ds_s = build_events(dm_b, se_b, h_b, l_b, c_b, hb_b, ha_b, lb_b, la_b)
    chk('event rule: 20-bar strict high + next bar lower + 8-tick floor (bar 35 kept, bar 10 too early, bar 40 tie, bar 45 dropped < 8 ticks)',
        len(ev_s['t']) == 1 and int(ev_s['t'][0]) == 35 and bool(ev_s['unf'][0]) and not bool(ev_s['unf5'][0])
        and ds_s['RTH']['total_raw'] == 2 and ds_s['RTH']['dropped_lt_8t'] == 1)

    # Session boundary: >= 15:45 ET excluded
    se_b2 = se_b.copy()
    se_b2[36] = RTH_B
    ev_s2, _ = build_events(dm_b, se_b2, h_b, l_b, c_b, hb_b, ha_b, lb_b, la_b)
    chk('session boundary: bar t+1 at 15:45 ET is excluded', len(ev_s2['t']) == 0)

    # 4. Causality probe: mutating bars after t+1 leaves event, label, d, entry unchanged
    h_mut = h_b.copy(); l_mut = l_b.copy(); c_mut = c_b.copy(); hb_mut = hb_b.copy()
    h_mut[37:] += 50.0; l_mut[37:] -= 50.0; c_mut[37:] += 20.0; hb_mut[37:] = 999.0
    ev_m, _ = build_events(dm_b, se_b, h_mut, l_mut, c_mut, hb_mut, ha_b, lb_b, la_b)
    ev_m35 = {k: v[ev_m['t'] == 35] for k, v in ev_m.items()}
    ev_s35 = {k: v[ev_s['t'] == 35] for k, v in ev_s.items()}
    chk('causality: mutating every bar after t+1=36 leaves bar 35 event, label, d, and entry time identical',
        all(np.array_equal(ev_m35[k], ev_s35[k]) for k in ('dm', 't', 'tp1', 'sec_end', 'side', 'tgt', 'stop', 'd', 'unf')))

    # 5. Walk against brute force (target first, stop first, same-tick tie, time exit, already-through stop)
    ts_w = np.array([1.0, 3.0, 5.0, 7.0, 9.0, 12.0])
    # Target first
    chk('walk: target first', walk_one_tick_level(ts_w, np.array([100., 100., 106., 90., 100., 100.]), 0.0, 10.0, 105.0, 95.0, 2.0, 1) == (5.0, 5.0, NM.X_TGT))
    # Stop first
    chk('walk: stop first', walk_one_tick_level(ts_w, np.array([100., 100., 94., 106., 100., 100.]), 0.0, 10.0, 105.0, 95.0, 2.0, 1) == (-6.0, 5.0, NM.X_STOP))
    # Same-tick tie (stop == tgt == 100, tick at 100 -> stop wins)
    chk('walk: same-tick tie -> stop', walk_one_tick_level(ts_w, np.array([100., 100., 100., 100., 100., 100.]), 0.0, 10.0, 100.0, 100.0, 2.0, 1)[2] == NM.X_STOP)
    # Time exit
    chk('walk: time exit', walk_one_tick_level(ts_w, np.array([100., 100., 101., 102., 103., 120.]), 0.0, 10.0, 110.0, 90.0, 2.0, 1) == (3.0, 9.0, NM.X_TIME))
    # Already-through stop fills at market (en=94 <= stop=95 -> 0.0, ts=3.0, X_STOP)
    chk('walk: already-through stop fills at market', walk_one_tick_level(ts_w, np.array([100., 94., 110., 110., 110., 110.]), 0.0, 10.0, 105.0, 95.0, 2.0, 1) == (0.0, 3.0, NM.X_STOP))

    rng = np.random.default_rng(7)
    agree = True
    for _ in range(300):
        t_ = np.sort(rng.uniform(0.0, 100.0, 120))
        p_ = 100.0 + np.cumsum(rng.normal(0.0, 1.5, 120))
        e_ = float(rng.uniform(0.0, 40.0))
        hend_ = float(rng.uniform(45.0, 95.0))
        sd_ = int(rng.choice([-1, 1]))
        d_ = float(rng.uniform(2.0, 8.0))
        ref_p = p_[0]
        tgt_ = ref_p + sd_ * d_
        stop_ = ref_p - sd_ * d_
        agree &= walk_one_tick_level(t_, p_, e_, hend_, tgt_, stop_, 2.0, sd_) == brute_walk_one(t_, p_, e_, hend_, tgt_, stop_, 2.0, sd_)
    chk('walk: matches independent brute-force loop on 300 random tick paths', agree)

    # 6. Planted effect & Null calibration (cv-120)
    nd = 250
    days_s = np.arange(nd, dtype=np.int32)
    per = 10
    rng_p = np.random.default_rng(42)
    dm_p = np.repeat(days_s, per)
    unf_p = rng_p.random(nd * per) < 0.4
    p_hit = np.where(unf_p, 0.62, 0.45)
    hit_p = (rng_p.random(nd * per) < p_hit).astype(float)
    tr_pu = dict(dm=dm_p[unf_p], hit=hit_p[unf_p], tbin=np.zeros(int(unf_p.sum()), np.int64),
                 x=np.where(hit_p[unf_p] == 1, NM.X_TGT, NM.X_STOP), net=np.where(hit_p[unf_p] == 1, 6.0, -14.0), net7=np.zeros(int(unf_p.sum())))
    tr_pf = dict(dm=dm_p[~unf_p], hit=hit_p[~unf_p], tbin=np.zeros(int((~unf_p).sum()), np.int64),
                 x=np.where(hit_p[~unf_p] == 1, NM.X_TGT, NM.X_STOP), net=np.where(hit_p[~unf_p] == 1, 6.0, -14.0), net7=np.zeros(int((~unf_p).sum())))
    ep_res = eval_pair(tr_pu, tr_pf, days_s, nd // 2, reps=500)
    chk(f'planted effect detected: diff={ep_res["diff_plain"]:+.3f}, p_counted={ep_res["p_counted"]:.4f} < 0.05',
        ep_res['diff_plain'] > 0.10 and ep_res['p_counted'] < 0.05)

    n_null = 60
    alpha_n = 0.05
    fp = 0
    for k in range(n_null):
        rk = np.random.default_rng([20261210, k])
        uk = rk.random(nd * per) < 0.4
        hk = (rk.random(nd * per) < 0.50).astype(float)
        su_, cu_ = LA.day_vec(pd.DataFrame(dict(date=dm_p[uk], net=hk[uk])), days_s)
        sf_, cf_ = LA.day_vec(pd.DataFrame(dict(date=dm_p[~uk], net=hk[~uk])), days_s)
        pk, _ = boot_revisit_plain_p(su_, cu_, sf_, cf_, reps=500, seed=k)
        fp += int(pk < alpha_n)
    bound = int(binom.ppf(0.999, n_null, alpha_n))
    chk(f'null calibration (cv-120): {fp}/{n_null} false positives at alpha={alpha_n} <= binomial 99.9% bound {bound}', fp <= bound)

    # 7. d-matched reweighting on a planted geometry gap
    # Inside each tercile k=0,1,2: both UNFINISHED and FINISHED have identical revisit rates (0.35, 0.50, 0.65),
    # but UNFINISHED has 70% in tercile 2 and 10% in tercile 0, while FINISHED has 10% in tercile 2 and 70% in tercile 0.
    rng_g = np.random.default_rng(99)
    n_g = 3000
    dm_g = np.repeat(days_s, n_g // nd)
    unf_g = rng_g.random(n_g) < 0.5
    tb_g = np.where(unf_g, rng_g.choice([0, 1, 2], n_g, p=[0.10, 0.20, 0.70]),
                    rng_g.choice([0, 1, 2], n_g, p=[0.70, 0.20, 0.10]))
    rate_by_t = np.array([0.35, 0.50, 0.65])
    hit_g = (rng_g.random(n_g) < rate_by_t[tb_g]).astype(float)
    tr_gu = dict(dm=dm_g[unf_g], hit=hit_g[unf_g], tbin=tb_g[unf_g],
                 x=np.where(hit_g[unf_g] == 1, NM.X_TGT, NM.X_STOP), net=np.zeros(int(unf_g.sum())), net7=np.zeros(int(unf_g.sum())))
    tr_gf = dict(dm=dm_g[~unf_g], hit=hit_g[~unf_g], tbin=tb_g[~unf_g],
                 x=np.where(hit_g[~unf_g] == 1, NM.X_TGT, NM.X_STOP), net=np.zeros(int((~unf_g).sum())), net7=np.zeros(int((~unf_g).sum())))
    gm_res = eval_pair(tr_gu, tr_gf, days_s, nd // 2, reps=500)
    chk(f'd-matched reweighting defeats geometry gap: plain diff={gm_res["diff_plain"]:+.3f} (p={gm_res["p_plain"]:.4f}), '
        f'matched diff={gm_res["diff_matched"]:+.3f} (p={gm_res["p_matched"]:.4f}), counted p={gm_res["p_counted"]:.4f}',
        gm_res['p_plain'] < 0.01 and abs(gm_res['diff_matched']) < 0.04 and gm_res['p_counted'] > 0.10)

    # 8. Argument refusal
    bad_args = [['foo'], ['selftest', 'extra'], ['dry', 'extra'], ['run', '--bad'], ['run', '--rerun-look']]
    refused = True
    for ba in bad_args:
        try:
            dispatch(ba, dry_run_only=True)
            refused = False
        except SystemExit:
            pass
    chk('argument refusal: unknown stage / extra args / bad run flags refused', refused)

    n_pass = sum(res)
    print(f'SELFTEST {n_pass}/{len(res)} PASSED')
    if n_pass != len(res):
        sys.exit(1)


USAGE = 'usage: footprint_unfinished.py <selftest | dry | run [--rerun-look <label>]>'


def dispatch(argv, dry_run_only=False):
    if not argv:
        sys.exit(USAGE)
    stage = argv[0]
    rest = argv[1:]
    if stage == 'selftest':
        if rest:
            sys.exit(USAGE)
        if not dry_run_only:
            selftest()
    elif stage == 'dry':
        if rest:
            sys.exit(USAGE)
        if not dry_run_only:
            dry()
    elif stage == 'run':
        SFC.parse_run_args(rest)
        if not dry_run_only:
            run_stage(rest)
    else:
        sys.exit(USAGE)


if __name__ == '__main__':
    dispatch(sys.argv[1:])
