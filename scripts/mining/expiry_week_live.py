"""Register row 487: LIVE READER for the expiry-week Sim1 seats (docs/EXPIRY_TRADES_SIM1_DESIGN_20261213.md section 3).

At 10:00 on an expiry-week day it reads the day's 09:30 open and the completed 09:59 bar close straight from Sierra's .scid (NOT the app's DB bars,
which can sit on the expiring contract), decides with the paper log's OWN rule (expiry_week_forward.legs_for 'K1A' / 'K1B'; hr-022) and writes ONE
row per (root, trade_date) into expiry_week_events. The order service (server/services/expiryWeekOrders.js) turns an OK row into an active_setups row.

  scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_live.py fire --root NQ [--write] [--at 'YYYY-MM-DD HH:MM:SS'] [--contract NQH27]
  scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_live.py replay --root NQ --from 2026-09-14 --to 2026-11-20    # parity vs the stat book, no writes
  scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_live.py selftest                                                # synthetic, reads no files

States (all terminal, one row per root and day): OK (trade), NO_TRIGGER (the half hour closed against the trade or flat), NOT_EXPIRY_DAY,
NO_SCID, NO_SESSION, STALE (09:30 bar missing, < 25 bars in 09:30-09:59, or no tick in the last 120 s when live), ADR_STALE (no fresh
next-session ADR20 from the nightly), TOO_EARLY (run before 10:00:03; written never).
Fail closed: anything but OK places nothing. NQ and ES are read separately; neither reads the other.
The stop is NOT priced here from a bar: stop_dist (points) is carried to the service, which places the stop from the ENTRY FILL. stop_px is
only a reference at px_ref.
"""
import argparse
import datetime
import json
import os
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'statbook'), HERE, os.path.join(REPO, 'scripts', 'edge_plan')]
import expiry_week_forward as X  # noqa: E402  (the frozen calendar + legs_for; Addendum B stop config)
import oob_orb_live as OL        # noqa: E402  (find_active_scid / read_rth_1m_window / round_tick / db_connect: the audited .scid path)

ET = ZoneInfo('America/New_York')
OPEN_MIN, LAST_OR_MIN = 570, 599          # 09:30 bar, 09:59 bar (minutes since midnight ET)
DECIDE_SEC = 10 * 3600 + 3                # 10:00:03: the 09:59 bar is complete (oob_orb_live COMPLETE_GRACE_SEC)
MIN_BARS = 25
MAX_TICK_AGE_SEC = 120
ADR_MAX_AGE_DAYS = 4
EXIT_HMS = {'K1A': '11:30:00', 'K1B': '16:00:00'}
SETUP_TYPE = {('NQ', 'K1A'): 'EXPIRY_WEEK_AM_LONG', ('ES', 'K1A'): 'EXPIRY_WEEK_AM_MES_LONG',
              ('NQ', 'K1B'): 'EXPIRY_FRIDAY_SHORT', ('ES', 'K1B'): 'EXPIRY_FRIDAY_MES_SHORT'}
MONTH = {'H': 3, 'M': 6, 'U': 9, 'Z': 12}


def third_friday(year, month):
    d = datetime.date(year, month, 15)
    return d + datetime.timedelta(days=(4 - d.weekday()) % 7)


def contract_expiry(code):
    """'NQZ26' -> 2026-12-18 (equity index quarterly: the 3rd Friday; trading ends 09:30 ET that day)."""
    if not code or len(code) < 5 or code[-3] not in MONTH:
        return None
    return third_friday(2000 + int(code[-2:]), MONTH[code[-3]])


def stop_mult(setup_type):
    return float(json.load(open(X.SIM1_CONFIG))['stopAdr'][setup_type])


