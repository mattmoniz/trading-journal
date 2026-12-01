"""Shared tick-level first-passage setup simulator (RTH and Globex).
Reuses store.py sessions and fills.py bands/dollars.
RTH fires pass t_close = min(expires_at, RTH_CLOSE_S) and rth=True.
Globex fires pass t_close = min(expires_at, session_close_s) and rth=False.
"""
import os
import sys
import math
import datetime
from zoneinfo import ZoneInfo
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import store
from fills import TICK, DOLLARS_PER_POINT, COMMISSION_RT, dollars

ET = ZoneInfo('America/New_York')
GLOBEX_CLOSE_S = 23 * 3600.0  # 17:00 ET is 23h after 18:00 ET prior-day open

RUNNER_PLAIN = 'RUNNER_PLAIN'
RUNNER_SNAP = 'RUNNER_SNAP'
RUNNER_VARIANTS = (RUNNER_PLAIN, RUNNER_SNAP)


def _unfilled(return_mtm=False, extra=None):
    out = dict(
        filled=False, fill_mode='UNFILLED', outcome='UNFILLED',
        entry=np.nan, exit=np.nan, dollars=0.0,
        t_entry=np.nan, t_exit=np.nan, mae_pts=0.0, mfe_pts=0.0,
    )
    if extra:
        out.update(extra)
    if return_mtm:
        out['mtm_path'] = []
    return out


def _resolve_entry(sec, px, t_dec, t_close, side, entry_lo, entry_hi, band, rth):
    """Resolve fill index, entry price, fill mode, slippage, threshold, and iend; return None if unfilled."""
    t_end = float(t_close)
    t_ent = float(t_dec) + band.delay_s
    if t_ent >= t_end:
        return None

    ie = int(np.searchsorted(sec, t_ent, side='left'))
    if ie >= len(sec) or sec[ie] >= t_end:
        return None

    iend = int(np.searchsorted(sec, t_end, side='left'))
    p0 = float(px[ie])
    slip = band.slip(rth)
    thr = band.through_ticks * TICK

    if entry_lo <= p0 <= entry_hi:
        i_fill = ie
        entry = p0 + side * slip
        fill_mode = 'IMMEDIATE'
    elif (side > 0 and p0 < entry_lo) or (side < 0 and p0 > entry_hi):
        i_fill = ie
        entry = p0 + side * slip
        fill_mode = 'IMMEDIATE_IMPROVED'
    else:
        w_ent = px[ie:iend]
        if side > 0:
            hits = np.flatnonzero(w_ent <= entry_hi - thr)
            lim_px = float(entry_hi)
        else:
            hits = np.flatnonzero(w_ent >= entry_lo + thr)
            lim_px = float(entry_lo)
        if len(hits) == 0:
            return None
        i_fill = ie + int(hits[0])
        entry = lim_px
        fill_mode = 'LIMIT'

    return i_fill, iend, float(entry), fill_mode, slip, thr


def _build_mtm_path(sec, px, i_fill, j, side, entry):
    """Return [(sec, open_pnl_per_contract), ...] at entry, every 60 s checkpoint,
    every new adverse extreme, and exit tick j (monotone in time, causal).
    """
    s_seg = np.asarray(sec[i_fill:j + 1], dtype=float)
    p_seg = np.asarray(px[i_fill:j + 1], dtype=float)
    fav = side * (p_seg - entry)
    cum_min = np.minimum.accumulate(fav)
    adv_idx = np.flatnonzero(cum_min[1:] < cum_min[:-1]) + 1

    events = [(float(s_seg[0]), 0, float(fav[0] * DOLLARS_PER_POINT))]
    for idx in adv_idx:
        idx_i = int(idx)
        events.append((float(s_seg[idx_i]), idx_i, float(fav[idx_i] * DOLLARS_PER_POINT)))
    last_i = len(s_seg) - 1
    if last_i > 0:
        events.append((float(s_seg[last_i]), last_i, float(fav[last_i] * DOLLARS_PER_POINT)))

    k0 = math.floor(float(s_seg[0]) / 60.0) + 1
    k1 = math.floor(float(s_seg[-1]) / 60.0)
    if k1 >= k0:
        ckpts = np.arange(k0, k1 + 1, dtype=np.int64) * 60.0
        idxs = np.searchsorted(s_seg, ckpts, side='right') - 1
        for c, idx_i in zip(ckpts, idxs):
            events.append((float(c), int(idx_i), float(fav[int(idx_i)] * DOLLARS_PER_POINT)))

    events.sort(key=lambda e: (e[0], e[1]))
    out = []
    for t, _, pnl in events:
        if not out or out[-1] != (t, pnl):
            out.append((t, pnl))
    return out


