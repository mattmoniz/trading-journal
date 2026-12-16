"""Gold month-level rule (register row 392 stage E, frozen): the LIVE reader behind the Sim1 order service server/services/goldMonthOrders.js.
Design: docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md (user go 2026-12-13: "I wanted to see the trade fire in Sim one ... like our other live trades").

Nothing here re-implements the rule (hr-022):
- the month's levels and which levels are already used come from the paper log's own functions (gold_month_forward: build / first_touches /
  month_levels, which call stage H);
- today's touch is stage D's find_touch on today's live minutes.
Prices are snapped to the 0.10 tick, the same way the paper log does (gold_month_forward.snap, cv-142). A .scid is never loaded whole (hr-028): today's
ticks are streamed from a binary-searched offset with oob_orb_live's reader helpers.

  prep     --date D                       once a day, from 07:30 ET: levels + used set for session D -> scratch/gold_crude/live/D.json
  scan     --date D [--write] [--now ISO] today's CLOSED minutes -> fresh first pit touches -> one JSON line (+ gold_month_events rows with --write)
  ref      [--date D]                     latest GC price and its age (price check, exit record)
  replay   --date D                       prep + a scan at 13:29:59 on a past session, compared with the paper log's own first-touch rows (parity)
  selftest                                synthetic checks: no files, no DB
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_month_live.py <stage> ..."""
import argparse
import datetime
import fcntl
import json
import os
import struct
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'edge_plan'))
import gold_month_forward as GMF  # noqa: E402  (also puts stage_ab / stage_c / stage_h on the path)
import stage_ab, stage_h  # noqa: E402
from stage_d import find_touch  # noqa: E402
import oob_orb_live as OL  # noqa: E402  (scid record layout, binary seek, DB connection)

ET, UTC = ZoneInfo('America/New_York'), ZoneInfo('UTC')
LIVE = f'{REPO}/scratch/gold_crude/live'
LOCK = f'{REPO}/scratch/gold_crude/forward/.build.lock'
STOP_K = 0.75                     # the user's pick 2026-12-13 ("Sure, try that stop"): 0.75 x the 20-day average daily range (look 1343)
EXPIRES = datetime.time(13, 29, 50)  # research exits at the 13:29 bar's close (13:30:00); the flatten is sent 10 s before
NO_ENTRY_BEFORE_EXPIRY_S = 120    # a touch decided less than 2 min before the exit is logged, never traded (a pointless round trip)
STALE_S = 120                     # in pit hours, a last tick older than this = READER_STALE: nothing fires (fail closed)
GRACE_S = 3                       # a minute counts as closed 3 s after its end (same grace as oob_orb_live)
PIT0, PIT1 = GMF.pit()            # minute indices from 18:00 ET: 08:20 and 13:30
N_MIN = 1380
# Data-coverage fail-closed limits (review F2, 2026-12-13). A data-integrity guard, not a trading threshold: the GC store shows 1,378-1,380 of 1,380 minutes with a tick per
# session (Oct 15 - Dec 11), so these only catch a real hole (a different Sierra instance exporting, hr-018), which could hide a pre-pit touch and make a used level look fresh.
GAP_MAX_MISSING = 10              # closed minutes without a tick, in total, before READER_GAP
GAP_MAX_RUN = 5                   # the longest run of consecutive closed minutes without a tick
STALE_SESSION_MIN_MINUTES = 300   # a skipped weekday whose GC file holds at least this many minutes with ticks was a real session the store missed -> PREP_STALE


def session_start(d):
    """Session D opens at 18:00 ET on the calendar day before D (stage H's trade-date rule: ET + 6 h, floored)."""
    return datetime.datetime.combine(d - datetime.timedelta(days=1), datetime.time(18, 0), tzinfo=ET)


def scid_path(contract):
    return os.path.join(GMF.SIERRA, f'{contract}.scid')


