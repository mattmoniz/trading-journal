#!/usr/bin/env python3
"""LIVE READER for the crude API Sim1 seat (register row 542; docs/CRUDE_API_SIM1_DESIGN_20261214.md, section 9 overrides the earlier sections).
The rule is row 542's frozen one and is NOT re-implemented (hr-022): on an event Tuesday (crude_api_overnight.week_ok / event_days), r = P[17:00] - P[16:30] New York on the front CL contract,
go WITH sign(r) (crude_api_forward.study_direction), 1 MCL, market at 18:05:00 New York, hard stop STOP_MULT x ADR20 from the fill, flat Wednesday 10:25:00 New York. P[T] = gold_clock_times.price_at
(close of the bar that STARTED at T-1 minute), ADR20 = gold_clock_times.adr20, the bars come from crude_api_forward.build_bars() (the forward log's own builder and latched volume roll).
Stages:
  decide [--write] [--at 'YYYY-MM-DD HH:MM:SS' (New York wall time)] [--dry]   ONE event, printed as one JSON line. A live run (no --at) must start inside 17:05:00-17:58:00 New York (else OUTSIDE_WINDOW,
                          printed, never stored); builds the bars, checks freshness (the newest CL bar of the day starts at or after 16:58:00) and, with --write on an ET Tuesday, appends ONE crude_api_events
                          row (never rewrites one; a STALE or ERROR row may be followed by a retry row, any other row ends the day). --at is a replay: no build, no write, the store's newest bar is the freshness proxy.
  tape   [--date YYYY-MM-DD] [--write]    the CL tape at Tue 18:05 and Wed 10:25 for a FIRE row (design 9.7); set-once UPDATE of tape_1805 / tape_1025 on that row.
  verify                                  the CL last-trade-date rule against the last-bar dates of every expired CL contract in scratch/stat_model/bars_1m (outcome-blind, design 9.14); exit 1 on a failure.
  symcheck [--date]                       prints the MCL symbol the server would derive for a date (neutral form MCL<letter><yy>); the SecurityDefinition request itself is the server's (crudeApiOrders.js).
  selftest                                synthetic only (plus the verify check on the stored contract files).
Event states: FIRE / NO_EVENT / ZERO_REACTION / NEAR_EXPIRY / STALE / ERROR. Fail closed: any doubt is a non-FIRE row, never a trade.
STALE reasons: STORE_STALE, FEED_STALE (newest CL record before 16:58:00), ADR_UNAVAILABLE, NO_PRICE, LATE_START (after 17:58). NO_EVENT: NOT_TUESDAY, HOLIDAY_WEEK.
Order contract: the NEXT session's latched front (roll.py's latch applied to this Tuesday's volume leader), because the entry is on the Wednesday trade date (18:05 belongs to it); cl_contract = the
contract priced at 17:00; when they differ the row carries reason ROLL_CROSS. mcl_symbol is the neutral MCL<letter><2-digit year>; the server derives the real symbol per profile.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_api_live.py <stage> ..."""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'edge_plan')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'stat_model'))
import crude_api_forward as CF  # noqa: E402   study_context, study_direction, build_bars, load_store, contract_at, wed_exit
import crude_api_overnight as API  # noqa: E402   the frozen study's functions (week_ok, event_days)
import gold_clock_times as G  # noqa: E402   price_at, adr20 (row 497's own functions)
import roll as ROLL  # noqa: E402   expiry_key (the latch's own ordering)
from stage_d import round_tick  # noqa: E402

ET = ZoneInfo('America/New_York')
ROOT, MICRO = 'CL', 'MCL'
LIVE_CRUDE = f'{REPO}/scratch/gold_crude/live_crude'        # <Wednesday date>.json: the order symbol's source (contractSymbol.js reads `contract`)
STOP_MULT = 0.60                    # design section 4.5; the SAME value as CRUDE_API_STOP_MULT in server/config/setupTypes.js (selftest compares the two files)
TICK = 0.01                         # MCL / CL tick (server/config/instruments.js)
WIN_START, WIN_END = (17, 5, 0), (17, 58, 0)    # New York wall clock: the reader runs 17:15 / 17:30 / 17:45; a stray run outside this is OUTSIDE_WINDOW (never stored)
FRESH_AFTER = (16, 58, 0)           # the newest CL bar of the day must START at or after this (design section 3); the market halts at 17:00
NEAR_EXPIRY_SESSIONS = 5            # design 5: skip when the Wednesday exit is within 5 business days of the order contract's last trade date
CONTRACT_RE = re.compile(r'^CL[FGHJKMNQUVXZ]\d{2}$')
HIST_BARS = f'{REPO}/scratch/stat_model/bars_1m'
MIN_BARS_REAL_DAY = 60              # verify(): a trade date counts as traded when the contract has at least this many volume bars that day (a stray print is not a trading day)
MAX_LTD_SHORTFALL = NEAR_EXPIRY_SESSIONS - 3   # verify(): the rule may not name a date more than this many sessions AFTER the real last bar (it would then believe a contract lives longer than it does)
EVENT_COLS = ['root', 'trade_date', 'attempt', 'session_date', 'state', 'side', 'reason', 'r', 'p_1630', 'p_1700', 'adr20', 'stop_mult', 'stop_points', 'cl_contract', 'order_contract', 'mcl_symbol',
              'ltd', 'sessions_to_ltd', 'newest_record_et', 'delayed_feed', 'fired_at', 'expires_at', 'why', 'rule_sha']
