#!/usr/bin/env python3
"""LIVE READER for the retail-sales EVE Sim1 TRIAL seat (register row 595 cells RETAIL/ES and RETAIL/NQ DAY_BEFORE, held-back row 598 / look 1603). Built 2026-12-15 on the user's word ("Can't you just
build it all now?"; earlier the same evening "build something for everything that shows"). Copy of payrolls_am_live.py: the ticks, the ADR20 and the session plumbing are IMPORTED from it, never re-implemented (hr-022).

THE RULE (frozen, nothing tuned; the exact trade of scripts/edge_plan/release_windows.py window_values DAY_BEFORE for the RETAIL report):
  - Days: every session d whose NEXT trading session is an advance-retail-sales day (RETAIL rows of scripts/edge_plan/data/release_dates_forward.csv, release 08:30 ET). A Monday report makes the
    eve the Friday; a holiday between them is skipped (NYSE sessions via noise_band_live.Calendar, the repo's session helper). Nothing is written on any other day.
  - Side = LONG, unconditional (the study's signal is +1). Entry MARKET at 09:30:00 ET (the study's entry = the OPEN of the 09:30 bar), clock exit 15:55:00 ET (the study's price_at(15:55) = the close of the
    bar that started at 15:54).
  - The decision is taken at 09:30:00.5 ET from the 09:29 bar (bars are stamped at their START: the 09:29 bar is complete at 09:30:00, cv-118): the last real trade tick strictly before 09:30:00 is the
    reference price, the newest tick at the decision must be at most 20 s old (hr-014). A decision before 09:30:00 is STALE EARLY_DECISION, never a trade.
  - Catastrophe-guard stop 0.50 x ADR20 from the FILL (the study had NO stop). ADR20 = release_grid.adr20 (mean FULL-SESSION 18:00-17:00 ET high-low of the 20 sessions before d; the study's adr_prev),
    NOT the cash-hours one; the cash-hours ADR20 and the stat book value are printed beside it.
  - Roots: NQ -> MNQ (RETAIL_EVE_NQ_LONG), ES -> MES (RETAIL_EVE_MES_LONG). Both rows are always written on an eve day; the Node service orders ES only unless RETAIL_EVE_MNQ_ORDERS=true.
Statuses (the `side` column): LONG (the OK event) / FLAT (HALF_DAY, NOT_0830) / STALE (NO_SCID, NO_TICK, PRICE_STALE, ADR_UNAVAILABLE, LATE_START, EARLY_DECISION) / NO_SESSION / ERROR. One row per market per
eve day in retail_eve_events (UNIQUE (root, trade_date), ON CONFLICT DO NOTHING); the table is created by scripts/migrate_retail_eve_events_20261215.mjs (the owner applies it).

Stages:
  fire [--contracts NQH27,ESH27] [--at 'YYYY-MM-DD HH:MM:SS'] [--dry]   both markets (one JSON line; written unless --dry / --at). Without --at the run waits for 09:30:00.5.
  dry  [same flags]                                                      fire --dry: reads everything, writes nothing.
  selftest                                                               synthetic only (no real bars, no files in the repo, no DB).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/retail_eve_live.py fire --contracts NQH27,ESH27"""
import argparse
import csv
import datetime
import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import payrolls_am_live as PL        # noqa: E402   ticks (.scid), the ADR20 pack, hms / snap / et_at, the synthetic .scid writer and the test calendar
import noise_band_live as NL         # noqa: E402   Calendar / FakeCal (the NYSE session)
import oob_orb_live as OL            # noqa: E402   db_connect, round_tick, find_active_scid
import release_grid as RG            # noqa: E402   TOL