def _finalize_fill(sec, px, i_fill, j, side, entry, exit_px, fill_mode, outcome, contracts=1, return_mtm=False, extra=None):
    dol = float(dollars(side, entry, exit_px, contracts=contracts))
    path = px[i_fill:j + 1]
    fav = side * (path - entry)
    mfe_pts = max(0.0, float(fav.max()))
    mae_pts = max(0.0, float(-fav.min()))
    out = dict(
        filled=True, fill_mode=fill_mode, outcome=outcome,
        entry=float(entry), exit=float(exit_px), dollars=dol,
        t_entry=float(sec[i_fill]), t_exit=float(sec[j]),
        mae_pts=mae_pts, mfe_pts=mfe_pts,
    )
    if extra:
        out.update(extra)
    if return_mtm:
        out['mtm_path'] = _build_mtm_path(sec, px, i_fill, j, side, entry)
    return out


def session_close_sec(session_date):
    """Session end (17:00 ET of session_date) in seconds since that session's 18:00 ET open."""
    return (store.session_close_utc_us(session_date) - store.session_open_utc_us(session_date)) / 1e6


def simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band, rth=True, contracts=1, return_mtm=False):
    """Simulate a single setup fire on session tick arrays (sec, px) up to t_close."""
    ent = _resolve_entry(sec, px, t_dec, t_close, side, entry_lo, entry_hi, band, rth)
    if ent is None:
        return _unfilled(return_mtm=return_mtm)
    i_fill, iend, entry, fill_mode, slip, thr = ent
    return _bracket_exit(sec, px, i_fill, iend, entry, fill_mode, slip, thr, side, stop, t1, contracts, return_mtm)


def _target_dead_at_fill(entry, side, t1):
    """True when the fill price is already at or through the target. Live has NO resting target order (order_placements holds only
    ENTRY / STOP / EXIT rows); a target is a price check in resolveSetupsByPrice, which for a filled row compares t1 with the REAL fill
    (entry = avg_fill_price, server/services/resolveSetups.js ~372) and SKIPS the row when `long && t1 <= entry` / `!long && t1 >= entry`
    (~588). So such a trade never takes a target exit: only the broker stop or the clock closes it (real cases: 177031 OPEN_DRIVE_SHORT
    2026-11-23 filled 86 pts through t1, held to the 16:00 time exit, broker -$462; 136370, 188209 closed by other exits, none TARGET_HIT).
    Fix 2026-12-01 (user go, flag fire_sim_marketable_target_fix_20261130): before it, the engine booked t1 on the next print through it,
    a loss behind the entry (LIVE band 73 fires, -$3,591). Exiting at once instead would be a LIVE change (flag, not modelled here)."""
    return side * (float(entry) - float(t1)) >= 0


def _bracket_exit(sec, px, i_fill, iend, entry, fill_mode, slip, thr, side, stop, t1, contracts=1, return_mtm=False):
    """Stop / target / time exit after a fill (shared by simulate_fire and simulate_fire_anchored)."""
    w = px[i_fill + 1:iend]
    if side > 0:
        s_hit = np.flatnonzero(w <= stop)
        t_hit = np.flatnonzero(w >= t1 + thr)
    else:
        s_hit = np.flatnonzero(w >= stop)
        t_hit = np.flatnonzero(w <= t1 - thr)
    if _target_dead_at_fill(entry, side, t1):          # live skips the target check for a fill already through t1: stop or clock only
        t_hit = t_hit[:0]

    fs = int(s_hit[0]) if len(s_hit) else None
    ft = int(t_hit[0]) if len(t_hit) else None

    if fs is not None and (ft is None or fs <= ft):
        j = i_fill + 1 + fs
        exit_px = float(px[j]) - side * slip
        outcome = 'STOP_HIT'
    elif ft is not None:
        j = i_fill + 1 + ft
        exit_px = float(t1)
        outcome = 'TARGET_HIT'
    else:
        j = min(iend, len(px) - 1)
        exit_px = float(px[j]) - side * slip
        outcome = 'TIME_EXPIRED'

    return _finalize_fill(sec, px, i_fill, j, side, entry, exit_px, fill_mode, outcome, contracts=contracts, return_mtm=return_mtm)