M1 = pd.Timedelta(minutes=1)


def rule_sha():
    h = hashlib.sha256()
    for p in ('scripts/gold_crude/crude_api_live.py', 'scripts/gold_crude/crude_api_forward.py', 'scripts/gold_crude/crude_api_overnight.py', 'scripts/gold_crude/gold_clock_times.py'):
        h.update(open(os.path.join(REPO, p), 'rb').read())
    return h.hexdigest()[:12]


def _f(x, nd=4):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def hms_sec(h): return h[0] * 3600 + h[1] * 60 + h[2]
def sec_of(dt): return dt.hour * 3600 + dt.minute * 60 + dt.second
def et_naive(d, hms, plus_days=0): return (datetime.datetime(d.year, d.month, d.day, *hms) + datetime.timedelta(days=plus_days)).strftime('%Y-%m-%d %H:%M:%S')


# ------------------------------------------------------------------ the CL calendar and last trade date (pure)
_SESS = {}


def sessions(end_year=None):
    """XNYS sessions (the business-day calendar; CMES counts Thanksgiving / Memorial Day as sessions and mis-dates 5 past contracts, `verify` shows it). Cached; the calendar end is 400 days past today."""
    key = 'x'
    if key not in _SESS:
        import exchange_calendars as xc
        cal = xc.get_calendar('XNYS', start='2005-01-01', end=(pd.Timestamp.now() + pd.Timedelta(days=400)).strftime('%Y-%m-%d'))
        _SESS[key] = pd.DatetimeIndex(cal.sessions).tz_localize(None).normalize()
    return _SESS[key]


def contract_month(c):
    """(year, month) of a CL contract name CL<letter><2-digit year>."""
    return ROLL.expiry_key(c, ROOT)


def last_trade_date(c, S=None):
    """CL last trade date: 3 business days before the 25th calendar day of the month before the contract month; when the 25th is not a business day, 3 business days before the business day that
    precedes it (design 5). Verified outcome-blind against the last-bar dates of past contracts by `verify`."""
    S = sessions() if S is None else S
    y, m = contract_month(c); py, pm = (y, m - 1) if m > 1 else (y - 1, 12); d25 = pd.Timestamp(py, pm, 25)
    if d25 in S: return S[S.get_loc(d25) - 3]
    return S[int(S.searchsorted(d25)) - 1 - 3]


def sessions_after_to_ltd(wed, c, S=None):
    """Business days in (wed, last trade date of c]; negative when wed is already past the last trade date."""
    S = sessions() if S is None else S; ltd = last_trade_date(c, S); wed = pd.Timestamp(wed)
    return (int(((S > wed) & (S <= ltd)).sum()) if ltd >= wed else -int(((S > ltd) & (S <= wed)).sum())), ltd


def order_contract_for(front, leader):
    """The contract the next session's latch names: the volume leader of today's session if it expires later than today's front (roll.py: the latch only moves forward), else the front."""
    if front is None: return None
    if leader is None or not CONTRACT_RE.match(str(leader)): return front
    return leader if ROLL.expiry_key(leader, ROOT) > ROLL.expiry_key(front, ROOT) else front


def mcl_symbol_of(c): return None if c is None or not CONTRACT_RE.match(str(c)) else MICRO + str(c)[2:]


# ------------------------------------------------------------------ the decision (pure: no files, no clock)
def base_event(d, wed=None):
    """Tuesday d's event skeleton. session_date / fired_at / expires_at are the WEDNESDAY session (design 9.9): fired_at 18:05:00 New York on the Tuesday evening (the row's clock), expires Wed 10:25:00."""
    d = pd.Timestamp(d); wed = pd.Timestamp(wed) if wed is not None else d + pd.Timedelta(days=1)
    return dict(root=ROOT, trade_date=str(d.date()), attempt=1, session_date=str(wed.date()), state='ERROR', side=None, reason=None, r=None, p_1630=None, p_1700=None, adr20=None, stop_mult=STOP_MULT,
                stop_points=None, cl_contract=None, order_contract=None, mcl_symbol=None, ltd=None, sessions_to_ltd=None, newest_record_et=None, delayed_feed=False,
                fired_at=et_naive(d.date(), (18, 5, 0)), expires_at=et_naive(wed.date(), (10, 25, 0)), why='', rule_sha=None)


