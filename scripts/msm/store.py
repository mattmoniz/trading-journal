"""Single access point to the market-state model's tick store (scripts/msm/tick_store.py writes it). Every msm script loads ticks through here.
A SESSION of trade date d = 18:00 ET of the previous calendar day through 17:00 ET of d (the convention of scripts/amt_tell_live/barbuilder.py). Times are returned as UTC microseconds and as
seconds since that session's 18:00 open (RTH open = 55800 s), computed with real time-zone conversion (DST-correct)."""
import os, json, datetime
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd, pyarrow.parquet as pq
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
TICKS = os.path.join(ROOT, 'scratch', 'msm', 'ticks')
ET = ZoneInfo('America/New_York')
RTH_OPEN_S, RTH_CLOSE_S = 55800, 79200          # 09:30 and 16:00 ET in seconds since the 18:00 open


def session_open_utc_us(d):
    """UTC microseconds of 18:00 ET on the calendar day before trade date d."""
    p = datetime.date.fromisoformat(d) - datetime.timedelta(days=1)
    t = datetime.datetime(p.year, p.month, p.day, 18, 0, tzinfo=ET)
    return int(t.timestamp() * 1_000_000)


def session_close_utc_us(d):
    dd = datetime.date.fromisoformat(d)
    return int(datetime.datetime(dd.year, dd.month, dd.day, 17, 0, tzinfo=ET).timestamp() * 1_000_000)


def day_meta(d, sym='NQ'):
    p = os.path.join(TICKS, sym, d + '.meta.json')
    return json.load(open(p)) if os.path.exists(p) else None


LIVE = {}      # (date, sym) -> an in-memory session frame supplied by the live sidecar (same columns and attrs as load_session returns); research never sets it


def load_session(d, sym='NQ'):
    """Ticks of the session of trade date d as a DataFrame (ts_us, price, size, side, nsub, sec), in file order. Returns None when the trade date's own file is missing.
    The evening part comes from the previous calendar day's file; if that file is missing, or holds ANOTHER contract (a roll between the two days), the session is returned without its evening and
    .attrs['evening_missing'] = True (.attrs['evening_other_contract'] says which). .attrs['code'] = the contract of the session."""
    if (d, sym) in LIVE: return LIVE[(d, sym)]
    dd = datetime.date.fromisoformat(d); prev = (dd - datetime.timedelta(days=1)).isoformat()
    fd = os.path.join(TICKS, sym, d + '.parquet'); fp = os.path.join(TICKS, sym, prev + '.parquet')
    if not os.path.exists(fd): return None
    a, b = session_open_utc_us(d), session_close_utc_us(d)
    md, mp = day_meta(d, sym), day_meta(prev, sym)
    other = bool(mp and not mp.get('missing') and md and mp.get('code') != md.get('code'))    # a roll between the two calendar days: the evening ticks are another contract
    parts = []; ev_missing = (not os.path.exists(fp)) or other
    for f in ([] if ev_missing else [fp]) + [fd]:
        t = pq.read_table(f).to_pandas(); parts.append(t[(t.ts_us >= a) & (t.ts_us < b)])
    s = pd.concat(parts, ignore_index=True)
    s['sec'] = (s.ts_us - a) / 1e6        # seconds since the 18:00 ET open (elapsed time; equals the wall-clock arithmetic of barbuilder.session_sec because a DST change happens at 02:00 ET on a Sunday morning, never inside a session)
    s.attrs['evening_missing'] = ev_missing; s.attrs['evening_other_contract'] = other; s.attrs['date'] = d; s.attrs['code'] = (md or {}).get('code')
    return s


def minute_bars(s):
    """1-minute bars from a session's ticks, stamped at the minute START (cv-118), keyed by seconds since the open of the minute start; buy / sell = exchange aggressor volume."""
    m = (s.sec // 60).astype(np.int64)
    g = s.assign(m=m, buy=np.where(s.side > 0, s['size'], 0), sell=np.where(s.side < 0, s['size'], 0)).groupby('m', sort=True)
    out = pd.DataFrame({'o': g.price.first(), 'h': g.price.max(), 'l': g.price.min(), 'c': g.price.last(), 'v': g['size'].sum(), 'buy': g.buy.sum(), 'sell': g.sell.sum(), 'n': g.price.size()})
    out.index = out.index * 60; out.index.name = 'sec'
    return out


def atomic_write(path, writer):
    """Write a file so that a kill mid-write can never leave a truncated file at `path` (Hydrogen nightly review): writer(tmp_path) writes, then an atomic rename."""
    tmp = path + '.tmp'
    writer(tmp)
    os.replace(tmp, path)


def trading_days(start, end):
    """NYSE trading sessions (RTH days) from start to end inclusive, as 'YYYY-MM-DD' (pandas_market_calendars; holidays and weekends excluded)."""
    import pandas_market_calendars as pmc
    return [d.date().isoformat() for d in pmc.get_calendar('NYSE').schedule(start_date=start, end_date=end).index]