ET = PL.ET
DATES_CSV = os.path.join(HERE, 'data', 'release_dates_forward.csv')   # the forward release calendar (date, report, clock_et, source)
REPORT = 'RETAIL'
STOP_MULT = 0.50                      # catastrophe guard only; the unit test compares it with setupTypes.js RETAIL_EVE_STOP_MULT
ENTRY_SEC = 9 * 3600 + 30 * 60        # 09:30:00 ET: entry (the open of the 09:30 bar); the decision needs the 09:29 bar complete
EXIT_SEC = 15 * 3600 + 55 * 60        # 15:55:00 ET: the study's exit price_at(15:55)
DECIDE_AFTER_S = 0.5                  # the live run decides at 09:30:00.5
LATE_AFTER_SEC = ENTRY_SEC + 30       # a decision after 09:30:30 is STALE LATE_START (the sweep's own age cap is RETAIL_EVE_ENTRY_MAX_AGE_SEC)
MAX_PRICE_AGE_SEC = PL.MAX_PRICE_AGE_SEC   # 20 s: the newest trade tick at the decision must be this fresh (hr-014)
REF_MAX_AGE_SEC = 60                  # the 09:29 bar's last tick may be at most one bar old at 09:30:00
LOOKAHEAD_DAYS = 10                   # how far ahead of d the next-session / report search looks (a 4-day holiday weekend is the longest gap)
MARKETS = {
    'NQ': dict(micro='MNQ', stype='RETAIL_EVE_NQ',  tick=0.25),
    'ES': dict(micro='MES', stype='RETAIL_EVE_MES', tick=0.25),
}
EVENT_COLS = ['root', 'trade_date', 'report_date', 'contract', 'p_ref', 'live_price', 'price_age_s', 'adr20_full', 'adr20_cash', 'adr20_book', 'n_adr_sessions', 'adr_source',
              'side', 'reason', 'stop_points', 'fired_at', 'expires_at', 'why']


def _f(x, nd=4):
    return PL._f(x, nd)


# ------------------------------------------------------------------ the day: eve of a RETAIL report (pure: no files, no clock)
def read_report_rows(path=DATES_CSV):
    """[(date, clock_et)] for the RETAIL rows of the forward release calendar csv (date as 'YYYY-MM-DD'). A missing file is an empty list (no eve day is detectable; the service logs it)."""
    if not os.path.exists(path): return []
    with open(path, newline='') as fh:
        return [(str(r['date'])[:10], str(r.get('clock_et') or '08:30')) for r in csv.DictReader(fh) if str(r.get('report', '')).strip().upper() == REPORT]


def next_session(cal, d):
    """The first NYSE session strictly after date d (None when none within LOOKAHEAD_DAYS)."""
    s = cal.sessions(d + datetime.timedelta(days=1), d + datetime.timedelta(days=LOOKAHEAD_DAYS)); return s[0] if s else None


def eve_report(d, rows, cal):
    """(is_eve, report_date, clock) for date d. d is an eve when the next trading session after d is a RETAIL report date; d itself need not be a session (a holiday weekday before a report is reported
    as NO_SESSION by decide_core, never traded). (False, None, None) on any other day: nothing is written. A missing calendar library returns (None, None, None) = cannot tell."""
    if not cal.available(): return None, None, None
    if d.weekday() >= 5: return False, None, None   # the service never starts on a weekend; a Saturday is not an eve
    nxt = next_session(cal, d)
    if nxt is None: return False, None, None
    for ds, clk in rows:
        if ds == str(nxt): return True, nxt, clk
    return False, None, None


def maybe_eve_without_calendar(d, rows):
    """When the session library is missing: True when any report date lies in the next LOOKAHEAD_DAYS days (the day might be an eve, so an ERROR row is written, never a trade)."""
    return any(d < datetime.date.fromisoformat(ds) <= d + datetime.timedelta(days=LOOKAHEAD_DAYS) for ds, _ in rows)