def simulate_fire_anchored(sec, px, t_dec, t_close, side, stop_dist, tgt_dist, band, rth=True, contracts=1, return_mtm=False):
    """A MARKET entry whose bracket is placed relative to the fill print (the price the market order traded at, before slippage):
    stop = fill - side x stop_dist, target = fill + side x tgt_dist. Used by the Statistical Edge Model (Opus xhigh review 2026-11-30 must-fix 3):
    with decision-price barriers a delayed fill can land beyond the target and simulate_fire books that target hit as a loss (KNOWN_ISSUES)."""
    ent = _resolve_entry(sec, px, t_dec, t_close, side, -1e9, 1e9, band, rth)
    if ent is None:
        return _unfilled(return_mtm=return_mtm)
    i_fill, iend, entry, fill_mode, slip, thr = ent
    ref = float(px[i_fill])
    return _bracket_exit(sec, px, i_fill, iend, entry, fill_mode, slip, thr, side, ref - side * stop_dist, ref + side * tgt_dist, contracts, return_mtm)


def simulate_runner_fire(
    sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
    predicate,
    variant=RUNNER_PLAIN,
    runner_target=None,
    snap_level=None,
    rth=True,
    contracts=1,
    return_mtm=False,
):
    """Simulate a STOP_TARGET_EXPIRY fire with a causal runner extension at the first target touch.

    At the first target touch (j_touch, t_touch = sec[j_touch]), calls:
        predicate(sec_to_touch, px_to_touch, t_touch)
    receiving ONLY ticks with index <= j_touch (ts <= t_touch, cv-118).
    If predicate returns False, exits at t1 as TARGET_HIT.
    If predicate returns True, cancels t1 and switches to runner mode:
      - RUNNER_PLAIN: keeps original stop; exits at runner_target (if given), original stop, or t_close.
      - RUNNER_SNAP (cv-035): floor-preserving snap arm; snaps stop to snap_level (default t1),
        never loosening original stop; exits at runner_target (if given), snapped stop, or t_close.
    """
    if variant not in RUNNER_VARIANTS:
        raise ValueError(f'Unknown runner variant: {variant!r}; expected one of {RUNNER_VARIANTS}')
    if not callable(predicate):
        raise ValueError('predicate must be callable')

    base_extra = dict(variant=variant, runner_activated=False, t_touch=np.nan)
    ent = _resolve_entry(sec, px, t_dec, t_close, side, entry_lo, entry_hi, band, rth)
    if ent is None:
        return _unfilled(return_mtm=return_mtm, extra=base_extra)
    i_fill, iend, entry, fill_mode, slip, thr = ent
    w = px[i_fill + 1:iend]
    if side > 0:
        s_hit = np.flatnonzero(w <= stop)
        t_hit = np.flatnonzero(w >= t1 + thr)
    else:
        s_hit = np.flatnonzero(w >= stop)
        t_hit = np.flatnonzero(w <= t1 - thr)
    if _target_dead_at_fill(entry, side, t1):          # no target touch exists for the runner predicate either: stop or clock only
        t_hit = t_hit[:0]

    fs = int(s_hit[0]) if len(s_hit) else None
    ft = int(t_hit[0]) if len(t_hit) else None

    if fs is not None and (ft is None or fs <= ft):
        j = i_fill + 1 + fs
        exit_px = float(px[j]) - side * slip
        return _finalize_fill(
            sec, px, i_fill, j, side, entry, exit_px, fill_mode, 'STOP_HIT',
            contracts=contracts, return_mtm=return_mtm, extra=base_extra,
        )

    if ft is None:
        j = min(iend, len(px) - 1)
        exit_px = float(px[j]) - side * slip
        return _finalize_fill(
            sec, px, i_fill, j, side, entry, exit_px, fill_mode, 'TIME_EXPIRED',
            contracts=contracts, return_mtm=return_mtm, extra=base_extra,
        )

    j_touch = i_fill + 1 + ft
    t_touch = float(sec[j_touch])
    sec_to_touch = np.array(sec[:j_touch + 1], copy=True)
    px_to_touch = np.array(px[:j_touch + 1], copy=True)
    sec_to_touch.setflags(write=False)
    px_to_touch.setflags(write=False)

    cancel_target = bool(predicate(sec_to_touch, px_to_touch, t_touch))
    if not cancel_target:
        return _finalize_fill(
            sec, px, i_fill, j_touch, side, entry, float(t1), fill_mode, 'TARGET_HIT',
            contracts=contracts, return_mtm=return_mtm,
            extra=dict(variant=variant, runner_activated=False, t_touch=t_touch),
        )

    if variant == RUNNER_SNAP:
        secured = float(t1) if snap_level is None else float(snap_level)
        active_stop = max(float(stop), secured) if side > 0 else min(float(stop), secured)
    else:
        active_stop = float(stop)

    w_run = px[j_touch + 1:iend]
    s_run = np.flatnonzero(w_run <= active_stop) if side > 0 else np.flatnonzero(w_run >= active_stop)
    if runner_target is not None:
        rt = float(runner_target)
        t_run = np.flatnonzero(w_run >= rt + thr) if side > 0 else np.flatnonzero(w_run <= rt - thr)
    else:
        t_run = np.empty(0, dtype=np.int64)

    fs_r = int(s_run[0]) if len(s_run) else None
    ft_r = int(t_run[0]) if len(t_run) else None

    if fs_r is not None and (ft_r is None or fs_r <= ft_r):
        j = j_touch + 1 + fs_r
        exit_px = float(px[j]) - side * slip
        outcome = 'RUNNER_SNAP_STOP_HIT' if variant == RUNNER_SNAP else 'RUNNER_STOP_HIT'
    elif ft_r is not None:
        j = j_touch + 1 + ft_r
        exit_px = float(runner_target)
        outcome = 'RUNNER_TARGET_HIT'
    else:
        j = min(iend, len(px) - 1)
        exit_px = float(px[j]) - side * slip
        outcome = 'RUNNER_TIME_EXPIRED'

    return _finalize_fill(
        sec, px, i_fill, j, side, entry, exit_px, fill_mode, outcome,
        contracts=contracts, return_mtm=return_mtm,
        extra=dict(variant=variant, runner_activated=True, t_touch=t_touch),
    )


