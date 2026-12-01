"""Statistical Edge Model v3: HIGHER-TIMEFRAME inputs (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md section 3; register row 237).
User, 2026-12-01: "consider multiple days on a bigger time frame ... like a four hour timeframe ... how the market has moved, where it is
today, is it getting ready to move in a different direction".

All windows are ROLLING and end at the decision minute (never clock-aligned 4-hour bars, never a session boundary). Window lengths count
TRADED minutes (bars), so the 17:00-18:00 halt and weekends are skipped, not counted: 4 h = 240 bars, 1 trading day = 1380 bars (23 h).
Causal (cv-118): a value at an event uses bars with start <= the event's bar_ts (that bar closed at the decision time). ADR20 is prior
sessions only (events.adr20_by_session). No outcome is read.

Prices: the stitched series carries RAW contract prices, so a quarterly roll is a fake jump. Every input here uses a ROLL-ADJUSTED price
rebuilt from minute-to-minute changes with the change across a contract switch set to 0 (difference back-adjustment). Volume-weighted
prices use that adjusted price. Ranges / highs / lows use the adjusted high / low (raw high/low minus the same cumulative roll offset).

Inputs (ADR20 units unless stated):
  trend      htf_ret_4h, htf_ret_1d, htf_ret_3d, htf_ret_5d, htf_ret_20d; htf_vwap20d_slope_1d (change of the 20-day volume-weighted price
             over the last day); htf_up_blocks / htf_dn_blocks (rolling 4-hour blocks closing up / down in a row, newest first)
  structure  htf_hh_hl / htf_lh_ll (of the last 6 rolling 4-hour blocks: count of the 5 newer-vs-older comparisons making a higher high AND
             higher low / a lower high AND lower low); htf_pos_5d, htf_pos_20d (0 = at the low of the window, 1 = at the high);
             htf_min_since_hi_5d / _lo_5d / _hi_20d / _lo_20d (traded minutes since that high / low)
  stretch    htf_z_vwap20d ((price - 20-day volume-weighted price) / 20-day sd of price); htf_ret_4h_z, htf_ret_1d_z (the move / its own
             sd over the last 60 trading days, sampled every minute like the live reading, cv-028)
  coiling    htf_range_5d_20d (5-day range / 20-day range); htf_range_4h_rel (last 4-hour range / median 4-hour range of the last 60
             trading days)
Writes scratch/stat_model/features_htf_<ROOT>.parquet (one row per event, keyed by decision_ts).
Usage: scratch/.venv/bin/python scripts/stat_model/features_htf.py --root NQ [--selftest]"""
import argparse
import os
import sys

import numba
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import features_bars as FB  # noqa: E402

H4, D1 = 240, 1380
EPS = 1e-9


@numba.njit(cache=True)
def bars_since_extreme(x, w, is_max):
    """For each i: i - (index of the max (or min) of x[i-w+1 .. i]); NaN until w bars exist. O(n) monotonic deque; ties -> newest."""
    n = len(x)
    out = np.full(n, np.nan)
    dq = np.empty(n, np.int64)
    head, tail = 0, 0
    for i in range(n):
        v = x[i]
        while tail > head and ((x[dq[tail - 1]] <= v) if is_max else (x[dq[tail - 1]] >= v)):
            tail -= 1
        dq[tail] = i
        tail += 1
        while dq[head] <= i - w:
            head += 1
        if i >= w - 1:
            out[i] = i - dq[head]
    return out


def adjusted(st):
    """Roll-adjusted close / high / low: cumulative minute changes with the change across a contract switch removed."""
    same = st.contract.eq(st.contract.shift()).to_numpy()
    raw = st.close.to_numpy(float)
    d = np.diff(raw, prepend=raw[0])
    d[~same] = 0.0
    d[0] = 0.0
    adj_c = raw[0] + np.cumsum(d)
    off = raw - adj_c                                   # constant within a contract
    return adj_c, st.high.to_numpy(float) - off, st.low.to_numpy(float) - off


def blocks(c, h, lo, k=6):
    """Rolling 4-hour blocks ending now: block j covers bars [i-240(j+1)+1, i-240j]. Returns per-bar arrays of shape (n, k)."""
    hs, ls = pd.Series(h).rolling(H4, min_periods=H4).max(), pd.Series(lo).rolling(H4, min_periods=H4).min()
    cs = pd.Series(c)
    BH = np.column_stack([hs.shift(H4 * j).to_numpy() for j in range(k)])
    BL = np.column_stack([ls.shift(H4 * j).to_numpy() for j in range(k)])
    BC = np.column_stack([cs.shift(H4 * j).to_numpy() for j in range(k + 1)])   # close of block j = close at its last bar; j=k gives the open ref
    return BH, BL, BC


def run_len(mask):
    """Count of leading True values per row (newest first)."""
    out = np.zeros(mask.shape[0])
    alive = np.ones(mask.shape[0], bool)
    for j in range(mask.shape[1]):
        alive &= mask[:, j]
        out += alive
    return out


