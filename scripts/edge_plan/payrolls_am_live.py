#!/usr/bin/env python3
"""LIVE READER for the payrolls-morning Sim1 TRIAL seat (register row 593; NQ / ES / RTY micros). Built 2026-12-15 on the user's word ('build something for everything that shows ... and apply it').

THE RULE (frozen, nothing tuned; the exact trade of scripts/edge_plan/release_grid_book.py trades() for the NFP cells NQ AGAINST H1, ES AGAINST H2, RTY AGAINST H1):
  - Days: nonfarm-payrolls days from the event_calendar table (event_type 'NFP', release 08:30 ET). Nothing is written on any other day.
  - t0 = 08:30:00 ET. First reaction = (close of the 08:34 bar) - (close of the 08:29 bar) of the ORDER contract (bars stamped at their START: release_grid.Bars.price_at, here read off the
    .scid ticks: the last trade tick before 08:35:00 and before 08:30:00, at most 5 minutes old, the research tolerance). Zero reaction -> FLAT (a row, never no row).
  - Side = AGAINST the first reaction (up first move -> SHORT). Entry MARKET at 08:35:00 ET (research entry = the open of the 08:35 bar); clock exit 09:30:00 (NQ, RTY) / 10:30:00 (ES).
  - Safety stop 0.25 x ADR20 from the FILL. ADR20 = release_grid.adr20 (mean FULL-SESSION 18:00-17:00 ET trade-date high-low of the prior 20 sessions), NOT the cash-hours one; the cash-hours
    ADR20 and the stat book's file value are printed beside it (the two flavours are ~1.37x apart: memory 12-05 / 12-13).
  - Functions are reused, never re-implemented (hr-022): release_grid.adr20 for the ADR, noise_band_live.Calendar for the session, oob_orb_live for the .scid plumbing.
History for the ADR: the nightly stitched store (scratch/stat_model/stitched_1m_<ROOT>.parquet) for the prior sessions it holds; any prior session it lacks is built from the contract's own .scid ticks
(the order contract and the previous quarter, the one with more ticks that session wins). Fewer than 15 of the prior 20 NYSE sessions -> STALE ADR_UNAVAILABLE (fail closed). NOTE: the RTY store is NOT in the
nightly refresh chain (last session 2026-12-02 when this was built), so until it is, RTY gets its sessions from the .scid ticks only.
Statuses: LONG / SHORT / FLAT / STALE / NO_SESSION / ERROR. One row per market per NFP day in payrolls_am_events (UNIQUE (root, trade_date), ON CONFLICT DO NOTHING).
FLAT reasons: ZERO_REACTION, HALF_DAY, NOT_0830. STALE reasons: NO_SCID, NO_TICK (no usable tick near t0 / the entry), PRICE_STALE (newest tick older than 20 s: hr-014), ADR_UNAVAILABLE, LATE_START
(the decision came after 08:35:30), BANDS_STALE (never used: the ADR needs only the prior session, checked as ADR_UNAVAILABLE).

Stages:
  fire [--contracts NQH27,ESH27,RTYH27] [--at 'YYYY-MM-DD HH:MM:SS'] [--dry]   all three markets (printed as one JSON line; written unless --dry / --at). Without --at the run waits for 08:35:00.5.
  dry  [same flags]                                                             fire --dry: reads everything, writes nothing.
  selftest                                                                      synthetic only (no real bars, no files in the repo, no DB).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/payrolls_am_live.py fire --contracts NQH27,ESH27,RTYH27"""
import argparse
import datetime
import json
import os
import struct
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import release_grid as RG        # noqa: E402   adr20 (the full-session ADR20 of row 592) and TOL
import noise_band_live as NL     # noqa: E402   Calendar / FakeCal (the NYSE session)
import oob_orb_live as OL        # noqa: E402   .scid plumbing (SCID_DTYPE, _seek_scid, db_connect, round_tick)

ET = ZoneInfo('America/New_York')
STORE_DIR = os.path.join(REPO, 'scratch', 'stat_model')
ADR_BOOK_PATH = os.path.join(REPO, 'scratch', 'calendar_vault', 'forward', 'adr20_next.json')   # the stat book's full-session ADR20 (NQ, ES only), printed beside ours
STOP_MULT = 0.25                      # the house stop of release_grid_book.py (STOP); the unit test compares it with setupTypes.js PAYROLLS_AM_STOP_MULT
T0_SEC = 8 * 3600 + 30 * 60           # 08:30:00 ET, the release
ENTRY_SEC = 8 * 3600 + 35 * 60        # 08:35:00 ET: entry (the open of the 08:35 bar) and the first-reaction end
DECIDE_AFTER_S = 0.5                  # the live run decides at 08:35:00.5 (the 08:34 bar is complete)
LATE_AFTER_SEC = ENTRY_SEC + 30       # a decision after 08:35:30 is STALE LATE_START (the sweep's own age cap is PAYROLLS_AM_ENTRY_MAX_AGE_SEC)
MAX_PRICE_AGE_SEC = 20                # fail closed: the newest trade tick must be this fresh at the decision instant (hr-014)
TOL_SEC = RG.TOL * 60                 # research tolerance: a first-reaction price may be at most 5 minutes old
N_SESS, MIN_SESS = RG.WIN, RG.MIN_SESS   # 20 prior sessions, at least 15 present (release_grid.adr20)
RTH_S, RTH_E = 9 * 3600 + 30 * 60, 16 * 3600
# root -> micro, setup type base, clock exit, tick. The reader's roots are the research's (NQ / ES / RTY); the order contract is the micro of the same expiry.
MARKETS = {
    'NQ':  dict(micro='MNQ', stype='PAYROLLS_AM_NQ',  exit_sec=9 * 3600 + 29 * 60 + 50, tick=0.25),   # 09:29:50 (review 2026-12-15): the research exit is the 09:29 close; flat before the gap seat's 09:30:00 MNQ entry
    'ES':  dict(micro='MES', stype='PAYROLLS_AM_MES', exit_sec=10 * 3600 + 30 * 60, tick=0.25),
    'RTY': dict(micro='M2K', stype='PAYROLLS_AM_M2K', exit_sec=9 * 3600 + 29 * 60 + 50, tick=0.10),
}
EVENT_COLS = ['root', 'trade_date', 'contract', 'p0', 'p5', 'reaction', 'live_price', 'price_age_s', 'adr20_full', 'adr20_cash', 'adr20_book', 'n_adr_sessions', 'adr_source',
              'side', 'reason', 'stop_points', 'fired_at', 'expires_at', 'why']


