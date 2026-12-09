"""Vol-control close rule: LIVE READER (register row 400; docs/VOL_CONTROL_SIM1_DESIGN_20261208.md).
Imports scripts/edge_plan/vol_control_forward.py `build(..., add_next=True)` directly — never re-implements the rule (hr-022).
FAIL CLOSED: holidays -> NO_SESSION / FLAT; ES or NQ stitched store older than the previous NQ trading session -> STALE / FLAT;
started > MAX_WAIT_S before 15:50:02 ET -> NOT_YET / FLAT; unexpected exception -> ERROR / FLAT.
Stages:
  selftest                                   synthetic + rolled-back temp-table DB checks only
  dry [--root NQ|ES]                         today's data without waiting or writing: prints next-session side, adr20, ES last date
  ref [--root ES]                            latest stitched close for the root (used for MES reference price when no live ES feed exists)
  fire [--root NQ|ES] [--at 'Y-M-D H:M:S'] [--dry]  ONE event row for today into vol_control_events: loads history, waits until 15:50:02 ET,
                                             writes the row (LONG / SHORT / FLAT / STALE / NO_SESSION) and exits. Started by
                                             server/services/volControlCloseOrders.js at 15:49:00-15:49:40 ET.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_control_live.py <stage> ..."""
import argparse
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'stat_model')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import vol_control_forward as VF  # noqa: E402   frozen: build(..., add_next=True) (hr-022)

ET_NAME = VF.OHF.V.DA.ET
DECISION, EXIT_BY = '15:50:00', '16:00:00'   # expires_at 16:00:00: resolveSetups.js QUIET branch bounds bars at `ts < expires_at` and fires TIMEOUT_EXIT right after 15:59 closes
SETTLE_S, MAX_WAIT_S, ADR_DAYS = 2, 180, 20
EVENT_COLS = ('root', 'trade_date', 'fired_at', 'expires_at', 'state', 'action', 'dir', 'adr20', 's', 'q20', 'q80', 'es_last_date', 'why', 'detected_at')


def compute_adr20_next(B, n_days=ADR_DAYS):
    """Mean full-session (high - low) of the last n_days sessions in B (matches MP.adr20_table for the next session)."""
    if B is None or not len(B):
        return None
    D = B.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')).sort_index()
    if len(D) < n_days:
        return None
    val = float((D.h - D.l).tail(n_days).mean())
    return val if np.isfinite(val) and val > 0 else None


def decide_from_build(Z, through, prev_session=None, root='NQ', adr20=None):
    """Pure decision dict from vol_control_forward.build(..., add_next=True) output + adr20."""
    es_last = through.get('ES') if through else None
    nq_last = through.get('NQ') if through else None
    out = dict(root=root, es_last_date=es_last, bars_through=through, decision_et=DECISION, exit_by_et=EXIT_BY)
    if prev_session is not None:
        if es_last is None or es_last < prev_session:
            return {**out, 'state': 'STALE', 'action': 'FLAT', 'dir': None, 'adr20': adr20,
                    'why': f'ES stitched store ends {es_last}; previous NQ session is {prev_session}'}
        if nq_last is None or nq_last < prev_session:
            return {**out, 'state': 'STALE', 'action': 'FLAT', 'dir': None, 'adr20': adr20,
                    'why': f'NQ stitched store ends {nq_last}; previous NQ session is {prev_session}'}
    elif es_last is None or nq_last is None:
        return {**out, 'state': 'STALE', 'action': 'FLAT', 'dir': None, 'adr20': adr20,
                'why': f'missing stitched store (ES={es_last}, NQ={nq_last})'}
    if Z is None or not len(Z):
        return {**out, 'state': 'STALE', 'action': 'FLAT', 'dir': None, 'adr20': adr20, 'why': 'empty build() output'}
    nx = Z.iloc[-1]
    side = int(nx.side)
    s_val = float(nx.S) if nx.S is not None else float('nan')
    q20 = float(nx.q20) if nx.q20 is not None else float('nan')
    q80 = float(nx.q80) if nx.q80 is not None else float('nan')
    adr_col = f'{root}_adr'
    if adr20 is None and adr_col in nx and nx[adr_col] is not None and np.isfinite(float(nx[adr_col])):
        adr20 = float(nx[adr_col])
    if not (np.isfinite(s_val) and np.isfinite(q20) and np.isfinite(q80)) or adr20 is None or not (np.isfinite(adr20) and adr20 > 0):
        return {**out, 'state': 'STALE', 'action': 'FLAT', 'dir': None, 'adr20': None,
                'why': f'non-finite reading (S={s_val}, q20={q20}, q80={q80}, adr20={adr20})'}
    action = {1: 'LONG', -1: 'SHORT', 0: 'FLAT'}.get(side, 'FLAT')
    return {
        **out,
        'state': 'OK',
        'action': action,
        'side': side,
        'dir': side if side in (1, -1) else None,
        'adr20': float(adr20),
        'S': s_val,
        'q20': q20,
        'q80': q80,
        'next_session': str(pd.Timestamp(nx.trade_date).date()),
    }