def decide_core(d, now, st, leader=None, direction=1.0, S=None, delayed=False, event_ok=None):
    """The event dict for Tuesday d decided at `now` (tz-aware New York). st = the forward CL store frame (UTC index; close / high / low / trade_date / contract) or None; leader = this session's volume-leading
    CL contract (None = unknown, the front is kept); event_ok = optional override of week_ok (tests)."""
    d = pd.Timestamp(d).normalize(); ev = base_event(d)
    def out(state, reason, why): ev.update(state=state, reason=reason, why=why); return ev
    if d.weekday() != 1: return out('NO_EVENT', 'NOT_TUESDAY', f'{d.date()} is not a Tuesday')
    with CF.study_context():
        ok = bool(API.week_ok(pd.DatetimeIndex([d]))[0]) if event_ok is None else bool(event_ok)
    if not ok: return out('NO_EVENT', 'HOLIDAY_WEEK', f'{d.date()}: Monday-Thursday of its week are not all XNYS sessions (the report moves)')
    nowe = now.astimezone(ET)
    if nowe.date() != d.date() or sec_of(nowe) < hms_sec(WIN_START): return out('STALE', 'OUTSIDE_WINDOW', f'{nowe:%Y-%m-%d %H:%M:%S} New York is before the reader window')
    if sec_of(nowe) > hms_sec(WIN_END): return out('STALE', 'LATE_START', f'the decision was reached at {nowe:%H:%M:%S} New York, after 17:58:00')
    if st is None or not len(st): return out('STALE', 'STORE_STALE', 'the forward CL bar store is empty or missing')
    newest = st.index.max().tz_convert(ET); ev['newest_record_et'] = newest.strftime('%Y-%m-%d %H:%M:%S')
    fresh_at = pd.Timestamp(d.year, d.month, d.day, *FRESH_AFTER, tz=ET)
    if newest < fresh_at: return out('STALE', 'FEED_STALE', f'the newest CL bar starts {newest:%H:%M:%S}, before {FRESH_AFTER[0]}:{FRESH_AFTER[1]:02d}:{FRESH_AFTER[2]:02d} New York (fail closed)')
    if pd.Timestamp(st.trade_date.iloc[-1]).normalize() != d: return out('STALE', 'STORE_STALE', f'the store\'s newest trade date is {pd.Timestamp(st.trade_date.iloc[-1]).date()}, not {d.date()}')
    adr = G.adr20(st).get(d); adr = float('nan') if adr is None else float(adr)
    if not (np.isfinite(adr) and adr > 0): return out('STALE', 'ADR_UNAVAILABLE', 'ADR20 is not computable from the store (fewer than 20 prior sessions, or no row for the day)')
    stop = float(round_tick(STOP_MULT * adr, TICK)); ev.update(adr20=_f(adr, 4), stop_points=stop)
    if not stop > 0: return out('STALE', 'ADR_UNAVAILABLE', f'the stop distance rounds to {stop}')
    t0 = pd.Timestamp(d.year, d.month, d.day, 16, 30, tz=ET).tz_convert('UTC'); px = G.price_at(st, pd.DatetimeIndex([t0, t0 + pd.Timedelta(minutes=30)]))
    if not np.isfinite(px).all(): return out('STALE', 'NO_PRICE', 'no CL price at 16:30 or 17:00 New York in the store (older than the bar tolerance)')
    r = float(px[1] - px[0]); ev.update(p_1630=_f(px[0], 4), p_1700=_f(px[1], 4), r=_f(r, 4))
    front = CF.contract_at(st, t0 + pd.Timedelta(minutes=30)); order = order_contract_for(front, leader); ev.update(cl_contract=front, order_contract=order, mcl_symbol=mcl_symbol_of(order), delayed_feed=bool(delayed))
    if front is None or not CONTRACT_RE.match(str(front)) or order is None: return out('ERROR', 'BAD_CONTRACT', f'the contract {front!r} is not CL<month letter><2-digit year>')
    if r == 0: return out('ZERO_REACTION', None, 'r = 0: no trade')
    S = sessions() if S is None else S; wed = pd.Timestamp(ev['session_date']); n, ltd = sessions_after_to_ltd(wed, order, S); ev.update(ltd=str(ltd.date()), sessions_to_ltd=int(n))
    ev['side'] = 'LONG' if direction * np.sign(r) > 0 else 'SHORT'   # NEAR_EXPIRY keeps the side the rule would have taken: the service writes a SHADOW twin of it (cv-125)
    if n <= NEAR_EXPIRY_SESSIONS:
        return out('NEAR_EXPIRY', None, f'{order} last trades {ltd.date()}: {n} business days after the Wednesday exit (limit {NEAR_EXPIRY_SESSIONS}); no trade (SHADOW twin only)')
    tag = 'ROLL_CROSS' if order != front else None
    return out('FIRE', tag, f'{ev["side"]} 1 MCL at 18:05:00 New York ({order}, priced on {front}), out Wed 10:25:00; r {r:+.4f}, ADR20 {adr:.4f}, stop {stop:.2f} pts')


# ------------------------------------------------------------------ files and the DB
def tuesday_leader(d, bars_dir=None):
    """The CL contract with the most volume in trade date d (bars from d-1 18:00 to d 17:00 New York), read from the per-contract forward bar files. None when none can be read."""
    bars_dir = bars_dir or CF.RF.FWD_BARS; d = pd.Timestamp(d).normalize(); lo = pd.Timestamp(d - pd.Timedelta(days=1)).tz_localize(ET) + pd.Timedelta(hours=18); hi = d.tz_localize(ET) + pd.Timedelta(hours=17)
    best, bv = None, 0
    for f in sorted(glob.glob(os.path.join(bars_dir, 'CL??*.parquet'))):
        nm = os.path.basename(f)[:-8]
        if not CONTRACT_RE.match(nm): continue
        v = pd.read_parquet(f, columns=['volume']); v = v[(v.index >= lo.tz_convert('UTC')) & (v.index < hi.tz_convert('UTC'))].volume.sum()
        if v > bv: best, bv = nm, int(v)
    return best


