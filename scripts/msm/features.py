"""Head 1 slice inputs (docs/MSM_HEAD1_PREREG_20261116.md section 4). ONE implementation, used by research and (later) the live sidecar. Every input uses only 1-minute bars whose minute has CLOSED
before the decision time t (bars stamped at their start: a bar starting at s is usable iff s + 60 <= t, cv-118) and prior sessions. Reads no outcome.
Usage (research): scratch/.venv/bin/python scripts/msm/features.py -> scratch/msm/features/head1_rth.parquet (one row per event in scratch/msm/events/events_rth.parquet)"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store
RTH_A = store.RTH_OPEN_S; RTH_B = store.RTH_CLOSE_S
B_COLS = ['b_prev_range', 'b_har5', 'b_har22', 'b_last30', 'b_sofar', 'b_clock', 'b_clock2']
X_COLS = ['x_sigma', 'x_accel', 'x_ret30', 'x_absret30', 'x_vol30rel', 'x_imb30', 'x_dow', 'x_cusum_dir']


def _rng(h, l):
    return float(h.max() - l.min()) if len(h) else np.nan


def session_inputs(mb, t, price, sigma, cusum_dir, prior):
    """mb: the session's minute bars (columns sec, h, l, c, v, buy, sell) sorted by sec; t: decision secs; prior: dict(prev_range, har5, har22, vol_profiles = list of prior sessions' per-minute volume Series indexed by sec)."""
    usable = mb[mb.sec + 60 <= t]
    w30 = usable[usable.sec >= t - 1800]; w5 = usable[usable.sec >= t - 300]; rth = usable[usable.sec >= RTH_A]
    r30 = _rng(w30.h, w30.l); r5 = _rng(w5.h, w5.l); rs = _rng(rth.h, rth.l)
    lg = lambda x: float(np.log(max(x, store_tick) / price)) if np.isfinite(x) else np.nan
    c_then = usable[usable.sec <= t - 1800 - 60].c
    ret30 = float(np.log(price / c_then.iloc[-1]) / (sigma * np.sqrt(30))) if len(c_then) and sigma > 0 else np.nan
    v30 = float(w30.v.sum())
    ref = [p.reindex(np.arange(t - 1800, t, 60)).fillna(0).sum() for p in prior['vol_profiles']]
    vrel = float(np.log((v30 + 1) / (np.mean(ref) + 1))) if ref else np.nan
    clock = (t - RTH_A) / 60.0
    return {'b_prev_range': prior['prev_range'], 'b_har5': prior['har5'], 'b_har22': prior['har22'], 'b_last30': lg(r30), 'b_sofar': lg(rs), 'b_clock': clock, 'b_clock2': clock * clock,
            'x_sigma': float(np.log(sigma)) if sigma > 0 else np.nan, 'x_accel': float(np.log(max(r5, store_tick) / max(r30, store_tick))) if np.isfinite(r30) else np.nan,
            'x_ret30': ret30, 'x_absret30': abs(ret30) if np.isfinite(ret30) else np.nan, 'x_vol30rel': vrel, 'x_imb30': float((w30.buy.sum() - w30.sell.sum()) / v30) if v30 > 0 else 0.0,
            'x_cusum_dir': cusum_dir}


store_tick = 0.25


def build(events, minutes):
    """events: DataFrame (date, dec_sec, kind, cusum_dir, sigma, close); minutes: NQ_minutes DataFrame. Returns one row per event with B_COLS + X_COLS."""
    rows = []; ranges = {}; profiles = {}
    dates = sorted(minutes.date.unique())
    by = {d: g.sort_values('sec') for d, g in minutes.groupby('date')}
    for d in dates:
        g = by[d]; r = g[(g.sec >= RTH_A) & (g.sec < RTH_B)]
        if len(r): ranges[d] = (float(r.h.max() - r.l.min()), float(r.c.iloc[-1]))
        profiles[d] = g.set_index('sec').v
    ev_by = {d: e for d, e in events.groupby('date')}
    for i, d in enumerate(dates):
        if d not in ev_by: continue
        prev = [x for x in dates[:i] if x in ranges]
        if len(prev) < 22: continue
        rel = lambda xs: float(np.log(np.mean([ranges[x][0] for x in xs]) / ranges[xs[-1]][1]))
        prior = dict(prev_range=rel(prev[-1:]), har5=rel(prev[-5:]), har22=rel(prev[-22:]), vol_profiles=[profiles[x] for x in prev[-20:]])
        dow = pd.Timestamp(d).dayofweek
        for e in ev_by[d].itertuples():
            f = session_inputs(by[d], e.dec_sec, e.close, e.sigma, e.cusum_dir, prior); f.update(date=d, dec_sec=e.dec_sec, kind=e.kind, x_dow=dow); rows.append(f)
    return pd.DataFrame(rows)


if __name__ == '__main__':
    TAG = os.environ.get('MSM_TAG', ''); ev = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'events', f'events_rth{TAG}.parquet'))
    mn = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    out = build(ev, mn); os.makedirs(os.path.join(store.ROOT, 'scratch', 'msm', 'features'), exist_ok=True)
    store.atomic_write(os.path.join(store.ROOT, 'scratch', 'msm', 'features', f'head1_rth{TAG}.parquet'), lambda t: out.to_parquet(t)); print('rows', len(out), 'dates', out.date.nunique(), 'missing share', out[B_COLS + X_COLS].isna().mean().round(4).to_dict())