def prepare(root='NQ', d=None):
    """Run vol_control_forward.build(..., add_next=True) + ADR20 (through prev_trading_day(d) when d is given)."""
    import t5a_live as L  # puts scripts/msm (store) on sys.path
    prev = L.prev_trading_day(d) if d is not None else None
    Z, through = VF.build(VF.LIVE_FROM, last=prev, add_next=True)
    root_last = through.get(root)
    adr20 = None
    if root_last is not None:
        lo = max(pd.Timestamp(VF.LIVE_FROM), pd.Timestamp(root_last) - pd.Timedelta(days=60))
        Bn = VF.OHF.load_window(root, lo, root_last)
        adr20 = compute_adr20_next(Bn)
    return decide_from_build(Z, through, prev_session=prev, root=root, adr20=adr20)


def last_close_ref(root='ES'):
    """Latest stitched close for `root` (e.g. ES reference price when price_bars_primary has no live ES feed)."""
    today = datetime.date.today()
    lo = (today - datetime.timedelta(days=30)).isoformat()
    B = VF.OHF.load_window(root, lo, today.isoformat())
    if B is None or not len(B):
        return {'root': root, 'last_date': None, 'close': None}
    B = B.sort_values('ts_utc') if 'ts_utc' in B.columns else B
    last_row = B.iloc[-1]
    c = float(last_row['close'])
    return {
        'root': root,
        'last_date': str(pd.Timestamp(last_row['trade_date']).date()),
        'close': c if np.isfinite(c) and c > 0 else None,
    }


def dry_run(root='NQ'):
    """Dry mode on today's data: does NOT wait or write. Prints next-session side, adr20, ES last date."""
    dec = prepare(root=root, d=None)
    return {
        'root': root,
        'state': dec['state'],
        'next_session': dec.get('next_session'),
        'action': dec['action'],
        'side': dec.get('side', 0),
        'adr20': round(dec['adr20'], 4) if dec.get('adr20') is not None else None,
        'es_last_date': dec.get('es_last_date'),
        'S': round(dec['S'], 6) if dec.get('S') is not None else None,
        'q20': round(dec['q20'], 6) if dec.get('q20') is not None else None,
        'q80': round(dec['q80'], 6) if dec.get('q80') is not None else None,
        'bars_through': dec.get('bars_through'),
        'why': dec.get('why'),
    }


def event_row(dec, d, detected_at):
    """Build one vol_control_events row dict (decision columns only; never an outcome)."""
    ev = dec.get('state') == 'OK' and dec.get('action') in ('LONG', 'SHORT')
    f = lambda k: None if dec.get(k) is None or not np.isfinite(float(dec[k])) else float(dec[k])  # noqa: E731
    es_d = dec.get('es_last_date')
    return dict(
        root=dec.get('root', 'NQ'),
        trade_date=str(pd.Timestamp(d).date()),
        fired_at=f'{pd.Timestamp(d).date()} {DECISION}',
        expires_at=f'{pd.Timestamp(d).date()} {EXIT_BY}',
        state=str(dec.get('state'))[:20],
        action=dec.get('action') if ev else 'FLAT',
        dir=int(dec['dir']) if ev else None,
        adr20=f('adr20'),
        s=f('S'),
        q20=f('q20'),
        q80=f('q80'),
        es_last_date=str(pd.Timestamp(es_d).date()) if es_d else None,
        why=(str(dec['why'])[:300] if dec.get('why') else None),
        detected_at=detected_at,
    )


def write_event(row, conn, table='vol_control_events'):
    """INSERT one event row; a second row for the same root and session is refused by the table (returns 0)."""
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO {table} ({', '.join(EVENT_COLS)}) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}) ON CONFLICT (root, trade_date) DO NOTHING",
            [row[c] for c in EVENT_COLS],
        )
        n = cur.rowcount
    conn.commit()
    return n


