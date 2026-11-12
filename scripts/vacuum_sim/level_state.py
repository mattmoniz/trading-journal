"""Level-versus-own-usual-hour helpers (task S8a, amendment A20, written 2026-11-11). Numpy only. No price outcome is read here.
prev = a list with one (hours, values) pair of arrays per prior session (window bars only). Nothing in this module knows about n0: callers pass window bars of ONE session only."""
import numpy as np

def hour_ref(prev):
    """dict hour -> median of the finite values of all the prior sessions pooled in that hour."""
    hs = []; vs = []
    for h, v in prev:
        h = np.asarray(h); v = np.asarray(v, float); m = np.isfinite(v); hs.append(h[m]); vs.append(v[m])
    if not hs: return {}
    h = np.concatenate(hs); v = np.concatenate(vs); out = {}
    for g in np.unique(h): out[int(g)] = float(np.median(v[h == g]))
    return out

def rel_level(values, hours, ref):
    """values / ref[hour] per bar; NaN where the hour has no reference, where the value is not finite, or where the quotient is not finite."""
    values = np.asarray(values, float); hours = np.asarray(hours); r = np.array([ref.get(int(g), np.nan) for g in hours], float)
    with np.errstate(divide='ignore', invalid='ignore'): out = values / r
    out[~np.isfinite(values) | ~np.isfinite(out)] = np.nan
    return out

def run_length(state):
    """Number of consecutive True bars ending at each index (0 where False)."""
    state = np.asarray(state, bool); out = np.zeros(len(state), int); r = 0
    for i, s in enumerate(state):
        r = r + 1 if s else 0; out[i] = r
    return out

def stay_share(state, valid, t, k):
    """Share of the NEXT k valid bars after index t (in index order: t+1 .. t+k when every bar is valid) where state is True; None if fewer than k valid bars remain."""
    state = np.asarray(state, bool); valid = np.asarray(valid, bool)
    nxt = np.where(valid[t + 1:])[0]
    if len(nxt) < k: return None
    return float(np.mean(state[t + 1 + nxt[:k]]))

def stay_share_all(state, valid, k):
    """stay_share for every index t at once (NaN where stay_share is None); identical results, vectorised."""
    state = np.asarray(state, bool); valid = np.asarray(valid, bool); n = len(state); vi = np.where(valid)[0]; m = len(vi)
    cs = np.r_[0, np.cumsum(state[vi].astype(int))]; pos = np.searchsorted(vi, np.arange(n), side='right'); out = np.full(n, np.nan); ok = pos + k <= m
    out[ok] = (cs[pos[ok] + k] - cs[pos[ok]]) / k
    return out

def gap_inside(valid, k):
    """Diagnostic: for each index t, True when the positional window t+1..t+k lies inside the array and holds an invalid bar (then 'next k valid bars' and 'positional window' differ)."""
    valid = np.asarray(valid, bool); n = len(valid); bad = np.r_[0, np.cumsum(~valid)]; out = np.zeros(n, bool)
    for t in range(n):
        if t + k <= n - 1: out[t] = (bad[t + k + 1] - bad[t + 1]) > 0
    return out
