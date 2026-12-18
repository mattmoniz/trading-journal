"""Market Depth Walls v2 (design: docs/DEPTH_ABSORPTION_LINES_EXPLORE_20261216.md, look 1685).
Fixes four structural bugs in flash_lines.py (0.1s chatter splitting, side-blindness, saw-through approach counting,
fixed thresholds contradicting 12-16 cases) and adds volume-clock windows (A5), SCID trade-tape absorption vs pulling (A6),
Setup A (defended wall) vs Setup B (swept & reclaimed wall) split, ES->NQ confluence, and A4 sequence exit management.
Explore only (<= 2026-10-30) + 2026-12-16 parity check. Nov-Dec held-back untouched.
"""
import glob
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stat_model'))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
import flash_lines_brackets as FLB  # noqa: E402
from book_signatures import EXPLORE_END  # noqa: E402
from ingest_scid import open_records  # noqa: E402

OUT = os.path.join(M.ROOT, 'scratch', 'tape_state', 'depth_walls_v2')
SCID_DIRS = ['/mnt/c/SierraChart-DTC/Data', '/mnt/c/SierraChart/Data']
CFG = {
    'NQ': dict(tick=0.25, usd=2.0, cost=2.0, v_win=25_000, v_short=5_000, min_lots=12, end_lots=24,
               f5_floor=4.0, min_away=12, rnd=(100.0, 50.0), contracts=('NQU26', 'NQZ26', 'NQH27')),
    'ES': dict(tick=0.25, usd=5.0, cost=4.5, v_win=60_000, v_short=12_000, min_lots=40, end_lots=80,
               f5_floor=1.5, min_away=6, rnd=(50.0, 25.0), contracts=('ESU26', 'ESZ26', 'ESH27')),
}
GAP_MERGE_US = 2_000_000   # merge <= 2.0 s chatter gaps at same (side, X)
MIN_DUR_S = 0.5            # drop sub-0.5s single-blip chatter


def load_scid_day(root, sec, mid_arr):
    """Find the contract .scid whose trades around mid-day match mid_arr within 40 ticks; return arrays."""
    tick = CFG[root]['tick']
    t0_us = int(sec[0] - 120) * 1_000_000
    t1_us = int(sec[-1] + 120) * 1_000_000
    mi = len(sec) // 2
    ref_s = int(sec[mi]); ref_px = float(mid_arr[mi])
    best = None
    for sym in CFG[root]['contracts']:
        paths = [os.path.join(d, f'{sym}.scid') for d in SCID_DIRS if os.path.exists(os.path.join(d, f'{sym}.scid'))]
        if not paths:
            continue
        path = max(paths, key=os.path.getsize)
        rec, _ = open_records(path)
        dt = rec['dt']
        i0 = int(np.searchsorted(dt, t0_us))
        i1 = int(np.searchsorted(dt, t1_us))
        if i1 - i0 < 100:
            continue
        sl = rec[i0:i1]
        tr = (sl['o'] == 0.0) & (sl['c'] != 0.0)
        if tr.sum() < 100:
            continue
        tr_us = sl['dt'][tr].astype(np.int64)
        px = np.rint(sl['c'][tr].astype(np.float64) / tick).astype(np.int64)
        # Match contract at the exact mid-day timestamp (immune to time-vs-volume weighting on big trend days)
        k0 = int(np.searchsorted(tr_us, (ref_s - 60) * 1_000_000))
        k1 = int(np.searchsorted(tr_us, (ref_s + 60) * 1_000_000))
        sub_px = px[k0:k1] if k1 > k0 else px
        diff = abs(float(np.median(sub_px)) - ref_px)
        if diff <= 40 and (best is None or diff < best[0]):
            best = (diff, sym, tr_us, px,
                    sl['tv'][tr].astype(np.int64), sl['bv'][tr].astype(np.int64), sl['av'][tr].astype(np.int64))
    if best is None:
        return None
    _, sym, tr_us, tr_px, tr_tv, tr_bv, tr_av = best
    return sym, tr_us, tr_px, tr_tv, tr_bv, tr_av


@njit(cache=True)
def _merge_showings(side, X, t0, t1, pk100, lots, gap_us):
    """Input MUST be sorted by (side, X, t0). Merge consecutive same-(side,X) rows with gap <= gap_us."""
    n = len(side)
    out = np.empty((n, 7), np.int64)  # side, X, t0, t1, pk100, peak_lots, n_raw
    k = 0
    if n == 0:
        return out[:0]
    cs, cx, ct0, ct1, cpk, clt, cn = side[0], X[0], t0[0], t1[0], pk100[0], lots[0], 1
    for i in range(1, n):
        if side[i] == cs and X[i] == cx and t0[i] - ct1 <= gap_us:
            if t1[i] > ct1: ct1 = t1[i]
            if pk100[i] > cpk: cpk = pk100[i]
            if lots[i] > clt: clt = lots[i]
            cn += 1
        else:
            out[k, 0] = cs; out[k, 1] = cx; out[k, 2] = ct0; out[k, 3] = ct1
            out[k, 4] = cpk; out[k, 5] = clt; out[k, 6] = cn; k += 1
            cs, cx, ct0, ct1, cpk, clt, cn = side[i], X[i], t0[i], t1[i], pk100[i], lots[i], 1
    out[k, 0] = cs; out[k, 1] = cx; out[k, 2] = ct0; out[k, 3] = ct1
    out[k, 4] = cpk; out[k, 5] = clt; out[k, 6] = cn; k += 1
    return out[:k]


