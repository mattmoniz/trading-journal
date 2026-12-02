"""Trading halts for the v3 all-hours labels (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md section 7 H; register row 237).
CME equity-index futures stop trading:
  - 17:00-18:00 ET every day (the session end) and over the weekend;
  - 16:15-16:30 ET every weekday until trade date 2021-06-28 (the old daily maintenance halt; ended with CME's 2021-06-28 change);
  - early on holiday / special sessions (13:00 / 13:15 ET closes; 2018-12-05 at 09:30; 2021-04-02 at 09:15): the session simply ends early.
A label is cut at the FIRST halt after its fill, at the last trade before that halt + 1 s, and never holds through one.
`halt_caps_s` is the ONE rule (labels_v2 uses it); `--write` writes scratch/stat_model/halt_calendar_<ROOT>.csv from the 1-minute bars and
asserts the rule against them (no bars inside 16:15-16:29 on the pre-2021-06-28 weekdays, apart from a listed handful).
Usage: scratch/.venv/bin/python scripts/stat_model/halt_calendar.py --write --root NQ"""
import argparse
import datetime
import os
import zoneinfo

import numpy as np
import pandas as pd

ET = zoneinfo.ZoneInfo('America/New_York')
OLD_HALT_END = datetime.date(2021, 6, 28)                                            # first trade date WITHOUT the 16:15-16:30 halt
# Opus J164 M1: a session ending early is a SCHEDULED close only at the exchange's published early-close times (last 1-minute bar start):
# 12:59 / 13:00 / 13:14 ET holiday closes, 09:14 ET (Good Friday NFP mornings), 09:29 ET (national days of mourning 2018-12-05, 2025-01-09).
# Any other early end (an outage, or today's incomplete bar file) is SHORT_UNSCHEDULED: not a halt the market announced in advance.
SCHEDULED_EARLY_LAST_BAR = {'12:59', '13:00', '13:14', '09:14', '09:29'}
SM = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scratch', 'stat_model')


def has_1615_halt(d):
    dd = datetime.date.fromisoformat(str(d)[:10])
    return dd.weekday() < 5 and dd < OLD_HALT_END


def _et_s(d, hh, mm, open_us):
    dd = datetime.date.fromisoformat(str(d)[:10])
    return (datetime.datetime(dd.year, dd.month, dd.day, hh, mm, tzinfo=ET).timestamp() * 1e6 - open_us) / 1e6


def halt_caps_s(d, open_us, sec):
    """Cap times (seconds from the session open) of session d, ascending: the last trade before each halt + 1 s.
    `sec` = the session's trade times in seconds from its open (sorted)."""
    caps = []
    if len(sec) == 0:
        return caps
    if has_1615_halt(d):
        h0, h1 = _et_s(d, 16, 15, open_us), _et_s(d, 16, 30, open_us)
        before = sec[sec < h0]
        if len(before) and (sec >= h1).any():              # trading resumed at 16:30: an intra-session halt
            caps.append(float(before.max() + 1.0))
    caps.append(float(sec.max() + 1.0))                      # session end (17:00, or the early close), last trade + 1 s
    return caps


def first_cap_after(caps, t):
    for c in caps:
        if c > t:
            return c
    return None


def write(root):
    st = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['trade_date'])
    et = st.index.tz_convert(ET)
    m = et.hour * 60 + et.minute
    df = pd.DataFrame({'trade_date': st.trade_date.dt.date.to_numpy(), 'm': m, 'dow': et.dayofweek})
    rows, anomalies = [], []
    for d, g in df.groupby('trade_date'):
        last = int(g.m.iloc[-1])
        last_et = f'{last // 60:02d}:{last % 60:02d}'
        if has_1615_halt(d):
            inside = int(((g.m >= 975) & (g.m < 990)).sum())
            if inside:
                anomalies.append((str(d), inside))
            if (g.m >= 990).any() and (g.m < 975).any():
                rows.append((str(d), '16:15', 'DAILY_1615_HALT'))
        kind = 'SESSION_END' if last >= 16 * 60 + 58 else ('EARLY_CLOSE' if last_et in SCHEDULED_EARLY_LAST_BAR else 'SHORT_UNSCHEDULED')
        rows.append((str(d), last_et, kind))
    out = pd.DataFrame(rows, columns=['trade_date', 'last_bar_or_halt_et', 'kind'])
    out.to_csv(os.path.join(SM, f'halt_calendar_{root}.csv'), index=False)
    n1615 = (out.kind == 'DAILY_1615_HALT').sum()
    early = out[out.kind == 'EARLY_CLOSE']
    print(root, 'sessions', out.trade_date.nunique(), '| 16:15 halts', n1615, '| early closes', len(early),
          '| pre-2021-06-28 sessions with bars inside 16:15-16:29:', anomalies)
    print('  special early closes present:', early[early.trade_date.isin(['2018-12-05', '2021-04-02'])].values.tolist())
    assert len(anomalies) <= 10, f'too many bars inside the old 16:15 halt: {anomalies[:20]}'
    assert not out[(out.kind == 'DAILY_1615_HALT') & (out.trade_date >= str(OLD_HALT_END))].shape[0]
    return out


def selftest():
    open_us = int(datetime.datetime(2019, 3, 4, 18, 0, tzinfo=ET).timestamp() * 1e6)          # session of trade date 2019-03-05 (Tue)
    s1614, s1631, s1659 = _et_s('2019-03-05', 16, 14, open_us), _et_s('2019-03-05', 16, 31, open_us), _et_s('2019-03-05', 16, 59, open_us)
    sec = np.array([10.0, s1614 + 20, s1631, s1659 + 30])
    caps = halt_caps_s('2019-03-05', open_us, sec)
    assert caps == [s1614 + 21, s1659 + 31], caps
    assert first_cap_after(caps, 5.0) == s1614 + 21 and first_cap_after(caps, s1631) == s1659 + 31
    open2 = int(datetime.datetime(2022, 3, 7, 18, 0, tzinfo=ET).timestamp() * 1e6)
    sec2 = np.array([10.0, _et_s('2022-03-08', 16, 20, open2), _et_s('2022-03-08', 16, 59, open2)])
    assert len(halt_caps_s('2022-03-08', open2, sec2)) == 1                                   # no 16:15 halt after 2021-06-28
    print('selftest OK')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--write', action='store_true'); ap.add_argument('--root', default='NQ')
    ap.add_argument('--selftest', action='store_true'); a = ap.parse_args()
    if a.selftest:
        selftest()
    if a.write:
        write(a.root)