def compute(st):
    c, h, lo = adjusted(st)
    a = st.adr20.to_numpy(float)
    v = st.volume.to_numpy(float)
    f = {}
    cs = pd.Series(c)
    for name, k in (('4h', H4), ('1d', D1), ('3d', 3 * D1), ('5d', 5 * D1), ('20d', 20 * D1)):
        f[f'htf_ret_{name}'] = (c - cs.shift(k).to_numpy()) / a
    tp = (h + lo + c) / 3.0
    W20 = 20 * D1
    pv = pd.Series(tp * v).rolling(W20, min_periods=W20 // 2).sum().to_numpy()
    vv = pd.Series(v).rolling(W20, min_periods=W20 // 2).sum().to_numpy()
    vw = pv / (vv + EPS)
    sd = cs.rolling(W20, min_periods=W20 // 2).std().to_numpy()
    f['htf_z_vwap20d'] = (c - vw) / (sd + EPS)
    f['htf_vwap20d_slope_1d'] = (vw - pd.Series(vw).shift(D1).to_numpy()) / a
    BH, BL, BC = blocks(c, h, lo)
    up = BC[:, :-1] > BC[:, 1:]
    dn = BC[:, :-1] < BC[:, 1:]
    valid = ~np.isnan(BC).any(axis=1)
    f['htf_up_blocks'] = np.where(valid, run_len(up), np.nan)
    f['htf_dn_blocks'] = np.where(valid, run_len(dn), np.nan)
    hh = (BH[:, :-1] > BH[:, 1:]) & (BL[:, :-1] > BL[:, 1:])
    ll = (BH[:, :-1] < BH[:, 1:]) & (BL[:, :-1] < BL[:, 1:])
    vb = ~np.isnan(BH).any(axis=1)
    f['htf_hh_hl'] = np.where(vb, hh.sum(axis=1), np.nan)
    f['htf_lh_ll'] = np.where(vb, ll.sum(axis=1), np.nan)
    for name, k in (('5d', 5 * D1), ('20d', W20)):
        hi = pd.Series(h).rolling(k, min_periods=k).max().to_numpy()
        lw = pd.Series(lo).rolling(k, min_periods=k).min().to_numpy()
        f[f'htf_pos_{name}'] = (c - lw) / (hi - lw + EPS)
        f[f'htf_min_since_hi_{name}'] = bars_since_extreme(h, k, True)
        f[f'htf_min_since_lo_{name}'] = bars_since_extreme(lo, k, False)
        f[f'_range_{name}'] = hi - lw
    f['htf_range_5d_20d'] = f.pop('_range_5d') / (f.pop('_range_20d') + EPS)
    W60 = 60 * D1
    for name in ('4h', '1d'):
        r = f[f'htf_ret_{name}']
        f[f'htf_ret_{name}_z'] = r / (pd.Series(r).rolling(W60, min_periods=W60 // 2).std().to_numpy() + EPS)
    r4 = (pd.Series(h).rolling(H4, min_periods=H4).max() - pd.Series(lo).rolling(H4, min_periods=H4).min())
    # median of the 4-hour range over 60 days, sampled hourly (a per-minute rolling median over 82,800 bars is slow; hourly is the same
    # distribution at 1/60 the cost), shifted so the current bar is not in its own reference
    hourly = r4.iloc[::60]
    med = hourly.rolling(W60 // 60, min_periods=W60 // 120).median().shift(1)
    f['htf_range_4h_rel'] = r4.to_numpy() / (med.reindex(r4.index).ffill().to_numpy() + EPS)
    return pd.DataFrame(f, index=st.index)


def build(root):
    ev = pd.read_parquet(os.path.join(FB.SM, f'events_{root}.parquet'))
    st = FB.load_stitched(root)
    F = compute(st)
    out = pd.concat([ev[['decision_ts']].reset_index(drop=True), FB.at(F, pd.DatetimeIndex(ev.bar_ts)).astype('float32')], axis=1)
    out.to_parquet(os.path.join(FB.SM, f'features_htf_{root}.parquet'), index=False)
    return out


def selftest():
    """Synthetic checks: roll jump removed; bars_since_extreme vs brute force; causality (a future spike changes nothing earlier)."""
    rng = np.random.default_rng(0)
    x = rng.normal(size=3000).cumsum()
    for w in (5, 50, 700):
        for is_max in (True, False):
            got = bars_since_extreme(x, w, is_max)
            for i in range(w - 1, len(x), 37):
                seg = x[i - w + 1:i + 1]
                j = (len(seg) - 1 - (np.argmax(seg[::-1]) if is_max else np.argmin(seg[::-1])))
                assert got[i] == len(seg) - 1 - j, (w, is_max, i)
    n = 30 * D1
    idx = pd.date_range('2020-01-01', periods=n, freq='min', tz='UTC')
    p = 1000 + rng.normal(scale=0.5, size=n).cumsum()
    st = pd.DataFrame({'contract': np.where(np.arange(n) < n // 2, 'A', 'B'), 'close': p, 'high': p + 0.5, 'low': p - 0.5,
                       'volume': rng.integers(1, 100, n), 'adr20': 20.0}, index=idx)
    st.loc[st.contract == 'B', ['close', 'high', 'low']] += 300.0                  # fake roll jump
    c, _, _ = adjusted(st)
    assert abs((c[n // 2] - c[n // 2 - 1]) - 0.0) < 1e-9, 'roll jump not removed'
    F1 = compute(st)
    st2 = st.copy()
    st2.iloc[-100:, st2.columns.get_indexer(['close', 'high', 'low'])] += 50.0      # future spike
    F2 = compute(st2)
    pre = F1.iloc[:-100]
    assert np.allclose(pre.to_numpy(), F2.iloc[:-100].to_numpy(), equal_nan=True), 'lookahead: a future bar changed an earlier value'
    print('selftest OK:', F1.shape, 'non-NaN at end:', F1.iloc[-1].notna().sum(), 'of', F1.shape[1])


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='NQ')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        selftest()
    else:
        F = build(a.root)
        print(F.shape, 'most-missing:', F.isna().mean().sort_values(ascending=False).head(6).round(3).to_dict())
        print(F.describe().T[['mean', '50%', 'min', 'max']].round(3).to_string())