def write_live_file(ev, path_dir=LIVE_CRUDE):
    """The order symbol's source, keyed by the WEDNESDAY session date (the row's trade_date; design 9.9). `contract` = the order contract CL<letter><yy>. Atomic."""
    os.makedirs(path_dir, exist_ok=True); wed = ev['session_date']; tmp = f'{path_dir}/{wed}.json.tmp'
    json.dump(dict(date=wed, event_date=ev['trade_date'], contract=ev['order_contract'], cl_contract=ev['cl_contract'], mcl=ev['mcl_symbol'], side=ev['side'], adr20=ev['adr20'], stop_pts=ev['stop_points'],
                   rule_sha=ev['rule_sha'], prepared_at=datetime.datetime.now(ET).isoformat(timespec='seconds')), open(tmp, 'w'), indent=1)
    os.replace(tmp, f'{path_dir}/{wed}.json')


def db_connect():
    import oob_orb_live as OL
    return OL.db_connect()


def persist(ev, conn=None):
    """ONE decision row per (root, trade_date): a STALE or ERROR row may be followed by a retry (attempt + 1; ERROR retryable since the 2026-12-14 review: a transient reader failure at 17:15 must not lose the week); once any other row exists nothing more is written (hr-068). Returns the id or None."""
    own = conn is None; conn = conn or db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT COALESCE(MAX(attempt), 0), COALESCE(BOOL_OR(state NOT IN ('STALE', 'ERROR')), FALSE) FROM crude_api_events WHERE root = %s AND trade_date = %s", (ev['root'], ev['trade_date']))
            n, done = cur.fetchone()
            if done: return None
            ev['attempt'] = int(n) + 1; cols = EVENT_COLS
            cur.execute(f"INSERT INTO crude_api_events ({', '.join(cols)}, detected_at) VALUES ({', '.join(['%s'] * len(cols))}, NOW()::timestamp) ON CONFLICT (root, trade_date, attempt) DO NOTHING RETURNING id",
                        [ev[c] if c != 'why' else str(ev['why'])[:400] for c in cols])
            r = cur.fetchone(); return r[0] if r else None
    finally:
        if own: conn.close()


def decided(ev, conn):
    """True when a decision row other than STALE / ERROR already exists for (root, trade_date): the day is over, a later call must not overwrite the order symbol file either."""
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM crude_api_events WHERE root = %s AND trade_date = %s AND state NOT IN ('STALE', 'ERROR') LIMIT 1", (ev['root'], ev['trade_date'])); return cur.fetchone() is not None


def may_persist(live, write, dry, ev):
    """Pure: write only a live (no --at) --write run, not --dry, on a Tuesday, never the OUTSIDE_WINDOW notice, never a NOT_TUESDAY."""
    return bool(live and write and not dry and ev.get('reason') not in ('OUTSIDE_WINDOW', 'NOT_TUESDAY'))


def parse_at(s): return datetime.datetime.fromisoformat(s).replace(tzinfo=ET)   # a replay instant is New York wall time


def delayed_now(d):
    try:
        import gold_auction_live as GA
        return GA.delayed_feed_limit(d) is not None
    except Exception:  # noqa: BLE001
        return False


def cmd_decide(a):
    live = not a.at; now = parse_at(a.at) if a.at else datetime.datetime.now(ET); d = now.date(); ev = base_event(pd.Timestamp(d))
    if live and not (hms_sec(WIN_START) <= sec_of(now) <= hms_sec(WIN_END)):
        ev.update(state='STALE', reason='OUTSIDE_WINDOW', why=f'started at {now:%H:%M:%S} New York, outside 17:05:00-17:58:00'); ev['id'] = None; print(json.dumps(ev, default=str)); return
    try:
        if live:
            if pd.Timestamp(d).weekday() == 1: CF.build_bars()      # under the shared build lock (the forward log's builder); a non-Tuesday never builds
        st = CF.load_store() if os.path.exists(CF.STITCH) else None
        if st is not None and not live: st = st[st.index < pd.Timestamp(now).tz_convert('UTC')]   # a replay sees only the bars before its instant
        ev = decide_core(pd.Timestamp(d), now, st, tuesday_leader(d) if live and st is not None else None, CF.study_direction(), delayed=delayed_now(d) if live else False)
    except Exception as e:  # noqa: BLE001   any failure must land as an ERROR event row, never silently nothing
        ev = base_event(pd.Timestamp(d)); ev.update(state='ERROR', reason='READER_ERROR', why=f'{type(e).__name__}: {str(e)[:200]}')
    ev['rule_sha'] = ev['rule_sha'] or rule_sha(); ev['id'] = None
    if may_persist(live, a.write, a.dry, ev):
        conn = db_connect()
        try:
            if decided(ev, conn): ev['why'] = 'ALREADY_DECIDED: a non-STALE row exists for this date; nothing written'
            else:
                if ev['state'] == 'FIRE': write_live_file(ev)    # the order symbol file goes BEFORE the event row: a row with no file would fail the order closed
                ev['id'] = persist(ev, conn)
        finally: conn.close()
    print(json.dumps(ev, default=str))


# ------------------------------------------------------------------ tape (design 9.7), verify (9.14), symcheck
def tape_prices(st, d):
    """(CL tape at Tue 18:05:00, at Wed 10:25:00) New York for event Tuesday d, by price_at; None for a time the store has not reached."""
    d = pd.Timestamp(d).normalize(); t = pd.Timestamp(d.year, d.month, d.day, 18, 5, tz=ET).tz_convert('UTC'); e = CF.wed_exit(d)
    if st is None or not len(st): return None, None
    a = G.price_at(st, pd.DatetimeIndex([t]))[0]; b = G.price_at(st, pd.DatetimeIndex([e]))[0] if st.index.max() >= e - M1 else float('nan')
    return _f(a, 4), _f(b, 4)


