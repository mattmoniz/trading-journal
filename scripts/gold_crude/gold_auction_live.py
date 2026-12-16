#!/usr/bin/env python3
"""LIVE READER for the gold auction Sim1 seat (registers rows 514 / 536; docs/GOLD_AUCTION_SIM1_DESIGN_20261214.md): SHORT 1 MGC at 10:25:00 London, flat by 10:29:55 London, hard stop
STOP_MULT x ADR20 from the fill, every gold session, no price condition. The rule is row 514's frozen one and is NOT re-implemented here (hr-022): ADR20 is gold_clock_times.adr20 (row 497's
own function) on the forward gold bar store (gold_month_forward builds it; the nightly gold logs refresh it); the store is only READ here (no build, no lock, hr-028).
Every clock is Europe/London through zoneinfo (the rule is the LONDON clock; 10:25 London is 05:25 ET for most of the year but 06:25 ET in the weeks the US and UK change clocks on different
dates). fired_at / expires_at are written as naive ET timestamps (the DB convention) of 10:25:00 / 10:29:55 London on the trade date.

Stages:
  prep   [--date YYYY-MM-DD]                      ADR20, stop points and the order contract for the session; writes scratch/gold_crude/live_auction/<date>.json (the MGC order symbol is read from it).
  fire   [--write] [--at 'YYYY-MM-DD HH:MM:SS'] [--dry]   ONE event (printed as one JSON line). Live (no --at): must start inside 10:24:40-10:24:58 London, waits for 10:24:50, reads the GC price,
                                                  and with --write appends ONE gold_auction_events row (never rewrites one). --at is a replay instant (London wall time) and never writes; --dry never writes.
  selftest                                        synthetic only (no real bars, no files, no DB).
Event states: FIRE / STALE / NO_SESSION / NO_FIRE (LONDON_HOLIDAY) / ERROR (OUTSIDE_WINDOW is printed, never stored: a stray manual run must not use up the day's row).
Fail closed: any doubt is a non-FIRE row, never a trade. STALE reasons: STORE_STALE (the store's last complete session is not the previous gold session), ADR_UNAVAILABLE, NO_PRICE, PRICE_STALE
(the last GC tick is not 0-20 s old), LATE_START. NO_SESSION: a weekend or a CME gold closure (1 Jan, Good Friday, 25 Dec); any other closure shows as a stale price.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_auction_live.py <stage> ..."""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'edge_plan'))
import gold_clock_times as G  # noqa: E402   row 497's functions, unchanged (adr20)
import gold_month_forward as GMF  # noqa: E402   the forward bar store paths, the pit end, snap
import gold_month_live as GM  # noqa: E402   ref(): the latest GC price and its age (the same check the month seat uses)
import stage_ab  # noqa: E402
from stage_d import round_tick  # noqa: E402

LONDON, ET = ZoneInfo('Europe/London'), ZoneInfo('America/New_York')
ROOT = 'GC'
STORE = f'{GMF.FWD}/stitched_1m_GC.parquet'
ROLL = f'{GMF.FWD}/roll_GC.parquet'
LIVE_AUCTION = f'{REPO}/scratch/gold_crude/live_auction'   # NEVER the month seat's scratch/gold_crude/live (its maybePrep() reads an existing <date>.json as "prep done")
STOP_MULT = 0.10                  # design section 5; the SAME value as GOLD_AUCTION_STOP_MULT in server/config/setupTypes.js (selftest compares the two files)
TICK = 0.1                        # MGC / GC tick (server/config/instruments.js)
FIRE_T, EXIT_T = (10, 25, 0), (10, 29, 55)   # London wall clock: the entry and the flatten (five seconds before the auction minute)
WIN_START, DECIDE, WIN_END = (10, 24, 40), (10, 24, 50), (10, 24, 58)   # London wall clock: earliest start, the decision instant, the last second a decision may be taken
MAX_PRICE_AGE_SEC = 20            # fail closed: the last GC tick must be this fresh at the decision instant (design section 1)
DELAYED_FEED_FILE = f'{LIVE_AUCTION}/DELAYED_FEED_OK.json'   # TEMPORARY override (user 2026-12-14: 'Can you still fire it in Sim as if it were real? Temporarily'): the Sierra GC feed is ~10 min delayed
DELAYED_FEED_CEIL_SEC = 900       # hard ceiling whatever the file says; fires accepted under it carry reason DELAYED_FEED (queryable, never mixed with real-time fires)
STORE_LOOKBACK_DAYS = 60          # rows read from the store: ADR20 needs 20 sessions, the rest is margin
MIN_SESSIONS = 21                 # ADR20 of today needs 20 complete prior sessions (+1: the dummy row's own); fewer = STALE ADR_UNAVAILABLE
CONTRACT_RE = re.compile(r'^GC[FGJMQVZ]\d{2}$')
EVENT_COLS = ['root', 'trade_date', 'contract', 'state', 'side', 'reason', 'live_price', 'price_age_s', 'adr20', 'stop_mult', 'stop_points', 'store_through', 'fired_at', 'expires_at', 'why', 'rule_sha']