def read_adr(root, d, path=X.ADR_NEXT):
    """(adr20, basedOn) from the nightly's next-session file, or (None, why). Fresh = basedOn before d and at most ADR_MAX_AGE_DAYS old."""
    try:
        m = json.load(open(path))['markets'].get(root)
    except (OSError, ValueError, KeyError) as e:
        return None, f'adr20_next.json unreadable: {e}'
    if not m:
        return None, f'adr20_next.json has no {root}'
    b = datetime.date.fromisoformat(m['basedOn'])
    if not (b < d and (d - b).days <= ADR_MAX_AGE_DAYS):
        return None, f'adr20 based on {b}, not fresh for {d}'
    return float(m['adr20']), b.isoformat()


def decide(root, d, today_bars, last_et, now_et, adr, adr_based, contract, live=True):
    """Pure: the event dict from one day's RTH minute bars {min: [o, h, l, c, v]}. live=False skips the tick-age check (replay)."""
    dow = d.weekday()
    fri = X.expiry_friday_of(pd.Timestamp(d))
    arm = None if fri is None or dow > 4 else ('K1A' if dow <= 3 else 'K1B')
    st = SETUP_TYPE.get((root, arm))
    exp = contract_expiry(contract)
    ev = dict(root=root, trade_date=d.isoformat(), arm=arm, setup_type=st, contract=contract,
              expiring_contract=bool(exp is not None and d <= exp <= d + datetime.timedelta(days=6)),
              rth_open=None, c0959=None, n_bars=None, last_tick_et=last_et.strftime('%Y-%m-%d %H:%M:%S') if last_et else None,
              adr20=adr, adr_based_on=adr_based if adr is not None else None, stop_mult=None, stop_dist=None,   # a stale-ADR reason goes to why, never the VARCHAR(16) column (cv-071)
              fired_at=f'{d.isoformat()} 10:00:00', expires_at=f'{d.isoformat()} {EXIT_HMS[arm]}' if arm else None,
              state='NO_SESSION', action='FLAT', dir=None, px_ref=None, stop_px=None, why='')
    if arm is None:
        ev.update(state='NOT_EXPIRY_DAY', why=f'{d} is not in an expiry week (calendar rule)'); return ev
    now_sec = now_et.hour * 3600 + now_et.minute * 60 + now_et.second
    if now_et.date() == d and now_sec < DECIDE_SEC:
        ev.update(state='TOO_EARLY', why='before 10:00:03 ET: the 09:59 bar is not complete'); return ev
    if contract is None:
        ev.update(state='NO_SCID', why=f'no {root} .scid with RTH ticks on {d}'); return ev
    if not today_bars:
        ev.update(state='NO_SESSION', why=f'no RTH bars in {contract} on {d}'); return ev
    orb = {m: v for m, v in today_bars.items() if OPEN_MIN <= m <= LAST_OR_MIN}
    ev['n_bars'] = len(orb)
    if OPEN_MIN not in orb:
        ev.update(state='STALE', why=f'no 09:30 bar in {contract}'); return ev
    if len(orb) < MIN_BARS:
        ev.update(state='STALE', why=f'only {len(orb)} of 30 bars in 09:30-09:59 ({contract})'); return ev
    if live and (last_et is None or (now_et - last_et).total_seconds() > MAX_TICK_AGE_SEC):
        ev.update(state='STALE', why=f'last {contract} tick {ev["last_tick_et"]} is more than {MAX_TICK_AGE_SEC}s old'); return ev
    if live and LAST_OR_MIN not in orb:       # review 2026-12-13 F1: a live order needs the real 09:59 bar; a feed stall from 09:58 must not pass off the 09:58 close as it
        ev.update(state='STALE', why=f'no 09:59 bar in {contract} (last bar {max(orb) // 60:02d}:{max(orb) % 60:02d}): a live order is not decided on a forward-filled close'); return ev
    o = float(orb[OPEN_MIN][0])
    c0959 = float(orb[max(orb)][3])           # the 09:59 close, forward-filled from the last traded minute (the stat book's C is forward-filled)
    tick = OL.ROOT_SPECS[root]['tick']
    ev.update(rth_open=OL.round_tick(o, tick), c0959=OL.round_tick(c0959, tick))
    C = np.full(390, np.nan); C[:30] = c0959    # legs_for reads o and C[29] for the K1 decision (C[119] / C[-1] = the exit, unknown at 10:00)
    legs = X.legs_for(arm, o, C)
    if not legs:
        ev.update(state='NO_TRIGGER', why=f'{X.NOT_MET[arm]} (open {o:.2f}, 09:59 close {c0959:.2f})'); return ev
    if adr is None:
        ev.update(state='ADR_STALE', why=adr_based); return ev
    side = int(legs[0][0]); mult = stop_mult(st)
    dist = OL.round_tick(mult * adr, tick)
    px = OL.round_tick(c0959, tick)
    ev.update(state='OK', action='LONG' if side > 0 else 'SHORT', dir=side, px_ref=px, stop_mult=mult, stop_dist=dist,
              stop_px=OL.round_tick(px - side * dist, tick),
              why=f'{arm}: 09:59 close {c0959:.2f} {"above" if side > 0 else "below"} the 09:30 open {o:.2f}; stop {mult} x ADR20 {adr:.2f} = {dist:.2f} pts from the fill'
                  + ('; WARNING the chosen contract expires this week' if ev['expiring_contract'] else ''))
    return ev


