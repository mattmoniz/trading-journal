"""GRIND_UP_LONG live detector (SHADOW only: never places, changes or reads orders). docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md.
At every closed 1-minute bar from 10:00 to 15:00 ET it runs the FROZEN research rule (scripts/grind_up/build_events.py, register row 221,
looks 651 / 656) through the SAME code (GrindWalker.step, quiet_table; hr-022): a strict higher low confirmed by the r 0.5 zigzag, the 2nd+
in a row (k >= 2), in a quiet tape. History = NQ_minutes.parquet + sigma_live.parquet (rebuilt nightly by scripts/msm/nightly.sh) through
the previous session; today = 1-minute bars from the live Sierra .scid ticks (scripts/msm/sidecar.py live_session, the tick store's own
reader) and sigma from events.sigma_series over the last history sessions + today (EWMA span 30 minutes: the seed is forgotten long
before today's open). Stateless: every minute it re-walks today's closed bars from the history walker and inserts any unseen event into
grind_live_events (decision columns frozen at insert; ON CONFLICT DO NOTHING). server/services/grindUpShadow.js turns each event into
an active_setups SHADOW row. After the RTH close it fills the tested-rule outcome (hold to the RTH close, no stop).
FAIL CLOSED: if the history's last session is older than the previous trading day, nothing is detected (status STALE_HISTORY).
Usage: scratch/.venv/bin/python -I scripts/grind_up/grind_live.py [--port 8908]
       scratch/.venv/bin/python -I scripts/grind_up/grind_live.py --replay 2026-11-20 [--batch PATH]   (parity vs the batch build; no DB writes)"""
import argparse
import copy
import datetime
import hashlib
import json
import math
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for sub in ('scripts', 'scripts/msm', 'scripts/grind_up'):
    sys.path.insert(0, os.path.join(ROOT, sub))
import store  # noqa: E402
import events as EV  # noqa: E402
import build_events as GB  # noqa: E402

PARAMS = json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json')))
MIN_DIR = os.path.join(ROOT, 'scratch', 'msm', 'minutes')
SIG_FILE = os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_live.parquet')
SIGMA_HIST, QUIET_HIST = 3, 30          # history sessions fed to the sigma EWMA / to the 20-session quiet reference (+ shift)
SETTLE_S, POLL_S = 4, 2.0               # evaluate a minute this many seconds after it closes (late ticks land first)
STATUS = dict(ok=False, state='STARTING', trade_date=None, started=time.time(), last_eval=None, last_t=None, events=0, inserted=0,
              errors=0, lastError=None, tickStale=False, history_last=None, pid=os.getpid())


def log(*a):
    print('[grind-live]', datetime.datetime.now(store.ET).strftime('%H:%M:%S'), *a, flush=True)


def wall(d, sec):
    """ET naive wall time of msm second `sec` of trade date d (the session opens 18:00 ET the day before)."""
    d0 = datetime.datetime.fromisoformat(d) - datetime.timedelta(days=1) + datetime.timedelta(hours=18)
    return d0 + datetime.timedelta(seconds=float(sec))


def prev_trading_day(d):
    days = store.trading_days((datetime.date.fromisoformat(d) - datetime.timedelta(days=10)).isoformat(), d)
    days = [x for x in days if x < d]
    return days[-1] if days else None


