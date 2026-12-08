#!/usr/bin/env python3
"""Post-market DAY CARDS: one descriptive row per (market, session date), plus a per-date table.

Requested 2026-12-08. Descriptive only: no setup outcome (P&L, resolution, price outcome) is read or computed.

Stages:  build | nightly | selftest | show --date YYYY-MM-DD | checks
Outputs (main checkout scratch, which holds the data):
  /home/mmoniz/trading-journal/scratch/day_cards/cards.parquet   one row per (market, trade_date)
  /home/mmoniz/trading-journal/scratch/day_cards/days.parquet    one row per trade_date (VIX family, events, setup fire counts)

DATE RULES (hard): history 2016-10-01..2025-05-16, forward 2026-12-09 on. Bars dated 2025-05-17..2026-12-08 are never
read (filtered at read time via pyarrow filters, then asserted). Warm-up bars 2016-08-26..2016-09-30 (never the vault) are read only so the
first emitted rows have their 20-session ADR and 250-session history; they are not emitted. Rolling windows never
cross the gap: the forward segment is its own series (ADR20 NaN for its first 20 sessions, big/small flags NaN for
its first 100). Bars are stamped at their START; sessions run 18:00 ET (day before) to ~17:00 ET, trade_date = the
session's date. Prices are the stitched UNADJUSTED continuous series, so a roll session's gap is set NaN.

Run the data stages via:  scripts/msm/guard.sh 2000 <venv python> -I -W ignore scripts/edge_plan/day_cards.py build
"""
import argparse
import gc
import glob
import json
import os
import random
import sys
import datetime as dt

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

REPO = '/home/mmoniz/trading-journal'
OUT_DIR = REPO + '/scratch/day_cards'
CARDS = OUT_DIR + '/cards.parquet'
DAYS = OUT_DIR + '/days.parquet'
ROLL = REPO + '/scratch/quant/roll/stitched_1m_%s.parquet'
STAT = REPO + '/scratch/stat_model/stitched_1m_%s.parquet'
VX_GLOB = REPO + '/scratch/stat_model/bars_1m/VX*_FUT_CFE.parquet'
CPI_CSV = REPO + '/scripts/quant/data/us_cpi_empsit_release_dates_2016_2025.csv'
FOMC_CSV = REPO + '/scripts/quant/data/fomc_scheduled_2010_2025.csv'

HIST_START = pd.Timestamp('2016-10-01')
HIST_END = pd.Timestamp('2025-05-16')
FWD_START = pd.Timestamp('2026-12-09')
GAP_LO = pd.Timestamp('2025-05-17')
GAP_HI = pd.Timestamp('2026-12-08')
WARM_START = pd.Timestamp('2016-08-26')   # warm-up bars only (not emitted). 2026-12-08 Claude audit: was 2015-09-01, which read
# 2015-09..2016-08 bars that exist only as VAULT contracts in scratch/quant/roll (2010-2016 vault: one look each, the user's go per use);
# moved to the first non-vault date (stat_model store start). Cost: ADR20 / day type / big-small flags start later in late 2016 / early 2017.
ET = 'America/New_York'


def hm(h, mi):
    return h * 60 + mi


# market -> (source path, main window start minute-of-day ET, end minute (exclusive))
MARKETS = {
    'NQ': (ROLL % 'NQ', hm(9, 30), hm(16, 0)),
    'ES': (ROLL % 'ES', hm(9, 30), hm(16, 0)),
    'RTY': (ROLL % 'RTY', hm(9, 30), hm(16, 0)),
    'ZN': (ROLL % 'ZN', hm(8, 20), hm(15, 0)),
    '6E': (ROLL % '6E', hm(8, 20), hm(15, 0)),
    'GC': (STAT % 'GC', hm(8, 20), hm(13, 30)),
    'CL': (STAT % 'CL', hm(9, 0), hm(14, 30)),
    'VX': (None, hm(9, 30), hm(16, 15)),
}
SESSION_OPEN_M = hm(18, 0)    # session starts 18:00 ET (day before)
BAR_COLS = ['open', 'high', 'low', 'close', 'volume']


def in_gap(dates):
    d = pd.to_datetime(pd.Series(dates)).dt.normalize()
    return bool(((d >= GAP_LO) & (d <= GAP_HI)).any())


def assert_no_gap(dates, what):
    if in_gap(dates):
        raise RuntimeError('FORBIDDEN DATE: %s contains a date in 2025-05-17..2026-12-08' % what)


def last_complete_session(now_et=None):
    """Latest session date whose ~17:00 ET close has passed (session D closes 17:00 ET on D)."""
    if now_et is None:
        now_et = pd.Timestamp.now(tz=ET)
    return (now_et - pd.Timedelta(hours=17)).tz_localize(None).normalize()


