"""Synthetic checks of scripts/quant/panel.py (no market data read; cv-120). Run: scratch/.venv/bin/python scripts/quant/test_panel.py
Prints one JSON line per check and exits 1 on any failure."""
import json
import os
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel as P  # noqa: E402

RESULTS = []
ET = P.ET


def check(name, ok, **info):
    RESULTS.append(bool(ok))
    print(json.dumps(dict(test=name, ok=bool(ok), **info), default=str))


def minutes(day, start='18:00', end='16:59', price=100.0, step=0.25, prev_evening=True):
    """One synthetic session of 1-minute bars (bar START stamps, UTC index) for trade date `day`; close rises by `step` per bar."""
    d = pd.Timestamp(day)
    t0 = pd.Timestamp(f'{(d - pd.Timedelta(days=1)).date() if prev_evening else d.date()} {start}', tz=ET)
    t1 = pd.Timestamp(f'{d.date()} {end}', tz=ET)
    idx = pd.date_range(t0, t1, freq='1min').tz_convert('UTC')
    idx = idx[(idx.tz_convert(ET).hour != 17)]                              # the 17:00-17:59 break
    c = price + step * np.arange(len(idx))
    df = pd.DataFrame({'open': c - step, 'high': c, 'low': c - step, 'close': c, 'volume': 10}, index=idx)
    df.index.name = 'ts_utc'
    return df


def test_trade_date_and_mark():
    m = P.minutes_frame(minutes('2024-03-05'))
    check('trade_date: 18:00 ET belongs to the next day', (m.trade_date == pd.Timestamp('2024-03-05')).all())
    d = P.contract_daily(m, 'XH24', '16:00').iloc[0]
    ms = pd.Timestamp(d.mark_start_utc).tz_convert(ET)
    exp_close = m.close[m.index.tz_convert(ET) == pd.Timestamp('2024-03-05 15:59', tz=ET)].iloc[0]
    check('mark = close of the bar starting T-1min (never the bar stamped T, cv-118)',
          ms.strftime('%H:%M') == '15:59' and d.mark == exp_close, mark_start=ms.strftime('%H:%M'))
    m2 = P.minutes_frame(minutes('2024-03-05').drop(index=minutes('2024-03-05').index[
        (minutes('2024-03-05').index.tz_convert(ET) >= pd.Timestamp('2024-03-05 15:40', tz=ET))
        & (minutes('2024-03-05').index.tz_convert(ET) <= pd.Timestamp('2024-03-05 15:59', tz=ET))]))
    d2 = P.contract_daily(m2, 'XH24', '16:00').iloc[0]
    check('no bar inside [T-15, T-1] -> no mark (no stale fill)', pd.isna(d2.mark))


def test_early_and_missing():
    sess = {pd.Timestamp('2024-07-03'), pd.Timestamp('2024-07-05')}
    frames = []
    for day, end in (('2024-07-03', '12:59'), ('2024-07-04', '12:00'), ('2024-07-05', '11:00')):
        frames.append(P.contract_daily(P.minutes_frame(minutes(day, end=end)), 'XU24', '16:00'))
    D = P.fill_early_marks(pd.concat(frames, ignore_index=True), early=set(), sessions=sess).set_index('trade_date')
    check('published early close (last bar 12:59) -> EARLY_CLOSE, mark = session last',
          D.loc['2024-07-03', 'mark_kind'] == 'EARLY_CLOSE' and D.loc['2024-07-03', 'mark'] == D.loc['2024-07-03', 'sess_last'])
    check('trading on a non-session day -> NON_SESSION, no mark', D.loc['2024-07-04', 'mark_kind'] == 'NON_SESSION' and pd.isna(D.loc['2024-07-04', 'mark']))
    check('session ending at an unpublished time (outage) -> MISSING, no mark', D.loc['2024-07-05', 'mark_kind'] == 'MISSING' and pd.isna(D.loc['2024-07-05', 'mark']))