def rule_sha():
    h = hashlib.sha256()
    for p in ('scripts/gold_crude/gold_auction_live.py', 'scripts/gold_crude/gold_clock_times.py', 'scripts/gold_crude/stage_ab.py'): h.update(open(os.path.join(REPO, p), 'rb').read())
    return h.hexdigest()[:12]


def _f(x, nd=4):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


# ------------------------------------------------------------------ London clock and the CME gold calendar (pure)
def london_dt(d, hms):
    """tz-aware London datetime of a wall-clock time on calendar day d (zoneinfo handles the DST changes)."""
    return datetime.datetime(d.year, d.month, d.day, hms[0], hms[1], hms[2], tzinfo=LONDON)


def et_naive(d, hms):
    """The naive ET timestamp string (the DB convention) of a London wall-clock time on day d: 05:25:00 in most weeks, 06:25:00 when the US is on summer time and the UK is not."""
    return london_dt(d, hms).astimezone(ET).replace(tzinfo=None).strftime('%Y-%m-%d %H:%M:%S')


def sec_of(dt):
    return dt.hour * 3600 + dt.minute * 60 + dt.second


def hms_sec(hms):
    return hms[0] * 3600 + hms[1] * 60 + hms[2]


def easter(y):
    """Western Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = y % 19, y // 100, y % 100; d_, e = b // 4, b % 4; f = (b + 8) // 25; g = (b - f + 1) // 3; h = (19 * a + b - d_ - g + 15) % 30; i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7; m = (a + 11 * h + 22 * l) // 451; mo = (h + l - 7 * m + 114) // 31; da = (h + l - 7 * m + 114) % 31 + 1
    return datetime.date(y, mo, da)


def no_session(d):
    """None, or the reason there is no gold session with trade date d: a weekend, or a full CME closure (1 Jan, Good Friday, 25 Dec). Short holiday sessions are sessions (they trade at 10:25 London)."""
    if d.weekday() >= 5: return 'WEEKEND'
    if (d.month, d.day) in ((1, 1), (12, 25)): return 'CME_CLOSED'
    if d == easter(d.year) - datetime.timedelta(days=2): return 'CME_CLOSED'
    return None


def london_closed(d):
    """None when d is an XLON session; 'LONDON_HOLIDAY' when not (no LBMA auction: the lead's check on 2011-25 weekdays with London closed, step +0.0008 ADR20 t 0.2 n 79 vs +0.0046 t 8.4 on open days);
    'LONDON_CALENDAR_MISSING' when exchange_calendars cannot be used (fail closed, never a trade)."""
    try:
        import exchange_calendars as xc
        return None if xc.get_calendar('XLON').is_session(pd.Timestamp(d)) else 'LONDON_HOLIDAY'
    except Exception:
        return 'LONDON_CALENDAR_MISSING'


def prev_gold_session(d):
    x = d - datetime.timedelta(days=1)
    while no_session(x): x -= datetime.timedelta(days=1)
    return x


def nyse_short(d):
    """True when d is an NYSE holiday or early-close day (gold then trades a shortened session that the store may leave out as incomplete). False when the library is missing (fail closed)."""
    try:
        import pandas_market_calendars as pmc
        sch = pmc.get_calendar('NYSE').schedule(start_date=d, end_date=d)
        if not len(sch): return True
        c = sch.iloc[0]['market_close'].tz_convert(ET); return c.hour * 60 + c.minute < 960
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ the store (read only)
def load_store(d, path=STORE):
    """Store rows of the sessions before d (never d's own partial session), only the last STORE_LOOKBACK_DAYS."""
    a = pd.Timestamp(d) - pd.Timedelta(days=STORE_LOOKBACK_DAYS)
    f = pd.read_parquet(path, columns=['high', 'low', 'close', 'trade_date', 'contract'], filters=[('trade_date', '>=', a), ('trade_date', '<', pd.Timestamp(d))])
    return f


def complete_sessions(f):
    """Trade dates whose bars reach the end of pit hours (a bar at or after 13:30 ET): gold_month_forward.last_complete_session's own test, on this frame."""
    _, of = stage_ab.clock(f.index); mx = pd.Series(of, index=f.trade_date.to_numpy()).groupby(level=0).max()
    return [pd.Timestamp(x).date() for x in mx[mx >= GMF.pit()[1]].index]


def order_contract(d, roll=ROLL, last_store_contract=None):
    """The GC contract the order month derives from: the roll latch of d when the store already has d's row, else the last session's. None when unknown."""
    try:
        r = pd.read_parquet(roll, columns=['trade_date', 'contract']).set_index('trade_date')['contract']
        return str(r[pd.Timestamp(d)]) if pd.Timestamp(d) in r.index else (str(r.iloc[-1]) if len(r) else last_store_contract)
    except Exception:  # noqa: BLE001
        return last_store_contract


def adr20_for(f, d):
    """ADR20 for session d: row 497's gold_clock_times.adr20 (rolling 20-session mean of (high max - low min), shifted by one) evaluated at a placeholder row for d, so it is the mean of the
    20 complete sessions before d and nothing of d itself. NaN when fewer than 20 sessions exist."""
    row = f.iloc[[-1]].copy(); row['trade_date'] = pd.Timestamp(d)
    A = G.adr20(pd.concat([f, row])); v = A.get(pd.Timestamp(d)); return float('nan') if v is None else float(v)


# ------------------------------------------------------------------ the decision (pure: no files, no clock)
def base_event(d, contract=None):
    return dict(root=ROOT, trade_date=str(d), contract=contract, state='ERROR', side=None, reason=None, live_price=None, price_age_s=None, adr20=None, stop_mult=STOP_MULT, stop_points=None,
                store_through=None, fired_at=et_naive(d, FIRE_T), expires_at=et_naive(d, EXIT_T), why='', rule_sha=None)


def prepare(d, f, contract, nyse_short_fn=nyse_short, london_closed_fn=london_closed):
    """Everything that needs no price: (event base, None) on success with adr20 / stop_points / store_through filled, or (event, 'STOP') carrying the failure state. f = the store frame of sessions < d."""
    ev = base_event(d, contract)
    def out(state, reason, why): ev.update(state=state, reason=reason, why=why); return ev, 'STOP'
    ns = no_session(d)
    if ns: return out('NO_SESSION', ns, f'{d} is not a gold session ({ns})')
    lc = london_closed_fn(d)
    if lc == 'LONDON_HOLIDAY': return out('NO_FIRE', lc, f'{d} is not an XLON session: no LBMA auction')
    if lc: return out('STALE', lc, 'exchange_calendars XLON could not be used: failing closed')
    if contract is None or not CONTRACT_RE.match(str(contract)): return out('ERROR', 'BAD_CONTRACT', f'the order contract {contract!r} is not GC<month letter><2-digit year>')
    if f is None or not len(f): return out('STALE', 'STORE_STALE', 'the forward gold bar store has no session before the trade date')
    done = complete_sessions(f)
    if not done: return out('STALE', 'STORE_STALE', 'no complete session in the forward gold bar store')
    d1 = max(done); p = prev_gold_session(d); ev['store_through'] = str(d1)
    ok = d1 == p
    if not ok and d1 == prev_gold_session(p) and nyse_short_fn(p): ok = True   # the previous session was a shortened holiday session that the store leaves out as incomplete
    if not ok: return out('STALE', 'STORE_STALE', f'the store\'s last complete session is {d1}, the previous gold session is {p}')
    g = f[f.trade_date <= pd.Timestamp(d1)]
    if g.trade_date.nunique() < MIN_SESSIONS: return out('STALE', 'ADR_UNAVAILABLE', f'only {g.trade_date.nunique()} sessions in the store (ADR20 needs 20 before the trade date)')
    adr = adr20_for(g, d)
    if not (np.isfinite(adr) and adr > 0): return out('STALE', 'ADR_UNAVAILABLE', 'ADR20 is not computable from the store')
    stop = float(round_tick(STOP_MULT * adr, TICK))
    if not stop > 0: return out('STALE', 'ADR_UNAVAILABLE', f'the stop distance rounds to {stop}')
    ev.update(state='OK', adr20=_f(adr, 4), stop_points=stop, rule_sha=rule_sha())   # OK = prepared (a price-free outcome); decide_core overwrites it
    return ev, None


def delayed_feed_limit(d, path=None):
    """The temporary price-age allowance: min(file max_age_s, DELAYED_FEED_CEIL_SEC) while the override file exists and d <= its 'until' date; None otherwise (any doubt = no override)."""
    path = path or DELAYED_FEED_FILE
    try:
        j = json.load(open(path)); until = datetime.date.fromisoformat(str(j['until'])); lim = float(j['max_age_s'])
    except Exception:  # noqa: BLE001
        return None
    return min(lim, DELAYED_FEED_CEIL_SEC) if (d <= until and lim > MAX_PRICE_AGE_SEC) else None


def decide_core(d, now, f, contract, ref_fn, nyse_short_fn=nyse_short, london_closed_fn=london_closed, delayed_fn=delayed_feed_limit):
    """The event dict for session d decided at `now` (tz-aware). ref_fn() -> {'close', 'age_sec'} or None (called only after every price-free check passed)."""
    ev, stop = prepare(d, f, contract, nyse_short_fn, london_closed_fn)
    def out(state, reason, why): ev.update(state=state, reason=reason, why=why); return ev
    if stop: return ev
    t = sec_of(now.astimezone(LONDON))
    if now.astimezone(LONDON).date() != d or t < hms_sec(WIN_START): return out('STALE', 'OUTSIDE_WINDOW', f'{now.astimezone(LONDON):%Y-%m-%d %H:%M:%S} London is before the decision window')
    if t > hms_sec(WIN_END): return out('STALE', 'LATE_START', f'the decision was reached at {now.astimezone(LONDON):%H:%M:%S} London, after {WIN_END[0]:02d}:{WIN_END[1]:02d}:{WIN_END[2]:02d}')
    px = None
    try: px = ref_fn()
    except Exception as e:  # noqa: BLE001
        return out('STALE', 'NO_PRICE', f'the GC price could not be read: {type(e).__name__}: {str(e)[:120]}')
    if not px or px.get('close') is None or not np.isfinite(float(px['close'])) or not float(px['close']) > 0 or px.get('age_sec') is None: return out('STALE', 'NO_PRICE', 'no GC price (no tick file or no tick)')
    age = float(px['age_sec']); ev.update(live_price=_f(float(px['close']), 2), price_age_s=_f(age, 1))
    delayed = None
    if not (0 <= age <= MAX_PRICE_AGE_SEC):
        lim = delayed_fn(d)
        if lim is None or not (0 <= age <= lim): return out('STALE', 'PRICE_STALE', f'the last GC tick is {age:.0f} s old at the decision (limit {MAX_PRICE_AGE_SEC} s{"" if lim is None else f", delayed-feed allowance {lim:.0f} s"})')
        delayed = lim
    return out('FIRE', 'DELAYED_FEED' if delayed else None, f'SHORT 1 at {FIRE_T[0]:02d}:{FIRE_T[1]:02d}:{FIRE_T[2]:02d} London ({ev["fired_at"][11:]} ET), out {EXIT_T[0]:02d}:{EXIT_T[1]:02d}:{EXIT_T[2]:02d} London; ADR20 {ev["adr20"]:.2f}, stop {ev["stop_points"]:.1f} pts ({STOP_MULT} x ADR20) from the fill; GC {ev["live_price"]:.1f}, tick {age:.0f} s old')


def side_of(ev):
    ev['side'] = 'SHORT' if ev['state'] == 'FIRE' else None; return ev


# ------------------------------------------------------------------ files and the DB
def write_live_file(d, ev, path_dir=LIVE_AUCTION):
    """The order symbol's source (contractSymbol.js reads `contract`). Atomic; only for a FIRE / prepared session."""
    os.makedirs(path_dir, exist_ok=True); tmp = f'{path_dir}/{d}.json.tmp'
    json.dump(dict(date=str(d), contract=ev['contract'], adr20=ev['adr20'], stop_pts=ev['stop_points'], through=ev['store_through'], rule_sha=ev['rule_sha'],
                   prepared_at=datetime.datetime.now(LONDON).isoformat(timespec='seconds')), open(tmp, 'w'), indent=1)
    os.replace(tmp, f'{path_dir}/{d}.json')


def persist(ev):
    """ONE row per (root, trade_date); never overwrites (hr-068). Returns the id or None."""
    sys.path.insert(0, os.path.join(REPO, 'scripts', 'edge_plan')); import oob_orb_live as OL
    conn = OL.db_connect()
    try:
        with conn, conn.cursor() as cur:
            cols = EVENT_COLS
            cur.execute(f"INSERT INTO gold_auction_events ({', '.join(cols)}, detected_at) VALUES ({', '.join(['%s'] * len(cols))}, NOW()::timestamp) ON CONFLICT (root, trade_date) DO NOTHING RETURNING id",
                        [ev[c] if c != 'why' else str(ev['why'])[:400] for c in cols])
            r = cur.fetchone(); return r[0] if r else None
    finally:
        conn.close()


def may_persist(live, write, dry, ev):
    """Pure: write only a live (no --at) --write run that is not --dry, and never the OUTSIDE_WINDOW notice."""
    return bool(live and write and not dry and ev.get('reason') != 'OUTSIDE_WINDOW')


def ref_for(d, con):
    def go():
        r = GM.ref(str(d), datetime.datetime.now(ET), contract=con)
        return r if r and r.get('ok') else None
    return go


def parse_at(s):
    return datetime.datetime.fromisoformat(s).replace(tzinfo=LONDON)   # a replay instant is London wall time


def session_frame_and_contract(d):
    f = load_store(d); last = str(f.contract.iloc[-1]) if len(f) else None
    return f, order_contract(d, last_store_contract=last)


def cmd_prep(a):
    now = datetime.datetime.now(LONDON); d = datetime.date.fromisoformat(a.date) if a.date else now.date()
    f, con = session_frame_and_contract(d); ev, stop = prepare(d, f, con)
    if not stop and not a.dry: write_live_file(d, ev)
    print(json.dumps(dict(ev, wrote=bool(not stop and not a.dry)), default=str)); sys.exit(0 if not stop else 2)


def cmd_fire(a):
    live = not a.at
    now = parse_at(a.at) if a.at else datetime.datetime.now(LONDON); d = now.date()
    t0 = sec_of(now)
    if live and not (hms_sec(WIN_START) <= t0 <= hms_sec(WIN_END)):   # never wait for, or decide in, another window
        ev = base_event(d); ev.update(state='STALE', reason='OUTSIDE_WINDOW', why=f'started at {now:%H:%M:%S} London, outside {WIN_START[0]:02d}:{WIN_START[1]:02d}:{WIN_START[2]:02d}-{WIN_END[0]:02d}:{WIN_END[1]:02d}:{WIN_END[2]:02d}')
        print(json.dumps(dict(side_of(ev), id=None), default=str)); return
    try:
        f, con = session_frame_and_contract(d)
        if live:                                                       # everything heavy is done: wait for the decision instant, then read the price
            wait = hms_sec(DECIDE) - sec_of(datetime.datetime.now(LONDON))
            if 0 < wait <= 30: time.sleep(wait)
            now = datetime.datetime.now(LONDON)
        ev = decide_core(d, now, f, con, ref_for(d, con) if live else (lambda: None))   # a replay instant reads no price (the GC file's last tick is not that instant's): it can show every price-free outcome, never a FIRE
    except Exception as e:  # noqa: BLE001   any failure must land as an ERROR event row, never silently nothing
        ev = base_event(d); ev.update(state='ERROR', reason='READER_ERROR', why=f'{type(e).__name__}: {str(e)[:200]}')
    side_of(ev); ev['id'] = None
    if may_persist(live, a.write, a.dry, ev):
        if ev['state'] == 'FIRE': write_live_file(d, ev)               # the order symbol file goes BEFORE the event row: a row with no file would fail the order closed
        ev['id'] = persist(ev)
    print(json.dumps(ev, default=str))


# ------------------------------------------------------------------ selftest (synthetic only)
def synth(n=40, seed=3, start='2026-10-05', cut_last_to=None):
    """A store-shaped frame (UTC ms index, 1,380 one-minute bars per session from 18:00 ET the evening before, contract GCG27); cut_last_to = keep only that many bars of the LAST session."""
    rng = np.random.default_rng(seed); rows = []; px = 3700.0
    days = list(pd.bdate_range(start, periods=n))
    for k, dy in enumerate(days):
        idx = pd.date_range(dy.tz_localize('America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC'); c = px + np.cumsum(rng.normal(0, 0.3, 1380)); px = c[-1]
        r = pd.DataFrame({'high': c + 0.2, 'low': c - 0.2, 'close': c, 'trade_date': dy.tz_localize(None), 'contract': 'GCG27'}, index=idx)
        rows.append(r.iloc[:cut_last_to] if (cut_last_to and k == len(days) - 1) else r)
    f = pd.concat(rows); f.index = f.index.as_unit('ms'); f.index.name = 'ts_utc'; f['trade_date'] = f.trade_date.astype('datetime64[us]'); return f


def selftest():
    import tempfile
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    f = synth(40); last = pd.Timestamp(f.trade_date.max()).date(); d = (pd.Timestamp(last) + pd.offsets.BDay(1)).date()
    wnd = lambda hms, dd=None: datetime.datetime.combine(dd or d, datetime.time(*hms), tzinfo=LONDON)
    fresh = lambda: {'close': 3721.37, 'age_sec': 5.0}
    no_hol = lambda x: False
    run = lambda ff=f, now=None, ref=fresh, con='GCG27', dd=None, nh=no_hol: side_of(decide_core(dd or d, now or wnd(DECIDE, dd), ff, con, ref, nh, delayed_fn=lambda x: None))   # never the real override file
    ev = run()
    g = f.groupby('trade_date'); rng_ = (g.high.max() - g.low.min()); hand = float(rng_.iloc[-20:].mean())
    chk('ADR20 = the mean (high max - low min) of the 20 complete sessions before the trade date, by hand; row 497 function', ev['state'] == 'FIRE' and abs(ev['adr20'] - round(hand, 4)) < 1e-3)
    chk('stop points = round_tick(STOP_MULT x ADR20, 0.1) and a multiple of the tick', abs(ev['stop_points'] - round(round(STOP_MULT * hand / TICK) * TICK, 1)) < 1e-9 and abs(ev['stop_points'] * 10 - round(ev['stop_points'] * 10)) < 1e-6)
    chk('FIRE: side SHORT, live price kept, ONE-line event with every column and no outcome field', ev['side'] == 'SHORT' and ev['live_price'] == 3721.37 and set(EVENT_COLS) <= set(ev) and not any(k in ev for k in ('pnl', 'pts', 'profit', 'exit_price')))
    with tempfile.TemporaryDirectory() as td:
        fp = os.path.join(td, 's.parquet'); today_rows = synth(41).iloc[-1380:]; pd.concat([f, today_rows]).to_parquet(fp)
        lf = load_store(d, fp)
        chk('load_store: a partial session of the trade date itself (and later) is never read', len(lf) and pd.Timestamp(lf.trade_date.max()).date() == last and (lf.trade_date < pd.Timestamp(d)).all())
        write_live_file(d, ev, td); j = json.load(open(f'{td}/{d}.json'))
        chk('write_live_file: <date>.json carries the contract the MGC symbol is read from; no .tmp left behind', j['contract'] == 'GCG27' and not os.path.exists(f'{td}/{d}.json.tmp') and j['stop_pts'] == ev['stop_points'])
    chk('the live-file directory is NOT the month seat\'s (its maybePrep treats an existing <date>.json as prep done)', LIVE_AUCTION.endswith('live_auction') and LIVE_AUCTION != GM.LIVE)
    # ---- the store must be current
    old = f[f.trade_date <= pd.Timestamp(last) - pd.Timedelta(days=4)]
    r = run(old); chk('store ends before the previous session -> STALE STORE_STALE', r['state'] == 'STALE' and r['reason'] == 'STORE_STALE' and r['side'] is None)
    cut = synth(40, cut_last_to=600); r = run(cut); chk('the previous session is incomplete in the store (ends before 13:30 ET) -> STORE_STALE (fail closed)', r['reason'] == 'STORE_STALE')
    r = run(cut, nh=lambda x: x == last); chk('...unless that session was an NYSE holiday / early close (a shortened session) and the one before it is complete -> FIRE on ADR20 through the session before', r['state'] == 'FIRE')
    r = run(f.iloc[:-1380 * 25]); chk('fewer than 20 sessions of history -> STALE ADR_UNAVAILABLE', r['state'] == 'STALE' and r['reason'] in ('ADR_UNAVAILABLE', 'STORE_STALE'))
    r = run(f.iloc[:0]); chk('an empty store -> STALE STORE_STALE', r['reason'] == 'STORE_STALE')
    # ---- sessions
    sat = datetime.date(2026, 12, 12); chk('Saturday and Sunday -> NO_SESSION', run(dd=sat)['state'] == 'NO_SESSION' and run(dd=datetime.date(2026, 12, 13))['reason'] == 'WEEKEND')
    chk('1 Jan, 25 Dec and Good Friday (2026-04-03, 2027-03-26) -> NO_SESSION; Easter Monday and Thanksgiving are sessions', all(no_session(x) for x in (datetime.date(2027, 1, 1), datetime.date(2026, 12, 25), datetime.date(2026, 4, 3), datetime.date(2027, 3, 26))) and not no_session(datetime.date(2026, 4, 6)) and not no_session(datetime.date(2026, 11, 26)))
    chk('previous gold session: Monday -> Friday; the day after Good Friday + weekend -> Thursday; the day after 1 Jan -> 31 Dec', prev_gold_session(datetime.date(2026, 12, 14)) == datetime.date(2026, 12, 11) and prev_gold_session(datetime.date(2026, 4, 6)) == datetime.date(2026, 4, 2) and prev_gold_session(datetime.date(2027, 1, 4)) == datetime.date(2026, 12, 31))
    chk('easter(): 2026-04-05, 2027-03-28, 2024-03-31', easter(2026) == datetime.date(2026, 4, 5) and easter(2027) == datetime.date(2027, 3, 28) and easter(2024) == datetime.date(2024, 3, 31))
    # ---- London calendar (XLON)
    import exchange_calendars as xc
    chk('XLON calendar covers 2027', xc.get_calendar('XLON').last_session >= pd.Timestamp('2027-12-01'))
    chk('2025-08-25 (Summer bank holiday) and 2025-12-26 -> NO_FIRE LONDON_HOLIDAY; 2025-08-26 open', london_closed(datetime.date(2025, 8, 25)) == 'LONDON_HOLIDAY' and london_closed(datetime.date(2025, 12, 26)) == 'LONDON_HOLIDAY' and london_closed(datetime.date(2025, 8, 26)) is None)
    r = run(nh=no_hol, ref=fresh); hol = side_of(decide_core(d, wnd(DECIDE), f, 'GCG27', fresh, no_hol, lambda x: 'LONDON_HOLIDAY'))
    chk('a London holiday never fires: state NO_FIRE reason LONDON_HOLIDAY, no side', hol['state'] == 'NO_FIRE' and hol['reason'] == 'LONDON_HOLIDAY' and hol['side'] is None and r['state'] == 'FIRE')
    mis = side_of(decide_core(d, wnd(DECIDE), f, 'GCG27', fresh, no_hol, lambda x: 'LONDON_CALENDAR_MISSING'))
    chk('calendar library missing -> STALE LONDON_CALENDAR_MISSING, no side (fail closed)', mis['state'] == 'STALE' and mis['reason'] == 'LONDON_CALENDAR_MISSING' and mis['side'] is None)
    # ---- the price
    with tempfile.TemporaryDirectory() as td2:
        ovr = os.path.join(td2, 'o.json'); json.dump(dict(max_age_s=900, until=str(d)), open(ovr, 'w'))
        dl = lambda x: delayed_feed_limit(x, ovr); r6 = side_of(decide_core(d, wnd(DECIDE), f, 'GCG27', lambda: {'close': 3700.0, 'age_sec': 616}, no_hol, delayed_fn=dl))
        r7 = side_of(decide_core(d, wnd(DECIDE), f, 'GCG27', lambda: {'close': 3700.0, 'age_sec': 950}, no_hol, delayed_fn=dl))
        json.dump(dict(max_age_s=5000, until=str(d)), open(ovr, 'w')); ceil_ = delayed_feed_limit(d, ovr)
        json.dump(dict(max_age_s=900, until=str(d - datetime.timedelta(days=1))), open(ovr, 'w')); expired = delayed_feed_limit(d, ovr)
        chk('delayed-feed override: a 616 s price FIRES tagged DELAYED_FEED; 950 s is STALE; the file cannot lift the ceiling past 900 s; an expired file or no file = no override',
            r6['state'] == 'FIRE' and r6['reason'] == 'DELAYED_FEED' and r6['side'] == 'SHORT' and r7['reason'] == 'PRICE_STALE' and ceil_ == 900 and expired is None and delayed_feed_limit(d, os.path.join(td2, 'none.json')) is None)
        chk('a fresh price under the override fires with no DELAYED_FEED tag', side_of(decide_core(d, wnd(DECIDE), f, 'GCG27', fresh, no_hol, delayed_fn=dl))['reason'] is None)
    chk('price 25 s old -> STALE PRICE_STALE; exactly 20 s passes; a tick in the future (-1 s) is STALE', run(ref=lambda: {'close': 3700.0, 'age_sec': 25})['reason'] == 'PRICE_STALE' and run(ref=lambda: {'close': 3700.0, 'age_sec': 20})['state'] == 'FIRE' and run(ref=lambda: {'close': 3700.0, 'age_sec': -1})['reason'] == 'PRICE_STALE')
    chk('no price (None / no tick / zero / NaN) -> STALE NO_PRICE; a reader that raises -> STALE NO_PRICE, never a trade', all(run(ref=x)['reason'] == 'NO_PRICE' for x in (lambda: None, lambda: {'close': None, 'age_sec': 1}, lambda: {'close': 0, 'age_sec': 1}, lambda: {'close': float('nan'), 'age_sec': 1}, lambda: {'close': 3700.0, 'age_sec': None}, lambda: (_ for _ in ()).throw(OSError('no scid')))))
    chk('the contract must be GC<G J M Q V Z F><2 digits>; anything else -> ERROR BAD_CONTRACT', run(con='GCX27')['state'] == 'ERROR' and run(con=None)['reason'] == 'BAD_CONTRACT' and run(con='MGCG27')['state'] == 'ERROR' and run(con='GCG7')['state'] == 'ERROR')
    # ---- the window (London wall clock)
    chk('window: 10:24:39 -> OUTSIDE_WINDOW; 10:24:40 and 10:24:58 decide; 10:24:59 -> STALE LATE_START', run(now=wnd((10, 24, 39)))['reason'] == 'OUTSIDE_WINDOW' and run(now=wnd((10, 24, 40)))['state'] == 'FIRE' and run(now=wnd((10, 24, 58)))['state'] == 'FIRE' and run(now=wnd((10, 24, 59)))['reason'] == 'LATE_START')
    chk('OUTSIDE_WINDOW is never persisted; a replay (--at), --dry, or a run without --write never persists; a live --write run does', not may_persist(True, True, False, {'reason': 'OUTSIDE_WINDOW'}) and not may_persist(False, True, False, {'reason': None}) and not may_persist(True, True, True, {'reason': None}) and not may_persist(True, False, False, {'reason': None}) and may_persist(True, True, False, {'state': 'FIRE', 'reason': None}))
    # ---- DST: 10:25 London in naive ET (the DB convention)
    cases = {'2026-12-14': ('05:25:00', '05:29:55'), '2026-07-01': ('05:25:00', '05:29:55'), '2026-03-02': ('05:25:00', '05:29:55'), '2026-03-10': ('06:25:00', '06:29:55'), '2026-03-27': ('06:25:00', '06:29:55'),
             '2026-03-30': ('05:25:00', '05:29:55'), '2026-10-26': ('06:25:00', '06:29:55'), '2026-10-30': ('06:25:00', '06:29:55'), '2026-11-03': ('05:25:00', '05:29:55'), '2026-10-23': ('05:25:00', '05:29:55')}
    bad = [k for k, (a, b) in cases.items() if et_naive(datetime.date.fromisoformat(k), FIRE_T)[11:] != a or et_naive(datetime.date.fromisoformat(k), EXIT_T)[11:] != b]
    chk('DST: 10:25:00 / 10:29:55 London = 05:25:00 / 05:29:55 ET, but 06:25:00 / 06:29:55 ET on 2026-03-10..03-27 and 2026-10-26..10-30 (US and UK change dates differ)', not bad)
    chk('fired_at / expires_at on the event are the London times on the trade date (mismatch week 2026-03-10)', base_event(datetime.date(2026, 3, 10))['fired_at'] == '2026-03-10 06:25:00' and base_event(datetime.date(2026, 3, 10))['expires_at'] == '2026-03-10 06:29:55')
    chk('the decision window is expressed in London clock terms in both DST regimes (10:24:50 London is an instant 5 or 4 h from ET)', wnd(DECIDE, datetime.date(2026, 3, 10)).astimezone(ET).strftime('%H:%M:%S') == '06:24:50' and wnd(DECIDE, datetime.date(2026, 12, 14)).astimezone(ET).strftime('%H:%M:%S') == '05:24:50')
    # ---- the constants are the server's
    st = open(os.path.join(REPO, 'server', 'config', 'setupTypes.js')).read(); m = re.search(r'GOLD_AUCTION_STOP_MULT\s*=\s*([0-9.]+)', st)
    chk('STOP_MULT is the same number as GOLD_AUCTION_STOP_MULT in server/config/setupTypes.js', bool(m) and abs(float(m.group(1)) - STOP_MULT) < 1e-12)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


def main():
    p = argparse.ArgumentParser(); p.add_argument('stage', choices=['prep', 'fire', 'selftest'])
    p.add_argument('--date'); p.add_argument('--at'); p.add_argument('--write', action='store_true'); p.add_argument('--dry', action='store_true')
    a = p.parse_args()
    {'prep': cmd_prep, 'fire': cmd_fire, 'selftest': lambda x: selftest()}[a.stage](a)


if __name__ == '__main__':
    main()