def decide_core(root, d, report_date, now_et, cal, rel_time, p_ref, p_ref_age_s, live_price, live_age_s, adr, contract, adr_extra=None):
    """The event dict for one market on an eve date d. p_ref = the last trade price strictly before 09:30:00 (the 09:29 bar close) with its age in seconds at 09:30:00, live_price / live_age_s = the newest
    trade tick at the decision instant, adr = the full-session ADR20 (None when not computable). adr_extra = dict(adr20_cash, adr20_book, n_adr_sessions, adr_source)."""
    m = MARKETS[root]; tick = m['tick']; x = adr_extra or {}
    ev = dict(root=root, trade_date=str(d), report_date=str(report_date) if report_date else None, contract=contract, p_ref=PL.snap(p_ref, tick), live_price=PL.snap(live_price, tick),
              price_age_s=_f(live_age_s, 1), adr20_full=_f(adr, 2), adr20_cash=x.get('adr20_cash'), adr20_book=x.get('adr20_book'), n_adr_sessions=x.get('n_adr_sessions'), adr_source=x.get('adr_source'),
              side='ERROR', reason=None, stop_points=None, fired_at=f'{d} {PL.hms(ENTRY_SEC)}', expires_at=f'{d} {PL.hms(EXIT_SEC)}', why='')
    def out(side, reason, why): ev.update(side=side, reason=reason, why=why); return ev
    if not cal.available(): return out('ERROR', 'CALENDAR_UNAVAILABLE', 'pandas_market_calendars is not importable: the session type is unknown')
    if not cal.is_trading_day(d): return out('NO_SESSION', 'NOT_TRADING_DAY', f'{d} is not an NYSE session (the next session is the retail-sales day {report_date}): nothing to trade')
    if str(rel_time) != '08:30': return out('FLAT', 'NOT_0830', f'the calendar lists the release at {rel_time}, not 08:30: the study is the 08:30 report only')
    cl = cal.close_min(d)
    if cl != 960: return out('FLAT', 'HALF_DAY', f'{d} closes at {cl // 60:02d}:{cl % 60:02d} ET (early-close day): the 15:55 exit does not exist, no entry')
    nsec = now_et.hour * 3600 + now_et.minute * 60 + now_et.second
    if nsec < ENTRY_SEC: return out('STALE', 'EARLY_DECISION', f'the decision came at {now_et:%H:%M:%S} ET, before {PL.hms(ENTRY_SEC)}: the 09:29 bar is not complete (a timed reader never decides early)')
    if nsec > LATE_AFTER_SEC: return out('STALE', 'LATE_START', f'the decision came at {now_et:%H:%M:%S} ET, after {PL.hms(LATE_AFTER_SEC)}: the 09:30:00 entry is gone')
    if live_price is None or live_age_s is None: return out('STALE', 'NO_TICK', f'no {contract} trade tick found at or before the decision instant')
    if not (0 <= live_age_s <= MAX_PRICE_AGE_SEC): return out('STALE', 'PRICE_STALE', f'the newest {contract} tick is {live_age_s:.0f} s old at the decision (limit {MAX_PRICE_AGE_SEC} s)')
    if p_ref is None or p_ref_age_s is None or p_ref_age_s > REF_MAX_AGE_SEC or p_ref_age_s < 0:
        return out('STALE', 'NO_TICK', f'no {contract} trade tick in the 09:29 bar (reference {p_ref}, age {p_ref_age_s})')
    if not (adr is not None and np.isfinite(adr) and adr > 0): return out('STALE', 'ADR_UNAVAILABLE', f'fewer than {PL.MIN_SESS} of the prior {PL.N_SESS} sessions available for the full-session ADR20')
    stop = OL.round_tick(STOP_MULT * float(adr), tick); ev['stop_points'] = stop
    why = (f'eve of the retail-sales report {report_date}: LONG 1 {m["micro"]} at 09:30:00, reference {PL.snap(p_ref, tick):.2f} (09:29 bar), full-session ADR20 {adr:.2f} (cash-hours {x.get("adr20_cash")}, '
           f'stat book {x.get("adr20_book")}); catastrophe-guard stop {stop:.2f} pts ({STOP_MULT} x ADR20) from the fill, out {PL.hms(EXIT_SEC)}')
    return out('LONG', None, why)


# ------------------------------------------------------------------ real data plumbing (reused from payrolls_am_live: ticks, ADR20 pack, history)
def persist(ev):
    """ONE row per (root, trade_date); never overwrites (ON CONFLICT DO NOTHING). Returns the id or None."""
    conn = OL.db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(f"INSERT INTO retail_eve_events ({', '.join(EVENT_COLS)}, detected_at) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}, NOW()::timestamp) "
                        "ON CONFLICT (root, trade_date) DO NOTHING RETURNING id", [ev[c] for c in EVENT_COLS])
            r = cur.fetchone(); return r[0] if r else None
    finally:
        conn.close()