def _f(x, nd=4):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def hms(sec):
    return f'{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}'


def snap(x, tick):
    """Snap a price to the contract's tick (cv-142: float32 prices sit off the tick grid; RTY 0.10 above all)."""
    return None if x is None else round(round(float(x) / tick) * tick, 4)


# ------------------------------------------------------------------ the day: NFP rows and the decision (pure: no files, no clock)
def nfp_release(d, rows):
    """rows = [(event_date, event_type, event_time_et)] from event_calendar. Returns (is_nfp, release_time) for date d; (False, None) on any other day (nothing is written)."""
    for ed, et, tm in rows:
        if str(ed)[:10] == str(d) and str(et) == 'NFP': return True, (tm or '08:30')
    return False, None


def decide_core(root, d, now_et, cal, rel_time, p0, p0_age_s, p5, p5_age_s, live_price, live_age_s, adr, contract, adr_extra=None):
    """The event dict for one market on an NFP date d. p0 / p5 = the last trade price before 08:30:00 / 08:35:00 (None when there was none) with their age in seconds at that instant, live_price / live_age_s =
    the newest trade tick at the decision instant, adr = the full-session ADR20 (None when not computable). adr_extra = dict(adr20_cash, adr20_book, n_adr_sessions, adr_source)."""
    m = MARKETS[root]; tick = m['tick']; x = adr_extra or {}
    ev = dict(root=root, trade_date=str(d), contract=contract, p0=snap(p0, tick), p5=snap(p5, tick), reaction=None, live_price=snap(live_price, tick), price_age_s=_f(live_age_s, 1),
              adr20_full=_f(adr, 2), adr20_cash=x.get('adr20_cash'), adr20_book=x.get('adr20_book'), n_adr_sessions=x.get('n_adr_sessions'), adr_source=x.get('adr_source'),
              side='ERROR', reason=None, stop_points=None, fired_at=f'{d} {hms(ENTRY_SEC)}', expires_at=f'{d} {hms(m["exit_sec"])}', why='')
    def out(side, reason, why): ev.update(side=side, reason=reason, why=why); return ev
    if not cal.available(): return out('ERROR', 'CALENDAR_UNAVAILABLE', 'pandas_market_calendars is not importable: the session type is unknown')
    if not cal.is_trading_day(d): return out('NO_SESSION', 'NOT_TRADING_DAY', f'{d} is not an NYSE session')
    if str(rel_time) != '08:30': return out('FLAT', 'NOT_0830', f'the calendar lists the release at {rel_time}, not 08:30: the rule is the 08:30 release only')
    cl = cal.close_min(d)
    if cl != 960: return out('FLAT', 'HALF_DAY', f'{d} closes at {cl // 60:02d}:{cl % 60:02d} ET (early-close day): no entry')
    nsec = now_et.hour * 3600 + now_et.minute * 60 + now_et.second
    if nsec < ENTRY_SEC: return out('STALE', 'EARLY_DECISION', f'the decision came at {now_et:%H:%M:%S} ET, before {hms(ENTRY_SEC)}: the first reaction is not complete (review 2026-12-15 blocker)')
    if nsec > LATE_AFTER_SEC: return out('STALE', 'LATE_START', f'the decision came at {now_et:%H:%M:%S} ET, after {hms(LATE_AFTER_SEC)}: the 08:35:00 entry is gone')
    if live_price is None or live_age_s is None: return out('STALE', 'NO_TICK', f'no {contract} trade tick found at or before the decision instant')
    if not (0 <= live_age_s <= MAX_PRICE_AGE_SEC): return out('STALE', 'PRICE_STALE', f'the newest {contract} tick is {live_age_s:.0f} s old at the decision (limit {MAX_PRICE_AGE_SEC} s)')
    if p0 is None or p5 is None or p0_age_s is None or p5_age_s is None or p0_age_s > TOL_SEC or p5_age_s > TOL_SEC:
        return out('STALE', 'NO_TICK', f'no {contract} trade tick within {RG.TOL} min before 08:30:00 (p0 {p0}) or before 08:35:00 (p5 {p5})')
    if not (adr is not None and np.isfinite(adr) and adr > 0): return out('STALE', 'ADR_UNAVAILABLE', f'fewer than {MIN_SESS} of the prior {N_SESS} sessions available for the full-session ADR20')
    rx = snap(p5, tick) - snap(p0, tick); ev['reaction'] = _f(rx, 4); stop = OL.round_tick(STOP_MULT * float(adr), tick); ev['stop_points'] = stop
    base = f'first reaction {snap(p0, tick):.2f} -> {snap(p5, tick):.2f} = {rx:+.2f} pts; full-session ADR20 {adr:.2f} (cash-hours {x.get("adr20_cash")}, stat book {x.get("adr20_book")})'
    if abs(rx) < tick / 2: return out('FLAT', 'ZERO_REACTION', base + '; a zero first reaction is not traded')
    side = 'SHORT' if rx > 0 else 'LONG'
    return out(side, None, f'{base}; {side} 1 {m["micro"]} AGAINST it at 08:35:00, stop {stop:.2f} pts ({STOP_MULT} x ADR20) from the fill, out {hms(m["exit_sec"])}')