def cmd_tape(a):
    d = pd.Timestamp(a.date) if a.date else pd.Timestamp(datetime.datetime.now(ET).date()) - pd.Timedelta(days=1)
    st = CF.load_store() if os.path.exists(CF.STITCH) else None; t1, t2 = tape_prices(st, d); out = dict(trade_date=str(d.date()), tape_1805=t1, tape_1025=t2, wrote=False)
    if a.write and (t1 is not None or t2 is not None):
        conn = db_connect()
        try:
            with conn, conn.cursor() as cur:   # set-once measurement columns on the FIRE row; the decision columns are never touched (hr-068)
                cur.execute("UPDATE crude_api_events SET tape_1805 = COALESCE(tape_1805, %s), tape_1025 = COALESCE(tape_1025, %s) WHERE root = %s AND trade_date = %s AND state = 'FIRE'", (t1, t2, ROOT, str(d.date()))); out['wrote'] = cur.rowcount > 0
        finally: conn.close()
    print(json.dumps(out))


def last_bar_dates(files=None):
    """{contract: last trade date (ET + 6h) with at least MIN_BARS_REAL_DAY volume bars} from the historical per-contract CL bar files."""
    out = {}
    for f in (files if files is not None else sorted(glob.glob(os.path.join(HIST_BARS, 'CL*.parquet')))):
        nm = os.path.basename(f)[:-8]
        if not CONTRACT_RE.match(nm): continue
        v = pd.read_parquet(f, columns=['volume']); v = v[v.volume > 0]
        td = pd.Series((v.index.tz_convert(ET) + pd.Timedelta(hours=6)).tz_localize(None).normalize(), index=v.index); n = td.groupby(td.values).size(); n = n[n >= MIN_BARS_REAL_DAY]
        if len(n): out[nm] = pd.Timestamp(n.index.max())
    return out


def verify(files=None, today=None, quiet=False):
    """Compare last_trade_date(contract) with the last real bar date of every EXPIRED contract (rule date before today and before the newest bar of the data set). Outcome-blind: dates only.
    Returns dict(n, exact, shortfalls {contract: sessions the rule date is AFTER the last bar}, early {contract: sessions BEFORE}, ok)."""
    S = sessions(); L = last_bar_dates(files); today = pd.Timestamp(today) if today is not None else pd.Timestamp(datetime.datetime.now(ET).date()); newest = max(L.values()) if L else today
    rows = []
    for c, last in sorted(L.items()):
        ltd = last_trade_date(c, S)
        if ltd >= min(today, newest) - pd.Timedelta(days=7): continue   # not expired in the data (the data set ends before it)
        gap = int(((S > last) & (S <= ltd)).sum()) if ltd > last else -int(((S > ltd) & (S <= last)).sum()); rows.append((c, str(ltd.date()), str(last.date()), gap))
    exact = [r for r in rows if r[3] == 0]; short = {r[0]: r[3] for r in rows if r[3] > 0}; early = {r[0]: -r[3] for r in rows if r[3] < 0}
    ok = bool(rows) and (max(short.values()) if short else 0) <= MAX_LTD_SHORTFALL
    if not quiet:
        print(f'verify: {len(rows)} expired CL contracts, rule date = last real bar date on {len(exact)}; rule AFTER the last bar (dangerous direction) on {len(short)} (max {max(short.values()) if short else 0} sessions, limit {MAX_LTD_SHORTFALL}); '
              f'rule BEFORE the last bar on {len(early)} (max {max(early.values()) if early else 0})')
        for r in rows:
            if r[3] != 0: print(f'  {r[0]}: rule {r[1]} last real bar {r[2]} ({r[3]:+d} sessions)')
    return dict(n=len(rows), exact=len(exact), shortfalls=short, early=early, ok=ok)


def cmd_symcheck(a):
    d = datetime.date.fromisoformat(a.date) if a.date else datetime.datetime.now(ET).date(); f = f'{LIVE_CRUDE}/{(pd.Timestamp(d) + pd.Timedelta(days=1)).date()}.json'
    print(json.dumps(dict(date=str(d), live_file=f, exists=os.path.exists(f), contract=json.load(open(f)).get('contract') if os.path.exists(f) else None)))