def segment_filters(seg, lo=None, hi=None):
    """DNF pyarrow filters on trade_date. seg 'hist' or 'fwd'. Never overlaps the forbidden range."""
    if seg == 'hist':
        return [[('trade_date', '>=', lo or WARM_START), ('trade_date', '<=', HIST_END)]]
    f = [('trade_date', '>=', lo or FWD_START)]
    if hi is not None:
        f.append(('trade_date', '<=', hi))
    return [f]


def to_et_minutes(ts_utc):
    et = ts_utc.dt.tz_convert(ET)
    return (et.dt.hour * 60 + et.dt.minute).astype('int32')


def load_stitched(sym, seg, lo=None, hi=None):
    path = MARKETS[sym][0]
    cols = ['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date', 'ts_utc']
    t = pq.read_table(path, columns=cols, filters=segment_filters(seg, lo, hi))
    df = t.to_pandas(ignore_metadata=True)
    del t
    if df.empty:
        return df
    df['trade_date'] = pd.to_datetime(df['trade_date']).dt.normalize()
    df = df.sort_values('ts_utc', kind='stable').reset_index(drop=True)
    df['m'] = to_et_minutes(df['ts_utc'])
    assert_no_gap(df['trade_date'].unique(), sym + ' bars')
    return df.drop(columns=['ts_utc'])


def vx_bounds_utc(seg, lo=None, hi=None):
    """UTC instants bounding trade_dates: date D starts 18:00 ET on D-1 (session date = ET date of ts+6h)."""
    def start_of(d):
        return (pd.Timestamp(d) - pd.Timedelta(days=1) + pd.Timedelta(hours=18)).tz_localize(ET).tz_convert('UTC')
    if seg == 'hist':
        return start_of(lo or WARM_START), start_of(HIST_END + pd.Timedelta(days=1))
    return start_of(lo or FWD_START), (start_of(hi + pd.Timedelta(days=1)) if hi is not None else None)


def assign_session(df):
    """VX files carry no trade_date: session date = ET date of (ts + 6h) (18:00 ET opens the next date)."""
    et = df['ts_utc'].dt.tz_convert(ET)
    df = df.copy()
    df['trade_date'] = (et + pd.Timedelta(hours=6)).dt.tz_localize(None).dt.normalize()
    df['m'] = (et.dt.hour * 60 + et.dt.minute).astype('int32')
    return df


def vx_read(f, cols, ub):
    flt = [('ts_utc', '>=', ub[0])]
    if ub[1] is not None:
        flt.append(('ts_utc', '<', ub[1]))
    df = pq.read_table(f, columns=cols, filters=[flt]).to_pandas(ignore_metadata=True)
    if df.empty:
        return df
    return assign_session(df)


def load_vx(seg, lo=None, hi=None):
    """Front month per session = the VX contract with the most volume that session; returns its bars."""
    ub = vx_bounds_utc(seg, lo, hi)
    files = sorted(glob.glob(VX_GLOB))
    vols = []
    for f in files:
        df = vx_read(f, ['volume', 'ts_utc'], ub)
        if df.empty:
            continue
        g = df.groupby('trade_date')['volume'].sum().reset_index()
        g['contract'] = os.path.basename(f).replace('.parquet', '')
        g['file'] = f
        vols.append(g)
    if not vols:
        return pd.DataFrame()
    v = pd.concat(vols, ignore_index=True)
    v = v.sort_values(['trade_date', 'volume', 'contract'], ascending=[True, False, True])
    front = v.drop_duplicates('trade_date')[['trade_date', 'contract', 'file']]
    parts = []
    for f, grp in front.groupby('file'):
        df = vx_read(f, ['open', 'high', 'low', 'close', 'volume', 'ts_utc'], ub)
        df = df[df['trade_date'].isin(set(grp['trade_date']))]
        df['contract'] = os.path.basename(f).replace('.parquet', '')
        parts.append(df)
    out = pd.concat(parts, ignore_index=True).sort_values('ts_utc', kind='stable').reset_index(drop=True)
    out = out.drop(columns=['ts_utc'])
    assert_no_gap(out['trade_date'].unique(), 'VX bars')
    return out