def fire(root='NQ', at=None, dry=False):
    """One session's event. Never raises: any failure becomes a FLAT row with state ERROR, so the order service sees a row either way."""
    import time
    import t5a_live as L  # noqa: F401   first: puts scripts/msm (store) on the path
    import store
    t0 = at or datetime.datetime.now(store.ET)
    d = (t0 + datetime.timedelta(hours=6)).date().isoformat()
    timing = {}
    try:
        if not store.trading_days(d, d):
            dec = dict(root=root, trade_date=d, state='NO_SESSION', action='FLAT', why=f'{d} is not a cash trading session')
        else:
            a = time.time()
            wait = 0.0
            if at is None:
                go = datetime.datetime.fromisoformat(f'{d}T{DECISION}').replace(tzinfo=store.ET) + datetime.timedelta(seconds=SETTLE_S)
                wait = (go - datetime.datetime.now(store.ET)).total_seconds()
            if wait > MAX_WAIT_S:
                dec = dict(root=root, trade_date=d, state='NOT_YET', action='FLAT', why=f'started {wait:.0f} s before {DECISION} + {SETTLE_S} s (more than {MAX_WAIT_S} s)')
            else:
                dec = prepare(root=root, d=d)
                timing['prepare_s'] = round(time.time() - a, 2)
                if at is None:
                    rem = (go - datetime.datetime.now(store.ET)).total_seconds()
                    if rem > 0:
                        time.sleep(rem)
                        timing['waited_s'] = round(rem, 1)
    except Exception as e:  # noqa: BLE001   fail closed, on the record
        dec = dict(root=root, trade_date=d, state='ERROR', action='FLAT', why=repr(e)[:300])
    dec.setdefault('root', root)
    row = event_row(dec, d, datetime.datetime.now(store.ET).replace(tzinfo=None, microsecond=0))
    row['timing'] = timing
    if not dry:
        sys.path.insert(0, os.path.join(ROOT, 'scripts'))
        from ml_meta_labeling.db import get_connection
        conn = get_connection()
        try:
            row['written'] = write_event(row, conn)
        finally:
            conn.close()
    return row