class DayState:
    """One trade date: the history walked once (GrindWalker state after the previous session's last bar) and the short history tails
    the per-minute sigma / quiet computations need."""

    def __init__(self, d):
        self.d = d
        mn = pd.read_parquet(os.path.join(MIN_DIR, 'NQ_minutes.parquet'), columns=['date', 'sec', 'o', 'h', 'l', 'c', 'code'])
        mn = mn[mn.date < d].sort_values(['date', 'sec'], kind='mergesort').reset_index(drop=True)
        sg = pd.read_parquet(SIG_FILE, columns=['date', 'sec', 'sigma'])
        sg = sg[sg.date < d]
        self.history_last = str(mn.date.max())
        need = prev_trading_day(d)
        self.stale = need is None or self.history_last < need or str(sg.date.max()) < need
        hd = sorted(mn.date.unique())
        # the walker resets on a contract change, so walking from a few sessions before the last code change reproduces the full-history state exactly
        codes = mn.drop_duplicates('date', keep='last').set_index('date').code
        chg = [x for x, a, b in zip(hd[1:], codes.values[:-1], codes.values[1:]) if a != b]
        start = hd[max(0, hd.index(chg[-1]) - 3)] if chg else hd[0]
        w = mn[mn.date >= start]
        opens = {x: store.session_open_utc_us(x) // 1_000_000 for x in w.date.unique()}
        ts = w.date.map(opens).astype(np.int64) + w.sec.astype(np.int64)
        sig = w[['date', 'sec']].merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)
        order = np.argsort(ts.to_numpy(), kind='mergesort')
        self.walker = GB.GrindWalker()
        cols = [w.date.to_numpy(object), w.sec.to_numpy(np.int64), w.c.to_numpy(float), w.h.to_numpy(float), w.l.to_numpy(float), w.code.to_numpy(object), sig, ts.to_numpy(np.int64)]
        for i in order:
            self.walker.step(cols[0][i], int(cols[1][i]), float(cols[2][i]), float(cols[3][i]), float(cols[4][i]), cols[5][i], float(cols[6][i]), int(cols[7][i]))
        self.walk_from = start
        self.sig_tail = mn[mn.date.isin(hd[-SIGMA_HIST:])].copy()
        qd = hd[-QUIET_HIST:]
        self.q_mn = mn[mn.date.isin(qd)][['date', 'sec']].copy()
        self.q_sig = self.q_mn.merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)
        self.open_s = store.session_open_utc_us(d) // 1_000_000
        self.emitted = {}

    def evaluate(self, session, t):
        """All of today's confirmations from bars closed by t (sec + 60 <= t), and the GRIND events among them."""
        mb = store.minute_bars(session[session.sec < t]).reset_index()
        mb = mb[mb.sec + 60 <= t].copy()
        if not len(mb):
            return [], []
        code = session.attrs.get('code')
        mb.insert(0, 'date', self.d)
        mb['code'] = code
        mb['evening_missing'] = session.attrs.get('evening_missing', False)
        sess = EV.sigma_series(EV.build_all(pd.concat([self.sig_tail, mb[self.sig_tail.columns]], ignore_index=True)), PARAMS['span'])[-1]
        _, grid, _, _, s = sess
        smap = dict(zip(grid.astype(np.int64).tolist(), s.tolist()))
        sig = np.array([smap.get(int(x), np.nan) for x in mb.sec], float)
        W = copy.deepcopy(self.walker)
        rows = []
        for sec, c, h, l in zip(mb.sec.to_numpy(np.int64), mb.c.to_numpy(float), mb.h.to_numpy(float), mb.l.to_numpy(float)):
            rows.extend(W.step(self.d, int(sec), float(c), float(h), float(l), code, float(smap.get(int(sec), np.nan)), int(self.open_s + sec)))
        q = GB.quiet_table(pd.concat([self.q_mn, mb[['date', 'sec']]], ignore_index=True), np.concatenate([self.q_sig, sig]))
        q = q[q.date == self.d]
        qmap = dict(zip((q.sec + 60).astype(int), q.quiet))
        sig_at = dict(zip((mb.sec + 60).astype(int), sig))
        grind = []
        for r in rows:
            r['quiet'] = qmap.get(int(r['T']))
            r['sigma'] = sig_at.get(int(r['T']))
            qv = r['quiet']
            r['quiet'] = bool(qv) if qv is not None and qv == qv else None      # True / False, None while the 20-session reference is incomplete (batch: NaN)
            if r['side'] == 1 and r['k'] >= 2 and r['quiet'] is True and GB.T_FROM <= r['T'] <= GB.T_TO:
                grind.append(r)
        return rows, grind


def decision_hash(d, r):
    return hashlib.sha1(json.dumps([d, int(r['T']), round(float(r['px_T']), 2), round(float(r['swing_wick']), 2), int(r['k'])]).encode()).hexdigest()[:16]


INSERT = """INSERT INTO grind_live_events (trade_date, t_sec, fired_at, code, px_t, swing_close, swing_wick, prev_swing, u_t, sigma, k, htf, depth, quiet,
            decision_hash, detected_at, late_sec) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (trade_date, t_sec) DO NOTHING RETURNING id"""


