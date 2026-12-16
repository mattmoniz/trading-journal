#!/usr/bin/env python3
"""LIVE READER for the noise-band trend rule on Sim1 (docs/NOISE_BAND_SIM1_DESIGN_20261213.md; rule = row 500, docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md).
NOTHING is re-implemented here (hr-022): the band, VWAP, ADR20 and the state machine are noise_band_momentum.features() / walk() / adr20(), called UNCHANGED on a grid whose
earlier days come from the nightly stitched store (noise_band_forward.load_window) and whose LAST day is today's regular-hours 1-minute bars read from Sierra's .scid through
the audited oob_orb_live helpers (find_active_scid / read_rth_1m_window), exactly as expiry_week_live.py does.

Stages:
  decide   --root NQ --at HH:MM [--date YYYY-MM-DD] [--state flat|long|short] [--now 'YYYY-MM-DD HH:MM:SS'] [--write-json PATH]
           ONE json line: the position the PUBLISHED rule holds after the check at HH:MM (target_position -1 / 0 / +1, the transition at this check, price, bands, VWAP, open, ADR20,
           bars read, tick age, status). With --state the SEAT's own position before the check (from stored rows; a price stop-out leaves it flat while the published rule
           may still hold) is stepped through the same walk() (seat_target, seat_transition).
  replay   --root NQ --date D     every check of a completed day from the .scid bars: each transition (time, side, action); no prices, no profit.
  parity   --root NQ [--from 2026-11-16 --to 2026-12-11]   replay transitions == noise_band_momentum.trades() on the stitched store alone; counts and mismatching times only.
  selftest synthetic only (no real bars, no files).
Fail closed: any status other than OK means target_position null (and seat_target null).
  BAD_AT, NOT_TRADING_DAY, SHORT_SESSION, CALENDAR_UNAVAILABLE, NO_SCID, BANDS_STALE (stitched store's last session is not the trading day before the date), OPEN_MISSING (no
  09:30 bar), TOO_EARLY (live, before the check minute + 3 s), STALE (live: no tick within 120 s, or the bar that STARTS at T-1 min is missing), NO_BAND (fewer than 14 full prior sessions),
  BAD_STATE.
Causality (cv-118): the price at check T is the close of the bar that STARTS at T-1 minute; only bars that start BEFORE T are put on the grid, so nothing at or after T can move the result.
Contracts: the stitched store and the .scid file name contracts alike (NQZ26) but the app's bars may sit on NQZ26 while orders go to MNQH27; names are normalised (micro prefix, '.CME' /
'-CME' suffix, 1-digit year) and the gap term (max / min of the open and yesterday's close) is used only when yesterday's contract equals today's, else NO gap term (the rule).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_live.py <stage> ..."""
import argparse
import datetime
import json
import os
import re
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import noise_band_momentum as NB  # noqa: E402   the frozen rule (hash recorded by the paper log; never edited)
import noise_band_forward as NF   # noqa: E402   load_window(): the stitched store as the grid
import oob_orb_live as OL         # noqa: E402   find_active_scid / read_rth_1m_window / round_tick: the audited .scid path

ET = ZoneInfo('America/New_York')
CHECKS, M0, NBARS = NB.CHECKS, NB.M0, NB.NB
TICKS = {'NQ': 0.25, 'ES': 0.25}
N_PRIOR = 25                       # sessions before the date taken from the stitched store (14 usable needed for the band, 15 of 20 for ADR20)
MAX_TICK_AGE_SEC = 120
DECIDE_GRACE_SEC = 3               # the T-1 bar is complete 3 s after the check minute (oob_orb_live COMPLETE_GRACE_SEC)
WAIT_MAX_SEC = 60                  # a live run started a little early waits for the grace; longer than this = TOO_EARLY
FIRST_STORE_DAY = '2026-10-01'     # noise_band_forward.load_window refuses anything earlier
STATES = {'flat': 0, 'long': 1, 'short': -1}
SIDE_NAME = {1: 'long', -1: 'short', 0: 'flat'}
_MON = '[FGHJKMNQUVXZ]'


# ------------------------------------------------------------------ contract names
def normalise_contract(name, year_hint=None):
    """'NQZ26.scid' / 'NQZ26-CME' / 'MNQZ26' / 'NQZ6.CME' -> 'NQZ26' (root + month + 2-digit year); None when unrecognised. A 1-digit year needs year_hint (the trading date's year):
    the year closest to it that ends in that digit (Sierra 1-digit names collide across decades, cv-133)."""
    if not name: return None
    s = os.path.basename(str(name)).upper()
    if s.endswith('.SCID'): s = s[:-5]
    m = re.match(rf'^M?(NQ|ES)({_MON})(\d{{1,2}})(?:[.\-_ ].*)?$', s)
    if not m: return None
    root, mon, yy = m.groups()
    if len(yy) == 2: return f'{root}{mon}{yy}'
    if year_hint is None: return None
    y = min((y for y in range(year_hint - 5, year_hint + 5) if y % 10 == int(yy)), key=lambda y: abs(y - year_hint))
    return f'{root}{mon}{y % 100:02d}'