def simulate_runner_plain(
    sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
    predicate, runner_target=None, rth=True, contracts=1, return_mtm=False,
):
    """Named plain-runner variant (stop stays at original stop on target cancel)."""
    return simulate_runner_fire(
        sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
        predicate=predicate, variant=RUNNER_PLAIN, runner_target=runner_target,
        rth=rth, contracts=contracts, return_mtm=return_mtm,
    )


def simulate_runner_snap(
    sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
    predicate, runner_target=None, snap_level=None, rth=True, contracts=1, return_mtm=False,
):
    """Named floor-preserving snap-arm runner variant (cv-035; stop snaps to snap_level or t1)."""
    return simulate_runner_fire(
        sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
        predicate=predicate, variant=RUNNER_SNAP, runner_target=runner_target, snap_level=snap_level,
        rth=rth, contracts=contracts, return_mtm=return_mtm,
    )


def simulate_timed_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, band, rth=True, contracts=1, return_mtm=False):
    """Simulate a target-less timed-exit setup fire (stop + time exit at t_close)."""
    ent = _resolve_entry(sec, px, t_dec, t_close, side, entry_lo, entry_hi, band, rth)
    if ent is None:
        return _unfilled(return_mtm=return_mtm)
    i_fill, iend, entry, fill_mode, slip, _ = ent

    w = px[i_fill + 1:iend]
    s_hit = np.flatnonzero(w <= stop) if side > 0 else np.flatnonzero(w >= stop)

    if len(s_hit):
        j = i_fill + 1 + int(s_hit[0])
        exit_px = float(px[j]) - side * slip
        outcome = 'STOP_HIT'
    else:
        j = min(iend, len(px) - 1)
        exit_px = float(px[j]) - side * slip
        outcome = 'TIME_EXPIRED'

    return _finalize_fill(sec, px, i_fill, j, side, entry, exit_px, fill_mode, outcome, contracts=contracts, return_mtm=return_mtm)


def volbar_end_sec(sec, size, t_dec, t_close, vol_per_bar=500, hold_bars=30):
    """Return timestamp (sec) when hold_bars * vol_per_bar cumulative volume completes after t_dec, clamped to t_close."""
    i0 = int(np.searchsorted(sec, float(t_dec), side='right'))
    iend = int(np.searchsorted(sec, float(t_close), side='left'))
    if i0 >= iend:
        return float(t_close)
    cum = np.cumsum(size[i0:iend])
    hits = np.flatnonzero(cum >= hold_bars * vol_per_bar)
    if len(hits) == 0:
        return float(t_close)
    return min(float(t_close), float(sec[i0 + int(hits[0])]))


def simulate_volbar_timed_fire(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop, band, vol_per_bar=500, hold_bars=30, rth=True, contracts=1, return_mtm=False):
    """Simulate a volume-bar timed-exit setup (e.g. VACUUM_EXP_ 30 x 500V bars) with stop + clamped hard flat."""
    t_end = volbar_end_sec(sec, size, t_dec, t_close, vol_per_bar=vol_per_bar, hold_bars=hold_bars)
    return simulate_timed_fire(sec, px, t_dec, t_end, side, entry_lo, entry_hi, stop, band, rth=rth, contracts=contracts, return_mtm=return_mtm)