def decide_market(root, d, report_date, now_fn, cal, rel_time, code, prep):
    """Phase 2 (at 09:30:00.5): the ticks and the decision. Always returns an event dict, never raises."""
    try:
        if prep['err']: raise RuntimeError(prep['err'])
        now = now_fn(); path = prep['path']
        if not path:
            ev = decide_core(root, d, report_date, now, cal, rel_time, None, None, None, None, None, code or root)
            if ev['side'] not in ('NO_SESSION', 'FLAT', 'ERROR'): ev.update(side='STALE', reason='NO_SCID', why=f'no {code or root} .scid found in the data directory')
            return ev
        entry_t = PL.et_at(d, ENTRY_SEC)
        pr, tr = PL.last_tick_before(path, entry_t); pl, tl = PL.last_tick_before(path, now, strict=False)
        age = lambda t, ref: None if t is None else (ref - t).total_seconds()
        return decide_core(root, d, report_date, now, cal, rel_time, pr, age(tr, entry_t), pl, age(tl, now), prep['adr'], code, prep['extra'])
    except Exception as e:   # any failure lands as an ERROR event row, never silently nothing
        ev = dict(root=root, trade_date=str(d), report_date=str(report_date) if report_date else None, side='ERROR', reason='READER_ERROR', why=f'{type(e).__name__}: {str(e)[:200]}',
                  fired_at=f'{d} {PL.hms(ENTRY_SEC)}', expires_at=f'{d} {PL.hms(EXIT_SEC)}')
        for c in EVENT_COLS: ev.setdefault(c, None)
        return ev


def cmd_fire(a):
    live = not a.at
    now0 = datetime.datetime.fromisoformat(a.at).replace(tzinfo=ET) if a.at else datetime.datetime.now(ET); d = now0.date()
    now_fn = (lambda: datetime.datetime.now(ET)) if live else (lambda: now0)
    rows = read_report_rows(a.dates_csv)
    cal = NL.Calendar(); is_eve, report_date, clock = eve_report(d, rows, cal)
    if is_eve is None and maybe_eve_without_calendar(d, rows): is_eve, report_date, clock = True, None, '08:30'   # cannot tell: write ERROR rows (never a trade)
    if not is_eve:                                   # not the eve of a retail-sales day: nothing is written, nothing is traded
        print(json.dumps(dict(trade_date=str(d), eve=False, events=[]))); return
    codes = PL.parse_contracts(a.contracts)
    def _code(root):
        try: return codes.get(root) or OL.find_active_scid(root, d, scid_dir=a.scid_dir)[0]
        except Exception: return None   # noqa: BLE001   a missing code becomes a STALE NO_SCID row below, never a crash
    code_of = {root: _code(root) for root in MARKETS}
    preps = {root: PL.prep_market(root, d, cal, code_of[root], a.scid_dir) for root in MARKETS}   # phase 1: every market's ADR before the entry minute
    if live:                                    # the service starts this ~09:27; the 09:29 bar is complete a hair after 09:30:00
        n = now_fn(); wsec = ENTRY_SEC + DECIDE_AFTER_S - (n.hour * 3600 + n.minute * 60 + n.second + n.microsecond / 1e6)
        if wsec > 0: time.sleep(wsec)   # always wait to 09:30:00.5 (the service's timeout covers start -> decision; an early decision is STALE EARLY_DECISION anyway)
    evs = []
    for root in MARKETS:                        # phase 2: the ticks and the decision, all at ~09:30:00.5
        ev = decide_market(root, d, report_date, now_fn, cal, clock, code_of[root], preps[root])
        ev['id'] = persist(ev) if (not a.dry and live) else None   # --at (a replay instant) and --dry never write
        evs.append(ev)
    print(json.dumps(dict(trade_date=str(d), eve=True, report_date=str(report_date) if report_date else None, events=evs), default=str))


# ------------------------------------------------------------------ selftest (synthetic only)
class ECal(NL.FakeCal):
    """FakeCal with a real session list: sessions(a, b), is_trading_day and a per-day close."""
    def __init__(self, sess=(), closes=None, **kw): super().__init__(None, **kw); self.sess = list(sess); self.closes = closes or {}
    def sessions(self, a, b): return [x for x in self.sess if a <= x <= b]
    def is_trading_day(self, d): return d in self.sess
    def close_min(self, d): return self.closes.get(d, 960)


