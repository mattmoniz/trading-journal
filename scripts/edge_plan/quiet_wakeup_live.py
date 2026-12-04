"""Quiet-market wake-up live logger (register row 284, docs/QUIET_WAKEUP_PREREG_20261204.md section 12). SHADOW ONLY: never places, changes or
reads orders. Every closed 1-minute bar it runs the FROZEN research rule (quiet_wakeup.triggers: the same noise / move score / straightness /
quiet readings, rolling percentile cuts, origin and 60-minute refractory; hr-022) on the last HIST_DAYS sessions of stitched_1m_NQ (rebuilt
nightly) + today's session so far from the live Sierra .scid tail (t5a_live.scid_minute_bars, the same stitched schema), framed by
drop_anticipation.minutes_frame. Each new trigger of TODAY goes into quiet_wakeup_events (decision columns frozen at insert; ON CONFLICT DO
NOTHING); server/services/quietWakeupShadow.js turns it into ONE active_setups SHADOW row (QUIET_WAKEUP_LONG / _SHORT). Once its 120 minutes
have passed, the frozen-rule outcome (quiet_wakeup.ride: +-0.25 ADR20 first passage, research dollars) is filled for the forward read.
SHADOW-row levels: stop / target = trigger close -/+ 0.25 x ADR20 in the burst direction; expires_at = fired_at + 120 min, capped at 16:55 ET
(Lucid flat by 16:59; the forward read keeps the uncapped research outcome).
FAIL CLOSED: history's last session older than the previous trading day -> STALE_HISTORY, nothing detected; no ticks -> NO_TICKS.
Usage: scratch/.venv/bin/python -I scripts/edge_plan/quiet_wakeup_live.py [--port 8911]
       scratch/.venv/bin/python -I scripts/edge_plan/quiet_wakeup_live.py --replay YYYY-MM-DD [--source store|scid]   (parity; no DB writes)"""
import argparse
import datetime
import hashlib
import json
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
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'stat_model'), os.path.join(ROOT, 'scripts', 'amt_tell_live')):
    sys.path.insert(0, p)
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as QW  # noqa: E402

HIST_DAYS, SETTLE_S, POLL_S, PORT = 35, 4, 2.0, 8911
TICK = 0.25
CAP_CLOCK = 16 * 60 + 55
STITCHED = os.path.join(DA.SM, 'stitched_1m_NQ.parquet')
STATUS = dict(ok=False, state='STARTING', trade_date=None, history_last=None, last_eval=None, eval_s=None, events_today=0, inserted=0, filled=0,
              errors=0, lastError=None)


def log(*a):
    print(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), '[quiet_wakeup_live]', *a, flush=True)


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        b = json.dumps(STATUS, default=str).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(b)

    def log_message(self, *a):
        pass


def load_history(d, path=STITCHED):
    """The last HIST_DAYS trade dates strictly before d, in stitched schema (index ts_utc)."""
    H = pd.read_parquet(path)
    td = pd.to_datetime(H.trade_date)
    days = sorted(td[td < pd.Timestamp(d)].unique())[-HIST_DAYS:]
    return H[td.isin(days)], (pd.Timestamp(days[-1]).date().isoformat() if days else None)


def today_bars(d, upto_utc_us, contract):
    import t5a_live as L   # first: it puts scripts/msm (store, sidecar) on the path
    import sidecar as SC
    import store
    return L.scid_minute_bars(SC.scid_path(contract), 'NQ', store.session_open_utc_us(d), upto_utc_us, contract, pd.Timestamp(d))


def frame(hist, today):
    parts = [hist] + ([today] if today is not None and len(today) else [])
    return DA.minutes_frame(pd.concat(parts).sort_index())


def to_naive_et(ns):
    return pd.Timestamp(int(ns), tz='UTC').tz_convert(DA.ET).tz_localize(None)


def levels(t):
    """SHADOW-row geometry for one trigger row (dict with s, close, adr, ns)."""
    px, s, adr = float(t['close']), int(t['s']), float(t['adr'])
    rnd = lambda x: round(round(x / TICK) * TICK, 2)  # noqa: E731
    fired = to_naive_et(t['ns']) + pd.Timedelta(minutes=1)
    exp = fired + pd.Timedelta(minutes=QW.DA.HORIZON)
    cap = fired.normalize() + pd.Timedelta(minutes=CAP_CLOCK)
    if fired < cap < exp:
        exp = cap
    return dict(fired_at=fired, px_t=px, stop_px=rnd(px - s * QW.DA.K * adr), target_px=rnd(px + s * QW.DA.K * adr), expires_at=exp)


def decision_hash(d, t):
    s = f"{d}|{t['part']}|{int(t['ns'])}|{int(t['s'])}|{float(t['z15']):.6f}|{float(t['eff']):.6f}|{float(t['q']):.6f}|{t['origin']}"
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def todays_triggers(F, d):
    T = QW.triggers(F)
    return T[(T.trade_date == pd.Timestamp(d)) & np.isfinite(T.adr)].reset_index(drop=True)


