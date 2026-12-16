#!/usr/bin/env python3
"""LIVE READER for the gap-reversal Sim1 seat (registers rows 519 / 521; docs/GAP_REVERSAL_SIM1_DESIGN_20261214.md; prereg docs/AUTHORS_GAP_REVERSAL_PREREG_20261214.md sections 7 / 7a).

The rule is row 519's, NOT re-implemented (hr-022): authors_gap_reversal.gap_table / pct_cut (the gap against the prior same-contract close, |gap points| / ADR20 against the cut),
noise_band_momentum.features / adr20 (ADR20 = mean RTH 09:30-15:59 high-low range of the prior 20 sessions, the cash-hours flavour). At ~09:29:50 ET it reads the last tick of the ORDER
contract's .scid, builds one more grid row for today (open = that price), and decides: fire when |gap points| / ADR20 > the cut (T3) OR |gap| > 2% (T1). Side = against the gap.
History: the stitched store from 2026-10-01 on ONLY (noise_band_forward.load_window refuses anything earlier; the held-back months 2025-05-17..2026-09-30 are never read, prereg 7a).
THE CUT (prereg 7a): FROZEN at 1.1429 (|gap points| / ADR20) until 120 usable sessions from 2026-10-01 on exist, then row 519's trailing 95th percentile of the previous up to 250 sessions.
The event row carries cut_source 'frozen' | 'trailing'. The 2% rule needs no history.

Stages:
  fire [--contract NQH27] [--at 'YYYY-MM-DD HH:MM:SS'] [--dry]   one event row (printed as one JSON line; written to gap_reversal_events unless --dry or --at). Without --at the run waits for 09:29:50.
  dry  [same flags]                                              fire --dry: reads everything, writes nothing.
  selftest                                                       synthetic only (no real bars, no files, no DB).
Fail closed: any problem is a FLAT / STALE / NO_SESSION / ERROR row, never a trade. STALE = price older than 20 s, no tick file, store not current (BANDS_STALE), ADR20 not computable.
FLAT reasons: NO_TRIGGER, NO_PRIOR_SAME_CONTRACT (the contract changed since the prior close), HALF_DAY. NO_SESSION = not an NYSE session.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gap_reversal_live.py fire"""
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
import authors_gap_reversal as AG  # noqa: E402   row 519's frozen rule (gap_table, pct_cut, THR, PCT_*)
import noise_band_forward as NF    # noqa: E402   load_window(): the stitched store, refuses anything before 2026-10-01
import noise_band_live as NL       # noqa: E402   Calendar, normalise_contract, synth_prior (selftest)
import noise_band_momentum as NB   # noqa: E402   features / adr20 / grid constants
import oob_orb_live as OL          # noqa: E402   find_active_scid / _seek_scid / round_tick / db_connect: the audited .scid path

ET = ZoneInfo('America/New_York')
ROOT = 'NQ'
TICK = 0.25
HIST_FROM = '2026-10-01'            # the earliest bar this reader may read (prereg 7a; load_window asserts it)
FROZEN_CUT = 1.1429                 # |gap points| / ADR20 on the last research day (prereg 7a); used until PCT_MIN usable sessions from HIST_FROM exist
STOP_MULT = 0.75                    # seat safety stop = 0.75 x cash-hours ADR20 from the fill (design / row 521 section 7)
MAX_PRICE_AGE_SEC = 20              # fail closed: the last tick must be this fresh at the decision instant
DECIDE_SEC = 9 * 3600 + 29 * 60 + 50
OPEN_SEC = 9 * 3600 + 30 * 60   # 09:30:00 ET: a decision at or after this is STALE LATE_START
FIRE_HMS, EXIT_HMS = '09:30:00', '10:00:00'
ADR_FULL_PATH = os.path.join(REPO, 'scratch', 'calendar_vault', 'forward', 'adr20_next.json')   # the stat book's full-session ADR20 (printed beside the cash-hours one, 12-05 sizing memory)
EVENT_COLS = ['root', 'trade_date', 'contract', 'prior_contract', 'prior_close', 'live_price', 'price_age_s', 'gap', 'ratio', 'cut', 'cut_source', 'n_hist_sessions', 'adr20_cash', 'adr20_full',
              'rule_fired', 'side', 'reason', 'stop_points', 'fired_at', 'expires_at', 'why']