def same_contract(a, b):
    """True only when both names normalise and agree (unknown = treated as different: no gap term, the safe side of the rule)."""
    return a is not None and b is not None and a == b


# ------------------------------------------------------------------ calendar (NYSE sessions, as scripts/msm/store.py trading_days)
class Calendar:
    """prev_trading_day(d) and close_min(d) (minutes since midnight ET of the session close; 960 = a full day). A missing library gives None (fail closed)."""
    def __init__(self):
        try:
            import pandas_market_calendars as pmc
            self.cal = pmc.get_calendar('NYSE')
        except Exception:  # noqa: BLE001
            self.cal = None

    def available(self): return self.cal is not None

    def sessions(self, a, b):
        return [x.date() for x in self.cal.schedule(start_date=a, end_date=b).index]

    def is_trading_day(self, d): return d in self.sessions(d, d)

    def prev_trading_day(self, d):
        s = self.sessions(d - datetime.timedelta(days=12), d - datetime.timedelta(days=1)); return s[-1] if s else None

    def close_min(self, d):
        sch = self.cal.schedule(start_date=d, end_date=d)
        if not len(sch): return None
        c = sch.iloc[0]['market_close'].tz_convert(ET); return c.hour * 60 + c.minute


# ------------------------------------------------------------------ grid assembly
def tail_grid(g, n):
    return {k: (v[-n:] if hasattr(v, '__len__') and not isinstance(v, str) else v) for k, v in g.items()}


def normalise_grid_contracts(g):
    """Stitched contract names -> normalised; an unrecognised name gets a unique label so it never compares equal to a neighbour."""
    con = np.array([normalise_contract(c, int(pd.Timestamp(d).year)) or f'UNK{i}' for i, (c, d) in enumerate(zip(g['contract'], g['days']))], dtype=object)
    return dict(g, contract=con)