def insert_events(conn, d, T, contract, now_naive):
    n = 0
    with conn.cursor() as cur:
        for t in T.to_dict('records'):
            g = levels(t)
            cur.execute("""INSERT INTO quiet_wakeup_events (trade_date, part, fired_at, dir, contract, px_t, z15, eff, sigma, q, origin, pin_drop, adr20, stop_px, target_px,
                             expires_at, decision_hash, detected_at, late_sec)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                        (d, t['part'], g['fired_at'].to_pydatetime(), int(t['s']), contract, g['px_t'], float(t['z15']), float(t['eff']), float(t['sigma']), float(t['q']),
                         t['origin'], bool(t['pin_drop']), round(float(t['adr']), 2), g['stop_px'], g['target_px'], g['expires_at'].to_pydatetime(), decision_hash(d, t),
                         now_naive, round((now_naive - g['fired_at']).total_seconds(), 1)))
            n += cur.rowcount
    conn.commit()
    return n


def fill_outcomes(conn, F, now_naive):
    """Frozen-rule outcome (quiet_wakeup.ride, uncapped research window) for events whose 120 minutes have passed and whose bars are in F."""
    with conn.cursor() as cur:
        cur.execute("""SELECT id, fired_at, dir, adr20::float FROM quiet_wakeup_events WHERE outcome_at IS NULL AND fired_at < %s - interval '125 minutes'
                       ORDER BY fired_at""", (now_naive,))
        rows = cur.fetchall()
    if not rows:
        return 0
    last_ns = int(F.ns.max())
    E = pd.DataFrame(rows, columns=['id', 'fired_at', 'dir', 'adr'])
    E['start_ns'] = [pd.Timestamp(x).tz_localize(DA.ET).tz_convert('UTC').as_unit('ns').value for x in E.fired_at]
    E = E[E.start_ns + DA.HORIZON * DA.NS_MIN <= last_ns + DA.NS_MIN]          # the whole window is inside the loaded bars
    if not len(E):
        return 0
    R = QW.ride(F, E.assign(s=E.dir.astype(int)))
    n = 0
    with conn.cursor() as cur:
        for r in R.itertuples():
            if np.isfinite(r.ride_a):
                cur.execute("UPDATE quiet_wakeup_events SET ride_a = %s, usd = %s, outcome_at = %s WHERE id = %s AND outcome_at IS NULL",
                            (int(r.ride_a), round(float(r.usd), 2), now_naive, int(r.id)))
                n += cur.rowcount
    conn.commit()
    return n


def day_status(conn, d, **f):
    cols = ['state', 'history_last', 'contract', 'minutes_evaluated', 'events', 'last_eval', 'last_error']
    v = {k: f.get(k) for k in cols}
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO quiet_wakeup_days (trade_date, state, history_last, contract, minutes_evaluated, events, last_eval, last_error, updated_at)
                       VALUES (%s,%s,%s,%s,COALESCE(%s,0),COALESCE(%s,0),%s,%s,NOW())
                       ON CONFLICT (trade_date) DO UPDATE SET state = EXCLUDED.state, history_last = EXCLUDED.history_last, contract = COALESCE(EXCLUDED.contract, quiet_wakeup_days.contract),
                         minutes_evaluated = quiet_wakeup_days.minutes_evaluated + EXCLUDED.minutes_evaluated, events = GREATEST(quiet_wakeup_days.events, EXCLUDED.events),
                         last_eval = COALESCE(EXCLUDED.last_eval, quiet_wakeup_days.last_eval), last_error = EXCLUDED.last_error, updated_at = NOW()""",
                    (d, v['state'], v['history_last'], v['contract'], v['minutes_evaluated'], v['events'], v['last_eval'], v['last_error']))
    conn.commit()