def _f(x, nd=4):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


# ------------------------------------------------------------------ live tick (the pre-open price: read_rth_1m_window only keeps RTH bars, so it cannot be used at 09:29:50)
def last_tick(path, up_to_et, n=4000):
    """(price, tick time ET) of the last real trade tick at or before up_to_et in the .scid, or (None, None). Reads one small block near the instant (hr-028)."""
    e_scid = int(up_to_et.astimezone(OL.UTC).timestamp() * 1_000_000) + OL.SCID_TO_UNIX_US
    with open(path, 'rb') as f:
        hdr = f.read(56)
        if len(hdr) < 56: return None, None
        hs = struct.unpack('<I', hdr[4:8])[0]; nr = (f.seek(0, 2) - hs) // OL.RECORD_SIZE
        if nr <= 0: return None, None
        i0 = max(0, OL._seek_scid(f, hs, nr, e_scid) - n)      # _seek_scid lands 200 records before the first tick at/after the instant; step back further for a thin tape
        f.seek(hs + i0 * OL.RECORD_SIZE); arr = np.fromfile(f, dtype=OL.SCID_DTYPE, count=n + 3000)
    if arr.size == 0: return None, None
    m = (arr['dt'] <= e_scid) & (arr['c'] > 0) & (arr['vol'] > 0)
    if not m.any(): return None, None
    r = arr[np.flatnonzero(m)[-1]]; px = float(r['c']); px = px / 100.0 if px > 100000.0 else px
    return px, datetime.datetime.fromtimestamp((int(r['dt']) - OL.SCID_TO_UNIX_US) / 1e6, tz=OL.UTC).astimezone(ET)


def read_adr_full(d):
    """The stat book's full-session ADR20 for NQ from the nightly file, only when based on a date before d and at most 4 days old; else None (informational, never gates)."""
    try:
        m = json.load(open(ADR_FULL_PATH))['markets'][ROOT]; b = datetime.date.fromisoformat(m['basedOn'])
        return float(m['adr20']) if b < d and (d - b).days <= 4 else None
    except (OSError, ValueError, KeyError, TypeError): return None