@njit(cache=True)
def _detect_setups(sec, bb0, ba0, bb_lo, ba_hi, mid, f5_tk, v_start_sec, p, min_away):
    """Detect Setup A (defended wall hold/turn) and Setup B (swept wall & reclaim) for price p (ticks).
    Returns array rows: [setup_type (1=A, 2=B), i_touch, i_entry, sg (+1 long / -1 short),
                         prior_broken (0/1), clean_appr, max_thru_tk_x10].
    """
    n = len(sec)
    out = np.empty((2048, 7), np.int64)
    nout = 0
    state = 0  # 1: below p (resistance/short), -1: above p (support/long)
    last_brk_dn = -1_000_000_000   # last sec price broke > 0.35*F5 below p (support broken)
    last_brk_up = -1_000_000_000   # last sec price broke > 0.35*F5 above p (resistance broken)
    holds_long = np.empty(1024, np.int64); nhl = 0
    holds_short = np.empty(1024, np.int64); nhs = 0

    for i in range(n):
        f5 = f5_tk[i]
        away = max(float(min_away), 0.25 * f5)
        near = max(2.0, 0.08 * f5)
        brk_thr = 0.35 * f5

        # Track genuine breaks of p
        if p - bb_lo[i] > brk_thr:
            last_brk_dn = sec[i]
        if ba_hi[i] - p > brk_thr:
            last_brk_up = sec[i]

        triggered = False
        sg = 0
        if state == 1 and ba_hi[i] >= p - near:
            sg = -1; state = 0; triggered = True
        elif state == -1 and bb_lo[i] <= p + near:
            sg = 1; state = 0; triggered = True

        if triggered:
            vs = v_start_sec[i]
            # Was p already broken THROUGH onto the wrong side inside the volume window?
            prior_brk = 1 if ((sg == 1 and last_brk_dn >= vs) or (sg == -1 and last_brk_up >= vs)) else 0
            # Count prior clean same-side holds inside volume window
            ca = 1
            if sg == 1:
                for h_ in range(nhl - 1, -1, -1):
                    if holds_long[h_] >= vs: ca += 1
                    else: break
            else:
                for h_ in range(nhs - 1, -1, -1):
                    if holds_short[h_] >= vs: ca += 1
                    else: break

            a_thru = 0.15 * f5
            a_bow = 0.15 * f5
            b_min = 0.10 * f5
            b_max = 0.45 * f5
            b_rec = max(2.0, 0.05 * f5)

            max_thru = 0.0
            swept_at = -1
            rec_start = -1
            emitted_a = False
            emitted_b = False

            for j in range(i, n):
                dt_s = sec[j] - sec[i]
                if dt_s > 90:
                    break
                td = (p - bb_lo[j]) if sg == 1 else (ba_hi[j] - p)
                if td > max_thru:
                    max_thru = td
                dm = sg * (mid[j] - p)

                # Setup A: never breached > 0.15*F5, turns back >= 0.15*F5 within 90 s
                if not emitted_a and j > i and max_thru <= a_thru and dm >= a_bow:
                    if nout < 2048:
                        out[nout, 0] = 1; out[nout, 1] = i; out[nout, 2] = j; out[nout, 3] = sg
                        out[nout, 4] = prior_brk; out[nout, 5] = ca; out[nout, 6] = int(max_thru * 10)
                        nout += 1
                    emitted_a = True
                    if sg == 1 and nhl < 1024: holds_long[nhl] = sec[i]; nhl += 1
                    elif sg == -1 and nhs < 1024: holds_short[nhs] = sec[i]; nhs += 1
                    break

                # Setup B: swept >= 0.10*F5 through p (<= 0.45*F5), then reclaims >= b_rec and holds 1 s within 30 s of sweep
                if swept_at < 0 and td >= b_min:
                    swept_at = sec[j]
                if swept_at >= 0:
                    if max_thru > b_max or (sec[j] - swept_at) > 30:
                        break
                    if dm >= b_rec:
                        if rec_start < 0:
                            rec_start = sec[j]
                        elif sec[j] - rec_start >= 1:
                            if nout < 2048:
                                out[nout, 0] = 2; out[nout, 1] = i; out[nout, 2] = j; out[nout, 3] = sg
                                out[nout, 4] = prior_brk; out[nout, 5] = ca; out[nout, 6] = int(max_thru * 10)
                                nout += 1
                            emitted_b = True
                            break
                    else:
                        rec_start = -1
                elif max_thru > a_thru and swept_at < 0:
                    # breached > a_thru without setting swept_at impossible since b_min < a_thru
                    break

        if ba0[i] <= p - away:
            state = 1
        elif bb0[i] >= p + away:
            state = -1

    return out[:nout]