def read_day(root, d, now_et, scid_dir, contract_override=None):
    code, path = OL.find_active_scid(root, d, scid_dir=scid_dir, contract_override=contract_override)
    if not path:
        return None, {}, None
    bars, last_et, _ = OL.read_rth_1m_window(path, d, lookback_days=0, up_to_et=now_et)
    return code, bars.get(d, {}), last_et


EVENT_COLS = ['root', 'trade_date', 'arm', 'setup_type', 'contract', 'expiring_contract', 'rth_open', 'c0959', 'n_bars', 'last_tick_et', 'adr20',
              'adr_based_on', 'stop_mult', 'stop_dist', 'fired_at', 'expires_at', 'state', 'action', 'dir', 'px_ref', 'stop_px', 'why']


def persist(ev):
    """ONE row per (root, trade_date); never overwrites (ON CONFLICT DO NOTHING)."""
    conn = OL.db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(f"INSERT INTO expiry_week_events ({', '.join(EVENT_COLS)}, detected_at) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}, NOW()::timestamp) "
                        "ON CONFLICT (root, trade_date) DO NOTHING RETURNING id", [ev[c] for c in EVENT_COLS])
            r = cur.fetchone()
            return r[0] if r else None
    finally:
        conn.close()


def cmd_fire(a):
    now = datetime.datetime.fromisoformat(a.at).replace(tzinfo=ET) if a.at else datetime.datetime.now(ET)
    d = now.date()
    if not a.at:                                              # live: wait for 10:00:03 if started a little early (the service starts at 10:00:00)
        wait = DECIDE_SEC - (now.hour * 3600 + now.minute * 60 + now.second)
        if 0 < wait <= 60:
            time.sleep(wait); now = datetime.datetime.now(ET)
    adr, based = read_adr(a.root, d)
    code, today, last_et = read_day(a.root, d, now, a.scid_dir, a.contract)
    ev = decide(a.root, d, today, last_et, now, adr, based, code, live=not a.at)
    ev['id'] = persist(ev) if (a.write and ev['state'] not in ('TOO_EARLY', 'NOT_EXPIRY_DAY')) else None
    print(json.dumps(ev))