def live(port):
    import persist
    import t5a_live as L   # first: it puts scripts/msm (store, sidecar) on the path
    import store
    threading.Thread(target=lambda: HTTPServer(('127.0.0.1', port), Health).serve_forever(), daemon=True).start()
    conn = persist.connect()
    hist, hist_last, hist_for, hist_mtime, last_min = None, None, None, None, None
    log('started (SHADOW log only, never orders)')
    while True:
        try:
            now = datetime.datetime.now(store.ET)
            d = (now + datetime.timedelta(hours=6)).date().isoformat()
            if not store.trading_days(d, d):
                STATUS.update(ok=True, state='NO_SESSION_TODAY', trade_date=d); time.sleep(30); continue
            mt = os.path.getmtime(STITCHED)
            if hist is None or hist_for != d or mt != hist_mtime:
                hist, hist_last = load_history(d); hist_for, hist_mtime = d, mt
                log(f'day {d}: history through {hist_last}')
            STATUS.update(trade_date=d, history_last=hist_last)
            if hist_last != L.prev_trading_day(d):
                STATUS.update(ok=False, state='STALE_HISTORY', lastError=f'history ends {hist_last}, need {L.prev_trading_day(d)}')
                if last_min != 'stale':
                    day_status(conn, d, state='STALE_HISTORY', history_last=hist_last, last_error=STATUS['lastError']); last_min = 'stale'
                time.sleep(30); continue
            cur_min = (now - datetime.timedelta(seconds=SETTLE_S)).replace(second=0, microsecond=0)
            if cur_min == last_min:
                time.sleep(POLL_S); continue
            t0 = time.time()
            contract = L.contract_now_ro(d, 'NQ')
            upto_us = int(pd.Timestamp(cur_min).tz_convert('UTC').value // 1000)    # bars STARTING before the current minute = closed bars only (cv-118)
            tb = today_bars(d, upto_us, contract) if contract else None
            if tb is None or not len(tb):
                STATUS.update(ok=False, state='NO_TICKS', lastError=f'no bars for {contract}')
                day_status(conn, d, state='NO_TICKS', history_last=hist_last, contract=contract, last_error=STATUS['lastError'])
                last_min = cur_min; time.sleep(POLL_S); continue
            F = frame(hist, tb)
            T = todays_triggers(F, d)
            now_naive = now.replace(tzinfo=None, microsecond=0)
            ins = insert_events(conn, d, T, contract, now_naive)
            fil = fill_outcomes(conn, F, now_naive)
            if ins:
                log(f'{ins} new wake-up(s): ' + '; '.join(f"{r['part']} fired {to_naive_et(r['ns']) + pd.Timedelta(minutes=1)} dir {int(r['s'])} {r['origin']} z {r['z15']:+.2f} eff {r['eff']:.2f}" for r in T.tail(ins).to_dict('records')))
            STATUS.update(ok=True, state='OK', last_eval=now.strftime('%H:%M:%S'), eval_s=round(time.time() - t0, 2), events_today=len(T),
                          inserted=STATUS['inserted'] + ins, filled=STATUS['filled'] + fil, lastError=None)
            day_status(conn, d, state='OK', history_last=hist_last, contract=contract, minutes_evaluated=1, events=len(T), last_eval=now_naive)
            last_min = cur_min
        except Exception as e:
            STATUS.update(ok=False, state='ERROR', errors=STATUS['errors'] + 1, lastError=repr(e)[:300])
            log('ERROR', repr(e)[:300]); traceback.print_exc()
            try:
                conn.rollback()
            except Exception:
                import persist
                conn = persist.connect()
            time.sleep(10)
        time.sleep(POLL_S)


def replay(d, source='store'):
    """Parity, no DB writes. store: frame from stitched history only (d included) -> today's triggers vs the research trigger file for d.
    scid: today's bars from the .scid tail instead of stitched (bar parity + trigger parity vs store)."""
    import t5a_live as L   # first: it puts scripts/msm (store, sidecar) on the path
    import store
    H = pd.read_parquet(STITCHED)
    td = pd.to_datetime(H.trade_date)
    days = sorted(td[td <= pd.Timestamp(d)].unique())[-(HIST_DAYS + 1):]
    hist = H[td.isin(days[:-1])]
    st_today = H[td == pd.Timestamp(d)]
    Ts = todays_triggers(frame(hist, st_today), d)
    out = dict(d=d, store_triggers=[(str(to_naive_et(r.ns)), r.part, int(r.s), r.origin) for r in Ts.itertuples()])
    R = pd.concat([pd.read_parquet(os.path.join(QW.OUT, f)) for f in ('triggers_NQ.parquet', 'sealed_triggers_NQ.parquet') if os.path.exists(os.path.join(QW.OUT, f))])
    R = R[R.trade_date == pd.Timestamp(d)]
    if len(R):
        out['research_triggers'] = [(str(to_naive_et(r.ns)), r.part, int(r.s), r.origin) for r in R.itertuples()]
        out['store_matches_research'] = out['store_triggers'] == out['research_triggers']
    if source == 'scid':
        c = L.contract_now_ro(d, 'NQ')
        tb = today_bars(d, store.session_close_utc_us(d), c)
        a = DA.minutes_frame(st_today); b = DA.minutes_frame(tb)
        m = a.merge(b, on='ns', suffixes=('_st', '_sc'))
        out['bars'] = dict(stitched=len(a), scid=len(b), common=len(m), close_diff_max=float((m.close_st - m.close_sc).abs().max()) if len(m) else None)
        Tc = todays_triggers(frame(hist, tb), d)
        out['scid_triggers'] = [(str(to_naive_et(r.ns)), r.part, int(r.s), r.origin) for r in Tc.itertuples()]
        out['scid_matches_store'] = out['scid_triggers'] == out['store_triggers']
    print(json.dumps(out, indent=1, default=str))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=PORT)
    ap.add_argument('--replay')
    ap.add_argument('--source', default='store', choices=['store', 'scid'])
    a = ap.parse_args()
    if a.replay:
        return replay(a.replay, a.source)
    live(a.port)


if __name__ == '__main__':
    main()