@njit(cache=True)
def _eval_brackets(j0, sg, p, f5, max_thru, bb0, ba0, bb_lo, ba_hi, mid, sec,
                   w_side, w_x, w_t0, w_t1, w_lots, min_lots, end_lots):
    """Evaluate outcomes from entry at j = j0 + 1 (ask + 1 long / bid - 1 short):
    Returns (dir60, dir300, dir900, fp05, fp10, br15, br20, seq15, seq20, risk_tk) in ticks.
    """
    n = len(mid)
    j = j0 + 1
    if j >= n - 1:
        return np.nan, np.nan, np.nan, -1.0, -1.0, np.nan, np.nan, np.nan, np.nan, np.nan
    s0 = sec[j]
    x0 = (ba0[j] + 1.0) if sg == 1 else (bb0[j] - 1.0)

    # Direction at 60 / 300 / 900 s
    d60 = np.nan; d300 = np.nan; d900 = np.nan
    k60 = np.searchsorted(sec, s0 + 60, side='right') - 1
    k300 = np.searchsorted(sec, s0 + 300, side='right') - 1
    k900 = np.searchsorted(sec, s0 + 900, side='right') - 1
    if s0 + 60 <= sec[n - 1]: d60 = sg * (mid[k60] - mid[j])
    if s0 + 300 <= sec[n - 1]: d300 = sg * (mid[k300] - mid[j])
    if s0 + 900 <= sec[n - 1]: d900 = sg * (mid[k900] - mid[j])

    # First-passage symmetric +/- 0.5*F5 and +/- 1.0*F5 within 30 min
    fp05 = 0.0; fp10 = 0.0; f05_done = False; f10_done = False
    h05 = 0.5 * f5; h10 = 1.0 * f5
    for k in range(j + 1, n):
        if sec[k] - s0 > 1800: break
        dm = sg * (mid[k] - mid[j])
        if not f05_done:
            if dm >= h05: fp05 = 1.0; f05_done = True
            elif dm <= -h05: fp05 = -1.0; f05_done = True
        if not f10_done:
            if dm >= h10: fp10 = 1.0; f10_done = True
            elif dm <= -h10: fp10 = -1.0; f10_done = True
        if f05_done and f10_done: break

    # Structural stop: beyond max(0.35*F5 past line, overshoot + 0.15*F5)
    sp_dist = max(0.35 * f5, max_thru + 0.15 * f5)
    sp0 = p - sg * sp_dist
    risk = sg * (x0 - sp0)
    if risk < 4.0:
        risk = 4.0
        sp0 = x0 - sg * risk
    tg15 = x0 + sg * 1.5 * risk
    tg20 = x0 + sg * 2.0 * risk

    # Plain brackets (BR15, BR20)
    br15 = np.nan; br20 = np.nan
    for k in range(j + 1, n):
        if sec[k] - s0 > 1800:
            mtm = sg * (mid[k - 1] - x0)
            if np.isnan(br15): br15 = mtm
            if np.isnan(br20): br20 = mtm
            break
        if sg == 1:
            if bb_lo[k] <= sp0:
                loss = (sp0 - 1.0) - x0
                if np.isnan(br15): br15 = loss
                if np.isnan(br20): br20 = loss
                break
            if np.isnan(br15) and ba_hi[k] - 1.0 >= tg15: br15 = tg15 - x0
            if np.isnan(br20) and ba_hi[k] - 1.0 >= tg20: br20 = tg20 - x0
        else:
            if ba_hi[k] >= sp0:
                loss = x0 - (sp0 + 1.0)
                if np.isnan(br15): br15 = loss
                if np.isnan(br20): br20 = loss
                break
            if np.isnan(br15) and bb_lo[k] + 1.0 <= tg15: br15 = x0 - tg15
            if np.isnan(br20) and bb_lo[k] + 1.0 <= tg20: br20 = x0 - tg20
        if not np.isnan(br15) and not np.isnan(br20):
            break
    if np.isnan(br15): br15 = sg * (mid[n - 1] - x0)
    if np.isnan(br20): br20 = sg * (mid[n - 1] - x0)

    # A4 Sequence-managed exits (same entries & targets, plus Middle BE trail & End opposing-wall take-profit)
    want_side = 0 if sg == 1 else 1
    opp_side = 1 - want_side
    sp_s15 = sp0; sp_s20 = sp0
    seq15 = np.nan; seq20 = np.nan
    wi = np.searchsorted(w_t0, s0)
    # Walk back slightly to include walls already live at entry
    w_start = max(0, wi - 200)
    nw = len(w_t0)
    be_armed = False
    for k in range(j + 1, n):
        sk = sec[k]
        if sk - s0 > 1800:
            mtm = sg * (mid[k - 1] - x0)
            if np.isnan(seq15): seq15 = mtm
            if np.isnan(seq20): seq20 = mtm
            break
        # Check stops/targets first
        if sg == 1:
            if np.isnan(seq15) and bb_lo[k] <= sp_s15: seq15 = (sp_s15 - 1.0) - x0
            if np.isnan(seq20) and bb_lo[k] <= sp_s20: seq20 = (sp_s20 - 1.0) - x0
            if np.isnan(seq15) and ba_hi[k] - 1.0 >= tg15: seq15 = tg15 - x0
            if np.isnan(seq20) and ba_hi[k] - 1.0 >= tg20: seq20 = tg20 - x0
        else:
            if np.isnan(seq15) and ba_hi[k] >= sp_s15: seq15 = x0 - (sp_s15 + 1.0)
            if np.isnan(seq20) and ba_hi[k] >= sp_s20: seq20 = x0 - (sp_s20 + 1.0)
            if np.isnan(seq15) and bb_lo[k] + 1.0 <= tg15: seq15 = x0 - tg15
            if np.isnan(seq20) and bb_lo[k] + 1.0 <= tg20: seq20 = x0 - tg20
        if not np.isnan(seq15) and not np.isnan(seq20):
            break

        # Advance active wall scan every 2 seconds once in profit >= 0.25*F5
        prof = sg * (mid[k] - x0)
        if prof >= 0.25 * f5 and ((k - j) % 2 == 0):
            while w_start < nw and w_t1[w_start] < sk:
                w_start += 1
            hit_end = False
            for wi2 in range(w_start, nw):
                if w_t0[wi2] > sk:
                    break
                if w_t1[wi2] < sk:
                    continue
                # Middle: same-side wall appearing behind price -> move stop to breakeven
                if not be_armed and w_side[wi2] == want_side and w_lots[wi2] >= min_lots and w_t0[wi2] > s0:
                    dist_beh = sg * (mid[k] - w_x[wi2])
                    if 0.0 <= dist_beh <= 0.5 * f5:
                        be_armed = True
                        if sg == 1:
                            if x0 > sp_s15: sp_s15 = x0
                            if x0 > sp_s20: sp_s20 = x0
                        else:
                            if x0 < sp_s15: sp_s15 = x0
                            if x0 < sp_s20: sp_s20 = x0
                # End: large opposing wall ahead of price when profit >= 0.35*F5 -> take profit
                if prof >= 0.35 * f5 and w_side[wi2] == opp_side and w_lots[wi2] >= end_lots:
                    dist_ah = sg * (w_x[wi2] - mid[k])
                    if 0.0 <= dist_ah <= 0.25 * f5:
                        hit_end = True
                        break
            if hit_end:
                ex = (bb0[k] - 1.0) - x0 if sg == 1 else x0 - (ba0[k] + 1.0)
                if np.isnan(seq15): seq15 = ex
                if np.isnan(seq20): seq20 = ex
                break

    if np.isnan(seq15): seq15 = sg * (mid[n - 1] - x0)
    if np.isnan(seq20): seq20 = sg * (mid[n - 1] - x0)
    return d60, d300, d900, fp05, fp10, br15, br20, seq15, seq20, risk


