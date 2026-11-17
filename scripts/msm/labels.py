"""Triple-barrier labels on ticks (docs/MSM_METHODS_REFERENCE_20261116.md section 3; plan section 4). Pure functions of a session's tick arrays (sec, price) and an event; no I/O.
Barrier unit u = sigma_t x sqrt(H minutes) x entry price (sigma_t = EWMA of 1-minute LOG returns, so u is in points). Vertical barrier at the decision time + H minutes (labels whose window would pass
the session cap are not created: the caller drops those events).
Head 1 (activity): from the decision time (no entry delay): log realized range over the next H minutes in points relative to the price, and whether a symmetric 1u box around the decision price
                   was touched within H (TIME-OUT = neither side touched).
Heads 2-3 (trades): per side (+1 long, -1 short), entry = market at the first print at or after decision + band delay, plus slippage; stop 1u; target k u (k in TARGETS); first passage on ticks:
                   a stop is triggered by a print at or beyond the stop; a target fills at the limit on a trade-through of band.through_ticks; otherwise the time exit. Outcome codes: 1 target, -1 stop, 0 time."""
import numpy as np
from fills import TICK, dollars
TARGETS = (1.0, 2.0, 3.0)


def activity_label(sec, px, t_dec, H, u):
    """Returns (log_range_rel, touched_up, touched_dn, timeout) over [t_dec, t_dec + H*60]. The reference price is the last print STRICTLY before t_dec (a print stamped exactly at t_dec belongs to the
    minute that starts at t_dec, i.e. after the decision, as in the minute layer; fixed 2026-11-16 after Hydrogen's review, step 1 used 'at or before')."""
    i0 = np.searchsorted(sec, t_dec, side='left'); i1 = np.searchsorted(sec, t_dec + H * 60, side='right')
    if i1 <= i0 or i0 == 0: return np.nan, False, False, True
    p0 = px[i0 - 1]; w = px[i0:i1]
    hi, lo = w.max(), w.min(); rng = max(hi, p0) - min(lo, p0)
    up = hi >= p0 + u; dn = lo <= p0 - u
    return float(np.log(max(rng, TICK) / p0)), bool(up), bool(dn), bool(not up and not dn)


def trade_label(sec, px, t_dec, H, u, side, k, band, rth):
    """One side, one target multiple. Returns dict(outcome, entry, exit, dollars, t_entry, t_exit) or None when no print exists after the delay inside the window."""
    t_ent = t_dec + band.delay_s; t_end = t_dec + H * 60
    ie = np.searchsorted(sec, t_ent, side='left')
    if ie >= len(sec) or sec[ie] > t_end: return None
    slip = band.slip(rth); entry = px[ie] + side * slip
    stop = entry - side * u; tgt = entry + side * k * u; thr = band.through_ticks * TICK
    iend = np.searchsorted(sec, t_end, side='left')        # prints strictly before the vertical barrier can trigger a stop or a target
    w = px[ie + 1:iend]
    if side > 0: s_hit = np.flatnonzero(w <= stop); t_hit = np.flatnonzero(w >= tgt + thr)
    else: s_hit = np.flatnonzero(w >= stop); t_hit = np.flatnonzero(w <= tgt - thr)
    fs = s_hit[0] if len(s_hit) else None; ft = t_hit[0] if len(t_hit) else None
    if fs is not None and (ft is None or fs <= ft):           # a print can only be one price, so equal indices cannot both trigger; <= keeps the stop first by convention
        j = ie + 1 + fs; ex = px[j] - side * slip; out = -1
    elif ft is not None:
        j = ie + 1 + ft; ex = tgt; out = 1
    else:
        j = min(iend, len(px) - 1); ex = px[j] - side * slip; out = 0
    return dict(outcome=out, entry=float(entry), exit=float(ex), dollars=float(dollars(side, entry, ex)), t_entry=float(sec[ie]), t_exit=float(sec[j]))


def excursions(sec, px, t_dec, H, u, side, band):
    """Maximum favourable / adverse excursion in u units over the window after the delayed entry (no barriers). Returns (mfe_u, mae_u) or None."""
    t_ent = t_dec + band.delay_s; ie = np.searchsorted(sec, t_ent, side='left'); iend = np.searchsorted(sec, t_dec + H * 60, side='left')
    if ie >= len(sec) or ie >= iend: return None
    w = px[ie:iend]; e = px[ie]
    fav = side * (w - e); return float(fav.max() / u), float(-fav.min() / u)