# ---------------------------------------------------------------- session aggregation (pure functions)
def fmt_hm(m):
    return '%02d:%02d' % (int(m) // 60, int(m) % 60)


def aggregate_sessions(df, ms, me):
    """Raw per-session aggregates (absolute price units) from minute bars.
    df columns: trade_date, m (ET minute of day), contract, open, high, low, close, volume; sorted by time.
    Main window = ms <= m < me. Pre-main (overnight) = m >= 18:00 or m < ms. IB = first 60 min of main."""
    df = df.reset_index(drop=True)
    g = df.groupby('trade_date', sort=True)
    raw = pd.DataFrame({
        'contract': g['contract'].first(),
        'n_bars': g['close'].size(),
        'open': g['open'].first(), 'high': g['high'].max(), 'low': g['low'].min(),
        'close': g['close'].last(), 'volume': g['volume'].sum(),
    })
    main = df[(df['m'] >= ms) & (df['m'] < me)]
    gm = main.groupby('trade_date', sort=True)
    raw['main_n'] = gm['close'].size()
    raw['main_open'] = gm['open'].first()
    raw['main_high'] = gm['high'].max()
    raw['main_low'] = gm['low'].min()
    raw['main_close'] = gm['close'].last()
    # first occurrence of the main high / low (bar start time, ET)
    hi_idx = gm['high'].idxmax()
    lo_idx = gm['low'].idxmin()
    raw['high_m'] = pd.Series(main.loc[hi_idx.values, 'm'].values, index=hi_idx.index).reindex(raw.index)
    raw['low_m'] = pd.Series(main.loc[lo_idx.values, 'm'].values, index=lo_idx.index).reindex(raw.index)
    ib = main[main['m'] < ms + 60]
    gi = ib.groupby('trade_date', sort=True)
    raw['ib_high'] = gi['high'].max()
    raw['ib_low'] = gi['low'].min()
    pre = df[(df['m'] >= SESSION_OPEN_M) | (df['m'] < ms)]
    gp = pre.groupby('trade_date', sort=True)
    raw['pre_high'] = gp['high'].max()
    raw['pre_low'] = gp['low'].min()
    return raw


def rolling_prior(s, n, how, min_periods):
    """Statistic over the n PRIOR rows (current row excluded), causal."""
    r = s.shift(1).rolling(n, min_periods=min_periods)
    return getattr(r, how)()


def flag_big_small(range_adr, window=250, min_prior=100, q=0.2):
    """big = range_adr strictly above the (1-q) quantile of the previous `window` sessions' range_adr,
    small = strictly below the q quantile. <NA> until `min_prior` prior values exist."""
    prior = range_adr.shift(1).rolling(window, min_periods=min_prior)
    hi, lo = prior.quantile(1 - q), prior.quantile(q)
    ok = (hi.notna() & range_adr.notna()).values
    big = pd.array(np.where(ok, (range_adr > hi).values, pd.NA), dtype='boolean')
    small = pd.array(np.where(ok, (range_adr < lo).values, pd.NA), dtype='boolean')
    return pd.Series(big, index=range_adr.index), pd.Series(small, index=range_adr.index), hi, lo


def classify_day_type(main_range, med_prior, main_close_loc, ib_ext):
    """'trend_up'/'trend_down' (range >= 1.2 x prior-20 median main range and close in top/bottom 20%),
    'balance' (range <= 0.8 x median and ib_ext < 1.3), else 'normal'; None when inputs are missing."""
    mr = np.asarray(main_range, float)
    md = np.asarray(med_prior, float)
    cl = np.asarray(main_close_loc, float)
    ie = np.asarray(ib_ext, float)
    out = np.full(len(mr), None, dtype=object)
    ok = np.isfinite(mr) & np.isfinite(md) & np.isfinite(cl)
    wide = ok & (mr >= 1.2 * md)
    narrow = ok & (mr <= 0.8 * md) & np.isfinite(ie) & (ie < 1.3)
    out[ok] = 'normal'
    out[narrow] = 'balance'
    out[wide & (cl >= 0.8)] = 'trend_up'
    out[wide & (cl <= 0.2)] = 'trend_down'
    return out


def derive_card(raw, market):
    """Normalised card columns from raw aggregates (one segment, sorted by date; rolling stays inside it)."""
    r = raw.sort_index()
    c = pd.DataFrame(index=r.index)
    rng = r['high'] - r['low']
    adr = rolling_prior(rng, 20, 'mean', 20)
    c['market'] = market
    c['contract'] = r['contract']
    c['n_bars'] = r['n_bars']
    for k in ('open', 'high', 'low', 'close'):
        c[k] = r[k]
    c['adr20'] = adr
    c['range_adr'] = rng / adr
    c['net_adr'] = (r['close'] - r['open']) / adr
    c['close_loc'] = ((r['close'] - r['low']) / rng).where(rng > 0)
    roll_day = r['contract'] != r['contract'].shift(1)
    roll_day.iloc[0] = False
    c['roll_day'] = roll_day
    c['gap_adr'] = ((r['open'] - r['close'].shift(1)) / adr).where(~roll_day)
    c['volume'] = r['volume']
    c['volume_vs_20d'] = r['volume'] / rolling_prior(r['volume'].astype(float), 20, 'mean', 20)
    mrng = r['main_high'] - r['main_low']
    c['main_n'] = r['main_n'].fillna(0).astype(int)
    c['main_high'], c['main_low'] = r['main_high'], r['main_low']
    c['main_range_adr'] = mrng / adr
    c['main_net_adr'] = (r['main_close'] - r['main_open']) / adr
    c['main_close_loc'] = ((r['main_close'] - r['main_low']) / mrng).where(mrng > 0)
    c['overnight_range_adr'] = (r['pre_high'] - r['pre_low']) / adr
    ibr = r['ib_high'] - r['ib_low']
    c['ib_range_adr'] = ibr / adr
    c['ib_ext'] = (mrng / ibr).where(ibr > 0)
    c['high_time_et'] = r['high_m'].map(lambda v: fmt_hm(v) if pd.notna(v) else None)
    c['low_time_et'] = r['low_m'].map(lambda v: fmt_hm(v) if pd.notna(v) else None)
    c['first_hour_share'] = (ibr / mrng).where(mrng > 0)
    med = rolling_prior(mrng, 20, 'median', 15)
    c['day_type'] = classify_day_type(mrng, med, c['main_close_loc'], c['ib_ext'])
    big, small, q80, q20 = flag_big_small(c['range_adr'])
    c['big_day'], c['small_day'] = big, small
    c['range_adr_q20'], c['range_adr_q80'] = q20, q80
    c.index.name = 'trade_date'
    return c.reset_index()


# ---------------------------------------------------------------- per-market build
def build_market(sym, seg, lo=None, hi=None):
    """Cards for one market over one segment ('hist' incl. warm-up, or 'fwd'). Rolling stays inside the segment."""
    _, ms, me = MARKETS[sym]
    df = load_vx(seg, lo, hi) if sym == 'VX' else load_stitched(sym, seg, lo, hi)
    if df.empty:
        return pd.DataFrame()
    df = drop_partial_last_session(df, seg)
    raw = aggregate_sessions(df, ms, me)
    del df
    gc.collect()
    card = derive_card(raw, sym)
    card['trade_date'] = pd.to_datetime(card['trade_date']).astype('datetime64[ns]')
    if seg == 'hist':
        card = card[card['trade_date'] >= HIST_START]
    assert_no_gap(card['trade_date'], sym + ' cards')
    return card.reset_index(drop=True)


def drop_partial_last_session(df, seg):
    """Forward only: a final session whose last bar is before 12:59 ET is a partial (stale feed); drop it."""
    if seg != 'fwd' or df.empty:
        return df
    last_d = df['trade_date'].max()
    last_m = df.loc[df['trade_date'] == last_d, 'm'].iloc[-1]
    if last_m < 779 or last_m >= SESSION_OPEN_M:   # complete = last bar between 12:59 and 18:00 ET
        return df[df['trade_date'] != last_d]
    return df


# ---------------------------------------------------------------- per-date table
def db_connect():
    import psycopg2
    env = {}
    for line in open(REPO + '/.env'):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=env['DB_HOST'], port=env['DB_PORT'], user=env['DB_USER'],
                         password=env['DB_PASSWORD'], dbname=env['DB_NAME'])
    c.set_session(readonly=True, autocommit=True)
    return c