def fit_f5_series(root):
    """Causal F5 (5-min expected range in points) fitted strictly on explore minutes <= EXPLORE_END."""
    b = FLB.bar_features(root)
    X0 = b[(b.td <= pd.Timestamp(EXPLORE_END)) & (b.td >= pd.Timestamp('2026-07-10'))]
    Z = X0[['fwd5', 'fwd5_ref', 'ratio']].replace([np.inf, -np.inf], np.nan).dropna()
    Z = Z[(Z > 0).all(axis=1)]
    y = np.log(Z['fwd5'])
    A = np.c_[np.ones(len(Z)), np.log(Z['fwd5_ref']), np.log(Z['ratio'])]
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    b['F5'] = np.exp(coef[0] + coef[1] * np.log(b['fwd5_ref']) + coef[2] * np.log(b['ratio']))
    return b[['F5', 'past15', 'past15_ref', 'ratio']]


def process_day(args):
    root, d, f5_df, parity_window = args
    preloaded = None
    if isinstance(parity_window, tuple) and len(parity_window) == 4:
        p_s0, p_s1, F, S = parity_window
        parity_window = (p_s0, p_s1)
        preloaded = (F, S)
    out_path = os.path.join(OUT, root, f'{d}.parquet')
    if parity_window is None and os.path.exists(out_path):
        return d, 'cached'

    cfg = CFG[root]; tick = cfg['tick']
    if preloaded is not None:
        F, S = preloaded
    else:
        fp = os.path.join(FL.OUT, root, f'{d}.flashes.parquet')
        sp = os.path.join(FL.OUT, root, f'{d}.S.npy')
        if not (os.path.exists(fp) and os.path.exists(sp)):
            return d, 'missing cache'
        F = pd.read_parquet(fp)
        S = np.load(sp)
    if F.empty or len(S) < 300:
        return d, 'empty'

    sec = S[:, 0].astype(np.int64)
    bb0 = S[:, 1].astype(np.float64); ba0 = S[:, 2].astype(np.float64)
    bb_lo = S[:, 3].astype(np.float64); ba_hi = S[:, 4].astype(np.float64)
    mid = (bb0 + ba0) / 2.0

    # Match and load SCID trades for this day
    sc = load_scid_day(root, sec, mid)
    if sc is None:
        return d, 'no scid match'
    sym, tr_us, tr_px, tr_tv, tr_bv, tr_av = sc
    tr_sec = tr_us // 1_000_000

    # Causal cumulative contract volume per second of S -> volume-clock lookback start second
    tr_cum = np.cumsum(tr_tv)
    idx_tr = np.searchsorted(tr_sec, sec, side='left')  # strictly BEFORE sec[i]
    cum_vol = np.where(idx_tr > 0, tr_cum[np.maximum(idx_tr - 1, 0)], 0)
    v_idx = np.searchsorted(cum_vol, np.maximum(0, cum_vol - cfg['v_win']), side='left')
    v_start_sec = sec[np.minimum(v_idx, len(sec) - 1)]

    # Causal F5 in ticks for every second of S (using bar complete BEFORE current minute)
    key = pd.DatetimeIndex(M.EPOCH + pd.to_timedelta((sec // 60) * 60, unit='s')).as_unit(f5_df.index.unit)
    f5_vals = f5_df['F5'].reindex(key).values
    med_f5 = np.nanmedian(f5_vals) if np.isfinite(f5_vals).any() else cfg['f5_floor'] * 2.0
    f5_pts = np.where(np.isfinite(f5_vals), f5_vals, med_f5)
    f5_tk = np.maximum(cfg['f5_floor'], f5_pts) / tick

    # 1. Merge chatter gaps <= 2.0 s strictly per (side, X)
    Fs = F.sort_values(['side', 'X', 't0'])
    M_arr = _merge_showings(Fs.side.values.astype(np.int64), Fs.X.values.astype(np.int64),
                            Fs.t0.values.astype(np.int64), Fs.t1.values.astype(np.int64),
                            Fs.pk100.values.astype(np.int64), Fs.lots.values.astype(np.int64),
                            GAP_MERGE_US)
    Mdf = pd.DataFrame(M_arr, columns=['side', 'X', 't0', 't1', 'pk100', 'lots', 'n_raw'])
    Mdf['dur'] = (Mdf.t1 - Mdf.t0) / 1e6
    Mdf['s0'] = Mdf.t0 // 1_000_000
    Mdf['s1'] = Mdf.t1 // 1_000_000
    Mdf = Mdf[Mdf.dur >= MIN_DUR_S].reset_index(drop=True)

    # Index merged showings by (side, X) for fast causal lookup
    by_sx = {}
    for (sd, x), g in Mdf.groupby(['side', 'X']):
        g = g.sort_values('s0')
        by_sx[(int(sd), int(x))] = (g.s0.values, g.s1.values, g.dur.values, g.lots.values, g.pk100.values)

    # Active walls sorted by s0 for A4 sequence exit management
    M_seq = Mdf[Mdf.lots >= cfg['min_lots']].sort_values('s0')
    w_side = M_seq.side.values.astype(np.int64)
    w_x = M_seq.X.values.astype(np.float64)
    w_t0 = M_seq.s0.values.astype(np.int64)
    w_t1 = M_seq.s1.values.astype(np.int64)
    w_lots = M_seq.lots.values.astype(np.int64)

    # Build candidate prices: qualifying merged wall prices + known levels + 200 random control prices
    cand = set(int(x) for x in Mdf.loc[Mdf.lots >= cfg['min_lots'], 'X'].unique())
    KL = FL.known_levels(root)
    et = (M.EPOCH + pd.to_timedelta(sec, unit='s')).tz_convert('America/New_York')
    emin = np.asarray(et.hour * 60 + et.minute)
    tdate = np.asarray((et + pd.Timedelta(hours=6)).strftime('%Y-%m-%d'))
    lv = KL[KL.trade_date.isin(set(tdate))] if not KL.empty else pd.DataFrame()
    if not lv.empty:
        for r in lv.itertuples():
            cand.add(int(round(r.price / tick)))
    rng = np.random.default_rng(77 + int(d.replace('-', '')))
    lo_p, hi_p = int(bb0.min()), int(ba0.max())
    for x in rng.integers(lo_p, max(lo_p + 1, hi_p + 1), 200):
        cand.add(int(x))

    # Optional parity window filter on 2026-12-16
    p_s0, p_s1 = parity_window if parity_window is not None else (-1, 10**18)

    # 2. Detect Setup A & Setup B identically across all candidates
    raw_ev = []
    for p in sorted(cand):
        arr = _detect_setups(sec, bb0, ba0, bb_lo, ba_hi, mid, f5_tk, v_start_sec, float(p), cfg['min_away'])
        if len(arr) == 0:
            continue
        for r in arr:
            styp, it, ie, sg, pbrk, cappr, mth10 = int(r[0]), int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5]), int(r[6])
            st_sec = sec[it]
            if st_sec < p_s0 or st_sec > p_s1:
                continue
            vs = v_start_sec[it]
            want = 0 if sg == 1 else 1
            opp = 1 - want

            # Causal wall features strictly in [vs, st_sec) on want_side and opp_side
            def _agg_side(sd_, p_center):
                npul = 0; tdur = 0.0; pkl = 0; cuml = 0; pkr = 0; live_t = 0
                for dk in (-1, 0, 1):
                    rec_sx = by_sx.get((sd_, p_center + dk))
                    if rec_sx is None: continue
                    s0a, s1a, dura, lota, pka = rec_sx
                    j1 = np.searchsorted(s0a, st_sec, side='left')
                    j0 = np.searchsorted(s1a, vs, side='left')
                    if j0 >= j1: continue
                    for u in range(j0, j1):
                        if s1a[u] >= vs and s0a[u] < st_sec:
                            npul += 1; tdur += dura[u]; cuml += lota[u]
                            if lota[u] > pkl: pkl = int(lota[u])
                            if pka[u] > pkr: pkr = int(pka[u])
                            if s1a[u] >= st_sec - 5: live_t = 1
                return npul, tdur, pkl, cuml, pkr, live_t

            np_s, dur_s, pk_s, cum_s, pkr_s, live_s = _agg_side(want, p)
            np_o, dur_o, pk_o, cum_o, pkr_o, _ = _agg_side(opp, p)

            # Neighbor duration on want_side (2..20 ticks away) for true persistence standout
            nb_dur = 0.0
            for dk in range(-20, 21):
                if abs(dk) < 2: continue
                rec_sx = by_sx.get((want, p + dk))
                if rec_sx is None: continue
                s0a, s1a, dura, _, _ = rec_sx
                j1 = np.searchsorted(s0a, st_sec, side='left')
                j0 = np.searchsorted(s1a, vs, side='left')
                for u in range(j0, j1):
                    if s1a[u] >= vs and s0a[u] < st_sec:
                        nb_dur += dura[u]
            standout = dur_s / (3.0 * nb_dur / 38.0 + 1.0)
            purity = dur_s / (dur_s + dur_o + 1e-9)

            if dur_s == 0.0 and dur_o == 0.0:
                wcls = 'NONE'
            elif purity >= 0.80 and standout >= 2.5 and pk_s >= cfg['min_lots'] and (dur_s >= 5.0 or (np_s >= 2 and dur_s >= 3.0)):
                wcls = 'WALL'
            elif purity <= 0.20 and dur_o >= 5.0 and pk_o >= cfg['min_lots']:
                wcls = 'FLIP'
            elif dur_s > 0.0 and dur_o > 0.0:
                wcls = 'CHOP'
            else:
                wcls = 'SMALL'

            raw_ev.append((styp, it, ie, sg, p, pbrk, cappr, mth10 / 10.0,
                           wcls, np_s, dur_s, pk_s, cum_s, pkr_s / 100.0, live_s,
                           dur_o, pk_o, purity, standout, f5_tk[it] * tick))

    if not raw_ev:
        return d, 'no events'

    cols = ['setup', 'i_touch', 'i_entry', 'sg', 'p', 'prior_brk', 'clean_appr', 'max_thru_tk',
            'wcls', 'n_pulses', 'dur_same', 'peak_lots', 'cum_lots', 'peak_ratio', 'live_at_touch',
            'dur_opp', 'peak_lots_opp', 'purity', 'standout', 'F5']
    E = pd.DataFrame(raw_ev, columns=cols)

    # 3. Strictly CAUSAL chronological non-max suppression (by entry time, then WALL priority, then standout)
    prio = E.wcls.map({'WALL': 4, 'FLIP': 3, 'SMALL': 2, 'CHOP': 1, 'NONE': 0}).values
    E['_prio'] = prio
    E = E.sort_values(['i_entry', '_prio', 'standout'], ascending=[True, False, False]).reset_index(drop=True)
    kept = {}; keep = np.zeros(len(E), bool)
    for idx, r in enumerate(E.itertuples()):
        hit = False
        b0 = r.i_entry // 15
        for bk in (b0 - 1, b0):
            for (kp, ki) in kept.get((r.setup, r.sg, bk), ()):
                if abs(kp - r.p) <= 4 and 0 <= (r.i_entry - ki) <= 15:
                    hit = True; break
            if hit: break
        if not hit:
            keep[idx] = True
            kept.setdefault((r.setup, r.sg, b0), []).append((r.p, r.i_entry))
    E = E[keep].drop(columns=['_prio']).reset_index(drop=True)

    # 4. Join SCID tape absorption & reload features strictly over [touch - 5s, entry]
    vol_t = np.zeros(len(E)); agg_hit = np.zeros(len(E)); agg_def = np.zeros(len(E))
    vol_zone = np.zeros(len(E)); agg_hit_z = np.zeros(len(E)); delta_z = np.zeros(len(E))
    sweep_v = np.zeros(len(E)); rec_delta = np.zeros(len(E)); reloaded = np.zeros(len(E), dtype=np.int8)
    for idx, r in enumerate(E.itertuples()):
        s_t = sec[r.i_touch]; s_e = sec[r.i_entry]
        near_z = max(4.0, 0.10 * (r.F5 / tick))
        ti0 = int(np.searchsorted(tr_sec, s_t - 5, side='left'))
        ti1 = int(np.searchsorted(tr_sec, s_e, side='right'))
        if ti1 > ti0:
            pxs = tr_px[ti0:ti1]; tvs = tr_tv[ti0:ti1]; bvs = tr_bv[ti0:ti1]; avs = tr_av[ti0:ti1]
            at_lvl = np.abs(pxs - r.p) <= 2
            if at_lvl.any():
                vol_t[idx] = tvs[at_lvl].sum()
                agg_hit[idx] = bvs[at_lvl].sum() if r.sg == 1 else avs[at_lvl].sum()
                agg_def[idx] = avs[at_lvl].sum() if r.sg == 1 else bvs[at_lvl].sum()
            # Front-run + contact zone: [-2 ticks through wall .. +near_z ticks in front of wall]
            dist_side = r.sg * (pxs - r.p)
            in_z = (dist_side >= -2) & (dist_side <= near_z)
            if in_z.any():
                vol_zone[idx] = tvs[in_z].sum()
                agg_hit_z[idx] = bvs[in_z].sum() if r.sg == 1 else avs[in_z].sum()
                delta_z[idx] = (avs[in_z].sum() - bvs[in_z].sum()) if r.sg == 1 else (bvs[in_z].sum() - avs[in_z].sum())
            if r.setup == 2:
                past = (pxs < r.p) if r.sg == 1 else (pxs > r.p)
                if past.any(): sweep_v[idx] = tvs[past].sum()
                rec_delta[idx] = (avs.sum() - bvs.sum()) if r.sg == 1 else (bvs.sum() - avs.sum())
        # Did a same-side showing appear at p +- 2 during [touch, entry]?
        want = 0 if r.sg == 1 else 1
        for dk in (-2, -1, 0, 1, 2):
            rec_sx = by_sx.get((want, r.p + dk))
            if rec_sx is None: continue
            s0a, s1a, _, _, _ = rec_sx
            u = int(np.searchsorted(s0a, s_t, side='left'))
            if u < len(s0a) and s0a[u] <= s_e:
                reloaded[idx] = 1; break

    E['vol_test'] = vol_t; E['agg_hit'] = agg_hit; E['agg_def'] = agg_def
    E['vol_zone'] = vol_zone; E['agg_hit_z'] = agg_hit_z; E['delta_z'] = delta_z
    E['abs_ratio'] = E.agg_hit / np.maximum(1.0, E.peak_lots)
    E['abs_ratio_z'] = E.agg_hit_z / np.maximum(1.0, E.peak_lots)
    E['sweep_vol'] = sweep_v; E['reclaim_delta'] = rec_delta; E['reloaded'] = reloaded

    # Known level / round number / swing context (all causal!)
    E['touch_sec'] = sec[E.i_touch.values]; E['entry_sec'] = sec[E.i_entry.values]
    E['emin'] = emin[E.i_entry.values]; E['tdate'] = tdate[E.i_entry.values]; E['date'] = d
    E['px'] = E.p * tick; E['sym'] = sym
    E['sess'] = np.where((E.emin >= 950) & (E.emin < 970), 'close',
                         np.where((E.emin >= 570) & (E.emin < 960), 'rth', 'globex'))
    # Approach move (60 s signed move INTO the wall) normalized by F5
    k60 = np.searchsorted(sec, E.touch_sec.values - 60)
    E['approach_f5'] = (-E.sg.values * (mid[E.i_touch.values] - mid[np.maximum(k60, 0)]) * tick) / E.F5.values
    # Round & known levels
    r100, r50 = cfg['rnd']
    E['round100'] = np.abs(E.px - np.round(E.px / r100) * r100) <= 4 * tick
    E['round50'] = (~E.round100) & (np.abs(E.px - np.round(E.px / r50) * r50) <= 4 * tick)
    E['known4'] = False
    if not lv.empty:
        ti = E.tdate.values; em = E.emin.values
        for r in lv.itertuples():
            x = int(round(r.price / tick))
            ok = (ti == r.trade_date) & (np.abs(E.p.values - x) <= 4)
            if r.name in FL.TIMED:
                ok &= (em >= FL.TIMED[r.name]) & (em < 960)
            E.loc[ok, 'known4'] = True

    # 5. Outcomes + A4 sequence exits
    out_m = np.empty((len(E), 10), np.float64)
    for idx, r in enumerate(E.itertuples()):
        res = _eval_brackets(int(r.i_entry), int(r.sg), float(r.p), float(r.F5 / tick), float(r.max_thru_tk),
                             bb0, ba0, bb_lo, ba_hi, mid, sec,
                             w_side, w_x, w_t0, w_t1, w_lots, cfg['min_lots'], cfg['end_lots'])
        out_m[idx] = res
    for ci, cname in enumerate(['dir60', 'dir300', 'dir900', 'fp05', 'fp10', 'br15', 'br20', 'seq15', 'seq20', 'risk']):
        E[cname] = out_m[:, ci] * (1.0 if cname.startswith('fp') else tick)
    for cname in ('br15', 'br20', 'seq15', 'seq20'):
        E['usd_' + cname] = E[cname] * cfg['usd'] - cfg['cost']

    if parity_window is not None:
        return E
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    E.to_parquet(out_path)
    return d, f'{len(E)} events (WALL {(E.wcls=="WALL").sum()}, NONE {(E.wcls=="NONE").sum()})'


def selftest():
    # Synthetic check: 1) chatter merge <=2s; 2) Setup A vs Setup B detection & prior_broken
    sd = np.array([0, 0, 0, 1], np.int64)
    X = np.array([100, 100, 100, 100], np.int64)
    t0 = np.array([10_000_000, 11_500_000, 20_000_000, 10_000_000], np.int64)
    t1 = np.array([11_000_000, 12_000_000, 22_000_000, 12_000_000], np.int64)
    pk = np.array([350, 420, 500, 400], np.int64); lt = np.array([15, 25, 30, 20], np.int64)
    m = _merge_showings(sd, X, t0, t1, pk, lt, GAP_MERGE_US)
    assert len(m) == 3, f'expected 3 merged rows, got {len(m)}'
    assert m[0, 3] == 12_000_000 and m[0, 5] == 25 and m[0, 6] == 2  # first two merged
    # Synthetic price path: arm above p=100 (at 120), test 101 -> bounce to 110 (Setup A),
    # then arm above 120, sweep down to 92 (thru=8, within [0.10*40=4, 0.45*40=18]), reclaim to 104 for 2s (Setup B)
    sec = np.arange(0, 200, dtype=np.int64)
    mid = np.full(200, 120.0)
    mid[10] = 101.0; mid[11:15] = 108.0  # Setup A at touch 10, entry 11
    mid[40:50] = 120.0
    mid[50] = 101.0; mid[51] = 92.0; mid[52] = 104.0; mid[53] = 104.0; mid[54:] = 115.0  # Setup B
    bb0 = mid - 0.5; ba0 = mid + 0.5; bb_lo = bb0.copy(); ba_hi = ba0.copy()
    f5 = np.full(200, 40.0); vs = np.zeros(200, np.int64)
    ev = _detect_setups(sec, bb0, ba0, bb_lo, ba_hi, mid, f5, vs, 100.0, 12)
    assert len(ev) == 2 and ev[0, 0] == 1 and ev[1, 0] == 2, f'unexpected setups: {ev}'
    assert ev[0, 5] == 1 and ev[1, 5] == 2 and ev[1, 4] == 0, f'unexpected appr/brk: {ev}'
    print('SELFTEST PASSED (merge + Setup A + Setup B + clean_appr + prior_brk)')


def parity():
    """Verify cleaned wall/Setup A/B detector on the user's 2026-12-16 15:30-16:06 ET marked cases."""
    f5_df = fit_f5_series('NQ')
    t_warm = int((pd.Timestamp('2026-12-16 14:45:00', tz='America/New_York').tz_convert('UTC') - M.EPOCH).total_seconds())
    t0 = int((pd.Timestamp('2026-12-16 15:30:00', tz='America/New_York').tz_convert('UTC') - M.EPOCH).total_seconds())
    t1 = int((pd.Timestamp('2026-12-16 16:06:00', tz='America/New_York').tz_convert('UTC') - M.EPOCH).total_seconds())
    t_end = int((pd.Timestamp('2026-12-16 16:25:00', tz='America/New_York').tz_convert('UTC') - M.EPOCH).total_seconds())
    F, S, _ = FL.replay('NQ', M.files_for('NQ', '2026-12-16'), t_warm * 1_000_000, t_end * 1_000_000)
    E = process_day(('NQ', '2026-12-16', f5_df, (t0, t1, F, S)))
    if isinstance(E, tuple):
        print('PARITY FAILED:', E); return
    marks = [26630.0, 26598.0, 26584.0, 26590.0, 26629.75, 26450.0, 26462.0]
    W = E[E.wcls == 'WALL']
    print(f'12-16 15:30-16:06 parity: total events {len(E)}, WALL events {len(W)}, NONE events {(E.wcls=="NONE").sum()}')
    for m in marks:
        sub = W[np.abs(W.px - m) <= 1.5]
        if sub.empty:
            sub_all = E[np.abs(E.px - m) <= 1.5]
            print(f'  mark {m:8.2f}: 0 WALL (all={len(sub_all)}, classes={sub_all.wcls.value_counts().to_dict()})')
        else:
            for r in sub.itertuples():
                ts = (M.EPOCH + pd.Timedelta(seconds=int(r.entry_sec))).tz_convert('America/New_York').strftime('%H:%M:%S')
                print(f'  mark {m:8.2f}: HIT px={r.px:.2f} {ts} Setup={"A-HOLD" if r.setup==1 else "B-SWEEP"} sg={r.sg:+d} '
                      f'dur={r.dur_same:.1f}s lots={r.peak_lots} abs={r.abs_ratio:.2f} sweepV={r.sweep_vol:.0f} '
                      f'rel={r.reloaded} brk={r.prior_brk} dir300={r.dir300:+.1f} br15=${r.usd_br15:+.0f}')


def scan(root):
    f5_df = fit_f5_series(root)
    ds = FL.explore_days(root)
    print(f'Scanning {root} explore ({len(ds)} days: {ds[0]}..{ds[-1]})...', flush=True)
    with Pool(4) as pool:
        for d, msg in pool.imap_unordered(process_day, [(root, d, f5_df, None) for d in ds]):
            print(f'  {d}: {msg}', flush=True)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if cmd == 'selftest': selftest()
    elif cmd == 'parity': parity()
    elif cmd == 'scan': scan(sys.argv[2])