def insert_events(conn, d, grind, now_et):
    n = 0
    with conn.cursor() as cur:
        for r in grind:
            fired = wall(d, r['T'])
            late = (now_et.replace(tzinfo=None) - fired).total_seconds()
            cur.execute(INSERT, (d, int(r['T']), fired, r['code'], round(float(r['px_T']), 2), round(float(r['swing']), 2), round(float(r['swing_wick']), 2),
                                 None if r['prev'] != r['prev'] else round(float(r['prev']), 2), round(float(r['u_T']), 3), float(r['sigma']), int(r['k']),
                                 bool(r['htf']), None if r['depth'] != r['depth'] else round(float(r['depth']), 4), True, decision_hash(d, r),
                                 now_et.replace(tzinfo=None), round(late, 1)))
            if cur.fetchone():
                n += 1
                log(f"*** GRIND {d} T {fired.strftime('%H:%M')} close {r['px_T']:.2f} low wick {r['swing_wick']:.2f} k {r['k']} (SHADOW, no orders)")
    conn.commit()
    return n


def fill_outcomes(conn, d, session):
    """Tested-rule outcome (hold to the RTH close, no stop): the last RTH 1-minute close of the day. Variant (design review): the lowest price from the
    entry bar (start T) to the 15:55 exit, and whether it traded through the swing low's wick (the wick-stop variant, not the tested rule)."""
    mb = store.minute_bars(session).reset_index()
    rth = mb[(mb.sec >= store.RTH_OPEN_S) & (mb.sec < store.RTH_CLOSE_S)]
    if not len(rth):
        return 0
    close = float(rth.c.iloc[-1])
    now = datetime.datetime.now(store.ET).replace(tzinfo=None)
    n = 0
    with conn.cursor() as cur:
        cur.execute("SELECT id, t_sec, swing_wick::float FROM grind_live_events WHERE trade_date = %s AND outcome_at IS NULL", (d,))
        for eid, t_sec, wick in cur.fetchall():
            w = rth[(rth.sec >= t_sec) & (rth.sec < store.RTH_CLOSE_S - 300)]
            lo = float(w.l.min()) if len(w) else None
            # $2 / point and $2 round trip: server/config/instruments.js LIVE_INSTRUMENT (MNQ), checked 2026-11-30 (hr-005)
            cur.execute("""UPDATE grind_live_events SET rth_close = %s, m_day = (%s - px_t) / NULLIF(u_t, 0), usd_no_stop = (%s - px_t) * 2.0 - 2.0, outcome_at = %s,
                           min_low_to_close = %s, wick_stop_hit = %s WHERE id = %s AND outcome_at IS NULL""",
                        (close, close, close, now, lo, None if lo is None else bool(lo <= wick - 0.25), eid))
            n += cur.rowcount
    conn.commit()
    return n


def day_status(conn, d, state, **f):
    """Upsert today's grind_live_days row (one per trade date: a skipped / fail-closed / no-tick day leaves a queryable trace)."""
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO grind_live_days (trade_date, state, history_last, contract, minutes_evaluated, events, last_eval, last_error, updated_at)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                       ON CONFLICT (trade_date) DO UPDATE SET state = EXCLUDED.state, history_last = COALESCE(EXCLUDED.history_last, grind_live_days.history_last),
                         contract = COALESCE(EXCLUDED.contract, grind_live_days.contract), minutes_evaluated = GREATEST(EXCLUDED.minutes_evaluated, grind_live_days.minutes_evaluated),
                         events = GREATEST(EXCLUDED.events, grind_live_days.events), last_eval = COALESCE(EXCLUDED.last_eval, grind_live_days.last_eval),
                         last_error = EXCLUDED.last_error, updated_at = NOW()""",
                    (d, state, f.get('history_last'), f.get('contract'), f.get('minutes', 0), f.get('events', 0), f.get('last_eval'), f.get('last_error')))
    conn.commit()


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(STATUS, default=str).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


CONTRACT_MAP = os.path.join(ROOT, 'scratch', 'contract_by_date_20261020.json')     # the nightly's contract map (RTH majority per weekday; the tick store's CAL)
SETTLE_MAX_S = 20                     # evaluate a minute without a later tick once this many seconds have passed (a quiet minute is closed anyway)
STALE_RETRY_S = 600


def contract_now(conn, d):
    """Today's NQ contract from TODAY's RTH bars so far: the same rule as the nightly contract map (scripts/msm/nightly.sh, RTH majority), re-checked every minute
    so a roll day never runs on the old contract's file (design review must-fix 2). Both bounds on the view (cv-009)."""
    with conn.cursor() as cur:
        cur.execute("SELECT contract, count(*) FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s::date + time '09:30' AND ts < %s::date + time '16:00' "
                    "GROUP BY 1 ORDER BY 2 DESC LIMIT 1", (d, d))
        r = cur.fetchone()
    conn.commit()
    return r[0] if r else None