def sql_rows(conn, q, params):
    cur = conn.cursor()
    cur.execute(q, params)
    rows = cur.fetchall()
    cur.close()
    return rows


def seg_bounds(seg, last=None):
    """(first, last) trade dates a segment may query from the DB (never inside the forbidden range)."""
    if seg == 'hist':
        return pd.Timestamp('2016-09-01'), HIST_END
    return FWD_START, (last if last is not None else FWD_START)


def load_vix_family(conn, seg, last=None):
    """Closes and change from the prior available close, per symbol, computed inside the segment."""
    lo, hi = seg_bounds(seg, last)
    rows = sql_rows(conn, "SELECT trade_date, symbol, close FROM iv_daily_history "
                          "WHERE symbol IN ('VIX','VIX1D','VIX9D','VXN','VVIX') AND trade_date >= %s AND trade_date <= %s "
                          "ORDER BY trade_date", (lo.date(), hi.date()))
    d = pd.DataFrame(rows, columns=['trade_date', 'symbol', 'close'])
    d['close'] = d['close'].astype(float)
    d['trade_date'] = pd.to_datetime(d['trade_date'])
    out = {}
    for sym, g in d.groupby('symbol'):
        g = g.sort_values('trade_date').set_index('trade_date')['close']
        out[sym.lower()] = g
        out[sym.lower() + '_chg'] = g.diff()
    return pd.DataFrame(out)