# ------------------------------------------------------------------ the ADR20 (release_grid.adr20 on per-session ranges)
def adr_from_sessions(table, d):
    """table: DataFrame indexed by session date (Timestamp) with hi / lo (full session) and rhi / rlo (cash hours 09:30-15:59). Returns (adr_full, adr_cash, n_present) for date d, computed with
    release_grid.adr20 itself on a frame of one row per session plus today's row (NaN range, so the day itself is shifted out). The mean is over the prior 20 PRESENT sessions, at least 15."""
    td = pd.Timestamp(d); t = table[table.index < td].tail(N_SESS)
    def one(lo_col, hi_col):
        fr = pd.DataFrame({'high': list(t[hi_col]) + [np.nan], 'low': list(t[lo_col]) + [np.nan], 'trade_date': list(t.index) + [td]})
        a = RG.adr20(fr)
        return float(a.loc[td]) if td in a.index and np.isfinite(a.loc[td]) else None
    return one('lo', 'hi'), one('rlo', 'rhi'), int(len(t))


def expected_sessions(cal, d, n=N_SESS):
    """The last n NYSE sessions before d (dates)."""
    s = cal.sessions(d - datetime.timedelta(days=45), d - datetime.timedelta(days=1)); return s[-n:]


# ------------------------------------------------------------------ real data plumbing: ticks (.scid), the stitched store, the stat book
def scid_us(et_dt):
    """A tz-aware ET instant as SCDateTime microseconds (the .scid 'dt' field)."""
    return int(et_dt.astimezone(OL.UTC).timestamp() * 1_000_000) + OL.SCID_TO_UNIX_US