def evening_other_contract(d, contract):
    """store.load_session's roll rule: the evening part (calendar day d-1, sec < 21600) is dropped when d-1 is a trading day whose mapped contract differs
    (a mid-week roll). A Sunday / holiday evening is mapped to the next trading day's contract by the tick store, so it is always kept."""
    prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
    try:
        m = json.load(open(CONTRACT_MAP))
    except (OSError, ValueError):
        return False
    return bool(contract and m.get(prev) and m[prev] != contract)


def session_like_store(SC, d, contract):
    """The live session shaped like the batch's store.load_session: the incremental .scid tail, minus the evening on a mid-week roll."""
    s = SC.live_session(d, contract)
    if s is None or not len(s) or not evening_other_contract(d, contract):
        return s
    t = s[s.sec >= 21600].copy()
    t.attrs = dict(s.attrs)
    t.attrs.update(evening_missing=True, evening_other_contract=True)
    return t


def backfill_outcomes(conn, before):
    """Fill the tested-rule outcome of earlier days whose live run missed it (service down at 16:05): from the tick store once the nightly has built the day."""
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT trade_date::text FROM grind_live_events WHERE outcome_at IS NULL AND trade_date < %s ORDER BY 1", (before,))
        days = [r[0] for r in cur.fetchall()]
    conn.commit()
    n = 0
    for x in days:
        sess = store.load_session(x)
        if sess is not None and len(sess):
            n += fill_outcomes(conn, x, sess)
    return n