def read_session_minutes(path, d, now_et):
    """Today's ticks from 18:00 ET (day before D) up to now -> per-minute close / high / low on the session's 1,380-minute grid. Returns (P, H, L, last_tick_et,
    last_px, n_closed). Minutes not yet closed at now - GRACE_S are left empty; P is carried forward over closed minutes only (stage C's grid rule)."""
    s0 = session_start(d); s0_unix = int(s0.timestamp())
    end_et = min(now_et, s0 + datetime.timedelta(minutes=N_MIN))
    s_sc = s0_unix * 1_000_000 + OL.SCID_TO_UNIX_US; e_sc = int(end_et.timestamp() * 1_000_000) + OL.SCID_TO_UNIX_US
    C, H, L = np.full(N_MIN, np.nan), np.full(N_MIN, np.nan), np.full(N_MIN, np.nan)
    last_us = last_px = None
    with open(path, 'rb') as f:
        hdr = f.read(56); hs = struct.unpack('<I', hdr[4:8])[0]; nr = (f.seek(0, 2) - hs) // OL.RECORD_SIZE
        if nr > 0:
            f.seek(hs + OL._seek_scid(f, hs, nr, s_sc) * OL.RECORD_SIZE)
            while True:
                a = np.fromfile(f, dtype=OL.SCID_DTYPE, count=500_000)
                if a.size == 0:
                    break
                dt = a['dt']; c = a['c'].astype(float); m = (dt >= s_sc) & (dt <= e_sc) & (c > 0) & (a['vol'] > 0)
                if m.any():
                    us = dt[m] - OL.SCID_TO_UNIX_US; cm = c[m]; k = (us // 1_000_000 - s0_unix) // 60
                    ok = (k >= 0) & (k < N_MIN); k, cm, us = k[ok], cm[ok], us[ok]
                    if len(k):
                        last_us, last_px = int(us[-1]), float(cm[-1])
                        for kk in np.unique(k):                      # at most a few hundred new minutes per chunk
                            seg = cm[k == kk]
                            H[kk] = seg.max() if np.isnan(H[kk]) else max(H[kk], seg.max())
                            L[kk] = seg.min() if np.isnan(L[kk]) else min(L[kk], seg.min())
                            C[kk] = seg[-1]
                if dt[-1] > e_sc:
                    break
    n_closed = int(max(0, min(N_MIN, (int(now_et.timestamp()) - GRACE_S - s0_unix) // 60)))
    C[n_closed:], H[n_closed:], L[n_closed:] = np.nan, np.nan, np.nan
    P = pd.Series(GMF.snap(C)).ffill().to_numpy(copy=True); H, L = GMF.snap(H), GMF.snap(L)   # copy: pandas copy-on-write hands back a read-only view
    P[n_closed:] = np.nan
    last_et = datetime.datetime.fromtimestamp(last_us / 1e6, tz=UTC).astimezone(ET) if last_us else None
    return P, H, L, last_et, (float(GMF.snap(last_px)) if last_px is not None else None), n_closed


def coverage(H, n_closed):
    """Pure: (closed minutes without a tick, the longest consecutive run of them) over minutes [0, n_closed)."""
    miss = ~np.isfinite(np.asarray(H[:max(0, n_closed)], dtype=float))
    run = best = 0
    for m in miss:
        run = run + 1 if m else 0; best = max(best, run)
    return int(miss.sum()), int(best)


def skipped_sessions(path, d1, d):
    """Weekdays strictly between the store's last complete session d1 and d whose GC file holds a real COMPLETE session (>= STALE_SESSION_MIN_MINUTES minutes with ticks and a tick at or after 13:30 ET).
    The scid is the independent reference: a gap here means the forward store missed a session, so this month's used set could be missing that day's touches."""
    out, x = [], pd.Timestamp(d1).normalize() + pd.Timedelta(days=1)
    while x < pd.Timestamp(d).normalize():
        if x.dayofweek < 5 and os.path.exists(path):
            end = session_start(x.date()) + datetime.timedelta(minutes=N_MIN, seconds=GRACE_S + 1)
            _, Hx, _, _, _, _ = read_session_minutes(path, x.date(), end)
            n = int(np.isfinite(Hx).sum())
            reaches_pit_end = bool(np.isfinite(Hx[PIT1:]).any())          # the store's own 'complete session' test (gold_month_forward.last_complete_session: a bar at or after 13:30 ET)
            if n >= STALE_SESSION_MIN_MINUTES and reaches_pit_end:        # a short holiday session the frozen rule ignores never blocks the prep
                out.append((str(x.date()), n))
        x += pd.Timedelta(days=1)
    return out


def prep(d, write=True):
    """Levels and the used set for session d, from the paper log's own functions on the forward store built through the last complete session before d."""
    d = pd.Timestamp(d).normalize()
    os.makedirs(os.path.dirname(LOCK), exist_ok=True)
    with open(LOCK, 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)                                # the nightly paper log writes the same store
        saved = GMF.MONTH_FROM
        try:
            if d.replace(day=1) < GMF.MONTH_FROM:                     # replay of an earlier month (from 2026-11)
                GMF.MONTH_FROM = d.replace(day=1)
            built = GMF.build(); d1 = GMF.last_complete_session(before=d)
            rows, g, contracts, cdaily, sp, counts = GMF.first_touches(d1)
            levels = GMF.month_levels(g, contracts, cdaily, sp)
            r = pd.read_parquet(f'{GMF.FWD}/roll_{GMF.ROOT}.parquet', columns=['trade_date', 'contract']).set_index('trade_date')['contract']
        finally:
            GMF.MONTH_FROM = saved
    assert sp['usd'] == 10 and sp['tick'] == 0.1, f'not the frozen gold spec: {sp}'
    con = str(r[d]) if d in r.index else contracts[-1]                # roll.py's latch for today if the store has today's row, else the last session's contract
    skipped = skipped_sessions(scid_path(con), d1, d)
    if skipped:                                                       # fail closed (review F2): no prep file is written, so scan says NO_PREP and nothing fires
        return dict(error='PREP_STALE', date=str(d.date()), through=str(d1.date()), contract=con,
                    why=f'the forward store ends {d1.date()} but the GC file holds session(s) {skipped}: the used set could miss a touch; rebuild the store first')
    key = (d.year, d.month, con)
    if key in levels:
        lv = levels[key]
    else:                                                             # a new month or a roll today: the same stage H functions on that contract's own daily table
        b = pd.read_parquet(f'{GMF.BARS}/{con}.parquet', columns=['high', 'low', 'close']); b[['high', 'low', 'close']] = GMF.snap(b[['high', 'low', 'close']].to_numpy())
        hlc, why = stage_h.period_hlc(stage_h.daily_from_bars(b, PIT1), d, False, 12)
        lv = dict(hlc=hlc, why=why, levels=stage_h.calc_seven(*hlc, sp['tick'], 'M') if why is None else None)
    us = [u for u, dt in enumerate(g['dates']) if (dt.year, dt.month, contracts[u]) == key and dt < d]
    used = {}
    for name, px in (lv['levels'] or {}).items():
        hit = [g['dates'][u] for u in us if np.any((g['L'][u] <= px) & (px <= g['H'][u]))]
        if hit:
            used[name] = f'traded {pd.Timestamp(hit[0]).date()}'
    rng = (np.nanmax(g['H'], axis=1) - np.nanmin(g['L'], axis=1))[-20:]
    adr20 = float(np.mean(rng)) if len(rng) == 20 and np.isfinite(rng).all() else None   # the same 20 sessions as the grid's adr20 for the next session
    out = dict(date=str(d.date()), through=str(d1.date()), contract=con, scid=scid_path(con), month=f'{d.year}-{d.month:02d}', levels=lv['levels'], why=lv.get('why'),
               hlc=lv.get('hlc'), used=used, adr20=adr20, stop_pts=(float(stage_h.round_tick(STOP_K * adr20, sp['tick'])) if adr20 else None), sp=sp,
               rule_sha=GMF.rule_sha(), built=built, prepared_at=datetime.datetime.now(ET).isoformat(timespec='seconds'))
    if write:
        os.makedirs(LIVE, exist_ok=True); tmp = f'{LIVE}/{d.date()}.json.tmp'
        json.dump(out, open(tmp, 'w'), indent=1, default=float); os.replace(tmp, f'{LIVE}/{d.date()}.json')
    return out


def decide(P, H, L, n_closed, levels, used, d, stop_pts, tick=0.1):
    """Pure: today's closed minutes + the prepared levels -> one event per level that has a pit first touch so far. stage D's find_touch, unchanged.
    state OK (tradeable) / NOT_FRESH (traded before the pit today) / TOO_LATE (decided within NO_ENTRY_BEFORE_EXPIRY_S of the exit). A level already used
    this month is never scanned."""
    out, p1 = [], min(PIT1, n_closed)
    if p1 <= PIT0 or not levels:
        return out
    s0 = session_start(d).replace(tzinfo=None); exp = datetime.datetime.combine(d, EXPIRES)
    for name, px in sorted(levels.items()):
        if name in used:
            continue
        res = find_touch(P, H, L, px, PIT0, p1)
        if res is None:
            continue
        k, s, tbp = res
        decided = s0 + datetime.timedelta(minutes=k + 1)              # the touch minute is stamped at its start (cv-118): it is known one minute later
        ev = dict(level_name=name, level_px=float(px), touch_min=int(k), touch_et=(s0 + datetime.timedelta(minutes=k)).strftime('%H:%M'), dir=int(s),
                  fired_at=decided.isoformat(sep=' '), expires_at=exp.isoformat(sep=' '), px_ref=float(P[k]))
        if tbp:
            ev.update(state='NOT_FRESH', action='NONE', why='the level traded earlier this session, before the pit window')
        elif (exp - decided).total_seconds() < NO_ENTRY_BEFORE_EXPIRY_S:
            ev.update(state='TOO_LATE', action='NONE', why=f'decided {decided.time()} , under {NO_ENTRY_BEFORE_EXPIRY_S} s before the {EXPIRES} exit')
        elif not stop_pts:
            ev.update(state='NO_STOP', action='NONE', why='no 20-day range for the safety stop')
        else:
            stop = float(stage_h.round_tick(P[k] - s * stop_pts, tick))
            ev.update(state='OK', action='LONG' if s == 1 else 'SHORT', stop_px=stop, why=f'fresh first pit touch of {name} {px} from {"below" if s == 1 else "above"}')
        out.append(ev)
    return out


def persist(d, prep_j, ev, ctx):
    """Append-only (hr-068): one row per (trade_date, level); an existing row is never rewritten. Returns the new id or None."""
    conn = OL.db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO gold_month_events (root, trade_date, contract, level_name, level_px, touch_min, touch_et, dir, fired_at, expires_at, state, action,
                                                          px_ref, stop_px, stop_pts, adr20, ctx, why, rule_sha, detected_at)
                           VALUES ('GC',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW()::timestamp)
                           ON CONFLICT (trade_date, level_name) DO NOTHING RETURNING id""",
                        (str(d), prep_j['contract'], ev['level_name'], ev['level_px'], ev['touch_min'], ev['touch_et'], ev['dir'], ev['fired_at'], ev['expires_at'],
                         ev['state'][:24], ev['action'], ev['px_ref'], ev.get('stop_px'), prep_j['stop_pts'], prep_j['adr20'], json.dumps(ctx), ev['why'][:400], prep_j['rule_sha']))
            r = cur.fetchone(); return r[0] if r else None
    finally:
        conn.close()


def scan(d, now_et, write=False):
    d = pd.Timestamp(d).date(); p = f'{LIVE}/{d}.json'
    if not os.path.exists(p):
        return dict(ok=False, state='NO_PREP', why=f'no prep file for {d}')
    j = json.load(open(p))
    if not j.get('levels'):
        return dict(ok=True, state='NO_LEVELS', why=j.get('why'), contract=j.get('contract'))
    path = j['scid']
    if not os.path.exists(path):
        return dict(ok=False, state='NO_SCID', why=f'missing {path}', contract=j['contract'])
    P, H, L, last_et, last_px, n_closed = read_session_minutes(path, d, now_et)
    age = (now_et - last_et).total_seconds() if last_et else None
    in_pit = PIT0 <= n_closed <= PIT1
    base = dict(ok=True, date=str(d), contract=j['contract'], last_tick_et=last_et.isoformat(timespec='seconds') if last_et else None, last_px=last_px,
                age_sec=age, n_closed=n_closed, used=j['used'], stop_pts=j['stop_pts'])
    if in_pit and (age is None or age > STALE_S):
        return dict(base, state='READER_STALE', why=f'last GC tick {age} s old in pit hours (limit {STALE_S} s): nothing fires')
    missing, run = coverage(H, n_closed)
    base.update(missing_min=missing, longest_gap_min=run)
    if missing > GAP_MAX_MISSING or run > GAP_MAX_RUN:
        return dict(base, ok=False, state='READER_GAP', why=f'{missing} closed minutes without a GC tick (longest run {run}; limits {GAP_MAX_MISSING} / {GAP_MAX_RUN}): a pre-pit touch could be hidden, nothing fires')
    evs = decide(P, H, L, n_closed, j['levels'], j['used'], d, j['stop_pts'])
    open_px = next((float(x) for x in P if np.isfinite(x)), None)     # the session's first traded minute (minute 0 = 18:00 ET)
    for ev in evs:
        ctx = dict(adr20=j['adr20'], stop_pts=j['stop_pts'], session_open=open_px, open_to_level=(None if open_px is None else round(ev['level_px'] - open_px, 1)),
                   pit_open=(float(P[PIT0 - 1]) if np.isfinite(P[PIT0 - 1]) else None), contract=j['contract'], prepared_through=j['through'])
        ev['id'] = persist(d, j, ev, ctx) if write else None
    return dict(base, state='SCANNED', events=evs)


def ref(d, now_et, contract=None):
    """Latest GC price and its age. `contract` (2026-12-14, gold_auction_live.py: its order contract, before any month-seat prep file exists at 05:25 ET) overrides the prep file / latest-file lookup."""
    j = json.load(open(f'{LIVE}/{d}.json')) if os.path.exists(f'{LIVE}/{d}.json') else None
    con = contract or (j['contract'] if j else GMF.contract_files()[-1].split('/')[-1][:-5])
    last = OL._last_record_et(scid_path(con))
    with open(scid_path(con), 'rb') as f:
        hdr = f.read(56); hs = struct.unpack('<I', hdr[4:8])[0]; nr = (f.seek(0, 2) - hs) // OL.RECORD_SIZE
        f.seek(hs + (nr - 1) * OL.RECORD_SIZE); rec = np.fromfile(f, dtype=OL.SCID_DTYPE, count=1)
    px = float(GMF.snap(float(rec['c'][0])))
    return dict(ok=True, contract=con, close=px, last_tick_et=last.isoformat(timespec='seconds') if last else None, age_sec=(now_et - last).total_seconds() if last else None)


def replay(d):
    """Parity: the live path on a past session (prep before it, a scan at 13:29:59) vs the paper log's own first-touch rows for that session."""
    d = pd.Timestamp(d).normalize()
    j = prep(d, write=True)
    if j.get('error'):
        return dict(ok=False, date=str(d), state=j['error'], why=j['why'])
    now = datetime.datetime.combine(d.date(), datetime.time(13, 29, 59), tzinfo=ET)
    live = scan(d.date(), now, write=False)
    saved = GMF.MONTH_FROM
    try:
        GMF.MONTH_FROM = min(saved, d.replace(day=1))
        rows, g, contracts, cdaily, sp, _ = GMF.first_touches(d)
        levels = GMF.month_levels(g, contracts, cdaily, sp)
        T = GMF.rows_to_log(rows, g['dates'], contracts, g['P'], g['H'], g['L'], levels, sp, PIT1, forward_from=pd.Timestamp('2100-01-01'))   # no prices, no dollars: parity compares touches only
    finally:
        GMF.MONTH_FROM = saved
    T = T[pd.to_datetime(T.date) == d]
    paper = sorted((z.level, int(z.side), z.touch_et, bool(z.fresh)) for z in T.itertuples(index=False))
    mine = sorted((e['level_name'], e['dir'], e['touch_et'], e['state'] != 'NOT_FRESH') for e in live.get('events', []))
    return dict(date=str(d.date()), contract=j['contract'], paper=paper, live=mine, match=paper == mine, live_states=[(e['level_name'], e['state']) for e in live.get('events', [])])


def selftest():
    d = datetime.date(2026, 12, 9); P = np.full(N_MIN, 100.0); H, L = P + 0.2, P - 0.2
    k = PIT0 + 30; P[k - 1] = 100.5; H[k], L[k], P[k] = 101.6, 100.4, 101.4          # MR1 101.0 met from below at 08:50
    lv = {'MR1': 101.0, 'MS1': 99.0, 'MP': 100.0, 'PMH': 120.0}
    ev = {e['level_name']: e for e in decide(P, H, L, PIT1, lv, {'MP': 'traded 2026-12-03'}, d, 2.0)}
    ok = [('a fresh pit touch from below is a LONG at the touch minute close, stop 0.75 x range below', ev.get('MR1', {}).get('state') == 'OK' and ev['MR1']['dir'] == 1 and ev['MR1']['px_ref'] == 101.4 and ev['MR1']['stop_px'] == 99.4),
          ('the decision time is the END of the touch minute (cv-118)', ev.get('MR1', {}).get('fired_at') == '2026-12-09 08:51:00' and ev['MR1']['touch_et'] == '08:50'),
          ('a level used earlier this month is never scanned', 'MP' not in ev),
          ('a level never reached gives nothing', 'PMH' not in ev)]
    P2, H2, L2 = P.copy(), H.copy(), L.copy(); H2[100], L2[100] = 99.1, 98.9                    # MS1 traded at 19:40, before the pit
    k2 = PIT0 + 40; P2[k2 - 1] = 99.4; H2[k2], L2[k2], P2[k2] = 99.5, 98.8, 98.9
    e2 = {e['level_name']: e for e in decide(P2, H2, L2, PIT1, {'MS1': 99.0}, {}, d, 2.0)}
    ok.append(('a level traded before the pit today is NOT_FRESH, no order', e2.get('MS1', {}).get('state') == 'NOT_FRESH'))
    e3 = decide(P, H, L, k, lv, {}, d, 2.0)                                                       # only minutes before the touch minute are closed
    ok.append(('an unclosed touch minute is never used', not any(e['level_name'] == 'MR1' for e in e3)))
    P4, H4, L4 = np.full(N_MIN, 100.0), np.full(N_MIN, 100.2), np.full(N_MIN, 99.8); k4 = PIT1 - 2; P4[k4 - 1] = 100.6; H4[k4], L4[k4], P4[k4] = 101.2, 100.6, 101.1
    e4 = {e['level_name']: e for e in decide(P4, H4, L4, PIT1, {'MR1': 101.0}, {}, d, 2.0)}
    ok.append(('a touch decided under 2 min before the exit is TOO_LATE', e4.get('MR1', {}).get('state') == 'TOO_LATE'))
    e5 = decide(P, H, L, PIT1, {'MR1': 101.0}, {}, d, None)
    ok.append(('no 20-day range -> NO_STOP, no order', e5 and e5[0]['state'] == 'NO_STOP'))
    ok.append(('snap puts a float32 price back on the 0.10 grid', float(GMF.snap(np.float32(3770.2))) == 3770.2))
    Hc = np.full(N_MIN, 100.0); Hc[[10, 11, 500]] = np.nan
    ok.append(('coverage counts missing closed minutes and the longest run', coverage(Hc, 600) == (3, 2) and coverage(Hc, 11) == (1, 1) and coverage(Hc, 0) == (0, 0)))
    Hg = np.full(N_MIN, 100.0); Hg[200:206] = np.nan
    ok.append(('a 6-minute hole exceeds the run limit (READER_GAP)', coverage(Hg, 900)[1] > GAP_MAX_RUN and coverage(np.full(N_MIN, 100.0), 900) == (0, 0)))
    for name, v in ok:
        print('PASS' if v else 'FAIL', name)
    sys.exit(0 if all(v for _, v in ok) else 1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['prep', 'scan', 'ref', 'replay', 'selftest'])
    ap.add_argument('--date'); ap.add_argument('--now'); ap.add_argument('--write', action='store_true')
    a = ap.parse_args()
    now = datetime.datetime.fromisoformat(a.now).replace(tzinfo=ET) if a.now else datetime.datetime.now(ET)
    d = pd.Timestamp(a.date).date() if a.date else now.date()
    if a.stage == 'selftest':
        selftest()
    elif a.stage == 'prep':
        j = prep(d)
        print(json.dumps(j if j.get('error') else {k: j[k] for k in ('date', 'through', 'contract', 'month', 'levels', 'why', 'used', 'adr20', 'stop_pts', 'rule_sha')}, default=float))
    elif a.stage == 'scan':
        print(json.dumps(scan(d, now, write=a.write), default=float))
    elif a.stage == 'ref':
        print(json.dumps(ref(d, now), default=float))
    else:
        print(json.dumps(replay(d), default=float))


if __name__ == '__main__':
    main()