def et_at(d, sec):
    return datetime.datetime.combine(d, datetime.time(sec // 3600, sec % 3600 // 60, sec % 60), tzinfo=ET)


def _px(c):
    c = float(c); return c / 100.0 if c > 100000.0 else c


def last_tick_before(path, up_to_et, strict=True, n=4000):
    """(price, tick time ET) of the last real trade tick strictly before (or at, strict=False) up_to_et in the .scid, or (None, None). Reads one small block near the instant (hr-028); a real trade
    has c > 0 and vol > 0 (zero-volume records are skipped, as in gap_reversal_live.last_tick)."""
    e_scid = scid_us(up_to_et)
    with open(path, 'rb') as f:
        hdr = f.read(56)
        if len(hdr) < 56: return None, None
        hs = struct.unpack('<I', hdr[4:8])[0]; nr = (f.seek(0, 2) - hs) // OL.RECORD_SIZE
        if nr <= 0: return None, None
        i0 = max(0, OL._seek_scid(f, hs, nr, e_scid) - n)
        f.seek(hs + i0 * OL.RECORD_SIZE); arr = np.fromfile(f, dtype=OL.SCID_DTYPE, count=n + 3000)
    if arr.size == 0: return None, None
    m = ((arr['dt'] < e_scid) if strict else (arr['dt'] <= e_scid)) & (arr['c'] > 0) & (arr['vol'] > 0)
    if not m.any(): return None, None
    r = arr[np.flatnonzero(m)[-1]]
    return _px(r['c']), datetime.datetime.fromtimestamp((int(r['dt']) - OL.SCID_TO_UNIX_US) / 1e6, tz=OL.UTC).astimezone(ET)


def scid_window_stats(path, start_et, end_et, rth_s=None, rth_e=None, chunk=2_000_000):
    """(n_ticks, hi, lo, rth_hi, rth_lo) over real trade ticks with start_et <= t < end_et (rth_* over [rth_s, rth_e) when given). Chunked (hr-028): never the whole file in memory."""
    s_us, e_us = scid_us(start_et), scid_us(end_et)
    rs, re_ = (scid_us(rth_s), scid_us(rth_e)) if rth_s is not None else (None, None)
    n, hi, lo, rhi, rlo = 0, -np.inf, np.inf, -np.inf, np.inf
    with open(path, 'rb') as f:
        hdr = f.read(56)
        if len(hdr) < 56: return 0, None, None, None, None
        hs = struct.unpack('<I', hdr[4:8])[0]; nr = (f.seek(0, 2) - hs) // OL.RECORD_SIZE
        if nr <= 0: return 0, None, None, None, None
        f.seek(hs + OL._seek_scid(f, hs, nr, s_us) * OL.RECORD_SIZE)
        while True:
            arr = np.fromfile(f, dtype=OL.SCID_DTYPE, count=chunk)
            if arr.size == 0: break
            ok = (arr['c'] > 0) & (arr['vol'] > 0); t = arr['dt']; m = ok & (t >= s_us) & (t < e_us)
            if m.any():
                p = arr['c'][m].astype(float); p = np.where(p > 100000.0, p / 100.0, p)
                n += int(m.sum()); hi = max(hi, float(p.max())); lo = min(lo, float(p.min()))
                if rs is not None:
                    mr = m & (t >= rs) & (t < re_)
                    if mr.any():
                        q = arr['c'][mr].astype(float); q = np.where(q > 100000.0, q / 100.0, q); rhi = max(rhi, float(q.max())); rlo = min(rlo, float(q.min()))
            if int(t[-1]) >= e_us: break
    if n == 0: return 0, None, None, None, None
    return n, hi, lo, (rhi if np.isfinite(rhi) else None), (rlo if np.isfinite(rlo) else None)


def prev_quarter_code(code):
    """'NQH27' -> 'NQZ26' (the previous quarterly contract of the same root); None when the name is not <root><H|M|U|Z><2 digits>."""
    import re
    m = re.match(r'^([A-Z]+?)([HMUZ])(\d{2})$', str(code or ''))
    if not m: return None
    root, mon, yy = m.groups(); order = 'HMUZ'; i = order.index(mon)
    return f'{root}{order[i - 1]}{int(yy) - (1 if i == 0 else 0):02d}'


def session_row_from_scid(root_code, d, scid_dir, cal_open_day):
    """One session's (hi, lo, rhi, rlo, n, source) from the order contract's and the previous quarter's .scid ticks; the file with more ticks that session wins. cal_open_day = the calendar date whose
    18:00 ET opened the session. None when neither file has a real session of ticks."""
    best = None
    for code in (root_code, prev_quarter_code(root_code)):
        p = os.path.join(scid_dir, f'{code}.scid') if code else None
        if not p or not os.path.exists(p): continue
        n, hi, lo, rhi, rlo = scid_window_stats(p, et_at(cal_open_day, 18 * 3600), et_at(d, 17 * 3600), et_at(d, RTH_S), et_at(d, RTH_E))
        if n >= 1000 and (best is None or n > best[4]): best = (hi, lo, rhi, rlo, n, code)
    return best


def read_store_sessions(root, a, b, store_dir=STORE_DIR):
    """Per-session full and cash-hours high / low from the stitched store for trade dates a..b (inclusive), as a DataFrame indexed by session date; empty when the file or the dates are missing."""
    p = os.path.join(store_dir, f'stitched_1m_{root}.parquet')
    if not os.path.exists(p): return pd.DataFrame(columns=['hi', 'lo', 'rhi', 'rlo', 'source'])
    df = pd.read_parquet(p, columns=['high', 'low', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(a)), ('trade_date', '<=', pd.Timestamp(b))])
    if not len(df): return pd.DataFrame(columns=['hi', 'lo', 'rhi', 'rlo', 'source'])
    e = df.index.tz_convert(ET); mod = e.hour * 60 + e.minute; rth = (mod >= RTH_S // 60) & (mod < RTH_E // 60)
    g = df.assign(trade_date=pd.DatetimeIndex(df.trade_date)).groupby('trade_date')
    out = pd.DataFrame({'hi': g.high.max(), 'lo': g.low.min()})
    r = df[rth].assign(trade_date=pd.DatetimeIndex(df.trade_date[rth])).groupby('trade_date')
    out['rhi'], out['rlo'] = r.high.max(), r.low.min(); out['source'] = 'store'
    return out


def session_table(root, d, cal, root_code, scid_dir, store_dir=STORE_DIR):
    """The prior-20-NYSE-session table for date d: the stitched store where it has a session, the .scid ticks for each session it lacks. Returns (table, n_from_store, n_from_scid)."""
    exp = expected_sessions(cal, d)
    if not exp: return pd.DataFrame(columns=['hi', 'lo', 'rhi', 'rlo', 'source']), 0, 0
    tab = read_store_sessions(root, exp[0], exp[-1], store_dir); tab = tab[tab.index.isin([pd.Timestamp(x) for x in exp])]
    n_store = len(tab); rows = {}
    for s in exp:
        if pd.Timestamp(s) in tab.index: continue
        r = session_row_from_scid(root_code, s, scid_dir, s - datetime.timedelta(days=1))   # the session opens at 18:00 ET the calendar day before (Sunday for a Monday)
        if r: rows[pd.Timestamp(s)] = dict(hi=r[0], lo=r[1], rhi=r[2], rlo=r[3], source=f'scid:{r[5]}')
    if rows: tab = pd.concat([tab, pd.DataFrame.from_dict(rows, orient='index')]).sort_index()
    return tab, n_store, len(rows)


def read_adr_book(root, d):
    """The stat book's full-session ADR20 for NQ / ES from the nightly file, only when based on a date before d and at most 4 days old; else None (informational, never gates)."""
    try:
        m = json.load(open(ADR_BOOK_PATH))['markets'][root]; b = datetime.date.fromisoformat(m['basedOn'])
        return float(m['adr20']) if b < d and (d - b).days <= 4 else None
    except (OSError, ValueError, KeyError, TypeError): return None


def adr_pack(root, d, cal, root_code, scid_dir, store_dir=STORE_DIR):
    """(adr_full, extra) for one market: the ADR20 pair from the session table plus the book value and the provenance."""
    tab, n_store, n_scid = session_table(root, d, cal, root_code, scid_dir, store_dir)
    af, ac, n = adr_from_sessions(tab, d) if len(tab) else (None, None, 0)
    return af, dict(adr20_cash=_f(ac, 2), adr20_book=_f(read_adr_book(root, d), 2), n_adr_sessions=n, adr_source=f'store {n_store} + scid {n_scid}')


def read_nfp_rows(d):
    """event_calendar NFP rows for date d (the one read-only SELECT; the reader needs the environment's DB settings via oob_orb_live.db_connect)."""
    conn = OL.db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT event_date::text, event_type, event_time_et FROM event_calendar WHERE event_type = 'NFP' AND event_date = %s", [str(d)]); return cur.fetchall()
    finally:
        conn.close()


def persist(ev):
    """ONE row per (root, trade_date); never overwrites (ON CONFLICT DO NOTHING). Returns the id or None."""
    conn = OL.db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(f"INSERT INTO payrolls_am_events ({', '.join(EVENT_COLS)}, detected_at) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}, NOW()::timestamp) "
                        "ON CONFLICT (root, trade_date) DO NOTHING RETURNING id", [ev[c] for c in EVENT_COLS])
            r = cur.fetchone(); return r[0] if r else None
    finally:
        conn.close()


def parse_contracts(arg):
    """'NQH27,ESH27,RTYH27' -> {'NQ': 'NQH27', 'ES': 'ESH27', 'RTY': 'RTYH27'}; a market with no entry is looked up as the newest .scid of its root at run time."""
    import re
    out = {}
    for c in [x.strip().upper() for x in str(arg or '').split(',') if x.strip()]:
        m = re.match(r'^([A-Z]+?)([HMUZ]\d{2})$', c)
        if m and m.group(1) in MARKETS: out[m.group(1)] = c
    return out


def prep_market(root, d, cal, code, scid_dir, store_dir=STORE_DIR):
    """Phase 1 (slow, BEFORE the entry minute): the ADR20 pair for one market. Never raises: a failure is carried as the error text and becomes an ERROR row in phase 2."""
    path = os.path.join(scid_dir, f'{code}.scid') if code else None
    blank = dict(adr20_cash=None, adr20_book=None, n_adr_sessions=0, adr_source=None)
    try:
        if not path or not os.path.exists(path): return dict(path=None, adr=None, extra=blank, err=None)
        adr, extra = adr_pack(root, d, cal, code, scid_dir, store_dir); return dict(path=path, adr=adr, extra=extra, err=None)
    except Exception as e:   # noqa: BLE001
        return dict(path=path, adr=None, extra=blank, err=f'{type(e).__name__}: {str(e)[:200]}')


def decide_market(root, d, now_fn, cal, rel_time, code, prep):
    """Phase 2 (at 08:35:00.5): the three ticks and the decision. Always returns an event dict, never raises."""
    try:
        if prep['err']: raise RuntimeError(prep['err'])
        now = now_fn(); path = prep['path']
        if not path:
            ev = decide_core(root, d, now, cal, rel_time, None, None, None, None, None, None, None, code or root)
            if ev['side'] not in ('NO_SESSION', 'FLAT', 'ERROR'): ev.update(side='STALE', reason='NO_SCID', why=f'no {code or root} .scid found in the data directory')
            return ev
        p0, t0 = last_tick_before(path, et_at(d, T0_SEC)); p5, t5 = last_tick_before(path, et_at(d, ENTRY_SEC)); pl, tl = last_tick_before(path, now, strict=False)
        age = lambda t, ref: None if t is None else (ref - t).total_seconds()
        return decide_core(root, d, now, cal, rel_time, p0, age(t0, et_at(d, T0_SEC)), p5, age(t5, et_at(d, ENTRY_SEC)), pl, age(tl, now), prep['adr'], code, prep['extra'])
    except Exception as e:   # any failure lands as an ERROR event row, never silently nothing
        ev = dict(root=root, trade_date=str(d), side='ERROR', reason='READER_ERROR', why=f'{type(e).__name__}: {str(e)[:200]}', fired_at=f'{d} {hms(ENTRY_SEC)}', expires_at=f'{d} {hms(MARKETS[root]["exit_sec"])}')
        for c in EVENT_COLS: ev.setdefault(c, None)
        return ev


def cmd_fire(a):
    live = not a.at
    now0 = datetime.datetime.fromisoformat(a.at).replace(tzinfo=ET) if a.at else datetime.datetime.now(ET); d = now0.date()
    now_fn = (lambda: datetime.datetime.now(ET)) if live else (lambda: now0)
    rows = read_nfp_rows(d) if not a.nfp_rows else json.loads(a.nfp_rows)
    is_nfp, rel_time = nfp_release(d, rows)
    if not is_nfp:                                   # not a payrolls day: nothing is written, nothing is traded
        print(json.dumps(dict(trade_date=str(d), nfp=False, events=[]))); return
    cal = NL.Calendar(); codes = parse_contracts(a.contracts)
    def _code(root):
        try: return codes.get(root) or OL.find_active_scid(root, d, scid_dir=a.scid_dir)[0]
        except Exception: return None   # noqa: BLE001   a missing code becomes a STALE NO_SCID row below, never a crash
    code_of = {root: _code(root) for root in MARKETS}
    preps = {root: prep_market(root, d, cal, code_of[root], a.scid_dir) for root in MARKETS}      # phase 1: every market's ADR before the entry minute
    if live:                                    # the service starts this ~08:33; the 08:34 bar is complete a hair after 08:35:00
        n = now_fn(); wsec = ENTRY_SEC + DECIDE_AFTER_S - (n.hour * 3600 + n.minute * 60 + n.second + n.microsecond / 1e6)
        if wsec > 0: time.sleep(wsec)   # always wait to 08:35:00.5 (the service's timeout covers start -> decision; an early decision is STALE EARLY_DECISION anyway)
    evs = []
    for root in MARKETS:                        # phase 2: the ticks and the decision, all at ~08:35:00.5
        ev = decide_market(root, d, now_fn, cal, rel_time, code_of[root], preps[root])
        ev['id'] = persist(ev) if (not a.dry and live) else None   # --at (a replay instant) and --dry never write
        evs.append(ev)
    print(json.dumps(dict(trade_date=str(d), nfp=True, events=evs), default=str))


# ------------------------------------------------------------------ selftest (synthetic only)
class TCal(NL.FakeCal):
    """FakeCal plus the sessions() list the ADR window needs."""
    def __init__(self, sess=(), **kw): super().__init__(None, **kw); self.sess = list(sess)
    def sessions(self, a, b): return [x for x in self.sess if a <= x <= b]


def _write_scid(path, ticks):
    """ticks = [(ET datetime, price, volume)] -> a minimal .scid (56-byte header, 40-byte records)."""
    recs = np.zeros(len(ticks), dtype=OL.SCID_DTYPE)
    for j, (t, px, vol) in enumerate(ticks): recs[j]['dt'] = scid_us(t); recs[j]['c'] = px; recs[j]['vol'] = vol
    hdr = bytearray(56); hdr[0:4] = b'SCID'; hdr[4:8] = struct.pack('<I', 56)
    with open(path, 'wb') as f: f.write(bytes(hdr) + recs.tobytes())


def selftest():
    import io, contextlib, tempfile
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    d = datetime.date(2027, 1, 8); cal = TCal(); now = et_at(d, ENTRY_SEC + 1)
    def run(root='NQ', p0=26000.0, p5=26010.0, live=26011.0, p0_age=20.0, p5_age=2.0, live_age=1.0, adr=800.0, now_=None, cal_=None, rel='08:30'):
        return decide_core(root, d, now_ or now, cal_ or cal, rel, p0, p0_age, p5, p5_age, live, live_age, adr, 'NQH27', dict(adr20_cash=600.0, adr20_book=790.0, n_adr_sessions=20, adr_source='x'))
    # ---- 1. the day: NFP only
    chk('NFP day -> (True, 08:30); any other date or type -> (False, None): nothing is written', nfp_release(d, [('2027-01-08', 'NFP', '08:30')]) == (True, '08:30') and nfp_release(d, [('2027-01-07', 'NFP', '08:30')]) == (False, None) and nfp_release(d, [('2027-01-08', 'CPI', '08:30')]) == (False, None))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): cmd_fire(argparse.Namespace(at='2027-01-07 08:35:01', dry=True, contracts='', scid_dir='/nonexistent', nfp_rows='[["2027-01-08", "NFP", "08:30"]]'))
    j = json.loads(buf.getvalue()); chk('fire on a non-NFP date prints nfp false and no events (no calendar, no data, no DB touched)', j['nfp'] is False and j['events'] == [])
    # ---- 2. side, entry clock, exit clock, stop
    up, dn = run(p5=26010.0), run(p5=25990.0)
    chk('first reaction UP (+10) -> SHORT, DOWN -> LONG (AGAINST the first move)', up['side'] == 'SHORT' and dn['side'] == 'LONG' and up['reaction'] == 10.0 and dn['reaction'] == -10.0)
    chk('entry clock: fired_at is 08:35:00 ET of the trade date for every market', all(run(r)['fired_at'] == f'{d} 08:35:00' for r in MARKETS))
    chk('exit clock: NQ 09:29:50, RTY 09:29:50, ES 10:30:00', run('NQ')['expires_at'] == f'{d} 09:29:50' and run('RTY')['expires_at'] == f'{d} 09:29:50' and run('ES')['expires_at'] == f'{d} 10:30:00')
    chk('stop = 0.25 x the FULL-SESSION ADR20 (800 -> 200.00), on the NQ / ES 0.25 tick', up['stop_points'] == 200.0 and STOP_MULT == 0.25 and run(adr=801.3)['stop_points'] == 200.25)
    chk('RTY stop is on the 0.10 tick (adr 37.37 x 0.25 = 9.3425 -> 9.30) and its prices snap to 0.10 (2200.04 -> 2200.0)', run('RTY', p0=2200.04, p5=2203.04, live=2203.0, adr=37.37)['stop_points'] == 9.3 and run('RTY', p0=2200.04, p5=2203.04, live=2203.0, adr=37.37)['p0'] == 2200.0)
    chk('the event carries the cash-hours ADR20 and the stat book value beside the full-session one (the two flavours visible)', up['adr20_full'] == 800.0 and up['adr20_cash'] == 600.0 and up['adr20_book'] == 790.0 and 'cash-hours 600.0' in up['why'])
    chk('event carries every column the table needs, and no outcome / P&L field', set(EVENT_COLS) <= set(up) and not any(k in up for k in ('pnl', 'profit', 'exit_price')))
    # ---- 3. zero reaction, stale, no session
    z = run(p5=26000.0); chk('zero first reaction -> FLAT ZERO_REACTION (a row, never no row)', z['side'] == 'FLAT' and z['reason'] == 'ZERO_REACTION' and z['stop_points'] == 200.0)
    chk('a +0.10 move on RTY is a reaction, +0.04 snaps to zero -> FLAT', run('RTY', p0=2200.0, p5=2200.1, live=2200.1, adr=40.0)['side'] == 'SHORT' and run('RTY', p0=2200.0, p5=2200.04, live=2200.04, adr=40.0)['side'] == 'FLAT')
    r = run(live_age=25.0); chk('newest tick 25 s old -> STALE PRICE_STALE (hr-014), no side', r['side'] == 'STALE' and r['reason'] == 'PRICE_STALE')
    chk('newest tick exactly 20 s old passes; a tick in the FUTURE (-1 s) is STALE', run(live_age=20.0)['side'] == 'SHORT' and run(live_age=-1.0)['side'] == 'STALE')
    chk('no live tick at all -> STALE NO_TICK', run(live=None, live_age=None)['reason'] == 'NO_TICK')
    chk('p0 older than 5 minutes (310 s) or p5 missing -> STALE NO_TICK (the research tolerance)', run(p0_age=310.0)['reason'] == 'NO_TICK' and run(p5=None, p5_age=None)['reason'] == 'NO_TICK' and run(p0_age=300.0)['side'] == 'SHORT')
    chk('ADR not computable -> STALE ADR_UNAVAILABLE', run(adr=None)['reason'] == 'ADR_UNAVAILABLE')
    chk('decision before 08:35:00 (e.g. 08:32:10, review blocker) -> STALE EARLY_DECISION, never a trade', run(now_=et_at(d, 8 * 3600 + 32 * 60 + 10))['reason'] == 'EARLY_DECISION' and run(now_=et_at(d, 8 * 3600 + 32 * 60 + 10))['side'] == 'STALE')
    chk('decision after 08:35:30 -> STALE LATE_START; at 08:35:30 it still passes', run(now_=et_at(d, ENTRY_SEC + 31))['reason'] == 'LATE_START' and run(now_=et_at(d, ENTRY_SEC + 30))['side'] == 'SHORT')
    chk('holiday / weekend -> NO_SESSION', run(cal_=TCal(trading=False))['side'] == 'NO_SESSION')
    chk('half day (closes 13:00) -> FLAT HALF_DAY; a release listed at 10:00 -> FLAT NOT_0830', run(cal_=TCal(close=780))['reason'] == 'HALF_DAY' and run(rel='10:00')['reason'] == 'NOT_0830')
    chk('calendar library missing -> ERROR (never a trade)', run(cal_=TCal(avail=False))['side'] == 'ERROR')
    chk('every setup_type this reader maps to fits VARCHAR(30) (cv-071) and is a name the roster knows', all(len(m['stype'] + '_SHORT') <= 30 for m in MARKETS.values()) and [m['stype'] for m in MARKETS.values()] == ['PAYROLLS_AM_NQ', 'PAYROLLS_AM_MES', 'PAYROLLS_AM_M2K'])
    # ---- 4. the full-session ADR20 (release_grid.adr20), by hand and against a minute-bar frame
    days = pd.bdate_range('2026-11-02', periods=26); full_r, cash_r = [], []; rows = []
    for i, dd in enumerate(days):
        fh, fl = 100.0 + 30 + i, 100.0 - 20; ch, cl = 100.0 + 5 + i * 0.1, 100.0 - 5; full_r.append(fh - fl); cash_r.append(ch - cl); rows.append(dict(hi=fh, lo=fl, rhi=ch, rlo=cl))
    tab = pd.DataFrame(rows, index=days); td = days[25]
    af, ac, n = adr_from_sessions(tab, td.date())
    chk('ADR20 full = mean of the PRIOR 20 session ranges by hand; the day itself is excluded', abs(af - np.mean(full_r[5:25])) < 1e-9 and n == 20)
    chk('ADR20 cash-hours is a DIFFERENT, smaller number (the two flavours are not interchangeable)', abs(ac - np.mean(cash_r[5:25])) < 1e-9 and af > 1.5 * ac)
    mins = []
    for dd, rw in zip(days, rows):
        mins.append(pd.DataFrame({'high': [rw['hi'], rw['lo'] + 1.0], 'low': [rw['hi'] - 1.0, rw['lo']], 'trade_date': [dd, dd]}))
    ref = RG.adr20(pd.concat(mins, ignore_index=True)); chk('ADR20 agrees with release_grid.adr20 on a bar-level frame of the same sessions (the function the research used)', abs(float(ref.loc[td]) - af) < 1e-9)
    chk('only 12 prior sessions (< 15) -> None (ADR_UNAVAILABLE); 15 present is enough', adr_from_sessions(tab.iloc[:13], days[12].date())[0] is None and adr_from_sessions(tab.iloc[:16], days[15].date())[0] is not None)
    # ---- 5. ticks and the history table (synthetic .scid files and a synthetic stitched store)
    with tempfile.TemporaryDirectory() as td_:
        p = os.path.join(td_, 'NQE2E.scid'); T = lambda sec, ms=0: et_at(d, sec) + datetime.timedelta(milliseconds=ms)
        _write_scid(p, [(T(8 * 3600 + 29 * 60 + 20), 26000.0, 1), (T(T0_SEC - 1), 26001.0, 2), (T(T0_SEC), 9999.0, 1), (T(ENTRY_SEC - 2), 26010.0, 1), (T(ENTRY_SEC - 1), 5555.0, 0),
                        (T(ENTRY_SEC, 200), 26012.0, 3), (T(ENTRY_SEC + 1), 26013.0, 1)])
        a0, t0 = last_tick_before(p, T(T0_SEC)); a5, t5 = last_tick_before(p, T(ENTRY_SEC)); al, tl = last_tick_before(p, T(ENTRY_SEC, 500), strict=False)
        chk('last_tick_before: the last REAL trade strictly before the instant (08:29:59 -> 26001.0; 08:34:58 -> 26010.0; the zero-volume 5555 is skipped); non-strict reads the newest', a0 == 26001.0 and a5 == 26010.0 and al == 26012.0 and (T(ENTRY_SEC) - t5).total_seconds() == 2.0)
        n_, hi, lo, rhi, rlo = scid_window_stats(p, T(0), T(ENTRY_SEC), T(8 * 3600), T(9 * 3600), chunk=2)
        chk('scid_window_stats (chunked, 2 records at a time): 4 real ticks before 08:35 (the zero-volume one is skipped), hi 26010 lo 9999 over the window', n_ == 4 and hi == 26010.0 and lo == 9999.0)
        chk('prev_quarter_code: NQH27 -> NQZ26, RTYM27 -> RTYH27, ESZ26 -> ESU26; garbage -> None', prev_quarter_code('NQH27') == 'NQZ26' and prev_quarter_code('RTYM27') == 'RTYH27' and prev_quarter_code('ESZ26') == 'ESU26' and prev_quarter_code('x') is None)
        # a two-session history on two contracts: the file with more ticks that session wins
        d1, d2 = datetime.date(2027, 1, 5), datetime.date(2027, 1, 6)
        def day_ticks(dd, base, n_ticks, rng_pts):
            t0_ = et_at(dd - datetime.timedelta(days=1), 18 * 3600); step = (23 * 3600 - 60) / n_ticks
            return [(t0_ + datetime.timedelta(seconds=i * step), base + (rng_pts if i == n_ticks // 2 else (-rng_pts if i == n_ticks // 3 else 0.0)), 1) for i in range(n_ticks)]
        _write_scid(os.path.join(td_, 'NQH27.scid'), day_ticks(d1, 26000.0, 2000, 50.0) + day_ticks(d2, 26000.0, 1500, 70.0))
        _write_scid(os.path.join(td_, 'NQZ26.scid'), day_ticks(d1, 26000.0, 500, 999.0) + day_ticks(d2, 26000.0, 3000, 40.0))
        r1 = session_row_from_scid('NQH27', d1, td_, d1 - datetime.timedelta(days=1)); r2 = session_row_from_scid('NQH27', d2, td_, d2 - datetime.timedelta(days=1))
        chk('session_row_from_scid: the contract with MORE ticks that session wins (d1 -> NQH27 range 100, d2 -> NQZ26 range 80); the rest of the file is ignored', r1[5] == 'NQH27' and abs(r1[0] - r1[1] - 100.0) < 1e-6 and r2[5] == 'NQZ26' and abs(r2[0] - r2[1] - 80.0) < 1e-6)
        # a synthetic stitched store holding one session; the other comes from ticks
        import pyarrow  # noqa: F401
        store = os.path.join(td_, 'store'); os.makedirs(store)
        idx = pd.date_range(et_at(d1 - datetime.timedelta(days=1), 18 * 3600), periods=1380, freq='min').tz_convert('UTC'); hi_ = np.full(1380, 26010.0); lo_ = np.full(1380, 25990.0); hi_[100] = 26100.0
        pd.DataFrame({'high': hi_, 'low': lo_, 'trade_date': pd.Timestamp(d1)}, index=idx).to_parquet(os.path.join(store, 'stitched_1m_NQ.parquet'))
        tab2, n_store, n_scid = session_table('NQ', d2 + datetime.timedelta(days=1), TCal(sess=[d1, d2]), 'NQH27', td_, store)
        chk('session_table: the stored session comes from the store (range 110 = 26100 - 25990), the missing one from ticks; counts 1 + 1', n_store == 1 and n_scid == 1 and abs(tab2.loc[pd.Timestamp(d1), 'hi'] - tab2.loc[pd.Timestamp(d1), 'lo'] - 110.0) < 1e-6 and tab2.loc[pd.Timestamp(d2), 'source'].startswith('scid:'))
        # ---- 6. end to end on the file of section 5 (replay instant, no DB)
        pre = dict(path=p, adr=200.0, extra=dict(adr20_cash=150.0, adr20_book=None, n_adr_sessions=20, adr_source='t'), err=None)
        e1 = decide_market('NQ', d, lambda: T(ENTRY_SEC, 500), TCal(), '08:30', 'NQH27', pre)
        chk('end to end: p0 26001.0 -> p5 26010.0 (+9.0) -> SHORT, stop 50.00 (0.25 x 200), live 26012.0, entry 08:35:00, exit 09:29:50', e1['side'] == 'SHORT' and e1['reaction'] == 9.0 and e1['stop_points'] == 50.0 and e1['live_price'] == 26012.0 and e1['expires_at'] == f'{d} 09:29:50')
        e2 = decide_market('NQ', d, lambda: T(ENTRY_SEC, 500), TCal(), '08:30', 'NQH27', dict(pre, err='boom'))
        e3 = decide_market('NQ', d, lambda: T(ENTRY_SEC, 500), TCal(), '08:30', 'NQH27', dict(pre, path=None))
        chk('a failure in the plumbing is an ERROR row, a missing file a STALE NO_SCID row: never no row', e2['side'] == 'ERROR' and e2['reason'] == 'READER_ERROR' and e3['side'] == 'STALE' and e3['reason'] == 'NO_SCID')
        e4 = decide_market('NQ', d, lambda: T(ENTRY_SEC + 40), TCal(), '08:30', 'NQH27', pre); chk('the newest tick 40 s old at the decision -> STALE (a frozen feed never trades)', e4['side'] == 'STALE')
    chk('parse_contracts: names by root, garbage ignored', parse_contracts('NQH27, esh27,RTYH27,FOO1') == {'NQ': 'NQH27', 'ES': 'ESH27', 'RTY': 'RTYH27'})
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


def main():
    p = argparse.ArgumentParser(); p.add_argument('stage', choices=['selftest', 'dry', 'fire'])
    p.add_argument('--at'); p.add_argument('--dry', action='store_true'); p.add_argument('--contracts', default=''); p.add_argument('--scid-dir', default=OL.DEFAULT_SCID_DIR)
    p.add_argument('--nfp-rows', default='')   # replay / test only: a JSON list of [date, type, time] instead of the event_calendar SELECT
    a = p.parse_args()
    if a.stage == 'dry': a.dry = True
    {'selftest': selftest, 'dry': lambda: cmd_fire(a), 'fire': lambda: cmd_fire(a)}[a.stage]()


if __name__ == '__main__':
    main()