def live(port):
    import sidecar as SC                                   # scripts/msm/sidecar.py: live_session (the incremental .scid tail; its cache SC.TAILS is per file path)
    from ml_meta_labeling.db import get_connection
    threading.Thread(target=lambda: HTTPServer(('127.0.0.1', port), Health).serve_forever(), daemon=True).start()
    day, conn, filled, minutes, contract, loaded_at, last_state = None, None, set(), 0, None, 0.0, None

    def mark(state, **f):
        nonlocal last_state
        if state != last_state or state == 'DETECTING' or f.get('last_error'):
            day_status(conn, day.d, state, minutes=minutes, events=len(day.emitted), **f)
            last_state = state

    while True:
        try:
            now = datetime.datetime.now(store.ET)
            d = now.date().isoformat()
            sod = now.hour * 3600 + now.minute * 60 + now.second
            if not store.trading_days(d, d):
                STATUS.update(ok=True, state='NO_SESSION_TODAY', trade_date=d, lastError=None)
                time.sleep(30)
                continue
            if conn is None or conn.closed:
                conn = get_connection()
            if day is None or day.d != d or (day.stale and time.time() - loaded_at > STALE_RETRY_S):
                new_day = day is None or day.d != d
                STATUS.update(state='LOADING_HISTORY', trade_date=d)
                day, loaded_at = DayState(d), time.time()
                SC.TAILS.clear()                                # a tail is fixed to its first trade date: never reuse yesterday's (review must-fix 1)
                with conn.cursor() as cur:                      # a mid-day restart: the day's decisions and minute count so far
                    cur.execute("SELECT t_sec, decision_hash FROM grind_live_events WHERE trade_date = %s", (d,))
                    day.emitted = {int(a): b for a, b in cur.fetchall()}
                    cur.execute("SELECT minutes_evaluated FROM grind_live_days WHERE trade_date = %s", (d,))
                    r = cur.fetchone()
                conn.commit()
                if new_day:
                    minutes, last_state = (r[0] if r else 0), None
                    STATUS.update(events=len(day.emitted), inserted=0)
                    n = backfill_outcomes(conn, d)
                    if n:
                        log(f'backfilled outcomes for {n} earlier events')
                STATUS.update(history_last=day.history_last, walk_from=day.walk_from)
                log(f'day {d}: history through {day.history_last} (walked from {day.walk_from}), stale={day.stale}, events so far {len(day.emitted)}')
                mark('STALE_HISTORY' if day.stale else 'LOADED', history_last=day.history_last)
            t = int((sod - SETTLE_S) // 60) * 60 + 21600       # the last minute boundary at least SETTLE_S ago, in msm seconds
            now_msm = sod + 21600
            if day.stale:
                STATUS.update(ok=False, state='STALE_HISTORY', lastError='STALE_HISTORY: NQ_minutes / sigma_live not through the previous session')
            elif GB.T_FROM <= t <= GB.T_TO + 59 and t == STATUS['last_t']:
                pass                                            # this minute is done; keep the DETECTING status until the next boundary
            elif GB.T_FROM <= t <= GB.T_TO + 59:
                c_now = contract_now(conn, d)
                if c_now != contract:
                    log(f'contract {contract} -> {c_now}')
                    contract = c_now
                    SC.TAILS.clear()
                    STATUS.update(contract=contract)
                session = session_like_store(SC, d, contract) if contract else None
                if session is None or not len(session):
                    STATUS.update(ok=False, state='NO_TICKS', lastError='NO_TICKS: no live ticks for ' + str(contract))
                    mark('NO_TICKS')
                elif float(session.sec.iloc[-1]) < t and now_msm < t + SETTLE_MAX_S:
                    pass                                        # no tick after the boundary yet: the last bar may still be open (review should-fix 5); retry next poll
                else:
                    t0 = time.time()
                    rows, grind = day.evaluate(session, t)
                    new = [r for r in grind if int(r['T']) not in day.emitted]
                    det = datetime.datetime.now(store.ET)       # detected after the evaluation, so late_sec includes it
                    n = insert_events(conn, d, new, det) if new else 0
                    for r in new:
                        day.emitted[int(r['T'])] = decision_hash(d, r)
                    minutes += 1
                    last_tick = float(session.sec.iloc[-1])
                    STATUS.update(ok=True, state='DETECTING', last_t=t, last_eval=now.strftime('%H:%M:%S'), eval_s=round(time.time() - t0, 2),
                                  confirmations_today=len(rows), events=len(day.emitted), inserted=STATUS['inserted'] + n, contract=contract,
                                  evening_dropped=bool(session.attrs.get('evening_other_contract')), last_tick_age_s=round(now_msm - last_tick, 1),
                                  tickStale=bool(now_msm - last_tick > 120 and t < store.RTH_CLOSE_S - 300), lastError=None)
                    mark('DETECTING', last_eval=now.replace(tzinfo=None))
            elif t > GB.T_TO + 59:
                if d not in filled and now_msm >= store.RTH_CLOSE_S + 300 and contract:
                    session = session_like_store(SC, d, contract)
                    if session is not None and len(session):
                        n = fill_outcomes(conn, d, session)
                        filled.add(d)
                        mark('DONE')
                        log(f'{d}: outcomes filled for {n} events')
                STATUS.update(ok=True, state='AFTER_WINDOW', lastError=None)
            else:
                STATUS.update(ok=True, state='BEFORE_WINDOW', lastError=None)
        except Exception as e:
            STATUS.update(ok=False, errors=STATUS['errors'] + 1, lastError=repr(e)[:300])
            log('ERROR', repr(e)[:300])
            traceback.print_exc()
            try:
                if conn is not None:
                    conn.rollback()
                    if day is not None:
                        day_status(conn, day.d, 'ERROR', minutes=minutes, events=len(day.emitted), last_error=repr(e)[:300])
            except Exception:
                conn = None
            time.sleep(10)
        time.sleep(POLL_S)


def replay(d, batch_path, every, source='store'):
    """Parity: run the live path minute by minute on a past date (cut at each t) and compare its events with the batch build of the same date.
    source 'store' = the tick store (the batch build's own input); source 'scid' = the LIVE reader (sidecar.live_session over Sierra's .scid files with the
    sidecar's contract rule), which is the path the live service uses (design review: the store replay cannot see live-path divergences such as roll-day
    evenings). Also checks that an event, once emitted, never changes at a later minute (no lookahead)."""
    day = DayState(d)
    if source == 'scid':
        import sidecar as SC
        from ml_meta_labeling.db import get_connection
        SC.TAILS.clear()                                      # the tail cache is keyed by file path only: never reuse another date's tail
        contract = contract_now(get_connection(), d)          # the live service's own contract rule (today's RTH majority)
        session = session_like_store(SC, d, contract)         # and its own mid-week-roll evening rule
    else:
        contract, session = None, store.load_session(d)
    emitted, changed = {}, 0
    t0 = time.time()
    for t in range(int(GB.T_FROM), int(GB.T_TO) + 60, 60 * every):
        _, grind = day.evaluate(session, t)
        for r in grind:
            key = int(r['T'])
            h = decision_hash(d, r)
            if key in emitted and emitted[key] != h:
                changed += 1
            emitted.setdefault(key, h)
    _, final = day.evaluate(session, int(GB.T_TO) + 60)
    live_ev = {int(r['T']): (round(r['px_T'], 2), round(r['swing_wick'], 2), int(r['k']), round(r['u_T'], 6)) for r in final}
    B = pd.read_parquet(batch_path)
    B = B[(B.date == d) & (B.side == 1) & (B.k >= 2) & (B.quiet == True)]  # noqa: E712
    batch_ev = {int(r.T): (round(r.px_T, 2), round(r.swing_wick, 2), int(r.k), round(r.u_T, 6)) for r in B.itertuples()}
    out = dict(date=d, source=source, contract=contract, code=session.attrs.get('code') if session is not None else None, history_last=day.history_last,
               stale=day.stale, live_events=len(live_ev), batch_events=len(batch_ev), identical=live_ev == batch_ev, minute_by_minute_emitted=len(emitted),
               changed_after_emit=changed, only_live=sorted(set(live_ev) - set(batch_ev)), only_batch=sorted(set(batch_ev) - set(live_ev)),
               diff=[k for k in set(live_ev) & set(batch_ev) if live_ev[k] != batch_ev[k]], seconds=round(time.time() - t0, 1))
    print(json.dumps(out), flush=True)
    return out


def audit(d):
    """Nightly (scripts/msm/nightly.sh, after the tick store and NQ_minutes include day d): the live decisions logged for d must equal a fresh minute-by-minute
    replay of d on the stored ticks (same code). Writes grind_live_days.audit_ok / audit_detail; exit code 3 on a mismatch."""
    from ml_meta_labeling.db import get_connection
    if not store.trading_days(d, d):
        print(json.dumps(dict(date=d, audit_ok=True, skipped='not an NYSE session')), flush=True)
        return True
    day = DayState(d)
    session = store.load_session(d)
    _, final = day.evaluate(session, int(GB.T_TO) + 60)
    want = {int(r['T']): decision_hash(d, r) for r in final}
    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute("SELECT t_sec, decision_hash FROM grind_live_events WHERE trade_date = %s", (d,))
        got = {int(a): b for a, b in cur.fetchall()}
        cur.execute("SELECT state FROM grind_live_days WHERE trade_date = %s", (d,))
        st = cur.fetchone()
    ok = got == want
    detail = dict(replay_events=len(want), live_events=len(got), only_live=sorted(set(got) - set(want)), only_replay=sorted(set(want) - set(got)),
                  hash_diff=[k for k in set(got) & set(want) if got[k] != want[k]], live_day_state=st[0] if st else None)
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO grind_live_days (trade_date, state, audit_ok, audit_detail, updated_at) VALUES (%s, 'NO_LIVE_RUN', %s, %s, NOW())
                       ON CONFLICT (trade_date) DO UPDATE SET audit_ok = EXCLUDED.audit_ok, audit_detail = EXCLUDED.audit_detail, updated_at = NOW()""",
                    (d, ok, json.dumps(detail)))
    conn.commit()
    filled_n = fill_outcomes(conn, d, session)        # the tested-rule outcome, if the live run missed it (review should-fix 6)
    detail['outcomes_backfilled'] = filled_n
    out = dict(date=d, audit_ok=ok, checked_at=datetime.datetime.now(store.ET).strftime('%Y-%m-%d %H:%M:%S'), **detail)
    store.atomic_write(os.path.join(ROOT, 'scratch', 'grind_up', 'audit_latest.json'), lambda t: json.dump(out, open(t, 'w')))   # read by server/services/detectorHealth.js
    print(json.dumps(out), flush=True)
    return ok


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8908)
    ap.add_argument('--replay')
    ap.add_argument('--source', choices=['store', 'scid'], default='store')
    ap.add_argument('--audit')
    ap.add_argument('--batch', default=os.path.join(ROOT, 'scratch', 'grind_up', 'events_live_batch.parquet'))
    ap.add_argument('--every', type=int, default=1)
    A = ap.parse_args()
    if A.replay:
        for d in A.replay.split(','):
            replay(d, A.batch, A.every, A.source)
    elif A.audit:
        sys.exit(0 if audit(A.audit) else 3)
    else:
        live(A.port)
