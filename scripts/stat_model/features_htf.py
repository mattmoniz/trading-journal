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
  stretch    htf_z_vwap20d ((price - 20-day volume-weighted price) / 20-day sd of price)
             (htf_ret_4h_z / htf_ret_1d_z dropped 2026-12-01: rank-identical to the raw moves, prereg 7 J)
  coiling    htf_range_5d_20d (5-day range / 20-day range); htf_range_4h_rel (last 4-hour range / median 4-hour range of the last 60
             trading days)
  rolling    roll_vwap240_z, roll_delta_240, roll_d_hi240, roll_d_lo240, roll_min_since_hi240 / _lo240 (prereg section 3 / 7 J)
  halts      min_to_halt (minutes to the next scheduled halt, 7 H; halt_calendar.py)
Rolls (7 J / S4): across a contract switch the change is the new contract's own move (offset new - old measured at the same minute from
bars_1m), so the real halt / weekend gap at a roll is kept.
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


def roll_offsets(st):
    """S4 (v3 critique): at each contract switch, the offset new - old measured at the same minute from both contracts' own 1-minute bars
    (scratch/stat_model/bars_1m/<contract>.parquet), at the latest minute <= the old contract's last stitched bar where both traded.
    Returns {switch index: offset}; a switch whose files are unreadable or share no minute falls back to None (gap zeroed, reported)."""
    ct = st.contract.to_numpy()
    sw = np.flatnonzero(ct[1:] != ct[:-1]) + 1
    out, cache = {}, {}

    def bars(c):
        if c not in cache:
            try:
                cache[c] = pd.read_parquet(os.path.join(FB.SM, 'bars_1m', f'{c}.parquet'), columns=['close']).close
            except Exception:
                cache[c] = None
        return cache[c]
    for i in sw:
        o, n = bars(ct[i - 1]), bars(ct[i])
        if o is None or n is None:
            out[int(i)] = None
            continue
        j = o.index.intersection(n.index)
        j = j[j <= st.index[i - 1]]
        out[int(i)] = float(n.loc[j[-1]] - o.loc[j[-1]]) if len(j) else None
    return out


def adjusted(st, offsets=None):
    """Roll-adjusted close / high / low: cumulative minute changes; across a contract switch the change is the NEW contract's own move
    (raw change minus the measured new-old offset, S4), so the real halt / weekend gap at a roll is kept. Without an offset the change is 0."""
    same = st.contract.eq(st.contract.shift()).to_numpy()
    raw = st.close.to_numpy(float)
    d = np.diff(raw, prepend=raw[0])
    d[0] = 0.0
    for i in np.flatnonzero(~same):
        if i == 0:
            continue
        off = (offsets or {}).get(int(i))
        d[i] = (d[i] - off) if off is not None else 0.0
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