def load_events(conn, seg, last=None):
    """Event dates (cpi, nfp, fomc, short_session_cal) as dict of sets. History = CSVs + event_calendar, forward = event_calendar."""
    lo, hi = seg_bounds(seg, last)
    ev = {'cpi': set(), 'nfp': set(), 'fomc': set(), 'short': set()}
    rows = sql_rows(conn, "SELECT event_date, event_type FROM event_calendar WHERE event_date >= %s AND event_date <= %s",
                    (lo.date(), hi.date()))
    kmap = {'CPI': 'cpi', 'NFP': 'nfp', 'FOMC_DECISION': 'fomc', 'HOLIDAY_SHORT': 'short', 'EARLY_CLOSE': 'short'}
    for d, t in rows:
        if t in kmap:
            ev[kmap[t]].add(pd.Timestamp(d))
    if seg == 'hist':
        c = pd.read_csv(CPI_CSV)
        c['date'] = pd.to_datetime(c['date'])
        c = c[(c['date'] >= lo) & (c['date'] <= hi)]
        ev['cpi'] |= set(c.loc[c['series'] == 'CPI', 'date'])
        ev['nfp'] |= set(c.loc[c['series'] == 'EMPSIT', 'date'])
        f = pd.read_csv(FOMC_CSV)
        f['event_date'] = pd.to_datetime(f['event_date'])
        f = f[(f['event_date'] >= lo) & (f['event_date'] <= hi)]
        ev['fomc'] |= set(f['event_date'])
    return ev


def load_setup_counts(conn, first, last):
    """Fire COUNTS per session date (fired_at + 6h = session date, because sessions open 18:00 ET) by setup_type and
    origin_status. Counts only: no outcome / price column is selected."""
    lo = (first - pd.Timedelta(days=1) + pd.Timedelta(hours=18)).to_pydatetime()
    hi = (last + pd.Timedelta(hours=18)).to_pydatetime()
    rows = sql_rows(conn, "SELECT (fired_at + interval '6 hours')::date AS td, setup_type, COALESCE(origin_status,'NULL'), COUNT(*) "
                          "FROM active_setups WHERE fired_at >= %s AND fired_at < %s GROUP BY 1,2,3", (lo, hi))
    out = {}
    for td, st, os_, n in rows:
        out.setdefault(pd.Timestamp(td), {}).setdefault(st, {})[os_] = int(n)
    return out


def build_days(cards, seg, conn):
    """One row per trade date present in `cards` (this segment only)."""
    dates = pd.DatetimeIndex(sorted(cards['trade_date'].unique()))
    last = dates.max()
    d = pd.DataFrame(index=dates)
    d.index.name = 'trade_date'
    v = load_vix_family(conn, seg, last)
    for col in ['vix', 'vix_chg', 'vix1d', 'vix1d_chg', 'vix9d', 'vix9d_chg', 'vxn', 'vxn_chg', 'vvix', 'vvix_chg']:
        d[col] = v[col].reindex(dates) if col in v.columns else np.nan
    ev = load_events(conn, seg, last)
    for k in ('cpi', 'nfp', 'fomc'):
        d[k] = dates.isin(list(ev[k]))
    es = cards[cards['market'] == 'ES'].set_index('trade_date')['main_n'].reindex(dates)
    derived = ((es > 0) & (es < 0.8 * 390)).fillna(False).values
    d['short_session'] = dates.isin(list(ev['short'])) | derived
    if seg == 'fwd':
        sc = load_setup_counts(conn, dates.min(), last)
        d['setup_fires_json'] = [json.dumps(sc.get(x, {}), sort_keys=True) for x in dates]
    else:
        d['setup_fires_json'] = None
    d['n_markets'] = cards.groupby('trade_date').size().reindex(dates).values
    assert_no_gap(dates, 'days')
    return d.reset_index()