def selftest():
    from zoneinfo import ZoneInfo
    Z_long = pd.DataFrame([dict(trade_date=pd.Timestamp('2026-12-08'), side=1, S=-0.09, q20=-0.025, q80=0.024)])
    Z_short = pd.DataFrame([dict(trade_date=pd.Timestamp('2026-12-08'), side=-1, S=0.05, q20=-0.025, q80=0.024)])
    Z_flat = pd.DataFrame([dict(trade_date=pd.Timestamp('2026-12-08'), side=0, S=0.01, q20=-0.025, q80=0.024)])
    thr_ok = {'NQ': '2026-12-07', 'ES': '2026-12-07'}
    thr_stale = {'NQ': '2026-12-07', 'ES': '2026-12-06'}

    d_l = decide_from_build(Z_long, thr_ok, prev_session='2026-12-07', adr20=880.0)
    d_s = decide_from_build(Z_short, thr_ok, prev_session='2026-12-07', adr20=880.0)
    d_f = decide_from_build(Z_flat, thr_ok, prev_session='2026-12-07', adr20=880.0)
    d_st = decide_from_build(Z_long, thr_stale, prev_session='2026-12-07', adr20=880.0)
    d_nq_st = decide_from_build(Z_long, {'NQ': '2026-12-06', 'ES': '2026-12-07'}, prev_session='2026-12-07', adr20=880.0)
    d_nan = decide_from_build(Z_long, thr_ok, prev_session='2026-12-07', adr20=None)
    assert d_l['state'] == 'OK' and d_l['action'] == 'LONG' and d_l['dir'] == 1
    assert d_s['state'] == 'OK' and d_s['action'] == 'SHORT' and d_s['dir'] == -1
    assert d_f['state'] == 'OK' and d_f['action'] == 'FLAT' and d_f['dir'] is None
    assert d_st['state'] == 'STALE' and d_st['action'] == 'FLAT' and d_st['dir'] is None
    assert d_nq_st['state'] == 'STALE' and d_nq_st['action'] == 'FLAT'
    assert d_nan['state'] == 'STALE' and d_nan['action'] == 'FLAT'
    print('S1 decide_from_build: LONG / SHORT / FLAT / STALE (ES behind, NQ behind, missing ADR20)')

    days = pd.bdate_range('2026-11-01', periods=25)
    B_syn = pd.DataFrame({'trade_date': days, 'high': 25000.0 + np.arange(25) * 10.0, 'low': 24200.0})
    a_tbl = VF.MP.adr20_table(B_syn)
    B_prev = B_syn[B_syn.trade_date < days[-1]]
    assert abs(compute_adr20_next(B_prev) - a_tbl[days[-1]]) < 1e-12
    assert compute_adr20_next(B_syn.iloc[:19]) is None
    print('S2 compute_adr20_next matches MP.adr20_table exactly and refuses < 20 sessions')

    sat = fire('NQ', at=datetime.datetime(2026, 12, 5, 15, 50, 2, tzinfo=ZoneInfo(ET_NAME)), dry=True)
    assert sat['state'] == 'NO_SESSION' and sat['action'] == 'FLAT' and sat['dir'] is None, sat
    print('S3 weekend / holiday gate -> NO_SESSION / FLAT')

    when = datetime.datetime(2026, 12, 8, 15, 50, 2)
    r_l = event_row(d_l, '2026-12-08', when)
    r_f = event_row(d_f, '2026-12-08', when)
    r_st = event_row(d_st, '2026-12-08', when)
    assert r_l['fired_at'] == '2026-12-08 15:50:00' and r_l['expires_at'] == '2026-12-08 16:00:00'
    assert r_l['action'] == 'LONG' and r_l['dir'] == 1 and r_l['adr20'] == 880.0
    assert r_f['action'] == 'FLAT' and r_f['dir'] is None and r_f['s'] == 0.01
    assert r_st['state'] == 'STALE' and r_st['action'] == 'FLAT' and r_st['dir'] is None

    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    from ml_meta_labeling.db import get_connection
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute('CREATE TEMP TABLE vc_selftest (LIKE vol_control_events INCLUDING ALL) ON COMMIT DROP')
            cur.execute(f"INSERT INTO vc_selftest ({', '.join(EVENT_COLS)}) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}) ON CONFLICT (root, trade_date) DO NOTHING", [r_l[c] for c in EVENT_COLS])
            n1 = cur.rowcount
            cur.execute(f"INSERT INTO vc_selftest ({', '.join(EVENT_COLS)}) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}) ON CONFLICT (root, trade_date) DO NOTHING", [r_l[c] for c in EVENT_COLS])
            n2 = cur.rowcount
            cur.execute('SELECT action, dir, adr20, link_status FROM vc_selftest')
            got = cur.fetchall()
        conn.rollback()
    finally:
        conn.close()
    assert (n1, n2) == (1, 0) and len(got) == 1 and got[0] == ('LONG', 1, 880.0, None), (n1, n2, got)
    print('S4 event_row + temp-table INSERT (rolled back): unique (root, trade_date) enforced')

    d_es = decide_from_build(Z_long, thr_ok, prev_session='2026-12-07', root='ES', adr20=150.5)
    r_es = event_row(d_es, '2026-12-08', when)
    assert r_es['root'] == 'ES' and r_es['action'] == 'LONG' and r_es['dir'] == 1 and r_es['adr20'] == 150.5
    dry_nq, dry_es = dry_run('NQ'), dry_run('ES')
    assert dry_nq['side'] == dry_es['side'] and dry_nq['es_last_date'] == dry_es['es_last_date'], (dry_nq, dry_es)
    assert dry_es['adr20'] is not None and dry_es['adr20'] > 0, dry_es
    print('S5 ES root: decide_from_build / event_row / dry_run parity (side matches NQ, ES adr20 positive)')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'dry', 'ref', 'fire'])
    ap.add_argument('--root', default='NQ')
    ap.add_argument('--at')
    ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    if a.stage == 'selftest':
        return selftest()
    if a.stage == 'dry':
        return print(json.dumps(dry_run(a.root), indent=1, default=str))
    if a.stage == 'ref':
        return print(json.dumps(last_close_ref(a.root), default=str))
    if a.stage == 'fire':
        from zoneinfo import ZoneInfo
        at = datetime.datetime.fromisoformat(a.at).replace(tzinfo=ZoneInfo(ET_NAME)) if a.at else None
        return print(json.dumps(fire(a.root, at=at, dry=a.dry or bool(a.at)), default=str))


if __name__ == '__main__':
    main()