def cmd_replay(a):
    """Parity: this reader on past expiry-week days (.scid) vs the paper log's build_rows K1A / K1B (stat book bars). No writes, no ADR needed."""
    import days as DY
    lo, hi = pd.Timestamp(a.date_from), pd.Timestamp(a.date_to)
    D = DY.load(a.root)
    keys = [k for k in X.calendar_keys(lo, hi) if k[1] in ('K1A', 'K1B')]
    book = {r['date']: r for r in X.build_rows(a.root, D, keys)}
    bad, n = 0, 0
    for d, arm, _ in keys:
        dd = d.date(); now = datetime.datetime.combine(dd, datetime.time(10, 0, 5), tzinfo=ET)
        code, today, last_et = read_day(a.root, dd, now, a.scid_dir)
        ev = decide(a.root, dd, today, last_et, now, 100.0, 'replay', code, live=False)
        b = book.get(dd.isoformat(), {})
        want = {'SCORED': 'OK', 'NO_TRIGGER': 'NO_TRIGGER'}.get(b.get('status'), b.get('status'))
        side_ok = ev['state'] != 'OK' or (ev['dir'] > 0) == (b.get('side') == 'long')
        same_contract = code == b.get('contract')
        px_gap = abs(ev['c0959'] - b['entry']) if ev['state'] == 'OK' and b.get('status') == 'SCORED' and same_contract else 0.0
        ok = ev['state'] == want and side_ok and px_gap <= 2 * OL.ROOT_SPECS[a.root]['tick']
        n += 1; bad += (not ok)
        tag = ('OK' if same_contract else 'OK, DIFFERENT CONTRACT (roll week: the decision agrees; prices differ by the calendar spread)') if ok else 'MISMATCH'
        print(f"{dd} {arm} {code}: reader {ev['state']:10s} {ev['action']:5s} c0959 {ev['c0959']} | book {b.get('status')} {b.get('side')} entry {b.get('entry')} {b.get('contract')}"
              f" | {tag}{'' if px_gap == 0 else f' (gap {px_gap:.2f})'}")
    print(f'REPLAY {a.root}: {n - bad}/{n} agree')
    if bad:
        sys.exit(1)