# ---------------------------------------------------------------- IO
def write_parquet(df, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    df.to_parquet(tmp, index=False)
    os.replace(tmp, path)


def read_parquet(path):
    return pd.read_parquet(path)


def stage_build(args):
    parts = []
    for sym in MARKETS:
        c = build_market(sym, 'hist')
        print('built %-3s rows=%d %s..%s' % (sym, len(c), c['trade_date'].min().date(), c['trade_date'].max().date()), flush=True)
        parts.append(c)
        gc.collect()
    cards = pd.concat(parts, ignore_index=True).sort_values(['trade_date', 'market']).reset_index(drop=True)
    assert_no_gap(cards['trade_date'], 'cards')
    conn = db_connect()
    days = build_days(cards, 'hist', conn)
    conn.close()
    write_parquet(cards, CARDS)
    write_parquet(days, DAYS)
    print('wrote', CARDS, len(cards), 'rows;', DAYS, len(days), 'rows')


def stage_nightly(args):
    if not (os.path.exists(CARDS) and os.path.exists(DAYS)):
        raise SystemExit('nightly needs cards.parquet and days.parquet (run build first)')
    cards, days = read_parquet(CARDS), read_parquet(DAYS)
    last_c = last_complete_session()
    print('last complete session:', last_c.date(), '| forward starts', FWD_START.date())
    if last_c < FWD_START:
        print('nothing to add: no complete forward session yet (0 rows added)')
        return
    added = 0
    fwd_old = cards[cards['trade_date'] >= FWD_START]
    new_parts = []
    for sym in MARKETS:
        have = fwd_old[fwd_old['market'] == sym]['trade_date']
        start = max(FWD_START, have.max() + pd.Timedelta(days=1)) if len(have) else FWD_START
        if start > last_c:
            continue
        c = build_market(sym, 'fwd', FWD_START, last_c)
        if c.empty:
            continue
        c = c[c['trade_date'] >= start]
        assert_no_gap(c['trade_date'], 'nightly ' + sym)
        new_parts.append(c)
        added += len(c)
        print('nightly %-3s +%d rows' % (sym, len(c)))
    if new_parts:
        cards = pd.concat([cards] + new_parts, ignore_index=True).sort_values(['trade_date', 'market']).reset_index(drop=True)
    # per-date table: recompute the forward part (VIX / setup counts can arrive late), keep history untouched
    fwd_cards = cards[cards['trade_date'] >= FWD_START]
    if len(fwd_cards):
        conn = db_connect()
        d_new = build_days(fwd_cards, 'fwd', conn)
        conn.close()
        days = pd.concat([days[days['trade_date'] < FWD_START], d_new], ignore_index=True)
    assert_no_gap(cards['trade_date'], 'cards')
    assert_no_gap(days['trade_date'], 'days')
    write_parquet(cards, CARDS)
    write_parquet(days, DAYS)
    print('nightly done: %d card rows added; cards=%d days=%d' % (added, len(cards), len(days)))


# ---------------------------------------------------------------- show / checks
SHOW_COLS = ['market', 'contract', 'close', 'range_adr', 'net_adr', 'close_loc', 'gap_adr', 'volume_vs_20d',
             'main_range_adr', 'main_close_loc', 'ib_ext', 'high_time_et', 'low_time_et', 'day_type', 'big_day', 'small_day']


def stage_show(args):
    d = pd.Timestamp(args.date)
    assert_no_gap([d], '--date')
    cards, days = read_parquet(CARDS), read_parquet(DAYS)
    c = cards[cards['trade_date'] == d]
    if c.empty:
        print('no card rows for', d.date())
        return
    with pd.option_context('display.width', 250, 'display.max_columns', 40, 'display.float_format', '{:.3f}'.format):
        print(c[SHOW_COLS].to_string(index=False))
        print(days[days['trade_date'] == d].T.to_string(header=False))


def stage_checks(args):
    cards, days = read_parquet(CARDS), read_parquet(DAYS)
    ok = True
    # (2) NQ main-hours high/low vs DB daily_rth_stats, 20 random history dates
    conn = db_connect()
    rows = sql_rows(conn, "SELECT trade_date, rth_high, rth_low FROM daily_rth_stats WHERE trade_date <= %s", (HIST_END.date(),))
    conn.close()
    db = pd.DataFrame(rows, columns=['trade_date', 'rth_high', 'rth_low'])
    db['trade_date'] = pd.to_datetime(db['trade_date'])
    nq = cards[cards['market'] == 'NQ'].merge(db, on='trade_date')
    pick = nq.sample(n=min(20, len(nq)), random_state=20261208).sort_values('trade_date')
    dh = (pick['main_high'] - pick['rth_high'].astype(float)).abs()
    dl = (pick['main_low'] - pick['rth_low'].astype(float)).abs()
    bad = pick[(dh > 0.25) | (dl > 0.25)]
    print('(2) NQ main high/low vs daily_rth_stats: %d random dates (pool %d, %s..%s): max |dHigh|=%.2f max |dLow|=%.2f -> %s'
          % (len(pick), len(nq), nq['trade_date'].min().date(), nq['trade_date'].max().date(), dh.max(), dl.max(),
             'PASS' if bad.empty else 'FAIL'))
    if not bad.empty:
        ok = False
        print(bad[['trade_date', 'main_high', 'rth_high', 'main_low', 'rth_low']].to_string(index=False))
    # (3) per-market coverage
    cnt = cards.groupby('trade_date')['market'].nunique()
    ref = set(cnt[cnt >= 4].index)       # dates where at least half the 8 markets traded
    print('(3) per-market coverage (missing = dates >=4 markets traded inside the market\'s own span that it lacks):')
    hdr = '%-4s %-10s %-10s %6s %7s | %6s %6s %6s %6s %6s | %5s %5s'
    print(hdr % ('mkt', 'first', 'last', 'rows', 'missing', 'trend_u', 'trend_d', 'balan', 'normal', 'none', 'big%', 'small%'))
    for sym in MARKETS:
        c = cards[cards['market'] == sym]
        span = set(d for d in ref if c['trade_date'].min() <= d <= c['trade_date'].max())
        miss = len(span - set(c['trade_date']))
        dt_ = c['day_type'].fillna('none').value_counts(normalize=True)
        bg = c['big_day'].dropna().astype(bool)
        sm = c['small_day'].dropna().astype(bool)
        print(hdr % (sym, c['trade_date'].min().date(), c['trade_date'].max().date(), len(c), miss,
                     *['%.3f' % dt_.get(k, 0) for k in ('trend_up', 'trend_down', 'balance', 'normal', 'none')],
                     '%.3f' % bg.mean() if len(bg) else 'nan', '%.3f' % sm.mean() if len(sm) else 'nan'))
    # (4) no row in the forbidden range
    bad4 = [n for n, d in (('cards', cards), ('days', days)) if in_gap(d['trade_date'])]
    print('(4) rows dated 2025-05-17..2026-12-08: cards=%d days=%d -> %s' % (
        int(((cards['trade_date'] >= GAP_LO) & (cards['trade_date'] <= GAP_HI)).sum()),
        int(((days['trade_date'] >= GAP_LO) & (days['trade_date'] <= GAP_HI)).sum()), 'FAIL' if bad4 else 'PASS'))
    ok = ok and not bad4
    # extras: events coverage and short-session derivation vs calendar
    print('extra: days=%d | cpi=%d nfp=%d fomc=%d short=%d | vix1d non-null=%d' % (
        len(days), days['cpi'].sum(), days['nfp'].sum(), days['fomc'].sum(), days['short_session'].sum(), days['vix1d'].notna().sum()))
    print('extra: event_calendar covers 2023-01-06+ (CPI/NFP/FOMC_DECISION/HOLIDAY_SHORT/EARLY_CLOSE); history before 2023 uses the CPI/EMPSIT + FOMC csv files; '
          'short_session before 2023 is derived (ES main-hours bars < 80% of 390).')
    if not ok:
        raise SystemExit(1)


# ---------------------------------------------------------------- selftest
def synth_session(date, overrides, base=100.0):
    """Minute bars for one session: flat at `base`, 18:00 ET (day before) .. 16:59 ET, with per-minute overrides
    {m: (o, h, l, c)}."""
    ms = list(range(SESSION_OPEN_M, 1440)) + list(range(0, 1020))
    rows = []
    for m in ms:
        o, h, l, c = overrides.get(m, (base, base, base, base))
        rows.append((pd.Timestamp(date), m, 'NQZ', o, h, l, c, 10))
    return pd.DataFrame(rows, columns=['trade_date', 'm', 'contract', 'open', 'high', 'low', 'close', 'volume'])


def stage_selftest(args):
    res = []

    def chk(name, got, exp, tol=1e-9):
        if isinstance(exp, (str, bool)) or exp is None:
            good = got == exp
        else:
            good = np.isfinite(got) and abs(got - exp) <= tol
        res.append(good)
        print('  %-44s got=%-22s exp=%-22s %s' % (name, got, exp, 'PASS' if good else 'FAIL'))

    base_ov = {1200: (100, 105, 100, 100), 200: (100, 100, 95, 100), 580: (100, 101, 99, 100),
               660: (100, 104, 100, 100), 720: (100, 100, 96, 100)}
    t1 = {1200: (100, 101, 99, 100), 580: (100, 103, 100, 102), 840: (105, 110, 105, 109.5),
          959: (109.5, 109.5, 109.5, 109.5), 1019: (109.5, 109.5, 109.5, 109.5)}
    t2 = {580: (100, 103, 98, 100), 700: (100, 104, 100, 100), 959: (101, 101, 101, 101), 1019: (101, 101, 101, 101)}
    t3 = {580: (100, 102, 98, 100), 700: (100, 104, 100, 100), 720: (100, 100, 96, 100)}
    t4 = {580: (100, 101, 99, 100), 700: (100, 100, 90, 91), 959: (90.5, 90.5, 90.5, 90.5), 1019: (90.5, 90.5, 90.5, 90.5)}
    dates = pd.bdate_range('2030-01-01', periods=29)
    ovs = [base_ov] * 25 + [t1, t2, t3, t4]
    bars = pd.concat([synth_session(d, o) for d, o in zip(dates, ovs)], ignore_index=True)
    raw = aggregate_sessions(bars, hm(9, 30), hm(16, 0))
    card = derive_card(raw, 'NQ').set_index('trade_date')
    ranges = [10.0] * 25 + [11.0, 6.0, 8.0, 11.0]
    adr = lambda i: float(np.mean(ranges[i - 20:i]))   # independent: mean of the 20 prior full ranges
    print('selftest 1: hand-built sessions')
    c = card.loc[dates[25]]   # T1 trend_up
    chk('T1 adr20', c['adr20'], 10.0)
    chk('T1 range_adr', c['range_adr'], 11 / 10)
    chk('T1 net_adr', c['net_adr'], 9.5 / 10)
    chk('T1 close_loc', c['close_loc'], (109.5 - 99) / 11)
    chk('T1 gap_adr', c['gap_adr'], 0.0)
    chk('T1 main_range_adr', c['main_range_adr'], 10 / 10)
    chk('T1 main_close_loc', c['main_close_loc'], 0.95)
    chk('T1 overnight_range_adr', c['overnight_range_adr'], 2 / 10)
    chk('T1 ib_range_adr', c['ib_range_adr'], 3 / 10)
    chk('T1 ib_ext', c['ib_ext'], 10 / 3)
    chk('T1 first_hour_share', c['first_hour_share'], 0.3)
    chk('T1 high_time / low_time', c['high_time_et'] + '/' + c['low_time_et'], '14:00/09:30')
    chk('T1 day_type', c['day_type'], 'trend_up')
    chk('T1 volume_vs_20d', c['volume_vs_20d'], 1.0)
    c = card.loc[dates[26]]   # T2 balance, gap from T1 close 109.5
    chk('T2 range_adr', c['range_adr'], 6 / adr(26))
    chk('T2 gap_adr', c['gap_adr'], (100 - 109.5) / adr(26))
    chk('T2 ib_ext', c['ib_ext'], 6 / 5)
    chk('T2 day_type', c['day_type'], 'balance')
    c = card.loc[dates[27]]
    chk('T3 main_close_loc', c['close_loc'], (100 - 96) / 8)
    chk('T3 day_type', c['day_type'], 'normal')
    c = card.loc[dates[28]]
    chk('T4 range_adr', c['range_adr'], 11 / adr(28))
    chk('T4 main_close_loc', c['main_close_loc'], (90.5 - 90) / 11)
    chk('T4 day_type', c['day_type'], 'trend_down')
    chk('first 20 sessions adr20 is NaN', float(card['adr20'].iloc[:20].isna().all()), 1.0)
    chk('session 21 adr20 defined', float(np.isfinite(card['adr20'].iloc[20])), 1.0)
    chk('day_type missing while <15 prior', bool(pd.isna(card['day_type'].iloc[5])), True)
    print('selftest 2: big / small flags')
    s = pd.Series([1 + 0.001 * (i % 50) for i in range(300)], dtype=float)
    s[150], s[200], s[99], s[100] = 0.1, 5.0, 100.0, 100.0
    big, small, _, _ = flag_big_small(s)
    chk('idx 99 (99 priors) is NA', str(big[99]), '<NA>')
    chk('idx 100 (100 priors) big', bool(big[100]), True)
    chk('idx 150 small', bool(small[150]), True)
    chk('idx 150 not big', bool(big[150]), False)
    chk('idx 200 big', bool(big[200]), True)
    chk('idx 275 mid value neither', bool(big[275]) or bool(small[275]), False)
    b2, s2, _, _ = flag_big_small(s.iloc[:200])
    same = all((str(b2[i]) == str(big[i])) and (str(s2[i]) == str(small[i])) for i in range(200))
    chk('causal: flags unchanged when future cut', same, True)
    print('selftest 3: VX session date and forbidden-date guards')
    ts = pd.DataFrame({'ts_utc': pd.to_datetime(['2025-01-05 23:00', '2025-01-06 14:00', '2026-12-09 23:30', '2025-01-03 21:59'], utc=True)})
    sd = assign_session(ts)['trade_date']
    chk('Sun 18:00 ET -> Monday', str(sd.iloc[0].date()), '2025-01-06')
    chk('Mon 09:00 ET -> Monday', str(sd.iloc[1].date()), '2025-01-06')
    chk('Wed 18:30 ET -> Thursday', str(sd.iloc[2].date()), '2026-12-10')
    chk('Fri 16:59 ET -> Friday', str(sd.iloc[3].date()), '2025-01-03')
    try:
        assert_no_gap([pd.Timestamp('2026-01-02')], 'selftest')
        chk('gap guard raises', 'no raise', 'raise')
    except RuntimeError:
        chk('gap guard raises', 'raise', 'raise')
    chk('last_complete 16:59 ET -> prior day', str(last_complete_session(pd.Timestamp('2027-01-05 16:59', tz=ET)).date()), '2027-01-04')
    chk('last_complete 17:00 ET -> same day', str(last_complete_session(pd.Timestamp('2027-01-05 17:00', tz=ET)).date()), '2027-01-05')
    print('SELFTEST %s (%d/%d)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)))
    if not all(res):
        raise SystemExit(1)


def main():
    ap = argparse.ArgumentParser(description='post-market day cards')
    ap.add_argument('stage', choices=['build', 'nightly', 'selftest', 'show', 'checks'])
    ap.add_argument('--date')
    args = ap.parse_args()
    if args.stage == 'show' and not args.date:
        ap.error('show needs --date YYYY-MM-DD')
    {'build': stage_build, 'nightly': stage_nightly, 'selftest': stage_selftest,
     'show': stage_show, 'checks': stage_checks}[args.stage](args)


if __name__ == '__main__':
    main()