def compute(st, offsets=None):
    c, h, lo = adjusted(st, offsets)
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
    W60 = 60 * D1                                       # htf_ret_4h_z / htf_ret_1d_z dropped (rank-identical to the raw moves, prereg 7 J)
    r4 = (pd.Series(h).rolling(H4, min_periods=H4).max() - pd.Series(lo).rolling(H4, min_periods=H4).min())
    # median of the 4-hour range over 60 days, sampled hourly (a per-minute rolling median over 82,800 bars is slow; hourly is the same
    # distribution at 1/60 the cost), shifted so the current bar is not in its own reference
    hourly = r4.iloc[::60]
    med = hourly.rolling(W60 // 60, min_periods=W60 // 120).median().shift(1)
    f['htf_range_4h_rel'] = r4.to_numpy() / (med.reindex(r4.index).ffill().to_numpy() + EPS)
    # section 3 / 7 J rolling inputs (roll_*): 240-min volume-weighted price z, 240-min aggressor delta (delta_60 is already a v2 input),
    # distance to the rolling 240-min high / low and traded minutes since them
    pv4 = pd.Series(tp * v).rolling(H4, min_periods=H4 // 2).sum().to_numpy()
    vv4 = pd.Series(v).rolling(H4, min_periods=H4 // 2).sum().to_numpy()
    sd4 = cs.rolling(H4, min_periods=H4 // 2).std().to_numpy()
    f['roll_vwap240_z'] = (c - pv4 / (vv4 + EPS)) / (sd4 + EPS)
    buy, sell = st.ask_volume.to_numpy(float), st.bid_volume.to_numpy(float)
    f['roll_delta_240'] = (pd.Series(buy - sell).rolling(H4, min_periods=H4 // 2).sum().to_numpy()) / (vv4 + EPS)
    h4 = pd.Series(h).rolling(H4, min_periods=H4).max().to_numpy(); l4 = pd.Series(lo).rolling(H4, min_periods=H4).min().to_numpy()
    f['roll_d_hi240'] = (c - h4) / a
    f['roll_d_lo240'] = (c - l4) / a
    f['roll_min_since_hi240'] = bars_since_extreme(h, H4, True)
    f['roll_min_since_lo240'] = bars_since_extreme(lo, H4, False)
    return pd.DataFrame(f, index=st.index)


def min_to_halt(ev, root):
    """Minutes from each decision to the next scheduled halt (7 H; public in advance): 16:15 ET on pre-2021-06-28 weekdays, else the session
    end (17:00 ET, or the early close from halt_calendar_<root>.csv)."""
    import halt_calendar as HC
    cal = pd.read_csv(os.path.join(FB.SM, f'halt_calendar_{root}.csv'))
    end = cal[cal.kind.isin(['SESSION_END', 'EARLY_CLOSE'])].set_index('trade_date').last_bar_or_halt_et   # an unscheduled short session is not known in advance (M1)
    et = pd.to_datetime(ev.decision_ts, utc=True).dt.tz_convert('America/New_York')
    m = (et.dt.hour * 60 + et.dt.minute).to_numpy()
    td = ev.trade_date.dt.strftime('%Y-%m-%d')
    e = end.reindex(td).fillna('16:59').to_numpy()
    end_m = np.array([int(x[:2]) * 60 + int(x[3:]) + 1 for x in e])            # last bar start + 1 min
    m_rel = np.where(m >= 18 * 60, m - 24 * 60, m)                                 # evening minutes belong to the next trade date
    h1615 = np.array([HC.has_1615_halt(d) for d in td])
    end_rel = np.where(end_m >= 18 * 60, end_m - 24 * 60, end_m)
    nxt = np.where(h1615 & (m_rel < 16 * 60 + 15), np.minimum(16 * 60 + 15, end_rel), end_rel)
    return (nxt - m_rel).astype('float32')


def build(root):
    ev = pd.read_parquet(os.path.join(FB.SM, f'events_{root}.parquet'))
    st = FB.load_stitched(root)
    offs = roll_offsets(st)
    print(root, 'roll switches', len(offs), '| no measured offset (gap zeroed):', [st.index[i].date().isoformat() for i, o in offs.items() if o is None],
          '| offsets (pts) median %.2f max |.| %.2f' % (np.median([o for o in offs.values() if o is not None]), max(abs(o) for o in offs.values() if o is not None)))
    F = compute(st, offs)
    out = pd.concat([ev[['decision_ts']].reset_index(drop=True), FB.at(F, pd.DatetimeIndex(ev.bar_ts)).astype('float32')], axis=1)
    out['min_to_halt'] = min_to_halt(ev, root)
    out_p = os.path.join(FB.SM, f'features_htf_{root}.parquet')
    assert not os.path.islink(out_p), f'refusing to write through symlink: {out_p}'
    out.to_parquet(out_p, index=False)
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
    st['ask_volume'] = st.volume // 2; st['bid_volume'] = st.volume - st.ask_volume
    st.loc[st.contract == 'B', ['close', 'high', 'low']] += 300.0                  # fake roll jump
    c, _, _ = adjusted(st)
    assert abs((c[n // 2] - c[n // 2 - 1]) - 0.0) < 1e-9, 'roll jump not removed'
    real = p[n // 2] - p[n // 2 - 1]                                                # the true minute move across the switch
    c2, _, _ = adjusted(st, {n // 2: 300.0})
    assert abs((c2[n // 2] - c2[n // 2 - 1]) - real) < 1e-9, 'measured offset does not keep the real move'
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