def append_live_day(g, d, bars, last_min, live_contract, tick):
    """The grid with ONE more day: `bars` {minute of day: [o, h, l, c, v]} restricted to bars that START before `last_min` (exclusive). The day's nbars is set to the FULL count (NBARS) so
    features() computes a band for it (it only does for sessions with nbars >= 380); that band uses PRIOR days only (sigma = the 14 days before; the open and yesterday's close), so the
    partial day's own bars cannot feed it. Returns (grid, number of bars put on the grid)."""
    A = {k: np.full((1, NBARS), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}; n = 0
    for m, (o, h, lo, c, v) in bars.items():
        if M0 <= m < M0 + NBARS and m < last_min:
            i = m - M0; n += 1
            A['open'][0, i], A['high'][0, i], A['low'][0, i], A['close'][0, i], A['volume'][0, i] = [OL.round_tick(x, tick) for x in (o, h, lo, c)] + [float(v)]
    out = {k: np.vstack([g[k], A[k]]) for k in A}
    out.update(days=g['days'].append(pd.DatetimeIndex([pd.Timestamp(d)])), contract=np.append(g['contract'], live_contract if live_contract else f'UNKlive'),
               nbars=np.append(g['nbars'], NBARS))
    return out, n


# ------------------------------------------------------------------ rule readings (all through the frozen functions)
def pos_after(trades, k):
    """The position held right AFTER check index k, from walk()'s trade list [(side, entry check, entry px, exit check or -1 = the close, exit px, reason)]. The state machine is causal,
    so a walk() that ran to the close (forward-filling the later checks from the last known close) gives the same state at k as a walk truncated at k."""
    for side, ek, _, xk, _, _ in trades:
        if ek <= k and (xk == -1 or xk > k): return int(side)
    return 0


def action_of(before, after):
    if before == after: return 'hold'
    if before == 0: return 'enter'
    if after == 0: return 'exit'
    return 'reverse'


def forced_state_F(F, d, k, state):
    """A one-session F whose walk() is in `state` right before check k (and sees the day's REAL inputs at check k and after). The prefix checks are made inert: flat = bands out of reach;
    long = enter at check 0 and hold (price above UB and VWAP, above LB); short = the mirror. So the seat's own position (a price stop leaves it flat while the published rule may
    still hold) is stepped by walk() itself, not by a copy of its transition table. k == 0 admits only flat."""
    keys = ('price', 'ex', 'UB', 'LB', 'vwap')
    G = {key: np.array(F[key][d:d + 1], dtype=float) for key in keys}; G['final'] = np.array(F['final'][d:d + 1], dtype=float)
    if k > 0:
        if state == 0: pre = dict(price=1.0, ex=1.0, UB=1e12, LB=-1e12, vwap=0.0)
        elif state == 1: pre = dict(price=1.0, ex=1.0, UB=0.0, LB=-1e12, vwap=0.0)
        else: pre = dict(price=1.0, ex=1.0, UB=1e12, LB=1e12, vwap=1e12)
        for key in keys: G[key][0, :k] = pre[key]
    return G


def seat_step(F, d, k, state):
    """(seat position after check k, action) for a seat holding `state` before check k, by walk() on the forced-state session."""
    if k == 0 and state != 0: raise ValueError('a seat cannot hold a position before the first check')
    G = forced_state_F(F, d, k, state); tr = walk_safe(G); after = pos_after(tr, k); return after, action_of(state, after)


def walk_safe(G):
    return NB.walk(G, 0)


def published_reading(F, d, k):
    """(position after check k, position before it, action) of the published rule on day row d."""
    tr = NB.walk(F, d); before = pos_after(tr, k - 1) if k > 0 else 0; after = pos_after(tr, k); return after, before, action_of(before, after)


def _f(x, nd=2):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def _empty(root, d, at, status, why, **kw):
    r = dict(date=str(d), at=at, root=root, contract=None, scid_file=None, prior_contract=None, gap_term=None, target_position=None, transition=None, price=None, upper=None, lower=None,
             vwap=None, open=None, adr20=None, n_bars=None, last_tick_age_s=None, status=status, why=why, prior_position=None, seat_state=None, seat_target=None, seat_transition=None)
    r.update(kw); return r


# ------------------------------------------------------------------ the decision
def hhmm(m): return f'{m // 60:02d}:{m % 60:02d}'


def decide_core(root, d, at_min, prior, bars, scid_code, now_et, last_et, live, cal, state=None, scid_file=None):
    """Pure (no files, no clock): the reading at check `at_min` for date d. prior = the normalised stitched grid (days before d, the last N_PRIOR); bars = {minute: [o,h,l,c,v]} of d's regular
    hours from the .scid; live=False skips the tick-age and the T-1-bar checks (a completed day: the bar is forward-filled exactly as the stitched store does). state = the seat's own position
    before this check ('flat' / 'long' / 'short') or None."""
    at = hhmm(at_min); tick = TICKS[root]
    if at_min not in CHECKS: return _empty(root, d, at, 'BAD_AT', f'{at} is not a check (10:00, 10:30 ... 15:30)')
    k = CHECKS.index(at_min)
    if state is not None and state not in STATES: return _empty(root, d, at, 'BAD_STATE', f'seat state {state!r} is not flat / long / short')
    if not cal.available(): return _empty(root, d, at, 'CALENDAR_UNAVAILABLE', 'pandas_market_calendars is not importable: the session type is unknown')
    if not cal.is_trading_day(d): return _empty(root, d, at, 'NOT_TRADING_DAY', f'{d} is not an NYSE session')
    cl = cal.close_min(d)
    if cl != 960: return _empty(root, d, at, 'SHORT_SESSION', f'{d} closes at {hhmm(cl) if cl else "?"} ET: the rule is for full sessions')
    live_norm = normalise_contract(scid_code, d.year)
    if scid_code is None or not bars: return _empty(root, d, at, 'NO_SCID', f'no {root} .scid with regular-hours ticks on {d}')
    prev = cal.prev_trading_day(d); last_store = pd.Timestamp(prior['days'][-1]).date() if len(prior['days']) else None
    base = dict(contract=scid_code, scid_file=scid_file, prior_contract=str(prior['contract'][-1]) if len(prior['days']) else None)
    if last_store != prev: return _empty(root, d, at, 'BANDS_STALE', f'stitched store ends {last_store}, the trading day before {d} is {prev}', **base)
    if M0 not in bars: return _empty(root, d, at, 'OPEN_MISSING', f'no 09:30 bar in {scid_code} on {d}', **base)
    if live:
        sec = now_et.hour * 3600 + now_et.minute * 60 + now_et.second
        if now_et.date() == d and sec < at_min * 60 + DECIDE_GRACE_SEC: return _empty(root, d, at, 'TOO_EARLY', f'before {at}:{DECIDE_GRACE_SEC:02d} ET the bar that starts {hhmm(at_min - 1)} is not complete', **base)
        age = None if last_et is None else (now_et - last_et).total_seconds()
        if age is None or age > MAX_TICK_AGE_SEC: return _empty(root, d, at, 'STALE', f'last {scid_code} tick {last_et} is more than {MAX_TICK_AGE_SEC}s old', last_tick_age_s=_f(age, 1), **base)
        if (at_min - 1) not in bars: return _empty(root, d, at, 'STALE', f'no bar that starts {hhmm(at_min - 1)} in {scid_code}: a live order is not decided on a forward-filled close', last_tick_age_s=_f(age, 1), **base)
    else: age = None
    g, nb = append_live_day(prior, d, bars, at_min, live_norm, tick)
    F = NB.features(g); i = len(g['days']) - 1
    gap = same_contract(live_norm, str(prior['contract'][-1])) if len(prior['days']) else False
    if not bool(F['ok'][i]): return _empty(root, d, at, 'NO_BAND', f'fewer than {NB.N_LOOK} full prior sessions with a band input (sessions on the grid {i})', n_bars=nb, **base)
    pub, pre, act = published_reading(F, i, k)
    out = dict(date=str(d), at=at, root=root, contract=scid_code, scid_file=scid_file, prior_contract=base['prior_contract'], gap_term=bool(gap),
               target_position=int(pub), transition=act if act != 'hold' else None, price=_f(F['price'][i, k]), upper=_f(F['UB'][i, k]), lower=_f(F['LB'][i, k]), vwap=_f(F['vwap'][i, k]),
               open=_f(F['open0'][i]), adr20=_f(NB.adr20(g, F)[i]), adr20_basis='RTH 09:30-15:59 range, mean of the prior 20 full sessions (noise_band_momentum.adr20); NOT the stat book full-session ADR20', n_bars=int(nb), last_tick_age_s=_f(age, 1), status='OK', why='', prior_position=int(pre),
               seat_state=state, seat_target=None, seat_transition=None)
    if state is not None:
        try:
            st, sa = seat_step(F, i, k, STATES[state]); out.update(seat_target=int(st), seat_transition=sa if sa != 'hold' else None)
        except ValueError as e:
            return _empty(root, d, at, 'BAD_STATE', str(e), **base)
    return out


# ------------------------------------------------------------------ real data plumbing
def load_prior(root, d):
    """The N_PRIOR sessions before d from the stitched store (thin-front sessions dropped by load_window), contracts normalised."""
    a = max(pd.Timestamp(d) - pd.Timedelta(days=60), pd.Timestamp(FIRST_STORE_DAY)); b = pd.Timestamp(d) - pd.Timedelta(days=1)
    g, _ = NF.load_window(root, a, b); return normalise_grid_contracts(tail_grid(g, N_PRIOR))


def read_live(root, d, now_et, scid_dir, contract=None, live=True):
    """(code, file, bars of d, last tick ET). live: read ticks up to now; else the whole day."""
    code, path = OL.find_active_scid(root, d, scid_dir=scid_dir, contract_override=contract)
    if not path: return None, None, {}, None
    bars, last_et, _ = OL.read_rth_1m_window(path, d, lookback_days=0, up_to_et=now_et if live else None)
    return code, os.path.basename(path), bars.get(d, {}), last_et


def cmd_decide(a):
    cal = Calendar(); now = datetime.datetime.fromisoformat(a.now).replace(tzinfo=ET) if a.now else datetime.datetime.now(ET)
    d = datetime.date.fromisoformat(a.date) if a.date else now.date(); h, m = a.at.split(':'); at_min = int(h) * 60 + int(m)
    live = (d == now.date()) and (now.hour * 3600 + now.minute * 60 + now.second) < 16 * 3600 + 300
    if live and not a.now:                                  # a service starts this a little before the check minute + 3 s: wait for the bar to complete
        wait = at_min * 60 + DECIDE_GRACE_SEC - (now.hour * 3600 + now.minute * 60 + now.second)
        if 0 < wait <= WAIT_MAX_SEC: time.sleep(wait); now = datetime.datetime.now(ET)
    try: prior = load_prior(a.root, d)
    except (AssertionError, OSError, ValueError) as e:
        out = _empty(a.root, d, a.at, 'BANDS_STALE', f'stitched store unreadable for {d}: {str(e)[:120]}'); print(json.dumps(out)); return
    code, fname, bars, last_et = read_live(a.root, d, now, a.scid_dir, a.contract, live=live)
    out = decide_core(a.root, d, at_min, prior, bars, code, now, last_et, live, cal, a.state, fname)
    line = json.dumps(out); print(line)
    if a.write_json:
        with open(a.write_json, 'w') as f: f.write(line + '\n')


def transitions_of_day(root, d, prior, bars, code, cal, fname=None):
    """{minute: (action, side after)} for the completed day, one decide_core call per check (live=False) + the 16:00 close; plus the status list."""
    ev, bad = {}, []
    for k, m in enumerate(CHECKS):
        r = decide_core(root, d, m, prior, bars, code, None, None, False, cal, None, fname)
        if r['status'] != 'OK': bad.append((hhmm(m), r['status'])); continue
        if r['transition']: ev[m] = (r['transition'], r['target_position'])
    last = decide_core(root, d, CHECKS[-1], prior, bars, code, None, None, False, cal, None, fname)
    if last['status'] == 'OK' and last['target_position'] != 0: ev[960] = ('close', 0)
    return ev, bad


def fmt_ev(ev):
    return [f"{hhmm(m)} {a} -> {SIDE_NAME[s]}" for m, (a, s) in sorted(ev.items())]


def cmd_replay(a):
    cal = Calendar(); d = datetime.date.fromisoformat(a.date); prior = load_prior(a.root, d)
    code, fname, bars, _ = read_live(a.root, d, None, a.scid_dir, a.contract, live=False)
    ev, bad = transitions_of_day(a.root, d, prior, bars, code, cal, fname)
    print(f'REPLAY {a.root} {d} contract {code} file {fname} bars {len(bars)}')
    for line in fmt_ev(ev) or ['(no transition: flat all day)']: print('  ' + line)
    for t, s in bad: print(f'  {t} status {s}')
    if bad: sys.exit(1)


# ------------------------------------------------------------------ parity against the stitched store alone
def transitions_from_rows(rows):
    """{minute: (action, side after)} from noise_band_momentum.trades() rows [(side, entry_min, exit_min)] (exit_min 960 = the close). Built from the rows alone (not from walk()'s list):
    a minute with an entry and an exit is a reverse; an entry alone is an enter; an exit alone is an exit; a trade held to the close gives (close, flat) at 16:00."""
    ent, ext, out = {}, set(), {}
    for side, em, xm in rows:
        ent[em] = int(side)
        if xm >= 960: out[960] = ('close', 0)
        else: ext.add(xm)
    for m in set(ent) | ext: out[m] = ('reverse', ent[m]) if m in ent and m in ext else ('enter', ent[m]) if m in ent else ('exit', 0)
    return out


def cmd_parity(a):
    cal = Calendar(); lo, hi = datetime.date.fromisoformat(a.date_from), datetime.date.fromisoformat(a.date_to)
    g, last = NF.load_window(a.root, '2026-10-15', hi.isoformat()); F = NB.features(g); T = NB.trades(g, F)
    truth_days = {pd.Timestamp(x).date() for x in g['days'][F['ok']]}
    rows = {}
    for r in T.itertuples(): rows.setdefault(pd.Timestamp(r.day).date(), []).append((r.side, int(r.entry_min), int(r.exit_min)))
    sessions = cal.sessions(lo, hi); compared = match = 0; mism, skipped = [], []
    for d in sessions:
        if d not in truth_days: skipped.append((str(d), 'not in the stitched truth (thin-front / short / no band)')); continue
        prior = load_prior(a.root, d); code, fname, bars, _ = read_live(a.root, d, None, a.scid_dir, a.contract, live=False)
        ev, bad = transitions_of_day(a.root, d, prior, bars, code, cal, fname)
        if bad: skipped.append((str(d), f'reader not OK at {bad[0][0]}: {bad[0][1]} ({code})')); continue
        want = transitions_from_rows(rows.get(d, [])); compared += 1
        if ev == want: match += 1; continue
        diff = [hhmm(m) for m in sorted(set(ev) | set(want)) if ev.get(m) != want.get(m)]; mism.append((str(d), code, diff))
    print(f'PARITY {a.root} {lo}..{hi}: sessions in range {len(sessions)}, compared {compared}, exact match {match}, mismatch {len(mism)}, skipped {len(skipped)}')
    for d, why in skipped: print(f'  skipped {d}: {why}')
    for d, code, diff in mism: print(f'  MISMATCH {d} ({code}): times that differ {diff}')
    sys.exit(0 if not mism else 1)



# ------------------------------------------------------------------ selftest (synthetic only)
class FakeCal:
    def __init__(self, prev, close=960, trading=True, avail=True): self.prev, self.close, self.trading, self.av = prev, close, trading, avail
    def available(self): return self.av
    def is_trading_day(self, d): return self.trading
    def prev_trading_day(self, d): return self.prev
    def close_min(self, d): return self.close


def synth_prior(nd=30, seed=7, contract='NQZ26', start='2026-10-05'):
    """A stitched-style prior grid of nd full days (random walks around 26000, tick 0.25)."""
    rng = np.random.default_rng(seed); days = pd.bdate_range(start, periods=nd); px = 26000.0
    A = {k: np.full((nd, NBARS), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}
    for i in range(nd):
        c = px + np.cumsum(rng.normal(0, 3.0, NBARS)); c = np.round(c / 0.25) * 0.25; o = np.r_[c[0], c[:-1]]
        A['open'][i], A['close'][i], A['high'][i], A['low'][i], A['volume'][i] = o, c, np.maximum(o, c) + 0.25, np.minimum(o, c) - 0.25, rng.integers(50, 400, NBARS)
        px = c[-1]
    return dict(days=days, contract=np.array([contract] * nd, dtype=object), nbars=np.full(nd, NBARS), **A), px


def bars_of(path, vol=120):
    c = np.round(np.asarray(path, float) / 0.25) * 0.25; o = np.r_[c[0], c[:-1]]
    return {M0 + i: [float(o[i]), float(max(o[i], c[i]) + 0.25), float(min(o[i], c[i]) - 0.25), float(c[i]), vol] for i in range(NBARS)}


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    prior, last_px = synth_prior(); d = pd.bdate_range('2026-10-05', periods=31)[-1].date(); prev = pd.Timestamp(prior['days'][-1]).date(); cal = FakeCal(prev)
    rng = np.random.default_rng(3)
    up = last_px + 5 + np.r_[np.linspace(0, 400, 150), np.linspace(400, 330, 240)] + rng.normal(0, 1, NBARS)                       # a strong up day, a small fade after 12:00
    rev = last_px + 5 + np.r_[np.linspace(0, 250, 120), np.linspace(250, -300, 270)] + rng.normal(0, 1, NBARS)                    # up, then a full reversal through the lower band
    B_up, B_rev = bars_of(up), bars_of(rev); now = datetime.datetime.combine(d, datetime.time(10, 0, 5), tzinfo=ET); last_ok = datetime.datetime.combine(d, datetime.time(10, 0, 4), tzinfo=ET)
    nc = normalise_grid_contracts(prior)
    # ---- 1. truncation rule
    tr = [(1, 0, 0.0, 2, 0.0, 'reverse'), (-1, 2, 0.0, -1, 0.0, 'close')]
    chk('truncation: long from check 0 until 2, then short to the close', [pos_after(tr, k) for k in (0, 1, 2, 3, 11)] == [1, 1, -1, -1, -1])
    tr2 = [(1, 3, 0.0, 5, 0.0, 'stop')]
    chk('truncation: flat before the entry check, long while the exit is later, flat at and after the exit', [pos_after(tr2, k) for k in (0, 2, 3, 4, 5, 6)] == [0, 0, 1, 1, 0, 0])
    chk('actions: enter / exit / reverse / hold', [action_of(0, 1), action_of(-1, 0), action_of(1, -1), action_of(1, 1), action_of(0, 0)] == ['enter', 'exit', 'reverse', 'hold', 'hold'])
    # ---- 2. the nbars detail
    g_full, n = append_live_day(nc, d, B_up, 600, 'NQZ26', 0.25); Fa = NB.features(g_full); i = len(g_full['days']) - 1
    g_raw = dict(g_full, nbars=np.append(nc['nbars'], n)); Fb = NB.features(g_raw)
    chk(f'nbars: with the real count ({n}) of a partial day features() gives it NO band; set to the full count it does', (not bool(Fb['ok'][i])) and bool(Fa['ok'][i]) and n == 30)
    k = 0; T_min = CHECKS[k] - M0; sig = np.mean(np.abs(prior['close'][-14:, T_min - 1] / prior['open'][-14:, 0] - 1)); o_live = OL.round_tick(B_up[M0][0], 0.25); pc = prior['close'][-1, -1]
    chk('band at 10:00 = max/min(open, yesterday close) x (1 +- the mean |move| of the 14 PRIOR days), computed by hand', abs(Fa['UB'][i, k] - max(o_live, pc) * (1 + sig)) < 1e-6 and abs(Fa['LB'][i, k] - min(o_live, pc) * (1 - sig)) < 1e-6)
    g_alt, _ = append_live_day(nc, d, {m: v for m, v in B_up.items() if m < 599}, 600, 'NQZ26', 0.25)
    chk('the live day\'s own bars do not feed its band (a day with only 09:30-09:58 gives the same band at 10:00)', abs(NB.features(g_alt)['UB'][i, k] - Fa['UB'][i, k]) < 1e-9)
    # causality: bars at or after check k never change check k's price, bands or VWAP
    kk = 5; Tm = CHECKS[kk] - M0; g_x, _ = append_live_day(nc, d, B_up, 99999, 'NQZ26', 0.25)
    B_late = {m: (v if m < CHECKS[kk] else [v[0] + 90, v[1] + 120, v[2] - 80, v[3] - 70, v[4] * 3]) for m, v in B_up.items()}; g_y, _ = append_live_day(nc, d, B_late, 99999, 'NQZ26', 0.25)
    Fx, Fy = NB.features(g_x), NB.features(g_y)
    chk('features() at check k does not depend on any live-day bar from minute T on (price, UB, LB, VWAP)', all(abs(Fx[key][i, kk] - Fy[key][i, kk]) < 1e-9 for key in ('price', 'UB', 'LB', 'vwap')))
    # ---- 3. decide at every check on the partial day == the full-day walk, and the trades() transitions
    for nm, B, path in (('up day', B_up, up), ('reversal day', B_rev, rev)):
        gf, _ = append_live_day(nc, d, B, 99999, 'NQZ26', 0.25); Ff = NB.features(gf); full = NB.walk(Ff, len(gf['days']) - 1); Tdf = NB.trades(gf, Ff); Tdf = Tdf[Tdf.day == pd.Timestamp(d)]
        got = [decide_core('NQ', d, m, nc, B, 'NQZ26', None, None, False, cal)['target_position'] for m in CHECKS]; want = [pos_after(full, kk) for kk in range(len(CHECKS))]
        ev, bad = transitions_of_day('NQ', d, nc, B, 'NQZ26', cal); tw = transitions_from_rows([(r.side, int(r.entry_min), int(r.exit_min)) for r in Tdf.itertuples()])
        chk(f'{nm}: decide() at each check on bars before T == the full-day walk ({got})', got == want and len(Tdf) >= 1 and not bad)
        chk(f'{nm}: the transitions equal those of noise_band_momentum.trades() ({len(tw)} events)', ev == tw)
    # ---- 4. the seat's own state through walk() unchanged: property on random sessions + a hand oracle
    gs, _ = synth_prior(40, seed=11); Fs = NB.features(gs); bad = 0; n_chk = 0
    rngs = np.random.default_rng(5)
    for dd in np.flatnonzero(Fs['ok']):
        for scale in (1.0, 3.0):     # a tight and a wide copy of the day so every state is visited
            F2 = {kx: (Fs[kx].copy() if hasattr(Fs[kx], 'copy') else Fs[kx]) for kx in Fs}
            F2['price'][dd] = Fs['open0'][dd] + (Fs['price'][dd] - Fs['open0'][dd]) * scale * rngs.choice([0.5, 1.0, 2.0])
            tr_d = NB.walk(F2, dd)
            for kx in range(len(CHECKS)):
                st = pos_after(tr_d, kx - 1) if kx else 0; got_s, _ = seat_step(F2, dd, kx, st); n_chk += 1; bad += (got_s != pos_after(tr_d, kx))
    chk(f'seat_step from the true state reproduces the full walk at every check ({n_chk} steps, {bad} wrong)', bad == 0 and n_chk > 400)
    bad = 0; n_h = 0
    for st in (0, 1, -1):
        for p, ub, lb, vw in [(110, 105, 95, 100), (90, 105, 95, 100), (100, 105, 95, 100), (106, 105, 95, 110), (96, 105, 95, 90), (94, 105, 95, 90), (104, 105, 95, 100), (101, 105, 95, 99), (99, 105, 95, 101)]:
            def oracle(st, p, ub, lb, vw):          # the rule's text (prereg section 2), written independently of walk()
                if st == 0: return 1 if p > ub else -1 if p < lb else 0
                if st == 1: return -1 if p < lb else (0 if p < max(ub, vw) else 1)
                return 1 if p > ub else (0 if p > min(lb, vw) else -1)
            F3 = dict(price=np.full((1, 12), float(p)), ex=np.full((1, 12), float(p)), UB=np.full((1, 12), float(ub)), LB=np.full((1, 12), float(lb)), vwap=np.full((1, 12), float(vw)), final=np.array([p], float))
            if st == 0 or True:
                got_s, _ = seat_step(F3, 0, 4, st); n_h += 1; bad += (got_s != oracle(st, p, ub, lb, vw))
    chk(f'seat_step on hand cases (flat / long / short x 9 price regions) equals the rule text ({n_h} cases, {bad} wrong)', bad == 0)
    try: seat_step(F3, 0, 0, 1); chk('a seat cannot be long before the first check', False)
    except ValueError: chk('a seat cannot be long before the first check', True)
    # a stop-out: published rule long at 10:30, seat flat after a stop between checks -> at the next check the flat logic applies
    r_pub = decide_core('NQ', d, CHECKS[3], nc, B_up, 'NQZ26', None, None, False, cal, 'flat'); r_pub2 = decide_core('NQ', d, CHECKS[3], nc, B_up, 'NQZ26', None, None, False, cal, 'long')
    chk('decide with --state: a flat seat on a strong up day re-enters long (seat_transition enter); a long seat holds', r_pub['seat_target'] == 1 and r_pub['seat_transition'] == 'enter' and r_pub2['seat_target'] == 1 and r_pub2['seat_transition'] is None)
    # ---- 5. fail closed
    def stat(**kw):
        a = dict(root='NQ', d=d, at_min=600, prior=nc, bars=B_up, code='NQZ26', now=now, last=last_ok, live=True, cal=cal, state=None); a.update(kw)
        r = decide_core(a['root'], a['d'], a['at_min'], a['prior'], a['bars'], a['code'], a['now'], a['last'], a['live'], a['cal'], a['state']); return r
    base = stat(); chk('baseline live 10:00 with a fresh tick and the 09:59 bar: OK, target in {-1,0,1}', base['status'] == 'OK' and base['target_position'] in (-1, 0, 1) and base['transition'] in (None, 'enter'))
    cases = {
        'STALE (last tick 3 min old)': (stat(last=datetime.datetime.combine(d, datetime.time(9, 57, 0), tzinfo=ET)), 'STALE'),
        'STALE (no tick at all)': (stat(last=None), 'STALE'),
        'STALE (the 09:59 bar missing)': (stat(bars={m: v for m, v in B_up.items() if m != 599}), 'STALE'),
        'TOO_EARLY (09:59:59)': (stat(now=datetime.datetime.combine(d, datetime.time(9, 59, 59), tzinfo=ET)), 'TOO_EARLY'),
        'NO_SCID (no file)': (stat(code=None, bars={}), 'NO_SCID'), 'NO_SCID (no bars)': (stat(bars={}), 'NO_SCID'),
        'BANDS_STALE (store ends 2 sessions back)': (stat(prior=tail_grid(nc, 25) if False else {k2: (v[:-1] if hasattr(v, '__len__') and not isinstance(v, str) else v) for k2, v in nc.items()}), 'BANDS_STALE'),
        'OPEN_MISSING (no 09:30 bar)': (stat(bars={m: v for m, v in B_up.items() if m != 570}), 'OPEN_MISSING'),
        'BAD_AT (10:10)': (stat(at_min=610), 'BAD_AT'), 'SHORT_SESSION (closes 13:00)': (stat(cal=FakeCal(prev, close=780)), 'SHORT_SESSION'),
        'NOT_TRADING_DAY': (stat(cal=FakeCal(prev, trading=False)), 'NOT_TRADING_DAY'), 'CALENDAR_UNAVAILABLE': (stat(cal=FakeCal(prev, avail=False)), 'CALENDAR_UNAVAILABLE'),
        'BAD_STATE': (stat(state='sideways'), 'BAD_STATE')}
    for nm, (r, want) in cases.items(): chk(f'fail closed {nm}: status {want}, target null, seat target null', r['status'] == want and r['target_position'] is None and r['seat_target'] is None)
    p10 = tail_grid(nc, 10); p10 = dict(p10, days=p10['days']); r = stat(prior=p10, cal=FakeCal(pd.Timestamp(p10['days'][-1]).date()))
    chk('NO_BAND: the store is current but holds only 10 sessions (needs 14 full prior sessions)', r['status'] == 'NO_BAND' and r['target_position'] is None)
    r = stat(live=False, last=None, bars={m: v for m, v in B_up.items() if m != 599}); chk('replay (live=False) forward-fills a missing T-1 bar like the stitched store: OK, no tick check', r['status'] == 'OK' and r['last_tick_age_s'] is None)
    chk('nothing after the check enters the answer: no exit price, no profit field in the output', not any(kx in base for kx in ('pnl', 'profit', 'exit_price', 'pts')))
    # ---- 6. contract names and the gap term
    names = {'NQZ26': 'NQZ26', 'NQZ26.scid': 'NQZ26', '/x/NQH27.scid': 'NQH27', 'MNQH27': 'NQH27', 'MNQH7': 'NQH27', 'NQZ6.CME': 'NQZ26', 'NQZ26-CME': 'NQZ26', 'ESM27': 'ESM27', 'nqz26': 'NQZ26', 'MNQ': None, 'GCZ26': None, '': None}
    got = {k2: normalise_contract(k2, 2026) for k2 in names}; chk('contract names normalise (micro prefix, suffixes, 1-digit year near the trading year, unknown -> None)', got == names)
    chk('1-digit year follows the trading date (NQZ6 in 2016 is NQZ16, in 2026 is NQZ26)', normalise_contract('NQZ6', 2016) == 'NQZ16' and normalise_contract('NQZ6', 2026) == 'NQZ26')
    lo_open = dict(B_up); shift = prior['close'][-1, -1] - OL.round_tick(B_up[M0][0], 0.25) - 40     # today's open 40 points BELOW yesterday's close: the gap term matters (max(open, close) = the close)
    B_gap = {m: [x + shift if j < 4 else x for j, x in enumerate(v)] for m, v in B_up.items()}; o_g = OL.round_tick(B_gap[M0][0], 0.25)
    g_same = stat(bars=B_gap, code='NQZ26'); g_diff = stat(bars=B_gap, code='NQH27'); g_mnq = stat(bars=B_gap, code='MNQZ26'); sig = np.mean(np.abs(prior['close'][-14:, 600 - M0 - 1] / prior['open'][-14:, 0] - 1))
    chk('same contract (NQZ26 vs NQZ26): gap term used, upper = max(open, yesterday close) x (1 + sigma)', g_same['gap_term'] is True and abs(g_same['upper'] - round(max(o_g, pc) * (1 + sig), 2)) < 0.011)
    chk('different contract (NQZ26 -> NQH27): NO gap term, upper = open x (1 + sigma)', g_diff['gap_term'] is False and abs(g_diff['upper'] - round(o_g * (1 + sig), 2)) < 0.011 and g_diff['upper'] != g_same['upper'])
    chk('micro name on the file (MNQZ26) normalises to the same contract: gap term used', g_mnq['gap_term'] is True and g_mnq['upper'] == g_same['upper'])
    chk('unrecognised file name: no gap term (the safe side)', stat(bars=B_gap, code='WEIRD')['gap_term'] is False)
    print(f'{sum(ok)} of {len(ok)} pass'); sys.exit(0 if all(ok) else 1)


def main():
    p = argparse.ArgumentParser(); p.add_argument('stage', choices=['selftest', 'decide', 'replay', 'parity'])
    p.add_argument('--root', default='NQ', choices=['NQ', 'ES']); p.add_argument('--at'); p.add_argument('--date'); p.add_argument('--now'); p.add_argument('--state', choices=list(STATES))
    p.add_argument('--write-json', dest='write_json'); p.add_argument('--contract'); p.add_argument('--scid-dir', default=OL.DEFAULT_SCID_DIR)
    p.add_argument('--from', dest='date_from', default='2026-11-16'); p.add_argument('--to', dest='date_to', default='2026-12-11')
    a = p.parse_args()
    if a.stage == 'decide' and not a.at: sys.exit('--at HH:MM is required')
    if a.stage == 'replay' and not a.date: sys.exit('--date is required')
    {'selftest': selftest, 'decide': lambda: cmd_decide(a), 'replay': lambda: cmd_replay(a), 'parity': lambda: cmd_parity(a)}[a.stage]()


if __name__ == '__main__':
    main()