def synthetic_roll(n=30, roll_at=15, carry=1.01, drop_b_prev=False, seed=0):
    """True underlying path S; contract A = S, contract B = S*carry; the front switches A -> B at day `roll_at`."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range('2024-01-02', periods=n)
    S = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    rows = [{'trade_date': d, 'contract': 'A', 'mark': S[i]} for i, d in enumerate(days)]
    rows += [{'trade_date': d, 'contract': 'B', 'mark': S[i] * carry} for i, d in enumerate(days)
             if i >= roll_at - 3 and not (drop_b_prev and i == roll_at - 1)]
    D = P.add_prev(pd.DataFrame(rows), 'trade_date', 'mark')
    cal = pd.DataFrame({'trade_date': days, 'contract': ['A' if i < roll_at else 'B' for i in range(n)]})
    return P.chain(cal.merge(D, on=['trade_date', 'contract'], how='left'), 'trade_date', 'mark'), S, days


def test_chain():
    f, S, days = synthetic_roll()
    check('px_ratio reproduces the true path across the roll (ratio-adjusted, causal)', np.allclose(f.px_ratio.to_numpy(), S / S[0]))
    r = f[f.roll]
    check('exactly one roll row, at the switch', len(r) == 1 and r.trade_date.iloc[0] == days[15])
    check('roll-row pts = the NEW contract\'s own move', np.isclose(r.pts.iloc[0], (S[15] - S[14]) * 1.01))
    check('roll_gap_pts = new minus old at the previous mark', np.isclose(r.roll_gap_pts.iloc[0], S[14] * 1.01 - S[14]))
    g, _, _ = synthetic_roll(drop_b_prev=True)
    rr = g[g.trade_date == days[15]]
    check('new contract without a mark at the panel\'s previous date -> ret NaN + ret_break (no double count)',
          bool(rr.ret_break.iloc[0]) and pd.isna(rr.ret.iloc[0]))
    _, S2, d2 = synthetic_roll()                                              # one missing mark mid-contract (day 5)
    D = P.add_prev(pd.DataFrame([{'trade_date': d, 'contract': 'A', 'mark': (np.nan if i == 5 else S2[i])} for i, d in enumerate(d2)]), 'trade_date', 'mark')
    cal = pd.DataFrame({'trade_date': d2, 'contract': 'A'})
    k = P.chain(cal.merge(D, on=['trade_date', 'contract'], how='left'), 'trade_date', 'mark')
    check('a missing mark mid-contract: next return spans both days, path still exact, no break',
          np.allclose(k.px_ratio.to_numpy()[6:], S2[6:] / S2[0]) and not k.ret_break.any())


def test_vx_expiry():
    s, _ = P.calendar_info('XCBF', '2018-01-01', '2027-12-31')
    cases = {'VXF21': '2021-01-20', 'VXH19': '2019-03-19', 'VXM24': '2024-06-18', 'VXZ23': '2023-12-20'}
    got = {c: str(P.vx_expiry(c, s).date()) for c in cases}
    check('VX expiry rule incl. holiday shifts (Good Friday 2019-04-19, Juneteenth 2024)', got == cases, got=got)


def test_load_and_asof():
    tmp = tempfile.mkdtemp()
    old = P.OUT
    P.OUT = tmp
    try:
        idx = pd.DatetimeIndex(['2016-01-04', '2020-01-02', '2025-06-02'], name='trade_date')
        df = pd.DataFrame({'mark': [1.0, 2.0, 3.0], 'avail_utc': pd.to_datetime(['2016-01-04 21:00', '2020-01-02 21:00', '2025-06-02 20:00'], utc=True)}, index=idx)
        df = P.flag_windows(df.reset_index(), 'trade_date', 'NQ').set_index('trade_date')
        df.to_parquet(os.path.join(tmp, 'daily_NQ.parquet'))
        a = P.load('NQ')
        b = P.load('NQ', allow=('sealed', 'vault'))
        check('load() drops vault + sealed rows by default', list(a.mark) == [2.0] and len(b) == 3)
        q = P.asof(b, pd.Timestamp('2020-01-02 20:59', tz='UTC'))
        check('asof(): a row is invisible before its avail_utc', list(q.mark) == [1.0])
    finally:
        P.OUT = old


def test_hour_boundaries():
    idx = pd.date_range('2024-03-10 05:00', '2024-03-10 09:00', freq='1min', tz='UTC')   # spans the US DST switch (07:00 UTC)
    same = (idx.floor('h').tz_convert(ET) == idx.tz_convert(ET).floor('h', nonexistent='shift_forward', ambiguous=False)).all()
    check('UTC hour floor == ET hour floor across DST (hourly bars use UTC hours)', bool(same))


def test_off_schedule():
    idx = pd.DatetimeIndex([pd.Timestamp(t, tz=ET) for t in ('2011-10-23 07:10', '2011-10-22 12:00', '2011-10-21 17:05', '2011-10-21 16:59',
                                                             '2011-10-23 18:00', '2011-10-24 10:00')]).tz_convert('UTC')
    got = list(P.off_schedule(idx))
    check('off-schedule bars (Fri 17:00 -> Sun 18:00 ET) dropped, session bars kept', got == [True, True, True, False, False, False], got=got)


if __name__ == '__main__':
    for f in (test_trade_date_and_mark, test_early_and_missing, test_chain, test_vx_expiry, test_load_and_asof, test_hour_boundaries, test_off_schedule):
        f()
    print(json.dumps(dict(summary='PASS' if all(RESULTS) else 'FAIL', passed=int(sum(RESULTS)), total=len(RESULTS))))
    sys.exit(0 if all(RESULTS) else 1)