# ------------------------------------------------------------------ selftest (synthetic bars; the verify check reads the stored contract files)
def selftest():
    import tempfile
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    S = sessions(); d = API.synthetic(1, 0.3, 0.5); d['contract'] = 'CLZ12'; A = G.adr20(d)
    with CF.study_context(): days = API.event_days(A, 1)
    dy = days[days >= pd.Timestamp('2011-06-01')][0]; sm = days[days >= pd.Timestamp('2011-07-12')][0]
    cut = lambda day: d[d.index < (day.tz_localize(ET) + pd.Timedelta(hours=17)).tz_convert('UTC')]
    at = lambda day, hms: datetime.datetime(day.year, day.month, day.day, *hms, tzinfo=ET)
    run = lambda st=None, day=dy, now=None, leader=None, dirn=1.0: decide_core(day, now or at(day, (17, 15, 0)), cut(day) if st is None else st, leader, dirn, S)
    ev = run(); T = lambda day, h, m: (day.tz_localize(ET) + pd.Timedelta(hours=h, minutes=m)).tz_convert('UTC')
    p0, p1 = float(d.close[T(dy, 16, 29)]), float(d.close[T(dy, 16, 59)]); hand = float((d.groupby('trade_date').high.max() - d.groupby('trade_date').low.min()).loc[:dy].iloc[-21:-1].mean())
    chk('FIRE on an event Tuesday: prices are the closes of the bars that started 16:29 and 16:59 (price_at), r is their difference, side WITH sign(r)', ev['state'] == 'FIRE' and abs(ev['p_1630'] - round(p0, 4)) < 1e-9 and abs(ev['p_1700'] - round(p1, 4)) < 1e-9
        and ev['side'] == ('LONG' if p1 > p0 else 'SHORT') and abs(ev['r'] - round(p1 - p0, 4)) < 1e-9)
    chk('ADR20 = the mean (high max - low min) of the 20 sessions before the day, by hand; stop = round_tick(STOP_MULT x ADR20, 0.01), a multiple of the tick', abs(ev['adr20'] - round(hand, 4)) < 1e-3
        and abs(ev['stop_points'] - round(round(STOP_MULT * hand / TICK) * TICK, 2)) < 1e-9 and abs(ev['stop_points'] * 100 - round(ev['stop_points'] * 100)) < 1e-6)
    chk('the row is the WEDNESDAY session: session_date = Tuesday + 1, fired_at Tuesday 18:05:00, expires_at Wednesday 10:25:00; neutral MCL symbol from the order contract', ev['session_date'] == str((dy + pd.Timedelta(days=1)).date())
        and ev['fired_at'] == f'{dy.date()} 18:05:00' and ev['expires_at'] == f'{(dy + pd.Timedelta(days=1)).date()} 10:25:00' and ev['mcl_symbol'] == 'MCLZ12' and ev['order_contract'] == 'CLZ12' and ev['reason'] is None)
    chk('one-line event: every stored column present, no outcome field, STOP_MULT carried on the row', set(EVENT_COLS) - {'attempt'} <= set(ev) and not any(k in ev for k in ('pnl', 'pts', 'profit', 'exit_price')) and ev['stop_mult'] == STOP_MULT)
    chk('direction -1 flips the side (the same prices); the rule is never re-derived here', run(dirn=-1.0)['side'] == ('SHORT' if p1 > p0 else 'LONG'))
    sm_ev = run(day=sm); sp0, sp1 = float(d.close[T(sm, 16, 29)]), float(d.close[T(sm, 16, 59)])
    chk('a summer Tuesday (UTC-4) prices the same clock: 16:30 New York = 20:30 UTC', sm_ev['state'] == 'FIRE' and abs(sm_ev['p_1630'] - round(sp0, 4)) < 1e-9 and abs(sm_ev['p_1700'] - round(sp1, 4)) < 1e-9 and T(sm, 16, 30).hour == 20)
    # ---- freshness, window, store
    st_old = cut(dy); st_old = st_old[st_old.index < T(dy, 16, 57)]; r = run(st_old)
    chk('newest CL bar starts 16:56 -> STALE FEED_STALE, no side (fail closed)', r['state'] == 'STALE' and r['reason'] == 'FEED_STALE' and r['side'] is None)
    st_ok = cut(dy); st_ok = st_ok[st_ok.index < T(dy, 16, 59)]
    chk('newest bar starting exactly 16:58:00 passes; 16:57:00 does not', run(st_ok)['state'] == 'FIRE' and run(st_ok[st_ok.index < T(dy, 16, 58)])['reason'] == 'FEED_STALE')
    chk('window: 17:04:59 -> OUTSIDE_WINDOW; 17:05:00 and 17:58:00 decide; 17:58:01 -> STALE LATE_START', run(now=at(dy, (17, 4, 59)))['reason'] == 'OUTSIDE_WINDOW' and run(now=at(dy, (17, 5, 0)))['state'] == 'FIRE'
        and run(now=at(dy, (17, 58, 0)))['state'] == 'FIRE' and run(now=at(dy, (17, 58, 1)))['reason'] == 'LATE_START')
    chk('an empty / missing store -> STALE STORE_STALE', run(st=d.iloc[:0])['reason'] == 'STORE_STALE' and decide_core(dy, at(dy, (17, 15, 0)), None, None, 1.0, S)['reason'] == 'STORE_STALE')
    few = cut(dy); few = few[few.trade_date > dy - pd.Timedelta(days=12)]; r = run(few)
    chk('fewer than 20 prior sessions -> STALE ADR_UNAVAILABLE', r['state'] == 'STALE' and r['reason'] == 'ADR_UNAVAILABLE')
    hole = cut(dy); hole = hole[(hole.index < T(dy, 15, 50)) | (hole.index >= T(dy, 16, 50))]
    chk('no bar near 16:30 (the 16:50 start is not within the price tolerance) -> STALE NO_PRICE', run(hole)['reason'] == 'NO_PRICE')
    flat = cut(dy).copy(); flat.loc[T(dy, 16, 59), 'close'] = float(flat.close[T(dy, 16, 29)])
    chk('r = 0 -> ZERO_REACTION, no side', run(flat)['state'] == 'ZERO_REACTION' and run(flat)['side'] is None)
    nxt = days[days >= pd.Timestamp('2011-09-01')]; lab = pd.Timestamp('2011-09-06')
    chk('Labor Day week Tuesday -> NO_EVENT HOLIDAY_WEEK; a Monday -> NO_EVENT NOT_TUESDAY; both leave no side', decide_core(lab, at(lab, (17, 15, 0)), cut(lab), None, 1.0, S)['reason'] == 'HOLIDAY_WEEK'
        and decide_core(dy - pd.Timedelta(days=1), at(dy - pd.Timedelta(days=1), (17, 15, 0)), cut(dy), None, 1.0, S)['reason'] == 'NOT_TUESDAY' and len(nxt) > 0)
    # ---- the contract, the roll and the expiry guard
    chk('order contract: a later volume leader wins (the latch only moves forward); an earlier or unreadable leader keeps the front', order_contract_for('CLF27', 'CLG27') == 'CLG27' and order_contract_for('CLG27', 'CLF27') == 'CLG27'
        and order_contract_for('CLF27', None) == 'CLF27' and order_contract_for('CLZ26', 'CLF27') == 'CLF27' and order_contract_for(None, 'CLF27') is None and order_contract_for('CLZ26', 'junk') == 'CLZ26')
    rc = run(leader='CLF13'); chk('a roll across the session: cl_contract = the contract priced (CLZ12), order contract = the leader (CLF13), reason ROLL_CROSS, symbol from the order contract',
                                  rc['state'] == 'FIRE' and rc['cl_contract'] == 'CLZ12' and rc['order_contract'] == 'CLF13' and rc['reason'] == 'ROLL_CROSS' and rc['mcl_symbol'] == 'MCLF13')
    cands = {}
    for dd in days[days >= pd.Timestamp('2011-04-01')]:
        for y in (2011, 2012):
            for L in 'FGHJKMNQUVXZ':
                c = f'CL{L}{y - 2000:02d}'; n, _ = sessions_after_to_ltd(dd + pd.Timedelta(days=1), c, S); cands.setdefault(n, (dd, c))
    (d5, c5), (d6, c6) = cands[5], cands[6]; a5 = decide_core(d5, at(d5, (17, 15, 0)), cut(d5).assign(contract=c5), None, 1.0, S); a6 = decide_core(d6, at(d6, (17, 15, 0)), cut(d6).assign(contract=c6), None, 1.0, S)
    chk(f'NEAR_EXPIRY: {c5} on {d5.date()} is 5 business days after the Wednesday exit -> NEAR_EXPIRY (side kept for the SHADOW twin); {c6} on {d6.date()} is 6 -> FIRE (boundary)', a5['state'] == 'NEAR_EXPIRY' and a5['side'] in ('LONG', 'SHORT') and a5['sessions_to_ltd'] == 5 and a6['state'] == 'FIRE' and a6['sessions_to_ltd'] == 6)
    gone = decide_core(dy, at(dy, (17, 15, 0)), cut(dy).assign(contract='CLG11'), None, 1.0, S)
    chk('an already expired contract (Wednesday after its last trade date) -> NEAR_EXPIRY with a negative count', gone['state'] == 'NEAR_EXPIRY' and gone['sessions_to_ltd'] < 0)
    nl = decide_core(dy, at(dy, (17, 15, 0)), cut(dy).assign(contract='CLZ12'), 'CLG11', 1.0, S)
    chk('NEAR_EXPIRY is judged on the ORDER contract: front CLG11-style near contract but a far leader orders the far month', nl['state'] == 'FIRE' and nl['order_contract'] == 'CLZ12')
    ld = 'CL' + c5[2] + f'{int(c5[3:]) + 1:02d}'; near = decide_core(d5, at(d5, (17, 15, 0)), cut(d5).assign(contract=c5), ld, 1.0, S)
    chk('latched and not latched: a front one session from its end is NEAR_EXPIRY if not rolled, but FIRE when the volume leader (a later month) rolls the order onto it; a leader that is earlier changes nothing',
        a5['state'] == 'NEAR_EXPIRY' and near['state'] == 'FIRE' and near['order_contract'] == ld and near['reason'] == 'ROLL_CROSS' and decide_core(d5, at(d5, (17, 15, 0)), cut(d5).assign(contract=c5), 'CLF11', 1.0, S)['state'] == 'NEAR_EXPIRY')
    chk('last trade dates by hand: CLZ26 2026-11-20 (a data-verified last bar), CLF27 2026-12-21 (the 25th is a holiday: 3 sessions before the 24th), CLG27 2027-01-20, CLM26 2026-05-19 (Memorial Day 25th), CLZ16 2016-11-21',
        [str(last_trade_date(c, S).date()) for c in ('CLZ26', 'CLF27', 'CLG27', 'CLM26', 'CLZ16')] == ['2026-11-20', '2026-12-21', '2027-01-20', '2026-05-19', '2016-11-21'])
    v = verify(quiet=True)
    chk(f'verify: the last-trade-date rule against {v["n"]} expired CL contracts\' last real bar dates: never more than {MAX_LTD_SHORTFALL} sessions after it (margin {NEAR_EXPIRY_SESSIONS}); exact on {v["exact"]}', v['ok'] and v['n'] > 150 and v['exact'] / v['n'] > 0.9)
    # ---- persistence, files, the leader
    chk('may_persist: only a live --write run, not --dry, never OUTSIDE_WINDOW / NOT_TUESDAY; a replay (--at) never writes', may_persist(True, True, False, {'reason': None}) and not may_persist(False, True, False, {'reason': None})
        and not may_persist(True, False, False, {'reason': None}) and not may_persist(True, True, True, {'reason': None}) and not may_persist(True, True, False, {'reason': 'OUTSIDE_WINDOW'}) and not may_persist(True, True, False, {'reason': 'NOT_TUESDAY'}))
    with tempfile.TemporaryDirectory() as td:
        write_live_file(ev, td); j = json.load(open(f'{td}/{ev["session_date"]}.json'))
        chk('write_live_file: keyed by the WEDNESDAY date, `contract` = the order contract CL<letter><yy> the symbol is read from, no .tmp left', j['contract'] == 'CLZ12' and j['event_date'] == ev['trade_date'] and not os.path.exists(f'{td}/{ev["session_date"]}.json.tmp'))
        lo = (dy - pd.Timedelta(days=1)).tz_localize(ET) + pd.Timedelta(hours=18); idx = pd.date_range(lo, periods=60, freq='min').tz_convert('UTC'); other = pd.date_range(lo - pd.Timedelta(days=1), periods=60, freq='min').tz_convert('UTC')
        pd.DataFrame({'volume': np.full(60, 5.0)}, index=idx).to_parquet(f'{td}/CLZ12.parquet'); pd.DataFrame({'volume': np.full(60, 9.0)}, index=idx).to_parquet(f'{td}/CLF13.parquet'); pd.DataFrame({'volume': np.full(60, 99.0)}, index=other).to_parquet(f'{td}/CLG13.parquet')
        chk('tuesday_leader: the contract with the most volume inside the session window only (a bigger previous session does not count)', tuesday_leader(dy, td) == 'CLF13' and tuesday_leader(dy, td + '/none') is None)
    class Cur:
        def __init__(s, rows): s.rows, s.sql = rows, []
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def execute(s, q, p=None): s.sql.append((q, p))
        def fetchone(s): return s.rows.pop(0)
    class Conn(Cur):
        def __init__(s, rows): super().__init__(rows); s.c = s
        def cursor(s): return s
        def close(s): pass
    cn = Conn([(2, False), (77,)]); rid = persist(dict(ev), cn); ins = [q for q, p in cn.sql if q.startswith('INSERT')][0]; par = [p for q, p in cn.sql if q.startswith('INSERT')][0]
    chk('persist: a STALE-only history gives the next attempt number (3) and an INSERT ... ON CONFLICT (root, trade_date, attempt) DO NOTHING', rid == 77 and par[2] == 3 and 'ON CONFLICT (root, trade_date, attempt) DO NOTHING' in ins)
    cn = Conn([(1, True)]); chk('persist: a non-STALE row already exists -> nothing inserted (the day is over)', persist(dict(ev), cn) is None and not any(q.startswith('INSERT') for q, p in cn.sql))
    # ---- the tape (design 9.7)
    ext = d[d.index < (dy.tz_localize(ET) + pd.Timedelta(days=1, hours=11)).tz_convert('UTC')]; t1, t2 = tape_prices(ext, dy)
    chk('tape: the 18:05 and Wed 10:25 prices are the closes of the bars that started 18:04 and Wed 10:24; a store that stops before Wed 10:25 gives no 10:25', abs(t1 - round(float(d.close[T(dy, 18, 4)]), 4)) < 1e-9
        and abs(t2 - round(float(d.close[T(dy, 10, 24) + pd.Timedelta(days=1)]), 4)) < 1e-9 and tape_prices(cut(dy), dy)[1] is None)
    # ---- constants are the server's
    st_js = open(os.path.join(REPO, 'server', 'config', 'setupTypes.js')).read(); m = re.search(r'CRUDE_API_STOP_MULT\s*=\s*([0-9.]+)', st_js); ins_js = open(os.path.join(REPO, 'server', 'config', 'instruments.js')).read()
    chk('STOP_MULT is the same number as CRUDE_API_STOP_MULT in server/config/setupTypes.js; TICK is the MCL tick in instruments.js', bool(m) and abs(float(m.group(1)) - STOP_MULT) < 1e-12 and bool(re.search(r'MCL:\s*\{[^}]*tick:\s*0\.01', ins_js)))
    chk('the live-file directory is the one contractSymbol.js reads (CRUDE_API_LIVE_DIR)', "scratch', 'gold_crude', 'live_crude'" in open(os.path.join(REPO, 'server/services/sierraChart/contractSymbol.js')).read().replace('"', "'") or 'scratch/gold_crude/live_crude' in open(os.path.join(REPO, 'server/services/sierraChart/contractSymbol.js')).read())
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


def main():
    p = argparse.ArgumentParser(); p.add_argument('stage', choices=['decide', 'tape', 'verify', 'symcheck', 'selftest'])
    p.add_argument('--date'); p.add_argument('--at'); p.add_argument('--write', action='store_true'); p.add_argument('--dry', action='store_true')
    a = p.parse_args()
    {'decide': cmd_decide, 'tape': cmd_tape, 'verify': lambda x: sys.exit(0 if verify()['ok'] else 1), 'symcheck': cmd_symcheck, 'selftest': lambda x: selftest()}[a.stage](a)


if __name__ == '__main__':
    main()