def cmd_selftest(_a):
    d, fri = datetime.date(2026, 12, 14), datetime.date(2026, 12, 18)
    at = lambda dd, hms: datetime.datetime.combine(dd, datetime.time(*hms), tzinfo=ET)
    up = {570 + i: [100.0 + i, 101.0 + i, 99.0 + i, 100.5 + i, 10] for i in range(30)}
    dn = {570 + i: [100.0 - i, 101.0 - i, 99.0 - i, 99.5 - i, 10] for i in range(30)}
    now = at(d, (10, 0, 5)); last = at(d, (10, 0, 4))
    e = decide('NQ', d, up, last, now, 889.6, '2026-12-11', 'NQH27')
    assert e['state'] == 'OK' and e['dir'] == 1 and e['setup_type'] == 'EXPIRY_WEEK_AM_LONG' and e['expires_at'] == '2026-12-14 11:30:00', e
    assert e['stop_mult'] == 0.25 and e['stop_dist'] == 222.5 and e['stop_px'] == round(e['px_ref'] - 222.5, 2) and not e['expiring_contract'], e
    assert decide('NQ', d, up, last, now, 889.6, 'x', 'NQZ26')['expiring_contract'] is True
    assert decide('NQ', d, dn, last, now, 889.6, 'x', 'NQH27')['state'] == 'NO_TRIGGER'
    flat = {m: [100.0, 100.5, 99.5, 100.0, 1] for m in range(570, 600)}
    assert decide('NQ', d, flat, last, now, 889.6, 'x', 'NQH27')['state'] == 'NO_TRIGGER'          # equal close: no trade
    es = decide('ES', d, up, last, now, 159.94, 'x', 'ESH27'); assert es['setup_type'] == 'EXPIRY_WEEK_AM_MES_LONG' and es['stop_dist'] == 80.0, es
    nowf, lastf = at(fri, (10, 0, 5)), at(fri, (10, 0, 4))
    s = decide('NQ', fri, dn, lastf, nowf, 889.6, 'x', 'NQH27')
    assert s['state'] == 'OK' and s['dir'] == -1 and s['setup_type'] == 'EXPIRY_FRIDAY_SHORT' and s['expires_at'] == '2026-12-18 16:00:00' and s['stop_dist'] == 444.75, s
    assert s['stop_px'] == round(s['px_ref'] + 444.75, 2)
    assert decide('NQ', fri, up, lastf, nowf, 889.6, 'x', 'NQH27')['state'] == 'NO_TRIGGER'
    assert decide('NQ', datetime.date(2026, 12, 21), up, last, now, 889.6, 'x', 'NQH27')['state'] == 'NOT_EXPIRY_DAY'
    assert decide('NQ', d, up, last, at(d, (9, 59, 59)), 889.6, 'x', 'NQH27')['state'] == 'TOO_EARLY'
    assert decide('NQ', d, up, at(d, (9, 57, 0)), now, 889.6, 'x', 'NQH27')['state'] == 'STALE'          # last tick 3 min old
    assert decide('NQ', d, up, at(d, (9, 57, 0)), now, 889.6, 'x', 'NQH27', live=False)['state'] == 'OK'
    thin = {m: v for m, v in up.items() if m < 590}; assert decide('NQ', d, thin, last, now, 889.6, 'x', 'NQH27')['state'] == 'STALE'
    noopen = {m: v for m, v in up.items() if m != 570}; assert decide('NQ', d, noopen, last, now, 889.6, 'x', 'NQH27')['state'] == 'STALE'
    assert decide('NQ', d, {}, None, now, 889.6, 'x', None)['state'] == 'NO_SCID'
    z = decide('NQ', d, up, last, now, None, 'adr20 based on 2026-12-04, not fresh', 'NQH27'); assert z['state'] == 'ADR_STALE' and z['adr_based_on'] is None and 'not fresh' in z['why'], z
    assert all(len(str(v)) <= 24 for k, v in e.items() if k in ('state', 'action', 'arm', 'contract', 'adr_based_on') and v is not None) and len(e['setup_type']) <= 30
    gap = dict(up); del gap[599]; g = decide('NQ', d, gap, last, now, 889.6, 'x', 'NQH27', live=False); assert g['c0959'] == 128.5, g   # replay: forward-filled from 09:58 (the paper log's convention)
    gl = decide('NQ', d, gap, last, now, 889.6, 'x', 'NQH27'); assert gl['state'] == 'STALE' and '09:59' in gl['why'] and len(gl['why']) < 200, gl   # live: no 09:59 bar = no order (review F1)
    assert contract_expiry('NQZ26') == datetime.date(2026, 12, 18) and contract_expiry('ESH27') == datetime.date(2027, 3, 19)
    import tempfile
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump({'markets': {'NQ': {'basedOn': '2026-12-11', 'adr20': 889.6}}}, f)
    assert read_adr('NQ', d, f.name) == (889.6, '2026-12-11') and read_adr('NQ', datetime.date(2026, 12, 16), f.name)[0] is None
    assert read_adr('NQ', datetime.date(2026, 12, 11), f.name)[0] is None and read_adr('ES', d, f.name)[0] is None
    os.unlink(f.name)
    print('selftest OK (calendar arms, K1 decision via legs_for, equal close, stop geometry from config, ES naming, expiring contract, TOO_EARLY, STALE x4, NO_SCID, ADR_STALE, forward fill, ADR freshness)')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('cmd', choices=['fire', 'replay', 'selftest'])
    p.add_argument('--root', choices=['NQ', 'ES'])
    p.add_argument('--at', default=None)
    p.add_argument('--write', action='store_true')
    p.add_argument('--contract', default=None)
    p.add_argument('--scid-dir', default=OL.DEFAULT_SCID_DIR)
    p.add_argument('--from', dest='date_from')
    p.add_argument('--to', dest='date_to')
    a = p.parse_args()
    if a.cmd in ('fire', 'replay') and not a.root:
        sys.exit('--root NQ|ES is required')
    {'fire': cmd_fire, 'replay': cmd_replay, 'selftest': cmd_selftest}[a.cmd](a)


if __name__ == '__main__':
    main()