def selftest():
    import io, contextlib, tempfile
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    D = datetime.date; days = [x.date() for x in pd.bdate_range('2027-01-04', '2027-02-12')]
    sess = [x for x in days if x not in (D(2027, 1, 18),)]            # MLK Monday is a holiday; the first days of the month are plain sessions
    cal = ECal(sess=sess, closes={D(2027, 1, 22): 780})              # 2027-01-22 is a synthetic half day
    rows = [('2027-01-15', '08:30'), ('2027-01-19', '08:30'), ('2027-02-01', '08:30')]   # Fri report, Tue report after the MLK holiday, Mon report
    # ---- 1. eve-day detection
    e1 = eve_report(D(2027, 1, 14), rows, cal); chk('report Fri 2027-01-15 -> the eve is Thu 2027-01-14 (next session is the report day)', e1 == (True, D(2027, 1, 15), '08:30'))
    e2 = eve_report(D(2027, 1, 15), rows, cal); chk('Tue 2027-01-19 report after the MLK holiday: the eve is Fri 01-15 (the Monday holiday is skipped), which is also the report day of 01-15 itself (a report day can be an eve)', e2 == (True, D(2027, 1, 19), '08:30'))
    e3 = eve_report(D(2027, 1, 29), rows, cal); chk('Monday report 2027-02-01 -> the eve is the FRIDAY 2027-01-29', e3 == (True, D(2027, 2, 1), '08:30'))
    chk('Sat / Sun before the Monday report are NOT eves (the service never starts on a weekend)', eve_report(D(2027, 1, 30), rows, cal)[0] is False and eve_report(D(2027, 1, 31), rows, cal)[0] is False)
    chk('the holiday itself (Mon 01-18, next session is the Tuesday report) is a calendar eve (True) but decide_core answers NO_SESSION, never a trade', eve_report(D(2027, 1, 18), rows, cal)[0] is True and decide_core('ES', D(2027, 1, 18), D(2027, 1, 19), PL.et_at(D(2027, 1, 18), ENTRY_SEC + 1), cal, '08:30', 5000.0, 2.0, 5000.0, 1.0, 600.0, 'ESH27')['side'] == 'NO_SESSION')
    chk('a plain day (Wed 01-13), the report day after the eve (Fri 01-15 is the eve of 01-19 only) and two days before: not eves where the next session is no report',
        eve_report(D(2027, 1, 13), rows, cal)[0] is False and eve_report(D(2027, 1, 12), rows, cal)[0] is False and eve_report(D(2027, 1, 20), rows, cal)[0] is False)
    chk('no calendar library -> (None, None, None) = cannot tell; a report date within 10 days then writes ERROR rows (maybe_eve_without_calendar), a far one nothing', eve_report(D(2027, 1, 14), rows, ECal(sess=sess, avail=False))[0] is None and maybe_eve_without_calendar(D(2027, 1, 14), rows) and not maybe_eve_without_calendar(D(2027, 3, 1), rows))
    chk('a report at another clock (listed 10:00) is still an eve but the event is FLAT NOT_0830', eve_report(D(2027, 1, 14), [('2027-01-15', '10:00')], cal)[2] == '10:00' and decide_core('ES', D(2027, 1, 14), D(2027, 1, 15), PL.et_at(D(2027, 1, 14), ENTRY_SEC + 1), cal, '10:00', 5000.0, 2.0, 5000.0, 1.0, 600.0, 'ESH27')['reason'] == 'NOT_0830')
    with tempfile.TemporaryDirectory() as td_:
        fp = os.path.join(td_, 'dates.csv'); open(fp, 'w').write('date,report,clock_et,source\n2026-12-23,GDP,08:30,x\n2027-01-15,RETAIL,08:30,x\n2027-02-17,retail,08:30,x\n2027-02-18,PPI,08:30,x\n')
        chk('read_report_rows keeps only RETAIL rows (any case), with their clock; a missing file is an empty list', read_report_rows(fp) == [('2027-01-15', '08:30'), ('2027-02-17', '08:30')] and read_report_rows(os.path.join(td_, 'none.csv')) == [])
        real = read_report_rows(DATES_CSV); chk('the repo forward csv has the retail dates (first forward fire is the eve of 2027-01-15, Thu 2027-01-14)', ('2027-01-15', '08:30') in real and all(x[0] >= '2026-12-16' for x in real))
    # ---- 2. the decision: 09:30:00 from the 09:29 bar, entry / exit clock, side, stop
    d = D(2027, 1, 14); R = D(2027, 1, 15); now = PL.et_at(d, ENTRY_SEC) + datetime.timedelta(milliseconds=500)
    def run(root='ES', p=5000.0, pa=2.0, live=5000.5, la=0.3, adr=80.0, now_=None, cal_=None, rel='08:30', day=None):
        return decide_core(root, day or d, R, now_ or now, cal_ or cal, rel, p, pa, live, la, adr, 'ESH27', dict(adr20_cash=60.0, adr20_book=79.0, n_adr_sessions=20, adr_source='x'))
    ev = run(); chk('eve day, 09:30:00.5, fresh ticks -> LONG (unconditional: no first-reaction input at all), 1 micro', ev['side'] == 'LONG' and ev['reason'] is None)
    chk('entry clock: fired_at 09:30:00 ET of the eve date; exit clock expires_at 15:55:00 ET for both markets', all(run(r)['fired_at'] == f'{d} 09:30:00' and run(r)['expires_at'] == f'{d} 15:55:00' for r in MARKETS))
    chk('the event carries the report date and the 09:29-bar reference price on the 0.25 tick (5000.10 snaps to 5000.00)', ev['report_date'] == str(R) and run(p=5000.1)['p_ref'] == 5000.0)
    chk('stop = 0.50 x the FULL-SESSION ADR20 (80 -> 40.00; 801.3 -> 400.65 -> 400.75 on the 0.25 tick), STOP_MULT 0.5', ev['stop_points'] == 40.0 and STOP_MULT == 0.50 and run(adr=801.3)['stop_points'] == 400.75)
    chk('the full-session ADR20 sits beside the cash-hours one and the stat book value in the event and its why', ev['adr20_full'] == 80.0 and ev['adr20_cash'] == 60.0 and ev['adr20_book'] == 79.0 and 'cash-hours 60.0' in ev['why'] and 'stop 40.00' in ev['why'])
    chk('event carries every column the table needs, and no outcome / P&L / reaction field', set(EVENT_COLS) <= set(ev) and not any(k in ev for k in ('pnl', 'profit', 'exit_price', 'reaction')))
    chk('decision at 09:29:59 or 09:20:00 -> STALE EARLY_DECISION, never a trade (a timed reader never decides early)',
        all(run(now_=PL.et_at(d, ENTRY_SEC - s))['reason'] == 'EARLY_DECISION' and run(now_=PL.et_at(d, ENTRY_SEC - s))['side'] == 'STALE' for s in (1, 600)) and run(now_=PL.et_at(d, ENTRY_SEC))['side'] == 'LONG')
    chk('decision after 09:30:30 -> STALE LATE_START; at 09:30:30 it still passes', run(now_=PL.et_at(d, ENTRY_SEC + 31))['reason'] == 'LATE_START' and run(now_=PL.et_at(d, ENTRY_SEC + 30))['side'] == 'LONG')
    # ---- 3. stale, no session, flat, error
    chk('newest tick 25 s old -> STALE PRICE_STALE (hr-014); exactly 20 s passes; a tick in the future (-1 s) is STALE', run(la=25.0)['reason'] == 'PRICE_STALE' and run(la=20.0)['side'] == 'LONG' and run(la=-1.0)['side'] == 'STALE')
    chk('no live tick at all -> STALE NO_TICK; no 09:29 reference tick (or one 70 s old) -> STALE NO_TICK; 60 s old passes', run(live=None, la=None)['reason'] == 'NO_TICK' and run(p=None, pa=None)['reason'] == 'NO_TICK' and run(pa=70.0)['reason'] == 'NO_TICK' and run(pa=60.0)['side'] == 'LONG')
    chk('ADR not computable -> STALE ADR_UNAVAILABLE (fail closed)', run(adr=None)['reason'] == 'ADR_UNAVAILABLE' and run(adr=float('nan'))['reason'] == 'ADR_UNAVAILABLE')
    chk('holiday / weekend (not a session) -> NO_SESSION; a half day (closes 13:00) -> FLAT HALF_DAY; calendar library missing -> ERROR (never a trade)',
        run(day=D(2027, 1, 18))['side'] == 'NO_SESSION' and run(day=D(2027, 1, 22))['reason'] == 'HALF_DAY' and run(cal_=ECal(sess=sess, avail=False))['side'] == 'ERROR')
    chk('every setup_type this reader maps to + _LONG fits VARCHAR(30) (cv-071) and is a name the roster knows', all(len(m['stype'] + '_LONG') <= 30 for m in MARKETS.values()) and [m['stype'] for m in MARKETS.values()] == ['RETAIL_EVE_NQ', 'RETAIL_EVE_MES'])
    # ---- 4. the full-session ADR20 of the eve (the study's adr_prev = release_grid.adr20 indexed at the eve date): reused from payrolls_am_live
    days_ = pd.bdate_range('2026-11-02', periods=26); full_r, cash_r = [], []; rws = []
    for i, dd in enumerate(days_):
        fh, fl = 100.0 + 30 + i, 100.0 - 20; ch, cl = 100.0 + 5 + i * 0.1, 100.0 - 5; full_r.append(fh - fl); cash_r.append(ch - cl); rws.append(dict(hi=fh, lo=fl, rhi=ch, rlo=cl))
    tab = pd.DataFrame(rws, index=days_); td = days_[25]; af, ac, n = PL.adr_from_sessions(tab, td.date())
    chk('ADR20 full for the eve date = mean of the 20 sessions BEFORE it by hand (the eve itself excluded, as the study indexes adr20 at the prior session)', abs(af - np.mean(full_r[5:25])) < 1e-9 and n == 20)
    chk('ADR20 cash-hours is a DIFFERENT, smaller number; the full-session one is what sizes the stop', abs(ac - np.mean(cash_r[5:25])) < 1e-9 and af > 1.5 * ac)
    mins = [pd.DataFrame({'high': [rw['hi'], rw['lo'] + 1.0], 'low': [rw['hi'] - 1.0, rw['lo']], 'trade_date': [dd, dd]}) for dd, rw in zip(days_, rws)]
    chk('ADR20 agrees with release_grid.adr20 on a bar-level frame of the same sessions (the function the study used)', abs(float(RG.adr20(pd.concat(mins, ignore_index=True)).loc[td]) - af) < 1e-9)
    # ---- 5. end to end: fire on real-calendar dates (no data, no DB) and on a synthetic .scid
    def fire(at, csv_rows, **kw):
        fp = os.path.join(td_, 'd.csv'); open(fp, 'w').write('date,report,clock_et,source\n' + ''.join(f'{x},RETAIL,08:30,t\n' for x in csv_rows))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): cmd_fire(argparse.Namespace(at=at, dry=True, contracts=kw.get('contracts', ''), scid_dir=kw.get('scid_dir', '/nonexistent'), dates_csv=fp))
        return json.loads(buf.getvalue())
    with tempfile.TemporaryDirectory() as td_:
        j = fire('2027-01-13 09:30:01', ['2027-01-15']); chk('fire on a NON-eve date prints eve false and no events (nothing written, no data or DB touched)', j['eve'] is False and j['events'] == [])
        j = fire('2027-01-16 09:30:01', ['2027-01-19']); chk('fire on a Saturday before a Tuesday report: no eve', j['eve'] is False and j['events'] == [])
        j = fire('2027-01-14 09:30:01', ['2027-01-15']); chk('fire on the eve (Thu 2027-01-14): eve true, report 2027-01-15, ONE event per market, never no row (no .scid -> STALE NO_SCID), nothing traded', j['eve'] is True and j['report_date'] == '2027-01-15' and [e['root'] for e in j['events']] == ['NQ', 'ES'] and all(e['side'] == 'STALE' and e['reason'] == 'NO_SCID' for e in j['events']) and all(e['id'] is None for e in j['events']))
        j = fire('2027-01-29 09:30:01', ['2027-02-01']); chk('Monday report 2027-02-01: the Friday 2027-01-29 is the eve', j['eve'] is True and j['report_date'] == '2027-02-01' and len(j['events']) == 2)
        j = fire('2027-01-15 09:30:01', ['2027-01-19']); chk('report Tue 2027-01-19 after the MLK Monday holiday: Fri 2027-01-15 is the eve; the holiday Mon 2027-01-18 is a NO_SESSION row', j['eve'] is True and j['report_date'] == '2027-01-19')
        jh = fire('2027-01-18 09:30:01', ['2027-01-19']); chk('the holiday itself writes NO_SESSION rows (visible, never traded)', jh['eve'] is True and all(e['side'] == 'NO_SESSION' for e in jh['events']))
        jb = fire('2027-01-14 09:29:00', ['2027-01-15']); chk('a replay instant at 09:29:00 is STALE EARLY_DECISION for the markets that had data, NO_SCID otherwise (never a LONG)', all(e['side'] != 'LONG' for e in jb['events']))
        p = os.path.join(td_, 'ESH27.scid'); T = lambda sec, ms=0: PL.et_at(d, sec) + datetime.timedelta(milliseconds=ms)
        PL._write_scid(p, [(T(9 * 3600 + 29 * 60 + 10), 5000.0, 1), (T(ENTRY_SEC - 2), 5001.0, 2), (T(ENTRY_SEC - 1), 9999.0, 0), (T(ENTRY_SEC, 200), 5002.0, 3), (T(ENTRY_SEC + 1), 5003.0, 1)])
        pre = dict(path=p, adr=100.0, extra=dict(adr20_cash=70.0, adr20_book=None, n_adr_sessions=20, adr_source='t'), err=None)
        e1 = decide_market('ES', d, R, lambda: T(ENTRY_SEC, 500), cal, '08:30', 'ESH27', pre)
        chk('end to end on a .scid: reference 5001.0 (the last real trade before 09:30:00, the zero-volume 9999 skipped), live 5002.0, LONG, stop 50.00 (0.5 x 100), entry 09:30:00, exit 15:55:00',
            e1['side'] == 'LONG' and e1['p_ref'] == 5001.0 and e1['live_price'] == 5002.0 and e1['stop_points'] == 50.0 and e1['fired_at'] == f'{d} 09:30:00' and e1['expires_at'] == f'{d} 15:55:00' and e1['price_age_s'] == 0.3)
        e2 = decide_market('ES', d, R, lambda: T(ENTRY_SEC, 500), cal, '08:30', 'ESH27', dict(pre, err='boom')); e3 = decide_market('ES', d, R, lambda: T(ENTRY_SEC, 500), cal, '08:30', 'ESH27', dict(pre, path=None))
        chk('a failure in the plumbing is an ERROR row, a missing file a STALE NO_SCID row: never no row', e2['side'] == 'ERROR' and e2['reason'] == 'READER_ERROR' and e3['side'] == 'STALE' and e3['reason'] == 'NO_SCID')
        e4 = decide_market('ES', d, R, lambda: T(ENTRY_SEC + 40), cal, '08:30', 'ESH27', pre); chk('the newest tick 39 s old at the decision -> STALE (a frozen feed never trades)', e4['side'] == 'STALE')
        e5 = decide_market('ES', d, R, lambda: T(ENTRY_SEC - 20), cal, '08:30', 'ESH27', pre); chk('end to end at 09:29:40 -> STALE EARLY_DECISION (never a LONG)', e5['side'] == 'STALE' and e5['reason'] == 'EARLY_DECISION')
    chk('parse_contracts (payrolls_am_live): names by root, garbage ignored', PL.parse_contracts('NQH27, esh27,FOO1') == {'NQ': 'NQH27', 'ES': 'ESH27'})
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


def main():
    p = argparse.ArgumentParser(); p.add_argument('stage', choices=['selftest', 'dry', 'fire'])
    p.add_argument('--at'); p.add_argument('--dry', action='store_true'); p.add_argument('--contracts', default=''); p.add_argument('--scid-dir', default=OL.DEFAULT_SCID_DIR)
    p.add_argument('--dates-csv', default=DATES_CSV)   # replay / test only: another release-date csv
    a = p.parse_args()
    if a.stage == 'dry': a.dry = True
    {'selftest': selftest, 'dry': lambda: cmd_fire(a), 'fire': lambda: cmd_fire(a)}[a.stage]()


if __name__ == '__main__':
    main()