# ------------------------------------------------------------------ the decision (pure: no files, no clock)
def with_today(prior, d, price, contract):
    """The prior grid plus today's row: open = high = low = close = the live price at the 09:30 bar, full bar count so features() treats it as a usable day. Today's own range never enters
    ADR20 (adr20 shifts by one) and today's open feeds only today's gap; the bar is the live-realistic 'gap read on the 09:29 close' of row 521."""
    A = {k: np.full((1, NB.NB), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}
    for k in ('open', 'high', 'low', 'close'): A[k][0, 0] = price
    A['volume'][0, 0] = 1.0
    g = {k: np.vstack([prior[k], A[k]]) for k in A}
    g.update(days=prior['days'].append(pd.DatetimeIndex([pd.Timestamp(d)])), contract=np.append(prior['contract'], contract), nbars=np.append(prior['nbars'], NB.NB))
    return g


def decide_core(d, now_et, prior, price, last_et, live_contract, cal, adr_full=None):
    """The event dict for date d. prior = the normalised stitched grid (sessions before d, all from HIST_FROM); price / last_et = the last tick; live_contract = the normalised order contract."""
    ev = dict(root=ROOT, trade_date=str(d), contract=live_contract, prior_contract=None, prior_close=None, live_price=_f(price, 2), price_age_s=None, gap=None, ratio=None, cut=None,
              cut_source=None, n_hist_sessions=None, adr20_cash=None, adr20_full=adr_full, rule_fired=None, side='ERROR', reason=None, stop_points=None,
              fired_at=f'{d} {FIRE_HMS}', expires_at=f'{d} {EXIT_HMS}', why='')
    def out(side, reason, why): ev.update(side=side, reason=reason, why=why); return ev
    if not cal.available(): return out('ERROR', 'CALENDAR_UNAVAILABLE', 'pandas_market_calendars is not importable: the session type is unknown')
    if not cal.is_trading_day(d): return out('NO_SESSION', 'NOT_TRADING_DAY', f'{d} is not an NYSE session')
    cl = cal.close_min(d)
    if cl != 960: return out('FLAT', 'HALF_DAY', f'{d} closes at {cl // 60:02d}:{cl % 60:02d} ET (early-close day): no entry')
    if price is None or last_et is None: return out('STALE', 'NO_TICK', f'no {live_contract} trade tick found at or before the decision instant')
    age = (now_et - last_et).total_seconds(); ev['price_age_s'] = _f(age, 1)
    if not (0 <= age <= MAX_PRICE_AGE_SEC): return out('STALE', 'PRICE_STALE', f'last {live_contract} tick {last_et:%H:%M:%S} is {age:.0f} s old (limit {MAX_PRICE_AGE_SEC} s)')
    prev = cal.prev_trading_day(d); last_store = pd.Timestamp(prior['days'][-1]).date() if len(prior['days']) else None
    ev['prior_contract'] = str(prior['contract'][-1]) if len(prior['days']) else None
    if last_store != prev: return out('STALE', 'BANDS_STALE', f'stitched store ends {last_store}, the trading day before {d} is {prev}')
    g = with_today(prior, d, price, live_contract); F = NB.features(g); i = len(g['days']) - 1
    G = AG.gap_table(g); ev['prior_close'] = _f(G['pc'][i], 2)
    if bool(G['roll'][i]): return out('FLAT', 'NO_PRIOR_SAME_CONTRACT', f'the contract changed since the prior close ({ev["prior_contract"]} -> {live_contract}): no same-contract gap, no trade')
    if bool(G['stale'][i]) or not np.isfinite(G['gap'][i]): return out('STALE', 'BANDS_STALE', 'the prior grid row is more than 4 calendar days old or has no close')
    adr = NB.adr20(g, F)[i]
    if not (np.isfinite(adr) and adr > 0): return out('STALE', 'ADR_UNAVAILABLE', 'fewer than 15 usable prior sessions for ADR20')
    ok = np.flatnonzero(F['ok']); z, cut = AG.pct_cut(g, ok, adr_series(g, F))
    ev['n_hist_sessions'] = int(np.isfinite(z[ok[ok < i]]).sum())
    trailing = bool(np.isfinite(cut[i])); c = float(cut[i]) if trailing else FROZEN_CUT
    gap = float(G['gap'][i]); pts = abs(price - float(G['pc'][i])); ratio = pts / float(adr)
    t3, t1 = ratio > c, abs(gap) > AG.THR
    fired = 'BOTH' if (t3 and t1) else 'T3' if t3 else 'T1' if t1 else None
    stop = OL.round_tick(STOP_MULT * float(adr), TICK)
    ev.update(gap=_f(gap, 6), ratio=_f(ratio, 5), cut=_f(c, 5), cut_source='trailing' if trailing else 'frozen', adr20_cash=_f(adr, 2), rule_fired=fired, stop_points=stop)
    base = f'gap {price:.2f} vs prior close {float(G["pc"][i]):.2f} = {pts:+.2f} pts ({gap * 100:+.3f}%); ratio {ratio:.4f} vs cut {c:.4f} ({"trailing" if trailing else "frozen"}); ADR20 cash {adr:.2f}'
    if fired is None: return out('FLAT', 'NO_TRIGGER', base + '; neither the range-sized cut nor the 2% rule fired')
    side = 'SHORT' if gap > 0 else 'LONG'
    return out(side, None, f'{fired} fired: {base}; {side} 1 at 09:30:00, stop {stop:.2f} pts (0.75 x ADR20) from the fill, out 10:00:00')


def adr_series(g, F):
    """ADR20 per grid row (noise_band_momentum.adr20): the SAME function the paper log's T3 uses, so the live ratio and the cut's history agree."""
    return NB.adr20(g, F)


# ------------------------------------------------------------------ real data plumbing
def load_prior(d):
    """Sessions from HIST_FROM to the day before d (thin-front sessions dropped by load_window), contracts normalised. Raises AssertionError before HIST_FROM (the sealed months stay unread)."""
    a = pd.Timestamp(HIST_FROM); b = pd.Timestamp(d) - pd.Timedelta(days=1)
    g, _ = NF.load_window(ROOT, a, b); return NL.normalise_grid_contracts(g)


def persist(ev):
    """ONE row per (root, trade_date); never overwrites (ON CONFLICT DO NOTHING). Returns the id or None."""
    conn = OL.db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(f"INSERT INTO gap_reversal_events ({', '.join(EVENT_COLS)}, detected_at) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}, NOW()::timestamp) "
                        "ON CONFLICT (root, trade_date) DO NOTHING RETURNING id", [ev[c] for c in EVENT_COLS])
            r = cur.fetchone(); return r[0] if r else None
    finally:
        conn.close()


def cmd_fire(a):
    live = not a.at
    now = datetime.datetime.fromisoformat(a.at).replace(tzinfo=ET) if a.at else datetime.datetime.now(ET); d = now.date()
    if live:                                                    # the service starts this 09:29:00-09:29:40: wait for 09:29:50 so the price is the latest before the open
        wait = DECIDE_SEC - (now.hour * 3600 + now.minute * 60 + now.second)
        if 0 < wait <= 60: time.sleep(wait); now = datetime.datetime.now(ET)
    late = live and (now.hour * 3600 + now.minute * 60 + now.second) >= OPEN_SEC   # review 2026-12-14: never decide off a tick from the open itself
    cal = NL.Calendar(); code, path = OL.find_active_scid(ROOT, d, scid_dir=a.scid_dir, contract_override=a.contract)
    live_norm = NL.normalise_contract(code, d.year) if code else None
    try:
        prior = load_prior(d); px, last_et = last_tick(path, now) if path else (None, None)
        ev = decide_core(d, now, prior, px, last_et, live_norm or code, cal, read_adr_full(d))
        if not path: ev.update(side='STALE', reason='NO_SCID', why=f'no {ROOT} .scid found for {d}')
        if late: ev.update(side='STALE', reason='LATE_START', why=f'reader reached its decision at {now:%H:%M:%S} ET, at or after the 09:30:00 open')
    except Exception as e:   # review 2026-12-14: any failure must land as an ERROR event row, never silently nothing
        ev = dict(root=ROOT, trade_date=str(d), side='ERROR', reason='READER_ERROR', why=f'{type(e).__name__}: {str(e)[:200]}', fired_at=f'{d} {FIRE_HMS}', expires_at=f'{d} {EXIT_HMS}')
        for c in EVENT_COLS: ev.setdefault(c, None)
    ev['id'] = persist(ev) if (not a.dry and live) else None   # --at (a replay instant) and --dry never write
    print(json.dumps(ev, default=str))


# ------------------------------------------------------------------ selftest (synthetic only)
def selftest():
    global FROZEN_CUT
    import tempfile
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    def mk(nd, seed=7):
        prior, last_px = NL.synth_prior(nd, seed=seed); nc = NL.normalise_grid_contracts(prior)
        d = (pd.Timestamp(prior['days'][-1]) + pd.offsets.BDay(1)).date(); return nc, last_px, d, pd.Timestamp(nc['days'][-1]).date()
    def run(nc, d, prev, px, age=5.0, code='NQZ26', cal=None, last_none=False):
        now = datetime.datetime.combine(d, datetime.time(9, 29, 50), tzinfo=ET); last = None if last_none else now - datetime.timedelta(seconds=age)
        return decide_core(d, now, nc, None if last_none else px, last, code, cal or NL.FakeCal(prev), 880.0)
    nc, lp, d, prev = mk(40)
    adr_hand = float(np.mean([np.nanmax(nc['high'][r]) - np.nanmin(nc['low'][r]) for r in range(len(nc['days']) - 20, len(nc['days']))]))
    # ---- 1. sides and the two phases of the cut
    big = run(nc, d, prev, lp + 6 * adr_hand); small = run(nc, d, prev, lp + 6.0); dn = run(nc, d, prev, lp - 6 * adr_hand)
    chk('ADR20 = mean 09:30-15:59 range of the prior 20 sessions (by hand), today\'s own row excluded', abs(big['adr20_cash'] - round(adr_hand, 2)) < 0.011)
    chk('gap up far above the cut -> SHORT; gap down -> LONG; a 6 point gap -> FLAT NO_TRIGGER', big['side'] == 'SHORT' and dn['side'] == 'LONG' and small['side'] == 'FLAT' and small['reason'] == 'NO_TRIGGER')
    chk('short history (40 sessions < 120 usable): cut is FROZEN at 1.1429 and the event says so', big['cut_source'] == 'frozen' and big['cut'] == FROZEN_CUT and big['n_hist_sessions'] < AG.PCT_MIN)
    chk('stop = 0.75 x cash-hours ADR20 rounded to the tick (0.25), carried in points', abs(big['stop_points'] - OL.round_tick(0.75 * big['adr20_cash'], 0.25)) <= 0.25 and (big['stop_points'] * 4) % 1 == 0)
    just_in, just_out = run(nc, d, prev, lp + 1.20 * adr_hand), run(nc, d, prev, lp + 1.10 * adr_hand)
    chk('the frozen cut is strict: ratio 1.20 fires T3, ratio 1.10 does not', just_in['rule_fired'] == 'T3' and just_in['side'] == 'SHORT' and just_out['side'] == 'FLAT')
    chk('event carries every column the table needs, and no outcome / P&L field', set(EVENT_COLS) <= set(big) and not any(k in big for k in ('pnl', 'pts', 'profit', 'exit_price')))
    nt, lt, dt_, pt = mk(150, seed=9)
    tr = run(nt, dt_, pt, lt + 6 * adr_hand)
    gtmp = with_today(nt, dt_, lt + 6 * adr_hand, 'NQZ26'); Ft = NB.features(gtmp); At = NB.adr20(gtmp, Ft); okt = np.flatnonzero(Ft['ok']); Gt = AG.gap_table(gtmp)
    zz = np.abs(Gt['open'] - Gt['pc']) / At; zprior = pd.Series(zz[okt[okt < len(gtmp['days']) - 1]]).dropna().tail(250); want_cut = float(np.quantile(zprior.to_numpy(), 0.95))
    chk('150 sessions (>= 120 usable): cut is TRAILING = the 95th percentile of the previous up to 250 ratios, computed independently', tr['cut_source'] == 'trailing' and abs(tr['cut'] - round(want_cut, 5)) < 1e-4 and tr['n_hist_sessions'] >= AG.PCT_MIN)
    chk('trailing phase: the frozen constant is not used (cut differs from 1.1429)', tr['cut'] != FROZEN_CUT)
    # ---- 2. the 2% rule alone, the range cut alone, both
    keep = FROZEN_CUT
    try:
        FROZEN_CUT = 1e9
        t1 = run(nc, d, prev, lp * 1.025); chk('T1 alone (cut disabled, gap +2.5%): fires, rule_fired T1, SHORT', t1['rule_fired'] == 'T1' and t1['side'] == 'SHORT')
        t1n = run(nc, d, prev, lp * 0.99); chk('T1 alone: a 1% gap does not fire (strictly > 2%)', t1n['side'] == 'FLAT')
        t1e = run(nc, d, prev, lp * 0.975); chk('T1 alone: gap down 2.5% -> LONG', t1e['side'] == 'LONG' and t1e['rule_fired'] == 'T1')
    finally: FROZEN_CUT = keep
    t3 = run(nc, d, prev, lp + 2 * adr_hand); chk('T3 alone (ratio 2.0, gap well under 2%): rule_fired T3', t3['rule_fired'] == 'T3' and abs(t3['gap']) < 0.02)
    bo = run(nc, d, prev, lp * 1.03); chk('both rules (gap +3%): rule_fired BOTH', bo['rule_fired'] == 'BOTH' and bo['side'] == 'SHORT')
    # ---- 3. fail closed
    chk('price 25 s old -> STALE PRICE_STALE, no side', run(nc, d, prev, lp + 90, age=25)['reason'] == 'PRICE_STALE' and run(nc, d, prev, lp + 90, age=25)['side'] == 'STALE')
    chk('price exactly 20 s old still passes; a tick in the FUTURE (-1 s) is STALE', run(nc, d, prev, lp + 90, age=20)['side'] != 'STALE' and run(nc, d, prev, lp + 90, age=-1)['side'] == 'STALE')
    chk('no tick at all -> STALE NO_TICK', run(nc, d, prev, lp, last_none=True)['reason'] == 'NO_TICK')
    r = run(nc, d, prev, lp + 90, code='NQH27'); chk('contract changed since the prior close -> FLAT NO_PRIOR_SAME_CONTRACT (no trade)', r['side'] == 'FLAT' and r['reason'] == 'NO_PRIOR_SAME_CONTRACT')
    r = run(nc, d, prev - datetime.timedelta(days=3), lp + 90); chk('store not current (ends before the previous session) -> STALE BANDS_STALE', r['side'] == 'STALE' and r['reason'] == 'BANDS_STALE')
    chk('holiday / weekend -> NO_SESSION', run(nc, d, prev, lp + 90, cal=NL.FakeCal(prev, trading=False))['side'] == 'NO_SESSION')
    chk('half day (closes 13:00) -> FLAT HALF_DAY', run(nc, d, prev, lp + 90, cal=NL.FakeCal(prev, close=780))['reason'] == 'HALF_DAY')
    chk('calendar library missing -> ERROR (never a trade)', run(nc, d, prev, lp + 90, cal=NL.FakeCal(prev, avail=False))['side'] == 'ERROR')
    n10, l10, d10, p10 = mk(12); chk('only 12 sessions (ADR20 needs 15) -> STALE ADR_UNAVAILABLE', run(n10, d10, p10, l10 + 90)['reason'] == 'ADR_UNAVAILABLE')
    chk('fired_at 09:30:00 and expires_at 10:00:00 of the trade date', big['fired_at'] == f'{d} 09:30:00' and big['expires_at'] == f'{d} 10:00:00')
    # ---- 4. sealed months and the tick reader
    try: NF.load_window(ROOT, '2026-09-30', '2026-10-05'); sealed = False
    except AssertionError: sealed = True
    chk('the loader refuses a window that starts before 2026-10-01 (held-back months stay unread); HIST_FROM is 2026-10-01', sealed and HIST_FROM == '2026-10-01')
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, 'NQZ26.scid'); t0 = datetime.datetime(2026, 12, 14, 9, 29, 0, tzinfo=ET)
        recs = np.zeros(6, dtype=OL.SCID_DTYPE)
        for j, (sec, px, vol) in enumerate([(0, 100.0, 1), (30, 101.0, 2), (44, 102.5, 3), (46, 103.0, 0), (49, 104.0, 1), (55, 999.0, 1)]):
            recs[j]['dt'] = int((t0 + datetime.timedelta(seconds=sec)).astimezone(OL.UTC).timestamp() * 1_000_000) + OL.SCID_TO_UNIX_US; recs[j]['c'] = px; recs[j]['vol'] = vol
        hdr = bytearray(56); hdr[0:4] = b'SCID'; hdr[4:8] = struct.pack('<I', 56); open(p, 'wb').write(bytes(hdr) + recs.tobytes())
        px, le = last_tick(p, t0 + datetime.timedelta(seconds=50)); px2, le2 = last_tick(p, t0 + datetime.timedelta(seconds=45)); px3, _ = last_tick(p, t0 - datetime.timedelta(seconds=10))
        chk('last_tick: last real trade at or before the instant (49 s -> 104.0), skips zero-volume ticks and later ones', px == 104.0 and (le - t0).total_seconds() == 49 and px2 == 102.5 and px3 is None)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


def main():
    p = argparse.ArgumentParser(); p.add_argument('stage', choices=['selftest', 'dry', 'fire'])
    p.add_argument('--at'); p.add_argument('--dry', action='store_true'); p.add_argument('--contract'); p.add_argument('--scid-dir', default=OL.DEFAULT_SCID_DIR)
    a = p.parse_args()
    if a.stage == 'dry': a.dry = True
    {'selftest': selftest, 'dry': lambda: cmd_fire(a), 'fire': lambda: cmd_fire(a)}[a.stage]()


if __name__ == '__main__':
    main()
