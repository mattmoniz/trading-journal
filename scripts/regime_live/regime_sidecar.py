#!/usr/bin/env python3
"""Live regime sidecar for the L1 Sim1 gate (docs/L1_EXPANSION_FADE_GATE_DESIGN_20261127.md).

GET /regime?fired_at=YYYY-MM-DD HH:MM:SS[.ffffff]&session=RTH|GLOBEX
  -> the causal va_ib regime at the fire, computed by the ONE shared function
     scripts/fire_sim/va_ib_regime.compute_causal_va_ib (hr-022) on NQ 1-min bars with ts < floor(fired_at) (cv-118)
     and the strictly prior session's value area (developing_value_log).
  'fresh' is true only when the bar of the minute before the fire is present (ingestion lag, cv-011: we wait up to
  WAIT_FOR_BAR_S for it); the Node gate fails OPEN on fresh=false.
GET /health -> {"ok": true}
Read-only: SELECTs only, places no orders, writes nothing.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import warnings

import pandas as pd

warnings.filterwarnings("ignore", message="pandas only supports SQLAlchemy")

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
import va_ib_regime as V  # noqa: E402

WAIT_FOR_BAR_S = 2.0
STARTED = dt.datetime.now().isoformat(timespec='seconds')


def _env():
    out = {}
    with open(os.path.join(ROOT, '.env'), encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _connect():
    import psycopg2
    e = _env()
    return psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)),
                            dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'],
                            connect_timeout=3, options='-c statement_timeout=3000')   # Opus review should-fix


def eff_session_date(ts):
    """CME session date of a naive-ET timestamp (same rule as va_ib_regime.annotate_bars_eff_day)."""
    hm = ts.hour * 60 + ts.minute
    dow = ts.weekday()
    if hm >= 1080:
        shift = 3 if dow == 4 else 1
    else:
        shift = 1 if dow == 6 else (2 if dow == 5 else 0)
    return (ts + dt.timedelta(days=shift)).date().isoformat()


def regime_at(conn, fired_at, session):
    t = pd.Timestamp(fired_at).to_pydatetime().replace(tzinfo=None)
    t_cut = t.replace(second=0, microsecond=0)
    need_bar = t_cut - dt.timedelta(minutes=1)          # bars are stamped at their START (cv-118)
    eff_d = eff_session_date(t)
    lo = t_cut - dt.timedelta(days=4)
    deadline = time.monotonic() + WAIT_FOR_BAR_S
    while True:
        bars = pd.read_sql(
            "SELECT ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close, "
            "COALESCE(volume, 0)::float AS vol FROM price_bars_primary "
            "WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts",
            conn, params=(lo, t_cut))
        last = pd.Timestamp(bars['ts'].iloc[-1]).to_pydatetime() if len(bars) else None
        if (last is not None and last >= need_bar) or time.monotonic() >= deadline:
            break
        time.sleep(0.25)
    fresh = last is not None and last >= need_bar
    if len(bars) == 0:
        return {'ok': True, 'fresh': False, 'regime': 'MISSING', 'sub': 'MISSING', 'eff_d': eff_d, 'error': 'no bars'}
    by_day = V.bars_dict_by_eff_day(V.annotate_bars_eff_day(bars))
    va = pd.read_sql(
        "SELECT trade_date::text AS trade_date, poc::float AS poc, vah::float AS vah, val::float AS val, "
        "session_high::float AS session_high, session_low::float AS session_low, session_close::float AS session_close "
        "FROM developing_value_log WHERE trade_date < %s::date AND trade_date >= %s::date - 10 ORDER BY trade_date",
        conn, params=(eff_d, eff_d))
    va_map = V.va_map_from_df(va)
    dates = sorted(va_map.keys())
    pva = V.get_prior_va(va_map, dates, eff_d)
    t_cut_sec = int(pd.Timestamp(t_cut).tz_localize(V.ET, ambiguous=True, nonexistent='shift_forward').timestamp())
    reg, sub, meta = V.compute_causal_va_ib(by_day.get(eff_d), pva, t_cut_sec, 'RTH' if session == 'RTH' else 'GLOBEX')
    ed = 1 if sub == 'EXPANSION_UP' else (-1 if sub == 'EXPANSION_DN' else 0)
    # J162 should-fix (2026-11-29): a late 16:05 developing_value_log job must not silently gate against a two-session-old
    # value area. The prior VA must be the latest earlier session that has RTH bars in this window; otherwise fresh=false
    # (the Node gates then FAIL OPEN with their alarm).
    va_stale = False
    prior_rth = [d for d, b in by_day.items()
                 if d < eff_d and b is not None and bool(((b['et_min'] >= 570) & (b['et_min'] < 960)).any())]
    if prior_rth and pva is not None and dates and dates[-1] < max(prior_rth):
        va_stale = True
    return {'ok': True, 'fresh': bool(fresh) and reg != 'MISSING' and not va_stale, 'va_stale': va_stale, 'regime': reg, 'sub': sub, 'exp_dir': ed,
            'consec_above': int(meta.get('consec_above', 0) or 0), 'consec_below': int(meta.get('consec_below', 0) or 0),
            'eff_d': eff_d, 'prior_va_date': dates[-1] if dates else None, 'last_bar_ts': str(last) if last is not None else None}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/health':
            return self._send(200, {'ok': True, 'service': 'regime_live', 'started': STARTED})
        if u.path != '/regime':
            return self._send(404, {'ok': False, 'error': 'not found'})
        q = parse_qs(u.query)
        fired_at = (q.get('fired_at') or [None])[0]
        session = (q.get('session') or ['RTH'])[0].upper()
        if not fired_at or session not in ('RTH', 'GLOBEX'):
            return self._send(400, {'ok': False, 'error': 'need fired_at and session=RTH|GLOBEX'})
        try:
            conn = _connect()
            try:
                return self._send(200, regime_at(conn, fired_at, session))
            finally:
                conn.close()
        except Exception as e:  # noqa: BLE001 -- the Node gate fails open on ok=false
            traceback.print_exc()
            return self._send(200, {'ok': False, 'error': f'{type(e).__name__}: {e}'[:300]})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8907)
    ap.add_argument('--once', help='print the regime for "FIRED_AT|SESSION" and exit (parity tests)')
    a = ap.parse_args()
    if a.once:
        fired_at, session = a.once.split('|')
        conn = _connect()
        try:
            print(json.dumps(regime_at(conn, fired_at, session)))
        finally:
            conn.close()
        return
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    print(f'[regime_live] listening on 127.0.0.1:{a.port}', flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
